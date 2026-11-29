from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from tools._bootstrap import APP_ROOT
from debug_dungeon import (
    DEFAULT_ENCOUNTER, DebugDungeonDataError, DungeonCheckpoint, DungeonProgress, parse_dungeons as parse_dungeon_document, reset_treasures,
)
from game import FIRST_DEFEAT_RESTART_HINT_ID, TELEPORT_SE_ID, Game, GameScreenChange
from input import Direction, InputButton, InputState
from resources import EventCatalog, FontResources
from scenes import BattleEncounter, BattlePhase, BattleResult
from scenes.debug_dungeon import DebugDungeonScene
from state import Language, LaunchMode, SaveData, Settings
from systems import InventorySystem, PartySystem, TreasureSystem, create_save_document, restore_save_document
from text_catalog import TextCatalog
from tools.debug_dungeon_editor.server import DebugDungeonEditorApplication
from tools.screen_mocks._fixtures import load_mock_character_records, load_mock_items, load_mock_party, load_mock_skills
from ui import LocalizedWindowTextFactory, WindowFactory
from ui.debug_dungeon import DebugDungeonOverlay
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


class DebugDungeonDataTest(unittest.TestCase):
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
            self.assertEqual(progress.step_number, number)
            restored = DungeonProgress.from_checkpoint(dungeon, progress.checkpoint())
            self.assertEqual(restored.step_number, number)
            progress.complete()
        self.assertIsNone(progress.current)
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
        self.event = Mock(return_value=True)
        self.menu = Mock()
        self.exit = Mock()

    def scene(self, data=None):
        return DebugDungeonScene(
            dungeon=parse_dungeons(data or source())[0], party=self.party,
            event_flags=self.save_data.event_flags,
            settings=self.settings, fonts=self.fonts, texts=TextCatalog.from_json(APP_ROOT / "data" / "texts.json"),
            items=self.items, treasure_system=self.treasures,
            on_battle=self.battle, on_event=self.event, on_menu=self.menu, on_exit=self.exit, alert=Mock(),
        )

    def test_progress_display_counts_individual_battles_without_separate_battle_counter(self):
        scene = self.scene()
        scene.resume(DungeonCheckpoint(scene.dungeon.id, "random_1", 1, False))
        texts = [text.text for text in scene.window.texts]
        self.assertIn("ステップ　２／４", texts)
        self.assertFalse(any("ランダム戦闘" in text or "残り戦闘" in text for text in texts))

    def test_exit_confirmation_is_japanese_and_cancel_returns_to_the_same_step(self):
        self.settings = Settings(language=Language.ENGLISH)
        scene = self.scene()
        checkpoint = DungeonCheckpoint(scene.dungeon.id, "random_1", 1, True)
        scene.resume(checkpoint)
        scene.update(InputState(navigation=Direction.DOWN))
        scene.update(InputState(confirm=InputButton(True, True)))

        confirmation = scene.exit_confirmation
        self.assertEqual([text.text for text in confirmation.window.texts],
                         ["脱出時に回復しますか？", "はい", "いいえ"])
        self.assertEqual(confirmation.cursor.selected_key, "yes")
        self.assertFalse(scene.cursor.active)
        scene.update(InputState(menu=InputButton(True, True)))
        scene.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(confirmation.cursor.selected_key, "no")
        scene.update(InputState(cancel=InputButton(True, True)))

        self.exit.assert_not_called()
        self.menu.assert_not_called()
        self.assertIsNone(scene.exit_confirmation)
        self.assertTrue(scene.cursor.active)
        self.assertEqual(scene.cursor.selected_key, "exit")
        self.assertEqual(scene.progress.checkpoint(), checkpoint)

    def test_healing_spring_calls_common_event_and_waits_before_completing(self):
        data = source()
        data["dungeons"][0]["steps"].insert(0, {"id": "spring", "type": "healing_spring"})
        scene = self.scene(data)
        scene.update(InputState())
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
        self.assertEqual(scene.notice, DEBUG_TEXT.dungeon_event_error)
        scene.advance()
        scene.complete_event(succeeded=True)
        self.assertIsNone(scene.progress.current)
        self.assertNotIn("next", [target.key for target in scene.cursor.targets])

    def test_starts_one_battle_then_waits_for_the_next_choice(self):
        scene = self.scene()
        scene.update(InputState())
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
        self.assertTrue(scene.started)
        self.assertEqual(scene.progress.completed_in_step, 1)
        self.assertTrue(scene.progress.fade_active)
        scene.resume(DungeonCheckpoint(scene.dungeon.id, None, 0, False))
        scene.update(InputState())
        self.assertIsNone(scene.progress.current)
        self.assertNotIn("next", [target.key for target in scene.cursor.targets])

    def test_first_event_battle_warns_and_allows_preparation_without_starting(self):
        data = source()
        data["dungeons"][0]["steps"] = [data["dungeons"][0]["steps"][2]]
        scene = self.scene(data)
        scene.update(InputState())
        self.battle.assert_not_called()
        self.assertIn(DEBUG_TEXT.dungeon_warning, [text.text for text in scene.window.texts])
        scene.cursor.select_key("menu")
        scene.update(InputState(confirm=InputButton(True, True)))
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
                    scene.start()
                    scene.advance()
                    self.assertEqual(self.save_data.event_flags, {"other.flag"})
                    scene.complete_battle(victory=victory)
                    expected = {"other.flag", "trial.guard"} if victory and flag_id else {"other.flag"}
                    self.assertEqual(self.save_data.event_flags, expected)
                    self.assertIsNone(scene.progress.current)

    def test_cleared_event_battle_skips_one_step_on_entry_and_resume_without_battle_or_rewards(self):
        data = source()
        boss = data["dungeons"][0]["steps"][2]
        boss["flag_id"] = "trial.guard"
        data["dungeons"][0]["steps"] = [boss, {**boss, "id": "boss_2"}]
        self.save_data.event_flags.update({"trial.guard", "other.flag"})
        scene = self.scene(data)
        self.assertNotIn(DEBUG_TEXT.dungeon_warning, [text.text for text in scene.window.texts])
        scene.update(InputState())
        self.assertEqual(scene.progress.current.id, "boss_2")
        self.assertEqual(scene.progress.step_number, 2)
        self.assertEqual(scene.notice, DEBUG_TEXT.dungeon_battle_skipped)
        checkpoint = scene.progress.checkpoint()
        restored = self.scene(data)
        restored.resume(checkpoint)
        restored.update(InputState())
        self.assertEqual(restored.progress.current.id, "boss_2")
        restored.advance()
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
        self.assertIn(DEBUG_TEXT.dungeon_warning, [text.text for text in scene.window.texts])
        scene.advance()
        self.assertTrue(scene.waiting_for_battle)
        self.battle.assert_called_once()
        scene.complete_battle(victory=True)
        reentered = self.scene(data)
        reentered.update(InputState())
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
        self.assertEqual(self.save_data.gold, 100)
        self.assertEqual(self.save_data.opened_treasures, {("debug_dungeon.trial", "chest_1")})
        second = self.scene(data)
        second.update(InputState())
        self.assertEqual(self.save_data.gold, 100)
        self.assertIsNone(second.message)
        self.assertIsNone(second.progress.current)

    @patch("scenes.debug_dungeon.play_se")
    def test_capacity_failure_leaves_chest_unopened_and_advances(self, _play):
        data = source()
        data["dungeons"][0]["steps"] = data["dungeons"][0]["steps"][1:]
        self.save_data.gold = 999999
        scene = self.scene(data)
        scene.update(InputState())
        self.assertEqual(self.save_data.gold, 999999)
        self.assertFalse(self.save_data.opened_treasures)
        self.assertEqual(scene.progress.current.type, "event_battle")
        self.assertIsNotNone(scene.message)
        self.battle.assert_not_called()

    def test_skipped_battle_consumes_one_count_without_rewards(self):
        scene = self.scene()
        scene.progress.activate_fade()
        scene.progress.random = Mock(randrange=Mock(return_value=0))
        scene.update(InputState())
        self.assertEqual(scene.progress.completed_in_step, 1)
        self.battle.assert_not_called()
        self.assertEqual(self.save_data.battle_count, 0)
        self.assertEqual(scene.notice, DEBUG_TEXT.dungeon_skipped)

    def test_empty_formation_keeps_position_for_retry(self):
        self.battle.return_value = False
        scene = self.scene()
        scene.update(InputState())
        self.assertEqual(scene.progress.completed_in_step, 0)
        self.assertFalse(scene.waiting_for_battle)
        scene.alert.start.assert_called_once()

    def test_reset_and_save_roundtrip_preserve_other_dungeons_and_game_progress(self):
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
        reset_treasures(dungeon, self.save_data.opened_treasures)
        self.assertEqual(self.save_data.event_flags, {"trial.guard"})
        self.assertEqual(self.save_data.opened_treasures, {("real_map", "chest_1"), ("debug_dungeon.other", "chest_2")})


class DebugDungeonGameTest(unittest.TestCase):
    @patch("game.EventMessageOverlay")
    @patch("game.play_se")
    def test_common_spring_recovers_living_members_after_message(self, play, message):
        game = self.game_with_party()
        game.inventory_system = InventorySystem(game.items)
        game.event_catalog = EventCatalog.from_json()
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
        self.assertTrue(game._start_field_event("common.event_1"))
        play.assert_called_once_with("spell_healing1")
        self.assertIsNotNone(game.event_screen_flash)
        message.return_value.update.return_value = False
        for _ in range(120):
            game.update()
            if game.event_message is not None:
                break
        self.assertIsNotNone(game.event_message)
        self.assertEqual(message.call_args.kwargs["message_id"], "common.message_1")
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
        game.launch_mode = LaunchMode.NORMAL
        game.debug_dungeon_scene = Mock()
        game.save_data = SaveData()
        game.current_map = SimpleNamespace(bgm_id="original", map_id="real_map")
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

    def test_active_simulation_allows_manual_save_but_not_autosave_or_teleport(self):
        game = self.game()
        game.save_repository = Mock()
        self.assertTrue(game._manual_save_enabled())
        game._auto_save()
        game.save_repository.save.assert_not_called()
        self.assertFalse(game._start_teleport("town", source="spell"))
        game.debug_dungeon_scene.progress.activate_fade.return_value = True
        self.assertTrue(game._activate_field_fade())

    def test_manual_save_keeps_trial_results_and_original_field_location(self):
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
        game.save_data.opened_treasures.add(("debug_dungeon.trial", "chest_1"))
        game.party[0].hp = 1
        from field import FieldPosition
        game.field.position = FieldPosition(3, 4)
        game.field.facing = Direction.LEFT
        with TemporaryDirectory() as directory:
            from systems import SaveRepository
            game.save_repository = SaveRepository(Path(directory))
            self.assertIsNotNone(game._save_to_slot(2))
            self.assertEqual(game.current_save_slot, 2)
            restored = restore_save_document(game.save_repository.load(2),
                character_records=load_mock_character_records(), items=items, skills=skills)
        self.assertEqual((restored.map_id, restored.position, restored.facing),
                         ("real_map", FieldPosition(3, 4), Direction.LEFT))
        self.assertEqual(restored.debug_dungeon, game.debug_dungeon_scene.progress.checkpoint())
        self.assertEqual(restored.active_party[0].hp, 1)
        self.assertEqual(restored.save_data.gold, 345)
        self.assertEqual(restored.save_data.battle_count, 7)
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
        game._load_debug_dungeons = Mock(return_value=())
        game._begin_screen_change = Mock()
        loaded = SimpleNamespace(playthrough=False, debug_dungeon=DungeonCheckpoint("missing", "step", 0, False))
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

    def test_victory_and_escape_return_to_progress_and_preserve_original_map(self):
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

    def test_leaving_the_trial_recovers_only_living_members_when_requested(self):
        for recover in (False, True):
            with self.subTest(recover=recover):
                game = self.game_with_party()
                field = game.field
                game.pending_debug_dungeon = parse_dungeons(source())[0]
                game.settings = Settings()
                game.fonts = FontResources()
                game.texts = Mock()
                game.treasure_system = Mock()
                game.alert = Mock()
                dead, living, *_ = game.party
                dead.hp = dead.mp = 0
                living.hp, living.mp = 1, 0
                living.poisoned = living.paralyzed = True
                game._apply_debug_dungeon()
                scene = game.debug_dungeon_scene
                scene.resume(scene.progress.checkpoint())

                scene.update(InputState(navigation=Direction.DOWN))
                scene.update(InputState(confirm=InputButton(True, True)))
                self.assertIsNone(getattr(game, "pending_screen_change", None))
                if not recover:
                    scene.update(InputState(navigation=Direction.DOWN))
                scene.update(InputState(confirm=InputButton(True, True)))
                expected_change = (GameScreenChange.EXIT_DEBUG_DUNGEON_WITH_RECOVERY if recover
                                   else GameScreenChange.EXIT_DEBUG_DUNGEON)
                self.assertIs(game.pending_screen_change, expected_change)
                self.assertEqual((living.hp, living.mp, living.poisoned, living.paralyzed), (1, 0, True, True))
                game.bgm.play.assert_called_once_with(scene.dungeon.bgm_id)

                game._apply_pending_screen_change()

                self.assertEqual((dead.hp, dead.mp), (0, 0))
                expected = (living.max_hp, living.max_mp, False, False) if recover else (1, 0, True, True)
                self.assertEqual((living.hp, living.mp, living.poisoned, living.paralyzed), expected)
                self.assertIsNone(game.debug_dungeon_scene)
                self.assertIs(game.field, field)
                self.assertTrue(game.showing_field)
                self.assertEqual(game.bgm.play.call_count, 2)
                game.bgm.play.assert_called_with("original")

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
        self.assertEqual(game.current_map.map_id, "real_map")
        game.bgm.play.assert_called_once_with("original")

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
        play_se.assert_called_once_with(TELEPORT_SE_ID)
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

    def test_menu_spell_and_item_overlays_disable_teleport_and_keep_fade(self):
        game = self.game()
        for name in ("command_cursor", "items", "spells", "settings", "texts", "fonts",
                     "faces", "palette_shifter", "inventory_system", "alert"):
            setattr(game, name, Mock())
        game.selected_member_index = 0
        game.menu_member_selected = True
        game._teleport_targets = Mock(side_effect=AssertionError("simulation must not offer real destinations"))
        for method, overlay in ((game._start_spell, "SpellMenuOverlay"), (game._start_item, "ItemMenuOverlay")):
            with patch(f"game.{overlay}") as factory:
                method()
                options = factory.call_args.kwargs
                self.assertEqual(options["teleport_targets"], ())
                self.assertIsNone(options["on_field_teleport"])
                self.assertEqual(options["on_field_fade"], game._activate_field_fade)

    def test_scene_menu_return_refreshes_party_without_advancing(self):
        game = self.game()
        game.pending_screen_change = GameScreenChange.SHOW_FIELD
        game.settings = Settings()
        game._apply_pending_screen_change()
        game.debug_dungeon_scene.refresh.assert_called_once()
        game.debug_dungeon_scene.complete_battle.assert_not_called()
        self.assertTrue(game.showing_field)


class DebugDungeonSelectorTest(unittest.TestCase):
    def test_reset_requires_confirmation_and_list_scrolls(self):
        fonts = FontResources()
        texts = LocalizedWindowTextFactory.from_language(fonts, Language.JAPANESE)
        d = parse_dungeons(source())[0]
        start, reset = Mock(), Mock()
        overlay = DebugDungeonOverlay(dungeons=(d,) * 12, texts=texts,
            windows=WindowFactory(fonts.font_for(Language.JAPANESE)), guide=texts.create("",4,49),
            on_start=start, on_reset=reset)
        for _ in range(10):
            overlay.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(overlay.index, 10)
        self.assertEqual(len(overlay.cursor.targets), 2)
        confirm = InputState(confirm=InputButton(True,True))
        overlay.update(confirm)
        overlay.cursor.select_key("reset")
        overlay.update(confirm)
        reset.assert_not_called()
        overlay.update(confirm)  # The default choice cancels reset.
        reset.assert_not_called()
        overlay.cursor.select_key("reset")
        overlay.update(confirm)
        overlay.cursor.select_key("yes")
        overlay.update(confirm)
        reset.assert_called_once_with(d)
        start.assert_not_called()


class DebugDungeonEditorTest(unittest.TestCase):
    def test_save_validates_references_and_keeps_previous_file_on_error(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            data_root = root / "content" / "data"
            data_root.mkdir(parents=True)
            for name, key in (("items","POTION"),("monsters","Giant Spider")):
                (data_root / f"{name}.json").write_text(json.dumps([{"name_en":key}]))
            audio = root / "app" / "audio"
            audio.mkdir(parents=True)
            (audio / "da3-dungeon1.ogg").touch()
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
            before = app.source_path.read_bytes()
            flagged["dungeons"][0]["steps"][2]["flag_id"] = "missing.flag"
            self.assertFalse(app.save(flagged)["saved"])
            self.assertEqual(app.source_path.read_bytes(), before)
            bad = source()
            bad["dungeons"][0]["steps"][2]["battle_id"] = "unknown"
            result = app.save(bad)
            self.assertFalse(result["saved"])
            self.assertTrue(result["diagnostics"])
            self.assertEqual(app.source_path.read_bytes(), before)
            self.assertFalse(list(app.source_path.parent.glob("*.tmp")))
