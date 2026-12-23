"""Coordinate the currently playable field-first game flow."""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Iterable, Mapping
from enum import Enum, auto
from pathlib import Path

import pyxel

from attack_pose import AttackPoseDataError
from battle_command_memory import BattleCommandMemory
from game_data import (
    GameDataError,
    create_party,
    load_character_records,
    load_items,
    load_monsters,
    load_shops,
    load_skills,
    load_spells,
)
from ui.debug_menu import DebugMenuOverlay, DebugShopTarget
from ui.auto_battle import AutoBattleOverlay
from ui.auto_recovery import AutoRecoveryOverlay
from ui.spell_learned import SpellLearnedPopup
from ui.debug_text import DEBUG_TEXT
from ui.debug_encounter import DebugEncounterState
from ui.event_message import wrap_japanese_message
from ui.facility_choice import FacilityChoice, FacilityChoiceOverlay
from ui.blacksmith import BlacksmithOverlay
from ui.join_party import JoinPartyOverlay, JoinPartyReplacementOverlay, LeavePartyOverlay
from ui.learn_skill import LearnSkillOverlay
from ui.merchant_offer import MerchantOfferOverlay
from ui.trial_party import TrialPartyOverlay
from debug_dungeon import DebugDungeon, DungeonProgress, DungeonStep, load_dungeons
from scenes.debug_dungeon import DebugDungeonScene
from scenes.playthrough import TOWN_IMAGE_ID, PlaythroughScene
from ui.destination_map import WORLD_MAP_IMAGE_ID, WorldMapPosition
from resources.maps import MapRandomEncounter
from systems.encounter import EncounterGenerationError
from resources.playthrough import (
    PlaythroughCatalog, PlaythroughEntry, parse_playthrough, read_playthrough_source,
    validate_menu_dungeons,
)
from systems.blacksmith import BlacksmithSystem
from systems.events import (
    ElvenArcanumMerchantEffect, FacilityChoiceEffect, JoinPartyReplacementEffect, LearnSkillChoiceEffect,
    LeavePartyChoiceEffect, NpcEquipmentReturnedEffect, OpenBlacksmithEffect, PartyJoinedEffect, PartyLeftEffect,
    SimpleMessageEffect, SpellUnsealedEffect, TrialPartyChoiceEffect, event_has_action,
)
from systems.save import PLAYTHROUGH_SAVE_DIRECTORY
from ui.teleport_menu import TeleportMenuOverlay, TeleportTarget
from ui.game_menu import GameMenuAction, GameMenuOverlay
from ui.field_menu_guide import FieldMenuGuide
from ui.hint import HintOverlay
from ui.knockout_order import KnockoutOrderOverlay
from ui.control_guide import ControlGuideOverlay, ControlGuideResult
from ui.equipment_menu import (
    EQUIP_SE_ID,
    EquipmentMenuDataError,
    EquipmentMenuOverlay,
)
from ui.item_menu import (
    ItemMenuDataError,
    ItemMenuOverlay,
)
from ui.information_menu import (
    InformationMenuDataError,
    InformationMenuOverlay,
)
from ui.status_menu import (
    StatusMenuDataError,
    StatusMenuOverlay,
)
from ui.spell_menu import (
    SpellMenuDataError,
    SpellMenuOverlay,
)
from ui.shop import ShopOverlay, ShopUiDataError
from event_flags import ITEM_INDEX_SHOW_ALL, unlocked_event_spell_keys
from field import FieldActors, FieldMovement, FieldPosition
from field_birds import WorldMapBirds
from input import (
    Direction,
    InputAction,
    InputBindings,
    InputDevice,
    InputState,
    PyxelInputReader,
)
from item import ELVEN_ARCANUM_KEY, ItemDataError, ItemSpecial
from localization import Localizer, format_number
from member import (
    BATTLE_PARTY_MEMBER_COUNT,
    CharacterDefinition,
    EquipmentSet,
    FacePosition,
    FormationRow,
    Member,
    MemberDataError,
    Race,
    required_experience_for_level,
)
from systems.auto_recovery import valid_config_for_party
from monster import MonsterDataError
from resources import (
    TRANSPARENT_INDEX,
    AudioResourceError,
    BgmPlayer,
    CompiledMap,
    DataResourceError,
    EventCatalog,
    FontResourceError,
    FontResources,
    FontRole,
    ImageResourceError,
    ImageResources,
    MapDestination,
    MapResourceError,
    MapResources,
    SE_CHANNEL,
    play_se,
    set_se_volume,
)
from resources.audio import TELEPORT_SE_ID, list_bgm_ids
from systems.conditions import evaluate_condition
from resources.event_messages import (
    EventMessageCatalog,
    EventMessageResourceError,
)
from rendering import (
    DEFAULT_FADE_FRAME_COUNT,
    DIMMED_PALETTE,
    MONOCHROME_PALETTE,
    FadeEvent,
    FadePhase,
    FadeThroughBlack,
    ScreenFlash,
    ScreenBrightness,
    ScreenShake,
    EncounterTransition,
    FIELD_ACTOR_CHARACTER_SET_HEIGHT,
    FIELD_ACTOR_CHARACTER_SET_WIDTH,
    FIELD_CHARACTER_ASSET_ID,
    FIELD_PLAYER_CHARACTER_ASSET_ID,
    FIELD_PLAYER_CHARACTER_SET_HEIGHT,
    FIELD_PLAYER_CHARACTER_SET_WIDTH,
    FIELD_PLAYER_CHARACTER_SETS_PER_ROW,
    FIELD_PROP_ASSET_ID,
    FIELD_TREASURE_ASSET_ID,
    floating_phase_offset,
    FieldRenderer,
    PaletteShifter,
)
from scenes import (
    BattleDataError,
    BattleEncounter,
    BattlePhase,
    BattleResult,
    BattleScene,
    TitleScene,
)
from skill import SkillDataError
from shop import BLACKSMITH_SHOP_KEY, Shop, ShopDataError
from spell import SpellDataError
from spell_effect import SpellEffectDataError
from state import DisplayMode, Difficulty, Language, LaunchMode, SaveData, Settings
from systems import (
    AUTO_SAVE_SLOT,
    ChangeBgmEffect,
    StopBgmEffect,
    ResetGameEffect,
    ForceFieldMoveEffect,
    ChangeBrightnessEffect,
    ShakeScreenEffect,
    DebugPartyEditor,
    DebugPartyError,
    EventContext,
    EventRunner,
    EventRuntimeError,
    FlashScreenEffect,
    ENCOUNTER_THRESHOLD,
    EncounterSystem,
    InventorySystem,
    LoadedGameState,
    MessageEffect,
    ItemReceivedEffect,
    JoinPartyChoiceEffect,
    FaceActorEffect,
    FacePartyEffect,
    MoveActorEffect,
    MovePartyEffect,
    OpenShopEffect,
    PartySystem,
    PlaySeEffect,
    StartBattleEffect,
    WaitEffect,
    SaveRepository,
    SaveSlotSummary,
    SaveSystemError,
    SettingsRepository,
    SettingsSystemError,
    ShopSystem,
    TravelSystem,
    TreasureOpenStatus,
    TreasureSystem,
    create_save_document,
    restore_save_document,
)
from world_sites import WorldSiteCatalog

from text_catalog import TextCatalog, TextCatalogError
from ui import (
    CursorTarget,
    DEFAULT_TEXT_COLOR,
    DISABLED_COLOR,
    EventMessageDataError,
    EventMessageOverlay,
    MessageOverlay,
    LocalizedWindowTextFactory,
    NEGATIVE_COLOR,
    POSITIVE_COLOR,
    RESERVE_MEMBER_TEXT_COLOR,
    SaveMenuDataError,
    SaveMenuOverlay,
    StartMenuDataError,
    StartMenuOverlay,
    WindowFactory,
    WindowCursor,
    WindowText,
    WINDOW_ANIMATION_FRAME_COUNT,
    draw_tagged_text,
    format_play_time,
    input_icon_tag,
    pad,
    tagged_text_width,
)
from ui.formation_arrow import (
    FORMATION_ARROW_BANK,
    FORMATION_ARROW_COLKEY,
    FORMATION_ARROW_FRAME_DURATION,
    FORMATION_ARROW_HEIGHT,
    FORMATION_ARROW_LEFT_X,
    FORMATION_ARROW_RIGHT_X,
    FORMATION_ARROW_WIDTH,
    FORMATION_ARROW_Y,
)

APP_ROOT = Path(__file__).resolve().parent
SCREEN_WIDTH = 256
SCREEN_HEIGHT = 240
FPS = 60

FIELD_FADE_ENCOUNTER_MULTIPLIER = 2
FIELD_FADE_PULSE_PALETTE = DIMMED_PALETTE
FIELD_FADE_PULSE_TARGET_COLOR = 0x000000
FIELD_FADE_PULSE_MIN_BASE_RATE = 0.5
FIELD_FADE_PULSE_CYCLE_FRAME_COUNT = 90
FIELD_FADE_PULSE_HALF_CYCLE_FRAME_COUNT = FIELD_FADE_PULSE_CYCLE_FRAME_COUNT // 2

MENU_COMMANDS = (
    ("heal", "menu.command.heal"),
    ("item", "menu.command.item"),
    ("spell", "menu.command.spell"),
    ("equip", "menu.command.equip"),
    ("status", "menu.command.status"),
    ("sort", "menu.command.sort"),
    ("info", "menu.command.info"),
    ("config", "menu.command.settings"),
    ("save", "menu.command.save"),
)
DIFFICULTY_TEXT_KEYS = {
    Difficulty.NORMAL: "menu.difficulty.normal",
    Difficulty.HARD: "menu.difficulty.hard",
}
MENU_INFO_TEXT_KEYS = (
    "menu.info.gold",
    "menu.info.experience",
    "menu.info.difficulty",
    "menu.info.play_time",
)
MENU_CLOSE_GUIDE_TEXT_KEY = "menu.close_guide"
TREASURE_GOLD_TEXT_KEY = "treasure.found_gold"
TREASURE_ITEM_TEXT_KEY = "treasure.found_item"
TREASURE_GOLD_RECEIVED_TEXT_KEY = "treasure.received_gold"
TREASURE_ITEM_RECEIVED_TEXT_KEY = "treasure.received_item"
EVENT_ITEM_RECEIVED_TEXT_KEY = "event.received_item"
EVENT_SUB_PC_LIMIT_TEXT_KEY = "event.join_party.sub_pc_limit_reached"
TREASURE_CAPACITY_TEXT_KEY = "treasure.capacity_exceeded"
TREASURE_OPEN_SE_ID = "treasure_open"
FIELD_POISON_SE_ID = "field_poison"
FIELD_MEMBER_DEAD_TEXT_KEY = "field.member.dead"
FIELD_MEMBER_ADVANCED_TEXT_KEY = "field.member.advanced"
FIELD_PARTY_ANNIHILATED_TEXT_KEY = "field.party.annihilated"
DEFEAT_RETURN_MESSAGE_TEXT_KEY = "defeat.return.message"
DEFEAT_RETURN_FACE_POSITION = FacePosition(0, 224)
HINT_SHOWN_FLAG_PREFIX = "hint.shown."
FIRST_BATTLE_HINT_ID = "first_battle"
FIRST_NPC_EQUIPMENT_RETURN_HINT_ID = "first_npc_equipment_return"
FIRST_RESULT_HINT_ID = "first_result"
FIRST_WORLD_MAP_HINT_ID = "first_world_map"
FIRST_DUNGEON_EXIT_HINT_ID = "first_dungeon_exit"
FIRST_DEFEAT_RESTART_HINT_ID = "first_defeat_restart"
EQUIPMENT_SKILL_HINTS = (
    ("Power Hit", ItemSpecial.POWER_HIT, "equip_power_hit"),
    ("Retaliate", ItemSpecial.RETALIATE, "equip_retaliate"),
)
MENU_MEMBER_TEXT_KEYS = (
    "menu.member.hp",
    "menu.member.mp",
    "term.formation.reserve",
)
SETTINGS_TEXT_KEYS = (
    "settings.language.label",
    "settings.language.ja",
    "settings.language.en",
    "settings.language.zhcn",
    "settings.bgm.label",
    "settings.se.label",
    "settings.screen_size.label",
    "settings.screen_size.fullscreen",
    "settings.display.label",
    "settings.display.pixel",
    "settings.display.smooth",
    "settings.in_game_hints.label",
    "settings.screen_flash.label",
    "settings.screen_flash.normal",
    "settings.screen_flash.reduced",
    "settings.command_memory.label",
    "auto_battle.title",
    "settings.return_title",
    "settings.quit",
    "settings.confirm.return_title",
    "settings.confirm.quit",
    "settings.yes",
    "settings.no",
    "settings.on",
    "settings.off",
)
SETTINGS_ROWS = (
    ("language", 2),
    ("bgm", 5),
    ("se", 8),
    ("screen_size", 11),
    ("display", 14),
    ("screen_flash", 17),
    ("in_game_hints", 20),
    ("command_memory", 23),
    ("auto_battle", 26),
    ("debug", 29),
    ("return_title", 32),
    ("quit", 35),
)
SETTINGS_GUIDE_KEYS = {
    "in_game_hints": "settings.guide.in_game_hints",
    "language": "settings.guide.language",
    "bgm": "settings.guide.bgm",
    "se": "settings.guide.se",
    "screen_size": "settings.guide.screen_size",
    "display": "settings.guide.display",
    "screen_flash": "settings.guide.screen_flash",
    "command_memory": "settings.guide.command_memory",
}
LANGUAGE_SEQUENCE = (
    Language.JAPANESE,
    Language.ENGLISH,
    Language.SIMPLIFIED_CHINESE,
)
DISPLAY_SEQUENCE = (DisplayMode.PIXEL, DisplayMode.SMOOTH)
MOCK_INPUT_DEVICE = InputDevice.KEYBOARD
FACES_IMAGE_ID = "faces/faces"
WORLD_MAP_ID = "worldmap"
NEW_GAME_MAP_ID = "fairy_village"
NEW_GAME_START_POSITION = FieldPosition(x=39, y=43)
NEW_GAME_START_FACING = Direction.LEFT
NEW_GAME_EVENT_ID = "fairy_village.prologue"
RUNTIME_TEXTS_PATH = APP_ROOT / "data" / "texts.json"
SITE_MAP_FADE_FRAME_COUNT = 12
SITE_NAME_FONT_ROLE = FontRole.LARGE
SITE_NAME_LABEL_GAP = 1
SITE_FACING_DIRECTIONS = {
    "up": Direction.UP,
    "right": Direction.RIGHT,
    "down": Direction.DOWN,
    "left": Direction.LEFT,
}
PARTY_WINDOW_GRID = (0, 0, 48, 60)
PARTY_MEMBER_ROW_HEIGHT = 9
PARTY_MEMBER_ROW_HEIGHT_WITHOUT_RESERVE = 11
PARTY_FACE_X = {
    True: 20,
    False: 32,
}
PARTY_FACE_Y = 10
PARTY_FACE_SIZE = 32
PARTY_NAME_TEXT_X = 17
PARTY_POINT_TEXT_X = 19
PARTY_STATUS_TEXT_X = 32
PARTY_RECOVERY_TEXT_X = 39
PARTY_CURSOR_X = 3
PARTY_CURSOR_Y = 5
RESERVE_MEMBER_Y_OFFSET_GRID = 2
SORT_SOURCE_CURSOR_X_OFFSET = 1
ALERT_SE_ID = "alert"
ALERT_FRAME_COUNT = 3
ALERT_CAMERA_X = (0, 0, 1, -1)
SETTINGS_WINDOW_GRID = (4, 4, 56, 52)
SETTINGS_LABEL_X = 4
SETTINGS_VALUE_X = 30
SETTINGS_CURSOR_X = 2
SETTINGS_GUIDE_X = 4
SETTINGS_GUIDE_Y = 41
SETTINGS_GUIDE_ROW_HEIGHT = 3
CONFIRMATION_WINDOW_GRID = (8, 22, 48, 16)
CONFIRMATION_CURSOR_X = 4
CONFIRMATION_YES_Y = 8
CONFIRMATION_NO_Y = 11
SE_PREVIEW_SE_ID = "spell_healing1"
GAME_SETTINGS_ENV = "DA0_GAME_SETTINGS"
WELCOME_BGM_ID = "da3-welcome"
PLAYTHROUGH_BGM_ID = "da3-field"
ENCOUNTER_JINGLE_ID = "da3-encount"
INITIAL_GOLD = 0
INITIAL_PARTY_KEYS = ("Fiora", "Cerion")


class GameScreenChange(Enum):
    """Screen replacement applied only while fully black."""

    SHOW_FIELD = auto()
    SHOW_MENU = auto()
    OPEN_RECOVERY = auto()
    CLOSE_RECOVERY = auto()
    OPEN_ITEM = auto()
    CLOSE_ITEM = auto()
    OPEN_SPELL = auto()
    CLOSE_SPELL = auto()
    OPEN_EQUIPMENT = auto()
    CLOSE_EQUIPMENT = auto()
    OPEN_STATUS = auto()
    CLOSE_STATUS = auto()
    OPEN_INFO = auto()
    CLOSE_INFO = auto()
    OPEN_SAVE = auto()
    CLOSE_SAVE = auto()
    OPEN_SHOP = auto()
    CLOSE_SHOP = auto()
    CHANGE_MAP = auto()
    FORCE_FIELD_MOVE = auto()
    TELEPORT = auto()
    PLAYTHROUGH_TELEPORT = auto()
    SHOW_START_MENU = auto()
    SHOW_CONTROL_GUIDE = auto()
    START_GAME = auto()
    START_DEBUG_DUNGEON = auto()
    EXIT_DEBUG_DUNGEON = auto()


class MenuAlertEffect:
    """Reproduce DA2's short error sound and horizontal screen shake."""

    def __init__(self) -> None:
        self.remaining_frames = 0

    @property
    def camera_x(self) -> int:
        return ALERT_CAMERA_X[self.remaining_frames]

    def start(self) -> None:
        play_se(ALERT_SE_ID)
        self.remaining_frames = ALERT_FRAME_COUNT

    def update(self) -> None:
        if self.remaining_frames > 0:
            self.remaining_frames -= 1


def localized_menu_texts(
    catalog: TextCatalog,
    language: Language,
) -> dict[str, str]:
    """Resolve every menu term from the shared text catalog."""

    if not isinstance(catalog, TextCatalog):
        raise TypeError("catalog must be a TextCatalog")
    localizer = Localizer(language)
    keys = (
        *(text_key for _command_key, text_key in MENU_COMMANDS),
        *MENU_INFO_TEXT_KEYS,
        *DIFFICULTY_TEXT_KEYS.values(),
        MENU_CLOSE_GUIDE_TEXT_KEY,
        *MENU_MEMBER_TEXT_KEYS,
        *SETTINGS_TEXT_KEYS,
    )
    localized: dict[str, str] = {}
    for key in keys:
        text = catalog.text(key, localizer)
        if not text:
            raise GameDataError(f"ゲーム用テキストが見つかりません: {key}")
        localized[key] = text

    for key in SETTINGS_GUIDE_KEYS.values():
        if not any(catalog.lines(key, localizer)):
            raise GameDataError(f"ゲーム用テキストが見つかりません: {key}")

    close_guide = localized[MENU_CLOSE_GUIDE_TEXT_KEY]
    if close_guide.count("%CANCEL%") != 1:
        raise GameDataError(f"{MENU_CLOSE_GUIDE_TEXT_KEY}には%CANCEL%が1つ必要です")
    return localized


class Game:
    """Own title, load, and gameplay state and Pyxel callbacks."""

    launch_mode: LaunchMode = LaunchMode.NORMAL

    def __init__(
        self,
        *,
        settings: Settings,
        palette_shifter: PaletteShifter,
        settings_repository: SettingsRepository | None = None,
        launch_mode: LaunchMode = LaunchMode.NORMAL,
    ) -> None:
        if not isinstance(settings, Settings):
            raise TypeError("settings must be Settings")
        if not isinstance(launch_mode, LaunchMode):
            raise TypeError("launch_mode must be LaunchMode")
        self.launch_mode = launch_mode
        self._preferred_language = settings.language
        self.settings = (
            settings.with_language(Language.JAPANESE)
            if launch_mode is LaunchMode.EXHIBITION
            else settings
        )
        self.battle_command_memory = BattleCommandMemory()
        self.settings_repository = (
            SettingsRepository() if settings_repository is None else settings_repository
        )
        self.applied_screen_scale = settings.screen_scale
        self.palette_shifter = palette_shifter
        self.screen_brightness = ScreenBrightness()
        self.palette_shifter.set_brightness(self.screen_brightness.rate)
        self.input_reader = create_game_input_reader()
        self.alert = MenuAlertEffect()
        self.game_menu: GameMenuOverlay | None = None
        self._game_menu_resume_waiting = False
        self._game_menu_return_waiting = False

        self._apply_se_volume()
        self.bgm = BgmPlayer(volume=self.settings.bgm_volume)
        self.bgm.play(WELCOME_BGM_ID)
        initial_party_level = 3 if launch_mode is LaunchMode.EXHIBITION else 1
        self.character_records = load_character_records()
        character_definitions = tuple(
            CharacterDefinition.from_record(record) for record in self.character_records
        )
        self.save_data = SaveData(
            gold=INITIAL_GOLD,
            experience=required_experience_for_level(initial_party_level),
            departure_locked_character_keys={
                definition.key for definition in character_definitions
                if definition.initially_departure_locked
            },
        )
        self.items = load_items()
        self.monsters = load_monsters()
        self.inventory_system = InventorySystem(self.items)
        self.skills = load_skills()
        self.spells = load_spells()
        self.party = create_party(
            self.items,
            self.skills,
            character_keys=INITIAL_PARTY_KEYS,
            fiora_internal_level=initial_party_level,
        )
        self.inventory_system.record_equipment(self.party)
        for member in self.party:
            member.set_joining_experience_offset(self.save_data.experience)
        self.shops = load_shops(self.items)
        self.shop_system = ShopSystem(
            shops=self.shops,
            inventory=self.inventory_system,
            party=self.party,
            save_data=self.save_data,
        )
        self._force_reserve_front()
        self.character_states = {member.definition.key: member for member in self.party}
        self.party_system = PartySystem(
            character_records=self.character_records,
            items=self.items,
            skills=self.skills,
            active_party=self.party,
            character_states=self.character_states,
        )
        self.treasure_system = TreasureSystem(
            save_data=self.save_data,
            inventory=self.inventory_system,
        )
        self.character_face_positions = {
            definition.key: definition.face_position
            for definition in character_definitions
        }
        self.fairy_pc_sprite_indices = frozenset(
            definition.battle_sprite
            for definition in character_definitions
            if definition.race is Race.FAIRY
        )
        self.save_repository = (
            SaveRepository(PLAYTHROUGH_SAVE_DIRECTORY)
            if launch_mode is LaunchMode.PLAYTHROUGH else SaveRepository()
        )
        self.current_save_slot: int | None = None
        self.texts = TextCatalog.from_json(RUNTIME_TEXTS_PATH)
        self.fonts = FontResources()
        self.field_menu_guide = FieldMenuGuide(texts=self.texts, fonts=self.fonts)
        self.images = ImageResources()
        self.faces = self.images.image(FACES_IMAGE_ID)
        self.event_catalog = EventCatalog.from_json()
        self.event_messages = EventMessageCatalog.from_json()
        self.playthrough_scene: PlaythroughScene | None = None
        self.playthrough_catalog: PlaythroughCatalog | None = None
        self.playthrough_dungeons: dict[str, DebugDungeon] = {}
        if launch_mode is LaunchMode.PLAYTHROUGH:
            try:
                bgm_ids = set(list_bgm_ids())
                self.playthrough_catalog = parse_playthrough(read_playthrough_source(), bgm_ids=bgm_ids)
                self.playthrough_dungeons = {dungeon.id: dungeon for dungeon in self._load_debug_dungeons(bgm_ids)}
                validate_menu_dungeons(self.playthrough_catalog, set(self.playthrough_dungeons))
            except (OSError, ValueError) as error:
                raise GameDataError(f"通しテストの制作データを読み込めません: {error}") from error
        else:
            self.map_resources = MapResources()
            self.world_map = self.map_resources.map(WORLD_MAP_ID)
            self.current_map = self.map_resources.map(NEW_GAME_MAP_ID)
            self.world_sites = WorldSiteCatalog(self.world_map.sites)
            self.current_sites = WorldSiteCatalog(self.current_map.sites)
            self.travel_system = TravelSystem(self.world_sites, self.map_resources)
            self.field = FieldMovement(
                self.current_map,
                start=NEW_GAME_START_POSITION,
                facing=NEW_GAME_START_FACING,
                event_flags=self.save_data.event_flags,
            )
            self.field_renderer = FieldRenderer(
                self.current_map,
                screen_width=SCREEN_WIDTH,
                screen_height=SCREEN_HEIGHT,
            )
        self.field_actors: FieldActors | None = None
        self.field_prop_image = None
        self.field_actor_character_image = None
        self.field_actor_pc_character_image = None
        self.field_player_character_image = None
        self.field_treasure_image = None
        self._reset_field_actors()
        self.event_runner: EventRunner | None = None
        self.paused_town: tuple[EventRunner, Mapping[str, object] | None] | None = None
        self.event_effect = None
        self.event_message: (
            MessageOverlay | JoinPartyOverlay | JoinPartyReplacementOverlay | LeavePartyOverlay
            | LearnSkillOverlay | BlacksmithOverlay | TrialPartyOverlay | SpellLearnedPopup
            | MerchantOfferOverlay | FacilityChoiceOverlay | None
        ) = None
        self.treasure_message: MessageOverlay | None = None
        self.field_condition_message: MessageOverlay | None = None
        self.field_party_annihilated_pending = False
        self.pending_treasure_close_actor_id: str | None = None
        self.event_move_remaining = 0
        self.event_wait_remaining = 0
        self.event_screen_flash: ScreenFlash | None = None
        self.event_screen_shake: ScreenShake | None = None
        self.event_release_direction: Direction | None = None
        self.event_release_confirm = False
        self.event_resume_after_fade = False
        self.event_conversation_actor_id: str | None = None
        self.event_stationary_actor_facing_restore: (
            tuple[
                str,
                Direction,
            ]
            | None
        ) = None
        self.last_event_error: str | None = None
        self.settings_window = None
        self.auto_battle_screen: AutoBattleOverlay | None = None
        self.settings_cursor: WindowCursor | None = None
        self.confirmation_window = None
        self.confirmation_cursor: WindowCursor | None = None
        self.pending_settings_action: str | None = None
        self._returning_to_start = False
        self.fade = FadeThroughBlack()
        self.pending_screen_change: GameScreenChange | None = None
        self.auto_save_after_fade = False
        self.fade_bgm = False
        self.animate_main_windows_with_fade = False
        self.showing_field = False
        self.encounter_system = EncounterSystem()
        self.debug_encounter_state = getattr(
            self, "debug_encounter_state", DebugEncounterState(),
        )
        self.pending_debug_battle_encounter: BattleEncounter | None = None
        self.debug_dungeon_scene: DebugDungeonScene | None = None
        self.pending_debug_dungeon: DebugDungeon | None = None
        self.field_fade_active = False
        self.field_fade_pulse_frame = 0
        self.encounter_transition: EncounterTransition | None = None
        self.encounter_snapshot = None
        self.pending_battle_bgm_start_sec = 0.0
        self.battle_return_fade: FadeThroughBlack | None = None
        self.battle_return_result: BattleResult | None = None
        self.defeat_return_event_active = False
        self.defeat_return_message: MessageOverlay | None = None
        self.defeat_return_sound_waiting = False
        self.defeat_return_bgm_restart_pending = False
        self.item_screen: ItemMenuOverlay | None = None
        self.auto_recovery_screen: AutoRecoveryOverlay | None = None
        self.equipment_screen: EquipmentMenuOverlay | None = None
        self.status_screen: StatusMenuOverlay | None = None
        self.information_screen: InformationMenuOverlay | None = None
        self.hint_overlay: HintOverlay | None = None
        self._load_mission_hint_shown_this_launch = False
        self.pending_hints_after_fade: list[str] = []
        self.pending_equipment_hints: list[str] = []
        self.spell_screen: SpellMenuOverlay | None = None
        self.save_screen: SaveMenuOverlay | None = None
        self.shop_screen: ShopOverlay | None = None
        self.battle_scene: BattleScene | None = None
        self.pending_first_party_turn_hint = False
        self.pending_event_battle_encounter: BattleEncounter | None = None
        self.knockout_order: KnockoutOrderOverlay | None = None
        self.knockout_party: tuple[Member, ...] = ()
        self.knockout_enemy_keys: tuple[str, ...] = ()
        self.event_battle_id: str | None = None
        self.suspended_field_event: tuple[EventRunner, StartBattleEffect] | None = None
        self.pending_shop = None
        self.shop_return_to_debug = False
        self.debug_screen: DebugMenuOverlay | None = None
        self.selected_member_index = 0
        self.menu_member_selected = False
        self.site_name_site = None
        self.site_name_text: WindowText | None = None
        self._site_name_cache: tuple[str, Language] | None = None
        self.pending_site = None
        self.pending_target_map = None
        self.pending_target_arrival = None
        self.pending_teleport_source: str | None = None
        self.pending_playthrough_teleport_entry: PlaythroughEntry | None = None
        self.pending_loaded_state: LoadedGameState | None = None
        self.pending_loaded_map = None
        self.pending_loaded_field: FieldMovement | None = None
        self.pending_loaded_renderer: FieldRenderer | None = None
        self.pending_load_slot: int | None = None
        self._build_main_windows()
        self._refresh_site_name_label()
        self.start_screen: StartMenuOverlay | None = None
        self.control_guide: ControlGuideOverlay | None = None
        self.pending_control_guide_device: InputDevice | None = None
        self._show_title()

    def _show_title(self) -> None:
        self.control_guide = None
        self.title_scene: TitleScene | None = TitleScene(
            texts=self.texts,
            fonts=self.fonts,
            images=self.images,
            screen_width=SCREEN_WIDTH,
            screen_height=SCREEN_HEIGHT,
        )

    def _show_start_menu(self) -> None:
        self.control_guide = None
        self.start_screen = StartMenuOverlay(
            summaries=self.save_repository.summaries(),
            autosave_summary=self.save_repository.summary(AUTO_SAVE_SLOT),
            location_text_keys=self._save_location_text_keys(),
            playthrough_names=self._playthrough_save_names(),
            settings=self.settings,
            texts=self.texts,
            fonts=self.fonts,
            faces=self.faces,
            face_positions=self.character_face_positions,
            palette_shifter=self.palette_shifter,
            on_new_game=self._start_new_game,
            on_load=self._load_from_slot,
            on_delete=self._delete_save_slot,
            on_invalid_action=self.alert.start,
        )
        self.title_scene = None

    def _finish_title(self, device: InputDevice) -> None:
        if (
            self.launch_mode is LaunchMode.EXHIBITION
            or self.settings.control_guide_device != device.value
        ):
            self.pending_control_guide_device = device
            self._begin_screen_change(GameScreenChange.SHOW_CONTROL_GUIDE)
        else:
            self._continue_from_title()

    def _show_control_guide(self) -> None:
        device = self.pending_control_guide_device
        if device is None:
            raise RuntimeError("startup control guide has no input device")
        self.control_guide = ControlGuideOverlay(
            device=device,
            settings=self.settings,
            texts=self.texts,
            fonts=self.fonts,
            on_confirm=self._confirm_control_guide,
        )
        self.pending_control_guide_device = None
        self.title_scene = None

    def _confirm_control_guide(self, device: InputDevice) -> bool:
        updated_settings = self.settings.with_control_guide_device(device.value)
        try:
            self.settings_repository.save(self._settings_for_persistence(updated_settings))
        except SettingsSystemError:
            self.alert.start()
            return False
        self.settings = updated_settings
        return True

    def _continue_from_title(self) -> None:
        if self.launch_mode is LaunchMode.EXHIBITION:
            self._start_new_game()
        else:
            self._begin_screen_change(GameScreenChange.SHOW_START_MENU)

    @staticmethod
    def settings_from_environment(
        repository: SettingsRepository | None = None,
    ) -> Settings:
        """Restore reset settings first, then persisted device settings."""

        repository = SettingsRepository() if repository is None else repository
        serialized = os.environ.get(GAME_SETTINGS_ENV)
        if serialized is not None:
            try:
                data = json.loads(serialized)
                return Settings.from_dict(data)
            except (json.JSONDecodeError, TypeError, ValueError):
                os.environ.pop(GAME_SETTINGS_ENV, None)
        try:
            return repository.load()
        except SettingsSystemError:
            return Settings()

    def _settings_for_persistence(self, settings: Settings) -> Settings:
        """Keep the device language separate from the exhibition override."""

        if self.launch_mode is LaunchMode.EXHIBITION:
            return settings.with_language(self._preferred_language)
        return settings

    def _build_battle_scene(
        self, encounter: BattleEncounter, *, return_bgm_start_sec: float | None = None,
    ) -> BattleScene:
        """Create a battle from current session state without choosing when it starts."""

        memory = getattr(self, "battle_command_memory", None)
        if memory is None:
            memory = self.battle_command_memory = BattleCommandMemory()
        knockout_party = getattr(self, "knockout_party", ())
        knockout_enemy_keys = getattr(self, "knockout_enemy_keys", ())
        return BattleScene.create(
            settings=self.settings,
            palette_shifter=self.palette_shifter,
            bgm=self.bgm,
            resources=self.images,
            fonts=self.fonts,
            texts=self.texts,
            item_catalog=self.items,
            spells=self.spells,
            inventory_system=self.inventory_system,
            character_records=self.character_records,
            party=knockout_party[:1] or self.party[:BATTLE_PARTY_MEMBER_COUNT],
            result_party=self.party,
            save_data=self.save_data,
            return_bgm_id=self._exploration_bgm_id(),
            return_bgm_start_sec=(
                getattr(self, "pending_battle_bgm_start_sec", 0.0)
                if return_bgm_start_sec is None else return_bgm_start_sec
            ),
            encounter=encounter,
            command_memory=memory,
            on_invalid_action=self.alert.start,
            proficiency_level_limit=self.launch_mode.proficiency_level_limit,
            experience_limit=self.launch_mode.experience_limit,
            character_states=self.character_states,
            knockout_party=knockout_party,
            next_knockout_enemy_key=knockout_enemy_keys[0] if knockout_enemy_keys else None,
        )

    def _advance_random_encounter(self) -> bool:
        """Advance one completed dungeon step and begin battle when due."""

        current_map = getattr(self, "current_map", None)
        if getattr(current_map, "profile", None) != "dungeon":
            return False
        settings = current_map.random_encounter
        if settings is None or not settings.enabled:
            return False
        threshold = ENCOUNTER_THRESHOLD * (
            FIELD_FADE_ENCOUNTER_MULTIPLIER
            if getattr(self, "field_fade_active", False)
            else 1
        )
        advanced = self.encounter_system.advance(
            self.save_data.encounter_count,
            threshold=threshold,
            lure_count=sum(
                item.special is ItemSpecial.LURE
                for member in self.party
                for item in member.equipment.equipped_items()
            ),
            half_point=self.save_data.encounter_half_point,
        )
        self.save_data.encounter_count = advanced.count
        self.save_data.encounter_half_point = advanced.half_point
        if not advanced.triggered:
            return False
        self._begin_random_encounter()
        return True

    def _activate_field_fade(self) -> bool:
        """Double the random-encounter threshold until the current floor ends."""

        simulation = getattr(self, "debug_dungeon_scene", None)
        if simulation is not None:
            return simulation.progress.activate_fade()
        if getattr(
            getattr(self, "current_map", None), "profile", None
        ) != "dungeon" or getattr(self, "field_fade_active", False):
            return False
        self.field_fade_active = True
        self.field_fade_pulse_frame = 0
        self._sync_field_fade_palette()
        return True

    def _reset_field_fade(self) -> None:
        """End the current-floor FADE effect and restore the shared dim palette."""

        self.field_fade_active = False
        self.field_fade_pulse_frame = 0
        self._restore_dimmed_palette()

    def _restore_dimmed_palette(self) -> None:
        palette_shifter = getattr(self, "palette_shifter", None)
        if palette_shifter is None:
            return
        palette_shifter.define_mix(
            DIMMED_PALETTE,
            base_rate=FIELD_FADE_PULSE_MIN_BASE_RATE,
            target_color=FIELD_FADE_PULSE_TARGET_COLOR,
        )

    def _sync_field_fade_palette(self) -> None:
        palette_shifter = getattr(self, "palette_shifter", None)
        if palette_shifter is None:
            return
        half_cycle = FIELD_FADE_PULSE_HALF_CYCLE_FRAME_COUNT
        distance_from_peak = abs(
            half_cycle - getattr(self, "field_fade_pulse_frame", 0)
        )
        progress_to_normal = distance_from_peak / half_cycle
        base_rate = FIELD_FADE_PULSE_MIN_BASE_RATE + (
            (1.0 - FIELD_FADE_PULSE_MIN_BASE_RATE) * progress_to_normal
        )
        palette_shifter.define_mix(
            FIELD_FADE_PULSE_PALETTE,
            base_rate=base_rate,
            target_color=FIELD_FADE_PULSE_TARGET_COLOR,
        )

    def _update_field_fade_pulse(self) -> None:
        if not getattr(self, "field_fade_active", False):
            return
        self.field_fade_pulse_frame = (
            self.field_fade_pulse_frame + 1
        ) % FIELD_FADE_PULSE_CYCLE_FRAME_COUNT
        self._sync_field_fade_palette()

    def _apply_dungeon_step_health_changes(self) -> None:
        """Apply DA2's step HP change, death notice, and row correction."""

        if self.current_map.profile != "dungeon":
            return
        previous_hp = tuple(member.hp for member in self.party)
        for member in self.party:
            member.apply_heal_and_poison()

        defeated = tuple(
            member
            for member, old_hp in zip(self.party, previous_hp, strict=True)
            if old_hp > 0 and member.hp <= 0
        )
        if not defeated:
            return

        localizer = Localizer(self.settings.language)
        lines = [
            self.texts.formatted_text(
                FIELD_MEMBER_DEAD_TEXT_KEY,
                localizer,
                {"MEMBER": member.definition.localized_name(localizer)},
            )
            for member in defeated
        ]
        promoted = self._promote_first_recoverable_member()
        if promoted is not None:
            lines.append(
                self.texts.formatted_text(
                    FIELD_MEMBER_ADVANCED_TEXT_KEY,
                    localizer,
                    {"MEMBER": promoted.definition.localized_name(localizer)},
                )
            )
        annihilated = not any(
            self._member_is_field_recoverable(member) for member in self.party
        )
        if annihilated:
            lines.append(self.texts.text(FIELD_PARTY_ANNIHILATED_TEXT_KEY, localizer))
        self.field_party_annihilated_pending = annihilated
        self.field_condition_message = MessageOverlay(
            lines=tuple(lines),
            settings=self.settings,
            fonts=self.fonts,
        )

    def _finish_field_condition_message(self) -> None:
        """Close a step-health notice and begin defeat return after a wipe."""

        self.field_condition_message = None
        if not getattr(self, "field_party_annihilated_pending", False):
            return
        self.field_party_annihilated_pending = False
        self._begin_battle_return(BattleResult.DEFEAT)

    @staticmethod
    def _member_is_field_recoverable(member: Member) -> bool:
        """Match DA2's field leader/front-row eligibility."""

        return member.hp > 0 and not member.paralyzed

    def _promote_first_recoverable_member(self) -> Member | None:
        """Keep one recoverable battle participant in the permanent front row."""

        active_party = self.party[:BATTLE_PARTY_MEMBER_COUNT]
        recoverable = tuple(
            member
            for member in active_party
            if self._member_is_field_recoverable(member)
        )
        if not recoverable or any(member.is_front_row for member in recoverable):
            return None
        promoted = recoverable[0]
        promoted.formation_row = FormationRow.FRONT
        return promoted

    def _field_player_member(self) -> Member:
        """Return DA2's first recoverable member, falling back to party leader."""

        return next(
            (
                member
                for member in self.party
                if self._member_is_field_recoverable(member)
            ),
            self.party[0],
        )

    def _play_dungeon_poison_movement_sound(self) -> None:
        """Repeat DA2's poison sound while a poisoned party walks."""

        current_map = getattr(self, "current_map", None)
        if (
            getattr(current_map, "profile", None) != "dungeon"
            or not self.field.is_moving
            or not any(member.poisoned for member in self.party)
            or pyxel.play_pos(SE_CHANNEL) is not None
        ):
            return
        play_se(FIELD_POISON_SE_ID)

    def _begin_random_encounter(self) -> None:
        """Freeze the field and begin the PC-centered encounter transition."""

        if (getattr(self, "debug_dungeon_scene", None) is not None
                or self.launch_mode is LaunchMode.PLAYTHROUGH):
            pivot_x, pivot_y = SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2
        else:
            camera_x, camera_y = self.field_renderer.camera_position(self.field)
            pivot_x = self.field.world_x - camera_x + self.current_map.tile_size / 2
            pivot_y = self.field.world_y - camera_y
            self.field.stop()
        self.encounter_transition = EncounterTransition(pivot_x, pivot_y)
        self.encounter_snapshot = None
        self.pending_battle_bgm_start_sec = 0.0
        if self.bgm.current_id == self._exploration_bgm_id():
            self.pending_battle_bgm_start_sec = self.bgm.playback_position_sec or 0.0
        self.bgm.play(ENCOUNTER_JINGLE_ID, loop=False)

    def _update_encounter_transition(self) -> None:
        """White out the enlarged field, fade it, then create the battle scene."""

        transition = self.encounter_transition
        if transition is None:
            return
        transition.update()
        self.palette_shifter.set_global_mix(
            base_rate=transition.palette_base_rate,
            target_color=transition.palette_target_color,
        )
        if not transition.is_finished:
            return
        self.encounter_transition = None
        self.encounter_snapshot = None
        event_encounter = getattr(self, "pending_event_battle_encounter", None)
        self.pending_event_battle_encounter = None
        debug_encounter = getattr(self, "pending_debug_battle_encounter", None)
        self.pending_debug_battle_encounter = None
        self.battle_scene = self._build_battle_scene(
            event_encounter or debug_encounter or self._create_random_battle_encounter()
        )
        self.pending_battle_bgm_start_sec = 0.0
        battle_id = getattr(self, "event_battle_id", None)
        if (
            battle_id is not None
            and self.event_catalog.battle_start_event(battle_id) is not None
        ):
            if self.event_catalog.is_immediate_battle_start(battle_id) is True:
                self.battle_scene.defer_first_turn()
            else:
                self.battle_scene.defer_first_party_command()
        self.pending_first_party_turn_hint = True

    def _create_random_battle_encounter(
        self, settings: MapRandomEncounter | None = None,
    ) -> BattleEncounter:
        """Resolve the map level and convert its generated formation for battle."""

        if settings is None:
            settings = self.current_map.random_encounter
        if settings is None:
            raise RuntimeError("current dungeon has no random encounter settings")
        monster_level = settings.monster_level
        if monster_level == "dynamic":
            monster_level = self.encounter_system.dynamic_monster_level(self.save_data)
        party = self.party if self.debug_screen is None else self.debug_screen.party
        formation = self.encounter_system.generate_formation(
            self.monsters,
            settings,
            monster_level=monster_level,
            living_member_count=sum(
                member.is_alive for member in party[:BATTLE_PARTY_MEMBER_COUNT]
            ),
        )
        return BattleEncounter(
            formation.monster_keys,
            split_pair=formation.split_pair,
            surprise_enabled=settings.danger == "high",
            escape_command_enabled=not settings.escape_disabled,
        )

    def _begin_event_battle(self, effect: StartBattleEffect) -> None:
        """Suspend the field event while its named battle runs."""

        runner = self.event_runner
        if runner is None or getattr(self, "suspended_field_event", None) is not None:
            raise RuntimeError("an event battle is already active")
        if self.event_catalog.is_knockout_battle(effect.battle_id) is True:
            self._open_knockout_order(effect.battle_id)
            return
        encounter = BattleEncounter(self.event_catalog.battle_monster_keys(effect.battle_id), escape_command_enabled=False)
        self._launch_event_battle(effect, encounter)

    def _launch_event_battle(self, effect: StartBattleEffect, encounter: BattleEncounter) -> None:
        runner = self.event_runner
        if runner is None:
            raise RuntimeError("an event battle requires a waiting field event")
        self.pending_event_battle_encounter = encounter
        self.event_battle_id = effect.battle_id
        self.suspended_field_event = (runner, effect)
        self.event_runner = None
        self.event_effect = None
        self._begin_random_encounter()

    def _open_knockout_order(self, battle_id: str) -> None:
        self.knockout_order = KnockoutOrderOverlay(
            candidates=tuple(
                member for member in self.party[:BATTLE_PARTY_MEMBER_COUNT]
                if member.is_alive and not member.paralyzed
            ),
            settings=self.settings, fonts=self.fonts, texts=self.texts,
        )
        self.event_battle_id = battle_id

    def _update_knockout_order(self, input_state: InputState) -> None:
        selection = self.knockout_order.update(input_state)
        if selection is None:
            return
        self.knockout_order = None
        effect = getattr(self, "event_effect", None)
        simulation = getattr(self, "debug_dungeon_scene", None)
        if not selection:
            self.event_battle_id = None
            self.event_release_confirm = input_state.confirm.held
            self.event_release_direction = input_state.held_direction
            if isinstance(effect, StartBattleEffect):
                self.event_runner = None
                self.event_effect = None
                self._finish_field_conversation()
                if simulation is not None and simulation.waiting_for_event:
                    simulation.complete_event(succeeded=False)
            elif simulation is not None:
                simulation.cancel_battle()
            return

        keys = self.event_catalog.battle_monster_keys(self.event_battle_id)
        self.knockout_party = selection
        self.knockout_enemy_keys = keys[1:]
        encounter = BattleEncounter(keys[:1], escape_command_enabled=False)
        if isinstance(effect, StartBattleEffect):
            self._launch_event_battle(effect, encounter)
        else:
            self.pending_debug_battle_encounter = encounter
            self._begin_random_encounter()

    def _start_battle_event(self, event_id: str) -> None:
        """Run the opening event while the battle scene is paused."""

        try:
            self.party_system.replace(
                self.party, character_states=self.character_states
            )
            self.event_runner = EventRunner.from_catalog(
                self.event_catalog,
                event_id,
                context=EventContext.BATTLE,
                save_data=self.save_data,
                party=self.party_system,
                inventory=self.inventory_system,
                launch_mode=self.launch_mode,
            )
            self.last_event_error = None
            self._continue_event()
        except (
            KeyError, EventRuntimeError, EventMessageDataError,
            AudioResourceError, ValueError,
        ) as error:
            self._abort_event(error)

    def _resume_event_after_battle(self, result: BattleResult | None) -> None:
        """Clear the battle ID and resolve the suspended field event."""

        self.event_battle_id = None
        self.knockout_party = ()
        self.knockout_enemy_keys = ()
        suspended = getattr(self, "suspended_field_event", None)
        self.suspended_field_event = None
        if suspended is None:
            return
        if result is BattleResult.DEFEAT:
            self._finish_field_conversation()
            return
        runner, effect = suspended
        try:
            if isinstance(runner, EventRunner) and runner.definition.simple:
                self.last_event_error = None
            runner.complete_effect(effect)
            self.event_runner = runner
            self.event_effect = None
            self._continue_event()
        except (
            KeyError, EventRuntimeError, EventMessageDataError,
            AudioResourceError, ValueError,
        ) as error:
            self._abort_event(error)
        self._complete_dungeon_event_if_finished()

    def _show_hint_once(self, hint_id: str) -> bool:
        """Open one progression hint once per save after its trigger occurs."""

        if not isinstance(hint_id, str) or not hint_id:
            raise ValueError("hint ID must be a non-empty string")
        shown_flag = f"{HINT_SHOWN_FLAG_PREFIX}{hint_id}"
        if (
            not self.settings.in_game_hints_enabled
            or shown_flag in self.save_data.event_flags
            or getattr(self, "hint_overlay", None) is not None
        ):
            return False
        hint_overlay = HintOverlay(
            text_key=f"hint.{hint_id}",
            settings=self.settings,
            texts=self.texts,
            fonts=self.fonts,
        )
        self.hint_overlay = hint_overlay
        self.save_data.event_flags.add(shown_flag)
        return True

    def _queue_hint_after_fade(self, hint_id: str) -> None:
        """Reserve a field hint until the active fade-in has completed."""

        if not hasattr(self, "pending_hints_after_fade"):
            self.pending_hints_after_fade = []
        self.pending_hints_after_fade.append(hint_id)

    def _show_pending_hint_after_fade(self) -> bool:
        """Open the next eligible field hint, preserving the remaining order."""

        return self._show_next_hint(getattr(self, "pending_hints_after_fade", []))

    def _show_next_hint(self, pending: list[str]) -> bool:
        if getattr(self, "hint_overlay", None) is not None:
            return False
        while pending:
            if self._show_hint_once(pending.pop(0)):
                return True
        return False

    def _begin_battle_return(
        self,
        result: BattleResult,
        *,
        screen_already_covered: bool = False,
    ) -> None:
        """Begin the fade from a completed battle screen back to the field."""

        if not isinstance(result, BattleResult):
            raise TypeError("battle return result must be a BattleResult")
        if not isinstance(screen_already_covered, bool):
            raise TypeError("screen_already_covered must be a bool")
        self.battle_return_result = result
        self.defeat_return_event_active = False
        self.defeat_return_message = None
        self.defeat_return_sound_waiting = False
        self.defeat_return_bgm_restart_pending = False
        self.battle_return_fade = FadeThroughBlack(DEFAULT_FADE_FRAME_COUNT)
        if screen_already_covered:
            self._apply_battle_return()
            self.battle_return_fade.start_fade_in()
            self.palette_shifter.set_global_mix(
                base_rate=0.0,
                target_color=self.palette_shifter.base_colors[0],
            )
            return
        self.battle_return_fade.start()

    def _update_battle_return(self, input_state: InputState) -> None:
        """Pause at black for the defeat presentation, then return to the field."""

        fade = self.battle_return_fade
        if fade is None:
            return
        message = getattr(self, "defeat_return_message", None)
        if message is not None:
            if message.update(input_state):
                self.defeat_return_message = None
                self._finish_defeat_presentation()
            return
        if getattr(self, "defeat_return_event_active", False):
            self._update_event(input_state)
            if self.event_runner is None:
                self._finish_defeat_presentation()
            return
        if getattr(self, "defeat_return_sound_waiting", False):
            if pyxel.play_pos(SE_CHANNEL) is not None:
                return
            self.defeat_return_sound_waiting = False
            if getattr(self, "defeat_return_bgm_restart_pending", False):
                self.bgm.play(self.current_map.bgm_id)
                self.defeat_return_bgm_restart_pending = False
        event = fade.update()
        self.palette_shifter.set_global_mix(
            base_rate=fade.visible_rate,
            target_color=self.palette_shifter.base_colors[0],
        )
        if self.battle_return_result is BattleResult.DEFEAT:
            self.bgm.set_fade_rate(fade.visible_rate)
        if event is FadeEvent.COVERED:
            if self.battle_return_result is BattleResult.DEFEAT:
                self._begin_defeat_presentation(input_state)
            elif self.battle_return_result is BattleResult.VICTORY and getattr(
                self, "knockout_enemy_keys", ()
            ):
                self._advance_knockout_battle()
            else:
                self._apply_battle_return()
        if event is FadeEvent.FINISHED:
            finished_result = self.battle_return_result
            if finished_result is BattleResult.DEFEAT:
                self.bgm.set_fade_rate(1.0)
            self.battle_return_fade = None
            self.battle_return_result = None
            self.defeat_return_sound_waiting = False
            self.defeat_return_bgm_restart_pending = False
            if finished_result is BattleResult.DEFEAT:
                self._show_hint_once(FIRST_DEFEAT_RESTART_HINT_ID)
            else:
                self._resume_event_after_battle(finished_result)

    def _advance_knockout_battle(self) -> None:
        """Count this victory and replace the opponent while the screen is black."""

        previous = self.battle_scene
        previous.clear_temporary_member_conditions()
        previous.release_palette_variants()
        self.save_data.battle_count += 1
        self.knockout_party = previous.knockout_survivors
        next_key, *remaining = self.knockout_enemy_keys
        self.knockout_enemy_keys = tuple(remaining)
        self.battle_scene = self._build_battle_scene(
            BattleEncounter((next_key,), escape_command_enabled=False),
            return_bgm_start_sec=previous.return_bgm_start_sec,
        )
        if (
            self.pending_first_party_turn_hint
            and self.event_catalog.battle_start_event(self.event_battle_id) is not None
            and self.event_catalog.is_immediate_battle_start(self.event_battle_id) is not True
        ):
            self.battle_scene.defer_first_party_command()
        self.battle_return_fade = None
        self.battle_return_result = None

    def _begin_defeat_presentation(self, input_state: InputState) -> None:
        """Select the defeat event or rescue message once fully covered."""

        battle_id = getattr(self, "event_battle_id", None)
        event_id = (
            self.event_catalog.battle_defeat_event(battle_id)
            if battle_id is not None else None
        )
        self._resume_event_after_battle(BattleResult.DEFEAT)
        self.palette_shifter.set_global_mix(
            base_rate=1.0, target_color=self.palette_shifter.base_colors[0],
        )
        if event_id is None:
            self._begin_defeat_return_message()
            return
        self.defeat_return_event_active = True
        self._start_field_event(
            event_id,
            release_direction=input_state.held_direction,
            release_confirm=input_state.confirm.held,
        )
        if self.event_runner is None:
            self._finish_defeat_presentation()

    def _finish_defeat_presentation(self) -> None:
        """Apply the shared defeat return and wait at black for its sound."""

        self.defeat_return_event_active = False
        self.palette_shifter.set_global_mix(
            base_rate=0.0, target_color=self.palette_shifter.base_colors[0],
        )
        self._apply_battle_return()
        play_se(TELEPORT_SE_ID)
        self.defeat_return_sound_waiting = True

    def _begin_defeat_return_message(self) -> None:
        """Show the fixed rescue message over the fully black screen."""

        localizer = Localizer(self.settings.language)
        self.defeat_return_message = MessageOverlay(
            lines=self.texts.lines(DEFEAT_RETURN_MESSAGE_TEXT_KEY, localizer),
            settings=self.settings,
            fonts=self.fonts,
            faces=self.faces,
            face_position=DEFEAT_RETURN_FACE_POSITION,
        )

    def _update_battle_scene(self, input_state: InputState) -> bool:
        """Update the active battle and detect Game-owned hint timings."""

        battle_scene = getattr(self, "battle_scene", None)
        if battle_scene is None:
            return False
        if (
            getattr(battle_scene, "is_party_command_pending", False) is True
            and not getattr(self, "pending_first_party_turn_hint", False)
            and getattr(self, "hint_overlay", None) is None
        ):
            battle_scene.open_pending_party_command()
        battle_scene.update(input_state)
        if getattr(self, "pending_first_party_turn_hint", False):
            battle_id = getattr(self, "event_battle_id", None)
            event_id = (
                self.event_catalog.battle_start_event(battle_id)
                if battle_id is not None else None
            )
            if event_id is not None and battle_scene.phase is BattlePhase.FIRST_TURN_PENDING:
                self._start_battle_event(event_id)
            elif event_id is not None and battle_scene.is_party_command_pending is True:
                self.pending_first_party_turn_hint = False
                self._start_battle_event(event_id)
            elif battle_scene.is_party_command_ready is True:
                self.pending_first_party_turn_hint = False
                self._show_hint_once(FIRST_BATTLE_HINT_ID)
        if battle_scene.phase is BattlePhase.RESULT:
            self._show_hint_once(FIRST_RESULT_HINT_ID)
        result = getattr(battle_scene, "result", None)
        if isinstance(result, BattleResult):
            if (
                result is BattleResult.ESCAPED
                and getattr(battle_scene, "result_overlay", None) is None
            ):
                self._begin_battle_return(
                    result,
                    screen_already_covered=True,
                )
            else:
                self._begin_battle_return(result)
        return True

    def _apply_battle_return(self) -> None:
        """Commit battle result changes while the screen is fully black."""

        result = self.battle_return_result
        if result is None:
            raise RuntimeError("battle return has no result")
        battle_scene = getattr(self, "battle_scene", None)
        field_defeat = result is BattleResult.DEFEAT and battle_scene is None
        if battle_scene is not None:
            battle_scene.clear_temporary_member_conditions()
            battle_scene.release_palette_variants()
        if result is BattleResult.VICTORY:
            self.save_data.battle_count += 1
        if result is not BattleResult.DEFEAT and getattr(self, "party", ()):
            self._promote_first_recoverable_member()
        simulation = getattr(self, "debug_dungeon_scene", None)
        if simulation is not None:
            simulation.party = self.party
            if simulation.waiting_for_battle:
                simulation.complete_battle(victory=result is BattleResult.VICTORY)
            elif result is not BattleResult.DEFEAT:
                simulation.refresh()
            if result is BattleResult.DEFEAT:
                self.party_system.recover_all(revive=True)
                self._finish_debug_dungeon()
                self.bgm.set_fade_rate(0.0)
            elif battle_scene is not None:
                self.bgm.transition_to(simulation.dungeon.bgm_id, start_sec=battle_scene.return_bgm_start_sec)
            self.battle_scene = None
            self._restore_dimmed_palette()
            return
        if self.launch_mode is LaunchMode.PLAYTHROUGH:
            self.battle_scene = None
            if result is BattleResult.DEFEAT:
                self.paused_town = None
                if self.playthrough_scene is not None:
                    self.playthrough_scene.town_entry = None
                self.party_system.recover_all(revive=True)
                self._finish_debug_dungeon()
                self.bgm.set_fade_rate(0.0)
            elif battle_scene is not None:
                self.bgm.transition_to(self._exploration_bgm_id(), start_sec=battle_scene.return_bgm_start_sec)
                self._resume_town_menu()
            return
        if result is BattleResult.DEFEAT:
            for member in self.party:
                member.fully_recover()
            self._promote_first_recoverable_member()
            destination = self.encounter_system.defeat_return(
                self.current_map,
                self.field.position,
                map_resources=self.map_resources,
                event_flags=self.save_data.event_flags,
            )
            if destination is not None:
                if destination.map_id != self.current_map.map_id:
                    self.current_map = self.map_resources.map(destination.map_id)
                    self.current_sites = WorldSiteCatalog(self.current_map.sites)
                    self.field_renderer = FieldRenderer(
                        self.current_map,
                        screen_width=SCREEN_WIDTH,
                        screen_height=SCREEN_HEIGHT,
                    )
                    self._reset_field_fade()
                self.field = FieldMovement(
                    self.current_map,
                    start=destination.position,
                    facing=destination.facing,
                    event_flags=self.save_data.event_flags,
                )
                self._reset_field_actors()
                self._refresh_site_name_label(force=True)
        self.battle_scene = None
        if getattr(self, "field_fade_active", False):
            self._sync_field_fade_palette()
        else:
            self._restore_dimmed_palette()
        if result is BattleResult.DEFEAT:
            self.bgm.set_fade_rate(0.0)
        if field_defeat:
            self.bgm.stop()
            self.defeat_return_bgm_restart_pending = True
        elif (
            result in (BattleResult.VICTORY, BattleResult.ESCAPED)
            and battle_scene is not None
            and battle_scene.return_bgm_id == self.current_map.bgm_id
        ):
            self.bgm.transition_to(
                self.current_map.bgm_id,
                start_sec=battle_scene.return_bgm_start_sec,
            )
        else:
            self.bgm.transition_to(self.current_map.bgm_id)

    @staticmethod
    def _select_cursor_key(cursor: WindowCursor, key: object) -> None:
        """Move a newly built vertical cursor to one existing key."""

        if cursor.selected_key == key:
            return
        for _target in cursor.targets:
            cursor.move_down()
            if cursor.selected_key == key:
                return
        raise ValueError(f"cursor key is not registered: {key!r}")

    def _manual_save_enabled(self) -> bool:
        return self.launch_mode is not LaunchMode.EXHIBITION

    def _build_main_windows(
        self,
        selected_command: str = "heal",
        *,
        animate: bool = True,
    ) -> None:
        localized = localized_menu_texts(
            self.texts,
            self.settings.language,
        )
        localized_texts = LocalizedWindowTextFactory.from_language(
            self.fonts,
            self.settings.language,
        )
        self.localized = localized
        self.localized_texts = localized_texts
        self.debug_texts = LocalizedWindowTextFactory.from_language(
            self.fonts,
            Language.JAPANESE,
        )
        windows = WindowFactory(self.fonts.font_for(Language.JAPANESE))
        self.party_window = windows.create(
            *PARTY_WINDOW_GRID,
            self._party_window_texts(
                self._main_menu_members(),
                localized,
                localized_texts,
            ),
            opened=not animate,
        )
        command_texts = tuple(
            localized_texts.create(
                localized[text_key],
                4,
                2 + index * 3,
                color=(
                    DISABLED_COLOR
                    if command_key == "save" and not self._manual_save_enabled()
                    else DEFAULT_TEXT_COLOR
                ),
            )
            for index, (command_key, text_key) in enumerate(MENU_COMMANDS)
        )
        self.command_window = windows.create(
            48,
            0,
            16,
            31,
            command_texts,
            opened=not animate,
        )
        self.command_cursor = self.command_window.set_cursor(
            tuple(
                CursorTarget(2, 2 + index * 3, key=key)
                for index, (key, _) in enumerate(MENU_COMMANDS)
            )
        )
        if selected_command != MENU_COMMANDS[0][0]:
            self._select_cursor_key(self.command_cursor, selected_command)
        self.party_cursor: WindowCursor | None = None
        self.sort_source_index: int | None = None
        self.sort_source_cursor: WindowCursor | None = None
        self.info_window = windows.create(
            48,
            31,
            16,
            26,
            self._main_info_window_texts(),
            opened=not animate,
        )
        self.close_guide_window = windows.create(
            48,
            57,
            16,
            4,
            (
                localized_texts.create(
                    localized[MENU_CLOSE_GUIDE_TEXT_KEY].replace(
                        "%CANCEL%",
                        input_icon_tag(
                            InputAction.CANCEL,
                            MOCK_INPUT_DEVICE,
                        ),
                    ),
                    2,
                    0,
                ),
            ),
            transparent=True,
            opened=not animate,
        )
        self.windows = [
            self.party_window,
            self.command_window,
            self.info_window,
            self.close_guide_window,
        ]
        if animate:
            for window in self.windows:
                window.open()
        self._refresh_site_name_label(force=True)

    def _refresh_site_name_label(self, *, force: bool = False) -> None:
        """Rebuild the map-anchored nearby-site label when its contents change."""

        catalog = getattr(self, "world_sites", None)
        field = getattr(self, "field", None)
        if not isinstance(catalog, WorldSiteCatalog) or getattr(
            self, "current_map", None
        ) is not getattr(
            self,
            "world_map",
            None,
        ):
            self.site_name_site = None
            self.site_name_text = None
            self._site_name_cache = None
            return
        position = getattr(field, "position", None)
        if not isinstance(position, FieldPosition):
            self.site_name_site = None
            self.site_name_text = None
            self._site_name_cache = None
            return
        site = catalog.nearby_site(position.x, position.y)
        if (
            site is not None
            and site.object_id is not None
            and not self.current_map.is_object_visible(site.object_id, self.save_data.event_flags)
        ):
            site = None
        cache = None if site is None else (site.id, self.settings.language)
        if not force and cache == getattr(self, "_site_name_cache", None):
            return
        self._site_name_cache = cache
        if site is None:
            self.site_name_site = None
            self.site_name_text = None
            return
        name = self.texts.text(
            site.name_text_key,
            Localizer(self.settings.language),
            default=site.id,
        )
        text_factory = LocalizedWindowTextFactory.from_language(
            self.fonts,
            self.settings.language,
            role=SITE_NAME_FONT_ROLE,
        )
        self.site_name_site = site
        self.site_name_text = text_factory.create(
            name,
            0,
            0,
        )

    def _reset_field_actors(self) -> None:
        """Recreate transient actors and ambient birds when the active map changes."""

        guide = getattr(self, "field_menu_guide", None)
        if guide is not None:
            guide.reset()
        self.field_birds = (
            WorldMapBirds(SCREEN_WIDTH, SCREEN_HEIGHT)
            if isinstance(getattr(self, "current_map", None), CompiledMap)
            and self.current_map.map_id == WORLD_MAP_ID
            and self.current_map.profile == "world"
            else None
        )
        if not isinstance(getattr(self, "current_map", None), CompiledMap):
            self.field_actors = None
            self.field_prop_image = None
            self.field_actor_character_image = None
            self.field_actor_pc_character_image = None
            self.field_player_character_image = None
            self.field_treasure_image = None
            return
        self.field_actors = FieldActors(
            self.current_map,
            event_flags=self.save_data.event_flags,
            opened_treasure_ids=(
                treasure_id
                for map_id, treasure_id in self.save_data.opened_treasures
                if map_id == self.current_map.map_id
            ),
        )
        actors = self.field_actors.actors
        prop_actors = tuple(actor for actor in actors if actor.kind == "prop")
        npc_character_actors = tuple(
            actor
            for actor in actors
            if actor.kind in ("stationary", "roaming") and actor.sprite_source == "npc"
        )
        pc_character_actors = tuple(
            actor
            for actor in actors
            if actor.kind in ("stationary", "roaming") and actor.sprite_source == "pc"
        )
        treasure_actors = tuple(actor for actor in actors if actor.kind == "treasure")
        self.field_prop_image = None
        if prop_actors:
            entry = self.images.entry(FIELD_PROP_ASSET_ID)
            if entry.width % 16 or entry.height % 16:
                raise ImageResourceError(
                    f"{FIELD_PROP_ASSET_ID}の寸法は16pxの倍数である必要があります。"
                )
            prop_capacity = (entry.width // 16) * (entry.height // 16)
            if max(actor.sprite_index for actor in prop_actors) >= prop_capacity:
                raise ImageResourceError(
                    f"{FIELD_PROP_ASSET_ID}にactorのsprite_indexが参照するチップがありません。"
                )
            self.field_prop_image = self.images.image(FIELD_PROP_ASSET_ID)
        self.field_actor_character_image = None
        if npc_character_actors:
            entry = self.images.entry(FIELD_CHARACTER_ASSET_ID)
            if (
                entry.width % FIELD_ACTOR_CHARACTER_SET_WIDTH
                or entry.height % FIELD_ACTOR_CHARACTER_SET_HEIGHT
            ):
                raise ImageResourceError(
                    f"{FIELD_CHARACTER_ASSET_ID}の寸法は幅"
                    f"{FIELD_ACTOR_CHARACTER_SET_WIDTH}px、高さ"
                    f"{FIELD_ACTOR_CHARACTER_SET_HEIGHT}pxの倍数である必要があります。"
                )
            character_capacity = (entry.width // FIELD_ACTOR_CHARACTER_SET_WIDTH) * (
                entry.height // FIELD_ACTOR_CHARACTER_SET_HEIGHT
            )
            if (
                max(actor.sprite_index for actor in npc_character_actors)
                >= character_capacity
            ):
                raise ImageResourceError(
                    f"{FIELD_CHARACTER_ASSET_ID}にactorのsprite_indexが参照するキャラクターがありません。"
                )
            self.field_actor_character_image = self.images.image(
                FIELD_CHARACTER_ASSET_ID
            )
        self.field_actor_pc_character_image = None
        self.field_player_character_image = None
        uses_player_character_image = self.current_map.profile in (
            "town",
            "dungeon",
        )
        if uses_player_character_image or pc_character_actors:
            entry = self.images.entry(FIELD_PLAYER_CHARACTER_ASSET_ID)
            minimum_width = (
                FIELD_PLAYER_CHARACTER_SET_WIDTH * FIELD_PLAYER_CHARACTER_SETS_PER_ROW
            )
            if (
                entry.width < minimum_width
                or entry.width % FIELD_PLAYER_CHARACTER_SET_WIDTH
                or entry.height % FIELD_PLAYER_CHARACTER_SET_HEIGHT
            ):
                raise ImageResourceError(
                    f"{FIELD_PLAYER_CHARACTER_ASSET_ID}の寸法は幅{minimum_width}px以上の"
                    f"{FIELD_PLAYER_CHARACTER_SET_WIDTH}px単位、高さ"
                    f"{FIELD_PLAYER_CHARACTER_SET_HEIGHT}px単位である必要があります。"
                )
            required_sprite_indices = [
                actor.sprite_index for actor in pc_character_actors
            ]
            if uses_player_character_image:
                required_sprite_indices.append(self.party[0].definition.battle_sprite)
            for sprite_index in required_sprite_indices:
                source_x = (
                    sprite_index % FIELD_PLAYER_CHARACTER_SETS_PER_ROW
                ) * FIELD_PLAYER_CHARACTER_SET_WIDTH
                source_y = (
                    sprite_index // FIELD_PLAYER_CHARACTER_SETS_PER_ROW
                ) * FIELD_PLAYER_CHARACTER_SET_HEIGHT
                if (
                    source_x + FIELD_PLAYER_CHARACTER_SET_WIDTH > entry.width
                    or source_y + FIELD_PLAYER_CHARACTER_SET_HEIGHT > entry.height
                ):
                    raise ImageResourceError(
                        f"{FIELD_PLAYER_CHARACTER_ASSET_ID}にsprite_index "
                        f"{sprite_index}が参照する画像セットがありません。"
                    )
            character_image = self.images.image(FIELD_PLAYER_CHARACTER_ASSET_ID)
            if pc_character_actors:
                self.field_actor_pc_character_image = character_image
            if uses_player_character_image:
                self.field_player_character_image = character_image
        self.field_treasure_image = None
        if treasure_actors:
            entry = self.images.entry(FIELD_TREASURE_ASSET_ID)
            if entry.width != 48 or entry.height != 16:
                raise ImageResourceError(
                    f"{FIELD_TREASURE_ASSET_ID}の寸法は48x16pxである必要があります。"
                )
            self.field_treasure_image = self.images.image(FIELD_TREASURE_ASSET_ID)

    def _draw_site_name(self) -> None:
        """Draw the nearby-site name at a position fixed to the world map."""

        site = getattr(self, "site_name_site", None)
        text = getattr(self, "site_name_text", None)
        if site is None or not isinstance(text, WindowText):
            return
        camera_x, camera_y = self.field_renderer.camera_position(self.field)
        tile_size = self.current_map.tile_size
        min_x = min(cell.x for cell in site.entrance_cells)
        max_x = max(cell.x for cell in site.entrance_cells)
        min_y = min(cell.y for cell in site.entrance_cells)
        max_y = max(cell.y for cell in site.entrance_cells)
        left = min_x * tile_size
        right = (max_x + 1) * tile_size
        text_width = tagged_text_width(
            text.text, text.font, font_spans=text.font_spans,
        )
        x = (left + right - text_width) // 2 - camera_x
        line_height = self.fonts.line_height_for(
            self.settings.language,
            role=SITE_NAME_FONT_ROLE,
        )
        if self.field.position.y < min_y:
            y = (max_y + 1) * tile_size - camera_y + SITE_NAME_LABEL_GAP
        else:
            y = min_y * tile_size - camera_y - line_height - SITE_NAME_LABEL_GAP
        draw_tagged_text(
            x,
            y,
            text.text,
            text.color,
            text.font,
            shadow_color=text.shadow_color,
            text_y_offset=text.baseline_offset,
            font_spans=text.font_spans,
        )

    def _handle_arrived_site(self) -> None:
        """Enter a site only after movement completes on an entrance cell."""

        if getattr(self, "event_runner", None) is not None:
            return
        arrived = getattr(self.field, "arrived_position", None)
        if not isinstance(arrived, FieldPosition):
            return
        site = self.current_sites.entrance_at(arrived.x, arrived.y)
        if site is None:
            return
        if site.object_id is not None and not self.current_map.is_object_visible(
            site.object_id, self.save_data.event_flags
        ):
            return
        if not self._stage_map_destination(site.destination):
            return
        self.pending_site = site
        self._begin_screen_change(GameScreenChange.CHANGE_MAP)

    def _stage_map_destination(
        self, destination: MapDestination, *, check_collision: bool = False,
    ) -> bool:
        """Resolve a map destination before starting a screen transition."""

        if not isinstance(destination, MapDestination):
            raise TypeError("map destination must be a MapDestination")
        try:
            target_map = self.map_resources.map(destination.map_id)
        except MapResourceError:
            return False
        try:
            arrival = target_map.arrival_point(destination.arrival_id)
        except KeyError:
            return False
        if check_collision and target_map.is_blocked(
            arrival.position.x, arrival.position.y, event_flags=self.save_data.event_flags,
        ):
            return False
        self.pending_target_map = target_map
        self.pending_target_arrival = arrival
        return True

    def _apply_world_map_recovery(self) -> None:
        for member in self.party:
            member.recover_world_map_entry_ailments()

    def _apply_pending_map_destination(self) -> None:
        """Replace the field using the destination resolved before fading."""

        target_map = self.pending_target_map
        arrival = self.pending_target_arrival
        if target_map is None or arrival is None:
            raise RuntimeError("map change has incomplete destination data")
        previous_map = getattr(self, "current_map", None)
        previous_map_id = getattr(previous_map, "map_id", None)
        entering_world_map = (
            getattr(target_map, "profile", None) == "world"
            and getattr(previous_map, "profile", None) in ("town", "dungeon")
        )
        if target_map is getattr(self, "world_map", None):
            self._apply_world_map_recovery()
        self.current_map = target_map
        self.current_sites = WorldSiteCatalog(target_map.sites)
        self.field = FieldMovement(
            target_map,
            start=FieldPosition(arrival.position.x, arrival.position.y),
            facing=SITE_FACING_DIRECTIONS[arrival.facing],
            event_flags=self.save_data.event_flags,
        )
        self.field_renderer = FieldRenderer(
            target_map,
            screen_width=SCREEN_WIDTH,
            screen_height=SCREEN_HEIGHT,
        )
        self._reset_field_actors()
        if target_map.map_id != previous_map_id:
            self._reset_field_fade()
        if self.bgm.current_id != target_map.bgm_id:
            self.bgm.play(target_map.bgm_id)
        self.pending_target_map = None
        self.pending_target_arrival = None
        self._refresh_site_name_label(force=True)
        if entering_world_map:
            self._queue_hint_after_fade(FIRST_WORLD_MAP_HINT_ID)

    def _apply_pending_site_change(self) -> None:
        site = self.pending_site
        if site is None:
            raise RuntimeError("site map change has no entered site")
        leaving_dungeon = (
            getattr(self.current_map, "profile", None) == "dungeon"
            and self.pending_target_map is self.world_map
        )
        if self.current_map is self.world_map:
            self.travel_system.enter_site(self.save_data, site)
        self._apply_pending_map_destination()
        self.pending_site = None
        if leaving_dungeon:
            self._queue_hint_after_fade(FIRST_DUNGEON_EXIT_HINT_ID)

    def _party_window_texts(
        self,
        party: tuple[Member, ...],
        localized: dict[str, str],
        text_factory: LocalizedWindowTextFactory,
    ) -> tuple[WindowText, ...]:
        """Build up to six compact name/HP/MP rows for the main window."""

        localizer = Localizer(self.settings.language)
        texts: list[WindowText] = []
        row_height = self._member_row_height_grid(len(party))
        for index, member in enumerate(party):
            is_reserve = (
                len(party) > BATTLE_PARTY_MEMBER_COUNT and index == len(party) - 1
            )
            row_y = (
                2
                + index * row_height
                + (RESERVE_MEMBER_Y_OFFSET_GRID if is_reserve else 0)
            )
            base_color = RESERVE_MEMBER_TEXT_COLOR if is_reserve else DEFAULT_TEXT_COLOR
            name = member.definition.localized_name(localizer)
            if is_reserve:
                name += localized["term.formation.reserve"]
            texts.extend(
                (
                    text_factory.create(
                        name,
                        PARTY_NAME_TEXT_X,
                        row_y,
                        color=base_color,
                    ),
                    text_factory.create(
                        self._point_text(
                            localized["menu.member.hp"],
                            member.hp,
                            member.max_hp,
                        ),
                        PARTY_POINT_TEXT_X,
                        row_y + 3,
                        color=base_color,
                    ),
                    text_factory.create(
                        self._point_text(
                            localized["menu.member.mp"],
                            member.mp,
                            member.max_mp,
                        ),
                        PARTY_POINT_TEXT_X,
                        row_y + 6,
                        color=(DISABLED_COLOR if member.max_mp == 0 else base_color),
                    ),
                )
            )
            condition = member.status(
                localizer,
                self.texts,
            )
            if condition:
                texts.append(
                    text_factory.create(
                        condition,
                        PARTY_STATUS_TEXT_X,
                        row_y,
                        color=NEGATIVE_COLOR,
                    )
                )
                continue
            amount = member.heal_and_poison_amount
            if amount:
                sign = "＋" if amount > 0 else "－"
                texts.append(
                    text_factory.create(
                        f"（{sign}{format_number(abs(amount))}）",
                        PARTY_RECOVERY_TEXT_X,
                        row_y + 3,
                        color=(POSITIVE_COLOR if amount > 0 else NEGATIVE_COLOR),
                    )
                )
        return tuple(texts)

    def _main_menu_members(self) -> tuple[Member, ...]:
        """Return all members, with the final member acting as reserve."""

        return self.party

    def _is_reserve_index(self, index: int) -> bool:
        return (
            len(self.party) > BATTLE_PARTY_MEMBER_COUNT and index == len(self.party) - 1
        )

    def _member_y_offset_grid(self, index: int) -> int:
        return RESERVE_MEMBER_Y_OFFSET_GRID if self._is_reserve_index(index) else 0

    @staticmethod
    def _member_row_height_grid(member_count: int) -> int:
        return (
            PARTY_MEMBER_ROW_HEIGHT
            if member_count > BATTLE_PARTY_MEMBER_COUNT
            else PARTY_MEMBER_ROW_HEIGHT_WITHOUT_RESERVE
        )

    def _force_reserve_front(self) -> None:
        """Keep the reserve ready to enter an all-back active party safely."""

        if len(self.party) > BATTLE_PARTY_MEMBER_COUNT:
            self.party[-1].formation_row = FormationRow.FRONT

    @staticmethod
    def _point_text(label: str, current: int, maximum: int) -> str:
        return f"{label}　{pad(current, 3)}／{pad(maximum, 3)}"

    def _sort_cursor_targets(self) -> tuple[CursorTarget, ...]:
        row_height = self._member_row_height_grid(len(self.party))
        return tuple(
            CursorTarget(
                PARTY_CURSOR_X,
                PARTY_CURSOR_Y + index * row_height + self._member_y_offset_grid(index),
                key=index,
            )
            for index in range(len(self.party))
        )

    def _sort_source_target(self, index: int) -> CursorTarget:
        target = self._sort_cursor_targets()[index]
        return CursorTarget(
            target.x + SORT_SOURCE_CURSOR_X_OFFSET,
            target.y,
            key=target.key,
        )

    def _start_sort(self) -> None:
        self.command_cursor.active = False
        self.party_cursor = self.party_window.set_cursor(self._sort_cursor_targets())
        selected_member_index = getattr(self, "selected_member_index", 0)
        if selected_member_index != 0:
            self._select_cursor_key(self.party_cursor, selected_member_index)

    def _finish_sort(self) -> None:
        self._clear_sort_source()
        self.party_window.clear_cursor()
        self.party_cursor = None
        self.command_cursor.active = True

    def _clear_sort_source(self) -> None:
        self.sort_source_index = None
        self.sort_source_cursor = None

    def _can_change_formation(self, member: Member) -> bool:
        if self._is_reserve_index(len(self.party) - 1) and self.party[-1] is member:
            return not member.is_front_row
        if not member.is_front_row:
            return True
        return any(
            party_member is not member
            and party_member.is_front_row
            and self._member_is_field_recoverable(party_member)
            for party_member in self.party[:BATTLE_PARTY_MEMBER_COUNT]
        )

    def _party_has_recoverable_front(self, party: tuple[Member, ...]) -> bool:
        return any(
            member.is_front_row and self._member_is_field_recoverable(member)
            for member in party[:BATTLE_PARTY_MEMBER_COUNT]
        )

    def _confirm_sort_member(self) -> None:
        if self.party_cursor is None:
            return
        target_index = self.party_cursor.selected_key
        if not isinstance(target_index, int) or not 0 <= target_index < len(self.party):
            return

        if self.sort_source_index is None:
            self.sort_source_index = target_index
            self.sort_source_cursor = WindowCursor(
                self.party_window,
                (self._sort_source_target(target_index),),
                active=False,
                draw_shadow=False,
            )
            return

        source_index = self.sort_source_index
        self._clear_sort_source()
        if source_index == target_index:
            member = self.party[target_index]
            if not self._can_change_formation(member):
                self.alert.start()
                return
            member.formation_row = (
                FormationRow.BACK if member.is_front_row else FormationRow.FRONT
            )
        else:
            party = list(self.party)
            party[source_index], party[target_index] = (
                party[target_index],
                party[source_index],
            )
            sorted_party = tuple(party)
            if not self._party_has_recoverable_front(sorted_party):
                self.alert.start()
                return
            self.party = sorted_party
            self._force_reserve_front()
            self._refresh_party_window_texts()
        play_se(EQUIP_SE_ID)

    def _refresh_party_window_texts(self) -> None:
        self.party_window.clear_texts()
        for placement in self._party_window_texts(
            self._main_menu_members(),
            self.localized,
            self.localized_texts,
        ):
            self.party_window.add_text(
                placement.text,
                placement.x,
                placement.y,
                color=placement.color,
                font=placement.font,
                shadow_color=placement.shadow_color,
                baseline_offset=placement.baseline_offset,
                font_spans=placement.font_spans,
            )

    def _main_info_window_texts(self) -> tuple[WindowText, ...]:
        """Build menu information from the current shared save state."""

        return (
            self.localized_texts.create(self.localized["menu.info.gold"], 2, 1),
            WindowText(pad(self.save_data.gold, 6), 2, 4),
            self.localized_texts.create(
                self.localized["menu.info.experience"],
                2,
                7,
            ),
            WindowText(
                pad(self.save_data.experience, 6),
                2,
                10,
                color=(
                    POSITIVE_COLOR
                    if self.save_data.experience >= self.launch_mode.experience_limit
                    else DEFAULT_TEXT_COLOR
                ),
            ),
            self.localized_texts.create(
                self.localized["menu.info.difficulty"],
                2,
                13,
            ),
            self.localized_texts.create(
                self.localized[DIFFICULTY_TEXT_KEYS[self.save_data.difficulty]],
                4,
                16,
            ),
            self.localized_texts.create(
                self.localized["menu.info.play_time"],
                2,
                19,
            ),
            WindowText(
                "　"
                + format_play_time(
                    self.save_data.play_time_frames,
                    fps=FPS,
                    include_seconds=False,
                ),
                2,
                22,
            ),
        )

    def _refresh_info_window_texts(self) -> None:
        """Refresh current values in the shared menu information window."""

        self.info_window.clear_texts()
        for placement in self._main_info_window_texts():
            self.info_window.add_text(
                placement.text,
                placement.x,
                placement.y,
                color=placement.color,
                font=placement.font,
                shadow_color=placement.shadow_color,
                baseline_offset=placement.baseline_offset,
                font_spans=placement.font_spans,
            )

    def _settings_value(self, key: str) -> str:
        if key == "language":
            return self.localized[f"settings.language.{self.settings.language.value}"]
        if key == "bgm":
            return format_number(self.settings.bgm_volume)
        if key == "se":
            return format_number(self.settings.se_volume)
        if key == "screen_size":
            if self.settings.screen_scale == 5:
                return self.localized["settings.screen_size.fullscreen"]
            return (
                f"{format_number(self.settings.screen_scale * 256)}"
                f"×{format_number(self.settings.screen_scale * 240)}"
            )
        if key == "display":
            return self.localized[
                f"settings.display.{self.settings.display_mode.value}"
            ]
        if key == "screen_flash":
            value = "normal" if self.settings.screen_flash_enabled else "reduced"
            return self.localized[f"settings.screen_flash.{value}"]
        if key == "in_game_hints":
            value = "on" if self.settings.in_game_hints_enabled else "off"
            return self.localized[f"settings.{value}"]
        if key == "command_memory":
            value = "on" if self.settings.remember_battle_commands else "off"
            return self.localized[f"settings.{value}"]
        raise ValueError(f"settings key has no value: {key}")

    def _settings_rows(self) -> tuple[tuple[str, int], ...]:
        if self.launch_mode.debug_menu_enabled:
            return SETTINGS_ROWS
        return tuple((key, y) for key, y in SETTINGS_ROWS if key != "debug")

    def _settings_window_texts(
        self,
        selected_key: str,
    ) -> tuple[WindowText, ...]:
        texts: list[WindowText] = []
        label_keys = {
            "language": "settings.language.label",
            "bgm": "settings.bgm.label",
            "se": "settings.se.label",
            "screen_size": "settings.screen_size.label",
            "display": "settings.display.label",
            "screen_flash": "settings.screen_flash.label",
            "in_game_hints": "settings.in_game_hints.label",
            "command_memory": "settings.command_memory.label",
        }
        action_keys = {
            "auto_battle": "auto_battle.title",
            "return_title": "settings.return_title",
            "quit": "settings.quit",
        }
        for key, y in self._settings_rows():
            if key in label_keys:
                color = (
                    DISABLED_COLOR
                    if key == "language" and self.launch_mode is LaunchMode.EXHIBITION
                    else DEFAULT_TEXT_COLOR
                )
                texts.extend(
                    (
                        self.localized_texts.create(
                            self.localized[label_keys[key]],
                            SETTINGS_LABEL_X,
                            y,
                            color=color,
                        ),
                        self.localized_texts.create("：", 28, y, color=color),
                        self.localized_texts.create(
                            self._settings_value(key),
                            SETTINGS_VALUE_X,
                            y,
                            color=color,
                        ),
                    )
                )
            else:
                text_factory = (
                    self.debug_texts if key == "debug" else self.localized_texts
                )
                text = (
                    DEBUG_TEXT.settings_menu
                    if key == "debug"
                    else self.localized[action_keys[key]]
                )
                texts.append(
                    text_factory.create(
                        text,
                        SETTINGS_LABEL_X,
                        y,
                        color=(
                            NEGATIVE_COLOR if key == "debug" else DEFAULT_TEXT_COLOR
                        ),
                    )
                )
        guide_key = SETTINGS_GUIDE_KEYS.get(selected_key)
        if selected_key == "language" and self.launch_mode is LaunchMode.EXHIBITION:
            guide_key = None
        guide_lines = (
            self.texts.lines(guide_key, Localizer(self.settings.language))
            if guide_key is not None
            else ()
        )
        for index, line in enumerate(guide_lines):
            text_factory = (
                LocalizedWindowTextFactory.from_language(
                    self.fonts,
                    Language.ENGLISH,
                )
                if selected_key == "language" and index == 1
                else self.localized_texts
            )
            texts.append(
                text_factory.create(
                    line,
                    SETTINGS_GUIDE_X,
                    SETTINGS_GUIDE_Y + index * SETTINGS_GUIDE_ROW_HEIGHT,
                )
            )
        return tuple(texts)

    def _build_settings_window(self, selected_key: str = "language") -> None:
        cursor_rows = tuple(
            (key, y) for key, y in self._settings_rows()
            if key != "language" or self.launch_mode is not LaunchMode.EXHIBITION
        )
        if selected_key not in {key for key, _y in cursor_rows}:
            selected_key = cursor_rows[0][0]
        texts = self._settings_window_texts(selected_key)

        windows = WindowFactory(self.fonts.font_for(Language.JAPANESE))
        self.settings_window = windows.create(
            *SETTINGS_WINDOW_GRID,
            texts,
            opened=False,
        )
        self.settings_cursor = self.settings_window.set_cursor(
            tuple(
                CursorTarget(SETTINGS_CURSOR_X, y, key=key)
                for key, y in cursor_rows
            )
        )
        self._select_cursor_key(self.settings_cursor, selected_key)
        self.settings_window.open()

    def _refresh_settings_window(self, selected_key: str) -> None:
        if self.settings_window is None:
            return
        self.settings_window.clear_texts()
        for placement in self._settings_window_texts(selected_key):
            self.settings_window.add_text(
                placement.text,
                placement.x,
                placement.y,
                color=placement.color,
                font=placement.font,
                shadow_color=placement.shadow_color,
                baseline_offset=placement.baseline_offset,
                font_spans=placement.font_spans,
            )

    def _start_settings(self) -> None:
        self.command_cursor.active = False
        self._build_settings_window()

    def _start_debug_menu(self) -> None:
        if not self.launch_mode.debug_menu_enabled or self.settings_cursor is None:
            return
        self.settings_cursor.active = False
        editor = DebugPartyEditor(
            self.character_records,
            items=self.items,
            skills=self.skills,
            party=self.party,
            shared_experience=self.save_data.experience,
            character_states=self.character_states,
            event_flags=self.save_data.event_flags,
        )
        self.debug_screen = DebugMenuOverlay(
            editor=editor,
            inventory_system=self.inventory_system,
            save_data=self.save_data,
            settings=self.settings,
            fonts=self.fonts,
            alert=self.alert,
            teleport_targets=self._teleport_targets(),
            on_teleport=self._start_debug_teleport,
            shop_targets=self._debug_shop_targets(),
            on_shop=self._start_debug_shop,
            encounter_state=self.debug_encounter_state,
            encounter_system=self.encounter_system,
            on_encounter=self._start_debug_encounter,
            flag_ids=self.event_catalog.flag_ids,
            on_spell_unsealed=self._create_unsealed_spell_popup,
        )

    def _exploration_bgm_id(self) -> str:
        simulation = getattr(self, "debug_dungeon_scene", None)
        if simulation is not None:
            return simulation.dungeon.bgm_id
        if self.launch_mode is LaunchMode.PLAYTHROUGH:
            scene = getattr(self, "playthrough_scene", None)
            if scene is not None and scene.town_entry is not None:
                return scene.town_entry.bgm_id or PLAYTHROUGH_BGM_ID
            return PLAYTHROUGH_BGM_ID
        return self.current_map.bgm_id

    def _load_debug_dungeons(self, bgm_ids: set[str]) -> tuple[DebugDungeon, ...]:
        backgrounds = (self.images.entry(key) for key in self.images.ids if key.startswith("background/playthrough_"))
        return load_dungeons(
            item_keys=self.items, battle_ids=self.event_catalog.battle_ids,
            monster_keys={monster.key for monster in self.monsters},
            flag_ids=self.event_catalog.flag_ids,
            bgm_ids=bgm_ids,
            background_ids={entry.id for entry in backgrounds
                            if (entry.width, entry.height) == (SCREEN_WIDTH, SCREEN_HEIGHT)},
            simple_event_ids=self.playthrough_catalog.events.keys(),
        )

    def _playthrough_condition_matches(self, condition) -> bool:
        return condition is None or evaluate_condition(
            condition, save_data=self.save_data, party=self.party_system,
            inventory=self.inventory_system, launch_mode=self.launch_mode,
        )

    def _playthrough_field_entries(self):
        return self.playthrough_catalog.field_entries(
            self.save_data.playthrough_location_id, self._playthrough_condition_matches,
        )

    def _simple_event_has_action(self, event_id: str) -> bool:
        event = self.playthrough_catalog.events.get(event_id)
        # A missing reference must still reach the normal event start error handler.
        return event is None or event_has_action(
            event.definition, self._playthrough_condition_matches, self.playthrough_catalog.event,
        )

    def _refresh_playthrough_menu(self, *, select_current: bool = False, animate_current: bool = False) -> None:
        scene = getattr(self, "playthrough_scene", None)
        if scene is None:
            return
        catalog = self.playthrough_catalog
        entries = []
        for entry in self._playthrough_field_entries():
            if entry.type == "walk" or (catalog.travel and entry.location_id in catalog.travel.opposite):
                name = catalog.travel.locations[entry.location_id].name
            elif entry.type == "dungeon":
                name = self.playthrough_dungeons[entry.target_id].name
            else:
                name = catalog.events[entry.target_id].name
            entries.append((entry, name))
        current = self.save_data.playthrough_location_id
        scene.refresh(tuple(entries), current, select_current=select_current, animate_current=animate_current)

    def _select_playthrough_entry(self, entry: PlaythroughEntry) -> None:
        if entry not in self._playthrough_field_entries():
            return
        if entry.location_id != self.save_data.playthrough_location_id:
            self.save_data.playthrough_location_id = entry.location_id
            self._refresh_playthrough_menu(select_current=True, animate_current=True)
            return
        if entry.type == "dungeon":
            self.pending_debug_dungeon = self.playthrough_dungeons[entry.target_id]
            self._begin_screen_change(GameScreenChange.START_DEBUG_DUNGEON)
            return
        self._prepare_playthrough_town(entry)
        if not self._start_simple_event(entry.target_id):
            self._leave_playthrough_town()
            self._refresh_playthrough_menu()
        elif entry.teleport_enabled:
            self.save_data.remember_site(entry.id)

    def _prepare_playthrough_town(self, entry: PlaythroughEntry) -> None:
        self.playthrough_scene.prepare_town(entry, self.playthrough_catalog.events[entry.target_id].name)
        bgm_id = self._exploration_bgm_id()
        if self.bgm.current_id != bgm_id:
            self.bgm.play(bgm_id)

    def _leave_playthrough_town(self) -> None:
        scene = getattr(self, "playthrough_scene", None)
        if scene is not None and scene.town_entry is not None:
            scene.town_entry = None
            if self.bgm.current_id != PLAYTHROUGH_BGM_ID:
                self.bgm.play(PLAYTHROUGH_BGM_ID)

    def _apply_debug_dungeon(self) -> None:
        if self.launch_mode is not LaunchMode.PLAYTHROUGH:
            raise RuntimeError("simple dungeons require playthrough mode")
        if self.pending_debug_dungeon is None:
            raise RuntimeError("debug dungeon transition has no selected dungeon")
        travel = self.playthrough_catalog.travel
        entrance = self.save_data.playthrough_location_id
        self.debug_dungeon_scene = DebugDungeonScene(
            dungeon=self.pending_debug_dungeon, party=self.party, settings=self.settings,
            can_exit_at_end=travel is not None and travel.exit_location(entrance, completed=True) != entrance,
            background=self.images.image(self.pending_debug_dungeon.background_id),
            save_data=self.save_data,
            fonts=self.fonts, texts=self.texts, items=self.items, treasure_system=self.treasure_system,
            on_battle=self._start_debug_dungeon_battle,
            on_npc_battle=self._start_debug_dungeon_npc_battle,
            on_event=self._start_field_event,
            on_simple_event=self._start_simple_event,
            simple_event_has_action=self._simple_event_has_action,
            on_spell_unsealed=self._create_unsealed_spell_popup,
            on_menu=lambda: self._begin_screen_change(GameScreenChange.SHOW_MENU),
            on_exit=lambda: self._begin_screen_change(GameScreenChange.EXIT_DEBUG_DUNGEON),
            alert=self.alert,
        )
        self.pending_debug_dungeon = None
        self.showing_field = True
        self._restore_dimmed_palette()
        self._build_main_windows(animate=False)
        self.bgm.play(self.debug_dungeon_scene.dungeon.bgm_id)

    def _complete_dungeon_event_if_finished(self) -> None:
        """Resolve the step before drawing, including events that never paused for input."""
        scene = getattr(self, "debug_dungeon_scene", None)
        if scene is None or not scene.waiting_for_event:
            return
        if self.event_runner is not None or getattr(self, "suspended_field_event", None) is not None:
            return
        scene.party = self.party
        scene.complete_event(succeeded=self.last_event_error is None)

    def _start_debug_dungeon_battle(self, step: DungeonStep) -> bool:
        if step.type == "event_battle" and self.event_catalog.is_knockout_battle(step.battle_id) is True:
            self._open_knockout_order(step.battle_id)
            return True
        try:
            encounter = (self._create_random_battle_encounter(step.encounter)
                         if step.type in ("random_encounter", "chaos_cave")
                         else BattleEncounter(self.event_catalog.battle_monster_keys(step.battle_id), escape_command_enabled=False))
        except EncounterGenerationError:
            return False
        return self._launch_debug_dungeon_battle(encounter, battle_id=step.battle_id)

    def _start_debug_dungeon_npc_battle(self, monster_keys: tuple[str, ...]) -> bool:
        return self._launch_debug_dungeon_battle(BattleEncounter(monster_keys, escape_command_enabled=False))

    def _launch_debug_dungeon_battle(self, encounter: BattleEncounter, *, battle_id: str | None = None) -> bool:
        self.pending_debug_battle_encounter = encounter
        self.event_battle_id = battle_id
        self._begin_random_encounter()
        return True

    def _refresh_debug_dungeon(self, scene: DebugDungeonScene) -> None:
        scene.party = self.party
        scene.settings = self.settings
        scene.refresh()

    def _finish_debug_dungeon(self) -> None:
        self.debug_dungeon_scene = None
        self._promote_first_recoverable_member()
        self._build_main_windows(animate=False)
        self.showing_field = True
        if self.launch_mode is LaunchMode.PLAYTHROUGH:
            self.screen_brightness = ScreenBrightness()
            self.palette_shifter.set_brightness(self.screen_brightness.rate)
            self._refresh_playthrough_menu(select_current=True)
        if getattr(self, "pending_playthrough_teleport_entry", None) is None:
            self.bgm.play(self._exploration_bgm_id())

    def _teleport_targets(self) -> tuple[TeleportTarget, ...]:
        """Build localized choices accepted by the real teleport rules."""

        if self.launch_mode is LaunchMode.PLAYTHROUGH:
            return ()
        localizer = Localizer(self.settings.language)
        return tuple(
            TeleportTarget(
                site.id,
                self.texts.text(
                    site.name_text_key,
                    localizer,
                    default=site.id,
                ),
            )
            for site in self.travel_system.teleport_destinations(self.save_data)
        )

    def _is_magic_circle_origin(self, entry, origin_event_id):
        if origin_event_id is None:
            return False
        if self.playthrough_catalog.travel:
            return entry.location_id == self.save_data.playthrough_location_id
        return entry.target_id == origin_event_id

    def _visited_playthrough_teleport_entries(
        self, *, origin_event_id: str | None = None,
    ) -> tuple[PlaythroughEntry, ...]:
        if self.playthrough_catalog is None:
            return ()
        return tuple(
            entry for entry in self.playthrough_catalog.entries
            if entry.teleport_enabled and entry.id in self.save_data.visited_site_ids
            and not self._is_magic_circle_origin(entry, origin_event_id)
        )

    def _playthrough_teleport_targets(
        self, *, origin_event_id: str | None = None,
    ) -> tuple[TeleportTarget, ...]:
        catalog = self.playthrough_catalog
        return tuple(
            TeleportTarget(entry.id, catalog.events[entry.target_id].name,
                           entry.map_point or (catalog.travel.locations[entry.location_id].map_point
                                               if catalog.travel else None),
                           self._is_magic_circle_origin(entry, origin_event_id))
            for entry in self._visited_playthrough_teleport_entries()
        )

    def _teleport_world_map(self) -> WorldMapPosition | None:
        if self.launch_mode is not LaunchMode.PLAYTHROUGH or self.playthrough_catalog is None:
            return None
        travel = self.playthrough_catalog.travel
        location = travel.locations.get(self.save_data.playthrough_location_id) if travel else None
        return WorldMapPosition(self.images.image(WORLD_MAP_IMAGE_ID), location.map_point if location else None)

    def _camp_teleport_targets(self) -> tuple[TeleportTarget, ...]:
        if self.launch_mode is LaunchMode.PLAYTHROUGH:
            return self._playthrough_teleport_targets()
        return self._teleport_targets()

    def _debug_teleport_targets(self) -> tuple[TeleportTarget, ...]:
        """Retain the development-menu entry point for focused harnesses."""

        return self._teleport_targets()

    def _debug_shop_targets(self) -> tuple[DebugShopTarget, ...]:
        """Expose every loaded shop to the development-only selector."""

        return tuple(DebugShopTarget(shop.key, shop.key) for shop in self.shops)

    def _apply_debug_party_changes(self) -> None:
        """Commit editor state before another production overlay uses it."""

        if self.debug_screen is None:
            return
        self.party = self.debug_screen.party
        editor = self.debug_screen.editor
        self.character_states = dict(editor.character_states)
        save_data = getattr(self, "save_data", None)
        if isinstance(save_data, SaveData):
            save_data.experience = editor.shared_experience
            save_data.auto_recovery = valid_config_for_party(
                save_data.auto_recovery, self.party
            )
        party_system = getattr(self, "party_system", None)
        if party_system is not None:
            party_system.replace(
                self.party,
                character_states=self.character_states,
            )
        self._force_reserve_front()
        self.selected_member_index = min(
            self.selected_member_index,
            len(self.party) - 1,
        )

    def _start_debug_encounter(self, settings: MapRandomEncounter) -> bool:
        """Validate a random formation before closing the debug UI for battle."""

        try:
            encounter = self._create_random_battle_encounter(settings)
        except EncounterGenerationError:
            return False
        self._finish_debug_menu(resume_settings=False)
        self.showing_field = True
        simulation = getattr(self, "debug_dungeon_scene", None)
        if simulation is not None:
            self._refresh_debug_dungeon(simulation)
        self.pending_debug_battle_encounter = encounter
        self._begin_random_encounter()
        return True

    def _start_debug_shop(self, shop_key: str) -> bool:
        """Stage a debug-selected shop and open the production shop overlay."""

        shop = next((shop for shop in self.shops if shop.key == shop_key), None)
        if shop is None or not self._can_open_shop(shop):
            return False
        self._apply_debug_party_changes()
        self.pending_shop = shop
        self.shop_return_to_debug = True
        self._begin_screen_change(GameScreenChange.OPEN_SHOP)
        return True

    def _can_open_shop(self, shop: Shop) -> bool:
        return shop.key != BLACKSMITH_SHOP_KEY or bool(
            shop.buyable_items(self.save_data.forged_item_keys)
        )

    def _start_debug_teleport(self, site_id: str) -> bool:
        """Stage one debug-selected destination through the shared travel path."""

        return self._start_teleport(site_id, source="debug")

    def _start_field_teleport(self, site_id: str) -> bool:
        """Stage one TELEPORT destination selected from the field spell menu."""

        return self._start_teleport(site_id, source="spell")

    def _start_item_teleport(self, site_id: str) -> bool:
        """Stage one destination selected with a field teleport item."""

        return self._start_teleport(site_id, source="item")

    def _start_magic_circle_teleport(self, site_id: str) -> bool:
        return self._start_teleport(site_id, source="magic_circle")

    def _start_teleport(self, site_id: str, *, source: str) -> bool:
        """Resolve one visited destination and begin the common teleport fade."""

        if source not in ("debug", "spell", "item", "magic_circle"):
            raise ValueError(f"unsupported teleport source: {source}")

        if self.launch_mode is LaunchMode.PLAYTHROUGH:
            if source == "debug":
                return False
            origin_event_id = None
            if source == "magic_circle":
                if self.event_runner is None or not isinstance(self.event_effect, FacilityChoiceEffect):
                    return False
                origin_event_id = self.event_runner.origin_event_id
            entries = self._visited_playthrough_teleport_entries(origin_event_id=origin_event_id)
            entry = next(
                (entry for entry in entries if entry.id == site_id),
                None,
            )
            if entry is None:
                return False
            self.pending_playthrough_teleport_entry = entry
            change = GameScreenChange.PLAYTHROUGH_TELEPORT
        else:
            if source == "magic_circle" or getattr(self, "debug_dungeon_scene", None) is not None:
                return False
            try:
                destination = self.travel_system.teleport_destination(self.save_data, site_id)
            except (MapResourceError, ValueError):
                return False
            if not self._stage_map_destination(destination):
                return False
            self.pending_site = None
            change = GameScreenChange.TELEPORT
        self.pending_teleport_source = source
        self._begin_screen_change(change)
        play_se(TELEPORT_SE_ID)
        return True

    def _finish_debug_menu(self, *, resume_settings: bool = True) -> None:
        if self.debug_screen is None:
            return
        self._apply_debug_party_changes()
        self.debug_screen = None
        self._build_main_windows(selected_command="config", animate=False)
        self.command_cursor.active = not resume_settings
        if resume_settings:
            if self.settings_cursor is not None:
                self.settings_cursor.active = True
        else:
            self.settings_window = None
            self.settings_cursor = None

    def _apply_pending_teleport(self) -> None:
        """Close the source and move to the prepared teleport destination."""

        source = getattr(self, "pending_teleport_source", None)
        if source == "debug":
            self._finish_debug_menu(resume_settings=False)
        elif source == "spell":
            if self.spell_screen is not None:
                self.selected_member_index = self.spell_screen.member_index
            self.spell_screen = None
            self._refresh_party_window_texts()
        elif source == "item":
            self.item_screen = None
        elif source == "magic_circle":
            self._finish_event()
        else:
            raise RuntimeError("teleport has no pending source")
        entry = getattr(self, "pending_playthrough_teleport_entry", None)
        if entry is None:
            self._apply_pending_map_destination()
        else:
            self.paused_town = None
            self.save_data.playthrough_location_id = entry.location_id
            if self.debug_dungeon_scene is not None:
                self._apply_world_map_recovery()
                self._finish_debug_dungeon()
            else:
                self._refresh_playthrough_menu(select_current=True)
            self._prepare_playthrough_town(entry)
        self.showing_field = True
        self.pending_teleport_source = None

    def _start_status(self) -> None:
        self.command_cursor.active = False
        self.status_screen = StatusMenuOverlay(
            party=self.party,
            settings=self.settings,
            texts=self.texts,
            fonts=self.fonts,
            faces=self.faces,
            palette_shifter=self.palette_shifter,
            member_index=self.selected_member_index,
        )
        self.menu_member_selected = True

    def _start_item(self) -> None:
        self.command_cursor.active = False
        inventory_system = getattr(self, "inventory_system", None)
        if inventory_system is None:
            inventory_system = InventorySystem.with_one_each(self.items)
            self.inventory_system = inventory_system
        self.item_screen = ItemMenuOverlay(
            party=self.party,
            items=self.items,
            spells=self.spells,
            settings=self.settings,
            texts=self.texts,
            fonts=self.fonts,
            faces=self.faces,
            palette_shifter=self.palette_shifter,
            inventory_system=inventory_system,
            show_all_index_items=ITEM_INDEX_SHOW_ALL in self.save_data.event_flags,
            on_field_fade=self._activate_field_fade,
            teleport_targets=self._camp_teleport_targets(),
            teleport_world_map=self._teleport_world_map(),
            on_field_teleport=self._start_item_teleport,
            on_invalid_action=self.alert.start,
        )

    def _start_auto_recovery(self) -> None:
        self.command_cursor.active = False
        self.save_data.auto_recovery = valid_config_for_party(
            self.save_data.auto_recovery, self.party
        )
        self.auto_recovery_screen = AutoRecoveryOverlay(
            party=self.party,
            spells=self.spells,
            items=self.items,
            inventory=self.inventory_system,
            save_data=self.save_data,
            settings=self.settings,
            texts=self.texts,
            fonts=self.fonts,
            faces=self.faces,
            palette_shifter=self.palette_shifter,
            on_spell_level_up=self._play_field_level_up_jingle,
            proficiency_level_limit=self.launch_mode.proficiency_level_limit,
        )

    def _play_field_level_up_jingle(self, *, restart: bool = False) -> None:
        self.bgm.play_once_then("da3-lvup", self._exploration_bgm_id(), restart=restart)

    def _finish_auto_recovery(self) -> None:
        self.auto_recovery_screen = None
        self._refresh_party_window_texts()
        self.command_cursor.active = True

    def _finish_item(self) -> None:
        self.item_screen = None
        self._refresh_party_window_texts()
        self.command_cursor.active = True

    def _start_equipment(self) -> None:
        self.command_cursor.active = False
        self.equipment_screen = EquipmentMenuOverlay(
            party=self.party,
            items=self.items,
            spells=self.spells,
            settings=self.settings,
            texts=self.texts,
            fonts=self.fonts,
            faces=self.faces,
            inventory_system=self.inventory_system,
            member_index=self.selected_member_index,
            on_invalid_action=self.alert.start,
            on_equipment_changed=self._on_equipment_changed,
        )
        self.menu_member_selected = True

    def _on_equipment_changed(self, member: Member, previous_equipment: EquipmentSet) -> None:
        """Queue hints for newly equipped effects matching this member's learned skills."""

        self.pending_equipment_hints.extend(
            hint_id
            for skill_key, special, hint_id in EQUIPMENT_SKILL_HINTS
            if (
                member.has_learned_skill(skill_key)
                and member.equipment.has_special(special)
                and not previous_equipment.has_special(special)
            )
        )
        self._show_next_hint(self.pending_equipment_hints)

    def _finish_equipment(self) -> None:
        if self.equipment_screen is None:
            return
        self.selected_member_index = self.equipment_screen.member_index
        self.equipment_screen = None
        self._refresh_party_window_texts()
        self.command_cursor.active = True

    def _finish_status(self) -> None:
        if self.status_screen is None:
            return
        status_settings = self.status_screen.settings
        self.selected_member_index = self.status_screen.member_index
        self.status_screen = None
        if status_settings != self.settings:
            self.settings = status_settings
            self._build_main_windows(
                selected_command="status",
                animate=False,
            )
        else:
            self.command_cursor.active = True

    def _start_information(self) -> None:
        self.command_cursor.active = False
        self.information_screen = InformationMenuOverlay(
            monsters=self.monsters,
            monster_records=self.save_data.monster_records,
            items=self.items,
            logs=self.save_data.logs,
            mission_message_ids=tuple(
                mission.message_id
                for mission in self.event_catalog.missions
                if mission.condition is None
                or evaluate_condition(
                    mission.condition,
                    save_data=self.save_data,
                    party=self.party_system,
                    inventory=self.inventory_system,
                    launch_mode=self.launch_mode,
                )
            ),
            settings=self.settings,
            texts=self.texts,
            event_messages=self.event_messages,
            fonts=self.fonts,
            images=self.images,
            on_invalid_action=self.alert.start,
        )

    def _finish_information(self) -> None:
        self.information_screen = None
        self.command_cursor.active = True

    def _begin_screen_change(self, change: GameScreenChange) -> None:
        """Reserve one screen replacement and begin fading out."""

        if not isinstance(change, GameScreenChange):
            raise TypeError("field screen change must be a GameScreenChange")
        if getattr(self, "pending_screen_change", None) is not None:
            raise RuntimeError("field screen change is already pending")
        map_change = change in (GameScreenChange.CHANGE_MAP, GameScreenChange.TELEPORT) or (
            change is GameScreenChange.FORCE_FIELD_MOVE and self.launch_mode is not LaunchMode.PLAYTHROUGH
        )
        playthrough_teleport = change is GameScreenChange.PLAYTHROUGH_TELEPORT
        frame_count = (
            SITE_MAP_FADE_FRAME_COUNT if map_change or playthrough_teleport else DEFAULT_FADE_FRAME_COUNT
        )
        fade = getattr(self, "fade", None)
        if fade is None or fade.frame_count != frame_count:
            fade = FadeThroughBlack(frame_count)
            self.fade = fade
        self.pending_screen_change = change
        self.fade_bgm = change is GameScreenChange.START_GAME or (
            map_change and self.bgm.current_id != self.pending_target_map.bgm_id
        ) or (
            playthrough_teleport
            and self.bgm.current_id != (self.pending_playthrough_teleport_entry.bgm_id or PLAYTHROUGH_BGM_ID)
        )
        if change in (
            GameScreenChange.SHOW_FIELD,
            GameScreenChange.OPEN_RECOVERY,
            GameScreenChange.OPEN_ITEM,
            GameScreenChange.OPEN_SPELL,
            GameScreenChange.OPEN_EQUIPMENT,
            GameScreenChange.OPEN_STATUS,
            GameScreenChange.OPEN_INFO,
            GameScreenChange.OPEN_SAVE,
        ):
            self.command_cursor.active = False
        fade.start()

    def _apply_pending_screen_change(self) -> None:
        """Apply the reserved replacement at the fully black midpoint."""

        change = self.pending_screen_change
        if change is None:
            raise RuntimeError("fade midpoint has no pending field screen change")
        if change is GameScreenChange.SHOW_FIELD:
            self.showing_field = True
            simulation = getattr(self, "debug_dungeon_scene", None)
            if simulation is not None:
                self._refresh_debug_dungeon(simulation)
            else:
                self._resume_town_menu()
            if simulation is None and getattr(self, "field_fade_active", False):
                self._sync_field_fade_palette()
            else:
                self._restore_dimmed_palette()
        elif change is GameScreenChange.SHOW_MENU:
            if isinstance(getattr(self, "event_message", None), FacilityChoiceOverlay):
                self._pause_town_menu()
            self.showing_field = False
            self._restore_dimmed_palette()
            self.selected_member_index = 0
            self.menu_member_selected = False
            self._refresh_party_window_texts()
            self._refresh_info_window_texts()
            self.command_cursor.select_key(MENU_COMMANDS[0][0])
            self.command_cursor.active = True
            self._restart_main_windows_for_fade_in()
        elif change is GameScreenChange.OPEN_ITEM:
            self._start_item()
        elif change is GameScreenChange.OPEN_RECOVERY:
            self._start_auto_recovery()
        elif change is GameScreenChange.CLOSE_RECOVERY:
            self._finish_auto_recovery()
        elif change is GameScreenChange.CLOSE_ITEM:
            self._finish_item()
        elif change is GameScreenChange.OPEN_SPELL:
            self._start_spell()
        elif change is GameScreenChange.CLOSE_SPELL:
            self._finish_spell()
        elif change is GameScreenChange.OPEN_EQUIPMENT:
            self._start_equipment()
        elif change is GameScreenChange.CLOSE_EQUIPMENT:
            self._finish_equipment()
        elif change is GameScreenChange.OPEN_STATUS:
            self._start_status()
        elif change is GameScreenChange.CLOSE_STATUS:
            self._finish_status()
        elif change is GameScreenChange.OPEN_INFO:
            self._start_information()
        elif change is GameScreenChange.CLOSE_INFO:
            self._finish_information()
        elif change is GameScreenChange.OPEN_SAVE:
            self._start_save()
        elif change is GameScreenChange.CLOSE_SAVE:
            self._finish_save()
        elif change is GameScreenChange.OPEN_SHOP:
            self.showing_field = False
            self._start_shop()
        elif change is GameScreenChange.CLOSE_SHOP:
            return_to_debug = (
                getattr(self, "shop_return_to_debug", False)
                and self.debug_screen is not None
            )
            self._finish_shop()
            self.shop_return_to_debug = False
            self.showing_field = not return_to_debug
            effect = getattr(self, "event_effect", None)
            runner = getattr(self, "event_runner", None)
            if (
                not return_to_debug
                and isinstance(effect, OpenShopEffect)
                and runner is not None
            ):
                runner.complete_effect(effect)
                self.event_effect = None
                self.event_resume_after_fade = True
        elif change is GameScreenChange.CHANGE_MAP:
            self._apply_pending_site_change()
        elif change is GameScreenChange.FORCE_FIELD_MOVE:
            if isinstance(self.event_effect, ForceFieldMoveEffect) and self.event_effect.location_id is not None:
                self.save_data.playthrough_location_id = self.event_effect.location_id
            self._finish_event()
            if self.launch_mode is not LaunchMode.PLAYTHROUGH:
                self._apply_pending_map_destination()
            else:
                self._apply_world_map_recovery()
                if self.debug_dungeon_scene is not None:
                    self._finish_debug_dungeon()
                else:
                    self._leave_playthrough_town()
                    self._refresh_playthrough_menu(select_current=True)
        elif change in (GameScreenChange.TELEPORT, GameScreenChange.PLAYTHROUGH_TELEPORT):
            self._apply_pending_teleport()
        elif change is GameScreenChange.START_GAME:
            self._apply_start_game()
        elif change is GameScreenChange.START_DEBUG_DUNGEON:
            self._apply_debug_dungeon()
        elif change is GameScreenChange.EXIT_DEBUG_DUNGEON:
            travel = self.playthrough_catalog.travel
            if travel:
                self.save_data.playthrough_location_id = travel.exit_location(
                    self.save_data.playthrough_location_id, self.debug_dungeon_scene.progress.current is None,
                )
            self._apply_world_map_recovery()
            self._finish_debug_dungeon()
        elif change is GameScreenChange.SHOW_START_MENU:
            self._show_start_menu()
        elif change is GameScreenChange.SHOW_CONTROL_GUIDE:
            self._show_control_guide()
        else:
            raise RuntimeError(f"unsupported field screen change: {change}")
        self.pending_screen_change = None
        self.auto_save_after_fade = change in (GameScreenChange.CHANGE_MAP, GameScreenChange.TELEPORT) or (
            change is GameScreenChange.FORCE_FIELD_MOVE and self.launch_mode is not LaunchMode.PLAYTHROUGH
        )

    def _restart_main_windows_for_fade_in(self) -> None:
        """Synchronize the eight-frame window opening with fade-in."""

        for window in self.windows:
            window.restart_opening()
        hidden_frames = max(
            0,
            WINDOW_ANIMATION_FRAME_COUNT - self.fade.frame_count,
        )
        for _frame in range(hidden_frames):
            for window in self.windows:
                window.update()
        self.animate_main_windows_with_fade = True

    def _update_fade(self) -> bool:
        """Advance the active fade, update palette colors, and block input."""

        fade = getattr(self, "fade", None)
        if fade is None or not fade.is_active:
            return False
        was_fading_in = fade.phase is FadePhase.FADING_IN
        event = fade.update()
        self.palette_shifter.set_global_mix(
            base_rate=fade.visible_rate,
            target_color=self.palette_shifter.base_colors[0],
        )
        if getattr(self, "fade_bgm", False):
            self.bgm.set_fade_rate(fade.visible_rate)
        if event is FadeEvent.COVERED:
            self._apply_pending_screen_change()
            if getattr(self, "fade_bgm", False):
                self.bgm.set_fade_rate(1.0)
                self.fade_bgm = False
        elif was_fading_in and getattr(
            self,
            "animate_main_windows_with_fade",
            False,
        ):
            self._update_window_animations()
            if event is FadeEvent.FINISHED:
                self.animate_main_windows_with_fade = False
        if event is FadeEvent.FINISHED:
            self.fade_bgm = False
            self._show_pending_hint_after_fade()
            if getattr(self, "auto_save_after_fade", False):
                self.auto_save_after_fade = False
                self._auto_save()
            if getattr(self, "event_resume_after_fade", False):
                self.event_resume_after_fade = False
                try:
                    self._continue_event()
                except (
                    KeyError,
                    EventRuntimeError,
                    EventMessageDataError,
                    AudioResourceError,
                    ValueError,
                ) as error:
                    self._abort_event(error)
                self._complete_dungeon_event_if_finished()
            entry = getattr(self, "pending_playthrough_teleport_entry", None)
            if entry is not None:
                # The destination event can start its own fade, for example to open a shop.
                self.pending_playthrough_teleport_entry = None
                self._start_simple_event(entry.target_id)
        return True

    def _start_spell(self) -> None:
        self.command_cursor.active = False
        member_index = (
            self.selected_member_index
            if getattr(self, "menu_member_selected", True)
            else None
        )
        self.spell_screen = SpellMenuOverlay(
            party=self.party,
            spells=self.spells,
            event_spell_keys=unlocked_event_spell_keys(self.save_data.event_flags),
            settings=self.settings,
            texts=self.texts,
            fonts=self.fonts,
            faces=self.faces,
            palette_shifter=self.palette_shifter,
            member_index=member_index,
            on_field_fade=self._activate_field_fade,
            teleport_targets=self._camp_teleport_targets(),
            teleport_world_map=self._teleport_world_map(),
            on_field_teleport=self._start_field_teleport,
            on_invalid_action=self.alert.start,
            on_spell_level_up=self._play_field_level_up_jingle,
            proficiency_level_limit=self.launch_mode.proficiency_level_limit,
        )
        if member_index is None:
            self.selected_member_index = self.spell_screen.member_index
        self.menu_member_selected = True

    def _start_save(self) -> None:
        if not self._manual_save_enabled():
            self.alert.start()
            return
        self.command_cursor.active = False
        self.save_screen = SaveMenuOverlay(
            summaries=self.save_repository.summaries(),
            location_text_keys=self._save_location_text_keys(),
            playthrough_names=self._playthrough_save_names(),
            current_slot=self.current_save_slot,
            settings=self.settings,
            texts=self.texts,
            fonts=self.fonts,
            faces=self.faces,
            face_positions=self.character_face_positions,
            palette_shifter=self.palette_shifter,
            on_save=self._save_to_slot,
            on_invalid_action=self.alert.start,
        )

    def _finish_save(self) -> None:
        self.save_screen = None
        self.command_cursor.active = True

    def _save_location_text_keys(self) -> dict[str, str]:
        if self.launch_mode is LaunchMode.PLAYTHROUGH:
            return {}
        return self.map_resources.location_text_keys(self.world_map)

    def _playthrough_save_names(self) -> dict[tuple[str, str], str]:
        if self.launch_mode is not LaunchMode.PLAYTHROUGH:
            return {}
        catalog = self.playthrough_catalog
        names = {("dungeon", key): dungeon.name for key, dungeon in self.playthrough_dungeons.items()}
        if catalog.travel:
            names.update({("town", key): place.name for key, place in catalog.travel.locations.items()})
        else:
            names.update({("town", key): event.name for key, event in catalog.events.items()})
        return names

    def _save_to_slot(self, slot: int) -> SaveSlotSummary | None:
        simulation = getattr(self, "debug_dungeon_scene", None)
        playthrough = self.launch_mode is LaunchMode.PLAYTHROUGH
        try:
            location = {"playthrough": True} if playthrough else {
                "map_id": self.current_map.map_id, "position": self.field.position,
                "facing": self.field.facing,
            }
            if playthrough and simulation is None and self.playthrough_scene is not None:
                town = self.playthrough_scene.town_entry
                if town is not None:
                    location["playthrough_town_id"] = town.location_id or town.target_id
            document = create_save_document(
                save_data=self.save_data,
                active_party=self.party,
                character_states=self.character_states,
                inventory=self.inventory_system,
                **location,
                battle_command_memory=getattr(self, "battle_command_memory", None),
                debug_dungeon=simulation.progress.checkpoint() if simulation is not None else None,
            )
            summary = self.save_repository.save(slot, document)
        except (SaveSystemError, TypeError, ValueError):
            return None
        if slot != AUTO_SAVE_SLOT:
            self.current_save_slot = slot
        return summary

    def _auto_save(self) -> None:
        """Persist a completed field arrival without changing the manual slot."""

        if (getattr(self, "debug_dungeon_scene", None) is not None
                or self.launch_mode is LaunchMode.PLAYTHROUGH):
            return
        self._save_to_slot(AUTO_SAVE_SLOT)

    def _start_new_game(self) -> None:
        """Fade from the title or load menu into the initialized new game."""

        self.pending_loaded_state = None
        self.pending_load_slot = None
        self._begin_screen_change(GameScreenChange.START_GAME)

    def _load_from_slot(self, slot: int) -> bool:
        """Validate and stage one slot before starting the screen transition."""

        try:
            document = self.save_repository.load(slot)
            loaded = restore_save_document(
                document,
                character_records=self.character_records,
                items=self.items,
                skills=self.skills,
            )
            playthrough = self.launch_mode is LaunchMode.PLAYTHROUGH
            if loaded.playthrough != playthrough:
                return False
            checkpoint = loaded.debug_dungeon
            dungeon = None
            if playthrough and checkpoint is not None:
                dungeon = self.playthrough_dungeons.get(checkpoint.dungeon_id)
                if dungeon is None:
                    return False
                DungeonProgress.from_checkpoint(dungeon, checkpoint)
            elif checkpoint is not None and self.launch_mode is not LaunchMode.NORMAL:
                return False
            if playthrough:
                self.playthrough_catalog.validate_saved_location(
                    loaded.save_data.playthrough_location_id, checkpoint.dungeon_id if checkpoint else None,
                )
            target_map = target_field = target_renderer = None
            if not playthrough:
                target_map = self.map_resources.map(loaded.map_id)
                target_field = FieldMovement(
                    target_map,
                    start=loaded.position,
                    facing=loaded.facing,
                    allow_blocked_start=True,
                    event_flags=loaded.save_data.event_flags,
                )
                target_renderer = FieldRenderer(
                    target_map,
                    screen_width=SCREEN_WIDTH,
                    screen_height=SCREEN_HEIGHT,
                )
        except (SaveSystemError, MapResourceError, TypeError, ValueError):
            return False
        self.pending_loaded_state = loaded
        self.pending_debug_dungeon = dungeon
        self.pending_loaded_map = target_map
        self.pending_loaded_field = target_field
        self.pending_loaded_renderer = target_renderer
        self.pending_load_slot = slot
        self._begin_screen_change(GameScreenChange.START_GAME)
        return True

    def _delete_save_slot(self, slot: int) -> bool:
        try:
            self.save_repository.delete(slot)
        except (SaveSystemError, TypeError, ValueError):
            return False
        return True

    def _apply_start_game(self) -> None:
        """Commit staged loaded state at the fully black fade midpoint."""

        loaded = self.pending_loaded_state
        is_new_game = loaded is None
        playthrough = self.launch_mode is LaunchMode.PLAYTHROUGH
        self.debug_dungeon_scene = None
        self.paused_town = None
        if loaded is not None:
            if self.pending_load_slot is None or (not playthrough and (
                self.pending_loaded_map is None
                or self.pending_loaded_field is None
                or self.pending_loaded_renderer is None
            )):
                raise RuntimeError("loaded game has incomplete staged field state")
            self.save_data = loaded.save_data
            self.party = loaded.active_party
            self.save_data.auto_recovery = valid_config_for_party(
                self.save_data.auto_recovery, self.party
            )
            self.character_states = loaded.character_states
            self.inventory_system = loaded.inventory
            if not playthrough:
                self.current_map = self.pending_loaded_map
                self.current_sites = WorldSiteCatalog(self.current_map.sites)
                self.field = self.pending_loaded_field
                self.field_renderer = self.pending_loaded_renderer
            self.current_save_slot = (
                self.pending_load_slot
                if self.pending_load_slot != AUTO_SAVE_SLOT
                else None
            )
            self.shop_system = ShopSystem(
                shops=self.shops,
                inventory=self.inventory_system,
                party=self.party,
                save_data=self.save_data,
            )
            if hasattr(self, "character_records"):
                self.party_system = PartySystem(
                    character_records=self.character_records,
                    items=self.items,
                    skills=self.skills,
                    active_party=self.party,
                    character_states=self.character_states,
                )
            self.treasure_system = TreasureSystem(
                save_data=self.save_data,
                inventory=self.inventory_system,
            )
            self._reset_field_actors()
            self.selected_member_index = 0
            self._build_main_windows(animate=False)
        self.battle_command_memory = (
            loaded.battle_command_memory
            if loaded is not None
            else BattleCommandMemory()
        )
        if not self.settings.remember_battle_commands:
            self.battle_command_memory.clear()
        self.pending_loaded_state = None
        self.pending_loaded_map = None
        self.pending_loaded_field = None
        self.pending_loaded_renderer = None
        self.pending_load_slot = None
        if is_new_game and not playthrough:
            self.screen_brightness = ScreenBrightness(initial_percent=0)
            self.palette_shifter.set_brightness(self.screen_brightness.rate)
        self.title_scene = None
        self.start_screen = None
        self.control_guide = None
        self.showing_field = True
        self._reset_field_fade()
        if playthrough:
            if is_new_game and self.playthrough_catalog.travel:
                self.save_data.playthrough_location_id = self.playthrough_catalog.travel.start
            self.playthrough_scene = PlaythroughScene(
                map_image=self.images.image(WORLD_MAP_IMAGE_ID),
                town_image=self.images.image(TOWN_IMAGE_ID),
                locations=self.playthrough_catalog.travel.locations if self.playthrough_catalog.travel else {},
                fonts=self.fonts, on_select=self._select_playthrough_entry,
                on_menu=lambda: self._begin_screen_change(GameScreenChange.SHOW_MENU),
            )
            self._refresh_playthrough_menu()
        else:
            self._refresh_site_name_label(force=True)
        if playthrough and loaded is not None and loaded.debug_dungeon is not None:
            self._apply_debug_dungeon()
            self.debug_dungeon_scene.resume(loaded.debug_dungeon)
        else:
            self.bgm.play(self._exploration_bgm_id())
        if playthrough:
            return
        if is_new_game:
            self._start_field_event(NEW_GAME_EVENT_ID)
        elif self.settings.in_game_hints_enabled and not getattr(
            self,
            "_load_mission_hint_shown_this_launch",
            False,
        ):
            self.hint_overlay = HintOverlay(
                text_key="hint.load.mission",
                settings=self.settings,
                texts=self.texts,
                fonts=self.fonts,
            )
            self._load_mission_hint_shown_this_launch = True

    def _finish_spell(self) -> None:
        if self.spell_screen is None:
            return
        self.selected_member_index = self.spell_screen.member_index
        self.menu_member_selected = True
        self.spell_screen = None
        self._refresh_party_window_texts()
        self.command_cursor.active = True

    def _start_shop(self) -> None:
        shop = self.pending_shop
        if shop is None:
            raise GameDataError("選択されたショップがありません")
        self.shop_system = ShopSystem(
            shops=self.shops,
            inventory=self.inventory_system,
            party=self.character_states.values(),
            save_data=self.save_data,
        )
        self.shop_screen = ShopOverlay(
            shop=shop,
            shop_system=self.shop_system,
            party=self.party,
            inventory_system=self.inventory_system,
            save_data=self.save_data,
            spells=self.spells,
            settings=self.settings,
            texts=self.texts,
            fonts=self.fonts,
            faces=self.faces,
            palette_shifter=self.palette_shifter,
            on_invalid_action=self.alert.start,
        )
        self.pending_shop = None

    def _finish_shop(self) -> None:
        self.shop_screen = None
        self.pending_shop = None

    def _start_auto_battle_settings(self, input_device: InputDevice) -> None:
        self.auto_battle_screen = AutoBattleOverlay(
            party=self.party,
            items=self.items,
            save_data=self.save_data,
            localizer=Localizer(self.settings.language),
            texts=self.texts,
            fonts=self.fonts,
            input_device=input_device,
        )
        self.settings_cursor.active = False

    def _finish_settings(self) -> None:
        self.settings_window = None
        self.settings_cursor = None
        self.command_cursor.active = True

    def _change_setting(self, distance: int) -> None:
        if distance not in (-1, 1) or self.settings_cursor is None:
            raise ValueError("settings distance must be -1 or 1")
        key = self.settings_cursor.selected_key
        if key == "language":
            if self.launch_mode is LaunchMode.EXHIBITION:
                return
            index = LANGUAGE_SEQUENCE.index(self.settings.language)
            language = LANGUAGE_SEQUENCE[(index + 1) % len(LANGUAGE_SEQUENCE)]
            updated_settings = self.settings.with_language(language)
        elif key == "bgm":
            volume = (self.settings.bgm_volume + distance) % 5
            updated_settings = self.settings.with_bgm_volume(volume)
        elif key == "se":
            volume = (self.settings.se_volume + distance) % 5
            updated_settings = self.settings.with_se_volume(volume)
        elif key == "screen_size":
            scale = (self.settings.screen_scale - 1 + distance) % 5 + 1
            updated_settings = self.settings.with_screen_scale(scale)
        elif key == "display":
            index = DISPLAY_SEQUENCE.index(self.settings.display_mode)
            mode = DISPLAY_SEQUENCE[(index + distance) % len(DISPLAY_SEQUENCE)]
            updated_settings = self.settings.with_display_mode(mode)
        elif key == "in_game_hints":
            updated_settings = self.settings.with_in_game_hints_enabled(
                not self.settings.in_game_hints_enabled
            )
        elif key == "screen_flash":
            updated_settings = self.settings.with_screen_flash_enabled(
                not self.settings.screen_flash_enabled
            )
        elif key == "command_memory":
            updated_settings = self.settings.with_remember_battle_commands(
                not self.settings.remember_battle_commands
            )
        else:
            return

        try:
            self.settings_repository.save(self._settings_for_persistence(updated_settings))
        except SettingsSystemError:
            self.alert.start()
            return
        self.settings = updated_settings
        if key == "command_memory" and not updated_settings.remember_battle_commands:
            memory = getattr(self, "battle_command_memory", None)
            if memory is not None:
                memory.clear()

        if key == "language":
            self._build_main_windows(
                selected_command="config",
                animate=False,
            )
            self.command_cursor.active = False
        elif key == "bgm":
            self.bgm.set_volume(self.settings.bgm_volume)
        elif key == "se":
            self._apply_se_volume()
            play_se(SE_PREVIEW_SE_ID)
        elif key == "display":
            self._apply_display_mode()
        self._refresh_settings_window(selected_key=key)

    def _apply_se_volume(self) -> None:
        set_se_volume(self.settings.se_volume, pyxel_api=pyxel)

    def _apply_display_mode(self) -> None:
        pyxel.screen_mode(1 if self.settings.display_mode is DisplayMode.SMOOTH else 0)

    def _start_confirmation(self, action: str) -> None:
        if action not in ("return_title", "quit"):
            raise ValueError(f"unsupported settings action: {action}")
        if self.settings_cursor is None:
            return
        self.settings_cursor.active = False
        self.pending_settings_action = action
        windows = WindowFactory(self.fonts.font_for(Language.JAPANESE))
        confirmation_key = f"settings.confirm.{action}"
        confirmation_texts = tuple(
            self.localized_texts.create(
                line,
                4,
                2 + index * 3,
            )
            for index, line in enumerate(self.localized[confirmation_key].splitlines())
        )
        self.confirmation_window = windows.create(
            *CONFIRMATION_WINDOW_GRID,
            (
                *confirmation_texts,
                self.localized_texts.create(
                    self.localized["settings.yes"],
                    6,
                    CONFIRMATION_YES_Y,
                ),
                self.localized_texts.create(
                    self.localized["settings.no"],
                    6,
                    CONFIRMATION_NO_Y,
                ),
            ),
            opened=False,
        )
        self.confirmation_cursor = self.confirmation_window.set_cursor(
            (
                CursorTarget(
                    CONFIRMATION_CURSOR_X,
                    CONFIRMATION_YES_Y,
                    key="yes",
                ),
                CursorTarget(
                    CONFIRMATION_CURSOR_X,
                    CONFIRMATION_NO_Y,
                    key="no",
                ),
            )
        )
        self.confirmation_window.open()

    def _cancel_confirmation(self) -> None:
        self.confirmation_window = None
        self.confirmation_cursor = None
        self.pending_settings_action = None
        if self.settings_cursor is not None:
            self.settings_cursor.active = True

    def _begin_return_to_start(self) -> None:
        """Close the current menu stack before recreating the start screen."""

        self._returning_to_start = True
        for cursor in (self.settings_cursor, self.confirmation_cursor):
            if cursor is not None:
                cursor.active = False
        for window in self._visible_windows():
            window.close()

    @staticmethod
    def _has_held_action_input(input_state: InputState) -> bool:
        """Return whether an action could trigger on a newly created reader."""

        if not isinstance(input_state, InputState):
            raise TypeError("input_state must be an InputState")
        return any(
            button.held
            for button in (
                input_state.confirm,
                input_state.cancel,
                input_state.menu,
                input_state.previous_page,
                input_state.next_page,
                input_state.interruption,
            )
        )

    def _update_return_to_start(self, input_state: InputState) -> None:
        """Advance closing windows, then wait for action-button release."""

        if not isinstance(input_state, InputState):
            raise TypeError("input_state must be an InputState")
        windows = self._visible_windows()
        for window in windows:
            if not window.is_closed:
                window.update()
        if any(not window.is_closed for window in windows):
            return
        if self._has_held_action_input(input_state):
            return
        self._returning_to_start = False
        self._return_to_start_screen()

    def _return_to_start_screen(self) -> None:
        os.environ[GAME_SETTINGS_ENV] = json.dumps(
            self._settings_for_persistence(self.settings).to_dict(),
            ensure_ascii=True,
        )
        battle_scene = getattr(self, "battle_scene", None)
        if battle_scene is not None:
            battle_scene.release_palette_variants()
        self.bgm.stop()
        if self.applied_screen_scale != self.settings.screen_scale:
            os.environ.pop(pyxel.WINDOW_STATE_ENV, None)
            pyxel.reset()
            return
        self._return_to_start_without_window_restart()

    def _return_to_start_without_window_restart(self) -> None:
        """Recreate game-owned state while preserving the Pyxel window."""

        settings = self._settings_for_persistence(self.settings)
        palette_shifter = self.palette_shifter
        palette_shifter.set_global_mix(
            base_rate=1.0,
            target_color=palette_shifter.base_colors[0],
        )
        load_mission_hint_shown = getattr(
            self,
            "_load_mission_hint_shown_this_launch",
            False,
        )
        self.__init__(
            settings=settings,
            palette_shifter=palette_shifter,
            settings_repository=self.settings_repository,
            launch_mode=self.launch_mode,
        )
        self._load_mission_hint_shown_this_launch = load_mission_hint_shown

    def _visible_windows(self) -> tuple[object, ...]:
        windows = list(getattr(self, "windows", ()))
        for attribute in ("settings_window", "confirmation_window"):
            window = getattr(self, attribute, None)
            if window is not None:
                windows.append(window)
        return tuple(windows)

    def _update_window_animations(self) -> bool:
        animating = tuple(
            window for window in self._visible_windows() if window.is_animating is True
        )
        for window in animating:
            window.update()
        return bool(animating)

    def _actor_positions(self):
        actors = getattr(self, "field_actors", None)
        return {} if actors is None else actors.positions

    def _start_field_event(
        self,
        event_id: str,
        *,
        release_direction: Direction | None = None,
        release_confirm: bool = False,
    ) -> bool:
        """Start one map event and immediately run its synchronous prefix."""
        return self._start_exploration_event(
            event_id,
            release_direction=release_direction, release_confirm=release_confirm,
        )

    def _start_simple_event(self, event_id: str) -> bool:
        return self._start_exploration_event(event_id, simple=True)

    def _start_exploration_event(
        self, event_id: str, *, simple: bool = False,
        release_direction: Direction | None = None, release_confirm: bool = False,
    ) -> bool:
        if getattr(self, "event_runner", None) is not None:
            return False
        try:
            self.party_system.replace(
                self.party,
                character_states=self.character_states,
            )
            catalog = self.playthrough_catalog if simple else self.event_catalog
            self.event_runner = EventRunner(
                catalog.event(event_id),
                context=EventContext.FIELD,
                save_data=self.save_data,
                party=self.party_system,
                inventory=self.inventory_system,
                launch_mode=self.launch_mode,
                message_ids=self.event_messages.ids if hasattr(self, "event_messages") else (),
                resolve_event=catalog.event,
            )
            self.event_release_direction = release_direction
            self.event_release_confirm = release_confirm
            self.last_event_error = None
            self._continue_event()
            if (
                self.event_runner is None
                and getattr(self, "suspended_field_event", None) is None
            ):
                # An event with no waiting effect (for example an empty
                # branch) must not interrupt a held field movement input.
                self.event_release_direction = None
                self.event_release_confirm = False
                return simple and self.last_event_error is None
        except (
            KeyError,
            EventRuntimeError,
            EventMessageDataError,
            AudioResourceError,
            ValueError,
        ) as error:
            self._abort_event(error)
        return self.event_runner is not None or self.last_event_error is None

    def _continue_event(self) -> None:
        runner = self.event_runner
        if runner is None:
            return
        while True:
            try:
                effect = runner.advance()
            finally:
                self.party = self.party_system.active_party
                self.character_states = self.party_system.character_states
                save_data = getattr(self, "save_data", None)
                if isinstance(save_data, SaveData):
                    save_data.auto_recovery = valid_config_for_party(
                        save_data.auto_recovery, self.party
                    )
            if effect is None:
                if runner.is_complete:
                    battle_event_finished = runner.context is EventContext.BATTLE
                    self._finish_event(battle=battle_event_finished)
                    if battle_event_finished:
                        if not getattr(self, "pending_first_party_turn_hint", False):
                            self._show_hint_once(FIRST_BATTLE_HINT_ID)
                    elif self.launch_mode is LaunchMode.PLAYTHROUGH:
                        if (
                            runner.definition.simple
                            and getattr(self, "debug_dungeon_scene", None) is None
                        ):
                            self._leave_playthrough_town()
                            self._apply_world_map_recovery()
                        self._refresh_playthrough_menu(select_current=True)
                return
            self.event_effect = effect
            if (self.launch_mode is LaunchMode.PLAYTHROUGH
                    and isinstance(effect, (FacePartyEffect, FaceActorEffect, MovePartyEffect, MoveActorEffect))):
                # The shared battle defeat event may address a map actor.
                runner.complete_effect(effect)
                self.event_effect = None
                continue
            if isinstance(effect, NpcEquipmentReturnedEffect):
                if self._show_hint_once(FIRST_NPC_EQUIPMENT_RETURN_HINT_ID):
                    return
                runner.complete_effect(effect)
                self.event_effect = None
                continue
            if isinstance(effect, ResetGameEffect):
                self._begin_return_to_start()
                return
            if isinstance(effect, ForceFieldMoveEffect):
                # A new-game event can start while its own screen change is still active.
                return
            if isinstance(effect, WaitEffect):
                self.event_wait_remaining = effect.frames
                return
            if isinstance(effect, ChangeBrightnessEffect):
                self.screen_brightness.start(effect.percent)
                return
            if isinstance(effect, ShakeScreenEffect):
                self.event_screen_shake = ScreenShake(effect.frames)
                return
            if isinstance(effect, FacePartyEffect):
                self.field.face(effect.direction)
                runner.complete_effect(effect)
                self.event_effect = None
                continue
            if isinstance(effect, FaceActorEffect):
                if self.field_actors is None:
                    raise EventRuntimeError(
                        runner.event_id,
                        "effect",
                        f"actor is not available: {effect.actor_id}",
                    )
                self.field_actors.face(effect.actor_id, effect.direction)
                restore = getattr(self, "event_stationary_actor_facing_restore", None)
                if restore is not None and restore[0] == effect.actor_id:
                    self.event_stationary_actor_facing_restore = None
                runner.complete_effect(effect)
                self.event_effect = None
                continue
            if isinstance(effect, PlaySeEffect):
                play_se(effect.se_id)
                runner.complete_effect(effect)
                self.event_effect = None
                continue
            if isinstance(effect, ChangeBgmEffect):
                self.bgm.play(effect.bgm_id)
                if getattr(self, "defeat_return_event_active", False):
                    self.bgm.set_fade_rate(1.0)
                runner.complete_effect(effect)
                self.event_effect = None
                continue
            if isinstance(effect, StopBgmEffect):
                if self.bgm.fade_out_and_stop():
                    return
                runner.complete_effect(effect)
                self.event_effect = None
                continue
            if isinstance(effect, FlashScreenEffect):
                if not self.settings.screen_flash_enabled:
                    runner.complete_effect(effect)
                    self.event_effect = None
                    continue
                color = {"white": 0xFFFFFF}.get(effect.color)
                if color is None:
                    raise EventRuntimeError(
                        runner.event_id,
                        "effect",
                        f"unsupported flash color: {effect.color}",
                    )
                self.event_screen_flash = ScreenFlash(color)
                self.event_screen_flash.update()
                self.palette_shifter.set_global_mix(
                    base_rate=self.event_screen_flash.visible_rate,
                    target_color=color,
                )
                return
            if isinstance(effect, (StartBattleEffect, OpenShopEffect)) and getattr(
                self, "defeat_return_event_active", False
            ):
                raise EventRuntimeError(
                    runner.event_id, "effect", "全滅復帰中は戦闘開始・ショップを実行できません。"
                )
            if isinstance(effect, StartBattleEffect):
                self._begin_event_battle(effect)
                return
            if isinstance(effect, ElvenArcanumMerchantEffect):
                self.event_message = MerchantOfferOverlay(
                    item=self.items[ELVEN_ARCANUM_KEY], price=effect.price,
                    offer_text_key="event.elven_arcanum_merchant.offer",
                    inventory=self.inventory_system, party=self.party, save_data=self.save_data,
                    settings=self.settings, fonts=self.fonts, texts=self.texts,
                )
                return
            if isinstance(effect, OpenBlacksmithEffect):
                blacksmith = self._event_blacksmith()
                if not blacksmith.available_ores():
                    runner.complete_effect(effect)
                    self.event_effect = None
                    continue
                self.event_message = BlacksmithOverlay(
                    blacksmith,
                    party=self.party,
                    spells=self.spells,
                    settings=self.settings,
                    texts=self.texts,
                    fonts=self.fonts,
                    faces=self.faces,
                    palette_shifter=self.palette_shifter,
                    on_invalid_action=self.alert.start,
                    on_forged=lambda: self._play_field_level_up_jingle(restart=True),
                )
                return
            if isinstance(effect, OpenShopEffect):
                shop = self._event_shop(runner, effect.shop_key, "effect")
                if not self._can_open_shop(shop):
                    runner.complete_effect(effect)
                    self.event_effect = None
                    continue
                self.pending_shop = shop
                self.shop_return_to_debug = False
                self._begin_screen_change(GameScreenChange.OPEN_SHOP)
                return
            if isinstance(effect, FacilityChoiceEffect):
                self.event_message = self._create_facility_choice(runner, effect)
                if effect.previous_facility is not None:
                    self._restore_facility_selection(effect.previous_facility)
                return
            if isinstance(effect, JoinPartyChoiceEffect):
                self.event_message = JoinPartyOverlay(
                    in_town=self._in_playthrough_town(),
                    candidate=effect.candidate,
                    spells=self.spells,
                    event_spell_keys=unlocked_event_spell_keys(self.save_data.event_flags),
                    settings=self.settings,
                    texts=self.texts,
                    fonts=self.fonts,
                    faces=self.faces,
                    palette_shifter=self.palette_shifter,
                )
                return
            if isinstance(effect, LeavePartyChoiceEffect):
                self.event_message = LeavePartyOverlay(
                    in_town=self._in_playthrough_town(),
                    member=effect.member, can_leave=effect.can_leave,
                    settings=self.settings, texts=self.texts, fonts=self.fonts,
                )
                return
            if isinstance(effect, TrialPartyChoiceEffect):
                self.event_message = TrialPartyOverlay(
                    fixed_members=effect.fixed_members, candidates=effect.candidates,
                    active_keys=effect.active_keys, on_invalid_action=self.alert.start,
                    visible_fixed_keys=effect.visible_fixed_keys,
                    required_candidate_keys=effect.required_candidate_keys,
                    member_limit=effect.member_limit,
                    spells=self.spells,
                    event_spell_keys=unlocked_event_spell_keys(self.save_data.event_flags),
                    settings=self.settings, fonts=self.fonts, texts=self.texts,
                    faces=self.faces, inventory=self.inventory_system, palette_shifter=self.palette_shifter,
                )
                return
            if isinstance(effect, LearnSkillChoiceEffect):
                self.event_message = LearnSkillOverlay(
                    member=effect.member, skills=effect.skills,
                    learnable_skill_keys=effect.learnable_skill_keys, on_invalid_action=self.alert.start,
                    settings=self.settings, texts=self.texts, fonts=self.fonts,
                )
                return
            if isinstance(effect, (PartyJoinedEffect, PartyLeftEffect)):
                localizer = Localizer(self.settings.language)
                if isinstance(effect, PartyLeftEffect):
                    text_key = "event.leave_party.left"
                elif effect.sent_to_hideout:
                    text_key = "event.join_party.sent_to_hideout"
                else:
                    text_key = "event.join_party.joined"
                self.event_message = MessageOverlay(
                    lines=self.texts.formatted_lines(
                        text_key, localizer,
                        {"MEMBER": effect.member.definition.localized_name(localizer)},
                    ),
                    settings=self.settings, fonts=self.fonts,
                )
                return
            if isinstance(effect, ItemReceivedEffect):
                localizer = Localizer(self.settings.language)
                item = self.items[effect.item_key]
                self.event_message = MessageOverlay(
                    lines=(self.texts.formatted_text(
                        EVENT_ITEM_RECEIVED_TEXT_KEY,
                        localizer,
                        {"ITEM": str(item.localized_name(localizer))},
                    ),),
                    settings=self.settings,
                    fonts=self.fonts,
                )
                return
            if isinstance(effect, SpellUnsealedEffect):
                self.event_message = self._create_unsealed_spell_popup(effect.spell_key, self.party)
                if self.event_message is not None:
                    return
                runner.complete_effect(effect)
                self.event_effect = None
                continue
            if isinstance(effect, MessageEffect):
                self.event_message = self._create_event_message(effect.message_id)
                return
            if isinstance(effect, SimpleMessageEffect):
                self.event_message = MessageOverlay(
                    lines=wrap_japanese_message(effect.lines),
                    settings=self.settings.with_language(Language.JAPANESE),
                    fonts=self.fonts,
                )
                return
            if isinstance(effect, JoinPartyReplacementEffect):
                settings = self.settings
                if self.launch_mode is LaunchMode.PLAYTHROUGH:
                    settings = settings.with_language(Language.JAPANESE)
                message = (
                    self._create_event_message(effect.message_id)
                    if effect.message_id is not None else MessageOverlay(
                        lines=(self.texts.text(
                            EVENT_SUB_PC_LIMIT_TEXT_KEY, Localizer(settings.language),
                        ),),
                        settings=settings, fonts=self.fonts,
                    )
                )
                self.event_message = JoinPartyReplacementOverlay(
                    in_town=self._in_playthrough_town(),
                    message=message, candidates=effect.candidates,
                    settings=settings, texts=self.texts, fonts=self.fonts,
                )
                return
            if isinstance(effect, (MovePartyEffect, MoveActorEffect)):
                self.event_move_remaining = effect.steps
                return
            raise EventRuntimeError(
                runner.event_id, "effect", "unsupported event effect"
            )

    def _create_unsealed_spell_popup(
        self, spell_key: str, party: Iterable[Member],
    ) -> SpellLearnedPopup | None:
        spell = self.spells.get(spell_key)
        if spell is None:
            return None
        notices = tuple(
            (member, spell) for member in party if spell.is_learned_by(member, (spell_key,))
        )
        if not notices:
            return None
        return SpellLearnedPopup(notices, settings=self.settings, texts=self.texts, fonts=self.fonts)

    def _event_shop(self, runner: EventRunner, shop_key: str, path: str) -> Shop:
        shop = next((shop for shop in self.shops if shop.key == shop_key), None)
        if shop is None:
            raise EventRuntimeError(runner.event_id, path, f"shop is not available: {shop_key}")
        return shop

    def _event_blacksmith(self) -> BlacksmithSystem:
        return BlacksmithSystem(self.inventory_system, self.save_data, self.character_states.values())

    def _in_playthrough_town(self) -> bool:
        return self.launch_mode is LaunchMode.PLAYTHROUGH and getattr(self, "debug_dungeon_scene", None) is None

    def _pause_town_menu(self) -> None:
        index = self.event_message.cursor.selected_key
        selected = None if index == FacilityChoiceOverlay.EXIT else self.event_effect.facilities[index]
        self.event_runner.pause_facility_choice(self.event_effect)
        self.paused_town = (self.event_runner, selected)
        self.event_runner = self.event_effect = self.event_message = None

    def _resume_town_menu(self) -> None:
        if getattr(self, "paused_town", None) is None:
            return
        self.event_runner, selected = self.paused_town
        self.paused_town = None
        self.party_system.replace(self.party, character_states=self.character_states)
        try:
            self._continue_event()
        except (KeyError, EventRuntimeError, ValueError) as error:
            self._abort_event(error)
            return
        self._restore_facility_selection(selected)

    def _restore_facility_selection(self, selected: Mapping[str, object] | None) -> None:
        # Conditions can change the order of visible rows, even for identically named facilities.
        if selected is None:
            self.event_message.restore_selection(FacilityChoiceOverlay.EXIT)
        else:
            for index, facility in enumerate(self.event_effect.facilities):
                if facility is selected:
                    self.event_message.restore_selection(index)
                    break

    def _create_facility_choice(self, runner: EventRunner, effect: FacilityChoiceEffect) -> FacilityChoiceOverlay:
        choices = []
        for facility in effect.facilities:
            command = facility["command"]
            if command == "recover_party":
                choice = FacilityChoice(DEBUG_TEXT.facility_recovery)
            elif command == "open_blacksmith":
                choice = FacilityChoice(
                    DEBUG_TEXT.facility_blacksmith, bool(self._event_blacksmith().available_ores()),
                )
            elif command == "open_trial_party":
                choice = FacilityChoice(DEBUG_TEXT.facility_hideout)
            elif command == "open_magic_circle":
                choice = FacilityChoice(DEBUG_TEXT.facility_magic_circle)
            elif command == "custom_facility":
                choice = FacilityChoice(facility["name"])
            else:
                shop = self._event_shop(runner, str(facility["shop_key"]), effect.command_path)
                choice = FacilityChoice.shop(shop.name_ja or shop.key, self._can_open_shop(shop))
            choices.append(choice)
        dungeon = getattr(self, "debug_dungeon_scene", None)
        return FacilityChoiceOverlay(
            tuple(choices), fonts=self.fonts, dungeon_name=dungeon.dungeon.name if dungeon else None,
        )

    def _create_event_message(self, message_id: str) -> EventMessageOverlay:
        message = EventMessageOverlay(
            message_id=message_id,
            settings=self.settings,
            messages=self.event_messages,
            fonts=self.fonts,
            faces=self.faces,
            face_positions=self.character_face_positions,
        )
        entry = {"message_id": message_id, "arguments": {}}
        self.save_data.logs[:] = [log for log in self.save_data.logs if log != entry]
        self.save_data.logs.insert(0, entry)
        del self.save_data.logs[20:]
        return message

    def _update_event(self, input_state: InputState) -> None:
        runner = self.event_runner
        effect = self.event_effect
        if runner is None or effect is None:
            return
        try:
            if isinstance(effect, NpcEquipmentReturnedEffect):
                if getattr(self, "hint_overlay", None) is None:
                    runner.complete_effect(effect)
                    self.event_effect = None
                    self._continue_event()
                return
            if isinstance(effect, ForceFieldMoveEffect):
                if getattr(self, "defeat_return_event_active", False):
                    raise EventRuntimeError(
                        runner.event_id, "effect", "cannot change fields during defeat return",
                    )
                if self.launch_mode is not LaunchMode.PLAYTHROUGH:
                    destination = effect.destination
                    if destination is None or not self._stage_map_destination(destination, check_collision=True):
                        raise EventRuntimeError(
                            runner.event_id, "effect", f"field destination is unavailable: {destination}",
                        )
                    self.event_release_direction = input_state.held_direction
                    self.event_release_confirm = input_state.confirm.held
                self._begin_screen_change(GameScreenChange.FORCE_FIELD_MOVE)
                return
            if isinstance(effect, StopBgmEffect):
                if not self.bgm.is_fading_out:
                    runner.complete_effect(effect)
                    self.event_effect = None
                    self._continue_event()
                return
            if isinstance(effect, (ChangeBrightnessEffect, ShakeScreenEffect)):
                animation = (
                    self.screen_brightness
                    if isinstance(effect, ChangeBrightnessEffect)
                    else self.event_screen_shake
                )
                if animation is None:
                    raise EventRuntimeError(runner.event_id, "effect", "screen effect is not active")
                animation.update()
                if isinstance(effect, ChangeBrightnessEffect):
                    self.palette_shifter.set_brightness(self.screen_brightness.rate)
                if not animation.is_active:
                    self.event_screen_shake = None
                    runner.complete_effect(effect)
                    self.event_effect = None
                    self._continue_event()
                return
            if isinstance(effect, WaitEffect):
                self.event_wait_remaining -= 1
                if self.event_wait_remaining == 0:
                    runner.complete_effect(effect)
                    self.event_effect = None
                    self._continue_event()
                return
            if isinstance(effect, FlashScreenEffect):
                flash = self.event_screen_flash
                if flash is None:
                    raise EventRuntimeError(
                        runner.event_id, "effect", "screen flash is not active"
                    )
                flash.update()
                self.palette_shifter.set_global_mix(
                    base_rate=flash.visible_rate,
                    target_color=flash.target_color,
                )
                if not flash.is_active:
                    self.event_screen_flash = None
                    runner.complete_effect(effect)
                    self.event_effect = None
                    self._continue_event()
                return
            if isinstance(effect, (
                JoinPartyChoiceEffect, JoinPartyReplacementEffect, LeavePartyChoiceEffect, LearnSkillChoiceEffect,
                TrialPartyChoiceEffect, FacilityChoiceEffect,
            )):
                overlay = self.event_message
                if isinstance(effect, JoinPartyChoiceEffect) and isinstance(overlay, JoinPartyOverlay):
                    accepted = overlay.update(input_state)
                    if accepted is None:
                        return
                    runner.complete_join_choice(effect, accepted=accepted)
                elif isinstance(effect, JoinPartyReplacementEffect) and isinstance(overlay, JoinPartyReplacementOverlay):
                    selection = overlay.update(input_state)
                    if selection is None:
                        return
                    runner.complete_join_replacement(
                        effect, replace_character_key=None if selection is False else selection,
                    )
                elif isinstance(effect, LeavePartyChoiceEffect) and isinstance(overlay, LeavePartyOverlay):
                    accepted = overlay.update(input_state)
                    if accepted is None:
                        return
                    runner.complete_leave_choice(effect, accepted=accepted)
                elif isinstance(effect, FacilityChoiceEffect) and isinstance(overlay, FacilityChoiceOverlay):
                    if input_state.menu.triggered and overlay.teleport_menu is None and self._in_playthrough_town():
                        self._begin_screen_change(GameScreenChange.SHOW_MENU)
                        return
                    selection = overlay.update(input_state)
                    if selection is None:
                        return
                    if selection != overlay.EXIT and effect.facilities[selection]["command"] == "open_magic_circle":
                        overlay.teleport_menu = TeleportMenuOverlay(
                            targets=self._playthrough_teleport_targets(origin_event_id=runner.origin_event_id),
                            world_map=self._teleport_world_map(),
                            settings=self.settings,
                            fonts=self.fonts,
                            alert=self.alert,
                            on_teleport=self._start_magic_circle_teleport,
                        )
                        return
                    runner.complete_facility_choice(
                        effect, selection=None if selection == overlay.EXIT else selection,
                    )
                elif isinstance(effect, LearnSkillChoiceEffect) and isinstance(overlay, LearnSkillOverlay):
                    selection = overlay.update(input_state)
                    if selection is None:
                        return
                    runner.complete_skill_choice(effect, skill_key=selection)
                elif isinstance(effect, TrialPartyChoiceEffect) and isinstance(overlay, TrialPartyOverlay):
                    selection = overlay.update(input_state)
                    if selection is None:
                        return
                    if not runner.complete_trial_party(
                        effect,
                        companion_keys=None if selection is False else selection.companion_keys,
                        equipment_removal_keys=() if selection is False else selection.equipment_removal_keys,
                    ):
                        overlay.show_inventory_full()
                        return
                else:
                    raise EventRuntimeError(runner.event_id, effect.command_path, "event choice is not active")
                self.event_effect = None
                self.event_message = None
                self.event_release_confirm = input_state.confirm.held
                self.event_release_direction = input_state.held_direction
                self._continue_event()
                return
            if isinstance(effect, (
                MessageEffect, SimpleMessageEffect, ItemReceivedEffect, PartyJoinedEffect, PartyLeftEffect, SpellUnsealedEffect,
                OpenBlacksmithEffect, ElvenArcanumMerchantEffect,
            )):
                if self.event_message is not None and self.event_message.update(
                    input_state
                ):
                    runner.complete_effect(effect)
                    self.event_effect = None
                    self.event_message = None
                    self._continue_event()
                return
            if isinstance(effect, MovePartyEffect):
                moved = self.field.update(
                    effect.direction,
                    blocked_positions=(
                        ()
                        if self.field_actors is None
                        else self.field_actors.blocked_positions()
                    ),
                )
                movement = self.field
            elif isinstance(effect, MoveActorEffect):
                if self.field_actors is None:
                    raise EventRuntimeError(
                        runner.event_id,
                        "effect",
                        f"actor is not available: {effect.actor_id}",
                    )
                moved = self.field_actors.update(
                    effect.actor_id,
                    effect.direction,
                    party_position=self.field.position,
                    party_destination=self.field.destination_position,
                )
                movement = self.field_actors.actor(effect.actor_id).movement
            else:
                raise EventRuntimeError(
                    runner.event_id, "effect", "unsupported waiting effect"
                )
            if not moved and not movement.is_moving:
                raise EventRuntimeError(
                    runner.event_id,
                    "effect",
                    "controlled movement is blocked",
                )
            if movement.arrived_position is not None:
                self.event_move_remaining -= 1
                if self.event_move_remaining == 0:
                    runner.complete_effect(effect)
                    self.event_effect = None
                    self._continue_event()
        except (
            KeyError,
            EventRuntimeError,
            EventMessageDataError,
            SpellMenuDataError,
            StatusMenuDataError,
            AudioResourceError,
            ValueError,
        ) as error:
            self._abort_event(error)

    def _finish_event(self, *, battle: bool = False) -> None:
        if not battle:
            self._finish_field_conversation()
        self.event_runner = None
        self.event_effect = None
        self.event_message = None
        self.event_move_remaining = 0
        self.event_wait_remaining = 0
        self.selected_member_index = min(self.selected_member_index, len(self.party) - 1)

    def _abort_event(self, error: BaseException) -> None:
        runner = getattr(self, "event_runner", None)
        if runner is not None and runner.definition.simple and self._in_playthrough_town():
            self._leave_playthrough_town()
        self.event_screen_shake = None
        brightness = getattr(self, "screen_brightness", None)
        if brightness is not None:
            brightness.stop()
        if getattr(self, "event_screen_flash", None) is not None:
            self.event_screen_flash = None
            self.palette_shifter.set_global_mix(
                base_rate=1.0, target_color=0xFFFFFF
            )
        self.last_event_error = str(error)
        print(f"イベントを中断しました: {error}", file=sys.stderr)
        self._finish_field_conversation()
        self.event_runner = None
        self.event_effect = None
        self.event_message = None
        self.event_move_remaining = 0
        self.event_wait_remaining = 0
        self.event_resume_after_fade = False
        self.alert.start()

    def _finish_field_conversation(self) -> None:
        self.event_conversation_actor_id = None
        restore = getattr(self, "event_stationary_actor_facing_restore", None)
        self.event_stationary_actor_facing_restore = None
        if restore is None:
            return
        actors = getattr(self, "field_actors", None)
        if actors is None:
            return
        actor_id, facing = restore
        actors.restore_stationary_facing(actor_id, facing)

    def _release_latch_blocks_field(self, input_state: InputState) -> bool:
        blocked = False
        if getattr(self, "event_release_direction", None) is not None:
            if input_state.held_direction is None:
                self.event_release_direction = None
            else:
                blocked = True
        if getattr(self, "event_release_confirm", False):
            if not input_state.confirm.held:
                self.event_release_confirm = False
            else:
                blocked = True
        return blocked

    def _try_field_trigger(
        self,
        activation: str,
        x: int,
        y: int,
        *,
        release_direction: Direction | None = None,
        release_confirm: bool = False,
    ) -> bool:
        # Ignore arrivals before touching actor state: face_toward also stops
        # walking, even when _start_field_event rejects a nested event.
        if getattr(self, "event_runner", None) is not None:
            return False
        current_map = getattr(self, "current_map", None)
        if not isinstance(current_map, CompiledMap):
            return False
        trigger = current_map.event_trigger_at(
            activation,
            x,
            y,
            actor_positions=self._actor_positions(),
            event_flags=self.save_data.event_flags,
        )
        if trigger is None:
            return False
        if trigger.actor_id is not None and self.field_actors is not None:
            self.event_stationary_actor_facing_restore = None
            if activation in ("touch", "interact"):
                actor = self.field_actors.actor(trigger.actor_id)
                if actor.kind in ("stationary", "roaming"):
                    self.event_conversation_actor_id = actor.id
                    dx = actor.movement.position.x - self.field.position.x
                    dy = actor.movement.position.y - self.field.position.y
                    if abs(dx) + abs(dy) == 1:
                        self.field.facing = next(
                            direction
                            for direction in Direction
                            if (direction.dx, direction.dy) == (dx, dy)
                        )
                previous_facing = self.field_actors.face_toward(
                    trigger.actor_id,
                    self.field.position,
                )
                if actor.kind == "stationary" and previous_facing is not None:
                    self.event_stationary_actor_facing_restore = (
                        trigger.actor_id,
                        previous_facing,
                    )
            else:
                self.field_actors.stop(trigger.actor_id)
        return self._start_field_event(
            trigger.event_id,
            release_direction=release_direction,
            release_confirm=release_confirm,
        )

    def _try_open_treasure(
        self,
        x: int,
        y: int,
        *,
        release_direction: Direction | None = None,
        release_confirm: bool = False,
    ) -> bool:
        actors = getattr(self, "field_actors", None)
        current_map = getattr(self, "current_map", None)
        if actors is None or not isinstance(current_map, CompiledMap):
            return False
        runtime_actor = actors.actor_at(x, y)
        if runtime_actor is None or runtime_actor.kind != "treasure":
            return False
        if runtime_actor.treasure_frame == 2 and not runtime_actor.treasure_animation:
            return False
        if runtime_actor.treasure_animation:
            self.event_release_direction = release_direction
            self.event_release_confirm = release_confirm
            return True
        actor = next(item for item in current_map.actors if item.id == runtime_actor.id)
        status = self.treasure_system.open(
            current_map.map_id,
            actor,
            members=self.character_states.values(),
        )
        if status is TreasureOpenStatus.ALREADY_OPENED:
            return False

        self.event_release_direction = release_direction
        self.event_release_confirm = release_confirm
        dx = x - self.field.position.x
        dy = y - self.field.position.y
        if abs(dx) + abs(dy) == 1:
            self.field.facing = next(
                direction
                for direction in Direction
                if (direction.dx, direction.dy) == (dx, dy)
            )

        contents = actor.contents
        if contents is None:
            raise ValueError("treasure contents are missing")
        localizer = Localizer(self.settings.language)
        opened = status is TreasureOpenStatus.OPENED
        if contents.type == "gold":
            message_lines = self.texts.formatted_lines(
                TREASURE_GOLD_RECEIVED_TEXT_KEY if opened else TREASURE_GOLD_TEXT_KEY,
                localizer,
                {"AMOUNT": format_number(contents.amount)},
            )
        else:
            if contents.item_key is None:
                raise ValueError("item treasure key is missing")
            item = self.items[contents.item_key]
            message_lines = self.texts.formatted_lines(
                TREASURE_ITEM_RECEIVED_TEXT_KEY if opened else TREASURE_ITEM_TEXT_KEY,
                localizer,
                {"ITEM": str(item.localized_name(localizer))},
            )
        lines = list(message_lines)
        if not opened:
            lines.append(self.texts.text(TREASURE_CAPACITY_TEXT_KEY, localizer))
        else:
            play_se(TREASURE_OPEN_SE_ID)
        actors.start_treasure_opening(actor.id)
        self.pending_treasure_close_actor_id = None if opened else actor.id
        self.treasure_message = MessageOverlay(
            lines=tuple(lines),
            settings=self.settings,
            fonts=self.fonts,
        )
        return True

    def _finish_treasure_message(self) -> None:
        self.treasure_message = None
        actor_id = getattr(self, "pending_treasure_close_actor_id", None)
        self.pending_treasure_close_actor_id = None
        field_actors = getattr(self, "field_actors", None)
        if actor_id is not None and field_actors is not None:
            field_actors.start_treasure_closing(actor_id)

    def _update_field(self, input_state: InputState) -> None:
        if self._release_latch_blocks_field(input_state):
            self.field.update(None)
            return
        if input_state.menu.triggered:
            self._begin_screen_change(GameScreenChange.SHOW_MENU)
            return
        if not self.field.is_moving and input_state.confirm.triggered:
            x = self.field.position.x + self.field.facing.dx
            y = self.field.position.y + self.field.facing.dy
            if self._try_open_treasure(x, y, release_confirm=True):
                return
            if self._try_field_trigger("interact", x, y, release_confirm=True):
                return
            if self.current_map.allows_interaction_through(
                x, y, event_flags=self.save_data.event_flags
            ):
                x += self.field.facing.dx
                y += self.field.facing.dy
                if self._try_open_treasure(x, y, release_confirm=True):
                    return
                if self._try_field_trigger(
                    "interact",
                    x,
                    y,
                    release_confirm=True,
                ):
                    return
        direction = input_state.held_direction
        if not self.field.is_moving and direction is not None:
            self.field.facing = direction
            x = self.field.position.x + direction.dx
            y = self.field.position.y + direction.dy
            if self._try_open_treasure(
                x,
                y,
                release_direction=direction,
            ):
                return
            if self._try_field_trigger("touch", x, y, release_direction=direction):
                return
        if getattr(self, "field_actors", None) is None:
            self.field.update(direction)
        else:
            self.field.update(
                direction,
                blocked_positions=self.field_actors.blocked_positions(),
            )
        self._play_dungeon_poison_movement_sound()
        arrived = self.field.arrived_position
        if arrived is not None and self._try_field_trigger(
            "step",
            arrived.x,
            arrived.y,
            release_direction=direction,
        ):
            return
        self._handle_arrived_site()
        if (
            isinstance(arrived, FieldPosition)
            and getattr(self, "pending_screen_change", None) is None
        ):
            self._apply_dungeon_step_health_changes()
            if getattr(self, "field_condition_message", None) is not None:
                return
        if (
            arrived is not None
            and getattr(self, "pending_screen_change", None) is None
            and self._advance_random_encounter()
        ):
            return
        self._refresh_site_name_label()
        field_actors = getattr(self, "field_actors", None)
        if field_actors is not None:
            field_actors.update_roaming(
                party_position=self.field.position,
                party_destination=self.field.destination_position,
            )

    def _field_menu_guide_available(self) -> bool:
        """Limit the idle hint to ordinary field play, excluding modal flows."""

        return (
            getattr(self, "showing_field", False) is True
            and not getattr(getattr(self, "fade", None), "is_active", False)
            and not getattr(self, "_returning_to_start", False)
            and not getattr(self, "_game_menu_resume_waiting", False)
            and all(
                getattr(self, attribute, None) is None
                for attribute in (
                    "title_scene",
                    "start_screen",
                    "shop_screen",
                    "battle_scene",
                    "game_menu",
                    "encounter_transition",
                    "battle_return_fade",
                    "pending_screen_change",
                    "event_runner",
                    "event_message",
                    "treasure_message",
                    "field_condition_message",
                    "hint_overlay",
                    "debug_dungeon_scene",
                    "playthrough_scene",
                )
            )
        )

    def _update_field_menu_guide(self, input_state: InputState) -> None:
        guide = getattr(self, "field_menu_guide", None)
        if guide is None:
            return
        field = getattr(self, "field", None)
        guide.update(
            input_state,
            idle=(
                self._field_menu_guide_available()
                and not getattr(field, "is_moving", False)
                and not getattr(field, "is_walking", False)
            ),
            language=self.settings.language,
        )

    def _update_game_menu(self, input_state: InputState) -> bool:
        """Handle global interruption before any underlying screen advances."""

        battle_scene = getattr(self, "battle_scene", None)
        if getattr(self, "_game_menu_resume_waiting", False):
            if not self._has_held_action_input(input_state):
                self._game_menu_resume_waiting = False
                self.bgm.resume()
            return True
        menu = getattr(self, "game_menu", None)
        if menu is not None:
            if getattr(self, "_game_menu_return_waiting", False):
                if not self._has_held_action_input(input_state):
                    self._return_to_start_screen()
                return True
            action = menu.update(input_state)
            if action is GameMenuAction.RESUME:
                self.game_menu = None
                self._game_menu_resume_waiting = True
                if isinstance(battle_scene, BattleScene):
                    battle_scene.sync_action_screen_flash()
            elif action is GameMenuAction.RETURN_TITLE:
                self._game_menu_return_waiting = True
            elif action is GameMenuAction.QUIT:
                pyxel.quit()
            return True
        if not input_state.interruption.triggered:
            return False
        if (
            getattr(self, "encounter_transition", None) is not None
            or getattr(self, "battle_return_fade", None) is not None
            or getattr(self, "_returning_to_start", False)
            or getattr(getattr(self, "fade", None), "is_active", False) is True
            or getattr(
                getattr(self, "event_screen_flash", None), "is_active", False
            ) is True
            or getattr(battle_scene, "is_transitioning", False) is True
        ):
            return False
        self.game_menu = GameMenuOverlay(
            settings=self.settings,
            texts=self.texts,
            fonts=self.fonts,
        )
        if isinstance(battle_scene, BattleScene):
            battle_scene.sync_action_screen_flash(suspended=True)
        self.bgm.pause()
        return True

    def _advance_play_time(self) -> None:
        """Count active session frames and refresh the visible minute value."""

        save_data = getattr(self, "save_data", None)
        if (
            not isinstance(save_data, SaveData)
            or getattr(self, "title_scene", None) is not None
            or getattr(self, "start_screen", None) is not None
            or getattr(self, "control_guide", None) is not None
            or getattr(self, "_returning_to_start", False)
        ):
            return
        save_data.advance_play_time()
        if (
            save_data.play_time_frames % (FPS * 60) == 0
            and not getattr(self, "showing_field", False)
            and getattr(self, "info_window", None) is not None
        ):
            self._refresh_info_window_texts()

    def update(self) -> None:
        input_state = self.input_reader.poll()
        if self._update_game_menu(input_state):
            guide = getattr(self, "field_menu_guide", None)
            if guide is not None:
                guide.reset()
            return
        self._advance_play_time()
        self._update_field_menu_guide(input_state)
        bgm = getattr(self, "bgm", None)
        if bgm is not None:
            bgm.update()
        self.alert.update()
        if getattr(self, "_returning_to_start", False):
            self._update_return_to_start(input_state)
            return
        if getattr(self, "encounter_transition", None) is not None:
            self._update_encounter_transition()
            return
        hint_overlay = getattr(self, "hint_overlay", None)
        if hint_overlay is not None and not getattr(
            getattr(self, "fade", None), "is_active", False
        ):
            if hint_overlay.update(input_state):
                self.hint_overlay = None
                if self._show_next_hint(getattr(self, "pending_equipment_hints", [])):
                    return
                if self._show_pending_hint_after_fade():
                    self._auto_save()
            return
        if getattr(self, "battle_return_fade", None) is not None:
            self._update_battle_return(input_state)
            return
        if getattr(self, "knockout_order", None) is not None:
            self._update_knockout_order(input_state)
            return
        runner = getattr(self, "event_runner", None)
        if runner is not None and runner.context is EventContext.BATTLE:
            self._update_event(input_state)
            return
        if self._update_battle_scene(input_state):
            return
        if self._update_fade():
            return
        title_scene = getattr(self, "title_scene", None)
        if title_scene is not None:
            if title_scene.update(input_state):
                self._finish_title(input_state.device)
            return
        control_guide = getattr(self, "control_guide", None)
        if control_guide is not None:
            result = control_guide.update(input_state)
            if result is not None:
                if result is ControlGuideResult.CONTINUE:
                    self._continue_from_title()
                else:
                    self._show_title()
            return
        start_screen = getattr(self, "start_screen", None)
        if start_screen is not None:
            start_screen.update(input_state)
            return
        shop_screen = getattr(self, "shop_screen", None)
        if shop_screen is not None:
            if shop_screen.update(input_state):
                self._begin_screen_change(GameScreenChange.CLOSE_SHOP)
            return
        if getattr(self, "showing_field", False):
            simulation = getattr(self, "debug_dungeon_scene", None)
            if simulation is not None:
                if simulation.waiting_for_event:
                    if getattr(self, "event_runner", None) is not None:
                        self._update_event(input_state)
                else:
                    simulation.update(input_state)
                self._complete_dungeon_event_if_finished()
                return
            playthrough = getattr(self, "playthrough_scene", None)
            if playthrough is not None:
                if self.event_runner is not None:
                    self._update_event(input_state)
                else:
                    self._refresh_playthrough_menu()
                    playthrough.update(input_state)
                return
            self._update_field_fade_pulse()
            field_birds = getattr(self, "field_birds", None)
            if field_birds is not None:
                field_birds.update(
                    camera=self.field_renderer.camera_position(self.field),
                    player=(self.field.world_x, self.field.world_y),
                )
            field_actors = getattr(self, "field_actors", None)
            if field_actors is not None:
                field_actors.update_treasure_animations()
            treasure_message = getattr(self, "treasure_message", None)
            if treasure_message is not None:
                if treasure_message.update(input_state):
                    self._finish_treasure_message()
                return
            field_condition_message = getattr(
                self,
                "field_condition_message",
                None,
            )
            if field_condition_message is not None:
                if field_condition_message.update(input_state):
                    self._finish_field_condition_message()
                return
            if getattr(self, "event_runner", None) is not None:
                effect = getattr(self, "event_effect", None)
                if not isinstance(effect, MovePartyEffect):
                    self.field.update_animation()
                if field_actors is not None:
                    excluded_actor_ids = set()
                    conversation_actor_id = getattr(self, "event_conversation_actor_id", None)
                    if conversation_actor_id is not None:
                        excluded_actor_ids.add(conversation_actor_id)
                    if isinstance(effect, MoveActorEffect):
                        excluded_actor_ids.add(effect.actor_id)
                    field_actors.update_roaming(
                        party_position=self.field.position,
                        party_destination=self.field.destination_position,
                        excluding=excluded_actor_ids,
                    )
                self._update_event(input_state)
            else:
                self._update_field(input_state)
            return
        item_screen = getattr(self, "item_screen", None)
        auto_recovery_screen = getattr(self, "auto_recovery_screen", None)
        if auto_recovery_screen is not None:
            if auto_recovery_screen.update(input_state):
                self._begin_screen_change(GameScreenChange.CLOSE_RECOVERY)
            return
        if item_screen is not None:
            if item_screen.update(input_state):
                self._begin_screen_change(GameScreenChange.CLOSE_ITEM)
            return
        spell_screen = getattr(self, "spell_screen", None)
        if spell_screen is not None:
            if spell_screen.update(input_state):
                self._begin_screen_change(GameScreenChange.CLOSE_SPELL)
            return
        equipment_screen = getattr(self, "equipment_screen", None)
        if equipment_screen is not None:
            if equipment_screen.update(input_state):
                self._begin_screen_change(GameScreenChange.CLOSE_EQUIPMENT)
            return
        status_screen = getattr(self, "status_screen", None)
        if status_screen is not None:
            if status_screen.update(input_state):
                self._begin_screen_change(GameScreenChange.CLOSE_STATUS)
            return
        information_screen = getattr(self, "information_screen", None)
        if information_screen is not None:
            if information_screen.update(input_state):
                self._begin_screen_change(GameScreenChange.CLOSE_INFO)
            return
        save_screen = getattr(self, "save_screen", None)
        if save_screen is not None:
            if save_screen.update(input_state):
                self._begin_screen_change(GameScreenChange.CLOSE_SAVE)
            return
        debug_screen = getattr(self, "debug_screen", None)
        if debug_screen is not None:
            if debug_screen.update(input_state):
                self._finish_debug_menu()
            return
        if self._update_window_animations():
            return

        if self.confirmation_cursor is not None:
            if input_state.cancel.triggered:
                self._cancel_confirmation()
                return
            if input_state.confirm.triggered:
                if self.confirmation_cursor.selected_key == "yes":
                    action = self.pending_settings_action
                    if action == "return_title":
                        self._begin_return_to_start()
                    elif action == "quit":
                        pyxel.quit()
                    return
                self._cancel_confirmation()
                return
            self.confirmation_window.update(input_state.navigation)
            return

        auto_battle_screen = getattr(self, "auto_battle_screen", None)
        if auto_battle_screen is not None:
            if auto_battle_screen.update(input_state):
                self.auto_battle_screen = None
                self.settings_cursor.active = True
            return

        if self.settings_cursor is not None:
            if input_state.cancel.triggered:
                self._finish_settings()
                return
            if input_state.navigation in (Direction.LEFT, Direction.RIGHT):
                self._change_setting(
                    -1 if input_state.navigation is Direction.LEFT else 1
                )
                return
            if input_state.confirm.triggered:
                key = self.settings_cursor.selected_key
                if key == "debug":
                    self._start_debug_menu()
                elif key == "auto_battle":
                    self._start_auto_battle_settings(input_state.device)
                elif key in ("return_title", "quit"):
                    self._start_confirmation(key)
                return
            if self.settings_window.update(input_state.navigation):
                self._refresh_settings_window(
                    selected_key=self.settings_cursor.selected_key
                )
            return

        if self.party_cursor is not None:
            if input_state.cancel.triggered:
                if self.sort_source_index is None:
                    self._finish_sort()
                else:
                    self._clear_sort_source()
                return
            if input_state.confirm.triggered:
                self._confirm_sort_member()
            elif (
                input_state.navigation is Direction.RIGHT
                and self.sort_source_index is None
            ):
                self._finish_sort()
                return
            self.party_window.update(input_state.navigation)
            selected_member_index = self.party_cursor.selected_key
            if isinstance(selected_member_index, int):
                self.selected_member_index = selected_member_index
                self.menu_member_selected = True
            return

        if input_state.cancel.triggered:
            self._begin_screen_change(GameScreenChange.SHOW_FIELD)
            return
        if input_state.confirm.triggered and self.command_cursor.selected_key == "heal":
            self._begin_screen_change(GameScreenChange.OPEN_RECOVERY)
            return
        if input_state.navigation is Direction.LEFT:
            self.command_cursor.select_key("sort")
            self._start_sort()
            return
        if input_state.confirm.triggered and self.command_cursor.selected_key == "item":
            self._begin_screen_change(GameScreenChange.OPEN_ITEM)
            return
        if (
            input_state.confirm.triggered
            and self.command_cursor.selected_key == "spell"
        ):
            self._begin_screen_change(GameScreenChange.OPEN_SPELL)
            return
        if (
            input_state.confirm.triggered
            and self.command_cursor.selected_key == "equip"
        ):
            self._begin_screen_change(GameScreenChange.OPEN_EQUIPMENT)
            return
        if (
            input_state.confirm.triggered
            and self.command_cursor.selected_key == "status"
        ):
            self._begin_screen_change(GameScreenChange.OPEN_STATUS)
            return
        if input_state.confirm.triggered and self.command_cursor.selected_key == "sort":
            self._start_sort()
            return
        if input_state.confirm.triggered and self.command_cursor.selected_key == "info":
            self._begin_screen_change(GameScreenChange.OPEN_INFO)
            return
        if (
            input_state.confirm.triggered
            and self.command_cursor.selected_key == "config"
        ):
            self._start_settings()
            return
        if input_state.confirm.triggered and self.command_cursor.selected_key == "save":
            if not self._manual_save_enabled():
                self.alert.start()
                return
            self._begin_screen_change(GameScreenChange.OPEN_SAVE)
            return
        self.command_window.update(input_state.navigation)

    def draw(self) -> None:
        pyxel.cls(0)
        menu = getattr(self, "game_menu", None)
        if menu is not None:
            pyxel.camera()
            menu.draw()
            return
        shake = getattr(self, "event_screen_shake", None)
        battle = getattr(self, "battle_scene", None)
        quake_x, quake_y = battle.screen_shake_offset if isinstance(battle, BattleScene) else (0, 0)
        pyxel.camera(self.alert.camera_x + (0 if shake is None else shake.camera_x) + quake_x, quake_y)
        try:
            if getattr(self, "encounter_transition", None) is not None:
                self._draw_encounter_transition()
                return
            defeat_event_active = getattr(self, "defeat_return_event_active", False)
            defeat_message = getattr(
                self, "event_message" if defeat_event_active else "defeat_return_message", None,
            )
            if defeat_event_active or defeat_message is not None:
                if defeat_message is not None:
                    defeat_message.draw()
                hint_overlay = getattr(self, "hint_overlay", None)
                if hint_overlay is not None:
                    hint_overlay.draw()
                return
            battle_scene = getattr(self, "battle_scene", None)
            if battle_scene is not None:
                battle_scene.draw()
                event_message = getattr(self, "event_message", None)
                if event_message is not None:
                    event_message.draw()
                hint_overlay = getattr(self, "hint_overlay", None)
                if hint_overlay is not None:
                    hint_overlay.draw()
                return
            title_scene = getattr(self, "title_scene", None)
            if title_scene is not None:
                title_scene.draw()
                return
            control_guide = getattr(self, "control_guide", None)
            if control_guide is not None:
                control_guide.draw()
                return
            start_screen = getattr(self, "start_screen", None)
            if start_screen is not None:
                start_screen.draw()
                return
            shop_screen = getattr(self, "shop_screen", None)
            if shop_screen is not None:
                shop_screen.draw()
                return
            if getattr(self, "showing_field", False):
                if self._draw_playthrough_scene():
                    event_message = getattr(self, "event_message", None)
                    if event_message is not None:
                        event_message.draw()
                    hint_overlay = getattr(self, "hint_overlay", None)
                    if hint_overlay is not None:
                        hint_overlay.draw()
                else:
                    self._draw_field_screen()
                order = getattr(self, "knockout_order", None)
                if order is not None:
                    order.draw()
                return
            item_screen = getattr(self, "item_screen", None)
            auto_recovery_screen = getattr(self, "auto_recovery_screen", None)
            if auto_recovery_screen is not None:
                auto_recovery_screen.draw()
                return
            if item_screen is not None:
                item_screen.draw()
                return
            spell_screen = getattr(self, "spell_screen", None)
            if spell_screen is not None:
                spell_screen.draw()
                return
            equipment_screen = getattr(self, "equipment_screen", None)
            if equipment_screen is not None:
                equipment_screen.draw()
                hint_overlay = getattr(self, "hint_overlay", None)
                if hint_overlay is not None:
                    hint_overlay.draw()
                return
            status_screen = getattr(self, "status_screen", None)
            if status_screen is not None:
                status_screen.draw()
                return
            information_screen = getattr(self, "information_screen", None)
            if information_screen is not None:
                information_screen.draw()
                return
            save_screen = getattr(self, "save_screen", None)
            if save_screen is not None:
                save_screen.draw()
                return
            debug_screen = getattr(self, "debug_screen", None)
            if debug_screen is not None:
                debug_screen.draw()
                return
            self.party_window.draw()
            if self.party_window.is_open:
                main_menu_members = self._main_menu_members()
                for index, member in enumerate(main_menu_members):
                    if member.is_dead:
                        with self.palette_shifter.shifted(MONOCHROME_PALETTE):
                            self._draw_party_face(
                                index,
                                member,
                                y_offset=self._member_y_offset_grid(index) * 4,
                            )
                    elif self._is_reserve_index(index):
                        with self.palette_shifter.shifted(DIMMED_PALETTE):
                            self._draw_party_face(
                                index,
                                member,
                                y_offset=self._member_y_offset_grid(index) * 4,
                            )
                    else:
                        self._draw_party_face(index, member)
                if self.party_cursor is not None:
                    if self.sort_source_cursor is not None:
                        self.sort_source_cursor.draw()
                        self._draw_formation_arrow()
                    self.party_cursor.draw()
            for window in self.windows[1:]:
                window.draw()
            if self.settings_window is not None:
                self.settings_window.draw()
            if self.confirmation_window is not None:
                self.confirmation_window.draw()
            auto_battle_screen = getattr(self, "auto_battle_screen", None)
            if auto_battle_screen is not None:
                auto_battle_screen.draw()
        finally:
            pyxel.camera()

    def _draw_playthrough_scene(self) -> bool:
        dungeon = getattr(self, "debug_dungeon_scene", None)
        if dungeon is not None:
            dungeon.draw()
            return True
        field = getattr(self, "playthrough_scene", None)
        if field is None:
            return False
        # An event battle suspends the town event before taking its transition snapshot.
        if (self.event_runner is not None or self.suspended_field_event is not None
                or self.pending_playthrough_teleport_entry is not None):
            overlay = self.event_message
            field.draw_town(
                show_facilities=isinstance(overlay, FacilityChoiceOverlay) and overlay.teleport_menu is None,
            )
        else:
            field.draw()
        return True

    def _draw_field_screen(self, *, draw_player: bool = True) -> None:
        """Draw the current field and any field-owned overlays."""

        fade_draw_options = {}
        if getattr(self, "field_fade_active", False):
            fade_draw_options = {
                "player_palette_shifter": self.palette_shifter,
                "player_palette_name": FIELD_FADE_PULSE_PALETTE,
            }

        if isinstance(getattr(self, "field_actors", None), FieldActors):
            player_member = self._field_player_member()
            draw_options = {
                "actors": self.field_actors,
                "prop_image": self.field_prop_image,
                "actor_character_image": self.field_actor_character_image,
                "actor_pc_character_image": self.field_actor_pc_character_image,
                "actor_pc_fairy_sprite_indices": getattr(
                    self,
                    "fairy_pc_sprite_indices",
                    (),
                ),
                "player_character_image": self.field_player_character_image,
                "player_sprite_index": player_member.definition.battle_sprite,
                "player_floating": player_member.definition.race is Race.FAIRY,
                "player_floating_phase": floating_phase_offset(
                    f"pc:{player_member.definition.key}"
                ),
                "treasure_image": self.field_treasure_image,
                **fade_draw_options,
            }
            if not draw_player:
                draw_options["draw_player"] = False
            self.field_renderer.draw(self.field, **draw_options)
        elif draw_player:
            self.field_renderer.draw(self.field, **fade_draw_options)
        else:
            self.field_renderer.draw(
                self.field,
                draw_player=False,
                **fade_draw_options,
            )
        field_birds = getattr(self, "field_birds", None)
        if field_birds is not None:
            field_birds.draw(
                camera=self.field_renderer.camera_position(self.field),
                pyxel_api=pyxel,
            )
        self._draw_site_name()
        guide = getattr(self, "field_menu_guide", None)
        if guide is not None and self._field_menu_guide_available():
            guide.draw()
        event_message = getattr(self, "event_message", None)
        if event_message is not None:
            event_message.draw()
        treasure_message = getattr(self, "treasure_message", None)
        if treasure_message is not None:
            treasure_message.draw()
        field_condition_message = getattr(self, "field_condition_message", None)
        if field_condition_message is not None:
            field_condition_message.draw()
        hint_overlay = getattr(self, "hint_overlay", None)
        if hint_overlay is not None:
            hint_overlay.draw()

    def _draw_encounter_transition(self) -> None:
        """Capture the field once, then transform that immutable framebuffer."""

        transition = self.encounter_transition
        if transition is None:
            return
        snapshot = self.encounter_snapshot
        if snapshot is None:
            if not self._draw_playthrough_scene():
                self._draw_field_screen(draw_player=False)
            snapshot = pyxel.Image(SCREEN_WIDTH, SCREEN_HEIGHT)
            snapshot.blt(
                0,
                0,
                pyxel.screen,
                0,
                0,
                SCREEN_WIDTH,
                SCREEN_HEIGHT,
            )
            self.encounter_snapshot = snapshot
            return
        transform = transition.transform(SCREEN_WIDTH, SCREEN_HEIGHT)
        pyxel.camera()
        pyxel.blt(
            transform.x,
            transform.y,
            snapshot,
            0,
            0,
            SCREEN_WIDTH,
            SCREEN_HEIGHT,
            rotate=transform.rotate,
            scale=transform.scale,
        )

    def _draw_party_face(
        self,
        index: int,
        member: Member,
        *,
        y_offset: int = 0,
    ) -> None:
        face_position = member.face_position
        row_height = self._member_row_height_grid(len(self.party))
        pyxel.blt(
            PARTY_FACE_X[member.is_front_row],
            PARTY_FACE_Y + index * row_height * 4 + y_offset,
            self.faces,
            face_position.x,
            face_position.y,
            PARTY_FACE_SIZE,
            PARTY_FACE_SIZE,
            TRANSPARENT_INDEX,
        )

    def _draw_formation_arrow(self) -> None:
        if (
            self.sort_source_index is None
            or self.party_cursor is None
            or self.party_cursor.selected_key != self.sort_source_index
        ):
            return
        member = self.party[self.sort_source_index]
        if not self._can_change_formation(member):
            return
        if member.is_front_row:
            x = PARTY_FACE_X[True] + PARTY_FACE_SIZE
            source_x = FORMATION_ARROW_RIGHT_X
        else:
            x = PARTY_FACE_X[False] - FORMATION_ARROW_WIDTH
            source_x = FORMATION_ARROW_LEFT_X
        y = (
            PARTY_FACE_Y
            + self.sort_source_index * self._member_row_height_grid(len(self.party)) * 4
            + self._member_y_offset_grid(self.sort_source_index) * 4
            + (PARTY_FACE_SIZE - FORMATION_ARROW_HEIGHT) // 2
        )
        frame = (pyxel.frame_count // FORMATION_ARROW_FRAME_DURATION) % 2
        pyxel.blt(
            x,
            y,
            FORMATION_ARROW_BANK,
            source_x[frame],
            FORMATION_ARROW_Y,
            FORMATION_ARROW_WIDTH,
            FORMATION_ARROW_HEIGHT,
            FORMATION_ARROW_COLKEY,
        )


GAME_ERRORS = (
    AttackPoseDataError,
    AudioResourceError,
    BattleDataError,
    DataResourceError,
    DebugPartyError,
    EventMessageResourceError,
    EquipmentMenuDataError,
    FontResourceError,
    ImageResourceError,
    MapResourceError,
    ItemDataError,
    ItemMenuDataError,
    InformationMenuDataError,
    MemberDataError,
    MonsterDataError,
    GameDataError,
    SkillDataError,
    SaveMenuDataError,
    StartMenuDataError,
    SpellDataError,
    SpellEffectDataError,
    SpellMenuDataError,
    ShopUiDataError,
    ShopDataError,
    StatusMenuDataError,
    TextCatalogError,
)


def create_game_input_reader() -> PyxelInputReader:
    """Create the normal bindings used by the game runtime."""

    return PyxelInputReader(InputBindings.default())


__all__ = [
    "ENCOUNTER_JINGLE_ID",
    "FPS",
    "GAME_ERRORS",
    "GAME_SETTINGS_ENV",
    "Game",
    "SCREEN_HEIGHT",
    "SCREEN_WIDTH",
    "create_game_input_reader",
    "localized_menu_texts",
]
