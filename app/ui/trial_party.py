"""Choose a Dragon Trial party and review the members' equipment."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

import pyxel

from input import Direction, InputState
from item import EquipmentSlot
from localization import LocalizedText, Localizer, format_number
from member import BATTLE_PARTY_MEMBER_COUNT, Member, ProficiencyKind
from rendering import PaletteShifter
from resources import FontResources
from state import Settings
from systems import InventorySystem
from text_catalog import TextCatalog

from .colors import DISABLED_COLOR, POSITIVE_COLOR
from .equipment_menu import (
    EQUIPMENT_SLOTS, HEADER_TEXT_X, MAIN_TEXT_X,
    PROFICIENCY_LEVEL_Y_OFFSET, draw_proficiency_icons, draw_proficiency_levels,
    equipment_item_text, equippable_proficiency_kinds,
)
from .event_message import MessageOverlay
from .localized_text import LocalizedWindowTextFactory
from .party_status import draw_member_face_at
from .text_format import pad
from .window import (
    DEFAULT_TEXT_COLOR, TEXT_GRID_X, CursorTarget, WindowCursor, WindowFactory,
)


ROSTER_GRID = (0, 0, 64, 25)
DETAIL_GRID = (0, 25, 64, 35)
ROW_STEP = 3
CANDIDATE_COLUMNS = (4, 24, 44)
CANDIDATE_NAME_WIDTH = (CANDIDATE_COLUMNS[1] - CANDIDATE_COLUMNS[0] - 6) * TEXT_GRID_X - 1
CANDIDATE_FIRST_ROW = 5
ROWS_PER_PAGE = 5
CANDIDATES_PER_PAGE = len(CANDIDATE_COLUMNS) * ROWS_PER_PAGE
ROSTER_COMMAND_ROW = 21
SLOT_FIRST_ROW = 12
SLOT_ICON_X = MAIN_TEXT_X
SLOT_ITEM_X = SLOT_ICON_X + 4
SLOT_GUIDE_X = 42
SLOT_BACK_ROW = 26
PROFILE_NAME_WIDTH = (DETAIL_GRID[2] - HEADER_TEXT_X - 2) * TEXT_GRID_X
SPELL_ICON_ORDER = (ProficiencyKind.MYSTIC, ProficiencyKind.SACRED, ProficiencyKind.NETHER)
PROFICIENCY_X = 144
WEAPON_PROFICIENCY_Y = 20
SPELL_PROFICIENCY_Y = 34


@dataclass(frozen=True)
class TrialPartySelection:
    companion_keys: tuple[str, ...]
    equipment_removals: dict[str, frozenset[EquipmentSlot]]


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
        inventory: InventorySystem, palette_shifter: PaletteShifter | None = None,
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
        self._removals: dict[str, frozenset[EquipmentSlot]] = {}
        self._inventory = inventory
        self._on_invalid_action = on_invalid_action
        self._settings = settings
        self._fonts = fonts
        self._texts = texts
        self._faces = faces
        self._palette_shifter = palette_shifter
        self._localizer = Localizer(settings.language)
        self._placements = LocalizedWindowTextFactory.from_language(fonts, settings.language)
        windows = WindowFactory(self._placements.font, text_style=self._placements.apply)
        self.candidate_window = windows.create(*ROSTER_GRID)
        self.detail_window = windows.create(*DETAIL_GRID)
        action_text_width = max(self._placements.text_width(self._text(key)) for key in (
            "join", "leave", "remove", "back",
        ))
        action_width = (action_text_width + TEXT_GRID_X - 1) // TEXT_GRID_X + 6
        self.action_window = windows.create(
            63 - action_width, DETAIL_GRID[1] + SLOT_FIRST_ROW, action_width, 13, transparent=True,
        )
        self._page = 0
        self._page_count = max(1, (len(self._roster) + CANDIDATES_PER_PAGE - 1) // CANDIDATES_PER_PAGE)
        self._member = self._roster[0] if self._roster else None
        self._action_cursor: WindowCursor | None = None
        self._slot_cursor: WindowCursor | None = None
        self._strikes: list[tuple[int, int, int]] = []
        self._error: MessageOverlay | None = None
        self._refresh_roster()
        self._refresh_detail()

    def _text(self, key: str) -> str:
        return self._texts.text(f"event.trial_party.{key}", self._localizer)

    @property
    def _draft_keys(self) -> tuple[str, ...]:
        return (*self._fixed_keys, *self._selected)

    def _refresh_roster(self, keep_key: str | None = None) -> None:
        window = self.candidate_window
        window.clear_texts()
        draft = self._draft_keys
        positions = {key: number for number, key in enumerate(draft, start=1)}
        window.add_text(self._text("title"), 3, 1)
        count = self._texts.formatted_text(
            "event.trial_party.count", self._localizer,
            {"CURRENT": format_number(len(draft)), "LIMIT": format_number(self._member_limit)},
        )
        count_grid_width = (self._placements.text_width(count) + TEXT_GRID_X - 1) // TEXT_GRID_X
        window.add_text(count, 61 - count_grid_width, 1)
        if self._page_count > 1:
            window.add_text(f"{self._page + 1}/{self._page_count}", 32, 1)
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

        return_count = sum(len(self._pending_slots(member)) for member in self._roster)
        if return_count:
            window.add_text(self._texts.formatted_text(
                "event.trial_party.return_count", self._localizer,
                {"COUNT": format_number(return_count)},
            ), 3, ROSTER_COMMAND_ROW)
        for action, x in (("confirm", 31), ("cancel", 50)):
            color = DISABLED_COLOR if action == "confirm" and self._required_keys.difference(draft) else DEFAULT_TEXT_COLOR
            window.add_text(self._text(action), x + 2, ROSTER_COMMAND_ROW, color=color)
            targets.append(CursorTarget(x, ROSTER_COMMAND_ROW, key=action))
        self.cursor = window.set_cursor(targets, active=self._action_cursor is None and self._slot_cursor is None)
        if keep_key is not None:
            self.cursor.select_key(keep_key)

    def _member_color(self, key: str) -> int:
        return POSITIVE_COLOR if key in self._fixed_keys or key in self._required_keys else DEFAULT_TEXT_COLOR

    def _returns_on_departure(self, member: Member) -> bool:
        key = member.definition.key
        return member.is_npc and key in self._active_keys and key not in self._draft_keys

    def _pending_slots(self, member: Member) -> frozenset[EquipmentSlot]:
        if self._returns_on_departure(member):
            return self._inventory.removable_equipment_slots(member)
        slots = self._removals.get(member.definition.key)
        if not slots:
            return frozenset()
        preview = self._inventory.preview_equipment_removals(member, slots)
        assert preview is not None
        return frozenset(
            slot for slot in EQUIPMENT_SLOTS
            if member.equipment.item_at(slot) is not None and preview.item_at(slot) is None
        )

    def _editable_slots(self, member: Member) -> frozenset[EquipmentSlot]:
        if self._returns_on_departure(member):
            return frozenset()
        selected = self._removals.get(member.definition.key, frozenset())
        dependent = self._pending_slots(member) - selected
        return frozenset(
            slot for slot in self._inventory.removable_equipment_slots(member) - dependent
            if self._inventory.preview_equipment_removals(member, selected ^ {slot}) is not None
        )

    def _add_profile_texts(self, member: Member) -> None:
        window = self.detail_window
        key = member.definition.key
        name = member.definition.localized_name(self._localizer)
        if key in self._draft_keys[BATTLE_PARTY_MEMBER_COUNT:]:
            name += self._texts.text("term.formation.reserve", self._localizer)
        window.add_text(_fit_text(name, self._placements, PROFILE_NAME_WIDTH), HEADER_TEXT_X, 2, color=self._member_color(key))
        for y, key, current, maximum in (
            (5, "menu.member.hp", member.hp, member.max_hp),
            (8, "menu.member.mp", member.mp, member.max_mp),
        ):
            label = self._texts.text(key, self._localizer)
            window.add_text(f"{label}　{pad(current, 3)}／{pad(maximum, 3)}", HEADER_TEXT_X, y)

    def _refresh_detail(self, *, choose_slots: bool = False, keep_slot: EquipmentSlot | None = None) -> None:
        window = self.detail_window
        window.clear_texts()
        window.clear_cursor()
        self._slot_cursor = None
        self._strikes.clear()
        member = self._member
        if member is None:
            return
        self._add_profile_texts(member)
        editable = self._editable_slots(member) if choose_slots else frozenset()
        pending = self._pending_slots(member)
        targets = []
        for row, slot in enumerate(EQUIPMENT_SLOTS):
            if slot is EquipmentSlot.LEFT and member.equipment.uses_both_hands:
                continue
            y = SLOT_FIRST_ROW + row * ROW_STEP
            window.add_text(f"%{slot.name}%：", SLOT_ICON_X, y)
            item = member.equipment.item_at(slot)
            if item is not None:
                color = DEFAULT_TEXT_COLOR
                if member.is_equipment_fixed(slot):
                    color = POSITIVE_COLOR
                elif slot in pending or (choose_slots and slot not in editable):
                    color = DISABLED_COLOR
                item_text = equipment_item_text(item, self._localizer)
                placement = window.add_text(item_text, SLOT_ITEM_X, y, color=color)
                if slot in pending:
                    x, pixel_y = window.text_position(placement)
                    width = self._placements.text_width(item_text)
                    self._strikes.append((x, pixel_y + 6, width))
            if slot in editable:
                targets.append(CursorTarget(SLOT_ICON_X - 2, y, key=slot))
        if choose_slots:
            window.add_text(self._text("select_slot"), SLOT_GUIDE_X, 21)
            window.add_text(self._text("back"), SLOT_GUIDE_X, SLOT_BACK_ROW)
            targets.append(CursorTarget(SLOT_GUIDE_X - 2, SLOT_BACK_ROW, key="back"))
            self._slot_cursor = window.set_cursor(targets)
            if keep_slot in editable:
                self._slot_cursor.select_key(keep_slot)

    def _open_actions(self, member: Member) -> None:
        window = self.action_window
        window.clear_texts()
        key = member.definition.key
        included = key in self._draft_keys
        can_change = (
            key not in self._fixed_keys and key not in self._required_keys
            if included else len(self._draft_keys) < self._member_limit
        )
        actions = (
            ("party", "leave" if included else "join", can_change),
            ("remove", "remove", bool(self._editable_slots(member))),
            ("back", "back", True),
        )
        targets = []
        for row, (action, label, enabled) in enumerate(actions):
            y = 2 + row * ROW_STEP
            window.add_text(self._text(label), 4, y, color=DEFAULT_TEXT_COLOR if enabled else DISABLED_COLOR)
            targets.append(CursorTarget(2, y, key=action, selectable=enabled))
        self._action_cursor = window.set_cursor(targets)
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
                self._back_to_roster()
                self._refresh_roster(keep_key=key)
            elif action == "remove":
                self._action_cursor = None
                self._refresh_detail(choose_slots=True)
            else:
                self._back_to_roster()
        else:
            self.action_window.update(input_state.navigation)

    def _update_slots(self, input_state: InputState) -> None:
        assert self._slot_cursor is not None and self._member is not None
        slot = self._slot_cursor.selected_key
        if input_state.cancel.triggered or (input_state.confirm.triggered and slot == "back"):
            self._back_to_roster()
        elif input_state.confirm.triggered:
            key = self._member.definition.key
            selected = self._removals.get(key, frozenset()) ^ {slot}
            if selected:
                self._removals[key] = selected
            else:
                self._removals.pop(key)
            self._refresh_detail(choose_slots=True, keep_slot=slot)
            self._refresh_roster(keep_key=key)
        elif input_state.navigation in (Direction.UP, Direction.DOWN):
            targets = self._slot_cursor.targets
            next_index = (self._slot_cursor.selected_index + input_state.navigation.dy) % len(targets)
            self._slot_cursor.select_key(targets[next_index].key)
        else:
            self.detail_window.update(input_state.navigation)

    def show_inventory_full(self) -> None:
        self._error = MessageOverlay(
            lines=(self._text("inventory_full"),), settings=self._settings, fonts=self._fonts,
        )

    def update(self, input_state: InputState) -> TrialPartySelection | Literal[False] | None:
        if self._error is not None:
            if input_state.cancel.triggered or self._error.update(input_state):
                self._error = None
            return None
        if self._slot_cursor is not None:
            self._update_slots(input_state)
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
                return TrialPartySelection(tuple(self._selected), dict(self._removals))
            if key == "cancel":
                return False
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
        self.candidate_window.draw()
        self.detail_window.draw()
        for x, y, width in self._strikes:
            pyxel.line(x, y, x + width - 1, y, DEFAULT_TEXT_COLOR)
        if self._action_cursor is not None:
            self.action_window.draw()
        if self._member is not None:
            self._draw_profile(self._member)
        if self._error is not None:
            self._error.draw()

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
