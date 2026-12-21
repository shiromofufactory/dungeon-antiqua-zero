"""Select a nearby destination on the playthrough world map."""

from collections.abc import Callable, Mapping

import pyxel

from input import InputState
from resources.playthrough import PlaythroughEntry
from resources.playthrough_travel import FieldLocation
from ui.debug_text import DEBUG_TEXT
from ui.destination_map import PLAYTHROUGH_WINDOW_GRID, DestinationMap, MapChoice


TOWN_IMAGE_ID = "background/playthrough_town"


class PlaythroughScene(DestinationMap):
    def __init__(self, *, fonts, map_image, town_image, locations: Mapping[str, FieldLocation],
                 on_select: Callable[[PlaythroughEntry], None], on_menu: Callable[[], None]):
        super().__init__(fonts, map_image)
        self.town_image = town_image
        self.town_entry: PlaythroughEntry | None = None
        self.town_window = self.windows.create(*PLAYTHROUGH_WINDOW_GRID)
        self.locations = locations
        self.on_select = on_select
        self.on_menu = on_menu
        self.current_id = None
        self.entries = None

    def refresh(self, entries: tuple[tuple[PlaythroughEntry, str], ...], current_id: str | None,
                *, select_current: bool = False, animate_current: bool = False) -> None:
        if self.entries == entries and self.current_id == current_id and not select_current:
            return
        previous = self.cursor.selected_key if self.entries and current_id == self.current_id else None
        self.current_id = current_id
        self.entries = entries
        choices = [entry for entry, _ in entries]
        selected = previous
        if select_current or selected not in choices:
            local = [entry for entry in choices if current_id is not None and entry.location_id == current_id]
            selected = next((entry for entry in local if not entry.local_only), local[0] if local else None)
        current_point = self._point(current_id)
        map_choices = []
        for entry, name in entries:
            point = entry.map_point or self._point(entry.location_id)
            current = current_id is not None and entry.location_id == current_id and point == current_point
            map_choices.append(MapChoice(entry, name, point, current))
        self.set_choices(map_choices, current_point, selected=selected, animate_current=animate_current)

    def update(self, input_state: InputState) -> None:
        if self.is_marker_moving:
            self.navigate(None)
        elif input_state.menu.triggered:
            self.on_menu()
        elif input_state.confirm.triggered:
            selected = self.cursor.selected_key
            if selected is not None:
                self.on_select(selected)
        else:
            self.navigate(input_state.navigation)

    def prepare_town(self, entry: PlaythroughEntry, event_name: str) -> None:
        self.town_entry = entry
        location = self.locations.get(entry.location_id)
        name = location.name if location else event_name
        self.town_window = self._heading_window(DEBUG_TEXT.location_heading.format(name=name))

    def draw_town(self, *, show_facilities: bool) -> None:
        pyxel.blt(0, 0, self.town_image, 0, 0, 256, 240)
        if show_facilities:
            self.town_window.draw()

    def _point(self, location_id):
        place = self.locations.get(location_id)
        return place.map_point if place else None
