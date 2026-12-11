"""Settle battle experience, proficiency, and post-battle character growth."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from math import isqrt
from types import MappingProxyType
from typing import Iterable, Mapping, Sequence

if __package__ == "systems":
    from item import Item
    from member import Ability, AbilityBonuses, FIORA_CHARACTER_KEY, Member, ProficiencyKind
    from state import MAX_EXPERIENCE, SaveData
    from systems.inventory import InventorySystem
    from systems.monster_records import MonsterRecordSystem
    from systems.shop import MAX_GOLD
else:
    from ..item import Item
    from ..member import Ability, AbilityBonuses, FIORA_CHARACTER_KEY, Member, ProficiencyKind
    from ..state import MAX_EXPERIENCE, SaveData
    from .inventory import InventorySystem
    from .monster_records import MonsterRecordSystem
    from .shop import MAX_GOLD


TREASURE_RATE_DENOMINATOR = 16
MAX_BATTLE_PROFICIENCY_GAIN = 100
_PROFICIENCY_ABILITIES = {
    ProficiencyKind.SWORD: Ability.STRENGTH,
    ProficiencyKind.KATANA: Ability.STRENGTH,
    ProficiencyKind.AXE: Ability.STRENGTH,
    ProficiencyKind.SPEAR: Ability.STRENGTH,
    ProficiencyKind.HAMMER: Ability.STRENGTH,
    ProficiencyKind.KNIFE: Ability.AGILITY,
    ProficiencyKind.THROWING: Ability.AGILITY,
    ProficiencyKind.SHIELD: Ability.AGILITY,
    ProficiencyKind.ROD: Ability.MAGIC,
    ProficiencyKind.MYSTIC: Ability.MAGIC,
    ProficiencyKind.SACRED: Ability.MAGIC,
    ProficiencyKind.NETHER: Ability.MAGIC,
}


@dataclass(frozen=True)
class EnemyProgressionData:
    """Immutable reward fields copied from one encountered monster record."""

    level: int
    early_appear: int
    max_occurrence: int
    gold: int
    monster_key: str = ""
    treasure_item_key: str = ""
    treasure_rate: int = 0

    def __post_init__(self) -> None:
        for name in ("level", "early_appear", "gold"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        if (
            isinstance(self.max_occurrence, bool)
            or not isinstance(self.max_occurrence, int)
            or self.max_occurrence <= 0
        ):
            raise ValueError("max_occurrence must be a positive integer")
        for name in ("monster_key", "treasure_item_key"):
            if not isinstance(getattr(self, name), str):
                raise TypeError(f"{name} must be a string")
        if bool(self.monster_key) != bool(self.treasure_item_key):
            raise ValueError(
                "monster_key and treasure_item_key must both be set or both be empty"
            )
        if (
            isinstance(self.treasure_rate, bool)
            or not isinstance(self.treasure_rate, int)
            or not 0 <= self.treasure_rate <= TREASURE_RATE_DENOMINATOR
        ):
            raise ValueError(
                f"treasure_rate must be from 0 to {TREASURE_RATE_DENOMINATOR}"
            )
        if self.treasure_rate and not self.monster_key:
            raise ValueError("positive treasure_rate requires treasure data")

    def experience(self, action_count: int) -> int:
        """Return the per-defeat reward, flooring only the final quotient."""

        if (
            isinstance(action_count, bool)
            or not isinstance(action_count, int)
            or action_count < 0
        ):
            raise ValueError("action_count must be a non-negative integer")
        level_span = max(0, self.level - self.early_appear)
        numerator = 12 * self.level * level_span * (10 + action_count)
        return numerator // (self.max_occurrence * 10)


@dataclass(frozen=True)
class ProficiencySnapshot:
    level: int
    progress: int

    @property
    def total(self) -> int:
        return self.level * 100 + self.progress


@dataclass(frozen=True)
class MemberGrowthSnapshot:
    """The values required to animate one result-panel member."""

    internal_level: int
    hp: int
    max_hp: int
    mp: int
    max_mp: int
    proficiencies: Mapping[ProficiencyKind, ProficiencySnapshot]
    ability_bonuses: AbilityBonuses = field(default_factory=AbilityBonuses)


@dataclass(frozen=True)
class BattleTreasureDrop:
    """One item successfully awarded by the last defeated enemy."""

    monster_key: str
    item_key: str

    def __post_init__(self) -> None:
        if not isinstance(self.monster_key, str) or not self.monster_key:
            raise ValueError("monster_key must be a non-empty string")
        if not isinstance(self.item_key, str) or not self.item_key:
            raise ValueError("item_key must be a non-empty string")


@dataclass(frozen=True)
class BattleGrowthResult:
    """Immutable before/after settlement data used by the result screen."""

    experience_gained: int
    gold_gained: int
    before: tuple[MemberGrowthSnapshot, ...]
    after: tuple[MemberGrowthSnapshot, ...]
    treasure_drop: BattleTreasureDrop | None = None
    ability_point_kinds: Mapping[str, frozenset[ProficiencyKind]] = field(
        default_factory=lambda: MappingProxyType({}),
    )

    @property
    def has_result_growth(self) -> bool:
        """Return whether the result has growth or ability-point awards to show."""

        return bool(self.ability_point_kinds) or any(
            old.max_hp != new.max_hp
            or old.max_mp != new.max_mp
            or old.ability_bonuses != new.ability_bonuses
            or any(
                old.proficiencies[kind].total
                != new.proficiencies[kind].total
                for kind in ProficiencyKind
            )
            for old, new in zip(self.before, self.after)
        )

    @property
    def has_level_up_growth(self) -> bool:
        """Return whether growth should trigger the level-up jingle and color."""

        return any(
            old.max_hp != new.max_hp
            or old.max_mp != new.max_mp
            or old.ability_bonuses != new.ability_bonuses
            or any(
                old.proficiencies[kind].level
                != new.proficiencies[kind].level
                for kind in ProficiencyKind
            )
            for old, new in zip(self.before, self.after)
        )


@dataclass
class _WeaponUse:
    maximum_enemy_level: int = 0
    defeated_enemy_keys: set[str] = field(default_factory=set)
    critical: bool = False
    two_handed: bool = False


@dataclass
class _SpellUse:
    maximum_enemy_level: int = 0
    total_mp: int = 0


def _snapshot(member: Member) -> MemberGrowthSnapshot:
    return MemberGrowthSnapshot(
        internal_level=member.internal_level,
        hp=member.hp,
        max_hp=member.max_hp,
        mp=member.mp,
        max_mp=member.max_mp,
        ability_bonuses=member.ability_bonuses,
        proficiencies=MappingProxyType(
            {
                kind: ProficiencySnapshot(
                    member.proficiency(kind).level,
                    member.proficiency(kind).progress,
                )
                for kind in ProficiencyKind
            }
        ),
    )


def _apply_proficiency_gain(
    member: Member, kind: ProficiencyKind, amount: int, level_limit: int | None,
) -> Ability | None:
    """Apply a battle gain and identify training available at the prior cap."""

    if amount <= 0:
        return None
    proficiency = member.proficiency(kind)
    if (
        proficiency.aptitude
        and proficiency.level == proficiency.max_level
        and proficiency.progress == 99
        and (level_limit is None or level_limit >= proficiency.max_level)
    ):
        return _PROFICIENCY_ABILITIES[kind]
    proficiency.add_progress(min(MAX_BATTLE_PROFICIENCY_GAIN, amount), level_limit=level_limit)
    return None


class BattleProgression:
    """Collect one battle's action facts and atomically settle its rewards."""

    def __init__(self, enemies: Sequence[EnemyProgressionData]) -> None:
        if not enemies or not all(
            isinstance(enemy, EnemyProgressionData) for enemy in enemies
        ):
            raise TypeError("enemies must contain EnemyProgressionData")
        self.enemies = tuple(enemies)
        self._enemy_action_counts = [0] * len(self.enemies)
        self._escaped_enemy_indexes: set[int] = set()
        self._defeated_enemy_indexes: dict[int, None] = {}
        self._weapon_uses: dict[str, dict[ProficiencyKind, _WeaponUse]] = {}
        self._spell_uses: dict[str, dict[ProficiencyKind, _SpellUse]] = {}
        self._hp_growth_participants: set[str] = set()
        self._settled = False

    def record_hp_growth_participation(self, member: Member) -> None:
        """Record an executed attack command or received damage attempt."""

        self._hp_growth_participants.add(member.definition.key)

    def register_enemy(self, enemy: EnemyProgressionData) -> int:
        """Keep a reinforcement's reward record under a new battle identity."""

        if not isinstance(enemy, EnemyProgressionData):
            raise TypeError("enemy must be EnemyProgressionData")
        if self._settled:
            raise RuntimeError("cannot register an enemy after settlement")
        index = len(self.enemies)
        self.enemies += (enemy,)
        self._enemy_action_counts.append(0)
        return index

    def record_enemy_action(self, enemy_index: int) -> None:
        """Count one actual enemy action; idle rear turns never call this."""

        self._require_enemy_index(enemy_index)
        self._enemy_action_counts[enemy_index] += 1

    def record_enemy_escape(self, enemy_index: int) -> None:
        """Exclude one escaped enemy from EXP and Gold settlement."""

        self._require_enemy_index(enemy_index)
        if enemy_index in self._defeated_enemy_indexes:
            raise ValueError("a defeated enemy cannot escape")
        self._escaped_enemy_indexes.add(enemy_index)

    def record_enemy_defeat(self, enemy_index: int) -> None:
        """Remember defeat order so only the last defeated enemy can drop."""

        self._require_enemy_index(enemy_index)
        if enemy_index in self._escaped_enemy_indexes:
            raise ValueError("an escaped enemy cannot be defeated")
        if enemy_index in self._defeated_enemy_indexes:
            return
        self._defeated_enemy_indexes[enemy_index] = None

    def record_enemy_revival(self, enemy_index: int) -> None:
        """Return the same individual to battle without duplicating its rewards."""

        self._require_enemy_index(enemy_index)
        self._defeated_enemy_indexes.pop(enemy_index, None)

    def record_simultaneous_enemy_defeats(
        self,
        enemy_indexes: Iterable[int],
    ) -> None:
        """Record one simultaneous group, preferring its smallest drop index."""

        indexes = tuple(dict.fromkeys(enemy_indexes))
        if not indexes:
            raise ValueError("enemy_indexes must contain at least one index")
        newly_defeated: list[int] = []
        for enemy_index in indexes:
            self._require_enemy_index(enemy_index)
            if enemy_index in self._escaped_enemy_indexes:
                raise ValueError("an escaped enemy cannot be defeated")
            if enemy_index not in self._defeated_enemy_indexes:
                newly_defeated.append(enemy_index)
        for enemy_index in sorted(newly_defeated, reverse=True):
            self._defeated_enemy_indexes[enemy_index] = None

    def record_weapon_action(
        self,
        member: Member,
        weapons: Iterable[Item],
        enemy_levels: Iterable[int],
        *,
        defeated_enemy_keys: Iterable[str] = (),
        critical: bool = False,
        two_handed: bool = False,
    ) -> None:
        """Keep battle-wide target levels, defeated species, and attack bonuses."""

        if isinstance(defeated_enemy_keys, str):
            raise TypeError("defeated_enemy_keys must contain monster keys")
        defeated_keys = tuple(defeated_enemy_keys)
        if not all(isinstance(key, str) and key for key in defeated_keys):
            raise ValueError("defeated_enemy_keys must contain non-empty strings")
        levels = self._enemy_levels(enemy_levels)
        if not levels:
            return
        uses = self._weapon_uses.setdefault(member.definition.key, {})
        for weapon in weapons:
            if not isinstance(weapon, Item) or not (weapon.is_weapon or weapon.is_shield):
                raise ValueError("weapons must contain weapon or shield items")
            kind = ProficiencyKind[weapon.subtype]
            usage = uses.setdefault(kind, _WeaponUse())
            usage.maximum_enemy_level = max(usage.maximum_enemy_level, max(levels))
            usage.defeated_enemy_keys.update(defeated_keys)
            usage.critical = usage.critical or critical
            usage.two_handed = usage.two_handed or two_handed

    def used_spell_kinds(self, character_key: str) -> frozenset[ProficiencyKind]:
        """Expose school usage for auto tie-breaking without mutable records."""

        return frozenset(self._spell_uses.get(character_key, ()))

    def record_spell_use(
        self,
        member: Member,
        kind: ProficiencyKind,
        enemy_levels: Iterable[int],
        *,
        mp_spent: int,
    ) -> None:
        """Accumulate paid MP and keep the highest relevant enemy level by school."""

        if not isinstance(kind, ProficiencyKind):
            raise TypeError("kind must be a ProficiencyKind")
        if kind not in (
            ProficiencyKind.MYSTIC,
            ProficiencyKind.SACRED,
            ProficiencyKind.NETHER,
        ):
            raise ValueError("kind must identify a spell school")
        if isinstance(mp_spent, bool) or not isinstance(mp_spent, int) or mp_spent < 0:
            raise ValueError("mp_spent must be a non-negative integer")
        levels = self._enemy_levels(enemy_levels)
        if not levels:
            return
        uses = self._spell_uses.setdefault(member.definition.key, {})
        usage = uses.setdefault(kind, _SpellUse())
        usage.maximum_enemy_level = max(usage.maximum_enemy_level, max(levels))
        usage.total_mp += mp_spent

    def rewards(self) -> tuple[int, int]:
        """Return total EXP and Gold without changing game state."""

        experience = sum(
            enemy.experience(action_count)
            for index, (enemy, action_count) in enumerate(
                zip(self.enemies, self._enemy_action_counts)
            )
            if index not in self._escaped_enemy_indexes
        )
        gold = sum(
            enemy.gold
            for index, enemy in enumerate(self.enemies)
            if index not in self._escaped_enemy_indexes
        )
        return experience, gold

    def settle(
        self,
        save_data: SaveData,
        members: Sequence[Member],
        *,
        ineligible_member_keys: Iterable[str] = (),
        hp_growth_ineligible_member_keys: Iterable[str] = (),
        award_rewards: bool = True,
        allow_max_hp_growth: bool = True,
        inventory_system: InventorySystem | None = None,
        monster_record_system: MonsterRecordSystem | None = None,
        proficiency_level_limit: int | None = None,
        experience_limit: int | None = None,
        character_states: Mapping[str, Member] | None = None,
    ) -> BattleGrowthResult:
        """Apply rewards once, including one HP and one eligible MP increase."""

        if self._settled:
            raise RuntimeError("battle progression has already been settled")
        if not isinstance(save_data, SaveData):
            raise TypeError("save_data must be SaveData")
        party = tuple(members)
        if not party or not all(isinstance(member, Member) for member in party):
            raise TypeError("members must contain at least one Member")
        keys = tuple(member.definition.key for member in party)
        if len(keys) != len(set(keys)):
            raise ValueError("members must not contain duplicates")
        ineligible = frozenset(ineligible_member_keys)
        if not all(isinstance(key, str) and key for key in ineligible):
            raise ValueError("ineligible_member_keys must contain strings")
        hp_growth_ineligible = frozenset(hp_growth_ineligible_member_keys)
        if not all(isinstance(key, str) and key for key in hp_growth_ineligible):
            raise ValueError(
                "hp_growth_ineligible_member_keys must contain strings"
            )
        if not isinstance(award_rewards, bool):
            raise TypeError("award_rewards must be a bool")
        if not isinstance(allow_max_hp_growth, bool):
            raise TypeError("allow_max_hp_growth must be a bool")
        for name, limit in (
            ("proficiency_level_limit", proficiency_level_limit),
            ("experience_limit", experience_limit),
        ):
            if limit is not None:
                if isinstance(limit, bool) or not isinstance(limit, int):
                    raise TypeError(f"{name} must be an integer or None")
                if limit < 0:
                    raise ValueError(f"{name} must not be negative")
        if (inventory_system is None) != (monster_record_system is None):
            raise ValueError(
                "inventory_system and monster_record_system must be supplied together"
            )
        if inventory_system is not None and not isinstance(
            inventory_system, InventorySystem
        ):
            raise TypeError("inventory_system must be an InventorySystem")
        if monster_record_system is not None and not isinstance(
            monster_record_system, MonsterRecordSystem
        ):
            raise TypeError("monster_record_system must be a MonsterRecordSystem")

        before = tuple(_snapshot(member) for member in party)
        before_by_key = dict(zip(keys, before))
        if award_rewards:
            earned_experience, gold_gained = self.rewards()
            experience_ceiling = (
                MAX_EXPERIENCE
                if experience_limit is None
                else min(MAX_EXPERIENCE, experience_limit)
            )
            experience_gained = min(
                earned_experience,
                max(0, experience_ceiling - save_data.experience),
            )
            save_data.experience += experience_gained
            save_data.gold = min(MAX_GOLD, save_data.gold + gold_gained)
            departed_members = (
                member for key, member in (character_states or {}).items()
                if key not in before_by_key and member.has_joined
            )
            overflow = earned_experience - experience_gained
            for member in (*party, *departed_members):
                if member.definition.key != FIORA_CHARACTER_KEY:
                    if member.is_dead:
                        member.experience_offset -= experience_gained
                    elif member.experience_offset < 0:
                        member.experience_offset += min(overflow, -member.experience_offset)
                member.refresh_internal_level(save_data.experience)
        else:
            experience_gained = 0
            gold_gained = 0

        eligible = {
            member.definition.key
            for member in party
            if member.definition.key not in ineligible and member.is_alive
        }
        ability_point_kinds: dict[str, frozenset[ProficiencyKind]] = {}
        for member in party:
            key = member.definition.key
            if key not in eligible:
                continue
            multiplier = member.proficiency_gain_multiplier
            trained_kinds: dict[Ability, set[ProficiencyKind]] = {}
            for kind, usage in self._weapon_uses.get(key, {}).items():
                proficiency = member.proficiency(kind)
                usage_points = (
                    1 + len(usage.defeated_enemy_keys) + int(usage.critical) + int(usage.two_handed)
                )
                level_factor = (
                    usage.maximum_enemy_level
                    + 1
                    + int(proficiency.aptitude)
                    - proficiency.level
                )
                amount = usage_points * level_factor * multiplier
                ability = _apply_proficiency_gain(member, kind, amount, proficiency_level_limit)
                if ability is not None:
                    trained_kinds.setdefault(ability, set()).add(kind)
            for kind, usage in self._spell_uses.get(key, {}).items():
                proficiency = member.proficiency(kind)
                level_factor = (
                    usage.maximum_enemy_level
                    + 1
                    + int(proficiency.aptitude)
                    - proficiency.level
                )
                amount = isqrt(usage.total_mp) * level_factor * multiplier
                ability = _apply_proficiency_gain(member, kind, amount, proficiency_level_limit)
                if ability is not None:
                    trained_kinds.setdefault(ability, set()).add(kind)
            awarded_kinds: set[ProficiencyKind] = set()
            for ability, kinds in trained_kinds.items():
                if member.add_battle_ability_points(ability, multiplier):
                    awarded_kinds.update(kinds)
            if awarded_kinds:
                ability_point_kinds[key] = frozenset(awarded_kinds)

        ordered = sorted(
            enumerate(party),
            key=lambda entry: (entry[1].internal_level, entry[0]),
        )
        spell_users = set(self._spell_uses)
        mp_growth_key: str | None = None
        for _index, member in ordered:
            key = member.definition.key
            if (
                key in eligible
                and key in spell_users
                and member.calculated_max_mp() > member.max_mp
            ):
                old_maximum_spell_level = max(
                    before_by_key[key].proficiencies[kind].level
                    for kind in (
                        ProficiencyKind.MYSTIC,
                        ProficiencyKind.SACRED,
                        ProficiencyKind.NETHER,
                    )
                )
                member.apply_max_mp_growth(
                    maximum_spell_level_increased=(
                        member.maximum_spell_level() > old_maximum_spell_level
                    )
                )
                mp_growth_key = key
                break

        for _index, member in ordered:
            key = member.definition.key
            if (
                allow_max_hp_growth
                and key in eligible
                and key in self._hp_growth_participants
                and key not in hp_growth_ineligible
                and key != mp_growth_key
                and member.calculated_max_hp() > member.max_hp
            ):
                member.apply_max_hp_growth()
                break

        treasure_drop = (
            self._settle_treasure(inventory_system, party)
            if award_rewards
            else None
        )
        if treasure_drop is not None:
            assert monster_record_system is not None
            monster_record_system.record_treasure_acquired(
                treasure_drop.monster_key
            )

        self._settled = True
        return BattleGrowthResult(
            experience_gained,
            gold_gained,
            before,
            tuple(_snapshot(member) for member in party),
            treasure_drop,
            ability_point_kinds=MappingProxyType(ability_point_kinds),
        )

    def settle_escape(
        self,
        save_data: SaveData,
        members: Sequence[Member],
        *,
        proficiency_level_limit: int | None = None,
    ) -> BattleGrowthResult:
        """Settle proficiencies and max MP after escape, never HP or rewards."""

        return self.settle(
            save_data,
            members,
            award_rewards=False,
            allow_max_hp_growth=False,
            proficiency_level_limit=proficiency_level_limit,
        )

    def _settle_treasure(
        self,
        inventory_system: InventorySystem | None,
        members: Sequence[Member],
    ) -> BattleTreasureDrop | None:
        last_defeated_enemy_index = next(reversed(self._defeated_enemy_indexes), None)
        if inventory_system is None or last_defeated_enemy_index is None:
            return None
        enemy = self.enemies[last_defeated_enemy_index]
        if enemy.treasure_rate == 0:
            return None
        if random.randrange(TREASURE_RATE_DENOMINATOR) >= enemy.treasure_rate:
            return None
        if not inventory_system.add(
            enemy.treasure_item_key,
            members=members,
        ):
            return None
        return BattleTreasureDrop(enemy.monster_key, enemy.treasure_item_key)

    def _require_enemy_index(self, enemy_index: int) -> None:
        if (
            isinstance(enemy_index, bool)
            or not isinstance(enemy_index, int)
            or not 0 <= enemy_index < len(self.enemies)
        ):
            raise ValueError("enemy_index must identify an encountered enemy")

    @staticmethod
    def _enemy_levels(values: Iterable[int]) -> tuple[int, ...]:
        try:
            levels = tuple(values)
        except TypeError as error:
            raise TypeError("enemy_levels must be iterable") from error
        if any(
            isinstance(level, bool) or not isinstance(level, int) or level < 0
            for level in levels
        ):
            raise ValueError("enemy_levels must contain non-negative integers")
        return levels


__all__ = [
    "BattleGrowthResult",
    "BattleProgression",
    "BattleTreasureDrop",
    "EnemyProgressionData",
    "MemberGrowthSnapshot",
    "ProficiencySnapshot",
    "TREASURE_RATE_DENOMINATOR",
]
