"""Development-only flag editor with a paged catalog."""

from collections.abc import Iterable, Mapping, Sequence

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

FLAGS_PER_PAGE = 10
FLAG_FIRST_Y = 7
FLAG_ROW_HEIGHT = 3
FLAG_ID_VISIBLE_CHARS = 27
CHARACTER_NAME_VISIBLE_CHARS = 19
FLAG_DETAIL_LINE_CHARS = 36


class DebugFlagsOverlay:
    """Own flag selection while editing the shared SaveData flag set."""

    def __init__(
        self, *, flag_ids: Iterable[str], save_data: SaveData,
        fonts: FontResources, alert: object,
        party: Sequence[Member] = (),
        character_names: Mapping[str, str] | None = None,
    ) -> None:
        self._character_names = character_names
        self.flag_ids = tuple(sorted(flag_ids) if character_names is None else character_names)
        self.save_data = save_data
        self.party = party
        self.alert = alert
        self.texts = LocalizedWindowTextFactory.from_language(fonts, Language.JAPANESE)
        # Use the Latin font's normal display glyphs without changing flag keys.
        self.id_texts = LocalizedWindowTextFactory.from_language(fonts, Language.ENGLISH)
        self.windows = WindowFactory(fonts.font_for(Language.JAPANESE))
        self.page = 0
        self.row = 0
        self.cursor: WindowCursor | None = None
        self._build_window()

    @property
    def page_count(self) -> int:
        return max(1, (len(self.flag_ids) + FLAGS_PER_PAGE - 1) // FLAGS_PER_PAGE)

    @property
    def visible_flags(self) -> tuple[str, ...]:
        start = self.page * FLAGS_PER_PAGE
        return self.flag_ids[start : start + FLAGS_PER_PAGE]

    def _build_window(self) -> None:
        names = self._character_names
        if names is None:
            title, enabled = DEBUG_TEXT.event_flags, self.save_data.event_flags
            label_texts, label_limit = self.id_texts, FLAG_ID_VISIBLE_CHARS
        else:
            title, enabled = DEBUG_TEXT.hideout_flags, self.save_data.hideout_eligible_character_keys
            label_texts, label_limit = self.texts, CHARACTER_NAME_VISIBLE_CHARS
        placements = [
            self.texts.create(title, 4, 3),
            self.texts.create(DEBUG_TEXT.flag_page(self.page + 1, self.page_count), 44, 3),
        ]
        targets = []
        for row, flag_id in enumerate(self.visible_flags):
            y = FLAG_FIRST_Y + row * FLAG_ROW_HEIGHT
            label = flag_id if names is None else names[flag_id]
            if len(label) > label_limit:
                label = label[:label_limit - 3] + "..."
            placements.extend((
                label_texts.create(label, 8, y),
                self.texts.create(
                    DEBUG_TEXT.flag_on if flag_id in enabled
                    else DEBUG_TEXT.flag_off,
                    50, y,
                ),
            ))
            targets.append(CursorTarget(4, y, key=flag_id))
        if not targets:
            placements.append(self.texts.create(
                DEBUG_TEXT.no_event_flags, 6, FLAG_FIRST_Y, color=DISABLED_COLOR,
            ))
        else:
            # Keep a longer selected ID readable without overlapping its state.
            flag_id = self.visible_flags[self.row]
            for line in range(2):
                start = line * FLAG_DETAIL_LINE_CHARS
                text = flag_id[start : start + FLAG_DETAIL_LINE_CHARS]
                if line == 1 and len(flag_id) > start + FLAG_DETAIL_LINE_CHARS:
                    text = text[:-3] + "..."
                placements.append(self.id_texts.create(text, 4, 39 + line * 3))
        placements.extend((
            self.texts.create(DEBUG_TEXT.flag_toggle_guide.replace(
                "%CONFIRM%", input_icon_tag(InputAction.CONFIRM, InputDevice.KEYBOARD),
            ), 4, 47),
            self.texts.create(DEBUG_TEXT.flag_page_guide, 4, 51),
            self.texts.create(DEBUG_TEXT.close_guide.replace(
                "%CANCEL%", input_icon_tag(InputAction.CANCEL, InputDevice.KEYBOARD),
            ), 34, 51),
        ))
        self.window = self.windows.create(
            2, 2, 60, 56, tuple(placements),
            horizontal_navigation=self.page_count > 1, opened=True,
        )
        self.cursor = self.window.set_cursor(tuple(targets)) if targets else None
        if self.cursor is not None:
            self.cursor.select_key(self.visible_flags[self.row])

    def _switch_page(self, distance: int) -> None:
        self.page = (self.page + distance) % self.page_count
        self.row = min(self.row, max(0, len(self.visible_flags) - 1))
        self._build_window()

    def update(self, input_state: InputState) -> bool:
        if input_state.cancel.triggered:
            return True
        if input_state.navigation is Direction.LEFT or input_state.previous_page.triggered:
            self._switch_page(-1)
        elif input_state.navigation is Direction.RIGHT or input_state.next_page.triggered:
            self._switch_page(1)
        elif input_state.confirm.triggered:
            if self.cursor is None:
                self.alert.start()
            else:
                flag_id = self.cursor.selected_key
                if self._character_names is not None:
                    self.save_data.hideout_eligible_character_keys.symmetric_difference_update((flag_id,))
                elif flag_id in self.save_data.event_flags:
                    if not clear_event_flag(flag_id, self.save_data.event_flags):
                        self.alert.start()
                        return False
                else:
                    set_event_flag(flag_id, self.save_data, self.party)
                self._build_window()
        elif self.window.update(input_state.navigation) and self.cursor is not None:
            self.row = self.visible_flags.index(self.cursor.selected_key)
            self._build_window()
        return False

    def draw(self) -> None:
        self.window.draw()
