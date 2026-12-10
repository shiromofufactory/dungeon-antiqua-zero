from __future__ import annotations

import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from tests.game_data_fixtures import (
    load_mock_items,
    load_mock_party,
    load_fixture_records,
    load_mock_skills,
)

from battle_commands import BattleCommand
from battle_magic import SpellAffinity
from battle_physical import member_physical_attack, resolve_physical_attack
from item import AdditionalEffect, AttackAttribute
from member import EquipmentSlot, FormationRow
from monster import MonsterTribe
from resistance import ResistanceType
from scenes.battle import (
    ATTACK_DAMAGE_POPUP_DELAY_FRAME_COUNT,
    BattleMonster,
    BattlePhase,
    BattleScene,
)
from state import SaveData
from systems import MonsterRecordSystem


class BattleTribeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items = load_mock_items()
        cls.skills = load_mock_skills()
        cls.goblin = next(r for r in load_fixture_records("monsters.json")
                          if r["name_en"] == "Goblin Shaman")
        cls.fafnir = next(r for r in load_fixture_records("monsters.json")
                          if r["name_en"] == "ファーヴニル")

    def scene(self, weapon=None, *, command=BattleCommand.ATTACK):
        member = load_mock_party(self.items, self.skills, character_keys=("Fiora",))[0]
        member.formation_row = FormationRow.FRONT
        member.equipment = member.equipment.replaced({
            EquipmentSlot.RIGHT: weapon or self.items["GOBLIN SLAYER"],
        })
        scene = BattleScene.__new__(BattleScene)
        scene.party = (member,)
        scene.active_party_index = 0
        scene._clear_action_motion_state()
        scene.affinity_popups = []
        scene.monsters = (BattleMonster.from_record(self.goblin, is_front_row=True),)
        scene.attack_poses = {}
        scene.selected_command = command
        scene.selectable_target_indexes = (0,)
        scene.selected_target_index = 0
        scene.target_cursor = Mock()
        scene.command_window = Mock()
        scene._refresh_monster_name_colors = Mock()
        scene._show_battle_popup = Mock()
        scene._command_label = Mock(return_value="")
        return scene

    def test_goblin_slayer_against_goblin_shaman_uses_da2_bonus(self):
        scene = self.scene()
        member = scene.party[0]
        self.assertIs(scene.monsters[0].tribe, MonsterTribe.GOBLIN)
        with patch("scenes.battle.random.randint", side_effect=(0, 99)):
            self.assertTrue(scene._begin_attack_presentation())
        strike = scene.attack_presentation.strikes[0]
        expected = resolve_physical_attack(
            attack=member_physical_attack(
                member.battle_stats.attack_right, member.adjusted_abilities.strength,
                member.weapon_level(self.items["GOBLIN SLAYER"]), member.internal_level,
            ),
            hit=member.battle_stats.hit_right.total,
            target_defense=scene.monsters[0].effective_defense,
            target_evasion=scene.monsters[0].combat_stats.evasion,
            hit_roll=0, weapon_effective=True,
        )
        self.assertTrue(strike.is_hit)
        self.assertTrue(strike.is_critical)
        self.assertTrue(strike.is_weak)
        self.assertEqual(strike.damage, expected.damage)

    def test_onigoroshi_resists_fafnirs_physical_hit_and_displays_resist(self):
        weapon = self.items["ONIGOROSHI"]
        attack, hit = self.fafnir["attack"], self.fafnir["hit"]
        for warded in (False, True):
            with self.subTest(warded=warded):
                scene = self.scene(weapon if warded else replace(weapon, effective_tribe=None))
                actor = BattleMonster.from_record(self.fafnir, is_front_row=True)
                scene.monsters = (actor,)
                scene.defending_party_indexes = set()
                scene.affinity_popups = []
                scene._party_draw_position = Mock(return_value=(188, 64))
                with patch("scenes.battle.random.randint", return_value=0), patch("scenes.battle.play_se"):
                    scene._begin_standard_monster_attack(actor, target_indexes=(0,))
                stats = scene.party[0].battle_stats
                hit_factor = 0.8 + hit * (100 - stats.evasion) / 25000
                if warded:
                    expected = int((attack - stats.defense) * hit_factor
                                   * (1 - stats.defense / 200) + 0.99) // 2
                else:
                    expected = int(attack * 1.5 * hit_factor * (1 - stats.defense / 100) + 0.99)
                self.assertEqual(scene.monster_attack_damage, expected)
                self.assertEqual(scene.monster_attack_critical, not warded)
                self.assertEqual([popup.affinity for popup in scene.affinity_popups],
                                 [SpellAffinity.RESIST] if warded else [])

    def test_each_attack_path_combines_species_and_attribute_once(self):
        for command in (BattleCommand.ATTACK, BattleCommand.AIM, BattleCommand.FOCUS,
                        BattleCommand.AMBUSH, BattleCommand.IAI):
            results = []
            for attribute in (None, AttackAttribute.FIRE):
                weapon = replace(self.items["GOBLIN SLAYER"], attack_attribute=attribute,
                                 additional_effect=AdditionalEffect.DEATH)
                if command is BattleCommand.IAI:
                    weapon = replace(weapon, subtype="KATANA")
                scene = self.scene(weapon, command=command)
                scene.party[0].skills.append(self.skills["Lethal"])
                if command is BattleCommand.IAI:
                    scene.party[0].skills.append(self.skills["Iai"])
                scene.monsters[0].weaknesses = frozenset((ResistanceType.FIRE,))
                scene.monsters[0].resistances = frozenset((ResistanceType.DEATH,))
                with patch("scenes.battle.random.randint", return_value=0):
                    self.assertTrue(scene._begin_attack_presentation())
                results.append(scene.attack_presentation.strikes[0])
            with self.subTest(command=command):
                self.assertTrue(results[0].is_critical)
                self.assertEqual(results[0].damage, results[1].damage)
                self.assertEqual(results[0].additional_effects, ())
                self.assertEqual(results[1].additional_effects, ())

    def test_dual_wield_checks_each_weapons_tribe_independently(self):
        scene = self.scene()
        member = scene.party[0]
        member.skills.append(self.skills["Dual-Wield"])
        member.equipment = member.equipment.replaced({
            EquipmentSlot.LEFT: self.items["IRON SWORD"],
        })
        with patch("scenes.battle.random.randint", return_value=0):
            self.assertTrue(scene._begin_attack_presentation())
        self.assertEqual(
            tuple((s.is_weak, s.is_critical) for s in scene.attack_presentation.strikes),
            ((True, True), (False, False)),
        )

    def test_species_bonus_does_not_turn_a_miss_into_a_hit(self):
        scene = self.scene()
        scene.monsters[0].combat_stats = replace(scene.monsters[0].combat_stats, evasion=100)
        with patch("scenes.battle.random.randint", return_value=99):
            self.assertTrue(scene._begin_attack_presentation())
        strike = scene.attack_presentation.strikes[0]
        self.assertFalse(strike.is_hit)
        self.assertFalse(strike.is_critical)
        self.assertEqual(strike.damage, 0)

    def test_chizakura_only_drains_targets_without_dark_resistance(self):
        for command in (BattleCommand.ATTACK, BattleCommand.IAI):
            damages = []
            for resistant in (False, True):
                with self.subTest(command=command, resistant=resistant):
                    scene = self.scene(self.items["CHIZAKURA!"], command=command)
                    scene.monster_record_system = MonsterRecordSystem(SaveData())
                    caster = scene.party[0]
                    caster.hp = caster.max_hp - 1
                    if command is BattleCommand.IAI:
                        caster.skills.append(self.skills["Iai"])
                    target = scene.monsters[0]
                    target.resistances = frozenset({ResistanceType.DARK}) if resistant else frozenset()
                    records = scene.monster_record_system
                    scene.phase = BattlePhase.TARGET
                    self.assertIs(scene._target_affinity(0), SpellAffinity.NORMAL)
                    scene.healing_popups = []
                    scene._party_draw_position = Mock(return_value=(188, 64))
                    scene._refresh_party_hp_text = Mock()
                    scene._begin_action_motion(use_cast_pose=False)
                    with patch("scenes.battle.random.randint", return_value=0), patch("scenes.battle.play_se"):
                        self.assertTrue(scene._begin_attack_presentation())
                        presentation = scene.attack_presentation
                        strike, = presentation.strikes
                        damages.append(strike.damage)
                        self.assertGreater(strike.damage, 0)
                        self.assertEqual(records.affinity_is_revealed(target.key, ResistanceType.DARK),
                                         not resistant)
                        presentation.elapsed_frame = strike.hit_start_frame - 1
                        scene._update_attack_presentation()
                        presentation.elapsed_frame += ATTACK_DAMAGE_POPUP_DELAY_FRAME_COUNT - 1
                        scene._update_attack_presentation()
                    self.assertTrue(records.affinity_is_revealed(target.key, ResistanceType.DARK))
                    self.assertEqual([popup.affinity for popup in scene.affinity_popups],
                                     [SpellAffinity.RESIST] if resistant else [])
                    scene.phase = BattlePhase.TARGET
                    self.assertIs(scene._target_affinity(0),
                                  SpellAffinity.RESIST if resistant else SpellAffinity.NORMAL)
                    self.assertLess(target.state.hp, target.state.max_hp)
                    self.assertEqual(caster.hp, caster.max_hp - int(resistant))
                    self.assertEqual([popup.amount for popup in scene.healing_popups], [] if resistant else [1])
            if len(damages) == 2:
                self.assertEqual(damages[0], damages[1])

    def test_weapon_status_resistance_is_revealed_without_a_resist_marker(self):
        for effect, resistance in (
            (AdditionalEffect.SLEEP, ResistanceType.SLEEP),
            (AdditionalEffect.DEATH, ResistanceType.DEATH),
        ):
            with self.subTest(effect=effect):
                weapon = replace(self.items["SLEEP BLADE"], additional_effect=effect)
                scene = self.scene(weapon)
                target = scene.monsters[0]
                target.resistances = frozenset({resistance})
                records = scene.monster_record_system = MonsterRecordSystem(SaveData())
                scene.phase = BattlePhase.TARGET
                self.assertIs(scene._target_affinity(0), SpellAffinity.NORMAL)

                with patch("scenes.battle.random.randint", return_value=0), patch("scenes.battle.play_se"):
                    self.assertTrue(scene._begin_attack_presentation())
                    strike, = scene.attack_presentation.strikes
                    self.assertGreater(strike.damage, 0)
                    self.assertEqual(strike.additional_effects, ())
                    self.assertFalse(records.affinity_is_revealed(target.key, resistance))
                    scene.attack_presentation.elapsed_frame = (
                        strike.hit_start_frame + ATTACK_DAMAGE_POPUP_DELAY_FRAME_COUNT - 1
                    )
                    scene._update_attack_presentation()

                self.assertEqual(target.state.sleeping, 0)
                self.assertEqual(target.state.hp, target.state.max_hp - strike.damage)
                self.assertTrue(records.affinity_is_revealed(target.key, resistance))
                self.assertEqual(scene.affinity_popups, [])
                scene.phase = BattlePhase.TARGET
                self.assertIs(scene._target_affinity(0), SpellAffinity.NORMAL)

    def test_missed_chizakura_attack_does_not_discover_dark_resistance(self):
        scene = self.scene(self.items["CHIZAKURA!"])
        target = scene.monsters[0]
        target.resistances = frozenset({ResistanceType.DARK})
        target.combat_stats = replace(target.combat_stats, evasion=100)
        scene.monster_record_system = MonsterRecordSystem(SaveData())
        with patch("scenes.battle.random.randint", return_value=99):
            self.assertTrue(scene._begin_attack_presentation())
            strike, = scene.attack_presentation.strikes
            self.assertFalse(strike.is_hit)
            scene.attack_presentation.elapsed_frame = strike.hit_start_frame - 1
            scene._update_attack_presentation()

        self.assertFalse(scene.monster_record_system.affinity_is_revealed(
            target.key, ResistanceType.DARK,
        ))
        self.assertEqual(scene.affinity_popups, [])

    def test_species_bonus_increases_status_effect_points(self):
        weapon = replace(self.items["GOBLIN SLAYER"], additional_effect=AdditionalEffect.POISON)
        scene = self.scene(weapon)
        monster = scene.monsters[0]
        monster.resistances = frozenset((ResistanceType.POISON, ResistanceType.DEATH))
        with patch("scenes.battle.random.randint", return_value=0):
            self.assertTrue(scene._begin_attack_presentation())
        strike, = scene.attack_presentation.strikes
        self.assertEqual(strike.additional_effects, (AdditionalEffect.POISON,))
        self.assertIsNone(strike.resisted_extra)


if __name__ == "__main__":
    unittest.main()
