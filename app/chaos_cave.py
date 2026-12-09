"""Random encounters and rewards for the Cave of Chaos."""

from enum import Enum, auto
from random import Random

if __package__:
    from .item import Item
    from .resources.maps import MapRandomEncounter, MapTreasureContents
else:
    from item import Item
    from resources.maps import MapRandomEncounter, MapTreasureContents


MANTLE_KEY = "EAN SI MANTLE"
ADVENTURERS = ("Necromancer", "Dark Witch", "High Priest", "Master Ninja", "Master Samurai", "Berserker")
_TREASURES = {
    7: ("FALCON DAGGER", "DRAGON HEWER", "HANZO KUNAI", "BLESSED SHIELD", "LILITH’S CIRCLET",
        "GRUDGE HELM", "GIANT GLOVES", "PRO-MAGIC CAP", "DIVINE TEAR", (500, 5000)),
    8: ("GOLD HAIRPIN", "FORTRESS PLATE", "BRAGI’S HELM", "DEATH RING", "PEACE RING",
        "TYRFING", "ROBE of ANGELS", "GALE BANGLE", "DIVINE TEAR", (1000, 10000)),
    9: ("GOLD ORE", "GOLD ORE", "AEGIS", "EAN SI MEAT", "MIRACLE RING", "POTION", "MAGNIFIER",
        "FRUIT of STR", "FRUIT of AGI", "FRUIT of MAG"),
}


class ChaosCaveOutcome(Enum):
    BATTLE = auto()
    TREASURE = auto()
    NPC = auto()


class ChaosCaveNpc(Enum):
    MANTLE_MERCHANT = "mantle_offer"
    EQUIPMENT_BUYER = "equipment_offer"
    ADVENTURERS = "adventurers"
    GHOST = "ghost"


def roll_outcome(random_source: Random) -> ChaosCaveOutcome:
    roll = random_source.randrange(100)
    if roll < 72:
        return ChaosCaveOutcome.BATTLE
    if roll < 92:
        return ChaosCaveOutcome.TREASURE
    return ChaosCaveOutcome.NPC


def encounter_settings(level: int, *, escape_disabled: bool = False) -> MapRandomEncounter:
    return MapRandomEncounter(
        monster_level=level, danger="high", polarity="neutral",
        allow_demons=True, allow_humans=True, allow_giants=True, allow_large_animals=True,
        escape_disabled=escape_disabled,
    )


def treasure_item_keys(level: int) -> set[str]:
    return {reward for reward in _TREASURES[level] if isinstance(reward, str)}


def roll_treasure(level: int, random_source: Random) -> MapTreasureContents:
    reward = random_source.choice(_TREASURES[level])
    if isinstance(reward, str):
        return MapTreasureContents(type="item", item_key=reward)
    return MapTreasureContents(type="gold", amount=random_source.randint(*reward))


def roll_adventurers(random_source: Random) -> tuple[str, ...]:
    indexes = sorted(random_source.randrange(len(ADVENTURERS)) for _ in range(random_source.randint(4, 5)))
    return tuple(ADVENTURERS[index] for index in indexes)


def mantle_price(item: Item, random_source: Random) -> int:
    return random_source.randint(item.price * 2, item.price * 3)


def equipment_offers(items: tuple[Item, ...], random_source: Random) -> tuple[tuple[Item, int], ...]:
    eligible = [item for item in items if item.is_equipment and item.price > 0]
    return tuple(
        (item, random_source.randint((item.price * 8 + 9) // 10, item.price * 16 // 10))
        for item in random_source.sample(eligible, min(3, len(eligible)))
    )
