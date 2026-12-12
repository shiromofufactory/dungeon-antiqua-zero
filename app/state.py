"""Persistent device settings and per-playthrough game state."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import StrEnum
import re
from typing import Mapping

MAX_EXPERIENCE = 999_999
MAX_PARTY_MEMBER_COUNT = 6
MIN_SUB_PC_LIMIT = 2
INITIAL_SUB_PC_LIMIT = 3
MAX_SUB_PC_LIMIT = 5


def valid_party_member_limit(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= MAX_PARTY_MEMBER_COUNT


def valid_sub_pc_limit(value: object) -> bool:
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and MIN_SUB_PC_LIMIT <= value <= MAX_SUB_PC_LIMIT
    )


def valid_sub_pc_limit_delta(value: object) -> bool:
    max_delta = MAX_SUB_PC_LIMIT - MIN_SUB_PC_LIMIT
    return isinstance(value, int) and not isinstance(value, bool) and -max_delta <= value <= max_delta


class Language(StrEnum):
    """Stable language identifiers used by settings and localized data."""

    JAPANESE = "ja"
    ENGLISH = "en"
    SIMPLIFIED_CHINESE = "zhcn"


class Difficulty(StrEnum):
    """Stable difficulty identifiers stored in game save data."""

    NORMAL = "normal"
    HARD = "hard"


class LaunchMode(StrEnum):
    """Process-wide launch mode, never persisted in settings or saves."""

    NORMAL = "normal"
    EXHIBITION = "exhibition"
    DEMO = "demo"
    BETA = "beta"
    PLAYTHROUGH = "playthrough"

    @property
    def debug_menu_enabled(self) -> bool:
        return self in (self.NORMAL, self.PLAYTHROUGH)

    @property
    def proficiency_level_limit(self) -> int | None:
        """Additional weapon/spell growth ceiling for this process."""

        return {self.EXHIBITION: 2, self.DEMO: 4}.get(self)

    @property
    def experience_limit(self) -> int:
        """Shared experience ceiling, independent of member offsets."""

        return {self.EXHIBITION: 500, self.DEMO: 5000}.get(self, MAX_EXPERIENCE)


class DisplayMode(StrEnum):
    """Stable desktop rendering styles used by Pyxel."""

    PIXEL = "pixel"
    SMOOTH = "smooth"


AUTO_BATTLE_SPELL_KINDS = ("sacred", "mystic", "nether")
AUTO_BATTLE_ITEM_KEYS = ("POTION", "REMEDY", "PANACEA", "MANA DROP")


@dataclass(frozen=True)
class AutoBattleConfig:
    """Per-save permissions keyed by character, spell school, and item."""

    disabled_spells: frozenset[tuple[str, str]] = frozenset()
    allowed_items: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        if not isinstance(self.disabled_spells, frozenset) or not all(
            isinstance(entry, tuple)
            and len(entry) == 2
            and isinstance(entry[0], str)
            and entry[0]
            and entry[1] in AUTO_BATTLE_SPELL_KINDS
            for entry in self.disabled_spells
        ):
            raise ValueError("invalid auto battle spell permissions")
        if (
            not isinstance(self.allowed_items, frozenset)
            or not self.allowed_items.issubset(AUTO_BATTLE_ITEM_KEYS)
        ):
            raise ValueError("invalid auto battle item permissions")

    def uses_spell(self, character_key: str, kind: str) -> bool:
        return (character_key, kind) not in self.disabled_spells

    def toggle_spell(self, character_key: str, kind: str) -> AutoBattleConfig:
        return replace(
            self, disabled_spells=self.disabled_spells ^ {(character_key, kind)}
        )

    def toggle_item(self, key: str) -> AutoBattleConfig:
        return replace(self, allowed_items=self.allowed_items ^ {key})


class AutoRecoveryMethod(StrEnum):
    SPELLS = "spells"
    SPELLS_ITEMS = "spells_items"
    ITEMS_SPELLS = "items_spells"


@dataclass(frozen=True)
class AutoRecoveryConfig:
    threshold: int = 80
    method: AutoRecoveryMethod = AutoRecoveryMethod.SPELLS_ITEMS
    healer_key: str | None = None

    def __post_init__(self) -> None:
        if isinstance(self.threshold, bool) or self.threshold not in (60, 70, 80, 90, 100):
            raise ValueError("auto recovery threshold is unsupported")
        if not isinstance(self.method, AutoRecoveryMethod):
            raise TypeError("auto recovery method is unsupported")
        if self.healer_key is not None and (
            not isinstance(self.healer_key, str) or not self.healer_key
        ):
            raise TypeError("auto recovery healer key must be a non-empty string")


class SettingsDataError(ValueError):
    """Raised when persisted settings cannot be interpreted safely."""


_STABLE_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")
_FLAG_ID_PATTERN = re.compile(
    r"^[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*$"
)


@dataclass(frozen=True)
class Settings:
    """Device and player preferences stored separately from game progress."""

    language: Language = Language.JAPANESE
    bgm_volume: int = 3
    se_volume: int = 3
    screen_scale: int = 3
    display_mode: DisplayMode = DisplayMode.PIXEL
    screen_flash_enabled: bool = True
    in_game_hints_enabled: bool = True
    remember_battle_commands: bool = True
    control_guide_device: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.language, Language):
            raise TypeError("language must be a Language")
        if isinstance(self.bgm_volume, bool) or not isinstance(
            self.bgm_volume,
            int,
        ):
            raise TypeError("bgm_volume must be an integer")
        if not 0 <= self.bgm_volume <= 4:
            raise ValueError("bgm_volume must be from 0 to 4")
        if isinstance(self.se_volume, bool) or not isinstance(
            self.se_volume,
            int,
        ):
            raise TypeError("se_volume must be an integer")
        if not 0 <= self.se_volume <= 4:
            raise ValueError("se_volume must be from 0 to 4")
        if isinstance(self.screen_scale, bool) or not isinstance(
            self.screen_scale,
            int,
        ):
            raise TypeError("screen_scale must be an integer")
        if not 1 <= self.screen_scale <= 5:
            raise ValueError("screen_scale must be from 1 to 5")
        if not isinstance(self.display_mode, DisplayMode):
            raise TypeError("display_mode must be a DisplayMode")
        if not isinstance(self.screen_flash_enabled, bool):
            raise TypeError("screen_flash_enabled must be a boolean")

        if not isinstance(self.in_game_hints_enabled, bool):
            raise TypeError("in_game_hints_enabled must be a boolean")
        if not isinstance(self.remember_battle_commands, bool):
            raise TypeError("remember_battle_commands must be a boolean")
        if self.control_guide_device not in (None, "keyboard", "gamepad"):
            raise ValueError("control_guide_device must be keyboard, gamepad or None")

    def to_dict(self) -> dict[str, object]:
        """Return the JSON-compatible representation of these settings."""

        return {
            "language": self.language.value,
            "bgm_volume": self.bgm_volume,
            "se_volume": self.se_volume,
            "screen_scale": self.screen_scale,
            "display_mode": self.display_mode.value,
            "screen_flash_enabled": self.screen_flash_enabled,
            "in_game_hints_enabled": self.in_game_hints_enabled,
            "remember_battle_commands": self.remember_battle_commands,
            "control_guide_device": self.control_guide_device,
        }

    def with_language(self, language: Language) -> Settings:
        """Return updated settings without mutating the active snapshot."""

        if not isinstance(language, Language):
            raise TypeError("language must be a Language")
        return replace(self, language=language)

    def with_se_volume(self, volume: int) -> Settings:
        """Return updated settings after validating the DA2 volume range."""

        return replace(self, se_volume=volume)

    def with_bgm_volume(self, volume: int) -> Settings:
        """Return updated settings after validating the DA2 volume range."""

        return replace(self, bgm_volume=volume)

    def with_screen_scale(self, scale: int) -> Settings:
        """Return updated settings after validating the desktop scale."""

        return replace(self, screen_scale=scale)

    def with_display_mode(self, mode: DisplayMode) -> Settings:
        """Return updated settings for the desktop rendering style."""

        if not isinstance(mode, DisplayMode):
            raise TypeError("mode must be a DisplayMode")
        return replace(self, display_mode=mode)

    def with_screen_flash_enabled(self, enabled: bool) -> Settings:
        """Return updated settings for DA2-style screen flashes."""

        if not isinstance(enabled, bool):
            raise TypeError("enabled must be a boolean")
        return replace(self, screen_flash_enabled=enabled)

    def with_in_game_hints_enabled(self, enabled: bool) -> Settings:
        """Return updated preferences for blocking gameplay hints."""

        return replace(self, in_game_hints_enabled=enabled)

    def with_remember_battle_commands(self, enabled: bool) -> Settings:
        """Return updated preferences for battle cursor restoration."""

        return replace(self, remember_battle_commands=enabled)

    def with_control_guide_device(self, device: str) -> Settings:
        """Remember the physical input family acknowledged in the startup guide."""

        return replace(self, control_guide_device=device)

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> Settings:
        """Build settings from persisted data with DA2-compatible defaults."""

        if not isinstance(data, Mapping):
            raise SettingsDataError("settings must be an object")

        language_value = data.get("language", Language.JAPANESE.value)
        if not isinstance(language_value, str):
            raise SettingsDataError("settings.language must be a string")
        try:
            language = Language(language_value)
        except ValueError as error:
            raise SettingsDataError(
                f"unsupported language: {language_value}"
            ) from error

        display_value = data.get("display_mode", DisplayMode.PIXEL.value)
        if not isinstance(display_value, str):
            raise SettingsDataError("settings.display_mode must be a string")
        try:
            display_mode = DisplayMode(display_value)
        except ValueError as error:
            raise SettingsDataError(
                f"unsupported display mode: {display_value}"
            ) from error
        try:
            return cls(
                language=language,
                bgm_volume=data.get("bgm_volume", 3),
                se_volume=data.get("se_volume", 3),
                screen_scale=data.get("screen_scale", 3),
                display_mode=display_mode,
                screen_flash_enabled=data.get("screen_flash_enabled", True),
                in_game_hints_enabled=data.get("in_game_hints_enabled", True),
                remember_battle_commands=data.get("remember_battle_commands", True),
                control_guide_device=data.get("control_guide_device"),
            )
        except (TypeError, ValueError) as error:
            raise SettingsDataError(str(error)) from error


@dataclass
class SaveData:
    """Mutable, saveable state shared by one game playthrough."""

    gold: int = 0
    experience: int = 0
    battle_count: int = 0
    encounter_count: int = 0
    monster_level: int = 2
    difficulty: Difficulty = Difficulty.NORMAL
    play_time_frames: int = 0
    auto_recovery: AutoRecoveryConfig = field(default_factory=AutoRecoveryConfig)
    event_flags: set[str] = field(default_factory=set)
    visited_site_ids: set[str] = field(default_factory=set)
    opened_treasures: set[tuple[str, str]] = field(default_factory=set)
    monster_records: dict[str, set[str]] = field(default_factory=dict)
    logs: list[dict[str, object]] = field(default_factory=list)
    auto_battle: AutoBattleConfig = field(default_factory=AutoBattleConfig)
    sub_pc_limit: int = INITIAL_SUB_PC_LIMIT
    forged_item_keys: set[str] = field(default_factory=set)
    departure_locked_character_keys: set[str] = field(default_factory=set)
    party_member_limit: int = MAX_PARTY_MEMBER_COUNT
    hideout_eligible_character_keys: set[str] = field(default_factory=set)
    encounter_half_point: bool = False
    playthrough_location_id: str | None = None

    def __post_init__(self) -> None:
        for name in (
            "gold",
            "experience",
            "battle_count",
            "encounter_count",
            "play_time_frames",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} must be an integer")
            if value < 0:
                raise ValueError(f"{name} must not be negative")
        if not isinstance(self.encounter_half_point, bool):
            raise TypeError("encounter_half_point must be a boolean")
        if not isinstance(self.difficulty, Difficulty):
            raise TypeError("difficulty must be a Difficulty")
        if isinstance(self.monster_level, bool) or not isinstance(self.monster_level, int):
            raise TypeError("monster_level must be an integer")
        if not 2 <= self.monster_level <= 9:
            raise ValueError("monster_level must be from 2 to 9")
        if not valid_sub_pc_limit(self.sub_pc_limit):
            raise ValueError("sub_pc_limit must be an integer from 2 to 5")
        if not valid_party_member_limit(self.party_member_limit):
            raise ValueError(f"party_member_limit must be an integer from 1 to {MAX_PARTY_MEMBER_COUNT}")
        if not isinstance(self.auto_battle, AutoBattleConfig):
            raise TypeError("auto_battle must be AutoBattleConfig")
        if not isinstance(self.auto_recovery, AutoRecoveryConfig):
            raise TypeError("auto_recovery must be AutoRecoveryConfig")
        if not isinstance(self.event_flags, set) or not all(
            isinstance(event_flag, str)
            and _FLAG_ID_PATTERN.fullmatch(event_flag) is not None
            for event_flag in self.event_flags
        ):
            raise TypeError("event_flags must be a set of global flag IDs")
        if not isinstance(self.visited_site_ids, set) or not all(
            isinstance(site_id, str)
            and _STABLE_ID_PATTERN.fullmatch(site_id) is not None
            for site_id in self.visited_site_ids
        ):
            raise TypeError("visited_site_ids must be a set of stable IDs")
        if not isinstance(self.forged_item_keys, set) or not all(
            isinstance(key, str) and key for key in self.forged_item_keys
        ):
            raise TypeError("forged_item_keys must be a set of item keys")
        if not isinstance(self.departure_locked_character_keys, set) or not all(
            isinstance(key, str) and key for key in self.departure_locked_character_keys
        ):
            raise TypeError("departure_locked_character_keys must be a set of character keys")
        if not isinstance(self.hideout_eligible_character_keys, set) or not all(
            isinstance(key, str) and key for key in self.hideout_eligible_character_keys
        ):
            raise TypeError("hideout_eligible_character_keys must be a set of character keys")
        if not isinstance(self.opened_treasures, set) or not all(
            isinstance(value, tuple)
            and len(value) == 2
            and all(isinstance(part, str) and part for part in value)
            for value in self.opened_treasures
        ):
            raise TypeError("opened_treasures must be a set of non-empty string pairs")
        if not isinstance(self.monster_records, dict) or not all(
            isinstance(monster_key, str)
            and monster_key
            and isinstance(field_keys, set)
            and all(
                isinstance(field_key, str) and field_key
                for field_key in field_keys
            )
            for monster_key, field_keys in self.monster_records.items()
        ):
            raise TypeError(
                "monster_records must map monster keys to sets of revealed fields"
            )
        if not isinstance(self.logs, list) or len(self.logs) > 20:
            raise TypeError("logs must be a list containing at most 20 entries")
        for entry in self.logs:
            if not isinstance(entry, dict):
                raise TypeError("logs must contain objects")
            text_key = entry.get("text_key")
            message_id = entry.get("message_id")
            arguments = entry.get("arguments")
            if (
                (text_key is None) == (message_id is None)
                or (
                    text_key is not None
                    and (not isinstance(text_key, str) or not text_key)
                )
                or (
                    message_id is not None
                    and (not isinstance(message_id, str) or not message_id)
                )
            ):
                raise TypeError(
                    "log must contain exactly one non-empty text_key or message_id"
                )
            if not isinstance(arguments, dict) or not all(
                isinstance(key, str)
                and key
                and (value is None or isinstance(value, (str, int, bool)))
                for key, value in arguments.items()
            ):
                raise TypeError("log.arguments contains an unsupported value")

    def advance_play_time(self, frames: int = 1) -> None:
        """Add active gameplay frames to the persisted play time."""

        if isinstance(frames, bool) or not isinstance(frames, int):
            raise TypeError("frames must be an integer")
        if frames < 0:
            raise ValueError("frames must not be negative")
        self.play_time_frames += frames

    def remember_site(self, site_id: str) -> None:
        """Remember one entered site as a future teleport destination."""

        if (
            not isinstance(site_id, str)
            or _STABLE_ID_PATTERN.fullmatch(site_id) is None
        ):
            raise ValueError("site ID must be lower_snake_case")
        self.visited_site_ids.add(site_id)
