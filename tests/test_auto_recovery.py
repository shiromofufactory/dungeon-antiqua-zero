from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from functools import partial
import unittest
from unittest.mock import Mock, patch

from tests.game_data_fixtures import (
    FIXTURE_DIR,
    load_mock_character_records,
    load_mock_items,
    load_mock_party,
    load_mock_skills,
    load_mock_spells,
)
from battle_magic import member_spell_ability, resolve_healing
from event_flags import PARTY_MAGIC_BOOSTED, REVIVE2_UNSEALED
from field import FieldPosition
from input import Direction, InputButton, InputState
from member import ProficiencyKind
from resources import FontResources
from spell import SpellType
from state import AutoRecoveryConfig, AutoRecoveryMethod, Language, SaveData, Settings
from systems.auto_recovery import (
    RecoveryResult,
    eligible_healer_keys,
    execute_auto_recovery,
    next_recovery_step,
    valid_config_for_party,
)
from systems.inventory import InventorySystem
from systems.spell_progression import MenuSpellProficiencyGrowth
from systems.save import (
    SaveSystemError,
    create_save_document,
    restore_save_document,
)
from text_catalog import TextCatalog
from ui.auto_recovery import AutoRecoveryOverlay
from ui.spell_proficiency import (
    PROFICIENCY_ANIMATION_FRAME_COUNT,
    spell_proficiency_text,
)


class AutoRecoveryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.items = load_mock_items()
        cls.skills = load_mock_skills()
        cls.spells = load_mock_spells()
        cls.texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")

    def setUp(self) -> None:
        self.party = load_mock_party(self.items, self.skills)

    def test_auto_recovery_requires_an_unlocked_revive2_and_sacred_level_nine(self) -> None:
        fiora, cerion = self.party[:2]
        fiora.hp = 0
        revive = self.spells["REVIVE2"]
        cerion.mp = revive.mp
        sacred = cerion.proficiency(ProficiencyKind.SACRED)
        cerion.proficiency(ProficiencyKind.SPEAR).level = 9
        inventory = InventorySystem(self.items)
        spells = {revive.key: revive}
        config = AutoRecoveryConfig(60, AutoRecoveryMethod.ITEMS_SPELLS)
        sacred.level, sacred.progress = 8, 99
        self.assertIsNone(next_recovery_step(
            (fiora, cerion), spells, inventory, config, event_spell_keys={revive.key},
        ))
        sacred.add_progress(1)
        self.assertIsNone(next_recovery_step((fiora, cerion), spells, inventory, config))
        with patch("ui.auto_recovery.play_se"), patch("ui.window.pyxel"):
            overlay = AutoRecoveryOverlay(
                party=(fiora, cerion), spells=spells, items=self.items,
                inventory=inventory, save_data=SaveData(event_flags={REVIVE2_UNSEALED}),
                settings=Settings(), texts=self.texts, fonts=FontResources(),
                faces=Mock(), palette_shifter=Mock(),
            )
            overlay.cursor.select_key("execute")
            overlay.update(InputState(confirm=InputButton(triggered=True, held=True)))

        self.assertGreater(fiora.hp, 0)
        self.assertEqual(fiora.hp, fiora.max_hp)
        self.assertEqual(cerion.mp, 0)
        self.assertEqual((sacred.level, sacred.progress), (9, 8))

    def test_threshold_is_strict_and_includes_reserve(self) -> None:
        reserve = self.party[5]
        reserve.hp = (reserve.max_hp * 60 + 99) // 100
        inventory = InventorySystem(self.items, {"POTION": 3})
        config = AutoRecoveryConfig(60, AutoRecoveryMethod.ITEMS_SPELLS)
        self.assertIsNone(next_recovery_step(self.party, self.spells, inventory, config))
        reserve.hp -= 1
        step = next_recovery_step(self.party, self.spells, inventory, config)
        self.assertIsNotNone(step)
        self.assertEqual(step.target_index, 5)

    def test_trial_clear_preserves_spell_selection_and_recovery(self) -> None:
        healer, target = self.party[1], self.party[5]
        healer.proficiency(ProficiencyKind.SACRED).level = 7
        spells = {
            key: replace(self.spells[key], intensity=intensity)
            for key, intensity in (("HEALING1", 2), ("HEALING2", 5))
        }
        healer.mp = spells["HEALING2"].mp
        inventory = InventorySystem(self.items)
        party = (healer, target)
        config = AutoRecoveryConfig(60, AutoRecoveryMethod.SPELLS)
        target.max_hp, target.hp = 100, 60
        target.mp = 0
        # Make the cheaper spell fall one HP short of the threshold.
        base = resolve_healing(
            intensity=spells["HEALING1"].intensity,
            ability=member_spell_ability(
                magic=healer.adjusted_abilities.magic, internal_level=healer.internal_level,
            ),
            current_hp=target.hp, max_hp=target.max_hp, random_factor=0.5,
        ).amount
        target.hp = 60 - base - 1
        self.assertEqual(next_recovery_step(party, spells, inventory, config).spell.key, "HEALING2")

        with (
            patch("ui.auto_recovery.play_se"),
            patch("ui.window.pyxel"),
            patch(
                "ui.auto_recovery.execute_auto_recovery",
                new=partial(execute_auto_recovery, random_factor=lambda: 0.5),
            ),
        ):
            overlay = AutoRecoveryOverlay(
                party=party, spells=spells, items=self.items, inventory=inventory,
                save_data=SaveData(event_flags={PARTY_MAGIC_BOOSTED}, auto_recovery=config),
                settings=Settings(), texts=self.texts, fonts=FontResources(),
                faces=Mock(), palette_shifter=Mock(),
            )
            overlay.cursor.select_key("execute")
            overlay.update(InputState(confirm=InputButton(triggered=True, held=True)))

        self.assertEqual(overlay.result.actions, 1)
        self.assertEqual(healer.mp, 0)
        expected = resolve_healing(
            intensity=spells["HEALING2"].intensity,
            ability=member_spell_ability(
                magic=healer.adjusted_abilities.magic, internal_level=healer.internal_level,
            ),
            current_hp=60 - base - 1, max_hp=target.max_hp, random_factor=0.5,
        ).amount
        self.assertEqual(target.hp, 60 - base - 1 + expected)

    def test_item_first_cures_and_heals_reserve_and_reports_consumption(self) -> None:
        reserve = self.party[5]
        reserve.hp = 20
        reserve.poisoned = True
        inventory = InventorySystem(self.items, {"POTION": 3, "REMEDY": 1})
        result = execute_auto_recovery(
            self.party,
            self.spells,
            inventory,
            AutoRecoveryConfig(80, AutoRecoveryMethod.ITEMS_SPELLS),
            random_factor=lambda: 0.5,
        )
        self.assertFalse(reserve.poisoned)
        self.assertGreaterEqual(reserve.hp * 100, reserve.max_hp * 80)
        self.assertEqual(result.items_used["REMEDY"], 1)
        self.assertGreater(result.items_used["POTION"], 0)
        self.assertEqual(inventory.quantity("REMEDY"), 0)
        self.assertIn(5, result.hp_recovered)
        self.assertEqual(result.mp_spent, set())

    def test_selected_healer_casts_first_and_grows_proficiency(self) -> None:
        self.party[5].hp = 20
        healer = self.party[1]
        proficiency = healer.proficiency(ProficiencyKind.SACRED)
        before = proficiency.progress
        before_total = proficiency.level * 100 + before
        inventory = InventorySystem(self.items, {"POTION": 3})
        config = AutoRecoveryConfig(60, AutoRecoveryMethod.SPELLS, healer.definition.key)
        step = next_recovery_step(self.party, self.spells, inventory, config)
        self.assertEqual(step.caster_index, 1)
        result = execute_auto_recovery(
            self.party, self.spells, inventory, config, random_factor=lambda: 0.5
        )
        self.assertGreater(result.actions, 0)
        self.assertEqual(result.items_used, {})
        self.assertEqual(inventory.quantity("POTION"), 3)
        self.assertGreater(healer.proficiency(ProficiencyKind.SACRED).progress, before)
        self.assertIn(5, result.hp_recovered)
        self.assertIn(1, result.mp_spent)
        self.assertEqual(result.proficiency_growths[1].before_total, before_total)
        self.assertEqual(
            result.proficiency_growths[1].after_total,
            proficiency.level * 100 + proficiency.progress,
        )

    @patch("ui.auto_recovery.play_se")
    def test_auto_recovery_caps_growth_then_still_heals_without_growth_animation(self, _play_se: Mock) -> None:
        for limit in (2, 4):
            with self.subTest(limit=limit):
                party = load_mock_party(self.items, self.skills)
                healer, target = party[1], party[5]
                sacred = healer.proficiency(ProficiencyKind.SACRED)
                sacred.level, sacred.progress = limit, 98
                healer.proficiency(ProficiencyKind.MYSTIC).level = limit
                healer.mp = healer.max_mp = 255
                target.hp = 1
                fonts = Mock()
                fonts.baseline_offset_for.return_value = 0
                overlay = AutoRecoveryOverlay(
                    party=party, spells=self.spells, items=self.items,
                    inventory=InventorySystem(self.items),
                    save_data=SaveData(auto_recovery=AutoRecoveryConfig(
                        100, AutoRecoveryMethod.SPELLS, healer.definition.key
                    )),
                    settings=Settings(), texts=self.texts, fonts=fonts, faces=Mock(),
                    proficiency_level_limit=limit,
                )
                confirm = InputState(confirm=InputButton(True, True))
                overlay.update(confirm)
                self.assertGreater(overlay.result.actions, 0)
                self.assertEqual(target.hp, target.max_hp)
                self.assertEqual((sacred.level, sacred.progress), (limit, 99))
                self.assertEqual(overlay.result.proficiency_growths[1].applied_amount, 1)
                for _frame in range(PROFICIENCY_ANIMATION_FRAME_COUNT + 1):
                    overlay.update(InputState())
                target.hp = target.max_hp - 1
                overlay.update(confirm)
                self.assertEqual(target.hp, target.max_hp)
                self.assertEqual(overlay.result.proficiency_growths, {})
                self.assertEqual(overlay.proficiency_windows, {})

    def test_multiple_casts_use_reserve_weapon_level_and_recalculate_after_level_up(self) -> None:
        self.party[0].poisoned = self.party[5].poisoned = True
        healer = self.party[1]
        proficiency = healer.proficiency(ProficiencyKind.SACRED)
        proficiency.level, proficiency.progress = 2, 96
        self.party[5].proficiency(ProficiencyKind.AXE).level = 5
        result = execute_auto_recovery(
            self.party,
            {"CURE": self.spells["CURE"]},
            InventorySystem(self.items),
            AutoRecoveryConfig(100, AutoRecoveryMethod.SPELLS, healer.definition.key),
        )
        self.assertEqual(result.actions, 2)
        self.assertEqual(tuple(result.proficiency_growths), (1,))
        growth = result.proficiency_growths[1]
        self.assertEqual((growth.before_total, growth.after_total), (296, 305))
        self.assertEqual((proficiency.level, proficiency.progress), (3, 5))

    def test_cure_without_hp_gain_does_not_mark_hp_as_recovered(self) -> None:
        self.party[0].poisoned = True
        result = execute_auto_recovery(
            self.party,
            self.spells,
            InventorySystem(self.items, {"REMEDY": 1}),
            AutoRecoveryConfig(60, AutoRecoveryMethod.ITEMS_SPELLS),
        )
        self.assertEqual(result.actions, 1)
        self.assertEqual(result.hp_recovered, set())
        self.assertEqual(result.mp_spent, set())

    def test_unusable_selected_healer_falls_back_and_departure_resets_choice(self) -> None:
        self.party[5].hp = 20
        self.party[1].mp = 0
        config = AutoRecoveryConfig(60, AutoRecoveryMethod.SPELLS, "Cerion")
        step = next_recovery_step(
            self.party, self.spells, InventorySystem(self.items), config
        )
        self.assertIsNotNone(step)
        self.assertNotEqual(step.caster_index, 1)
        self.assertEqual(
            eligible_healer_keys(self.party), ("Cerion", "Alvan", "Dain")
        )
        self.assertIsNone(
            valid_config_for_party(config, self.party[2:]).healer_key
        )

    def test_save_roundtrip_and_old_save_default(self) -> None:
        config = AutoRecoveryConfig(90, AutoRecoveryMethod.ITEMS_SPELLS, "Cerion")
        save_data = SaveData(auto_recovery=config)
        document = create_save_document(
            save_data=save_data,
            active_party=self.party[:2],
            character_states={member.definition.key: member for member in self.party[:2]},
            inventory=InventorySystem(self.items),
            map_id="worldmap",
            position=FieldPosition(17, 39),
            facing=Direction.DOWN,
            saved_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        restored = restore_save_document(
            document,
            character_records=load_mock_character_records(),
            items=self.items,
            skills=self.skills,
        )
        self.assertEqual(restored.save_data.auto_recovery, config)
        document.pop("auto_recovery")
        legacy = restore_save_document(
            document,
            character_records=load_mock_character_records(),
            items=self.items,
            skills=self.skills,
        )
        self.assertEqual(legacy.save_data.auto_recovery, AutoRecoveryConfig())
        document["auto_recovery"] = {
            "threshold": 90,
            "method": "items_spells",
            "healer_key": "Fiora",
        }
        ineligible = restore_save_document(
            document,
            character_records=load_mock_character_records(),
            items=self.items,
            skills=self.skills,
        )
        self.assertIsNone(ineligible.save_data.auto_recovery.healer_key)
        document["auto_recovery"] = {"threshold": 65, "method": "spells", "healer_key": None}
        with self.assertRaises(SaveSystemError):
            restore_save_document(
                document,
                character_records=load_mock_character_records(),
                items=self.items,
                skills=self.skills,
            )

    def test_overlay_has_six_faces_without_member_names(self) -> None:
        fonts = Mock()
        fonts.baseline_offset_for.return_value = 0
        overlay = AutoRecoveryOverlay(
            party=self.party,
            spells=self.spells,
            items=self.items,
            inventory=InventorySystem(self.items),
            save_data=SaveData(),
            settings=Settings(),
            texts=self.texts,
            fonts=fonts,
            faces=Mock(),
        )
        self.assertEqual(len(overlay.party_window.texts), 16)
        self.assertEqual(overlay.cursor.selected_key, "execute")
        self.assertEqual(
            [(text.x, text.y) for text in overlay.settings_window.texts if text.text == "："],
            [(30, 2), (30, 5), (30, 8)],
        )
        self.assertEqual(
            [text.x for text in overlay.party_window.texts if "／" in text.text],
            [10, 10, 27, 27, 44, 44, 10, 10, 27, 27, 44, 44],
        )
        self.assertEqual(
            [text.x for text in overlay.party_window.texts if text.text in ("ＨＰ", "ＭＰ")],
            [4, 4, 4, 4],
        )
        self.assertEqual(
            sum(text.text == "ＨＰ" for text in overlay.party_window.texts), 2
        )
        self.assertEqual(
            sum(text.text == "ＭＰ" for text in overlay.party_window.texts), 2
        )
        self.assertEqual(
            (overlay.settings_window.x, overlay.settings_window.y,
             overlay.settings_window.width, overlay.settings_window.height),
            (0, 0, 64, 16),
        )
        self.assertEqual(
            (overlay.guide_window.x, overlay.guide_window.y,
             overlay.guide_window.width, overlay.guide_window.height),
            (0, 16, 64, 10),
        )
        self.assertEqual(
            (overlay.party_window.x, overlay.party_window.y,
             overlay.party_window.width, overlay.party_window.height),
            (0, 26, 64, 34),
        )
        with patch.object(overlay.settings_window, "draw"), patch.object(overlay.guide_window, "draw"), patch.object(overlay.party_window, "draw"):
            with patch("ui.auto_recovery.draw_member_face_at") as draw_face:
                overlay.draw()
        self.assertEqual(
            [(call.kwargs["x"], call.kwargs["y"]) for call in draw_face.call_args_list],
            [(52, 112), (120, 112), (188, 112),
             (52, 176), (120, 176), (188, 176)],
        )

    def test_confirm_on_setting_selects_execute_without_changing_value(self) -> None:
        fonts = Mock()
        fonts.baseline_offset_for.return_value = 0
        save_data = SaveData()
        overlay = AutoRecoveryOverlay(
            party=self.party,
            spells=self.spells,
            items=self.items,
            inventory=InventorySystem(self.items),
            save_data=save_data,
            settings=Settings(),
            texts=self.texts,
            fonts=fonts,
            faces=Mock(),
        )
        original = save_data.auto_recovery
        for key in ("threshold", "method", "healer"):
            with self.subTest(key=key):
                overlay.cursor.select_key(key)
                overlay.update(InputState(confirm=InputButton(True, True)))
                self.assertEqual(overlay.cursor.selected_key, "execute")
                self.assertEqual(save_data.auto_recovery, original)
                self.assertIn("せっていないように", overlay.guide_window.texts[0].text)

        overlay.cursor.select_key("threshold")
        overlay.update(InputState(navigation=Direction.RIGHT))
        self.assertEqual(save_data.auto_recovery.threshold, 90)

    def test_healer_selection_shows_the_selected_members_sacred_proficiency(self) -> None:
        healer = self.party[1]
        sacred = healer.proficiency(ProficiencyKind.SACRED)
        sacred.level, sacred.progress = 8, 7
        overlay = AutoRecoveryOverlay(
            party=self.party[:2],
            spells=self.spells,
            items=self.items,
            inventory=InventorySystem(self.items),
            save_data=SaveData(),
            settings=Settings(),
            texts=self.texts,
            fonts=FontResources(),
            faces=Mock(),
        )
        overlay.cursor.select_key("healer")
        balance = self.texts.text("auto_recovery.healer.balance", overlay.localizer)
        name = healer.definition.localized_name(overlay.localizer)
        for direction, expected in (
            (Direction.RIGHT, f"{name}　%SACRED%８－０７"),
            (Direction.LEFT, balance),
        ):
            overlay.update(InputState(navigation=direction))
            self.assertEqual(
                [text.text for text in overlay.settings_window.texts if (text.x, text.y) == (34, 8)],
                [expected],
            )

    def test_no_action_message_distinguishes_need_from_available_recovery(self) -> None:
        cases = (
            ("no need", AutoRecoveryMethod.SPELLS_ITEMS, {}, None),
            ("no MP", AutoRecoveryMethod.SPELLS, {"POTION": 1}, "injured"),
            ("no potion", AutoRecoveryMethod.ITEMS_SPELLS, {}, "injured"),
            ("no remedy", AutoRecoveryMethod.ITEMS_SPELLS, {}, "poisoned"),
            ("no revival", AutoRecoveryMethod.SPELLS_ITEMS, {}, "dead"),
        )
        fonts = Mock()
        fonts.baseline_offset_for.return_value = 0
        for name, method, item_counts, condition in cases:
            with self.subTest(name=name):
                party = load_mock_party(self.items, self.skills)
                for member in party:
                    member.mp = 0
                target = party[-1]
                if condition == "injured":
                    target.hp = 1
                elif condition == "poisoned":
                    target.poisoned = True
                elif condition == "dead":
                    target.hp = 0
                overlay = AutoRecoveryOverlay(
                    party=party,
                    spells=self.spells,
                    items=self.items,
                    inventory=InventorySystem(self.items, item_counts),
                    save_data=SaveData(auto_recovery=AutoRecoveryConfig(90, method)),
                    settings=Settings(language=Language.JAPANESE),
                    texts=self.texts,
                    fonts=fonts,
                    faces=Mock(),
                )

                overlay.update(InputState(confirm=InputButton(True, True)))

                self.assertEqual(overlay.result.actions, 0)
                expected = (
                    "かいふくの　ひつようはありません"
                    if condition is None
                    else "じっこうできる　かいふくしゅだんが　ありません"
                )
                self.assertEqual(
                    [line.text for line in overlay.guide_window.texts], [expected]
                )

    def test_result_shows_only_items_actually_used(self) -> None:
        fonts = Mock()
        fonts.baseline_offset_for.return_value = 0
        overlay = AutoRecoveryOverlay(
            party=self.party[:2],
            spells=self.spells,
            items=self.items,
            inventory=InventorySystem(self.items, {"POTION": 2}),
            save_data=SaveData(),
            settings=Settings(),
            texts=self.texts,
            fonts=fonts,
            faces=Mock(),
        )
        overlay.result = RecoveryResult(actions=1)
        overlay._refresh()
        self.assertEqual(overlay.guide_window.texts, ())
        overlay.result = RecoveryResult(
            actions=1, items_used={"POTION": 1}, recovery_needed=True
        )
        overlay._refresh()
        self.assertEqual(len(overlay.guide_window.texts), 1)
        self.assertIn("きずぐすり", overlay.guide_window.texts[0].text)
        overlay._start_proficiency_animation()
        self.assertEqual(overlay.proficiency_windows, {})

    def test_item_usage_message_matches_da2_in_all_languages(self) -> None:
        expected = {
            Language.JAPANESE: "きずぐすりを　１こ　つかった（のこり　２こ）",
            Language.ENGLISH: "１　ＰＯＴＩＯＮｓ　ｕｓｅｄ（２　ｌｅｆｔ）",
            Language.SIMPLIFIED_CHINESE: "使用了１个ＰＯＴＩＯＮ（剩余２个）",
        }
        for language, message in expected.items():
            with self.subTest(language=language):
                fonts = Mock()
                fonts.baseline_offset_for.return_value = 0
                overlay = AutoRecoveryOverlay(
                    party=self.party[:2],
                    spells=self.spells,
                    items=self.items,
                    inventory=InventorySystem(self.items, {"POTION": 2}),
                    save_data=SaveData(),
                    settings=Settings(language=language),
                    texts=self.texts,
                    fonts=fonts,
                    faces=Mock(),
                )
                overlay.result = RecoveryResult(actions=1, items_used={"POTION": 1})
                overlay._refresh()
                self.assertEqual(overlay.guide_window.texts[0].text, message)

    def test_overlay_omits_empty_second_row_labels(self) -> None:
        fonts = Mock()
        fonts.baseline_offset_for.return_value = 0
        overlay = AutoRecoveryOverlay(
            party=self.party[:2],
            spells=self.spells,
            items=self.items,
            inventory=InventorySystem(self.items),
            save_data=SaveData(),
            settings=Settings(),
            texts=self.texts,
            fonts=fonts,
            faces=Mock(),
        )
        self.assertEqual(len(overlay.party_window.texts), 6)
        self.assertEqual(
            [text.text for text in overlay.party_window.texts[:2]], ["ＨＰ", "ＭＰ"]
        )
        self.assertEqual(
            [text.x for text in overlay.party_window.texts if text.text in ("ＨＰ", "ＭＰ")],
            [12, 12],
        )
        self.assertEqual(
            [text.x for text in overlay.party_window.texts if "／" in text.text],
            [18, 18, 35, 35],
        )
        with patch.object(overlay.settings_window, "draw"), patch.object(overlay.guide_window, "draw"), patch.object(overlay.party_window, "draw"):
            with patch("ui.auto_recovery.draw_member_face_at") as draw_face:
                overlay.draw()
        self.assertEqual(
            [(call.kwargs["x"], call.kwargs["y"]) for call in draw_face.call_args_list],
            [(84, 112), (152, 112)],
        )

    def test_overlay_colors_only_changed_current_hp_and_mp(self) -> None:
        fonts = Mock()
        fonts.baseline_offset_for.return_value = 0
        overlay = AutoRecoveryOverlay(
            party=self.party[:2],
            spells=self.spells,
            items=self.items,
            inventory=InventorySystem(self.items),
            save_data=SaveData(),
            settings=Settings(),
            texts=self.texts,
            fonts=fonts,
            faces=Mock(),
        )
        overlay.result = RecoveryResult(actions=1, hp_recovered={0}, mp_spent={1})
        overlay._refresh()
        values = [text.text for text in overlay.party_window.texts if "／" in text.text]
        self.assertIn("%COL_POSITIVE%", values[0])
        self.assertIn("%COL_BLUE%", values[3])
        self.assertTrue(values[0].split("／")[0].endswith("%COL_END%"))
        self.assertTrue(values[3].split("／")[0].endswith("%COL_END%"))
        self.assertNotIn("%COL_", values[1] + values[2])
        overlay.result = None
        overlay._refresh()
        self.assertFalse(any("%COL_" in text.text for text in overlay.party_window.texts))

    @patch("ui.auto_recovery.play_se")
    def test_spell_recovery_animates_proficiency_above_caster_hp(
        self, play_se: Mock
    ) -> None:
        self.party[0].hp = 1
        healer = self.party[1]
        fonts = Mock()
        fonts.baseline_offset_for.return_value = 0
        overlay = AutoRecoveryOverlay(
            party=self.party[:2],
            spells=self.spells,
            items=self.items,
            inventory=InventorySystem(self.items),
            save_data=SaveData(
                auto_recovery=AutoRecoveryConfig(
                    100, AutoRecoveryMethod.SPELLS, healer.definition.key
                )
            ),
            settings=Settings(),
            texts=self.texts,
            fonts=fonts,
            faces=Mock(),
        )
        overlay.settings_window.open_immediately()
        overlay.update(InputState(confirm=InputButton(True, True)))
        self.assertIsNotNone(overlay.result)
        growth = overlay.result.proficiency_growths[1]
        window = overlay.proficiency_windows[1]
        self.assertEqual((window.x, window.y, window.width, window.height), (35, 29, 14, 7))
        self.assertEqual(
            window.texts[0].text,
            spell_proficiency_text(SpellType.SACRED, growth.before_total),
        )
        self.assertFalse(overlay.update(InputState(cancel=InputButton(True, True))))
        for _frame in range(PROFICIENCY_ANIMATION_FRAME_COUNT - 1):
            overlay.update(InputState())
        self.assertEqual(
            window.texts[0].text,
            spell_proficiency_text(SpellType.SACRED, growth.after_total),
        )
        name = healer.definition.localized_name(overlay.localizer)
        current_proficiency = spell_proficiency_text(SpellType.SACRED, growth.after_total)
        self.assertIn(
            f"{name}　{current_proficiency}",
            [text.text for text in overlay.settings_window.texts],
        )
        overlay.update(InputState())
        self.assertIn(1, overlay.proficiency_windows)
        overlay.update(InputState(navigation=Direction.UP))
        self.assertEqual(overlay.proficiency_windows, {})
        self.assertIsNone(overlay.result)
        play_se.assert_called_once()

    def test_proficiency_windows_follow_casters_in_both_rows(self) -> None:
        fonts = Mock()
        fonts.baseline_offset_for.return_value = 0
        overlay = AutoRecoveryOverlay(
            party=self.party,
            spells=self.spells,
            items=self.items,
            inventory=InventorySystem(self.items),
            save_data=SaveData(),
            settings=Settings(),
            texts=self.texts,
            fonts=fonts,
            faces=Mock(),
        )
        overlay.result = RecoveryResult(
            actions=2,
            proficiency_growths={
                1: MenuSpellProficiencyGrowth(ProficiencyKind.SACRED, 184, 187),
                5: MenuSpellProficiencyGrowth(ProficiencyKind.SACRED, 196, 201),
            },
        )
        overlay._start_proficiency_animation()
        self.assertEqual(
            [(window.x, window.y) for window in overlay.proficiency_windows.values()],
            [(27, 29), (44, 45)],
        )
        self.assertEqual(
            [window.texts[0].text for window in overlay.proficiency_windows.values()],
            ["%SACRED%１－８４", "%SACRED%１－９６"],
        )

    def test_level_growth_stays_green_and_announces_new_spell(self) -> None:
        level_up_jingle = Mock()
        overlay = AutoRecoveryOverlay(
            party=self.party,
            spells=self.spells,
            items=self.items,
            inventory=InventorySystem(self.items),
            save_data=SaveData(),
            settings=Settings(),
            texts=self.texts,
            fonts=FontResources(),
            faces=Mock(),
            on_spell_level_up=level_up_jingle,
        )
        overlay.result = RecoveryResult(
            actions=1,
            proficiency_growths={
                1: MenuSpellProficiencyGrowth(ProficiencyKind.SACRED, 196, 201)
            },
        )
        overlay._start_proficiency_animation()
        for _frame in range(PROFICIENCY_ANIMATION_FRAME_COUNT + 1):
            overlay.update(InputState())
        self.assertIn(
            "%SACRED%%COL_POSITIVE%２－０１%COL_END%",
            overlay.proficiency_windows[1].texts[0].text,
        )
        self.assertIsNotNone(overlay.spell_learned_popup)
        self.assertEqual(overlay.spell_learned_popup.window.y, 18)
        level_up_jingle.assert_called_once_with()
        cancel = InputState(cancel=InputButton(True, True))
        self.assertFalse(overlay.update(cancel))
        self.assertIsNone(overlay.spell_learned_popup)
        self.assertIn(1, overlay.proficiency_windows)
        level_up_jingle.assert_called_once_with()


    @patch("ui.auto_recovery.play_se")
    def test_level_nine_auto_recovery_growth_announces_unsealed_revive2(self, _play_se) -> None:
        fiora, cerion = self.party[:2]
        fiora.hp = 1
        sacred = cerion.proficiency(ProficiencyKind.SACRED)
        sacred.level, sacred.progress = 8, 99
        cerion.proficiency(ProficiencyKind.SPEAR).level = 9
        overlay = AutoRecoveryOverlay(
            party=(fiora, cerion), spells=self.spells, items=self.items,
            inventory=InventorySystem(self.items), save_data=SaveData(event_flags={REVIVE2_UNSEALED}),
            settings=Settings(), texts=self.texts, fonts=FontResources(), faces=Mock(),
        )
        overlay.update(InputState(confirm=InputButton(True, True)))
        self.assertEqual(sacred.level, 9)
        for _ in range(PROFICIENCY_ANIMATION_FRAME_COUNT + 1):
            overlay.update(InputState())
        self.assertEqual(
            tuple(spell.key for _, spell in overlay.spell_learned_popup.notices),
            ("PUNISH", "REVIVE2"),
        )


if __name__ == "__main__":
    unittest.main()
