from __future__ import annotations

import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from tests.game_data_fixtures import FIXTURE_DIR, load_fixture_records
from tests.ui_test_support import (
    load_test_items,
    load_test_party,
    load_test_shops,
    load_test_skills,
    load_test_spells,
)
from ui import DEFAULT_TEXT_COLOR
from ui.shop_party import (
    SHOP_PARTY_FACE_FIRST_X,
    SHOP_PARTY_ICON_Y,
    SHOP_PARTY_WINDOW_GRID,
    ShopEquipmentMarker,
    ShopPartyPanel,
    WeaponLevelMarker,
)
from ui.tagged_text import ICON_BANK, ICON_COLKEY, ICON_SIZE, TEXT_ICONS
from ui.text_format import pad
from ui.shop import (
    QUANTITY_ARROW_HEIGHT,
    QUANTITY_ARROW_LEFT_X,
    QUANTITY_ARROW_LEFT_SOURCE,
    QUANTITY_ARROW_RIGHT_X,
    QUANTITY_ARROW_RIGHT_SOURCE,
    QUANTITY_ARROW_WIDTH,
    QUANTITY_ARROW_Y_ADJUSTMENT,
    QUANTITY_FIRST_Y,
    QUANTITY_GUIDE_Y,
    QUANTITY_NUMBER_RIGHT_X,
    QUANTITY_PRICE_FIELD_WIDTH,
    QUANTITY_TEXT_HEIGHT,
    QUANTITY_TOTAL_VALUE_X,
    QUANTITY_TOTAL_Y,
    SHOP_BUY_LIST_VISIBLE_COUNT,
    SHOP_BUY_OWNED_X,
    SHOP_BUY_OWNED_Y,
    SHOP_BUY_PRICE_X,
    SHOP_BUY_PRICE_Y,
    SHOP_COMMAND_WINDOW_GRID,
    SHOP_COMMAND_TEXT_X,
    SHOP_GOLD_WINDOW_GRID,
    SHOP_GREETING_ROW_HEIGHT,
    SHOP_GREETING_Y,
    SHOP_INFO_WINDOW_GRID,
    SHOP_INFO_MAX_ROWS,
    SHOP_INFO_Y,
    SHOP_ITEM_COUNT_X,
    SHOP_ITEM_FIRST_Y,
    SHOP_ITEM_ROW_HEIGHT,
    SHOP_LIST_VISIBLE_COUNT,
    SHOP_LIST_WINDOW_GRID,
    SHOP_MESSAGE_WINDOW_GRID,
    SHOP_SELL_PRICE_TEXT_X,
    SHOP_SELL_PRICE_TEXT_Y,
    SHOP_SELL_PRICE_WINDOW_GRID,
    ShopCommand,
    ShopMode,
    ShopOverlay,
    ShopPhase,
    ShopUiDataError,
)
from input import Direction, InputButton, InputState
from item import ItemEquipType
from member import EquipmentSlot, Proficiency, ProficiencyAptitude, ProficiencyKind
from resources import FontResources
from shop import BLACKSMITH_SHOP_KEY, Shop
from state import Language, SaveData, Settings
from systems import MAX_GOLD, InventorySystem, ShopSystem
from text_catalog import TextCatalog


class ShopMenuTest(unittest.TestCase):
    def setUp(self) -> None:
        self.play_se = self.enterContext(patch("ui.shop.play_se"))
        self.items = load_test_items()
        self.party = load_test_party(self.items, load_test_skills())
        self.shops = load_test_shops(self.items)
        self.inventory = InventorySystem.with_one_each(self.items)
        self.save_data = SaveData(gold=MAX_GOLD)
        self.system = ShopSystem(
            shops=self.shops,
            inventory=self.inventory,
            party=self.party,
            save_data=self.save_data,
        )
        self.invalid_action = Mock()
        self.screen = self._build_screen(self.shops[0])

    def _build_screen(
        self,
        shop: Shop,
        language: Language = Language.JAPANESE,
        *,
        texts: TextCatalog | None = None,
    ) -> ShopOverlay:
        if texts is None:
            texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
        return ShopOverlay(
            shop=shop,
            shop_system=self.system,
            party=self.party,
            inventory_system=self.inventory,
            save_data=self.save_data,
            spells=load_test_spells(),
            settings=Settings(language=language),
            texts=texts,
            fonts=FontResources(),
            on_invalid_action=self.invalid_action,
        )

    def test_builds_da2_split_layout_without_shopkeeper_portrait(self) -> None:
        self.assertEqual(
            tuple((window.x, window.y, window.width, window.height) for window in self.screen.windows),
            (
                SHOP_COMMAND_WINDOW_GRID,
                SHOP_GOLD_WINDOW_GRID,
                SHOP_INFO_WINDOW_GRID,
                SHOP_LIST_WINDOW_GRID,
                SHOP_MESSAGE_WINDOW_GRID,
            ),
        )
        self.assertIs(self.screen.phase, ShopPhase.COMMAND)
        self.assertIs(self.screen.mode, ShopMode.BUY)
        self.assertEqual(
            [target.key for target in self.screen.command_cursor.targets],
            [ShopCommand.BUY, ShopCommand.SELL, ShopCommand.LEAVE],
        )
        self.assertEqual(
            [text.text for text in self.screen.command_window.texts],
            ["かう", "うる", "みせをでる"],
        )
        self.assertEqual(
            [text.x for text in self.screen.command_window.texts],
            list(SHOP_COMMAND_TEXT_X),
        )
        self.assertEqual(
            [text.text for text in self.screen.gold_window.texts],
            ["９９９９９９Ｇ"],
        )
        self.assertEqual(SHOP_LIST_WINDOW_GRID[1], SHOP_INFO_WINDOW_GRID[1])
        self.assertEqual(SHOP_COMMAND_WINDOW_GRID, (0, 0, 44, 7))
        self.assertEqual(SHOP_GOLD_WINDOW_GRID, (44, 0, 20, 7))
        self.assertEqual(SHOP_LIST_WINDOW_GRID, (0, 7, 32, 40))
        self.assertEqual(SHOP_INFO_WINDOW_GRID, (31, 7, 33, 40))
        self.assertEqual(SHOP_INFO_Y, 2)
        self.assertEqual(SHOP_INFO_MAX_ROWS, 12)
        self.assertIs(self.screen.windows[-1], self.screen.greeting_window)
        self.assertEqual(
            [text.text for text in self.screen.greeting_window.texts],
            ["「いらっしゃい！", "　ここは　こもれびどうぐやだよ"],
        )
        self.assertEqual(
            [text.y for text in self.screen.greeting_window.texts],
            [SHOP_GREETING_Y, SHOP_GREETING_Y + SHOP_GREETING_ROW_HEIGHT],
        )
        self.assertEqual(SHOP_GREETING_ROW_HEIGHT * 4, 12)
        self.assertEqual(self.screen.item_list_window.texts, ())
        self.assertEqual(self.screen.info_window.texts, ())
        self.assertEqual(len(self.screen.party_panel.party), 6)
        self.assertEqual(self.screen.party_window.texts, ())
        self.assertEqual(
            (
                self.screen.party_window.x,
                self.screen.party_window.y,
                self.screen.party_window.width,
                self.screen.party_window.height,
            ),
            SHOP_PARTY_WINDOW_GRID,
        )
        self.assertNotIn(self.screen.party_window, self.screen.windows)
        self.assertEqual(SHOP_MESSAGE_WINDOW_GRID, (0, 47, 64, 13))
        shop_record = load_fixture_records("shops.json")[0]
        self.assertEqual(self.screen.shop.key, shop_record["shop_key"])
        self.assertEqual(
            [item.key for item in self.screen.shop.items],
            shop_record["items"],
        )
        self.assertFalse(hasattr(self.screen, "shopkeeper_face"))

    def test_greeting_uses_english_name_for_english_and_simplified_chinese(self) -> None:
        for language, expected in (
            (Language.ENGLISH, "Ｔｈｉｓ　ｉｓ　ｔｈｅ　Ｓｕｎｂｅａｍ　Ｓｈｏｐ．"),
            (Language.SIMPLIFIED_CHINESE, "这里是　Ｓｕｎｂｅａｍ　Ｓｈｏｐ。"),
        ):
            with self.subTest(language=language):
                screen = self._build_screen(self.shops[0], language)
                greeting = screen.greeting_window.texts[1]
                self.assertEqual(greeting.text, expected)
                self.assertIs(greeting.font, screen.fonts.font_for(language))

    def test_greeting_uses_personality_for_shop_without_names(self) -> None:
        screen = self._build_screen(self.shops[1])

        self.assertEqual(
            [text.text for text in screen.greeting_window.texts],
            ["「いらっしゃい！", "　きょうは　どんな　ようかしら？"],
        )

    def test_personality_selects_dialogue_for_each_shop_message(self) -> None:
        overrides = [
            {"text_key": "shop.greeting.2", "text_ja": ["店番二の挨拶", "$SHOP_NAME$"]},
            {"text_key": "shop.sale.start.2", "text_ja": "店番二の査定"},
            {"text_key": "shop.purchase.complete.2", "text_ja": "店番二の販売"},
            {"text_key": "shop.sale.complete.2", "text_ja": "店番二の買取"},
        ]
        overridden_keys = {record["text_key"] for record in overrides}
        records = [
            record for record in load_fixture_records("texts.json")
            if record["text_key"] not in overridden_keys
        ]
        texts = TextCatalog.from_records([*records, *overrides])
        screen = self._build_screen(self.shops[0], texts=texts)
        confirm = InputState(confirm=InputButton(triggered=True))
        cancel = InputState(cancel=InputButton(triggered=True))

        self.assertEqual(
            [text.text for text in screen.windows[-1].texts],
            ["店番二の挨拶", "こもれびどうぐや"],
        )
        for _ in range(3):
            screen.update(confirm)
        self.assertEqual(screen.windows[-1].texts[0].text, "店番二の販売")

        screen.update(cancel)
        screen.update(InputState(navigation=Direction.RIGHT))
        screen.update(confirm)
        self.assertIn(screen.sale_start_window, screen.windows)
        self.assertEqual(screen.sale_start_window.texts[0].text, "店番二の査定")
        screen.update(confirm)
        screen.update(confirm)
        self.assertEqual(screen.windows[-1].texts[0].text, "店番二の買取")

    def test_missing_or_blank_personality_dialogue_reports_the_required_key(self) -> None:
        key = "shop.purchase.complete.2"
        records = [
            record for record in load_fixture_records("texts.json")
            if record["text_key"] != key
        ]
        records.append({"text_key": "shop.purchase.complete", "text_ja": "共通の購入完了"})
        blank_dialogue = {"text_key": key, "text_ja": ["", " "]}
        for case, catalog_records in (
            ("missing", records),
            ("blank", [*records, blank_dialogue]),
        ):
            with self.subTest(case=case):
                with self.assertRaisesRegex(ShopUiDataError, r"shop\.purchase\.complete\.2"):
                    self._build_screen(
                        self.shops[0], texts=TextCatalog.from_records(catalog_records)
                    )

    def test_records_only_items_shown_in_purchase_list(self) -> None:
        stock = tuple(self.items.values())[:SHOP_BUY_LIST_VISIBLE_COUNT + 2]
        shop = replace(self.shops[0], key=BLACKSMITH_SHOP_KEY, items=stock)
        self.save_data.forged_item_keys.update(item.key for item in stock[:-1])
        self.inventory = InventorySystem(self.items, {"POTION": 1})
        self.system = ShopSystem(
            shops=(shop,), inventory=self.inventory, party=self.party, save_data=self.save_data,
        )
        screen = self._build_screen(shop)
        confirm = InputState(confirm=InputButton(triggered=True))
        cancel = InputState(cancel=InputButton(triggered=True))

        self.assertFalse(self.inventory.shop_seen_keys)
        screen.update(InputState(navigation=Direction.RIGHT))
        screen.update(confirm)
        self.assertIs(screen.mode, ShopMode.SELL)
        self.assertFalse(self.inventory.shop_seen_keys)
        screen.update(cancel)
        screen.update(InputState(navigation=Direction.LEFT))
        screen.update(confirm)
        self.assertEqual(
            self.inventory.shop_seen_keys,
            {item.key for item in stock[:SHOP_BUY_LIST_VISIBLE_COUNT]},
        )

        screen.update(InputState(navigation=Direction.UP))
        self.assertEqual(screen.selected_item, stock[-2])
        self.assertEqual(self.inventory.shop_seen_keys, {item.key for item in stock[:-1]})
        self.assertEqual(self.inventory.recorded_count, 1)

    def test_buy_uses_item_then_quantity_then_confirmation_flow(self) -> None:
        before_gold = self.save_data.gold
        before_count = self.inventory.quantity("POTION")

        self.screen.update(InputState(confirm=InputButton(triggered=True)))
        self.assertIs(self.screen.phase, ShopPhase.ITEM)
        self.assertEqual(self.screen.selected_item.key, "POTION")

        self.screen.update(InputState(confirm=InputButton(triggered=True)))
        self.assertIs(self.screen.phase, ShopPhase.QUANTITY)
        self.assertEqual(self.screen.trade_quantity, 1)
        self.screen.update(InputState(navigation=Direction.RIGHT))
        self.screen.update(InputState(navigation=Direction.RIGHT))
        self.assertEqual(self.screen.trade_quantity, 3)
        self.play_se.assert_not_called()

        self.screen.update(InputState(confirm=InputButton(triggered=True)))

        self.play_se.assert_called_once_with("cash")
        self.assertIs(self.screen.phase, ShopPhase.ITEM)
        self.assertEqual(self.inventory.quantity("POTION"), before_count + 3)
        self.assertEqual(self.save_data.gold, before_gold - 300)
        self.assertIsNotNone(self.screen.completion_message_window)
        self.assertIs(
            self.screen.windows[-1],
            self.screen.completion_message_window,
        )
        self.assertEqual(
            [text.text for text in self.screen.completion_message_window.texts],
            ["「ありがとね！　ほかにもどう？"],
        )

        self.screen.update(InputState(navigation=Direction.DOWN))

        self.assertIsNone(self.screen.completion_message_window)
        self.assertIs(self.screen.windows[-1], self.screen.party_window)

    def test_failed_purchase_does_not_play_cash(self) -> None:
        confirm = InputState(confirm=InputButton(triggered=True))
        self.screen.update(confirm)
        self.screen.update(confirm)
        self.assertIs(self.screen.phase, ShopPhase.QUANTITY)
        self.save_data.gold = 0
        self.screen.update(confirm)
        self.invalid_action.assert_called_once()
        self.play_se.assert_not_called()

    def test_buy_and_sell_quantity_steps_respect_trade_limits(self) -> None:
        potion = self.items["POTION"]
        self.assertTrue(self.inventory.add(potion, 15))
        self.save_data.gold = potion.price * 16
        confirm = InputState(confirm=InputButton(triggered=True))
        cancel = InputState(cancel=InputButton(triggered=True))

        for mode in (ShopMode.BUY, ShopMode.SELL):
            with self.subTest(mode=mode):
                if mode is ShopMode.SELL:
                    self.screen.update(InputState(navigation=Direction.RIGHT))
                self.screen.update(confirm)
                self.assertIs(self.screen.mode, mode)
                self.assertEqual(self.screen.selected_item, potion)
                self.screen.update(confirm)
                self.assertIs(self.screen.phase, ShopPhase.QUANTITY)
                for direction, expected in (
                    (Direction.UP, 11),
                    (Direction.UP, 16),
                    (Direction.DOWN, 6),
                    (Direction.RIGHT, 7),
                    (Direction.LEFT, 6),
                    (Direction.DOWN, 1),
                ):
                    self.screen.update(InputState(navigation=direction))
                    self.assertEqual(self.screen.trade_quantity, expected)
                self.screen.update(cancel)
                self.screen.update(cancel)
                self.play_se.assert_not_called()

    def test_sell_shows_da2_completion_message(self) -> None:
        self.screen.update(InputState(navigation=Direction.RIGHT))
        self.screen.update(InputState(confirm=InputButton(triggered=True)))
        sold_item = self.screen.selected_item
        before_count = self.inventory.quantity(sold_item)

        self.screen.update(InputState(confirm=InputButton(triggered=True)))
        self.play_se.assert_not_called()
        self.screen.update(InputState(confirm=InputButton(triggered=True)))

        self.play_se.assert_called_once_with("cash")
        self.assertIs(self.screen.phase, ShopPhase.ITEM)
        self.assertEqual(self.inventory.quantity(sold_item), before_count - 1)
        self.assertIsNotNone(self.screen.completion_message_window)
        self.assertIs(
            self.screen.windows[-1],
            self.screen.completion_message_window,
        )
        self.assertIsNone(self.screen.sell_price_window)
        self.assertEqual(
            [text.text for text in self.screen.completion_message_window.texts],
            ["「オッケー！　ほかにも　うりたいものはある？"],
        )

        self.screen.update(InputState(navigation=Direction.DOWN))

        self.assertIsNotNone(self.screen.completion_message_window)
        self.assertIs(
            self.screen.windows[-1],
            self.screen.completion_message_window,
        )
        self.assertIsNone(self.screen.sell_price_window)

        self.screen.update(InputState(confirm=InputButton(triggered=True)))

        self.assertIs(self.screen.phase, ShopPhase.QUANTITY)
        self.assertIsNone(self.screen.completion_message_window)

    @patch("ui.shop.Window.draw")
    def test_selected_command_keeps_an_inactive_cursor(
        self,
        _draw_window: Mock,
    ) -> None:
        self.screen.update(InputState(confirm=InputButton(triggered=True)))
        self.assertIs(self.screen.command_cursor.selected_key, ShopCommand.BUY)
        self.assertFalse(self.screen.command_cursor.active)
        self.screen.command_cursor.draw = Mock()
        self.screen.item_cursor.draw = Mock()

        self.screen.draw()

        self.screen.command_cursor.draw.assert_called_once_with()

    def test_quantity_selection_works_for_non_first_shop_items(self) -> None:
        self.screen.update(InputState(confirm=InputButton(triggered=True)))

        for item in self.shops[0].items[1:3]:
            self.screen.update(InputState(navigation=Direction.DOWN))
            self.assertEqual(self.screen.selected_item.key, item.key)

            self.screen.update(InputState(confirm=InputButton(triggered=True)))

            self.assertIs(self.screen.phase, ShopPhase.QUANTITY)
            self.assertEqual(self.screen.quantity_value_text.text, "１")
            self.screen.update(InputState(cancel=InputButton(triggered=True)))
            self.assertIs(self.screen.phase, ShopPhase.ITEM)

    @patch("ui.shop.Window.draw")
    def test_quantity_selection_keeps_inactive_item_cursor(
        self,
        _draw_window: Mock,
    ) -> None:
        self.screen.update(InputState(confirm=InputButton(triggered=True)))
        self.screen.update(InputState(navigation=Direction.DOWN))
        selected_key = self.screen.selected_item.key
        self.screen.update(InputState(confirm=InputButton(triggered=True)))

        self.assertIs(self.screen.phase, ShopPhase.QUANTITY)
        self.assertEqual(self.screen.item_cursor.selected_key, selected_key)
        self.assertFalse(self.screen.item_cursor.active)
        self.screen.item_cursor.draw = Mock()
        self.screen.command_cursor.draw = Mock()
        self.screen._draw_quantity_arrows = Mock()

        self.screen.draw()

        self.screen.item_cursor.draw.assert_called_once_with()

    @patch("ui.shop.pyxel.blt")
    def test_quantity_window_shows_current_total_guide_and_inline_arrows(
        self,
        blt: Mock,
    ) -> None:
        self.screen.update(InputState(confirm=InputButton(triggered=True)))
        self.screen.update(InputState(confirm=InputButton(triggered=True)))

        texts = self.screen.quantity_window.texts
        self.assertEqual(
            [(text.text, text.y) for text in texts],
            [
                ("こすう", QUANTITY_FIRST_Y),
                ("１", QUANTITY_FIRST_Y),
                ("ごうけい", QUANTITY_TOTAL_Y),
                ("　　　１００　Ｇｏｌｄ", QUANTITY_TOTAL_Y),
                (
                    "%KEY_Z%：けってい　%KEY_X%：キャンセル",
                    QUANTITY_GUIDE_Y,
                ),
            ],
        )
        quantity_text = self.screen.quantity_value_text
        total_text = self.screen.quantity_window.texts[3]
        quantity_right = (
            quantity_text.x * 4
            + quantity_text.font.text_width(quantity_text.text)
        )
        total_number_right = (
            total_text.x * 4
            + total_text.font.text_width(
                total_text.text[:QUANTITY_PRICE_FIELD_WIDTH]
            )
        )
        self.assertEqual(quantity_right, total_number_right)
        self.assertEqual(quantity_right, QUANTITY_NUMBER_RIGHT_X * 4)
        self.assertEqual(
            QUANTITY_NUMBER_RIGHT_X,
            QUANTITY_TOTAL_VALUE_X + QUANTITY_PRICE_FIELD_WIDTH * 2,
        )
        self.assertFalse(self.screen.quantity_window.horizontal_navigation)
        self.assertFalse(any("／" in text.text for text in texts))
        self.assertFalse(any("たんか" in text.text for text in texts))

        self.screen._draw_quantity_arrows()

        self.assertEqual(blt.call_count, 2)
        self.assertEqual(
            blt.call_args_list[0].args[3:7],
            (
                QUANTITY_ARROW_LEFT_SOURCE[0],
                QUANTITY_ARROW_LEFT_SOURCE[1],
                QUANTITY_ARROW_WIDTH,
                QUANTITY_ARROW_HEIGHT,
            ),
        )
        self.assertEqual(
            blt.call_args_list[1].args[3:7],
            (
                QUANTITY_ARROW_RIGHT_SOURCE[0],
                QUANTITY_ARROW_RIGHT_SOURCE[1],
                QUANTITY_ARROW_WIDTH,
                QUANTITY_ARROW_HEIGHT,
            ),
        )
        _value_x, value_y = self.screen.quantity_window.text_position(
            self.screen.quantity_value_text
        )
        self.assertEqual(
            blt.call_args_list[0].args[0],
            self.screen.quantity_window.pixel_x + QUANTITY_ARROW_LEFT_X * 4,
        )
        self.assertEqual(
            blt.call_args_list[1].args[0],
            self.screen.quantity_window.pixel_x + QUANTITY_ARROW_RIGHT_X * 4,
        )
        self.assertEqual(
            blt.call_args_list[0].args[1],
            value_y
            - (QUANTITY_ARROW_HEIGHT - QUANTITY_TEXT_HEIGHT) // 2
            + QUANTITY_ARROW_Y_ADJUSTMENT,
        )

        self.screen.trade_quantity = 9
        self.screen._build_quantity_window()
        blt.reset_mock()
        self.screen._draw_quantity_arrows()
        arrow_positions_at_nine = [
            call.args[:2] for call in blt.call_args_list
        ]
        self.screen.update(InputState(navigation=Direction.RIGHT))
        blt.reset_mock()
        self.screen._draw_quantity_arrows()

        self.assertEqual(self.screen.quantity_window.texts[1].text, "１０")
        self.assertEqual(
            self.screen.quantity_window.texts[3].text,
            "　　１０００　Ｇｏｌｄ",
        )
        quantity_text = self.screen.quantity_value_text
        total_text = self.screen.quantity_window.texts[3]
        self.assertEqual(
            quantity_text.x * 4
            + quantity_text.font.text_width(quantity_text.text),
            total_text.x * 4
            + total_text.font.text_width(
                total_text.text[:QUANTITY_PRICE_FIELD_WIDTH]
            ),
        )
        self.assertEqual(
            [call.args[:2] for call in blt.call_args_list],
            arrow_positions_at_nine,
        )

    def test_buy_list_uses_eight_name_rows_and_selected_item_summary(self) -> None:
        self.screen.update(InputState(confirm=InputButton(triggered=True)))

        self.assertIs(self.screen.windows[-1], self.screen.party_window)
        self.assertLess(
            self.screen.windows.index(self.screen.info_window),
            self.screen.windows.index(self.screen.item_list_window),
        )
        list_texts = {
            (text.x, text.y): text.text
            for text in self.screen.item_list_window.texts
        }
        self.assertEqual(
            list_texts[(4, 2)],
            "きずぐすり",
        )
        self.assertEqual(
            list_texts[(SHOP_BUY_PRICE_X, SHOP_BUY_PRICE_Y)],
            "　　　１００　Ｇｏｌｄ",
        )
        self.assertEqual(
            list_texts[(SHOP_BUY_OWNED_X, SHOP_BUY_OWNED_Y)],
            "１こ　もっています",
        )
        self.assertNotIn((SHOP_ITEM_COUNT_X, SHOP_ITEM_FIRST_Y), list_texts)
        self.assertEqual(
            len(self.screen.item_list_window.texts),
            len(self.screen.shop.items) + 2,
        )
        self.assertEqual(self.screen.visible_item_count, SHOP_BUY_LIST_VISIBLE_COUNT)
        self.assertEqual(SHOP_BUY_LIST_VISIBLE_COUNT, 8)
        self.assertEqual(SHOP_LIST_VISIBLE_COUNT, 12)

        self.screen.update(InputState(navigation=Direction.DOWN))
        self.screen.update(InputState(navigation=Direction.DOWN))
        item = self.shops[0].items[2]
        self.assertEqual(self.screen.selected_item.key, item.key)

        summary = {
            (text.x, text.y): text.text
            for text in self.screen.item_list_window.texts
        }
        self.assertEqual(
            summary[(SHOP_BUY_PRICE_X, SHOP_BUY_PRICE_Y)],
            f"{pad(item.price, 6)}　Ｇｏｌｄ",
        )
        self.assertEqual(
            summary[(SHOP_BUY_OWNED_X, SHOP_BUY_OWNED_Y)],
            "１こ　もっています",
        )

    def test_buy_uses_six_member_equipment_preview(self) -> None:
        self.screen.update(InputState(confirm=InputButton(triggered=True)))

        self.assertIs(self.screen.windows[-1], self.screen.party_window)
        self.assertEqual(len(self.screen.party_panel.party), 6)
        self.assertIs(
            ShopPartyPanel.marker_for(self.party[0], self.items["DAGGER"]),
            ShopEquipmentMarker.EQUIPPED,
        )
        self.assertIs(
            ShopPartyPanel.marker_for(self.party[1], self.items["DAGGER"]),
            ShopEquipmentMarker.DOWN,
        )
        self.assertIs(
            ShopPartyPanel.marker_for(self.party[0], self.items["LEATHER CAP"]),
            ShopEquipmentMarker.UP,
        )
        self.assertIs(
            ShopPartyPanel.marker_for(self.party[1], self.items["WAND of POISON"]),
            ShopEquipmentMarker.DOWN,
        )

        self.screen.party_panel.draw = Mock()
        self.screen.command_cursor.draw = Mock()
        self.screen.item_cursor.draw = Mock()
        with patch("ui.shop.Window.draw"):
            self.screen.draw()

        self.screen.party_panel.draw.assert_called_once_with(
            self.screen.selected_item
        )

    def test_equipped_marker_uses_fullwidth_japanese_glyph(self) -> None:
        with (
            patch("ui.shop_party.pyxel.blt"),
            patch("ui.shop_party.pyxel.text") as draw_text,
        ):
            self.screen.party_panel.draw(self.items["DAGGER"])

        equipped_calls = [call for call in draw_text.call_args_list if call.args[2] == "Ｅ"]
        self.assertEqual(len(equipped_calls), 1)
        self.assertIs(
            equipped_calls[0].args[4],
            self.screen.party_panel.japanese_font,
        )

    def test_weapon_level_marker_requires_reachable_level_nine(self) -> None:
        member = self.party[0]
        sword = replace(
            self.items["DAGGER"], key="TEST SWORD", subtype="SWORD", requirement="LV9",
            attack=member.equipment.item_at(EquipmentSlot.RIGHT).attack + 1,
        )
        for aptitude, level, expected in (
            (ProficiencyAptitude.FAVORED, 0, WeaponLevelMarker("SWORD", 0)),
            (ProficiencyAptitude.FAVORED, 7, WeaponLevelMarker("SWORD", 7)),
            (ProficiencyAptitude.FAVORED, 8, WeaponLevelMarker("SWORD", 8)),
            (ProficiencyAptitude.FAVORED, 9, ShopEquipmentMarker.UP),
            (ProficiencyAptitude.NORMAL, 8, None),
            (ProficiencyAptitude.DISABLED, 0, None),
        ):
            with self.subTest(aptitude=aptitude, level=level):
                member.proficiencies[ProficiencyKind.SWORD] = Proficiency(aptitude, level=level)
                self.assertEqual(ShopPartyPanel.marker_for(member, sword), expected)

        member.proficiencies[ProficiencyKind.SWORD] = Proficiency(ProficiencyAptitude.FAVORED, level=7)
        self.assertIsNone(ShopPartyPanel.marker_for(member, replace(sword, requirement="ONLY_ROBO")))
        self.assertIs(ShopPartyPanel.marker_for(member, replace(sword, requirement="")), ShopEquipmentMarker.UP)

        with (
            patch("ui.shop_party.pyxel.blt") as draw_image,
            patch("ui.shop_party.pyxel.text") as draw_text,
        ):
            self.screen.party_panel.draw(sword)

        icon = TEXT_ICONS["%SWORD%"]
        draw_image.assert_any_call(
            SHOP_PARTY_FACE_FIRST_X + 16, SHOP_PARTY_ICON_Y,
            ICON_BANK, icon.u, icon.v, ICON_SIZE, ICON_SIZE, ICON_COLKEY,
        )
        draw_text.assert_any_call(
            SHOP_PARTY_FACE_FIRST_X + 24, SHOP_PARTY_ICON_Y - 3, "７", DEFAULT_TEXT_COLOR,
            self.screen.party_panel.japanese_font,
        )

    def test_fixed_hands_suppress_weapon_level_marker(self) -> None:
        npc = next(member for member in self.party if member.definition.key == "Elika")
        weapon = replace(
            self.items["DAGGER"], key="TEST KATANA", subtype="KATANA",
            equip_type=ItemEquipType.TWO_HANDS, requirement="LV9",
        )
        npc.proficiencies[ProficiencyKind.KATANA] = Proficiency(ProficiencyAptitude.FAVORED, level=7)
        self.assertIs(ShopPartyPanel.marker_for(npc, weapon), ShopEquipmentMarker.FIXED)

        npc.equipment = npc.equipment.replaced({EquipmentSlot.RIGHT: None})
        self.assertTrue(npc.is_equipment_fixed(EquipmentSlot.LEFT))
        self.assertIsNone(ShopPartyPanel.marker_for(npc, weapon))
        self.assertEqual(
            ShopPartyPanel.marker_for(npc, replace(weapon, equip_type=ItemEquipType.RIGHT)),
            WeaponLevelMarker("KATANA", 7),
        )

    def test_npc_fixed_slots_suppress_all_equipment_comparisons(self) -> None:
        npc = self.party[2]
        for slot, item_key, stat in (
            (EquipmentSlot.RIGHT, "DAGGER", "attack"),
            (EquipmentSlot.BODY, "LEATHER ARMOR", "defense"),
        ):
            current = npc.equipment.item_at(slot)
            self.assertIsNotNone(current)
            for difference in (-1, 0, 1):
                with self.subTest(slot=slot, difference=difference):
                    item = replace(
                        self.items[item_key],
                        **{stat: getattr(current, stat) + difference},
                    )
                    self.assertIs(
                        ShopPartyPanel.marker_for(npc, item),
                        ShopEquipmentMarker.FIXED,
                    )
            self.assertIs(
                ShopPartyPanel.marker_for(npc, current),
                ShopEquipmentMarker.EQUIPPED,
            )

    def test_npc_empty_and_added_equipment_slots_allow_comparison(self) -> None:
        npc = self.party[2]
        cap = self.items["LEATHER CAP"]
        self.assertIs(
            ShopPartyPanel.marker_for(npc, cap), ShopEquipmentMarker.UP
        )
        npc.equipment = npc.equipment.replaced({EquipmentSlot.HEAD: cap})
        self.assertIs(
            ShopPartyPanel.marker_for(npc, replace(cap, key="TEST CAP", defense=0)),
            ShopEquipmentMarker.DOWN,
        )
        self.assertIsNone(ShopPartyPanel.marker_for(npc, self.items["POTION"]))

    def test_fixed_two_handed_weapon_suppresses_shield_comparison(self) -> None:
        dain = next(member for member in self.party if member.definition.key == "Dain")
        shield = self.items["IRON SHIELD"]
        self.assertIsNone(ShopPartyPanel.marker_for(dain, shield))

        dain.equipment = dain.equipment.replaced(
            {EquipmentSlot.RIGHT: self.items["DWARVEN AXE"]}
        )
        self.assertIs(ShopPartyPanel.marker_for(dain, shield), ShopEquipmentMarker.UP)

        dagger = self.items["DAGGER"]
        dain.equipment = dain.equipment.replaced({EquipmentSlot.RIGHT: dagger})
        dain.event_equipment_overrides[EquipmentSlot.RIGHT] = dagger.key
        self.assertIs(ShopPartyPanel.marker_for(dain, shield), ShopEquipmentMarker.UP)

    def test_fixed_marker_draws_fullwidth_hyphen_without_arrow(self) -> None:
        with (
            patch("ui.shop_party.pyxel.blt") as draw_image,
            patch("ui.shop_party.pyxel.text") as draw_text,
        ):
            self.screen.party_panel._draw_marker(ShopEquipmentMarker.FIXED, 7)

        draw_image.assert_not_called()
        draw_text.assert_called_once()
        self.assertEqual(draw_text.call_args.args[2], "－")
        self.assertIs(
            draw_text.call_args.args[4], self.screen.party_panel.japanese_font
        )

    def test_item_counts_are_right_aligned_without_moving_one_digit_count(
        self,
    ) -> None:
        self.screen.update(InputState(navigation=Direction.RIGHT))
        self.screen.update(InputState(confirm=InputButton(triggered=True)))
        one_digit_text = self.screen.item_list_window.texts[1]
        one_digit_right = (
            one_digit_text.x * 4
            + one_digit_text.font.text_width(one_digit_text.text)
        )

        self.assertTrue(self.inventory.add("POTION", 9, members=self.party))
        self.screen._refresh_trade_windows()
        two_digit_text = self.screen.item_list_window.texts[1]

        self.assertEqual(one_digit_text.x, SHOP_ITEM_COUNT_X)
        self.assertEqual(two_digit_text.text, "１０")
        self.assertEqual(
            two_digit_text.x * 4
            + two_digit_text.font.text_width(two_digit_text.text),
            one_digit_right,
        )
        self.assertEqual(self.screen.visible_item_count, SHOP_LIST_VISIBLE_COUNT)

    def test_sell_overlays_unit_price_on_shopkeeper_message(self) -> None:
        self.screen.update(InputState(navigation=Direction.RIGHT))
        self.screen.update(InputState(confirm=InputButton(triggered=True)))

        self.assertIs(self.screen.mode, ShopMode.SELL)
        self.assertTrue(self.screen.item_list_window.horizontal_navigation)
        self.assertEqual(len(self.screen.item_cursor.targets), 12)
        self.assertEqual(
            self.screen.item_cursor.targets[-1].y,
            SHOP_ITEM_FIRST_Y + 11 * SHOP_ITEM_ROW_HEIGHT,
        )
        self.assertIsNotNone(self.screen.sell_price_window)
        self.assertIs(self.screen.windows[-2], self.screen.sale_start_window)
        self.assertEqual(
            [text.text for text in self.screen.sale_start_window.texts],
            ["「なにを　かいとればいいかな？"],
        )
        self.assertIs(self.screen.windows[-1], self.screen.sell_price_window)
        self.assertEqual(
            (
                self.screen.sell_price_window.x,
                self.screen.sell_price_window.y,
                self.screen.sell_price_window.width,
                self.screen.sell_price_window.height,
            ),
            SHOP_SELL_PRICE_WINDOW_GRID,
        )
        sale_text = self.screen.sell_price_window.texts[0]
        self.assertEqual((sale_text.x, sale_text.y), (
            SHOP_SELL_PRICE_TEXT_X,
            SHOP_SELL_PRICE_TEXT_Y,
        ))
        self.assertTrue(sale_text.text.startswith("うりね　"))
        self.assertTrue(sale_text.text.endswith("５０Ｇ"))

        self.screen.update(InputState(navigation=Direction.DOWN))

        self.assertEqual(self.screen.selected_item.key, "REMEDY")
        self.assertTrue(
            self.screen.sell_price_window.texts[0].text.endswith("２０Ｇ")
        )

    def test_sell_fire_and_sleep_books_with_one_quantity_confirmation(self) -> None:
        self.save_data.gold = 0
        self.screen.update(InputState(navigation=Direction.RIGHT))
        confirm = InputState(confirm=InputButton(triggered=True))
        self.screen.update(confirm)
        self.assertIs(self.screen.mode, ShopMode.SELL)

        for item_key in ("BOOK of FIRE", "BOOK of SLEEP"):
            with self.subTest(item_key=item_key):
                item = self.items[item_key]
                item_index = self.screen.available_items.index(item)
                steps = (item_index - self.screen.selected_item_index) % len(
                    self.screen.available_items
                )
                for _ in range(steps):
                    self.screen.update(InputState(navigation=Direction.DOWN))
                self.assertEqual(self.screen.selected_item, item)
                before_count = self.inventory.quantity(item)
                before_gold = self.save_data.gold

                self.screen.update(confirm)
                self.assertIs(self.screen.phase, ShopPhase.QUANTITY)
                self.screen.update(confirm)

                self.assertIs(self.screen.phase, ShopPhase.ITEM)
                self.assertEqual(self.inventory.quantity(item), before_count - 1)
                self.assertEqual(self.save_data.gold, before_gold + item.price // 2)
                self.assertIsNotNone(self.screen.completion_message_window)

    def test_sell_list_counts_only_unequipped_inventory(self) -> None:
        self.assertEqual(self.inventory.quantity("DAGGER"), 1)
        self.assertEqual(
            self.inventory.equipped_quantity("DAGGER", self.party),
            1,
        )

        self.screen.update(InputState(navigation=Direction.RIGHT))
        self.screen.update(InputState(confirm=InputButton(triggered=True)))

        dagger_index = next(
            index
            for index, item in enumerate(self.screen.available_items)
            if item.key == "DAGGER"
        )
        self.screen.selected_item_index = dagger_index
        self.screen.scroll_offset = dagger_index
        self.screen._refresh_trade_windows()
        texts = list(self.screen.item_list_window.texts)
        dagger_name_index = next(
            index for index, text in enumerate(texts) if text.text == "ダガー"
        )
        self.assertEqual(texts[dagger_name_index + 1].text, "１")

    def test_horizontal_input_does_nothing_in_buy_item_list(self) -> None:
        self.screen.update(InputState(confirm=InputButton(triggered=True)))
        dagger_index = next(
            index
            for index, item in enumerate(self.screen.available_items)
            if item.key == "DAGGER"
        )
        self.screen.selected_item_index = dagger_index
        self.screen.scroll_offset = 0
        self.screen._refresh_trade_windows()

        selected_index = self.screen.selected_item_index
        info_window = self.screen.info_window
        lines = [text.text for text in info_window.texts]

        self.screen.update(InputState(navigation=Direction.RIGHT))
        self.screen.update(InputState(navigation=Direction.LEFT))

        self.assertEqual(self.screen.selected_item_index, selected_index)
        self.assertIs(self.screen.info_window, info_window)
        self.assertEqual(
            [text.text for text in self.screen.info_window.texts],
            lines,
        )

    def test_horizontal_input_moves_one_page_in_sell_item_list(self) -> None:
        self.screen.update(InputState(navigation=Direction.RIGHT))
        self.screen.update(InputState(confirm=InputButton(triggered=True)))

        self.assertTrue(self.screen.item_list_window.horizontal_navigation)
        first_key = self.screen.selected_item.key

        self.screen.update(InputState(navigation=Direction.RIGHT))

        self.assertEqual(self.screen.selected_item_index, SHOP_LIST_VISIBLE_COUNT)
        self.assertEqual(self.screen.scroll_offset, SHOP_LIST_VISIBLE_COUNT)
        self.assertNotEqual(self.screen.selected_item.key, first_key)

        self.screen.update(InputState(navigation=Direction.LEFT))

        self.assertEqual(self.screen.selected_item_index, 0)
        self.assertEqual(self.screen.scroll_offset, 0)
        self.assertEqual(self.screen.selected_item.key, first_key)

    def test_leave_command_closes_shop(self) -> None:
        self.screen.update(InputState(navigation=Direction.RIGHT))
        self.screen.update(InputState(navigation=Direction.RIGHT))

        self.assertIs(self.screen.command_cursor.selected_key, ShopCommand.LEAVE)
        self.assertTrue(
            self.screen.update(InputState(confirm=InputButton(triggered=True)))
        )

    def test_cancel_returns_one_phase_at_a_time(self) -> None:
        self.screen.update(InputState(confirm=InputButton(triggered=True)))
        self.screen.update(InputState(confirm=InputButton(triggered=True)))
        self.assertIs(self.screen.phase, ShopPhase.QUANTITY)

        self.assertFalse(
            self.screen.update(InputState(cancel=InputButton(triggered=True)))
        )
        self.assertIs(self.screen.phase, ShopPhase.ITEM)
        self.assertFalse(
            self.screen.update(InputState(cancel=InputButton(triggered=True)))
        )
        self.assertIs(self.screen.phase, ShopPhase.COMMAND)
        self.assertTrue(
            self.screen.update(InputState(cancel=InputButton(triggered=True)))
        )

if __name__ == "__main__":
    unittest.main()
