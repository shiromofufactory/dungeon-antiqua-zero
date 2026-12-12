"""Magic-effect calculations shared by battle scenes and tests."""

from __future__ import annotations

from collections.abc import Callable, Collection
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

if __package__ == "":
    from resistance import ResistanceType
    if TYPE_CHECKING:
        from monster import MonsterTribe
        from spell import Spell
else:
    from .resistance import ResistanceType
    if TYPE_CHECKING:
        from .monster import MonsterTribe
        from .spell import Spell


SPELL_REFLECTION_ROLL_COUNT = 100
MAGIC_SHIELD_MAX_CHARGES = 3
MAGIC_SHIELD_ATTRIBUTES = frozenset((
    ResistanceType.FIRE, ResistanceType.FREEZE, ResistanceType.DARK,
))


def spell_resistances(
    equipment_or_innate: frozenset[ResistanceType], magic_shield: bool,
) -> frozenset[ResistanceType]:
    """Apply the temporary shield to spells and breaths only."""

    return equipment_or_innate | MAGIC_SHIELD_ATTRIBUTES if magic_shield else equipment_or_innate


def magic_shield_activates(
    attribute: ResistanceType | None, equipment_or_innate: frozenset[ResistanceType],
) -> bool:
    """Return whether an active shield supplies the resistance for this impact."""

    return attribute in MAGIC_SHIELD_ATTRIBUTES and attribute not in equipment_or_innate


def has_dispellable_buffs(protection: int, speed: int, magic_shield: bool) -> bool:
    """Return whether a target has a bonus Purge can remove."""

    return protection > 0 or speed > 0 or magic_shield


def spell_reflection_chance(
    *, defending: bool, has_reflect: bool, equipment_reflects: bool = False,
    equipment_enhanced: bool = False, reflecting_shield_level: int | None = None,
) -> int:
    """Return the reflection chance as a percentage."""

    if defending and has_reflect:
        return SPELL_REFLECTION_ROLL_COUNT
    if equipment_reflects:
        if defending and equipment_enhanced:
            return SPELL_REFLECTION_ROLL_COUNT
        chance = 25 if reflecting_shield_level is None else 21 + reflecting_shield_level
        return chance * (2 if defending or equipment_enhanced else 1)
    return 0


def black_wind_has_effect(
    *, poisoned: bool, sleeping: int, confused: int, silenced: int,
    defense_modifier: int, speed_modifier: int,
) -> bool:
    """Return whether DA2's Black Wind can cure or remove a condition."""

    return bool(
        poisoned or sleeping or confused or silenced
        or defense_modifier < 0 or speed_modifier < 0
    )


DEFAULT_DEBUFF_MIN_TURNS = 4
CONFUSE_MIN_TURNS = 2
CONFUSE_MAX_TURNS = 4
TEMPTATION_RATE = 6
PRAY_SUCCESS_ROLL_COUNT = 10_000
MIN_PROTECTION_LEVEL = -1
MAX_PROTECTION_LEVEL = 2

DA2_DEFAULT_ITEM_SPELL_ABILITY = 20
DA2_MINIMUM_HEAL_RATE = 0.8
DA2_HEAL_RATE_RANGE = 0.4
SPELL_DAMAGE_MINIMUM_RATE = 0.20
SPELL_DAMAGE_RATE_RANGE = 0.05
DA2_POISON_DAMAGE_DENOMINATOR = 16
DA2_BATTLE_HEALING_DENOMINATOR = 16
_BOSS_BATTLE_HEALING_DENOMINATOR = 32


def debuff_turn_range(resistances: Collection[ResistanceType]) -> tuple[int, int]:
    """Return the inclusive duration range for silence and stat debuffs."""

    minimum = DEFAULT_DEBUFF_MIN_TURNS - int(ResistanceType.DEATH in resistances)
    return minimum, minimum + 1


def modified_defense(base_defense: int, protection_level: int) -> int:
    """Calculate effective defense from the shared battle defense stages."""

    stage = -2 if protection_level < 0 else protection_level
    return max(0, int((base_defense + stage * 5) * (1 + stage / 4)))


class SpellAffinity(StrEnum):
    """The DA2-compatible elemental relation shown with a damage result."""

    NORMAL = "normal"
    WEAK = "weak"
    RESIST = "resist"


@dataclass(frozen=True)
class HealingResult:
    """One DA2-compatible HEAL result before it mutates its target."""

    amount: int
    cures_ailments: bool = False


@dataclass(frozen=True)
class SpellDamageResult:
    """One resolved spell-damage value and its elemental relation."""

    damage: int
    affinity: SpellAffinity = SpellAffinity.NORMAL
    is_miss: bool = False
    instant_death: bool = False


@dataclass(frozen=True)
class StatusSpellResult:
    """One DA2-style status-spell success check and elemental relation."""

    success: bool
    success_rate: float
    affinity: SpellAffinity = SpellAffinity.NORMAL


def _nonnegative_integer(value: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer")
    if value < 0:
        raise ValueError(f"{name} must not be negative")
    return value


def _spell_amount(amount: int, boosted: bool) -> int:
    return amount * 3 // 2 if boosted else amount


def revival_hp(*, max_hp: int, hp_percentage: int, boosted: bool = False) -> int:
    """Return the HP restored by revival, capped at maximum HP."""

    amount = max(1, max_hp * hp_percentage // 100)
    return min(max_hp, _spell_amount(amount, boosted))


def member_spell_ability(*, magic: int, internal_level: int) -> int:
    """Return DA2's level-adjusted spell ability using ZERO's magic stat."""

    magic = _nonnegative_integer(magic, "magic")
    internal_level = _nonnegative_integer(internal_level, "internal_level")
    return magic * (51 + internal_level) // 50


def member_spell_modifier(
    *,
    magic: int,
    spell_level: int,
    internal_level: int,
) -> float:
    """Return the character-specific modifier shared by offensive magic.

    Status spells will use the same value when their effects are implemented.
    ``spell_level`` is the member's current proficiency in the spell school.
    """

    magic = _nonnegative_integer(magic, "magic")
    spell_level = _nonnegative_integer(spell_level, "spell_level")
    internal_level = _nonnegative_integer(internal_level, "internal_level")
    return magic * (7 + spell_level + internal_level / 25) / 16


def spell_cast_delay(
    *, spell_level: int, reduced_wait: bool = False, mastered_school_count: int = 0,
) -> int:
    """Return the signed post-action delay after equipment and mastery bonuses."""

    spell_level = _nonnegative_integer(spell_level, "spell_level")
    mastered_school_count = _nonnegative_integer(
        mastered_school_count, "mastered_school_count",
    )
    return 17 - spell_level - (8 if reduced_wait else 0) - mastered_school_count


def resolve_pray_recovery(
    *, magic: int, internal_level: int, success_roll: int, random_factor: float,
) -> int | None:
    """Return the rolled MP restoration, or None when the prayer misses."""

    magic = _nonnegative_integer(magic, "magic")
    internal_level = _nonnegative_integer(internal_level, "internal_level")
    # magic * 1.5 * (51 + level) / 50 percent, in hundredths of a percent.
    success_threshold = min(PRAY_SUCCESS_ROLL_COUNT, magic * 3 * (51 + internal_level))
    if success_roll >= success_threshold:
        return None
    return resolve_recovery_amount(
        intensity=12,
        ability=DA2_DEFAULT_ITEM_SPELL_ABILITY,
        random_factor=random_factor,
    )


def resolve_spell_damage(
    *,
    intensity: int,
    spell_modifier: float,
    target_spell_defense: int,
    attribute: ResistanceType | None,
    target_weaknesses: frozenset[ResistanceType],
    target_resistances: frozenset[ResistanceType],
    target_is_shadow: bool = False,
    flying_effective: bool = False,
    dark_resistance_causes_miss: bool = False,
    random_factor: float,
    boosted: bool = False,
) -> SpellDamageResult:
    """Resolve DAMAGE magic with ZERO's formula and DA2's affinities."""

    intensity = _nonnegative_integer(intensity, "intensity")
    if isinstance(spell_modifier, bool) or not isinstance(
        spell_modifier,
        (int, float),
    ):
        raise TypeError("spell_modifier must be a number")
    if spell_modifier < 0:
        raise ValueError("spell_modifier must not be negative")
    target_spell_defense = _nonnegative_integer(
        target_spell_defense,
        "target_spell_defense",
    )
    if target_spell_defense > 100:
        raise ValueError("target_spell_defense must not exceed 100")
    if attribute is not None and not isinstance(attribute, ResistanceType):
        raise TypeError("attribute must be a ResistanceType or None")
    if not isinstance(target_weaknesses, frozenset) or not all(
        isinstance(value, ResistanceType) for value in target_weaknesses
    ):
        raise TypeError("target_weaknesses must be a ResistanceType frozenset")
    if not isinstance(target_resistances, frozenset) or not all(
        isinstance(value, ResistanceType) for value in target_resistances
    ):
        raise TypeError("target_resistances must be a ResistanceType frozenset")
    if not isinstance(target_is_shadow, bool):
        raise TypeError("target_is_shadow must be a boolean")
    if not isinstance(flying_effective, bool):
        raise TypeError("flying_effective must be a boolean")
    if isinstance(random_factor, bool) or not isinstance(
        random_factor,
        (int, float),
    ):
        raise TypeError("random_factor must be a number")
    if not 0 <= random_factor <= 1:
        raise ValueError("random_factor must be from 0.0 to 1.0")

    if dark_resistance_causes_miss and ResistanceType.DARK in target_resistances:
        return SpellDamageResult(0, SpellAffinity.RESIST, is_miss=True)

    affinity = SpellAffinity.NORMAL
    multiplier = 1.0
    if attribute is not None and attribute in target_resistances:
        affinity = SpellAffinity.RESIST
        multiplier = 1.0 / 3.0
    elif attribute is not None and attribute in target_weaknesses:
        affinity = SpellAffinity.WEAK
        multiplier = 3.0
    elif flying_effective and target_is_shadow:
        affinity = SpellAffinity.WEAK
        multiplier = 2.0

    random_rate = SPELL_DAMAGE_MINIMUM_RATE + (
        random_factor * SPELL_DAMAGE_RATE_RANGE
    )
    damage = int(
        intensity
        * spell_modifier
        * (100 - target_spell_defense)
        / 100
        * random_rate
        * multiplier
    )
    return SpellDamageResult(_spell_amount(damage, boosted), affinity)


@dataclass(frozen=True)
class MpDrainResult:
    lost_mp: int
    restored_mp: int


def mp_drain_is_eligible(
    *, intelligence: int, target_mp: int, caster_mp: int, caster_max_mp: int,
) -> bool:
    """Check the current MP of both combatants before rolling for the counter."""

    return (intelligence <= 0 or target_mp > 0) and (
        intelligence not in (1, 2, 4, 5) or caster_mp * 5 < caster_max_mp * 4
    )


def resolve_mp_drain(
    *, magic: int, target_spell_defense: int, target_mp: int,
    caster_mp: int, caster_max_mp: int, random_factor: float,
) -> MpDrainResult:
    """Resolve the monster special as a neutral spell against MP."""

    amount = resolve_spell_damage(
        intensity=10,
        spell_modifier=magic,
        target_spell_defense=target_spell_defense,
        attribute=None,
        target_weaknesses=frozenset(),
        target_resistances=frozenset(),
        random_factor=random_factor,
    ).damage
    lost = min(target_mp, amount)
    return MpDrainResult(lost, min(lost, caster_max_mp - caster_mp))


def resolve_status_spell(
    *,
    spell_modifier: float,
    rate: int,
    target_spell_defense: int,
    attribute: ResistanceType | None,
    target_weaknesses: frozenset[ResistanceType],
    target_resistances: frozenset[ResistanceType],
    success_roll: int,
) -> StatusSpellResult:
    """Resolve DA2's status success check using ZERO's spell modifier.

    ``success_rate`` uses DA2's twenty-step scale: each point corresponds to
    five percentage points while a value above twenty is an automatic success.
    An explicit resistance still makes the effect fail before that roll.
    """

    if isinstance(spell_modifier, bool) or not isinstance(
        spell_modifier,
        (int, float),
    ):
        raise TypeError("spell_modifier must be a number")
    if spell_modifier < 0:
        raise ValueError("spell_modifier must not be negative")
    rate = _nonnegative_integer(rate, "rate")
    target_spell_defense = _nonnegative_integer(
        target_spell_defense,
        "target_spell_defense",
    )
    if attribute is not None and not isinstance(attribute, ResistanceType):
        raise TypeError("attribute must be a ResistanceType or None")
    if not isinstance(target_weaknesses, frozenset) or not all(
        isinstance(value, ResistanceType) for value in target_weaknesses
    ):
        raise TypeError("target_weaknesses must be a ResistanceType frozenset")
    if not isinstance(target_resistances, frozenset) or not all(
        isinstance(value, ResistanceType) for value in target_resistances
    ):
        raise TypeError("target_resistances must be a ResistanceType frozenset")
    success_roll = _nonnegative_integer(success_roll, "success_roll")
    if success_roll > 19:
        raise ValueError("success_roll must be from 0 to 19")

    if attribute is not None and attribute in target_resistances:
        return StatusSpellResult(False, 0.0, SpellAffinity.RESIST)

    affinity = SpellAffinity.NORMAL
    success_rate = max(
        1.0,
        (spell_modifier - target_spell_defense) / 2 + rate,
    )
    if attribute is not None and attribute in target_weaknesses:
        affinity = SpellAffinity.WEAK
        success_rate += 10
    return StatusSpellResult(success_rate > success_roll, success_rate, affinity)


def heavengate_target_is_eligible(
    spell: Spell, *, target_tribe: MonsterTribe | None, target_is_boss: bool,
) -> bool:
    """Only non-boss monsters of the spell's target tribe can be banished."""

    return (
        target_tribe is not None and target_tribe == spell.effective_race and not target_is_boss
    )


def resolve_attack_spell(
    spell: Spell, *, spell_modifier: float, target_hp: int,
    target_spell_defense: int, target_weaknesses: frozenset[ResistanceType],
    target_resistances: frozenset[ResistanceType], roll_damage: Callable[[], float],
    roll_status: Callable[[], int], target_is_shadow: bool = False,
    target_tribe: MonsterTribe | None = None, target_is_boss: bool = False,
    dark_resistance_causes_miss: bool = False,
    boosted: bool = False,
) -> SpellDamageResult:
    """Resolve fixed HP loss, instant death, or damage for an offensive spell."""

    if spell.banishes_undead:
        if heavengate_target_is_eligible(
            spell, target_tribe=target_tribe, target_is_boss=target_is_boss,
        ):
            result = resolve_status_spell(
                spell_modifier=spell_modifier,
                rate=spell.rate,
                target_spell_defense=target_spell_defense,
                attribute=None,
                target_weaknesses=target_weaknesses,
                target_resistances=target_resistances,
                success_roll=roll_status(),
            )
            if result.success:
                return SpellDamageResult(target_hp, instant_death=True)
        return SpellDamageResult(0, is_miss=True)

    if spell.reduces_hp_to_one:
        if spell.attribute in target_resistances:
            return SpellDamageResult(0, SpellAffinity.RESIST, is_miss=True)
        return SpellDamageResult(max(1, target_hp - 1))

    if spell.can_inflict_instant_death and ResistanceType.DEATH not in target_resistances:
        result = resolve_status_spell(
            spell_modifier=spell_modifier,
            rate=spell.rate,
            target_spell_defense=target_spell_defense,
            attribute=spell.attribute,
            target_weaknesses=target_weaknesses,
            target_resistances=target_resistances,
            success_roll=roll_status(),
        )
        if result.success:
            return SpellDamageResult(target_hp, result.affinity, instant_death=True)

    return resolve_spell_damage(
        intensity=spell.intensity,
        spell_modifier=spell_modifier,
        target_spell_defense=target_spell_defense,
        attribute=spell.attribute,
        target_weaknesses=target_weaknesses,
        target_resistances=target_resistances,
        target_is_shadow=target_is_shadow,
        flying_effective=spell.effective_race == "FLYING",
        dark_resistance_causes_miss=dark_resistance_causes_miss,
        random_factor=roll_damage(),
        boosted=boosted,
    )


def poison_tick_damage(*, max_hp: int, weak_to_poison: bool = False) -> int:
    """Return DA2's rounded-up poison damage for one acting combatant."""

    max_hp = _nonnegative_integer(max_hp, "max_hp")
    if max_hp <= 0:
        raise ValueError("max_hp must be positive")
    if not isinstance(weak_to_poison, bool):
        raise TypeError("weak_to_poison must be a boolean")
    rate = 2 if weak_to_poison else 1
    return (
        max_hp * rate + DA2_POISON_DAMAGE_DENOMINATOR - 1
    ) // DA2_POISON_DAMAGE_DENOMINATOR


def battle_healing_amount(*, max_hp: int, healing: int, is_boss: bool = False) -> int:
    """Return the signed HP change from turn-start healing."""

    max_hp = _nonnegative_integer(max_hp, "max_hp")
    if max_hp <= 0:
        raise ValueError("max_hp must be positive")
    if isinstance(healing, bool) or not isinstance(healing, int):
        raise TypeError("healing must be an integer")
    if healing == 0:
        return 0
    denominator = (
        _BOSS_BATTLE_HEALING_DENOMINATOR if is_boss else DA2_BATTLE_HEALING_DENOMINATOR
    )
    magnitude = (max_hp * abs(healing) + denominator - 1) // denominator
    return magnitude if healing > 0 else -magnitude


def resolve_healing(
    *,
    intensity: int,
    ability: int,
    current_hp: int,
    max_hp: int,
    random_factor: float,
    boosted: bool = False,
) -> HealingResult:
    """Resolve DA2's HEAL amount, including its full-heal special case.

    ``random_factor`` is normalized to 0.0–1.0 so callers can inject a
    deterministic roll. The corresponding DA2 recovery multiplier is 0.8–1.2.
    """

    intensity = _nonnegative_integer(intensity, "intensity")
    ability = _nonnegative_integer(ability, "ability")
    current_hp = _nonnegative_integer(current_hp, "current_hp")
    max_hp = _nonnegative_integer(max_hp, "max_hp")
    if current_hp > max_hp:
        raise ValueError("current_hp must not exceed max_hp")
    if isinstance(random_factor, bool) or not isinstance(
        random_factor,
        (int, float),
    ):
        raise TypeError("random_factor must be a number")
    if not 0 <= random_factor <= 1:
        raise ValueError("random_factor must be from 0.0 to 1.0")

    if intensity == 0:
        return HealingResult(max_hp - current_hp, cures_ailments=True)

    return HealingResult(
        resolve_recovery_amount(
            intensity=intensity,
            ability=ability,
            random_factor=random_factor,
            boosted=boosted,
        )
    )


def resolve_recovery_amount(
    *, intensity: int, ability: int, random_factor: float, boosted: bool = False,
) -> int:
    """Return DA2's shared HP/MP recovery roll before applying a cap."""

    intensity = _nonnegative_integer(intensity, "intensity")
    ability = _nonnegative_integer(ability, "ability")
    if isinstance(random_factor, bool) or not isinstance(
        random_factor, (int, float)
    ):
        raise TypeError("random_factor must be a number")
    if not 0 <= random_factor <= 1:
        raise ValueError("random_factor must be from 0.0 to 1.0")
    if intensity == 0:
        return 0
    rate = DA2_MINIMUM_HEAL_RATE + random_factor * DA2_HEAL_RATE_RANGE
    return _spell_amount(int(intensity * ability / 10 * rate + 1), boosted)


__all__ = [
    "DA2_DEFAULT_ITEM_SPELL_ABILITY",
    "DA2_BATTLE_HEALING_DENOMINATOR",
    "DA2_HEAL_RATE_RANGE",
    "DA2_MINIMUM_HEAL_RATE",
    "DA2_POISON_DAMAGE_DENOMINATOR",
    "HealingResult",
    "MpDrainResult",
    "PRAY_SUCCESS_ROLL_COUNT",
    "SPELL_DAMAGE_MINIMUM_RATE",
    "SPELL_DAMAGE_RATE_RANGE",
    "SpellAffinity",
    "SpellDamageResult",
    "StatusSpellResult",
    "battle_healing_amount",
    "member_spell_ability",
    "member_spell_modifier",
    "mp_drain_is_eligible",
    "poison_tick_damage",
    "resolve_attack_spell",
    "resolve_healing",
    "resolve_mp_drain",
    "resolve_pray_recovery",
    "resolve_recovery_amount",
    "resolve_spell_damage",
    "resolve_status_spell",
    "revival_hp",
    "spell_cast_delay",
]
