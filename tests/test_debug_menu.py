from __future__ import annotations

import unittest
import tempfile
from pathlib import Path
from unittest.mock import Mock, call, patch

from event_flags import HIDEOUT_ENABLED, REVIVE2_UNSEALED
from input import Direction, InputButton, InputState
from field import FieldPosition
from localization import format_number
from member import AbilityPoints, EquipmentSlot, ProficiencyKind
from resources import FontResources
from state import Language, SaveData, Settings
from systems import (
    AUTO_SAVE_SLOT, DebugPartyEditor, InventorySystem, SaveRepository,
    create_save_document, restore_save_document,
)
from ui import DISABLED_COLOR
from ui.debug_menu import (
    MAX_GOLD,
    DebugItemPane,
    DebugMenuOverlay,
    DebugMenuPhase,
    DebugShopTarget,
    DebugTeleportTarget,
    NumericEntry,
)
from ui.debug_text import DEBUG_TEXT, DebugText

from tests.game_data_fixtures import (
    load_mock_character_records,
    load_mock_items,
    load_mock_party,
    load_mock_skills,
)


class NumericEntryTest(unittest.TestCase):
    def test_accepts_leading_zeroes_and_converts_to_integer(self) -> None:
        entry = NumericEntry(0, MAX_GOLD, 6)

        for digit in "000123":
            self.assertTrue(entry.append(digit))

        self.assertEqual(entry.digits, "000123")
        self.assertEqual(entry.value, 123)
        self.assertFalse(entry.append("4"))

    def test_rejects_empty_and_out_of_range_values(self) -> None:
        entry = NumericEntry(1, 99, 2)

        self.assertIsNone(entry.value)
        entry.append("0")
        entry.append("0")
        self.assertIsNone(entry.value)
        self.assertTrue(entry.delete())
        self.assertTrue(entry.delete())
        self.assertFalse(entry.delete())


class DebugMenuOverlayTest(unittest.TestCase):
    def setUp(self) -> None:
        items = load_mock_items()
        skills = load_mock_skills()
        party = load_mock_party(items, skills)
        self.editor = DebugPartyEditor(
            load_mock_character_records(),
            items=items,
            skills=skills,
            party=party,
            shared_experience=0,
        )
        self.inventory = InventorySystem(items)
        self.save_data = SaveData()
        self.alert = Mock()
        self.screen = DebugMenuOverlay(
            editor=self.editor,
            inventory_system=self.inventory,
            save_data=self.save_data,
            settings=Settings(),
            fonts=FontResources(),
            alert=self.alert,
            flag_ids=("sample.first", "sample.second"),
        )
        self.assertEqual(self.screen._member_count_text(), "フィオラ＋５にん")

    @staticmethod
    def confirm() -> InputState:
        return InputState(confirm=InputButton(triggered=True, held=True))

    @staticmethod
    def cancel() -> InputState:
        return InputState(cancel=InputButton(triggered=True, held=True))

    def test_enters_party_level_on_keypad_and_preserves_equipment(self) -> None:
        fiora = self.editor.member("Fiora")
        alvan = self.editor.member("Alvan")
        knife = load_mock_items()["SILVER KNIFE"]
        self.assertTrue(self.inventory.add(knife, members=self.editor.party))
        self.assertTrue(self.inventory.equip(fiora, EquipmentSlot.RIGHT, knife))
        self.assertTrue(self.inventory.equip(fiora, EquipmentSlot.BODY, None))
        self.assertTrue(self.inventory.replace_npc_equipment(
            alvan, EquipmentSlot.RIGHT, "GREAT SWORD+", members=self.editor.party,
        ))
        equipment_before = tuple(member.equipment for member in self.editor.party)
        inventory_before = dict(self.inventory.quantities)

        self.screen.main_cursor.select_key("party_level")
        self.screen.update(self.confirm())
        self.assertIs(self.screen.phase, DebugMenuPhase.NUMBER)

        self.screen.numeric_cursor.select_key("9")
        self.screen.update(self.confirm())
        self.screen.numeric_cursor.select_key("9")
        self.screen.update(self.confirm())
        self.assertEqual(self.screen.numeric_entry.digits, "99")
        self.assertEqual(self.screen.numeric_cursor.selected_key, "confirm")

        self.screen.update(self.confirm())

        self.assertIs(self.screen.phase, DebugMenuPhase.MAIN)
        self.assertEqual(self.editor.baseline_level, 99)
        self.assertEqual(tuple(member.equipment for member in self.screen.party), equipment_before)
        self.assertTrue(self.editor.member("Alvan").is_equipment_fixed(EquipmentSlot.RIGHT))
        self.assertEqual(self.inventory.quantities, inventory_before)
        self.assertTrue(
            all(member.hp == member.max_hp for member in self.screen.party)
        )
        self.assertTrue(
            all(member.mp == member.max_mp for member in self.screen.party)
        )

    def test_invalid_level_keeps_numeric_input_open_and_alerts(self) -> None:
        self.screen._open_numeric("party_level")
        self.screen.numeric_cursor.select_key("0")
        self.screen.update(self.confirm())
        self.screen.numeric_cursor.select_key("0")
        self.screen.update(self.confirm())
        self.screen.update(self.confirm())

        self.assertIs(self.screen.phase, DebugMenuPhase.NUMBER)
        self.assertEqual(self.editor.baseline_level, 1)
        self.alert.start.assert_called_once_with()

    def test_cancel_deletes_a_digit_then_returns_to_main_when_empty(self) -> None:
        self.screen._open_numeric("gold")
        self.screen.numeric_cursor.select_key("5")
        self.screen.update(self.confirm())

        self.screen.update(self.cancel())
        self.assertEqual(self.screen.numeric_entry.digits, "")
        self.screen.update(self.cancel())

        self.assertIs(self.screen.phase, DebugMenuPhase.MAIN)
        self.assertEqual(self.save_data.gold, 0)

    def test_gold_accepts_six_digits(self) -> None:
        self.screen._open_numeric("gold")
        for digit in "654321":
            self.screen.numeric_cursor.select_key(digit)
            self.screen.update(self.confirm())
        self.screen.update(self.confirm())

        self.assertEqual(self.save_data.gold, 654321)
        self.assertIs(self.screen.phase, DebugMenuPhase.MAIN)

    def test_main_order_has_a_blank_row_and_skips_the_read_only_victory_count(self) -> None:
        self.assertEqual(
            [(target.key, target.y) for target in self.screen.main_cursor.targets],
            [
                ("encounter", 9), ("teleport", 12), ("shop", 15),
                ("party_level", 21), ("gold", 24), ("items", 27),
                ("members", 30), ("member_status", 33), ("member_flags", 36),
                ("event_flags", 39), ("monster_level", 45),
            ],
        )
        self.assertEqual(self.screen.main_cursor.selected_key, "encounter")
        self.screen.main_cursor.select_key("shop")
        self.screen.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(self.screen.main_cursor.selected_key, "party_level")
        self.screen.main_cursor.select_key("member_status")
        self.screen.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(self.screen.main_cursor.selected_key, "member_flags")
        self.screen.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(self.screen.main_cursor.selected_key, "event_flags")
        self.screen.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(self.screen.main_cursor.selected_key, "monster_level")
        self.screen.update(InputState(navigation=Direction.UP))
        self.assertEqual(self.screen.main_cursor.selected_key, "event_flags")

    def test_main_shows_values_only_for_level_victories_and_monster_level(self) -> None:
        self.save_data.battle_count = 12345
        self.save_data.gold = 654321
        self.screen._build_main_window()

        self.assertEqual(
            [(text.text, text.x, text.y) for text in self.screen.main_window.texts
             if text.x in (31, 34)],
            [
                ("：", 31, 21), (format_number(self.editor.baseline_level), 34, 21),
                ("：", 31, 42), (format_number(12345), 34, 42),
                ("：", 31, 45), ("２", 34, 45),
            ],
        )
        self.assertIn(
            ("しょうりすう", 6, 42),
            [(text.text, text.x, text.y) for text in self.screen.main_window.texts],
        )
        self.assertIsNone(self.screen.numeric_entry)
        self.assertEqual(self.save_data.battle_count, 12345)

    def test_main_close_guide_is_at_the_upper_right(self) -> None:
        guide = self.screen._guide_text(3, x=40)
        self.assertIn(guide, self.screen.main_window.texts)
        self.assertNotIn(self.screen._guide_text(), self.screen.main_window.texts)

    def test_victory_count_is_zero_initially_and_refreshed_when_reopened(self) -> None:
        self.assertIn(
            ("０", 34, 42),
            [(text.text, text.x, text.y) for text in self.screen.main_window.texts],
        )
        self.save_data.battle_count = 7
        reopened = DebugMenuOverlay(
            editor=self.editor, inventory_system=self.inventory,
            save_data=self.save_data, settings=self.screen.settings,
            fonts=self.screen.fonts, alert=self.alert,
        )
        self.assertIn(
            ("７", 34, 42),
            [(text.text, text.x, text.y) for text in reopened.main_window.texts],
        )

    def test_dynamic_monster_level_is_displayed_and_selectable(self) -> None:
        placements = self.screen.main_window.texts
        label = next(
            placement for placement in placements
            if placement.text == DEBUG_TEXT.monster_level
        )
        self.assertIn(
            ("２", 34, label.y),
            [(placement.text, placement.x, placement.y) for placement in placements],
        )
        self.assertIn(
            ("monster_level", label.y),
            [(target.key, target.y) for target in self.screen.main_cursor.targets],
        )
        self.screen.main_cursor.select_key("event_flags")
        self.screen.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(self.screen.main_cursor.selected_key, "monster_level")
        self.screen.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(self.screen.main_cursor.selected_key, "encounter")

    def test_monster_level_numeric_input_applies_two_through_nine(self) -> None:
        for level in range(2, 10):
            with self.subTest(level=level):
                self.screen.main_cursor.select_key("monster_level")
                self.screen.update(self.confirm())
                self.assertIs(self.screen.phase, DebugMenuPhase.NUMBER)
                self.screen.numeric_cursor.select_key(str(level))
                self.screen.update(self.confirm())
                self.assertEqual(self.screen.numeric_cursor.selected_key, "confirm")
                self.screen.update(self.confirm())
                self.assertIs(self.screen.phase, DebugMenuPhase.MAIN)
                self.assertEqual(self.screen.main_cursor.selected_key, "monster_level")
                self.assertEqual(self.screen.encounter_system.dynamic_monster_level(self.save_data), level)
                self.assertEqual(self.save_data.monster_level, level)
                self.assertIn(
                    (format_number(level), 34, 45),
                    [(text.text, text.x, text.y) for text in self.screen.main_window.texts],
                )

    def test_monster_level_rejects_empty_zero_and_one_and_cancel_preserves_value(self) -> None:
        self.screen.encounter_system.set_debug_monster_level(self.save_data, 6)
        for digits in ("", "0", "1"):
            with self.subTest(digits=digits):
                self.alert.reset_mock()
                self.screen._open_numeric("monster_level")
                if digits:
                    self.screen.numeric_cursor.select_key(digits)
                    self.screen.update(self.confirm())
                self.screen.numeric_cursor.select_key("confirm")
                self.screen.update(self.confirm())
                self.assertIs(self.screen.phase, DebugMenuPhase.NUMBER)
                self.alert.start.assert_called_once_with()
                self.assertEqual(self.screen.encounter_system.dynamic_monster_level(self.save_data), 6)
                if digits:
                    self.screen.update(self.cancel())
                self.screen.update(self.cancel())
                self.assertIs(self.screen.phase, DebugMenuPhase.MAIN)
                self.assertEqual(self.screen.main_cursor.selected_key, "monster_level")
        self.screen._open_numeric("monster_level")
        self.screen.numeric_cursor.select_key("9")
        self.screen.update(self.confirm())
        self.screen.update(self.cancel())
        self.screen.update(self.cancel())
        self.assertEqual(self.screen.encounter_system.dynamic_monster_level(self.save_data), 6)

    def test_monster_level_is_retained_when_overlay_reopens_with_saved_state(self) -> None:
        self.screen.main_cursor.select_key("monster_level")
        self.screen.update(self.confirm())
        self.screen.numeric_cursor.select_key("9")
        self.screen.update(self.confirm())
        self.screen.update(self.confirm())
        self.assertTrue(self.screen.update(self.cancel()))
        reopened = DebugMenuOverlay(
            editor=self.editor, inventory_system=self.inventory,
            save_data=self.save_data, settings=self.screen.settings,
            fonts=self.screen.fonts, alert=self.alert,
        )
        self.assertIn(
            ("９", 34, 45),
            [(text.text, text.x, text.y) for text in reopened.main_window.texts],
        )

    def test_edited_monster_level_is_displayed_after_saving_and_loading(self) -> None:
        self.screen.main_cursor.select_key("monster_level")
        self.screen.update(self.confirm())
        self.screen.numeric_cursor.select_key("8")
        self.screen.update(self.confirm())
        self.screen.update(self.confirm())
        document = create_save_document(
            save_data=self.save_data, active_party=self.screen.party,
            character_states={member.definition.key: member for member in self.screen.party},
            inventory=self.inventory, map_id="worldmap",
            position=FieldPosition(1, 1), facing=Direction.DOWN,
        )
        with tempfile.TemporaryDirectory() as directory:
            for slot in (AUTO_SAVE_SLOT, 1):
                with self.subTest(slot=slot):
                    SaveRepository(Path(directory)).save(slot, document)
                    restored = restore_save_document(
                        SaveRepository(Path(directory)).load(slot),
                        character_records=load_mock_character_records(),
                        items=load_mock_items(), skills=load_mock_skills(),
                    )
                    reopened = DebugMenuOverlay(
                        editor=self.editor, inventory_system=restored.inventory,
                        save_data=restored.save_data, settings=self.screen.settings,
                        fonts=self.screen.fonts, alert=self.alert,
                    )
                    self.assertIn(
                        ("８", 34, 45),
                        [(text.text, text.x, text.y) for text in reopened.main_window.texts],
                    )
                    self.assertEqual(
                        reopened.encounter_system.dynamic_monster_level(restored.save_data), 8,
                    )

    def test_event_flags_toggle_live_save_data_and_return_to_main(self) -> None:
        flags = self.save_data.event_flags
        flags.update(("sample.second", "unregistered.legacy"))
        self.screen.main_cursor.select_key("event_flags")
        self.screen.update(self.confirm())

        self.assertIs(self.screen.phase, DebugMenuPhase.EVENT_FLAGS)
        self.assertEqual(self.screen.flag_menu.cursor.selected_key, "sample.first")
        self.assertEqual(
            [target.key for target in self.screen.flag_menu.cursor.targets],
            ["sample.first", "sample.second"],
        )
        self.screen.update(self.confirm())
        self.assertIs(self.save_data.event_flags, flags)
        self.assertIn("sample.first", flags)
        self.screen.update(InputState(navigation=Direction.DOWN))
        self.screen.update(self.confirm())
        self.assertNotIn("sample.second", flags)
        self.assertIn("unregistered.legacy", flags)

        self.assertFalse(self.screen.update(self.cancel()))
        self.assertIs(self.screen.phase, DebugMenuPhase.MAIN)
        self.assertIsNone(self.screen.flag_menu)
        self.assertEqual(self.screen.main_cursor.selected_key, "event_flags")
        self.screen.update(self.confirm())
        self.assertEqual(flags, {"sample.first", "unregistered.legacy"})
        self.assertIn(
            DEBUG_TEXT.flag_on,
            [placement.text for placement in self.screen.flag_menu.window.texts],
        )
        self.screen.update(self.cancel())
        self.assertTrue(self.screen.update(self.cancel()))

    def test_unsealing_in_the_flag_editor_displays_and_dismisses_the_notice(self) -> None:
        popup = Mock()
        self.screen.on_spell_unsealed = Mock(return_value=popup)
        self.screen.flag_ids = (REVIVE2_UNSEALED,)
        self.screen.main_cursor.select_key("event_flags")
        self.screen.update(self.confirm())
        self.screen.update(self.confirm())

        self.assertIn(REVIVE2_UNSEALED, self.save_data.event_flags)
        self.screen.on_spell_unsealed.assert_called_once_with("REVIVE2", self.screen.party)
        self.assertIs(self.screen.flag_menu.spell_learned_popup, popup)
        popup.update.return_value = True
        self.assertFalse(self.screen.update(self.cancel()))
        self.assertIs(self.screen.phase, DebugMenuPhase.EVENT_FLAGS)
        self.assertIsNone(self.screen.flag_menu.spell_learned_popup)
        self.screen.update(self.confirm())
        self.assertNotIn(REVIVE2_UNSEALED, self.save_data.event_flags)
        self.screen.on_spell_unsealed.assert_called_once()

    def test_member_flags_show_and_save_three_flags_independently_across_pages(self) -> None:
        self.save_data.event_flags.add(HIDEOUT_ENABLED)
        self.save_data.departure_locked_character_keys.add("Iris")
        self.save_data.hideout_eligible_character_keys.add("Fiora")
        self.screen.main_cursor.select_key("member_flags")
        self.screen.update(self.confirm())
        menu = self.screen.flag_menu

        def row_text(y: int) -> tuple[str, ...]:
            placements = sorted((text for text in menu.window.texts if text.y == y), key=lambda text: text.x)
            return tuple(text.text for text in placements)

        self.assertEqual(menu.flag_ids, tuple(record["name_en"] for record in load_mock_character_records()))
        self.assertEqual(row_text(3), (DEBUG_TEXT.member_flags, DEBUG_TEXT.flag_page(1, 2)))
        self.assertEqual(row_text(6), ())
        self.assertEqual(row_text(9), (DEBUG_TEXT.hideout_flag_column, DEBUG_TEXT.departure_lock_column, DEBUG_TEXT.declined_column))
        self.assertEqual(len(menu.visible_flags), 13)
        self.assertEqual(row_text(12), ("フィオラ", DEBUG_TEXT.flag_on, DEBUG_TEXT.flag_off, DEBUG_TEXT.flag_off))
        self.assertEqual(row_text(48), ("カスミ", DEBUG_TEXT.flag_off, DEBUG_TEXT.flag_off, DEBUG_TEXT.flag_off))
        self.screen.update(self.confirm())
        self.assertEqual(row_text(12), ("フィオラ", DEBUG_TEXT.flag_off, DEBUG_TEXT.flag_off, DEBUG_TEXT.flag_off))
        self.screen.update(InputState(navigation=Direction.RIGHT))
        self.assertEqual(menu.cursor.selected_key, ("Fiora", 1))
        self.screen.update(InputState(navigation=Direction.UP))
        self.assertEqual(menu.cursor.selected_key, ("TKG-48", 1))
        self.screen.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(menu.cursor.selected_key, ("Fiora", 1))
        self.screen.update(InputState(next_page=InputButton(triggered=True)))
        self.assertEqual(menu.cursor.selected_key, ("Sylpha", 1))
        self.assertEqual(
            [(text.x, text.y) for text in menu.window.texts if text.y > 21],
            [(4, 52), (34, 52)],
        )
        self.screen.update(InputState(navigation=Direction.UP))
        self.assertEqual(menu.cursor.selected_key, ("Kasumi", 1))
        for _ in range(2):
            self.screen.update(InputState(navigation=Direction.UP))
        self.assertEqual(menu.cursor.selected_key, ("Iris", 1))
        self.assertEqual(row_text(42), ("イリス", DEBUG_TEXT.flag_off, DEBUG_TEXT.flag_on, DEBUG_TEXT.flag_off))
        self.screen.update(self.confirm())
        self.assertEqual(row_text(42), ("イリス", DEBUG_TEXT.flag_off, DEBUG_TEXT.flag_off, DEBUG_TEXT.flag_off))
        self.screen.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(menu.cursor.selected_key, ("Milia", 1))
        self.screen.update(self.confirm())
        self.assertEqual(row_text(45), ("ミリア", DEBUG_TEXT.flag_off, DEBUG_TEXT.flag_on, DEBUG_TEXT.flag_off))
        self.screen.update(InputState(navigation=Direction.UP))
        self.screen.update(InputState(navigation=Direction.LEFT))
        self.assertEqual(menu.cursor.selected_key, ("Iris", 0))
        self.screen.update(self.confirm())
        self.assertEqual(row_text(42), ("イリス", DEBUG_TEXT.flag_on, DEBUG_TEXT.flag_off, DEBUG_TEXT.flag_off))
        self.assertFalse(self.editor.has_joined("Iris"))

        for _ in range(2):
            self.screen.update(InputState(navigation=Direction.RIGHT))
        self.screen.update(InputState(next_page=InputButton(triggered=True)))
        self.assertEqual(menu.cursor.selected_key, ("TKG-48", 2))
        self.screen.update(self.confirm())
        self.assertIn("sub_pc.tkg_48.declined", self.save_data.event_flags)
        self.screen.update(self.confirm())
        self.assertNotIn("sub_pc.tkg_48.declined", self.save_data.event_flags)
        self.screen.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(menu.cursor.selected_key, ("Fiora", 2))
        self.screen.update(InputState(next_page=InputButton(triggered=True)))
        self.assertEqual(menu.cursor.selected_key, ("Sylpha", 2))
        self.screen.update(self.confirm())
        self.assertEqual(row_text(12)[-1], DEBUG_TEXT.flag_on)
        self.assertFalse(self.screen.update(self.cancel()))
        self.assertEqual(self.screen.main_cursor.selected_key, "member_flags")
        self.assertEqual(self.save_data.event_flags, {HIDEOUT_ENABLED, "sub_pc.sylpha.declined"})
        self.assertEqual(self.save_data.departure_locked_character_keys, {"Milia"})
        document = create_save_document(
            save_data=self.save_data, active_party=self.screen.party,
            character_states=self.editor.character_states, inventory=self.inventory, playthrough=True,
        )
        restored = restore_save_document(
            document, character_records=load_mock_character_records(),
            items=load_mock_items(), skills=load_mock_skills(),
        )
        self.assertIn("sub_pc.sylpha.declined", restored.save_data.event_flags)
        self.assertEqual(restored.save_data.hideout_eligible_character_keys, {"Iris"})
        self.assertEqual(restored.save_data.departure_locked_character_keys, {"Milia"})

    def test_debug_recruitment_sets_hideout_flag_before_later_manual_edit(self) -> None:
        self.save_data.event_flags.add(HIDEOUT_ENABLED)
        self.screen.main_cursor.select_key("members")
        self.screen.update(self.confirm())
        for _ in range(5):
            self.screen.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(self.screen.member_cursor.selected_key, "Dain")
        self.screen.update(self.confirm())
        self.screen.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(self.screen.member_cursor.selected_key, "Cress")
        self.screen.update(self.confirm())
        self.assertEqual(self.save_data.hideout_eligible_character_keys, {"Cress"})

        self.screen.update(self.cancel())
        self.screen.main_cursor.select_key("member_flags")
        self.screen.update(self.confirm())
        for _ in range(6):
            self.screen.update(InputState(navigation=Direction.DOWN))
        self.assertEqual(self.screen.flag_menu.cursor.selected_key, ("Cress", 0))
        self.screen.update(self.confirm())
        self.screen.update(self.cancel())
        self.assertEqual(self.save_data.hideout_eligible_character_keys, set())
        self.assertIn("Cress", {member.definition.key for member in self.screen.party})

    def test_encounter_options_wrap_and_persist_after_cancel_and_reopen(self) -> None:
        self.screen.main_cursor.select_key("encounter")
        self.screen.update(self.confirm())
        menu = self.screen.encounter_menu
        self.assertEqual(menu.cursor.targets[0].key, "start")
        self.assertEqual(menu.cursor.selected_key, "start")
        menu.cursor.select_key("monster_level")
        self.assertEqual(menu.state.settings.monster_level, 1)
        menu.update(InputState(navigation=Direction.LEFT))
        self.assertEqual(menu.state.settings.monster_level, "dynamic")
        menu.update(InputState(navigation=Direction.RIGHT))
        self.assertEqual(menu.state.settings.monster_level, 1)
        for _ in range(8):
            menu.update(self.confirm())
        self.assertEqual(menu.state.settings.monster_level, 9)
        for key, expected in (
            ("danger", "high"), ("polarity", "yin"),
            ("allow_demons", True), ("allow_humans", True),
            ("allow_giants", True), ("allow_large_animals", False),
            ("escape_disabled", True),
        ):
            menu.cursor.select_key(key)
            menu.update(self.confirm())
            self.assertEqual(getattr(menu.state.settings, key), expected)
        retained = menu.state.settings
        self.screen.update(self.cancel())
        self.assertIs(self.screen.phase, DebugMenuPhase.MAIN)
        self.assertEqual(self.screen.main_cursor.selected_key, "encounter")
        self.screen.update(self.confirm())
        self.assertEqual(self.screen.encounter_menu.state.settings, retained)
        # A new debug overlay uses the same Game-owned session state.
        other = DebugMenuOverlay(
            editor=self.editor, inventory_system=self.inventory,
            save_data=self.save_data, settings=Settings(),
            fonts=FontResources(), alert=self.alert,
            encounter_state=self.screen.encounter_state,
        )
        self.assertIs(other.encounter_state.settings, retained)

    def test_encounter_start_passes_settings_and_alerts_on_empty_pool(self) -> None:
        callback = Mock(return_value=False)
        self.screen.on_encounter = callback
        self.screen.main_cursor.select_key("encounter")
        self.screen.update(self.confirm())
        self.screen.encounter_menu.cursor.select_key("start")
        self.screen.update(self.confirm())
        callback.assert_called_once_with(self.screen.encounter_state.settings)
        self.alert.start.assert_called_once_with()
        self.assertIs(self.screen.phase, DebugMenuPhase.ENCOUNTER)

    @patch("ui.debug_menu.play_se")
    def test_item_warehouse_acquires_one_without_consuming_its_catalog(
        self, play_se: Mock,
    ) -> None:
        item = self.inventory.catalog_items[0]
        self.screen.main_cursor.select_key("items")

        self.screen.update(self.confirm())

        self.assertIs(self.screen.phase, DebugMenuPhase.ITEMS)
        self.assertIs(self.screen.item_pane, DebugItemPane.WAREHOUSE)
        play_se.assert_not_called()
        self.assertEqual(self.screen.item_cursor.selected_key, item.key)
        self.assertEqual(
            len(self.screen.item_cursor.targets),
            min(13, self.inventory.catalog_count),
        )
        texts = self.screen.item_window.texts
        self.assertIn("もちもの", [placement.text for placement in texts])
        self.assertIn("そうこ", [placement.text for placement in texts])
        self.assertFalse(
            any("∞" in placement.text for placement in texts)
        )
        self.assertFalse(
            any("１こ入手" in placement.text for placement in texts)
        )
        self.assertFalse(any("／" in placement.text for placement in texts))
        self.assertIn(
            (DEBUG_TEXT.item_switch_guide, 52),
            [(placement.text, placement.y) for placement in texts],
        )
        self.assertTrue(
            any(
                placement.text.endswith("：もどる") and placement.y == 52
                for placement in texts
            )
        )

        self.screen.update(self.confirm())

        self.assertEqual(self.inventory.quantity(item), 1)
        play_se.assert_called_once_with("equip_complete")
        self.assertEqual(self.inventory.catalog_items[0], item)
        self.assertIn(item, self.inventory.items)
        self.assertEqual(self.screen.item_cursor.selected_key, item.key)
        self.assertIn(
            ("１", 28, 7),
            [
                (placement.text, placement.x, placement.y)
                for placement in self.screen.item_window.texts
            ],
        )
        self.alert.start.assert_not_called()

    @patch("ui.debug_menu.play_se")
    def test_item_inventory_column_is_read_only_and_can_return_to_main(
        self, play_se: Mock,
    ) -> None:
        item = self.inventory.catalog_items[0]
        self.inventory.add(item)
        self.screen.main_cursor.select_key("items")
        self.screen.update(self.confirm())

        self.screen.update(
            InputState(
                navigation=Direction.LEFT,
                held_direction=Direction.LEFT,
            )
        )

        self.assertIs(self.screen.item_pane, DebugItemPane.INVENTORY)
        self.assertEqual(self.screen.item_cursor.selected_key, item.key)
        self.screen.update(self.confirm())
        self.assertEqual(self.inventory.quantity(item), 1)
        self.alert.start.assert_called_once_with()
        play_se.assert_not_called()

        self.screen.update(self.cancel())
        self.assertIs(self.screen.phase, DebugMenuPhase.MAIN)
        self.assertEqual(self.screen.main_cursor.selected_key, "items")

    @patch("ui.debug_menu.play_se")
    def test_item_warehouse_scrolls_and_rejects_the_shared_stack_limit(
        self, play_se: Mock,
    ) -> None:
        first_item = self.inventory.catalog_items[0]
        for _index in range(self.inventory.stack_limit(first_item)):
            self.assertTrue(self.inventory.add(first_item))
        self.screen.main_cursor.select_key("items")
        self.screen.update(self.confirm())

        self.screen.update(self.confirm())

        self.assertEqual(
            self.inventory.quantity(first_item),
            self.inventory.stack_limit(first_item),
        )
        self.alert.start.assert_called_once_with()
        play_se.assert_not_called()

        for _index in range(13):
            self.screen.update(
                InputState(
                    navigation=Direction.DOWN,
                    held_direction=Direction.DOWN,
                )
            )

        self.assertEqual(self.screen.warehouse_item_index, 13)
        self.assertEqual(self.screen.warehouse_item_scroll_offset, 1)
        self.assertEqual(
            self.screen.item_cursor.selected_key,
            self.inventory.catalog_items[13].key,
        )

    def test_item_warehouse_counts_equipped_copies_toward_the_limit(self) -> None:
        equipped_item = self.editor.party[0].equipment.equipped_items()[0]
        remaining = self.inventory.remaining_capacity(
            equipped_item,
            self.editor.party,
        )
        self.assertTrue(
            self.inventory.add(
                equipped_item,
                remaining,
                members=self.editor.party,
            )
        )
        catalog_index = self.inventory.catalog_items.index(equipped_item)
        self.screen._open_items()
        self.screen.warehouse_item_index = catalog_index
        self.screen.warehouse_item_scroll_offset = max(0, catalog_index - 12)
        self.screen._build_item_window()

        self.screen.update(self.confirm())

        self.assertEqual(
            self.inventory.total_quantity(equipped_item, self.editor.party),
            self.inventory.stack_limit(equipped_item),
        )
        self.alert.start.assert_called_once_with()

    def test_edits_each_members_hp_mp_poison_and_paralysis(self) -> None:
        self.screen.main_cursor.select_key("member_status")
        self.screen.update(self.confirm())

        self.assertIs(
            self.screen.phase,
            DebugMenuPhase.MEMBER_STATUS_LIST,
        )
        self.assertEqual(
            len(self.screen.member_status_list_cursor.targets),
            len(self.screen.party),
        )
        self.screen.update(
            InputState(
                navigation=Direction.DOWN,
                held_direction=Direction.DOWN,
            )
        )
        self.screen.update(self.confirm())
        self.assertIs(self.screen.phase, DebugMenuPhase.MEMBER_STATUS)
        self.assertEqual(self.screen.member_status_key, "Cerion")

        member = self.editor.member("Cerion")
        self.screen.member_status_cursor.select_key("hp")
        self.screen.update(self.confirm())
        self.screen.numeric_cursor.select_key("0")
        self.screen.update(self.confirm())
        self.screen.numeric_cursor.select_key("confirm")
        self.screen.update(self.confirm())
        self.assertEqual(member.hp, 0)
        self.assertIs(self.screen.phase, DebugMenuPhase.MEMBER_STATUS)

        self.screen.member_status_cursor.select_key("mp")
        self.screen.update(self.confirm())
        for digit in str(member.max_mp):
            self.screen.numeric_cursor.select_key(digit)
            self.screen.update(self.confirm())
        self.screen.update(self.confirm())
        self.assertEqual(member.mp, member.max_mp)

        self.screen.member_status_cursor.select_key("poisoned")
        self.screen.update(self.confirm())
        self.screen.member_status_cursor.select_key("paralyzed")
        self.screen.update(self.confirm())
        self.assertTrue(member.poisoned)
        self.assertTrue(member.paralyzed)

        self.screen.member_status_cursor.select_key("poisoned")
        self.screen.update(self.confirm())
        self.screen.member_status_cursor.select_key("paralyzed")
        self.screen.update(self.confirm())
        self.assertFalse(member.poisoned)
        self.assertFalse(member.paralyzed)

    def test_member_status_list_displays_levels_and_signed_experience_offsets(self) -> None:
        fiora, cerion, *_, reserve = self.editor.party
        fiora.internal_level = 49
        cerion.internal_level = 51
        cerion.experience_offset = 3200
        reserve.internal_level = 1
        reserve.experience_offset = -999999

        self.screen.main_cursor.select_key("member_status")
        self.screen.update(self.confirm())

        texts = self.screen.member_status_list_window.texts
        level_header = next(
            text for text in texts if text.text == DEBUG_TEXT.member_internal_level
        )
        offset_header = next(
            text for text in texts if text.text.strip() == DEBUG_TEXT.member_experience_offset
        )
        rows = {(text.x, text.y): text.text.strip() for text in texts}
        targets = self.screen.member_status_list_cursor.targets
        for target, level, offset in (
            (targets[0], "４９", "０"),
            (targets[1], "５１", "＋３２００"),
            (targets[-1], "１", "－９９９９９９"),
        ):
            self.assertEqual(rows[level_header.x, target.y], level)
            self.assertEqual(rows[offset_header.x, target.y], offset)

    def test_member_status_cancel_returns_through_each_parent_screen(self) -> None:
        self.screen.main_cursor.select_key("member_status")
        self.screen.update(self.confirm())
        self.screen.update(self.confirm())
        self.screen.update(self.confirm())
        self.assertIs(self.screen.phase, DebugMenuPhase.NUMBER)

        self.screen.update(self.cancel())
        self.assertIs(self.screen.phase, DebugMenuPhase.MEMBER_STATUS)
        self.assertEqual(self.screen.member_status_cursor.selected_key, "hp")

        self.screen.update(self.cancel())
        self.assertIs(
            self.screen.phase,
            DebugMenuPhase.MEMBER_STATUS_LIST,
        )
        self.screen.update(self.cancel())
        self.assertIs(self.screen.phase, DebugMenuPhase.MAIN)
        self.assertEqual(
            self.screen.main_cursor.selected_key,
            "member_status",
        )

    def test_member_status_shows_read_only_points_for_the_selected_character(self) -> None:
        self.editor.party[1].ability_points = AbilityPoints(11, 25, 99)
        self.screen.main_cursor.select_key("member_status")
        self.screen.update(self.confirm())
        self.screen.member_status_list_cursor.select_key(self.editor.party[1].definition.key)
        self.screen.update(self.confirm())

        window = self.screen.member_status_window
        rows = {text.y: text.text for text in window.texts if text.text.endswith("／１００")}
        self.assertEqual(list(rows.values()), ["１１／１００", "２５／１００", "９９／１００"])
        self.assertFalse(set(rows) & {target.y for target in window.cursor.targets})
        self.screen.update(self.cancel())
        self.screen.member_status_list_cursor.select_key(self.editor.party[0].definition.key)
        self.screen.update(self.confirm())
        window = self.screen.member_status_window
        self.assertEqual(sum(text.text == "０／１００" for text in window.texts), 3)

    def test_adds_and_removes_up_to_two_skills_for_selected_member(self) -> None:
        self.screen.main_cursor.select_key("member_status")
        self.screen.update(self.confirm())
        self.screen.update(self.confirm())
        self.screen.member_status_cursor.select_key("skills")
        self.screen.update(self.confirm())

        self.assertIs(self.screen.phase, DebugMenuPhase.MEMBER_SKILLS)
        self.assertEqual(len(self.screen.member_skill_cursor.targets), 19)
        self.assertEqual(
            self.screen.member_skill_cursor.selected_key,
            "Aim",
        )
        self.assertEqual(
            (
                self.screen.member_skill_cursor.targets[10].x,
                self.screen.member_skill_cursor.targets[10].y,
            ),
            (32, 9),
        )

        member = self.editor.member("Fiora")
        self.screen.update(self.confirm())
        self.assertEqual([skill.key for skill in member.skills], ["Aim"])
        self.screen.update(
            InputState(
                navigation=Direction.DOWN,
                held_direction=Direction.DOWN,
            )
        )
        self.screen.update(self.confirm())
        self.assertEqual(
            [skill.key for skill in member.skills],
            ["Aim", "Hide"],
        )

        self.screen.update(
            InputState(
                navigation=Direction.DOWN,
                held_direction=Direction.DOWN,
            )
        )
        self.screen.update(self.confirm())
        self.assertEqual(
            [skill.key for skill in member.skills],
            ["Aim", "Hide"],
        )
        self.alert.start.assert_called_once_with()

        self.screen.member_skill_cursor.select_key("Hide")
        self.screen.update(self.confirm())
        self.assertEqual([skill.key for skill in member.skills], ["Aim"])

        self.screen.update(self.cancel())
        self.assertIs(self.screen.phase, DebugMenuPhase.MEMBER_STATUS)
        self.assertEqual(
            self.screen.member_status_cursor.selected_key,
            "skills",
        )
        self.assertIn(
            "１／２",
            [placement.text for placement in self.screen.member_status_window.texts],
        )

    def test_edits_weapon_level_and_progress_in_separate_fields(self) -> None:
        self.screen.main_cursor.select_key("member_status")
        for _ in range(2):
            self.screen.update(self.confirm())
        self.screen.member_status_cursor.select_key("proficiencies")
        self.screen.update(self.confirm())

        self.assertIs(self.screen.phase, DebugMenuPhase.MEMBER_PROFICIENCIES)
        window = self.screen.member_proficiency_window
        level_key = (ProficiencyKind.KNIFE, "level")
        progress_key = (ProficiencyKind.KNIFE, "progress")
        self.assertEqual(
            {target.key[0] for target in window.cursor.targets},
            set(ProficiencyKind),
        )
        self.assertEqual(window.cursor.selected_key, level_key)
        self.assertIn(
            ("けん", DISABLED_COLOR),
            [(text.text, text.color) for text in window.texts],
        )
        member = self.editor.member("Fiora")

        self.screen.update(self.confirm())
        self.screen.numeric_cursor.select_key("9")
        for _ in range(2):
            self.screen.update(self.confirm())
        self.alert.start.assert_called_once_with()
        self.assertIs(self.screen.phase, DebugMenuPhase.NUMBER)
        self.assertEqual(member.proficiency(ProficiencyKind.KNIFE).level, 1)
        self.screen.update(self.cancel())
        self.screen.numeric_cursor.select_key("8")
        for _ in range(2):
            self.screen.update(self.confirm())
        self.assertEqual(self.screen.member_proficiency_window.cursor.selected_key, level_key)

        self.screen.update(InputState(navigation=Direction.RIGHT))
        self.assertEqual(self.screen.member_proficiency_window.cursor.selected_key, progress_key)
        self.screen.update(self.confirm())
        for digit in "99":
            self.screen.numeric_cursor.select_key(digit)
            self.screen.update(self.confirm())
        self.screen.update(self.confirm())

        proficiency = member.proficiency(ProficiencyKind.KNIFE)
        self.assertEqual((proficiency.level, proficiency.progress), (8, 99))
        self.assertEqual(self.screen.member_proficiency_window.cursor.selected_key, progress_key)
        self.assertIn("９９", [text.text for text in self.screen.member_proficiency_window.texts])

        self.screen.update(self.confirm())
        self.screen.numeric_cursor.select_key("0")
        self.screen.update(self.confirm())
        self.screen.update(self.cancel())
        self.screen.update(self.cancel())
        self.assertEqual(member.proficiency(ProficiencyKind.KNIFE).progress, 99)
        self.assertEqual(self.screen.member_proficiency_window.cursor.selected_key, progress_key)

        self.screen.update(self.cancel())
        self.assertIs(self.screen.phase, DebugMenuPhase.MEMBER_STATUS)
        self.assertEqual(self.screen.member_status_cursor.selected_key, "proficiencies")

    def test_member_list_contains_all_characters_in_two_columns(self) -> None:
        self.screen._open_members()
        self.assertEqual(
            [target.key for target in self.screen.member_cursor.targets],
            [definition.key for definition in self.editor.candidate_definitions],
        )
        self.assertEqual(self.screen.member_cursor.selected_key, "Fiora")
        self.assertEqual(
            (
                self.screen.member_cursor.targets[0].x,
                self.screen.member_cursor.targets[0].y,
            ),
            (4, 9),
        )
        self.assertEqual(
            (
                self.screen.member_cursor.targets[10].x,
                self.screen.member_cursor.targets[10].y,
            ),
            (32, 9),
        )

        self.screen.update(
            InputState(
                navigation=Direction.RIGHT,
                held_direction=Direction.RIGHT,
            )
        )

        self.assertEqual(
            self.screen.member_cursor.selected_key,
            self.editor.candidate_definitions[10].key,
        )

    def test_fiora_and_seventh_total_member_are_rejected(self) -> None:
        self.screen._open_members()
        self.screen.update(self.confirm())
        self.alert.start.assert_called_once_with()

        cress_index = next(
            index
            for index, definition in enumerate(self.editor.candidate_definitions)
            if definition.key == "Cress"
        )
        self.screen.member_index = cress_index
        self.screen._toggle_selected_member()
        self.assertEqual(self.editor.other_member_count, 5)
        self.assertEqual(self.alert.start.call_count, 2)

    def test_member_list_distinguishes_membership_history(self) -> None:
        cerion = self.editor.member("Cerion")
        self.editor.toggle_member("Cerion")
        self.screen._open_members()
        texts = [placement.text for placement in self.screen.member_window.texts]

        self.assertIn(DEBUG_TEXT.member_legend, texts)
        self.assertIn("●", texts)
        self.assertIn("○", texts)
        self.assertEqual(texts.count("△"), 1)

        self.editor.toggle_member("Cerion")
        self.assertIs(self.editor.member("Cerion"), cerion)

    def test_can_remove_every_member_except_fiora(self) -> None:
        self.screen._open_members()

        for key in ("Cerion", "Alvan", "Ragna", "Elika", "Dain"):
            self.screen.member_index = next(
                index
                for index, definition in enumerate(
                    self.editor.candidate_definitions
                )
                if definition.key == key
            )
            self.screen._toggle_selected_member()

        self.assertEqual(self.editor.other_member_count, 0)
        self.assertEqual(
            [member.definition.key for member in self.editor.party],
            ["Fiora"],
        )
        self.alert.start.assert_not_called()

    def test_teleport_list_requests_the_selected_visited_site(self) -> None:
        on_teleport = Mock(return_value=True)
        screen = DebugMenuOverlay(
            editor=self.editor,
            inventory_system=self.inventory,
            save_data=self.save_data,
            settings=Settings(),
            fonts=FontResources(),
            alert=self.alert,
            teleport_targets=(
                DebugTeleportTarget("fairy_village", "妖精の里"),
                DebugTeleportTarget("sample_cave", "サンプルの洞窟"),
            ),
            on_teleport=on_teleport,
        )
        screen.main_cursor.select_key("teleport")

        screen.update(self.confirm())
        self.assertIs(screen.phase, DebugMenuPhase.TELEPORT)
        self.assertEqual(screen.teleport_cursor.selected_key, "fairy_village")
        self.assertIs(
            screen.teleport_texts.font,
            screen.fonts.font_for(Language.JAPANESE),
        )
        with patch("ui.window.Window.draw", autospec=True) as draw:
            screen.draw()
        self.assertEqual(draw.call_args_list, [call(screen.main_window), call(screen.teleport_window)])

        screen.update(
            InputState(
                navigation=Direction.DOWN,
                held_direction=Direction.DOWN,
            )
        )
        self.assertEqual(screen.teleport_cursor.selected_key, "sample_cave")
        screen.update(self.confirm())

        on_teleport.assert_called_once_with("sample_cave")
        self.alert.start.assert_not_called()

    def test_empty_teleport_list_alerts_and_can_return_to_main(self) -> None:
        self.screen.main_cursor.select_key("teleport")
        self.screen.update(self.confirm())

        self.assertIs(self.screen.phase, DebugMenuPhase.TELEPORT)
        self.assertIsNone(self.screen.teleport_cursor)
        self.screen.update(self.confirm())
        self.alert.start.assert_called_once_with()

        self.screen.update(self.cancel())
        self.assertIs(self.screen.phase, DebugMenuPhase.MAIN)
        self.assertEqual(self.screen.main_cursor.selected_key, "teleport")

    def test_teleport_list_scrolls_beyond_the_visible_rows(self) -> None:
        targets = tuple(
            DebugTeleportTarget(f"site_{index}", f"拠点{index}")
            for index in range(15)
        )
        screen = DebugMenuOverlay(
            editor=self.editor,
            inventory_system=self.inventory,
            save_data=self.save_data,
            settings=Settings(),
            fonts=FontResources(),
            alert=self.alert,
            teleport_targets=targets,
            on_teleport=Mock(return_value=True),
        )
        screen.main_cursor.select_key("teleport")
        screen.update(self.confirm())

        for _index in range(13):
            screen.update(
                InputState(
                    navigation=Direction.DOWN,
                    held_direction=Direction.DOWN,
                )
            )

        self.assertEqual(screen.teleport_index, 13)
        self.assertEqual(screen.teleport_scroll_offset, 1)
        self.assertEqual(screen.teleport_cursor.selected_key, "site_13")
        self.assertEqual(len(screen.teleport_cursor.targets), 13)

    def test_shop_list_opens_the_selected_production_shop(self) -> None:
        on_shop = Mock(return_value=True)
        screen = DebugMenuOverlay(
            editor=self.editor,
            inventory_system=self.inventory,
            save_data=self.save_data,
            settings=Settings(),
            fonts=FontResources(),
            alert=self.alert,
            shop_targets=(
                DebugShopTarget("FAIRY_HAMLET_ITEMS", "FAIRY_HAMLET_ITEMS"),
                DebugShopTarget("SILVALIA_ARMORY", "SILVALIA_ARMORY"),
            ),
            on_shop=on_shop,
        )
        screen.main_cursor.select_key("shop")

        screen.update(self.confirm())

        self.assertIs(screen.phase, DebugMenuPhase.SHOP)
        self.assertEqual(screen.shop_cursor.selected_key, "FAIRY_HAMLET_ITEMS")
        screen.update(
            InputState(
                navigation=Direction.DOWN,
                held_direction=Direction.DOWN,
            )
        )
        screen.update(self.confirm())

        on_shop.assert_called_once_with("SILVALIA_ARMORY")
        self.alert.start.assert_not_called()

    def test_empty_shop_list_alerts_and_can_return_to_main(self) -> None:
        self.screen.main_cursor.select_key("shop")
        self.screen.update(self.confirm())

        self.assertIs(self.screen.phase, DebugMenuPhase.SHOP)
        self.assertIsNone(self.screen.shop_cursor)
        self.screen.update(self.confirm())
        self.alert.start.assert_called_once_with()

        self.screen.update(self.cancel())
        self.assertIs(self.screen.phase, DebugMenuPhase.MAIN)
        self.assertEqual(self.screen.main_cursor.selected_key, "shop")

    def test_debug_text_is_japanese_only_and_formats_member_count(self) -> None:
        self.assertIsInstance(DEBUG_TEXT, DebugText)
        self.assertEqual(DEBUG_TEXT.title, "デバッグメニュー")
        self.assertEqual(DEBUG_TEXT.member_count(0), "フィオラ＋０にん")
        self.assertEqual(DEBUG_TEXT.party_member_count(6), "６にん")
        self.assertEqual(DEBUG_TEXT.member_status, "メンバー状態")
        self.assertEqual(DEBUG_TEXT.skill_count(2), "２／２")
        self.assertEqual(DEBUG_TEXT.items, "アイテム")
        self.assertEqual(DEBUG_TEXT.item_count(2), "２しゅ")
        self.assertEqual(DEBUG_TEXT.item_inventory, "もちもの")
        self.assertEqual(DEBUG_TEXT.item_warehouse, "そうこ")
        self.assertEqual(DEBUG_TEXT.teleport_count(2), "２かしょ")
        self.assertEqual(DEBUG_TEXT.shop, "ショップ")
        self.assertEqual(DEBUG_TEXT.shop_count(13), "１３けん")


if __name__ == "__main__":
    unittest.main()
