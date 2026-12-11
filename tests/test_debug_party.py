from __future__ import annotations

import unittest
from dataclasses import replace

from tests.game_data_fixtures import (
    load_mock_items,
    load_mock_party,
    load_fixture_records,
    load_mock_skills,
)
from item import ItemSpecial
from member import Ability, EquipmentSlot, FormationRow, ProficiencyKind, required_experience_for_level
from state import SaveData
from systems import (
    DebugPartyEditor,
    DebugPartyError,
    MAX_MEMBER_SKILL_COUNT,
    BattleProgression,
    EnemyProgressionData,
    InventorySystem,
    create_save_document,
    restore_save_document,
)
from field import FieldPosition
from input import Direction


class DebugPartyEditorTest(unittest.TestCase):
    def setUp(self) -> None:
        self.items = load_mock_items()
        self.skills = load_mock_skills()
        self.party = load_mock_party(self.items, self.skills)
        self.records = load_fixture_records("characters.json")
        self.editor = DebugPartyEditor(
            self.records,
            items=self.items,
            skills=self.skills,
            party=self.party,
            shared_experience=0,
        )

    def test_exposes_every_supplied_character_candidate_in_order(self) -> None:
        self.assertEqual(
            [definition.key for definition in self.editor.candidate_definitions],
            [record["name_en"] for record in self.records],
        )
        self.assertEqual(self.editor.baseline_level, 1)

    def test_recreates_party_from_fiora_baseline_and_level_differences(self) -> None:
        cerion = self.editor.member("Cerion")
        for ability in Ability:
            self.assertTrue(cerion.increase_ability(ability))
            cerion.add_battle_ability_points(ability, 2)
        permanent_abilities = cerion.permanent_abilities
        spear = cerion.proficiency(ProficiencyKind.SPEAR)
        spear.level, spear.progress = 4, 37
        sacred = cerion.proficiency(ProficiencyKind.SACRED)
        sacred.level, sacred.progress = 9, 99
        self.editor.toggle_member_skill("Cerion", "Aim")
        self.editor.toggle_member_skill("Cerion", "Hide")

        self.editor.set_baseline_level(90)

        members = {member.definition.key: member for member in self.editor.party}
        self.assertEqual(members["Fiora"].internal_level, 90)
        self.assertEqual(members["Cerion"].internal_level, 92)
        self.assertEqual(members["Alvan"].internal_level, 99)
        self.assertEqual(members["Cerion"].permanent_abilities, permanent_abilities)
        self.assertEqual(members["Cerion"].ability_points, cerion.ability_points)
        self.assertEqual(
            (members["Cerion"].hp, members["Cerion"].max_hp),
            (members["Cerion"].max_hp, members["Cerion"].max_hp),
        )
        self.assertEqual(
            (members["Cerion"].mp, members["Cerion"].max_mp),
            (members["Cerion"].calculated_max_mp(),) * 2,
        )
        self.assertEqual([skill.key for skill in members["Cerion"].skills], ["Hide"])
        updated_spear = members["Cerion"].proficiency(ProficiencyKind.SPEAR)
        updated_sacred = members["Cerion"].proficiency(ProficiencyKind.SACRED)
        self.assertEqual((updated_spear.level, updated_spear.progress), (4, 37))
        self.assertEqual((updated_sacred.level, updated_sacred.progress), (9, 99))
        self.assertIs(members["Cerion"].formation_row, FormationRow.BACK)

    def test_adds_member_at_level_derived_from_current_baseline(self) -> None:
        self.editor.set_baseline_level(50)
        self.editor.toggle_member("Cerion")
        self.editor.toggle_member("Dain")
        self.editor.toggle_member("Dain")

        dain = next(
            member
            for member in self.editor.party
            if member.definition.key == "Dain"
        )
        self.assertEqual(dain.internal_level, 57)
        self.assertEqual(dain.hp, dain.max_hp)
        self.assertEqual(dain.mp, dain.max_mp)

    def progressed_editor(self) -> DebugPartyEditor:
        party = load_mock_party(
            self.items, self.skills, character_keys=("Fiora",), internal_level=13,
        )
        party[0].experience_offset = 0
        return DebugPartyEditor(
            self.records, items=self.items, skills=self.skills,
            party=party, shared_experience=1693,
        )

    def test_joining_after_progress_preserves_level_through_load_and_victory(self) -> None:
        editor = self.progressed_editor()
        editor.toggle_member("Dain")
        editor.toggle_member("Sylpha")
        self.assertEqual(editor.member("Fiora").experience_offset, 0)
        for key, level, offset in (("Dain", 20, 5363), ("Sylpha", 14, 127)):
            member = editor.member(key)
            self.assertEqual(member.internal_level, level)
            self.assertEqual(member.experience_offset, offset)

        document = create_save_document(
            save_data=SaveData(experience=1693), active_party=editor.party,
            character_states={m.definition.key: m for m in editor.party},
            inventory=InventorySystem(self.items), map_id="worldmap",
            position=FieldPosition(19, 38), facing=Direction.UP,
        )
        loaded = restore_save_document(
            document, character_records=self.records, items=self.items, skills=self.skills,
        )
        self.assertEqual([m.internal_level for m in loaded.active_party], [13, 20, 14])
        growth = BattleProgression((EnemyProgressionData(1, 0, 1, 0),)).settle(
            loaded.save_data, loaded.active_party,
        )
        self.assertEqual(growth.experience_gained, 12)
        for before, after in zip(growth.before, growth.after):
            self.assertEqual(after.internal_level, before.internal_level)
            self.assertEqual(after.max_hp, before.max_hp)

    def test_level_change_rebases_experience_with_fiora_at_zero_offset(self) -> None:
        editor = self.progressed_editor()
        editor.toggle_member("Sylpha")
        editor.toggle_member("Dain")
        dain = editor.member("Dain")
        dain_experience = editor.shared_experience + dain.experience_offset
        editor.toggle_member("Dain")
        for baseline in (50, 3):
            with self.subTest(baseline=baseline):
                editor.set_baseline_level(baseline)
                self.assertEqual(editor.shared_experience, required_experience_for_level(baseline))
                for member in editor.party:
                    level = member.internal_level
                    self.assertEqual(
                        member.experience_offset,
                        required_experience_for_level(level) - editor.shared_experience,
                    )
                    self.assertEqual(member.refresh_internal_level(editor.shared_experience), level)
                self.assertEqual(editor.member("Fiora").internal_level, baseline)
                self.assertEqual(editor.member("Sylpha").internal_level, baseline + 1)
                self.assertEqual(editor.shared_experience + dain.experience_offset, dain_experience)
                self.assertEqual(dain.internal_level, 20)

    def test_joining_member_levels_up_at_next_threshold(self) -> None:
        editor = self.progressed_editor()
        editor.toggle_member("Sylpha")
        member = editor.member("Sylpha")
        next_threshold = required_experience_for_level(15) - member.experience_offset
        self.assertEqual(member.refresh_internal_level(next_threshold - 1), 14)
        self.assertEqual(member.refresh_internal_level(next_threshold), 15)

    def test_removing_a_dead_member_revives_them_in_the_stored_state(self) -> None:
        cerion = self.editor.member("Cerion")
        cerion.take_damage(cerion.hp)
        cerion.mp = 0

        self.editor.toggle_member("Cerion")

        self.assertNotIn("Cerion", self.editor.selected_keys)
        self.assertIs(self.editor.character_states["Cerion"], cerion)
        self.assertEqual((cerion.hp, cerion.mp), (cerion.max_hp, 0))

    def test_immediate_rejoin_keeps_existing_proficiency(self) -> None:
        self.editor.set_baseline_level(50)
        cerion = self.editor.member("Cerion")
        spear = cerion.proficiency(ProficiencyKind.SPEAR)
        spear.level, spear.progress = 2, 10

        self.editor.toggle_member("Cerion")
        self.assertEqual(cerion.departure_level, 52)
        self.editor.toggle_member("Cerion")

        self.assertIs(self.editor.member("Cerion"), cerion)
        spear = cerion.proficiency(ProficiencyKind.SPEAR)
        self.assertEqual((spear.level, spear.progress), (2, 10))
        self.assertIsNone(cerion.departure_level)

    def test_rejects_invalid_shared_experience(self) -> None:
        for experience, error in ((True, TypeError), (1.5, TypeError), (-1, ValueError)):
            with self.subTest(experience=experience), self.assertRaises(error):
                DebugPartyEditor(
                    self.records, items=self.items, skills=self.skills,
                    party=self.party, shared_experience=experience,
                )

    def test_allows_fiora_only_and_rejects_a_seventh_total_member(self) -> None:
        with self.assertRaisesRegex(DebugPartyError, "Fiora"):
            self.editor.toggle_member("Fiora")

        self.editor.toggle_member("Cerion")
        self.editor.toggle_member("Alvan")
        self.editor.toggle_member("Ragna")
        self.editor.toggle_member("Elika")
        self.editor.toggle_member("Dain")
        self.assertEqual(self.editor.other_member_count, 0)
        self.assertEqual(
            [member.definition.key for member in self.editor.party],
            ["Fiora"],
        )

        self.editor.toggle_member("Cerion")
        self.editor.toggle_member("Alvan")
        self.editor.toggle_member("Ragna")
        self.editor.toggle_member("Dain")
        self.editor.toggle_member("Elika")
        with self.assertRaisesRegex(DebugPartyError, "1 to 6 total"):
            self.editor.toggle_member("Cress")

    def test_edits_current_hp_and_mp_within_each_members_maximum(self) -> None:
        member = self.editor.member("Fiora")

        self.editor.set_member_hp("Fiora", 0)
        self.editor.set_member_mp("Fiora", member.max_mp - 1)

        self.assertEqual(member.hp, 0)
        self.assertEqual(member.mp, member.max_mp - 1)
        with self.assertRaisesRegex(DebugPartyError, "HP"):
            self.editor.set_member_hp("Fiora", member.max_hp + 1)
        with self.assertRaisesRegex(DebugPartyError, "MP"):
            self.editor.set_member_mp("Fiora", -1)

    def test_freely_sets_and_clears_poison_and_paralysis(self) -> None:
        member = self.editor.member("Fiora")
        self.editor.set_member_hp("Fiora", 0)

        self.editor.set_member_poisoned("Fiora", True)
        self.editor.set_member_paralyzed("Fiora", True)

        self.assertTrue(member.poisoned)
        self.assertTrue(member.paralyzed)
        self.editor.set_member_poisoned("Fiora", False)
        self.editor.set_member_paralyzed("Fiora", False)
        self.assertFalse(member.poisoned)
        self.assertFalse(member.paralyzed)

    def test_rejects_status_edits_for_a_member_outside_the_party(self) -> None:
        with self.assertRaisesRegex(DebugPartyError, "not in the debug party"):
            self.editor.set_member_hp("Cress", 0)

    def test_proficiency_edits_keep_aptitude_and_round_trip_in_save(self) -> None:
        member = self.editor.member("Cerion")
        original_mp = (member.mp, member.max_mp)
        edits = (
            (ProficiencyKind.SPEAR, 0, 37),
            (ProficiencyKind.SACRED, 9, 99),
        )
        for kind, level, progress in edits:
            aptitude = member.proficiency(kind).aptitude
            self.editor.set_member_proficiency(
                "Cerion", kind, level=level, progress=progress,
            )
            self.assertIs(member.proficiency(kind).aptitude, aptitude)
        self.assertEqual(member.maximum_spell_level(), 9)
        self.assertEqual((member.mp, member.max_mp), original_mp)

        document = create_save_document(
            save_data=SaveData(), active_party=self.editor.party,
            character_states=self.editor.character_states,
            inventory=InventorySystem(self.items), map_id="worldmap",
            position=FieldPosition(19, 38), facing=Direction.UP,
        )
        loaded = restore_save_document(
            document, character_records=self.records, items=self.items, skills=self.skills,
        )
        restored = next(
            member for member in loaded.active_party if member.definition.key == "Cerion"
        )
        for kind, level, progress in edits:
            proficiency = restored.proficiency(kind)
            self.assertEqual((proficiency.level, proficiency.progress), (level, progress))
        self.assertEqual((restored.mp, restored.max_mp), original_mp)

    def test_invalid_proficiency_edits_leave_both_values_intact(self) -> None:
        member = self.editor.member("Fiora")
        for kind, level, progress in (
            (ProficiencyKind.KNIFE, 9, 15),
            (ProficiencyKind.KNIFE, 0, 100),
            (ProficiencyKind.SWORD, 0, 1),
        ):
            with self.subTest(kind=kind, level=level, progress=progress):
                before = member.proficiency(kind)
                with self.assertRaises(DebugPartyError):
                    self.editor.set_member_proficiency(
                        "Fiora", kind, level=level, progress=progress,
                    )
                self.assertIs(member.proficiency(kind), before)

    def test_adds_and_removes_catalog_skills_up_to_two_without_duplicates(
        self,
    ) -> None:
        fiora = self.editor.member("Fiora")
        self.assertEqual(len(self.editor.candidate_skills), 19)
        self.assertEqual(fiora.skills, [])

        self.editor.toggle_member_skill("Fiora", "Aim")
        self.editor.toggle_member_skill("Fiora", "Hide")

        self.assertEqual([skill.key for skill in fiora.skills], ["Aim", "Hide"])
        self.assertEqual(len(fiora.skills), MAX_MEMBER_SKILL_COUNT)
        with self.assertRaisesRegex(DebugPartyError, "at most 2"):
            self.editor.toggle_member_skill("Fiora", "Identify")
        self.editor.toggle_member_skill("Fiora", "Aim")
        self.assertEqual([skill.key for skill in fiora.skills], ["Hide"])

    def test_rejects_an_unknown_debug_skill(self) -> None:
        with self.assertRaisesRegex(DebugPartyError, "unknown skill key"):
            self.editor.toggle_member_skill("Fiora", "Missing")

    def test_can_toggle_learned_retaliate_while_wearing_retaliate_equipment(self) -> None:
        member = self.editor.member("Fiora")
        helm = replace(self.items["IRON HELM"], special=ItemSpecial.RETALIATE)
        member.equipment = member.equipment.replaced({EquipmentSlot.HEAD: helm})
        self.assertEqual(member.retaliate_rate_multiplier, 1)

        self.editor.toggle_member_skill("Fiora", "Retaliate")
        self.assertEqual(member.retaliate_rate_multiplier, 2)
        self.editor.toggle_member_skill("Fiora", "Retaliate")
        self.assertEqual(member.retaliate_rate_multiplier, 1)


if __name__ == "__main__":
    unittest.main()
