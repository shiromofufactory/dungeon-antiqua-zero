"""Shared rules for turning one ore into one item at the blacksmith."""

from __future__ import annotations

from collections.abc import Iterable

if __package__ == "systems":
    from event_flags import GOLD_ORE_FORGED
    from item import Item
    from member import Member
    from state import SaveData
else:
    from ..event_flags import GOLD_ORE_FORGED
    from ..item import Item
    from ..member import Member
    from ..state import SaveData

from .inventory import InventorySystem


_GOLD_ORE_KEY = "GOLD ORE"
_RECIPES = {
    "RED ORE": ("FIRE SPEAR", "FLAME RING"),
    "WHITE ORE": ("ICE SPEAR", "FROSTY CHAIN"),
    "BLACK ORE": ("SOUL SLAYER", "CHIZAKURA!"),
    _GOLD_ORE_KEY: (
        "EXCALIBUR", "MISTILTEINN", "MURASAME!", "RHONGOMYNIAD", "MJOLNIR",
        "LABRYS", "SHURIKENS", "ASCLEPIUS", "WAND of WIZARD",
    ),
}


class BlacksmithSystem:
    def __init__(
        self, inventory: InventorySystem, save_data: SaveData, members: Iterable[Member],
    ) -> None:
        self.inventory = inventory
        self.save_data = save_data
        self.members = tuple(members)
        self._items = {item.key: item for item in inventory.catalog_items}

    def available_ores(self) -> tuple[Item, ...]:
        return tuple(
            self._items[key]
            for key in _RECIPES
            if self.inventory.quantities.get(key, 0) and self._available_product_keys(key)
        )

    def products_for(self, ore_key: str) -> tuple[Item, ...]:
        return tuple(self._items[key] for key in self._available_product_keys(ore_key))

    def _available_product_keys(self, ore_key: str) -> tuple[str, ...]:
        product_keys = _RECIPES.get(ore_key, ())
        if ore_key == _GOLD_ORE_KEY:
            return product_keys
        return tuple(
            key for key in product_keys if key not in self.save_data.forged_item_keys
        )

    def forge(self, ore_key: str, product_key: str) -> bool:
        """Consume one ore and record the product after adding it to inventory."""

        if product_key not in self._available_product_keys(ore_key):
            return False
        if not self.inventory.quantities.get(ore_key, 0):
            return False
        if not self.inventory.add(product_key, members=self.members):
            return False
        self.inventory.remove(ore_key)
        self.save_data.forged_item_keys.add(product_key)
        if ore_key == _GOLD_ORE_KEY:
            self.save_data.event_flags.add(GOLD_ORE_FORGED)
        return True
