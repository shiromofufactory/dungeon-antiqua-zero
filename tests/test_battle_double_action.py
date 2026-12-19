from __future__ import annotations

import unittest
from dataclasses import replace
from unittest.mock import Mock, call, patch

from tests.test_auto_battle import AutoBattleFixtures
from tests.test_battle_monster_spells import spell_scene
from tests.game_data_fixtures import load_mock_items, load_fixture_records

from auto_battle_simulation import BattleForecast
from battle_physical import PhysicalAttackResult
from battle_timeline import TimelineEntry, TimelineOrder
from member import EquipmentSlot, Member
from monster import MonsterSpecialAction
from monster_ai import MonsterAction, MonsterAreaAttackCooldown, MonsterSpellAction
from resistance import ResistanceType
from scenes.battle import (
    MONSTER_BLINK_FRAME_COUNT,
    MONSTER_DAMAGE_FRAME_COUNT,
    BattleMonster,
    BattlePhase,
)


class MonsterDoubleActionSceneTest(unittest.TestCase):
    def battle(self):
        record = next(
            record for record in load_fixture_records("monsters.json") if record["name_en"] == "Abaddon"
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

    def test_counter_stance_follows_all_normal_strikes_in_one_turn(self):
        stance = MonsterSpecialAction.COUNTER_STANCE
        for traits, strikes in (
            ((stance,), 1), ((stance, MonsterSpecialAction.DOUBLE_ATTACK), 2),
            ((stance, MonsterSpecialAction.DOUBLE_ACTION), 1),
        ):
            with self.subTest(traits=traits), patch("scenes.battle.play_se"):
                scene, actor = self.battle()
                actor.special_actions = traits
                actor.state.apply_slow(3)
                actor.state.silenced = 2
                scene._show_monster_action_message = Mock()
                scene._resolve_monster_attack = Mock(
                    return_value=(0, PhysicalAttackResult(True, 1, 100, 100)),
                )
                hp = scene.party[0].hp
                original_order = scene._timeline_order
                scene._activate_timeline_head()
                for _ in range(MONSTER_BLINK_FRAME_COUNT):
                    scene._update_monster_action()
                self.assertIs(scene.monster_action, MonsterAction.ATTACK)
                for _ in range(2 * MONSTER_DAMAGE_FRAME_COUNT):
                    scene._update_monster_action()
                    if scene.monster_blink_frames_remaining:
                        break
                self.assertEqual(scene.monster_blink_frames_remaining, MONSTER_BLINK_FRAME_COUNT)
                self.assertEqual(scene.party[0].hp, hp - strikes)
                self.assertFalse(actor.state.is_defending)
                self.assertEqual(actor.state.silenced, 2)
                scene._show_monster_action_message.assert_not_called()
                for _ in range(MONSTER_BLINK_FRAME_COUNT):
                    scene._update_monster_action()
                self.assertIs(scene._timeline_order, original_order)
                self.assertIs(scene.monster_action, MonsterAction.COUNTER_STANCE)
                self.assertTrue(actor.state.counter_stance)
                self.assertTrue(actor.state.is_defending)
                scene._show_monster_action_message.assert_called_once_with("battle.monster.counter_stance")
                self.finish_presentation(scene)
                self.assertIs(scene.phase, BattlePhase.TIMELINE)
                self.assertEqual(actor.state.silenced, 1)
                self.assertEqual(actor.state.slow_turns, 2)
                scene._apply_turn_start_hp_change.assert_called_once_with(actor)
                self.assertEqual(scene.progression.record_enemy_action.call_count, 2)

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
        for trait in (MonsterSpecialAction.DOUBLE_ACTION, MonsterSpecialAction.COUNTER_STANCE):
            with self.subTest(trait=trait):
                self.check_interrupted_followup(trait)

    def check_interrupted_followup(self, trait):
        scene, actor = self.battle()
        actor.spell_keys = ()
        actor.special_actions = (trait,)
        scene._resolve_monster_attack = Mock(
            return_value=(0, PhysicalAttackResult(False, 0, 0, 0)),
        )

        def start_counter():
            scene.phase = BattlePhase.ATTACK_PRESENTATION
            return True

        scene._begin_pending_party_counter = Mock(side_effect=start_counter)
        actor.state.silenced = 1
        scene._activate_timeline_head()
        for _ in range(MONSTER_BLINK_FRAME_COUNT + MONSTER_DAMAGE_FRAME_COUNT):
            scene._update_monster_action()

        self.assertIs(scene.phase, BattlePhase.ATTACK_PRESENTATION)
        self.assertEqual(actor.state.silenced, 1)
        self.assertFalse(actor.state.is_defending)
        actor.state.apply_stun()
        scene._complete_current_turn()

        self.assertIs(scene.phase, BattlePhase.TIMELINE)
        self.assertFalse(actor.state.counter_stance)
        self.assertEqual(actor.state.silenced, 0)
        self.assertEqual(scene._resolve_monster_attack.call_count, 1)
        scene._begin_pending_party_counter.assert_called_once_with()

    def test_int_five_first_action_draws_usable_spells_and_filters_death_resistance(self):
        scene, actor = self.battle()
        actor.intelligence = 5
        actor.spell_keys = ("REVIVE2", "CURSE", "PUNISH", "DISTORTION", "PURGE")
        scene.party[0].protection_level = 1
        scene.party[1].sleeping = 2
        resistant = scene.party[0]

        def resistances(member):
            return frozenset({ResistanceType.DEATH}) if member is resistant else frozenset()

        with patch.object(Member, "resistances", property(resistances)):
            distortion = MonsterSpellAction("DISTORTION")
            with patch("scenes.battle.random.choice", return_value=distortion) as choose:
                self.assertEqual(scene._select_monster_action(actor), distortion)
            choose.assert_called_once_with([
                MonsterSpellAction("PUNISH"), distortion, MonsterSpellAction("PURGE"),
            ])
            self.assertEqual(scene._monster_spell_candidates["DISTORTION"].targets, (1,))
            self.assertTrue(scene._begin_monster_spell(actor, scene.spells["DISTORTION"]))
            self.assertEqual(scene.action_presentation.party_damage_results[0].target_index, 1)

            actor.spell_keys = ("REVIVE2", "CURSE", "DISTORTION")
            scene.hidden_party_indexes = {1}
            self.assertEqual(scene._select_monster_action(actor), MonsterAction.ATTACK)
        actor.spell_keys = ("PUNISH", "PURGE")
        actor.state.mp = 0
        self.assertEqual(scene._select_monster_action(actor), MonsterAction.ATTACK)

    def test_int_five_followup_uses_current_hp_then_defends_without_mirror(self):
        scene, actor = self.battle()
        actor.intelligence = 5
        actor.spell_keys = ("PURGE", "CURSE")
        actor.special_actions = (
            MonsterSpecialAction.DOUBLE_ACTION, MonsterSpecialAction.POISON_BREATH,
        )
        original_order = scene._timeline_order
        scene.party[0].protection_level = 1
        scene._activate_timeline_head()
        for _ in range(MONSTER_BLINK_FRAME_COUNT):
            scene._update_monster_action()
        self.assertEqual(scene.monster_action, MonsterSpellAction("PURGE"))
        self.finish_presentation(scene)
        self.assertIs(scene._timeline_order, original_order)

        scene._monster_area_attack_cooldown = MonsterAreaAttackCooldown(1)
        hp = scene.party[0].max_hp // 4
        with patch.object(Member, "resistances", property(lambda _: frozenset({ResistanceType.POISON}))):
            scene.party[0].hp = hp + 1
            self.assertEqual(scene._select_monster_action(actor), MonsterSpellAction("CURSE"))
            scene.party[0].hp = hp
            self.assertEqual(scene._select_monster_action(actor), MonsterAction.POISON_BREATH)
            scene.party[0].hp = hp + 1
            actor.state.hp = actor.state.max_hp // 4
            self.assertEqual(scene._select_monster_action(actor), MonsterAction.POISON_BREATH)

        actor.state.hp += 1
        for member in scene.party:
            member.magic_shield_charges = 1
        self.assertEqual(scene._select_monster_action(actor), MonsterAction.DEFEND)
        for _ in range(MONSTER_BLINK_FRAME_COUNT):
            scene._update_monster_action()
        self.assertEqual(scene.monster_action, MonsterAction.DEFEND)
        self.assertTrue(actor.state.is_defending)
        self.assertFalse(scene._reflects_spell("enemy", 0))
        self.assertEqual(scene.progression.record_enemy_action.call_args_list, [call(0), call(0)])

    def finish_presentation(self, scene):
        for _ in range(120):
            if scene.phase is not BattlePhase.ACTION_PRESENTATION:
                break
            scene._update_action_presentation()
        self.assertIsNot(scene.phase, BattlePhase.ACTION_PRESENTATION)


class MonsterDoubleActionForecastTest(AutoBattleFixtures, unittest.TestCase):
    def test_int_five_uses_poison_before_revival_when_first_spell_crosses_hp_threshold(self):
        punish, curse, revive = (self.spells[key] for key in ("PUNISH", "CURSE", "REVIVE2"))
        enemy = self.enemy(
            intelligence=5, magic=1, mp=50, max_mp=50, spells=(punish, curse, revive),
            special_actions=(MonsterSpecialAction.DOUBLE_ACTION, MonsterSpecialAction.POISON_BREATH),
        )
        dead = self.enemy(6, hp=0, alive=False)
        resistant = frozenset({ResistanceType.POISON})
        for hp, poison, revived in ((101, True, False), (200, False, True)):
            with self.subTest(hp=hp):
                member = replace(
                    self.specs[0], hp=hp, max_hp=400, spell_defense=0, resistances=resistant,
                )
                forecast = BattleForecast(self.snapshot(enemy, member, dead, active=5), 0)
                forecast.roll = Mock(return_value=0.0)
                forecast.step({})

                self.assertEqual((5, 0, 1, MonsterAction.POISON_BREATH) in forecast.breath_hp, poison)
                self.assertFalse(forecast.actors[0].poisoned)
                self.assertEqual(forecast.actors[6].hp, dead.max_hp if revived else 0)
                self.assertEqual(forecast.actors[5].mp, enemy.mp - punish.mp - (revive.mp if revived else 0))
                self.assertFalse(forecast.actors[5].defending)
                self.assertEqual(forecast.turns[5], 1)

    def test_int_five_uses_curse_when_it_can_affect_a_target_and_revival_is_unavailable(self):
        curse, revive = (self.spells[key] for key in ("CURSE", "REVIVE2"))
        enemy = self.enemy(
            intelligence=5, mp=curse.mp, max_mp=revive.mp, spells=(curse, revive),
            special_actions=(MonsterSpecialAction.DOUBLE_ACTION,),
        )
        dead = self.enemy(6, hp=0, alive=False)
        resistant = replace(self.specs[0], resistances=frozenset({ResistanceType.DARK}))
        reflector = replace(self.specs[1], skills=frozenset({"Reflect"}), defending=True)
        vulnerable = replace(self.specs[2], resistances=frozenset())
        for can_cast in (False, True):
            with self.subTest(can_cast=can_cast):
                party = (resistant, reflector, vulnerable) if can_cast else (resistant, reflector)
                forecast = BattleForecast(self.snapshot(enemy, dead, *party, active=5), 0)
                forecast.enemy_attack = Mock(return_value=None)
                forecast.roll = Mock(return_value=0.0)
                forecast.step({})

                forecast.enemy_attack.assert_called_once()
                self.assertEqual(forecast.actors[6].hp, 0)
                self.assertEqual(forecast.actors[0].hp, resistant.hp)
                self.assertEqual(forecast.actors[1].hp, reflector.hp)
                self.assertEqual(forecast.actors[5].mp, 0 if can_cast else curse.mp)
                self.assertEqual(forecast.actors[5].defending, not can_cast)
                if can_cast:
                    self.assertEqual(forecast.actors[2].hp, 1)

    def test_int_five_defends_when_revival_cannot_be_cast_after_normal_attack(self):
        for silenced, mp in ((0, 0), (1, 50)):
            with self.subTest(silenced=silenced, mp=mp):
                enemy = self.enemy(
                    intelligence=5, mp=mp, max_mp=50, silenced=silenced,
                    spells=(self.spells["PUNISH"], self.spells["REVIVE2"], self.spells["CURSE"]),
                    special_actions=(MonsterSpecialAction.DOUBLE_ACTION,),
                )
                dead = self.enemy(6, hp=0, alive=False)
                forecast = BattleForecast(self.snapshot(enemy, self.specs[0], dead, active=5), 0)
                forecast.enemy_attack = Mock(return_value=None)
                forecast.step({})

                forecast.enemy_attack.assert_called_once()
                self.assertTrue(forecast.actors[5].is_defending)
                self.assertEqual(forecast.actors[5].mp, mp)
                self.assertEqual(forecast.actors[6].hp, 0)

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
