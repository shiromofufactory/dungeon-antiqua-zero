"""Render the six-member battle result and its 30-frame growth animation."""

from __future__ import annotations

from collections.abc import Collection
from contextlib import nullcontext
from dataclasses import replace
from types import MappingProxyType

import pyxel

from input import InputAction, InputDevice, InputState
from localization import LocalizedText, Localizer, ascii_to_fullwidth
from member import Ability, EquipmentSlot, Member, ProficiencyKind
from resources import FontResources, TRANSPARENT_INDEX, play_se
from rendering.palette import MONOCHROME_PALETTE, PaletteShifter
from rendering.victory_pose import VICTORY_MOTION_LIMIT, victory_sprite_source_x
from spell import Spell
from state import Language, Settings
from text_catalog import TextCatalog
from systems.battle_progression import (
    BattleGrowthResult,
    MemberGrowthSnapshot,
    ProficiencySnapshot,
)

from .colors import NEGATIVE_COLOR, POSITIVE_COLOR
from .input_icons import input_icon_tag
from .localized_text import LocalizedWindowTextFactory
from .spell_learned import SpellLearnedPopup, newly_learned_spells
from .tagged_text import tagged_text_width
from .text_format import pad
from .window import TEXT_GRID_X, Window, WindowFactory

RESULT_ANIMATION_FRAME_COUNT = 30
RESULT_WAIT_FRAME_COUNT = 12
RESULT_INCREMENT_SE_ID = "result_increment"
RESULT_WINDOW_COLUMNS = 2
RESULT_WINDOW_GRID_WIDTH = 32
RESULT_WINDOW_GRID_HEIGHT = 20
RESULT_CHARACTER_GRID_X = 2
RESULT_CHARACTER_GRID_Y = 2
RESULT_CHARACTER_SPRITE_WIDTH = 16
RESULT_CHARACTER_SPRITE_HEIGHT = 32
RESULT_MULTIPLIER_GRID_Y = 9
RESULT_AILMENT_SPRITE_SOURCE_X = 16 * 6
RESULT_TEXT_GRID_X = 8
RESULT_NAME_GRID_Y = 2
RESULT_CONDITION_RIGHT_MARGIN = 4
RESULT_HP_GRID_Y = 5
# The maximum HP field follows seven 8px glyphs in the HP line.
RESULT_MAX_HP_GRID_X = RESULT_TEXT_GRID_X + 14
RESULT_MP_GRID_Y = 8
RESULT_ABILITY_GRID_Y = 10
RESULT_ABILITY_GRID_X = 7
RESULT_ABILITY_COLUMN_WIDTH = 8
RESULT_ABILITY_POINTS_BLINK_FRAMES = 30
RESULT_WEAPON_GRID_Y = 13
RESULT_SPELL_GRID_Y = 16
# A 40px proficiency entry and an 8px space precede the second slot.
RESULT_SECOND_PROFICIENCY_GRID_X = RESULT_TEXT_GRID_X + 12
RESULT_TOGGLE_GUIDE_GRID = (32, 56, 32, 4)
RESULT_TOGGLE_GUIDE_RIGHT_MARGIN = 8
WEAPON_HAND_ORDER = (EquipmentSlot.LEFT, EquipmentSlot.RIGHT)
SPELL_PROFICIENCY_ORDER = (
    ProficiencyKind.MYSTIC,
    ProficiencyKind.SACRED,
    ProficiencyKind.NETHER,
)


def result_window_grid(member_index: int) -> tuple[int, int, int, int]:
    if isinstance(member_index, bool) or not isinstance(member_index, int):
        raise TypeError("member_index must be an integer")
    if not 0 <= member_index < 6:
        raise ValueError("member_index must identify a result member")
    return (
        member_index % RESULT_WINDOW_COLUMNS * RESULT_WINDOW_GRID_WIDTH,
        member_index // RESULT_WINDOW_COLUMNS * RESULT_WINDOW_GRID_HEIGHT,
        RESULT_WINDOW_GRID_WIDTH,
        RESULT_WINDOW_GRID_HEIGHT,
    )


def member_battle_sprite_region(
    member: Member, *, victory_frame: int | None = None,
) -> tuple[int, int, int, int]:
    if member.is_dead:
        source_x = 0
    elif member.paralyzed:
        source_x = RESULT_AILMENT_SPRITE_SOURCE_X
    elif victory_frame is not None:
        source_x = victory_sprite_source_x(victory_frame)
    elif member.poisoned:
        source_x = RESULT_AILMENT_SPRITE_SOURCE_X
    else:
        source_x = 0
    return (
        source_x,
        member.definition.battle_sprite * RESULT_CHARACTER_SPRITE_HEIGHT,
        RESULT_CHARACTER_SPRITE_WIDTH,
        RESULT_CHARACTER_SPRITE_HEIGHT,
    )


def _interpolate(start: int, end: int, frame: int) -> int:
    return start + (end - start) * frame // RESULT_ANIMATION_FRAME_COUNT


def _proficiency_display(total: int) -> str:
    level, progress = divmod(total, 100)
    return f"{pad(level, 1, fill='0')}－{pad(progress, 2, fill='0')}"


def _weapon_kind(member: Member, slot: EquipmentSlot) -> ProficiencyKind | None:
    weapon = member.equipment.weapon_at(slot)
    if weapon is None:
        return None
    try:
        return ProficiencyKind[weapon.subtype]
    except KeyError as error:
        raise ValueError(f"unsupported weapon proficiency: {weapon.subtype}") from error


def _equipped_weapon_kinds(member: Member) -> tuple[ProficiencyKind, ...]:
    kinds = tuple(
        kind
        for slot in WEAPON_HAND_ORDER
        if (kind := _weapon_kind(member, slot)) is not None
    )
    if member.equipment.shield is not None:
        return (*kinds, ProficiencyKind.SHIELD)
    return kinds


def _available_spell_kinds(member: Member) -> tuple[ProficiencyKind, ...]:
    return tuple(
        kind for kind in SPELL_PROFICIENCY_ORDER
        if member.proficiency(kind).max_level > 0
    )


class BattleResultOverlay:
    """Own result windows, interpolation, and the proficiency display mode."""

    def __init__(
        self,
        *,
        party: tuple[Member, ...],
        growth: BattleGrowthResult,
        settings: Settings,
        fonts: FontResources,
        character_sprites: object,
        palette_shifter: PaletteShifter,
        spells: tuple[Spell, ...] = (),
        event_spell_keys: Collection[str] = (),
        texts: TextCatalog | None = None,
        growth_member_keys: set[str] | None = None,
        input_device: InputDevice = InputDevice.KEYBOARD,
    ) -> None:
        if not party or len(party) > 6:
            raise ValueError("result party must contain from 1 to 6 members")
        if len(growth.before) != len(party) or len(growth.after) != len(party):
            raise ValueError("growth snapshots must match the result party")
        self.party = party
        self.growth = growth
        self.character_sprites = character_sprites
        self.palette_shifter = palette_shifter
        self.frame = 0
        self.wait_frame = 0
        self.victory_motion_frame = 0
        self.ability_points_blink_frame = 0
        self.show_proficiency_gains = False
        self.celebrating_members = tuple(
            (growth_member_keys is None or member.definition.key in growth_member_keys)
            and (
                new.internal_level > old.internal_level
                or new.max_hp > old.max_hp
                or new.max_mp > old.max_mp
                or new.ability_bonuses != old.ability_bonuses
                or any(
                    new.proficiencies[kind].level > old.proficiencies[kind].level
                    for kind in ProficiencyKind
                )
            )
            for member, old, new in zip(party, growth.before, growth.after)
        )
        self.localizer = Localizer(settings.language)
        self.texts = texts
        self.localized_texts = LocalizedWindowTextFactory.from_language(
            fonts,
            settings.language,
        )
        self.fonts = fonts
        windows = WindowFactory(fonts.font_for(Language.JAPANESE))
        self.windows: tuple[Window, ...] = tuple(
            windows.create(*result_window_grid(index), ())
            for index in range(len(party))
        )
        self._toggle_guide_template = (
            texts.text("battle.result.toggle_guide", self.localizer)
            if texts is not None and len(party) < 6
            else ""
        )
        self._toggle_guide_device: InputDevice | None = None
        self.toggle_guide_window: Window | None = None
        self.set_input_device(input_device)
        self._refresh()
        learned = tuple(
            (member, spell)
            for index, member in enumerate(party)
            for kind in SPELL_PROFICIENCY_ORDER
            for spell in newly_learned_spells(
                member,
                kind,
                growth.before[index].proficiencies[kind].level,
                growth.after[index].proficiencies[kind].level,
                spells,
                event_spell_keys=event_spell_keys,
            )
        )
        self.spell_learned_popup = (
            SpellLearnedPopup(learned, settings=settings, texts=texts, fonts=fonts)
            if learned and texts is not None
            else None
        )

    @property
    def animation_complete(self) -> bool:
        return self.frame >= RESULT_ANIMATION_FRAME_COUNT

    def set_input_device(self, device: InputDevice) -> None:
        """Refresh the guide for the current device, including during fades."""

        if not self._toggle_guide_template or self._toggle_guide_device is device:
            return
        label = self._toggle_guide_template.replace(
            "%CANCEL%", input_icon_tag(InputAction.CANCEL, device),
        )
        placement = self.localized_texts.create(label, 0, 0)
        width = tagged_text_width(
            placement.text, placement.font, font_spans=placement.font_spans,
        )
        left = (
            RESULT_TOGGLE_GUIDE_GRID[2] * TEXT_GRID_X
            - RESULT_TOGGLE_GUIDE_RIGHT_MARGIN - width
        )
        x, pixel_offset_x = divmod(left, TEXT_GRID_X)
        self.toggle_guide_window = WindowFactory(self.localized_texts.font).create(
            *RESULT_TOGGLE_GUIDE_GRID,
            (replace(placement, x=x, pixel_offset_x=pixel_offset_x),),
            transparent=True,
        )
        self._toggle_guide_device = device

    def update(self, input_state: InputState) -> bool:
        """Advance numbers and return true on a new confirm after completion."""

        if not isinstance(input_state, InputState):
            raise TypeError("input_state must be an InputState")
        self.set_input_device(input_state.device)
        if self.wait_frame < RESULT_WAIT_FRAME_COUNT:
            self.wait_frame += 1
            return False
        if not self.animation_complete:
            before = tuple(
                self._displayed_numbers(index) for index in range(len(self.party))
            )
            self.frame += 1
            self._refresh()
            after = tuple(
                self._displayed_numbers(index) for index in range(len(self.party))
            )
            if after != before:
                play_se(RESULT_INCREMENT_SE_ID)
            return False
        self.victory_motion_frame = min(
            self.victory_motion_frame + 1, VICTORY_MOTION_LIMIT
        )
        if self.growth.ability_point_kinds:
            self.ability_points_blink_frame = (
                self.ability_points_blink_frame + 1
            ) % (2 * RESULT_ABILITY_POINTS_BLINK_FRAMES)
            if (
                self.ability_points_blink_frame % RESULT_ABILITY_POINTS_BLINK_FRAMES == 0
                and not self.show_proficiency_gains
            ):
                self._refresh()
        if self.spell_learned_popup is not None:
            if self.spell_learned_popup.update(input_state):
                self.spell_learned_popup = None
            return False
        if input_state.confirm.triggered:
            return True
        if input_state.cancel.triggered:
            self.show_proficiency_gains = not self.show_proficiency_gains
            self._refresh()
        return False

    def _displayed_numbers(self, index: int) -> tuple[int, ...]:
        snapshot = self._snapshot(index)
        member = self.party[index]
        proficiency_kinds = (
            *_equipped_weapon_kinds(member),
            *_available_spell_kinds(member),
        )
        return (
            snapshot.hp,
            snapshot.max_hp,
            snapshot.mp,
            snapshot.max_mp,
            *(getattr(snapshot.ability_bonuses, ability.value) for ability in Ability),
            *(snapshot.proficiencies[kind].total for kind in proficiency_kinds),
        )

    def _snapshot(self, index: int) -> MemberGrowthSnapshot:
        before = self.growth.before[index]
        after = self.growth.after[index]
        proficiencies = {
            kind: _interpolated_proficiency(
                old,
                after.proficiencies[kind],
                self.frame,
            )
            for kind, old in before.proficiencies.items()
        }
        return MemberGrowthSnapshot(
            internal_level=_interpolate(
                before.internal_level, after.internal_level, self.frame
            ),
            hp=_interpolate(before.hp, after.hp, self.frame),
            max_hp=_interpolate(before.max_hp, after.max_hp, self.frame),
            mp=_interpolate(before.mp, after.mp, self.frame),
            max_mp=_interpolate(before.max_mp, after.max_mp, self.frame),
            proficiencies=MappingProxyType(proficiencies),
            ability_bonuses=after.ability_bonuses if self.animation_complete else before.ability_bonuses,
        )

    def _refresh(self) -> None:
        for index, (window, member) in enumerate(zip(self.windows, self.party)):
            before = self.growth.before[index]
            current = self._snapshot(index)
            has_ability_growth = before.ability_bonuses != self.growth.after[index].ability_bonuses
            heading_offset = 1 if has_ability_growth else 0
            window.clear_texts()
            self._add_member_heading(window, member, RESULT_NAME_GRID_Y - heading_offset)
            multiplier = member.proficiency_gain_multiplier
            if multiplier > 1:
                window.add_text(
                    ascii_to_fullwidth(f"x{multiplier}"),
                    RESULT_CHARACTER_GRID_X,
                    RESULT_MULTIPLIER_GRID_Y,
                    baseline_offset=1,  # Keep the glyphs clear of the sprite's bottom row.
                )
            hp_max = pad(current.max_hp, 3)
            if current.max_hp > before.max_hp:
                hp_max = f"%COL_POSITIVE%{hp_max}%COL_END%"
            mp_max = pad(current.max_mp, 3)
            if current.max_mp > before.max_mp:
                mp_max = f"%COL_POSITIVE%{mp_max}%COL_END%"
            window.add_text(
                f"ＨＰ　{pad(current.hp, 3)}／{hp_max}",
                RESULT_TEXT_GRID_X,
                RESULT_HP_GRID_Y - heading_offset,
            )
            window.add_text(
                f"ＭＰ　{pad(current.mp, 3)}／{mp_max}",
                RESULT_TEXT_GRID_X,
                RESULT_MP_GRID_Y - heading_offset,
            )
            if has_ability_growth and self.animation_complete:
                self._add_ability_increases(window, before, current)
            weapon_kinds = _equipped_weapon_kinds(member)
            point_kinds = self.growth.ability_point_kinds.get(member.definition.key, frozenset())
            if self.show_proficiency_gains or point_kinds:
                # Weapons that broke during the battle can also contribute to growth.
                weapon_kinds += tuple(
                    kind for kind in ProficiencyKind
                    if kind not in SPELL_PROFICIENCY_ORDER
                    and kind not in weapon_kinds
                    and (
                        current.proficiencies[kind].total > before.proficiencies[kind].total
                        if self.show_proficiency_gains
                        else kind in point_kinds
                    )
                )
            highlighted_kinds = (
                point_kinds
                if self.animation_complete
                and self.ability_points_blink_frame < RESULT_ABILITY_POINTS_BLINK_FRAMES
                else frozenset()
            )
            spell_kinds = _available_spell_kinds(member)
            upper_kinds = weapon_kinds
            upper_x = RESULT_TEXT_GRID_X
            if len(spell_kinds) == 3 and len(weapon_kinds) < 2:
                upper_kinds += spell_kinds[:1]
                spell_kinds = spell_kinds[1:]
                if not weapon_kinds:
                    upper_x = RESULT_SECOND_PROFICIENCY_GRID_X
            self._add_proficiency_line(
                window, index, current, upper_kinds, RESULT_WEAPON_GRID_Y, x=upper_x,
                highlighted_kinds=highlighted_kinds,
            )
            self._add_proficiency_line(
                window, index, current, spell_kinds, RESULT_SPELL_GRID_Y,
                highlighted_kinds=highlighted_kinds,
            )

    def _add_ability_increases(
        self, window: Window, before: MemberGrowthSnapshot, current: MemberGrowthSnapshot,
    ) -> None:
        x = RESULT_ABILITY_GRID_X
        for ability in Ability:
            gain = (
                getattr(current.ability_bonuses, ability.value)
                - getattr(before.ability_bonuses, ability.value)
            )
            if not gain:
                continue
            label = ability.name[:3]
            if self.texts is not None:
                label = self.texts.text(f"battle.result.{ability.value}", self.localizer, default=label)
            signed_gain = f"+{gain}"
            if self.localizer.language is Language.JAPANESE:
                signed_gain = ascii_to_fullwidth(signed_gain)
            placement = self.localized_texts.create(
                f"{label}{signed_gain}", x, RESULT_ABILITY_GRID_Y, color=POSITIVE_COLOR,
            )
            window.add_text(
                placement.text, placement.x, placement.y, color=placement.color,
                font=placement.font, baseline_offset=placement.baseline_offset,
                font_spans=placement.font_spans,
            )
            x += RESULT_ABILITY_COLUMN_WIDTH

    def _add_member_heading(self, window: Window, member: Member, y: int) -> None:
        name = member.definition.localized_name(self.localizer)
        condition = "" if self.texts is None else member.status(self.localizer, self.texts)
        if condition:
            condition_width = self.localized_texts.text_width(condition)
            condition_x = min(
                RESULT_MAX_HP_GRID_X,
                (window.pixel_width - RESULT_CONDITION_RIGHT_MARGIN - condition_width)
                // TEXT_GRID_X,
            )
            max_name_width = (condition_x - RESULT_TEXT_GRID_X - 1) * TEXT_GRID_X
            if self.localized_texts.text_width(name) > max_name_width:
                prefers_wide_font = isinstance(name, LocalizedText) and name.prefers_wide_font
                for end in range(len(name) - 1, -1, -1):
                    shortened = LocalizedText(
                        f"{name[:end]}…", prefers_wide_font=prefers_wide_font,
                    )
                    if self.localized_texts.text_width(shortened) <= max_name_width:
                        name = shortened
                        break
        placement = self.localized_texts.create(
            name, RESULT_TEXT_GRID_X, y,
        )
        window.add_text(
            placement.text, placement.x, placement.y,
            font=placement.font, baseline_offset=placement.baseline_offset,
            font_spans=placement.font_spans,
        )
        if condition:
            placement = self.localized_texts.create(
                condition, condition_x, y, color=NEGATIVE_COLOR,
            )
            window.add_text(
                placement.text, placement.x, placement.y, color=placement.color,
                font=placement.font, baseline_offset=placement.baseline_offset,
                font_spans=placement.font_spans,
            )

    def _add_proficiency_line(
        self,
        window: Window,
        member_index: int,
        current: MemberGrowthSnapshot,
        kinds: tuple[ProficiencyKind, ...],
        y: int,
        *,
        x: int = RESULT_TEXT_GRID_X,
        highlighted_kinds: frozenset[ProficiencyKind],
    ) -> None:
        if not kinds:
            return
        before = self.growth.before[member_index]
        after = self.growth.after[member_index]
        displays: list[str] = []
        for kind in kinds:
            old = before.proficiencies[kind]
            new = after.proficiencies[kind]
            if self.show_proficiency_gains:
                gain = new.total - old.total
                signed_gain = f"+{gain}" if gain > 0 else "-"
                displays.append(f"%{kind.name}%{pad(signed_gain, 4)}")
                continue
            icon = f"%{kind.name}%"
            value = _proficiency_display(current.proficiencies[kind].total)
            if new.level > old.level:
                displays.append(f"%COL_POSITIVE%{icon}{value}%COL_END%")
            elif kind in highlighted_kinds:
                displays.append(f"{icon}%COL_POSITIVE%{value}%COL_END%")
            else:
                displays.append(f"{icon}{value}")
        if len(kinds) > 2:
            # Three 32px entries need the space up to the 4px right frame.
            window.add_text(
                "".join(displays), RESULT_TEXT_GRID_X - 1, y,
                font=self.fonts.font_for(Language.ENGLISH),
                baseline_offset=self.fonts.baseline_offset_for(Language.ENGLISH),
            )
        else:
            window.add_text("　".join(displays), x, y)

    def draw(self) -> None:
        pyxel.cls(0)
        for window in self.windows:
            window.draw()
        for index, member in enumerate(self.party):
            source = member_battle_sprite_region(
                member,
                victory_frame=(
                    self.victory_motion_frame
                    if self.animation_complete and self.celebrating_members[index]
                    else None
                ),
            )
            window_x, window_y, _width, _height = result_window_grid(index)
            palette = (
                self.palette_shifter.shifted(MONOCHROME_PALETTE)
                if member.is_dead else nullcontext()
            )
            with palette:
                pyxel.blt(
                    (window_x + RESULT_CHARACTER_GRID_X) * 4,
                    (window_y + RESULT_CHARACTER_GRID_Y) * 4,
                    self.character_sprites,
                    *source,
                    TRANSPARENT_INDEX,
                )
        if self.toggle_guide_window is not None:
            self.toggle_guide_window.draw()
        if self.animation_complete and self.spell_learned_popup is not None:
            self.spell_learned_popup.draw()


def _interpolated_proficiency(
    old: ProficiencySnapshot,
    new: ProficiencySnapshot,
    frame: int,
) -> ProficiencySnapshot:
    total = _interpolate(old.total, new.total, frame)
    return ProficiencySnapshot(*divmod(total, 100))


__all__ = [
    "BattleResultOverlay",
    "RESULT_AILMENT_SPRITE_SOURCE_X",
    "RESULT_ANIMATION_FRAME_COUNT",
    "RESULT_INCREMENT_SE_ID",
    "RESULT_CHARACTER_GRID_X",
    "RESULT_CHARACTER_GRID_Y",
    "RESULT_CHARACTER_SPRITE_HEIGHT",
    "RESULT_CHARACTER_SPRITE_WIDTH",
    "RESULT_HP_GRID_Y",
    "RESULT_MP_GRID_Y",
    "RESULT_NAME_GRID_Y",
    "RESULT_SPELL_GRID_Y",
    "RESULT_TEXT_GRID_X",
    "RESULT_WEAPON_GRID_Y",
    "RESULT_WAIT_FRAME_COUNT",
    "RESULT_WINDOW_COLUMNS",
    "RESULT_WINDOW_GRID_HEIGHT",
    "RESULT_WINDOW_GRID_WIDTH",
    "member_battle_sprite_region",
    "result_window_grid",
]
