from __future__ import annotations

import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from tools._bootstrap import APP_ROOT  # noqa: F401
from auto_battle_model import AutoCombatant
from auto_battle_simulation import BattleForecast
from battle_physical import resolve_intimidation_stun
from item import AdditionalEffect
from member import FormationRow, Race
from monster import MonsterBattleState, MonsterSpecialAction
from monster_ai import MonsterAction, MonsterAreaAttackCooldown, MonsterSpellAction, select_monster_action
from resistance import ResistanceType
from scenes.battle import (
    ADDITIONAL_EFFECT_MARKER_FRAME_COUNT, ADDITIONAL_EFFECT_MARKER_HEIGHT, BattleMonster, BattlePhase,
    DAMAGE_POPUP_FRAME_COUNT, MONSTER_DAMAGE_SPRITE_SOURCE_X,
)
from tests.game_data_fixtures import load_fixture_records
from tests.test_auto_battle import AutoBattleFixtures
from tests.test_battle_monster_spells import spell_scene, spellcaster


class IntimidationSceneTest(unittest.TestCase):
    def test_rotation_skips_the_candidate_roll(self):
        for intelligence in (0, 3):
            for roll in (0.499, 0.5):
                with self.subTest(intelligence=intelligence, roll=roll):
                    state = MonsterBattleState(max_hp=20)
                    state.action_rotation_index = 0
                    with (
                        patch("monster_ai.random.random", return_value=roll) as gate,
                        patch("monster_ai.random.choice", side_effect=lambda choices: choices[0]) as choose,
                    ):
                        result = select_monster_action(
                            special_actions=(MonsterSpecialAction.INTIMIDATION,),
                            is_front_row=True, can_attack=True, can_charge=False,
                            party_actual_attacks=(), monster_attack=20, can_intimidate=True,
                            intelligence=intelligence, spell_keys=("FIRE1",),
                            learned_spell_keys=("FIRE1",), rotation_state=state,
                        )
                    if intelligence == 3:
                        gate.assert_not_called()
                        choose.assert_not_called()
                        self.assertIs(result, MonsterAction.INTIMIDATION)
                        self.assertEqual(state.action_rotation_index, 1)
                    else:
                        gate.assert_called_once_with()
                        expected = MonsterAction.INTIMIDATION if roll < 0.5 else MonsterSpellAction("FIRE1")
                        self.assertEqual(result, expected)
                        choices = choose.call_args.args[0]
                        self.assertEqual(MonsterAction.INTIMIDATION in choices, roll < 0.5)

    def test_stun_rate_boundaries(self):
        for hit, rolls in ((0, 40), (100, 40), (120, 48), (300, 100)):
            self.assertEqual(
                sum(resolve_intimidation_stun(hit=hit, target_is_robot=False, roll=roll)
                    for roll in range(100)),
                rolls,
            )
        self.assertFalse(resolve_intimidation_stun(hit=300, target_is_robot=True, roll=0))

    def test_rear_caster_stuns_visible_fairy_but_not_robot_even_during_area_cooldown(self):
        record = next(r for r in load_fixture_records("monsters.json") if r["name_en"] == "Behemoth")
        actor = BattleMonster.from_record(
            record | {"special": "威", "spells": "", "hit": 100, "int": 1}, is_front_row=False,
        )
        self.assertEqual(actor.special_actions, (MonsterSpecialAction.INTIMIDATION,))
        scene = spell_scene(actor)
        scene.command_window = Mock()
        scene._show_monster_action_message = Mock()
        scene._complete_current_turn = Mock()
        scene.monster_attack_target_index = None
        scene.monster_blink_frames_remaining = 0
        scene.timeline = (actor,)
        scene._monster_area_attack_cooldown = MonsterAreaAttackCooldown(1)
        scene.action_gauge_adjustment = -3
        actor.state.silenced = 2
        fairy, robot = scene.party
        fairy.definition = replace(fairy.definition, race=Race.FAIRY)
        fairy.formation_row = FormationRow.BACK
        robot.definition = replace(robot.definition, race=Race.ROBOT)
        scene.defending_party_indexes = {0}
        hp = fairy.hp, robot.hp

        with (
            patch("monster_ai.random.random", return_value=0.0),
            patch("monster_ai.random.choice", side_effect=lambda choices: choices[0]),
            patch("scenes.battle.random.randrange", return_value=39),
            patch("scenes.battle.play_se") as sound,
        ):
            scene._update_monster_action()
            self.assertIs(scene.monster_action, MonsterAction.INTIMIDATION)
            self.assertIs(scene.phase, BattlePhase.ACTION_PRESENTATION)
            with patch.object(scene, "_draw_additional_effect_marker") as draw:
                scene._draw_additional_effect_markers()
            draw.assert_not_called()
            scene._update_action_presentation()
        self.assertEqual((fairy.stunned, robot.stunned), (True, False))
        self.assertEqual((fairy.hp, robot.hp), hp)
        self.assertEqual(scene.spell_damage_popups, [])
        self.assertEqual(scene._party_sprite_source_x(0), MONSTER_DAMAGE_SPRITE_SOURCE_X)
        self.assertFalse(scene.action_presentation.party_damage_motion_visible(1))
        self.assertEqual(scene.action_gauge_adjustment, 13)
        self.assertEqual(scene._monster_area_attack_cooldown.attacker, 1)
        scene._show_monster_action_message.assert_called_once_with("battle.monster.intimidation")
        sound.assert_called_once_with("battle_black_wind")

        with patch.object(scene, "_draw_additional_effect_marker") as draw:
            scene._draw_additional_effect_markers()
            x, y = scene._party_draw_position(0)
            draw.assert_called_once_with(AdditionalEffect.STUN, x, y - ADDITIONAL_EFFECT_MARKER_HEIGHT)
            for _ in range(ADDITIONAL_EFFECT_MARKER_FRAME_COUNT):
                scene._update_action_presentation()
            scene._draw_additional_effect_markers()
            draw.assert_called_once()
        for _ in range(DAMAGE_POPUP_FRAME_COUNT - 1 - ADDITIONAL_EFFECT_MARKER_FRAME_COUNT):
            scene._update_action_presentation()
        scene._complete_current_turn.assert_called_once()

    def test_hidden_member_is_not_rolled_or_stunned(self):
        actor = spellcaster(magic=0, spell_key="SLEEP")
        scene = spell_scene(actor)
        scene.hidden_party_indexes = {0}
        with (
            patch("scenes.battle.random.randrange", return_value=0) as roll,
            patch("scenes.battle.play_se"),
        ):
            self.assertTrue(scene._begin_monster_intimidation(actor))
            scene._update_action_presentation()
        roll.assert_called_once_with(100)
        self.assertEqual([member.stunned for member in scene.party], [False, True])
        self.assertEqual(scene.hidden_party_indexes, {0})
        scene.hidden_party_indexes.add(1)
        self.assertFalse(scene._begin_monster_intimidation(actor))

    def test_sound_and_short_wait_when_every_target_misses(self):
        actor = spellcaster(magic=0, spell_key="SLEEP")
        actor.combat_stats = replace(actor.combat_stats, hit=100)
        scene = spell_scene(actor)
        with (
            patch("scenes.battle.random.randrange", return_value=99),
            patch("scenes.battle.play_se") as sound,
        ):
            scene._begin_monster_intimidation(actor)
            scene._update_action_presentation()
        self.assertFalse(any(member.stunned for member in scene.party))
        self.assertEqual(scene.action_gauge_adjustment, 16)
        sound.assert_called_once_with("battle_black_wind")


class IntimidationForecastTest(AutoBattleFixtures, unittest.TestCase):
    def test_forecast_matches_species_immunity_and_adjusts_gauge(self):
        members = spell_scene(spellcaster(magic=0, spell_key="SLEEP")).party
        members[1].definition = replace(members[1].definition, race=Race.ROBOT)
        robot = AutoCombatant.from_member(members[1], 1, front=True, spells=())
        fairy = replace(
            self.specs[0], front=False, floating=True, defending=True,
            resistances=frozenset({ResistanceType.STUN, ResistanceType.DEATH}),
        )
        enemy = self.enemy(
            front=False, hit=100, intelligence=3, action_rotation_index=0,
            special_actions=(MonsterSpecialAction.INTIMIDATION,),
        )
        hidden = replace(self.specs[2], hidden=True)
        for intelligence, succeeds in ((3, True), (0, False)):
            with self.subTest(intelligence=intelligence):
                snapshot = self.snapshot(replace(enemy, intelligence=intelligence), fairy, robot, hidden, active=5)
                forecast = BattleForecast(snapshot, 0)
                forecast.roll = Mock(side_effect=lambda actor, target, purpose: 0.5 if purpose == 9 else 0.39)
                actor = forecast.actors[5]
                with patch.object(forecast, "advance", wraps=forecast.advance) as advance:
                    forecast.enemy_turn(actor)
                self.assertEqual(any(c.args[2] == 9 for c in forecast.roll.call_args_list), intelligence != 3)
                advance.assert_called_once_with(actor, 16 if succeeds else 0)
                self.assertEqual(forecast.actors[0].stunned, succeeds)
                self.assertFalse(forecast.actors[1].stunned)
                self.assertFalse(forecast.actors[2].stunned)
                self.assertEqual((forecast.actors[0].hp, forecast.actors[1].hp), (fairy.hp, robot.hp))
