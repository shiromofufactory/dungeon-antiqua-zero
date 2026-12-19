from __future__ import annotations

import unittest
from dataclasses import replace
from unittest.mock import Mock, PropertyMock, patch

from tests.game_data_fixtures import FIXTURE_DIR, load_mock_spells
from auto_battle_simulation import BattleForecast
from battle_magic import SpellAffinity, SpellDamageResult, resolve_attack_spell, resolve_spell_damage
from member import Member
from resistance import ResistanceType
from scenes.battle import CRITICAL_FLASH_FRAME_COUNT, CRITICAL_MARKER_FRAME_COUNT, CRITICAL_MARKER_WIDTH
from spell_effect import load_spell_effects
from state import Settings
from tests.test_auto_battle import AutoBattleFixtures
from tests.test_battle_monster_spells import spell_scene, spellcaster


class DistortionRuleTest(unittest.TestCase):
    def test_decay_scales_instant_death_chance_and_fallback_damage_separately(self):
        spell = load_mock_spells()["DISTORTION"]
        for roll, expected in (
            (8, SpellDamageResult(800, instant_death=True)),
            (9, SpellDamageResult(216)),
        ):
            with self.subTest(roll=roll):
                self.assertEqual(resolve_attack_spell(
                    spell, spell_modifier=12, target_hp=800, target_spell_defense=0,
                    target_weaknesses=frozenset(), target_resistances=frozenset(),
                    roll_damage=lambda: 0.0, roll_status=lambda: roll, power_permille=750,
                ), expected)

    def test_instant_death_uses_status_formula_then_falls_back_to_damage(self):
        spell = load_mock_spells()["DISTORTION"]
        death = frozenset({ResistanceType.DEATH})
        for status_roll, weaknesses, resistances, expected, rolls_damage in (
            (11, frozenset(), frozenset(), SpellDamageResult(800, instant_death=True), False),
            (12, frozenset(), frozenset(), SpellDamageResult(288), True),
            (19, death, frozenset(), SpellDamageResult(800, SpellAffinity.WEAK, instant_death=True), False),
            (0, death, death, SpellDamageResult(96, SpellAffinity.RESIST), True),
        ):
            with self.subTest(roll=status_roll, weaknesses=weaknesses, resistances=resistances):
                roll_damage = Mock(return_value=0.0)
                roll_status = Mock(return_value=status_roll)
                self.assertEqual(resolve_attack_spell(
                    spell, spell_modifier=12, target_hp=800, target_spell_defense=0,
                    target_weaknesses=weaknesses, target_resistances=resistances,
                    roll_damage=roll_damage, roll_status=roll_status,
                ), expected)
                self.assertEqual(roll_damage.call_count, int(rolls_damage))
                self.assertEqual(roll_status.call_count, int(not resistances))


class DistortionSceneTest(unittest.TestCase):
    def test_enemy_spell_applies_a_lethal_hit_or_ordinary_damage_at_impact(self):
        for status_roll, resists_death in ((0, False), (19, False), (0, True)):
            with self.subTest(roll=status_roll, resists_death=resists_death):
                actor = spellcaster(magic=1, spell_key="DISTORTION")
                scene = spell_scene(actor)
                scene.spell_effects = load_spell_effects(FIXTURE_DIR / "effects" / "spells.json")
                scene.spell_effect_renderer = Mock()
                target = scene.party[0]
                spell = scene.spells["DISTORTION"]
                hp = target.hp
                resistances = frozenset({ResistanceType.DEATH}) if resists_death else frozenset()
                expected_damage = resolve_spell_damage(
                    intensity=spell.intensity, spell_modifier=actor.magic,
                    target_spell_defense=target.battle_stats.spell_resistance,
                    attribute=spell.attribute, target_weaknesses=frozenset(),
                    target_resistances=resistances, random_factor=0.0,
                ).damage
                instant_death = status_roll == 0 and not resists_death
                with (
                    patch.object(Member, "resistances", new_callable=PropertyMock, return_value=resistances),
                    patch("scenes.battle.random.choice", return_value=0),
                    patch("scenes.battle.random.randint", return_value=status_roll),
                    patch("scenes.battle.random.random", return_value=0.0),
                    patch("scenes.battle.play_se"),
                ):
                    self.assertTrue(scene._begin_monster_spell(actor, spell))
                    presentation = scene.action_presentation
                    self.assertEqual(hp, target.hp)
                    for _ in range(presentation.result_start_frame - 1):
                        scene._update_action_presentation()
                    self.assertFalse(scene._critical_flash_visible())
                    scene._update_action_presentation()
                    self.assertEqual(target.hp, 0 if instant_death else hp - expected_damage)
                    self.assertEqual(scene._critical_flash_visible(), instant_death)
                    scene.settings = Settings(screen_flash_enabled=False)
                    self.assertFalse(scene._critical_flash_visible())
                    with patch.object(scene, "_draw_critical_marker") as draw:
                        scene._draw_critical_markers()
                    if instant_death:
                        draw.assert_called_once_with(*scene._party_draw_position(0))
                    else:
                        draw.assert_not_called()

    def test_lethal_fallback_damage_has_no_flash_or_smash(self):
        actor = spellcaster(magic=1, spell_key="DISTORTION")
        scene = spell_scene(actor)
        scene.party[0].hp = 1
        with (
            patch("scenes.battle.random.choice", return_value=0),
            patch("scenes.battle.random.randint", return_value=19),
            patch("scenes.battle.random.random", return_value=0.0),
        ):
            self.assertTrue(scene._begin_monster_spell(actor, scene.spells["DISTORTION"]))
            scene._apply_action_results(scene.action_presentation)
        self.assertEqual(scene.party[0].hp, 0)
        self.assertFalse(scene._critical_flash_visible())
        scene.settings = Settings(screen_flash_enabled=False)
        with patch.object(scene, "_draw_critical_marker") as draw:
            scene._draw_critical_markers()
        draw.assert_not_called()

    def test_reflected_instant_death_uses_critical_timing_at_the_actual_recipient(self):
        actor = spellcaster(magic=1, spell_key="DISTORTION")
        actor.weaknesses = frozenset({ResistanceType.DEATH})
        scene = spell_scene(actor)
        scene._reflects_spell = Mock(return_value=True)
        hp = scene.party[0].hp
        with (
            patch("scenes.battle.random.choice", return_value=0),
            patch("scenes.battle.random.randint", return_value=0),
            patch("scenes.battle.random.random", side_effect=AssertionError("instant death succeeded")),
        ):
            self.assertTrue(scene._begin_monster_spell(actor, scene.spells["DISTORTION"]))
            presentation = scene.action_presentation
            presentation.elapsed_frame = presentation.result_start_frame
            scene._apply_action_results(presentation)
        self.assertFalse(actor.is_alive)
        self.assertEqual(scene.party[0].hp, hp)
        for _ in range(CRITICAL_FLASH_FRAME_COUNT):
            self.assertTrue(scene._critical_flash_visible())
            scene._update_spell_damage_popups()
        self.assertFalse(scene._critical_flash_visible())

        scene.settings = Settings(screen_flash_enabled=False)
        _, y = scene._monster_base_position(0)
        x = scene._monster_draw_x(0) + actor.width // 2 - CRITICAL_MARKER_WIDTH // 2
        with patch.object(scene, "_draw_critical_marker") as draw, patch("scenes.battle.pyxel.blt") as blt:
            scene._draw_critical_markers()
            draw.assert_called_once_with(x, y + 20)
            scene._draw_affinity_popups()
            blt.assert_not_called()
            for _ in range(CRITICAL_MARKER_FRAME_COUNT - CRITICAL_FLASH_FRAME_COUNT):
                scene._update_spell_damage_popups()
            scene._draw_critical_markers()
            draw.assert_called_once()


class DistortionForecastTest(AutoBattleFixtures, unittest.TestCase):
    def test_forecast_applies_instant_death_or_fallback_for_both_sides(self):
        spell = self.spells["DISTORTION"]
        caster = self.enemy(front=False, intelligence=1, magic=1, spells=(spell,), mp=12, max_mp=12)
        member = replace(self.specs[0], hp=250, max_hp=250, spell_defense=10, magic=1, resistances=frozenset())
        for roll, instant_death in ((0.0, True), (0.95, False)):
            with self.subTest(roll=roll):
                forecast = BattleForecast(self.snapshot(caster, member, active=5), 0)
                forecast.roll = Mock(side_effect=lambda actor, target, purpose: roll if purpose == 10 else 0.0)
                forecast.enemy_turn(forecast.actors[5])
                hp = forecast.actors[0].hp
                self.assertTrue(hp == 0 if instant_death else 0 < hp < member.hp)

                target = self.enemy(hp=250, max_hp=250, spell_defense=10)
                forecast = BattleForecast(self.snapshot(member, target), 0)
                forecast.roll = Mock(side_effect=lambda actor, target, purpose: roll if purpose == 10 else 0.0)
                forecast.cast(forecast.actors[0], Mock(spell_key=spell.key, targets=(5,)))
                hp = forecast.actors[5].hp
                self.assertTrue(hp == 0 if instant_death else 0 < hp < target.hp)
