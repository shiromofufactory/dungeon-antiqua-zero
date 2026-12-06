"""Dialogue and choices for a Cave of Chaos NPC encounter."""

from collections.abc import Iterable
from random import Random

from chaos_cave import ChaosCaveNpc, equipment_offers, mantle_price, roll_adventurers
from input import InputState
from item import Item
from localization import Localizer, format_number
from member import Member
from resources import FontResources
from state import Language, SaveData, Settings
from systems.inventory import InventorySystem
from systems.shop import purchase_item, sell_item
from text_catalog import TextCatalog

from .debug_text import DEBUG_TEXT
from .event_message import EVENT_MESSAGE_FONT_ROLE, MessageOverlay
from .localized_text import LocalizedWindowTextFactory
from .window import CursorTarget, Window, WindowFactory


class ChaosCaveNpcOverlay:
    def __init__(
        self, *, mantle: Item, inventory: InventorySystem, party: Iterable[Member],
        save_data: SaveData, settings: Settings, fonts: FontResources, texts: TextCatalog,
        random_source: Random,
    ) -> None:
        self.mantle = mantle
        self.inventory = inventory
        self.party = party
        self.save_data = save_data
        self.settings = settings
        self.fonts = fonts
        self.texts = texts
        self.random = random_source
        self.localizer = Localizer(settings.language)
        self.placements = LocalizedWindowTextFactory.from_language(fonts, settings.language)
        self.npc: ChaosCaveNpc | None = None
        self.monster_keys: tuple[str, ...] = ()
        self.offers: tuple[tuple[Item, int], ...] = ()
        self.choices: Window | None = None
        self.message = MessageOverlay(
            lines=(DEBUG_TEXT.dungeon_chaos_npc,), settings=settings.with_language(Language.JAPANESE), fonts=fonts,
        )

    def _show_npc(self) -> None:
        self.npc = self.random.choice(tuple(ChaosCaveNpc))
        key = f"chaos_cave.{self.npc.value}"
        if self.npc is ChaosCaveNpc.MANTLE_MERCHANT:
            cost = mantle_price(self.mantle, self.random)
            self.offers = ((self.mantle, cost),)
            lines = self.texts.formatted_lines(key, self.localizer, {
                "PRICE": str(cost), "GOLD": format_number(self.save_data.gold),
            })
            self._show_choices(tuple(
                self.texts.text(key, self.localizer)
                for key in ("chaos_cave.mantle_buy", "chaos_cave.mantle_decline")
            ), purchase=True)
        else:
            lines = self.texts.lines(key, self.localizer)
            if self.npc is ChaosCaveNpc.EQUIPMENT_BUYER:
                self.offers = equipment_offers(self.inventory.items, self.random)
                if self.offers:
                    labels = tuple(item.localized_name(self.localizer) for item, _ in self.offers)
                    decline_label = self.texts.text("chaos_cave.equipment_decline", self.localizer)
                    self._show_choices((*labels, decline_label))
                else:
                    lines += self.texts.lines("chaos_cave.no_equipment", self.localizer)
            elif self.npc is ChaosCaveNpc.ADVENTURERS:
                self.monster_keys = roll_adventurers(self.random)
        self.message = MessageOverlay(lines=lines, settings=self.settings, fonts=self.fonts)

    def _show_choices(self, labels: tuple[str, ...], *, purchase: bool = False) -> None:
        decline = len(self.offers)
        if purchase:
            placements = LocalizedWindowTextFactory.from_language(
                self.fonts, self.settings.language, role=EVENT_MESSAGE_FONT_ROLE,
            )
            grid = (20, 24, 24, 12)
        else:
            placements = self.placements
            grid = (0, 13, 64, 4 * len(labels) + 3)
        rows = []
        targets = []
        for index, label in enumerate(labels):
            y = 2 + index * 4
            rows.append(placements.create(label, 6, y))
            targets.append(CursorTarget(3, y, key=index))
            if not purchase and index < decline:
                price = self.texts.formatted_text("shop.gold_display", self.localizer, {
                    "GOLD": format_number(self.offers[index][1]),
                })
                x = 60 - (placements.text_width(price) + 3) // 4
                rows.append(placements.create(price, x, y))
        self.choices = WindowFactory(placements.font).create(*grid, tuple(rows), opened=True)
        cursor = self.choices.set_cursor(targets)
        if purchase:
            cursor.select_key(decline)

    def _trade(self, index: int) -> None:
        item, price = self.offers[index]
        if self.npc is ChaosCaveNpc.MANTLE_MERCHANT:
            if price > self.save_data.gold:
                key = "chaos_cave.insufficient_gold"
            elif purchase_item(item, 1, cost=price, inventory=self.inventory,
                               save_data=self.save_data, party=self.party):
                key = "chaos_cave.trade_complete"
            else:
                key = "treasure.capacity_exceeded"
        elif sell_item(item, 1, proceeds=price, inventory=self.inventory, save_data=self.save_data):
            key = "chaos_cave.trade_complete"
        else:
            key = "chaos_cave.no_equipment"
        self.choices = None
        self.message = MessageOverlay(
            lines=self.texts.lines(key, self.localizer), settings=self.settings, fonts=self.fonts,
        )

    def update(self, input_state: InputState) -> bool:
        if self.choices is not None and self.message.ready_for_choice:
            if input_state.cancel.triggered:
                return True
            if input_state.confirm.triggered:
                index = self.choices.cursor.selected_key
                if index == len(self.offers):
                    return True
                self._trade(index)
            else:
                self.choices.update(input_state.navigation)
            return False
        if not self.message.update(input_state):
            return False
        if self.npc is not None:
            return True
        self._show_npc()
        return False

    def draw(self) -> None:
        show_choices = self.choices is not None and self.message.ready_for_choice
        self.message.draw(show_wait_arrow=not show_choices)
        if show_choices:
            self.choices.draw()
