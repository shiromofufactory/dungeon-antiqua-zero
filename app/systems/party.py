"""Coordinate active-party membership without losing character state."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import copy
from typing import TYPE_CHECKING

if __package__ == "systems":
    from item import Item
    from member import FIORA_CHARACTER_KEY, MAX_PARTY_MEMBER_COUNT, CharacterType, FormationRow, Member
    from skill import Skill
    from state import INITIAL_SUB_PC_LIMIT
else:
    from ..item import Item
    from ..member import FIORA_CHARACTER_KEY, MAX_PARTY_MEMBER_COUNT, CharacterType, FormationRow, Member
    from ..skill import Skill
    from ..state import INITIAL_SUB_PC_LIMIT

if TYPE_CHECKING:
    from .inventory import InventorySystem


class PartySystemError(ValueError):
    """Raised when an event requests an invalid membership change."""


class SubPcLimitReached(PartySystemError):
    """Raised when recruiting another SUB would exceed the current limit."""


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
        if self._records[character_key].get("type") == CharacterType.SUB:
            sub_pc_count = sum(
                member.definition.character_type is CharacterType.SUB
                for member in self._active_party
            )
            if sub_pc_count >= sub_pc_limit:
                raise SubPcLimitReached("sub PC recruitment limit reached")
        if len(self._active_party) >= MAX_PARTY_MEMBER_COUNT:
            raise PartySystemError("party is full")
        member = self._prepare_joining_member(
            character_key, shared_experience, proficiency_level_limit,
        )
        member.has_joined = True
        self._character_states[character_key] = member
        self._active_party = (*self._active_party, member)
        return True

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
    ) -> bool:
        self._require_character(character_key)
        if character_key == FIORA_CHARACTER_KEY:
            raise PartySystemError("Fiora cannot leave the party")
        if not self.contains(character_key):
            return False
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

    def _require_character(self, character_key: str) -> None:
        if not isinstance(character_key, str):
            raise TypeError("character_key must be a string")
        if character_key not in self._records:
            raise PartySystemError(f"unknown character: {character_key}")


__all__ = ["PartySystem", "PartySystemError", "SubPcLimitReached"]
