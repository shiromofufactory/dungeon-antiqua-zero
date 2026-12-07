from __future__ import annotations

from dataclasses import replace
import unittest

from tests.game_data_fixtures import (
    load_mock_items,
    load_mock_party,
    load_fixture_records,
    load_mock_skills,
    load_mock_spells,
)
from event_flags import (
    ABYSS_NOVA_UNSEALED,
    MYSTIC_ULTIMATE_UNSEALED,
    REVIVE2_UNSEALED,
    unlocked_event_spell_keys,
)
from localization import Localizer
from resistance import ResistanceType
from spell import SPELL_PROFICIENCY_BY_TYPE, Spell, SpellAction, SpellDataError, SpellType
from state import Language


class SpellTest(unittest.TestCase):
    def setUp(self) -> None:
        self.spells = load_mock_spells()
        self.party = load_mock_party(load_mock_items(), load_mock_skills())

    def test_parses_enum_type_and_localized_display_data(self) -> None:
        spell = self.spells["FIRE1"]

        self.assertEqual(spell.type, SpellType.MYSTIC)
        self.assertEqual(spell.level, 1)
        self.assertEqual(spell.mp, 2)
        self.assertFalse(spell.on_camp)
        self.assertTrue(spell.to_enemy)
        self.assertFalse(spell.to_all)
        self.assertIs(spell.action, SpellAction.DAMAGE)
        self.assertIs(spell.attribute, ResistanceType.FIRE)
        self.assertEqual(spell.rate, 0)
        self.assertEqual(
            spell.localized_name(Localizer(Language.JAPANESE)),
            "ファイア１",
        )
        self.assertEqual(
            spell.localized_display_name(Localizer(Language.JAPANESE)),
            "%MYSTIC%ファイア１",
        )
        self.assertEqual(
            spell.localized_description(Localizer(Language.JAPANESE)),
            (
                "てき１たいに%FIRE%ほのおぞくせいの",
                "ダメージ（ばいりつ：１５）",
            ),
        )

    def test_learning_uses_each_members_spell_proficiency_level(self) -> None:
        fiora, cerion, alvan, _elika, ragna, _dain = self.party
        slow = self.spells["SLOW"]
        mystic = alvan.proficiency(SPELL_PROFICIENCY_BY_TYPE[slow.type])
        mystic.level = 1

        self.assertTrue(self.spells["FIRE1"].is_learned_by(fiora))
        self.assertTrue(self.spells["POISON1"].is_learned_by(fiora))
        self.assertFalse(self.spells["HEALING1"].is_learned_by(fiora))
        self.assertTrue(self.spells["HEALING1"].is_learned_by(cerion))
        self.assertTrue(self.spells["FIRE1"].is_learned_by(alvan))
        self.assertFalse(slow.is_learned_by(alvan))
        mystic.level = 2
        self.assertTrue(slow.is_learned_by(alvan))
        self.assertFalse(self.spells["FIRE1"].is_learned_by(ragna))

    def test_level_zero_requires_explicit_event_acquisition(self) -> None:
        fiora = self.party[0]
        event_spell = replace(self.spells["FIRE1"], level=0)

        self.assertFalse(event_spell.is_learned_by(fiora))
        self.assertTrue(event_spell.is_learned_by(fiora, {event_spell.key}))

    def test_ultimate_spells_require_their_own_seal_and_spell_level_nine(self) -> None:
        fiora, cerion, _alvan, _elika, ragna, _dain = self.party
        fiora.awaken()
        cases = (
            (MYSTIC_ULTIMATE_UNSEALED, "DISTORTION", fiora, ragna),
            (REVIVE2_UNSEALED, "REVIVE2", cerion, fiora),
            (ABYSS_NOVA_UNSEALED, "ABYSS NOVA", fiora, ragna),
        )
        for flag_id, spell_key, eligible, ineligible in cases:
            with self.subTest(flag_id=flag_id):
                keys = unlocked_event_spell_keys({flag_id})
                spell = self.spells[spell_key]
                proficiency = eligible.proficiency(SPELL_PROFICIENCY_BY_TYPE[spell.type])

                self.assertEqual(keys, {spell_key})
                proficiency.level, proficiency.progress = 8, 99
                self.assertFalse(spell.is_learned_by(eligible, keys))
                proficiency.add_progress(1)
                self.assertEqual(proficiency.level, 9)
                self.assertFalse(spell.is_learned_by(eligible, self.spells.keys() - keys))
                self.assertTrue(spell.is_learned_by(eligible, keys))
                self.assertFalse(spell.is_learned_by(ineligible, keys))

    def test_item_effect_records_are_not_member_spells(self) -> None:
        self.assertFalse(self.spells["POTION"].is_learned_by(self.party[0]))
        self.assertEqual(
            self.spells["POTION"].localized_display_name(
                Localizer(Language.JAPANESE)
            ),
            "－",
        )

    def test_standard_display_name_uses_each_spell_school_icon(self) -> None:
        localizer = Localizer(Language.JAPANESE)
        expected = {
            "FIRE1": "%MYSTIC%ファイア１",
            "HEALING1": "%SACRED%ヒーリング１",
            "SLEEP": "%NETHER%スリープ",
        }

        for key, display_name in expected.items():
            with self.subTest(spell=key):
                self.assertEqual(
                    self.spells[key].localized_display_name(localizer),
                    display_name,
                )

    def test_rejects_legacy_numeric_spell_type(self) -> None:
        record = dict(load_fixture_records("spells.json")[0])
        record["type"] = 1

        with self.assertRaisesRegex(SpellDataError, "type must be a string"):
            Spell.from_record(record)

    def test_empty_attribute_is_normalized_to_none(self) -> None:
        self.assertIsNone(self.spells["SPARK"].attribute)

    def test_air_blade_keeps_flying_effect_without_an_elemental_attribute(self) -> None:
        self.assertIsNone(self.spells["AIR BLADE"].attribute)
        self.assertEqual(self.spells["AIR BLADE"].effective_race, "FLYING")
        record = dict(load_fixture_records("spells.json")[0])
        for race in (None, True, "unknown"):
            with self.subTest(race=race):
                with self.assertRaisesRegex(SpellDataError, "spell.race"):
                    Spell.from_record({**record, "race": race})

    def test_rejects_unknown_attribute_code(self) -> None:
        record = dict(load_fixture_records("spells.json")[0])
        record["attr"] = "雷"

        with self.assertRaisesRegex(SpellDataError, "unsupported spell.attr"):
            Spell.from_record(record)

    def test_rejects_negative_status_rate(self) -> None:
        record = dict(load_fixture_records("spells.json")[0])
        record["rate"] = -1

        with self.assertRaisesRegex(SpellDataError, "rate must be at least 0"):
            Spell.from_record(record)


if __name__ == "__main__":
    unittest.main()
