"""Display the skills a character can learn from an event."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from input import InputState
from localization import Localizer, language_candidates
from member import Member
from resources import FontResources
from skill import Skill
from state import Settings
from text_catalog import TextCatalog

from .colors import DISABLED_COLOR
from .event_message import (
    EVENT_MESSAGE_CJK_LINE_STEP, EVENT_MESSAGE_FIRST_TEXT_Y, EVENT_MESSAGE_FONT_ROLE, EVENT_MESSAGE_TEXT_X,
    EVENT_MESSAGE_WINDOW_GRID,
)
from .localized_text import LocalizedWindowTextFactory
from .window import DEFAULT_TEXT_COLOR, CursorTarget, Window, WindowFactory

SKILL_WINDOW_GRID = (0, EVENT_MESSAGE_WINDOW_GRID[3], 64, 36)
SKILL_GUIDE_WINDOW_GRID = (0, 48, 64, 12)
SKILL_CONFIRM_CHOICE_WINDOW_GRID = (48, EVENT_MESSAGE_WINDOW_GRID[3], 16, 10)


class LearnSkillOverlay:
    """Return the selected skill key once the player accepts it."""

    def __init__(
        self, *, member: Member, skills: tuple[Skill, ...],
        learnable_skill_keys: frozenset[str], on_invalid_action: Callable[[], None],
        settings: Settings, texts: TextCatalog, fonts: FontResources,
    ) -> None:
        self._skills = {skill.key: skill for skill in skills}
        self._learnable_skill_keys = learnable_skill_keys
        self._on_invalid_action = on_invalid_action
        self._localizer = Localizer(settings.language)
        self._fonts = fonts
        self._texts = texts
        self._text_factory = LocalizedWindowTextFactory.from_language(fonts, settings.language)
        self._windows = WindowFactory(self._text_factory.font)

        message_text = LocalizedWindowTextFactory.from_language(
            fonts, settings.language, role=EVENT_MESSAGE_FONT_ROLE,
        )
        self._question = texts.formatted_text(
            "event.add_skill.question", self._localizer,
            {"MEMBER": str(self._localizer.value(member.definition.names, "name"))},
        )
        self.message_window = WindowFactory(message_text.font, text_style=message_text.apply).create(
            *EVENT_MESSAGE_WINDOW_GRID,
        )
        self._set_message((self._question,))
        placements = []
        targets = []
        for index, skill in enumerate(skills):
            column, row = divmod(index, 7)
            x, y = 8 + column * 28, 4 + row * 4
            localizer = self._skill_localizer(skill.names, "name")
            skill_labels = LocalizedWindowTextFactory.from_language(fonts, localizer.language)
            color = DEFAULT_TEXT_COLOR if skill.key in learnable_skill_keys else DISABLED_COLOR
            placements.append(skill_labels.create(skill.localized_name(localizer), x, y, color=color))
            targets.append(CursorTarget(x - 3, y, key=skill.key))
        self.window = self._windows.create(*SKILL_WINDOW_GRID, placements)
        self.cursor = self.window.set_cursor(tuple(targets))
        self.cursor.select_key(next(skill.key for skill in skills if skill.key in learnable_skill_keys))
        self.detail_window = self._build_detail_window()
        self.confirmation_window: Window | None = None

    def _skill_localizer(self, fields: Mapping[str, object], prefix: str) -> Localizer:
        language = next((
            language for language in language_candidates(self._localizer.language)
            if fields.get(f"{prefix}_{language.value}")
        ), self._localizer.language)
        return Localizer(language)

    def _build_detail_window(self) -> Window:
        skill = self._skills[self.cursor.selected_key]
        localizer = self._skill_localizer(skill.descriptions, "description")
        lines = skill.localized_description(localizer)
        description_text = LocalizedWindowTextFactory.from_language(self._fonts, localizer.language)
        return self._windows.create(
            *SKILL_GUIDE_WINDOW_GRID,
            (description_text.create(line, 4, 2 + index * 3) for index, line in enumerate(lines[:2])),
        )

    def _set_message(self, lines: tuple[str, ...]) -> None:
        self.message_window.clear_texts()
        for index, line in enumerate(lines):
            self.message_window.add_text(
                line, EVENT_MESSAGE_TEXT_X, EVENT_MESSAGE_FIRST_TEXT_Y + index * EVENT_MESSAGE_CJK_LINE_STEP,
            )

    def _start_confirmation(self) -> None:
        skill = self._skills[self.cursor.selected_key]
        lines = self._texts.formatted_lines(
            "event.add_skill.confirm", self._localizer,
            {"SKILL": str(self._localizer.value(skill.names, "name"))},
        )
        self._set_message(lines)
        choices = (("yes", 2), ("no", 5))
        self.confirmation_window = self._windows.create(
            *SKILL_CONFIRM_CHOICE_WINDOW_GRID,
            (self._text_factory.create(
                self._texts.text(f"settings.{key}", self._localizer), 5, y,
            ) for key, y in choices),
        )
        self.confirmation_window.set_cursor(tuple(CursorTarget(3, y, key=key) for key, y in choices))
        self.cursor.active = False

    def update(self, input_state: InputState) -> str | None:
        if self.confirmation_window is not None:
            canceled = input_state.cancel.triggered
            if canceled or input_state.confirm.triggered:
                if not canceled and self.confirmation_window.cursor.selected_key == "yes":
                    return self.cursor.selected_key
                self.confirmation_window = None
                self._set_message((self._question,))
                self.cursor.active = True
            else:
                self.confirmation_window.update(input_state.navigation)
            return None
        if input_state.confirm.triggered:
            if self.cursor.selected_key in self._learnable_skill_keys:
                self._start_confirmation()
            else:
                self._on_invalid_action()
        elif self.window.update(input_state.navigation):
            self.detail_window = self._build_detail_window()
        return None

    def draw(self) -> None:
        self.message_window.draw()
        self.window.draw()
        self.detail_window.draw()
        if self.confirmation_window is not None:
            self.confirmation_window.draw()
