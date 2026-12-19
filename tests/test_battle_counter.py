from __future__ import annotations

import unittest
from collections import deque
from dataclasses import replace
from unittest.mock import Mock, patch

from tests.game_data_fixtures import FIXTURE_DIR, load_mock_items, load_mock_skills
from battle_physical import PhysicalAttackResult, counter_attack_succeeds, shield_bash_stuns
from battle_timeline import TimelineEntry, TimelineOrder
from item import AdditionalEffect, ItemSpecial
from localization import Localizer
from monster import MonsterSpecialAction, monster_special_actions_from_record
from monster_ai import MonsterAction, monster_action_candidates
from rendering.palette import PaletteShifter, mix_color
from rendering.spell_effect import SPELL_EFFECT_FLASH_PALETTE, SpellEffectRenderer
from resources import ImageResources
from resistance import ResistanceType
from scenes.battle import (
    ACTION_MOVE_DISTANCE, ADDITIONAL_EFFECT_MARKER_FRAME_COUNT, BATTLE_POPUP_FRAME_COUNT,
    ATTACK_EFFECT_CELL_SIZE, ATTACK_HIT_FRAME_COUNT,
    COUNTER_STUN_FLASH_FRAME_COUNT, MONSTER_BLINK_FRAME_COUNT, MONSTER_DAMAGE_SPRITE_SOURCE_X,
    BattleAttackPresentation, BattleAttackStrike, BattleCharacter, BattleCounterStunPresentation,
    BattleMonsterCounter, BattlePhase, BattleScene, BattleTimedPopup,
)
from spell_effect import target_flash_base_rate
from state import Language
from text_catalog import TextCatalog
from tests import test_battle_poison_breath as poison_tests
from tests.test_auto_battle import AutoBattleFixtures
from auto_battle_simulation import BattleForecast
from auto_battle_model import AutoAction, AutoCombatant, AutoWeapon
from battle_commands import BattleCommand
from member import EquipmentSlot, FormationRow, Proficiency, ProficiencyAptitude, ProficiencyKind
from ui.window import Window


class CounterRuleTest(unittest.TestCase):
    def test_shield_bash_doubles_stun_and_aegis_overrides_resistance(self):
        for resistance, limit in ((None, 40), (ResistanceType.DEATH, 20), (ResistanceType.STUN, 0)):
            for roll in (0, 19, 20, 39, 40, 99):
                self.assertEqual(shield_bash_stuns(
                    guaranteed=False,
                    target_resistances=() if resistance is None else (resistance,),
                    target_defending=False, roll=roll,
                ), roll < limit)
        self.assertTrue(shield_bash_stuns(
            guaranteed=True, target_resistances=(ResistanceType.STUN,),
            target_defending=True, roll=99,
        ))

    def test_da2_speed_ratio_and_twenty_step_boundary(self):
        for attacker, defender, successes in ((10, 10, 5), (20, 10, 3), (1, 30, 9)):
            for roll in range(20):
                self.assertEqual(counter_attack_succeeds(
                    attacker_agility=attacker, defender_agility=defender,
                    attacker_front=True, defender_front=True,
                    defender_actionable=True, roll=roll,
                ), roll < successes)

    def test_short_reach_requires_both_front_and_actionable(self):
        for front_a, front_d, able in ((False, True, True), (True, False, True), (True, True, False)):
            self.assertFalse(counter_attack_succeeds(
                attacker_agility=10, defender_agility=10,
                attacker_front=front_a, defender_front=front_d,
                defender_actionable=able, roll=0,
            ))

    def test_counter_is_passive(self):
        self.assertEqual(monster_action_candidates(
            special_actions=(MonsterSpecialAction.COUNTER,), is_front_row=True,
            can_attack=True, can_charge=True, spell_keys=(), escape_eligible=False,
        ), (MonsterAction.ATTACK,))

    def test_counter_stun_is_loaded_as_a_passive_trait(self):
        traits = monster_special_actions_from_record({"special": "盾"})
        self.assertEqual(traits, (MonsterSpecialAction.COUNTER_STUN,))
        self.assertEqual(monster_action_candidates(
            special_actions=traits, is_front_row=True,
            can_attack=True, can_charge=True, spell_keys=(), escape_eligible=False,
            intelligence=3,
        ), (MonsterAction.ATTACK,))


class CounterSceneTest(unittest.TestCase):
    def scene(self):
        scene, actor = poison_tests.PoisonBreathSceneTest().scene()
        scene.spell_effect_renderer = SpellEffectRenderer(
            ImageResources.__new__(ImageResources), scene.palette_shifter,
        )
        actor.special_actions = (MonsterSpecialAction.COUNTER,)
        actor.is_front_row = True
        scene.party[0].formation_row = FormationRow.FRONT
        scene.active_party_index = 0
        scene.party_visuals = tuple(BattleCharacter(m, 0, 0, i) for i, m in enumerate(scene.party))
        scene._timeline_order = TimelineOrder((
            TimelineEntry(scene.party_visuals[0], 10, 64),
            TimelineEntry(actor, actor.agility, 30),
            TimelineEntry(scene.party_visuals[1], 10, 20),
        ))
        scene.timeline = scene._timeline_order.actors
        scene.pending_monster_counters = []
        scene.monster_attack_target_index = None
        scene._reveal_hidden_party_if_all_unavailable = Mock()
        scene.defending_party_indexes = set()
        scene.progression = Mock()
        return scene, actor

    def test_counter_stance_precedes_rotation_only_for_own_active_ailments(self):
        scene, actor = self.scene()
        actor.special_actions = monster_special_actions_from_record({"special": "構黒"})
        actor.intelligence = 3
        actor.state.action_rotation_index = 1
        for field in ("poisoned", "silenced", "defense_modifier", "speed_modifier"):
            with self.subTest(field=field):
                value = -1 if field.endswith("modifier") else 1
                setattr(actor.state, field, value)
                self.assertIs(scene._select_monster_action(actor), MonsterAction.ATTACK_THEN_COUNTER_STANCE)
                self.assertEqual(actor.state.action_rotation_index, 1)
                setattr(actor.state, field, 0)
        actor.state.apply_haste()
        actor.state.apply_protection()
        scene.party[0].poisoned = True
        self.assertNotIn(scene._select_monster_action(actor), (
            MonsterAction.ATTACK_THEN_COUNTER_STANCE, MonsterAction.COUNTER_STANCE,
        ))

    def test_counter_stance_defends_and_guarantees_only_reachable_counters_until_next_turn(self):
        scene, actor = self.scene()
        actor.special_actions = monster_special_actions_from_record({"special": "構"})
        actor.spell_keys = ()
        actor.state.silenced = 1
        scene.timeline = (actor, *scene.party_visuals)
        scene.command_window = Mock()
        scene.command_cursor = Mock()
        scene._apply_turn_start_hp_change = Mock(return_value=False)
        scene._refresh_party_text_colors = Mock()
        scene.hidden_party_indexes = {0, 1}
        scene._activate_timeline_head()
        for _ in range(MONSTER_BLINK_FRAME_COUNT):
            scene._update_monster_action()
        self.assertTrue(actor.state.is_defending)
        self.assertEqual(actor.state.silenced, 0)
        scene._show_monster_action_message.assert_called_once_with("battle.monster.counter_stance")
        scene.hidden_party_indexes.clear()
        scene.active_party_index = 0
        with patch("scenes.battle.random.randint", return_value=19):
            scene.party[0].formation_row = FormationRow.BACK
            scene._queue_monster_counter(0)
            scene.party[0].formation_row = FormationRow.FRONT
            actor.is_front_row = False
            scene._queue_monster_counter(0)
            actor.is_front_row = True
            self.assertEqual(scene.pending_monster_counters, [])
            scene._queue_monster_counter(0)
            self.assertEqual(scene.pending_monster_counters, [BattleMonsterCounter(0, 0)])
        scene._activate_timeline_head()
        self.assertFalse(actor.state.is_defending)
        self.assertFalse(actor.state.counter_stance)

    def test_incapacitation_breaks_stance_even_after_immediate_recovery(self):
        for effect in (AdditionalEffect.SLEEP, AdditionalEffect.CONFUSE, AdditionalEffect.STUN):
            with self.subTest(effect=effect):
                scene, actor = self.scene()
                actor.special_actions = monster_special_actions_from_record({"special": "反構"})
                state = actor.state
                state.defending = state.counter_stance = True
                self.assertEqual(scene._apply_additional_effects_to_monster(0, (effect,)), (effect,))
                self.assertFalse(state.counter_stance)
                self.assertFalse(state.defending)
                if effect is AdditionalEffect.STUN:
                    state.apply_healing(0, cure_ailments=True)
                else:
                    state.take_damage(1)
                self.assertTrue(scene._monster_can_counter(actor))
                self.assertFalse(state.is_defending)
                with patch("scenes.battle.random.randint", return_value=19):
                    scene._queue_monster_counter(0)
                self.assertFalse(scene.pending_monster_counters)
                with patch("scenes.battle.random.randint", return_value=0):
                    scene._queue_monster_counter(0)
                self.assertEqual(scene.pending_monster_counters, [BattleMonsterCounter(0, 0)])

    def test_non_disabling_effects_and_blocked_stun_preserve_stance(self):
        scene, actor = self.scene()
        state = actor.state
        state.defending = state.counter_stance = True
        state.stun_recovery_protected = True
        state.apply_poison()
        state.apply_silence(2)
        state.apply_defense_down()
        state.apply_slow()
        self.assertFalse(state.apply_stun())
        self.assertTrue(state.counter_stance)
        self.assertTrue(state.is_defending)

    def test_normal_defense_does_not_grant_stance_and_revival_clears_it(self):
        scene, actor = self.scene()
        actor.special_actions = monster_special_actions_from_record({"special": "構反鏡"})
        actor.state.defending = True
        with patch("scenes.battle.random.randint", return_value=19):
            scene._queue_monster_counter(0)
            self.assertFalse(scene.pending_monster_counters)
            actor.state.counter_stance = True
            scene._queue_monster_counter(0)
            self.assertEqual(len(scene.pending_monster_counters), 1)
        actor.state.take_damage(actor.state.hp)
        actor.state.revive(50)
        self.assertFalse(actor.state.counter_stance)
        self.assertFalse(actor.state.is_defending)

    def test_right_hand_only_including_miss_and_not_same_side(self):
        for hit in (False, True):
            scene, actor = self.scene()
            scene.action_party_index = 0
            scene._action_forward_jump_in_progress = Mock(return_value=False)
            scene._record_equipped_weapon_action = Mock()
            scene._begin_action_return = Mock()
            scene.attack_presentation = BattleAttackPresentation(0, (
                BattleAttackStrike(1 if hit else 0, (), None, 0, 1, is_hit=hit),
                BattleAttackStrike(1, (), None, 0, 2),
            ))
            with patch("scenes.battle.random.randint", return_value=0), patch("scenes.battle.play_se"):
                scene._update_attack_presentation()
                scene._update_attack_presentation()
            self.assertEqual(scene.pending_monster_counters, [BattleMonsterCounter(0, 0)])
        scene, _ = self.scene()
        scene.action_party_index = 0
        scene._action_forward_jump_in_progress = Mock(return_value=False)
        scene._record_equipped_weapon_action = Mock()
        scene._begin_action_return = Mock()
        scene.attack_presentation = BattleAttackPresentation(
            1, (BattleAttackStrike(1, (), None, 0, 1),), target_side="ally",
        )
        with patch("scenes.battle.play_se"):
            scene._update_attack_presentation()
        self.assertEqual(scene.pending_monster_counters, [])

    def test_death_sleep_confusion_stun_or_rear_row_prevents_counter(self):
        for condition in ("dead", "sleeping", "confused", "stunned", "rear"):
            scene, actor = self.scene()
            if condition == "dead":
                actor.state.defeat()
            elif condition == "rear":
                scene.party[0].formation_row = FormationRow.BACK
            else:
                setattr(actor.state, condition, 1)
            with patch("scenes.battle.random.randint", return_value=0):
                scene._queue_monster_counter(0)
            self.assertEqual(scene.pending_monster_counters, [])

    def test_new_status_or_left_hand_kill_cancels_queued_reaction(self):
        for condition in ("sleeping", "confused", "stunned", "dead"):
            scene, actor = self.scene()
            scene.pending_monster_counters = [BattleMonsterCounter(0, 0)]
            if condition == "dead":
                actor.state.defeat()
            else:
                setattr(actor.state, condition, 1)
            self.assertFalse(scene._begin_pending_monster_counter())

    def test_counter_blinks_then_attacks_original_attacker_without_turn_cost(self):
        scene, actor = self.scene()
        scene.pending_monster_counters = [BattleMonsterCounter(0, 0)]
        before = scene._timeline_order
        actor.state.poisoned = True
        actor.state.silenced = 3
        hp = actor.state.hp
        scene._begin_standard_monster_attack = Mock()
        self.assertTrue(scene._begin_pending_monster_counter())
        for _ in range(MONSTER_BLINK_FRAME_COUNT - 1):
            scene._update_monster_counter()
        scene._begin_standard_monster_attack.assert_not_called()
        scene._update_monster_counter()
        scene._begin_standard_monster_attack.assert_called_once_with(actor, target_indexes=(0,))
        scene._show_monster_action_message.assert_called_once_with("battle.monster.counter")
        scene.progression.record_enemy_action.assert_called_once_with(0)
        self.assertIs(scene._timeline_order, before)
        self.assertEqual(actor.state.hp, hp)
        self.assertEqual(actor.state.silenced, 3)

    def test_lethal_counter_removes_original_actor_without_spending_next_turn(self):
        scene, actor = self.scene()
        scene.party[0].hp = 1
        scene.monster_counter = BattleMonsterCounter(0, 0)
        scene.monster_attack_target_index = 0
        scene.monster_attack_damage = 999
        scene.monster_attack_damage_applied = False
        scene.monster_attack_additional_effects = ()
        scene._begin_defeat_message = Mock()
        scene._finish_monster_attack()
        self.assertEqual(scene.party[0].hp, 0)
        self.assertTrue(scene.counter_defeated_turn_actor)
        scene._begin_defeat_message.assert_not_called()
        scene._complete_current_turn.assert_called_once_with()
        scene.party_target_cursor = None
        scene.target_cursor = Mock()
        scene.command_cursor = Mock()
        scene.command_window = Mock()
        scene.command_guide_window = Mock()
        scene._close_spell_windows = Mock()
        scene._refresh_party_text_colors = Mock()
        scene._start_timeline_animation = Mock()
        enemy_gauge = scene._timeline_order.entries[1].gauge
        BattleScene._complete_current_turn(scene)
        scene._start_timeline_animation.assert_not_called()
        self.assertNotIn(scene.party_visuals[0], scene.timeline_advance.after.actors)
        self.assertIn(actor, scene.timeline_advance.after.actors)
        self.assertEqual(scene._timeline_order.entries[1].gauge, enemy_gauge)

    def test_monster_counter_does_not_roll_when_hit_clears_sleep_or_confusion(self):
        for condition in ("sleeping", "confused"):
            with self.subTest(condition=condition):
                scene, actor = self.scene()
                setattr(actor.state, condition, 2)
                before_hp = actor.state.hp
                scene.action_party_index = 0
                scene._action_forward_jump_in_progress = Mock(return_value=False)
                scene._record_equipped_weapon_action = Mock()
                scene.attack_presentation = BattleAttackPresentation(
                    0, (BattleAttackStrike(1, (), None, 0, 1),),
                )

                with (
                    patch("scenes.battle.random.randint", return_value=0) as roll,
                    patch("scenes.battle.play_se"),
                ):
                    scene._update_attack_presentation()

                self.assertEqual(actor.state.hp, before_hp - 1)
                self.assertEqual(getattr(actor.state, condition), 0)
                roll.assert_not_called()
                self.assertEqual(scene.pending_monster_counters, [])

    def test_left_hand_hit_does_not_restore_cancelled_monster_counter(self):
        for effect, condition in ((AdditionalEffect.SLEEP, "sleeping"),
                                  (AdditionalEffect.CONFUSE, "confused")):
            with self.subTest(condition=condition):
                scene, actor = self.scene()
                before_hp = actor.state.hp
                scene.action_party_index = 0
                scene._action_forward_jump_in_progress = Mock(return_value=False)
                scene._record_equipped_weapon_action = Mock()
                scene.attack_presentation = BattleAttackPresentation(0, (
                    BattleAttackStrike(1, (), None, 0, 1, additional_effects=(effect,)),
                    BattleAttackStrike(1, (), None, 1, 2, weapon_slot=EquipmentSlot.LEFT),
                ))

                with (
                    patch("scenes.battle.random.randint", side_effect=lambda low, _high: low),
                    patch("scenes.battle.play_se"),
                ):
                    scene._update_attack_presentation()
                    self.assertGreater(getattr(actor.state, condition), 0)
                    scene._update_attack_presentation()

                self.assertEqual(actor.state.hp, before_hp - 2)
                self.assertEqual(getattr(actor.state, condition), 0)
                self.assertFalse(scene._begin_pending_monster_counter())

    def party_counter_scene(self, *, learned_retaliate=True):
        scene, actor = self.scene()
        scene.focused_target_by_party_index.clear()
        del scene._member_focus_is_interrupted
        if learned_retaliate:
            scene.party[0].skills.append(load_mock_skills()["Retaliate"])
        scene._timeline_order = TimelineOrder((
            TimelineEntry(actor, actor.agility, 64),
            TimelineEntry(scene.party_visuals[0], 10, 30),
            TimelineEntry(scene.party_visuals[1], 10, 20),
        ))
        scene.timeline = scene._timeline_order.actors
        scene.active_party_index = None
        scene.selected_command = None
        scene.monster_action = MonsterAction.ATTACK
        scene.monster_attack_target_index = 0
        scene.monster_attack_damage = 0
        scene.monster_attack_critical = False
        scene.monster_attack_additional_effects = ()
        scene.monster_attack_animation_frame = 0
        scene.target_cursor = Mock()
        scene.command_cursor = Mock()
        scene.command_window = Mock()
        scene._refresh_monster_name_colors = Mock()
        scene._queue_monster_counter = Mock(wraps=scene._queue_monster_counter)
        scene._show_battle_popup = Mock()
        scene._start_timeline_animation = Mock()
        scene.texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
        scene.localizer = Localizer(Language.JAPANESE)
        scene._clear_action_motion_state()
        return scene, actor

    def test_equipped_retaliate_enables_counter_and_forecast_until_removed(self):
        scene, _ = self.party_counter_scene(learned_retaliate=False)
        member = scene.party[0]
        original_equipment = member.equipment
        helm = replace(load_mock_items()["IRON HELM"], special=ItemSpecial.RETALIATE)
        equipment = original_equipment.replaced({EquipmentSlot.HEAD: helm})
        original_skills = tuple(member.skills)

        for equipped in (False, True, False):
            with self.subTest(equipped=equipped):
                member.equipment = equipment if equipped else original_equipment
                scene.pending_party_counter_index = None
                with patch("scenes.battle.random.randint", return_value=0):
                    scene._queue_party_counter(0)
                self.assertEqual(scene.pending_party_counter_index, 0 if equipped else None)
                defender = AutoCombatant.from_member(member, 0, front=True, spells=())
                self.assertEqual("Retaliate" in defender.skills, equipped)
                self.assertEqual(tuple(member.skills), original_skills)

    def test_learned_and_equipped_retaliate_double_the_same_roll(self):
        scene, attacker = self.party_counter_scene()
        member = scene.party[0]
        items = load_mock_items()
        helm = replace(items["IRON HELM"], special=ItemSpecial.RETALIATE)
        weapon = replace(
            member.equipment.weapon_at(EquipmentSlot.RIGHT), special=ItemSpecial.RETALIATE,
        )
        base_threshold = 10 * member.effective_agility // (
            attacker.effective_agility + member.effective_agility
        )
        self.assertGreater(base_threshold, 0)
        scene.pending_party_counter_index = None

        with patch("scenes.battle.random.randint", return_value=base_threshold) as randint:
            scene._queue_party_counter(0)
        randint.assert_called_once_with(0, 19)
        self.assertIsNone(scene.pending_party_counter_index)

        member.equipment = member.equipment.replaced({
            EquipmentSlot.HEAD: helm, EquipmentSlot.RIGHT: weapon,
        })
        self.assertEqual(member.retaliate_rate_multiplier, 2)
        for roll, expected in ((2 * base_threshold - 1, 0), (2 * base_threshold, None)):
            with self.subTest(roll=roll):
                scene.pending_party_counter_index = None
                with patch("scenes.battle.random.randint", return_value=roll) as randint:
                    scene._queue_party_counter(0)
                randint.assert_called_once_with(0, 19)
                self.assertEqual(scene.pending_party_counter_index, expected)

    def test_enhance_doubles_the_existing_retaliate_rate(self):
        scene, attacker = self.party_counter_scene(learned_retaliate=False)
        member = scene.party[0]
        necklace = replace(load_mock_items()["CURSED NECKLACE"], special=ItemSpecial.ENHANCE)
        weapon = member.equipment.weapon_at(EquipmentSlot.RIGHT)

        for learned, equipped, multiplier in (
            (False, False, 0), (True, False, 2), (False, True, 2), (True, True, 4),
        ):
            with self.subTest(learned=learned, equipped=equipped):
                member.skills = [load_mock_skills()["Retaliate"]] if learned else []
                member.equipment = member.equipment.replaced({
                    EquipmentSlot.HEAD: necklace,
                    EquipmentSlot.RIGHT: replace(weapon, special=ItemSpecial.RETALIATE)
                    if equipped else weapon,
                })
                attacker.agility = member.effective_agility
                self.assertEqual(member.retaliate_rate_multiplier, multiplier)
                limit = 5 * multiplier
                for roll in {max(0, limit - 1), min(19, limit)}:
                    scene.pending_party_counter_index = None
                    with patch("scenes.battle.random.randint", return_value=roll):
                        scene._queue_party_counter(0)
                    self.assertEqual(scene.pending_party_counter_index, 0 if roll < limit else None)

    def test_party_counter_uses_actual_hit_recipient_and_keeps_enemy_turn(self):
        scene, actor = self.party_counter_scene()
        scene.protected_party_index = 1
        scene.covering_party_index = 0
        scene.defending_party_indexes.add(0)
        member = scene.party[0]
        member.poisoned = True
        member.silenced = 3
        before = scene._timeline_order

        with patch("scenes.battle.random.randint", return_value=0), patch("scenes.battle.play_se"):
            scene._finish_monster_attack()
            self.assertIs(scene.phase, BattlePhase.ATTACK_PRESENTATION)
            self.assertTrue(scene.attack_presentation.is_counter)
            self.assertEqual(scene.action_party_index, 0)
            self.assertIsNone(scene.active_party_index)
            self.assertEqual(scene.attack_presentation.target_index, 0)
            self.assertIs(scene._timeline_order, before)
            scene._show_battle_popup.assert_called_once()
            scene._begin_monster_death = Mock()
            actor.state.hp = 1
            for _ in range(100):
                scene._update_action_motion()
                scene._update_attack_presentation()
                if scene.attack_presentation is None:
                    break

        self.assertEqual(actor.state.hp, 0)
        scene._begin_monster_death.assert_called_once_with(0, from_timeline_head=True)
        scene._queue_monster_counter.assert_not_called()
        self.assertIs(scene._timeline_order, before)
        self.assertIsNone(scene.action_party_index)
        self.assertTrue(member.poisoned)
        self.assertEqual(member.silenced, 3)
        self.assertIn(0, scene.defending_party_indexes)
        scene.progression.record_weapon_action.assert_called_once()

    def test_party_counter_does_not_roll_when_hit_clears_sleep_or_confusion(self):
        for condition in ("sleeping", "confused"):
            with self.subTest(condition=condition):
                scene, _ = self.party_counter_scene()
                member = scene.party[0]
                setattr(member, condition, 2)
                before_hp = member.hp
                scene.monster_attack_damage = 1

                with patch("scenes.battle.random.randint", return_value=0) as roll:
                    scene._finish_monster_attack()

                self.assertEqual(member.hp, before_hp - 1)
                self.assertEqual(getattr(member, condition), 0)
                roll.assert_not_called()
                scene._show_battle_popup.assert_not_called()
                scene._start_timeline_animation.assert_called_once_with()

    def test_party_counter_does_not_roll_while_focusing(self):
        scene, _ = self.party_counter_scene()
        member = scene.party[0]
        member.skills.append(load_mock_skills()["Focus"])
        scene.focused_target_by_party_index = {0: 0}
        scene.monster_attack_damage = 1
        before_hp = member.hp

        with patch("scenes.battle.random.randint", return_value=0) as roll:
            scene._finish_monster_attack()

        self.assertEqual(member.hp, before_hp - 1)
        self.assertEqual(scene.focused_target_by_party_index, {0: 0})
        roll.assert_not_called()
        scene._show_battle_popup.assert_not_called()
        scene._start_timeline_animation.assert_called_once_with()

    def test_party_counter_uses_da2_reach_and_actionability(self):
        for condition in ("surprised", "sleeping", "paralyzed", "stunned", "confused", "dead", "rear", "long_reach"):
            with self.subTest(condition=condition):
                scene, actor = self.party_counter_scene()
                member = scene.party[0]
                if condition == "surprised":
                    scene.surprise_active = True
                elif condition == "dead":
                    member.defeat()
                elif condition in ("rear", "long_reach"):
                    actor.is_front_row = False
                    member.formation_row = FormationRow.BACK
                    if condition == "long_reach":
                        weapon = member.equipment.weapon_at(EquipmentSlot.RIGHT)
                        member.equipment = member.equipment.replaced({
                            EquipmentSlot.RIGHT: replace(weapon, reach=2),
                        })
                else:
                    setattr(member, condition, True)
                with patch("scenes.battle.random.randint", return_value=0):
                    scene._queue_party_counter(0)
                self.assertEqual(getattr(scene, "pending_party_counter_index", None),
                                 0 if condition == "long_reach" else None)

    def test_second_strike_can_cancel_reserved_party_counter(self):
        scene, actor = self.party_counter_scene()
        actor.special_actions = (MonsterSpecialAction.DOUBLE_ATTACK,)
        scene._begin_standard_monster_attack = Mock()
        with patch("scenes.battle.random.randint", return_value=0):
            scene._finish_monster_attack()
            self.assertEqual(scene.pending_party_counter_index, 0)
            scene._begin_standard_monster_attack.assert_called_once()
            scene.monster_attack_target_index = 0
            scene.monster_attack_damage = 1
            scene.monster_attack_additional_effects = (AdditionalEffect.STUN,)
            scene._finish_monster_attack()
        self.assertTrue(scene.party[0].stunned)
        self.assertIsNone(scene.pending_party_counter_index)
        scene._start_timeline_animation.assert_called_once_with()
        scene._show_battle_popup.assert_not_called()

    def test_shield_bash_takes_priority_over_party_counter(self):
        hit = PhysicalAttackResult(hit=True, damage=1, adjusted_hit=100, hit_value=100)
        miss = PhysicalAttackResult(hit=False, damage=0, adjusted_hit=100, hit_value=-1)
        for double_attack in (False, True):
            for bash_succeeds in (False, True):
                with self.subTest(double_attack=double_attack, bash_succeeds=bash_succeeds):
                    scene, attacker = self.party_counter_scene()
                    scene.phase = BattlePhase.MONSTER_ACTION
                    scene.pending_shield_bashes = deque()
                    defender = scene.party[0]
                    shield = replace(load_mock_items()["MIRROR SHIELD"], special=ItemSpecial.SHIELD_BASH)
                    defender.equipment = defender.equipment.replaced({EquipmentSlot.LEFT: shield})
                    defender.proficiencies[ProficiencyKind.SHIELD] = Proficiency(ProficiencyAptitude.NORMAL, 1)
                    if double_attack:
                        attacker.special_actions = (MonsterSpecialAction.DOUBLE_ATTACK,)
                    strikes = ((0, hit), (0, miss)) if double_attack else ((0, miss),)
                    bash_rolls = iter((39 if bash_succeeds else 40, 99))

                    with (
                        patch.object(scene, "_resolve_monster_attack", side_effect=strikes),
                        patch("scenes.battle.random.randint",
                              side_effect=lambda _low, high: 0 if high == 19 else next(bash_rolls, 0)),
                        patch("scenes.battle.random.random", return_value=0),
                        patch("scenes.battle.play_se"),
                    ):
                        scene._begin_standard_monster_attack(attacker, target_indexes=(0,))
                        if double_attack:
                            scene._finish_monster_attack()
                            self.assertEqual(scene.pending_party_counter_index, 0)
                        scene._finish_monster_attack()
                        if bash_succeeds:
                            self.assertIs(scene.phase, BattlePhase.SHIELD_BASH_PRESENTATION)
                            self.assertIsNone(scene.pending_party_counter_index)
                            while scene.shield_bash_presentation is not None:
                                scene._update_shield_bash_presentation()
                            scene._start_timeline_animation.assert_called_once_with()
                            self.assertFalse(attacker.state.stunned)
                        else:
                            self.assertIs(scene.phase, BattlePhase.ATTACK_PRESENTATION)
                            self.assertTrue(scene.attack_presentation.is_counter)

    def test_second_strike_does_not_restore_cancelled_party_counter(self):
        hit = PhysicalAttackResult(hit=True, damage=1, adjusted_hit=100, hit_value=100)
        for effect, condition in ((AdditionalEffect.SLEEP, "sleeping"),
                                  (AdditionalEffect.CONFUSE, "confused")):
            with self.subTest(condition=condition):
                scene, attacker = self.party_counter_scene()
                attacker.special_actions = (MonsterSpecialAction.DOUBLE_ATTACK,)
                defender = scene.party[0]
                before_hp = defender.hp

                with (
                    patch.object(scene, "_resolve_monster_attack", side_effect=((0, hit), (0, hit))),
                    patch.object(scene, "_resolve_monster_attack_additional_effects",
                                 side_effect=((effect,), ())),
                    patch("scenes.battle.random.randint", side_effect=lambda low, _high: low),
                    patch("scenes.battle.play_se"),
                ):
                    scene._begin_standard_monster_attack(attacker, target_indexes=(0,))
                    scene._finish_monster_attack()
                    self.assertGreater(getattr(defender, condition), 0)
                    scene._finish_monster_attack()

                self.assertEqual(defender.hp, before_hp - 2)
                self.assertEqual(getattr(defender, condition), 0)
                scene._show_battle_popup.assert_not_called()
                scene._start_timeline_animation.assert_called_once_with()

    def test_double_attack_allows_one_bash_per_defender(self):
        miss = PhysicalAttackResult(hit=False, damage=0, adjusted_hit=100, hit_value=-1)
        hit = PhysicalAttackResult(hit=True, damage=1, adjusted_hit=100, hit_value=100)
        for second_target, second_stuns, rolls, expected_bashers in (
            (0, False, (0, 99), [0]),
            (1, False, (0, 0, 99, 99), [0, 1]),
            (0, False, (40, 0, 99), [0]),
            (0, True, (0,), []),
        ):
            with self.subTest(second_target=second_target, first_roll=rolls[0], second_stuns=second_stuns):
                scene, attacker = self.party_counter_scene(learned_retaliate=False)
                scene.phase = BattlePhase.MONSTER_ACTION
                scene.pending_shield_bashes = deque()
                attacker.special_actions = (MonsterSpecialAction.DOUBLE_ATTACK,)
                attacker.state = replace(attacker.state, hp=1000, max_hp=1000)
                shield = replace(load_mock_items()["MIRROR SHIELD"], special=ItemSpecial.SHIELD_BASH)
                for defender in scene.party:
                    defender.formation_row = FormationRow.FRONT
                    defender.equipment = defender.equipment.replaced({
                        EquipmentSlot.RIGHT: None, EquipmentSlot.LEFT: shield,
                    })
                    defender.proficiencies[ProficiencyKind.SHIELD] = Proficiency(ProficiencyAptitude.NORMAL, 1)
                bashers = []
                with (
                    patch.object(scene, "_resolve_monster_attack",
                                 side_effect=((0, miss), (second_target, hit if second_stuns else miss))),
                    patch.object(scene, "_resolve_monster_attack_additional_effects",
                                 side_effect=((), (AdditionalEffect.STUN,) if second_stuns else ())),
                    patch("scenes.battle.random.randint", side_effect=rolls) as roll,
                    patch("scenes.battle.random.random", return_value=0),
                    patch("scenes.battle.play_se"),
                ):
                    scene._begin_standard_monster_attack(attacker, target_indexes=(0, 1))
                    scene._finish_monster_attack()
                    self.assertIs(scene.phase, BattlePhase.MONSTER_ACTION)
                    self.assertEqual(scene.monster_attack_target_index, second_target)
                    self.assertEqual(attacker.state.hp, 1000)
                    scene._show_battle_popup.assert_not_called()
                    scene._finish_monster_attack()
                    while (presentation := getattr(scene, "shield_bash_presentation", None)) is not None:
                        bashers.append(presentation.bash.party_index)
                        while scene.shield_bash_presentation is presentation:
                            scene._update_shield_bash_presentation()

                self.assertEqual(bashers, expected_bashers)
                self.assertEqual(roll.call_count, len(rolls))
                self.assertEqual(scene.party[second_target].stunned, second_stuns)
                scene._start_timeline_animation.assert_called_once_with()

    def test_shield_reacts_after_the_player_returns_from_a_left_hand_miss(self):
        for condition in ("ready", "sleeping", "confused", "stunned", "dead"):
            with self.subTest(condition=condition), patch("scenes.battle.play_se") as sound:
                scene, defender = self.scene()
                defender.special_actions = (MonsterSpecialAction.COUNTER_STUN,)
                if condition == "dead":
                    defender.state.defeat()
                elif condition != "ready":
                    setattr(defender.state, condition, 1)
                scene.phase = BattlePhase.ATTACK_PRESENTATION
                scene._clear_action_motion_state()
                scene.action_party_index = 0
                scene.action_offset_x = ACTION_MOVE_DISTANCE
                scene._action_forward_jump_in_progress = Mock(return_value=False)
                scene._record_equipped_weapon_action = Mock()
                scene._begin_monster_death = Mock()
                scene.texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
                scene.localizer = Localizer(Language.JAPANESE)
                font = Mock()
                font.text_width.side_effect = lambda message: len(message) * 8
                scene.action_popup_window = Window(60, 0, 4, 7, font=font)
                scene.battle_popup = BattleTimedPopup()
                scene.attack_presentation = BattleAttackPresentation(0, (
                    BattleAttackStrike(0, (), None, 0, 1, weapon_slot=EquipmentSlot.LEFT, is_hit=False),
                ))
                order = scene._timeline_order
                hp = scene.party[0].hp

                scene._update_attack_presentation()

                self.assertEqual(scene.party[0].stunned, condition == "ready")
                self.assertEqual(scene.party[0].hp, hp)
                self.assertIs(scene._timeline_order, order)
                self.assertEqual(scene.pending_monster_counters, [])
                self.assertFalse(scene.battle_popup.visible)
                if condition == "ready":
                    with patch("scenes.battle.pyxel.blt") as blt:
                        scene._draw_stun_icons()
                    blt.assert_not_called()

                presentation = scene.attack_presentation
                for _ in range(100):
                    scene._update_attack_presentation()
                    if presentation.return_started and presentation.result_complete:
                        break
                self.assertTrue(presentation.result_complete)
                self.assertTrue(presentation.return_started)
                self.assertIs(scene.phase, BattlePhase.ATTACK_PRESENTATION)
                self.assertFalse(scene.battle_popup.visible)
                sound.assert_not_called()
                for _ in range(100):
                    scene._update_action_motion()
                    scene._update_attack_presentation()
                    if scene.action_party_index is None:
                        break
                self.assertIsNone(scene.action_party_index)
                self.assertEqual(scene.battle_popup.visible, condition == "ready")
                if condition == "ready":
                    self.assertIs(scene.phase, BattlePhase.COUNTER_STUN_PRESENTATION)
                    self.assertEqual(scene.action_popup_window.texts[0].text, "アイギスのたて")
                    self.assertEqual(scene.action_popup_window.x, 0)
                    self.assertEqual(scene.battle_popup.frames_remaining, BATTLE_POPUP_FRAME_COUNT)
                    self.assertEqual(scene._party_sprite_source_x(0), MONSTER_DAMAGE_SPRITE_SOURCE_X)
                    self.assertNotEqual(scene._party_sprite_source_x(1), MONSTER_DAMAGE_SPRITE_SOURCE_X)
                    with patch.object(scene, "_draw_additional_effect_marker") as marker:
                        scene._draw_additional_effect_markers()
                    self.assertIs(marker.call_args.args[0], AdditionalEffect.STUN)
                    for _ in range(ADDITIONAL_EFFECT_MARKER_FRAME_COUNT - 1):
                        scene._update_counter_stun_presentation()
                    scene._complete_current_turn.assert_not_called()
                    scene._update_counter_stun_presentation()
                    sound.assert_called_once()
                else:
                    sound.assert_not_called()
                if condition == "dead":
                    scene._begin_monster_death.assert_called_once_with(0)
                else:
                    scene._complete_current_turn.assert_called_once_with()

    def test_aegis_uses_actual_coverer_and_requires_evasion(self):
        for condition in (
            "miss", "zero_damage_hit", "unequipped", "stunned", "paralyzed", "resistant", "already_stunned",
        ):
            with self.subTest(condition=condition), patch("scenes.battle.play_se") as sound:
                scene, attacker = self.party_counter_scene(learned_retaliate=False)
                scene.action_popup_window = Mock()
                defender = scene.party[0]
                defender.equipment = defender.equipment.replaced({
                    EquipmentSlot.RIGHT: None,
                    EquipmentSlot.LEFT: load_mock_items()["AEGIS"] if condition != "unequipped" else None,
                })
                scene.cover_target_by_party_index = {0: 1}
                if condition == "resistant":
                    attacker.resistances = frozenset({ResistanceType.STUN})
                if condition == "already_stunned":
                    attacker.state.stunned = True
                if condition in ("stunned", "paralyzed"):
                    setattr(defender, condition, True)
                protected_index = 0 if condition == "paralyzed" else 1
                result = PhysicalAttackResult(
                    hit=condition == "zero_damage_hit", damage=0, adjusted_hit=0, hit_value=0,
                )
                # Preserve real target selection, including the cover substitution.
                with patch("scenes.battle.resolve_physical_attack", return_value=result):
                    scene._begin_standard_monster_attack(attacker, target_indexes=(protected_index,))

                self.assertEqual(scene.monster_attack_target_index, 0)
                self.assertEqual(attacker.state.stunned, condition in ("miss", "already_stunned"))
                scene._show_battle_popup.assert_not_called()
                sound.assert_not_called()
                scene._finish_monster_attack()
                if condition == "miss":
                    self.assertIs(scene.phase, BattlePhase.COUNTER_STUN_PRESENTATION)
                    scene._show_battle_popup.assert_called_once_with(
                        "アイギスのたて", BATTLE_POPUP_FRAME_COUNT, align_left=False,
                    )
                    with patch.object(scene, "_draw_additional_effect_marker") as marker:
                        scene._draw_additional_effect_markers()
                    self.assertIs(marker.call_args.args[0], AdditionalEffect.STUN)
                    scene._start_timeline_animation.assert_not_called()
                    for _ in range(ADDITIONAL_EFFECT_MARKER_FRAME_COUNT):
                        scene._update_counter_stun_presentation()
                    sound.assert_called_once()
                else:
                    scene._show_battle_popup.assert_not_called()
                    sound.assert_not_called()
                scene._start_timeline_animation.assert_called_once_with()

    def test_enhanced_aegis_reacts_to_a_hit_on_the_actual_coverer(self):
        items = load_mock_items()
        necklace = replace(items["CURSED NECKLACE"], special=ItemSpecial.ENHANCE)
        for condition in ("hit", "zero_damage_hit", "resistant", "sleeping", "lethal", "no_aegis"):
            with self.subTest(condition=condition), patch("scenes.battle.play_se"):
                scene, attacker = self.party_counter_scene(learned_retaliate=False)
                scene.action_popup_window = Mock()
                defender = scene.party[0]
                scene.party[1].formation_row = FormationRow.FRONT
                defender.equipment = defender.equipment.replaced({
                    EquipmentSlot.HEAD: necklace,
                    EquipmentSlot.LEFT: None if condition == "no_aegis" else items["AEGIS"],
                })
                scene.cover_target_by_party_index = {0: 1}
                if condition == "resistant":
                    attacker.resistances = frozenset({ResistanceType.STUN})
                if condition == "sleeping":
                    defender.sleeping = 2
                damage = {"zero_damage_hit": 0, "lethal": defender.hp}.get(condition, 1)
                result = PhysicalAttackResult(hit=True, damage=damage, adjusted_hit=100, hit_value=100)
                # A sleeping member cannot cover, so target that member directly.
                target = 0 if condition == "sleeping" else 1
                with patch("scenes.battle.resolve_physical_attack", return_value=result):
                    scene._begin_standard_monster_attack(attacker, target_indexes=(target,))
                self.assertEqual(scene.monster_attack_target_index, 0)
                self.assertFalse(attacker.state.stunned)

                scene._finish_monster_attack()

                self.assertEqual(attacker.state.stunned, condition in ("hit", "zero_damage_hit"))
                if attacker.state.stunned:
                    self.assertIs(scene.phase, BattlePhase.COUNTER_STUN_PRESENTATION)

    def test_aegis_popup_waits_for_both_monster_strikes(self):
        scene, attacker = self.party_counter_scene(learned_retaliate=False)
        scene.action_popup_window = Mock()
        attacker.special_actions = (MonsterSpecialAction.DOUBLE_ATTACK,)
        member = scene.party[0]
        member.equipment = member.equipment.replaced({EquipmentSlot.LEFT: load_mock_items()["AEGIS"]})
        miss = PhysicalAttackResult(hit=False, damage=0, adjusted_hit=0, hit_value=-1)
        hit = PhysicalAttackResult(hit=True, damage=1, adjusted_hit=1, hit_value=1)

        with (
            patch.object(scene, "_resolve_monster_attack", side_effect=((0, miss), (0, hit))),
            patch("scenes.battle.play_se"),
        ):
            scene._begin_standard_monster_attack(attacker, target_indexes=(0,))
            scene._finish_monster_attack()
            scene._show_battle_popup.assert_not_called()
            self.assertEqual(scene.monster_attack_damage, 1)
            scene._finish_monster_attack()

        self.assertIs(scene.phase, BattlePhase.COUNTER_STUN_PRESENTATION)
        scene._show_battle_popup.assert_called_once_with(
            "アイギスのたて", BATTLE_POPUP_FRAME_COUNT, align_left=False,
        )

    def test_shield_bash_charges_and_hits_on_contact_after_monster_attacks(self):
        for lethal in (False, True):
            with self.subTest(lethal=lethal):
                scene, attacker = self.party_counter_scene(learned_retaliate=False)
                scene.phase = BattlePhase.MONSTER_ACTION
                del scene._party_draw_position
                scene.pending_shield_bashes = deque()
                scene.counter_stun_presentation = None
                scene.attack_effect_image = object()
                scene._begin_monster_death = Mock()
                attacker.resistances = frozenset({ResistanceType.STUN, ResistanceType.FIRE})
                if lethal:
                    attacker.special_actions = (MonsterSpecialAction.DOUBLE_ATTACK,)
                    attacker.state.hp = 1
                member = scene.party[0]
                member.equipment = member.equipment.replaced({EquipmentSlot.LEFT: load_mock_items()["AEGIS"]})
                member.proficiencies[ProficiencyKind.SHIELD] = Proficiency(ProficiencyAptitude.FAVORED, 9)
                miss = PhysicalAttackResult(hit=False, damage=0, adjusted_hit=0, hit_value=-1)
                hit = PhysicalAttackResult(hit=True, damage=1, adjusted_hit=100, hit_value=100)
                strikes = ((0, miss), (0, hit)) if lethal else ((0, miss),)
                order = scene._timeline_order
                before = attacker.state.hp
                member_hp = member.hp
                with (
                    patch.object(scene, "_resolve_monster_attack", side_effect=strikes) as resolve,
                    patch("scenes.battle.random.randint", return_value=39),
                    patch("scenes.battle.random.random", return_value=0),
                    patch("scenes.battle.play_se") as play_sound,
                    patch("scenes.battle.pyxel.blt") as blt,
                ):
                    scene._begin_standard_monster_attack(attacker, target_indexes=(0,))
                    self.assertEqual(attacker.state.hp, before)
                    self.assertFalse(attacker.state.stunned)
                    scene._finish_monster_attack()
                    if lethal:
                        self.assertIs(scene.phase, BattlePhase.MONSTER_ACTION)
                        scene._show_battle_popup.assert_not_called()
                        self.assertEqual(attacker.state.hp, before)
                        self.assertEqual(member.hp, member_hp)
                        play_sound.reset_mock()
                        scene._finish_monster_attack()
                    self.assertIs(scene.phase, BattlePhase.SHIELD_BASH_PRESENTATION)
                    scene._show_battle_popup.assert_called_once_with("シールドバッシュ", BATTLE_POPUP_FRAME_COUNT)
                    charge = scene.shield_bash_presentation.charge
                    self.assertGreater(charge.damage, 0)
                    start = scene._party_draw_position(0)
                    for _ in range(charge.approach_frame_count - 1):
                        scene._update_shield_bash_presentation()
                    self.assertNotEqual(scene._party_draw_position(0), start)
                    self.assertEqual(attacker.state.hp, before)
                    scene._draw_party_attack_effect()
                    blt.assert_not_called()
                    play_sound.assert_not_called()
                    scene._update_shield_bash_presentation()
                    self.assertEqual(scene._party_draw_position(0), (charge.target_x, charge.target_y))
                    self.assertEqual(attacker.state.hp, max(0, before - charge.damage))
                    self.assertEqual(attacker.state.stunned, not lethal)
                    self.assertEqual(member.hp, member_hp - int(lethal))
                    self.assertIs(scene._timeline_order, order)
                    scene._begin_monster_death.assert_not_called()
                    x, y = scene._spell_effect_anchor("enemy", 0)
                    cell = ATTACK_EFFECT_CELL_SIZE
                    for frame in range(ATTACK_HIT_FRAME_COUNT):
                        blt.reset_mock()
                        scene._draw_party_attack_effect()
                        blt.assert_called_once_with(
                            x - cell // 2, y - cell // 2 + 8, scene.attack_effect_image,
                            frame // 5 * cell, 3 * cell, cell, cell, 1,
                        )
                        scene._update_shield_bash_presentation()
                    blt.reset_mock()
                    scene._draw_party_attack_effect()
                    blt.assert_not_called()
                    while scene.shield_bash_presentation is not None:
                        scene._update_shield_bash_presentation()
                    self.assertEqual(resolve.call_count, len(strikes))
                    play_sound.assert_called_once()
                self.assertIsNone(scene.counter_stun_presentation)
                self.assertEqual(scene._party_draw_position(0), start)
                if lethal:
                    scene._begin_monster_death.assert_called_once_with(0, from_timeline_head=True)
                else:
                    scene._start_timeline_animation.assert_called_once_with()

    def test_aegis_popup_waits_for_charge_to_return(self):
        sound = self.enterContext(patch("scenes.battle.play_se"))
        scene, attacker = self.party_counter_scene(learned_retaliate=False)
        scene.phase = BattlePhase.MONSTER_ACTION
        scene.monster_action = MonsterAction.CHARGE
        scene.action_popup_window = Mock()
        member = scene.party[0]
        member.equipment = member.equipment.replaced({EquipmentSlot.LEFT: load_mock_items()["AEGIS"]})
        miss = PhysicalAttackResult(hit=False, damage=0, adjusted_hit=0, hit_value=-1)

        with patch.object(scene, "_resolve_monster_attack", return_value=(0, miss)):
            scene._begin_monster_charge(attacker)
        charge = scene.monster_charge_presentation
        for _ in range(charge.approach_frame_count):
            scene._update_monster_charge()
        self.assertTrue(attacker.state.stunned)
        scene._show_battle_popup.assert_not_called()
        sound.assert_not_called()
        while charge.elapsed_frame < charge.approach_frame_count + charge.return_frame_count - 1:
            scene._update_monster_charge()
        scene._show_battle_popup.assert_not_called()

        for _ in range(100):
            scene._update_monster_charge()
            if scene.phase is BattlePhase.COUNTER_STUN_PRESENTATION:
                break
        self.assertTrue(charge.motion_complete)
        self.assertIs(scene.phase, BattlePhase.COUNTER_STUN_PRESENTATION)
        scene._show_battle_popup.assert_called_once_with(
            "アイギスのたて", BATTLE_POPUP_FRAME_COUNT, align_left=False,
        )
        sound.assert_called_once()

    def test_counter_stun_flashes_only_the_recipient_and_releases_the_palette(self):
        for target_is_monster in (False, True):
            with self.subTest(target_is_monster=target_is_monster), patch("scenes.battle.play_se"):
                scene, _ = self.scene()
                base_colors = [0x000000, 0xFF0080, 0x4C4C4C, 0x858585, 0xBDBDBD]
                colors = base_colors.copy()
                shifted = False

                def remap(*mapping):
                    nonlocal shifted
                    shifted = bool(mapping)

                scene.palette_shifter = PaletteShifter(colors, remap)
                scene.spell_effect_renderer = SpellEffectRenderer(
                    ImageResources.__new__(ImageResources), scene.palette_shifter,
                )
                scene.counter_stun_presentation = BattleCounterStunPresentation(
                    0, target_is_monster, not target_is_monster,
                )
                scene.blinking_monster_index = None
                scene.character_sprites = object()
                drawn = []
                scene._draw_monster_shadow = lambda *_args: drawn.append(("shadow", shifted))
                scene._draw_monster_image = lambda *_args: drawn.append(("monster", shifted))
                scene._begin_counter_stun_presentation(Mock())
                self.assertEqual(colors[len(base_colors):], base_colors)

                midpoint = COUNTER_STUN_FLASH_FRAME_COUNT // 2
                for _ in range(midpoint):
                    scene._update_counter_stun_presentation()
                base_rate = target_flash_base_rate(midpoint, COUNTER_STUN_FLASH_FRAME_COUNT)
                self.assertEqual(colors[:len(base_colors)], base_colors)
                self.assertEqual(colors[len(base_colors):], [
                    mix_color(color, base_rate, 0x858585) for color in base_colors
                ])

                with patch("scenes.battle.pyxel.blt", side_effect=lambda *_: drawn.append(("ally", shifted))):
                    scene._draw_party_body(0, 0, 0, 0, 16)
                    scene._draw_party_body(1, 0, 0, 0, 16)
                    scene._draw_monsters()
                self.assertEqual(drawn, [
                    ("ally", not target_is_monster), ("ally", False),
                    ("shadow", False), ("monster", target_is_monster),
                ])
                self.assertFalse(shifted)

                for _ in range(COUNTER_STUN_FLASH_FRAME_COUNT - midpoint):
                    scene._update_counter_stun_presentation()
                self.assertIs(scene.phase, BattlePhase.COUNTER_STUN_PRESENTATION)
                self.assertFalse(scene.palette_shifter.has_variant(SPELL_EFFECT_FLASH_PALETTE))
                self.assertEqual(colors, base_colors)


class CounterForecastTest(AutoBattleFixtures, unittest.TestCase):
    def test_forecast_recovery_does_not_restore_broken_stance(self):
        monster = self.enemy(
            special_actions=(MonsterSpecialAction.COUNTER_STANCE,),
            defending=True, counter_stance=True,
        )
        for effect in (AdditionalEffect.SLEEP, AdditionalEffect.CONFUSE, AdditionalEffect.STUN):
            with self.subTest(effect=effect):
                forecast = BattleForecast(self.snapshot(self.specs[0], monster), 0)
                actor, enemy = forecast.actors[0], forecast.actors[5]
                forecast.apply_extra(actor, enemy, effect)
                self.assertFalse(enemy.counter_stance)
                self.assertFalse(enemy.defending)
                forecast.apply_spell_healing(actor, enemy, self.spells["PANACEA"], 0)
                self.assertTrue(enemy.actionable)
                self.assertFalse(enemy.is_defending)
                self.assertFalse(enemy.counter_stance)

    def test_counter_stance_forecast_guards_counters_and_expires(self):
        ally = replace(self.specs[0], hp=100, max_hp=100)
        monster = self.enemy(
            special_actions=(MonsterSpecialAction.COUNTER_STANCE,),
            hp=1000, max_hp=1000, silenced=1,
        )
        forecast = BattleForecast(self.snapshot(monster, ally, active=5), 0)
        enemy, actor = forecast.actors[5], forecast.actors[0]
        forecast.roll = lambda source, target, channel, *args: 0.99 if channel == 16 else 0.0
        action = AutoAction(BattleCommand.ATTACK, (5,))
        damage = forecast.expected_damage(actor, enemy, action)
        self.assertGreater(damage, 0)
        forecast.enemy_turn(enemy)
        self.assertEqual(enemy.silenced, 0)
        self.assertTrue(enemy.is_defending)
        self.assertEqual(forecast.expected_damage(actor, enemy, action), damage // 2)
        after_attack = actor.hp
        self.assertLess(after_attack, 100)
        self.assertEqual(forecast.turns[5], 1)
        forecast.physical(actor, action)
        self.assertEqual(enemy.hp, 1000 - damage // 2)
        self.assertLess(actor.hp, after_attack)
        forecast.prepare_turn(enemy)
        self.assertFalse(enemy.is_defending)
        self.assertFalse(enemy.counter_stance)

    def test_forecast_party_retaliation_can_prevent_the_stance(self):
        ally = replace(
            self.specs[0], skills=frozenset(("Retaliate",)), retaliate_rate_multiplier=1,
            hp=100, max_hp=100,
        )
        monster = self.enemy(
            special_actions=(MonsterSpecialAction.COUNTER_STANCE,),
            hp=1, attack=1, silenced=2,
        )
        forecast = BattleForecast(self.snapshot(monster, ally, active=5), 0)
        forecast.roll = lambda *_args: 0.0
        enemy = forecast.actors[5]
        forecast.enemy_turn(enemy)
        self.assertFalse(enemy.is_alive)
        self.assertFalse(enemy.counter_stance)

    def test_forecast_double_attack_allows_one_bash_per_defender(self):
        defenders = tuple(
            replace(spec, skills=(), front=True, hp=500, max_hp=500, evasion=0,
                    shield_bash_rate=40, breath_attack=100)
            for spec in self.specs[:2]
        )
        attacker = self.enemy(
            hp=1000, max_hp=1000, hit=80, special_actions=(MonsterSpecialAction.DOUBLE_ATTACK,),
        )
        for second_target, first_roll, expected_bashers in ((0, 0, [0]), (1, 0, [0, 1]), (0, 0.40, [0])):
            with self.subTest(second_target=second_target, first_roll=first_roll):
                forecast = BattleForecast(self.snapshot(attacker, *defenders, active=5), 0)
                rolls = {2: 0.99, 7: 0.99, 21: first_roll, 22: 0.99, 27: 0.99}
                forecast.roll = Mock(side_effect=lambda _actor, _target, purpose, *_args: rolls.get(purpose, 0.0))
                with (
                    patch.object(forecast, "preferred_monster_party_targets",
                                 side_effect=((0,), (second_target,))),
                    patch.object(forecast, "enemy_physical", wraps=forecast.enemy_physical) as strike,
                    patch.object(forecast, "apply_shield_bash", wraps=forecast.apply_shield_bash) as bash,
                ):
                    actions = Mock()
                    actions.attach_mock(strike, "strike")
                    actions.attach_mock(bash, "bash")
                    forecast.enemy_turn(forecast.actors[5])

                self.assertEqual(
                    [action[0] for action in actions.mock_calls],
                    ["strike", "strike", *(["bash"] * len(expected_bashers))],
                )
                self.assertEqual([call.args[1].spec.number for call in bash.call_args_list], expected_bashers)
                self.assertEqual(
                    any(call.args[2] == 26 for call in forecast.roll.call_args_list),
                    second_target != 0 or first_roll == 0.40,
                )

    def test_forecast_second_strike_cancels_bash_if_defender_is_stunned(self):
        defender = replace(
            self.specs[0], hp=500, max_hp=500, shield_bash_rate=40, breath_attack=100,
        )
        attacker = self.enemy(
            hp=1000, max_hp=1000, hit=80, additional_effects=(AdditionalEffect.STUN,),
            special_actions=(MonsterSpecialAction.DOUBLE_ATTACK,),
        )
        forecast = BattleForecast(self.snapshot(attacker, defender, active=5), 0)
        forecast.roll = lambda _actor, _target, purpose, *_args: 0.99 if purpose == 2 else 0.0

        forecast.enemy_turn(forecast.actors[5])

        self.assertTrue(forecast.actors[0].stunned)
        self.assertEqual(forecast.actors[5].hp, attacker.hp)

    def test_forecast_shield_bash_takes_priority_over_retaliate(self):
        defender = replace(
            self.specs[0], skills=("Retaliate",), retaliate_rate_multiplier=1,
            hp=500, max_hp=500, evasion=0, shield_bash_rate=40, breath_attack=100,
        )
        for double_attack in (False, True):
            for bash_succeeds in (False, True):
                with self.subTest(double_attack=double_attack, bash_succeeds=bash_succeeds):
                    attacker = self.enemy(
                        hp=1000, max_hp=1000, hit=80,
                        special_actions=(MonsterSpecialAction.DOUBLE_ATTACK,) if double_attack else (),
                    )
                    forecast = BattleForecast(self.snapshot(attacker, defender, active=5), 0)
                    offset = 5 if double_attack else 0
                    rolls = {2 + offset: 0.99, 21 + offset: 0.39 if bash_succeeds else 0.40,
                             22 + offset: 0.99}
                    forecast.roll = lambda _actor, _target, purpose, *_args: rolls.get(purpose, 0.0)

                    with (
                        patch.object(forecast, "_physical_target", wraps=forecast._physical_target) as retaliate,
                        patch.object(forecast, "apply_shield_bash", wraps=forecast.apply_shield_bash) as bash,
                    ):
                        forecast.enemy_turn(forecast.actors[5])

                    self.assertEqual(bash.call_count, int(bash_succeeds))
                    self.assertEqual(retaliate.call_count, int(not bash_succeeds))
                    self.assertFalse(forecast.actors[5].stunned)

    def test_forecast_applies_aegis_bash_and_counter_stun_fallback(self):
        ally = self.specs[0]
        defender = replace(
            ally, shield_bash_rate=40, breath_attack=100,
            equipment=ally.equipment.replaced({EquipmentSlot.LEFT: self.items["AEGIS"]}),
        )
        attacker = self.enemy(hit=0, hp=100, max_hp=100, spell_defense=25)
        for roll, expected_hp in ((0.39, 70), (0.40, 100)):
            forecast = BattleForecast(self.snapshot(attacker, defender, active=5), 0)
            forecast.roll = lambda _actor, _target, purpose: {2: 0.99, 21: roll}.get(purpose, 0)
            forecast.enemy_physical(forecast.actors[5], forecast.actors[0])
            self.assertEqual(forecast.actors[5].hp, expected_hp)
            self.assertTrue(forecast.actors[5].stunned)
            self.assertEqual(forecast.actors[0].hp, defender.hp)
            self.assertEqual(forecast.turns[0], 0)

    def test_forecast_shield_and_aegis_stun_the_physical_attacker(self):
        ally = self.specs[0]
        defender = self.enemy(evasion=100, special_actions=(MonsterSpecialAction.COUNTER_STUN,))
        forecast = BattleForecast(self.snapshot(ally, defender), 0)
        forecast.roll = lambda *_args: 0.99

        forecast.physical(forecast.actors[0], AutoAction(BattleCommand.ATTACK, (5,)))

        self.assertTrue(forecast.actors[0].stunned)
        self.assertEqual(forecast.actors[0].hp, ally.hp)
        self.assertEqual(forecast.actors[5].hp, defender.hp)
        self.assertEqual(forecast.turns[5], 0)

        equipment = ally.equipment.replaced({EquipmentSlot.LEFT: self.items["AEGIS"]})
        aegis = replace(ally, equipment=equipment)
        attacker = self.enemy(hit=0, special_actions=(MonsterSpecialAction.DOUBLE_ACTION,))
        forecast = BattleForecast(self.snapshot(attacker, aegis, active=5), 0)
        forecast.roll = lambda *_args: 0.99

        with patch.object(forecast, "_enemy_action", wraps=forecast._enemy_action) as action:
            forecast.enemy_turn(forecast.actors[5])

        self.assertTrue(forecast.actors[5].stunned)
        self.assertEqual(forecast.actors[0].hp, aegis.hp)
        self.assertEqual(forecast.actors[5].hp, attacker.hp)
        action.assert_called_once()

    def test_forecast_enhanced_aegis_reacts_to_a_landed_attack(self):
        ally = self.specs[0]
        necklace = replace(self.items["CURSED NECKLACE"], special=ItemSpecial.ENHANCE)
        shield = self.items["AEGIS"]
        for equipment, expected in (
            ({EquipmentSlot.LEFT: shield}, False),
            ({EquipmentSlot.HEAD: necklace}, False),
            ({EquipmentSlot.LEFT: shield, EquipmentSlot.HEAD: necklace}, True),
        ):
            with self.subTest(equipment=tuple(equipment)):
                defender = replace(ally, equipment=ally.equipment.replaced(equipment))
                attacker = self.enemy(attack=40, hit=100)
                forecast = BattleForecast(self.snapshot(attacker, defender, active=5), 0)
                with patch.object(forecast, "roll", return_value=0.0):
                    forecast.enemy_physical(forecast.actors[5], forecast.actors[0])

                self.assertLess(forecast.actors[0].hp, defender.hp)
                self.assertEqual(forecast.actors[5].stunned, expected)

    def test_counter_uses_same_rules_and_does_not_spend_defender_gauge(self):
        ally = replace(self.specs[0], hp=100, max_hp=100)
        enemy = self.enemy(attack=10, hp=1000, max_hp=1000,
                           special_actions=(MonsterSpecialAction.COUNTER,))
        forecast = BattleForecast(self.snapshot(ally, enemy), 0)
        forecast.roll = lambda *args: 0.0
        before = forecast.order
        forecast.physical(forecast.actors[0], AutoAction(BattleCommand.ATTACK, (5,)))
        self.assertLess(forecast.actors[0].hp, 100)
        self.assertIs(forecast.order, before)
        self.assertEqual(forecast.turns[5], 0)

    def test_monster_counter_forecast_skips_hit_that_clears_sleep_or_confusion(self):
        ally = replace(self.specs[0], hp=100, max_hp=100)
        for condition in ("sleeping", "confused"):
            with self.subTest(condition=condition):
                enemy = self.enemy(
                    attack=10, hp=1000, max_hp=1000,
                    special_actions=(MonsterSpecialAction.COUNTER,), **{condition: 2},
                )
                forecast = BattleForecast(self.snapshot(ally, enemy), 0)
                forecast.roll = lambda *_args: 0.0

                forecast.physical(forecast.actors[0], AutoAction(BattleCommand.ATTACK, (5,)))

                self.assertLess(forecast.actors[5].hp, 1000)
                self.assertEqual(getattr(forecast.actors[5], condition), 0)
                self.assertEqual(forecast.actors[0].hp, 100)

    def test_forecast_left_hand_hit_does_not_restore_cancelled_monster_counter(self):
        enemy = self.enemy(hp=1000, max_hp=1000, special_actions=(MonsterSpecialAction.COUNTER,))
        for effect, condition in ((AdditionalEffect.SLEEP, "sleeping"),
                                  (AdditionalEffect.CONFUSE, "confused")):
            with self.subTest(condition=condition):
                ally = replace(
                    self.specs[0], hp=500, max_hp=500, skills=("Dual-Wield",),
                    weapons=(AutoWeapon(100, 100, effect=effect), AutoWeapon(100, 100)),
                )
                forecast = BattleForecast(self.snapshot(ally, enemy), 0)
                forecast.roll = Mock(return_value=0.0)

                with patch.object(forecast, "apply_extra", wraps=forecast.apply_extra) as extra:
                    forecast.physical(forecast.actors[0], AutoAction(BattleCommand.ATTACK, (5,)))

                extra.assert_called_once_with(forecast.actors[0], forecast.actors[5], effect, roll_target=5)
                self.assertEqual(getattr(forecast.actors[5], condition), 0)
                self.assertEqual(forecast.actors[0].hp, ally.hp)

    def test_rear_defender_promoted_by_previous_iai_target_can_counter(self):
        ally = replace(self.specs[0], hp=100, max_hp=100)
        front = self.enemy(hp=1, max_hp=1)
        rear = self.enemy(number=6, front=False, attack=10, hp=1000, max_hp=1000,
                          special_actions=(MonsterSpecialAction.COUNTER,))
        forecast = BattleForecast(self.snapshot(ally, front, rear), 0)
        forecast.roll = lambda *args: 0.0
        forecast.physical(forecast.actors[0], AutoAction(BattleCommand.ATTACK, (5, 6)))
        self.assertFalse(forecast.actors[5].is_alive)
        self.assertTrue(forecast.actors[6].front)
        self.assertLess(forecast.actors[0].hp, 100)

    def test_party_counter_forecast_skips_hit_that_clears_sleep_or_confusion(self):
        attacker = self.enemy(hp=1, max_hp=1, attack=30)
        for condition in ("sleeping", "confused"):
            with self.subTest(condition=condition):
                defender = replace(
                    self.specs[0], hp=500, max_hp=500, skills=("Retaliate",),
                    retaliate_rate_multiplier=1, **{condition: 2},
                )
                forecast = BattleForecast(self.snapshot(attacker, defender, active=5), 0)
                forecast.roll = lambda *_args: 0.0

                forecast.enemy_turn(forecast.actors[5])

                self.assertLess(forecast.actors[0].hp, 500)
                self.assertEqual(getattr(forecast.actors[0], condition), 0)
                self.assertEqual(forecast.actors[5].hp, 1)

    def test_forecast_second_strike_does_not_restore_cancelled_party_counter(self):
        defender = replace(
            self.specs[0], hp=500, max_hp=500, skills=("Retaliate",), retaliate_rate_multiplier=1,
        )
        for effect, condition in ((AdditionalEffect.SLEEP, "sleeping"),
                                  (AdditionalEffect.CONFUSE, "confused")):
            with self.subTest(condition=condition):
                attacker = self.enemy(
                    hp=1000, max_hp=1000, attack=60, hit=100, additional_effects=(effect,),
                    special_actions=(MonsterSpecialAction.DOUBLE_ATTACK,),
                )
                forecast = BattleForecast(self.snapshot(attacker, defender, active=5), 0)
                # The second strike lands without a critical hit or additional effect.
                forecast.roll = lambda _actor, _target, slot, *_args: 0.99 if slot in (8, 9) else 0.0

                with patch.object(forecast, "apply_extra", wraps=forecast.apply_extra) as extra:
                    forecast.enemy_turn(forecast.actors[5])

                extra.assert_called_once_with(forecast.actors[5], forecast.actors[0], effect)
                self.assertEqual(getattr(forecast.actors[0], condition), 0)
                self.assertEqual(forecast.actors[5].hp, attacker.hp)

    def test_party_counter_forecast_skips_hit_while_focusing(self):
        attacker = self.enemy(hp=1, max_hp=1, attack=30)
        defender = replace(
            self.specs[0], hp=500, max_hp=500, skills=("Focus", "Retaliate"), focus=5,
        )
        forecast = BattleForecast(self.snapshot(attacker, defender, active=5), 0)
        forecast.roll = lambda *_args: 0.0

        forecast.enemy_turn(forecast.actors[5])

        self.assertLess(forecast.actors[0].hp, 500)
        self.assertEqual(forecast.actors[0].focus, 5)
        self.assertEqual(forecast.actors[5].hp, 1)

    def test_party_counter_forecast_damages_original_attacker_without_using_own_turn(self):
        member = self.party[0]
        with patch.object(member, "skills", [load_mock_skills()["Retaliate"]]):
            defender = AutoCombatant.from_member(member, 0, front=True, spells=())
        self.assertIn("Retaliate", defender.skills)
        defender = replace(defender, hp=500, max_hp=500, silenced=2, defending=True)
        attacker = self.enemy(
            hp=1, max_hp=1, hit=0,
            special_actions=(MonsterSpecialAction.COUNTER,),
        )
        forecast = BattleForecast(self.snapshot(attacker, defender, active=5), 0)
        forecast.roll = lambda *_args: 0.0
        forecast.enemy_turn(forecast.actors[5])
        self.assertEqual(forecast.actors[5].hp, 0)
        self.assertEqual(forecast.actors[0].hp, 500)
        self.assertTrue(forecast.actors[0].defending)
        self.assertEqual(forecast.actors[0].silenced, 2)
        self.assertEqual(forecast.turns[0], 0)
        self.assertEqual(forecast.order.actors, (0,))

    def test_party_counter_forecast_uses_the_stacked_rate(self):
        member = self.party[0]
        helm = replace(self.items["IRON HELM"], special=ItemSpecial.RETALIATE)
        equipment = member.equipment.replaced({EquipmentSlot.HEAD: helm})
        necklace = replace(self.items["CURSED NECKLACE"], special=ItemSpecial.ENHANCE)
        enhanced = member.equipment.replaced({EquipmentSlot.HEAD: necklace})
        retaliate = load_mock_skills()["Retaliate"]
        for skills, equipped, expected_hp in (
            ([retaliate], member.equipment, 1),
            ([], equipment, 1),
            ([retaliate], equipment, 0),
            ([], enhanced, 1),
            ([retaliate], enhanced, 0),
        ):
            with self.subTest(learned=bool(skills), special=equipped.item_at(EquipmentSlot.HEAD)):
                with patch.object(member, "skills", skills), patch.object(
                    member, "equipment", equipped,
                ):
                    defender = AutoCombatant.from_member(member, 0, front=True, spells=())
                attacker = self.enemy(hp=1, max_hp=1, hit=0, agility=defender.agility)
                forecast = BattleForecast(self.snapshot(attacker, defender, active=5), 0)
                forecast.roll = lambda _actor, _target, slot, *_args: 0.3 if slot == 16 else 0.0

                forecast.enemy_turn(forecast.actors[5])

                self.assertEqual(forecast.actors[5].hp, expected_hp)


if __name__ == "__main__":
    unittest.main()
