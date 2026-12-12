"""Reusable destination selector for TELEPORT and development travel."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace

from input import Direction, InputState
from resources import FontResources
from state import Language, Settings
from .destination_map import DestinationMap, MapChoice, WorldMapPosition
from ui import (
    DISABLED_COLOR,
    TEXT_GRID_X,
    CursorTarget,
    LocalizedWindowTextFactory,
    Window,
    WindowCursor,
    WindowFactory,
    tagged_text_width,
)

SCREEN_COLUMNS = 64
SCREEN_ROWS = 60
TELEPORT_MIN_WIDTH = 24
TELEPORT_RIGHT_PADDING = 3
TELEPORT_FIRST_Y = 7
TELEPORT_ROW_HEIGHT = 3
TELEPORT_VISIBLE_COUNT = 13
TELEPORT_TEXT_X = 6
TELEPORT_CURSOR_X = 4
TELEPORT_TITLE_X = 4
TELEPORT_TITLE_Y = 2


@dataclass(frozen=True)
class TeleportTarget:
    """One stable teleport target and its already-localized display name."""

    site_id: str
    name: str
    map_point: tuple[int, int] | None = None
    current: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.site_id, str) or not self.site_id:
            raise ValueError("teleport site ID must be a non-empty string")
        if not isinstance(self.name, str) or not self.name:
            raise ValueError("teleport name must be a non-empty string")


@dataclass(frozen=True)
class TeleportMenuLabels:
    """Text shared by the destination selectors."""

    title: str = "どこへいく？"
    empty: str = "いどうさきが　ありません"


class TeleportMenuOverlay:
    """Select one visited destination through the shared travel UI."""

    def __init__(
        self,
        *,
        targets: Iterable[TeleportTarget],
        settings: Settings,
        fonts: FontResources,
        alert: object,
        on_teleport: Callable[[str], bool],
        labels: TeleportMenuLabels = TeleportMenuLabels(),
        world_map: WorldMapPosition | None = None,
    ) -> None:
        registered_targets = tuple(targets)
        if not all(isinstance(target, TeleportTarget) for target in registered_targets):
            raise TypeError("targets must contain TeleportTarget values")
        site_ids = tuple(target.site_id for target in registered_targets)
        if len(site_ids) != len(set(site_ids)):
            raise ValueError("teleport site IDs must be unique")
        if not isinstance(settings, Settings):
            raise TypeError("settings must be Settings")
        if not isinstance(fonts, FontResources):
            raise TypeError("fonts must be FontResources")
        if not callable(getattr(alert, "start", None)):
            raise TypeError("alert must provide start()")
        if not callable(on_teleport):
            raise TypeError("on_teleport must be callable")
        if not isinstance(labels, TeleportMenuLabels):
            raise TypeError("labels must be TeleportMenuLabels")

        self.targets = registered_targets
        self.alert = alert
        self.on_teleport = on_teleport
        self.destination_map = None
        if world_map is not None:
            self.destination_map = DestinationMap(fonts, world_map.image)
            choices = tuple(MapChoice(t.site_id, t.name, t.map_point, t.current) for t in self.targets)
            preferred = next((choice.key for choice in choices if not choice.current), None)
            self.destination_map.set_choices(choices, world_map.point, selected=preferred, empty=labels.empty)
            self.cursor = self.destination_map.cursor
            self.window = self.destination_map.window
            return
        self.target_texts = LocalizedWindowTextFactory.from_language(fonts, Language.JAPANESE)
        chinese_texts = (
            LocalizedWindowTextFactory.from_language(fonts, Language.SIMPLIFIED_CHINESE)
            if settings.language is Language.SIMPLIFIED_CHINESE else None
        )
        target_labels = []
        for target in self.targets:
            texts = self.target_texts
            # The 8x12 font lacks some glyphs used by localized world site names.
            if chinese_texts is not None and any(
                not texts.font.text_width(character) for character in target.name
            ):
                texts = chinese_texts
            target_labels.append(texts.create(target.name, TELEPORT_TEXT_X, 0))
        self._target_labels = tuple(target_labels)
        self._title = self.target_texts.create(labels.title, TELEPORT_TITLE_X, TELEPORT_TITLE_Y)
        self._empty_label = self.target_texts.create(
            labels.empty, TELEPORT_TEXT_X, TELEPORT_FIRST_Y, color=DISABLED_COLOR,
        )
        right_edge = max(
            label.x * TEXT_GRID_X
            + tagged_text_width(label.text, label.font, font_spans=label.font_spans)
            for label in (self._title, *(self._target_labels or (self._empty_label,)))
        )
        text_width = (right_edge + TEXT_GRID_X - 1) // TEXT_GRID_X
        self._width = min(SCREEN_COLUMNS, max(TELEPORT_MIN_WIDTH, text_width + TELEPORT_RIGHT_PADDING))
        self.windows = WindowFactory(self.target_texts.font)
        self.index = 0
        self.scroll_offset = 0
        self.window: Window
        self.cursor: WindowCursor | None = None
        self._build_window()

    def _build_window(self) -> None:
        placements = [self._title]
        visible_targets = self.targets[
            self.scroll_offset : self.scroll_offset + TELEPORT_VISIBLE_COUNT
        ]
        cursor_targets: list[CursorTarget] = []
        if not visible_targets:
            placements.append(self._empty_label)
        else:
            for row, target in enumerate(visible_targets):
                y = TELEPORT_FIRST_Y + row * TELEPORT_ROW_HEIGHT
                placements.append(replace(self._target_labels[self.scroll_offset + row], y=y))
                cursor_targets.append(
                    CursorTarget(TELEPORT_CURSOR_X, y, key=target.site_id)
                )
        height = TELEPORT_FIRST_Y + max(1, len(visible_targets)) * TELEPORT_ROW_HEIGHT + 2
        self.window = self.windows.create(
            (SCREEN_COLUMNS - self._width) // 2,
            (SCREEN_ROWS - height) // 2,
            self._width,
            height,
            tuple(placements),
            vertical_navigation=len(self.targets) > TELEPORT_VISIBLE_COUNT,
            opened=True,
        )
        if not cursor_targets:
            self.cursor = None
            return
        self.cursor = self.window.set_cursor(tuple(cursor_targets))
        self.cursor.select_key(self.targets[self.index].site_id)

    def _move(self, distance: int) -> None:
        if distance not in (-1, 1):
            raise ValueError("teleport distance must be -1 or 1")
        if not self.targets:
            return
        self.index = (self.index + distance) % len(self.targets)
        if self.index < self.scroll_offset:
            self.scroll_offset = self.index
        elif self.index >= self.scroll_offset + TELEPORT_VISIBLE_COUNT:
            self.scroll_offset = self.index - TELEPORT_VISIBLE_COUNT + 1
        self._build_window()

    def _confirm(self) -> None:
        if self.cursor is None:
            self.alert.start()
            return
        site_id = self.cursor.selected_key
        if not isinstance(site_id, str) or not self.on_teleport(site_id):
            self.alert.start()

    def update(self, input_state: InputState) -> bool:
        """Advance selection and return True when the caller should close it."""

        if input_state.cancel.triggered:
            return True
        if input_state.confirm.triggered:
            self._confirm()
            return False
        if self.destination_map is not None:
            self.destination_map.navigate(input_state.navigation)
        elif input_state.navigation is Direction.UP:
            self._move(-1)
        elif input_state.navigation is Direction.DOWN:
            self._move(1)
        else:
            self.window.update()
        return False

    def draw(self) -> None:
        if self.destination_map is not None:
            self.destination_map.draw()
        else:
            self.window.draw()


__all__ = [
    "TELEPORT_VISIBLE_COUNT",
    "TeleportMenuLabels",
    "TeleportMenuOverlay",
    "TeleportTarget",
]
