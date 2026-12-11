from __future__ import annotations

from contextlib import nullcontext
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from tools._bootstrap import APP_ROOT as _APP_ROOT

from app.member import BattleStats, HandHit, ProficiencyAptitude
from app.rendering import MONOCHROME_PALETTE
from app.resistance import ResistanceType
from ui import (
    DEFAULT_TEXT_COLOR,
    DISABLED_COLOR,
    NEGATIVE_COLOR,
    POSITIVE_COLOR,
    tagged_text_width,
)
from tests.ui_test_support import (
    TEST_PARTY_CHARACTER_KEYS,
    StatusMenuHarness,
    load_test_items,
)
from ui.status_menu import (
    ATTACK_VALUE_X,
    DUAL_ATTACK_VALUE_X,
    LOCALIZED_POSITIONS,
    PROFICIENCY_POSITIONS,
    RESISTANCE_POSITIONS,
    STATUS_CONDITION_OK_X,
    SKILL_DESCRIPTION_WINDOW_GRID,
    SKILL_GUIDE_WINDOW_GRID,
    Direction,
    EquipmentSlot,
    Language,
    Localizer,
    ProficiencyKind,
    TRANSPARENT_INDEX,
    Settings,
    StatusSelectionPhase,
    attack_display,
    hit_display,
    pad,
    resistance_icon_tag,
)


class FixedWidthFont:
    def __init__(self, width: int = 8) -> None:
        self.width = width

    def text_width(self, text: str) -> int:
        return len(text) * self.width


def input_state(
    *,
    navigation: Direction | None = None,
    confirm: bool = False,
    cancel: bool = False,
    previous_page: bool = False,
    next_page: bool = False,
) -> SimpleNamespace:
    return SimpleNamespace(
        navigation=navigation,
        confirm=SimpleNamespace(triggered=confirm),
        cancel=SimpleNamespace(triggered=cancel),
        previous_page=SimpleNamespace(triggered=previous_page),
        next_page=SimpleNamespace(triggered=next_page),
    )


class StatusMenuTest(unittest.TestCase):
    def test_abnormal_condition_is_negative_and_right_aligned_with_ok(self) -> None:
        with (
            patch("tests.ui_test_support.ImageResources") as images,
            patch("tests.ui_test_support.FontResources") as fonts,
        ):
            images.return_value.image.return_value = object()
            fonts.return_value.font_for.return_value = FixedWidthFont()
            fonts.return_value.baseline_offset_for.return_value = 0
            mock = StatusMenuHarness()

        mock.member.poisoned = True
        mock._rebuild_window()

        condition = next(
            text
            for text in mock.status_window.texts
            if text.y == 20 and text.x != 6
        )
        ok_width = FixedWidthFont().text_width("ＯＫ")
        condition_width = tagged_text_width(condition.text, condition.font)
        self.assertEqual(condition.text, "%POISON%どく")
        self.assertEqual(condition.color, NEGATIVE_COLOR)
        self.assertEqual(
            condition.x * 4 + condition_width,
            STATUS_CONDITION_OK_X * 4 + ok_width,
        )

    def test_first_three_lines_use_localized_member_identity(self) -> None:
        with (
            patch("tests.ui_test_support.ImageResources") as images,
            patch("tests.ui_test_support.FontResources") as fonts,
            patch("tests.ui_test_support.WindowFactory") as factory,
        ):
            images.return_value.image.return_value = object()
            fonts.return_value.font_for.return_value = FixedWidthFont()
            fonts.return_value.baseline_offset_for.return_value = 0

            mock = StatusMenuHarness()

        self.assertEqual(
            tuple(member.definition.names["name_en"] for member in mock.party),
            TEST_PARTY_CHARACTER_KEYS,
        )
        self.assertEqual(
            [
                (member.internal_level, member.hp, member.mp)
                for member in mock.party
            ],
            [
                (1, 47, 20),
                (3, 59, 25),
                (18, 178, 38),
                (6, 80, 22),
                (11, 138, 0),
                (8, 114, 26),
            ],
        )
        self.assertEqual(
            [member.battle_stats.evasion for member in mock.party],
            [10, 4, 12, 0, 0, 0],
        )
        self.assertEqual(mock.member_index, 0)
        self.assertIs(mock.phase, StatusSelectionPhase.STATUS)
        self.assertIsNone(mock.skill_guide_window)
        self.assertIsNone(mock.skill_cursor.selected_key)
        self.assertEqual(mock.windows, [mock.status_window])
        self.assertNotIn("opened", factory.return_value.create.call_args.kwargs)
        self.assertTrue(
            factory.return_value.create.call_args.kwargs[
                "horizontal_navigation"
            ]
        )

        texts = tuple(factory.return_value.create.call_args.args[4])
        self.assertEqual(
            [item.text for item in texts[:3]],
            ["フィオラ", "ようせい", "おんな"],
        )
        placed = {(item.x, item.y): item.text for item in texts}
        placements = {(item.x, item.y): item for item in texts}
        self.assertEqual(placed[(6, 14)], "ＨＰ　　４７／　４７")
        self.assertEqual(placed[(6, 17)], "ＭＰ　　２０／　２０")
        self.assertEqual(placements[(6, 17)].color, DEFAULT_TEXT_COLOR)
        self.assertEqual(placed[(22, 20)], "ＯＫ")
        self.assertEqual(placed[(6, 26)], "ちから")
        self.assertEqual(placed[(20, 26)], "１７")
        self.assertEqual(placed[(20, 29)], "２５")
        self.assertEqual(placed[(20, 32)], "２４")
        self.assertEqual(placed[(8, 41)], "")
        self.assertEqual(placed[(8, 44)], "")
        self.assertEqual(placed[(30, 8)], "みぎて　：%KNIFE%ダガー")
        self.assertEqual(placed[(30, 11)], "ひだりて：")
        self.assertEqual(placed[(30, 14)], "からだ　：ローブ")
        self.assertEqual(placed[(30, 17)], "あたま　：")
        arm = mock.member.equipment.item_at(EquipmentSlot.ARM)
        self.assertEqual(
            placed[(30, 20)],
            "うで　　："
            + (
                arm.localized_name(Localizer(Language.JAPANESE))
                if arm is not None
                else ""
            ),
        )
        self.assertEqual(placed[(46, 26)], "　８")
        self.assertEqual(placed[(44, 29)], "１０５（＋　０）")
        self.assertEqual(placed[(46, 32)], "　３")
        self.assertEqual(placed[(44, 35)], "　１０")
        self.assertEqual(
            placed[(46, 38)],
            pad(mock.member.battle_stats.spell_resistance, 2),
        )
        self.assertEqual(placed[(30, 38)], "じゅつぼうぎょ")
        for resistance, x, y in RESISTANCE_POSITIONS:
            self.assertEqual(
                placed[(x, y)],
                resistance_icon_tag(mock.member, resistance),
            )
        self.assertEqual(placed[(6, 49)], "%SWORD%：０－００")
        self.assertEqual(placed[(20, 49)], "%KATANA%：０－００")
        self.assertEqual(placed[(34, 49)], "%SPEAR%：０－００")
        self.assertEqual(placed[(48, 49)], "%KNIFE%：１－００")
        self.assertEqual(placed[(6, 52)], "%AXE%：０－００")
        self.assertEqual(placed[(20, 52)], "%HAMMER%：０－００")
        self.assertEqual(placed[(34, 52)], "%THROWING%：１－００")
        self.assertEqual(placed[(48, 52)], "%ROD%：１－００")
        self.assertEqual(placed[(6, 55)], "%SHIELD%：０－００")
        self.assertEqual(placed[(20, 55)], "%MYSTIC%：１－００")
        self.assertEqual(placed[(34, 55)], "%SACRED%：０－００")
        self.assertEqual(placed[(48, 55)], "%NETHER%：１－００")
        for position in (
            (6, 49),
            (20, 49),
            (34, 49),
            (6, 52),
            (20, 52),
            (6, 55),
            (34, 55),
        ):
            self.assertEqual(placements[position].color, DISABLED_COLOR)
        for position in (
            (48, 49),
            (34, 52),
            (48, 52),
            (20, 55),
            (48, 55),
        ):
            self.assertEqual(placements[position].color, DEFAULT_TEXT_COLOR)
        self.assertNotIn("%FAVORED%", (item.text for item in texts))

    def test_displays_abilities_increased_by_equipment(self) -> None:
        with (
            patch("tests.ui_test_support.ImageResources") as images,
            patch("tests.ui_test_support.FontResources") as fonts,
        ):
            images.return_value.image.return_value = object()
            fonts.return_value.font_for.return_value = FixedWidthFont()
            fonts.return_value.baseline_offset_for.return_value = 0
            mock = StatusMenuHarness()

        flower_crown = load_test_items()["FLOWER CROWN"]
        mock.member.equipment = mock.member.equipment.replaced(
            {EquipmentSlot.HEAD: flower_crown}
        )
        mock._rebuild_window()

        placed = {(text.x, text.y): text.text for text in mock.windows[0].texts}
        self.assertEqual(placed[(20, 26)], "１８")
        self.assertEqual(placed[(20, 29)], "２６")
        self.assertEqual(placed[(20, 32)], "２５")

    def test_starts_from_supplied_member_without_opening_animation(self) -> None:
        with (
            patch("tests.ui_test_support.ImageResources") as images,
            patch("tests.ui_test_support.FontResources") as fonts,
            patch("tests.ui_test_support.WindowFactory") as factory,
            patch("tests.ui_test_support.WindowCursor"),
        ):
            images.return_value.image.return_value = object()
            fonts.return_value.font_for.return_value = FixedWidthFont()
            fonts.return_value.baseline_offset_for.return_value = 0

            mock = StatusMenuHarness(member_index=2)

        self.assertEqual(mock.member_index, 2)
        self.assertEqual(mock.member.definition.key, "Alvan")
        self.assertNotIn("opened", factory.return_value.create.call_args.kwargs)
        factory.return_value.create.return_value.open.assert_not_called()

    def test_member_without_mp_uses_shared_disabled_color(self) -> None:
        with (
            patch("tests.ui_test_support.ImageResources") as images,
            patch("tests.ui_test_support.FontResources") as fonts,
        ):
            images.return_value.image.return_value = object()
            fonts.return_value.font_for.return_value = FixedWidthFont()
            fonts.return_value.baseline_offset_for.return_value = 0
            mock = StatusMenuHarness()

        mock.member_index = 4
        window = mock._build_window()
        mp_text = next(
            text for text in window.texts if (text.x, text.y) == (6, 17)
        )

        self.assertEqual(mock.member.definition.key, "Ragna")
        self.assertEqual(mock.member.max_mp, 0)
        self.assertEqual(mp_text.color, DISABLED_COLOR)

    def test_favored_marker_is_eight_pixels_left_of_icon(self) -> None:
        with (
            patch("tests.ui_test_support.ImageResources") as images,
            patch("tests.ui_test_support.FontResources") as fonts,
        ):
            images.return_value.image.return_value = object()
            fonts.return_value.font_for.return_value = FixedWidthFont()
            fonts.return_value.baseline_offset_for.return_value = 0
            mock = StatusMenuHarness()

        mock.member_index = 1
        mock._rebuild_window()

        favored_positions = {
            (item.x, item.y)
            for item in mock.windows[0].texts
            if item.text == "%FAVORED%"
        }
        self.assertEqual(favored_positions, {(32, 49), (32, 55)})

    @patch("ui.tagged_text.pyxel")
    def test_proficiency_colors_the_whole_value_only_at_the_aptitude_cap(
        self, pyxel: Mock,
    ) -> None:
        fonts = Mock()
        fonts.font_for.return_value = FixedWidthFont()
        fonts.baseline_offset_for.return_value = 0
        mock = StatusMenuHarness(fonts=fonts, faces=object())
        mock.member.awaken()
        for kind in (ProficiencyKind.THROWING, ProficiencyKind.SHIELD):
            mock.member.proficiency(kind).aptitude = ProficiencyAptitude.NORMAL
        cases = (
            (ProficiencyKind.KNIFE, 9, 1, "９－０１"),
            (ProficiencyKind.MYSTIC, 9, 98, "９－９８"),
            (ProficiencyKind.NETHER, 9, 99, "%COL_POSITIVE%９－９９"),
            (ProficiencyKind.ROD, 8, 99, "８－９９"),
            (ProficiencyKind.THROWING, 8, 98, "８－９８"),
            (ProficiencyKind.SHIELD, 8, 99, "%COL_POSITIVE%８－９９"),
        )
        for kind, level, progress, _expected in cases:
            proficiency = mock.member.proficiency(kind)
            proficiency.level, proficiency.progress = level, progress
        mock._rebuild_window()

        texts = {(text.x, text.y): text.text for text in mock.status_window.texts}
        positions = {kind: (icon, x, y) for kind, icon, x, y in PROFICIENCY_POSITIONS}
        for kind, _level, _progress, expected in cases:
            with self.subTest(kind=kind):
                icon, x, y = positions[kind]
                self.assertEqual(texts[x, y], f"{icon}：{expected}")

        mock.status_window._draw_texts()
        drawn = [args.args[2:4] for args in pyxel.text.call_args_list]
        self.assertIn(("：", DEFAULT_TEXT_COLOR), drawn)
        self.assertIn(("：９－０１", DEFAULT_TEXT_COLOR), drawn)
        self.assertIn(("：９－９８", DEFAULT_TEXT_COLOR), drawn)
        self.assertIn(("９－９９", POSITIVE_COLOR), drawn)
        self.assertIn(("：８－９９", DEFAULT_TEXT_COLOR), drawn)
        self.assertIn(("：８－９８", DEFAULT_TEXT_COLOR), drawn)
        self.assertIn(("８－９９", POSITIVE_COLOR), drawn)

    def test_shield_proficiency_follows_member_selection(self) -> None:
        fonts = Mock()
        fonts.font_for.return_value = FixedWidthFont()
        fonts.baseline_offset_for.return_value = 0
        mock = StatusMenuHarness(fonts=fonts, faces=object())
        self.assertEqual(mock.member.definition.key, "Fiora")
        shield = next(
            text for text in mock.status_window.texts if (text.x, text.y) == (6, 55)
        )
        self.assertEqual((shield.text, shield.color), ("%SHIELD%：０－００", DISABLED_COLOR))

        index = next(
            index for index, member in enumerate(mock.party)
            if member.proficiency(ProficiencyKind.SHIELD).aptitude == 1
        )
        proficiency = mock.party[index].proficiency(ProficiencyKind.SHIELD)
        proficiency.level, proficiency.progress = 2, 34
        for _ in range(index):
            mock.update(input_state(next_page=True))
        shield = next(
            text for text in mock.status_window.texts if (text.x, text.y) == (6, 55)
        )
        self.assertEqual((shield.text, shield.color), ("%SHIELD%：２－３４", DEFAULT_TEXT_COLOR))

    def test_formats_dual_wield_attack_and_average_hit(self) -> None:
        stats = BattleStats(
            attack_right=40,
            attack_left=32,
            hit_right=HandHit(
                total=109,
                weapon_level_bonus=16,
                cross_weapon_bonus=2,
            ),
            hit_left=HandHit(
                total=108,
                weapon_level_bonus=14,
                cross_weapon_bonus=2,
            ),
            defense=0,
            evasion=0,
            spell_resistance=0,
        )

        self.assertEqual(attack_display(stats), "　４０－　３２")
        self.assertEqual(hit_display(stats), "１０８（＋１７）")

        narrow_stats = BattleStats(
            attack_right=8,
            attack_left=None,
            hit_right=HandHit(
                total=8,
                weapon_level_bonus=0,
                cross_weapon_bonus=1,
            ),
            hit_left=None,
            defense=0,
            evasion=0,
            spell_resistance=0,
        )
        self.assertEqual(attack_display(narrow_stats), "　８")
        self.assertEqual(hit_display(narrow_stats), "　　８（＋　１）")

    @patch("ui.tagged_text.pyxel")
    def test_only_equipped_mastery_colors_the_hit_bonus(self, pyxel: Mock) -> None:
        fonts = Mock()
        fonts.font_for.return_value = FixedWidthFont()
        fonts.baseline_offset_for.return_value = 0
        mock = StatusMenuHarness(fonts=fonts, faces=object())
        mock.member.awaken()
        knife = mock.member.proficiency(ProficiencyKind.KNIFE)
        staff = mock.member.proficiency(ProficiencyKind.ROD)
        knife.level = staff.level = 9
        staff.progress = 99
        mock._rebuild_window()

        hit = next(
            text for text in mock.status_window.texts if (text.x, text.y) == (44, 29)
        )
        self.assertEqual(hit.text, "１２３（＋１８）")

        knife.progress = 99
        staff.progress = 0
        mock._rebuild_window()
        mock.status_window._draw_texts()

        drawn = [call.args[2:4] for call in pyxel.text.call_args_list]
        self.assertIn(("１２３", DEFAULT_TEXT_COLOR), drawn)
        self.assertIn(("（＋１８）", POSITIVE_COLOR), drawn)

    @patch("ui.tagged_text.pyxel")
    def test_evasion_uses_equipped_shield_bonus_and_mastery_color(self, pyxel: Mock) -> None:
        fonts = Mock()
        fonts.font_for.return_value = FixedWidthFont()
        fonts.baseline_offset_for.return_value = 0
        mock = StatusMenuHarness(fonts=fonts, faces=object())
        mock.member_index = 4
        member = mock.member
        shield = member.proficiency(ProficiencyKind.SHIELD)
        shield.aptitude = ProficiencyAptitude.FAVORED
        mirror_shield = load_test_items()["MIRROR SHIELD"]

        for equipped, level, progress, total, bonus, color in (
            (mirror_shield, 1, 0, "　１０", "（＋　０）", DEFAULT_TEXT_COLOR),
            (mirror_shield, 9, 98, "　１８", "（＋　８）", DEFAULT_TEXT_COLOR),
            (mirror_shield, 9, 99, "　１９", "（＋　９）", POSITIVE_COLOR),
            (None, 9, 99, "　　０", "", DEFAULT_TEXT_COLOR),
        ):
            with self.subTest(equipped=equipped, level=level, progress=progress):
                member.equipment = member.equipment.replaced({EquipmentSlot.LEFT: equipped})
                shield.level, shield.progress = level, progress
                mock._rebuild_window()
                line = next(
                    text for text in mock.status_window.texts if (text.x, text.y) == (44, 35)
                )
                tag = "%COL_POSITIVE%" if color == POSITIVE_COLOR else ""
                self.assertEqual(line.text, total + tag + bonus)
                pyxel.text.reset_mock()
                mock.status_window._draw_texts()
                drawn = [call.args[2:4] for call in pyxel.text.call_args_list]
                if color == POSITIVE_COLOR:
                    self.assertIn((total, DEFAULT_TEXT_COLOR), drawn)
                    self.assertIn((bonus, color), drawn)
                else:
                    self.assertIn((total + bonus, color), drawn)

    def test_dual_wield_attack_is_eight_pixels_left_of_single_attack(self) -> None:
        with (
            patch("tests.ui_test_support.ImageResources") as images,
            patch("tests.ui_test_support.FontResources") as fonts,
        ):
            images.return_value.image.return_value = object()
            fonts.return_value.font_for.return_value = FixedWidthFont()
            fonts.return_value.baseline_offset_for.return_value = 0
            single = StatusMenuHarness(member_index=0)
            dual = StatusMenuHarness(member_index=3)

        self.assertIsNone(single.member.battle_stats.attack_left)
        self.assertIsNotNone(dual.member.battle_stats.attack_left)
        single_attack = next(
            text
            for text in single.windows[0].texts
            if text.text == attack_display(single.member.battle_stats)
            and text.y == 26
        )
        dual_attack = next(
            text
            for text in dual.windows[0].texts
            if text.text == attack_display(dual.member.battle_stats)
            and text.y == 26
        )
        self.assertEqual(single_attack.x, ATTACK_VALUE_X)
        self.assertEqual(dual_attack.x, DUAL_ATTACK_VALUE_X)
        self.assertEqual((single_attack.x - dual_attack.x) * 4, 8)

    def test_resistance_icon_uses_enabled_and_disabled_variants(self) -> None:
        member = Mock(
            resistances=frozenset(
                (ResistanceType.FIRE, ResistanceType.DEATH)
            )
        )

        self.assertEqual(
            resistance_icon_tag(member, ResistanceType.FIRE),
            "%FIRE%",
        )
        self.assertEqual(
            resistance_icon_tag(member, ResistanceType.FREEZE),
            "%FREEZE_DISABLED%",
        )

    def test_member_with_skills_has_confirm_guide_and_skill_targets(self) -> None:
        with (
            patch("tests.ui_test_support.ImageResources") as images,
            patch("tests.ui_test_support.FontResources") as fonts,
        ):
            images.return_value.image.return_value = object()
            fonts.return_value.font_for.return_value = FixedWidthFont()
            fonts.return_value.baseline_offset_for.return_value = 0
            mock = StatusMenuHarness(member_index=TEST_PARTY_CHARACTER_KEYS.index("Ragna"))

        self.assertEqual(
            (
                mock.skill_guide_window.x,
                mock.skill_guide_window.y,
                mock.skill_guide_window.width,
                mock.skill_guide_window.height,
            ),
            SKILL_GUIDE_WINDOW_GRID,
        )
        self.assertTrue(mock.skill_guide_window.transparent)
        self.assertEqual(
            [text.text for text in mock.skill_guide_window.texts],
            ["%KEY_Z%：スキル"],
        )
        self.assertEqual(
            [target.key for target in mock.skill_cursor.targets],
            ["Aim", "Retaliate"],
        )
        self.assertFalse(mock.skill_cursor.active)

    def test_confirm_selects_skills_and_updates_bottom_description(self) -> None:
        with (
            patch("tests.ui_test_support.ImageResources") as images,
            patch("tests.ui_test_support.FontResources") as fonts,
        ):
            images.return_value.image.return_value = object()
            fonts.return_value.font_for.return_value = FixedWidthFont()
            fonts.return_value.baseline_offset_for.return_value = 0
            mock = StatusMenuHarness(member_index=TEST_PARTY_CHARACTER_KEYS.index("Ragna"))

        self.assertFalse(mock.update(input_state(confirm=True)))

        self.assertIs(mock.phase, StatusSelectionPhase.SKILL)
        self.assertTrue(mock.skill_cursor.active)
        self.assertFalse(mock.status_window.active)
        self.assertNotIn(mock.skill_guide_window, mock.windows)
        description = mock.skill_description_window
        self.assertEqual(
            (description.x, description.y, description.width, description.height),
            SKILL_DESCRIPTION_WINDOW_GRID,
        )
        self.assertEqual(
            [text.text for text in description.texts],
            [
                "こうげきが　かならず　ヒットするが",
                "つぎの　こうどうが　おくれる",
            ],
        )

        self.assertFalse(mock.update(input_state(navigation=Direction.DOWN)))

        self.assertEqual(mock.selected_skill.key, "Retaliate")
        self.assertEqual(
            [text.text for text in mock.skill_description_window.texts],
            ["たまに　てきからの　こうげきに　はんげきする"],
        )

        member_index = mock.member_index
        self.assertFalse(mock.update(input_state(navigation=Direction.RIGHT)))
        self.assertFalse(mock.update(input_state(next_page=True)))
        self.assertEqual(mock.member_index, member_index)

    def test_cancel_leaves_skill_selection_before_returning_to_menu(self) -> None:
        with (
            patch("tests.ui_test_support.ImageResources") as images,
            patch("tests.ui_test_support.FontResources") as fonts,
        ):
            images.return_value.image.return_value = object()
            fonts.return_value.font_for.return_value = FixedWidthFont()
            fonts.return_value.baseline_offset_for.return_value = 0
            mock = StatusMenuHarness(member_index=1)

        mock.update(input_state(confirm=True))
        self.assertFalse(mock.update(input_state(cancel=True)))
        self.assertIs(mock.phase, StatusSelectionPhase.STATUS)
        self.assertFalse(mock.skill_cursor.active)
        self.assertTrue(mock.status_window.active)
        self.assertIsNone(mock.skill_description_window)
        self.assertIn(mock.skill_guide_window, mock.windows)
        self.assertTrue(mock.update(input_state(cancel=True)))

    def test_fiora_cannot_enter_skill_selection(self) -> None:
        with (
            patch("tests.ui_test_support.ImageResources") as images,
            patch("tests.ui_test_support.FontResources") as fonts,
        ):
            images.return_value.image.return_value = object()
            fonts.return_value.font_for.return_value = FixedWidthFont()
            fonts.return_value.baseline_offset_for.return_value = 0
            mock = StatusMenuHarness(member_index=0)

        self.assertFalse(mock.update(input_state(confirm=True)))
        self.assertIs(mock.phase, StatusSelectionPhase.STATUS)
        self.assertIsNone(mock.skill_guide_window)
        self.assertIsNone(mock.skill_description_window)

    def test_right_navigation_wraps_from_dain_to_fiora(self) -> None:
        mock = StatusMenuHarness.__new__(StatusMenuHarness)
        mock.party = tuple(Mock() for _ in TEST_PARTY_CHARACTER_KEYS)
        mock.member_index = 5
        mock.settings = Settings()
        mock.phase = StatusSelectionPhase.STATUS
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = input_state(
            navigation=Direction.RIGHT
        )
        mock._rebuild_window = Mock()

        returned = mock.update(mock.input_reader.poll.return_value)

        self.assertEqual(mock.member_index, 0)
        self.assertIs(mock.member, mock.party[0])
        mock._rebuild_window.assert_called_once_with()
        self.assertFalse(returned)

    def test_left_navigation_wraps_from_fiora_to_dain(self) -> None:
        mock = StatusMenuHarness.__new__(StatusMenuHarness)
        mock.party = tuple(Mock() for _ in TEST_PARTY_CHARACTER_KEYS)
        mock.member_index = 0
        mock.settings = Settings()
        mock.phase = StatusSelectionPhase.STATUS
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = input_state(
            navigation=Direction.LEFT
        )
        mock._rebuild_window = Mock()

        returned = mock.update(mock.input_reader.poll.return_value)

        self.assertEqual(mock.member_index, 5)
        self.assertIs(mock.member, mock.party[5])
        self.assertFalse(returned)

    def test_lr_page_buttons_switch_party_members(self) -> None:
        cases = (
            ("previous_page", 2, 1),
            ("next_page", 2, 3),
        )
        for button_name, start, expected in cases:
            with self.subTest(button_name=button_name):
                mock = StatusMenuHarness.__new__(StatusMenuHarness)
                mock.party = tuple(Mock() for _ in TEST_PARTY_CHARACTER_KEYS)
                mock.member_index = start
                mock.settings = Settings()
                mock.phase = StatusSelectionPhase.STATUS
                mock.input_reader = Mock()
                mock.input_reader.poll.return_value = input_state(
                    **{button_name: True},
                )
                mock._rebuild_window = Mock()

                returned = mock.update(mock.input_reader.poll.return_value)

                self.assertEqual(mock.member_index, expected)
                mock._rebuild_window.assert_called_once_with()
                self.assertFalse(returned)

    def test_english_localized_text_is_rebuilt_as_fullwidth(self) -> None:
        japanese_font = FixedWidthFont(8)
        english_font = FixedWidthFont(6)
        with (
            patch("tests.ui_test_support.ImageResources") as images,
            patch("tests.ui_test_support.FontResources") as fonts,
        ):
            images.return_value.image.return_value = object()
            fonts.return_value.font_for.side_effect = (
                lambda language: english_font
                if language is Language.ENGLISH
                else japanese_font
            )
            fonts.return_value.baseline_offset_for.side_effect = (
                lambda language: 3
                if language is Language.ENGLISH
                else 0
            )
            mock = StatusMenuHarness()

        mock.settings = mock.settings.with_language(Language.ENGLISH)
        mock._rebuild_window()

        texts = {
            (item.x, item.y): item.text for item in mock.windows[0].texts
        }
        self.assertEqual(texts[(14, 2)], "Ｆｉｏｒａ")
        self.assertEqual(texts[(14, 5)], "Ｆａｉｒｙ")
        self.assertEqual(texts[(14, 8)], "Ｆｅｍａｌｅ")
        self.assertEqual(texts[(8, 41)], "")
        self.assertEqual(texts[(8, 44)], "")
        self.assertEqual(texts[(6, 20)], "Ｓｔａｔｕｓ")
        self.assertEqual(texts[(22, 20)], "ＯＫ")
        self.assertEqual(texts[(6, 26)], "ＳＴＲ")
        self.assertEqual(texts[(6, 29)], "ＡＧＩ")
        self.assertEqual(texts[(6, 32)], "ＭＡＧ")
        self.assertEqual(texts[(6, 38)], "Ｓｋｉｌｌ：")
        self.assertEqual(
            texts[(30, 8)],
            "Ｒｉｇｈｔ　：%KNIFE%ＤＡＧＧＥＲ",
        )
        self.assertEqual(texts[(30, 11)], "Ｌｅｆｔ　　：")
        self.assertEqual(texts[(30, 14)], "Ｂｏｄｙ　　：ＲＯＢＥ")
        self.assertEqual(texts[(30, 17)], "Ｈｅａｄ　　：")
        arm = mock.member.equipment.item_at(EquipmentSlot.ARM)
        self.assertEqual(
            texts[(30, 20)],
            "Ａｒｍ　　　："
            + (
                arm.localized_name(Localizer(Language.ENGLISH))
                if arm is not None
                else ""
            ),
        )
        self.assertEqual(texts[(30, 26)], "Ａｔｔａｃｋ")
        self.assertEqual(texts[(30, 29)], "Ｈｉｔ")
        self.assertEqual(texts[(30, 32)], "Ｄｅｆｅｎｃｅ")
        self.assertEqual(texts[(30, 35)], "Ｅｖａｓｉｏｎ")
        self.assertEqual(texts[(30, 38)], "Ｓｐｅｌｌ　ｒｅｓ")
        self.assertEqual(texts[(30, 41)], "Ｔｏｌｅｒａｎｃｅ")
        self.assertEqual(
            {
                item.baseline_offset
                for item in mock.windows[0].texts
                if (item.x, item.y) in LOCALIZED_POSITIONS
            },
            {0, 3},
        )
        placements = {
            (item.x, item.y): item for item in mock.windows[0].texts
        }
        for position in ((6, 26), (6, 29), (6, 32)):
            self.assertIs(placements[position].font, japanese_font)
            self.assertEqual(placements[position].baseline_offset, 0)
        self.assertIs(placements[(6, 20)].font, english_font)
        self.assertEqual(placements[(6, 20)].baseline_offset, 3)

    def test_chinese_fixed_labels_are_rebuilt_from_text_catalog(self) -> None:
        with (
            patch("tests.ui_test_support.ImageResources") as images,
            patch("tests.ui_test_support.FontResources") as fonts,
        ):
            images.return_value.image.return_value = object()
            fonts.return_value.font_for.return_value = FixedWidthFont()
            fonts.return_value.baseline_offset_for.return_value = 0
            mock = StatusMenuHarness()

        mock.settings = mock.settings.with_language(
            Language.SIMPLIFIED_CHINESE
        )
        mock._rebuild_window()

        texts = {
            (item.x, item.y): item.text for item in mock.windows[0].texts
        }
        self.assertEqual(texts[(6, 20)], "状态")
        self.assertEqual(texts[(22, 20)], "ＯＫ")
        self.assertEqual(texts[(6, 26)], "力量")
        self.assertEqual(texts[(6, 29)], "敏捷")
        self.assertEqual(texts[(6, 32)], "魔力")
        self.assertEqual(texts[(6, 38)], "技能：")
        self.assertEqual(texts[(8, 41)], "")
        self.assertEqual(texts[(8, 44)], "")
        self.assertEqual(texts[(30, 8)], "右手：%KNIFE%ＤＡＧＧＥＲ")
        self.assertEqual(texts[(30, 11)], "左手：")
        self.assertEqual(texts[(30, 14)], "身体：ＲＯＢＥ")
        self.assertEqual(texts[(30, 17)], "头部：")
        arm = mock.member.equipment.item_at(EquipmentSlot.ARM)
        self.assertEqual(
            texts[(30, 20)],
            "手臂："
            + (
                arm.localized_name(Localizer(Language.SIMPLIFIED_CHINESE))
                if arm is not None
                else ""
            ),
        )
        self.assertEqual(texts[(30, 26)], "攻击")
        self.assertEqual(texts[(30, 29)], "命中")
        self.assertEqual(texts[(30, 32)], "防御")
        self.assertEqual(texts[(30, 35)], "闪避")
        self.assertEqual(texts[(30, 38)], "抗性")
        self.assertEqual(texts[(30, 41)], "耐性")

    def test_cancel_returns_to_menu_without_changing_language(self) -> None:
        mock = StatusMenuHarness.__new__(StatusMenuHarness)
        mock.settings = Settings()
        mock.phase = StatusSelectionPhase.STATUS
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = input_state(cancel=True)
        mock._rebuild_window = Mock()

        returned = mock.update(mock.input_reader.poll.return_value)

        self.assertTrue(returned)
        self.assertEqual(mock.settings.language, Language.JAPANESE)
        mock._rebuild_window.assert_not_called()

    def test_draws_all_windows_before_face(self) -> None:
        mock = StatusMenuHarness.__new__(StatusMenuHarness)
        mock.faces = object()
        mock.party = (Mock(is_dead=False, face_position=Mock(x=64, y=96)),)
        mock.member_index = 0
        mock.palette_shifter = None
        mock.phase = StatusSelectionPhase.STATUS
        first_window = Mock(is_open=True)
        second_window = Mock()
        mock.windows = (first_window, second_window)
        draw_order: list[str] = []

        first_window.draw.side_effect = lambda: draw_order.append("first_window")
        second_window.draw.side_effect = lambda: draw_order.append("second_window")

        with patch(
            "ui.status_menu.pyxel.blt",
            side_effect=lambda *args: draw_order.append("face"),
        ) as blt:
            mock.draw()

        self.assertEqual(draw_order, ["first_window", "second_window", "face"])
        blt.assert_called_once_with(
            16,
            10,
            mock.faces,
            64,
            96,
            32,
            32,
            TRANSPARENT_INDEX,
        )

    def test_dead_status_face_uses_monochrome_palette(self) -> None:
        mock = StatusMenuHarness.__new__(StatusMenuHarness)
        mock.faces = object()
        mock.party = (Mock(is_dead=True, face_position=Mock(x=64, y=96)),)
        mock.member_index = 0
        mock.phase = StatusSelectionPhase.STATUS
        mock.windows = (Mock(),)
        mock.palette_shifter = Mock()
        mock.palette_shifter.shifted.return_value = nullcontext()

        with patch("ui.status_menu.pyxel.blt") as blt:
            mock.draw()

        mock.palette_shifter.shifted.assert_called_once_with(MONOCHROME_PALETTE)
        blt.assert_called_once()

if __name__ == "__main__":
    unittest.main()
