"""Skill data independent of UI and Pyxel."""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping

if __package__ == "":
    from localization import Localizer
else:
    from .localization import Localizer


EVENT_SKILL_CHARACTER_KEYS = ("Fiora", "Cerion")
EVENT_GRANTABLE_SKILL_KEYS = (
    "Aim", "Hide", "Identify", "Pray", "Cover", "Focus", "Two-Handed",
    "Dual-Wield", "Power Hit", "Lethal", "Regenerate", "Retaliate", "Reflect", "Vigilance",
)


class SkillDataError(ValueError):
    """Raised when a skill record cannot be interpreted safely."""


@dataclass(frozen=True)
class Skill:
    """Immutable skill identity, command, and localized display data."""

    key: str
    names: Mapping[str, str]
    descriptions: Mapping[str, tuple[str, ...]]
    command: str = ""

    @classmethod
    def from_record(cls, record: Mapping[str, object]) -> Skill:
        """Validate and normalize a skill record."""

        if not isinstance(record, Mapping):
            raise SkillDataError("skill must be an object")

        key = record.get("name_en")
        if not isinstance(key, str) or not key:
            raise SkillDataError("skill.name_en must be a non-empty string")
        command = record.get("command", "")
        if not isinstance(command, str):
            raise SkillDataError("skill.command must be a string")

        names: dict[str, str] = {}
        descriptions: dict[str, tuple[str, ...]] = {}
        for field, value in record.items():
            if field.startswith("name_"):
                if not isinstance(value, str):
                    raise SkillDataError(f"skill.{field} must be a string")
                names[field] = value
            elif field.startswith("description_"):
                if not isinstance(value, list) or not all(
                    isinstance(line, str) for line in value
                ):
                    raise SkillDataError(
                        f"skill.{field} must be an array of strings"
                    )
                descriptions[field] = tuple(value)
        if not any(names.values()):
            raise SkillDataError("skill must have a non-empty localized name")

        return cls(
            key=key,
            names=MappingProxyType(names),
            descriptions=MappingProxyType(descriptions),
            command=command,
        )

    def localized_name(self, localizer: Localizer) -> str:
        """Return the skill name normalized for the selected language."""

        if not isinstance(localizer, Localizer):
            raise TypeError("localizer must be a Localizer")
        try:
            name = localizer.text(self.names, "name")
        except TypeError as error:
            raise SkillDataError("localized skill name must be a string") from error
        if not name:
            raise SkillDataError(f"localized skill name is missing: {self.key}")
        return name

    def localized_description(self, localizer: Localizer) -> tuple[str, ...]:
        """Return localized description lines in their authored layout."""

        if not isinstance(localizer, Localizer):
            raise TypeError("localizer must be a Localizer")
        line_count = max(
            (len(lines) for lines in self.descriptions.values()),
            default=0,
        )
        result: list[str] = []
        for index in range(line_count):
            record = {
                field: lines[index]
                for field, lines in self.descriptions.items()
                if index < len(lines)
            }
            line = localizer.text(record, "description")
            if line:
                result.append(line)
        return tuple(result)
