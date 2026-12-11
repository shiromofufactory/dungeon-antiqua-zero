from __future__ import annotations

from dataclasses import replace
import unittest
from unittest.mock import Mock, call, patch

from tests.game_data_fixtures import (
    FIXTURE_DIR,
    create_fixture_party,
    load_mock_items,
    load_mock_skills,
    load_mock_spells,
)

from input import InputButton, InputDevice, InputState
from member import AbilityBonuses, EquipmentSlot, ProficiencyKind, required_experience_for_level
from rendering.palette import MONOCHROME_PALETTE, PaletteShifter
from resources import FontResources, TRANSPARENT_INDEX
from rendering.victory_pose import VICTORY_MOTION_LIMIT, VICTORY_SPRITE_SOURCE_X
from state import Language, SaveData, Settings
from systems import BattleProgression, EnemyProgressionData
from text_catalog import TextCatalog
from ui.battle_result import (
    RESULT_ABILITY_POINTS_BLINK_FRAMES,
    RESULT_AILMENT_SPRITE_SOURCE_X,
    RESULT_ANIMATION_FRAME_COUNT,
    RESULT_HP_GRID_Y,
    RESULT_INCREMENT_SE_ID,
    RESULT_NAME_GRID_Y,
    RESULT_SPELL_GRID_Y,
    RESULT_TEXT_GRID_X,
    RESULT_WAIT_FRAME_COUNT,
    RESULT_WEAPON_GRID_Y,
    BattleResultOverlay,
    member_battle_sprite_region,
    result_window_grid,
)
from ui.colors import NEGATIVE_COLOR
from ui.tagged_text import tagged_text_width


class BattleResultOverlayTest(unittest.TestCase):
    def setUp(self) -> None:
        play_se_patcher = patch("ui.battle_result.play_se")
        self.play_se = play_se_patcher.start()
        self.addCleanup(play_se_patcher.stop)
        self.remap = Mock()
        self.palette_shifter = PaletteShifter([0, 0xFF0000], self.remap)
        self.palette_shifter.define_variant(MONOCHROME_PALETTE, (0, 0x4C4C4C))
        self.party = create_fixture_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=("Fiora",),
            internal_level=50,
        )
        member = self.party[0]
        member.proficiency(ProficiencyKind.KNIFE).level = 0
        member.proficiency(ProficiencyKind.KNIFE).progress = 99
        member.max_hp -= 1
        member.hp = min(member.hp, member.max_hp)
        progression = BattleProgression((EnemyProgressionData(1, 0, 1, 0),))
        progression.record_hp_growth_participation(member)
        weapon = member.equipment.weapon_at(EquipmentSlot.RIGHT)
        progression.record_weapon_action(member, (weapon,), (1,))
        save_data = SaveData(experience=required_experience_for_level(member.internal_level))
        growth = progression.settle(save_data, self.party)
        self.overlay = BattleResultOverlay(
            party=self.party,
            growth=growth,
            settings=Settings(),
            fonts=FontResources(),
            character_sprites=object(),
            palette_shifter=self.palette_shifter,
        )

    def test_places_six_windows_in_two_columns_and_three_rows(self) -> None:
        self.assertEqual(
            [result_window_grid(index) for index in range(6)],
            [
                (0, 0, 32, 20),
                (32, 0, 32, 20),
                (0, 20, 32, 20),
                (32, 20, 32, 20),
                (0, 40, 32, 20),
                (32, 40, 32, 20),
            ],
        )

    def test_ability_only_growth_shows_item_style_notices_in_party_and_ability_order(self) -> None:
        party = create_fixture_party(
            load_mock_items(), load_mock_skills(), character_keys=("Fiora", "Cerion"),
        )
        growth = BattleProgression((EnemyProgressionData(1, 0, 1, 0),)).settle_escape(
            SaveData(), party,
        )
        growth = replace(
            growth,
            after=(
                replace(growth.after[0], ability_bonuses=AbilityBonuses(1, 1)),
                replace(growth.after[1], ability_bonuses=AbilityBonuses(magic=1)),
            ),
        )
        overlay = BattleResultOverlay(
            party=party, growth=growth, settings=Settings(),
            fonts=FontResources(), character_sprites=object(),
            palette_shifter=self.palette_shifter, texts=TextCatalog.from_json(FIXTURE_DIR / "texts.json"),
        )
        self.assertTrue(growth.has_result_growth)
        self.assertTrue(growth.has_level_up_growth)
        self.assertTrue(overlay.celebrating_members[0])
        confirm = InputState(confirm=InputButton(triggered=True))
        cancel = InputState(cancel=InputButton(triggered=True))

        def drawn_windows():
            with (
                patch("ui.battle_result.pyxel.cls"),
                patch("ui.battle_result.pyxel.blt"),
                patch.object(type(overlay.windows[0]), "draw", autospec=True) as draw_window,
            ):
                overlay.draw()
                return [call.args[0] for call in draw_window.call_args_list]

        for _ in range(RESULT_WAIT_FRAME_COUNT + RESULT_ANIMATION_FRAME_COUNT - 1):
            overlay.update(InputState())
        first = overlay.ability_notices[0]
        self.assertNotIn(first, drawn_windows())
        self.assertFalse(overlay.update(confirm))
        for name, message, dismiss in (
            ("フィオラ　の", "ちからが　１８に　あがった！", cancel),
            ("フィオラ　の", "すばやさが　２６に　あがった！", confirm),
            ("セリオン　の", "まりょくが　２２に　あがった！", confirm),
        ):
            window = drawn_windows()[-1]
            self.assertIs(window, overlay.ability_notices[0])
            self.assertEqual([placement.text for placement in window.texts], [name, message])
            self.assertFalse(overlay.update(InputState(confirm=InputButton(held=True))))
            self.assertIs(overlay.ability_notices[0], window)
            self.assertFalse(overlay.update(dismiss))
            self.assertFalse(overlay.show_proficiency_gains)
        self.assertFalse(overlay.ability_notices)
        self.assertTrue(overlay.update(confirm))
        self.play_se.assert_called_once_with(RESULT_INCREMENT_SE_ID)

    def test_ability_point_awards_blink_only_the_source_proficiency_numbers(self) -> None:
        party = create_fixture_party(
            load_mock_items(), load_mock_skills(), character_keys=("Cerion",),
        )
        member = party[0]
        for kind in (ProficiencyKind.SPEAR, ProficiencyKind.SACRED, ProficiencyKind.MYSTIC):
            proficiency = member.proficiency(kind)
            proficiency.level, proficiency.progress = proficiency.max_level, 99
        member.max_mp = member.calculated_max_mp()
        progression = BattleProgression((EnemyProgressionData(7, 0, 1, 0),))
        weapon = member.equipment.weapon_at(EquipmentSlot.RIGHT)
        progression.record_weapon_action(member, (weapon,), (7,))
        member.equipment = member.equipment.replaced({EquipmentSlot.RIGHT: None})
        progression.record_spell_use(member, ProficiencyKind.MYSTIC, (7,), mp_spent=1)
        growth = progression.settle_escape(SaveData(), party)
        self.assertEqual(growth.before, growth.after)
        self.assertTrue(growth.has_result_growth)
        self.assertFalse(growth.has_level_up_growth)
        overlay = BattleResultOverlay(
            party=party, growth=growth, settings=Settings(),
            fonts=FontResources(), character_sprites=object(), palette_shifter=self.palette_shifter,
        )

        def proficiency_lines() -> tuple[str, str]:
            lines = {placement.y: placement.text for placement in overlay.windows[0].texts}
            return lines[RESULT_WEAPON_GRID_Y], lines[RESULT_SPELL_GRID_Y]

        normal = ("%SPEAR%９－９９", "%MYSTIC%８－９９　%SACRED%９－９９")
        positive = (
            "%SPEAR%%COL_POSITIVE%９－９９%COL_END%",
            "%MYSTIC%%COL_POSITIVE%８－９９%COL_END%　%SACRED%９－９９",
        )
        for _ in range(RESULT_WAIT_FRAME_COUNT + RESULT_ANIMATION_FRAME_COUNT - 1):
            overlay.update(InputState())
        self.assertEqual(proficiency_lines(), normal)
        overlay.update(InputState())
        self.assertEqual(proficiency_lines(), positive)

        for _ in range(RESULT_ABILITY_POINTS_BLINK_FRAMES):
            overlay.update(InputState())
        self.assertEqual(proficiency_lines(), normal)
        cancel = InputState(cancel=InputButton(triggered=True))
        overlay.update(cancel)
        gains = [placement.text for placement in overlay.windows[0].texts]
        self.assertNotIn(positive[0], gains)
        self.assertTrue(any("%MYSTIC%" in line and "－" in line for line in gains))
        for _ in range(RESULT_ABILITY_POINTS_BLINK_FRAMES - 2):
            overlay.update(InputState())
        overlay.update(cancel)
        self.assertEqual(proficiency_lines(), positive)
        self.play_se.assert_not_called()

    def test_draws_first_battle_pose_for_each_member_including_dain(self) -> None:
        party = create_fixture_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=("Fiora", "Cerion", "Alvan", "Elika", "Ragna", "Dain"),
            internal_level=50,
        )
        self.assertEqual(
            [member_battle_sprite_region(member) for member in party],
            [
                (0, member.definition.battle_sprite * 32, 16, 32)
                for member in party
            ],
        )
        self.assertEqual(member_battle_sprite_region(party[-1]), (0, 192, 16, 32))
        growth = BattleProgression((EnemyProgressionData(1, 0, 1, 0),)).settle(
            SaveData(), party
        )
        sprites = object()
        overlay = BattleResultOverlay(
            party=party,
            growth=growth,
            settings=Settings(),
            fonts=FontResources(),
            character_sprites=sprites,
            palette_shifter=self.palette_shifter,
        )
        with (
            patch("ui.battle_result.pyxel.cls"),
            patch("ui.battle_result.pyxel.blt") as blt,
            patch.object(type(overlay.windows[0]), "draw"),
        ):
            overlay.draw()
        self.assertEqual(blt.call_count, 6)
        blt.assert_any_call(
            136, 168, sprites, 0, 192, 16, 32, TRANSPARENT_INDEX
        )

    def test_applies_monochrome_only_to_the_dead_members_normal_sprite(self) -> None:
        party = create_fixture_party(
            load_mock_items(), load_mock_skills(), character_keys=("Fiora", "Cerion")
        )
        dead, alive = party
        dead.hp = 0
        growth = BattleProgression((EnemyProgressionData(1, 0, 1, 0),)).settle(
            SaveData(), party
        )
        sprites = object()
        overlay = BattleResultOverlay(
            party=party,
            growth=growth,
            settings=Settings(),
            fonts=FontResources(),
            character_sprites=sprites,
            palette_shifter=self.palette_shifter,
        )
        drawing = Mock()
        drawing.attach_mock(self.remap, "remap")
        with (
            patch("ui.battle_result.pyxel.cls"),
            patch("ui.battle_result.pyxel.blt", drawing.blt),
            patch.object(type(overlay.windows[0]), "draw"),
        ):
            overlay.draw()

        self.assertEqual(
            drawing.mock_calls,
            [
                call.remap(0, 2),
                call.remap(1, 3),
                call.blt(
                    8, 8, sprites, 0, dead.definition.battle_sprite * 32,
                    16, 32, TRANSPARENT_INDEX,
                ),
                call.remap(),
                call.blt(
                    136, 8, sprites, 0, alive.definition.battle_sprite * 32,
                    16, 32, TRANSPARENT_INDEX,
                ),
            ],
        )

    def test_interpolates_for_exactly_thirty_frames(self) -> None:
        for _frame in range(RESULT_WAIT_FRAME_COUNT):
            self.assertFalse(self.overlay.update(InputState()))
            self.assertEqual(self.overlay.frame, 0)

        for _frame in range(RESULT_ANIMATION_FRAME_COUNT - 1):
            self.assertFalse(self.overlay.update(InputState()))
            self.assertFalse(self.overlay.animation_complete)

        self.assertFalse(self.overlay.update(InputState()))
        self.assertTrue(self.overlay.animation_complete)

    def test_shows_localized_conditions_beside_names_in_both_proficiency_views(self) -> None:
        party = create_fixture_party(
            load_mock_items(), load_mock_skills(),
            character_keys=("Fiora", "Cerion", "Alvan", "Elika", "Ragna", "Dain"),
        )
        party[1].definition = replace(party[1].definition, names={"name_ja": "カスミノミコ"})
        party[1].poisoned = True
        party[2].poisoned = party[2].paralyzed = True
        party[3].sleeping = 1
        party[5].hp = 0
        growth = BattleProgression((EnemyProgressionData(1, 0, 1, 0),)).settle_escape(
            SaveData(), party,
        )
        overlay = BattleResultOverlay(
            party=party, growth=growth, settings=Settings(), fonts=FontResources(),
            character_sprites=object(), palette_shifter=self.palette_shifter,
            texts=TextCatalog.from_json(FIXTURE_DIR / "texts.json"),
        )

        def headings():
            return tuple(
                tuple(text for text in window.texts if text.y == RESULT_NAME_GRID_Y)
                for window in overlay.windows
            )

        initial = headings()
        self.assertEqual(tuple(map(len, initial)), (1, 2, 2, 2, 1, 2))
        self.assertEqual(
            tuple((row[1].text, row[1].color) for row in initial if len(row) == 2),
            tuple((text, NEGATIVE_COLOR) for text in (
                "%POISON%どく", "%PARALIZE%まひ", "%SLEEP%ねむり",
                "%DEATH%しぼう",
            )),
        )
        poisoned_window = overlay.windows[1]
        name, poison = initial[1]
        self.assertEqual(name.text, "カスミノミコ")
        hp = next(text for text in poisoned_window.texts if text.y == RESULT_HP_GRID_Y)
        hp_x = poisoned_window.text_position(hp)[0]
        current_hp_prefix = hp.text.partition("／")[0] + "／"
        max_hp_x = hp_x + tagged_text_width(current_hp_prefix, poisoned_window.font)
        self.assertEqual(poisoned_window.text_position(poison)[0], max_hp_x)
        name_x = poisoned_window.text_position(name)[0]
        self.assertLess(name_x + tagged_text_width(name.text, name.font), max_hp_x)

        for _ in range(RESULT_WAIT_FRAME_COUNT + RESULT_ANIMATION_FRAME_COUNT):
            overlay.update(InputState())
        self.assertEqual(headings(), initial)
        overlay.update(InputState(cancel=InputButton(triggered=True)))
        self.assertTrue(overlay.show_proficiency_gains)
        self.assertEqual(headings(), initial)

    def test_keeps_long_localized_name_and_condition_inside_result_window(self) -> None:
        member = self.party[0]
        member.definition = replace(member.definition, names={"name_en": "Longfighter"})
        member.paralyzed = True
        texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
        for language, expected in (
            (Language.ENGLISH, "%PARALIZE%Ｐａｒａｌｙｚｅ"),
            (Language.SIMPLIFIED_CHINESE, "%PARALIZE%麻痹"),
        ):
            with self.subTest(language=language):
                overlay = BattleResultOverlay(
                    party=self.party, growth=self.overlay.growth,
                    settings=Settings(language=language), fonts=FontResources(),
                    character_sprites=object(), palette_shifter=self.palette_shifter,
                    texts=texts,
                )
                window = overlay.windows[0]
                name, condition = (
                    text for text in window.texts if text.y == RESULT_NAME_GRID_Y
                )
                self.assertTrue(name.text.endswith("…"))
                self.assertEqual(condition.text, expected)
                name_right = window.text_position(name)[0] + tagged_text_width(
                    name.text, name.font, font_spans=name.font_spans,
                )
                condition_x = window.text_position(condition)[0]
                condition_right = condition_x + tagged_text_width(
                    condition.text, condition.font, font_spans=condition.font_spans,
                )
                self.assertLess(name_right, condition_x)
                self.assertLessEqual(condition_right, window.pixel_width - 4)

    def test_accepts_only_confirm_after_animation(self) -> None:
        early_confirm = InputState(confirm=InputButton(triggered=True))
        self.assertFalse(self.overlay.update(early_confirm))
        for _frame in range(RESULT_WAIT_FRAME_COUNT - 1):
            self.overlay.update(InputState())
        for _frame in range(RESULT_ANIMATION_FRAME_COUNT):
            self.overlay.update(InputState())

        self.assertFalse(self.overlay.update(InputState()))
        self.assertTrue(
            self.overlay.update(InputState(confirm=InputButton(triggered=True)))
        )

    def test_cancel_switches_formats_without_changing_hp_mp_or_replaying_growth(self) -> None:
        overlay = self.overlay
        cancel = InputState(cancel=InputButton(triggered=True, held=True))
        self.assertFalse(overlay.update(cancel))
        for _ in range(RESULT_WAIT_FRAME_COUNT - 1):
            overlay.update(InputState())
        for _ in range(RESULT_ANIMATION_FRAME_COUNT):
            self.assertFalse(overlay.update(cancel))
        self.assertFalse(overlay.show_proficiency_gains)
        self.play_se.reset_mock()

        window = overlay.windows[0]
        normal = window.texts
        self.assertEqual(normal[3].text, "%COL_POSITIVE%%KNIFE%１－０２%COL_END%")
        self.assertFalse(overlay.update(cancel))
        self.assertTrue(overlay.show_proficiency_gains)
        self.assertEqual(window.texts[:3], normal[:3])
        self.assertEqual(window.texts[3].text, "%KNIFE%　　＋３")
        self.assertEqual(window.texts[4].text, "%MYSTIC%　　　－　%NETHER%　　　－")
        self.assertFalse(overlay.update(InputState(cancel=InputButton(held=True))))
        self.assertTrue(overlay.show_proficiency_gains)
        self.assertFalse(overlay.update(cancel))
        self.assertEqual(window.texts, normal)
        self.assertFalse(overlay.update(cancel))
        self.assertTrue(overlay.update(InputState(confirm=InputButton(triggered=True))))
        self.play_se.assert_not_called()

    def test_shows_x2_under_only_the_wearers_sprite_in_both_proficiency_views(self) -> None:
        items = load_mock_items()
        party = create_fixture_party(
            items, load_mock_skills(), character_keys=("Fiora", "Cerion"),
        )
        wearer = party[1]
        wearer.equipment = wearer.equipment.replaced({EquipmentSlot.ARM: items["ORDEAL RING"]})
        growth = BattleProgression((EnemyProgressionData(1, 0, 1, 0),)).settle_escape(
            SaveData(), party,
        )
        overlay = BattleResultOverlay(
            party=party, growth=growth, settings=Settings(), fonts=FontResources(),
            character_sprites=object(), palette_shifter=self.palette_shifter,
        )
        ally_window, wearer_window = overlay.windows
        initial_label = next(text for text in wearer_window.texts if text.text == "ｘ２")
        label_x, label_y = wearer_window.text_position(initial_label)
        self.assertEqual((label_x, label_y + initial_label.baseline_offset), (136, 37))
        self.assertEqual(tagged_text_width(initial_label.text, wearer_window.font), 16)
        self.assertNotIn(initial_label.text, [text.text for text in ally_window.texts])

        for _ in range(RESULT_WAIT_FRAME_COUNT + RESULT_ANIMATION_FRAME_COUNT):
            overlay.update(InputState())
        overlay.update(InputState(cancel=InputButton(triggered=True)))

        self.assertTrue(overlay.show_proficiency_gains)
        self.assertIn(initial_label, wearer_window.texts)
        self.assertNotIn(initial_label.text, [text.text for text in ally_window.texts])

    def test_earned_view_shows_the_actual_increase_after_the_mode_cap(self) -> None:
        member = self.party[0]
        mystical = member.proficiency(ProficiencyKind.MYSTIC)
        mystical.level, mystical.progress = 2, 98
        progression = BattleProgression((EnemyProgressionData(9, 0, 1, 0),))
        progression.record_spell_use(member, ProficiencyKind.MYSTIC, (9,), mp_spent=4)
        growth = progression.settle_escape(SaveData(), self.party, proficiency_level_limit=2)
        overlay = BattleResultOverlay(
            party=self.party, growth=growth, settings=Settings(), fonts=FontResources(),
            character_sprites=object(), palette_shifter=self.palette_shifter,
        )
        for _ in range(RESULT_WAIT_FRAME_COUNT + RESULT_ANIMATION_FRAME_COUNT):
            overlay.update(InputState())
        overlay.update(InputState(cancel=InputButton(triggered=True)))

        lines = {text.y: text.text for text in overlay.windows[0].texts}
        self.assertEqual(lines[RESULT_WEAPON_GRID_Y], "%KNIFE%　　　－")
        self.assertEqual(lines[RESULT_SPELL_GRID_Y], "%MYSTIC%　　＋１　%NETHER%　　　－")

    def test_level_nine_uses_growth_color_only_when_the_level_increases(self) -> None:
        member = self.party[0]
        member.awaken()
        knife = member.proficiency(ProficiencyKind.KNIFE)
        knife.level, knife.progress = 9, 98
        mystic = member.proficiency(ProficiencyKind.MYSTIC)
        mystic.level, mystic.progress = 8, 99
        progression = BattleProgression((EnemyProgressionData(9, 0, 1, 0),))
        weapon = member.equipment.weapon_at(EquipmentSlot.RIGHT)
        progression.record_weapon_action(member, (weapon,), (9,))
        progression.record_spell_use(member, ProficiencyKind.MYSTIC, (9,), mp_spent=1)
        growth = progression.settle_escape(SaveData(), self.party)
        overlay = BattleResultOverlay(
            party=self.party, growth=growth, settings=Settings(), fonts=FontResources(),
            character_sprites=object(), palette_shifter=self.palette_shifter,
        )
        for _ in range(RESULT_WAIT_FRAME_COUNT + RESULT_ANIMATION_FRAME_COUNT):
            overlay.update(InputState())

        lines = {text.y: text.text for text in overlay.windows[0].texts}
        self.assertEqual(lines[RESULT_WEAPON_GRID_Y], "%KNIFE%９－９９")
        self.assertIn("%COL_POSITIVE%%MYSTIC%９－", lines[RESULT_SPELL_GRID_Y])

    def test_earned_view_includes_a_weapon_consumed_in_the_battle(self) -> None:
        member = self.party[0]
        member.equipment = member.equipment.replaced({EquipmentSlot.RIGHT: None})
        for _ in range(RESULT_WAIT_FRAME_COUNT + RESULT_ANIMATION_FRAME_COUNT):
            self.overlay.update(InputState())
        window = self.overlay.windows[0]
        self.assertFalse(any(text.y == RESULT_WEAPON_GRID_Y for text in window.texts))

        self.overlay.update(InputState(cancel=InputButton(triggered=True)))

        weapon_line = next(text for text in window.texts if text.y == RESULT_WEAPON_GRID_Y)
        self.assertEqual(weapon_line.text, "%KNIFE%　　＋３")

    def test_right_hand_sword_precedes_shield_in_both_proficiency_views(self) -> None:
        items = load_mock_items()
        party = create_fixture_party(items, load_mock_skills(), character_keys=("Iris",))
        member = party[0]
        sword = items["IRON SWORD"]
        shield = items["MIRROR SHIELD"]
        member.equipment = member.equipment.replaced({
            EquipmentSlot.RIGHT: sword,
            EquipmentSlot.LEFT: shield,
        })
        progression = BattleProgression((EnemyProgressionData(9, 0, 1, 0),))
        progression.record_weapon_action(member, (sword, shield), (9,))
        overlay = BattleResultOverlay(
            party=party, growth=progression.settle_escape(SaveData(), party),
            settings=Settings(), fonts=FontResources(), character_sprites=object(),
            palette_shifter=self.palette_shifter,
        )
        for _ in range(RESULT_WAIT_FRAME_COUNT + RESULT_ANIMATION_FRAME_COUNT):
            overlay.update(InputState())

        def weapon_line() -> str:
            return next(
                text.text for text in overlay.windows[0].texts if text.y == RESULT_WEAPON_GRID_Y
            )

        self.assertRegex(weapon_line(), r"%SWORD%.*　.*%SHIELD%")
        overlay.update(InputState(cancel=InputButton(triggered=True)))
        self.assertTrue(overlay.show_proficiency_gains)
        self.assertRegex(weapon_line(), r"%SWORD%.*　%SHIELD%")

    def test_three_spell_schools_use_both_rows_in_both_proficiency_views(self) -> None:
        party = create_fixture_party(load_mock_items(), load_mock_skills(), character_keys=("Cress",))
        member = party[0]
        nether = member.proficiency(ProficiencyKind.NETHER)
        nether.level, nether.progress = 1, 20
        progression = BattleProgression((EnemyProgressionData(9, 0, 1, 0),))
        progression.record_spell_use(member, ProficiencyKind.NETHER, (9,), mp_spent=121)
        growth = progression.settle_escape(SaveData(), party)
        overlay = BattleResultOverlay(
            party=party, growth=growth, settings=Settings(), fonts=FontResources(),
            character_sprites=object(), palette_shifter=self.palette_shifter,
        )
        for _ in range(RESULT_WAIT_FRAME_COUNT + RESULT_ANIMATION_FRAME_COUNT):
            overlay.update(InputState())
        window = overlay.windows[0]

        def proficiency_lines():
            return tuple(
                text for text in window.texts
                if text.y in (RESULT_WEAPON_GRID_Y, RESULT_SPELL_GRID_Y)
            )

        normal_upper, normal_lower = proficiency_lines()
        self.assertTrue(normal_upper.text.startswith("%ROD%"))
        self.assertIn("　%MYSTIC%", normal_upper.text)
        self.assertTrue(normal_lower.text.startswith("%SACRED%"))
        self.assertIn("　%COL_POSITIVE%%NETHER%２－２０%COL_END%", normal_lower.text)

        overlay.update(InputState(cancel=InputButton(triggered=True)))
        earned_upper, earned_lower = proficiency_lines()
        self.assertEqual(earned_upper.text, "%ROD%　　　－　%MYSTIC%　　　－")
        self.assertEqual(earned_lower.text, "%SACRED%　　　－　%NETHER%＋１００")
        for placement in (normal_upper, normal_lower, earned_upper, earned_lower):
            self.assertEqual(placement.x, RESULT_TEXT_GRID_X)
            right = window.text_position(placement)[0] + tagged_text_width(
                placement.text, placement.font or window.font,
            )
            self.assertLessEqual(right, window.pixel_width - 4)

    def test_right_aligned_guide_tracks_device_and_is_hidden_only_for_six_members(self) -> None:
        texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
        keys = ("Fiora", "Cerion", "Alvan", "Elika", "Ragna", "Dain")
        for count in (5, 6):
            with self.subTest(count=count):
                party = create_fixture_party(load_mock_items(), load_mock_skills(), character_keys=keys[:count])
                progression = BattleProgression((EnemyProgressionData(1, 0, 1, 0),))
                growth = progression.settle_escape(SaveData(), party)
                overlay = BattleResultOverlay(
                    party=party, growth=growth, settings=Settings(), fonts=FontResources(),
                    character_sprites=object(), palette_shifter=self.palette_shifter,
                    texts=texts, input_device=InputDevice.GAMEPAD,
                )
                if count == 5:
                    self.assertEqual(overlay.toggle_guide_window.texts[0].text, "%GAMEPAD_B%：きりかえ")
                else:
                    self.assertIsNone(overlay.toggle_guide_window)
                for _ in range(RESULT_WAIT_FRAME_COUNT + RESULT_ANIMATION_FRAME_COUNT):
                    overlay.update(InputState(device=InputDevice.GAMEPAD))
                self.assertFalse(overlay.update(InputState(cancel=InputButton(triggered=True))))
                self.assertTrue(overlay.show_proficiency_gains)

                guide = overlay.toggle_guide_window
                if count == 6:
                    self.assertIsNone(guide)
                else:
                    placement, = guide.texts
                    self.assertTrue(guide.transparent)
                    self.assertEqual(placement.text, "%KEY_X%：きりかえ")
                    x, y = guide.text_position(placement)
                    self.assertEqual(x + tagged_text_width(placement.text, placement.font), 248)
                    self.assertGreaterEqual(y, 224)
                with (
                    patch("ui.battle_result.pyxel.cls"),
                    patch("ui.battle_result.pyxel.blt"),
                    patch.object(type(overlay.windows[0]), "draw", autospec=True) as draw_window,
                ):
                    overlay.draw()
                self.assertEqual(draw_window.call_args_list, [
                    *(call(window) for window in overlay.windows),
                    *([call(guide)] if guide is not None else []),
                ])

    def test_new_spell_notices_precede_result_completion(self) -> None:
        before = self.overlay.growth.before[0]
        after = self.overlay.growth.after[0]
        old = before.proficiencies[ProficiencyKind.SACRED]
        new = replace(old, level=3, progress=0)
        before_proficiencies = dict(before.proficiencies)
        after_proficiencies = dict(after.proficiencies)
        before_proficiencies[ProficiencyKind.SACRED] = replace(old, level=1)
        after_proficiencies[ProficiencyKind.SACRED] = new
        growth = replace(
            self.overlay.growth,
            before=(replace(before, proficiencies=before_proficiencies),),
            after=(replace(
                after, proficiencies=after_proficiencies, ability_bonuses=AbilityBonuses(1),
            ),),
        )
        overlay = BattleResultOverlay(
            party=self.party,
            growth=growth,
            settings=Settings(),
            fonts=FontResources(),
            character_sprites=object(),
            palette_shifter=self.palette_shifter,
            spells=tuple(load_mock_spells().values()),
            texts=TextCatalog.from_json(FIXTURE_DIR / "texts.json"),
        )
        self.assertIsNotNone(overlay.spell_learned_popup)
        self.assertEqual(len(overlay.spell_learned_popup.notices), 2)
        self.assertEqual(
            tuple(spell.key for _, spell in overlay.spell_learned_popup.notices),
            ("CURE", "PROTECTION"),
        )
        for _frame in range(RESULT_WAIT_FRAME_COUNT + RESULT_ANIMATION_FRAME_COUNT):
            self.assertFalse(overlay.update(InputState()))
        cancel = InputState(cancel=InputButton(triggered=True, held=True))
        self.assertFalse(overlay.update(cancel))
        self.assertEqual(overlay.spell_learned_popup.index, 1)
        self.assertFalse(overlay.show_proficiency_gains)
        self.assertFalse(overlay.update(InputState(cancel=InputButton(held=True))))
        self.assertEqual(overlay.spell_learned_popup.index, 1)
        confirm = InputState(confirm=InputButton(triggered=True))
        self.assertFalse(overlay.update(confirm))
        self.assertIsNone(overlay.spell_learned_popup)
        self.assertFalse(overlay.show_proficiency_gains)
        self.assertEqual(len(overlay.ability_notices), 1)
        self.assertFalse(overlay.update(confirm))
        self.assertFalse(overlay.ability_notices)
        self.assertFalse(overlay.update(cancel))
        self.assertTrue(overlay.show_proficiency_gains)
        self.assertTrue(overlay.update(confirm))

    def test_growth_notifies_level_spells_and_any_unsealed_ultimate(self) -> None:
        spells = load_mock_spells()
        cases = (
            ("Fiora", ProficiencyKind.MYSTIC, 7, (), ("TELEPORT",)),
            ("Fiora", ProficiencyKind.MYSTIC, 8, {"REVIVE2"}, ("FREEZE2",)),
            ("Fiora", ProficiencyKind.MYSTIC, 8, {"DISTORTION"}, ("FREEZE2", "DISTORTION")),
            ("Cerion", ProficiencyKind.SACRED, 8, {"DISTORTION"}, ("PUNISH",)),
            ("Cerion", ProficiencyKind.SACRED, 8, {"REVIVE2"}, ("PUNISH", "REVIVE2")),
        )
        for member_key, kind, before_level, event_spell_keys, expected in cases:
            with self.subTest(member=member_key, before_level=before_level, keys=event_spell_keys):
                party = create_fixture_party(
                    load_mock_items(), load_mock_skills(), character_keys=("Fiora", "Cerion"),
                    internal_level=50,
                )
                member = next(member for member in party if member.definition.key == member_key)
                if member_key == "Fiora" and before_level == 8:
                    member.awaken()
                proficiency = member.proficiency(kind)
                proficiency.level, proficiency.progress = before_level, 99
                progression = BattleProgression((EnemyProgressionData(20, 0, 1, 0),))
                progression.record_spell_use(member, kind, (20,), mp_spent=3)
                save_data = SaveData(experience=required_experience_for_level(member.internal_level))
                growth = progression.settle(save_data, party)
                self.assertEqual(proficiency.level, before_level + 1)
                overlay = BattleResultOverlay(
                    party=party, growth=growth, settings=Settings(), fonts=FontResources(),
                    character_sprites=object(), palette_shifter=self.palette_shifter,
                    spells=tuple(spells.values()), event_spell_keys=event_spell_keys,
                    texts=TextCatalog.from_json(FIXTURE_DIR / "texts.json"),
                )
                self.assertEqual(
                    overlay.spell_learned_popup.notices,
                    tuple((member, spells[key]) for key in expected),
                )

    def test_marks_level_and_max_hp_growth_with_positive_color(self) -> None:
        for _frame in range(
            RESULT_WAIT_FRAME_COUNT + RESULT_ANIMATION_FRAME_COUNT
        ):
            self.overlay.update(InputState())

        texts = [placement.text for placement in self.overlay.windows[0].texts]
        hp_text = next(text for text in texts if text.startswith("ＨＰ"))
        self.assertNotIn("%COL_POSITIVE%ＨＰ", hp_text)
        self.assertIn("／%COL_POSITIVE%", hp_text)
        self.assertTrue(hp_text.endswith("%COL_END%"))
        self.assertTrue(
            any("%COL_POSITIVE%%KNIFE%" in text for text in texts)
        )

    def test_plays_se_two_only_when_a_displayed_number_changes(self) -> None:
        for _frame in range(RESULT_WAIT_FRAME_COUNT):
            self.overlay.update(InputState())
        self.play_se.assert_not_called()

        previous = self.overlay._displayed_numbers(0)
        changed_frame_count = 0
        for _frame in range(RESULT_ANIMATION_FRAME_COUNT):
            self.overlay.update(InputState())
            current = self.overlay._displayed_numbers(0)
            if current != previous:
                changed_frame_count += 1
            previous = current

        self.assertGreater(changed_frame_count, 0)
        self.assertEqual(self.play_se.call_count, changed_frame_count)
        self.play_se.assert_called_with(RESULT_INCREMENT_SE_ID)

    def test_marks_only_the_max_mp_number_with_positive_color(self) -> None:
        before = self.overlay.growth.before[0]
        growth = replace(
            self.overlay.growth,
            after=(replace(before, max_mp=before.max_mp + 1),),
        )
        overlay = BattleResultOverlay(
            party=self.party,
            growth=growth,
            settings=Settings(),
            fonts=FontResources(),
            character_sprites=object(),
            palette_shifter=self.palette_shifter,
        )
        for _frame in range(
            RESULT_WAIT_FRAME_COUNT + RESULT_ANIMATION_FRAME_COUNT
        ):
            overlay.update(InputState())

        mp_text = next(
            placement.text
            for placement in overlay.windows[0].texts
            if placement.text.startswith("ＭＰ")
        )
        self.assertNotIn("%COL_POSITIVE%ＭＰ", mp_text)
        self.assertIn("／%COL_POSITIVE%", mp_text)
        self.assertTrue(mp_text.endswith("%COL_END%"))

    def test_marks_max_mp_only_after_the_displayed_value_increases(self) -> None:
        original = self.overlay.growth.before[0]
        before = replace(original, mp=min(original.mp, 16), max_mp=16)
        after = replace(before, max_mp=24)
        overlay = BattleResultOverlay(
            party=self.party,
            growth=replace(self.overlay.growth, before=(before,), after=(after,)),
            settings=Settings(),
            fonts=FontResources(),
            character_sprites=object(),
            palette_shifter=self.palette_shifter,
        )

        def mp_text() -> str:
            return next(
                placement.text
                for placement in overlay.windows[0].texts
                if placement.text.startswith("ＭＰ")
            )

        self.assertEqual(overlay._snapshot(0).max_mp, 16)
        self.assertNotIn("%COL_POSITIVE%", mp_text())
        for _frame in range(RESULT_WAIT_FRAME_COUNT):
            overlay.update(InputState())
        for _frame in range(3):
            overlay.update(InputState())
            self.assertEqual(overlay._snapshot(0).max_mp, 16)
            self.assertNotIn("%COL_POSITIVE%", mp_text())

        overlay.update(InputState())

        self.assertEqual(overlay._snapshot(0).max_mp, 17)
        self.assertIn("／%COL_POSITIVE%", mp_text())

    def test_uses_normal_pose_for_death_and_ailment_pose_for_poison_or_paralysis(self) -> None:
        member = self.party[0]
        sprite_y = member.definition.battle_sprite * 32

        member.poisoned = True
        self.assertEqual(
            member_battle_sprite_region(member),
            (RESULT_AILMENT_SPRITE_SOURCE_X, sprite_y, 16, 32),
        )

        member.poisoned = False
        member.paralyzed = True
        self.assertEqual(
            member_battle_sprite_region(member),
            (RESULT_AILMENT_SPRITE_SOURCE_X, sprite_y, 16, 32),
        )

        member.hp = 0
        member.poisoned = True
        self.assertEqual(
            member_battle_sprite_region(member),
            (0, sprite_y, 16, 32),
        )

    def test_celebrates_only_members_with_stat_or_level_growth(self) -> None:
        before = self.overlay.growth.before[0]
        proficiency = before.proficiencies[ProficiencyKind.KNIFE]
        for field in ("internal_level", "max_hp", "max_mp", "hp", "mp", "progress", "level", "unchanged"):
            with self.subTest(field=field):
                after = before
                if field in ("progress", "level"):
                    proficiencies = dict(before.proficiencies)
                    proficiencies[ProficiencyKind.KNIFE] = replace(
                        proficiency, **{field: getattr(proficiency, field) + 1}
                    )
                    after = replace(before, proficiencies=proficiencies)
                elif field != "unchanged":
                    after = replace(before, **{field: getattr(before, field) + 1})
                overlay = BattleResultOverlay(
                    party=self.party,
                    growth=replace(self.overlay.growth, before=(before,), after=(after,)),
                    settings=Settings(), fonts=FontResources(), character_sprites=object(),
                    palette_shifter=self.palette_shifter,
                )
                self.assertEqual(
                    overlay.celebrating_members,
                    (field in ("internal_level", "max_hp", "max_mp", "level"),),
                )

    def test_growth_pose_starts_after_interpolation_and_stops_after_seventy_frames(self) -> None:
        with patch("ui.battle_result.pyxel.cls"), patch("ui.battle_result.pyxel.blt") as blt, patch.object(type(self.overlay.windows[0]), "draw"):
            self.overlay.draw()
            self.assertEqual(blt.call_args.args[3], 0)
            for _ in range(RESULT_WAIT_FRAME_COUNT + RESULT_ANIMATION_FRAME_COUNT):
                self.overlay.update(InputState())
                self.assertEqual(self.overlay.victory_motion_frame, 0)
            for frame in range(1, VICTORY_MOTION_LIMIT + 1):
                self.overlay.update(InputState())
                self.overlay.draw()
                expected = VICTORY_SPRITE_SOURCE_X if 10 <= frame < 30 or 50 <= frame < 70 else 0
                self.assertEqual(blt.call_args.args[3], expected)
            for _ in range(40):
                self.overlay.update(InputState())
            self.overlay.draw()
            self.assertEqual(self.overlay.victory_motion_frame, 70)
            self.assertEqual(blt.call_args.args[3], 0)

    def test_growth_pose_overrides_poison_but_respects_paralysis_and_death(self) -> None:
        member = self.party[0]
        member.poisoned = True
        self.assertEqual(member_battle_sprite_region(member, victory_frame=10)[0], VICTORY_SPRITE_SOURCE_X)
        member.paralyzed = True
        for frame in (0, 10, 30, 50, 70):
            with self.subTest(condition="paralysis", frame=frame):
                self.assertEqual(
                    member_battle_sprite_region(member, victory_frame=frame)[0],
                    RESULT_AILMENT_SPRITE_SOURCE_X,
                )
        member.hp = 0
        for frame in (0, 10, 30, 50, 70):
            with self.subTest(condition="death", frame=frame):
                self.assertEqual(
                    member_battle_sprite_region(member, victory_frame=frame)[0],
                    0,
                )


if __name__ == "__main__":
    unittest.main()
