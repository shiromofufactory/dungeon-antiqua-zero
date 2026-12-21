from __future__ import annotations

import unittest
from dataclasses import replace

from app.item import Item, ItemSpecial
from app.localization import Localizer
from app.member import (
    Ability,
    AbilityBonuses,
    AdjustedAbilities,
    BaseAbilities,
    CharacterType,
    EquipmentSet,
    EquipmentSlot,
    FacePosition,
    FormationRow,
    Gender,
    Member,
    MemberDataError,
    Proficiency,
    ProficiencyAptitude,
    ProficiencyKind,
    Race,
)
from app.resistance import ResistanceType
from app.skill import Skill
from app.state import Language
from app.text_catalog import TextCatalog


PROFICIENCY_FIELDS = {kind.value: 0 for kind in ProficiencyKind}
FACE_FIELDS = {"face_x": 0, "face_y": 0}
GROWTH_FIELDS = {
    "type": "SUB",
    "lv_diff": 0,
    "base_hp": 44,
    "base_mp": 27,
}


class MemberTest(unittest.TestCase):
    def setUp(self) -> None:
        self.member = Member.from_record(
            {
                "name_ja": "フィオラ",
                "name_en": "Fiora",
                "race": "FAIRY",
                "gender": "FEMALE",
                "base_str": 17,
                "base_agi": 25,
                "base_mag": 24,
                **GROWTH_FIELDS,
                **FACE_FIELDS,
                **PROFICIENCY_FIELDS,
                "sp_mystic": 1,
            }
        )
        self.texts = TextCatalog.from_records(
            [
                {
                    "text_key": "race.FAIRY",
                    "text_ja": "ようせい",
                    "text_en": "Fairy",
                    "text_zhcn": "妖精",
                },
                {
                    "text_key": "gender.FEMALE",
                    "text_ja": "おんな",
                    "text_en": "Female",
                    "text_zhcn": "女性",
                },
                {
                    "text_key": "status.ok",
                    "text_ja": "ＯＫ",
                    "text_en": "OK",
                    "text_zhcn": "ＯＫ",
                },
                {
                    "text_key": "status.dead",
                    "text_ja": "しぼう",
                    "text_en": "Dead",
                    "text_zhcn": "死亡",
                },
                {
                    "text_key": "term.condition.PARALIZE",
                    "text_ja": "%PARALIZE%まひ",
                    "text_en": "%PARALIZE%Paralyze",
                    "text_zhcn": "麻痹",
                },
                {
                    "text_key": "term.condition.SLEEP",
                    "text_ja": "%SLEEP%ねむり",
                    "text_en": "%SLEEP%Sleep",
                    "text_zhcn": "睡眠",
                },
                {
                    "text_key": "term.condition.CONFUSE",
                    "text_ja": "%CONFUSE%こんらん",
                    "text_en": "%CONFUSE%Confuse",
                    "text_zhcn": "混乱",
                },
                {
                    "text_key": "term.condition.POISON",
                    "text_ja": "%POISON%どく",
                    "text_en": "%POISON%Poison",
                    "text_zhcn": "中毒",
                },
            ]
        )

    @staticmethod
    def item(
        key: str,
        equip_type: str,
        subtype: str = "GENERAL",
        *,
        attack: int = 0,
        hit: int = 0,
        defense: int = 0,
        evasion: int = 0,
        spell_resistance: int = 0,
        strength_modifier: int = 0,
        agility_modifier: int = 0,
        magic_modifier: int = 0,
        healing: int = 0,
        tolerance: str = "",
        requirements: str = "",
        special: str = "",
    ) -> Item:
        return Item.from_record(
            {
                "name_en": key,
                "name_ja": key,
                "type1": equip_type,
                "type2": subtype,
                "atk": attack,
                "hit": hit,
                "dfc": defense,
                "eva": evasion,
                "rst": spell_resistance,
                "str": strength_modifier,
                "agi": agility_modifier,
                "mag": magic_modifier,
                "healing": healing,
                "tolerance": tolerance,
                "requirements": requirements,
                "special": special,
            }
        )

    @staticmethod
    def build_member(
        key: str,
        *,
        race: str = "HUMAN",
        gender: str = "MALE",
        **aptitudes: int,
    ) -> Member:
        return Member.from_record(
            {
                "name_en": key,
                "name_ja": key,
                "race": race,
                "gender": gender,
                "base_str": 20,
                "base_agi": 20,
                "base_mag": 20,
                **GROWTH_FIELDS,
                **FACE_FIELDS,
                **PROFICIENCY_FIELDS,
                **aptitudes,
            }
        )

    @staticmethod
    def skill(key: str) -> Skill:
        return Skill.from_record({"name_en": key, "name_ja": key})

    def test_normalizes_stable_race_and_gender_values(self) -> None:
        self.assertEqual(self.member.definition.character_type, CharacterType.SUB)
        self.assertEqual(self.member.definition.race, Race.FAIRY)
        self.assertEqual(self.member.definition.gender, Gender.FEMALE)

    def test_keeps_face_sheet_position_on_member(self) -> None:
        self.assertEqual(self.member.face_position, FacePosition(0, 0))

    def test_formation_defaults_to_front_and_can_be_changed_to_back(self) -> None:
        self.assertEqual(self.member.formation_row, FormationRow.FRONT)
        self.assertTrue(self.member.is_front_row)

        self.member.formation_row = FormationRow.BACK

        self.assertFalse(self.member.is_front_row)

    def test_alive_dead_and_dying_conditions_match_da2(self) -> None:
        self.assertTrue(self.member.is_alive)
        self.assertFalse(self.member.is_dead)

        self.member.hp = self.member.max_hp // 4 + 1
        self.assertFalse(self.member.is_dying)

        self.member.hp = self.member.max_hp // 4
        self.assertTrue(self.member.is_dying)

        self.member.hp = self.member.max_hp
        self.member.poisoned = True
        self.assertTrue(self.member.is_dying)

        self.member.poisoned = False
        self.member.hp = 0
        self.assertFalse(self.member.is_alive)
        self.assertTrue(self.member.is_dead)
        self.assertFalse(self.member.is_dying)

        # DA2's status predicate still reports poison at zero HP. Rendering
        # resolves the overlap by giving the death pose priority.
        self.member.poisoned = True
        self.assertTrue(self.member.is_dying)

    def test_equipment_eligibility_uses_aptitude_and_armor_class(self) -> None:
        fighter = self.build_member("Fighter", eq_sword=2, eq_shield=1)
        mage = self.build_member("Mage", gender="FEMALE", eq_rod=1, sp_mystic=1)
        sword = self.item("SWORD", "RIGHT", "SWORD")
        wand = self.item("WAND", "RIGHT", "WAND")
        general = self.item("LEATHER", "BODY", "GENERAL")
        heavy = self.item("PLATE", "BODY", "HEAVY")
        magical = self.item("ROBE", "BODY", "MAGICAL")
        consumable = self.item("HERB", "ITEM", "ITEM")

        self.assertTrue(fighter.can_equip(sword))
        self.assertFalse(mage.can_equip(sword))
        self.assertFalse(fighter.can_equip(wand))
        self.assertTrue(fighter.can_equip(general))
        self.assertTrue(mage.can_equip(general))
        self.assertTrue(fighter.can_equip(heavy))
        self.assertFalse(mage.can_equip(heavy))
        self.assertFalse(fighter.can_equip(magical))
        self.assertTrue(mage.can_equip(magical))
        self.assertFalse(fighter.can_equip(consumable))

    def test_magical_armor_requires_rod_and_any_spell_aptitude(self) -> None:
        robe = self.item("ROBE", "BODY", "MAGICAL")
        self.assertFalse(self.build_member("Rod", eq_rod=2).can_equip(robe))
        for spell in ("sp_mystic", "sp_sacred", "sp_nether"):
            for rod in (0, 1, 2):
                with self.subTest(spell=spell, rod=rod):
                    member = self.build_member("Mage", eq_rod=rod, **{spell: 1})
                    self.assertEqual(member.can_equip(robe), rod > 0)

    def test_equipped_shield_adds_evasion_and_bash_rate_by_proficiency(self) -> None:
        fighter = self.build_member("Fighter", eq_shield=2)
        shield = self.item("SHIELD", "LEFT", "SHIELD")
        great_shield = replace(shield, special=ItemSpecial.SHIELD_BASH)
        proficiency = fighter.proficiency(ProficiencyKind.SHIELD)
        for level, progress, evasion, bash_rate in (
            (0, 99, 0, 0), (1, 0, 0, 0), (2, 0, 1, 7),
            (8, 99, 7, 49), (9, 98, 8, 56), (9, 99, 9, 56),
        ):
            with self.subTest(level=level, progress=progress):
                proficiency.level, proficiency.progress = level, progress
                for equipment, bonus, rate in (
                    (shield, evasion, bash_rate),
                    (great_shield, evasion, bash_rate + 40),
                    (None, 0, 0),
                ):
                    fighter.equipment = fighter.equipment.replaced({EquipmentSlot.LEFT: equipment})
                    self.assertEqual(fighter.battle_stats.evasion, bonus)
                    self.assertEqual(fighter.shield_bash_rate, rate)

    def test_equipment_eligibility_applies_every_current_requirement(self) -> None:
        ragna = self.build_member("Ragna", eq_sword=2)
        fairy = self.build_member(
            "Fairy",
            race="FAIRY",
            gender="FEMALE",
            eq_sword=2,
        )
        dragon = self.build_member("Dragon", race="DRAGONEWT", eq_sword=2)
        robot = self.build_member(
            "Robot",
            race="ROBOT",
            gender="NONE",
            eq_sword=2,
        )
        woman = self.build_member("Woman", gender="FEMALE", eq_sword=2)
        def sword(requirement: str) -> Item:
            return self.item(
                requirement,
                "RIGHT",
                "SWORD",
                requirements=requirement,
            )

        self.assertTrue(fairy.can_equip(sword("ONLY_FAIRYS")))
        self.assertFalse(ragna.can_equip(sword("ONLY_FAIRYS")))
        self.assertFalse(fairy.can_equip(sword("NO_FAIRYS")))
        self.assertTrue(ragna.can_equip(sword("NO_FAIRYS")))
        self.assertFalse(dragon.can_equip(sword("NO_DRAGONS")))
        self.assertTrue(ragna.can_equip(sword("NO_DRAGONS")))
        self.assertTrue(dragon.can_equip(sword("ONLY_DRAGON")))
        self.assertFalse(ragna.can_equip(sword("ONLY_DRAGON")))
        self.assertTrue(robot.can_equip(sword("ONLY_ROBO")))
        self.assertFalse(ragna.can_equip(sword("ONLY_ROBO")))
        self.assertTrue(woman.can_equip(sword("ONLY_FEMALE")))
        self.assertFalse(ragna.can_equip(sword("ONLY_FEMALE")))
        self.assertTrue(ragna.can_equip(sword("ONLY_MALE")))
        self.assertFalse(woman.can_equip(sword("ONLY_MALE")))

    def test_lv9_requirement_uses_the_selected_weapon_proficiency(self) -> None:
        member = self.build_member("Master", eq_sword=2, eq_knife=2)
        member.proficiencies[ProficiencyKind.SWORD] = Proficiency(
            ProficiencyAptitude.FAVORED,
            level=9,
        )
        sword = self.item(
            "ULTIMATE SWORD",
            "RIGHT",
            "SWORD",
            requirements="LV9",
        )
        knife = self.item(
            "ULTIMATE KNIFE",
            "RIGHT",
            "KNIFE",
            requirements="LV9",
        )

        self.assertTrue(member.can_equip(sword))
        self.assertFalse(member.can_equip(knife))

    def test_rejects_unstable_formation_value(self) -> None:
        with self.assertRaisesRegex(TypeError, "formation_row"):
            Member(self.member.definition, formation_row="BACK")

    def test_equipment_healing_and_poison_are_owned_by_member(self) -> None:
        wand = self.item("WAND", "RIGHT", "WAND", healing=1)
        ring = self.item("RING", "ARM", healing=1)
        self.member.equipment = EquipmentSet(
            {
                EquipmentSlot.RIGHT: wand,
                EquipmentSlot.ARM: ring,
            }
        )
        self.member.hp = 40

        self.assertEqual(self.member.healing, 2)
        self.assertEqual(self.member.heal_and_poison_amount, 2)
        self.assertEqual(self.member.apply_heal_and_poison(), 2)
        self.assertEqual(self.member.hp, 42)

        self.member.poisoned = True
        self.assertEqual(self.member.heal_and_poison_amount, 1)
        self.assertEqual(self.member.apply_heal_and_poison(), 1)
        self.assertEqual(self.member.hp, 43)

    def test_regenerate_adds_one_battle_healing_level_only_in_battle(self) -> None:
        self.member.skills.append(self.skill("Regenerate"))
        self.member.hp = 40

        self.assertEqual(self.member.healing, 0)
        self.assertEqual(self.member.battle_healing, 1)

        ring = self.item("RING", "ARM", healing=1)
        self.member.equipment = EquipmentSet({EquipmentSlot.ARM: ring})

        self.assertEqual(self.member.healing, 1)
        self.assertEqual(self.member.battle_healing, 2)

    def test_poison_tick_cannot_reduce_hp_below_zero(self) -> None:
        self.member.hp = 1
        self.member.poisoned = True

        self.assertEqual(self.member.heal_and_poison_amount, -1)
        self.assertEqual(self.member.apply_heal_and_poison(), -1)
        self.assertEqual(self.member.hp, 0)
        self.assertFalse(self.member.poisoned)
        self.assertEqual(self.member.heal_and_poison_amount, 0)

    def test_battle_healing_caps_hp_and_can_clear_all_ailments(self) -> None:
        self.member.hp = 1
        self.member.poisoned = True
        self.member.paralyzed = True
        self.member.sleeping = 2
        self.member.confused = 3
        self.member.stunned = True

        recovered = self.member.apply_healing(999, cure_ailments=True)

        self.assertEqual(recovered, self.member.max_hp - 1)
        self.assertEqual(self.member.hp, self.member.max_hp)
        self.assertFalse(self.member.poisoned)
        self.assertFalse(self.member.paralyzed)
        self.assertEqual(self.member.sleeping, 0)
        self.assertEqual(self.member.confused, 0)
        self.assertFalse(self.member.stunned)

    def test_cure_clears_da2_ailments_but_not_stun(self) -> None:
        self.member.poisoned = True
        self.member.paralyzed = True
        self.member.sleeping = 2
        self.member.confused = 3
        self.member.stunned = True

        self.assertTrue(self.member.has_curable_ailment)
        self.assertTrue(self.member.cure_ailments())

        self.assertFalse(self.member.poisoned)
        self.assertFalse(self.member.paralyzed)
        self.assertEqual(self.member.sleeping, 0)
        self.assertEqual(self.member.confused, 0)
        self.assertTrue(self.member.stunned)
        self.assertFalse(self.member.has_curable_ailment)
        self.assertFalse(self.member.cure_ailments())

    def test_sleep_skips_actions_and_positive_damage_wakes_the_member(self) -> None:
        self.member.confused = 3
        self.member.apply_sleep(2)

        self.assertEqual(self.member.sleeping, 2)
        self.assertEqual(self.member.confused, 0)
        self.assertTrue(self.member.elapse_sleep_turn())
        self.assertEqual(self.member.sleeping, 1)
        self.member.take_damage(1)

        self.assertEqual(self.member.sleeping, 0)
        self.assertFalse(self.member.elapse_sleep_turn())

    def test_confusion_replaces_sleep_and_positive_damage_clears_it(self) -> None:
        self.member.apply_sleep(2)

        self.assertTrue(self.member.apply_confusion(3))
        self.assertEqual(self.member.sleeping, 0)
        self.assertEqual(self.member.confused, 3)
        self.assertTrue(self.member.elapse_confusion_turn())
        self.assertEqual(self.member.confused, 2)
        self.member.take_damage(1)

        self.assertEqual(self.member.confused, 0)
        self.assertFalse(self.member.elapse_confusion_turn())

    def test_poison_damage_does_not_wake_the_member(self) -> None:
        self.member.poisoned = True
        self.member.apply_sleep(2)

        self.assertEqual(self.member.take_poison_damage(1), 1)
        self.assertEqual(self.member.sleeping, 2)

    def test_stun_skips_exactly_one_future_action(self) -> None:
        self.assertTrue(self.member.apply_stun())
        self.assertFalse(self.member.apply_stun())
        self.assertTrue(self.member.consume_stun())
        self.assertFalse(self.member.apply_stun())
        self.assertFalse(self.member.consume_stun())
        self.assertTrue(self.member.apply_stun())

    def test_full_healing_grants_stun_protection_until_the_next_turn(self) -> None:
        self.assertTrue(self.member.apply_stun())
        self.member.apply_healing(0, cure_ailments=True)
        self.assertFalse(self.member.stunned)
        self.assertFalse(self.member.apply_stun())
        self.member.apply_healing(0, cure_ailments=True)
        self.assertFalse(self.member.apply_stun())
        self.assertFalse(self.member.consume_stun())
        self.assertTrue(self.member.apply_stun())

    def test_temporary_battle_ailments_are_cleared_after_battle(self) -> None:
        self.member.sleeping = 2
        self.member.confused = 3
        self.member.stunned = True
        self.member.protection_level = 2
        self.member.speed_modifier = -1
        self.member.poisoned = True
        self.member.paralyzed = True

        self.member.clear_temporary_battle_conditions()

        self.assertEqual(self.member.sleeping, 0)
        self.assertEqual(self.member.confused, 0)
        self.assertFalse(self.member.stunned)
        self.assertEqual(self.member.protection_level, 0)
        self.assertEqual(self.member.speed_modifier, 0)
        self.assertTrue(self.member.poisoned)
        self.assertTrue(self.member.paralyzed)

    def test_world_map_entry_restores_points_and_cures_every_condition(
        self,
    ) -> None:
        self.member.hp = 1
        self.member.mp = 2
        self.member.poisoned = True
        self.member.paralyzed = True
        self.member.sleeping = 2
        self.member.confused = 3
        self.member.stunned = True
        self.member.protection_level = 2
        self.member.speed_modifier = -1

        self.member.recover_world_map_entry_ailments()

        self.assertFalse(self.member.poisoned)
        self.assertFalse(self.member.paralyzed)
        self.assertEqual(self.member.sleeping, 0)
        self.assertEqual(self.member.confused, 0)
        self.assertFalse(self.member.stunned)
        self.assertEqual(self.member.protection_level, 0)
        self.assertEqual(self.member.speed_modifier, 0)
        self.assertEqual(self.member.hp, self.member.max_hp)
        self.assertEqual(self.member.mp, self.member.max_mp)

    def test_world_map_entry_does_not_revive_a_dead_member(self) -> None:
        self.member.hp = 0
        self.member.mp = 2

        self.member.recover_world_map_entry_ailments()

        self.assertEqual(self.member.hp, 0)
        self.assertEqual(self.member.mp, self.member.max_mp)

    def test_revive_restores_authored_hp_percentage_without_restoring_mp(self) -> None:
        self.member.hp = 0
        self.member.mp = 2
        self.member.stunned = True
        self.member.protection_level = 2
        self.member.speed_modifier = 1

        restored = self.member.revive(25)

        self.assertEqual(restored, max(1, self.member.max_hp // 4))
        self.assertEqual(self.member.hp, restored)
        self.assertEqual(self.member.mp, 2)
        self.assertFalse(self.member.stunned)
        self.assertEqual(self.member.protection_level, 0)
        self.assertEqual(self.member.speed_modifier, 0)
        self.assertEqual(self.member.revive(100), 0)

    def test_revive_validates_hp_percentage(self) -> None:
        self.member.hp = 0

        with self.assertRaises(TypeError):
            self.member.revive(True)
        for percentage in (0, 101):
            with self.subTest(percentage=percentage), self.assertRaises(ValueError):
                self.member.revive(percentage)

    def test_full_recovery_restores_points_and_all_conditions(self) -> None:
        self.member.hp = 1
        self.member.mp = 2
        self.member.poisoned = True
        self.member.paralyzed = True
        self.member.sleeping = 2
        self.member.confused = 2
        self.member.stunned = True
        self.member.protection_level = -1
        self.member.speed_modifier = -1

        self.member.fully_recover()

        self.assertEqual(self.member.hp, self.member.max_hp)
        self.assertEqual(self.member.mp, self.member.max_mp)
        self.assertFalse(self.member.poisoned)
        self.assertFalse(self.member.paralyzed)
        self.assertEqual(self.member.sleeping, 0)
        self.assertEqual(self.member.confused, 0)
        self.assertFalse(self.member.stunned)
        self.assertEqual(self.member.protection_level, 0)
        self.assertEqual(self.member.speed_modifier, 0)

    def test_protection_raises_defense_twice_using_da2_formula(self) -> None:
        armor = self.item("ARMOR", "BODY", defense=10)
        self.member.equipment = EquipmentSet({EquipmentSlot.BODY: armor})

        self.assertEqual(self.member.battle_stats.defense, 10)
        self.assertTrue(self.member.apply_protection())
        self.assertEqual(self.member.battle_stats.defense, 18)
        self.assertTrue(self.member.apply_protection())
        self.assertEqual(self.member.battle_stats.defense, 30)
        self.assertFalse(self.member.apply_protection())
        self.assertEqual(self.member.protection_level, 2)

    def test_defense_down_cancels_protection_then_uses_da2_formula(self) -> None:
        armor = self.item("ARMOR", "BODY", defense=20)
        self.member.equipment = EquipmentSet({EquipmentSlot.BODY: armor})
        self.member.protection_level = 1

        self.assertTrue(self.member.apply_defense_down())
        self.assertEqual(self.member.protection_level, 0)
        self.assertEqual(self.member.battle_stats.defense, 20)
        self.assertTrue(self.member.apply_defense_down())
        self.assertEqual(self.member.protection_level, -1)
        self.assertEqual(self.member.battle_stats.defense, 5)
        self.assertFalse(self.member.apply_defense_down())

    def test_armor_break_cancels_all_protection_or_applies_defense_down(self) -> None:
        armor = self.item("ARMOR", "BODY", defense=20)
        self.member.equipment = EquipmentSet({EquipmentSlot.BODY: armor})
        self.member.protection_level = 2

        self.assertTrue(self.member.apply_armor_break())
        self.assertEqual(self.member.protection_level, 0)
        self.assertEqual(self.member.battle_stats.defense, 20)
        self.assertTrue(self.member.apply_armor_break())
        self.assertEqual(self.member.protection_level, -1)
        self.assertEqual(self.member.battle_stats.defense, 5)
        self.assertFalse(self.member.apply_armor_break())

    def test_death_clears_battle_modifiers(self) -> None:
        self.member.poisoned = True
        self.member.paralyzed = True
        self.member.sleeping = 2
        self.member.confused = 2
        self.member.stunned = True
        self.member.protection_level = 2
        self.member.speed_modifier = -1

        self.member.take_damage(self.member.hp)

        self.assertFalse(self.member.poisoned)
        self.assertFalse(self.member.paralyzed)
        self.assertEqual(self.member.sleeping, 0)
        self.assertEqual(self.member.confused, 0)
        self.assertFalse(self.member.stunned)
        self.assertEqual(self.member.protection_level, 0)
        self.assertEqual(self.member.speed_modifier, 0)

    def test_effective_agility_uses_speed_modifier_and_slow_cancels_haste(self) -> None:
        self.assertEqual(self.member.adjusted_abilities.agility, 25)
        self.assertEqual(self.member.effective_agility, 25)

        self.member.speed_modifier = -1
        self.assertTrue(self.member.apply_haste())
        self.assertEqual(self.member.speed_modifier, 0)
        self.assertTrue(self.member.apply_haste())
        self.assertTrue(self.member.apply_haste())
        self.assertFalse(self.member.apply_haste())
        self.assertEqual(self.member.speed_modifier, 2)
        self.assertEqual(self.member.effective_agility, 41)
        self.assertTrue(self.member.apply_slow())
        self.assertEqual(self.member.speed_modifier, 0)
        self.assertTrue(self.member.apply_slow())
        self.assertEqual(self.member.speed_modifier, -1)
        self.assertEqual(self.member.effective_agility, 17)
        self.assertEqual(self.member.battle_stats.evasion, 0)
        self.assertFalse(self.member.apply_slow())

    def test_negative_equipment_healing_reduces_hp(self) -> None:
        cursed_ring = self.item("CURSED RING", "ARM", healing=-2)
        self.member.equipment = EquipmentSet(
            {EquipmentSlot.ARM: cursed_ring}
        )
        self.member.hp = 40

        self.assertEqual(self.member.healing, -2)
        self.assertEqual(self.member.heal_and_poison_amount, -2)
        self.assertEqual(self.member.apply_heal_and_poison(), -2)
        self.assertEqual(self.member.hp, 38)

    def test_poison_and_negative_equipment_healing_stack_per_step(self) -> None:
        cursed_ring = self.item("CURSED RING", "ARM", healing=-2)
        self.member.equipment = EquipmentSet(
            {EquipmentSlot.ARM: cursed_ring}
        )
        self.member.poisoned = True
        self.member.hp = 40

        self.assertEqual(self.member.heal_and_poison_amount, -3)
        self.assertEqual(self.member.apply_heal_and_poison(), -3)
        self.assertEqual(self.member.hp, 37)

    def test_keeps_base_and_adjusted_ability_layers_separate(self) -> None:
        self.assertEqual(
            self.member.definition.base_abilities,
            BaseAbilities(strength=17, agility=25, magic=24),
        )
        self.assertEqual(
            self.member.adjusted_abilities,
            AdjustedAbilities(strength=17, agility=25, magic=24),
        )

    def test_adjusted_abilities_include_equipment_modifiers_and_cap_at_32(
        self,
    ) -> None:
        flower_crown = self.item(
            "FLOWER CROWN",
            "HEAD",
            strength_modifier=1,
            agility_modifier=1,
            magic_modifier=1,
        )
        magic_ring = self.item(
            "MAGIC RING",
            "ARM",
            strength_modifier=20,
            magic_modifier=-2,
        )
        self.member.equipment = EquipmentSet(
            {
                EquipmentSlot.HEAD: flower_crown,
                EquipmentSlot.ARM: magic_ring,
            }
        )

        self.assertEqual(
            self.member.adjusted_abilities,
            AdjustedAbilities(strength=32, agility=26, magic=23),
        )
        self.assertEqual(
            self.member.definition.base_abilities,
            BaseAbilities(strength=17, agility=25, magic=24),
        )

    def test_permanent_growth_is_separate_from_base_and_equipment(self) -> None:
        base = self.member.definition.base_abilities
        ring = self.item("RING", "ARM", strength_modifier=20, magic_modifier=-2)
        self.member.equipment = EquipmentSet({EquipmentSlot.ARM: ring})
        for ability in Ability:
            with self.subTest(ability=ability):
                self.assertTrue(self.member.increase_ability(ability))

        self.assertEqual(self.member.ability_bonuses, AbilityBonuses(1, 1, 1))
        self.assertEqual(self.member.definition.base_abilities, base)
        self.assertEqual(self.member.adjusted_abilities, AdjustedAbilities(32, 26, 23))
        self.member.equipment = EquipmentSet()
        self.assertEqual(self.member.adjusted_abilities, AdjustedAbilities(18, 26, 25))

    def test_permanent_growth_stops_at_32_even_with_negative_equipment(self) -> None:
        self.member.equipment = EquipmentSet({
            EquipmentSlot.ARM: self.item(
                "CURSED RING", "ARM", strength_modifier=-2,
                agility_modifier=-2, magic_modifier=-2,
            ),
        })
        for ability in Ability:
            with self.subTest(ability=ability):
                points = 32 - getattr(self.member.definition.base_abilities, ability.value)
                for _ in range(points):
                    self.assertTrue(self.member.can_increase_ability(ability))
                    self.assertTrue(self.member.increase_ability(ability))
                bonuses = self.member.ability_bonuses
                self.assertFalse(self.member.can_increase_ability(ability))
                self.assertFalse(self.member.increase_ability(ability))
                self.assertEqual(self.member.ability_bonuses, bonuses)
                self.assertEqual(getattr(self.member.adjusted_abilities, ability.value), 30)

    def test_permanent_growth_changes_derived_battle_stats(self) -> None:
        before = self.member.battle_stats
        agility = self.member.effective_agility
        self.member.increase_ability(Ability.AGILITY)
        self.assertEqual(self.member.effective_agility, agility + 1)
        self.assertEqual(self.member.battle_stats.evasion, before.evasion + 2)
        self.member.increase_ability(Ability.MAGIC)
        self.member.increase_ability(Ability.MAGIC)
        self.assertEqual(self.member.battle_stats.spell_resistance, before.spell_resistance + 1)

    def test_invalid_permanent_bonuses_are_rejected(self) -> None:
        for value in (-1, 33, True, "1", 1.5):
            with self.subTest(value=value), self.assertRaises((TypeError, ValueError)):
                AbilityBonuses(strength=value)
        with self.assertRaises(ValueError):
            Member(self.member.definition, ability_bonuses=AbilityBonuses(strength=16))
        with self.assertRaises(TypeError):
            Member(self.member.definition, ability_bonuses={"strength": 1})
        with self.assertRaises(TypeError):
            self.member.increase_ability("strength")

    def test_fiora_initial_growth_state_uses_level_one_formulas(self) -> None:
        self.assertEqual(self.member.internal_level, 1)
        self.assertEqual(self.member.hp, 47)
        self.assertEqual(self.member.max_hp, 47)
        self.assertEqual(self.member.mp, 20)
        self.assertEqual(self.member.max_mp, 20)

    def test_fiora_max_mp_theory_uses_current_internal_and_highest_spell_levels(self) -> None:
        self.member.awaken()
        for internal_level, spell_level, expected in (
            (35, 1, 58), (35, 9, 117), (99, 1, 126), (99, 9, 252),
        ):
            with self.subTest(internal_level=internal_level, spell_level=spell_level):
                self.member.internal_level = internal_level
                self.member.proficiency(ProficiencyKind.MYSTIC).level = spell_level
                self.assertEqual(self.member.calculated_max_mp(), expected)

    def test_maximum_points_remain_stored_when_internal_level_changes(self) -> None:
        self.member.internal_level = 2

        self.assertEqual((self.member.hp, self.member.max_hp), (47, 47))
        self.assertEqual((self.member.mp, self.member.max_mp), (20, 20))
        self.assertEqual((self.member.hp_applied_level, self.member.mp_applied_level), (1, 1))

    def test_max_hp_growth_is_limited_to_one_internal_level_step(self) -> None:
        self.member.internal_level = 5

        amount = self.member.apply_max_hp_growth()

        self.assertEqual(amount, 5)
        self.assertEqual((self.member.max_hp, self.member.hp_applied_level), (52, 2))
        self.assertEqual(self.member.hp, 47)
        self.assertEqual(self.member.calculated_max_hp(), 68)

    def test_max_mp_growth_uses_one_internal_level_step_without_spell_level_up(
        self,
    ) -> None:
        self.member.internal_level = 5

        amount = self.member.apply_max_mp_growth(
            maximum_spell_level_increased=False
        )

        self.assertEqual(amount, 1)
        self.assertEqual((self.member.max_mp, self.member.mp_applied_level), (21, 2))
        self.assertEqual(self.member.mp, 20)
        self.assertEqual(self.member.calculated_max_mp(), 25)

    def test_max_mp_growth_uses_one_spell_level_step_after_spell_level_up(
        self,
    ) -> None:
        self.member.internal_level = 5
        self.member.proficiency(ProficiencyKind.MYSTIC).level = 2

        amount = self.member.apply_max_mp_growth(
            maximum_spell_level_increased=True
        )

        self.assertEqual(amount, 3)
        self.assertEqual((self.member.max_mp, self.member.mp_applied_level), (23, 1))
        self.assertEqual(self.member.mp, 20)
        self.assertEqual(self.member.calculated_max_mp(), 28)

    def test_growth_steps_use_uncapped_values_near_point_limits(self) -> None:
        member = Member.from_record_at_internal_level(
            {
                "name_en": "Limit",
                "name_ja": "Limit",
                "race": "HUMAN",
                "gender": "NONE",
                "base_str": 1,
                "base_agi": 1,
                "base_mag": 1,
                **GROWTH_FIELDS,
                "base_hp": 60,
                "base_mp": 32,
                **FACE_FIELDS,
                **PROFICIENCY_FIELDS,
                "sp_mystic": 2,
                "ad_mystic": 2,
            },
            99,
        )
        self.assertEqual((member.hp, member.max_hp), (999, 999))
        self.assertEqual((member.mp, member.max_mp), (255, 255))
        member.hp = member.max_hp = 980
        member.mp = member.max_mp = 240

        hp_amount = member.apply_max_hp_growth()
        mp_amount = member.apply_max_mp_growth(
            maximum_spell_level_increased=True
        )

        self.assertEqual((hp_amount, member.max_hp), (15, 995))
        self.assertEqual((mp_amount, member.max_mp), (15, 255))
        self.assertEqual(member.mp, 240)

    def test_initial_skills_and_equipment_are_copied_to_member_state(self) -> None:
        dagger = self.item("DAGGER", "RIGHT", "KNIFE")
        robe = self.item("ROBE", "BODY")
        focus = self.skill("Focus")
        member = Member.from_record(
            {
                "name_en": "Fiora",
                "race": "FAIRY",
                "gender": "FEMALE",
                "base_str": 17,
                "base_agi": 25,
                "base_mag": 24,
                **GROWTH_FIELDS,
                "skills": ["Focus"],
                "equip_right": "DAGGER",
                "equip_left": "",
                "equip_head": "",
                "equip_body": "ROBE",
                "equip_arm": "",
                **FACE_FIELDS,
                **PROFICIENCY_FIELDS,
            },
            items={"DAGGER": dagger, "ROBE": robe},
            skills={"Focus": focus},
        )

        self.assertEqual(member.definition.initial_skill_keys, ("Focus",))
        self.assertEqual(member.skills, [focus])
        self.assertIs(
            member.equipment.item_at(EquipmentSlot.RIGHT),
            dagger,
        )
        self.assertIs(
            member.equipment.item_at(EquipmentSlot.BODY),
            robe,
        )
        self.assertEqual(member.equipment.equipped_items(), (dagger, robe))

    def test_equipment_set_supports_explicit_left_hand_weapon(self) -> None:
        sword = self.item("SWORD", "RIGHT", "SWORD")
        dagger = self.item("DAGGER", "RIGHT", "KNIFE")

        equipment = EquipmentSet(
            {
                EquipmentSlot.RIGHT: sword,
                EquipmentSlot.LEFT: dagger,
            }
        )

        self.assertIs(equipment.item_at(EquipmentSlot.LEFT), dagger)

    def test_fiora_starts_enabled_proficiencies_at_level_one(self) -> None:
        record = {
            "name_en": "Fiora",
            "race": "FAIRY",
            "gender": "FEMALE",
            "base_str": 17,
            "base_agi": 25,
            "base_mag": 24,
            **GROWTH_FIELDS,
            **FACE_FIELDS,
            **PROFICIENCY_FIELDS,
            "eq_sword": 2,
            "eq_knife": 1,
        }

        member = Member.from_record(record)

        self.assertEqual(
            member.definition.proficiency_aptitudes[ProficiencyKind.SWORD],
            ProficiencyAptitude.FAVORED,
        )
        self.assertEqual(
            (
                member.proficiency(ProficiencyKind.SWORD).level,
                member.proficiency(ProficiencyKind.SWORD).progress,
            ),
            (1, 0),
        )
        self.assertEqual(
            (
                member.proficiency(ProficiencyKind.KNIFE).level,
                member.proficiency(ProficiencyKind.KNIFE).progress,
            ),
            (1, 0),
        )
        self.assertEqual(
            (
                member.proficiency(ProficiencyKind.KATANA).level,
                member.proficiency(ProficiencyKind.KATANA).progress,
            ),
            (0, 0),
        )

    def test_other_member_joining_state_uses_fiora_level_and_difference(self) -> None:
        record = {
            "name_en": "Cerion",
            "type": "SUB",
            "race": "FAIRY",
            "gender": "MALE",
            "lv_diff": 2,
            "base_hp": 46,
            "base_mp": 30,
            "base_str": 18,
            "base_agi": 22,
            "base_mag": 21,
            **FACE_FIELDS,
            **PROFICIENCY_FIELDS,
            "eq_knife": 1,
            "eq_spear": 2,
            "sp_mystic": 1,
            "sp_sacred": 2,
        }

        member = Member.from_record(record, fiora_internal_level=1)

        self.assertEqual(member.internal_level, 3)
        self.assertEqual((member.hp, member.max_hp), (59, 59))
        self.assertEqual((member.mp, member.max_mp), (25, 25))
        self.assertEqual(
            (
                member.proficiency(ProficiencyKind.SPEAR).level,
                member.proficiency(ProficiencyKind.SPEAR).progress,
            ),
            (1, 88),
        )
        self.assertEqual(
            (
                member.proficiency(ProficiencyKind.KNIFE).level,
                member.proficiency(ProficiencyKind.KNIFE).progress,
            ),
            (1, 36),
        )

    def test_joining_proficiency_uses_the_square_root_curve(self) -> None:
        for internal_level, normal, favored in (
            (1, (1, 0), (1, 46)),
            (3, (1, 36), (1, 88)),
            (10, (2, 14), (2, 80)),
            (20, (2, 90), (3, 68)),
            (30, (3, 50), (4, 37)),
            (50, (4, 44), (5, 47)),
            (99, (6, 16), (7, 48)),
        ):
            for aptitude, expected in (
                (ProficiencyAptitude.NORMAL, normal),
                (ProficiencyAptitude.FAVORED, favored),
            ):
                with self.subTest(internal_level=internal_level, aptitude=aptitude):
                    proficiency = Proficiency.for_joining_member(aptitude, internal_level)
                    self.assertEqual((proficiency.level, proficiency.progress), expected)

    def test_initial_level_adjustments_are_applied_per_kind_within_aptitude_bounds(self) -> None:
        member = self.build_member(
            "Recruit",
            lv_diff=24,
            eq_knife=1,
            eq_hammer=1,
            eq_rod=2,
            sp_mystic=2,
            sp_sacred=1,
            sp_nether=1,
            ad_sword=3,
            ad_hammer=-4,
            ad_rod=10,
            ad_mystic=2,
            ad_sacred=1,
            ad_nether=-3,
        )

        self.assertEqual(member.internal_level, 25)
        for kind, expected in (
            (ProficiencyKind.SWORD, (0, 0)),
            (ProficiencyKind.KNIFE, (3, 21)),
            (ProficiencyKind.HAMMER, (0, 0)),
            (ProficiencyKind.ROD, (9, 99)),
            (ProficiencyKind.MYSTIC, (6, 4)),
            (ProficiencyKind.SACRED, (4, 21)),
            (ProficiencyKind.NETHER, (0, 21)),
        ):
            with self.subTest(kind=kind):
                proficiency = member.proficiency(kind)
                self.assertEqual((proficiency.level, proficiency.progress), expected)

    def test_recreates_fiora_at_explicit_internal_level(self) -> None:
        record = {
            "name_en": "Fiora",
            "race": "FAIRY",
            "gender": "FEMALE",
            "base_str": 17,
            "base_agi": 25,
            "base_mag": 24,
            **GROWTH_FIELDS,
            **FACE_FIELDS,
            **PROFICIENCY_FIELDS,
            "eq_sword": 2,
            "eq_knife": 1,
        }

        member = Member.from_record_at_internal_level(record, 50)

        self.assertEqual(member.internal_level, 50)
        self.assertEqual((member.hp, member.max_hp), (428, 428))
        self.assertEqual(
            (
                member.proficiency(ProficiencyKind.SWORD).level,
                member.proficiency(ProficiencyKind.SWORD).progress,
            ),
            (5, 47),
        )
        self.assertEqual(
            (
                member.proficiency(ProficiencyKind.KNIFE).level,
                member.proficiency(ProficiencyKind.KNIFE).progress,
            ),
            (4, 44),
        )

    def test_explicit_level_one_keeps_fiora_starting_proficiencies(self) -> None:
        record = {
            "name_en": "Fiora",
            "race": "FAIRY",
            "gender": "FEMALE",
            "base_str": 17,
            "base_agi": 25,
            "base_mag": 24,
            **GROWTH_FIELDS,
            **FACE_FIELDS,
            **PROFICIENCY_FIELDS,
            "eq_sword": 2,
        }

        member = Member.from_record_at_internal_level(record, 1)

        self.assertEqual(
            (
                member.proficiency(ProficiencyKind.SWORD).level,
                member.proficiency(ProficiencyKind.SWORD).progress,
            ),
            (1, 0),
        )

    def test_joining_internal_level_is_capped_at_99(self) -> None:
        record = {
            "name_en": "Cerion",
            "type": "SUB",
            "race": "FAIRY",
            "gender": "MALE",
            "lv_diff": 2,
            "base_hp": 46,
            "base_mp": 30,
            "base_str": 18,
            "base_agi": 22,
            "base_mag": 21,
            **FACE_FIELDS,
            **PROFICIENCY_FIELDS,
            "eq_knife": 1,
            "eq_spear": 2,
        }

        member = Member.from_record(record, fiora_internal_level=98)

        self.assertEqual(member.internal_level, 99)
        self.assertEqual(
            (
                member.proficiency(ProficiencyKind.SPEAR).level,
                member.proficiency(ProficiencyKind.SPEAR).progress,
            ),
            (7, 48),
        )
        self.assertEqual(
            (
                member.proficiency(ProficiencyKind.KNIFE).level,
                member.proficiency(ProficiencyKind.KNIFE).progress,
            ),
            (6, 16),
        )

    def test_proficiency_progress_carries_at_100_and_respects_cap(self) -> None:
        proficiency = Proficiency(
            ProficiencyAptitude.NORMAL,
            level=7,
            progress=99,
        )

        proficiency.add_progress(1)
        self.assertEqual((proficiency.level, proficiency.progress), (8, 0))

        proficiency.add_progress(200)
        self.assertEqual((proficiency.level, proficiency.progress), (8, 99))

    def test_disabled_proficiency_cannot_gain_progress(self) -> None:
        proficiency = Proficiency(ProficiencyAptitude.DISABLED)

        proficiency.add_progress(100)

        self.assertEqual((proficiency.level, proficiency.progress), (0, 0))

    def test_runtime_proficiency_limit_stops_at_99_and_allows_lower_levels(self) -> None:
        for limit in (2, 4):
            with self.subTest(limit=limit):
                proficiency = Proficiency(
                    ProficiencyAptitude.FAVORED, level=limit - 1, progress=99
                )
                proficiency.add_progress(1, level_limit=limit)
                self.assertEqual((proficiency.level, proficiency.progress), (limit, 0))
                proficiency.add_progress(1000, level_limit=limit)
                proficiency.add_progress(10, level_limit=limit)
                self.assertEqual((proficiency.level, proficiency.progress), (limit, 99))

    def test_joining_proficiency_above_runtime_limit_is_preserved(self) -> None:
        for limit, internal_level in ((2, 24), (4, 57)):
            with self.subTest(limit=limit):
                proficiency = Proficiency.for_joining_member(
                    ProficiencyAptitude.FAVORED, internal_level
                )
                original = (proficiency.level, proficiency.progress)
                self.assertGreater(proficiency.level, limit)
                proficiency.add_progress(1000, level_limit=limit)
                self.assertEqual((proficiency.level, proficiency.progress), original)

    def test_runtime_limit_keeps_aptitude_ceiling_and_disabled_proficiencies(self) -> None:
        normal = Proficiency(ProficiencyAptitude.NORMAL, level=8, progress=98)
        normal.add_progress(1000, level_limit=9)
        self.assertEqual((normal.level, normal.progress), (8, 99))
        disabled = Proficiency(ProficiencyAptitude.DISABLED)
        disabled.add_progress(1000, level_limit=2)
        self.assertEqual((disabled.level, disabled.progress), (0, 0))

    def test_rejects_proficiency_aptitude_outside_zero_to_two(self) -> None:
        record = {
            "name_en": "Fiora",
            "race": "FAIRY",
            "gender": "FEMALE",
            "base_str": 17,
            "base_agi": 25,
            "base_mag": 24,
            **GROWTH_FIELDS,
            **FACE_FIELDS,
            **PROFICIENCY_FIELDS,
            "eq_sword": 3,
        }

        with self.assertRaisesRegex(MemberDataError, "eq_sword"):
            Member.from_record(record)

    def test_calculates_single_weapon_and_defensive_battle_stats(self) -> None:
        dagger = self.item(
            "DAGGER",
            "RIGHT",
            "KNIFE",
            attack=8,
            hit=105,
            defense=99,
            spell_resistance=99,
        )
        robe = self.item(
            "ROBE",
            "BODY",
            defense=3,
            evasion=-12,
        )
        record = {
            "name_en": "Fiora",
            "race": "FAIRY",
            "gender": "FEMALE",
            "base_str": 17,
            "base_agi": 25,
            "base_mag": 24,
            **GROWTH_FIELDS,
            "equip_right": "DAGGER",
            "equip_body": "ROBE",
            **FACE_FIELDS,
            **PROFICIENCY_FIELDS,
            "eq_knife": 2,
            "eq_throwing": 1,
            "eq_rod": 1,
            "eq_shield": 2,
            "sp_mystic": 2,
        }
        member = Member.from_record(
            record,
            items={"DAGGER": dagger, "ROBE": robe},
        )
        for kind, level in (
            (ProficiencyKind.KNIFE, 8),
            (ProficiencyKind.THROWING, 8),
            (ProficiencyKind.ROD, 8),
            (ProficiencyKind.MYSTIC, 9),
        ):
            proficiency = member.proficiency(kind)
            proficiency.level = level
            proficiency.progress = 99

        stats = member.battle_stats

        self.assertEqual(stats.attack_right, 8)
        self.assertIsNone(stats.attack_left)
        self.assertEqual(stats.hit_right.total, 121)
        self.assertEqual(stats.hit_right.weapon_level_bonus, 14)
        self.assertEqual(stats.hit_right.cross_weapon_bonus, 2)
        self.assertEqual(stats.hit_right.bonus, 16)
        self.assertIsNone(stats.hit_left)
        self.assertEqual(stats.hit, 121)
        self.assertEqual(stats.hit_bonus, 16)
        self.assertEqual(stats.defense, 3)
        self.assertEqual(stats.evasion, 0)
        self.assertEqual(stats.spell_resistance, 12)

        knife = member.proficiency(ProficiencyKind.KNIFE)
        knife.level = 9
        for progress, mastery_bonus in ((0, 0), (98, 0), (99, 2)):
            with self.subTest(progress=progress):
                knife.progress = progress
                hit = member.battle_stats.hit_right
                self.assertEqual(hit.weapon_level_bonus, 16)
                self.assertEqual(hit.cross_weapon_bonus, 2)
                self.assertEqual(hit.weapon_mastery_bonus, mastery_bonus)
                self.assertEqual(hit.bonus, 18 + mastery_bonus)
                self.assertEqual(hit.total, 123 + mastery_bonus)

    def test_dual_wield_uses_left_attack_factor_and_average_hit(self) -> None:
        sword = self.item(
            "SWORD",
            "RIGHT",
            "SWORD",
            attack=41,
            hit=100,
        )
        dagger = self.item(
            "DAGGER",
            "RIGHT",
            "KNIFE",
            attack=41,
            hit=90,
        )
        record = {
            "name_en": "Elika",
            "race": "HUMAN",
            "gender": "FEMALE",
            "base_str": 20,
            "base_agi": 20,
            "base_mag": 20,
            **GROWTH_FIELDS,
            "equip_right": "SWORD",
            "equip_left": "DAGGER",
            **FACE_FIELDS,
            **PROFICIENCY_FIELDS,
            "eq_sword": 2,
            "eq_knife": 1,
            "eq_katana": 2,
        }
        member = Member.from_record(
            record,
            items={"SWORD": sword, "DAGGER": dagger},
        )
        for kind, level in (
            (ProficiencyKind.SWORD, 9),
            (ProficiencyKind.KNIFE, 8),
            (ProficiencyKind.KATANA, 9),
        ):
            proficiency = member.proficiency(kind)
            proficiency.level = level
            proficiency.progress = 99

        stats = member.battle_stats

        self.assertEqual((stats.attack_right, stats.attack_left), (41, 32))
        self.assertEqual(stats.hit_right.total, 120)
        self.assertEqual(stats.hit_left.total, 106)
        self.assertEqual(stats.hit, 113)
        self.assertEqual(stats.hit_bonus, 18)
        self.assertEqual(stats.evasion, 0)

    def test_two_handed_skill_increases_compatible_weapon_attack(self) -> None:
        sword = self.item(
            "SWORD",
            "RIGHT",
            "SWORD",
            attack=41,
            hit=100,
        )
        two_handed = self.skill("Two-Handed")
        record = {
            "name_en": "Ragna",
            "race": "HUMAN",
            "gender": "MALE",
            "base_str": 20,
            "base_agi": 20,
            "base_mag": 20,
            **GROWTH_FIELDS,
            "skills": ["Two-Handed"],
            "equip_right": "SWORD",
            **FACE_FIELDS,
            **PROFICIENCY_FIELDS,
            "eq_sword": 2,
        }
        member = Member.from_record(
            record,
            items={"SWORD": sword},
            skills={"Two-Handed": two_handed},
        )

        self.assertEqual(member.battle_stats.attack_right, 61)
        self.assertTrue(member.uses_two_handed_weapon(sword))

    def test_equipment_specials_grant_dual_wield_and_two_handed_skills(self) -> None:
        sword = self.item(
            "SWORD",
            "RIGHT",
            "SWORD",
            attack=40,
            hit=100,
        )
        dagger = self.item(
            "DAGGER",
            "RIGHT",
            "KNIFE",
            attack=20,
            hit=100,
        )
        dual_gloves = self.item(
            "DUAL GLOVES",
            "ARM",
            "HEAVY",
            special="DUAL_WIELD",
        )
        two_handed_gloves = self.item(
            "TWO HANDED GLOVES",
            "ARM",
            "HEAVY",
            special="TWO_HANDED",
        )
        record = {
            "name_en": "Equipment Skills",
            "race": "HUMAN",
            "gender": "MALE",
            "base_str": 20,
            "base_agi": 20,
            "base_mag": 20,
            **GROWTH_FIELDS,
            **FACE_FIELDS,
            **PROFICIENCY_FIELDS,
            "eq_sword": 2,
            "eq_knife": 2,
            "eq_shield": 2,
            "equip_right": "SWORD",
            "equip_arm": "DUAL GLOVES",
        }
        items = {
            item.key: item
            for item in (sword, dagger, dual_gloves, two_handed_gloves)
        }
        member = Member.from_record(record, items=items)

        self.assertTrue(member.has_skill("Dual-Wield"))
        self.assertTrue(member.can_equip_at(dagger, EquipmentSlot.LEFT))
        self.assertFalse(member.has_skill("Two-Handed"))

        member.equipment = member.equipment.replaced(
            {EquipmentSlot.ARM: two_handed_gloves}
        )

        self.assertFalse(member.has_skill("Dual-Wield"))
        self.assertTrue(member.has_skill("Two-Handed"))
        self.assertTrue(member.uses_two_handed_weapon(sword))
        self.assertEqual(member.battle_stats.attack_right, 60)

    def test_resistances_are_union_of_all_equipped_items(self) -> None:
        sword = self.item(
            "SWORD",
            "RIGHT",
            "SWORD",
            tolerance="炎冷",
        )
        robe = self.item(
            "ROBE",
            "BODY",
            tolerance="冷闇",
        )
        record = {
            "name_en": "Fiora",
            "race": "FAIRY",
            "gender": "FEMALE",
            "base_str": 17,
            "base_agi": 25,
            "base_mag": 24,
            **GROWTH_FIELDS,
            "equip_right": "SWORD",
            "equip_body": "ROBE",
            **FACE_FIELDS,
            **PROFICIENCY_FIELDS,
        }
        member = Member.from_record(
            record,
            items={"SWORD": sword, "ROBE": robe},
        )

        self.assertEqual(
            member.resistances,
            frozenset(
                (
                    ResistanceType.FIRE,
                    ResistanceType.FREEZE,
                    ResistanceType.DARK,
                )
            ),
        )

    def test_two_handed_equipment_reserves_the_left_hand(self) -> None:
        spear = self.item("SPEAR", "TWO_HANDS", "SPEAR")
        shield = self.item("SHIELD", "LEFT", "SHIELD")

        equipment = EquipmentSet({EquipmentSlot.RIGHT: spear})

        self.assertTrue(equipment.uses_both_hands)
        with self.assertRaisesRegex(MemberDataError, "left equipment"):
            EquipmentSet(
                {
                    EquipmentSlot.RIGHT: spear,
                    EquipmentSlot.LEFT: shield,
                }
            )

    def test_rejects_item_in_wrong_equipment_slot(self) -> None:
        robe = self.item("ROBE", "BODY")

        with self.assertRaisesRegex(MemberDataError, "cannot be equipped"):
            EquipmentSet({EquipmentSlot.HEAD: robe})

    def test_healthy_status_can_show_ok_or_nothing(self) -> None:
        localizer = Localizer(Language.JAPANESE)

        self.assertEqual(self.member.status(localizer, self.texts), "")
        self.assertEqual(
            self.member.status(localizer, self.texts, show_ok=True),
            "ＯＫ",
        )

    def test_status_uses_da2_condition_priority(self) -> None:
        localizer = Localizer(Language.ENGLISH)
        self.member.poisoned = True
        self.member.confused = 2
        self.member.sleeping = 3
        self.member.paralyzed = True

        self.assertEqual(
            self.member.status(localizer, self.texts, show_ok=True),
            "%PARALIZE%Ｐａｒａｌｙｚｅ",
        )

        self.member.hp = 0
        self.assertEqual(
            self.member.status(localizer, self.texts, show_ok=True),
            "%DEATH%Ｄｅａｄ",
        )

    def test_each_condition_uses_shared_condition_term(self) -> None:
        localizer = Localizer(Language.JAPANESE)
        cases = (
            ({"paralyzed": True}, "%PARALIZE%まひ"),
            ({"sleeping": 2}, "%SLEEP%ねむり"),
            ({"confused": 2}, "%CONFUSE%こんらん"),
            ({"poisoned": True}, "%POISON%どく"),
        )

        for values, expected in cases:
            with self.subTest(values=values):
                member = Member(self.member.definition, **values)
                self.assertEqual(member.status(localizer, self.texts), expected)

    def test_condition_state_types_are_validated(self) -> None:
        with self.assertRaisesRegex(TypeError, "paralyzed"):
            Member(self.member.definition, paralyzed=1)
        with self.assertRaisesRegex(TypeError, "sleeping"):
            Member(self.member.definition, sleeping=True)
        with self.assertRaisesRegex(ValueError, "confused"):
            Member(self.member.definition, confused=-1)
        with self.assertRaisesRegex(TypeError, "protection_level"):
            Member(self.member.definition, protection_level=True)
        with self.assertRaisesRegex(ValueError, "protection_level"):
            Member(self.member.definition, protection_level=3)
        with self.assertRaisesRegex(ValueError, "protection_level"):
            Member(self.member.definition, protection_level=-2)
        with self.assertRaisesRegex(TypeError, "speed_modifier"):
            Member(self.member.definition, speed_modifier=True)
        with self.assertRaisesRegex(ValueError, "speed_modifier"):
            Member(self.member.definition, speed_modifier=-2)

    def test_rejects_missing_base_ability(self) -> None:
        with self.assertRaisesRegex(MemberDataError, "base_mag"):
            Member.from_record(
                {
                    "name_en": "Fiora",
                    "race": "FAIRY",
                    "gender": "FEMALE",
                    "base_str": 17,
                    "base_agi": 25,
                    **GROWTH_FIELDS,
                }
            )

    def test_rejects_missing_or_unaligned_face_coordinate(self) -> None:
        record = {
            "name_en": "Fiora",
            "race": "FAIRY",
            "gender": "FEMALE",
            "base_str": 17,
            "base_agi": 25,
            "base_mag": 24,
            **GROWTH_FIELDS,
            **PROFICIENCY_FIELDS,
        }

        with self.assertRaisesRegex(MemberDataError, "face_x"):
            Member.from_record(record)

        record.update(face_x=16, face_y=0)
        with self.assertRaisesRegex(MemberDataError, "face_x"):
            Member.from_record(record)

    def test_returns_japanese_display_identity(self) -> None:
        identity = self.member.display_identity(
            Localizer(Language.JAPANESE),
            self.texts,
        )

        self.assertEqual(identity.name, "フィオラ")
        self.assertEqual(identity.race, "ようせい")
        self.assertEqual(identity.gender, "おんな")

    def test_chinese_name_uses_existing_english_fallback(self) -> None:
        identity = self.member.display_identity(
            Localizer(Language.SIMPLIFIED_CHINESE),
            self.texts,
        )

        self.assertEqual(identity.name, "Ｆｉｏｒａ")
        self.assertEqual(identity.race, "妖精")
        self.assertEqual(identity.gender, "女性")

    def test_english_display_identity_is_fullwidth(self) -> None:
        identity = self.member.display_identity(
            Localizer(Language.ENGLISH),
            self.texts,
        )

        self.assertEqual(identity.name, "Ｆｉｏｒａ")
        self.assertEqual(identity.race, "Ｆａｉｒｙ")
        self.assertEqual(identity.gender, "Ｆｅｍａｌｅ")

    def test_rejects_unknown_race(self) -> None:
        with self.assertRaises(MemberDataError):
            Member.from_record(
                {
                    "name_en": "Fiora",
                    "race": "UNKNOWN",
                    "gender": "FEMALE",
                    "base_str": 17,
                    "base_agi": 25,
                    "base_mag": 24,
                }
            )


if __name__ == "__main__":
    unittest.main()
