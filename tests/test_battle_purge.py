from __future__ import annotations

import unittest
from dataclasses import replace
from unittest.mock import Mock, call, patch

from tests.game_data_fixtures import FIXTURE_DIR, load_fixture_records, load_mock_items, load_mock_skills

from auto_battle_model import AutoAction
from auto_battle_simulation import BattleForecast
from battle_commands import BattleCommand
from battle_magic import MAGIC_SHIELD_ATTRIBUTES, SpellAffinity
from member import EquipmentSlot
from monster import MonsterSpecialAction
from monster_ai import MonsterSpellAction
from resistance import ResistanceType
from scenes.battle import BattleMonster
from spell_effect import load_spell_effects
from tests.test_auto_battle import AutoBattleFixtures
from tests.test_battle_monster_spells import spell_scene


class PurgeSceneTest(unittest.TestCase):
    def setUp(self):
        record = next(
            record for record in load_fixture_records("monsters.json")
            if record["name_en"] == "ティエンルン"
        )
        self.actor = BattleMonster.from_record(record, is_front_row=True)
        self.scene = spell_scene(self.actor)
        self.scene.spell_effects = load_spell_effects(FIXTURE_DIR / "effects" / "spells.json")
        self.scene.spell_effect_renderer = Mock()
        self.scene._monster_base_position = Mock(return_value=(64, 64))
        self.scene._monster_draw_x = Mock(return_value=64)
        self.scene._complete_current_turn = Mock()
        self.scene.active_party_index = None
        self.scene.target_cursor = Mock()
        self.scene.party_target_cursor = None
        self.scene._refresh_monster_name_colors = Mock()

    def test_tianlung_only_considers_purge_with_visible_dispellable_buffs(self):
        scene, actor = self.scene, self.actor
        spell = scene.spells["PURGE"]
        self.assertIn(spell.key, actor.spell_keys)
        scene.party[0].apply_slow(4)
        self.assertEqual(scene._targetable_monster_spell_keys(actor), ())
        scene.party[1].magic_shield_charges = 3
        self.assertEqual(scene._targetable_monster_spell_keys(actor), ("PURGE",))
        self.assertEqual(scene._monster_spell_candidates["PURGE"].targets, (0, 1))
        scene.hidden_party_indexes.add(1)
        self.assertEqual(scene._targetable_monster_spell_keys(actor), ())
        basic_actor = replace(actor, intelligence=0)
        self.assertEqual(scene._targetable_monster_spell_keys(basic_actor), ("PURGE",))
        scene.hidden_party_indexes.clear()
        actor.state.silenced = 2
        self.assertEqual(scene._targetable_monster_spell_keys(actor), ())
        actor.state.silenced = 0
        actor.state.mp = spell.mp - 1
        self.assertEqual(scene._targetable_monster_spell_keys(actor), ())

    def test_purge_uses_existing_effect_and_applies_only_at_each_impact(self):
        scene, actor = self.scene, self.actor
        first, second = scene.party
        first.apply_protection()
        first.apply_haste()
        second.magic_shield_charges = 3
        second.apply_slow(4)
        second.apply_defense_down(3)
        second.apply_poison()
        second.apply_sleep(2)
        hp = tuple(member.hp for member in scene.party)
        spell = scene.spells["PURGE"]

        with patch("scenes.battle.play_se") as play_se:
            self.assertTrue(scene._begin_monster_spell(actor, spell))
            presentation = scene.action_presentation
            first_fx, second_fx = presentation.spell_effects
            self.assertIs(first_fx.player.definition, scene.spell_effects["PURGE"])
            self.assertIs(second_fx.player.definition, first_fx.player.definition)
            self.assertEqual(actor.state.mp, actor.state.max_mp - spell.mp)
            scene._show_spell_cast_message.assert_called_once_with(spell, actor_is_enemy=True)
            first_impact = presentation.target_result_frames["ally", 0]
            second_impact = presentation.target_result_frames["ally", 1]
            self.assertLess(first_impact, second_impact)
            for _ in range(first_impact - 1):
                scene._update_action_presentation()
            self.assertEqual((first.protection_level, first.speed_modifier), (1, 1))
            scene._update_action_presentation()
            self.assertEqual((first.protection_level, first.speed_modifier), (0, 0))
            self.assertTrue(second.magic_shield_charges)
            for _ in range(second_impact - first_impact):
                scene._update_action_presentation()
            self.assertEqual(play_se.call_args_list, [call("spell_purge"), call("spell_purge")])

        self.assertFalse(second.magic_shield_charges)
        self.assertEqual((second.protection_level, second.speed_modifier), (-1, -1))
        self.assertEqual((second.defense_down_turns, second.slow_turns), (3, 4))
        self.assertTrue(second.poisoned)
        self.assertEqual(second.sleeping, 2)
        self.assertEqual(tuple(member.hp for member in scene.party), hp)
        self.assertEqual(scene.spell_damage_popups, [])

    def test_reflected_purge_dispels_its_caster(self):
        scene, actor = self.scene, self.actor
        actor.state.apply_protection()
        actor.state.apply_haste()
        actor.state.magic_shield_charges = 3
        reflector, direct = scene.party
        reflector.skills = [load_mock_skills()["Reflect"]]
        reflector.apply_haste()
        direct.apply_protection()
        scene.defending_party_indexes = {0}
        with patch("scenes.battle.play_se"):
            scene._begin_monster_spell(actor, scene.spells["PURGE"])
            presentation = scene.action_presentation
            self.assertEqual(presentation.purge_targets, (("ally", 1), ("enemy", 0)))
            for _ in range(presentation.target_result_frames["enemy", 0]):
                scene._update_action_presentation()
        self.assertEqual(reflector.speed_modifier, 1)
        self.assertEqual(direct.protection_level, 0)
        self.assertEqual((actor.state.defense_modifier, actor.state.speed_modifier), (0, 0))
        self.assertFalse(actor.state.magic_shield_charges)

    def test_purge_misses_flower_crown_wearer_and_dispels_other_targets(self):
        scene, actor = self.scene, self.actor
        wearer, other = scene.party
        crown = load_mock_items()["FLOWER CROWN"]
        wearer.equipment = wearer.equipment.replaced({EquipmentSlot.HEAD: crown})
        wearer.skills = [load_mock_skills()["Reflect"]]
        scene.defending_party_indexes = {0}
        for member in scene.party:
            member.apply_protection()
            member.apply_haste()
            member.magic_shield_charges = 3
        actor.state.apply_protection()
        spell = scene.spells["PURGE"]

        with patch("scenes.battle.play_se"):
            self.assertTrue(scene._begin_monster_spell(actor, spell))
            presentation = scene.action_presentation
            self.assertEqual(len(presentation.spell_effects), 1)
            self.assertEqual(presentation.purge_targets, (("ally", 1),))
            impact = presentation.target_result_frames["ally", 1]
            for _ in range(impact):
                scene._update_action_presentation()

        self.assertEqual(
            (wearer.protection_level, wearer.speed_modifier, wearer.magic_shield_charges), (1, 1, 3),
        )
        self.assertEqual(
            (other.protection_level, other.speed_modifier, other.magic_shield_charges), (0, 0, 0),
        )
        self.assertEqual(actor.state.defense_modifier, 1)
        miss, = scene.spell_damage_popups
        x, y = scene._party_effect_position(0)
        self.assertEqual((miss.x, miss.y, miss.is_miss), (x + 6, y + 16, True))
        self.assertEqual(scene._targetable_monster_spell_keys(actor), ())

    def test_flower_crown_blocks_purge_reflected_back_at_its_caster(self):
        scene, actor = self.scene, self.actor
        wearer = scene.party[0]
        crown = load_mock_items()["FLOWER CROWN"]
        wearer.equipment = wearer.equipment.replaced({EquipmentSlot.HEAD: crown})
        wearer.apply_protection()
        actor.state.defending = True

        scene._prepare_spell_presentation(scene.spells["PURGE"], (0,), ("ally", 0))
        presentation = scene.action_presentation
        self.assertEqual(presentation.purge_targets, ())
        impact = presentation.target_result_frames["ally", 0]
        with patch("scenes.battle.play_se"):
            for _ in range(impact):
                scene._update_action_presentation()
        self.assertEqual(wearer.protection_level, 1)
        miss, = scene.spell_damage_popups
        self.assertTrue(miss.is_miss)

    def test_magic_shield_is_castable_and_purge_removes_its_spell_resistance(self):
        scene, actor = self.scene, self.actor
        member = scene.party[0]
        scene.active_party_index = 0
        scene.action_targets_enemy = False
        scene.action_targets_all = True
        scene.selectable_party_target_indexes = (0, 1)
        fire = scene.spells["FIRE1"]
        with patch("scenes.battle.play_se"), patch("scenes.battle.random.random", return_value=0.5):
            self.assertTrue(scene._begin_action_presentation(scene.spells["MAGIC SHIELD"]))
            presentation = scene.action_presentation
            for _ in range(presentation.target_result_frames["ally", 1]):
                scene._update_action_presentation()
            self.assertEqual(tuple(target.magic_shield_charges for target in scene.party), (3, 3))
            self.assertTrue(MAGIC_SHIELD_ATTRIBUTES <= member.spell_resistances)
            self.assertNotEqual(member.spell_resistances, member.resistances)
            shielded, = scene._resolve_monster_spell_damage_results(actor.magic, fire, (0,))

            scene.active_party_index = None
            scene._begin_monster_spell(actor, scene.spells["PURGE"])
            presentation = scene.action_presentation
            for _ in range(presentation.target_result_frames["ally", 0]):
                scene._update_action_presentation()
            unshielded, = scene._resolve_monster_spell_damage_results(actor.magic, fire, (0,))
        self.assertIs(shielded.affinity, SpellAffinity.RESIST)
        self.assertIs(unshielded.affinity, SpellAffinity.NORMAL)
        self.assertGreater(unshielded.damage, shielded.damage)

    def test_magic_shield_expires_at_third_impact_only_without_equipment_resistance(self):
        scene, actor = self.scene, self.actor
        first, second = scene.party
        ring = load_mock_items()["FLAME RING"]
        first.equipment = first.equipment.replaced({EquipmentSlot.ARM: ring})
        for member in scene.party:
            member.hp = member.max_hp = 999
            member.magic_shield_charges = 3
        fire = scene.spells["FIRE2"]

        with patch("scenes.battle.play_se"), patch("scenes.battle.random.random", return_value=0.5):
            for before, after in ((3, 2), (2, 1), (1, 0), (0, 0)):
                with self.subTest(remaining=before):
                    actor.state.mp = fire.mp
                    self.assertTrue(scene._begin_monster_spell(actor, fire))
                    presentation = scene.action_presentation
                    impact = presentation.target_result_frames["ally", 1]
                    self.assertEqual(
                        tuple(result.affinity for result in presentation.party_damage_results),
                        (SpellAffinity.RESIST, SpellAffinity.RESIST if before else SpellAffinity.NORMAL),
                    )
                    for _ in range(impact - 1):
                        scene._update_action_presentation()
                    self.assertEqual(second.magic_shield_charges, before)
                    scene._update_action_presentation()
                    self.assertEqual(second.magic_shield_charges, after)
                    self.assertEqual(first.magic_shield_charges, 3)
        self.assertNotIn(ResistanceType.FIRE, second.spell_resistances)
        self.assertIn(ResistanceType.FIRE, first.spell_resistances)


class PurgeForecastTest(AutoBattleFixtures, unittest.TestCase):
    def test_enemy_purge_forecast_accounts_for_flower_crown(self):
        spell = self.spells["PURGE"]
        crown = self.items["FLOWER CROWN"]
        wearer = replace(
            self.specs[0], protection=1, speed=1, magic_shield_charges=3,
            equipment=self.specs[0].equipment.replaced({EquipmentSlot.HEAD: crown}),
        )
        enemy = self.enemy(spells=(spell,), intelligence=1, mp=15, max_mp=15)
        for other_protection in (0, 1):
            with self.subTest(other_protection=other_protection):
                other = replace(self.specs[1], protection=other_protection)
                forecast = BattleForecast(self.snapshot(enemy, wearer, other, active=5), 0)

                with patch.object(forecast, "roll", return_value=0.0):
                    forecast.enemy_turn(forecast.actors[5])

                self.assertEqual(forecast.actors[5].mp, 15 - spell.mp * other_protection)
                target = forecast.actors[0]
                self.assertEqual((target.protection, target.speed, target.magic_shield_charges), (1, 1, 3))
                self.assertEqual(forecast.actors[1].protection, 0)

    def test_enemy_purge_considers_magic_shield_and_preserves_debuffs(self):
        spell = self.spells["PURGE"]
        first = replace(self.specs[0], magic_shield_charges=3, speed=-1, slow_turns=4)
        second = replace(self.specs[1], sleeping=2, protection=-1, defense_down_turns=3)
        enemy = self.enemy(spells=(spell,), intelligence=1, mp=15, max_mp=15)
        forecast = BattleForecast(self.snapshot(enemy, first, second, active=5), 0)

        with patch.object(forecast, "roll", return_value=0.0):
            forecast.enemy_turn(forecast.actors[5])
        self.assertEqual(forecast.actors[5].mp, 15 - spell.mp)
        self.assertFalse(forecast.actors[0].magic_shield_charges)
        self.assertEqual((forecast.actors[0].speed, forecast.actors[0].slow_turns), (-1, 4))
        self.assertEqual(
            (forecast.actors[1].sleeping, forecast.actors[1].protection,
             forecast.actors[1].defense_down_turns),
            (2, -1, 3),
        )

    def test_forecast_preserves_crown_wearers_buffs_when_purge_is_reflected(self):
        crown = self.items["FLOWER CROWN"]
        wearer = replace(
            self.specs[0], protection=1,
            equipment=self.specs[0].equipment.replaced({EquipmentSlot.HEAD: crown}),
        )
        enemy = self.enemy(defending=True, special_actions=(MonsterSpecialAction.MIRROR,))
        forecast = BattleForecast(self.snapshot(wearer, enemy), 0)

        forecast.cast(forecast.actors[0], AutoAction(BattleCommand.SPELL, (5,), spell_key="PURGE"))

        self.assertEqual(forecast.actors[0].protection, 1)

    def test_ally_prediction_candidates_apply_shield_and_dispel(self):
        ally = self.specs[0]
        enemy = self.enemy(protection=2)
        forecast = BattleForecast(self.snapshot(ally, enemy), 0)
        active = forecast.actors[0]
        shield = self.spells["MAGIC SHIELD"]
        purge = self.spells["PURGE"]

        shield_action, = forecast.effect_candidates(active, BattleCommand.SPELL, shield)
        forecast.cast(active, shield_action)
        self.assertEqual(active.magic_shield_charges, 3)
        self.assertEqual(forecast.effect_candidates(active, BattleCommand.SPELL, shield), ())
        purge_action, = forecast.effect_candidates(active, BattleCommand.SPELL, purge)
        forecast.cast(active, purge_action)
        self.assertEqual(forecast.actors[5].protection, 0)
        self.assertEqual(forecast.effect_candidates(active, BattleCommand.SPELL, purge), ())

    def test_forecast_copies_remaining_charges_and_consumes_a_resisted_miss(self):
        resistant = self.enemy(
            resistances=frozenset((ResistanceType.FIRE,)), magic_shield_charges=1,
        )
        snapshot = self.snapshot(self.specs[0], resistant)
        forecast = BattleForecast(snapshot, 0)
        caster, target = forecast.actors[0], forecast.actors[5]

        with patch.object(forecast, "roll", return_value=0.5):
            forecast.cast(caster, AutoAction(BattleCommand.SPELL, (5,), spell_key="FIRE1"))
            self.assertEqual(target.magic_shield_charges, 1)
            hp = target.hp
            curse = AutoAction(BattleCommand.SPELL, (5,), spell_key="CURSE")
            forecast.cast(caster, curse)
            self.assertEqual((target.hp, target.magic_shield_charges), (hp, 0))
            forecast.cast(caster, curse)

        self.assertEqual(target.hp, 1)
        self.assertEqual(resistant.magic_shield_charges, 1)


if __name__ == "__main__":
    unittest.main()
