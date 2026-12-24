"""Choose a Dragon Trial party and review the members' equipment."""

from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass
from typing import Literal

from input import Direction, InputState
from item import EquipmentSlot
from localization import LocalizedText, Localizer, format_number
from member import BATTLE_PARTY_MEMBER_COUNT, Member, ProficiencyKind
from rendering import PaletteShifter
from resources import FontResources, play_se
from spell import Spell
from state import Settings
from systems import InventorySystem
from text_catalog import TextCatalog

from .colors import DISABLED_COLOR, POSITIVE_COLOR
from .equipment_menu import (
    EQUIPMENT_SLOTS, EQUIP_SE_ID, HEADER_TEXT_X, MAIN_TEXT_X,
    PROFICIENCY_LEVEL_Y_OFFSET, draw_proficiency_icons, draw_proficiency_levels,
    equipment_item_text, equippable_proficiency_kinds,
)
from .event_message import (
    EVENT_MESSAGE_CJK_LINE_STEP, EVENT_MESSAGE_FIRST_TEXT_Y, EVENT_MESSAGE_FONT_ROLE,
    EVENT_MESSAGE_TEXT_X, EVENT_MESSAGE_WINDOW_GRID, MessageOverlay, create_event_confirmation_window,
)
from .localized_text import LocalizedWindowTextFactory
from .member_preview import MemberPreviewOverlay
from .party_status import draw_member_face_at
from .text_format import pad
from .window import (
    DEFAULT_TEXT_COLOR, TEXT_GRID_X, CursorTarget, Window, WindowCursor, WindowFactory,
)


ROSTER_GRID = (0, EVENT_MESSAGE_WINDOW_GRID[3], 64, 21)
DETAIL_GRID = (0, ROSTER_GRID[1] + ROSTER_GRID[3], 64, 27)
ROW_STEP = 3
CANDIDATE_COLUMNS = (4, 24, 44)
CANDIDATE_NAME_WIDTH = (CANDIDATE_COLUMNS[1] - CANDIDATE_COLUMNS[0] - 6) * TEXT_GRID_X - 1
CANDIDATE_FIRST_ROW = 1
ROWS_PER_PAGE = 5
CANDIDATES_PER_PAGE = len(CANDIDATE_COLUMNS) * ROWS_PER_PAGE
ROSTER_COMMAND_ROW = 17
SLOT_FIRST_ROW = 11
SLOT_ICON_X = MAIN_TEXT_X
SLOT_ITEM_X = SLOT_ICON_X + 4
PROFILE_NAME_ROW = 1
PROFILE_NAME_WIDTH = (DETAIL_GRID[2] - HEADER_TEXT_X - 2) * TEXT_GRID_X
SPELL_ICON_ORDER = (ProficiencyKind.MYSTIC, ProficiencyKind.SACRED, ProficiencyKind.NETHER)
PROFICIENCY_X = 144
WEAPON_PROFICIENCY_Y = 16
SPELL_PROFICIENCY_Y = 30


@dataclass(frozen=True)
class TrialPartySelection:
    companion_keys: tuple[str, ...]
    equipment_removal_keys: frozenset[str]


def _fit_text(text: str, placements: LocalizedWindowTextFactory, max_width: int) -> str:
    if placements.text_width(text) <= max_width:
        return text
    prefers_wide_font = isinstance(text, LocalizedText) and text.prefers_wide_font
    for end in range(len(text) - 1, -1, -1):
        shortened = LocalizedText(f"{text[:end]}…", prefers_wide_font=prefers_wide_font)
        if placements.text_width(shortened) <= max_width:
            return shortened
    return ""


class TrialPartyOverlay:
    def __init__(
        self, *, fixed_members: tuple[Member, ...], candidates: tuple[Member, ...],
        active_keys: tuple[str, ...], on_invalid_action: Callable[[], None],
        visible_fixed_keys: frozenset[str], required_candidate_keys: frozenset[str],
        member_limit: int, settings: Settings, fonts: FontResources, texts: TextCatalog, faces: object,
        inventory: InventorySystem, spells: Mapping[str, Spell], event_spell_keys: Collection[str],
        palette_shifter: PaletteShifter | None = None,
    ) -> None:
        self._roster = (
            *(member for member in fixed_members if member.definition.key in visible_fixed_keys),
            *candidates,
        )
        self._members = {member.definition.key: member for member in self._roster}
        self._fixed_keys = tuple(member.definition.key for member in fixed_members)
        self._required_keys = required_candidate_keys
        self._active_keys = frozenset(active_keys)
        candidate_keys = {member.definition.key for member in candidates}
        self._member_limit = member_limit
        self._selected = [key for key in active_keys if key in candidate_keys][:member_limit - len(fixed_members)]
        self._initial_selection = tuple(self._selected)
        self._removal_keys: set[str] = set()
        self._inventory = inventory
        self._spells = spells
        self._event_spell_keys = event_spell_keys
        self._on_invalid_action = on_invalid_action
        self._settings = settings
        self._fonts = fonts
        self._texts = texts
        self._faces = faces
        self._palette_shifter = palette_shifter
        self._localizer = Localizer(settings.language)
        self._message_placements = LocalizedWindowTextFactory.from_language(
            fonts, settings.language, role=EVENT_MESSAGE_FONT_ROLE,
        )
        self.message_window = WindowFactory(
            self._message_placements.font, text_style=self._message_placements.apply,
        ).create(*EVENT_MESSAGE_WINDOW_GRID)
        self._placements = LocalizedWindowTextFactory.from_language(fonts, settings.language)
        windows = WindowFactory(self._placements.font, text_style=self._placements.apply)
        self.candidate_window = windows.create(*ROSTER_GRID)
        self.detail_window = windows.create(*DETAIL_GRID)
        action_text_width = max(self._placements.text_width(self._text(key)) for key in (
            "join", "leave", "remove", "cancel_remove", "inspect", "back",
        ))
        action_width = (action_text_width + TEXT_GRID_X - 1) // TEXT_GRID_X + 6
        action_height = 16
        self.action_window = windows.create(
            self.detail_window.x + self.detail_window.width - action_width,
            self.detail_window.y + self.detail_window.height - action_height,
            action_width, action_height,
        )
        self._page = 0
        self._page_count = max(1, (len(self._roster) + CANDIDATES_PER_PAGE - 1) // CANDIDATES_PER_PAGE)
        self._member = self._roster[0] if self._roster else None
        self._action_cursor: WindowCursor | None = None
        self.confirmation_window: Window | None = None
        self._error: MessageOverlay | None = None
        self.preview: MemberPreviewOverlay | None = None
        self._refresh_roster()
        self._refresh_detail()

    def _text(self, key: str) -> str:
        return self._texts.text(f"event.trial_party.{key}", self._localizer)

    @property
    def _draft_keys(self) -> tuple[str, ...]:
        return (*self._fixed_keys, *self._selected)

    def _refresh_message(self) -> None:
        window = self.message_window
        window.clear_texts()
        first_y = EVENT_MESSAGE_FIRST_TEXT_Y
        if self.confirmation_window is not None:
            lines = self._texts.lines("event.trial_party.cancel_confirm", self._localizer)
            for index, line in enumerate(lines):
                window.add_text(line, EVENT_MESSAGE_TEXT_X, first_y + index * EVENT_MESSAGE_CJK_LINE_STEP)
            return
        second_y = first_y + EVENT_MESSAGE_CJK_LINE_STEP
        limit = str(self._member_limit)
        window.add_text(self._text("prompt"), EVENT_MESSAGE_TEXT_X, first_y)
        window.add_text(self._texts.formatted_text(
            "event.trial_party.member_limit", self._localizer, {"COUNT": limit},
        ), EVENT_MESSAGE_TEXT_X, second_y)
        if self._page_count > 1:
            page = f"{self._page + 1}/{self._page_count}"
            page_grid_width = (self._message_placements.text_width(page) + TEXT_GRID_X - 1) // TEXT_GRID_X
            window.add_text(page, window.width - EVENT_MESSAGE_TEXT_X - page_grid_width, first_y)

    def _refresh_roster(self, keep_key: str | None = None) -> None:
        window = self.candidate_window
        window.clear_texts()
        draft = self._draft_keys
        positions = {key: number for number, key in enumerate(draft, start=1)}
        self._refresh_message()
        targets = []
        start = self._page * CANDIDATES_PER_PAGE
        for index, member in enumerate(self._roster[start:start + CANDIDATES_PER_PAGE]):
            key = member.definition.key
            color = self._member_color(key)
            row, column = divmod(index, len(CANDIDATE_COLUMNS))
            x, y = CANDIDATE_COLUMNS[column], CANDIDATE_FIRST_ROW + row * ROW_STEP
            if key in positions:
                window.add_text(format_number(positions[key]), x + 2, y, color=color)
            name = _fit_text(member.definition.localized_name(self._localizer), self._placements, CANDIDATE_NAME_WIDTH)
            window.add_text(name, x + 4, y, color=color)
            targets.append(CursorTarget(x, y, key=key))

        for action, x in (("confirm", 31), ("cancel", 50)):
            color = DISABLED_COLOR if action == "confirm" and self._required_keys.difference(draft) else DEFAULT_TEXT_COLOR
            window.add_text(self._text(action), x + 2, ROSTER_COMMAND_ROW, color=color)
            targets.append(CursorTarget(x, ROSTER_COMMAND_ROW, key=action))
        self.cursor = window.set_cursor(targets, active=self._action_cursor is None)
        if keep_key is not None:
            self.cursor.select_key(keep_key)

    def _member_color(self, key: str) -> int:
        return POSITIVE_COLOR if key in self._fixed_keys or key in self._required_keys else DEFAULT_TEXT_COLOR

    def _returns_on_departure(self, member: Member) -> bool:
        key = member.definition.key
        return member.is_npc and key in self._active_keys and key not in self._draft_keys

    def _pending_slots(self, member: Member) -> frozenset[EquipmentSlot]:
        if member.definition.key in self._removal_keys or self._returns_on_departure(member):
            return self._inventory.removable_equipment_slots(member)
        return frozenset()

    def _add_profile_texts(self, member: Member) -> None:
        window = self.detail_window
        key = member.definition.key
        name = member.definition.localized_name(self._localizer)
        if key in self._draft_keys[BATTLE_PARTY_MEMBER_COUNT:]:
            name += self._texts.text("term.formation.reserve", self._localizer)
        window.add_text(
            _fit_text(name, self._placements, PROFILE_NAME_WIDTH), HEADER_TEXT_X, PROFILE_NAME_ROW,
            color=self._member_color(key),
        )
        for y, key, current, maximum in (
            (PROFILE_NAME_ROW + ROW_STEP, "menu.member.hp", member.hp, member.max_hp),
            (PROFILE_NAME_ROW + 2 * ROW_STEP, "menu.member.mp", member.mp, member.max_mp),
        ):
            label = self._texts.text(key, self._localizer)
            window.add_text(f"{label}　{pad(current, 3)}／{pad(maximum, 3)}", HEADER_TEXT_X, y)

    def _refresh_detail(self) -> None:
        window = self.detail_window
        window.clear_texts()
        member = self._member
        if member is None:
            return
        self._add_profile_texts(member)
        pending = self._pending_slots(member)
        uses_both_hands = member.equipment.uses_both_hands and EquipmentSlot.RIGHT not in pending
        for row, slot in enumerate(EQUIPMENT_SLOTS):
            if slot is EquipmentSlot.LEFT and uses_both_hands:
                continue
            y = SLOT_FIRST_ROW + row * ROW_STEP
            window.add_text(f"%{slot.name}%：", SLOT_ICON_X, y)
            if slot in pending:
                continue
            item = member.equipment.item_at(slot)
            if item is not None:
                color = POSITIVE_COLOR if member.is_equipment_fixed(slot) else DEFAULT_TEXT_COLOR
                window.add_text(equipment_item_text(item, self._localizer), SLOT_ITEM_X, y, color=color)

    def _open_actions(self, member: Member, *, keep_key: str | None = None) -> None:
        window = self.action_window
        window.clear_texts()
        key = member.definition.key
        included = key in self._draft_keys
        can_change = (
            key not in self._fixed_keys and key not in self._required_keys
            if included else len(self._draft_keys) < self._member_limit
        )
        can_remove = not self._returns_on_departure(member) and bool(self._inventory.removable_equipment_slots(member))
        remove_label = "cancel_remove" if can_remove and key in self._removal_keys else "remove"
        actions = (
            ("party", "leave" if included else "join", can_change),
            ("remove", remove_label, can_remove),
            ("inspect", "inspect", True),
            ("back", "back", True),
        )
        targets = []
        for row, (action, label, enabled) in enumerate(actions):
            y = 2 + row * ROW_STEP
            window.add_text(self._text(label), 4, y, color=DEFAULT_TEXT_COLOR if enabled else DISABLED_COLOR)
            targets.append(CursorTarget(2, y, key=action, selectable=enabled))
        self._action_cursor = window.set_cursor(targets)
        if keep_key is not None:
            self._action_cursor.select_key(keep_key)
        self.cursor.active = False

    def _back_to_roster(self) -> None:
        self._action_cursor = None
        self.cursor.active = True
        self._refresh_detail()

    def _update_actions(self, input_state: InputState) -> None:
        assert self._action_cursor is not None and self._member is not None
        if input_state.cancel.triggered:
            self._back_to_roster()
        elif input_state.confirm.triggered:
            action = self._action_cursor.selected_key
            if action == "party":
                key = self._member.definition.key
                if key in self._selected:
                    self._selected.remove(key)
                else:
                    self._selected.append(key)
                    if len(self._draft_keys) == self._member_limit:
                        key = "confirm"
                play_se(EQUIP_SE_ID)
                self._back_to_roster()
                self._refresh_roster(keep_key=key)
            elif action == "remove":
                key = self._member.definition.key
                if key in self._removal_keys:
                    self._removal_keys.remove(key)
                else:
                    self._removal_keys.add(key)
                play_se(EQUIP_SE_ID)
                self._refresh_detail()
                self._open_actions(self._member, keep_key=action)
            elif action == "inspect":
                self.preview = MemberPreviewOverlay(
                    member=self._member, spells=self._spells, event_spell_keys=self._event_spell_keys,
                    settings=self._settings, texts=self._texts, fonts=self._fonts, faces=self._faces,
                    palette_shifter=self._palette_shifter, input_device=input_state.device,
                )
            else:
                self._back_to_roster()
        else:
            self.action_window.update(input_state.navigation)

    def show_inventory_full(self) -> None:
        self._error = MessageOverlay(
            lines=(self._text("inventory_full"),), settings=self._settings, fonts=self._fonts,
        )

    def update(self, input_state: InputState) -> TrialPartySelection | Literal[False] | None:
        if self.confirmation_window is not None:
            if input_state.cancel.triggered or input_state.confirm.triggered:
                if not input_state.cancel.triggered and self.confirmation_window.cursor.selected_key == "yes":
                    return False
                self.confirmation_window = None
                self.cursor.active = True
                self._refresh_message()
            else:
                self.confirmation_window.update(input_state.navigation)
            return None
        if self.preview is not None:
            if self.preview.update(input_state):
                self.preview = None
            return None
        if self._error is not None:
            if input_state.cancel.triggered or self._error.update(input_state):
                self._error = None
            return None
        if self._action_cursor is not None:
            self._update_actions(input_state)
            return None
        if input_state.cancel.triggered:
            self.cursor.select_key("cancel")
            return None
        if input_state.confirm.triggered:
            key = self.cursor.selected_key
            if key == "confirm":
                if self._required_keys.difference(self._selected):
                    self._on_invalid_action()
                    return None
                return TrialPartySelection(tuple(self._selected), frozenset(self._removal_keys))
            if key == "cancel":
                if tuple(self._selected) == self._initial_selection and not self._removal_keys:
                    return False
                self.confirmation_window = create_event_confirmation_window(
                    self._placements, yes=self._texts.text("settings.yes", self._localizer),
                    no=self._texts.text("settings.no", self._localizer),
                )
                self.cursor.active = False
                self._refresh_message()
                return None
            self._show_selected_member()
            self._open_actions(self._members[key])
            return None
        if input_state.navigation in (Direction.UP, Direction.DOWN):
            self._move_roster_row(input_state.navigation.dy)
        else:
            self.candidate_window.update(input_state.navigation)
        self._show_selected_member()
        return None

    def _show_selected_member(self) -> None:
        member = self._members.get(self.cursor.selected_key)
        if member is not None and member is not self._member:
            self._member = member
            self._refresh_detail()

    def _move_roster_row(self, step: int) -> None:
        target = self.cursor.selected_target
        last_row = max((target.y for target in self.cursor.targets if target.y != ROSTER_COMMAND_ROW), default=0)
        if step > 0 and target.y == last_row and self._page + 1 < self._page_count:
            self._page += 1
            self._refresh_roster()
            self._select_nearest(self.cursor, target.x, CANDIDATE_FIRST_ROW)
        elif step < 0 and target.y == CANDIDATE_FIRST_ROW and self._page > 0:
            self._page -= 1
            self._refresh_roster()
            self._select_nearest(self.cursor, target.x, CANDIDATE_FIRST_ROW + (ROWS_PER_PAGE - 1) * ROW_STEP)
        else:
            self._move_to_row(self.cursor, step)

    @staticmethod
    def _select_nearest(cursor: WindowCursor, x: int, y: int) -> None:
        nearest = min(
            (target for target in cursor.targets if target.y == y),
            key=lambda target: abs(target.x - x),
        )
        cursor.select_key(nearest.key)

    def _move_to_row(self, cursor: WindowCursor, step: int) -> None:
        current = cursor.selected_target
        rows = sorted({target.y for target in cursor.targets})
        next_y = rows[(rows.index(current.y) + step) % len(rows)]
        self._select_nearest(cursor, current.x, next_y)

    def draw(self) -> None:
        if self.preview is not None:
            self.preview.draw()
            return
        self.message_window.draw()
        self.candidate_window.draw()
        self.detail_window.draw()
        if self._action_cursor is not None:
            self.action_window.draw()
        if self._member is not None:
            self._draw_profile(self._member)
        if self._error is not None:
            self._error.draw()
        if self.confirmation_window is not None:
            self.confirmation_window.draw()

    def _draw_profile(self, member: Member) -> None:
        y = self.detail_window.pixel_y
        draw_member_face_at(
            member, x=12, y=y + 8, faces=self._faces,
            palette_shifter=self._palette_shifter, ailment_origin=(12, y + 40),
        )
        for kinds, row_y in (
            (equippable_proficiency_kinds(member), WEAPON_PROFICIENCY_Y),
            (SPELL_ICON_ORDER, SPELL_PROFICIENCY_Y),
        ):
            icon_y = y + row_y
            draw_proficiency_icons(kinds, PROFICIENCY_X, icon_y)
            draw_proficiency_levels(member, kinds, PROFICIENCY_X, icon_y + PROFICIENCY_LEVEL_Y_OFFSET)
