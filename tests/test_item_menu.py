from __future__ import annotations

from contextlib import nullcontext
from dataclasses import replace
import unittest
from unittest.mock import Mock, call, patch

from tools._bootstrap import APP_ROOT as _APP_ROOT

from app.input import Direction, InputButton, InputState
from app.resources import TRANSPARENT_INDEX
from app.rendering import DIMMED_PALETTE, MONOCHROME_PALETTE
from ui.party_status import (
    PARTY_AILMENT_ICON_X,
    PARTY_AILMENT_ICON_Y,
    PARTY_COLUMN_WIDTH,
    PARTY_FACE_SIZE,
    PARTY_FACE_X,
    PARTY_FACE_Y,
    PARTY_HP_Y,
    PARTY_MAX_HP_Y,
    PARTY_TEXT_X,
    PARTY_WINDOW_GRID,
)
from ui.tagged_text import ICON_BANK, ICON_COLKEY, ICON_SIZE, TEXT_ICONS, tagged_text_width
from ui import DEFAULT_TEXT_COLOR, DISABLED_COLOR
from ui.item_menu import (
    CATEGORY_CURSOR_X,
    CATEGORY_TEXT_X,
    CATEGORY_TEXT_Y,
    CATEGORY_WINDOW_GRID,
    DROP_CONFIRM_CHOICE_WINDOW_GRID,
    DROP_CONFIRM_NO_Y,
    DROP_CONFIRM_WINDOW_GRID,
    DROP_CONFIRM_YES_Y,
    ITEM_COUNT_X,
    ITEM_CURSOR_X,
    ITEM_FIRST_Y,
    ITEM_INFO_WINDOW_GRID,
    ITEM_INFO_SHOP_X,
    ITEM_INFO_X,
    ITEM_INFO_Y,
    ITEM_INFO_ROW_HEIGHT,
    ITEM_LIST_WINDOW_GRID,
    ITEM_ROW_HEIGHT,
    ITEM_SUMMARY_RECORDED_LABEL_Y,
    ITEM_SUMMARY_RECORDED_VALUE_Y,
    ITEM_SUMMARY_VALUE_X,
    ITEM_TEXT_X,
    ITEM_VISIBLE_COUNT,
    ItemCategory,
    ItemSelectionPhase,
)
from ui.teleport_menu import TeleportTarget
from ui.text_format import pad
from tests.ui_test_support import ItemMenuHarness, load_test_items, load_test_spells
from state import Language, Settings
from systems import InventorySystem
from member import Ability, AbilityBonuses, EquipmentSet, EquipmentSlot


class ItemMenuTest(unittest.TestCase):
    def test_builds_da2_layout_with_every_defined_item_owned_once(self) -> None:
        mock = ItemMenuHarness()
        total = pad(len(mock.items), 3)

        self.assertEqual(
            tuple(
                (window.x, window.y, window.width, window.height)
                for window in mock.windows
            ),
            (
                CATEGORY_WINDOW_GRID,
                ITEM_INFO_WINDOW_GRID,
                ITEM_LIST_WINDOW_GRID,
                PARTY_WINDOW_GRID,
            ),
        )
        self.assertIs(mock.windows[1], mock.item_info_window)
        self.assertIs(mock.windows[2], mock.item_list_window)
        self.assertEqual(CATEGORY_WINDOW_GRID, (14, 0, 36, 5))
        self.assertEqual(ITEM_LIST_WINDOW_GRID, (0, 5, 32, 39))
        self.assertEqual(ITEM_INFO_WINDOW_GRID, (31, 5, 33, 39))
        self.assertEqual(CATEGORY_TEXT_X, (4, 14, 24))
        self.assertCountEqual((item.key for item in mock.inventory), mock.items)
        self.assertEqual(mock.item_counts, dict.fromkeys(mock.items, 1))
        self.assertIs(mock.phase, ItemSelectionPhase.CATEGORY)
        self.assertEqual(mock.category, ItemCategory.USE)
        self.assertTrue(mock.category_cursor.active)
        self.assertFalse(mock.item_cursor.active)
        self.assertEqual(
            [(text.text, text.x, text.y) for text in mock.category_window.texts],
            [
                ("つかう", CATEGORY_TEXT_X[0], CATEGORY_TEXT_Y),
                ("すてる", CATEGORY_TEXT_X[1], CATEGORY_TEXT_Y),
                ("いちらん", CATEGORY_TEXT_X[2], CATEGORY_TEXT_Y),
            ],
        )
        self.assertEqual(
            CATEGORY_CURSOR_X,
            tuple(x - 2 for x in CATEGORY_TEXT_X),
        )
        self.assertEqual(ITEM_CURSOR_X, ITEM_TEXT_X - 2)
        self.assertEqual(
            [
                (target.key, target.x, target.y)
                for target in mock.category_cursor.targets
            ],
            [
                (category, CATEGORY_CURSOR_X[index], CATEGORY_TEXT_Y)
                for index, category in enumerate(ItemCategory)
            ],
        )

        first_page = [
            (text.text, text.x, text.y) for text in mock.item_list_window.texts
        ]
        self.assertEqual(first_page[0], ("きずぐすり", ITEM_TEXT_X, ITEM_FIRST_Y))
        self.assertEqual(first_page[1], ("１", ITEM_COUNT_X, ITEM_FIRST_Y))
        self.assertEqual(len(mock.item_cursor.targets), ITEM_VISIBLE_COUNT)
        self.assertEqual(
            mock.item_cursor.targets[-1].y,
            ITEM_FIRST_Y + (ITEM_VISIBLE_COUNT - 1) * ITEM_ROW_HEIGHT,
        )
        self.assertTrue(mock.item_list_window.horizontal_navigation)
        self.assertTrue(mock.item_list_window.vertical_navigation)
        self.assertEqual(
            [text.text for text in mock.item_info_window.texts],
            [
                "きろくずみ：",
                f"{total}／{total}",
            ],
        )
        self.assertEqual(
            [
                (text.x, text.y)
                for text in mock.item_info_window.texts
            ],
            [
                (ITEM_INFO_X, ITEM_SUMMARY_RECORDED_LABEL_Y),
                (ITEM_SUMMARY_VALUE_X, ITEM_SUMMARY_RECORDED_VALUE_Y),
            ],
        )
        self.assertEqual(
            mock.item_info_window.pixel_x + ITEM_INFO_X * 4,
            132,
        )

    def test_item_counts_are_right_aligned_without_moving_one_digit_count(
        self,
    ) -> None:
        items = ItemMenuHarness().items
        first_key = next(iter(items))
        inventory = InventorySystem(items, {first_key: 10})
        mock = ItemMenuHarness(items=items, inventory_system=inventory)

        count_text = mock.item_list_window.texts[1]
        one_digit_width = count_text.font.text_width("１")

        self.assertEqual(count_text.text, "１０")
        self.assertEqual(
            count_text.x * 4 + count_text.font.text_width(count_text.text),
            ITEM_COUNT_X * 4 + one_digit_width,
        )

    @staticmethod
    def select_item(mock: ItemMenuHarness, key: str) -> None:
        mock.phase = ItemSelectionPhase.ITEM
        mock.category_cursor.active = False
        mock.selected_item_index = next(
            index for index, item in enumerate(mock.inventory) if item.key == key
        )
        mock.scroll_offset = mock.selected_item_index
        mock._build_item_windows()

    def test_displays_type_stats_and_ability_modifiers_without_requirement(self) -> None:
        mock = ItemMenuHarness()

        self.select_item(mock, "ELIKA")

        self.assertEqual(
            [text.text for text in mock.item_info_window.texts],
            [
                "エリカ",
                "かたてぶき　／　%SWORD%けん",
                "こうげき　　：５６",
                "めいちゅう　：１３０",
                "ついかこうか：%DEATH%そくし",
                "%DEATH%そくしを　ふせぐ",
                "すばやさ　＋２",
                "きょじん　に　つよい",
            ],
        )
        self.assertEqual(
            [text.y for text in mock.item_info_window.texts],
            [
                ITEM_INFO_Y,
                ITEM_INFO_Y + ITEM_INFO_ROW_HEIGHT,
                ITEM_INFO_Y + ITEM_INFO_ROW_HEIGHT * 3,
                ITEM_INFO_Y + ITEM_INFO_ROW_HEIGHT * 4,
                ITEM_INFO_Y + ITEM_INFO_ROW_HEIGHT * 5,
                ITEM_INFO_Y + ITEM_INFO_ROW_HEIGHT * 6,
                ITEM_INFO_Y + ITEM_INFO_ROW_HEIGHT * 7,
                ITEM_INFO_Y + ITEM_INFO_ROW_HEIGHT * 8,
            ],
        )

        self.select_item(mock, "EXCALIBUR")
        self.assertIn(
            "ぶきレベル　９",
            [text.text for text in mock.item_info_window.texts],
        )

        self.select_item(mock, "DWARVEN VEST")
        self.assertEqual(
            mock.item_info_window.texts[1].text,
            "%BODY%からだ　／　かるいぼうぐ",
        )
        self.assertEqual(mock.item_info_window.texts[2].text, "ようせいをのぞく")

        self.select_item(mock, "EAN SI MANTLE")
        self.assertIn(
            "じゅつぼうぎょ：１０",
            [text.text for text in mock.item_info_window.texts],
        )

    def test_preserves_authored_spell_description_lines_without_wrapping(self) -> None:
        mock = ItemMenuHarness()

        self.select_item(mock, "BOOK of FIRE")
        spell_name, description, second_line = mock.item_info_window.texts[-3:]
        self.assertEqual(spell_name.text, "つかうと%MYSTIC%ファイア２")
        self.assertEqual(
            (description.text, second_line.text),
            ("てきすべてに%FIRE%ほのおぞくせいの", "ダメージ（ばいりつ：３０）"),
        )
        self.assertEqual(
            description.y - spell_name.y,
            ITEM_INFO_ROW_HEIGHT * 2,
        )

        for item in mock.inventory:
            with self.subTest(item=item.key):
                self.select_item(mock, item.key)
                self.assertLessEqual(len(mock.item_info_window.texts), 12)
                self.assertLessEqual(
                    max((text.y for text in mock.item_info_window.texts), default=0),
                    ITEM_INFO_Y + ITEM_INFO_ROW_HEIGHT * 11,
                )

        self.select_item(mock, "ROD of DISCORD")
        discord_lines = [text.text for text in mock.item_info_window.texts]
        self.assertIn("つかうと%NETHER%コンフュージョン", discord_lines)
        self.assertNotIn("つかうと", discord_lines)
        self.assertNotIn("%NETHER%コンフュージョン", discord_lines)

    def test_omits_zero_stats_and_keeps_negative_sign(self) -> None:
        items = load_test_items()
        armor = items["IRON ARMOR"]
        items[armor.key] = replace(
            armor, defense=10, evasion=-5, spell_resistance=0,
        )
        mock = ItemMenuHarness(items=items)

        self.select_item(mock, "IRON ARMOR")

        self.assertEqual(
            [text.text for text in mock.item_info_window.texts],
            [
                "てつのよろい",
                "%BODY%からだ　／　おもいぼうぐ",
                "ぼうぎょ　　　：１０",
                "かいひりつ　　：－５",
            ],
        )

    def test_displays_two_handed_type_and_each_reach_wording(self) -> None:
        mock = ItemMenuHarness()

        self.select_item(mock, "FIRE SPEAR")
        fire_spear_lines = [text.text for text in mock.item_info_window.texts]
        self.assertEqual(
            fire_spear_lines[1],
            "りょうてぶき　／　%SPEAR%やり",
        )
        self.assertIn("こうれつから　こうげきかのう", fire_spear_lines)
        self.assertIn("ぞくせい　　：%FIRE%ほのお", fire_spear_lines)
        self.assertIn("ついかこうか：スタン", fire_spear_lines)
        self.assertIn("%FIRE%ほのおを　ふせぐ", fire_spear_lines)
        self.assertLess(
            fire_spear_lines.index("めいちゅう　：９５"),
            fire_spear_lines.index("ぞくせい　　：%FIRE%ほのお"),
        )
        self.assertLess(
            fire_spear_lines.index("ぞくせい　　：%FIRE%ほのお"),
            fire_spear_lines.index("ついかこうか：スタン"),
        )
        self.assertLess(
            fire_spear_lines.index("ついかこうか：スタン"),
            fire_spear_lines.index("こうれつから　こうげきかのう"),
        )

        self.select_item(mock, "SHURIKENS")
        self.assertIn(
            "えんきょりこうげき　かのう",
            [text.text for text in mock.item_info_window.texts],
        )

    def test_displays_equipment_slot_icons_before_each_armor_type(self) -> None:
        mock = ItemMenuHarness()

        expected = {
            "IRON SHIELD": "%SHIELD%たて",
            "IRON HELM": "%HEAD%あたま　／　おもいぼうぐ",
            "IRON ARMOR": "%BODY%からだ　／　おもいぼうぐ",
            "DEATH RING": "%ARM%うで　／　かるいぼうぐ",
        }
        for item_key, type_line in expected.items():
            with self.subTest(item_key=item_key):
                self.select_item(mock, item_key)
                self.assertEqual(mock.item_info_window.texts[1].text, type_line)

    def test_displays_only_requirements_as_dedicated_equipment(self) -> None:
        mock = ItemMenuHarness()

        expected = {
            "DRAGON HOOD": "ドラゴニュート　せんよう",
            "DAYBRINGER": "ようせい　せんよう",
            "GOLD HAIRPIN": "おんな　せんよう",
            "TYRFING": "おとこ　せんよう",
            "MANA STUNGUN": "ロボット　せんよう",
        }
        for item_key, requirement_line in expected.items():
            with self.subTest(item_key=item_key):
                self.select_item(mock, item_key)
                self.assertEqual(
                    mock.item_info_window.texts[2].text,
                    requirement_line,
                )

    def test_displays_dark_attribute_and_drain_effect_separately(self) -> None:
        mock = ItemMenuHarness()

        self.select_item(mock, "CHIZAKURA!")
        lines = [text.text for text in mock.item_info_window.texts]

        self.assertIn("ぞくせい　　：%DARK%やみ", lines)
        self.assertIn("ついかこうか：きゅうしゅう", lines)
        self.assertLess(
            lines.index("ぞくせい　　：%DARK%やみ"),
            lines.index("ついかこうか：きゅうしゅう"),
        )

        self.select_item(mock, "MAGE MASHER")
        self.assertIn(
            "ついかこうか：%SILENCE%ちんもく",
            [text.text for text in mock.item_info_window.texts],
        )

    def test_displays_defense_down_and_every_monster_tribe(self) -> None:
        mock = ItemMenuHarness()

        self.select_item(mock, "LABRYS")
        self.assertIn(
            "ついかこうか：ぼうぎょダウン",
            [text.text for text in mock.item_info_window.texts],
        )

        expected = {
            "MACE of SNAKE": "どうぶつ　に　つよい",
            "ZOMBIE HEWER": "アンデッド　に　つよい",
            "GOBLIN SLAYER": "ゴブリン　に　つよい",
            "MURASAME!": "にんげん　に　つよい",
            "MAGE MASHER": "まじゅつし　に　つよい",
            "ELIKA": "きょじん　に　つよい",
            "DRAGON HEWER": "ドラゴン　に　つよい",
            "SOUL SLAYER": "まほうせいぶつ　に　つよい",
            "EXCALIBUR": "あくま　に　つよい",
        }
        for item_key, tribe_line in expected.items():
            with self.subTest(item_key=item_key):
                self.select_item(mock, item_key)
                self.assertIn(
                    tribe_line,
                    [text.text for text in mock.item_info_window.texts],
                )

    def test_displays_each_resistance_on_its_own_line(self) -> None:
        mock = ItemMenuHarness()

        self.select_item(mock, "EAN SI MANTLE")
        resistance_lines = [
            text.text
            for text in mock.item_info_window.texts
            if "ふせぐ" in text.text
        ]
        self.assertEqual(
            resistance_lines,
            [
                "%SLEEP%ねむりを　ふせぐ",
                "%POISON%どくを　ふせぐ",
                "%PARALIZE%まひを　ふせぐ",
                "%CONFUSE%こんらんを　ふせぐ",
            ],
        )

        self.select_item(mock, "AEGIS")
        self.assertIn(
            "スタンを　ふせぐ",
            [text.text for text in mock.item_info_window.texts],
        )

    def test_uses_da2_field_healing_wording_for_either_sign(self) -> None:
        mock = ItemMenuHarness()

        self.select_item(mock, "DAYBRINGER")
        self.assertIn(
            "ＨＰ　じどうかいふく",
            [text.text for text in mock.item_info_window.texts],
        )

        self.select_item(mock, "DEATH RING")
        self.assertIn(
            "ＨＰ　じょじょにげんしょう",
            [text.text for text in mock.item_info_window.texts],
        )

    def test_reuses_spell_party_panel_layout_and_faces(self) -> None:
        mock = ItemMenuHarness()
        placements = {(text.x, text.y): text.text for text in mock.party_window.texts}

        self.assertEqual(placements[(PARTY_TEXT_X, PARTY_HP_Y)], "ＨＰ　４７")
        self.assertEqual(
            placements[(PARTY_TEXT_X + 2, PARTY_MAX_HP_Y)],
            "／　４７",
        )
        mock.windows = tuple(Mock() for _ in mock.windows)
        mock.category_cursor = Mock()
        with patch("ui.party_status.pyxel.blt") as blt:
            mock.draw()

        self.assertEqual(
            blt.call_args_list,
            [
                call(
                    PARTY_FACE_X + index * PARTY_COLUMN_WIDTH * 4,
                    PARTY_FACE_Y,
                    mock.faces,
                    member.face_position.x,
                    member.face_position.y,
                    PARTY_FACE_SIZE,
                    PARTY_FACE_SIZE,
                    TRANSPARENT_INDEX,
                )
                for index, member in enumerate(mock.party_panel.visible_party)
            ],
        )

    def test_shared_party_panel_draws_poison_and_paralysis_beside_faces(
        self,
    ) -> None:
        faces = object()
        mock = ItemMenuHarness(faces=faces)
        mock.party[0].poisoned = True
        mock.party[1].paralyzed = True
        mock.party[2].poisoned = True
        mock.party[2].paralyzed = True
        poison = TEXT_ICONS["%POISON%"]
        paralysis = TEXT_ICONS["%PARALIZE%"]

        with patch("ui.party_status.pyxel.blt") as blt:
            mock.party_panel.draw_faces()

        icon_calls = [
            draw_call
            for draw_call in blt.call_args_list
            if draw_call.args[2] == ICON_BANK
        ]
        self.assertEqual(
            icon_calls,
            [
                call(
                    PARTY_AILMENT_ICON_X,
                    PARTY_AILMENT_ICON_Y,
                    ICON_BANK,
                    poison.u,
                    poison.v,
                    ICON_SIZE,
                    ICON_SIZE,
                    ICON_COLKEY,
                ),
                call(
                    PARTY_AILMENT_ICON_X + PARTY_COLUMN_WIDTH * 4,
                    PARTY_AILMENT_ICON_Y,
                    ICON_BANK,
                    paralysis.u,
                    paralysis.v,
                    ICON_SIZE,
                    ICON_SIZE,
                    ICON_COLKEY,
                ),
                call(
                    PARTY_AILMENT_ICON_X + PARTY_COLUMN_WIDTH * 8,
                    PARTY_AILMENT_ICON_Y,
                    ICON_BANK,
                    poison.u,
                    poison.v,
                    ICON_SIZE,
                    ICON_SIZE,
                    ICON_COLKEY,
                ),
                call(
                    PARTY_AILMENT_ICON_X + PARTY_COLUMN_WIDTH * 8 + ICON_SIZE,
                    PARTY_AILMENT_ICON_Y,
                    ICON_BANK,
                    paralysis.u,
                    paralysis.v,
                    ICON_SIZE,
                    ICON_SIZE,
                    ICON_COLKEY,
                ),
            ],
        )

    def test_shared_party_panel_draws_dead_face_in_monochrome(self) -> None:
        palette_shifter = Mock()
        palette_shifter.shifted.side_effect = lambda _name: nullcontext()
        mock = ItemMenuHarness(palette_shifter=palette_shifter)
        mock.party[2].hp = 0

        with patch("ui.party_status.pyxel.blt"):
            mock.party_panel.draw_faces()

        palette_shifter.shifted.assert_called_once_with(MONOCHROME_PALETTE)

    def test_dims_only_members_who_cannot_equip_selected_equipment(self) -> None:
        palette_shifter = Mock()
        palette_shifter.shifted.side_effect = lambda _name: nullcontext()
        mock = ItemMenuHarness(palette_shifter=palette_shifter)

        self.assertEqual(mock.dimmed_member_indexes, frozenset())
        self.select_item(mock, "ELIKA")
        self.assertEqual(mock.dimmed_member_indexes, frozenset((0, 1)))

        with patch("ui.party_status.pyxel.blt") as blt:
            mock.party_panel.draw_faces(mock.dimmed_member_indexes)

        self.assertEqual(blt.call_count, len(mock.party_panel.visible_party))
        self.assertEqual(
            palette_shifter.shifted.call_args_list,
            [call(DIMMED_PALETTE)] * 2,
        )

        self.select_item(mock, "POTION")
        self.assertEqual(mock.dimmed_member_indexes, frozenset())

    def test_category_spacing_fits_japanese_and_english_inside_the_frame(self) -> None:
        japanese = ItemMenuHarness()
        english = ItemMenuHarness(
            settings=Settings(language=Language.ENGLISH),
        )

        japanese_starts = [
            japanese.category_window.pixel_x + text.x * 4
            for text in japanese.category_window.texts
        ]
        english_starts = [
            english.category_window.pixel_x + text.x * 4
            for text in english.category_window.texts
        ]
        self.assertEqual(japanese_starts, english_starts)
        self.assertEqual(
            japanese_starts[1] - (japanese_starts[0] + len("つかう") * 8),
            16,
        )
        self.assertEqual(
            english_starts[1] - (english_starts[0] + len("Use") * 6),
            22,
        )
        index = english.category_window.texts[-1]
        index_end = (
            english.category_window.pixel_x
            + index.x * 4
            + index.font.text_width(index.text)
        )
        right_frame_start = (
            english.category_window.pixel_x
            + english.category_window.pixel_width
            - 8
        )
        self.assertLessEqual(index_end, right_frame_start)

    def test_item_selection_scrolls_one_row_at_the_bottom_edge(self) -> None:
        mock = ItemMenuHarness()

        mock.update(InputState(confirm=InputButton(True, True)))
        self.assertIs(mock.phase, ItemSelectionPhase.ITEM)
        self.assertFalse(mock.category_cursor.active)
        self.assertTrue(mock.item_cursor.active)
        self.assertEqual(mock.item_info_window.texts[0].text, "きずぐすり")

        for _ in range(ITEM_VISIBLE_COUNT - 1):
            mock.update(InputState(navigation=Direction.DOWN))
        self.assertIs(mock.selected_item, mock.inventory[ITEM_VISIBLE_COUNT - 1])
        self.assertEqual(mock.scroll_offset, 0)

        mock.update(InputState(navigation=Direction.DOWN))
        self.assertIs(mock.selected_item, mock.inventory[ITEM_VISIBLE_COUNT])
        self.assertEqual(mock.scroll_offset, 1)
        self.assertEqual(mock.item_cursor.selected_key, mock.selected_item.key)
        visible_names = [
            text.text
            for text in mock.item_list_window.texts
            if text.x == ITEM_TEXT_X
        ]
        self.assertEqual(visible_names[0], "ちりょうやく")
        self.assertEqual(
            visible_names[-1],
            str(mock.inventory[ITEM_VISIBLE_COUNT].localized_name(mock.localizer)),
        )
        self.assertEqual(
            mock.item_info_window.texts[0].text,
            mock.selected_item.localized_name(mock.localizer),
        )

        mock.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(mock.scroll_offset, 2)
        self.assertEqual(
            next(text.text for text in mock.item_list_window.texts if text.x == ITEM_TEXT_X),
            "まほうのくすり",
        )

    def test_item_scroll_indicators_reflect_vertical_input(self) -> None:
        mock = ItemMenuHarness()
        mock.update(InputState(confirm=InputButton(True, True)))

        mock.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(mock.item_list_window.vertical_navigation_pressed, 1)

        mock.update(InputState())
        self.assertEqual(mock.item_list_window.vertical_navigation_pressed, 0)

        mock.update(InputState(navigation=Direction.UP))
        self.assertEqual(mock.item_list_window.vertical_navigation_pressed, -1)

    def test_page_input_moves_the_scrolling_viewport_by_ten_rows(self) -> None:
        mock = ItemMenuHarness()
        mock.update(InputState(confirm=InputButton(True, True)))
        mock.update(InputState(navigation=Direction.DOWN))

        mock.update(InputState(next_page=InputButton(True, True)))
        self.assertEqual(mock.selected_item_index, ITEM_VISIBLE_COUNT + 1)
        self.assertEqual(mock.scroll_offset, ITEM_VISIBLE_COUNT)
        self.assertEqual(mock.page_index, 1)
        self.assertEqual(mock.item_cursor.selected_key, mock.selected_item.key)
        self.assertGreaterEqual(len(mock.item_info_window.texts), 2)

    def test_japanese_item_name_is_fully_displayed_in_the_list(self) -> None:
        mock = ItemMenuHarness()
        mock.phase = ItemSelectionPhase.ITEM
        mock.category_cursor.active = False
        mock.selected_item_index = next(
            index
            for index, item in enumerate(mock.inventory)
            if item.key == "FROSTY CHAIN"
        )
        mock.scroll_offset = mock.selected_item_index
        mock._build_item_windows()

        name = next(
            text
            for text in mock.item_list_window.texts
            if text.x == ITEM_TEXT_X
        )
        self.assertEqual(name.text, "こおりのくさりかたびら")

    def test_english_item_name_is_fully_displayed_in_the_list(self) -> None:
        mock = ItemMenuHarness(settings=Settings(language=Language.ENGLISH))
        mock.phase = ItemSelectionPhase.ITEM
        mock.category_cursor.active = False
        mock.selected_item_index = next(
            index
            for index, item in enumerate(mock.inventory)
            if item.key == "LILITH’S CIRCLET"
        )
        mock.scroll_offset = mock.selected_item_index
        mock._build_item_windows()

        name = next(
            text
            for text in mock.item_list_window.texts
            if text.x == ITEM_TEXT_X
        )
        self.assertEqual(
            name.text,
            str(mock.selected_item.localized_name(mock.localizer)),
        )

    def test_category_navigation_cycles_three_tabs_and_returns_from_item_selection(self) -> None:
        mock = ItemMenuHarness()
        for category in (ItemCategory.DROP, ItemCategory.INDEX, ItemCategory.USE):
            mock.update(InputState(navigation=Direction.RIGHT))
            self.assertIs(mock.category, category)

        mock.update(InputState(navigation=Direction.LEFT))
        self.assertIs(mock.category, ItemCategory.INDEX)
        self.assertEqual(mock.category_items, mock.inventory_system.recorded_items)

        mock.update(InputState(confirm=InputButton(True, True)))
        self.assertIs(mock.phase, ItemSelectionPhase.ITEM)
        self.assertFalse(mock.category_cursor.active)

        mock.update(InputState(cancel=InputButton(True, True)))
        self.assertIs(mock.phase, ItemSelectionPhase.CATEGORY)
        self.assertIs(mock.category, ItemCategory.INDEX)
        self.assertTrue(mock.category_cursor.active)

        for _ in range(2):
            mock.update(InputState(navigation=Direction.LEFT))
        self.assertIs(mock.category, ItemCategory.USE)
        self.assertTrue(mock.update(InputState(cancel=InputButton(True, True))))

    @patch("ui.item_menu.play_se")
    def test_drop_confirmation_uses_da2_text_and_discards_one_item(self, play_se: Mock) -> None:
        mock = ItemMenuHarness()
        discarded = mock.inventory[0]

        mock.update(InputState(navigation=Direction.RIGHT))
        self.assertIs(mock.category, ItemCategory.DROP)
        mock.update(InputState(confirm=InputButton(True, True)))
        mock.update(InputState(confirm=InputButton(True, True)))

        self.assertIs(mock.phase, ItemSelectionPhase.CONFIRMATION)
        self.assertFalse(mock.item_list_window.active)
        self.assertFalse(mock.item_cursor.active)
        self.assertEqual(mock.item_cursor.selected_key, discarded.key)
        self.assertEqual(
            (
                mock.drop_confirmation_window.x,
                mock.drop_confirmation_window.y,
                mock.drop_confirmation_window.width,
                mock.drop_confirmation_window.height,
            ),
            DROP_CONFIRM_WINDOW_GRID,
        )
        self.assertEqual(
            (
                mock.drop_confirmation_choice_window.x,
                mock.drop_confirmation_choice_window.y,
                mock.drop_confirmation_choice_window.width,
                mock.drop_confirmation_choice_window.height,
            ),
            DROP_CONFIRM_CHOICE_WINDOW_GRID,
        )
        mock.item_cursor.draw = Mock()
        mock.category_cursor.draw = Mock()
        mock.drop_confirmation_cursor.draw = Mock()
        mock.party_panel.draw_faces = Mock()
        with patch("ui.window.Window.draw"):
            mock.draw()
        mock.item_cursor.draw.assert_called_once_with()
        self.assertEqual(
            mock.drop_confirmation_window.texts[0].text,
            "きずぐすり　を　すてますか？",
        )
        self.assertEqual(
            [text.text for text in mock.drop_confirmation_choice_window.texts],
            ["はい", "いいえ"],
        )
        self.assertEqual(
            [target.y for target in mock.drop_confirmation_cursor.targets],
            [DROP_CONFIRM_YES_Y, DROP_CONFIRM_NO_Y],
        )

        play_se.assert_not_called()
        mock.update(InputState(confirm=InputButton(True, True)))

        play_se.assert_called_once()
        self.assertIs(mock.phase, ItemSelectionPhase.ITEM)
        self.assertTrue(mock.item_list_window.active)
        self.assertNotIn(discarded, mock.inventory)
        self.assertEqual(mock.inventory_system.quantity(discarded), 0)
        self.assertIsNone(mock.drop_confirmation_window)

        mock.update(InputState(cancel=InputButton(True, True)))
        mock.update(InputState(navigation=Direction.RIGHT))
        self.assertIs(mock.category, ItemCategory.INDEX)
        self.assertIn(discarded, mock.category_items)

    @patch("ui.item_menu.play_se")
    def test_category_summary_shows_only_recorded_count_after_item_drop(self, _play_se: Mock) -> None:
        mock = ItemMenuHarness()
        total = pad(len(mock.items), 3)
        mock.update(InputState(navigation=Direction.RIGHT))
        mock.update(InputState(confirm=InputButton(True, True)))
        mock.update(InputState(confirm=InputButton(True, True)))
        mock.update(InputState(confirm=InputButton(True, True)))
        mock.update(InputState(cancel=InputButton(True, True)))

        self.assertIs(mock.phase, ItemSelectionPhase.CATEGORY)
        self.assertEqual(
            [text.text for text in mock.item_info_window.texts],
            [
                "きろくずみ：",
                f"{total}／{total}",
            ],
        )

    def test_recorded_total_stays_unknown_until_every_item_is_recorded(self) -> None:
        items = ItemMenuHarness().items
        first_key = next(iter(items))
        inventory = InventorySystem(items, {first_key: 1})
        mock = ItemMenuHarness(items=items, inventory_system=inventory)

        self.assertEqual(
            [text.text for text in mock.item_info_window.texts],
            [
                "きろくずみ：",
                "　　１／　？？",
            ],
        )
        mock.update(InputState(navigation=Direction.LEFT))
        self.assertEqual(mock.category_items, (items[first_key],))

    def test_shop_seen_items_show_details_and_keep_the_icon_after_acquisition(self) -> None:
        items = load_test_items()
        inventory = InventorySystem(items)
        inventory.record_shop_items(("POTION",))
        confirm = InputState(confirm=InputButton(triggered=True))
        for show_all in (False, True):
            with self.subTest(show_all=show_all):
                menu = ItemMenuHarness(
                    items=items, inventory_system=inventory, show_all_index_items=show_all,
                )
                self.assertEqual(menu.category_items, ())
                menu.update(InputState(navigation=Direction.LEFT))
                self.assertEqual(
                    menu.category_items,
                    tuple(items.values()) if show_all else (items["POTION"],),
                )
                total = pad(len(items), 3) if show_all else "　？？"
                self.assertEqual(menu.item_info_window.texts[1].text, f"　　０／{total}")
                potion = menu.item_list_window.texts[0]
                self.assertEqual((potion.text, potion.color), ("きずぐすり", DISABLED_COLOR))
                menu.update(confirm)
                detail = menu.item_info_window.texts
                self.assertEqual(detail[0].text, "きずぐすり")
                self.assertEqual(
                    (detail[-1].text, detail[-1].x, detail[-1].y),
                    ("%SHOP%", ITEM_INFO_SHOP_X, detail[0].y),
                )
                self.assertEqual(inventory.recorded_count, 0)
                self.assertEqual(inventory.quantity("POTION"), 0)
        self.assertTrue(inventory.add("POTION"))
        menu = ItemMenuHarness(items=items, inventory_system=inventory, fonts=menu.fonts)
        menu.update(confirm)
        self.assertNotIn("%SHOP%", [text.text for text in menu.item_info_window.texts])
        menu.update(InputState(cancel=InputButton(triggered=True)))
        menu.update(InputState(navigation=Direction.LEFT))
        self.assertEqual(menu.item_list_window.texts[0].color, DEFAULT_TEXT_COLOR)
        menu.update(confirm)
        self.assertEqual(menu.item_info_window.texts, detail)
        self.assertEqual(inventory.recorded_count, 1)

    def test_shop_icon_fits_a_long_english_fallback_name_in_chinese(self) -> None:
        items = load_test_items()
        items["POTION"] = replace(
            items["POTION"], names={"name_ja": "きずぐすり", "name_en": "Potion of Light"},
        )
        inventory = InventorySystem(items)
        inventory.record_shop_items(("POTION",))
        menu = ItemMenuHarness(
            items=items, inventory_system=inventory,
            settings=Settings(language=Language.SIMPLIFIED_CHINESE),
        )
        menu.update(InputState(navigation=Direction.LEFT))
        menu.update(InputState(confirm=InputButton(triggered=True)))
        title, *_, shop = menu.item_info_window.texts
        self.assertEqual(title.text, "Ｐｏｔｉｏｎ　ｏｆ　Ｌｉｇｈｔ")
        self.assertEqual(shop.text, "%SHOP%")
        title_width = tagged_text_width(title.text, title.font, font_spans=title.font_spans)
        x_title, _ = menu.item_info_window.text_position(title)
        x_shop, _ = menu.item_info_window.text_position(shop)
        self.assertLessEqual(x_title + title_width, x_shop)

    def test_full_index_shows_unknown_items_without_revealing_details_or_recording_them(self) -> None:
        items = load_test_items()
        inventory = InventorySystem(items, {"REMEDY": 1}, recorded_keys=("REMEDY", "MANA DROP"))
        mock = ItemMenuHarness(items=items, inventory_system=inventory, show_all_index_items=True)
        total = pad(len(items), 3)
        self.assertEqual(
            [text.text for text in mock.item_info_window.texts],
            ["きろくずみ：", f"　　２／{total}"],
        )
        self.assertEqual(mock.category_items, (items["REMEDY"],))
        mock.update(InputState(navigation=Direction.RIGHT))
        self.assertEqual(mock.category_items, (items["REMEDY"],))
        mock.update(InputState(navigation=Direction.RIGHT))
        self.assertIs(mock.category, ItemCategory.INDEX)
        self.assertEqual(mock.category_items, tuple(items.values()))
        self.assertEqual(
            [(text.text, text.color) for text in mock.item_list_window.texts[:4]],
            [
                ("？", DISABLED_COLOR),
                ("ちりょうやく", DEFAULT_TEXT_COLOR),
                ("まほうのくすり", DEFAULT_TEXT_COLOR),
                ("？", DISABLED_COLOR),
            ],
        )
        mock.update(InputState(confirm=InputButton(True, True)))
        self.assertIs(mock.phase, ItemSelectionPhase.ITEM)
        self.assertEqual(mock.item_cursor.selected_key, "POTION")
        self.assertEqual(mock.item_info_window.texts, ())
        mock.update(InputState(confirm=InputButton(True, True)))
        self.assertEqual(inventory.recorded_count, 2)
        self.assertEqual(dict(inventory.quantities), {"REMEDY": 1})
        mock.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(mock.item_cursor.selected_key, "REMEDY")
        self.assertTrue(mock.item_info_window.texts)
        mock.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(mock.item_cursor.selected_key, "MANA DROP")
        self.assertTrue(mock.item_info_window.texts)

        # Unrecorded equipment can be selected through the normal scroll controls,
        # but neither its attributes nor the characters' equipability are revealed.
        for _ in range(len(items)):
            if mock.item_cursor.selected_key == "EXCALIBUR":
                break
            mock.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(mock.item_cursor.selected_key, "EXCALIBUR")
        self.assertGreater(mock.scroll_offset, 0)
        self.assertEqual(mock.item_info_window.texts, ())
        self.assertEqual(mock.dimmed_member_indexes, frozenset())
        mock.update(InputState(navigation=Direction.RIGHT))
        self.assertNotEqual(mock.item_cursor.selected_key, "EXCALIBUR")
        self.assertEqual(inventory.recorded_count, 2)
        mock.update(InputState(cancel=InputButton(True, True)))
        self.assertIs(mock.phase, ItemSelectionPhase.CATEGORY)
        self.assertIs(mock.category, ItemCategory.INDEX)

    def test_full_index_is_selectable_when_empty_and_reveals_acquired_item(self) -> None:
        items = load_test_items()
        inventory = InventorySystem(items)
        mock = ItemMenuHarness(items=items, inventory_system=inventory, show_all_index_items=True)
        mock.update(InputState(navigation=Direction.LEFT))
        self.assertTrue(all(text.text == "？" for text in mock.item_list_window.texts))
        mock.update(InputState(confirm=InputButton(True, True)))
        self.assertIs(mock.phase, ItemSelectionPhase.ITEM)
        self.assertEqual(mock.item_info_window.texts, ())
        self.assertTrue(inventory.add("POTION"))

        # Reopening the screen after obtaining the item uses the real record.
        reopened = ItemMenuHarness(items=items, inventory_system=inventory, show_all_index_items=True)
        reopened.update(InputState(navigation=Direction.LEFT))
        self.assertEqual(reopened.item_list_window.texts[0].text, "きずぐすり")
        self.assertEqual(reopened.item_list_window.texts[1].text, "？")
        reopened.update(InputState(confirm=InputButton(True, True)))
        self.assertTrue(reopened.item_info_window.texts)

        # Turning the flag OFF hides all remaining unrecorded entries.
        normal = ItemMenuHarness(items=items, inventory_system=inventory)
        normal.update(InputState(navigation=Direction.LEFT))
        self.assertEqual(normal.category_items, (items["POTION"],))
        self.assertEqual(normal.item_info_window.texts[1].text, "　　１／　？？")

    def test_recorded_summary_stays_at_top_when_inventory_is_empty(self) -> None:
        items = ItemMenuHarness().items
        inventory = InventorySystem(items, recorded_keys=tuple(items)[:3])
        mock = ItemMenuHarness(items=items, inventory_system=inventory)

        self.assertEqual(
            [(text.text, text.y) for text in mock.item_info_window.texts],
            [
                ("きろくずみ：", ITEM_SUMMARY_RECORDED_LABEL_Y),
                ("　　３／　？？", ITEM_SUMMARY_RECORDED_VALUE_Y),
            ],
        )

    @patch("ui.item_menu.play_se")
    def test_drop_confirmation_no_and_cancel_keep_the_item(self, play_se: Mock) -> None:
        mock = ItemMenuHarness()
        item = mock.inventory[0]
        mock.update(InputState(navigation=Direction.RIGHT))
        mock.update(InputState(confirm=InputButton(True, True)))
        mock.update(InputState(confirm=InputButton(True, True)))

        mock.update(InputState(navigation=Direction.DOWN))
        mock.update(InputState(confirm=InputButton(True, True)))

        self.assertEqual(mock.inventory_system.quantity(item), 1)
        self.assertIs(mock.phase, ItemSelectionPhase.ITEM)

        mock.update(InputState(confirm=InputButton(True, True)))
        self.assertIs(mock.phase, ItemSelectionPhase.CONFIRMATION)
        mock.update(InputState(cancel=InputButton(True, True)))
        self.assertEqual(mock.inventory_system.quantity(item), 1)
        self.assertIs(mock.phase, ItemSelectionPhase.ITEM)
        play_se.assert_not_called()

    def test_price_zero_item_triggers_invalid_action_without_confirmation(self) -> None:
        invalid_action = Mock()
        mock = ItemMenuHarness(on_invalid_action=invalid_action)
        mock.update(InputState(navigation=Direction.RIGHT))
        self.select_item(mock, "ELIKA")
        protected = mock.selected_item

        mock.update(InputState(confirm=InputButton(True, True)))

        self.assertEqual(protected.price, 0)
        self.assertEqual(mock.inventory_system.quantity(protected), 1)
        self.assertIs(mock.phase, ItemSelectionPhase.ITEM)
        self.assertIsNone(mock.drop_confirmation_window)
        invalid_action.assert_called_once_with()

    @patch("ui.item_menu.play_se")
    def test_drop_decrements_quantity_before_removing_item_type(self, play_se: Mock) -> None:
        items = ItemMenuHarness().items
        first_key = next(iter(items))
        inventory = InventorySystem(items, {first_key: 2})
        mock = ItemMenuHarness(items=items, inventory_system=inventory)
        mock.update(InputState(navigation=Direction.RIGHT))
        mock.update(InputState(confirm=InputButton(True, True)))
        mock.update(InputState(confirm=InputButton(True, True)))
        mock.update(InputState(confirm=InputButton(True, True)))

        self.assertEqual(inventory.quantity(first_key), 1)
        play_se.assert_called_once()
        self.assertEqual(mock.inventory, (items[first_key],))
        self.assertEqual(mock.item_counts[first_key], 1)

    def test_cancel_returns_to_category_then_to_main_menu(self) -> None:
        mock = ItemMenuHarness()

        mock.update(InputState(confirm=InputButton(True, True)))
        self.assertFalse(mock.update(InputState(cancel=InputButton(True, True))))
        self.assertIs(mock.phase, ItemSelectionPhase.CATEGORY)
        self.assertEqual(
            mock.item_info_window.texts[0].text,
            "きろくずみ：",
        )
        self.assertTrue(mock.update(InputState(cancel=InputButton(True, True))))

    def test_uses_potion_on_an_injured_field_party_member(self) -> None:
        items = load_test_items()
        potion = items["POTION"]
        spells = load_test_spells()
        spells[potion.use_spell_key] = replace(spells[potion.use_spell_key], intensity=40)
        inventory = InventorySystem(items, {potion.key: 2})
        mock = ItemMenuHarness(items=items, spells=spells, inventory_system=inventory)
        target = mock.party_panel.party[1]
        target.max_hp = 100
        target.hp = 1
        mock.party_panel.party[0].hp = 0

        mock.update(InputState(confirm=InputButton(True, True)))
        mock.update(InputState(confirm=InputButton(True, True)))

        self.assertIs(mock.phase, ItemSelectionPhase.TARGET)
        self.assertEqual(mock.member_cursor.selected_key, 1)
        self.assertEqual(inventory.quantity(potion), 2)
        self.assertEqual(mock.dimmed_member_indexes, frozenset((0, 2, 3, 4, 5)))
        self.assertEqual(
            [text.color for text in mock.party_window.texts],
            [DEFAULT_TEXT_COLOR] * 10,
        )

        with (
            patch("ui.item_menu.random.random", return_value=0.5),
            patch("ui.item_menu.play_se") as play_se,
        ):
            mock.update(InputState(confirm=InputButton(True, True)))

        self.assertEqual(target.hp, 82)
        self.assertEqual(inventory.quantity(potion), 1)
        self.assertIs(mock.phase, ItemSelectionPhase.TARGET)
        self.assertEqual(mock.member_cursor.selected_key, 1)
        self.assertEqual(
            [text.text for text in mock.party_window.texts if text.y == PARTY_HP_Y][1],
            "ＨＰ　８２",
        )
        play_se.assert_called_once()

    @patch("ui.item_menu.play_se")
    @patch("ui.item_menu.random.random", return_value=0.5)
    def test_item_target_scrolls_to_reserve_and_displays_recovery(
        self, _random_value: Mock, _play_se: Mock
    ) -> None:
        mock = ItemMenuHarness()
        potion = mock.items["POTION"]
        first, reserve = mock.party[0], mock.party[5]
        first.hp -= 1
        reserve.hp -= 1
        self.select_item(mock, potion.key)
        confirm = InputState(confirm=InputButton(True, True))
        left = InputState(navigation=Direction.LEFT)
        right = InputState(navigation=Direction.RIGHT)

        mock.update(confirm)
        self.assertTrue(mock.party_window.active)
        self.assertTrue(mock.party_window.horizontal_navigation)
        for _ in range(4):
            mock.update(right)
        self.assertEqual(mock.member_cursor.selected_key, 4)
        self.assertEqual(mock.party_panel.visible_party, mock.party[:5])
        mock.update(right)
        self.assertEqual(mock.member_cursor.selected_key, 5)
        self.assertEqual(mock.party_panel.visible_party, mock.party[1:])
        self.assertEqual(mock.party_window.texts[-2].text, f"ＨＰ{pad(reserve.hp, 3)}")

        for _ in range(5):
            mock.update(left)
        self.assertEqual(mock.member_cursor.selected_key, 0)
        self.assertEqual(mock.party_panel.visible_party, mock.party[:5])
        mock.update(left)
        mock.update(confirm)

        self.assertEqual(reserve.hp, reserve.max_hp)
        self.assertEqual(first.hp, first.max_hp - 1)
        self.assertEqual(mock.inventory_system.quantity(potion), 0)
        self.assertIs(mock.phase, ItemSelectionPhase.ITEM)
        self.assertFalse(mock.party_window.active)
        self.assertEqual(mock.party_window.texts[-2].text, f"ＨＰ{pad(reserve.hp, 3)}")
        mock.update(left)
        self.assertEqual(mock.party_panel.visible_party, mock.party[:5])

    def test_canceling_potion_target_selection_does_not_consume_it(self) -> None:
        mock = ItemMenuHarness()
        potion = mock.items["POTION"]
        mock.party_panel.party[0].hp -= 1

        mock.update(InputState(confirm=InputButton(True, True)))
        mock.update(InputState(confirm=InputButton(True, True)))
        mock.update(InputState(cancel=InputButton(True, True)))

        self.assertIs(mock.phase, ItemSelectionPhase.ITEM)
        self.assertTrue(mock.item_cursor.active)
        self.assertFalse(mock.member_cursor.active)
        self.assertEqual(mock.inventory_system.quantity(potion), 1)
        self.assertEqual(mock.dimmed_member_indexes, frozenset())
        self.assertTrue(
            all(text.color == DEFAULT_TEXT_COLOR for text in mock.party_window.texts)
        )

    def test_mana_drop_shows_mp_and_restores_only_a_valid_target(self) -> None:
        items = ItemMenuHarness().items
        item = items["MANA DROP"]
        inventory = InventorySystem(items, {item.key: 2, "POTION": 1})
        mock = ItemMenuHarness(items=items, inventory_system=inventory)
        party = mock.party_panel.party
        party[2].max_mp = 30
        party[2].mp = 2
        party[3].hp = 0
        party[3].mp = 0
        self.select_item(mock, item.key)

        self.assertEqual(mock.party_window.texts[4].text, "ＭＰ　　２")
        self.assertEqual(mock.party_window.texts[5].text, "／　３０")
        mock.update(InputState(confirm=InputButton(True, True)))

        self.assertIs(mock.phase, ItemSelectionPhase.TARGET)
        self.assertEqual(mock.member_cursor.selected_key, 2)
        self.assertEqual(mock.party_window.texts[4].text, "ＭＰ　　２")
        self.assertEqual(mock.party_window.texts[5].text, "／　３０")
        self.assertEqual(mock.dimmed_member_indexes, frozenset((0, 1, 3, 4, 5)))
        self.assertEqual(inventory.quantity(item), 2)
        mock.member_cursor.select_key(3)
        mock.update(InputState(confirm=InputButton(True, True)))
        self.assertEqual(inventory.quantity(item), 2)
        mock.member_cursor.select_key(2)

        with (
            patch("ui.item_menu.random.random", return_value=0.5),
            patch("ui.item_menu.play_se") as play_se,
        ):
            mock.update(InputState(confirm=InputButton(True, True)))

        self.assertEqual(party[2].mp, 27)
        self.assertEqual(party[2].hp, party[2].max_hp)
        self.assertEqual(inventory.quantity(item), 1)
        self.assertIs(mock.phase, ItemSelectionPhase.TARGET)
        self.assertEqual(mock.selected_item.key, item.key)
        self.assertEqual(mock.item_cursor.selected_key, item.key)
        self.assertEqual(mock.party_window.texts[4].text, "ＭＰ　２７")
        play_se.assert_called_once()

        mock.update(InputState(cancel=InputButton(True, True)))
        self.assertIs(mock.phase, ItemSelectionPhase.ITEM)
        self.assertEqual(mock.item_cursor.selected_key, item.key)
        self.assertEqual(mock.party_window.texts[4].text, "ＭＰ　２７")
        mock.update(InputState(cancel=InputButton(True, True)))
        self.assertIs(mock.phase, ItemSelectionPhase.CATEGORY)
        self.assertTrue(mock.party_window.texts[4].text.startswith("ＨＰ"))
        mock.update(InputState(confirm=InputButton(True, True)))
        self.select_item(mock, "POTION")
        self.assertTrue(mock.party_window.texts[4].text.startswith("ＨＰ"))

    def test_last_mana_drop_shows_recovered_mp_until_item_navigation(self) -> None:
        items = load_test_items()
        item = items["MANA DROP"]
        inventory = InventorySystem(
            items, {item.key: 1, "POTION": 1, "DIVINE TEAR": 1}
        )
        mock = ItemMenuHarness(items=items, inventory_system=inventory)
        target = mock.party_panel.party[2]
        target.mp = target.max_mp - 1
        mock.update(InputState(confirm=InputButton(True, True)))
        mock.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(mock.item_cursor.selected_key, item.key)
        mock.update(InputState(confirm=InputButton(True, True)))

        with (
            patch("ui.item_menu.random.random", return_value=0.5),
            patch("ui.item_menu.play_se"),
        ):
            mock.update(InputState(confirm=InputButton(True, True)))

        self.assertEqual(target.mp, target.max_mp)
        self.assertEqual(inventory.quantity(item), 0)
        self.assertIs(mock.phase, ItemSelectionPhase.ITEM)
        self.assertEqual(mock.item_cursor.selected_key, "DIVINE TEAR")
        recovered_mp = f"ＭＰ{pad(target.max_mp, 3)}"
        self.assertEqual(mock.party_window.texts[4].text, recovered_mp)
        mock.update(InputState(confirm=InputButton(held=True)))
        mock.update(InputState())
        self.assertEqual(mock.party_window.texts[4].text, recovered_mp)

        mock.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(mock.item_cursor.selected_key, "POTION")
        self.assertTrue(mock.party_window.texts[4].text.startswith("ＨＰ"))

    @patch("ui.item_menu.play_se")
    def test_last_mana_drop_leaves_empty_list_open_until_cancel(self, _play) -> None:
        items = load_test_items()
        inventory = InventorySystem(items, {"MANA DROP": 1})
        mock = ItemMenuHarness(items=items, inventory_system=inventory)
        target = mock.party_panel.party[2]
        target.mp = target.max_mp - 1
        for _ in range(3):
            mock.update(InputState(confirm=InputButton(True, True)))

        self.assertEqual(inventory.items, ())
        self.assertIs(mock.phase, ItemSelectionPhase.ITEM)
        self.assertTrue(mock.item_list_window.active)
        self.assertFalse(mock.category_cursor.active)
        self.assertFalse(mock.member_cursor.active)
        self.assertIsNone(mock.item_cursor.selected_key)
        self.assertEqual(mock.party_window.texts[4].text, f"ＭＰ{pad(target.max_mp, 3)}")

        self.assertFalse(mock.update(InputState(cancel=InputButton(True, True))))
        self.assertIs(mock.phase, ItemSelectionPhase.CATEGORY)
        self.assertIs(mock.category, ItemCategory.USE)
        self.assertTrue(mock.category_cursor.active)
        self.assertTrue(mock.party_window.texts[4].text.startswith("ＨＰ"))

    def test_mana_drop_requires_missing_mp_and_a_spell_user(self) -> None:
        invalid_action = Mock()
        mock = ItemMenuHarness(on_invalid_action=invalid_action)
        self.select_item(mock, "MANA DROP")

        mock.update(InputState(confirm=InputButton(True, True)))

        self.assertIs(mock.phase, ItemSelectionPhase.ITEM)
        self.assertEqual(mock.inventory_system.quantity("MANA DROP"), 1)
        invalid_action.assert_called_once_with()

        party = mock.party_panel.party
        party[4].max_mp = 10
        party[4].mp = 0
        mock.update(InputState(confirm=InputButton(True, True)))

        self.assertIs(mock.phase, ItemSelectionPhase.ITEM)
        self.assertEqual(mock.inventory_system.quantity("MANA DROP"), 1)
        self.assertEqual(invalid_action.call_count, 2)

    def test_divine_tear_revives_a_dead_field_party_member_at_full_hp(self) -> None:
        mock = ItemMenuHarness()
        item = mock.items["DIVINE TEAR"]
        target = mock.party_panel.party[1]
        target.hp = 0
        self.select_item(mock, item.key)

        mock.update(InputState(confirm=InputButton(True, True)))

        self.assertIs(mock.phase, ItemSelectionPhase.TARGET)
        self.assertEqual(mock.member_cursor.selected_key, 1)
        self.assertEqual(mock.dimmed_member_indexes, frozenset((0, 2, 3, 4, 5)))
        with (
            patch("ui.item_menu.random.random") as random_value,
            patch("ui.item_menu.play_se") as play_se,
        ):
            mock.update(InputState(confirm=InputButton(True, True)))

        self.assertEqual(target.hp, target.max_hp)
        self.assertEqual(mock.inventory_system.quantity(item), 0)
        random_value.assert_not_called()
        play_se.assert_called_once()

    def test_dark_chrism_activates_field_fade_without_target_selection(self) -> None:
        activate_fade = Mock(return_value=True)
        mock = ItemMenuHarness(on_field_fade=activate_fade)
        item = mock.items["DARK CHRISM"]
        self.select_item(mock, item.key)

        with patch("ui.item_menu.play_se") as play_se:
            mock.update(InputState(confirm=InputButton(True, True)))

        activate_fade.assert_called_once_with()
        self.assertIs(mock.phase, ItemSelectionPhase.ITEM)
        self.assertEqual(mock.inventory_system.quantity(item), 0)
        play_se.assert_called_once()

    def test_dark_chrism_is_not_consumed_when_field_fade_is_already_active(
        self,
    ) -> None:
        invalid_action = Mock()
        mock = ItemMenuHarness(
            on_field_fade=Mock(return_value=False),
            on_invalid_action=invalid_action,
        )
        item = mock.items["DARK CHRISM"]
        self.select_item(mock, item.key)

        mock.update(InputState(confirm=InputButton(True, True)))

        self.assertIs(mock.phase, ItemSelectionPhase.ITEM)
        self.assertEqual(mock.inventory_system.quantity(item), 1)
        invalid_action.assert_called_once_with()

    def test_teleport_ring_opens_shared_destination_menu_and_is_consumed(
        self,
    ) -> None:
        start_teleport = Mock(return_value=True)
        target = TeleportTarget("sample_town", "サンプルの町")
        items = load_test_items()
        mock = ItemMenuHarness(
            items=items,
            inventory_system=InventorySystem(items, {"POTION": 1, "TELEPORT RING": 1}),
            teleport_targets=(target,),
            on_field_teleport=start_teleport,
        )
        item = mock.items["TELEPORT RING"]
        self.select_item(mock, item.key)

        mock.update(InputState(confirm=InputButton(True, True)))

        self.assertIsNotNone(mock.teleport_menu)
        self.assertEqual(mock.inventory_system.quantity(item), 1)
        expected_draws = [call(window) for window in (*mock.windows, mock.teleport_menu.window)]
        with patch("ui.window.Window.draw", autospec=True) as draw, patch("ui.party_status.pyxel.blt"):
            mock.draw()
        self.assertEqual(draw.call_args_list, expected_draws)
        mock.update(InputState(confirm=InputButton(True, True)))

        start_teleport.assert_called_once_with("sample_town")
        self.assertEqual(mock.inventory_system.quantity(item), 0)
        with patch("ui.window.Window.draw", autospec=True) as draw, patch("ui.party_status.pyxel.blt"):
            mock.draw()
        self.assertEqual(draw.call_args_list, expected_draws)

    def test_canceling_teleport_ring_destination_keeps_the_ring(self) -> None:
        start_teleport = Mock(return_value=True)
        mock = ItemMenuHarness(
            teleport_targets=(TeleportTarget("sample_town", "サンプルの町"),),
            on_field_teleport=start_teleport,
        )
        item = mock.items["TELEPORT RING"]
        self.select_item(mock, item.key)

        mock.update(InputState(confirm=InputButton(True, True)))
        mock.update(InputState(cancel=InputButton(True, True)))

        self.assertIsNone(mock.teleport_menu)
        self.assertEqual(mock.inventory_system.quantity(item), 1)
        start_teleport.assert_not_called()

    def test_failed_teleport_ring_destination_keeps_the_ring(self) -> None:
        invalid_action = Mock()
        mock = ItemMenuHarness(
            teleport_targets=(TeleportTarget("sample_town", "サンプルの町"),),
            on_field_teleport=Mock(return_value=False),
            on_invalid_action=invalid_action,
        )
        item = mock.items["TELEPORT RING"]
        self.select_item(mock, item.key)

        mock.update(InputState(confirm=InputButton(True, True)))
        mock.update(InputState(confirm=InputButton(True, True)))

        self.assertEqual(mock.inventory_system.quantity(item), 1)
        invalid_action.assert_called_once_with()

    def test_potion_without_an_injured_target_reports_invalid_action(self) -> None:
        invalid_action = Mock()
        mock = ItemMenuHarness(on_invalid_action=invalid_action)

        mock.update(InputState(confirm=InputButton(True, True)))
        mock.update(InputState(confirm=InputButton(True, True)))

        self.assertIs(mock.phase, ItemSelectionPhase.ITEM)
        self.assertEqual(mock.inventory_system.quantity("POTION"), 1)
        invalid_action.assert_called_once_with()

    def test_growth_fruits_increase_selected_ability_and_consume_one(self) -> None:
        for key, ability in (
            ("FRUIT of STR", Ability.STRENGTH),
            ("FRUIT of AGI", Ability.AGILITY),
            ("FRUIT of MAG", Ability.MAGIC),
        ):
            for language in Language:
                with self.subTest(key=key, language=language):
                    mock = ItemMenuHarness(settings=Settings(language=language))
                    target = mock.party_panel.party[1]
                    before = target.adjusted_abilities
                    other_bonuses = mock.party_panel.party[0].ability_bonuses
                    label = mock.texts.text(f"status.{ability.value}", mock.localizer)
                    current = getattr(target.permanent_abilities, ability.value)
                    x = PARTY_TEXT_X + PARTY_COLUMN_WIDTH
                    self.select_item(mock, key)
                    label_row, value_row = mock.party_window.texts[2:4]
                    self.assertEqual(
                        (label_row.text, label_row.x, label_row.y),
                        (label, x, PARTY_HP_Y),
                    )
                    self.assertEqual(
                        (value_row.text, value_row.x, value_row.y),
                        (pad(current, 5), x, PARTY_MAX_HP_Y),
                    )
                    mock.update(InputState(confirm=InputButton(True, True)))
                    self.assertIs(mock.phase, ItemSelectionPhase.TARGET)
                    self.assertEqual(mock.party_window.texts[2:4], (label_row, value_row))
                    mock.member_cursor.select_key(1)
                    with patch("ui.item_menu.play_se") as play:
                        mock.update(InputState(confirm=InputButton(True, True)))
                    self.assertEqual(
                        target.adjusted_abilities,
                        replace(before, **{ability.value: getattr(before, ability.value) + 1}),
                    )
                    self.assertEqual(getattr(target.ability_bonuses, ability.value), 1)
                    self.assertEqual(mock.party_panel.party[0].ability_bonuses, other_bonuses)
                    self.assertEqual(mock.inventory_system.quantity(key), 0)
                    self.assertIs(mock.phase, ItemSelectionPhase.ITEM)
                    self.assertEqual(mock.party_window.texts[2].text, label)
                    self.assertEqual(mock.party_window.texts[3].text, pad(current + 1, 5))
                    notice = mock.ability_notice_window
                    self.assertIsNotNone(notice)
                    self.assertTrue(notice.texts[0].text)
                    self.assertGreaterEqual(notice.x, 0)
                    self.assertLessEqual(notice.x + notice.width, 64)
                    play.assert_called_once_with("status_up")
                    mock.update(InputState(confirm=InputButton(held=True)))
                    self.assertIs(mock.ability_notice_window, notice)
                    mock.update(InputState(cancel=InputButton(held=True)))
                    self.assertIs(mock.ability_notice_window, notice)
                    mock.update(InputState(confirm=InputButton(True, True)))
                    self.assertIsNone(mock.ability_notice_window)
                    self.assertIs(mock.phase, ItemSelectionPhase.ITEM)

    def test_growth_target_cancellation_preserves_inventory_and_abilities(self) -> None:
        mock = ItemMenuHarness()
        self.select_item(mock, "FRUIT of STR")
        mock.update(InputState(confirm=InputButton(True, True)))
        mock.update(InputState(cancel=InputButton(True, True)))
        self.assertIs(mock.phase, ItemSelectionPhase.ITEM)
        self.assertEqual(mock.inventory_system.quantity("FRUIT of STR"), 1)
        self.assertTrue(all(member.ability_bonuses == AbilityBonuses() for member in mock.party))

    @patch("ui.item_menu.play_se")
    def test_maximum_point_items_reject_dead_and_capped_targets(self, play) -> None:
        for key, stat, limit, label in (
            ("EAN SI MEAT", "max_hp", 999, "さいだいＨＰ"),
            ("ELVEN'S ARCANUM", "max_mp", 255, "さいだいＭＰ"),
        ):
            with self.subTest(key=key):
                play.reset_mock()
                invalid = Mock()
                items = load_test_items()
                mock = ItemMenuHarness(
                    items=items,
                    inventory_system=InventorySystem(items, {key: 1}),
                    on_invalid_action=invalid,
                )
                dead, capped, target = mock.party[:3]
                dead.hp = 0
                setattr(capped, stat, limit)
                setattr(target, stat, limit - 1)
                points = (target.hp, target.mp)
                self.select_item(mock, key)

                confirm = InputState(confirm=InputButton(True, True))
                mock.update(confirm)
                self.assertEqual(mock.member_cursor.selected_key, 2)
                self.assertTrue({0, 1}.issubset(mock.dimmed_member_indexes))
                for invalid_index in (0, 1):
                    mock.member_cursor.select_key(invalid_index)
                    mock.update(confirm)
                    self.assertEqual(mock.inventory_system.quantity(key), 1)
                self.assertEqual(invalid.call_count, 2)

                mock.member_cursor.select_key(2)
                mock.update(confirm)
                self.assertEqual(getattr(target, stat), limit)
                self.assertEqual(getattr(target, f"{stat}_boost"), 1)
                self.assertEqual((target.hp, target.mp), points)
                self.assertEqual(mock.inventory_system.quantity(key), 0)
                self.assertEqual(mock.party_panel.show_mp, stat == "max_mp")
                self.assertIn(label, mock.ability_notice_window.texts[0].text)
                play.assert_called_once_with("status_up")

    @patch("ui.item_menu.play_se")
    def test_hp_growth_notice_keeps_hp_when_cursor_moves_to_mp_item(self, _play) -> None:
        items = load_test_items()
        meat_key = "EAN SI MEAT"
        elixir_key = "ELVEN'S ARCANUM"
        inventory = InventorySystem(items, {meat_key: 1, elixir_key: 1})
        mock = ItemMenuHarness(items=items, inventory_system=inventory)
        target = mock.party[0]
        old_max_hp = target.max_hp
        confirm = InputState(confirm=InputButton(True, True))

        for _ in range(3):
            mock.update(confirm)

        self.assertEqual(inventory.quantity(meat_key), 0)
        self.assertEqual(mock.item_cursor.selected_key, elixir_key)
        self.assertIsNotNone(mock.ability_notice_window)
        self.assertGreater(target.max_hp, old_max_hp)
        self.assertEqual(mock.party_window.texts[0].text, f"ＨＰ{pad(target.hp, 3)}")
        self.assertEqual(mock.party_window.texts[1].text, f"／{pad(target.max_hp, 3)}")

        mock.update(InputState(navigation=Direction.DOWN))
        self.assertTrue(mock.party_window.texts[0].text.startswith("ＨＰ"))
        mock.update(confirm)

        self.assertIsNone(mock.ability_notice_window)
        self.assertIs(mock.phase, ItemSelectionPhase.ITEM)
        self.assertEqual(mock.party_window.texts[0].text, f"ＭＰ{pad(target.mp, 3)}")
        self.assertEqual(inventory.quantity(elixir_key), 1)

    @patch("ui.item_menu.play_se")
    def test_elven_arcanum_can_raise_zero_max_mp(self, _play) -> None:
        party = ItemMenuHarness().party[:1]
        target = party[0]
        target.mp = target.max_mp = 0
        mock = ItemMenuHarness(party=party)
        self.select_item(mock, "ELVEN'S ARCANUM")
        confirm = InputState(confirm=InputButton(True, True))
        mock.update(confirm)
        mock.update(confirm)

        self.assertEqual((target.mp, target.max_mp), (0, 8))
        self.assertEqual(mock.inventory_system.quantity("ELVEN'S ARCANUM"), 0)

    def test_growth_rejects_dead_and_capped_targets_and_skips_them_initially(self) -> None:
        invalid = Mock()
        mock = ItemMenuHarness(on_invalid_action=invalid)
        for member in mock.party_panel.party:
            member.ability_bonuses = AbilityBonuses(
                strength=32 - member.definition.base_abilities.strength,
            )
        mock.party_panel.party[1].ability_bonuses = AbilityBonuses()
        mock.party_panel.party[1].hp = 0
        self.select_item(mock, "FRUIT of STR")
        mock.update(InputState(confirm=InputButton(True, True)))
        self.assertIs(mock.phase, ItemSelectionPhase.ITEM)
        invalid.assert_called_once_with()
        mock.party_panel.party[2].ability_bonuses = AbilityBonuses()
        mock.update(InputState(confirm=InputButton(True, True)))
        self.assertEqual(mock.member_cursor.selected_key, 2)
        self.assertEqual(mock.dimmed_member_indexes, frozenset(range(len(mock.party_panel.party))) - {2})
        for index in (0, 1):
            mock.member_cursor.select_key(index)
            mock.update(InputState(confirm=InputButton(True, True)))
            self.assertIsNone(mock.ability_notice_window)
            self.assertEqual(mock.inventory_system.quantity("FRUIT of STR"), 1)
        self.assertEqual(invalid.call_count, 3)

    @patch("ui.item_menu.play_se")
    def test_growth_reuses_remaining_fruit_and_advances_after_target_reaches_cap(self, _play) -> None:
        mock = ItemMenuHarness()
        mock.inventory_system.add("FRUIT of STR")
        target = mock.party_panel.party[0]
        target.ability_bonuses = AbilityBonuses(
            strength=31 - target.definition.base_abilities.strength,
        )
        self.select_item(mock, "FRUIT of STR")
        mock.update(InputState(confirm=InputButton(True, True)))
        mock.update(InputState(confirm=InputButton(True, True)))
        self.assertEqual(target.adjusted_abilities.strength, 32)
        self.assertEqual(mock.inventory_system.quantity("FRUIT of STR"), 1)
        self.assertIs(mock.phase, ItemSelectionPhase.TARGET)
        self.assertEqual(mock.member_cursor.selected_key, 1)
        # Cancel closes only the notice, keeping target selection and growth intact.
        mock.update(InputState(cancel=InputButton(True, True)))
        self.assertIsNone(mock.ability_notice_window)
        self.assertIs(mock.phase, ItemSelectionPhase.TARGET)
        self.assertEqual(mock.member_cursor.selected_key, 1)
        self.assertEqual(target.adjusted_abilities.strength, 32)
        self.assertEqual(mock.party_panel.party[1].ability_bonuses.strength, 0)
        self.assertEqual(mock.inventory_system.quantity("FRUIT of STR"), 1)
        mock.update(InputState(confirm=InputButton(True, True)))
        self.assertEqual(mock.party_panel.party[1].ability_bonuses.strength, 1)
        self.assertEqual(mock.inventory_system.quantity("FRUIT of STR"), 0)

    @patch("ui.item_menu.play_se")
    def test_growth_can_improve_permanent_ability_when_equipment_already_caps_display(self, _play) -> None:
        mock = ItemMenuHarness()
        target = mock.party_panel.party[0]
        target.ability_bonuses = AbilityBonuses(
            strength=25 - target.definition.base_abilities.strength,
        )
        ring = replace(mock.items["TELEPORT RING"], strength_modifier=32)
        target.equipment = EquipmentSet({EquipmentSlot.ARM: ring})
        self.assertEqual(target.adjusted_abilities.strength, 32)
        self.select_item(mock, "FRUIT of STR")
        mock.update(InputState(confirm=InputButton(True, True)))
        self.assertEqual(mock.party_window.texts[0].text, "ちから")
        self.assertEqual(mock.party_window.texts[1].text, "　　　２５")
        mock.update(InputState(confirm=InputButton(True, True)))
        self.assertEqual(mock.party_window.texts[1].text, "　　　２６")
        target.equipment = EquipmentSet()
        self.assertEqual(target.adjusted_abilities.strength, 26)

    def test_failed_growth_consumption_preserves_ability(self) -> None:
        invalid = Mock()
        mock = ItemMenuHarness(on_invalid_action=invalid)
        self.select_item(mock, "FRUIT of STR")
        mock.update(InputState(confirm=InputButton(True, True)))
        with patch.object(mock.inventory_system, "remove", return_value=False):
            mock.update(InputState(confirm=InputButton(True, True)))
        self.assertEqual(mock.party_panel.party[0].ability_bonuses, AbilityBonuses())
        self.assertEqual(mock.inventory_system.quantity("FRUIT of STR"), 1)
        self.assertIsNone(mock.ability_notice_window)
        invalid.assert_called_once_with()

    @patch("ui.item_menu.play_se")
    def test_single_member_can_use_remaining_fruit_repeatedly(self, _play) -> None:
        party = ItemMenuHarness().party[:1]
        mock = ItemMenuHarness(party=party)
        mock.inventory_system.add("FRUIT of MAG")
        self.select_item(mock, "FRUIT of MAG")
        mock.update(InputState(confirm=InputButton(True, True)))
        mock.update(InputState(confirm=InputButton(True, True)))
        self.assertIs(mock.phase, ItemSelectionPhase.TARGET)
        self.assertEqual(mock.member_cursor.selected_key, 0)
        mock.update(InputState(confirm=InputButton(True, True)))
        mock.update(InputState(confirm=InputButton(True, True)))
        self.assertEqual(party[0].ability_bonuses.magic, 2)
        self.assertEqual(mock.inventory_system.quantity("FRUIT of MAG"), 0)

    def test_other_field_item_effects_remain_unsupported(self) -> None:
        invalid_action = Mock()
        mock = ItemMenuHarness(on_invalid_action=invalid_action)
        mock.party_panel.party[0].hp -= 1
        self.select_item(mock, "PANACEA")

        mock.update(InputState(confirm=InputButton(True, True)))

        self.assertIs(mock.phase, ItemSelectionPhase.ITEM)
        self.assertEqual(mock.inventory_system.quantity("PANACEA"), 1)
        invalid_action.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
