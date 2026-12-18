"""Random encounter progress, formation, and dungeon-defeat return rules."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
import random

if __package__ == "systems":
    from battle_layout import monster_layout
    from field import FieldPosition
    from input import Direction
    from member import BATTLE_PARTY_MEMBER_COUNT
    from monster import MonsterDefinition, MonsterSpecialAction, MonsterTribe
    from resistance import ResistanceType
    from state import SaveData
    from resources.maps import CompiledMap, MapRandomEncounter, MapResourceError, MapResources
else:
    from ..battle_layout import monster_layout
    from ..field import FieldPosition
    from ..input import Direction
    from ..member import BATTLE_PARTY_MEMBER_COUNT
    from ..monster import MonsterDefinition, MonsterSpecialAction, MonsterTribe
    from ..resistance import ResistanceType
    from ..state import SaveData
    from ..resources.maps import CompiledMap, MapRandomEncounter, MapResourceError, MapResources


ENCOUNTER_STEP_MIN = 1
ENCOUNTER_STEP_MAX = 4
ENCOUNTER_THRESHOLD = 120
LOW_DANGER_MAX_ENCOUNTER_MONSTERS = 4
MAX_ENCOUNTER_MONSTERS = 5
MAX_FORMATION_REROLLS = 10
UNDEAD_GOBLIN_TRIBES = frozenset(
    (MonsterTribe.UNDEAD, MonsterTribe.GOBLIN)
)
HUMAN_MAGE_TRIBES = frozenset((MonsterTribe.HUMAN, MonsterTribe.MAGE))
_TRIBE_PLACEMENT_PRIORITY = {
    MonsterTribe.DEMON: 1,
    MonsterTribe.ANIMATED: 1,
    MonsterTribe.HUMAN: 2,
    MonsterTribe.MAGE: 2,
    MonsterTribe.DRAGON: 3,
    MonsterTribe.ANIMAL: 4,
    MonsterTribe.UNDEAD: 4,
    MonsterTribe.GOBLIN: 4,
    MonsterTribe.GIANT: 4,
}


class EncounterGenerationError(RuntimeError):
    """Raised when encounters are disabled or the first group has no candidate."""


@dataclass(frozen=True)
class EncounterAdvance:
    """Result of advancing the persisted encounter gauge by one step."""

    count: int
    triggered: bool
    half_point: bool = False


@dataclass(frozen=True)
class DungeonExitReturn:
    """A safe cell immediately inside the selected dungeon exit."""

    position: FieldPosition
    facing: Direction
    map_id: str


@dataclass(frozen=True)
class EncounterFormation:
    """Ordered monster keys produced for one random battle."""

    monster_keys: tuple[str, ...]
    split_pair: bool = False


class EncounterSystem:
    """Apply DA1's random step increment with ZERO's fixed threshold."""

    def __init__(self, *, random_source: random.Random | None = None) -> None:
        self._random = random_source or random.Random()

    def advance(
        self,
        count: int,
        *,
        threshold: int = ENCOUNTER_THRESHOLD,
        lure_count: int = 0,
        half_point: bool = False,
    ) -> EncounterAdvance:
        """Advance one completed dungeon step and reset when battle starts."""

        if isinstance(count, bool) or not isinstance(count, int):
            raise TypeError("encounter count must be an integer")
        if count < 0:
            raise ValueError("encounter count must not be negative")
        if isinstance(threshold, bool) or not isinstance(threshold, int):
            raise TypeError("encounter threshold must be an integer")
        if threshold <= 0:
            raise ValueError("encounter threshold must be positive")
        if isinstance(lure_count, bool) or not isinstance(lure_count, int):
            raise TypeError("lure count must be an integer")
        if lure_count < 0:
            raise ValueError("lure count must not be negative")
        if not isinstance(half_point, bool):
            raise TypeError("half point must be a boolean")

        base_increment = self._random.randint(ENCOUNTER_STEP_MIN, ENCOUNTER_STEP_MAX)
        # Keep the exact 50% bonus for odd rolls by carrying half a point.
        increment, remainder = divmod(base_increment * (2 + lure_count) + half_point, 2)
        advanced = count + increment
        if advanced >= threshold:
            return EncounterAdvance(count=0, triggered=True)
        return EncounterAdvance(count=advanced, triggered=False, half_point=bool(remainder))

    @staticmethod
    def dynamic_monster_level(save_data: SaveData) -> int:
        """Resolve the dynamic map level from the current playthrough."""

        return save_data.monster_level

    @staticmethod
    def set_debug_monster_level(save_data: SaveData, level: int) -> None:
        """Update the persisted dynamic encounter level through the debug menu."""

        if isinstance(level, bool) or not isinstance(level, int):
            raise TypeError("debug monster level must be an integer")
        if not 2 <= level <= 9:
            raise ValueError("debug monster level must be from 2 to 9")
        save_data.monster_level = level

    def generate_formation(
        self,
        monsters: tuple[MonsterDefinition, ...],
        settings: MapRandomEncounter,
        *,
        monster_level: int,
        living_member_count: int,
    ) -> EncounterFormation:
        """Build a random formation, rerolling for the living battle party size."""

        if not isinstance(settings, MapRandomEncounter):
            raise TypeError("encounter settings must be a MapRandomEncounter")
        if not settings.enabled:
            raise EncounterGenerationError("random encounters are disabled")
        if not monsters or not all(
            isinstance(monster, MonsterDefinition) for monster in monsters
        ):
            raise TypeError("monsters must contain MonsterDefinition values")
        if (
            isinstance(monster_level, bool)
            or not isinstance(monster_level, int)
            or not 1 <= monster_level <= 9
        ):
            raise ValueError("monster level must be from 1 to 9")
        if (
            isinstance(living_member_count, bool)
            or not isinstance(living_member_count, int)
            or not 0 <= living_member_count <= BATTLE_PARTY_MEMBER_COUNT
        ):
            raise ValueError("living member count must be from 0 to 5")

        for attempt in range(MAX_FORMATION_REROLLS + 1):
            placed = self._generate_candidate_formation(
                monsters, settings, monster_level=monster_level,
            )
            if not living_member_count or attempt == MAX_FORMATION_REROLLS:
                break

            # Count half-units using the original, unmodified occurrence limits.
            weight_twice = sum(
                4 if monster.max_occurrence == 1 else
                3 if monster.max_occurrence == 2 else 2
                for monster in placed
            )
            difference = abs(weight_twice - 2 * living_member_count)
            reroll_quarters = min(4, max(0, difference - 4))
            if not reroll_quarters or self._random.randrange(4) >= reroll_quarters:
                break
        split_pair = (
            len(placed) == 2
            and _TRIBE_PLACEMENT_PRIORITY[placed[0].tribe] == _TRIBE_PLACEMENT_PRIORITY[placed[1].tribe]
            and placed[0].max_mp > 0 and placed[1].max_mp == 0
        )
        return EncounterFormation(tuple(monster.key for monster in placed), split_pair=split_pair)

    def _generate_candidate_formation(
        self,
        monsters: tuple[MonsterDefinition, ...],
        settings: MapRandomEncounter,
        *,
        monster_level: int,
    ) -> tuple[MonsterDefinition, ...]:
        """Build one complete candidate from the original map level."""

        selected_monsters: list[MonsterDefinition] = []
        selected_keys: set[str] = set()
        excluded_tribes: set[MonsterTribe] = set()
        current_level = monster_level
        maximum_monsters = (
            MAX_ENCOUNTER_MONSTERS
            if settings.danger == "high"
            else LOW_DANGER_MAX_ENCOUNTER_MONSTERS
        )
        while True:
            weighted_pool = tuple(
                (monster, weight)
                for monster, weight in self._weighted_pool(
                    monsters,
                    settings,
                    current_level,
                    excluded_tribes=frozenset(excluded_tribes),
                )
                if monster.key not in selected_keys
            )
            if not weighted_pool:
                if not selected_monsters:
                    raise EncounterGenerationError(
                        "random encounter settings have no eligible monsters"
                    )
                break

            selected = self._weighted_choice(weighted_pool)
            maximum = selected.max_occurrence
            if settings.danger == "low" or selected.level > current_level:
                maximum = (maximum + 1) // 2
            occurrence = self._random.randint(1, maximum)
            if len(selected_monsters) + occurrence > maximum_monsters:
                break

            selected_monsters.extend((selected,) * occurrence)
            selected_keys.add(selected.key)
            if (
                selected.tribe in UNDEAD_GOBLIN_TRIBES
                or selected.tribe is MonsterTribe.DRAGON
            ):
                excluded_tribes.update(HUMAN_MAGE_TRIBES)
            elif selected.tribe in HUMAN_MAGE_TRIBES:
                excluded_tribes.update(UNDEAD_GOBLIN_TRIBES)
                excluded_tribes.add(MonsterTribe.DRAGON)

            remaining = maximum_monsters - len(selected_monsters)
            if remaining < self._random.randint(1, maximum_monsters):
                break
            if self._random.randrange(2) == 0:
                current_level = max(1, current_level - 1)

        selected_monsters.sort(key=lambda monster: (
            _TRIBE_PLACEMENT_PRIORITY[monster.tribe], monster.max_mp == 0,
        ))
        indexes_by_group: dict[tuple[MonsterTribe, bool], list[int]] = {}
        for index, monster in enumerate(selected_monsters):
            # Goblins and animals share placement indexes so goblins can take the earlier ones.
            group = (
                MonsterTribe.GOBLIN
                if monster.tribe is MonsterTribe.ANIMAL
                else monster.tribe
            )
            indexes_by_group.setdefault((group, monster.max_mp == 0), []).append(index)
        for indexes in indexes_by_group.values():
            group_monsters = sorted(
                (selected_monsters[index] for index in indexes),
                key=lambda monster: (monster.tribe is MonsterTribe.GOBLIN, monster.level),
                reverse=True,
            )
            for index, monster in zip(indexes, group_monsters):
                selected_monsters[index] = monster

        placed_indexes = monster_layout(selected_monsters).monster_indexes
        if not placed_indexes:
            raise EncounterGenerationError("no enemy image fits the battle screen")
        return tuple(selected_monsters[index] for index in placed_indexes)

    def _weighted_pool(
        self,
        monsters: tuple[MonsterDefinition, ...],
        settings: MapRandomEncounter,
        monster_level: int,
        *,
        excluded_tribes: frozenset[MonsterTribe] = frozenset(),
    ) -> tuple[tuple[MonsterDefinition, int], ...]:
        pool: list[tuple[MonsterDefinition, int]] = []
        included_keys: set[str] = set()
        for monster in monsters:
            if monster.is_boss:
                continue
            level_matches = monster.level == monster_level
            early_matches = (
                settings.danger == "high"
                and monster.level == monster_level + 1
                and monster.early_appear
            )
            if not (level_matches or early_matches):
                continue
            if monster.key in included_keys:
                continue
            if monster.tribe in excluded_tribes:
                continue
            if not settings.allow_demons and monster.tribe is MonsterTribe.DEMON:
                continue
            if not settings.allow_humans and monster.tribe in (
                MonsterTribe.HUMAN,
                MonsterTribe.MAGE,
            ):
                continue
            if not settings.allow_giants and monster.tribe is MonsterTribe.GIANT:
                continue
            if not settings.allow_large_animals and monster.is_large_animal:
                continue

            has_fire_weakness = ResistanceType.FIRE in monster.weaknesses
            has_freeze_weakness = ResistanceType.FREEZE in monster.weaknesses
            if settings.polarity == "yang" and (
                has_fire_weakness or ResistanceType.FREEZE in monster.resistances
            ):
                continue
            if settings.polarity == "yin" and (
                has_freeze_weakness
                or ResistanceType.FIRE in monster.resistances
                or MonsterSpecialAction.FIRE_BREATH in monster.special_actions
            ):
                continue
            weight = (
                1
                if settings.polarity == "neutral"
                and (has_fire_weakness or has_freeze_weakness)
                else 2
            )
            pool.append((monster, weight))
            included_keys.add(monster.key)
        return tuple(pool)

    def _weighted_choice(
        self,
        pool: tuple[tuple[MonsterDefinition, int], ...],
    ) -> MonsterDefinition:
        target = self._random.randrange(sum(weight for _monster, weight in pool))
        for monster, weight in pool:
            if target < weight:
                return monster
            target -= weight
        raise AssertionError("weighted monster pool selection fell through")

    @staticmethod
    def defeat_return(
        map_data: CompiledMap,
        origin: FieldPosition,
        *,
        map_resources: MapResources,
        event_flags: Collection[str] = (),
    ) -> DungeonExitReturn | None:
        """Return to the dungeon's parent map, beside an exit to the outside."""

        if not isinstance(map_data, CompiledMap):
            raise TypeError("defeat return requires a CompiledMap")
        if not isinstance(origin, FieldPosition):
            raise TypeError("defeat return origin must be a FieldPosition")
        if map_data.area_parent_id is not None:
            try:
                map_data = map_resources.map(map_data.area_parent_id)
            except MapResourceError:
                return None
        exits = []
        for site in map_data.sites:
            if site.destination.map_id == map_data.map_id:
                continue
            try:
                destination_map = map_resources.map(site.destination.map_id)
            except MapResourceError:
                continue
            if destination_map.profile != "dungeon":
                exits.append(site)
        exit_cells = {
            (cell.x, cell.y)
            for site in map_data.sites
            for cell in site.entrance_cells
        }
        candidates: list[tuple[int, int, str, int, int, int, DungeonExitReturn]] = []
        for site in exits:
            for exit_cell in site.entrance_cells:
                exit_distance = abs(exit_cell.x - origin.x) + abs(
                    exit_cell.y - origin.y
                )
                for direction_index, direction in enumerate(Direction):
                    landing = FieldPosition(
                        exit_cell.x - direction.dx,
                        exit_cell.y - direction.dy,
                    )
                    if (landing.x, landing.y) in exit_cells or map_data.is_blocked(
                        landing.x, landing.y, event_flags=event_flags
                    ):
                        continue
                    landing_distance = abs(landing.x - origin.x) + abs(
                        landing.y - origin.y
                    )
                    candidates.append(
                        (
                            exit_distance,
                            landing_distance,
                            site.id,
                            exit_cell.y,
                            exit_cell.x,
                            direction_index,
                            DungeonExitReturn(landing, direction, map_data.map_id),
                        )
                    )
        if not candidates:
            return None
        return min(candidates, key=lambda candidate: candidate[:-1])[-1]


__all__ = [
    "DungeonExitReturn",
    "ENCOUNTER_STEP_MAX",
    "ENCOUNTER_STEP_MIN",
    "ENCOUNTER_THRESHOLD",
    "EncounterAdvance",
    "EncounterFormation",
    "EncounterGenerationError",
    "EncounterSystem",
    "LOW_DANGER_MAX_ENCOUNTER_MONSTERS",
    "MAX_ENCOUNTER_MONSTERS",
]
