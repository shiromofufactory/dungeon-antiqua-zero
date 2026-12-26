from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tests.game_data_fixtures import (
    load_mock_character_records,
    load_mock_items,
    load_mock_party,
    load_mock_skills,
)
from battle_command_memory import BattleCommandMemory
from debug_dungeon import DungeonCheckpoint
from battle_commands import BattleCommand
from event_flags import FIORA_AWAKENED, HIDEOUT_ENABLED, ITEM_INDEX_SHOW_ALL, REVIVE2_UNSEALED
from field import FieldPosition
from input import Direction
from state import AutoBattleConfig, Difficulty, SaveData
from member import Ability, AbilityBonuses, AbilityPoints, EquipmentSlot, FormationRow, ProficiencyAptitude, ProficiencyKind, internal_level_for_experience, required_experience_for_level
from systems.event_progression import set_event_flag
from systems.monster_records import MONSTER_IDENTIFIED_DEFEAT_FIELD_KEY
from systems import (
    AUTO_SAVE_SLOT,
    SAVE_FORMAT_VERSION,
    SAVE_SLOT_COUNT,
    InventorySystem,
    PartySystem,
    SaveRepository,
    SaveSystemError,
    create_save_document,
    restore_save_document,
)


class SaveSystemTest(unittest.TestCase):
    def test_shop_seen_items_round_trip_separately_from_acquisition(self) -> None:
        catalog = {
            "character_records": load_mock_character_records(),
            "items": self.items,
            "skills": self.skills,
        }
        document = self.save_document()
        del document["inventory"]["shop_seen_item_keys"]
        restored = restore_save_document(document, **catalog)
        self.assertFalse(restored.inventory.shop_seen_keys)
        unseen = next(key for key in self.items if not restored.inventory.is_recorded(key))
        acquired = restored.inventory.recorded_items[0].key
        restored.inventory.record_shop_items((unseen, acquired))

        updated = create_save_document(
            save_data=restored.save_data, active_party=restored.active_party,
            character_states=restored.character_states, inventory=restored.inventory,
            map_id=restored.map_id, position=restored.position, facing=restored.facing,
        )

        self.assertEqual(updated["inventory"]["shop_seen_item_keys"], sorted((unseen, acquired)))
        self.assertEqual(updated["inventory"]["recorded_item_keys"], document["inventory"]["recorded_item_keys"])
        loaded = restore_save_document(updated, **catalog).inventory
        self.assertEqual(loaded.shop_seen_keys, {unseen, acquired})
        self.assertFalse(loaded.is_recorded(unseen))
        self.assertTrue(loaded.is_recorded(acquired))

        for invalid in (None, [unseen, unseen], ["unknown-item"]):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(
                SaveSystemError, r"inventory\.shop_seen_item_keys",
            ):
                updated["inventory"]["shop_seen_item_keys"] = invalid
                restore_save_document(updated, **catalog)

    def test_back_row_reserve_survives_save_load_and_return_to_battle_party(self) -> None:
        party = load_mock_party(self.items, self.skills)
        party[-1].formation_row = FormationRow.BACK
        document = create_save_document(
            save_data=SaveData(), active_party=party,
            character_states={member.definition.key: member for member in party},
            inventory=InventorySystem(self.items), map_id="worldmap",
            position=FieldPosition(17, 39), facing=Direction.LEFT,
        )
        catalog = dict(character_records=load_mock_character_records(), items=self.items, skills=self.skills)
        loaded = restore_save_document(document, **catalog)
        system = PartySystem(
            **catalog, active_party=loaded.active_party, character_states=loaded.character_states,
        )
        reserve = system.active_party[-1]
        self.assertIs(reserve.formation_row, FormationRow.BACK)
        system.leave(party[1].definition.key)
        self.assertIs(system.active_party[4], reserve)
        self.assertIs(reserve.formation_row, FormationRow.BACK)

    def test_ability_points_round_trip_for_active_and_departed_members(self):
        catalog = {
            "character_records": load_mock_character_records(),
            "items": self.items,
            "skills": self.skills,
        }
        document = self.save_document()
        states = document["party"]["character_states"]
        for state in states.values():
            state.pop("ability_points")
        previous = restore_save_document(document, **catalog)
        self.assertTrue(all(
            member.ability_points == AbilityPoints()
            for member in previous.character_states.values()
        ))
        active = previous.active_party[0]
        departed = next(
            member for member in previous.character_states.values()
            if member not in previous.active_party
        )
        active.ability_points = AbilityPoints(1, 99, 27)
        departed.ability_points = AbilityPoints(magic=54)
        saved = create_save_document(
            save_data=previous.save_data,
            active_party=previous.active_party,
            character_states=previous.character_states,
            inventory=previous.inventory,
            map_id=previous.map_id,
            position=previous.position,
            facing=previous.facing,
        )
        restored = restore_save_document(saved, **catalog)
        self.assertEqual(restored.active_party[0].ability_points, active.ability_points)
        self.assertEqual(
            restored.character_states[departed.definition.key].ability_points,
            departed.ability_points,
        )
        saved["party"]["character_states"][active.definition.key]["ability_points"]["agility"] = 100
        with self.assertRaisesRegex(SaveSystemError, "ability points are invalid"):
            restore_save_document(saved, **catalog)

    def test_saved_proficiencies_survive_lowered_aptitudes(self):
        active, departed = (member.definition.key for member in self.all_members[1:3])
        cases = (
            (active, ProficiencyKind.MYSTIC, ProficiencyAptitude.DISABLED, 3, 1),
            (active, ProficiencyKind.SHIELD, ProficiencyAptitude.NORMAL, 9, 12),
            (departed, ProficiencyKind.MYSTIC, ProficiencyAptitude.DISABLED, 4, 46),
            (departed, ProficiencyKind.SWORD, ProficiencyAptitude.NORMAL, 9, 99),
        )
        for version in (6, SAVE_FORMAT_VERSION):
            with self.subTest(version=version):
                document = self.save_document()
                self.set_save_version(document, version)
                records = load_mock_character_records()
                by_key = {record["name_en"]: record for record in records}
                for key, kind, aptitude, level, progress in cases:
                    by_key[key][kind.value] = int(aptitude)
                    saved = document["party"]["character_states"][key]["proficiencies"]
                    saved[kind.value] = {"level": level, "progress": progress}

                restored = restore_save_document(
                    document, character_records=records, items=self.items, skills=self.skills,
                )
                for key, kind, aptitude, level, progress in cases:
                    proficiency = restored.character_states[key].proficiency(kind)
                    self.assertIs(proficiency.aptitude, aptitude)
                    self.assertEqual((proficiency.level, proficiency.progress), (level, progress))
                    proficiency.add_progress(100)
                    self.assertEqual((proficiency.level, proficiency.progress), (level, progress))

    def test_forged_item_history_round_trips_and_defaults_for_old_saves(self):
        items = self.items
        catalog = {"character_records": load_mock_character_records(), "items": items, "skills": self.skills}
        document = self.save_document()
        self.assertEqual(document.pop("forged_item_keys"), [])
        loaded = restore_save_document(document, **catalog)
        self.assertEqual(loaded.save_data.forged_item_keys, set())

        loaded.save_data.forged_item_keys.update({"FIRE SPEAR", "FLAME RING"})
        document = create_save_document(
            save_data=loaded.save_data,
            active_party=loaded.active_party,
            character_states=loaded.character_states,
            inventory=loaded.inventory,
            map_id=loaded.map_id,
            position=loaded.position,
            facing=loaded.facing,
        )
        self.assertEqual(document["forged_item_keys"], ["FIRE SPEAR", "FLAME RING"])
        loaded = restore_save_document(document, **catalog)
        self.assertEqual(loaded.save_data.forged_item_keys, {"FIRE SPEAR", "FLAME RING"})

    def test_event_progression_round_trips_awakened_level_nine(self):
        catalog = {
            "character_records": load_mock_character_records(),
            "items": self.items,
            "skills": self.skills,
        }
        initial = restore_save_document(self.save_document(), **catalog)
        fiora = initial.active_party[0]
        knife = fiora.proficiency(ProficiencyKind.KNIFE)
        knife.level, knife.progress = 8, 99
        set_event_flag(FIORA_AWAKENED, initial.save_data, initial.active_party)
        knife.add_progress(25)
        initial.save_data.event_flags.add(REVIVE2_UNSEALED)
        initial.save_data.event_flags.add(ITEM_INDEX_SHOW_ALL)
        initial.save_data.event_flags.add("sub_pc.sylpha.declined")

        document = create_save_document(
            save_data=initial.save_data,
            active_party=initial.active_party,
            character_states=initial.character_states,
            inventory=initial.inventory,
            map_id=initial.map_id,
            position=initial.position,
            facing=initial.facing,
        )
        loaded = restore_save_document(document, **catalog)
        fiora = loaded.active_party[0]

        self.assertEqual(document["format_version"], SAVE_FORMAT_VERSION)
        self.assertEqual(loaded.save_data.event_flags, initial.save_data.event_flags)
        self.assertEqual(loaded.inventory.recorded_items, initial.inventory.recorded_items)
        self.assertEqual(fiora.proficiency(ProficiencyKind.KNIFE), knife)
        self.assertEqual((knife.level, knife.progress), (9, 24))
        self.assertIs(fiora.proficiency(ProficiencyKind.SACRED).aptitude, ProficiencyAptitude.DISABLED)

    def test_debug_trial_checkpoints_are_optional_and_preserve_old_saves(self):
        for version in (1, 2, 3, 4, 5, 6, SAVE_FORMAT_VERSION):
            with self.subTest(version=version):
                document = self.save_document()
                self.set_save_version(document, version)
                self.assertNotIn("debug_dungeon", document)
                restored = restore_save_document(document, character_records=load_mock_character_records(),
                                                 items=self.items, skills=self.skills)
                self.assertIsNone(restored.debug_dungeon)
        document = self.save_document()
        checkpoint = DungeonCheckpoint("trial", "random_1", 3, True)
        document["debug_dungeon"] = checkpoint.to_document()
        restored = restore_save_document(document, character_records=load_mock_character_records(),
                                         items=self.items, skills=self.skills)
        self.assertEqual(restored.debug_dungeon, checkpoint)
        self.assertEqual(document["format_version"], SAVE_FORMAT_VERSION)

    def test_invalid_debug_trial_checkpoint_is_rejected(self):
        for changes in ({"dungeon_id":"../trial"}, {"step_id":False},
                        {"completed_in_step":True}, {"completed_in_step":-1},
                        {"fade_active":1}, {"step_id":None,"completed_in_step":1},
                        {"last_forward_step_id":"../step"}, {"extra":0}):
            with self.subTest(changes=changes):
                document = self.save_document()
                document["debug_dungeon"] = {**DungeonCheckpoint("trial", "random_1", 0, False).to_document(), **changes}
                with self.assertRaises(SaveSystemError):
                    restore_save_document(document, character_records=load_mock_character_records(),
                                          items=self.items, skills=self.skills)

    @classmethod
    def setUpClass(cls) -> None:
        cls.items = load_mock_items()
        cls.skills = load_mock_skills()
        cls.all_members = load_mock_party(cls.items, cls.skills)

    @staticmethod
    def set_save_version(document: dict, version: int) -> None:
        document["format_version"] = version
        for state in document["party"]["character_states"].values():
            if version <= 6:
                state["proficiencies"]["eq_wand"] = {"level": 0, "progress": 0}
            else:
                state["proficiencies"].pop("eq_wand", None)

    def save_document(
        self, memory=None, *, monster_level=7, sub_pc_limit=3, party_member_limit=6,
        auto_battle=AutoBattleConfig(), encounter_half_point=False,
    ) -> dict[str, object]:
        inventory = InventorySystem(self.items)
        party = self.all_members[:2]
        character_states = {
            member.definition.key: member for member in self.all_members[:3]
        }
        return create_save_document(
            save_data=SaveData(
                gold=123,
                experience=456,
                battle_count=7,
                encounter_count=83,
                encounter_half_point=encounter_half_point,
                monster_level=monster_level,
                sub_pc_limit=sub_pc_limit,
                party_member_limit=party_member_limit,
                auto_battle=auto_battle,
                difficulty=Difficulty.HARD,
                play_time_frames=890,
                event_flags={"prologue_complete", "fairy_saved"},
                visited_site_ids={"sample_town"},
                opened_treasures={
                    ("nectar_forest", "entrance_potion"),
                },
                monster_records={
                    "Giant Spider": {
                        "FIRE",
                        "profile",
                        "treasure_acquired",
                    },
                    "Abaddon": {MONSTER_IDENTIFIED_DEFEAT_FIELD_KEY},
                },
                logs=[
                    {
                        "text_key": "shop.greeting",
                        "arguments": {"COUNT": 2},
                    },
                    {
                        "message_id": "sample.greeting",
                        "arguments": {},
                    },
                ],
            ),
            active_party=party,
            character_states=character_states,
            inventory=inventory,
            map_id="worldmap",
            position=FieldPosition(17, 39),
            facing=Direction.LEFT,
            battle_command_memory=memory,
            saved_at=datetime(
                2026,
                9,
                4,
                12,
                34,
                56,
                tzinfo=timezone(timedelta(hours=9)),
            ),
        )

    def test_npc_event_equipment_stays_fixed_after_saving_while_departed(self):
        records = load_mock_character_records()
        original = restore_save_document(
            self.save_document(), character_records=records, items=self.items, skills=self.skills,
        )
        alvan = original.character_states["Alvan"]
        slot = EquipmentSlot.RIGHT
        item_key = "GREAT SWORD+"
        self.assertEqual(alvan.equipment.item_at(slot).key, "GREAT SWORD")
        self.assertTrue(alvan.is_equipment_fixed(slot))
        self.assertTrue(original.inventory.replace_npc_equipment(
            alvan, slot, item_key, members=original.character_states.values(),
        ))
        document = create_save_document(
            save_data=original.save_data, active_party=original.active_party,
            character_states=original.character_states, inventory=original.inventory,
            map_id="worldmap", position=FieldPosition(17, 39), facing=Direction.LEFT,
        )
        state = document["party"]["character_states"]["Alvan"]
        self.assertEqual(state["event_equipment_overrides"], {"RIGHT": item_key})
        restored = restore_save_document(
            document, character_records=records, items=self.items, skills=self.skills,
        )
        party = PartySystem(
            character_records=records, items=self.items, skills=self.skills,
            active_party=restored.active_party, character_states=restored.character_states,
        )
        self.assertFalse(party.contains("Alvan"))
        self.assertTrue(party.join("Alvan", shared_experience=restored.save_data.experience))
        alvan = party.active_party[-1]
        self.assertEqual(alvan.equipment.item_at(slot).key, item_key)
        self.assertTrue(alvan.is_equipment_fixed(slot))
        self.assertFalse(restored.inventory.equip(alvan, slot, None))
        self.assertEqual(restored.inventory.quantity(item_key), 0)
        self.assertIn(item_key, {item.key for item in restored.inventory.recorded_items})

        for invalid in (None, {"NECK": item_key}, {"RIGHT": "missing"}, {"HEAD": item_key}):
            state["event_equipment_overrides"] = invalid
            with self.subTest(invalid=invalid), self.assertRaises(SaveSystemError):
                restore_save_document(
                    document, character_records=records, items=self.items, skills=self.skills,
                )

    def test_tactics_round_trip_for_a_departed_member_and_default_for_old_saves(self):
        departed_key = self.all_members[2].definition.key
        tactics = AutoBattleConfig().toggle_spell(departed_key, "sacred").toggle_item("REMEDY")
        document = self.save_document(auto_battle=tactics)
        self.assertEqual(document["auto_battle"], {
            "disabled_spells": {departed_key: ["sacred"]},
            "allowed_items": ["REMEDY"],
        })
        kwargs = dict(
            character_records=load_mock_character_records(),
            items=self.items, skills=self.skills,
        )
        loaded = restore_save_document(document, **kwargs)
        self.assertEqual(loaded.save_data.auto_battle, tactics)
        self.assertNotIn(departed_key, [m.definition.key for m in loaded.active_party])
        self.assertIn(departed_key, loaded.character_states)
        party = PartySystem(
            **kwargs, active_party=loaded.active_party, character_states=loaded.character_states
        )
        self.assertTrue(party.join(departed_key, shared_experience=loaded.save_data.experience))
        self.assertEqual(party.active_party[-1].definition.key, departed_key)
        self.assertFalse(loaded.save_data.auto_battle.uses_spell(departed_key, "sacred"))

        document.pop("auto_battle")
        for version in (1, 2, 3, SAVE_FORMAT_VERSION):
            self.set_save_version(document, version)
            self.assertEqual(
                restore_save_document(document, **kwargs).save_data.auto_battle,
                AutoBattleConfig(),
            )

    def test_battle_memory_round_trip_uses_keys_and_preserves_independent_choices(self):
        for command in ("fight", "escape", "auto"):
            with self.subTest(command=command):
                memory = BattleCommandMemory(
                    global_command=command,
                    commands={
                        "Fiora": BattleCommand.SPELL,
                        "Alvan": BattleCommand.HIDE,
                    },
                    spells={"Fiora": "HEALING1", "Alvan": "FIRE1"},
                    items={
                        "Fiora": ("POTION", None),
                        "Cerion": ("MIRACLE RING", EquipmentSlot.ARM),
                        "Alvan": ("SHORT SWORD", EquipmentSlot.RIGHT),
                    },
                )
                document = json.loads(json.dumps(self.save_document(memory)))
                restored = restore_save_document(
                    document,
                    character_records=load_mock_character_records(),
                    items=self.items,
                    skills=self.skills,
                )
                self.assertEqual(restored.battle_command_memory, memory)
                serialized = document["battle_command_memory"]
                self.assertEqual(serialized["global_command"], command)
                self.assertEqual(serialized["commands"]["Fiora"], "spell")
                self.assertEqual(serialized["items"]["Cerion"]["equipment_slot"], "ARM")
                self.assertIsNone(serialized["items"]["Fiora"]["equipment_slot"])
                self.assertEqual(
                    set(serialized), {"global_command", "commands", "spells", "items"}
                )
                self.assertIsNot(restored.battle_command_memory, memory)
                restored.battle_command_memory.clear()
                self.assertEqual(memory.global_command, command)
                self.assertEqual(document["battle_command_memory"], serialized)

    def test_legacy_saves_without_battle_memory_restore_empty_choices(self):
        for version in (1, 2, SAVE_FORMAT_VERSION):
            with self.subTest(version=version):
                document = self.save_document()
                self.set_save_version(document, version)
                del document["battle_command_memory"]
                if version == 1:
                    for state in document["party"]["character_states"].values():
                        del state["experience_offset"]
                restored = restore_save_document(
                    document,
                    character_records=load_mock_character_records(),
                    items=self.items,
                    skills=self.skills,
                )
                self.assertEqual(restored.battle_command_memory, BattleCommandMemory())

    def test_invalid_battle_memory_is_rejected_before_restoration(self):
        for value in (
            None,
            [],
            {"global_command": "unknown"},
            {"global_command": True},
            {"commands": []},
            {"commands": {"": "attack"}},
            {"commands": {"Fiora": "unknown"}},
            {"commands": {"Fiora": 1}},
            {"spells": {"Fiora": ""}},
            {"spells": {"Fiora": False}},
            {"items": {"Fiora": []}},
            {"items": {"Fiora": {"item_key": "POTION", "equipment_slot": "FOOT"}}},
            {"items": {"Fiora": {"item_key": "POTION", "equipment_slot": 0}}},
            {"items": {"Fiora": {"item_key": ""}}},
        ):
            with self.subTest(value=value):
                document = self.save_document()
                document["battle_command_memory"] = value
                with self.assertRaises(SaveSystemError):
                    restore_save_document(
                        document,
                        character_records=load_mock_character_records(),
                        items=self.items,
                        skills=self.skills,
                    )

    def test_battle_memory_keeps_history_of_currently_unavailable_spells_and_items(
        self,
    ):
        memory = BattleCommandMemory(
            spells={"Fiora": "missing_spell"},
            items={"Fiora": ("missing_item", EquipmentSlot.ARM)},
        )
        restored = restore_save_document(
            self.save_document(memory),
            character_records=load_mock_character_records(),
            items=self.items,
            skills=self.skills,
        )
        self.assertEqual(restored.battle_command_memory, memory)

    def test_repository_persists_battle_memory_in_each_slot(self):
        with tempfile.TemporaryDirectory() as directory:
            repository = SaveRepository(Path(directory))
            for slot, command in enumerate(("fight", "escape", "auto"), start=1):
                repository.save(
                    slot,
                    self.save_document(BattleCommandMemory(global_command=command)),
                )
            for slot, command in enumerate(("fight", "escape", "auto"), start=1):
                restored = restore_save_document(
                    repository.load(slot),
                    character_records=load_mock_character_records(),
                    items=self.items,
                    skills=self.skills,
                )
                self.assertEqual(restored.battle_command_memory.global_command, command)

    def test_v6_slots_keep_rod_progress_and_legacy_wand_items(self) -> None:
        document = self.save_document()
        self.set_save_version(document, 6)
        states = document["party"]["character_states"]
        expected_staff = {"Fiora": (8, 99), "Cerion": (3, 15), "Alvan": (6, 42)}
        for key, (level, progress) in expected_staff.items():
            states[key]["proficiencies"]["eq_rod"] = {"level": level, "progress": progress}
            states[key]["proficiencies"]["eq_wand"] = {"level": 9, "progress": 73}
        states["Fiora"]["equipment"]["RIGHT"] = "WAND of POISON"
        document["inventory"]["quantities"]["WAND of FIRE"] = 1
        document["inventory"]["recorded_item_keys"].extend(("WAND of POISON", "WAND of FIRE"))
        records = load_mock_character_records()
        next(record for record in records if record["name_en"] == "Alvan")["eq_rod"] = 1
        catalog = dict(character_records=records, items=self.items, skills=self.skills)
        source = json.dumps(document)

        with tempfile.TemporaryDirectory() as directory:
            repository = SaveRepository(Path(directory))
            for slot in (AUTO_SAVE_SLOT, 1):
                with self.subTest(slot=slot):
                    path = repository.slot_path(slot)
                    path.write_text(source, encoding="utf-8")
                    self.assertEqual(repository.summary(slot).party_character_keys, ("Fiora", "Cerion"))
                    restored = restore_save_document(repository.load(slot), **catalog)
                    for key, member in restored.character_states.items():
                        staff = member.proficiency(ProficiencyKind.ROD)
                        self.assertEqual((staff.level, staff.progress), expected_staff[key])
                    weapon = restored.active_party[0].equipment.weapon_at(EquipmentSlot.RIGHT)
                    self.assertEqual((weapon.key, weapon.subtype), ("WAND of POISON", "ROD"))
                    self.assertEqual(restored.inventory.quantity("WAND of FIRE"), 1)
                    self.assertEqual(path.read_text(encoding="utf-8"), source)

                    resaved = create_save_document(
                        save_data=restored.save_data, active_party=restored.active_party,
                        character_states=restored.character_states, inventory=restored.inventory,
                        map_id=restored.map_id, position=restored.position, facing=restored.facing,
                    )
                    self.assertEqual(resaved["format_version"], 7)
                    for key, state in resaved["party"]["character_states"].items():
                        self.assertNotIn("eq_wand", state["proficiencies"])
                        level, progress = expected_staff[key]
                        self.assertEqual(
                            state["proficiencies"]["eq_rod"], {"level": level, "progress": progress},
                        )
                    repository.save(slot, resaved)
                    self.assertEqual(repository.load(slot), resaved)
                    restore_save_document(repository.load(slot), **catalog)

    def test_current_save_rejects_legacy_wand_proficiency_key(self) -> None:
        document = self.save_document()
        document["party"]["character_states"]["Fiora"]["proficiencies"]["eq_wand"] = {
            "level": 0, "progress": 0,
        }
        with self.assertRaisesRegex(SaveSystemError, "proficiencies"):
            restore_save_document(
                document, character_records=load_mock_character_records(),
                items=self.items, skills=self.skills,
            )

    def test_migrates_legacy_village_ids_without_changing_source_or_unknown_keys(self) -> None:
        for version in (1, 2):
            for include_corrected_ids in (False, True):
                with self.subTest(version=version, include_corrected_ids=include_corrected_ids):
                    document = self.save_document()
                    self.set_save_version(document, version)
                    document["location"]["map_id"] = "faily_village"
                    document["event_flags"] = ["faily_village.event_1", "faily_village.event_2", "faily_village.unknown", "quest.unregistered"]
                    document["opened_treasures"] = [
                        {"map_id": "faily_village", "treasure_id": "chest_1"},
                        {"map_id": "forest_nector", "treasure_id": "chest_2"},
                    ]
                    document["logs"] = [
                        {"message_id": "faily_village.opening_1", "arguments": {"TEXT": "faily_village"}},
                        {"message_id": "forest_nector.message_0_1", "arguments": {}},
                        {"text_key": "faily_village.ui_text", "arguments": {}},
                    ]
                    if include_corrected_ids:
                        document["event_flags"].append("fairy_village.event_1")
                        document["opened_treasures"].append({"map_id": "fairy_village", "treasure_id": "chest_1"})
                    original = json.dumps(document, sort_keys=True)
                    restored = restore_save_document(
                        document, character_records=load_mock_character_records(),
                        items=self.items, skills=self.skills,
                    )
                    self.assertEqual(restored.map_id, "fairy_village")
                    self.assertEqual(restored.save_data.event_flags, {
                        "fairy_village.event_1", "fairy_village.event_2", "faily_village.unknown", "quest.unregistered",
                    })
                    self.assertEqual(restored.save_data.opened_treasures, {
                        ("fairy_village", "chest_1"), ("forest_nector", "chest_2"),
                    })
                    self.assertEqual(restored.save_data.logs, [
                        {"message_id": "fairy_village.opening_1", "arguments": {"TEXT": "faily_village"}},
                        document["logs"][1], document["logs"][2],
                    ])
                    self.assertEqual(json.dumps(document, sort_keys=True), original)
                    resaved = create_save_document(
                        save_data=restored.save_data, active_party=restored.active_party,
                        character_states=restored.character_states, inventory=restored.inventory,
                        map_id=restored.map_id, position=restored.position, facing=restored.facing,
                        battle_command_memory=restored.battle_command_memory,
                    )
                    self.assertEqual(resaved["format_version"], SAVE_FORMAT_VERSION)
                    self.assertEqual(resaved["location"]["map_id"], "fairy_village")
                    self.assertEqual(resaved["logs"][0]["message_id"], "fairy_village.opening_1")
                    self.assertNotIn("faily_village.event_1", resaved["event_flags"])

    def test_restores_eisental_and_frostheim_flags_independently(self) -> None:
        for flags in ([], ["eisental.event_1"], ["frostheim.event_1"], ["eisental.event_1", "frostheim.event_1"]):
            with self.subTest(flags=flags):
                document = self.save_document()
                document["event_flags"] = [*flags, "eisental.unrelated"]
                loaded = restore_save_document(
                    document, character_records=load_mock_character_records(), items=self.items, skills=self.skills,
                )
                self.assertEqual(loaded.save_data.event_flags, {*flags, "eisental.unrelated"})

    def test_legacy_village_slot_preview_uses_corrected_map_without_rewriting(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repository = SaveRepository(Path(directory))
            for version in (1, 2):
                document = self.save_document()
                self.set_save_version(document, version)
                document["location"]["map_id"] = "faily_village"
                original = json.dumps(document)
                repository.slot_path(1).write_text(original)
                self.assertEqual(repository.summary(1).map_id, "fairy_village")
                self.assertEqual(repository.load(1), document)
                self.assertEqual(repository.slot_path(1).read_text(), original)

    def test_creates_complete_current_version_document(self) -> None:
        document = self.save_document()

        self.assertEqual(document["format_version"], SAVE_FORMAT_VERSION)
        self.assertEqual(document["saved_at"], "2026-09-04T12:34:56+09:00")
        self.assertEqual(
            document["progress"],
            {
                "gold": 123,
                "experience": 456,
                "battle_count": 7,
                "encounter_count": 83,
                "encounter_half_point": False,
                "monster_level": 7,
                "sub_pc_limit": 3,
                "party_member_limit": 6,
                "difficulty": "hard",
                "play_time_frames": 890,
            },
        )
        self.assertEqual(
            document["location"],
            {"map_id": "worldmap", "x": 17, "y": 39, "facing": "left"},
        )
        party = document["party"]
        self.assertEqual(
            party["active_character_keys"],
            ["Fiora", "Cerion"],
        )
        self.assertEqual(set(party["character_states"]), {"Fiora", "Cerion", "Alvan"})
        fiora = party["character_states"]["Fiora"]
        self.assertIs(fiora["has_joined"], True)
        self.assertEqual(
            set(fiora["equipment"]),
            {"RIGHT", "LEFT", "HEAD", "BODY", "ARM"},
        )
        self.assertEqual(len(fiora["proficiencies"]), 12)
        self.assertEqual(
            fiora["ability_bonuses"],
            {"strength": 0, "agility": 0, "magic": 0},
        )
        self.assertEqual(fiora["event_spell_keys"], [])
        self.assertEqual(document["event_flags"], ["fairy_saved", "prologue_complete"])
        self.assertEqual(document["visited_site_ids"], ["sample_town"])
        self.assertEqual(
            document["opened_treasures"],
            [{"map_id": "nectar_forest", "treasure_id": "entrance_potion"}],
        )
        self.assertEqual(
            document["monster_records"],
            {
                "Abaddon": {"revealed_field_keys": ["identified_defeat"]},
                "Giant Spider": {
                    "revealed_field_keys": [
                        "FIRE",
                        "profile",
                        "treasure_acquired",
                    ]
                }
            },
        )
        self.assertEqual(
            document["logs"],
            [
                {"text_key": "shop.greeting", "arguments": {"COUNT": 2}},
                {"message_id": "sample.greeting", "arguments": {}},
            ],
        )
        self.assertNotIn("automapping", document)
        self.assertNotIn("important_items", document)
        self.assertNotIn("world_progression", document)

    def test_repository_writes_all_manual_slots_and_reads_preview_only(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repository = SaveRepository(Path(directory))
            document = self.save_document()

            summary = repository.save(SAVE_SLOT_COUNT, document)

            self.assertEqual(summary.slot, SAVE_SLOT_COUNT)
            self.assertTrue(summary.occupied)
            self.assertEqual(summary.saved_at, "2026-09-04T12:34:56+09:00")
            self.assertEqual(
                summary.party_character_keys,
                ("Fiora", "Cerion"),
            )
            self.assertEqual(summary.dead_character_keys, ())
            self.assertEqual(summary.map_id, "worldmap")
            self.assertEqual(
                json.loads(repository.slot_path(SAVE_SLOT_COUNT).read_text()),
                document,
            )
            self.assertFalse(
                repository.slot_path(SAVE_SLOT_COUNT).with_suffix(".json.tmp").exists()
            )
            summaries = repository.summaries()
            self.assertEqual(len(summaries), SAVE_SLOT_COUNT)
            self.assertFalse(summaries[0].occupied)
            self.assertEqual(summaries[-1], summary)

    def test_preview_reads_legacy_locations_and_tolerates_invalid_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repository = SaveRepository(Path(directory))
            for version in (1, 2, SAVE_FORMAT_VERSION):
                document = self.save_document()
                self.set_save_version(document, version)
                for location in (
                    {"map_id": "forest_nector"},
                    None, {}, {"map_id": ""}, {"map_id": 123},
                ):
                    with self.subTest(version=version, location=location):
                        document["location"] = location
                        repository.slot_path(1).write_text(json.dumps(document))
                        summary = repository.summary(1)
                        self.assertTrue(summary.occupied)
                        self.assertEqual(summary.party_character_keys, ("Fiora", "Cerion"))
                        self.assertEqual(
                            summary.map_id,
                            "forest_nector" if location == {"map_id": "forest_nector"} else None,
                        )

    def test_autosave_uses_slot_zero_and_cannot_be_deleted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repository = SaveRepository(Path(directory))
            document = self.save_document()

            summary = repository.save(AUTO_SAVE_SLOT, document)

            self.assertEqual(summary.slot, AUTO_SAVE_SLOT)
            self.assertEqual(repository.load(AUTO_SAVE_SLOT), document)
            self.assertEqual(repository.summary(AUTO_SAVE_SLOT), summary)
            self.assertEqual(len(repository.summaries()), SAVE_SLOT_COUNT)
            self.assertTrue(repository.slot_path(AUTO_SAVE_SLOT).exists())
            with self.assertRaises(ValueError):
                repository.delete(AUTO_SAVE_SLOT)
            self.assertTrue(repository.slot_path(AUTO_SAVE_SLOT).exists())

    def test_repository_preview_derives_dead_active_members_from_saved_hp(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repository = SaveRepository(Path(directory))
            document = self.save_document()
            states = document["party"]["character_states"]
            states["Fiora"]["hp"] = 0
            states["Cerion"]["hp"] = 0
            states["Alvan"]["hp"] = 0

            summary = repository.save(1, document)

            self.assertEqual(
                summary.dead_character_keys,
                ("Fiora", "Cerion"),
            )

    def test_corrupt_slot_remains_occupied_without_preview_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repository = SaveRepository(Path(directory))
            repository.slot_path(2).write_text("not-json", encoding="utf-8")

            summary = repository.summary(2)

            self.assertTrue(summary.occupied)
            self.assertIsNone(summary.saved_at)
            self.assertEqual(summary.party_character_keys, ())

    def test_repository_rejects_non_current_write_document(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repository = SaveRepository(Path(directory))
            with self.assertRaises(SaveSystemError):
                repository.save(1, {"format_version": 2})
            with self.assertRaises(SaveSystemError):
                repository.save(1, {"format_version": 1})
            self.assertFalse(repository.slot_path(1).exists())

    def test_restores_complete_state_and_rederives_internal_levels(self) -> None:
        document = self.save_document()

        restored = restore_save_document(
            document,
            character_records=load_mock_character_records(),
            items=self.items,
            skills=self.skills,
        )

        self.assertEqual(restored.save_data.gold, 123)
        self.assertEqual(restored.save_data.encounter_count, 83)
        self.assertEqual(restored.save_data.monster_level, 7)
        self.assertEqual(restored.save_data.difficulty, Difficulty.HARD)
        self.assertEqual(restored.save_data.play_time_frames, 890)
        self.assertEqual(
            restored.save_data.monster_records,
            {
                "Abaddon": {MONSTER_IDENTIFIED_DEFEAT_FIELD_KEY},
                "Giant Spider": {
                    "FIRE",
                    "profile",
                    "treasure_acquired",
                }
            },
        )
        self.assertEqual(
            [member.definition.key for member in restored.active_party],
            ["Fiora", "Cerion"],
        )
        self.assertEqual(set(restored.character_states), {"Fiora", "Cerion", "Alvan"})
        self.assertEqual(restored.map_id, "worldmap")
        self.assertEqual(restored.position, FieldPosition(17, 39))
        self.assertIs(restored.facing, Direction.LEFT)
        round_tripped = create_save_document(
            save_data=restored.save_data,
            active_party=restored.active_party,
            character_states=restored.character_states,
            inventory=restored.inventory,
            map_id=restored.map_id,
            position=restored.position,
            facing=restored.facing,
            saved_at=datetime.fromisoformat(document["saved_at"]),
        )
        self.assertEqual(round_tripped["progress"]["play_time_frames"], 890)
        self.assertEqual(round_tripped["progress"]["monster_level"], 7)
        for key, state in round_tripped["party"]["character_states"].items():
            saved_state = document["party"]["character_states"][key]
            self.assertEqual(
                (state["hp"], state["max_hp"]),
                (saved_state["hp"], saved_state["max_hp"]),
            )
            self.assertEqual(
                state["internal_level"],
                internal_level_for_experience(
                    document["progress"]["experience"]
                    + state["experience_offset"]
                ),
            )

    def test_migrates_version_one_member_level_to_an_experience_offset(self) -> None:
        document = self.save_document()
        self.set_save_version(document, 1)
        for state in document["party"]["character_states"].values():
            del state["experience_offset"]
            del state["has_joined"]

        restored = restore_save_document(
            document,
            character_records=load_mock_character_records(),
            items=self.items,
            skills=self.skills,
        )

        for member in restored.character_states.values():
            saved_level = document["party"]["character_states"][
                member.definition.key
            ]["internal_level"]
            self.assertEqual(member.internal_level, saved_level)
            self.assertEqual(
                member.experience_offset,
                required_experience_for_level(saved_level)
                - restored.save_data.experience,
            )
            self.assertTrue(member.has_joined)
        self.assertEqual(restored.character_states["Fiora"].experience_offset, 0)

    def test_migrates_legacy_fiora_offset_without_changing_member_experience(self) -> None:
        document = self.save_document()
        self.set_save_version(document, 3)
        states = document["party"]["character_states"]
        for state in states.values():
            del state["has_joined"]
        states["Fiora"]["experience_offset"] = 1000
        states["Alvan"]["experience_offset"] = -200

        restored = restore_save_document(
            document, character_records=load_mock_character_records(),
            items=self.items, skills=self.skills,
        )

        self.assertEqual(restored.save_data.experience, 1456)
        self.assertEqual(restored.character_states["Fiora"].experience_offset, 0)
        self.assertEqual(restored.character_states["Alvan"].experience_offset, -1200)
        self.assertTrue(restored.character_states["Alvan"].has_joined)
        self.assertNotIn(restored.character_states["Alvan"], restored.active_party)
        self.assertEqual(states["Fiora"]["experience_offset"], 1000)

    def test_restores_membership_flag_and_negative_experience_offset(self) -> None:
        document = self.save_document()
        states = document["party"]["character_states"]
        states["Cerion"]["experience_offset"] = -200
        states["Alvan"]["has_joined"] = False
        records = load_mock_character_records()

        restored = restore_save_document(
            document, character_records=records, items=self.items, skills=self.skills,
        )

        self.assertEqual(restored.character_states["Cerion"].experience_offset, -200)
        self.assertFalse(restored.character_states["Alvan"].has_joined)

        states["Cerion"]["has_joined"] = False
        with self.assertRaisesRegex(SaveSystemError, "active party members must have joined"):
            restore_save_document(
                document, character_records=records, items=self.items, skills=self.skills,
            )

    def test_departure_level_survives_save_and_legacy_saves_start_at_loaded_level(self) -> None:
        kwargs = dict(
            character_records=load_mock_character_records(), items=self.items, skills=self.skills,
        )
        initial = restore_save_document(self.save_document(), **kwargs)
        party = PartySystem(
            **kwargs, active_party=initial.active_party, character_states=initial.character_states,
        )
        party.join("Alvan", shared_experience=initial.save_data.experience)
        alvan = party.active_party[-1]
        departure_level = alvan.internal_level
        sword = alvan.proficiency(ProficiencyKind.SWORD)
        sword.level, sword.progress = 2, 95
        party.leave("Alvan")
        new_level = departure_level + 3
        shared_experience = required_experience_for_level(new_level) - alvan.experience_offset
        initial.save_data.experience = shared_experience
        alvan.refresh_internal_level(shared_experience)

        document = create_save_document(
            save_data=initial.save_data, active_party=party.active_party,
            character_states=party.character_states, inventory=initial.inventory,
            map_id=initial.map_id, position=initial.position, facing=initial.facing,
        )
        states = document["party"]["character_states"]
        self.assertEqual(states["Alvan"]["departure_level"], departure_level)
        self.assertEqual(states["Alvan"]["internal_level"], new_level)
        loaded = restore_save_document(document, **kwargs)
        restored_party = PartySystem(
            **kwargs, active_party=loaded.active_party, character_states=loaded.character_states,
        )
        restored_party.join("Alvan", shared_experience=loaded.save_data.experience)
        restored_sword = restored_party.active_party[-1].proficiency(ProficiencyKind.SWORD)
        self.assertEqual((restored_sword.level, restored_sword.progress), (3, 18))

        self.set_save_version(document, 4)
        for state in states.values():
            del state["departure_level"]
        legacy = restore_save_document(document, **kwargs)
        legacy_alvan = legacy.character_states["Alvan"]
        self.assertEqual(legacy_alvan.departure_level, new_level)
        legacy_party = PartySystem(
            **kwargs, active_party=legacy.active_party, character_states=legacy.character_states,
        )
        legacy_party.join("Alvan", shared_experience=legacy.save_data.experience)
        legacy_sword = legacy_alvan.proficiency(ProficiencyKind.SWORD)
        self.assertEqual((legacy_sword.level, legacy_sword.progress), (2, 95))

    def test_save_restores_stored_point_levels_even_when_max_points_are_ambiguous(self) -> None:
        records = load_mock_character_records()
        fiora_record = next(record for record in records if record["name_en"] == "Fiora")
        fiora_record.update(base_hp=40, base_mp=10)
        kwargs = dict(character_records=records, items=self.items, skills=self.skills)
        document = self.save_document()
        document["progress"]["experience"] = required_experience_for_level(10)
        state = document["party"]["character_states"]["Fiora"]
        # Spell level 1 gives the same maximum MP at internal levels 7 and 8.
        state.update(
            internal_level=10, hp_applied_level=8, mp_applied_level=7,
            hp=1, max_hp=81, max_hp_boost=3, mp=2, max_mp=13, max_mp_boost=3,
        )

        loaded = restore_save_document(document, **kwargs)
        fiora = loaded.active_party[0]
        self.assertEqual((fiora.hp_applied_level, fiora.mp_applied_level), (8, 7))
        self.assertEqual((fiora.hp, fiora.max_hp, fiora.mp, fiora.max_mp), (1, 81, 2, 13))

        resaved = create_save_document(
            save_data=loaded.save_data, active_party=loaded.active_party,
            character_states=loaded.character_states, inventory=loaded.inventory,
            map_id=loaded.map_id, position=loaded.position, facing=loaded.facing,
        )
        self.assertEqual(resaved["format_version"], SAVE_FORMAT_VERSION)
        reloaded = restore_save_document(resaved, **kwargs).active_party[0]
        self.assertEqual((reloaded.hp_applied_level, reloaded.mp_applied_level), (8, 7))
        self.assertEqual((reloaded.hp, reloaded.max_hp, reloaded.mp, reloaded.max_mp), (1, 81, 2, 13))

    def test_save_without_applied_point_levels_requires_offline_conversion(self) -> None:
        for version in (5, SAVE_FORMAT_VERSION):
            with self.subTest(version=version):
                document = self.save_document()
                self.set_save_version(document, version)
                del document["party"]["character_states"]["Fiora"]["hp_applied_level"]
                with self.assertRaisesRegex(SaveSystemError, "missing applied HP/MP levels"):
                    restore_save_document(
                        document, character_records=load_mock_character_records(),
                        items=self.items, skills=self.skills,
                    )

    def test_monster_level_round_trips_through_manual_and_auto_slots(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            for level in range(2, 10):
                for slot in (AUTO_SAVE_SLOT, 1):
                    with self.subTest(level=level, slot=slot):
                        repository = SaveRepository(Path(directory))
                        repository.save(slot, self.save_document(monster_level=level))
                        document = SaveRepository(Path(directory)).load(slot)
                        restored = restore_save_document(
                            document, character_records=load_mock_character_records(),
                            items=self.items, skills=self.skills,
                        )
                        self.assertEqual(restored.save_data.monster_level, level)

    def test_legacy_saves_without_monster_level_default_to_two(self) -> None:
        for version in (1, 2, SAVE_FORMAT_VERSION):
            with self.subTest(version=version):
                document = self.save_document()
                self.set_save_version(document, version)
                del document["progress"]["monster_level"]
                if version == 1:
                    for state in document["party"]["character_states"].values():
                        del state["experience_offset"]
                restored = restore_save_document(
                    document, character_records=load_mock_character_records(),
                    items=self.items, skills=self.skills,
                )
                self.assertEqual(restored.save_data.monster_level, 2)
                self.assertNotIn("monster_level", document["progress"])

    def test_sub_pc_limit_round_trips_and_defaults_for_existing_saves(self) -> None:
        def restore(data):
            return restore_save_document(
                data, character_records=load_mock_character_records(),
                items=self.items, skills=self.skills,
            )

        document = self.save_document()
        del document["progress"]["sub_pc_limit"]
        self.assertEqual(restore(document).save_data.sub_pc_limit, 3)
        with tempfile.TemporaryDirectory() as directory:
            repository = SaveRepository(Path(directory))
            for slot, limit in ((AUTO_SAVE_SLOT, 2), (1, 5)):
                repository.save(slot, self.save_document(sub_pc_limit=limit))
                self.assertEqual(restore(repository.load(slot)).save_data.sub_pc_limit, limit)
        for value in (None, True, "3", 3.0, 1, 6):
            with self.subTest(value=value):
                document["progress"]["sub_pc_limit"] = value
                with self.assertRaisesRegex(SaveSystemError, "progress.sub_pc_limit"):
                    restore(document)

    def test_party_member_limit_round_trips_and_defaults_for_existing_saves(self) -> None:
        catalog = {"character_records": load_mock_character_records(),
                   "items": self.items, "skills": self.skills}
        document = self.save_document()
        del document["progress"]["party_member_limit"]
        self.assertEqual(restore_save_document(document, **catalog).save_data.party_member_limit, 6)
        with tempfile.TemporaryDirectory() as directory:
            repository = SaveRepository(Path(directory))
            for slot, limit in ((1, 5), (AUTO_SAVE_SLOT, 1)):
                repository.save(slot, self.save_document(party_member_limit=limit))
                restored = restore_save_document(repository.load(slot), **catalog)
                self.assertEqual(restored.save_data.party_member_limit, limit)
                self.assertEqual(len(restored.active_party), 2)
        for invalid in (None, True, "5", 5.0, 0, 7):
            with self.subTest(value=invalid):
                document["progress"]["party_member_limit"] = invalid
                with self.assertRaisesRegex(SaveSystemError, "progress.party_member_limit"):
                    restore_save_document(document, **catalog)

    def test_departure_lock_round_trips_and_legacy_saves_use_character_defaults(self) -> None:
        catalog = {"character_records": load_mock_character_records(),
                   "items": self.items, "skills": self.skills}
        document = self.save_document()
        del document["party"]["departure_locked_character_keys"]
        initial = restore_save_document(document, **catalog)
        self.assertEqual(initial.save_data.departure_locked_character_keys, {"Cerion", "Iris", "Elika"})
        self.assertNotIn("Iris", initial.character_states)

        for keys in ({"Elika", "Cress"}, set()):
            with self.subTest(keys=keys):
                initial.save_data.departure_locked_character_keys = keys
                current = create_save_document(
                    save_data=initial.save_data, active_party=initial.active_party,
                    character_states=initial.character_states, inventory=initial.inventory,
                    map_id=initial.map_id, position=initial.position, facing=initial.facing,
                )
                self.assertEqual(current["party"]["departure_locked_character_keys"], sorted(keys))
                self.assertEqual(restore_save_document(current, **catalog).save_data.departure_locked_character_keys, keys)
        for value in (None, [1], ["Iris", "Iris"], ["Missing"]):
            with self.subTest(value=value):
                document["party"]["departure_locked_character_keys"] = value
                with self.assertRaisesRegex(SaveSystemError, "party.departure_locked_character_keys"):
                    restore_save_document(document, **catalog)

    def test_hideout_flag_and_waiting_member_round_trip(self) -> None:
        catalog = {"character_records": load_mock_character_records(),
                   "items": self.items, "skills": self.skills}
        initial = restore_save_document(self.save_document(sub_pc_limit=2), **catalog)
        self.assertNotIn(HIDEOUT_ENABLED, initial.save_data.event_flags)
        initial.save_data.event_flags.add(HIDEOUT_ENABLED)
        party = PartySystem(
            **catalog, active_party=initial.active_party,
            character_states=initial.character_states,
        )
        for key in ("Liza", "Kasumi"):
            party.join(
                key, shared_experience=initial.save_data.experience,
                sub_pc_limit=initial.save_data.sub_pc_limit, send_overflow_to_hideout=True,
            )
        initial.save_data.hideout_eligible_character_keys.update({"Fiora", "Kasumi", "Iris"})
        document = create_save_document(
            save_data=initial.save_data, active_party=party.active_party,
            character_states=party.character_states, inventory=initial.inventory,
            map_id=initial.map_id, position=initial.position, facing=initial.facing,
        )
        loaded = restore_save_document(document, **catalog)
        self.assertIn(HIDEOUT_ENABLED, loaded.save_data.event_flags)
        self.assertEqual(document["party"]["hideout_eligible_character_keys"], ["Fiora", "Iris", "Kasumi"])
        self.assertEqual(loaded.save_data.hideout_eligible_character_keys, {"Fiora", "Iris", "Kasumi"})
        self.assertEqual([m.definition.key for m in loaded.active_party], ["Fiora", "Cerion", "Liza"])
        waiting = loaded.character_states["Kasumi"]
        self.assertTrue(waiting.has_joined)
        self.assertEqual(waiting.departure_level, party.character_states["Kasumi"].departure_level)

    def test_missing_hideout_eligibility_migrates_old_playthrough_and_keeps_explicit_values(self) -> None:
        catalog = {"character_records": load_mock_character_records(), "items": self.items, "skills": self.skills}
        members = load_mock_party(self.items, self.skills, character_keys=("Fiora", "Elika", "Cress"))
        for member in members[1:]:
            member.record_departure()
        document = create_save_document(
            save_data=SaveData(event_flags={HIDEOUT_ENABLED}), active_party=members[:1],
            character_states={member.definition.key: member for member in members},
            inventory=InventorySystem(self.items), playthrough=True,
        )
        explicit = restore_save_document(document, **catalog).save_data
        self.assertEqual(explicit.hideout_eligible_character_keys, set())
        self.assertNotIn("Elika", explicit.departure_locked_character_keys)

        for value in (None, [1], ["Elika", "Elika"], ["Unknown"]):
            with self.subTest(value=value):
                document["party"]["hideout_eligible_character_keys"] = value
                with self.assertRaisesRegex(SaveSystemError, "party.hideout_eligible_character_keys"):
                    restore_save_document(document, **catalog)
        del document["party"]["hideout_eligible_character_keys"]
        legacy = restore_save_document(document, **catalog).save_data
        self.assertEqual(legacy.hideout_eligible_character_keys, {"Fiora", "Elika"})
        self.assertIn("Elika", legacy.departure_locked_character_keys)

        document["event_flags"] = []
        before_unlock = restore_save_document(document, **catalog).save_data
        self.assertEqual(before_unlock.hideout_eligible_character_keys, set())

    def test_invalid_saved_monster_levels_are_rejected(self) -> None:
        for value in (None, True, "2", 2.0, -1, 0, 1, 10):
            with self.subTest(value=value):
                document = self.save_document()
                document["progress"]["monster_level"] = value
                with self.assertRaisesRegex(SaveSystemError, "progress.monster_level"):
                    restore_save_document(
                        document, character_records=load_mock_character_records(),
                        items=self.items, skills=self.skills,
                    )

    def test_legacy_version_one_save_defaults_missing_encounter_count(self) -> None:
        document = self.save_document()
        self.set_save_version(document, 1)
        del document["progress"]["encounter_count"]
        del document["progress"]["encounter_half_point"]

        restored = restore_save_document(
            document,
            character_records=load_mock_character_records(),
            items=self.items,
            skills=self.skills,
        )

        self.assertEqual(restored.save_data.encounter_count, 0)
        self.assertFalse(restored.save_data.encounter_half_point)

    def test_restores_encounter_half_point_and_defaults_older_documents(self) -> None:
        document = self.save_document(encounter_half_point=True)
        self.assertIs(document["progress"]["encounter_half_point"], True)
        catalog = {
            "character_records": load_mock_character_records(),
            "items": self.items,
            "skills": self.skills,
        }
        restored = restore_save_document(document, **catalog).save_data
        self.assertEqual(restored.encounter_count, 83)
        self.assertTrue(restored.encounter_half_point)

        del document["progress"]["encounter_half_point"]
        self.assertFalse(restore_save_document(document, **catalog).save_data.encounter_half_point)

    def test_repository_loads_and_deletes_slot_document(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repository = SaveRepository(Path(directory))
            document = self.save_document()
            repository.save(3, document)

            self.assertEqual(repository.load(3), document)
            repository.delete(3)

            self.assertFalse(repository.slot_path(3).exists())
            self.assertFalse(repository.summary(3).occupied)
            with self.assertRaises(SaveSystemError):
                repository.load(3)

    def test_permanent_growth_round_trips_active_and_departed_members_in_all_versions(self) -> None:
        for version in (1, 2, SAVE_FORMAT_VERSION):
            with self.subTest(version=version):
                document = self.save_document()
                self.set_save_version(document, version)
                for current in document["party"]["character_states"].values():
                    current["ability_bonuses"] = {"strength": 1, "agility": 2, "magic": 3}
                restored = restore_save_document(
                    document, character_records=load_mock_character_records(),
                    items=self.items, skills=self.skills,
                )
                for member in restored.character_states.values():
                    self.assertEqual(member.ability_bonuses, AbilityBonuses(1, 2, 3))
                    for ability in Ability:
                        expected = min(32, getattr(member.definition.base_abilities, ability.value)
                                       + getattr(member.ability_bonuses, ability.value)
                                       + sum(getattr(item, f"{ability.value}_modifier")
                                             for item in member.equipment.equipped_items()))
                        self.assertEqual(getattr(member.adjusted_abilities, ability.value), expected)
                saved = create_save_document(
                    save_data=restored.save_data, active_party=restored.active_party,
                    character_states=restored.character_states,
                    inventory=restored.inventory, map_id=restored.map_id,
                    position=restored.position, facing=restored.facing,
                )
                for key, member in restored.character_states.items():
                    self.assertEqual(saved["party"]["character_states"][key]["ability_bonuses"],
                                     {"strength": 1, "agility": 2, "magic": 3})

    def test_invalid_permanent_growth_save_data_is_rejected(self) -> None:
        for bonuses in (
            {}, {"strength": 0, "agility": 0},
            {"strength": 0, "agility": 0, "magic": 0, "other": 1},
            *({"strength": value, "agility": 0, "magic": 0}
              for value in (-1, True, "1", 1.5, 33, 32)),
        ):
            with self.subTest(bonuses=bonuses):
                document = self.save_document()
                document["party"]["character_states"]["Fiora"]["ability_bonuses"] = bonuses
                with self.assertRaises(SaveSystemError):
                    restore_save_document(
                        document, character_records=load_mock_character_records(),
                        items=self.items, skills=self.skills,
                    )

    @patch("ui.item_menu.play_se")
    def test_growth_items_used_from_menu_persist_with_consumed_inventory(self, _play) -> None:
        from input import InputButton, InputState
        from tests.ui_test_support import ItemMenuHarness
        from ui.item_menu import ItemSelectionPhase

        menu = ItemMenuHarness()
        target = menu.party[0]
        points_before = (target.hp, target.mp)
        max_hp_before, max_mp_before = target.max_hp, target.max_mp
        growth_items = (
            "FRUIT of STR", "FRUIT of AGI", "FRUIT of MAG",
            "EAN SI MEAT", "ELVEN'S ARCANUM",
        )
        for key in growth_items:
            menu.phase = ItemSelectionPhase.ITEM
            menu.selected_item_index = next(
                index for index, item in enumerate(menu.inventory) if item.key == key
            )
            menu.scroll_offset = menu.selected_item_index
            menu._build_item_windows()
            menu.update(InputState(confirm=InputButton(True, True)))
            menu.update(InputState(confirm=InputButton(True, True)))
            menu.update(InputState(confirm=InputButton(True, True)))
        document = create_save_document(
            save_data=SaveData(), active_party=menu.party,
            character_states={member.definition.key: member for member in menu.party},
            inventory=menu.inventory_system, map_id="worldmap",
            position=FieldPosition(17, 39), facing=Direction.LEFT,
        )
        with tempfile.TemporaryDirectory() as directory:
            repository = SaveRepository(Path(directory))
            repository.save(1, document)
            restored = restore_save_document(
                repository.load(1), character_records=load_mock_character_records(),
                items=self.items, skills=self.skills,
            )
        member = restored.character_states[target.definition.key]
        self.assertEqual(member.ability_bonuses, AbilityBonuses(1, 1, 1))
        self.assertEqual(member.adjusted_abilities, target.adjusted_abilities)
        self.assertEqual((member.hp, member.mp), points_before)
        self.assertEqual((member.max_hp, member.max_mp), (max_hp_before + 14, max_mp_before + 8))
        self.assertEqual((member.max_hp_boost, member.max_mp_boost), (14, 8))
        for key in growth_items:
            self.assertEqual(restored.inventory.quantity(key), 0)

        member.record_departure()
        member.refresh_rejoining_growth(required_experience_for_level(member.internal_level + 1))
        unboosted = replace(member, max_hp_boost=0, max_mp_boost=0)
        self.assertEqual((member.hp, member.mp), (member.max_hp, member.max_mp))
        self.assertEqual(member.max_hp, unboosted.calculated_max_hp() + 14)
        self.assertEqual(member.max_mp, unboosted.calculated_max_mp() + 8)

    def test_restore_rejects_corrupt_member_before_returning_state(self) -> None:
        document = self.save_document()
        document["party"]["character_states"]["Fiora"]["hp"] = -1

        with self.assertRaises(SaveSystemError):
            restore_save_document(
                document,
                character_records=load_mock_character_records(),
                items=self.items,
                skills=self.skills,
            )


if __name__ == "__main__":
    unittest.main()
