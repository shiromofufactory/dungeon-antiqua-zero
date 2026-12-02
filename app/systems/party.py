"""Coordinate active-party membership without losing character state."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from copy import copy
from typing import TYPE_CHECKING

if __package__ == "systems":
    from item import Item
    from member import (
        FIORA_CHARACTER_KEY,
        MAX_MEMBER_SKILL_COUNT, MAX_PARTY_MEMBER_COUNT,
        CharacterType, FormationRow, Member,
    )
    from skill import EVENT_GRANTABLE_SKILL_KEYS, EVENT_SKILL_CHARACTER_KEYS, Skill
    from state import INITIAL_SUB_PC_LIMIT
else:
    from ..item import Item
    from ..member import (
        FIORA_CHARACTER_KEY,
        MAX_MEMBER_SKILL_COUNT, MAX_PARTY_MEMBER_COUNT,
        CharacterType, FormationRow, Member,
    )
    from ..skill import EVENT_GRANTABLE_SKILL_KEYS, EVENT_SKILL_CHARACTER_KEYS, Skill
    from ..state import INITIAL_SUB_PC_LIMIT

if TYPE_CHECKING:
    from .inventory import InventorySystem


class PartySystemError(ValueError):
    """Raised when an event requests an invalid membership change."""


class SubPcLimitReached(PartySystemError):
    """Raised when recruiting a SUB would exceed either party capacity limit."""


class PartySystem:
    def __init__(
        self,
        *,
        character_records: Sequence[Mapping[str, object]],
        items: Mapping[str, Item],
        skills: Mapping[str, Skill],
        active_party: Sequence[Member],
        character_states: Mapping[str, Member] | None = None,
    ) -> None:
        self._records = {
            record.get("name_en"): record
            for record in character_records
            if isinstance(record.get("name_en"), str)
        }
        self._items = dict(items)
        self._skills = dict(skills)
        self.replace(active_party, character_states=character_states)

    @property
    def active_party(self) -> tuple[Member, ...]:
        return self._active_party

    @property
    def character_states(self) -> dict[str, Member]:
        return self._character_states

    def contains(self, character_key: str) -> bool:
        return any(
            member.definition.key == character_key for member in self._active_party
        )

    def replace(
        self,
        active_party: Sequence[Member],
        *,
        character_states: Mapping[str, Member] | None = None,
    ) -> None:
        party = tuple(active_party)
        if not party or len(party) > MAX_PARTY_MEMBER_COUNT:
            raise PartySystemError("party must contain from 1 to 6 members")
        keys = tuple(member.definition.key for member in party)
        if len(keys) != len(set(keys)):
            raise PartySystemError("party contains duplicate characters")
        if FIORA_CHARACTER_KEY not in keys:
            raise PartySystemError("party must contain Fiora")
        if character_states is None:
            states = {member.definition.key: member for member in party}
        else:
            states = dict(character_states)
            states.update((member.definition.key, member) for member in party)
        self._active_party = party
        self._character_states = states

    def join(
        self,
        character_key: str,
        *,
        shared_experience: int = 0,
        proficiency_level_limit: int | None = None,
        sub_pc_limit: int = INITIAL_SUB_PC_LIMIT,
        send_overflow_to_hideout: bool = False,
        replace_character_key: str | None = None,
        departure_locked_character_keys: Collection[str] = (),
    ) -> bool:
        if isinstance(shared_experience, bool) or not isinstance(
            shared_experience, int
        ):
            raise TypeError("shared_experience must be an integer")
        if shared_experience < 0:
            raise ValueError("shared_experience must not be negative")
        self._require_character(character_key)
        if self.contains(character_key):
            return False
        party_full = len(self._active_party) >= MAX_PARTY_MEMBER_COUNT
        is_sub = self._records[character_key].get("type") == CharacterType.SUB
        sub_overflow = is_sub and (party_full or self._sub_pc_count() >= sub_pc_limit)
        wait_at_hideout = sub_overflow and send_overflow_to_hideout
        if replace_character_key is not None:
            if not sub_overflow or wait_at_hideout or not any(
                member.definition.key == replace_character_key
                for member in self.sub_pc_replacement_candidates(
                    sub_pc_limit, departure_locked_character_keys,
                )
            ):
                raise PartySystemError("character cannot be replaced for this recruitment")
        elif sub_overflow and not wait_at_hideout:
            raise SubPcLimitReached("sub PC recruitment limit reached")
        elif party_full and not wait_at_hideout:
            raise PartySystemError("party is full")
        member = self._prepare_joining_member(
            character_key, shared_experience, proficiency_level_limit,
        )
        member.has_joined = True
        if wait_at_hideout:
            member.record_departure()
        else:
            if replace_character_key is not None:
                self.leave(
                    replace_character_key,
                    departure_locked_character_keys=departure_locked_character_keys,
                )
            self._active_party = (*self._active_party, member)
        self._character_states[character_key] = member
        return True

    def _sub_pc_count(self) -> int:
        return sum(
            member.definition.character_type is CharacterType.SUB
            for member in self._active_party
        )

    def set_departure_lock(
        self, character_key: str, *, locked: bool, departure_locked_character_keys: set[str],
    ) -> None:
        self._require_character(character_key)
        if not isinstance(locked, bool):
            raise TypeError("departure lock must be a boolean")
        if locked:
            departure_locked_character_keys.add(character_key)
        else:
            departure_locked_character_keys.discard(character_key)

    def can_leave_voluntarily(
        self, character_key: str, departure_locked_character_keys: Collection[str],
    ) -> bool:
        self._require_character(character_key)
        return character_key != FIORA_CHARACTER_KEY and character_key not in departure_locked_character_keys

    def sub_pc_replacement_candidates(
        self, sub_pc_limit: int, departure_locked_character_keys: Collection[str],
    ) -> tuple[Member, ...]:
        if self._sub_pc_count() > sub_pc_limit:
            return ()
        return tuple(
            member for member in self._active_party
            if member.definition.character_type is CharacterType.SUB
            and self.can_leave_voluntarily(member.definition.key, departure_locked_character_keys)
        )

    def preview_join(
        self,
        character_key: str,
        *,
        shared_experience: int,
        proficiency_level_limit: int | None = None,
    ) -> Member:
        """Calculate the candidate's joining stats without changing party state."""

        self._require_character(character_key)
        return self._prepare_joining_member(
            character_key, shared_experience, proficiency_level_limit, preview=True,
        )

    def _prepare_joining_member(
        self,
        character_key: str,
        shared_experience: int,
        proficiency_level_limit: int | None,
        *,
        preview: bool = False,
    ) -> Member:
        member = self._character_states.get(character_key)
        if member is None or not member.has_joined:
            fiora = next(
                member
                for member in self._active_party
                if member.definition.key == FIORA_CHARACTER_KEY
            )
            member = Member.from_record(
                self._records[character_key],
                items=self._items,
                skills=self._skills,
                fiora_internal_level=fiora.internal_level,
            )
            member.set_joining_experience_offset(shared_experience)
        else:
            if preview:
                member = copy(member)
                member.proficiencies = {
                    kind: copy(proficiency)
                    for kind, proficiency in member.proficiencies.items()
                }
            member.refresh_rejoining_growth(
                shared_experience, level_limit=proficiency_level_limit,
            )
        return member

    def leave(
        self, character_key: str, *, inventory: InventorySystem | None = None,
        departure_locked_character_keys: Collection[str] | None = None,
    ) -> bool:
        self._require_character(character_key)
        if character_key == FIORA_CHARACTER_KEY:
            raise PartySystemError("Fiora cannot leave the party")
        if not self.contains(character_key):
            return False
        if departure_locked_character_keys is not None and not self.can_leave_voluntarily(
            character_key, departure_locked_character_keys,
        ):
            raise PartySystemError("character cannot voluntarily leave the party")
        remaining = tuple(
            member
            for member in self._active_party
            if member.definition.key != character_key
        )
        if not remaining:
            raise PartySystemError("party must not be empty")
        member = self._character_states[character_key]
        if (
            inventory is not None
            and member.is_npc
            and not inventory.return_removable_equipment(member)
        ):
            raise PartySystemError("item capacity exceeded")
        member.record_departure()
        if not any(member.is_front_row for member in remaining):
            promoted = next(
                (member for member in remaining if member.is_alive and not member.paralyzed),
                remaining[0],
            )
            promoted.formation_row = FormationRow.FRONT
        self._active_party = remaining
        return True

    def recover_all(self, *, revive: bool = True) -> None:
        """Fully recover active members, optionally including those who have died."""

        for member in self._active_party:
            if revive or member.is_alive:
                member.fully_recover()

    def event_skill_choices(self, character_key: str) -> tuple[Skill, ...]:
        """Return the new skills this character can learn in an event."""
        if character_key not in EVENT_SKILL_CHARACTER_KEYS:
            raise PartySystemError(f"character cannot receive event skills: {character_key}")
        member = self._character_states.get(character_key)
        if member is None or not member.has_joined:
            raise PartySystemError(f"character has not joined: {character_key}")
        if len(member.skills) >= MAX_MEMBER_SKILL_COUNT:
            return ()
        unavailable = set(member.definition.initial_skill_keys)
        unavailable.update(skill.key for skill in member.skills)
        return tuple(
            self._skills[key] for key in EVENT_GRANTABLE_SKILL_KEYS
            if key in self._skills and key not in unavailable
        )

    def add_event_skill(self, character_key: str, skill_key: str) -> None:
        for skill in self.event_skill_choices(character_key):
            if skill.key == skill_key:
                self._character_states[character_key].skills.append(skill)
                return
        raise PartySystemError(f"skill cannot be added by an event: {character_key}, {skill_key}")

    def _require_character(self, character_key: str) -> None:
        if not isinstance(character_key, str):
            raise TypeError("character_key must be a string")
        if character_key not in self._records:
            raise PartySystemError(f"unknown character: {character_key}")


__all__ = ["PartySystem", "PartySystemError", "SubPcLimitReached"]
