"""World map and two-column destination picker shared by walking and teleport."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import pyxel

from input import Direction
from resources import FontResources, FontRole
from state import Language
from .debug_text import DEBUG_TEXT
from .localized_text import LocalizedWindowTextFactory
from .window import CursorTarget, DEFAULT_TEXT_COLOR, WindowFactory

WORLD_MAP_IMAGE_ID = "background/worldmap"
PLAYTHROUGH_WINDOW_GRID = (0, 36, 64, 24)
CURRENT_COLOR = 17
CURRENT_BLINK_FRAMES = 30
CURRENT_MOVE_FRAMES = 12
COLUMN_CHARACTERS = 9
PLAYTHROUGH_ROW_STEP = 4
LIST_HEADING_Y = 2
LIST_TOP = PLAYTHROUGH_WINDOW_GRID[1] + LIST_HEADING_Y + PLAYTHROUGH_ROW_STEP
LIST_BOTTOM = 59


@dataclass(frozen=True)
class WorldMapPosition:
    image: pyxel.Image
    point: tuple[int, int] | None


@dataclass(frozen=True)
class MapChoice:
    key: object
    name: str
    point: tuple[int, int] | None
    current: bool = False


@dataclass(frozen=True)
class ListChoice:
    key: object
    name: str
    color: int = DEFAULT_TEXT_COLOR
    enabled: bool = True


class DestinationList:
    """Two columns below the fixed heading of a playthrough window."""

    def __init__(self, fonts: FontResources) -> None:
        self.texts = LocalizedWindowTextFactory.from_language(fonts, Language.JAPANESE, role=FontRole.LARGE)
        self.windows = WindowFactory(self.texts.font)

    def _heading_window(self, name: str):
        heading = self.texts.create(name, 4, LIST_HEADING_Y)
        return self.windows.create(*PLAYTHROUGH_WINDOW_GRID, (heading,))

    def _set_rows(self, rows: Sequence[Sequence[ListChoice]], *, selected: object | None = None,
                  empty: str = DEBUG_TEXT.playthrough_empty) -> None:
        placements = []
        targets = []
        row_heights = [
            3 * max((len(choice.name) + COLUMN_CHARACTERS - 1) // COLUMN_CHARACTERS for choice in row)
            for row in rows
        ]
        # Tighten row spacing before scrolling lists with multi-line names.
        gap = int(sum(row_heights) + len(rows) - 1 <= LIST_BOTTOM - LIST_TOP)
        self.row_ends = []
        self.target_cells = []
        y = 0
        for row_index, (row, height) in enumerate(zip(rows, row_heights)):
            for column, choice in enumerate(row):
                x = 5 + 31 * column
                self.target_cells.append((row_index, column))
                targets.append(CursorTarget(x - 2, y, key=choice.key, selectable=choice.enabled))
                for i in range(0, len(choice.name), COLUMN_CHARACTERS):
                    placements.append(self.texts.create(choice.name[i:i + COLUMN_CHARACTERS], x,
                                                        y + 3 * (i // COLUMN_CHARACTERS), color=choice.color))
            self.row_ends.append(y + height)
            y += height + gap
        if not rows:
            placements.append(self.texts.create(empty, 4, 0))
        self.list_window = self.windows.create(0, LIST_TOP, 64, max(4, y), placements, transparent=True)
        self.cursor = self.list_window.set_cursor(targets)
        if selected is not None:
            self.cursor.select_key(selected)
        self._show_selected_row()

    def _show_selected_row(self) -> None:
        index = self.cursor.selected_index
        if index is not None:
            row, _ = self.target_cells[index]
            self.list_window.y = max(LIST_TOP - self.cursor.selected_target.y,
                                     min(self.list_window.y, LIST_BOTTOM - self.row_ends[row]))

    def navigate(self, navigation: Direction | None) -> None:
        if self.list_window.update(navigation):
            self._show_selected_row()

    def draw_list(self) -> None:
        pyxel.clip(4, LIST_TOP * 4, 248, (LIST_BOTTOM - LIST_TOP) * 4)
        try:
            self.list_window.draw()
        finally:
            pyxel.clip()


class DestinationMap(DestinationList):
    def __init__(self, fonts: FontResources, map_image: pyxel.Image) -> None:
        super().__init__(fonts)
        self.map_image = map_image
        self.window = self._heading_window(DEBUG_TEXT.destination_prompt)
        self.current_point: tuple[int, int] | None = None
        self._marker_origin: tuple[int, int] | None = None
        self._marker_frame = 0

    def set_choices(self, choices: Sequence[MapChoice], current_point: tuple[int, int] | None, *,
                    selected: object | None = None, empty: str = DEBUG_TEXT.playthrough_empty,
                    animate_current: bool = False) -> None:
        self.choices = tuple(choices)
        if current_point != self.current_point:
            self._marker_origin = self.marker_point if animate_current and current_point is not None else None
            self._marker_frame = 0
        self.current_point = current_point
        self._blink_frame = 0
        items = [
            ListChoice(choice.key, choice.name, CURRENT_COLOR if choice.current else DEFAULT_TEXT_COLOR)
            for choice in self.choices
        ]
        self._set_rows([items[i:i + 2] for i in range(0, len(items), 2)], selected=selected, empty=empty)

    @property
    def is_marker_moving(self) -> bool:
        return self._marker_origin is not None

    @property
    def marker_point(self) -> tuple[int, int] | None:
        if self._marker_origin is None or self.current_point is None:
            return self.current_point
        start_x, start_y = self._marker_origin
        end_x, end_y = self.current_point
        progress = self._marker_frame / CURRENT_MOVE_FRAMES
        return (
            round(start_x + (end_x - start_x) * progress),
            round(start_y + (end_y - start_y) * progress),
        )

    def navigate(self, navigation: Direction | None) -> None:
        if self.is_marker_moving:
            self._marker_frame += 1
            if self._marker_frame == CURRENT_MOVE_FRAMES:
                self._marker_origin = None
            return
        self._blink_frame = (self._blink_frame + 1) % (2 * CURRENT_BLINK_FRAMES)
        super().navigate(navigation)

    def draw(self) -> None:
        pyxel.blt(0, 0, self.map_image, 0, 0, 256, 240)
        point = self.marker_point
        if point is not None and (self.is_marker_moving or self._blink_frame < CURRENT_BLINK_FRAMES):
            x, y = point
            pyxel.circb(x, y, 4, 0)
            pyxel.circb(x, y, 3, CURRENT_COLOR)
            pyxel.circb(x, y, 2, 0)
        index = self.cursor.selected_index
        if index is not None and self.choices[index].point:
            x, y = self.choices[index].point
            pyxel.rectb(x - 6, y - 6, 13, 13, 0)
            pyxel.rectb(x - 5, y - 5, 11, 11, 37)
        self.window.draw()
        self.draw_list()
