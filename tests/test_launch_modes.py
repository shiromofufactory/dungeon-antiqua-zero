from __future__ import annotations

from itertools import product
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import ANY, Mock, call, patch

from tests.game_data_fixtures import FIXTURE_DIR, create_fixture_party, use_fixture_game_data
from tools._bootstrap import APP_ROOT as _APP_ROOT
from debug_dungeon import DebugDungeon, DungeonCheckpoint, DungeonStep
from field import FieldPosition
from game import (
    GAME_SETTINGS_ENV, SETTINGS_GUIDE_Y, SETTINGS_VALUE_X,
    Game, GameScreenChange, INITIAL_PARTY_KEYS, MENU_COMMANDS, NEW_GAME_EVENT_ID, NEW_GAME_MAP_ID,
    PLAYTHROUGH_BGM_ID,
)
from input import Direction, InputButton, InputDevice, InputState
from text_catalog import TextCatalog
from member import FIORA_CHARACTER_KEY, FormationRow, ProficiencyKind, required_experience_for_level
from resources import FontResources, FontRole
from resources.events import EventCatalog
from resources.playthrough import parse_playthrough
from scenes.battle import BattleEncounter, BattleResult
from state import Language, LaunchMode, Settings
from systems.save import AUTO_SAVE_SLOT, SaveRepository
from ui import DEFAULT_TEXT_COLOR, DISABLED_COLOR, POSITIVE_COLOR, WindowCursor
from ui.window import WINDOW_ANIMATION_FRAME_COUNT
from systems import (
    BattleProgression, EnemyProgressionData, EventContext, MessageEffect, ResetGameEffect,
    SettingsRepository, SettingsSystemError, create_save_document, restore_save_document,
)


class LaunchModeGameTest(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(use_fixture_game_data())
        self.enterContext(patch("game.RUNTIME_TEXTS_PATH", FIXTURE_DIR / "texts.json"))
        self.enterContext(patch("game.EventCatalog.from_json", return_value=EventCatalog()))
        self.enterContext(patch("game.read_playthrough_source", return_value={
            "format_version": 1, "menu": [], "events": [],
        }))
        self.enterContext(patch("game.load_dungeons", return_value=()))
        for name in (
            "FontResources", "ImageResources", "MapResources", "FieldMovement",
            "FieldRenderer", "WindowFactory", "create_game_input_reader",
            "BgmPlayer", "StartMenuOverlay", "SaveRepository",
            "Game._reset_field_actors", "Game._refresh_site_name_label",
        ):
            patcher = patch(f"game.{name}")
            mocked = patcher.start()
            self.addCleanup(patcher.stop)
            if name == "FontResources":
                mocked.return_value.baseline_offset_for.return_value = 0
                mocked.return_value.font_for.return_value.text_width.side_effect = lambda text: len(text) * 6
                mocked.return_value.line_height_for.return_value = 8
            elif name == "MapResources":
                mocked.return_value.map.return_value = Mock(sites=())
            elif name == "WindowFactory":
                window = mocked.return_value.create.return_value
                window.pixel_width = 256
                window.pixel_height = 240
                window.set_cursor.side_effect = lambda targets, window=window: WindowCursor(window, targets)

    def game(self, mode: LaunchMode) -> Game:
        return Game(
            settings=Settings(), settings_repository=Mock(),
            palette_shifter=Mock(base_colors=(0x000000,)), launch_mode=mode,
        )

    def test_only_exhibition_overrides_device_language_at_startup(self) -> None:
        for mode in LaunchMode:
            for language in Language:
                with self.subTest(mode=mode, language=language):
                    settings = Settings(language=language, bgm_volume=1, se_volume=2)
                    repository = Mock()
                    game = Game(
                        settings=settings, settings_repository=repository,
                        palette_shifter=Mock(base_colors=(0x000000,)), launch_mode=mode,
                    )
                    expected = Language.JAPANESE if mode is LaunchMode.EXHIBITION else language
                    self.assertIs(game.settings.language, expected)
                    self.assertIs(settings.language, language)
                    self.assertEqual(game.settings.bgm_volume, 1)
                    self.assertEqual(game.settings.se_volume, 2)
                    repository.save.assert_not_called()

    def test_exhibition_language_is_disabled_and_cursor_skips_it(self) -> None:
        for mode in LaunchMode:
            with self.subTest(mode=mode):
                game = self.game(mode)
                game._build_settings_window()
                cursor = game.settings_cursor
                keys = [target.key for target in cursor.targets]
                self.assertEqual("language" in keys, mode is not LaunchMode.EXHIBITION)
                self.assertEqual(cursor.selected_key, "bgm" if mode is LaunchMode.EXHIBITION else "language")
                texts = game._settings_window_texts("language")
                language_row = [text for text in texts if text.y == 2]
                self.assertEqual(len(language_row), 3)
                expected_color = DISABLED_COLOR if mode is LaunchMode.EXHIBITION else DEFAULT_TEXT_COLOR
                self.assertTrue(all(text.color == expected_color for text in language_row))
                self.assertEqual(next(text.text for text in language_row if text.x == SETTINGS_VALUE_X), "にほんご")
                if mode is LaunchMode.EXHIBITION:
                    self.assertFalse(any(text.y >= SETTINGS_GUIDE_Y for text in texts))
                    placements = game.settings_window.set_cursor.call_args.args[0]
                    self.assertEqual(placements[0].y, 5)
                    guide = game._settings_window_texts(cursor.selected_key)
                    self.assertTrue(any(text.y >= SETTINGS_GUIDE_Y for text in guide))
                    for _step in range(len(cursor.targets) * 2):
                        cursor.move_up()
                        self.assertNotEqual(cursor.selected_key, "language")

    def test_only_exhibition_blocks_language_changes(self) -> None:
        for mode in LaunchMode:
            for distance in (-1, 1):
                with self.subTest(mode=mode, distance=distance):
                    game = self.game(mode)
                    game.settings_repository = Mock()
                    game.settings_cursor = Mock(selected_key="language")
                    game._build_main_windows = Mock()
                    game._refresh_settings_window = Mock()
                    game._change_setting(distance)
                    if mode is LaunchMode.EXHIBITION:
                        self.assertIs(game.settings.language, Language.JAPANESE)
                        game.settings_repository.save.assert_not_called()
                        game._build_main_windows.assert_not_called()
                    else:
                        self.assertIs(game.settings.language, Language.ENGLISH)
                        game.settings_repository.save.assert_called_once_with(game.settings)
                        game._build_main_windows.assert_called_once()

    def test_exhibition_keeps_device_language_when_saving_settings_and_returning_to_title(self) -> None:
        for language in Language:
            with self.subTest(language=language), tempfile.TemporaryDirectory() as directory, patch.dict("game.os.environ", {}, clear=True):
                repository = SettingsRepository(Path(directory) / "settings.json")
                preferred = Settings(language=language, bgm_volume=1, se_volume=2)
                repository.save(preferred)
                game = Game(
                    settings=Game.settings_from_environment(repository),
                    settings_repository=repository,
                    palette_shifter=Mock(base_colors=(0x000000,)),
                    launch_mode=LaunchMode.EXHIBITION,
                )
                game.settings_cursor = Mock(selected_key="bgm")
                game._refresh_settings_window = Mock()
                game._change_setting(1)
                saved = repository.load()
                self.assertIs(saved.language, language)
                self.assertEqual(saved.bgm_volume, 2)
                self.assertEqual(saved.se_volume, 2)
                self.assertIs(game.settings.language, Language.JAPANESE)
                for _reset in range(2):
                    game._return_to_start_screen()
                    self.assertIs(game.settings.language, Language.JAPANESE)
                    self.assertEqual(game.settings.bgm_volume, 2)
                    self.assertIsNotNone(game.title_scene)
                    restored = Game.settings_from_environment(repository)
                    self.assertIs(restored.language, language)
                    self.assertEqual(json.loads(os.environ[GAME_SETTINGS_ENV])["language"], language.value)
                game.settings = game.settings.with_screen_scale(4)
                with patch("game.pyxel.reset") as reset:
                    game._return_to_start_screen()
                reset.assert_called_once_with()
                restarted = Game(
                    settings=Game.settings_from_environment(repository),
                    settings_repository=repository,
                    palette_shifter=Mock(base_colors=(0x000000,)),
                    launch_mode=LaunchMode.EXHIBITION,
                )
                self.assertIs(restarted.settings.language, Language.JAPANESE)
                self.assertEqual(restarted.settings.screen_scale, 4)
                restarted._return_to_start_screen()
                self.assertIs(restarted.settings.language, Language.JAPANESE)
                self.assertIs(Game.settings_from_environment(repository).language, language)
                normal = Game(
                    settings=repository.load(), settings_repository=repository,
                    palette_shifter=Mock(base_colors=(0x000000,)), launch_mode=LaunchMode.NORMAL,
                )
                self.assertIs(normal.settings.language, language)

    def test_title_waits_for_confirm_without_reading_slots_or_counting_play_time(self) -> None:
        for mode in LaunchMode:
            with self.subTest(mode=mode):
                game = self.game(mode)
                game.input_reader.poll.return_value = InputState()
                game.update()
                game.update()
                self.assertIsNotNone(game.title_scene)
                self.assertIsNone(game.start_screen)
                self.assertIsNone(game.pending_screen_change)
                self.assertEqual(game.save_data.play_time_frames, 0)
                game.save_repository.summaries.assert_not_called()
                game.save_repository.summary.assert_not_called()

    def test_first_title_confirm_shows_controls_then_routes_each_mode_after_acknowledgement(self) -> None:
        for mode in LaunchMode:
            with self.subTest(mode=mode), patch("game.StartMenuOverlay") as start_menu:
                game = self.game(mode)
                game.save_repository.summaries.reset_mock()
                game._start_field_event = Mock(return_value=True)
                game._update_field = Mock()
                game.input_reader.poll.return_value = InputState(confirm=InputButton(triggered=True, held=True))
                game.update()
                self.assertIs(game.pending_screen_change, GameScreenChange.SHOW_CONTROL_GUIDE)
                game.input_reader.poll.return_value = InputState(confirm=InputButton(held=True))
                for _frame in range(2 * game.fade.frame_count + WINDOW_ANIMATION_FRAME_COUNT + 1):
                    game.update()
                self.assertIsNone(game.title_scene)
                self.assertIsNotNone(game.control_guide)
                self.assertTrue(game.control_guide.window.is_open)
                self.assertEqual(game.save_data.play_time_frames, 0)
                game.settings_repository.save.assert_not_called()
                game.save_repository.summaries.assert_not_called()
                game._start_field_event.assert_not_called()
                game.input_reader.poll.return_value = InputState()
                game.update()
                game.input_reader.poll.return_value = InputState(confirm=InputButton(triggered=True, held=True))
                game.update()
                self.assertEqual(game.settings.control_guide_device, "keyboard")
                game.settings_repository.save.assert_called_once_with(game.settings)
                expected = GameScreenChange.START_GAME if mode is LaunchMode.EXHIBITION else GameScreenChange.SHOW_START_MENU
                self.assertIs(game.pending_screen_change, expected)
                game.input_reader.poll.return_value = InputState(confirm=InputButton(held=True))
                for _frame in range(2 * game.fade.frame_count + 1):
                    game.update()
                self.assertIsNone(game.title_scene)
                self.assertIsNone(game.control_guide)
                self.assertIsNone(game.pending_screen_change)
                if mode is LaunchMode.EXHIBITION:
                    start_menu.assert_not_called()
                    game.save_repository.summaries.assert_not_called()
                    self.assertIsNone(game.start_screen)
                    self.assertTrue(game.showing_field)
                    self.assertEqual(game.party[0].internal_level, 3)
                    game._start_field_event.assert_called_once_with(NEW_GAME_EVENT_ID)
                else:
                    start_menu.assert_called_once()
                    game.save_repository.summaries.assert_called_once_with()
                    self.assertIs(game.start_screen, start_menu.return_value)
                    self.assertFalse(game.showing_field)
                    game._start_field_event.assert_not_called()

    def test_startup_guide_compares_acknowledged_device_and_exhibition_always_shows(self) -> None:
        for mode in LaunchMode:
            for acknowledged in (None, "keyboard", "gamepad"):
                for device in InputDevice:
                    with self.subTest(mode=mode, acknowledged=acknowledged, device=device):
                        game = self.game(mode)
                        if acknowledged is not None:
                            game.settings = game.settings.with_control_guide_device(acknowledged)
                        game._begin_screen_change = Mock()
                        game._finish_title(device)
                        expected = (
                            GameScreenChange.SHOW_CONTROL_GUIDE
                            if mode is LaunchMode.EXHIBITION or acknowledged != device.value
                            else GameScreenChange.SHOW_START_MENU
                        )
                        game._begin_screen_change.assert_called_once_with(expected)

    def test_cancel_controls_returns_to_title_without_acknowledging_or_reading_saves(self) -> None:
        for mode in LaunchMode:
            with self.subTest(mode=mode):
                game = self.game(mode)
                game.pending_control_guide_device = InputDevice.KEYBOARD
                game._show_control_guide()
                game.input_reader.poll.return_value = InputState()
                for _frame in range(WINDOW_ANIMATION_FRAME_COUNT + 1):
                    game.update()
                game.input_reader.poll.return_value = InputState(cancel=InputButton(triggered=True, held=True))
                game.update()
                game.input_reader.poll.return_value = InputState(cancel=InputButton(held=True))
                for _frame in range(WINDOW_ANIMATION_FRAME_COUNT):
                    game.update()
                self.assertIsNotNone(game.title_scene)
                self.assertIsNone(game.control_guide)
                self.assertIsNone(game.settings.control_guide_device)
                game.settings_repository.save.assert_not_called()
                game.save_repository.summaries.assert_not_called()
                self.assertEqual(game.save_data.play_time_frames, 0)

    def test_acknowledging_guide_preserves_exhibition_device_language_and_survives_title_return(self) -> None:
        for mode in LaunchMode:
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                repository = SettingsRepository(Path(directory) / "settings.json")
                game = Game(
                    settings=Settings(language=Language.ENGLISH), settings_repository=repository,
                    palette_shifter=Mock(base_colors=(0x000000,)), launch_mode=mode,
                )
                self.assertTrue(game._confirm_control_guide(InputDevice.GAMEPAD))
                saved = repository.load()
                self.assertEqual(saved.control_guide_device, "gamepad")
                self.assertIs(saved.language, Language.ENGLISH)
                game._return_to_start_without_window_restart()
                self.assertEqual(game.settings.control_guide_device, "gamepad")
                game._begin_screen_change = Mock()
                game._finish_title(InputDevice.GAMEPAD)
                expected = (
                    GameScreenChange.SHOW_CONTROL_GUIDE
                    if mode is LaunchMode.EXHIBITION else GameScreenChange.SHOW_START_MENU
                )
                game._begin_screen_change.assert_called_once_with(expected)

    def test_failed_guide_settings_save_does_not_acknowledge_input_device(self) -> None:
        game = self.game(LaunchMode.NORMAL)
        game.settings_repository.save.side_effect = SettingsSystemError("cannot save")
        game.alert.start = Mock()
        self.assertFalse(game._confirm_control_guide(InputDevice.GAMEPAD))
        self.assertIsNone(game.settings.control_guide_device)
        game.alert.start.assert_called_once_with()

    def test_only_exhibition_starts_at_party_level_three(self) -> None:
        for mode in LaunchMode:
            with self.subTest(mode=mode):
                game = self.game(mode)
                level = 3 if mode is LaunchMode.EXHIBITION else 1
                experience = 88 if mode is LaunchMode.EXHIBITION else 0
                self.assertEqual(game.save_data.experience, experience)
                for member in game.party:
                    expected = level if member.definition.key == FIORA_CHARACTER_KEY else member.definition.joining_internal_level(level)
                    self.assertEqual(member.internal_level, expected)
                    self.assertEqual(member.refresh_internal_level(experience), expected)
                    self.assertEqual(member.experience_offset, required_experience_for_level(expected) - experience)
                    self.assertEqual(member.hp, member.calculated_max_hp())
                    self.assertEqual(member.mp, member.calculated_max_mp())
                fiora = game.character_states[FIORA_CHARACTER_KEY]
                rod = fiora.proficiency(ProficiencyKind.ROD)
                self.assertEqual((rod.level, rod.progress), (1, 0))
                for proficiency in fiora.proficiencies.values():
                    self.assertEqual(proficiency.level, 1 if proficiency.aptitude else 0)
                    self.assertEqual(proficiency.progress, 0)

    def test_exhibition_level_survives_save_load_and_next_level(self) -> None:
        game = self.game(LaunchMode.EXHIBITION)
        document = create_save_document(
            save_data=game.save_data, active_party=game.party,
            character_states=game.character_states, inventory=game.inventory_system,
            map_id=NEW_GAME_MAP_ID, position=FieldPosition(39, 43), facing=Direction.UP,
        )
        self.assertNotIn("launch_mode", document)
        restored = restore_save_document(
            document, character_records=game.character_records,
            items=game.items, skills=game.skills,
        )
        fiora = restored.character_states[FIORA_CHARACTER_KEY]
        self.assertEqual(restored.save_data.experience, 88)
        self.assertEqual(fiora.experience_offset, 0)
        self.assertEqual(fiora.internal_level, 3)
        self.assertEqual(fiora.refresh_internal_level(required_experience_for_level(4) - 1), 3)
        self.assertEqual(fiora.refresh_internal_level(
            required_experience_for_level(4)
        ), 4)

    def test_loading_preserves_saved_levels_and_current_launch_mode(self) -> None:
        for mode in LaunchMode:
            with self.subTest(mode=mode):
                game = self.game(mode)
                saved_party = create_fixture_party(
                    game.items, game.skills, character_keys=INITIAL_PARTY_KEYS,
                    internal_level=7,
                )
                game.save_data.experience = required_experience_for_level(7)
                for member in saved_party:
                    member.set_joining_experience_offset(game.save_data.experience)
                location = {"playthrough": True} if mode is LaunchMode.PLAYTHROUGH else {
                    "map_id": NEW_GAME_MAP_ID, "position": FieldPosition(39, 43), "facing": Direction.UP,
                }
                document = create_save_document(
                    save_data=game.save_data, active_party=saved_party,
                    character_states={member.definition.key: member for member in saved_party},
                    inventory=game.inventory_system, **location,
                )
                game.pending_loaded_state = restore_save_document(
                    document, character_records=game.character_records,
                    items=game.items, skills=game.skills,
                )
                if mode is not LaunchMode.PLAYTHROUGH:
                    game.pending_loaded_map = game.current_map
                    game.pending_loaded_field = game.field
                    game.pending_loaded_renderer = game.field_renderer
                game.pending_load_slot = 1
                game._apply_start_game()
                self.assertIs(game.launch_mode, mode)
                self.assertEqual([member.internal_level for member in game.party], [7, 7])

    def test_exhibition_battle_rewards_add_to_initial_shared_experience(self) -> None:
        game = self.game(LaunchMode.EXHIBITION)
        for expected_experience, expected_level in ((103, 3), (118, 3), (133, 3), (148, 4)):
            progression = BattleProgression((EnemyProgressionData(5, 4, 4, 0),))
            growth = progression.settle(game.save_data, game.party)
            self.assertEqual(growth.experience_gained, 15)
            self.assertEqual(game.save_data.experience, expected_experience)
            self.assertEqual(game.party[0].internal_level, expected_level)
            self.assertEqual(game.party[0].experience_offset, 0)

    def test_mode_growth_limits_reach_battle_and_both_field_spell_paths(self) -> None:
        expected = {
            LaunchMode.NORMAL: (None, 999999),
            LaunchMode.EXHIBITION: (2, 500),
            LaunchMode.DEMO: (4, 5000),
            LaunchMode.BETA: (None, 999999),
        }
        for mode, (proficiency_limit, experience_limit) in expected.items():
            with self.subTest(mode=mode), \
                patch("game.BattleScene.create") as battle, \
                patch("game.SpellMenuOverlay") as spell, \
                patch("game.AutoRecoveryOverlay") as recovery:
                game = self.game(mode)
                game._build_battle_scene(Mock())
                game._start_spell()
                game._start_auto_recovery()
                for target in (battle, spell, recovery):
                    self.assertEqual(
                        target.call_args.kwargs["proficiency_level_limit"], proficiency_limit
                    )
                self.assertEqual(battle.call_args.kwargs["experience_limit"], experience_limit)

    def test_experience_value_uses_positive_color_at_each_mode_limit(self) -> None:
        for mode, limit in (
            (LaunchMode.NORMAL, 999999), (LaunchMode.EXHIBITION, 500),
            (LaunchMode.DEMO, 5000), (LaunchMode.BETA, 999999),
        ):
            with self.subTest(mode=mode):
                game = self.game(mode)
                for experience, expected_color in (
                    (limit - 1, DEFAULT_TEXT_COLOR),
                    (limit, POSITIVE_COLOR),
                    (limit + 1, POSITIVE_COLOR),
                    (0, DEFAULT_TEXT_COLOR),
                ):
                    with self.subTest(experience=experience):
                        game.save_data.experience = experience
                        game._refresh_info_window_texts()
                        placements = game._main_info_window_texts()
                        self.assertEqual(placements[3].color, expected_color)
                        self.assertEqual(placements[2].color, DEFAULT_TEXT_COLOR)
                        self.assertEqual(placements[1].color, DEFAULT_TEXT_COLOR)
                        self.assertEqual(
                            game.info_window.add_text.call_args_list[-5].kwargs["color"],
                            expected_color,
                        )

    def test_capped_experience_and_growth_survive_save_restore(self) -> None:
        for mode, limit, expected_level in (
            (LaunchMode.EXHIBITION, 500, 8), (LaunchMode.DEMO, 5000, 18),
        ):
            with self.subTest(mode=mode):
                game = self.game(mode)
                game.save_data.experience = limit - 5
                growth = BattleProgression((EnemyProgressionData(5, 4, 4, 0),)).settle(
                    game.save_data, game.party,
                    proficiency_level_limit=mode.proficiency_level_limit,
                    experience_limit=mode.experience_limit,
                )
                self.assertEqual(growth.experience_gained, 5)
                self.assertEqual(game.party[0].internal_level, expected_level)
                document = create_save_document(
                    save_data=game.save_data, active_party=game.party,
                    character_states=game.character_states, inventory=game.inventory_system,
                    map_id=NEW_GAME_MAP_ID, position=FieldPosition(39, 43), facing=Direction.UP,
                )
                restored = restore_save_document(
                    document, character_records=game.character_records,
                    items=game.items, skills=game.skills,
                )
                self.assertEqual(restored.save_data.experience, limit)
                self.assertEqual(restored.character_states[FIORA_CHARACTER_KEY].internal_level, expected_level)
                growth = BattleProgression((EnemyProgressionData(5, 4, 4, 0),)).settle(
                    restored.save_data, tuple(restored.character_states.values()),
                    proficiency_level_limit=mode.proficiency_level_limit,
                    experience_limit=mode.experience_limit,
                )
                self.assertEqual(growth.experience_gained, 0)

    def test_return_to_start_keeps_launch_mode_and_resets_initial_party(self) -> None:
        for mode in LaunchMode:
            with self.subTest(mode=mode):
                game = self.game(mode)
                game.party[0].internal_level = 40
                game._return_to_start_without_window_restart()
                self.assertIs(game.launch_mode, mode)
                self.assertEqual(game.party[0].internal_level, 3 if mode is LaunchMode.EXHIBITION else 1)
                self.assertEqual(game.save_data.experience, 88 if mode is LaunchMode.EXHIBITION else 0)
                self.assertIsNotNone(game.title_scene)
                self.assertIsNone(game.start_screen)

    def test_message_then_reset_returns_to_title_after_release_in_both_event_contexts(self) -> None:
        catalog = EventCatalog.from_document({
            "format_version": 1, "source_sha256": "0" * 64,
            "flags": ["sample.after_reset"],
            "events": {"sample.end": {"commands": [
                {"command": "message", "message_id": "sample.finished"},
                {"command": "reset_game"},
                {"command": "set_flag", "flag_id": "sample.after_reset"},
            ]}},
        })
        for mode in LaunchMode:
            for context in EventContext:
                with self.subTest(mode=mode, context=context), patch("game.EventMessageOverlay") as message:
                    game = self.game(mode)
                    game.title_scene = None
                    game.showing_field = True
                    game.save_data.gold = 123
                    game.event_catalog = catalog
                    battle = Mock() if context is EventContext.BATTLE else None
                    game.battle_scene = battle
                    if context is EventContext.BATTLE:
                        game._start_battle_event("sample.end")
                    else:
                        self.assertTrue(game._start_field_event("sample.end"))
                    message.return_value.update.return_value = False
                    game._update_event(InputState())
                    self.assertFalse(game._returning_to_start)
                    self.assertIsInstance(game.event_effect, MessageEffect)
                    message.return_value.update.return_value = True
                    held = InputState(confirm=InputButton(triggered=True, held=True))
                    game._update_event(held)
                    self.assertIsInstance(game.event_effect, ResetGameEffect)
                    self.assertTrue(game._returning_to_start)
                    game.input_reader.poll.return_value = held
                    with patch.object(game, "_update_event", wraps=game._update_event) as update_event:
                        for _frame in range(3):
                            game.update()
                        update_event.assert_not_called()
                    self.assertIsNone(game.title_scene)
                    self.assertNotIn("sample.after_reset", game.save_data.event_flags)
                    if battle is not None:
                        battle.update.assert_not_called()
                    game.input_reader.poll.return_value = InputState()
                    game.update()
                    self.assertIs(game.launch_mode, mode)
                    self.assertIsNotNone(game.title_scene)
                    self.assertIsNone(game.start_screen)
                    self.assertIsNone(game.event_runner)
                    self.assertIsNone(game.event_effect)
                    self.assertIsNone(game.battle_scene)
                    self.assertEqual(game.save_data.gold, 0)
                    self.assertEqual(game.save_data.event_flags, set())
                    self.assertEqual(game.save_data.experience, 88 if mode is LaunchMode.EXHIBITION else 0)
                    game.save_repository.save.assert_not_called()
                    if battle is not None:
                        battle.release_palette_variants.assert_called_once_with()

    def test_debug_label_cursor_and_entry_are_available_in_normal_and_playthrough(self) -> None:
        for mode in LaunchMode:
            with self.subTest(mode=mode):
                available = mode in (LaunchMode.NORMAL, LaunchMode.PLAYTHROUGH)
                game = self.game(mode)
                game._build_settings_window()
                keys = [target.key for target in game.settings_window.set_cursor.call_args.args[0]]
                texts = [placement.text for placement in game._settings_window_texts("language")]
                self.assertEqual("debug" in keys, available)
                self.assertEqual("デバッグメニュー" in texts, available)
                with patch("game.DebugMenuOverlay") as overlay:
                    game._start_debug_menu()
                self.assertEqual(overlay.called, available)
                self.assertEqual(game.debug_screen is not None, available)

    def test_debug_flag_editor_receives_registered_flags_and_live_save_data(self) -> None:
        game = self.game(LaunchMode.NORMAL)
        game.event_catalog = EventCatalog(flag_ids=frozenset({"quest.done", "quest.started"}))
        game._build_settings_window()

        with patch("game.DebugMenuOverlay") as overlay:
            game._start_debug_menu()

        self.assertIs(overlay.call_args.kwargs["flag_ids"], game.event_catalog.flag_ids)
        self.assertIs(overlay.call_args.kwargs["save_data"], game.save_data)
        self.assertIs(overlay.call_args.kwargs["encounter_system"], game.encounter_system)

    def test_only_exhibition_save_command_is_disabled_in_all_languages(self) -> None:
        for mode in LaunchMode:
            game = self.game(mode)
            for language in Language:
                with self.subTest(mode=mode, language=language), patch("game.WindowFactory") as factory:
                    game.settings = Settings(language=language)
                    game._build_main_windows(animate=False)
                    texts = factory.return_value.create.call_args_list[1].args[4]
                    for (command, _text_key), text in zip(MENU_COMMANDS, texts, strict=True):
                        expected = DISABLED_COLOR if command == "save" and mode is LaunchMode.EXHIBITION else DEFAULT_TEXT_COLOR
                        self.assertEqual(text.color, expected)
                    targets = game.command_window.set_cursor.call_args.args[0]
                    self.assertIn("save", [target.key for target in targets])

    def test_confirming_save_alerts_only_in_exhibition_and_keeps_menu_active(self) -> None:
        for mode in LaunchMode:
            with self.subTest(mode=mode), patch("game.SaveMenuOverlay") as save_screen:
                game = self.game(mode)
                game.title_scene = None
                game.save_repository.reset_mock()
                game.alert = Mock()
                game.command_cursor = Mock(selected_key="save", active=True)
                game.input_reader.poll.return_value = InputState(confirm=InputButton(triggered=True, held=True))
                save_screen.return_value.update.return_value = False
                game.update()
                if mode is LaunchMode.EXHIBITION:
                    game.alert.start.assert_called_once_with()
                    self.assertTrue(game.command_cursor.active)
                    self.assertEqual(game.command_cursor.selected_key, "save")
                    self.assertIsNone(game.pending_screen_change)
                    self.assertFalse(game.fade.is_active)
                else:
                    self.assertIs(game.pending_screen_change, GameScreenChange.OPEN_SAVE)
                game.input_reader.poll.return_value = InputState(confirm=InputButton(held=True))
                for _frame in range(2 * game.fade.frame_count):
                    game.update()
                if mode is LaunchMode.EXHIBITION:
                    save_screen.assert_not_called()
                    game.save_repository.summaries.assert_not_called()
                    game.save_repository.save.assert_not_called()
                    game.alert.start.assert_called_once_with()
                    self.assertIsNone(game.save_screen)
                else:
                    save_screen.assert_called_once()
                    game.save_repository.summaries.assert_called_once_with()
                    game.alert.start.assert_not_called()
                    self.assertIs(game.save_screen, save_screen.return_value)

    def test_game_injects_mode_into_field_and_battle_event_runners(self) -> None:
        for mode in LaunchMode:
            for context in EventContext:
                with self.subTest(mode=mode, context=context):
                    game = self.game(mode)
                    game.event_catalog = EventCatalog.from_document({
                        "format_version": 1, "source_sha256": "0" * 64, "flags": [],
                        "events": {"sample.run": {"commands": [{
                            "command": "branch",
                            "condition": {"type": "launch_mode", "mode": mode.value},
                            "then": [{"command": "message", "message_id": "sample.matches"}],
                            "else": [{"command": "message", "message_id": "sample.other"}],
                        }]}},
                    })
                    game._continue_event = Mock()
                    if context is EventContext.FIELD:
                        self.assertTrue(game._start_field_event("sample.run"))
                    else:
                        game._start_battle_event("sample.run")
                    self.assertIs(game.event_runner.context, context)
                    self.assertEqual(game.event_runner.advance(), MessageEffect("sample.matches"))

    def playthrough(self) -> Game:
        game = self.game(LaunchMode.PLAYTHROUGH)
        game.settings = game.settings.with_in_game_hints_enabled(False)
        game.playthrough_catalog = parse_playthrough({
            "format_version": 1,
            "menu": [
                {"id": "open", "type": "simple_event", "target_id": "test.open"},
                {"id": "trial", "type": "dungeon", "target_id": "trial",
                 "condition": {"type": "all", "conditions": [
                     {"type": "flag_set", "flag_id": "test.opened"},
                     {"type": "flag_not_set", "flag_id": "test.defeated"},
                 ]}},
            ],
            "events": [
                {"id": "test.open", "name": "通行許可", "commands": [
                    {"command": "set_monster_level", "level": 6},
                    {"command": "set_flag", "flag_id": "test.opened"},
                    {"command": "clear_flag", "flag_id": "test.defeated"},
                ]},
                {"id": "test.challenge", "name": "門番との戦闘", "commands": [
                    {"command": "start_battle", "battle_id": "guard"},
                    {"command": "set_flag", "flag_id": "test.won"},
                ]},
            ],
        })
        game.playthrough_dungeons = {"trial": DebugDungeon("trial", "森の入口", "da3-dungeon1", (
            DungeonStep("challenge", "simple_event", event_id="test.challenge"),
            DungeonStep("spring", "healing_spring"),
        ))}
        game.event_catalog = EventCatalog.from_document({
            "format_version": 1, "source_sha256": "0" * 64,
            "flags": ["test.opened", "test.started", "test.won", "test.defeated"],
            "events": {
                "test.start": {"commands": [{"command": "set_flag", "flag_id": "test.started"}]},
                "test.defeat": {"commands": [{"command": "set_flag", "flag_id": "test.defeated"}]},
            },
            "battles": {"guard": ["Giant Spider"]},
            "battle_start_events": {"guard": "test.start"},
            "battle_defeat_events": {"guard": "test.defeat"},
        })
        game._apply_start_game()
        return game

    def open_playthrough_debug_menu(self, game: Game) -> None:
        game.fonts = FontResources()
        game.input_reader.poll.return_value = InputState(menu=InputButton(triggered=True))
        game.update()
        while game.fade.is_active:
            game._update_fade()
        self.assertFalse(game.showing_field)

        confirm = InputState(confirm=InputButton(triggered=True))
        game.input_reader.poll.return_value = confirm
        game.command_cursor.select_key("config")
        game.update()
        game.settings_cursor.select_key("debug")
        game.update()
        self.assertIsNotNone(game.debug_screen)

    def test_playthrough_debug_flag_edits_survive_return_from_settings(self):
        for in_dungeon in (False, True):
            with self.subTest(in_dungeon=in_dungeon):
                game = self.playthrough()
                if in_dungeon:
                    game.pending_debug_dungeon = game.playthrough_dungeons["trial"]
                    game._apply_debug_dungeon()
                    scene = game.debug_dungeon_scene
                    checkpoint = DungeonCheckpoint("trial", "spring", 0, True)
                    scene.resume(checkpoint)

                self.open_playthrough_debug_menu(game)
                self.assertEqual(game.debug_screen.teleport_targets, ())
                game.debug_screen.main_cursor.select_key("event_flags")
                game.update()
                game.debug_screen.flag_menu.cursor.select_key("test.opened")
                game.update()
                self.assertIn("test.opened", game.save_data.event_flags)

                game.input_reader.poll.return_value = InputState(cancel=InputButton(triggered=True))
                game.update()  # Flag list to debug menu.
                game.update()  # Debug menu to settings.
                self.assertIsNone(game.debug_screen)
                self.assertTrue(game.settings_cursor.active)
                game.update()  # Settings to party menu.
                game.update()  # Party menu to exploration.
                while game.fade.is_active:
                    game._update_fade()
                self.assertTrue(game.showing_field)
                if in_dungeon:
                    self.assertIs(game.debug_dungeon_scene, scene)
                    self.assertEqual(scene.progress.checkpoint(), checkpoint)
                else:
                    game.input_reader.poll.return_value = InputState()
                    game.update()
                    self.assertEqual(
                        [entry.id for entry, _name in game.playthrough_scene.entries],
                        ["open", "trial"],
                    )

    def test_playthrough_debug_encounter_returns_to_same_dungeon_step(self):
        game = self.playthrough()
        game.pending_debug_dungeon = game.playthrough_dungeons["trial"]
        game._apply_debug_dungeon()
        scene = game.debug_dungeon_scene
        checkpoint = DungeonCheckpoint("trial", "spring", 0, True)
        scene.resume(checkpoint)
        self.open_playthrough_debug_menu(game)

        game.debug_screen.main_cursor.select_key("encounter")
        game.update()
        game.debug_screen.encounter_menu.cursor.select_key("start")
        encounter = BattleEncounter(("Giant Spider",))
        with patch.object(game, "_create_random_battle_encounter", return_value=encounter):
            game.update()
        self.assertIsNotNone(game.encounter_transition)
        self.assertIs(game.pending_debug_battle_encounter, encounter)
        self.assertIsNone(game.debug_screen)
        self.assertTrue(game.showing_field)

        game.battle_scene = Mock(return_bgm_start_sec=0.0)
        front, rear = game.party
        front.hp = 0
        front.formation_row = FormationRow.FRONT
        rear.hp = 1
        rear.formation_row = FormationRow.BACK
        before_return = scene.window
        game.battle_return_result = BattleResult.VICTORY
        game._apply_battle_return()
        self.assertIs(game.debug_dungeon_scene, scene)
        self.assertEqual(scene.progress.checkpoint(), checkpoint)
        self.assertEqual(game.save_data.battle_count, 1)
        self.assertIsNot(scene.window, before_return)
        self.assertEqual(front.hp, 0)
        self.assertEqual(rear.hp, 1)
        self.assertTrue(rear.is_front_row)

    @patch("game.play_se")
    def test_playthrough_roads_exit_save_restore_forced_return_and_teleport(self, _play):
        from tests.test_playthrough_travel import sample_field

        game = self.playthrough()
        data = sample_field()
        data["menu"][-1]["target_id"] = "test.village"
        data["events"].append({"id": "test.village", "name": "村", "commands": [
            {"command": "set_flag", "flag_id": "test.entered_village"}
        ]})
        data["events"].append({"id": "test.cross", "name": "通過", "commands": [
            {"command": "branch", "condition": {"type": "playthrough_location", "location_id": "forest_izayoi"},
             "then": [{"command": "set_flag", "flag_id": "test.reverse"}], "else": []}
        ]})
        game.playthrough_catalog = parse_playthrough(data)
        game.playthrough_dungeons["trial"] = DebugDungeon("trial", "森", "da3-dungeon1", (
            DungeonStep("last", "simple_event", event_id="test.cross"),
        ))
        game._apply_start_game()

        def finish_fade():
            while game.fade.is_active:
                game._update_fade()

        def select(key):
            entry = next(e for e, _ in game.playthrough_scene.entries if e.id == key)
            game._select_playthrough_entry(entry)
            finish_fade()

        def pos():
            return game.save_data.playthrough_location_id

        self.assertEqual(pos(), "fairy_village")
        select("town")
        select("west")
        self.assertEqual(pos(), "forest_halwell")
        self.assertEqual(game.playthrough_scene.cursor.selected_key.id, "west")
        self.assertIsNone(game.debug_dungeon_scene)
        select("west")
        game.debug_dungeon_scene.on_exit()
        finish_fade()
        self.assertEqual(pos(), "forest_halwell")
        select("west")
        game.debug_dungeon_scene.advance()
        game.input_reader.poll.return_value = InputState()
        game.update()
        self.assertIsNone(game.debug_dungeon_scene.progress.current)
        with tempfile.TemporaryDirectory() as directory:
            game.save_repository = SaveRepository(Path(directory))
            self.assertIsNotNone(game._save_to_slot(1))
            self.assertTrue(game._load_from_slot(1))
            finish_fade()
            self.assertEqual(pos(), "forest_halwell")
            self.assertIsNone(game.debug_dungeon_scene.progress.current)
        scene = game.debug_dungeon_scene
        self.assertEqual([target.key for target in scene.cursor.targets], ["exit", "back"])
        self.assertEqual([line.text for line in scene.window.texts][-2:], ["外に出る", "戻る"])
        scene.update(InputState(confirm=InputButton(triggered=True)))
        finish_fade()
        self.assertEqual(pos(), "forest_izayoi")
        select("village")
        self.assertEqual(pos(), "village")
        self.assertEqual(game.playthrough_scene.cursor.selected_key.id, "village")
        self.assertNotIn("test.entered_village", game.save_data.event_flags)
        self.assertNotIn("village", game.save_data.visited_site_ids)
        select("village")
        self.assertIn("test.entered_village", game.save_data.event_flags)
        self.assertIn("village", game.save_data.visited_site_ids)
        self.assertEqual([e.id for e in game._visited_playthrough_teleport_entries(origin_event_id="visit.town")],
                         ["town"])
        select("east")
        select("east")
        game.debug_dungeon_scene.advance()
        game.update()
        self.assertIn("test.reverse", game.save_data.event_flags)
        self.assertTrue(game._start_teleport("town", source="item"))
        finish_fade()
        self.assertEqual(pos(), "fairy_village")
        self.assertIsNone(game.debug_dungeon_scene)

        data["events"][-1]["commands"] = [{"command": "force_field_move", "location_id": "forest_izayoi"}]
        game.playthrough_catalog = parse_playthrough(data)
        select("west")
        select("west")
        game.debug_dungeon_scene.advance()
        game.update()
        finish_fade()
        self.assertIsNone(game.debug_dungeon_scene)
        self.assertEqual(pos(), "forest_izayoi")
        self.assertEqual([e.id for e, _ in game.playthrough_scene.entries], ["east", "village"])

    def test_playthrough_starts_at_menu_and_updates_conditions_from_simple_event(self):
        game = self.playthrough()
        self.assertFalse(hasattr(game, "current_map"))
        self.assertEqual(game.save_data.event_flags, set())
        self.assertEqual(tuple(member.definition.key for member in game.party), INITIAL_PARTY_KEYS)
        self.assertEqual([(entry.id, name) for entry, name in game.playthrough_scene.entries],
                         [("open", "通行許可")])
        self.assertEqual([target.key.id for target in game.playthrough_scene.cursor.targets], ["open"])
        game._select_playthrough_entry(game.playthrough_scene.entries[0][0])
        self.assertEqual(game.save_data.monster_level, 6)
        self.assertEqual([(entry.id, name) for entry, name in game.playthrough_scene.entries],
                         [("open", "通行許可"), ("trial", "森の入口")])
        game.save_data.event_flags.add("test.defeated")
        game._refresh_playthrough_menu()
        self.assertEqual([entry.id for entry, _ in game.playthrough_scene.entries], ["open"])
        game._select_playthrough_entry(game.playthrough_scene.entries[0][0])
        self.assertEqual(game.save_data.event_flags, {"test.opened"})
        self.assertEqual([entry.id for entry, _ in game.playthrough_scene.entries], ["open", "trial"])

    @patch("game.play_se")
    def test_town_bgm_follows_entry_on_foot_and_through_magic_circle(self, _play):
        from tests.test_playthrough_travel import sample_field

        for destination in ("theme-a", "theme-b", None):
            with self.subTest(destination=destination):
                game = self.playthrough()
                game.fonts = FontResources()
                data = sample_field()
                data["menu"][0]["bgm_id"] = "theme-a"
                if destination:
                    data["menu"][-1]["bgm_id"] = destination
                data["events"][0]["commands"] = [
                    {"command": "choose_facility", "facilities": [{"command": "open_magic_circle"}]},
                ]
                game.playthrough_catalog = parse_playthrough(data)
                game._apply_start_game()
                game.bgm.current_id = PLAYTHROUGH_BGM_ID
                game.bgm.play.side_effect = lambda bgm_id: setattr(game.bgm, "current_id", bgm_id)
                game.bgm.play.reset_mock()
                game.save_data.playthrough_location_id = "forest_halwell"
                town = game.playthrough_catalog.entries[0]
                game._select_playthrough_entry(town)
                game.bgm.play.assert_not_called()
                game._select_playthrough_entry(town)
                game.bgm.play.assert_called_once_with("theme-a")
                game._play_field_level_up_jingle()
                game.bgm.play_once_then.assert_called_with(ANY, "theme-a", restart=False)
                game.save_data.visited_site_ids.add("village")
                game.bgm.play.reset_mock()
                self.assertTrue(game._start_teleport("village", source="magic_circle"))
                self.assertEqual(game.fade_bgm, destination != "theme-a")
                while game.fade.is_active:
                    game._update_fade()
                expected = destination or PLAYTHROUGH_BGM_ID
                self.assertEqual(game.bgm.current_id, expected)
                self.assertEqual(game.bgm.play.call_args_list, [] if destination == "theme-a" else [call(expected)])
                game._update_event(InputState(cancel=InputButton(triggered=True)))
                self.assertEqual(game.bgm.current_id, PLAYTHROUGH_BGM_ID)
                self.assertIsNone(game.playthrough_scene.town_entry)

    def test_town_bgm_allows_event_override_and_resets_on_forced_exit(self):
        from tests.test_playthrough_travel import sample_field

        game = self.playthrough()
        data = sample_field()
        data["menu"][0]["bgm_id"] = "theme"
        data["events"][0]["commands"] = [
            {"command": "change_bgm", "bgm_id": "scene"},
            {"command": "force_field_move", "location_id": "village"},
        ]
        game.playthrough_catalog = parse_playthrough(data)
        game._apply_start_game()
        game.bgm.play.reset_mock()
        game._select_playthrough_entry(game.playthrough_catalog.entries[0])
        game._update_event(InputState())
        while game.fade.is_active:
            game._update_fade()
        self.assertEqual(game.save_data.playthrough_location_id, "village")
        self.assertEqual(game.bgm.play.call_args_list, [call("theme"), call("scene"), call(PLAYTHROUGH_BGM_ID)])
        self.assertIsNone(game.playthrough_scene.town_entry)

    def test_town_battle_resumes_destination_music_until_exit_or_defeat(self):
        from tests.test_playthrough_travel import sample_field

        for result in (BattleResult.VICTORY, BattleResult.DEFEAT):
            with self.subTest(result=result):
                game = self.playthrough()
                data = sample_field()
                data["menu"][0]["bgm_id"] = "theme"
                data["events"][0]["commands"] = [{"command": "start_battle", "battle_id": "guard"}]
                game.playthrough_catalog = parse_playthrough(data)
                game._apply_start_game()
                game._select_playthrough_entry(game.playthrough_catalog.entries[0])
                self.assertEqual(game._exploration_bgm_id(), "theme")
                game.battle_scene = Mock(return_bgm_start_sec=1.25)
                game.battle_return_result = result
                game._apply_battle_return()
                if result is BattleResult.VICTORY:
                    game.bgm.transition_to.assert_called_with("theme", start_sec=1.25)
                game._resume_event_after_battle(result)
                game.bgm.play.assert_called_with(PLAYTHROUGH_BGM_ID)
                self.assertEqual(game._exploration_bgm_id(), PLAYTHROUGH_BGM_ID)

    @patch("game.play_se")
    def test_playthrough_magic_circle_uses_other_visited_towns_without_spell_or_item(self, play_se):
        game = self.playthrough()
        game.fonts = FontResources()
        game.alert = Mock()
        game.bgm.play.side_effect = lambda bgm_id: setattr(game.bgm, "current_id", bgm_id)
        circle = {"command": "choose_facility", "facilities": [{"command": "open_magic_circle"}]}
        game.playthrough_catalog = parse_playthrough({
            "format_version": 1,
            "menu": [
                {"id": key, "type": "simple_event", "target_id": f"test.{key}", "teleport_enabled": True}
                for key in ("origin", "destination", "unvisited")
            ],
            "events": [
                {"id": "test.origin", "name": "出発の街", "commands": [
                    {"command": "change_bgm", "bgm_id": "da3-dungeon1"}, circle,
                    {"command": "set_flag", "flag_id": "test.origin_exit"},
                ]},
                {"id": "test.destination", "name": "到着の街", "commands": [
                    {"command": "set_flag", "flag_id": "test.arrived"}, circle,
                ]},
                {"id": "test.unvisited", "name": "未訪問の街", "commands": [circle]},
            ],
        })
        confirm = InputState(confirm=InputButton(triggered=True))
        cancel = InputState(cancel=InputButton(triggered=True))

        def update(input_state):
            game.input_reader.poll.return_value = input_state
            game.update()

        update(confirm)
        facilities = game.event_message
        self.assertEqual(game.playthrough_scene.town_window.texts[0].text, "【出発の街】")
        self.assertEqual(facilities.list_window.texts[0].text, "魔法陣")
        self.assert_town_window_visible(game, True)
        self.assertTrue(facilities.choices[0].enabled)
        self.assertEqual(game.save_data.visited_site_ids, {"origin"})
        update(confirm)
        self.assertEqual([t.site_id for t in facilities.teleport_menu.targets], ["origin"])
        self.assertEqual(facilities.teleport_menu.destination_map.list_window.texts[0].color, 17)
        self.assertEqual(facilities.teleport_menu.window.texts[0].text, "どこへ移動しますか？")
        self.assert_town_window_visible(game, False)
        update(confirm)
        game.alert.start.assert_called_once_with()
        self.assertIsNone(game.pending_screen_change)
        update(cancel)
        self.assertIs(game.event_message, facilities)
        self.assertIsNone(facilities.teleport_menu)
        self.assert_town_window_visible(game, True)
        update(cancel)

        game.playthrough_scene.cursor.select_key(game.playthrough_catalog.entries[1])
        update(confirm)
        update(cancel)
        game.playthrough_scene.cursor.select_key(game.playthrough_catalog.entries[0])
        update(confirm)
        game.save_data.event_flags.difference_update({"test.origin_exit", "test.arrived"})
        caster = game.party[0]
        caster.proficiency(ProficiencyKind.MYSTIC).level = 1
        caster.mp = 0
        self.assertEqual(game.inventory_system.quantity("TELEPORT RING"), 0)
        update(confirm)
        self.assertEqual(
            [(target.site_id, target.name) for target in game.event_message.teleport_menu.targets],
            [("origin", "出発の街"), ("destination", "到着の街")],
        )
        self.assertEqual(game.bgm.current_id, "da3-dungeon1")
        update(confirm)
        self.assertIs(game.pending_screen_change, GameScreenChange.PLAYTHROUGH_TELEPORT)
        while game.fade.is_active:
            game._update_fade()

        self.assertEqual(game.event_runner.event_id, "test.destination")
        self.assertEqual(game.playthrough_scene.town_window.texts[0].text, "【到着の街】")
        self.assertEqual(game.event_message.list_window.texts[0].text, "魔法陣")
        self.assertEqual(game.save_data.event_flags, {"test.arrived"})
        self.assertEqual(game.save_data.visited_site_ids, {"origin", "destination"})
        self.assertEqual(game.bgm.current_id, PLAYTHROUGH_BGM_ID)
        self.assertEqual(caster.mp, 0)
        self.assertEqual(game.inventory_system.quantity("TELEPORT RING"), 0)
        play_se.assert_called_once()

    def test_teleport_map_uses_location_ids_for_the_circle_and_destination_markers(self):
        from tests.test_playthrough_travel import sample_field
        from ui.teleport_menu import TeleportMenuOverlay

        data = sample_field()
        data["locations"][0]["map_point"] = [10, 20]
        data["locations"][-1]["map_point"] = [70, 60]
        game = self.game(LaunchMode.PLAYTHROUGH)
        game.playthrough_catalog = parse_playthrough(data)
        game.save_data.playthrough_location_id = "fairy_village"
        game.save_data.visited_site_ids.update(("town", "village"))
        # Both towns use the same event. Only the departure town is the origin.
        for event, expected_colors in ((None, [5, 5]), ("visit.town", [17, 5])):
            targets = game._playthrough_teleport_targets(origin_event_id=event)
            menu = TeleportMenuOverlay(targets=targets, fonts=FontResources(), settings=Settings(),
                                       world_map=game._teleport_world_map(), alert=Mock(), on_teleport=Mock())
            view = menu.destination_map
            self.assertEqual([label.color for label in view.list_window.texts], expected_colors)
            menu.cursor.select_key("village")
            with (patch("ui.destination_map.pyxel") as px, patch.object(view.window, "draw"),
                  patch.object(view.list_window, "draw")):
                menu.draw()
                px.circb.assert_any_call(10, 20, 3, 17)
                px.rectb.assert_any_call(65, 55, 11, 11, 37)
                for _ in range(30):
                    menu.update(InputState())
                px.reset_mock()
                menu.draw()
                px.circb.assert_not_called()
                px.rectb.assert_any_call(65, 55, 11, 11, 37)
                self.assertEqual([label.color for label in view.list_window.texts], expected_colors)
                for _ in range(30):
                    menu.update(InputState())
                menu.draw()
                px.circb.assert_any_call(10, 20, 3, 17)

    @patch("game.play_se")
    def test_playthrough_spell_and_ring_teleport_to_a_visited_simple_event(self, play_se):
        for in_dungeon, source in product((False, True), ("spell", "item")):
            with self.subTest(in_dungeon=in_dungeon, source=source), tempfile.TemporaryDirectory() as directory:
                play_se.reset_mock()
                game = self.playthrough()
                game.fonts = FontResources()
                game.playthrough_catalog = parse_playthrough({
                    "format_version": 1,
                    "menu": [
                        {"id": "town", "type": "simple_event", "target_id": "test.town",
                         "teleport_enabled": True, "bgm_id": "theme",
                         "condition": {"type": "flag_not_set", "flag_id": "test.opened"}},
                        {"id": "other", "type": "simple_event", "target_id": "test.town"},
                        {"id": "unvisited", "type": "simple_event", "target_id": "test.town",
                         "teleport_enabled": True},
                    ],
                    "events": [{"id": "test.town", "name": "試験の街", "commands": [
                        {"command": "set_flag", "flag_id": "test.opened"},
                        {"command": "set_monster_level", "level": 6},
                    ]}],
                })
                game.save_repository = SaveRepository(Path(directory))
                self.assertFalse(game._start_field_teleport("town"))
                confirm = InputState(confirm=InputButton(triggered=True))
                game.input_reader.poll.return_value = confirm
                game.update()
                self.assertEqual(game.save_data.visited_site_ids, {"town"})
                self.assertNotIn("town", [entry.id for entry, _ in game.playthrough_scene.entries])
                game.update()  # Select the unmarked field entry.
                self.assertEqual(game.save_data.visited_site_ids, {"town"})

                game.save_data.monster_level = 7
                self.assertIsNotNone(game._save_to_slot(1))
                game.save_data.visited_site_ids.clear()
                self.assertTrue(game._load_from_slot(1))
                while game.fade.is_active:
                    game._update_fade()
                self.assertEqual(game.save_data.visited_site_ids, {"town"})
                self.assertEqual(game.save_data.monster_level, 7)
                self.assertFalse(game._start_field_teleport("unvisited"))
                self.assertFalse(game._start_item_teleport("unvisited"))
                if in_dungeon:
                    game.pending_debug_dungeon = game.playthrough_dungeons["trial"]
                    game._apply_debug_dungeon()
                    game.debug_dungeon_scene.progress.activate_fade()
                    game.party[0].hp = 1

                game.showing_field = False
                if source == "spell":
                    game.party[0].proficiency(ProficiencyKind.MYSTIC).level = 8
                    game._start_spell()
                    game.update()
                    game.spell_screen.spell_cursor.select_key("TELEPORT")
                    game.update()
                    menu = game.spell_screen.teleport_menu
                else:
                    ring = "TELEPORT RING"
                    self.assertTrue(game.inventory_system.add(ring, members=game.party))
                    game._start_item()
                    game.update()  # Choose the use category.
                    game.update()  # Use the ring.
                    menu = game.item_screen.teleport_menu
                    self.assertEqual(game.inventory_system.quantity(ring), 1)
                self.assertEqual(menu.window.texts[0].text, "どこへ移動しますか？")
                self.assertEqual(menu.destination_map.list_window.texts[0].color, DEFAULT_TEXT_COLOR)
                self.assertEqual([(target.site_id, target.name) for target in menu.targets], [("town", "試験の街")])
                game.update()
                self.assertIs(game.pending_screen_change, GameScreenChange.PLAYTHROUGH_TELEPORT)
                if source == "item":
                    self.assertEqual(game.inventory_system.quantity(ring), 0)
                play_se.assert_called_once()
                self.assertEqual(game.save_data.monster_level, 7)
                game.bgm.play.reset_mock()
                while game.fade.is_active:
                    game._update_fade()

                self.assertTrue(game.showing_field)
                self.assertIsNone(game.spell_screen)
                self.assertIsNone(game.item_screen)
                self.assertIsNone(game.debug_dungeon_scene)
                self.assertEqual(game.save_data.monster_level, 6)
                self.assertEqual(game.party[0].hp, game.party[0].max_hp)
                self.assertEqual(game.bgm.play.call_args_list, [call("theme"), call(PLAYTHROUGH_BGM_ID)])
                self.assertFalse(game.save_repository.summary(AUTO_SAVE_SLOT).occupied)

    def test_playthrough_field_shows_two_columns_and_wraps_long_names(self):
        game = self.game(LaunchMode.PLAYTHROUGH)
        name = "アイゼンタール鉱山（赤）"
        game.playthrough_catalog = parse_playthrough({
            "format_version": 1,
            "menu": [
                {"id": f"destination_{index}", "type": "simple_event", "target_id": "test.visit"}
                for index in range(12)
            ],
            "events": [{"id": "test.visit", "name": name, "commands": []}],
        })
        game._apply_start_game()
        scene = game.playthrough_scene
        entries = game.playthrough_catalog.entries
        game.fonts.font_for.assert_any_call(Language.JAPANESE, role=FontRole.LARGE)
        self.assertEqual((scene.window.pixel_y, scene.window.pixel_height), (144, 96))
        self.assertEqual(scene.window.texts[0].y, 2)
        self.assertEqual(tuple(target.key for target in scene.cursor.targets), entries)
        self.assertEqual([(label.x, label.y, label.text) for label in scene.list_window.texts[:4]], [
            (5, 0, "アイゼンタール鉱山"), (5, 3, "（赤）"),
            (36, 0, "アイゼンタール鉱山"), (36, 3, "（赤）"),
        ])
        scene.update(InputState(navigation=Direction.RIGHT))
        self.assertEqual(scene.cursor.selected_key, entries[1])
        scene.update(InputState(navigation=Direction.UP))
        self.assertEqual(scene.cursor.selected_key, entries[-1])
        last_label = scene.list_window.texts[-1]
        self.assertLessEqual(scene.list_window.text_position(last_label)[1] + 12, 236)
        scene.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(scene.cursor.selected_key, entries[1])
        self.assertEqual(scene.list_window.pixel_y, 168)

    def test_map_cursor_opens_on_current_location_and_marks_selected_destination(self):
        from tests.test_playthrough_travel import sample_field

        data = sample_field()
        data["locations"][0]["map_point"] = [50, 60]
        data["locations"][1]["map_point"] = [30, 40]
        entry = data["menu"].pop(0)
        for index in range(5):
            data["menu"].append({**entry, "id": f"harbor_{index}", "local_only": True, "map_point": [70, 80]})
        data["menu"].append(entry)
        game = self.game(LaunchMode.PLAYTHROUGH)
        game.playthrough_catalog = parse_playthrough(data)
        game.playthrough_dungeons["trial"] = DebugDungeon("trial", "森", "test", ())
        game._apply_start_game()
        scene = game.playthrough_scene
        self.assertEqual(scene.cursor.selected_key.id, "town")

        self.assertEqual(scene.window.texts[0].text, "どこへ移動しますか？")
        self.assertEqual([choice.key.id for choice in scene.choices if choice.current], ["town"])
        self.assertEqual(scene.list_window.texts[-1].color, 17)

        with (patch("ui.destination_map.pyxel") as px, patch.object(scene.window, "draw"),
              patch.object(scene.list_window, "draw")):
            scene.draw()
            px.blt.assert_called_once_with(0, 0, scene.map_image, 0, 0, 256, 240)
            px.circb.assert_any_call(50, 60, 3, 17)
            px.rectb.assert_any_call(45, 55, 11, 11, 37)
            for _ in range(30):
                scene.update(InputState())
            px.reset_mock()
            scene.draw()
            px.circb.assert_not_called()
            px.rectb.assert_any_call(45, 55, 11, 11, 37)
            scene.cursor.move_up()
            game._refresh_playthrough_menu()
            self.assertEqual(scene.cursor.selected_key.id, "harbor_3")
            scene.draw()
            px.rectb.assert_any_call(65, 75, 11, 11, 37)
            scene.update(InputState(navigation=Direction.DOWN))
            scene.update(InputState(navigation=Direction.DOWN))
            scene.draw()
            self.assertEqual(scene.cursor.selected_key.id, "west")
            px.rectb.assert_any_call(25, 35, 11, 11, 37)
        game._refresh_playthrough_menu(select_current=True)
        self.assertEqual(scene.cursor.selected_key.id, "town")

    def test_playthrough_marker_slides_to_a_neighbor_before_accepting_input(self):
        from tests.test_playthrough_travel import sample_field
        from ui.destination_map import CURRENT_MOVE_FRAMES

        data = sample_field()
        data["locations"][0]["map_point"] = [50, 60]
        data["locations"][1]["map_point"] = [26, 96]
        game = self.game(LaunchMode.PLAYTHROUGH)
        game.playthrough_catalog = parse_playthrough(data)
        game.playthrough_dungeons["trial"] = DebugDungeon("trial", "森", "test", ())
        game._apply_start_game()
        scene = game.playthrough_scene
        scene.cursor.select_key(game.playthrough_catalog.entries[1])
        confirm = InputState(confirm=InputButton(triggered=True))
        game.input_reader.poll.return_value = confirm
        game.update()
        self.assertEqual(game.save_data.playthrough_location_id, "forest_halwell")
        self.assertTrue(scene.is_marker_moving)

        with (patch("ui.destination_map.pyxel") as px, patch.object(scene.window, "draw"),
              patch.object(scene.list_window, "draw")):
            scene.draw()
            px.circb.assert_any_call(50, 60, 3, 17)
            for _ in range(CURRENT_MOVE_FRAMES // 2):
                game.update()
            px.reset_mock()
            scene.draw()
            px.circb.assert_any_call(38, 78, 3, 17)
            self.assertIsNone(game.pending_screen_change)

            game.input_reader.poll.return_value = InputState(menu=InputButton(triggered=True))
            for _ in range(CURRENT_MOVE_FRAMES // 2):
                game.update()
            px.reset_mock()
            scene.draw()
            px.circb.assert_any_call(26, 96, 3, 17)
        self.assertFalse(scene.is_marker_moving)
        self.assertEqual(scene.cursor.selected_key.id, "west")
        self.assertIsNone(game.pending_screen_change)
        game.input_reader.poll.return_value = confirm
        game.update()
        self.assertIs(game.pending_screen_change, GameScreenChange.START_DEBUG_DUNGEON)

    def test_empty_playthrough_field_opens_menu_with_menu_button(self):
        game = self.game(LaunchMode.PLAYTHROUGH)
        game._apply_start_game()
        scene = game.playthrough_scene
        self.assertEqual(scene.cursor.targets, ())
        self.assertEqual([text.text for text in scene.list_window.texts], ["選べる行き先・イベントがありません"])

        game.input_reader.poll.return_value = InputState(confirm=InputButton(triggered=True))
        game.update()
        self.assertIsNone(game.pending_screen_change)
        self.assertIsNone(game.event_runner)

        game.input_reader.poll.return_value = InputState(menu=InputButton(triggered=True))
        game.update()
        self.assertIs(game.pending_screen_change, GameScreenChange.SHOW_MENU)

    def test_playthrough_recovers_without_reviving_when_simple_event_returns_to_field(self):
        game = self.playthrough()
        alive, dead = game.party
        alive.hp, alive.mp, alive.poisoned, alive.paralyzed = 1, 0, True, True
        dead.hp, dead.mp = 0, 0

        self.assertTrue(game._start_simple_event("test.challenge"))
        game._start_battle_event(game.event_catalog.battle_start_event("guard"))
        game.battle_return_result = BattleResult.VICTORY
        game._apply_battle_return()
        self.assertEqual((alive.hp, alive.mp, alive.poisoned, alive.paralyzed), (1, 0, True, True))
        self.assertEqual((dead.hp, dead.mp), (0, 0))

        game._resume_event_after_battle(BattleResult.VICTORY)

        self.assertIn("test.won", game.save_data.event_flags)
        self.assertIsNone(game.event_runner)
        self.assertEqual(
            (alive.hp, alive.mp, alive.poisoned, alive.paralyzed),
            (alive.max_hp, alive.max_mp, False, False),
        )
        self.assertEqual((dead.hp, dead.mp), (0, dead.max_mp))

    def town_with_facilities(self):
        from tests.test_playthrough_travel import sample_field

        game = self.playthrough()
        game.fonts = FontResources()
        data = sample_field()
        data["menu"][-1]["target_id"] = "visit.village"
        data["events"][0]["commands"] = [
            {"command": "set_flag", "flag_id": "test.entered"},
            {"command": "choose_facility", "facilities": [
                {"command": "recover_party", "condition": {"type": "flag_not_set", "flag_id": "test.closed"}},
                {"command": "open_magic_circle"},
            ]},
            {"command": "set_flag", "flag_id": "test.left"},
        ]
        data["events"].append({"id": "visit.village", "name": "村", "commands": [
            {"command": "set_flag", "flag_id": "test.arrived"},
        ]})
        game.playthrough_catalog = parse_playthrough(data)
        game._apply_start_game()
        game.save_data.visited_site_ids.add("village")
        game._select_playthrough_entry(game.playthrough_scene.entries[0][0])
        return game

    def test_custom_facility_returns_to_town_and_reevaluates_conditions(self):
        from tests.test_playthrough_travel import sample_field

        game = self.playthrough()
        game.fonts = FontResources()
        data = sample_field()
        visited = {"type": "flag_set", "flag_id": "test.visited"}
        data["events"][0]["commands"] = [
            {"command": "clear_flag", "flag_id": "test.visited"},
            {"command": "choose_facility", "facilities": [
                {"command": "custom_facility", "name": "教会", "event_id": "visit.church"},
                {"command": "custom_facility", "name": "ぶきや", "event_id": "visit.other", "condition": visited},
            ]},
            {"command": "set_flag", "flag_id": "test.left"},
        ]
        data["events"].extend([
            {"id": "visit.church", "name": "シスターとの会話", "commands": [
                {"command": "switch_event", "event_id": "visit.greeting"},
                {"command": "set_flag", "flag_id": "test.skipped"},
            ]},
            {"id": "visit.greeting", "name": "挨拶", "commands": [
                {"command": "message", "text_ja": ["こんにちは"]},
                {"command": "set_flag", "flag_id": "test.visited"},
            ]},
            {"id": "visit.other", "name": "別の会話", "commands": [
                {"command": "branch", "condition": visited, "then": [
                    {"command": "clear_flag", "flag_id": "test.visited"},
                    {"command": "end_event"},
                ], "else": []},
                {"command": "set_flag", "flag_id": "test.skipped"},
            ]},
        ])
        game.playthrough_catalog = parse_playthrough(data)
        game._apply_start_game()
        game._select_playthrough_entry(game.playthrough_scene.entries[0][0])
        header = game.playthrough_scene.town_window
        game.party[0].hp = 1
        confirm = InputState(confirm=InputButton(triggered=True))

        def labels():
            return [line.text for line in game.event_message.list_window.texts]

        self.assertEqual(labels(), ["教会", "外に出る"])
        game._update_event(confirm)
        self.assertEqual(game.event_runner.event_id, "visit.greeting")
        for _ in range(30):
            game._update_event(InputState())
        self.assertEqual(game.event_message.window.texts[0].text, "こんにちは")
        self.assert_town_window_visible(game, False)
        game._update_event(confirm)
        self.assertEqual(labels(), ["教会", "ぶきや", "外に出る"])
        self.assertEqual(game.event_runner.event_id, data["events"][0]["id"])
        self.assert_town_window_visible(game, True)
        game._update_event(InputState(navigation=Direction.RIGHT))
        game._update_event(confirm)
        self.assertEqual(labels(), ["教会", "外に出る"])
        self.assertEqual(game.event_message.cursor.selected_key, 0)
        self.assertIs(game.playthrough_scene.town_window, header)
        self.assertEqual(game.party[0].hp, 1)
        self.assertNotIn("test.skipped", game.save_data.event_flags)
        self.assertNotIn("test.left", game.save_data.event_flags)
        game._update_event(InputState(cancel=InputButton(triggered=True)))
        self.assertIn("test.left", game.save_data.event_flags)
        self.assertIsNone(game.event_runner)
        self.assertEqual(game.party[0].hp, game.party[0].max_hp)

    def test_town_party_menu_resumes_same_facility_without_replaying_event(self):
        game = self.town_with_facilities()
        runner = game.event_runner
        def update(state):
            game.input_reader.poll.return_value = state
            game.update()
            while game.fade.is_active:
                game._update_fade()

        menu = InputState(menu=InputButton(triggered=True))
        cancel = InputState(cancel=InputButton(triggered=True))
        update(InputState(navigation=Direction.RIGHT))
        self.assertEqual(game.event_message.cursor.selected_key, 1)
        update(menu)
        self.assertFalse(game.showing_field)
        self.assertIsNone(game.event_runner)
        self.assertNotIn("test.left", game.save_data.event_flags)
        game.save_data.event_flags.remove("test.entered")
        game.party = tuple(reversed(game.party))
        sorted_party = game.party
        update(cancel)
        self.assertTrue(game.showing_field)
        self.assertIs(game.event_runner, runner)
        self.assertEqual(game.event_message.cursor.selected_key, 1)
        self.assertEqual(game.party, sorted_party)
        self.assertNotIn("test.entered", game.save_data.event_flags)
        update(InputState(confirm=InputButton(triggered=True)))
        update(menu)
        self.assertTrue(game.showing_field)
        self.assertIsNotNone(game.event_message.teleport_menu)
        update(cancel)
        update(menu)
        game.save_data.event_flags.add("test.closed")
        update(cancel)
        self.assertEqual(game.event_message.cursor.selected_key, 0)
        self.assertEqual(game.event_message.choices[0].name, "魔法陣")
        update(InputState(navigation=Direction.RIGHT))
        update(menu)
        update(cancel)
        self.assertEqual(game.event_message.cursor.selected_key, game.event_message.EXIT)
        update(cancel)
        self.assertIn("test.left", game.save_data.event_flags)
        self.assertEqual(game.party, sorted_party)

    @patch("game.play_se")
    def test_teleport_from_town_menu_discards_paused_visit(self, _play):
        for source in ("spell", "item"):
            with self.subTest(source=source):
                game = self.town_with_facilities()
                game.input_reader.poll.return_value = InputState(menu=InputButton(triggered=True))
                game.update()
                while game.fade.is_active:
                    game._update_fade()
                self.assertFalse(game.showing_field)
                self.assertTrue(game._start_teleport("village", source=source))
                while game.fade.is_active:
                    game._update_fade()
                self.assertIsNone(game.paused_town)
                self.assertEqual(game.save_data.playthrough_location_id, "village")
                self.assertIn("test.arrived", game.save_data.event_flags)
                self.assertNotIn("test.left", game.save_data.event_flags)

    def assert_town_window_visible(self, game, visible):
        field = game.playthrough_scene
        with patch("scenes.playthrough.pyxel") as town, patch.object(field.town_window, "draw") as draw_window:
            game._draw_playthrough_scene()
            town.blt.assert_called_once_with(0, 0, field.town_image, 0, 0, 256, 240)
            if visible:
                draw_window.assert_called_once_with()
            else:
                draw_window.assert_not_called()

    def test_town_window_shows_location_only_during_facility_choice(self):
        from tests.test_playthrough_travel import sample_field

        game = self.playthrough()
        game.fonts = FontResources()
        data = sample_field()
        data["locations"][0]["name"] = "港町"
        data["events"][0]["commands"] = [
            {"command": "message", "text_ja": ["ようこそ"]},
            {"command": "choose_facility", "facilities": [{"command": "recover_party"}]},
            {"command": "set_flag", "flag_id": "test.left"},
        ]
        game.playthrough_catalog = parse_playthrough(data)
        game._apply_start_game()
        game._select_playthrough_entry(game.playthrough_scene.entries[0][0])
        header = game.playthrough_scene.town_window
        self.assertEqual((header.pixel_x, header.pixel_y, header.pixel_width, header.pixel_height), (0, 144, 256, 96))
        self.assertEqual([(line.text, line.y) for line in header.texts], [("【港町】", 2)])
        game.input_reader.poll.return_value = InputState(menu=InputButton(triggered=True))
        game.update()
        self.assertIsNone(game.pending_screen_change)
        confirm = InputState(confirm=InputButton(triggered=True))
        for _ in range(30):
            game._update_event(InputState())
        self.assertEqual(game.event_message.window.texts[0].text, "ようこそ")
        self.assert_town_window_visible(game, False)
        game._update_event(confirm)
        self.assert_town_window_visible(game, True)
        self.assertIs(game.playthrough_scene.town_window, header)
        self.assertEqual(game.event_message.list_window.pixel_y, 168)
        self.assertEqual([line.text for line in game.event_message.list_window.texts], ["救護施設", "外に出る"])
        game._update_event(InputState(navigation=Direction.RIGHT))
        game._update_event(confirm)
        self.assertIn("test.left", game.save_data.event_flags)
        self.assertIsNone(game.event_runner)
        with patch.object(game.playthrough_scene, "draw") as draw_map:
            game._draw_playthrough_scene()
            draw_map.assert_called_once_with()

    def test_playthrough_draws_town_for_visits_and_keeps_dungeon_for_nested_events(self):
        game = self.playthrough()
        field = game.playthrough_scene
        game.images.image.assert_any_call("background/playthrough_town")
        with patch.object(field, "draw") as draw_map, patch("scenes.playthrough.pyxel") as town:
            game._draw_playthrough_scene()
            draw_map.assert_called_once_with()
            self.assertTrue(game._start_simple_event("test.challenge"))
            self.assertIsNotNone(game.suspended_field_event)
            with patch.object(field.town_window, "draw") as draw_window:
                game._draw_playthrough_scene()
                draw_window.assert_not_called()
            town.blt.assert_called_once_with(0, 0, field.town_image, 0, 0, 256, 240)
            draw_map.assert_called_once_with()

        game = self.playthrough()
        game.pending_debug_dungeon = game.playthrough_dungeons["trial"]
        game._apply_debug_dungeon()
        dungeon = game.debug_dungeon_scene
        game.images.image.assert_any_call("background/playthrough_hyudora")
        with patch("scenes.debug_dungeon.pyxel") as cave, patch.object(dungeon.window, "draw") as draw_window:
            game._draw_playthrough_scene()
            draw_window.assert_called_once_with()
            dungeon.advance()
            self.assertTrue(dungeon.waiting_for_event)
            game._draw_playthrough_scene()
            cave.blt.assert_called_with(0, 0, dungeon.background, 0, 0, 256, 240)
            self.assertEqual(cave.blt.call_count, 2)
            draw_window.assert_called_once_with()

    def test_playthrough_dungeon_uses_selected_background_on_entry(self):
        game = self.playthrough()
        forest = "background/playthrough_forest"
        game.pending_debug_dungeon = DebugDungeon("trial", "森", "da3-dungeon1", (), background_id=forest)
        game.images.image.reset_mock()
        game._apply_debug_dungeon()
        game.images.image.assert_called_once_with(forest)
        self.assertIs(game.debug_dungeon_scene.background, game.images.image.return_value)

    def test_playthrough_dungeon_entry_allows_menu_and_exit_before_first_step(self):
        game = self.playthrough()
        game._start_simple_event("test.open")
        game.playthrough_scene.cursor.move_right()
        game.input_reader.poll.return_value = InputState(confirm=InputButton(True, True))
        game.update()
        self.assertIs(game.pending_screen_change, GameScreenChange.START_DEBUG_DUNGEON)
        game.input_reader.poll.return_value = InputState(confirm=InputButton(held=True))
        while game.fade.is_active:
            game.update()
        game.update()

        scene = game.debug_dungeon_scene
        checkpoint = DungeonCheckpoint("trial", "challenge", 0, False)
        self.assertEqual(scene.progress.checkpoint(), checkpoint)
        self.assertIsNone(game.event_runner)
        self.assertIsNone(game.encounter_transition)

        game.input_reader.poll.return_value = InputState(menu=InputButton(triggered=True))
        game.update()
        self.assertIs(game.pending_screen_change, GameScreenChange.SHOW_MENU)
        while game.fade.is_active:
            game._update_fade()
        self.assertFalse(game.showing_field)

        game.input_reader.poll.return_value = InputState(cancel=InputButton(triggered=True))
        game.update()
        self.assertIs(game.pending_screen_change, GameScreenChange.SHOW_FIELD)
        while game.fade.is_active:
            game._update_fade()
        self.assertTrue(game.showing_field)
        self.assertIs(game.debug_dungeon_scene, scene)
        self.assertEqual(scene.progress.checkpoint(), checkpoint)

        scene.cursor.select_key("exit")
        game.input_reader.poll.return_value = InputState(confirm=InputButton(True, True))
        game.update()
        self.assertIs(game.pending_screen_change, GameScreenChange.EXIT_DEBUG_DUNGEON)
        while game.fade.is_active:
            game._update_fade()
        self.assertTrue(game.showing_field)
        self.assertIsNone(game.debug_dungeon_scene)
        self.assertIsNone(game.event_runner)
        self.assertIsNone(game.encounter_transition)

    def test_skipped_dungeon_events_reach_the_end_on_the_confirm_frame(self):
        game = self.playthrough()
        game.playthrough_catalog = parse_playthrough({
            "format_version": 1, "menu": [], "events": [{
                "id": "test.visit", "name": "再訪", "commands": [
                    {"command": "branch", "condition": {"type": "flag_set", "flag_id": "test.visited"},
                     "then": [{"command": "end_event"}], "else": []},
                    {"command": "message", "text_ja": ["初回の会話"]},
                ],
            }],
        })
        game.save_data.event_flags.add("test.visited")
        game.pending_debug_dungeon = DebugDungeon("trial", "森", "da3-dungeon1", (
            DungeonStep("first", "simple_event", event_id="test.visit"),
            DungeonStep("second", "simple_event", event_id="test.visit"),
        ))
        game._apply_debug_dungeon()
        scene = game.debug_dungeon_scene
        self.assertNotIn("次はイベントです", [line.text for line in scene.window.texts])
        game.input_reader.poll.return_value = InputState(confirm=InputButton(triggered=True))
        game.update()
        self.assertIsNone(game.event_runner)
        with patch("scenes.debug_dungeon.pyxel"), patch.object(scene.window, "draw") as draw_window:
            game._draw_playthrough_scene()
            draw_window.assert_called_once_with()
        self.assertFalse(scene.waiting_for_event)
        self.assertIsNone(scene.progress.current)
        game.input_reader.poll.return_value = InputState(confirm=InputButton(held=True))
        game.update()
        self.assertIsNone(scene.progress.current)

        game.save_data.event_flags.remove("test.visited")
        scene.resume(DungeonCheckpoint("trial", "second", 0, False))
        self.assertIn("次はイベントです", [line.text for line in scene.window.texts])
        game.input_reader.poll.return_value = InputState(confirm=InputButton(triggered=True))
        game.update()
        self.assertTrue(scene.waiting_for_event)
        self.assertIsNotNone(game.event_message)
        self.assertEqual(scene.progress.current.id, "second")
        game.input_reader.poll.return_value = InputState()
        for _ in range(30):
            game.update()
        game.input_reader.poll.return_value = InputState(confirm=InputButton(triggered=True))
        game.update()
        self.assertFalse(scene.waiting_for_event)
        self.assertIsNone(scene.progress.current)

    def test_dungeon_warning_looks_through_empty_branches_without_running_commands(self):
        game = self.playthrough()
        game.playthrough_catalog = parse_playthrough({
            "format_version": 1, "menu": [], "events": [
                {"id": "test.empty", "name": "条件不成立", "commands": [
                    {"command": "branch", "condition": {"type": "flag_set", "flag_id": "test.visited"},
                     "then": [{"command": "message", "text_ja": ["再訪"]}], "else": []},
                ]},
                {"id": "test.visit", "name": "初回", "commands": [
                    {"command": "branch", "condition": {"type": "flag_not_set", "flag_id": "test.visited"},
                     "then": [{"command": "branch", "condition": {"type": "member_in_party", "character_key": "Fiora"},
                               "then": [], "else": [{"command": "end_event"}]}],
                     "else": [{"command": "end_event"}]},
                    {"command": "set_flag", "flag_id": "test.visited"},
                    {"command": "message", "text_ja": ["初回"]},
                ]},
            ],
        })
        game.pending_debug_dungeon = DebugDungeon("trial", "森", "da3-dungeon1", (
            DungeonStep("empty", "simple_event", event_id="test.empty"),
            DungeonStep("guard", "event_battle", battle_id="guard", flag_id="test.won"),
            DungeonStep("active", "simple_event", event_id="test.visit"),
        ))
        game.save_data.event_flags.add("test.won")
        game._apply_debug_dungeon()
        scene = game.debug_dungeon_scene
        self.assertIn("次はイベントです", [line.text for line in scene.window.texts])
        self.assertNotIn("test.visited", game.save_data.event_flags)
        self.assertEqual(scene.progress.completed_steps, 0)
        self.assertIsNone(game.event_runner)
        game.input_reader.poll.return_value = InputState(confirm=InputButton(triggered=True))
        with patch.object(scene, "on_simple_event", wraps=scene.on_simple_event) as start:
            game.update()
            start.assert_called_once_with("test.visit")
        self.assertIn("test.visited", game.save_data.event_flags)
        self.assertIsNotNone(game.event_message)
        self.assertEqual(scene.progress.current.id, "active")

    def test_playthrough_dungeon_event_resumes_after_registered_battle(self):
        game = self.playthrough()
        game.pending_debug_dungeon = game.playthrough_dungeons["trial"]
        game._apply_debug_dungeon()
        scene = game.debug_dungeon_scene
        game.input_reader.poll.return_value = InputState()
        game.update()
        self.assertIsNone(game.event_runner)
        self.assertIsNone(game.encounter_transition)
        game.input_reader.poll.return_value = InputState(confirm=InputButton(triggered=True))
        game.update()
        self.assertTrue(scene.waiting_for_event)
        self.assertFalse(scene.waiting_for_battle)
        self.assertEqual(game.event_battle_id, "guard")
        game._start_battle_event(game.event_catalog.battle_start_event("guard"))
        self.assertIn("test.started", game.save_data.event_flags)
        game.battle_return_result = BattleResult.VICTORY
        game._apply_battle_return()
        self.assertEqual(scene.progress.current.id, "challenge")
        member = game.party[0]
        member.hp, member.mp, member.poisoned = 1, 0, True
        game._resume_event_after_battle(BattleResult.VICTORY)
        self.assertIn("test.won", game.save_data.event_flags)
        self.assertFalse(scene.waiting_for_event)
        self.assertEqual(scene.progress.current.id, "spring")
        self.assertEqual(game.save_data.battle_count, 1)
        game.encounter_transition = None
        game._update_game_menu = Mock(return_value=False)
        game.input_reader.poll.return_value = InputState()
        game.update()
        self.assertEqual(scene.progress.current.id, "spring")
        self.assertEqual((member.hp, member.mp, member.poisoned), (1, 0, True))

    @patch("game.play_se")
    def test_playthrough_dungeon_defeat_runs_registered_event_and_abandons_caller(self, _play_se):
        game = self.playthrough()
        game.pending_debug_dungeon = game.playthrough_dungeons["trial"]
        game._apply_debug_dungeon()
        game.debug_dungeon_scene.advance()
        for member in game.party:
            member.hp = 0
        game.battle_return_result = BattleResult.DEFEAT
        game._begin_defeat_presentation(InputState())
        self.assertIsNone(game.debug_dungeon_scene)
        self.assertIsNone(game.event_runner)
        self.assertIsNone(game.suspended_field_event)
        self.assertIsNotNone(game.playthrough_scene)
        self.assertEqual(game.save_data.event_flags, {"test.defeated"})
        self.assertTrue(all(member.hp == member.max_hp for member in game.party))

    def test_playthrough_slot_names_match_the_saved_screen_in_both_menus(self):
        from tests.test_playthrough_travel import sample_field
        from ui.start_menu import StartMenuOverlay

        with tempfile.TemporaryDirectory() as directory:
            game = self.playthrough()
            game.fonts = FontResources()
            data = sample_field()
            data["locations"][0]["name"] = "妖精の里"
            game.playthrough_catalog = parse_playthrough(data)
            game._apply_start_game()
            game.save_repository = SaveRepository(Path(directory))
            game._save_to_slot(1)
            game._prepare_playthrough_town(game.playthrough_catalog.entries[0])
            game._save_to_slot(2)
            game._leave_playthrough_town()
            game.save_data.playthrough_location_id = "forest_halwell"
            game.pending_debug_dungeon = game.playthrough_dungeons["trial"]
            game._apply_debug_dungeon()
            game._save_to_slot(3)

            game._start_save()
            with patch("game.StartMenuOverlay", StartMenuOverlay):
                game._show_start_menu()
            for menu in (game.save_screen, game.start_screen):
                self.assertEqual(
                    [window.texts[-1].text for window in menu.slot_windows],
                    ["ワールドマップ", "妖精の里", "森の入口"],
                )
            self.assertTrue(game._load_from_slot(2))

    def test_playthrough_save_restores_hub_and_dungeon_without_map_or_replay(self):
        with tempfile.TemporaryDirectory() as directory:
            game = self.playthrough()
            game.save_repository = SaveRepository(Path(directory))
            game.save_data.monster_level = 7
            self.assertEqual(game._save_to_slot(1).playthrough_location, "menu")
            game.pending_debug_dungeon = game.playthrough_dungeons["trial"]
            game._apply_debug_dungeon()
            game.debug_dungeon_scene.progress.complete()
            game.party[0].hp = 1
            self.assertEqual(game._save_to_slot(2).playthrough_location, "dungeon")

            game.debug_dungeon_scene = None
            self.assertTrue(game._load_from_slot(2))
            while game.fade.is_active:
                game._update_fade()
            self.assertEqual(game.save_data.monster_level, 7)
            self.assertEqual(game.party[0].hp, 1)
            game.input_reader.poll.return_value = InputState()
            game.update()
            self.assertEqual(game.debug_dungeon_scene.progress.current.id, "spring")
            self.assertIsNone(game.event_runner)
            self.assertTrue(game._load_from_slot(1))
            while game.fade.is_active:
                game._update_fade()
            self.assertIsNone(game.debug_dungeon_scene)
            normal = self.game(LaunchMode.NORMAL)
            normal.save_repository = game.save_repository
            self.assertFalse(normal._load_from_slot(1))

    def test_playthrough_saves_and_restores_front_row_after_event_departure(self):
        cases = (
            ("back", "back", "Fiora"),
            ("dead", "back", "Cerion"),
            ("paralyzed", "back", "Cerion"),
            ("dead", "paralyzed", "Fiora"),
            ("back", "front", "Cerion"),
        )
        with tempfile.TemporaryDirectory() as directory:
            for fiora_state, cerion_state, front_key in cases:
                with self.subTest(fiora=fiora_state, cerion=cerion_state):
                    game = self.playthrough()
                    game.save_repository = SaveRepository(Path(directory))
                    states = {"Fiora": fiora_state, "Cerion": cerion_state}
                    game.party = create_fixture_party(
                        game.items, game.skills, character_keys=("Fiora", "Cerion", "Dain"),
                        back_row_character_keys=[key for key, state in states.items() if state != "front"],
                    )
                    game.character_states = {member.definition.key: member for member in game.party}
                    for key, state in states.items():
                        member = game.character_states[key]
                        if state == "dead":
                            member.hp = 0
                        member.paralyzed = state == "paralyzed"
                    game.playthrough_catalog = parse_playthrough({
                        "format_version": 1, "menu": [],
                        "events": [{"id": "test.leave", "name": "離脱", "commands": [
                            {"command": "leave_party", "character_key": "Dain"},
                        ]}],
                    })

                    with patch.object(game, "texts", TextCatalog.from_records([
                        {"text_key": "event.leave_party.left", "text_ja": "$MEMBER$と別れた"},
                    ])):
                        self.assertTrue(game._start_simple_event("test.leave"))
                    for _ in range(60):
                        game._update_event(InputState())
                    self.assertEqual(game.event_message.window.texts[0].text, "ダインと別れた")
                    game._update_event(InputState(confirm=InputButton(triggered=True)))
                    self.assertIsNone(game.event_runner)
                    self.assertIsNotNone(game._save_to_slot(1))
                    self.assertTrue(game._load_from_slot(1))
                    while game.fade.is_active:
                        game._update_fade()

                    self.assertEqual(tuple(member.definition.key for member in game.party), ("Fiora", "Cerion"))
                    self.assertEqual([member.definition.key for member in game.party if member.is_front_row], [front_key])
                    self.assertIsNotNone(game.character_states["Dain"].departure_level)

    def test_dead_end_or_closed_passage_only_allows_back_without_replaying_the_last_event(self):
        from tests.test_playthrough_travel import sample_field

        for paired in (False, True):
            with self.subTest(paired=paired):
                game = self.playthrough()
                data = sample_field()
                data["events"][0]["commands"] = [{"command": "set_flag", "flag_id": "test.visited"}]
                if paired:
                    data["locations"][2]["arrival_only"] = True
                else:
                    data["passages"] = []
                    del data["menu"][2]
                game.playthrough_catalog = parse_playthrough(data)
                game.save_data.playthrough_location_id = "forest_halwell"
                game.pending_debug_dungeon = DebugDungeon("trial", "森", "da3-dungeon1", (
                    DungeonStep("last", "simple_event", event_id="visit.town"),
                ))
                game._apply_debug_dungeon()
                scene = game.debug_dungeon_scene
                game.input_reader.poll.return_value = InputState(confirm=InputButton(triggered=True))
                with patch.object(scene, "on_simple_event", wraps=scene.on_simple_event) as start:
                    game.update()
                    self.assertIsNone(scene.progress.current)
                    self.assertEqual([target.key for target in scene.cursor.targets], ["back"])
                    game.update()
                    start.assert_called_once_with("visit.town")
                self.assertTrue(scene.progress.at_entrance)
                self.assertIsNone(game.pending_screen_change)
                self.assertEqual(scene.window.texts[1].text, "進行度　０％")
                game.update()
                self.assertIs(game.pending_screen_change, GameScreenChange.EXIT_DEBUG_DUNGEON)

    @patch("scenes.debug_dungeon.play_se")
    def test_back_skips_last_warp_then_field_warp_returns_to_entrance(self, play_se):
        from tests.test_playthrough_travel import sample_field

        game = self.playthrough()
        game.playthrough_catalog = parse_playthrough(sample_field())
        game.save_data.playthrough_location_id = "forest_halwell"
        game.save_data.event_flags.add("test.opened")
        game.pending_debug_dungeon = DebugDungeon("trial", "森", "da3-dungeon1", (
            DungeonStep("device", "warp", flag_id="test.opened", target_step_id="@field"),
            DungeonStep("last", "warp", flag_id="test.opened", target_step_id="@field"),
        ))
        game._apply_debug_dungeon()
        scene = game.debug_dungeon_scene
        scene.resume(DungeonCheckpoint("trial", None, 0, False))
        game.party[0].hp = 1
        scene.cursor.select_key("back")
        confirm = InputState(confirm=InputButton(triggered=True))
        scene.update(confirm)
        play_se.assert_not_called()
        self.assertIsNotNone(scene.warp_confirmation)
        self.assertEqual(scene.progress.current.id, "device")
        scene.update(confirm)
        play_se.assert_called_once()
        self.assertIs(game.pending_screen_change, GameScreenChange.EXIT_DEBUG_DUNGEON)
        while game.fade.is_active:
            game._update_fade()
        self.assertIsNone(game.debug_dungeon_scene)
        self.assertEqual(game.save_data.playthrough_location_id, "forest_halwell")
        self.assertEqual(game.party[0].hp, game.party[0].max_hp)

    def test_playthrough_exit_applies_world_map_recovery_without_reviving(self):
        game = self.playthrough()
        game.pending_debug_dungeon = game.playthrough_dungeons["trial"]
        game._apply_debug_dungeon()
        scene = game.debug_dungeon_scene
        scene.resume(scene.progress.checkpoint())
        alive, dead = game.party
        alive.hp, alive.mp, alive.poisoned = 1, 0, True
        dead.hp, dead.mp = 0, 0
        scene.cursor.select_key("exit")
        scene.update(InputState(confirm=InputButton(True, True)))
        self.assertIs(game.pending_screen_change, GameScreenChange.EXIT_DEBUG_DUNGEON)
        game._apply_pending_screen_change()
        self.assertEqual((alive.hp, alive.mp, alive.poisoned), (alive.max_hp, alive.max_mp, False))
        self.assertEqual((dead.hp, dead.mp), (0, dead.max_mp))
        self.assertIsNone(game.debug_dungeon_scene)

    def test_legacy_normal_dungeon_save_loads_at_the_recorded_field(self):
        game = self.game(LaunchMode.NORMAL)
        game.save_repository = Mock()
        game.save_data.gold = 100
        game.party[0].hp = 1
        position = FieldPosition(39, 43)
        game.save_repository.load.return_value = create_save_document(
            save_data=game.save_data, active_party=game.party,
            character_states=game.character_states, inventory=game.inventory_system,
            map_id=NEW_GAME_MAP_ID, position=position, facing=Direction.UP,
            debug_dungeon=DungeonCheckpoint("old_trial", "old_step", 0, False),
        )
        self.assertTrue(game._load_from_slot(1))
        self.assertIsNone(game.pending_debug_dungeon)
        self.assertEqual(game.pending_loaded_state.position, position)
        while game.fade.is_active:
            game._update_fade()
        self.assertIsNone(game.debug_dungeon_scene)
        self.assertEqual((game.save_data.gold, game.party[0].hp), (100, 1))


if __name__ == "__main__":
    unittest.main()
