"""Fixed shop master data independent of scenes and Pyxel."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from typing import cast

if __package__ == "":
    from item import Item
    from localization import Localizer
else:
    from .item import Item
    from .localization import Localizer


BLACKSMITH_SHOP_KEY = "EISENTAL_BLACKSMITH"


class ShopDataError(ValueError):
    """Raised when one shop record cannot be resolved safely."""


@dataclass(frozen=True)
class Shop:
    """One shop and its immutable, data-authored product list."""

    key: str
    items: tuple[Item, ...]
    note: str = ""
    name_ja: str = ""
    name_en: str = ""
    personality: int = field(kw_only=True)

    def name_for(self, localizer: Localizer) -> str:
        """Return the raw localized name for insertion into a text template."""
        names = {"name_ja": self.name_ja, "name_en": self.name_en}
        return cast(str, localizer.value(names, "name", ""))

    def buyable_items(self, forged_item_keys: Collection[str]) -> tuple[Item, ...]:
        if self.key == BLACKSMITH_SHOP_KEY:
            return tuple(item for item in self.items if item.key in forged_item_keys)
        return self.items

    @classmethod
    def from_record(
        cls,
        record: Mapping[str, object],
        items: Mapping[str, Item],
    ) -> Shop:
        if not isinstance(record, Mapping):
            raise ShopDataError("shop must be an object")
        if not isinstance(items, Mapping) or not all(
            isinstance(key, str) and isinstance(item, Item) and key == item.key
            for key, item in items.items()
        ):
            raise TypeError("items must map each string key to its matching Item")

        key = record.get("shop_key")
        if not isinstance(key, str) or not key:
            raise ShopDataError("shop.shop_key must be a non-empty string")
        item_keys = record.get("items")
        if not isinstance(item_keys, list) or not all(
            isinstance(item_key, str) and item_key for item_key in item_keys
        ):
            raise ShopDataError("shop.items must be an array of non-empty strings")
        if len(set(item_keys)) != len(item_keys):
            raise ShopDataError(f"shop.items contains duplicates: {key}")
        try:
            products = tuple(items[item_key] for item_key in item_keys)
        except KeyError as error:
            raise ShopDataError(
                f"shop item is not defined: {error.args[0]!r}"
            ) from error
        note = record.get("note", "")
        if not isinstance(note, str):
            raise ShopDataError("shop.note must be a string")
        personality = record.get("personality")
        if (
            isinstance(personality, bool)
            or not isinstance(personality, int)
            or personality < 1
        ):
            raise ShopDataError("shop.personality must be a positive integer")
        names: dict[str, str] = {}
        for field in ("name_ja", "name_en"):
            value = record.get(field, "")
            if not isinstance(value, str):
                raise ShopDataError(f"shop.{field} must be a string")
            names[field] = value
        return cls(key=key, items=products, note=note, personality=personality, **names)


__all__ = ["BLACKSMITH_SHOP_KEY", "Shop", "ShopDataError"]
