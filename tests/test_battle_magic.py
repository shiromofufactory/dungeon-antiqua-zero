from __future__ import annotations

import unittest

from app.battle_magic import (
    battle_healing_amount,
    DA2_DEFAULT_ITEM_SPELL_ABILITY,
    SpellAffinity,
    member_spell_ability,
    member_spell_modifier,
    poison_tick_damage,
    resolve_healing,
    resolve_pray_recovery,
    resolve_spell_damage,
    resolve_status_spell,
    spell_cast_delay,
)
from app.resistance import ResistanceType
from app.systems.event_progression import party_magic_power_permille


class MagicDecayTest(unittest.TestCase):
    def test_trial_restores_full_power_at_every_level(self) -> None:
        for level, expected in ((1, 995), (20, 900), (90, 550), (99, 505)):
            with self.subTest(level=level):
                self.assertEqual(party_magic_power_permille(level, trial_cleared=False), expected)
                self.assertEqual(party_magic_power_permille(level, trial_cleared=True), 1000)

    def test_damage_scales_after_affinity_and_rounds_down(self) -> None:
        for power, expected in ((995, 199), (550, 110), (505, 101), (1000, 200)):
            with self.subTest(power=power):
                result = resolve_spell_damage(
                    intensity=50, spell_modifier=10, target_spell_defense=0, attribute=None,
                    target_weaknesses=frozenset(), target_resistances=frozenset(),
                    target_is_shadow=True, flying_effective=True, random_factor=0,
                    power_permille=power,
                )
                self.assertEqual(result.damage, expected)

    def test_status_scales_after_minimum_and_weakness_before_roll(self) -> None:
        result = resolve_status_spell(
            spell_modifier=4, rate=1, target_spell_defense=20,
            attribute=ResistanceType.SLEEP, target_weaknesses=frozenset({ResistanceType.SLEEP}),
            target_resistances=frozenset(), success_roll=6, power_permille=505,
        )
        self.assertAlmostEqual(result.success_rate, 11 * 0.505)
        self.assertFalse(result.success)
        self.assertIs(result.affinity, SpellAffinity.WEAK)


class MemberSpellAbilityTest(unittest.TestCase):
    def test_uses_da2_level_adjustment_with_zeros_magic_stat(self) -> None:
        self.assertEqual(
            member_spell_ability(magic=20, internal_level=49),
            40,
        )


class MemberSpellModifierTest(unittest.TestCase):
    def test_combines_magic_spell_level_and_internal_level(self) -> None:
        self.assertEqual(
            member_spell_modifier(
                magic=32,
                spell_level=8,
                internal_level=50,
            ),
            34,
        )


class PrayRecoveryTest(unittest.TestCase):
    def test_pray_success_rate_uses_magic_and_level_without_rounding(self) -> None:
        for magic, level, roll, factor, expected in (
            (0, 1, 0, 0.5, None),
            (23, 1, 3587, 0.0, 20),
            (23, 1, 3588, 0.5, None),
            (32, 1, 4991, 1.0, 29),
            (32, 1, 4992, 0.5, None),
            (32, 53, 9984, 0.5, None),
            (32, 54, 9999, 0.5, 25),
            (23, 93, 9936, 0.5, None),
            (23, 94, 9999, 0.5, 25),
        ):
            with self.subTest(magic=magic, level=level, roll=roll):
                self.assertEqual(
                    resolve_pray_recovery(
                        magic=magic, internal_level=level,
                        success_roll=roll, random_factor=factor,
                    ),
                    expected,
                )


class SpellCastDelayTest(unittest.TestCase):
    def test_school_level_and_equipment_reduce_delay(self) -> None:
        for level, normal, reduced in ((0, 17, 9), (1, 16, 8), (9, 8, 0)):
            with self.subTest(level=level):
                self.assertEqual(spell_cast_delay(spell_level=level), normal)
                self.assertEqual(
                    spell_cast_delay(spell_level=level, reduced_wait=True),
                    reduced,
                )

    def test_each_mastered_school_reduces_the_signed_delay(self) -> None:
        for count in range(4):
            with self.subTest(count=count):
                self.assertEqual(
                    spell_cast_delay(spell_level=5, mastered_school_count=count),
                    12 - count,
                )
                self.assertEqual(
                    spell_cast_delay(
                        spell_level=9, reduced_wait=True, mastered_school_count=count,
                    ),
                    -count,
                )


class ResolveSpellDamageTest(unittest.TestCase):
    def test_uses_zero_damage_formula_at_each_random_bound(self) -> None:
        common = {
            "intensity": 15,
            "spell_modifier": 10,
            "target_spell_defense": 20,
            "attribute": ResistanceType.FIRE,
            "target_weaknesses": frozenset(),
            "target_resistances": frozenset(),
        }

        self.assertEqual(resolve_spell_damage(**common, random_factor=0).damage, 24)
        self.assertEqual(resolve_spell_damage(**common, random_factor=1).damage, 30)

    def test_affinities_triple_weakness_and_third_resistance(self) -> None:
        common = {
            "intensity": 15,
            "spell_modifier": 10,
            "target_spell_defense": 20,
            "attribute": ResistanceType.FIRE,
            "random_factor": 0,
        }
        weak = resolve_spell_damage(
            **common,
            target_weaknesses=frozenset((ResistanceType.FIRE,)),
            target_resistances=frozenset(),
        )
        resist = resolve_spell_damage(
            **common,
            target_weaknesses=frozenset(),
            target_resistances=frozenset((ResistanceType.FIRE,)),
        )

        self.assertEqual((weak.damage, weak.affinity), (72, SpellAffinity.WEAK))
        self.assertEqual(
            (resist.damage, resist.affinity),
            (8, SpellAffinity.RESIST),
        )

    def test_resistance_takes_priority_when_both_affinities_are_registered(self) -> None:
        result = resolve_spell_damage(
            intensity=15,
            spell_modifier=10,
            target_spell_defense=20,
            attribute=ResistanceType.FIRE,
            target_weaknesses=frozenset((ResistanceType.FIRE,)),
            target_resistances=frozenset((ResistanceType.FIRE,)),
            random_factor=0,
        )

        self.assertEqual((result.damage, result.affinity), (8, SpellAffinity.RESIST))

    def test_flying_effective_magic_doubles_damage_without_an_attribute(self) -> None:
        result = resolve_spell_damage(
            intensity=15,
            spell_modifier=10,
            target_spell_defense=20,
            attribute=None,
            target_weaknesses=frozenset(),
            target_resistances=frozenset(),
            target_is_shadow=True,
            flying_effective=True,
            random_factor=0,
        )

        self.assertEqual((result.damage, result.affinity), (48, SpellAffinity.WEAK))

    def test_death_attribute_does_not_gain_flying_effect(self) -> None:
        result = resolve_spell_damage(
            intensity=15,
            spell_modifier=10,
            target_spell_defense=20,
            attribute=ResistanceType.DEATH,
            target_weaknesses=frozenset(),
            target_resistances=frozenset(),
            target_is_shadow=True,
            random_factor=0,
        )
        self.assertEqual((result.damage, result.affinity), (24, SpellAffinity.NORMAL))


class ResolveStatusSpellTest(unittest.TestCase):
    def test_uses_da2_twenty_step_roll_with_the_zero_spell_modifier(self) -> None:
        common = {
            "spell_modifier": 20,
            "rate": 6,
            "target_spell_defense": 12,
            "attribute": ResistanceType.SLEEP,
            "target_weaknesses": frozenset(),
            "target_resistances": frozenset(),
        }

        success = resolve_status_spell(**common, success_roll=9)
        failure = resolve_status_spell(**common, success_roll=10)

        self.assertEqual(success.success_rate, 10)
        self.assertTrue(success.success)
        self.assertFalse(failure.success)

    def test_weakness_adds_ten_to_da2_success_rate(self) -> None:
        result = resolve_status_spell(
            spell_modifier=4,
            rate=1,
            target_spell_defense=20,
            attribute=ResistanceType.SLEEP,
            target_weaknesses=frozenset((ResistanceType.SLEEP,)),
            target_resistances=frozenset(),
            success_roll=10,
        )

        self.assertEqual(result.success_rate, 11)
        self.assertTrue(result.success)
        self.assertIs(result.affinity, SpellAffinity.WEAK)

    def test_resistance_always_fails_and_takes_priority_over_weakness(self) -> None:
        result = resolve_status_spell(
            spell_modifier=100,
            rate=100,
            target_spell_defense=0,
            attribute=ResistanceType.SLEEP,
            target_weaknesses=frozenset((ResistanceType.SLEEP,)),
            target_resistances=frozenset((ResistanceType.SLEEP,)),
            success_roll=0,
        )

        self.assertFalse(result.success)
        self.assertEqual(result.success_rate, 0)
        self.assertIs(result.affinity, SpellAffinity.RESIST)


class PoisonTickDamageTest(unittest.TestCase):
    def test_rounds_up_one_sixteenth_and_doubles_for_poison_weakness(self) -> None:
        self.assertEqual(poison_tick_damage(max_hp=1), 1)
        self.assertEqual(poison_tick_damage(max_hp=17), 2)
        self.assertEqual(poison_tick_damage(max_hp=17, weak_to_poison=True), 3)


class BattleHealingAmountTest(unittest.TestCase):
    def test_rounds_up_one_sixteenth_for_each_recovery_level(self) -> None:
        self.assertEqual(battle_healing_amount(max_hp=1, healing=1), 1)
        self.assertEqual(battle_healing_amount(max_hp=17, healing=1), 2)
        self.assertEqual(battle_healing_amount(max_hp=17, healing=2), 3)

    def test_preserves_negative_healing_as_damage(self) -> None:
        self.assertEqual(battle_healing_amount(max_hp=17, healing=-1), -2)


class ResolveHealingTest(unittest.TestCase):
    def test_matches_da2_heal_formula_at_each_random_bound(self) -> None:
        self.assertEqual(
            resolve_healing(
                intensity=20,
                ability=40,
                current_hp=10,
                max_hp=200,
                random_factor=0.0,
            ).amount,
            65,
        )
        self.assertEqual(
            resolve_healing(
                intensity=20,
                ability=40,
                current_hp=10,
                max_hp=200,
                random_factor=0.5,
            ).amount,
            81,
        )
        self.assertEqual(
            resolve_healing(
                intensity=20,
                ability=40,
                current_hp=10,
                max_hp=200,
                random_factor=1.0,
            ).amount,
            97,
        )

    def test_zero_intensity_fully_heals_and_cures_like_da2_healing3(self) -> None:
        result = resolve_healing(
            intensity=0,
            ability=DA2_DEFAULT_ITEM_SPELL_ABILITY,
            current_hp=23,
            max_hp=100,
            random_factor=0.5,
        )

        self.assertEqual(result.amount, 77)
        self.assertTrue(result.cures_ailments)


if __name__ == "__main__":
    unittest.main()
