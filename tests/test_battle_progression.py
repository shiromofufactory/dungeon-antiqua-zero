from __future__ import annotations

import unittest
from unittest.mock import patch

from tests.game_data_fixtures import load_mock_items

from item import EquipmentSlot
from member import (
    Ability,
    AbilityPoints,
    Member,
    ProficiencyKind,
    internal_level_for_experience,
    required_experience_for_level,
)
from state import SaveData
from systems import (
    BattleProgression,
    EnemyProgressionData,
    InventorySystem,
    MonsterRecordSystem,
)


PROFICIENCIES = {kind.value: 0 for kind in ProficiencyKind}


def member_record(key: str, *, level_difference: int = 0) -> dict[str, object]:
    return {
        "name_en": key,
        "name_ja": key,
        "type": "SUB",
        "race": "HUMAN",
        "gender": "MALE",
        "lv_diff": level_difference,
        "base_hp": 40,
        "base_mp": 20,
        "base_str": 20,
        "base_agi": 20,
        "base_mag": 20,
        "face_x": 0,
        "face_y": 0,
        **PROFICIENCIES,
        "eq_sword": 1,
        "sp_mystic": 1,
    }


class ExperienceCurveTest(unittest.TestCase):
    def test_uses_plan_a_cumulative_thresholds(self) -> None:
        for level, experience in (
            (1, 0), (2, 42), (3, 88), (5, 198), (10, 716),
            (20, 7056), (30, 46036), (40, 156575), (70, 585314),
            (99, 999898),
        ):
            with self.subTest(level=level):
                self.assertEqual(required_experience_for_level(level), experience)

    def test_all_level_boundaries_resolve_before_and_at_threshold(self) -> None:
        self.assertEqual(internal_level_for_experience(-1), 1)
        self.assertEqual(internal_level_for_experience(0), 1)
        for level in range(2, 100):
            with self.subTest(level=level):
                threshold = required_experience_for_level(level)
                self.assertGreater(threshold, required_experience_for_level(level - 1))
                self.assertEqual(internal_level_for_experience(threshold - 1), level - 1)
                self.assertEqual(internal_level_for_experience(threshold), level)
        self.assertEqual(internal_level_for_experience(999999), 99)

    def test_level_41_onward_uses_a_constant_interval(self) -> None:
        for level in range(41, 99):
            with self.subTest(level=level):
                self.assertEqual(
                    required_experience_for_level(level + 1)
                    - required_experience_for_level(level),
                    14296,
                )

    def test_joining_offset_anchors_level_18_at_shared_experience_10(self) -> None:
        member = Member.from_record_at_internal_level(member_record("Alvan"), 18)

        member.set_joining_experience_offset(10)

        self.assertEqual(
            member.experience_offset, required_experience_for_level(18) - 10
        )
        self.assertEqual(member.refresh_internal_level(10), 18)
        next_level_experience = (
            required_experience_for_level(19) - member.experience_offset
        )
        self.assertEqual(member.refresh_internal_level(next_level_experience - 1), 18)
        self.assertEqual(member.refresh_internal_level(next_level_experience), 19)


class BattleProgressionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.items = load_mock_items()
        cls.sword = next(item for item in cls.items.values() if item.subtype == "SWORD")
        cls.other_item = next(
            item for item in cls.items.values() if item.key != cls.sword.key
        )

    def test_enemy_reward_uses_actual_action_count_and_final_floor(self) -> None:
        enemy = EnemyProgressionData(4, 1, 4, 25)
        progression = BattleProgression((enemy,))

        progression.record_enemy_action(0)
        progression.record_enemy_action(0)

        self.assertEqual(enemy.experience(0), 36)
        self.assertEqual(progression.rewards(), (43, 25))

    def test_shield_shares_attack_facts_and_applies_the_proficiency_cap(self) -> None:
        member = Member.from_record({**member_record("Fighter"), "eq_shield": 2})
        shield = member.proficiency(ProficiencyKind.SHIELD)
        sword = member.proficiency(ProficiencyKind.SWORD)
        shield.level, shield.progress = 2, 90
        sword.level, sword.progress = 1, 0
        progression = BattleProgression((EnemyProgressionData(4, 0, 1, 0),))
        progression.record_weapon_action(
            member, (self.sword, self.items["AEGIS"]), (4,),
            defeated_enemy_keys=("Target",), critical=True,
        )
        growth = progression.settle(SaveData(), (member,), proficiency_level_limit=2)

        self.assertEqual(growth.after[0].proficiencies[ProficiencyKind.SHIELD].total, 299)
        self.assertEqual(growth.after[0].proficiencies[ProficiencyKind.SWORD].total, 115)

    def test_capped_kinds_award_points_once_per_ability_and_member_on_escape(self) -> None:
        record = {**member_record("Fighter"), "eq_shield": 2, "sp_sacred": 2}
        wearer = Member.from_record(record)
        ally = Member.from_record({**record, "name_en": "Ally"})
        wearer.ability_points = AbilityPoints(strength=99, magic=98)
        wearer.equipment = wearer.equipment.replaced(
            {EquipmentSlot.ARM: self.items["ORDEAL RING"]},
        )
        progression = BattleProgression((EnemyProgressionData(7, 0, 1, 0),))
        for member in (wearer, ally):
            for kind in (
                ProficiencyKind.SWORD, ProficiencyKind.SHIELD,
                ProficiencyKind.MYSTIC, ProficiencyKind.SACRED,
            ):
                proficiency = member.proficiency(kind)
                proficiency.level, proficiency.progress = proficiency.max_level, 99
            weapons = (self.sword, self.items["AEGIS"])
            progression.record_weapon_action(member, weapons, (7,))
            progression.record_weapon_action(member, weapons, (7,))
            for kind in (ProficiencyKind.MYSTIC, ProficiencyKind.SACRED):
                progression.record_spell_use(member, kind, (7,), mp_spent=4)

        growth = progression.settle_escape(SaveData(), (wearer, ally))

        self.assertEqual(wearer.ability_points, AbilityPoints(1, 2, 0))
        self.assertEqual(ally.ability_points, AbilityPoints(1, 1, 1))
        self.assertEqual(wearer.permanent_abilities.strength, 21)
        self.assertEqual(wearer.permanent_abilities.magic, 21)
        self.assertEqual(ally.permanent_abilities.strength, 20)
        self.assertEqual(growth.before[0].proficiencies, growth.after[0].proficiencies)
        kinds = frozenset((
            ProficiencyKind.SWORD, ProficiencyKind.SHIELD,
            ProficiencyKind.MYSTIC, ProficiencyKind.SACRED,
        ))
        self.assertEqual(growth.ability_point_kinds, {"Fighter": kinds, "Ally": kinds})
        self.assertTrue(growth.has_result_growth)
        self.assertTrue(growth.has_level_up_growth)

    def test_training_requires_an_existing_aptitude_cap_and_positive_record(self) -> None:
        member = Member.from_record(member_record("Fighter"))
        sword = member.proficiency(ProficiencyKind.SWORD)
        sword.level, sword.progress = 8, 98
        mystic = member.proficiency(ProficiencyKind.MYSTIC)
        mystic.level, mystic.progress = 8, 99
        for enemy_level, mode_limit, mp_spent in ((7, None, 0), (6, None, 4), (9, 4, 4)):
            with self.subTest(enemy_level=enemy_level, mode_limit=mode_limit):
                progression = BattleProgression((EnemyProgressionData(enemy_level, 0, 1, 0),))
                progression.record_weapon_action(member, (self.sword,), (enemy_level,))
                progression.record_spell_use(
                    member, ProficiencyKind.MYSTIC, (enemy_level,), mp_spent=mp_spent,
                )
                result = progression.settle(SaveData(), (member,), proficiency_level_limit=mode_limit)
                self.assertEqual((sword.level, sword.progress), (8, 99))
                self.assertEqual(member.ability_points, AbilityPoints())
                self.assertFalse(result.ability_point_kinds)

    def test_result_tracks_the_kind_that_reaches_ability_cap_on_this_battle_only(self) -> None:
        member = Member.from_record({**member_record("Fighter"), "base_str": 31})
        member.ability_points = AbilityPoints(strength=99)
        sword = member.proficiency(ProficiencyKind.SWORD)
        sword.level, sword.progress = 8, 99
        for expected in ({"Fighter": frozenset((ProficiencyKind.SWORD,))}, {}):
            progression = BattleProgression((EnemyProgressionData(7, 0, 1, 0),))
            progression.record_weapon_action(member, (self.sword,), (7,))
            result = progression.settle_escape(SaveData(), (member,))
            self.assertEqual(result.ability_point_kinds, expected)

    def test_ability_points_alone_open_the_result_on_victory_and_escape(self) -> None:
        for escaped in (False, True):
            with self.subTest(escaped=escaped):
                member = Member.from_record(member_record("Fighter"))
                sword = member.proficiency(ProficiencyKind.SWORD)
                sword.level, sword.progress = 8, 99
                progression = BattleProgression((EnemyProgressionData(7, 7, 1, 0),))
                progression.record_weapon_action(member, (self.sword,), (7,))
                if not escaped:
                    progression.record_enemy_defeat(0)
                settle = progression.settle_escape if escaped else progression.settle

                growth = settle(SaveData(), (member,))

                self.assertEqual(member.ability_points, AbilityPoints(strength=1))
                self.assertEqual(growth.before, growth.after)
                self.assertTrue(growth.has_result_growth)
                self.assertFalse(growth.has_level_up_growth)

    def test_ability_cap_discards_points_from_battle_or_item_growth(self) -> None:
        for battle in (False, True):
            with self.subTest(battle=battle):
                member = Member.from_record({**member_record("Fighter"), "base_str": 31})
                member.ability_points = AbilityPoints(strength=99)
                if battle:
                    member.add_battle_ability_points(Ability.STRENGTH, 2)
                else:
                    self.assertTrue(member.increase_ability(Ability.STRENGTH))
                member.add_battle_ability_points(Ability.STRENGTH, 1)
                self.assertEqual(member.permanent_abilities.strength, 32)
                self.assertEqual(member.ability_points, AbilityPoints())

    def test_reinforcement_keeps_earlier_enemy_reward_identity(self) -> None:
        first = EnemyProgressionData(4, 0, 1, 25)
        reinforcement = EnemyProgressionData(2, 0, 1, 10)
        progression = BattleProgression((first,))
        progression.record_enemy_defeat(0)

        self.assertEqual(progression.register_enemy(reinforcement), 1)
        progression.record_enemy_action(1)
        progression.record_enemy_defeat(1)

        self.assertEqual(
            progression.rewards(),
            (first.experience(0) + reinforcement.experience(1), 35),
        )

    def test_escaped_enemy_gives_neither_experience_nor_gold(self) -> None:
        progression = BattleProgression(
            (
                EnemyProgressionData(4, 1, 4, 25),
                EnemyProgressionData(2, 0, 1, 10),
            )
        )
        progression.record_enemy_action(0)
        progression.record_enemy_escape(0)

        self.assertEqual(progression.rewards(), (48, 10))

    def test_revived_enemy_can_escape_and_a_second_defeat_updates_the_drop(self) -> None:
        first = EnemyProgressionData(2, 0, 1, 25, "First Enemy", self.sword.key, 16)
        second = EnemyProgressionData(2, 0, 1, 10, "Second Enemy", self.other_item.key, 16)
        for escaped in (False, True):
            with self.subTest(escaped=escaped):
                progression = BattleProgression((first, second))
                progression.record_enemy_defeat(1)
                progression.record_enemy_defeat(0)
                progression.record_enemy_revival(0)
                if escaped:
                    progression.record_enemy_escape(0)
                else:
                    progression.record_enemy_defeat(0)

                save_data = SaveData()
                growth = progression.settle(
                    save_data, (Member.from_record(member_record("Fighter")),),
                    inventory_system=InventorySystem(self.items),
                    monster_record_system=MonsterRecordSystem(save_data),
                )
                self.assertEqual(growth.gold_gained, 10 if escaped else 35)
                self.assertEqual(growth.treasure_drop.monster_key, (second if escaped else first).monster_key)

    def test_only_last_defeated_enemy_can_drop_its_treasure(self) -> None:
        save_data = SaveData()
        inventory = InventorySystem(self.items)
        records = MonsterRecordSystem(save_data)
        member = Member.from_record(member_record("Fighter"))
        progression = BattleProgression(
            (
                EnemyProgressionData(
                    1,
                    1,
                    1,
                    0,
                    "First Enemy",
                    self.sword.key,
                    16,
                ),
                EnemyProgressionData(
                    1,
                    1,
                    1,
                    0,
                    "Last Enemy",
                    self.other_item.key,
                    16,
                ),
            )
        )
        progression.record_enemy_defeat(0)
        progression.record_enemy_defeat(1)

        with patch("systems.battle_progression.random.randrange", return_value=15):
            growth = progression.settle(
                save_data,
                (member,),
                inventory_system=inventory,
                monster_record_system=records,
            )

        self.assertEqual(growth.treasure_drop.monster_key, "Last Enemy")
        self.assertEqual(growth.treasure_drop.item_key, self.other_item.key)
        self.assertEqual(inventory.quantity(self.sword), 0)
        self.assertEqual(inventory.quantity(self.other_item), 1)
        self.assertFalse(records.treasure_was_acquired("First Enemy"))
        self.assertTrue(records.treasure_was_acquired("Last Enemy"))

    def test_simultaneous_defeats_choose_smallest_index_for_treasure(self) -> None:
        save_data = SaveData()
        inventory = InventorySystem(self.items)
        records = MonsterRecordSystem(save_data)
        member = Member.from_record(member_record("Fighter"))
        progression = BattleProgression(
            (
                EnemyProgressionData(
                    1,
                    1,
                    1,
                    0,
                    "Smallest Index Enemy",
                    self.sword.key,
                    16,
                ),
                EnemyProgressionData(
                    1,
                    1,
                    1,
                    0,
                    "Larger Index Enemy",
                    self.other_item.key,
                    16,
                ),
            )
        )

        progression.record_simultaneous_enemy_defeats((1, 0))

        with patch("systems.battle_progression.random.randrange", return_value=15):
            growth = progression.settle(
                save_data,
                (member,),
                inventory_system=inventory,
                monster_record_system=records,
            )

        self.assertEqual(growth.treasure_drop.monster_key, "Smallest Index Enemy")
        self.assertEqual(growth.treasure_drop.item_key, self.sword.key)
        self.assertEqual(inventory.quantity(self.sword), 1)
        self.assertEqual(inventory.quantity(self.other_item), 0)

    def test_treasure_rate_is_a_sixteenth_roll(self) -> None:
        member = Member.from_record(member_record("Fighter"))

        for roll, expected_quantity in ((0, 1), (1, 0)):
            with self.subTest(roll=roll):
                save_data = SaveData()
                inventory = InventorySystem(self.items)
                records = MonsterRecordSystem(save_data)
                progression = BattleProgression(
                    (
                        EnemyProgressionData(
                            1,
                            1,
                            1,
                            0,
                            "Enemy",
                            self.sword.key,
                            1,
                        ),
                    )
                )
                progression.record_enemy_defeat(0)

                with patch(
                    "systems.battle_progression.random.randrange",
                    return_value=roll,
                ):
                    growth = progression.settle(
                        save_data,
                        (member,),
                        inventory_system=inventory,
                        monster_record_system=records,
                    )

                self.assertEqual(inventory.quantity(self.sword), expected_quantity)
                self.assertEqual(
                    growth.treasure_drop is not None,
                    bool(expected_quantity),
                )

    def test_full_inventory_discards_drop_without_recording_it(self) -> None:
        save_data = SaveData()
        inventory = InventorySystem(
            self.items,
            {
                self.sword.key: InventorySystem.stack_limit(self.sword),
            },
        )
        records = MonsterRecordSystem(save_data)
        member = Member.from_record(member_record("Fighter"))
        progression = BattleProgression(
            (
                EnemyProgressionData(
                    1,
                    1,
                    1,
                    0,
                    "Enemy",
                    self.sword.key,
                    16,
                ),
            )
        )
        progression.record_enemy_defeat(0)

        with patch("systems.battle_progression.random.randrange", return_value=0):
            growth = progression.settle(
                save_data,
                (member,),
                inventory_system=inventory,
                monster_record_system=records,
            )

        self.assertIsNone(growth.treasure_drop)
        self.assertEqual(
            inventory.quantity(self.sword),
            InventorySystem.stack_limit(self.sword),
        )
        self.assertFalse(records.treasure_was_acquired("Enemy"))

    def test_repeated_battles_accumulate_experience_in_the_live_save(self) -> None:
        save_data = SaveData(experience=30)
        member = Member.from_record(member_record("Fighter"))

        for _battle in range(3):
            progression = BattleProgression(
                (EnemyProgressionData(5, 4, 4, 0),)
            )
            growth = progression.settle(save_data, (member,))
            self.assertEqual(growth.experience_gained, 15)

        self.assertEqual(save_data.experience, 75)

    def test_weapon_settlement_carries_progress_into_the_next_level(self) -> None:
        member = Member.from_record(member_record("Fighter"))
        member.proficiency(ProficiencyKind.SWORD).progress = 95
        progression = BattleProgression((EnemyProgressionData(4, 0, 1, 0),))

        progression.record_weapon_action(member, (self.sword,), (4,))
        progression.record_weapon_action(member, (self.sword,), (4,))
        progression.record_weapon_action(
            member,
            (self.sword,),
            (4,),
            defeated_enemy_keys=("Coyote",),
            critical=True,
        )
        progression.settle(SaveData(), (member,))

        proficiency = member.proficiency(ProficiencyKind.SWORD)
        self.assertEqual((proficiency.level, proficiency.progress), (2, 10))

    def test_victory_and_escape_cap_weapon_and_spell_growth_but_preserve_npcs(self) -> None:
        for limit in (2, 4):
            for escape in (False, True):
                with self.subTest(limit=limit, escape=escape):
                    member = Member.from_record(member_record("Fighter"))
                    npc = Member.from_record_at_internal_level(
                        {**member_record("NPC"), "ad_sword": 2, "ad_mystic": 2},
                        60,
                    )
                    kinds = (ProficiencyKind.SWORD, ProficiencyKind.MYSTIC)
                    npc_before = tuple(
                        (npc.proficiency(kind).level, npc.proficiency(kind).progress)
                        for kind in kinds
                    )
                    progression = BattleProgression((EnemyProgressionData(99, 0, 1, 0),))
                    for kind in kinds:
                        member.proficiency(kind).level = limit
                        member.proficiency(kind).progress = 98
                    for actor in (member, npc):
                        progression.record_weapon_action(actor, (self.sword,), (99,))
                        progression.record_spell_use(
                            actor, ProficiencyKind.MYSTIC, (99,), mp_spent=9
                        )
                    settle = progression.settle_escape if escape else progression.settle
                    settle(SaveData(), (member, npc), proficiency_level_limit=limit)
                    for index, kind in enumerate(kinds):
                        proficiency = member.proficiency(kind)
                        self.assertEqual((proficiency.level, proficiency.progress), (limit, 99))
                        proficiency = npc.proficiency(kind)
                        self.assertGreater(npc_before[index][0], limit)
                        self.assertEqual((proficiency.level, proficiency.progress), npc_before[index])

    def test_experience_ceiling_awards_only_remaining_points_and_keeps_gold(self) -> None:
        for limit, expected_level in ((500, 8), (5000, 18), (999999, 99)):
            with self.subTest(limit=limit):
                member = Member.from_record(member_record("Fighter"))
                save_data = SaveData(experience=limit - 5)
                for expected_award in (5, 0):
                    progression = BattleProgression((EnemyProgressionData(5, 4, 4, 25),))
                    growth = progression.settle(
                        save_data, (member,), experience_limit=limit
                    )
                    self.assertEqual(growth.experience_gained, expected_award)
                    self.assertEqual(growth.gold_gained, 25)
                    self.assertEqual(save_data.experience, limit)
                    self.assertEqual(member.internal_level, expected_level)
                self.assertEqual(save_data.gold, 50)

    def test_default_experience_ceiling_stops_at_six_digits(self) -> None:
        member = Member.from_record(member_record("Fighter"))
        save_data = SaveData(experience=999998)
        for expected_award in (1, 0):
            growth = BattleProgression((EnemyProgressionData(5, 4, 4, 0),)).settle(
                save_data, (member,)
            )
            self.assertEqual(save_data.experience, 999999)
            self.assertEqual(growth.experience_gained, expected_award)

    def test_experience_already_over_ceiling_is_preserved_without_reward(self) -> None:
        member = Member.from_record(member_record("Fighter"))
        experience = required_experience_for_level(20)
        save_data = SaveData(experience=experience)
        growth = BattleProgression((EnemyProgressionData(5, 4, 4, 0),)).settle(
            save_data, (member,), experience_limit=5000
        )
        self.assertEqual(save_data.experience, experience)
        self.assertEqual(growth.experience_gained, 0)
        self.assertEqual(member.internal_level, 20)

    def test_weapon_combines_highest_target_level_defeat_species_and_critical(self) -> None:
        member = Member.from_record(member_record("Fighter"))
        progression = BattleProgression(
            tuple(EnemyProgressionData(level, 0, 1, 0) for level in (7, 1, 1))
        )

        progression.record_weapon_action(member, (self.sword,), (7,))
        progression.record_weapon_action(
            member,
            (self.sword,),
            (1,),
            defeated_enemy_keys=("Coyote",),
            critical=True,
        )
        progression.record_weapon_action(
            member,
            (self.sword,),
            (1,),
            defeated_enemy_keys=("Cobra",),
        )
        progression.record_weapon_action(
            member,
            (self.sword,),
            (1,),
            defeated_enemy_keys=("Coyote", "Cobra"),
            critical=True,
        )
        progression.settle(SaveData(), (member,))

        # (Base 1 + two species + one critical bonus) × (aptitude 1 + target LV 7 + 1 - weapon LV 1).
        proficiency = member.proficiency(ProficiencyKind.SWORD)
        self.assertEqual((proficiency.level, proficiency.progress), (1, 32))

    def test_two_handed_attacks_add_at_most_one_weapon_usage_point(self) -> None:
        cases = (
            (False, False, 4, 15, 10),
            (True, False, 4, 20, 10),
            (True, True, 4, 40, 20),
            (True, True, 30, 100, 100),
        )
        for two_handed, ring, enemy_level, weapon_gain, spell_gain in cases:
            with self.subTest(two_handed=two_handed, ring=ring, enemy_level=enemy_level):
                member = Member.from_record(member_record("Fighter"))
                if ring:
                    member.equipment = member.equipment.replaced(
                        {EquipmentSlot.ARM: self.items["ORDEAL RING"]}
                    )
                progression = BattleProgression((EnemyProgressionData(enemy_level, 0, 1, 0),))
                for _ in range(2):
                    progression.record_weapon_action(
                        member, (self.sword,), (enemy_level,), two_handed=two_handed,
                    )
                progression.record_weapon_action(
                    member, (self.sword,), (enemy_level,),
                    defeated_enemy_keys=("Coyote",), critical=True,
                )
                progression.record_spell_use(
                    member, ProficiencyKind.MYSTIC, (enemy_level,), mp_spent=4,
                )

                growth = progression.settle(SaveData(), (member,))

                for kind, expected in (
                    (ProficiencyKind.SWORD, weapon_gain), (ProficiencyKind.MYSTIC, spell_gain),
                ):
                    self.assertEqual(
                        growth.after[0].proficiencies[kind].total
                        - growth.before[0].proficiencies[kind].total,
                        expected,
                    )

    def test_coyotes_and_cobras_award_nine_for_two_defeated_species(self) -> None:
        for simultaneous in (False, True):
            with self.subTest(simultaneous=simultaneous):
                record = {**member_record("Fighter"), "eq_sword": 2}
                member = Member.from_record(record)
                member.proficiency(ProficiencyKind.SWORD).level = 2
                member.proficiency(ProficiencyKind.SWORD).progress = 0
                progression = BattleProgression(
                    tuple(EnemyProgressionData(level, 0, 5, 0) for level in (1, 1, 1, 2, 2))
                )
                if simultaneous:
                    progression.record_weapon_action(
                        member,
                        (self.sword,),
                        (1, 1, 1, 2, 2),
                        defeated_enemy_keys=("Coyote", "Coyote", "Coyote", "Cobra", "Cobra"),
                    )
                else:
                    for key, level in (("Coyote", 1),) * 3 + (("Cobra", 2),) * 2:
                        progression.record_weapon_action(
                            member, (self.sword,), (level,), defeated_enemy_keys=(key,)
                        )
                progression.settle(SaveData(), (member,))

                proficiency = member.proficiency(ProficiencyKind.SWORD)
                self.assertEqual((proficiency.level, proficiency.progress), (2, 9))

    def test_attacking_only_a_coyote_without_defeating_it_awards_two(self) -> None:
        record = {**member_record("Fighter"), "eq_sword": 2}
        member = Member.from_record(record)
        member.proficiency(ProficiencyKind.SWORD).level = 2
        member.proficiency(ProficiencyKind.SWORD).progress = 0
        progression = BattleProgression(
            (EnemyProgressionData(1, 0, 3, 0), EnemyProgressionData(2, 0, 2, 0))
        )

        progression.record_weapon_action(member, (self.sword,), (1,))
        progression.record_weapon_action(member, (self.sword,), (1,))
        progression.settle_escape(SaveData(), (member,))

        proficiency = member.proficiency(ProficiencyKind.SWORD)
        self.assertEqual((proficiency.level, proficiency.progress), (2, 2))

    def test_legacy_wand_and_rod_share_one_weapon_proficiency(self) -> None:
        member = Member.from_record({**member_record("Fighter"), "eq_rod": 1})
        progression = BattleProgression((EnemyProgressionData(7, 0, 1, 0),))
        rod = self.items["ROD of SILENCE"]
        legacy_wand = self.items["WAND of FIRE"]

        progression.record_weapon_action(member, (rod,), (7,))
        progression.record_weapon_action(
            member, (legacy_wand,), (2,), defeated_enemy_keys=("Cobra",), critical=True,
        )
        progression.settle(SaveData(), (member,))

        staff = member.proficiency(ProficiencyKind.ROD)
        self.assertIs(member.weapon_proficiency(rod), staff)
        self.assertIs(member.weapon_proficiency(legacy_wand), staff)
        self.assertEqual((staff.level, staff.progress), (1, 24))

    def test_weapon_facts_are_separate_by_member_and_weapon_kind(self) -> None:
        member = Member.from_record({**member_record("Fighter"), "eq_axe": 1})
        other = Member.from_record(member_record("Other Fighter"))
        axe = next(item for item in self.items.values() if item.subtype == "AXE")
        progression = BattleProgression((EnemyProgressionData(4, 0, 1, 0),))

        progression.record_weapon_action(
            member, (self.sword, self.sword), (3,), defeated_enemy_keys=("Coyote",)
        )
        progression.record_weapon_action(
            member, (axe,), (2,), defeated_enemy_keys=("Cobra",), critical=True
        )
        progression.record_weapon_action(other, (self.sword,), (4,))
        progression.settle(SaveData(), (member, other))

        self.assertEqual(member.proficiency(ProficiencyKind.SWORD).progress, 8)
        self.assertEqual(member.proficiency(ProficiencyKind.AXE).progress, 9)
        self.assertEqual(other.proficiency(ProficiencyKind.SWORD).progress, 5)

    def test_weapon_formula_uses_settlement_level_and_never_awards_negative_progress(self) -> None:
        for final_level, expected in ((1, 20), (5, 4), (6, 0), (8, 0)):
            with self.subTest(final_level=final_level):
                member = Member.from_record(member_record("Fighter"))
                proficiency = member.proficiency(ProficiencyKind.SWORD)
                proficiency.level = 5
                progression = BattleProgression((EnemyProgressionData(4, 0, 1, 0),))
                progression.record_weapon_action(
                    member, (self.sword,), (4,),
                    defeated_enemy_keys=("Coyote", "Cobra"), critical=True,
                )
                proficiency.level = final_level
                progression.settle(SaveData(), (member,))
                self.assertEqual((proficiency.level, proficiency.progress), (final_level, expected))

    def test_weapon_rejects_invalid_defeated_species_keys(self) -> None:
        member = Member.from_record(member_record("Fighter"))
        progression = BattleProgression((EnemyProgressionData(4, 0, 1, 0),))

        for keys in (("",), (1,), (None,)):
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                progression.record_weapon_action(
                    member, (self.sword,), (4,), defeated_enemy_keys=keys
                )
        with self.assertRaises(TypeError):
            progression.record_weapon_action(
                member, (self.sword,), (4,), defeated_enemy_keys="Coyote"
            )

    def test_spell_uses_highest_enemy_level_and_cumulative_paid_mp(self) -> None:
        member = Member.from_record(member_record("Mage"))
        member.proficiency(ProficiencyKind.MYSTIC).progress = 95
        progression = BattleProgression(
            tuple(EnemyProgressionData(level, 0, 1, 0) for level in (4, 3))
        )

        progression.record_spell_use(
            member, ProficiencyKind.MYSTIC, (4,), mp_spent=4
        )
        progression.record_spell_use(
            member, ProficiencyKind.MYSTIC, (3,), mp_spent=5
        )
        progression.settle(SaveData(), (member,))

        proficiency = member.proficiency(ProficiencyKind.MYSTIC)
        self.assertEqual((proficiency.level, proficiency.progress), (2, 10))

    def test_spell_growth_stops_at_zero_for_low_targets_or_no_mp_spent(self) -> None:
        cases = ((2, 10, 0), (3, 10, 0), (4, 10, 3), (9, 0, 0))
        for enemy_level, mp_spent, expected in cases:
            with self.subTest(enemy_level=enemy_level, mp_spent=mp_spent):
                member = Member.from_record(member_record("Mage"))
                proficiency = member.proficiency(ProficiencyKind.MYSTIC)
                proficiency.level, proficiency.progress = 5, 40
                progression = BattleProgression(
                    (EnemyProgressionData(enemy_level, 0, 1, 0),)
                )
                progression.record_spell_use(
                    member, ProficiencyKind.MYSTIC, (enemy_level,), mp_spent=mp_spent
                )

                progression.settle(SaveData(), (member,))

                self.assertEqual(
                    (proficiency.level, proficiency.progress), (5, 40 + expected)
                )

    def test_victory_and_escape_cap_each_weapon_and_spell_gain_at_one_hundred(self) -> None:
        axe = next(item for item in self.items.values() if item.subtype == "AXE")
        spell_kinds = (ProficiencyKind.MYSTIC, ProficiencyKind.SACRED)
        kinds = (ProficiencyKind.SWORD, ProficiencyKind.AXE, *spell_kinds)
        for escape in (False, True):
            with self.subTest(escape=escape):
                member = Member.from_record(
                    {**member_record("Fighter"), "eq_axe": 1, "sp_sacred": 1}
                )
                for kind in kinds:
                    member.proficiency(kind).progress = 95
                progression = BattleProgression(
                    tuple(EnemyProgressionData(99, 0, 1, 0) for _ in range(2))
                )
                progression.record_weapon_action(
                    member, (self.sword, axe), (99, 99),
                    defeated_enemy_keys=("Coyote", "Cobra"), critical=True,
                )
                for kind in spell_kinds:
                    progression.record_spell_use(member, kind, (99,), mp_spent=9)

                settle = progression.settle_escape if escape else progression.settle
                settle(SaveData(), (member,))

                for kind in kinds:
                    with self.subTest(kind=kind):
                        proficiency = member.proficiency(kind)
                        self.assertEqual((proficiency.level, proficiency.progress), (2, 95))

    def test_ordeal_ring_doubles_only_the_wearers_gains_before_the_battle_cap(self) -> None:
        kinds = (ProficiencyKind.SWORD, ProficiencyKind.MYSTIC)
        for escape, enemy_level, expected in (
            (False, 4, ((10, 20), (5, 10))),
            (True, 60, ((100, 100), (61, 100))),
        ):
            with self.subTest(escape=escape):
                wearer = Member.from_record(member_record("Wearer"))
                ally = Member.from_record(member_record("Ally"))
                wearer.equipment = wearer.equipment.replaced(
                    {EquipmentSlot.ARM: self.items["ORDEAL RING"]}
                )
                party = (wearer, ally)
                progression = BattleProgression((EnemyProgressionData(enemy_level, 0, 1, 0),))
                for member in party:
                    progression.record_weapon_action(member, (self.sword,), (enemy_level,))
                    progression.record_spell_use(
                        member, ProficiencyKind.MYSTIC, (enemy_level,), mp_spent=4,
                    )

                settle = progression.settle_escape if escape else progression.settle
                growth = settle(SaveData(), party)

                gains = tuple(
                    tuple(
                        after.proficiencies[kind].total - before.proficiencies[kind].total
                        for kind in kinds
                    )
                    for before, after in zip(growth.before, growth.after)
                )
                self.assertEqual(gains, expected)

    def test_escape_settles_proficiencies_and_mp_without_rewards_or_hp(self) -> None:
        save_data = SaveData(experience=30, gold=40)
        member = Member.from_record(member_record("Escaping Mage"))
        member.max_hp = 1
        member.hp = 1
        member.max_mp = 1
        member.mp = 1
        member.proficiency(ProficiencyKind.SWORD).progress = 95
        member.proficiency(ProficiencyKind.MYSTIC).progress = 95
        progression = BattleProgression(
            (EnemyProgressionData(10, 0, 1, 500),)
        )
        progression.record_hp_growth_participation(member)
        progression.record_weapon_action(member, (self.sword,), (10,))
        progression.record_spell_use(
            member,
            ProficiencyKind.MYSTIC,
            (10,),
            mp_spent=9,
        )

        growth = progression.settle_escape(save_data, (member,))

        self.assertEqual((save_data.experience, save_data.gold), (30, 40))
        self.assertEqual((growth.experience_gained, growth.gold_gained), (0, 0))
        self.assertEqual(member.max_hp, 1)
        self.assertGreater(member.max_mp, 1)
        self.assertGreater(
            member.proficiency(ProficiencyKind.SWORD).level * 100
            + member.proficiency(ProficiencyKind.SWORD).progress,
            195,
        )
        self.assertGreater(
            member.proficiency(ProficiencyKind.MYSTIC).level * 100
            + member.proficiency(ProficiencyKind.MYSTIC).progress,
            195,
        )
        self.assertTrue(growth.has_result_growth)

    def test_result_growth_distinguishes_progress_from_level_up(self) -> None:
        member = Member.from_record(member_record("Fighter"))
        progression = BattleProgression((EnemyProgressionData(1, 1, 1, 0),))
        progression.record_weapon_action(member, (self.sword,), (1,))

        growth = progression.settle(SaveData(), (member,))

        self.assertTrue(growth.has_result_growth)
        self.assertFalse(growth.has_level_up_growth)

    def test_no_growth_can_skip_the_result_screen(self) -> None:
        member = Member.from_record(member_record("Fighter"))
        progression = BattleProgression((EnemyProgressionData(1, 1, 1, 0),))

        growth = progression.settle(SaveData(), (member,))

        self.assertFalse(growth.has_result_growth)
        self.assertFalse(growth.has_level_up_growth)

    def test_victory_limits_hp_growth_to_one_internal_level_step(self) -> None:
        member = Member.from_record(member_record("Fighter"))
        member.experience_offset = required_experience_for_level(5)
        progression = BattleProgression((EnemyProgressionData(1, 1, 1, 0),))
        progression.record_hp_growth_participation(member)

        progression.settle(SaveData(), (member,))

        self.assertEqual(member.internal_level, 5)
        self.assertEqual((member.max_hp, member.hp_applied_level), (47, 2))
        self.assertEqual(member.calculated_max_hp(), 62)

    def test_hp_growth_skips_members_without_participation_in_this_battle(self) -> None:
        party = tuple(
            Member.from_record(member_record(name))
            for name in ("Caster", "First Fighter", "Second Fighter")
        )
        for member in party:
            member.max_hp = 1
        enemies = (EnemyProgressionData(1, 1, 1, 0),)
        progression = BattleProgression(enemies)
        progression.record_spell_use(party[0], ProficiencyKind.MYSTIC, (1,), mp_spent=1)
        for member in party[1:]:
            progression.record_hp_growth_participation(member)

        save_data = SaveData()
        growth = progression.settle(save_data, party)

        self.assertEqual(
            tuple(after.max_hp > 1 for after in growth.after), (False, True, False),
        )
        next_growth = BattleProgression(enemies).settle(save_data, party)
        self.assertEqual(
            tuple(after.max_hp for after in next_growth.after),
            tuple(before.max_hp for before in next_growth.before),
        )

    def test_victory_uses_spell_step_when_maximum_spell_level_increases(
        self,
    ) -> None:
        member = Member.from_record(member_record("Mage"))
        member.experience_offset = required_experience_for_level(5)
        member.proficiency(ProficiencyKind.MYSTIC).progress = 95
        progression = BattleProgression((EnemyProgressionData(10, 10, 1, 0),))
        progression.record_spell_use(
            member, ProficiencyKind.MYSTIC, (10,), mp_spent=1
        )

        progression.settle(SaveData(), (member,))

        self.assertEqual(member.internal_level, 5)
        self.assertEqual(member.proficiency(ProficiencyKind.MYSTIC).level, 2)
        self.assertEqual((member.max_mp, member.mp_applied_level), (17, 1))
        self.assertEqual(member.calculated_max_mp(), 21)

    def test_mp_recipient_alone_is_excluded_from_hp_growth(self) -> None:
        first = Member.from_record(member_record("First"))
        second = Member.from_record(member_record("Second"))
        first.max_hp = second.max_hp = 1
        first.hp = second.hp = 1
        first.max_mp = second.max_mp = 0
        first.mp = second.mp = 0
        progression = BattleProgression((EnemyProgressionData(10, 0, 1, 0),))
        for member in (first, second):
            progression.record_hp_growth_participation(member)
        progression.record_spell_use(
            first, ProficiencyKind.MYSTIC, (10,), mp_spent=1
        )
        progression.record_spell_use(
            second, ProficiencyKind.MYSTIC, (10,), mp_spent=1
        )

        progression.settle(SaveData(), (first, second))

        self.assertEqual(first.max_hp, 1)
        self.assertGreater(second.max_hp, 1)
        self.assertGreater(first.max_mp, 0)
        self.assertEqual(second.max_mp, 0)

    def test_dead_member_keeps_experience_and_skips_visible_growth(self) -> None:
        member = Member.from_record(member_record("Dead"))
        member.hp = 0
        save_data = SaveData(experience=30)
        old_hp = member.max_hp
        old_proficiency = member.proficiency(ProficiencyKind.MYSTIC).progress
        progression = BattleProgression((EnemyProgressionData(10, 0, 1, 0),))
        progression.record_hp_growth_participation(member)
        progression.record_spell_use(
            member, ProficiencyKind.MYSTIC, (10,), mp_spent=9
        )

        growth = progression.settle(save_data, (member,))

        self.assertEqual(member.internal_level, 1)
        self.assertEqual(member.experience_offset, -growth.experience_gained)
        self.assertEqual(save_data.experience + member.experience_offset, 30)
        self.assertEqual(member.max_hp, old_hp)
        self.assertEqual(
            member.proficiency(ProficiencyKind.MYSTIC).progress,
            old_proficiency,
        )

    def test_victory_updates_joined_members_outside_the_party(self) -> None:
        fiora = Member.from_record(member_record("Fiora"))
        fiora.hp = 0
        survivor = Member.from_record(member_record("Survivor"))
        survivor.experience_offset = -20
        departed = Member.from_record(member_record("Departed"))
        dead_departed = Member.from_record(member_record("Dead Departed"))
        dead_departed.hp = 0
        unjoined = Member.from_record(member_record("Unjoined"))
        unjoined.has_joined = False
        character_states = {
            member.definition.key: member
            for member in (fiora, survivor, departed, dead_departed, unjoined)
        }
        departed_hp = departed.max_hp
        progression = BattleProgression((EnemyProgressionData(5, 4, 1, 0),))

        growth = progression.settle(
            SaveData(), (fiora, survivor), character_states=character_states,
        )

        self.assertEqual((fiora.experience_offset, fiora.internal_level), (0, 2))
        self.assertEqual((survivor.experience_offset, survivor.internal_level), (-20, 1))
        self.assertEqual((departed.internal_level, departed.max_hp), (2, departed_hp))
        self.assertEqual((dead_departed.experience_offset, dead_departed.internal_level), (-60, 1))
        self.assertEqual((unjoined.experience_offset, unjoined.internal_level), (0, 1))
        self.assertEqual(len(growth.after), 2)

    def test_experience_overflow_only_fills_negative_offsets_of_survivors(self) -> None:
        for initial_experience, gained, expected_offset in (
            (999_999, 0, -500),
            (999_499, 500, -1000),
        ):
            with self.subTest(initial_experience=initial_experience):
                save_data = SaveData(experience=initial_experience)
                fiora = Member.from_record(member_record("Fiora"))
                behind = Member.from_record(member_record("Behind"))
                behind.experience_offset = -2000
                nearly_caught_up = Member.from_record(member_record("Nearly"))
                nearly_caught_up.experience_offset = -100
                ahead = Member.from_record(member_record("Ahead"))
                ahead.experience_offset = 50
                dead = Member.from_record(member_record("Dead"))
                dead.hp = 0
                dead.experience_offset = -2000
                progression = BattleProgression((EnemyProgressionData(25, 20, 1, 0),))

                growth = progression.settle(
                    save_data, (fiora, behind, ahead, dead),
                    character_states={"Nearly": nearly_caught_up},
                )

                self.assertEqual(growth.experience_gained, gained)
                self.assertEqual(save_data.experience, 999_999)
                self.assertEqual(behind.experience_offset, expected_offset)
                self.assertEqual(nearly_caught_up.experience_offset, 0)
                self.assertEqual(ahead.experience_offset, 50)
                self.assertEqual(dead.experience_offset, -2000 - gained)


if __name__ == "__main__":
    unittest.main()
