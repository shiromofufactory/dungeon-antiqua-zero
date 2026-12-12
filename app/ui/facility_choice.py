"""Destination list shown while visiting facilities in a simple event."""

from dataclasses import dataclass

from input import Direction, InputState
from resources import FontResources
from state import Language
from ui import DEFAULT_TEXT_COLOR, DISABLED_COLOR, CursorTarget, LocalizedWindowTextFactory, WindowFactory
from ui.debug_text import DEBUG_TEXT
from ui.teleport_menu import TeleportMenuOverlay


@dataclass(frozen=True)
class FacilityChoice:
    name: str
    enabled: bool = True


class FacilityChoiceOverlay:
    EXIT = -1
    ROWS_PER_PAGE = 12

    def __init__(self, choices: tuple[FacilityChoice, ...], *, fonts: FontResources) -> None:
        self.choices = choices
        self.texts = LocalizedWindowTextFactory.from_language(fonts, Language.JAPANESE)
        self.windows = WindowFactory(self.texts.font)
        self.page = 0
        self.page_count = max(1, (len(choices) + self.ROWS_PER_PAGE - 1) // self.ROWS_PER_PAGE)
        self.teleport_menu: TeleportMenuOverlay | None = None
        self._build_window()

    def _build_window(self) -> None:
        first = self.page * self.ROWS_PER_PAGE
        choices = self.choices[first:first + self.ROWS_PER_PAGE]
        first_y = 2
        placements = []

        targets = []
        for index, choice in enumerate(choices, start=first):
            y = first_y + (index - first) * 3
            color = DEFAULT_TEXT_COLOR if choice.enabled else DISABLED_COLOR
            placements.append(self.texts.create(choice.name, 6, y, color=color))
            targets.append(CursorTarget(3, y, key=index, selectable=choice.enabled))

        exit_y = first_y + len(choices) * 3
        placements.append(self.texts.create(DEBUG_TEXT.facility_exit, 6, exit_y))
        targets.append(CursorTarget(3, exit_y, key=self.EXIT))
        if self.page_count > 1:
            placements.append(self.texts.create(f"← {self.page + 1}/{self.page_count} →", 30, exit_y))
        height = exit_y + 5
        self.window = self.windows.create(8, (60 - height) // 2, 48, height, tuple(placements), opened=True)
        self.cursor = self.window.set_cursor(targets)

    def update(self, input_state: InputState) -> int | None:
        if self.teleport_menu is not None:
            if self.teleport_menu.update(input_state):
                self.teleport_menu = None
            return None
        if input_state.cancel.triggered:
            return self.EXIT
        if input_state.confirm.triggered:
            return self.cursor.selected_key
        if self.page_count > 1 and input_state.navigation in (Direction.LEFT, Direction.RIGHT):
            distance = -1 if input_state.navigation is Direction.LEFT else 1
            self.page = (self.page + distance) % self.page_count
            self._build_window()
        else:
            self.window.update(input_state.navigation)
        return None

    def draw(self) -> None:
        self.window.draw()
        if self.teleport_menu is not None:
            self.teleport_menu.draw()
