"""Choose the Dragon Trial party at the hideout."""

from collections.abc import Callable
from typing import Literal

from input import Direction, InputState
from localization import Localizer, format_number
from member import BATTLE_PARTY_MEMBER_COUNT, Member
from rendering import PaletteShifter
from resources import FontResources
from state import Settings
from text_catalog import TextCatalog

from .colors import POSITIVE_COLOR
from .event_message import (
    EVENT_MESSAGE_CJK_LINE_STEP, EVENT_MESSAGE_FIRST_TEXT_Y, EVENT_MESSAGE_FONT_ROLE, EVENT_MESSAGE_TEXT_X,
    EVENT_MESSAGE_WINDOW_GRID, MessageOverlay,
)
from .localized_text import LocalizedWindowTextFactory
from .party_status import PARTY_WINDOW_GRID, PartyStatusPanel
from .window import DEFAULT_TEXT_COLOR, CursorTarget, WindowFactory

CANDIDATE_WINDOW_GRID = (
    0, EVENT_MESSAGE_WINDOW_GRID[3], 64, PARTY_WINDOW_GRID[1] - EVENT_MESSAGE_WINDOW_GRID[3],
)
CANDIDATE_COLUMNS = (3, 23, 43)
ACTION_ROW = 28


class TrialPartyOverlay:
    def __init__(
        self, *, fixed_members: tuple[Member, ...], candidates: tuple[Member, ...],
        active_keys: tuple[str, ...], on_invalid_action: Callable[[], None],
        visible_fixed_keys: frozenset[str], required_candidate_keys: frozenset[str],
        member_limit: int, settings: Settings, fonts: FontResources, texts: TextCatalog, faces: object,
        palette_shifter: PaletteShifter | None = None,
    ) -> None:
        self._fixed_members = fixed_members
        self._listed_fixed_members = tuple(
            member for member in fixed_members if member.definition.key in visible_fixed_keys
        )
        self._required_candidate_keys = required_candidate_keys
        self._candidates = candidates
        self._members = {member.definition.key: member for member in candidates}
        self._companion_limit = member_limit - len(fixed_members)
        self._selected = [key for key in active_keys if key in self._members][:self._companion_limit]
        self._on_invalid_action = on_invalid_action
        self._settings = settings
        self._fonts = fonts
        self._texts = texts
        self._faces = faces
        self._palette_shifter = palette_shifter
        self._localizer = Localizer(settings.language)
        language = settings.language
        message_text = LocalizedWindowTextFactory.from_language(fonts, language, role=EVENT_MESSAGE_FONT_ROLE)
        limit_text = texts.formatted_text(
            "event.trial_party.member_limit", self._localizer, {"COUNT": format_number(member_limit)},
        )
        self.message_window = WindowFactory(message_text.font).create(
            *EVENT_MESSAGE_WINDOW_GRID,
            (
                message_text.create(self._text("prompt"), EVENT_MESSAGE_TEXT_X, EVENT_MESSAGE_FIRST_TEXT_Y),
                message_text.create(
                    limit_text, EVENT_MESSAGE_TEXT_X, EVENT_MESSAGE_FIRST_TEXT_Y + EVENT_MESSAGE_CJK_LINE_STEP,
                ),
            ),
        )
        self._placements = LocalizedWindowTextFactory.from_language(fonts, language)
        self.candidate_window = WindowFactory(
            self._placements.font, text_style=self._placements.apply,
        ).create(*CANDIDATE_WINDOW_GRID)
        self._error: MessageOverlay | None = None
        self._refresh(keep_key="confirm")

    def _text(self, key: str) -> str:
        return self._texts.text(f"event.trial_party.{key}", self._localizer)

    def _refresh(self, keep_key: str | None = None) -> None:
        window = self.candidate_window
        window.clear_texts()
        targets = []
        for index, member in enumerate((*self._listed_fixed_members, *self._candidates)):
            key = member.definition.key
            fixed = index < len(self._listed_fixed_members)
            color = POSITIVE_COLOR if fixed or key in self._required_candidate_keys else DEFAULT_TEXT_COLOR
            row, column = divmod(index, len(CANDIDATE_COLUMNS))
            x, y = CANDIDATE_COLUMNS[column], 1 + row * 4
            if fixed or key in self._selected:
                window.add_text("●", x + 2, y, color=color)
            window.add_text(member.definition.localized_name(self._localizer), x + 4, y, color=color)
            targets.append(CursorTarget(x, y, key=key))

        for action, x in zip(("confirm", "cancel"), CANDIDATE_COLUMNS[1:]):
            window.add_text(self._text(action), x + 2, ACTION_ROW)
            targets.append(CursorTarget(x, ACTION_ROW, key=action))
        self._targets = targets
        self.cursor = window.set_cursor(self._targets)
        if keep_key is not None:
            self.cursor.select_key(keep_key)

        draft_party = (*self._fixed_members, *(self._members[key] for key in self._selected))
        self.party_panel = PartyStatusPanel(
            party=draft_party[:BATTLE_PARTY_MEMBER_COUNT],
            localizer=self._localizer, texts=self._texts, text_factory=self._placements,
            faces=self._faces, palette_shifter=self._palette_shifter,
        )

    def show_inventory_full(self) -> None:
        self._error = MessageOverlay(
            lines=(self._text("inventory_full"),), settings=self._settings, fonts=self._fonts,
        )

    def update(self, input_state: InputState) -> tuple[str, ...] | Literal[False] | None:
        if self._error is not None:
            if input_state.cancel.triggered or self._error.update(input_state):
                self._error = None
            return None
        if input_state.cancel.triggered:
            last_removable = next(
                (key for key in reversed(self._selected) if key not in self._required_candidate_keys),
                None,
            )
            if last_removable is None:
                self._on_invalid_action()
            else:
                self._selected.remove(last_removable)
                self._refresh(keep_key=last_removable)
            return None
        if input_state.confirm.triggered:
            key = self.cursor.selected_key
            if key == "confirm":
                if self._required_candidate_keys.difference(self._selected):
                    self._on_invalid_action()
                    return None
                return tuple(self._selected)
            if key == "cancel":
                return False
            if key in self._selected:
                if key in self._required_candidate_keys:
                    self._on_invalid_action()
                    return None
                self._selected.remove(key)
            elif key not in self._members or len(self._selected) >= self._companion_limit:
                self._on_invalid_action()
                return None
            else:
                self._selected.append(key)
                if len(self._selected) == self._companion_limit:
                    key = "confirm"
            self._refresh(keep_key=key)
        elif input_state.navigation in (Direction.UP, Direction.DOWN):
            self._move_to_row(input_state.navigation.dy)
        else:
            self.candidate_window.update(input_state.navigation)
        return None

    def _move_to_row(self, step: int) -> None:
        current = self.cursor.selected_target
        rows = sorted({target.y for target in self._targets})
        next_y = rows[(rows.index(current.y) + step) % len(rows)]
        nearest = min(
            (target for target in self._targets if target.y == next_y),
            key=lambda target: abs(target.x - current.x),
        )
        self.cursor.select_key(nearest.key)

    def draw(self) -> None:
        self.message_window.draw()
        self.candidate_window.draw()
        self.party_panel.window.draw()
        self.party_panel.draw_faces()
        if self._error is not None:
            self._error.draw()
