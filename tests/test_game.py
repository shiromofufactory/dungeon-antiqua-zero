from __future__ import annotations

from contextlib import nullcontext
from dataclasses import replace
import json
import unittest
from types import SimpleNamespace
from unittest.mock import ANY, Mock, call, patch

from tests.game_data_fixtures import (
    FIXTURE_DIR,
    load_fixture_records,
    load_mock_items,
    load_mock_party,
    load_mock_skills,
    load_mock_spells,
    use_fixture_game_data,
)
from resources.audio import SE_VOLUME_GAINS
from battle_command_memory import BattleCommandMemory
from event_flags import ITEM_INDEX_SHOW_ALL, MYSTIC_ULTIMATE_UNSEALED, PARTY_MAGIC_BOOSTED
from ui.debug_menu import DebugShopTarget, DebugTeleportTarget
from game import (
    SE_CHANNEL,
    FIELD_FADE_PULSE_MIN_BASE_RATE,
    FIELD_FADE_PULSE_PALETTE,
    FIELD_FADE_PULSE_TARGET_COLOR,
    FIRST_BATTLE_HINT_ID,
    FIRST_DEFEAT_RESTART_HINT_ID,
    FIRST_DUNGEON_EXIT_HINT_ID,
    FIRST_RESULT_HINT_ID,
    FIRST_WORLD_MAP_HINT_ID,
    FACES_IMAGE_ID,
    INITIAL_GOLD,
    INITIAL_PARTY_KEYS,
    GAME_SETTINGS_ENV,
    FORMATION_ARROW_COLKEY,
    FORMATION_ARROW_FRAME_DURATION,
    FORMATION_ARROW_HEIGHT,
    FORMATION_ARROW_LEFT_X,
    FORMATION_ARROW_RIGHT_X,
    FORMATION_ARROW_WIDTH,
    FORMATION_ARROW_Y,
    MENU_COMMANDS,
    NEW_GAME_MAP_ID,
    NEW_GAME_START_POSITION,
    NEW_GAME_START_FACING,
    PARTY_FACE_SIZE,
    PARTY_FACE_X,
    PARTY_FACE_Y,
    PARTY_CURSOR_X,
    PARTY_CURSOR_Y,
    PARTY_MEMBER_ROW_HEIGHT,
    PARTY_MEMBER_ROW_HEIGHT_WITHOUT_RESERVE,
    PARTY_NAME_TEXT_X,
    PARTY_POINT_TEXT_X,
    PARTY_RECOVERY_TEXT_X,
    PARTY_STATUS_TEXT_X,
    PARTY_WINDOW_GRID,
    RESERVE_MEMBER_Y_OFFSET_GRID,
    SITE_MAP_FADE_FRAME_COUNT,
    SITE_NAME_FONT_ROLE,
    SITE_NAME_LABEL_GAP,
    SETTINGS_GUIDE_ROW_HEIGHT,
    SETTINGS_GUIDE_Y,
    SETTINGS_LABEL_X,
    SETTINGS_ROWS,
    SETTINGS_VALUE_X,
    SETTINGS_WINDOW_GRID,
    SORT_SOURCE_CURSOR_X_OFFSET,
    WELCOME_BGM_ID,
    WORLD_MAP_ID,
    MenuAlertEffect,
    GameScreenChange,
    Game,
    TextCatalog,
    TRANSPARENT_INDEX,
    localized_menu_texts,
)
from field import FieldActors, FieldPosition
from input import Direction, InputButton, InputState
from item import ItemSpecial
from localization import Localizer
from member import BATTLE_PARTY_MEMBER_COUNT, FormationRow, Race
from resources import (
    CompiledMap,
    FontResources,
    FontRole,
    MapCell,
    MapResourceError,
    MapArrivalPoint,
    MapDestination,
    MapRandomEncounter,
    WorldSite,
)
from rendering import (
    DEFAULT_FADE_FRAME_COUNT,
    DIMMED_PALETTE,
    MONOCHROME_PALETTE,
    FadeThroughBlack,
    FadeEvent,
    FadePhase,
    ScreenBrightness,
)
from scenes import BattlePhase, BattleResult
from state import DisplayMode, Language, LaunchMode, SaveData, Settings
from systems import AUTO_SAVE_SLOT, EncounterFormation, EncounterSystem, EventContext, InventorySystem, SaveSystemError
from ui import (
    DEFAULT_TEXT_COLOR,
    DISABLED_COLOR,
    NEGATIVE_COLOR,
    POSITIVE_COLOR,
    RESERVE_MEMBER_TEXT_COLOR,
    WINDOW_ANIMATION_FRAME_COUNT,
    Window,
    WindowText,
)
from ui.equipment_menu import AUTO_KEY, EQUIP_SE_ID, EquipmentSelectionPhase
from world_sites import WorldSiteCatalog


class GamePlayTimeTest(unittest.TestCase):
    def game(self) -> Game:
        game = Game.__new__(Game)
        game.field = Mock()
        game.save_data = SaveData()
        game.input_reader = Mock(poll=Mock(return_value=InputState()))
        game.alert = Mock()
        game.showing_field = True
        game._update_field_menu_guide = Mock()
        game._update_field_fade_pulse = Mock()
        game._update_field = Mock()
        game._update_battle_scene = Mock(return_value=False)
        game._update_fade = Mock(return_value=False)
        game._update_window_animations = Mock(return_value=True)
        game.info_window = Mock()
        game._refresh_info_window_texts = Mock()
        return game

    def test_counts_each_active_update_once_across_gameplay_screens(self) -> None:
        for screen in ("field", "battle", "event", "menu", "item", "shop", "fade", "encounter", "result", "hint"):
            with self.subTest(screen=screen):
                game = self.game()
                if screen == "battle":
                    game._update_battle_scene.return_value = True
                elif screen == "event":
                    game.event_runner = Mock(context=EventContext.FIELD)
                    game._update_event = Mock()
                elif screen in ("menu", "item", "shop"):
                    game.showing_field = False
                    if screen != "menu":
                        setattr(game, f"{screen}_screen", Mock(update=Mock(return_value=False)))
                elif screen == "fade":
                    game._update_fade.return_value = True
                elif screen == "encounter":
                    game.encounter_transition = object()
                    game._update_encounter_transition = Mock()
                elif screen == "result":
                    game.battle_return_fade = object()
                    game._update_battle_return = Mock()
                elif screen == "hint":
                    game.hint_overlay = Mock(update=Mock(return_value=False))
                for _ in range(60):
                    game.update()
                self.assertEqual(game.save_data.play_time_frames, 60)

    def test_start_screen_and_return_to_start_do_not_count(self) -> None:
        for screen in ("title", "start", "control_guide", "return_to_start"):
            with self.subTest(screen=screen):
                game = self.game()
                game.save_data.play_time_frames = 890
                if screen == "title":
                    game.title_scene = Mock(update=Mock(return_value=False))
                elif screen == "start":
                    game.start_screen = Mock()
                elif screen == "control_guide":
                    game.control_guide = Mock(update=Mock(return_value=None))
                else:
                    game._returning_to_start = True
                    game._update_return_to_start = Mock()
                for _ in range(60):
                    game.update()
                self.assertEqual(game.save_data.play_time_frames, 890)

    def test_menu_refreshes_when_the_displayed_minute_changes(self) -> None:
        game = self.game()
        game.showing_field = False
        game.save_data.play_time_frames = 60 * 60 - 1
        game.update()
        self.assertEqual(game.save_data.play_time_frames, 60 * 60)
        game._refresh_info_window_texts.assert_called_once_with()
        game.update()
        game._refresh_info_window_texts.assert_called_once_with()

    def test_resumed_play_keeps_subsecond_saved_frames(self) -> None:
        game = self.game()
        game.save_data = SaveData(play_time_frames=890)
        for _ in range(60):
            game.update()
        self.assertEqual(game.save_data.play_time_frames, 950)


class GameTest(unittest.TestCase):
    def test_disabled_floor_preserves_encounter_count_and_enabled_floor_resumes(self) -> None:
        game = Game.__new__(Game)
        random_source = Mock()
        random_source.randint.return_value = 1
        game.encounter_system = EncounterSystem(random_source=random_source)
        game._begin_random_encounter = Mock()
        game.party = ()
        options = {
            "monster_level": "dynamic", "danger": "low", "polarity": "neutral",
            "allow_demons": False, "allow_humans": False,
            "allow_giants": False, "allow_large_animals": False,
        }
        game.current_map = Mock(
            profile="dungeon", random_encounter=MapRandomEncounter(**options, enabled=False),
        )
        for count, fade_active in ((119, False), (240, True)):
            with self.subTest(count=count, fade_active=fade_active):
                game.save_data = SaveData(encounter_count=count)
                game.field_fade_active = fade_active
                self.assertFalse(game._advance_random_encounter())
                self.assertEqual(game.save_data.encounter_count, count)
                random_source.randint.assert_not_called()
                game._begin_random_encounter.assert_not_called()

        game.current_map.random_encounter = MapRandomEncounter(**options)
        game.save_data.encounter_count = 119
        game.field_fade_active = False
        self.assertTrue(game._advance_random_encounter())
        self.assertEqual(game.save_data.encounter_count, 0)
        game._begin_random_encounter.assert_called_once_with()

    def test_field_fade_activates_once_on_a_dungeon_floor(self) -> None:
        game = Game.__new__(Game)
        game.current_map = Mock(profile="dungeon")
        game.palette_shifter = Mock()
        game.field_fade_active = False
        game.save_data = SaveData(encounter_count=119)

        self.assertTrue(game._activate_field_fade())
        self.assertTrue(game.field_fade_active)
        self.assertEqual(game.field_fade_pulse_frame, 0)
        self.assertEqual(game.save_data.encounter_count, 119)
        self.assertFalse(game._activate_field_fade())

        game._update_field_fade_pulse()

        self.assertEqual(game.field_fade_pulse_frame, 1)
        game.palette_shifter.define_mix.assert_called_with(
            FIELD_FADE_PULSE_PALETTE,
            base_rate=1.0
            - (1.0 - FIELD_FADE_PULSE_MIN_BASE_RATE) / 45,
            target_color=FIELD_FADE_PULSE_TARGET_COLOR,
        )

    def test_field_fade_cannot_activate_outside_a_dungeon(self) -> None:
        game = Game.__new__(Game)
        game.current_map = Mock(profile="town")
        game.palette_shifter = Mock()
        game.field_fade_active = False

        self.assertFalse(game._activate_field_fade())
        self.assertFalse(game.field_fade_active)
        game.palette_shifter.define_mix.assert_not_called()

    def test_birds_draw_above_field_and_below_field_overlays(self) -> None:
        game = Game.__new__(Game)
        game.field = Mock()
        game.field_renderer = Mock()
        game.field_renderer.camera_position.return_value = (32, 48)
        game.field_birds = Mock()
        game._draw_site_name = Mock()
        game.event_message = Mock()
        drawing = Mock()
        drawing.attach_mock(game.field_renderer.draw, "field")
        drawing.attach_mock(game.field_birds.draw, "birds")
        drawing.attach_mock(game._draw_site_name, "site")
        drawing.attach_mock(game.event_message.draw, "message")

        game._draw_field_screen()

        self.assertEqual([entry[0] for entry in drawing.mock_calls],
                         ["field", "birds", "site", "message"])
        self.assertEqual(game.field_birds.draw.call_args.kwargs["camera"], (32, 48))

    @patch("game.FieldActors")
    def test_birds_are_reset_on_map_change_and_only_created_for_worldmap(
        self, actors_class: Mock,
    ) -> None:
        game = Game.__new__(Game)
        game.save_data = SaveData()
        game.images = Mock()
        game.images.entry.return_value = Mock(width=384, height=384)
        game.party = (Mock(definition=Mock(battle_sprite=0)),)
        actors_class.return_value.actors = ()
        game.current_map = Mock(spec=CompiledMap, map_id="worldmap", profile="world")

        game._reset_field_actors()
        first_flock = game.field_birds
        self.assertIsNotNone(first_flock)
        game._reset_field_actors()
        self.assertIsNot(game.field_birds, first_flock)

        for map_id, profile in (("town", "town"), ("cave", "dungeon"),
                                ("other_world", "world")):
            game.current_map = Mock(spec=CompiledMap, map_id=map_id, profile=profile)
            game._reset_field_actors()
            self.assertIsNone(game.field_birds)

    def test_bird_flight_continues_during_messages_and_pauses_during_fades(self) -> None:
        game = Game.__new__(Game)
        game.alert = Mock()
        game.input_reader = Mock()
        game.input_reader.poll.return_value = InputState()
        game._update_fade = Mock(return_value=False)
        game.showing_field = True
        game.field = Mock(world_x=120, world_y=112)
        game.field_renderer = Mock()
        game.field_renderer.camera_position.return_value = (0, 0)
        game.field_birds = Mock()
        game.treasure_message = Mock()
        game.treasure_message.update.return_value = False

        game.update()
        game.field_birds.update.assert_called_once_with(camera=(0, 0), player=(120, 112))
        game.field_birds.update.reset_mock()
        game._update_fade.return_value = True
        game.update()
        game.field_birds.update.assert_not_called()

    def test_field_player_floating_is_derived_from_fairy_race(self) -> None:
        game = Game.__new__(Game)
        game.field_actors = object.__new__(FieldActors)
        game.field_renderer = Mock()
        game.field = object()
        game.field_prop_image = object()
        game.field_actor_character_image = object()
        game.field_actor_pc_character_image = object()
        game.fairy_pc_sprite_indices = frozenset((0, 1, 2))
        game.field_player_character_image = object()
        game.field_treasure_image = object()
        game._draw_site_name = Mock()
        member = Mock()
        member.definition.battle_sprite = 3
        game._field_player_member = Mock(return_value=member)

        for race, key, expected, phase in (
            (Race.FAIRY, "Fiora", True, 77),
            (Race.HUMAN, "Bandana", False, 29),
        ):
            with self.subTest(race=race):
                member.definition.race = race
                member.definition.key = key
                game.field_renderer.draw.reset_mock()

                game._draw_field_screen()

                self.assertIs(
                    game.field_renderer.draw.call_args.kwargs["player_floating"],
                    expected,
                )
                self.assertEqual(
                    game.field_renderer.draw.call_args.kwargs[
                        "player_floating_phase"
                    ],
                    phase,
                )
                self.assertEqual(
                    game.field_renderer.draw.call_args.kwargs[
                        "actor_pc_fairy_sprite_indices"
                    ],
                    frozenset((0, 1, 2)),
                )

    def test_field_fade_draws_only_the_player_with_the_pulsing_palette(self) -> None:
        game = Game.__new__(Game)
        game.field = Mock()
        game.field_renderer = Mock()
        game.field_actors = None
        game.field_fade_active = True
        game.palette_shifter = Mock()
        game._draw_site_name = Mock()

        game._draw_field_screen()

        game.field_renderer.draw.assert_called_once_with(
            game.field,
            player_palette_shifter=game.palette_shifter,
            player_palette_name=FIELD_FADE_PULSE_PALETTE,
        )

    @patch("game.StartMenuOverlay")
    @patch("game.BgmPlayer")
    @patch("game.create_game_input_reader")
    @patch("game.WindowFactory")
    @patch("game.FieldRenderer")
    @patch("game.FieldMovement")
    @patch("game.MapResources")
    @patch("game.ImageResources")
    @patch("game.FontResources")
    def test_creates_initial_party_and_da2_side_windows(
        self,
        fonts_class: Mock,
        images_class: Mock,
        map_resources_class: Mock,
        field_movement_class: Mock,
        field_renderer_class: Mock,
        window_factory_class: Mock,
        create_input_reader: Mock,
        bgm_player_class: Mock,
        start_menu_class: Mock,
    ) -> None:
        fonts = fonts_class.return_value
        font = fonts.font_for.return_value
        font.text_width.side_effect = lambda text: len(text) * 6
        fonts.line_height_for.return_value = 8
        fonts.baseline_offset_for.return_value = 0
        factory = window_factory_class.return_value
        party_window = Mock()
        command_window = Mock()
        info_window = Mock()
        close_guide_window = Mock()
        factory.create.side_effect = (
            party_window,
            command_window,
            info_window,
            close_guide_window,
        )
        cursor = command_window.set_cursor.return_value
        face_image = object()
        images_class.return_value.image.return_value = face_image
        world_map = Mock(sites=())
        new_game_map = Mock(sites=())
        map_resources_class.return_value.map.side_effect = (world_map, new_game_map)

        palette_shifter = Mock()
        with (
            use_fixture_game_data(),
            patch("game.RUNTIME_TEXTS_PATH", FIXTURE_DIR / "texts.json"),
        ):
            mock = Game(settings=Settings(), palette_shifter=palette_shifter)

        self.assertIs(mock.input_reader, create_input_reader.return_value)
        self.assertEqual(mock.save_data.departure_locked_character_keys, {"Cerion", "Iris", "Elika"})
        self.assertIs(mock.palette_shifter, palette_shifter)
        self.assertIsInstance(mock.alert, MenuAlertEffect)
        bgm_player_class.assert_called_once_with(volume=3)
        self.assertIs(mock.bgm, bgm_player_class.return_value)
        mock.bgm.play.assert_called_once_with(WELCOME_BGM_ID)
        self.assertEqual(
            images_class.return_value.image.call_args_list,
            [call(FACES_IMAGE_ID)] + [call(f"logo/logo_zero{frame}") for frame in range(1, 7)],
        )
        self.assertIs(mock.faces, face_image)
        self.assertEqual(NEW_GAME_MAP_ID, "fairy_village")
        self.assertEqual(
            map_resources_class.return_value.map.call_args_list,
            [call(WORLD_MAP_ID), call(NEW_GAME_MAP_ID)],
        )
        self.assertEqual(
            (NEW_GAME_START_POSITION.x, NEW_GAME_START_POSITION.y),
            (39, 43),
        )
        self.assertIs(NEW_GAME_START_FACING, Direction.LEFT)
        field_movement_class.assert_called_once_with(
            new_game_map,
            start=NEW_GAME_START_POSITION,
            facing=NEW_GAME_START_FACING,
            event_flags=mock.save_data.event_flags,
        )
        field_renderer_class.assert_called_once_with(
            new_game_map,
            screen_width=256,
            screen_height=240,
        )
        self.assertIs(mock.world_map, world_map)
        self.assertIs(mock.current_map, new_game_map)
        self.assertEqual(mock.world_sites.sites, ())
        self.assertEqual(
            mock.texts.text(
                "location.fairy_village",
                Localizer(Language.JAPANESE),
                default="fairy_village",
            ),
            "妖精の里",
        )
        self.assertIs(mock.field, field_movement_class.return_value)
        self.assertIs(mock.field_renderer, field_renderer_class.return_value)
        self.assertEqual(
            fonts.font_for.call_args_list,
            [
                call(Language.JAPANESE),
                call(Language.JAPANESE),
                call(Language.JAPANESE),
                call(Language.ENGLISH),
            ],
        )
        window_factory_class.assert_called_once_with(font)
        party_args = factory.create.call_args_list[0].args
        self.assertEqual(party_args[:4], PARTY_WINDOW_GRID)
        party_texts = {(text.x, text.y): text for text in party_args[4]}
        self.assertEqual(
            [member.definition.key for member in mock.party],
            list(INITIAL_PARTY_KEYS),
        )
        self.assertEqual(
            [member.definition.key for member in mock._main_menu_members()],
            list(INITIAL_PARTY_KEYS),
        )
        self.assertEqual(
            [member.formation_row for member in mock.party],
            [
                FormationRow.FRONT,
                FormationRow.FRONT,
            ],
        )
        self.assertEqual(mock.save_data.gold, INITIAL_GOLD)
        self.assertEqual(dict(mock.inventory_system.quantities), {})
        self.assertEqual(mock.inventory_system.items, ())
        self.assertEqual(
            {item.key for item in mock.inventory_system.recorded_items},
            {"DAGGER", "ROBE", "BRONZE SPEAR"},
        )
        self.assertEqual(mock.inventory_system.recorded_count, 3)
        self.assertEqual(party_texts[(PARTY_NAME_TEXT_X, 2)].text, "フィオラ")
        self.assertEqual(
            party_texts[(PARTY_POINT_TEXT_X, 5)].text,
            "ＨＰ　　４７／　４７",
        )
        self.assertEqual(
            party_texts[(PARTY_POINT_TEXT_X, 8)].text,
            "ＭＰ　　２０／　２０",
        )
        self.assertEqual(party_texts[(PARTY_NAME_TEXT_X, 13)].text, "セリオン")
        self.assertEqual(
            [target.key for target in mock._sort_cursor_targets()],
            list(range(2)),
        )
        self.assertEqual(
            mock._sort_cursor_targets()[-1].y,
            PARTY_CURSOR_Y
            + PARTY_MEMBER_ROW_HEIGHT_WITHOUT_RESERVE,
        )

        args = factory.create.call_args_list[1].args
        self.assertEqual(args[:4], (48, 0, 16, 31))
        self.assertEqual(
            [(text.text, text.x, text.y) for text in args[4]],
            [
                (label, 4, 2 + index * 3)
                for index, label in enumerate(
                    (
                        "かいふく",
                        "アイテム",
                        "じゅもん",
                        "そうび",
                        "ステータス",
                        "ならびかえ",
                        "じょうほう",
                        "せってい",
                        "セーブ",
                    )
                )
            ],
        )
        cursor_targets = command_window.set_cursor.call_args.args[0]
        self.assertEqual(
            [(target.key, target.x, target.y) for target in cursor_targets],
            [
                (key, 2, 2 + index * 3)
                for index, (key, _) in enumerate(MENU_COMMANDS)
            ],
        )
        self.assertIs(mock.command_window, command_window)
        self.assertIs(mock.command_cursor, cursor)
        self.assertIsNone(mock.party_cursor)
        self.assertIsNone(mock.sort_source_index)
        self.assertIsNone(mock.sort_source_cursor)
        self.assertIsNone(mock.settings_window)
        self.assertIsNone(mock.settings_cursor)
        self.assertIsNone(mock.confirmation_window)
        self.assertIsNone(mock.confirmation_cursor)
        self.assertIsNone(mock.pending_settings_action)
        self.assertFalse(mock.animate_main_windows_with_fade)
        self.assertFalse(mock.showing_field)
        self.assertIsNone(mock.start_screen)
        self.assertIsNotNone(mock.title_scene)
        start_menu_class.assert_not_called()
        self.assertIsNone(mock.item_screen)
        self.assertIsNone(mock.equipment_screen)
        self.assertIsNone(mock.status_screen)
        self.assertIsNone(mock.spell_screen)
        self.assertEqual(
            set(mock.spells),
            {record["name_en"] for record in load_fixture_records("spells.json")},
        )
        self.assertEqual(mock.selected_member_index, 0)
        self.assertIs(mock.party_window, party_window)
        self.assertIs(mock.info_window, info_window)
        self.assertIs(mock.close_guide_window, close_guide_window)
        self.assertEqual(
            mock.windows,
            [party_window, command_window, info_window, close_guide_window],
        )
        self.assertTrue(
            all(
                create_call.kwargs["opened"] is False
                for create_call in factory.create.call_args_list
            )
        )
        for window in mock.windows:
            window.open.assert_called_once_with()
        info_args = factory.create.call_args_list[2].args
        self.assertEqual(info_args[:4], (48, 31, 16, 26))
        self.assertEqual(
            [(text.text, text.x, text.y) for text in info_args[4]],
            [
                ("Ｇｏｌｄ", 2, 1),
                ("　　　　　０", 2, 4),
                ("けいけんち", 2, 7),
                ("　　　　　０", 2, 10),
                ("なんいど", 2, 13),
                ("ノーマル", 4, 16),
                ("プレイじかん", 2, 19),
                ("　００：００", 2, 22),
            ],
        )

        guide_call = factory.create.call_args_list[3]
        self.assertEqual(guide_call.args[:4], (48, 57, 16, 4))
        self.assertEqual(
            [(text.text, text.x, text.y) for text in guide_call.args[4]],
            [("%KEY_X%：とじる", 2, 0)],
        )
        self.assertTrue(guide_call.kwargs["transparent"])

        rebuilt_windows = tuple(Mock() for _ in range(4))
        factory.create.reset_mock()
        factory.create.side_effect = rebuilt_windows

        mock._build_main_windows(animate=False)

        self.assertTrue(
            all(
                create_call.kwargs["opened"] is True
                for create_call in factory.create.call_args_list
            )
        )
        for window in rebuilt_windows:
            window.open.assert_not_called()

    def test_all_menu_terms_are_available_in_each_language(self) -> None:
        catalog = TextCatalog.from_json(FIXTURE_DIR / "texts.json")

        japanese = localized_menu_texts(catalog, Language.JAPANESE)
        english = localized_menu_texts(catalog, Language.ENGLISH)
        chinese = localized_menu_texts(
            catalog,
            Language.SIMPLIFIED_CHINESE,
        )

        self.assertEqual(japanese["menu.command.item"], "アイテム")
        self.assertEqual(japanese["menu.info.experience"], "けいけんち")
        self.assertEqual(japanese["menu.member.hp"], "ＨＰ")
        self.assertEqual(japanese["menu.member.mp"], "ＭＰ")
        self.assertEqual(japanese["term.formation.reserve"], "（ひかえ）")
        self.assertEqual(
            japanese["menu.close_guide"],
            "%CANCEL%：とじる",
        )
        self.assertEqual(english["menu.command.item"], "Ｉｔｅｍ")
        self.assertEqual(
            english["menu.info.experience"],
            "ＥＸＰ",
        )
        self.assertEqual(
            english["menu.close_guide"],
            "%CANCEL%：Ｃｌｏｓｅ",
        )
        self.assertEqual(
            english["term.formation.reserve"],
            "（Ｒｅｓｅｒｖｅ）",
        )
        self.assertEqual(chinese["menu.command.item"], "道具")
        self.assertEqual(chinese["menu.info.experience"], "经验值")
        self.assertEqual(chinese["term.formation.reserve"], "（替补）")
        self.assertEqual(
            chinese["menu.close_guide"],
            "%CANCEL%：关闭",
        )
        self.assertEqual(japanese["settings.bgm.label"], "ＢＧＭおんりょう")
        self.assertEqual(japanese["settings.se.label"], "ＳＥおんりょう")
        self.assertEqual(
            catalog.lines(
                "settings.guide.language", Localizer(Language.JAPANESE)
            )[1].narrow_spans,
            (),
        )
        self.assertEqual(english["settings.display.smooth"], "Ｓｍｏｏｔｈｅｄ")
        self.assertEqual(japanese["settings.screen_flash.normal"], "つうじょう")
        self.assertEqual(chinese["settings.screen_flash.reduced"], "减轻")
        self.assertEqual(chinese["settings.return_title"], "返回标题界面")
        self.assertEqual(set(japanese), set(english))
        self.assertEqual(set(japanese), set(chinese))

    def test_restart_settings_are_restored_from_environment(self) -> None:
        settings = Settings(
            language=Language.SIMPLIFIED_CHINESE,
            bgm_volume=2,
            se_volume=1,
            screen_scale=4,
            display_mode=DisplayMode.SMOOTH,
        )
        with patch.dict(
            "game.os.environ",
            {GAME_SETTINGS_ENV: json.dumps(settings.to_dict())},
            clear=True,
        ):
            restored = Game.settings_from_environment()

        self.assertEqual(restored, settings)

    def test_startup_settings_are_restored_from_repository(self) -> None:
        repository = Mock()
        repository.load.return_value = Settings(language=Language.ENGLISH)
        with patch.dict("game.os.environ", {}, clear=True):
            restored = Game.settings_from_environment(repository)

        self.assertIs(restored.language, Language.ENGLISH)
        repository.load.assert_called_once_with()

    @patch("game.WindowFactory")
    def test_builds_da2_settings_rows_and_language_guide(
        self,
        window_factory_class: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.settings = Settings()
        mock.texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
        mock.localized = localized_menu_texts(
            mock.texts,
            Language.JAPANESE,
        )
        japanese_font = object()
        english_font = object()
        mock.fonts = Mock()
        mock.fonts.font_for.side_effect = {
            Language.JAPANESE: japanese_font,
            Language.ENGLISH: english_font,
        }.__getitem__
        mock.fonts.baseline_offset_for.side_effect = {
            Language.JAPANESE: 0,
            Language.ENGLISH: 3,
        }.__getitem__
        mock.localized_texts = Mock()
        mock.localized_texts.create.side_effect = (
            lambda text, x, y, **_kwargs: Mock(text=text, x=x, y=y)
        )
        mock.debug_texts = Mock()
        mock.debug_texts.create.side_effect = (
            lambda text, x, y, **_kwargs: Mock(text=text, x=x, y=y)
        )
        factory = window_factory_class.return_value
        window = factory.create.return_value
        cursor = window.set_cursor.return_value
        cursor.selected_key = "language"

        mock._build_settings_window()

        self.assertEqual(SETTINGS_WINDOW_GRID, (4, 4, 56, 52))
        self.assertEqual(SETTINGS_GUIDE_Y, 41)
        self.assertEqual(factory.create.call_args.args[:4], SETTINGS_WINDOW_GRID)
        self.assertFalse(factory.create.call_args.kwargs["opened"])
        window.open.assert_called_once_with()
        placements = {
            (text.x, text.y): text.text for text in factory.create.call_args.args[4]
        }
        self.assertEqual(placements[(SETTINGS_LABEL_X, 2)], "Ｌａｎｇｕａｇｅ")
        self.assertEqual(placements[(28, 2)], "：")
        self.assertEqual(placements[(SETTINGS_VALUE_X, 2)], "にほんご")
        self.assertEqual(placements[(SETTINGS_LABEL_X, 5)], "ＢＧＭおんりょう")
        self.assertEqual(placements[(SETTINGS_VALUE_X, 5)], "３")
        self.assertEqual(placements[(SETTINGS_LABEL_X, 8)], "ＳＥおんりょう")
        self.assertEqual(placements[(SETTINGS_VALUE_X, 8)], "３")
        self.assertEqual(placements[(SETTINGS_VALUE_X, 11)], "７６８×７２０")
        self.assertEqual(placements[(SETTINGS_VALUE_X, 14)], "ピクセル")
        self.assertEqual(placements[(SETTINGS_LABEL_X, 17)], "がめんフラッシュ")
        self.assertEqual(placements[(SETTINGS_VALUE_X, 17)], "つうじょう")
        self.assertEqual(
            placements[(SETTINGS_LABEL_X, 20)],
            mock.localized["settings.in_game_hints.label"],
        )
        self.assertEqual(placements[(SETTINGS_VALUE_X, 20)], "オン")
        self.assertEqual(placements[(SETTINGS_LABEL_X, 23)], "コマンドきおく")
        self.assertEqual(placements[(SETTINGS_VALUE_X, 23)], "オン")
        self.assertEqual(placements[(SETTINGS_LABEL_X, 26)], "オートバトルせってい")
        self.assertNotIn((SETTINGS_VALUE_X, 26), placements)
        self.assertEqual(
            placements[(SETTINGS_LABEL_X, 32)],
            "タイトルがめんへ　もどる",
        )
        self.assertEqual(
            placements[(SETTINGS_LABEL_X, 35)],
            "ゲームを　しゅうりょうする",
        )
        debug_text_call = next(
            text_call
            for text_call in mock.debug_texts.create.call_args_list
            if text_call.args[0] == "デバッグメニュー"
        )
        self.assertEqual(debug_text_call.kwargs["color"], NEGATIVE_COLOR)
        self.assertEqual(
            placements[(SETTINGS_LABEL_X, SETTINGS_GUIDE_Y)],
            "げんごを　きりかえられます",
        )
        language_switching = next(
            text
            for text in factory.create.call_args.args[4]
            if text.y == SETTINGS_GUIDE_Y + SETTINGS_GUIDE_ROW_HEIGHT
        )
        self.assertEqual(
            language_switching.text,
            "Ｌａｎｇｕａｇｅ　ｓｗｉｔｃｈｉｎｇ　（ＪＰ　／　ＥＮ　／　ＣＮ）",
        )
        self.assertIs(language_switching.font, english_font)
        self.assertEqual(language_switching.baseline_offset, 3)

    def test_settings_guides_display_all_authored_lines_in_each_language(self) -> None:
        records = json.loads((FIXTURE_DIR / "texts.json").read_text())
        for record in records:
            if record["text_key"] == "settings.guide.screen_flash":
                for field in ("text_ja", "text_en", "text_zhcn"):
                    record[field].append("SMASH")
        catalog = TextCatalog.from_records(records)
        game = Game.__new__(Game)
        game.texts = catalog
        game.fonts = Mock()
        game.fonts.baseline_offset_for.return_value = 3
        game.localized_texts = Mock()
        game.localized_texts.create.side_effect = (
            lambda text, x, y, **_kwargs: Mock(text=text, x=x, y=y)
        )
        game.debug_texts = game.localized_texts
        for language in Language:
            game.settings = Settings(language=language)
            game.localized = localized_menu_texts(catalog, language)
            for selected_key in (
                "language", "bgm", "se", "screen_size", "display",
                "screen_flash", "in_game_hints", "quit",
            ):
                with self.subTest(language=language, selected_key=selected_key):
                    texts = game._settings_window_texts(selected_key)
                    guide = [text for text in texts if text.y >= SETTINGS_GUIDE_Y]
                    expected = (
                        catalog.lines(
                            f"settings.guide.{selected_key}", Localizer(language)
                        )
                        if selected_key != "quit" else ()
                    )
                    self.assertEqual(
                        [(text.text, text.y) for text in guide],
                        [
                            (line, SETTINGS_GUIDE_Y + i * SETTINGS_GUIDE_ROW_HEIGHT)
                            for i, line in enumerate(expected)
                        ],
                    )
                    if selected_key == "language":
                        self.assertEqual(len(guide), 1 if language is Language.ENGLISH else 2)
                    if selected_key == "screen_flash":
                        self.assertEqual(len(guide), 3)

    @patch("game.WindowFactory")
    def test_english_return_confirmation_fits_widened_window_on_one_line(
        self,
        window_factory_class: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.settings = Settings(language=Language.ENGLISH)
        mock.texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
        mock.localized = localized_menu_texts(
            mock.texts,
            Language.ENGLISH,
        )
        mock.fonts = Mock()
        mock.localized_texts = Mock()
        mock.localized_texts.create.side_effect = (
            lambda text, x, y, **_kwargs: Mock(text=text, x=x, y=y)
        )
        mock.settings_cursor = Mock(active=True)
        factory = window_factory_class.return_value
        factory.create.return_value.set_cursor.return_value = Mock()

        mock._start_confirmation("return_title")

        placements = [
            (text.text, text.x, text.y)
            for text in factory.create.call_args.args[4]
        ]
        self.assertEqual(factory.create.call_args.args[:4], (8, 22, 48, 16))
        self.assertFalse(factory.create.call_args.kwargs["opened"])
        self.assertEqual(
            placements[0],
            ("Ｒｅｔｕｒｎ　ｔｏ　ｔｉｔｌｅ　ｓｃｒｅｅｎ，　ＯＫ？", 4, 2),
        )
        factory.create.return_value.open.assert_called_once_with()

    def test_update_passes_logical_navigation_to_command_window(self) -> None:
        mock = Game.__new__(Game)
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            navigation=Direction.DOWN,
            held_direction=Direction.DOWN,
        )
        mock.command_window = Mock()
        mock.command_cursor = Mock(selected_key="item")
        mock.party_cursor = None
        mock.alert = Mock()
        mock.settings_cursor = None
        mock.confirmation_cursor = None

        mock.update()

        mock.command_window.update.assert_called_once_with(Direction.DOWN)

    def test_opening_windows_advance_and_block_menu_input(self) -> None:
        mock = Game.__new__(Game)
        mock.alert = Mock()
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            navigation=Direction.DOWN,
            held_direction=Direction.DOWN,
        )
        opening_window = Mock(is_animating=True)
        mock.windows = (opening_window,)
        mock.settings_window = None
        mock.confirmation_window = None
        mock.command_window = Mock()

        mock.update()

        opening_window.update.assert_called_once_with()
        mock.command_window.update.assert_not_called()

    def test_party_hp_uses_shared_recovery_colors(self) -> None:
        mock = Game.__new__(Game)
        mock.settings = Mock(language=Language.JAPANESE)
        mock.texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
        text_factory = Mock()
        text_factory.create.side_effect = (
            lambda text, x, y, **kwargs: Mock(
                text=text,
                x=x,
                y=y,
                color=kwargs.get("color", DEFAULT_TEXT_COLOR),
            )
        )

        for amount, expected_text, expected_color in (
            (2, "（＋２）", POSITIVE_COLOR),
            (-2, "（－２）", NEGATIVE_COLOR),
        ):
            with self.subTest(amount=amount):
                member = Mock(
                    hp=40,
                    max_hp=44,
                    mp=12,
                    max_mp=12,
                    heal_and_poison_amount=amount,
                )
                member.definition.localized_name.return_value = "フィオラ"
                member.status.return_value = ""

                texts = mock._party_window_texts(
                    (member,),
                    localized_menu_texts(mock.texts, Language.JAPANESE),
                    text_factory,
                )

                recovery = next(
                    text for text in texts if text.x == PARTY_RECOVERY_TEXT_X
                )
                self.assertEqual(recovery.text, expected_text)
                self.assertEqual(recovery.color, expected_color)

    def test_party_condition_uses_name_row_and_negative_color(self) -> None:
        mock = Game.__new__(Game)
        mock.settings = Mock(language=Language.JAPANESE)
        mock.texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
        text_factory = Mock()
        text_factory.create.side_effect = (
            lambda text, x, y, **kwargs: Mock(
                text=text,
                x=x,
                y=y,
                color=kwargs.get("color", DEFAULT_TEXT_COLOR),
            )
        )
        member = Mock(
            hp=40,
            max_hp=44,
            mp=12,
            max_mp=12,
            heal_and_poison_amount=-1,
        )
        member.definition.localized_name.return_value = "フィオラ"
        member.status.return_value = "%POISON%どく"

        texts = mock._party_window_texts(
            (member,),
            localized_menu_texts(mock.texts, Language.JAPANESE),
            text_factory,
        )

        condition = next(text for text in texts if text.x == PARTY_STATUS_TEXT_X)
        self.assertEqual((condition.text, condition.y), ("%POISON%どく", 2))
        self.assertEqual(condition.color, NEGATIVE_COLOR)
        member.status.assert_called_once_with(
            Localizer(Language.JAPANESE),
            mock.texts,
        )

    def test_shared_semantic_color_numbers_match_palette_roles(self) -> None:
        self.assertEqual(DISABLED_COLOR, 3)
        self.assertEqual(RESERVE_MEMBER_TEXT_COLOR, 4)
        self.assertEqual(POSITIVE_COLOR, 29)
        self.assertEqual(NEGATIVE_COLOR, 45)

    def test_cancel_fades_from_main_menu_to_field(self) -> None:
        mock = Game.__new__(Game)
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            cancel=InputButton(triggered=True, held=True)
        )
        mock.command_window = Mock()
        mock.command_cursor = Mock(selected_key="item", active=True)
        mock.palette_shifter = Mock(base_colors=(0x000000,))
        mock.showing_field = False
        mock.party_cursor = None
        mock.alert = Mock()
        mock.settings_cursor = None
        mock.confirmation_cursor = None

        mock.update()

        self.assertIs(
            mock.pending_screen_change,
            GameScreenChange.SHOW_FIELD,
        )
        self.assertFalse(mock.command_cursor.active)
        self.assertFalse(mock.showing_field)
        for _frame in range(DEFAULT_FADE_FRAME_COUNT):
            mock._update_fade()

        self.assertTrue(mock.showing_field)
        self.assertIsNone(mock.pending_screen_change)
        mock.command_window.update.assert_not_called()

    def test_menu_button_fades_from_field_back_to_menu(self) -> None:
        mock = Game.__new__(Game)
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            menu=InputButton(triggered=True, held=True)
        )
        mock.command_cursor = Mock(selected_key="save", active=False)
        mock.palette_shifter = Mock(base_colors=(0x000000,))
        mock.showing_field = True
        mock.selected_member_index = 1
        mock.menu_member_selected = True
        mock.alert = Mock()
        window = Mock(is_animating=True)
        mock.windows = (window,)
        mock._refresh_party_window_texts = Mock()
        mock._refresh_info_window_texts = Mock()

        mock.update()

        self.assertIs(
            mock.pending_screen_change,
            GameScreenChange.SHOW_MENU,
        )
        self.assertTrue(mock.showing_field)
        for _frame in range(DEFAULT_FADE_FRAME_COUNT):
            mock._update_fade()

        self.assertFalse(mock.showing_field)
        self.assertEqual(mock.selected_member_index, 0)
        self.assertFalse(mock.menu_member_selected)
        mock.command_cursor.select_key.assert_called_once_with("heal")
        self.assertTrue(mock.command_cursor.active)
        self.assertIsNone(mock.pending_screen_change)
        mock._refresh_party_window_texts.assert_called_once_with()
        mock._refresh_info_window_texts.assert_called_once_with()
        window.restart_opening.assert_called_once_with()
        self.assertEqual(window.update.call_count, 2)
        self.assertTrue(mock.animate_main_windows_with_fade)

        for _frame in range(DEFAULT_FADE_FRAME_COUNT):
            mock._update_fade()

        self.assertEqual(window.update.call_count, 8)
        self.assertFalse(mock.animate_main_windows_with_fade)

    def test_menu_info_refresh_uses_current_shared_experience(self) -> None:
        game = Game.__new__(Game)
        game.save_data = SaveData(
            gold=45, experience=75, play_time_frames=(3600 + 2 * 60 + 3) * 60,
        )
        game.localized = {
            "menu.info.gold": "Gold",
            "menu.info.experience": "EXP",
            "menu.info.difficulty": "Difficulty",
            "menu.difficulty.normal": "Normal",
            "menu.info.play_time": "Time",
        }
        game.localized_texts = Mock()
        game.localized_texts.create.side_effect = (
            lambda text, x, y: WindowText(text, x, y)
        )
        game.fonts = Mock()
        game.info_window = Mock()

        game._refresh_info_window_texts()

        game.info_window.clear_texts.assert_called_once_with()
        experience_text = game.info_window.add_text.call_args_list[3].args[0]
        self.assertTrue(experience_text.endswith("７５"))
        play_time_text = game.info_window.add_text.call_args_list[7].args[0]
        self.assertEqual(play_time_text, "　０１：０２")

    def test_menu_screen_change_restores_standard_fade_speed(self) -> None:
        mock = Game.__new__(Game)
        mock.fade = FadeThroughBlack(SITE_MAP_FADE_FRAME_COUNT)
        mock.pending_screen_change = None

        mock._begin_screen_change(GameScreenChange.SHOW_MENU)

        self.assertEqual(mock.fade.frame_count, DEFAULT_FADE_FRAME_COUNT)

    @patch("game.pyxel.quit")
    def test_cancel_on_field_has_no_temporary_exit_action(
        self,
        quit_game: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            cancel=InputButton(triggered=True, held=True)
        )
        mock.showing_field = True
        mock.alert = Mock()
        mock.field = Mock()
        mock._handle_arrived_site = Mock()
        mock._refresh_site_name_label = Mock()

        mock.update()

        quit_game.assert_not_called()
        mock.field.update.assert_called_once_with(None)

    @patch("game.pyxel.cls")
    @patch("game.pyxel.camera")
    def test_draw_uses_compiled_world_map_field(
        self,
        camera: Mock,
        clear_screen: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.showing_field = True
        mock.field = object()
        mock.field_renderer = Mock()
        mock.alert = Mock(camera_x=0)

        mock.draw()

        clear_screen.assert_called_once_with(0)
        mock.field_renderer.draw.assert_called_once_with(mock.field)
        self.assertEqual(camera.call_args_list, [call(0, 0), call()])

    def test_field_passes_held_direction_to_movement(self) -> None:
        mock = Game.__new__(Game)
        mock.alert = Mock()
        mock.input_reader = Mock(
            poll=Mock(return_value=InputState(held_direction=Direction.LEFT))
        )
        mock.fade = FadeThroughBlack()
        mock.shop_screen = None
        mock.showing_field = True
        mock.field = Mock()

        mock.update()

        mock.field.update.assert_called_once_with(Direction.LEFT)

    def test_dungeon_step_applies_member_health_changes_before_encounter(
        self,
    ) -> None:
        calls: list[str] = []
        arrived = FieldPosition(3, 4)
        members = (Mock(), Mock())
        for member in members:
            member.hp = 10
            member.apply_heal_and_poison.side_effect = (
                lambda: calls.append("health")
            )
        mock = Game.__new__(Game)
        mock.current_map = Mock(profile="dungeon")
        mock.party = members
        mock.field = Mock(is_moving=False, arrived_position=arrived)
        mock.field_actors = None
        mock.pending_screen_change = None
        mock._release_latch_blocks_field = Mock(return_value=False)
        mock._try_open_treasure = Mock(return_value=False)
        mock._try_field_trigger = Mock(return_value=False)
        mock._handle_arrived_site = Mock()
        mock._advance_random_encounter = Mock(
            side_effect=lambda: calls.append("encounter") or False
        )
        mock._refresh_site_name_label = Mock()

        mock._update_field(InputState())

        for member in members:
            member.apply_heal_and_poison.assert_called_once_with()
        self.assertEqual(calls, ["health", "health", "encounter"])

    def test_step_health_changes_are_limited_to_dungeons(self) -> None:
        member = Mock()
        mock = Game.__new__(Game)
        mock.party = (member,)

        for profile in ("world", "town"):
            with self.subTest(profile=profile):
                mock.current_map = Mock(profile=profile)
                mock._apply_dungeon_step_health_changes()

        member.apply_heal_and_poison.assert_not_called()

    def test_field_death_message_precedes_random_encounter(self) -> None:
        arrived = FieldPosition(3, 4)
        game = Game.__new__(Game)
        game.current_map = Mock(profile="dungeon")
        game.field = Mock(is_moving=False, arrived_position=arrived)
        game.field_actors = None
        game.pending_screen_change = None
        game.field_condition_message = None
        game._release_latch_blocks_field = Mock(return_value=False)
        game._try_open_treasure = Mock(return_value=False)
        game._try_field_trigger = Mock(return_value=False)
        game._handle_arrived_site = Mock()
        game._apply_dungeon_step_health_changes = Mock(
            side_effect=lambda: setattr(
                game,
                "field_condition_message",
                Mock(),
            )
        )
        game._advance_random_encounter = Mock()
        game._refresh_site_name_label = Mock()

        game._update_field(InputState())

        game._advance_random_encounter.assert_not_called()
        game._refresh_site_name_label.assert_not_called()

    @patch("game.MessageOverlay")
    def test_field_death_is_reported_and_first_recoverable_rear_advances(
        self,
        message_overlay: Mock,
    ) -> None:
        defeated = Mock(
            hp=1,
            paralyzed=False,
            is_front_row=True,
            formation_row=FormationRow.FRONT,
        )
        defeated.definition.localized_name.return_value = "フィオラ"
        defeated.apply_heal_and_poison.side_effect = lambda: setattr(
            defeated,
            "hp",
            0,
        )
        rear = Mock(
            hp=10,
            paralyzed=False,
            is_front_row=False,
            formation_row=FormationRow.BACK,
        )
        rear.definition.localized_name.return_value = "セリオン"
        reserve = Mock(
            hp=10,
            paralyzed=False,
            is_front_row=True,
            formation_row=FormationRow.FRONT,
        )
        reserve.definition.localized_name.return_value = "エリカ"
        game = Game.__new__(Game)
        game.current_map = Mock(profile="dungeon")
        game.party = (defeated, rear, Mock(hp=0), Mock(hp=0), Mock(hp=0), reserve)
        game.settings = Settings(language=Language.JAPANESE)
        game.texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
        game.fonts = object()

        game._apply_dungeon_step_health_changes()

        self.assertFalse(game.field_party_annihilated_pending)
        self.assertIs(rear.formation_row, FormationRow.FRONT)
        self.assertIs(game.field_condition_message, message_overlay.return_value)
        self.assertEqual(
            message_overlay.call_args.kwargs["lines"],
            (
                "フィオラは　力尽きた",
                "セリオンが　前列に進み出た",
            ),
        )

    @patch("game.MessageOverlay")
    def test_field_death_reports_annihilation_when_no_member_is_recoverable(
        self,
        message_overlay: Mock,
    ) -> None:
        defeated = Mock(
            hp=1,
            paralyzed=False,
            is_front_row=True,
            formation_row=FormationRow.FRONT,
        )
        defeated.definition.localized_name.return_value = "フィオラ"
        defeated.apply_heal_and_poison.side_effect = lambda: setattr(
            defeated,
            "hp",
            0,
        )
        game = Game.__new__(Game)
        game.current_map = Mock(profile="dungeon")
        game.party = (defeated,)
        game.settings = Settings(language=Language.JAPANESE)
        game.texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
        game.fonts = object()

        game._apply_dungeon_step_health_changes()

        self.assertTrue(game.field_party_annihilated_pending)
        self.assertEqual(
            message_overlay.call_args.kwargs["lines"],
            (
                "フィオラは　力尽きた",
                "全滅した．．．",
            ),
        )

    def test_closing_field_annihilation_message_begins_defeat_return(
        self,
    ) -> None:
        game = Game.__new__(Game)
        game.field_condition_message = Mock()
        game.field_party_annihilated_pending = True
        game._begin_battle_return = Mock()

        game._finish_field_condition_message()

        self.assertIsNone(game.field_condition_message)
        self.assertFalse(game.field_party_annihilated_pending)
        game._begin_battle_return.assert_called_once_with(BattleResult.DEFEAT)

    def test_field_player_uses_first_recoverable_member(self) -> None:
        defeated = Mock(hp=0, paralyzed=False)
        paralyzed = Mock(hp=10, paralyzed=True)
        recoverable = Mock(hp=10, paralyzed=False)
        game = Game.__new__(Game)
        game.party = (defeated, paralyzed, recoverable)

        self.assertIs(game._field_player_member(), recoverable)

    @patch("game.play_se")
    @patch("game.pyxel.play_pos", return_value=None)
    def test_poison_sound_repeats_while_walking_in_a_dungeon(
        self,
        play_pos: Mock,
        play_se_mock: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.current_map = Mock(profile="dungeon")
        mock.field = Mock(is_moving=True)
        mock.party = (Mock(poisoned=True),)

        mock._play_dungeon_poison_movement_sound()

        play_pos.assert_called_once_with(SE_CHANNEL)
        play_se_mock.assert_called_once()

    @patch("game.play_se")
    @patch("game.pyxel.play_pos")
    def test_hp_reducing_equipment_alone_does_not_play_poison_sound(
        self,
        play_pos: Mock,
        play_se_mock: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.current_map = Mock(profile="dungeon")
        mock.field = Mock(is_moving=True)
        mock.party = (Mock(poisoned=False, heal_and_poison_amount=-1),)

        mock._play_dungeon_poison_movement_sound()

        play_pos.assert_not_called()
        play_se_mock.assert_not_called()

    def test_step_event_skips_dungeon_health_changes(self) -> None:
        arrived = FieldPosition(3, 4)
        member = Mock()
        mock = Game.__new__(Game)
        mock.current_map = Mock(profile="dungeon")
        mock.party = (member,)
        mock.field = Mock(is_moving=False, arrived_position=arrived)
        mock.field_actors = None
        mock.pending_screen_change = None
        mock._release_latch_blocks_field = Mock(return_value=False)
        mock._try_open_treasure = Mock(return_value=False)
        mock._try_field_trigger = Mock(return_value=True)

        mock._update_field(InputState())

        member.apply_heal_and_poison.assert_not_called()

    def test_map_exit_step_skips_dungeon_health_changes(self) -> None:
        arrived = FieldPosition(3, 4)
        member = Mock()
        mock = Game.__new__(Game)
        mock.current_map = Mock(profile="dungeon")
        mock.party = (member,)
        mock.field = Mock(is_moving=False, arrived_position=arrived)
        mock.field_actors = None
        mock.pending_screen_change = None
        mock._release_latch_blocks_field = Mock(return_value=False)
        mock._try_open_treasure = Mock(return_value=False)
        mock._try_field_trigger = Mock(return_value=False)
        mock._handle_arrived_site = Mock(
            side_effect=lambda: setattr(
                mock,
                "pending_screen_change",
                GameScreenChange.CHANGE_MAP,
            )
        )
        mock._advance_random_encounter = Mock()
        mock._refresh_site_name_label = Mock()

        mock._update_field(InputState())

        member.apply_heal_and_poison.assert_not_called()
        mock._advance_random_encounter.assert_not_called()

    @patch("game.LocalizedWindowTextFactory")
    def test_nearby_site_name_uses_current_language_text(
        self,
        localized_factory_class: Mock,
    ) -> None:
        site = WorldSite(
            id="sample_town",
            name_text_key="location.sample_town",
            entrance_cells=(MapCell(2, 2),),
            destination=MapDestination("sample_town", "from_world"),
        )
        world_map = object()
        mock = Game.__new__(Game)
        mock.settings = Settings(language=Language.JAPANESE)
        mock.texts = Mock()
        mock.texts.text.return_value = "サンプルの町"
        mock.fonts = Mock()
        mock.world_map = world_map
        mock.current_map = world_map
        mock.world_sites = WorldSiteCatalog((site,))
        mock.field = Mock(position=FieldPosition(5, 2))
        mock.site_name_site = None
        mock.site_name_text = None
        mock._site_name_cache = None
        localized_text = Mock()
        localized_factory_class.from_language.return_value.create.return_value = (
            localized_text
        )

        mock._refresh_site_name_label()

        mock.texts.text.assert_called_once()
        localized_factory_class.from_language.assert_called_once_with(
            mock.fonts,
            Language.JAPANESE,
            role=SITE_NAME_FONT_ROLE,
        )
        localized_factory_class.from_language.return_value.create.assert_called_once_with(
            "サンプルの町",
            0,
            0,
        )
        self.assertIs(mock.site_name_site, site)
        self.assertIs(mock.site_name_text, localized_text)

    @patch("game.draw_tagged_text")
    def test_draws_site_name_below_site_when_player_is_above(
        self,
        draw_text: Mock,
    ) -> None:
        site = WorldSite(
            id="sample_town",
            name_text_key="location.sample_town",
            entrance_cells=(MapCell(4, 5), MapCell(5, 5)),
            destination=MapDestination("sample_town", "from_world"),
        )
        font = Mock()
        font.text_width.return_value = 48
        text = WindowText(
            "サンプルの町",
            0,
            0,
            font=font,
            baseline_offset=1,
        )
        mock = Game.__new__(Game)
        mock.site_name_site = site
        mock.site_name_text = text
        mock.current_map = Mock(tile_size=16)
        mock.settings = Settings(language=Language.JAPANESE)
        mock.fonts = Mock()
        mock.fonts.line_height_for.return_value = 13
        mock.field = Mock(position=FieldPosition(4, 4))
        mock.field_renderer = Mock()
        mock.field_renderer.camera_position.return_value = (32, 48)

        mock._draw_site_name()

        draw_text.assert_called_once_with(
            (64 + 96 - 48) // 2 - 32,
            96 - 48 + SITE_NAME_LABEL_GAP,
            "サンプルの町",
            text.color,
            font,
            shadow_color=text.shadow_color,
            text_y_offset=1,
            font_spans=(),
        )
        mock.fonts.line_height_for.assert_called_once_with(
            Language.JAPANESE,
            role=SITE_NAME_FONT_ROLE,
        )

    @patch("game.draw_tagged_text")
    def test_draws_site_name_above_site_when_player_is_not_above(
        self,
        draw_text: Mock,
    ) -> None:
        site = WorldSite(
            id="sample_town",
            name_text_key="location.sample_town",
            entrance_cells=(MapCell(4, 5), MapCell(5, 5)),
            destination=MapDestination("sample_town", "from_world"),
        )
        font = Mock()
        font.text_width.return_value = 48
        text = WindowText("サンプルの町", 0, 0, font=font)
        mock = Game.__new__(Game)
        mock.site_name_site = site
        mock.site_name_text = text
        mock.current_map = Mock(tile_size=16)
        mock.settings = Settings(language=Language.JAPANESE)
        mock.fonts = Mock()
        mock.fonts.line_height_for.return_value = 13
        mock.field = Mock(position=FieldPosition(4, 6))
        mock.field_renderer = Mock()
        mock.field_renderer.camera_position.return_value = (32, 48)

        mock._draw_site_name()

        draw_text.assert_called_once_with(
            (64 + 96 - 48) // 2 - 32,
            80 - 48 - 13 - SITE_NAME_LABEL_GAP,
            "サンプルの町",
            text.color,
            font,
            shadow_color=text.shadow_color,
            text_y_offset=0,
            font_spans=(),
        )

    @patch("game.play_se")
    @patch("game.FieldRenderer")
    @patch("game.FieldMovement")
    def test_arriving_at_site_changes_map_at_fade_midpoint(
        self,
        field_movement_class: Mock,
        field_renderer_class: Mock,
        play: Mock,
    ) -> None:
        site = WorldSite(
            id="sample_town",
            name_text_key="location.sample_town",
            entrance_cells=(MapCell(2, 2),),
            destination=MapDestination("sample_town", "from_world"),
        )
        arrival = MapArrivalPoint(
            "from_world",
            MapCell(4, 5),
            "left",
            False,
            None,
        )
        world_map = object()
        target_map = Mock(bgm_id="da3-town")
        target_map.sites = ()
        target_map.arrival_point.return_value = arrival
        mock = Game.__new__(Game)
        mock.field = Mock(arrived_position=FieldPosition(2, 2))
        mock.world_map = world_map
        mock.current_map = world_map
        mock.world_sites = WorldSiteCatalog((site,))
        mock.current_sites = mock.world_sites
        mock.map_resources = Mock()
        mock.map_resources.map.return_value = target_map
        mock.travel_system = Mock()
        mock.save_data = SaveData()
        mock.fade = FadeThroughBlack()
        mock.pending_screen_change = None
        mock.pending_site = None
        mock.pending_target_map = None
        mock.pending_target_arrival = None
        mock.bgm = Mock()
        mock.field_fade_active = True
        member = Mock()
        mock.party = (member,)

        mock._handle_arrived_site()

        self.assertIs(
            mock.pending_screen_change,
            GameScreenChange.CHANGE_MAP,
        )
        self.assertEqual(mock.fade.frame_count, SITE_MAP_FADE_FRAME_COUNT)
        mock.travel_system.enter_site.assert_not_called()
        mock._apply_pending_screen_change()
        mock.travel_system.enter_site.assert_called_once_with(mock.save_data, site)
        self.assertTrue(mock.auto_save_after_fade)
        field_movement_class.assert_called_once_with(
            target_map,
            start=FieldPosition(4, 5),
            facing=Direction.LEFT,
            event_flags=mock.save_data.event_flags,
        )
        field_renderer_class.assert_called_once_with(
            target_map,
            screen_width=256,
            screen_height=240,
        )
        self.assertIs(mock.current_map, target_map)
        self.assertFalse(mock.field_fade_active)
        mock.bgm.play.assert_called_once_with("da3-town")
        member.recover_world_map_entry_ailments.assert_not_called()
        play.assert_not_called()

    def test_missing_site_map_does_not_mark_site_visited(self) -> None:
        site = WorldSite(
            id="sample_town",
            name_text_key="location.sample_town",
            entrance_cells=(MapCell(2, 2),),
            destination=MapDestination("missing_map", "from_world"),
        )
        world_map = object()
        mock = Game.__new__(Game)
        mock.field = Mock(arrived_position=FieldPosition(2, 2))
        mock.world_map = world_map
        mock.current_map = world_map
        mock.world_sites = WorldSiteCatalog((site,))
        mock.current_sites = mock.world_sites
        mock.map_resources = Mock()
        mock.map_resources.map.side_effect = MapResourceError("missing")
        mock.travel_system = Mock()
        mock.pending_screen_change = None

        mock._handle_arrived_site()

        mock.travel_system.enter_site.assert_not_called()
        self.assertIsNone(mock.pending_screen_change)

    @patch("game.FieldRenderer")
    @patch("game.FieldMovement")
    def test_nonworld_move_source_returns_to_world_without_marking_site_visited(
        self,
        field_movement_class: Mock,
        field_renderer_class: Mock,
    ) -> None:
        exit_site = WorldSite(
            id="exit_to_world",
            name_text_key="location.exit_to_world",
            entrance_cells=(MapCell(2, 2),),
            destination=MapDestination("worldmap", "from_dungeon"),
        )
        arrival = MapArrivalPoint(
            "from_dungeon",
            MapCell(8, 9),
            "down",
            False,
            None,
        )
        dungeon_map = object()
        world_map = Mock(sites=(), bgm_id="da3-field")
        world_map.arrival_point.return_value = arrival
        mock = Game.__new__(Game)
        mock.field = Mock(arrived_position=FieldPosition(2, 2))
        mock.world_map = world_map
        mock.current_map = dungeon_map
        mock.world_sites = WorldSiteCatalog(())
        mock.current_sites = WorldSiteCatalog((exit_site,))
        mock.map_resources = Mock()
        mock.map_resources.map.return_value = world_map
        mock.travel_system = Mock()
        mock.save_data = SaveData()
        mock.fade = FadeThroughBlack()
        mock.pending_screen_change = None
        mock.pending_site = None
        mock.pending_target_map = None
        mock.pending_target_arrival = None
        mock.bgm = Mock()
        members = (Mock(), Mock())
        mock.party = members

        mock._handle_arrived_site()
        mock._apply_pending_screen_change()

        mock.travel_system.enter_site.assert_not_called()
        self.assertTrue(mock.auto_save_after_fade)
        self.assertIs(mock.current_map, world_map)
        self.assertEqual(mock.current_sites.sites, ())
        field_movement_class.assert_called_once_with(
            world_map,
            start=FieldPosition(8, 9),
            facing=Direction.DOWN,
            event_flags=mock.save_data.event_flags,
        )
        field_renderer_class.assert_called_once_with(
            world_map,
            screen_width=256,
            screen_height=240,
        )
        mock.bgm.play.assert_called_once_with("da3-field")
        for member in members:
            member.recover_world_map_entry_ailments.assert_called_once_with()

    def test_debug_teleport_targets_use_visited_sites_and_localized_names(
        self,
    ) -> None:
        site = WorldSite(
            id="sample_town",
            name_text_key="location.sample_town",
            entrance_cells=(MapCell(2, 2),),
            destination=MapDestination("sample_town", "from_world"),
        )
        mock = Game.__new__(Game)
        mock.settings = Settings(language=Language.JAPANESE)
        mock.save_data = SaveData(visited_site_ids={"sample_town"})
        mock.travel_system = Mock()
        mock.travel_system.teleport_destinations.return_value = (site,)
        mock.texts = Mock()
        mock.texts.text.return_value = "サンプルの町"

        targets = mock._debug_teleport_targets()

        self.assertEqual(
            targets,
            (DebugTeleportTarget("sample_town", "サンプルの町"),),
        )
        mock.travel_system.teleport_destinations.assert_called_once_with(
            mock.save_data
        )
        self.assertEqual(
            mock.texts.text.call_args.args[0],
            "location.sample_town",
        )
        self.assertIsInstance(mock.texts.text.call_args.args[1], Localizer)

    @patch("game.play_se")
    def test_debug_teleport_stages_destination_and_starts_slow_fade(
        self,
        play: Mock,
    ) -> None:
        destination = MapDestination("worldmap", "sample_town_world")
        arrival = MapArrivalPoint(
            "sample_town_world",
            MapCell(7, 8),
            "down",
            True,
            "sample_town",
        )
        target_map = Mock(bgm_id="da3-field")
        target_map.arrival_point.return_value = arrival
        mock = Game.__new__(Game)
        mock.save_data = SaveData(visited_site_ids={"sample_town"})
        mock.travel_system = Mock()
        mock.travel_system.teleport_destination.return_value = destination
        mock.map_resources = Mock()
        mock.map_resources.map.return_value = target_map
        mock.pending_site = Mock()
        mock.pending_target_map = None
        mock.pending_target_arrival = None
        mock.pending_screen_change = None
        mock.fade = FadeThroughBlack()
        mock.bgm = Mock(current_id="da3-town")

        started = mock._start_debug_teleport("sample_town")

        self.assertTrue(started)
        mock.travel_system.teleport_destination.assert_called_once_with(
            mock.save_data,
            "sample_town",
        )
        self.assertIsNone(mock.pending_site)
        self.assertIs(mock.pending_target_map, target_map)
        self.assertIs(mock.pending_target_arrival, arrival)
        self.assertIs(
            mock.pending_screen_change,
            GameScreenChange.TELEPORT,
        )
        self.assertEqual(mock.pending_teleport_source, "debug")
        self.assertEqual(mock.fade.frame_count, SITE_MAP_FADE_FRAME_COUNT)
        play.assert_called_once()

    @patch("game.play_se")
    def test_field_teleport_uses_the_same_staged_transition(self, play: Mock) -> None:
        destination = MapDestination("worldmap", "sample_town_world")
        arrival = MapArrivalPoint(
            "sample_town_world",
            MapCell(7, 8),
            "down",
            True,
            "sample_town",
        )
        target_map = Mock(bgm_id="da3-field")
        target_map.arrival_point.return_value = arrival
        mock = Game.__new__(Game)
        mock.save_data = SaveData(visited_site_ids={"sample_town"})
        mock.travel_system = Mock()
        mock.travel_system.teleport_destination.return_value = destination
        mock.map_resources = Mock()
        mock.map_resources.map.return_value = target_map
        mock.pending_site = None
        mock.pending_target_map = None
        mock.pending_target_arrival = None
        mock.pending_screen_change = None
        mock.fade = FadeThroughBlack()
        mock.bgm = Mock(current_id="da3-town")

        self.assertTrue(mock._start_field_teleport("sample_town"))

        self.assertEqual(mock.pending_teleport_source, "spell")
        self.assertIs(mock.pending_target_map, target_map)
        self.assertIs(mock.pending_target_arrival, arrival)
        self.assertIs(mock.pending_screen_change, GameScreenChange.TELEPORT)
        play.assert_called_once()

    def test_applying_spell_teleport_closes_spell_menu_and_returns_to_field(
        self,
    ) -> None:
        mock = Game.__new__(Game)
        mock.pending_teleport_source = "spell"
        mock.spell_screen = Mock(member_index=2)
        mock.selected_member_index = 0
        mock._refresh_party_window_texts = Mock()
        mock._apply_pending_map_destination = Mock()
        mock.showing_field = False

        mock._apply_pending_teleport()

        self.assertEqual(mock.selected_member_index, 2)
        self.assertIsNone(mock.spell_screen)
        self.assertTrue(mock.showing_field)
        self.assertIsNone(mock.pending_teleport_source)
        mock._refresh_party_window_texts.assert_called_once_with()
        mock._apply_pending_map_destination.assert_called_once_with()

    def test_applying_item_teleport_closes_item_menu_and_returns_to_field(
        self,
    ) -> None:
        mock = Game.__new__(Game)
        mock.pending_teleport_source = "item"
        mock.item_screen = Mock()
        mock._apply_pending_map_destination = Mock()
        mock.showing_field = False

        mock._apply_pending_teleport()

        self.assertIsNone(mock.item_screen)
        self.assertTrue(mock.showing_field)
        self.assertIsNone(mock.pending_teleport_source)
        mock._apply_pending_map_destination.assert_called_once_with()

    @patch("game.pyxel.channels")
    def test_se_volume_applies_only_to_the_shared_se_channel(
        self,
        channels: Mock,
    ) -> None:
        channel_values = [Mock(gain=0.42) for _ in range(4)]
        channels.__len__.return_value = len(channel_values)
        channels.__getitem__.side_effect = channel_values.__getitem__
        mock = Game.__new__(Game)
        mock.settings = Settings(se_volume=3)

        mock._apply_se_volume()

        self.assertEqual(channel_values[SE_CHANNEL].gain, SE_VOLUME_GAINS[mock.settings.se_volume])
        for index, channel in enumerate(channel_values):
            if index != SE_CHANNEL:
                self.assertEqual(channel.gain, 0.42)

    @patch("game.FieldRenderer")
    @patch("game.FieldMovement")
    def test_applying_debug_teleport_returns_directly_to_field(
        self,
        field_movement_class: Mock,
        field_renderer_class: Mock,
    ) -> None:
        arrival = MapArrivalPoint(
            "sample_town_world",
            MapCell(7, 8),
            "left",
            True,
            "sample_town",
        )
        target_map = Mock(sites=(), bgm_id="da3-field")
        member = Mock()
        party = (member,)
        mock = Game.__new__(Game)
        mock.pending_target_map = target_map
        mock.pending_target_arrival = arrival
        mock.pending_teleport_source = "debug"
        mock.save_data = SaveData()
        mock.world_map = target_map
        mock.debug_screen = Mock(
            party=party,
            editor=Mock(character_states={"Fiora": member}, shared_experience=0),
        )
        mock.party = ()
        mock._force_reserve_front = Mock()
        mock.selected_member_index = 5
        mock._build_main_windows = Mock()
        mock.command_cursor = Mock(active=False)
        mock.settings_window = Mock()
        mock.settings_cursor = Mock(active=False)
        mock.showing_field = False
        mock._refresh_site_name_label = Mock()
        mock.travel_system = Mock()
        mock.bgm = Mock()

        mock._apply_pending_teleport()

        field_movement_class.assert_called_once_with(
            target_map,
            start=FieldPosition(7, 8),
            facing=Direction.LEFT,
            event_flags=mock.save_data.event_flags,
        )
        field_renderer_class.assert_called_once_with(
            target_map,
            screen_width=256,
            screen_height=240,
        )
        self.assertTrue(mock.showing_field)
        self.assertIsNone(mock.debug_screen)
        self.assertIsNone(mock.pending_teleport_source)
        self.assertIsNone(mock.settings_window)
        self.assertIsNone(mock.settings_cursor)
        mock.bgm.play.assert_called_once_with("da3-field")
        member.recover_world_map_entry_ailments.assert_called_once_with()
        self.assertTrue(mock.command_cursor.active)
        self.assertEqual(mock.party, party)
        self.assertEqual(mock.selected_member_index, 0)
        mock.travel_system.enter_site.assert_not_called()

    @patch("game.pyxel.cls")
    @patch("game.pyxel.camera")
    @patch("game.pyxel.blt")
    def test_draws_windows_and_offsets_back_row_faces(
        self,
        blt: Mock,
        camera: Mock,
        clear_screen: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        party_window = Mock()
        side_window = Mock()
        mock.windows = (party_window, side_window)
        mock.party_window = party_window
        mock.party_cursor = None
        mock.sort_source_cursor = None
        mock.alert = Mock(camera_x=0)
        mock.settings_window = None
        mock.confirmation_window = None
        mock.faces = object()
        mock.palette_shifter = Mock()
        mock.palette_shifter.shifted.return_value = nullcontext()
        front_members = tuple(
            Mock(
                is_dead=False,
                is_front_row=True,
                face_position=Mock(x=index * 32, y=0),
            )
            for index in range(5)
        )
        back = Mock(
            is_dead=False,
            is_front_row=False,
            face_position=Mock(x=160, y=0),
        )
        mock.party = (*front_members, back)

        mock.draw()

        party_window.draw.assert_called_once_with()
        side_window.draw.assert_called_once_with()
        clear_screen.assert_called_once_with(0)
        self.assertEqual(camera.call_args_list, [call(0, 0), call()])
        self.assertEqual(
            blt.call_args_list,
            [
                *(
                    call(
                        PARTY_FACE_X[True],
                        PARTY_FACE_Y + index * PARTY_MEMBER_ROW_HEIGHT * 4,
                        mock.faces,
                        index * 32,
                        0,
                        PARTY_FACE_SIZE,
                        PARTY_FACE_SIZE,
                        TRANSPARENT_INDEX,
                    )
                    for index in range(5)
                ),
                call(
                    PARTY_FACE_X[False],
                    PARTY_FACE_Y
                    + 5 * PARTY_MEMBER_ROW_HEIGHT * 4
                    + RESERVE_MEMBER_Y_OFFSET_GRID * 4,
                    mock.faces,
                    160,
                    0,
                    PARTY_FACE_SIZE,
                    PARTY_FACE_SIZE,
                    TRANSPARENT_INDEX,
                ),
            ],
        )
        mock.palette_shifter.shifted.assert_called_once_with(DIMMED_PALETTE)

    @patch("game.pyxel.cls")
    @patch("game.pyxel.camera")
    @patch("game.pyxel.blt")
    def test_dead_main_menu_face_uses_monochrome_palette(
        self,
        blt: Mock,
        _camera: Mock,
        _clear_screen: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.windows = (Mock(is_open=True),)
        mock.party_window = mock.windows[0]
        mock.party_cursor = None
        mock.sort_source_cursor = None
        mock.alert = Mock(camera_x=0)
        mock.settings_window = None
        mock.confirmation_window = None
        mock.faces = object()
        mock.palette_shifter = Mock()
        mock.palette_shifter.shifted.return_value = nullcontext()
        mock.party = (
            Mock(
                is_dead=True,
                is_front_row=True,
                face_position=Mock(x=32, y=0),
            ),
        )

        mock.draw()

        mock.palette_shifter.shifted.assert_called_once_with(MONOCHROME_PALETTE)
        blt.assert_called_once()

    @patch("game.pyxel.blt")
    def test_five_member_faces_keep_twelve_pixel_gaps(self, blt: Mock) -> None:
        mock = Game.__new__(Game)
        member = Mock(
            is_front_row=True,
            face_position=Mock(x=32, y=0),
        )
        mock.party = tuple(member if index == 1 else Mock() for index in range(5))
        mock.faces = object()

        mock._draw_party_face(1, member)

        blt.assert_called_once_with(
            PARTY_FACE_X[True],
            PARTY_FACE_Y + PARTY_MEMBER_ROW_HEIGHT_WITHOUT_RESERVE * 4,
            mock.faces,
            32,
            0,
            PARTY_FACE_SIZE,
            PARTY_FACE_SIZE,
            TRANSPARENT_INDEX,
        )

    @patch("game.pyxel.cls")
    @patch("game.pyxel.camera")
    @patch("game.pyxel.blt")
    def test_party_faces_wait_until_party_window_is_open(
        self,
        blt: Mock,
        _camera: Mock,
        _clear_screen: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        party_window = Mock(is_open=False)
        mock.windows = (party_window,)
        mock.party_window = party_window
        mock.party_cursor = None
        mock.sort_source_cursor = None
        mock.alert = Mock(camera_x=0)
        mock.settings_window = None
        mock.confirmation_window = None
        mock.faces = object()
        mock.party = (Mock(),)

        mock.draw()

        party_window.draw.assert_called_once_with()
        blt.assert_not_called()

    def test_confirming_sort_command_activates_member_cursor(self) -> None:
        mock = Game.__new__(Game)
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            confirm=InputButton(triggered=True, held=True)
        )
        mock.command_window = Mock()
        mock.command_cursor = Mock(selected_key="sort", active=True)
        mock.party_window = Mock()
        party_cursor = mock.party_window.set_cursor.return_value
        mock.party = tuple(Mock() for _ in range(5))
        mock.party_cursor = None
        mock.sort_source_index = None
        mock.sort_source_cursor = None
        mock.alert = Mock()
        mock.settings_cursor = None
        mock.confirmation_cursor = None

        mock.update()

        targets = mock.party_window.set_cursor.call_args.args[0]
        self.assertEqual(
            [(target.x, target.y, target.key) for target in targets],
            [
                (
                    PARTY_CURSOR_X,
                    PARTY_CURSOR_Y
                    + index * PARTY_MEMBER_ROW_HEIGHT_WITHOUT_RESERVE,
                    index,
                )
                for index in range(5)
            ],
        )
        self.assertIs(mock.party_cursor, party_cursor)
        self.assertFalse(mock.command_cursor.active)
        mock.command_window.update.assert_not_called()

    def test_left_shortcut_selects_sort_command_and_activates_member_cursor(
        self,
    ) -> None:
        mock = Game.__new__(Game)
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            navigation=Direction.LEFT,
            held_direction=Direction.LEFT,
        )
        mock.command_window = Mock()
        mock.command_cursor = Mock(selected_key="item", active=True)
        mock.party_window = Mock()
        party_cursor = mock.party_window.set_cursor.return_value
        mock.party = tuple(Mock() for _ in range(5))
        mock.party_cursor = None
        mock.sort_source_index = None
        mock.sort_source_cursor = None
        mock.alert = Mock()
        mock.settings_cursor = None
        mock.confirmation_cursor = None

        mock.update()

        mock.command_cursor.select_key.assert_called_once_with("sort")
        self.assertIs(mock.party_cursor, party_cursor)
        self.assertFalse(mock.command_cursor.active)
        mock.command_window.update.assert_not_called()

    @patch("game.ItemMenuOverlay")
    def test_confirming_item_command_opens_connected_item_screen(
        self,
        item_screen_class: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        input_state = InputState(
            confirm=InputButton(triggered=True, held=True)
        )
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = input_state
        mock.alert = Mock()
        mock.command_window = Mock()
        mock.command_cursor = Mock(selected_key="item", active=True)
        mock.party = (Mock(),)
        mock.items = {"POTION": Mock()}
        mock.inventory_system = Mock()
        mock.save_data = SaveData(event_flags={ITEM_INDEX_SHOW_ALL})
        mock.spells = {"POTION": Mock()}
        mock.settings = Settings()
        mock.texts = Mock()
        mock.fonts = Mock()
        mock.faces = object()
        mock.palette_shifter = Mock(base_colors=(0x000000,))
        mock.party_cursor = None
        mock.settings_cursor = None
        mock.confirmation_cursor = None
        mock.item_screen = None
        mock._teleport_targets = Mock(return_value=())

        mock.update()

        item_screen_class.assert_not_called()
        self.assertIs(
            mock.pending_screen_change,
            GameScreenChange.OPEN_ITEM,
        )
        self.assertTrue(mock.fade.is_active)
        self.assertFalse(mock.command_cursor.active)
        for _frame in range(DEFAULT_FADE_FRAME_COUNT):
            mock._update_fade()

        item_screen_class.assert_called_once_with(
            party=mock.party,
            items=mock.items,
            spells=mock.spells,
            settings=mock.settings,
            texts=mock.texts,
            fonts=mock.fonts,
            faces=mock.faces,
            palette_shifter=mock.palette_shifter,
            inventory_system=mock.inventory_system,
            show_all_index_items=True,
            on_field_fade=mock._activate_field_fade,
            teleport_targets=(),
            teleport_world_map=None,
            on_field_teleport=mock._start_item_teleport,
            on_invalid_action=mock.alert.start,
        )
        self.assertIs(mock.item_screen, item_screen_class.return_value)
        self.assertIsNone(mock.pending_screen_change)
        mock.command_window.update.assert_not_called()

    @patch("ui.item_menu.play_se")
    def test_return_from_item_menu_displays_recovered_mp(self, _play_se: Mock) -> None:
        game = Game.__new__(Game)
        game.items = load_mock_items()
        game.spells = load_mock_spells()
        game.party = load_mock_party(game.items, load_mock_skills(), character_keys=("Fiora",))
        member = game.party[0]
        member.max_mp = 10
        member.mp = 9
        game.inventory_system = InventorySystem(game.items, {"MANA DROP": 1})
        game.settings = Settings()
        game.save_data = SaveData()
        game.launch_mode = LaunchMode.NORMAL
        game.texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
        game.fonts = FontResources()
        game.faces = object()
        game.alert = Mock()
        game.palette_shifter = Mock(base_colors=(0x000000,))
        game.input_reader = Mock()
        game._teleport_targets = Mock(return_value=())
        game._build_main_windows(selected_command="item", animate=False)
        self.assertIn("ＭＰ　　　９／　１０", [text.text for text in game.party_window.texts])
        game._start_item()
        self.assertFalse(game.item_screen.show_all_index_items)

        game.input_reader.poll.return_value = InputState(confirm=InputButton(triggered=True))
        for _ in range(3):
            game.update()
        self.assertEqual(member.mp, 10)

        item_screen = game.item_screen
        game.input_reader.poll.return_value = InputState(cancel=InputButton(triggered=True))
        for _ in range(2):
            game.update()
        self.assertIs(game.item_screen, item_screen)
        self.assertIs(game.pending_screen_change, GameScreenChange.CLOSE_ITEM)
        for _frame in range(DEFAULT_FADE_FRAME_COUNT):
            game._update_fade()

        self.assertIsNone(game.item_screen)
        self.assertTrue(game.command_cursor.active)
        self.assertEqual(game.command_cursor.selected_key, "item")
        self.assertIn("ＭＰ　　１０／　１０", [text.text for text in game.party_window.texts])

    @patch("game.pyxel.camera")
    @patch("game.pyxel.cls")
    def test_draw_uses_item_screen_while_item_is_active(
        self,
        clear_screen: Mock,
        camera: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.item_screen = Mock()
        mock.alert = Mock(camera_x=-1)

        mock.draw()

        clear_screen.assert_called_once_with(0)
        mock.item_screen.draw.assert_called_once_with()
        self.assertEqual(camera.call_args_list, [call(-1, 0), call()])

    @patch("game.EquipmentMenuOverlay")
    def test_confirming_equipment_command_opens_connected_equipment_screen(
        self,
        equipment_screen_class: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        input_state = InputState(confirm=InputButton(triggered=True, held=True))
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = input_state
        mock.alert = Mock()
        mock.command_window = Mock()
        mock.command_cursor = Mock(selected_key="equip", active=True)
        mock.party = (Mock(),)
        mock.items = {"DAGGER": Mock()}
        mock.spells = {"FIRE1": Mock()}
        mock.inventory_system = Mock()
        mock.settings = Settings()
        mock.texts = Mock()
        mock.fonts = Mock()
        mock.faces = object()
        mock.palette_shifter = Mock(base_colors=(0x000000,))
        mock.selected_member_index = 2
        mock.party_cursor = None
        mock.settings_cursor = None
        mock.confirmation_cursor = None
        mock.equipment_screen = None

        mock.update()

        self.assertIs(
            mock.pending_screen_change,
            GameScreenChange.OPEN_EQUIPMENT,
        )
        for _frame in range(DEFAULT_FADE_FRAME_COUNT):
            mock._update_fade()
        equipment_screen_class.assert_called_once_with(
            party=mock.party,
            items=mock.items,
            spells=mock.spells,
            settings=mock.settings,
            texts=mock.texts,
            fonts=mock.fonts,
            faces=mock.faces,
            inventory_system=mock.inventory_system,
            member_index=2,
            on_invalid_action=mock.alert.start,
            on_equipment_changed=mock._on_equipment_changed,
        )
        self.assertIs(mock.equipment_screen, equipment_screen_class.return_value)

    def _equipment_hint_game(self, *skill_keys: str) -> Game:
        game = Game.__new__(Game)
        game.items = load_mock_items()
        for key, special in (
            ("SILVER KNIFE", ItemSpecial.POWER_HIT), ("LEATHER CAP", ItemSpecial.RETALIATE),
        ):
            game.items[key] = replace(game.items[key], special=special)
        skills = load_mock_skills()
        game.party = load_mock_party(game.items, skills, character_keys=("Fiora",))
        game.party[0].skills = [skills[key] for key in skill_keys]
        game.inventory_system = InventorySystem(game.items, {"SILVER KNIFE": 1, "LEATHER CAP": 1})
        game.spells = load_mock_spells()
        game.settings = Settings()
        game.save_data = SaveData()
        game.texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
        game.fonts = FontResources()
        game.faces = object()
        game.alert = Mock()
        game.command_cursor = Mock()
        game.selected_member_index = 0
        game.pending_equipment_hints = []
        game.hint_overlay = None
        game.input_reader = Mock()
        game._update_game_menu = Mock(return_value=False)
        game._auto_save = Mock()
        game._start_equipment()
        return game

    @patch("ui.equipment_menu.play_se")
    def test_manual_equip_hint_requires_learned_skill_and_is_shown_once(self, _play_se: Mock) -> None:
        game = self._equipment_hint_game()
        equipment = game.equipment_screen
        confirm = InputState(confirm=InputButton(triggered=True, held=True))
        game.input_reader.poll.return_value = confirm

        def select_weapon(key: str | None) -> None:
            game.update()
            self.assertIs(equipment.phase, EquipmentSelectionPhase.ITEM)
            equipment.selected_item_index = next(
                index for index, item in enumerate(equipment.candidates)
                if (None if item is None else item.key) == key
            )

        select_weapon("SILVER KNIFE")
        game.update()
        self.assertIsNone(game.hint_overlay)
        self.assertEqual(game.save_data.event_flags, set())
        select_weapon(None)
        game.update()

        game.party[0].skills.append(load_mock_skills()["Power Hit"])
        select_weapon("SILVER KNIFE")
        self.assertIsNone(game.hint_overlay)
        game.input_reader.poll.return_value = InputState(cancel=InputButton(triggered=True))
        game.update()
        self.assertIsNone(game.hint_overlay)
        self.assertEqual(game.save_data.event_flags, set())

        game.input_reader.poll.return_value = confirm
        select_weapon("SILVER KNIFE")
        game.update()
        self.assertIsNotNone(game.hint_overlay)
        self.assertEqual(game.save_data.event_flags, {"hint.shown.equip_power_hit"})
        self.assertIs(equipment.phase, EquipmentSelectionPhase.MAIN)

        game.hint_overlay.update = Mock(return_value=True)
        game.update()
        self.assertIsNone(game.hint_overlay)
        self.assertIs(equipment.phase, EquipmentSelectionPhase.MAIN)
        select_weapon(None)
        game.update()
        select_weapon("SILVER KNIFE")
        game.update()
        self.assertIsNone(game.hint_overlay)
        game._auto_save.assert_not_called()

    @patch("ui.equipment_menu.play_se")
    def test_auto_equip_shows_both_skill_hints_in_order(self, _play_se: Mock) -> None:
        game = self._equipment_hint_game("Power Hit", "Retaliate")
        game.equipment_screen.selected_main_key = AUTO_KEY
        game.input_reader.poll.return_value = InputState(confirm=InputButton(triggered=True, held=True))

        game.update()

        self.assertIsNotNone(game.hint_overlay)
        self.assertEqual(game.save_data.event_flags, {"hint.shown.equip_power_hit"})
        game.hint_overlay.update = Mock(return_value=True)
        game.update()
        self.assertEqual(game.save_data.event_flags, {
            "hint.shown.equip_power_hit", "hint.shown.equip_retaliate",
        })
        self.assertEqual(game.hint_overlay.window.texts[1].text, "「はんげき」のスキルと装備の")
        game.hint_overlay.update = Mock(return_value=True)
        game.update()
        self.assertIsNone(game.hint_overlay)
        game._auto_save.assert_not_called()

    def test_cancel_from_equipment_returns_to_menu_and_keeps_member(self) -> None:
        mock = Game.__new__(Game)
        input_state = InputState(cancel=InputButton(triggered=True, held=True))
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = input_state
        mock.alert = Mock()
        mock.command_cursor = Mock(active=False)
        mock.palette_shifter = Mock(base_colors=(0x000000,))
        mock.selected_member_index = 0
        mock.equipment_screen = Mock(member_index=3)
        mock.equipment_screen.update.return_value = True
        mock._refresh_party_window_texts = Mock()

        equipment_screen = mock.equipment_screen
        mock.update()

        equipment_screen.update.assert_called_once_with(input_state)
        self.assertIs(
            mock.pending_screen_change,
            GameScreenChange.CLOSE_EQUIPMENT,
        )
        for _frame in range(DEFAULT_FADE_FRAME_COUNT):
            mock._update_fade()
        self.assertIsNone(mock.equipment_screen)
        self.assertEqual(mock.selected_member_index, 3)
        self.assertTrue(mock.command_cursor.active)
        mock._refresh_party_window_texts.assert_called_once_with()

    @patch("game.pyxel.camera")
    @patch("game.pyxel.cls")
    def test_draw_uses_equipment_screen_while_equipment_is_active(
        self,
        clear_screen: Mock,
        camera: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.equipment_screen = Mock()
        mock.hint_overlay = Mock()
        mock.alert = Mock(camera_x=0)
        draws = Mock()
        draws.attach_mock(mock.equipment_screen.draw, "equipment")
        draws.attach_mock(mock.hint_overlay.draw, "hint")

        mock.draw()

        clear_screen.assert_called_once_with(0)
        self.assertEqual(draws.mock_calls, [call.equipment(), call.hint()])
        self.assertEqual(camera.call_args_list, [call(0, 0), call()])

    @patch("game.StatusMenuOverlay")
    def test_confirming_status_command_opens_connected_status_screen(
        self,
        status_screen_class: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        input_state = InputState(
            confirm=InputButton(triggered=True, held=True)
        )
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = input_state
        mock.alert = Mock()
        mock.command_window = Mock()
        mock.command_cursor = Mock(selected_key="status", active=True)
        mock.party = (Mock(),)
        mock.settings = Settings()
        mock.texts = Mock()
        mock.fonts = Mock()
        mock.faces = object()
        mock.palette_shifter = Mock(base_colors=(0x000000,))
        mock.selected_member_index = 3
        mock.party_cursor = None
        mock.settings_cursor = None
        mock.confirmation_cursor = None
        mock.status_screen = None

        mock.update()

        status_screen_class.assert_not_called()
        self.assertIs(
            mock.pending_screen_change,
            GameScreenChange.OPEN_STATUS,
        )
        self.assertTrue(mock.fade.is_active)
        self.assertFalse(mock.command_cursor.active)
        for _frame in range(DEFAULT_FADE_FRAME_COUNT):
            mock._update_fade()

        status_screen_class.assert_called_once_with(
            party=mock.party,
            settings=mock.settings,
            texts=mock.texts,
            fonts=mock.fonts,
            faces=mock.faces,
            palette_shifter=mock.palette_shifter,
            member_index=3,
        )
        self.assertIs(mock.status_screen, status_screen_class.return_value)
        self.assertIsNone(mock.pending_screen_change)
        mock.command_window.update.assert_not_called()

    def test_cancel_from_status_returns_to_selected_menu_command(self) -> None:
        mock = Game.__new__(Game)
        input_state = InputState(
            cancel=InputButton(triggered=True, held=True)
        )
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = input_state
        mock.alert = Mock()
        mock.settings = Settings()
        mock.command_cursor = Mock(active=False)
        mock.palette_shifter = Mock(base_colors=(0x000000,))
        mock.selected_member_index = 0
        mock.status_screen = Mock(settings=mock.settings, member_index=3)
        mock.status_screen.update.return_value = True

        status_screen = mock.status_screen
        mock.update()

        status_screen.update.assert_called_once_with(input_state)
        self.assertIs(mock.status_screen, status_screen)
        self.assertIs(
            mock.pending_screen_change,
            GameScreenChange.CLOSE_STATUS,
        )
        for _frame in range(DEFAULT_FADE_FRAME_COUNT):
            mock._update_fade()

        self.assertIsNone(mock.status_screen)
        self.assertTrue(mock.command_cursor.active)
        self.assertEqual(mock.selected_member_index, 3)

    @patch("game.InformationMenuOverlay")
    def test_confirming_info_command_opens_connected_information_screen(
        self,
        information_screen_class: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        input_state = InputState(
            confirm=InputButton(triggered=True, held=True)
        )
        mock.input_reader = Mock(poll=Mock(return_value=input_state))
        mock.alert = Mock()
        mock.command_window = Mock()
        mock.command_cursor = Mock(selected_key="info", active=True)
        mock.party_cursor = None
        mock.settings_cursor = None
        mock.confirmation_cursor = None
        mock.information_screen = None
        mock.palette_shifter = Mock(base_colors=(0x000000,))
        mock.monsters = (Mock(),)
        mock.save_data = SaveData(monster_records={"monster": set()})
        mock.items = {"POTION": Mock()}
        mock.settings = Settings()
        mock.texts = Mock()
        mock.event_messages = Mock()
        mock.event_catalog = Mock(missions=())
        mock.fonts = Mock()
        mock.images = Mock()

        mock.update()

        self.assertIs(
            mock.pending_screen_change,
            GameScreenChange.OPEN_INFO,
        )
        self.assertFalse(mock.command_cursor.active)
        for _frame in range(DEFAULT_FADE_FRAME_COUNT):
            mock._update_fade()

        information_screen_class.assert_called_once_with(
            monsters=mock.monsters,
            monster_records=mock.save_data.monster_records,
            items=mock.items,
            logs=mock.save_data.logs,
            mission_message_ids=(),
            settings=mock.settings,
            texts=mock.texts,
            event_messages=mock.event_messages,
            fonts=mock.fonts,
            images=mock.images,
            on_invalid_action=mock.alert.start,
        )
        self.assertIs(
            mock.information_screen,
            information_screen_class.return_value,
        )
        self.assertIsNone(mock.pending_screen_change)

    def test_cancel_from_information_returns_to_info_menu_command(self) -> None:
        mock = Game.__new__(Game)
        input_state = InputState(cancel=InputButton(triggered=True, held=True))
        mock.input_reader = Mock(poll=Mock(return_value=input_state))
        mock.alert = Mock()
        mock.command_cursor = Mock(active=False)
        mock.palette_shifter = Mock(base_colors=(0x000000,))
        mock.information_screen = Mock()
        mock.information_screen.update.return_value = True

        information_screen = mock.information_screen
        mock.update()

        information_screen.update.assert_called_once_with(input_state)
        self.assertIs(
            mock.pending_screen_change,
            GameScreenChange.CLOSE_INFO,
        )
        for _frame in range(DEFAULT_FADE_FRAME_COUNT):
            mock._update_fade()

        self.assertIsNone(mock.information_screen)
        self.assertTrue(mock.command_cursor.active)

    @patch("game.pyxel.camera")
    @patch("game.pyxel.cls")
    def test_draw_uses_information_screen_while_information_is_active(
        self,
        clear_screen: Mock,
        camera: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.information_screen = Mock()
        mock.alert = Mock(camera_x=0)

        mock.draw()

        clear_screen.assert_called_once_with(0)
        mock.information_screen.draw.assert_called_once_with()
        self.assertEqual(camera.call_args_list, [call(0, 0), call()])

    @patch("game.SaveMenuOverlay")
    def test_confirming_save_command_opens_connected_save_screen(
        self,
        save_screen_class: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        input_state = InputState(
            confirm=InputButton(triggered=True, held=True)
        )
        mock.input_reader = Mock(poll=Mock(return_value=input_state))
        mock.alert = Mock()
        mock.command_window = Mock()
        mock.command_cursor = Mock(selected_key="save", active=True)
        mock.party_cursor = None
        mock.settings_cursor = None
        mock.confirmation_cursor = None
        mock.save_screen = None
        mock.palette_shifter = Mock(base_colors=(0x000000,))
        mock.save_repository = Mock()
        mock.current_save_slot = None
        mock.map_resources = Mock()
        mock.world_map = Mock()
        mock.settings = Settings()
        mock.texts = Mock()
        mock.fonts = Mock()
        mock.faces = object()
        mock.character_face_positions = {"Fiora": Mock()}

        mock.update()

        self.assertIs(
            mock.pending_screen_change,
            GameScreenChange.OPEN_SAVE,
        )
        self.assertFalse(mock.command_cursor.active)
        for _frame in range(DEFAULT_FADE_FRAME_COUNT):
            mock._update_fade()

        save_screen_class.assert_called_once_with(
            summaries=mock.save_repository.summaries.return_value,
            location_text_keys=mock.map_resources.location_text_keys.return_value,
            playthrough_names={},
            current_slot=None,
            settings=mock.settings,
            texts=mock.texts,
            fonts=mock.fonts,
            faces=mock.faces,
            face_positions=mock.character_face_positions,
            palette_shifter=mock.palette_shifter,
            on_save=mock._save_to_slot,
            on_invalid_action=mock.alert.start,
        )
        self.assertIs(mock.save_screen, save_screen_class.return_value)
        self.assertIsNone(mock.pending_screen_change)

    def test_cancel_from_save_returns_to_selected_menu_command(self) -> None:
        mock = Game.__new__(Game)
        input_state = InputState(cancel=InputButton(triggered=True, held=True))
        mock.input_reader = Mock(poll=Mock(return_value=input_state))
        mock.alert = Mock()
        mock.command_cursor = Mock(active=False)
        mock.palette_shifter = Mock(base_colors=(0x000000,))
        mock.save_screen = Mock()
        mock.save_screen.update.return_value = True

        save_screen = mock.save_screen
        mock.update()

        save_screen.update.assert_called_once_with(input_state)
        self.assertIs(
            mock.pending_screen_change,
            GameScreenChange.CLOSE_SAVE,
        )
        for _frame in range(DEFAULT_FADE_FRAME_COUNT):
            mock._update_fade()

        self.assertIsNone(mock.save_screen)
        self.assertTrue(mock.command_cursor.active)

    @patch("game.pyxel.camera")
    @patch("game.pyxel.cls")
    def test_draw_uses_save_screen_while_save_is_active(
        self,
        clear_screen: Mock,
        camera: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.save_screen = Mock()
        mock.alert = Mock(camera_x=0)

        mock.draw()

        clear_screen.assert_called_once_with(0)
        mock.save_screen.draw.assert_called_once_with()
        self.assertEqual(camera.call_args_list, [call(0, 0), call()])

    @patch("game.create_save_document")
    def test_save_slot_writes_current_field_and_all_known_characters(
        self,
        create_document: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.save_data = Mock()
        mock.party = (Mock(),)
        mock.character_states = {"Fiora": mock.party[0], "Cerion": Mock()}
        mock.inventory_system = Mock()
        mock.current_map = Mock(map_id="worldmap")
        mock.field = Mock(
            position=FieldPosition(17, 39),
            facing=Direction.LEFT,
        )
        summary = Mock(slot=3)
        mock.save_repository = Mock()
        mock.save_repository.save.return_value = summary
        mock.current_save_slot = None
        mock.battle_command_memory = BattleCommandMemory(global_command="auto")
        document = {"format_version": 1}
        create_document.return_value = document

        result = mock._save_to_slot(3)

        create_document.assert_called_once_with(
            save_data=mock.save_data,
            active_party=mock.party,
            character_states=mock.character_states,
            inventory=mock.inventory_system,
            map_id="worldmap",
            position=FieldPosition(17, 39),
            facing=Direction.LEFT,
            battle_command_memory=mock.battle_command_memory,
            debug_dungeon=None,
        )
        mock.save_repository.save.assert_called_once_with(3, document)
        self.assertIs(result, summary)
        self.assertEqual(mock.current_save_slot, 3)

    @patch("game.create_save_document")
    def test_autosave_writes_slot_zero_without_changing_manual_slot(
        self, create_document: Mock
    ) -> None:
        mock = Game.__new__(Game)
        mock.save_data = SaveData()
        mock.party = (Mock(),)
        mock.character_states = {"Fiora": mock.party[0]}
        mock.inventory_system = Mock()
        mock.current_map = Mock(map_id="worldmap")
        mock.field = Mock(position=FieldPosition(7, 8), facing=Direction.UP)
        mock.save_repository = Mock()
        mock.current_save_slot = 3
        create_document.return_value = {"format_version": 2}

        mock._auto_save()

        self.assertEqual(create_document.call_args.kwargs["map_id"], "worldmap")
        self.assertEqual(create_document.call_args.kwargs["position"], FieldPosition(7, 8))
        mock.save_repository.save.assert_called_once_with(
            AUTO_SAVE_SLOT, create_document.return_value
        )
        self.assertEqual(mock.current_save_slot, 3)

        mock.save_repository.save.side_effect = SaveSystemError("disk full")
        mock._auto_save()
        self.assertEqual(mock.current_save_slot, 3)

    def test_arrival_autosave_waits_until_hint_flag_is_recorded(self) -> None:
        mock = Game.__new__(Game)
        mock.fade = Mock(
            is_active=True,
            phase=FadePhase.FADING_IN,
            visible_rate=1.0,
            update=Mock(return_value=FadeEvent.FINISHED),
        )
        mock.palette_shifter = Mock(base_colors=(0,))
        mock.fade_bgm = False
        mock.animate_main_windows_with_fade = False
        mock.auto_save_after_fade = True
        mock.event_resume_after_fade = False
        mock.save_data = SaveData()
        saved_flags = []
        mock._show_pending_hint_after_fade = Mock(
            side_effect=lambda: mock.save_data.event_flags.add(
                "hint.shown.first_dungeon_exit"
            )
        )
        mock._auto_save = Mock(
            side_effect=lambda: saved_flags.append(set(mock.save_data.event_flags))
        )

        mock._update_fade()

        self.assertEqual(saved_flags, [{"hint.shown.first_dungeon_exit"}])
        self.assertFalse(mock.auto_save_after_fade)

    @patch("game.FieldRenderer")
    @patch("game.FieldMovement")
    @patch("game.restore_save_document")
    def test_load_slot_stages_validated_state_and_field_before_fade(
        self,
        restore_document: Mock,
        field_movement_class: Mock,
        field_renderer_class: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        document = {"format_version": 1}
        mock.save_repository = Mock()
        mock.save_repository.load.return_value = document
        mock.character_records = (Mock(),)
        mock.items = {"POTION": Mock()}
        mock.skills = {"Two-Handed": Mock()}
        loaded = Mock(
            debug_dungeon=None,
            playthrough=False,
            map_id="worldmap",
            position=FieldPosition(17, 39),
            facing=Direction.LEFT,
        )
        restore_document.return_value = loaded
        target_map = Mock()
        mock.map_resources = Mock()
        mock.map_resources.map.return_value = target_map
        mock._begin_screen_change = Mock()

        result = mock._load_from_slot(4)

        self.assertTrue(result)
        mock.save_repository.load.assert_called_once_with(4)
        restore_document.assert_called_once_with(
            document,
            character_records=mock.character_records,
            items=mock.items,
            skills=mock.skills,
        )
        field_movement_class.assert_called_once_with(
            target_map,
            start=FieldPosition(17, 39),
            facing=Direction.LEFT,
            allow_blocked_start=True,
            event_flags=loaded.save_data.event_flags,
        )
        field_renderer_class.assert_called_once_with(
            target_map,
            screen_width=256,
            screen_height=240,
        )
        self.assertIs(mock.pending_loaded_state, loaded)
        self.assertEqual(mock.pending_load_slot, 4)
        mock._begin_screen_change.assert_called_once_with(
            GameScreenChange.START_GAME
        )

    @patch("game.ShopSystem")
    def test_start_game_commits_loaded_state_at_fade_midpoint(
        self,
        shop_system_class: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        loaded = Mock(debug_dungeon=None)
        loaded.save_data = SaveData(gold=321, monster_level=8)
        mock.save_data = SaveData(monster_level=4)
        mock.encounter_system = EncounterSystem()
        loaded.active_party = (Mock(), Mock())
        loaded.character_states = {"Fiora": loaded.active_party[0]}
        loaded.inventory = InventorySystem({})
        loaded.battle_command_memory = BattleCommandMemory(global_command="escape")
        mock.settings = Settings(in_game_hints_enabled=False)
        mock.screen_brightness = ScreenBrightness()
        mock.palette_shifter = Mock()
        mock.pending_loaded_state = loaded
        mock.pending_loaded_map = Mock(sites=(), bgm_id="dungeon/ruins")
        mock.pending_loaded_field = Mock()
        mock.pending_loaded_renderer = Mock()
        mock.pending_load_slot = 4
        mock.shops = (Mock(),)
        mock._build_main_windows = Mock()
        mock._refresh_site_name_label = Mock()
        mock._start_field_event = Mock()
        mock.bgm = Mock()
        mock.start_screen = Mock()
        mock.showing_field = False

        mock._apply_start_game()

        self.assertIs(mock.save_data, loaded.save_data)
        self.assertEqual(mock.encounter_system.dynamic_monster_level(mock.save_data), 8)
        self.assertIs(mock.party, loaded.active_party)
        self.assertIs(mock.character_states, loaded.character_states)
        self.assertIs(mock.inventory_system, loaded.inventory)
        self.assertIs(mock.battle_command_memory, loaded.battle_command_memory)
        self.assertEqual(mock.current_save_slot, 4)
        shop_system_class.assert_called_once_with(
            shops=mock.shops,
            inventory=loaded.inventory,
            party=loaded.active_party,
            save_data=loaded.save_data,
        )
        mock._build_main_windows.assert_called_once_with(animate=False)
        self.assertIsNone(mock.start_screen)
        self.assertTrue(mock.showing_field)
        mock.bgm.play.assert_called_once_with("dungeon/ruins")
        mock._start_field_event.assert_not_called()
        self.assertEqual(mock.screen_brightness.rate, 1.0)
        mock.palette_shifter.set_brightness.assert_not_called()

        mock.pending_loaded_state = loaded
        mock.pending_loaded_map = mock.current_map
        mock.pending_loaded_field = mock.field
        mock.pending_loaded_renderer = mock.field_renderer
        mock.pending_load_slot = AUTO_SAVE_SLOT
        mock._apply_start_game()

        self.assertIsNone(mock.current_save_slot)

    @patch("game.ShopSystem")
    @patch("game.HintOverlay")
    def test_loaded_game_creates_mission_hint_when_enabled(
        self, hint_class: Mock, _shop_class: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.settings = Settings()
        mock.texts = Mock()
        mock.fonts = Mock()
        mock.pending_loaded_state = Mock(
            debug_dungeon=None,
            save_data=SaveData(), active_party=(), character_states={},
            inventory=InventorySystem({}),
        )
        mock.pending_loaded_map = Mock(sites=(), bgm_id="da3-field")
        mock.pending_loaded_field = Mock()
        mock.pending_loaded_renderer = Mock()
        mock.pending_load_slot = 1
        mock.shops = ()
        mock._build_main_windows = Mock()
        mock._refresh_site_name_label = Mock()
        mock._reset_field_actors = Mock()
        mock.bgm = Mock()

        mock._apply_start_game()

        hint_class.assert_called_once_with(
            text_key="hint.load.mission", settings=mock.settings,
            texts=mock.texts, fonts=mock.fonts,
        )
        self.assertIs(mock.hint_overlay, hint_class.return_value)
        self.assertTrue(mock._load_mission_hint_shown_this_launch)

    @patch("game.ShopSystem")
    @patch("game.HintOverlay")
    def test_loaded_game_does_not_repeat_mission_hint_in_same_launch(
        self, hint_class: Mock, _shop_class: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.settings = Settings()
        mock._load_mission_hint_shown_this_launch = True
        mock.pending_loaded_state = Mock(
            debug_dungeon=None,
            save_data=SaveData(), active_party=(), character_states={},
            inventory=InventorySystem({}),
        )
        mock.pending_loaded_map = Mock(sites=(), bgm_id="da3-field")
        mock.pending_loaded_field = Mock()
        mock.pending_loaded_renderer = Mock()
        mock.pending_load_slot = 2
        mock.shops = ()
        mock._build_main_windows = Mock()
        mock._refresh_site_name_label = Mock()
        mock._reset_field_actors = Mock()
        mock.bgm = Mock()

        mock._apply_start_game()

        hint_class.assert_not_called()
        self.assertTrue(mock._load_mission_hint_shown_this_launch)

    def test_hint_consumes_input_and_finishes_without_updating_field(self) -> None:
        mock = Game.__new__(Game)
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(navigation=Direction.RIGHT)
        mock._update_game_menu = Mock(return_value=False)
        mock._update_field_menu_guide = Mock()
        mock.alert = Mock()
        mock._update_fade = Mock(return_value=False)
        mock.hint_overlay = Mock()
        mock.hint_overlay.update.return_value = False
        mock._update_field = Mock()

        mock.update()

        mock._update_field.assert_not_called()
        mock.hint_overlay.update.return_value = True
        mock.update()
        self.assertIsNone(mock.hint_overlay)
        mock._update_field.assert_not_called()

    @patch("game.HintOverlay")
    def test_progression_hint_is_recorded_once_only_after_it_is_shown(
        self,
        hint_class: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.settings = Settings(in_game_hints_enabled=False)
        mock.save_data = SaveData()
        mock.texts = Mock()
        mock.fonts = Mock()
        mock.hint_overlay = None

        self.assertFalse(mock._show_hint_once(FIRST_BATTLE_HINT_ID))
        self.assertEqual(mock.save_data.event_flags, set())

        mock.settings = mock.settings.with_in_game_hints_enabled(True)
        self.assertTrue(mock._show_hint_once(FIRST_BATTLE_HINT_ID))
        self.assertIn("hint.shown.first_battle", mock.save_data.event_flags)
        hint_class.assert_called_once_with(
            text_key="hint.first_battle",
            settings=mock.settings,
            texts=mock.texts,
            fonts=mock.fonts,
        )

        mock.hint_overlay = None
        self.assertFalse(mock._show_hint_once(FIRST_BATTLE_HINT_ID))
        hint_class.assert_called_once()

    def test_pending_field_hint_opens_after_fade(self) -> None:
        mock = Game.__new__(Game)
        mock.pending_hints_after_fade = [FIRST_DUNGEON_EXIT_HINT_ID]
        mock._show_hint_once = Mock()

        mock._show_pending_hint_after_fade()

        self.assertEqual(mock.pending_hints_after_fade, [])
        mock._show_hint_once.assert_called_once_with(FIRST_DUNGEON_EXIT_HINT_ID)

    @patch("game.FieldRenderer")
    @patch("game.FieldMovement")
    def test_world_map_entry_queues_hint_for_exits_from_town_and_dungeon(
        self, _movement: Mock, _renderer: Mock,
    ) -> None:
        for source_profile, target_profile, expected in (
            ("town", "world", [FIRST_WORLD_MAP_HINT_ID]),
            ("dungeon", "world", [FIRST_WORLD_MAP_HINT_ID, FIRST_DUNGEON_EXIT_HINT_ID]),
            ("world", "world", []),
            ("world", "town", []),
            ("town", "town", []),
        ):
            with self.subTest(source=source_profile, target=target_profile):
                mock = Game.__new__(Game)
                mock.current_map = Mock(map_id="source", profile=source_profile)
                target = Mock(
                    map_id="target", profile=target_profile, sites=(), bgm_id="da3-field",
                )
                mock.world_map = target if target_profile == "world" else Mock()
                mock.pending_target_map = target
                mock.pending_target_arrival = MapArrivalPoint(
                    "entry", MapCell(7, 8), "down", False, None,
                )
                mock.pending_site = Mock()
                mock.party = ()
                mock.save_data = SaveData()
                mock.travel_system = Mock()
                mock.bgm = Mock()
                mock._reset_field_actors = Mock()
                mock._reset_field_fade = Mock()
                mock._refresh_site_name_label = Mock()
                mock.pending_hints_after_fade = []

                mock._apply_pending_site_change()

                self.assertEqual(mock.pending_hints_after_fade, expected)
                self.assertIsNone(getattr(mock, "hint_overlay", None))
                self.assertEqual(mock.save_data.event_flags, set())

    @patch("game.HintOverlay")
    def test_world_map_and_dungeon_exit_hints_open_in_order_and_save_each_flag(
        self, hint_class: Mock,
    ) -> None:
        first_hint = Mock(update=Mock(return_value=True))
        second_hint = Mock()
        hint_class.side_effect = (first_hint, second_hint)
        mock = Game.__new__(Game)
        mock.settings = Settings()
        mock.save_data = SaveData()
        mock.texts = Mock()
        mock.fonts = Mock()
        mock.hint_overlay = None
        mock._queue_hint_after_fade(FIRST_WORLD_MAP_HINT_ID)
        mock._queue_hint_after_fade(FIRST_DUNGEON_EXIT_HINT_ID)
        mock.fade = Mock(
            is_active=True, phase=FadePhase.FADING_IN, visible_rate=1.0,
            update=Mock(return_value=FadeEvent.FINISHED),
        )
        mock.palette_shifter = Mock(base_colors=(0,))
        mock.fade_bgm = False
        mock.animate_main_windows_with_fade = False
        mock.auto_save_after_fade = True
        mock.event_resume_after_fade = False
        saved_flags = []
        mock._auto_save = Mock(
            side_effect=lambda: saved_flags.append(set(mock.save_data.event_flags))
        )

        mock._update_fade()

        self.assertIs(mock.hint_overlay, first_hint)
        self.assertEqual(saved_flags, [{"hint.shown.first_world_map"}])
        mock.fade.is_active = False
        mock.input_reader = Mock(poll=Mock(return_value=InputState()))
        mock._update_game_menu = Mock(return_value=False)
        mock._update_field_menu_guide = Mock()
        mock.alert = Mock()
        mock._update_field = Mock()

        mock.update()

        self.assertIs(mock.hint_overlay, second_hint)
        mock._update_field.assert_not_called()
        self.assertEqual(mock.pending_hints_after_fade, [])
        self.assertEqual(saved_flags[-1], {
            "hint.shown.first_world_map", "hint.shown.first_dungeon_exit",
        })
        self.assertEqual(
            [entry.kwargs["text_key"] for entry in hint_class.call_args_list],
            ["hint.first_world_map", "hint.first_dungeon_exit"],
        )

    @patch("game.HintOverlay")
    def test_queued_world_map_hint_respects_disabled_and_previously_shown_states(
        self, hint_class: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.settings = Settings(in_game_hints_enabled=False)
        mock.save_data = SaveData()
        mock.texts = Mock()
        mock.fonts = Mock()
        mock._queue_hint_after_fade(FIRST_WORLD_MAP_HINT_ID)
        self.assertFalse(mock._show_pending_hint_after_fade())
        hint_class.assert_not_called()
        self.assertEqual(mock.save_data.event_flags, set())

        mock.settings = Settings()
        mock._queue_hint_after_fade(FIRST_WORLD_MAP_HINT_ID)
        self.assertTrue(mock._show_pending_hint_after_fade())
        self.assertIn("hint.shown.first_world_map", mock.save_data.event_flags)
        mock.hint_overlay = None
        mock._queue_hint_after_fade(FIRST_WORLD_MAP_HINT_ID)
        mock._queue_hint_after_fade(FIRST_DUNGEON_EXIT_HINT_ID)
        self.assertTrue(mock._show_pending_hint_after_fade())
        self.assertEqual(hint_class.call_count, 2)
        self.assertEqual(hint_class.call_args.kwargs["text_key"], "hint.first_dungeon_exit")

    def test_result_phase_requests_the_first_result_hint(self) -> None:
        mock = Game.__new__(Game)
        mock.battle_scene = Mock(phase=BattlePhase.RESULT, result=None)
        mock.pending_first_party_turn_hint = False
        mock._show_hint_once = Mock()
        mock._begin_battle_return = Mock()

        self.assertTrue(mock._update_battle_scene(InputState()))

        mock.battle_scene.update.assert_called_once_with(InputState())
        mock._show_hint_once.assert_called_once_with(FIRST_RESULT_HINT_ID)
        mock._begin_battle_return.assert_not_called()

    def test_first_battle_hint_waits_for_an_open_party_command_window(self) -> None:
        mock = Game.__new__(Game)
        mock.battle_scene = Mock(phase=BattlePhase.ENTRANCE, result=None)
        mock.battle_scene.is_party_command_ready = False
        mock.pending_first_party_turn_hint = True
        mock._show_hint_once = Mock()

        self.assertTrue(mock._update_battle_scene(InputState()))
        mock._show_hint_once.assert_not_called()

        mock.battle_scene.is_party_command_ready = True
        self.assertTrue(mock._update_battle_scene(InputState()))
        mock._show_hint_once.assert_called_once_with(FIRST_BATTLE_HINT_ID)
        self.assertFalse(mock.pending_first_party_turn_hint)

    def test_dungeon_exit_queues_hint_for_completed_fade(self) -> None:
        mock = Game.__new__(Game)
        mock.current_map = Mock(profile="dungeon")
        mock.world_map = Mock(profile="world")
        mock.pending_target_map = mock.world_map
        mock.pending_site = Mock()
        mock._apply_pending_map_destination = Mock()
        mock._queue_hint_after_fade = Mock()

        mock._apply_pending_site_change()

        mock._queue_hint_after_fade.assert_called_once_with(
            FIRST_DUNGEON_EXIT_HINT_ID
        )

    def test_defeat_hint_opens_after_return_fade_finishes(self) -> None:
        mock = Game.__new__(Game)
        mock.battle_return_fade = Mock(
            visible_rate=1.0,
            update=Mock(return_value=FadeEvent.FINISHED),
        )
        mock.battle_return_result = BattleResult.DEFEAT
        mock.palette_shifter = Mock(base_colors=(0,))
        mock.bgm = Mock()
        mock._show_hint_once = Mock()

        mock._update_battle_return(InputState())

        self.assertIsNone(mock.battle_return_fade)
        mock._show_hint_once.assert_called_once_with(
            FIRST_DEFEAT_RESTART_HINT_ID
        )

    def test_start_game_starts_prologue_only_for_new_game(self) -> None:
        mock = Game.__new__(Game)
        calls = []
        mock.settings = Settings()
        mock.screen_brightness = ScreenBrightness()
        mock.palette_shifter = Mock()
        mock.battle_command_memory = BattleCommandMemory(global_command="auto")
        mock.pending_loaded_state = None
        mock.pending_loaded_map = None
        mock.pending_loaded_field = None
        mock.pending_loaded_renderer = None
        mock.pending_load_slot = None
        mock.start_screen = Mock()
        mock.showing_field = False
        mock.current_map = Mock(bgm_id="da3-town")
        mock._refresh_site_name_label = Mock()
        mock.bgm = Mock()
        mock._start_field_event = Mock()
        mock.bgm.play.side_effect = lambda _bgm_id: calls.append("bgm")
        mock._start_field_event.side_effect = lambda _event_id: calls.append(
            "event"
        )

        def apply_brightness(rate: float) -> None:
            self.assertEqual(rate, 0.0)
            self.assertFalse(mock.showing_field)
            calls.append("brightness")

        mock.palette_shifter.set_brightness.side_effect = apply_brightness

        mock._apply_start_game()

        self.assertIsNone(mock.start_screen)
        self.assertTrue(mock.showing_field)
        self.assertEqual(mock.screen_brightness.rate, 0.0)
        self.assertFalse(mock.screen_brightness.is_active)
        mock.palette_shifter.set_brightness.assert_called_once_with(0.0)
        mock.bgm.play.assert_called_once_with("da3-town")
        mock._start_field_event.assert_called_once_with("fairy_village.prologue")
        self.assertEqual(mock.battle_command_memory, BattleCommandMemory())
        self.assertEqual(calls, ["brightness", "bgm", "event"])

    def test_fade_blocks_screen_input_and_restores_palette(self) -> None:
        mock = Game.__new__(Game)
        mock.alert = Mock()
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState()
        mock.palette_shifter = Mock(base_colors=(0x000000,))
        mock.fade = FadeThroughBlack()
        mock.fade.start()
        mock.pending_screen_change = GameScreenChange.OPEN_ITEM
        mock._apply_pending_screen_change = Mock()
        mock.item_screen = Mock()

        for _frame in range(DEFAULT_FADE_FRAME_COUNT * 2):
            mock.update()

        mock.item_screen.update.assert_not_called()
        mock._apply_pending_screen_change.assert_called_once_with()
        self.assertFalse(mock.fade.is_active)
        self.assertEqual(
            mock.palette_shifter.set_global_mix.call_args.kwargs,
            {"base_rate": 1.0, "target_color": 0x000000},
        )

    def test_field_change_restores_bgm_at_fade_midpoint(self) -> None:
        for change in (
            GameScreenChange.CHANGE_MAP,
            GameScreenChange.TELEPORT,
            GameScreenChange.START_GAME,
        ):
            with self.subTest(change=change):
                frame_count = (
                    SITE_MAP_FADE_FRAME_COUNT
                    if change is not GameScreenChange.START_GAME
                    else DEFAULT_FADE_FRAME_COUNT
                )
                mock = Game.__new__(Game)
                mock.fade = FadeThroughBlack(frame_count)
                mock.pending_screen_change = None
                mock.pending_target_map = Mock(bgm_id="destination")
                mock.bgm = Mock()
                mock.bgm.current_id = "source"
                mock.palette_shifter = Mock(base_colors=(0x000000,))
                mock._apply_pending_screen_change = Mock(
                    side_effect=lambda: mock.bgm.play("destination")
                )

                mock._begin_screen_change(change)
                for _frame in range(frame_count):
                    mock._update_fade()

                self.assertEqual(
                    [call.args[0] for call in mock.bgm.set_fade_rate.call_args_list],
                    [1.0 - frame / frame_count for frame in range(1, frame_count + 1)]
                    + [1.0],
                )
                self.assertEqual(
                    mock.bgm.mock_calls[-2:],
                    [call.play("destination"), call.set_fade_rate(1.0)],
                )
                mock._apply_pending_screen_change.assert_called_once_with()
                self.assertFalse(mock.fade_bgm)

                for _frame in range(frame_count):
                    mock._update_fade()

                self.assertFalse(mock.fade.is_active)
                self.assertEqual(
                    mock.bgm.set_fade_rate.call_count,
                    frame_count + 1,
                )

    @patch("game.FieldRenderer")
    @patch("game.FieldMovement")
    def test_same_bgm_map_change_keeps_playback_untouched(
        self,
        field_movement_class: Mock,
        field_renderer_class: Mock,
    ) -> None:
        for change in (
            GameScreenChange.CHANGE_MAP,
            GameScreenChange.TELEPORT,
        ):
            with self.subTest(change=change):
                target_map = Mock(map_id="destination", bgm_id="shared", sites=())
                arrival = MapArrivalPoint(
                    "entrance", MapCell(1, 2), "down", False, None,
                )
                mock = Game.__new__(Game)
                mock.fade = FadeThroughBlack(SITE_MAP_FADE_FRAME_COUNT)
                mock.pending_screen_change = None
                mock.pending_target_map = target_map
                mock.pending_target_arrival = arrival
                mock.current_map = Mock(map_id="source", bgm_id="shared")
                mock.save_data = SaveData()
                mock.world_map = object()
                mock.party = ()
                mock.bgm = Mock(current_id="shared")
                mock.palette_shifter = Mock(base_colors=(0x000000,))
                mock._reset_field_actors = Mock()
                mock._reset_field_fade = Mock()
                mock._refresh_site_name_label = Mock()
                mock._apply_pending_screen_change = Mock(
                    side_effect=mock._apply_pending_map_destination
                )

                mock._begin_screen_change(change)
                for _frame in range(SITE_MAP_FADE_FRAME_COUNT * 2):
                    mock._update_fade()

                self.assertIs(mock.current_map, target_map)
                mock.bgm.play.assert_not_called()
                mock.bgm.set_fade_rate.assert_not_called()
                self.assertFalse(mock.fade_bgm)

    def test_menu_change_does_not_fade_bgm(self) -> None:
        mock = Game.__new__(Game)
        mock.fade = FadeThroughBlack()
        mock.pending_screen_change = None
        mock.bgm = Mock()
        mock.command_cursor = Mock()
        mock.palette_shifter = Mock(base_colors=(0x000000,))
        mock._apply_pending_screen_change = Mock()

        mock._begin_screen_change(GameScreenChange.SHOW_MENU)
        mock._update_fade()

        mock.bgm.set_fade_rate.assert_not_called()

    def test_status_return_rebuilds_changed_language_without_window_animation(
        self,
    ) -> None:
        mock = Game.__new__(Game)
        mock.settings = Settings()
        changed_settings = Settings(language=Language.ENGLISH)
        mock.status_screen = Mock(settings=changed_settings, member_index=2)
        mock._build_main_windows = Mock()

        mock._finish_status()

        self.assertEqual(mock.settings, changed_settings)
        self.assertEqual(mock.selected_member_index, 2)
        self.assertIsNone(mock.status_screen)
        mock._build_main_windows.assert_called_once_with(
            selected_command="status",
            animate=False,
        )

    @patch("game.pyxel.camera")
    @patch("game.pyxel.cls")
    def test_draw_uses_status_screen_while_status_is_active(
        self,
        clear_screen: Mock,
        camera: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.status_screen = Mock()
        mock.alert = Mock(camera_x=0)

        mock.draw()

        clear_screen.assert_called_once_with(0)
        mock.status_screen.draw.assert_called_once_with()
        self.assertEqual(camera.call_args_list, [call(0, 0), call()])

    @patch("game.SpellMenuOverlay")
    def test_confirming_spell_command_opens_connected_spell_screen(
        self,
        spell_screen_class: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        input_state = InputState(
            confirm=InputButton(triggered=True, held=True)
        )
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = input_state
        mock.alert = Mock()
        mock.command_window = Mock()
        mock.command_cursor = Mock(selected_key="spell", active=True)
        mock.party = (Mock(),)
        mock.spells = {"FIRE1": Mock()}
        mock.save_data = SaveData(event_flags={PARTY_MAGIC_BOOSTED, MYSTIC_ULTIMATE_UNSEALED})
        mock.settings = Settings()
        mock.texts = Mock()
        mock.fonts = Mock()
        mock.faces = object()
        mock.palette_shifter = Mock(base_colors=(0x000000,))
        mock.selected_member_index = 2
        mock.party_cursor = None
        mock.settings_cursor = None
        mock.confirmation_cursor = None
        mock.spell_screen = None
        mock._teleport_targets = Mock(return_value=())

        mock.update()

        spell_screen_class.assert_not_called()
        self.assertIs(
            mock.pending_screen_change,
            GameScreenChange.OPEN_SPELL,
        )
        self.assertTrue(mock.fade.is_active)
        self.assertFalse(mock.command_cursor.active)
        for _frame in range(DEFAULT_FADE_FRAME_COUNT):
            mock._update_fade()

        spell_screen_class.assert_called_once_with(
            party=mock.party,
            spells=mock.spells,
            event_spell_keys=frozenset({"DISTORTION"}),
            party_magic_boosted=True,
            settings=mock.settings,
            texts=mock.texts,
            fonts=mock.fonts,
            faces=mock.faces,
            palette_shifter=mock.palette_shifter,
            member_index=2,
            on_field_fade=mock._activate_field_fade,
            teleport_targets=(),
            teleport_world_map=None,
            on_field_teleport=mock._start_field_teleport,
            on_invalid_action=mock.alert.start,
            on_spell_level_up=mock._play_field_level_up_jingle,
            proficiency_level_limit=None,
        )
        self.assertIs(mock.spell_screen, spell_screen_class.return_value)
        self.assertIsNone(mock.pending_screen_change)
        mock.command_window.update.assert_not_called()

    def test_field_level_up_jingle_resumes_current_map_bgm(self) -> None:
        mock = Game.__new__(Game)
        mock.bgm = Mock()
        mock.current_map = Mock(bgm_id="field-theme")

        mock._play_field_level_up_jingle()

        mock.bgm.play_once_then.assert_called_once_with(
            ANY, "field-theme", restart=False,
        )

    @patch("game.SpellMenuOverlay")
    def test_first_spell_screen_in_menu_uses_automatic_caster_selection(
        self,
        spell_screen_class: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.alert = Mock()
        mock.command_cursor = Mock(active=True)
        mock.party = (Mock(), Mock())
        mock.spells = {"HEALING1": Mock()}
        mock.save_data = SaveData()
        mock.settings = Settings()
        mock.texts = Mock()
        mock.fonts = Mock()
        mock.faces = object()
        mock.palette_shifter = Mock()
        mock.selected_member_index = 0
        mock.menu_member_selected = False
        mock._teleport_targets = Mock(return_value=())
        spell_screen_class.return_value.member_index = 1

        mock._start_spell()

        self.assertEqual(
            spell_screen_class.call_args.kwargs["member_index"],
            None,
        )
        self.assertEqual(mock.selected_member_index, 1)
        self.assertTrue(mock.menu_member_selected)

    def test_cancel_from_spell_returns_to_selected_menu_command(self) -> None:
        mock = Game.__new__(Game)
        input_state = InputState(
            cancel=InputButton(triggered=True, held=True)
        )
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = input_state
        mock.alert = Mock()
        mock.command_cursor = Mock(active=False)
        mock.palette_shifter = Mock(base_colors=(0x000000,))
        mock.selected_member_index = 0
        mock.spell_screen = Mock(member_index=2)
        mock.spell_screen.update.return_value = True
        mock._refresh_party_window_texts = Mock()

        spell_screen = mock.spell_screen
        mock.update()

        spell_screen.update.assert_called_once_with(input_state)
        self.assertIs(mock.spell_screen, spell_screen)
        self.assertIs(
            mock.pending_screen_change,
            GameScreenChange.CLOSE_SPELL,
        )
        for _frame in range(DEFAULT_FADE_FRAME_COUNT):
            mock._update_fade()

        self.assertIsNone(mock.spell_screen)
        self.assertTrue(mock.command_cursor.active)
        self.assertEqual(mock.selected_member_index, 2)
        mock._refresh_party_window_texts.assert_called_once_with()

    @patch("game.pyxel.camera")
    @patch("game.pyxel.cls")
    def test_draw_uses_spell_screen_while_spell_is_active(
        self,
        clear_screen: Mock,
        camera: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.spell_screen = Mock()
        mock.alert = Mock(camera_x=0)

        mock.draw()

        clear_screen.assert_called_once_with(0)
        mock.spell_screen.draw.assert_called_once_with()
        self.assertEqual(camera.call_args_list, [call(0, 0), call()])

    def test_field_confirm_has_no_temporary_shop_action(self) -> None:
        mock = Game.__new__(Game)
        mock.alert = Mock()
        mock.input_reader = Mock(
            poll=Mock(
                return_value=InputState(confirm=InputButton(triggered=True))
            )
        )
        mock.fade = FadeThroughBlack()
        mock.shop_screen = None
        mock.showing_field = True
        mock.field = Mock()
        mock._handle_arrived_site = Mock()
        mock._refresh_site_name_label = Mock()

        mock.update()

        mock.field.update.assert_called_once_with(None)
        mock._handle_arrived_site.assert_called_once_with()
        mock._refresh_site_name_label.assert_called_once_with()

    def test_debug_shop_targets_follow_loaded_shop_order(self) -> None:
        mock = Game.__new__(Game)
        mock.shops = (
            Mock(key="FAIRY_HAMLET_ITEMS"),
            Mock(key="SILVALIA_ARMORY"),
        )

        self.assertEqual(
            mock._debug_shop_targets(),
            (
                DebugShopTarget("FAIRY_HAMLET_ITEMS", "FAIRY_HAMLET_ITEMS"),
                DebugShopTarget("SILVALIA_ARMORY", "SILVALIA_ARMORY"),
            ),
        )

    def test_debug_encounter_stages_generated_battle_and_closes_menu(self) -> None:
        from scenes.battle import BattleEncounter
        from resources.maps import MapRandomEncounter
        mock = Game.__new__(Game)
        settings = MapRandomEncounter(9, "high", "yin", True, True, True, True)
        encounter = BattleEncounter(("SLIME",), surprise_enabled=True)
        mock._create_random_battle_encounter = Mock(return_value=encounter)
        mock._finish_debug_menu = Mock()
        mock._begin_random_encounter = Mock()
        mock.showing_field = False
        self.assertTrue(mock._start_debug_encounter(settings))
        mock._create_random_battle_encounter.assert_called_once_with(settings)
        mock._finish_debug_menu.assert_called_once_with(resume_settings=False)
        self.assertIs(mock.pending_debug_battle_encounter, encounter)
        self.assertTrue(mock.showing_field)
        mock._begin_random_encounter.assert_called_once_with()

    def test_debug_encounter_uses_requested_settings_and_dynamic_level(self) -> None:
        from resources.maps import MapRandomEncounter
        for danger, map_danger in (("low", "high"), ("high", "low")):
            with self.subTest(danger=danger, map_danger=map_danger):
                mock = Game.__new__(Game)
                mock.current_map = SimpleNamespace(
                    random_encounter=MapRandomEncounter(
                        1, map_danger, "neutral", False, False, False, True,
                        escape_disabled=map_danger == "high",
                    ),
                )
                mock.monsters = (Mock(),)
                mock.party = (Mock(is_alive=True),) * 3
                mock.debug_screen = None
                mock.encounter_system = Mock()
                mock.save_data = SaveData(monster_level=3)
                mock.encounter_system.dynamic_monster_level.return_value = 3
                mock.encounter_system.generate_formation.return_value = EncounterFormation(("SLIME",))
                settings = MapRandomEncounter(
                    "dynamic", danger, "yin", True, False, True, False,
                    escape_disabled=danger == "high",
                )

                result = mock._create_random_battle_encounter(settings)

                mock.encounter_system.dynamic_monster_level.assert_called_once_with(mock.save_data)
                mock.encounter_system.generate_formation.assert_called_once_with(
                    mock.monsters, settings, monster_level=3, living_member_count=3,
                )
                self.assertEqual(result.monster_keys, ("SLIME",))
                self.assertEqual(result.surprise_enabled, danger == "high")
                self.assertEqual(result.escape_command_enabled, danger != "high")
                self.assertEqual(
                    mock._create_random_battle_encounter().escape_command_enabled,
                    map_danger != "high",
                )

    def test_random_encounter_counts_only_living_non_reserve_members(self) -> None:
        settings = MapRandomEncounter(3, "high", "neutral", True, True, True, True)
        for debug in (False, True):
            for living_count in range(6):
                with self.subTest(debug=debug, living_count=living_count):
                    game = Game.__new__(Game)
                    party = tuple(
                        Mock(is_alive=index < living_count, paralyzed=True)
                        for index in range(5)
                    ) + (Mock(is_alive=True),)
                    game.party = (Mock(is_alive=True),) if debug else party
                    game.debug_screen = SimpleNamespace(party=party) if debug else None
                    game.current_map = SimpleNamespace(random_encounter=settings)
                    game.monsters = (Mock(),)
                    game.encounter_system = Mock()
                    game.encounter_system.generate_formation.return_value = EncounterFormation(("SLIME",))

                    game._create_random_battle_encounter(settings if debug else None)

                    game.encounter_system.generate_formation.assert_called_once_with(
                        game.monsters, settings, monster_level=3,
                        living_member_count=living_count,
                    )

    def test_debug_monster_level_applies_only_to_dynamic_encounters(self) -> None:
        game = Game.__new__(Game)
        game.encounter_system = EncounterSystem()
        game.save_data = SaveData(monster_level=9)
        game.encounter_system.generate_formation = Mock(
            return_value=EncounterFormation(("SLIME",)),
        )
        game.monsters = (Mock(),)
        game.party = (Mock(is_alive=True),) * 3
        game.debug_screen = None
        for level, expected in (("dynamic", 9), (1, 1), (4, 4)):
            with self.subTest(level=level):
                settings = MapRandomEncounter(level, "low", "neutral", False, False, False, True)
                game.current_map = SimpleNamespace(random_encounter=settings)
                for requested in (None, settings):
                    game._create_random_battle_encounter(requested)
                    self.assertEqual(
                        game.encounter_system.generate_formation.call_args.kwargs["monster_level"],
                        expected,
                    )

    def test_debug_encounter_transition_uses_prepared_formation(self) -> None:
        from scenes.battle import BattleEncounter
        mock = Game.__new__(Game)
        encounter = BattleEncounter(("SLIME",), surprise_enabled=True)
        mock.pending_debug_battle_encounter = encounter
        mock.encounter_transition = Mock(is_finished=True)
        mock.palette_shifter = Mock()
        mock._build_battle_scene = Mock()
        mock._create_random_battle_encounter = Mock()
        mock._update_encounter_transition()
        mock._build_battle_scene.assert_called_once_with(encounter)
        mock._create_random_battle_encounter.assert_not_called()
        self.assertIsNone(mock.pending_debug_battle_encounter)
        self.assertIsNone(mock.encounter_transition)

    def test_debug_encounter_empty_pool_keeps_menu_open(self) -> None:
        from systems.encounter import EncounterGenerationError
        mock = Game.__new__(Game)
        mock._create_random_battle_encounter = Mock(side_effect=EncounterGenerationError())
        mock._finish_debug_menu = Mock()
        mock._begin_random_encounter = Mock()
        self.assertFalse(mock._start_debug_encounter(Mock()))
        mock._finish_debug_menu.assert_not_called()
        mock._begin_random_encounter.assert_not_called()

    def test_debug_shop_stages_selected_shop_for_fade_transition(self) -> None:
        mock = Game.__new__(Game)
        selected_shop = Mock(key="TEST_SHOP")
        member = Mock()
        member.definition.key = "Fiora"
        mock.debug_screen = Mock(
            party=(member,),
            editor=Mock(character_states={"Fiora": member}, shared_experience=42),
        )
        mock.save_data = SaveData()
        mock.party = ()
        mock.character_states = {}
        mock._force_reserve_front = Mock()
        mock.selected_member_index = 5
        mock.fade = FadeThroughBlack()
        mock.pending_screen_change = None
        mock.shops = (selected_shop,)

        result = mock._start_debug_shop("TEST_SHOP")

        self.assertTrue(result)
        self.assertIs(mock.pending_shop, selected_shop)
        self.assertTrue(mock.shop_return_to_debug)
        self.assertIs(mock.pending_screen_change, GameScreenChange.OPEN_SHOP)
        self.assertEqual(mock.party, (member,))
        self.assertIs(mock.character_states["Fiora"], member)
        self.assertEqual(mock.save_data.experience, 42)
        self.assertEqual(mock.selected_member_index, 0)

    def test_closing_debug_shop_returns_to_debug_shop_list(self) -> None:
        mock = Game.__new__(Game)
        mock.pending_screen_change = GameScreenChange.CLOSE_SHOP
        mock.shop_return_to_debug = True
        mock.debug_screen = Mock()
        mock._finish_shop = Mock()
        mock.showing_field = False

        mock._apply_pending_screen_change()

        mock._finish_shop.assert_called_once_with()
        self.assertIsNotNone(mock.debug_screen)
        self.assertFalse(mock.showing_field)
        self.assertFalse(mock.shop_return_to_debug)
        self.assertIsNone(mock.pending_screen_change)

    @patch("game.play_se")
    @patch("game.WindowCursor")
    def test_selecting_fiora_and_reserve_swaps_their_order(
        self,
        window_cursor: Mock,
        play_se: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.party_window = Mock()
        mock.party_cursor = Mock(selected_key=0)
        mock.party = tuple(
            Mock(
                key=key,
                hp=10,
                paralyzed=False,
                is_front_row=True,
                formation_row=FormationRow.FRONT,
            )
            for key in ("Fiora", "b", "c", "d", "e", "reserve")
        )
        mock.sort_source_index = None
        mock.sort_source_cursor = None
        mock.alert = Mock()
        mock._refresh_party_window_texts = Mock()

        mock._confirm_sort_member()
        play_se.assert_not_called()
        mock.party_cursor.selected_key = 5
        mock._confirm_sort_member()

        play_se.assert_called_once_with(EQUIP_SE_ID)
        self.assertEqual(
            [member.key for member in mock.party],
            ["reserve", "b", "c", "d", "e", "Fiora"],
        )
        self.assertIsNone(mock.sort_source_index)
        self.assertIsNone(mock.sort_source_cursor)
        mock._refresh_party_window_texts.assert_called_once_with()
        window_cursor.assert_called_once_with(
            mock.party_window,
            (mock._sort_source_target(0),),
            active=False,
            draw_shadow=False,
        )
        self.assertEqual(
            mock._sort_source_target(0).x,
            PARTY_CURSOR_X + SORT_SOURCE_CURSOR_X_OFFSET,
        )

    @patch("game.play_se")
    @patch("game.WindowCursor")
    def test_selecting_same_member_changes_formation_row(
        self,
        _window_cursor: Mock,
        play_se: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.party_window = Mock()
        mock.party_cursor = Mock(selected_key=0)
        front = Mock(
            hp=10,
            paralyzed=False,
            is_front_row=True,
            formation_row=FormationRow.FRONT,
        )
        other_front = Mock(
            hp=10,
            paralyzed=False,
            is_front_row=True,
            formation_row=FormationRow.FRONT,
        )
        mock.party = (front, other_front)
        mock.sort_source_index = None
        mock.sort_source_cursor = None
        mock.alert = Mock()

        mock._confirm_sort_member()
        mock._confirm_sort_member()

        self.assertIs(front.formation_row, FormationRow.BACK)
        play_se.assert_called_once_with(EQUIP_SE_ID)
        self.assertIsNone(mock.sort_source_index)

    @patch("game.play_se")
    @patch("game.WindowCursor")
    def test_reserve_is_forced_front_across_two_swaps(
        self,
        _window_cursor: Mock,
        play_se: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.party_window = Mock()
        mock.party_cursor = Mock()
        front = Mock(
            key="front",
            hp=10,
            paralyzed=False,
            is_front_row=True,
            formation_row=FormationRow.FRONT,
        )
        back_members = tuple(
            Mock(
                key=f"back-{index}",
                hp=10,
                paralyzed=False,
                is_front_row=False,
                formation_row=FormationRow.BACK,
            )
            for index in range(4)
        )
        reserve = Mock(
            key="reserve",
            hp=10,
            paralyzed=False,
            is_front_row=True,
            formation_row=FormationRow.FRONT,
        )
        mock.party = (front, *back_members, reserve)
        mock.sort_source_index = None
        mock.sort_source_cursor = None
        mock.alert = Mock()
        mock._refresh_party_window_texts = Mock()

        mock.party_cursor.selected_key = 1
        mock._confirm_sort_member()
        mock.party_cursor.selected_key = 5
        mock._confirm_sort_member()

        self.assertEqual(mock.party[-1].key, "back-0")
        self.assertIs(mock.party[-1].formation_row, FormationRow.FRONT)

        for index, member in enumerate(mock.party[:5]):
            member.formation_row = (
                FormationRow.FRONT if index == 0 else FormationRow.BACK
            )
        mock.party_cursor.selected_key = 0
        mock._confirm_sort_member()
        mock.party_cursor.selected_key = 5
        mock._confirm_sort_member()

        self.assertEqual(mock.party[-1].key, "front")
        self.assertEqual(play_se.call_count, 2)
        self.assertIs(mock.party[-1].formation_row, FormationRow.FRONT)
        self.assertTrue(
            any(
                member.formation_row is FormationRow.FRONT
                for member in mock.party[:5]
            )
        )

    @patch("game.WindowCursor")
    def test_reserve_cannot_be_changed_to_back(
        self,
        _window_cursor: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.party_window = Mock()
        mock.party_cursor = Mock(selected_key=5)
        active = tuple(
            Mock(is_front_row=index == 0)
            for index in range(BATTLE_PARTY_MEMBER_COUNT)
        )
        reserve = Mock(
            is_front_row=True,
            formation_row=FormationRow.FRONT,
        )
        mock.party = (*active, reserve)
        mock.sort_source_index = None
        mock.sort_source_cursor = None
        mock.alert = Mock()

        mock._confirm_sort_member()
        mock._confirm_sort_member()

        self.assertIs(reserve.formation_row, FormationRow.FRONT)
        mock.alert.start.assert_called_once_with()

    @patch("game.play_se")
    @patch("game.WindowCursor")
    def test_last_front_member_cannot_move_to_back(
        self,
        _window_cursor: Mock,
        play_se: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.party_window = Mock()
        mock.party_cursor = Mock(selected_key=0)
        front = Mock(
            hp=10,
            paralyzed=False,
            is_front_row=True,
            formation_row=FormationRow.FRONT,
        )
        back = Mock(
            hp=10,
            paralyzed=False,
            is_front_row=False,
            formation_row=FormationRow.BACK,
        )
        mock.party = (front, back)
        mock.sort_source_index = None
        mock.sort_source_cursor = None
        mock.alert = Mock()

        mock._confirm_sort_member()
        mock._confirm_sort_member()

        self.assertIs(front.formation_row, FormationRow.FRONT)
        self.assertIsNone(mock.sort_source_index)
        mock.alert.start.assert_called_once_with()
        play_se.assert_not_called()

    @patch("game.WindowCursor")
    def test_dead_or_paralyzed_front_does_not_replace_last_recoverable_front(
        self,
        _window_cursor: Mock,
    ) -> None:
        for hp, paralyzed in ((0, False), (10, True)):
            with self.subTest(hp=hp, paralyzed=paralyzed):
                mock = Game.__new__(Game)
                mock.party_window = Mock()
                mock.party_cursor = Mock(selected_key=0)
                recoverable = Mock(
                    hp=10,
                    paralyzed=False,
                    is_front_row=True,
                    formation_row=FormationRow.FRONT,
                )
                unavailable = Mock(
                    hp=hp,
                    paralyzed=paralyzed,
                    is_front_row=True,
                    formation_row=FormationRow.FRONT,
                )
                mock.party = (recoverable, unavailable)
                mock.sort_source_index = None
                mock.sort_source_cursor = None
                mock.alert = Mock()

                mock._confirm_sort_member()
                mock._confirm_sort_member()

                self.assertIs(recoverable.formation_row, FormationRow.FRONT)
                mock.alert.start.assert_called_once_with()

    @patch("game.play_se")
    @patch("game.WindowCursor")
    def test_cannot_swap_last_recoverable_front_with_unavailable_reserve(
        self,
        _window_cursor: Mock,
        play_se: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.party_window = Mock()
        mock.party_cursor = Mock(selected_key=0)
        recoverable = Mock(
            key="recoverable",
            hp=10,
            paralyzed=False,
            is_front_row=True,
            formation_row=FormationRow.FRONT,
        )
        rear_members = tuple(
            Mock(
                key=f"rear-{index}",
                hp=10 if index == 0 else 0,
                paralyzed=False,
                is_front_row=False,
                formation_row=FormationRow.BACK,
            )
            for index in range(4)
        )
        reserve = Mock(
            key="reserve",
            hp=10,
            paralyzed=True,
            is_front_row=True,
            formation_row=FormationRow.FRONT,
        )
        mock.party = (recoverable, *rear_members, reserve)
        original_party = mock.party
        mock.sort_source_index = None
        mock.sort_source_cursor = None
        mock.alert = Mock()
        mock._refresh_party_window_texts = Mock()

        mock._confirm_sort_member()
        mock.party_cursor.selected_key = 5
        mock._confirm_sort_member()

        self.assertEqual(mock.party, original_party)
        mock.alert.start.assert_called_once_with()
        mock._refresh_party_window_texts.assert_not_called()
        play_se.assert_not_called()

    @patch("game.play_se")
    def test_cancel_steps_back_from_source_then_from_sort_mode(self, play_se: Mock) -> None:
        mock = Game.__new__(Game)
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            cancel=InputButton(triggered=True, held=True)
        )
        mock.command_cursor = Mock(active=False)
        mock.command_window = Mock()
        mock.party_window = Mock()
        mock.party_cursor = Mock()
        mock.sort_source_index = 2
        mock.sort_source_cursor = Mock()
        mock.alert = Mock()
        mock.settings_cursor = None
        mock.confirmation_cursor = None

        mock.update()

        self.assertIsNone(mock.sort_source_index)
        self.assertIsNone(mock.sort_source_cursor)
        self.assertIsNotNone(mock.party_cursor)

        mock.update()

        self.assertIsNone(mock.party_cursor)
        self.assertTrue(mock.command_cursor.active)
        play_se.assert_not_called()
        mock.party_window.clear_cursor.assert_called_once_with()

    def test_right_returns_from_sort_mode_before_selecting_source(self) -> None:
        mock = Game.__new__(Game)
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            navigation=Direction.RIGHT,
            held_direction=Direction.RIGHT,
        )
        mock.command_cursor = Mock(active=False)
        mock.command_window = Mock()
        mock.party_window = Mock()
        mock.party_cursor = Mock()
        mock.sort_source_index = None
        mock.sort_source_cursor = None
        mock.alert = Mock()
        mock.settings_cursor = None
        mock.confirmation_cursor = None

        mock.update()

        self.assertIsNone(mock.party_cursor)
        self.assertTrue(mock.command_cursor.active)
        mock.party_window.clear_cursor.assert_called_once_with()
        mock.party_window.update.assert_not_called()

    def test_right_does_not_return_after_selecting_sort_source(self) -> None:
        mock = Game.__new__(Game)
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            navigation=Direction.RIGHT,
            held_direction=Direction.RIGHT,
        )
        mock.command_cursor = Mock(active=False)
        mock.command_window = Mock()
        mock.party_window = Mock()
        mock.party_cursor = Mock(selected_key=2)
        mock.sort_source_index = 2
        mock.sort_source_cursor = Mock()
        mock.selected_member_index = 2
        mock.alert = Mock()
        mock.settings_cursor = None
        mock.confirmation_cursor = None

        mock.update()

        self.assertIsNotNone(mock.party_cursor)
        self.assertEqual(mock.sort_source_index, 2)
        self.assertFalse(mock.command_cursor.active)
        mock.party_window.clear_cursor.assert_not_called()
        mock.party_window.update.assert_called_once_with(Direction.RIGHT)

    @patch("game.play_se")
    def test_alert_plays_sound_and_shakes_for_three_frames(self, play: Mock) -> None:
        alert = MenuAlertEffect()

        alert.start()

        play.assert_called_once()
        self.assertEqual(alert.camera_x, -1)
        alert.update()
        self.assertEqual(alert.camera_x, 1)
        alert.update()
        self.assertEqual(alert.camera_x, 0)
        alert.update()
        self.assertEqual(alert.camera_x, 0)

    @patch("game.pyxel.blt")
    def test_selected_member_draws_blinking_formation_arrow(
        self,
        blt: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.sort_source_index = 1
        mock.party_cursor = Mock(selected_key=1)
        mock.party = (
            Mock(is_front_row=True),
            Mock(is_front_row=False),
        )

        with patch(
            "game.pyxel.frame_count",
            FORMATION_ARROW_FRAME_DURATION,
        ):
            mock._draw_formation_arrow()

        blt.assert_called_once_with(
            PARTY_FACE_X[False] - FORMATION_ARROW_WIDTH,
            PARTY_FACE_Y
            + PARTY_MEMBER_ROW_HEIGHT_WITHOUT_RESERVE * 4
            + (PARTY_FACE_SIZE - FORMATION_ARROW_HEIGHT) // 2,
            0,
            FORMATION_ARROW_LEFT_X[1],
            FORMATION_ARROW_Y,
            FORMATION_ARROW_WIDTH,
            FORMATION_ARROW_HEIGHT,
            FORMATION_ARROW_COLKEY,
        )

    @patch("game.pyxel.blt")
    def test_front_member_draws_right_arrow_when_another_front_remains(
        self,
        blt: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.sort_source_index = 0
        mock.party_cursor = Mock(selected_key=0)
        mock.party = (
            Mock(hp=10, paralyzed=False, is_front_row=True),
            Mock(hp=10, paralyzed=False, is_front_row=True),
        )

        with patch("game.pyxel.frame_count", 0):
            mock._draw_formation_arrow()

        self.assertEqual(blt.call_args.args[0], PARTY_FACE_X[True] + PARTY_FACE_SIZE)
        self.assertEqual(blt.call_args.args[3], FORMATION_ARROW_RIGHT_X[0])

    @patch("game.pyxel.blt")
    def test_last_front_member_does_not_draw_formation_arrow(
        self,
        blt: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.sort_source_index = 0
        mock.party_cursor = Mock(selected_key=0)
        mock.party = (
            Mock(hp=10, paralyzed=False, is_front_row=True),
            Mock(hp=10, paralyzed=False, is_front_row=False),
        )

        mock._draw_formation_arrow()

        blt.assert_not_called()

    @patch("game.pyxel.blt")
    def test_formation_arrow_is_hidden_when_cursor_moves_from_source(
        self,
        blt: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.sort_source_index = 0
        mock.party_cursor = Mock(selected_key=1)
        mock.party = (
            Mock(is_front_row=True),
            Mock(is_front_row=True),
        )

        mock._draw_formation_arrow()

        blt.assert_not_called()

    def test_confirming_settings_command_opens_settings_window(self) -> None:
        mock = Game.__new__(Game)
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            confirm=InputButton(triggered=True, held=True)
        )
        mock.alert = Mock()
        mock.command_window = Mock()
        mock.command_cursor = Mock(selected_key="config", active=True)
        mock.party_cursor = None
        mock.settings_cursor = None
        mock.confirmation_cursor = None
        mock._start_settings = Mock()

        mock.update()

        mock._start_settings.assert_called_once_with()
        mock.command_window.update.assert_not_called()

    def test_debug_settings_row_is_available_in_current_game(self) -> None:
        self.assertIn(("screen_flash", 17), SETTINGS_ROWS)
        self.assertIn(("in_game_hints", 20), SETTINGS_ROWS)
        self.assertIn(("command_memory", 23), SETTINGS_ROWS)
        self.assertIn(("auto_battle", 26), SETTINGS_ROWS)
        self.assertIn(("debug", 29), SETTINGS_ROWS)

    def test_confirming_debug_setting_opens_debug_menu(self) -> None:
        mock = Game.__new__(Game)
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            confirm=InputButton(triggered=True, held=True)
        )
        mock.alert = Mock()
        mock.windows = ()
        mock.command_cursor = Mock(active=False)
        mock.party_cursor = None
        mock.settings_cursor = Mock(selected_key="debug")
        mock.settings_window = Mock(is_animating=False)
        mock.confirmation_cursor = None
        mock.confirmation_window = None
        mock.debug_screen = None
        mock._start_debug_menu = Mock()

        mock.update()

        mock._start_debug_menu.assert_called_once_with()

    def test_debug_party_editor_receives_current_shared_experience(self) -> None:
        game = Mock(
            launch_mode=LaunchMode.NORMAL,
            debug_dungeon_scene=None,
            save_data=SaveData(experience=1693),
        )
        with patch("game.DebugPartyEditor") as editor, patch("game.DebugMenuOverlay") as overlay:
            Game._start_debug_menu(game)

        self.assertEqual(editor.call_args.kwargs["shared_experience"], 1693)
        self.assertIs(overlay.call_args.kwargs["editor"], editor.return_value)
        self.assertEqual(game.save_data.experience, 1693)

    def test_language_setting_cycles_like_da2_and_rebuilds_windows(self) -> None:
        mock = Game.__new__(Game)
        mock.settings = Settings()
        mock.settings_repository = Mock()
        mock.settings_cursor = Mock(selected_key="language")
        mock.command_cursor = Mock(active=True)
        mock._build_main_windows = Mock()
        mock._refresh_settings_window = Mock()

        mock._change_setting(-1)

        self.assertIs(mock.settings.language, Language.ENGLISH)
        mock.settings_repository.save.assert_called_once_with(mock.settings)
        mock._build_main_windows.assert_called_once_with(
            selected_command="config",
            animate=False,
        )
        self.assertFalse(mock.command_cursor.active)
        mock._refresh_settings_window.assert_called_once_with(
            selected_key="language"
        )

    @patch("game.play_se")
    def test_se_setting_wraps_and_plays_da2_preview_sound(self, play: Mock) -> None:
        mock = Game.__new__(Game)
        mock.settings = Settings(se_volume=4)
        mock.settings_repository = Mock()
        mock.settings_cursor = Mock(selected_key="se")
        mock._apply_se_volume = Mock()
        mock._refresh_settings_window = Mock()

        mock._change_setting(1)

        self.assertEqual(mock.settings.se_volume, 0)
        mock._apply_se_volume.assert_called_once_with()
        play.assert_called_once()
        mock._refresh_settings_window.assert_called_once_with(selected_key="se")

    @patch("game.play_se")
    def test_bgm_setting_wraps_and_immediately_changes_volume(
        self,
        play: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.settings = Settings(bgm_volume=4)
        mock.settings_repository = Mock()
        mock.settings_cursor = Mock(selected_key="bgm")
        mock.bgm = Mock()
        mock._refresh_settings_window = Mock()

        mock._change_setting(1)

        self.assertEqual(mock.settings.bgm_volume, 0)
        mock.bgm.set_volume.assert_called_once_with(0)
        play.assert_not_called()
        mock._refresh_settings_window.assert_called_once_with(selected_key="bgm")

    def test_screen_size_and_display_settings_wrap_in_both_directions(self) -> None:
        mock = Game.__new__(Game)
        mock.settings = Settings(screen_scale=1)
        mock.settings_repository = Mock()
        mock.settings_cursor = Mock(selected_key="screen_size")
        mock._refresh_settings_window = Mock()

        mock._change_setting(-1)

        self.assertEqual(mock.settings.screen_scale, 5)

        mock.settings_cursor.selected_key = "display"
        mock._apply_display_mode = Mock()
        mock._change_setting(1)

        self.assertIs(mock.settings.display_mode, DisplayMode.SMOOTH)
        mock._apply_display_mode.assert_called_once_with()

    def test_in_game_hints_setting_toggles_and_is_persisted(self) -> None:
        mock = Game.__new__(Game)
        mock.settings = Settings()
        mock.localized = localized_menu_texts(
            TextCatalog.from_json(FIXTURE_DIR / "texts.json"),
            Language.JAPANESE,
        )
        mock.settings_repository = Mock()
        mock.settings_cursor = Mock(selected_key="in_game_hints")
        mock._refresh_settings_window = Mock()

        mock._change_setting(1)
        self.assertFalse(mock.settings.in_game_hints_enabled)
        self.assertEqual(mock._settings_value("in_game_hints"), "オフ")
        mock.settings_repository.save.assert_called_with(mock.settings)
        mock._change_setting(-1)
        self.assertTrue(mock.settings.in_game_hints_enabled)
        self.assertEqual(mock._settings_value("in_game_hints"), "オン")
        mock.settings_repository.save.assert_called_with(mock.settings)

    def test_screen_flash_setting_toggles_and_is_persisted(self) -> None:
        mock = Game.__new__(Game)
        mock.settings = Settings(screen_flash_enabled=True)
        mock.settings_repository = Mock()
        mock.settings_cursor = Mock(selected_key="screen_flash")
        mock._refresh_settings_window = Mock()

        mock._change_setting(1)

        self.assertFalse(mock.settings.screen_flash_enabled)
        mock.settings_repository.save.assert_called_once_with(mock.settings)
        mock._refresh_settings_window.assert_called_once_with(
            selected_key="screen_flash"
        )

    def test_setting_change_is_not_applied_when_persistence_fails(self) -> None:
        from systems import SettingsSystemError

        mock = Game.__new__(Game)
        mock.settings = Settings()
        mock.settings_repository = Mock()
        mock.settings_repository.save.side_effect = SettingsSystemError()
        mock.settings_cursor = Mock(selected_key="language")
        mock.alert = Mock()
        mock._build_main_windows = Mock()
        mock._refresh_settings_window = Mock()

        mock._change_setting(1)

        self.assertIs(mock.settings.language, Language.JAPANESE)
        mock.alert.start.assert_called_once_with()
        mock._build_main_windows.assert_not_called()
        mock._refresh_settings_window.assert_not_called()

    def test_moving_settings_cursor_refreshes_text_without_reopening_window(
        self,
    ) -> None:
        mock = Game.__new__(Game)
        mock.alert = Mock()
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            navigation=Direction.DOWN,
            held_direction=Direction.DOWN,
        )
        mock.windows = ()
        mock.confirmation_window = None
        mock.confirmation_cursor = None
        mock.settings_cursor = Mock(selected_key="se")
        mock.settings_window = Mock(is_animating=False)
        mock.settings_window.update.return_value = True
        mock._refresh_settings_window = Mock()
        mock._build_settings_window = Mock()

        mock.update()

        mock._refresh_settings_window.assert_called_once_with(selected_key="se")
        mock._build_settings_window.assert_not_called()
        mock.settings_window.open.assert_not_called()

    def test_refreshing_settings_text_keeps_existing_window_open(self) -> None:
        mock = Game.__new__(Game)
        mock.settings_window = Mock()
        placement = Mock(
            text="guide",
            x=4,
            y=26,
            color=5,
            font=object(),
            shadow_color=0,
            baseline_offset=3,
            font_spans=(),
        )
        mock._settings_window_texts = Mock(return_value=(placement,))

        mock._refresh_settings_window("se")

        mock.settings_window.clear_texts.assert_called_once_with()
        mock.settings_window.add_text.assert_called_once_with(
            "guide",
            4,
            26,
            color=5,
            font=placement.font,
            shadow_color=0,
            baseline_offset=3,
            font_spans=(),
        )
        mock.settings_window.open.assert_not_called()

    @patch("game.pyxel.reset")
    def test_return_to_title_restarts_pyxel_when_screen_scale_changed(
        self,
        reset: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.settings = Settings(
            language=Language.ENGLISH,
            screen_scale=5,
        )
        mock.applied_screen_scale = 3
        mock.bgm = Mock()
        mock._return_to_start_without_window_restart = Mock()
        with patch.dict(
            "game.os.environ",
            {"PYXEL_WINDOW_STATE": "old"},
            clear=True,
        ) as environment:
            with patch(
                "game.pyxel.WINDOW_STATE_ENV",
                "PYXEL_WINDOW_STATE",
            ):
                mock._return_to_start_screen()

            self.assertNotIn("PYXEL_WINDOW_STATE", environment)
            self.assertEqual(
                json.loads(environment[GAME_SETTINGS_ENV]),
                mock.settings.to_dict(),
            )
        reset.assert_called_once_with()
        mock.bgm.stop.assert_called_once_with()
        mock._return_to_start_without_window_restart.assert_not_called()

    @patch("game.pyxel.reset")
    def test_return_to_title_preserves_window_when_screen_scale_is_unchanged(
        self,
        reset: Mock,
    ) -> None:
        mock = Game.__new__(Game)
        mock.settings = Settings(
            language=Language.ENGLISH,
            screen_scale=3,
        )
        mock.applied_screen_scale = 3
        mock.bgm = Mock()
        mock._return_to_start_without_window_restart = Mock()
        with patch.dict(
            "game.os.environ",
            {"PYXEL_WINDOW_STATE": "preserve"},
            clear=True,
        ) as environment:
            with patch(
                "game.pyxel.WINDOW_STATE_ENV",
                "PYXEL_WINDOW_STATE",
            ):
                mock._return_to_start_screen()

            self.assertEqual(environment["PYXEL_WINDOW_STATE"], "preserve")
            self.assertEqual(
                json.loads(environment[GAME_SETTINGS_ENV]),
                mock.settings.to_dict(),
            )
        mock.bgm.stop.assert_called_once_with()
        reset.assert_not_called()
        mock._return_to_start_without_window_restart.assert_called_once_with()

    def test_return_to_title_releases_active_battle_palette(self) -> None:
        mock = Game.__new__(Game)
        mock.settings = Settings()
        mock.applied_screen_scale = mock.settings.screen_scale
        mock.bgm = Mock()
        mock.battle_scene = Mock()
        mock._return_to_start_without_window_restart = Mock()

        mock._return_to_start_screen()

        mock.battle_scene.release_palette_variants.assert_called_once_with()
        mock._return_to_start_without_window_restart.assert_called_once_with()

    def test_in_memory_title_return_reinitializes_same_game_object(self) -> None:
        mock = Game.__new__(Game)
        mock.settings = Settings(language=Language.ENGLISH, screen_scale=3)
        mock.settings_repository = Mock()
        mock.palette_shifter = Mock(base_colors=(0x000000,))
        mock._load_mission_hint_shown_this_launch = True

        def reinitialize(game: Game, **_kwargs: object) -> None:
            game._load_mission_hint_shown_this_launch = False

        with patch.object(
            Game,
            "__init__",
            autospec=True,
            side_effect=reinitialize,
        ) as initialize:
            Game._return_to_start_without_window_restart(mock)

        initialize.assert_called_once_with(
            mock,
            settings=mock.settings,
            palette_shifter=mock.palette_shifter,
            settings_repository=mock.settings_repository,
            launch_mode=mock.launch_mode,
        )
        self.assertTrue(mock._load_mission_hint_shown_this_launch)
        mock.palette_shifter.set_global_mix.assert_called_once_with(
            base_rate=1.0, target_color=0x000000,
        )

    def test_return_to_title_closes_all_menu_windows_and_disables_cursors(
        self,
    ) -> None:
        mock = Game.__new__(Game)
        main_window = Window(0, 0, 8, 8)
        settings_window = Window(8, 0, 8, 8)
        confirmation_window = Window(16, 0, 8, 8)
        mock.windows = (main_window,)
        mock.settings_window = settings_window
        mock.confirmation_window = confirmation_window
        mock.settings_cursor = Mock(active=True)
        mock.confirmation_cursor = Mock(active=True)

        mock._begin_return_to_start()

        self.assertTrue(mock._returning_to_start)
        self.assertFalse(mock.settings_cursor.active)
        self.assertFalse(mock.confirmation_cursor.active)
        for window in (main_window, settings_window, confirmation_window):
            self.assertTrue(window.is_animating)

    def test_return_to_title_waits_for_window_close_and_action_release(
        self,
    ) -> None:
        mock = Game.__new__(Game)
        window = Window(0, 0, 8, 8)
        mock.windows = (window,)
        mock.settings_window = None
        mock.confirmation_window = None
        mock.settings_cursor = None
        mock.confirmation_cursor = None
        mock._return_to_start_screen = Mock()
        mock._begin_return_to_start()
        held_confirm = InputState(
            confirm=InputButton(triggered=False, held=True),
        )

        for _frame in range(WINDOW_ANIMATION_FRAME_COUNT):
            mock._update_return_to_start(held_confirm)

        self.assertTrue(window.is_closed)
        mock._return_to_start_screen.assert_not_called()
        self.assertTrue(mock._returning_to_start)

        mock._update_return_to_start(InputState())

        mock._return_to_start_screen.assert_called_once_with()
        self.assertFalse(mock._returning_to_start)

    @patch("game.pyxel.quit")
    def test_confirmed_quit_exits_the_game(self, quit_game: Mock) -> None:
        mock = Game.__new__(Game)
        mock.alert = Mock()
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            confirm=InputButton(triggered=True, held=True)
        )
        mock.confirmation_cursor = Mock(selected_key="yes")
        mock.pending_settings_action = "quit"

        mock.update()

        quit_game.assert_called_once_with()

    def test_confirmed_return_to_title_begins_window_close(self) -> None:
        mock = Game.__new__(Game)
        mock.alert = Mock()
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            confirm=InputButton(triggered=True, held=True)
        )
        mock.confirmation_cursor = Mock(selected_key="yes")
        mock.pending_settings_action = "return_title"
        mock._begin_return_to_start = Mock()

        mock.update()

        mock._begin_return_to_start.assert_called_once_with()

    def test_cancel_closes_settings_and_reactivates_command_cursor(self) -> None:
        mock = Game.__new__(Game)
        mock.alert = Mock()
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            cancel=InputButton(triggered=True, held=True)
        )
        mock.command_cursor = Mock(active=False)
        mock.settings_window = Mock()
        mock.settings_cursor = Mock()
        mock.confirmation_cursor = None

        mock.update()

        self.assertIsNone(mock.settings_window)
        self.assertIsNone(mock.settings_cursor)
        self.assertTrue(mock.command_cursor.active)

    def test_declining_confirmation_returns_to_settings(self) -> None:
        mock = Game.__new__(Game)
        mock.alert = Mock()
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            confirm=InputButton(triggered=True, held=True)
        )
        mock.confirmation_cursor = Mock(selected_key="no")
        mock.settings_cursor = Mock(active=False)
        mock.confirmation_window = Mock()
        mock.pending_settings_action = "return_title"

        mock.update()

        self.assertIsNone(mock.confirmation_cursor)
        self.assertIsNone(mock.pending_settings_action)
        self.assertTrue(mock.settings_cursor.active)


if __name__ == "__main__":
    unittest.main()
