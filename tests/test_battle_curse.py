from __future__ import annotations

import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from tests.game_data_fixtures import FIXTURE_DIR, load_mock_spells
from auto_battle_model import AutoAction
from auto_battle_simulation import BattleForecast
from battle_commands import BattleCommand
from battle_magic import SpellAffinity, SpellDamageResult, resolve_attack_spell
from event_flags import PARTY_MAGIC_BOOSTED
from monster import MonsterBattleState
from resistance import ResistanceType
from scenes.battle import BattlePhase
from spell_effect import load_spell_effects
from state import SaveData
from tests.test_auto_battle import AutoBattleFixtures
from tests.test_battle_monster_spells import spell_scene, spellcaster


class CurseRuleTest(unittest.TestCase):
    def test_curse_uses_current_hp_and_can_be_blocked_by_dark_resistance(self):
        spell = load_mock_spells()["CURSE"]
        forbidden_roll = Mock(side_effect=AssertionError("CURSE is deterministic"))
        for hp, resistant, boosted, expected in (
            (301, False, False, SpellDamageResult(300)),
            (301, False, True, SpellDamageResult(300)),
            (2, False, True, SpellDamageResult(1)),
            (1, False, True, SpellDamageResult(1)),
            (1, True, True, SpellDamageResult(0, SpellAffinity.RESIST, is_miss=True)),
        ):
            with self.subTest(hp=hp, resistant=resistant, boosted=boosted):
                dark = frozenset({ResistanceType.DARK})
                self.assertEqual(resolve_attack_spell(
                    spell, spell_modifier=0, target_hp=hp, target_spell_defense=100,
                    target_weaknesses=dark,
                    target_resistances=dark if resistant else frozenset(),
                    roll_damage=forbidden_roll, roll_status=forbidden_roll,
                    boosted=boosted,
                ), expected)


class CurseSceneTest(unittest.TestCase):
    def test_monster_curse_uses_existing_effect_and_applies_damage_at_impact(self):
        for hp, shielded, expected_hp in ((20, False, 1), (1, False, 0), (20, True, 20)):
            with self.subTest(hp=hp, shielded=shielded):
                actor = spellcaster(magic=1, spell_key="CURSE")
                scene = spell_scene(actor)
                scene.spell_effects = load_spell_effects(FIXTURE_DIR / "effects" / "spells.json")
                scene.spell_effect_renderer = Mock()
                target = scene.party[0]
                target.hp = hp
                target.magic_shield_charges = 3 if shielded else 0
                with (
                    patch("scenes.battle.random.choice", return_value=0),
                    patch("scenes.battle.play_se") as sound,
                ):
                    self.assertTrue(scene._begin_monster_spell(actor, scene.spells["CURSE"]))
                    presentation = scene.action_presentation
                    result, = presentation.party_damage_results
                    self.assertEqual(result.is_miss, shielded)
                    self.assertEqual(target.hp, hp)
                    for _ in range(max(1, presentation.result_start_frame)):
                        scene._update_action_presentation()
                    self.assertEqual(target.hp, expected_hp)
                    if shielded:
                        self.assertEqual(result.affinity, SpellAffinity.RESIST)
                        sound.assert_not_called()
                    else:
                        effect, = presentation.spell_effects
                        self.assertEqual(effect.player.definition.spell_key, "CURSE")
                        sound.assert_called_once_with("spell_curse")

    def test_member_curse_leaves_one_hp_with_magic_boost_and_dark_weakness(self):
        target = spellcaster(magic=1, spell_key="CURSE")
        target.weaknesses = frozenset({ResistanceType.DARK})
        target.state = MonsterBattleState(max_hp=301, max_mp=12)
        scene = spell_scene(target)
        scene.save_data = SaveData(event_flags={PARTY_MAGIC_BOOSTED})
        scene.phase = BattlePhase.ACTION_TARGET
        scene.active_party_index = 0
        scene.action_targets_enemy = True
        scene.action_targets_all = False
        scene.selected_target_index = 0
        scene.selectable_target_indexes = (0,)
        scene.pending_spell = scene.spells["CURSE"]
        scene.monster_record_system = Mock()
        scene.target_cursor = Mock()
        scene.party_target_cursor = None
        scene._refresh_monster_name_colors = Mock()
        self.assertEqual(scene._target_affinities(0), ())
        self.assertTrue(scene._begin_action_presentation(scene.pending_spell))
        presentation = scene.action_presentation
        presentation.elapsed_frame = presentation.result_start_frame
        scene._apply_action_results(presentation)
        popup, = scene.spell_damage_popups
        self.assertEqual(popup.damage, 300)
        self.assertEqual(target.state.hp, 1)

    def test_reflection_at_one_hp_can_defeat_the_monster_caster(self):
        actor = spellcaster(magic=1, spell_key="CURSE")
        actor.state.hp = 1
        scene = spell_scene(actor)
        scene._reflects_spell = Mock(return_value=True)
        hp = scene.party[0].hp
        with patch("scenes.battle.random.choice", return_value=0):
            self.assertTrue(scene._begin_monster_spell(actor, scene.spells["CURSE"]))
        presentation = scene.action_presentation
        presentation.elapsed_frame = presentation.result_start_frame
        scene._apply_action_results(presentation)
        self.assertFalse(actor.is_alive)
        self.assertEqual(scene.party[0].hp, hp)


class CurseForecastTest(AutoBattleFixtures, unittest.TestCase):
    def test_forecast_member_curse_ignores_magic_boost_and_excludes_known_resistance(self):
        spell = self.spells["CURSE"]
        member = self.specs[0]
        healthy = self.enemy()
        one_hp = self.enemy(6, hp=1)
        resistant = self.enemy(7, resistances=frozenset({ResistanceType.DARK}))
        snapshot = self.snapshot(member, healthy, one_hp, resistant)
        forecast = BattleForecast(replace(snapshot, party_magic_boosted=True), 0)
        caster = forecast.actors[0]
        actions = forecast.effect_candidates(caster, BattleCommand.SPELL, spell)
        self.assertEqual([action.targets for action in actions], [(5,), (6,)])
        for action in actions:
            forecast.cast(caster, action)
        self.assertEqual((forecast.actors[5].hp, forecast.actors[6].hp), (1, 0))
        forecast.cast(caster, AutoAction(BattleCommand.SPELL, (7,), spell.key))
        self.assertEqual(forecast.actors[7].hp, resistant.hp)

    def test_forecast_enemy_curse_can_defeat_a_member_at_one_hp(self):
        caster = self.enemy(
            front=False, intelligence=1, spells=(self.spells["CURSE"],), mp=12, max_mp=12,
        )
        member = replace(self.specs[0], hp=1, resistances=frozenset())
        forecast = BattleForecast(self.snapshot(caster, member, active=5), 0)
        forecast.roll = Mock(return_value=0.0)
        forecast.enemy_turn(forecast.actors[5])
        self.assertEqual(forecast.actors[0].hp, 0)
