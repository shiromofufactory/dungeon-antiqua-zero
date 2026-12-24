from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from tests.game_data_fixtures import (
    FIXTURE_DIR,
    load_mock_character_records,
    load_mock_items,
    load_mock_party,
    load_mock_skills,
)
from chaos_cave import ADVENTURERS, MANTLE_KEY, ChaosCaveNpc, ChaosCaveOutcome, roll_outcome, roll_treasure
from debug_dungeon import (
    DEFAULT_ENCOUNTER, DebugDungeonDataError, DungeonCheckpoint, DungeonProgress, parse_dungeons as parse_dungeon_document,
)
from event_flags import PARTY_MAGIC_BOOSTED, REVIVE2_UNSEALED
from game import FIRST_DEFEAT_RESTART_HINT_ID, PLAYTHROUGH_BGM_ID, Game, GameScreenChange
from input import Direction, InputButton, InputState
from resources import EventCatalog, FontResources, FontRole
from scenes import BattleEncounter, BattlePhase, BattleResult
from scenes.debug_dungeon import DebugDungeonScene
from state import LaunchMode, SaveData, Settings
from systems import EncounterFormation, InventorySystem, PartySystem, TreasureSystem, create_save_document, restore_save_document
from text_catalog import TextCatalog
from tools.debug_dungeon_editor.server import DebugDungeonEditorApplication
from ui.debug_text import DEBUG_TEXT


def parse_dungeons(document, **catalogs):
    catalogs.setdefault("flag_ids", {"trial.guard", "other.flag"})
    return parse_dungeon_document(document, battle_ids={"shrine_guard"}, **catalogs)


def source():
    return {"format_version": 1, "dungeons": [{
        "id": "trial", "name": "調整用ダンジョン", "bgm_id": "da3-dungeon1", "steps": [
            {"id": "random_1", "type": "random_encounter", "count": 2, "encounter": dict(DEFAULT_ENCOUNTER)},
            {"id": "chest_1", "type": "treasure", "contents": {"type": "gold", "amount": 100}},
            {"id": "boss_1", "type": "event_battle", "battle_id": "shrine_guard"},
        ],
    }]}


def warp_source():
    data = source()
    random_battles, chest, boss = data["dungeons"][0]["steps"]
    warp = {"id": "shortcut", "type": "warp", "flag_id": "trial.guard",
            "target_step_id": random_battles["id"], "target_battle": 2}
    data["dungeons"][0]["steps"] = [warp, chest, boss, random_battles]
    return data


def field_warp_source():
    data = warp_source()
    warp = data["dungeons"][0]["steps"][0]
    warp["target_step_id"] = "@field"
    del warp["target_battle"]
    return data


def chaos_source(level=7, count=3):
    data = source()
    data["dungeons"][0]["steps"] = [
        {"id": "cave", "type": "chaos_cave", "count": count, "monster_level": level},
    ]
    return data


class DebugDungeonDataTest(unittest.TestCase):
    def test_dungeon_background_defaults_and_validates_the_selected_image(self):
        data = source()
        default = "background/playthrough_hyudora"
        forest = "background/playthrough_forest"
        self.assertEqual(parse_dungeons(data)[0].background_id, default)
        data["dungeons"][0]["background_id"] = forest
        self.assertEqual(parse_dungeons(data, background_ids={forest})[0].background_id, forest)
        for value in (None, 3, "", "background/worldmap", "background/playthrough_missing"):
            data["dungeons"][0]["background_id"] = value
            with self.subTest(value=value), self.assertRaisesRegex(DebugDungeonDataError, "background_id"):
                parse_dungeons(data, background_ids={default, forest})

    def test_random_battle_escape_option_defaults_off_and_requires_a_boolean(self):
        for document in (source(), chaos_source()):
            step = document["dungeons"][0]["steps"][0]
            settings = step.get("encounter", step)
            self.assertFalse(parse_dungeons(document)[0].steps[0].encounter.escape_disabled)
            for value in (False, True, None, 1, "true"):
                with self.subTest(kind=step["type"], value=value):
                    settings["escape_disabled"] = value
                    if type(value) is bool:
                        self.assertIs(parse_dungeons(document)[0].steps[0].encounter.escape_disabled, value)
                    else:
                        with self.assertRaisesRegex(DebugDungeonDataError, "escape_disabled"):
                            parse_dungeons(document)

    def test_chaos_cave_checks_ranges_and_resumes_with_fixed_encounter_settings(self):
        for level in (7, 8, 9):
            dungeon = parse_dungeons(chaos_source(level))[0]
            progress = DungeonProgress.from_checkpoint(dungeon, DungeonCheckpoint("trial", "cave", 2, True))
            self.assertEqual(progress.step_number, 3)
            self.assertEqual(progress.remaining_battles, 0)
            self.assertEqual(progress.current.encounter.monster_level, level)
            self.assertEqual((progress.current.encounter.danger, progress.current.encounter.polarity), ("high", "neutral"))
            self.assertTrue(all(getattr(progress.current.encounter, key) for key in (
                "allow_demons", "allow_humans", "allow_giants", "allow_large_animals",
            )))
            progress.complete()
            self.assertIsNone(progress.current)
        for level, count in ((6, 1), (10, 1), ("7", 1), (7, 0), (8, 10000), (9, True)):
            with self.subTest(level=level, count=count), self.assertRaises(DebugDungeonDataError):
                parse_dungeons(chaos_source(level, count))
        with self.assertRaisesRegex(DebugDungeonDataError, MANTLE_KEY):
            parse_dungeons(chaos_source(), item_keys=set())
        with self.assertRaisesRegex(DebugDungeonDataError, "Necromancer"):
            parse_dungeons(chaos_source(), monster_keys=set())

    def test_chaos_cave_rolls_each_outcome_and_ten_treasure_slots(self):
        rng = Mock()
        for rolls, outcome in (((0, 71), ChaosCaveOutcome.BATTLE), ((72, 91), ChaosCaveOutcome.TREASURE),
                               ((92, 99), ChaosCaveOutcome.NPC)):
            for roll in rolls:
                rng.randrange.return_value = roll
                self.assertIs(roll_outcome(rng), outcome)
        for level, ranges in ((7, (500, 5000)), (8, (1000, 10000))):
            rng.choice.side_effect = lambda entries: entries[-1]
            rng.randint.return_value = ranges[1]
            self.assertEqual(roll_treasure(level, rng).amount, ranges[1])
            rng.randint.assert_called_with(*ranges)
            self.assertEqual(len(set(rng.choice.call_args.args[0])), 10)
        rng.choice.side_effect = lambda entries: entries[1]
        self.assertEqual(roll_treasure(9, rng).item_key, "GOLD ORE")
        entries = rng.choice.call_args.args[0]
        self.assertEqual(len(entries), 10)
        self.assertEqual(entries.count("GOLD ORE"), 2)
        self.assertEqual(entries.count("EAN SI MEAT"), 1)
        self.assertNotIn(MANTLE_KEY, entries)

    def test_warp_validates_flag_and_destination_even_after_reordering(self):
        data = warp_source()
        steps = data["dungeons"][0]["steps"]
        for fields in ({"flag_id": "missing.flag"}, {"flag_id": None}, {"target_step_id": "missing"},
                       {"target_step_id": "shortcut"}, {"target_step_id": "chest_1"}, {"target_step_id": "@field"},
                       {"target_battle": 0}, {"target_battle": 3}, {"target_battle": True}):
            bad = deepcopy(data)
            bad["dungeons"][0]["steps"][0].update(fields)
            with self.subTest(fields=fields), self.assertRaises(DebugDungeonDataError):
                parse_dungeons(bad)
        steps.insert(0, steps.pop())
        progress = DungeonProgress(parse_dungeons(data)[0])
        progress.complete()
        progress.complete()
        progress.warp()
        self.assertEqual(progress.checkpoint(), DungeonCheckpoint("trial", "random_1", 1, False))
        self.assertEqual(progress.step_number, 2)

    def test_event_battle_flag_is_optional_and_must_reference_registered_flag(self):
        data = source()
        boss = data["dungeons"][0]["steps"][2]
        self.assertIsNone(parse_dungeons(data)[0].steps[2].flag_id)
        boss["flag_id"] = None
        self.assertIsNone(parse_dungeons(data)[0].steps[2].flag_id)
        boss["flag_id"] = "trial.guard"
        self.assertEqual(parse_dungeons(data)[0].steps[2].flag_id, "trial.guard")
        for flag in ("missing.flag", "", "bad flag", True, 3, [], {}):
            with self.subTest(flag=flag), self.assertRaises(DebugDungeonDataError):
                boss["flag_id"] = flag
                parse_dungeons(data)
        data["dungeons"][0]["steps"][0]["flag_id"] = "trial.guard"
        boss.pop("flag_id")
        with self.assertRaises(DebugDungeonDataError):
            parse_dungeons(data)

    def test_random_battles_each_count_as_a_step_including_after_resume(self):
        data = source()
        data["dungeons"][0]["steps"] = data["dungeons"][0]["steps"][:2]
        data["dungeons"][0]["steps"][0]["count"] = 5
        dungeon = parse_dungeons(data)[0]
        self.assertEqual(dungeon.total_steps, 6)
        progress = DungeonProgress(dungeon)
        for number in range(1, 7):
            self.assertEqual(progress.completed_steps, number - 1)
            self.assertEqual(progress.step_number, number)
            restored = DungeonProgress.from_checkpoint(dungeon, progress.checkpoint())
            self.assertEqual(restored.step_number, number)
            progress.complete()
        self.assertIsNone(progress.current)
        self.assertEqual(progress.completed_steps, 6)
        self.assertEqual(progress.step_number, 6)

    def test_healing_spring_has_one_step_and_no_custom_event_or_count(self):
        data = source()
        steps = data["dungeons"][0]["steps"]
        steps[:] = [{"id": "spring", "type": "healing_spring"}]
        dungeon = parse_dungeons(data)[0]
        self.assertEqual(dungeon.total_steps, 1)
        self.assertEqual(DungeonProgress(dungeon).remaining_battles, 0)
        for extra in ({"event_id": "other.event"}, {"count": 2}):
            steps[0].update(extra)
            with self.assertRaises(DebugDungeonDataError):
                parse_dungeons(data)
            for key in extra:
                del steps[0][key]

    def test_checkpoint_restores_partial_random_battles_and_fade_by_stable_step_id(self):
        dungeon = parse_dungeons(source())[0]
        progress = DungeonProgress(dungeon)
        progress.complete()
        progress.activate_fade()
        checkpoint = DungeonCheckpoint.from_document(progress.checkpoint().to_document())
        restored = DungeonProgress.from_checkpoint(dungeon, checkpoint)
        self.assertEqual(restored.index, 0)
        self.assertEqual(restored.completed_in_step, 1)
        self.assertTrue(restored.fade_active)
        reordered = source()
        steps = reordered["dungeons"][0]["steps"]
        steps.insert(0, steps.pop(1))
        restored = DungeonProgress.from_checkpoint(parse_dungeons(reordered)[0], checkpoint)
        self.assertEqual(restored.index, 1)
        self.assertEqual(restored.completed_in_step, 1)

    def test_checkpoint_restores_end_and_rejects_missing_steps_and_changed_count(self):
        dungeon = parse_dungeons(source())[0]
        finished = DungeonCheckpoint(dungeon.id, None, 0, True)
        self.assertIsNone(DungeonProgress.from_checkpoint(dungeon, finished).current)
        for checkpoint in (DungeonCheckpoint("missing", "random_1", 0, False),
                           DungeonCheckpoint(dungeon.id, "missing", 0, False),
                           DungeonCheckpoint(dungeon.id, "random_1", 2, False),
                           DungeonCheckpoint(dungeon.id, "chest_1", 1, False)):
            with self.subTest(checkpoint=checkpoint), self.assertRaises(DebugDungeonDataError):
                DungeonProgress.from_checkpoint(dungeon, checkpoint)

    def test_rejects_bad_fields_ids_bounds_duplicates_and_references(self):
        mutations = (
            lambda d: d.update(format_version=True),
            lambda d: d["dungeons"].append(deepcopy(d["dungeons"][0])),
            lambda d: d["dungeons"][0].update(id="../map"),
            lambda d: d["dungeons"][0].update(name=""),
            lambda d: d["dungeons"][0].update(name="長" * 25),
            lambda d: d["dungeons"][0]["steps"][0].update(count=0),
            lambda d: d["dungeons"][0]["steps"][0].update(count=True),
            lambda d: d["dungeons"][0]["steps"][0]["encounter"].update(monster_level=True),
            lambda d: d["dungeons"][0]["steps"][0]["encounter"].update(allow_demons=1),
            lambda d: d["dungeons"][0]["steps"][0]["encounter"].update(enabled=False),
            lambda d: d["dungeons"][0]["steps"][1].update(id="random_1"),
            lambda d: d["dungeons"][0]["steps"][1]["contents"].update(amount=1000000),
            lambda d: d["dungeons"][0]["steps"][1].update(contents={"type":"item","item_key":"missing"}),
            lambda d: d["dungeons"][0]["steps"][2].update(monster_keys=[]),
            lambda d: d["dungeons"][0]["steps"][2].update(monster_keys=["missing"]),
            lambda d: d["dungeons"][0].update(bgm_id="missing"),
        )
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                data = source()
                mutation(data)
                with self.assertRaises(DebugDungeonDataError):
                    parse_dungeons(data, item_keys={"POTION"}, bgm_ids={"da3-dungeon1"})

    def test_progress_consumes_exactly_one_battle_and_restarts_on_reentry(self):
        dungeon = parse_dungeons(source())[0]
        p = DungeonProgress(dungeon)
        self.assertEqual(p.remaining_battles, 3)
        p.complete()
        self.assertEqual((p.index, p.completed_in_step, p.remaining_battles), (0, 1, 2))
        p.complete()
        self.assertEqual(p.current.type, "treasure")
        p.complete()
        self.assertEqual(p.current.type, "event_battle")
        p.complete()
        self.assertIsNone(p.current)
        self.assertEqual(p.remaining_battles, 0)
        self.assertEqual(DungeonProgress(dungeon).index, 0)

    def test_fade_draws_once_per_random_battle_and_never_for_treasures_or_bosses(self):
        rng = Mock()
        rng.randrange.side_effect = (0, 1)
        p = DungeonProgress(parse_dungeons(source())[0], random_source=rng)
        self.assertFalse(p.skip_random_battle())
        rng.randrange.assert_not_called()
        self.assertTrue(p.activate_fade())
        self.assertFalse(p.activate_fade())
        self.assertTrue(p.skip_random_battle())
        p.complete()
        self.assertFalse(p.skip_random_battle())
        p.complete()
        self.assertFalse(p.skip_random_battle())
        p.complete()
        self.assertFalse(p.skip_random_battle())
        self.assertEqual(rng.randrange.call_args_list, [((2,),), ((2,),)])


class DebugDungeonSceneTest(unittest.TestCase):
    def setUp(self):
        self.items = load_mock_items()
        self.skills = load_mock_skills()
        self.party = load_mock_party(self.items, self.skills)
        self.save_data = SaveData()
        self.inventory = InventorySystem(self.items)
        self.treasures = TreasureSystem(save_data=self.save_data, inventory=self.inventory)
        self.fonts = FontResources()
        self.settings = Settings()
        self.battle = Mock(return_value=True)
        self.npc_battle = Mock(return_value=True)
        self.event = Mock(return_value=True)
        self.menu = Mock()
        self.exit = Mock()

    def scene(self, data=None, **catalogs):
        return DebugDungeonScene(
            dungeon=parse_dungeons(data or source(), **catalogs)[0], background=object(), party=self.party,
            save_data=self.save_data,
            settings=self.settings, fonts=self.fonts, texts=TextCatalog.from_json(FIXTURE_DIR / "texts.json"),
            items=self.items, treasure_system=self.treasures,
            on_battle=self.battle, on_npc_battle=self.npc_battle,
            on_event=self.event, on_menu=self.menu, on_exit=self.exit, alert=Mock(),
        )

    def chaos_scene(self, npc=None, quantities=None):
        mantle = replace(self.items["DAGGER"], key=MANTLE_KEY, price=100)
        self.items[MANTLE_KEY] = mantle
        self.inventory = InventorySystem(self.items, quantities)
        self.treasures = TreasureSystem(save_data=self.save_data, inventory=self.inventory)
        scene = self.scene(chaos_source())
        scene.texts = TextCatalog.from_records(json.loads((FIXTURE_DIR / "texts.json").read_text(encoding="utf-8")) + [
            {"text_key": f"chaos_cave.{key}", "text_ja": label}
            for key, label in (
                ("mantle_offer", "mantle_offer"), ("mantle_buy", "買う"), ("mantle_decline", "買わない"),
                ("equipment_offer", "equipment_offer"), ("equipment_decline", "なにも うらない"),
                ("trade_complete", "trade_complete"),
                ("insufficient_gold", "insufficient_gold"), ("no_equipment", "no_equipment"),
                ("adventurers", "adventurers"), ("ghost", "ghost"),
            )
        ])
        scene.progress.random = Mock()
        if npc is not None:
            scene.progress.random.randrange.return_value = 92
            scene.progress.random.choice.return_value = npc
        return scene

    def acknowledge_chaos_message(self, scene):
        for _ in range(90):
            scene.update(InputState())
        scene.update(InputState(confirm=InputButton(triggered=True)))

    def test_chaos_cave_applies_fade_only_to_random_battles_and_rewards_each_generated_chest(self):
        scene = self.chaos_scene()
        rng = scene.progress.random
        rng.randrange.side_effect = (71, 0, 72, 91)
        rng.choice.return_value = (500, 5000)
        rng.randint.return_value = 700
        scene.progress.activate_fade()
        with patch("scenes.debug_dungeon.play_se") as play_se:
            scene.advance()
            self.assertEqual(scene.progress.step_number, 3)
            self.battle.assert_not_called()
            scene.advance()
            self.assertEqual(self.save_data.gold, 700)
            self.acknowledge_chaos_message(scene)
            scene.advance()
        self.assertEqual(self.save_data.gold, 1400)
        self.assertEqual(self.save_data.opened_treasures, set())
        self.assertEqual(play_se.call_count, 2)
        self.assertIsNone(scene.progress.current)

    def test_chaos_cave_ambush_waits_for_dialogue_and_stages_sorted_repeated_enemies(self):
        scene = self.chaos_scene(ChaosCaveNpc.ADVENTURERS)
        scene.progress.random.randrange.side_effect = (99, 5, 1, 0, 1, 4)
        scene.progress.random.randint.return_value = 5
        scene.progress.activate_fade()
        scene.advance()
        scene.update(InputState(menu=InputButton(triggered=True)))
        self.menu.assert_not_called()
        self.assertEqual(scene.progress.random.choice.call_count, 0)
        self.acknowledge_chaos_message(scene)
        self.npc_battle.assert_not_called()
        self.acknowledge_chaos_message(scene)
        self.npc_battle.assert_called_once_with(tuple(ADVENTURERS[i] for i in (0, 1, 1, 4, 5)))
        self.assertTrue(scene.waiting_for_battle)
        self.assertEqual(scene.progress.step_number, 1)
        scene.complete_battle(victory=True)
        self.assertEqual(scene.progress.step_number, 2)

    def test_chaos_cave_mantle_purchase_checks_choice_gold_and_capacity(self):
        capacity = InventorySystem.stack_limit(self.items["DAGGER"])
        for gold, quantity, buy, expected in ((250, 0, True, 1), (249, 0, True, 0),
                                               (250, capacity, True, capacity), (250, 0, False, 0)):
            with self.subTest(gold=gold, quantity=quantity, buy=buy):
                self.save_data.gold = gold
                scene = self.chaos_scene(ChaosCaveNpc.MANTLE_MERCHANT, {MANTLE_KEY: quantity})
                scene.progress.random.randint.return_value = 250
                scene.advance()
                self.acknowledge_chaos_message(scene)
                scene.progress.random.randint.assert_called_once_with(200, 300)
                for _ in range(90):
                    scene.update(InputState())
                choices = scene.chaos_npc.merchant.choices
                self.assertEqual((choices.x * 2 + choices.width, choices.y * 2 + choices.height), (64, 60))
                self.assertEqual(tuple(row.text for row in choices.texts), ("買う", "買わない"))
                self.assertIs(choices.font, self.fonts.font_for(self.settings.language, role=FontRole.LARGE))
                self.assertEqual(choices.cursor.selected_key, "decline")
                if buy:
                    scene.update(InputState(navigation=Direction.UP))
                with patch("ui.merchant_offer.play_se") as play_se:
                    self.acknowledge_chaos_message(scene)
                if expected > quantity:
                    play_se.assert_called_once_with("cash")
                else:
                    play_se.assert_not_called()
                self.assertEqual(self.inventory.quantity(MANTLE_KEY), expected)
                self.assertEqual(self.save_data.gold, 0 if buy and quantity == 0 and expected else gold)
                if buy:
                    self.acknowledge_chaos_message(scene)
                self.assertEqual(scene.progress.step_number, 2)

    def test_chaos_cave_equipment_buyer_uses_only_priced_inventory_equipment(self):
        eligible = replace(self.items["DAGGER"], price=100)
        self.items[eligible.key] = eligible
        scene = self.chaos_scene(ChaosCaveNpc.EQUIPMENT_BUYER, {eligible.key: 1, "POTION": 1})
        scene.progress.random.sample.return_value = [eligible]
        scene.progress.random.randint.return_value = 130
        scene.advance()
        self.acknowledge_chaos_message(scene)
        scene.progress.random.sample.assert_called_once_with([eligible], 1)
        scene.progress.random.randint.assert_called_once_with(80, 160)
        self.assertEqual(scene.chaos_npc.choices.texts[-1].text, "なにも　うらない")
        with patch("ui.chaos_cave_npc.play_se") as play_se:
            self.acknowledge_chaos_message(scene)
        play_se.assert_called_once_with("cash")
        self.assertEqual(self.inventory.quantity(eligible), 0)
        self.assertEqual(self.inventory.quantity("POTION"), 1)
        self.assertEqual(self.save_data.gold, 130)
        self.acknowledge_chaos_message(scene)
        self.assertEqual(scene.progress.step_number, 2)

    def test_chaos_cave_ghost_and_buyer_without_stock_advance_without_choices(self):
        for npc in (ChaosCaveNpc.GHOST, ChaosCaveNpc.EQUIPMENT_BUYER):
            with self.subTest(npc=npc):
                scene = self.chaos_scene(npc)
                scene.progress.random.sample.return_value = []
                scene.advance()
                self.acknowledge_chaos_message(scene)
                self.assertIsNone(scene.chaos_npc.choices)
                self.acknowledge_chaos_message(scene)
                self.assertIsNone(scene.chaos_npc)
                self.assertEqual(scene.progress.step_number, 2)
                self.assertEqual(self.save_data.gold, 0)
        self.npc_battle.assert_not_called()

    def test_progress_display_counts_individual_battles_without_separate_battle_counter(self):
        scene = self.scene()
        self.assertEqual(scene.window.texts[1].text, "進行度　０％")
        scene.advance()
        scene.complete_battle(victory=True)
        texts = [text.text for text in scene.window.texts]
        self.assertEqual(texts, [f"【{scene.dungeon.name}】", "進行度　２５％", "進む", "戻る"])
        self.assertEqual((scene.window.pixel_y, scene.window.pixel_height), (144, 96))
        self.assertEqual([line.y for line in scene.window.texts], [3, 7, 14, 18])
        self.assertEqual([target.y for target in scene.cursor.targets], [14, 18])
        self.assertEqual([target.key for target in scene.cursor.targets], ["next", "back"])

        data = source()
        data["dungeons"][0]["steps"][0]["count"] = 23
        scene = self.scene(data)
        scene.resume(DungeonCheckpoint("trial", "random_1", 16, False))
        self.assertEqual(scene.window.texts[1].text, "進行度　６４％")
        scene.resume(DungeonCheckpoint("trial", "boss_1", 0, False))
        self.assertEqual(scene.window.texts[1].text, "進行度　９６％")
        scene.advance()
        scene.complete_battle(victory=True)
        self.assertEqual(scene.window.texts[1].text, "進行度　１００％")
        with patch("scenes.debug_dungeon.play_se"):
            scene.update(InputState(confirm=InputButton(triggered=True)))
        self.assertIsNotNone(scene.message)
        self.assertEqual(scene.window.texts[1].text, "進行度　９６％")
        self.assertFalse(scene.waiting_for_battle)
        self.assertEqual(self.battle.call_count, 2)

    def test_empty_dungeon_at_entrance_can_return_without_dividing_by_zero(self):
        data = source()
        data["dungeons"][0]["steps"] = []
        scene = self.scene(data)
        self.assertEqual([line.text for line in scene.window.texts][1:], ["進行度　０％", "外に出る"])
        scene.update(InputState(confirm=InputButton(triggered=True)))
        self.exit.assert_called_once_with()

    def test_back_repeats_one_battle_at_a_time_then_exits_at_the_entrance(self):
        scene = self.scene_after_spring(count=5)
        self.battle.reset_mock()
        confirm = InputState(confirm=InputButton(triggered=True))
        scene.update(InputState(navigation=Direction.DOWN))
        for number in range(5, 0, -1):
            scene.update(confirm)
            self.assertTrue(scene.waiting_for_battle)
            self.assertEqual(self.battle.call_args.args[0].id, "random_1")
            self.assertEqual(scene.progress.completed_in_step, number - 1)
            scene.complete_battle(victory=True)
            self.assertEqual(scene.progress.completed_steps, number)
            if number == 5:
                scene.resume(DungeonCheckpoint.from_document(scene.progress.checkpoint().to_document()))
                scene.update(InputState(navigation=Direction.DOWN))
            self.exit.assert_not_called()
        scene.update(confirm)
        self.assertTrue(scene.progress.at_entrance)
        self.assertEqual(scene.progress.completed_steps, 0)
        self.assertEqual(self.battle.call_count, 5)
        self.exit.assert_not_called()
        scene.update(confirm)
        self.exit.assert_called_once_with()

    def test_back_from_end_preserves_cleared_battle_treasure_and_fade(self):
        data = source()
        data["dungeons"][0]["steps"][-1]["flag_id"] = "trial.guard"
        self.save_data.event_flags.add("trial.guard")
        self.save_data.opened_treasures.add(("debug_dungeon.trial", "chest_1"))
        scene = self.scene(data)
        scene.resume(DungeonCheckpoint("trial", None, 0, True))
        self.assertEqual([target.key for target in scene.cursor.targets], ["back"])
        self.assertEqual([line.text for line in scene.window.texts if line.y >= 14], ["戻る"])
        confirm = InputState(confirm=InputButton(triggered=True))
        scene.progress.random = Mock(randrange=Mock(side_effect=[0, 1]))
        scene.update(confirm)
        self.assertIsNone(scene.message)
        self.assertEqual(self.save_data.gold, 0)
        self.assertTrue(scene.waiting_for_battle)
        self.battle.assert_called_once_with(scene.dungeon.steps[0])
        scene.complete_battle(victory=True)
        checkpoint = DungeonCheckpoint("trial", "random_1", 1, True, "random_1")
        self.assertEqual(scene.progress.checkpoint(), checkpoint)
        self.exit.assert_not_called()
        restored = self.scene(data)
        restored.resume(scene.progress.checkpoint())
        restored.progress.random = Mock(randrange=Mock(return_value=0))
        restored.update(confirm)
        self.assertIsNone(restored.progress.current)
        self.assertEqual(self.battle.call_count, 1)

    def test_failed_reverse_actions_restore_position_including_after_cancel(self):
        data = source()
        data["dungeons"][0]["steps"].append({"id": "last", "type": "healing_spring"})
        scene = self.scene(data)
        before_last = DungeonCheckpoint("trial", "last", 0, False)
        scene.resume(before_last)
        scene.advance(backward=True)
        scene.cancel_battle()
        self.assertEqual(scene.progress.checkpoint(), before_last)
        self.battle.return_value = False
        scene.advance(backward=True)
        self.assertEqual(scene.progress.checkpoint(), before_last)
        self.battle.return_value = True
        data["dungeons"][0]["steps"].insert(-1, {"id": "spring", "type": "healing_spring"})
        scene = self.scene(data)
        scene.resume(before_last)
        scene.advance(backward=True)
        scene.complete_event(succeeded=False)
        self.assertEqual(scene.progress.checkpoint(), before_last)
        scene.advance(backward=True)
        scene.complete_event(succeeded=True)
        self.assertEqual(scene.progress.current.id, "last")
        scene.advance(backward=True)
        self.assertEqual(scene.progress.current.id, "boss_1")

    def test_exit_selection_leaves_before_the_first_step(self):
        scene = self.scene()
        self.assertEqual([line.text for line in scene.window.texts][2:], ["進む", "外に出る"])
        checkpoint = scene.progress.checkpoint()
        scene.update(InputState(navigation=Direction.DOWN))
        scene.update(InputState(confirm=InputButton(True, True)))

        self.assertEqual(scene.cursor.selected_key, "exit")
        self.exit.assert_called_once_with()
        self.menu.assert_not_called()
        self.battle.assert_not_called()
        self.assertEqual(scene.progress.checkpoint(), checkpoint)

    @patch("scenes.debug_dungeon.play_se")
    def test_dead_end_blocks_forward_travel_and_return_follows_the_warp(self, play_se):
        data = source()
        random_step, chest, boss = data["dungeons"][0]["steps"]
        random_step.update(count=1)
        boss["floor_name"] = "下層"
        data["dungeons"][0]["steps"] = [
            {"id": "device", "type": "warp", "flag_id": "trial.guard",
             "target_step_id": boss["id"], "floor_name": "上層"},
            random_step, chest, {"id": "wall", "type": "dead_end"}, boss,
        ]
        self.save_data.event_flags.add("trial.guard")
        scene = self.scene(data)
        self.save_data.opened_treasures.add((scene.dungeon.treasure_map_id, chest["id"]))
        scene.advance()
        scene.update(InputState(cancel=InputButton(triggered=True)))
        scene.advance()
        self.assertEqual(scene.progress.current.id, random_step["id"])
        scene.complete_battle(victory=True)
        scene.advance()
        scene.resume(scene.progress.checkpoint())
        self.assertTrue(scene.progress.at_dead_end)
        self.assertEqual([target.key for target in scene.cursor.targets], ["back"])
        self.assertIn(DEBUG_TEXT.dungeon_dead_end, [line.text for line in scene.window.texts])
        scene.advance()
        self.battle.assert_called_once()
        scene.advance(backward=True)
        scene.complete_battle(victory=True)
        scene.advance(backward=True)
        scene.update(InputState(confirm=InputButton(triggered=True)))
        scene.resume(scene.progress.checkpoint())
        self.assertEqual(scene.progress.display_name, "調整用ダンジョン（下層）")
        self.assertEqual(scene.progress.current.id, boss["id"])
        scene.advance(backward=True)
        self.assertEqual(scene.progress.current.id, "device")
        self.assertEqual(scene.progress.display_name, "調整用ダンジョン（上層）")
        self.assertEqual(self.battle.call_count, 2)

    def test_old_mine_save_keeps_floor_end_and_opened_chests(self):
        old_id = "dungeon_367fd9f2203249e4add0029b051b536a"
        self.save_data.playthrough_location_id = "mine_white"
        self.save_data.opened_treasures = {(f"debug_dungeon.{old_id}", "chest"), ("town", "other")}
        document = create_save_document(
            save_data=self.save_data, active_party=self.party,
            character_states={m.definition.key: m for m in self.party}, inventory=self.inventory,
            playthrough=True, debug_dungeon=DungeonCheckpoint(old_id, None, 0, True),
        )
        loaded = restore_save_document(document, character_records=load_mock_character_records(),
                                       items=self.items, skills=self.skills)
        self.assertEqual(loaded.save_data.playthrough_location_id, "eisental_mine")
        self.assertEqual(loaded.debug_dungeon, DungeonCheckpoint("dungeon_eisental_mine", "mine_end_2", 0, True))
        self.assertEqual(loaded.save_data.opened_treasures,
                         {("debug_dungeon.dungeon_eisental_mine", "chest"), ("town", "other")})

    @patch("scenes.debug_dungeon.play_se")
    def test_warp_requires_confirmation_and_resumes_at_the_target_without_running_it(self, play_se):
        self.save_data.event_flags.add("trial.guard")
        data = warp_source()
        scene = self.scene(data)
        scene.progress.activate_fade()
        scene.update(InputState())
        self.assertEqual(scene.progress.current.id, "shortcut")
        confirm = InputState(confirm=InputButton(triggered=True))
        scene.update(confirm)
        self.assertEqual(scene.warp_confirmation.cursor.selected_key, "yes")
        self.assertEqual([line.y for line in scene.warp_confirmation.texts], [3, 7, 14, 18])
        self.assertEqual([line.text for line in scene.warp_confirmation.texts][:2],
                         ["ワープ装置があります", "使いますか？"])
        self.assertEqual([target.y for target in scene.warp_confirmation.cursor.targets], [14, 18])
        self.assertEqual(scene.progress.current.id, "shortcut")
        scene.update(InputState(menu=InputButton(triggered=True)))
        self.menu.assert_not_called()
        play_se.assert_not_called()
        scene.update(confirm)
        play_se.assert_called_once()

        self.assertIsNone(scene.warp_confirmation)
        self.assertTrue(scene.cursor.active)
        checkpoint = scene.progress.checkpoint()
        self.assertEqual(checkpoint, DungeonCheckpoint("trial", "random_1", 1, True))
        self.assertEqual(scene.progress.step_number, 5)
        self.assertEqual(scene.window.texts[1].text, "進行度　８０％")
        self.assertEqual(self.save_data.battle_count, 0)
        self.assertEqual(self.save_data.gold, 0)
        self.assertEqual(self.save_data.opened_treasures, set())
        self.assertEqual(self.save_data.event_flags, {"trial.guard"})
        restored = self.scene(data)
        restored.resume(DungeonCheckpoint.from_document(checkpoint.to_document()))
        restored.update(InputState())
        self.assertEqual(restored.progress.checkpoint(), checkpoint)
        self.battle.assert_not_called()
        self.event.assert_not_called()

    @patch("scenes.debug_dungeon.play_se")
    def test_field_warp_on_return_only_plays_teleport_sound_and_exits_when_accepted(self, play_se):
        confirm = InputState(confirm=InputButton(triggered=True))
        scene = self.scene(field_warp_source())
        self.save_data.event_flags.add("trial.guard")
        scene.resume(DungeonCheckpoint("trial", "boss_1", 0, False, "chest_1"))
        scene.cursor.select_key("back")
        scene.update(confirm)
        self.assertEqual([line.text for line in scene.warp_confirmation.texts][:2],
                         ["脱出装置があります", "使いますか？"])
        scene.update(InputState(cancel=InputButton(triggered=True)))
        self.assertEqual(scene.progress.current.id, "chest_1")
        scene.update(confirm)
        self.assertTrue(scene.progress.at_entrance)
        self.assertEqual(scene.progress.current.id, "shortcut")
        self.exit.assert_not_called()
        play_se.assert_not_called()
        scene.cursor.select_key("next")
        scene.update(confirm)
        scene.update(confirm)
        self.assertIsNone(scene.warp_confirmation)
        self.exit.assert_called_once_with()
        play_se.assert_called_once()

    @patch("scenes.debug_dungeon.play_se")
    def test_locked_warp_continues_to_chest_but_declining_or_canceling_stops(self, play_se):
        confirm = InputState(confirm=InputButton(triggered=True))
        self.save_data.event_flags.add("trial.guard")
        for response in (confirm, InputState(cancel=InputButton(triggered=True))):
            with self.subTest(response=response):
                scene = self.scene(warp_source())
                scene.update(confirm)
                self.assertIsNotNone(scene.warp_confirmation)
                if response is confirm:
                    scene.update(InputState(navigation=Direction.DOWN))
                    self.assertEqual(scene.warp_confirmation.cursor.selected_key, "no")
                scene.update(response)
                self.assertIsNone(scene.warp_confirmation)
                self.assertEqual(scene.progress.current.id, "chest_1")
        play_se.assert_not_called()
        self.battle.assert_not_called()
        self.event.assert_not_called()
        self.assertEqual(self.save_data.opened_treasures, set())
        self.save_data.event_flags.clear()
        scene = self.scene(warp_source())
        scene.update(confirm)
        self.assertEqual(scene.progress.current.id, "boss_1")
        self.assertEqual(self.save_data.gold, 100)
        play_se.assert_called_once()

    def scene_after_spring(self, count=1):
        data = source()
        steps = data["dungeons"][0]["steps"]
        first = {**steps[0], "count": count}
        steps[:1] = [first, {"id": "spring", "type": "healing_spring"}, {**first, "id": "random_2", "count": 1}]
        scene = self.scene(data)
        confirm = InputState(confirm=InputButton(triggered=True))
        for _ in range(count):
            scene.update(confirm)
            scene.complete_battle(victory=True)
        scene.update(confirm)
        scene.complete_event(succeeded=True)
        self.assertEqual(scene.progress.current.id, "random_2")
        return scene

    def test_turning_around_between_spring_and_fifth_battle_moves_one_step_each_way(self):
        scene = self.scene_after_spring(count=5)
        confirm = InputState(confirm=InputButton(triggered=True))
        after_spring = scene.progress.checkpoint()
        self.assertEqual(scene.progress.completed_steps, 6)
        self.assertEqual(scene.window.texts[1].text, "進行度　６６％")

        scene.update(InputState(navigation=Direction.DOWN))
        scene.update(confirm)
        self.assertTrue(scene.waiting_for_battle)
        self.assertEqual(scene.progress.completed_in_step, 4)
        scene.complete_battle(victory=True)
        self.assertEqual(scene.progress.completed_steps, 5)
        self.assertEqual(scene.window.texts[1].text, "進行度　５５％")
        self.assertEqual(scene.progress.current.id, "spring")
        scene.update(InputState(navigation=Direction.UP))
        self.assertIn(DEBUG_TEXT.dungeon_spring_notice, [line.text for line in scene.window.texts])
        scene.update(confirm)
        self.assertTrue(scene.waiting_for_event)
        self.assertEqual(self.battle.call_count, 6)
        scene.complete_event(succeeded=True)
        self.assertEqual(scene.progress.checkpoint(), after_spring)
        self.assertEqual(scene.window.texts[1].text, "進行度　６６％")

    def test_back_after_spring_starts_previous_encounter_without_repeating_spring(self):
        scene = self.scene_after_spring()
        confirm = InputState(confirm=InputButton(triggered=True))
        after_spring = scene.progress.checkpoint()

        scene.update(InputState(navigation=Direction.DOWN))
        self.assertNotIn(DEBUG_TEXT.dungeon_spring_notice, [line.text for line in scene.window.texts])
        scene.update(confirm)
        self.event.assert_called_once_with("common.event_1")
        self.assertTrue(scene.waiting_for_battle)
        self.assertEqual(scene.progress.current.id, "random_1")
        scene.cancel_battle()
        self.assertEqual(scene.progress.checkpoint(), after_spring)

        scene.resume(DungeonCheckpoint.from_document(after_spring.to_document()))
        scene.update(InputState(navigation=Direction.DOWN))
        scene.update(confirm)
        self.event.assert_called_once()
        self.assertEqual(scene.progress.current.id, "random_1")
        scene.complete_battle(victory=True)
        self.assertEqual(scene.progress.completed_steps, 1)
        self.assertEqual(scene.progress.current.id, "spring")

    def test_back_after_repeated_encounter_skips_only_the_last_battle(self):
        scene = self.scene()
        for _ in range(2):
            scene.advance()
            scene.complete_battle(victory=True)
        scene.advance(backward=True)
        self.assertTrue(scene.waiting_for_battle)
        self.assertEqual(scene.progress.completed_in_step, 0)
        scene.complete_battle(victory=True)
        self.assertEqual(scene.progress.completed_steps, 1)
        scene.advance(backward=True)
        self.assertTrue(scene.progress.at_entrance)

    def test_back_after_passing_spring_revisits_it_then_continues_to_earlier_battle(self):
        scene = self.scene_after_spring()
        scene.advance()
        scene.complete_battle(victory=True)

        scene.update(InputState(navigation=Direction.DOWN))
        self.assertIn(DEBUG_TEXT.dungeon_spring_notice, [line.text for line in scene.window.texts])
        confirm = InputState(confirm=InputButton(triggered=True))
        scene.update(confirm)
        self.assertEqual(self.event.call_count, 2)
        scene.complete_event(succeeded=True)
        scene.update(confirm)
        self.assertTrue(scene.waiting_for_battle)
        self.assertEqual(scene.progress.current.id, "random_1")

    def test_spring_notice_follows_selected_direction_past_an_open_chest(self):
        data = source()
        steps = data["dungeons"][0]["steps"]
        steps.insert(1, {"id": "spring", "type": "healing_spring"})
        self.save_data.opened_treasures.add(("debug_dungeon.trial", "chest_1"))
        scene = self.scene(data)
        scene.resume(DungeonCheckpoint("trial", "spring", 0, False))

        def notices():
            return [(line.text, line.y) for line in scene.window.texts if line.x == 24]

        self.assertEqual(notices(), [("回復の泉があります", 14)])
        scene.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(notices(), [])
        scene.resume(DungeonCheckpoint("trial", "boss_1", 0, False))
        self.assertEqual(notices(), [("次はイベントです", 14)])
        scene.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(notices(), [("回復の泉があります", 18)])
        self.assertEqual(scene.progress.current.id, "boss_1")
        self.event.assert_not_called()
        scene.update(InputState(confirm=InputButton(triggered=True)))
        self.event.assert_called_once_with("common.event_1")
        self.assertEqual(scene.progress.current.id, "spring")

    def test_healing_spring_calls_common_event_and_waits_before_completing(self):
        data = source()
        data["dungeons"][0]["steps"].insert(0, {"id": "spring", "type": "healing_spring"})
        scene = self.scene(data)
        scene.update(InputState())
        self.event.assert_not_called()
        scene.update(InputState(confirm=InputButton(True, True)))
        self.event.assert_called_once_with("common.event_1")
        self.assertTrue(scene.waiting_for_event)
        self.assertEqual(scene.progress.current.id, "spring")
        scene.update(InputState(menu=InputButton(True, True)))
        scene.advance()
        self.menu.assert_not_called()
        self.event.assert_called_once()
        scene.complete_event(succeeded=True)
        self.assertEqual(scene.progress.current.id, "random_1")
        self.assertEqual(scene.progress.step_number, 2)
        self.battle.assert_not_called()

    def test_healing_spring_failure_and_checkpoint_keep_the_step_available(self):
        data = source()
        data["dungeons"][0]["steps"] = [{"id": "spring", "type": "healing_spring"}]
        scene = self.scene(data)
        scene.resume(DungeonCheckpoint("trial", "spring", 0, True))
        scene.update(InputState())
        self.event.assert_not_called()
        self.event.return_value = False
        scene.advance()
        self.assertFalse(scene.waiting_for_event)
        self.assertEqual(scene.progress.current.id, "spring")
        self.event.return_value = True
        scene.advance()
        scene.complete_event(succeeded=False)
        self.assertEqual(scene.progress.current.id, "spring")
        self.assertEqual(scene.alert.start.call_count, 2)
        scene.advance()
        scene.complete_event(succeeded=True)
        self.assertIsNone(scene.progress.current)
        self.assertNotIn("next", [target.key for target in scene.cursor.targets])

    def test_waits_for_confirmation_before_each_random_battle(self):
        scene = self.scene()
        scene.update(InputState(confirm=InputButton(held=True)))
        self.battle.assert_not_called()
        self.assertFalse(scene.waiting_for_battle)
        scene.update(InputState(menu=InputButton(triggered=True)))
        self.menu.assert_called_once_with()
        scene.refresh()
        scene.update(InputState(confirm=InputButton(True, True)))
        self.assertTrue(scene.waiting_for_battle)
        self.assertEqual(scene.progress.completed_in_step, 0)
        scene.update(InputState(confirm=InputButton(True, True)))
        self.assertEqual(self.battle.call_count, 1)
        scene.complete_battle(victory=True)
        scene.update(InputState())
        self.assertEqual(self.battle.call_count, 1)
        scene.update(InputState(confirm=InputButton(True, True)))
        self.assertEqual(self.battle.call_count, 2)

    def test_resume_waits_for_choice_without_replaying_the_saved_step(self):
        scene = self.scene()
        checkpoint = DungeonCheckpoint(scene.dungeon.id, "random_1", 1, True)
        scene.resume(checkpoint)
        scene.update(InputState())
        self.battle.assert_not_called()
        self.assertEqual(scene.progress.completed_in_step, 1)
        self.assertTrue(scene.progress.fade_active)
        scene.resume(DungeonCheckpoint(scene.dungeon.id, None, 0, False))
        scene.update(InputState())
        self.assertIsNone(scene.progress.current)
        self.assertNotIn("next", [target.key for target in scene.cursor.targets])

    def test_first_event_battle_allows_preparation_without_starting(self):
        data = source()
        data["dungeons"][0]["steps"] = [data["dungeons"][0]["steps"][2]]
        scene = self.scene(data)
        scene.update(InputState())
        self.battle.assert_not_called()
        scene.update(InputState(menu=InputButton(triggered=True)))
        self.menu.assert_called_once_with()
        self.assertEqual(scene.progress.index, 0)
        scene.refresh()
        scene.update(InputState(confirm=InputButton(True, True)))
        self.battle.assert_called_once()
        scene.complete_battle(victory=True)
        self.assertNotIn("next", [target.key for target in scene.cursor.targets])
        self.assertIn(DEBUG_TEXT.dungeon_finished, [text.text for text in scene.window.texts])

    def test_event_battle_flag_is_set_only_on_victory(self):
        for victory in (False, True):
            for flag_id in (None, "trial.guard"):
                with self.subTest(victory=victory, flag_id=flag_id):
                    self.save_data.event_flags.clear()
                    self.save_data.event_flags.add("other.flag")
                    data = source()
                    boss = data["dungeons"][0]["steps"][2]
                    if flag_id:
                        boss["flag_id"] = flag_id
                    data["dungeons"][0]["steps"] = [boss]
                    scene = self.scene(data)
                    scene.advance()
                    self.assertEqual(self.save_data.event_flags, {"other.flag"})
                    scene.complete_battle(victory=victory)
                    expected = {"other.flag", "trial.guard"} if victory and flag_id else {"other.flag"}
                    self.assertEqual(self.save_data.event_flags, expected)
                    self.assertIsNone(scene.progress.current)

    def test_dungeon_battle_can_display_the_spell_unsealed_by_its_victory_flag(self):
        data = source()
        boss = data["dungeons"][0]["steps"][2]
        boss["flag_id"] = REVIVE2_UNSEALED
        data["dungeons"][0]["steps"] = [boss]
        scene = self.scene(data, flag_ids={REVIVE2_UNSEALED})
        popup = Mock()
        scene.on_spell_unsealed = Mock(return_value=popup)
        scene.advance()
        scene.complete_battle(victory=True)

        self.assertIn(REVIVE2_UNSEALED, self.save_data.event_flags)
        self.assertIs(scene.message, popup)
        scene.on_spell_unsealed.assert_called_once_with("REVIVE2", self.party)
        popup.update.return_value = True
        scene.update(InputState(cancel=InputButton(True, True)))
        self.assertIsNone(scene.message)

    def test_warning_and_movement_skip_open_chest_and_cleared_battle_in_both_directions(self):
        confirm = InputState(confirm=InputButton(triggered=True))
        for backward in (False, True):
            with self.subTest(backward=backward):
                data = source()
                random, chest, boss = data["dungeons"][0]["steps"]
                cleared = {**boss, "id": "cleared", "flag_id": "trial.guard"}
                steps = [boss, chest, cleared, random] if backward else [random, cleared, chest, boss]
                data["dungeons"][0]["steps"] = steps
                self.save_data.opened_treasures.add(("debug_dungeon.trial", "chest_1"))
                self.save_data.event_flags.add("trial.guard")
                scene = self.scene(data)
                scene.resume(DungeonCheckpoint("trial", "random_1" if backward else "cleared", 0, False))
                checkpoint = scene.progress.checkpoint()
                scene.progress.random = Mock()
                for direction in (None, Direction.DOWN, Direction.UP, Direction.DOWN):
                    scene.update(InputState(navigation=direction))
                    warnings = [line for line in scene.window.texts if line.text == "次はイベントです"]
                    if scene.cursor.selected_key == ("back" if backward else "next"):
                        self.assertEqual([line.y for line in warnings], [scene.cursor.selected_target.y])
                    else:
                        self.assertFalse(warnings)
                self.assertEqual(scene.progress.checkpoint(), checkpoint)
                scene.progress.random.randrange.assert_not_called()
                if not backward:
                    scene.update(InputState(navigation=Direction.UP))
                self.battle.reset_mock()
                scene.update(confirm)
                self.battle.assert_called_once_with(scene.progress.current)
                self.assertEqual(scene.progress.current.id, "boss_1")
                self.assertIsNone(scene.message)
                self.assertEqual(self.save_data.gold, 0)
                scene.complete_battle(victory=True)
                self.assertEqual(scene.progress.completed_steps, 1 if backward else scene.dungeon.total_steps)
                self.exit.assert_not_called()

    def test_fade_revealing_a_boss_stops_for_warning_before_battle(self):
        scene = self.scene()
        self.save_data.opened_treasures.add(("debug_dungeon.trial", "chest_1"))
        scene.progress.random = Mock(randrange=Mock(return_value=0))
        scene.progress.activate_fade()
        scene.refresh()
        scene.progress.random.randrange.assert_not_called()
        self.assertNotIn("次はイベントです", [line.text for line in scene.window.texts])
        scene.advance()
        self.assertEqual(scene.progress.current.id, "boss_1")
        self.assertEqual(scene.progress.random.randrange.call_count, 2)
        self.battle.assert_not_called()
        self.assertIn("次はイベントです", [line.text for line in scene.window.texts])
        scene.advance()
        self.battle.assert_called_once_with(scene.progress.current)

    def test_cleared_event_battles_skip_together_when_confirmed_on_entry_and_resume(self):
        data = source()
        boss = data["dungeons"][0]["steps"][2]
        boss["flag_id"] = "trial.guard"
        data["dungeons"][0]["steps"] = [boss, {**boss, "id": "boss_2"}]
        self.save_data.event_flags.update({"trial.guard", "other.flag"})
        scene = self.scene(data)
        scene.update(InputState())
        self.assertEqual(scene.progress.current.id, "boss_1")
        self.assertNotIn(DEBUG_TEXT.dungeon_event_warning, [line.text for line in scene.window.texts])
        checkpoint = scene.progress.checkpoint()
        scene.update(InputState(confirm=InputButton(True, True)))
        self.assertIsNone(scene.progress.current)
        restored = self.scene(data)
        restored.resume(checkpoint)
        restored.update(InputState())
        self.assertEqual(restored.progress.current.id, "boss_1")
        restored.update(InputState(confirm=InputButton(True, True)))
        self.assertIsNone(restored.progress.current)
        self.assertNotIn("next", [target.key for target in restored.cursor.targets])
        self.battle.assert_not_called()
        self.assertEqual(self.save_data.battle_count, 0)
        self.assertEqual(self.save_data.gold, 0)
        self.assertEqual(self.save_data.event_flags, {"trial.guard", "other.flag"})

    def test_clearing_battle_flag_allows_reentry_and_unflagged_battles_still_run(self):
        data = source()
        boss = data["dungeons"][0]["steps"][2]
        boss["flag_id"] = "trial.guard"
        data["dungeons"][0]["steps"] = [boss]
        self.save_data.event_flags.add("trial.guard")
        self.save_data.event_flags.remove("trial.guard")
        scene = self.scene(data)
        scene.update(InputState())
        scene.advance()
        self.assertTrue(scene.waiting_for_battle)
        self.battle.assert_called_once()
        scene.complete_battle(victory=True)
        reentered = self.scene(data)
        reentered.update(InputState(confirm=InputButton(True, True)))
        self.assertIsNone(reentered.progress.current)
        self.assertEqual(self.battle.call_count, 1)
        boss.pop("flag_id")
        unflagged = self.scene(data)
        unflagged.update(InputState())
        unflagged.advance()
        self.assertTrue(unflagged.waiting_for_battle)
        self.assertEqual(self.battle.call_count, 2)

    @patch("scenes.debug_dungeon.play_se")
    def test_treasure_is_not_duplicated_after_reentry_or_reordering(self, _play):
        data = source()
        data["dungeons"][0]["steps"] = [data["dungeons"][0]["steps"][1]]
        first = self.scene(data)
        first.update(InputState())
        self.assertEqual(self.save_data.gold, 0)
        self.assertIsNone(first.message)
        first.update(InputState(confirm=InputButton(True, True)))
        self.assertEqual(self.save_data.gold, 100)
        self.assertEqual(self.save_data.opened_treasures, {("debug_dungeon.trial", "chest_1")})
        second = self.scene(data)
        second.update(InputState(confirm=InputButton(True, True)))
        self.assertEqual(self.save_data.gold, 100)
        self.assertIsNone(second.message)
        self.assertIsNone(second.progress.current)

    @patch("scenes.debug_dungeon.play_se")
    def test_capacity_failure_leaves_chest_unopened_and_advances(self, _play):
        data = source()
        data["dungeons"][0]["steps"] = data["dungeons"][0]["steps"][1:]
        self.save_data.gold = 999999
        scene = self.scene(data)
        scene.update(InputState(confirm=InputButton(True, True)))
        self.assertEqual(self.save_data.gold, 999999)
        self.assertFalse(self.save_data.opened_treasures)
        self.assertEqual(scene.progress.current.type, "event_battle")
        self.assertIsNotNone(scene.message)
        self.battle.assert_not_called()

    def test_fade_skips_to_next_battle_without_rewards(self):
        scene = self.scene()
        scene.progress.activate_fade()
        scene.progress.random = Mock(randrange=Mock(side_effect=[0, 1]))
        scene.update(InputState(confirm=InputButton(True, True)))
        self.assertEqual(scene.progress.completed_in_step, 1)
        self.assertTrue(scene.waiting_for_battle)
        self.battle.assert_called_once_with(scene.dungeon.steps[0])
        self.assertEqual(self.save_data.battle_count, 0)

    def test_empty_formation_keeps_position_for_retry(self):
        self.battle.return_value = False
        scene = self.scene()
        scene.update(InputState(confirm=InputButton(True, True)))
        self.assertEqual(scene.progress.completed_in_step, 0)
        self.assertFalse(scene.waiting_for_battle)
        scene.alert.start.assert_called_once()

    def test_save_roundtrip_preserves_treasure_records_across_locations(self):
        dungeon = parse_dungeons(source())[0]
        self.save_data.event_flags.add("trial.guard")
        self.save_data.opened_treasures = {(dungeon.treasure_map_id, "chest_1"),
                                         ("real_map", "chest_1"), ("debug_dungeon.other", "chest_2")}
        from field import FieldPosition
        document = create_save_document(
            save_data=self.save_data, active_party=self.party,
            character_states={m.definition.key:m for m in self.party}, inventory=self.inventory,
            map_id="worldmap", position=FieldPosition(1,1), facing=Direction.DOWN,
        )
        loaded = restore_save_document(document, character_records=load_mock_character_records(),
                                       items=self.items, skills=self.skills)
        self.assertEqual(loaded.save_data.opened_treasures, self.save_data.opened_treasures)
        self.assertEqual(loaded.save_data.event_flags, {"trial.guard"})


class DebugDungeonGameTest(unittest.TestCase):
    @patch("game.EventMessageOverlay")
    @patch("game.play_se")
    def test_recovery_event_recovers_living_members_after_message(self, play, message):
        game = self.game_with_party()
        game.inventory_system = InventorySystem(game.items)
        game.event_catalog = EventCatalog.from_document({
            "format_version": 1,
            "source_sha256": "0" * 64,
            "flags": [],
            "events": {"sample.spring": {"commands": [
                {"command": "play_se", "se_id": "spell_healing2"},
                {"command": "flash_screen", "color": "white"},
                {"command": "message", "message_id": "sample.spring_message"},
                {"command": "recover_party_without_revive"},
            ]}},
        })
        game.event_runner = None
        game.event_message = None
        game.settings = Settings()
        game.selected_member_index = 0
        for name in ("event_messages", "fonts", "faces", "character_face_positions",
                     "palette_shifter", "alert", "input_reader", "field_actors"):
            setattr(game, name, Mock())
        game.input_reader.poll.return_value = InputState(menu=InputButton(True, True))
        game.showing_field = True
        game._update_game_menu = Mock(return_value=False)
        game._update_battle_scene = Mock(return_value=False)
        game._update_fade = Mock(return_value=False)
        game._update_field_menu_guide = Mock()
        game.debug_dungeon_scene.waiting_for_event = True
        dead_member, *living_members = game.party
        dead_member.hp = 0
        dead_member.mp = 0
        for member in living_members:
            member.hp = 1
            member.mp = 0
            member.poisoned = True
        self.assertTrue(game._start_field_event("sample.spring"))
        play.assert_called_once_with("spell_healing2")
        self.assertIsNotNone(game.event_screen_flash)
        message.return_value.update.return_value = False
        for _ in range(120):
            game.update()
            if game.event_message is not None:
                break
        self.assertIsNotNone(game.event_message)
        self.assertEqual(message.call_args.kwargs["message_id"], "sample.spring_message")
        for member in living_members:
            self.assertEqual((member.hp, member.mp, member.poisoned), (1, 0, True))
        game.debug_dungeon_scene.complete_event.assert_not_called()
        message.return_value.update.return_value = True
        game.update()
        self.assertEqual((dead_member.hp, dead_member.mp), (0, 0))
        for member in living_members:
            self.assertEqual((member.hp, member.mp), (member.max_hp, member.max_mp))
            self.assertFalse(member.poisoned)
        self.assertIsNone(game.event_runner)
        self.assertIsNone(game.event_screen_flash)
        game.debug_dungeon_scene.complete_event.assert_called_once_with(succeeded=True)
        game.debug_dungeon_scene.update.assert_not_called()
        game.field.update.assert_not_called()
        game.field_actors.update_roaming.assert_not_called()

    def game(self):
        game = Game.__new__(Game)
        game.launch_mode = LaunchMode.PLAYTHROUGH
        game.playthrough_catalog = None
        game.debug_dungeon_scene = Mock()
        game.save_data = SaveData()
        game.palette_shifter = Mock(base_colors=(0,))
        game.bgm = Mock()
        game.field = Mock()
        game.field_renderer = Mock()
        game.encounter_system = Mock()
        game.event_catalog = Mock()
        game.event_catalog.battle_monster_keys.return_value = ("Giant Spider",)
        game.party = (Mock(),)
        game.battle_scene = Mock(return_bgm_start_sec=12.5)
        game._restore_dimmed_palette = Mock()
        game._promote_first_recoverable_member = Mock()
        game._build_main_windows = Mock()
        return game

    def game_with_party(self):
        game = self.game()
        game.items = load_mock_items()
        game.skills = load_mock_skills()
        game.party = load_mock_party(game.items, game.skills)
        game.party_system = PartySystem(
            character_records=load_mock_character_records(),
            items=game.items,
            skills=game.skills,
            active_party=game.party,
        )
        game.character_states = game.party_system.character_states
        return game

    def test_active_simulation_allows_manual_save_but_not_autosave_or_unvisited_teleport(self):
        game = self.game()
        game.save_repository = Mock()
        self.assertTrue(game._manual_save_enabled())
        game._auto_save()
        game.save_repository.save.assert_not_called()
        self.assertFalse(game._start_teleport("town", source="spell"))
        game.debug_dungeon_scene.progress.activate_fade.return_value = True
        self.assertTrue(game._activate_field_fade())

    def test_manual_save_keeps_trial_results_and_playthrough_location(self):
        items = load_mock_items()
        skills = load_mock_skills()
        party = load_mock_party(items, skills)
        game = self.game()
        game.debug_dungeon_scene.progress = DungeonProgress(parse_dungeons(source())[0])
        game.debug_dungeon_scene.progress.complete()
        game.debug_dungeon_scene.progress.activate_fade()
        game.items = items
        game.skills = skills
        game.party = party
        game.character_states = {member.definition.key:member for member in party}
        game.inventory_system = InventorySystem(items)
        game.inventory_system.add("POTION", members=party)
        game.save_data.gold = 345
        game.save_data.battle_count = 7
        game.save_data.event_flags.add(PARTY_MAGIC_BOOSTED)
        game.save_data.opened_treasures.add(("debug_dungeon.trial", "chest_1"))
        game.party[0].hp = 1
        with TemporaryDirectory() as directory:
            from systems import SaveRepository
            game.save_repository = SaveRepository(Path(directory))
            self.assertIsNotNone(game._save_to_slot(2))
            self.assertEqual(game.current_save_slot, 2)
            restored = restore_save_document(game.save_repository.load(2),
                character_records=load_mock_character_records(), items=items, skills=skills)
        self.assertTrue(restored.playthrough)
        self.assertIsNone(restored.map_id)
        self.assertEqual(restored.debug_dungeon, game.debug_dungeon_scene.progress.checkpoint())
        self.assertEqual(restored.active_party[0].hp, 1)
        self.assertEqual(restored.save_data.gold, 345)
        self.assertEqual(restored.save_data.battle_count, 7)
        self.assertIn(PARTY_MAGIC_BOOSTED, restored.save_data.event_flags)
        self.assertIn(("debug_dungeon.trial", "chest_1"), restored.save_data.opened_treasures)

    def test_exhibition_manual_save_restriction_is_preserved(self):
        game = self.game()
        game.launch_mode = LaunchMode.EXHIBITION
        self.assertFalse(game._manual_save_enabled())

    def test_load_rejects_deleted_dungeon_before_staging_a_transition(self):
        game = self.game()
        game.character_records = ()
        game.items = {}
        game.skills = {}
        game.save_repository = Mock()
        game.playthrough_dungeons = {}
        game._begin_screen_change = Mock()
        loaded = SimpleNamespace(playthrough=True, debug_dungeon=DungeonCheckpoint("missing", "step", 0, False))
        with patch("game.restore_save_document", return_value=loaded):
            self.assertFalse(game._load_from_slot(1))
        game._begin_screen_change.assert_not_called()

    def test_load_rejects_trial_in_non_debug_modes(self):
        game = self.game()
        game.launch_mode = LaunchMode.BETA
        game.character_records = ()
        game.items = {}
        game.skills = {}
        game.save_repository = Mock()
        loaded = SimpleNamespace(playthrough=False, debug_dungeon=DungeonCheckpoint("trial", "step", 0, False))
        with patch("game.restore_save_document", return_value=loaded):
            self.assertFalse(game._load_from_slot(1))

    def test_victory_and_escape_return_to_dungeon_progress(self):
        for result in (BattleResult.VICTORY, BattleResult.ESCAPED):
            with self.subTest(result=result):
                game = self.game()
                simulation = game.debug_dungeon_scene
                game.battle_return_result = result
                game._apply_battle_return()
                simulation.complete_battle.assert_called_once_with(victory=result is BattleResult.VICTORY)
                self.assertEqual(game.save_data.battle_count, int(result is BattleResult.VICTORY))
                game.encounter_system.defeat_return.assert_not_called()
                game.field.update.assert_not_called()
                game.bgm.transition_to.assert_called_once_with(simulation.dungeon.bgm_id, start_sec=12.5)
                self.assertIsNone(game.battle_scene)

    def test_defeat_exits_and_revives_without_resolving_a_real_dungeon_exit(self):
        game = self.game_with_party()
        for member in game.party:
            member.hp = member.mp = 0
        simulation = game.debug_dungeon_scene
        game.battle_return_result = BattleResult.DEFEAT
        game._apply_battle_return()
        simulation.complete_battle.assert_called_once_with(victory=False)
        self.assertIsNone(game.debug_dungeon_scene)
        for member in game.party:
            self.assertEqual((member.hp, member.mp), (member.max_hp, member.max_mp))
        game.encounter_system.defeat_return.assert_not_called()
        game.bgm.play.assert_called_once_with(PLAYTHROUGH_BGM_ID)

    @patch("game.pyxel.play_pos", return_value=None)
    @patch("game.play_se")
    def test_event_battle_defeat_runs_registered_event_before_leaving_trial(self, play_se, play_pos):
        game = self.game_with_party()
        simulation = game.debug_dungeon_scene
        field = game.field
        game.palette_shifter = Mock(base_colors=(0,))
        game._begin_random_encounter = Mock()
        game._begin_defeat_return_message = Mock()
        game._show_hint_once = Mock()
        game.event_runner = None
        def start_event(*args, **kwargs):
            game.event_runner = Mock()
        game._start_field_event = Mock(side_effect=start_event)
        game.event_catalog.battle_start_event.return_value = None
        game.event_catalog.battle_defeat_event.return_value = "trial.after_defeat"
        battle = Mock(
            is_party_command_pending=False, is_party_command_ready=True,
            phase=BattlePhase.INITIAL, result=None,
        )
        game._build_battle_scene = Mock(return_value=battle)
        game.encounter_transition = Mock(is_finished=True)

        self.assertTrue(game._start_debug_dungeon_battle(parse_dungeons(source())[0].steps[2]))
        game._update_encounter_transition()
        game._update_battle_scene(InputState())
        game._show_hint_once.reset_mock()
        for member in game.party:
            member.hp = member.mp = 0
        battle.result = BattleResult.DEFEAT
        game._update_battle_scene(InputState())

        frames = game.battle_return_fade.frame_count
        for _ in range(frames - 1):
            game._update_battle_return(InputState())
        game._start_field_event.assert_not_called()
        game._update_battle_return(InputState())
        game.event_catalog.battle_defeat_event.assert_called_once_with("shrine_guard")
        game._start_field_event.assert_called_once_with(
            "trial.after_defeat", release_direction=None, release_confirm=False,
        )
        self.assertTrue(game.defeat_return_event_active)
        self.assertIs(game.debug_dungeon_scene, simulation)
        self.assertEqual(game.battle_return_fade.elapsed_frames, 0)
        simulation.complete_battle.assert_not_called()
        play_se.assert_not_called()

        def complete_event(_input_state):
            game.event_runner = None
        game._update_event = Mock(side_effect=complete_event)
        game._update_battle_return(InputState())

        self.assertIsNone(game.debug_dungeon_scene)
        self.assertIs(game.field, field)
        self.assertTrue(game.showing_field)
        for member in game.party:
            self.assertEqual((member.hp, member.mp), (member.max_hp, member.max_mp))

        simulation.complete_battle.assert_called_once_with(victory=False)
        game._begin_defeat_return_message.assert_not_called()
        game._show_hint_once.assert_not_called()
        game.encounter_system.defeat_return.assert_not_called()
        play_se.assert_called_once()
        for _ in range(frames):
            game._update_battle_return(InputState())
        self.assertIsNone(game.battle_return_fade)
        self.assertIsNone(game.event_battle_id)
        game._show_hint_once.assert_called_once_with(FIRST_DEFEAT_RESTART_HINT_ID)

    def test_event_battle_stages_id_and_disables_normal_escape(self):
        game = self.game()
        game._begin_random_encounter = Mock()
        step = parse_dungeons(source())[0].steps[2]
        self.assertTrue(game._start_debug_dungeon_battle(step))
        self.assertEqual(game.event_battle_id, "shrine_guard")
        self.assertFalse(game.pending_debug_battle_encounter.escape_command_enabled)
        game._begin_random_encounter.assert_called_once()

    def test_chaos_cave_passes_the_configured_level_and_stages_npc_battles_without_an_event_id(self):
        game = self.game()
        game._begin_random_encounter = Mock()
        game.encounter_system.generate_formation.return_value = EncounterFormation(("Giant Spider",))
        game.debug_screen = None
        game.monsters = (Mock(),)
        game.party = (Mock(is_alive=True),)
        game.save_data.monster_level = 3
        document = chaos_source(level=8)
        for escape_disabled in (False, True):
            with self.subTest(escape_disabled=escape_disabled):
                document["dungeons"][0]["steps"][0]["escape_disabled"] = escape_disabled
                step = parse_dungeons(document)[0].steps[0]
                self.assertTrue(game._start_debug_dungeon_battle(step))
                game.encounter_system.generate_formation.assert_called_with(
                    game.monsters, step.encounter, monster_level=8, living_member_count=1,
                )
                self.assertEqual(game.pending_debug_battle_encounter.escape_command_enabled, not escape_disabled)
                self.assertTrue(game.pending_debug_battle_encounter.surprise_enabled)
        game.event_catalog.battle_monster_keys.assert_not_called()
        self.assertEqual(game.save_data.monster_level, 3)
        self.assertIsNone(game.event_battle_id)

        monsters = ADVENTURERS[:4]
        self.assertTrue(game._start_debug_dungeon_npc_battle(monsters))
        self.assertEqual(game.pending_debug_battle_encounter, BattleEncounter(monsters, escape_command_enabled=False))
        self.assertIsNone(game.event_battle_id)

    def test_staged_battle_runs_its_registered_start_event_at_the_first_turn(self):
        game = self.game()
        encounter = BattleEncounter(("Giant Spider",), escape_command_enabled=False)
        game.encounter_transition = Mock(is_finished=True)
        game.palette_shifter = Mock()
        game.pending_debug_battle_encounter = encounter
        game.event_battle_id = "shrine_guard"
        game.event_catalog = Mock()
        game.event_catalog.battle_start_event.return_value = "trial.before_guard"
        battle = Mock(is_party_command_pending=True, result=None, phase=BattlePhase.INITIAL)
        game._build_battle_scene = Mock(return_value=battle)
        game._update_encounter_transition()
        game._build_battle_scene.assert_called_once_with(encounter)
        battle.defer_first_party_command.assert_called_once()
        game._start_battle_event = Mock()
        game._update_battle_scene(InputState())
        game._start_battle_event.assert_called_once_with("trial.before_guard")
        battle.open_pending_party_command.assert_not_called()

    def test_menu_spell_and_item_overlays_keep_fade_with_no_visited_teleports(self):
        game = self.game()
        for name in ("command_cursor", "items", "spells", "settings", "texts", "fonts",
                     "faces", "palette_shifter", "inventory_system", "alert"):
            setattr(game, name, Mock())
        game.selected_member_index = 0
        game.menu_member_selected = True
        game._teleport_targets = Mock(side_effect=AssertionError("simulation must not offer real destinations"))
        for method, overlay, teleport in (
            (game._start_spell, "SpellMenuOverlay", game._start_field_teleport),
            (game._start_item, "ItemMenuOverlay", game._start_item_teleport),
        ):
            with patch(f"game.{overlay}") as factory:
                method()
                options = factory.call_args.kwargs
                self.assertEqual(options["teleport_targets"], ())
                self.assertEqual(options["on_field_teleport"], teleport)
                self.assertEqual(options["on_field_fade"], game._activate_field_fade)

    def test_scene_menu_return_refreshes_party_without_advancing(self):
        game = self.game()
        game.pending_screen_change = GameScreenChange.SHOW_FIELD
        game.settings = Settings()
        game._apply_pending_screen_change()
        game.debug_dungeon_scene.refresh.assert_called_once()
        game.debug_dungeon_scene.complete_battle.assert_not_called()
        self.assertTrue(game.showing_field)


class DebugDungeonEditorTest(unittest.TestCase):
    def test_save_persists_dungeon_drafts_and_reports_reference_errors(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            data_root = root / "content" / "data"
            data_root.mkdir(parents=True)
            for name, key in (("items","POTION"),("monsters","Giant Spider")):
                (data_root / f"{name}.json").write_text(json.dumps([{"name_en":key}]))
            audio = root / "app" / "audio"
            audio.mkdir(parents=True)
            (audio / "da3-dungeon1.ogg").touch()
            backgrounds = root / "content" / "images" / "background"
            backgrounds.mkdir(parents=True)
            Image.new("P", (256, 240)).save(backgrounds / "playthrough_hyudora.png")
            events = root / "content" / "events"
            events.mkdir()
            (events / "battles.json").write_text(json.dumps([{"battle_id":"shrine_guard", "monster_keys":["Giant Spider"]}]))
            app = DebugDungeonEditorApplication(root / "content", root / "app", token="test")
            self.assertEqual(app.document_payload()["data"]["dungeons"], [])
            self.assertTrue(app.save(source())["saved"])
            (events / "flags.json").write_text(json.dumps([{"flag_id":"trial.guard", "note":"守衛を撃破"}]))
            flagged = source()
            flagged["dungeons"][0]["steps"][2]["flag_id"] = "trial.guard"
            self.assertTrue(app.save(flagged)["saved"])
            self.assertEqual(app.document_payload()["data"], flagged)
            self.assertEqual(app.catalogs()["flags"][0]["flag_id"], "trial.guard")
            self.assertFalse(app.save(field_warp_source())["diagnostics"])
            self.assertEqual(app.document_payload()["data"], field_warp_source())
            warp = warp_source()
            self.assertTrue(app.save(warp)["saved"])
            self.assertEqual(app.document_payload()["data"], warp)
            warp["dungeons"][0]["steps"].pop()
            result = app.save(warp)
            self.assertTrue(result["saved"])
            self.assertTrue(result["diagnostics"])
            self.assertEqual(app.document_payload()["data"], warp)
            flagged["dungeons"][0]["steps"][2]["flag_id"] = "missing.flag"
            result = app.save(flagged)
            self.assertTrue(result["saved"])
            self.assertTrue(result["diagnostics"])
            self.assertEqual(app.document_payload()["data"], flagged)
            bad = source()
            bad["dungeons"][0]["steps"][2]["battle_id"] = "unknown"
            result = app.save(bad)
            self.assertTrue(result["saved"])
            self.assertTrue(result["diagnostics"])
            self.assertEqual(app.document_payload()["data"], bad)
            self.assertFalse(list(app.source_path.parent.glob("*.tmp")))
