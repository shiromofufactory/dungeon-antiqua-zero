"""Coordinate active-party membership without losing character state."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from copy import copy
from typing import TYPE_CHECKING

if __package__ == "systems":
    from item import Item
    from member import (
        BATTLE_PARTY_MEMBER_COUNT, FIORA_CHARACTER_KEY,
        MAX_MEMBER_SKILL_COUNT,
        CharacterType, FormationRow, Member,
    )
    from skill import EVENT_GRANTABLE_SKILL_KEYS, EVENT_SKILL_CHARACTER_KEYS, Skill
    from state import INITIAL_SUB_PC_LIMIT, MAX_PARTY_MEMBER_COUNT, valid_party_member_limit
else:
    from ..item import Item
    from ..member import (
        BATTLE_PARTY_MEMBER_COUNT, FIORA_CHARACTER_KEY,
        MAX_MEMBER_SKILL_COUNT,
        CharacterType, FormationRow, Member,
    )
    from ..skill import EVENT_GRANTABLE_SKILL_KEYS, EVENT_SKILL_CHARACTER_KEYS, Skill
    from ..state import INITIAL_SUB_PC_LIMIT, MAX_PARTY_MEMBER_COUNT, valid_party_member_limit

if TYPE_CHECKING:
    from .inventory import InventorySystem


class PartySystemError(ValueError):
    """Raised when an event requests an invalid membership change."""


class SubPcLimitReached(PartySystemError):
    """Raised when recruiting a SUB would exceed the SUB capacity limit."""


class PartyMemberLimitReached(PartySystemError):
    """Raised when recruiting would exceed the total party capacity limit."""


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
        party_member_limit: int = MAX_PARTY_MEMBER_COUNT,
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
        if not valid_party_member_limit(party_member_limit):
            raise PartySystemError("invalid party member limit")
        party_full = len(self._active_party) >= party_member_limit
        sub_overflow = self.is_sub_pc(character_key) and self._sub_pc_count() >= sub_pc_limit
        overflow = party_full or sub_overflow
        wait_at_hideout = overflow and send_overflow_to_hideout
        if replace_character_key is not None:
            if not overflow or wait_at_hideout or not any(
                member.definition.key == replace_character_key
                for member in self.recruitment_replacement_candidates(
                    character_key, party_member_limit=party_member_limit,
                    sub_pc_limit=sub_pc_limit, departure_locked_character_keys=departure_locked_character_keys,
                )
            ):
                raise PartySystemError("character cannot be replaced for this recruitment")
        elif party_full and not wait_at_hideout:
            raise PartyMemberLimitReached("party member limit reached")
        elif sub_overflow and not wait_at_hideout:
            raise SubPcLimitReached("sub PC recruitment limit reached")
        member = self._prepare_joining_member(
            character_key, shared_experience, proficiency_level_limit,
        )
        member.has_joined = True
        if wait_at_hideout:
            member.record_departure()
        elif replace_character_key is None:
            self._active_party = (*self._active_party, member)
        else:
            departing = self._character_states[replace_character_key]
            remaining = tuple(existing for existing in self._active_party if existing is not departing)
            self._complete_departures((departing,), (*remaining, member))
        self._character_states[character_key] = member
        return True

    def is_sub_pc(self, character_key: str) -> bool:
        return self._records[character_key].get("type") == CharacterType.SUB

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

    def set_hideout_eligibility(
        self, character_key: str, *, eligible: bool, hideout_eligible_character_keys: set[str],
    ) -> None:
        self._require_character(character_key)
        if not isinstance(eligible, bool):
            raise TypeError("hideout eligibility must be a boolean")
        if eligible:
            hideout_eligible_character_keys.add(character_key)
        else:
            hideout_eligible_character_keys.discard(character_key)

    def can_leave_voluntarily(
        self, character_key: str, departure_locked_character_keys: Collection[str],
    ) -> bool:
        self._require_character(character_key)
        return character_key != FIORA_CHARACTER_KEY and character_key not in departure_locked_character_keys

    def recruitment_replacement_candidates(
        self, character_key: str, *, party_member_limit: int, sub_pc_limit: int,
        departure_locked_character_keys: Collection[str],
    ) -> tuple[Member, ...]:
        incoming_sub = self.is_sub_pc(character_key)
        remaining_sub_count = self._sub_pc_count() - (0 if incoming_sub else 1)
        if len(self._active_party) > party_member_limit or remaining_sub_count > sub_pc_limit:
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
        self._complete_departures((member,), remaining)
        return True

    def leave_all_sub_pcs(self) -> None:
        departing = tuple(
            member for member in self._active_party
            if member.definition.character_type is CharacterType.SUB
            and member.definition.key != FIORA_CHARACTER_KEY
        )
        if departing:
            keys = {member.definition.key for member in departing}
            remaining = tuple(
                member for member in self._active_party if member.definition.key not in keys
            )
            self._complete_departures(departing, remaining)

    def refresh_hideout_growth(
        self, hideout_eligible_character_keys: Collection[str], *,
        shared_experience: int, proficiency_level_limit: int | None,
    ) -> None:
        """Apply pending growth to every joined member waiting at the hideout."""

        active_keys = {member.definition.key for member in self._active_party}
        for key, member in self._character_states.items():
            if key in hideout_eligible_character_keys and key not in active_keys and member.has_joined:
                member.refresh_departed_growth(shared_experience, level_limit=proficiency_level_limit)

    def trial_party_candidates(
        self, hideout_eligible_character_keys: Collection[str], fixed_keys: Collection[str],
    ) -> tuple[Member, ...]:
        active_keys = tuple(member.definition.key for member in self._active_party)
        ordered_keys = (*active_keys, *(key for key in self._records if key not in active_keys))
        return tuple(
            member for key in ordered_keys
            if key in hideout_eligible_character_keys and key not in fixed_keys
            and (member := self._character_states.get(key)) is not None
            and member.has_joined
        )

    def trial_party_fixed_keys(
        self, hideout_eligible_character_keys: Collection[str],
        departure_locked_character_keys: Collection[str], *, member_limit: int,
    ) -> tuple[str, ...]:
        keys = (FIORA_CHARACTER_KEY, *(
            member.definition.key for member in self._active_party
            if member.definition.key != FIORA_CHARACTER_KEY
            and (member.definition.key in departure_locked_character_keys
                 or member.definition.key not in hideout_eligible_character_keys)
        ))
        if len(keys) > member_limit:
            raise PartySystemError("too many fixed Dragon Trial members")
        return keys

    def select_trial_party(
        self, companion_keys: tuple[str, ...], *, inventory: InventorySystem,
        hideout_eligible_character_keys: Collection[str],
        departure_locked_character_keys: Collection[str], member_limit: int,
        equipment_removal_keys: Collection[str] = (),
    ) -> bool:
        """Commit the trial roster and equipment changes after checking all returns."""

        fixed_keys = self.trial_party_fixed_keys(
            hideout_eligible_character_keys, departure_locked_character_keys, member_limit=member_limit,
        )
        eligible = {
            member.definition.key
            for member in self.trial_party_candidates(hideout_eligible_character_keys, fixed_keys)
        }
        selected = set(companion_keys)
        if (len(fixed_keys) + len(companion_keys) > member_limit
                or len(selected) != len(companion_keys)
                or selected - eligible):
            raise PartySystemError("invalid Dragon Trial companions")
        if eligible.intersection(departure_locked_character_keys) - selected:
            raise PartySystemError("required Dragon Trial member is missing")

        keys = (*fixed_keys, *companion_keys)
        active = {member.definition.key: member for member in self._active_party}
        outgoing = tuple(member for key, member in active.items() if key not in keys)
        removal_keys = set(equipment_removal_keys)
        visible_keys = eligible.union(key for key in fixed_keys if key in hideout_eligible_character_keys)
        if removal_keys - visible_keys:
            raise PartySystemError("cannot remove equipment for an unlisted Dragon Trial member")
        removal_keys.update(member.definition.key for member in outgoing if member.is_npc)
        if not inventory.return_removable_equipment_for(
            member for key, member in self._character_states.items() if key in removal_keys
        ):
            return False

        incoming = tuple(self._character_states[key] for key in keys if key not in active)
        inventory.record_equipment(incoming)
        for member in incoming:
            member.departure_level = None
        self._complete_departures(outgoing, tuple(self._character_states[key] for key in keys))
        return True

    def _complete_departures(
        self, departing: tuple[Member, ...], remaining: tuple[Member, ...],
    ) -> None:
        for member in departing:
            member.record_departure()

        recoverable = tuple(member for member in remaining if member.is_alive and not member.paralyzed)
        if departing and not recoverable:
            fiora = next(member for member in remaining if member.definition.key == FIORA_CHARACTER_KEY)
            fiora.revive(100)
            fiora.paralyzed = False
            recoverable = (fiora,)

        battle_party = remaining[:BATTLE_PARTY_MEMBER_COUNT]
        reserve = remaining[-1] if len(remaining) > BATTLE_PARTY_MEMBER_COUNT else None
        front_candidates = tuple(member for member in recoverable if member is not reserve) or battle_party
        if not any(member.is_front_row for member in front_candidates):
            front_candidates[0].formation_row = FormationRow.FRONT
        if reserve is not None:
            reserve.formation_row = FormationRow.FRONT
        self._active_party = remaining

    def recover_all(self, *, revive: bool = True) -> None:
        """Fully recover active members, optionally including those who have died."""

        for member in self._active_party:
            if revive or member.is_alive:
                member.fully_recover()

    @property
    def event_skills(self) -> tuple[Skill, ...]:
        """Return the event skill list in display order."""
        return tuple(self._skills[key] for key in EVENT_GRANTABLE_SKILL_KEYS if key in self._skills)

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
            skill for skill in self.event_skills
            if skill.key not in unavailable and (character_key != "Cerion" or not skill.command)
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


__all__ = ["PartySystem", "PartySystemError", "PartyMemberLimitReached", "SubPcLimitReached"]
