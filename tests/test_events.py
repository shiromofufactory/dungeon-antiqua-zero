from __future__ import annotations

import unittest

from app.event_flags import FIORA_AWAKENED, HIDEOUT_ENABLED
from app.input import Direction
from app.item import Item
from app.member import (
    EquipmentSlot,
    FormationRow,
    Member,
    ProficiencyAptitude,
    ProficiencyKind,
    required_experience_for_level,
)
from app.resources.events import EventCatalog, EventResourceError
from app.skill import Skill
from app.state import LaunchMode, SaveData
from app.systems import (
    BattleProgression,
    ChangeBrightnessEffect,
    EnemyProgressionData,
    StopBgmEffect,
    ResetGameEffect,
    ShakeScreenEffect,
    EventContext,
    EventRunner,
    EventRuntimeError,
    FaceActorEffect,
    FacePartyEffect,
    FlashScreenEffect,
    InventorySystem,
    MessageEffect,
    ItemReceivedEffect,
    JoinPartyChoiceEffect,
    MovePartyEffect,
    OpenShopEffect,
    PartySystem,
    PlaySeEffect,
    StartBattleEffect,
    WaitEffect,
)
from app.systems.events import JoinPartyReplacementEffect, LeavePartyChoiceEffect, NpcEquipmentReturnedEffect, PartyJoinedEffect, PartyLeftEffect, TrialPartyChoiceEffect
from app.systems.save import create_save_document, restore_save_document


def item_record(
    key: str, *, equip_type: str = "ITEM", subtype: str = "GENERAL"
) -> Item:
    return Item.from_record(
        {
            "name_en": key,
            "name_ja": key,
            "type1": equip_type,
            "type2": subtype,
            "price": 10,
            "atk": 0,
            "hit": 0,
            "dfc": 0,
            "eva": 0,
            "rst": 0,
            "tolerance": "",
        }
    )


def character_record(key: str, character_type: str) -> dict[str, object]:
    record: dict[str, object] = {
        "name_en": key,
        "name_ja": key,
        "type": character_type,
        "race": "FAIRY" if key == "Fiora" else "HUMAN",
        "gender": "FEMALE" if key == "Fiora" else "MALE",
        "skills": [],
        "lv_diff": 0,
        "base_hp": 40,
        "base_mp": 10,
        "base_str": 20,
        "base_agi": 20,
        "base_mag": 20,
        "face_x": 0,
        "face_y": 0,
        **{kind.value: 1 for kind in ProficiencyKind},
    }
    for slot in EquipmentSlot:
        record[f"equip_{slot.value.lower()}"] = ""
    return record


def runtime_document(commands: list[dict[str, object]]) -> dict[str, object]:
    return {
        "format_version": 1,
        "source_sha256": "0" * 64,
        "flags": ["sample.done"],
        "battles": {"guard": ["SLIME"]},
        "events": {"sample.run": {"commands": commands}},
    }


class EventRunnerTest(unittest.TestCase):
    def test_add_skill_waits_for_player_choice_and_preserves_it_through_save_and_rejoining(self) -> None:
        records = (*self.records, {**character_record("Cerion", "SUB"), "skills": ["Aim"]})
        skills = {
            key: Skill.from_record({"name_en": key, "command": command})
            for key, command in (("Aim", "AIM"), ("Focus", "FOCUS"), ("Reflect", ""))
        }
        self.party = PartySystem(
            character_records=records, items=self.items, skills=skills, active_party=self.party.active_party,
        )
        self.party.join("Cerion")
        self.party.leave("Cerion")

        fiora = {"command": "add_skill", "character_key": "Fiora"}
        cerion = {"command": "add_skill", "character_key": "Cerion"}
        runner = self.runner([
            {**fiora, "skill_key": "Reflect"}, cerion, cerion,
            {"command": "set_flag", "flag_id": "sample.done"},
        ])
        choice = runner.advance()
        self.assertEqual([skill.key for skill in choice.skills], ["Aim", "Focus", "Reflect"])
        self.assertEqual(choice.learnable_skill_keys, {"Aim", "Focus", "Reflect"})
        self.assertFalse(self.party.character_states["Fiora"].skills)
        self.assertIs(runner.advance(), choice)
        self.assertNotIn("sample.done", self.save_data.event_flags)
        runner.complete_skill_choice(choice, skill_key="Aim")
        choice = runner.advance()
        self.assertEqual([skill.key for skill in choice.skills], ["Aim", "Focus", "Reflect"])
        self.assertEqual(choice.learnable_skill_keys, {"Reflect"})
        for skill_key in ("Aim", "Focus"):
            with self.assertRaisesRegex(EventRuntimeError, "not an offered choice"):
                runner.complete_skill_choice(choice, skill_key=skill_key)
        self.assertIs(runner.advance(), choice)
        runner.complete_skill_choice(choice, skill_key="Reflect")
        self.assertIsNone(runner.advance())
        self.assertTrue(runner.is_complete)
        self.assertTrue(self.party.character_states["Fiora"].has_skill("Aim"))
        self.assertIn("sample.done", self.save_data.event_flags)
        self.assertFalse(self.party.contains("Cerion"))
        self.assertEqual([skill.key for skill in self.party.character_states["Cerion"].skills], ["Aim", "Reflect"])

        document = create_save_document(
            save_data=self.save_data, active_party=self.party.active_party,
            character_states=self.party.character_states, inventory=self.inventory, playthrough=True,
        )
        restored = restore_save_document(document, character_records=records, items=self.items, skills=skills)
        party = PartySystem(
            character_records=records, items=self.items, skills=skills,
            active_party=restored.active_party, character_states=restored.character_states,
        )
        party.join("Cerion")
        self.assertTrue(party.active_party[0].has_skill("Aim"))
        self.assertEqual([skill.key for skill in party.active_party[1].skills], ["Aim", "Reflect"])

    def test_reset_waits_after_message_and_discards_all_branch_continuations(self) -> None:
        for context in EventContext:
            with self.subTest(context=context):
                self.save_data.event_flags.clear()
                runner = self.runner([
                    {"command": "message", "message_id": "sample.end"},
                    {"command": "branch", "condition": {
                        "type": "not", "condition": {"type": "flag_set", "flag_id": "sample.done"},
                    }, "then": [
                        {"command": "reset_game"},
                        {"command": "set_flag", "flag_id": "sample.done"},
                    ], "else": []},
                    {"command": "set_flag", "flag_id": "sample.done"},
                ])
                runner.context = context
                message = runner.advance()
                self.assertEqual(message, MessageEffect("sample.end"))
                self.assertIs(runner.advance(), message)
                runner.complete_effect(message)
                reset = runner.advance()
                self.assertEqual(reset, ResetGameEffect())
                self.assertIs(runner.advance(), reset)
                runner.complete_effect(reset)
                self.assertIsNone(runner.advance())
                self.assertTrue(runner.is_complete)
                self.assertNotIn("sample.done", self.save_data.event_flags)

    def test_launch_mode_branches_in_field_and_battle_with_nested_conditions(self) -> None:
        for context in EventContext:
            for mode in LaunchMode:
                for target in LaunchMode:
                    with self.subTest(context=context, mode=mode, target=target):
                        condition = {"type": "all", "conditions": [
                            {"type": "any", "conditions": [{"type": "launch_mode", "mode": target.value}]},
                            {"type": "not", "condition": {"type": "flag_set", "flag_id": "sample.done"}},
                        ]}
                        catalog = EventCatalog.from_document(runtime_document([{
                            "command": "branch", "condition": condition,
                            "then": [{"command": "message", "message_id": "sample.matches"}],
                            "else": [{"command": "message", "message_id": "sample.other"}],
                        }]))
                        runner = EventRunner.from_catalog(
                            catalog, "sample.run", context=context,
                            save_data=self.save_data, party=self.party,
                            inventory=self.inventory, launch_mode=mode,
                        )
                        expected = "sample.matches" if mode is target else "sample.other"
                        self.assertEqual(runner.advance(), MessageEffect(expected))

    def test_bgm_stop_waits_for_audio_completion_before_following_commands(self) -> None:
        for context in EventContext:
            with self.subTest(context=context):
                self.save_data.event_flags.clear()
                runner = self.runner([
                    {"command": "stop_bgm"},
                    {"command": "set_flag", "flag_id": "sample.done"},
                ])
                runner.context = context
                effect = runner.advance()
                self.assertEqual(effect, StopBgmEffect())
                self.assertIs(runner.advance(), effect)
                self.assertNotIn("sample.done", self.save_data.event_flags)
                runner.complete_effect(effect)
                self.assertIsNone(runner.advance())
                self.assertIn("sample.done", self.save_data.event_flags)
        with self.assertRaises(EventResourceError):
            EventCatalog.from_document(runtime_document([{"command": "stop_bgm", "bgm_id": "da3-field"}]))

    def test_screen_effects_wait_for_completion_in_field_and_battle_events(self) -> None:
        for context in EventContext:
            with self.subTest(context=context):
                self.save_data.event_flags.clear()
                runner = self.runner([
                    {"command": "change_brightness", "percent": 0},
                    {"command": "shake_screen", "frames": 18},
                    {"command": "set_flag", "flag_id": "sample.done"},
                ])
                runner.context = context
                for expected in (ChangeBrightnessEffect(0), ShakeScreenEffect(18)):
                    effect = runner.advance()
                    self.assertEqual(effect, expected)
                    self.assertIs(runner.advance(), effect)
                    self.assertNotIn("sample.done", self.save_data.event_flags)
                    runner.complete_effect(effect)
                self.assertIsNone(runner.advance())
                self.assertIn("sample.done", self.save_data.event_flags)

    def test_screen_effect_loader_rejects_invalid_fields_and_values(self) -> None:
        for command in (
            *({"command": "change_brightness", "percent": value} for value in (None, True, False, 0.0, 25.0, "50", -25, 26, 125)),
            *({"command": "shake_screen", "frames": value} for value in (None, True, 6.0, "6", 0, -6, 7)),
            {"command": "change_brightness"}, {"command": "shake_screen"},
            {"command": "change_brightness", "percent": 50, "frames": 6},
            {"command": "shake_screen", "frames": 6, "direction": "up"},
        ):
            with self.subTest(command=command), self.assertRaises(EventResourceError):
                EventCatalog.from_document(runtime_document([command]))

    def test_give_item_adds_all_items_once_before_waiting_for_notification(self) -> None:
        for context in EventContext:
            with self.subTest(context=context):
                self.inventory = InventorySystem(self.items)
                self.save_data.event_flags.clear()
                runner = self.runner([
                    {"command": "give_item", "item_key": "POTION", "quantity": 3, "show_message": True},
                    {"command": "set_flag", "flag_id": "sample.done"},
                ])
                runner.context = context
                effect = runner.advance()
                self.assertEqual(effect, ItemReceivedEffect("POTION"))
                self.assertEqual(self.inventory.quantity("POTION"), 3)
                self.assertIs(runner.advance(), effect)
                self.assertEqual(self.inventory.quantity("POTION"), 3)
                self.assertNotIn("sample.done", self.save_data.event_flags)
                runner.complete_effect(effect)
                self.assertIsNone(runner.advance())
                self.assertEqual(self.inventory.quantity("POTION"), 3)
                self.assertIn("sample.done", self.save_data.event_flags)

    def test_give_item_without_notification_finishes_immediately(self) -> None:
        for option in ({}, {"show_message": False}):
            with self.subTest(option=option):
                runner = self.runner([{"command": "give_item", "item_key": "POTION", "quantity": 2, **option}])
                self.assertIsNone(runner.advance())
                self.assertTrue(runner.is_complete)

    def test_give_item_over_capacity_never_emits_a_success_notification(self) -> None:
        self.inventory.add("POTION", 98)
        runner = self.runner([
            {"command": "give_item", "item_key": "POTION", "quantity": 2, "show_message": True},
            {"command": "set_flag", "flag_id": "sample.done"},
        ])
        with self.assertRaisesRegex(EventRuntimeError, "item capacity exceeded"):
            runner.advance()
        self.assertEqual(self.inventory.quantity("POTION"), 98)
        self.assertNotIn("sample.done", self.save_data.event_flags)

    def test_runtime_loader_requires_boolean_give_item_message_option(self) -> None:
        for value in (None, 0, 1, "on", "false"):
            with self.subTest(value=value), self.assertRaises(EventResourceError):
                EventCatalog.from_document(runtime_document([{
                    "command": "give_item", "item_key": "POTION", "quantity": 1, "show_message": value,
                }]))
        with self.assertRaises(EventResourceError):
            EventCatalog.from_document(runtime_document([{
                "command": "take_item", "item_key": "POTION", "quantity": 1, "show_message": True,
            }]))

    def test_wait_delays_following_command_in_field_and_battle_events(self) -> None:
        for context in EventContext:
            with self.subTest(context=context):
                self.save_data.event_flags.clear()
                runner = self.runner([
                    {"command": "wait", "frames": 12},
                    {"command": "set_flag", "flag_id": "sample.done"},
                ])
                runner.context = context
                effect = runner.advance()
                self.assertEqual(effect, WaitEffect(12))
                self.assertIs(runner.advance(), effect)
                self.assertNotIn("sample.done", self.save_data.event_flags)
                runner.complete_effect(effect)
                self.assertIsNone(runner.advance())
                self.assertIn("sample.done", self.save_data.event_flags)

    def test_runtime_loader_rejects_invalid_wait_frames(self) -> None:
        for frames in (None, 0, -6, 1, 7, 6.0, True, "6"):
            with self.subTest(frames=frames), self.assertRaises(EventResourceError):
                EventCatalog.from_document(runtime_document([{"command": "wait", "frames": frames}]))
        for command in ({"command": "wait"}, {"command": "wait", "frames": 6, "steps": 1}):
            with self.subTest(command=command), self.assertRaises(EventResourceError):
                EventCatalog.from_document(runtime_document([command]))

    def test_facing_effects_run_in_order_before_the_following_command(self) -> None:
        runner = self.runner([
            {"command": "face_party", "direction": "right"},
            {"command": "face_actor", "actor_id": "elder", "direction": "up"},
            {"command": "set_flag", "flag_id": "sample.done"},
        ])
        for expected in (FacePartyEffect(Direction.RIGHT), FaceActorEffect("elder", Direction.UP)):
            effect = runner.advance()
            self.assertEqual(effect, expected)
            self.assertIs(runner.advance(), effect)
            self.assertNotIn("sample.done", self.save_data.event_flags)
            runner.complete_effect(effect)
        self.assertIsNone(runner.advance())
        self.assertIn("sample.done", self.save_data.event_flags)

    def test_facing_commands_reject_battle_context(self) -> None:
        for command in (
            {"command": "face_party", "direction": "left"},
            {"command": "face_actor", "actor_id": "elder", "direction": "down"},
        ):
            with self.subTest(command=command):
                runner = self.runner([command])
                runner.context = EventContext.BATTLE
                with self.assertRaisesRegex(EventRuntimeError, "only available in field"):
                    runner.advance()

    def test_runtime_loader_rejects_invalid_facing_commands(self) -> None:
        for command in (
            {"command": "face_party", "direction": "north"},
            {"command": "face_party", "direction": "up", "steps": 1},
            {"command": "face_actor", "direction": "up"},
            {"command": "face_actor", "actor_id": "Bad ID", "direction": "up"},
        ):
            with self.subTest(command=command), self.assertRaises(EventResourceError):
                EventCatalog.from_document(runtime_document([command]))

    def test_flash_screen_waits_before_following_command(self) -> None:
        runner = self.runner([
            {"command": "flash_screen", "color": "white"},
            {"command": "set_flag", "flag_id": "sample.done"},
        ])

        effect = runner.advance()
        self.assertEqual(effect, FlashScreenEffect("white"))
        self.assertIs(runner.advance(), effect)
        self.assertNotIn("sample.done", self.save_data.event_flags)
        runner.complete_effect(effect)
        self.assertIsNone(runner.advance())
        self.assertIn("sample.done", self.save_data.event_flags)

    def test_runtime_loader_rejects_unknown_flash_color(self) -> None:
        document = runtime_document([{"command": "flash_screen", "color": "red"}])
        with self.assertRaises(EventResourceError):
            EventCatalog.from_document(document)

    def test_empty_then_runs_else_only_while_flag_is_off(self) -> None:
        commands = [{
            "command": "branch",
            "condition": {"type": "flag_set", "flag_id": "sample.done"},
            "then": [],
            "else": [
                {"command": "start_battle", "battle_id": "guard"},
                {"command": "set_flag", "flag_id": "sample.done"},
            ],
        }]
        runner = self.runner(commands)

        effect = runner.advance()
        self.assertEqual(effect, StartBattleEffect("guard"))
        runner.complete_effect(effect)
        self.assertIsNone(runner.advance())
        self.assertIn("sample.done", self.save_data.event_flags)

        next_runner = self.runner(commands)
        self.assertIsNone(next_runner.advance())
        self.assertTrue(next_runner.is_complete)

    def test_start_battle_waits_and_then_continues(self) -> None:
        runner = self.runner([
            {"command": "start_battle", "battle_id": "guard"},
            {"command": "set_flag", "flag_id": "sample.done"},
        ])

        effect = runner.advance()
        self.assertEqual(effect, StartBattleEffect("guard"))
        self.assertNotIn("sample.done", self.save_data.event_flags)
        runner.complete_effect(effect)
        self.assertIsNone(runner.advance())
        self.assertIn("sample.done", self.save_data.event_flags)

    def test_immediate_battle_start_requires_a_registered_trigger(self) -> None:
        document = runtime_document([])
        document["battle_start_events"] = {"guard": "sample.run"}
        self.assertFalse(EventCatalog.from_document(document).is_immediate_battle_start("guard"))
        document["immediate_battle_starts"] = ["guard"]
        self.assertTrue(EventCatalog.from_document(document).is_immediate_battle_start("guard"))
        for value in ("guard", ["other"], ["guard", "guard"]):
            document["immediate_battle_starts"] = value
            with self.assertRaises(EventResourceError):
                EventCatalog.from_document(document)

    def test_battle_start_trigger_resolves_event(self) -> None:
        document = runtime_document([])
        document["battle_start_events"] = {"guard": "sample.run"}

        catalog = EventCatalog.from_document(document)

        self.assertEqual(catalog.battle_start_event("guard"), "sample.run")
        self.assertIsNone(catalog.battle_start_event("other"))

    def setUp(self) -> None:
        self.records = (
            character_record("Fiora", "MAIN"),
            character_record("Alvan", "SUB"),
        )
        self.items = {"POTION": item_record("POTION")}
        fiora = Member.from_record(self.records[0], items=self.items, skills={})
        self.party = PartySystem(
            character_records=self.records,
            items=self.items,
            skills={},
            active_party=(fiora,),
        )
        self.inventory = InventorySystem(self.items)
        self.save_data = SaveData()

    def runner(
        self, commands: list[dict[str, object]], *, launch_mode: LaunchMode = LaunchMode.NORMAL,
        message_ids: tuple[str, ...] = (),
    ) -> EventRunner:
        catalog = EventCatalog.from_document(runtime_document(commands))
        return EventRunner.from_catalog(
            catalog,
            "sample.run",
            context=EventContext.FIELD,
            save_data=self.save_data,
            party=self.party,
            inventory=self.inventory,
            launch_mode=launch_mode,
            message_ids=message_ids,
        )

    def acknowledge_departure(self, runner, key):
        notice = runner.advance()
        self.assertIsInstance(notice, PartyLeftEffect)
        self.assertEqual(notice.member.definition.key, key)
        self.assertFalse(self.party.contains(key))
        runner.complete_effect(notice)

    def test_hide_join_message_keeps_replacement_dialogue_and_resumes(self):
        self.party = PartySystem(
            character_records=(*self.records, character_record("Sylpha", "SUB")),
            items=self.items, skills={}, active_party=self.party.active_party,
        )
        self.party.join("Alvan")
        self.save_data.party_member_limit = 2
        ids = ("sub_pc.alvan.leave", "sub_pc.sylpha.join")
        runner = self.runner([
            {"command": "join_party", "character_key": "Sylpha", "optional": True, "hide_join_message": True},
            {"command": "set_flag", "flag_id": "sample.done"},
        ], message_ids=ids)
        runner.complete_join_choice(runner.advance(), accepted=True)
        runner.complete_join_replacement(runner.advance(), replace_character_key="Alvan")
        for key in ids:
            if key == ids[1]:
                self.acknowledge_departure(runner, "Alvan")
            line = runner.advance()
            self.assertEqual(line, MessageEffect(key))
            runner.complete_effect(line)
        self.assertIsNone(runner.advance())
        self.assertIn("sample.done", self.save_data.event_flags)

    def test_npc_join_notifies_once_and_can_be_suppressed_per_command(self):
        self.prepare_npc_equipment()
        join = {"command": "join_party", "character_key": "Alvan"}
        runner = self.runner([
            {**join, "hide_join_message": True},
            {"command": "leave_party", "hide_leave_message": True, "character_key": "Alvan"},
            join, join,
        ])
        notice = runner.advance()
        self.assertIsInstance(notice, PartyJoinedEffect)
        self.assertEqual(notice.member.definition.key, "Alvan")
        runner.complete_effect(notice)
        self.assertIsNone(runner.advance())

    def test_replacement_dialogue_precedes_notice_and_abandon_ends_after_decline(self):
        self.party = PartySystem(
            character_records=(*self.records, character_record("TKG-48", "SUB")),
            items=self.items, skills={}, active_party=self.party.active_party,
        )
        self.party.join("Alvan")
        self.save_data.party_member_limit = 2
        commands = [
            {"command": "join_party", "character_key": "TKG-48", "optional": True},
            {"command": "set_flag", "flag_id": "sample.done"},
        ]
        ids = ("sub_pc.alvan.leave", "sub_pc.tkg_48.join", "sub_pc.tkg_48.decline")
        runner = self.runner(commands, message_ids=ids)
        runner.complete_join_choice(runner.advance(), accepted=True)
        runner.complete_join_replacement(runner.advance(), replace_character_key=None)
        decline = runner.advance()
        self.assertEqual(decline, MessageEffect(ids[2]))
        runner.complete_effect(decline)
        self.assertIsNone(runner.advance())
        self.assertNotIn("sample.done", self.save_data.event_flags)
        self.assertTrue(self.party.contains("Alvan"))

        reunion = "sub_pc.tkg_48.reunion"
        runner = self.runner(commands, message_ids=(*ids, reunion))
        line = runner.advance()
        self.assertEqual(line, MessageEffect(reunion))
        runner.complete_effect(line)
        runner.complete_join_choice(runner.advance(), accepted=True)
        runner.complete_join_replacement(runner.advance(), replace_character_key="Alvan")
        self.assertNotIn("sub_pc.tkg_48.declined", self.save_data.event_flags)
        for key in ids[:2]:
            if key == ids[1]:
                self.acknowledge_departure(runner, "Alvan")
            line = runner.advance()
            self.assertEqual(line, MessageEffect(key))
            self.assertIs(runner.advance(), line)
            runner.complete_effect(line)
        notice = runner.advance()
        self.assertIsInstance(notice, PartyJoinedEffect)
        self.assertNotIn("sample.done", self.save_data.event_flags)
        runner.complete_effect(notice)
        self.assertIsNone(runner.advance())
        self.assertIn("sample.done", self.save_data.event_flags)

    def test_reunion_uses_join_history_only_when_an_offer_is_possible(self):
        command = {"command": "join_party", "character_key": "Alvan", "optional": True}
        ids = ("sub_pc.alvan.reunion",)
        self.party.join("Alvan")
        self.assertIsNone(self.runner([command], message_ids=ids).advance())
        self.party.leave("Alvan")
        runner = self.runner([command], message_ids=ids)
        line = runner.advance()
        self.assertEqual(line, MessageEffect(ids[0]))
        runner.complete_effect(line)
        runner.complete_join_choice(runner.advance(), accepted=False)
        self.assertIsNone(runner.advance())
        self.assertIsInstance(self.runner([command]).advance(), JoinPartyChoiceEffect)
        self.save_data.hideout_eligible_character_keys.add("Alvan")
        self.assertIsNone(self.runner([command], message_ids=ids).advance())

    def test_optional_leave_line_only_before_hideout_and_on_actual_departure(self):
        ids = ("sub_pc.alvan.leave", "sub_pc.alvan.join")
        join = {"command": "join_party", "hide_join_message": True, "character_key": "Alvan"}
        leave = {"command": "leave_party", "hide_leave_message": True, "character_key": "Alvan"}
        self.assertIsNone(self.runner([join, leave, join], message_ids=ids).advance())
        for accepted, hideout in ((False, False), (True, False), (True, True)):
            if hideout:
                self.save_data.event_flags.add(HIDEOUT_ENABLED)
            runner = self.runner([join, {**leave, "optional": True}], message_ids=ids)
            runner.complete_leave_choice(runner.advance(), accepted=accepted)
            if accepted and not hideout:
                line = runner.advance()
                self.assertEqual(line, MessageEffect(ids[0]))
                runner.complete_effect(line)
            self.assertIsNone(runner.advance())
            self.assertEqual(self.party.contains("Alvan"), not accepted)

    def test_hideout_overflow_plays_join_before_hideout_notice(self):
        self.save_data.party_member_limit = 1
        self.save_data.event_flags.add(HIDEOUT_ENABLED)
        runner = self.runner([
            {"command": "join_party", "character_key": "Alvan", "optional": True},
        ], message_ids=("sub_pc.alvan.join", "sub_pc.alvan.leave"))
        runner.complete_join_choice(runner.advance(), accepted=True)
        line = runner.advance()
        self.assertEqual(line, MessageEffect("sub_pc.alvan.join"))
        runner.complete_effect(line)
        notice = runner.advance()
        self.assertEqual(notice, PartyJoinedEffect(self.party.character_states["Alvan"], sent_to_hideout=True))
        runner.complete_effect(notice)
        self.assertIsNone(runner.advance())
        self.assertFalse(self.party.contains("Alvan"))

    def test_immediate_hideout_join_can_suppress_notice(self):
        self.save_data.party_member_limit = 1
        self.save_data.event_flags.add(HIDEOUT_ENABLED)
        runner = self.runner([
            {"command": "join_party", "character_key": "Alvan", "hide_join_message": True},
        ])
        self.assertIsNone(runner.advance())
        self.assertIn("Alvan", self.save_data.hideout_eligible_character_keys)
        self.assertFalse(self.party.contains("Alvan"))

    def test_sub_pc_limit_counts_active_subs_and_can_be_changed_by_events(self) -> None:
        records = (*self.records, *(
            character_record(key, "SUB") for key in ("Cerion", "A", "B", "C", "D")
        ), character_record("Guest", "NPC"))
        self.party = PartySystem(
            character_records=records, items=self.items, skills={},
            active_party=self.party.active_party,
        )

        def join(key, **options):
            return {"command": "join_party", "character_key": key, **options}

        self.runner([
            {"command": "set_party_departure_lock", "character_key": "Cerion", "locked": True},
            *(join(key, hide_join_message=True) for key in ("Cerion", "A", "B", "Guest")),
        ]).advance()
        self.assertEqual(len(self.party.active_party), 5)
        runner = self.runner([
            join("Cerion"), join("C", limit_message_id="sample.full"),
            {"command": "set_flag", "flag_id": "sample.done"},
        ])
        replacement = runner.advance()
        self.assertIsInstance(replacement, JoinPartyReplacementEffect)
        self.assertEqual(replacement.message_id, "sample.full")
        self.assertEqual([member.definition.key for member in replacement.candidates], ["A", "B"])
        with self.assertRaisesRegex(EventRuntimeError, "character cannot be replaced"):
            runner.complete_join_replacement(replacement, replace_character_key="Cerion")
        self.assertTrue(self.party.contains("Cerion"))
        runner.complete_join_replacement(replacement, replace_character_key=None)
        self.assertIsNone(runner.advance())
        self.assertNotIn("C", self.party.character_states)
        self.assertFalse(self.save_data.event_flags)

        unlocked = self.runner([
            {"command": "set_party_departure_lock", "character_key": "Cerion", "locked": False},
            join("C"),
        ])
        replacement = unlocked.advance()
        self.assertEqual([member.definition.key for member in replacement.candidates], ["Cerion", "A", "B"])
        unlocked.complete_join_replacement(replacement, replace_character_key=None)
        self.assertIsNone(unlocked.advance())

        self.runner([{"command": "leave_party", "hide_leave_message": True, "character_key": "Guest"},
                     {"command": "set_sub_pc_limit", "delta": 2}, join("C", hide_join_message=True), join("D", hide_join_message=True)]).advance()
        self.assertEqual(len(self.party.active_party), 6)
        self.assertEqual(self.save_data.sub_pc_limit, 5)
        self.runner([{"command": "set_sub_pc_limit", "delta": -1},
                     {"command": "leave_party", "character_key": "D"}]).advance()
        departed = self.party.character_states["D"]
        runner = self.runner([join("D", optional=True)], launch_mode=LaunchMode.PLAYTHROUGH)
        choice = runner.advance()
        self.assertIsInstance(choice, JoinPartyChoiceEffect)
        runner.complete_join_choice(choice, accepted=True)
        replacement = runner.advance()
        self.assertIsInstance(replacement, JoinPartyReplacementEffect)
        self.assertIsNone(replacement.message_id)
        self.assertFalse(self.party.contains("D"))
        self.assertIsNotNone(departed.departure_level)
        runner.complete_join_replacement(replacement, replace_character_key="A")
        self.acknowledge_departure(runner, "A")
        notice = runner.advance()
        self.assertIsInstance(notice, PartyJoinedEffect)
        self.assertIs(notice.member, departed)
        runner.complete_effect(notice)
        self.assertIsNone(runner.advance())

    def test_liza_replacement_restriction_depends_on_invasion_report_and_incoming_type(self) -> None:
        records = (*self.records, character_record("Liza", "SUB"), character_record("Guest", "NPC"))
        reported, occupied, liberated = "valens.event_1", "riannor.event_2", "riannor.event_3"
        refusal = "sub_pc.liza.leave_disabled"
        self.save_data.party_member_limit = 2
        for flags, incoming, blocked in (
            (set(), "Alvan", False),
            ({occupied}, "Alvan", False),
            ({reported}, "Alvan", True),
            ({reported, occupied}, "Alvan", True),
            ({reported, occupied, liberated}, "Alvan", False),
            ({reported}, "Guest", False),
        ):
            with self.subTest(flags=flags, incoming=incoming):
                self.save_data.event_flags = flags
                self.party = PartySystem(
                    character_records=records, items=self.items, skills={},
                    active_party=(self.party.active_party[0],),
                )
                self.party.join("Liza")
                runner = self.runner([
                    {"command": "join_party", "character_key": incoming, "optional": True},
                    {"command": "set_flag", "flag_id": "sample.done"},
                ], message_ids=(refusal, "sub_pc.liza.leave"))
                runner.complete_join_choice(runner.advance(), accepted=True)
                replacement = runner.advance()
                runner.complete_join_replacement(replacement, replace_character_key="Liza")
                line = runner.advance()
                self.assertEqual(line, MessageEffect(refusal if blocked else "sub_pc.liza.leave"))
                runner.complete_effect(line)
                if blocked:
                    self.assertIs(runner.advance(), replacement)
                    self.assertNotIn("sub_pc.alvan.declined", self.save_data.event_flags)
                    runner.complete_join_replacement(replacement, replace_character_key=None)
                    self.assertIsNone(runner.advance())
                    self.assertIn("sub_pc.alvan.declined", self.save_data.event_flags)
                    self.assertNotIn("sample.done", self.save_data.event_flags)
                    self.assertTrue(self.party.contains("Liza"))
                else:
                    self.acknowledge_departure(runner, "Liza")
                    self.assertTrue(self.party.contains(incoming))

    def test_total_party_limit_offers_sub_pc_replacement_for_an_npc_and_can_be_raised(self) -> None:
        records = (*self.records, *(character_record(key, "NPC") for key in ("Guest", "Another")))
        self.party = PartySystem(
            character_records=records, items=self.items, skills={}, active_party=self.party.active_party,
        )
        self.assertEqual(self.save_data.party_member_limit, 6)
        self.party.join("Alvan")
        fiora = self.party.active_party[0]
        fiora.take_damage(fiora.hp)
        runner = self.runner([
            {"command": "set_party_member_limit", "limit": 2},
            {"command": "join_party", "character_key": "Guest"},
            {"command": "set_party_member_limit", "limit": 6},
            {"command": "join_party", "character_key": "Another"},
        ])
        effect = runner.advance()
        self.assertIsInstance(effect, JoinPartyReplacementEffect)
        self.assertEqual(self.save_data.party_member_limit, 2)
        self.assertEqual([member.definition.key for member in effect.candidates], ["Alvan"])
        self.assertNotIn("Guest", self.party.character_states)
        runner.complete_join_replacement(effect, replace_character_key="Alvan")
        self.acknowledge_departure(runner, "Alvan")
        for key in ("Guest", "Another"):
            notice = runner.advance()
            self.assertIsInstance(notice, PartyJoinedEffect)
            self.assertEqual(notice.member.definition.key, key)
            runner.complete_effect(notice)
        self.assertIsNone(runner.advance())
        self.assertEqual(self.save_data.party_member_limit, 6)
        self.assertEqual([member.definition.key for member in self.party.active_party], ["Fiora", "Guest", "Another"])
        self.assertIsNotNone(self.party.character_states["Alvan"].departure_level)
        self.assertFalse(fiora.is_alive)
        self.assertTrue(self.party.character_states["Guest"].is_front_row)

    def test_total_party_overflow_joins_then_records_departure_with_hideout_enabled(self) -> None:
        records = (*self.records, character_record("Guest", "NPC"))
        self.party = PartySystem(
            character_records=records, items=self.items, skills={}, active_party=self.party.active_party,
        )
        self.party.join("Alvan")
        self.save_data.event_flags.add(HIDEOUT_ENABLED)
        runner = self.runner([
            {"command": "set_party_member_limit", "limit": 1},
            {"command": "join_party", "character_key": "Guest", "optional": True},
            {"command": "set_flag", "flag_id": "sample.done"},
        ])
        original = self.party.active_party
        effect = runner.advance()
        self.assertIsInstance(effect, JoinPartyChoiceEffect)
        runner.complete_join_choice(effect, accepted=True)
        self.assertIsNone(runner.advance())
        self.assertEqual(self.party.active_party, original)
        guest = self.party.character_states["Guest"]
        self.assertTrue(guest.has_joined)
        self.assertIsNotNone(guest.departure_level)
        self.assertEqual(self.save_data.hideout_eligible_character_keys, {"Guest"})
        self.assertIn("sample.done", self.save_data.event_flags)

    def test_sub_pc_limit_deltas_apply_to_current_value_and_clamp_to_valid_range(self) -> None:
        for delta, expected in ((0, 3), (-3, 2), (1, 3), (3, 5), (0, 5), (-2, 3)):
            with self.subTest(delta=delta, expected=expected):
                self.runner([{"command": "set_sub_pc_limit", "delta": delta}]).advance()
                self.assertEqual(self.save_data.sub_pc_limit, expected)

    def test_leave_all_sub_pcs_applies_scripted_departure_to_active_subs_including_reserve(self) -> None:
        records = (*self.records, character_record("Cerion", "SUB"),
                   character_record("Away", "SUB"), character_record("Unjoined", "SUB"),
                   *(character_record(key, "NPC") for key in ("A", "B", "C")))
        self.party = PartySystem(
            character_records=records, items=self.items, skills={},
            active_party=self.party.active_party,
        )
        self.party.join("Away")
        self.party.leave("Away")
        away = self.party.character_states["Away"]
        away.internal_level += 1
        away_departure_level = away.departure_level

        for key in ("A", "B", "C", "Alvan", "Cerion"):
            self.party.join(key)
        fiora, *npcs, alvan, cerion = self.party.active_party
        remaining = (fiora, *npcs)
        for member in remaining:
            member.formation_row = FormationRow.BACK
        cerion.take_damage(cerion.hp)
        self.save_data.departure_locked_character_keys.add("Cerion")
        command = {"command": "leave_all_sub_pcs"}
        runner = self.runner([command, command, {"command": "set_flag", "flag_id": "sample.done"}])

        self.acknowledge_departure(runner, "Alvan")
        self.acknowledge_departure(runner, "Cerion")
        self.assertIsNone(runner.advance())
        self.assertEqual(self.party.active_party, remaining)
        self.assertTrue(fiora.is_front_row)
        self.assertEqual(self.save_data.event_flags, {"sample.done"})
        self.assertEqual(self.save_data.departure_locked_character_keys, {"Cerion"})
        for member in (alvan, cerion):
            self.assertIs(self.party.character_states[member.definition.key], member)
            self.assertTrue(member.has_joined)
            self.assertEqual(member.departure_level, member.internal_level)
        self.assertEqual(cerion.hp, cerion.max_hp)
        self.assertEqual(away.departure_level, away_departure_level)
        self.assertNotIn("Unjoined", self.party.character_states)

    def test_hideout_and_later_departure_promote_first_recoverable_member(self) -> None:
        records = (*self.records, *(character_record(key, "NPC") for key in ("A", "B", "C")))
        self.party = PartySystem(
            character_records=records, items=self.items, skills={}, active_party=self.party.active_party,
        )
        for key in ("Alvan", "A", "B", "C"):
            self.party.join(key)
        fiora, _, paralyzed, first, second = self.party.active_party
        fiora.take_damage(fiora.hp)
        paralyzed.paralyzed = True
        for member in (first, second):
            member.formation_row = FormationRow.BACK
        self.save_data.hideout_eligible_character_keys.update(("Alvan", "A", "B", "C"))
        runner = self.runner([
            {"command": "open_trial_party"},
            {"command": "leave_party", "character_key": "B", "optional": True},
        ])

        self.assertTrue(runner.complete_trial_party(runner.advance(), companion_keys=("A", "B", "C")))
        self.assertTrue(first.is_front_row)
        self.assertFalse(second.is_front_row)
        leave = runner.advance()
        self.assertIsInstance(leave, LeavePartyChoiceEffect)
        runner.complete_leave_choice(leave, accepted=True)

        self.assertEqual(self.party.active_party, (fiora, paralyzed, second))
        self.assertTrue(second.is_front_row)
        self.assertFalse(fiora.is_alive)
        self.assertTrue(paralyzed.paralyzed)

    def test_last_recoverable_member_leaving_recovers_only_fiora(self) -> None:
        records = (*self.records, character_record("Guest", "NPC"))
        self.party = PartySystem(
            character_records=records, items=self.items, skills={}, active_party=self.party.active_party,
        )
        self.party.join("Guest")
        fiora, guest = self.party.active_party
        guest.take_damage(guest.hp)
        fiora.mp = 0
        for fiora_hp, expected_hp in ((0, fiora.max_hp), (1, 1)):
            with self.subTest(fiora_hp=fiora_hp):
                self.party.join("Alvan")
                fiora.hp = fiora_hp
                fiora.paralyzed = fiora.is_alive
                fiora.formation_row = FormationRow.BACK

                self.runner([{"command": "leave_all_sub_pcs"}]).advance()

                self.assertEqual(self.party.active_party, (fiora, guest))
                self.assertTrue(fiora.is_front_row)
                self.assertEqual((fiora.hp, fiora.mp), (expected_hp, 0))
                self.assertFalse(fiora.paralyzed)
                self.assertFalse(guest.is_alive)

    def test_trial_party_uses_eligibility_for_visibility_and_departure_locks_for_fixed_slots(self) -> None:
        records = (*self.records, *(character_record(key, "NPC") for key in ("Elika", "Ragna", "Guest")),
                   *(character_record(key, "SUB") for key in ("B", "C", "Unjoined")))
        self.party = PartySystem(
            character_records=records, items=self.items, skills={}, active_party=self.party.active_party,
        )
        for key in ("B", "C", "Ragna"):
            self.party.join(key)
            self.party.leave(key)
        for key in ("Elika", "Alvan", "Guest"):
            self.party.join(key)
        self.save_data.departure_locked_character_keys.update({"Elika", "Guest", "B", "Ragna"})
        self.save_data.hideout_eligible_character_keys.update({"Fiora", "Elika", "Alvan", "B", "C", "Ragna", "Unjoined"})
        self.save_data.sub_pc_limit = 2
        commands = [{"command": "open_trial_party"}, {"command": "set_flag", "flag_id": "sample.done"}]
        runner = self.runner(commands)
        effect = runner.advance()

        self.assertIsInstance(effect, TrialPartyChoiceEffect)
        self.assertEqual([m.definition.key for m in effect.fixed_members], ["Fiora", "Elika", "Guest"])
        self.assertEqual(effect.visible_fixed_keys, {"Fiora", "Elika"})
        self.assertEqual([m.definition.key for m in effect.candidates], ["Alvan", "Ragna", "B", "C"])
        self.assertEqual(effect.required_candidate_keys, {"Ragna", "B"})
        before = self.party.active_party
        with self.assertRaisesRegex(EventRuntimeError, "invalid Dragon Trial companions"):
            runner.complete_trial_party(effect, companion_keys=("Guest",))
        with self.assertRaisesRegex(EventRuntimeError, "invalid Dragon Trial companions"):
            runner.complete_trial_party(effect, companion_keys=("Unjoined",))
        self.assertTrue(runner.complete_trial_party(effect, companion_keys=None))
        self.assertIsNone(runner.advance())
        self.assertEqual(self.party.active_party, before)
        self.assertEqual(self.save_data.event_flags, {"sample.done"})
        self.save_data.event_flags.remove("sample.done")

        elika = self.party.character_states["Elika"]
        runner = self.runner(commands)
        self.assertTrue(runner.complete_trial_party(runner.advance(), companion_keys=("Ragna", "B", "Alvan")))
        self.assertIsNone(runner.advance())
        self.assertEqual(
            [m.definition.key for m in self.party.active_party], ["Fiora", "Elika", "Guest", "Ragna", "B", "Alvan"],
        )
        self.assertIsNone(elika.departure_level)
        self.assertIsNone(self.party.character_states["Guest"].departure_level)
        self.assertIsNone(self.party.character_states["B"].departure_level)
        self.assertIsNone(self.party.character_states["Ragna"].departure_level)
        self.assertEqual(self.save_data.departure_locked_character_keys, {"Elika", "Guest", "B", "Ragna"})
        self.assertEqual(self.save_data.event_flags, {"sample.done"})
        self.assertEqual(self.save_data.sub_pc_limit, 2)

    def test_opening_trial_party_applies_waiting_growth_once_even_after_cancel(self) -> None:
        records = (*self.records, character_record("Iris", "SUB"), character_record("Elsewhere", "NPC"))
        self.party = PartySystem(
            character_records=records, items=self.items, skills={}, active_party=self.party.active_party,
        )
        for key in ("Alvan", "Iris", "Elsewhere"):
            self.party.join(key)
            self.party.leave(key)
        self.save_data.hideout_eligible_character_keys.update({"Fiora", "Alvan", "Iris"})
        self.save_data.departure_locked_character_keys.update({"Iris", "Elsewhere"})
        alvan, iris, elsewhere = (self.party.character_states[key] for key in ("Alvan", "Iris", "Elsewhere"))
        alvan.hp = iris.hp = elsewhere.hp = 1
        self.save_data.experience = required_experience_for_level(3)
        self.party.active_party[0].refresh_internal_level(self.save_data.experience)
        commands = [{"command": "open_trial_party"}]
        runner = self.runner(commands)
        effect = runner.advance()

        self.assertEqual(effect.candidates, (alvan, iris))
        self.assertEqual(effect.required_candidate_keys, {"Iris"})
        for member in (alvan, iris):
            self.assertEqual((member.internal_level, member.departure_level), (3, 3))
            self.assertEqual(member.hp, member.calculated_max_hp())
            self.assertEqual(member.mp, member.calculated_max_mp())
            self.assertEqual(member.proficiency(ProficiencyKind.SWORD).progress, 36)
        self.assertEqual((elsewhere.departure_level, elsewhere.hp), (1, 1))
        self.assertTrue(runner.complete_trial_party(effect, companion_keys=None))
        self.assertFalse(self.party.contains("Alvan"))

        document = create_save_document(
            save_data=self.save_data, active_party=self.party.active_party,
            character_states=self.party.character_states, inventory=self.inventory, playthrough=True,
        )
        restored = restore_save_document(document, character_records=records, items=self.items, skills={})
        self.save_data, self.inventory = restored.save_data, restored.inventory
        self.party = PartySystem(
            character_records=records, items=self.items, skills={}, active_party=restored.active_party,
            character_states=restored.character_states,
        )
        alvan = self.party.character_states["Alvan"]
        runner = self.runner(commands)
        effect = runner.advance()
        self.assertEqual(alvan.proficiency(ProficiencyKind.SWORD).progress, 36)
        self.assertTrue(runner.complete_trial_party(effect, companion_keys=None))

        self.save_data.experience = required_experience_for_level(4)
        runner = self.runner(commands)
        effect = runner.advance()
        self.assertEqual((alvan.internal_level, alvan.departure_level), (4, 4))
        self.assertEqual(alvan.proficiency(ProficiencyKind.SWORD).progress, 50)
        self.assertTrue(runner.complete_trial_party(effect, companion_keys=("Alvan", "Iris")))
        self.assertEqual(alvan.proficiency(ProficiencyKind.SWORD).progress, 50)
        self.assertIsNone(alvan.departure_level)

    def test_trial_party_keeps_mp_level_lag_through_rounding_and_reload(self) -> None:
        self.party.join("Alvan")
        alvan = self.party.active_party[-1]
        alvan.refresh_internal_level(required_experience_for_level(10))
        alvan.hp_applied_level = alvan.mp_applied_level = 8
        alvan.hp, alvan.max_hp = 1, 78  # Level 8 HP.
        alvan.mp, alvan.max_mp = 0, 10  # Level 8 MP at spell level 1.
        self.party.leave("Alvan")
        self.save_data.hideout_eligible_character_keys.add("Alvan")
        self.save_data.experience = required_experience_for_level(11)

        commands = [{"command": "open_trial_party"}]
        runner = self.runner(commands)
        effect = runner.advance()
        self.assertEqual((alvan.hp, alvan.max_hp, alvan.mp, alvan.max_mp), (84, 84, 11, 11))
        self.assertTrue(runner.complete_trial_party(effect, companion_keys=None))

        document = create_save_document(
            save_data=self.save_data, active_party=self.party.active_party,
            character_states=self.party.character_states, inventory=self.inventory, playthrough=True,
        )
        restored = restore_save_document(document, character_records=self.records, items=self.items, skills={})
        self.save_data, self.inventory = restored.save_data, restored.inventory
        self.party = PartySystem(
            character_records=self.records, items=self.items, skills={}, active_party=restored.active_party,
            character_states=restored.character_states,
        )
        self.save_data.experience = required_experience_for_level(12)
        runner = self.runner(commands)
        effect = runner.advance()
        alvan = effect.candidates[0]
        self.assertEqual(alvan.internal_level, 12)
        self.assertEqual((alvan.hp, alvan.max_hp, alvan.mp, alvan.max_mp), (90, 90, 11, 11))
        self.assertEqual(alvan.calculated_max_mp(), 12)
        self.assertTrue(runner.complete_trial_party(effect, companion_keys=("Alvan",)))
        self.assertIn(alvan, self.party.active_party)
        self.assertEqual((alvan.hp_applied_level, alvan.mp_applied_level), (10, 10))

    def test_trial_party_requires_a_departed_locked_companion_when_visible(self) -> None:
        self.party = PartySystem(
            character_records=(*self.records, character_record("Elika", "NPC")),
            items=self.items, skills={}, active_party=self.party.active_party,
        )
        self.party.join("Elika")
        self.party.join("Alvan")
        self.save_data.departure_locked_character_keys.add("Elika")
        self.runner([{"command": "set_flag", "flag_id": HIDEOUT_ENABLED}]).advance()
        commands = [{"command": "open_trial_party"}, {"command": "set_flag", "flag_id": "sample.done"}]
        elika = self.party.character_states["Elika"]
        self.runner([{"command": "leave_party", "character_key": "Elika"}]).advance()
        runner = self.runner(commands)
        effect = runner.advance()
        self.assertNotIn(elika, effect.fixed_members)
        self.assertIn(elika, effect.candidates)
        with self.assertRaisesRegex(EventRuntimeError, "required Dragon Trial member is missing"):
            runner.complete_trial_party(effect, companion_keys=("Alvan",))
        self.assertFalse(self.party.contains("Elika"))

        self.assertTrue(runner.complete_trial_party(effect, companion_keys=("Alvan", "Elika")))
        self.assertIsNone(runner.advance())
        self.assertIs(self.party.active_party[-1], elika)
        self.assertIn("Elika", self.save_data.departure_locked_character_keys)
        self.assertIn(elika, self.runner(commands).advance().fixed_members)

    def test_trial_party_retries_without_partial_changes_when_npc_gear_cannot_be_returned(self) -> None:
        cap = item_record("CAP", equip_type="HEAD")
        self.items[cap.key] = cap
        self.inventory = InventorySystem(self.items, {cap.key: 2})
        records = (*self.records, *(character_record(key, "NPC") for key in ("Elika", "A", "B")))
        self.party = PartySystem(
            character_records=records, items=self.items, skills={}, active_party=self.party.active_party,
        )
        self.party.join("Elika")
        self.save_data.departure_locked_character_keys.add("Elika")
        for key in ("A", "B"):
            self.party.join(key)
            self.assertTrue(self.inventory.equip(self.party.character_states[key], EquipmentSlot.HEAD, cap))
        self.runner([{"command": "set_flag", "flag_id": HIDEOUT_ENABLED}]).advance()
        self.assertTrue(self.inventory.add(cap, self.inventory.stack_limit(cap) - 1))
        before = self.party.active_party
        runner = self.runner([{"command": "open_trial_party"}])
        effect = runner.advance()
        removal_keys = frozenset({"A"})
        self.assertFalse(runner.complete_trial_party(effect, companion_keys=("A",), equipment_removal_keys=removal_keys))
        self.assertIs(runner.advance(), effect)
        self.assertEqual(self.party.active_party, before)
        self.assertTrue(self.party.contains("Elika"))
        self.assertEqual(self.inventory.quantity(cap), self.inventory.stack_limit(cap) - 1)
        for key in ("A", "B"):
            member = self.party.character_states[key]
            self.assertIs(member.equipment.item_at(EquipmentSlot.HEAD), cap)
            self.assertIsNone(member.departure_level)

        self.assertTrue(runner.complete_trial_party(effect, companion_keys=("B",), equipment_removal_keys=removal_keys))
        self.assertEqual([m.definition.key for m in self.party.active_party], ["Fiora", "Elika", "B"])
        self.assertEqual(self.inventory.quantity(cap), self.inventory.stack_limit(cap))
        self.assertIsNone(self.party.character_states["A"].equipment.item_at(EquipmentSlot.HEAD))

    def test_optional_departure_obeys_scene_lock_and_scripted_departure_still_runs(self) -> None:
        key = "Alvan"
        locked = {"command": "set_party_departure_lock", "character_key": key, "locked": True}
        join = {"command": "join_party", "character_key": key}
        leave = {"command": "leave_party", "hide_leave_message": True, "character_key": key}
        self.runner([locked, join]).advance()
        blocked = self.runner([{**leave, "optional": True}])
        choice = blocked.advance()
        self.assertIsInstance(choice, LeavePartyChoiceEffect)
        self.assertFalse(choice.can_leave)
        with self.assertRaisesRegex(EventRuntimeError, "cannot voluntarily leave"):
            blocked.complete_leave_choice(choice, accepted=True)
        blocked.complete_leave_choice(choice, accepted=False)
        self.assertIsNone(blocked.advance())
        self.assertTrue(self.party.contains(key))

        self.runner([leave, join]).advance()
        self.assertTrue(self.party.contains(key))
        self.assertIn(key, self.save_data.departure_locked_character_keys)
        unlocked = self.runner([{**locked, "locked": False}, {**leave, "optional": True}])
        choice = unlocked.advance()
        self.assertTrue(choice.can_leave)
        unlocked.complete_leave_choice(choice, accepted=True)
        self.assertIsNone(unlocked.advance())
        self.assertFalse(self.party.contains(key))

    def test_hideout_records_overflow_recruitment_as_joined_and_departed(self) -> None:
        club = item_record("CLUB", equip_type="RIGHT", subtype="SWORD")
        self.items[club.key] = club
        self.inventory = InventorySystem(self.items)
        recruit = character_record("C", "SUB")
        recruit["equip_right"] = club.key
        records = (*self.records, character_record("B", "SUB"), recruit)
        self.party = PartySystem(
            character_records=records, items=self.items, skills={},
            active_party=self.party.active_party,
        )
        self.save_data.sub_pc_limit = 2
        runner = self.runner([
            {"command": "set_flag", "flag_id": HIDEOUT_ENABLED},
            {"command": "join_party", "hide_join_message": True, "character_key": "Alvan"},
            {"command": "join_party", "hide_join_message": True, "character_key": "B"},
            {"command": "join_party", "character_key": "C", "optional": True},
            {"command": "set_flag", "flag_id": "sample.done"},
        ])

        choice = runner.advance()
        self.assertIsInstance(choice, JoinPartyChoiceEffect)
        self.assertNotIn("C", self.party.character_states)
        runner.complete_join_choice(choice, accepted=True)
        notice = runner.advance()
        self.assertEqual(notice, PartyJoinedEffect(self.party.character_states["C"], sent_to_hideout=True))
        self.assertNotIn("sample.done", self.save_data.event_flags)
        runner.complete_effect(notice)
        self.assertIsNone(runner.advance())
        self.assertTrue(runner.is_complete)
        self.assertEqual([m.definition.key for m in self.party.active_party], ["Fiora", "Alvan", "B"])
        self.assertEqual(self.save_data.event_flags, {HIDEOUT_ENABLED, "sample.done"})
        self.assertEqual(self.save_data.hideout_eligible_character_keys, {"Fiora", "Alvan", "B", "C"})
        waiting = self.party.character_states["C"]
        self.assertTrue(waiting.has_joined)
        self.assertEqual(waiting.departure_level, waiting.internal_level)
        self.assertIn(club, self.inventory.recorded_items)
        self.assertEqual(self.inventory.quantity(club.key), 0)

        self.runner([{"command": "leave_party", "hide_leave_message": True, "character_key": "B"},
                     {"command": "join_party", "hide_join_message": True, "character_key": "C"}]).advance()
        self.assertIs(self.party.active_party[-1], waiting)
        self.assertIsNone(waiting.departure_level)

    def test_hideout_unlock_registers_current_party_and_allows_individual_changes(self) -> None:
        self.party = PartySystem(
            character_records=(*self.records, character_record("Guest", "NPC")),
            items=self.items, skills={}, active_party=self.party.active_party,
        )
        self.party.join("Alvan")
        self.party.join("Guest")
        self.party.leave("Guest")
        unlock = {"command": "set_flag", "flag_id": HIDEOUT_ENABLED}
        open_trial = {"command": "open_trial_party"}
        self.runner([unlock]).advance()
        self.assertEqual(self.save_data.hideout_eligible_character_keys, {"Fiora", "Alvan"})
        runner = self.runner([
            {"command": "set_hideout_eligibility", "character_key": "Guest", "eligible": True},
            {"command": "set_hideout_eligibility", "character_key": "Alvan", "eligible": False},
            unlock,
            open_trial,
        ])
        effect = runner.advance()
        self.assertEqual(self.save_data.hideout_eligible_character_keys, {"Fiora", "Guest"})
        self.assertEqual([member.definition.key for member in effect.candidates], ["Guest"])
        self.assertTrue(runner.complete_trial_party(effect, companion_keys=("Guest",)))
        self.assertEqual([member.definition.key for member in self.party.active_party], ["Fiora", "Alvan", "Guest"])

    def test_mutates_state_and_waits_for_external_effects_in_order(self) -> None:
        runner = self.runner(
            [
                {"command": "join_party", "character_key": "Alvan"},
                {"command": "give_item", "item_key": "POTION", "quantity": 2},
                {"command": "message", "message_id": "sample.greeting"},
                {"command": "move_party", "direction": "right", "steps": 2},
                {"command": "set_flag", "flag_id": "sample.done"},
            ]
        )

        notice = runner.advance()
        self.assertIsInstance(notice, PartyJoinedEffect)
        self.assertEqual(self.inventory.quantity("POTION"), 0)
        runner.complete_effect(notice)
        message = runner.advance()
        self.assertEqual(message, MessageEffect("sample.greeting"))
        self.assertTrue(self.party.contains("Alvan"))
        self.assertEqual(self.inventory.quantity("POTION"), 2)
        self.assertIs(runner.advance(), message)

        runner.complete_effect(message)
        movement = runner.advance()
        self.assertEqual(movement, MovePartyEffect(Direction.RIGHT, 2))
        runner.complete_effect(movement)
        self.assertIsNone(runner.advance())
        self.assertTrue(runner.is_complete)
        self.assertIn("sample.done", self.save_data.event_flags)

    def test_optional_join_skips_hideout_member_and_continues_the_event(self) -> None:
        self.party.join("Alvan")
        alvan = self.party.active_party[-1]
        self.party.leave("Alvan")
        self.save_data.hideout_eligible_character_keys.add("Alvan")

        join = {"command": "join_party", "hide_join_message": True, "character_key": "Alvan"}
        runner = self.runner([
            {**join, "optional": True},
            {"command": "set_flag", "flag_id": "sample.done"},
        ])

        self.assertIsNone(runner.advance())
        self.assertTrue(runner.is_complete)
        self.assertEqual(self.save_data.event_flags, {"sample.done"})
        self.assertFalse(self.party.contains("Alvan"))
        self.assertIsNotNone(alvan.departure_level)

        self.assertIsNone(self.runner([join]).advance())
        self.assertIs(self.party.active_party[-1], alvan)
        self.assertIsNone(alvan.departure_level)

    def test_optional_rejoin_previews_growth_and_applies_it_only_on_acceptance(self) -> None:
        self.party.join("Alvan")
        alvan = self.party.active_party[-1]
        alvan.hp = 1
        sword = alvan.proficiency(ProficiencyKind.SWORD)
        sword.progress = 95
        self.party.leave("Alvan")
        self.save_data.experience = required_experience_for_level(3)
        join = {"command": "join_party", "character_key": "Alvan", "optional": True}
        runner = self.runner([join, {"command": "set_flag", "flag_id": "sample.done"}])

        offer = runner.advance()
        self.assertIsInstance(offer, JoinPartyChoiceEffect)
        self.assertIs(runner.advance(), offer)
        self.assertFalse(self.party.contains("Alvan"))
        self.assertFalse(self.save_data.event_flags)
        self.assertEqual((alvan.departure_level, alvan.hp, sword.progress), (1, 1, 95))
        self.assertEqual(offer.candidate.internal_level, 3)
        self.assertEqual(offer.candidate.hp, offer.candidate.max_hp)
        preview_sword = offer.candidate.proficiency(ProficiencyKind.SWORD)
        self.assertEqual((preview_sword.level, preview_sword.progress), (2, 31))

        runner.complete_join_choice(offer, accepted=False)
        self.assertIsNone(runner.advance())
        self.assertEqual(self.save_data.event_flags, {"sample.done"})
        self.assertEqual((alvan.departure_level, alvan.hp, sword.progress), (1, 1, 95))
        self.assertFalse(self.party.contains("Alvan"))

        runner = self.runner([join, join])
        offer = runner.advance()
        runner.complete_join_choice(offer, accepted=True)
        notice = runner.advance()
        self.assertIsInstance(notice, PartyJoinedEffect)
        self.assertIs(notice.member, alvan)
        runner.complete_effect(notice)
        self.assertIsNone(runner.advance())
        self.assertIs(self.party.active_party[-1], alvan)
        self.assertIsNone(alvan.departure_level)
        self.assertEqual(alvan.hp, offer.candidate.hp)
        self.assertEqual((sword.level, sword.progress), (2, 31))

    def test_awakening_upgrades_only_fioras_normal_aptitudes(self) -> None:
        fiora = self.party.active_party[0]
        fiora.proficiency(ProficiencyKind.KNIFE).progress = 74
        runner = self.runner([
            {"command": "join_party", "hide_join_message": True, "character_key": "Alvan"},
            {"command": "set_flag", "flag_id": FIORA_AWAKENED},
            {"command": "set_flag", "flag_id": FIORA_AWAKENED},
        ])

        self.assertIsNone(runner.advance())

        alvan = self.party.active_party[1]
        self.assertEqual(self.save_data.event_flags, {FIORA_AWAKENED})
        for kind in ProficiencyKind:
            self.assertIs(fiora.proficiency(kind).aptitude, ProficiencyAptitude.FAVORED)
            self.assertIs(alvan.proficiency(kind).aptitude, ProficiencyAptitude.NORMAL)
        knife = fiora.proficiency(ProficiencyKind.KNIFE)
        self.assertEqual((knife.level, knife.progress, knife.max_level), (1, 74, 9))

    def test_branch_uses_current_flag_member_and_item_state(self) -> None:
        self.save_data.event_flags.add("sample.done")
        self.inventory.add("POTION", 1)
        runner = self.runner(
            [
                {
                    "command": "branch",
                    "condition": {
                        "type": "all",
                        "conditions": [
                            {"type": "flag_set", "flag_id": "sample.done"},
                            {"type": "member_in_party", "character_key": "Fiora"},
                            {"type": "item_at_least", "item_key": "POTION", "quantity": 1},
                        ],
                    },
                    "then": [{"command": "take_item", "item_key": "POTION", "quantity": 1}],
                    "else": [],
                }
            ]
        )

        self.assertIsNone(runner.advance())
        self.assertTrue(runner.is_complete)
        self.assertEqual(self.inventory.quantity("POTION"), 0)

    def test_flag_not_set_rechecks_flag_after_setting_and_clearing_in_field_and_battle(self) -> None:
        branch = {
            "command": "branch", "condition": {"type": "flag_not_set", "flag_id": "sample.done"},
            "then": [{"command": "message", "message_id": "sample.unset"}],
            "else": [{"command": "message", "message_id": "sample.set"}],
        }
        flags = self.save_data.event_flags
        for context in EventContext:
            with self.subTest(context=context):
                flags.clear()
                flags.add("sample.other")
                clear = {"command": "clear_flag", "flag_id": "sample.done"}
                runner = self.runner([
                    branch, {"command": "set_flag", "flag_id": "sample.done"}, branch,
                    clear, clear, branch,
                ])
                runner.context = context

                effect = runner.advance()
                self.assertEqual(effect, MessageEffect("sample.unset"))
                self.assertEqual(flags, {"sample.other"})
                runner.complete_effect(effect)
                effect = runner.advance()
                self.assertEqual(effect, MessageEffect("sample.set"))
                self.assertEqual(flags, {"sample.done", "sample.other"})
                runner.complete_effect(effect)
                effect = runner.advance()
                self.assertEqual(effect, MessageEffect("sample.unset"))
                self.assertEqual(flags, {"sample.other"})
                runner.complete_effect(effect)
                self.assertIsNone(runner.advance())
                self.assertTrue(runner.is_complete)

    def test_branch_detects_dead_active_members_in_field_and_battle(self) -> None:
        self.party.join("Alvan")
        fiora, alvan = self.party.active_party
        commands = [{
            "command": "branch",
            "condition": {"type": "any_member_dead"},
            "then": [{"command": "message", "message_id": "sample.dead"}],
            "else": [{"command": "message", "message_id": "sample.alive"}],
        }]
        alvan.poisoned = True
        for context in EventContext:
            for health in ((1, 1), (0, 1), (1, 0), (0, 0)):
                with self.subTest(context=context, health=health):
                    fiora.hp, alvan.hp = health
                    runner = self.runner(commands)
                    runner.context = context
                    expected = "sample.dead" if 0 in health else "sample.alive"
                    self.assertEqual(runner.advance(), MessageEffect(expected))
                    self.assertEqual((fiora.hp, alvan.hp), health)
                    self.assertTrue(alvan.poisoned)

        fiora.hp, alvan.hp = 1, 0
        self.party.leave("Alvan")
        self.assertIs(self.party.character_states["Alvan"], alvan)
        self.assertEqual(self.runner(commands).advance(), MessageEffect("sample.alive"))

    def test_message_member_is_checked_at_each_line_after_join_and_leave(self):
        line = {"command": "message", "message_id": "sample.line", "if_member": "Alvan"}
        runner = self.runner([
            line, {"command": "join_party", "hide_join_message": True, "character_key": "Alvan"}, line,
            {"command": "leave_party", "hide_leave_message": True, "character_key": "Alvan"}, line,
            {"command": "set_flag", "flag_id": "sample.done"},
        ])
        shown = runner.advance()
        self.assertEqual(shown, MessageEffect("sample.line"))
        self.assertTrue(self.party.contains("Alvan"))
        runner.complete_effect(shown)
        self.assertIsNone(runner.advance())
        self.assertFalse(self.party.contains("Alvan"))
        self.assertIn("sample.done", self.save_data.event_flags)

    def test_branch_counts_dead_reserve_until_leaving_the_party(self) -> None:
        records = (*self.records, *(
            character_record(key, "NPC") for key in ("A", "B", "C", "D")
        ))
        self.party = PartySystem(
            character_records=records, items=self.items, skills={},
            active_party=self.party.active_party,
        )
        for key in ("A", "B", "C", "D"):
            self.party.join(key)
        branch = {
            "command": "branch", "condition": {"type": "party_size_below", "count": 6},
            "then": [{"command": "message", "message_id": "sample.room"}],
            "else": [{"command": "message", "message_id": "sample.full"}],
        }
        runner = self.runner([
            branch, {"command": "join_party", "hide_join_message": True, "character_key": "Alvan"}, branch,
            {"command": "leave_party", "hide_leave_message": True, "character_key": "Alvan"}, branch,
        ])
        effect = runner.advance()
        self.assertEqual(effect, MessageEffect("sample.room"))
        runner.complete_effect(effect)

        effect = runner.advance()
        self.assertEqual(effect, MessageEffect("sample.full"))
        alvan = self.party.active_party[5]
        alvan.hp = 0
        self.assertEqual(self.runner([branch]).advance(), MessageEffect("sample.full"))
        runner.complete_effect(effect)

        self.assertEqual(runner.advance(), MessageEffect("sample.room"))
        self.assertIs(self.party.character_states["Alvan"], alvan)

    def test_level_nine_spell_branch_checks_only_the_selected_school_in_the_current_party(self) -> None:
        schools = (ProficiencyKind.MYSTIC, ProficiencyKind.SACRED, ProficiencyKind.NETHER)
        records = (*self.records, *(character_record(key, "NPC") for key in ("A", "B", "C", "D")), {
            **character_record("Caster", "NPC"), **{kind.value: 2 for kind in schools},
        })
        self.party = PartySystem(
            character_records=records, items=self.items, skills={},
            active_party=self.party.active_party,
        )
        for key in ("A", "B", "C", "D", "Caster"):
            self.party.join(key)
        caster = self.party.active_party[5]
        caster.hp = 0

        for spell_type, kind in zip(("mystic", "sacred", "nether"), schools):
            with self.subTest(spell_type=spell_type):
                proficiency = caster.proficiency(kind)
                proficiency.level, proficiency.progress = 8, 99
                branch = {
                    "command": "branch",
                    "condition": {"type": "any_member_spell_level_9", "spell_type": spell_type},
                    "then": [{"command": "message", "message_id": "sample.ready"}],
                    "else": [{"command": "message", "message_id": "sample.locked"}],
                }
                self.assertEqual(self.runner([branch]).advance(), MessageEffect("sample.locked"))
                proficiency.add_progress(1)
                for context in EventContext:
                    runner = self.runner([branch])
                    runner.context = context
                    self.assertEqual(runner.advance(), MessageEffect("sample.ready"))

        self.party.leave("Caster")
        self.assertEqual(self.runner([branch]).advance(), MessageEffect("sample.locked"))

    def test_death_condition_rechecks_health_after_event_recovery(self) -> None:
        self.party.join("Alvan")
        self.party.active_party[1].hp = 0
        runner = self.runner([
            {
                "command": "branch",
                "condition": {"type": "any_member_dead"},
                "then": [{"command": "recover_party"}],
                "else": [{"command": "end_event"}],
            },
            {
                "command": "branch",
                "condition": {"type": "not", "condition": {"type": "any_member_dead"}},
                "then": [{"command": "message", "message_id": "sample.recovered"}],
                "else": [],
            },
        ])

        self.assertEqual(runner.advance(), MessageEffect("sample.recovered"))
        self.assertTrue(all(member.is_alive for member in self.party.active_party))

    def test_switch_event_replaces_the_whole_branch_and_keeps_context_through_a_wait(self):
        skipped = {"command": "clear_flag", "flag_id": "sample.done"}
        document = runtime_document([
            {"command": "set_flag", "flag_id": "sample.done"},
            {"command": "branch", "condition": {"type": "flag_set", "flag_id": "sample.done"},
             "then": [{"command": "switch_event", "event_id": "other.next"}, skipped], "else": []},
            skipped,
        ])
        document["events"]["other.next"] = {"commands": [
            {"command": "switch_event", "event_id": "sample.last"}, skipped,
        ]}
        document["events"]["sample.last"] = {"commands": [
            {"command": "message", "message_id": "sample.hello"},
            {"command": "give_item", "item_key": "POTION", "quantity": 1},
        ]}
        catalog = EventCatalog.from_document(document)
        for context in (EventContext.FIELD, EventContext.BATTLE):
            with self.subTest(context=context):
                inventory = InventorySystem(self.items)
                runner = EventRunner.from_catalog(
                    catalog, "sample.run", context=context, save_data=self.save_data,
                    party=self.party, inventory=inventory,
                )
                effect = runner.advance()
                self.assertEqual(effect, MessageEffect("sample.hello"))
                self.assertEqual(runner.event_id, "sample.last")
                self.assertIs(runner.context, context)
                self.assertIs(runner.advance(), effect)
                runner.complete_effect(effect)
                self.assertIsNone(runner.advance())
                self.assertTrue(runner.is_complete)
                self.assertEqual(inventory.quantity("POTION"), 1)
                self.assertIn("sample.done", self.save_data.event_flags)

    def test_end_event_inside_branch_skips_all_remaining_commands(self) -> None:
        runner = self.runner(
            [
                {
                    "command": "branch",
                    "condition": {"type": "flag_set", "flag_id": "sample.done"},
                    "then": [
                        {"command": "set_flag", "flag_id": "sample.reached"},
                        {"command": "end_event"},
                        {"command": "set_flag", "flag_id": "sample.branch_after"},
                    ],
                    "else": [],
                },
                {"command": "set_flag", "flag_id": "sample.root_after"},
            ]
        )
        self.save_data.event_flags.add("sample.done")

        self.assertIsNone(runner.advance())

        self.assertTrue(runner.is_complete)
        self.assertIn("sample.reached", self.save_data.event_flags)
        self.assertNotIn("sample.branch_after", self.save_data.event_flags)
        self.assertNotIn("sample.root_after", self.save_data.event_flags)

    def test_failing_atomic_item_change_stops_the_event(self) -> None:
        runner = self.runner(
            [{"command": "take_item", "item_key": "POTION", "quantity": 1}]
        )

        with self.assertRaises(EventRuntimeError):
            runner.advance()

    def test_party_leave_preserves_state_for_rejoin(self) -> None:
        self.party.join("Alvan")
        alvan = self.party.active_party[-1]
        alvan.formation_row = FormationRow.BACK
        alvan.hp = 1
        alvan.mp = 0
        max_hp, max_mp = alvan.max_hp, alvan.max_mp
        experience = required_experience_for_level(10)
        alvan.refresh_internal_level(experience)

        self.party.leave("Alvan")
        self.party.join("Alvan", shared_experience=experience)

        self.assertIs(self.party.active_party[-1], alvan)
        self.assertEqual((alvan.hp, alvan.max_hp, alvan.mp, alvan.max_mp), (1, max_hp, 0, max_mp))
        sword = alvan.proficiency(ProficiencyKind.SWORD)
        self.assertEqual((sword.level, sword.progress), (1, 0))
        self.assertIs(alvan.formation_row, FormationRow.BACK)
        self.assertIsNone(alvan.departure_level)

    def test_leaving_while_dead_revives_member_and_enables_off_party_growth(self) -> None:
        self.party.join("Alvan")
        alvan = self.party.active_party[-1]
        alvan.take_damage(alvan.hp)
        alvan.mp = 0

        self.runner([{"command": "leave_party", "character_key": "Alvan"}]).advance()

        self.assertFalse(self.party.contains("Alvan"))
        self.assertIs(self.party.character_states["Alvan"], alvan)
        self.assertEqual((alvan.hp, alvan.mp), (alvan.max_hp, 0))
        progression = BattleProgression((EnemyProgressionData(5, 4, 1, 0),))
        progression.settle(
            self.save_data, self.party.active_party, character_states=self.party.character_states,
        )
        self.assertEqual((alvan.experience_offset, alvan.internal_level), (0, 2))

    def test_rejoining_applies_proficiency_and_hp_mp_growth_for_levels_gained_while_away(self) -> None:
        self.records[1][ProficiencyKind.SACRED.value] = 2
        self.records[1][ProficiencyKind.MYSTIC.value] = 0
        self.party.join("Alvan")
        alvan = self.party.active_party[-1]
        alvan.proficiency(ProficiencyKind.SWORD).level = 3
        alvan.proficiency(ProficiencyKind.SWORD).progress = 95
        alvan.proficiency(ProficiencyKind.SACRED).progress = 95
        alvan.hp = 1
        alvan.mp = 0

        self.party.leave("Alvan")
        self.assertTrue(alvan.has_joined)
        progression = BattleProgression((EnemyProgressionData(12, 7, 1, 0),))
        progression.settle(
            self.save_data, self.party.active_party, character_states=self.party.character_states,
        )
        self.assertEqual((alvan.departure_level, alvan.internal_level), (1, 10))
        self.runner([
            {"command": "join_party", "hide_join_message": True, "character_key": "Alvan"},
            {"command": "join_party", "character_key": "Alvan"},
        ]).advance()

        self.assertIs(self.party.active_party[-1], alvan)
        self.assertEqual(alvan.experience_offset, 0)
        for kind, expected in (
            (ProficiencyKind.SWORD, (5, 9)),
            (ProficiencyKind.SACRED, (3, 29)),
            (ProficiencyKind.MYSTIC, (0, 0)),
        ):
            current = alvan.proficiency(kind)
            self.assertEqual((current.level, current.progress), expected)
        self.assertEqual((alvan.hp, alvan.max_hp), (90, 90))
        self.assertEqual((alvan.mp, alvan.max_mp), (14, 14))

    def test_rejoining_advances_max_points_from_their_lagging_levels(self) -> None:
        self.records[1]["base_mp"] = 26
        self.party.join("Alvan")
        alvan = self.party.active_party[-1]
        alvan.refresh_internal_level(required_experience_for_level(10))
        alvan.hp_applied_level = alvan.mp_applied_level = 8
        alvan.hp, alvan.max_hp = 1, 78  # Level 8 HP.
        alvan.mp, alvan.max_mp = 0, 27  # Level 8 MP at spell level 1.
        alvan.boost_max_mp(3)
        sacred = alvan.proficiency(ProficiencyKind.SACRED)
        sacred.progress = 95
        self.party.leave("Alvan")
        self.save_data.experience = required_experience_for_level(12)

        self.runner([{"command": "join_party", "character_key": "Alvan"}]).advance()

        self.assertEqual(alvan.internal_level, 12)
        self.assertEqual((alvan.hp, alvan.max_hp), (90, 90))
        self.assertEqual((sacred.level, sacred.progress), (2, 13))
        self.assertEqual((alvan.mp, alvan.max_mp), (36, 36))  # Level 10, spell level 2, plus 3.
        self.assertEqual((alvan.hp_applied_level, alvan.mp_applied_level), (10, 10))

    def test_rejoining_preserves_proficiency_at_or_above_the_mode_cap(self) -> None:
        self.party.join("Alvan")
        alvan = self.party.active_party[-1]
        sword = alvan.proficiency(ProficiencyKind.SWORD)
        sword.level, sword.progress = 2, 95
        sacred = alvan.proficiency(ProficiencyKind.SACRED)
        sacred.level, sacred.progress = 3, 15
        self.party.leave("Alvan")
        self.save_data.experience = required_experience_for_level(5)

        self.runner(
            [{"command": "join_party", "character_key": "Alvan"}],
            launch_mode=LaunchMode.EXHIBITION,
        ).advance()

        self.assertEqual((sword.level, sword.progress), (2, 99))
        self.assertEqual((sacred.level, sacred.progress), (3, 15))

    def test_join_records_all_npc_equipment_and_keeps_records_after_leaving(self) -> None:
        self.records[1]["type"] = "NPC"
        for slot in EquipmentSlot:
            key = f"NPC {slot.value}"
            self.items[key] = item_record(
                key,
                equip_type=slot.value,
                subtype="SWORD" if slot is EquipmentSlot.RIGHT else "GENERAL",
            )
            self.records[1][f"equip_{slot.value.lower()}"] = key
        self.party = PartySystem(
            character_records=self.records,
            items=self.items,
            skills={},
            active_party=self.party.active_party,
        )
        self.inventory = InventorySystem(self.items)
        expected_keys = {f"NPC {slot.value}" for slot in EquipmentSlot}
        self.assertEqual(self.inventory.recorded_count, 0)

        self.runner([{"command": "join_party", "character_key": "Alvan"}]).advance()

        alvan = self.party.active_party[-1]
        self.assertEqual(
            {item.key for item in self.inventory.recorded_items}, expected_keys
        )
        self.assertEqual(dict(self.inventory.quantities), {})
        self.assertTrue(all(alvan.is_equipment_fixed(slot) for slot in EquipmentSlot))

        self.runner([{"command": "leave_party", "character_key": "Alvan"}]).advance()
        self.assertEqual(
            {item.key for item in self.inventory.recorded_items}, expected_keys
        )
        self.runner([
            {"command": "join_party", "character_key": "Alvan"},
            {"command": "join_party", "character_key": "Alvan"},
        ]).advance()
        self.assertIs(self.party.active_party[-1], alvan)
        self.assertEqual(self.inventory.recorded_count, len(expected_keys))
        self.assertEqual(dict(self.inventory.quantities), {})

    def prepare_npc_equipment(self, quantities=None) -> dict[str, str]:
        self.records[1].update(type="NPC", equip_right="NPC SWORD", eq_sword=0)
        self.items.update({
            "NPC SWORD": item_record("NPC SWORD", equip_type="RIGHT", subtype="SWORD"),
            "NEW SWORD": item_record("NEW SWORD", equip_type="TWO_HANDS", subtype="SWORD"),
            "SHIELD": item_record("SHIELD", equip_type="LEFT", subtype="GENERAL"),
        })
        self.party = PartySystem(
            character_records=self.records, items=self.items, skills={},
            active_party=self.party.active_party,
        )
        self.inventory = InventorySystem(self.items, quantities)
        return {
            "command": "replace_npc_equipment", "character_key": "Alvan",
            "slot": "RIGHT", "item_key": "NEW SWORD",
        }

    def test_leaving_npc_returns_removable_equipment_and_keeps_fixed_equipment(self) -> None:
        self.items["CAP"] = item_record("CAP", equip_type="HEAD")
        self.items["ARMOR"] = item_record("ARMOR", equip_type="BODY")
        command = self.prepare_npc_equipment({"SHIELD": 9, "ARMOR": 1})
        join = {"command": "join_party", "hide_join_message": True, "character_key": "Alvan"}
        leave = {"command": "leave_party", "character_key": "Alvan"}
        self.runner([join, {**command, "slot": "HEAD", "item_key": "CAP"}]).advance()
        alvan = self.party.active_party[-1]
        self.assertTrue(self.inventory.equip(alvan, EquipmentSlot.LEFT, self.items["SHIELD"]))
        self.assertTrue(self.inventory.equip(alvan, EquipmentSlot.BODY, self.items["ARMOR"]))

        runner = self.runner([leave, leave])
        self.acknowledge_departure(runner, "Alvan")
        notice = runner.advance()
        self.assertIsInstance(notice, NpcEquipmentReturnedEffect)
        runner.complete_effect(notice)
        self.assertIsNone(runner.advance())

        self.assertFalse(self.party.contains("Alvan"))
        self.assertEqual(alvan.equipment.equipped_items(), (self.items["NPC SWORD"], self.items["CAP"]))
        self.assertEqual(dict(self.inventory.quantities), {"SHIELD": 9, "ARMOR": 1})
        for slot in (EquipmentSlot.RIGHT, EquipmentSlot.HEAD):
            self.assertTrue(alvan.is_equipment_fixed(slot))
        self.runner([join]).advance()
        self.assertIs(self.party.active_party[-1], alvan)
        self.assertIsNone(alvan.equipment.item_at(EquipmentSlot.LEFT))
        self.assertIsNone(alvan.equipment.item_at(EquipmentSlot.BODY))

    def test_optional_npc_departure_notifies_only_when_gear_is_returned(self) -> None:
        self.prepare_npc_equipment({"SHIELD": 1})
        self.party.join("Alvan")
        member = self.party.active_party[-1]
        self.assertTrue(self.inventory.equip(member, EquipmentSlot.LEFT, self.items["SHIELD"]))
        for accepted in (False, True):
            runner = self.runner([{"command": "leave_party", "hide_leave_message": True, "character_key": "Alvan", "optional": True}])
            runner.complete_leave_choice(runner.advance(), accepted=accepted)
            if accepted:
                self.assertIsInstance(runner.advance(), NpcEquipmentReturnedEffect)
            else:
                self.assertIsNone(runner.advance())

    def test_leaving_npc_with_overfull_inventory_preserves_party_and_equipment(self) -> None:
        self.items["ARMOR"] = item_record("ARMOR", equip_type="BODY")
        self.prepare_npc_equipment({"SHIELD": 1, "ARMOR": 9})
        self.party.join("Alvan")
        alvan = self.party.active_party[-1]
        self.assertTrue(self.inventory.equip(alvan, EquipmentSlot.LEFT, self.items["SHIELD"]))
        self.assertTrue(self.inventory.equip(alvan, EquipmentSlot.BODY, self.items["ARMOR"]))
        alvan.take_damage(alvan.hp)
        original = alvan.equipment
        # Simulate inventory that has reached its loose limit independently of equipment.
        self.assertTrue(self.inventory.add("ARMOR"))

        with self.assertRaisesRegex(EventRuntimeError, "item capacity exceeded"):
            self.runner([{"command": "leave_party", "character_key": "Alvan"}]).advance()

        self.assertTrue(self.party.contains("Alvan"))
        self.assertIs(alvan.equipment, original)
        self.assertIsNone(alvan.departure_level)
        self.assertEqual(alvan.hp, 0)
        self.assertEqual(dict(self.inventory.quantities), {"ARMOR": 9})

    def test_leaving_non_npc_keeps_equipped_items(self) -> None:
        sword = item_record("SWORD", equip_type="RIGHT", subtype="SWORD")
        self.inventory = InventorySystem({**self.items, sword.key: sword}, {sword.key: 1})
        self.party.join("Alvan")
        alvan = self.party.active_party[-1]
        self.assertTrue(self.inventory.equip(alvan, EquipmentSlot.RIGHT, sword))

        self.runner([{"command": "leave_party", "character_key": "Alvan"}]).advance()

        self.assertFalse(self.party.contains("Alvan"))
        self.assertIs(alvan.equipment.item_at(EquipmentSlot.RIGHT), sword)
        self.assertEqual(self.inventory.quantity(sword), 0)

    def test_event_equipment_replaces_fixed_gear_and_returns_player_gear(self) -> None:
        command = self.prepare_npc_equipment({"SHIELD": 1})
        self.runner([{"command": "join_party", "character_key": "Alvan"}]).advance()
        alvan = self.party.active_party[-1]
        self.assertTrue(self.inventory.equip(alvan, EquipmentSlot.LEFT, self.items["SHIELD"]))
        self.assertFalse(alvan.can_equip(self.items["NEW SWORD"]))

        self.runner([command, command]).advance()

        self.assertIs(alvan.equipment.item_at(EquipmentSlot.RIGHT), self.items["NEW SWORD"])
        self.assertTrue(alvan.is_equipment_fixed(EquipmentSlot.RIGHT))
        self.assertFalse(self.inventory.equip(alvan, EquipmentSlot.RIGHT, None))
        self.assertIsNone(alvan.equipment.item_at(EquipmentSlot.LEFT))
        self.assertEqual(dict(self.inventory.quantities), {"SHIELD": 1})
        self.assertEqual(
            {item.key for item in self.inventory.recorded_items},
            {"NPC SWORD", "NEW SWORD", "SHIELD"},
        )

    def test_remove_character_equipment_returns_pc_gear_and_only_removable_npc_gear(self) -> None:
        self.items["CAP"] = item_record("CAP", equip_type="HEAD")
        self.items["ARMOR"] = item_record("ARMOR", equip_type="BODY")
        replace = self.prepare_npc_equipment({"SHIELD": 9, "ARMOR": 1})
        self.runner([
            {"command": "join_party", "hide_join_message": True, "character_key": "Alvan"},
            {**replace, "slot": "HEAD", "item_key": "CAP"},
        ]).advance()
        fiora, alvan = self.party.active_party
        self.assertTrue(self.inventory.equip(fiora, EquipmentSlot.BODY, self.items["ARMOR"]))
        self.assertTrue(self.inventory.equip(alvan, EquipmentSlot.LEFT, self.items["SHIELD"]))
        remove = {"command": "remove_character_equipment", "character_key": "Alvan"}

        self.assertIsNone(self.runner([
            remove, remove, {**remove, "character_key": "Fiora"},
            {"command": "set_flag", "flag_id": "sample.done"},
        ]).advance())

        self.assertEqual(self.party.active_party, (fiora, alvan))
        self.assertEqual(fiora.equipment.equipped_items(), ())
        self.assertEqual(alvan.equipment.equipped_items(), (self.items["NPC SWORD"], self.items["CAP"]))
        self.assertTrue(alvan.is_equipment_fixed(EquipmentSlot.RIGHT))
        self.assertTrue(alvan.is_equipment_fixed(EquipmentSlot.HEAD))
        self.assertEqual(dict(self.inventory.quantities), {"SHIELD": 9, "ARMOR": 1})
        self.assertIn("sample.done", self.save_data.event_flags)

    def test_remove_character_equipment_fails_without_a_partial_transfer(self) -> None:
        self.items["ARMOR"] = item_record("ARMOR", equip_type="BODY")
        self.prepare_npc_equipment({"SHIELD": 1, "ARMOR": 9})
        command = {"command": "remove_character_equipment", "character_key": "Alvan"}
        with self.assertRaisesRegex(EventRuntimeError, "has not joined"):
            self.runner([command]).advance()

        self.party.join("Alvan")
        alvan = self.party.active_party[-1]
        self.assertTrue(self.inventory.equip(alvan, EquipmentSlot.LEFT, self.items["SHIELD"]))
        self.assertTrue(self.inventory.equip(alvan, EquipmentSlot.BODY, self.items["ARMOR"]))
        self.assertTrue(self.inventory.add("ARMOR"))
        original = alvan.equipment

        with self.assertRaisesRegex(EventRuntimeError, "capacity exceeded"):
            self.runner([command, {"command": "set_flag", "flag_id": "sample.done"}]).advance()

        self.assertIs(alvan.equipment, original)
        self.assertEqual(dict(self.inventory.quantities), {"ARMOR": 9})
        self.assertNotIn("sample.done", self.save_data.event_flags)

    def test_event_equipment_updates_departed_npc_and_clears_displaced_lock(self) -> None:
        command = self.prepare_npc_equipment()
        self.records[1]["equip_left"] = "SHIELD"
        self.party.join("Alvan")
        alvan = self.party.active_party[-1]
        alvan.hp = 5
        self.party.leave("Alvan")
        self.runner([command]).advance()
        self.assertFalse(self.party.contains("Alvan"))
        self.assertIsNone(alvan.equipment.item_at(EquipmentSlot.LEFT))
        self.assertEqual(self.inventory.quantity("SHIELD"), 0)

        self.runner([
            {"command": "join_party", "hide_join_message": True, "character_key": "Alvan"},
            {**command, "item_key": "NPC SWORD"},
        ]).advance()
        self.assertIs(self.party.active_party[-1], alvan)
        self.assertEqual(alvan.hp, 5)
        self.assertTrue(alvan.is_equipment_fixed(EquipmentSlot.RIGHT))
        self.assertTrue(self.inventory.add("SHIELD"))
        self.assertTrue(self.inventory.equip(alvan, EquipmentSlot.LEFT, self.items["SHIELD"]))
        self.assertFalse(alvan.is_equipment_fixed(EquipmentSlot.LEFT))

    def test_event_equipment_failure_preserves_gear_and_stops_following_commands(self) -> None:
        command = self.prepare_npc_equipment({"NEW SWORD": 9})
        with self.assertRaisesRegex(EventRuntimeError, "has not joined"):
            self.runner([command]).advance()

        self.party.join("Alvan")
        alvan = self.party.active_party[-1]
        original = alvan.equipment
        with self.assertRaisesRegex(EventRuntimeError, "capacity exceeded"):
            self.runner([command, {"command": "set_flag", "flag_id": "sample.done"}]).advance()
        self.assertIs(alvan.equipment, original)
        self.assertEqual(alvan.event_equipment_overrides, {})
        self.assertEqual(self.inventory.quantity("NEW SWORD"), 9)
        self.assertNotIn("sample.done", self.save_data.event_flags)

    def test_event_equipment_requires_field_context_and_valid_runtime_fields(self) -> None:
        command = self.prepare_npc_equipment()
        catalog = EventCatalog.from_document(runtime_document([command]))
        runner = EventRunner.from_catalog(
            catalog, "sample.run", context=EventContext.BATTLE,
            save_data=self.save_data, party=self.party, inventory=self.inventory,
        )
        with self.assertRaisesRegex(EventRuntimeError, "only available in field"):
            runner.advance()
        for field, value in (("slot", "NECK"), ("item_key", ""), ("character_key", 1)):
            with self.subTest(field=field), self.assertRaises(EventResourceError):
                EventCatalog.from_document(runtime_document([{**command, field: value}]))

    def test_join_event_anchors_level_difference_to_shared_experience(self) -> None:
        self.records[1]["lv_diff"] = 17
        self.save_data.experience = 10
        runner = self.runner(
            [{"command": "join_party", "character_key": "Alvan"}]
        )

        notice = runner.advance()
        self.assertIsInstance(notice, PartyJoinedEffect)
        runner.complete_effect(notice)
        self.assertIsNone(runner.advance())

        alvan = self.party.active_party[-1]
        self.assertEqual(alvan.internal_level, 18)
        self.assertEqual(
            alvan.experience_offset,
            required_experience_for_level(18) - 10,
        )

    def test_recover_party_restores_hp_mp_and_all_conditions(self) -> None:
        self.party.join("Alvan")
        for member in self.party.active_party:
            member.hp = 0
            member.mp = 0
            member.poisoned = True
            member.paralyzed = True
            member.sleeping = 3
            member.confused = 2
        runner = self.runner([{"command": "recover_party"}])

        self.assertIsNone(runner.advance())

        for member in self.party.active_party:
            self.assertEqual(member.hp, member.max_hp)
            self.assertEqual(member.mp, member.max_mp)
            self.assertFalse(member.poisoned)
            self.assertFalse(member.paralyzed)
            self.assertEqual(member.sleeping, 0)
            self.assertEqual(member.confused, 0)

    def test_recover_party_plays_se_before_shared_message_only_when_enabled(self) -> None:
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                member = self.party.active_party[0]
                member.hp = 0
                self.save_data.event_flags.clear()
                runner = self.runner([
                    {"command": "recover_party", "show_message": enabled},
                    {"command": "set_flag", "flag_id": "sample.done"},
                ])
                effect = runner.advance()
                self.assertEqual(member.hp, member.max_hp)
                if enabled:
                    self.assertEqual(effect, PlaySeEffect("spell_healing2"))
                    runner.complete_effect(effect)
                    effect = runner.advance()
                    self.assertEqual(effect, MessageEffect("common.message_1"))
                    self.assertNotIn("sample.done", self.save_data.event_flags)
                    runner.complete_effect(effect)
                    effect = runner.advance()
                self.assertIsNone(effect)
                self.assertIn("sample.done", self.save_data.event_flags)

    def test_open_shop_waits_for_field_effect_completion(self) -> None:
        runner = self.runner([
            {"command": "open_shop", "shop_key": "FAIRY_HAMLET_ITEMS"},
            {"command": "set_flag", "flag_id": "sample.done"},
        ])

        effect = runner.advance()

        self.assertEqual(effect, OpenShopEffect("FAIRY_HAMLET_ITEMS"))
        self.assertNotIn("sample.done", self.save_data.event_flags)
        runner.complete_effect(effect)
        self.assertIsNone(runner.advance())
        self.assertIn("sample.done", self.save_data.event_flags)

    def test_runtime_catalog_rejects_unknown_nested_command(self) -> None:
        document = runtime_document(
            [
                {
                    "command": "branch",
                    "condition": {"type": "flag_set", "flag_id": "sample.done"},
                    "then": [{"command": "unknown"}],
                    "else": [],
                }
            ]
        )

        with self.assertRaises(EventResourceError):
            EventCatalog.from_document(document)

    def test_runtime_catalog_rejects_invalid_message_id(self) -> None:
        document = runtime_document(
            [{"command": "message", "message_id": "Invalid"}]
        )

        with self.assertRaises(EventResourceError):
            EventCatalog.from_document(document)

    def test_runtime_catalog_rejects_portrait_on_message_command(self) -> None:
        document = runtime_document(
            [{
                "command": "message",
                "message_id": "sample.greeting",
                "portrait_character_key": "Alvan",
            }]
        )

        with self.assertRaises(EventResourceError):
            EventCatalog.from_document(document)

    def test_runtime_catalog_accepts_unprefixed_global_flag(self) -> None:
        document = runtime_document([])
        document["flags"] = ["game_started"]

        catalog = EventCatalog.from_document(document)

        self.assertEqual(catalog.flag_ids, frozenset({"game_started"}))


if __name__ == "__main__":
    unittest.main()
