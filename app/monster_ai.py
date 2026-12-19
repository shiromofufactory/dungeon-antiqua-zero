"""Pyxel-independent monster action selection rules."""

from __future__ import annotations

import random
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import TypeVar

if __package__ == "":
    from battle_magic import has_dispellable_buffs, spell_resistances
    from monster import MonsterBattleState, MonsterDefinition, MonsterSpecialAction
    from resistance import ResistanceType
    from spell import Spell, SpellAction
else:
    from .battle_magic import has_dispellable_buffs, spell_resistances
    from .monster import MonsterBattleState, MonsterDefinition, MonsterSpecialAction
    from .resistance import ResistanceType
    from .spell import Spell, SpellAction


class MonsterAction(StrEnum):
    """Actions currently available to a monster on its timeline turn."""

    ATTACK = "attack"
    ESCAPE = "escape"
    CHARGE = "charge"
    CONSTRICTION = "constriction"
    IAI = "iai"
    CALL = "call"
    POISON_BREATH = "poison_breath"
    FIRE_BREATH = "fire_breath"
    EARTHQUAKE = "earthquake"
    INTIMIDATION = "intimidation"
    TEMPTATION = "temptation"
    DEFEND = "defend"
    ATTACK_THEN_COUNTER_STANCE = "attack_then_counter_stance"
    COUNTER_STANCE = "counter_stance"
    BLACK_WIND = "black_wind"
    IDLE = "idle"


@dataclass(frozen=True)
class MonsterSpellAction:
    """One exact learned spell included in a monster's action candidates."""

    spell_key: str

    def __post_init__(self) -> None:
        if not isinstance(self.spell_key, str) or not self.spell_key:
            raise ValueError("spell_key must be a non-empty string")


MonsterActionChoice = MonsterAction | MonsterSpellAction


@dataclass(frozen=True)
class MonsterAreaAttackCooldown:
    """Battle-wide restriction owned by the monster that used an area attack."""

    attacker: int | None = None

    def permits(self, intelligence: int, *, attacker: int | None = None) -> bool:
        return intelligence == 3 or self.attacker is None or self.attacker == attacker

    def after_attack(self, attacker: int, intelligence: int) -> MonsterAreaAttackCooldown:
        if intelligence == 3:
            return self
        return MonsterAreaAttackCooldown(attacker)

    def release(self, attacker: int) -> MonsterAreaAttackCooldown:
        return MonsterAreaAttackCooldown() if self.attacker == attacker else self


def is_monster_area_attack_spell(spell: Spell) -> bool:
    return (
        spell.to_enemy and spell.to_all
        and spell.action in (SpellAction.DAMAGE, SpellAction.BLOOD_SUCK)
    )


@dataclass(frozen=True)
class MonsterSpellTarget:
    index: int
    front: bool
    actionable: bool
    can_cast: bool
    sleeping: int
    silenced: int
    speed: int
    protection: int
    resistances: frozenset[ResistanceType]
    magic_shield: bool = False
    blocks_purge: bool = False


@dataclass(frozen=True)
class MonsterSpellCandidate:
    targets: tuple[int, ...]
    priority: bool = False


def known_party_resistances(
    intelligence: int, target_key: str, resistances: frozenset[ResistanceType],
    tested_affinities: frozenset[tuple[str, ResistanceType]],
    *, magic_shield: bool,
) -> frozenset[ResistanceType]:
    """Expose Magic Shield and only tested equipment affinities at intelligence 4."""

    if intelligence == 4:
        resistances = frozenset(
            attribute for attribute in resistances if (target_key, attribute) in tested_affinities
        )
    return spell_resistances(resistances, magic_shield)


def monster_spell_evaluation_order(
    spells: Sequence[Spell], intelligence: int,
    previous_action: MonsterActionChoice | None = None,
) -> Sequence[Spell]:
    """Skip the first action's spell and check revival first when prioritized."""

    if intelligence == 5:
        if previous_action is None:
            return tuple(
                spell for spell in spells
                if spell.to_enemy and spell.key in ("PUNISH", "DISTORTION", "PURGE")
            )
        return tuple(
            spell for spell in spells if not spell.to_enemy and spell.action is SpellAction.REVIVE
        ) + tuple(
            spell for spell in spells if spell.to_enemy and spell.action is SpellAction.CURSE
        )
    if isinstance(previous_action, MonsterSpellAction):
        spells = tuple(spell for spell in spells if spell.key != previous_action.spell_key)
    if intelligence == 2:
        return sorted(spells, key=lambda spell: spell.action is not SpellAction.REVIVE)
    return spells


def evaluate_monster_support_spell(
    spell: Spell, indexes: tuple[int, ...], *, intelligence: int,
) -> MonsterSpellCandidate:
    return MonsterSpellCandidate(
        indexes,
        priority=bool(indexes) and intelligence in (2, 5) and spell.action is SpellAction.REVIVE,
    )


def evaluate_monster_spell(
    spell: Spell, targets: Sequence[MonsterSpellTarget], *,
    intelligence: int,
    choose: Callable[[tuple[int, ...]], int] = random.choice,
    guarantees_reflection: Callable[[int], bool] = lambda _: False,
) -> MonsterSpellCandidate:
    """Evaluate a hostile spell using DA2's generic intelligence rules."""

    if intelligence in (2, 5) and not spell.to_all and spell.action is not SpellAction.IDENTIFY:
        targets = tuple(target for target in targets if not guarantees_reflection(target.index))
    indexes = tuple(target.index for target in targets)
    if not indexes or intelligence <= 0:
        return MonsterSpellCandidate(indexes)
    if intelligence == 4 and spell.attribute is not None:
        targets = tuple(target for target in targets if spell.attribute not in target.resistances)
        if not targets:
            return MonsterSpellCandidate(())
        if not spell.to_all:
            indexes = tuple(target.index for target in targets)
    if intelligence == 5 and (spell.key == "DISTORTION" or spell.action is SpellAction.CURSE):
        resistance = ResistanceType.DEATH if spell.key == "DISTORTION" else ResistanceType.DARK
        return MonsterSpellCandidate(tuple(
            target.index for target in targets if resistance not in target.resistances
        ))
    if (
        spell.action is SpellAction.BREAK
        or (spell.action is SpellAction.SLOW and not spell.to_all)
        or (spell.action is SpellAction.CONFUSE and not spell.to_all and intelligence > 1)
        or (
            not spell.to_all and intelligence == 2
            and spell.action in (SpellAction.CURSE, SpellAction.BLOOD_SUCK)
        )
    ):
        selected = choose(indexes)
        target = next(target for target in targets if target.index == selected)
        if spell.action is SpellAction.BREAK:
            effective = target.front and target.protection >= 0
        elif spell.action is SpellAction.SLOW:
            effective = target.speed >= 0
        else:
            effective = spell.attribute not in target.resistances
        return MonsterSpellCandidate((selected,) if effective else ())
    if spell.to_all and spell.action in (SpellAction.SLEEP, SpellAction.SILENCE, SpellAction.SLOW):
        applicable = tuple(
            target for target in targets
            if intelligence <= 1 or spell.attribute not in target.resistances
        )
        if intelligence == 2 and spell.action in (SpellAction.SLEEP, SpellAction.SILENCE):
            if spell.action is SpellAction.SLEEP:
                affected = {target.index for target in applicable if target.sleeping}
            else:
                applicable = tuple(target for target in applicable if target.can_cast)
                affected = {target.index for target in applicable if target.silenced}
            # Sampling an affected target excludes the spell with probability m/n.
            has_effective_target = len(affected) < len(applicable) and (
                not affected or choose(tuple(target.index for target in applicable)) not in affected
            )
        elif spell.action is SpellAction.SLEEP:
            has_effective_target = any(target.actionable for target in applicable)
        elif spell.action is SpellAction.SILENCE:
            has_effective_target = any(target.can_cast and not target.silenced for target in applicable)
        else:
            has_effective_target = any(target.speed >= 0 for target in applicable)
        if not has_effective_target:
            return MonsterSpellCandidate(())
    if spell.to_all and spell.action is SpellAction.PURGE and not any(
        not target.blocks_purge
        and has_dispellable_buffs(target.protection, target.speed, target.magic_shield)
        for target in targets
    ):
        return MonsterSpellCandidate(())
    return MonsterSpellCandidate(indexes)


def prefer_monster_attack_targets(
    indexes: tuple[int, ...], *, intelligence: int,
    is_sleeping: Callable[[int], bool],
    is_confused: Callable[[int], bool],
    is_paralyzed: Callable[[int], bool],
    is_armor_broken: Callable[[int], bool],
    is_defending: Callable[[int], bool],
    spell_attack: bool = False,
) -> tuple[int, ...]:
    """Keep the highest-priority targets among the attack's legal targets."""

    if len(indexes) < 2 or intelligence <= 0:
        return indexes
    if intelligence not in (1, 2, 5):
        return tuple(
            index for index in indexes
            if not is_confused(index) and (is_sleeping(index) or is_paralyzed(index))
        ) or indexes
    if spell_attack:
        return tuple(
            index for index in indexes if not is_sleeping(index) and not is_confused(index)
        ) or indexes

    def priority(index: int) -> int:
        if intelligence in (2, 5) and is_defending(index):
            return 0
        if is_sleeping(index):
            return 3
        if is_armor_broken(index):
            return 2
        return 1

    priorities = {index: priority(index) for index in indexes}
    highest = max(priorities.values())
    return tuple(index for index in indexes if priorities[index] == highest)


def prefer_monster_support_targets(
    spell: Spell, indexes: tuple[int, ...], *, intelligence: int,
    level_at: Callable[[int], int],
) -> tuple[int, ...]:
    """Keep the highest-level eligible targets for intelligence 2 buffs."""

    if (
        intelligence != 2 or spell.to_all or len(indexes) < 2
        or spell.action not in (SpellAction.HASTE, SpellAction.PROTECTION)
    ):
        return indexes
    highest_level = max(map(level_at, indexes))
    return tuple(index for index in indexes if level_at(index) == highest_level)


AttackTarget = TypeVar("AttackTarget")


def monster_attack_targets(
    visible_targets: Iterable[AttackTarget], *,
    special_actions: Sequence[MonsterSpecialAction], is_front_row: bool,
    target_is_front_row: Callable[[AttackTarget], bool],
) -> tuple[AttackTarget, ...]:
    """Apply normal attack reach to the living, visible targets."""

    if MonsterSpecialAction.RANGED_ATTACK in special_actions:
        return tuple(visible_targets)
    if is_front_row:
        return tuple(target for target in visible_targets if target_is_front_row(target))
    return ()


def reinforcement_target(
    caller: MonsterDefinition,
    definitions: Sequence[MonsterDefinition],
) -> MonsterDefinition:
    """Pick the strongest lower-level monster of the caller's tribe."""

    candidates = (
        definition
        for definition in definitions
        if definition.tribe is caller.tribe and definition.level < caller.level
    )
    return max(candidates, key=lambda definition: definition.level, default=caller)


def reinforcement_arrives(living_monster_count: int) -> bool:
    """Use ZERO's 0..2 roll for one actionable monster turn."""

    if (
        isinstance(living_monster_count, bool)
        or not isinstance(living_monster_count, int)
        or living_monster_count < 1
    ):
        raise ValueError("living_monster_count must be a positive integer")
    return (
        living_monster_count < 3
        and 3 - living_monster_count > random.randint(0, 2)
    )


def should_use_counter_stance(
    special_actions: Sequence[MonsterSpecialAction], *,
    actionable: bool, in_stance: bool, poisoned: bool, silenced: int,
    defense_modifier: int, speed_modifier: int,
) -> bool:
    """Override normal AI once per turn while the actor is afflicted."""

    return (
        MonsterSpecialAction.COUNTER_STANCE in special_actions
        and actionable and not in_stance
        and (poisoned or silenced > 0 or defense_modifier < 0 or speed_modifier < 0)
    )


def monster_intimidation_is_eligible(
    special_actions: Sequence[MonsterSpecialAction], *,
    has_targets: bool, intelligence: int, roll: Callable[[], float],
) -> bool:
    """Check targets and give non-rotating monsters a 50% candidate chance."""

    return (
        has_targets and MonsterSpecialAction.INTIMIDATION in special_actions
        and (intelligence == 3 or roll() < 0.5)
    )


def elder_dragon_poison_breath_is_triggered(
    *, hp: int, max_hp: int, party_hp: Iterable[tuple[int, int]],
) -> bool:
    return 0 < hp <= max_hp // 4 or any(
        0 < member_hp <= member_max_hp // 4 for member_hp, member_max_hp in party_hp
    )


def monster_action_candidates(
    *, special_actions: Sequence[MonsterSpecialAction], is_front_row: bool,
    can_attack: bool, can_charge: bool, spell_keys: Sequence[str],
    escape_eligible: bool, call_eligible: bool = False,
    can_breathe: bool = False,
    intelligence: int = 0, fire_breath_effective: bool = True,
    poison_breath_effective: bool = True,
    can_earthquake: bool = False,
    can_iai: bool = False,
    can_intimidate: bool = False,
    can_tempt: bool = False,
    black_wind_has_targets: bool = False,
    priority_spell_key: str | None = None,
    allow_area_attacks: bool = True,
    previous_action: MonsterActionChoice | None = None,
    poison_breath_triggered: bool = False,
) -> tuple[MonsterActionChoice, ...]:
    """Build candidates using spell keys already filtered by the caller."""

    can_attack_from_row = is_front_row or MonsterSpecialAction.RANGED_ATTACK in special_actions
    attack_available = can_attack_from_row and can_attack
    if intelligence == 5:
        if previous_action is not None and poison_breath_triggered and can_breathe:
            return (MonsterAction.POISON_BREATH,)
        if priority_spell_key is not None:
            return (MonsterSpellAction(priority_spell_key),)
        if spell_keys:
            return tuple(MonsterSpellAction(key) for key in spell_keys)
        if previous_action is not None:
            return (MonsterAction.DEFEND,)
        return (MonsterAction.ATTACK if attack_available else MonsterAction.IDLE,)

    can_call = MonsterSpecialAction.CALL in special_actions and call_eligible
    if can_call and intelligence >= 4:
        return (MonsterAction.CALL,)
    if priority_spell_key is not None and intelligence != 3:
        return (MonsterSpellAction(priority_spell_key),)
    candidates: list[MonsterActionChoice] = []
    if MonsterSpecialAction.ESCAPE in special_actions and (intelligence == 3 or escape_eligible):
        candidates.append(MonsterAction.ESCAPE)
    if MonsterSpecialAction.CHARGE in special_actions and can_charge:
        candidates.append(MonsterAction.CHARGE)
    if attack_available and MonsterSpecialAction.CONSTRICTION in special_actions:
        candidates.append(MonsterAction.CONSTRICTION)
    if can_call:
        candidates.append(MonsterAction.CALL)
    if allow_area_attacks:
        if can_iai and can_attack_from_row and MonsterSpecialAction.IAI in special_actions:
            candidates.append(MonsterAction.IAI)
        if can_breathe:
            if MonsterSpecialAction.POISON_BREATH in special_actions and (
                intelligence != 4 or poison_breath_effective
            ):
                candidates.append(MonsterAction.POISON_BREATH)
            if MonsterSpecialAction.FIRE_BREATH in special_actions and (
                intelligence not in (4, 7) or fire_breath_effective
            ):
                candidates.append(MonsterAction.FIRE_BREATH)
        if MonsterSpecialAction.EARTHQUAKE in special_actions and can_earthquake:
            candidates.append(MonsterAction.EARTHQUAKE)
    if MonsterSpecialAction.INTIMIDATION in special_actions and can_intimidate:
        candidates.append(MonsterAction.INTIMIDATION)
    if MonsterSpecialAction.TEMPTATION in special_actions and can_tempt:
        candidates.append(MonsterAction.TEMPTATION)
    if MonsterSpecialAction.MIRROR in special_actions:
        candidates.append(MonsterAction.DEFEND)
    if MonsterSpecialAction.BLACK_WIND in special_actions and (
        intelligence <= 0 or black_wind_has_targets
    ):
        candidates.append(MonsterAction.BLACK_WIND)
    candidates.extend(MonsterSpellAction(key) for key in spell_keys)
    if attack_available:
        candidates.append(MonsterAction.ATTACK)
    elif not can_attack_from_row and intelligence != 3 and (intelligence <= 1 or not candidates):
        candidates.append(MonsterAction.IDLE)
    return tuple(candidates)


def rotate_monster_action(
    *, special_actions: Sequence[MonsterSpecialAction], spell_keys: Sequence[str],
    candidates: Sequence[MonsterActionChoice], is_front_row: bool,
    next_index: int | None, choose_start: Callable[[int], int],
) -> tuple[MonsterActionChoice | None, int]:
    """Scan the fixed rotation for this turn's first available action."""

    rotation = monster_action_candidates(
        special_actions=special_actions, spell_keys=spell_keys,
        is_front_row=True, can_attack=True, can_charge=True,
        escape_eligible=True, call_eligible=True, can_breathe=True,
        can_earthquake=True, can_iai=True, can_intimidate=True, can_tempt=True,
        black_wind_has_targets=True,
    )
    count = len(rotation)
    start = choose_start(count) if next_index is None else next_index
    can_attack_from_row = is_front_row or MonsterSpecialAction.RANGED_ATTACK in special_actions
    for offset in range(count):
        index = (start + offset) % count
        action = rotation[index]
        following = (index + 1) % count
        if action is MonsterAction.ATTACK and not can_attack_from_row:
            return MonsterAction.IDLE, following
        if action in candidates:
            return action, following
    return None, start


def select_monster_action(
    *,
    special_actions: Sequence[MonsterSpecialAction],
    is_front_row: bool,
    can_attack: bool,
    can_charge: bool,
    party_actual_attacks: Sequence[int],
    monster_attack: int,
    spell_keys: Sequence[str] = (),
    call_slot: int | None = None,
    intelligence: int = 0,
    can_breathe: bool = False,
    fire_breath_effective: bool = True,
    poison_breath_effective: bool = True,
    can_earthquake: bool = False,
    can_iai: bool = False,
    can_intimidate: bool = False,
    can_tempt: bool = False,
    black_wind_has_targets: bool = False,
    priority_spell_key: str | None = None,
    rotation_state: MonsterBattleState | None = None,
    learned_spell_keys: Sequence[str] = (),
    allow_area_attacks: bool = True,
    previous_action: MonsterActionChoice | None = None,
    poison_breath_triggered: bool = False,
) -> MonsterActionChoice | None:
    """Choose one DA2-style candidate, including call and ZERO's charge.

    At intelligence 3, escape is always available in its rotation slot.
    Other intelligence levels use DA2's two-stage eligibility check: a 50%
    gate, followed by comparing one random living member's actual attack
    against the monster's attack multiplied by a random value from 1.0 through 2.0.
    Without a priority action, eligible specials and spells have the same
    weight as a normal attack. A rear-row monster without ranged reach receives
    one idle candidate at intelligence 0 or 1, or when no other action is available.
    Call requires a placement that fits. Below intelligence 2 it uses a 3/4
    candidate gate. At intelligence 4 or higher it takes priority in generic AI.
    At intelligence 3, available actions follow a fixed rotation with a random start.
    """

    if not isinstance(is_front_row, bool):
        raise TypeError("is_front_row must be a boolean")
    if not isinstance(can_attack, bool):
        raise TypeError("can_attack must be a boolean")
    if not isinstance(can_charge, bool):
        raise TypeError("can_charge must be a boolean")
    if isinstance(monster_attack, bool) or not isinstance(monster_attack, int):
        raise TypeError("monster_attack must be an integer")
    if monster_attack < 0:
        raise ValueError("monster_attack must not be negative")
    if any(
        isinstance(attack, bool) or not isinstance(attack, int) or attack < 0
        for attack in party_actual_attacks
    ):
        raise ValueError("party_actual_attacks must contain non-negative integers")
    if isinstance(spell_keys, (str, bytes)) or any(
        not isinstance(key, str) or not key for key in spell_keys
    ):
        raise ValueError("spell_keys must contain non-empty strings")
    if len(spell_keys) != len(set(spell_keys)):
        raise ValueError("spell_keys must not contain duplicates")

    specials = tuple(special_actions)
    if any(not isinstance(action, MonsterSpecialAction) for action in specials):
        raise TypeError("special_actions must contain MonsterSpecialAction values")

    escape_eligible = False
    if (
        intelligence not in (3, 5)
        and MonsterSpecialAction.ESCAPE in specials
        and party_actual_attacks
        and random.randint(0, 1) > 0
    ):
        member_attack = random.choice(tuple(party_actual_attacks))
        if member_attack > monster_attack * random.uniform(1.0, 2.0):
            escape_eligible = True
    call_eligible = (
        MonsterSpecialAction.CALL in specials and call_slot is not None
        and (intelligence >= 2 or random.randint(0, 3) > 0)
    )
    candidates = monster_action_candidates(
        special_actions=specials, is_front_row=is_front_row,
        can_attack=can_attack, can_charge=can_charge, spell_keys=spell_keys,
        escape_eligible=escape_eligible, call_eligible=call_eligible,
        can_breathe=can_breathe,
        intelligence=intelligence, fire_breath_effective=fire_breath_effective,
        poison_breath_effective=poison_breath_effective,
        can_earthquake=can_earthquake,
        can_iai=can_iai,
        can_intimidate=monster_intimidation_is_eligible(
            specials, has_targets=can_intimidate, intelligence=intelligence, roll=random.random,
        ),
        can_tempt=can_tempt,
        black_wind_has_targets=black_wind_has_targets,
        priority_spell_key=priority_spell_key,
        allow_area_attacks=allow_area_attacks,
        previous_action=previous_action,
        poison_breath_triggered=poison_breath_triggered,
    )

    if intelligence == 3:
        if rotation_state is None:
            raise ValueError("intelligence 3 requires per-monster rotation state")
        action, rotation_state.action_rotation_index = rotate_monster_action(
            special_actions=specials, spell_keys=learned_spell_keys,
            candidates=candidates, is_front_row=is_front_row,
            next_index=rotation_state.action_rotation_index, choose_start=random.randrange,
        )
        return action
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]
    return random.choice(list(candidates))


__all__ = [
    "MonsterAction",
    "MonsterActionChoice",
    "MonsterSpellAction",
    "MonsterAreaAttackCooldown",
    "MonsterSpellTarget",
    "MonsterSpellCandidate",
    "elder_dragon_poison_breath_is_triggered",
    "evaluate_monster_spell",
    "is_monster_area_attack_spell",
    "known_party_resistances",
    "evaluate_monster_support_spell",
    "monster_spell_evaluation_order",
    "monster_attack_targets",
    "monster_intimidation_is_eligible",
    "prefer_monster_attack_targets",
    "reinforcement_arrives",
    "reinforcement_target",
    "monster_action_candidates",
    "rotate_monster_action",
    "select_monster_action",
    "should_use_counter_stance",
]
