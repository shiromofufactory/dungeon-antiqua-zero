"""Map-free, interactive dungeon simulation using production treasure rules."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from chaos_cave import MANTLE_KEY, ChaosCaveOutcome, roll_outcome, roll_treasure
from debug_dungeon import HEALING_SPRING_EVENT_ID, DebugDungeon, DungeonCheckpoint, DungeonProgress, DungeonStep
from input import InputState
from localization import Localizer, format_number
from member import Member
from resources import play_se
from resources.maps import MapTreasureContents
from state import Language, SaveData
from systems.event_progression import set_event_flag
from systems.treasure import TreasureOpenStatus
from ui import CursorTarget, DEFAULT_TEXT_COLOR, DISABLED_COLOR, NEGATIVE_COLOR, LocalizedWindowTextFactory, MessageOverlay, Window, WindowFactory
from ui.chaos_cave_npc import ChaosCaveNpcOverlay
from ui.debug_text import DEBUG_TEXT
from ui.spell_learned import SpellLearnedPopup


class DebugDungeonScene:
    def __init__(self, *, dungeon: DebugDungeon, party, save_data: SaveData, settings, fonts, texts, items,
                 treasure_system, on_battle: Callable[[DungeonStep], bool],
                 on_npc_battle: Callable[[tuple[str, ...]], bool],
                 on_event: Callable[[str], bool],
                 on_menu: Callable[[], None], on_exit: Callable[[], None], alert,
                 on_simple_event: Callable[[str], bool] | None = None,
                 exit_location_name: Callable[[bool], str | None] | None = None,
                 on_spell_unsealed: Callable[[str, Iterable[Member]], SpellLearnedPopup | None] | None = None) -> None:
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
        self.on_spell_unsealed = on_spell_unsealed
        self.on_menu = on_menu
        self.exit_location_name = exit_location_name
        self.on_exit = on_exit
        self.alert = alert
        self.message: MessageOverlay | SpellLearnedPopup | None = None
        self.chaos_npc: ChaosCaveNpcOverlay | None = None
        self.warp_confirmation: Window | None = None
        self.notice = ""
        self.waiting_for_battle = False
        self.waiting_for_event = False
        self.placements = LocalizedWindowTextFactory.from_language(fonts, Language.JAPANESE)
        self.windows = WindowFactory(fonts.font_for(Language.JAPANESE))
        self.refresh()

    @property
    def dungeon(self) -> DebugDungeon:
        return self.progress.dungeon

    def _event_battle_cleared(self) -> bool:
        step = self.progress.current
        return bool(step is not None and step.type == "event_battle"
                    and step.flag_id is not None and step.flag_id in self.save_data.event_flags)

    def _warp_available(self, step: DungeonStep) -> bool:
        return step.flag_id in self.save_data.event_flags

    def resume(self, checkpoint: DungeonCheckpoint) -> None:
        self.progress = DungeonProgress.from_checkpoint(self.dungeon, checkpoint)
        self.refresh()

    def refresh(self) -> None:
        p = self.progress
        step = p.current
        placements = [
            self.placements.create(self.dungeon.name, 4, 3),
            self.placements.create(DEBUG_TEXT.dungeon_progress.format(
                current=p.step_number, total=self.dungeon.total_steps), 4, 8),
        ]
        if p.fade_active:
            placements.append(self.placements.create(DEBUG_TEXT.dungeon_fade_active, 4, 12))
        if self._event_battle_cleared():
            summary = DEBUG_TEXT.dungeon_battle_cleared
        elif step is not None and step.type == "event_battle":
            summary = DEBUG_TEXT.dungeon_warning
        elif step is None:
            summary = DEBUG_TEXT.dungeon_finished
        elif step.type == "healing_spring":
            summary = DEBUG_TEXT.dungeon_healing_spring
        elif step.type == "simple_event":
            summary = DEBUG_TEXT.dungeon_simple_event
        elif step.type == "warp" and self._warp_available(step):
            summary = DEBUG_TEXT.dungeon_warp_available
        else:
            summary = ""
        placements.extend((self.placements.create(summary, 4, 17,
                               color=NEGATIVE_COLOR if step is not None and step.type == "event_battle"
                               and not self._event_battle_cleared() else DEFAULT_TEXT_COLOR),
                           self.placements.create(self.notice, 4, 21)))
        localizer = Localizer(self.settings.language)
        member_texts = LocalizedWindowTextFactory.from_language(self.fonts, self.settings.language)
        placements.extend((self.placements.create("HP", 32, 25), self.placements.create("MP", 47, 25)))
        for index, member in enumerate(self.party):
            name = member.definition.localized_name(localizer)
            y = 28 + index * 3
            placements.extend((member_texts.create(name, 4, y),
                               self.placements.create(str(member.hp), 32, y),
                               self.placements.create(str(member.mp), 47, y)))
        location = self.exit_location_name(step is None) if self.exit_location_name else None
        exit_label = DEBUG_TEXT.dungeon_exit_to.format(name=location) if location else DEBUG_TEXT.dungeon_exit
        choices = (("next", DEBUG_TEXT.dungeon_next), ("exit", exit_label),
                   ("menu", DEBUG_TEXT.dungeon_menu))
        for index, (key, label) in enumerate(choices):
            placements.append(self.placements.create(label, 6, 47 + index * 4,
                color=DISABLED_COLOR if key == "next" and step is None else DEFAULT_TEXT_COLOR))
        self.window = self.windows.create(0, 0, 64, 60, tuple(placements), opened=True)
        self.cursor = self.window.set_cursor(tuple(
            CursorTarget(3, 47 + index * 4, key=key)
            for index, (key, _) in enumerate(choices) if key != "next" or step is not None
        ))

    def advance(self) -> None:
        step = self.progress.current
        if (step is None or self.waiting_for_battle or self.waiting_for_event or self.warp_confirmation is not None
                or self.message is not None or self.chaos_npc is not None):
            return
        if self._event_battle_cleared():
            self.progress.complete()
            self.notice = DEBUG_TEXT.dungeon_battle_skipped
            self.refresh()
        elif step.type in ("healing_spring", "simple_event"):
            event_id = HEALING_SPRING_EVENT_ID if step.type == "healing_spring" else step.event_id
            start = self.on_event if step.type == "healing_spring" else self.on_simple_event
            if start is not None and start(event_id):
                self.waiting_for_event = True
            else:
                self.notice = DEBUG_TEXT.dungeon_event_error
                self.refresh()
        elif step.type == "treasure":
            self._open_treasure(step)
            self.progress.complete()
            self.refresh()
        elif step.type == "chaos_cave":
            self._advance_chaos_cave(step)
        elif step.type == "warp":
            if self._warp_available(step):
                self._show_warp_confirmation()
            else:
                self.progress.complete()
                self.notice = ""
                self.refresh()
        else:
            self._start_step_battle(step)

    def _advance_chaos_cave(self, step: DungeonStep) -> None:
        outcome = roll_outcome(self.progress.random)
        if outcome is ChaosCaveOutcome.BATTLE:
            self._start_step_battle(step)
        elif outcome is ChaosCaveOutcome.TREASURE:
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

    def _start_step_battle(self, step: DungeonStep) -> None:
        if self.progress.skip_random_battle():
            self.progress.complete()
            self.notice = DEBUG_TEXT.dungeon_skipped
            self.refresh()
        else:
            self._set_battle_started(self.on_battle(step))

    def _set_battle_started(self, started: bool) -> None:
        if started:
            self.waiting_for_battle = True
        else:
            self.notice = DEBUG_TEXT.dungeon_error
            self.alert.start()
            self.refresh()

    def _show_warp_confirmation(self) -> None:
        localizer = Localizer(Language.JAPANESE)
        choices = (("yes", 7), ("no", 11))
        self.warp_confirmation = self.windows.create(
            8, 22, 48, 16,
            (self.placements.create(DEBUG_TEXT.dungeon_warp_confirm, 4, 2),
             *(self.placements.create(self.texts.text(f"settings.{key}", localizer), 7, y)
               for key, y in choices)),
            opened=True,
        )
        self.warp_confirmation.set_cursor(
            CursorTarget(4, y, key=key) for key, y in choices
        ).select_key("yes")
        self.cursor.active = False

    def _update_warp_confirmation(self, input_state: InputState) -> None:
        confirmation = self.warp_confirmation
        if not (input_state.cancel.triggered or input_state.confirm.triggered):
            confirmation.update(input_state.navigation)
            return
        if not input_state.cancel.triggered and confirmation.cursor.selected_key == "yes":
            self.progress.warp()
            self.notice = DEBUG_TEXT.dungeon_warp_completed
        else:
            self.progress.complete()
            self.notice = ""
        self.warp_confirmation = None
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
        self.notice = DEBUG_TEXT.dungeon_battle_finished
        self.refresh()

    def cancel_battle(self) -> None:
        """Return to preparation after canceling a battle before it starts."""

        self.waiting_for_battle = False
        self.refresh()

    def complete_event(self, *, succeeded: bool) -> None:
        if not self.waiting_for_event:
            raise RuntimeError("debug dungeon has no active event")
        self.waiting_for_event = False
        if succeeded:
            self.progress.complete()
            self.notice = ""
        else:
            self.notice = DEBUG_TEXT.dungeon_event_error
        self.refresh()

    def _open_treasure(self, step: DungeonStep) -> None:
        status = self.treasure_system.open(self.dungeon.treasure_map_id, step.treasure_actor(), members=self.party)
        if status is TreasureOpenStatus.ALREADY_OPENED:
            self.notice = DEBUG_TEXT.dungeon_opened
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
        self.notice = ""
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
                    self.notice = ""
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
            if key == "next":
                self.advance()
            elif key == "exit":
                self.on_exit()
            elif key == "menu":
                self.on_menu()
        else:
            self.window.update(input_state.navigation)

    def draw(self) -> None:
        self.window.draw()
        if self.message is not None:
            self.message.draw()
        if self.warp_confirmation is not None:
            self.warp_confirmation.draw()
        if self.chaos_npc is not None:
            self.chaos_npc.draw()
