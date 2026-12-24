"""Map-free, interactive dungeon simulation using production treasure rules."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from copy import copy

import pyxel

from chaos_cave import MANTLE_KEY, ChaosCaveOutcome, roll_outcome, roll_treasure
from debug_dungeon import (
    FIELD_WARP_TARGET, HEALING_SPRING_EVENT_ID, DebugDungeon, DungeonCheckpoint, DungeonProgress, DungeonStep,
)
from input import InputState
from localization import Localizer, format_number
from member import Member
from resources import FontRole, play_se
from resources.audio import TELEPORT_SE_ID
from resources.maps import MapTreasureContents
from state import Language, SaveData
from systems.event_progression import set_event_flag
from systems.treasure import TreasureOpenStatus
from ui import NEGATIVE_COLOR, POSITIVE_COLOR, CursorTarget, LocalizedWindowTextFactory, MessageOverlay, Window, WindowFactory
from ui.chaos_cave_npc import ChaosCaveNpcOverlay
from ui.debug_text import DEBUG_TEXT
from ui.destination_map import PLAYTHROUGH_ROW_STEP, PLAYTHROUGH_WINDOW_GRID
from ui.event_message import wrap_japanese_message
from ui.spell_learned import SpellLearnedPopup


TITLE_Y = 3
FIRST_CHOICE_Y = 14
SECOND_CHOICE_Y = FIRST_CHOICE_Y + PLAYTHROUGH_ROW_STEP
EVENT_STEPS = ("simple_event", "event_battle")


class DebugDungeonScene:
    def __init__(self, *, dungeon: DebugDungeon, background, party, save_data: SaveData, settings, fonts, texts, items,
                 treasure_system, on_battle: Callable[[DungeonStep], bool],
                 on_npc_battle: Callable[[tuple[str, ...]], bool],
                 on_event: Callable[[str], bool],
                 on_menu: Callable[[], None], on_exit: Callable[[], None], alert,
                 can_exit_at_end: bool = False,
                 on_simple_event: Callable[[str], bool] | None = None,
                 simple_event_has_action: Callable[[str], bool] | None = None,
                 on_spell_unsealed: Callable[[str, Iterable[Member]], SpellLearnedPopup | None] | None = None) -> None:
        self.background = background
        self.progress = DungeonProgress(dungeon)
        self.party = party
        self.save_data = save_data
        self.settings = settings
        self.fonts = fonts
        self.texts = texts
        self.items = items
        self.treasure_system = treasure_system
        self.on_battle = on_battle
        self.on_npc_battle = on_npc_battle
        self.on_event = on_event
        self.on_simple_event = on_simple_event
        self.simple_event_has_action = simple_event_has_action
        self.on_spell_unsealed = on_spell_unsealed
        self.on_menu = on_menu
        self.on_exit = on_exit
        self.can_exit_at_end = can_exit_at_end
        self.alert = alert
        self.message: MessageOverlay | SpellLearnedPopup | None = None
        self.chaos_npc: ChaosCaveNpcOverlay | None = None
        self.warp_confirmation: Window | None = None
        self.waiting_for_battle = False
        self.waiting_for_event = False
        self._back_selected = False
        self.placements = LocalizedWindowTextFactory.from_language(fonts, Language.JAPANESE, role=FontRole.LARGE)
        self.windows = WindowFactory(self.placements.font)
        self.refresh()

    @property
    def dungeon(self) -> DebugDungeon:
        return self.progress.dungeon

    def _skip_step(self, step: DungeonStep) -> bool:
        if step.type == "simple_event" and self.simple_event_has_action is not None:
            return not self.simple_event_has_action(step.event_id)
        if step.type == "event_battle":
            return step.flag_id is not None and step.flag_id in self.save_data.event_flags
        if step.type == "treasure":
            return (self.dungeon.treasure_map_id, step.id) in self.save_data.opened_treasures
        if step.type == "warp":
            return step.flag_id not in self.save_data.event_flags
        return False

    def resume(self, checkpoint: DungeonCheckpoint) -> None:
        self.progress = DungeonProgress.from_checkpoint(self.dungeon, checkpoint)
        self._back_selected = False
        self.refresh()

    def refresh(self) -> None:
        finished = self.progress.current is None
        total = self.dungeon.total_steps
        percent = self.progress.completed_steps * 100 // total if total else 0
        progress = DEBUG_TEXT.dungeon_progress.format(percent=percent)
        title = DEBUG_TEXT.location_heading.format(name=self.progress.display_name)
        lines = wrap_japanese_message((title,))
        placements = [self.placements.create(line, 4, TITLE_Y + 3 * i) for i, line in enumerate(lines)]
        progress_y = placements[-1].y + PLAYTHROUGH_ROW_STEP
        placements.append(self.placements.create(progress, 4, progress_y))
        if self.progress.at_dead_end:
            placements.append(self.placements.create(DEBUG_TEXT.dungeon_dead_end, 31, progress_y))
        elif finished and total:
            placements.append(self.placements.create(DEBUG_TEXT.dungeon_finished, 31, progress_y))
        choices = []
        if not finished and not self.progress.at_dead_end:
            choices.append(("next", DEBUG_TEXT.dungeon_next))
        elif finished and self.can_exit_at_end and total:
            choices.append(("exit", DEBUG_TEXT.dungeon_exit))
        if self.progress.at_entrance:
            choices.append(("exit", DEBUG_TEXT.dungeon_exit))
        else:
            choices.append(("back", DEBUG_TEXT.dungeon_back))
        targets = []
        for i, (key, label) in enumerate(choices):
            y = FIRST_CHOICE_Y + i * PLAYTHROUGH_ROW_STEP
            placements.append(self.placements.create(label, 6, y))
            targets.append(CursorTarget(3, y, key=key))
        self.window = self.windows.create(*PLAYTHROUGH_WINDOW_GRID, placements)
        self.cursor = self.window.set_cursor(targets)
        if self._back_selected:
            self.cursor.select_key(choices[-1][0])
        self._step_notice = None
        self._update_step_notice()

    def _update_step_notice(self) -> None:
        if self._step_notice is not None:
            self.window.remove_text(self._step_notice)
            self._step_notice = None
        key = self.cursor.selected_key
        if key not in ("next", "back") or self.waiting_for_event or self.waiting_for_battle:
            return
        # Only the position of the copy changes. Never roll encounters during preview.
        step = copy(self.progress).select_step(backward=key == "back", skip=self._skip_step)
        if step is None:
            return
        if step.type == "healing_spring":
            text, color = DEBUG_TEXT.dungeon_spring_notice, POSITIVE_COLOR
        elif step.type in EVENT_STEPS:
            text, color = DEBUG_TEXT.dungeon_event_warning, NEGATIVE_COLOR
        else:
            return
        self._step_notice = self.window.add_text(text, 24, self.cursor.selected_target.y, color=color)

    def advance(self, *, backward: bool = False) -> None:
        if (self.waiting_for_battle or self.waiting_for_event or self.warp_confirmation is not None
                or self.message is not None or self.chaos_npc is not None):
            return
        self._back_selected = backward
        skipped_battle = False
        while True:
            step = self.progress.select_step(backward=backward, skip=self._skip_step)
            if step is None:
                self.refresh()
                return
            if skipped_battle and step.type in EVENT_STEPS:
                # FADE revealed an event that could not be announced before the roll.
                self.progress.cancel_step()
                self.refresh()
                return
            if step.type == "chaos_cave":
                outcome = roll_outcome(self.progress.random)
                if outcome is not ChaosCaveOutcome.BATTLE:
                    self._advance_chaos_cave(step, outcome)
                    return
            if not self.progress.skip_random_battle():
                break
            self.progress.complete(skipped=True)
            skipped_battle = True

        if step.type in ("healing_spring", "simple_event"):
            event_id = HEALING_SPRING_EVENT_ID if step.type == "healing_spring" else step.event_id
            start = self.on_event if step.type == "healing_spring" else self.on_simple_event
            if start is not None and start(event_id):
                self.waiting_for_event = True
            else:
                self.progress.cancel_step()
                self.alert.start()
                self.refresh()
        elif step.type == "treasure":
            self._open_treasure(step)
            self.progress.complete()
            self.refresh()
        elif step.type == "warp":
            self._show_warp_confirmation()
        else:
            self._set_battle_started(self.on_battle(step))

    def _advance_chaos_cave(self, step: DungeonStep, outcome: ChaosCaveOutcome) -> None:
        if outcome is ChaosCaveOutcome.TREASURE:
            contents = roll_treasure(step.encounter.monster_level, self.progress.random)
            status = self.treasure_system.grant(contents, members=self.party)
            self._show_treasure(contents, status)
            self.progress.complete()
            self.refresh()
        else:
            self.chaos_npc = ChaosCaveNpcOverlay(
                mantle=self.items[MANTLE_KEY], inventory=self.treasure_system.inventory, party=self.party,
                save_data=self.save_data, settings=self.settings, fonts=self.fonts, texts=self.texts,
                random_source=self.progress.random,
            )
            self.window.clear_cursor()

    def _set_battle_started(self, started: bool) -> None:
        if started:
            self.waiting_for_battle = True
        else:
            self.progress.cancel_step()
            self.alert.start()
            self.refresh()

    def _show_warp_confirmation(self) -> None:
        localizer = Localizer(Language.JAPANESE)
        device = (DEBUG_TEXT.dungeon_escape_device if self.progress.current.target_step_id == FIELD_WARP_TARGET
                  else DEBUG_TEXT.dungeon_warp_device)
        choices = (("yes", FIRST_CHOICE_Y), ("no", SECOND_CHOICE_Y))
        self.warp_confirmation = self.windows.create(
            *PLAYTHROUGH_WINDOW_GRID,
            (self.placements.create(device, 4, TITLE_Y),
             self.placements.create(DEBUG_TEXT.dungeon_warp_confirm, 4, TITLE_Y + PLAYTHROUGH_ROW_STEP),
             *(self.placements.create(self.texts.text(f"settings.{key}", localizer), 6, y)
               for key, y in choices)),
            opened=True,
        )
        self.warp_confirmation.set_cursor(
            CursorTarget(3, y, key=key) for key, y in choices
        ).select_key("yes")
        self.cursor.active = False

    def _update_warp_confirmation(self, input_state: InputState) -> None:
        confirmation = self.warp_confirmation
        if not (input_state.cancel.triggered or input_state.confirm.triggered):
            confirmation.update(input_state.navigation)
            return
        self.warp_confirmation = None
        if not input_state.cancel.triggered and confirmation.cursor.selected_key == "yes":
            play_se(TELEPORT_SE_ID)
            if self.progress.current.target_step_id == FIELD_WARP_TARGET:
                self.on_exit()
                return
            self.progress.warp()
            self._back_selected = False
        else:
            self.progress.complete()
        self.refresh()

    def complete_battle(self, *, victory: bool) -> None:
        if not self.waiting_for_battle:
            raise RuntimeError("debug dungeon has no active battle")
        self.waiting_for_battle = False
        step = self.progress.current
        if victory and step.type == "event_battle" and step.flag_id is not None:
            spell_key = set_event_flag(step.flag_id, self.save_data, self.party)
            if spell_key is not None and self.on_spell_unsealed is not None:
                self.message = self.on_spell_unsealed(spell_key, self.party)
        self.progress.complete()
        self.refresh()

    def cancel_battle(self) -> None:
        """Return to preparation after canceling a battle before it starts."""

        self.waiting_for_battle = False
        self.progress.cancel_step()
        self.refresh()

    def complete_event(self, *, succeeded: bool) -> None:
        if not self.waiting_for_event:
            raise RuntimeError("debug dungeon has no active event")
        self.waiting_for_event = False
        if succeeded:
            self.progress.complete()
        else:
            self.progress.cancel_step()
            self.alert.start()
        self.refresh()

    def _open_treasure(self, step: DungeonStep) -> None:
        status = self.treasure_system.open(self.dungeon.treasure_map_id, step.treasure_actor(), members=self.party)
        if status is TreasureOpenStatus.ALREADY_OPENED:
            return
        self._show_treasure(step.contents, status)

    def _show_treasure(self, contents: MapTreasureContents, status: TreasureOpenStatus) -> None:
        opened = status is TreasureOpenStatus.OPENED
        localizer = Localizer(self.settings.language)
        if contents.type == "gold":
            key = "treasure.received_gold" if opened else "treasure.found_gold"
            values = {"AMOUNT": format_number(contents.amount)}
        else:
            key = "treasure.received_item" if opened else "treasure.found_item"
            values = {"ITEM": str(self.items[contents.item_key].localized_name(localizer))}
        lines = list(self.texts.formatted_lines(key, localizer, values))
        if opened:
            play_se("treasure_open")
        else:
            lines.append(self.texts.text("treasure.capacity_exceeded", localizer))
        self.message = MessageOverlay(lines=tuple(lines), settings=self.settings, fonts=self.fonts)

    def update(self, input_state: InputState) -> None:
        if self.chaos_npc is not None:
            if self.chaos_npc.update(input_state):
                monster_keys = self.chaos_npc.monster_keys
                self.chaos_npc = None
                if monster_keys:
                    self._set_battle_started(self.on_npc_battle(monster_keys))
                else:
                    self.progress.complete()
                    self.refresh()
            return
        if self.message is not None:
            if self.message.update(input_state):
                self.message = None
            return
        if self.warp_confirmation is not None:
            self._update_warp_confirmation(input_state)
            return
        if self.waiting_for_battle or self.waiting_for_event:
            return
        if input_state.menu.triggered:
            self.on_menu()
        elif input_state.confirm.triggered:
            key = self.cursor.selected_key
            if key in ("next", "back"):
                self.advance(backward=key == "back")
            elif key == "exit":
                self.on_exit()
        elif self.window.update(input_state.navigation):
            self._update_step_notice()

    def draw(self) -> None:
        pyxel.blt(0, 0, self.background, 0, 0, 256, 240)
        if self.message is not None:
            self.message.draw()
        elif self.warp_confirmation is not None:
            self.warp_confirmation.draw()
        elif self.chaos_npc is not None:
            self.chaos_npc.draw()
        elif not self.waiting_for_event:
            self.window.draw()
