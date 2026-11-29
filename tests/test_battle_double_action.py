from __future__ import annotations

import unittest
from dataclasses import replace
from unittest.mock import Mock, call, patch

from tests.test_auto_battle import AutoBattleFixtures
from tests.test_battle_monster_spells import spell_scene
from tools.screen_mocks._fixtures import load_mock_items

from auto_battle_simulation import BattleForecast
from battle_physical import PhysicalAttackResult
from battle_timeline import TimelineEntry, TimelineOrder
from member import EquipmentSlot
from monster import MonsterSpecialAction
from monster_ai import MonsterAction, MonsterSpellAction
from resources import load_record_array
from scenes.battle import (
    MONSTER_BLINK_FRAME_COUNT,
    NORMAL_ATTACK_MISS_FRAME_COUNT,
    BattleMonster,
    BattlePhase,
)


class MonsterDoubleActionSceneTest(unittest.TestCase):
    def battle(self):
        record = next(
            record for record in load_record_array("monsters.json") if record["name_en"] == "Abaddon"
        )
        actor = BattleMonster.from_record(record, is_front_row=True)
        self.assertIn(MonsterSpecialAction.DOUBLE_ACTION, actor.special_actions)
        self.assertNotIn(MonsterSpecialAction.DOUBLE_ATTACK, actor.special_actions)
        scene = spell_scene(actor)
        scene.command_window = Mock()
        scene.command_cursor = Mock()
        scene.defending_party_indexes = set()
        scene._refresh_party_text_colors = Mock()
        scene._clear_turn_state = Mock()
        scene._apply_turn_start_hp_change = Mock(return_value=False)
        scene.progression = Mock()
        scene._timeline_order = TimelineOrder((
            TimelineEntry(actor, 32, 64),
            TimelineEntry(scene.party_visuals[0], 15, 60),
            TimelineEntry(scene.party_visuals[1], 10, 40),
        ))
        scene.timeline = scene._timeline_order.actors
        return scene, actor

    def test_abaddon_reselects_after_first_spell_and_advances_timeline_once(self):
        scene, actor = self.battle()
        actor.spell_keys = ("CURSE", "SLEEP")
        ring = load_mock_items()["MIRACLE RING"]
        for member in scene.party:
            member.equipment = member.equipment.replaced({EquipmentSlot.ARM: ring})
        actor.state.apply_slow(4)
        initial_mp = actor.state.mp
        original_order = scene._timeline_order
        scene._activate_timeline_head()

        def choose(values):
            for key in ("CURSE", "SLEEP"):
                if MonsterSpellAction(key) in values:
                    return MonsterSpellAction(key)
            return values[0]

        with patch("scenes.battle.random.choice", side_effect=choose):
            for _ in range(MONSTER_BLINK_FRAME_COUNT):
                scene._update_monster_action()
            self.assertEqual(scene.monster_action, MonsterSpellAction("CURSE"))
            self.assertTrue(scene.action_presentation.party_damage_results[0].is_miss)
            self.finish_presentation(scene)

            self.assertIs(scene.phase, BattlePhase.MONSTER_ACTION)
            self.assertIs(scene._timeline_order, original_order)
            self.assertEqual(actor.state.slow_turns, 4)
            self.assertEqual(scene.monster_blink_frames_remaining, MONSTER_BLINK_FRAME_COUNT)
            for _ in range(MONSTER_BLINK_FRAME_COUNT):
                scene._update_monster_action()
            self.assertEqual(scene.monster_action, MonsterSpellAction("SLEEP"))
            self.finish_presentation(scene)

        self.assertIs(scene.phase, BattlePhase.TIMELINE)
        self.assertEqual(actor.state.slow_turns, 3)
        self.assertEqual(actor.state.mp, initial_mp - scene.spells["CURSE"].mp - scene.spells["SLEEP"].mp)
        scene._apply_turn_start_hp_change.assert_called_once_with(actor)
        self.assertEqual(scene.progression.record_enemy_action.call_args_list, [call(0), call(0)])
        self.assertIn("CURSE", scene._targetable_monster_spell_keys(actor))

    def test_second_action_waits_for_party_counter_and_stops_if_stunned(self):
        scene, actor = self.battle()
        actor.spell_keys = ()
        actor.special_actions = (MonsterSpecialAction.DOUBLE_ACTION,)
        scene._resolve_monster_attack = Mock(
            return_value=(0, PhysicalAttackResult(False, 0, 0, 0)),
        )

        def start_counter():
            scene.phase = BattlePhase.ATTACK_PRESENTATION
            return True

        scene._begin_pending_party_counter = Mock(side_effect=start_counter)
        actor.state.silenced = 1
        scene._activate_timeline_head()
        for _ in range(MONSTER_BLINK_FRAME_COUNT + NORMAL_ATTACK_MISS_FRAME_COUNT):
            scene._update_monster_action()

        self.assertIs(scene.phase, BattlePhase.ATTACK_PRESENTATION)
        self.assertEqual(actor.state.silenced, 1)
        actor.state.apply_stun()
        scene._complete_current_turn()

        self.assertIs(scene.phase, BattlePhase.TIMELINE)
        self.assertEqual(actor.state.silenced, 0)
        self.assertEqual(scene._resolve_monster_attack.call_count, 1)
        scene._begin_pending_party_counter.assert_called_once_with()

    def finish_presentation(self, scene):
        for _ in range(120):
            if scene.phase is not BattlePhase.ACTION_PRESENTATION:
                break
            scene._update_action_presentation()
        self.assertIsNot(scene.phase, BattlePhase.ACTION_PRESENTATION)


class MonsterDoubleActionForecastTest(AutoBattleFixtures, unittest.TestCase):
    def test_freeze_cannot_repeat_but_another_area_attack_can_follow(self):
        freeze = self.spells["FREEZE2"]
        enemy = self.enemy(
            intelligence=4, spells=(freeze,), mp=25, max_mp=25,
            special_actions=(MonsterSpecialAction.DOUBLE_ACTION, MonsterSpecialAction.FIRE_BREATH),
        )
        forecast = BattleForecast(self.snapshot(enemy, self.specs[0], active=5), 0)
        forecast.roll = Mock(side_effect=lambda actor, target, purpose: 0.99 if (
            forecast._enemy_action_index and target == purpose == 0
        ) else 0.0)
        actor = forecast.actors[5]
        forecast.step({})

        self.assertEqual(actor.mp, enemy.mp - freeze.mp)
        self.assertEqual(forecast.turns[5], 1)
        self.assertEqual(forecast.monster_area_attack_cooldown.attacker, 5)
        self.assertIn((5, 0, 1, MonsterAction.FIRE_BREATH), forecast.breath_hp)

    def test_silence_lasts_for_both_actions_and_ticks_once(self):
        enemy = self.enemy(
            intelligence=4, spells=(self.spells["CURSE"],), mp=20, max_mp=20, silenced=1,
            special_actions=(MonsterSpecialAction.DOUBLE_ACTION,),
        )
        forecast = BattleForecast(self.snapshot(enemy, self.specs[0], active=5), 0)
        forecast.roll = Mock(return_value=0.0)
        forecast.enemy_attack = Mock(return_value=None)
        forecast.step({})

        self.assertEqual(forecast.enemy_attack.call_count, 2)
        self.assertEqual(forecast.actors[5].silenced, 0)
        self.assertEqual(forecast.actors[5].mp, enemy.mp)
        self.assertEqual(forecast.turns[5], 1)

    def test_lethal_first_action_ends_turn_without_attacking_again(self):
        curse = self.spells["CURSE"]
        enemy = self.enemy(
            intelligence=4, spells=(curse,), mp=20, max_mp=20,
            special_actions=(MonsterSpecialAction.DOUBLE_ACTION,),
        )
        target = replace(self.specs[0], hp=1, resistances=frozenset())
        forecast = BattleForecast(self.snapshot(enemy, target, active=5), 0)
        forecast.roll = Mock(return_value=0.0)
        forecast.enemy_attack = Mock()
        forecast.step({})

        self.assertTrue(forecast.party_defeated)
        self.assertEqual(forecast.actors[5].mp, enemy.mp - curse.mp)
        forecast.enemy_attack.assert_not_called()
