"""Execute small, typed event commands independently of Pyxel and UI."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from enum import StrEnum
from typing import Callable, Collection, Mapping

if __package__ == "systems":
    from event_flags import HIDEOUT_ENABLED, is_riannor_under_attack, sub_pc_id
    from input import Direction
    from item import EquipmentSlot
    from member import CharacterType, FIORA_CHARACTER_KEY, Member
    from resources.events import (
        EventCatalog, EventDefinition, RECOVERY_MESSAGE_ID, SIMPLE_EVENT_EXCLUDED_COMMANDS, valid_monster_level,
    )
    from resources.maps import MapDestination
    from skill import Skill
    from state import (
        MAX_SUB_PC_LIMIT, MIN_SUB_PC_LIMIT, LaunchMode, SaveData,
        valid_party_member_limit, valid_sub_pc_limit_delta,
    )
else:
    from ..event_flags import HIDEOUT_ENABLED, is_riannor_under_attack, sub_pc_id
    from ..input import Direction
    from ..item import EquipmentSlot
    from ..member import CharacterType, FIORA_CHARACTER_KEY, Member
    from ..resources.events import (
        EventCatalog, EventDefinition, RECOVERY_MESSAGE_ID, SIMPLE_EVENT_EXCLUDED_COMMANDS, valid_monster_level,
    )
    from ..resources.maps import MapDestination
    from ..skill import Skill
    from ..state import (
        MAX_SUB_PC_LIMIT, MIN_SUB_PC_LIMIT, LaunchMode, SaveData,
        valid_party_member_limit, valid_sub_pc_limit_delta,
    )

from .conditions import evaluate_condition
from .event_progression import clear_event_flag, set_event_flag
from .inventory import InventorySystem
from .party import PartyMemberLimitReached, PartySystem, SubPcLimitReached


class EventContext(StrEnum):
    FIELD = "field"
    BATTLE = "battle"


class EventRuntimeError(RuntimeError):
    """Raised when a validated event cannot complete against current state."""

    def __init__(self, event_id: str, command_path: str, message: str) -> None:
        self.event_id = event_id
        self.command_path = command_path
        super().__init__(f"{event_id} {command_path}: {message}")


@dataclass(frozen=True)
class MessageEffect:
    message_id: str


@dataclass(frozen=True)
class SimpleMessageEffect:
    lines: tuple[str, ...]


@dataclass(frozen=True)
class ItemReceivedEffect:
    item_key: str


@dataclass(frozen=True)
class SpellUnsealedEffect:
    spell_key: str


@dataclass(frozen=True)
class NpcEquipmentReturnedEffect:
    """A departing NPC returned removable equipment to inventory."""


@dataclass(frozen=True)
class PartyJoinedEffect:
    member: Member
    sent_to_hideout: bool = False


@dataclass(frozen=True)
class PartyLeftEffect:
    member: Member


@dataclass(frozen=True)
class JoinPartyChoiceEffect:
    candidate: Member
    command_path: str
    limit_message_id: str | None = None
    hide_join_message: bool = False


@dataclass(frozen=True)
class JoinPartyReplacementEffect:
    character_key: str
    candidates: tuple[Member, ...]
    command_path: str
    message_id: str | None
    optional_candidate: Member | None = None
    hide_join_message: bool = False


@dataclass(frozen=True)
class LeavePartyChoiceEffect:
    member: Member
    command_path: str
    can_leave: bool
    hide_leave_message: bool = False


@dataclass(frozen=True)
class FacilityChoiceEffect:
    facilities: tuple[Mapping[str, object], ...]
    command_path: str
    previous_facility: Mapping[str, object] | None = None


@dataclass(frozen=True)
class TrialPartyChoiceEffect:
    fixed_members: tuple[Member, ...]
    candidates: tuple[Member, ...]
    active_keys: tuple[str, ...]
    visible_fixed_keys: frozenset[str]
    required_candidate_keys: frozenset[str]
    command_path: str
    member_limit: int


@dataclass(frozen=True)
class LearnSkillChoiceEffect:
    member: Member
    skills: tuple[Skill, ...]
    learnable_skill_keys: frozenset[str]
    command_path: str


@dataclass(frozen=True)
class PlaySeEffect:
    se_id: str


@dataclass(frozen=True)
class ChangeBgmEffect:
    bgm_id: str


@dataclass(frozen=True)
class StopBgmEffect:
    pass


@dataclass(frozen=True)
class ResetGameEffect:
    pass


@dataclass(frozen=True)
class ForceFieldMoveEffect:
    destination: MapDestination | None
    location_id: str | None = None


@dataclass(frozen=True)
class FlashScreenEffect:
    color: str


@dataclass(frozen=True)
class WaitEffect:
    frames: int


@dataclass(frozen=True)
class ChangeBrightnessEffect:
    percent: int


@dataclass(frozen=True)
class ShakeScreenEffect:
    frames: int


@dataclass(frozen=True)
class OpenShopEffect:
    shop_key: str


@dataclass(frozen=True)
class OpenBlacksmithEffect:
    pass


@dataclass(frozen=True)
class ElvenArcanumMerchantEffect:
    price: int


@dataclass(frozen=True)
class StartBattleEffect:
    battle_id: str


@dataclass(frozen=True)
class FacePartyEffect:
    direction: Direction


@dataclass(frozen=True)
class FaceActorEffect:
    actor_id: str
    direction: Direction


@dataclass(frozen=True)
class MovePartyEffect:
    direction: Direction
    steps: int


@dataclass(frozen=True)
class MoveActorEffect:
    actor_id: str
    direction: Direction
    steps: int


EventEffect = (
    MessageEffect
    | SimpleMessageEffect
    | ItemReceivedEffect
    | SpellUnsealedEffect
    | NpcEquipmentReturnedEffect
    | PartyJoinedEffect
    | PartyLeftEffect
    | JoinPartyChoiceEffect
    | JoinPartyReplacementEffect
    | LeavePartyChoiceEffect
    | FacilityChoiceEffect
    | TrialPartyChoiceEffect
    | LearnSkillChoiceEffect
    | PlaySeEffect
    | ChangeBgmEffect
    | StopBgmEffect
    | ResetGameEffect
    | ForceFieldMoveEffect
    | FlashScreenEffect
    | WaitEffect
    | ChangeBrightnessEffect
    | ShakeScreenEffect
    | OpenShopEffect
    | OpenBlacksmithEffect
    | ElvenArcanumMerchantEffect
    | StartBattleEffect
    | FacePartyEffect
    | FaceActorEffect
    | MovePartyEffect
    | MoveActorEffect
)


@dataclass
class _Frame:
    commands: tuple[Mapping[str, object], ...]
    path: str
    index: int = 0
    event: EventDefinition | None = None
    selected_facility: Mapping[str, object] | None = None


def event_has_action(
    definition: EventDefinition, matches: Callable[[Mapping[str, object]], bool],
    resolve_event: Callable[[str], EventDefinition],
) -> bool:
    """Follow only control flow, stopping before the first command with an effect."""
    pending = list(reversed(definition.commands))
    while pending:
        command = pending.pop()
        if command["command"] == "end_event":
            return False
        if command["command"] == "switch_event":
            pending = list(reversed(resolve_event(command["event_id"]).commands))
            continue
        if command["command"] == "message" and "if_member" in command:
            if not matches({"type": "member_in_party", "character_key": command["if_member"]}):
                continue
        if command["command"] != "branch":
            return True
        branch = "then" if matches(command["condition"]) else "else"
        pending.extend(reversed(command[branch]))
    return False


class EventRunner:
    """Advance one event until it completes or waits for an external effect."""

    def __init__(
        self,
        definition: EventDefinition,
        *,
        context: EventContext,
        save_data: SaveData,
        party: PartySystem,
        inventory: InventorySystem,
        launch_mode: LaunchMode = LaunchMode.NORMAL,
        message_ids: Collection[str] = (),
        resolve_event: Callable[[str], EventDefinition] | None = None,
    ) -> None:
        if not isinstance(definition, EventDefinition):
            raise TypeError("definition must be an EventDefinition")
        if not isinstance(context, EventContext):
            raise TypeError("context must be an EventContext")
        if not isinstance(launch_mode, LaunchMode):
            raise TypeError("launch_mode must be a LaunchMode")
        self.origin_event_id = definition.id
        self._root_definition = definition
        self.context = context
        self.save_data = save_data
        self.party = party
        self.inventory = inventory
        self.launch_mode = launch_mode
        self._message_ids = message_ids
        self._resolve_event = resolve_event
        self._party_effects: deque[
            MessageEffect | JoinPartyChoiceEffect | JoinPartyReplacementEffect
            | PartyJoinedEffect | PartyLeftEffect | NpcEquipmentReturnedEffect
        ] = deque()
        self._stack = [_Frame(definition.commands, "commands", event=definition)]
        self._waiting_effect: EventEffect | None = None
        self._complete = False

    @classmethod
    def from_catalog(
        cls,
        catalog: EventCatalog,
        event_id: str,
        **dependencies: object,
    ) -> EventRunner:
        return cls(catalog.event(event_id), resolve_event=catalog.event, **dependencies)

    @property
    def definition(self) -> EventDefinition:
        for frame in reversed(self._stack):
            if frame.event is not None:
                return frame.event
        return self._root_definition

    @property
    def event_id(self) -> str:
        return self.definition.id

    @property
    def is_waiting(self) -> bool:
        return self._waiting_effect is not None

    @property
    def is_complete(self) -> bool:
        return self._complete

    def advance(self) -> EventEffect | None:
        if self._complete:
            return None
        if self._waiting_effect is not None:
            return self._waiting_effect
        while self._party_effects or self._stack:
            if self._party_effects:
                self._waiting_effect = self._party_effects.popleft()
                return self._waiting_effect
            frame = self._stack[-1]
            if frame.index >= len(frame.commands):
                self._stack.pop()
                continue
            index = frame.index
            frame.index += 1
            command = frame.commands[index]
            path = f"{frame.path}[{index}]"
            effect = self._execute(command, path)
            if effect is not None:
                self._waiting_effect = effect
                return effect
        self._complete = True
        return None

    def _end_current_event(self) -> None:
        # A facility event can end inside a branch without ending its caller.
        while self._stack:
            if self._stack.pop().event is not None:
                break

    def complete_effect(self, effect: EventEffect, *, succeeded: bool = True) -> None:
        if self._waiting_effect is None or effect is not self._waiting_effect:
            raise ValueError("effect is not the active event effect")
        if not succeeded:
            raise EventRuntimeError(self.event_id, "effect", "event effect failed")
        self._waiting_effect = None

    def _has_joined(self, character_key: str) -> bool:
        member = self.party.character_states.get(character_key)
        return member is not None and member.has_joined

    def _decline_join(self, candidate: Member) -> None:
        key = candidate.definition.key
        if candidate.definition.character_type is CharacterType.SUB and not self._has_joined(key):
            self.save_data.event_flags.add(sub_pc_id(key, "declined"))
        self._queue_sub_pc_line(candidate, "decline")

    def _queue_sub_pc_line(self, member: Member, action: str) -> None:
        if member.definition.character_type is not CharacterType.SUB:
            return
        if action == "leave" and HIDEOUT_ENABLED in self.save_data.event_flags:
            return
        message_id = sub_pc_id(member.definition.key, action)
        if message_id in self._message_ids:
            self._party_effects.append(MessageEffect(message_id))

    def complete_join_choice(self, effect: JoinPartyChoiceEffect, *, accepted: bool) -> None:
        if effect is not self._waiting_effect:
            raise ValueError("effect is not the active event effect")
        next_effect = None
        if accepted:
            try:
                next_effect = self._join_party(
                    effect.candidate.definition.key, effect.command_path, effect.limit_message_id,
                    optional_candidate=effect.candidate, hide_join_message=effect.hide_join_message,
                )
            except (KeyError, TypeError, ValueError) as error:
                raise EventRuntimeError(self.event_id, effect.command_path, str(error)) from error
        else:
            self._decline_join(effect.candidate)
        self.complete_effect(effect)
        self._waiting_effect = next_effect

    def complete_join_replacement(
        self, effect: JoinPartyReplacementEffect, *, replace_character_key: str | None,
    ) -> None:
        if effect is not self._waiting_effect:
            raise ValueError("effect is not the active event effect")
        next_effect = None
        if replace_character_key is None:
            self._end_current_event()
            if effect.optional_candidate is not None:
                self._decline_join(effect.optional_candidate)
        elif (
            replace_character_key == "Liza"
            and self.party.is_sub_pc(effect.character_key)
            and is_riannor_under_attack(self.save_data.event_flags)
            and any(member.definition.key == replace_character_key for member in effect.candidates)
        ):
            self._queue_sub_pc_line(self.party.character_states[replace_character_key], "leave_disabled")
            self._party_effects.append(effect)
        else:
            try:
                next_effect = self._join_party(
                    effect.character_key, effect.command_path, effect.message_id,
                    optional_candidate=effect.optional_candidate, replace_character_key=replace_character_key,
                    hide_join_message=effect.hide_join_message,
                )
            except (KeyError, TypeError, ValueError) as error:
                raise EventRuntimeError(self.event_id, effect.command_path, str(error)) from error
        self.complete_effect(effect)
        self._waiting_effect = next_effect

    def _join_party(
        self, character_key: str, path: str, limit_message_id: str | None,
        *, optional_candidate: Member | None = None, replace_character_key: str | None = None,
        hide_join_message: bool = False,
    ) -> JoinPartyReplacementEffect | None:
        party_member_limit = self.save_data.party_member_limit
        hideout_enabled = HIDEOUT_ENABLED in self.save_data.event_flags
        try:
            joined = self.party.join(
                character_key,
                shared_experience=self.save_data.experience,
                proficiency_level_limit=self.launch_mode.proficiency_level_limit,
                sub_pc_limit=self.save_data.sub_pc_limit,
                party_member_limit=party_member_limit,
                send_overflow_to_hideout=hideout_enabled,
                replace_character_key=replace_character_key,
                departure_locked_character_keys=self.save_data.departure_locked_character_keys,
            )
        except (PartyMemberLimitReached, SubPcLimitReached):
            return JoinPartyReplacementEffect(
                character_key=character_key,
                candidates=self.party.recruitment_replacement_candidates(
                    character_key, party_member_limit=party_member_limit,
                    sub_pc_limit=self.save_data.sub_pc_limit,
                    departure_locked_character_keys=self.save_data.departure_locked_character_keys,
                ),
                command_path=path,
                optional_candidate=optional_candidate,
                hide_join_message=hide_join_message,
                message_id=None if self.launch_mode is LaunchMode.PLAYTHROUGH else limit_message_id,
            )
        if joined:
            if hideout_enabled:
                self.save_data.hideout_eligible_character_keys.add(character_key)
            member = self.party.character_states[character_key]
            if member.definition.character_type is CharacterType.SUB:
                self.save_data.event_flags.discard(sub_pc_id(character_key, "declined"))
            self.inventory.record_equipment((member,))
            if replace_character_key is not None:
                departing = self.party.character_states[replace_character_key]
                self._queue_sub_pc_line(departing, "leave")
                self._party_effects.append(PartyLeftEffect(departing))
            if optional_candidate is not None and member.definition.character_type is CharacterType.SUB:
                self._queue_sub_pc_line(member, "join")
            if not hide_join_message:
                if self.party.contains(character_key):
                    self._party_effects.append(PartyJoinedEffect(member))
                elif member.definition.character_type is CharacterType.SUB:
                    self._party_effects.append(PartyJoinedEffect(member, sent_to_hideout=True))
        return None

    def _has_returnable_gear(self, member: Member) -> bool:
        return member.is_npc and bool(self.inventory.removable_equipment_slots(member))

    def _queue_departure(self, member: Member, *, hidden: bool, returns_gear: bool) -> None:
        if not hidden:
            self._party_effects.append(PartyLeftEffect(member))
        if returns_gear:
            self._party_effects.append(NpcEquipmentReturnedEffect())

    def complete_leave_choice(self, effect: LeavePartyChoiceEffect, *, accepted: bool) -> None:
        if effect is not self._waiting_effect:
            raise ValueError("effect is not the active event effect")
        if accepted:
            returns_gear = self._has_returnable_gear(effect.member)
            try:
                left = self.party.leave(
                    effect.member.definition.key,
                    inventory=self.inventory,
                    departure_locked_character_keys=self.save_data.departure_locked_character_keys,
                )
            except (KeyError, TypeError, ValueError) as error:
                raise EventRuntimeError(self.event_id, effect.command_path, str(error)) from error
            if left:
                self._queue_sub_pc_line(effect.member, "leave")
                self._queue_departure(effect.member, hidden=effect.hide_leave_message, returns_gear=returns_gear)
        self.complete_effect(effect)

    def pause_facility_choice(self, effect: FacilityChoiceEffect) -> None:
        """Reevaluate this list on resume without replaying the town's earlier commands."""
        self.complete_effect(effect)
        self._stack[-1].index -= 1

    def complete_facility_choice(self, effect: FacilityChoiceEffect, *, selection: int | None) -> None:
        if effect is not self._waiting_effect:
            raise ValueError("effect is not the active event effect")
        if selection is not None:
            if not 0 <= selection < len(effect.facilities):
                raise ValueError(f"facility is not an offered choice: {selection}")
            facility = effect.facilities[selection]
            parent = self._stack[-1]
            path = f"{effect.command_path}.selection"
            if facility["command"] == "custom_facility":
                if self._resolve_event is None:
                    raise EventRuntimeError(self.event_id, path, "simple event catalog is unavailable")
                event = self._resolve_event(facility["event_id"])
                frame = _Frame(event.commands, "commands", event=event)
            elif facility["command"] == "recover_party":
                frame = _Frame(({"command": "recover_party", "show_message": True},), path)
            else:
                frame = _Frame((facility,), path)
            self._stack.append(frame)
            # Reevaluate the facility menu once the selected action completes.
            parent.selected_facility = facility
            parent.index -= 1
        self.complete_effect(effect)

    def complete_skill_choice(self, effect: LearnSkillChoiceEffect, *, skill_key: str) -> None:
        if effect is not self._waiting_effect:
            raise ValueError("effect is not the active event effect")
        try:
            if skill_key not in effect.learnable_skill_keys:
                raise ValueError(f"skill is not an offered choice: {skill_key}")
            self.party.add_event_skill(effect.member.definition.key, skill_key)
        except (KeyError, TypeError, ValueError) as error:
            raise EventRuntimeError(self.event_id, effect.command_path, str(error)) from error
        self.complete_effect(effect)

    def complete_trial_party(
        self, effect: TrialPartyChoiceEffect, *, companion_keys: tuple[str, ...] | None,
        equipment_removal_keys: Collection[str] = (),
    ) -> bool:
        if effect is not self._waiting_effect:
            raise ValueError("effect is not the active event effect")
        if companion_keys is not None:
            equipped_npcs = [
                member.definition.key for member in self.party.active_party
                if self._has_returnable_gear(member)
            ]
            try:
                if not self.party.select_trial_party(
                    companion_keys, inventory=self.inventory,
                    hideout_eligible_character_keys=self.save_data.hideout_eligible_character_keys,
                    departure_locked_character_keys=self.save_data.departure_locked_character_keys,
                    member_limit=effect.member_limit,
                    equipment_removal_keys=equipment_removal_keys,
                ):
                    return False
            except (KeyError, TypeError, ValueError) as error:
                raise EventRuntimeError(self.event_id, effect.command_path, str(error)) from error
            if any(not self.party.contains(key) for key in equipped_npcs):
                self._party_effects.append(NpcEquipmentReturnedEffect())
        self.complete_effect(effect)
        return True

    def _execute(
        self,
        command: Mapping[str, object],
        path: str,
    ) -> EventEffect | None:
        command_type = command["command"]
        try:
            if command_type == "set_flag":
                spell_key = set_event_flag(
                    str(command["flag_id"]), self.save_data,
                    self.party.active_party,
                )
                return SpellUnsealedEffect(spell_key) if spell_key is not None else None
            if command_type == "clear_flag":
                flag_id = str(command["flag_id"])
                if not clear_event_flag(flag_id, self.save_data.event_flags):
                    raise ValueError(f"cannot clear a permanent flag: {flag_id}")
                return None
            if command_type == "join_party":
                self._require_field(command_type)
                character_key = str(command["character_key"])
                limit_message_id = command.get("limit_message_id")
                hide_join_message = command.get("hide_join_message", False)
                if command.get("optional", False):
                    if (
                        character_key in self.save_data.hideout_eligible_character_keys
                        or self.party.contains(character_key)
                    ):
                        return None
                    choice = JoinPartyChoiceEffect(
                        candidate=self.party.preview_join(
                            character_key,
                            shared_experience=self.save_data.experience,
                            proficiency_level_limit=self.launch_mode.proficiency_level_limit,
                        ),
                        command_path=path,
                        limit_message_id=limit_message_id,
                        hide_join_message=hide_join_message,
                    )
                    if self._has_joined(character_key) or (
                        sub_pc_id(character_key, "declined") in self.save_data.event_flags
                    ):
                        self._queue_sub_pc_line(choice.candidate, "reunion")
                    self._party_effects.append(choice)
                    return self._party_effects.popleft()
                return self._join_party(
                    character_key, path, limit_message_id, hide_join_message=hide_join_message,
                )
            if command_type == "leave_party":
                self._require_field(command_type)
                character_key = str(command["character_key"])
                hidden = command.get("hide_leave_message", False)
                if command.get("optional", False) and self.party.contains(character_key):
                    can_leave = self.party.can_leave_voluntarily(
                        character_key, self.save_data.departure_locked_character_keys,
                    )
                    if not can_leave:
                        self._end_current_event()
                    return LeavePartyChoiceEffect(
                        self.party.character_states[character_key], path, can_leave, hide_leave_message=hidden,
                    )
                member = self.party.character_states.get(character_key)
                returns_gear = member is not None and self._has_returnable_gear(member)
                if self.party.leave(character_key, inventory=self.inventory):
                    self._queue_departure(member, hidden=hidden, returns_gear=returns_gear)
                return None
            if command_type == "leave_all_sub_pcs":
                self._require_field(command_type)
                previous = self.party.active_party
                self.party.leave_all_sub_pcs()
                if not command.get("hide_leave_message", False):
                    for member in previous:
                        if not self.party.contains(member.definition.key):
                            self._party_effects.append(PartyLeftEffect(member))
                return None
            if command_type == "open_trial_party":
                self._require_field(command_type)
                eligible_keys = self.save_data.hideout_eligible_character_keys
                departure_locks = self.save_data.departure_locked_character_keys
                member_limit = self.save_data.party_member_limit
                fixed_keys = self.party.trial_party_fixed_keys(eligible_keys, departure_locks, member_limit=member_limit)
                self.party.refresh_hideout_growth(
                    eligible_keys, shared_experience=self.save_data.experience,
                    proficiency_level_limit=self.launch_mode.proficiency_level_limit,
                )
                fixed_members = tuple(self.party.character_states[key] for key in fixed_keys)
                candidates = self.party.trial_party_candidates(eligible_keys, fixed_keys)
                return TrialPartyChoiceEffect(
                    fixed_members=fixed_members, candidates=candidates,
                    active_keys=tuple(member.definition.key for member in self.party.active_party),
                    visible_fixed_keys=frozenset(eligible_keys.intersection(fixed_keys)),
                    required_candidate_keys=frozenset(
                        member.definition.key for member in candidates if member.definition.key in departure_locks
                    ),
                    command_path=path, member_limit=member_limit,
                )
            if command_type == "set_hideout_eligibility":
                self.party.set_hideout_eligibility(
                    str(command["character_key"]), eligible=command["eligible"],
                    hideout_eligible_character_keys=self.save_data.hideout_eligible_character_keys,
                )
                return None
            if command_type == "set_party_departure_lock":
                self.party.set_departure_lock(
                    str(command["character_key"]), locked=command["locked"],
                    departure_locked_character_keys=self.save_data.departure_locked_character_keys,
                )
                return None
            if command_type == "add_skill":
                character_key = command["character_key"]
                choices = self.party.event_skill_choices(character_key)
                if not choices:
                    return None
                return LearnSkillChoiceEffect(
                    self.party.character_states[character_key], self.party.event_skills,
                    frozenset(skill.key for skill in choices), path,
                )
            if command_type in ("replace_npc_equipment", "remove_character_equipment"):
                self._require_field(command_type)
                character_key = str(command["character_key"])
                member = self.party.character_states.get(character_key)
                if member is None or not member.has_joined:
                    raise ValueError(f"character has not joined: {character_key}")
                if command_type == "replace_npc_equipment":
                    applied = self.inventory.replace_npc_equipment(
                        member,
                        EquipmentSlot(command["slot"]),
                        str(command["item_key"]),
                        members=self.party.character_states.values(),
                    )
                else:
                    applied = self.inventory.return_removable_equipment(member)
                if not applied:
                    raise EventRuntimeError(self.event_id, path, "item capacity exceeded")
                return None
            if command_type == "give_item":
                if not self.inventory.add(
                    str(command["item_key"]),
                    int(command["quantity"]),
                    members=self.party.character_states.values(),
                ):
                    raise EventRuntimeError(self.event_id, path, "item capacity exceeded")
                if command.get("show_message", False):
                    return ItemReceivedEffect(str(command["item_key"]))
                return None
            if command_type == "take_item":
                if not self.inventory.remove(
                    str(command["item_key"]), int(command["quantity"])
                ):
                    raise EventRuntimeError(self.event_id, path, "not enough items")
                return None
            if command_type == "branch":
                branch = "then" if self._condition(command["condition"]) else "else"
                commands = command[branch]
                if not isinstance(commands, tuple):
                    raise TypeError("compiled branch commands must be a tuple")
                self._stack.append(_Frame(commands, f"{path}.{branch}"))
                return None
            if command_type == "end_event":
                self._end_current_event()
                return None
            if command_type == "switch_event":
                if self._resolve_event is None:
                    raise ValueError("event catalog is unavailable")
                target = self._resolve_event(command["event_id"])
                self._end_current_event()
                if not self._stack:
                    self._root_definition = target
                self._stack.append(_Frame(target.commands, "commands", event=target))
                return None
            if command_type == "reset_game":
                self._stack.clear()
                return ResetGameEffect()
            if command_type == "force_field_move":
                self._require_field(command_type)
                self._stack.clear()
                destination = None if self.definition.simple else MapDestination(
                    map_id=command["map_id"], arrival_id=command["arrival_id"],
                )
                return ForceFieldMoveEffect(destination, command.get("location_id"))
            if self.definition.simple and command_type in SIMPLE_EVENT_EXCLUDED_COMMANDS:
                raise ValueError(f"{command_type} is unavailable in simple events")
            if command_type == "message":
                if "if_member" in command and not self.party.contains(command["if_member"]):
                    return None
                if self.definition.simple and "message_id" not in command:
                    return SimpleMessageEffect(command["text_ja"])
                return MessageEffect(str(command["message_id"]))
            if command_type == "set_monster_level" and self.definition.simple:
                level = command["level"]
                if not valid_monster_level(level):
                    raise ValueError("dynamic monster level must be from 2 to 9")
                self.save_data.monster_level = level
                return None
            if command_type == "set_sub_pc_limit":
                delta = command["delta"]
                if not valid_sub_pc_limit_delta(delta):
                    raise ValueError("sub PC recruitment limit delta must be an integer from -3 to +3")
                self.save_data.sub_pc_limit = min(
                    MAX_SUB_PC_LIMIT, max(MIN_SUB_PC_LIMIT, self.save_data.sub_pc_limit + delta),
                )
                return None
            if command_type == "set_party_member_limit":
                limit = command["limit"]
                if not valid_party_member_limit(limit):
                    raise ValueError("party member limit must be an integer from 1 to 6")
                self.save_data.party_member_limit = limit
                return None
            if command_type == "play_se":
                return PlaySeEffect(str(command["se_id"]))
            if command_type == "change_bgm":
                return ChangeBgmEffect(str(command["bgm_id"]))
            if command_type == "stop_bgm":
                return StopBgmEffect()
            if command_type == "flash_screen":
                return FlashScreenEffect(str(command["color"]))
            if command_type == "wait":
                return WaitEffect(int(command["frames"]))
            if command_type == "change_brightness":
                return ChangeBrightnessEffect(int(command["percent"]))
            if command_type == "shake_screen":
                return ShakeScreenEffect(int(command["frames"]))
            if command_type in ("recover_party", "recover_party_without_revive"):
                self.party.recover_all(revive=command_type == "recover_party")
                if command_type == "recover_party" and command.get("show_message", False):
                    self._party_effects.append(MessageEffect(RECOVERY_MESSAGE_ID))
                    return PlaySeEffect("spell_healing2")
                return None
            if command_type == "open_shop":
                self._require_field(command_type)
                return OpenShopEffect(str(command["shop_key"]))
            if command_type == "open_blacksmith" and self.definition.simple:
                self._require_field(command_type)
                return OpenBlacksmithEffect()
            if command_type == "choose_facility" and self.definition.simple:
                self._require_field(command_type)
                facilities = tuple(
                    facility for facility in command["facilities"]
                    if "condition" not in facility or self._condition(facility["condition"])
                )
                frame = self._stack[-1]
                previous = frame.selected_facility
                frame.selected_facility = None
                return FacilityChoiceEffect(facilities, path, previous)
            if command_type == "open_elven_arcanum_merchant":
                self._require_field(command_type)
                level = self.party.character_states[FIORA_CHARACTER_KEY].internal_level
                return ElvenArcanumMerchantEffect((50 + level) * 400)
            if command_type == "start_battle":
                self._require_field(command_type)
                return StartBattleEffect(str(command["battle_id"]))
            if command_type == "face_party":
                self._require_field(command_type)
                return FacePartyEffect(self._direction(command["direction"]))
            if command_type == "face_actor":
                self._require_field(command_type)
                return FaceActorEffect(str(command["actor_id"]), self._direction(command["direction"]))
            if command_type == "move_party":
                self._require_field(command_type)
                return MovePartyEffect(self._direction(command["direction"]), int(command["steps"]))
            if command_type == "move_actor":
                self._require_field(command_type)
                return MoveActorEffect(str(command["actor_id"]), self._direction(command["direction"]), int(command["steps"]))
        except EventRuntimeError:
            raise
        except (KeyError, TypeError, ValueError) as error:
            raise EventRuntimeError(self.event_id, path, str(error)) from error
        raise EventRuntimeError(self.event_id, path, f"unsupported command: {command_type}")

    def _condition(self, condition: object) -> bool:
        return evaluate_condition(
            condition, save_data=self.save_data,
            party=self.party, inventory=self.inventory,
            launch_mode=self.launch_mode,
        )

    def _require_field(self, command_type: object) -> None:
        if self.context is not EventContext.FIELD:
            raise ValueError(f"{command_type} is only available in field events")

    @staticmethod
    def _direction(value: object) -> Direction:
        try:
            return Direction[str(value).upper()]
        except KeyError as error:
            raise ValueError(f"unsupported direction: {value}") from error


__all__ = [
    "ChangeBgmEffect",
    "StopBgmEffect",
    "ResetGameEffect",
    "ForceFieldMoveEffect",
    "ChangeBrightnessEffect",
    "ShakeScreenEffect",
    "EventContext",
    "EventEffect",
    "EventRunner",
    "event_has_action",
    "EventRuntimeError",
    "FaceActorEffect",
    "FacePartyEffect",
    "FlashScreenEffect",
    "MessageEffect",
    "ItemReceivedEffect",
    "SpellUnsealedEffect",
    "NpcEquipmentReturnedEffect",
    "PartyJoinedEffect",
    "PartyLeftEffect",
    "JoinPartyChoiceEffect",
    "JoinPartyReplacementEffect",
    "LeavePartyChoiceEffect",
    "TrialPartyChoiceEffect",
    "LearnSkillChoiceEffect",
    "MoveActorEffect",
    "MovePartyEffect",
    "OpenShopEffect",
    "OpenBlacksmithEffect",
    "ElvenArcanumMerchantEffect",
    "PlaySeEffect",
    "StartBattleEffect",
    "WaitEffect",
]
