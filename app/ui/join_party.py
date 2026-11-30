"""Present an optional recruitment and its candidate's read-only views."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from enum import Enum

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
)
from .localized_text import LocalizedWindowTextFactory
from .spell_menu import SpellMenuOverlay, SpellSelectionPhase
from .status_menu import StatusMenuOverlay, StatusSelectionPhase
from .window import TEXT_GRID_X, CursorTarget, WindowFactory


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
        label_width = max(dialog_text.text_width(label) for label in labels.values())
        text_x = 6
        width = (label_width + TEXT_GRID_X - 1) // TEXT_GRID_X + text_x + 3
        width += width % 2
        height = 16
        self.choice_window = WindowFactory(dialog_text.font).create(
            (EVENT_MESSAGE_WINDOW_GRID[2] - width) // 2,
            (60 - height) // 2,
            width,
            height,
            tuple(
                dialog_text.create(label, text_x, 2 + index * 4)
                for index, label in enumerate(labels.values())
            ),
        )
        self.cursor = self.choice_window.set_cursor(
            tuple(
                CursorTarget(text_x - 2, 2 + index * 4, key=choice)
                for index, choice in enumerate(labels)
            )
        )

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
