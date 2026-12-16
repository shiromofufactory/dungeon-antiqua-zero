"""Debug-only party state editing independent of Pyxel and screen layout."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence

if __package__ == "systems":
    from event_flags import FIORA_AWAKENED
    from item import Item
    from member import (
        FIORA_CHARACTER_KEY,
        MAX_MEMBER_SKILL_COUNT,
        MAX_INTERNAL_LEVEL,
        MIN_INTERNAL_LEVEL,
        CharacterDefinition,
        Member,
        Proficiency,
        ProficiencyKind,
        required_experience_for_level,
    )
    from skill import Skill
    from state import MAX_PARTY_MEMBER_COUNT
else:
    from ..event_flags import FIORA_AWAKENED
    from ..item import Item
    from ..member import (
        FIORA_CHARACTER_KEY,
        MAX_MEMBER_SKILL_COUNT,
        MAX_INTERNAL_LEVEL,
        MIN_INTERNAL_LEVEL,
        CharacterDefinition,
        Member,
        Proficiency,
        ProficiencyKind,
        required_experience_for_level,
    )
    from ..skill import Skill
    from ..state import MAX_PARTY_MEMBER_COUNT

MIN_OTHER_MEMBER_COUNT = 0
MAX_OTHER_MEMBER_COUNT = MAX_PARTY_MEMBER_COUNT - 1


class DebugPartyError(ValueError):
    """Raised when a requested debug party state is invalid."""


class DebugPartyEditor:
    """Own an editable debug party and recreate level-dependent state."""

    def __init__(
        self,
        character_records: Sequence[Mapping[str, object]],
        *,
        items: Mapping[str, Item],
        skills: Mapping[str, Skill],
        party: Sequence[Member],
        shared_experience: int,
        character_states: Mapping[str, Member] | None = None,
        event_flags: Collection[str] = (),
    ) -> None:
        if not isinstance(character_records, Sequence):
            raise TypeError("character_records must be a sequence")
        if not isinstance(items, Mapping):
            raise TypeError("items must be a mapping")
        if not isinstance(skills, Mapping):
            raise TypeError("skills must be a mapping")
        if not all(
            isinstance(key, str)
            and isinstance(skill, Skill)
            and key == skill.key
            for key, skill in skills.items()
        ):
            raise TypeError(
                "skills must map stable skill keys to matching Skill values"
            )
        if not isinstance(party, Sequence) or not all(
            isinstance(member, Member) for member in party
        ):
            raise TypeError("party must be a sequence of Member values")
        if isinstance(shared_experience, bool) or not isinstance(shared_experience, int):
            raise TypeError("shared_experience must be an integer")
        if shared_experience < 0:
            raise ValueError("shared_experience must not be negative")

        records_by_key: dict[str, Mapping[str, object]] = {}
        definitions: list[CharacterDefinition] = []
        for record in character_records:
            definition = CharacterDefinition.from_record(record)
            if definition.key in records_by_key:
                raise DebugPartyError(
                    f"character key is duplicated: {definition.key}"
                )
            records_by_key[definition.key] = record
            definitions.append(definition)
        if FIORA_CHARACTER_KEY not in records_by_key:
            raise DebugPartyError("Fiora is missing from character records")

        party_by_key: dict[str, Member] = {}
        party_order: list[str] = []
        for member in party:
            key = member.definition.key
            if key not in records_by_key:
                raise DebugPartyError(
                    f"party member is not in character records: {key}"
                )
            if key in party_by_key:
                raise DebugPartyError(f"party member is duplicated: {key}")
            party_by_key[key] = member
            party_order.append(key)
        if FIORA_CHARACTER_KEY not in party_by_key:
            raise DebugPartyError("Fiora must be in the debug party")
        self._validate_other_member_count(len(party_by_key) - 1)

        self._records_by_key = records_by_key
        self._definitions = tuple(definitions)
        self._items = items
        self._skills = skills
        self._event_flags = event_flags
        self._shared_experience = shared_experience
        self._party_by_key = party_by_key
        self._character_states = dict(character_states or {})
        self._character_states.update(party_by_key)
        self._party_order = party_order
        self._baseline_level = party_by_key[FIORA_CHARACTER_KEY].internal_level

    @property
    def baseline_level(self) -> int:
        return self._baseline_level

    @property
    def shared_experience(self) -> int:
        return self._shared_experience

    @property
    def character_states(self) -> Mapping[str, Member]:
        return self._character_states

    def has_joined(self, character_key: str) -> bool:
        member = self._character_states.get(character_key)
        return member is not None and member.has_joined

    @property
    def candidate_definitions(self) -> tuple[CharacterDefinition, ...]:
        return self._definitions

    @property
    def candidate_skills(self) -> tuple[Skill, ...]:
        return tuple(self._skills.values())

    @property
    def selected_keys(self) -> frozenset[str]:
        return frozenset(self._party_by_key)

    @property
    def other_member_count(self) -> int:
        return len(self._party_by_key) - 1

    @property
    def party(self) -> tuple[Member, ...]:
        return tuple(self._party_by_key[key] for key in self._party_order)

    def member(self, character_key: str) -> Member:
        """Return one currently selected member by stable character key."""

        self._definition(character_key)
        try:
            return self._party_by_key[character_key]
        except KeyError as error:
            raise DebugPartyError(
                f"character is not in the debug party: {character_key}"
            ) from error

    def set_member_hp(self, character_key: str, hp: int) -> None:
        """Set current HP without changing independently editable conditions."""

        member = self.member(character_key)
        self._validate_current_value(hp, maximum=member.max_hp, name="HP")
        member.hp = hp

    def set_member_mp(self, character_key: str, mp: int) -> None:
        """Set current MP within the selected member's current maximum."""

        member = self.member(character_key)
        self._validate_current_value(mp, maximum=member.max_mp, name="MP")
        member.mp = mp

    def set_member_poisoned(self, character_key: str, poisoned: bool) -> None:
        """Freely set or clear a selected member's persistent poison state."""

        if not isinstance(poisoned, bool):
            raise TypeError("poisoned must be a boolean")
        self.member(character_key).poisoned = poisoned

    def set_member_paralyzed(self, character_key: str, paralyzed: bool) -> None:
        """Freely set or clear a selected member's paralysis state."""

        if not isinstance(paralyzed, bool):
            raise TypeError("paralyzed must be a boolean")
        self.member(character_key).paralyzed = paralyzed

    def set_member_proficiency(
        self,
        character_key: str,
        kind: ProficiencyKind,
        *,
        level: int,
        progress: int,
    ) -> None:
        """Set one proficiency directly using the member's existing aptitude."""

        member = self.member(character_key)
        current = member.proficiency(kind)
        try:
            edited = Proficiency(current.aptitude, level=level, progress=progress)
        except ValueError as error:
            raise DebugPartyError(str(error)) from error
        if level > current.max_level:
            raise DebugPartyError(f"level must be from 0 to {current.max_level}")
        if not current.aptitude and progress:
            raise DebugPartyError("disabled proficiency progress must be 0")
        member.proficiencies[kind] = edited

    def toggle_member_skill(self, character_key: str, skill_key: str) -> None:
        """Add or remove one catalog skill within the two-skill limit."""

        member = self.member(character_key)
        if not isinstance(skill_key, str):
            raise TypeError("skill_key must be a string")
        try:
            skill = self._skills[skill_key]
        except KeyError as error:
            raise DebugPartyError(f"unknown skill key: {skill_key}") from error
        if not isinstance(skill, Skill):
            raise TypeError(f"skills[{skill_key!r}] must be a Skill")
        if member.has_learned_skill(skill_key):
            member.skills = [
                current for current in member.skills if current.key != skill_key
            ]
        else:
            if len(member.skills) >= MAX_MEMBER_SKILL_COUNT:
                raise DebugPartyError(
                    "debug member skills must contain at most "
                    f"{MAX_MEMBER_SKILL_COUNT} skills"
                )
            member.skills.append(skill)

    def effective_internal_level(self, character_key: str) -> int:
        """Return one member's level relative to Fiora's baseline."""

        definition = self._definition(character_key)
        if character_key == FIORA_CHARACTER_KEY:
            return self._baseline_level
        return min(
            max(
                self._baseline_level + definition.level_difference,
                MIN_INTERNAL_LEVEL,
            ),
            MAX_INTERNAL_LEVEL,
        )

    def set_baseline_level(self, level: int) -> None:
        """Set party levels while retaining equipment, skills, and learned gains."""

        if isinstance(level, bool) or not isinstance(level, int):
            raise TypeError("debug party level must be an integer")
        if not MIN_INTERNAL_LEVEL <= level <= MAX_INTERNAL_LEVEL:
            raise DebugPartyError(
                f"debug party level must be from {MIN_INTERNAL_LEVEL} "
                f"to {MAX_INTERNAL_LEVEL}"
            )
        shared_experience = required_experience_for_level(level)
        experience_shift = shared_experience - self._shared_experience
        self._baseline_level = level
        self._shared_experience = shared_experience
        rebuilt_party: dict[str, Member] = {}
        for key in self._party_order:
            previous = self._party_by_key[key]
            member = self._new_member(key)
            member.formation_row = previous.formation_row
            member.equipment = previous.equipment
            member.event_equipment_overrides = previous.event_equipment_overrides.copy()
            member.skills = previous.skills.copy()
            member.ability_bonuses = previous.ability_bonuses
            member.ability_points = previous.ability_points
            for kind, proficiency in member.proficiencies.items():
                current = previous.proficiency(kind)
                proficiency.level = current.level
                proficiency.progress = current.progress
            member.max_mp = member.calculated_max_mp()
            member.mp = member.max_mp
            rebuilt_party[key] = member
        self._party_by_key = rebuilt_party
        self._character_states.update(self._party_by_key)
        for key, member in self._character_states.items():
            if key not in self._party_by_key and member.has_joined:
                member.experience_offset -= experience_shift
                member.refresh_internal_level(self._shared_experience)

    def toggle_member(self, character_key: str) -> None:
        """Add or remove a member while keeping a 1-to-6-person party."""

        self._definition(character_key)
        if character_key == FIORA_CHARACTER_KEY:
            raise DebugPartyError("Fiora cannot be removed from the debug party")
        if character_key in self._party_by_key:
            self._validate_other_member_count(self.other_member_count - 1)
            self._party_by_key[character_key].record_departure()
            del self._party_by_key[character_key]
            self._party_order.remove(character_key)
            return

        self._validate_other_member_count(self.other_member_count + 1)
        member = self._character_states.get(character_key)
        if member is None or not member.has_joined:
            member = self._new_member(character_key)
            self._character_states[character_key] = member
        else:
            member.refresh_rejoining_growth(self._shared_experience)
        self._party_by_key[character_key] = member
        self._party_order.append(character_key)

    def _new_member(self, character_key: str) -> Member:
        member = Member.from_record_at_internal_level(
            self._records_by_key[character_key],
            self.effective_internal_level(character_key),
            items=self._items,
            skills=self._skills,
        )
        if character_key == FIORA_CHARACTER_KEY and FIORA_AWAKENED in self._event_flags:
            member.awaken()
        member.set_joining_experience_offset(self._shared_experience)
        return member

    def _definition(self, character_key: str) -> CharacterDefinition:
        if not isinstance(character_key, str):
            raise TypeError("character_key must be a string")
        for definition in self._definitions:
            if definition.key == character_key:
                return definition
        raise DebugPartyError(f"unknown character key: {character_key}")

    @staticmethod
    def _validate_other_member_count(count: int) -> None:
        if not MIN_OTHER_MEMBER_COUNT <= count <= MAX_OTHER_MEMBER_COUNT:
            raise DebugPartyError(
                "debug party must contain Fiora and from 1 to "
                f"{MAX_PARTY_MEMBER_COUNT} total members"
            )

    @staticmethod
    def _validate_current_value(value: int, *, maximum: int, name: str) -> None:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"debug member {name} must be an integer")
        if not 0 <= value <= maximum:
            raise DebugPartyError(
                f"debug member {name} must be from 0 to {maximum}"
            )


__all__ = [
    "DebugPartyEditor",
    "DebugPartyError",
    "MAX_MEMBER_SKILL_COUNT",
    "MAX_OTHER_MEMBER_COUNT",
    "MIN_OTHER_MEMBER_COUNT",
]
