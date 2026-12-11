from __future__ import annotations

import unittest

from tests.game_data_fixtures import load_mock_items

from item import EquipmentSlot
from member import AbilityPoints, Member, ProficiencyKind
from systems.spell_progression import (
    apply_menu_spell_proficiency_growth,
    menu_spell_proficiency_gain,
)


PROFICIENCIES = {kind.value: 0 for kind in ProficiencyKind}


def member_record() -> dict[str, object]:
    return {
        "name_en": "Mage",
        "name_ja": "Mage",
        "type": "SUB",
        "race": "HUMAN",
        "gender": "MALE",
        "lv_diff": 0,
        "base_hp": 40,
        "base_mp": 20,
        "base_str": 10,
        "base_agi": 10,
        "base_mag": 20,
        "face_x": 0,
        "face_y": 0,
        **PROFICIENCIES,
        "eq_spear": 2,
        "eq_shield": 2,
        "sp_mystic": 1,
        "sp_sacred": 2,
        "sp_nether": 1,
    }


class MenuSpellProgressionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.member = Member.from_record(member_record())
        self.party = (self.member,)

    def test_gain_uses_highest_weapon_mystic_or_nether_level_in_party(self) -> None:
        ally = Member.from_record({**member_record(), "name_en": "Ally"})
        party = (self.member, ally)
        self.member.proficiency(ProficiencyKind.SACRED).level = 4
        ally.proficiency(ProficiencyKind.SACRED).level = 9
        ally.proficiency(ProficiencyKind.SHIELD).level = 9
        self.member.proficiency(ProficiencyKind.SPEAR).level = 5

        for kind, level, expected in (
            (ProficiencyKind.MYSTIC, 6, 12),
            (ProficiencyKind.SPEAR, 7, 15),
            (ProficiencyKind.NETHER, 8, 18),
        ):
            with self.subTest(kind=kind):
                ally.proficiency(kind).level = level
                self.assertEqual(
                    menu_spell_proficiency_gain(
                        self.member, ProficiencyKind.SACRED, party=party, mp_spent=15,
                    ),
                    expected,
                )

    def test_gain_never_reduces_proficiency(self) -> None:
        self.member.proficiency(ProficiencyKind.SACRED).level = 8
        self.member.proficiency(ProficiencyKind.SPEAR).level = 4

        self.assertEqual(
            menu_spell_proficiency_gain(
                self.member, ProficiencyKind.SACRED, party=self.party, mp_spent=20,
            ),
            0,
        )

    def test_menu_spell_at_the_proficiency_cap_does_not_award_ability_points(self) -> None:
        sacred = self.member.proficiency(ProficiencyKind.SACRED)
        sacred.level, sacred.progress = 9, 99
        self.member.proficiency(ProficiencyKind.SPEAR).level = 9
        self.member.ability_points = AbilityPoints(magic=99)

        growth = apply_menu_spell_proficiency_growth(
            self.member, ProficiencyKind.SACRED, party=self.party, mp_spent=4,
        )

        self.assertEqual(growth.applied_amount, 0)
        self.assertEqual(self.member.ability_points.magic, 99)
        self.assertEqual(self.member.permanent_abilities.magic, 20)

    def test_zero_mp_cost_gives_no_growth_even_with_a_higher_weapon_level(self) -> None:
        self.member.proficiency(ProficiencyKind.SPEAR).level = 8
        self.assertEqual(
            menu_spell_proficiency_gain(
                self.member, ProficiencyKind.SACRED, party=self.party, mp_spent=0,
            ),
            0,
        )

    def test_application_carries_level_and_refreshes_max_mp(self) -> None:
        self.member.proficiency(ProficiencyKind.MYSTIC).level = 4
        sacred = self.member.proficiency(ProficiencyKind.SACRED)
        sacred.level = 1
        sacred.progress = 98
        self.member.max_mp = 1

        growth = apply_menu_spell_proficiency_growth(
            self.member,
            ProficiencyKind.SACRED,
            party=self.party,
            mp_spent=3,
        )

        self.assertEqual((growth.before_total, growth.after_total), (198, 203))
        self.assertEqual((sacred.level, sacred.progress), (2, 3))
        self.assertGreater(self.member.max_mp, 1)

    def test_ordeal_ring_doubles_menu_spell_gain_before_the_proficiency_ceiling(self) -> None:
        ring = load_mock_items()["ORDEAL RING"]
        self.member.equipment = self.member.equipment.replaced({EquipmentSlot.ARM: ring})
        sacred = self.member.proficiency(ProficiencyKind.SACRED)
        self.member.proficiency(ProficiencyKind.MYSTIC).level = 4

        for level_limit, expected in ((None, 16), (2, 11)):
            with self.subTest(level_limit=level_limit):
                sacred.level, sacred.progress = 2, 88
                growth = apply_menu_spell_proficiency_growth(
                    self.member,
                    ProficiencyKind.SACRED,
                    party=self.party,
                    mp_spent=4,
                    proficiency_level_limit=level_limit,
                )
                self.assertEqual(growth.applied_amount, expected)

    def test_application_limits_mp_growth_to_one_spell_level_step(self) -> None:
        self.member.internal_level = 5
        sacred = self.member.proficiency(ProficiencyKind.SACRED)
        sacred.level, sacred.progress = 1, 98
        self.member.proficiency(ProficiencyKind.SPEAR).level = 1

        growth = apply_menu_spell_proficiency_growth(
            self.member,
            ProficiencyKind.SACRED,
            party=self.party,
            mp_spent=1,
        )

        self.assertEqual((growth.before_total, growth.after_total), (198, 200))
        self.assertEqual(sacred.level, 2)
        self.assertEqual((self.member.max_mp, self.member.mp_applied_level), (17, 1))
        self.assertEqual(self.member.calculated_max_mp(), 21)

    def test_rejects_weapon_proficiency_and_invalid_mp(self) -> None:
        with self.assertRaisesRegex(ValueError, "spell school"):
            menu_spell_proficiency_gain(
                self.member,
                ProficiencyKind.SWORD,
                party=self.party,
                mp_spent=1,
            )
        with self.assertRaisesRegex(TypeError, "integer"):
            menu_spell_proficiency_gain(
                self.member,
                ProficiencyKind.MYSTIC,
                party=self.party,
                mp_spent=True,
            )

    def test_menu_growth_stops_at_ceiling_without_mp_level_growth(self) -> None:
        sacred = self.member.proficiency(ProficiencyKind.SACRED)
        self.member.proficiency(ProficiencyKind.SPEAR).level = 9
        for mode_limit, ceiling in ((2, 2), (4, 4), (None, 9)):
            with self.subTest(mode_limit=mode_limit):
                sacred.level, sacred.progress = ceiling, 98
                original_mp = self.member.max_mp
                growth = apply_menu_spell_proficiency_growth(
                    self.member, ProficiencyKind.SACRED,
                    party=self.party, mp_spent=100, proficiency_level_limit=mode_limit,
                )
                self.assertEqual(growth.applied_amount, 1)
                self.assertEqual((sacred.level, sacred.progress), (ceiling, 99))
                self.assertEqual(self.member.max_mp, original_mp)
                growth = apply_menu_spell_proficiency_growth(
                    self.member, ProficiencyKind.SACRED,
                    party=self.party, mp_spent=100, proficiency_level_limit=mode_limit,
                )
                self.assertEqual(growth.applied_amount, 0)

    def test_menu_growth_preserves_joining_spell_level_above_limit(self) -> None:
        sacred = self.member.proficiency(ProficiencyKind.SACRED)
        sacred.level, sacred.progress = 5, 17
        self.member.proficiency(ProficiencyKind.SPEAR).level = 6
        growth = apply_menu_spell_proficiency_growth(
            self.member, ProficiencyKind.SACRED,
            party=self.party, mp_spent=100, proficiency_level_limit=4,
        )
        self.assertEqual(growth.applied_amount, 0)
        self.assertEqual((sacred.level, sacred.progress), (5, 17))


if __name__ == "__main__":
    unittest.main()
