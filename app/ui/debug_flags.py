"""Development-only flag editor with a paged catalog."""

from collections.abc import Callable, Iterable, Mapping, Sequence

from event_flags import sub_pc_id
from input import Direction, InputAction, InputDevice, InputState
from member import Member
from resources import FontResources
from state import Language, SaveData
from systems.event_progression import clear_event_flag, set_event_flag
from ui import (
    DISABLED_COLOR,
    CursorTarget,
    LocalizedWindowTextFactory,
    WindowCursor,
    WindowFactory,
    input_icon_tag,
)
from ui.debug_text import DEBUG_TEXT
from ui.spell_learned import SpellLearnedPopup

FLAGS_PER_PAGE = 10
MEMBER_FLAGS_PER_PAGE = 13
FLAG_FIRST_Y = 7
FLAG_ROW_HEIGHT = 3
MEMBER_FLAG_HEADER_Y = 9
FLAG_ID_VISIBLE_CHARS = 27
CHARACTER_NAME_VISIBLE_CHARS = 9
FLAG_DETAIL_LINE_CHARS = 36


class DebugFlagsOverlay:
    """Own selection while editing event flags or per-character flags in SaveData."""

    def __init__(
        self, *, flag_ids: Iterable[str], save_data: SaveData,
        fonts: FontResources, alert: object,
        party: Sequence[Member] = (),
        character_names: Mapping[str, str] | None = None,
        on_spell_unsealed: Callable[[str, Iterable[Member]], SpellLearnedPopup | None] | None = None,
    ) -> None:
        self._character_names = character_names
        self._column_xs = (50,) if character_names is None else (26, 38, 50)
        self.flag_ids = tuple(sorted(flag_ids) if character_names is None else character_names)
        self._flags_per_page = FLAGS_PER_PAGE if character_names is None else MEMBER_FLAGS_PER_PAGE
        self.save_data = save_data
        self.party = party
        self.on_spell_unsealed = on_spell_unsealed
        self.spell_learned_popup: SpellLearnedPopup | None = None
        self.alert = alert
        self.texts = LocalizedWindowTextFactory.from_language(fonts, Language.JAPANESE)
        # Use the Latin font's normal display glyphs without changing flag keys.
        self.id_texts = LocalizedWindowTextFactory.from_language(fonts, Language.ENGLISH)
        self.windows = WindowFactory(fonts.font_for(Language.JAPANESE))
        self.page = 0
        self.row = 0
        self.column = 0
        self.cursor: WindowCursor | None = None
        self._build_window()

    @property
    def page_count(self) -> int:
        return max(1, (len(self.flag_ids) + self._flags_per_page - 1) // self._flags_per_page)

    @property
    def visible_flags(self) -> tuple[str, ...]:
        start = self.page * self._flags_per_page
        return self.flag_ids[start : start + self._flags_per_page]

    def _flag_cells(self, key: str) -> tuple[tuple[set[str], str], ...]:
        if self._character_names is None:
            return ((self.save_data.event_flags, key),)
        return (
            (self.save_data.hideout_eligible_character_keys, key),
            (self.save_data.departure_locked_character_keys, key),
            (self.save_data.event_flags, sub_pc_id(key, "declined")),
        )

    def _build_window(self) -> None:
        names = self._character_names
        if names is None:
            title = DEBUG_TEXT.event_flags
            label_texts, label_limit = self.id_texts, FLAG_ID_VISIBLE_CHARS
            label_x, first_y = 8, FLAG_FIRST_Y
        else:
            title = DEBUG_TEXT.member_flags
            label_texts, label_limit = self.texts, CHARACTER_NAME_VISIBLE_CHARS
            label_x, first_y = 6, MEMBER_FLAG_HEADER_Y + FLAG_ROW_HEIGHT
        placements = [
            self.texts.create(title, 4, 3),
            self.texts.create(DEBUG_TEXT.flag_page(self.page + 1, self.page_count), 44, 3),
        ]
        if names is not None:
            placements.extend((
                self.texts.create(DEBUG_TEXT.hideout_flag_column, 24, MEMBER_FLAG_HEADER_Y),
                self.texts.create(DEBUG_TEXT.departure_lock_column, 37, MEMBER_FLAG_HEADER_Y),
                self.texts.create(DEBUG_TEXT.declined_column, 49, MEMBER_FLAG_HEADER_Y),
            ))
        targets = []
        for row, flag_id in enumerate(self.visible_flags):
            y = first_y + row * FLAG_ROW_HEIGHT
            label = flag_id if names is None else names[flag_id]
            if len(label) > label_limit:
                label = label[:label_limit - 3] + "..."
            placements.append(label_texts.create(label, label_x, y))
            for column, (enabled, key) in enumerate(self._flag_cells(flag_id)):
                x = self._column_xs[column]
                state = DEBUG_TEXT.flag_on if key in enabled else DEBUG_TEXT.flag_off
                placements.append(self.texts.create(state, x, y))
                targets.append(CursorTarget(
                    4 if names is None else x - 2,
                    y,
                    key=flag_id if names is None else (flag_id, column),
                ))
        if not targets:
            placements.append(self.texts.create(
                DEBUG_TEXT.no_event_flags, 6, first_y, color=DISABLED_COLOR,
            ))
        elif names is None:
            # Keep a longer selected ID readable without overlapping its state.
            flag_id = self.visible_flags[self.row]
            for line in range(2):
                start = line * FLAG_DETAIL_LINE_CHARS
                text = flag_id[start : start + FLAG_DETAIL_LINE_CHARS]
                if line == 1 and len(flag_id) > start + FLAG_DETAIL_LINE_CHARS:
                    text = text[:-3] + "..."
                placements.append(self.id_texts.create(text, 4, 39 + line * 3))
        toggle_y, close_y = (47, 51) if names is None else (52, 52)
        if names is None:
            placements.append(self.texts.create(DEBUG_TEXT.flag_page_guide, 4, 51))
        placements.extend((
            self.texts.create(DEBUG_TEXT.flag_toggle_guide.replace(
                "%CONFIRM%", input_icon_tag(InputAction.CONFIRM, InputDevice.KEYBOARD),
            ), 4, toggle_y),
            self.texts.create(DEBUG_TEXT.close_guide.replace(
                "%CANCEL%", input_icon_tag(InputAction.CANCEL, InputDevice.KEYBOARD),
            ), 34, close_y),
        ))
        self.window = self.windows.create(
            2, 2, 60, 56, tuple(placements),
            horizontal_navigation=names is None and self.page_count > 1, opened=True,
        )
        self.cursor = self.window.set_cursor(tuple(targets)) if targets else None
        if self.cursor is not None:
            self.cursor.select_key(targets[self.row * len(self._column_xs) + self.column].key)

    def _switch_page(self, distance: int, *, across_rows: bool = False) -> None:
        self.page = (self.page + distance) % self.page_count
        last_row = max(0, len(self.visible_flags) - 1)
        if across_rows:
            self.row = last_row if distance < 0 else 0
        else:
            self.row = min(self.row, last_row)
        self._build_window()

    def update(self, input_state: InputState) -> bool:
        if self.spell_learned_popup is not None:
            if self.spell_learned_popup.update(input_state):
                self.spell_learned_popup = None
            return False
        if input_state.cancel.triggered:
            return True
        direction = input_state.navigation
        editing_event_flags = self._character_names is None
        if input_state.previous_page.triggered or (editing_event_flags and direction is Direction.LEFT):
            self._switch_page(-1)
        elif input_state.next_page.triggered or (editing_event_flags and direction is Direction.RIGHT):
            self._switch_page(1)
        elif input_state.confirm.triggered:
            if self.cursor is None:
                self.alert.start()
                return False
            key = self.cursor.selected_key
            if not editing_event_flags:
                flag_id, column = key
                flags, flag_key = self._flag_cells(flag_id)[column]
                flags.symmetric_difference_update((flag_key,))
            elif key in self.save_data.event_flags:
                if not clear_event_flag(key, self.save_data.event_flags):
                    self.alert.start()
                    return False
            else:
                spell_key = set_event_flag(key, self.save_data, self.party)
                if spell_key is not None and self.on_spell_unsealed is not None:
                    self.spell_learned_popup = self.on_spell_unsealed(spell_key, self.party)
            self._build_window()
        elif not editing_event_flags and self.page_count > 1 and (
            (direction is Direction.UP and self.row == 0)
            or (direction is Direction.DOWN and self.row == len(self.visible_flags) - 1)
        ):
            self._switch_page(direction.dy, across_rows=True)
        elif self.window.update(direction) and self.cursor is not None:
            self.row, self.column = divmod(self.cursor.selected_index, len(self._column_xs))
            self._build_window()
        return False

    def draw(self) -> None:
        self.window.draw()
        if self.spell_learned_popup is not None:
            self.spell_learned_popup.draw()
