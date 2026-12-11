from __future__ import annotations

import unittest

from app.event_flags import GOLD_ORE_FORGED
from app.item import Item
from app.member import EquipmentSlot
from app.shop import BLACKSMITH_SHOP_KEY, Shop
from app.state import SaveData
from app.systems import MAX_GOLD, InventorySystem, ShopSystem
from app.systems.blacksmith import BlacksmithSystem
from tests.test_inventory import member


def make_item(key: str, *, price: int, equip_type: str = "ITEM") -> Item:
    return Item.from_record(
        {
            "name_en": key,
            "name_ja": key,
            "type1": equip_type,
            "type2": "ITEM" if equip_type == "ITEM" else "KNIFE",
            "price": price,
            "atk": 0,
            "hit": 0,
            "dfc": 0,
            "eva": 0,
            "rst": 0,
            "tolerance": "",
        }
    )


class ShopSystemTest(unittest.TestCase):
    def setUp(self) -> None:
        self.potion = make_item("POTION", price=50)
        self.dagger = make_item("DAGGER", price=101, equip_type="RIGHT")
        self.rare = make_item("RARE", price=201, equip_type="RIGHT")
        self.protected = make_item("PROTECTED", price=0)
        self.items = {
            item.key: item
            for item in (self.potion, self.dagger, self.rare, self.protected)
        }
        self.shop = Shop("TEST", (self.potion, self.dagger), personality=1)
        self.party = (member(),)
        self.inventory = InventorySystem(
            self.items,
            {self.rare.key: 2, self.protected.key: 1},
        )
        self.save_data = SaveData(gold=1_000)
        self.system = ShopSystem(
            shops=(self.shop,),
            inventory=self.inventory,
            party=self.party,
            save_data=self.save_data,
        )

    def test_buys_multiple_items_atomically(self) -> None:
        self.assertEqual(self.system.max_buy_quantity(self.shop, self.potion), 20)

        self.assertTrue(self.system.buy(self.shop, self.potion, 5))

        self.assertEqual(self.inventory.quantity(self.potion), 5)
        self.assertEqual(self.save_data.gold, 750)
        self.assertFalse(self.system.buy(self.shop, self.potion, 16))
        self.assertEqual(self.inventory.quantity(self.potion), 5)
        self.assertEqual(self.save_data.gold, 750)

    def test_blacksmith_only_sells_forged_registered_goods(self) -> None:
        ore = make_item("RED ORE", price=0)
        spear = make_item("FIRE SPEAR", price=150, equip_type="RIGHT")
        ring = make_item("FLAME RING", price=100, equip_type="ARM")
        items = {item.key: item for item in (ore, spear, ring)}
        inventory = InventorySystem(items, {ore.key: 3, spear.key: 1})
        shop = Shop(BLACKSMITH_SHOP_KEY, (spear,), personality=2)
        system = ShopSystem(
            shops=(shop,), inventory=inventory, party=self.party, save_data=self.save_data,
        )
        blacksmith = BlacksmithSystem(inventory, self.save_data, self.party)

        self.assertEqual(system.buyable_items(shop), ())
        self.assertEqual(system.max_buy_quantity(shop, spear), 0)
        self.assertFalse(system.buy(shop, spear, 1))
        self.assertEqual(self.save_data.gold, 1_000)
        self.assertTrue(blacksmith.forge(ore.key, ring.key))
        self.assertEqual(system.buyable_items(shop), ())
        self.assertTrue(inventory.remove(ring))
        self.assertFalse(blacksmith.forge(ore.key, ring.key))
        self.assertEqual(inventory.quantity(ore), 2)
        self.assertEqual(inventory.quantity(ring), 0)
        self.assertEqual(blacksmith.products_for(ore.key), (spear,))

        self.assertTrue(blacksmith.forge(ore.key, spear.key))
        self.assertEqual(inventory.quantity(ore), 1)
        self.assertEqual(blacksmith.available_ores(), ())
        self.assertEqual(inventory.quantity(spear), 2)
        self.assertEqual(self.save_data.forged_item_keys, {ring.key, spear.key})
        self.assertNotIn(GOLD_ORE_FORGED, self.save_data.event_flags)
        self.assertTrue(inventory.remove(spear, 2))
        self.assertEqual(system.buyable_items(shop), (spear,))
        self.assertTrue(system.buy(shop, spear, 1))

    def test_gold_ore_sets_progress_flag_only_after_successful_forging(self) -> None:
        ore = make_item("GOLD ORE", price=0)
        sword = make_item("EXCALIBUR", price=150, equip_type="RIGHT")
        inventory = InventorySystem(
            {ore.key: ore, sword.key: sword}, {ore.key: 2, sword.key: 8},
        )
        equipped = member(initial={EquipmentSlot.RIGHT: sword})
        blacksmith = BlacksmithSystem(inventory, self.save_data, (equipped,))

        self.assertFalse(blacksmith.forge(ore.key, sword.key))
        self.assertEqual(inventory.quantity(ore), 2)
        self.assertEqual(inventory.quantity(sword), 8)
        self.assertEqual(self.save_data.forged_item_keys, set())
        self.assertNotIn(GOLD_ORE_FORGED, self.save_data.event_flags)

        self.assertTrue(inventory.remove(sword))
        self.assertTrue(blacksmith.forge(ore.key, sword.key))
        self.assertEqual(inventory.quantity(ore), 1)
        self.assertEqual(inventory.quantity(sword), 8)
        self.assertEqual(self.save_data.forged_item_keys, {sword.key})
        self.assertIn(GOLD_ORE_FORGED, self.save_data.event_flags)

    def test_gold_ore_can_forge_previously_forged_products(self) -> None:
        ore = make_item("GOLD ORE", price=0)
        products = tuple(
            make_item(key, price=150, equip_type="RIGHT")
            for key in (
                "EXCALIBUR", "MISTILTEINN", "MURASAME!", "RHONGOMYNIAD", "MJOLNIR",
                "LABRYS", "SHURIKENS", "ASCLEPIUS", "WAND of WIZARD",
            )
        )
        sword = products[0]
        inventory = InventorySystem(
            {item.key: item for item in (ore, *products)}, {ore.key: 2, sword.key: 1},
        )
        self.save_data.forged_item_keys.update(item.key for item in products)
        blacksmith = BlacksmithSystem(inventory, self.save_data, self.party)

        self.assertEqual(blacksmith.available_ores(), (ore,))
        self.assertEqual(blacksmith.products_for(ore.key), products)
        self.assertTrue(blacksmith.forge(ore.key, sword.key))
        self.assertEqual(inventory.quantity(ore), 1)
        self.assertEqual(blacksmith.available_ores(), (ore,))
        self.assertIn(sword, blacksmith.products_for(ore.key))
        self.assertTrue(blacksmith.forge(ore.key, sword.key))
        self.assertEqual(inventory.quantity(ore), 0)
        self.assertEqual(blacksmith.available_ores(), ())
        self.assertFalse(blacksmith.forge(ore.key, sword.key))
        self.assertEqual(inventory.quantity(sword), 3)
        self.assertEqual(self.save_data.forged_item_keys, {item.key for item in products})

    def test_equipped_item_reduces_purchase_capacity(self) -> None:
        equipped_party = (member(initial={EquipmentSlot.RIGHT: self.dagger}),)
        inventory = InventorySystem(self.items, {self.dagger.key: 7})
        system = ShopSystem(
            shops=(self.shop,),
            inventory=inventory,
            party=equipped_party,
            save_data=SaveData(gold=MAX_GOLD),
        )

        self.assertEqual(system.max_buy_quantity(self.shop, self.dagger), 1)
        self.assertTrue(system.buy(self.shop, self.dagger, 1))
        self.assertEqual(inventory.total_quantity(self.dagger, equipped_party), 9)
        self.assertFalse(system.buy(self.shop, self.dagger, 1))

    def test_sells_at_half_price_and_caps_gold_without_blocking_sale(self) -> None:
        self.assertEqual(self.system.sale_unit_price(self.rare), 100)
        self.assertEqual(self.system.max_sell_quantity(self.rare), 2)

        self.assertTrue(self.system.sell(self.rare, 2))

        self.assertEqual(self.inventory.quantity(self.rare), 0)
        self.assertEqual(self.save_data.gold, 1_200)

        capped_inventory = InventorySystem(self.items, {self.rare.key: 2})
        capped = ShopSystem(
            shops=(self.shop,),
            inventory=capped_inventory,
            party=self.party,
            save_data=SaveData(gold=MAX_GOLD - 50),
        )
        self.assertEqual(capped.max_sell_quantity(self.rare), 2)
        self.assertTrue(capped.sell(self.rare, 1))
        self.assertEqual(capped.save_data.gold, MAX_GOLD)
        self.assertEqual(capped.inventory.quantity(self.rare), 1)

    def test_price_zero_is_unsellable(self) -> None:
        self.assertFalse(self.system.can_sell(self.protected))
        self.assertEqual(self.system.max_sell_quantity(self.protected), 0)

    def test_sale_never_changes_fixed_shop_products(self) -> None:
        self.assertTrue(self.system.sell(self.rare, 1))
        self.assertEqual([item.key for item in self.shop.items], ["POTION", "DAGGER"])


if __name__ == "__main__":
    unittest.main()
