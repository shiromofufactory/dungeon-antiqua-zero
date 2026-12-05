from __future__ import annotations

import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from tests.game_data_fixtures import load_mock_items
from auto_battle_simulation import BattleForecast
from battle_commands import BattleCommand
from battle_magic import SpellDamageResult, resolve_attack_spell
from member import EquipmentSlot
from monster import MonsterTribe
from resistance import ResistanceType
from scenes.battle import BattleItemCandidate, BattlePhase
from spell import Spell
from spell_effect import SpellEffectDefinition
from tests.test_auto_battle import AutoBattleFixtures
from tests.test_battle_monster_spells import spell_scene, spellcaster


HEAVENGATE = Spell.from_record({
    "name_en": "HEAVENGATE", "type": "sacred", "lv": 8, "mp": 5,
    "on_camp": 0, "on_battle": 1, "to_enemy": 1, "to_all": 1,
    "attr": "", "race": "UNDEAD", "action": "HEAVENGATE", "intensity": 0, "rate": 10,
})


class HeavengateTest(unittest.TestCase):
    def test_eligibility_and_success_threshold(self):
        prohibited_roll = Mock(side_effect=AssertionError("unexpected roll"))
        death = frozenset({ResistanceType.DEATH})
        miss = SpellDamageResult(0, is_miss=True)
        for tribe, boss, roll, expected in (
            (MonsterTribe.UNDEAD, False, 11, SpellDamageResult(50, instant_death=True)),
            (MonsterTribe.UNDEAD, False, 12, miss),
            (MonsterTribe.UNDEAD, True, None, miss),
            (MonsterTribe.GOBLIN, False, None, miss),
            (None, False, None, miss),
        ):
            with self.subTest(tribe=tribe, boss=boss, roll=roll):
                self.assertEqual(resolve_attack_spell(
                    HEAVENGATE, spell_modifier=14, target_hp=50, target_spell_defense=10,
                    target_tribe=tribe, target_is_boss=boss, target_weaknesses=death,
                    target_resistances=death, roll_damage=prohibited_roll,
                    roll_status=prohibited_roll if roll is None else lambda: roll,
                ), expected)

    def test_spell_and_equipped_weapon_banish_at_shared_impact_and_register_defeats(self):
        spell = HEAVENGATE
        effect = SpellEffectDefinition.from_record(spell.key, {
            "kind": "target_sprite", "image_id": "effects/spells64", "row": 0,
            "frame_count": 2, "frames_per_pattern": 4, "flash_color": None,
            "offset": {"ally": [0, 0], "enemy": [0, 0]}, "se_id": "spell_heavengate",
        })
        rod = replace(load_mock_items()["ROD of SILENCE"], use_spell_key=spell.key)
        for use_weapon in (False, True):
            with self.subTest(use_weapon=use_weapon):
                monsters = tuple(spellcaster(magic=0, spell_key=spell.key) for _ in range(4))
                monsters[0].tribe = monsters[1].tribe = monsters[2].tribe = MonsterTribe.UNDEAD
                monsters[2].boss_type = 2
                monsters[3].tribe = MonsterTribe.GOBLIN
                scene = spell_scene(monsters[0])
                scene.monsters = monsters
                scene.spells[spell.key] = spell
                scene.spell_effects = {spell.key: effect}
                scene.spell_effect_renderer = Mock()
                scene.phase = BattlePhase.ACTION_TARGET
                scene.active_party_index = 0
                scene.action_targets_enemy = scene.action_targets_all = True
                scene.selectable_target_indexes = (0, 1, 2, 3)
                scene.pending_spell = None if use_weapon else spell
                scene.pending_item_candidate = (
                    BattleItemCandidate(rod, EquipmentSlot.RIGHT) if use_weapon else None
                )
                scene.target_cursor = Mock()
                scene.party_target_cursor = None
                scene._refresh_monster_name_colors = Mock()
                scene._show_item_use_message = Mock()
                scene._begin_monster_deaths = Mock()
                caster = scene.party[0]
                caster.mp = spell.mp
                if use_weapon:
                    caster.equipment = caster.equipment.replaced({EquipmentSlot.RIGHT: rod})

                with (
                    patch("scenes.battle.random.randint", return_value=0) as roll,
                    patch("scenes.battle.play_se"),
                ):
                    self.assertTrue(scene._confirm_action_target_selection())
                    presentation = scene.action_presentation
                    self.assertEqual(roll.call_count, 2)
                    self.assertEqual(
                        [(e.target_index, e.start_frame) for e in presentation.spell_effects],
                        [(0, 0), (1, 0)],
                    )
                    impact = presentation.target_result_frames["enemy", 0]
                    self.assertEqual(impact, presentation.target_result_frames["enemy", 1])
                    for _ in range(impact - 1):
                        scene._update_action_presentation()
                    self.assertTrue(all(monster.is_alive for monster in monsters))
                    scene._update_action_presentation()
                    self.assertEqual([monster.is_alive for monster in monsters], [False, False, True, True])
                    self.assertEqual([popup.is_miss for popup in scene.spell_damage_popups], [True, True])
                    for _ in range(effect.total_frames + presentation.post_effect_wait_frame_count - impact):
                        scene._update_action_presentation()

                scene._begin_monster_deaths.assert_called_once_with([0, 1])
                self.assertEqual(caster.mp, spell.mp if use_weapon else 0)


class HeavengateForecastTest(AutoBattleFixtures, unittest.TestCase):
    def test_uses_known_tribe_and_resolves_reflection_at_the_recipient(self):
        spell = HEAVENGATE
        member = self.specs[0]
        undead = self.enemy(tribe=MonsterTribe.UNDEAD)
        reflected = replace(undead, number=6, key="enemy:6")
        unknown = self.enemy(7, tribe=None, known_fields=frozenset())
        boss = self.enemy(8, tribe=MonsterTribe.UNDEAD, is_boss=True)
        snapshot = self.snapshot(member, undead, reflected, unknown, boss)
        forecast = BattleForecast(replace(snapshot, spells=(spell,)), 0)
        caster = forecast.actors[0]
        action, = forecast.effect_candidates(caster, BattleCommand.SPELL, spell)
        self.assertEqual(action.targets, (5, 6, 7, 8))
        forecast.spell_recipient = Mock(side_effect=lambda actor, target: (
            actor if target.spec.number == 6 else target
        ))
        forecast.roll = Mock(return_value=0.0)
        forecast.cast(caster, action)
        self.assertEqual(forecast.actors[5].hp, 0)
        for target in (member, reflected, unknown, boss):
            self.assertEqual(forecast.actors[target.number].hp, target.hp)

        snapshot = self.snapshot(member, unknown, boss)
        forecast = BattleForecast(replace(snapshot, spells=(spell,)), 0)
        self.assertEqual(forecast.effect_candidates(forecast.actors[0], BattleCommand.SPELL, spell), ())
