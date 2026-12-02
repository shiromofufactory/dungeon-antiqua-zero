"""Display the skills a character can learn from an event."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal

from input import InputAction, InputDevice, InputState
from localization import Localizer, language_candidates
from member import Member
from resources import FontResources, FontRole
from skill import Skill
from state import Settings
from text_catalog import TextCatalog

from .input_icons import input_icon_tag
from .localized_text import LocalizedWindowTextFactory
from .window import CursorTarget, Window, WindowFactory


class LearnSkillOverlay:
    """Return one skill key on confirmation or False when canceled."""

    def __init__(
        self, *, member: Member, skills: tuple[Skill, ...],
        settings: Settings, texts: TextCatalog, fonts: FontResources,
    ) -> None:
        self._skills = {skill.key: skill for skill in skills}
        self._localizer = Localizer(settings.language)
        self._fonts = fonts
        labels = LocalizedWindowTextFactory.from_language(fonts, settings.language, role=FontRole.LARGE)
        self._detail_text = LocalizedWindowTextFactory.from_language(fonts, settings.language)
        self._windows = WindowFactory(labels.font)
        self._guide = texts.text("event.add_skill.guide", self._localizer)
        self._device = InputDevice.KEYBOARD

        question = texts.formatted_text(
            "event.add_skill.question", self._localizer,
            {"MEMBER": str(self._localizer.value(member.definition.names, "name"))},
        )
        placements = [labels.create(question, 4, 3)]
        targets = []
        for index, skill in enumerate(skills):
            column, row = divmod(index, 7)
            x, y = 8 + column * 28, 8 + row * 4
            localizer = self._skill_localizer(skill.names, "name")
            skill_labels = LocalizedWindowTextFactory.from_language(fonts, localizer.language, role=FontRole.LARGE)
            placements.append(skill_labels.create(skill.localized_name(localizer), x, y))
            targets.append(CursorTarget(x - 3, y, key=skill.key))
        self.window = self._windows.create(2, 4, 60, 39, tuple(placements), opened=True)
        self.cursor = self.window.set_cursor(tuple(targets))
        self.detail_window = self._build_detail_window()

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
        guide = self._guide.replace(
            "%CONFIRM%", input_icon_tag(InputAction.CONFIRM, self._device),
        ).replace(
            "%CANCEL%", input_icon_tag(InputAction.CANCEL, self._device),
        )
        return self._windows.create(
            2, 43, 60, 13,
            (
                *(description_text.create(line, 4, 2 + index * 3) for index, line in enumerate(lines[:2])),
                self._detail_text.create(guide, 4, 9),
            ),
            opened=True,
        )

    def update(self, input_state: InputState) -> str | Literal[False] | None:
        if input_state.cancel.triggered:
            return False
        if input_state.confirm.triggered:
            return self.cursor.selected_key
        if self.window.update(input_state.navigation) or input_state.device != self._device:
            self._device = input_state.device
            self.detail_window = self._build_detail_window()
        return None

    def draw(self) -> None:
        self.window.draw()
        self.detail_window.draw()
