"""Immutable inputs and results for automatic battle decisions."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from math import floor

if __package__:
    from .battle_breath import member_breath_attack
    from .battle_commands import BattleCommand, member_attack_weapons
    from .battle_layout import MonsterPlacement
    from .battle_physical import iai_attack_power, member_physical_attack
    from .item import AdditionalEffect, Item, ItemSpecial
    from .member import (
        EquipmentSet,
        EquipmentSlot,
        Gender,
        Member,
        ProficiencyAptitude,
        ProficiencyKind,
        Race,
    )
    from .monster import MonsterSpecialAction, MonsterTribe
    from .resistance import ResistanceType
    from .spell import Spell
    from .state import AutoBattleConfig
else:
    from battle_breath import member_breath_attack
    from battle_commands import BattleCommand, member_attack_weapons
    from battle_layout import MonsterPlacement
    from battle_physical import iai_attack_power, member_physical_attack
    from item import AdditionalEffect, Item, ItemSpecial
    from member import (
        EquipmentSet,
        EquipmentSlot,
        Gender,
        Member,
        ProficiencyAptitude,
        ProficiencyKind,
        Race,
    )
    from monster import MonsterSpecialAction, MonsterTribe
    from resistance import ResistanceType
    from spell import Spell
    from state import AutoBattleConfig


CASE_COUNT = 8
FORECAST_TURNS = 16
DISCOUNT = 0.95
EFFECT_VERSION = 2


class ItemMode(StrEnum):
    REUSABLE_EQUIPMENT = "reusable_equipment"
    NEVER = "never"


@dataclass(frozen=True)
class AutoBattlePolicy:
    config: AutoBattleConfig = field(default_factory=AutoBattleConfig)
    item_mode: ItemMode = ItemMode.REUSABLE_EQUIPMENT

    def __post_init__(self) -> None:
        if not isinstance(self.item_mode, ItemMode):
            raise TypeError("item_mode must be ItemMode")


@dataclass(frozen=True)
class AutoWeapon:
    attack: int
    hit: int
    critical_scale: float = 1.0
    power_hit: bool = False
    attribute: ResistanceType | None = None
    effect: AdditionalEffect | None = None
    iai_attack: int | None = None
    effective_tribe: MonsterTribe | None = None
    reach: int = 1
    reduces_attack_wait: bool = False


@dataclass(frozen=True)
class AutoProficiency:
    kind: ProficiencyKind
    level: int
    aptitude: ProficiencyAptitude


@dataclass(frozen=True)
class AutoCombatant:
    """Battle state with exact HP/MP and only revealed enemy affinities."""

    number: int
    key: str
    enemy: bool
    max_hp: int
    hp: int
    max_mp: int = 0
    mp: int = 0
    front: bool = True
    alive: bool = True
    agility: int = 1
    intelligence: int = 0
    magic: int = 0
    internal_level: int = 1
    defense: int = 0
    evasion: int = 0
    spell_defense: int = 0
    attack: int = 0
    hit: int = 0
    weapons: tuple[AutoWeapon, ...] = ()
    equipment: EquipmentSet = field(default_factory=EquipmentSet)
    proficiencies: tuple[AutoProficiency, ...] = ()
    skills: frozenset[str] = frozenset()
    spells: tuple[Spell, ...] = ()
    special_actions: tuple[MonsterSpecialAction, ...] = ()
    additional_effects: tuple[AdditionalEffect, ...] = ()
    resistances: frozenset[ResistanceType] = frozenset()
    weaknesses: frozenset[ResistanceType] = frozenset()
    shadow: bool = False
    poisoned: bool = False
    sleeping: int = 0
    silenced: int = 0
    paralyzed: bool = False
    confused: int = 0
    stunned: bool = False
    protection: int = 0
    speed: int = 0
    magic_shield_charges: int = 0
    healing: int = 0
    hidden: bool = False
    defending: bool = False
    cover: int | None = None
    focus: int | None = None
    known_fields: frozenset[str] = frozenset()
    hp_displayed: bool = False
    species_key: str = ""
    tribe: MonsterTribe | None = None
    floating: bool = False  # Whether the combatant can float when standing.
    robot: bool = False
    slow_turns: int = 0
    defense_down_turns: int = 0
    gender: Gender = Gender.NONE
    action_rotation_index: int | None = None
    monster_placement: MonsterPlacement | None = None
    is_boss: bool = False
    breath_attack: float = 0.0
    tested_party_affinities: frozenset[tuple[str, ResistanceType]] = frozenset()
    retaliate_rate_multiplier: int = 1
    mastered_spell_school_count: int = 0
    stun_recovery_protected: bool = False
    shield_bash_rate: int = 0
    counter_stance: bool = False

    @classmethod
    def from_member(
        cls,
        member: Member,
        number: int,
        *,
        front: bool,
        spells: tuple[Spell, ...],
        hidden: bool = False,
        defending: bool = False,
        cover: int | None = None,
        focus: int | None = None,
    ) -> AutoCombatant:
        stats = member.battle_stats
        weapons = []
        for slot, weapon in member_attack_weapons(
            member, attacker_is_front_row=front, unrestricted_range=True,
        ):
            attack = (
                stats.attack_right if slot is EquipmentSlot.RIGHT else stats.attack_left
            )
            hit = stats.hit_right if slot is EquipmentSlot.RIGHT else stats.hit_left
            if attack is None or hit is None:
                continue
            weapons.append(
                AutoWeapon(
                    attack=member_physical_attack(
                        attack,
                        member.adjusted_abilities.strength,
                        member.weapon_level(weapon),
                        member.internal_level,
                    ),
                    hit=hit.total,
                    critical_scale=1.5
                    if member.uses_two_handed_weapon(weapon)
                    else 1.0,
                    power_hit=weapon.special is ItemSpecial.POWER_HIT,
                    attribute=(
                        ResistanceType(weapon.attack_attribute.value)
                        if weapon.attack_attribute is not None
                        else None
                    ),
                    effect=weapon.additional_effect,
                    effective_tribe=weapon.effective_tribe,
                    reach=weapon.reach,
                    reduces_attack_wait=weapon.special is ItemSpecial.ATK_REDUCE_WT,
                    iai_attack=(
                        member_physical_attack(
                            iai_attack_power(attack),
                            member.adjusted_abilities.strength,
                            member.weapon_level(weapon),
                            member.internal_level,
                        )
                        if slot is EquipmentSlot.RIGHT and weapon.subtype == "KATANA"
                        else None
                    ),
                )
            )
        armor = member.equipment.armor_items()
        keys = (
            "Aim",
            "Hide",
            "Identify",
            "Pray",
            "Cover",
            "Retaliate",
            "Reflect",
            "Iai",
            "Focus",
            "Breath",
            "MP share",
            "Power Hit",
            "Lethal",
            "Dual-Wield",
        )
        return cls(
            number=number,
            key=f"pc:{member.definition.key}",
            enemy=False,
            max_hp=member.max_hp,
            hp=member.hp,
            max_mp=member.max_mp,
            mp=member.mp,
            front=front,
            floating=member.definition.race is Race.FAIRY,
            robot=member.definition.race is Race.ROBOT,
            gender=member.definition.gender,
            alive=member.is_alive,
            agility=member.adjusted_abilities.agility,
            magic=member.adjusted_abilities.magic,
            internal_level=member.internal_level,
            defense=sum(item.defense for item in armor),
            evasion=sum(item.evasion for item in armor) + member.shield_evasion_bonus,
            spell_defense=stats.spell_resistance,
            breath_attack=member_breath_attack(member),
            shield_bash_rate=member.shield_bash_rate,
            weapons=tuple(weapons),
            equipment=member.equipment,
            proficiencies=tuple(
                AutoProficiency(k, p.level, p.aptitude)
                for k, p in member.proficiencies.items()
            ),
            mastered_spell_school_count=member.mastered_spell_school_count,
            skills=frozenset(k for k in keys if member.has_skill(k)),
            retaliate_rate_multiplier=member.retaliate_rate_multiplier,
            spells=spells,
            resistances=member.resistances,
            poisoned=member.poisoned,
            sleeping=member.sleeping,
            silenced=member.silenced,
            paralyzed=member.paralyzed,
            confused=member.confused,
            stunned=member.stunned,
            stun_recovery_protected=member.stun_recovery_protected,
            protection=member.protection_level,
            speed=member.speed_modifier,
            magic_shield_charges=member.magic_shield_charges,
            slow_turns=member.slow_turns,
            defense_down_turns=member.defense_down_turns,
            healing=member.battle_healing,
            hidden=hidden,
            defending=defending,
            cover=cover,
            focus=focus,
        )


@dataclass(frozen=True)
class AutoBattleSnapshot:
    combatants: tuple[AutoCombatant, ...]
    gauges: tuple[tuple[int, float], ...]
    active_number: int
    spells: tuple[Spell, ...]
    policy: AutoBattlePolicy = field(default_factory=AutoBattlePolicy)
    surprise_pending: frozenset[int] = frozenset()
    surprise_original_rows: tuple[tuple[int, bool], ...] = ()
    used_spell_types: frozenset[str] = frozenset()
    surprise_deferred: frozenset[int] = frozenset()
    consumables: tuple[tuple[Item, int], ...] = ()
    monster_area_attack_attacker: int | None = None
    # Party numbers whose last turn was followed by another member's HP heal.
    ally_healed_since_turn: frozenset[int] = frozenset()
    party_magic_boosted: bool = False
    conserve_mp: bool = True

    def __post_init__(self) -> None:
        numbers = {c.number for c in self.combatants}
        if len(numbers) != len(self.combatants):
            raise ValueError("duplicate combatant number")
        if not self.gauges or self.gauges[0][0] != self.active_number:
            raise ValueError("active combatant must lead timeline")
        if any(n not in numbers for n, _ in self.gauges):
            raise ValueError("timeline refers to an unknown combatant")
        if not any(not c.enemy and c.alive for c in self.combatants):
            raise ValueError("cannot decide after defeat")
        if not any(c.enemy and c.alive for c in self.combatants):
            raise ValueError("cannot decide after victory")


@dataclass(frozen=True)
class AutoAction:
    command: BattleCommand
    targets: tuple[int, ...] = ()
    spell_key: str = ""
    equipment_slot: str = ""
    item_key: str = ""

    def stable_key(
        self, snapshot: AutoBattleSnapshot, *, target_keys: Mapping[int, str] | None = None,
    ) -> tuple:
        if target_keys is None:
            target_keys = {c.number: c.key for c in snapshot.combatants}
        return (
            self.command.value,
            self.spell_key,
            self.equipment_slot,
            self.item_key,
            tuple(target_keys[n] for n in self.targets),
        )


@dataclass(frozen=True)
class AutoActionEvaluation:
    action: AutoAction
    components: tuple[tuple[str, float], ...]
    cost: float
    score: float
    rounded_score: float
    defeat_fraction: float
    new_deaths: float
    current_cost: float
    next_gauge: float
    first_spell_types: int
    exclusion: str = ""
    stops_next_enemy_turn: bool = False
    fallback_only: bool = False

    @property
    def safety_key(self) -> tuple[int, int]:
        return floor(16 * self.defeat_fraction), floor(4 * self.new_deaths)

    def selection_key(self, snapshot: AutoBattleSnapshot) -> tuple:
        """Rank fallback actions last, then compare safety and score."""

        return (
            self.fallback_only,
            *self.safety_key,
            -self.rounded_score,
            self.defeat_fraction,
            self.new_deaths,
            self.current_cost,
            -self.next_gauge,
            -self.first_spell_types,
            self.action.stable_key(snapshot),
        )


@dataclass(frozen=True)
class AutoBattleDecision:
    action: AutoAction
    evaluations: tuple[AutoActionEvaluation, ...]
    excluded: tuple[tuple[str, str], ...]
    effect_version: int = EFFECT_VERSION
    case_count: int = CASE_COUNT
    forecast_turns: int = FORECAST_TURNS
    discount: float = DISCOUNT
    reason: str = "simulation"
    unadjusted_evaluations: tuple[AutoActionEvaluation, ...] = ()


@dataclass(frozen=True)
class AutoBattleLogEntry:
    sequence: int
    snapshot: AutoBattleSnapshot
    decision: AutoBattleDecision


def quantile(case: int, number: int, turn: int, target: int, purpose: int) -> float:
    j = ((turn * 10 + number) * 10 + target) * 16 + purpose
    return ((case + 0.5) / CASE_COUNT + ((37 * j) % 101) / 101) % 1.0
