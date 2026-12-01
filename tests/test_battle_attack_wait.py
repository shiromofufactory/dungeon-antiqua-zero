from __future__ import annotations

import unittest
from unittest.mock import Mock, patch

from tests.game_data_fixtures import load_mock_skills
from auto_battle_model import AutoAction, AutoCombatant
from auto_battle_simulation import BattleForecast
from battle_commands import BattleCommand
from battle_physical import PhysicalAttackResult
from member import EquipmentSlot, FormationRow
from tests.test_auto_battle import AutoBattleFixtures
from tests.test_battle_monster_spells import spell_scene, spellcaster


class AttackWaitTest(AutoBattleFixtures, unittest.TestCase):
    def test_wait_is_reduced_once_for_weapons_that_attack_even_on_a_miss(self):
        for front, right_key, left_key, command, adjustment, strikes in (
            (True, "FALCON DAGGER", None, BattleCommand.ATTACK, 16, 1),
            (True, "FALCON DAGGER", "FALCON DAGGER", BattleCommand.ATTACK, 16, 2),
            (True, "FALCON DAGGER", None, BattleCommand.AIM, 0, 1),
            (False, "FLAIL", "FALCON DAGGER", BattleCommand.ATTACK, 0, 1),
            (False, "FALCON DAGGER", None, BattleCommand.AMBUSH, 16, 1),
            (True, "FALCON DAGGER", None, BattleCommand.FOCUS, 16, 1),
        ):
            with self.subTest(front=front, right=right_key, left=left_key, command=command):
                scene = spell_scene(spellcaster(magic=0, spell_key="FIRE1"))
                member = scene.party[0]
                member.formation_row = FormationRow.FRONT if front else FormationRow.BACK
                member.skills.append(load_mock_skills()["Dual-Wield"])
                member.equipment = member.equipment.replaced({
                    EquipmentSlot.RIGHT: self.items[right_key],
                    EquipmentSlot.LEFT: self.items[left_key] if left_key else None,
                })
                scene.selected_command = command
                scene.target_cursor = Mock()
                scene.command_window = Mock()
                scene._refresh_monster_name_colors = Mock()
                scene._command_label = Mock(return_value="ねらう")
                scene._show_battle_popup = Mock()
                scene._party_member_is_front_row = Mock(return_value=front)
                with patch(
                    "scenes.battle.resolve_physical_attack",
                    return_value=PhysicalAttackResult(False, 0, 100, -1),
                ):
                    self.assertTrue(scene._start_member_attack(0, 0))
                    self.assertEqual(len(scene.attack_presentation.strikes), strikes)
                    self.assertEqual(scene.action_gauge_adjustment, adjustment)
                    scene.action_gauge_adjustment = -3
                    self.assertTrue(scene._start_member_attack(0, 0, is_counter=True))
                    self.assertEqual(scene.action_gauge_adjustment, -3)

                spec = AutoCombatant.from_member(member, 0, front=front, spells=())
                forecast = BattleForecast(self.snapshot(spec, self.enemy()), 0)
                with patch.object(forecast, "advance", wraps=forecast.advance) as advance:
                    if command is BattleCommand.FOCUS:
                        forecast.actors[0].focus = 5
                        forecast.step({})
                    else:
                        forecast.execute(0, AutoAction(command, (5,)))
                advance.assert_called_once_with(forecast.actors[0], adjustment)
