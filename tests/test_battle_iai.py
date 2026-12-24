from __future__ import annotations

import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, patch

from tests.game_data_fixtures import (
    FIXTURE_DIR,
    load_fixture_records,
    load_fixture_texts,
    load_mock_items,
    load_mock_party,
    load_mock_skills,
)

from attack_pose import load_attack_poses
from auto_battle_model import AutoAction
from auto_battle_simulation import BattleForecast
from battle_commands import BattleCommand
from battle_physical import PhysicalAttackResult, member_physical_attack, resolve_physical_attack
from input import InputButton, InputState
from localization import Localizer
from member import EquipmentSlot, FormationRow
from monster import MonsterSpecialAction
from monster_ai import MonsterAction, MonsterAreaAttackCooldown, monster_action_candidates
from scenes.battle import (
    ATTACK_DAMAGE_POPUP_DELAY_FRAME_COUNT,
    ATTACK_HIT_FRAME_COUNT,
    ATTACK_POSE_RAISE_FRAME_COUNT,
    BATTLE_POPUP_FRAME_COUNT,
    BattleMonster,
    BattlePhase,
    BattleScene,
    BattleTimedPopup,
    IAI_GAUGE_ADJUSTMENT,
    MISSED_ACTION_RETURN_WAIT_FRAME_COUNT,
)
from state import Language
from tests.test_auto_battle import AutoBattleFixtures
from tests.test_battle_monster_spells import spell_scene
from ui import Window


class IaiBattleTest(unittest.TestCase):
    def test_auto_iai_uses_all_target_scene_path(self) -> None:
        scene = BattleScene.__new__(BattleScene)
        scene._remember_active_command = Mock()
        scene._begin_attack_target_selection = Mock(return_value=True)
        scene.target_cursor = Mock()

        scene._execute_auto_action(AutoAction(BattleCommand.IAI, (5, 6)))

        scene._begin_attack_target_selection.assert_called_once_with(
            command=BattleCommand.IAI
        )
        scene.target_cursor.select_key.assert_not_called()

    def test_iai_target_selection_marks_all_enemies_and_can_cancel(self) -> None:
        items = load_mock_items()
        skills = load_mock_skills()
        member = load_mock_party(items, skills, character_keys=("Fiora",))[0]
        member.equipment = member.equipment.replaced(
            {EquipmentSlot.RIGHT: items["KATANA"]}
        )
        member.formation_row = FormationRow.FRONT
        scene = BattleScene.__new__(BattleScene)
        scene.active_party_index = 0
        scene.party = (member,)
        scene.monsters = (
            SimpleNamespace(is_alive=True, is_front_row=False),
            SimpleNamespace(is_alive=False, is_front_row=False),
            SimpleNamespace(is_alive=True, is_front_row=True),
        )
        scene.target_cursor = Mock(
            targets=tuple(SimpleNamespace(key=index) for index in range(3))
        )
        scene.target_window = Mock()
        scene.command_cursor = Mock()
        scene._begin_action_motion = Mock()
        scene._begin_action_return = Mock()
        scene._show_battle_popup = Mock()
        scene._refresh_monster_name_colors = Mock()
        cursors = (Mock(), Mock())
        scene._make_all_target_cursors = Mock(return_value=cursors)

        self.assertTrue(scene._begin_attack_target_selection(command=BattleCommand.IAI))
        self.assertEqual(scene.selectable_target_indexes, (0, 2))
        self.assertIsNone(scene.selected_target_index)
        self.assertIs(scene.phase, BattlePhase.TARGET)
        self.assertFalse(scene.target_cursor.active)
        self.assertEqual(scene.all_target_cursors, cursors)
        scene._begin_action_motion.assert_called_once_with(use_cast_pose=False, jump=False)
        scene._update_target_selection(InputState())
        for cursor in cursors:
            cursor.update.assert_called_once()

        scene._update_target_selection(InputState(cancel=InputButton(triggered=True)))
        self.assertIs(scene.phase, BattlePhase.COMMAND)
        self.assertEqual(scene.all_target_cursors, ())
        scene._begin_action_return.assert_called_once()
        scene._show_battle_popup.assert_not_called()

    def test_back_row_short_range_iai_cannot_select_targets_or_execute(self) -> None:
        items = load_mock_items()
        member = load_mock_party(
            items, load_mock_skills(), character_keys=("Fiora",)
        )[0]
        member.equipment = member.equipment.replaced(
            {EquipmentSlot.RIGHT: items["KATANA"]}
        )
        member.formation_row = FormationRow.BACK
        scene = BattleScene.__new__(BattleScene)
        scene.active_party_index = 0
        scene.party = (member,)
        scene.monsters = (SimpleNamespace(is_alive=True, is_front_row=True),)
        scene.selectable_target_indexes = (0,)
        scene.selected_command = BattleCommand.IAI

        self.assertFalse(scene._begin_attack_target_selection(command=BattleCommand.IAI))
        self.assertFalse(scene._begin_attack_presentation())

        # A temporary front-row promotion must override the saved formation.
        scene.temporary_front_party_indexes = {0}
        self.assertEqual(
            scene._active_member_attack_targets(command=BattleCommand.IAI), (0,)
        )

        # Surprise can put a normally front-row member in the back row.
        scene.temporary_front_party_indexes = set()
        member.formation_row = FormationRow.FRONT
        scene.surprise_original_front_rows = {0: True}
        scene.surprise_front_party_indexes = set()
        self.assertFalse(scene._begin_attack_target_selection(command=BattleCommand.IAI))
        self.assertFalse(scene._begin_attack_presentation())

    def test_iai_uses_katana_poses_and_hits_every_enemy_at_sixty_percent(self) -> None:
        items = load_mock_items()
        skills = load_mock_skills()
        member = load_mock_party(items, skills, character_keys=("Fiora",))[0]
        member.equipment = member.equipment.replaced(
            {EquipmentSlot.RIGHT: items["KATANA"]}
        )
        member.skills.append(skills["Iai"])

        def monster(*, front: bool, confused: int = 0) -> SimpleNamespace:
            state = SimpleNamespace(hp=999, sleeping=0, confused=confused)
            state.take_damage = lambda amount: setattr(state, "hp", state.hp - amount)
            return SimpleNamespace(
                is_alive=True,
                is_front_row=front,
                state=state,
                combat_stats=SimpleNamespace(evasion=0),
                effective_defense=0,
                weaknesses=frozenset(),
                resistances=frozenset(),
                key="Coyote",
                level=1,
            )

        scene = BattleScene.__new__(BattleScene)
        scene.active_party_index = 0
        scene.action_party_index = 0
        scene.party = (member,)
        scene.monsters = (monster(front=False), monster(front=True, confused=2))
        scene.progression = Mock()
        scene.selectable_target_indexes = (0, 1)
        scene.selected_command = BattleCommand.IAI
        scene.hidden_party_indexes = set()
        scene.attack_poses = load_attack_poses(
            FIXTURE_DIR / "effects" / "attack_poses.json"
        )
        scene.target_cursor = Mock()
        scene.command_window = Mock()
        scene.texts = load_fixture_texts()
        scene.localizer = Localizer(Language.JAPANESE)
        font = Mock()
        font.text_width.side_effect = lambda text: len(text) * 8
        scene.action_popup_window = Window(0, 0, 4, 7, font=font)
        scene.battle_popup = BattleTimedPopup()
        scene._refresh_monster_name_colors = Mock()
        scene._resolve_member_attack_additional_effects = Mock(return_value=((), None))

        result = PhysicalAttackResult(True, 12, 100.0, 100.0)
        with (
            patch("scenes.battle.random.randint", return_value=99),
            patch("scenes.battle.resolve_physical_attack", return_value=result) as resolver,
        ):
            self.assertTrue(scene._begin_attack_presentation())

        popup = scene.action_popup_window
        self.assertEqual([entry.text for entry in popup.texts], ["いあい"])
        self.assertEqual((popup.x + popup.width, popup.y), (64, 0))
        self.assertEqual(scene.battle_popup.frames_remaining, BATTLE_POPUP_FRAME_COUNT)
        scene.progression.record_hp_growth_participation.assert_called_once_with(member)
        expected_attack = member_physical_attack(
            member.battle_stats.attack_right * 60 // 100,
            member.adjusted_abilities.strength,
            member.weapon_level(items["KATANA"]),
            member.internal_level,
        )
        self.assertEqual([call.kwargs["attack"] for call in resolver.call_args_list],
                         [expected_attack, expected_attack])
        first, second = (call.kwargs for call in resolver.call_args_list)
        self.assertFalse(first["target_incapacitated"])
        self.assertTrue(second["target_incapacitated"])
        self.assertEqual(second["critical_roll"], 99)
        self.assertEqual(scene.action_gauge_adjustment, IAI_GAUGE_ADJUSTMENT)
        self.assertIs(scene.phase, BattlePhase.ATTACK_PRESENTATION)
        self.assertEqual(
            tuple(strike.target_index for strike in scene.attack_presentation.strikes),
            (0, 1),
        )
        self.assertEqual(
            tuple(pose.branch for pose in scene.attack_presentation.strikes[0].poses),
            ("5", "6"),
        )
        self.assertEqual(
            tuple(strike.hit_start_frame for strike in scene.attack_presentation.strikes),
            (ATTACK_POSE_RAISE_FRAME_COUNT, ATTACK_POSE_RAISE_FRAME_COUNT + 2),
        )
        self.assertEqual(
            tuple(strike.pose_end_frame for strike in scene.attack_presentation.strikes),
            (13, 13),
        )
        first, second = scene.attack_presentation.strikes
        scene.attack_presentation.elapsed_frame = second.hit_start_frame - 1
        self.assertEqual(scene.attack_presentation.pose.branch, "5")
        scene.attack_presentation.elapsed_frame = second.hit_start_frame
        self.assertEqual(scene.attack_presentation.pose.branch, "6")
        popup_start = first.hit_start_frame + ATTACK_DAMAGE_POPUP_DELAY_FRAME_COUNT
        self.assertEqual(first.damage_popup_elapsed_frame(popup_start), 0)
        self.assertEqual(second.damage_popup_elapsed_frame(popup_start), -2)
        scene.attack_presentation.elapsed_frame = 2
        with patch("scenes.battle.play_se") as sound:
            scene._update_attack_presentation()
            self.assertEqual(
                tuple(enemy.state.hp for enemy in scene.monsters), (987, 999)
            )
            sound.assert_not_called()
            scene._update_attack_presentation()
            sound.assert_not_called()
            scene._update_attack_presentation()
        sound.assert_called_once()
        self.assertEqual(tuple(enemy.state.hp for enemy in scene.monsters), (987, 987))

        scene.action_returning = False
        scene.action_offset_x = 16
        scene.action_forward_jump = True
        scene._begin_action_return = Mock()
        while scene.attack_presentation.elapsed_frame < 13:
            scene._update_attack_presentation()
        scene._begin_action_return.assert_called_once_with(jump=True)

        scene.action_returning = True
        self.assertEqual(scene._party_attack_pose(0).branch, "6")
        scene.action_offset_x = 0
        self.assertIsNone(scene._party_attack_pose(0))


class MonsterIaiBattleTest(unittest.TestCase):
    def test_candidate_uses_attacker_row_and_area_attack_cooldown(self) -> None:
        for front, ranged, has_targets, permits, expected in (
            (True, False, True, True, True),
            (False, False, True, True, False),
            (False, True, True, True, True),
            (True, False, False, True, False),
            (True, False, True, False, False),
        ):
            with self.subTest(front=front, ranged=ranged, has_targets=has_targets, permits=permits):
                specials = (MonsterSpecialAction.IAI,)
                if ranged:
                    specials += (MonsterSpecialAction.RANGED_ATTACK,)
                candidates = monster_action_candidates(
                    special_actions=specials, is_front_row=front, can_attack=False,
                    can_charge=False, spell_keys=(), escape_eligible=False,
                    can_iai=has_targets, allow_area_attacks=permits,
                )
                self.assertEqual(MonsterAction.IAI in candidates, expected)

    def test_monster_iai_staggers_both_rows_and_plays_one_slash(self) -> None:
        record = load_fixture_records("monsters.json")[0]
        actor = BattleMonster.from_record(
            record | {"special": "連居", "spells": "", "attack": 63, "hit": 75, "int": 3},
            is_front_row=True,
        )
        self.assertEqual(
            actor.special_actions, (MonsterSpecialAction.DOUBLE_ATTACK, MonsterSpecialAction.IAI),
        )
        actor.state.action_rotation_index = 0
        scene = spell_scene(actor)
        scene.timeline = (actor,)
        scene.command_window = Mock()
        scene.monster_attack_target_index = None
        scene.monster_blink_frames_remaining = 0
        scene.defending_party_indexes = set()
        scene.action_gauge_adjustment = 0
        scene._complete_current_turn = Mock()
        scene._show_monster_action_message = Mock()
        front, back = scene.party
        front.formation_row = FormationRow.FRONT
        back.formation_row = FormationRow.BACK
        initial_hp = front.hp, back.hp
        scene.cover_target_by_party_index = {0: 1}

        with (
            patch("scenes.battle.random.randint", side_effect=[0, 99]) as roll,
            patch("scenes.battle.play_se") as sound,
        ):
            scene._update_monster_action()
            self.assertIs(scene.monster_action, MonsterAction.IAI)
            self.assertIs(scene.phase, BattlePhase.ACTION_PRESENTATION)
            presentation = scene.action_presentation
            self.assertEqual(presentation.target_result_frames, {("ally", 0): 3, ("ally", 1): 5})
            self.assertTrue(presentation.monster_physical_results[0].is_hit)
            self.assertFalse(presentation.monster_physical_results[1].is_hit)
            for _ in range(3):
                scene._update_action_presentation()
            expected = resolve_physical_attack(
                attack=37, hit=75, target_defense=front.battle_stats.defense,
                target_evasion=front.battle_stats.evasion, hit_roll=0, attacker_is_monster=True,
            )
            self.assertEqual((front.hp, back.hp), (initial_hp[0] - expected.damage, initial_hp[1]))
            self.assertEqual(len(scene.spell_damage_popups), 1)
            sound.assert_not_called()
            for _ in range(2):
                scene._update_action_presentation()
            self.assertTrue(scene.spell_damage_popups[1].is_miss)
            self.assertEqual(back.hp, initial_hp[1])
            sound.assert_called_once()
            for _ in range(presentation.post_effect_wait_frame_count - 5):
                scene._update_action_presentation()

        self.assertIsNone(scene.action_presentation)
        self.assertEqual(roll.call_count, 2)
        scene._complete_current_turn.assert_called_once()
        scene._show_monster_action_message.assert_called_once_with("battle.command.iai")
        self.assertEqual(scene.action_gauge_adjustment, -32)

    def test_all_missed_iai_keeps_area_cooldown_and_waits(self) -> None:
        record = load_fixture_records("monsters.json")[0]
        actor = BattleMonster.from_record(
            record | {"special": "居", "spells": "", "int": 2, "hit": 0},
            is_front_row=True,
        )
        scene = spell_scene(actor)
        scene.monster_action = MonsterAction.IAI
        scene.hidden_party_indexes = {0}
        scene.defending_party_indexes = set()
        scene.action_gauge_adjustment = 0
        with patch("scenes.battle.random.randint", return_value=99) as roll:
            scene._begin_monster_iai(actor)
        roll.assert_called_once()
        presentation = scene.action_presentation
        self.assertEqual(set(presentation.target_result_frames), {("ally", 1)})
        self.assertFalse(presentation.monster_physical_results[0].is_hit)
        self.assertEqual(
            presentation.post_effect_wait_frame_count,
            ATTACK_POSE_RAISE_FRAME_COUNT + ATTACK_HIT_FRAME_COUNT
            + MISSED_ACTION_RETURN_WAIT_FRAME_COUNT,
        )
        self.assertEqual(scene._monster_area_attack_cooldown, MonsterAreaAttackCooldown(0))


class MonsterIaiForecastTest(AutoBattleFixtures, unittest.TestCase):
    def test_forecast_hits_both_visible_rows_once_and_delays_enemy(self) -> None:
        front = replace(self.specs[0], agility=20, defense=0, evasion=0)
        back = replace(self.specs[1], front=False, agility=20, defense=0, evasion=0)
        hidden = replace(self.specs[2], hidden=True)
        enemy = self.enemy(
            attack=81, hit=100, intelligence=2,
            special_actions=(MonsterSpecialAction.IAI, MonsterSpecialAction.DOUBLE_ATTACK),
        )
        forecast = BattleForecast(self.snapshot(enemy, front, back, hidden, active=5), 0)
        forecast.roll = Mock(side_effect=lambda actor, target, purpose: 0.9 if purpose == 0 else 0.0)
        with patch.object(forecast, "advance", wraps=forecast.advance) as advance:
            forecast.enemy_turn(forecast.actors[5])

        self.assertEqual(
            tuple(spec.hp - forecast.actors[spec.number].hp for spec in (front, back, hidden)),
            (58, 58, 0),
        )
        self.assertEqual(forecast.monster_area_attack_cooldown, MonsterAreaAttackCooldown(5))
        advance.assert_called_once_with(forecast.actors[5], -32)


if __name__ == "__main__":
    unittest.main()
