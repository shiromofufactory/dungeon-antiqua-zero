"""Dialogue and purchase confirmation for a merchant selling one item."""

from collections.abc import Iterable

from input import InputState
from item import Item
from localization import Localizer, format_number
from member import Member
from resources import FontResources, play_se
from resources.audio import CASH_SE_ID
from state import SaveData, Settings
from systems.inventory import InventorySystem
from systems.shop import purchase_item
from text_catalog import TextCatalog

from .event_message import EVENT_MESSAGE_FONT_ROLE, MessageOverlay
from .localized_text import LocalizedWindowTextFactory
from .window import CursorTarget, WindowFactory


class MerchantOfferOverlay:
    def __init__(
        self, *, item: Item, price: int, offer_text_key: str, inventory: InventorySystem,
        party: Iterable[Member], save_data: SaveData, settings: Settings, fonts: FontResources,
        texts: TextCatalog,
    ) -> None:
        self.item = item
        self.price = price
        self.inventory = inventory
        self.party = party
        self.save_data = save_data
        self.settings = settings
        self.fonts = fonts
        self.texts = texts
        self.localizer = Localizer(settings.language)
        lines = texts.formatted_lines(offer_text_key, self.localizer, {
            "PRICE": str(price), "GOLD": format_number(save_data.gold),
        })
        self.message = MessageOverlay(lines=lines, settings=settings, fonts=fonts)
        placements = LocalizedWindowTextFactory.from_language(
            fonts, settings.language, role=EVENT_MESSAGE_FONT_ROLE,
        )
        rows = (
            placements.create(texts.text("chaos_cave.mantle_buy", self.localizer), 6, 2),
            placements.create(texts.text("chaos_cave.mantle_decline", self.localizer), 6, 6),
        )
        self.choices = WindowFactory(placements.font).create(20, 24, 24, 12, rows, opened=True)
        cursor = self.choices.set_cursor((
            CursorTarget(3, 2, key="buy"), CursorTarget(3, 6, key="decline"),
        ))
        cursor.select_key("decline")

    def update(self, input_state: InputState) -> bool:
        if self.choices is None or not self.message.ready_for_choice:
            return self.message.update(input_state)
        if input_state.cancel.triggered:
            return True
        if not input_state.confirm.triggered:
            self.choices.update(input_state.navigation)
            return False
        if self.choices.cursor.selected_key == "decline":
            return True

        if self.price > self.save_data.gold:
            key = "chaos_cave.insufficient_gold"
        elif purchase_item(
            self.item, 1, cost=self.price, inventory=self.inventory,
            save_data=self.save_data, party=self.party,
        ):
            play_se(CASH_SE_ID)
            key = "chaos_cave.trade_complete"
        else:
            key = "treasure.capacity_exceeded"
        self.choices = None
        self.message = MessageOverlay(
            lines=self.texts.lines(key, self.localizer), settings=self.settings, fonts=self.fonts,
        )
        return False

    def draw(self) -> None:
        show_choices = self.choices is not None and self.message.ready_for_choice
        self.message.draw(show_wait_arrow=not show_choices)
        if show_choices:
            self.choices.draw()
