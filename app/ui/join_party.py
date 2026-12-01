"""Present recruitment choices and the candidate's read-only views."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from enum import Enum
from typing import Literal

from input import Direction, InputState
from localization import Localizer
from member import Member
from rendering import PaletteShifter
from resources import FontResources
from spell import Spell
from state import Settings
from text_catalog import TextCatalog

from .event_message import (
    EVENT_MESSAGE_FIRST_TEXT_Y,
    EVENT_MESSAGE_FONT_ROLE,
    EVENT_MESSAGE_TEXT_X,
    EVENT_MESSAGE_WINDOW_GRID,
    MessageOverlay,
)
from .localized_text import LocalizedWindowTextFactory
from .spell_menu import SpellMenuOverlay, SpellSelectionPhase
from .status_menu import StatusMenuOverlay, StatusSelectionPhase
from .window import TEXT_GRID_X, CursorTarget, Window, WindowCursor, WindowFactory


def _create_choice_window(
    dialog_text: LocalizedWindowTextFactory, labels: Mapping[object, str],
    *, horizontal_navigation: bool = False,
) -> tuple[Window, WindowCursor]:
    label_width = max(dialog_text.text_width(label) for label in labels.values())
    text_x = 6
    width = (label_width + TEXT_GRID_X - 1) // TEXT_GRID_X + text_x + 3
    width += width % 2
    height = 16
    window = WindowFactory(dialog_text.font).create(
        (EVENT_MESSAGE_WINDOW_GRID[2] - width) // 2,
        (60 - height) // 2,
        width,
        height,
        tuple(
            dialog_text.create(label, text_x, 2 + index * 4)
            for index, label in enumerate(labels.values())
        ),
        horizontal_navigation=horizontal_navigation,
    )
    cursor = window.set_cursor(tuple(
        CursorTarget(text_x - 2, 2 + index * 4, key=choice)
        for index, choice in enumerate(labels)
    ))
    return window, cursor


class _JoinChoice(Enum):
    ACCEPT = "event.join_party.accept"
    INSPECT = "event.join_party.inspect"
    DECLINE = "event.join_party.decline"


class JoinPartyOverlay:
    def __init__(
        self,
        *,
        candidate: Member,
        spells: Mapping[str, Spell],
        event_spell_keys: Collection[str],
        settings: Settings,
        texts: TextCatalog,
        fonts: FontResources,
        faces: object,
        palette_shifter: PaletteShifter | None = None,
    ) -> None:
        self.spells = spells
        self.event_spell_keys = event_spell_keys
        self._view_options = dict(
            party=(candidate,),
            settings=settings,
            texts=texts,
            fonts=fonts,
            faces=faces,
            palette_shifter=palette_shifter,
        )
        self.preview: StatusMenuOverlay | SpellMenuOverlay | None = None

        localizer = Localizer(settings.language)
        question = texts.formatted_text(
            "event.join_party.question",
            localizer,
            {"MEMBER": candidate.definition.localized_name(localizer)},
        )
        dialog_text = LocalizedWindowTextFactory.from_language(
            fonts, settings.language, role=EVENT_MESSAGE_FONT_ROLE,
        )
        self.message_window = WindowFactory(dialog_text.font).create(
            *EVENT_MESSAGE_WINDOW_GRID,
            (dialog_text.create(question, EVENT_MESSAGE_TEXT_X, EVENT_MESSAGE_FIRST_TEXT_Y),),
        )
        labels = {choice: texts.text(choice.value, localizer) for choice in _JoinChoice}
        self.choice_window, self.cursor = _create_choice_window(dialog_text, labels)

    def _show_status(self, input_state: InputState) -> None:
        self.preview = StatusMenuOverlay(
            **self._view_options,
            input_device=input_state.device,
            show_page_navigation=True,
        )

    def update(self, input_state: InputState) -> bool | None:
        """Return the recruitment decision once the player accepts or declines."""

        preview = self.preview
        if preview is not None:
            if (
                not input_state.cancel.triggered
                and preview.phase in (StatusSelectionPhase.STATUS, SpellSelectionPhase.CASTER)
                and (
                    input_state.navigation in (Direction.LEFT, Direction.RIGHT)
                    or input_state.previous_page.triggered
                    or input_state.next_page.triggered
                )
            ):
                if isinstance(preview, StatusMenuOverlay):
                    self.preview = SpellMenuOverlay(
                        **self._view_options,
                        spells=self.spells,
                        event_spell_keys=self.event_spell_keys,
                        read_only=True,
                    )
                else:
                    self._show_status(input_state)
            elif preview.update(input_state):
                self.preview = None
            return None

        if input_state.cancel.triggered:
            return False
        if input_state.confirm.triggered:
            choice = self.cursor.selected_key
            if choice is _JoinChoice.INSPECT:
                self._show_status(input_state)
                return None
            return choice is _JoinChoice.ACCEPT
        self.choice_window.update(input_state.navigation)
        return None

    def draw(self) -> None:
        if self.preview is not None:
            self.preview.draw()
            return
        self.message_window.draw()
        self.choice_window.draw()


class JoinPartyReplacementOverlay:
    """Keep the capacity message on screen while choosing whom to dismiss."""

    _CANDIDATES_PER_PAGE = 2

    def __init__(
        self, *, message: MessageOverlay, candidates: tuple[Member, ...],
        settings: Settings, texts: TextCatalog, fonts: FontResources,
    ) -> None:
        self.message = message
        localizer = Localizer(settings.language)
        self._dialog_text = LocalizedWindowTextFactory.from_language(
            fonts, settings.language, role=EVENT_MESSAGE_FONT_ROLE,
        )
        self._abandon_label = texts.text("event.join_party.abandon", localizer)
        self._members = tuple(
            (member.definition.key, texts.formatted_text(
                "event.join_party.dismiss", localizer,
                {"MEMBER": member.definition.localized_name(localizer)},
            ))
            for member in candidates
        )
        count = self._CANDIDATES_PER_PAGE
        self._page_count = max(1, (len(self._members) + count - 1) // count)
        self._page = 0
        self._build_choices()

    def _build_choices(self) -> None:
        start = self._page * self._CANDIDATES_PER_PAGE
        members = self._members[start : start + self._CANDIDATES_PER_PAGE]
        labels = {False: self._abandon_label, **dict(members)}
        self.choice_window, self.cursor = _create_choice_window(
            self._dialog_text, labels, horizontal_navigation=self._page_count > 1,
        )

    def update(self, input_state: InputState) -> str | Literal[False] | None:
        if input_state.cancel.triggered:
            return False
        if not self.message.ready_for_choice:
            self.message.update(input_state)
            return None
        if input_state.confirm.triggered:
            return self.cursor.selected_key
        if self._page_count > 1:
            if input_state.navigation is Direction.LEFT or input_state.previous_page.triggered:
                self._page = (self._page - 1) % self._page_count
                self._build_choices()
            elif input_state.navigation is Direction.RIGHT or input_state.next_page.triggered:
                self._page = (self._page + 1) % self._page_count
                self._build_choices()
        self.choice_window.update(input_state.navigation)
        return None

    def draw(self) -> None:
        ready = self.message.ready_for_choice
        self.message.draw(show_wait_arrow=not ready)
        if ready:
            self.choice_window.draw()


class LeavePartyOverlay:
    """Ask whether to dismiss a companion, or show that they must stay."""

    def __init__(
        self, *, member: Member, can_leave: bool,
        settings: Settings, texts: TextCatalog, fonts: FontResources,
    ) -> None:
        localizer = Localizer(settings.language)
        if can_leave:
            line = texts.formatted_text(
                "event.leave_party.question", localizer,
                {"MEMBER": member.definition.localized_name(localizer)},
            )
            dialog_text = LocalizedWindowTextFactory.from_language(
                fonts, settings.language, role=EVENT_MESSAGE_FONT_ROLE,
            )
            self.choice_window, self.cursor = _create_choice_window(dialog_text, {
                False: texts.text("event.leave_party.stay", localizer),
                True: texts.text("event.leave_party.dismiss", localizer),
            })
        else:
            line = texts.text("event.leave_party.locked", localizer)
            self.choice_window = self.cursor = None
        self.message = MessageOverlay(lines=(line,), settings=settings, fonts=fonts)

    def update(self, input_state: InputState) -> bool | None:
        if input_state.cancel.triggered:
            return False
        if self.choice_window is None:
            return False if self.message.update(input_state) else None
        if not self.message.ready_for_choice:
            self.message.update(input_state)
            return None
        if input_state.confirm.triggered:
            return self.cursor.selected_key is True
        self.choice_window.update(input_state.navigation)
        return None

    def draw(self) -> None:
        ready = self.choice_window is not None and self.message.ready_for_choice
        self.message.draw(show_wait_arrow=not ready)
        if ready:
            self.choice_window.draw()
