from __future__ import annotations

import unittest
from dataclasses import replace
from unittest.mock import Mock, call, patch

from tools._bootstrap import APP_ROOT
from auto_battle_simulation import BattleForecast
from battle_magic import MpDrainResult, resolve_mp_drain
from monster import MonsterDefinition, MonsterSpecialAction
from monster_ai import MonsterAction
from resources import load_record_array
from scenes.battle import BattleMonster
from spell_effect import load_spell_effects
from tests.test_auto_battle import AutoBattleFixtures
from tests.test_battle_monster_spells import spell_scene


class MpDrainRuleTest(unittest.TestCase):
    def test_uses_neutral_damage_formula_and_caps_the_two_mp_changes(self):
        args = dict(magic=25, target_spell_defense=20, target_mp=80, caster_mp=0, caster_max_mp=100)
        self.assertEqual(resolve_mp_drain(**args, random_factor=0), MpDrainResult(40, 40))
        self.assertEqual(resolve_mp_drain(**args, random_factor=1), MpDrainResult(50, 50))
        self.assertEqual(resolve_mp_drain(
            **(args | {"target_mp": 7, "caster_mp": 98}), random_factor=0.5,
        ), MpDrainResult(7, 2))
        self.assertEqual(resolve_mp_drain(
            **(args | {"caster_mp": 100}), random_factor=0,
        ), MpDrainResult(40, 0))


class MpDrainSceneTest(unittest.TestCase):
    def setUp(self):
        record = next(r for r in load_record_array("monsters.json") if r["name_en"] == "Abaddon")
        record = record | {"special": "奪", "spells": "", "is_boss": 2, "int": 1}
        self.assertTrue(MonsterDefinition.from_record(record).is_boss)
        self.actor = BattleMonster.from_record(record, is_front_row=False)
        self.assertTrue(self.actor.is_boss)
        self.assertEqual(self.actor.special_actions, (MonsterSpecialAction.MP_DRAIN,))
        self.scene = spell_scene(self.actor)

    def test_skill_drains_the_one_target_with_mp_on_the_blood_suck_result_frame(self):
        actor, scene = self.actor, self.scene
        empty, target = scene.party
        empty.mp = 0
        starting_mp = target.mp = min(7, target.max_mp)
        self.assertGreater(starting_mp, 0)
        target.apply_sleep(2)
        hp = target.hp
        actor.state.mp = actor.state.max_mp - 2
        actor.state.apply_silence(2)
        scene.spell_effects = load_spell_effects(APP_ROOT / "effects" / "spells.json")
        scene.spell_effect_renderer = Mock()
        scene._show_monster_action_message = Mock()
        scene._complete_current_turn = Mock()
        scene.command_window = Mock()
        scene.timeline = (actor,)
        scene.monster_attack_target_index = None
        scene.monster_blink_frames_remaining = 0

        with (
            patch("scenes.battle.random.choice", side_effect=lambda options: options[0]) as choose,
            patch("scenes.battle.random.random", return_value=0.5),
            patch("scenes.battle.play_se") as sound,
        ):
            scene._update_monster_action()
            self.assertEqual(choose.call_args_list, [call([MonsterAction.MP_DRAIN, MonsterAction.IDLE]), call((1,))])
            scene._show_monster_action_message.assert_called_once_with("battle.monster.mp_drain")
            presentation = scene.action_presentation
            effect, = presentation.spell_effects
            self.assertEqual(effect.player.definition.spell_key, "BLOOD SUCK")
            self.assertEqual(effect.player.caster_anchor, scene._spell_effect_anchor("enemy", 0))
            self.assertEqual(effect.target_index, 1)
            for _ in range(presentation.result_start_frame - 1):
                scene._update_action_presentation()
            self.assertEqual((target.mp, actor.state.mp), (starting_mp, actor.state.max_mp - 2))
            scene._update_action_presentation()
            while scene.action_presentation is not None:
                scene._update_action_presentation()
            sound.assert_called_once_with("spell_blood_suck")

        self.assertEqual((empty.mp, target.mp, actor.state.mp), (0, 0, actor.state.max_mp))
        self.assertEqual((target.hp, target.sleeping), (hp, 2))
        self.assertEqual([popup.damage for popup in scene.spell_damage_popups], [starting_mp])
        self.assertEqual([popup.amount for popup in scene.healing_popups], [2])
        scene._complete_current_turn.assert_called_once_with()

    def test_zero_mp_is_only_allowed_for_basic_ai_and_hidden_targets_are_excluded(self):
        actor, scene = self.actor, self.scene
        scene.party[0].mp = 0
        self.assertGreater(scene.party[1].mp, 0)
        scene.hidden_party_indexes.add(1)
        self.assertEqual(scene._select_monster_action(actor), MonsterAction.IDLE)
        self.assertFalse(scene._begin_monster_mp_drain(actor))
        actor.intelligence = 0
        self.assertEqual(scene._monster_mp_drain_target_indexes(actor), (0,))


class MpDrainForecastTest(AutoBattleFixtures, unittest.TestCase):
    def test_rotation_drains_only_the_visible_target_with_mp_and_skips_empty_targets(self):
        enemy = self.enemy(
            intelligence=3, action_rotation_index=0, front=False, magic=25,
            mp=5, max_mp=30, special_actions=(MonsterSpecialAction.MP_DRAIN,),
        )
        hidden = replace(self.specs[0], mp=12, hidden=True)
        empty = replace(self.specs[1], mp=0)
        for mp in (0, 7):
            with self.subTest(mp=mp):
                target = replace(self.specs[2], mp=mp, spell_defense=20)
                forecast = BattleForecast(self.snapshot(enemy, hidden, empty, target, active=5), 0)
                actor = forecast.actors[5]
                forecast.roll = Mock(return_value=0.0)
                forecast.enemy_turn(actor)
                self.assertEqual((forecast.actors[0].mp, forecast.actors[1].mp, forecast.actors[2].mp), (12, 0, 0))
                self.assertEqual(actor.mp, 5 + mp)
                self.assertEqual(actor.action_rotation_index, int(mp > 0))
