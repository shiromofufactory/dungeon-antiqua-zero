from __future__ import annotations

import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from tests.game_data_fixtures import FIXTURE_DIR, load_fixture_records
from auto_battle_model import AutoAction
from auto_battle_simulation import BattleForecast
from battle_commands import BattleCommand
from battle_magic import MpDrainResult, resolve_mp_drain
from battle_timeline import TimelineEntry, TimelineOrder
from localization import Localizer
from member import FormationRow
from monster import MonsterDefinition, MonsterSpecialAction
from monster_ai import MonsterAction
from scenes.battle import BattleCharacter, BattleMonster, BattlePhase, MONSTER_BLINK_FRAME_COUNT
from spell_effect import load_spell_effects
from state import Language
from text_catalog import TextCatalog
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
        record = next(r for r in load_fixture_records("monsters.json") if r["name_en"] == "Abaddon")
        record = record | {"special": "奪", "spells": "", "is_boss": 2, "int": 1, "mmp": 10}
        self.assertTrue(MonsterDefinition.from_record(record).is_boss)
        self.actor = BattleMonster.from_record(record, is_front_row=False)
        self.actor.state.mp = 0
        self.assertTrue(self.actor.is_boss)
        self.assertEqual(self.actor.special_actions, (MonsterSpecialAction.MP_DRAIN,))
        self.scene = spell_scene(self.actor)
        scene = self.scene
        scene.spell_effects = load_spell_effects(FIXTURE_DIR / "effects" / "spells.json")
        scene.spell_effect_renderer = Mock()
        scene.texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
        scene.localizer = Localizer(Language.JAPANESE)
        scene._show_battle_popup = Mock()
        scene.action_popup_window = Mock()
        scene.battle_popup = Mock()
        scene.command_window = Mock()
        scene.target_cursor = Mock()
        scene.party_target_cursor = None
        scene._refresh_monster_name_colors = Mock()
        scene._clear_turn_state = Mock()
        scene._start_timeline_animation = Mock()
        scene.pending_item_candidate = None
        scene.pending_spell = scene.spells["FIRE1"]
        scene.active_party_index = 1
        caster = scene.party[1]
        caster.formation_row = FormationRow.BACK
        scene.action_targets_enemy = True
        scene.action_targets_all = False
        scene.selected_target_index = 0
        scene.selectable_target_indexes = (0,)
        scene._timeline_order = TimelineOrder((
            TimelineEntry(BattleCharacter(caster, 0, 0, 1), caster.effective_agility, 64),
            TimelineEntry(self.actor, self.actor.agility, 20),
        ))
        scene.timeline = scene._timeline_order.actors

    def test_rear_monster_counters_rear_caster_after_spell_cost_and_effect(self):
        actor, scene = self.actor, self.scene
        other, caster = scene.party
        actor.magic = caster.adjusted_abilities.magic
        other_mp = other.mp
        caster_hp = caster.hp
        spell_cost = scene.pending_spell.mp
        caster.mp = spell_cost + 4
        actor.state.mp = 7
        actor.state.apply_silence(2)
        timeline = scene._timeline_order
        with (
            patch("scenes.battle.random.randint", return_value=4) as roll,
            patch("scenes.battle.random.random", return_value=0.5),
            patch("scenes.battle.play_se") as sound,
        ):
            self.assertTrue(scene._confirm_action_target_selection())
            self.assertEqual(caster.mp, 4)
            self.assertIs(scene.phase, BattlePhase.ACTION_PRESENTATION)
            self.finish_presentation()
            roll.assert_called_once_with(0, 19)
            self.assertIs(scene.phase, BattlePhase.MONSTER_ACTION)
            self.assertIs(scene._timeline_order, timeline)
            scene._start_timeline_animation.assert_not_called()
            scene._show_battle_popup.assert_not_called()
            for _ in range(MONSTER_BLINK_FRAME_COUNT):
                scene._update_monster_action()
            self.assertEqual(scene._show_battle_popup.call_args.args[0], "ＭＰドレイン")
            presentation = scene.action_presentation
            effect, = presentation.spell_effects
            self.assertEqual(effect.player.definition.spell_key, "BLOOD SUCK")
            self.assertEqual(effect.player.caster_anchor, scene._spell_effect_anchor("enemy", 0))
            self.assertEqual(effect.target_index, 1)
            for _ in range(presentation.result_start_frame - 1):
                scene._update_action_presentation()
            self.assertEqual((caster.mp, actor.state.mp), (4, 7))
            scene._update_action_presentation()
            self.finish_presentation()
            self.assertEqual([call.args[0] for call in sound.call_args_list].count("spell_blood_suck"), 1)

        self.assertEqual((other.mp, caster.mp, actor.state.mp), (other_mp, 0, actor.state.max_mp))
        self.assertEqual((caster.hp, actor.state.silenced), (caster_hp, 2))
        self.assertEqual(scene.spell_damage_popups[-1].damage, 4)
        self.assertEqual([popup.amount for popup in scene.healing_popups], [3])
        scene._start_timeline_animation.assert_called_once_with()

    def finish_presentation(self):
        for _ in range(300):
            if self.scene.action_presentation is None:
                return
            self.scene._update_action_presentation()
        self.fail("Action presentation did not finish")

    def test_equal_magic_fails_at_roll_five_even_when_monster_is_faster(self):
        actor, scene = self.actor, self.scene
        caster = scene.party[1]
        actor.agility = 1000
        actor.magic = caster.adjusted_abilities.magic
        with patch("scenes.battle.random.randint", return_value=5), patch("scenes.battle.play_se"):
            self.assertTrue(scene._confirm_action_target_selection())
            self.finish_presentation()
        scene._start_timeline_animation.assert_called_once_with()

    def test_zero_mp_after_cast_skips_drain_for_intelligent_monster(self):
        scene = self.scene
        scene.party[1].mp = scene.pending_spell.mp
        with patch("scenes.battle.random.randint") as roll, patch("scenes.battle.play_se"):
            self.assertTrue(scene._confirm_action_target_selection())
            self.finish_presentation()
        roll.assert_not_called()
        scene._start_timeline_animation.assert_called_once_with()

    def test_counter_at_eighty_percent_mp_skips_roll(self):
        scene = self.scene
        caster = scene.party[1]
        caster.mp = scene.pending_spell.mp + 4
        self.actor.state.mp = 8
        with patch("scenes.battle.random.randint") as roll, patch("scenes.battle.play_se"):
            self.assertTrue(scene._confirm_action_target_selection())
            self.finish_presentation()
        roll.assert_not_called()
        self.assertEqual((caster.mp, self.actor.state.mp), (4, 8))
        scene._start_timeline_animation.assert_called_once_with()

    def test_monster_never_selects_drain_on_regular_turns(self):
        actor, scene = self.actor, self.scene
        scene.party[0].mp = 7
        for intelligence in (0, 1, 3):
            actor.intelligence = intelligence
            self.assertEqual(scene._select_monster_action(actor), MonsterAction.IDLE)

    def test_resisted_spell_can_provoke_counter(self):
        scene = self.scene
        scene.pending_spell = scene.spells["CURSE"]
        scene.party[1].mp = scene.pending_spell.mp + 4
        with patch("scenes.battle.random.randint", return_value=0), patch("scenes.battle.play_se"):
            self.assertTrue(scene._confirm_action_target_selection())
            self.assertTrue(scene.action_presentation.damage_results[0].is_miss)
            self.finish_presentation()
        self.assertIs(scene.phase, BattlePhase.MONSTER_ACTION)

    def test_damaging_spell_wakes_target_without_provoking_mp_drain(self):
        scene = self.scene
        caster = scene.party[1]
        caster.mp = scene.pending_spell.mp + 7
        self.actor.magic = caster.adjusted_abilities.magic
        self.actor.state.sleeping = 2
        before_hp = self.actor.state.hp

        with (
            patch("scenes.battle.random.randint", return_value=0) as roll,
            patch("scenes.battle.random.random", return_value=0.5),
            patch("scenes.battle.play_se"),
        ):
            self.assertTrue(scene._confirm_action_target_selection())
            self.finish_presentation()

        self.assertLess(self.actor.state.hp, before_hp)
        self.assertEqual(self.actor.state.sleeping, 0)
        self.assertEqual(caster.mp, 7)
        roll.assert_not_called()
        scene._start_timeline_animation.assert_called_once_with()

    def test_reflected_spell_does_not_provoke_counter(self):
        scene = self.scene
        self.actor.special_actions += (MonsterSpecialAction.MIRROR,)
        self.actor.state.defending = True
        with patch("scenes.battle.play_se"):
            self.assertTrue(scene._confirm_action_target_selection())
        self.assertEqual(scene.action_presentation.mp_drain_counter_indexes, ())


class MpDrainForecastTest(AutoBattleFixtures, unittest.TestCase):
    def test_counter_mp_threshold_depends_on_intelligence(self):
        spell = self.spells["FIRE1"]
        caster = replace(self.specs[0], mp=spell.mp + 7, magic=25)
        cases = (
            (0, 40, True), (3, 40, True), (7, 40, True),
            (1, 39, True), (1, 40, False), (1, 41, False),
            (2, 39, True), (2, 40, False), (2, 41, False),
            (4, 39, True), (4, 40, False), (4, 41, False),
            (5, 39, True), (5, 40, False), (5, 41, False),
        )
        for intelligence, mp, drains in cases:
            with self.subTest(intelligence=intelligence, mp=mp):
                enemy = self.enemy(
                    intelligence=intelligence, magic=25, mp=mp, max_mp=50,
                    special_actions=(MonsterSpecialAction.MP_DRAIN,),
                )
                forecast = BattleForecast(self.snapshot(caster, enemy), 0)
                forecast.roll = Mock(return_value=0.0)
                forecast.execute(0, AutoAction(BattleCommand.SPELL, (5,), spell.key))
                self.assertEqual(forecast.actors[0].mp, 0 if drains else 7)
                self.assertEqual(forecast.actors[5].mp, mp + 7 if drains else mp)

    def test_cast_drains_remaining_mp_only_from_caster_and_enemy_turn_does_not_drain(self):
        spell = self.spells["FIRE1"]
        enemy = self.enemy(
            intelligence=3, action_rotation_index=0, front=False, magic=25,
            mp=5, max_mp=30, special_actions=(MonsterSpecialAction.MP_DRAIN,),
        )
        caster = replace(self.specs[0], front=False, mp=spell.mp + 7, spell_defense=20)
        other = replace(self.specs[1], mp=7)
        forecast = BattleForecast(self.snapshot(caster, enemy, other), 0)
        forecast.roll = Mock(return_value=0.0)
        forecast.execute(0, AutoAction(BattleCommand.SPELL, (5,), spell.key))
        self.assertEqual((forecast.actors[0].mp, forecast.actors[1].mp, forecast.actors[5].mp), (0, 7, 12))
        self.assertEqual(forecast.turns[5], 0)
        self.assertEqual(forecast.actors[5].action_rotation_index, 0)
        forecast.enemy_turn(forecast.actors[5])
        self.assertEqual((forecast.actors[1].mp, forecast.actors[5].mp), (7, 12))

    def test_defeated_or_newly_asleep_enemy_does_not_counter(self):
        for key, hp in (("FIRE1", 1), ("SLEEP", 100)):
            with self.subTest(key=key):
                spell = self.spells[key]
                enemy = self.enemy(hp=hp, special_actions=(MonsterSpecialAction.MP_DRAIN,))
                caster = replace(self.specs[0], mp=spell.mp + 7, magic=30)
                forecast = BattleForecast(self.snapshot(caster, enemy), 0)
                forecast.roll = Mock(return_value=0.0)
                forecast.execute(0, AutoAction(BattleCommand.SPELL, (5,), spell.key))
                counter = forecast.actors[5]
                self.assertTrue(not counter.is_alive if key == "FIRE1" else counter.sleeping)
                self.assertEqual(forecast.actors[0].mp, 7)

    def test_damaging_spell_forecast_clears_sleep_or_confusion_without_mp_drain(self):
        spell = self.spells["FIRE1"]
        caster = replace(self.specs[0], mp=spell.mp + 7, magic=30)
        for condition in ("sleeping", "confused"):
            with self.subTest(condition=condition):
                enemy = self.enemy(
                    hp=1000, max_hp=1000, magic=30,
                    special_actions=(MonsterSpecialAction.MP_DRAIN,), **{condition: 2},
                )
                forecast = BattleForecast(self.snapshot(caster, enemy), 0)
                forecast.roll = lambda *_args: 0.0

                forecast.execute(0, AutoAction(BattleCommand.SPELL, (5,), spell.key))

                self.assertLess(forecast.actors[5].hp, 1000)
                self.assertEqual(getattr(forecast.actors[5], condition), 0)
                self.assertEqual(forecast.actors[0].mp, 7)

    def test_each_counter_uses_remaining_mp_and_equipment_activation_is_exempt(self):
        spell = self.spells["SPARK"]
        first = self.enemy(
            intelligence=1, magic=25, mp=0, max_mp=50,
            special_actions=(MonsterSpecialAction.MP_DRAIN,),
        )
        second = replace(first, number=6, key="second")
        for command in (BattleCommand.SPELL, BattleCommand.ITEM):
            with self.subTest(command=command):
                caster = replace(self.specs[0], mp=spell.mp + 7, spell_defense=0)
                forecast = BattleForecast(self.snapshot(caster, first, second), 0)
                forecast.roll = Mock(return_value=0.0)
                forecast.execute(0, AutoAction(command, (5, 6), spell.key))
                self.assertEqual(forecast.actors[6].mp, 0)
                if command is BattleCommand.SPELL:
                    self.assertEqual((forecast.actors[0].mp, forecast.actors[5].mp), (0, 7))
                else:
                    self.assertEqual((forecast.actors[0].mp, forecast.actors[5].mp), (spell.mp + 7, 0))
