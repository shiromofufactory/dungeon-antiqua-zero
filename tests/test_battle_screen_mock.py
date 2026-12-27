from __future__ import annotations

import unittest
from collections import Counter
from dataclasses import replace
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from tools.screen_mocks.battle import (
    ATTACK_DAMAGE_FRAME_COUNT,
    ATTACK_EFFECT_CELL_SIZE,
    ATTACK_EFFECT_ROW_BY_SUBTYPE,
    ATTACK_HIT_FRAME_COUNT,
    ATTACK_HIT_PATTERN_FRAME_COUNT,
    ATTACK_HIT_START_FRAME,
    ATTACK_MOTION_FRAME_COUNT,
    ATTACK_POSE_RAISE_FRAME_COUNT,
    ATTACK_POSE_SWING_FRAME_COUNT,
    ATTACK_WEAPON_SPRITE_SIZE,
    ATTACK_WEAPON_SPRITE_Y,
    DUAL_WIELD_ATTACK_INTERVAL_FRAME_COUNT,
    ATTACK_LANDING_GUARD_FRAME_COUNT,
    ATTACK_RETURN_JUMP_FRAME_COUNT,
    JUMP_ATTACK_RETURN_WAIT_FRAME_COUNT,
    MISSED_ACTION_RETURN_WAIT_FRAME_COUNT,
    FOCUSED_ATTACK_RETURN_WAIT_FRAME_COUNT,
    FADE_ESCAPE_BGM_FADE_FRAME_COUNT,
    ATTACK_SLASH_SE_ID,
    AIM_ATTACK_HIT_START_FRAME,
    AIM_GAUGE_ADJUSTMENT,
    AIM_GUARD_WAIT_FRAME_COUNT,
    AIM_HIT_VALUE_BONUS,
    AIM_RETICLE_CENTER_SOURCE,
    AIM_RETICLE_END_DISTANCE,
    AIM_RETICLE_END_FRAME,
    AIM_RETICLE_HOLD_FRAME_COUNT,
    AIM_RETICLE_MOVE_FRAME_COUNT,
    AIM_RETICLE_START_FRAME,
    AIM_RETICLE_START_DISTANCE,
    BATTLE_ENTRANCE_FRAME_COUNT,
    BATTLE_CONFIRM_REPEAT_DELAY_FRAME_COUNT,
    BATTLE_BGM_ID,
    BOSS_MONSTER_DEATH_DELAY_FRAME_COUNT,
    BattleTestMember,
    ACTIVE_PARTY_CURSOR_CYCLE_FRAME_COUNT,
    ACTIVE_PARTY_CURSOR_PALETTE,
    ACTIVE_PARTY_CURSOR_TARGET_COLOR,
    COMMAND_GUIDE_DELAY_FRAME_COUNT,
    COMMAND_GUIDE_FIRST_Y,
    COMMAND_GUIDE_LINE_SPACING,
    COMMAND_GUIDE_TEXT_KEYS,
    COMMAND_GUIDE_TEXT_X,
    COMMAND_GUIDE_WINDOW_GRID,
    COMMAND_TEXT_KEYS,
    CONFUSED_MONSTER_ATTACK_EFFECT_ROW,
    ADDITIONAL_EFFECT_MARKER_FRAME_COUNT,
    ADDITIONAL_EFFECT_MARKER_HEIGHT,
    ADDITIONAL_EFFECT_MARKER_WIDTH,
    CRITICAL_FLASH_COLOR,
    CRITICAL_FLASH_FRAME_COUNT,
    CRITICAL_MARKER_FRAME_COUNT,
    CRITICAL_MARKER_HEIGHT,
    CRITICAL_MARKER_SOURCE_X,
    CRITICAL_MARKER_SOURCE_Y,
    CRITICAL_MARKER_WIDTH,
    DEFENSE_DOWN_ICON_PATTERN_FRAME_COUNT,
    DEFENSE_DOWN_ICON_SOURCE_Y,
    DEFENSE_DOWN_MARKER_SOURCE_X,
    DEFENSE_DOWN_MARKER_SOURCE_Y,
    FORMATION_COMMAND_GUIDE_TEXT_KEYS,
    ATTACK_DAMAGE_POPUP_DELAY_FRAME_COUNT,
    DAMAGE_POPUP_LAST_FRAME_HOLD_COUNT,
    DAMAGE_NUMBER_SPRITE_X,
    DAMAGE_NUMBER_SPRITE_Y,
    DAMAGE_NUMBER_SPRITE_SIZE,
    AFFINITY_ICON_SOURCE_X,
    WEAK_ICON_SOURCE_Y,
    RESIST_ICON_SOURCE_Y,
    HEALING_NUMBER_SPRITE_Y,
    DA2_MONSTER_ENTRANCE_SLIDE_STEPS,
    DA2_MONSTER_ENTRANCE_STEP_DISTANCE,
    DEAD_SPRITE_SOURCE_X,
    DEAD_SPRITE_WIDTH,
    DEFEND_SPRITE_SOURCE_X,
    ESCAPE_RUN_DESTINATION_X,
    ESCAPE_MESSAGE_TEXT_POSITION,
    ESCAPE_RUN_PATTERN_FRAME_COUNT,
    ESCAPE_RUN_SPEED,
    FORMATION_MOVE_FRAME_COUNT,
    FORMATION_SPRITE_STEP_X,
    FORMATION_WALK_PATTERN_FRAME_COUNT,
    FOCUS_ATTACK_MULTIPLIER,
    FOCUS_PRESENTATION_FRAME_COUNT,
    HIDE_PRESENTATION_FRAME_COUNT,
    IDENTIFY_EFFECT_CENTER_SOURCE_X,
    IDENTIFY_EFFECT_FRAME_COUNT,
    IDENTIFY_EFFECT_SOURCE_Y,
    IDENTIFY_EFFECT_TILE_SIZE,
    IDENTIFY_EFFECT_TRANSPARENT_INDEX,
    IDENTIFY_DETAIL_IMAGE_Y,
    IDENTIFY_DETAIL_SMALL_IMAGE_X,
    IDENTIFY_DETAIL_SMALL_WINDOW_GRID,
    IDENTIFIED_MONSTER_HP_LABEL_OFFSET_X,
    IDENTIFIED_MONSTER_HP_OFFSET_Y,
    IDENTIFIED_MONSTER_HP_VALUE_OFFSET_X,
    VICTORY_RETURN_SPEED,
    VICTORY_RETURN_START_X,
    GLOBAL_COMMAND_WINDOW_GRID,
    ITEM_WINDOW_GRID,
    ITEM_GUIDE_WINDOW_GRID,
    MONSTER_BLINK_FRAME_COUNT,
    MONSTER_DAMAGE_FRAME_COUNT,
    MONSTER_DAMAGE_SPRITE_SOURCE_X,
    MONSTER_ENTRANCE_FRAME_COUNTS,
    MONSTER_MISS_FRAME_COUNT,
    MONSTER_POSITIONS,
    MONSTER_SPELL_FAILURE_FRAME_COUNT,
    NEAR_DEATH_SPRITE_SOURCE_X,
    MISS_SPRITE_SOURCE_X,
    MISS_SPRITE_WIDTH,
    PARTY_ENTRANCE_COMPLETE_FRAME,
    PARTY_ENTRANCE_FRAME_COUNT,
    PARTY_ENTRANCE_OFFSET_Y,
    PARTY_SPRITE_Y,
    PARTY_ENTRANCE_START_X,
    PARTY_ENTRANCE_STAGGER_FRAME_COUNT,
    MONSTER_CONDITION_ICON_OFFSET_X,
    PARALYZE_ICON_SIZE,
    PARALYZE_ICON_SOURCE_X,
    PARALYZE_ICON_SOURCE_Y,
    POISON_ICON_SIZE,
    POISON_ICON_SOURCE_X,
    POISON_ICON_SOURCE_Y,
    POISON_ICON_PATTERN_FRAME_COUNT,
    STUN_ICON_SIZE,
    STUN_ICON_SOURCE_X,
    STUN_ICON_SOURCE_Y,
    STUN_MARKER_SOURCE_X,
    STUN_MARKER_SOURCE_Y,
    BATTLE_POPUP_FRAME_COUNT,
    ACTION_MOVE_DISTANCE,
    ACTION_MOVE_SPEED,
    SPELL_CAST_SPRITE_SOURCE_X,
    SLEEP_ICON_PATTERN_FRAME_COUNT,
    SLEEP_ICON_SIZE,
    SLEEP_ICON_SOURCE_X,
    SLEEP_ICON_SOURCE_Y,
    SLEEP_MAX_TURNS,
    SLEEP_MIN_TURNS,
    CONFUSE_MAX_TURNS,
    CONFUSE_MIN_TURNS,
    CONFUSE_ICON_PATTERN_FRAME_COUNT,
    CONFUSE_ICON_SIZE,
    CONFUSE_ICON_SOURCE_X,
    CONFUSE_ICON_SOURCE_Y,
    SILENCE_ICON_SIZE,
    SILENCE_ICON_SOURCE_X,
    SILENCE_ICON_SOURCE_Y,
    HASTE_ICON_PATTERN_FRAME_COUNTS,
    MAGIC_SHIELD_ICON_PATTERN_COUNT,
    MAGIC_SHIELD_ICON_PATTERN_FRAME_COUNT,
    MAGIC_SHIELD_ICON_SOURCE_X,
    MAGIC_SHIELD_ICON_SOURCE_Y,
    SLOW_ICON_PATTERN_FRAME_COUNT,
    SPEED_ICON_NEGATIVE_SOURCE_Y,
    SPEED_ICON_POSITIVE_SOURCE_Y,
    SPEED_ICON_SIZE,
    SPEED_ICON_SOURCE_X,
    SPEED_ICON_TRANSPARENT_INDEX,
    PROTECTION_ICON_PATTERN_FRAME_COUNTS,
    PROTECTION_ICON_SIZE,
    PROTECTION_ICON_SOURCE_X,
    PROTECTION_ICON_SOURCE_Y,
    SPELL_POST_EFFECT_WAIT_FRAME_COUNT,
    SPELL_RESULT_OVERLAP_FRAME_COUNT,
    BattleActionPresentation,
    BattleAttackPresentation,
    BattleAttackStrike,
    BattleReviveResult,
    BattleHealingPopup,
    BattleAffinityPopup,
    BattleSpellDamagePopup,
    BattleMockCharacter,
    BattleGlobalCommand,
    BattleItemCandidate,
    BattleMockMonster,
    BattleMockPhase,
    BattleResult,
    BattleScene,
    BattleScreenMock,
    BattleTargetSpellEffect,
    BattleTimedPopup,
    FormationAnimationCompletion,
    FormationRow,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    SPELL_GUIDE_WINDOW_GRID,
    SPELL_MP_WINDOW_GRID,
    SPELL_WINDOW_GRID,
    TIMELINE_ANIMATION_FRAME_COUNT,
    TIMELINE_ENTRANCE_COMPLETE_FRAME,
    TIMELINE_ENTRANCE_FRAME_COUNT,
    TIMELINE_ENTRANCE_STAGGER_FRAME_COUNT,
    TIMELINE_INTERRUPT_ENTRY_FRAME_COUNT,
    TIMELINE_INTERRUPT_OVERFLOW_FRAME_COUNT,
    TIMELINE_INTERRUPT_SLIDE_FRAME_COUNT,
    TIMELINE_VISIBLE_ENTRY_COUNT,
    THROWING_PROJECTILE_PATTERN_FRAME_COUNT,
    THROWING_PROJECTILE_SPEED,
    UNSELECTABLE_TARGET_PALETTE,
    WEAPON_ATTRIBUTE_RESISTANCE,
    TimelineAnimationPhase,
    WindowText,
    ascii_to_fullwidth,
    identify_detail_texts,
    throwing_projectile_frame_count,
    throwing_projectile_position,
)
from monster_ai import MonsterAction
from battle_commands import (
    BattleCommand, BattleCommandOption, member_attack_reach, selectable_attack_target_indexes,
)
from attack_pose import AttackPoseDefinition, AttackWeaponSprite, load_attack_poses
from battle_timeline import (
    TimelineEntry,
    TimelineOrder,
    complete_timeline_action,
)
from localization import Localizer
from member import (
    EquipmentSlot,
    MAX_INTERNAL_LEVEL,
    MIN_INTERNAL_LEVEL,
    ProficiencyKind,
    Race,
)
from battle_magic import SpellAffinity, member_spell_ability, member_spell_modifier
from item import AdditionalEffect, AttackAttribute, ItemSpecial
from resistance import ResistanceType
from state import Language, SaveData, Settings
from systems import (
    MONSTER_IDENTIFY_FIELD_KEYS,
    MonsterRecordSystem,
)
from systems.monster_records import MONSTER_IDENTIFIED_DEFEAT_FIELD_KEY
from spell_effect import SpellEffectDefinition, SpellEffectPlayer, load_spell_effects
from text_catalog import TextCatalog
from tests.game_data_fixtures import (
    effects_with_test_sounds,
    FIXTURE_DIR,
    load_fixture_records,
    load_fixture_texts,
    load_mock_character_records,
    load_mock_items,
    load_mock_party,
    load_mock_skills,
    load_mock_spells,
    use_fixture_game_data,
)
from tools.screen_mocks._runtime import FPS
from input import Direction, InputButton, InputDevice, InputState
from monster import MonsterBattleState, MonsterCombatStats, MonsterDefinition
from rendering import (
    CHARACTER_SHADOW_BANK,
    CHARACTER_SHADOW_COLKEY,
    CHARACTER_SHADOW_SIZE,
    CHARACTER_SHADOW_SOURCE_X,
    CHARACTER_SHADOW_SOURCE_Y,
    DEFAULT_FADE_FRAME_COUNT,
    DIMMED_PALETTE,
    FLOATING_CYCLE_FRAMES,
    FLOATING_PHASE_FRAMES,
    MONSTER_DEATH_BRIGHTEN_FRAME_COUNT,
    MONSTER_DEATH_DISSOLVE_FRAME_COUNT,
    MONSTER_DEATH_PALETTE,
    MONSTER_DEATH_TINT_FRAME_COUNT,
    MONOCHROME_PALETTE,
    PaletteShifter,
    SPELL_EFFECT_FLASH_PALETTE,
    SpellEffectRenderer,
    FadeThroughBlack,
    MonsterDeathAnimation,
)
from resources import FontResources, ImageResources, load_record_array
from scenes.battle import BattleEncounter
from ui import CursorTarget, Window, WindowCursor
from ui import DEFAULT_TEXT_COLOR, DISABLED_COLOR


BATTLE_MOCK_PARTY_CHARACTER_KEYS = ("Fiora", "Cerion")
BATTLE_MOCK_MONSTER_KEYS = ("Giant Spider", "Giant Spider", "Giant Spider", "Coyote", "Coyote")


def _character_shadow_call(x: int, y: int):
    return call(
        x,
        y,
        CHARACTER_SHADOW_BANK,
        CHARACTER_SHADOW_SOURCE_X,
        CHARACTER_SHADOW_SOURCE_Y,
        CHARACTER_SHADOW_SIZE,
        CHARACTER_SHADOW_SIZE,
        CHARACTER_SHADOW_COLKEY,
    )


_JAPANESE_COMMAND_LABELS = {
    BattleCommand.ATTACK: "こうげき",
    BattleCommand.AMBUSH: "きしゅう",
    BattleCommand.SPELL: "じゅもん",
    BattleCommand.AIM: "ねらう",
    BattleCommand.HIDE: "かくれる",
    BattleCommand.DEFEND: "ぼうぎょ",
    BattleCommand.ESCAPE: "にげる",
    BattleCommand.ITEM: "アイテム",
    BattleCommand.FORMATION: "こうたい",
}


def _attack_presentation(
    target_index: int,
    damage: int,
    poses: tuple[AttackPoseDefinition, ...],
    effect_row: int | None,
    *,
    is_hit: bool = True,
    is_critical: bool = False,
    is_weak: bool = False,
    is_aimed: bool = False,
    is_focused: bool = False,
    additional_effects: tuple[AdditionalEffect, ...] = (),
    sound_effect_id: str = ATTACK_SLASH_SE_ID,
    elapsed_frame: int = 0,
    damage_applied: bool = False,
    affinity_popup_started: bool = False,
    return_started: bool = False,
    target_side: str = "enemy",
) -> BattleAttackPresentation:
    motion_start_frame = AIM_RETICLE_END_FRAME if is_aimed else 0
    hit_start_frame = (
        AIM_ATTACK_HIT_START_FRAME if is_aimed else ATTACK_HIT_START_FRAME
    )
    return BattleAttackPresentation(
        target_index=target_index,
        strikes=(
            BattleAttackStrike(
                damage=damage,
                poses=poses,
                effect_row=effect_row,
                motion_start_frame=motion_start_frame,
                hit_start_frame=hit_start_frame,
                is_hit=is_hit,
                is_critical=is_critical,
                is_weak=is_weak,
                additional_effects=additional_effects,
                sound_effect_id=sound_effect_id,
                damage_applied=damage_applied,
                affinity_popup_started=affinity_popup_started,
            ),
        ),
        target_side=target_side,
        is_aimed=is_aimed,
        is_focused=is_focused,
        elapsed_frame=elapsed_frame,
        return_started=return_started,
    )


def _damage_test_monster(
    index: int = 0,
    *,
    hp: int = 10_000,
    defense: int = 0,
    spell_resistance: int = 0,
    weaknesses: frozenset[ResistanceType] = frozenset(),
    resistances: frozenset[ResistanceType] = frozenset(),
) -> BattleMockMonster:
    return BattleMockMonster(
        key=f"damage-monster-{index}",
        names={},
        image_id=str(index),
        width=64,
        height=64,
        icon_x=0,
        icon_y=0,
        is_front_row=True,
        state=MonsterBattleState(max_hp=hp),
        agility=1,
        combat_stats=MonsterCombatStats(0, 0, defense, 0, spell_resistance),
        weaknesses=weaknesses,
        resistances=resistances,
    )


class BattleScreenMockTest(unittest.TestCase):
    def _mock_command_labels(self, mock: BattleScreenMock) -> None:
        mock._command_label = Mock(side_effect=_JAPANESE_COMMAND_LABELS.__getitem__)

    def test_mock_uses_sixty_fps(self) -> None:
        self.assertEqual(FPS, 60)

    def test_all_weapon_attack_attributes_map_to_monster_weaknesses(self) -> None:
        self.assertEqual(
            WEAPON_ATTRIBUTE_RESISTANCE,
            {
                AttackAttribute.FIRE: ResistanceType.FIRE,
                AttackAttribute.FREEZE: ResistanceType.FREEZE,
                AttackAttribute.DARK: ResistanceType.DARK,
            },
        )

    def test_draw_uses_explicit_back_to_front_order(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock._draw_background = Mock()
        mock._draw_party = Mock()
        mock._draw_monsters = Mock()
        mock._draw_party_attack_effect = Mock()
        mock._draw_monster_physical_effects = Mock()
        mock._draw_spell_effects = Mock()
        mock._draw_sleeping_icons = Mock()
        mock._draw_poison_icons = Mock()
        mock._draw_paralyze_icons = Mock()
        mock._draw_stun_icons = Mock()
        mock._draw_speed_modifier_icons = Mock()
        mock._draw_party_attack_damage = Mock()
        mock._draw_monster_attack_result = Mock()
        mock._draw_target_cursor = Mock()
        mock._draw_timeline = Mock()
        mock._draw_windows = Mock()

        manager = Mock()
        manager.attach_mock(mock._draw_background, "background")
        manager.attach_mock(mock._draw_party, "party")
        manager.attach_mock(mock._draw_monsters, "monsters")
        manager.attach_mock(mock._draw_party_attack_effect, "party_attack_effect")
        manager.attach_mock(
            mock._draw_monster_physical_effects,
            "confused_monster_attack_effect",
        )
        manager.attach_mock(mock._draw_spell_effects, "spell_effects")
        manager.attach_mock(mock._draw_sleeping_icons, "sleeping_icons")
        manager.attach_mock(mock._draw_poison_icons, "poison_icons")
        manager.attach_mock(mock._draw_paralyze_icons, "paralyze_icons")
        manager.attach_mock(mock._draw_stun_icons, "stun_icons")
        manager.attach_mock(mock._draw_speed_modifier_icons, "speed_modifier_icons")
        manager.attach_mock(mock._draw_party_attack_damage, "party_attack_damage")
        manager.attach_mock(mock._draw_monster_attack_result, "monster_attack")
        manager.attach_mock(mock._draw_target_cursor, "target")
        manager.attach_mock(mock._draw_timeline, "timeline")
        manager.attach_mock(mock._draw_windows, "windows")

        mock.draw()

        self.assertEqual(
            manager.mock_calls,
            [
                call.background(),
                call.party(),
                call.monsters(),
                call.party_attack_effect(),
                call.confused_monster_attack_effect(),
                call.spell_effects(),
                call.sleeping_icons(),
                call.poison_icons(),
                call.paralyze_icons(),
                call.stun_icons(),
                call.speed_modifier_icons(),
                call.party_attack_damage(),
                call.monster_attack(),
                call.timeline(),
                call.windows(),
                call.target(),
            ],
        )

    def test_draw_background_is_opaque(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.background = object()

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_background()

        blt.assert_called_once_with(
            0,
            0,
            mock.background,
            0,
            0,
            SCREEN_WIDTH,
            SCREEN_HEIGHT,
        )

    def test_critical_hit_flashes_the_background_for_two_impact_frames(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.settings = Settings(screen_flash_enabled=True)
        mock.phase = BattleMockPhase.ATTACK_PRESENTATION
        mock.attack_presentation = _attack_presentation(
            target_index=0,
            damage=10,
            poses=(),
            effect_row=2,
            is_critical=True,
            elapsed_frame=ATTACK_HIT_START_FRAME,
            damage_applied=True,
        )

        self.assertTrue(mock._critical_flash_visible())
        mock.attack_presentation.elapsed_frame += 1
        self.assertTrue(mock._critical_flash_visible())
        mock.attack_presentation.elapsed_frame += 1
        self.assertFalse(mock._critical_flash_visible())
        self.assertEqual(CRITICAL_FLASH_FRAME_COUNT, 2)

    def test_reduced_flashing_draws_da2_smash_marker_over_monster(self) -> None:
        monster = _damage_test_monster()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.settings = Settings(screen_flash_enabled=False)
        mock.phase = BattleMockPhase.ATTACK_PRESENTATION
        mock.monsters = (monster,)
        mock.attack_presentation = _attack_presentation(
            target_index=0,
            damage=10,
            poses=(),
            effect_row=2,
            is_critical=True,
            elapsed_frame=(
                ATTACK_HIT_START_FRAME + ATTACK_DAMAGE_POPUP_DELAY_FRAME_COUNT
            ),
            damage_applied=True,
        )
        mock.monster_attack_target_index = None
        mock.monster_attack_animation_frame = -1
        mock._monster_draw_x = Mock(return_value=4)

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_critical_markers()

        blt.assert_called_once_with(
            22,
            MONSTER_POSITIONS[0][1] + 20,
            0,
            CRITICAL_MARKER_SOURCE_X,
            CRITICAL_MARKER_SOURCE_Y,
            CRITICAL_MARKER_WIDTH,
            CRITICAL_MARKER_HEIGHT,
            1,
        )
        self.assertEqual(CRITICAL_MARKER_WIDTH, 28)
        self.assertEqual(CRITICAL_MARKER_FRAME_COUNT, 26)

    def test_reduced_flashing_draws_da2_smash_marker_over_party_target(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.settings = Settings(screen_flash_enabled=False)
        mock.phase = BattleMockPhase.MONSTER_ACTION
        mock.attack_presentation = None
        mock.monster_attack_target_index = 0
        mock.monster_attack_critical = True
        mock.monster_attack_damage = 10
        mock.monster_attack_animation_frame = 0
        mock.party_visuals = (
            SimpleNamespace(member=SimpleNamespace(formation_row=FormationRow.FRONT)),
        )

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_critical_markers()

        blt.assert_called_once_with(
            156,
            64,
            0,
            CRITICAL_MARKER_SOURCE_X,
            CRITICAL_MARKER_SOURCE_Y,
            CRITICAL_MARKER_WIDTH,
            CRITICAL_MARKER_HEIGHT,
            1,
        )
        self.assertFalse(mock._critical_flash_visible())
        self.assertEqual(CRITICAL_FLASH_COLOR, 33)

    def test_stun_marker_uses_authored_text_at_the_smash_position(self) -> None:
        monster = _damage_test_monster()
        monster.state.stunned = True
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.settings = Settings(screen_flash_enabled=True)
        mock.phase = BattleMockPhase.ATTACK_PRESENTATION
        mock.monsters = (monster,)
        mock.attack_presentation = _attack_presentation(
            target_index=0,
            damage=10,
            poses=(),
            effect_row=2,
            additional_effects=(AdditionalEffect.STUN,),
            elapsed_frame=(
                ATTACK_HIT_START_FRAME + ATTACK_DAMAGE_POPUP_DELAY_FRAME_COUNT
            ),
            damage_applied=True,
        )
        mock._monster_draw_x = Mock(return_value=4)

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_additional_effect_markers()

        blt.assert_called_once_with(
            22,
            MONSTER_POSITIONS[0][1] + 20,
            0,
            STUN_MARKER_SOURCE_X,
            STUN_MARKER_SOURCE_Y,
            ADDITIONAL_EFFECT_MARKER_WIDTH,
            ADDITIONAL_EFFECT_MARKER_HEIGHT,
            1,
        )
        self.assertEqual((STUN_MARKER_SOURCE_X, STUN_MARKER_SOURCE_Y), (208, 8))
        self.assertEqual(ADDITIONAL_EFFECT_MARKER_FRAME_COUNT, 26)

    def test_defense_down_marker_uses_authored_text(self) -> None:
        monster = _damage_test_monster()
        monster.state.defense_modifier = -1
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.settings = Settings(screen_flash_enabled=True)
        mock.phase = BattleMockPhase.ATTACK_PRESENTATION
        mock.monsters = (monster,)
        mock.attack_presentation = _attack_presentation(
            target_index=0,
            damage=10,
            poses=(),
            effect_row=2,
            additional_effects=(AdditionalEffect.DEFENSE_DOWN,),
            elapsed_frame=(
                ATTACK_HIT_START_FRAME + ATTACK_DAMAGE_POPUP_DELAY_FRAME_COUNT
            ),
            damage_applied=True,
        )
        mock._monster_draw_x = Mock(return_value=4)

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_additional_effect_markers()

        self.assertEqual(blt.call_args.args[3], DEFENSE_DOWN_MARKER_SOURCE_X)
        self.assertEqual(blt.call_args.args[4], DEFENSE_DOWN_MARKER_SOURCE_Y)
        self.assertEqual(
            (DEFENSE_DOWN_MARKER_SOURCE_X, DEFENSE_DOWN_MARKER_SOURCE_Y),
            (224, 8),
        )

    def test_smash_suppresses_an_overlapping_stun_marker(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.settings = Settings(screen_flash_enabled=False)
        mock.phase = BattleMockPhase.ATTACK_PRESENTATION
        mock.attack_presentation = _attack_presentation(
            target_index=0,
            damage=10,
            poses=(),
            effect_row=2,
            is_critical=True,
            additional_effects=(AdditionalEffect.STUN,),
            elapsed_frame=(
                ATTACK_HIT_START_FRAME + ATTACK_DAMAGE_POPUP_DELAY_FRAME_COUNT
            ),
            damage_applied=True,
        )

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_additional_effect_markers()

        blt.assert_not_called()

    def test_weak_marker_suppresses_overlapping_smash_and_status_markers(
        self,
    ) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.settings = Settings(screen_flash_enabled=False)
        mock.phase = BattleMockPhase.ATTACK_PRESENTATION
        mock.attack_presentation = _attack_presentation(
            target_index=0,
            damage=10,
            poses=(),
            effect_row=2,
            is_critical=True,
            is_weak=True,
            additional_effects=(AdditionalEffect.STUN,),
            elapsed_frame=(
                ATTACK_HIT_START_FRAME + ATTACK_DAMAGE_POPUP_DELAY_FRAME_COUNT
            ),
            damage_applied=True,
        )
        mock.monster_attack_target_index = None
        mock.monster_attack_animation_frame = -1

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_critical_markers()
            mock._draw_additional_effect_markers()

        blt.assert_not_called()

    def test_elemental_weak_critical_keeps_the_normal_flash(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.settings = Settings(screen_flash_enabled=True)
        mock.phase = BattleMockPhase.ATTACK_PRESENTATION
        mock.attack_presentation = _attack_presentation(
            target_index=0,
            damage=10,
            poses=(),
            effect_row=2,
            is_critical=True,
            is_weak=True,
            elapsed_frame=ATTACK_HIT_START_FRAME,
            damage_applied=True,
        )

        self.assertTrue(mock._critical_flash_visible())

    def test_mock_initializes_display_data_from_supplied_records(self) -> None:
        party = tuple(BattleTestMember(key) for key in BATTLE_MOCK_PARTY_CHARACTER_KEYS)
        with (
            use_fixture_game_data(),
            patch("tools.screen_mocks.battle.BATTLE_TEST_PARTY", party),
            patch("tools.screen_mocks.battle.BATTLE_TEST_MONSTER_KEYS", BATTLE_MOCK_MONSTER_KEYS),
            patch("tools.screen_mocks.battle.TextCatalog") as text_catalog,
            patch("tools.screen_mocks.battle.load_record_array") as record_loader,
            patch("tools.screen_mocks.battle.initialize_screen_mock") as initialize,
            patch("tools.screen_mocks.battle.create_mock_input_reader"),
            patch("tools.screen_mocks.battle.BgmPlayer"),
            patch("tools.screen_mocks.battle.ImageResources") as images,
            patch("tools.screen_mocks.battle.SpellEffectRenderer"),
            patch("tools.screen_mocks.battle.load_attack_poses", return_value={}),
            patch("tools.screen_mocks.battle.load_spell_effects", return_value={}),
            patch("tools.screen_mocks.battle.FontResources") as fonts,
            patch("tools.screen_mocks.battle.WindowFactory") as windows,
            patch(
                "battle_timeline.random.uniform",
                side_effect=(
                    *(2.0 for _member in party),
                    *(1.0 for _monster_key in BATTLE_MOCK_MONSTER_KEYS),
                ),
            ),
            patch("tools.screen_mocks.battle.pyxel.run"),
        ):
            text_catalog.from_json.return_value = load_fixture_texts()
            record_loader.return_value = load_fixture_records("monsters.json")
            images.return_value.entry.return_value = SimpleNamespace(
                width=SCREEN_WIDTH,
                height=SCREEN_HEIGHT,
            )
            palette_shifter = Mock(
                base_colors=(0x000000, 0xFF0080, 0x4C4C4C, 0x858585),
            )
            initialize.return_value = palette_shifter
            images.return_value.image.return_value = object()
            fonts.return_value.font_for.return_value = object()
            windows.return_value.create.return_value = Mock()
            command_cursor = Mock()
            target_cursor = Mock()
            escape_cursor = Mock()
            restarted_command_cursor = Mock()
            windows.return_value.create.return_value.set_cursor.side_effect = (
                command_cursor,
                target_cursor,
                escape_cursor,
                restarted_command_cursor,
            )

            mock = BattleScreenMock()

        guide_window_call = windows.return_value.create.call_args_list[0]
        self.assertEqual(
            guide_window_call.args[:4],
            COMMAND_GUIDE_WINDOW_GRID,
        )
        self.assertFalse(guide_window_call.kwargs["opened"])
        global_command_window_call = windows.return_value.create.call_args_list[2]
        self.assertEqual(
            global_command_window_call.args[:4],
            GLOBAL_COMMAND_WINDOW_GRID,
        )
        self.assertEqual(GLOBAL_COMMAND_WINDOW_GRID, (34, 0, 30, 13))
        self.assertFalse(global_command_window_call.kwargs["opened"])
        item_guide_window_call = windows.return_value.create.call_args_list[3]
        self.assertEqual(
            item_guide_window_call.args[:4],
            ITEM_GUIDE_WINDOW_GRID,
        )
        self.assertFalse(item_guide_window_call.kwargs["opened"])
        self.assertEqual(
            windows.return_value.create.call_args_list[5].args[:4],
            SPELL_WINDOW_GRID,
        )
        self.assertEqual(
            windows.return_value.create.call_args_list[6].args[:4],
            SPELL_GUIDE_WINDOW_GRID,
        )
        self.assertEqual(
            windows.return_value.create.call_args_list[7].args[:4],
            SPELL_MP_WINDOW_GRID,
        )
        action_popup_window_call = windows.return_value.create.call_args_list[15]
        self.assertTrue(action_popup_window_call.kwargs["thin_frame"])

        self.assertEqual(
            tuple(member.definition.key for member in mock.party),
            BATTLE_MOCK_PARTY_CHARACTER_KEYS,
        )
        self.assertTrue(
            all(
                member.internal_level
                == member.definition.joining_internal_level(MIN_INTERNAL_LEVEL)
                for member in mock.party
            )
        )
        character_records = {
            record["name_en"]: record
            for record in load_mock_character_records()
        }
        expected_party_records = tuple(
            character_records[key]
            for key in BATTLE_MOCK_PARTY_CHARACTER_KEYS
        )
        self.assertEqual(
            [visual.battle_sprite for visual in mock.party_visuals],
            [record["battle_sprite"] for record in expected_party_records],
        )
        self.assertEqual(
            [(entry.icon_x, entry.icon_y) for entry in mock.timeline],
            [
                (record["icon_x"], record["icon_y"])
                for record in expected_party_records
            ]
            + [
                (128, 16),
                (128, 16),
                (128, 16),
                (224, 16),
                (224, 16),
            ],
        )
        self.assertEqual(
            tuple(monster.key for monster in mock.monsters),
            BATTLE_MOCK_MONSTER_KEYS,
        )
        self.assertEqual(
            [monster.state.hp for monster in mock.monsters],
            [25, 25, 25, 20, 20],
        )
        monster_records = {
            record["name_en"]: record
            for record in load_fixture_records("monsters.json")
        }
        self.assertEqual(
            [monster.agility for monster in mock.monsters],
            [monster_records[key]["agi"] for key in BATTLE_MOCK_MONSTER_KEYS],
        )
        self.assertEqual(
            mock.monsters[0].combat_stats,
            MonsterCombatStats(
                attack=8,
                hit=95,
                defense=0,
                evasion=0,
                spell_resistance=5,
            ),
        )
        self.assertEqual(
            mock.monsters[-1].combat_stats,
            MonsterCombatStats(attack=15, hit=85, defense=0, evasion=0),
        )
        self.assertEqual(mock.timeline, mock.party_visuals + mock.monsters)
        initial_gauges = sorted(
            (
                *(visual.agility * 2.0 for visual in mock.party_visuals),
                *(monster.agility * 1.0 for monster in mock.monsters),
            ),
            reverse=True,
        )
        gauge_offset = 64.0 - initial_gauges[0]
        self.assertEqual(
            tuple(entry.gauge for entry in mock._timeline_order.entries),
            tuple(gauge + gauge_offset for gauge in initial_gauges),
        )
        self.assertEqual(
            mock.inventory_system.catalog_count,
            len(load_mock_items()),
        )
        self.assertTrue(
            all(
                mock.inventory_system.quantity(item) == 1
                for item in load_mock_items().values()
            )
        )
        self.assertIs(mock.phase, BattleMockPhase.ENTRANCE)
        self.assertEqual(mock.entrance_animation_frame, 0)
        self.assertTrue(mock.entrance_fade.is_active)
        self.assertFalse(mock.command_cursor.active)
        palette_shifter.set_global_mix.assert_called_with(
            base_rate=0.0,
            target_color=0x000000,
        )
        self.assertEqual(
            palette_shifter.define_mix.call_args_list,
            [
                call(
                    ACTIVE_PARTY_CURSOR_PALETTE,
                    base_rate=1.0,
                    target_color=ACTIVE_PARTY_CURSOR_TARGET_COLOR,
                ),
            ],
        )
        self.assertIs(mock.party[1].formation_row, FormationRow.FRONT)
        self.assertEqual(
            [monster.is_front_row for monster in mock.monsters],
            [False, False, True, True, True],
        )
        self.assertEqual(member_attack_reach(mock.party[0]), 1)
        self.assertIsNone(mock.active_party_index)
        mock.active_party_index = 0
        self.assertEqual(mock._active_member_attack_targets(), (2, 3, 4))
        mock.active_party_index = 1
        self.assertEqual(mock._active_member_attack_targets(), (0, 1, 2, 3, 4))
        mock.active_party_index = 0
        target_definitions = (
            windows.return_value.create.return_value.set_cursor.call_args_list[1]
            .args[0]
        )
        self.assertEqual(
            [(target.x, target.y, target.key) for target in target_definitions],
            [
                ((x + 8) // 4, (y + 16) // 4, index)
                for index, (x, y) in enumerate(MONSTER_POSITIONS)
            ],
        )
        self.assertFalse(mock.target_cursor.active)
        self.assertFalse(mock.escape_cursor.active)
        self.assertEqual(mock.escape_animation_frame, 0)
        self.assertEqual(mock.escape_start_x, ())
        self.assertFalse(mock.escape_requested)
        self.assertIsNone(mock.escape_actor_index)
        self.assertEqual(mock.escape_start_frame_by_party_index, {})
        self.assertEqual(mock.escaped_party_indexes, set())
        self.assertEqual(mock.temporary_front_party_indexes, set())
        first_member = mock.party[0]
        self.assertIn(
            ascii_to_fullwidth(
                f"{first_member.hp:3d}/{first_member.max_hp:3d}"
            ),
            [
                call.args[0]
                for call in windows.return_value.create.return_value.add_text.call_args_list
            ],
        )
        created_texts = [
            placement.text
            for create_call in windows.return_value.create.call_args_list
            for placement in (
                create_call.args[4]
                if len(create_call.args) >= 5
                else ()
            )
        ]
        self.assertIn("ほんとうに　にげて　いいですか？", created_texts)
        self.assertIn(ascii_to_fullwidth("にげだした..."), created_texts)
        self.assertIn("はい", created_texts)
        self.assertIn("いいえ", created_texts)

    def test_entrance_blocks_input_until_all_animations_finish(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.ENTRANCE
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            confirm=InputButton(triggered=True, held=True)
        )
        mock._update_entrance_animation = Mock()
        mock.command_window = Mock()

        mock.update()

        mock._update_entrance_animation.assert_called_once_with()
        mock.command_window.open.assert_not_called()

    def test_boss_intro_does_not_repeat_a_button_held_during_entrance(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.BOSS_INTRO
        mock.confirm_hold_frame_count = BATTLE_CONFIRM_REPEAT_DELAY_FRAME_COUNT
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            confirm=InputButton(triggered=False, held=True)
        )
        mock._update_boss_intro = Mock()

        mock.update()

        mock._update_boss_intro.assert_called_once()
        self.assertFalse(mock._update_boss_intro.call_args.args[0].confirm.triggered)
        self.assertEqual(mock.confirm_hold_frame_count, 0)

    def test_entrance_fades_in_then_activates_first_timeline_actor(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.ENTRANCE
        mock.monsters = (SimpleNamespace(is_boss=False),)
        mock.entrance_animation_frame = 0
        mock.entrance_fade = FadeThroughBlack(DEFAULT_FADE_FRAME_COUNT)
        mock.entrance_fade.start_fade_in()
        mock.palette_shifter = Mock(base_colors=(0x000000,))
        mock.command_cursor = Mock(active=False)
        mock.command_window = Mock()
        mock._activate_timeline_head = Mock()

        for _frame in range(DEFAULT_FADE_FRAME_COUNT):
            mock._update_entrance_animation()

        self.assertIs(mock.phase, BattleMockPhase.ENTRANCE)
        self.assertFalse(mock.entrance_fade.is_active)
        mock.palette_shifter.set_global_mix.assert_called_with(
            base_rate=1.0,
            target_color=0x000000,
        )

        for _frame in range(
            BATTLE_ENTRANCE_FRAME_COUNT - DEFAULT_FADE_FRAME_COUNT
        ):
            mock._update_entrance_animation()

        self.assertEqual(
            mock.entrance_animation_frame,
            BATTLE_ENTRANCE_FRAME_COUNT,
        )
        mock._activate_timeline_head.assert_called_once_with()

    def test_entrance_waits_before_activating_timeline_when_surprise_is_prevented(
        self,
    ) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (SimpleNamespace(is_boss=False),)
        mock.entrance_animation_frame = BATTLE_ENTRANCE_FRAME_COUNT - 1
        mock.entrance_fade = Mock(is_active=False)
        mock.palette_shifter = Mock()
        mock._show_surprise_notice = Mock(return_value=True)
        mock._activate_timeline_head = Mock()

        mock._update_entrance_animation()

        self.assertEqual(
            mock.entrance_animation_frame,
            BATTLE_ENTRANCE_FRAME_COUNT,
        )
        mock._show_surprise_notice.assert_called_once_with()
        mock._activate_timeline_head.assert_not_called()

    def test_boss_entrance_waits_with_names_before_first_action(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.ENTRANCE
        mock.monsters = (
            SimpleNamespace(is_boss=True),
            SimpleNamespace(is_boss=False),
        )
        mock.entrance_animation_frame = BATTLE_ENTRANCE_FRAME_COUNT - 1
        mock.entrance_fade = Mock(is_active=False)
        mock._show_surprise_notice = Mock(return_value=False)
        mock._activate_timeline_head = Mock()

        mock._update_entrance_animation()

        self.assertIs(mock.phase, BattleMockPhase.BOSS_INTRO)
        mock._show_surprise_notice.assert_not_called()
        mock._activate_timeline_head.assert_not_called()

        mock._update_boss_intro(InputState())
        self.assertIs(mock.phase, BattleMockPhase.BOSS_INTRO)
        mock._activate_timeline_head.assert_not_called()

        mock._update_boss_intro(
            InputState(confirm=InputButton(triggered=True, held=True))
        )
        mock._show_surprise_notice.assert_called_once_with()
        mock._activate_timeline_head.assert_called_once_with()

    def test_boss_intro_cancel_acknowledges_before_surprise_notice(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.BOSS_INTRO
        mock._show_surprise_notice = Mock(return_value=True)
        mock._activate_timeline_head = Mock()

        mock._update_boss_intro(
            InputState(cancel=InputButton(triggered=True, held=True))
        )

        mock._show_surprise_notice.assert_called_once_with()
        mock._activate_timeline_head.assert_not_called()

    def test_only_first_monster_marks_boss_intro(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.ENTRANCE
        mock.monsters = (
            SimpleNamespace(is_boss=False),
            SimpleNamespace(is_boss=True),
        )
        mock.entrance_animation_frame = BATTLE_ENTRANCE_FRAME_COUNT - 1
        mock.entrance_fade = Mock(is_active=False)
        mock._show_surprise_notice = Mock(return_value=False)
        mock._activate_timeline_head = Mock()

        mock._update_entrance_animation()

        mock._activate_timeline_head.assert_called_once_with()
        self.assertIs(mock.phase, BattleMockPhase.ENTRANCE)

    def test_surprise_prevention_notice_waits_for_acknowledgement(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.ENTRANCE
        mock.surprise_prevented_by_index = 0
        definition = Mock()
        definition.localized_name.return_value = "クレス"
        mock.party = (SimpleNamespace(definition=definition),)
        mock.texts = Mock()
        mock.texts.formatted_text.return_value = "クレスが ふいうちを ふせいだ！"
        mock.localizer = Mock()
        mock._show_battle_popup = Mock()
        mock.battle_popup = BattleTimedPopup(frames_remaining=1)
        mock.battle_popup_window = Mock()

        waiting = mock._show_surprise_notice()

        self.assertTrue(waiting)
        self.assertIs(mock.phase, BattleMockPhase.SURPRISE_PREVENTED)
        self.assertFalse(mock.battle_popup.visible)
        mock.battle_popup_window.clear_texts.assert_called_once_with()
        mock.battle_popup_window.add_text.assert_called_once_with(
            "クレスが ふいうちを ふせいだ！",
            *ESCAPE_MESSAGE_TEXT_POSITION,
        )
        mock._show_battle_popup.assert_not_called()

        mock._activate_timeline_head = Mock()
        mock._update_surprise_prevented(InputState())
        mock._activate_timeline_head.assert_not_called()

        mock._update_surprise_prevented(
            InputState(confirm=InputButton(triggered=True, held=True))
        )

        self.assertFalse(mock.battle_popup.visible)
        mock._activate_timeline_head.assert_called_once_with()

    def test_surprise_notice_waits_until_timed_popup_closes(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.ENTRANCE
        mock.surprise_prevented_by_index = None
        mock.surprise_active = True
        mock.texts = Mock()
        mock.texts.text.return_value = "はいごから こうげきされた！"
        mock.localizer = Mock()
        mock.battle_popup = BattleTimedPopup()
        mock._show_battle_popup = Mock(
            side_effect=lambda _message, frame_count, **_kwargs: (
                mock.battle_popup.show(frame_count)
            )
        )

        waiting = mock._show_surprise_notice()

        self.assertTrue(waiting)
        self.assertIs(mock.phase, BattleMockPhase.SURPRISE_NOTICE)
        self.assertTrue(mock.battle_popup.visible)
        mock._show_battle_popup.assert_called_once_with(
            "はいごから こうげきされた！",
            BATTLE_POPUP_FRAME_COUNT,
            align_left=True,
        )

        mock._activate_timeline_head = Mock()
        mock._update_surprise_notice()
        mock._activate_timeline_head.assert_not_called()

        mock.battle_popup.clear()
        mock._update_surprise_notice()
        mock._activate_timeline_head.assert_called_once_with()

    def test_party_sprites_use_formation_and_defense_source_images(self) -> None:
        self.assertEqual(DEFEND_SPRITE_SOURCE_X, 16 * 7)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.character_sprites = object()
        mock.party_visuals = (
            SimpleNamespace(
                member=SimpleNamespace(formation_row=FormationRow.FRONT),
                battle_sprite=2,
            ),
            SimpleNamespace(
                member=SimpleNamespace(formation_row=FormationRow.BACK),
                battle_sprite=4,
            ),
        )
        mock.phase = BattleMockPhase.COMMAND
        mock.defending_party_indexes = {1}

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_party()

        self.assertEqual(
            blt.call_args_list,
            [
                _character_shadow_call(156, 80),
                call(156, 64, mock.character_sprites, 0, 64, 16, 32, 1),
                _character_shadow_call(176, 108),
                call(
                    176,
                    92,
                    mock.character_sprites,
                    DEFEND_SPRITE_SOURCE_X,
                    128,
                    16,
                    32,
                    1,
                ),
            ],
        )

    def test_surprised_party_sprites_face_backward(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.character_sprites = object()
        mock.party_visuals = (
            SimpleNamespace(
                member=SimpleNamespace(formation_row=FormationRow.FRONT),
                battle_sprite=2,
            ),
        )
        mock.phase = BattleMockPhase.COMMAND
        mock.surprise_active = True
        mock.defending_party_indexes = set()

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_party()

        self.assertEqual(
            blt.call_args_list,
            [
                _character_shadow_call(156, 80),
                call(156, 64, mock.character_sprites, 0, 64, -16, 32, 1),
            ],
        )

    def test_party_uses_near_death_and_wide_dead_poses(self) -> None:
        self.assertEqual(NEAR_DEATH_SPRITE_SOURCE_X, 16 * 6)
        self.assertEqual(DEAD_SPRITE_SOURCE_X, 16 * 9)
        self.assertEqual(DEAD_SPRITE_WIDTH, 32)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.character_sprites = object()
        mock.party_visuals = (
            SimpleNamespace(
                member=SimpleNamespace(
                    formation_row=FormationRow.FRONT,
                    is_dead=False,
                    is_dying=True,
                ),
                battle_sprite=2,
            ),
            SimpleNamespace(
                member=SimpleNamespace(
                    formation_row=FormationRow.FRONT,
                    is_dead=True,
                    is_dying=True,
                ),
                battle_sprite=4,
            ),
        )
        mock.phase = BattleMockPhase.COMMAND
        mock.active_party_index = None
        mock.defending_party_indexes = {1}

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_party()

        self.assertEqual(
            blt.call_args_list,
            [
                call(
                    156,
                    64,
                    mock.character_sprites,
                    NEAR_DEATH_SPRITE_SOURCE_X,
                    64,
                    16,
                    32,
                    1,
                ),
                call(
                    160,
                    92,
                    mock.character_sprites,
                    DEAD_SPRITE_SOURCE_X,
                    128,
                    DEAD_SPRITE_WIDTH,
                    32,
                    1,
                ),
            ],
        )

    def test_fairy_party_sprites_float_except_collapsed_poses(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.character_sprites = object()
        mock.party_visuals = (
            SimpleNamespace(
                member=SimpleNamespace(
                    formation_row=FormationRow.FRONT,
                    is_dead=False,
                    is_dying=False,
                    definition=SimpleNamespace(key="Fiora", race=Race.FAIRY),
                ),
                battle_sprite=0,
            ),
            SimpleNamespace(
                member=SimpleNamespace(
                    formation_row=FormationRow.FRONT,
                    is_dead=False,
                    is_dying=False,
                    definition=SimpleNamespace(key="Bandana", race=Race.HUMAN),
                ),
                battle_sprite=1,
            ),
            SimpleNamespace(
                member=SimpleNamespace(
                    formation_row=FormationRow.FRONT,
                    is_dead=False,
                    is_dying=True,
                    definition=SimpleNamespace(key="Cerion", race=Race.FAIRY),
                ),
                battle_sprite=2,
            ),
            SimpleNamespace(
                member=SimpleNamespace(
                    formation_row=FormationRow.FRONT,
                    is_dead=True,
                    is_dying=True,
                    definition=SimpleNamespace(key="Alvan", race=Race.FAIRY),
                ),
                battle_sprite=3,
            ),
        )
        mock.phase = BattleMockPhase.COMMAND
        mock.active_party_index = None
        mock.defending_party_indexes = set()

        with (
            patch("tools.screen_mocks.battle.pyxel.frame_count", 0),
            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
        ):
            mock._draw_party()

        self.assertEqual(
            blt.call_args_list,
            [
                _character_shadow_call(156, 80),
                call(156, 62, mock.character_sprites, 0, 0, 16, 32, 1),
                _character_shadow_call(160, 108),
                call(160, 92, mock.character_sprites, 0, 32, 16, 32, 1),
                call(
                    164,
                    120,
                    mock.character_sprites,
                    NEAR_DEATH_SPRITE_SOURCE_X,
                    64,
                    16,
                    32,
                    1,
                ),
                call(
                    168,
                    148,
                    mock.character_sprites,
                    DEAD_SPRITE_SOURCE_X,
                    96,
                    DEAD_SPRITE_WIDTH,
                    32,
                    1,
                ),
            ],
        )

    def test_incapacitated_fairy_is_grounded_until_recovery(self) -> None:
        for field, value in (("sleeping", 2), ("paralyzed", True), ("stunned", True)):
            with self.subTest(field=field):
                member = SimpleNamespace(
                    formation_row=FormationRow.FRONT,
                    is_dead=False,
                    is_dying=False,
                    definition=SimpleNamespace(key="Fiora", race=Race.FAIRY),
                    sleeping=0,
                    paralyzed=False,
                )
                setattr(member, field, value)
                mock = BattleScreenMock.__new__(BattleScreenMock)
                mock.character_sprites = object()
                mock.party_visuals = (
                    SimpleNamespace(member=member, battle_sprite=0),
                )
                mock.phase = BattleMockPhase.COMMAND
                mock.active_party_index = None
                mock.defending_party_indexes = {0}

                for frame in range(0, FLOATING_CYCLE_FRAMES, FLOATING_PHASE_FRAMES):
                    with (
                        self.subTest(frame=frame),
                        patch("tools.screen_mocks.battle.pyxel.frame_count", frame),
                        patch("tools.screen_mocks.battle.pyxel.blt") as blt,
                    ):
                        mock._draw_party()
                        blt.assert_called_once_with(
                            156, 64, mock.character_sprites,
                            NEAR_DEATH_SPRITE_SOURCE_X, 0, 16, 32, 1,
                        )

                setattr(member, field, 0)
                mock.defending_party_indexes.clear()
                with (
                    patch("tools.screen_mocks.battle.pyxel.frame_count", 0),
                    patch("tools.screen_mocks.battle.pyxel.blt") as blt,
                ):
                    mock._draw_party()
                self.assertEqual(blt.call_args_list, [
                    _character_shadow_call(156, 80),
                    call(156, 62, mock.character_sprites, 0, 0, 16, 32, 1),
                ])

    def test_dying_fairy_floats_with_shadow_during_temporary_damage_pose(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.character_sprites = object()
        mock.party_visuals = (
            SimpleNamespace(
                member=SimpleNamespace(
                    formation_row=FormationRow.FRONT,
                    is_dead=False,
                    is_dying=True,
                    definition=SimpleNamespace(key="Fiora", race=Race.FAIRY),
                ),
                battle_sprite=2,
            ),
        )
        mock.phase = BattleMockPhase.MONSTER_ACTION
        mock.active_party_index = None
        mock.monster_attack_target_index = 0
        mock.monster_attack_damage = 15
        mock.monster_attack_animation_frame = 0
        mock.defending_party_indexes = set()

        with (
            patch("tools.screen_mocks.battle.pyxel.frame_count", 0),
            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
        ):
            mock._draw_party()

        self.assertEqual(
            blt.call_args_list,
            [
                _character_shadow_call(164, 80),
                call(
                    164,
                    62,
                    mock.character_sprites,
                    MONSTER_DAMAGE_SPRITE_SOURCE_X,
                    64,
                    16,
                    32,
                    1,
                ),
            ],
        )

    def test_fairy_ailments_do_not_hide_shadow_for_a_floating_pose(self) -> None:
        for field, value in (
            ("silenced", 1),
            ("confused", 1),
        ):
            with self.subTest(field=field):
                member = SimpleNamespace(
                    formation_row=FormationRow.FRONT,
                    is_dead=False,
                    is_dying=False,
                    definition=SimpleNamespace(key="Fiora", race=Race.FAIRY),
                    poisoned=False,
                    sleeping=0,
                    paralyzed=False,
                    stunned=False,
                    confused=0,
                )
                setattr(member, field, value)
                mock = BattleScreenMock.__new__(BattleScreenMock)
                mock.character_sprites = object()
                mock.party_visuals = (
                    SimpleNamespace(member=member, battle_sprite=0),
                )
                mock.phase = BattleMockPhase.COMMAND
                mock.active_party_index = None
                mock.defending_party_indexes = set()

                with (
                    patch("tools.screen_mocks.battle.pyxel.frame_count", 0),
                    patch("tools.screen_mocks.battle.pyxel.blt") as blt,
                ):
                    mock._draw_party()

                self.assertEqual(
                    blt.call_args_list,
                    [
                        _character_shadow_call(156, 80),
                        call(
                            156,
                            62,
                            mock.character_sprites,
                            0,
                            0,
                            16,
                            32,
                            1,
                        ),
                    ],
                )

    def test_fairy_attack_composite_floats_as_one_unit(self) -> None:
        pose = AttackPoseDefinition("SPEAR-1_2", "SPEAR-1", "2", 2, ())
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party_visuals = (
            SimpleNamespace(
                member=SimpleNamespace(
                    formation_row=FormationRow.FRONT,
                    is_dead=False,
                    definition=SimpleNamespace(key="Fiora", race=Race.FAIRY),
                ),
                battle_sprite=0,
            ),
        )
        mock.phase = BattleMockPhase.ATTACK_PRESENTATION
        mock.active_party_index = None
        mock.action_party_index = 0
        mock.attack_presentation = SimpleNamespace(pose=pose)
        mock._party_draw_position = Mock(return_value=(140, 64))
        mock._draw_attack_composite = Mock()

        with (
            patch("tools.screen_mocks.battle.pyxel.frame_count", 0),
            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
        ):
            mock._draw_party()

        self.assertEqual(blt.call_args, _character_shadow_call(140, 80))
        mock._draw_attack_composite.assert_called_once_with(0, 140, 62, pose)

    def test_spell_caster_advances_at_da2_speed_and_uses_defense_pose(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.active_party_index = 0
        mock.party_visuals = (
            SimpleNamespace(
                member=SimpleNamespace(formation_row=FormationRow.FRONT)
            ),
        )
        mock.phase = BattleMockPhase.SPELL
        mock.action_party_index = None
        mock.action_offset_x = 0
        mock.action_motion_frame = 0
        mock.action_returning = False
        mock.action_uses_cast_pose = False

        mock._begin_action_motion(use_cast_pose=True)
        for _frame in range(ACTION_MOVE_DISTANCE // ACTION_MOVE_SPEED):
            mock._update_action_motion()

        self.assertEqual(ACTION_MOVE_SPEED, 2)
        self.assertEqual(mock._party_draw_position(0), (140, 64))
        self.assertEqual(SPELL_CAST_SPRITE_SOURCE_X, DEFEND_SPRITE_SOURCE_X)
        self.assertEqual(
            mock._party_sprite_source_x(0),
            SPELL_CAST_SPRITE_SOURCE_X,
        )

    def test_attack_timing_uses_adjusted_sixty_fps_frames(self) -> None:
        self.assertEqual(ATTACK_POSE_RAISE_FRAME_COUNT, 3)
        self.assertEqual(ATTACK_POSE_SWING_FRAME_COUNT, 8)
        self.assertEqual(ATTACK_MOTION_FRAME_COUNT, 11)
        self.assertEqual(DUAL_WIELD_ATTACK_INTERVAL_FRAME_COUNT, 3)
        self.assertEqual(ATTACK_HIT_PATTERN_FRAME_COUNT, 5)
        self.assertEqual(ATTACK_HIT_FRAME_COUNT, 15)
        self.assertEqual(DAMAGE_POPUP_LAST_FRAME_HOLD_COUNT, 3)
        self.assertEqual(ATTACK_DAMAGE_POPUP_DELAY_FRAME_COUNT, 10)
        self.assertEqual(ATTACK_DAMAGE_FRAME_COUNT, 35)

        first = Mock(spec=AttackPoseDefinition)
        second = Mock(spec=AttackPoseDefinition)
        presentation = _attack_presentation(0, 10, (first, second), 1)
        self.assertIs(presentation.pose, first)
        presentation.elapsed_frame = ATTACK_POSE_RAISE_FRAME_COUNT
        self.assertIs(presentation.pose, second)
        presentation.elapsed_frame = ATTACK_MOTION_FRAME_COUNT
        self.assertIsNone(presentation.pose)

    def test_throwing_motion_follows_poses_with_alternating_projectile(self) -> None:
        first_pose = Mock(spec=AttackPoseDefinition)
        second_pose = Mock(spec=AttackPoseDefinition)
        kunai = AttackWeaponSprite(7, -14, 5, "front", False, False)
        rotated = AttackWeaponSprite(9, -14, 5, "front", False, False)
        pose_change_frame = ATTACK_POSE_RAISE_FRAME_COUNT
        projectile_start_frame = pose_change_frame + ATTACK_POSE_SWING_FRAME_COUNT
        projectile_frame_count = 8
        hit_start_frame = (
            projectile_start_frame + projectile_frame_count - 1
        )
        strike = BattleAttackStrike(
            damage=10,
            poses=(first_pose, second_pose),
            effect_row=None,
            motion_start_frame=0,
            hit_start_frame=hit_start_frame,
            pose_change_frame=pose_change_frame,
            projectile_sprites=(kunai, rotated),
            projectile_frame_count=projectile_frame_count,
        )

        self.assertEqual(THROWING_PROJECTILE_SPEED, 16)
        self.assertEqual(THROWING_PROJECTILE_PATTERN_FRAME_COUNT, 2)
        self.assertIs(strike.pose_at(pose_change_frame - 1), first_pose)
        self.assertIs(strike.pose_at(pose_change_frame), second_pose)
        self.assertIsNone(strike.pose_at(projectile_start_frame))
        self.assertIs(strike.projectile_at(projectile_start_frame), kunai)
        self.assertIs(strike.projectile_at(projectile_start_frame + 1), kunai)
        self.assertIs(strike.projectile_at(projectile_start_frame + 2), rotated)
        self.assertIs(strike.projectile_at(hit_start_frame), rotated)
        self.assertEqual(
            strike.motion_end_frame,
            projectile_start_frame + projectile_frame_count,
        )

    def test_throwing_projectile_uses_fixed_speed_and_shorter_near_travel(self) -> None:
        self.assertEqual(throwing_projectile_frame_count((0, 0), (24, 0)), 3)
        self.assertEqual(throwing_projectile_frame_count((0, 0), (120, 0)), 9)
        self.assertEqual(throwing_projectile_position((0, 0), (30, 0), 1), (16, 0))
        self.assertEqual(throwing_projectile_position((0, 0), (30, 0), 2), (30, 0))

    def test_draws_throwing_projectile_from_authored_pose_to_target_center(self) -> None:
        first = AttackWeaponSprite(8, -9, 1, "back", False, False)
        second = AttackWeaponSprite(9, -9, 1, "back", False, False)
        projectile_start_frame = (
            ATTACK_POSE_RAISE_FRAME_COUNT + ATTACK_POSE_SWING_FRAME_COUNT
        )
        projectile_frame_count = throwing_projectile_frame_count(
            (131, 65),
            (28, 72),
        )
        strike = BattleAttackStrike(
            damage=10,
            poses=(),
            effect_row=None,
            motion_start_frame=0,
            hit_start_frame=(
                projectile_start_frame + projectile_frame_count - 1
            ),
            pose_change_frame=ATTACK_POSE_RAISE_FRAME_COUNT,
            projectile_sprites=(first, second),
            projectile_frame_count=projectile_frame_count,
        )
        presentation = BattleAttackPresentation(0, (strike,))
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.ATTACK_PRESENTATION
        mock.attack_presentation = presentation
        mock.action_party_index = 0
        mock._party_draw_position = Mock(return_value=(140, 64))
        mock._spell_effect_anchor = Mock(return_value=(36, 80))

        presentation.elapsed_frame = projectile_start_frame
        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_party_attack_projectile()
        self.assertEqual(
            blt.call_args.args,
            (
                131,
                65,
                0,
                8 * ATTACK_WEAPON_SPRITE_SIZE,
                ATTACK_WEAPON_SPRITE_Y,
                ATTACK_WEAPON_SPRITE_SIZE,
                ATTACK_WEAPON_SPRITE_SIZE,
                1,
            ),
        )

        presentation.elapsed_frame = strike.hit_start_frame
        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_party_attack_projectile()
        self.assertEqual(blt.call_args.args[:2], (28, 72))
        self.assertEqual(
            blt.call_args.args[3],
            strike.projectile_at(strike.hit_start_frame).image
            * ATTACK_WEAPON_SPRITE_SIZE,
        )

    def test_aim_holds_the_first_pose_until_the_reticle_finishes(self) -> None:
        first = Mock(spec=AttackPoseDefinition)
        second = Mock(spec=AttackPoseDefinition)
        presentation = _attack_presentation(
            0,
            10,
            (first, second),
            1,
            is_aimed=True,
        )

        self.assertEqual(AIM_RETICLE_MOVE_FRAME_COUNT, 4)
        self.assertEqual(AIM_RETICLE_HOLD_FRAME_COUNT, 6)
        self.assertEqual(AIM_GUARD_WAIT_FRAME_COUNT, 12)
        self.assertEqual(AIM_ATTACK_HIT_START_FRAME, 22)
        self.assertIsNone(presentation.aim_reticle_distance)
        self.assertFalse(presentation.aim_reticle_moving)
        self.assertTrue(presentation.aim_guard_pose_visible)
        self.assertIsNone(presentation.pose)

        presentation.elapsed_frame = AIM_RETICLE_START_FRAME
        self.assertEqual(presentation.aim_reticle_distance, 32)
        self.assertTrue(presentation.aim_reticle_moving)
        self.assertTrue(presentation.aim_guard_pose_visible)
        self.assertIsNone(presentation.pose)

        presentation.elapsed_frame = (
            AIM_RETICLE_START_FRAME + AIM_RETICLE_MOVE_FRAME_COUNT
        )
        self.assertEqual(presentation.aim_reticle_distance, 8)
        self.assertFalse(presentation.aim_reticle_moving)
        self.assertFalse(presentation.aim_guard_pose_visible)
        self.assertTrue(presentation.aim_reticle_center_visible)
        self.assertIs(presentation.pose, first)

        presentation.elapsed_frame = AIM_ATTACK_HIT_START_FRAME - 1
        self.assertTrue(presentation.aim_reticle_center_visible)
        presentation.elapsed_frame = AIM_ATTACK_HIT_START_FRAME
        self.assertIsNone(presentation.aim_reticle_distance)
        self.assertFalse(presentation.aim_reticle_center_visible)
        self.assertIs(presentation.pose, second)

    def test_aim_uses_defense_pose_before_and_while_the_reticle_moves(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.ATTACK_PRESENTATION
        mock.action_party_index = 0
        mock.action_offset_x = ACTION_MOVE_DISTANCE
        mock.action_returning = False
        mock.action_landing_guard_frames_remaining = 0
        mock.attack_presentation = _attack_presentation(
            0,
            10,
            (),
            1,
            is_aimed=True,
            elapsed_frame=AIM_GUARD_WAIT_FRAME_COUNT - 1,
        )
        mock.party_visuals = (
            SimpleNamespace(member=SimpleNamespace(hp=10, is_dying=False)),
        )

        self.assertEqual(mock._party_sprite_source_x(0), DEFEND_SPRITE_SOURCE_X)

    def test_aim_reticle_converges_around_the_monster_center(self) -> None:
        monster = BattleMockMonster(
            key="monster",
            names={},
            image_id="0",
            width=64,
            height=64,
            icon_x=0,
            icon_y=0,
            is_front_row=True,
            state=MonsterBattleState(max_hp=20),
            agility=12,
        )
        presentation = _attack_presentation(
            0,
            10,
            (),
            1,
            is_aimed=True,
            elapsed_frame=AIM_GUARD_WAIT_FRAME_COUNT - 1,
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.ATTACK_PRESENTATION
        mock.attack_presentation = presentation
        mock.monsters = (monster,)

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_aim_reticle()
        blt.assert_not_called()

        presentation.elapsed_frame = (
            AIM_RETICLE_START_FRAME + AIM_RETICLE_MOVE_FRAME_COUNT
        )
        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_aim_reticle()

        center_x = MONSTER_POSITIONS[0][0] + monster.width // 2
        center_y = MONSTER_POSITIONS[0][1] + monster.height // 2
        self.assertEqual(AIM_RETICLE_START_DISTANCE, 32)
        self.assertEqual(AIM_RETICLE_END_DISTANCE, 8)
        self.assertEqual(
            blt.call_args_list,
            [
                call(center_x - 12, center_y - 12, 0, 0, 128, 8, 8, 1),
                call(center_x + 4, center_y - 12, 0, 8, 128, 8, 8, 1),
                call(center_x - 12, center_y + 4, 0, 0, 136, 8, 8, 1),
                call(center_x + 4, center_y + 4, 0, 8, 136, 8, 8, 1),
                call(
                    center_x - 8,
                    center_y - 8,
                    0,
                    *AIM_RETICLE_CENTER_SOURCE,
                    16,
                    16,
                    1,
                ),
            ],
        )

    def test_attack_composite_draws_back_weapon_character_and_front_weapon(self) -> None:
        pose = AttackPoseDefinition(
            "SPEAR-1_2",
            "SPEAR-1",
            "2",
            2,
            (
                AttackWeaponSprite(10, -12, 7, "back", False, False),
                AttackWeaponSprite(11, -11, 6, "front", True, True),
            ),
            {"FAIRY": -3, "HUMAN": 2},
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.character_sprites = object()
        mock.party_visuals = (
            SimpleNamespace(battle_sprite=1, member=SimpleNamespace(definition=SimpleNamespace(race="FAIRY"))),
        )

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_attack_composite(0, 140, 64, pose)

        self.assertEqual(
            blt.call_args_list,
            [
                call(128, 68, 0, 160, 32, 16, 16, 1),
                call(140, 64, mock.character_sprites, 32, 32, 16, 32, 1),
                call(129, 67, 0, 176, 32, -16, -16, 1),
            ],
        )
        mock.party_visuals[0].member.definition.race = "HUMAN"
        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_attack_composite(0, 140, 64, pose)
        self.assertEqual(blt.call_args_list[0].args[1], 73)
        self.assertEqual(blt.call_args_list[2].args[1], 72)

    def test_attack_return_uses_an_eight_frame_backward_jump(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party_visuals = (
            SimpleNamespace(member=SimpleNamespace(formation_row=FormationRow.FRONT)),
        )
        mock.phase = BattleMockPhase.ATTACK_PRESENTATION
        mock.action_party_index = 0
        mock.action_offset_x = ACTION_MOVE_DISTANCE
        mock.action_motion_frame = 0
        mock.action_returning = False
        mock.action_uses_cast_pose = False
        mock.action_landing_guard_frames_remaining = 0

        mock._begin_action_return(jump=True)
        self.assertEqual(mock.action_return_frame, 1)
        for frame, y in enumerate((60, 57, 56, 57, 58, 59, 61, 64), start=1):
            if frame > 1:
                mock._update_action_motion()
            self.assertEqual(mock._party_draw_position(0), (140 + frame * 2, y))
        self.assertEqual(
            mock.action_landing_guard_frames_remaining,
            ATTACK_LANDING_GUARD_FRAME_COUNT,
        )
        self.assertEqual(mock._party_sprite_source_x(0), DEFEND_SPRITE_SOURCE_X)
        for _frame in range(ATTACK_LANDING_GUARD_FRAME_COUNT - 1):
            mock._update_action_motion()
            self.assertEqual(
                mock._party_sprite_source_x(0),
                DEFEND_SPRITE_SOURCE_X,
            )
        mock._update_action_motion()
        self.assertIsNone(mock.action_party_index)
        self.assertEqual(mock._party_draw_position(0), (156, 64))

    def test_auto_attack_jumps_forward_then_walks_back(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party_visuals = (
            SimpleNamespace(member=SimpleNamespace(formation_row=FormationRow.FRONT)),
        )
        mock.phase = BattleMockPhase.TARGET
        mock.active_party_index = 0
        mock.action_offset_x = 0
        mock.action_motion_frame = 0
        mock._begin_action_motion(use_cast_pose=False, jump=True)

        for frame, y in enumerate((61, 59, 58, 57, 56, 57, 60, 64), start=1):
            mock._update_action_motion()
            self.assertEqual(mock._party_draw_position(0), (156 - frame * 2, y))
            if frame == 4:
                self.assertEqual(mock._party_sprite_source_x(0), 0)

        mock._begin_action_return()
        for frame in range(1, 9):
            mock._update_action_motion()
            self.assertEqual(mock._party_draw_position(0), (140 + frame * 2, 64))
            if frame < 8:
                self.assertEqual(
                    mock._party_sprite_source_x(0),
                    ((8 + frame) // FORMATION_WALK_PATTERN_FRAME_COUNT) % 2
                    * FORMATION_SPRITE_STEP_X,
                )
        self.assertIsNone(mock.action_party_index)
        self.assertFalse(mock.action_forward_jump)
        self.assertEqual(mock.action_landing_guard_frames_remaining, 0)

    def test_jump_attack_wait_and_walk_return_survive_cancelling_auto(self) -> None:
        cases = (
            (auto_active, strike_count, is_focused)
            for auto_active in (True, False)
            for strike_count in (1, 2)
            for is_focused in (True, False)
        )
        for auto_active, strike_count, is_focused in cases:
            with self.subTest(
                auto_active=auto_active, strike_count=strike_count, is_focused=is_focused
            ):
                mock = BattleScreenMock.__new__(BattleScreenMock)
                mock.auto_battle_active = auto_active
                mock.action_forward_jump = True
                mock.action_returning = False
                mock.action_offset_x = ACTION_MOVE_DISTANCE
                mock.monsters = (_damage_test_monster(),)
                mock.attack_presentation = _attack_presentation(
                    target_index=0,
                    damage=0,
                    poses=(),
                    effect_row=None,
                    is_hit=False,
                    damage_applied=True,
                    is_focused=is_focused,
                    elapsed_frame=ATTACK_MOTION_FRAME_COUNT - 1,
                )
                mock.attack_presentation.progression_recorded = True
                if strike_count == 2:
                    start_frame = (
                        mock.attack_presentation.motion_frame_count
                        + DUAL_WIELD_ATTACK_INTERVAL_FRAME_COUNT
                    )
                    mock.attack_presentation.strikes += (
                        BattleAttackStrike(
                            damage=0,
                            poses=(),
                            effect_row=None,
                            motion_start_frame=start_frame,
                            hit_start_frame=start_frame + ATTACK_POSE_RAISE_FRAME_COUNT,
                            is_hit=False,
                            damage_applied=True,
                        ),
                    )
                mock.attack_presentation.elapsed_frame = (
                    mock.attack_presentation.motion_frame_count - 1
                )
                mock._begin_action_return = Mock()
                mock._complete_current_turn = Mock()

                base_wait_frames = 18 if is_focused else 6
                self.assertEqual(
                    FOCUSED_ATTACK_RETURN_WAIT_FRAME_COUNT
                    if is_focused else JUMP_ATTACK_RETURN_WAIT_FRAME_COUNT,
                    base_wait_frames,
                )
                wait_frames = base_wait_frames + 18
                for _frame in range(wait_frames):
                    mock._update_attack_presentation()
                    mock._begin_action_return.assert_not_called()
                    self.assertFalse(mock.attack_presentation.return_started)
                    self.assertEqual(mock.action_offset_x, ACTION_MOVE_DISTANCE)
                mock._update_attack_presentation()

                mock._begin_action_return.assert_called_once_with(jump=False)

    def test_missed_attack_waits_at_target_and_returns_before_next_turn(self) -> None:
        for auto in (False, True):
            with self.subTest(auto=auto):
                mock = BattleScreenMock.__new__(BattleScreenMock)
                mock.active_party_index = 0
                mock.phase = BattleMockPhase.ATTACK_PRESENTATION
                mock.auto_battle_active = auto
                mock.action_offset_x = ACTION_MOVE_DISTANCE
                mock.action_motion_frame = 0
                mock._begin_action_motion(use_cast_pose=False, jump=auto)
                mock.monsters = (_damage_test_monster(),)
                mock.input_reader = Mock()
                mock.input_reader.poll.return_value = InputState()
                mock._refresh_input_guide = Mock()
                mock._complete_current_turn = Mock()
                presentation = _attack_presentation(
                    0, 0, (), None, is_hit=False, damage_applied=True,
                    elapsed_frame=ATTACK_MOTION_FRAME_COUNT - 1,
                )
                presentation.progression_recorded = True
                mock.attack_presentation = presentation

                for _frame in range(24 if auto else 16):
                    mock.update()
                    self.assertEqual(mock.action_offset_x, ACTION_MOVE_DISTANCE)
                    self.assertFalse(mock.action_returning)
                    mock._complete_current_turn.assert_not_called()
                mock.update()
                self.assertTrue(mock.action_returning)
                self.assertEqual(mock.action_return_jump, not auto)

                return_duration = (
                    ACTION_MOVE_DISTANCE // ACTION_MOVE_SPEED if auto
                    else ATTACK_RETURN_JUMP_FRAME_COUNT - 1 + ATTACK_LANDING_GUARD_FRAME_COUNT
                )
                for _frame in range(return_duration):
                    mock._complete_current_turn.assert_not_called()
                    mock.update()
                self.assertIsNone(mock.action_party_index)
                self.assertTrue(presentation.result_complete)
                mock._complete_current_turn.assert_called_once_with()

    def test_single_normal_attack_result_duration_and_next_turn_timing(self) -> None:
        for attacker, auto_battle in (
            ("enemy", False), ("enemy", True), ("ally", False), ("ally", True),
        ):
            for hit in (True, False):
                with self.subTest(attacker=attacker, auto_battle=auto_battle, hit=hit):
                    scene = BattleScreenMock.__new__(BattleScreenMock)
                    scene.auto_battle_active = auto_battle
                    scene.command_window = Mock()
                    scene.command_cursor = Mock()
                    scene.input_reader = Mock()
                    scene.input_reader.poll.return_value = InputState()
                    scene._refresh_input_guide = Mock()
                    scene._refresh_party_text_colors = Mock()
                    scene._activate_timeline_head = Mock()
                    damage = 5 if hit else 0
                    monster = _damage_test_monster()
                    scene.monsters = (monster,)
                    if attacker == "enemy":
                        scene.phase = BattleMockPhase.MONSTER_ACTION
                        scene.party = (SimpleNamespace(hp=20, max_hp=20),)
                        scene._party_draw_position = Mock(return_value=(170, 64))
                        scene._refresh_party_hp_text = Mock()
                        scene.monster_action = MonsterAction.ATTACK
                        scene.monster_attack_target_index = 0
                        scene.monster_attack_damage = damage
                        scene.monster_attack_animation_frame = 0
                        actor = monster
                        draw_result = scene._draw_monster_attack_result
                    else:
                        scene.phase = BattleMockPhase.ATTACK_PRESENTATION
                        scene.active_party_index = 0
                        scene.action_offset_x = ACTION_MOVE_DISTANCE
                        scene.action_motion_frame = 0
                        scene._begin_action_motion(use_cast_pose=False, jump=scene.auto_battle_active)
                        scene.attack_presentation = _attack_presentation(
                            0, damage, (), None, is_hit=hit, damage_applied=True,
                        )
                        scene.attack_presentation.progression_recorded = True
                        scene._complete_current_turn = scene._start_timeline_animation
                        actor = SimpleNamespace(agility=12)
                        draw_result = scene._draw_party_attack_damage
                    next_actor = SimpleNamespace(agility=12)
                    scene._timeline_order = TimelineOrder((
                        TimelineEntry(actor, actor.agility, 64),
                        TimelineEntry(next_actor, next_actor.agility, 62),
                    ))
                    scene.timeline = scene._timeline_order.actors

                    displayed_frames = []
                    with patch("scenes.battle.pyxel.blt") as blt:
                        for frame in range(80):
                            blt.reset_mock()
                            draw_result()
                            if blt.called:
                                displayed_frames.append(frame)
                            if scene._activate_timeline_head.called:
                                break
                            scene.update()
                        else:
                            self.fail("the next turn did not start")

                    if attacker == "enemy":
                        self.assertEqual(displayed_frames, list(range(0 if hit else 2, 35)))
                        self.assertEqual(frame, 53)
                    else:
                        first_display = displayed_frames[0]
                        self.assertEqual(
                            displayed_frames, list(range(first_display, first_display + 35)),
                        )
                        next_turn_delay = 56 if auto_battle and not hit else 53
                        self.assertEqual(frame - first_display, next_turn_delay)
                    self.assertIs(scene.timeline[0], next_actor)

    def test_attack_damage_popup_starts_ten_frames_after_hit_effect(self) -> None:
        monster = BattleMockMonster(
            key="monster",
            names={},
            image_id="0",
            width=64,
            height=64,
            icon_x=0,
            icon_y=0,
            is_front_row=True,
            state=MonsterBattleState(max_hp=20),
            agility=12,
        )
        presentation = _attack_presentation(
            0,
            12,
            (),
            2,
            elapsed_frame=ATTACK_HIT_START_FRAME,
            damage_applied=True,
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.ATTACK_PRESENTATION
        mock.attack_presentation = presentation
        mock.attack_effect_image = object()
        mock.monsters = (monster,)

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_party_attack_effect()
            mock._draw_party_attack_damage()

        self.assertEqual(
            blt.call_args_list,
            [
                call(
                    MONSTER_POSITIONS[0][0],
                    MONSTER_POSITIONS[0][1] + 8,
                    mock.attack_effect_image,
                    0,
                    128,
                    64,
                    64,
                    1,
                ),
            ],
        )

        presentation.elapsed_frame += ATTACK_DAMAGE_POPUP_DELAY_FRAME_COUNT
        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_party_attack_damage()

        self.assertEqual(
            blt.call_args_list,
            [
                call(
                    28,
                    MONSTER_POSITIONS[0][1] + monster.height - 10,
                    0,
                    DAMAGE_NUMBER_SPRITE_X + 8,
                    DAMAGE_NUMBER_SPRITE_Y,
                    8,
                    8,
                    1,
                ),
                call(
                    36,
                    MONSTER_POSITIONS[0][1] + monster.height - 10,
                    0,
                    DAMAGE_NUMBER_SPRITE_X + 16,
                    DAMAGE_NUMBER_SPRITE_Y,
                    8,
                    8,
                    1,
                ),
            ],
        )

    def test_party_attack_miss_keeps_hp_and_does_not_play_hit_effect(self) -> None:
        monster = BattleMockMonster(
            key="monster",
            names={},
            image_id="0",
            width=64,
            height=64,
            icon_x=0,
            icon_y=0,
            is_front_row=True,
            state=MonsterBattleState(max_hp=20),
            agility=12,
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.ATTACK_PRESENTATION
        mock.monsters = (monster,)
        mock.attack_effect_image = object()
        mock.attack_presentation = _attack_presentation(
            target_index=0,
            damage=0,
            poses=(),
            effect_row=2,
            is_hit=False,
            elapsed_frame=ATTACK_HIT_START_FRAME - 1,
        )

        with (
            patch("scenes.battle.play_se") as play_se,
            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
        ):
            mock._update_attack_presentation()
            mock.attack_presentation.elapsed_frame += 2
            mock._draw_party_attack_effect()
            mock._draw_party_attack_damage()

        self.assertEqual(monster.state.hp, 20)
        self.assertTrue(mock.attack_presentation.strikes[0].damage_applied)
        play_se.assert_not_called()
        blt.assert_called_once_with(
            28,
            MONSTER_POSITIONS[0][1] + monster.height - 8,
            0,
            MISS_SPRITE_SOURCE_X,
            DAMAGE_NUMBER_SPRITE_Y,
            MISS_SPRITE_WIDTH,
            8,
            1,
        )

    def test_confused_friendly_attack_draws_impact_and_damage_over_ally(self) -> None:
        presentation = _attack_presentation(
            1,
            12,
            (),
            2,
            elapsed_frame=ATTACK_HIT_START_FRAME,
            damage_applied=True,
            target_side="ally",
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.ATTACK_PRESENTATION
        mock.attack_presentation = presentation
        mock.attack_effect_image = object()
        mock._party_draw_position = Mock(return_value=(156, 64))

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_party_attack_effect()

        blt.assert_called_once_with(
            132,
            56,
            mock.attack_effect_image,
            0,
            128,
            ATTACK_EFFECT_CELL_SIZE,
            ATTACK_EFFECT_CELL_SIZE,
            1,
        )

        presentation.elapsed_frame += ATTACK_DAMAGE_POPUP_DELAY_FRAME_COUNT
        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_party_attack_damage()

        self.assertEqual(
            blt.call_args_list,
            [
                call(
                    162,
                    78,
                    0,
                    DAMAGE_NUMBER_SPRITE_X + 8,
                    DAMAGE_NUMBER_SPRITE_Y,
                    8,
                    8,
                    1,
                ),
                call(
                    170,
                    78,
                    0,
                    DAMAGE_NUMBER_SPRITE_X + 16,
                    DAMAGE_NUMBER_SPRITE_Y,
                    8,
                    8,
                    1,
                ),
            ],
        )

    def test_attack_records_weapon_before_return_clears_the_actor(self) -> None:
        monster = BattleMockMonster(
            key="monster",
            names={},
            image_id="0",
            width=64,
            height=64,
            icon_x=0,
            icon_y=0,
            is_front_row=True,
            state=MonsterBattleState(max_hp=10),
            agility=12,
            level=1,
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (monster,)
        mock.action_party_index = 0
        mock.attack_presentation = _attack_presentation(
            target_index=0,
            damage=10,
            poses=(),
            effect_row=2,
            elapsed_frame=ATTACK_HIT_START_FRAME - 1,
        )
        mock._record_equipped_weapon_action = Mock()

        with patch("scenes.battle.play_se"):
            mock._update_attack_presentation()

        mock._record_equipped_weapon_action.assert_called_once_with(
            0,
            (1,),
            weapon_slots=(EquipmentSlot.RIGHT,),
            defeated_enemy_keys=("monster",),
            critical=False,
            two_handed=False,
        )

        # The actor is cleared well before the damage popup finishes. The
        # proficiency fact must already be retained and must not be recorded twice.
        mock.action_party_index = None
        mock.attack_presentation.elapsed_frame = (
            ATTACK_HIT_START_FRAME
            + ATTACK_DAMAGE_POPUP_DELAY_FRAME_COUNT
            + ATTACK_DAMAGE_FRAME_COUNT
            - 1
        )
        mock._begin_monster_death = Mock()
        mock._update_attack_presentation()

        mock._record_equipped_weapon_action.assert_called_once()

    def test_critical_attack_records_weapon_progression_bonus(self) -> None:
        monster = _damage_test_monster(hp=10)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (monster,)
        mock.action_party_index = 0
        mock.attack_presentation = _attack_presentation(
            target_index=0,
            damage=10,
            poses=(),
            effect_row=2,
            is_critical=True,
            elapsed_frame=ATTACK_HIT_START_FRAME - 1,
        )
        mock._record_equipped_weapon_action = Mock()

        with patch("scenes.battle.play_se"):
            mock._update_attack_presentation()

        mock._record_equipped_weapon_action.assert_called_once_with(
            0,
            (1,),
            weapon_slots=(EquipmentSlot.RIGHT,),
            defeated_enemy_keys=("damage-monster-0",),
            critical=True,
            two_handed=False,
        )

    def test_missed_attack_still_records_weapon_proficiency(self) -> None:
        monster = BattleMockMonster(
            key="monster",
            names={},
            image_id="0",
            width=64,
            height=64,
            icon_x=0,
            icon_y=0,
            is_front_row=True,
            state=MonsterBattleState(max_hp=10),
            agility=12,
            level=1,
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (monster,)
        mock.action_party_index = 0
        mock.attack_presentation = _attack_presentation(
            target_index=0,
            damage=0,
            poses=(),
            effect_row=2,
            is_hit=False,
            elapsed_frame=ATTACK_HIT_START_FRAME - 1,
        )
        mock._record_equipped_weapon_action = Mock()

        mock._update_attack_presentation()

        mock._record_equipped_weapon_action.assert_called_once_with(
            0,
            (1,),
            weapon_slots=(EquipmentSlot.RIGHT,),
            defeated_enemy_keys=(),
            critical=False,
            two_handed=False,
        )

    def test_weapon_progression_records_shield_use_and_two_handed_bonus(self) -> None:
        items = load_mock_items()
        cases = (
            ("KATANA", None, True),
            ("KATANA", "MIRROR SHIELD", False),
            ("BRONZE SPEAR", None, False),
        )
        for weapon_key, shield_key, expected in cases:
            with self.subTest(weapon=weapon_key, shield=shield_key):
                member, = load_mock_party(items, load_mock_skills(), character_keys=("Kagetora",))
                member.equipment = member.equipment.replaced({
                    EquipmentSlot.RIGHT: items[weapon_key],
                    EquipmentSlot.LEFT: items[shield_key] if shield_key else None,
                    EquipmentSlot.ARM: items["GIANT GLOVES"],
                })
                scene = BattleScreenMock.__new__(BattleScreenMock)
                scene.party = (member,)
                scene.action_party_index = 0
                scene.monsters = (_damage_test_monster(),)
                scene.selected_command = BattleCommand.ATTACK
                scene.target_cursor = Mock()
                scene.command_window = Mock()
                scene._refresh_monster_name_colors = Mock()
                scene.progression = Mock()

                with patch("scenes.battle.resolve_physical_attack", return_value=SimpleNamespace(
                    hit=False, damage=0, critical=False,
                )):
                    self.assertTrue(scene._start_member_attack(0, 0))
                scene.attack_presentation.elapsed_frame = scene.attack_presentation.hit_start_frame - 1
                scene._update_attack_presentation()

                trained_items = (items[weapon_key],)
                if shield_key:
                    trained_items += (items[shield_key],)
                scene.progression.record_weapon_action.assert_called_once_with(
                    member, trained_items, (1,),
                    defeated_enemy_keys=(), critical=False, two_handed=expected,
                )

    def test_weapon_progression_records_species_for_iai_and_dual_wield(
        self,
    ) -> None:
        cases = (
            (True, (0, 1, 2), (0, 1), (1, 1, 1)),
            (False, (0, 0), (0,), (1,)),
        )
        for is_iai, targets, defeated, levels in cases:
            with self.subTest(is_iai=is_iai):
                mock = BattleScreenMock.__new__(BattleScreenMock)
                mock.monsters = tuple(_damage_test_monster(index) for index in range(3))
                for index in defeated:
                    mock.monsters[index].state.defeat()
                mock.action_party_index = 0
                mock.attack_presentation = BattleAttackPresentation(
                    target_index=0,
                    strikes=tuple(
                        BattleAttackStrike(
                            damage=10,
                            poses=(),
                            effect_row=2,
                            motion_start_frame=0,
                            hit_start_frame=ATTACK_HIT_START_FRAME,
                            target_index=index,
                            damage_applied=True,
                            is_critical=order == 0,
                            weapon_slot=(
                                EquipmentSlot.RIGHT if is_iai or order == 0 else EquipmentSlot.LEFT
                            ),
                        )
                        for order, index in enumerate(targets)
                    ),
                    is_iai=is_iai,
                )
                mock._record_equipped_weapon_action = Mock()
                mock._begin_action_return = Mock()

                with patch("scenes.battle.play_se"):
                    mock._update_attack_presentation()
                    mock._update_attack_presentation()

                mock._record_equipped_weapon_action.assert_called_once_with(
                    0,
                    levels,
                    weapon_slots=(
                        (EquipmentSlot.RIGHT,) if is_iai else (EquipmentSlot.RIGHT, EquipmentSlot.LEFT)
                    ),
                    defeated_enemy_keys=tuple(f"damage-monster-{index}" for index in defeated),
                    critical=True,
                    two_handed=False,
                )

    def test_cancelled_spell_caster_walks_back_to_the_original_position(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.active_party_index = 0
        mock.party_visuals = (
            SimpleNamespace(
                member=SimpleNamespace(formation_row=FormationRow.FRONT)
            ),
        )
        mock.phase = BattleMockPhase.SPELL
        mock.action_party_index = 0
        mock.action_offset_x = ACTION_MOVE_DISTANCE
        mock.action_motion_frame = 0
        mock.action_returning = False
        mock.action_uses_cast_pose = True

        mock._begin_action_return()
        for _frame in range(ACTION_MOVE_DISTANCE // ACTION_MOVE_SPEED):
            mock._update_action_motion()

        self.assertIsNone(mock.action_party_index)
        self.assertEqual(mock._party_draw_position(0), (156, 64))
        self.assertEqual(mock._party_sprite_source_x(0), 0)

    def test_item_user_advances_without_using_the_spell_cast_pose(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.active_party_index = 0
        mock.party_visuals = (
            SimpleNamespace(
                member=SimpleNamespace(formation_row=FormationRow.FRONT)
            ),
        )
        mock.phase = BattleMockPhase.ITEM
        mock.action_party_index = None
        mock.action_offset_x = 0
        mock.action_motion_frame = 0
        mock.action_returning = False
        mock.action_uses_cast_pose = False

        mock._begin_action_motion(use_cast_pose=False)
        for _frame in range(ACTION_MOVE_DISTANCE // ACTION_MOVE_SPEED):
            mock._update_action_motion()

        self.assertEqual(mock._party_draw_position(0), (140, 64))
        self.assertEqual(mock._party_sprite_source_x(0), 0)

    def test_cancelled_item_selection_starts_the_return_movement(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.ITEM
        mock.selected_command = BattleCommand.ITEM
        mock.item_candidates = (Mock(),)
        mock.selected_item_index = 0
        mock.item_scroll_offset = 0
        mock.item_cursor = Mock()
        mock.action_party_index = 0
        mock.action_offset_x = ACTION_MOVE_DISTANCE
        mock.action_motion_frame = 0
        mock.action_returning = False
        mock.action_uses_cast_pose = False
        mock.item_window = Mock()
        mock.item_guide_window = Mock()
        mock._refresh_command_options = Mock()
        mock.command_cursor = Mock()
        mock.command_window = Mock()

        mock._cancel_item_selection()

        self.assertIs(mock.phase, BattleMockPhase.COMMAND)
        self.assertTrue(mock.action_returning)
        self.assertFalse(mock.action_uses_cast_pose)

    def test_party_entrance_jumps_quickly_with_two_frame_stagger(
        self,
    ) -> None:
        self.assertEqual(PARTY_ENTRANCE_START_X, SCREEN_WIDTH)
        self.assertEqual(PARTY_ENTRANCE_FRAME_COUNT, 10)
        self.assertEqual(PARTY_ENTRANCE_STAGGER_FRAME_COUNT, 2)
        self.assertEqual(PARTY_ENTRANCE_COMPLETE_FRAME, 14)
        self.assertEqual(BATTLE_ENTRANCE_FRAME_COUNT, 20)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.ENTRANCE
        mock.party_visuals = tuple(
            SimpleNamespace(
                member=SimpleNamespace(formation_row=FormationRow.FRONT)
            )
            for _index in range(3)
        )

        mock.entrance_animation_frame = 0
        self.assertEqual(
            mock._party_draw_position(0),
            (PARTY_ENTRANCE_START_X, 64 + PARTY_ENTRANCE_OFFSET_Y),
        )
        self.assertIsNone(mock._party_draw_position(1))

        mock.entrance_animation_frame = PARTY_ENTRANCE_STAGGER_FRAME_COUNT
        self.assertEqual(
            mock._party_draw_position(1),
            (PARTY_ENTRANCE_START_X, 92 + PARTY_ENTRANCE_OFFSET_Y),
        )

        mock.entrance_animation_frame = PARTY_ENTRANCE_FRAME_COUNT // 2
        midpoint = mock._party_draw_position(0)
        self.assertIsNotNone(midpoint)
        assert midpoint is not None
        self.assertGreater(midpoint[0], 156)
        self.assertLess(midpoint[0], PARTY_ENTRANCE_START_X)
        self.assertLess(midpoint[1], 64 + PARTY_ENTRANCE_OFFSET_Y)

        for index in range(3):
            mock.entrance_animation_frame = (
                PARTY_ENTRANCE_FRAME_COUNT
                + index * PARTY_ENTRANCE_STAGGER_FRAME_COUNT
            )
            self.assertEqual(
                mock._party_draw_position(index),
                (156 + index * 4, (64, 92, 120)[index]),
            )

    def test_dead_and_paralyzed_members_start_in_place_during_entrance(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.ENTRANCE
        members = (
            SimpleNamespace(hp=0, formation_row=FormationRow.FRONT),
            SimpleNamespace(hp=10, paralyzed=True, formation_row=FormationRow.BACK),
            SimpleNamespace(hp=1, is_dying=True, formation_row=FormationRow.FRONT),
        )
        mock.party_visuals = tuple(SimpleNamespace(member=m) for m in members)

        for frame in range(BATTLE_ENTRANCE_FRAME_COUNT):
            mock.entrance_animation_frame = frame
            self.assertEqual(mock._party_draw_position(0), (156, 64))
            self.assertEqual(mock._party_draw_position(1), (176, 92))

        mock.entrance_animation_frame = 2 * PARTY_ENTRANCE_STAGGER_FRAME_COUNT
        self.assertEqual(
            mock._party_draw_position(2),
            (PARTY_ENTRANCE_START_X, 120 + PARTY_ENTRANCE_OFFSET_Y),
        )

    def test_monster_images_and_timeline_icons_use_display_data(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        image = object()
        mock.monsters = (
            SimpleNamespace(
                key="Coyote", width=96, height=64, is_alive=True, shadow=0
            ),
        )
        mock.monster_images = {"Coyote": image}
        mock.blinking_monster_index = None
        mock.monster_blink_frames_remaining = 0
        mock.phase = BattleMockPhase.COMMAND
        mock.timeline = (
            SimpleNamespace(icon_x=224, icon_y=16),
        )
        mock.timeline_animation_phase = None

        with (
            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
            patch("tools.screen_mocks.battle.pyxel.rect"),
        ):
            mock._draw_monsters()
            mock._draw_timeline()

        self.assertEqual(
            blt.call_args_list,
            [
                call(20, 64, image, 0, 0, 96, 64, 1),
                call(70, 220, 1, 224, 16, 16, 16, 1),
                call(74, 216, 0, 88, 16, 8, 8, 1),
            ],
        )

    def test_monster_floats_above_fixed_shadow_during_entrance_and_waiting(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        monster = replace(_damage_test_monster(), height=96, shadow=1)
        mock.monsters = (monster,)
        mock.monster_images = {monster.key: object()}
        mock.monster_shadow = object()
        mock.blinking_monster_index = None
        mock.monster_blink_frames_remaining = 0

        for frame, offset in ((0, -2), (24, -2), (36, -1), (48, 0), (84, -1), (96, -2)):
            for phase in (BattleMockPhase.ENTRANCE, BattleMockPhase.COMMAND):
                with self.subTest(frame=frame, phase=phase):
                    mock.phase = phase
                    mock.entrance_animation_frame = frame
                    x, y = mock._monster_draw_position(0)
                    with (
                        patch("tools.screen_mocks.battle.pyxel.frame_count", frame),
                        patch("tools.screen_mocks.battle.pyxel.blt") as blt,
                    ):
                        mock._draw_monsters()
                    self.assertEqual(
                        blt.call_args_list,
                        [
                            call(x, y + 92, mock.monster_shadow, 0, 0, 64, 5, 1),
                            call(x, y + offset, mock.monster_images[monster.key], 0, 0, 64, 96, 1),
                        ],
                    )
                    if phase is BattleMockPhase.COMMAND:
                        self.assertEqual((x, y), (4, 64))

        monster = replace(monster, width=96, height=64)
        mock.monsters = (monster,)
        with (
            patch("tools.screen_mocks.battle.pyxel.frame_count", 48),
            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
        ):
            mock._draw_monsters()
        self.assertEqual(
            blt.call_args_list,
            [
                call(36, 124, mock.monster_shadow, 0, 0, 64, 5, 1),
                call(20, 64, mock.monster_images[monster.key], 0, 0, 96, 64, 1),
            ],
        )

        monster.state.defeat()
        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_monsters()
        blt.assert_not_called()

    def test_monster_name_position_follows_image_height(self) -> None:
        monster_64 = SimpleNamespace(height=64)
        monster_96 = SimpleNamespace(height=96)

        self.assertEqual(
            BattleScreenMock._monster_name_window_grid_position(
                monster_64,
                *MONSTER_POSITIONS[0],
            ),
            (1, 25),
        )
        self.assertEqual(
            BattleScreenMock._monster_name_window_grid_position(
                monster_96,
                *MONSTER_POSITIONS[0],
            ),
            (1, 33),
        )

    def test_shadow_two_keeps_flying_profile_without_shadow_or_floating(self) -> None:
        record = load_fixture_records("monsters.json")[0]
        monster = BattleMockMonster.from_record({**record, "shadow": 2}, is_front_row=True)
        self.assertTrue(monster.is_shadow)
        self.assertEqual(monster.shadow, 2)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (monster,)
        mock.monster_images = {monster.key: object()}
        mock.phase = BattleMockPhase.COMMAND
        mock.blinking_monster_index = None
        mock.monster_blink_frames_remaining = 0
        for frame in (0, 36, 48, 84):
            with (
                self.subTest(frame=frame),
                patch("tools.screen_mocks.battle.pyxel.frame_count", frame),
                patch("tools.screen_mocks.battle.pyxel.blt") as blt,
            ):
                mock._draw_monsters()
                blt.assert_called_once_with(
                    4, 48, mock.monster_images[monster.key], 0, 0,
                    monster.width, monster.height, 1,
                )

    def test_air_blade_doubles_both_shadow_modes_and_reveals_known_weak_marker(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(load_mock_items(), load_mock_skills())
        mock.active_party_index = 0
        mock.monsters = tuple(
            replace(_damage_test_monster(shadow), shadow=shadow) for shadow in (0, 1, 2)
        )
        spell = load_mock_spells()["AIR BLADE"]
        with patch("scenes.battle.random.random", return_value=0.0):
            results = mock._resolve_spell_damage_results(spell, (0, 1, 2))
        self.assertEqual(
            [result.affinity for result in results],
            [SpellAffinity.NORMAL, SpellAffinity.WEAK, SpellAffinity.WEAK],
        )
        self.assertEqual(results[1].damage, int(results[0].damage * 2))
        self.assertEqual(results[1].damage, results[2].damage)
        mock.phase = BattleMockPhase.ACTION_TARGET
        mock.action_targets_enemy = True
        mock.selectable_target_indexes = (0, 1, 2)
        mock.pending_spell = spell
        mock.monster_record_system = MonsterRecordSystem(SaveData())
        self.assertEqual(mock._target_affinities(2), ())
        mock.monster_record_system.reveal_profile(mock.monsters[2].key)
        self.assertEqual(mock._target_affinities(2), (SpellAffinity.WEAK,))

    def test_monster_entrance_matches_da2_slide_timing_at_sixty_fps(self) -> None:
        self.assertEqual(MONSTER_ENTRANCE_FRAME_COUNTS, (16, 16, 14, 14, 12))
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.ENTRANCE
        mock.entrance_animation_frame = 0

        for index, ((target_x, _target_y), slide_steps) in enumerate(
            zip(MONSTER_POSITIONS, DA2_MONSTER_ENTRANCE_SLIDE_STEPS)
        ):
            self.assertEqual(
                mock._monster_draw_x(index),
                target_x - slide_steps * DA2_MONSTER_ENTRANCE_STEP_DISTANCE,
            )

        for index, duration in enumerate(MONSTER_ENTRANCE_FRAME_COUNTS):
            mock.entrance_animation_frame = duration
            self.assertEqual(mock._monster_draw_x(index), MONSTER_POSITIONS[index][0])

    def test_attack_reach_and_rows_determine_selectable_targets(self) -> None:
        monsters = tuple(
            SimpleNamespace(is_front_row=is_front_row, is_alive=True)
            for is_front_row in (False, False, False, True, True)
        )
        expected = {
            (True, 1): (3, 4),
            (False, 1): (),
            (True, 2): (0, 1, 2, 3, 4),
            (False, 2): (3, 4),
            (True, 3): (0, 1, 2, 3, 4),
            (False, 3): (0, 1, 2, 3, 4),
        }

        for (is_front_row, reach), target_indexes in expected.items():
            with self.subTest(is_front_row=is_front_row, reach=reach):
                self.assertEqual(
                    selectable_attack_target_indexes(
                        attacker_is_front_row=is_front_row,
                        weapon_reach=reach,
                        monsters=monsters,
                    ),
                    target_indexes,
                )

    def test_attack_starts_at_last_selectable_target_and_keeps_command_open(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(load_mock_items(), load_mock_skills(), character_keys=("Fiora",))
        mock.active_party_index = 0
        mock.monsters = tuple(
            SimpleNamespace(is_front_row=is_front_row, is_alive=True)
            for is_front_row in (False, False, False, True, True)
        )
        mock.command_cursor = SimpleNamespace(active=True)
        mock.target_cursor = Mock(active=False)
        mock.command_window = Mock()
        mock.phase = BattleMockPhase.COMMAND
        mock.selected_command = None
        mock.selectable_target_indexes = ()
        mock.selected_target_index = None
        mock._refresh_monster_name_colors = Mock()

        self.assertTrue(mock._begin_attack_target_selection())

        self.assertEqual(mock.selectable_target_indexes, (3, 4))
        self.assertEqual(mock.selected_target_index, 4)
        self.assertEqual(mock.selected_command, "attack")
        self.assertIs(mock.phase, BattleMockPhase.TARGET)
        self.assertFalse(mock.command_cursor.active)
        self.assertTrue(mock.target_cursor.active)
        self.assertEqual(mock.action_party_index, 0)
        self.assertFalse(mock.action_returning)
        self.assertFalse(mock.action_forward_jump)
        mock.target_cursor.select_key.assert_called_once_with(4)
        mock._refresh_monster_name_colors.assert_called_once_with()
        mock.command_window.close_immediately.assert_not_called()

    def test_reach_one_back_row_member_cannot_start_target_selection(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(load_mock_items(), load_mock_skills(), character_keys=("Fiora",))
        mock.party[0].formation_row = FormationRow.BACK
        mock.active_party_index = 0
        mock.monsters = tuple(
            SimpleNamespace(is_front_row=is_front_row, is_alive=True)
            for is_front_row in (False, False, False, True, True)
        )
        mock.command_cursor = SimpleNamespace(active=True)
        mock.target_cursor = Mock(active=False)
        mock.phase = BattleMockPhase.COMMAND
        mock.selected_command = None
        mock.selectable_target_indexes = ()
        mock.selected_target_index = None

        self.assertFalse(mock._begin_attack_target_selection())

        self.assertIs(mock.phase, BattleMockPhase.COMMAND)
        self.assertTrue(mock.command_cursor.active)
        self.assertIsNone(mock.selected_target_index)

    def test_ambush_ignores_weapon_reach_and_targets_every_monster_row(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(load_mock_items(), load_mock_skills(), character_keys=("Fiora",))
        mock.party[0].formation_row = FormationRow.BACK
        mock.active_party_index = 0
        mock.monsters = tuple(
            SimpleNamespace(is_front_row=is_front_row, is_alive=True)
            for is_front_row in (False, False, False, True, True)
        )
        mock.command_cursor = SimpleNamespace(active=True)
        mock.target_cursor = Mock(active=False)
        mock.command_window = Mock()
        mock.phase = BattleMockPhase.COMMAND
        mock.selected_command = None
        mock.selectable_target_indexes = ()
        mock.selected_target_index = None
        mock._refresh_monster_name_colors = Mock()

        self.assertTrue(
            mock._begin_attack_target_selection(command=BattleCommand.AMBUSH)
        )

        self.assertEqual(mock.selectable_target_indexes, (0, 1, 2, 3, 4))
        self.assertEqual(mock.selected_target_index, 4)

    def test_vertical_target_navigation_skips_unselectable_enemies(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.selectable_target_indexes = (2, 4)
        mock.selected_target_index = 4
        mock.target_cursor = Mock()

        self.assertTrue(mock._move_target(Direction.UP))
        self.assertEqual(mock.selected_target_index, 2)
        self.assertTrue(mock._move_target(Direction.DOWN))
        self.assertEqual(mock.selected_target_index, 4)

    def test_requested_direction_mapping_matches_numbered_monster_layout(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.selectable_target_indexes = (0, 1, 2, 3, 4)
        mock.target_cursor = Mock()

        expected_from_four = {
            Direction.UP: 2,
            Direction.DOWN: 4,
            Direction.RIGHT: 1,
            Direction.LEFT: 0,
        }
        for direction, expected_index in expected_from_four.items():
            with self.subTest(origin=4, direction=direction):
                mock.selected_target_index = 3
                self.assertTrue(mock._move_target(direction))
                self.assertEqual(mock.selected_target_index, expected_index)

        expected_from_two = {
            Direction.UP: 0,
            Direction.DOWN: 0,
            Direction.RIGHT: 4,
            Direction.LEFT: 3,
        }
        for direction, expected_index in expected_from_two.items():
            with self.subTest(origin=2, direction=direction):
                mock.selected_target_index = 1
                self.assertTrue(mock._move_target(direction))
                self.assertEqual(mock.selected_target_index, expected_index)

        mock.selected_target_index = 4
        self.assertTrue(mock._move_target(Direction.LEFT))
        self.assertEqual(mock.selected_target_index, 1)

    def test_vertical_target_navigation_cycles_within_each_column(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.selectable_target_indexes = (0, 1, 2, 3, 4)
        mock.target_cursor = Mock()

        for cycle in ((0, 1, 0), (2, 3, 4, 2)):
            mock.selected_target_index = cycle[0]
            for expected_index in cycle[1:]:
                self.assertTrue(mock._move_target(Direction.DOWN))
                self.assertEqual(mock.selected_target_index, expected_index)

        for cycle in ((0, 1, 0), (2, 4, 3, 2)):
            mock.selected_target_index = cycle[0]
            for expected_index in cycle[1:]:
                self.assertTrue(mock._move_target(Direction.UP))
                self.assertEqual(mock.selected_target_index, expected_index)

    def test_horizontal_target_navigation_uses_y_position_across_columns(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.selectable_target_indexes = (0, 1, 2, 3, 4)
        mock.target_cursor = Mock()

        expected_by_origin = {
            0: {Direction.LEFT: 2, Direction.RIGHT: 3},
            1: {Direction.LEFT: 3, Direction.RIGHT: 4},
            2: {Direction.LEFT: 1, Direction.RIGHT: 0},
            3: {Direction.LEFT: 0, Direction.RIGHT: 1},
            4: {Direction.LEFT: 1, Direction.RIGHT: 0},
        }
        for origin, expected_by_direction in expected_by_origin.items():
            for direction, expected_index in expected_by_direction.items():
                with self.subTest(origin=origin, direction=direction):
                    mock.selected_target_index = origin
                    self.assertTrue(mock._move_target(direction))
                    self.assertEqual(mock.selected_target_index, expected_index)

    def test_tall_first_monster_navigation_uses_visible_columns(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monster_positions = tuple(
            MONSTER_POSITIONS[index] for index in (0, 2, 3, 4)
        )
        mock.selectable_target_indexes = (0, 1, 2, 3)
        mock.target_cursor = Mock()

        mock.selected_target_index = 0
        self.assertFalse(mock._move_target(Direction.UP))
        self.assertEqual(mock.selected_target_index, 0)
        self.assertTrue(mock._move_target(Direction.RIGHT))
        self.assertEqual(mock.selected_target_index, 2)
        mock.target_cursor.select_key.assert_called_once_with(2)

        for expected_index in (3, 1, 2):
            self.assertTrue(mock._move_target(Direction.DOWN))
            self.assertEqual(mock.selected_target_index, expected_index)

    def test_horizontal_target_navigation_stays_put_without_opposite_target(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.selectable_target_indexes = (2, 3, 4)
        mock.selected_target_index = 3
        mock.target_cursor = Mock()

        self.assertFalse(mock._move_target(Direction.RIGHT))

        self.assertEqual(mock.selected_target_index, 3)
        mock.target_cursor.select_key.assert_not_called()

    def test_target_cancel_returns_to_command_selection(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.command_cursor = SimpleNamespace(active=False)
        mock.target_cursor = SimpleNamespace(active=True)
        mock.phase = BattleMockPhase.TARGET
        mock.selected_command = "attack"
        mock.selectable_target_indexes = (2, 3, 4)
        mock.selected_target_index = 4
        mock.action_party_index = 0
        mock.action_offset_x = ACTION_MOVE_DISTANCE
        mock.action_returning = False

        mock._update_target_selection(
            InputState(cancel=InputButton(triggered=True, held=True))
        )

        self.assertIs(mock.phase, BattleMockPhase.COMMAND)
        self.assertTrue(mock.command_cursor.active)
        self.assertFalse(mock.target_cursor.active)
        self.assertIsNone(mock.selected_command)
        self.assertIsNone(mock.selected_target_index)
        self.assertTrue(mock.action_returning)
        self.assertFalse(mock.action_return_jump)

    def test_target_confirm_starts_attack_and_nonlethal_damage_keeps_enemy(self) -> None:
        monsters = tuple(
            BattleMockMonster(
                key=f"monster-{index}",
                names={},
                image_id=str(index),
                width=64,
                height=64,
                icon_x=index * 16,
                icon_y=16,
                is_front_row=True,
                state=MonsterBattleState(max_hp=100),
                agility=12,
                combat_stats=MonsterCombatStats(
                    attack=0,
                    hit=0,
                    defense=10,
                    evasion=20,
                ),
            )
            for index in range(5)
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.party[0].proficiency(ProficiencyKind.KNIFE).level = 5
        mock.active_party_index = 0
        mock.command_cursor = SimpleNamespace(active=False)
        mock.target_cursor = SimpleNamespace(active=True)
        mock.command_window = Mock()
        mock.palette_shifter = Mock()
        mock.monsters = monsters
        mock.attack_poses = {}
        mock.phase = BattleMockPhase.TARGET
        mock.selected_command = "attack"
        mock.selectable_target_indexes = (2, 3, 4)
        mock.selected_target_index = 4
        mock.action_party_index = 0
        mock.action_offset_x = ACTION_MOVE_DISTANCE
        mock.action_motion_frame = 0
        mock.action_returning = False
        mock.action_uses_cast_pose = False
        mock.action_return_jump = False
        mock.action_return_frame = 0
        mock.action_return_start_offset = 0
        mock._refresh_monster_name_colors = Mock()
        mock._complete_current_turn = Mock()

        with (
            patch("tools.screen_mocks.battle.random.randint", return_value=8),
            patch("scenes.battle.play_se") as play_se,
        ):
            mock._update_target_selection(
                InputState(confirm=InputButton(triggered=True, held=True))
            )

            self.assertIs(mock.phase, BattleMockPhase.ATTACK_PRESENTATION)
            first_strike = mock.attack_presentation.strikes[0]
            self.assertEqual(first_strike.effect_row, 2)
            self.assertTrue(first_strike.is_hit)
            self.assertEqual(first_strike.damage, 34)
            self.assertEqual(monsters[4].state.hp, 100)
            for _frame in range(ATTACK_HIT_START_FRAME):
                mock._update_attack_presentation()
            self.assertEqual(monsters[4].state.hp, 66)
            play_se.assert_called_once()
            for _frame in range(
                ATTACK_DAMAGE_POPUP_DELAY_FRAME_COUNT + ATTACK_DAMAGE_FRAME_COUNT
            ):
                mock._update_attack_presentation()

        self.assertFalse(mock.target_cursor.active)
        self.assertTrue(monsters[4].is_alive)
        mock.command_window.close_immediately.assert_called_once_with()
        self.assertIsNone(mock.attack_presentation)
        mock._complete_current_turn.assert_called_once_with()

    def test_dual_wield_resolves_both_hands_and_uses_followup_poses(self) -> None:
        items = load_mock_items()
        member = load_mock_party(
            items,
            load_mock_skills(),
            character_keys=("Kagetora",),
            internal_level=MAX_INTERNAL_LEVEL,
        )[0]
        monster = _damage_test_monster()
        monster.state.hp = 100
        authored_poses = {
            f"{weapon_img}_{branch}": SimpleNamespace(
                weapon_img=weapon_img,
                branch=branch,
            )
            for weapon_img, branches in (
                ("KATANA-1", ("1", "2")),
                ("KNIFE-1", ("1", "2", "3", "4")),
            )
            for branch in branches
        }
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (member,)
        mock.active_party_index = 0
        mock.monsters = (monster,)
        mock.attack_poses = authored_poses
        mock.selected_command = BattleCommand.ATTACK
        mock.selectable_target_indexes = (0,)
        mock.selected_target_index = 0
        mock.target_cursor = Mock(active=True)
        mock.command_window = Mock()
        mock._refresh_monster_name_colors = Mock()
        mock._resolve_member_attack_additional_effects = Mock(return_value=((), None))

        results = (
            SimpleNamespace(hit=True, damage=11, critical=False),
            SimpleNamespace(hit=True, damage=7, critical=False),
        )
        with (
            patch(
                "scenes.battle.member_physical_attack",
                side_effect=(101, 81),
            ) as member_attack,
            patch(
                "scenes.battle.resolve_physical_attack",
                side_effect=results,
            ) as resolve,
            patch("scenes.battle.play_se") as play_se,
        ):
            self.assertTrue(mock._begin_attack_presentation())

            presentation = mock.attack_presentation
            self.assertEqual(len(presentation.strikes), 2)
            self.assertEqual(
                tuple(pose.branch for pose in presentation.strikes[0].poses),
                ("1", "2"),
            )
            self.assertEqual(
                tuple(pose.branch for pose in presentation.strikes[1].poses),
                ("3", "4"),
            )
            self.assertEqual(
                presentation.strikes[1].motion_start_frame,
                ATTACK_MOTION_FRAME_COUNT
                + DUAL_WIELD_ATTACK_INTERVAL_FRAME_COUNT,
            )
            self.assertEqual(
                presentation.strikes[1].hit_start_frame,
                ATTACK_MOTION_FRAME_COUNT
                + DUAL_WIELD_ATTACK_INTERVAL_FRAME_COUNT
                + ATTACK_HIT_START_FRAME,
            )
            self.assertTrue(presentation.strikes[1].effect_flip_x)
            self.assertEqual(
                [call.kwargs["hit"] for call in resolve.call_args_list],
                [
                    member.battle_stats.hit_right.total,
                    member.battle_stats.hit_left.total,
                ],
            )
            self.assertEqual(
                [call.kwargs["weapon_attack"] for call in member_attack.call_args_list],
                [
                    member.battle_stats.attack_right,
                    member.battle_stats.attack_left,
                ],
            )

            for _frame in range(ATTACK_HIT_START_FRAME):
                mock._update_attack_presentation()
            self.assertEqual(monster.state.hp, 89)
            for _frame in range(
                ATTACK_MOTION_FRAME_COUNT
                + DUAL_WIELD_ATTACK_INTERVAL_FRAME_COUNT
            ):
                mock._update_attack_presentation()

        self.assertEqual(monster.state.hp, 82)
        self.assertEqual(play_se.call_count, 2)

        presentation.elapsed_frame = presentation.strikes[1].hit_start_frame + 1
        mock.attack_effect_image = object()
        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_party_attack_effect()
        self.assertEqual(
            blt.call_args.args[5:7],
            (-ATTACK_EFFECT_CELL_SIZE, ATTACK_EFFECT_CELL_SIZE),
        )

    def test_kunai_and_shuriken_build_projectiles_from_branches_two_and_three(
        self,
    ) -> None:
        items = load_mock_items()
        for item_key, expected_images in (
            ("IRON KUNAI", (7, 7)),
            ("SHURIKENS", (8, 9)),
        ):
            with self.subTest(item_key=item_key):
                member = load_mock_party(
                    items,
                    load_mock_skills(),
                    character_keys=("Kagetora",),
                    internal_level=MAX_INTERNAL_LEVEL,
                )[0]
                member.equipment = member.equipment.replaced(
                    {
                        EquipmentSlot.RIGHT: items[item_key],
                        EquipmentSlot.LEFT: None,
                    }
                )
                weapon = member.equipment.weapon_at(EquipmentSlot.RIGHT)
                assert weapon is not None
                authored_poses = {
                    f"{weapon.weapon_img}_{branch}": AttackPoseDefinition(
                        f"{weapon.weapon_img}_{branch}",
                        weapon.weapon_img,
                        branch,
                        3 if branch == "1" else 2,
                        (
                            AttackWeaponSprite(
                                image,
                                -14,
                                5,
                                "front",
                                False,
                                False,
                            ),
                        ),
                    )
                    for branch, image in zip(("1", "2", "3"), (7, *expected_images))
                }
                mock = BattleScreenMock.__new__(BattleScreenMock)
                mock.party = (member,)
                mock.active_party_index = 0
                mock.monsters = (_damage_test_monster(),)
                mock.attack_poses = authored_poses
                mock.phase = BattleMockPhase.TARGET
                mock.selected_command = BattleCommand.ATTACK
                mock.selectable_target_indexes = (0,)
                mock.selected_target_index = 0
                mock.target_cursor = Mock(active=True)
                mock.command_window = Mock()
                mock._refresh_monster_name_colors = Mock()
                mock._resolve_member_attack_additional_effects = Mock(return_value=((), None))

                with patch(
                    "scenes.battle.resolve_physical_attack",
                    return_value=SimpleNamespace(
                        hit=True,
                        damage=10,
                        critical=False,
                    ),
                ):
                    self.assertTrue(mock._begin_attack_presentation())

                strike = mock.attack_presentation.strikes[0]
                self.assertEqual(
                    tuple(pose.branch for pose in strike.poses),
                    ("1", "2"),
                )
                self.assertEqual(
                    tuple(sprite.image for sprite in strike.projectile_sprites),
                    expected_images,
                )
                self.assertEqual(
                    strike.hit_start_frame,
                    ATTACK_MOTION_FRAME_COUNT
                    + strike.projectile_frame_count
                    - 1,
                )
                monster = mock.monsters[0]
                starting_hp = monster.state.hp
                with patch("scenes.battle.play_se") as play_se:
                    for _frame in range(strike.hit_start_frame - 1):
                        mock._update_attack_presentation()
                    self.assertEqual(monster.state.hp, starting_hp)
                    mock._update_attack_presentation()
                self.assertEqual(monster.state.hp, starting_hp - 10)
                play_se.assert_called_once()

    def test_back_row_throws_only_the_left_kunai_in_manual_and_auto(self) -> None:
        items = load_mock_items()
        right, left = items["ROD of SILENCE"], items["IRON KUNAI"]
        poses = load_attack_poses(FIXTURE_DIR / "effects" / "attack_poses.json")
        for auto in (False, True):
            with self.subTest(auto=auto):
                party = load_mock_party(
                    items, load_mock_skills(), character_keys=("Kagetora", "Cerion"),
                )
                member = party[0]
                member.formation_row = FormationRow.BACK
                member.equipment = member.equipment.replaced({
                    EquipmentSlot.RIGHT: right, EquipmentSlot.LEFT: left,
                })
                scene = BattleScreenMock.__new__(BattleScreenMock)
                scene.party = party
                scene.active_party_index = 0
                scene.phase = BattleMockPhase.COMMAND
                scene.auto_battle_active = auto
                scene.monsters = (_damage_test_monster(), _damage_test_monster(1))
                target = scene.monsters[1]
                target.is_front_row = False
                scene.command_cursor = Mock(active=True)
                scene.target_cursor = Mock(active=False)
                scene.command_window = Mock()
                scene.attack_poses = poses
                scene.progression = Mock()
                scene._refresh_monster_name_colors = Mock()
                scene._queue_monster_counter = Mock()

                self.assertTrue(scene._begin_attack_target_selection())
                self.assertEqual(scene.selectable_target_indexes, (0, 1))
                scene.action_offset_x = ACTION_MOVE_DISTANCE
                with patch("scenes.battle.resolve_physical_attack", return_value=SimpleNamespace(
                    hit=True, damage=10, critical=False,
                )) as resolve:
                    scene._update_target_selection(InputState(
                        confirm=InputButton(triggered=not auto),
                    ))
                resolve.assert_called_once()
                stats = member.battle_stats
                self.assertEqual(resolve.call_args.kwargs["hit"], stats.hit_left.total)
                self.assertEqual(resolve.call_args.kwargs["attack"], scene._member_weapon_attack(
                    member, left, stats.attack_left,
                ))
                strike, = scene.attack_presentation.strikes
                self.assertIs(strike.weapon_slot, EquipmentSlot.LEFT)
                self.assertTrue(strike.effect_flip_x)
                self.assertEqual(strike.motion_start_frame, 0)
                self.assertEqual(tuple(pose.branch for pose in strike.poses), ("4", "5"))
                self.assertGreater(strike.projectile_frame_count, 0)
                self.assertEqual(strike.hit_start_frame, strike.projectile_end_frame - 1)
                starting_hp = target.state.hp
                with patch("scenes.battle.play_se") as sound:
                    for _ in range(strike.hit_start_frame - 1):
                        scene._update_attack_presentation()
                    sound.assert_not_called()
                    self.assertEqual(target.state.hp, starting_hp)
                    scene._update_attack_presentation()
                    sound.assert_called_once()
                self.assertEqual(target.state.hp, starting_hp - 10)
                scene._queue_monster_counter.assert_not_called()
                self.assertEqual(scene.progression.record_weapon_action.call_args.args[1], (left,))

    def test_dual_wield_throwing_uses_left_branches_and_waits_for_arrival(self) -> None:
        items = load_mock_items()
        for right_key in ("KATANA", "IRON KUNAI"):
            for left_key in ("POISON KUNAI", "SHURIKENS"):
                for target_side in ("enemy", "ally"):
                    with self.subTest(right=right_key, left=left_key, target=target_side):
                        party = load_mock_party(
                            items,
                            load_mock_skills(),
                            character_keys=("Kagetora", "Cerion"),
                            internal_level=MAX_INTERNAL_LEVEL,
                        )
                        member = party[0]
                        right = (
                            member.equipment.weapon_at(EquipmentSlot.RIGHT)
                            if right_key == "KATANA" else items[right_key]
                        )
                        left = items[left_key]
                        member.equipment = member.equipment.replaced({
                            EquipmentSlot.RIGHT: right,
                            EquipmentSlot.LEFT: left,
                        })
                        mock = BattleScreenMock.__new__(BattleScreenMock)
                        mock.party = party
                        mock.phase = BattleMockPhase.TARGET
                        mock.active_party_index = 0
                        mock.action_offset_x = 0
                        mock.action_motion_frame = 0
                        mock.monsters = (_damage_test_monster(),)
                        mock.attack_poses = {
                            f"{weapon.weapon_img}_{branch}": AttackPoseDefinition(
                                f"{weapon.weapon_img}_{branch}", weapon.weapon_img,
                                branch, 3 if branch in ("1", "4") else 2,
                                (AttackWeaponSprite(int(branch), -14, 5, "front", False, False),),
                                {member.definition.race: 4},
                            )
                            for weapon in (right, left)
                            for branch in ("1", "2", "3", "4", "5", "6")
                        }
                        mock.selected_command = BattleCommand.ATTACK
                        mock.selectable_target_indexes = (0,)
                        mock.selected_target_index = 0
                        mock.target_cursor = Mock(active=True)
                        mock.command_cursor = Mock(active=True)
                        mock.command_window = Mock()
                        mock.defending_party_indexes = set()
                        mock.hidden_party_indexes = set()
                        mock._refresh_monster_name_colors = Mock()
                        mock._refresh_party_hp_text = Mock()
                        mock._resolve_member_attack_additional_effects = Mock(return_value=((), None))
                        mock._resolve_member_attack_effects_against_member = Mock(return_value=())
                        with patch(
                            "scenes.battle.resolve_physical_attack",
                            return_value=SimpleNamespace(hit=True, damage=10, critical=False),
                        ):
                            if target_side == "enemy":
                                self.assertTrue(mock._begin_attack_presentation())
                            else:
                                self.assertTrue(mock._begin_confused_party_action(0))
                        presentation = mock.attack_presentation
                        first, followup = presentation.strikes
                        self.assertEqual(tuple(p.branch for p in first.poses), ("1", "2"))
                        self.assertEqual(tuple(p.branch for p in followup.poses), ("4", "5"))
                        self.assertEqual(tuple(p.image for p in followup.projectile_sprites), (5, 6))
                        self.assertEqual(followup.projectile_sprites[0].position_y, 9)
                        self.assertEqual(
                            followup.motion_start_frame,
                            first.motion_end_frame + DUAL_WIELD_ATTACK_INTERVAL_FRAME_COUNT,
                        )
                        self.assertGreater(followup.projectile_frame_count, 0)
                        self.assertEqual(followup.hit_start_frame, followup.projectile_end_frame - 1)
                        self.assertEqual(followup.projectile_at(followup.projectile_start_frame).image, 5)
                        self.assertEqual(followup.projectile_at(followup.projectile_start_frame + 2).image, 6)
                        if right_key == "IRON KUNAI":
                            self.assertEqual(tuple(p.image for p in first.projectile_sprites), (2, 3))
                        target = mock.monsters[0] if target_side == "enemy" else party[1]
                        starting_hp = target.state.hp if target_side == "enemy" else target.hp
                        with patch("scenes.battle.play_se"):
                            if target_side == "ally":
                                start_x, start_y = mock._party_draw_position(0)
                                for frame in range(1, 8):
                                    mock._update_action_motion()
                                    mock._update_attack_presentation()
                                    self.assertEqual(presentation.elapsed_frame, 0)
                                    self.assertIsNone(mock._party_attack_pose(0))
                                    if frame == 5:
                                        self.assertEqual(
                                            mock._party_draw_position(0), (start_x - 10, start_y - 8)
                                        )
                                mock._update_action_motion()
                                self.assertEqual(mock._party_draw_position(0), (start_x - 16, start_y))
                                self.assertIsNotNone(mock._party_attack_pose(0))
                            for _ in range(followup.hit_start_frame - 1):
                                mock._update_attack_presentation()
                            hp_before = target.state.hp if target_side == "enemy" else target.hp
                            self.assertEqual(hp_before, starting_hp - 10)
                            mock._update_attack_presentation()
                            if target_side == "ally":
                                position = mock._party_draw_position(1)
                                with patch("scenes.battle.pyxel.blt") as blt:
                                    mock._draw_party_attack_projectile()
                                self.assertEqual(blt.call_args.args[:2], (position[0], position[1] + 8))
                                for _ in range(JUMP_ATTACK_RETURN_WAIT_FRAME_COUNT):
                                    mock._update_attack_presentation()
                                    self.assertFalse(mock.action_returning)
                                mock._update_attack_presentation()
                                self.assertTrue(mock.action_returning)
                                self.assertFalse(mock.action_return_jump)
                                for frame in range(1, 9):
                                    mock._update_action_motion()
                                    self.assertEqual(
                                        mock._party_draw_position(0), (start_x - 16 + frame * 2, start_y)
                                    )
                                self.assertIsNone(mock.action_party_index)
                        hp_after = target.state.hp if target_side == "enemy" else target.hp
                        self.assertEqual(hp_after, starting_hp - 20)

    def test_dual_wield_followup_still_attacks_without_authored_poses(self) -> None:
        items = load_mock_items()
        member = load_mock_party(
            items,
            load_mock_skills(),
            character_keys=("Kagetora",),
        )[0]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (member,)
        mock.active_party_index = 0
        mock.monsters = (_damage_test_monster(),)
        mock.attack_poses = {}
        mock.selected_command = BattleCommand.ATTACK
        mock.selectable_target_indexes = (0,)
        mock.selected_target_index = 0
        mock.target_cursor = Mock(active=True)
        mock.command_window = Mock()
        mock._refresh_monster_name_colors = Mock()
        mock._resolve_member_attack_additional_effects = Mock(return_value=((), None))

        with patch(
            "scenes.battle.resolve_physical_attack",
            side_effect=(
                SimpleNamespace(hit=False, damage=0, critical=False),
                SimpleNamespace(hit=False, damage=0, critical=False),
            ),
        ):
            self.assertTrue(mock._begin_attack_presentation())

        self.assertEqual(len(mock.attack_presentation.strikes), 2)
        self.assertEqual(mock.attack_presentation.strikes[1].poses, ())

    def test_aim_attack_applies_bonus_popup_and_delayed_gauge(self) -> None:
        monster = BattleMockMonster(
            key="monster",
            names={},
            image_id="0",
            width=64,
            height=64,
            icon_x=0,
            icon_y=0,
            is_front_row=True,
            state=MonsterBattleState(max_hp=100),
            agility=12,
            combat_stats=MonsterCombatStats(0, 0, 10, 20),
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=(BATTLE_MOCK_PARTY_CHARACTER_KEYS[0],),
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.active_party_index = 0
        mock.monsters = (monster,)
        mock.attack_poses = {}
        mock.selected_command = BattleCommand.AIM
        mock.progression = Mock()
        mock.selectable_target_indexes = (0,)
        mock.selected_target_index = 0
        mock.target_cursor = Mock(active=True)
        mock.command_window = Mock()
        mock._refresh_monster_name_colors = Mock()
        mock._show_battle_popup = Mock()
        mock._command_label = Mock(return_value="ねらう")
        result = SimpleNamespace(hit=True, damage=12)

        with patch(
            "scenes.battle.resolve_physical_attack",
            return_value=result,
        ) as resolve:
            self.assertTrue(mock._begin_attack_presentation())

        self.assertIs(mock.phase, BattleMockPhase.ATTACK_PRESENTATION)
        mock.progression.record_hp_growth_participation.assert_called_once_with(mock.party[0])
        self.assertTrue(mock.attack_presentation.is_aimed)
        self.assertEqual(mock.action_gauge_adjustment, AIM_GAUGE_ADJUSTMENT)
        self.assertEqual(
            resolve.call_args.kwargs["hit_value_bonus"],
            AIM_HIT_VALUE_BONUS,
        )
        mock._show_battle_popup.assert_called_once_with(
            "ねらう",
            BATTLE_POPUP_FRAME_COUNT,
        )

    def test_ambush_uses_hidden_attack_rules_then_reveals_member(self) -> None:
        member = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=(BATTLE_MOCK_PARTY_CHARACTER_KEYS[0],),
            internal_level=MAX_INTERNAL_LEVEL,
        )[0]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (member,)
        mock.active_party_index = 0
        mock.hidden_party_indexes = {0}
        mock.monsters = (_damage_test_monster(),)
        mock.attack_poses = {}
        mock.selected_command = BattleCommand.AMBUSH
        mock.selectable_target_indexes = (0,)
        mock.selected_target_index = 0
        mock.target_cursor = Mock(active=True)
        mock.command_window = Mock()
        mock._refresh_monster_name_colors = Mock()
        mock._resolve_member_attack_additional_effects = Mock(return_value=((), None))
        result = SimpleNamespace(hit=True, damage=20, critical=False)

        with (
            patch("scenes.battle.random.randint", side_effect=(99, 99)),
            patch(
                "scenes.battle.resolve_physical_attack",
                return_value=result,
            ) as resolve,
        ):
            self.assertTrue(mock._begin_attack_presentation())

        self.assertTrue(resolve.call_args.kwargs["attacker_hidden"])
        self.assertEqual(resolve.call_args.kwargs["critical_roll"], 99)
        self.assertEqual(mock.hidden_party_indexes, set())
        self.assertIs(mock.phase, BattleMockPhase.ATTACK_PRESENTATION)

    def test_power_hit_and_sleep_are_passed_to_critical_resolution(self) -> None:
        items = load_mock_items()
        skills = load_mock_skills()
        member = load_mock_party(
            items,
            skills,
            character_keys=(BATTLE_MOCK_PARTY_CHARACTER_KEYS[0],),
            internal_level=MAX_INTERNAL_LEVEL,
        )[0]
        member.skills.append(skills["Power Hit"])
        member.equipment = member.equipment.replaced(
            {EquipmentSlot.RIGHT: items["HANZO KUNAI"]}
        )
        monster = _damage_test_monster()
        monster.state.apply_sleep(2)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (member,)
        mock.active_party_index = 0
        mock.monsters = (monster,)
        mock.attack_poses = {}
        mock.selected_command = BattleCommand.ATTACK
        mock.selectable_target_indexes = (0,)
        mock.selected_target_index = 0
        mock.target_cursor = Mock(active=True)
        mock.command_window = Mock()
        mock._refresh_monster_name_colors = Mock()
        result = SimpleNamespace(hit=True, damage=20, critical=True)

        with (
            patch("scenes.battle.random.randint", side_effect=(40, 9)) as randint,
            patch(
                "scenes.battle.resolve_physical_attack",
                return_value=result,
            ) as resolve,
        ):
            self.assertTrue(mock._begin_attack_presentation())

        self.assertTrue(resolve.call_args.kwargs["target_incapacitated"])
        self.assertTrue(resolve.call_args.kwargs["attacker_has_power_hit"])
        self.assertTrue(resolve.call_args.kwargs["weapon_has_power_hit"])
        self.assertEqual(resolve.call_args.kwargs["critical_roll"], 9)
        self.assertTrue(mock.attack_presentation.strikes[0].is_critical)
        self.assertEqual(randint.call_args_list, [call(0, 99), call(0, 99)])

    def test_armor_power_hit_can_trigger_a_critical_on_its_own(self) -> None:
        items = load_mock_items()
        member = load_mock_party(items, load_mock_skills(), character_keys=("Fiora",))[0]
        member.skills = []
        head = replace(items["IRON HELM"], special=ItemSpecial.POWER_HIT)
        weapon = replace(items["KATANA"], hit=100)
        member.equipment = member.equipment.replaced({
            EquipmentSlot.RIGHT: weapon, EquipmentSlot.LEFT: None, EquipmentSlot.HEAD: head,
        })
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (member,)
        mock.active_party_index = 0
        mock.monsters = (_damage_test_monster(),)
        mock.attack_poses = {}
        mock.selected_command = BattleCommand.ATTACK
        mock.selectable_target_indexes = (0,)
        mock.selected_target_index = 0
        mock.target_cursor = Mock(active=True)
        mock.command_window = Mock()
        mock._refresh_monster_name_colors = Mock()

        with patch("scenes.battle.random.randint", side_effect=(0, 9)) as randint:
            self.assertTrue(mock._begin_attack_presentation())

        self.assertTrue(mock.attack_presentation.strikes[0].is_critical)
        self.assertEqual(randint.call_args_list, [call(0, 99), call(0, 99)])

    def test_normal_attack_ignores_confused_monster_evasion(self) -> None:
        items = load_mock_items()
        member = load_mock_party(
            items, load_mock_skills(), character_keys=("Fiora",)
        )[0]
        member.equipment = member.equipment.replaced(
            {EquipmentSlot.RIGHT: items["KATANA"]}
        )
        monster = _damage_test_monster()
        monster.combat_stats = MonsterCombatStats(0, 0, 0, 100)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (member,)
        mock.active_party_index = 0
        mock.monsters = (monster,)
        mock.selected_command = BattleCommand.ATTACK
        mock.selectable_target_indexes = (0,)
        mock.selected_target_index = 0
        mock.target_cursor = Mock(active=True)
        mock.command_window = Mock()
        mock._refresh_monster_name_colors = Mock()
        mock._resolve_member_attack_additional_effects = Mock(return_value=((), None))

        with patch("scenes.battle.random.randint", return_value=99):
            self.assertTrue(mock._begin_attack_presentation())
        self.assertFalse(mock.attack_presentation.strikes[0].is_hit)

        monster.state.apply_confusion(2)
        with patch("scenes.battle.random.randint", side_effect=(99, 0)):
            self.assertTrue(mock._begin_attack_presentation())
        strike = mock.attack_presentation.strikes[0]
        self.assertTrue(strike.is_hit)
        self.assertTrue(strike.is_critical)

    def test_elemental_weapon_weakness_uses_effective_attack_and_is_recorded(
        self,
    ) -> None:
        items = load_mock_items()
        member = load_mock_party(
            items,
            load_mock_skills(),
            character_keys=(BATTLE_MOCK_PARTY_CHARACTER_KEYS[0],),
            internal_level=MAX_INTERNAL_LEVEL,
        )[0]
        member.equipment = member.equipment.replaced(
            {EquipmentSlot.RIGHT: items["FIRE SPEAR"]}
        )
        monster = _damage_test_monster(
            weaknesses=frozenset((ResistanceType.FIRE,)),
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (member,)
        mock.active_party_index = 0
        mock.monsters = (monster,)
        mock.attack_poses = {}
        mock.selected_command = BattleCommand.ATTACK
        mock.selectable_target_indexes = (0,)
        mock.selected_target_index = 0
        mock.target_cursor = Mock(active=True)
        mock.command_window = Mock()
        mock._refresh_monster_name_colors = Mock()
        mock._resolve_member_attack_additional_effects = Mock(return_value=((), None))
        mock.monster_record_system = Mock()
        result = SimpleNamespace(hit=True, damage=20, critical=True)

        with (
            patch("scenes.battle.random.randint", side_effect=(40, 99)),
            patch(
                "scenes.battle.resolve_physical_attack",
                return_value=result,
            ) as resolve,
        ):
            self.assertTrue(mock._begin_attack_presentation())

        self.assertTrue(resolve.call_args.kwargs["weapon_effective"])
        self.assertEqual(resolve.call_args.kwargs["critical_roll"], 99)
        self.assertTrue(mock.attack_presentation.strikes[0].is_weak)
        self.assertTrue(mock.attack_presentation.strikes[0].is_critical)
        mock._resolve_member_attack_additional_effects.assert_called_once_with(
            member,
            items["FIRE SPEAR"],
            monster,
            result,
            attacker_hidden=False,
            weapon_effective=True,
        )
        mock.monster_record_system.reveal_profile.assert_called_once_with(
            monster.key
        )
        mock.monster_record_system.reveal_affinity.assert_called_once_with(
            monster.key,
            ResistanceType.FIRE,
        )

    def test_physical_weak_popup_starts_with_the_damage_result_only_once(
        self,
    ) -> None:
        monster = _damage_test_monster()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (monster,)
        mock.action_party_index = None
        mock.affinity_popups = []
        mock._monster_draw_x = Mock(return_value=4)
        mock.attack_presentation = _attack_presentation(
            target_index=0,
            damage=10,
            poses=(),
            effect_row=2,
            is_critical=True,
            is_weak=True,
            elapsed_frame=(
                ATTACK_HIT_START_FRAME
                + ATTACK_DAMAGE_POPUP_DELAY_FRAME_COUNT
                - 1
            ),
            damage_applied=True,
            return_started=True,
        )

        mock._update_attack_presentation()
        mock._update_attack_presentation()

        self.assertEqual(len(mock.affinity_popups), 1)
        popup = mock.affinity_popups[0]
        self.assertEqual(
            (popup.affinity, popup.x, popup.y),
            (
                SpellAffinity.WEAK,
                24,
                MONSTER_POSITIONS[0][1] + 20,
            ),
        )

    def test_aim_gauge_is_consumed_by_timeline_reinsertion(self) -> None:
        actor = SimpleNamespace(agility=50)
        other = SimpleNamespace(agility=10)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock._timeline_order = TimelineOrder(
            (
                TimelineEntry(actor, 50, 64.0),
                TimelineEntry(other, 10, 40.0),
            )
        )
        mock.action_gauge_adjustment = AIM_GAUGE_ADJUSTMENT
        mock.command_cursor = SimpleNamespace(active=True)
        mock.command_window = Mock()
        mock._refresh_party_text_colors = Mock()

        mock._start_timeline_animation()

        self.assertEqual(mock.timeline_advance.after.actors, (other, actor))
        self.assertEqual(
            mock.timeline_advance.after.entries[1].gauge,
            50 + AIM_GAUGE_ADJUSTMENT,
        )
        self.assertEqual(mock.action_gauge_adjustment, 0.0)

    def test_focus_records_target_and_holds_guard_pose_for_36_frames(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(load_mock_items(), load_mock_skills(), character_keys=("Fiora",))
        mock.party_visuals = ()
        mock.monsters = (_damage_test_monster(),)
        mock.active_party_index = 0
        mock.selected_command = BattleCommand.FOCUS
        mock.selectable_target_indexes = (0,)
        mock.selected_target_index = 0
        mock.focused_target_by_party_index = {}
        mock.focus_presentation_elapsed_frame = 0
        mock.command_cursor = SimpleNamespace(active=True)
        mock.target_cursor = SimpleNamespace(active=True)
        mock.command_window = Mock()
        mock._show_battle_popup = Mock()
        mock._command_label = Mock(return_value="ためる")
        mock._refresh_monster_name_colors = Mock()
        mock._complete_current_turn = Mock()

        with patch("scenes.battle.play_se") as play_se:
            self.assertTrue(mock._begin_focus_presentation())

        self.assertEqual(mock.focused_target_by_party_index, {0: 0})
        self.assertIs(mock.phase, BattleMockPhase.FOCUS_PRESENTATION)
        self.assertFalse(mock.command_cursor.active)
        self.assertFalse(mock.target_cursor.active)
        self.assertEqual(mock._party_sprite_source_x(0), DEFEND_SPRITE_SOURCE_X)
        mock._show_battle_popup.assert_called_once_with(
            "ためる",
            FOCUS_PRESENTATION_FRAME_COUNT,
        )
        play_se.assert_called_once()

        for _frame in range(FOCUS_PRESENTATION_FRAME_COUNT - 1):
            mock._update_focus_presentation()
        mock._complete_current_turn.assert_not_called()
        mock._update_focus_presentation()
        mock._complete_current_turn.assert_called_once_with()

    def test_focus_activation_plays_four_frames_in_front_then_uses_back_aura(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.character_sprites = object()
        mock.party_visuals = (
            SimpleNamespace(member=SimpleNamespace(hp=30), battle_sprite=2),
        )
        mock.phase = BattleMockPhase.FOCUS_PRESENTATION
        mock.active_party_index = 0
        mock.focused_target_by_party_index = {0: 0}
        mock.focus_wait_animation_frame = 0
        mock._party_draw_position = Mock(return_value=(156, 40))
        mock._party_attack_pose = Mock(return_value=None)
        mock._party_sprite_source_x = Mock(return_value=DEFEND_SPRITE_SOURCE_X)
        mock._party_shadow_is_visible = Mock(return_value=False)
        mock._party_floating_offset = Mock(return_value=3)
        mock._active_party_cursor_is_visible = Mock(return_value=False)
        character = call(
            156, 37, mock.character_sprites, DEFEND_SPRITE_SOURCE_X, 64, 16, 32, 1,
        )

        for elapsed in (0, 5, 6, 11, 12, 17, 18, 23, 24, 29, 30, 35):
            with self.subTest(elapsed=elapsed):
                mock.focus_presentation_elapsed_frame = elapsed
                with patch("scenes.battle.pyxel.blt") as blt:
                    mock._draw_party()
                if elapsed < 24:
                    self.assertEqual(blt.call_args_list, [
                        character,
                        call(156, 37, 0, elapsed // 6 * 16, 160, 16, 32, 1),
                    ])
                elif elapsed < 30:
                    self.assertEqual(blt.call_args_list, [character])
                else:
                    self.assertEqual(blt.call_args_list, [
                        call(148, 37, 0, 0, 192, 32, 32, 1),
                        character,
                    ])

    def test_focus_wait_aura_loops_every_36_frames_and_stops_when_consumed(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.COMMAND
        mock.active_party_index = 1
        mock.focused_target_by_party_index = {0: 0}
        mock.focus_wait_animation_frame = 0

        with patch("scenes.battle.pyxel.blt") as blt:
            for frame in range(72):
                mock._draw_focus_effect(0, 156, 40, foreground=False)
                blt.assert_called_with(
                    148, 40, 0, frame // 12 % 3 * 32, 192, 32, 32, 1,
                )
                self.assertEqual(mock.focus_wait_animation_frame, frame % 36)
                mock._update_focus_wait_animation()
            blt.reset_mock()
            mock.focused_target_by_party_index.clear()
            mock._draw_focus_effect(0, 156, 40, foreground=False)
            mock._draw_focus_effect(0, 156, 40, foreground=True)
            blt.assert_not_called()
        mock._update_focus_wait_animation()
        self.assertEqual(mock.focus_wait_animation_frame, 0)

    def test_focus_wait_aura_is_four_pixels_above_floating_member(self) -> None:
        for race, floating_offset in ((Race.HUMAN, 0), (Race.FAIRY, 0), (Race.FAIRY, 3)):
            with self.subTest(race=race, floating_offset=floating_offset):
                mock = BattleScreenMock.__new__(BattleScreenMock)
                mock.character_sprites = object()
                mock.party_visuals = (
                    SimpleNamespace(
                        member=SimpleNamespace(hp=30, definition=SimpleNamespace(race=race)),
                        battle_sprite=2,
                    ),
                )
                mock.phase = BattleMockPhase.COMMAND
                mock.active_party_index = 1
                mock.focused_target_by_party_index = {0: 0}
                mock.focus_wait_animation_frame = 0
                mock._party_draw_position = Mock(return_value=(156, 40))
                mock._party_attack_pose = Mock(return_value=None)
                mock._party_sprite_source_x = Mock(return_value=DEFEND_SPRITE_SOURCE_X)
                mock._draw_party_shadow = Mock()
                mock._party_floating_offset = Mock(return_value=floating_offset)
                mock._active_party_cursor_is_visible = Mock(return_value=False)

                with patch("scenes.battle.pyxel.blt") as blt:
                    mock._draw_party()

                character_y = 40 - floating_offset
                effect_y = character_y - (4 if race is Race.FAIRY else 0)
                self.assertEqual(blt.call_args_list, [
                    call(148, effect_y, 0, 0, 192, 32, 32, 1),
                    call(156, character_y, mock.character_sprites,
                         DEFEND_SPRITE_SOURCE_X, 64, 16, 32, 1),
                ])

    def test_focus_effects_are_hidden_with_invisible_members_or_after_battle(self) -> None:
        for state_name in ("hidden_party_indexes", "escaped_party_indexes"):
            with self.subTest(state=state_name):
                mock = BattleScreenMock.__new__(BattleScreenMock)
                mock.party_visuals = (SimpleNamespace(),)
                mock.phase = BattleMockPhase.COMMAND
                mock.active_party_index = 0
                mock.focused_target_by_party_index = {0: 0}
                setattr(mock, state_name, {0})
                with patch("scenes.battle.pyxel.blt") as blt:
                    mock._draw_party()
                blt.assert_not_called()
        for phase in (
            BattleMockPhase.VICTORY_SUMMARY,
            BattleMockPhase.RESULT_TRANSITION,
            BattleMockPhase.ESCAPE_MESSAGE,
            BattleMockPhase.ESCAPE,
        ):
            with self.subTest(phase=phase):
                mock = BattleScreenMock.__new__(BattleScreenMock)
                mock.phase = phase
                mock.focused_target_by_party_index = {0: 0}
                with patch("scenes.battle.pyxel.blt") as blt:
                    mock._draw_focus_effect(0, 156, 40, foreground=False)
                    mock._draw_focus_effect(0, 156, 40, foreground=True)
                blt.assert_not_called()

    def test_focus_target_selection_does_not_begin_attack_movement(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.selected_command = None
        mock.selectable_target_indexes = ()
        mock.selected_target_index = None
        mock.phase = BattleMockPhase.COMMAND
        mock.command_cursor = SimpleNamespace(active=True)
        mock.target_cursor = Mock(active=False)
        mock._active_member_attack_targets = Mock(return_value=(1, 3))
        mock._begin_action_motion = Mock()
        mock._refresh_monster_name_colors = Mock()

        self.assertTrue(
            mock._begin_attack_target_selection(command=BattleCommand.FOCUS)
        )

        self.assertIs(mock.selected_command, BattleCommand.FOCUS)
        self.assertEqual(mock.selected_target_index, 3)
        self.assertIs(mock.phase, BattleMockPhase.TARGET)
        mock._begin_action_motion.assert_not_called()

    def test_focused_attack_doubles_power_and_retargets_first_living_enemy(
        self,
    ) -> None:
        dead_target = _damage_test_monster(1, hp=1)
        dead_target.state.take_damage(1)
        monsters = (_damage_test_monster(0), dead_target)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=(BATTLE_MOCK_PARTY_CHARACTER_KEYS[0],),
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.active_party_index = 0
        mock.monsters = monsters
        mock.attack_poses = {}
        mock.focused_target_by_party_index = {0: 1}
        mock.target_cursor = Mock(active=False)
        mock.command_window = Mock()
        mock._refresh_monster_name_colors = Mock()
        mock._begin_action_motion = Mock()
        mock._active_member_attack_targets = Mock(return_value=(0,))
        result = SimpleNamespace(hit=True, damage=12)

        with (
            patch("scenes.battle.member_physical_attack", return_value=21),
            patch(
                "scenes.battle.resolve_physical_attack",
                return_value=result,
            ) as resolve,
        ):
            self.assertTrue(mock._begin_focused_attack())

        self.assertEqual(mock.focused_target_by_party_index, {})
        self.assertEqual(mock.selected_target_index, 0)
        self.assertIs(mock.selected_command, BattleCommand.FOCUS)
        self.assertIs(mock.phase, BattleMockPhase.ATTACK_PRESENTATION)
        self.assertTrue(mock.attack_presentation.is_focused)
        mock._begin_action_motion.assert_called_once_with(
            use_cast_pose=False, jump=True
        )
        self.assertEqual(
            resolve.call_args.kwargs["attack"],
            21 * FOCUS_ATTACK_MULTIPLIER,
        )

    def test_focused_attack_lands_before_attacking_and_walks_back(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=(BATTLE_MOCK_PARTY_CHARACTER_KEYS[0],),
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.party_visuals = (SimpleNamespace(member=mock.party[0]),)
        mock.active_party_index = 0
        mock.monsters = (_damage_test_monster(),)
        mock.attack_poses = {}
        mock.focused_target_by_party_index = {0: 0}
        mock.target_cursor = Mock()
        mock.command_window = Mock()
        mock.action_offset_x = 0
        mock.action_motion_frame = 0
        mock._refresh_monster_name_colors = Mock()
        mock._record_equipped_weapon_action = Mock()
        mock._complete_current_turn = Mock()
        mock._active_member_attack_targets = Mock(return_value=(0,))

        with (
            patch('scenes.battle.resolve_physical_attack',
                  return_value=SimpleNamespace(hit=True, damage=12)),
            patch('scenes.battle.play_se'),
        ):
            self.assertTrue(mock._begin_focused_attack())
            for _frame in range(7):
                mock._update_action_motion()
                mock._update_attack_presentation()
                self.assertEqual(mock.attack_presentation.elapsed_frame, 0)
                self.assertEqual(mock.monsters[0].state.hp, 10_000)
                self.assertLess(mock._party_draw_position(0)[1], PARTY_SPRITE_Y[0])
            mock._update_action_motion()
            self.assertEqual(mock._party_draw_position(0), (140, 64))
            mock._update_attack_presentation()
            self.assertEqual(mock.attack_presentation.elapsed_frame, 1)
            while not mock.attack_presentation.return_started:
                mock._update_attack_presentation()

        self.assertTrue(mock.action_returning)
        self.assertFalse(mock.action_return_jump)
        mock._update_action_motion()
        self.assertEqual(mock._party_draw_position(0), (142, 64))
        self.assertEqual(mock.action_landing_guard_frames_remaining, 0)

    def test_incapacitation_cancels_focus_state(self) -> None:
        for field, value in (
            ("paralyzed", True),
            ("sleeping", 1),
            ("confused", 1),
            ("stunned", True),
        ):
            with self.subTest(field=field):
                member = SimpleNamespace(
                    hp=30,
                    paralyzed=False,
                    sleeping=0,
                    confused=0,
                    stunned=False,
                )
                setattr(member, field, value)
                mock = BattleScreenMock.__new__(BattleScreenMock)
                mock.party = (member,)
                mock.focused_target_by_party_index = {0: 2}

                mock._clear_interrupted_focus_states()

                self.assertEqual(mock.focused_target_by_party_index, {})

    def test_focused_member_attacks_before_the_command_window_opens(self) -> None:
        member = SimpleNamespace(
            hp=30,
            formation_row=FormationRow.FRONT,
            is_front_row=True,
        )
        visual = BattleMockCharacter(member, 0, 0, 0)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (member,)
        mock.party_visuals = (visual,)
        mock.timeline = (visual,)
        mock.active_party_index = None
        mock.blinking_monster_index = None
        mock.monster_blink_frames_remaining = 0
        mock.escape_requested = False
        mock.escaped_party_indexes = set()
        mock.temporary_front_party_indexes = set()
        mock.defending_party_indexes = set()
        mock.auto_battle_active = False
        mock.command_cursor = Mock()
        mock.command_window = Mock()
        mock._begin_focused_attack = Mock(return_value=True)
        mock._hide_command_guide = Mock()
        mock._refresh_command_options = Mock()
        mock._select_initial_member_command = Mock()
        mock._refresh_input_guide = Mock()
        mock._refresh_party_text_colors = Mock()

        mock._activate_timeline_head()

        self.assertEqual(mock.active_party_index, 0)
        mock._begin_focused_attack.assert_called_once_with()
        mock.command_window.open.assert_not_called()

    def test_sleeping_member_loses_one_turn_without_opening_commands(self) -> None:
        member = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=(BATTLE_MOCK_PARTY_CHARACTER_KEYS[0],),
        )[0]
        member.apply_sleep(2)
        visual = BattleMockCharacter(member, 0, 0, 0)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (member,)
        mock.party_visuals = (visual,)
        mock.timeline = (visual,)
        mock.escape_requested = False
        mock.escaped_party_indexes = set()
        mock.temporary_front_party_indexes = set()
        mock.defending_party_indexes = {0}
        mock.focused_target_by_party_index = {0: 1}
        mock.command_cursor = Mock()
        mock.command_window = Mock()
        mock.blinking_monster_index = None
        mock.monster_blink_frames_remaining = 0
        mock._start_timeline_animation = Mock()

        mock._activate_timeline_head()

        self.assertEqual(member.sleeping, 1)
        self.assertEqual(mock.defending_party_indexes, set())
        self.assertEqual(mock.focused_target_by_party_index, {})
        mock._start_timeline_animation.assert_called_once_with()
        mock.command_window.open.assert_not_called()

    def test_confused_member_opens_commands_on_the_turn_confusion_expires(self) -> None:
        member = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=(BATTLE_MOCK_PARTY_CHARACTER_KEYS[0],),
        )[0]
        member.apply_confusion(2)
        visual = BattleMockCharacter(member, 0, 0, 0)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (member,)
        mock.party_visuals = (visual,)
        mock.timeline = (visual,)
        mock.escape_requested = False
        mock.escaped_party_indexes = set()
        mock.temporary_front_party_indexes = set()
        mock.defending_party_indexes = set()
        mock.focused_target_by_party_index = {0: 1}
        mock.command_cursor = Mock()
        mock.command_window = Mock()
        mock.blinking_monster_index = None
        mock.monster_blink_frames_remaining = 0
        mock._begin_confused_party_action = Mock(return_value=True)
        mock._refresh_party_text_colors = Mock()
        mock._refresh_command_options = Mock()
        mock._select_initial_member_command = Mock()

        mock._activate_timeline_head()

        self.assertEqual(member.confused, 1)
        self.assertEqual(mock.focused_target_by_party_index, {})
        mock._begin_confused_party_action.assert_called_once_with(0)
        mock.command_window.open.assert_not_called()

        mock._activate_timeline_head()

        self.assertEqual(member.confused, 0)
        self.assertIs(mock.phase, BattleMockPhase.COMMAND)
        mock._begin_confused_party_action.assert_called_once_with(0)
        mock.command_window.open.assert_called_once_with()

    def test_confused_member_prefers_an_actionable_ally_target(self) -> None:
        party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=("Fiora", "Cerion", "Alvan"),
        )
        party[1].apply_sleep(2)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = party
        mock.party_visuals = tuple(
            BattleMockCharacter(member, 0, 0, 0) for member in party
        )
        mock.active_party_index = 0
        mock.escaped_party_indexes = set()
        mock.hidden_party_indexes = set()
        mock._begin_confused_member_friendly_attack = Mock(return_value=True)

        with patch("scenes.battle.random.choice", return_value=2) as choice:
            self.assertTrue(mock._begin_confused_party_action(0))

        choice.assert_called_once_with((2,))
        mock._begin_confused_member_friendly_attack.assert_called_once_with(
            0,
            2,
        )

    def test_confused_member_jumps_to_attack_an_enemy_when_no_ally_is_available(self) -> None:
        party = load_mock_party(
            load_mock_items(), load_mock_skills(), character_keys=("Fiora", "Cerion")
        )
        party[1].apply_sleep(2)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = party
        mock.monsters = (_damage_test_monster(),)
        mock.active_party_index = 0
        mock.action_offset_x = 0
        mock.action_motion_frame = 0
        mock.target_cursor = Mock()
        mock.command_window = Mock()
        mock._refresh_monster_name_colors = Mock()

        self.assertTrue(mock._begin_confused_party_action(0))

        presentation = mock.attack_presentation
        self.assertEqual(presentation.target_side, "enemy")
        self.assertEqual(presentation.target_index, 0)
        self.assertTrue(mock.action_forward_jump)
        mock._update_action_motion()
        mock._update_attack_presentation()
        self.assertEqual(presentation.elapsed_frame, 0)

    def test_confused_member_friendly_attack_uses_physical_resolution(self) -> None:
        party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=("Fiora", "Cerion"),
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = party
        mock.active_party_index = 0
        mock.defending_party_indexes = set()
        mock.hidden_party_indexes = set()
        weapon = party[0].equipment.weapon_at(EquipmentSlot.RIGHT)
        assert weapon is not None
        mock.attack_poses = {
            f"{weapon.weapon_img}_1": AttackPoseDefinition(
                f"{weapon.weapon_img}_1",
                weapon.weapon_img,
                "1",
                1,
                (),
            ),
            f"{weapon.weapon_img}_2": AttackPoseDefinition(
                f"{weapon.weapon_img}_2",
                weapon.weapon_img,
                "2",
                2,
                (),
            ),
        }
        mock.command_cursor = Mock()
        mock.command_window = Mock()

        with patch("scenes.battle.random.randint", return_value=0):
            self.assertTrue(mock._begin_confused_member_friendly_attack(0, 1))

        presentation = mock.attack_presentation
        assert presentation is not None
        self.assertEqual(presentation.target_side, "ally")
        self.assertEqual(presentation.target_index, 1)
        self.assertTrue(presentation.strikes[0].is_hit)
        self.assertGreater(presentation.strikes[0].damage, 0)
        self.assertEqual(
            tuple(pose.branch for pose in presentation.strikes[0].poses),
            ("1", "2"),
        )
        self.assertEqual(
            presentation.strikes[0].effect_row,
            ATTACK_EFFECT_ROW_BY_SUBTYPE.get(weapon.subtype),
        )
        self.assertIs(mock.phase, BattleMockPhase.ATTACK_PRESENTATION)

    def test_poison_damage_precedes_a_sleeping_members_skipped_turn(self) -> None:
        member = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=(BATTLE_MOCK_PARTY_CHARACTER_KEYS[0],),
        )[0]
        member.poisoned = True
        member.apply_sleep(2)
        starting_hp = member.hp
        visual = BattleMockCharacter(member, 0, 0, 0)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (member,)
        mock.party_visuals = (visual,)
        mock.timeline = (visual,)
        mock.escape_requested = False
        mock.escaped_party_indexes = set()
        mock.temporary_front_party_indexes = set()
        mock.defending_party_indexes = set()
        mock.focused_target_by_party_index = {}
        mock.command_cursor = Mock()
        mock.command_window = Mock()
        mock.blinking_monster_index = None
        mock.monster_blink_frames_remaining = 0
        mock.spell_damage_popups = []
        mock._party_draw_position = Mock(return_value=(172, 64))
        mock._refresh_party_hp_text = Mock()
        mock._start_timeline_animation = Mock()

        mock._activate_timeline_head()

        expected_damage = (member.max_hp + 15) // 16
        self.assertEqual(member.hp, starting_hp - expected_damage)
        self.assertEqual(member.sleeping, 1)
        self.assertEqual(mock.spell_damage_popups[0].damage, expected_damage)
        mock._start_timeline_animation.assert_called_once_with()

    def test_inner_steel_clears_conditions_and_plays_cure_before_resuming_the_turn(self) -> None:
        skills = load_mock_skills()
        member = load_mock_party(load_mock_items(), skills, character_keys=("Fiora",))[0]
        member.skills.append(skills["Inner Steel"])
        visual = BattleMockCharacter(member, 0, 0, 0)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (member,)
        mock.party_visuals = mock.timeline = (visual,)
        mock.defending_party_indexes = set()
        mock._apply_turn_start_hp_change = Mock(return_value=False)
        mock._open_global_command_menu = Mock()
        mock._start_timeline_animation = Mock()
        mock._refresh_party_text_colors = Mock()
        mock._party_draw_position = Mock(return_value=(172, 64))
        mock.character_sprites = object()
        definition = load_spell_effects(FIXTURE_DIR / "effects" / "spells.json")["CURE"]
        mock.spell_effects = {"CURE": definition}
        mock.spell_effect_renderer = Mock()
        mock.palette_shifter = Mock()
        starting_mp = member.mp

        for conditions in (
            {"sleeping": 2, "silenced": 2},
            {"confused": 2, "silenced": 2},
            {"speed_modifier": -1, "slow_turns": 3, "protection_level": 1},
            {"protection_level": -1, "defense_down_turns": 3, "speed_modifier": 2},
        ):
            with self.subTest(conditions=conditions):
                mock._apply_turn_start_hp_change.reset_mock()
                mock._open_global_command_menu.reset_mock()
                mock.spell_effect_renderer.reset_mock()
                mock.initial_global_command_pending = True
                member.speed_modifier = member.protection_level = 0
                for name, value in conditions.items():
                    setattr(member, name, value)
                member.poisoned = True
                with patch("scenes.battle.play_se"):
                    mock._activate_timeline_head()
                    self.assertEqual((member.sleeping, member.confused, member.silenced), (0, 0, 0))
                    self.assertEqual(member.speed_modifier, max(0, conditions.get("speed_modifier", 0)))
                    self.assertEqual(member.protection_level, max(0, conditions.get("protection_level", 0)))
                    self.assertEqual((member.slow_turns, member.defense_down_turns), (0, 0))
                    self.assertTrue(member.poisoned)
                    self.assertEqual(mock.inner_steel_recovery_index, 0)
                    self.assertIs(mock.phase, BattleMockPhase.INNER_STEEL_RECOVERY)
                    effect, = mock.action_presentation.spell_effects
                    self.assertEqual((effect.target_side, effect.target_index), ("ally", 0))
                    self.assertIs(effect.player.definition, definition)
                    self.assertEqual(effect.player.center, (180, 80))
                    mock._draw_spell_effects()
                    mock._draw_party_body(0, 172, 64, 0, 16)
                    mock.spell_effect_renderer.draw_effect.assert_called_once_with(effect.player)
                    self.assertIs(mock.spell_effect_renderer.draw_target.call_args.args[0], effect.player)
                    for _ in range(effect.player.playback_frames - 1):
                        mock._update_inner_steel_recovery()
                    mock._apply_turn_start_hp_change.assert_not_called()
                    mock._open_global_command_menu.assert_not_called()
                    mock._update_inner_steel_recovery()

                self.assertIsNone(mock.action_presentation)
                mock.palette_shifter.remove_variant.assert_called_with(SPELL_EFFECT_FLASH_PALETTE)
                mock._apply_turn_start_hp_change.assert_called_once_with(visual)
                mock._open_global_command_menu.assert_called_once_with()
                self.assertEqual(member.mp, starting_mp)
        mock._start_timeline_animation.assert_not_called()

    def test_inner_steel_weapon_attack_uses_the_quarter_hp_boundary(self) -> None:
        skills = load_mock_skills()
        member = load_mock_party(load_mock_items(), skills, character_keys=("Fiora",))[0]
        base_attack = BattleScreenMock._member_actual_physical_attack(member)
        self.assertGreater(base_attack, 0)
        member.skills.append(skills["Inner Steel"])
        member.hp = member.max_hp // 4 + 1
        member.poisoned = True
        self.assertFalse(member.inner_steel_active)
        self.assertEqual(BattleScreenMock._member_actual_physical_attack(member), base_attack)

        member.hp -= 1
        self.assertTrue(member.inner_steel_active)
        self.assertEqual(BattleScreenMock._member_actual_physical_attack(member), base_attack * 3 // 2)
        member.hp = 0
        self.assertFalse(member.inner_steel_active)

    def test_regenerate_recovers_one_sixteenth_at_turn_start(self) -> None:
        skills = load_mock_skills()
        member = load_mock_party(
            load_mock_items(),
            skills,
            character_keys=(BATTLE_MOCK_PARTY_CHARACTER_KEYS[0],),
        )[0]
        member.skills.append(skills["Regenerate"])
        member.hp = 1
        visual = BattleMockCharacter(member, 0, 0, 0)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (member,)
        mock.party_visuals = (visual,)
        mock.spell_damage_popups = []
        mock.healing_popups = []
        mock._party_draw_position = Mock(return_value=(172, 64))
        mock._refresh_party_hp_text = Mock()

        self.assertFalse(mock._apply_turn_start_hp_change(visual))

        expected_healing = (member.max_hp + 15) // 16
        self.assertEqual(member.hp, 1 + expected_healing)
        self.assertEqual(mock.healing_popups[0].amount, expected_healing)
        self.assertEqual(mock.spell_damage_popups, [])
        mock._refresh_party_hp_text.assert_called_once_with(0)

    def test_regenerate_cancels_normal_poison_at_turn_start(self) -> None:
        skills = load_mock_skills()
        member = load_mock_party(
            load_mock_items(),
            skills,
            character_keys=(BATTLE_MOCK_PARTY_CHARACTER_KEYS[0],),
        )[0]
        member.skills.append(skills["Regenerate"])
        member.poisoned = True
        starting_hp = member.hp
        visual = BattleMockCharacter(member, 0, 0, 0)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (member,)
        mock.party_visuals = (visual,)
        mock.spell_damage_popups = []
        mock.healing_popups = []

        self.assertFalse(mock._apply_turn_start_hp_change(visual))

        self.assertEqual(member.hp, starting_hp)
        self.assertEqual(mock.healing_popups, [])
        self.assertEqual(mock.spell_damage_popups, [])

    def test_lethal_attack_starts_death_then_removes_enemy(self) -> None:
        monster = BattleMockMonster(
            key="monster",
            names={},
            image_id="0",
            width=64,
            height=64,
            icon_x=0,
            icon_y=16,
            is_front_row=True,
            state=MonsterBattleState(max_hp=10),
            agility=12,
        )
        actor = object()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (monster,)
        mock.timeline = (actor, monster)
        mock._timeline_order = TimelineOrder(
            (TimelineEntry(actor, 10, 64.0), TimelineEntry(monster, 10, 50.0))
        )
        mock.phase = BattleMockPhase.ATTACK_PRESENTATION
        mock.attack_presentation = _attack_presentation(0, 10, (), 1)
        mock.action_party_index = 0
        mock.action_offset_x = ACTION_MOVE_DISTANCE
        mock.action_motion_frame = 0
        mock.action_returning = False
        mock.action_uses_cast_pose = False
        mock.action_return_jump = False
        mock.action_return_frame = 0
        mock.action_return_start_offset = 0
        mock.selected_target_index = 0
        mock.selectable_target_indexes = (0,)
        mock.target_cursor = Mock(active=False)
        mock.command_window = Mock()
        mock.palette_shifter = Mock()
        mock._complete_current_turn = Mock()
        mock.result = None

        with patch("scenes.battle.play_se") as play_se:
            for _frame in range(
                ATTACK_HIT_START_FRAME
                + ATTACK_DAMAGE_POPUP_DELAY_FRAME_COUNT
                + ATTACK_DAMAGE_FRAME_COUNT
            ):
                mock._update_attack_presentation()

        self.assertEqual(monster.state.hp, 0)
        self.assertEqual(play_se.call_count, 2)
        self.assertIs(mock.phase, BattleMockPhase.MONSTER_DEATH)
        self.assertEqual(mock.dying_monster_indexes, (0,))
        self.assertIsInstance(mock.monster_death_animation, MonsterDeathAnimation)

        frame_count = (
            MONSTER_DEATH_TINT_FRAME_COUNT
            + MONSTER_DEATH_BRIGHTEN_FRAME_COUNT
            + MONSTER_DEATH_DISSOLVE_FRAME_COUNT
        )
        for _frame in range(frame_count):
            mock._update_monster_death_animation()

        self.assertNotIn(monster, mock.timeline)
        self.assertEqual(mock.timeline[0], actor)
        self.assertEqual(mock.dying_monster_indexes, ())
        self.assertIsNone(mock.monster_death_animation)
        self.assertEqual(
            mock.palette_shifter.remove_variant.call_args_list[0],
            call(UNSELECTABLE_TARGET_PALETTE),
        )
        self.assertEqual(
            mock.palette_shifter.remove_variant.call_args_list[-1],
            call(MONSTER_DEATH_PALETTE),
        )
        self.assertIs(mock.result, BattleResult.VICTORY)
        mock._complete_current_turn.assert_not_called()

    def test_monster_death_reuses_unselectable_palette_slot(self) -> None:
        colors = list(range(62))
        palette_shifter = PaletteShifter(colors, Mock())
        base_variant = tuple(colors)
        palette_shifter.define_variant(DIMMED_PALETTE, base_variant)
        palette_shifter.define_variant(MONOCHROME_PALETTE, base_variant)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.palette_shifter = palette_shifter
        mock.monster_death_animation = MonsterDeathAnimation()

        mock._sync_unselectable_target_palette()
        self.assertEqual(len(colors), 248)

        mock._sync_monster_death_palette()

        self.assertEqual(len(colors), 248)
        with palette_shifter.shifted(MONSTER_DEATH_PALETTE):
            pass
        with self.assertRaisesRegex(KeyError, UNSELECTABLE_TARGET_PALETTE):
            with palette_shifter.shifted(UNSELECTABLE_TARGET_PALETTE):
                pass

        mock._release_palette_variant(MONSTER_DEATH_PALETTE)
        mock._sync_unselectable_target_palette()
        with palette_shifter.shifted(UNSELECTABLE_TARGET_PALETTE):
            pass

    def test_boss_death_holds_normal_image_for_twelve_frames(self) -> None:
        boss = _damage_test_monster(0, hp=1)
        boss.boss_type = 1
        boss.state.defeat()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (boss,)
        mock.monster_images = {boss.key: object()}
        mock.blinking_monster_index = None
        mock.monster_blink_frames_remaining = 0
        mock.target_cursor = Mock()
        mock.command_window = Mock()
        mock.palette_shifter = Mock()
        mock._sync_monster_death_palette = Mock()

        with patch("scenes.battle.play_se") as play_se:
            self.assertTrue(mock._begin_monster_death(0))
            self.assertEqual(
                mock.monster_death_delay_frames_remaining,
                BOSS_MONSTER_DEATH_DELAY_FRAME_COUNT,
            )
            mock._sync_monster_death_palette.assert_not_called()
            play_se.assert_not_called()

            with (
                patch("tools.screen_mocks.battle.pyxel.blt") as blt,
                patch("tools.screen_mocks.battle.pyxel.dither") as dither,
            ):
                mock._draw_monsters()
            blt.assert_called_once()
            dither.assert_not_called()
            mock.palette_shifter.shifted.assert_not_called()

            for _frame in range(BOSS_MONSTER_DEATH_DELAY_FRAME_COUNT - 1):
                mock._update_monster_death_animation()
            self.assertEqual(mock.monster_death_animation.elapsed_frames, 0)
            mock._sync_monster_death_palette.assert_not_called()
            play_se.assert_not_called()

            mock._update_monster_death_animation()
            self.assertEqual(mock.monster_death_delay_frames_remaining, 0)
            self.assertEqual(mock.monster_death_animation.elapsed_frames, 0)
            mock._sync_monster_death_palette.assert_called_once_with()
            play_se.assert_called_once()

            mock._update_monster_death_animation()
            self.assertEqual(mock.monster_death_animation.elapsed_frames, 1)

    def test_mixed_simultaneous_defeat_waits_for_boss(self) -> None:
        normal = _damage_test_monster(0, hp=1)
        boss = _damage_test_monster(1, hp=1)
        boss.boss_type = 1
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (normal, boss)
        mock.target_cursor = Mock()
        mock.command_window = Mock()
        mock._sync_monster_death_palette = Mock()

        with patch("scenes.battle.play_se") as play_se:
            self.assertTrue(mock._begin_monster_deaths((0, 1)))

        self.assertEqual(mock.dying_monster_indexes, (0, 1))
        self.assertEqual(
            mock.monster_death_delay_frames_remaining,
            BOSS_MONSTER_DEATH_DELAY_FRAME_COUNT,
        )
        play_se.assert_not_called()

    def test_poison_death_of_timeline_head_removes_head_after_death_effect(self) -> None:
        dying = _damage_test_monster(0, hp=1)
        dying.state.poisoned = True
        dying.state.take_poison_damage(1)
        living = _damage_test_monster(1, hp=10)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (dying, living)
        mock._timeline_order = TimelineOrder(
            (
                TimelineEntry(dying, 1, 64.0),
                TimelineEntry(living, 1, 50.0),
            )
        )
        mock.timeline = mock._timeline_order.actors
        mock.monster_death_animation = MonsterDeathAnimation()
        mock.dying_monster_indexes = (0,)
        mock.monster_death_from_timeline_head = True
        mock.action_party_index = None
        mock._sync_monster_death_palette = Mock()
        mock._release_palette_variant = Mock()
        mock._start_timeline_removal_animation = Mock()

        frame_count = (
            MONSTER_DEATH_TINT_FRAME_COUNT
            + MONSTER_DEATH_BRIGHTEN_FRAME_COUNT
            + MONSTER_DEATH_DISSOLVE_FRAME_COUNT
        )
        for _frame in range(frame_count):
            mock._update_monster_death_animation()

        self.assertIs(mock.timeline[0], dying)
        mock._start_timeline_removal_animation.assert_called_once_with()
        self.assertFalse(mock.monster_death_from_timeline_head)

    def test_victory_clears_remaining_damage_popups(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.spell_damage_popups = [BattleSpellDamagePopup(10, 20, 3)]

        mock._clear_damage_popups_for_victory()

        self.assertEqual(mock.spell_damage_popups, [])

    def test_simultaneous_spell_defeats_share_one_monster_death_effect(self) -> None:
        monsters = (_damage_test_monster(0, hp=1), _damage_test_monster(1, hp=1))
        actor = object()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = monsters
        mock._timeline_order = TimelineOrder(
            (
                TimelineEntry(actor, 10, 64.0),
                TimelineEntry(monsters[0], 10, 50.0),
                TimelineEntry(monsters[1], 10, 40.0),
            )
        )
        mock.timeline = mock._timeline_order.actors
        mock.action_party_index = None
        mock.target_cursor = Mock(active=False)
        mock.command_window = Mock()
        mock.palette_shifter = Mock()
        mock.progression = Mock()
        mock._complete_current_turn = Mock()
        mock.result = None
        frame_count = (
            MONSTER_DEATH_TINT_FRAME_COUNT
            + MONSTER_DEATH_BRIGHTEN_FRAME_COUNT
            + MONSTER_DEATH_DISSOLVE_FRAME_COUNT
        )

        with patch("scenes.battle.play_se") as play_se:
            self.assertTrue(mock._begin_monster_deaths((0, 1)))
            self.assertEqual(mock.dying_monster_indexes, (0, 1))
            for _frame in range(frame_count):
                mock._update_monster_death_animation()

        play_se.assert_called_once()
        mock.progression.record_simultaneous_enemy_defeats.assert_called_once_with(
            (0, 1)
        )
        mock.progression.record_enemy_defeat.assert_not_called()
        self.assertEqual(mock.dying_monster_indexes, ())
        self.assertFalse(monsters[0].is_alive)
        self.assertFalse(monsters[1].is_alive)
        self.assertNotIn(monsters[0], mock.timeline)
        self.assertNotIn(monsters[1], mock.timeline)
        self.assertIs(mock.result, BattleResult.VICTORY)
        mock._complete_current_turn.assert_not_called()

    def test_monster_death_draw_uses_shifted_palette_and_dither(self) -> None:
        monster = BattleMockMonster(
            key="Coyote",
            names={},
            image_id="3",
            width=64,
            height=64,
            icon_x=224,
            icon_y=16,
            is_front_row=True,
            state=MonsterBattleState(max_hp=2),
            agility=12,
            shadow=1,
        )
        monster.state.defeat()
        animation = MonsterDeathAnimation()
        for _frame in range(
            MONSTER_DEATH_TINT_FRAME_COUNT
            + MONSTER_DEATH_BRIGHTEN_FRAME_COUNT
            + MONSTER_DEATH_DISSOLVE_FRAME_COUNT // 2
        ):
            animation.update()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (monster,)
        mock.monster_images = {"Coyote": object()}
        mock.monster_shadow = object()
        mock.blinking_monster_index = None
        mock.monster_blink_frames_remaining = 0
        mock.phase = BattleMockPhase.MONSTER_DEATH
        mock.dying_monster_indexes = (0,)
        mock.monster_death_animation = animation
        mock.palette_shifter = Mock()
        mock.palette_shifter.shifted.return_value = nullcontext()

        with (
            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
            patch("tools.screen_mocks.battle.pyxel.dither") as dither,
        ):
            draws = Mock()
            draws.attach_mock(dither, "dither")
            draws.attach_mock(blt, "blt")
            draws.attach_mock(mock.palette_shifter.shifted, "shifted")
            mock._draw_monsters()

        mock.palette_shifter.shifted.assert_called_once_with(
            MONSTER_DEATH_PALETTE
        )
        self.assertEqual(dither.call_args_list, [call(0.5), call(1.0)])
        self.assertEqual(
            draws.mock_calls,
            [
                call.dither(0.5),
                call.blt(4, 108, mock.monster_shadow, 0, 0, 64, 5, 1),
                call.shifted(MONSTER_DEATH_PALETTE),
                call.blt(4, 46, mock.monster_images["Coyote"], 0, 0, 64, 64, 1),
                call.dither(1.0),
            ],
        )

    def test_simultaneous_monster_deaths_draw_with_shared_animation(self) -> None:
        monsters = (
            _damage_test_monster(0, hp=1),
            _damage_test_monster(1, hp=1),
        )
        for monster in monsters:
            monster.state.defeat()
        animation = MonsterDeathAnimation()
        for _frame in range(
            MONSTER_DEATH_TINT_FRAME_COUNT
            + MONSTER_DEATH_BRIGHTEN_FRAME_COUNT
            + MONSTER_DEATH_DISSOLVE_FRAME_COUNT // 2
        ):
            animation.update()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = monsters
        mock.monster_images = {monster.key: object() for monster in monsters}
        mock.blinking_monster_index = None
        mock.monster_blink_frames_remaining = 0
        mock.phase = BattleMockPhase.MONSTER_DEATH
        mock.dying_monster_indexes = (0, 1)
        mock.monster_death_animation = animation
        mock.palette_shifter = Mock()
        mock.palette_shifter.shifted.return_value = nullcontext()

        with (
            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
            patch("tools.screen_mocks.battle.pyxel.dither") as dither,
        ):
            mock._draw_monsters()

        self.assertEqual(
            mock.palette_shifter.shifted.call_args_list,
            [call(MONSTER_DEATH_PALETTE), call(MONSTER_DEATH_PALETTE)],
        )
        self.assertEqual(
            dither.call_args_list,
            [call(0.5), call(1.0), call(0.5), call(1.0)],
        )
        self.assertEqual(blt.call_count, 2)

    def test_defeating_last_front_monster_promotes_living_rear_monsters(
        self,
    ) -> None:
        rear_monster = BattleMockMonster(
            key="rear",
            names={},
            image_id="1",
            width=64,
            height=64,
            icon_x=0,
            icon_y=0,
            is_front_row=False,
            state=MonsterBattleState(max_hp=2),
            agility=12,
        )
        front_monster = BattleMockMonster(
            key="front",
            names={},
            image_id="2",
            width=64,
            height=64,
            icon_x=0,
            icon_y=0,
            is_front_row=True,
            state=MonsterBattleState(max_hp=2),
            agility=12,
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (rear_monster, front_monster)
        mock.selectable_target_indexes = (1,)
        mock.selected_target_index = 1
        mock.target_cursor = SimpleNamespace(active=True)
        mock.command_window = Mock()
        mock.palette_shifter = Mock()

        with patch("scenes.battle.play_se") as play_se:
            self.assertTrue(mock._begin_monster_death())

        self.assertFalse(front_monster.is_alive)
        self.assertTrue(rear_monster.is_front_row)
        play_se.assert_called_once()

        rear_monster.restore()
        self.assertTrue(rear_monster.is_alive)
        self.assertFalse(rear_monster.is_front_row)

    def test_unselectable_rear_monster_uses_gray_palette_only_during_manual_target_selection(
        self,
    ) -> None:
        monsters = (
            BattleMockMonster(
                key="rear",
                names={},
                image_id="1",
                width=64,
                height=64,
                icon_x=0,
                icon_y=0,
                is_front_row=False,
                state=MonsterBattleState(max_hp=2),
                agility=12,
            ),
            BattleMockMonster(
                key="front",
                names={},
                image_id="2",
                width=64,
                height=64,
                icon_x=0,
                icon_y=0,
                is_front_row=True,
                state=MonsterBattleState(max_hp=2),
                agility=12,
            ),
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = monsters
        mock.monster_images = {"rear": object(), "front": object()}
        mock.blinking_monster_index = None
        mock.monster_blink_frames_remaining = 0
        mock.phase = BattleMockPhase.TARGET
        mock.selectable_target_indexes = (1,)
        mock.dying_monster_indexes = ()
        mock.palette_shifter = Mock()
        mock.palette_shifter.shifted.return_value = nullcontext()

        for auto, has_target_palette, expected_palette in (
            (True, True, None),
            (True, False, None),
            (False, True, UNSELECTABLE_TARGET_PALETTE),
            (False, False, MONOCHROME_PALETTE),
        ):
            with self.subTest(auto=auto, has_target_palette=has_target_palette):
                mock.auto_battle_active = auto
                mock.palette_shifter.has_variant.return_value = has_target_palette
                mock.palette_shifter.shifted.reset_mock()
                with (
                    patch("tools.screen_mocks.battle.pyxel.blt") as blt,
                    patch("tools.screen_mocks.battle.pyxel.dither") as dither,
                ):
                    mock._draw_monsters()

                if expected_palette is None:
                    mock.palette_shifter.shifted.assert_not_called()
                else:
                    mock.palette_shifter.shifted.assert_called_once_with(expected_palette)
                dither.assert_not_called()
                self.assertEqual(blt.call_count, 2)

    def test_identify_command_opens_enemy_target_selection(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.COMMAND
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            confirm=InputButton(triggered=True, held=True)
        )
        mock.command_cursor = Mock()
        mock.command_cursor.selected_key = BattleCommand.IDENTIFY
        mock.command_window = Mock()
        mock.command_window.is_closed = False
        mock.command_window.is_open = True
        mock.selected_command = None
        mock.active_party_index = 1
        mock.last_command_by_party_index = {}
        mock._begin_identify_target_selection = Mock(return_value=True)
        mock._complete_current_turn = Mock()

        mock.update()

        self.assertEqual(
            mock.last_command_by_party_index,
            {1: BattleCommand.IDENTIFY},
        )
        mock._begin_identify_target_selection.assert_called_once_with()
        mock._complete_current_turn.assert_not_called()

    def test_identify_can_target_any_living_monster_and_uses_cast_motion(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.active_party_index = 0
        mock.party = (
            SimpleNamespace(has_skill=lambda key: key == "Identify"),
        )
        mock.monsters = (
            SimpleNamespace(is_alive=True),
            SimpleNamespace(is_alive=False),
            SimpleNamespace(is_alive=True),
        )
        mock.command_cursor = Mock(active=True)
        mock.target_cursor = Mock(active=False)
        mock._begin_action_motion = Mock()
        mock._refresh_monster_name_colors = Mock()

        self.assertTrue(mock._begin_identify_target_selection())

        self.assertIs(mock.selected_command, BattleCommand.IDENTIFY)
        self.assertEqual(mock.selectable_target_indexes, (0, 2))
        self.assertEqual(mock.selected_target_index, 2)
        self.assertIs(mock.phase, BattleMockPhase.TARGET)
        mock._begin_action_motion.assert_called_once_with(use_cast_pose=True)
        mock.target_cursor.select_key.assert_called_once_with(2)

    def test_identify_effect_uses_the_authored_bank_zero_tiles(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.IDENTIFY_PRESENTATION
        mock.identify_target_index = 0
        mock.monsters = (SimpleNamespace(width=64, height=64),)
        mock._monster_draw_position = Mock(return_value=(4, 56))

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock.identify_effect_elapsed_frame = 0
            mock._draw_identify_effect()

            self.assertEqual(
                blt.call_args_list,
                [
                    call(12, 64, 0, 0, 144, 16, 16, 1),
                    call(44, 64, 0, 16, 144, 16, 16, 1),
                    call(12, 96, 0, 32, 144, 16, 16, 1),
                    call(44, 96, 0, 48, 144, 16, 16, 1),
                ],
            )
            self.assertEqual(IDENTIFY_EFFECT_TRANSPARENT_INDEX, 1)

            blt.reset_mock()
            mock.identify_effect_elapsed_frame = 2
            mock._draw_identify_effect()

        blt.assert_called_once_with(
            28,
            80,
            0,
            IDENTIFY_EFFECT_CENTER_SOURCE_X,
            IDENTIFY_EFFECT_SOURCE_Y,
            IDENTIFY_EFFECT_TILE_SIZE,
            IDENTIFY_EFFECT_TILE_SIZE,
            IDENTIFY_EFFECT_TRANSPARENT_INDEX,
        )

    def test_identify_confirmation_starts_the_effect_and_plays_identify_se(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.active_party_index = 0
        mock.selected_target_index = 2
        mock.selectable_target_indexes = (0, 2)
        mock.target_cursor = Mock(active=True)
        mock.hidden_party_indexes = {0}
        mock._refresh_monster_name_colors = Mock()

        with patch("scenes.battle.play_se") as play_se:
            self.assertTrue(mock._begin_identify_presentation())

        self.assertIs(mock.phase, BattleMockPhase.IDENTIFY_PRESENTATION)
        self.assertEqual(mock.identify_target_index, 2)
        self.assertEqual(mock.identify_effect_elapsed_frame, 0)
        self.assertFalse(mock.target_cursor.active)
        self.assertEqual(mock.hidden_party_indexes, set())
        play_se.assert_called_once()

    def test_identify_reveals_the_record_after_its_effect_and_opens_da2_detail(
        self,
    ) -> None:
        save_data = SaveData()
        records = MonsterRecordSystem(save_data)
        records.register_encounter(("Giant Spider",))
        monster = SimpleNamespace(key="Giant Spider", width=64, height=64)
        definition = object()
        detail_window = Mock()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.identify_target_index = 0
        mock.identify_effect_elapsed_frame = IDENTIFY_EFFECT_FRAME_COUNT - 1
        mock.monsters = (monster,)
        mock.monster_record_system = records
        mock.monster_definitions_by_key = {monster.key: definition}
        mock.monster_book_number_by_key = {monster.key: 1}
        mock.save_data = save_data
        mock.item_catalog = {}
        mock.texts = object()
        mock.localizer = object()
        mock.identify_text_factory = object()
        mock.identified_monster_indexes = set()
        mock.window_factory = Mock()
        mock.window_factory.create.return_value = detail_window

        with patch(
            "scenes.battle.identify_detail_texts",
            return_value=(WindowText("detail", 2, 2),),
        ) as detail_texts:
            mock._update_identify_presentation()

        self.assertEqual(
            save_data.monster_records[monster.key],
            set(MONSTER_IDENTIFY_FIELD_KEYS),
        )
        self.assertEqual(mock.identified_monster_indexes, {0})
        self.assertIs(mock.phase, BattleMockPhase.IDENTIFY_RESULT)
        detail_texts.assert_called_once()
        self.assertIs(detail_texts.call_args.kwargs["definition"], definition)
        self.assertEqual(
            detail_texts.call_args.kwargs["revealed_fields"],
            set(MONSTER_IDENTIFY_FIELD_KEYS),
        )
        self.assertEqual(
            mock.window_factory.create.call_args.args[:4],
            (*IDENTIFY_DETAIL_SMALL_WINDOW_GRID, 36),
        )
        detail_window.open_immediately.assert_called_once_with()

    def test_identify_detail_hides_boss_hp_and_omits_stun_affinity(self) -> None:
        records = load_fixture_records("monsters.json")
        record = dict(next(record for record in records if record["is_boss"] == 1))
        record["tolerance"] = "炎止"
        definition = MonsterDefinition.from_record(record)
        text_factory = Mock()
        text_factory.create.side_effect = (
            lambda text, x, y, **kwargs: WindowText(text, x, y, **kwargs)
        )

        detail = identify_detail_texts(
            number=1,
            definition=definition,
            revealed_fields=set(MONSTER_IDENTIFY_FIELD_KEYS),
            items=load_mock_items(),
            texts=TextCatalog.from_json(FIXTURE_DIR / "texts.json"),
            localizer=Localizer(Language.JAPANESE),
            text_factory=text_factory,
        )
        lines = [text.text for text in detail]

        hp_line = next(text for text in lines if text.startswith("さいだいＨＰ"))
        mp_line = next(text for text in lines if text.startswith("さいだいＭＰ"))
        self.assertTrue(hp_line.endswith("？？？？"))
        self.assertIn(ascii_to_fullwidth(str(definition.max_mp)), mp_line)
        self.assertTrue(any(text.startswith("おたから：") for text in lines))
        self.assertFalse(any(text == "おたから：？？？？" for text in lines))
        self.assertTrue(any("%FIRE%" in text for text in lines))
        self.assertFalse(any("スタン" in text or "止" in text for text in lines))

    def test_defeating_an_identified_type_two_boss_unlocks_hp_only_in_bestiary(self) -> None:
        record = next(r for r in load_fixture_records("monsters.json") if r["is_boss"] == 2)
        monster, other = (
            BattleMockMonster.from_record(record, is_front_row=True) for _ in range(2)
        )
        scene = BattleScreenMock.__new__(BattleScreenMock)
        scene.monsters = (monster, other)
        scene.save_data = SaveData()
        scene.monster_record_system = MonsterRecordSystem(scene.save_data)
        scene.monster_definitions_by_key = {monster.key: MonsterDefinition.from_record(record)}
        scene.monster_book_number_by_key = {monster.key: 1}
        scene.identified_monster_indexes = set()
        scene.item_catalog = load_mock_items()
        scene.texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
        scene.localizer = Localizer(Language.JAPANESE)
        scene.identify_text_factory = Mock()
        scene.identify_text_factory.create.side_effect = WindowText
        scene.window_factory = Mock()
        scene.target_cursor = Mock()
        scene.command_window = Mock()
        scene._draw_small_text_with_edge = Mock()

        def identify(index):
            scene.identify_target_index = index
            scene.identify_effect_elapsed_frame = IDENTIFY_EFFECT_FRAME_COUNT - 1
            scene._update_identify_presentation()
            texts = scene.window_factory.create.call_args.args[-1]
            return next(text.text for text in texts if text.text.startswith("さいだいＨＰ"))

        self.assertTrue(identify(0).endswith("？？？？"))
        self.assertEqual(scene.save_data.monster_records[monster.key], MONSTER_IDENTIFY_FIELD_KEYS)
        scene._draw_identified_monster_hp(0, monster, 4, 56)
        scene._draw_small_text_with_edge.assert_not_called()

        scene._begin_monster_death(1)
        self.assertNotIn(
            MONSTER_IDENTIFIED_DEFEAT_FIELD_KEY, scene.save_data.monster_records[monster.key]
        )

        scene._begin_monster_death(0)
        self.assertIn(
            MONSTER_IDENTIFIED_DEFEAT_FIELD_KEY, scene.save_data.monster_records[monster.key]
        )
        other.restore()
        self.assertTrue(identify(1).endswith("？？？？"))
        scene._draw_identified_monster_hp(1, other, 4, 56)
        scene._draw_small_text_with_edge.assert_not_called()

    def test_identify_name_shows_flying_icon_for_both_shadow_modes(self) -> None:
        record = load_fixture_records("monsters.json")[0]
        text_factory = Mock()
        text_factory.create.side_effect = (
            lambda text, x, y, **kwargs: WindowText(text, x, y, **kwargs)
        )
        for shadow in (0, 1, 2):
            for revealed in (set(), set(MONSTER_IDENTIFY_FIELD_KEYS)):
                with self.subTest(shadow=shadow, revealed=revealed):
                    detail = identify_detail_texts(
                        number=1,
                        definition=MonsterDefinition.from_record({**record, "shadow": shadow}),
                        revealed_fields=revealed,
                        items=load_mock_items(),
                        texts=TextCatalog.from_json(FIXTURE_DIR / "texts.json"),
                        localizer=Localizer(Language.JAPANESE),
                        text_factory=text_factory,
                    )
                    self.assertEqual("%FLY%" in detail[1].text, bool(shadow and revealed))

    def test_identify_result_draws_monster_image_without_placement_numbers(self) -> None:
        record = load_fixture_records("monsters.json")[0]
        monster = BattleMockMonster.from_record(record, is_front_row=True)
        other = BattleMockMonster.from_record(record, is_front_row=True)
        definition = MonsterDefinition.from_record(record)
        window = SimpleNamespace(
            content_x=48,
            content_y=8,
            texts=tuple(WindowText("", 0, index * 3) for index in range(11)),
            draw=Mock(),
        )
        image = object()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.IDENTIFY_RESULT
        mock.identify_detail_window = window
        mock.identify_target_index = 1
        mock.monsters = (other, monster)
        mock.monster_slot_indexes = (0, 1)
        mock.monster_definitions_by_key = {monster.key: definition}
        mock.monster_images = {monster.key: image}
        mock._draw_monster_name_number = Mock()

        with patch("scenes.battle.pyxel.blt") as blt:
            mock._draw_identify_result()

        window.draw.assert_called_once_with()
        mock._draw_monster_name_number.assert_not_called()
        blt.assert_called_once_with(
            window.content_x + IDENTIFY_DETAIL_SMALL_IMAGE_X,
            window.content_y + IDENTIFY_DETAIL_IMAGE_Y,
            image,
            0,
            0,
            definition.width,
            definition.height,
            1,
        )

        mock.timeline = (monster, other)
        mock.timeline_animation_phase = None
        mock._draw_small_text_with_edge = Mock()
        with patch("scenes.battle.pyxel.blt"), patch("scenes.battle.pyxel.rect"):
            mock._draw_timeline()
        mock._draw_small_text_with_edge.assert_not_called()

    def test_identified_monster_keeps_showing_current_hp_below_image(self) -> None:
        monster = _damage_test_monster(hp=25)
        monster.state.hp = 17
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.identified_monster_indexes = {0}
        mock._draw_small_text_with_edge = Mock()

        mock._draw_identified_monster_hp(0, monster, 4, 56)

        baseline_y = 56 + monster.height + IDENTIFIED_MONSTER_HP_OFFSET_Y
        self.assertEqual(
            mock._draw_small_text_with_edge.call_args_list,
            [
                call(
                    4 + IDENTIFIED_MONSTER_HP_LABEL_OFFSET_X,
                    baseline_y,
                    "HP",
                    DEFAULT_TEXT_COLOR,
                ),
                call(
                    4 + IDENTIFIED_MONSTER_HP_VALUE_OFFSET_X,
                    baseline_y,
                    "17",
                    DEFAULT_TEXT_COLOR,
                ),
            ],
        )

        mock._draw_small_text_with_edge.reset_mock()
        mock._draw_identified_monster_hp(0, replace(monster, boss_type=1), 4, 56)
        mock._draw_small_text_with_edge.assert_not_called()

    def test_identified_monster_hp_draws_over_the_lower_monster_image(self) -> None:
        upper = replace(_damage_test_monster(hp=25), height=48)
        lower = _damage_test_monster(1)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.COMMAND
        mock.monsters = (upper, lower)
        mock.monster_positions = ((4, 56), (4, 106))
        mock.blinking_monster_index = None
        mock.identified_monster_indexes = {0}
        draw = Mock()
        mock._draw_monster_image = draw.sprite
        mock._draw_small_text_with_edge = draw.hp_text

        mock._draw_monsters()

        self.assertEqual(
            draw.mock_calls,
            [
                call.sprite(upper, 4, 56, flip_x=False),
                call.sprite(lower, 4, 106, flip_x=False),
                call.hp_text(12, 106, "HP", DEFAULT_TEXT_COLOR),
                call.hp_text(24, 106, "25", DEFAULT_TEXT_COLOR),
            ],
        )

    def test_identify_result_closes_on_confirm_and_returns_the_actor(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.identify_detail_window = Mock()
        mock.identify_target_index = 2
        mock.identify_effect_elapsed_frame = IDENTIFY_EFFECT_FRAME_COUNT
        mock._begin_action_return = Mock()

        mock._update_identify_result(
            InputState(confirm=InputButton(triggered=True, held=True))
        )

        self.assertIsNone(mock.identify_detail_window)
        self.assertIsNone(mock.identify_target_index)
        self.assertEqual(mock.identify_effect_elapsed_frame, 0)
        mock._begin_action_return.assert_called_once_with(complete_turn=True)

    def test_hide_starts_da2_motion_and_marks_member_hidden(self) -> None:
        member = SimpleNamespace(has_skill=Mock(return_value=True))
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (member,)
        mock.active_party_index = 0
        mock.hidden_party_indexes = set()
        mock.hide_presentation_elapsed_frame = 99
        mock.command_cursor = Mock(active=True)
        mock.command_window = Mock()
        mock._refresh_party_text_colors = Mock()

        with patch("scenes.battle.play_se") as play_se:
            self.assertTrue(mock._begin_hide())

        self.assertEqual(mock.hidden_party_indexes, {0})
        self.assertEqual(mock.hide_presentation_elapsed_frame, 0)
        self.assertIs(mock.phase, BattleMockPhase.HIDE_PRESENTATION)
        self.assertIs(mock.selected_command, BattleCommand.HIDE)
        self.assertFalse(mock.command_cursor.active)
        mock.command_window.close_immediately.assert_called_once_with()
        play_se.assert_called_once()

    def test_hide_finishes_after_da2_timing_and_advances_turn(self) -> None:
        visual = SimpleNamespace(display_name=Mock(return_value="シルファ"))
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.active_party_index = 0
        mock.party_visuals = (visual,)
        mock.hide_presentation_elapsed_frame = HIDE_PRESENTATION_FRAME_COUNT - 1
        mock.texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
        mock.localizer = Localizer(Language.JAPANESE)
        mock._show_battle_popup = Mock()
        mock._reveal_hidden_party_if_all_unavailable = Mock()
        mock._complete_current_turn = Mock()

        mock._update_hide_presentation()

        mock._show_battle_popup.assert_called_once()
        self.assertEqual(
            mock._show_battle_popup.call_args.args[0],
            "かくれる",
        )
        mock._reveal_hidden_party_if_all_unavailable.assert_called_once_with()
        mock._complete_current_turn.assert_called_once_with()

    def test_all_hidden_living_members_are_forcibly_revealed(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.hidden_party_indexes = {0, 1}
        mock.party = tuple(
            SimpleNamespace(paralyzed=False, sleeping=0, confused=0)
            for _index in range(2)
        )
        mock._active_party_indexes = Mock(return_value=(0, 1))

        self.assertTrue(mock._reveal_hidden_party_if_all_unavailable())

        self.assertEqual(mock.hidden_party_indexes, set())

    def test_hidden_member_reappears_when_only_visible_member_cannot_act(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.hidden_party_indexes = {0}
        mock.party = (
            SimpleNamespace(paralyzed=False, sleeping=0, confused=0),
            SimpleNamespace(paralyzed=True, sleeping=0, confused=0),
        )
        mock._active_party_indexes = Mock(return_value=(0, 1))

        self.assertTrue(mock._reveal_hidden_party_if_all_unavailable())

        self.assertEqual(mock.hidden_party_indexes, set())

    def test_hidden_member_sprite_is_not_drawn(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.COMMAND
        mock.active_party_index = None
        mock.party_visuals = (SimpleNamespace(),)
        mock.escaped_party_indexes = set()
        mock.hidden_party_indexes = {0}

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_party()

        blt.assert_not_called()

    def test_hidden_survivor_runs_in_from_screen_right_for_victory(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party_visuals = (
            SimpleNamespace(
                member=SimpleNamespace(
                    formation_row=FormationRow.FRONT,
                    is_dead=False,
                ),
                battle_sprite=0,
            ),
            SimpleNamespace(
                member=SimpleNamespace(
                    formation_row=FormationRow.BACK,
                    is_dead=False,
                ),
                battle_sprite=1,
            ),
        )
        mock.escaped_party_indexes = {1}
        mock.hidden_party_indexes = {0, 1}

        mock._begin_hidden_party_victory_return()

        self.assertEqual(mock.hidden_party_indexes, set())
        self.assertEqual(mock.victory_returning_party_indexes, {0})
        self.assertEqual(mock.victory_return_frame, 0)

        mock.phase = BattleMockPhase.VICTORY_SUMMARY
        self.assertEqual(
            mock._party_draw_position(0),
            (VICTORY_RETURN_START_X, PARTY_SPRITE_Y[0]),
        )
        self.assertTrue(mock._update_hidden_party_victory_return())
        self.assertEqual(
            mock._party_draw_position(0),
            (VICTORY_RETURN_START_X - VICTORY_RETURN_SPEED, PARTY_SPRITE_Y[0]),
        )
        self.assertTrue(mock._update_hidden_party_victory_return())
        self.assertEqual(
            mock._party_sprite_source_x(0),
            FORMATION_SPRITE_STEP_X,
        )

        while mock._update_hidden_party_victory_return():
            pass

        self.assertEqual(mock.victory_returning_party_indexes, set())
        self.assertEqual(
            mock._party_draw_position(0),
            (mock._party_sprite_x(0), PARTY_SPRITE_Y[0]),
        )

    def test_hidden_members_are_excluded_from_monster_targets(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.hidden_party_indexes = {1}
        mock._active_party_indexes = Mock(return_value=(0, 1, 2))
        mock._party_member_is_front_row = Mock(return_value=True)
        actor = SimpleNamespace(is_front_row=True, special_actions=())

        self.assertEqual(mock._monster_attack_target_indexes(actor), (0, 2))
        self.assertEqual(mock._monster_charge_target_indexes(), (0, 2))

    def test_hidden_front_member_does_not_block_visible_rear_promotion(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.hidden_party_indexes = {0}
        mock._active_party_indexes = Mock(return_value=(0, 1))
        mock._party_member_is_front_row = Mock(
            side_effect=lambda index: index == 0
        )
        mock._party_sprite_x = Mock(side_effect=lambda index: 156 + index * 16)
        mock.temporary_front_party_indexes = set()
        mock.command_cursor = Mock()
        mock.command_window = Mock()
        mock._refresh_party_text_colors = Mock()

        self.assertTrue(
            mock._begin_front_promotion_if_needed(
                FormationAnimationCompletion.START_TIMELINE
            )
        )

        self.assertEqual(mock.formation_actor_indexes, (0, 1))
        self.assertEqual(mock.temporary_front_party_indexes, {0, 1})

    def test_ally_actions_skip_hidden_members_except_the_caster(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.active_party_index = 0
        mock.hidden_party_indexes = {0, 1}
        mock._active_party_indexes = Mock(return_value=(0, 1, 2))
        mock.party = tuple(
            SimpleNamespace(protection_level=0) for _index in range(3)
        )

        single = SimpleNamespace(to_all=False, action=None)
        all_targets = SimpleNamespace(to_all=True, action=None)

        self.assertEqual(
            mock._selectable_party_indexes_for_spell(single),
            (0, 2),
        )
        self.assertEqual(
            mock._selectable_party_indexes_for_spell(all_targets),
            (2,),
        )

    def test_fade_and_teleport_can_target_only_their_living_caster(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.active_party_index = 1
        mock.escaped_party_indexes = set()
        mock._party_member_is_dead = Mock(return_value=False)
        spells = load_mock_spells()

        for spell_key in ("FADE", "TELEPORT"):
            with self.subTest(spell_key=spell_key):
                self.assertEqual(
                    mock._selectable_party_indexes_for_spell(spells[spell_key]),
                    (1,),
                )

        mock._party_member_is_dead.return_value = True
        for spell_key in ("FADE", "TELEPORT"):
            with self.subTest(spell_key=spell_key):
                self.assertEqual(
                    mock._selectable_party_indexes_for_spell(spells[spell_key]),
                    (),
                )

    def test_teleport_action_presentation_uses_fade_escape(self) -> None:
        spell = load_mock_spells()["TELEPORT"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
        )
        mock.monsters = ()
        mock.active_party_index = 0
        mock.action_targets_enemy = False
        mock.action_targets_all = True
        mock.selectable_party_target_indexes = (0,)
        mock.selectable_target_indexes = ()
        mock.selected_party_target_index = None
        mock.selected_target_index = None
        mock.spell_effects = {}
        mock.target_cursor = Mock(active=True)
        mock.party_target_cursor = Mock(active=False)
        mock.all_target_cursors = ()
        mock.affinity_popups = []
        mock._refresh_monster_name_colors = Mock()

        self.assertTrue(mock._begin_action_presentation(spell))

        assert mock.action_presentation is not None
        self.assertTrue(mock.action_presentation.fade_escape)
        self.assertIs(mock.phase, BattleMockPhase.ACTION_PRESENTATION)

    def test_item_command_opens_item_selection_instead_of_completing_turn(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.COMMAND
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            confirm=InputButton(triggered=True, held=True)
        )
        mock.command_cursor = Mock(selected_key=BattleCommand.ITEM)
        mock.command_window = Mock(is_closed=False, is_open=True)
        mock._begin_item_selection = Mock(return_value=True)
        mock._complete_current_turn = Mock()

        mock.update()

        mock._begin_item_selection.assert_called_once_with()
        mock._complete_current_turn.assert_not_called()
        mock.command_window.update.assert_called_once_with(None)

    def test_item_candidates_use_equipment_then_owned_consumables(self) -> None:
        items = load_mock_items()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            items,
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
            internal_level=MAX_INTERNAL_LEVEL,
        )
        member = mock.party[0]
        member.equipment = member.equipment.replaced(
            {EquipmentSlot.ARM: items["TELEPORT RING"]}
        )
        mock.active_party_index = 0
        from systems import InventorySystem

        mock.inventory_system = InventorySystem.with_one_each(items)
        mock.spells = load_mock_spells()

        candidates = mock._active_member_item_candidates()

        self.assertEqual(
            tuple(candidate.item.key for candidate in candidates[:7]),
            (
                "DAGGER",
                "TELEPORT RING",
                "POTION",
                "REMEDY",
                "MANA DROP",
                "PANACEA",
                "DIVINE TEAR",
            ),
        )
        self.assertTrue(candidates[0].is_equipped)
        self.assertTrue(candidates[1].is_equipped)
        self.assertTrue(all(not candidate.is_equipped for candidate in candidates[2:]))
        candidate_keys = {candidate.item.key for candidate in candidates}
        self.assertEqual(
            tuple(
                candidate.item.key
                for candidate in candidates
                if candidate.item.subtype == "BOOK"
            ),
            (
                "BOOK of DUNES",
                "BOOK of SPARK",
                "BOOK of FIRE",
                "BOOK of SLEEP",
                "BOOK of WRING",
                "BOOK of DOOM",
            ),
        )
        self.assertIn("MAGNIFIER", candidate_keys)
        self.assertNotIn("FRUIT of STR", candidate_keys)
        self.assertNotIn("FRUIT of AGI", candidate_keys)
        self.assertNotIn("FRUIT of MAG", candidate_keys)
        self.assertNotIn("EAN SI MEAT", candidate_keys)
        self.assertNotIn("ELVEN'S ARCANUM", candidate_keys)
        self.assertNotIn("NECTOR", candidate_keys)

        mock.inventory_system.remove("BOOK of SLEEP")
        self.assertNotIn(
            "BOOK of SLEEP",
            {candidate.item.key for candidate in mock._active_member_item_candidates()},
        )

    def test_books_target_enemies_and_apply_effects_only_after_confirmation(self) -> None:
        items = load_mock_items()
        from systems import InventorySystem

        for item_key in ("BOOK of SLEEP", "BOOK of SPARK"):
            with self.subTest(item=item_key):
                mock = BattleScreenMock.__new__(BattleScreenMock)
                mock.party = load_mock_party(items, load_mock_skills())
                mock.party[0].mp = 0
                mock.active_party_index = 0
                mock.spells = load_mock_spells()
                mock.inventory_system = InventorySystem(items, {item_key: 2})
                mock._consumed_items = Counter()
                mock.item_candidates = mock._active_member_item_candidates()
                mock.selected_item_index = next(
                    index
                    for index, candidate in enumerate(mock.item_candidates)
                    if candidate.item.key == item_key
                )
                mock.monsters = (_damage_test_monster(0), _damage_test_monster(1))
                mock.target_window = Window(0, 0, 64, 60, transparent=True)
                mock.target_cursor = WindowCursor(
                    mock.target_window,
                    (CursorTarget(0, 0, key=0), CursorTarget(16, 0, key=1)),
                )
                mock.item_window = Mock()
                mock.item_guide_window = Mock()
                mock._close_spell_windows = Mock()
                mock._refresh_monster_name_colors = Mock()
                mock._refresh_item_options = Mock()
                mock._monster_base_position = Mock(return_value=(0, 0))
                mock._monster_draw_x = Mock(return_value=0)
                mock.progression = Mock()

                self.assertTrue(mock._use_selected_item())
                self.assertIs(mock.phase, BattleMockPhase.ACTION_TARGET)
                self.assertTrue(mock.action_targets_enemy)
                self.assertTrue(mock.action_targets_all)
                self.assertEqual(mock.selectable_target_indexes, (0, 1))
                self.assertEqual(mock.inventory_system.quantity(item_key), 2)
                self.assertIsNone(mock.pending_spell)

                mock._cancel_action_target_selection()
                self.assertIs(mock.phase, BattleMockPhase.ITEM)
                self.assertEqual(mock.inventory_system.quantity(item_key), 2)
                self.assertTrue(
                    all(monster.state.hp == 10_000 for monster in mock.monsters)
                )
                self.assertTrue(
                    all(monster.state.sleeping == 0 for monster in mock.monsters)
                )

                self.assertTrue(mock._use_selected_item())
                with (
                    patch("scenes.battle.random.random", return_value=0.5),
                    patch("scenes.battle.random.randint", return_value=2),
                ):
                    self.assertTrue(mock._confirm_action_target_selection())

                self.assertIs(mock.phase, BattleMockPhase.ACTION_PRESENTATION)
                self.assertEqual(mock.inventory_system.quantity(item_key), 1)
                self.assertEqual(mock.party[0].mp, 0)
                mock.progression.record_spell_use.assert_not_called()
                assert mock.action_presentation is not None
                mock._apply_action_results(mock.action_presentation)
                if item_key == "BOOK of SLEEP":
                    self.assertTrue(
                        all(monster.state.sleeping == 2 for monster in mock.monsters)
                    )
                else:
                    self.assertTrue(
                        all(monster.state.hp < 10_000 for monster in mock.monsters)
                    )

    def test_item_list_uses_its_own_wider_window_with_three_candidates(self) -> None:
        items = load_mock_items()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.spells = load_mock_spells()
        mock.item_candidates = tuple(
            BattleItemCandidate(items[key])
            for key in ("POTION", "REMEDY", "MANA DROP", "PANACEA")
        )
        mock.selected_item_index = 0
        mock.item_scroll_offset = 0
        from systems import InventorySystem

        mock.inventory_system = InventorySystem.with_one_each(items)
        mock.localizer = Localizer(Language.JAPANESE)
        from resources import FontResources

        mock.fonts = FontResources()
        mock.settings = Settings()
        mock.item_window = Mock()
        mock.item_window.set_cursor.return_value = Mock()
        mock._refresh_item_guide = Mock()

        mock._refresh_item_options()

        self.assertEqual(ITEM_WINDOW_GRID, (33, 0, 31, 13))
        self.assertEqual(mock.item_window.add_text.call_count, 6)
        self.assertTrue(mock.item_window.vertical_navigation)
        targets = mock.item_window.set_cursor.call_args.args[0]
        self.assertEqual(len(targets), 3)
        self.assertEqual(tuple(target.key for target in targets), (0, 1, 2))
        mock._refresh_item_guide.assert_called_once_with()

    def test_item_guide_stays_open_while_item_selection_is_active(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.ITEM
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState()
        mock.item_guide_window = Mock()
        mock._update_item_selection = Mock()

        mock.update()

        mock.item_guide_window.close_immediately.assert_not_called()
        mock._update_item_selection.assert_called_once_with(
            mock.input_reader.poll.return_value
        )

    def test_item_guide_opens_immediately_in_its_own_window(self) -> None:
        items = load_mock_items()
        for language in Language:
            for item_key in ("POTION", "BOOK of SPARK", "WAND of FIRE"):
                with self.subTest(language=language, item=item_key):
                    mock = BattleScreenMock.__new__(BattleScreenMock)
                    mock.item_candidates = (BattleItemCandidate(items[item_key]),)
                    mock.selected_item_index = 0
                    mock.spells = load_mock_spells()
                    mock.localizer = Localizer(language)
                    mock.texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
                    mock.item_guide_window = Mock()
                    mock.command_guide_window = Mock()

                    mock._refresh_item_guide()

                    self.assertEqual(ITEM_GUIDE_WINDOW_GRID, (0, 0, 34, 13))
                    mock.item_guide_window.open_immediately.assert_called_once_with()
                    lines = mock.spells[items[item_key].use_spell_key].localized_description(mock.localizer)
                    self.assertEqual(
                        mock.item_guide_window.add_text.call_args_list,
                        [call(line, COMMAND_GUIDE_TEXT_X,
                              COMMAND_GUIDE_FIRST_Y + index * COMMAND_GUIDE_LINE_SPACING)
                         for index, line in enumerate(lines)],
                    )
                    mock.command_guide_window.open_immediately.assert_not_called()

    def test_spell_candidates_are_learned_battle_spells_only(self) -> None:
        items = load_mock_items()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            items,
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.active_party_index = 0
        mock.spells = load_mock_spells()
        mock.save_data = SaveData()

        candidates = mock._active_member_spell_candidates()

        self.assertTrue(candidates)
        self.assertTrue(all(spell.on_battle for spell in candidates))
        self.assertTrue(
            all(spell.is_learned_by(mock.party[0]) for spell in candidates)
        )
        self.assertTrue(all(spell.type != "item" for spell in candidates))

    def test_fade_remains_navigable_when_casting_is_blocked(self) -> None:
        items = load_mock_items()
        skills = load_mock_skills()
        spells = load_mock_spells()
        fade = spells["FADE"]
        localizer = Localizer(Language.JAPANESE)
        texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
        for is_boss, knockout, enabled in (
            (True, False, False),
            (False, True, False),
            (False, False, True),
        ):
            with self.subTest(is_boss=is_boss, knockout=knockout):
                mock = BattleScreenMock.__new__(BattleScreenMock)
                mock.party = load_mock_party(
                    items, skills, character_keys=("Fiora",),
                    internal_level=MAX_INTERNAL_LEVEL,
                )
                member = mock.party[0]
                before_mp = member.mp
                self.assertGreaterEqual(before_mp, fade.mp)
                mock.active_party_index = 0
                mock.save_data = SaveData()
                mock.monsters = (SimpleNamespace(is_boss=is_boss),)
                mock.knockout_battle = knockout
                mock.spells = spells
                mock.localizer = localizer
                mock.texts = texts
                mock.last_spell_key_by_party_index = {0: "ARMOR BREAK"}
                mock.command_cursor = Mock()
                mock.command_window = Mock()
                mock._hide_command_guide = Mock()
                mock.spell_window = Window(*SPELL_WINDOW_GRID)
                mock.spell_guide_window = Window(*SPELL_GUIDE_WINDOW_GRID)
                mock.spell_mp_window = Window(*SPELL_MP_WINDOW_GRID)
                mock._begin_action_target_selection = Mock(return_value=True)
                mock.on_invalid_action = Mock()

                self.assertTrue(mock._begin_spell_selection())
                self.assertEqual(mock.selected_spell.key, "ARMOR BREAK")
                mock._update_spell_selection(InputState(navigation=Direction.DOWN))

                self.assertIs(mock.selected_spell, fade)
                self.assertTrue(mock.spell_cursor.selected_target.selectable)
                fade_text = next(
                    text for text in mock.spell_window.texts
                    if text.text == fade.localized_display_name(localizer)
                )
                self.assertEqual(
                    fade_text.color, DEFAULT_TEXT_COLOR if enabled else DISABLED_COLOR
                )
                self.assertEqual(
                    [text.text for text in mock.spell_guide_window.texts[:2]],
                    list(fade.localized_description(localizer)[:2]),
                )

                mock._update_spell_selection(
                    InputState(confirm=InputButton(triggered=True, held=True))
                )

                self.assertEqual(member.mp, before_mp)
                if enabled:
                    mock.on_invalid_action.assert_not_called()
                    mock._begin_action_target_selection.assert_called_once_with(fade)
                    self.assertEqual(mock.last_spell_key_by_party_index, {0: "FADE"})
                else:
                    self.assertIs(mock.phase, BattleMockPhase.SPELL)
                    self.assertIs(mock.selected_spell, fade)
                    mock.on_invalid_action.assert_called_once_with()
                    mock._begin_action_target_selection.assert_not_called()
                    self.assertEqual(
                        mock.last_spell_key_by_party_index, {0: "ARMOR BREAK"}
                    )

    def test_spell_list_uses_the_item_window_width_for_one_school(self) -> None:
        items = load_mock_items()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            items,
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.active_party_index = 0
        mock.spell_candidates = tuple(
            load_mock_spells()[key] for key in ("FIRE1", "HEALING1", "POISON1")
        )
        mock.localizer = Localizer(Language.JAPANESE)
        mock.spell_window = Mock()
        mock.spell_window.set_cursor.return_value = Mock()
        mock.spell_cursor = None
        mock.spell_scroll_offset = 0
        mock.spell_type = mock.spell_candidates[0].type
        mock._refresh_spell_guide = Mock()

        mock._refresh_spell_options(preferred_key="FIRE1")

        self.assertEqual(SPELL_WINDOW_GRID, (36, 0, 28, 16))
        self.assertEqual(mock.spell_window.add_text.call_count, 1)
        targets = mock.spell_window.set_cursor.call_args.args[0]
        self.assertEqual(
            [(target.x, target.y, target.key) for target in targets],
            [(2, 2, "FIRE1")],
        )
        mock.spell_window.set_cursor.return_value.select_key.assert_called_once_with(
            "FIRE1"
        )

    def test_spell_school_navigation_requires_multiple_schools(self) -> None:
        items = load_mock_items()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            items,
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.active_party_index = 0
        spells = load_mock_spells()
        mock.spell_candidates = tuple(
            spells[key]
            for key in (
                "FIRE1",
                "SLOW",
                "SPARK",
                "FREEZE1",
                "HEALING1",
                "PROTECTION",
                "CURE",
                "SILENCE",
                "POISON1",
                "SLEEP",
                "ARMOR BREAK",
                "FADE",
            )
        )
        mock.spell_scroll_offset = 0
        mock.spell_cursor = None
        mock.spell_type = spells["FIRE1"].type
        mock.localizer = Localizer(Language.JAPANESE)
        mock.spell_window = Window(*SPELL_WINDOW_GRID)
        mock._refresh_spell_guide = Mock()

        mock._refresh_spell_options()
        self.assertTrue(mock.spell_window.horizontal_navigation)
        self.assertTrue(mock._move_spell(Direction.RIGHT))

        self.assertIs(mock.spell_type, spells["HEALING1"].type)
        self.assertEqual(
            [target.key for target in mock.spell_cursor.targets],
            ["HEALING1", "CURE", "PROTECTION", "SILENCE"],
        )
        self.assertTrue(mock._move_spell(Direction.LEFT))
        self.assertIs(mock.spell_type, spells["FIRE1"].type)

        mock.spell_candidates = (spells["FIRE1"], spells["SLOW"])
        mock._refresh_spell_options(preferred_key="FIRE1")

        self.assertFalse(mock.spell_window.horizontal_navigation)
        self.assertFalse(mock._move_spell(Direction.LEFT))
        self.assertFalse(mock._move_spell(Direction.RIGHT))
        self.assertTrue(mock._move_spell(Direction.DOWN))
        self.assertEqual(mock.selected_spell.key, "SLOW")

    def test_unaffordable_spells_remain_navigable_and_alert_on_confirm(self) -> None:
        items = load_mock_items()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            items,
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.party[0].mp = 1
        mock.active_party_index = 0
        spells = load_mock_spells()
        mock.spell_candidates = tuple(
            spells[key] for key in ("FIRE1", "SLOW", "HEALING1", "CURE")
        )
        mock.spell_type = spells["FIRE1"].type
        mock.spell_scroll_offset = 0
        mock.spell_cursor = None
        mock.spell_window = Window(*SPELL_WINDOW_GRID)
        mock.localizer = Localizer(Language.JAPANESE)
        mock.phase = BattleMockPhase.SPELL
        mock._refresh_spell_guide = Mock()
        mock._begin_action_target_selection = Mock()
        mock.on_invalid_action = Mock()

        mock._refresh_spell_options()

        self.assertTrue(mock.spell_window.horizontal_navigation)
        self.assertEqual(mock.selected_spell.key, "FIRE1")
        self.assertTrue(all(target.selectable for target in mock.spell_cursor.targets))
        self.assertTrue(mock._move_spell(Direction.DOWN))
        self.assertEqual(mock.selected_spell.key, "SLOW")
        self.assertTrue(mock._move_spell(Direction.RIGHT))
        self.assertEqual(mock.selected_spell.key, "CURE")

        self.assertFalse(mock._use_selected_spell())
        self.assertEqual(mock.party[0].mp, 1)
        self.assertIs(mock.phase, BattleMockPhase.SPELL)
        mock.on_invalid_action.assert_called_once_with()
        mock._begin_action_target_selection.assert_not_called()

    def test_spell_mp_window_overlays_the_guide_bottom_right(self) -> None:
        items = load_mock_items()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            items,
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.active_party_index = 0
        mock.spell_candidates = (load_mock_spells()["FIRE1"],)
        mock.spell_cursor = Mock(selected_key="FIRE1")
        mock.localizer = Localizer(Language.JAPANESE)
        mock.texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
        mock.spell_guide_window = Mock()
        mock.spell_mp_window = Mock()

        mock._refresh_spell_guide()

        self.assertEqual(SPELL_GUIDE_WINDOW_GRID, (0, 0, 36, 16))
        self.assertEqual(SPELL_MP_WINDOW_GRID, (20, 9, 16, 7))
        mock.spell_guide_window.open_immediately.assert_called_once_with()
        mock.spell_mp_window.open_immediately.assert_called_once_with()
        self.assertEqual(mock.spell_guide_window.add_text.call_count, 3)
        self.assertEqual(mock.spell_guide_window.add_text.call_args_list[2].args[2], 11)
        self.assertEqual(
            mock.spell_mp_window.add_text.call_args.args[0],
            ascii_to_fullwidth(f"ＭＰ {mock.party[0].mp:3d}"),
        )

    def test_spell_mp_window_uses_spaces_instead_of_leading_zeroes(self) -> None:
        items = load_mock_items()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            items,
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.party[0].mp = 12
        mock.active_party_index = 0
        mock.spell_candidates = (load_mock_spells()["FIRE1"],)
        mock.spell_cursor = Mock(selected_key="FIRE1")
        mock.localizer = Localizer(Language.JAPANESE)
        mock.texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
        mock.spell_guide_window = Mock()
        mock.spell_mp_window = Mock()

        mock._refresh_spell_guide()

        self.assertEqual(
            mock.spell_mp_window.add_text.call_args.args[0],
            "ＭＰ　　１２",
        )

    def test_using_a_spell_starts_target_selection_without_spending_mp(self) -> None:
        items = load_mock_items()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            items,
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.active_party_index = 0
        spell = load_mock_spells()["FIRE1"]
        mock.spell_candidates = (spell,)
        mock.spell_cursor = Mock(selected_key=spell.key)
        mock.last_spell_key_by_party_index = {}
        mock._begin_action_target_selection = Mock(return_value=True)
        before_mp = mock.party[0].mp

        self.assertTrue(mock._use_selected_spell())
        self.assertEqual(mock.party[0].mp, before_mp)
        self.assertEqual(mock.last_spell_key_by_party_index, {0: spell.key})
        mock._begin_action_target_selection.assert_called_once_with(spell)

    def test_using_a_breaking_consumable_starts_target_selection_before_removal(self) -> None:
        items = load_mock_items()
        potion = items["POTION"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.item_candidates = (BattleItemCandidate(potion),)
        mock.selected_item_index = 0
        mock.active_party_index = 0
        mock.spells = load_mock_spells()
        from systems import InventorySystem

        mock.inventory_system = InventorySystem.with_one_each(items)
        mock.last_item_selection_by_party_index = {}
        mock._begin_action_target_selection = Mock(return_value=True)

        self.assertTrue(mock._use_selected_item())
        self.assertEqual(mock.inventory_system.quantity(potion), 1)
        self.assertEqual(
            mock.last_item_selection_by_party_index,
            {0: (potion.key, None)},
        )
        mock._begin_action_target_selection.assert_called_once_with(
            mock.spells[potion.use_spell_key],
            item_candidate=mock.item_candidates[0],
        )

    def test_spell_mp_is_spent_only_after_target_confirmation(self) -> None:
        items = load_mock_items()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            items,
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.active_party_index = 0
        mock.pending_item_candidate = None
        mock.pending_spell = load_mock_spells()["FIRE1"]
        mock._begin_action_presentation = Mock(return_value=True)
        mock._complete_current_turn = Mock()
        before_mp = mock.party[0].mp

        self.assertTrue(mock._confirm_action_target_selection())
        self.assertEqual(mock.party[0].mp, before_mp - mock.pending_spell.mp)
        mock._begin_action_presentation.assert_called_once_with(
            mock.pending_spell,
        )
        mock._complete_current_turn.assert_not_called()

    def test_spell_and_item_delay_reaches_timeline_with_current_school_level(self) -> None:
        items = load_mock_items()
        spells = load_mock_spells()
        mystic = ProficiencyKind.MYSTIC
        nether = ProficiencyKind.NETHER
        two_mastered = (mystic, nether)
        cases = (
            ("FIRE1", None, mystic, 1, False, (), 16),
            ("FIRE1", None, mystic, 9, False, (), 8),
            ("FIRE1", None, mystic, 1, True, (), 8),
            ("FIRE1", None, mystic, 9, True, (), 0),
            ("FIRE1", None, mystic, 9, True, two_mastered, -2),
            ("SLOW", None, mystic, 1, False, (), 16),
            ("PROTECTION", None, ProficiencyKind.SACRED, 5, False, (), 12),
            ("SLEEP", None, nether, 3, False, (mystic,), 13),
            ("FIRE1", "FLAME RING", mystic, 1, False, (), 16),
            ("FIRE1", "FLAME RING", mystic, 9, True, two_mastered, -2),
            ("FIRE2", "WAND of FIRE", mystic, 1, True, (nether,), 7),
            ("POTION", "POTION", mystic, 9, True, two_mastered, 0),
            ("FIRE1", "POTION", mystic, 9, True, two_mastered, 0),
            ("POTION", "FLAME RING", mystic, 9, True, two_mastered, 0),
        )
        for key, item_key, school, level, reduced, mastered, delay in cases:
            with self.subTest(spell=key, item=item_key, level=level, reduced=reduced, mastered=mastered):
                mock = BattleScreenMock.__new__(BattleScreenMock)
                member = load_mock_party(items, load_mock_skills())[0]
                member.awaken()
                proficiency = member.proficiency(school)
                proficiency.level = level
                proficiency.progress = 98 if level == 9 else 0
                for kind in mastered:
                    proficiency = member.proficiency(kind)
                    proficiency.level, proficiency.progress = 9, 99
                member.mp = 100
                member.equipment = member.equipment.replaced(
                    {slot: None for slot in EquipmentSlot}
                )
                if reduced:
                    member.equipment = member.equipment.replaced(
                        {EquipmentSlot.RIGHT: items["WAND of FIRE"]}
                    )
                    if level == 9:
                        member.equipment = member.equipment.replaced(
                            {EquipmentSlot.LEFT: items["WAND of FIRE"]}
                        )
                mock.party = (member,)
                mock.active_party_index = 0
                mock.selected_party_target_index = 0
                mock.selectable_party_target_indexes = (0,)
                member.hp -= 1
                mock.spells = spells
                mock.pending_spell = spells[key] if item_key is None else None
                mock.pending_item_candidate = None
                if item_key is not None:
                    item = replace(items[item_key], use_spell_key=key)
                    if item_key == "WAND of FIRE":
                        # Capture the equipment benefit before the used gear breaks.
                        item = replace(item, breaks_on_use=True)
                        member.equipment = member.equipment.replaced(
                            {EquipmentSlot.RIGHT: item}
                        )
                        mock._broken_equipment = {}
                        mock.pending_item_candidate = BattleItemCandidate(
                            item, EquipmentSlot.RIGHT
                        )
                    else:
                        mock.pending_item_candidate = BattleItemCandidate(item)
                        mock._commit_item_use = Mock(return_value=True)
                mock._show_item_use_message = Mock()
                mock._show_spell_cast_message = Mock()
                mock._record_action_target_information = Mock()
                mock._begin_action_presentation = Mock(return_value=True)
                self.assertTrue(mock._confirm_action_target_selection())
                self.assertEqual(mock.action_gauge_adjustment, -delay)

                actor = SimpleNamespace(agility=10, effective_agility=7)
                other = SimpleNamespace(agility=5)
                mock._timeline_order = TimelineOrder(
                    (TimelineEntry(actor, 10, 64), TimelineEntry(other, 5, 40))
                )
                mock.command_cursor = SimpleNamespace(active=True)
                mock.command_window = Mock()
                mock._refresh_party_text_colors = Mock()
                mock._start_timeline_animation()
                self.assertEqual(mock.timeline_advance.after.entries[1].gauge, 7 - delay)
                self.assertEqual(mock.action_gauge_adjustment, 0)

    def test_unconfirmed_spell_does_not_set_delay(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (SimpleNamespace(mp=0, silenced=0),)
        mock.active_party_index = 0
        mock.pending_item_candidate = None
        mock.pending_spell = load_mock_spells()["FIRE1"]
        mock.action_gauge_adjustment = 0
        self.assertFalse(mock._confirm_action_target_selection())
        self.assertEqual(mock.action_gauge_adjustment, 0)

    def test_registered_spell_effect_plays_before_the_turn_completes(self) -> None:
        items = load_mock_items()
        spell = load_mock_spells()["FIRE1"]
        definition = SpellEffectDefinition.from_record(
            spell.key,
            {
                "kind": "target_sprite",
                "image_id": "effects/spells32",
                "row": 0,
                "frame_count": 2,
                "frames_per_pattern": 2,
                "offset": {"ally": [-5, -6], "enemy": [3, 4]},
                "flash_color": 10,
                "se_id": "spell_fire1",
            },
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            items,
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.active_party_index = 0
        mock.pending_item_candidate = None
        mock.pending_spell = spell
        mock.spell_effects = {spell.key: definition}
        colors = list(range(62))
        palette_shifter = PaletteShifter(colors, Mock())
        base_variant = tuple(colors)
        palette_shifter.define_variant(DIMMED_PALETTE, base_variant)
        palette_shifter.define_variant(MONOCHROME_PALETTE, base_variant)
        mock.palette_shifter = palette_shifter
        mock._sync_unselectable_target_palette()
        images = ImageResources.__new__(ImageResources)
        mock.spell_effect_renderer = SpellEffectRenderer(
            images,
            palette_shifter,
            pyxel_api=Mock(),
        )
        mock.phase = BattleMockPhase.ACTION_TARGET
        mock.action_targets_enemy = True
        mock.action_targets_all = False
        mock.selectable_target_indexes = (0,)
        mock.selected_target_index = 0
        mock.selectable_party_target_indexes = ()
        mock.selected_party_target_index = None
        mock.monsters = (_damage_test_monster(),)
        mock.target_cursor = SimpleNamespace(active=True)
        mock.party_target_cursor = None
        mock.all_target_cursors = ()
        mock._refresh_monster_name_colors = Mock()
        mock._complete_current_turn = Mock()
        mock.spell_damage_popups = []
        mock.affinity_popups = []
        before_mp = mock.party[0].mp

        with patch("scenes.battle.play_se") as play_se:
            self.assertTrue(mock._confirm_action_target_selection())

        self.assertEqual(mock.party[0].mp, before_mp - spell.mp)
        self.assertIs(mock.phase, BattleMockPhase.ACTION_PRESENTATION)
        mock._complete_current_turn.assert_not_called()
        assert mock.action_presentation is not None
        target_effect = mock.action_presentation.spell_effects[0]
        self.assertEqual((target_effect.target_side, target_effect.target_index), ("enemy", 0))
        self.assertEqual(
            target_effect.player.center,
            (
                39,
                MONSTER_POSITIONS[0][1] + mock.monsters[0].height // 2 + 4,
            ),
        )
        self.assertNotIn(
            UNSELECTABLE_TARGET_PALETTE,
            palette_shifter._variants,
        )
        self.assertIn(SPELL_EFFECT_FLASH_PALETTE, palette_shifter._variants)
        self.assertEqual(len(colors), 248)
        play_se.assert_called_once()

        for _frame in range(definition.total_frames - 1):
            mock._update_action_presentation()
        mock._complete_current_turn.assert_not_called()
        mock._update_action_presentation()
        mock._complete_current_turn.assert_not_called()
        for _frame in range(SPELL_POST_EFFECT_WAIT_FRAME_COUNT - 1):
            mock._update_action_presentation()
            mock._complete_current_turn.assert_not_called()
        mock._update_action_presentation()
        mock._complete_current_turn.assert_called_once_with()
        self.assertNotIn(SPELL_EFFECT_FLASH_PALETTE, palette_shifter._variants)
        self.assertNotIn(
            UNSELECTABLE_TARGET_PALETTE,
            palette_shifter._variants,
        )
        self.assertEqual(len(colors), 186)

    def test_heal_applies_at_da2_overlap_and_popup_does_not_delay_return(self) -> None:
        items = load_mock_items()
        spell = load_mock_spells()["HEALING1"]
        definition = SpellEffectDefinition.from_record(
            spell.key,
            {
                "kind": "target_sprite",
                "image_id": "effects/spells32",
                "row": 0,
                "frame_count": 5,
                "frames_per_pattern": 4,
                "offset": {"ally": [0, -4], "enemy": [0, -4]},
                "flash_color": 5,
                "se_id": "spell_healing1",
            },
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            items,
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.party_visuals = tuple(
            SimpleNamespace(member=member) for member in mock.party
        )
        mock.party[0].hp = 1
        mock.active_party_index = 1
        mock.action_party_index = 1
        mock.action_offset_x = ACTION_MOVE_DISTANCE
        mock.action_returning = False
        mock.action_return_jump = False
        mock.phase = BattleMockPhase.ACTION_TARGET
        mock.action_targets_enemy = False
        mock.action_targets_all = False
        mock.selectable_party_target_indexes = (0, 1)
        mock.selected_party_target_index = 0
        mock.spell_effects = {spell.key: definition}
        mock.spell_effect_renderer = Mock()
        mock.palette_shifter = Mock()
        mock.target_cursor = SimpleNamespace(active=False)
        mock.party_target_cursor = SimpleNamespace(active=True)
        mock.all_target_cursors = ()
        mock.healing_popups = []
        mock._refresh_monster_name_colors = Mock()
        mock._refresh_party_hp_text = Mock()
        mock._begin_action_return = Mock()

        with (
            patch("scenes.battle.random.random", return_value=0.5),
            patch("scenes.battle.play_se"),
        ):
            self.assertTrue(mock._begin_action_presentation(spell))

        expected_ability = member_spell_ability(
            magic=mock.party[1].adjusted_abilities.magic,
            internal_level=mock.party[1].internal_level,
        )
        expected_amount = int(spell.intensity * expected_ability / 10 + 1)
        result_frame = definition.total_frames - SPELL_RESULT_OVERLAP_FRAME_COUNT
        for _frame in range(result_frame - 1):
            mock._update_action_presentation()
        self.assertEqual(mock.party[0].hp, 1)

        mock._update_action_presentation()

        self.assertEqual(
            mock.party[0].hp,
            min(mock.party[0].max_hp, 1 + expected_amount),
        )
        self.assertEqual(mock.healing_popups[0].amount, expected_amount)
        mock._refresh_party_hp_text.assert_called_once_with(0)

        for _frame in range(SPELL_RESULT_OVERLAP_FRAME_COUNT - 1):
            mock._update_action_presentation()
        mock._begin_action_return.assert_not_called()
        mock._update_action_presentation()

        mock._begin_action_return.assert_called_once_with(complete_turn=True)
        self.assertEqual(len(mock.healing_popups), 1)

    def test_item_heal_uses_da2_fixed_ability_of_twenty(self) -> None:
        items = load_mock_items()
        spell = replace(load_mock_spells()["POTION"], intensity=40)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            items,
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
        )
        mock.party_visuals = tuple(
            SimpleNamespace(member=member) for member in mock.party
        )
        mock.party[0].hp = 1
        mock.active_party_index = 1
        mock.action_party_index = 1
        mock.action_offset_x = ACTION_MOVE_DISTANCE
        mock.action_returning = False
        mock.action_return_jump = False
        mock.phase = BattleMockPhase.ACTION_TARGET

        with patch("scenes.battle.random.random", return_value=0.5):
            result = mock._resolve_healing_results(spell, (0,))[0]

        self.assertEqual(result.amount, 81)

    def test_mana_drop_restores_mp_with_da2_roll_and_actual_popup(self) -> None:
        items = load_mock_items()
        spell = load_mock_spells()["MANA DROP"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            items,
            load_mock_skills(),
            character_keys=("Fiora", "Cerion"),
        )
        target = mock.party[1]
        target.mp = target.max_mp - 1
        before_hp = target.hp
        mock.active_party_index = 0
        mock.action_targets_enemy = False
        mock.action_targets_all = False
        mock.selected_party_target_index = 1
        mock.party_status_shows_mp = True
        mock.spell_effects = {}
        mock._party_draw_position = Mock(return_value=(100, 80))
        mock.target_cursor = Mock(active=False)
        mock.party_target_cursor = Mock(active=True)
        mock.all_target_cursors = ()
        mock._refresh_monster_name_colors = Mock()
        mock._refresh_party_hp_text = Mock()
        mock.healing_popups = []

        with patch("scenes.battle.random.random", return_value=0.5):
            self.assertTrue(mock._begin_action_presentation(spell))

        presentation = mock.action_presentation
        self.assertEqual(presentation.mana_results[0].amount, 25)
        self.assertEqual(target.mp, target.max_mp - 1)
        mock._apply_action_results(presentation)

        self.assertEqual(target.mp, target.max_mp)
        self.assertEqual(target.hp, before_hp)
        self.assertEqual(mock.healing_popups[0].amount, 1)
        mock._refresh_party_hp_text.assert_called_once_with(1)
        mock._apply_action_results(presentation)
        self.assertEqual(len(mock.healing_popups), 1)

    def test_pray_uses_self_effect_or_miss_then_returns_in_manual_and_auto(self) -> None:
        from auto_battle_model import AutoAction

        definitions = load_spell_effects(FIXTURE_DIR / "effects" / "spells.json")
        for auto in (False, True):
            for succeeded in (False, True):
                with self.subTest(auto=auto, succeeded=succeeded):
                    actor, ally = load_mock_party(
                        load_mock_items(), load_mock_skills(),
                        character_keys=("Milia", "Cerion"),
                    )
                    actor.mp = actor.max_mp - 1
                    actor.apply_silence(2)
                    ally.mp = 0
                    scene = BattleScreenMock.__new__(BattleScreenMock)
                    scene.party = (actor, ally)
                    scene.active_party_index = 0
                    scene.hidden_party_indexes = {0}
                    scene.phase = BattleMockPhase.COMMAND
                    scene.command_cursor = Mock(selected_key=BattleCommand.PRAY)
                    scene.command_window = Mock(is_closed=False, is_open=True)
                    scene.input_reader = Mock()
                    scene.input_reader.poll.return_value = InputState(
                        confirm=InputButton(triggered=True)
                    )
                    scene.auto_battle_active = auto
                    scene.action_offset_x = 0
                    scene.action_presentation = None
                    scene.party_status_shows_mp = False
                    scene.spell_effects = definitions
                    scene.texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
                    scene.localizer = Localizer(Language.JAPANESE)
                    scene.spell_effect_renderer = Mock()
                    scene.progression = Mock()
                    scene._party_draw_position = Mock(return_value=(100, 80))
                    scene._refresh_party_hp_text = Mock()
                    scene._release_palette_variant = Mock()
                    scene._sync_unselectable_target_palette = Mock()

                    if auto:
                        scene._execute_auto_action(AutoAction(BattleCommand.PRAY, (0,)))
                    else:
                        scene.update()
                    self.assertIs(scene.phase, BattleMockPhase.ACTION_PRESENTATION)
                    self.assertFalse(scene.party_status_shows_mp)
                    self.assertTrue(scene.action_uses_cast_pose)
                    self.assertEqual(scene.hidden_party_indexes, set())
                    scene._update_action_presentation()
                    self.assertIsNone(scene.action_presentation)
                    scene.action_offset_x = ACTION_MOVE_DISTANCE

                    with (
                        patch("scenes.battle.random.randrange", return_value=0 if succeeded else 9999) as roll,
                        patch("scenes.battle.random.random", return_value=0.5),
                        patch("scenes.battle.play_se") as play_se,
                    ):
                        scene._update_action_presentation()
                        presentation = scene.action_presentation
                        if succeeded:
                            effect, = presentation.spell_effects
                            self.assertEqual(effect.target_index, 0)
                            definition = effect.player.definition
                            self.assertIs(definition, definitions["MANA DROP"])
                            self.assertEqual(actor.mp, actor.max_mp - 1)
                            frames = definition.total_frames
                        else:
                            self.assertEqual(presentation.spell_effects, ())
                            frames = MISSED_ACTION_RETURN_WAIT_FRAME_COUNT
                        for _ in range(frames - 1):
                            scene._update_action_presentation()
                        self.assertIs(scene.phase, BattleMockPhase.ACTION_PRESENTATION)
                        scene._update_action_presentation()

                    self.assertIs(scene.phase, BattleMockPhase.ACTION_RETURN)
                    self.assertFalse(scene.party_status_shows_mp)
                    roll.assert_called_once_with(10_000)
                    self.assertEqual(ally.mp, 0)
                    scene._refresh_party_hp_text.assert_not_called()
                    scene.progression.record_spell_use.assert_not_called()
                    if succeeded:
                        self.assertEqual(actor.mp, actor.max_mp)
                        self.assertEqual(scene.healing_popups[0].amount, 25)
                    else:
                        play_se.assert_not_called()
                        self.assertEqual(actor.mp, actor.max_mp - 1)
                        self.assertTrue(scene.spell_damage_popups[0].is_miss)

    def test_unregistered_heal_effect_still_recovers_then_returns(self) -> None:
        items = load_mock_items()
        spell = load_mock_spells()["HEALING2"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            items,
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
        )
        mock.party_visuals = tuple(
            SimpleNamespace(member=member) for member in mock.party
        )
        target = mock.party[0]
        target.hp = 1
        mock.active_party_index = 1
        mock.action_party_index = 1
        mock.action_offset_x = ACTION_MOVE_DISTANCE
        mock.action_returning = False
        mock.action_return_jump = False
        mock.phase = BattleMockPhase.ACTION_TARGET
        mock.action_targets_enemy = False
        mock.action_targets_all = False
        mock.selectable_party_target_indexes = (0, 1)
        mock.selected_party_target_index = 0
        mock.spell_effects = {}
        mock.target_cursor = SimpleNamespace(active=False)
        mock.party_target_cursor = SimpleNamespace(active=True)
        mock.all_target_cursors = ()
        mock.healing_popups = []
        mock._refresh_monster_name_colors = Mock()
        mock._refresh_party_hp_text = Mock()
        mock._begin_action_return = Mock()

        with patch("scenes.battle.random.random", return_value=0.5):
            self.assertTrue(mock._begin_action_presentation(spell))
        mock._update_action_presentation()

        self.assertGreater(target.hp, 1)
        mock._begin_action_return.assert_called_once_with(complete_turn=True)
        self.assertEqual(len(mock.healing_popups), 1)

    def test_zero_intensity_heal_restores_hp_and_cures_all_ailments(self) -> None:
        items = load_mock_items()
        spell = load_mock_spells()["PANACEA"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            items,
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
        )
        target = mock.party[0]
        target.hp = 1
        target.poisoned = True
        target.paralyzed = True
        target.sleeping = 2
        target.confused = 2
        mock.party_visuals = tuple(
            SimpleNamespace(member=member) for member in mock.party
        )
        mock.active_party_index = 1
        mock.action_party_index = 1
        mock.action_offset_x = ACTION_MOVE_DISTANCE
        mock.action_returning = False
        mock.action_return_jump = False
        mock.phase = BattleMockPhase.ACTION_TARGET
        mock.healing_popups = []
        mock._refresh_party_hp_text = Mock()

        result = mock._resolve_healing_results(spell, (0,))
        presentation = BattleActionPresentation((), healing_results=result)
        mock._apply_action_results(presentation)

        self.assertEqual(target.hp, target.max_hp)
        self.assertFalse(target.poisoned)
        self.assertFalse(target.paralyzed)
        self.assertEqual(target.sleeping, 0)
        self.assertEqual(target.confused, 0)

    def test_heal_popup_uses_sprite_row_eight_pixels_below_damage(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.healing_popups = [BattleHealingPopup(100, 80, 12)]

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_healing_popups()

        self.assertEqual(HEALING_NUMBER_SPRITE_Y, DAMAGE_NUMBER_SPRITE_Y + 8)
        self.assertEqual(
            blt.call_args_list,
            [
                call(92, 78, 0, DAMAGE_NUMBER_SPRITE_X + 8, 8, 8, 8, 1),
                call(100, 78, 0, DAMAGE_NUMBER_SPRITE_X + 16, 8, 8, 8, 1),
            ],
        )

    def test_fire_damage_uses_member_modifier_and_triple_weakness(self) -> None:
        spell = load_mock_spells()["FIRE1"]
        definition = SpellEffectDefinition.from_record(
            spell.key,
            {
                "kind": "target_sprite",
                "image_id": "effects/spells32",
                "row": 0,
                "frame_count": 2,
                "frames_per_pattern": 2,
                "offset": {"ally": [0, 0], "enemy": [0, 0]},
                "flash_color": None,
                "se_id": None,
            },
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.active_party_index = 0
        mock.action_party_index = 0
        mock.phase = BattleMockPhase.ACTION_TARGET
        mock.action_targets_enemy = True
        mock.action_targets_all = False
        mock.selectable_target_indexes = (0,)
        mock.selected_target_index = 0
        mock.monsters = (
            _damage_test_monster(
                weaknesses=frozenset((ResistanceType.FIRE,)),
            ),
        )
        mock.spell_effects = {spell.key: definition}
        mock.spell_effect_renderer = Mock()
        mock.palette_shifter = Mock()
        mock.target_cursor = SimpleNamespace(active=True)
        mock.party_target_cursor = None
        mock.all_target_cursors = ()
        mock.spell_damage_popups = []
        mock.affinity_popups = []
        mock._refresh_monster_name_colors = Mock()
        mock._begin_action_return = Mock()

        with patch("scenes.battle.random.random", return_value=0.0):
            self.assertTrue(mock._begin_action_presentation(spell))

        actor = mock.party[0]
        modifier = member_spell_modifier(
            magic=actor.adjusted_abilities.magic,
            spell_level=actor.proficiency(ProficiencyKind.MYSTIC).level,
            internal_level=actor.internal_level,
        )
        expected_damage = int(spell.intensity * modifier * 0.20 * 3) * 505 // 1000
        result_frame = definition.total_frames - SPELL_RESULT_OVERLAP_FRAME_COUNT
        updates_until_result = max(1, result_frame)
        for _frame in range(updates_until_result):
            mock._update_action_presentation()

        self.assertEqual(mock.monsters[0].state.hp, 10_000 - expected_damage)
        self.assertEqual(mock.spell_damage_popups[0].damage, expected_damage)
        self.assertEqual(
            (mock.spell_damage_popups[0].x, mock.spell_damage_popups[0].y),
            (36, MONSTER_POSITIONS[0][1] + mock.monsters[0].height - 8),
        )
        self.assertEqual(
            (
                mock.affinity_popups[0].affinity,
                mock.affinity_popups[0].x,
                mock.affinity_popups[0].y,
            ),
            (SpellAffinity.WEAK, 24, MONSTER_POSITIONS[0][1] + 20),
        )

        for _frame in range(definition.total_frames - updates_until_result):
            mock._update_action_presentation()

        mock._begin_action_return.assert_not_called()
        for _frame in range(SPELL_POST_EFFECT_WAIT_FRAME_COUNT):
            mock._update_action_presentation()

        mock._begin_action_return.assert_called_once_with(complete_turn=True)
        self.assertEqual(len(mock.spell_damage_popups), 1)
        self.assertEqual(len(mock.affinity_popups), 1)

    def test_sleep_uses_authored_rate_and_applies_da2_duration(self) -> None:
        spell = load_mock_spells()["SLEEP"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.active_party_index = 0
        mock.phase = BattleMockPhase.ACTION_TARGET
        mock.action_targets_enemy = True
        mock.action_targets_all = False
        mock.selectable_target_indexes = (0,)
        mock.selected_target_index = 0
        mock.monsters = (_damage_test_monster(),)
        mock.spell_effects = {}
        mock.target_cursor = SimpleNamespace(active=True)
        mock.party_target_cursor = None
        mock.all_target_cursors = ()
        mock.spell_damage_popups = []
        mock.affinity_popups = []
        mock._refresh_monster_name_colors = Mock()

        with patch(
            "scenes.battle.random.randint",
            side_effect=(0, SLEEP_MAX_TURNS),
        ) as randint:
            self.assertTrue(mock._begin_action_presentation(spell))

        assert mock.action_presentation is not None
        result = mock.action_presentation.sleep_results[0]
        self.assertTrue(result.success)
        self.assertEqual(result.turns, SLEEP_MAX_TURNS)
        self.assertEqual(spell.rate, 6)
        self.assertEqual(
            randint.call_args_list,
            [call(0, 19), call(SLEEP_MIN_TURNS, SLEEP_MAX_TURNS)],
        )

        mock._apply_action_results(mock.action_presentation)

        self.assertEqual(mock.monsters[0].state.sleeping, SLEEP_MAX_TURNS)
        self.assertEqual(mock.spell_damage_popups, [])

    def test_confuse_uses_authored_rate_and_replaces_sleep(self) -> None:
        spell = load_mock_spells()["CONFUSION"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.active_party_index = 0
        mock.phase = BattleMockPhase.ACTION_TARGET
        mock.action_targets_enemy = True
        mock.action_targets_all = False
        mock.selectable_target_indexes = (0,)
        mock.selected_target_index = 0
        mock.monsters = (_damage_test_monster(),)
        mock.monsters[0].state.apply_sleep(2)
        mock.spell_effects = {}
        mock.target_cursor = SimpleNamespace(active=True)
        mock.party_target_cursor = None
        mock.all_target_cursors = ()
        mock.spell_damage_popups = []
        mock.affinity_popups = []
        mock._refresh_monster_name_colors = Mock()

        with patch(
            "scenes.battle.random.randint",
            side_effect=(0, CONFUSE_MAX_TURNS),
        ) as randint:
            self.assertTrue(mock._begin_action_presentation(spell))

        assert mock.action_presentation is not None
        result = mock.action_presentation.confuse_results[0]
        self.assertTrue(result.success)
        self.assertEqual(result.turns, CONFUSE_MAX_TURNS)
        self.assertEqual(spell.rate, 12)
        self.assertEqual(
            randint.call_args_list,
            [call(0, 19), call(CONFUSE_MIN_TURNS, CONFUSE_MAX_TURNS)],
        )

        mock._apply_action_results(mock.action_presentation)

        self.assertEqual(mock.monsters[0].state.confused, CONFUSE_MAX_TURNS)
        self.assertEqual(mock.monsters[0].state.sleeping, 0)
        self.assertEqual(mock.spell_damage_popups, [])

    def test_slow_uses_authored_rate_and_applies_zero_speed_formula(self) -> None:
        spell = replace(load_mock_spells()["SLOW"], intensity=16)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.active_party_index = 0
        mock.phase = BattleMockPhase.ACTION_TARGET
        mock.action_targets_enemy = True
        mock.action_targets_all = False
        mock.selectable_target_indexes = (0,)
        mock.selected_target_index = 0
        mock.monsters = (_damage_test_monster(),)
        mock.monsters[0].agility = 20
        other = _damage_test_monster(1)
        mock.monsters = (*mock.monsters, other)
        caster = BattleMockCharacter(mock.party[0], 0, 0, 0)
        mock._timeline_order = TimelineOrder((
            TimelineEntry(caster, caster.agility, 64),
            TimelineEntry(mock.monsters[0], 20, 60),
            TimelineEntry(other, other.agility, 56),
        ))
        mock.timeline = mock._timeline_order.actors
        mock.spell_effects = {}
        mock.target_cursor = SimpleNamespace(active=True)
        mock.party_target_cursor = None
        mock.all_target_cursors = ()
        mock.spell_damage_popups = []
        mock.affinity_popups = []
        mock._refresh_monster_name_colors = Mock()

        with patch("scenes.battle.random.randint", return_value=0) as randint:
            self.assertTrue(mock._begin_action_presentation(spell))

        assert mock.action_presentation is not None
        result = mock.action_presentation.slow_results[0]
        self.assertTrue(result.success)
        self.assertEqual(spell.rate, 16)
        mock._apply_action_results(mock.action_presentation)

        self.assertEqual(mock.monsters[0].state.speed_modifier, -1)
        self.assertEqual(mock.monsters[0].effective_agility, 12)
        self.assertEqual(mock.timeline, (caster, other, mock.monsters[0]))
        self.assertEqual(tuple(entry.gauge for entry in mock._timeline_order.entries), (64, 56, 44))
        mock._apply_action_results(mock.action_presentation)
        self.assertEqual(mock._timeline_order.entries[-1].gauge, 44)
        self.assertEqual(mock.spell_damage_popups, [])
        randint.assert_called_once_with(0, 19)

    def test_haste_cancels_slow_then_raises_party_speed_by_one_stage(self) -> None:
        spell = load_mock_spells()["HASTE"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
        )
        target = mock.party[0]
        target.speed_modifier = -1
        visual = BattleMockCharacter(target, 0, 0, 0)
        order = TimelineOrder((TimelineEntry(visual, visual.agility, 32),))
        mock._timeline_order = order
        mock.timeline = order.actors

        for stage in (0, 1, 2):
            results = mock._resolve_haste_results(spell, (0,))
            mock._apply_action_results(BattleActionPresentation((), haste_results=results))
            self.assertEqual(target.speed_modifier, stage)
            self.assertEqual(target.effective_agility, target.adjusted_abilities.agility + stage * 8)
            self.assertIs(mock._timeline_order, order)

    def test_cure_removes_its_four_ailments_but_not_stun(self) -> None:
        spell = load_mock_spells()["CURE"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
        )
        target = mock.party[0]
        target.poisoned = True
        target.paralyzed = True
        target.sleeping = 2
        target.confused = 2
        target.stunned = True

        results = mock._resolve_cure_results(spell, (0,))
        mock._apply_action_results(BattleActionPresentation((), cure_results=results))

        self.assertFalse(target.poisoned)
        self.assertFalse(target.paralyzed)
        self.assertEqual(target.sleeping, 0)
        self.assertEqual(target.confused, 0)
        self.assertTrue(target.stunned)

    def test_revive_cursor_visits_living_and_dead_members_still_in_battle(self) -> None:
        spell = load_mock_spells()["REVIVE1"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=("Fiora", "Cerion", "Alvan"),
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.party[1].hp = 0
        mock.party[2].hp = 0
        mock.escaped_party_indexes = {2}

        self.assertEqual(
            mock._selectable_party_indexes_for_spell(spell),
            (0, 1),
        )

    def test_revive_restores_hp_and_reinserts_member_into_timeline(self) -> None:
        party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=("Fiora", "Cerion"),
            internal_level=MAX_INTERNAL_LEVEL,
        )
        target = party[1]
        target.hp = 0
        target.stunned = True
        visuals = tuple(
            BattleMockCharacter(member, index * 16, 0, index)
            for index, member in enumerate(party)
        )
        order = TimelineOrder(
            (TimelineEntry(visuals[0], visuals[0].agility, 64.0),)
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = party
        mock.party_visuals = visuals
        mock._timeline_order = order
        mock.timeline = order.actors
        mock.monsters = ()
        mock._refresh_party_hp_text = Mock()
        result = BattleReviveResult(1, 25)

        mock._apply_action_results(
            BattleActionPresentation((), revive_results=(result,))
        )

        self.assertEqual(target.hp, max(1, target.max_hp // 4))
        self.assertFalse(target.stunned)
        self.assertEqual(mock.timeline, (visuals[0], visuals[1]))
        self.assertEqual(
            mock._timeline_order.entries[1].gauge,
            min(float(visuals[1].agility), 64.0),
        )
        mock._refresh_party_hp_text.assert_called_once_with(1)

    def test_silence_uses_authored_rate_and_duration_for_target_resistance(self) -> None:
        spell = load_mock_spells()["SILENCE"]
        monster = _damage_test_monster()
        monster.spell_keys = ("SLEEP",)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.active_party_index = 0
        mock.phase = BattleMockPhase.ACTION_TARGET
        mock.monsters = (monster,)
        mock.spell_damage_popups = []

        self.assertEqual(spell.rate, 12)
        for resistances, bounds in (((), (4, 5)), ((ResistanceType.DEATH,), (3, 4))):
            with self.subTest(resistances=resistances):
                monster.resistances = frozenset(resistances)
                monster.state.silenced = 0
                with patch("scenes.battle.random.randint", side_effect=(0, bounds[1])) as randint:
                    results = mock._resolve_silence_results(spell, (0,))
                mock._apply_action_results(BattleActionPresentation((), silence_results=results))
                self.assertEqual(monster.state.silenced, bounds[1])
                self.assertEqual(randint.call_args_list, [call(0, 19), call(*bounds)])

    def test_cure_and_haste_cursors_include_members_without_effect(self) -> None:
        spells = load_mock_spells()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
        )
        mock.party[0].speed_modifier = 2
        mock.party[1].poisoned = True
        silent = _damage_test_monster(0)
        silent.spell_keys = ("SLEEP",)
        silent.state.silenced = 2
        caster = _damage_test_monster(1)
        caster.spell_keys = ("SLEEP",)
        mock.monsters = (silent, caster, _damage_test_monster(2))

        self.assertEqual(
            mock._selectable_party_indexes_for_spell(spells["HASTE"]), (0, 1)
        )
        self.assertEqual(
            mock._selectable_party_indexes_for_spell(spells["CURE"]), (0, 1)
        )
        self.assertEqual(
            mock._selectable_enemy_indexes_for_spell(spells["SILENCE"]),
            (0, 1, 2),
        )

    def test_silence_can_target_non_spellcaster_but_always_misses(self) -> None:
        spell = load_mock_spells()["SILENCE"]
        monster = _damage_test_monster()
        self.assertFalse(monster.spell_keys)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.active_party_index = 0
        mock.phase = BattleMockPhase.ACTION_TARGET
        mock.monsters = (monster,)

        self.assertEqual(
            mock._selectable_enemy_indexes_for_spell(spell),
            (0,),
        )
        with patch("scenes.battle.random.randint") as randint:
            results = mock._resolve_silence_results(spell, (0,))

        self.assertEqual(len(results), 1)
        self.assertFalse(results[0].success)
        self.assertEqual(results[0].turns, 0)
        self.assertEqual(results[0].affinity, SpellAffinity.NORMAL)
        randint.assert_not_called()

    def test_poison_attribute_uses_status_roll_after_dealing_spell_damage(self) -> None:
        spell = load_mock_spells()["POISON1"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
        )
        mock.active_party_index = 0
        mock.phase = BattleMockPhase.ACTION_TARGET
        mock.action_targets_enemy = True
        mock.action_targets_all = False
        mock.selectable_target_indexes = (0,)
        mock.selected_target_index = 0
        mock.monsters = (_damage_test_monster(hp=100),)
        mock.spell_effects = {}
        mock.target_cursor = SimpleNamespace(active=True)
        mock.party_target_cursor = None
        mock.all_target_cursors = ()
        mock.spell_damage_popups = []
        mock.affinity_popups = []
        mock._refresh_monster_name_colors = Mock()

        with (
            patch("scenes.battle.random.random", return_value=0.5),
            patch("scenes.battle.random.randint", return_value=0) as randint,
        ):
            self.assertTrue(mock._begin_action_presentation(spell))

        assert mock.action_presentation is not None
        presentation = mock.action_presentation
        self.assertGreater(presentation.damage_results[0].damage, 0)
        self.assertTrue(presentation.poison_results[0].success)
        mock._apply_action_results(presentation)

        self.assertLess(mock.monsters[0].state.hp, 100)
        self.assertTrue(mock.monsters[0].state.poisoned)
        randint.assert_called_once_with(0, 19)

    def test_poison_resistance_blocks_poison_but_not_spell_damage(self) -> None:
        spell = load_mock_spells()["POISON1"]
        monster = _damage_test_monster(
            hp=100,
            resistances=frozenset((ResistanceType.POISON,)),
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
        )
        mock.active_party_index = 0
        mock.phase = BattleMockPhase.ACTION_TARGET
        mock.monsters = (monster,)
        mock._monster_draw_x = Mock(return_value=4)

        with patch("scenes.battle.random.randint") as randint:
            poison_results = mock._resolve_poison_results(spell, (0,))
        presentation = BattleActionPresentation(
            (),
            damage_results=mock._resolve_spell_damage_results(spell, (0,)),
            poison_results=poison_results,
        )
        mock.spell_damage_popups = []

        mock._apply_action_results(presentation)

        self.assertLess(monster.state.hp, 100)
        self.assertFalse(monster.state.poisoned)
        randint.assert_not_called()

    def test_failed_slow_shows_miss_without_applying_the_modifier(self) -> None:
        spell = load_mock_spells()["SLOW"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
        )
        mock.active_party_index = 0
        mock.phase = BattleMockPhase.ACTION_TARGET
        mock.monsters = (_damage_test_monster(spell_resistance=100),)
        order = TimelineOrder((TimelineEntry(mock.monsters[0], 20, 4),))
        mock._timeline_order = order
        mock.spell_damage_popups = []
        results = ()
        with patch("scenes.battle.random.randint", return_value=19):
            results = mock._resolve_slow_results(spell, (0,))
        presentation = BattleActionPresentation((), slow_results=results)
        mock.healing_popups = []

        mock._apply_action_results(presentation)

        self.assertEqual(mock.monsters[0].state.speed_modifier, 0)
        self.assertIs(mock._timeline_order, order)
        self.assertEqual(
            [popup.is_miss for popup in mock.spell_damage_popups],
            [True],
        )

    def test_slow_targeting_includes_already_slowed_living_monsters(self) -> None:
        spell = load_mock_spells()["SLOW"]
        slowed = _damage_test_monster(0)
        slowed.state.speed_modifier = -1
        normal = _damage_test_monster(1)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        dead = _damage_test_monster(2)
        dead.state.hp = 0
        mock.monsters = (slowed, normal, dead)

        self.assertEqual(
            mock._selectable_enemy_indexes_for_spell(spell),
            (0, 1),
        )

    def test_repeated_slow_is_selectable_but_misses_without_changing_speed(self) -> None:
        spell = load_mock_spells()["SLOW"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(load_mock_items(), load_mock_skills())
        mock.active_party_index = 0
        mock.phase = BattleMockPhase.ACTION_TARGET
        mock.monsters = (_damage_test_monster(),)
        mock.monsters[0].state.speed_modifier = -1
        order = TimelineOrder((TimelineEntry(mock.monsters[0], 12, 4),))
        mock._timeline_order = order
        mock.spell_damage_popups = []
        with patch("scenes.battle.random.randint") as randint:
            results = mock._resolve_slow_results(spell, (0,))
        mock._apply_action_results(BattleActionPresentation((), slow_results=results))
        self.assertEqual(mock.monsters[0].state.speed_modifier, -1)
        self.assertIs(mock._timeline_order, order)
        self.assertEqual([popup.is_miss for popup in mock.spell_damage_popups], [True])
        randint.assert_not_called()

    def test_break_applies_da2_defense_formula_and_keeps_repeat_target(self) -> None:
        spell = load_mock_spells()["ARMOR BREAK"]
        target = _damage_test_monster(defense=20)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.active_party_index = 0
        mock.phase = BattleMockPhase.ACTION_TARGET
        mock.monsters = (target,)
        mock.spell_damage_popups = []

        with patch("scenes.battle.random.randint", return_value=0) as randint:
            results = mock._resolve_break_results(spell, (0,))
        mock._apply_action_results(
            BattleActionPresentation((), break_results=results)
        )

        self.assertEqual(spell.rate, 24)
        self.assertEqual(target.state.defense_modifier, -1)
        self.assertEqual(target.effective_defense, 5)
        self.assertEqual(mock._selectable_enemy_indexes_for_spell(spell), (0,))
        self.assertEqual(mock.spell_damage_popups, [])
        randint.assert_called_once_with(0, 19)
        with patch("scenes.battle.random.randint") as randint:
            results = mock._resolve_break_results(spell, (0,))
        mock._apply_action_results(BattleActionPresentation((), break_results=results))
        self.assertEqual(target.state.defense_modifier, -1)
        self.assertEqual([popup.is_miss for popup in mock.spell_damage_popups], [True])
        randint.assert_not_called()

    def test_break_can_target_zero_defense_monster_but_always_misses(self) -> None:
        spell = load_mock_spells()["ARMOR BREAK"]
        target = _damage_test_monster(defense=0)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
        )
        mock.active_party_index = 0
        mock.phase = BattleMockPhase.ACTION_TARGET
        mock.monsters = (target,)
        mock.spell_damage_popups = []

        self.assertEqual(mock._selectable_enemy_indexes_for_spell(spell), (0,))
        with patch("scenes.battle.random.randint") as randint:
            results = mock._resolve_break_results(spell, (0,))
        mock._apply_action_results(
            BattleActionPresentation((), break_results=results)
        )

        self.assertEqual(target.state.defense_modifier, 0)
        self.assertEqual(
            [popup.is_miss for popup in mock.spell_damage_popups],
            [True],
        )
        randint.assert_not_called()

    def test_sleep_resistance_fails_and_shows_miss_with_resist_marker(self) -> None:
        spell = load_mock_spells()["SLEEP"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.active_party_index = 0
        mock.phase = BattleMockPhase.ACTION_TARGET
        mock.action_targets_enemy = True
        mock.action_targets_all = False
        mock.selectable_target_indexes = (0,)
        mock.selected_target_index = 0
        mock.monsters = (
            _damage_test_monster(
                resistances=frozenset((ResistanceType.SLEEP,)),
            ),
        )
        mock.spell_effects = {}
        mock.target_cursor = SimpleNamespace(active=True)
        mock.party_target_cursor = None
        mock.all_target_cursors = ()
        mock.spell_damage_popups = []
        mock.affinity_popups = []
        mock._refresh_monster_name_colors = Mock()

        with patch("scenes.battle.random.randint", return_value=0) as randint:
            self.assertTrue(mock._begin_action_presentation(spell))

        assert mock.action_presentation is not None
        mock._apply_action_results(mock.action_presentation)

        self.assertEqual(mock.monsters[0].state.sleeping, 0)
        self.assertEqual(
            [popup.is_miss for popup in mock.spell_damage_popups],
            [True],
        )
        self.assertEqual(
            [popup.affinity for popup in mock.affinity_popups],
            [SpellAffinity.RESIST],
        )
        randint.assert_not_called()

    def test_all_missed_spell_targets_add_eighteen_frames_before_return(self) -> None:
        spell = load_mock_spells()["SLEEP"]
        items = load_mock_items()
        skills = load_mock_skills()
        sleep_resistance = frozenset((ResistanceType.SLEEP,))
        for auto in (False, True):
            for all_missed in (False, True):
                with self.subTest(auto=auto, all_missed=all_missed):
                    mock = BattleScreenMock.__new__(BattleScreenMock)
                    mock.party = load_mock_party(
                        items, skills, character_keys=("Fiora",)
                    )
                    mock.active_party_index = 0
                    mock.phase = BattleMockPhase.ACTION_TARGET
                    mock.auto_battle_active = auto
                    mock.action_offset_x = ACTION_MOVE_DISTANCE
                    mock.action_motion_frame = 0
                    mock._begin_action_motion(use_cast_pose=True)
                    mock.pending_spell = spell
                    mock.pending_item_candidate = None
                    mock.action_targets_enemy = True
                    mock.action_targets_all = True
                    mock.selectable_target_indexes = (0, 1)
                    mock.monsters = (
                        _damage_test_monster(0, resistances=sleep_resistance),
                        _damage_test_monster(
                            1, resistances=sleep_resistance if all_missed else frozenset()
                        ),
                    )
                    mock.target_cursor = Mock()
                    mock.party_target_cursor = None
                    mock.spell_effects = {}
                    mock._refresh_monster_name_colors = Mock()
                    mock._refresh_input_guide = Mock()
                    mock._complete_current_turn = Mock()
                    mock.input_reader = Mock()
                    mock.input_reader.poll.return_value = InputState(
                        confirm=InputButton(triggered=not auto)
                    )
                    with patch(
                        "scenes.battle.random.randint", side_effect=lambda low, high: low
                    ):
                        mock.update()
                    mock.input_reader.poll.return_value = InputState()
                    self.assertIs(mock.phase, BattleMockPhase.ACTION_PRESENTATION)

                    wait_frames = SPELL_POST_EFFECT_WAIT_FRAME_COUNT
                    if all_missed:
                        wait_frames += 18
                    mock.update()
                    self.assertEqual(
                        [popup.is_miss for popup in mock.spell_damage_popups],
                        [True, True] if all_missed else [True],
                    )
                    for _frame in range(wait_frames - 2):
                        self.assertFalse(mock.action_returning)
                        self.assertEqual(mock.action_offset_x, ACTION_MOVE_DISTANCE)
                        mock.update()
                    self.assertFalse(mock.action_returning)
                    self.assertEqual(mock.action_offset_x, ACTION_MOVE_DISTANCE)
                    mock.update()
                    self.assertIs(mock.phase, BattleMockPhase.ACTION_RETURN)
                    self.assertTrue(mock.action_returning)
                    mock._complete_current_turn.assert_not_called()
                    for _frame in range(ACTION_MOVE_DISTANCE // ACTION_MOVE_SPEED):
                        mock.update()
                    self.assertIsNone(mock.action_party_index)
                    mock._complete_current_turn.assert_called_once_with()

    def test_protection_applies_one_guaranteed_stage(self) -> None:
        spell = load_mock_spells()["PROTECTION"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
        )
        target = mock.party[1]
        results = mock._resolve_protection_results(spell, (1,))
        presentation = BattleActionPresentation((), protection_results=results)
        mock.healing_popups = []
        mock.spell_damage_popups = []

        mock._apply_action_results(presentation)

        self.assertEqual(target.protection_level, 1)
        self.assertTrue(presentation.results_applied)

    def test_buff_cursor_starts_on_and_returns_to_a_capped_member(self) -> None:
        spells = load_mock_spells()
        party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
        )
        party[0].protection_level = party[0].speed_modifier = 2
        party[1].protection_level = party[1].speed_modifier = 1
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = party
        mock.target_cursor = Mock()
        mock.party_target_window = Window(0, 0, 64, 60, transparent=True)
        mock.item_window = Mock()
        mock.item_guide_window = Mock()
        mock._close_spell_windows = Mock()
        mock._refresh_monster_name_colors = Mock()

        for key in ("HASTE", "PROTECTION"):
            with self.subTest(spell=key):
                spell = spells[key]
                self.assertTrue(mock._begin_action_target_selection(spell))
                self.assertEqual(mock.selected_party_target_index, 0)
                self.assertTrue(mock._move_party_target(Direction.DOWN))
                self.assertEqual(mock.selected_party_target_index, 1)
                self.assertTrue(mock._selected_party_target_can_receive_spell(spell))
                self.assertTrue(mock._move_party_target(Direction.UP))
                self.assertEqual(mock.selected_party_target_index, 0)

    def test_failed_sleep_popup_uses_da2_miss_sprite_and_timing(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        popup = BattleSpellDamagePopup(100, 80, 0, is_miss=True)
        mock.spell_damage_popups = [popup]

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_spell_damage_popups()
        blt.assert_not_called()

        popup.elapsed_frame = 2
        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_spell_damage_popups()

        blt.assert_called_once_with(
            100 - MISS_SPRITE_WIDTH // 2,
            80,
            0,
            MISS_SPRITE_SOURCE_X,
            DAMAGE_NUMBER_SPRITE_Y,
            MISS_SPRITE_WIDTH,
            DAMAGE_NUMBER_SPRITE_SIZE,
            1,
        )
        final_position_draw = blt.call_args
        popup.elapsed_frame = 25
        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_spell_damage_popups()
            mock._update_spell_damage_popups()
            mock._draw_spell_damage_popups()

        self.assertEqual(blt.call_args_list, [final_position_draw])
        self.assertTrue(popup.completed)
        self.assertEqual(mock.spell_damage_popups, [])

    def test_spell_damage_popup_uses_standard_damage_sprite_row(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.spell_damage_popups = [BattleSpellDamagePopup(100, 80, 12)]

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_spell_damage_popups()

        self.assertEqual(
            blt.call_args_list,
            [
                call(92, 78, 0, DAMAGE_NUMBER_SPRITE_X + 8, 0, 8, 8, 1),
                call(100, 78, 0, DAMAGE_NUMBER_SPRITE_X + 16, 0, 8, 8, 1),
            ],
        )

    def test_weak_and_resist_popups_use_the_registered_bank_zero_sprites(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.affinity_popups = [
            BattleAffinityPopup(10, 20, SpellAffinity.WEAK),
            BattleAffinityPopup(30, 40, SpellAffinity.RESIST),
        ]

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_affinity_popups()

        self.assertEqual(
            blt.call_args_list,
            [
                call(10, 20, 0, AFFINITY_ICON_SOURCE_X, WEAK_ICON_SOURCE_Y, 24, 8, 1),
                call(30, 40, 0, AFFINITY_ICON_SOURCE_X, RESIST_ICON_SOURCE_Y, 24, 8, 1),
            ],
        )

    def test_sleep_icons_use_da2_four_pattern_layout_from_bank_zero(self) -> None:
        monster = _damage_test_monster()
        monster.state.apply_sleep(2)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party_visuals = (
            SimpleNamespace(member=SimpleNamespace(sleeping=2)),
        )
        mock.monsters = (monster,)
        mock._party_draw_position = Mock(return_value=(156, 64))
        mock._monster_draw_x = Mock(return_value=4)

        with (
            patch(
                "tools.screen_mocks.battle.pyxel.frame_count",
                SLEEP_ICON_PATTERN_FRAME_COUNT,
            ),
            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
        ):
            mock._draw_sleeping_icons()

        self.assertEqual(
            blt.call_args_list,
            [
                call(
                    174,
                    72,
                    0,
                    SLEEP_ICON_SOURCE_X + SLEEP_ICON_SIZE,
                    SLEEP_ICON_SOURCE_Y,
                    SLEEP_ICON_SIZE,
                    SLEEP_ICON_SIZE,
                    1,
                ),
                call(
                    4 + MONSTER_CONDITION_ICON_OFFSET_X,
                    MONSTER_POSITIONS[0][1],
                    0,
                    SLEEP_ICON_SOURCE_X + SLEEP_ICON_SIZE,
                    SLEEP_ICON_SOURCE_Y,
                    SLEEP_ICON_SIZE,
                    SLEEP_ICON_SIZE,
                    1,
                ),
            ],
        )

    def test_confusion_icons_use_four_patterns_from_bank_zero_128_128(self) -> None:
        monster = _damage_test_monster()
        monster.state.apply_confusion(2)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party_visuals = (
            SimpleNamespace(member=SimpleNamespace(confused=2)),
        )
        mock.monsters = (monster,)
        mock._party_condition_icon_position = Mock(return_value=(168, 64))
        mock._monster_base_position = Mock(
            return_value=(MONSTER_POSITIONS[0][0], MONSTER_POSITIONS[0][1])
        )
        mock._monster_draw_x = Mock(return_value=4)

        with (
            patch(
                "tools.screen_mocks.battle.pyxel.frame_count",
                CONFUSE_ICON_PATTERN_FRAME_COUNT * 2,
            ),
            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
        ):
            mock._draw_confusion_icons()

        expected_source_x = CONFUSE_ICON_SOURCE_X + CONFUSE_ICON_SIZE * 2
        self.assertEqual(
            blt.call_args_list,
            [
                call(
                    168,
                    64,
                    0,
                    expected_source_x,
                    CONFUSE_ICON_SOURCE_Y,
                    CONFUSE_ICON_SIZE,
                    CONFUSE_ICON_SIZE,
                    1,
                ),
                call(
                    4 + MONSTER_CONDITION_ICON_OFFSET_X,
                    MONSTER_POSITIONS[0][1],
                    0,
                    expected_source_x,
                    CONFUSE_ICON_SOURCE_Y,
                    CONFUSE_ICON_SIZE,
                    CONFUSE_ICON_SIZE,
                    1,
                ),
            ],
        )

    def test_protection_icon_animates_in_party_grid_at_stage_speed(self) -> None:
        member = SimpleNamespace(protection_level=2)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party_visuals = (SimpleNamespace(member=member),)
        mock._party_draw_position = Mock(return_value=(156, 64))

        with (
            patch(
                "tools.screen_mocks.battle.pyxel.frame_count",
                PROTECTION_ICON_PATTERN_FRAME_COUNTS[1],
            ),
            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
        ):
            mock._draw_speed_modifier_icons()

        blt.assert_called_once_with(
            174,
            72,
            0,
            PROTECTION_ICON_SOURCE_X + PROTECTION_ICON_SIZE,
            PROTECTION_ICON_SOURCE_Y,
            PROTECTION_ICON_SIZE,
            PROTECTION_ICON_SIZE,
            1,
        )

    def test_monster_protection_and_speed_icons_share_upper_row(self) -> None:
        for defense in (1, 2):
            for speed in (-1, 0, 1, 2):
                with self.subTest(defense=defense, speed=speed):
                    monster = _damage_test_monster()
                    monster.state.defense_modifier = defense
                    monster.state.speed_modifier = speed
                    mock = BattleScreenMock.__new__(BattleScreenMock)
                    mock.monsters = (monster,)
                    mock._monster_draw_x = Mock(return_value=4)
                    frame = PROTECTION_ICON_PATTERN_FRAME_COUNTS[defense - 1]
                    with (
                        patch("tools.screen_mocks.battle.pyxel.frame_count", frame),
                        patch("tools.screen_mocks.battle.pyxel.blt") as blt,
                    ):
                        mock._draw_speed_modifier_icons()
                    x = 4 + MONSTER_CONDITION_ICON_OFFSET_X
                    y = MONSTER_POSITIONS[0][1]
                    expected = [call(x, y, 0, 72, 128, 8, 8, 1)]
                    if speed:
                        interval = (
                            SLOW_ICON_PATTERN_FRAME_COUNT
                            if speed < 0
                            else HASTE_ICON_PATTERN_FRAME_COUNTS[speed - 1]
                        )
                        expected.append(call(
                            x + 8, y, 0,
                            SPEED_ICON_SOURCE_X + (frame // interval % 4) * 8,
                            SPEED_ICON_NEGATIVE_SOURCE_Y
                            if speed < 0 else SPEED_ICON_POSITIVE_SOURCE_Y,
                            8, 8, 1,
                        ))
                    self.assertEqual(blt.call_args_list, expected)
                    monster.state.hp = 0
                    with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
                        mock._draw_speed_modifier_icons()
                    blt.assert_not_called()

    def test_slow_icon_uses_da2_bank_zero_animation_at_monster_top(self) -> None:
        self.assertEqual((SPEED_ICON_SOURCE_X, SPEED_ICON_NEGATIVE_SOURCE_Y), (96, 136))
        self.assertEqual(SPEED_ICON_TRANSPARENT_INDEX, 1)

        monster = _damage_test_monster()
        monster.state.speed_modifier = -1
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (monster,)
        mock._monster_draw_x = Mock(return_value=4)

        with (
            patch(
                "tools.screen_mocks.battle.pyxel.frame_count",
                SLOW_ICON_PATTERN_FRAME_COUNT,
            ),
            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
        ):
            mock._draw_speed_modifier_icons()

        blt.assert_called_once_with(
            4 + MONSTER_CONDITION_ICON_OFFSET_X,
            MONSTER_POSITIONS[0][1],
            0,
            SPEED_ICON_SOURCE_X + SPEED_ICON_SIZE,
            SPEED_ICON_NEGATIVE_SOURCE_Y,
            SPEED_ICON_SIZE,
            SPEED_ICON_SIZE,
            SPEED_ICON_TRANSPARENT_INDEX,
        )

    def test_monster_buff_icons_hide_during_charge_and_escape_then_return(self) -> None:
        for motion in ("charge", "escape"):
            with self.subTest(motion=motion):
                monster = _damage_test_monster()
                monster.state.speed_modifier = -1
                monster.state.defense_modifier = 1
                mock = BattleScreenMock.__new__(BattleScreenMock)
                mock.monsters = (monster,)
                mock.phase = BattleMockPhase.MONSTER_ACTION
                if motion == "charge":
                    mock.monster_charge_presentation = SimpleNamespace(
                        actor_index=0, position=lambda: (80, 34),
                    )
                else:
                    mock.monster_escape_actor_index = 0
                    mock.monster_escape_animation_frame = 20
                with (
                    patch("tools.screen_mocks.battle.pyxel.frame_count", 0),
                    patch("tools.screen_mocks.battle.pyxel.blt") as blt,
                ):
                    mock._draw_speed_modifier_icons()
                    blt.assert_not_called()
                    mock.phase = BattleMockPhase.COMMAND
                    mock._draw_speed_modifier_icons()
                    self.assertEqual(blt.call_count, 2)

    def test_break_icon_uses_da2_negative_defense_animation_at_monster_top(
        self,
    ) -> None:
        self.assertEqual(
            (PROTECTION_ICON_SOURCE_X, DEFENSE_DOWN_ICON_SOURCE_Y),
            (64, 136),
        )
        monster = _damage_test_monster(defense=20)
        monster.state.defense_modifier = -1
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party_visuals = ()
        mock.monsters = (monster,)
        mock._monster_draw_x = Mock(return_value=4)

        with (
            patch(
                "tools.screen_mocks.battle.pyxel.frame_count",
                DEFENSE_DOWN_ICON_PATTERN_FRAME_COUNT,
            ),
            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
        ):
            mock._draw_speed_modifier_icons()

        blt.assert_called_once_with(
            4 + MONSTER_CONDITION_ICON_OFFSET_X,
            MONSTER_POSITIONS[0][1],
            0,
            PROTECTION_ICON_SOURCE_X + PROTECTION_ICON_SIZE,
            DEFENSE_DOWN_ICON_SOURCE_Y,
            PROTECTION_ICON_SIZE,
            PROTECTION_ICON_SIZE,
            1,
        )

    def test_haste_icon_uses_positive_animation_beside_party_member(self) -> None:
        member = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=(BATTLE_MOCK_PARTY_CHARACTER_KEYS[0],),
        )[0]
        member.speed_modifier = 1
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party_visuals = (SimpleNamespace(member=member),)
        mock.monsters = ()
        mock._party_draw_position = Mock(return_value=(188, PARTY_SPRITE_Y[0]))

        with (
            patch(
                "tools.screen_mocks.battle.pyxel.frame_count",
                HASTE_ICON_PATTERN_FRAME_COUNTS[0],
            ),
            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
        ):
            mock._draw_speed_modifier_icons()

        blt.assert_called_once_with(
            206,
            PARTY_SPRITE_Y[0] + 8,
            0,
            SPEED_ICON_SOURCE_X + SPEED_ICON_SIZE,
            SPEED_ICON_POSITIVE_SOURCE_Y,
            SPEED_ICON_SIZE,
            SPEED_ICON_SIZE,
            SPEED_ICON_TRANSPARENT_INDEX,
        )

    def test_poison_icon_uses_bank_zero_32_16_beside_monster(self) -> None:
        monster = _damage_test_monster()
        monster.state.poisoned = True
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (monster,)
        mock._monster_draw_x = Mock(return_value=4)

        with (
            patch(
                "tools.screen_mocks.battle.pyxel.frame_count",
                POISON_ICON_PATTERN_FRAME_COUNT,
            ),
            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
            patch("tools.screen_mocks.battle.pyxel.dither") as dither,
        ):
            mock._draw_poison_icons()

        blt.assert_called_once_with(
            4 + MONSTER_CONDITION_ICON_OFFSET_X,
            MONSTER_POSITIONS[0][1],
            0,
            POISON_ICON_SOURCE_X,
            POISON_ICON_SOURCE_Y,
            POISON_ICON_SIZE,
            POISON_ICON_SIZE,
            1,
        )
        self.assertEqual(dither.call_args_list, [call(0.5), call(1.0)])

    def test_eight_party_condition_icons_fill_four_columns_on_the_right(self) -> None:
        member = SimpleNamespace(
            is_alive=True,
            poisoned=True,
            sleeping=2,
            silenced=2,
            paralyzed=True,
            stunned=True,
            protection_level=1,
            speed_modifier=-1,
            magic_shield_charges=3,
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party_visuals = (SimpleNamespace(member=member),)
        mock.monsters = ()
        mock._party_draw_position = Mock()
        visible_frame = POISON_ICON_PATTERN_FRAME_COUNT * 2
        shield_pattern = (
            visible_frame // MAGIC_SHIELD_ICON_PATTERN_FRAME_COUNT
        ) % MAGIC_SHIELD_ICON_PATTERN_COUNT
        sources = (
            (POISON_ICON_SOURCE_X, POISON_ICON_SOURCE_Y),
            (SLEEP_ICON_SOURCE_X + 16, SLEEP_ICON_SOURCE_Y),
            (SILENCE_ICON_SOURCE_X, SILENCE_ICON_SOURCE_Y),
            (PARALYZE_ICON_SOURCE_X, PARALYZE_ICON_SOURCE_Y),
            (STUN_ICON_SOURCE_X, STUN_ICON_SOURCE_Y),
            (PROTECTION_ICON_SOURCE_X + 8, PROTECTION_ICON_SOURCE_Y),
            (SPEED_ICON_SOURCE_X + 8, SPEED_ICON_NEGATIVE_SOURCE_Y),
            (MAGIC_SHIELD_ICON_SOURCE_X + shield_pattern * 8, MAGIC_SHIELD_ICON_SOURCE_Y),
        )
        for sprite, grid in (((156, 64), (174, 72)), ((188, 176), (206, 184))):
            with self.subTest(sprite=sprite):
                mock._party_draw_position.return_value = sprite
                x, y = grid
                positions = [
                    (x + column * 8, y + row * 8)
                    for row in range(2) for column in range(4)
                ]
                for frame in (visible_frame, 0):
                    with (
                        patch("tools.screen_mocks.battle.pyxel.frame_count", frame),
                        patch("tools.screen_mocks.battle.pyxel.blt") as blt,
                        patch("tools.screen_mocks.battle.pyxel.dither"),
                    ):
                        mock._draw_sleeping_icons()
                        mock._draw_silence_icons()
                        mock._draw_poison_icons()
                        mock._draw_paralyze_icons()
                        mock._draw_stun_icons()
                        mock._draw_speed_modifier_icons()
                        mock._draw_magic_shield_icons()
                    if frame == visible_frame:
                        self.assertCountEqual(
                            blt.call_args_list,
                            [
                                call(*pos, 0, *source, 8, 8, 1)
                                for pos, source in zip(positions, sources)
                            ],
                        )
                    else:
                        self.assertCountEqual(
                            [draw.args[:2] for draw in blt.call_args_list],
                            positions[1:],
                        )

    def test_party_condition_icons_disappear_when_hiding_or_running_away(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = tuple(
            SimpleNamespace(
                hp=20,
                poisoned=True,
                formation_row=FormationRow.FRONT,
                has_skill=Mock(return_value=True),
            )
            for _ in range(3)
        )
        mock.party_visuals = tuple(SimpleNamespace(member=member) for member in mock.party)
        mock.phase = BattleMockPhase.COMMAND
        mock.active_party_index = 0
        mock.command_cursor = Mock()
        mock.command_window = Mock()
        mock._refresh_party_text_colors = Mock()

        self.assertEqual(mock._party_condition_icon_position(0, "poisoned"), (174, 72))
        with patch("scenes.battle.play_se"):
            self.assertTrue(mock._begin_hide())
            self.assertIsNotNone(mock._party_draw_position(0))
            self.assertIsNone(mock._party_condition_icon_position(0, "poisoned"))
            self.assertIsNotNone(mock._party_condition_icon_position(1, "poisoned"))

            mock.phase = BattleMockPhase.COMMAND
            self.assertIsNone(mock._party_condition_icon_position(0, "poisoned"))
            mock.hidden_party_indexes.clear()
            self.assertEqual(mock._party_condition_icon_position(0, "poisoned"), (174, 72))

            mock._begin_party_member_escape(0)
            self.assertIsNotNone(mock._party_draw_position(0))
            self.assertIsNone(mock._party_condition_icon_position(0, "poisoned"))
            self.assertIsNotNone(mock._party_condition_icon_position(1, "poisoned"))
            mock._update_party_escape_runs()
            mock._begin_party_member_escape(1)
            self.assertIsNone(mock._party_condition_icon_position(0, "poisoned"))
            self.assertIsNone(mock._party_condition_icon_position(1, "poisoned"))
            self.assertIsNotNone(mock._party_condition_icon_position(2, "poisoned"))

    def test_stun_icon_uses_authored_bank_zero_sprite_beside_monster(self) -> None:
        monster = _damage_test_monster()
        monster.state.stunned = True
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (monster,)
        mock._monster_draw_x = Mock(return_value=4)

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_stun_icons()

        blt.assert_called_once_with(
            4 + MONSTER_CONDITION_ICON_OFFSET_X,
            MONSTER_POSITIONS[0][1],
            0,
            STUN_ICON_SOURCE_X,
            STUN_ICON_SOURCE_Y,
            STUN_ICON_SIZE,
            STUN_ICON_SIZE,
            1,
        )
        self.assertEqual((STUN_ICON_SOURCE_X, STUN_ICON_SOURCE_Y), (224, 16))

    def test_silence_icon_uses_authored_bank_zero_sprite_beside_monster(
        self,
    ) -> None:
        monster = _damage_test_monster()
        monster.state.silenced = 4
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (monster,)
        mock._monster_draw_x = Mock(return_value=4)

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_silence_icons()

        blt.assert_called_once_with(
            4 + MONSTER_CONDITION_ICON_OFFSET_X,
            MONSTER_POSITIONS[0][1],
            0,
            SILENCE_ICON_SOURCE_X,
            SILENCE_ICON_SOURCE_Y,
            SILENCE_ICON_SIZE,
            SILENCE_ICON_SIZE,
            1,
        )
        self.assertEqual(
            (SILENCE_ICON_SOURCE_X, SILENCE_ICON_SOURCE_Y),
            (56, 16),
        )

    def test_monster_ailments_and_modifiers_share_one_compact_upper_row(self) -> None:
        for width in (64, 96):
            for height in (64, 96):
                for condition in ("sleeping", "confused"):
                    with self.subTest(width=width, height=height, condition=condition):
                        monster = replace(_damage_test_monster(), width=width, height=height)
                        monster.state.poisoned = True
                        setattr(monster.state, condition, 2)
                        monster.state.silenced = 4
                        monster.state.stunned = True
                        monster.state.defense_modifier = -1
                        monster.state.speed_modifier = -1
                        mock = BattleScreenMock.__new__(BattleScreenMock)
                        mock.monsters = (monster,)

                        with (
                            patch("tools.screen_mocks.battle.pyxel.frame_count", 8),
                            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
                            patch("tools.screen_mocks.battle.pyxel.dither"),
                        ):
                            mock._draw_sleeping_icons()
                            mock._draw_confusion_icons()
                            mock._draw_silence_icons()
                            mock._draw_poison_icons()
                            mock._draw_stun_icons()
                            mock._draw_speed_modifier_icons()

                        # Six simultaneous markers fit both widths at the image's top.
                        base_x, y = mock._monster_base_position(0)
                        x = base_x + (16 if width == 64 else 24)
                        sleep_or_confuse_source = (
                            (40, 136) if condition == "sleeping" else (136, 128)
                        )
                        sources = (
                            (32, 16), sleep_or_confuse_source, (56, 16),
                            (224, 16), (64, 136), (96, 136),
                        )
                        self.assertEqual(
                            sorted(blt.call_args_list, key=lambda item: item.args[0]),
                            [
                                call(x + slot * 8, y, 0, sx, sy, 8, 8, 1)
                                for slot, (sx, sy) in enumerate(sources)
                            ],
                        )
                        self.assertLessEqual(x + 6 * 8, base_x + width)

    def test_vertically_adjacent_monster_markers_do_not_overlap(self) -> None:
        for height in (64, 96):
            with self.subTest(height=height):
                upper = replace(_damage_test_monster(), height=height)
                lower = _damage_test_monster(1)
                upper.state.defense_modifier = -1
                upper.state.speed_modifier = -1
                lower.state.poisoned = True
                lower.state.apply_sleep(2)
                mock = BattleScreenMock.__new__(BattleScreenMock)
                mock.monsters = (upper, lower)
                mock.monster_positions = ((4, 16), (4, 16 + height))

                with (
                    patch("tools.screen_mocks.battle.pyxel.frame_count", 8),
                    patch("tools.screen_mocks.battle.pyxel.blt") as blt,
                    patch("tools.screen_mocks.battle.pyxel.dither"),
                ):
                    mock._draw_speed_modifier_icons()
                    mock._draw_sleeping_icons()
                    mock._draw_poison_icons()

                self.assertEqual(
                    sorted(item.args[:2] for item in blt.call_args_list),
                    [(28, 16), (28, 16 + height), (36, 16), (36, 16 + height)],
                )

    def test_poison_blink_keeps_other_monster_markers_stationary(self) -> None:
        monster = _damage_test_monster()
        monster.state.poisoned = True
        monster.state.silenced = 4
        monster.state.defense_modifier = -1
        monster.state.speed_modifier = 1
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (monster,)

        for frame in (0, 8):
            with (
                self.subTest(frame=frame),
                patch("tools.screen_mocks.battle.pyxel.frame_count", frame),
                patch("tools.screen_mocks.battle.pyxel.blt") as blt,
                patch("tools.screen_mocks.battle.pyxel.dither"),
            ):
                mock._draw_poison_icons()
                mock._draw_silence_icons()
                mock._draw_speed_modifier_icons()
                positions = [item.args[:2] for item in blt.call_args_list]
                expected = [(36, 48), (44, 48), (52, 48)]
                if frame:
                    expected.insert(0, (28, 48))
                self.assertEqual(positions, expected)

        monster.state.poisoned = False
        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_silence_icons()
            mock._draw_speed_modifier_icons()
        self.assertEqual(
            [item.args[:2] for item in blt.call_args_list],
            [(28, 48), (36, 48), (44, 48)],
        )

    def test_dead_monster_hides_all_condition_markers(self) -> None:
        monster = _damage_test_monster()
        monster.state.poisoned = True
        monster.state.sleeping = 2
        monster.state.silenced = 4
        monster.state.stunned = True
        monster.state.defense_modifier = 1
        monster.state.speed_modifier = 1
        monster.state.hp = 0
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (monster,)

        with (
            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
            patch("tools.screen_mocks.battle.pyxel.dither") as dither,
        ):
            mock._draw_sleeping_icons()
            mock._draw_confusion_icons()
            mock._draw_silence_icons()
            mock._draw_poison_icons()
            mock._draw_stun_icons()
            mock._draw_speed_modifier_icons()
        blt.assert_not_called()
        dither.assert_not_called()

    def test_spell_cast_popup_shows_icon_and_name_at_minimum_top_right_width(self) -> None:
        spell = load_mock_spells()["FIRE1"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.localizer = Localizer(Language.JAPANESE)
        font = Mock()
        font.text_width.side_effect = lambda text: len(text) * 8
        mock.action_popup_window = Window(60, 0, 4, 7, font=font)
        mock.battle_popup = BattleTimedPopup()

        mock._show_spell_cast_message(spell)

        self.assertEqual(
            mock.action_popup_window.texts,
            (WindowText("%MYSTIC%ファイア１", 2, 2),),
        )
        self.assertEqual(mock.action_popup_window.width, 16)
        self.assertEqual(mock.action_popup_window.x, 48)
        self.assertEqual(
            mock.battle_popup.frames_remaining,
            BATTLE_POPUP_FRAME_COUNT,
        )

    def test_enemy_spell_cast_popup_uses_the_same_minimum_width_at_top_left(
        self,
    ) -> None:
        spell = load_mock_spells()["SLEEP"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.localizer = Localizer(Language.JAPANESE)
        font = Mock()
        font.text_width.side_effect = lambda text: len(text) * 8
        mock.action_popup_window = Window(60, 0, 4, 7, font=font)
        mock.battle_popup = BattleTimedPopup()

        mock._show_spell_cast_message(spell, actor_is_enemy=True)

        self.assertEqual(mock.action_popup_window.x, 0)
        self.assertEqual(
            mock.battle_popup.frames_remaining,
            BATTLE_POPUP_FRAME_COUNT,
        )

    def test_sealed_monster_spell_popup_appears_at_top_left(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.localizer = Localizer(Language.JAPANESE)
        mock.texts = Mock()
        mock.texts.text.return_value = "じゅもんは　ふうじられている"
        font = Mock()
        font.text_width.side_effect = lambda text: len(text) * 8
        mock.action_popup_window = Window(60, 0, 4, 7, font=font)
        mock.battle_popup = BattleTimedPopup()

        mock._show_monster_spell_sealed_message()

        self.assertEqual(mock.action_popup_window.x, 0)
        self.assertEqual(
            mock.action_popup_window.texts,
            (WindowText("じゅもんは　ふうじられている", 2, 2),),
        )
        self.assertEqual(
            mock.battle_popup.frames_remaining,
            MONSTER_SPELL_FAILURE_FRAME_COUNT,
        )

    def test_item_use_popup_shows_only_name_at_minimum_top_right_width(self) -> None:
        item = load_mock_items()["POTION"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.localizer = Localizer(Language.JAPANESE)
        font = Mock()
        font.text_width.side_effect = lambda text: len(text) * 8
        mock.action_popup_window = Window(60, 0, 4, 7, font=font)
        mock.battle_popup = BattleTimedPopup()

        mock._show_item_use_message(item)

        self.assertEqual(
            mock.action_popup_window.texts,
            (WindowText("きずぐすり", 2, 2),),
        )
        self.assertEqual(mock.action_popup_window.width, 14)
        self.assertEqual(mock.action_popup_window.x, 50)
        self.assertEqual(
            mock.battle_popup.frames_remaining,
            BATTLE_POPUP_FRAME_COUNT,
        )

    def test_weapon_use_popup_prefixes_its_spell_school_icon(self) -> None:
        item = load_mock_items()["WAND of POISON"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.localizer = Localizer(Language.JAPANESE)
        mock.spells = load_mock_spells()
        font = Mock()
        font.text_width.side_effect = lambda text: len(text) * 8
        mock.action_popup_window = Window(60, 0, 4, 7, font=font)
        mock.battle_popup = BattleTimedPopup()

        mock._show_item_use_message(item)

        self.assertEqual(
            mock.action_popup_window.texts,
            (WindowText("%NETHER%ポイズンワンド", 2, 2),),
        )
        self.assertEqual(mock.action_popup_window.width, 20)
        self.assertEqual(mock.action_popup_window.x, 44)

    def test_spell_cast_message_disappears_after_da2_popup_duration(self) -> None:
        popup = BattleTimedPopup()
        popup.show(BATTLE_POPUP_FRAME_COUNT)

        for _frame in range(BATTLE_POPUP_FRAME_COUNT - 1):
            popup.update()
            self.assertTrue(popup.visible)
        popup.update()

        self.assertEqual(popup.frames_remaining, 0)
        self.assertFalse(popup.visible)

    def test_quick_ally_spell_confirmation_starts_effect_after_forward_walk(self) -> None:
        spells = load_mock_spells()
        items = load_mock_items()
        for spell_key, se_id in (
            ("HEALING1", "spell_healing1"),
            ("PROTECTION", "spell_protection"),
        ):
            with self.subTest(spell=spell_key):
                spell = spells[spell_key]
                definition = SpellEffectDefinition.from_record(
                    spell_key,
                    {
                        "kind": "target_sprite",
                        "image_id": "effects/spells32",
                        "row": 0,
                        "frame_count": 5,
                        "frames_per_pattern": 4,
                        "offset": {"ally": [0, -4], "enemy": [0, -4]},
                        "flash_color": None,
                        "se_id": se_id,
                    },
                )
                mock = BattleScreenMock.__new__(BattleScreenMock)
                mock.party = load_mock_party(
                    items, load_mock_skills(), character_keys=("Fiora",)
                )
                member = mock.party[0]
                member.hp = 1
                before_mp = member.mp
                mock.party_visuals = (SimpleNamespace(member=member),)
                mock.phase = BattleMockPhase.ACTION_TARGET
                mock.pending_spell = spell
                mock.pending_item_candidate = None
                mock.action_targets_enemy = False
                mock.action_targets_all = False
                mock.active_party_index = 0
                mock.selectable_party_target_indexes = (0,)
                mock.selected_party_target_index = 0
                mock.target_cursor = Mock()
                mock.party_target_cursor = Mock()
                mock.spell_effects = {spell_key: definition}
                mock.spell_effect_renderer = Mock()
                mock.palette_shifter = Mock()
                mock._refresh_monster_name_colors = Mock()
                mock._refresh_party_hp_text = Mock()
                mock._refresh_input_guide = Mock()
                mock.action_presentation = None
                mock.action_offset_x = ACTION_MOVE_DISTANCE - ACTION_MOVE_SPEED * 3
                mock.action_motion_frame = 0
                mock._begin_action_motion(use_cast_pose=True)
                mock.input_reader = Mock()
                mock.input_reader.poll.return_value = InputState(
                    confirm=InputButton(triggered=True)
                )

                with patch("scenes.battle.play_se") as play_se:
                    mock.update()
                    mock.input_reader.poll.return_value = InputState()
                    self.assertEqual(member.mp, before_mp - spell.mp)
                    mock.update()
                    self.assertIsNone(mock.action_presentation)
                    play_se.assert_not_called()
                    mock.update()

                cast_x = mock._party_sprite_x(0) - ACTION_MOVE_DISTANCE
                effect = mock.action_presentation.spell_effects[0].player
                self.assertEqual(effect.anchor_x, cast_x + 8)
                self.assertEqual(effect.elapsed_frame, 0)
                play_se.assert_called_once_with(se_id)

                for _frame in range(definition.total_frames):
                    self.assertEqual(mock._party_draw_position(0)[0], cast_x)
                    self.assertFalse(mock.action_returning)
                    mock.update()

                self.assertIs(mock.phase, BattleMockPhase.ACTION_RETURN)
                self.assertTrue(mock.action_returning)
                self.assertTrue(effect.completed)
                mock.update()
                self.assertEqual(
                    mock._party_draw_position(0)[0], cast_x + ACTION_MOVE_SPEED
                )

    def test_auto_ally_spell_returns_when_effect_finishes(self) -> None:
        from auto_battle_model import AutoAction

        items = load_mock_items()
        spells = load_mock_spells()
        for spell_key, frames_per_pattern in (("HEALING1", 2), ("PROTECTION", 14)):
            with self.subTest(spell=spell_key):
                mock = BattleScreenMock.__new__(BattleScreenMock)
                mock.party = load_mock_party(
                    items, load_mock_skills(), character_keys=("Fiora",)
                )
                mock.party[0].hp = 1
                mock.party_visuals = (SimpleNamespace(member=mock.party[0]),)
                mock.active_party_index = 0
                mock.auto_battle_active = True
                mock.action_offset_x = 0
                mock.action_motion_frame = 0
                mock.spells = spells
                mock.last_spell_key_by_party_index = {}
                definition = SpellEffectDefinition.from_record(
                    spell_key,
                    {
                        "kind": "target_sprite",
                        "image_id": "effects/spells32",
                        "row": 0,
                        "frame_count": 5,
                        "frames_per_pattern": frames_per_pattern,
                        "offset": {"ally": [0, -4], "enemy": [0, -4]},
                        "flash_color": None,
                        "se_id": None,
                    },
                )
                mock.spell_effects = {spell_key: definition}
                mock.spell_effect_renderer = Mock()
                mock.battle_popup = BattleTimedPopup()
                mock.localizer = Localizer(Language.JAPANESE)
                font = Mock()
                font.text_width.side_effect = lambda text: len(text) * 8
                mock.action_popup_window = Window(60, 0, 4, 7, font=font)
                mock.party_target_window = Window(0, 0, 64, 60, transparent=True)
                mock.target_cursor = Mock()
                mock.item_window = Mock()
                mock.item_guide_window = Mock()
                mock._refresh_input_guide = Mock()
                mock._refresh_monster_name_colors = Mock()
                mock._refresh_party_hp_text = Mock()
                mock._complete_current_turn = Mock()
                mock.input_reader = Mock()
                mock.input_reader.poll.return_value = InputState()

                mock._execute_auto_action(AutoAction(BattleCommand.SPELL, (0,), spell_key))
                for _frame in range(ACTION_MOVE_DISTANCE // ACTION_MOVE_SPEED):
                    mock.update()
                self.assertIs(mock.phase, BattleMockPhase.ACTION_PRESENTATION)
                self.assertTrue(mock.battle_popup.visible)
                effect = mock.action_presentation.spell_effects[0].player
                for _frame in range(definition.total_frames):
                    self.assertFalse(mock.action_returning)
                    self.assertEqual(mock.action_offset_x, ACTION_MOVE_DISTANCE)
                    mock.update()

                self.assertTrue(mock.action_returning)
                self.assertTrue(effect.completed)
                self.assertIs(mock.phase, BattleMockPhase.ACTION_RETURN)
                if spell_key == "HEALING1":
                    self.assertTrue(mock.battle_popup.visible)
                    self.assertEqual(len(mock.healing_popups), 1)
                mock.update()
                self.assertEqual(
                    mock.action_offset_x, ACTION_MOVE_DISTANCE - ACTION_MOVE_SPEED
                )
                for _frame in range(ACTION_MOVE_DISTANCE // ACTION_MOVE_SPEED - 1):
                    mock._complete_current_turn.assert_not_called()
                    mock.update()
                self.assertEqual(mock.action_offset_x, 0)
                mock._complete_current_turn.assert_called_once_with()
                if spell_key == "HEALING1":
                    self.assertEqual(len(mock.healing_popups), 1)

    def test_spell_turn_waits_for_caster_to_return_after_presentation(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.ACTION_PRESENTATION
        mock.action_presentation = BattleActionPresentation(())
        mock.battle_popup = BattleTimedPopup(frames_remaining=30)
        mock.action_party_index = 0
        mock.action_offset_x = ACTION_MOVE_DISTANCE
        mock.action_motion_frame = 0
        mock.action_returning = False
        mock.action_uses_cast_pose = True
        mock.palette_shifter = Mock()
        mock._complete_current_turn = Mock()

        for _frame in range(SPELL_POST_EFFECT_WAIT_FRAME_COUNT - 1):
            mock._update_action_presentation()
            self.assertIs(mock.phase, BattleMockPhase.ACTION_PRESENTATION)
            mock._complete_current_turn.assert_not_called()
        mock._update_action_presentation()

        self.assertIs(mock.phase, BattleMockPhase.ACTION_RETURN)
        self.assertTrue(mock.action_returning)
        self.assertEqual(mock.battle_popup.frames_remaining, 30)
        mock._complete_current_turn.assert_not_called()

        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState()
        mock._refresh_input_guide = Mock()
        for _frame in range(ACTION_MOVE_DISTANCE // ACTION_MOVE_SPEED):
            mock.update()

        self.assertIsNone(mock.action_party_index)
        self.assertEqual(mock.battle_popup.frames_remaining, 22)
        self.assertTrue(mock.battle_popup.visible)
        mock._complete_current_turn.assert_called_once_with()

    def test_weapon_spell_records_each_defeated_targets_species(self) -> None:
        items = load_mock_items()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(items, load_mock_skills(), character_keys=("Fiora",))
        mock.monsters = tuple(_damage_test_monster(index) for index in range(3))
        mock.monsters[0].state.defeat()
        mock.monsters[1].state.defeat()
        mock.action_party_index = 0
        mock.action_progression_weapon = items["KATANA"]
        mock.action_progression_enemy_levels = (2, 3, 4)
        mock.progression = Mock()
        mock.action_presentation = BattleActionPresentation(
            (),
            damage_results=tuple(
                SimpleNamespace(target_index=index) for index in (0, 1, 0, 2)
            ),
            post_effect_wait_frame_count=0,
        )
        mock._apply_action_results = Mock()
        mock._release_palette_variant = Mock()
        mock._sync_unselectable_target_palette = Mock()
        mock._begin_action_return = Mock()
        mock._begin_monster_deaths = Mock()

        mock._update_action_presentation()

        mock.progression.record_weapon_action.assert_called_once_with(
            mock.party[0],
            (items["KATANA"],),
            (2, 3, 4),
            defeated_enemy_keys=("damage-monster-0", "damage-monster-1"),
        )
        mock._begin_monster_deaths.assert_called_once_with([0, 1])
        self.assertIsNone(mock.action_progression_weapon)

    def test_fade_presentation_starts_mosaic_escape_instead_of_returning(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.action_presentation = BattleActionPresentation(
            (),
            fade_escape=True,
            post_effect_wait_frame_count=0,
        )
        mock.action_progression_weapon = None
        mock._apply_action_results = Mock()
        mock._release_palette_variant = Mock()
        mock._sync_unselectable_target_palette = Mock()
        mock._begin_fade_escape = Mock()
        mock._begin_action_return = Mock()
        mock._complete_current_turn = Mock()

        mock._update_action_presentation()

        mock._begin_fade_escape.assert_called_once_with()
        mock._begin_action_return.assert_not_called()
        mock._complete_current_turn.assert_not_called()

    def test_spark_staggers_target_sprites_sounds_and_damage(self) -> None:
        spell = load_mock_spells()["SPARK"]
        definition = effects_with_test_sounds(spell.key)[spell.key]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.active_party_index = 0
        mock.spell_effects = {spell.key: definition}
        mock.spell_effect_renderer = Mock()
        mock.phase = BattleMockPhase.ACTION_TARGET
        mock.action_targets_enemy = True
        mock.action_targets_all = True
        mock.selectable_target_indexes = (0, 1)
        mock.selected_target_index = None
        mock.monsters = (_damage_test_monster(0), _damage_test_monster(1))
        mock.target_cursor = SimpleNamespace(active=False)
        mock.party_target_cursor = None
        mock.all_target_cursors = (Mock(), Mock())
        mock.spell_damage_popups = []
        mock.affinity_popups = []
        mock._refresh_monster_name_colors = Mock()
        mock._sync_unselectable_target_palette = Mock()
        mock._complete_current_turn = Mock()
        mock._begin_monster_deaths = Mock()
        original_hp = mock.monsters[1].state.hp

        with patch("scenes.battle.play_se") as play_se:
            self.assertTrue(mock._begin_action_presentation(spell))
            presentation = mock.action_presentation
            first, second = presentation.spell_effects
            mock._draw_spell_effects()
            mock.spell_effect_renderer.draw_effect.assert_called_once_with(first.player)
            play_se.assert_called_once()

            for _frame in range(3):
                mock._update_action_presentation()
            draw_target = Mock()
            mock._draw_spell_effect_target("enemy", 1, draw_target)
            draw_target.assert_called_once_with()
            self.assertEqual(play_se.call_count, 1)

            mock._update_action_presentation()
            self.assertEqual([first.player.elapsed_frame, second.player.elapsed_frame], [4, 0])
            self.assertEqual(play_se.call_count, 2)

            impact_frame = definition.total_frames - SPELL_RESULT_OVERLAP_FRAME_COUNT
            for _frame in range(impact_frame - 4):
                mock._update_action_presentation()
            self.assertEqual(len(mock.spell_damage_popups), 1)
            self.assertEqual(mock.monsters[1].state.hp, original_hp)
            for _frame in range(4):
                mock._update_action_presentation()
            self.assertEqual(len(mock.spell_damage_popups), 2)
            self.assertLess(mock.monsters[1].state.hp, original_hp)
            for _frame in range(4 + SPELL_POST_EFFECT_WAIT_FRAME_COUNT - 1):
                mock._update_action_presentation()
            mock._begin_monster_deaths.assert_not_called()
            mock._complete_current_turn.assert_not_called()
            mock._update_action_presentation()
            self.assertIsNone(mock.action_presentation)

    def test_action_presentation_composes_target_flash_and_effect_sprite(self) -> None:
        definition = SpellEffectDefinition.from_record(
            "FIRE1",
            {
                "kind": "target_sprite",
                "image_id": "effects/spells32",
                "row": 0,
                "frame_count": 1,
                "frames_per_pattern": 4,
                "offset": {"ally": [0, 0], "enemy": [0, 0]},
                "flash_color": 10,
                "se_id": None,
            },
        )
        player = SpellEffectPlayer(
            definition,
            anchor_x=40,
            anchor_y=50,
            target_side="enemy",
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.action_presentation = BattleActionPresentation(
            (BattleTargetSpellEffect("enemy", 1, player),)
        )
        mock.spell_effect_renderer = Mock()
        draw_target = Mock()

        mock._draw_spell_effect_target("enemy", 1, draw_target)
        mock._draw_spell_effects()

        mock.spell_effect_renderer.draw_target.assert_called_once_with(
            player, draw_target
        )
        mock.spell_effect_renderer.draw_effect.assert_called_once_with(player)

    def test_breaking_item_is_removed_only_after_target_confirmation(self) -> None:
        items = load_mock_items()
        potion = items["POTION"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        from systems import InventorySystem

        mock.inventory_system = InventorySystem.with_one_each(items)
        mock._consumed_items = Counter()
        mock.active_party_index = 0
        mock.pending_item_candidate = BattleItemCandidate(potion)
        mock.pending_spell = None
        mock._complete_current_turn = Mock()

        self.assertTrue(mock._confirm_action_target_selection())
        self.assertEqual(mock.inventory_system.quantity(potion), 0)
        mock._complete_current_turn.assert_called_once_with()

    def test_item_confirmation_starts_effect_and_non_blocking_popup(self) -> None:
        items = load_mock_items()
        potion = items["POTION"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        from systems import InventorySystem

        mock.inventory_system = InventorySystem.with_one_each(items)
        mock._consumed_items = Counter()
        mock.active_party_index = 0
        mock.localizer = Localizer(Language.JAPANESE)
        font = Mock()
        font.text_width.side_effect = lambda text: len(text) * 8
        mock.action_popup_window = Window(60, 0, 4, 7, font=font)
        mock.battle_popup = BattleTimedPopup()
        mock.pending_item_candidate = BattleItemCandidate(potion)
        mock.pending_spell = None
        mock.spells = load_mock_spells()
        mock.party = load_mock_party(items, load_mock_skills())
        mock.party[0].hp -= 1
        mock.selected_party_target_index = 0
        mock.selectable_party_target_indexes = (0,)
        mock._begin_action_presentation = Mock(return_value=True)
        mock._complete_current_turn = Mock()

        self.assertTrue(mock._confirm_action_target_selection())

        mock._begin_action_presentation.assert_called_once_with(
            mock.spells[potion.use_spell_key]
        )
        self.assertEqual(
            mock.action_popup_window.texts,
            (WindowText("きずぐすり", 2, 2),),
        )
        self.assertEqual(
            mock.battle_popup.frames_remaining,
            BATTLE_POPUP_FRAME_COUNT,
        )
        mock._complete_current_turn.assert_not_called()

    def test_magnifier_is_consumed_and_starts_the_shared_identify_effect(self) -> None:
        items = load_mock_items()
        magnifier = items["MAGNIFIER"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        from systems import InventorySystem

        mock.inventory_system = InventorySystem.with_one_each(items)
        mock._consumed_items = Counter()
        mock.active_party_index = 0
        mock.pending_item_candidate = BattleItemCandidate(magnifier)
        mock.pending_spell = None
        mock.spells = load_mock_spells()
        mock.hidden_party_indexes = set()
        mock._show_item_use_message = Mock()
        mock._begin_identify_presentation = Mock(return_value=True)
        mock._record_action_target_information = Mock()
        mock._begin_action_presentation = Mock()

        self.assertTrue(mock._confirm_action_target_selection())

        self.assertEqual(mock.inventory_system.quantity(magnifier), 0)
        mock._show_item_use_message.assert_called_once_with(magnifier)
        mock._begin_identify_presentation.assert_called_once_with()
        mock._record_action_target_information.assert_not_called()
        mock._begin_action_presentation.assert_not_called()

    def test_target_cancel_returns_to_the_item_list_without_consuming_it(self) -> None:
        items = load_mock_items()
        potion = items["POTION"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.pending_item_candidate = BattleItemCandidate(potion)
        mock.pending_spell = None
        mock.selectable_target_indexes = (0,)
        mock.selected_target_index = 0
        mock.selectable_party_target_indexes = ()
        mock.selected_party_target_index = None
        mock.action_targets_enemy = False
        mock.action_targets_all = False
        mock.target_cursor = Mock()
        mock.party_target_cursor = None
        mock.all_target_cursors = ()
        mock._refresh_monster_name_colors = Mock()
        mock.item_window = Mock()
        mock._refresh_item_options = Mock()

        mock._cancel_action_target_selection()

        self.assertIs(mock.phase, BattleMockPhase.ITEM)
        self.assertIs(mock.selected_command, BattleCommand.ITEM)
        mock.item_window.open_immediately.assert_called_once_with()
        mock._refresh_item_options.assert_called_once_with()

    def test_item_effect_targeting_uses_its_resolved_spell_target_flags(self) -> None:
        spell = load_mock_spells()["FIRE1"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (SimpleNamespace(is_alive=True), SimpleNamespace(is_alive=True))
        mock.target_window = Window(0, 0, 64, 60, transparent=True)
        mock.target_cursor = WindowCursor(
            mock.target_window,
            tuple(
                CursorTarget((x + 8) // 4, (y + 16) // 4, key=index)
                for index, (x, y) in enumerate(MONSTER_POSITIONS[:2])
            ),
            active=False,
        )
        mock.party_target_window = Window(0, 0, 64, 60, transparent=True)
        mock.item_window = Mock()
        mock.item_guide_window = Mock()
        mock._close_spell_windows = Mock()
        mock._refresh_monster_name_colors = Mock()

        self.assertTrue(mock._begin_action_target_selection(spell))

        self.assertIs(mock.phase, BattleMockPhase.ACTION_TARGET)
        self.assertTrue(mock.action_targets_enemy)
        self.assertFalse(mock.action_targets_all)
        self.assertEqual(mock.selected_target_index, 1)
        self.assertTrue(mock.target_cursor.active)

    def test_mana_drop_shows_mp_until_target_cancel_or_turn_end(self) -> None:
        items = load_mock_items()
        spell = load_mock_spells()["MANA DROP"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            items,
            load_mock_skills(),
            character_keys=("Fiora", "Cerion", "Alvan", "Ragna"),
        )
        mock.party_visuals = tuple(
            SimpleNamespace(member=member) for member in mock.party
        )
        mock.party[1].hp = 0
        mock.party[1].mp = 0
        mock.party[2].mp = 2
        mock.party[3].max_mp = 10
        mock.party[3].mp = 0
        mock.active_party_index = 0
        mock.hidden_party_indexes = set()
        mock.escaped_party_indexes = set()
        mock.target_cursor = Mock(active=False)
        mock.party_target_window = Window(0, 0, 64, 60, transparent=True)
        mock._party_sprite_x = Mock(return_value=160)
        mock.item_window = Mock()
        mock.item_guide_window = Mock()
        mock._close_spell_windows = Mock()
        mock._refresh_monster_name_colors = Mock()
        mock._refresh_item_options = Mock()
        mock.spells = load_mock_spells()
        from systems import InventorySystem

        mock.inventory_system = InventorySystem(items, {"MANA DROP": 1})
        mock._consumed_items = Counter()
        mock.party_status_windows = []
        mock.party_status_texts = []
        for index, member in enumerate(mock.party):
            window = Window(52, 16 + index * 7, 7, 5, transparent=True)
            name = window.add_text(member.definition.key, 0, 0)
            points = window.add_text(
                ascii_to_fullwidth(f"{member.hp:3d}/{member.max_hp:3d}"),
                0,
                4,
            )
            mock.party_status_windows.append(window)
            mock.party_status_texts.append((name, points))
        hp_text = mock.party_status_texts[2][1].text
        mp_text = ascii_to_fullwidth(f"{mock.party[2].mp:3d}/{mock.party[2].max_mp:3d}")

        self.assertEqual(mock._selectable_party_indexes_for_spell(spell), (0, 2, 3))
        self.assertTrue(
            mock._begin_action_target_selection(
                spell,
                item_candidate=BattleItemCandidate(items["MANA DROP"]),
            )
        )
        self.assertEqual(mock.selected_party_target_index, 0)
        self.assertTrue(mock._move_party_target(Direction.DOWN))
        self.assertEqual(mock.selected_party_target_index, 2)
        self.assertEqual(mock.party_status_texts[2][1].text, mp_text)

        mock._cancel_action_target_selection()

        self.assertEqual(mock.inventory_system.quantity("MANA DROP"), 1)
        self.assertEqual(mock.party_status_texts[2][1].text, hp_text)

        mock._show_item_use_message = Mock()
        mock._record_action_target_information = Mock()
        mock._begin_action_presentation = Mock(return_value=True)
        self.assertTrue(
            mock._begin_action_target_selection(
                spell,
                item_candidate=BattleItemCandidate(items["MANA DROP"]),
            )
        )
        self.assertTrue(mock._move_party_target(Direction.DOWN))
        self.assertTrue(mock._confirm_action_target_selection())
        self.assertEqual(mock.inventory_system.quantity("MANA DROP"), 0)
        mock._begin_action_presentation.assert_called_once_with(spell)
        self.assertEqual(mock.party_status_texts[2][1].text, mp_text)

        mock._clear_action_motion_state = Mock()
        mock._start_timeline_animation = Mock()
        mock.command_guide_window = Mock()
        mock._complete_current_turn()

        self.assertEqual(mock.party_status_texts[2][1].text, hp_text)

    def test_mana_drop_cursor_visits_full_mp_and_no_spell_members(self) -> None:
        items = load_mock_items()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            items,
            load_mock_skills(),
            character_keys=("Fiora", "Ragna"),
        )
        mock.party_visuals = tuple(
            SimpleNamespace(member=member) for member in mock.party
        )
        mock.hidden_party_indexes = set()
        mock.escaped_party_indexes = set()
        self.assertEqual(
            mock._selectable_party_indexes_for_spell(load_mock_spells()["MANA DROP"]),
            (0, 1),
        )

    def test_unneeded_recovery_and_buffs_alert_without_spending_cost(self) -> None:
        items = load_mock_items()
        spells = load_mock_spells()
        for spell_key in ("HEALING1", "MANA DROP", "CURE", "REVIVE1", "HASTE", "PROTECTION"):
            for use_item in (False, True):
                with self.subTest(spell=spell_key, item=use_item):
                    mock = BattleScreenMock.__new__(BattleScreenMock)
                    mock.party = load_mock_party(
                        items,
                        load_mock_skills(),
                        character_keys=("Fiora", "Cerion"),
                        internal_level=MAX_INTERNAL_LEVEL,
                    )
                    mock.party[0].mp = mock.party[0].max_mp
                    mock.party[0].protection_level = mock.party[0].speed_modifier = 2
                    mock.active_party_index = 0
                    mock.selected_party_target_index = 0
                    mock.selectable_party_target_indexes = (0, 1)
                    mock.phase = BattleMockPhase.ACTION_TARGET
                    mock.on_invalid_action = Mock()
                    mock._begin_action_presentation = Mock()
                    mock._commit_item_use = Mock(return_value=True)
                    mock.spells = spells
                    spell = spells[spell_key]
                    mock.pending_spell = None if use_item else spell
                    mock.pending_item_candidate = (
                        BattleItemCandidate(
                            replace(items["POTION"], use_spell_key=spell_key)
                        )
                        if use_item
                        else None
                    )
                    before_mp = mock.party[0].mp

                    self.assertFalse(mock._confirm_action_target_selection())

                    mock.on_invalid_action.assert_called_once_with()
                    mock._commit_item_use.assert_not_called()
                    mock._begin_action_presentation.assert_not_called()
                    self.assertEqual(mock.party[0].mp, before_mp)
                    self.assertIs(mock.phase, BattleMockPhase.ACTION_TARGET)
                    self.assertEqual(mock.selected_party_target_index, 0)

    def test_recovery_allows_eligible_selected_target(self) -> None:
        spells = load_mock_spells()
        for spell_key in ("HEALING1", "MANA DROP", "CURE", "REVIVE1"):
            with self.subTest(spell=spell_key):
                mock = BattleScreenMock.__new__(BattleScreenMock)
                mock.party = load_mock_party(
                    load_mock_items(),
                    load_mock_skills(),
                    character_keys=("Fiora", "Cerion"),
                    internal_level=MAX_INTERNAL_LEVEL,
                )
                target = mock.party[1]
                if spell_key == "HEALING1":
                    target.hp -= 1
                elif spell_key == "MANA DROP":
                    target.mp -= 1
                elif spell_key == "CURE":
                    target.poisoned = True
                else:
                    target.hp = 0
                mock.selected_party_target_index = 1
                mock.selectable_party_target_indexes = (0, 1)

                self.assertTrue(
                    mock._selected_party_target_can_receive_spell(spells[spell_key])
                )

    def test_magnifier_selects_an_enemy_without_requiring_identify_skill(self) -> None:
        spell = load_mock_spells()["IDENTIFY"]
        magnifier = load_mock_items()["MAGNIFIER"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (
            SimpleNamespace(is_alive=True),
            SimpleNamespace(is_alive=True),
        )
        mock.target_window = Window(0, 0, 64, 60, transparent=True)
        mock.target_cursor = WindowCursor(
            mock.target_window,
            tuple(
                CursorTarget((x + 8) // 4, (y + 16) // 4, key=index)
                for index, (x, y) in enumerate(MONSTER_POSITIONS[:2])
            ),
            active=False,
        )
        mock.party_target_window = Window(0, 0, 64, 60, transparent=True)
        mock.item_window = Mock()
        mock.item_guide_window = Mock()
        mock._close_spell_windows = Mock()
        mock._refresh_monster_name_colors = Mock()

        self.assertTrue(
            mock._begin_action_target_selection(
                spell,
                item_candidate=BattleItemCandidate(magnifier),
            )
        )

        self.assertIs(mock.phase, BattleMockPhase.ACTION_TARGET)
        self.assertIs(mock.selected_command, BattleCommand.ITEM)
        self.assertTrue(mock.action_targets_enemy)
        self.assertFalse(mock.action_targets_all)
        self.assertEqual(mock.selected_target_index, 1)
        self.assertTrue(mock.target_cursor.active)

    def test_allied_all_target_creates_one_cursor_for_each_living_member(self) -> None:
        spell = load_mock_spells()["MAGIC SHIELD"]
        items = load_mock_items()
        party_keys = ("Fiora", "Cerion", "Alvan")
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            items,
            load_mock_skills(),
            character_keys=party_keys,
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.target_cursor = Mock(active=False)
        mock.party_target_window = Window(0, 0, 64, 60, transparent=True)
        mock._party_sprite_x = Mock(side_effect=(156, 160, 164))
        mock.item_window = Mock()
        mock.item_guide_window = Mock()
        mock._close_spell_windows = Mock()
        mock._refresh_monster_name_colors = Mock()

        self.assertTrue(mock._begin_action_target_selection(spell))

        self.assertFalse(mock.action_targets_enemy)
        self.assertTrue(mock.action_targets_all)
        self.assertEqual(mock.selectable_party_target_indexes, (0, 1, 2))
        self.assertEqual(len(mock.all_target_cursors), 3)
        self.assertFalse(mock.party_target_cursor.active)

    def test_allied_target_cursor_follows_the_advanced_actor(self) -> None:
        spell = load_mock_spells()["POTION"]
        items = load_mock_items()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            items,
            load_mock_skills(),
            character_keys=("Fiora", "Cerion"),
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.action_party_index = 0
        mock.target_cursor = Mock(active=False)
        mock.party_target_window = Window(0, 0, 64, 60, transparent=True)
        mock.item_window = Mock()
        mock.item_guide_window = Mock()
        mock._close_spell_windows = Mock()
        mock._refresh_monster_name_colors = Mock()

        self.assertTrue(mock._begin_action_target_selection(spell))

        targets = {target.key: target for target in mock.party_target_cursor.targets}
        self.assertEqual(
            targets[0].x * 4,
            mock._party_sprite_x(0) - ACTION_MOVE_DISTANCE - 8,
        )
        self.assertEqual(targets[1].x * 4, mock._party_sprite_x(1) - 8)

    def test_all_target_cursors_blink_on_alternating_frames(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.ACTION_TARGET
        mock.action_targets_all = True
        mock.all_target_cursors = (Mock(), Mock())

        with patch("tools.screen_mocks.battle.pyxel.frame_count", 20):
            mock._draw_target_cursor()
        self.assertEqual([cursor.draw.call_count for cursor in mock.all_target_cursors], [1, 1])

        with patch("tools.screen_mocks.battle.pyxel.frame_count", 21):
            mock._draw_target_cursor()
        self.assertEqual([cursor.draw.call_count for cursor in mock.all_target_cursors], [1, 1])

    def test_cover_target_cursor_is_drawn(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.COVER_TARGET
        mock.party_target_cursor = Mock()

        mock._draw_target_cursor()

        mock.party_target_cursor.draw.assert_called_once_with()

    def test_equipment_without_a_use_effect_stays_selectable_but_is_not_used(self) -> None:
        items = load_mock_items()
        dagger = items["DAGGER"]
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.item_candidates = (
            BattleItemCandidate(dagger, EquipmentSlot.RIGHT),
        )
        mock.selected_item_index = 0
        mock.active_party_index = 0
        mock.spells = load_mock_spells()
        mock._complete_current_turn = Mock()

        self.assertFalse(mock._use_selected_item())
        mock._complete_current_turn.assert_not_called()

    def test_defense_persists_until_the_member_next_becomes_active(self) -> None:
        visual = BattleMockCharacter(
            SimpleNamespace(definition=SimpleNamespace(key="Fiora")),
            0,
            0,
            0,
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.active_party_index = 0
        mock.defending_party_indexes = set()
        mock.selected_command = None
        mock._complete_current_turn = Mock()

        self.assertTrue(mock._begin_defense())
        self.assertEqual(mock.defending_party_indexes, {0})
        self.assertIs(mock.selected_command, BattleCommand.DEFEND)
        mock._complete_current_turn.assert_called_once_with()

        mock.timeline = (visual,)
        mock.party_visuals = (visual,)
        mock.cover_target_by_party_index = {0: 1}
        mock.phase = BattleMockPhase.TIMELINE
        mock.command_cursor = Mock()
        mock.command_window = Mock()
        mock._refresh_command_options = Mock()
        mock._refresh_party_text_colors = Mock()

        mock._activate_timeline_head()

        self.assertEqual(mock.defending_party_indexes, set())
        self.assertEqual(mock.cover_target_by_party_index, {})
        self.assertIs(mock.phase, BattleMockPhase.COMMAND)

    def test_cover_command_selects_an_ally_and_starts_guarding_them(self) -> None:
        members = (
            SimpleNamespace(hp=30, has_skill=lambda key: key == "Cover"),
            SimpleNamespace(hp=30),
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = members
        mock.active_party_index = 0
        mock.escaped_party_indexes = set()
        mock.hidden_party_indexes = set()
        mock.party_target_window = Window(0, 0, 64, 60, transparent=True)
        mock.command_cursor = Mock(active=True)
        mock._party_target_cursor_x = Mock(side_effect=(148, 152))
        mock.last_cover_target_by_party_index = {0: 1}
        mock.cover_target_by_party_index = {}
        mock.defending_party_indexes = set()
        mock._complete_current_turn = Mock()

        self.assertTrue(mock._begin_cover_target_selection())
        self.assertIs(mock.phase, BattleMockPhase.COVER_TARGET)
        self.assertEqual(mock.selectable_party_target_indexes, (0, 1))
        self.assertEqual(mock.selected_party_target_index, 1)
        self.assertFalse(mock.command_cursor.active)

        self.assertTrue(mock._confirm_cover_target_selection())
        self.assertEqual(mock.cover_target_by_party_index, {0: 1})
        self.assertEqual(mock.defending_party_indexes, {0})
        self.assertIs(mock.selected_command, BattleCommand.COVER)
        mock._complete_current_turn.assert_called_once_with()

    def test_covering_self_uses_defend_instead(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.active_party_index = 0
        mock.selected_party_target_index = 0
        mock.selectable_party_target_indexes = (0, 1)
        mock.last_cover_target_by_party_index = {}
        mock._begin_defense = Mock(return_value=True)

        self.assertTrue(mock._confirm_cover_target_selection())

        self.assertEqual(mock.last_cover_target_by_party_index, {0: 0})
        mock._begin_defense.assert_called_once_with()

    def test_spell_command_opens_spell_selection(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.COMMAND
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            confirm=InputButton(triggered=True, held=True)
        )
        mock.command_cursor = Mock(selected_key="spell")
        mock.command_window = Mock(is_closed=False, is_open=True)
        mock.selected_command = None
        mock._begin_spell_selection = Mock(return_value=True)
        mock._complete_current_turn = Mock()

        mock.update()

        mock._begin_spell_selection.assert_called_once_with()
        mock._complete_current_turn.assert_not_called()
        mock.command_window.update.assert_called_once_with(None)

    def test_menu_input_restarts_the_mock_from_any_phase(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.SPELL
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            menu=InputButton(triggered=True, held=True)
        )
        mock._restart_battle_mock = Mock()

        mock.update()

        mock._restart_battle_mock.assert_called_once_with()

    def test_battle_bgm_restarts_from_the_beginning_for_each_mock_reset(
        self,
    ) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.bgm = Mock()
        mock.monsters = (SimpleNamespace(key="Giant Spider"),)
        mock.monster_records_by_key = {"Giant Spider": {"is_boss": 0}}

        mock._restart_battle_bgm()

        mock.bgm.stop.assert_called_once_with()
        mock.bgm.set_fade_rate.assert_called_once_with(1.0)
        mock.bgm.play.assert_called_once_with(BATTLE_BGM_ID)

    def test_timeline_animation_finishes_interrupt_then_readies_new_head(
        self,
    ) -> None:
        actors = tuple(SimpleNamespace(agility=50) for _ in range(7))
        order = TimelineOrder(
            tuple(
                TimelineEntry(actor, 50, gauge)
                for actor, gauge in zip(actors, (64, 58, 52, 44, 38, 32, 26))
            )
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock._timeline_order = order
        mock.timeline = order.actors
        mock.timeline_advance = complete_timeline_action(
            order,
            current_agility=50,
            visible_count=TIMELINE_VISIBLE_ENTRY_COUNT,
        )
        mock.timeline_animation_phase = TimelineAnimationPhase.DROP
        mock.timeline_animation_frame = 0
        mock.command_window = Mock()
        mock._activate_timeline_head = Mock()

        for _frame in range(TIMELINE_ANIMATION_FRAME_COUNT + 1):
            mock._update_timeline_animation()
        self.assertIs(mock.timeline_animation_phase, TimelineAnimationPhase.SLIDE)

        for _frame in range(TIMELINE_ANIMATION_FRAME_COUNT + 1):
            mock._update_timeline_animation()
        self.assertIs(
            mock.timeline_animation_phase,
            TimelineAnimationPhase.INTERRUPT,
        )

        interrupt_frames = mock._timeline_interrupt_frame_count()
        for _frame in range(interrupt_frames + 1):
            mock._update_timeline_animation()

        self.assertIsNone(mock.timeline_animation_phase)
        self.assertEqual(mock.timeline, (actors[1], actors[2], actors[0], *actors[3:]))
        self.assertEqual(mock._timeline_order.entries[0].gauge, 64.0)
        mock._activate_timeline_head.assert_called_once_with()

    def test_active_member_cursor_stays_fixed_while_the_sprite_floats(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.active_party_index = 1
        mock.active_party_cursor_frame = 0
        mock.party_visuals = tuple(
            SimpleNamespace(
                member=SimpleNamespace(formation_row=FormationRow.FRONT),
                battle_sprite=index,
            )
            for index in range(2)
        )
        mock.character_sprites = object()
        mock.phase = BattleMockPhase.COMMAND
        mock.palette_shifter = Mock()
        mock.palette_shifter.shifted.side_effect = lambda _name: nullcontext()

        for offset in (0, 2):
            with self.subTest(floating_offset=offset):
                mock._party_floating_offset = Mock(return_value=offset)
                with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
                    mock._draw_party()

                mock.palette_shifter.shifted.assert_called_with(ACTIVE_PARTY_CURSOR_PALETTE)
                self.assertEqual(blt.call_args_list, [
                    _character_shadow_call(156, 80),
                    call(156, 64 - offset, mock.character_sprites, 0, 0, 16, 32, 1),
                    _character_shadow_call(160, 108),
                    call(160, 92 - offset, mock.character_sprites, 0, 32, 16, 32, 1),
                    call(152, 92, 0, 0, 128, 8, 8, 1),
                    call(176, 92, 0, 8, 128, 8, 8, 1),
                    call(152, 116, 0, 0, 136, 8, 8, 1),
                    call(176, 116, 0, 8, 136, 8, 8, 1),
                ])

    def test_active_party_cursor_pulses_without_disappearing_and_resets_after_input(
        self,
    ) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.active_party_index = 0
        mock.active_party_cursor_frame = 0
        mock.phase = BattleMockPhase.COMMAND
        mock._party_draw_position = Mock(return_value=(156, 64))
        colors = [0x000000, 0xFF0080, 0x888888]
        mock.palette_shifter = PaletteShifter(colors=colors, remap=Mock())
        mock._sync_active_party_cursor_palette()
        cursor_colors = []

        for frame in range(ACTIVE_PARTY_CURSOR_CYCLE_FRAME_COUNT):
            with self.subTest(frame=frame):
                with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
                    mock._draw_active_party_cursor()
                self.assertEqual(blt.call_count, 4)
                cursor_colors.append(colors[-1])
                self.assertEqual(mock.active_party_cursor_frame, frame)
                mock._update_active_party_cursor()
        self.assertEqual(mock.active_party_cursor_frame, 0)

        self.assertEqual(cursor_colors[0], 0x888888)
        self.assertEqual(cursor_colors[ACTIVE_PARTY_CURSOR_CYCLE_FRAME_COUNT // 2], 0xC3C3C3)
        self.assertLess(cursor_colors[0], cursor_colors[22])
        self.assertLess(cursor_colors[22], cursor_colors[45])
        self.assertEqual(cursor_colors[22], cursor_colors[-22])
        self.assertEqual(colors[-1], 0x888888)
        self.assertEqual(colors[:3], [0x000000, 0xFF0080, 0x888888])

        mock.active_party_cursor_frame = ACTIVE_PARTY_CURSOR_CYCLE_FRAME_COUNT // 2
        mock.phase = BattleMockPhase.TIMELINE
        mock._update_active_party_cursor()
        self.assertEqual(mock.active_party_cursor_frame, 0)
        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_active_party_cursor()
        blt.assert_not_called()

    def test_active_party_cursor_ends_when_command_input_is_complete(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.active_party_index = 0

        for phase in (
            BattleMockPhase.COMMAND,
            BattleMockPhase.ITEM,
            BattleMockPhase.SPELL,
            BattleMockPhase.TARGET,
            BattleMockPhase.COVER_TARGET,
            BattleMockPhase.ESCAPE_CONFIRMATION,
        ):
            mock.phase = phase
            self.assertTrue(mock._active_party_cursor_is_visible())

        for phase in (
            BattleMockPhase.INITIAL,
            BattleMockPhase.ENTRANCE,
            BattleMockPhase.FORMATION,
            BattleMockPhase.MONSTER_DEATH,
            BattleMockPhase.DEFEAT_MESSAGE,
            BattleMockPhase.TIMELINE,
            BattleMockPhase.MONSTER_ACTION,
            BattleMockPhase.ESCAPE_MEMBER,
            BattleMockPhase.ESCAPE_MESSAGE,
            BattleMockPhase.ESCAPE,
        ):
            mock.phase = phase
            self.assertFalse(mock._active_party_cursor_is_visible())

    def test_timeline_displays_six_entries_and_brings_seventh_into_view(
        self,
    ) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.COMMAND
        mock.timeline = tuple(
            SimpleNamespace(icon_x=index * 16, icon_y=0)
            for index in range(8)
        )
        order = TimelineOrder(
            tuple(
                TimelineEntry(entry, 10, 64.0 - index * 4)
                for index, entry in enumerate(mock.timeline)
            )
        )
        mock.timeline_advance = complete_timeline_action(
            order,
            current_agility=10,
            visible_count=TIMELINE_VISIBLE_ENTRY_COUNT,
        )
        mock.timeline_animation_phase = TimelineAnimationPhase.DROP
        mock.timeline_animation_frame = TIMELINE_ANIMATION_FRAME_COUNT // 2

        with (
            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
            patch("tools.screen_mocks.battle.pyxel.rect"),
        ):
            mock._draw_timeline()

        icon_calls = blt.call_args_list
        self.assertEqual(len(icon_calls), TIMELINE_VISIBLE_ENTRY_COUNT)
        self.assertEqual(icon_calls[0].args[:2], (70, 225))
        self.assertEqual(icon_calls[1].args[:2], (90, 220))

        mock.timeline_animation_phase = TimelineAnimationPhase.SLIDE
        with (
            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
            patch("tools.screen_mocks.battle.pyxel.rect"),
        ):
            mock._draw_timeline()

        self.assertEqual(
            [draw_call.args[:2] for draw_call in blt.call_args_list],
            [
                (80, 220),
                (100, 220),
                (120, 220),
                (140, 220),
                (160, 220),
                (213, 220),
            ],
        )
        self.assertEqual(blt.call_args_list[-1].args[3], 96)

        mock.timeline_animation_phase = None
        mock.timeline = mock.timeline_advance.after.actors
        with (
            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
            patch("tools.screen_mocks.battle.pyxel.rect"),
        ):
            mock._draw_timeline()

        self.assertEqual(
            [draw_call.args[:2] for draw_call in blt.call_args_list[:-1]],
            [(70 + index * 20, 220) for index in range(6)],
        )
        self.assertEqual(len(blt.call_args_list), TIMELINE_VISIBLE_ENTRY_COUNT + 1)

    def test_timeline_interrupt_cascades_by_collision_and_drops_overflow(self) -> None:
        actors = tuple(
            SimpleNamespace(icon_x=index * 16, icon_y=0)
            for index in range(7)
        )
        order = TimelineOrder(
            tuple(
                TimelineEntry(actor, 50, gauge)
                for actor, gauge in zip(actors, (64, 58, 52, 44, 38, 32, 26))
            )
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.timeline_advance = complete_timeline_action(
            order,
            current_agility=50,
            visible_count=TIMELINE_VISIBLE_ENTRY_COUNT,
        )
        mock.phase = BattleMockPhase.TIMELINE
        mock.timeline_animation_phase = TimelineAnimationPhase.INTERRUPT

        first_collision_frame = mock._timeline_interrupt_collision_frame(2)
        self.assertEqual(first_collision_frame, 1)
        mock.timeline_animation_frame = first_collision_frame + 1
        with (
            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
            patch("tools.screen_mocks.battle.pyxel.rect"),
        ):
            mock._draw_timeline()

        # The first displaced icon has moved far enough for its 16x16 rectangle
        # to overlap the next icon; that neighbor begins moving on the next frame.
        self.assertEqual(blt.call_args_list[2].args[:2], (115, 220))
        self.assertEqual(blt.call_args_list[3].args[:2], (130, 220))

        mock.timeline_animation_frame = mock._timeline_interrupt_frame_count()
        with (
            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
            patch("tools.screen_mocks.battle.pyxel.rect"),
        ):
            mock._draw_timeline()

        self.assertEqual(
            [draw_call.args[:2] for draw_call in blt.call_args_list],
            [
                (70, 220),
                (90, 220),
                (130, 220),
                (150, 220),
                (170, 220),
                (SCREEN_WIDTH + 16, SCREEN_HEIGHT + 16),
                (110, 220),
            ],
        )
        self.assertEqual(
            mock._timeline_interrupt_frame_count(),
            first_collision_frame
            + 3
            + TIMELINE_INTERRUPT_OVERFLOW_FRAME_COUNT,
        )
        self.assertEqual(TIMELINE_INTERRUPT_ENTRY_FRAME_COUNT, 4)
        self.assertEqual(TIMELINE_INTERRUPT_SLIDE_FRAME_COUNT, 4)

    def test_timeline_collision_uses_overlapping_sixteen_pixel_rectangles(
        self,
    ) -> None:
        collision = BattleScreenMock._timeline_icons_collide

        self.assertFalse(collision(70, 220, 86, 220))
        self.assertTrue(collision(70, 220, 85, 220))
        self.assertFalse(collision(70, 220, 70, 236))
        self.assertTrue(collision(70, 220, 70, 235))

    def test_timeline_enters_from_right_with_two_frame_stagger(self) -> None:
        self.assertEqual(TIMELINE_ENTRANCE_FRAME_COUNT, 10)
        self.assertEqual(TIMELINE_ENTRANCE_STAGGER_FRAME_COUNT, 2)
        self.assertEqual(TIMELINE_ENTRANCE_COMPLETE_FRAME, 20)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.ENTRANCE
        mock.timeline = tuple(
            SimpleNamespace(icon_x=index * 16, icon_y=0)
            for index in range(8)
        )
        mock.timeline_animation_phase = None

        mock.entrance_animation_frame = 0
        with (
            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
            patch("tools.screen_mocks.battle.pyxel.rect"),
        ):
            mock._draw_timeline()
        self.assertEqual(
            [entry.args[:2] for entry in blt.call_args_list],
            [(256, 220)],
        )

        mock.entrance_animation_frame = 2
        with (
            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
            patch("tools.screen_mocks.battle.pyxel.rect"),
        ):
            mock._draw_timeline()
        self.assertEqual(len(blt.call_args_list), 2)
        self.assertEqual(blt.call_args_list[-1].args[:2], (256, 220))

        mock.entrance_animation_frame = TIMELINE_ENTRANCE_COMPLETE_FRAME
        with (
            patch("tools.screen_mocks.battle.pyxel.blt") as blt,
            patch("tools.screen_mocks.battle.pyxel.rect"),
        ):
            mock._draw_timeline()
        self.assertEqual(
            [entry.args[:2] for entry in blt.call_args_list],
            [(70 + index * 20, 220) for index in range(6)],
        )

    def test_monster_blink_uses_da2_six_frame_visibility_cycle(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        image = object()
        mock.monsters = (
            SimpleNamespace(
                key="Giant Spider",
                width=64,
                height=64,
                is_alive=True,
                shadow=1,
            ),
        )
        mock.monster_images = {"Giant Spider": image}
        mock.monster_shadow = object()
        mock.blinking_monster_index = 0
        mock.phase = BattleMockPhase.MONSTER_ACTION

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock.monster_blink_frames_remaining = MONSTER_BLINK_FRAME_COUNT
            mock._draw_monsters()
            blt.assert_not_called()

            mock.monster_blink_frames_remaining = 5
            mock._draw_monsters()
            self.assertEqual(
                blt.call_args_list,
                [
                    call(4, 108, mock.monster_shadow, 0, 0, 64, 5, 1),
                    call(4, 46, image, 0, 0, 64, 64, 1),
                ],
            )

    def test_front_monster_attacks_only_a_living_front_party_member(self) -> None:
        actor = BattleMockMonster(
            key="Giant Spider",
            names={"name_en": "Giant Spider"},
            image_id="1",
            width=64,
            height=64,
            icon_x=0,
            icon_y=0,
            is_front_row=True,
            state=MonsterBattleState(max_hp=2),
            agility=12,
            combat_stats=MonsterCombatStats(
                attack=20,
                hit=100,
                defense=0,
                evasion=0,
            ),
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.command_window = Mock()
        mock.timeline = (actor,)
        mock.party = (
            SimpleNamespace(hp=0, formation_row=FormationRow.FRONT),
            SimpleNamespace(hp=30, formation_row=FormationRow.BACK, resistances=frozenset()),
            SimpleNamespace(
                hp=30,
                formation_row=FormationRow.FRONT,
                resistances=frozenset(),
                battle_stats=SimpleNamespace(defense=5, evasion=10),
            ),
        )
        mock.monster_blink_frames_remaining = 1
        mock.monster_attack_target_index = None
        mock.monster_attack_damage = None
        mock.monster_attack_animation_frame = 0
        mock.defending_party_indexes = set()
        mock._start_timeline_animation = Mock()

        with (
            patch("tools.screen_mocks.battle.random.choice", return_value=2) as choice,
            patch("tools.screen_mocks.battle.random.randint", return_value=15) as randint,
            patch("scenes.battle.play_se") as play_se,
        ):
            mock._update_monster_action()

        choice.assert_called_once_with((2,))
        randint.assert_called_once_with(0, 99)
        play_se.assert_called_once()
        self.assertEqual(mock.monster_attack_target_index, 2)
        self.assertEqual(mock.monster_attack_damage, 16)
        self.assertEqual(mock.monster_attack_animation_frame, 0)
        mock._start_timeline_animation.assert_not_called()

        mock.monster_attack_target_index = None
        mock.monster_attack_damage = None
        with (
            patch("tools.screen_mocks.battle.random.choice", return_value=2),
            patch("tools.screen_mocks.battle.random.randint", return_value=99),
            patch("scenes.battle.play_se") as play_se,
        ):
            mock._update_monster_action()

        self.assertEqual(mock.monster_attack_damage, 0)
        play_se.assert_not_called()

    def test_defending_member_gets_da2_guard_effect_against_monster_attack(
        self,
    ) -> None:
        actor = BattleMockMonster(
            key="Giant Spider",
            names={"name_en": "Giant Spider"},
            image_id="1",
            width=64,
            height=64,
            icon_x=0,
            icon_y=0,
            is_front_row=True,
            state=MonsterBattleState(max_hp=2),
            agility=20,
            combat_stats=MonsterCombatStats(
                attack=100,
                hit=100,
                defense=0,
                evasion=0,
            ),
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.command_window = Mock()
        mock.timeline = (actor,)
        mock.party = (
            SimpleNamespace(
                hp=30,
                formation_row=FormationRow.FRONT,
                resistances=frozenset(),
                battle_stats=SimpleNamespace(defense=0, evasion=0),
            ),
        )
        mock.monster_blink_frames_remaining = 1
        mock.monster_attack_target_index = None
        mock.monster_attack_damage = None
        mock.monster_attack_animation_frame = 0
        mock.defending_party_indexes = {0}
        mock._start_timeline_animation = Mock()

        with (
            patch("tools.screen_mocks.battle.random.choice", return_value=0),
            patch("tools.screen_mocks.battle.random.randint", return_value=75),
            patch("scenes.battle.play_se") as play_se,
        ):
            mock._update_monster_action()

        self.assertEqual(mock.monster_attack_damage, 45)
        play_se.assert_called_once()

    def test_manual_cover_redirects_a_physical_attack_with_guard(self) -> None:
        actor = SimpleNamespace(
            combat_stats=SimpleNamespace(hit=90),
            effective_agility=12,
            intelligence=0,
            special_actions=(),
        )
        coverer = SimpleNamespace(
            hp=100,
            max_hp=100,
            paralyzed=False,
            sleeping=0,
            confused=0,
            battle_stats=SimpleNamespace(defense=17, evasion=8),
        )
        protected = SimpleNamespace(
            hp=100,
            max_hp=100,
            battle_stats=SimpleNamespace(defense=3, evasion=2),
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (coverer, protected)
        mock.cover_target_by_party_index = {0: 1}
        mock.defending_party_indexes = {0}
        mock.focused_target_by_party_index = {}
        mock.hidden_party_indexes = set()
        mock._active_party_indexes = Mock(return_value=(0, 1))
        result = SimpleNamespace(hit=True, damage=20)

        with (
            patch("tools.screen_mocks.battle.random.choice", return_value=1),
            patch("tools.screen_mocks.battle.random.randint", return_value=5),
            patch(
                "scenes.battle.resolve_physical_attack",
                return_value=result,
            ) as resolve,
        ):
            target_index, resolved = mock._resolve_monster_attack(
                actor,
                (0, 1),
                attack=50,
            )

        self.assertEqual(target_index, 0)
        self.assertIs(resolved, result)
        self.assertEqual(mock.protected_party_index, 1)
        self.assertEqual(mock.covering_party_index, 0)
        self.assertEqual(resolve.call_args.kwargs["target_defense"], 17)
        self.assertTrue(resolve.call_args.kwargs["target_defending"])

    def test_cover_skill_automatically_protects_an_ally_in_crisis(self) -> None:
        actor = SimpleNamespace(
            combat_stats=SimpleNamespace(hit=90),
            effective_agility=12,
            intelligence=0,
            special_actions=(),
        )
        coverer = SimpleNamespace(
            hp=26,
            max_hp=100,
            paralyzed=False,
            sleeping=0,
            confused=0,
            has_skill=lambda key: key == "Cover",
            battle_stats=SimpleNamespace(defense=17, evasion=8),
        )
        protected = SimpleNamespace(
            hp=25,
            max_hp=100,
            sleeping=0,
            paralyzed=False,
            battle_stats=SimpleNamespace(defense=3, evasion=2),
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (coverer, protected)
        mock.cover_target_by_party_index = {}
        mock.defending_party_indexes = set()
        mock.focused_target_by_party_index = {}
        mock.hidden_party_indexes = set()
        mock._active_party_indexes = Mock(return_value=(0, 1))
        result = SimpleNamespace(hit=True, damage=20)

        with (
            patch("tools.screen_mocks.battle.random.choice", return_value=1),
            patch("tools.screen_mocks.battle.random.randint", return_value=5),
            patch(
                "scenes.battle.resolve_physical_attack",
                return_value=result,
            ) as resolve,
        ):
            target_index, _resolved = mock._resolve_monster_attack(
                actor,
                (0, 1),
                attack=50,
            )

        self.assertEqual(target_index, 0)
        self.assertFalse(resolve.call_args.kwargs["target_defending"])

    def test_automatic_cover_requires_a_healthy_actionable_coverer(self) -> None:
        protected = SimpleNamespace(
            hp=25,
            max_hp=100,
            sleeping=0,
            paralyzed=False,
        )
        for field, value in (
            ("hp", 25),
            ("sleeping", 1),
            ("paralyzed", True),
            ("confused", 1),
        ):
            with self.subTest(field=field):
                coverer = SimpleNamespace(
                    hp=100,
                    max_hp=100,
                    sleeping=0,
                    paralyzed=False,
                    confused=0,
                    has_skill=lambda key: key == "Cover",
                )
                setattr(coverer, field, value)
                mock = BattleScreenMock.__new__(BattleScreenMock)
                mock.party = (coverer, protected)
                mock.cover_target_by_party_index = {}
                mock._active_party_indexes = Mock(return_value=(0, 1))

                self.assertEqual(mock._covering_member_index(1), 1)

    def test_coverer_moves_beside_the_protected_member_and_uses_guard_on_miss(
        self,
    ) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (SimpleNamespace(hp=30), SimpleNamespace(hp=30))
        mock.phase = BattleMockPhase.MONSTER_ACTION
        mock.covering_party_index = 0
        mock.protected_party_index = 1
        mock.monster_attack_target_index = 0
        mock.monster_attack_damage = 0
        mock._party_sprite_x = Mock(side_effect=lambda index: 156 + index * 4)

        self.assertEqual(
            mock._party_draw_position(0),
            (160 - 26, PARTY_SPRITE_Y[1]),
        )
        self.assertEqual(mock._party_sprite_source_x(0), DEFEND_SPRITE_SOURCE_X)

        mock.monster_attack_damage = 10
        self.assertEqual(
            mock._party_sprite_source_x(0),
            MONSTER_DAMAGE_SPRITE_SOURCE_X,
        )

    def test_focusing_member_cannot_evade_monster_attack(self) -> None:
        actor = BattleMockMonster(
            key="Giant Spider",
            names={"name_en": "Giant Spider"},
            image_id="1",
            width=64,
            height=64,
            icon_x=0,
            icon_y=0,
            is_front_row=True,
            state=MonsterBattleState(max_hp=2),
            agility=20,
            combat_stats=MonsterCombatStats(
                attack=20,
                hit=0,
                defense=0,
                evasion=0,
            ),
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.command_window = Mock()
        mock.timeline = (actor,)
        mock.party = (
            SimpleNamespace(
                hp=30,
                formation_row=FormationRow.FRONT,
                resistances=frozenset(),
                battle_stats=SimpleNamespace(defense=0, evasion=100),
            ),
        )
        mock.monster_blink_frames_remaining = 1
        mock.monster_attack_target_index = None
        mock.monster_attack_damage = None
        mock.monster_attack_animation_frame = 0
        mock.defending_party_indexes = set()
        mock.focused_target_by_party_index = {0: 0}
        mock._start_timeline_animation = Mock()
        result = SimpleNamespace(hit=True, damage=10)

        with (
            patch("tools.screen_mocks.battle.random.choice", return_value=0),
            patch("tools.screen_mocks.battle.random.randint", return_value=99),
            patch(
                "scenes.battle.resolve_physical_attack",
                return_value=result,
            ) as resolve,
            patch("scenes.battle.play_se"),
        ):
            mock._update_monster_action()

        self.assertTrue(resolve.call_args.kwargs["target_unable_to_evade"])

    def test_monster_can_critical_a_sleeping_member(self) -> None:
        actor = BattleMockMonster(
            key="Giant Spider",
            names={"name_en": "Giant Spider"},
            image_id="1",
            width=64,
            height=64,
            icon_x=0,
            icon_y=0,
            is_front_row=True,
            state=MonsterBattleState(max_hp=2),
            agility=20,
            combat_stats=MonsterCombatStats(20, 100, 0, 0),
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.command_window = Mock()
        mock.timeline = (actor,)
        mock.party = (
            SimpleNamespace(
                hp=30,
                sleeping=2,
                formation_row=FormationRow.FRONT,
                resistances=frozenset(),
                battle_stats=SimpleNamespace(defense=0, evasion=100),
            ),
        )
        mock.monster_blink_frames_remaining = 1
        mock.monster_attack_target_index = None
        mock.monster_attack_damage = None
        mock.monster_attack_animation_frame = 0
        mock.defending_party_indexes = set()
        mock.focused_target_by_party_index = {}
        mock._start_timeline_animation = Mock()
        result = SimpleNamespace(hit=True, damage=40, critical=True)

        with (
            patch("tools.screen_mocks.battle.random.choice", return_value=0),
            patch(
                "tools.screen_mocks.battle.random.randint",
                side_effect=(99, 19),
            ) as randint,
            patch(
                "scenes.battle.resolve_physical_attack",
                return_value=result,
            ) as resolve,
            patch("scenes.battle.play_se"),
        ):
            mock._update_monster_action()

        self.assertTrue(resolve.call_args.kwargs["target_incapacitated"])
        self.assertFalse(resolve.call_args.kwargs["target_unable_to_evade"])
        self.assertEqual(resolve.call_args.kwargs["critical_roll"], 19)
        self.assertTrue(mock.monster_attack_critical)
        self.assertEqual(randint.call_args_list, [call(0, 99), call(0, 99)])

    def test_rear_monster_selects_idle_without_counting_an_action(self) -> None:
        actor = BattleMockMonster(
            key="Giant Spider",
            names={"name_en": "Giant Spider"},
            image_id="1",
            width=64,
            height=64,
            icon_x=0,
            icon_y=0,
            is_front_row=False,
            state=MonsterBattleState(max_hp=2),
            agility=12,
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (actor,)
        mock.command_window = Mock()
        mock.timeline = (actor,)
        mock.party = (
            SimpleNamespace(hp=30, formation_row=FormationRow.FRONT),
        )
        mock.command_cursor = Mock()
        mock._remove_defeated_party_from_timeline = Mock()
        mock._party_is_defeated = Mock(return_value=False)
        mock._refresh_party_text_colors = Mock()
        mock._start_timeline_animation = Mock()

        mock._activate_timeline_head()

        self.assertEqual(mock.blinking_monster_index, 0)
        self.assertEqual(
            mock.monster_blink_frames_remaining,
            MONSTER_BLINK_FRAME_COUNT,
        )
        mock._start_timeline_animation.assert_not_called()

        mock.monster_blink_frames_remaining = 1
        mock.progression = Mock()
        mock._select_monster_action = Mock(return_value=MonsterAction.IDLE)
        mock._update_monster_action()

        self.assertIsNone(mock.monster_action)
        mock.progression.record_enemy_action.assert_not_called()
        mock._start_timeline_animation.assert_called_once_with()

    def test_sleeping_monster_loses_one_turn_without_attacking(self) -> None:
        actor = _damage_test_monster()
        actor.state.apply_sleep(2)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (actor,)
        mock.timeline = (actor,)
        mock.party = (
            SimpleNamespace(hp=30, formation_row=FormationRow.FRONT),
        )
        mock.party_visuals = (
            SimpleNamespace(member=mock.party[0]),
        )
        mock.escaped_party_indexes = set()
        mock.temporary_front_party_indexes = set()
        mock.command_cursor = Mock()
        mock.command_window = Mock()
        mock._start_timeline_animation = Mock()

        mock._activate_timeline_head()

        self.assertEqual(actor.state.sleeping, 1)
        self.assertIsNone(mock.blinking_monster_index)
        self.assertEqual(mock.monster_blink_frames_remaining, 0)
        mock._start_timeline_animation.assert_called_once_with()

    def test_confused_monster_returns_to_ai_on_the_turn_confusion_expires(self) -> None:
        actor = _damage_test_monster()
        actor.state.apply_confusion(2)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (actor,)
        mock.timeline = (actor,)
        mock.party = (
            SimpleNamespace(hp=30, formation_row=FormationRow.FRONT),
        )
        mock.party_visuals = (
            SimpleNamespace(member=mock.party[0]),
        )
        mock.escaped_party_indexes = set()
        mock.temporary_front_party_indexes = set()
        mock.command_cursor = Mock()
        mock.command_window = Mock()
        mock._begin_confused_monster_action = Mock(return_value=True)
        mock._select_monster_action = Mock(return_value=MonsterAction.ATTACK)
        mock._begin_standard_monster_attack = Mock()
        mock._refresh_party_text_colors = Mock()

        mock._activate_timeline_head()

        self.assertEqual(actor.state.confused, 1)
        self.assertIs(mock.phase, BattleMockPhase.MONSTER_ACTION)
        self.assertEqual(mock.blinking_monster_index, 0)
        self.assertEqual(
            mock.monster_blink_frames_remaining,
            MONSTER_BLINK_FRAME_COUNT,
        )
        self.assertTrue(mock.monster_confused_action_pending)
        mock._begin_confused_monster_action.assert_not_called()
        mock._select_monster_action.assert_not_called()

        mock.monster_blink_frames_remaining = 1
        mock.progression = Mock()
        mock._update_monster_action()

        self.assertIsNone(mock.blinking_monster_index)
        self.assertFalse(mock.monster_confused_action_pending)
        mock.progression.record_enemy_action.assert_called_once_with(0)
        mock._begin_confused_monster_action.assert_called_once_with(actor)
        mock._select_monster_action.assert_not_called()

        mock._activate_timeline_head()
        self.assertEqual(actor.state.confused, 0)
        self.assertFalse(mock.monster_confused_action_pending)
        mock.monster_blink_frames_remaining = 1
        mock._update_monster_action()

        mock._begin_confused_monster_action.assert_called_once_with(actor)
        mock._select_monster_action.assert_called_once_with(actor)
        mock._begin_standard_monster_attack.assert_called_once_with(actor)

    def test_confused_monster_targets_another_living_monster(self) -> None:
        actor = _damage_test_monster()
        target = _damage_test_monster()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (actor, target)
        mock.phase = BattleMockPhase.MONSTER_ACTION

        with (
            patch("scenes.battle.random.choice", return_value=1),
            patch("scenes.battle.random.randint", return_value=0),
        ):
            self.assertTrue(mock._begin_confused_monster_action(actor))

        assert mock.action_presentation is not None
        result = mock.action_presentation.monster_physical_results[0]
        self.assertEqual(result.target_side, "enemy")
        self.assertEqual(result.target_index, 1)
        self.assertEqual(result.effect_row, CONFUSED_MONSTER_ATTACK_EFFECT_ROW)
        self.assertEqual(
            mock.action_presentation.post_effect_wait_frame_count,
            ATTACK_HIT_FRAME_COUNT + 1,
        )
        self.assertIs(mock.phase, BattleMockPhase.ACTION_PRESENTATION)

    def test_confused_monster_attack_draws_rod_wand_impact(self) -> None:
        actor = _damage_test_monster()
        actor.combat_stats = replace(actor.combat_stats, hit=100)
        target = _damage_test_monster()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (actor, target)
        mock.phase = BattleMockPhase.MONSTER_ACTION

        with (
            patch("scenes.battle.random.choice", return_value=1),
            patch("scenes.battle.random.randint", return_value=0),
        ):
            self.assertTrue(mock._begin_confused_monster_action(actor))

        assert mock.action_presentation is not None
        mock.action_presentation.elapsed_frame = (
            mock.action_presentation.result_start_frame
            + ATTACK_HIT_PATTERN_FRAME_COUNT
        )
        mock.attack_effect_image = object()
        mock._spell_effect_anchor = Mock(return_value=(40, 50))

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_monster_physical_effects()

        blt.assert_called_once_with(
            8,
            26,
            mock.attack_effect_image,
            ATTACK_EFFECT_CELL_SIZE,
            CONFUSED_MONSTER_ATTACK_EFFECT_ROW * ATTACK_EFFECT_CELL_SIZE,
            ATTACK_EFFECT_CELL_SIZE,
            ATTACK_EFFECT_CELL_SIZE,
            1,
        )

    def test_poison_damage_precedes_a_sleeping_monsters_skipped_turn(self) -> None:
        actor = _damage_test_monster(
            hp=17,
            weaknesses=frozenset((ResistanceType.POISON,)),
        )
        actor.state.poisoned = True
        actor.state.apply_sleep(2)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (actor,)
        mock.timeline = (actor,)
        mock.party = (
            SimpleNamespace(hp=30, formation_row=FormationRow.FRONT),
        )
        mock.party_visuals = (
            SimpleNamespace(member=mock.party[0]),
        )
        mock.escaped_party_indexes = set()
        mock.temporary_front_party_indexes = set()
        mock.command_cursor = Mock()
        mock.command_window = Mock()
        mock.spell_damage_popups = []
        mock._monster_draw_x = Mock(return_value=4)
        mock._start_timeline_animation = Mock()

        mock._activate_timeline_head()

        self.assertEqual(actor.state.hp, 14)
        self.assertEqual(actor.state.sleeping, 1)
        self.assertEqual(mock.spell_damage_popups[0].damage, 3)
        mock._start_timeline_animation.assert_called_once_with()

    def test_lethal_poison_popup_shows_unclamped_calculated_damage(self) -> None:
        actor = _damage_test_monster(
            hp=17,
            weaknesses=frozenset((ResistanceType.POISON,)),
        )
        actor.state.hp = 1
        actor.state.poisoned = True
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (actor,)
        mock.spell_damage_popups = []
        mock.blinking_monster_index = None
        mock.monster_blink_frames_remaining = 0
        mock._monster_draw_x = Mock(return_value=4)
        mock._begin_monster_death = Mock(return_value=True)

        self.assertTrue(mock._apply_turn_start_hp_change(actor))

        self.assertEqual(actor.state.hp, 0)
        self.assertEqual(mock.spell_damage_popups[0].damage, 3)
        mock._begin_monster_death.assert_called_once_with(
            0,
            from_timeline_head=True,
        )

    def test_last_living_rear_member_is_temporarily_promoted_for_enemy_attack(
        self,
    ) -> None:
        actor = BattleMockMonster(
            key="Giant Spider",
            names={"name_en": "Giant Spider"},
            image_id="1",
            width=64,
            height=64,
            icon_x=0,
            icon_y=0,
            is_front_row=True,
            state=MonsterBattleState(max_hp=2),
            agility=12,
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (actor,)
        mock.command_window = Mock()
        mock.command_cursor = Mock()
        mock.timeline = (actor,)
        mock.party = (
            SimpleNamespace(hp=30, formation_row=FormationRow.BACK),
            SimpleNamespace(hp=0, formation_row=FormationRow.FRONT),
        )
        mock._remove_defeated_party_from_timeline = Mock()
        mock._party_is_defeated = Mock(return_value=False)
        mock._refresh_party_text_colors = Mock()
        mock._start_timeline_animation = Mock()

        mock._activate_timeline_head()

        self.assertEqual(mock.temporary_front_party_indexes, {0})
        self.assertIs(mock.party[0].formation_row, FormationRow.BACK)
        self.assertIs(mock.phase, BattleMockPhase.FORMATION)
        self.assertEqual(mock._party_draw_position(0), (172, 64))
        for _frame in range(FORMATION_MOVE_FRAME_COUNT):
            mock._update_formation_animation()
        self.assertEqual(mock.blinking_monster_index, 0)
        self.assertEqual(mock.monster_blink_frames_remaining, MONSTER_BLINK_FRAME_COUNT)
        mock._start_timeline_animation.assert_not_called()

    def test_monster_damage_is_applied_after_da2_length_animation(self) -> None:
        member = SimpleNamespace(hp=20, max_hp=30)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.command_window = Mock()
        mock.party = (member,)
        mock.monster_attack_target_index = 0
        mock.monster_attack_damage = 15
        mock.monster_attack_animation_frame = MONSTER_DAMAGE_FRAME_COUNT - 1
        mock._refresh_party_hp_text = Mock()
        mock._start_timeline_animation = Mock()

        mock._update_monster_action()

        self.assertEqual(member.hp, 5)
        mock._refresh_party_hp_text.assert_called_once_with(0)
        self.assertIsNone(mock.monster_attack_target_index)
        self.assertIsNone(mock.monster_attack_damage)
        mock._start_timeline_animation.assert_called_once_with()

    def test_dead_party_member_is_removed_before_their_timeline_turn(self) -> None:
        party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=("Fiora", "Cerion"),
            internal_level=MAX_INTERNAL_LEVEL,
        )
        party[0].hp = 0
        visuals = tuple(
            BattleMockCharacter(member, index * 16, 0, index)
            for index, member in enumerate(party)
        )
        monster = BattleMockMonster(
            key="monster",
            names={},
            image_id="0",
            width=64,
            height=64,
            icon_x=0,
            icon_y=16,
            is_front_row=True,
            state=MonsterBattleState(max_hp=10),
            agility=12,
        )
        order = TimelineOrder(
            (
                TimelineEntry(visuals[0], visuals[0].agility, 64.0),
                TimelineEntry(visuals[1], visuals[1].agility, 50.0),
                TimelineEntry(monster, monster.agility, 40.0),
            )
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party_visuals = visuals
        mock._timeline_order = order
        mock.timeline = order.actors
        mock.active_party_index = None
        mock.blinking_monster_index = None
        mock.monster_blink_frames_remaining = 0
        mock.escape_requested = False
        mock.escaped_party_indexes = set()
        mock.defending_party_indexes = set()
        mock.auto_battle_active = False
        mock.command_cursor = Mock()
        mock.command_window = Mock()
        mock._hide_command_guide = Mock()
        mock._refresh_command_options = Mock()
        mock._select_initial_member_command = Mock()
        mock._refresh_input_guide = Mock()
        mock._refresh_party_text_colors = Mock()
        mock._begin_defeat_message = Mock()

        mock._activate_timeline_head()

        self.assertNotIn(visuals[0], mock.timeline)
        self.assertIs(mock.timeline[0], visuals[1])
        self.assertIs(mock.phase, BattleMockPhase.FORMATION)
        for _frame in range(FORMATION_MOVE_FRAME_COUNT):
            mock._update_formation_animation()
        self.assertEqual(mock.active_party_index, 1)
        self.assertIs(mock.phase, BattleMockPhase.COMMAND)
        mock._begin_defeat_message.assert_not_called()

    def test_lethal_monster_attack_removes_last_member_and_begins_defeat(
        self,
    ) -> None:
        member = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=("Fiora",),
            internal_level=MAX_INTERNAL_LEVEL,
        )[0]
        member.hp = 1
        visual = BattleMockCharacter(member, 0, 0, 0)
        monster = BattleMockMonster(
            key="monster",
            names={},
            image_id="0",
            width=64,
            height=64,
            icon_x=0,
            icon_y=16,
            is_front_row=True,
            state=MonsterBattleState(max_hp=10),
            agility=12,
        )
        order = TimelineOrder(
            (
                TimelineEntry(monster, monster.agility, 64.0),
                TimelineEntry(visual, visual.agility, 50.0),
            )
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (member,)
        mock.party_visuals = (visual,)
        mock._timeline_order = order
        mock.timeline = order.actors
        mock.monster_attack_target_index = 0
        mock.monster_attack_damage = 1
        mock.monster_attack_animation_frame = MONSTER_DAMAGE_FRAME_COUNT
        mock.defending_party_indexes = {0}
        mock.focused_target_by_party_index = {0: 0}
        mock._refresh_party_hp_text = Mock()
        mock._begin_defeat_message = Mock()
        mock._start_timeline_animation = Mock()

        mock._finish_monster_attack()

        self.assertTrue(member.is_dead)
        self.assertNotIn(visual, mock.timeline)
        self.assertEqual(mock.defending_party_indexes, set())
        self.assertEqual(mock.focused_target_by_party_index, {})
        mock._begin_defeat_message.assert_called_once_with()
        mock._start_timeline_animation.assert_not_called()

    def test_lethal_attack_on_last_front_promotes_living_rear_members(self) -> None:
        party = list(
            load_mock_party(
                load_mock_items(),
                load_mock_skills(),
                character_keys=("Fiora", "Cerion"),
                internal_level=MAX_INTERNAL_LEVEL,
            )
        )
        party[0].formation_row = FormationRow.FRONT
        party[1].formation_row = FormationRow.BACK
        party[0].hp = 1
        visuals = tuple(
            BattleMockCharacter(member, 0, 0, index)
            for index, member in enumerate(party)
        )
        monster = BattleMockMonster(
            key="monster",
            names={},
            image_id="0",
            width=64,
            height=64,
            icon_x=0,
            icon_y=16,
            is_front_row=True,
            state=MonsterBattleState(max_hp=10),
            agility=12,
        )
        order = TimelineOrder(
            (
                TimelineEntry(monster, monster.agility, 64.0),
                TimelineEntry(visuals[0], visuals[0].agility, 50.0),
                TimelineEntry(visuals[1], visuals[1].agility, 40.0),
            )
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = tuple(party)
        mock.party_visuals = visuals
        mock._timeline_order = order
        mock.timeline = order.actors
        mock.monster_attack_target_index = 0
        mock.monster_attack_damage = 1
        mock.monster_attack_animation_frame = MONSTER_DAMAGE_FRAME_COUNT
        mock.defending_party_indexes = set()
        mock.escaped_party_indexes = set()
        mock.temporary_front_party_indexes = set()
        mock.command_cursor = Mock()
        mock.command_window = Mock()
        mock._refresh_party_text_colors = Mock()
        mock._refresh_party_hp_text = Mock()
        mock._start_timeline_animation = Mock()

        mock._finish_monster_attack()

        self.assertTrue(party[0].is_dead)
        self.assertEqual(mock.temporary_front_party_indexes, {1})
        self.assertTrue(mock._party_member_is_front_row(1))
        self.assertIs(party[1].formation_row, FormationRow.BACK)
        self.assertIs(mock.phase, BattleMockPhase.FORMATION)
        self.assertEqual(mock._party_draw_position(1), (176, 92))
        mock.formation_animation_frame = FORMATION_MOVE_FRAME_COUNT // 2
        self.assertEqual(mock._party_draw_position(1), (168, 92))
        mock.formation_animation_frame = 0
        for _frame in range(FORMATION_MOVE_FRAME_COUNT):
            mock._update_formation_animation()
        mock._start_timeline_animation.assert_called_once_with()

    def test_defeat_message_uses_da2_text_then_reports_production_result(
        self,
    ) -> None:
        mock = BattleScene.__new__(BattleScene)
        mock._consumed_items = Counter()
        mock._broken_equipment = {}
        mock.phase = BattleMockPhase.MONSTER_ACTION
        mock.result = None
        mock.active_party_index = 0
        mock.blinking_monster_index = 0
        mock.monster_blink_frames_remaining = 1
        mock.timeline_animation_phase = TimelineAnimationPhase.DROP
        mock.timeline_animation_frame = 2
        mock.timeline_advance = object()
        mock.auto_battle_active = True
        mock.command_cursor = Mock(active=True)
        mock.command_window = Mock()
        mock.global_command_window = Mock()
        mock.target_cursor = Mock(active=True)
        mock.escape_cursor = Mock(active=True)
        mock.item_window = Mock()
        mock._close_spell_windows = Mock()
        mock._hide_command_guide = Mock()
        mock.battle_popup = BattleTimedPopup(frames_remaining=20)
        mock.battle_popup_window = Mock()
        mock.texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
        mock.localizer = Localizer(Language.JAPANESE)
        mock._refresh_party_text_colors = Mock()

        mock._begin_defeat_message()

        self.assertIs(mock.phase, BattleMockPhase.DEFEAT_MESSAGE)
        self.assertFalse(mock.battle_popup.visible)
        mock.battle_popup_window.add_text.assert_called_once_with(
            "ぜんめつした．．．",
            2,
            2,
        )
        mock._update_defeat_message(InputState())
        self.assertIsNone(mock.result)

        mock._update_defeat_message(
            InputState(confirm=InputButton(triggered=True, held=True))
        )

        self.assertIs(mock.result, BattleResult.DEFEAT)

    def test_defeat_refunds_only_items_used_in_that_battle(self) -> None:
        from systems import InventorySystem

        items = load_mock_items()
        potion = BattleItemCandidate(items["POTION"])
        ring = BattleItemCandidate(items["TELEPORT RING"], EquipmentSlot.ARM)
        scene = BattleScene.__new__(BattleScene)
        scene._consumed_items = Counter()
        scene._broken_equipment = {}
        scene.inventory_system = InventorySystem(items, {"POTION": 2, "MAGNIFIER": 1})
        scene.party = load_mock_party(items, load_mock_skills())
        scene.active_party_index = 1
        user = scene.party[1]
        user.equipment = user.equipment.replaced({EquipmentSlot.ARM: ring.item})
        original_equipment = user.equipment

        # A battle-start event can take inventory before the party acts.
        self.assertTrue(scene.inventory_system.remove("MAGNIFIER"))
        self.assertTrue(scene._commit_item_use(potion))
        self.assertTrue(scene._commit_item_use(potion))
        self.assertFalse(scene._commit_item_use(potion))
        self.assertTrue(scene._commit_item_use(ring))
        self.assertEqual(scene.inventory_system.quantity("POTION"), 0)
        self.assertIsNone(user.equipment.item_at(EquipmentSlot.ARM))

        scene._update_defeat_message(
            InputState(confirm=InputButton(triggered=True, held=True))
        )
        self.assertIs(scene.result, BattleResult.DEFEAT)
        self.assertEqual(dict(scene.inventory_system.quantities), {"POTION": 2})
        self.assertEqual(user.equipment, original_equipment)

        scene._complete_defeat()
        self.assertEqual(scene.inventory_system.quantity("POTION"), 2)

    def test_standalone_defeat_acknowledgement_restarts_fixture(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock._restart_battle_mock = Mock()

        mock._complete_defeat()

        mock._restart_battle_mock.assert_called_once_with()

    def test_defeat_message_window_stays_visible_while_waiting(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.DEFEAT_MESSAGE
        mock.windows = []
        mock.party_status_windows = []
        mock.monsters = ()
        mock.monster_name_windows = []
        mock.command_window = Mock(is_closed=True)
        mock.global_command_window = Mock(is_open=False, is_closed=True)
        mock.escape_message_window = Mock()
        mock.escape_started_message_window = Mock()
        mock.escape_choice_window = Mock()
        mock.battle_popup = BattleTimedPopup()
        mock.battle_popup_window = Mock()
        mock.action_popup_window = Mock()

        mock._draw_windows()

        mock.battle_popup_window.draw.assert_called_once_with()

    def test_surprise_prevention_window_stays_visible_while_waiting(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.SURPRISE_PREVENTED
        mock.windows = []
        mock.party_status_windows = []
        mock.monsters = ()
        mock.monster_name_windows = []
        mock.command_window = Mock(is_closed=True)
        mock.global_command_window = Mock(is_open=False, is_closed=True)
        mock.escape_message_window = Mock()
        mock.escape_started_message_window = Mock()
        mock.escape_choice_window = Mock()
        mock.battle_popup = BattleTimedPopup()
        mock.battle_popup_window = Mock()
        mock.action_popup_window = Mock()

        mock._draw_windows()

        mock.battle_popup_window.draw.assert_called_once_with()
        mock.action_popup_window.draw.assert_not_called()

    def test_monster_miss_uses_da2_length_without_reducing_hp(self) -> None:
        member, = load_mock_party(load_mock_items(), load_mock_skills(), character_keys=("Fiora",))
        member.hp = 20
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.command_window = Mock()
        mock.party = (member,)
        mock.progression = Mock()
        mock.monster_attack_target_index = 0
        mock.monster_attack_damage = 0
        mock.monster_attack_animation_frame = MONSTER_MISS_FRAME_COUNT - 1
        mock._refresh_party_hp_text = Mock()
        mock._start_timeline_animation = Mock()

        with patch("scenes.battle.play_se") as play_se:
            mock._update_monster_action()

        self.assertEqual(member.hp, 20)
        mock.progression.record_hp_growth_participation.assert_called_once_with(member)
        play_se.assert_not_called()
        mock._refresh_party_hp_text.assert_not_called()
        mock._start_timeline_animation.assert_called_once_with()

    def test_monster_damage_uses_sixth_party_pattern_and_da2_shake(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.character_sprites = object()
        mock.party_visuals = (
            SimpleNamespace(
                member=SimpleNamespace(formation_row=FormationRow.FRONT),
                battle_sprite=2,
            ),
        )
        mock.phase = BattleMockPhase.MONSTER_ACTION
        mock.active_party_index = None
        mock.monster_attack_target_index = 0
        mock.monster_attack_damage = 15
        mock.monster_attack_animation_frame = 0
        mock.defending_party_indexes = {0}

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_party()

        self.assertEqual(MONSTER_DAMAGE_SPRITE_SOURCE_X, 16 * 5)
        self.assertEqual(
            blt.call_args_list,
            [
                _character_shadow_call(164, 80),
                call(
                    164,
                    64,
                    mock.character_sprites,
                    MONSTER_DAMAGE_SPRITE_SOURCE_X,
                    64,
                    16,
                    32,
                    1,
                ),
            ],
        )

    def test_monster_damage_draws_bank_zero_digit_sprites(self) -> None:
        self.assertEqual(
            (DAMAGE_NUMBER_SPRITE_X, DAMAGE_NUMBER_SPRITE_Y),
            (128, 0),
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.MONSTER_ACTION
        mock.party_visuals = (
            SimpleNamespace(member=SimpleNamespace(formation_row=FormationRow.FRONT)),
        )
        mock.monster_attack_target_index = 0
        mock.monster_attack_damage = 15
        mock.monster_attack_animation_frame = 0

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_monster_attack_result()

        self.assertEqual(
            blt.call_args_list,
            [
                call(
                    162,
                    78,
                    0,
                    DAMAGE_NUMBER_SPRITE_X + 8,
                    DAMAGE_NUMBER_SPRITE_Y,
                    8,
                    8,
                    1,
                ),
                call(
                    170,
                    78,
                    0,
                    DAMAGE_NUMBER_SPRITE_X + 40,
                    DAMAGE_NUMBER_SPRITE_Y,
                    8,
                    8,
                    1,
                ),
            ],
        )

    def test_covered_damage_popup_uses_the_coverers_moved_position(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.MONSTER_ACTION
        mock.party_visuals = (
            SimpleNamespace(member=SimpleNamespace(formation_row=FormationRow.FRONT)),
            SimpleNamespace(member=SimpleNamespace(formation_row=FormationRow.FRONT)),
        )
        mock.monster_attack_target_index = 0
        mock.monster_attack_damage = 15
        mock.monster_attack_animation_frame = 0
        mock.covering_party_index = 0
        mock.protected_party_index = 1

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_monster_attack_result()

        cover_x = mock._party_sprite_x(1) - 26
        expected_y = PARTY_SPRITE_Y[1] + 14
        self.assertEqual(
            [entry.args[:2] for entry in blt.call_args_list],
            [
                (cover_x + 6, expected_y),
                (cover_x + 14, expected_y),
            ],
        )

    def test_monster_miss_draws_the_supplied_bank_zero_sprite(self) -> None:
        self.assertEqual(MISS_SPRITE_SOURCE_X, 208)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.MONSTER_ACTION
        mock.party_visuals = (
            SimpleNamespace(member=SimpleNamespace(formation_row=FormationRow.FRONT)),
        )
        mock.monster_attack_target_index = 0
        mock.monster_attack_damage = 0

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock.monster_attack_animation_frame = 0
            mock._draw_monster_attack_result()
            blt.assert_not_called()

            mock.monster_attack_animation_frame = 2
            mock._draw_monster_attack_result()

        blt.assert_called_once_with(
            162,
            80,
            0,
            MISS_SPRITE_SOURCE_X,
            DAMAGE_NUMBER_SPRITE_Y,
            MISS_SPRITE_WIDTH,
            8,
            1,
        )

    def test_unable_to_attack_keeps_attack_disabled_and_defend_on_the_right(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.command_window = Mock()
        self._mock_command_labels(mock)
        new_cursor = Mock()
        mock.command_window.set_cursor.return_value = new_cursor
        mock._active_member_command_options = Mock(
            return_value=(
                BattleCommandOption(BattleCommand.ATTACK, enabled=False),
                BattleCommandOption(BattleCommand.SPELL),
                BattleCommandOption(BattleCommand.AIM),
                BattleCommandOption(BattleCommand.DEFEND),
                BattleCommandOption(BattleCommand.ITEM),
                BattleCommandOption(BattleCommand.FORMATION),
            )
        )

        mock._refresh_command_options()

        self.assertEqual(
            mock.command_window.add_text.call_args_list,
            [
                call("こうげき", 4, 2, color=3),
                call("じゅもん", 4, 5),
                call("ねらう", 4, 8),
                call("ぼうぎょ", 18, 2),
                call("アイテム", 18, 5),
                call("こうたい", 18, 8),
            ],
        )
        targets = mock.command_window.set_cursor.call_args.args[0]
        self.assertEqual(
            [(target.key, target.x, target.y) for target in targets],
            [
                ("attack", 2, 2),
                ("spell", 2, 5),
                ("aim", 2, 8),
                ("defend", 16, 2),
                ("item", 16, 5),
                ("formation", 16, 8),
            ],
        )
        mock.command_window.clear_texts.assert_called_once_with()
        mock.command_window.clear_cursor.assert_called_once_with()
        self.assertIs(mock.command_cursor, new_cursor)

    def test_single_member_defend_uses_the_first_right_column_slot(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.command_window = Mock()
        self._mock_command_labels(mock)
        mock.command_window.set_cursor.return_value = Mock()
        mock._active_member_command_options = Mock(
            return_value=(
                BattleCommandOption(BattleCommand.ATTACK),
                BattleCommandOption(BattleCommand.SPELL),
                BattleCommandOption(BattleCommand.AIM),
                BattleCommandOption(BattleCommand.DEFEND),
                BattleCommandOption(BattleCommand.ITEM),
            )
        )

        mock._refresh_command_options()

        self.assertIn(
            call("ぼうぎょ", 18, 2),
            mock.command_window.add_text.call_args_list,
        )

    def test_disabled_formation_is_grey_but_cursor_selectable(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.command_window = Mock()
        self._mock_command_labels(mock)
        mock.command_window.set_cursor.return_value = Mock()
        mock._active_member_command_options = Mock(
            return_value=(
                BattleCommandOption(BattleCommand.ATTACK),
                BattleCommandOption(BattleCommand.SPELL),
                BattleCommandOption(BattleCommand.AIM),
                BattleCommandOption(BattleCommand.DEFEND),
                BattleCommandOption(BattleCommand.ITEM),
                BattleCommandOption(BattleCommand.FORMATION, enabled=False),
            )
        )

        mock._refresh_command_options()

        self.assertIn(
            call("こうたい", 18, 8, color=3),
            mock.command_window.add_text.call_args_list,
        )
        targets = mock.command_window.set_cursor.call_args.args[0]
        formation = next(
            target for target in targets if target.key is BattleCommand.FORMATION
        )
        self.assertTrue(formation.selectable)

    def test_disabled_member_command_alerts_without_confirming_action(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.COMMAND
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            confirm=InputButton(triggered=True, held=True)
        )
        mock.command_cursor = Mock(selected_key=BattleCommand.ATTACK)
        mock.command_window = Mock(is_closed=False, is_open=True)
        mock._command_options = (
            BattleCommandOption(BattleCommand.ATTACK, enabled=False),
            BattleCommandOption(BattleCommand.DEFEND),
        )
        mock.on_invalid_action = Mock()
        mock._remember_active_command = Mock()
        mock._begin_attack_target_selection = Mock()

        mock.update()

        mock.on_invalid_action.assert_called_once_with()
        mock._remember_active_command.assert_not_called()
        mock._begin_attack_target_selection.assert_not_called()
        self.assertIs(mock.phase, BattleMockPhase.COMMAND)

    def test_each_command_uses_a_battle_text_key(self) -> None:
        self.assertEqual(
            set(COMMAND_TEXT_KEYS),
            set(BattleCommand),
        )
        self.assertTrue(
            all(
                key.startswith("battle.command.")
                for key in COMMAND_TEXT_KEYS.values()
            )
        )
        texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
        localizer = Localizer(Language.JAPANESE)
        self.assertTrue(
            all(
                texts.text(key, localizer)
                for key in COMMAND_TEXT_KEYS.values()
            )
        )

    def test_each_command_guide_uses_a_registered_battle_text_key(self) -> None:
        self.assertEqual(
            set(COMMAND_GUIDE_TEXT_KEYS),
            set(BattleCommand) - {BattleCommand.FORMATION, BattleCommand.ESCAPE},
        )
        guide_keys = {
            *COMMAND_GUIDE_TEXT_KEYS.values(),
            *FORMATION_COMMAND_GUIDE_TEXT_KEYS.values(),
        }
        records = load_record_array("texts.json")
        registered_keys = {record["text_key"] for record in records}

        self.assertTrue(all(key.startswith("battle.guide.") for key in guide_keys))
        self.assertLessEqual(guide_keys, registered_keys)

    def test_formation_label_and_guide_reflect_the_active_member_row(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.texts = Mock()
        mock.texts.text.side_effect = lambda key, _localizer: key
        mock.texts.lines.side_effect = lambda key, _localizer: (key,)
        mock.localizer = Localizer(Language.JAPANESE)
        mock.party = (SimpleNamespace(is_front_row=True),)
        mock.active_party_index = 0

        self.assertEqual(
            mock._command_label(BattleCommand.FORMATION),
            "battle.command.retreat",
        )
        self.assertEqual(
            mock._command_guide_lines(BattleCommand.FORMATION),
            ("battle.guide.retreat",),
        )

        mock.party[0].is_front_row = False

        self.assertEqual(
            mock._command_label(BattleCommand.FORMATION),
            "battle.command.advance",
        )
        self.assertEqual(
            mock._command_guide_lines(BattleCommand.FORMATION),
            ("battle.guide.advance",),
        )

    def test_command_guide_waits_at_the_same_command_then_shows_three_lines(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.COMMAND
        mock.command_window = Mock(is_open=True)
        mock.command_cursor = Mock(selected_key=BattleCommand.ATTACK)
        mock.command_guide_window = Mock()
        mock.command_guide_command = None
        mock.command_guide_timer = 0
        mock.command_guide_visible = False
        mock._command_guide_lines = Mock(
            return_value=("line one", "line two", "line three", "line four")
        )

        for _frame in range(COMMAND_GUIDE_DELAY_FRAME_COUNT - 1):
            mock._update_command_guide()

        self.assertEqual(COMMAND_GUIDE_DELAY_FRAME_COUNT, 60)
        self.assertFalse(mock.command_guide_visible)
        mock.command_guide_window.open_immediately.assert_not_called()

        mock._update_command_guide()

        self.assertIs(mock.command_guide_command, BattleCommand.ATTACK)
        self.assertTrue(mock.command_guide_visible)
        mock.command_guide_window.add_text.assert_has_calls(
            [
                call("line one", COMMAND_GUIDE_TEXT_X, COMMAND_GUIDE_FIRST_Y),
                call(
                    "line two",
                    COMMAND_GUIDE_TEXT_X,
                    COMMAND_GUIDE_FIRST_Y + COMMAND_GUIDE_LINE_SPACING,
                ),
                call(
                    "line three",
                    COMMAND_GUIDE_TEXT_X,
                    COMMAND_GUIDE_FIRST_Y + COMMAND_GUIDE_LINE_SPACING * 2,
                ),
            ]
        )
        self.assertNotIn(
            call(
                "line four",
                COMMAND_GUIDE_TEXT_X,
                COMMAND_GUIDE_FIRST_Y + COMMAND_GUIDE_LINE_SPACING * 3,
            ),
            mock.command_guide_window.add_text.call_args_list,
        )
        mock.command_guide_window.open_immediately.assert_called_once_with()
        mock.command_guide_window.open.assert_not_called()

        mock.command_cursor.selected_key = BattleCommand.FOCUS
        mock._update_command_guide()

        self.assertIs(mock.command_guide_command, BattleCommand.FOCUS)
        self.assertEqual(mock.command_guide_timer, 1)
        self.assertFalse(mock.command_guide_visible)

    def test_command_guide_uses_its_registered_guide_key(self) -> None:
        self.assertEqual(
            COMMAND_GUIDE_TEXT_KEYS[BattleCommand.DEFEND],
            "battle.guide.defend",
        )
        self.assertEqual(
            COMMAND_GUIDE_TEXT_KEYS[BattleCommand.FOCUS],
            "battle.guide.focus",
        )
        texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
        localizer = Localizer(Language.JAPANESE)
        self.assertEqual(
            texts.lines(COMMAND_GUIDE_TEXT_KEYS[BattleCommand.ATTACK], localizer),
            (
                ascii_to_fullwidth("もっている ぶきで"),
                ascii_to_fullwidth("てきを こうげきする"),
            ),
        )

    def test_formation_walk_swaps_row_and_uses_alternate_sprite(self) -> None:
        party = list(
            load_mock_party(
                load_mock_items(),
                load_mock_skills(),
                character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
                internal_level=MAX_INTERNAL_LEVEL,
            )
        )
        for member in party:
            member.formation_row = FormationRow.FRONT
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = tuple(party)
        mock.party_visuals = tuple(
            SimpleNamespace(member=member)
            for member in party
        )
        mock.monsters = tuple(
            SimpleNamespace(is_front_row=True)
            for _index in range(2)
        )
        mock.active_party_index = 0
        mock.phase = BattleMockPhase.COMMAND
        mock.selected_command = None
        mock.command_cursor = Mock(active=True)
        mock.command_window = Mock()
        mock._complete_current_turn = Mock()

        self.assertTrue(mock._begin_formation_change())

        self.assertIs(party[0].formation_row, FormationRow.BACK)
        self.assertIs(mock.phase, BattleMockPhase.FORMATION)
        self.assertEqual(mock.formation_start_x, 156)
        self.assertEqual(mock.formation_destination_x, 172)
        self.assertEqual(mock._party_draw_position(0), (156, 64))
        self.assertEqual(mock._party_sprite_source_x(0), 0)
        mock.formation_animation_frame = FORMATION_WALK_PATTERN_FRAME_COUNT
        self.assertEqual(
            mock._party_sprite_source_x(0),
            FORMATION_SPRITE_STEP_X,
        )
        self.assertEqual(mock._party_draw_position(0), (160, 64))
        mock.formation_animation_frame = 0

        for _frame in range(FORMATION_MOVE_FRAME_COUNT):
            mock._update_formation_animation()

        self.assertIsNone(mock.formation_actor_index)
        mock._complete_current_turn.assert_called_once_with()
        mock.command_window.close_immediately.assert_called_once_with()

    def test_disabled_formation_does_not_start_animation(self) -> None:
        party_keys = ("Fiora", "Cerion", "Alvan")
        party = list(
            load_mock_party(
                load_mock_items(),
                load_mock_skills(),
                character_keys=party_keys,
                internal_level=MAX_INTERNAL_LEVEL,
            )
        )
        party[0].formation_row = FormationRow.BACK
        party[1].formation_row = FormationRow.BACK
        party[2].formation_row = FormationRow.FRONT
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = tuple(party)
        mock.monsters = tuple(
            SimpleNamespace(is_front_row=True)
            for _index in range(2)
        )
        mock.active_party_index = 2
        mock.command_window = Mock()

        self.assertFalse(mock._begin_formation_change())

        self.assertIs(party[2].formation_row, FormationRow.FRONT)
        mock.command_window.close_immediately.assert_not_called()

    def test_hidden_member_cannot_start_formation_animation(self) -> None:
        party = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = party
        mock.active_party_index = 0
        mock.hidden_party_indexes = {0}
        mock.command_window = Mock()

        self.assertFalse(mock._begin_formation_change())

        mock.command_window.close_immediately.assert_not_called()

    def test_target_cursor_uses_window_cursor_rendering(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.TARGET
        mock.target_cursor = Mock()

        mock._draw_target_cursor()

        mock.target_cursor.draw.assert_called_once_with()

    def test_update_passes_logical_navigation_to_open_command_window(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.COMMAND
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            navigation=Direction.RIGHT,
            held_direction=Direction.RIGHT,
        )
        mock.command_window = Mock()
        mock.command_window.is_closed = False
        mock.command_window.is_open = True
        mock.command_cursor = Mock()
        mock.selected_command = None

        mock.update()

        mock.command_window.update.assert_called_once_with(Direction.RIGHT)

    def test_first_confirm_opens_closed_command_window(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.INITIAL
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            confirm=InputButton(triggered=True, held=True)
        )
        mock.command_cursor = Mock()
        mock.command_cursor.selected_key = "attack"
        mock.command_window = Mock()
        mock.command_window.is_closed = True
        mock.command_window.is_open = False
        mock.selected_command = None

        mock.update()

        mock.command_window.open.assert_called_once_with()
        mock.command_window.close_immediately.assert_not_called()
        mock.command_window.update.assert_called_once_with(None)
        self.assertTrue(mock.command_cursor.active)
        self.assertIsNone(mock.selected_command)

    def test_second_confirm_starts_attack_target_selection(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.COMMAND
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            confirm=InputButton(triggered=True, held=True)
        )
        mock.command_cursor = Mock()
        mock.command_cursor.selected_key = "attack"
        mock.command_window = Mock()
        mock.command_window.is_closed = False
        mock.command_window.is_open = True
        mock.selected_command = None
        mock._begin_attack_target_selection = Mock(return_value=True)

        mock.update()

        mock._begin_attack_target_selection.assert_called_once_with()
        mock.command_window.close_immediately.assert_not_called()
        mock.command_window.open.assert_not_called()
        mock.command_window.update.assert_called_once_with(None)

    def test_confirming_aim_starts_aim_target_selection(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.COMMAND
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            confirm=InputButton(triggered=True, held=True)
        )
        mock.command_cursor = Mock(selected_key=BattleCommand.AIM)
        mock.command_window = Mock(is_closed=False, is_open=True)
        mock.selected_command = None
        mock._begin_attack_target_selection = Mock(return_value=True)

        mock.update()

        mock._begin_attack_target_selection.assert_called_once_with(
            command=BattleCommand.AIM
        )

    def test_confirming_focus_starts_focus_target_selection(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.COMMAND
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            confirm=InputButton(triggered=True, held=True)
        )
        mock.command_cursor = Mock(selected_key=BattleCommand.FOCUS)
        mock.command_window = Mock(is_closed=False, is_open=True)
        mock.selected_command = None
        mock._begin_attack_target_selection = Mock(return_value=True)

        mock.update()

        mock._begin_attack_target_selection.assert_called_once_with(
            command=BattleCommand.FOCUS
        )

    def test_global_escape_command_starts_confirmation(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.encounter = BattleEncounter(("Coyote",))
        mock.phase = BattleMockPhase.GLOBAL_COMMAND
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            confirm=InputButton(triggered=True, held=True)
        )
        mock.global_command_cursor = Mock(selected_key=BattleGlobalCommand.ESCAPE)
        mock.command_window = Mock(is_closed=True, is_open=False)
        mock.global_command_window = Mock(is_closed=False, is_open=True)
        mock.selected_command = None
        mock._begin_escape_confirmation = Mock()

        mock.update()

        mock._begin_escape_confirmation.assert_called_once_with()

    def test_global_cancel_returns_to_member_command_selection(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.GLOBAL_COMMAND
        mock.global_command_window = Mock()
        mock._open_member_command_menu = Mock()

        mock._update_global_command_selection(
            InputState(cancel=InputButton(triggered=True, held=True))
        )

        mock._open_member_command_menu.assert_called_once_with()
        mock.global_command_window.update.assert_not_called()

    def test_global_command_menu_has_two_columns_and_three_rows(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.encounter = BattleEncounter(("Coyote",))
        mock.global_command_window = Mock()
        mock.texts = Mock()
        mock.localizer = object()
        mock.texts.text.side_effect = lambda key, _localizer: key
        new_cursor = Mock()
        mock.global_command_window.set_cursor.return_value = new_cursor

        mock._refresh_global_command_options()

        self.assertEqual(
            mock.global_command_window.add_text.call_args_list,
            [
                call("battle.command.fight", 4, 2, color=DEFAULT_TEXT_COLOR),
                call("battle.command.escape", 18, 2, color=DEFAULT_TEXT_COLOR),
                call("battle.command.auto", 4, 5, color=DEFAULT_TEXT_COLOR),
                call("battle.command.tactics", 18, 5, color=DEFAULT_TEXT_COLOR),
                call("battle.command.inspect", 4, 8, color=DEFAULT_TEXT_COLOR),
                call("menu.command.status", 18, 8, color=DEFAULT_TEXT_COLOR),
            ],
        )
        targets = mock.global_command_window.set_cursor.call_args.args[0]
        self.assertEqual(
            [target.key for target in targets],
            [
                BattleGlobalCommand.FIGHT,
                BattleGlobalCommand.ESCAPE,
                BattleGlobalCommand.AUTO,
                BattleGlobalCommand.TACTICS,
                BattleGlobalCommand.INSPECT,
                BattleGlobalCommand.STATUS,
            ],
        )
        self.assertIs(mock.global_command_cursor, new_cursor)

    def test_event_battle_escape_is_drawn_disabled(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.encounter = BattleEncounter(("Coyote",), escape_command_enabled=False)
        mock.global_command_window = Mock()
        mock.texts = Mock()
        mock.localizer = object()
        mock.texts.text.side_effect = lambda key, _localizer: key

        mock._refresh_global_command_options()

        self.assertEqual(
            mock.global_command_window.add_text.call_args_list[1],
            call("battle.command.escape", 18, 2, color=DISABLED_COLOR),
        )
        targets = mock.global_command_window.set_cursor.call_args.args[0]
        self.assertTrue(targets[1].selectable)

    def test_auto_battle_starts_cancellable_planning_before_any_action(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.auto_battle_active = False
        mock.global_command_cursor = Mock()
        mock.global_command_window = Mock()
        mock.command_cursor = Mock()
        mock.command_window = Mock()
        mock.auto_battle_sequence = 0
        mock._hide_command_guide = Mock()
        snapshot = object()
        mock._auto_battle_snapshot = Mock(return_value=snapshot)
        mock._refresh_input_guide = Mock()
        mock._begin_attack_target_selection = Mock()
        mock._begin_defense = Mock()

        with patch("scenes.battle.AutoBattlePlanner") as planner:
            mock._begin_auto_battle()
            planner.assert_called_once_with(snapshot)
            self.assertIs(mock.auto_battle_planner,planner.return_value)

        self.assertTrue(mock.auto_battle_active)
        self.assertIs(mock.phase,BattleMockPhase.AUTO_THINKING)
        self.assertEqual(mock.auto_battle_sequence,1)
        mock._begin_attack_target_selection.assert_not_called()
        mock._begin_defense.assert_not_called()

    def test_auto_battle_executes_the_planned_ambush_target(self) -> None:
        from auto_battle_model import AutoAction

        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.active_party_index = 0
        mock.hidden_party_indexes = {0}
        mock._remember_active_command = Mock()
        mock.target_cursor = Mock()
        mock._begin_attack_target_selection = Mock()
        mock._begin_defense = Mock()

        mock._execute_auto_action(AutoAction(BattleCommand.AMBUSH,(7,)))
        mock._begin_attack_target_selection.assert_called_once_with(
            command=BattleCommand.AMBUSH
        )
        mock._begin_defense.assert_not_called()
        self.assertEqual(mock.selected_target_index,2)
        mock.target_cursor.select_key.assert_called_once_with(2)

    def test_auto_attack_target_selection_starts_a_forward_jump(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.auto_battle_active = True
        mock.active_party_index = 0
        mock._active_member_attack_targets = Mock(return_value=(0,))
        mock.command_cursor = Mock()
        mock.target_cursor = Mock()
        mock._refresh_monster_name_colors = Mock()

        self.assertTrue(mock._begin_attack_target_selection())

        self.assertTrue(mock.action_forward_jump)
        self.assertFalse(mock.action_returning)

    def test_auto_target_selection_confirms_the_default_target(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.auto_battle_active = True
        mock.selected_command = BattleCommand.ATTACK
        mock.action_offset_x = ACTION_MOVE_DISTANCE
        mock._begin_attack_presentation = Mock()

        mock._update_target_selection(InputState())

        mock._begin_attack_presentation.assert_called_once_with()

    def test_auto_target_selection_waits_until_forward_jump_lands(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.auto_battle_active = True
        mock.selected_command = BattleCommand.ATTACK
        mock.action_offset_x = ACTION_MOVE_DISTANCE - ACTION_MOVE_SPEED
        mock._begin_attack_presentation = Mock()

        mock._update_target_selection(InputState())

        mock._begin_attack_presentation.assert_not_called()

    def test_cancel_during_auto_targeting_returns_to_member_commands(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.auto_battle_active = True
        mock.phase = BattleMockPhase.TARGET
        mock.selected_command = BattleCommand.ATTACK
        mock.selectable_target_indexes = (2, 3, 4)
        mock.selected_target_index = 4
        mock.target_cursor = Mock(active=True)
        mock._open_member_command_menu = Mock()

        mock._cancel_auto_battle()

        self.assertFalse(mock.auto_battle_active)
        self.assertIsNone(mock.selected_command)
        self.assertEqual(mock.selectable_target_indexes, ())
        self.assertIsNone(mock.selected_target_index)
        self.assertFalse(mock.target_cursor.active)
        mock._open_member_command_menu.assert_called_once_with()

    def test_contextual_cancel_guides_use_the_active_input_device(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.input_guide_window = Mock()
        mock.phase = BattleMockPhase.COMMAND
        mock.auto_battle_active = False
        mock.input_device = InputDevice.KEYBOARD

        mock._refresh_input_guide()

        mock.input_guide_window.add_text.assert_called_once_with(
            "%KEY_X%：ぜんたい",
            0,
            0,
        )

        mock.input_guide_window.reset_mock()
        mock.auto_battle_active = True
        mock.input_device = InputDevice.GAMEPAD
        mock._refresh_input_guide()

        mock.input_guide_window.add_text.assert_called_once_with(
            "%GAMEPAD_B%：キャンセル",
            0,
            0,
        )

    def test_disabled_attack_initially_selects_defend(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = ()
        mock.command_cursor = Mock()
        mock._active_member_command_options = Mock(
            return_value=(
                BattleCommandOption(BattleCommand.ATTACK, enabled=False),
                BattleCommandOption(BattleCommand.SPELL),
                BattleCommandOption(BattleCommand.DEFEND),
                BattleCommandOption(BattleCommand.ITEM),
            )
        )

        mock._select_initial_member_command()

        mock.command_cursor.select_key.assert_called_once_with(BattleCommand.DEFEND)

    def test_member_command_memory_is_restored_and_formation_clears_it(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (object(), object())
        mock.active_party_index = 1
        mock.command_cursor = Mock()
        mock.last_command_by_party_index = {1: BattleCommand.SPELL}
        mock._active_member_command_options = Mock(
            return_value=(
                BattleCommandOption(BattleCommand.ATTACK),
                BattleCommandOption(BattleCommand.SPELL),
                BattleCommandOption(BattleCommand.DEFEND),
            )
        )

        mock._select_initial_member_command()

        mock.command_cursor.select_key.assert_called_once_with(BattleCommand.SPELL)

        mock.command_cursor.select_key.reset_mock()
        mock._remember_active_command(BattleCommand.FORMATION)
        mock._select_initial_member_command()

        self.assertEqual(mock.last_command_by_party_index, {})
        mock.command_cursor.select_key.assert_not_called()

    def test_disabled_remembered_member_command_uses_initial_choice(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (object(),)
        mock.active_party_index = 0
        mock.command_cursor = Mock()
        mock.last_command_by_party_index = {0: BattleCommand.SPELL}
        mock._active_member_command_options = Mock(
            return_value=(
                BattleCommandOption(BattleCommand.ATTACK),
                BattleCommandOption(BattleCommand.SPELL, enabled=False),
                BattleCommandOption(BattleCommand.DEFEND),
            )
        )

        mock._select_initial_member_command()

        mock.command_cursor.select_key.assert_not_called()

    def test_item_selection_restores_the_active_members_last_item(self) -> None:
        items = load_mock_items()
        candidates = tuple(
            BattleItemCandidate(items[key])
            for key in ("POTION", "REMEDY", "MANA DROP", "PANACEA")
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.active_party_index = 1
        mock.last_item_selection_by_party_index = {1: ("PANACEA", None)}
        mock._active_member_item_candidates = Mock(return_value=candidates)
        mock.command_cursor = Mock()
        mock.command_window = Mock()
        mock.item_window = Mock()
        mock._hide_command_guide = Mock()
        mock._refresh_item_options = Mock()

        self.assertTrue(mock._begin_item_selection())

        self.assertEqual(mock.selected_item_index, 3)
        self.assertEqual(mock.item_scroll_offset, 1)
        self.assertEqual(mock.action_party_index, 1)
        self.assertFalse(mock.action_returning)
        self.assertFalse(mock.action_uses_cast_pose)

    def test_spell_selection_restores_the_active_members_last_spell(self) -> None:
        items = load_mock_items()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = load_mock_party(
            items,
            load_mock_skills(),
            character_keys=BATTLE_MOCK_PARTY_CHARACTER_KEYS,
            internal_level=MAX_INTERNAL_LEVEL,
        )
        mock.active_party_index = 0
        remembered_spell = load_mock_spells()["HEALING1"]
        mock.last_spell_key_by_party_index = {0: remembered_spell.key}
        mock._active_member_spell_candidates = Mock(
            return_value=(load_mock_spells()["FIRE1"], remembered_spell)
        )
        mock.command_cursor = Mock()
        mock.command_window = Mock()
        mock.spell_window = Mock()
        mock._hide_command_guide = Mock()
        mock._refresh_spell_options = Mock()

        self.assertTrue(mock._begin_spell_selection())

        self.assertIs(mock.spell_type, remembered_spell.type)
        self.assertEqual(mock.action_party_index, 0)
        self.assertFalse(mock.action_returning)
        self.assertTrue(mock.action_uses_cast_pose)
        mock._refresh_spell_options.assert_called_once_with(
            preferred_key=remembered_spell.key
        )

    def test_escape_confirmation_closes_command_and_defaults_to_yes(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.COMMAND
        mock.selected_command = None
        mock.command_cursor = Mock(active=True)
        mock.command_window = Mock()
        mock.escape_cursor = Mock(active=False)

        mock._begin_escape_confirmation()

        self.assertIs(mock.phase, BattleMockPhase.ESCAPE_CONFIRMATION)
        self.assertEqual(mock.selected_command, "escape")
        self.assertFalse(mock.command_cursor.active)
        self.assertTrue(mock.escape_cursor.active)
        mock.command_window.close_immediately.assert_called_once_with()
        mock.escape_cursor.select_key.assert_called_once_with("yes")

    def test_confirming_escape_yes_marks_the_current_member_without_running(
        self,
    ) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.escape_cursor = Mock(selected_key="yes")
        mock.command_window = Mock(is_closed=True)
        mock._accept_escape_confirmation = Mock()

        with patch("tools.screen_mocks.battle.pyxel.quit") as quit_game:
            mock._update_escape_confirmation(
                InputState(confirm=InputButton(triggered=True, held=True))
            )

        mock._accept_escape_confirmation.assert_called_once_with()
        quit_game.assert_not_called()

    def test_first_escape_member_starts_running_immediately(self) -> None:
        members = tuple(
            SimpleNamespace(formation_row=FormationRow.FRONT, hp=20)
            for _index in range(3)
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party_visuals = tuple(
            SimpleNamespace(member=member) for member in members
        )
        mock.active_party_index = 0
        mock.escaped_party_indexes = set()
        mock.defending_party_indexes = {0}
        mock.escape_cursor = Mock(active=True)
        mock.command_cursor = Mock(active=False)
        mock.command_window = Mock()
        mock._refresh_party_text_colors = Mock()

        with patch("scenes.battle.play_se") as play_se:
            mock._accept_escape_confirmation()

        self.assertTrue(mock.escape_requested)
        self.assertIs(mock.phase, BattleMockPhase.ESCAPE_MEMBER)
        self.assertEqual(mock.escape_actor_index, 0)
        self.assertEqual(mock.escape_start_x, (156, 160, 164))
        self.assertEqual(mock.escaped_party_indexes, set())
        self.assertEqual(mock.defending_party_indexes, set())
        self.assertFalse(mock.escape_cursor.active)
        play_se.assert_called_once()

    def test_later_party_turn_starts_that_members_escape_without_a_command(self) -> None:
        members = tuple(
            SimpleNamespace(
                definition=SimpleNamespace(key=str(index)),
                formation_row=FormationRow.FRONT,
                hp=20,
            )
            for index in range(3)
        )
        visuals = tuple(
            BattleMockCharacter(member, 0, 0, index)
            for index, member in enumerate(members)
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.timeline = (visuals[1],)
        mock.party_visuals = visuals
        mock.escape_requested = True
        mock.escaped_party_indexes = {0}
        mock.defending_party_indexes = {1}
        mock.command_cursor = Mock(active=False)
        mock.command_window = Mock()
        mock.blinking_monster_index = 0
        mock.monster_blink_frames_remaining = 1
        mock._remove_defeated_party_from_timeline = Mock()
        mock._begin_party_member_escape = Mock()
        mock._refresh_party_text_colors = Mock()

        mock._activate_timeline_head()

        self.assertEqual(mock.active_party_index, 1)
        self.assertIsNone(mock.blinking_monster_index)
        mock._begin_party_member_escape.assert_called_once_with(1)
        mock.command_window.open.assert_not_called()

    def test_later_party_member_escape_plays_escape_sound_again(self) -> None:
        members = tuple(
            SimpleNamespace(formation_row=FormationRow.FRONT, hp=20)
            for _index in range(2)
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party_visuals = tuple(
            SimpleNamespace(member=member) for member in members
        )
        mock.escaped_party_indexes = {0}
        mock.defending_party_indexes = {1}
        mock.command_cursor = Mock(active=False)
        mock.command_window = Mock()
        mock._refresh_party_text_colors = Mock()

        with patch("scenes.battle.play_se") as play_se:
            mock._begin_party_member_escape(1)

        play_se.assert_called_once()
        self.assertIs(mock.phase, BattleMockPhase.ESCAPE_MEMBER)
        self.assertEqual(mock.escape_actor_index, 1)

    def test_escaped_member_leaves_timeline_and_cannot_be_attacked(self) -> None:
        members = (
            SimpleNamespace(formation_row=FormationRow.FRONT, hp=20),
            SimpleNamespace(formation_row=FormationRow.BACK, hp=20),
        )
        visuals = tuple(
            BattleMockCharacter(member, 0, 0, index)
            for index, member in enumerate(members)
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = members
        mock.party_visuals = visuals
        mock._timeline_order = TimelineOrder(
            (
                TimelineEntry(visuals[0], 20, 64.0),
                TimelineEntry(visuals[1], 10, 40.0),
            )
        )
        mock.timeline = mock._timeline_order.actors
        mock.escape_actor_index = 0
        mock.escape_start_x = (ESCAPE_RUN_DESTINATION_X - ESCAPE_RUN_SPEED, 176)
        mock.escape_animation_frame = 0
        mock.escape_start_frame_by_party_index = {0: 0}
        mock.escaped_party_indexes = set()
        mock.temporary_front_party_indexes = set()
        mock.command_cursor = Mock(active=False)
        mock.command_window = Mock()
        mock._refresh_party_text_colors = Mock()

        mock._update_party_member_escape()

        self.assertEqual(mock.escaped_party_indexes, {0})
        self.assertEqual(mock.temporary_front_party_indexes, {1})
        self.assertIs(members[1].formation_row, FormationRow.BACK)
        self.assertIs(mock.phase, BattleMockPhase.FORMATION)
        self.assertEqual(mock._party_draw_position(1), (176, 92))
        for _frame in range(FORMATION_MOVE_FRAME_COUNT):
            mock._update_formation_animation()
        self.assertIs(mock.phase, BattleMockPhase.TIMELINE)
        self.assertEqual(mock.timeline_advance.after.actors, (visuals[1],))
        enemy = SimpleNamespace(is_front_row=True, special_actions=())
        self.assertEqual(mock._monster_attack_target_indexes(enemy), (1,))

    def test_final_living_member_departure_starts_escape_message(self) -> None:
        members = (
            SimpleNamespace(formation_row=FormationRow.FRONT, hp=20),
            SimpleNamespace(formation_row=FormationRow.FRONT, hp=0),
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party_visuals = tuple(
            SimpleNamespace(member=member)
            for member in members
        )
        mock.party = members
        mock._timeline_order = TimelineOrder(
            (TimelineEntry(mock.party_visuals[0], 20, 64.0),)
        )
        mock.escape_actor_index = 0
        mock.escape_start_x = (ESCAPE_RUN_DESTINATION_X - ESCAPE_RUN_SPEED, 160)
        mock.escape_animation_frame = 0
        mock.escape_start_frame_by_party_index = {0: 0}
        mock.escaped_party_indexes = set()
        mock.temporary_front_party_indexes = set()
        mock.command_cursor = Mock(active=False)
        mock.command_window = Mock()
        mock.escape_cursor = Mock(active=False)
        mock._refresh_party_text_colors = Mock()
        mock.bgm = Mock()

        mock._update_party_member_escape()

        self.assertEqual(mock.escaped_party_indexes, {0})
        self.assertIs(mock.phase, BattleMockPhase.ESCAPE_MESSAGE)
        self.assertEqual(mock.timeline, ())
        mock.bgm.stop.assert_not_called()

    def test_escape_message_hides_selection_without_stopping_bgm(self) -> None:
        members = (
            SimpleNamespace(formation_row=FormationRow.FRONT),
            SimpleNamespace(formation_row=FormationRow.BACK),
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party_visuals = tuple(
            SimpleNamespace(member=member)
            for member in members
        )
        mock.phase = BattleMockPhase.ESCAPE_CONFIRMATION
        mock.active_party_index = 0
        mock.command_cursor = Mock(active=False)
        mock.escape_cursor = Mock(active=True)
        mock._refresh_party_text_colors = Mock()
        mock.bgm = Mock()

        mock._begin_escape_animation()

        self.assertIs(mock.phase, BattleMockPhase.ESCAPE_MESSAGE)
        self.assertFalse(mock.escape_fade.is_active)
        self.assertEqual(mock.escape_fade.visible_rate, 1.0)
        self.assertFalse(mock.escape_fade_covered)
        self.assertIsNone(mock.active_party_index)
        self.assertFalse(mock.command_cursor.active)
        self.assertFalse(mock.escape_cursor.active)
        mock._refresh_party_text_colors.assert_called_once_with()
        mock.bgm.stop.assert_not_called()

    def test_escape_message_keeps_running_until_a_button_is_pressed(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.ESCAPE_MESSAGE
        mock.escape_animation_frame = 0
        mock.escape_fade = Mock()
        mock.bgm = Mock()

        mock._update_escape_message(InputState())

        self.assertIs(mock.phase, BattleMockPhase.ESCAPE_MESSAGE)
        self.assertEqual(mock.escape_animation_frame, 0)
        mock.escape_fade.start.assert_not_called()
        mock.bgm.stop.assert_not_called()

        mock._update_escape_message(
            InputState(confirm=InputButton(triggered=True, held=True))
        )

        self.assertIs(mock.phase, BattleMockPhase.ESCAPE)
        self.assertEqual(mock.escape_animation_frame, 0)
        mock.escape_fade.start.assert_called_once_with()
        mock.bgm.stop.assert_called_once_with()

    def test_escape_message_accepts_cancel_button_for_acknowledgement(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.ESCAPE_MESSAGE
        mock.escape_animation_frame = 0
        mock.escape_fade = Mock()
        mock.bgm = Mock()

        mock._update_escape_message(
            InputState(cancel=InputButton(triggered=True, held=True))
        )

        self.assertIs(mock.phase, BattleMockPhase.ESCAPE)
        mock.escape_fade.start.assert_called_once_with()
        mock.bgm.stop.assert_called_once_with()

    def test_escape_run_uses_da2_speed_walk_pattern_and_right_facing_sprite(
        self,
    ) -> None:
        member = SimpleNamespace(formation_row=FormationRow.FRONT)
        visual = SimpleNamespace(member=member, battle_sprite=2)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party_visuals = (visual,)
        mock.character_sprites = object()
        mock.phase = BattleMockPhase.ESCAPE_MEMBER
        mock.escape_actor_index = 0
        mock.escaped_party_indexes = set()
        mock.escape_start_x = (156,)
        mock.escape_animation_frame = ESCAPE_RUN_PATTERN_FRAME_COUNT
        mock.escape_start_frame_by_party_index = {0: 0}

        self.assertGreater(ESCAPE_RUN_SPEED, 0)
        self.assertEqual(
            mock._party_draw_position(0),
            (
                156 + ESCAPE_RUN_SPEED * ESCAPE_RUN_PATTERN_FRAME_COUNT,
                64,
            ),
        )
        self.assertEqual(mock._party_sprite_source_x(0), 16)

        with patch("tools.screen_mocks.battle.pyxel.blt") as blt:
            mock._draw_party()

        draw_x = 156 + ESCAPE_RUN_SPEED * ESCAPE_RUN_PATTERN_FRAME_COUNT
        self.assertEqual(
            blt.call_args_list,
            [
                _character_shadow_call(draw_x, 80),
                call(
                    draw_x,
                    64,
                    mock.character_sprites,
                    16,
                    64,
                    -16,
                    32,
                    1,
                ),
            ],
        )

    def test_escape_opens_growth_result_when_fade_reaches_black(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.escape_fade_covered = True
        mock._update_escape_fade = Mock()
        mock._begin_escape_result = Mock()

        with patch("tools.screen_mocks.battle.pyxel.quit") as quit_game:
            mock._update_escape_animation()

        mock._update_escape_fade.assert_called_once_with()
        mock._begin_escape_result.assert_called_once_with()
        quit_game.assert_not_called()

    def test_escape_fade_reaches_black_and_does_not_fade_back_in(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.escape_fade = FadeThroughBlack(DEFAULT_FADE_FRAME_COUNT)
        mock.escape_fade.start()
        mock.escape_fade_covered = False
        mock.palette_shifter = Mock(base_colors=(0x000000,))

        for _frame in range(DEFAULT_FADE_FRAME_COUNT):
            mock._update_escape_fade()

        self.assertTrue(mock.escape_fade_covered)
        self.assertEqual(mock.escape_fade.visible_rate, 0.0)
        mock.palette_shifter.set_global_mix.assert_called_with(
            base_rate=0.0,
            target_color=0x000000,
        )
        update_count = mock.palette_shifter.set_global_mix.call_count

        mock._update_escape_fade()

        self.assertEqual(
            mock.palette_shifter.set_global_mix.call_count,
            update_count,
        )

    def test_fade_escape_waits_for_snapshot_then_finishes_at_black(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.palette_shifter = Mock(base_colors=(0x000000,))
        mock.bgm = Mock()
        mock._begin_escape_result = Mock()

        mock._begin_fade_escape()

        self.assertIs(mock.phase, BattleMockPhase.FADE_ESCAPE)
        transition = mock.fade_escape_transition
        assert transition is not None
        mock._update_fade_escape()
        self.assertEqual(transition.frame, 0)

        mock.fade_escape_snapshot = Mock()
        for _frame in range(transition.frame_count):
            mock._update_fade_escape()

        self.assertIsNone(getattr(mock, "result", None))
        mock.bgm.set_fade_rate.assert_not_called()
        mock.palette_shifter.set_global_mix.assert_called_with(
            base_rate=0.0,
            target_color=0x000000,
        )

        for frame in range(1, FADE_ESCAPE_BGM_FADE_FRAME_COUNT + 1):
            mock._update_fade_escape()
            mock.bgm.set_fade_rate.assert_called_with(
                1.0 - frame / FADE_ESCAPE_BGM_FADE_FRAME_COUNT,
            )
            if frame < FADE_ESCAPE_BGM_FADE_FRAME_COUNT:
                mock._begin_escape_result.assert_not_called()

        mock._begin_escape_result.assert_called_once_with()

    def test_escape_fade_starts_only_after_escape_message_acknowledgement(
        self,
    ) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.escape_fade = FadeThroughBlack(DEFAULT_FADE_FRAME_COUNT)
        mock.escape_fade_covered = False
        mock.palette_shifter = Mock(base_colors=(0x000000,))

        self.assertFalse(mock.escape_fade.is_active)
        mock.palette_shifter.set_global_mix.assert_not_called()

        mock.escape_fade.start()
        mock._update_escape_fade()

        self.assertTrue(mock.escape_fade.is_active)
        mock.palette_shifter.set_global_mix.assert_called_once()

    def test_escape_no_returns_to_the_menu_that_opened_confirmation(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.ESCAPE_CONFIRMATION
        mock.selected_command = "escape"
        mock.escape_cursor = Mock(selected_key="no", active=True)
        mock.command_window = Mock(is_closed=True)
        mock.escape_return_phase = BattleMockPhase.GLOBAL_COMMAND
        mock._open_global_command_menu = Mock()

        mock._update_escape_confirmation(
            InputState(confirm=InputButton(triggered=True, held=True))
        )

        self.assertIsNone(mock.selected_command)
        self.assertFalse(mock.escape_cursor.active)
        mock._open_global_command_menu.assert_called_once_with()

    def test_monster_names_only_draw_for_targeting_and_button_wait(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        base_window = Mock()
        monster_name = Mock()
        mock.windows = [base_window]
        mock.party_status_windows = []
        mock.monsters = (SimpleNamespace(is_alive=True),)
        mock.monster_name_windows = [monster_name]
        mock.monster_name_texts = [WindowText("monster", 0, 0)]
        mock._draw_monster_name_number = Mock()
        mock.escape_message_window = Mock()
        mock.escape_started_message_window = Mock()
        mock.battle_popup_window = Mock()
        mock.action_popup_window = Mock()
        mock.battle_popup = BattleTimedPopup()
        mock.escape_choice_window = Mock()
        mock.command_window = Mock(is_closed=False)
        mock.global_command_window = Mock(is_closed=True, is_open=False)

        mock.phase = BattleMockPhase.BOSS_INTRO
        mock._draw_windows()
        monster_name.draw.assert_called_once_with()
        self.assertTrue(mock.global_command_window.is_closed)

        monster_name.reset_mock()
        mock.phase = BattleMockPhase.COMMAND
        mock._draw_windows()
        monster_name.draw.assert_not_called()

        mock.phase = BattleMockPhase.TARGET
        mock._draw_windows()
        monster_name.draw.assert_called_once_with()

        monster_name.reset_mock()
        mock.phase = BattleMockPhase.GLOBAL_COMMAND
        mock.global_command_window.is_open = False
        mock._draw_windows()
        monster_name.draw.assert_not_called()

        mock.global_command_window.is_open = True
        mock._draw_windows()
        monster_name.draw.assert_called_once_with()

        monster_name.reset_mock()
        mock.phase = BattleMockPhase.INITIAL
        mock.command_window.is_closed = True
        mock._draw_windows()
        monster_name.draw.assert_called_once_with()

        monster_name.reset_mock()
        mock.phase = BattleMockPhase.ESCAPE_CONFIRMATION
        mock.command_window.is_closed = False
        mock._draw_windows()
        monster_name.draw.assert_not_called()
        mock.escape_message_window.draw.assert_not_called()
        mock.escape_choice_window.draw.assert_not_called()

        mock.command_window.is_closed = True
        mock._draw_windows()
        mock.escape_message_window.draw.assert_called_once_with()
        mock.escape_choice_window.draw.assert_called_once_with()

        mock.phase = BattleMockPhase.ESCAPE_MESSAGE
        mock._draw_windows()
        mock.escape_started_message_window.draw.assert_called_once_with()

        mock.phase = BattleMockPhase.ACTION_PRESENTATION
        mock.action_presentation = BattleActionPresentation(())
        mock.battle_popup.show(1)
        mock._draw_windows()
        mock.action_popup_window.draw.assert_called_once_with()

    def test_monster_numbers_skip_empty_slots_and_match_when_names_are_visible(self) -> None:
        scene = BattleScreenMock.__new__(BattleScreenMock)
        first, second, outside_timeline, defeated = (
            _damage_test_monster() for _ in range(4)
        )
        self.assertEqual(first, second)
        defeated.state.defeat()
        scene.monsters = (first, outside_timeline, second, defeated)
        scene.monster_slot_indexes = (0, 3, 2, 1)
        allies = tuple(
            BattleMockCharacter(Mock(), 16 * index, 16, 0) for index in range(4)
        )
        scene.timeline = (allies[0], second, first, *allies[1:], outside_timeline)
        scene.timeline_animation_phase = None
        scene.windows = []
        scene.party_status_windows = []
        scene.global_command_window = Mock(is_open=True)
        scene.command_window = Mock(is_closed=True)
        scene.action_targets_enemy = True
        scene.action_targets_all = True
        scene.settings = Settings(language=Language.JAPANESE)
        scene.fonts = FontResources()
        name_font = Mock()
        name_font.text_width.side_effect = {"コブラ": 24, "ワイルドボア": 48}.__getitem__
        scene.monster_name_windows = [
            Window(
                *scene._monster_name_window_grid_position(monster, *MONSTER_POSITIONS[slot]),
                20, 4, font=name_font, transparent=True,
            )
            for monster, slot in zip(scene.monsters, scene.monster_slot_indexes)
        ]
        scene.monster_name_texts = [
            window.add_text(name, 0, 0)
            for window, name in zip(
                scene.monster_name_windows, ("コブラ", "ワイルドボア", "コブラ", "コブラ")
            )
        ]

        draw = Mock()
        with (
            patch("tools.screen_mocks.battle.pyxel.blt", draw.blt),
            patch("tools.screen_mocks.battle.pyxel.rect", draw.rect),
            patch("tools.screen_mocks.battle.pyxel.text", draw.text),
        ):
            scene.auto_battle_active = True
            for phase in (BattleMockPhase.TARGET, BattleMockPhase.ACTION_TARGET):
                with self.subTest(phase=phase, auto_battle_active=True):
                    scene.phase = phase
                    draw.reset_mock()
                    scene._draw_timeline()
                    scene._draw_windows()
                    draw.text.assert_not_called()

            scene.auto_battle_active = False
            expected = (
                (101, 229, "2"), (121, 229, "1"),
                (30, 106, "1"), (118, 138, "3"), (94, 74, "2"),
            )
            for phase in (
                BattleMockPhase.GLOBAL_COMMAND, BattleMockPhase.TARGET,
                BattleMockPhase.ACTION_TARGET, BattleMockPhase.BOSS_INTRO,
                BattleMockPhase.INITIAL,
            ):
                with self.subTest(phase=phase):
                    scene.phase = phase
                    draw.reset_mock()
                    scene._draw_timeline()
                    scene._draw_windows()

                    for icon_x, number in ((90, "2"), (110, "1")):
                        self.assertLess(
                            draw.mock_calls.index(call.blt(icon_x, 220, 1, 0, 0, 16, 16, 1)),
                            draw.mock_calls.index(call.text(icon_x + 11, 229, number, DEFAULT_TEXT_COLOR)),
                        )
                    numbers = [args for args, _ in draw.text.call_args_list if len(args) == 4]
                    for index, (x, y, number) in enumerate(expected):
                        outline = [
                            (x + dx, y + dy, number, 0)
                            for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dx or dy
                        ]
                        self.assertEqual(numbers[index * 9:(index + 1) * 9], [
                            *outline, (x, y, number, DEFAULT_TEXT_COLOR),
                        ])
                    self.assertEqual(len(numbers), len(expected) * 9)

            scene.global_command_window.is_open = False
            scene.command_window.is_closed = False
            scene.action_targets_enemy = False
            for phase in (
                BattleMockPhase.GLOBAL_COMMAND, BattleMockPhase.COMMAND,
                BattleMockPhase.ACTION_TARGET, BattleMockPhase.INITIAL,
            ):
                with self.subTest(phase=phase, names_visible=False):
                    scene.phase = phase
                    draw.reset_mock()
                    scene._draw_timeline()
                    scene._draw_windows()
                    self.assertFalse(
                        any(len(args) == 4 for args, _ in draw.text.call_args_list)
                    )

    def test_monster_name_colors_follow_target_availability_and_button_wait(
        self,
    ) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monster_name_windows = [Mock() for _index in range(3)]
        for window in mock.monster_name_windows:
            window.add_text.side_effect = (
                lambda text, x, y, **kwargs: WindowText(
                    text,
                    x,
                    y,
                    **kwargs,
                )
            )
        mock.monster_name_texts = [
            WindowText(f"monster-{index}", 0, 0, color=4)
            for index in range(3)
        ]
        mock.phase = BattleMockPhase.TARGET
        mock.selectable_target_indexes = (0, 2)

        mock._refresh_monster_name_colors()

        self.assertEqual(
            [placement.color for placement in mock.monster_name_texts],
            [5, 4, 5],
        )

        mock.phase = BattleMockPhase.INITIAL
        mock.selectable_target_indexes = ()
        mock._refresh_monster_name_colors()

        self.assertEqual(
            [placement.color for placement in mock.monster_name_texts],
            [5, 5, 5],
        )

    def test_party_status_appears_after_every_party_member_lands(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        command_window = Mock()
        party_status_windows = [Mock(), Mock(), Mock()]
        mock.windows = [command_window, *party_status_windows]
        mock.party_status_windows = party_status_windows
        mock.monster_name_windows = []
        mock.escape_message_window = Mock()
        mock.escape_started_message_window = Mock()
        mock.escape_choice_window = Mock()
        mock.command_window = command_window
        mock.phase = BattleMockPhase.ENTRANCE

        mock.entrance_animation_frame = PARTY_ENTRANCE_COMPLETE_FRAME - 1
        mock._draw_windows()
        command_window.draw.assert_called_once_with()
        for status_window in party_status_windows:
            status_window.draw.assert_not_called()

        mock.entrance_animation_frame = PARTY_ENTRANCE_COMPLETE_FRAME
        mock._draw_windows()
        for status_window in party_status_windows:
            status_window.draw.assert_called_once_with()

        for status_window in party_status_windows:
            status_window.reset_mock()
        mock.phase = BattleMockPhase.ESCAPE_MESSAGE
        mock._draw_windows()
        for status_window in party_status_windows:
            status_window.draw.assert_not_called()

        mock.phase = BattleMockPhase.ESCAPE
        mock._draw_windows()
        for status_window in party_status_windows:
            status_window.draw.assert_not_called()

    def test_escaping_member_status_is_hidden_when_running_starts(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        command_window = Mock()
        party_status_windows = [Mock(), Mock(), Mock()]
        mock.windows = [command_window, *party_status_windows]
        mock.party_status_windows = party_status_windows
        mock.monsters = ()
        mock.monster_name_windows = []
        mock.command_window = command_window
        mock.phase = BattleMockPhase.ESCAPE_MEMBER
        mock.escape_actor_index = 1
        mock.escape_start_frame_by_party_index = {1: 0}
        mock.escaped_party_indexes = {0}

        mock._draw_windows()

        command_window.draw.assert_called_once_with()
        party_status_windows[0].draw.assert_not_called()
        party_status_windows[1].draw.assert_not_called()
        party_status_windows[2].draw.assert_called_once_with()

    def test_overlapping_escape_hides_each_running_members_status(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        party_status_windows = [Mock(), Mock(), Mock(), Mock()]
        mock.windows = party_status_windows
        mock.party_status_windows = party_status_windows
        mock.monsters = ()
        mock.monster_name_windows = []
        mock.command_window = Mock()
        mock.phase = BattleMockPhase.ESCAPE_MEMBER
        mock.escape_start_frame_by_party_index = {0: 0, 1: 4}
        mock.escaped_party_indexes = {2}

        mock._draw_windows()

        for window in party_status_windows[:3]:
            window.draw.assert_not_called()
        party_status_windows[3].draw.assert_called_once_with()

    def test_cancel_input_opens_the_global_command_menu(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.phase = BattleMockPhase.COMMAND
        mock.input_reader = Mock()
        mock.input_reader.poll.return_value = InputState(
            cancel=InputButton(triggered=True, held=True)
        )
        mock._open_global_command_menu = Mock()

        with patch("tools.screen_mocks.battle.pyxel.quit") as quit_game:
            mock.update()

        quit_game.assert_not_called()
        mock._open_global_command_menu.assert_called_once_with()

    def test_member_attack_effects_apply_to_a_living_monster(self) -> None:
        for effect, state_field in (
            (AdditionalEffect.POISON, "poisoned"),
            (AdditionalEffect.SLEEP, "sleeping"),
            (AdditionalEffect.CONFUSE, "confused"),
            (AdditionalEffect.STUN, "stunned"),
            (AdditionalEffect.DEFENSE_DOWN, "defense_modifier"),
        ):
            with self.subTest(effect=effect):
                monster = _damage_test_monster()
                mock = BattleScreenMock.__new__(BattleScreenMock)
                mock.monsters = (monster,)
                mock._show_battle_popup = Mock()

                with patch("scenes.battle.random.randint", return_value=2):
                    applied = mock._apply_additional_effects_to_monster(
                        0,
                        (effect,),
                    )

                self.assertEqual(applied, (effect,))
                self.assertTrue(getattr(monster.state, state_field))
                mock._show_battle_popup.assert_not_called()

    def test_party_attack_reports_only_an_applied_instant_death(self) -> None:
        for damage, is_hit, should_show in ((1, True, True), (10, True, False), (0, False, False)):
            with self.subTest(damage=damage, is_hit=is_hit):
                monster = _damage_test_monster(hp=10)
                mock = BattleScreenMock.__new__(BattleScreenMock)
                mock.monsters = (monster,)
                mock.attack_presentation = _attack_presentation(
                    0, damage, (), None, is_hit=is_hit,
                    additional_effects=(AdditionalEffect.DEATH,),
                )
                mock.localizer = Localizer(Language.JAPANESE)
                mock.texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
                font = Mock()
                font.text_width.side_effect = lambda text: len(text) * 8
                mock.action_popup_window = Window(60, 0, 4, 7, font=font)
                mock.battle_popup = BattleTimedPopup()

                mock._start_party_attack_motion(monster.state.hp)
                if should_show:
                    for _ in range(6):
                        self.assertIs(mock.phase, BattleMockPhase.INSTANT_DEATH_WAIT)
                        self.assertTrue(mock.battle_popup.visible)
                        self.assertEqual(monster.state.hp, 10)
                        self.assertEqual(mock.attack_presentation.elapsed_frame, 0)
                        mock._update_battle(InputState())
                self.assertIs(mock.phase, BattleMockPhase.ATTACK_PRESENTATION)
                mock.attack_presentation.elapsed_frame = ATTACK_HIT_START_FRAME - 1
                with patch("scenes.battle.play_se"):
                    mock._update_attack_presentation()

                self.assertEqual(monster.is_alive, not is_hit)
                self.assertEqual(mock.battle_popup.visible, should_show)
                if should_show:
                    window = mock.action_popup_window
                    self.assertEqual(window.texts, (WindowText("ひっさつのいちげき", 2, 2),))
                    self.assertEqual((window.x + window.width, window.y), (64, 0))
                    self.assertEqual(mock.battle_popup.frames_remaining, BATTLE_POPUP_FRAME_COUNT - 6)

    def test_second_hand_instant_death_accounts_for_both_hits(self) -> None:
        for hp, expected in ((10, BattleMockPhase.ATTACK_PRESENTATION),
                             (11, BattleMockPhase.INSTANT_DEATH_WAIT)):
            with self.subTest(hp=hp):
                mock = BattleScreenMock.__new__(BattleScreenMock)
                first = _attack_presentation(0, 6, (), None)
                second = _attack_presentation(
                    0, 4, (), None, additional_effects=(AdditionalEffect.DEATH,),
                )
                mock.attack_presentation = BattleAttackPresentation(
                    target_index=0, strikes=first.strikes + second.strikes,
                )
                mock._start_party_attack_motion(hp)
                self.assertIs(mock.phase, expected)

    def test_enemy_instant_death_popup_precedes_party_defeat_message(self) -> None:
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (SimpleNamespace(hp=10),)
        actor = SimpleNamespace(physical_attack=1, additional_effects=(AdditionalEffect.DEATH,))
        mock._resolve_monster_attack = Mock(return_value=(0, SimpleNamespace(hit=True, damage=1)))
        mock._resolve_monster_attack_additional_effects = Mock(return_value=actor.additional_effects)
        mock.defending_party_indexes = set()
        mock.localizer = Localizer(Language.JAPANESE)
        mock.texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
        font = Mock()
        font.text_width.side_effect = lambda text: len(text) * 8
        mock.action_popup_window = Window(60, 0, 4, 7, font=font)
        mock.battle_popup = BattleTimedPopup()
        mock._refresh_party_hp_text = Mock()
        mock._remove_defeated_party_from_timeline = Mock()
        mock._begin_defeat_message = Mock()

        with patch("scenes.battle.play_se") as play_se:
            mock._begin_standard_monster_attack(actor, target_indexes=(0,))
            for _ in range(6):
                self.assertIs(mock.phase, BattleMockPhase.INSTANT_DEATH_WAIT)
                self.assertTrue(mock.battle_popup.visible)
                self.assertEqual(mock.party[0].hp, 10)
                play_se.assert_not_called()
                mock._update_battle(InputState())
            self.assertIs(mock.phase, BattleMockPhase.MONSTER_ACTION)
            play_se.assert_called_once()
        mock._finish_monster_attack()

        self.assertEqual(mock.party[0].hp, 0)
        window = mock.action_popup_window
        self.assertEqual(window.texts, (WindowText("ひっさつのいちげき", 2, 2),))
        self.assertEqual((window.x, window.y), (0, 0))
        self.assertEqual(mock.battle_popup.frames_remaining, BATTLE_POPUP_FRAME_COUNT - 6)
        for _ in range(mock.battle_popup.frames_remaining - 1):
            mock.battle_popup.update()
            mock._finish_monster_attack()
        mock._begin_defeat_message.assert_not_called()
        mock.battle_popup.update()
        mock._finish_monster_attack()
        mock._begin_defeat_message.assert_called_once_with()

    def test_mage_masher_silences_a_spellcasting_monster(self) -> None:
        monster = _damage_test_monster()
        monster.spell_keys = ("SLEEP",)
        member = SimpleNamespace(has_skill=Mock(return_value=False))
        weapon = load_mock_items()["MAGE MASHER"]
        result = SimpleNamespace(
            hit=True,
            adjusted_hit=100,
            critical=False,
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (monster,)

        monster.resistances = frozenset((ResistanceType.DEATH,))
        with patch("scenes.battle.random.randint", side_effect=(0, 3)) as randint:
            effects, resisted = mock._resolve_member_attack_additional_effects(
                member,
                weapon,
                monster,
                result,
            )
            applied = mock._apply_additional_effects_to_monster(0, effects)

        self.assertEqual(effects, (AdditionalEffect.SILENCE,))
        self.assertIsNone(resisted)
        self.assertEqual(applied, (AdditionalEffect.SILENCE,))
        self.assertEqual(monster.state.silenced, 3)
        self.assertEqual(randint.call_args_list, [call(0, 99), call(3, 4)])

    def test_weapon_stun_uses_death_resistance_independently_of_boss_flag(self) -> None:
        monster = _damage_test_monster()
        member = SimpleNamespace(has_skill=Mock(return_value=False))
        weapon = load_mock_items()["BRONZE SPEAR"]
        result = SimpleNamespace(hit=True, adjusted_hit=100, critical=False)
        mock = BattleScreenMock.__new__(BattleScreenMock)

        for is_boss, resistances, expected in (
            (True, (), (AdditionalEffect.STUN,)),
            (False, (ResistanceType.DEATH,), ()),
        ):
            with self.subTest(is_boss=is_boss, resistances=resistances):
                monster.boss_type = int(is_boss)
                monster.resistances = frozenset(resistances)
                with patch("scenes.battle.random.randint", return_value=15):
                    effects, resisted = mock._resolve_member_attack_additional_effects(
                        member, weapon, monster, result,
                    )
                self.assertEqual(effects, expected)
                self.assertIsNone(resisted)

    def test_silence_additional_effect_ignores_a_monster_without_spells(self) -> None:
        monster = _damage_test_monster()
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.monsters = (monster,)

        applied = mock._apply_additional_effects_to_monster(
            0,
            (AdditionalEffect.SILENCE,),
        )

        self.assertEqual(applied, ())
        self.assertEqual(monster.state.silenced, 0)

    def test_lethal_and_death_weapon_are_merged_into_one_check(self) -> None:
        member = SimpleNamespace(has_skill=Mock(return_value=True))
        weapon = SimpleNamespace(additional_effect=AdditionalEffect.DEATH)

        candidates = BattleScreenMock._effect_candidates_for_member_attack(
            member,
            weapon,
        )

        self.assertEqual(candidates, ((AdditionalEffect.DEATH, True),))

    def test_weapon_effect_and_lethal_share_one_random_roll(self) -> None:
        member = SimpleNamespace(has_skill=Mock(return_value=True))
        weapon = SimpleNamespace(additional_effect=AdditionalEffect.POISON)
        monster = SimpleNamespace(
            is_boss=False,
            weaknesses=frozenset(),
            resistances=frozenset(),
        )
        result = SimpleNamespace(
            hit=True,
            adjusted_hit=100,
            critical=False,
        )
        mock = BattleScreenMock.__new__(BattleScreenMock)

        with patch(
            "scenes.battle.random.randint",
            return_value=0,
        ) as randint:
            effects, resisted = mock._resolve_member_attack_additional_effects(
                member,
                weapon,
                monster,
                result,
            )

        self.assertEqual(
            effects,
            (AdditionalEffect.POISON, AdditionalEffect.DEATH),
        )
        self.assertIsNone(resisted)
        randint.assert_called_once_with(0, 99)

    def test_enemy_attack_effects_apply_to_a_living_member(self) -> None:
        for effect, state_field in (
            (AdditionalEffect.POISON, "poisoned"),
            (AdditionalEffect.SLEEP, "sleeping"),
            (AdditionalEffect.CONFUSE, "confused"),
            (AdditionalEffect.PARALIZE, "paralyzed"),
            (AdditionalEffect.STUN, "stunned"),
            (AdditionalEffect.DEFENSE_DOWN, "protection_level"),
        ):
            with self.subTest(effect=effect):
                member = load_mock_party(
                    load_mock_items(),
                    load_mock_skills(),
                    character_keys=(BATTLE_MOCK_PARTY_CHARACTER_KEYS[0],),
                    internal_level=MAX_INTERNAL_LEVEL,
                )[0]
                mock = BattleScreenMock.__new__(BattleScreenMock)
                mock.party = (member,)
                mock.party_visuals = (BattleMockCharacter(member, 0, 0, 0),)
                mock.localizer = Localizer(Language.JAPANESE)
                mock.focused_target_by_party_index = {0: 0}
                mock._refresh_party_hp_text = Mock()
                mock._show_battle_popup = Mock()

                with patch("scenes.battle.random.randint", return_value=2):
                    applied = mock._apply_additional_effects_to_member(
                        0,
                        (effect,),
                    )

                self.assertEqual(applied, (effect,))
                self.assertTrue(getattr(member, state_field))
                expected_focus = (
                    {0: 0}
                    if effect in (AdditionalEffect.POISON, AdditionalEffect.DEFENSE_DOWN)
                    else {}
                )
                self.assertEqual(mock.focused_target_by_party_index, expected_focus)
                mock._show_battle_popup.assert_not_called()

    def test_poisoned_focused_member_attacks_after_next_turn_poison_damage(self) -> None:
        member = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=(BATTLE_MOCK_PARTY_CHARACTER_KEYS[0],),
        )[0]
        visual = BattleMockCharacter(member, 0, 0, 0)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (member,)
        mock.party_visuals = (visual,)
        mock.timeline = (visual,)
        mock.escape_requested = False
        mock.escaped_party_indexes = set()
        mock.temporary_front_party_indexes = set()
        mock.defending_party_indexes = set()
        mock.focused_target_by_party_index = {0: 0}
        mock.monsters = (_damage_test_monster(),)
        mock.attack_poses = {}
        mock.action_offset_x = 0
        mock.action_motion_frame = 0
        mock.command_window = Mock()
        mock.target_cursor = Mock()
        mock._party_draw_position = Mock(return_value=(156, 64))
        mock._refresh_party_hp_text = Mock()
        mock._refresh_party_text_colors = Mock()
        mock._refresh_monster_name_colors = Mock()
        mock._active_member_attack_targets = Mock(return_value=(0,))

        mock._apply_additional_effects_to_member(0, (AdditionalEffect.POISON,))
        mock._clear_interrupted_focus_states()
        self.assertTrue(member.poisoned)
        self.assertEqual(mock.focused_target_by_party_index, {0: 0})
        starting_hp = member.hp

        mock._activate_timeline_head()

        self.assertEqual(member.hp, starting_hp - (member.max_hp + 15) // 16)
        self.assertIs(mock.phase, BattleMockPhase.ATTACK_PRESENTATION)
        self.assertTrue(mock.attack_presentation.is_focused)
        self.assertTrue(mock.action_forward_jump)
        self.assertEqual(mock.focused_target_by_party_index, {})
        mock.command_window.open.assert_not_called()

    def test_poison_with_incapacitation_still_cancels_focus(self) -> None:
        for effect in (
            AdditionalEffect.SLEEP,
            AdditionalEffect.PARALIZE,
            AdditionalEffect.STUN,
            AdditionalEffect.DEATH,
        ):
            with self.subTest(effect=effect):
                member = load_mock_party(
                    load_mock_items(),
                    load_mock_skills(),
                    character_keys=(BATTLE_MOCK_PARTY_CHARACTER_KEYS[0],),
                )[0]
                mock = BattleScreenMock.__new__(BattleScreenMock)
                mock.party = (member,)
                mock.focused_target_by_party_index = {0: 0}
                mock._refresh_party_hp_text = Mock()

                mock._apply_additional_effects_to_member(
                    0, (AdditionalEffect.POISON, effect)
                )

                self.assertEqual(mock.focused_target_by_party_index, {})

    def test_stun_skips_the_next_timeline_head_once(self) -> None:
        member = load_mock_party(
            load_mock_items(),
            load_mock_skills(),
            character_keys=(BATTLE_MOCK_PARTY_CHARACTER_KEYS[0],),
            internal_level=MAX_INTERNAL_LEVEL,
        )[0]
        member.stunned = True
        visual = BattleMockCharacter(member, 0, 0, 0)
        mock = BattleScreenMock.__new__(BattleScreenMock)
        mock.party = (member,)
        mock.party_visuals = (visual,)
        mock.timeline = (visual,)
        mock.defending_party_indexes = set()
        mock.focused_target_by_party_index = {0: 0}
        mock._remove_defeated_party_from_timeline = Mock()
        mock._party_is_defeated = Mock(return_value=False)
        mock._begin_front_promotion_if_needed = Mock(return_value=False)
        mock._apply_turn_start_hp_change = Mock(return_value=False)
        mock._start_timeline_animation = Mock()
        mock._refresh_party_hp_text = Mock()
        mock._refresh_party_text_colors = Mock()

        mock._activate_timeline_head()

        self.assertFalse(member.stunned)
        self.assertEqual(mock.focused_target_by_party_index, {})
        mock._start_timeline_animation.assert_called_once_with()
        stun = (AdditionalEffect.STUN,)
        self.assertEqual(mock._apply_additional_effects_to_member(0, stun), ())
        self.assertFalse(member.stunned)

        member.sleeping = 1
        mock._activate_timeline_head()

        self.assertEqual(member.sleeping, 0)
        self.assertEqual(mock._apply_additional_effects_to_member(0, stun), stun)


if __name__ == "__main__":
    unittest.main()
