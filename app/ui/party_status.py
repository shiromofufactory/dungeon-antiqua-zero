"""Shared compact party status panel for menu overlays."""

from __future__ import annotations

from collections.abc import Iterable

import pyxel

from localization import Localizer
from member import Ability, BATTLE_PARTY_MEMBER_COUNT, Member
from rendering import DIMMED_PALETTE, MONOCHROME_PALETTE, PaletteShifter
from resources import TRANSPARENT_INDEX
from text_catalog import TextCatalog
from ui import (
    CursorTarget,
    LocalizedWindowTextFactory,
    WindowCursor,
    WindowFactory,
    pad,
)
from ui.tagged_text import ICON_BANK, ICON_COLKEY, ICON_SIZE, TEXT_ICONS
from ui.window import NavigationDirection

PARTY_WINDOW_GRID = (0, 44, 64, 16)
PARTY_COLUMN_WIDTH = 12
PARTY_FACE_X = 16
PARTY_FACE_Y = PARTY_WINDOW_GRID[1] * 4 + 4
PARTY_TEXT_X = 3
PARTY_HP_Y = 9
PARTY_MAX_HP_Y = 12
PARTY_CURSOR_Y = 1
PARTY_FACE_SIZE = 32
PARTY_AILMENT_ICON_X = PARTY_FACE_X + PARTY_FACE_SIZE
PARTY_AILMENT_ICON_Y = PARTY_FACE_Y


def draw_member_face_at(
    member: Member,
    *,
    x: int,
    y: int,
    faces: object,
    palette_shifter: PaletteShifter | None = None,
    dimmed: bool = False,
    ailment_origin: tuple[int, int] | None = None,
) -> None:
    """Draw one face and the same poison/paralysis markers in any panel."""

    position = member.face_position

    def draw_face() -> None:
        pyxel.blt(
            x, y, faces, position.x, position.y,
            PARTY_FACE_SIZE, PARTY_FACE_SIZE, TRANSPARENT_INDEX,
        )

    if member.is_dead and palette_shifter is not None:
        with palette_shifter.shifted(MONOCHROME_PALETTE):
            draw_face()
    elif dimmed and palette_shifter is not None:
        with palette_shifter.shifted(DIMMED_PALETTE):
            draw_face()
    else:
        draw_face()
    icon_x, icon_y = ailment_origin or (x + PARTY_FACE_SIZE, y)
    for active, tag in (
        (member.poisoned, "%POISON%"),
        (member.paralyzed, "%PARALIZE%"),
    ):
        if active:
            icon = TEXT_ICONS[tag]
            pyxel.blt(
                icon_x, icon_y, ICON_BANK, icon.u, icon.v,
                ICON_SIZE, ICON_SIZE, ICON_COLKEY,
            )
            icon_x += ICON_SIZE


class PartyStatusPanel:
    """Own the window, faces, and optional target cursor shared by child menus."""

    def __init__(
        self,
        *,
        party: tuple[Member, ...],
        localizer: Localizer,
        texts: TextCatalog,
        text_factory: LocalizedWindowTextFactory,
        faces: object,
        palette_shifter: PaletteShifter | None = None,
        cursor_active: bool = False,
        show_mp: bool = False,
    ) -> None:
        if not party:
            raise ValueError("party must contain at least one member")
        self.party = party
        self.faces = faces
        self.palette_shifter = palette_shifter
        self._localizer = localizer
        self._texts = texts
        self._scroll_offset = 0
        windows = WindowFactory(text_factory.font, text_style=text_factory.apply)
        self.window = windows.create(
            *PARTY_WINDOW_GRID,
            horizontal_navigation=len(party) > BATTLE_PARTY_MEMBER_COUNT,
            active=cursor_active,
        )
        self.cursor = self._visible_cursor()
        self.refresh_points(show_mp=show_mp)

    @property
    def visible_party(self) -> tuple[Member, ...]:
        return self.party[
            self._scroll_offset : self._scroll_offset + BATTLE_PARTY_MEMBER_COUNT
        ]

    def _visible_cursor(self) -> WindowCursor:
        return WindowCursor(
            self.window,
            tuple(
                CursorTarget(
                    PARTY_TEXT_X + index * PARTY_COLUMN_WIDTH,
                    PARTY_CURSOR_Y,
                    key=self._scroll_offset + index,
                )
                for index in range(len(self.visible_party))
            ),
            active=self.window.active,
        )

    def set_target_active(self, active: bool) -> None:
        self.window.active = active
        self.cursor.active = active

    def select_target(self, index: int) -> None:
        """Scroll just far enough to reveal the selected party position."""

        if not 0 <= index < len(self.party):
            raise ValueError("target index is outside the party")
        offset = max(
            index - BATTLE_PARTY_MEMBER_COUNT + 1,
            min(self._scroll_offset, index),
        )
        if offset != self._scroll_offset:
            self._scroll_offset = offset
            self.cursor = self._visible_cursor()
            self.refresh_points(show_mp=self.show_mp, ability=self.ability)
        self.cursor.select_key(index)

    def update_target_cursor(self, navigation: NavigationDirection | None) -> None:
        if self.cursor.active and navigation is not None and navigation.dx:
            index = (self.cursor.selected_key + navigation.dx) % len(self.party)
            self.select_target(index)
        self.cursor.update()

    def refresh_points(
        self, *, show_mp: bool = False, ability: Ability | None = None
    ) -> None:
        if not isinstance(show_mp, bool):
            raise TypeError("show_mp must be a boolean")
        self.show_mp = show_mp
        self.ability = ability
        if ability is not None:
            label_key = f"status.{ability.value}"
        else:
            label_key = "menu.member.mp" if show_mp else "menu.member.hp"
        label = self._texts.text(label_key, self._localizer)
        if not label:
            raise ValueError(f"{label_key} must not be empty")
        self.window.clear_texts()
        for index, member in enumerate(self.visible_party):
            x = PARTY_TEXT_X + index * PARTY_COLUMN_WIDTH
            if ability is not None:
                value = getattr(member.permanent_abilities, ability.value)
                self.window.add_text(label, x, PARTY_HP_Y)
                self.window.add_text(pad(value, 5), x, PARTY_MAX_HP_Y)
                continue
            current, maximum = (
                (member.mp, member.max_mp) if show_mp else (member.hp, member.max_hp)
            )
            self.window.add_text(f"{label}{pad(current, 3)}", x, PARTY_HP_Y)
            self.window.add_text(
                f"／{pad(maximum, 3)}", x + 2, PARTY_MAX_HP_Y
            )

    def draw_faces(self, dimmed_member_indexes: Iterable[int] = ()) -> None:
        """Draw faces with death taking priority over optional dimming."""

        try:
            dimmed = frozenset(dimmed_member_indexes)
        except TypeError as error:
            raise TypeError("dimmed member indexes must be iterable") from error
        if any(
            isinstance(index, bool)
            or not isinstance(index, int)
            or not 0 <= index < len(self.party)
            for index in dimmed
        ):
            raise ValueError("dimmed member index is outside the party")

        for index, member in enumerate(self.visible_party):
            draw_member_face_at(
                member,
                x=PARTY_FACE_X + index * PARTY_COLUMN_WIDTH * 4,
                y=PARTY_FACE_Y,
                faces=self.faces,
                palette_shifter=self.palette_shifter,
                dimmed=self._scroll_offset + index in dimmed,
            )

__all__ = [
    "PARTY_COLUMN_WIDTH",
    "PARTY_CURSOR_Y",
    "PARTY_AILMENT_ICON_X",
    "PARTY_AILMENT_ICON_Y",
    "PARTY_FACE_SIZE",
    "PARTY_FACE_X",
    "PARTY_FACE_Y",
    "PARTY_HP_Y",
    "PARTY_MAX_HP_Y",
    "PARTY_TEXT_X",
    "PARTY_WINDOW_GRID",
    "PartyStatusPanel",
    "draw_member_face_at",
]
