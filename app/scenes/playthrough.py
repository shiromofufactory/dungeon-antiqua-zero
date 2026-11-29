"""Select a map-free destination from the current playthrough state."""

from collections.abc import Callable

from input import Direction, InputState
from resources.playthrough import PlaythroughEntry
from state import Language
from ui import CursorTarget, LocalizedWindowTextFactory, WindowFactory
from ui.debug_text import DEBUG_TEXT


ROWS_PER_PAGE = 10


class PlaythroughScene:
    def __init__(self, *, fonts, on_select: Callable[[PlaythroughEntry], None], on_menu: Callable[[], None]):
        self.texts = LocalizedWindowTextFactory.from_language(fonts, Language.JAPANESE)
        self.windows = WindowFactory(self.texts.font)
        self.on_select = on_select
        self.on_menu = on_menu
        self.entries = None
        self.page = 0

    def refresh(self, entries: tuple[tuple[PlaythroughEntry, str], ...]) -> None:
        if self.entries == entries:
            return
        self.entries = entries
        self.page = min(self.page, self.page_count - 1)
        self._build_window()

    @property
    def page_count(self) -> int:
        return max(1, (len(self.entries) + ROWS_PER_PAGE - 1) // ROWS_PER_PAGE)

    def _build_window(self) -> None:
        first = self.page * ROWS_PER_PAGE
        page_entries = self.entries[first:first + ROWS_PER_PAGE]
        placements = [self.texts.create(DEBUG_TEXT.playthrough_menu, 4, 3)]
        if self.page_count > 1:
            placements.append(self.texts.create(f"← {self.page + 1}/{self.page_count} →", 42, 3))
        if not self.entries:
            placements.append(self.texts.create(DEBUG_TEXT.playthrough_empty, 4, 10))
        targets = []
        for index, (entry, name) in enumerate(page_entries):
            y = 8 + index * 4
            placements.append(self.texts.create(name, 6, y))
            targets.append(CursorTarget(3, y, key=entry))
        placements.append(self.texts.create(DEBUG_TEXT.dungeon_menu, 6, 52))
        targets.append(CursorTarget(3, 52, key="menu"))
        self.window = self.windows.create(0, 0, 64, 60, tuple(placements), opened=True)
        self.cursor = self.window.set_cursor(targets)

    def update(self, input_state: InputState) -> None:
        if input_state.menu.triggered:
            self.on_menu()
        elif input_state.confirm.triggered:
            selected = self.cursor.selected_key
            if selected == "menu":
                self.on_menu()
            else:
                self.on_select(selected)
        elif input_state.navigation in (Direction.LEFT, Direction.RIGHT):
            step = -1 if input_state.navigation is Direction.LEFT else 1
            page = min(max(0, self.page + step), self.page_count - 1)
            if self.page != page:
                self.page = page
                self._build_window()
        else:
            self.window.update(input_state.navigation)

    def draw(self) -> None:
        self.window.draw()
