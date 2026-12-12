"""Select a nearby destination on the playthrough world map."""

from collections.abc import Callable, Mapping

from input import InputState
from resources.playthrough import PlaythroughEntry
from resources.playthrough_travel import FieldLocation
from ui.destination_map import DestinationMap, MapChoice


class PlaythroughScene(DestinationMap):
    def __init__(self, *, fonts, map_image, locations: Mapping[str, FieldLocation],
                 on_select: Callable[[PlaythroughEntry], None], on_menu: Callable[[], None]):
        super().__init__(fonts, map_image)
        self.locations = locations
        self.on_select = on_select
        self.on_menu = on_menu
        self.current_id = None
        self.entries = None

    def refresh(self, entries: tuple[tuple[PlaythroughEntry, str], ...], current_id: str | None,
                *, select_current: bool = False) -> None:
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
        self.set_choices(map_choices, current_point, selected=selected)

    def update(self, input_state: InputState) -> None:
        if input_state.menu.triggered:
            self.on_menu()
        elif input_state.confirm.triggered:
            selected = self.cursor.selected_key
            if selected is not None:
                self.on_select(selected)
        else:
            self.navigate(input_state.navigation)

    def _point(self, location_id):
        place = self.locations.get(location_id)
        return place.map_point if place else None
