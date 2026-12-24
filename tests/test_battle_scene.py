from __future__ import annotations

import unittest
from dataclasses import replace
from inspect import signature
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from tools._bootstrap import APP_ROOT
from tests.game_data_fixtures import (
    FIXTURE_DIR,
    load_fixture_records,
    load_mock_character_records,
    load_mock_items,
    load_mock_party,
    load_mock_skills,
    load_mock_spells,
)

from field import FieldPosition
from battle_commands import selectable_attack_target_indexes
from battle_physical import PhysicalAttackResult
from battle_timeline import TimelineEntry, TimelineOrder
from game import (
    SE_CHANNEL,
    ENCOUNTER_JINGLE_ID,
    Game,
)
from input import Direction, InputButton, InputDevice, InputState
from localization import Localizer
from item import ItemSpecial
from member import EquipmentSlot, FormationRow
from monster import MonsterSpecialAction
from battle_layout import (
    MONSTER_AREA_BOTTOM,
    MonsterPlacement,
    monster_front_rows,
    monster_layout,
    monster_revival_placement_available,
)
from monster_ai import MonsterAction
from resistance import ResistanceType
from resources import FontResources
from resources.maps import MapRandomEncounter
from rendering import (
    DEFAULT_FADE_FRAME_COUNT,
    DIMMED_PALETTE,
    ENCOUNTER_TRANSITION_FRAME_COUNT,
    EncounterTransition,
    FadePhase,
    FadeThroughBlack,
    MONOCHROME_PALETTE,
    PaletteShifter,
)
from scenes import BattleEncounter, BattleResult, BattleScene
from scenes.battle import (
    ATTACK_LIGHT_SE_ID,
    ATTACK_SLASH_SE_ID,
    BATTLE_BGM_ID,
    BATTLE_BOSS_BGM_ID,
    BATTLE_BOSS_TYPE_2_BGM_ID,
    BATTLE_CONFIRM_REPEAT_DELAY_FRAME_COUNT,
    BATTLE_CONFIRM_REPEAT_INTERVAL_FRAME_COUNT,
    DEAD_SPRITE_SOURCE_X,
    NEAR_DEATH_SPRITE_SOURCE_X,
    MONSTER_POSITIONS,
    MONSTER_DEATH_PALETTE,
    MONSTER_BLINK_FRAME_COUNT,
    MONSTER_INNER_STEEL_PALETTE,
    ESCAPE_MEMBER_STAGGER_FRAME_COUNT,
    ESCAPE_RUN_SPEED,
    FORMATION_MOVE_FRAME_COUNT,
    INNER_STEEL_CYCLE_FRAMES,
    INNER_STEEL_PALETTE,
    SPELL_EFFECT_FLASH_PALETTE,
    UNSELECTABLE_TARGET_PALETTE,
    BattleCharacter,
    BattleMonster,
    BattleAttackPresentation,
    BattleAttackStrike,
    BattleGlobalCommand,
    BattlePhase,
    FormationAnimationCompletion,
    TIMELINE_BASE_X,
    TIMELINE_BASE_Y,
    TIMELINE_DROP_DISTANCE,
    TIMELINE_INTERRUPT_ENTRY_FRAME_COUNT,
    TIMELINE_INTERRUPT_SLIDE_FRAME_COUNT,
    TIMELINE_SLOT_SPACING,
    monster_slot_indexes,
)
from state import Language, LaunchMode, SaveData, Settings
from systems import (
    BattleProgression,
    DungeonExitReturn,
    EncounterAdvance,
    EncounterFormation,
    EnemyProgressionData,
    InventorySystem,
)
from text_catalog import TextCatalog
from ui import LocalizedWindowTextFactory, POSITIVE_COLOR, WindowFactory
from ui.status_menu import StatusMenuOverlay
from ui.tagged_text import TextColor, split_tagged_text


class BattlePhysicalSoundTest(unittest.TestCase):
    def scene(self, strikes, *, is_iai=False, target_side="enemy"):
        scene = BattleScene.__new__(BattleScene)
        scene.monsters = tuple(
            SimpleNamespace(is_alive=True, is_front_row=True, state=Mock())
            for _ in range(2)
        )
        scene.party = (SimpleNamespace(hp=100, take_damage=Mock()),)
        scene._apply_additional_effects_to_monster = Mock(return_value=())
        scene._apply_additional_effects_to_member = Mock(return_value=())
        scene._refresh_party_hp_text = Mock()
        scene._begin_action_return = Mock()
        scene.attack_presentation = BattleAttackPresentation(
            0, strikes, is_iai=is_iai, target_side=target_side
        )
        return scene

    @staticmethod
    def strike(*, critical=False, hit=True, frame=1, se_id=ATTACK_SLASH_SE_ID):
        return BattleAttackStrike(
            damage=7 if hit else 0, poses=(), effect_row=None,
            motion_start_frame=0, hit_start_frame=frame,
            is_hit=hit, is_critical=critical, sound_effect_id=se_id,
        )

    def test_dual_wield_plays_each_weapons_sound_once_even_on_critical_hits(self):
        for target_side in ("enemy", "ally"):
            for critical_hand in (None, 0, 1):
                with self.subTest(target_side=target_side, critical_hand=critical_hand):
                    sounds = (ATTACK_SLASH_SE_ID, ATTACK_LIGHT_SE_ID)
                    scene = self.scene(tuple(
                        self.strike(critical=index == critical_hand, frame=1 + index * 2,
                                    se_id=se_id)
                        for index, se_id in enumerate(sounds)
                    ), target_side=target_side)
                    with patch("scenes.battle.play_se") as sound:
                        for _ in range(4):
                            scene._update_attack_presentation()
                    self.assertEqual(sound.call_args_list, [call(se_id) for se_id in sounds])

    def test_critical_flag_on_a_miss_does_not_play_sound(self):
        scene = self.scene((self.strike(critical=True, hit=False),))
        with patch("scenes.battle.play_se") as sound:
            scene._update_attack_presentation()
            scene._update_attack_presentation()
        sound.assert_not_called()
        scene.monsters[0].state.take_damage.assert_not_called()

    def test_iai_plays_one_sound_at_last_impact_even_on_critical_hits(self):
        for critical_target, critical_hit in ((None, True), (0, True), (1, True), (0, False)):
            with self.subTest(critical_target=critical_target, critical_hit=critical_hit):
                strikes = tuple(
                    self.strike(critical=index == critical_target,
                                hit=critical_hit if index == critical_target else True,
                                frame=1 + index * 2)
                    for index in range(2)
                )
                for index, strike in enumerate(strikes):
                    strike.target_index = index
                scene = self.scene(strikes, is_iai=True)
                with patch("scenes.battle.play_se") as sound:
                    scene._update_attack_presentation()
                    scene._update_attack_presentation()
                    sound.assert_not_called()
                    scene._update_attack_presentation()
                    scene._update_attack_presentation()
                sound.assert_called_once()


class BattlePaletteLifecycleTest(unittest.TestCase):
    def test_monster_inner_steel_pulses_once_without_blinking_or_tinting_the_shadow(self) -> None:
        colors = [0] * 62
        remap = Mock()
        shifter = PaletteShifter(colors, remap)
        for name in (DIMMED_PALETTE, MONOCHROME_PALETTE):
            shifter.define_variant(name, shifter.base_colors)
        record = load_fixture_records("monsters.json")[0]
        actor = BattleMonster.from_record({**record, "special": "不"}, is_front_row=True)
        actor.state.poisoned = True
        scene = BattleScene.__new__(BattleScene)
        scene.palette_shifter = shifter
        scene.monsters = (actor,)
        scene.phase = BattlePhase.MONSTER_ACTION
        scene.blinking_monster_index = 0
        scene._monster_draw_position = Mock(return_value=(0, 0))
        events = Mock()
        events.attach_mock(remap, "remap")
        scene._draw_monster_shadow = events.shadow
        scene._draw_monster_image = events.body
        strengths = []
        for remaining in reversed(range(MONSTER_BLINK_FRAME_COUNT + 1)):
            scene.monster_blink_frames_remaining = remaining
            events.reset_mock()
            scene._sync_monster_inner_steel_palette()
            scene._draw_monsters()
            self.assertEqual(events.mock_calls[0], call.shadow(actor, 0, 0))
            events.body.assert_called_once()
            self.assertLessEqual(len(colors), 256)
            if shifter.has_variant(MONSTER_INNER_STEEL_PALETTE):
                self.assertEqual(events.mock_calls[1], call.remap(0, 186))
                self.assertEqual(events.mock_calls[-1], call.remap())
                strengths.append(colors[186])
        peak = len(strengths) // 2
        self.assertEqual(len(strengths), 11)
        self.assertEqual(strengths[:peak], strengths[peak + 1:][::-1])
        self.assertEqual(len(set(strengths[:peak + 1])), peak + 1)
        self.assertEqual(strengths[peak], max(strengths))
        self.assertEqual(len(colors), 186)

        scene.monster_blink_frames_remaining = MONSTER_BLINK_FRAME_COUNT // 2
        shifter.define_variant(SPELL_EFFECT_FLASH_PALETTE, shifter.base_colors)
        scene._sync_monster_inner_steel_palette()
        self.assertFalse(shifter.has_variant(MONSTER_INNER_STEEL_PALETTE))
        self.assertEqual(len(colors), 248)

    def test_inner_steel_waits_for_a_free_slot_and_pulses_through_selection(self) -> None:
        colors = [0x000000] * 62
        remap = Mock()
        shifter = PaletteShifter(colors, remap)
        for name in (DIMMED_PALETTE, MONOCHROME_PALETTE, SPELL_EFFECT_FLASH_PALETTE):
            shifter.define_variant(name, shifter.base_colors)
        skills = load_mock_skills()
        member = load_mock_party(load_mock_items(), skills, character_keys=("Fiora",))[0]
        member.skills.append(skills["Inner Steel"])
        member.hp = 1
        scene = BattleScene.__new__(BattleScene)
        scene.palette_shifter = shifter
        scene.party = (member,)
        scene.party_visuals = (BattleCharacter(member, 0, 0, 0),)
        scene.character_sprites = object()
        scene.active_party_index = 0
        scene.phase = BattlePhase.COMMAND
        scene.command_window = SimpleNamespace(is_open=True)
        scene.global_command_window = SimpleNamespace(is_open=True)
        scene._update_battle = Mock()

        scene.update(InputState())
        self.assertFalse(shifter.has_variant(INNER_STEEL_PALETTE))
        self.assertTrue(shifter.has_variant(SPELL_EFFECT_FLASH_PALETTE))
        self.assertEqual(len(colors), 248)
        shifter.remove_variant(SPELL_EFFECT_FLASH_PALETTE)
        scene.command_window.is_open = False
        scene.update(InputState())
        self.assertFalse(shifter.has_variant(INNER_STEEL_PALETTE))

        scene.command_window.is_open = True
        scene.update(InputState())
        self.assertEqual(scene.inner_steel_frame, 0)
        self.assertEqual(colors[186], 0x000000)
        for _ in range(24):
            scene.update(InputState())
        self.assertEqual(scene.inner_steel_frame, 24)
        self.assertEqual(colors[186], 0x651414)  # DA2's channel truncation at the peak
        for _ in range(22):
            scene.update(InputState())
        end_color = colors[186]
        for _ in range(9):
            scene.update(InputState())
            self.assertEqual(colors[186], end_color)
        self.assertEqual(scene.inner_steel_frame, INNER_STEEL_CYCLE_FRAMES - 1)
        scene.update(InputState())
        self.assertEqual(colors[186], 0x000000)

        phases = (
            BattlePhase.TARGET, BattlePhase.COMMAND, BattlePhase.COVER_TARGET,
            BattlePhase.COMMAND, BattlePhase.SPELL, BattlePhase.ACTION_TARGET,
            BattlePhase.SPELL, BattlePhase.COMMAND, BattlePhase.ITEM,
            BattlePhase.ACTION_TARGET, BattlePhase.ITEM, BattlePhase.COMMAND,
            BattlePhase.GLOBAL_COMMAND, BattlePhase.INSPECT_TARGET,
        )
        next_phases = iter(phases)
        scene._update_battle.side_effect = lambda _input: setattr(scene, "phase", next(next_phases))
        with patch("scenes.battle.pyxel.blt") as blt:
            for frame, phase in enumerate(phases, start=1):
                with self.subTest(frame=frame, phase=phase):
                    scene.update(InputState())
                    self.assertEqual(scene.inner_steel_frame, frame)
                    self.assertTrue(shifter.has_variant(INNER_STEEL_PALETTE))
                    self.assertFalse(shifter.has_variant(UNSELECTABLE_TARGET_PALETTE))
                    self.assertEqual(len(colors), 248)
                    remap.reset_mock()
                    blt.reset_mock()
                    scene._draw_party_body(0, 172, 64, 0, 16)
                    blt.assert_called_once()
                    self.assertEqual(remap.call_args_list[0], call(0, 186))
                    self.assertEqual(remap.call_args_list[-1], call())

        scene._update_battle.side_effect = None
        scene.phase = BattlePhase.ACTION_PRESENTATION
        scene.update(InputState())
        self.assertFalse(shifter.has_variant(INNER_STEEL_PALETTE))
        self.assertEqual(len(colors), 186)

        member.hp = member.max_hp
        scene.inner_steel_recovery_index = 0
        scene.phase = BattlePhase.COMMAND
        scene.update(InputState())
        scene.phase = BattlePhase.ITEM
        for _ in range(INNER_STEEL_CYCLE_FRAMES - 1):
            scene.update(InputState())
        self.assertEqual(scene.inner_steel_frame, INNER_STEEL_CYCLE_FRAMES - 1)
        self.assertEqual(scene.inner_steel_flashing_indexes, (0,))
        self.assertIsNone(scene.inner_steel_recovery_index)
        scene.update(InputState())
        self.assertFalse(shifter.has_variant(INNER_STEEL_PALETTE))

        scene.phase = BattlePhase.TARGET
        scene.update(InputState())
        self.assertTrue(shifter.has_variant(UNSELECTABLE_TARGET_PALETTE))
        member.hp = 1
        scene.update(InputState())
        self.assertTrue(shifter.has_variant(INNER_STEEL_PALETTE))
        self.assertFalse(shifter.has_variant(UNSELECTABLE_TARGET_PALETTE))

        scene.release_palette_variants()
        self.assertEqual(len(colors), 186)

    def test_repeated_battles_release_palette_slots_at_every_exit(self) -> None:
        colors = list(range(62))
        shifter = PaletteShifter(colors, Mock())
        base = shifter.base_colors
        shifter.define_variant(DIMMED_PALETTE, base)
        shifter.define_variant(MONOCHROME_PALETTE, base)

        for battle_number in range(6):
            scene = BattleScene.__new__(BattleScene)
            scene.palette_shifter = shifter
            scene._sync_unselectable_target_palette()
            self.assertEqual(len(colors), 248)
            if battle_number % 2:
                shifter.remove_variant(UNSELECTABLE_TARGET_PALETTE)
                shifter.define_variant(MONSTER_DEATH_PALETTE, base)
            else:
                shifter.remove_variant(UNSELECTABLE_TARGET_PALETTE)
                shifter.define_variant(SPELL_EFFECT_FLASH_PALETTE, base)

            scene.release_palette_variants()

            self.assertEqual(len(colors), 186)


class BattleEncounterTest(unittest.TestCase):
    def test_encounter_keeps_order(self) -> None:
        encounter = BattleEncounter(("Giant Spider", "Coyote"))

        self.assertEqual(encounter.monster_keys, ("Giant Spider", "Coyote"))
        self.assertFalse(encounter.surprise_enabled)
        self.assertTrue(encounter.escape_command_enabled)

    def test_encounter_requires_boolean_escape_setting(self) -> None:
        with self.assertRaises(TypeError):
            BattleEncounter(("Coyote",), escape_command_enabled=None)

    def test_battle_start_promotes_every_monster_when_all_are_rear(self) -> None:
        monster = SimpleNamespace(width=64, height=64)
        self.assertEqual(
            monster_front_rows(((monster, 0), (monster, 1))),
            (True, True),
        )

    def test_battle_start_resolves_rows_from_standard_display_slots(self) -> None:
        monster = SimpleNamespace(width=64, height=64)
        self.assertEqual(
            monster_front_rows((monster, slot) for slot in range(5)),
            (False, False, True, True, True),
        )

    def test_standard_first_monster_keeps_all_five_slots(self) -> None:
        monsters = tuple(
            SimpleNamespace(width=64, height=64) for _ in range(5)
        )

        self.assertEqual(monster_slot_indexes(monsters), (0, 1, 2, 3, 4))

    def test_three_monsters_start_with_two_front_and_one_rear(self) -> None:
        for first_height in (64, 96):
            with self.subTest(first_height=first_height):
                monsters = (
                    SimpleNamespace(width=64, height=first_height),
                    SimpleNamespace(width=64, height=64),
                    SimpleNamespace(width=64, height=64),
                )

                layout = monster_layout(monsters)

                self.assertEqual(layout.slot_indexes, (0, 2, 3))
                self.assertEqual(
                    layout.positions,
                    ((4, 64 if first_height == 96 else 48), (68, 16), (68, 80)),
                )
                self.assertEqual(
                    monster_front_rows(zip(monsters, layout.slot_indexes)),
                    (False, True, True),
                )

    def test_other_standard_lineups_keep_their_initial_slots(self) -> None:
        for count in (0, 1, 2, 4, 5):
            with self.subTest(count=count):
                monsters = tuple(
                    SimpleNamespace(width=64, height=64) for _ in range(count)
                )
                self.assertEqual(monster_slot_indexes(monsters), tuple(range(count)))

    def test_64_by_96_first_monster_skips_the_second_rear_slot(self) -> None:
        monsters = (
            SimpleNamespace(width=64, height=96),
            SimpleNamespace(width=64, height=64),
            SimpleNamespace(width=64, height=64),
            SimpleNamespace(width=64, height=64),
        )
        layout = monster_layout(monsters)

        self.assertEqual(layout.slot_indexes, (0, 2, 3, 4))
        self.assertEqual(
            layout.positions,
            ((4, 64), (68, 16), (68, 80), (68, 144)),
        )
        self.assertEqual(
            monster_front_rows(zip(monsters, layout.slot_indexes)),
            (False, True, True, True),
        )

    def test_64_by_96_first_monster_leaves_out_a_fifth_monster(self) -> None:
        monsters = tuple(
            SimpleNamespace(width=64, height=96 if index == 0 else 64)
            for index in range(5)
        )

        layout = monster_layout(monsters)
        self.assertEqual(layout.monster_indexes, (0, 1, 2, 3))
        self.assertEqual(layout.slot_indexes, (0, 2, 3, 4))

    def test_tall_front_monster_is_lowered_to_separate_the_names(self) -> None:
        monsters = (
            SimpleNamespace(width=64, height=64),
            SimpleNamespace(width=64, height=96),
        )

        layout = monster_layout(monsters)

        self.assertEqual(layout.monster_indexes, (0, 1))
        self.assertEqual(layout.positions, ((4, 48), (68, 32)))
        self.assertEqual(monster_front_rows(zip(monsters, layout.slot_indexes)), (False, True))

    def test_two_tall_monsters_and_one_small_monster_fit_without_overlap(self) -> None:
        for heights, positions in (
            ((96, 96, 64), ((4, 64), (68, 32), (68, 128))),
            ((96, 64, 96), ((4, 64), (68, 16), (68, 96))),
        ):
            with self.subTest(heights=heights):
                monsters = tuple(SimpleNamespace(width=64, height=h) for h in heights)
                layout = monster_layout(monsters)
                self.assertEqual(monster_slot_indexes(monsters), layout.slot_indexes)
                self.assertEqual(layout.monster_indexes, (0, 1, 2))
                self.assertEqual(layout.positions, positions)
                for index, ((x, y), monster) in enumerate(zip(layout.positions, monsters)):
                    self.assertLessEqual(y + monster.height, MONSTER_AREA_BOTTOM)
                    for (other_x, other_y), other in zip(
                        layout.positions[index + 1:], monsters[index + 1:]
                    ):
                        self.assertTrue(
                            x + monster.width <= other_x or other_x + other.width <= x
                            or y + monster.height <= other_y or other_y + other.height <= y
                        )
                self.assertEqual(
                    monster_front_rows(zip(monsters, layout.slot_indexes)),
                    tuple(x == 68 for x, _ in layout.positions),
                )

    def test_rear_second_slot_can_fit_an_enemy_after_front_slots_fill(self) -> None:
        monsters = tuple(SimpleNamespace(width=64, height=h) for h in (64, 96, 64, 64, 64))

        layout = monster_layout(monsters)

        self.assertEqual(layout.monster_indexes, (0, 1, 2, 3))
        self.assertEqual(layout.positions, ((4, 48), (68, 32), (68, 128), (4, 112)))

    def test_tall_front_monster_leaves_room_for_the_second_rear_name(self) -> None:
        monsters = tuple(SimpleNamespace(width=64, height=h) for h in (64, 64, 96, 64))

        layout = monster_layout(monsters)

        self.assertEqual(layout.positions, ((4, 48), (68, 16), (68, 96), (4, 112)))

    def test_large_square_monster_reserves_the_rear_and_allows_one_lower_front(self) -> None:
        large = SimpleNamespace(width=96, height=96)
        small = SimpleNamespace(width=64, height=64)
        tall = SimpleNamespace(width=64, height=96)

        layout = monster_layout((large, tall, small, small))

        self.assertEqual(layout.monster_indexes, (0, 2))
        self.assertEqual(layout.slot_indexes, (0, 3))
        self.assertEqual(layout.positions, ((20, 32), (68, 128)))

    def test_large_square_monster_may_appear_after_its_companion_in_encounter_order(self) -> None:
        large = SimpleNamespace(width=96, height=96)
        small = SimpleNamespace(width=64, height=64)

        layout = monster_layout((small, large, large, small))

        self.assertEqual(layout.monster_indexes, (0, 1))
        self.assertEqual(layout.slot_indexes, (3, 0))
        self.assertEqual(layout.positions, ((68, 128), (20, 32)))

    def test_wide_monster_is_centered_in_front_and_large_square_companion_slots(self) -> None:
        small = SimpleNamespace(width=64, height=64)
        wide = SimpleNamespace(width=96, height=64)
        square = SimpleNamespace(width=96, height=96)

        self.assertEqual(monster_layout((small, wide)).positions, ((4, 48), (84, 32)))

        layout = monster_layout((square, wide))
        self.assertEqual(layout.slot_indexes, (0, 3))
        self.assertEqual(layout.positions, ((20, 32), (84, 128)))
        square_placement = MonsterPlacement(0, *layout.positions[0], square.width, square.height)
        wide_placement = MonsterPlacement(3, *layout.positions[1], wide.width, wide.height)
        self.assertTrue(monster_revival_placement_available(square_placement, (wide_placement,)))
        self.assertTrue(monster_revival_placement_available(wide_placement, (square_placement,)))

    def test_large_square_boss_moves_down_only_when_fighting_alone_without_summons(self) -> None:
        records = {record["name_en"]: record for record in load_fixture_records("monsters.json")}
        items = load_mock_items()
        fonts = FontResources()
        settings = Settings()
        resources = Mock()
        resources.entry.return_value = SimpleNamespace(width=256, height=240)
        companion = records["Coyote"]
        for width, special, has_companion, expected_positions in (
            (96, "毒", False, ((20, 64),)),
            (96, "援", False, ((20, 32),)),
            (96, "呼", False, ((20, 32),)),
            (96, "毒", True, ((20, 32), (68, 128))),
            (64, "毒", False, ((4, 64),)),
        ):
            with self.subTest(width=width, special=special, has_companion=has_companion):
                boss = {
                    **records["Giant Spider"],
                    "is_boss": 1,
                    "width": width,
                    "height": 96,
                    "special": special,
                }
                keys = ("Giant Spider", "Coyote") if has_companion else ("Giant Spider",)
                scene = BattleScene(
                    settings=settings,
                    palette_shifter=Mock(base_colors=tuple(range(16))),
                    bgm=Mock(current_id=None),
                    resources=resources,
                    windows=WindowFactory(fonts.font_for(settings.language)),
                    font_6x8=fonts.font_for(Language.ENGLISH),
                    texts=TextCatalog.from_json(FIXTURE_DIR / "texts.json"),
                    item_catalog=items,
                    spells=load_mock_spells(),
                    inventory_system=InventorySystem(items),
                    character_records=load_mock_character_records(),
                    party=load_mock_party(items, load_mock_skills(), character_keys=("Fiora",)),
                    monster_records=(boss, companion),
                    encounter=BattleEncounter(keys),
                    attack_poses={},
                    spell_effect_renderer=Mock(),
                    spell_effects={},
                    fonts=fonts,
                )

                self.assertEqual(scene.monster_positions, expected_positions)
                self.assertTrue(all(monster.is_front_row for monster in scene.monsters))
                self.assertEqual(
                    selectable_attack_target_indexes(
                        attacker_is_front_row=True, weapon_reach=1, monsters=scene.monsters,
                    ),
                    tuple(range(len(keys))),
                )
                if special == "援":
                    self.assertEqual(
                        scene._monster_ally_placement(scene.monster_definitions_by_key["Coyote"]),
                        (3, (68, 128)),
                    )


class BattleSurpriseIntegrationTest(unittest.TestCase):
    @staticmethod
    def _member(
        agility: int,
        row: FormationRow,
        *,
        vigilant: bool = False,
        alive: bool = True,
    ) -> SimpleNamespace:
        return SimpleNamespace(
            adjusted_abilities=SimpleNamespace(agility=agility),
            formation_row=row,
            is_alive=alive,
            hp=1 if alive else 0,
            has_skill=lambda key: vigilant and key == "Vigilance",
        )

    @staticmethod
    def _scene(
        *members: SimpleNamespace,
        surprise_enabled: bool = True,
    ) -> BattleScene:
        scene = BattleScene.__new__(BattleScene)
        scene.party = members
        scene.party_visuals = tuple(
            SimpleNamespace(member=member) for member in members
        )
        scene.monsters = (SimpleNamespace(agility=12, is_alive=True),)
        scene.encounter = BattleEncounter(
            ("Coyote",),
            surprise_enabled=surprise_enabled,
        )
        scene.temporary_front_party_indexes = set()
        scene.escaped_party_indexes = set()
        scene.surprise_deferred_party_indexes = set()
        return scene

    def test_surprise_inverts_mixed_rows_without_mutating_members(self) -> None:
        front = self._member(10, FormationRow.FRONT)
        rear = self._member(10, FormationRow.BACK)
        scene = self._scene(front, rear)

        with patch("scenes.battle.pyxel.rndi", return_value=0):
            scene._prepare_surprise()

        self.assertTrue(scene.surprise_active)
        self.assertFalse(scene._party_member_is_front_row(0))
        self.assertTrue(scene._party_member_is_front_row(1))
        self.assertIs(front.formation_row, FormationRow.FRONT)
        self.assertIs(rear.formation_row, FormationRow.BACK)
        self.assertEqual(scene.surprise_pending_party_indexes, {0, 1})

    def test_all_front_party_stays_front_during_surprise(self) -> None:
        scene = self._scene(
            self._member(10, FormationRow.FRONT),
            self._member(10, FormationRow.FRONT),
        )

        with patch("scenes.battle.pyxel.rndi", return_value=0):
            scene._prepare_surprise()

        self.assertTrue(scene.surprise_active)
        self.assertTrue(scene._party_member_is_front_row(0))
        self.assertTrue(scene._party_member_is_front_row(1))
        self.assertEqual(scene._party_sprite_width(0, is_escaping=False), -16)
        self.assertEqual(scene._party_sprite_width(1, is_escaping=False), -16)

    def test_living_vigilance_owner_prevents_surprise(self) -> None:
        vigilant = self._member(10, FormationRow.FRONT, vigilant=True)
        scene = self._scene(vigilant)

        with patch("scenes.battle.pyxel.rndi", return_value=0):
            scene._prepare_surprise()

        self.assertFalse(scene.surprise_active)
        self.assertEqual(scene.surprise_prevented_by_index, 0)

        dead_vigilant = self._member(
            10,
            FormationRow.FRONT,
            vigilant=True,
            alive=False,
        )
        living = self._member(10, FormationRow.FRONT)
        scene = self._scene(dead_vigilant, living)
        with patch("scenes.battle.pyxel.rndi", return_value=0):
            scene._prepare_surprise()
        self.assertIsNone(scene.surprise_prevented_by_index)
        self.assertTrue(scene.surprise_active)

    def test_equipped_vigilance_prevents_surprise_until_removed(self) -> None:
        items = load_mock_items()
        member = load_mock_party(items, load_mock_skills(), character_keys=("Fiora",))[0]
        original_equipment = member.equipment
        radar = replace(items["IRON HELM"], special=ItemSpecial.VIGILANCE)
        member.equipment = original_equipment.replaced({EquipmentSlot.HEAD: radar})
        scene = self._scene(member)

        with patch("scenes.battle.pyxel.rndi", return_value=0):
            scene._prepare_surprise()
            self.assertFalse(scene.surprise_active)
            self.assertEqual(scene.surprise_prevented_by_index, 0)

            member.equipment = original_equipment
            scene._prepare_surprise()
            self.assertTrue(scene.surprise_active)
            self.assertIsNone(scene.surprise_prevented_by_index)

    def test_losing_roll_does_not_start_surprise(self) -> None:
        scene = self._scene(self._member(32, FormationRow.FRONT))

        with patch("scenes.battle.pyxel.rndi", return_value=31):
            scene._prepare_surprise()

        self.assertFalse(scene.surprise_roll.triggered)
        self.assertFalse(scene.surprise_active)

    def test_non_random_encounter_does_not_draw(self) -> None:
        scene = self._scene(
            self._member(10, FormationRow.FRONT),
            surprise_enabled=False,
        )

        with patch("scenes.battle.pyxel.rndi") as rndi:
            scene._prepare_surprise()

        rndi.assert_not_called()

    def test_low_danger_encounter_does_not_draw_or_skip_party_turns(self) -> None:
        game = Game.__new__(Game)
        game.debug_screen = None
        game.party = (Mock(is_alive=True),) * 3
        game.current_map = SimpleNamespace(
            random_encounter=MapRandomEncounter(1, "low", "neutral", False, False, False, False)
        )
        game.monsters = (object(),)
        game.encounter_system = Mock()
        game.encounter_system.generate_formation.return_value = EncounterFormation(
            ("Coyote",),
        )
        scene = self._scene(self._member(1, FormationRow.FRONT, vigilant=True))
        scene.encounter = game._create_random_battle_encounter()

        with patch("scenes.battle.pyxel.rndi", return_value=0) as rndi:
            scene._prepare_surprise()

        rndi.assert_not_called()
        self.assertFalse(scene.surprise_active)
        self.assertIsNone(scene.surprise_roll)
        self.assertIsNone(scene.surprise_prevented_by_index)
        self.assertEqual(scene.surprise_pending_party_indexes, set())
        self.assertTrue(scene._party_member_is_front_row(0))
        self.assertFalse(scene._skip_surprised_party_turn(0))

    def test_agility_average_includes_dead_battle_participants(self) -> None:
        scene = self._scene(
            self._member(32, FormationRow.FRONT, alive=False),
            self._member(0, FormationRow.FRONT),
        )

        with patch("scenes.battle.pyxel.rndi", return_value=0):
            scene._prepare_surprise()

        self.assertEqual(scene.surprise_roll.threshold, 1)
        self.assertTrue(scene.surprise_active)

    def test_repeated_party_handoffs_skip_until_every_member_was_reached(
        self,
    ) -> None:
        front = self._member(10, FormationRow.FRONT)
        rear = self._member(10, FormationRow.BACK)
        scene = self._scene(front, rear)
        first, second = (
            BattleCharacter(member, 0, 0, index)
            for index, member in enumerate(scene.party)
        )
        scene.party_visuals = (first, second)
        scene.timeline = (first, second)
        scene.defending_party_indexes = set()
        scene.command_cursor = Mock()
        scene.command_window = Mock()
        scene._refresh_party_text_colors = Mock()
        scene._start_timeline_animation = Mock()
        with patch("scenes.battle.pyxel.rndi", return_value=0):
            scene._prepare_surprise()

        self.assertEqual(scene._party_sprite_width(0, is_escaping=False), -16)
        self.assertEqual(scene._party_sprite_width(1, is_escaping=False), -16)
        reversed_positions = tuple(scene._party_sprite_x(index) for index in (0, 1))

        scene._activate_timeline_head()
        self.assertEqual(scene.surprise_pending_party_indexes, {1})
        self.assertEqual(scene._party_sprite_width(0, is_escaping=False), 16)
        self.assertEqual(scene._party_sprite_width(1, is_escaping=False), -16)
        self.assertEqual(tuple(scene._party_sprite_x(index) for index in (0, 1)), reversed_positions)

        scene._activate_timeline_head()
        self.assertEqual(scene.surprise_pending_party_indexes, {1})
        self.assertEqual(scene._party_sprite_width(0, is_escaping=False), 16)
        scene.timeline = (second, first)
        scene._activate_timeline_head()

        self.assertFalse(scene.surprise_active)
        self.assertEqual(scene._party_sprite_width(0, is_escaping=False), 16)
        self.assertEqual(scene._party_sprite_width(1, is_escaping=False), 16)
        self.assertIs(scene.phase, BattlePhase.FORMATION)
        self.assertIs(front.formation_row, FormationRow.FRONT)
        self.assertIs(rear.formation_row, FormationRow.BACK)
        self.assertEqual(scene._start_timeline_animation.call_count, 2)

        for _frame in range(8):
            scene._update_formation_animation()
        self.assertEqual(scene._start_timeline_animation.call_count, 3)

    def test_status_is_processed_before_the_single_surprise_skip(self) -> None:
        member = self._member(10, FormationRow.FRONT)
        member.sleeping = 2
        member.poisoned = False
        member.battle_healing = 0
        member.paralyzed = False
        member.stunned = False
        actor = BattleCharacter(member, 0, 0, 0)
        scene = self._scene(member)
        scene.party_visuals = (actor,)
        scene.timeline = (actor,)
        with patch("scenes.battle.pyxel.rndi", return_value=0):
            scene._prepare_surprise()
        scene.escape_requested = False
        scene.defending_party_indexes = set()
        scene.focused_target_by_party_index = {}
        scene.blinking_monster_index = None
        scene.monster_blink_frames_remaining = 0
        scene.command_cursor = Mock()
        scene.command_window = Mock()
        scene._refresh_party_text_colors = Mock()
        scene._start_timeline_animation = Mock()

        scene._activate_timeline_head()

        self.assertEqual(member.sleeping, 1)
        self.assertFalse(scene.surprise_active)
        scene._start_timeline_animation.assert_called_once_with()

    def test_monster_damage_or_evasion_for_last_unturned_member_restores_formation(self) -> None:
        for damage in (3, 0):
            with self.subTest(is_miss=damage == 0):
                self._check_surprise_attack_completion(damage)

    def _check_surprise_attack_completion(self, damage: int) -> None:
        scene = self._scene(
            self._member(10, FormationRow.FRONT),
            self._member(10, FormationRow.FRONT),
            self._member(10, FormationRow.BACK),
        )
        scene.party[2].hp = 10
        scene.party_visuals = tuple(
            BattleCharacter(member, 0, 0, index)
            for index, member in enumerate(scene.party)
        )
        scene.defending_party_indexes = set()
        scene.command_cursor = Mock()
        scene.command_window = Mock()
        scene._refresh_party_hp_text = Mock()
        scene._refresh_party_text_colors = Mock()
        scene._start_timeline_animation = Mock()
        scene._first_monster_action = None
        with patch("scenes.battle.pyxel.rndi", return_value=0):
            scene._prepare_surprise()

        first, second, third = scene.party_visuals
        scene.timeline = (first, second, third)
        scene._activate_timeline_head()
        scene.timeline = (second, third, first)
        scene._activate_timeline_head()
        enemy = SimpleNamespace(
            special_actions=(), additional_effects=(), physical_attack=3,
        )
        scene.timeline = (enemy, third, first, second)

        def begin_attack(*, hit: bool, damage: int) -> None:
            scene.monster_action = MonsterAction.ATTACK
            result = PhysicalAttackResult(hit, damage, adjusted_hit=10, hit_value=1 if hit else 0)
            with (
                patch.object(scene, "_resolve_monster_attack", return_value=(2, result)),
                patch("scenes.battle.play_se"),
            ):
                scene._begin_standard_monster_attack(enemy, target_indexes=(2,))

        begin_attack(hit=True, damage=0)
        scene._finish_monster_attack()
        self.assertEqual(scene.surprise_pending_party_indexes, {2})
        self.assertEqual(scene._party_sprite_width(2, is_escaping=False), -16)
        self.assertTrue(scene._party_member_is_front_row(2))

        begin_attack(hit=bool(damage), damage=damage)
        if not damage:
            self.assertEqual(scene._party_sprite_width(2, is_escaping=False), 16)
            self.assertTrue(scene._party_member_is_front_row(2))
        scene._finish_monster_attack()
        self.assertEqual(scene.party[2].hp, 10 - damage)
        self.assertFalse(scene.surprise_active)
        self.assertEqual(scene._party_sprite_width(2, is_escaping=False), 16)
        self.assertFalse(scene._party_member_is_front_row(2))
        self.assertIs(scene.phase, BattlePhase.FORMATION)
        self.assertEqual(scene._start_timeline_animation.call_count, 3)
        for _ in range(FORMATION_MOVE_FRAME_COUNT):
            scene._update_formation_animation()
        self.assertEqual(scene._start_timeline_animation.call_count, 4)

    def test_restore_keeps_survivors_front_when_original_front_died(self) -> None:
        defeated_front = self._member(10, FormationRow.FRONT, alive=False)
        living_rear = self._member(10, FormationRow.BACK)
        scene = self._scene(defeated_front, living_rear)
        scene.surprise_active = True
        scene.surprise_pending_party_indexes = set()
        scene.surprise_original_front_rows = {0: True, 1: False}
        scene.surprise_front_party_indexes = {1}
        scene.surprise_temporary_front_party_indexes = set()
        scene.command_cursor = Mock()
        scene.command_window = Mock()
        scene._refresh_party_text_colors = Mock()
        scene._start_timeline_animation = Mock()

        scene._restore_surprise_formation(
            FormationAnimationCompletion.START_TIMELINE
        )

        self.assertEqual(scene.temporary_front_party_indexes, {1})
        self.assertTrue(scene._party_member_is_front_row(1))
        self.assertIs(living_rear.formation_row, FormationRow.BACK)
        scene._start_timeline_animation.assert_called_once_with()

    def test_member_confused_during_surprise_walks_back_with_party(self) -> None:
        front = self._member(10, FormationRow.FRONT)
        rear = self._member(10, FormationRow.BACK)
        scene = self._scene(front, rear)
        scene.party_visuals = tuple(
            BattleCharacter(member, 0, 0, index)
            for index, member in enumerate(scene.party)
        )
        scene.defending_party_indexes = set()
        scene.command_cursor = Mock()
        scene.command_window = Mock()
        scene._refresh_party_text_colors = Mock()
        scene._start_timeline_animation = Mock()
        with patch("scenes.battle.pyxel.rndi", return_value=0):
            scene._prepare_surprise()

        rear.confused = 3
        scene.timeline = tuple(reversed(scene.party_visuals))
        scene._activate_timeline_head()
        self.assertTrue(scene._party_member_is_front_row(1))
        scene.timeline = scene.party_visuals
        scene._activate_timeline_head()

        self.assertEqual(scene.formation_actor_indexes, (0, 1))
        for _ in range(FORMATION_MOVE_FRAME_COUNT):
            scene._update_formation_animation()
        self.assertTrue(scene._party_member_is_front_row(0))
        self.assertFalse(scene._party_member_is_front_row(1))
        self.assertEqual(scene.surprise_original_front_rows, {})
        self.assertEqual(rear.confused, 3)

    def test_incapacitated_member_restores_on_first_actionable_turn(self) -> None:
        for status, value in (
            ("sleeping", 2), ("sleeping", 1), ("paralyzed", True),
            ("stunned", True),
        ):
            with self.subTest(status=status, value=value):
                front = self._member(10, FormationRow.FRONT)
                rear = self._member(10, FormationRow.BACK)
                setattr(rear, status, value)
                scene = self._scene(front, rear)
                scene.party_visuals = tuple(
                    BattleCharacter(member, 0, 0, index)
                    for index, member in enumerate(scene.party)
                )
                scene.defending_party_indexes = set()
                scene.command_cursor = Mock()
                scene.command_window = Mock()
                scene.initial_global_command_pending = False
                for method in (
                    "_remove_defeated_party_from_timeline",
                    "_refresh_party_text_colors", "_start_timeline_animation",
                    "_hide_command_guide", "_refresh_command_options",
                    "_select_initial_member_command", "_refresh_input_guide",
                ):
                    setattr(scene, method, Mock())
                scene._party_is_defeated = Mock(return_value=False)
                scene._apply_turn_start_hp_change = Mock(return_value=False)
                scene._begin_focused_attack = Mock(return_value=False)
                with patch("scenes.battle.pyxel.rndi", return_value=0):
                    scene._prepare_surprise()

                # The disabled member receives their initial handoff first.
                scene.timeline = (scene.party_visuals[1], scene.party_visuals[0])
                scene._activate_timeline_head()
                self.assertEqual(scene._party_sprite_width(0, is_escaping=False), -16)
                self.assertEqual(scene._party_sprite_width(1, is_escaping=False), 16)
                scene.timeline = tuple(scene.party_visuals)
                scene._activate_timeline_head()
                for _frame in range(8):
                    scene._update_formation_animation()

                self.assertFalse(scene.surprise_active)
                self.assertTrue(scene._party_member_is_front_row(0))
                self.assertTrue(scene._party_member_is_front_row(1))
                self.assertEqual(scene.surprise_original_front_rows, {1: False})
                scene.command_window.open.assert_not_called()

                setattr(rear, status, 0)
                self.assertTrue(scene._party_member_is_front_row(1))
                scene.timeline = (scene.party_visuals[1], scene.party_visuals[0])
                scene._activate_timeline_head()
                self.assertEqual(scene.formation_actor_indexes, (1,))
                self.assertEqual(scene._apply_turn_start_hp_change.call_count, 2)
                for _frame in range(8):
                    scene._update_formation_animation()

                self.assertFalse(scene._party_member_is_front_row(1))
                self.assertEqual(scene.surprise_original_front_rows, {})
                self.assertEqual(getattr(rear, status), 0)
                self.assertEqual(scene._apply_turn_start_hp_change.call_count, 3)
                scene.command_window.open.assert_called_once_with()
                self.assertEqual(scene._start_timeline_animation.call_count, 2)
                self.assertIs(rear.formation_row, FormationRow.BACK)


class BattleEscapeStaggerTest(unittest.TestCase):
    def setUp(self) -> None:
        sound_patch = patch("scenes.battle.play_se")
        self.sound = sound_patch.start()
        self.addCleanup(sound_patch.stop)

    @staticmethod
    def _scene(order: tuple[int | None, ...]) -> BattleScene:
        scene = BattleScene.__new__(BattleScene)
        scene.party = tuple(load_mock_party(load_mock_items(), load_mock_skills())[:3])
        for member in scene.party:
            member.formation_row = FormationRow.FRONT
        scene.party_visuals = tuple(
            BattleCharacter(member, 0, 0, index)
            for index, member in enumerate(scene.party)
        )
        enemy = SimpleNamespace(is_alive=True)
        scene._timeline_order = TimelineOrder(tuple(
            TimelineEntry(
                enemy if index is None else scene.party_visuals[index],
                10,
                64.0 - position * 8,
            )
            for position, index in enumerate(order)
        ))
        scene.timeline = scene._timeline_order.actors
        scene.phase = BattlePhase.COMMAND
        scene.active_party_index = order[0]
        scene.escape_actor_index = None
        scene.escape_start_frame_by_party_index = {}
        scene.escaped_party_indexes = set()
        scene.temporary_front_party_indexes = set()
        scene.defending_party_indexes = set()
        scene.escape_requested = False
        scene.restart_enabled = False
        scene.timeline_animation_phase = None
        scene.timeline_animation_frame = 0
        scene.timeline_advance = None
        scene.command_cursor = Mock()
        scene.command_window = Mock()
        scene.escape_cursor = Mock()
        scene._apply_confirm_repeat = lambda input_state: input_state
        for method in (
            "_refresh_input_guide", "_update_reinforcement_entrances",
            "_clear_interrupted_focus_states", "_update_focus_wait_animation",
            "_update_healing_popups", "_update_spell_damage_popups",
            "_update_affinity_popups", "_update_action_motion",
            "_hide_command_guide", "_refresh_party_text_colors",
            "_refresh_party_hp_text",
        ):
            setattr(scene, method, Mock())
        return scene

    @staticmethod
    def _frames(scene: BattleScene, count: int) -> None:
        for _frame in range(count):
            scene.update(InputState())

    def test_three_consecutive_allies_start_four_frames_apart_and_finish_all_runs(self) -> None:
        scene = self._scene((0, 1, 2, None))
        scene._accept_escape_confirmation()

        self._frames(scene, ESCAPE_MEMBER_STAGGER_FRAME_COUNT - 1)
        self.assertEqual(scene.escape_start_frame_by_party_index, {0: 0})
        self._frames(scene, 1)
        self.assertEqual(scene.escape_start_frame_by_party_index, {0: 0, 1: 4})
        self.assertEqual(scene._party_draw_position(0), (156 + 4 * ESCAPE_RUN_SPEED, 64))
        self.assertEqual(scene._party_draw_position(1), (160, 92))
        self._frames(scene, 3)
        self.assertEqual(scene.escape_start_frame_by_party_index, {0: 0, 1: 4})
        self._frames(scene, 1)
        self.assertEqual(scene.escape_start_frame_by_party_index, {0: 0, 1: 4, 2: 8})
        self.assertEqual(scene.escape_start_x, (156, 160, 164))
        self.assertEqual(scene.escaped_party_indexes, set())
        self.assertIs(scene.timeline[0], scene.party_visuals[2])
        self.assertEqual(self.sound.call_count, 3)

        self._frames(scene, 10)
        self.assertEqual(scene.escaped_party_indexes, {0})
        self.assertIsNone(scene._party_draw_position(0))
        self.assertIsNotNone(scene._party_draw_position(1))
        self.assertIs(scene.phase, BattlePhase.ESCAPE_MEMBER)
        self._frames(scene, 5)
        self.assertIs(scene.phase, BattlePhase.ESCAPE_MEMBER)
        self._frames(scene, 1)
        self.assertEqual(scene.escaped_party_indexes, {0, 1, 2})
        self.assertEqual(scene.escape_start_frame_by_party_index, {})
        self.assertIs(scene.phase, BattlePhase.ESCAPE_MESSAGE)
        self.assertEqual(len(scene.timeline), 1)
        self.assertIsNone(scene.escape_actor_index)

    def test_enemy_between_allies_waits_for_departure_and_keeps_its_turn(self) -> None:
        scene = self._scene((0, None, 1, 2))
        enemy = scene.timeline[1]
        scene._accept_escape_confirmation()
        self._frames(scene, 17)

        self.assertEqual(scene.escape_start_frame_by_party_index, {0: 0})
        self.assertEqual(scene.timeline, scene._timeline_order.actors)
        self.assertIs(scene.timeline[0], scene.party_visuals[0])
        self.assertEqual(self.sound.call_count, 1)
        self._frames(scene, 1)
        self.assertIs(scene.phase, BattlePhase.TIMELINE)
        self.assertIs(scene.timeline_advance.after.actors[0], enemy)
        with patch.object(scene, "_activate_timeline_head") as activate:
            scene._advance_timeline()
        self.assertIs(scene.timeline[0], enemy)
        activate.assert_called_once_with()

    def test_sleeping_next_ally_consumes_one_turn_and_waits_for_preceding_run(self) -> None:
        scene = self._scene((0, 1, None, 2))
        scene.party[1].sleeping = 2
        scene._accept_escape_confirmation()
        self._frames(scene, 4)

        self.assertEqual(scene.party[1].sleeping, 1)
        self.assertEqual(scene.escape_start_frame_by_party_index, {0: 0})
        self.assertIs(scene.phase, BattlePhase.TIMELINE)
        self._frames(scene, 14)
        self.assertEqual(scene.escaped_party_indexes, {0})
        self.assertEqual(scene.party[1].sleeping, 1)
        self.assertEqual(scene.timeline_animation_frame, 0)
        self._frames(scene, 1)
        self.assertEqual(scene.timeline_animation_frame, 1)
        self.assertEqual(self.sound.call_count, 1)

    def test_next_ally_poison_death_finishes_preceding_escape_before_success(self) -> None:
        scene = self._scene((0, 1, None))
        scene.party[1].poisoned = True
        scene.party[1].hp = 1
        scene.party[2].hp = 0
        scene._accept_escape_confirmation()
        self._frames(scene, 4)

        self.assertTrue(scene.party[1].is_dead)
        self.assertIs(scene.phase, BattlePhase.TIMELINE)
        self._frames(scene, 13)
        self.assertIs(scene.phase, BattlePhase.TIMELINE)
        self._frames(scene, 1)
        self.assertIs(scene.phase, BattlePhase.ESCAPE_MESSAGE)
        self.assertEqual(scene.escaped_party_indexes, {0})
        self.assertNotIn(scene.party_visuals[1], scene.timeline)
        self.assertEqual(self.sound.call_count, 1)

    def test_front_promotion_waits_for_all_overlapping_runs_before_enemy_turn(self) -> None:
        scene = self._scene((0, 1, None, 2))
        scene.party[1].formation_row = FormationRow.BACK
        scene.party[2].formation_row = FormationRow.BACK
        scene._accept_escape_confirmation()
        self._frames(scene, 17)

        self.assertIs(scene.phase, BattlePhase.ESCAPE_MEMBER)
        self.assertEqual(scene.temporary_front_party_indexes, set())
        self._frames(scene, 1)
        self.assertEqual(scene.escaped_party_indexes, {0, 1})
        self.assertIs(scene.phase, BattlePhase.FORMATION)
        self.assertEqual(scene.formation_actor_indexes, (2,))
        self.assertEqual(scene.temporary_front_party_indexes, {2})
        self.assertIs(scene.party[2].formation_row, FormationRow.BACK)
        self._frames(scene, FORMATION_MOVE_FRAME_COUNT)
        self.assertIs(scene.phase, BattlePhase.TIMELINE)
        self.assertIs(scene.timeline_advance.after.actors[-1], scene.party_visuals[2])
        self.assertEqual(len(scene.timeline_advance.after.actors), 2)


class BattleTimelineRemovalTest(unittest.TestCase):
    @staticmethod
    def _scene(count: int = 8) -> BattleScene:
        scene = BattleScene.__new__(BattleScene)
        actors = tuple(SimpleNamespace(icon_x=index * 16, icon_y=0) for index in range(count))
        scene._timeline_order = TimelineOrder(tuple(
            TimelineEntry(actor, 10, 64 - index * 4)
            for index, actor in enumerate(actors)
        ))
        scene.timeline = actors
        scene.timeline_animation_phase = None
        scene.phase = BattlePhase.COMMAND
        scene._draw_timeline_entry = Mock()
        return scene

    def test_removed_icons_fall_together_before_survivors_close_the_gaps(self) -> None:
        scene = self._scene()
        actors = scene.timeline
        scene._remove_timeline_actors((actors[1], actors[3]))

        self.assertEqual(scene.timeline, (actors[0], actors[2], *actors[4:]))
        self.assertEqual(scene._timeline_order.actors, scene.timeline)
        animation = scene.timeline_removal_animation
        for frame in range(TIMELINE_INTERRUPT_ENTRY_FRAME_COUNT + 1):
            animation.elapsed_frame = frame
            scene._draw_timeline_entry.reset_mock()
            scene._draw_timeline()
            drop_y = TIMELINE_BASE_Y + (
                TIMELINE_DROP_DISTANCE * frame // TIMELINE_INTERRUPT_ENTRY_FRAME_COUNT
            )
            scene._draw_timeline_entry.assert_any_call(actors[1], 90, drop_y)
            scene._draw_timeline_entry.assert_any_call(actors[3], 130, drop_y)
            scene._draw_timeline_entry.assert_any_call(actors[2], 110, TIMELINE_BASE_Y)
            self.assertEqual(animation.elapsed_frame, frame)

        animation.elapsed_frame += TIMELINE_INTERRUPT_SLIDE_FRAME_COUNT // 2
        scene._draw_timeline_entry.reset_mock()
        scene._draw_timeline()
        scene._draw_timeline_entry.assert_any_call(actors[2], 100, TIMELINE_BASE_Y)
        scene._draw_timeline_entry.assert_any_call(actors[6], 203, TIMELINE_BASE_Y)
        animation.elapsed_frame += TIMELINE_INTERRUPT_SLIDE_FRAME_COUNT // 2
        scene._draw_timeline_entry.reset_mock()
        scene._draw_timeline()
        for index, actor in enumerate(scene.timeline):
            scene._draw_timeline_entry.assert_any_call(
                actor, TIMELINE_BASE_X + index * TIMELINE_SLOT_SPACING, TIMELINE_BASE_Y
            )

    def test_offscreen_removal_does_not_add_animation_or_wait(self) -> None:
        scene = self._scene()
        scene._remove_timeline_actors(scene.timeline[6:])

        self.assertEqual(len(scene.timeline), 6)
        self.assertFalse(scene._update_timeline_removal_animation())

    def test_removal_waits_before_advancing_turn_or_accepting_victory_input(self) -> None:
        for phase in (BattlePhase.TIMELINE, BattlePhase.VICTORY_SUMMARY):
            with self.subTest(phase=phase):
                scene = self._scene()
                scene.phase = phase
                scene._remove_timeline_actors((scene.timeline[1],))
                scene._update_victory_summary = Mock()
                scene._update_timeline_animation = Mock()
                input_state = InputState(confirm=InputButton(triggered=True, held=True))
                for _ in range(
                    TIMELINE_INTERRUPT_ENTRY_FRAME_COUNT + TIMELINE_INTERRUPT_SLIDE_FRAME_COUNT
                ):
                    scene.update(input_state)
                self.assertIsNone(scene.timeline_removal_animation)
                scene._update_victory_summary.assert_not_called()
                scene._update_timeline_animation.assert_not_called()
                if phase is BattlePhase.VICTORY_SUMMARY:
                    scene.update(InputState())
                    scene._update_victory_summary.assert_called_once()

    def test_defeated_party_is_excluded_while_its_icon_remains_for_the_fall(self) -> None:
        scene = self._scene(3)
        party = load_mock_party(load_mock_items(), load_mock_skills())[:3]
        for actor, member in zip(scene.timeline, party):
            actor.member = member
        scene.party = party
        scene.party_visuals = scene.timeline
        party[1].hp = 0

        scene._remove_defeated_party_from_timeline()

        self.assertEqual(scene.timeline, (scene.party_visuals[0], scene.party_visuals[2]))
        self.assertIs(scene.timeline_removal_animation.before[1], scene.party_visuals[1])
        scene._remove_defeated_party_from_timeline()
        self.assertEqual(scene.timeline_removal_animation.elapsed_frame, 0)

    def test_victory_draws_remaining_icons_without_current_position_marker(self) -> None:
        scene = self._scene(2)
        for phase in (BattlePhase.VICTORY_SUMMARY, BattlePhase.RESULT_TRANSITION):
            scene.phase = phase
            with patch("scenes.battle.pyxel.blt") as blt:
                scene._draw_timeline()
            blt.assert_not_called()
            for index, actor in enumerate(scene.timeline):
                scene._draw_timeline_entry.assert_any_call(
                    actor, TIMELINE_BASE_X + index * TIMELINE_SLOT_SPACING, TIMELINE_BASE_Y
                )

    def test_last_enemy_at_timeline_head_falls_after_poison_or_escape(self) -> None:
        for cause in ("poison", "escape"):
            with self.subTest(cause=cause):
                scene = self._scene(3)
                enemy, *survivors = scene.timeline
                enemy.is_alive = False
                enemy.width = 16
                scene.monsters = (enemy,)
                scene._release_palette_variant = Mock()
                scene._sync_unselectable_target_palette = Mock()
                scene._begin_hidden_party_victory_return = Mock()
                scene._clear_damage_popups_for_victory = Mock()
                if cause == "poison":
                    scene.monster_death_animation = SimpleNamespace(
                        update=Mock(), is_finished=True
                    )
                    scene.dying_monster_indexes = (0,)
                    scene.monster_death_from_timeline_head = True
                    scene._update_monster_death_animation()
                else:
                    scene.monster_escape_actor_index = 0
                    scene.monster_escape_animation_frame = 0
                    scene._monster_escape_x = Mock(return_value=-16)
                    scene._update_monster_escape()

                self.assertIs(scene.result, BattleResult.VICTORY)
                self.assertEqual(scene.timeline, tuple(survivors))
                self.assertIs(scene.timeline_removal_animation.before[0], enemy)


class BattleSceneIntegrationTest(unittest.TestCase):
    def _scene_at_entrance(self) -> BattleScene:
        items = load_mock_items()
        party = load_mock_party(items, load_mock_skills())
        fonts = FontResources()
        resources = Mock()
        resources.entry.return_value = SimpleNamespace(width=256, height=240)
        return BattleScene(
            settings=Settings(),
            palette_shifter=Mock(base_colors=tuple(range(16))),
            bgm=Mock(current_id=None),
            resources=resources,
            windows=WindowFactory(fonts.font_for(Language.JAPANESE)),
            font_6x8=fonts.font_for(Language.ENGLISH),
            texts=TextCatalog.from_json(FIXTURE_DIR / "texts.json"),
            item_catalog=items,
            spells=load_mock_spells(),
            inventory_system=InventorySystem(items),
            character_records=load_mock_character_records(),
            party=party[:5],
            result_party=party,
            monster_records=load_fixture_records("monsters.json"),
            encounter=BattleEncounter(("Coyote", "Giant Spider")),
            attack_poses={},
            spell_effect_renderer=Mock(),
            spell_effects={},
            fonts=fonts,
        )

    def test_immediate_event_holds_the_first_actor_before_turn_effects(self) -> None:
        for enemy_first in (True, False):
            with self.subTest(enemy_first=enemy_first):
                scene = self._scene_at_entrance()
                actor = scene.monsters[0] if enemy_first else scene.party_visuals[0]
                scene.timeline = (actor,) + tuple(a for a in scene.timeline if a is not actor)
                scene._apply_turn_start_hp_change = Mock(return_value=True)
                scene.defer_first_turn()
                for _ in range(100):
                    scene.update(InputState())
                    if scene.phase is not BattlePhase.ENTRANCE:
                        break
                self.assertIs(scene.phase, BattlePhase.FIRST_TURN_PENDING)
                scene._apply_turn_start_hp_change.assert_not_called()
                scene.update(InputState())
                scene._apply_turn_start_hp_change.assert_called_once_with(actor)

    def _scene_at_global_command(self) -> BattleScene:
        scene = self._scene_at_entrance()
        scene.active_party_index = 0
        scene._open_global_command_menu()
        scene.global_command_window.open_immediately()
        return scene

    def test_inspect_uses_known_fields_and_returns_without_an_action(self) -> None:
        scene = self._scene_at_global_command()
        scene.last_global_command = BattleGlobalCommand.AUTO
        scene.monster_record_system.reveal_affinity("Giant Spider", ResistanceType.POISON)
        scene.monster_record_system.reveal_all_identify_fields("Coyote")
        records = {key: fields.copy() for key, fields in scene.save_data.monster_records.items()}
        timeline = scene.timeline
        scene.global_command_cursor.select_key(BattleGlobalCommand.INSPECT)
        confirm = InputState(confirm=InputButton(triggered=True))
        cancel = InputState(cancel=InputButton(triggered=True))

        scene.update(confirm)
        self.assertIs(scene.phase, BattlePhase.INSPECT_TARGET)
        scene.update(cancel)
        self.assertIs(scene.phase, BattlePhase.GLOBAL_COMMAND)
        self.assertIs(scene.global_command_cursor.selected_key, BattleGlobalCommand.INSPECT)
        scene.global_command_window.open_immediately()

        scene.update(confirm)
        scene.update(confirm)
        self.assertIs(scene.phase, BattlePhase.INSPECT_RESULT)
        partial = tuple(text.text for text in scene.identify_detail_window.texts)
        self.assertTrue(any("？？？？" in text for text in partial))
        self.assertIn("%POISON%", partial)
        self.assertNotIn("%FIRE_DISABLED%", partial)
        detail_height = scene.identify_detail_window.height
        scene.update(confirm)
        self.assertIs(scene.phase, BattlePhase.INSPECT_TARGET)
        self.assertIsNone(scene.identify_detail_window)
        self.assertTrue(scene.target_cursor.active)
        self.assertEqual(scene.target_cursor.selected_key, 1)
        self.assertTrue(scene.global_command_window.is_closed)

        scene.update(InputState(navigation=Direction.UP))
        self.assertEqual(scene.selected_target_index, 0)
        scene.update(confirm)
        complete = tuple(text.text for text in scene.identify_detail_window.texts)
        self.assertTrue(any("２０" in text for text in complete))
        self.assertEqual(scene.identify_detail_window.height, detail_height)
        scene.update(cancel)
        self.assertIs(scene.phase, BattlePhase.INSPECT_TARGET)
        self.assertIsNone(scene.identify_detail_window)
        self.assertTrue(scene.target_cursor.active)
        self.assertEqual(scene.target_cursor.selected_key, 0)
        self.assertTrue(scene.global_command_window.is_closed)

        scene.update(cancel)
        self.assertIs(scene.phase, BattlePhase.GLOBAL_COMMAND)
        self.assertIs(scene.global_command_cursor.selected_key, BattleGlobalCommand.INSPECT)
        self.assertIs(scene.last_global_command, BattleGlobalCommand.AUTO)
        self.assertEqual(scene.save_data.monster_records, records)
        self.assertEqual(scene.identified_monster_indexes, set())
        self.assertEqual(scene.active_party_index, 0)
        self.assertIs(scene.timeline, timeline)

    def test_status_browses_the_reserve_and_returns_to_the_same_turn(self) -> None:
        scene = self._scene_at_global_command()
        scene.last_global_command = BattleGlobalCommand.AUTO
        timeline = scene.timeline
        scene.global_command_cursor.select_key(BattleGlobalCommand.STATUS)

        scene.update(InputState(confirm=InputButton(triggered=True)))
        status = scene.status_screen
        self.assertIsInstance(status, StatusMenuOverlay)
        self.assertIs(status.member, scene.party[0])
        scene.update(InputState(navigation=Direction.LEFT))
        self.assertIs(status.member, scene.result_party[5])
        scene.update(InputState(navigation=Direction.RIGHT))
        self.assertIs(status.member, scene.party[0])
        scene.update(InputState(cancel=InputButton(triggered=True)))

        self.assertIsNone(scene.status_screen)
        self.assertIs(scene.phase, BattlePhase.GLOBAL_COMMAND)
        self.assertTrue(scene.global_command_cursor.active)
        self.assertIs(scene.global_command_cursor.selected_key, BattleGlobalCommand.STATUS)
        self.assertIs(scene.last_global_command, BattleGlobalCommand.AUTO)
        self.assertEqual(scene.active_party_index, 0)
        self.assertIs(scene.timeline, timeline)

    def test_victory_clears_sleep_and_confusion_before_showing_summary(self) -> None:
        party = load_mock_party(load_mock_items(), load_mock_skills())
        for member in party[:4]:
            member.sleeping = 2
        for member in (party[0], *party[4:]):
            member.apply_confusion(2)
        party[1].poisoned = True
        party[2].paralyzed = True
        party[3].hp = 0
        conditions_before = tuple(
            (member.hp, member.poisoned, member.paralyzed) for member in party
        )
        scene = BattleScene.__new__(BattleScene)
        scene.party = party[:5]
        scene.result_party = party
        scene.party_visuals = tuple(
            SimpleNamespace(member=member) for member in scene.party
        )
        enemy = SimpleNamespace(is_alive=False)
        scene.monsters = (enemy,)
        survivors = scene.party_visuals[:3]
        scene.timeline = (survivors[0], enemy, *survivors[1:])
        scene._timeline_order = TimelineOrder(tuple(
            TimelineEntry(actor, 10, 64 - index * 4)
            for index, actor in enumerate(scene.timeline)
        ))
        scene.escaped_party_indexes = {4}
        scene.progression = BattleProgression((EnemyProgressionData(1, 0, 1, 0),))
        scene.save_data = SaveData()
        scene.inventory_system = None
        scene.monster_record_system = None
        scene.settings = Settings()
        scene.localizer = Localizer(scene.settings.language)
        scene.fonts = FontResources()
        scene.texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
        scene._play_victory_jingle = Mock()

        scene._begin_victory_summary()

        self.assertIs(scene.phase, BattlePhase.VICTORY_SUMMARY)
        self.assertEqual(scene.victory_summary_window.texts[0].text, "１２のけいけんちを　えた")
        self.assertEqual(scene.timeline, survivors)
        self.assertEqual(scene._timeline_order.actors, survivors)
        self.assertIsNone(scene.timeline_animation_phase)
        self.assertEqual(tuple(member.sleeping for member in party), (0,) * 6)
        self.assertEqual(tuple(member.confused for member in party), (0,) * 6)
        self.assertEqual(
            tuple((member.hp, member.poisoned, member.paralyzed) for member in party),
            conditions_before,
        )
        with patch("scenes.battle.pyxel.frame_count", 10), patch("scenes.battle.pyxel.blt") as blt:
            scene._draw_sleeping_icons()
            scene._draw_confusion_icons()
        blt.assert_not_called()

    def test_victory_poses_keep_paralysis_and_death_during_result_transition(self) -> None:
        scene = BattleScene.__new__(BattleScene)
        for phase in (BattlePhase.VICTORY_SUMMARY, BattlePhase.RESULT_TRANSITION):
            scene.phase = phase
            for frame, victory_pose in ((10, 128), (30, 0)):
                scene.victory_motion_frame = frame
                for hp, paralyzed, expected in (
                    (10, False, victory_pose),
                    (10, True, NEAR_DEATH_SPRITE_SOURCE_X),
                    (0, False, DEAD_SPRITE_SOURCE_X),
                    (0, True, DEAD_SPRITE_SOURCE_X),
                ):
                    with self.subTest(phase=phase, frame=frame, hp=hp, paralyzed=paralyzed):
                        scene.party_visuals = (
                            SimpleNamespace(member=SimpleNamespace(hp=hp, paralyzed=paralyzed)),
                        )
                        self.assertEqual(scene._party_sprite_source_x(0), expected)

    def test_battle_bgm_depends_only_on_first_monster_boss_type(self) -> None:
        for boss_types, expected_bgm in (
            ((0, 0), BATTLE_BGM_ID),
            ((1, 2), BATTLE_BOSS_BGM_ID),
            ((2, 0), BATTLE_BOSS_TYPE_2_BGM_ID),
            ((0, 2), BATTLE_BGM_ID),
        ):
            with self.subTest(boss_types=boss_types):
                scene = BattleScene.__new__(BattleScene)
                scene.monsters = tuple(
                    SimpleNamespace(key=f"enemy{index}") for index in range(len(boss_types))
                )
                scene.monster_records_by_key = {
                    monster.key: {"is_boss": boss_type}
                    for monster, boss_type in zip(scene.monsters, boss_types)
                }
                scene.bgm = Mock()

                scene._restart_battle_bgm()

                scene.bgm.stop.assert_called_once_with()
                scene.bgm.set_fade_rate.assert_called_once_with(1.0)
                scene.bgm.play.assert_called_once_with(expected_bgm)

    def test_skips_result_when_no_growth_was_recorded(self) -> None:
        scene = BattleScene.__new__(BattleScene)
        scene.phase = BattlePhase.VICTORY_SUMMARY
        scene.result = None
        scene.victory_motion_frame = 0
        scene.growth_result = Mock(has_result_growth=False)

        scene._update_victory_summary(
            InputState(confirm=InputButton(triggered=True))
        )

        self.assertIs(scene.result, BattleResult.VICTORY)

    def test_victory_confirmation_waits_for_hidden_member_return(self) -> None:
        scene = BattleScene.__new__(BattleScene)
        scene.phase = BattlePhase.VICTORY_SUMMARY
        scene.result = None
        scene.victory_motion_frame = 0
        scene.victory_return_frame = 0
        scene.victory_returning_party_indexes = {0}
        scene.party_visuals = (
            Mock(
                member=Mock(
                    formation_row=FormationRow.FRONT,
                    is_dead=False,
                )
            ),
        )
        scene.growth_result = Mock(has_result_growth=False)

        scene._update_victory_summary(
            InputState(confirm=InputButton(triggered=True))
        )

        self.assertIsNone(scene.result)
        self.assertEqual(scene.victory_return_frame, 1)
        self.assertEqual(scene.victory_returning_party_indexes, {0})

    def test_victory_without_growth_returns_while_the_jingle_keeps_playing(self) -> None:
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from resources.audio import BgmPlayer
        from tests.test_audio_resources import FakePyxel

        with TemporaryDirectory() as directory:
            root = Path(directory)
            for bgm_id in ("da3-win", "da3-field"):
                (root / f"{bgm_id}.ogg").touch()
            px = FakePyxel()
            bgm = BgmPlayer(root, pyxel_api=px)
            scene = BattleScene.__new__(BattleScene)
            scene.phase = BattlePhase.VICTORY_SUMMARY
            scene.result = None
            scene.result_party = ()
            scene.result_overlay = None
            scene.victory_motion_frame = 0
            scene.growth_result = Mock(has_result_growth=False)
            scene.bgm = bgm
            scene.next_knockout_bgm_id = None
            scene.return_bgm_id = "da3-field"
            scene.return_bgm_start_sec = 12.5
            scene._play_victory_jingle("da3-win")

            game = Game.__new__(Game)
            game.bgm = bgm
            game.battle_scene = scene
            game.current_map = SimpleNamespace(bgm_id="da3-field")
            game.palette_shifter = Mock(base_colors=(0,))
            game.party = ()
            game.save_data = SaveData()

            game._update_battle_scene(InputState(confirm=InputButton(triggered=True)))

            self.assertIs(scene.result, BattleResult.VICTORY)
            self.assertIsNone(scene.result_overlay)
            self.assertIs(game.battle_return_fade.phase, FadePhase.FADING_OUT)
            for _ in range(DEFAULT_FADE_FRAME_COUNT * 2):
                game._update_battle_return(InputState())

            self.assertIsNone(game.battle_scene)
            self.assertIsNone(game.battle_return_fade)
            self.assertEqual(bgm.current_id, "da3-win")
            self.assertEqual(len(px.play_calls), 1)

            px.play_position = None
            bgm.update()

            self.assertEqual(bgm.current_id, "da3-field")
            self.assertEqual(px.play_calls[-1][2:], (12.5, True))

    def test_result_transition_fades_out_and_in_before_result(self) -> None:
        scene = BattleScene.__new__(BattleScene)
        scene.phase = BattlePhase.RESULT_TRANSITION
        scene.result_transition_fade = FadeThroughBlack(
            DEFAULT_FADE_FRAME_COUNT
        )
        scene.result_transition_fade.start()
        scene.result_transition_covered = False
        scene.palette_shifter = Mock(base_colors=(0,))
        scene.result_overlay = Mock()

        for _frame in range(DEFAULT_FADE_FRAME_COUNT):
            scene._update_battle(InputState())

        self.assertTrue(scene.result_transition_covered)
        self.assertIs(scene.phase, BattlePhase.RESULT_TRANSITION)

        for _frame in range(DEFAULT_FADE_FRAME_COUNT):
            scene._update_battle(InputState(device=InputDevice.GAMEPAD))

        self.assertIs(scene.phase, BattlePhase.RESULT)
        scene.result_overlay.set_input_device.assert_called_with(InputDevice.GAMEPAD)
        scene.result_overlay.update.assert_not_called()
        scene.palette_shifter.set_global_mix.assert_called_with(
            base_rate=1.0,
            target_color=0,
        )

    def test_escape_settlement_opens_result_from_the_black_screen(self) -> None:
        scene = BattleScene.__new__(BattleScene)
        scene.progression = Mock()
        scene.progression.settle_escape.return_value = Mock(
            has_result_growth=True,
        )
        scene.save_data = SaveData()
        scene.result_party = (SimpleNamespace(confused=2, poisoned=True),)
        scene.settings = Settings()
        scene.fonts = object()
        scene.character_sprites = object()
        scene.palette_shifter = Mock()
        scene.spells = {}
        scene.texts = object()
        scene.bgm = Mock()
        scene.return_bgm_id = "da3-field"
        scene.return_bgm_start_sec = 12.5
        scene.escape_fade = FadeThroughBlack(DEFAULT_FADE_FRAME_COUNT)
        scene.input_device = InputDevice.GAMEPAD

        with patch("scenes.battle.BattleResultOverlay") as overlay:
            scene._begin_escape_result()

        scene.progression.settle_escape.assert_called_once_with(
            scene.save_data,
            scene.result_party,
            proficiency_level_limit=None,
        )
        scene.bgm.stop.assert_called_once_with()
        scene.bgm.set_fade_rate.assert_called_once_with(1.0)
        scene.bgm.transition_to.assert_called_once_with("da3-field", start_sec=12.5)
        self.assertEqual(scene.result_party[0].confused, 0)
        self.assertTrue(scene.result_party[0].poisoned)
        self.assertIs(overlay.call_args.kwargs["palette_shifter"], scene.palette_shifter)
        self.assertIs(overlay.call_args.kwargs["input_device"], InputDevice.GAMEPAD)
        self.assertIs(scene.result_overlay, overlay.return_value)
        self.assertIs(scene.result_outcome, BattleResult.ESCAPED)
        self.assertIs(scene.phase, BattlePhase.RESULT_TRANSITION)
        self.assertTrue(scene.result_transition_covered)
        self.assertIs(
            scene.result_transition_fade.phase,
            FadePhase.FADING_IN,
        )

    def test_escape_skips_result_when_nothing_grew(self) -> None:
        scene = BattleScene.__new__(BattleScene)
        scene.result = None
        scene.progression = Mock()
        scene.progression.settle_escape.return_value = Mock(
            has_result_growth=False,
        )
        scene.save_data = SaveData()
        scene.result_party = (SimpleNamespace(confused=2),)
        scene.bgm = Mock()
        scene.return_bgm_id = "da3-field"

        with patch("scenes.battle.BattleResultOverlay") as overlay:
            scene._begin_escape_result()

        self.assertIs(scene.result, BattleResult.ESCAPED)
        self.assertEqual(scene.result_party[0].confused, 0)
        scene.bgm.transition_to.assert_not_called()
        overlay.assert_not_called()

    def test_escape_result_confirmation_reports_escape_after_growth(self) -> None:
        scene = BattleScene.__new__(BattleScene)
        scene.result = None
        scene.result_outcome = BattleResult.ESCAPED
        scene.result_overlay = Mock(animation_complete=True)
        scene.result_overlay.update.return_value = True
        scene.growth_result = Mock(has_level_up_growth=False)

        scene._update_result(InputState(confirm=InputButton(triggered=True)))

        self.assertIs(scene.result, BattleResult.ESCAPED)

    def test_japanese_victory_numbers_use_fullwidth_glyphs(self) -> None:
        scene = BattleScene.__new__(BattleScene)
        scene.settings = Settings(language=Language.JAPANESE)

        self.assertEqual(scene._victory_number(1234), "１２３４")

    def test_victory_treasure_is_a_second_line_with_only_item_positive(self) -> None:
        scene = BattleScene.__new__(BattleScene)
        items = load_mock_items()
        item = items["DIVINE TEAR"]
        scene.item_catalog = items
        scene.texts = TextCatalog.from_json(FIXTURE_DIR / "texts.json")
        scene.localizer = Localizer(Language.JAPANESE)
        factory = LocalizedWindowTextFactory(Mock(), 0)
        growth = SimpleNamespace(
            treasure_drop=SimpleNamespace(item_key=item.key),
        )

        placements = scene._victory_summary_placements(
            "ほうしゅう",
            growth,
            factory,
        )

        self.assertEqual(tuple(text.y for text in placements), (2, 5))
        parts = split_tagged_text(placements[1].text)
        self.assertIsInstance(parts[0], TextColor)
        self.assertEqual(parts[0].color, POSITIVE_COLOR)
        self.assertEqual(parts[1], item.localized_name(scene.localizer))
        self.assertIsInstance(parts[2], TextColor)
        self.assertEqual(parts[3], "を　てにいれた")

    def test_monster_death_records_the_drop_candidate_order(self) -> None:
        scene = BattleScene.__new__(BattleScene)
        scene.monsters = (
            SimpleNamespace(is_alive=False, is_front_row=True, is_boss=False),
        )
        scene.progression = Mock()
        scene.target_cursor = Mock()
        scene.command_window = Mock()
        scene._sync_monster_death_palette = Mock()

        with patch("scenes.battle.play_se"):
            self.assertTrue(scene._begin_monster_death(0))

        scene.progression.record_enemy_defeat.assert_called_once_with(0)

    def test_victory_jingle_queues_the_field_bgm(self) -> None:
        scene = BattleScene.__new__(BattleScene)
        scene.bgm = Mock()
        scene.return_bgm_id = "da3-field"
        scene.return_bgm_start_sec = 12.5

        scene._play_victory_jingle("da3-win")

        scene.bgm.play_once_then.assert_called_once_with(
            "da3-win",
            "da3-field",
            next_start_sec=12.5,
        )

    def test_held_confirm_repeats_at_da2_equivalent_timing(self) -> None:
        scene = BattleScene.__new__(BattleScene)
        pressed = InputState(confirm=InputButton(triggered=True, held=True))
        held = InputState(confirm=InputButton(held=True))

        self.assertEqual(BATTLE_CONFIRM_REPEAT_DELAY_FRAME_COUNT, 20)
        self.assertEqual(BATTLE_CONFIRM_REPEAT_INTERVAL_FRAME_COUNT, 4)
        self.assertTrue(scene._apply_confirm_repeat(pressed).confirm.triggered)
        before_repeat = tuple(
            scene._apply_confirm_repeat(held).confirm.triggered
            for _frame in range(BATTLE_CONFIRM_REPEAT_DELAY_FRAME_COUNT - 1)
        )
        first_repeat = scene._apply_confirm_repeat(held)
        before_next_repeat = tuple(
            scene._apply_confirm_repeat(held).confirm.triggered
            for _frame in range(BATTLE_CONFIRM_REPEAT_INTERVAL_FRAME_COUNT - 1)
        )
        next_repeat = scene._apply_confirm_repeat(held)

        self.assertFalse(any(before_repeat))
        self.assertTrue(first_repeat.confirm.triggered)
        self.assertFalse(any(before_next_repeat))
        self.assertTrue(next_repeat.confirm.triggered)

    def test_releasing_confirm_resets_the_battle_repeat_delay(self) -> None:
        scene = BattleScene.__new__(BattleScene)
        held = InputState(confirm=InputButton(held=True))
        released = InputState()

        for _frame in range(BATTLE_CONFIRM_REPEAT_DELAY_FRAME_COUNT - 1):
            scene._apply_confirm_repeat(held)
        scene._apply_confirm_repeat(released)
        after_release = tuple(
            scene._apply_confirm_repeat(held).confirm.triggered
            for _frame in range(BATTLE_CONFIRM_REPEAT_DELAY_FRAME_COUNT - 1)
        )

        self.assertFalse(any(after_release))

    def test_battle_update_passes_repeated_confirm_to_the_active_phase(
        self,
    ) -> None:
        scene = BattleScene.__new__(BattleScene)
        scene.result = None
        scene.restart_enabled = False
        scene.confirm_hold_frame_count = (
            BATTLE_CONFIRM_REPEAT_DELAY_FRAME_COUNT - 1
        )
        scene.phase = BattlePhase.ITEM
        scene._refresh_input_guide = Mock()
        scene._update_action_motion = Mock()
        scene._update_item_selection = Mock()
        held = InputState(confirm=InputButton(held=True))

        scene.update(held)

        repeated = scene._update_item_selection.call_args.args[0]
        self.assertFalse(held.confirm.triggered)
        self.assertTrue(repeated.confirm.triggered)
        self.assertTrue(repeated.confirm.held)

    def test_scene_consumes_input_supplied_by_its_owner(self) -> None:
        scene = BattleScene.__new__(BattleScene)
        scene.result = BattleResult.ESCAPED
        scene._refresh_input_guide = Mock()
        input_state = InputState()

        scene.update(input_state)

        scene._refresh_input_guide.assert_called_once_with()

    def test_production_scene_does_not_depend_on_tools_package(self) -> None:
        source = (APP_ROOT / "scenes" / "battle.py").read_text(encoding="utf-8")

        self.assertNotIn("from tools", source)
        self.assertNotIn("import tools", source)
        self.assertNotIn("pyxel.run(", source)
        self.assertNotIn("pyxel.quit(", source)

    def test_production_restart_options_are_disabled_by_default(self) -> None:
        parameters = signature(BattleScene).parameters

        self.assertFalse(parameters["restart_enabled"].default)
        self.assertFalse(parameters["reset_party_on_restart"].default)
        self.assertFalse(parameters["reset_inventory_on_restart"].default)

    def test_game_routes_update_and_draw_to_an_active_battle(self) -> None:
        game = Game.__new__(Game)
        game.alert = Mock(camera_x=0)
        game.input_reader = Mock()
        input_state = InputState()
        game.input_reader.poll.return_value = input_state
        game.battle_scene = Mock()

        Game.update(game)
        with patch("game.pyxel"):
            Game.draw(game)

        game.battle_scene.update.assert_called_once_with(input_state)
        game.battle_scene.draw.assert_called_once_with()

    def test_game_builds_battle_from_current_session_dependencies(self) -> None:
        game = Game.__new__(Game)
        game.settings = object()
        game.palette_shifter = object()
        game.bgm = object()
        game.images = object()
        game.fonts = object()
        game.texts = object()
        game.items = object()
        game.spells = object()
        game.alert = Mock()
        game.inventory_system = object()
        game.character_records = object()
        game.party = tuple(object() for _index in range(6))
        game.character_states = {"Departed": object()}
        game.save_data = SaveData()
        game.current_map = Mock(bgm_id="da3-field")
        game.pending_battle_bgm_start_sec = 12.5
        encounter = BattleEncounter(("Coyote",))

        with patch("game.BattleScene.create", return_value=Mock()) as create:
            scene = game._build_battle_scene(encounter)

        self.assertIs(scene, create.return_value)
        self.assertEqual(len(create.call_args.kwargs["party"]), 5)
        self.assertEqual(len(create.call_args.kwargs["result_party"]), 6)
        self.assertIs(create.call_args.kwargs["character_states"], game.character_states)
        self.assertIs(create.call_args.kwargs["save_data"], game.save_data)
        self.assertEqual(create.call_args.kwargs["return_bgm_id"], "da3-field")
        self.assertEqual(create.call_args.kwargs["return_bgm_start_sec"], 12.5)
        self.assertIs(create.call_args.kwargs["encounter"], encounter)
        self.assertIs(
            create.call_args.kwargs["on_invalid_action"],
            game.alert.start,
        )

    def test_game_advances_encounters_only_on_dungeon_steps(self) -> None:
        game = Game.__new__(Game)
        items = load_mock_items()
        first, second = load_mock_party(
            items, load_mock_skills(), character_keys=("Fiora", "Cerion"),
        )
        first.equipment = first.equipment.replaced({
            EquipmentSlot.BODY: replace(items["LEATHER ARMOR"], special=ItemSpecial.LURE),
            EquipmentSlot.HEAD: replace(items["IRON HELM"], special=ItemSpecial.LURE),
        })
        second.equipment = second.equipment.replaced({
            EquipmentSlot.HEAD: replace(items["IRON HELM"], special=ItemSpecial.LURE),
        })
        game.party = (first, second)
        game.current_map = Mock(profile="dungeon")
        game.save_data = SaveData(encounter_count=158, encounter_half_point=True)
        game.encounter_system = Mock()
        game.encounter_system.advance.return_value = EncounterAdvance(0, True)
        game._begin_random_encounter = Mock()

        self.assertTrue(game._advance_random_encounter())

        game.encounter_system.advance.assert_called_once_with(
            158, threshold=120, lure_count=3, half_point=True,
        )
        self.assertEqual(game.save_data.encounter_count, 0)
        self.assertFalse(game.save_data.encounter_half_point)
        game._begin_random_encounter.assert_called_once_with()

        game.field_fade_active = True
        game.save_data.encounter_count = 158
        game.encounter_system.reset_mock()
        game.encounter_system.advance.return_value = EncounterAdvance(161, False, True)
        game._begin_random_encounter.reset_mock()

        self.assertFalse(game._advance_random_encounter())
        game.encounter_system.advance.assert_called_once_with(
            158, threshold=240, lure_count=3, half_point=False,
        )
        self.assertEqual(game.save_data.encounter_count, 161)
        self.assertTrue(game.save_data.encounter_half_point)
        game._begin_random_encounter.assert_not_called()

        game.current_map.profile = "town"
        game.encounter_system.reset_mock()
        self.assertFalse(game._advance_random_encounter())
        game.encounter_system.advance.assert_not_called()

    def test_completed_ordinary_field_step_checks_for_an_encounter(self) -> None:
        game = Game.__new__(Game)
        arrived = FieldPosition(3, 4)
        game.field = Mock(is_moving=False, arrived_position=arrived)
        game.field_actors = None
        game.current_map = Mock(profile="dungeon")
        game.party = ()
        game.pending_screen_change = None
        game._release_latch_blocks_field = Mock(return_value=False)
        game._try_open_treasure = Mock(return_value=False)
        game._try_field_trigger = Mock(return_value=False)
        game._handle_arrived_site = Mock()
        game._apply_dungeon_step_health_changes = Mock()
        game._advance_random_encounter = Mock(return_value=True)
        game._refresh_site_name_label = Mock()

        game._update_field(InputState())

        game._try_field_trigger.assert_called_once_with(
            "step",
            3,
            4,
            release_direction=None,
        )
        game._apply_dungeon_step_health_changes.assert_called_once_with()
        game._advance_random_encounter.assert_called_once_with()
        game._refresh_site_name_label.assert_not_called()

    def test_game_begins_pc_centered_transition_with_encounter_jingle(self) -> None:
        game = Game.__new__(Game)
        game.current_map = Mock(tile_size=16, bgm_id="da3-field")
        game.field = Mock(world_x=160, world_y=96)
        game.field_renderer = Mock()
        game.field_renderer.camera_position.return_value = (40, 20)
        game.bgm = Mock(current_id="da3-field", playback_position_sec=12.5)

        game._begin_random_encounter()

        self.assertEqual(game.encounter_transition.pivot_x, 128)
        self.assertEqual(game.encounter_transition.pivot_y, 76)
        self.assertIsNone(game.encounter_snapshot)
        self.assertEqual(game.pending_battle_bgm_start_sec, 12.5)
        game.field.stop.assert_called_once_with()
        game.bgm.play.assert_called_once_with(ENCOUNTER_JINGLE_ID, loop=False)

    def test_encounter_does_not_save_another_track_or_a_stale_battle_position(self) -> None:
        for current_id, position in (("da3-welcome", 5.0), (None, None), ("da3-field", None)):
            with self.subTest(current_id=current_id, position=position):
                game = Game.__new__(Game)
                game.current_map = Mock(tile_size=16, bgm_id="da3-field")
                game.field = Mock(world_x=160, world_y=96)
                game.field_renderer = Mock()
                game.field_renderer.camera_position.return_value = (40, 20)
                game.bgm = Mock(current_id=current_id, playback_position_sec=position)
                game.pending_battle_bgm_start_sec = 12.5

                game._begin_random_encounter()

                self.assertEqual(game.pending_battle_bgm_start_sec, 0.0)

    def test_encounter_transition_builds_the_generated_lineup_at_black(
        self,
    ) -> None:
        game = Game.__new__(Game)
        game.encounter_transition = EncounterTransition(128, 120)
        game.encounter_snapshot = object()
        game.palette_shifter = Mock(base_colors=(0,))
        battle = Mock()
        game._build_battle_scene = Mock(return_value=battle)
        encounter = BattleEncounter(("Giant Spider",), surprise_enabled=True)
        game._create_random_battle_encounter = Mock(return_value=encounter)

        for _frame in range(ENCOUNTER_TRANSITION_FRAME_COUNT):
            game._update_encounter_transition()

        self.assertIsNone(game.encounter_transition)
        self.assertIsNone(game.encounter_snapshot)
        self.assertIs(game.battle_scene, battle)
        game._create_random_battle_encounter.assert_called_once_with()
        game._build_battle_scene.assert_called_once_with(encounter)
        self.assertTrue(game.pending_first_party_turn_hint)

    def test_game_resolves_dynamic_map_level_and_enables_surprise(self) -> None:
        game = Game.__new__(Game)
        game.debug_screen = None
        game.party = (Mock(is_alive=True),) * 3
        game.current_map = SimpleNamespace(
            random_encounter=MapRandomEncounter("dynamic", "high", "neutral", False, False, False, False)
        )
        game.save_data = SaveData(battle_count=20)
        game.monsters = (object(),)
        game.encounter_system = Mock()
        game.encounter_system.dynamic_monster_level.return_value = 3
        game.encounter_system.generate_formation.return_value = EncounterFormation(
            ("Giant Spider", "Coyote"),
        )

        encounter = game._create_random_battle_encounter()

        game.encounter_system.dynamic_monster_level.assert_called_once_with(game.save_data)
        game.encounter_system.generate_formation.assert_called_once_with(
            game.monsters,
            game.current_map.random_encounter,
            monster_level=3,
            living_member_count=3,
        )
        self.assertEqual(encounter.monster_keys, ("Giant Spider", "Coyote"))
        self.assertTrue(encounter.surprise_enabled)

    def test_party_command_ready_requires_an_open_window_on_a_party_turn(
        self,
    ) -> None:
        scene = BattleScene.__new__(BattleScene)
        scene.active_party_index = 0
        scene.global_command_window = Mock(is_open=False)
        scene.command_window = Mock(is_open=False)

        scene.phase = BattlePhase.GLOBAL_COMMAND
        self.assertFalse(scene.is_party_command_ready)
        scene.global_command_window.is_open = True
        self.assertTrue(scene.is_party_command_ready)

        scene.phase = BattlePhase.COMMAND
        self.assertFalse(scene.is_party_command_ready)
        scene.command_window.is_open = True
        self.assertTrue(scene.is_party_command_ready)

        scene.active_party_index = None
        self.assertFalse(scene.is_party_command_ready)

    def test_first_party_command_waits_for_battle_start_event(self) -> None:
        scene = BattleScene.__new__(BattleScene)
        member = SimpleNamespace(
            hp=10, is_alive=True, stunned=False, paralyzed=False,
            sleeping=0, confused=0,
        )
        actor = BattleCharacter(member, 0, 0, 0)
        scene.party_visuals = (actor,)
        scene.timeline = (actor,)
        scene.defending_party_indexes = set()
        scene.command_window = Mock()
        scene.global_command_window = Mock()
        scene.command_cursor = Mock()
        scene.global_command_cursor = None
        scene.initial_global_command_pending = False
        scene._remove_defeated_party_from_timeline = Mock()
        scene._party_is_defeated = Mock(return_value=False)
        scene._prune_surprise_pending_party = Mock(return_value=False)
        scene._begin_front_promotion_if_needed = Mock(return_value=False)
        scene._apply_turn_start_hp_change = Mock(return_value=False)
        scene._skip_surprised_party_turn = Mock(return_value=False)
        scene._begin_focused_attack = Mock(return_value=False)
        scene._refresh_party_text_colors = Mock()
        scene._hide_command_guide = Mock()
        scene._refresh_command_options = Mock()
        scene._select_initial_member_command = Mock()
        scene._refresh_input_guide = Mock()

        scene.defer_first_party_command()
        scene._activate_timeline_head()

        self.assertTrue(scene.is_party_command_pending)
        self.assertIs(scene.phase, BattlePhase.INITIAL)
        scene.command_window.open.assert_not_called()
        scene.global_command_window.open.assert_not_called()

        scene.open_pending_party_command()

        self.assertFalse(scene.is_party_command_pending)
        self.assertIs(scene.phase, BattlePhase.COMMAND)
        scene.command_window.open.assert_called_once_with()

    @patch("game.pyxel.Image")
    def test_encounter_snapshot_hides_the_player(self, image_type: Mock) -> None:
        game = Game.__new__(Game)
        game.encounter_transition = EncounterTransition(128, 120)
        game.encounter_snapshot = None
        game._draw_field_screen = Mock()

        game._draw_encounter_transition()

        game._draw_field_screen.assert_called_once_with(draw_player=False)
        self.assertIs(game.encounter_snapshot, image_type.return_value)

    def test_defeat_return_moves_to_the_cell_before_nearest_dungeon_exit(
        self,
    ) -> None:
        game = Game.__new__(Game)
        game.battle_return_result = BattleResult.DEFEAT
        game.battle_scene = Mock()
        game.current_map = Mock(map_id="forest", bgm_id="da3-forest")
        game.field = Mock(position=FieldPosition(20, 20))
        game.save_data = SaveData()
        game.map_resources = Mock()
        game.encounter_system = Mock()
        game.encounter_system.defeat_return.return_value = DungeonExitReturn(
            FieldPosition(16, 38),
            Direction.DOWN,
            "forest",
        )
        members = (
            Mock(hp=10, paralyzed=False, is_front_row=True),
            Mock(hp=10, paralyzed=False, is_front_row=True),
        )
        game.party = members
        game._reset_field_actors = Mock()
        game._refresh_site_name_label = Mock()
        game.bgm = Mock()

        with patch("game.FieldMovement", return_value=Mock()) as movement:
            game._apply_battle_return()

        movement.assert_called_once_with(
            game.current_map,
            start=FieldPosition(16, 38),
            facing=Direction.DOWN,
            event_flags=game.save_data.event_flags,
        )
        self.assertIsNone(game.battle_scene)
        for member in members:
            member.fully_recover.assert_called_once_with()
        game._reset_field_actors.assert_called_once_with()
        game.bgm.transition_to.assert_called_once_with("da3-forest")

    def test_defeat_from_deep_floor_replaces_map_renderer_sites_and_bgm(self) -> None:
        game = Game.__new__(Game)
        game.battle_return_result = BattleResult.DEFEAT
        game.battle_scene = Mock()
        game.current_map = Mock(map_id="deep_floor", bgm_id="da3-dungeon")
        game.field = Mock(position=FieldPosition(20, 20))
        game.save_data = SaveData(event_flags={"story.open"})
        parent = Mock(map_id="forest", bgm_id="da3-forest", sites=())
        game.map_resources = Mock(map=Mock(return_value=parent))
        game.encounter_system = Mock()
        game.encounter_system.defeat_return.return_value = DungeonExitReturn(
            FieldPosition(16, 38), Direction.DOWN, "forest",
        )
        game.party = (Mock(hp=10, paralyzed=False, is_front_row=True),)
        game._reset_field_actors = Mock()
        game._refresh_site_name_label = Mock()
        game.field_fade_active = True
        game.bgm = Mock()

        with (patch("game.FieldMovement") as movement,
              patch("game.FieldRenderer") as renderer):
            game._apply_battle_return()

        self.assertIs(game.current_map, parent)
        self.assertIs(game.field_renderer, renderer.return_value)
        self.assertFalse(game.field_fade_active)
        movement.assert_called_once_with(
            parent, start=FieldPosition(16, 38), facing=Direction.DOWN,
            event_flags={"story.open"},
        )
        game._reset_field_actors.assert_called_once_with()
        game._refresh_site_name_label.assert_called_once_with(force=True)
        game.bgm.transition_to.assert_called_once_with("da3-forest")

    @patch("game.pyxel.play_pos", return_value=None)
    def test_field_defeat_restarts_bgm_after_teleport_sound(
        self,
        play_pos: Mock,
    ) -> None:
        game = Game.__new__(Game)
        game.battle_return_result = BattleResult.DEFEAT
        game.battle_scene = None
        game.current_map = Mock(bgm_id="da3-forest")
        game.field = Mock(position=FieldPosition(20, 20))
        game.save_data = SaveData()
        game.map_resources = Mock()
        game.encounter_system = Mock()
        game.encounter_system.defeat_return.return_value = None
        game.party = (
            Mock(hp=10, paralyzed=False, is_front_row=True),
        )
        game.bgm = Mock()

        game._apply_battle_return()

        game.bgm.stop.assert_called_once_with()
        game.bgm.play.assert_not_called()
        game.bgm.transition_to.assert_not_called()
        self.assertTrue(game.defeat_return_bgm_restart_pending)

        game.battle_return_fade = FadeThroughBlack(DEFAULT_FADE_FRAME_COUNT)
        game.battle_return_fade.start_fade_in()
        game.defeat_return_message = None
        game.defeat_return_sound_waiting = True
        game.palette_shifter = Mock(base_colors=(0,))

        game._update_battle_return(InputState())

        play_pos.assert_called_once_with(SE_CHANNEL)
        game.bgm.play.assert_called_once_with("da3-forest")
        self.assertFalse(game.defeat_return_bgm_restart_pending)
        self.assertEqual(game.battle_return_fade.elapsed_frames, 1)

    def test_victory_return_counts_the_completed_battle(self) -> None:
        game = Game.__new__(Game)
        game.battle_return_result = BattleResult.VICTORY
        battle_scene = Mock()
        member = Mock(hp=10, paralyzed=False, is_front_row=True)
        game.battle_scene = battle_scene
        game.party = (member,)
        game.save_data = SaveData(battle_count=4)
        game.current_map = Mock(bgm_id="da3-forest")
        game.bgm = Mock()

        game._apply_battle_return()

        self.assertEqual(game.save_data.battle_count, 5)
        battle_scene.clear_temporary_member_conditions.assert_called_once_with()
        battle_scene.release_palette_variants.assert_called_once_with()
        member.fully_recover.assert_not_called()
        member.recover_world_map_entry_ailments.assert_not_called()

    def test_victory_and_escape_return_use_the_encounter_bgm_position(self) -> None:
        for result in (BattleResult.VICTORY, BattleResult.ESCAPED):
            with self.subTest(result=result):
                game = Game.__new__(Game)
                game.battle_return_result = result
                game.battle_scene = Mock(
                    return_bgm_id="da3-field", return_bgm_start_sec=12.5,
                )
                game.party = ()
                game.save_data = SaveData()
                game.current_map = Mock(bgm_id="da3-field")
                game.bgm = Mock()

                game._apply_battle_return()

                game.bgm.transition_to.assert_called_once_with("da3-field", start_sec=12.5)
                self.assertIsNone(game.battle_scene)

    def test_battle_return_permanently_advances_first_recoverable_rear(
        self,
    ) -> None:
        return_paths = (
            (LaunchMode.NORMAL, False),
            (LaunchMode.PLAYTHROUGH, False),
            (LaunchMode.PLAYTHROUGH, True),
        )
        items = load_mock_items()
        skills = load_mock_skills()
        for mode, in_dungeon in return_paths:
            for result in (BattleResult.VICTORY, BattleResult.ESCAPED):
                with self.subTest(mode=mode, in_dungeon=in_dungeon, result=result):
                    game = Game.__new__(Game)
                    game.launch_mode = mode
                    game.battle_return_result = result
                    defeated_front, rear, other_rear = load_mock_party(items, skills)[:3]
                    defeated_front.hp = 0
                    defeated_front.formation_row = FormationRow.FRONT
                    rear.formation_row = other_rear.formation_row = FormationRow.BACK
                    game.party = (defeated_front, rear, other_rear)
                    game.battle_scene = Mock()
                    game.save_data = SaveData()
                    game.current_map = Mock(bgm_id="da3-forest")
                    game.bgm = Mock()
                    if in_dungeon:
                        game.debug_dungeon_scene = Mock(waiting_for_battle=True)
                        game.debug_dungeon_scene.complete_battle.side_effect = (
                            lambda *, victory: self.assertTrue(rear.is_front_row)
                        )

                    game._apply_battle_return()

                    self.assertTrue(rear.is_front_row)
                    self.assertFalse(other_rear.is_front_row)
                    self.assertIsNone(game.battle_scene)

    def test_escape_return_fades_the_result_out_before_showing_the_field(
        self,
    ) -> None:
        game = Game.__new__(Game)
        game.palette_shifter = Mock(base_colors=(0,))
        game._apply_battle_return = Mock()

        game._begin_battle_return(BattleResult.ESCAPED)

        game._apply_battle_return.assert_not_called()
        self.assertIs(game.battle_return_result, BattleResult.ESCAPED)
        self.assertIs(game.battle_return_fade.phase, FadePhase.FADING_OUT)

    def test_result_return_keeps_bgm_volume_during_the_entire_screen_fade(self) -> None:
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from resources.audio import BgmPlayer
        from tests.test_audio_resources import FakePyxel

        for result in (BattleResult.VICTORY, BattleResult.ESCAPED):
            for bgm_id in ("da3-field", "da3-lvup"):
                with self.subTest(result=result, bgm_id=bgm_id), TemporaryDirectory() as directory:
                    root = Path(directory)
                    for name in ("da3-field", "da3-lvup"):
                        (root / f"{name}.ogg").touch()
                    px = FakePyxel()
                    player = BgmPlayer(root, volume=2, pyxel_api=px)
                    player.play("da3-field", start_sec=12.5)
                    if bgm_id == "da3-lvup":
                        player.play_once_then("da3-lvup", "da3-field")
                    gain = px.channels[player.channel].gain
                    play_count = len(px.play_calls)
                    stop_count = len(px.stop_calls)
                    game = Game.__new__(Game)
                    game.bgm = player
                    game.current_map = Mock(bgm_id="da3-field")
                    game.battle_scene = Mock(
                        return_bgm_id="da3-field", return_bgm_start_sec=12.5,
                    )
                    game.palette_shifter = Mock(base_colors=(0,))
                    game.party = ()
                    game.save_data = SaveData()
                    game._resume_event_after_battle = Mock()

                    game._begin_battle_return(result)
                    for _frame in range(DEFAULT_FADE_FRAME_COUNT * 2):
                        game._update_battle_return(InputState())
                        self.assertEqual(px.channels[player.channel].gain, gain)
                        self.assertEqual(player.current_id, bgm_id)

                    self.assertIsNone(game.battle_return_fade)
                    self.assertEqual(len(px.play_calls), play_count)
                    self.assertEqual(len(px.stop_calls), stop_count)

    def test_escape_without_result_starts_field_at_configured_volume(self) -> None:
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from resources.audio import BgmPlayer
        from tests.test_audio_resources import FakePyxel

        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "da3-field.ogg").touch()
            px = FakePyxel()
            player = BgmPlayer(root, volume=4, pyxel_api=px)
            gain = px.channels[player.channel].gain
            game = Game.__new__(Game)
            game.bgm = player
            game.current_map = Mock(bgm_id="da3-field")
            game.battle_scene = Mock(
                return_bgm_id="da3-field", return_bgm_start_sec=12.5,
            )
            game.palette_shifter = Mock(base_colors=(0,))
            game.party = ()
            game.save_data = SaveData()
            game._resume_event_after_battle = Mock()

            game._begin_battle_return(BattleResult.ESCAPED, screen_already_covered=True)
            self.assertEqual(player.current_id, "da3-field")
            self.assertEqual(px.channels[player.channel].gain, gain)
            for _frame in range(DEFAULT_FADE_FRAME_COUNT):
                game._update_battle_return(InputState())
                self.assertEqual(px.channels[player.channel].gain, gain)

            self.assertIsNone(game.battle_return_fade)
            self.assertEqual(len(px.play_calls), 1)
            self.assertEqual(px.play_calls[-1][2:], (12.5, True))

    def test_escape_without_result_reuses_the_existing_blackout(self) -> None:
        game = Game.__new__(Game)
        game.palette_shifter = Mock(base_colors=(0,))
        game._apply_battle_return = Mock()

        game._begin_battle_return(
            BattleResult.ESCAPED,
            screen_already_covered=True,
        )

        game._apply_battle_return.assert_called_once_with()
        self.assertIs(game.battle_return_result, BattleResult.ESCAPED)
        self.assertIs(game.battle_return_fade.phase, FadePhase.FADING_IN)

    def test_game_marks_skipped_escape_result_as_already_covered(self) -> None:
        game = Game.__new__(Game)
        game.battle_scene = Mock(
            phase=BattlePhase.ESCAPE,
            result=BattleResult.ESCAPED,
            result_overlay=None,
            is_party_command_ready=False,
        )
        game.pending_first_party_turn_hint = False
        game._show_hint_once = Mock()
        game._begin_battle_return = Mock()

        game._update_battle_scene(InputState())

        game._begin_battle_return.assert_called_once_with(
            BattleResult.ESCAPED,
            screen_already_covered=True,
        )

    @patch("game.pyxel.play_pos")
    @patch("game.play_se")
    @patch("game.MessageOverlay")
    def test_defeat_return_waits_at_black_for_rescue_message(
        self,
        message_overlay: Mock,
        play: Mock,
        play_pos: Mock,
    ) -> None:
        game = Game.__new__(Game)
        game.settings = Settings(language=Language.JAPANESE)
        game.texts = Mock()
        game.texts.lines.return_value = (
            "line 1",
            "line 2",
            "line 3",
            "line 4",
        )
        game.fonts = object()
        game.faces = object()
        game.palette_shifter = Mock(base_colors=(0,))
        game.bgm = Mock()
        game._apply_battle_return = Mock()
        message_overlay.return_value.update.return_value = False

        game._begin_battle_return(BattleResult.DEFEAT)
        for _frame in range(DEFAULT_FADE_FRAME_COUNT):
            game._update_battle_return(InputState())

        self.assertIs(
            game.defeat_return_message,
            message_overlay.return_value,
        )
        self.assertIs(game.battle_return_fade.phase, FadePhase.FADING_IN)
        game._apply_battle_return.assert_not_called()
        self.assertEqual(
            message_overlay.call_args.kwargs["lines"],
            game.texts.lines.return_value,
        )
        text_key, localizer = game.texts.lines.call_args.args
        self.assertEqual(text_key, "defeat.return.message")
        self.assertIs(localizer.language, Language.JAPANESE)
        face = message_overlay.call_args.kwargs["face_position"]
        self.assertEqual((face.x, face.y), (0, 224))
        play.assert_not_called()

        message_overlay.return_value.update.return_value = True
        game._update_battle_return(InputState())

        self.assertIsNone(game.defeat_return_message)
        game._apply_battle_return.assert_called_once_with()
        self.assertEqual(
            game.palette_shifter.set_global_mix.call_args.kwargs["base_rate"],
            0.0,
        )
        play.assert_called_once()
        self.assertTrue(game.defeat_return_sound_waiting)
        self.assertEqual(game.battle_return_fade.elapsed_frames, 0)

        play_pos.return_value = (8, 0)
        game._update_battle_return(InputState())

        play_pos.assert_called_once_with(SE_CHANNEL)
        self.assertTrue(game.defeat_return_sound_waiting)
        self.assertEqual(game.battle_return_fade.elapsed_frames, 0)

        play_pos.return_value = None
        game._update_battle_return(InputState())

        self.assertFalse(game.defeat_return_sound_waiting)
        self.assertEqual(game.battle_return_fade.elapsed_frames, 1)

    @patch("game.pyxel.camera")
    @patch("game.pyxel.cls")
    def test_defeat_return_message_draws_over_black_instead_of_battle(
        self,
        clear: Mock,
        camera: Mock,
    ) -> None:
        game = Game.__new__(Game)
        game.alert = Mock(camera_x=0)
        game.encounter_transition = None
        game.battle_scene = Mock()

        for event_active, show_message in ((False, True), (True, True), (True, False)):
            with self.subTest(event_active=event_active, show_message=show_message):
                clear.reset_mock()
                message = Mock() if show_message else None
                game.defeat_return_event_active = event_active
                game.event_message = message if event_active else None
                game.defeat_return_message = None if event_active else message
                game.draw()

                clear.assert_called_once_with(0)
                if message is not None:
                    message.draw.assert_called_once_with()
                game.battle_scene.draw.assert_not_called()


if __name__ == "__main__":
    unittest.main()
