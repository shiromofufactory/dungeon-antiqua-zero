"""Spell-menu overlay shared by the game and development harnesses."""

from __future__ import annotations

import random
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass
from enum import Enum

import pyxel

from battle_magic import member_spell_ability, resolve_healing
from ui.party_status import (
    PARTY_COLUMN_WIDTH,
    PARTY_CURSOR_Y,
    PARTY_FACE_X,
    PARTY_FACE_Y,
    PARTY_HP_Y,
    PARTY_MAX_HP_Y,
    PARTY_TEXT_X,
    PARTY_WINDOW_GRID,
    PartyStatusPanel,
)
from input import InputState
from localization import Localizer
from member import Member
from rendering import PaletteShifter
from resources import TRANSPARENT_INDEX, FontResources, play_se
from spell import (
    SPELL_PROFICIENCY_BY_TYPE,
    Spell,
    SpellAction,
    SpellType,
)
from state import Language, Settings
from systems.spell_progression import (
    MenuSpellProficiencyGrowth,
    apply_menu_spell_proficiency_growth,
)
from text_catalog import TextCatalog
from ui import (
    DEFAULT_TEXT_COLOR,
    DISABLED_COLOR,
    CursorTarget,
    LocalizedWindowTextFactory,
    WindowCursor,
    WindowFactory,
    WindowText,
    pad,
)
from ui.destination_map import WorldMapPosition
from ui.teleport_menu import TeleportMenuOverlay, TeleportTarget
from ui.spell_proficiency import (
    PROFICIENCY_ANIMATION_FRAME_COUNT,
    PROFICIENCY_TEXT_X,
    PROFICIENCY_TEXT_Y,
    PROFICIENCY_WINDOW_SIZE_GRID,
    displayed_proficiency_total,
    spell_proficiency_text,
)
from ui.spell_learned import SpellLearnedPopup, newly_learned_spells

FACES_IMAGE_ID = "faces/faces"
MEMBER_WINDOW_GRID = (0, 0, 28, 12)
GUIDE_WINDOW_GRID = (28, 0, 36, 12)
SPELL_WINDOW_GRID = (0, 12, 64, 33)
MEMBER_FACE_X = 8
MEMBER_FACE_Y = 8
MEMBER_TEXT_X = 12
MEMBER_NAME_Y = 2
MEMBER_CURSOR_X = MEMBER_TEXT_X - 2
MEMBER_MP_LABEL_Y = 5
MEMBER_MP_VALUE_Y = 8
FACE_SIZE = 32

SPELL_TYPE_ORDER = (
    SpellType.MYSTIC,
    SpellType.SACRED,
    SpellType.NETHER,
)
SPELL_DISPLAY_LEVELS = (*range(1, 10), 0)
SPELL_TEXT_X = (4, 24, 44)
SPELL_CURSOR_X = (2, 22, 42)
SPELL_FIRST_Y = 2
SPELL_ROW_HEIGHT = 3
HEALING_SE_ID = "spell_healing1"
RECOVERY_SPELL_SE_IDS = {"CURE": "spell_cure", "HEALING2": "spell_healing2"}
PROFICIENCY_WINDOW_GRID = (50, 38, *PROFICIENCY_WINDOW_SIZE_GRID)


@dataclass
class _ProficiencyAnimation:
    growth: MenuSpellProficiencyGrowth
    spell: Spell
    preferred_target_index: int | None
    frame: int = 0


@dataclass(frozen=True)
class _SpellMenuAlert:
    start: Callable[[], None]


class SpellSelectionPhase(Enum):
    """Selection stage used by the DA2-style spell menu."""

    CASTER = "caster"
    SPELL = "spell"
    TARGET = "target"


class SpellMenuDataError(RuntimeError):
    """Raised when data required by the spell menu is unavailable."""


class SpellMenuOverlay:
    def __init__(
        self,
        *,
        party: tuple[Member, ...],
        spells: Mapping[str, Spell],
        settings: Settings,
        texts: TextCatalog,
        fonts: FontResources,
        faces: object,
        palette_shifter: PaletteShifter | None = None,
        member_index: int | None = 0,
        event_spell_keys: Collection[str] = (),
        party_magic_boosted: bool = False,
        on_field_fade: Callable[[], bool] | None = None,
        teleport_targets: Iterable[TeleportTarget] = (),
        teleport_world_map: WorldMapPosition | None = None,
        on_field_teleport: Callable[[str], bool] | None = None,
        on_invalid_action: Callable[[], None] | None = None,
        on_spell_level_up: Callable[[], None] | None = None,
        proficiency_level_limit: int | None = None,
        read_only: bool = False,
    ) -> None:
        """Build a DA2-style spell view from menu-owned state."""

        if not party:
            raise ValueError("party must contain at least one member")
        if member_index is not None and (
            isinstance(member_index, bool)
            or not isinstance(member_index, int)
            or not 0 <= member_index < len(party)
        ):
            raise ValueError("member_index must identify a party member")
        spell_catalog = spells
        if not isinstance(spell_catalog, Mapping) or not all(
            isinstance(key, str) and isinstance(spell, Spell)
            for key, spell in spell_catalog.items()
        ):
            raise TypeError("spells must map string keys to Spell values")
        if isinstance(event_spell_keys, (str, bytes)) or not all(
            isinstance(key, str) for key in event_spell_keys
        ):
            raise TypeError("event_spell_keys must contain strings")
        if on_invalid_action is not None and not callable(on_invalid_action):
            raise TypeError("on_invalid_action must be callable")
        if on_field_fade is not None and not callable(on_field_fade):
            raise TypeError("on_field_fade must be callable")
        registered_teleports = tuple(teleport_targets)
        if not all(
            isinstance(target, TeleportTarget) for target in registered_teleports
        ):
            raise TypeError("teleport_targets must contain TeleportTarget values")
        if on_field_teleport is not None and not callable(on_field_teleport):
            raise TypeError("on_field_teleport must be callable")
        if registered_teleports and on_field_teleport is None:
            raise ValueError("on_field_teleport is required for teleport targets")

        self.party = party
        self.spells = dict(spell_catalog)
        self.settings = settings
        self.texts = texts
        self.fonts = fonts
        self.faces = faces
        self.palette_shifter = palette_shifter
        self.event_spell_keys = frozenset(event_spell_keys)
        self.party_magic_boosted = party_magic_boosted
        self.on_field_fade = on_field_fade
        self.teleport_targets = registered_teleports
        self.teleport_world_map = teleport_world_map
        self.on_field_teleport = on_field_teleport
        self.on_invalid_action = on_invalid_action
        self.on_spell_level_up = on_spell_level_up
        self.proficiency_level_limit = proficiency_level_limit
        self.read_only = read_only
        self.phase = SpellSelectionPhase.CASTER
        self._proficiency_animation: _ProficiencyAnimation | None = None
        self._level_growth_before: dict[
            tuple[str, ProficiencyKind], int
        ] = {}
        self.spell_learned_popup: SpellLearnedPopup | None = None
        self.teleport_menu: TeleportMenuOverlay | None = None
        self._spells_by_position = self._index_spells()
        self.member_index = (
            self._first_usable_member_index()
            if member_index is None
            else member_index
        )
        self.localizer = Localizer(self.settings.language)
        self.localized_texts = LocalizedWindowTextFactory.from_language(
            self.fonts,
            self.settings.language,
        )
        self.labels = self._localized_labels(self.localizer)
        self._window_factory = WindowFactory(self.fonts.font_for(Language.JAPANESE))
        self.party_panel = PartyStatusPanel(
            party=self.party,
            localizer=self.localizer,
            texts=self.texts,
            text_factory=self.localized_texts,
            faces=self.faces,
            palette_shifter=self.palette_shifter,
        )
        self.party_window = self.party_panel.window
        self._build_windows()

    @property
    def member_cursor(self) -> WindowCursor:
        return self.party_panel.cursor

    @property
    def member(self) -> Member:
        """Return the party member whose spells are currently shown."""

        return self.party[self.member_index]

    @property
    def selected_spell(self) -> Spell | None:
        """Return the spell under the cursor, if this member knows one."""

        key = self.spell_cursor.selected_key
        return self.spells.get(key) if isinstance(key, str) else None

    @property
    def dimmed_member_indexes(self) -> frozenset[int]:
        """Return party positions unable to receive the selected menu spell."""

        if self.phase is not SpellSelectionPhase.TARGET:
            return frozenset()
        spell = self.selected_spell
        usable = self._usable_target_indexes(spell) if spell is not None else ()
        return frozenset(range(len(self.party))).difference(usable)

    def _index_spells(self) -> dict[tuple[SpellType, int], Spell]:
        indexed: dict[tuple[SpellType, int], Spell] = {}
        for spell in self.spells.values():
            if spell.type is SpellType.ITEM:
                continue
            position = (spell.type, spell.level)
            if position in indexed:
                raise SpellMenuDataError(
                    f"同じ種別・レベルの呪文が重複しています: "
                    f"{spell.type.value} level {spell.level}"
                )
            indexed[position] = spell
        return indexed

    def _localized_labels(self, localizer: Localizer) -> dict[str, str]:
        labels = {}
        for key in ("menu.member.hp", "menu.member.mp", "spell.mp_cost"):
            label = self.texts.text(key, localizer)
            if not label:
                raise SpellMenuDataError(f"呪文用テキストが見つかりません: {key}")
            labels[key] = label
        return labels

    def _first_usable_spell_key(self, member: Member) -> str | None:
        """Return the first enabled field spell in visual row-major order."""

        for level in SPELL_DISPLAY_LEVELS:
            for spell_type in SPELL_TYPE_ORDER:
                spell = self._spells_by_position.get((spell_type, level))
                if (
                    spell is not None
                    and spell.is_learned_by(member, self.event_spell_keys)
                    and self._is_supported_menu_spell(spell)
                    and member.mp >= spell.mp
                ):
                    return spell.key
        return None

    def _first_usable_member_index(self) -> int:
        """Return the first party member who has an enabled field spell."""

        return next(
            (
                index
                for index, member in enumerate(self.party)
                if self._first_usable_spell_key(member) is not None
            ),
            0,
        )

    def _build_windows(self) -> None:
        windows = self._window_factory

        self.member_window = windows.create(
            *MEMBER_WINDOW_GRID,
            (
                self.localized_texts.create(
                    self.member.definition.localized_name(self.localizer),
                    MEMBER_TEXT_X,
                    MEMBER_NAME_Y,
                ),
                self.localized_texts.create(
                    self.labels["menu.member.mp"],
                    MEMBER_TEXT_X,
                    MEMBER_MP_LABEL_Y,
                    color=(
                        DISABLED_COLOR
                        if self.member.max_mp == 0
                        else DEFAULT_TEXT_COLOR
                    ),
                ),
                self.localized_texts.create(
                    self._point_text(self.member.mp, self.member.max_mp),
                    MEMBER_TEXT_X,
                    MEMBER_MP_VALUE_Y,
                    color=(
                        DISABLED_COLOR
                        if self.member.max_mp == 0
                        else DEFAULT_TEXT_COLOR
                    ),
                ),
            ),
            horizontal_navigation=self.read_only or len(self.party) > 1,
            active=self.phase is SpellSelectionPhase.CASTER,
        )
        self.caster_cursor = WindowCursor(
            self.member_window,
            (
                CursorTarget(
                    MEMBER_CURSOR_X,
                    MEMBER_NAME_Y,
                    key=self.member_index,
                ),
            ),
            active=self.phase is SpellSelectionPhase.CASTER,
        )

        spell_texts, targets = self._spell_texts_and_targets()
        self.spell_window = windows.create(*SPELL_WINDOW_GRID, spell_texts)
        self.spell_cursor = WindowCursor(
            self.spell_window,
            targets,
            active=self.phase is SpellSelectionPhase.SPELL,
        )
        first_usable_spell_key = self._first_usable_spell_key(self.member)
        if first_usable_spell_key is not None:
            self.spell_cursor.select_key(first_usable_spell_key)
        self.proficiency_window = windows.create(
            *PROFICIENCY_WINDOW_GRID,
            (),
        )

        self.guide_window = windows.create(
            *GUIDE_WINDOW_GRID,
            self._guide_texts(),
        )
        self.party_panel.set_target_active(self.phase is SpellSelectionPhase.TARGET)
        self.party_panel.refresh_points()
        self._refresh_proficiency_window()
        self._refresh_visible_windows()

    def _refresh_visible_windows(self) -> None:
        proficiency_windows = (
            (self.proficiency_window,)
            if self.phase is SpellSelectionPhase.TARGET
            else ()
        )
        self.windows = (
            self.member_window,
            self.guide_window,
            self.spell_window,
            *proficiency_windows,
            self.party_window,
        )

    @staticmethod
    def _point_text(current: int, maximum: int) -> str:
        return f"{pad(current, 3)}／{pad(maximum, 3)}"

    def _spell_texts_and_targets(
        self,
    ) -> tuple[tuple[WindowText, ...], tuple[CursorTarget, ...]]:
        texts: list[WindowText] = []
        targets: list[CursorTarget] = []
        for row, level in enumerate(SPELL_DISPLAY_LEVELS):
            y = SPELL_FIRST_Y + row * SPELL_ROW_HEIGHT
            for column, spell_type in enumerate(SPELL_TYPE_ORDER):
                spell = self._spells_by_position.get((spell_type, level))
                if spell is None or not spell.is_learned_by(
                    self.member,
                    self.event_spell_keys,
                ):
                    continue
                color = (
                    DEFAULT_TEXT_COLOR
                    if self._is_supported_menu_spell(spell)
                    and self.member.mp >= spell.mp
                    else DISABLED_COLOR
                )
                texts.append(
                    self.localized_texts.create(
                        spell.localized_display_name(self.localizer),
                        SPELL_TEXT_X[column],
                        y,
                        color=color,
                    )
                )
                targets.append(
                    CursorTarget(
                        SPELL_CURSOR_X[column],
                        y,
                        key=spell.key,
                    )
                )
        return tuple(texts), tuple(targets)

    def _guide_texts(self) -> tuple[WindowText, ...]:
        if self.phase is SpellSelectionPhase.CASTER:
            return ()
        spell = self.selected_spell
        if spell is None:
            return ()
        lines = spell.localized_description(self.localizer)
        texts = [
            self.localized_texts.create(line, 2, 2 + index * 3)
            for index, line in enumerate(lines[:2])
        ]
        texts.append(
            self.localized_texts.create(
                self.labels["spell.mp_cost"].replace("%MP%", pad(spell.mp, 2)),
                2,
                8,
            )
        )
        return tuple(texts)

    def _refresh_guide(self) -> None:
        self.guide_window.clear_texts()
        for placement in self._guide_texts():
            self.guide_window.add_text(
                placement.text,
                placement.x,
                placement.y,
                color=placement.color,
                font=placement.font,
                shadow_color=placement.shadow_color,
                baseline_offset=placement.baseline_offset,
                font_spans=placement.font_spans,
            )

    def _displayed_proficiency_total(self) -> int | None:
        spell = self.selected_spell
        if spell is None:
            return None
        kind = SPELL_PROFICIENCY_BY_TYPE.get(spell.type)
        if kind is None:
            return None
        animation = self._proficiency_animation
        if animation is None or animation.growth.kind is not kind:
            proficiency = self.member.proficiency(kind)
            return proficiency.level * 100 + proficiency.progress
        growth = animation.growth
        return displayed_proficiency_total(growth, animation.frame)

    def _refresh_proficiency_window(self) -> None:
        self.proficiency_window.clear_texts()
        spell = self.selected_spell
        total = self._displayed_proficiency_total()
        if spell is None or total is None:
            return
        self.proficiency_window.add_text(
            spell_proficiency_text(
                spell.type,
                total,
                previous_total=self._level_growth_before.get(
                    (self.member.definition.key, SPELL_PROFICIENCY_BY_TYPE[spell.type])
                ),
            ),
            PROFICIENCY_TEXT_X,
            PROFICIENCY_TEXT_Y,
        )

    def _switch_member(self, distance: int) -> None:
        if distance not in (-1, 1):
            raise ValueError("member switch distance must be -1 or 1")
        self.member_index = (self.member_index + distance) % len(self.party)
        self._build_windows()

    def _enter_spell_selection(self) -> None:
        if self.selected_spell is None:
            return
        self.phase = SpellSelectionPhase.SPELL
        self.caster_cursor.active = False
        self.member_window.active = False
        self.spell_cursor.active = True
        self._refresh_guide()

    def _return_to_caster_selection(self) -> None:
        self.phase = SpellSelectionPhase.CASTER
        self.caster_cursor.active = True
        self.member_window.active = True
        self.spell_cursor.active = False
        self._refresh_guide()

    def _enter_target_selection(self) -> None:
        spell = self.selected_spell
        if (
            spell is None
            or not self._is_supported_menu_spell(spell)
            or self.member.mp < spell.mp
        ):
            self._notify_invalid_action()
            return
        if spell.action is SpellAction.FADE:
            self._use_field_fade_spell(spell)
            return
        if spell.action is SpellAction.TELEPORT:
            self._open_field_teleport(spell)
            return
        target_indexes = self._usable_target_indexes(spell)
        if not target_indexes:
            self._notify_invalid_action()
            return
        self.phase = SpellSelectionPhase.TARGET
        self.spell_cursor.active = False
        self.party_panel.set_target_active(True)
        self.party_panel.select_target(target_indexes[0])
        self._refresh_proficiency_window()
        self._refresh_visible_windows()

    def _return_to_spell_selection(self) -> None:
        self.phase = SpellSelectionPhase.SPELL
        self.spell_cursor.active = True
        self.party_panel.set_target_active(False)
        self.party_panel.select_target(0)
        self._refresh_visible_windows()

    def _is_supported_menu_spell(self, spell: Spell) -> bool:
        """Return whether the currently implemented camp effect can use it."""

        if self.read_only:
            return False
        return (
            spell.on_camp
            and not spell.to_enemy
            and spell.action
            in (SpellAction.HEAL, SpellAction.CURE, SpellAction.REVIVE)
        ) or (
            spell.on_camp
            and spell.action is SpellAction.FADE
            and self.on_field_fade is not None
        ) or (
            spell.on_camp
            and spell.action is SpellAction.TELEPORT
            and self.on_field_teleport is not None
        )

    def _can_use_spell_on_target(self, spell: Spell, target: Member) -> bool:
        if spell.action is SpellAction.REVIVE:
            return target.is_dead
        if target.hp <= 0:
            return False
        if spell.action is SpellAction.CURE:
            return target.has_curable_ailment
        if target.hp < target.max_hp:
            return True
        return spell.intensity == 0 and target.has_curable_ailment

    def _usable_target_indexes(self, spell: Spell) -> tuple[int, ...]:
        if (
            not self._is_supported_menu_spell(spell)
            or self.member.mp < spell.mp
        ):
            return ()
        return tuple(
            index
            for index, target in enumerate(self.party)
            if self._can_use_spell_on_target(spell, target)
        )

    def _notify_invalid_action(self) -> None:
        if self.on_invalid_action is not None:
            self.on_invalid_action()

    def _next_target_index(
        self,
        spell: Spell,
        preferred_index: int,
    ) -> int | None:
        usable = frozenset(self._usable_target_indexes(spell))
        if not usable:
            return None
        member_count = len(self.party)
        return next(
            (
                (preferred_index + distance) % member_count
                for distance in range(member_count)
                if (preferred_index + distance) % member_count in usable
            ),
            None,
        )

    def _refresh_after_healing(
        self,
        spell: Spell,
        preferred_target_index: int,
    ) -> None:
        next_target = self._next_target_index(spell, preferred_target_index)
        self.phase = SpellSelectionPhase.TARGET
        self._build_windows()
        self.spell_cursor.select_key(spell.key)
        self._refresh_guide()
        self._refresh_proficiency_window()
        self.party_panel.select_target(
            preferred_target_index if next_target is None else next_target
        )

    def _start_proficiency_animation(
        self,
        growth: MenuSpellProficiencyGrowth,
        spell: Spell,
        preferred_target_index: int | None,
    ) -> None:
        if growth.after_total // 100 > growth.before_total // 100:
            self._level_growth_before[
                (self.member.definition.key, growth.kind)
            ] = growth.before_total
        self._proficiency_animation = _ProficiencyAnimation(
            growth,
            spell,
            preferred_target_index,
        )
        self._build_windows()
        self.spell_cursor.select_key(spell.key)
        if preferred_target_index is not None:
            self.party_panel.select_target(preferred_target_index)
        self._refresh_guide()
        self._refresh_proficiency_window()

    def _update_proficiency_animation(self) -> None:
        animation = self._proficiency_animation
        if animation is None:
            return
        if animation.frame >= PROFICIENCY_ANIMATION_FRAME_COUNT:
            self._proficiency_animation = None
            learned = newly_learned_spells(
                self.member,
                animation.growth.kind,
                animation.growth.before_total // 100,
                animation.growth.after_total // 100,
                self.spells.values(),
                event_spell_keys=self.event_spell_keys,
            )
            if animation.preferred_target_index is None:
                self.phase = SpellSelectionPhase.SPELL
                self._build_windows()
                self.spell_cursor.select_key(animation.spell.key)
                self._refresh_guide()
                self._refresh_proficiency_window()
            else:
                self._refresh_after_healing(
                    animation.spell,
                    animation.preferred_target_index,
                )
            if learned:
                self.spell_learned_popup = SpellLearnedPopup(
                    ((self.member, learned_spell) for learned_spell in learned),
                    settings=self.settings,
                    texts=self.texts,
                    fonts=self.fonts,
                )
            return
        animation.frame += 1
        self._refresh_proficiency_window()
        if (
            animation.frame == PROFICIENCY_ANIMATION_FRAME_COUNT
            and animation.growth.after_total // 100
            > animation.growth.before_total // 100
            and self.on_spell_level_up is not None
        ):
            self.on_spell_level_up()

    def _open_field_teleport(self, spell: Spell) -> bool:
        """Open the shared provisional destination selector for TELEPORT."""

        if (
            spell.action is not SpellAction.TELEPORT
            or not self._is_supported_menu_spell(spell)
            or self.member.mp < spell.mp
            or self.on_field_teleport is None
        ):
            self._notify_invalid_action()
            return False
        self.teleport_menu = TeleportMenuOverlay(
            targets=self.teleport_targets,
            world_map=self.teleport_world_map,
            settings=self.settings,
            fonts=self.fonts,
            alert=_SpellMenuAlert(self._notify_invalid_action),
            on_teleport=self._use_field_teleport,
        )
        return True

    def _use_field_teleport(self, site_id: str) -> bool:
        spell = self.selected_spell
        if (
            spell is None
            or spell.action is not SpellAction.TELEPORT
            or self.member.mp < spell.mp
            or self.on_field_teleport is None
            or not self.on_field_teleport(site_id)
        ):
            return False
        self.member.mp -= spell.mp
        return True

    def _use_field_fade_spell(self, spell: Spell) -> bool:
        """Apply the floor-scoped FADE effect without opening ally targeting."""

        if (
            spell.action is not SpellAction.FADE
            or not self._is_supported_menu_spell(spell)
            or self.member.mp < spell.mp
            or self.on_field_fade is None
            or not self.on_field_fade()
        ):
            self._notify_invalid_action()
            return False
        self.member.mp -= spell.mp
        play_se(HEALING_SE_ID)
        self.phase = SpellSelectionPhase.SPELL
        self._build_windows()
        self.spell_cursor.select_key(spell.key)
        self._refresh_guide()
        self._refresh_proficiency_window()
        return True

    def _use_selected_spell(self) -> bool:
        spell = self.selected_spell
        selected_target = self.member_cursor.selected_key
        if (
            spell is None
            or not isinstance(selected_target, int)
            or not self._is_supported_menu_spell(spell)
            or self.member.mp < spell.mp
        ):
            self._notify_invalid_action()
            return False

        target_indexes = (
            self._usable_target_indexes(spell)
            if spell.to_all
            else (selected_target,)
        )
        if not target_indexes or any(
            index not in self._usable_target_indexes(spell)
            for index in target_indexes
        ):
            self._notify_invalid_action()
            return False

        if spell.action is SpellAction.HEAL:
            ability = member_spell_ability(
                magic=self.member.adjusted_abilities.magic,
                internal_level=self.member.internal_level,
            )
            for index in target_indexes:
                target = self.party[index]
                result = resolve_healing(
                    intensity=spell.intensity,
                    ability=ability,
                    current_hp=target.hp,
                    max_hp=target.max_hp,
                    random_factor=random.random(),
                    boosted=self.party_magic_boosted,
                )
                target.apply_healing(
                    result.amount,
                    cure_ailments=result.cures_ailments,
                )
        elif spell.action is SpellAction.CURE:
            for index in target_indexes:
                self.party[index].cure_ailments()
        else:
            for index in target_indexes:
                self.party[index].revive(spell.intensity, boosted=self.party_magic_boosted)
        self.member.mp -= spell.mp
        play_se(RECOVERY_SPELL_SE_IDS.get(spell.key, HEALING_SE_ID))
        kind = SPELL_PROFICIENCY_BY_TYPE[spell.type]
        growth = apply_menu_spell_proficiency_growth(
            self.member,
            kind,
            party=self.party,
            mp_spent=spell.mp,
            proficiency_level_limit=self.proficiency_level_limit,
        )
        if growth.applied_amount > 0:
            self._start_proficiency_animation(growth, spell, selected_target)
        else:
            self._refresh_after_healing(spell, selected_target)
        return True

    def update(self, input_state: InputState) -> bool:
        """Update selection and report whether the menu should be restored."""

        if self.spell_learned_popup is not None:
            if self.spell_learned_popup.update(input_state):
                self.spell_learned_popup = None
            return False

        if self.teleport_menu is not None:
            if self.teleport_menu.update(input_state):
                self.teleport_menu = None
            return False

        if self._proficiency_animation is not None:
            self._update_proficiency_animation()
            return False

        if self.phase is SpellSelectionPhase.CASTER:
            self.caster_cursor.update()
            if input_state.cancel.triggered:
                return True
            if not self.read_only:
                if input_state.previous_page.triggered:
                    self._switch_member(-1)
                    return False
                if input_state.next_page.triggered:
                    self._switch_member(1)
                    return False
                if input_state.navigation is not None:
                    if input_state.navigation.dx < 0:
                        self._switch_member(-1)
                    elif input_state.navigation.dx > 0:
                        self._switch_member(1)
                    return False
            if input_state.confirm.triggered:
                self._enter_spell_selection()
            return False

        if self.phase is SpellSelectionPhase.SPELL:
            if input_state.cancel.triggered:
                self._return_to_caster_selection()
                return False
            if input_state.confirm.triggered:
                if not self.read_only:
                    self._enter_target_selection()
                return False
            if self.spell_cursor.update(input_state.navigation):
                self._refresh_guide()
            return False

        if input_state.cancel.triggered:
            self._return_to_spell_selection()
            return False
        self.party_panel.update_target_cursor(input_state.navigation)
        if input_state.confirm.triggered:
            self._use_selected_spell()
        return False

    def draw(self) -> None:
        for window in self.windows:
            window.draw()

        face_position = self.member.face_position
        pyxel.blt(
            MEMBER_FACE_X,
            MEMBER_FACE_Y,
            self.faces,
            face_position.x,
            face_position.y,
            FACE_SIZE,
            FACE_SIZE,
            TRANSPARENT_INDEX,
        )
        self.party_panel.draw_faces(self.dimmed_member_indexes)
        self.caster_cursor.draw()
        if self.phase in (
            SpellSelectionPhase.SPELL,
            SpellSelectionPhase.TARGET,
        ):
            self.spell_cursor.draw()
        if self.phase is SpellSelectionPhase.TARGET:
            self.member_cursor.draw()
        if self.teleport_menu is not None:
            self.teleport_menu.draw()
        if self.spell_learned_popup is not None:
            self.spell_learned_popup.draw()


__all__ = [
    "SpellMenuDataError",
    "SpellMenuOverlay",
    "SpellSelectionPhase",
    "HEALING_SE_ID",
    "PROFICIENCY_ANIMATION_FRAME_COUNT",
    "PROFICIENCY_TEXT_X",
    "PROFICIENCY_TEXT_Y",
    "PROFICIENCY_WINDOW_GRID",
]
