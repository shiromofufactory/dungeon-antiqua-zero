from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import MappingProxyType, SimpleNamespace
import unittest
from unittest.mock import ANY, Mock, call, patch

from tools._bootstrap import APP_ROOT as _APP_ROOT
from event_flags import REVIVE2_UNSEALED
from game import (
    EVENT_ITEM_RECEIVED_TEXT_KEY, EVENT_SUB_PC_LIMIT_TEXT_KEY,
    FIRST_DEFEAT_RESTART_HINT_ID, PLAYTHROUGH_BGM_ID, Game, GameScreenChange,
)
from field import FieldActors, FieldMovement, FieldPosition
from input import Direction, InputButton, InputState
from item import ELVEN_ARCANUM_KEY
from item_detail import item_detail_lines
from member import (
    FacePosition,
    EquipmentSlot, FormationRow, ProficiencyAptitude, ProficiencyKind,
    required_experience_for_level,
)
from resources.event_messages import EventMessageCatalog
from resources.events import EventDefinition
from resources.maps import MapVisibilityCondition
from resources import (
    CompiledMap,
    EventCatalog,
    FontResources,
    FontRole,
    MapActor,
    MapArrivalPoint,
    MapCell,
    MapEventTrigger,
    MapDestination,
    MapTreasureContents,
    WorldSite,
)
from rendering import FadeThroughBlack, ScreenBrightness
from rendering.field import FieldRenderer
from resources.playthrough import parse_playthrough
from scenes.battle import BattleEncounter, BattlePhase, BattleResult
from shop import BLACKSMITH_SHOP_KEY, Shop
from state import Language, LaunchMode, SaveData, Settings
from text_catalog import TextCatalog
from ui import BLUE_TEXT_COLOR, DEFAULT_TEXT_COLOR, DISABLED_COLOR, POSITIVE_COLOR, TEXT_ICONS, pad
from ui.equipment_menu import EQUIP_SE_ID, equippable_proficiency_kinds
from ui.facility_choice import FacilityChoice, FacilityChoiceOverlay
from ui.learn_skill import LearnSkillOverlay
from ui.spell_learned import SpellLearnedPopup
from ui.spell_menu import SpellMenuOverlay, SpellSelectionPhase
from ui.status_menu import StatusMenuOverlay, StatusSelectionPhase
from ui.tagged_text import split_tagged_text
from ui.trial_party import SLOT_ICON_X, SLOT_ITEM_X, TrialPartyOverlay
from systems import (
    StopBgmEffect,
    ChangeBrightnessEffect,
    DungeonExitReturn,
    ShakeScreenEffect,
    InventorySystem,
    EventContext,
    MessageEffect,
    ItemReceivedEffect,
    FlashScreenEffect,
    FaceActorEffect,
    FacePartyEffect,
    MoveActorEffect,
    MovePartyEffect,
    OpenShopEffect,
    PartySystem,
    StartBattleEffect,
    WaitEffect,
    TreasureSystem,
)
from tests.game_data_fixtures import (
    create_fixture_party,
    load_fixture_records,
    load_mock_character_records,
    load_mock_items,
    load_mock_party,
    load_mock_skills,
    load_mock_spells,
)


def compiled_map(
    trigger: MapEventTrigger | None,
    *,
    actors: tuple[MapActor, ...] = (),
    width: int = 5,
    height: int = 5,
    interact_through_rows: tuple[str, ...] = (),
) -> CompiledMap:
    static = {activation: {} for activation in ("step", "touch", "interact")}
    if trigger is not None:
        for activation in trigger.activations:
            for cell in trigger.cells:
                static[activation][(cell.x, cell.y)] = trigger
    return CompiledMap(
        map_id="test_map",
        profile="town",
        tileset_id="worldmap",
        tile_size=16,
        width=width,
        height=height,
        atlas=object(),
        atlas_columns=1,
        atlas_tile_count=1,
        ground_tiles=(0,) * (width * height),
        object_tiles=(),
        collision_rows=("0" * width,) * height,
        ground_animations=MappingProxyType({}),
        object_animations=MappingProxyType({}),
        actors=actors,
        event_triggers=() if trigger is None else (trigger,),
        event_trigger_index=MappingProxyType(
            {key: MappingProxyType(value) for key, value in static.items()}
        ),
        actor_event_triggers=MappingProxyType(
            {}
            if trigger is None or trigger.actor_id is None
            else {trigger.actor_id: (trigger,)}
        ),
        interact_through_rows=interact_through_rows,
    )


def game_for(
    trigger: MapEventTrigger,
    *,
    actors: tuple[MapActor, ...] = (),
    width: int = 5,
    height: int = 5,
    interact_through_rows: tuple[str, ...] = (),
) -> Game:
    game = Game.__new__(Game)
    game.save_data = SaveData()
    game.current_map = compiled_map(
        trigger,
        actors=actors,
        width=width,
        height=height,
        interact_through_rows=interact_through_rows,
    )
    game.field = FieldMovement(
        game.current_map,
        start=FieldPosition(1, 1),
        speed=16,
        facing=Direction.RIGHT,
        event_flags=game.save_data.event_flags,
    )
    game.field_actors = FieldActors(game.current_map, event_flags=game.save_data.event_flags) if actors else None
    game.event_release_direction = None
    game.event_release_confirm = False
    game.event_conversation_actor_id = None
    game._start_field_event = Mock(return_value=True)
    game._handle_arrived_site = Mock()
    game._refresh_site_name_label = Mock()
    game._begin_screen_change = Mock()
    return game


class GameEventTriggerTest(unittest.TestCase):
    @staticmethod
    def _trial_party_texts() -> TextCatalog:
        return TextCatalog.from_records([
            *load_fixture_records("texts.json"),
            {"text_key": "race.ELF", "text_ja": "エルフ"},
            *(
                {"text_key": f"event.trial_party.{key}", "text_ja": label}
                for key, label in {
                    "back": "もどる", "cancel": "キャンセル", "confirm": "かくてい",
                    "cancel_confirm": ["元のパーティ状態に戻します", "よろしいですか？"],
                    "cancel_remove": "そうびをもどす",
                    "inspect": "ステータスをみる", "inventory_full": "所持品に装備を戻せません",
                    "join": "くわえる", "leave": "はずす", "remove": "そうびをはずす",
                    "prompt": "パーティを編成してください", "member_limit": "$COUNT$人まで編成できます",
                }.items()
            ),
        ])

    def _game_for_exploration_event(self, launch_mode: LaunchMode) -> Game:
        game = game_for(None)
        del game._start_field_event
        del game._begin_screen_change
        game.launch_mode = launch_mode
        game.selected_member_index = 0
        game.alert = Mock()
        game.bgm = Mock(current_id="origin")
        game.palette_shifter = Mock(base_colors=(0,))
        items, skills = load_mock_items(), load_mock_skills()
        game.party = load_mock_party(items, skills)
        game.spells = load_mock_spells()
        game.inventory_system = InventorySystem(items)
        game.party_system = PartySystem(
            character_records=load_mock_character_records(),
            items=items, skills=skills, active_party=game.party,
        )
        game.character_states = game.party_system.character_states
        return game

    def test_elven_arcanum_merchant_uses_fiora_level_and_resumes_both_event_types(self) -> None:
        event_id = "sample.merchant"
        done_flag = "sample.done"
        commands = (
            {"command": "open_elven_arcanum_merchant"},
            {"command": "set_flag", "flag_id": done_flag},
        )
        confirm = InputState(confirm=InputButton(triggered=True))
        cancel = InputState(cancel=InputButton(triggered=True))
        texts = TextCatalog.from_records([
            {"text_key": "event.elven_arcanum_merchant.offer", "text_ja": "ひやく $PRICE$G"},
            {"text_key": "chaos_cave.mantle_buy", "text_ja": "買う"},
            {"text_key": "chaos_cave.mantle_decline", "text_ja": "買わない"},
            {"text_key": "chaos_cave.trade_complete", "text_ja": "取引成立"},
            {"text_key": "chaos_cave.insufficient_gold", "text_ja": "所持金不足"},
            {"text_key": "treasure.capacity_exceeded", "text_ja": "所持枠不足"},
        ])
        for simple in (False, True):
            for level, price, gold, quantity, action, result in (
                (1, 20_400, 20_400, 0, "buy", "取引成立"),
                (99, 59_600, 59_599, 0, "buy", "所持金不足"),
                (25, 30_000, 30_000, 99, "buy", "所持枠不足"),
                (1, 20_400, 30_000, 0, "decline", None),
                (99, 59_600, 60_000, 0, "cancel", None),
            ):
                with self.subTest(simple=simple, level=level, gold=gold, quantity=quantity, action=action):
                    game = self._game_for_exploration_event(
                        LaunchMode.PLAYTHROUGH if simple else LaunchMode.NORMAL,
                    )
                    game.settings, game.fonts, game.texts = Settings(), FontResources(), texts
                    game.items = load_mock_items()
                    game.save_data.gold = gold
                    game.save_data.experience = required_experience_for_level(level)
                    game.character_states["Fiora"].refresh_internal_level(game.save_data.experience)
                    if quantity:
                        self.assertTrue(game.inventory_system.add(ELVEN_ARCANUM_KEY, quantity))
                    if simple:
                        game.playthrough_catalog = parse_playthrough({
                            "format_version": 1, "menu": [], "events": [{
                                "id": event_id, "name": "秘薬商人", "commands": list(commands),
                            }],
                        })
                        game._apply_world_map_recovery = Mock()
                        game._refresh_playthrough_menu = Mock()
                        self.assertTrue(game._start_simple_event(event_id))
                    else:
                        game.event_catalog = EventCatalog({event_id: EventDefinition(event_id, commands)})
                        self.assertTrue(game._start_field_event(event_id))
                    overlay = game.event_message
                    self.assertEqual(overlay.price, price)
                    self.assertNotIn(done_flag, game.save_data.event_flags)
                    for _ in range(60):
                        game._update_event(InputState())
                    self.assertTrue(overlay.message.ready_for_choice)
                    self.assertEqual(overlay.choices.cursor.selected_key, "decline")
                    if action == "buy":
                        game._update_event(InputState(navigation=Direction.UP))
                    with patch("ui.merchant_offer.play_se") as play_se:
                        game._update_event(cancel if action == "cancel" else confirm)
                    if result is not None:
                        self.assertNotIn(done_flag, game.save_data.event_flags)
                        for _ in range(60):
                            game._update_event(InputState())
                        self.assertEqual(overlay.message.window.texts[0].text, result)
                        game._update_event(confirm)
                    purchased = result == "取引成立"
                    self.assertEqual(play_se.call_args_list, [call("cash")] if purchased else [])
                    self.assertEqual(game.inventory_system.quantity(ELVEN_ARCANUM_KEY), quantity + purchased)
                    self.assertEqual(game.save_data.gold, gold - price * purchased)
                    self.assertIsNone(game.event_runner)
                    self.assertIn(done_flag, game.save_data.event_flags)

    def test_unsealing_spell_notifies_each_eligible_member_before_the_event_continues(self) -> None:
        for simple in (False, True):
            with self.subTest(simple=simple):
                mode = LaunchMode.PLAYTHROUGH if simple else LaunchMode.NORMAL
                game = self._game_for_exploration_event(mode)
                game.settings = Settings()
                game.fonts = FontResources()
                game.texts = TextCatalog.from_records(load_fixture_records("texts.json"))
                game.party = create_fixture_party(
                    load_mock_items(), load_mock_skills(),
                    character_keys=("Fiora", "Cerion", "Alvan", "Elika", "Ragna", "Alphard"),
                )
                cerion, reserve = game.party[1], game.party[5]
                cerion.proficiency(ProficiencyKind.SACRED).level = 9
                reserve.proficiency(ProficiencyKind.SACRED).level = 9
                reserve.hp = 0
                game.party[2].proficiency(ProficiencyKind.SACRED).level = 8
                set_flag = {"command": "set_flag", "flag_id": REVIVE2_UNSEALED}
                commands = (set_flag, set_flag, {"command": "set_flag", "flag_id": "sample.done"})
                if simple:
                    game.playthrough_catalog = parse_playthrough({
                        "format_version": 1, "menu": [], "events": [{
                            "id": "sample.run", "name": "封印解除", "commands": list(commands),
                        }],
                    })
                    game._apply_world_map_recovery = Mock()
                    self.assertTrue(game._start_simple_event("sample.run"))
                else:
                    game.event_catalog = EventCatalog({"sample.run": EventDefinition("sample.run", commands)})
                    self.assertTrue(game._start_field_event("sample.run"))

                popup = game.event_message
                self.assertIsInstance(popup, SpellLearnedPopup)
                self.assertEqual(
                    popup.notices, ((cerion, game.spells["REVIVE2"]), (reserve, game.spells["REVIVE2"])),
                )
                self.assertEqual(popup.window.texts[0].text, "セリオンは　%SACRED%リヴァイヴ２を　おぼえた！")
                self.assertEqual(game.save_data.event_flags, {REVIVE2_UNSEALED})
                game._update_event(InputState(confirm=InputButton(held=True)))
                self.assertEqual(popup.index, 0)
                game._update_event(InputState(confirm=InputButton(triggered=True, held=True)))
                self.assertEqual(game.save_data.event_flags, {REVIVE2_UNSEALED})
                self.assertIn("アルファード", popup.window.texts[0].text)
                game._update_event(InputState(cancel=InputButton(triggered=True)))

                self.assertIsNone(game.event_message)
                self.assertIsNone(game.event_runner)
                self.assertEqual(game.save_data.event_flags, {REVIVE2_UNSEALED, "sample.done"})

    def test_unsealing_without_a_level_nine_member_continues_immediately(self) -> None:
        game = self._game_for_exploration_event(LaunchMode.NORMAL)
        game.event_catalog = EventCatalog({"sample.run": EventDefinition("sample.run", (
            {"command": "set_flag", "flag_id": REVIVE2_UNSEALED},
            {"command": "set_flag", "flag_id": "sample.done"},
        ))})
        game.party[1].proficiency(ProficiencyKind.SACRED).level = 8
        game.settings, game.fonts = Settings(), FontResources()
        game.texts = TextCatalog.from_records(load_fixture_records("texts.json"))

        self.assertFalse(game._start_field_event("sample.run"))
        self.assertIsNone(game.event_message)
        self.assertEqual(game.save_data.event_flags, {REVIVE2_UNSEALED, "sample.done"})

    def test_player_selects_one_skill_in_field_and_simple_events(self) -> None:
        for mode in (LaunchMode.NORMAL, LaunchMode.PLAYTHROUGH):
            with self.subTest(mode=mode):
                game = self._game_for_exploration_event(mode)
                game.settings = Settings()
                game.fonts = FontResources()
                game.texts = TextCatalog.from_records([
                    {"text_key": "event.add_skill.question", "text_ja": "$MEMBER$の習得スキルを選んでください"},
                    {"text_key": "event.add_skill.confirm", "text_ja": [
                        "追加スキルは %COL_BLUE%$SKILL$%COL_END%", "でよろしいですか？",
                    ]},
                    {"text_key": "settings.yes", "text_ja": "はい"},
                    {"text_key": "settings.no", "text_ja": "いいえ"},
                ])
                game._refresh_playthrough_menu = Mock()
                commands = [
                    {"command": "add_skill", "character_key": "Cerion"},
                    {"command": "set_flag", "flag_id": "sample.done"},
                ]
                if mode is LaunchMode.PLAYTHROUGH:
                    game.playthrough_catalog = parse_playthrough({
                        "format_version": 1, "menu": [], "events": [
                            {"id": "sample.learn", "name": "スキル習得", "commands": commands},
                        ],
                    })
                    start = game._start_simple_event
                else:
                    game.event_catalog = EventCatalog({
                        "sample.learn": EventDefinition("sample.learn", tuple(commands)),
                    })
                    start = game._start_field_event

                cerion = game.character_states["Cerion"]
                self.assertTrue(start("sample.learn"))
                overlay = game.event_message
                self.assertIsInstance(overlay, LearnSkillOverlay)
                self.assertEqual([target.key for target in overlay.cursor.targets], [
                    "Aim", "Hide", "Identify", "Pray", "Cover", "Focus", "Two-Handed", "Dual-Wield",
                    "Power Hit", "Lethal", "Regenerate", "Retaliate", "Reflect", "Vigilance",
                ])
                self.assertEqual(
                    [label.text for label in overlay.window.texts if label.color == DISABLED_COLOR],
                    ["ねらう", "かくれる", "しきべつ", "いのり", "かばう", "ためる"],
                )
                self.assertEqual(overlay.cursor.selected_key, "Two-Handed")
                self.assertEqual(overlay.message_window.texts[0].text, "セリオンの習得スキルを選んでください")
                self.assertEqual(overlay.message_window.y + overlay.message_window.height, overlay.window.y)
                self.assertEqual(overlay.window.y + overlay.window.height, overlay.detail_window.y)
                self.assertTrue(all(
                    label.font is game.fonts.font_for(Language.JAPANESE) for label in overlay.window.texts
                ))
                self.assertTrue(overlay.detail_window.texts)
                for line in overlay.detail_window.texts:
                    self.assertNotIn("やめる", line.text)
                self.assertNotIn("sample.done", game.save_data.event_flags)

                cancel = InputState(cancel=InputButton(triggered=True))
                confirm = InputState(confirm=InputButton(triggered=True, held=True))
                down = InputState(navigation=Direction.DOWN)
                game._update_event(cancel)
                self.assertIs(game.event_message, overlay)
                for skill_key, detail in (
                    ("Aim", "ヒットする"), ("Hide", "かくれる"), ("Identify", "しきべつ"),
                    ("Pray", "いのり"), ("Cover", "かばう"), ("Focus", "ためて"),
                ):
                    game._update_event(down)
                    self.assertEqual(overlay.cursor.selected_key, skill_key)
                    self.assertIn(detail, overlay.detail_window.texts[0].text)
                    game.alert.start.reset_mock()
                    game._update_event(confirm)
                    game.alert.start.assert_called_once_with()
                    self.assertIs(game.event_message, overlay)
                    self.assertIsNone(overlay.confirmation_window)
                    self.assertEqual(overlay.cursor.selected_key, skill_key)
                self.assertEqual([skill.key for skill in cerion.skills], ["Aim"])
                self.assertNotIn("sample.done", game.save_data.event_flags)

                game._update_event(down)
                game._update_event(confirm)
                confirmation = overlay.confirmation_window
                self.assertIsNotNone(confirmation)
                self.assertEqual([text.text for text in confirmation.texts], ["はい", "いいえ"])
                self.assertEqual(confirmation.y, overlay.message_window.y + overlay.message_window.height)
                prompt, continuation = overlay.message_window.texts
                message_font = game.fonts.font_for(Language.JAPANESE, role=FontRole.LARGE)
                self.assertIs(prompt.font, message_font)
                self.assertIs(continuation.font, message_font)
                self.assertEqual(continuation.text, "でよろしいですか？")
                color_parts = split_tagged_text(prompt.text)
                self.assertEqual(color_parts[1].color, BLUE_TEXT_COLOR)
                self.assertEqual(color_parts[2], "りょうてもち")
                self.assertFalse(overlay.cursor.active)
                self.assertEqual([skill.key for skill in cerion.skills], ["Aim"])
                self.assertNotIn("sample.done", game.save_data.event_flags)

                self.assertEqual(confirmation.cursor.selected_key, "yes")
                game._update_event(cancel)
                self.assertIs(game.event_message, overlay)
                self.assertIsNone(overlay.confirmation_window)
                self.assertTrue(overlay.cursor.active)
                self.assertEqual(overlay.cursor.selected_key, "Two-Handed")
                self.assertEqual([skill.key for skill in cerion.skills], ["Aim"])
                self.assertNotIn("sample.done", game.save_data.event_flags)

                game._update_event(confirm)
                confirmation = overlay.confirmation_window
                game._update_event(down)
                self.assertEqual(confirmation.cursor.selected_key, "no")
                game._update_event(confirm)
                self.assertIsNone(overlay.confirmation_window)
                self.assertEqual(overlay.message_window.texts[0].text, "セリオンの習得スキルを選んでください")
                self.assertTrue(overlay.cursor.active)
                self.assertEqual(overlay.cursor.selected_key, "Two-Handed")
                self.assertEqual([skill.key for skill in cerion.skills], ["Aim"])
                self.assertNotIn("sample.done", game.save_data.event_flags)

                game._update_event(InputState(navigation=Direction.RIGHT))
                for _ in range(3):
                    game._update_event(InputState(navigation=Direction.UP))
                self.assertEqual(overlay.cursor.selected_key, "Regenerate")
                self.assertEqual(
                    [line.text.strip() for line in overlay.detail_window.texts],
                    ["せんとうじ　ターンごとに　ＨＰをかいふく", ""],
                )
                game._update_event(confirm)
                self.assertEqual(split_tagged_text(overlay.message_window.texts[0].text)[2], "さいせい")
                game._update_event(InputState(confirm=InputButton(held=True)))
                self.assertEqual([skill.key for skill in cerion.skills], ["Aim"])
                game._update_event(confirm)
                self.assertEqual([skill.key for skill in cerion.skills], ["Aim", "Regenerate"])
                self.assertIsNone(game.event_runner)
                self.assertIsNone(game.event_message)
                self.assertIn("sample.done", game.save_data.event_flags)

    def test_forced_field_move_places_party_at_arrival_and_ends_whole_event(self) -> None:
        game = self._game_for_exploration_event(LaunchMode.NORMAL)
        origin = game.current_map
        target = replace(
            origin, map_id="destination", bgm_id="destination_bgm",
            arrival_points=(MapArrivalPoint("gate", MapCell(3, 2), "left", False, None),),
        )
        game.map_resources = Mock()
        game.map_resources.map.return_value = target
        game._reset_field_actors = Mock()
        game._save_to_slot = Mock()
        game.event_catalog = EventCatalog({"sample.exit": EventDefinition("sample.exit", (
            {"command": "set_flag", "flag_id": "sample.started"},
            {"command": "branch", "condition": {"type": "flag_set", "flag_id": "sample.started"},
             "then": (
                 {"command": "force_field_move", "map_id": "destination", "arrival_id": "gate"},
                 {"command": "set_flag", "flag_id": "sample.branch_continued"},
             ), "else": ()},
            {"command": "set_flag", "flag_id": "sample.continued"},
        ))})
        game.pending_screen_change = GameScreenChange.START_GAME
        self.assertTrue(game._start_field_event("sample.exit"))
        self.assertIs(game.pending_screen_change, GameScreenChange.START_GAME)
        game.pending_screen_change = None
        game._update_event(InputState(held_direction=Direction.RIGHT))
        self.assertIs(game.current_map, origin)
        self.assertIs(game.pending_screen_change, GameScreenChange.FORCE_FIELD_MOVE)
        for _ in range(game.fade.frame_count):
            game._update_fade()
        self.assertIs(game.current_map, target)
        self.assertEqual(game.field.position, FieldPosition(3, 2))
        self.assertIs(game.field.facing, Direction.LEFT)
        self.assertIsNone(game.field.arrived_position)
        self.assertIsNone(game.event_runner)
        self.assertIs(game.event_release_direction, Direction.RIGHT)
        self.assertEqual(game.save_data.event_flags, {"sample.started"})
        game.bgm.play.assert_called_once_with("destination_bgm")
        game._save_to_slot.assert_not_called()
        for _ in range(game.fade.frame_count):
            game._update_fade()
        game._save_to_slot.assert_called_once()

    def test_simple_event_recovery_completes_without_player_input(self) -> None:
        for command in ("recover_party", "recover_party_without_revive"):
            with self.subTest(command=command):
                game = self._game_for_exploration_event(LaunchMode.PLAYTHROUGH)
                game.debug_dungeon_scene = Mock(waiting_for_event=True)
                game.showing_field = True
                game.input_reader = Mock(poll=Mock(return_value=InputState()))
                game.playthrough_catalog = parse_playthrough({
                    "format_version": 1, "menu": [], "events": [{
                        "id": "sample.recover", "name": "全快", "commands": [
                            {"command": command},
                            {"command": "set_flag", "flag_id": "sample.done"},
                        ],
                    }],
                })
                living, dead = game.party[:2]
                living.hp = 1
                living.mp = 0
                living.poisoned = True
                dead.hp = dead.mp = 0

                self.assertTrue(game._start_simple_event("sample.recover"))
                self.assertEqual((living.hp, living.mp, living.poisoned), (living.max_hp, living.max_mp, False))
                expected = (dead.max_hp, dead.max_mp) if command == "recover_party" else (0, 0)
                self.assertEqual((dead.hp, dead.mp), expected)
                self.assertIn("sample.done", game.save_data.event_flags)
                self.assertIsNone(game.event_runner)
                self.assertIsNone(game.event_message)
                game.update()
                game.debug_dungeon_scene.complete_event.assert_called_once_with(succeeded=True)

    def test_simple_forced_field_move_exits_without_advancing_dungeon_step(self) -> None:
        game = self._game_for_exploration_event(LaunchMode.PLAYTHROUGH)
        simulation = Mock(waiting_for_event=True)
        game.debug_dungeon_scene = simulation
        game._build_main_windows = Mock()
        game._refresh_playthrough_menu = Mock()
        game._save_to_slot = Mock()
        game.showing_field = True
        game.input_reader = Mock(poll=Mock(return_value=InputState()))
        game.playthrough_catalog = parse_playthrough({
            "format_version": 1, "menu": [], "events": [{
                "id": "sample.exit", "name": "退出", "commands": [
                    {"command": "set_flag", "flag_id": "sample.started"},
                    {"command": "force_field_move"},
                    {"command": "set_flag", "flag_id": "sample.continued"},
                ],
            }],
        })
        living, dead = game.party[:2]
        living.hp = 1
        living.poisoned = True
        dead.hp = 0
        self.assertTrue(game._start_simple_event("sample.exit"))
        game.update()
        self.assertIs(game.debug_dungeon_scene, simulation)
        self.assertIs(game.pending_screen_change, GameScreenChange.FORCE_FIELD_MOVE)
        for _ in range(2 * game.fade.frame_count):
            game.update()

        self.assertIsNone(game.debug_dungeon_scene)
        self.assertIsNone(game.event_runner)
        self.assertEqual(game.save_data.event_flags, {"sample.started"})
        self.assertEqual(living.hp, living.max_hp)
        self.assertFalse(living.poisoned)
        self.assertEqual(dead.hp, 0)
        game.bgm.play.assert_called_once_with(game._exploration_bgm_id())
        game._save_to_slot.assert_not_called()
        simulation.complete_event.assert_not_called()

    def test_switch_event_uses_the_current_catalog_and_previews_only_the_target(self):
        game = self._game_for_exploration_event(LaunchMode.PLAYTHROUGH)
        game.settings = Settings()
        game.fonts = FontResources()
        game._refresh_playthrough_menu = Mock()
        switch = {"command": "switch_event", "event_id": "sample.target"}
        skipped = {"command": "set_flag", "flag_id": "sample.skipped"}
        game.event_catalog = EventCatalog({
            "sample.run": EventDefinition("sample.run", (switch, skipped)),
            "sample.target": EventDefinition("sample.target", ({"command": "wait", "frames": 6},)),
        })
        self.assertTrue(game._start_field_event("sample.run", release_confirm=True))
        self.assertEqual(game.event_runner.event_id, "sample.target")
        self.assertTrue(game.event_release_confirm)
        for _ in range(6):
            game._update_event(InputState())
        self.assertIsNone(game.event_runner)
        self.assertNotIn("sample.skipped", game.save_data.event_flags)

        game.playthrough_catalog = parse_playthrough({
            "format_version": 1, "menu": [], "events": [
                {"id": "sample.run", "name": "入口", "commands": [switch, skipped]},
                {"id": "sample.target", "name": "会話", "commands": [
                    {"command": "branch", "condition": {"type": "flag_set", "flag_id": "sample.ready"},
                     "then": [{"command": "message", "text_ja": ["案内"]}], "else": [{"command": "end_event"}]},
                ]},
            ],
        })
        self.assertFalse(game._simple_event_has_action("sample.run"))
        game.save_data.event_flags.add("sample.ready")
        self.assertTrue(game._simple_event_has_action("sample.run"))
        self.assertTrue(game._start_simple_event("sample.run"))
        self.assertEqual(game.event_effect.lines, ("案内",))
        self.assertEqual(game.event_runner.event_id, "sample.target")

    def test_absent_member_skips_shared_and_direct_messages_without_wait_or_log(self):
        game = self._game_for_exploration_event(LaunchMode.PLAYTHROUGH)
        game.settings = Settings()
        game.fonts = FontResources()
        game._refresh_playthrough_menu = Mock()
        absent = next(record["name_en"] for record in load_mock_character_records()
                      if not game.party_system.contains(record["name_en"]))
        skipped = [
            {"command": "message", "message_id": "sample.skipped", "if_member": absent},
            {"command": "message", "text_ja": ["非表示"], "if_member": absent},
        ]
        game.playthrough_catalog = parse_playthrough({
            "format_version": 1, "menu": [], "events": [
                {"id": "sample.empty", "name": "空", "commands": skipped},
                {"id": "sample.visit", "name": "訪問", "commands": [
                    *skipped, {"command": "message", "text_ja": ["案内"], "if_member": "Fiora"},
                ]},
            ],
        })
        self.assertFalse(game._simple_event_has_action("sample.empty"))
        self.assertTrue(game._simple_event_has_action("sample.visit"))
        self.assertTrue(game._start_simple_event("sample.visit"))
        for _ in range(60):
            game._update_event(InputState())
        self.assertEqual(game.event_message.window.texts[0].text, "案内")
        self.assertFalse(game.save_data.logs)

    def test_simple_event_shows_main_message_then_direct_text(self):
        game = self._game_for_exploration_event(LaunchMode.PLAYTHROUGH)
        game.settings = Settings()
        game.fonts = FontResources()
        game.faces = object()
        game.character_face_positions = {}
        game.event_messages = EventMessageCatalog.from_records([{
            "message_id": "sample.welcome", "text_ja": ["ようこそ"], "text_en": [], "text_zhcn": [],
            "portrait_x": 0, "portrait_y": 0,
        }])
        game.playthrough_catalog = parse_playthrough({
            "format_version": 1, "menu": [], "events": [{
                "id": "sample.visit", "name": "訪問", "commands": [
                    {"command": "message", "message_id": "sample.welcome"},
                    {"command": "message", "text_ja": ["次の案内"]},
                ],
            }],
        })
        self.assertTrue(game._start_simple_event("sample.visit"))
        for _ in range(60):
            game._update_event(InputState())
        self.assertEqual(game.event_message.window.texts[0].text, "ようこそ")
        self.assertIsNotNone(game.event_message.face_position)
        game._update_event(InputState(confirm=InputButton(triggered=True)))
        self.assertEqual(game.event_effect.lines, ("次の案内",))
        self.assertEqual(game.save_data.logs, [{"message_id": "sample.welcome", "arguments": {}}])

    def test_simple_dungeon_event_waits_for_battle_then_resumes_until_field_exit(self) -> None:
        game = self._game_for_exploration_event(LaunchMode.PLAYTHROUGH)
        simulation = Mock(waiting_for_event=True)
        game.debug_dungeon_scene = simulation
        game.showing_field = True
        game.settings = Settings()
        game.fonts = FontResources()
        idle = InputState()
        confirm = InputState(confirm=InputButton(True, True))
        game.input_reader = Mock(poll=Mock(return_value=idle))
        game._begin_random_encounter = Mock()
        game._build_main_windows = Mock()
        game.event_catalog = EventCatalog(battles={"guard": ("SLIME",)})
        game.playthrough_catalog = parse_playthrough({
            "format_version": 1, "menu": [], "events": [{
                "id": "sample.guard", "name": "戦闘後に退出", "commands": [
                    {"command": "message", "text_ja": ["戦闘を始めます"]},
                    {"command": "start_battle", "battle_id": "guard"},
                    {"command": "message", "text_ja": ["勝利しました"]},
                    {"command": "force_field_move"},
                ],
            }],
        })
        self.assertTrue(game._start_simple_event("sample.guard"))
        for _ in range(60):
            game.update()
        game.input_reader.poll.return_value = confirm
        game.update()

        game._begin_random_encounter.assert_called_once_with()
        self.assertIsNotNone(game.suspended_field_event)
        simulation.complete_event.assert_not_called()

        game.input_reader.poll.return_value = idle
        game.battle_scene = Mock(return_bgm_start_sec=0.0)
        game._begin_battle_return(BattleResult.VICTORY)
        for _ in range(2 * game.battle_return_fade.frame_count):
            game.update()

        self.assertIsNone(game.suspended_field_event)
        self.assertEqual(game.event_effect.lines, ("勝利しました",))
        for _ in range(60):
            game.update()
        self.assertTrue(game.event_message.window.is_open)
        game.input_reader.poll.return_value = confirm
        game.update()
        game.input_reader.poll.return_value = idle
        game.update()
        self.assertIs(game.pending_screen_change, GameScreenChange.FORCE_FIELD_MOVE)
        for _ in range(2 * game.fade.frame_count):
            game.update()

        self.assertIsNone(game.debug_dungeon_scene)
        self.assertIsNone(game.event_runner)
        simulation.complete_event.assert_not_called()
        simulation.update.assert_not_called()

    def test_forced_field_move_rejects_blocked_arrival_before_fading(self) -> None:
        game = self._game_for_exploration_event(LaunchMode.NORMAL)
        origin = game.current_map
        target = replace(
            origin, map_id="destination",
            arrival_points=(MapArrivalPoint("gate", MapCell(3, 2), "left", False, None),),
            collision_rows=("00000", "00000", "00010", "00000", "00000"),
        )
        game.map_resources = Mock()
        game.map_resources.map.return_value = target
        game.pending_screen_change = None
        game.event_catalog = EventCatalog({"sample.exit": EventDefinition("sample.exit", (
            {"command": "force_field_move", "map_id": "destination", "arrival_id": "gate"},
        ))})
        self.assertTrue(game._start_field_event("sample.exit"))
        game._update_event(InputState())

        self.assertIs(game.current_map, origin)
        self.assertIsNone(game.pending_screen_change)
        self.assertIsNone(game.event_runner)
        game.alert.start.assert_called_once()

    def test_town_facilities_follow_event_order_and_leave_on_the_last_row(self) -> None:
        fonts = FontResources()
        choices = (
            FacilityChoice("救護施設"), FacilityChoice.shop("ぶきや"), FacilityChoice.shop("どうぐや"),
            FacilityChoice.shop("ぼうぐや"), FacilityChoice.shop("マシンショップ"), FacilityChoice("魔法陣"),
        )
        menu = FacilityChoiceOverlay(choices, fonts=fonts)
        self.assertEqual([(row.text, row.x, row.y) for row in menu.list_window.texts], [
            ("救護施設", 5, 0), ("武器屋", 36, 0),
            ("道具屋", 5, 4), ("防具屋", 36, 4),
            ("マシンショップ", 5, 8), ("魔法陣", 36, 8),
            ("外に出る", 5, 12),
        ])
        confirm = InputState(confirm=InputButton(triggered=True))
        self.assertEqual(menu.update(confirm), 0)
        for direction, key in ((Direction.RIGHT, 1), (Direction.DOWN, 3), (Direction.DOWN, 5),
                               (Direction.DOWN, menu.EXIT), (Direction.UP, 4)):
            menu.update(InputState(navigation=direction))
            self.assertEqual(menu.update(confirm), key)
        self.assertEqual(FacilityChoiceOverlay((), fonts=fonts).update(confirm), menu.EXIT)

        menu = FacilityChoiceOverlay((*choices, FacilityChoice("大学図書館")), fonts=fonts)
        self.assertEqual([(row.text, row.x, row.y) for row in menu.list_window.texts[-2:]], [
            ("大学図書館", 5, 12), ("外に出る", 36, 12),
        ])
        menu.update(InputState(navigation=Direction.UP))
        self.assertEqual(menu.update(confirm), 6)
        menu.update(InputState(navigation=Direction.RIGHT))
        self.assertEqual(menu.update(confirm), menu.EXIT)
        menu.update(InputState(navigation=Direction.LEFT))
        self.assertEqual(menu.update(confirm), 6)

    def test_town_facilities_skip_unavailable_choices_and_scroll_to_exit(self) -> None:
        choices = (FacilityChoice("鍛冶屋", False), FacilityChoice("まほうや")) * 7
        menu = FacilityChoiceOverlay(choices, fonts=FontResources())
        self.assertEqual(menu.cursor.selected_key, 1)
        for _ in range(7):
            menu.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(menu.cursor.selected_key, menu.EXIT)
        self.assertLessEqual(menu.list_window.y + menu.cursor.selected_target.y + 3, 59)
        menu.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(menu.cursor.selected_key, 1)
        self.assertEqual(menu.list_window.y, 42)

    def test_facility_choice_returns_after_recovery_and_shop_before_continuing_event(self) -> None:
        game = self._game_for_exploration_event(LaunchMode.PLAYTHROUGH)
        game.fonts = FontResources()
        game._refresh_playthrough_menu = Mock()
        game._begin_screen_change = Mock()
        game._finish_shop = Mock()
        game.fade = FadeThroughBlack(1)
        game.settings = Settings()
        game.faces = object()
        game.character_face_positions = {}
        game.event_messages = EventMessageCatalog.from_records([{
            "message_id": "common.message_1", "text_ja": ["回復完了"], "text_en": [], "text_zhcn": [],
        }])
        shop = Shop("TEST_SHOP", (), name_ja="くすりや", name_en="Pharmacy", personality=1)
        game.shops = (shop,)
        game.playthrough_catalog = parse_playthrough({
            "format_version": 1, "menu": [], "events": [{
                "id": "sample.town", "name": "街", "commands": [
                    {"command": "choose_facility", "facilities": [
                        {"command": "recover_party"},
                        {"command": "open_shop", "shop_key": shop.key,
                         "condition": {"type": "flag_set", "flag_id": "sample.open"}},
                    ]},
                    {"command": "set_flag", "flag_id": "sample.done"},
                ],
            }],
        })
        living, dead = game.party[:2]
        living.hp = 1
        living.poisoned = True
        dead.hp = dead.mp = 0
        confirm = InputState(confirm=InputButton(triggered=True))
        cancel = InputState(cancel=InputButton(triggered=True))

        self.assertTrue(game._start_simple_event("sample.town"))
        window = game.event_message.list_window
        self.assertIs(window.font, game.fonts.font_for(Language.JAPANESE, role=FontRole.LARGE))
        self.assertEqual([row.text for row in window.texts], ["救護施設", "外に出る"])
        self.assertEqual(dead.hp, 0)

        with patch("game.play_se") as play_se:
            game._update_event(confirm)
        play_se.assert_called_once_with("spell_healing2")
        self.assertEqual((living.hp, living.poisoned, dead.hp, dead.mp), (living.max_hp, False, dead.max_hp, dead.max_mp))
        self.assertEqual(game.event_effect, MessageEffect("common.message_1"))
        for _ in range(30):
            game._update_event(InputState())
        self.assertEqual(game.event_message.window.texts[0].text, "回復完了")
        self.assertNotIn("sample.done", game.save_data.event_flags)
        game.save_data.event_flags.add("sample.open")
        game._update_event(confirm)
        self.assertIsInstance(game.event_message, FacilityChoiceOverlay)
        self.assertNotIn("sample.done", game.save_data.event_flags)
        self.assertEqual([row.text for row in game.event_message.list_window.texts], ["救護施設", "くすりや", "外に出る"])
        game._update_event(InputState(navigation=Direction.RIGHT))
        game._update_event(confirm)
        self.assertIs(game.pending_shop, shop)
        self.assertIsNone(game.event_message)
        game._begin_screen_change.assert_called_once_with(GameScreenChange.OPEN_SHOP)

        game.pending_screen_change = GameScreenChange.CLOSE_SHOP
        game._apply_pending_screen_change()
        self.assertIsNone(game.event_message)
        game.fade.start()
        game.fade.update()
        game._update_fade()
        self.assertIsInstance(game.event_message, FacilityChoiceOverlay)
        self.assertEqual(game.event_message.cursor.selected_key, 1)
        self.assertNotIn("sample.done", game.save_data.event_flags)
        game._update_event(cancel)
        self.assertIn("sample.done", game.save_data.event_flags)
        self.assertIsNone(game.event_runner)

    def test_custom_facility_restores_same_row_after_recovery_changes_visible_choices(self) -> None:
        game = self._game_for_exploration_event(LaunchMode.PLAYTHROUGH)
        game.fonts = FontResources()
        game.settings = Settings()
        game.faces = object()
        game.character_face_positions = {}
        game.event_messages = EventMessageCatalog.from_records([{
            "message_id": "common.message_1", "text_ja": ["回復完了"], "text_en": [], "text_zhcn": [],
        }])
        church = {"command": "custom_facility", "name": "教会", "event_id": "sample.church"}
        game.playthrough_catalog = parse_playthrough({
            "format_version": 1, "menu": [], "events": [
                {"id": "sample.town", "name": "街", "commands": [
                    {"command": "choose_facility", "facilities": [
                        {"command": "recover_party", "condition": {"type": "any_member_dead"}},
                        church, dict(church),
                    ]},
                ]},
                {"id": "sample.church", "name": "治療", "commands": [
                    {"command": "recover_party", "show_message": True},
                    {"command": "set_flag", "flag_id": "sample.done"},
                    {"command": "end_event"},
                ]},
            ],
        })
        game.party[1].hp = 0
        confirm = InputState(confirm=InputButton(triggered=True))
        self.assertTrue(game._start_simple_event("sample.town"))
        game._update_event(InputState(navigation=Direction.DOWN))
        self.assertEqual(game.event_message.cursor.selected_key, 2)
        with patch("game.play_se") as play_se:
            game._update_event(confirm)
        play_se.assert_called_once_with("spell_healing2")
        self.assertEqual(game.party[1].hp, game.party[1].max_hp)
        self.assertEqual(game.event_effect, MessageEffect("common.message_1"))
        for _ in range(30):
            game._update_event(InputState())
        self.assertEqual(game.event_message.window.texts[0].text, "回復完了")
        self.assertNotIn("sample.done", game.save_data.event_flags)
        game._update_event(confirm)
        self.assertIn("sample.done", game.save_data.event_flags)
        self.assertEqual([choice.name for choice in game.event_message.choices], ["教会", "教会"])
        self.assertEqual(game.event_message.cursor.selected_key, 1)

    def test_hideout_facility_requires_unlock_and_returns_after_cancel_or_confirm(self) -> None:
        game = self._game_for_exploration_event(LaunchMode.PLAYTHROUGH)
        game._refresh_playthrough_menu = Mock()
        game.settings = Settings()
        game.fonts = FontResources()
        game.faces = object()
        game.texts = self._trial_party_texts()
        game.playthrough_catalog = parse_playthrough({
            "format_version": 1, "menu": [], "events": [
                {"id": "sample.unlock", "name": "解放", "commands": [
                    {"command": "set_flag", "flag_id": "progress.hideout_enabled"},
                ]},
                {"id": "sample.town", "name": "街", "commands": [
                    {"command": "choose_facility", "facilities": [
                        {"command": "recover_party"},
                        {"command": "open_trial_party", "condition": {
                            "type": "flag_set", "flag_id": "progress.hideout_enabled",
                        }},
                    ]},
                ]},
            ],
        })
        confirm = InputState(confirm=InputButton(triggered=True))
        cancel = InputState(cancel=InputButton(triggered=True))
        self.assertTrue(game._start_simple_event("sample.town"))
        self.assertEqual([row.text for row in game.event_message.list_window.texts], ["救護施設", "外に出る"])
        game._update_event(cancel)

        self.assertTrue(game._start_simple_event("sample.unlock"))
        self.assertTrue(game._start_simple_event("sample.town"))
        game._update_event(InputState(navigation=Direction.RIGHT))
        for action in ("cancel", "confirm"):
            self.assertEqual([row.text for row in game.event_message.list_window.texts], ["救護施設", "アジト", "外に出る"])
            game._update_event(confirm)
            self.assertIsInstance(game.event_message, TrialPartyOverlay)
            game.event_message.cursor.select_key(action)
            game._update_event(confirm)
            self.assertIsInstance(game.event_message, FacilityChoiceOverlay)
            self.assertEqual(game.event_message.cursor.selected_key, 1)
        game._update_event(cancel)
        self.assertIsNone(game.event_runner)

    def test_simple_blacksmith_skips_without_ore_and_unlocks_facility_shop_after_forging(self) -> None:
        game = game_for(None)
        game.launch_mode = LaunchMode.PLAYTHROUGH
        game.bgm = Mock()
        game.selected_member_index = 0
        game._refresh_playthrough_menu = Mock()
        game.alert = Mock()
        game.settings = Settings()
        game.fonts = FontResources()
        game.faces = object()
        game.palette_shifter = Mock()
        game.texts = TextCatalog.from_records([
            *load_fixture_records("texts.json"),
            {"text_key": "blacksmith.choose_ore", "text_ja": "鉱石を選ぶ"},
            {"text_key": "blacksmith.choose_product", "text_ja": "製造品を選ぶ"},
            {"text_key": "blacksmith.forged", "text_ja": "できあがった"},
        ])
        game.spells = load_mock_spells()
        items, skills = load_mock_items(), load_mock_skills()
        game.party = load_mock_party(items, skills, character_keys=("Fiora",))
        ore = replace(items["POTION"], key="RED ORE", names={"name_ja": "赤い鉱石"})
        spear = replace(
            items["DAGGER"], key="FIRE SPEAR", names={"name_ja": "炎の槍"}, use_spell_key="HEALING1",
        )
        ring = replace(items["ROBE"], key="FLAME RING", names={"name_ja": "炎の指輪"})
        items.update({item.key: item for item in (ore, spear, ring)})
        game.inventory_system = InventorySystem(items)
        (departed_member,) = load_mock_party(items, skills, character_keys=("Elika",))
        departed_member.equipment = departed_member.equipment.replaced({EquipmentSlot.RIGHT: spear})
        game.party_system = PartySystem(
            character_records=load_mock_character_records(),
            items=items, skills=skills, active_party=game.party,
            character_states={departed_member.definition.key: departed_member},
        )
        game.character_states = game.party_system.character_states
        shop = Shop(BLACKSMITH_SHOP_KEY, (spear, ring), name_ja="つくったぶき", personality=2)
        game.shops = (shop,)
        game.playthrough_catalog = parse_playthrough({
            "format_version": 1, "menu": [], "events": [{
                "id": "sample.blacksmith", "name": "鍛冶屋", "commands": [
                    {"command": "open_blacksmith"},
                    {"command": "open_shop", "shop_key": shop.key},
                    {"command": "set_flag", "flag_id": "sample.done"},
                ],
            }, {
                "id": "sample.facilities", "name": "街", "commands": [
                    {"command": "choose_facility", "facilities": [
                        {"command": "open_blacksmith"},
                        {"command": "open_shop", "shop_key": shop.key},
                    ]},
                    {"command": "set_flag", "flag_id": "sample.done"},
                ],
            }],
        })
        self.assertTrue(game._start_simple_event("sample.blacksmith"))
        self.assertIsNone(game.event_runner)
        self.assertIn("sample.done", game.save_data.event_flags)
        game._begin_screen_change.assert_not_called()
        game.bgm.play_once_then.assert_not_called()
        game.save_data.event_flags.clear()

        confirm = InputState(confirm=InputButton(triggered=True))
        cancel = InputState(cancel=InputButton(triggered=True))
        self.assertTrue(game._start_simple_event("sample.facilities"))
        self.assertEqual([target.selectable for target in game.event_message.cursor.targets], [False, False, True])
        self.assertEqual([row.color for row in game.event_message.list_window.texts[:2]], [DISABLED_COLOR, DISABLED_COLOR])
        game._update_event(cancel)
        game.save_data.event_flags.clear()

        self.assertTrue(game.inventory_system.add(ore, 3))
        self.assertTrue(game.inventory_system.add(spear))
        self.assertTrue(game._start_simple_event("sample.facilities"))
        self.assertEqual([target.selectable for target in game.event_message.cursor.targets], [True, False, True])
        game._update_event(confirm)
        game._update_event(confirm)
        overlay = game.event_message
        self.assertEqual(
            [
                (window.x, window.y, window.width, window.height)
                for window in (
                    overlay.product_prompt, overlay.window, overlay.item_info_window,
                    overlay.party_panel.window,
                )
            ],
            [(0, 0, 64, 7), (0, 7, 32, 40), (31, 7, 33, 40), (0, 47, 64, 13)],
        )
        self.assertIs(
            overlay.product_prompt.font,
            game.fonts.font_for(Language.JAPANESE, role=FontRole.LARGE),
        )
        self.assertEqual(
            [(row.y, row.text) for row in overlay.product_prompt.texts],
            [(2, "製造品を選ぶ")],
        )
        self.assertEqual(
            [(row.x, row.y, row.text) for row in overlay.window.texts],
            [(6, 2, "炎の槍"), (6, 5, "炎の指輪"), (4, 32, "２こ　もっています")],
        )
        self.assertEqual([target.y for target in overlay.cursor.targets], [2, 5])
        self.assertEqual(overlay.party_panel.party, game.party)
        self.assertIs(overlay.party_panel.faces, game.faces)
        self.assertIs(overlay.party_panel.palette_shifter, game.palette_shifter)
        with (
            patch("ui.window.Window.draw", autospec=True) as draw_window,
            patch.object(overlay.party_panel, "draw") as draw_party,
        ):
            overlay.draw()
            draw_party.assert_called_once_with(spear)
            self.assertIn(call(overlay.party_panel.window), draw_window.call_args_list)
        spear_lines = item_detail_lines(spear, game.spells, overlay.localizer, game.texts)
        self.assertEqual(
            tuple(row.text for row in overlay.item_info_window.texts),
            tuple(filter(None, spear_lines)),
        )
        game._update_event(cancel)
        self.assertIsNone(overlay.item_info_window)
        self.assertFalse(any(row.y == 32 for row in overlay.window.texts))
        self.assertEqual(game.inventory_system.quantity(ore), 3)
        self.assertFalse(game.save_data.forged_item_keys)
        game._update_event(confirm)
        game._update_event(InputState(navigation=Direction.DOWN))
        self.assertIs(overlay.cursor.selected_key, ring)
        self.assertEqual(
            [row.text for row in overlay.window.texts if row.y == 32],
            ["０こ　もっています"],
        )
        with patch("ui.window.Window.draw"), patch.object(overlay.party_panel, "draw") as draw_party:
            overlay.draw()
            draw_party.assert_called_once_with(ring)
        ring_lines = item_detail_lines(ring, game.spells, overlay.localizer, game.texts)
        self.assertEqual(
            tuple(row.text for row in overlay.item_info_window.texts),
            tuple(filter(None, ring_lines)),
        )
        game.bgm.play_once_then.assert_not_called()
        game._update_event(confirm)
        self.assertIsNotNone(overlay.result)
        jingle = call(ANY, PLAYTHROUGH_BGM_ID, restart=True)
        self.assertEqual(game.bgm.play_once_then.call_args_list, [jingle])
        self.assertEqual(game.inventory_system.quantity(ore), 2)
        self.assertEqual(game.inventory_system.quantity(ring), 1)
        game._begin_screen_change.assert_not_called()
        for _ in range(60):
            game._update_event(InputState())
        self.assertEqual(
            [row.text for row in overlay.result.window.texts], ["炎の指輪", "できあがった"],
        )
        game._update_event(confirm)
        self.assertEqual(game.bgm.play_once_then.call_args_list, [jingle])

        game._update_event(confirm)
        self.assertEqual(
            tuple(target.key for target in game.event_message.cursor.targets), (spear,),
        )
        game._update_event(confirm)
        self.assertEqual(game.inventory_system.quantity(ore), 1)
        self.assertEqual(game.inventory_system.quantity(spear), 2)
        self.assertEqual(game.bgm.play_once_then.call_args_list, [jingle, jingle])
        for _ in range(60):
            game._update_event(InputState())
        game._update_event(confirm)

        self.assertIsInstance(game.event_message, FacilityChoiceOverlay)
        self.assertEqual([target.selectable for target in game.event_message.cursor.targets], [False, True, True])
        game._update_event(confirm)
        self.assertIs(game.pending_shop, shop)
        self.assertIsNone(game.event_message)
        game._begin_screen_change.assert_called_once_with(GameScreenChange.OPEN_SHOP)
        self.assertNotIn("sample.done", game.save_data.event_flags)

    def _game_for_playthrough_replacement(self) -> Game:
        game = game_for(None)
        game.launch_mode = LaunchMode.PLAYTHROUGH
        game.save_data.departure_locked_character_keys.add("Cerion")
        game.selected_member_index = 0
        game._refresh_playthrough_menu = Mock()
        items, skills = load_mock_items(), load_mock_skills()
        game.party = load_mock_party(
            items, skills, character_keys=("Fiora", "Cerion", "Liza", "Kasumi"),
        )
        game.party_system = PartySystem(
            character_records=load_mock_character_records(),
            items=items, skills=skills, active_party=game.party,
        )
        game.character_states = game.party_system.character_states
        game.inventory_system = InventorySystem(items)
        game.settings = Settings()
        game.fonts = FontResources()
        game.texts = TextCatalog.from_records([
            {"text_key": "event.join_party.joined", "text_ja": "$MEMBER$がパーティに加わった！"},
            {"text_key": EVENT_SUB_PC_LIMIT_TEXT_KEY, "text_ja": "これ以上仲間を増やせません"},
            {"text_key": "event.leave_party.left", "text_ja": "$MEMBER$と別れた"},
            {"text_key": "event.join_party.abandon", "text_ja": "あきらめる"},
            {"text_key": "event.join_party.dismiss", "text_ja": "$MEMBER$と別れる"},
        ])
        game.playthrough_catalog = parse_playthrough({
            "format_version": 1, "menu": [], "events": [{
                "id": "sample.join", "name": "仲間を加える", "commands": [
                    {"command": "join_party", "character_key": "Grim"},
                    {"command": "set_flag", "flag_id": "sample.done"},
                ],
            }],
        })

        return game

    def test_liza_refuses_replacement_after_invasion_report_then_another_member_can_leave(self) -> None:
        game = self._game_for_playthrough_replacement()
        game.save_data.event_flags.add("valens.event_1")
        game.faces = object()
        game.character_face_positions = {"Liza": FacePosition(0, 0)}
        key = "sub_pc.liza.leave_disabled"
        game.event_messages = EventMessageCatalog.from_records([
            {"message_id": key, "portrait_character_key": "Liza",
             "text_ja": ["テスト"], "text_en": [], "text_zhcn": []},
        ])
        original_party = game.party
        confirm = InputState(confirm=InputButton(triggered=True))
        down = InputState(navigation=Direction.DOWN)
        self.assertTrue(game._start_simple_event("sample.join"))
        for _ in range(60):
            game._update_event(InputState())
        game._update_event(down)
        game._update_event(confirm)
        self.assertEqual(game.event_message.message_id, key)
        self.assertEqual(game.event_message.portrait_character_key, "Liza")
        self.assertEqual(game.save_data.logs[0]["message_id"], key)
        self.assertEqual(game.party, original_party)
        self.assertNotIn("Grim", game.character_states)
        self.assertIsNone(game.character_states["Liza"].departure_level)
        for _ in range(60):
            game._update_event(InputState())
        game._update_event(confirm)
        for _ in range(60):
            game._update_event(InputState())
        self.assertNotIn("sample.done", game.save_data.event_flags)
        game._update_event(down)
        game._update_event(down)
        game._update_event(confirm)
        self.assertEqual([m.definition.key for m in game.party], ["Fiora", "Cerion", "Liza", "Grim"])

    def test_playthrough_sub_pc_limit_choices_abandon_or_replace_a_member(self) -> None:
        game = self._game_for_playthrough_replacement()
        self.assertTrue(game._start_simple_event("sample.join"))
        original_party = game.party
        for _ in range(60):
            game._update_event(InputState())
        overlay = game.event_message
        self.assertEqual(overlay.message.window.texts[0].text, "これ以上仲間を増やせません")
        self.assertEqual(overlay.choice_window.pixel_height, 64)
        self.assertEqual([text.text for text in overlay.choice_window.texts], [
            "あきらめる", "ライザと別れる", "カスミと別れる",
        ])
        confirm = InputState(confirm=InputButton(triggered=True, held=True))
        game._update_event(confirm)
        self.assertIsNone(game.event_runner)
        self.assertIsNone(game.last_event_error)
        self.assertEqual(game.party, original_party)
        self.assertNotIn("Grim", game.character_states)
        self.assertFalse(game.save_data.event_flags)

        self.assertTrue(game._start_simple_event("sample.join"))
        for _ in range(60):
            game._update_event(InputState())
        game._update_event(InputState(navigation=Direction.DOWN))
        game._update_event(confirm)
        for _ in range(60):
            game._update_event(InputState())
        self.assertEqual(game.event_message.window.texts[0].text, "ライザと別れた")
        game._update_event(confirm)
        for _ in range(60):
            game._update_event(InputState())
        self.assertEqual(game.event_message.window.texts[0].text, "グリムがパーティに加わった！")
        game._update_event(confirm)
        self.assertIsNone(game.event_runner)
        self.assertIsNone(game.last_event_error)
        self.assertEqual([m.definition.key for m in game.party], ["Fiora", "Cerion", "Kasumi", "Grim"])
        self.assertIsNotNone(game.character_states["Liza"].departure_level)
        self.assertEqual(game.save_data.event_flags, {"sample.done"})

    @patch("ui.trial_party.play_se")
    def test_hideout_cancel_checks_pending_gear_and_keeps_edits_when_declined(self, _play_se: Mock) -> None:
        game = self._game_for_exploration_event(LaunchMode.PLAYTHROUGH)
        game._refresh_playthrough_menu = Mock()
        game.settings = Settings()
        game.fonts = FontResources()
        game.faces = object()
        game.texts = self._trial_party_texts()
        game.playthrough_catalog = parse_playthrough({
            "format_version": 1, "menu": [], "events": [{
                "id": "sample.town", "name": "街", "commands": [
                    {"command": "set_flag", "flag_id": "progress.hideout_enabled"},
                    {"command": "choose_facility", "facilities": [{"command": "open_trial_party"}]},
                ],
            }],
        })
        confirm = InputState(confirm=InputButton(triggered=True))
        back = InputState(cancel=InputButton(triggered=True))
        self.assertTrue(game._start_simple_event("sample.town"))
        game._update_event(confirm)
        overlay = game.event_message
        original_message = overlay.message_window.texts
        original_equipment = game.party[0].equipment
        game._update_event(confirm)
        overlay.action_window.cursor.select_key("remove")
        game._update_event(confirm)
        game._update_event(back)
        game._update_event(back)
        self.assertEqual(overlay.cursor.selected_key, "cancel")
        self.assertIsNone(overlay.confirmation_window)

        for decline in ("no", "back"):
            game._update_event(confirm)
            self.assertFalse(overlay.cursor.active)
            self.assertEqual([row.text for row in overlay.message_window.texts], [
                "元のパーティ状態に戻します", "よろしいですか？",
            ])
            choice = overlay.confirmation_window
            self.assertEqual([row.text for row in choice.texts], ["はい", "いいえ"])
            self.assertEqual(choice.cursor.selected_key, "yes")
            if decline == "no":
                game._update_event(InputState(navigation=Direction.DOWN))
                self.assertEqual(choice.cursor.selected_key, "no")
                game._update_event(confirm)
            else:
                game._update_event(back)
            self.assertIs(game.event_message, overlay)
            self.assertIsNone(overlay.confirmation_window)
            self.assertTrue(overlay.cursor.active)
            self.assertEqual(overlay.cursor.selected_key, "cancel")
            self.assertEqual(overlay.message_window.texts, original_message)
            self.assertFalse(any(row.x == SLOT_ITEM_X for row in overlay.detail_window.texts))

        overlay.cursor.select_key("Fiora")
        game._update_event(confirm)
        self.assertEqual(overlay.action_window.texts[1].text, "そうびをもどす")
        overlay.action_window.cursor.select_key("remove")
        game._update_event(confirm)
        game._update_event(back)
        game._update_event(back)
        game._update_event(confirm)
        self.assertIsInstance(game.event_message, FacilityChoiceOverlay)
        self.assertEqual(game.party[0].equipment, original_equipment)

    @patch("ui.trial_party.play_se")
    def test_trial_party_overlay_keeps_fixed_slots_and_commits_only_on_confirmation(self, play_se: Mock) -> None:
        game = game_for(None)
        game.launch_mode = LaunchMode.PLAYTHROUGH
        game.selected_member_index = 0
        game._refresh_playthrough_menu = Mock()
        game.alert = Mock()
        items, skills = load_mock_items(), load_mock_skills()
        members = load_mock_party(
            items, skills, character_keys=("Fiora", "Elika", "Cerion", "Cress", "Sylpha", "Liza", "Iris"),
        )
        game.party = members[:5]
        for member in members[5:]:
            member.record_departure()
        iris = members[6]
        previous_max_hp = iris.max_hp
        game.save_data.experience = required_experience_for_level(8)
        game.save_data.party_member_limit = 5
        game.save_data.departure_locked_character_keys.update({"Elika", "Cerion", "Iris"})
        game.save_data.hideout_eligible_character_keys.update(
            member.definition.key for member in members if member.definition.key != "Cerion"
        )
        game.party_system = PartySystem(
            character_records=load_mock_character_records(), items=items, skills=skills,
            active_party=game.party, character_states={m.definition.key: m for m in members},
        )
        game.character_states = game.party_system.character_states
        game.inventory_system = InventorySystem(items)
        game.spells = load_mock_spells()
        game.settings = Settings()
        game.fonts = FontResources()
        game.faces = object()
        game.palette_shifter = None
        game.texts = self._trial_party_texts()
        game.playthrough_catalog = parse_playthrough({
            "format_version": 1, "menu": [], "events": [{
                "id": "sample.trial", "name": "試練の編成", "commands": [
                    {"command": "open_trial_party"},
                    {"command": "set_flag", "flag_id": "sample.done"},
                ],
            }],
        })
        confirm = InputState(confirm=InputButton(triggered=True, held=True))
        original_party = game.party
        for action in ("cancel", "confirm"):
            play_se.reset_mock()
            game.save_data.event_flags.discard("sample.done")
            self.assertTrue(game._start_simple_event("sample.trial"))
            overlay = game.event_message
            self.assertEqual(overlay.cursor.selected_key, "Fiora")
            placements = overlay.candidate_window.texts
            self.assertEqual(
                [line.text for line in overlay.message_window.texts],
                ["パーティを編成してください", "５人まで編成できます"],
            )
            names = {text.text: text for text in placements if not text.text.isdecimal()}
            self.assertEqual(set(names), {
                "フィオラ", "エリカ", "クレス", "シルファ", "ライザ", "イリス", "かくてい", "キャンセル",
            })
            for name in ("フィオラ", "エリカ", "イリス"):
                self.assertEqual(names[name].color, POSITIVE_COLOR)
            for name in ("クレス", "シルファ", "ライザ"):
                self.assertEqual(names[name].color, DEFAULT_TEXT_COLOR)
            self.assertEqual(
                {(text.text, text.x + 2, text.y) for text in placements if text.text.isdecimal()},
                {(number, names[name].x, names[name].y) for number, name in (
                    ("１", "フィオラ"), ("２", "エリカ"), ("４", "クレス"), ("５", "シルファ"),
                )},
            )
            self.assertEqual(overlay.detail_window.texts[0].text, "フィオラ")
            game.alert.start.reset_mock()
            game._update_event(InputState(navigation=Direction.RIGHT))
            self.assertEqual(overlay.cursor.selected_key, "Elika")
            self.assertEqual(overlay.detail_window.texts[0].text, "エリカ")
            game._update_event(confirm)
            self.assertFalse(overlay.action_window.cursor.targets[0].selectable)
            back = InputState(cancel=InputButton(triggered=True))
            game._update_event(back)
            overlay.cursor.select_key("Iris")
            game._update_event(confirm)
            self.assertFalse(overlay.action_window.cursor.targets[0].selectable)
            game._update_event(back)

            overlay.cursor.select_key("confirm")
            game._update_event(confirm)
            game.alert.start.assert_called_once_with()
            overlay.cursor.select_key("Sylpha")
            game._update_event(confirm)
            play_se.assert_not_called()
            game._update_event(confirm)
            play_se.assert_called_once_with(EQUIP_SE_ID)
            self.assertEqual(overlay.cursor.selected_key, "Sylpha")
            overlay.cursor.select_key("Iris")
            game._update_event(confirm)
            play_se.assert_called_once_with(EQUIP_SE_ID)
            game._update_event(confirm)
            self.assertEqual(play_se.call_args_list, [call(EQUIP_SE_ID), call(EQUIP_SE_ID)])
            self.assertEqual(overlay.cursor.selected_key, "confirm")
            preview_hp = (iris.hp, iris.max_hp)
            self.assertGreater(preview_hp[1], previous_max_hp)
            self.assertEqual(game.party, original_party)
            overlay.cursor.select_key(action)
            game._update_event(confirm)
            if action == "cancel":
                self.assertIs(game.event_message, overlay)
                self.assertNotIn("sample.done", game.save_data.event_flags)
                self.assertEqual(overlay.confirmation_window.cursor.selected_key, "yes")
                game._update_event(confirm)
                self.assertEqual(game.party, original_party)
            else:
                self.assertEqual((game.party[-1].hp, game.party[-1].max_hp), preview_hp)
            self.assertEqual(play_se.call_count, 2)
            self.assertEqual(game.save_data.event_flags, {"sample.done"})
            self.assertIsNone(game.event_message)

        self.assertEqual([m.definition.key for m in game.party], ["Fiora", "Elika", "Cerion", "Cress", "Iris"])
        self.assertIsNotNone(game.character_states["Sylpha"].departure_level)
        self.assertIsNone(iris.departure_level)
        self.assertEqual(game.save_data.departure_locked_character_keys, {"Elika", "Cerion", "Iris"})

    @patch("ui.trial_party.play_se")
    def test_trial_party_back_button_keeps_a_selected_locked_companion(self, _play_se: Mock) -> None:
        game = self._game_for_exploration_event(LaunchMode.PLAYTHROUGH)
        game._refresh_playthrough_menu = Mock()
        game.save_data.party_member_limit = 5
        game.save_data.departure_locked_character_keys.add("Elika")
        game.settings = Settings()
        game.fonts = FontResources()
        game.faces = object()
        game.texts = self._trial_party_texts()
        game.playthrough_catalog = parse_playthrough({
            "format_version": 1, "menu": [], "events": [
                {"id": "sample.leave", "name": "エリカ離脱", "commands": [
                    {"command": "set_flag", "flag_id": "progress.hideout_enabled"},
                    {"command": "leave_party", "character_key": "Elika", "hide_leave_message": True},
                ]},
                {"id": "sample.trial", "name": "試練の編成", "commands": [
                    {"command": "open_trial_party"},
                    {"command": "set_flag", "flag_id": "sample.done"},
                ]},
            ],
        })
        confirm = InputState(confirm=InputButton(triggered=True, held=True))
        self.assertTrue(game._start_simple_event("sample.leave"))
        current_party = game.party
        self.assertEqual(len(current_party), 5)
        self.assertFalse(game.party_system.contains("Elika"))
        self.assertTrue(game._start_simple_event("sample.trial"))
        overlay = game.event_message
        elika = next(text for text in overlay.candidate_window.texts if text.text == "エリカ")
        self.assertEqual(elika.color, POSITIVE_COLOR)
        overlay.cursor.select_key("confirm")
        game._update_event(confirm)
        self.assertIs(game.event_message, overlay)
        self.assertEqual(game.party, current_party)
        self.assertNotIn("sample.done", game.save_data.event_flags)

        overlay.cursor.select_key("Dain")
        game._update_event(confirm)
        game._update_event(confirm)
        overlay.cursor.select_key("Elika")
        game._update_event(confirm)
        game._update_event(confirm)
        self.assertEqual(overlay.cursor.selected_key, "confirm")
        self.assertEqual(game.party, current_party)
        back = InputState(cancel=InputButton(triggered=True, held=True))
        game._update_event(back)
        self.assertEqual(overlay.cursor.selected_key, "cancel")
        game._update_event(confirm)
        game._update_event(InputState(navigation=Direction.DOWN))
        game._update_event(confirm)
        self.assertIs(game.event_message, overlay)
        self.assertTrue(overlay.cursor.active)
        expected_party = (*current_party[:-1], game.character_states["Elika"])
        overlay.cursor.select_key("confirm")
        game._update_event(confirm)
        self.assertIsNone(game.event_runner)
        self.assertEqual(game.party, expected_party)
        self.assertIn("Elika", game.save_data.departure_locked_character_keys)
        self.assertIn("sample.done", game.save_data.event_flags)

    @patch("ui.trial_party.play_se")
    def test_hideout_displays_locked_ragna_and_allows_the_sixth_member(self, _play_se: Mock) -> None:
        game = self._game_for_exploration_event(LaunchMode.PLAYTHROUGH)
        game._refresh_playthrough_menu = Mock()
        game.save_data.party_member_limit = 5
        game.save_data.departure_locked_character_keys.add("Ragna")
        game.settings = Settings()
        game.fonts = FontResources()
        game.faces = object()
        game.texts = self._trial_party_texts()
        game.playthrough_catalog = parse_playthrough({
            "format_version": 1, "menu": [], "events": [
                {"id": "sample.setup", "name": "試練クリア", "commands": [
                    {"command": "set_flag", "flag_id": "progress.hideout_enabled"},
                    {"command": "leave_party", "character_key": "Dain", "hide_leave_message": True},
                    {"command": "set_party_member_limit", "limit": 6},
                ]},
                {"id": "sample.trial", "name": "アジトの編成", "commands": [
                    {"command": "open_trial_party"},
                ]},
            ],
        })
        dain = game.character_states["Dain"]
        dain.formation_row = FormationRow.BACK
        self.assertTrue(game._start_simple_event("sample.setup"))
        original_party = game.party

        self.assertTrue(game._start_simple_event("sample.trial"))
        overlay = game.event_message
        placements = overlay.candidate_window.texts
        original_message = overlay.message_window.texts
        self.assertEqual(original_message[-1].text, "６人まで編成できます")
        ragna = next(placement for placement in placements if placement.text == "ラグナ")
        self.assertEqual(ragna.color, POSITIVE_COLOR)
        self.assertIn(("２", ragna.x - 2, ragna.y), {(text.text, text.x, text.y) for text in placements})
        confirm = InputState(confirm=InputButton(triggered=True, held=True))
        overlay.cursor.select_key("Ragna")
        game._update_event(confirm)
        self.assertFalse(overlay.action_window.cursor.targets[0].selectable)
        game._update_event(InputState(cancel=InputButton(triggered=True)))
        overlay.cursor.select_key("Dain")
        game._update_event(confirm)
        game._update_event(confirm)
        self.assertEqual(overlay.cursor.selected_key, "confirm")
        self.assertEqual(game.party, original_party)
        self.assertEqual(overlay.message_window.texts, original_message)
        self.assertEqual(overlay.detail_window.texts[0].text, "ダイン（ひかえ）")
        dain_name = next(placement for placement in overlay.candidate_window.texts if placement.text == "ダイン")
        self.assertIn(
            ("６", dain_name.x - 2, dain_name.y),
            {(text.text, text.x, text.y) for text in overlay.candidate_window.texts},
        )
        game._update_event(confirm)
        self.assertEqual(game.party, (
            original_party[0], game.character_states["Ragna"],
            *(member for member in original_party[1:] if member.definition.key != "Ragna"), dain,
        ))
        self.assertTrue(game.party_system.contains("Ragna"))
        self.assertIs(dain.formation_row, FormationRow.BACK)
        self.assertIsNone(game.event_runner)

    @patch("ui.trial_party.play_se")
    def test_hideout_shows_fifteen_members_and_commits_gear_with_the_roster(self, play_se: Mock) -> None:
        game = self._game_for_exploration_event(LaunchMode.PLAYTHROUGH)
        game._refresh_playthrough_menu = Mock()
        game.settings = Settings()
        game.fonts = FontResources()
        game.faces = object()
        game.texts = self._trial_party_texts()
        items, skills = load_mock_items(), load_mock_skills()
        records = load_mock_character_records()
        keys = tuple(record["name_en"] for record in records[:15])
        members = load_mock_party(items, skills, character_keys=keys)
        game.party = members[:6]
        for member in members[6:]:
            member.record_departure()
        game.party_system = PartySystem(
            character_records=records, items=items, skills=skills,
            active_party=game.party, character_states={m.definition.key: m for m in members},
        )
        game.character_states = game.party_system.character_states
        original_party = game.party
        game.save_data.hideout_eligible_character_keys.update(keys)
        ragna, liza = (game.character_states[key] for key in ("Ragna", "Liza"))
        liza.proficiency(ProficiencyKind.KNIFE).level = 9
        liza.proficiency(ProficiencyKind.SHIELD).level = 2
        mystic = liza.proficiency(ProficiencyKind.MYSTIC)
        mystic.aptitude = ProficiencyAptitude.FAVORED
        mystic.level = 9
        cap = items["LEATHER CAP"]
        fixed_weapon = ragna.equipment.item_at(EquipmentSlot.RIGHT)
        liza_equipment = liza.equipment
        self.assertEqual(len(liza_equipment.equipped_items()), 3)
        game.inventory_system = InventorySystem(items, {cap.key: 1})
        self.assertTrue(game.inventory_system.equip(ragna, EquipmentSlot.HEAD, cap))
        game.playthrough_catalog = parse_playthrough({
            "format_version": 1, "menu": [], "events": [{
                "id": "sample.trial", "name": "アジトの編成", "commands": [
                    {"command": "open_trial_party"},
                ],
            }],
        })
        confirm = InputState(confirm=InputButton(triggered=True))
        back = InputState(cancel=InputButton(triggered=True))
        for commit in (False, True):
            self.assertTrue(game._start_simple_event("sample.trial"))
            overlay = game.event_message
            roster = [target for target in overlay.cursor.targets if target.key in keys]
            self.assertEqual(len(roster), 15)
            self.assertEqual(len({target.x for target in roster}), 3)
            self.assertEqual(sorted({target.y * 4 for target in roster}), [4, 16, 28, 40, 52])
            commands = [target for target in overlay.cursor.targets if target.key in ("confirm", "cancel")]
            self.assertEqual([target.y * 4 for target in commands], [68, 68])
            self.assertLess(roster[-1].y * 4 + 12, commands[0].y * 4)
            self.assertLess(commands[0].y * 4 + 12, overlay.candidate_window.pixel_height)
            self.assertEqual(overlay.message_window.pixel_height, 48)
            self.assertEqual({text.y * 4 for text in overlay.message_window.texts}, {8, 24})
            self.assertEqual(overlay.message_window.pixel_height, overlay.candidate_window.pixel_y)
            self.assertEqual(overlay.candidate_window.pixel_y + overlay.candidate_window.pixel_height, overlay.detail_window.pixel_y)
            self.assertEqual(overlay.detail_window.pixel_y + overlay.detail_window.pixel_height, 240)
            self.assertFalse(overlay.candidate_window.transparent or overlay.detail_window.transparent)
            self.assertFalse(overlay.action_window.transparent)
            self.assertEqual(
                overlay.action_window.pixel_x + overlay.action_window.pixel_width,
                overlay.detail_window.pixel_x + overlay.detail_window.pixel_width,
            )
            self.assertEqual(
                overlay.action_window.pixel_y + overlay.action_window.pixel_height,
                overlay.detail_window.pixel_y + overlay.detail_window.pixel_height,
            )
            slot_icons = [text for text in overlay.detail_window.texts if text.x == SLOT_ICON_X]
            self.assertEqual([text.y * 4 for text in slot_icons], [44, 56, 68, 80, 92])
            self.assertEqual(
                [text.text for text in slot_icons],
                ["%RIGHT%：", "%LEFT%：", "%BODY%：", "%HEAD%：", "%ARM%："],
            )
            self.assertNotIn("固定", {text.text for text in overlay.detail_window.texts})

            overlay.cursor.select_key("Liza")
            game._update_event(confirm)
            self.assertEqual(overlay.action_window.cursor.selected_key, "remove")
            self.assertEqual(
                [text.text for text in overlay.action_window.texts],
                ["くわえる", "そうびをはずす", "ステータスをみる", "もどる"],
            )
            self.assertEqual(
                [text.text for text in overlay.detail_window.texts[:3]],
                [
                    "ライザ",
                    f"ＨＰ　{pad(liza.hp, 3)}／{pad(liza.max_hp, 3)}",
                    f"ＭＰ　{pad(liza.mp, 3)}／{pad(liza.max_mp, 3)}",
                ],
            )
            liza_details = overlay.detail_window.texts
            liza_empty_details = tuple(text for text in liza_details if text.x != SLOT_ITEM_X)
            if not commit:
                with patch("pyxel.blt") as blt, patch("pyxel.text") as text:
                    overlay._draw_profile(liza)
                self.assertEqual(blt.call_args_list[0].args[:2], (12, overlay.detail_window.pixel_y + 8))
                schools = (ProficiencyKind.MYSTIC, ProficiencyKind.SACRED, ProficiencyKind.NETHER)
                self.assertEqual(
                    [args.args[3:5] for args in blt.call_args_list[-3:]],
                    [(TEXT_ICONS[f"%{kind.name}%"].u, TEXT_ICONS[f"%{kind.name}%"].v) for kind in schools],
                )
                self.assertEqual(
                    [args.args[2:4] for args in text.call_args_list[-3:]],
                    [("9", POSITIVE_COLOR), ("0", DISABLED_COLOR), ("0", DISABLED_COLOR)],
                )
                weapon_levels = dict(zip(
                    equippable_proficiency_kinds(liza),
                    (args.args[2:4] for args in text.call_args_list[:-3]),
                    strict=True,
                ))
                self.assertEqual(weapon_levels[ProficiencyKind.KNIFE], ("9", POSITIVE_COLOR))
                self.assertEqual(weapon_levels[ProficiencyKind.SHIELD], ("2", DEFAULT_TEXT_COLOR))
                weapon_icons = [args.args[:2] for args in blt.call_args_list[1:-3]]
                spell_icons = [args.args[:2] for args in blt.call_args_list[-3:]]
                self.assertEqual(weapon_icons[0][0], spell_icons[0][0])
                self.assertGreater(weapon_icons[0][0], 128)
                self.assertEqual({y for _x, y in weapon_icons}, {overlay.detail_window.pixel_y + 16})
                self.assertEqual({y for _x, y in spell_icons}, {overlay.detail_window.pixel_y + 30})
                self.assertEqual(
                    {args.args[1] for args in text.call_args_list},
                    {overlay.detail_window.pixel_y + 25, overlay.detail_window.pixel_y + 39},
                )
            play_se.reset_mock()
            game._update_event(confirm)
            play_se.assert_called_once()
            self.assertEqual(overlay.cursor.selected_key, "Liza")
            self.assertFalse(overlay.cursor.active)
            self.assertEqual(overlay.action_window.cursor.selected_key, "remove")
            self.assertEqual(overlay.action_window.texts[1].text, "そうびをもどす")
            self.assertEqual(overlay.detail_window.texts, liza_empty_details)
            self.assertEqual(liza.equipment, liza_equipment)

            if not commit:
                game._update_event(confirm)
                self.assertEqual(play_se.call_count, 2)
                self.assertFalse(overlay.cursor.active)
                self.assertEqual(overlay.cursor.selected_key, "Liza")
                self.assertEqual(overlay.action_window.cursor.selected_key, "remove")
                self.assertEqual(overlay.action_window.texts[1].text, "そうびをはずす")
                self.assertEqual(overlay.detail_window.texts, liza_details)
                game._update_event(confirm)
                self.assertEqual(overlay.detail_window.texts, liza_empty_details)

                game._update_event(InputState(navigation=Direction.DOWN))
                game._update_event(confirm)
                status = overlay.preview.view
                self.assertIsInstance(status, StatusMenuOverlay)
                self.assertEqual(status.party, (liza,))
                game._update_event(InputState(next_page=InputButton(triggered=True)))
                spells = overlay.preview.view
                self.assertIsInstance(spells, SpellMenuOverlay)
                self.assertEqual(spells.party, (liza,))
                self.assertTrue(spells.read_only)
                game._update_event(InputState(navigation=Direction.LEFT))
                self.assertIsInstance(overlay.preview.view, StatusMenuOverlay)
                game._update_event(back)
                self.assertIsNone(overlay.preview)
                self.assertEqual(overlay.action_window.cursor.selected_key, "inspect")
                self.assertEqual(overlay.cursor.selected_key, "Liza")
                self.assertEqual(overlay.detail_window.texts, liza_empty_details)
                self.assertEqual(liza.equipment, liza_equipment)
                game._update_event(back)
                self.assertTrue(overlay.cursor.active)

                overlay.cursor.select_key("Cerion")
                game._update_event(confirm)
                self.assertNotIn("%LEFT%：", {text.text for text in overlay.detail_window.texts})
                overlay.action_window.cursor.select_key("remove")
                game._update_event(confirm)
                self.assertIn("%LEFT%：", {text.text for text in overlay.detail_window.texts})
                self.assertFalse(any(text.x == SLOT_ITEM_X for text in overlay.detail_window.texts))
                game._update_event(confirm)
                self.assertNotIn("%LEFT%：", {text.text for text in overlay.detail_window.texts})
            game._update_event(back)

            overlay.cursor.select_key("Ragna")
            game._update_event(confirm)
            weapon = next(text for text in overlay.detail_window.texts if text.x == SLOT_ITEM_X)
            self.assertEqual(weapon.color, POSITIVE_COLOR)
            self.assertEqual(weapon.text, "%SWORD%エンハンスソード")
            ragna_fixed_details = tuple(
                text for text in overlay.detail_window.texts
                if text.x != SLOT_ITEM_X or text.color == POSITIVE_COLOR
            )
            game._update_event(InputState(navigation=Direction.DOWN))
            game._update_event(confirm)
            self.assertEqual(overlay.detail_window.texts, ragna_fixed_details)
            self.assertEqual(overlay.action_window.cursor.selected_key, "remove")
            game._update_event(InputState(navigation=Direction.UP))
            game._update_event(confirm)
            self.assertEqual(overlay.cursor.selected_key, "Ragna")
            texts = overlay.candidate_window.texts
            elika = next(text for text in texts if text.text == "エリカ")
            self.assertIn(("４", elika.x - 2, elika.y), {(text.text, text.x, text.y) for text in texts})
            self.assertEqual(overlay.detail_window.texts, ragna_fixed_details)
            self.assertEqual([text.text for text in texts if text.y == commands[0].y], ["かくてい", "キャンセル"])
            self.assertEqual(game.party, original_party)
            if not commit:
                game._update_event(back)
                game._update_event(confirm)
                self.assertEqual(overlay.confirmation_window.cursor.selected_key, "yes")
                game._update_event(confirm)
                self.assertIsNone(game.event_runner)
                self.assertEqual(game.party, original_party)
                self.assertEqual(liza.equipment, liza_equipment)
                self.assertIs(ragna.equipment.item_at(EquipmentSlot.HEAD), cap)
                continue

            inventory = game.inventory_system
            self.assertTrue(inventory.add(cap, inventory.stack_limit(cap)))
            overlay.cursor.select_key("confirm")
            game._update_event(confirm)
            self.assertIs(game.event_message, overlay)
            self.assertEqual(game.party, original_party)
            self.assertTrue(all(inventory.quantity(item) == 0 for item in liza_equipment.equipped_items()))
            self.assertEqual(liza.equipment, liza_equipment)
            self.assertIs(ragna.equipment.item_at(EquipmentSlot.HEAD), cap)
            game._update_event(back)
            self.assertEqual(overlay.detail_window.texts, ragna_fixed_details)

            self.assertTrue(inventory.remove(cap))
            game._update_event(confirm)
            self.assertIn("hint.shown.first_npc_equipment_return", game.save_data.event_flags)
            self.assertIsNotNone(game.hint_overlay)
            game.hint_overlay = None
            game._update_event(InputState())
            self.assertIsNone(game.event_runner)
            self.assertEqual(game.party, tuple(member for member in original_party if member is not ragna))
            self.assertFalse(liza.equipment.equipped_items())
            self.assertIsNone(ragna.equipment.item_at(EquipmentSlot.HEAD))
            self.assertIs(ragna.equipment.item_at(EquipmentSlot.RIGHT), fixed_weapon)
            self.assertTrue(all(inventory.quantity(item) == 1 for item in liza_equipment.equipped_items()))
            self.assertEqual(inventory.quantity(cap), inventory.stack_limit(cap))

    def test_npc_equipment_hint_blocks_event_only_on_first_enabled_return(self) -> None:
        game = self._game_for_exploration_event(LaunchMode.PLAYTHROUGH)
        game._refresh_playthrough_menu = Mock()
        game.fonts = FontResources()
        game.texts = self._trial_party_texts()
        items, skills = load_mock_items(), load_mock_skills()
        game.party = load_mock_party(items, skills, character_keys=("Fiora", "Ragna"))
        game.party_system = PartySystem(
            character_records=load_mock_character_records(), items=items, skills=skills,
            active_party=game.party,
        )
        game.character_states = game.party_system.character_states
        ragna = game.character_states["Ragna"]
        cap = items["LEATHER CAP"]
        game.inventory_system = InventorySystem(items, {cap.key: 1})
        game.playthrough_catalog = parse_playthrough({
            "format_version": 1, "menu": [], "events": [{
                "id": "sample.return", "name": "離脱", "commands": [
                    {"command": "leave_party", "character_key": "Ragna", "hide_leave_message": True},
                    {"command": "join_party", "character_key": "Ragna", "hide_join_message": True},
                ],
            }],
        })
        flag = "hint.shown.first_npc_equipment_return"
        game.settings = Settings()
        self.assertTrue(game._start_simple_event("sample.return"))
        self.assertNotIn(flag, game.save_data.event_flags)
        for enabled, expected in ((False, False), (True, True), (True, False)):
            game.settings = Settings(in_game_hints_enabled=enabled)
            self.assertTrue(game.inventory_system.equip(ragna, EquipmentSlot.HEAD, cap))
            self.assertTrue(game._start_simple_event("sample.return"))
            self.assertEqual(game.inventory_system.quantity(cap), 1)
            self.assertEqual(flag in game.save_data.event_flags, enabled)
            if expected:
                self.assertFalse(game.party_system.contains("Ragna"))
                hint = game.hint_overlay
                self.assertEqual([line.text for line in hint.window.texts], [
                    "【ヒント】", "ＮＰＣに渡した装備は", "離脱するときに自動的に外され",
                    "アイテムインベントリに入ります",
                ])
                for line in hint.window.texts:
                    self.assertLessEqual(line.x * 4 + line.font.text_width(line.text), hint.window.pixel_width - 4)
                game.hint_overlay = None
                game._update_event(InputState())
            self.assertIsNone(game.event_runner)
            self.assertTrue(game.party_system.contains("Ragna"))

    def test_event_can_keep_a_locked_npc_and_let_an_unlocked_npc_leave_and_rejoin(self) -> None:
        game = game_for(None)
        game.launch_mode = LaunchMode.PLAYTHROUGH
        game.selected_member_index = 0
        game._refresh_playthrough_menu = Mock()
        items, skills = load_mock_items(), load_mock_skills()
        game.party = load_mock_party(items, skills, character_keys=("Fiora", "Elika", "Cress"))
        game.party_system = PartySystem(
            character_records=load_mock_character_records(), items=items,
            skills=skills, active_party=game.party,
        )
        game.character_states = game.party_system.character_states
        game.inventory_system = InventorySystem(items)
        game.settings = Settings()
        game.fonts = FontResources()
        game.spells = load_mock_spells()
        game.faces = object()
        game.palette_shifter = None
        game.texts = TextCatalog.from_records([
            {"text_key": "event.join_party.joined", "text_ja": "$MEMBER$がパーティに加わった！"},
            {"text_key": "event.join_party.question", "text_ja": "$MEMBER$をパーティに加えますか？"},
            {"text_key": "event.join_party.accept", "text_ja": "仲間に加える"},
            {"text_key": "event.join_party.inspect", "text_ja": "ステータスを確認"},
            {"text_key": "event.join_party.decline", "text_ja": "仲間に加えない"},
            {"text_key": "event.leave_party.left", "text_ja": "$MEMBER$と別れた"},
            {"text_key": "event.leave_party.dismiss", "text_ja": "別れる"},
            {"text_key": "event.leave_party.locked", "text_ja": "今はパーティから外せません"},
            {"text_key": "event.leave_party.question", "text_ja": "$MEMBER$と別れますか？"},
            {"text_key": "event.leave_party.stay", "text_ja": "別れない"},
        ])
        game.playthrough_catalog = parse_playthrough({
            "format_version": 1, "menu": [], "events": [
                {"id": "test.elika", "name": "エリカ", "commands": [
                    {"command": "set_party_departure_lock", "character_key": "Elika", "locked": True},
                    {"command": "leave_party", "character_key": "Elika", "optional": True},
                ]},
                {"id": "test.cress", "name": "クレス", "commands": [
                    {"command": "branch", "condition": {"type": "member_in_party", "character_key": "Cress"},
                     "then": [{"command": "leave_party", "character_key": "Cress", "optional": True}],
                     "else": [{"command": "join_party", "character_key": "Cress", "optional": True}]},
                ]},
            ],
        })
        confirm = InputState(confirm=InputButton(triggered=True, held=True))
        self.assertTrue(game._start_simple_event("test.elika"))
        for _ in range(60):
            game._update_event(InputState())
        overlay = game.event_message
        self.assertEqual(overlay.message.window.texts[0].text, "今はパーティから外せません")
        self.assertIsNone(overlay.choice_window)
        game._update_event(confirm)
        self.assertTrue(game.party_system.contains("Elika"))
        self.assertIsNone(game.event_runner)

        self.assertTrue(game._start_simple_event("test.cress"))
        for _ in range(60):
            game._update_event(InputState())
        overlay = game.event_message
        self.assertEqual(overlay.message.window.texts[0].text, "クレスと別れますか？")
        self.assertEqual([text.text for text in overlay.choice_window.texts], ["別れない", "別れる"])
        game._update_event(InputState(navigation=Direction.DOWN))
        game._update_event(confirm)
        self.assertFalse(game.party_system.contains("Cress"))
        for _ in range(60):
            game._update_event(InputState())
        self.assertEqual(game.event_message.window.texts[0].text, "クレスと別れた")
        game._update_event(confirm)
        self.assertIsNone(game.event_runner)
        self.assertTrue(game._start_simple_event("test.cress"))
        game._update_event(confirm)
        self.assertTrue(game.party_system.contains("Cress"))
        for _ in range(60):
            game._update_event(InputState())
        self.assertEqual(game.event_message.window.texts[0].text, "クレスがパーティに加わった！")
        game._update_event(confirm)
        self.assertIsNone(game.event_runner)

    def _start_recruitment_event(self, simple: bool, character_key: str, *, lines=()) -> Game:
        game = game_for(None)
        game.launch_mode = LaunchMode.PLAYTHROUGH if simple else LaunchMode.NORMAL
        game.selected_member_index = 0
        game.alert = Mock()
        game._refresh_playthrough_menu = Mock()
        items, skills = load_mock_items(), load_mock_skills()
        game.items = items
        game.party = load_mock_party(items, skills, character_keys=("Fiora",))
        game.party_system = PartySystem(
            character_records=load_mock_character_records(),
            items=items, skills=skills, active_party=game.party,
        )
        game.character_states = game.party_system.character_states
        game.inventory_system = InventorySystem(items)
        game.spells = load_mock_spells()
        game.settings = Settings()
        game.fonts = FontResources()
        game.faces = object()
        game.palette_shifter = None
        game.character_face_positions = {character_key: FacePosition(0, 0)}
        game.event_messages = EventMessageCatalog.from_records([
            {"message_id": key, "portrait_character_key": character_key,
             "text_ja": ["テスト"], "text_en": [], "text_zhcn": []}
            for key in lines
        ])
        game.texts = TextCatalog.from_records([
            *load_fixture_records("texts.json"),
            {"text_key": "event.join_party.question", "text_ja": "$MEMBER$をパーティに加えますか？"},
            {"text_key": "event.join_party.joined", "text_ja": "$MEMBER$がパーティに加わった！"},
            {"text_key": "event.join_party.sent_to_hideout",
             "text_ja": ["$MEMBER$は　シルヴァリアの", "アジトへ向かった！"]},
            {"text_key": "event.join_party.accept", "text_ja": "仲間に加える"},
            {"text_key": "event.join_party.inspect", "text_ja": "ステータスを確認"},
            {"text_key": "event.join_party.decline", "text_ja": "仲間に加えない"},
        ])
        commands = [
            {"command": "join_party", "character_key": character_key, "optional": True},
            {"command": "set_flag", "flag_id": "sample.done"},
        ]
        if simple:
            game.playthrough_catalog = parse_playthrough({
                "format_version": 1, "menu": [],
                "events": [{"id": "sample.join", "name": "任意加入", "commands": commands}],
            })
            self.assertTrue(game._start_simple_event("sample.join"))
        else:
            game.event_catalog = EventCatalog.from_document({
                "format_version": 1, "source_sha256": "0" * 64, "flags": ["sample.done"],
                "events": {"sample.join": {"commands": commands}},
            })
            self.assertTrue(Game._start_field_event(game, "sample.join"))

        return game

    def test_sub_pc_reunion_after_cancel_precedes_question_in_both_event_types(self):
        for simple in (False, True):
            with self.subTest(simple=simple):
                key = "sub_pc.sylpha.reunion"
                game = self._start_recruitment_event(simple, "Sylpha", lines=(key,))
                self.assertFalse(game.save_data.logs)
                game._update_event(InputState(cancel=InputButton(triggered=True)))
                self.assertIsNone(game.event_runner)
                self.assertIn("sub_pc.sylpha.declined", game.save_data.event_flags)
                self.assertNotIn("Sylpha", game.character_states)
                game.save_data.logs.clear()
                if simple:
                    self.assertTrue(game._start_simple_event("sample.join"))
                else:
                    self.assertTrue(Game._start_field_event(game, "sample.join"))
                self.assertEqual(game.event_message.message_id, key)
                self.assertEqual(game.save_data.logs[0]["message_id"], key)
                for _ in range(60):
                    game._update_event(InputState())
                game._update_event(InputState(confirm=InputButton(triggered=True)))
                self.assertIn("シルファ", game.event_message.message_window.texts[0].text)
                self.assertFalse(game.party_system.contains("Sylpha"))
                game._update_event(InputState(confirm=InputButton(triggered=True)))
                self.assertTrue(game.party_system.contains("Sylpha"))
                self.assertNotIn("sub_pc.sylpha.declined", game.save_data.event_flags)

    def test_sub_pc_lines_use_event_portrait_and_log_before_resuming(self):
        confirm = InputState(confirm=InputButton(triggered=True))
        cancel = InputState(cancel=InputButton(triggered=True))
        for simple in (False, True):
            for accepted in (True, False):
                with self.subTest(simple=simple, accepted=accepted):
                    ids = ("sub_pc.sylpha.join", "sub_pc.sylpha.decline")
                    game = self._start_recruitment_event(simple, "Sylpha", lines=ids)
                    game._update_event(confirm if accepted else cancel)
                    expected = ids[0] if accepted else ids[1]
                    self.assertEqual(game.event_message.message_id, expected)
                    self.assertEqual(game.event_message.portrait_character_key, "Sylpha")
                    self.assertEqual(game.save_data.logs[0]["message_id"], expected)
                    self.assertEqual(game.party_system.contains("Sylpha"), accepted)
                    self.assertNotIn("sample.done", game.save_data.event_flags)
                    for _ in range(60):
                        game._update_event(InputState())
                    game._update_event(confirm)
                    if accepted:
                        self.assertNotIn("sample.done", game.save_data.event_flags)
                        for _ in range(60):
                            game._update_event(InputState())
                        self.assertEqual(game.event_message.window.texts[0].text, "シルファがパーティに加わった！")
                        game._update_event(confirm)
                    self.assertIn("sample.done", game.save_data.event_flags)
                    self.assertIsNone(game.event_runner)

    def test_optional_sub_pc_join_waits_for_confirmation_before_next_command(self) -> None:
        for simple in (False, True):
            with self.subTest(simple=simple):
                game = self._start_recruitment_event(simple, "Sylpha")
                confirm = InputState(confirm=InputButton(triggered=True, held=True))
                game._update_event(confirm)
                self.assertTrue(game.party_system.contains("Sylpha"))
                for _ in range(60):
                    game._update_event(InputState())
                self.assertEqual(game.event_message.window.texts[0].text, "シルファがパーティに加わった！")
                self.assertNotIn("sample.done", game.save_data.event_flags)
                game._update_event(confirm)
                self.assertIn("sample.done", game.save_data.event_flags)
                self.assertIsNone(game.event_runner)

    def test_sub_pc_hideout_notice_waits_for_confirmation_in_both_event_types(self) -> None:
        for simple in (False, True):
            with self.subTest(simple=simple):
                game = self._start_recruitment_event(simple, "Sylpha")
                game.save_data.event_flags.add("progress.hideout_enabled")
                game.save_data.party_member_limit = 1
                confirm = InputState(confirm=InputButton(triggered=True, held=True))
                game._update_event(confirm)
                self.assertFalse(game.party_system.contains("Sylpha"))
                for _ in range(60):
                    game._update_event(InputState())
                self.assertEqual([row.text for row in game.event_message.window.texts], [
                    "シルファは　シルヴァリアの", "アジトへ向かった！",
                ])
                self.assertNotIn("sample.done", game.save_data.event_flags)
                game._update_event(confirm)
                self.assertIn("sample.done", game.save_data.event_flags)
                self.assertIsNone(game.event_runner)

    def test_optional_recruitment_previews_and_resumes_field_and_simple_events(self) -> None:
        for simple in (False, True):
            with self.subTest(simple=simple):
                game = self._start_recruitment_event(
                    simple, "Alvan", lines=("sub_pc.alvan.join", "sub_pc.alvan.decline"),
                )
                overlay = game.event_message
                self.assertEqual(overlay.message_window.texts[0].text, "アルヴァンをパーティに加えますか？")
                self.assertEqual(
                    [text.text for text in overlay.choice_window.texts],
                    ["仲間に加える", "ステータスを確認", "仲間に加えない"],
                )
                dialog_font = game.fonts.font_for(Language.JAPANESE, role=FontRole.LARGE)
                for window in (overlay.message_window, overlay.choice_window):
                    for placement in window.texts:
                        self.assertIs(placement.font, dialog_font)
                self.assertEqual(overlay.choice_window.pixel_x + overlay.choice_window.pixel_width / 2, 128)
                self.assertEqual(overlay.choice_window.pixel_y + overlay.choice_window.pixel_height / 2, 96 if simple else 120)
                confirm = InputState(confirm=InputButton(triggered=True, held=True))
                cancel = InputState(cancel=InputButton(triggered=True, held=True))
                down = InputState(navigation=Direction.DOWN)
                game._update_event(down)
                game._update_event(confirm)
                candidate = overlay.preview.member
                self.assertIsInstance(overlay.preview, StatusMenuOverlay)
                self.assertEqual(candidate.definition.key, "Alvan")
                game._update_event(confirm)
                self.assertIs(overlay.preview.phase, StatusSelectionPhase.SKILL)
                self.assertTrue(overlay.preview.skill_description_window.texts)

                right = InputState(navigation=Direction.RIGHT)
                left = InputState(navigation=Direction.LEFT)
                game._update_event(right)
                self.assertIs(overlay.preview.phase, StatusSelectionPhase.SKILL)
                game._update_event(cancel)
                self.assertIsInstance(overlay.preview, StatusMenuOverlay)
                self.assertIs(overlay.preview.phase, StatusSelectionPhase.STATUS)
                self.assertIsNone(overlay.preview.skill_description_window)

                game._update_event(right)
                spells = overlay.preview
                self.assertIsInstance(spells, SpellMenuOverlay)
                self.assertIs(spells.member, candidate)
                self.assertIs(spells.phase, SpellSelectionPhase.CASTER)
                self.assertTrue(spells.caster_cursor.active)
                self.assertTrue(spells.member_window.active)
                self.assertFalse(spells.spell_cursor.active)
                self.assertFalse(spells.guide_window.texts)
                self.assertTrue(spells.spell_window.texts)
                self.assertTrue(all(text.color == DISABLED_COLOR for text in spells.spell_window.texts))

                game._update_event(confirm)
                self.assertIs(spells.phase, SpellSelectionPhase.SPELL)
                self.assertFalse(spells.caster_cursor.active)
                self.assertTrue(spells.spell_cursor.active)
                spell_before = spells.selected_spell
                guide_before = spells.guide_window.texts
                game._update_event(right)
                self.assertIs(overlay.preview, spells)
                self.assertIsNot(spells.selected_spell, spell_before)
                self.assertTrue(spells.guide_window.texts)
                self.assertNotEqual(spells.guide_window.texts, guide_before)
                game._update_event(left)
                self.assertIs(overlay.preview, spells)
                self.assertIs(spells.selected_spell, spell_before)
                mp_before = candidate.mp
                game._update_event(confirm)
                self.assertEqual(candidate.mp, mp_before)
                self.assertIs(spells.phase, SpellSelectionPhase.SPELL)

                game._update_event(cancel)
                self.assertIs(overlay.preview, spells)
                self.assertIs(spells.phase, SpellSelectionPhase.CASTER)
                self.assertTrue(spells.caster_cursor.active)
                self.assertFalse(spells.spell_cursor.active)
                self.assertFalse(spells.guide_window.texts)
                game._update_event(left)
                self.assertIsInstance(overlay.preview, StatusMenuOverlay)
                if simple:
                    game._update_event(right)
                    self.assertIsInstance(overlay.preview, SpellMenuOverlay)
                game._update_event(cancel)
                self.assertIsNone(overlay.preview)
                self.assertEqual(overlay.cursor.selected_index, 1)
                self.assertNotIn("Alvan", game.character_states)
                self.assertFalse(game.inventory_system.recorded_items)
                self.assertFalse(game.save_data.event_flags)

                game._update_event(down if simple else InputState(navigation=Direction.UP))
                game._update_event(confirm)
                if not simple:
                    self.assertNotIn("sample.done", game.save_data.event_flags)
                    for _ in range(60):
                        game._update_event(InputState())
                    self.assertEqual(game.event_message.window.texts[0].text, "アルヴァンがパーティに加わった！")
                    game._update_event(confirm)
                self.assertIsNone(game.event_runner)
                self.assertIsNone(game.event_message)
                self.assertEqual(game.save_data.event_flags, {"sample.done"})
                self.assertEqual(game.party_system.contains("Alvan"), not simple)
                self.assertEqual(game.items["GREAT SWORD"] in game.inventory_system.recorded_items, not simple)

    def test_field_event_equips_rejoining_npc_and_preserves_join_on_capacity_failure(self) -> None:
        items = load_mock_items()
        skills = load_mock_skills()
        for existing_copies in (0, 9):
            with self.subTest(existing_copies=existing_copies):
                game = game_for(None)
                game.launch_mode = LaunchMode.NORMAL
                game.selected_member_index = 0
                game.alert = Mock()
                game.party_system = PartySystem(
                    character_records=load_mock_character_records(), items=items, skills=skills,
                    active_party=load_mock_party(items, skills, character_keys=("Fiora",)),
                )
                game.party_system.join("Elika")
                game.party_system.leave("Elika")
                game.party = game.party_system.active_party
                game.character_states = game.party_system.character_states
                game.inventory_system = InventorySystem(items, {"MURASAME!": existing_copies})
                elika = game.character_states["Elika"]
                slot = EquipmentSlot.RIGHT
                self.assertFalse(elika.can_equip(items["MURASAME!"]))
                original = elika.equipment.item_at(slot)
                game.event_catalog = EventCatalog.from_document({
                    "format_version": 1, "source_sha256": "0" * 64, "flags": ["sample.done"],
                    "events": {"sample.rejoin": {"commands": [
                        {"command": "join_party", "character_key": "Elika", "hide_join_message": True},
                        {"command": "replace_npc_equipment", "character_key": "Elika",
                         "slot": "RIGHT", "item_key": "MURASAME!"},
                        {"command": "set_flag", "flag_id": "sample.done"},
                    ]}},
                })

                Game._start_field_event(game, "sample.rejoin")

                self.assertIs(game.party[-1], elika)
                self.assertTrue(elika.is_equipment_fixed(slot))
                self.assertIsNone(game.event_runner)
                self.assertEqual(game.inventory_system.quantity("MURASAME!"), existing_copies)
                if existing_copies:
                    self.assertIn("item capacity exceeded", game.last_event_error)
                    self.assertIs(elika.equipment.item_at(slot), original)
                    self.assertNotIn("sample.done", game.save_data.event_flags)
                else:
                    self.assertIsNone(game.last_event_error)
                    self.assertIs(elika.equipment.item_at(slot), items["MURASAME!"])
                    self.assertIn("sample.done", game.save_data.event_flags)

    def test_normal_pc_and_npc_movement_cannot_share_a_destination(self) -> None:
        for first_mover in ("party", "actor"):
            with self.subTest(first_mover=first_mover):
                game = game_for(None, actors=(
                    MapActor("walker", MapCell(2, 0), "roaming", 0, "down"),
                ), width=4, height=3)
                game.field = FieldMovement(game.current_map, start=FieldPosition(1, 1))
                game.field_actors._random = Mock(randint=Mock(return_value=30),
                                                 choice=Mock(return_value=Direction.DOWN))
                walker = game.field_actors.actor("walker")
                walker.roam_wait_frames = 0
                if first_mover == "actor":
                    game.field_actors.update("walker", Direction.DOWN, party_position=game.field.position)
                game._update_field(InputState(held_direction=Direction.RIGHT))
                winner, loser = ((game.field, walker.movement) if first_mover == "party"
                                 else (walker.movement, game.field))
                self.assertEqual(winner.destination_position, FieldPosition(2, 1))
                self.assertFalse(loser.is_moving)
                for _ in range(8):
                    game._update_field(InputState())
                self.assertEqual(winner.position, FieldPosition(2, 1))
                self.assertNotEqual(winner.position, loser.position)

    def test_hidden_actor_cannot_start_a_conversation_or_change_facing(self) -> None:
        actor = MapActor("elder", MapCell(2, 1), "stationary", 0, "up", visibility_condition=MapVisibilityCondition("story.visible", True))
        trigger = MapEventTrigger("talk", "sample.talk", frozenset(("touch", "interact")), actor_id="elder", offsets=(MapCell(0, 0),))
        game = game_for(trigger, actors=(actor,))
        for activation in ("touch", "interact"):
            self.assertFalse(game._try_field_trigger(activation, 2, 1))
        game._start_field_event.assert_not_called()
        self.assertIs(game.field_actors.actor("elder").movement.facing, Direction.UP)
        game.save_data.event_flags.add("story.visible")
        self.assertTrue(game._try_field_trigger("interact", 2, 1))
        game._start_field_event.assert_called_once()
        self.assertIs(game.field_actors.actor("elder").movement.facing, Direction.LEFT)

    def test_hidden_treasure_has_no_reward_or_opening_side_effects(self) -> None:
        actor = MapActor("chest", MapCell(2, 1), "treasure", 0, contents=MapTreasureContents("gold", amount=50), visibility_condition=MapVisibilityCondition("story.visible", True))
        game = game_for(None, actors=(actor,))
        game.treasure_system = Mock()
        self.assertFalse(game._try_open_treasure(2, 1))
        game.treasure_system.open.assert_not_called()
        self.assertEqual(game.save_data.gold, 0)
        self.assertEqual(game.save_data.opened_treasures, set())
        self.assertEqual(game.field_actors.actor("chest").treasure_frame, 0)

    def test_bgm_stop_waits_thirty_updates_in_field_and_battle_without_input_skip(self) -> None:
        from resources.audio import BgmPlayer
        from tests.test_audio_resources import FakePyxel

        for context in EventContext:
            with self.subTest(context=context), TemporaryDirectory() as directory:
                root = Path(directory)
                (root / "da3-field.ogg").touch()
                px = FakePyxel()
                game = Game.__new__(Game)
                game.bgm = BgmPlayer(root, pyxel_api=px)
                game.bgm.play("da3-field")
                game.event_runner = Mock(context=context, advance=Mock(return_value=StopBgmEffect()))
                game.party_system = Mock(active_party=(), character_states={})
                game.input_reader = Mock(poll=Mock(return_value=InputState(confirm=InputButton(triggered=True, held=True))))
                game.alert = Mock()
                game.showing_field = context is EventContext.FIELD
                game.field = Mock()
                game.field_actors = Mock()
                game.battle_scene = Mock() if context is EventContext.BATTLE else None
                game._update_game_menu = Mock(return_value=False)
                game._update_fade = Mock(return_value=False)
                game._continue_event()
                effect = game.event_effect
                game._continue_event = Mock()
                for _ in range(29):
                    game.update()
                    game.event_runner.complete_effect.assert_not_called()
                    self.assertTrue(game.bgm.is_playing)
                game.update()
                self.assertFalse(game.bgm.is_playing)
                self.assertIsNone(game.event_effect)
                game.event_runner.complete_effect.assert_called_once_with(effect)
                game._continue_event.assert_called_once_with()
                game.field.update.assert_not_called()
                if context is EventContext.FIELD:
                    self.assertEqual(game.field_actors.update_roaming.call_count, 30)
                else:
                    game.field_actors.update_roaming.assert_not_called()
                if game.battle_scene is not None:
                    game.battle_scene.update.assert_not_called()

    def test_bgm_stop_while_silent_continues_without_an_extra_wait(self) -> None:
        game = Game.__new__(Game)
        effect = StopBgmEffect()
        game.event_runner = Mock(advance=Mock(side_effect=(effect, WaitEffect(6))))
        game.party_system = Mock(active_party=(), character_states={})
        game.bgm = Mock(fade_out_and_stop=Mock(return_value=False))
        game._continue_event()
        game.event_runner.complete_effect.assert_called_once_with(effect)
        self.assertEqual(game.event_effect, WaitEffect(6))
        self.assertEqual(game.event_wait_remaining, 6)

    def test_brightness_and_shake_wait_exact_frames_then_continue_in_order(self) -> None:
        game = Game.__new__(Game)
        effects = (ChangeBrightnessEffect(25), ShakeScreenEffect(18), WaitEffect(6))
        runner = Mock(advance=Mock(side_effect=(*effects, None)), context=EventContext.FIELD)
        game.event_runner = runner
        game.party_system = Mock(active_party=(object(),), character_states={})
        game.selected_member_index = 0
        game.screen_brightness = ScreenBrightness()
        game.palette_shifter = Mock()
        game._continue_event()
        self.assertEqual(game.screen_brightness.rate, 1.0)
        pressed = InputState(confirm=InputButton(triggered=True, held=True), cancel=InputButton(triggered=True, held=True))
        for frame in range(1, 30):
            game._update_event(pressed)
            game.event_runner.complete_effect.assert_not_called()
            self.assertAlmostEqual(game.screen_brightness.rate, 1 - 0.75 * frame / 30)
        game._update_event(pressed)
        self.assertIs(game.event_effect, effects[1])
        game.palette_shifter.set_brightness.assert_called_with(0.25)
        for _ in range(17):
            game._update_event(pressed)
            self.assertIs(game.event_effect, effects[1])
        game._update_event(pressed)
        self.assertIs(game.event_effect, effects[2])
        self.assertIsNone(game.event_screen_shake)
        self.assertEqual(game.screen_brightness.rate, 0.25)
        self.assertEqual(game.event_runner.complete_effect.call_args_list, [call(effects[0]), call(effects[1])])
        for _ in range(6):
            game._update_event(pressed)
        self.assertIsNone(game.event_runner)
        self.assertEqual(game.screen_brightness.rate, 0.25)
        runner.complete_effect.assert_called_with(effects[2])

    @patch("game.pyxel")
    def test_shake_draw_applies_only_horizontal_camera_and_always_restores_it(self, px: Mock) -> None:
        game = Game.__new__(Game)
        game.event_runner = Mock(advance=Mock(return_value=ShakeScreenEffect(18)))
        game.party_system = Mock(active_party=(), character_states={})
        game.alert = Mock(camera_x=0)
        game.showing_field = True
        game._draw_field_screen = Mock()
        game._continue_event()
        game._update_event(InputState())
        game.draw()
        self.assertEqual(px.camera.call_args_list, [call(1, 0), call()])
        self.assertEqual(game.event_screen_shake.elapsed_frames, 1)
        px.camera.reset_mock()
        game._draw_field_screen.side_effect = RuntimeError("draw failed")
        with self.assertRaises(RuntimeError):
            game.draw()
        px.camera.assert_called_with()

    def test_aborted_screen_effect_restores_shake_and_stops_brightness(self) -> None:
        game = Game.__new__(Game)
        game.screen_brightness = ScreenBrightness()
        game.screen_brightness.start(25)
        game.screen_brightness.update()
        current = game.screen_brightness.rate
        game.event_screen_shake = Mock()
        game.alert = Mock()
        game._abort_event(ValueError("preview"))
        self.assertIsNone(game.event_screen_shake)
        self.assertFalse(game.screen_brightness.is_active)
        self.assertEqual(game.screen_brightness.rate, current)

    @patch("game.MessageOverlay")
    def test_item_received_message_formats_name_only_and_waits_until_closed(self, overlay: Mock) -> None:
        game = Game.__new__(Game)
        effect = ItemReceivedEffect("POTION")
        game.event_runner = Mock(advance=Mock(return_value=effect))
        game.party_system = Mock(active_party=(), character_states={})
        game.settings = Settings()
        game.fonts = Mock()
        game.items = {"POTION": Mock(localized_name=Mock(return_value="ポーション"))}
        game.texts = Mock(formatted_text=Mock(return_value="ポーションを　手に入れた！"))
        game.save_data = SaveData()

        game._continue_event()

        game.texts.formatted_text.assert_called_once_with(EVENT_ITEM_RECEIVED_TEXT_KEY, ANY, {"ITEM": "ポーション"})
        overlay.assert_called_once_with(lines=("ポーションを　手に入れた！",), settings=game.settings, fonts=game.fonts)
        self.assertIs(game.event_message, overlay.return_value)
        self.assertEqual(game.save_data.logs, [])
        game._continue_event = Mock()
        overlay.return_value.update.return_value = False
        game._update_event(InputState())
        game.event_runner.complete_effect.assert_not_called()
        game._continue_event.assert_not_called()
        overlay.return_value.update.return_value = True
        game._update_event(InputState(confirm=InputButton(triggered=True, held=True)))
        game.event_runner.complete_effect.assert_called_once_with(effect)
        self.assertIsNone(game.event_effect)
        self.assertIsNone(game.event_message)
        game._continue_event.assert_called_once_with()

    def test_wait_resumes_exactly_on_its_final_frame_without_input_skip(self) -> None:
        for frames in (6, 12, 18):
            with self.subTest(frames=frames):
                game = Game.__new__(Game)
                effect = WaitEffect(frames)
                game.event_runner = Mock(advance=Mock(return_value=effect))
                game.party_system = Mock(active_party=(), character_states={})
                game._continue_event()
                self.assertEqual(game.event_wait_remaining, frames)
                game._continue_event = Mock()
                input_state = InputState(
                    confirm=InputButton(triggered=True, held=True),
                    cancel=InputButton(triggered=True, held=True),
                    held_direction=Direction.RIGHT,
                )
                for remaining in range(frames - 1, 0, -1):
                    game._update_event(input_state)
                    self.assertEqual(game.event_wait_remaining, remaining)
                    game.event_runner.complete_effect.assert_not_called()
                    game._continue_event.assert_not_called()
                game._update_event(input_state)
                self.assertEqual(game.event_wait_remaining, 0)
                self.assertIsNone(game.event_effect)
                game.event_runner.complete_effect.assert_called_once_with(effect)
                game._continue_event.assert_called_once_with()

    def test_consecutive_waits_have_no_extra_frame_between_them(self) -> None:
        game = Game.__new__(Game)
        effects = (WaitEffect(6), WaitEffect(12), MovePartyEffect(Direction.DOWN, 1))
        game.event_runner = Mock(advance=Mock(side_effect=effects))
        game.party_system = Mock(active_party=(), character_states={})
        game._continue_event()
        for _ in range(6):
            game._update_event(InputState())
        self.assertIs(game.event_effect, effects[1])
        self.assertEqual(game.event_wait_remaining, 12)
        for _ in range(12):
            game._update_event(InputState())
        self.assertIs(game.event_effect, effects[2])
        self.assertEqual(game.event_wait_remaining, 0)
        self.assertEqual(game.event_runner.complete_effect.call_args_list, [call(effects[0]), call(effects[1])])

    def test_active_event_ignores_actor_trigger_without_stopping_controlled_movement(self) -> None:
        trigger = MapEventTrigger(
            "elder", "sample.meeting", frozenset(("touch", "interact")),
            actor_id="elder", offsets=(MapCell(0, 0),),
        )
        game = game_for(trigger, actors=(MapActor("elder", MapCell(2, 2), "stationary", 0, "up"),))
        game.event_runner = Mock()
        game.field_actors.update("elder", Direction.UP, party_position=game.field.position)
        movement = game.field_actors.actor("elder").movement
        for activation in ("touch", "interact"):
            self.assertFalse(game._try_field_trigger(activation, 2, 2))
        self.assertTrue(movement.is_moving)
        self.assertEqual(movement.offset_y, -2)
        self.assertIs(movement.facing, Direction.UP)
        game._start_field_event.assert_not_called()

    def test_active_event_ignores_party_arrival_on_an_exit(self) -> None:
        game = game_for(MapEventTrigger("floor", "sample.floor", frozenset(("step",)), cells=(MapCell(2, 1),)))
        game.field.update(Direction.RIGHT)
        game.event_runner = Mock()
        game.current_sites = Mock()
        game._stage_map_destination = Mock(return_value=True)

        Game._handle_arrived_site(game)

        game.current_sites.entrance_at.assert_not_called()
        game._stage_map_destination.assert_not_called()
        game._begin_screen_change.assert_not_called()

    def test_actor_moves_thirteen_steps_across_an_exit_and_event_cell(self) -> None:
        trigger = MapEventTrigger(
            "flowers", "sample.flowers", frozenset(("step",)),
            cells=(MapCell(17, 23),),
        )
        game = game_for(trigger, width=20, height=40, actors=(
            MapActor("alvan", MapCell(17, 35), "stationary", 2, "up"),
        ))
        object.__setattr__(game.current_map, "sites", (
            WorldSite("exit", "location.exit", (MapCell(17, 26),), MapDestination("next_map", "entrance")),
        ))
        game.field = FieldMovement(game.current_map, start=FieldPosition(17, 20))
        runner = Mock()
        effect = MoveActorEffect("alvan", Direction.UP, 13)
        game.event_runner = runner
        game.event_effect = effect
        game.event_move_remaining = 13
        game._continue_event = Mock()
        game.input_reader = Mock(poll=Mock(return_value=InputState()))
        game.alert = Mock()
        game.showing_field = True
        game._update_game_menu = Mock(return_value=False)
        game._update_field_menu_guide = Mock()
        game._update_battle_scene = Mock(return_value=False)
        game._update_fade = Mock(return_value=False)
        game._update_field_fade_pulse = Mock()
        game._try_field_trigger = Mock(return_value=False)
        game._advance_random_encounter = Mock()

        for _ in range(13 * 8):
            game.update()

        self.assertEqual(game.field_actors.actor("alvan").movement.position, FieldPosition(17, 22))
        self.assertEqual(game.event_move_remaining, 0)
        self.assertFalse(game.field_actors.actor("alvan").movement.is_moving)
        runner.complete_effect.assert_called_once_with(effect)
        game._continue_event.assert_called_once_with()
        game._handle_arrived_site.assert_not_called()
        game._try_field_trigger.assert_not_called()
        game._advance_random_encounter.assert_not_called()
        game.alert.start.assert_not_called()

    def test_facing_commands_apply_in_one_frame_and_keep_explicit_actor_facing(self) -> None:
        trigger = MapEventTrigger("meeting", "sample.meeting", frozenset(("interact",)), cells=(MapCell(2, 1),))
        game = game_for(trigger, actors=(MapActor("elder", MapCell(2, 1), "stationary", 0, "up"),))
        party_effect = FacePartyEffect(Direction.DOWN)
        actor_effect = FaceActorEffect("elder", Direction.LEFT)
        runner = Mock(advance=Mock(side_effect=[party_effect, actor_effect, None]), is_complete=True)
        game.event_runner = runner
        game.party_system = Mock(active_party=(object(),), character_states={})
        game.selected_member_index = 0
        game.event_stationary_actor_facing_restore = ("elder", Direction.UP)

        game._continue_event()

        self.assertIs(game.field.facing, Direction.DOWN)
        self.assertEqual(game.field.position, FieldPosition(1, 1))
        self.assertIs(game.field_actors.actor("elder").movement.facing, Direction.LEFT)
        self.assertEqual(game.field_actors.actor("elder").movement.position, FieldPosition(2, 1))
        self.assertIsNone(game.event_stationary_actor_facing_restore)
        self.assertIsNone(game.event_runner)
        self.assertEqual(runner.complete_effect.call_args_list, [
            call(party_effect), call(actor_effect),
        ])

    def test_hidden_object_trigger_stops_firing_when_its_flag_changes(self) -> None:
        trigger = MapEventTrigger(
            "rock_touch", "sample.rock", frozenset(("touch",)),
            cells=(MapCell(2, 1),), object_id="rock",
        )
        game = game_for(trigger)
        object.__setattr__(game.current_map, "object_conditions", MappingProxyType({
            "rock": MapVisibilityCondition("story.open", False),
        }))
        self.assertTrue(game._try_field_trigger("touch", 2, 1))
        game._start_field_event.reset_mock()
        game.save_data.event_flags.add("story.open")
        self.assertFalse(game._try_field_trigger("touch", 2, 1))
        game._start_field_event.assert_not_called()

    def test_event_flash_restores_palette_before_resuming_commands(self) -> None:
        game = Game.__new__(Game)
        effect = FlashScreenEffect("white")
        game.event_runner = Mock(advance=Mock(return_value=effect))
        game.party_system = Mock(active_party=(), character_states={})
        game.settings = Settings()
        game.palette_shifter = Mock()
        game._continue_event()

        self.assertIs(game.event_effect, effect)
        game.palette_shifter.set_global_mix.assert_called_with(
            base_rate=5 / 6, target_color=0xFFFFFF,
        )
        game._continue_event = Mock()
        for _ in range(5):
            game._update_event(InputState())
            game.event_runner.complete_effect.assert_not_called()
        game.palette_shifter.set_global_mix.assert_called_with(
            base_rate=0.0, target_color=0xFFFFFF,
        )
        for _ in range(5):
            game._update_event(InputState())
            game.event_runner.complete_effect.assert_not_called()
        game._update_event(InputState())

        self.assertIsNone(game.event_screen_flash)
        self.assertIsNone(game.event_effect)
        game.palette_shifter.set_global_mix.assert_called_with(
            base_rate=1.0, target_color=0xFFFFFF,
        )
        game.event_runner.complete_effect.assert_called_once_with(effect)
        game._continue_event.assert_called_once_with()

    def test_reduced_screen_flash_setting_skips_visual_effect(self) -> None:
        game = Game.__new__(Game)
        effect = FlashScreenEffect("white")
        runner = Mock(advance=Mock(side_effect=[effect, None]), is_complete=False)
        game.event_runner = runner
        game.party_system = Mock(active_party=(), character_states={})
        game.settings = Settings(screen_flash_enabled=False)
        game.palette_shifter = Mock()

        game._continue_event()

        self.assertIs(game.event_runner, runner)
        runner.complete_effect.assert_called_once_with(effect)
        game.palette_shifter.set_global_mix.assert_not_called()

    def test_completed_flag_branch_does_not_pause_held_step_movement(self) -> None:
        trigger = MapEventTrigger(
            "floor", "sample.run", frozenset(("step",)),
            cells=(MapCell(2, 1),),
        )
        game = game_for(trigger, width=5)
        game._start_field_event = Game._start_field_event.__get__(game, Game)
        game.event_catalog = EventCatalog.from_document({
            "format_version": 1,
            "source_sha256": "0" * 64,
            "flags": ["sample.done"],
            "battles": {"guard": ["SLIME"]},
            "events": {"sample.run": {"commands": [{
                "command": "branch",
                "condition": {"type": "flag_set", "flag_id": "sample.done"},
                "then": [],
                "else": [{
                    "command": "start_battle", "battle_id": "guard",
                }],
            }]}},
        })
        game.party = (object(),)
        game.character_states = {}
        game.party_system = Mock(
            active_party=game.party, character_states=game.character_states,
        )
        game.inventory_system = Mock()
        game.save_data = SimpleNamespace(event_flags={"sample.done"})
        game.selected_member_index = 0
        game.event_runner = None
        game._apply_dungeon_step_health_changes = Mock()
        game._advance_random_encounter = Mock(return_value=False)

        game._update_field(InputState(held_direction=Direction.RIGHT))

        self.assertEqual(game.field.position, FieldPosition(2, 1))
        self.assertIsNone(game.event_runner)
        self.assertIsNone(game.event_release_direction)
        game._update_field(InputState(held_direction=Direction.RIGHT))
        self.assertEqual(game.field.position, FieldPosition(3, 1))

        game.field = FieldMovement(
            game.current_map,
            start=FieldPosition(1, 1),
            speed=16,
            facing=Direction.RIGHT,
        )
        game.save_data.event_flags.clear()
        game.suspended_field_event = None
        game._begin_random_encounter = Mock()
        game._update_field(InputState(held_direction=Direction.RIGHT))

        self.assertEqual(game.field.position, FieldPosition(2, 1))
        self.assertEqual(game.event_battle_id, "guard")
        self.assertIs(game.event_release_direction, Direction.RIGHT)
        game._begin_random_encounter.assert_called_once_with()

    def test_registered_battle_event_defers_first_command_menu(self) -> None:
        game = Game.__new__(Game)
        game.encounter_transition = Mock(
            is_finished=True,
            palette_base_rate=0.0,
            palette_target_color=0,
        )
        game.palette_shifter = Mock(base_colors=(0,))
        game.pending_event_battle_encounter = BattleEncounter(("SLIME",))
        game.event_battle_id = "shrine_guard"
        game.event_catalog = Mock()
        game.event_catalog.battle_start_event.return_value = "sample.guard_opens"
        battle = Mock()
        game._build_battle_scene = Mock(return_value=battle)

        game._update_encounter_transition()

        battle.defer_first_party_command.assert_called_once_with()
        self.assertTrue(game.pending_first_party_turn_hint)

    def test_immediate_event_precedes_enemy_turn_and_hint_waits_for_party(self) -> None:
        game = Game.__new__(Game)
        game.encounter_transition = Mock(is_finished=True)
        game.palette_shifter = Mock()
        game.pending_event_battle_encounter = BattleEncounter(("SLIME",))
        game.event_battle_id = "guard"
        game.event_catalog = Mock()
        game.event_catalog.battle_start_event.return_value = "sample.opening"
        game.event_catalog.is_immediate_battle_start.return_value = True
        battle = Mock(phase=BattlePhase.ENTRANCE, result=None,
                      is_party_command_pending=False, is_party_command_ready=False)
        game._build_battle_scene = Mock(return_value=battle)
        game._start_battle_event = Mock()
        game._show_hint_once = Mock()
        game._update_encounter_transition()
        battle.defer_first_turn.assert_called_once_with()
        battle.defer_first_party_command.assert_not_called()
        game._update_battle_scene(InputState())
        game._start_battle_event.assert_not_called()
        battle.phase = BattlePhase.FIRST_TURN_PENDING
        game._update_battle_scene(InputState())
        game._start_battle_event.assert_called_once_with("sample.opening")
        game._show_hint_once.assert_not_called()
        battle.phase = BattlePhase.COMMAND
        battle.is_party_command_ready = True
        game._update_battle_scene(InputState())
        game._show_hint_once.assert_called_once()
        game._start_battle_event.assert_called_once()

    def test_named_battle_suspends_field_event_until_result(self) -> None:
        game = Game.__new__(Game)
        runner = Mock()
        effect = StartBattleEffect("shrine_guard")
        game.event_catalog = Mock()
        game.event_catalog.battle_monster_keys.return_value = ("SLIME",)
        game.event_runner = runner
        game.event_effect = effect
        game.event_conversation_actor_id = "villager"
        game.suspended_field_event = None
        game._begin_random_encounter = Mock()
        game._continue_event = Mock()

        game._begin_event_battle(effect)

        self.assertEqual(game.event_battle_id, "shrine_guard")
        self.assertEqual(game.pending_event_battle_encounter.monster_keys, ("SLIME",))
        self.assertFalse(game.pending_event_battle_encounter.escape_command_enabled)
        self.assertIsNone(game.event_runner)
        self.assertIsNone(game.event_effect)
        self.assertEqual(game.event_conversation_actor_id, "villager")
        game._begin_random_encounter.assert_called_once_with()

        game._resume_event_after_battle(BattleResult.VICTORY)

        runner.complete_effect.assert_called_once_with(effect)
        self.assertIs(game.event_runner, runner)
        self.assertEqual(game.event_conversation_actor_id, "villager")
        game._continue_event.assert_called_once_with()

    @patch("game.pyxel.play_pos", return_value=None)
    @patch("game.play_se")
    @patch("game.EventMessageOverlay")
    def test_named_battle_defeat_runs_event_at_black_then_returns_to_entrance(self, overlay, play_se, play_pos):
        game = game_for(None)
        game._start_field_event = Game._start_field_event.__get__(game, Game)
        game.event_catalog = EventCatalog.from_document({
            "format_version": 1,
            "source_sha256": "0" * 64,
            "flags": ["sample.lost", "sample.won"],
            "battles": {"guard": ["SLIME"]},
            "battle_defeat_events": {"guard": "sample.defeat"},
            "events": {
                "sample.run": {"commands": [
                    {"command": "start_battle", "battle_id": "guard"},
                    {"command": "set_flag", "flag_id": "sample.won"},
                ]},
                "sample.defeat": {"commands": [
                    {"command": "message", "message_id": "sample.rescue"},
                    {"command": "wait", "frames": 6},
                    {"command": "face_party", "direction": "left"},
                    {"command": "set_flag", "flag_id": "sample.lost"},
                ]},
            },
        })
        member = Mock(hp=0, paralyzed=False, is_front_row=True)
        game.party = (member,)
        game.character_states = {}
        game.party_system = Mock(active_party=game.party, character_states={})
        game.inventory_system = InventorySystem({})
        game.event_runner = None
        game._begin_random_encounter = Mock()
        game._begin_defeat_return_message = Mock()
        game._show_hint_once = Mock()
        game.encounter_system = Mock()
        game.encounter_system.defeat_return.return_value = DungeonExitReturn(
            FieldPosition(2, 2), Direction.DOWN, game.current_map.map_id,
        )
        game.map_resources = Mock()
        game._reset_field_actors = Mock()
        game.palette_shifter = Mock(base_colors=(0,))
        game.bgm = Mock()
        game.settings = Settings()
        game.event_messages = Mock()
        game.fonts = object()
        game.faces = object()
        game.character_face_positions = {}
        game.selected_member_index = 0
        field = game.field

        self.assertTrue(game._start_field_event("sample.run"))
        game.battle_scene = Mock(
            is_party_command_pending=False, is_party_command_ready=True,
            phase=BattlePhase.INITIAL, result=None, return_bgm_id=game.current_map.bgm_id,
            return_bgm_start_sec=3.0,
        )
        game.pending_first_party_turn_hint = True
        game._update_battle_scene(InputState())
        game._show_hint_once.reset_mock()
        game.battle_scene.result = BattleResult.DEFEAT
        game._update_battle_scene(InputState())
        count = game.battle_return_fade.frame_count
        for _ in range(count - 1):
            game._update_battle_return(InputState())
        overlay.assert_not_called()
        game._update_battle_return(InputState())

        overlay.assert_called_once()
        self.assertEqual(overlay.call_args.kwargs["message_id"], "sample.rescue")
        self.assertIs(game.event_runner.context, EventContext.FIELD)
        self.assertTrue(game.defeat_return_event_active)
        self.assertEqual(game.battle_return_fade.elapsed_frames, 0)
        self.assertIs(game.field, field)
        self.assertEqual(game.field.position, FieldPosition(1, 1))
        self.assertIs(game.field.facing, Direction.RIGHT)
        member.fully_recover.assert_not_called()
        self.assertIsNone(game.suspended_field_event)
        game._begin_defeat_return_message.assert_not_called()
        game.encounter_system.defeat_return.assert_not_called()
        game._show_hint_once.assert_not_called()
        play_se.assert_not_called()
        self.assertEqual(game.save_data.battle_count, 0)

        overlay.return_value.update.return_value = True
        game._update_battle_return(InputState())
        for _ in range(5):
            game._update_battle_return(InputState())
        self.assertEqual(game.battle_return_fade.elapsed_frames, 0)
        self.assertIs(game.field, field)
        self.assertIsInstance(game.event_effect, WaitEffect)
        play_se.assert_not_called()

        game._update_battle_return(InputState())

        self.assertIsNone(game.event_runner)
        self.assertIsNone(game.battle_scene)
        self.assertFalse(game.defeat_return_event_active)
        self.assertIsNone(game.event_battle_id)
        self.assertEqual(game.save_data.event_flags, {"sample.lost"})
        self.assertIs(field.facing, Direction.LEFT)
        self.assertEqual(game.field.position, FieldPosition(2, 2))
        self.assertIs(game.field.facing, Direction.DOWN)
        member.fully_recover.assert_called_once_with()
        game.encounter_system.defeat_return.assert_called_once()
        game.bgm.transition_to.assert_called_once_with(game.current_map.bgm_id)
        play_se.assert_called_once()
        self.assertTrue(game.defeat_return_sound_waiting)
        game._show_hint_once.assert_not_called()

        for _ in range(count):
            game._update_battle_return(InputState())
        self.assertIsNone(game.battle_return_fade)
        play_pos.assert_called_once()
        game._show_hint_once.assert_called_once_with(FIRST_DEFEAT_RESTART_HINT_ID)

    def test_named_battle_event_starts_before_first_command_window_opens(self) -> None:
        game = Game.__new__(Game)
        game.battle_scene = Mock(
            is_party_command_pending=True,
            is_party_command_ready=False,
            result=None,
        )
        game.pending_first_party_turn_hint = True
        game.event_battle_id = "shrine_guard"
        game.event_catalog = Mock()
        game.event_catalog.battle_start_event.return_value = "sample.guard_opens"
        game._start_battle_event = Mock()
        game._show_hint_once = Mock()

        self.assertTrue(game._update_battle_scene(InputState()))

        game.battle_scene.update.assert_called_once_with(InputState())
        game._start_battle_event.assert_called_once_with("sample.guard_opens")
        game._show_hint_once.assert_not_called()
        game.battle_scene.open_pending_party_command.assert_not_called()
        self.assertEqual(game.event_battle_id, "shrine_guard")
        self.assertFalse(game.pending_first_party_turn_hint)

    def test_command_window_waits_until_battle_event_and_hint_finish(self) -> None:
        game = Game.__new__(Game)
        game.battle_scene = Mock(
            is_party_command_pending=True,
            is_party_command_ready=False,
            phase=BattlePhase.INITIAL,
            result=None,
        )
        game.pending_first_party_turn_hint = False
        game.hint_overlay = Mock()

        game._update_battle_scene(InputState())
        game.battle_scene.open_pending_party_command.assert_not_called()

        game.hint_overlay = None
        game._update_battle_scene(InputState())
        game.battle_scene.open_pending_party_command.assert_called_once_with()

    @patch("game.MessageOverlay")
    def test_touching_treasure_opens_it_before_normal_movement(
        self,
        message_overlay: Mock,
    ) -> None:
        actor = MapActor(
            "gold_chest",
            MapCell(2, 1),
            "treasure",
            0,
            contents=MapTreasureContents("gold", amount=50),
        )
        game = game_for(None, actors=(actor,))
        game.save_data = SaveData(gold=10)
        game.inventory_system = InventorySystem({})
        game.treasure_system = TreasureSystem(
            save_data=game.save_data,
            inventory=game.inventory_system,
        )
        game.character_states = {}
        game.settings = Settings()
        game.fonts = Mock()
        game.texts = Mock()
        game.texts.formatted_lines.return_value = ("宝箱から", "５０Ｇを　手に入れた！")
        game.field.facing = Direction.LEFT

        with patch("game.play_se") as play_se:
            game._update_field(InputState(held_direction=Direction.RIGHT))

        self.assertEqual(game.field.position, FieldPosition(1, 1))
        self.assertIs(game.field.facing, Direction.RIGHT)
        self.assertEqual(game.save_data.gold, 60)
        self.assertIn(("test_map", "gold_chest"), game.save_data.opened_treasures)
        self.assertEqual(game.field_actors.actor("gold_chest").treasure_frame, 1)
        message_overlay.assert_called_once_with(
            lines=("宝箱から", "５０Ｇを　手に入れた！"),
            settings=game.settings,
            fonts=game.fonts,
        )
        game.texts.formatted_lines.assert_called_once_with(
            "treasure.received_gold",
            ANY,
            {"AMOUNT": "５０"},
        )
        play_se.assert_called_once()

    @patch("game.MessageOverlay")
    def test_opened_treasure_has_no_special_reaction(
        self,
        message_overlay: Mock,
    ) -> None:
        actor = MapActor(
            "gold_chest",
            MapCell(2, 1),
            "treasure",
            0,
            contents=MapTreasureContents("gold", amount=50),
        )
        game = game_for(None, actors=(actor,))
        game.save_data = SaveData(
            gold=60,
            opened_treasures={("test_map", "gold_chest")},
        )
        game.inventory_system = InventorySystem({})
        game.treasure_system = TreasureSystem(
            save_data=game.save_data,
            inventory=game.inventory_system,
        )
        game.character_states = {}
        game.field_actors = FieldActors(
            game.current_map,
            opened_treasure_ids=("gold_chest",),
        )

        with patch("game.play_se") as play_se:
            game._update_field(InputState(held_direction=Direction.RIGHT))

        self.assertEqual(game.field.position, FieldPosition(1, 1))
        self.assertEqual(game.save_data.gold, 60)
        self.assertEqual(game.field_actors.actor("gold_chest").treasure_frame, 2)
        self.assertIsNone(game.event_release_direction)
        self.assertFalse(game.event_release_confirm)
        message_overlay.assert_not_called()
        play_se.assert_not_called()

    @patch("game.MessageOverlay")
    def test_capacity_failure_starts_closing_after_the_message_finishes(
        self,
        message_overlay: Mock,
    ) -> None:
        actor = MapActor(
            "gold_chest",
            MapCell(2, 1),
            "treasure",
            0,
            contents=MapTreasureContents("gold", amount=50),
        )
        game = game_for(None, actors=(actor,))
        game.save_data = SaveData(gold=999_980)
        game.inventory_system = InventorySystem({})
        game.treasure_system = TreasureSystem(
            save_data=game.save_data,
            inventory=game.inventory_system,
        )
        game.character_states = {}
        game.settings = Settings()
        game.fonts = Mock()
        game.texts = Mock()
        game.texts.formatted_lines.return_value = ("宝箱には　５０Ｇが入っていた！",)
        game.texts.text.return_value = "しかし、これ以上持つことができない"

        with patch("game.play_se") as play_se:
            game._update_field(InputState(held_direction=Direction.RIGHT))
        treasure = game.field_actors.actor("gold_chest")
        self.assertEqual(game.pending_treasure_close_actor_id, "gold_chest")
        self.assertEqual(treasure.treasure_animation, (2,))

        for _frame in range(100):
            game.field_actors.update_treasure_animations()
        self.assertEqual(treasure.treasure_frame, 2)
        self.assertEqual(treasure.treasure_animation, ())

        game._finish_treasure_message()

        self.assertIsNone(game.treasure_message)
        self.assertIsNone(game.pending_treasure_close_actor_id)
        self.assertEqual(treasure.treasure_frame, 1)
        self.assertEqual(treasure.treasure_animation, (0,))
        self.assertEqual(game.save_data.gold, 999_980)
        self.assertEqual(game.save_data.opened_treasures, set())
        play_se.assert_not_called()

    def test_touch_trigger_precedes_movement(self) -> None:
        trigger = MapEventTrigger(
            "npc_touch",
            "sample.talk",
            frozenset(("touch",)),
            cells=(MapCell(2, 1),),
        )
        game = game_for(trigger)

        game._update_field(InputState(held_direction=Direction.RIGHT))

        self.assertEqual(game.field.position, FieldPosition(1, 1))
        game._start_field_event.assert_called_once_with(
            "sample.talk",
            release_direction=Direction.RIGHT,
            release_confirm=False,
        )

    def test_blocked_cell_touch_turns_party_before_starting_event(self) -> None:
        for direction in Direction:
            with self.subTest(direction=direction):
                target = MapCell(1 + direction.dx, 1 + direction.dy)
                trigger = MapEventTrigger(
                    "blocked_touch", "sample.talk", frozenset(("touch",)),
                    cells=(target,),
                )
                game = game_for(trigger)
                rows = [list(row) for row in game.current_map.collision_rows]
                rows[target.y][target.x] = "1"
                game.current_map = replace(
                    game.current_map, collision_rows=tuple("".join(row) for row in rows),
                )
                game.field = FieldMovement(
                    game.current_map, start=FieldPosition(1, 1),
                    facing=Direction.DOWN if direction is not Direction.DOWN else Direction.UP,
                )

                def start_event(*args, **kwargs):
                    self.assertIs(game.field.facing, direction)
                    self.assertEqual(game.field.position, FieldPosition(1, 1))
                    self.assertFalse(game.field.is_moving)
                    return True

                game._start_field_event.side_effect = start_event
                game._update_field(InputState(held_direction=direction))

                self.assertIs(game.field.facing, direction)
                self.assertEqual(game.field.position, FieldPosition(1, 1))
                self.assertFalse(game.field.is_walking)
                game._start_field_event.assert_called_once_with(
                    "sample.talk", release_direction=direction, release_confirm=False,
                )

    def test_interact_trigger_uses_the_facing_cell(self) -> None:
        trigger = MapEventTrigger(
            "sign",
            "sample.sign",
            frozenset(("interact",)),
            cells=(MapCell(2, 1),),
        )
        game = game_for(trigger)

        game._update_field(
            InputState(confirm=InputButton(triggered=True, held=True))
        )

        game._start_field_event.assert_called_once_with(
            "sample.sign",
            release_direction=None,
            release_confirm=True,
        )

    def test_interact_reaches_actor_one_cell_beyond_enabled_object(self) -> None:
        actor = MapActor("shopkeeper", MapCell(3, 1), "stationary", 0, "up")
        trigger = MapEventTrigger(
            "shopkeeper_talk",
            "sample.shop",
            frozenset(("touch", "interact")),
            actor_id="shopkeeper",
            offsets=(MapCell(0, 0),),
        )
        without_enabled_object = game_for(
            trigger,
            actors=(actor,),
            width=4,
        )
        without_enabled_object._update_field(
            InputState(confirm=InputButton(triggered=True, held=True))
        )
        without_enabled_object._start_field_event.assert_not_called()

        game = game_for(
            trigger,
            actors=(actor,),
            width=4,
            interact_through_rows=("0000", "0010", "0000"),
        )

        game._update_field(
            InputState(confirm=InputButton(triggered=True, held=True))
        )

        game._start_field_event.assert_called_once_with(
            "sample.shop",
            release_direction=None,
            release_confirm=True,
        )
        self.assertIs(
            game.field_actors.actor("shopkeeper").movement.facing,
            Direction.LEFT,
        )

    def test_interacting_with_character_actor_turns_it_toward_the_party(self) -> None:
        actor = MapActor("elder", MapCell(2, 1), "stationary", 0, "up")
        trigger = MapEventTrigger(
            "elder_talk",
            "sample.talk",
            frozenset(("interact",)),
            actor_id="elder",
            offsets=(MapCell(0, 0),),
        )
        game = game_for(trigger, actors=(actor,))

        game._update_field(
            InputState(confirm=InputButton(triggered=True, held=True))
        )

        self.assertIs(
            game.field_actors.actor("elder").movement.facing,
            Direction.LEFT,
        )
        self.assertIs(game.field.facing, Direction.RIGHT)

    def test_stationary_actor_restores_its_facing_when_event_finishes(self) -> None:
        actor = MapActor("elder", MapCell(2, 1), "stationary", 0, "up")
        trigger = MapEventTrigger(
            "elder_talk",
            "sample.talk",
            frozenset(("interact",)),
            actor_id="elder",
            offsets=(MapCell(0, 0),),
        )
        game = game_for(trigger, actors=(actor,))

        game._update_field(
            InputState(confirm=InputButton(triggered=True, held=True))
        )
        self.assertIs(
            game.field_actors.actor("elder").movement.facing,
            Direction.LEFT,
        )

        game.event_runner = Mock(advance=Mock(return_value=None), is_complete=True)
        game.party_system = Mock(active_party=(object(),), character_states={})
        game.party = game.party_system.active_party
        game.selected_member_index = 0
        game._continue_event()

        self.assertIs(
            game.field_actors.actor("elder").movement.facing,
            Direction.UP,
        )
        self.assertIsNone(game.event_stationary_actor_facing_restore)

    def test_roaming_actor_keeps_its_facing_when_event_finishes(self) -> None:
        actor = MapActor("villager", MapCell(2, 1), "roaming", 0, "up")
        trigger = MapEventTrigger(
            "villager_talk",
            "sample.talk",
            frozenset(("interact",)),
            actor_id="villager",
            offsets=(MapCell(0, 0),),
        )
        game = game_for(trigger, actors=(actor,))

        game._update_field(
            InputState(confirm=InputButton(triggered=True, held=True))
        )
        game.event_runner = Mock(advance=Mock(return_value=None), is_complete=True)
        game.party_system = Mock(active_party=(object(),), character_states={})
        game.party = game.party_system.active_party
        game.selected_member_index = 0
        game._continue_event()

        self.assertIs(
            game.field_actors.actor("villager").movement.facing,
            Direction.LEFT,
        )
        self.assertIsNone(game.event_stationary_actor_facing_restore)

    def test_touching_character_actor_turns_both_characters_toward_each_other(
        self,
    ) -> None:
        actor = MapActor("elder", MapCell(2, 1), "stationary", 0, "up")
        trigger = MapEventTrigger(
            "elder_touch",
            "sample.talk",
            frozenset(("touch",)),
            actor_id="elder",
            offsets=(MapCell(0, 0),),
        )
        game = game_for(trigger, actors=(actor,))
        game.field.facing = Direction.UP

        game._update_field(InputState(held_direction=Direction.RIGHT))

        self.assertIs(game.field.facing, Direction.RIGHT)
        self.assertIs(
            game.field_actors.actor("elder").movement.facing,
            Direction.LEFT,
        )

    def test_step_trigger_runs_only_after_arriving(self) -> None:
        trigger = MapEventTrigger(
            "floor",
            "sample.floor",
            frozenset(("step",)),
            cells=(MapCell(2, 1),),
        )
        game = game_for(trigger)

        game._update_field(InputState(held_direction=Direction.RIGHT))

        self.assertEqual(game.field.position, FieldPosition(2, 1))
        game._start_field_event.assert_called_once_with(
            "sample.floor",
            release_direction=Direction.RIGHT,
            release_confirm=False,
        )
        game._handle_arrived_site.assert_not_called()

    def test_event_release_latch_requires_the_initiating_input_to_be_released(self) -> None:
        trigger = MapEventTrigger(
            "floor", "sample.floor", frozenset(("step",)), cells=(MapCell(2, 1),)
        )
        game = game_for(trigger)
        game.event_release_direction = Direction.RIGHT

        game._update_field(InputState(held_direction=Direction.RIGHT))
        self.assertEqual(game.field.position, FieldPosition(1, 1))

        game._update_field(InputState())
        self.assertIsNone(game.event_release_direction)

    def test_event_controlled_party_move_completes_one_step(self) -> None:
        trigger = MapEventTrigger(
            "floor", "sample.floor", frozenset(("step",)), cells=(MapCell(2, 1),)
        )
        game = game_for(trigger)
        runner = Mock()
        effect = MovePartyEffect(Direction.RIGHT, 1)
        game.event_runner = runner
        game.event_effect = effect
        game.event_move_remaining = 1
        game._continue_event = Mock()

        game._update_event(InputState())

        self.assertEqual(game.field.position, FieldPosition(2, 1))
        runner.complete_effect.assert_called_once_with(effect)
        self.assertIsNone(game.event_effect)
        game._continue_event.assert_called_once_with()

    def test_event_shop_effect_stages_the_requested_shop(self) -> None:
        game = Game.__new__(Game)
        selected_shop = Mock(key="FAIRY_HAMLET_ITEMS")
        effect = OpenShopEffect("FAIRY_HAMLET_ITEMS")
        game.event_runner = Mock(advance=Mock(return_value=effect))
        game.party_system = Mock(active_party=(), character_states={})
        game.shops = (selected_shop,)
        game._begin_screen_change = Mock()

        game._continue_event()

        self.assertIs(game.pending_shop, selected_shop)
        self.assertFalse(game.shop_return_to_debug)
        self.assertIs(game.event_effect, effect)
        game._begin_screen_change.assert_called_once_with(
            GameScreenChange.OPEN_SHOP
        )

    @patch("game.EventMessageOverlay")
    def test_event_message_log_is_added_newest_first_and_capped_at_twenty(
        self,
        _event_message_overlay: Mock,
    ) -> None:
        game = Game.__new__(Game)
        effect = MessageEffect("sample.new")
        game.event_runner = Mock(advance=Mock(return_value=effect))
        game.party_system = Mock(active_party=(), character_states={})
        game.settings = Settings()
        game.event_messages = Mock()
        game.fonts = Mock()
        game.faces = Mock()
        game.character_face_positions = {}
        old_logs = [
            {"message_id": f"sample.old{index}", "arguments": {}}
            for index in range(20)
        ]
        game.save_data = SaveData(logs=old_logs)

        game._continue_event()

        self.assertEqual(len(game.save_data.logs), 20)
        self.assertEqual(game.save_data.logs[0]["message_id"], "sample.new")
        self.assertEqual(game.save_data.logs[-1]["message_id"], "sample.old18")

    @patch("game.EventMessageOverlay")
    def test_repeated_message_moves_to_front_without_evicting_other_logs(
        self, _event_message_overlay: Mock,
    ) -> None:
        game = Game.__new__(Game)
        effect = MessageEffect("sample.old5")
        game.event_runner = Mock(advance=Mock(return_value=effect))
        game.party_system = Mock(active_party=(), character_states={})
        game.settings = Settings()
        game.event_messages = Mock()
        game.fonts = Mock()
        game.faces = Mock()
        game.character_face_positions = {}
        logs = [
            {"message_id": f"sample.old{index}", "arguments": {}}
            for index in range(20)
        ]
        game.save_data = SaveData(logs=list(logs))
        game._continue_event()
        self.assertEqual(game.save_data.logs, [logs[5]] + logs[:5] + logs[6:])
        game._continue_event()
        self.assertEqual(len(game.save_data.logs), 20)
        self.assertEqual(game.save_data.logs[-1], logs[-1])

        # Remove all old duplicates, while preserving different arguments.
        game.save_data.logs = [logs[5], logs[0], logs[5], {
            "message_id": "sample.old5", "arguments": {"VALUE": 1},
        }]
        game._continue_event()
        self.assertEqual(game.save_data.logs, [logs[5], logs[0], {
            "message_id": "sample.old5", "arguments": {"VALUE": 1},
        }])

    def test_closing_event_shop_defers_event_resume_until_fade_finishes(self) -> None:
        game = Game.__new__(Game)
        effect = OpenShopEffect("FAIRY_HAMLET_ITEMS")
        game.pending_screen_change = GameScreenChange.CLOSE_SHOP
        game.shop_return_to_debug = False
        game.debug_screen = None
        game.event_effect = effect
        game.event_runner = Mock()
        game.event_resume_after_fade = False
        game.showing_field = False
        game._finish_shop = Mock()

        game._apply_pending_screen_change()

        game.event_runner.complete_effect.assert_called_once_with(effect)
        self.assertIsNone(game.event_effect)
        self.assertTrue(game.event_resume_after_fade)
        self.assertTrue(game.showing_field)
        self.assertIsNone(game.pending_screen_change)

    def test_event_resumes_when_shop_close_fade_finishes(self) -> None:
        game = Game.__new__(Game)
        game.fade = FadeThroughBlack(1)
        game.fade.start()
        game.fade.update()
        game.palette_shifter = Mock(base_colors=((0, 0, 0),))
        game.fade_bgm = False
        game.event_resume_after_fade = True
        game._continue_event = Mock()

        self.assertTrue(game._update_fade())

        self.assertFalse(game.event_resume_after_fade)
        game._continue_event.assert_called_once_with()

    def test_dungeon_step_finishes_on_the_shop_return_frame(self) -> None:
        game = self._game_for_exploration_event(LaunchMode.PLAYTHROUGH)
        game.debug_dungeon_scene = Mock(waiting_for_event=True)
        game.playthrough_catalog = parse_playthrough({
            "format_version": 1, "menu": [], "events": [{
                "id": "sample.shop", "name": "商人",
                "commands": [{"command": "open_shop", "shop_key": "TEST_SHOP"}],
            }],
        })
        game.shops = (Shop("TEST_SHOP", (), name_ja="道具屋", personality=1),)
        game._begin_screen_change = Mock()
        game._finish_shop = Mock()
        game._refresh_playthrough_menu = Mock()
        game.fade = FadeThroughBlack(1)
        self.assertTrue(game._start_simple_event("sample.shop"))
        game.pending_screen_change = GameScreenChange.CLOSE_SHOP
        game.fade.start()
        game._update_fade()
        game.debug_dungeon_scene.complete_event.assert_not_called()
        game._update_fade()
        self.assertIsNone(game.event_runner)
        game.debug_dungeon_scene.complete_event.assert_called_once_with(succeeded=True)


class GameEventAnimationTest(unittest.TestCase):
    def game(self) -> Game:
        game = game_for(None, width=6, height=6, actors=(
            MapActor("hover", MapCell(1, 1), "stationary", 0, "down", floating=True),
            MapActor("walker", MapCell(0, 3), "roaming", 1, "right"),
            MapActor("hidden", MapCell(3, 3), "roaming", 2, "right",
                     visibility_condition=MapVisibilityCondition("visible", True)),
        ))
        # Start with completed PC/NPC steps and another NPC mid-step.
        game.field.update(Direction.RIGHT)
        hover = game.field_actors.actor("hover").movement
        for _ in range(8):
            hover.update(Direction.DOWN)
        for actor_id in ("walker", "hidden"):
            game.field_actors.actor(actor_id).movement.update(Direction.RIGHT)
        game.field_actors._random = Mock(
            randint=Mock(return_value=30), choice=Mock(return_value=Direction.RIGHT),
        )
        game.input_reader = Mock(poll=Mock(return_value=InputState(
            held_direction=Direction.RIGHT, menu=InputButton(triggered=True),
        )))
        game.alert = Mock()
        game.showing_field = True
        game._update_game_menu = Mock(return_value=False)
        game._update_field_menu_guide = Mock()
        game._update_field_fade_pulse = Mock()
        game._update_battle_scene = Mock(return_value=False)
        game._update_fade = Mock(return_value=False)
        game._update_field = Mock()
        game.event_runner = Mock(context=EventContext.FIELD)
        game._continue_event = Mock()
        return game

    def test_message_and_wait_continue_npc_movement_without_field_input_or_new_events(self) -> None:
        for effect in (MessageEffect("sample.talk"), WaitEffect(180)):
            with self.subTest(effect=effect):
                game = self.game()
                game.event_effect = effect
                game.event_wait_remaining = 180
                game.event_message = Mock(update=Mock(return_value=False))
                walker = game.field_actors.actor("walker")
                hidden = game.field_actors.actor("hidden")
                walker_position = (walker.movement.world_x, walker.movement.world_y)
                hidden_position = (hidden.movement.world_x, hidden.movement.world_y)
                hidden_wait = hidden.roam_wait_frames
                walking_image = Mock(width=384, height=384)
                actor_image = Mock(width=192, height=128)
                px = Mock(frame_count=0)
                renderer = FieldRenderer(game.current_map, screen_width=80,
                                         screen_height=80, pyxel_api=px)
                frames = {"player": set(), "hover": set(), "walker": set()}
                for frame in range(80):
                    game.update()
                    px.blt.reset_mock()
                    renderer.draw(game.field, actors=game.field_actors,
                                  player_character_image=walking_image, player_floating=True,
                                  actor_character_image=actor_image, frame_count=frame)
                    for draw in px.blt.call_args_list:
                        if draw.args[2] is walking_image:
                            frames["player"].add(draw.args[3])
                        elif draw.args[2] is actor_image:
                            kind = "hover" if draw.args[3] < 48 else "walker"
                            frames[kind].add(draw.args[3])
                self.assertEqual(frames["player"], {0, 16, 32})
                self.assertEqual(frames["hover"], {0, 16, 32})
                self.assertGreaterEqual(len(frames["walker"]), 2)
                self.assertTrue(frames["walker"].issubset({48, 64, 80}))
                self.assertEqual(game.field.position, FieldPosition(2, 1))
                self.assertFalse(game.field.is_walking)
                self.assertIsNone(game.field.arrived_position)
                self.assertEqual(game.field_actors.actor("hover").movement.position,
                                 FieldPosition(1, 2))
                self.assertFalse(game.field_actors.actor("hover").movement.is_walking)
                self.assertNotEqual((walker.movement.world_x, walker.movement.world_y), walker_position)
                self.assertIs(walker.movement.facing, Direction.RIGHT)
                game.field_actors._random.choice.assert_called()
                self.assertEqual((hidden.movement.world_x, hidden.movement.world_y), hidden_position)
                self.assertEqual(hidden.roam_wait_frames, hidden_wait)
                self.assertEqual(hidden.movement.walking_frame_count, 1)
                game._update_field.assert_not_called()
                game._start_field_event.assert_not_called()
                game._handle_arrived_site.assert_not_called()
                game.event_runner.complete_effect.assert_not_called()
                if isinstance(effect, WaitEffect):
                    self.assertEqual(game.event_wait_remaining, 100)
                else:
                    self.assertEqual(game.event_message.update.call_count, 80)

    def test_roaming_wait_expires_and_starts_a_new_step_during_a_message(self) -> None:
        game = self.game()
        game.event_effect = MessageEffect("sample.talk")
        game.event_message = Mock(update=Mock(return_value=False))
        walker = game.field_actors.actor("walker")
        walker.movement.stop()
        walker.roam_wait_frames = 2
        game.update()
        self.assertEqual(walker.roam_wait_frames, 1)
        game.update()
        self.assertEqual(walker.roam_wait_frames, 0)
        self.assertFalse(walker.movement.is_moving)
        game.update()
        self.assertTrue(walker.movement.is_moving)
        self.assertEqual(walker.movement.world_x, walker.movement.speed)
        game.event_runner.complete_effect.assert_not_called()

    def test_only_the_conversation_partner_pauses_until_the_event_finishes(self) -> None:
        for activation in ("touch", "interact"):
            for effect in (MessageEffect("sample.talk"), WaitEffect(180)):
                with self.subTest(activation=activation, effect=effect):
                    game = self.game()
                    trigger = MapEventTrigger("talk", "sample.talk", frozenset((activation,)),
                                              actor_id="walker", offsets=(MapCell(0, 0),))
                    game.current_map = replace(game.current_map,
                        actors=(*game.current_map.actors,
                                MapActor("bystander", MapCell(4, 4), "roaming", 3, "left")),
                        actor_event_triggers=MappingProxyType({"walker": (trigger,)}))
                    game.field_actors = FieldActors(game.current_map, random_source=Mock(
                        randint=Mock(return_value=30), choice=Mock(return_value=Direction.LEFT),
                    ))
                    game.field = FieldMovement(game.current_map, start=FieldPosition(1, 3))
                    game.event_runner = None
                    self.assertTrue(game._try_field_trigger(activation, 0, 3))
                    self.assertEqual(game.event_conversation_actor_id, "walker")
                    game.event_runner = Mock(context=EventContext.FIELD)
                    game.event_effect = effect
                    game.event_wait_remaining = 180
                    game.event_message = Mock(update=Mock(return_value=False))
                    walker = game.field_actors.actor("walker")
                    bystander = game.field_actors.actor("bystander")
                    walker.roam_wait_frames = 0
                    bystander.roam_wait_frames = 0
                    for _ in range(10):
                        game.update()
                    self.assertEqual(walker.movement.position, FieldPosition(0, 3))
                    self.assertIs(walker.movement.facing, Direction.RIGHT)
                    self.assertFalse(walker.movement.is_moving)
                    self.assertEqual(walker.roam_wait_frames, 0)
                    self.assertEqual(bystander.movement.position, FieldPosition(3, 4))
                    game.event_runner.complete_effect.assert_not_called()
                    game.event_runner = Mock(context=EventContext.FIELD,
                                             advance=Mock(return_value=None), is_complete=True)
                    game.party_system = Mock(active_party=(), character_states={})
                    game.selected_member_index = 0
                    Game._continue_event(game)
                    self.assertIsNone(game.event_conversation_actor_id)
                    game.event_runner = Mock(context=EventContext.FIELD)
                    game.event_effect = WaitEffect(180)
                    game.event_wait_remaining = 180
                    walker.roam_wait_frames = 0
                    game.field_actors._random.choice.return_value = Direction.RIGHT
                    game.field = FieldMovement(game.current_map, start=FieldPosition(2, 2))
                    game.update()
                    self.assertTrue(walker.movement.is_moving)

    def test_aborting_an_event_releases_the_conversation_partner(self) -> None:
        game = self.game()
        game.event_conversation_actor_id = "walker"
        game._abort_event(ValueError("preview conversation"))
        self.assertIsNone(game.event_conversation_actor_id)

    def test_conversation_partner_keeps_its_roaming_wait_time(self) -> None:
        game = self.game()
        game.event_conversation_actor_id = "walker"
        game.event_effect = MessageEffect("sample.talk")
        game.event_message = Mock(update=Mock(return_value=False))
        walker = game.field_actors.actor("walker")
        walker.movement.stop()
        walker.roam_wait_frames = 40
        for _ in range(5):
            game.update()
        self.assertEqual(walker.roam_wait_frames, 40)
        self.assertIs(walker.movement.facing, Direction.RIGHT)

    def test_roaming_npc_does_not_enter_the_partys_controlled_destination(self) -> None:
        game = self.game()
        game.current_map = replace(game.current_map, actors=(
            MapActor("walker", MapCell(3, 2), "roaming", 1, "left"),
        ))
        game.field = FieldMovement(game.current_map, start=FieldPosition(2, 1))
        game.field.update(Direction.DOWN)
        game.field_actors = FieldActors(game.current_map, random_source=Mock(
            randint=Mock(return_value=30), choice=Mock(return_value=Direction.LEFT),
        ))
        walker = game.field_actors.actor("walker")
        walker.roam_wait_frames = 0
        game.event_effect = MovePartyEffect(Direction.DOWN, 1)
        game.event_move_remaining = 1
        game.update()
        self.assertEqual(walker.movement.position, FieldPosition(3, 2))
        self.assertFalse(walker.movement.is_moving)
        self.assertGreater(game.field.world_y, 16)

    def test_controlled_party_moves_cannot_enter_hidden_border(self) -> None:
        game = self.game()
        game.field = FieldMovement(game.current_map, start=FieldPosition(2, 1))
        walker = game.field_actors.actor("walker").movement
        walker.position = FieldPosition(3, 1)
        walker.stop()
        game.event_effect = MovePartyEffect(Direction.UP, 1)
        game.event_move_remaining = 1
        game._abort_event = Mock()

        game.update()

        game._abort_event.assert_called_once()
        self.assertIn("controlled movement is blocked", str(game._abort_event.call_args.args[0]))
        self.assertEqual(game.field.position, FieldPosition(2, 1))
        self.assertEqual(walker.position, FieldPosition(3, 1))
        self.assertFalse(game.field.is_moving)
        self.assertFalse(walker.is_moving)

    def test_controlled_actor_enters_from_below_map_and_completes_all_five_steps(self) -> None:
        game = self.game()
        game.current_map = compiled_map(None, width=36, height=28, actors=(
            MapActor("walker", MapCell(17, 28), "stationary", 0, "up"),
        ))
        game.field = FieldMovement(game.current_map, start=FieldPosition(17, 20))
        game.field_actors = FieldActors(game.current_map)
        effect = MoveActorEffect("walker", Direction.UP, 5)
        game.event_effect = effect
        game.event_move_remaining = 5
        game._abort_event = Mock()

        for _ in range(40):
            game.update()

        game._abort_event.assert_not_called()
        walker = game.field_actors.actor("walker").movement
        self.assertEqual(walker.position, FieldPosition(17, 23))
        self.assertFalse(walker.is_moving)
        game.event_runner.complete_effect.assert_called_once_with(effect)
        game._continue_event.assert_called_once_with()

    def test_controlled_actor_still_stops_at_blocked_border_or_outside_destination(self) -> None:
        for position in (FieldPosition(3, 1), FieldPosition(3, 0)):
            with self.subTest(position=position):
                game = self.game()
                game.current_map = replace(game.current_map, collision_rows=("000100",) + ("000000",) * 5)
                game.field = FieldMovement(game.current_map, start=FieldPosition(2, 1))
                game.field_actors = FieldActors(game.current_map)
                walker = game.field_actors.actor("walker").movement
                walker.position = position
                walker.stop()
                game.event_effect = MoveActorEffect("walker", Direction.UP, 1)
                game.event_move_remaining = 1
                game._abort_event = Mock()

                game.update()

                game._abort_event.assert_called_once()
                self.assertIn("controlled movement is blocked", str(game._abort_event.call_args.args[0]))
                self.assertEqual(walker.position, position)
                self.assertFalse(walker.is_moving)

    def test_controlled_moves_cannot_enter_another_characters_destination(self) -> None:
        for first_mover in ("party", "actor"):
            with self.subTest(first_mover=first_mover):
                game = self.game()
                game.current_map = replace(game.current_map, actors=(
                    MapActor("walker", MapCell(2, 0), "roaming", 1, "down"),
                ))
                game.field = FieldMovement(game.current_map, start=FieldPosition(1, 1))
                game.field_actors = FieldActors(game.current_map)
                walker = game.field_actors.actor("walker")
                if first_mover == "party":
                    game.field.update(Direction.RIGHT)
                    game.event_effect = MoveActorEffect("walker", Direction.DOWN, 1)
                    candidate = walker.movement
                else:
                    game.field_actors.update("walker", Direction.DOWN, party_position=game.field.position)
                    game.event_effect = MovePartyEffect(Direction.RIGHT, 1)
                    candidate = game.field
                game.event_move_remaining = 1
                game._abort_event = Mock()
                game.update()
                self.assertFalse(candidate.is_moving)
                game._abort_event.assert_called_once()
                self.assertIn("controlled movement is blocked", str(game._abort_event.call_args.args[0]))

    def test_controlled_movement_advances_animation_only_once_per_frame(self) -> None:
        for effect in (MovePartyEffect(Direction.DOWN, 1), MoveActorEffect("walker", Direction.RIGHT, 1)):
            with self.subTest(effect=effect):
                game = self.game()
                game.field = FieldMovement(game.current_map, start=FieldPosition(2, 1))
                game.event_effect = effect
                game.event_move_remaining = 1
                if isinstance(effect, MoveActorEffect):
                    game.event_conversation_actor_id = "walker"
                movement = (game.field if isinstance(effect, MovePartyEffect)
                            else game.field_actors.actor("walker").movement)
                walker = game.field_actors.actor("walker")
                walker_wait = walker.roam_wait_frames
                initial_frame = movement.walking_frame_count
                initial_position = (movement.world_x, movement.world_y)
                for frame in range(1, 5):
                    game.update()
                    self.assertEqual(movement.walking_frame_count, initial_frame + frame)
                    self.assertEqual((movement.world_x, movement.world_y), (
                        initial_position[0] + effect.direction.dx * movement.speed * frame,
                        initial_position[1] + effect.direction.dy * movement.speed * frame,
                    ))
                    if isinstance(effect, MoveActorEffect):
                        self.assertEqual(walker.roam_wait_frames, walker_wait)
                if isinstance(effect, MovePartyEffect):
                    self.assertGreater(walker.movement.world_x, walker.movement.speed)
                game.event_runner.complete_effect.assert_not_called()

    def test_conversation_partner_stays_paused_while_another_actor_is_controlled(self) -> None:
        game = self.game()
        game.current_map = replace(game.current_map, actors=(
            MapActor("walker", MapCell(0, 3), "roaming", 1, "right"),
            MapActor("bystander", MapCell(4, 3), "roaming", 2, "up"),
        ))
        game.field_actors = FieldActors(game.current_map, random_source=Mock(
            randint=Mock(return_value=30), choice=Mock(return_value=Direction.LEFT),
        ))
        game.event_conversation_actor_id = "walker"
        game.event_effect = MoveActorEffect("bystander", Direction.UP, 1)
        game.event_move_remaining = 1
        walker = game.field_actors.actor("walker")
        bystander = game.field_actors.actor("bystander")
        walker.roam_wait_frames = bystander.roam_wait_frames = 0
        for _ in range(4):
            game.update()
        self.assertFalse(walker.movement.is_moving)
        self.assertEqual(walker.movement.position, FieldPosition(0, 3))
        self.assertEqual(bystander.movement.walking_frame_count, 4)
        self.assertEqual(bystander.movement.world_y, 3 * 16 - 4 * bystander.movement.speed)

    def test_controlled_actor_resumes_roaming_while_other_npcs_keep_moving(self) -> None:
        game = self.game()
        game.current_map = replace(game.current_map, actors=(
            MapActor("walker", MapCell(0, 3), "roaming", 1, "right"),
            MapActor("bystander", MapCell(4, 3), "roaming", 2, "left"),
        ))
        game.field_actors = FieldActors(game.current_map, random_source=Mock(
            randint=Mock(return_value=30), choice=Mock(return_value=Direction.LEFT),
        ))
        walker = game.field_actors.actor("walker")
        bystander = game.field_actors.actor("bystander")
        walker.roam_wait_frames = bystander.roam_wait_frames = 0
        effect = MoveActorEffect("walker", Direction.RIGHT, 1)
        game.event_effect = effect
        game.event_move_remaining = 1
        for _ in range(8):
            game.update()
        self.assertEqual(walker.movement.position, FieldPosition(1, 3))
        self.assertEqual(bystander.movement.position, FieldPosition(3, 3))
        self.assertEqual(walker.roam_wait_frames, 0)
        game.event_runner.complete_effect.assert_called_once_with(effect)
        game.event_effect = WaitEffect(180)
        game.event_wait_remaining = 180
        game.field_actors._random.choice.return_value = Direction.RIGHT
        game.update()
        self.assertIs(walker.movement.facing, Direction.RIGHT)
        self.assertEqual(walker.movement.world_x, 16 + walker.movement.speed)


if __name__ == "__main__":
    unittest.main()
