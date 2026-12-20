"""Destination list shown while visiting facilities in a simple event."""

from dataclasses import dataclass

from input import Direction, InputState
from resources import FontResources
from ui import DEFAULT_TEXT_COLOR, DISABLED_COLOR
from ui.debug_text import DEBUG_TEXT, FACILITY_SHOP_NAMES
from ui.destination_map import DestinationList, ListChoice
from ui.teleport_menu import TeleportMenuOverlay


@dataclass(frozen=True)
class FacilityChoice:
    name: str
    enabled: bool = True

    @classmethod
    def shop(cls, name: str, enabled: bool = True) -> "FacilityChoice":
        return cls(FACILITY_SHOP_NAMES.get(name, name), enabled)


class FacilityChoiceOverlay(DestinationList):
    EXIT = -1

    def __init__(self, choices: tuple[FacilityChoice, ...], *, fonts: FontResources,
                 dungeon_name: str | None = None) -> None:
        super().__init__(fonts)
        self.choices = choices
        # Dungeon events hide the dungeon controls, so there is no town frame behind the list.
        self.dungeon_window = (
            self._heading_window(DEBUG_TEXT.location_heading.format(name=dungeon_name)) if dungeon_name else None
        )
        self.teleport_menu: TeleportMenuOverlay | None = None
        items = [
            ListChoice(index, choice.name,
                       DEFAULT_TEXT_COLOR if choice.enabled else DISABLED_COLOR, choice.enabled)
            for index, choice in enumerate(choices)
        ]
        items.append(ListChoice(self.EXIT, DEBUG_TEXT.facility_exit))
        self.rows = [items[i:i + 2] for i in range(0, len(items), 2)]
        self._set_rows(self.rows)

    def restore_selection(self, key: int) -> None:
        if key == self.EXIT or self.choices[key].enabled:
            self.cursor.select_key(key)
            self._show_selected_row()

    def _move_vertical(self, distance: int) -> None:
        # Keep every row reachable even when one column is disabled or missing.
        row, column = self.target_cells[self.cursor.selected_index]
        for step in range(1, len(self.rows)):
            options = self.rows[(row + step * distance) % len(self.rows)]
            for choice in options[column:] + options[:column]:
                if choice.enabled:
                    self.cursor.select_key(choice.key)
                    self._show_selected_row()
                    return

    def update(self, input_state: InputState) -> int | None:
        if self.teleport_menu is not None:
            if self.teleport_menu.update(input_state):
                self.teleport_menu = None
            return None
        if input_state.cancel.triggered:
            return self.EXIT
        if input_state.confirm.triggered:
            return self.cursor.selected_key
        if input_state.navigation in (Direction.UP, Direction.DOWN):
            self._move_vertical(input_state.navigation.dy)
        else:
            self.navigate(input_state.navigation)
        return None

    def draw(self) -> None:
        if self.dungeon_window is not None:
            self.dungeon_window.draw()
        self.draw_list()
        if self.teleport_menu is not None:
            self.teleport_menu.draw()
