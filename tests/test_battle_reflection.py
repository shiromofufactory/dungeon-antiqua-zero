from __future__ import annotations

import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from tests.game_data_fixtures import (
    effects_with_test_sounds,
    load_fixture_records,
    load_mock_items,
    load_mock_skills,
)

from auto_battle_model import AutoAction
from auto_battle_simulation import BattleForecast
from battle_commands import BattleCommand
from battle_magic import SpellAffinity, spell_reflection_chance
from event_flags import PARTY_MAGIC_BOOSTED
from item import ItemSpecial
from member import EquipmentSlot, FormationRow, Proficiency, ProficiencyAptitude, ProficiencyKind
from monster import MonsterSpecialAction
from monster_ai import MonsterAction
from scenes.battle import BattleCharacter, BattleItemCandidate, BattleMonster, BattlePhase, BattleScene
from spell_effect import SPELL_REFLECT_EFFECT_KEY
from state import SaveData
from systems import BattleProgression, EnemyProgressionData
from tests.test_auto_battle import AutoBattleFixtures
from tests.test_battle_monster_spells import spell_scene, spellcaster


class SpellReflectionSceneTest(unittest.TestCase):
    def make_scene(self, actor):
        scene = spell_scene(actor)
        scene.active_party_index = None
        scene.defending_party_indexes = set()
        scene.spell_effects = effects_with_test_sounds(SPELL_REFLECT_EFFECT_KEY, "SPARK")
        scene.spell_effect_renderer = Mock()
        scene._monster_base_position = Mock(return_value=(64, 64))
        scene._monster_draw_x = Mock(return_value=64)
        scene._release_palette_variant = Mock()
        scene._sync_unselectable_target_palette = Mock()
        scene._complete_current_turn = Mock()
        scene.timeline = (actor,)
        scene.target_cursor = Mock()
        scene.party_target_cursor = None
        scene._refresh_monster_name_colors = Mock()
        return scene

    def grant_reflect(self, scene, *indexes):
        skill = load_mock_skills()["Reflect"]
        for index in indexes:
            scene.party[index].skills = [skill]
            scene.defending_party_indexes.add(index)

    def test_magic_decay_follows_the_caster_through_reflection(self):
        items = load_mock_items()
        book = BattleItemCandidate(items["BOOK of FIRE"])
        wand = BattleItemCandidate(items["WAND of FIRE"], EquipmentSlot.RIGHT)
        consumable = BattleItemCandidate(replace(items["POTION"], use_spell_key=book.item.use_spell_key))
        spell_key = book.item.use_spell_key
        actor = spellcaster(magic=15, spell_key=spell_key)
        scene = self.make_scene(actor)
        scene.save_data = SaveData()
        scene.active_party_index = 0
        scene.party[0].internal_level = 60
        spell = scene.spells[spell_key]

        def damage(caster, *, reflected, item_candidate=None):
            scene.pending_item_candidate = item_candidate
            with (
                patch("scenes.battle.random.random", return_value=0.5),
                patch.object(scene, "_reflects_spell", return_value=reflected),
            ):
                scene._prepare_spell_presentation(spell, (0,), caster)
            presentation = scene.action_presentation
            results = presentation.damage_results or presentation.party_damage_results
            result, = results
            self.assertGreater(result.damage, 0)
            return result.damage

        for reflected in (False, True):
            with self.subTest(reflected=reflected):
                scene.save_data.event_flags.clear()
                base = damage(("ally", 0), reflected=reflected, item_candidate=consumable)
                enemy_damage = damage(("enemy", 0), reflected=reflected)
                for cleared in (False, True):
                    if cleared:
                        scene.save_data.event_flags.add(PARTY_MAGIC_BOOSTED)
                    self.assertEqual(damage(("enemy", 0), reflected=reflected), enemy_damage)
                    for candidate in (None, book, wand, consumable):
                        with self.subTest(cleared=cleared, item=candidate.item.key if candidate else None):
                            expected = base if cleared or candidate is consumable else base * 7 // 10
                            self.assertEqual(
                                damage(("ally", 0), reflected=reflected, item_candidate=candidate),
                                expected,
                            )

    def test_status_and_debuff_decay_use_original_caster_even_when_reflected(self):
        actor = spellcaster(magic=10, spell_key="SLOW")
        scene = self.make_scene(actor)
        scene.active_party_index = 0
        scene.party[0].internal_level = 80
        scene.save_data = SaveData()
        rod = load_mock_items()["ROD of SILENCE"]
        for key, field in (
            ("SLEEP", "sleep_results"), ("SLOW", "slow_results"), ("POISON1", "poison_results"),
        ):
            spell = replace(scene.spells[key], rate=15)
            for reflected in (False, True):
                stats = scene.party[0].battle_stats if reflected else actor.combat_stats
                scene._member_cast_modifier = Mock(return_value=stats.spell_resistance)
                equipped = BattleItemCandidate(replace(rod, use_spell_key=key), EquipmentSlot.RIGHT)
                for cleared in (False, True):
                    scene.save_data.event_flags = {PARTY_MAGIC_BOOSTED} if cleared else set()
                    scene._reflects_spell = Mock(return_value=reflected)
                    for candidate in (None, equipped):
                        with self.subTest(
                            spell=key, reflected=reflected, cleared=cleared, equipped=bool(candidate),
                        ):
                            scene.pending_item_candidate = candidate
                            with patch(
                                "scenes.battle.random.randint",
                                side_effect=lambda low, high: 9 if low == 0 else low,
                            ):
                                scene._prepare_spell_presentation(spell, (0,), ("ally", 0))
                            name = "party_" + field if reflected else field
                            result, = getattr(scene.action_presentation, name)
                            self.assertEqual(result.success, cleared)

    def test_group_spell_reflects_each_target_independently_with_one_caster_result(self):
        actor = spellcaster(magic=15, spell_key="SPARK")
        actor.state.max_hp = actor.state.hp = 200
        scene = self.make_scene(actor)
        self.grant_reflect(scene, 0, 1)
        party_hp = tuple(member.hp for member in scene.party)
        spell = scene.spells["SPARK"]

        with patch("scenes.battle.play_se") as sound:
            self.assertTrue(scene._begin_monster_spell(actor, spell))
            presentation = scene.action_presentation
            mirrors = presentation.spell_effects[:2]
            self.assertEqual(
                [(effect.target_side, effect.target_index, effect.start_frame)
                 for effect in mirrors],
                [("ally", 0, 0), ("ally", 1, 0)],
            )
            definition = mirrors[0].player.definition
            self.assertEqual(definition.spell_key, SPELL_REFLECT_EFFECT_KEY)
            returned = presentation.spell_effects[2]
            self.assertEqual((returned.target_side, returned.target_index), ("enemy", 0))
            result, = presentation.damage_results
            self.assertGreater(result.damage, 0)
            self.assertEqual(presentation.party_damage_results, ())
            self.assertEqual(actor.state.mp, actor.state.max_mp - spell.mp)

            impact = presentation.target_result_frames["enemy", 0]
            for _ in range(impact - 1):
                scene._update_action_presentation()
            self.assertEqual(actor.state.hp, actor.state.max_hp)
            scene._update_action_presentation()
            self.assertEqual(actor.state.hp, actor.state.max_hp - result.damage)
            self.assertEqual(tuple(member.hp for member in scene.party), party_hp)
            self.assertEqual(len(scene.spell_damage_popups), 1)
            self.assertEqual(sound.call_count, 2)

    def test_direct_and_returned_results_can_share_a_target_index(self):
        actor = spellcaster(magic=15, spell_key="SPARK")
        actor.state.max_hp = actor.state.hp = 200
        scene = self.make_scene(actor)
        self.grant_reflect(scene, 1)
        hp_before = tuple(member.hp for member in scene.party)

        with patch("scenes.battle.play_se"):
            scene._begin_monster_spell(actor, scene.spells["SPARK"])
            presentation = scene.action_presentation
            direct = presentation.target_result_frames["ally", 0]
            returned = presentation.target_result_frames["enemy", 0]
            self.assertLess(direct, returned)
            for _ in range(direct):
                scene._update_action_presentation()
            self.assertLess(scene.party[0].hp, hp_before[0])
            self.assertEqual(actor.state.hp, actor.state.max_hp)
            for _ in range(returned - direct):
                scene._update_action_presentation()
            self.assertLess(actor.state.hp, actor.state.max_hp)
            self.assertEqual(scene.party[1].hp, hp_before[1])

    def test_reflected_spell_portions_spend_charges_on_the_caster(self):
        actor = spellcaster(magic=15, spell_key="FREEZE2")
        actor.state.hp = actor.state.max_hp = 999
        scene = self.make_scene(actor)
        self.grant_reflect(scene, 0, 1)
        for member in scene.party:
            member.magic_shield_charges = 3
        spell = scene.spells["FREEZE2"]

        with patch("scenes.battle.play_se"), patch("scenes.battle.random.random", return_value=0.5):
            unshielded, = scene._resolve_spell_damage_results(spell, (0,), modifier=actor.magic)
            actor.state.magic_shield_charges = 1
            shielded, = scene._resolve_spell_damage_results(spell, (0,), modifier=actor.magic)
            self.assertTrue(scene._begin_monster_spell(actor, spell))
            presentation = scene.action_presentation
            reflected, = presentation.damage_results
            self.assertIs(shielded.affinity, SpellAffinity.RESIST)
            self.assertEqual(reflected.damage, shielded.damage + unshielded.damage)
            self.assertEqual(actor.state.magic_shield_charges, 1)
            for _ in range(presentation.target_result_frames["enemy", 0]):
                scene._update_action_presentation()

        self.assertEqual(actor.state.hp, 999 - reflected.damage)
        self.assertEqual(actor.state.magic_shield_charges, 0)
        self.assertEqual(tuple(member.magic_shield_charges for member in scene.party), (3, 3))

    def test_mirror_monster_uses_defend_and_returns_party_status_spell(self):
        record = next(row for row in load_fixture_records("monsters.json") if row["name_en"] == "ティエンルン")
        actor = BattleMonster.from_record(record, is_front_row=True)
        scene = self.make_scene(actor)
        scene.command_window = Mock()
        scene.monster_attack_target_index = None
        scene.monster_blink_frames_remaining = 0
        scene._show_monster_action_message = Mock()
        self.assertIn(MonsterSpecialAction.MIRROR, actor.special_actions)

        with patch("monster_ai.random.choice", return_value=MonsterAction.DEFEND) as choose:
            scene._update_monster_action()
        self.assertIn(MonsterAction.DEFEND, choose.call_args.args[0])
        self.assertTrue(actor.state.is_defending)
        self.assertEqual(actor.state.mp, actor.state.max_mp)
        scene._show_monster_action_message.assert_called_once_with("battle.command.defend")

        scene.active_party_index = 0
        scene.action_targets_enemy = True
        scene.action_targets_all = True
        scene.selectable_target_indexes = (0,)
        with patch("scenes.battle.play_se"), patch("scenes.battle.random.randint", return_value=2):
            scene._begin_action_presentation(scene.spells["SLEEP"])
            presentation = scene.action_presentation
            self.assertFalse(presentation.sleep_results)
            self.assertTrue(presentation.party_sleep_results[0].success)
            for _ in range(presentation.target_result_frames["ally", 0]):
                scene._update_action_presentation()
        self.assertEqual(scene.party[0].sleeping, 2)
        self.assertEqual(actor.state.sleeping, 0)
        actor.state.apply_sleep(2)
        self.assertFalse(scene._reflects_spell("enemy", 0))

    def test_int_two_and_five_filter_certain_reflection_before_single_target_draw(self):
        for intelligence, key in ((1, "CURSE"), (2, "CURSE"), (5, "PUNISH")):
            with self.subTest(intelligence=intelligence):
                actor = spellcaster(magic=10, spell_key=key)
                actor.intelligence = intelligence
                scene = self.make_scene(actor)
                self.grant_reflect(scene, 0)
                with (
                    patch("scenes.battle.random.randrange") as reflection_roll,
                    patch("scenes.battle.random.choice", side_effect=lambda targets: targets[0]) as choose,
                ):
                    self.assertEqual(scene._targetable_monster_spell_keys(actor), (key,))
                    self.assertEqual(
                        scene._monster_spell_candidates[key].targets,
                        (0, 1) if intelligence == 1 else (1,),
                    )
                    reflection_roll.assert_not_called()
                    if intelligence == 2:
                        choose.assert_called_once_with((1,))
                self.grant_reflect(scene, 1)
                expected = (key,) if intelligence == 1 else ()
                self.assertEqual(scene._targetable_monster_spell_keys(actor), expected)

    def test_mirror_shield_reflection_uses_proficiency_and_skill_needs_defense(self):
        scene = self.make_scene(spellcaster(magic=10, spell_key="FIRE1"))
        self.grant_reflect(scene, 0)
        scene.defending_party_indexes.clear()
        self.assertFalse(scene._reflects_spell("ally", 0))
        member = scene.party[0]
        scene.defending_party_indexes.add(0)
        with patch("scenes.battle.random.randrange") as roll:
            self.assertTrue(scene._reflects_spell("ally", 0))
            roll.assert_not_called()
        member.skills = []
        member.equipment = member.equipment.replaced({
            EquipmentSlot.LEFT: load_mock_items()["MIRROR SHIELD"],
        })
        for level in (1, 4, 8, 9):
            member.proficiencies[ProficiencyKind.SHIELD] = Proficiency(
                ProficiencyAptitude.FAVORED, level, 99,
            )
            for defending in (False, True):
                with self.subTest(level=level, defending=defending):
                    scene.defending_party_indexes = {0} if defending else set()
                    threshold = (21 + level) * (2 if defending else 1)
                    with patch("scenes.battle.random.randrange", side_effect=(threshold - 1, threshold)) as roll:
                        self.assertTrue(scene._reflects_spell("ally", 0))
                        self.assertFalse(scene._reflects_spell("ally", 0))
                        self.assertEqual(roll.call_args_list[0].args, (100,))

    def test_non_shield_reflection_keeps_fixed_rate(self):
        scene = self.make_scene(spellcaster(magic=10, spell_key="FIRE1"))
        items = load_mock_items()
        member = scene.party[0]
        member.proficiencies[ProficiencyKind.SHIELD] = Proficiency(ProficiencyAptitude.FAVORED, 9)
        member.equipment = member.equipment.replaced({
            EquipmentSlot.LEFT: items["IRON SHIELD"],
            EquipmentSlot.ARM: replace(items["IRON BANGLE"], special=ItemSpecial.REFLECT),
        })
        with patch("scenes.battle.random.randrange", side_effect=(24, 25)):
            self.assertTrue(scene._reflects_spell("ally", 0))
            self.assertFalse(scene._reflects_spell("ally", 0))
        self.assertEqual(spell_reflection_chance(
            defending=True, has_reflect=False, equipment_reflects=True,
        ), 50)

    def test_mirror_shield_records_hostile_spells_and_shares_attack_proficiency(self):
        items = load_mock_items()
        for roll, attack_order in (
            (0, None), (99, None), (0, "before"), (99, "after"),
        ):
            with self.subTest(roll=roll, attack_order=attack_order):
                actor = replace(spellcaster(magic=15, spell_key="SPARK"), level=7)
                scene = self.make_scene(actor)
                scene.progression = BattleProgression((EnemyProgressionData(7, 0, 1, 0),))
                wearer, ally = scene.party
                wearer.equipment = wearer.equipment.replaced({
                    EquipmentSlot.RIGHT: items["IRON SWORD"],
                    EquipmentSlot.LEFT: items["MIRROR SHIELD"],
                })
                ally.equipment = ally.equipment.replaced({
                    EquipmentSlot.RIGHT: None,
                    EquipmentSlot.LEFT: items["IRON SHIELD"],
                })
                for member in scene.party:
                    member.skills = []
                    member.proficiencies[ProficiencyKind.SHIELD] = Proficiency(
                        ProficiencyAptitude.NORMAL, 1,
                    )

                def attack():
                    scene._record_equipped_weapon_action(
                        0, (4,), weapon_slots=(EquipmentSlot.RIGHT,),
                        defeated_enemy_keys=("Target",), critical=True,
                    )

                if attack_order == "before":
                    attack()
                with (
                    patch("scenes.battle.play_se"),
                    patch("scenes.battle.random.randrange", return_value=roll),
                ):
                    self.assertTrue(scene._begin_monster_spell(actor, scene.spells["SPARK"]))
                self.assertEqual(bool(scene.action_presentation.damage_results), roll == 0)
                if attack_order == "after":
                    attack()

                scene.progression.settle_escape(SaveData(), scene.party)

                expected = 8 if attack_order is None else 24
                self.assertEqual(wearer.proficiency(ProficiencyKind.SHIELD).progress, expected)
                self.assertEqual(ally.proficiency(ProficiencyKind.SHIELD).progress, 0)

    def test_mirror_shield_turns_last_pending_member_when_reflecting_status_spell(self):
        actor = spellcaster(magic=20, spell_key="CONFUSION")
        scene = self.make_scene(actor)
        member = scene.party[0]
        member.equipment = member.equipment.replaced({
            EquipmentSlot.LEFT: load_mock_items()["MIRROR SHIELD"],
        })
        member.formation_row = FormationRow.BACK
        scene.party[1].formation_row = FormationRow.FRONT
        scene.surprise_active = True
        scene.surprise_pending_party_indexes = {0}
        scene.surprise_turned_party_indexes = {1}
        scene.surprise_original_front_rows = {0: False, 1: True}
        scene.surprise_front_party_indexes = {0}
        scene.surprise_temporary_front_party_indexes = set()
        scene.temporary_front_party_indexes = set()
        scene.command_cursor = Mock()
        scene.command_window = Mock()
        scene._refresh_party_text_colors = Mock()
        del scene._complete_current_turn

        with (
            patch("scenes.battle.play_se"),
            patch("scenes.battle.random.choice", return_value=0),
            patch("scenes.battle.random.randrange", return_value=0),
        ):
            self.assertTrue(scene._begin_monster_spell(actor, scene.spells["CONFUSION"]))
            self.assertEqual(scene._party_sprite_width(0, is_escaping=False), 16)
            self.assertFalse(scene.surprise_pending_party_indexes)
            self.assertTrue(scene._party_member_is_front_row(0))
            self.assertTrue(scene.surprise_active)
            for _ in range(150):
                if scene.action_presentation is None:
                    break
                scene._update_action_presentation()

        self.assertIs(scene.phase, BattlePhase.FORMATION)
        self.assertFalse(scene.surprise_active)
        self.assertFalse(scene._party_member_is_front_row(0))
        self.assertEqual(member.confused, 0)

    def test_enhanced_equipment_reflection_is_certain_with_defense_or_cover(self):
        items = load_mock_items()
        necklace = replace(items["CURSED NECKLACE"], special=ItemSpecial.ENHANCE)
        for command in (None, BattleCommand.DEFEND, BattleCommand.COVER):
            with self.subTest(command=command):
                scene = self.make_scene(spellcaster(magic=10, spell_key="FIRE1"))
                member = scene.party[0]
                member.skills = []
                member.equipment = member.equipment.replaced({EquipmentSlot.HEAD: necklace})
                self.assertFalse(scene._reflects_spell("ally", 0))
                member.equipment = member.equipment.replaced({
                    EquipmentSlot.LEFT: items["MIRROR SHIELD"],
                })
                member.proficiencies[ProficiencyKind.SHIELD] = Proficiency(ProficiencyAptitude.NORMAL, 1)
                scene.active_party_index = 0
                if command is BattleCommand.DEFEND:
                    self.assertTrue(scene._begin_defense())
                elif command is BattleCommand.COVER:
                    scene.selectable_party_target_indexes = (1,)
                    scene.selected_party_target_index = 1
                    self.assertTrue(scene._confirm_cover_target_selection())
                    self.assertEqual(scene.cover_target_by_party_index, {0: 1})

                with patch("scenes.battle.random.randrange", side_effect=(43, 44)) as roll:
                    self.assertTrue(scene._reflects_spell("ally", 0))
                    if command is None:
                        self.assertFalse(scene._reflects_spell("ally", 0))
                    else:
                        roll.assert_not_called()

    def test_reflected_cast_can_defeat_the_member_and_a_direct_target(self):
        reflector = spellcaster(magic=10, spell_key="FIRE1")
        reflector.special_actions = (MonsterSpecialAction.MIRROR,)
        reflector.state.defending = True
        direct_target = spellcaster(magic=10, spell_key="FIRE1")
        direct_target.state.hp = 1
        scene = self.make_scene(reflector)
        scene.monsters = (reflector, direct_target)
        caster = scene.party[0]
        caster.hp = 1
        caster_visual = BattleCharacter(caster, 0, 0, 0)
        scene.timeline = (caster_visual, reflector, direct_target)
        scene.active_party_index = scene.action_party_index = 0
        scene.action_targets_enemy = scene.action_targets_all = True
        scene.selectable_target_indexes = (0, 1)
        scene._begin_action_return = Mock()
        scene._begin_monster_deaths = Mock()
        scene._clear_turn_state = Mock()
        scene._start_timeline_removal_animation = Mock()
        scene._start_timeline_animation = Mock()

        with patch("scenes.battle.play_se"):
            scene._begin_action_presentation(scene.spells["SPARK"])
            for _ in range(150):
                if scene.action_presentation is None:
                    break
                scene._update_action_presentation()

        self.assertEqual(caster.hp, 0)
        self.assertFalse(direct_target.is_alive)
        self.assertTrue(reflector.is_alive)
        scene._begin_action_return.assert_not_called()
        scene._begin_monster_deaths.assert_called_once_with([1])
        BattleScene._complete_current_turn(scene)
        scene._start_timeline_removal_animation.assert_called_once_with()
        scene._start_timeline_animation.assert_not_called()

    def test_reflected_lethal_spell_removes_the_monster_timeline_head(self):
        actor = spellcaster(magic=80, spell_key="SPARK")
        actor.state.hp = 1
        scene = self.make_scene(actor)
        self.grant_reflect(scene, 0, 1)
        scene._begin_monster_deaths = Mock()

        with patch("scenes.battle.play_se"):
            scene._begin_monster_spell(actor, scene.spells["SPARK"])
            for _ in range(100):
                if scene.action_presentation is None:
                    break
                scene._update_action_presentation()
        scene._begin_monster_deaths.assert_called_once_with([0], from_timeline_head=True)
        scene._complete_current_turn.assert_not_called()


class SpellReflectionForecastTest(AutoBattleFixtures, unittest.TestCase):
    def test_auto_candidates_exclude_single_spell_on_mirror_defense(self):
        fire = self.spells["FIRE1"]
        spark = self.spells["SPARK"]
        actor = replace(self.specs[0], spells=(fire, spark), mp=20, max_mp=20)
        mirror = self.enemy(defending=True, special_actions=(MonsterSpecialAction.MIRROR,))
        plain = self.enemy(6)
        forecast = BattleForecast(self.snapshot(actor, mirror, plain), 0)
        rejected = []
        spell_actions = tuple(
            action for action in forecast.candidates(0, rejected)
            if action.command is BattleCommand.SPELL
        )
        self.assertEqual({(action.spell_key, action.targets) for action in spell_actions}, {
            ("FIRE1", (6,)), ("SPARK", (5, 6)),
        })
        self.assertIn((f"FIRE1@{mirror.key}", "certain_reflection"), rejected)
        self.assertEqual(
            forecast.effect_candidates(forecast.actors[0], BattleCommand.ITEM, fire, slot="right"),
            (AutoAction(BattleCommand.ITEM, (6,), "FIRE1", "right"),),
        )
        forecast = BattleForecast(self.snapshot(actor, mirror), 0)
        self.assertEqual(forecast.effect_candidates(forecast.actors[0], BattleCommand.SPELL, fire), ())
        forecast.actors[5].defending = False
        self.assertIn(
            AutoAction(BattleCommand.SPELL, (5,), "FIRE1"),
            forecast.effect_candidates(forecast.actors[0], BattleCommand.SPELL, fire),
        )

    def test_forecast_int_two_and_five_retarget_or_skip_a_certain_reflection(self):
        for intelligence, key in ((2, "FIRE1"), (5, "PUNISH")):
            for other_available in (False, True):
                with self.subTest(intelligence=intelligence, other_available=other_available):
                    spell = self.spells[key]
                    caster = self.enemy(
                        intelligence=intelligence, magic=20, spells=(spell,), mp=30, max_mp=30,
                    )
                    mirror = replace(self.specs[0], skills=frozenset(("Reflect",)), defending=True)
                    plain = replace(self.specs[1], spell_defense=0, resistances=frozenset())
                    others = (plain,) if other_available else ()
                    forecast = BattleForecast(self.snapshot(caster, mirror, *others, active=5), 0)
                    forecast.enemy_attack = Mock(return_value=None)
                    forecast.roll = Mock(return_value=0.0)

                    forecast.enemy_turn(forecast.actors[5])

                    self.assertEqual(forecast.actors[0].hp, mirror.hp)
                    self.assertEqual(forecast.actors[5].hp, caster.hp)
                    self.assertEqual(forecast.actors[5].mp, caster.mp - (spell.mp if others else 0))
                    if others:
                        forecast.enemy_attack.assert_not_called()
                        self.assertLess(forecast.actors[1].hp, plain.hp)
                    else:
                        forecast.enemy_attack.assert_called_once()

    def test_forecast_restores_rows_when_last_ally_reflects_status_spell(self):
        ally = self.specs[0]
        ally = replace(ally, equipment=ally.equipment.replaced({
            EquipmentSlot.LEFT: self.items["MIRROR SHIELD"],
        }))
        spell = self.spells["CONFUSION"]
        monster = self.enemy(front=False, spells=(spell,), magic=20, mp=20, max_mp=20)
        snapshot = replace(
            self.snapshot(monster, ally, replace(self.specs[1], front=False), active=5),
            surprise_pending=frozenset((0,)),
            surprise_original_rows=((0, False), (1, True)),
        )
        forecast = BattleForecast(snapshot, 0)
        caster = forecast.actors[5]
        with patch.object(forecast, "roll", return_value=0.0):
            forecast.enemy_turn(caster)

        self.assertEqual(caster.mp, 20 - spell.mp)
        self.assertEqual(forecast.actors[0].confused, 0)
        self.assertFalse(forecast.surprise_active)
        self.assertFalse(forecast.actors[0].front)
        self.assertTrue(forecast.actors[1].front)

    def test_forecast_reflects_in_both_directions(self):
        spark = self.spells["SPARK"]
        ally = replace(self.specs[0], skills=frozenset(("Reflect",)), defending=True)
        monster = self.enemy(
            special_actions=(MonsterSpecialAction.MIRROR,),
            defending=True, spells=(spark,), magic=20, mp=20, max_mp=20,
        )
        forecast = BattleForecast(self.snapshot(ally, monster), 0)
        party = forecast.actors[0]
        enemy = forecast.actors[5]
        forecast.cast(party, AutoAction(BattleCommand.SPELL, (5,), spell_key="SPARK"))
        self.assertLess(party.hp, party.max_hp)
        self.assertEqual(enemy.hp, enemy.max_hp)

        forecast = BattleForecast(self.snapshot(ally, monster, active=5, gauges=((5, 64), (0, 54))), 0)
        party = forecast.actors[0]
        enemy = forecast.actors[5]
        with patch.object(forecast, "roll", return_value=0.25):
            forecast.enemy_turn(enemy)
        self.assertLess(enemy.hp, enemy.max_hp)
        self.assertEqual(party.hp, party.max_hp)

    def test_forecast_mirror_shield_reflection_uses_the_same_thresholds(self):
        ally = self.specs[0]
        necklace = replace(self.items["CURSED NECKLACE"], special=ItemSpecial.ENHANCE)
        for level in (1, 4, 8, 9):
            proficiencies = tuple(
                replace(p, level=level, aptitude=ProficiencyAptitude.FAVORED)
                if p.kind is ProficiencyKind.SHIELD else p for p in ally.proficiencies
            )
            for defending, cover, enhanced in (
                (False, None, False), (True, None, False), (True, 1, False),
                (False, None, True), (True, None, True), (True, 1, True),
            ):
                with self.subTest(level=level, defending=defending, cover=cover, enhanced=enhanced):
                    equipment = ally.equipment.replaced({
                        EquipmentSlot.HEAD: necklace if enhanced else None,
                        EquipmentSlot.LEFT: self.items["MIRROR SHIELD"],
                    })
                    defender = replace(
                        ally, skills=frozenset(), equipment=equipment, proficiencies=proficiencies,
                        defending=defending, cover=cover,
                    )
                    forecast = BattleForecast(self.snapshot(defender, self.enemy()), 0)
                    actor = forecast.actors[5]
                    target = forecast.actors[0]
                    threshold = 100 if defending and enhanced else (
                        (21 + level) * (2 if defending or enhanced else 1)
                    )
                    with patch.object(forecast, "roll", return_value=(threshold - 1) / 100):
                        self.assertIs(forecast.spell_recipient(actor, target), actor)
                    if threshold < 100:
                        with patch.object(forecast, "roll", return_value=threshold / 100):
                            self.assertIs(forecast.spell_recipient(actor, target), target)

    def test_forecast_non_shield_reflection_keeps_fixed_rate(self):
        ally = self.specs[0]
        ally = replace(ally, skills=frozenset(), equipment=ally.equipment.replaced({
            EquipmentSlot.LEFT: self.items["IRON SHIELD"],
            EquipmentSlot.ARM: replace(self.items["IRON BANGLE"], special=ItemSpecial.REFLECT),
        }))
        forecast = BattleForecast(self.snapshot(ally, self.enemy()), 0)
        actor = forecast.actors[5]
        target = forecast.actors[0]
        with patch.object(forecast, "roll", side_effect=(0.24, 0.25)):
            self.assertIs(forecast.spell_recipient(actor, target), actor)
            self.assertIs(forecast.spell_recipient(actor, target), target)

    def test_mirror_defense_halves_physical_damage(self):
        ally = self.specs[0]
        monster = self.enemy(special_actions=(MonsterSpecialAction.MIRROR,))
        forecast = BattleForecast(self.snapshot(ally, monster), 0)
        enemy = forecast.actors[5]
        actor = forecast.actors[0]
        action = AutoAction(BattleCommand.ATTACK, (5,))
        with patch.object(forecast, "roll", return_value=0.0):
            unguarded = forecast.physical_results(actor, enemy, action)[0]
            enemy.defending = True
            guarded = forecast.physical_results(actor, enemy, action)[0]
        self.assertGreater(unguarded.damage, 0)
        self.assertEqual(guarded.damage, unguarded.damage // 2)

    def test_forecast_mirror_guard_ends_at_the_monsters_next_turn(self):
        ally = self.specs[0]
        monster = self.enemy(special_actions=(MonsterSpecialAction.MIRROR,))
        forecast = BattleForecast(self.snapshot(ally, monster, active=5, gauges=((5, 64), (0, 54))), 0)
        enemy = forecast.actors[5]
        with patch.object(forecast, "roll", return_value=0.95):
            forecast.enemy_turn(enemy)
        self.assertTrue(enemy.is_defending)
        forecast.prepare_turn(enemy)
        self.assertFalse(enemy.is_defending)


if __name__ == "__main__":
    unittest.main()
