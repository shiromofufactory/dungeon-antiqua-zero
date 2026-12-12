"""Simple-event menu for choosing an ore and the item to forge."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from input import InputState
from item import Item
from item_detail import item_detail_lines
from localization import Localizer, format_number
from member import Member
from rendering import PaletteShifter
from resources import FontResources
from spell import Spell
from state import Language, Settings
from systems.blacksmith import BlacksmithSystem
from text_catalog import TextCatalog

from .event_message import (
    EVENT_MESSAGE_FIRST_TEXT_Y,
    EVENT_MESSAGE_FONT_ROLE,
    EVENT_MESSAGE_TEXT_X,
    MessageOverlay,
)
from .localized_text import LocalizedWindowTextFactory
from .shop_party import ShopPartyPanel
from .window import CursorTarget, Window, WindowFactory, WindowText


PRODUCT_PROMPT_GRID = (0, 0, 64, 7)
PRODUCT_LIST_GRID = (0, 7, 32, 40)
PRODUCT_DETAIL_GRID = (31, 7, 33, 40)
PRODUCT_OWNED_X = 4
PRODUCT_OWNED_Y = 32


class BlacksmithOverlay:
    def __init__(
        self,
        blacksmith: BlacksmithSystem,
        *,
        party: tuple[Member, ...],
        spells: Mapping[str, Spell],
        settings: Settings,
        texts: TextCatalog,
        fonts: FontResources,
        faces: object,
        palette_shifter: PaletteShifter,
        on_invalid_action: Callable[[], None],
        on_forged: Callable[[], None],
    ) -> None:
        self.blacksmith = blacksmith
        self.spells = spells
        self.settings = settings.with_language(Language.JAPANESE)
        self.texts = texts
        self.fonts = fonts
        self.on_invalid_action = on_invalid_action
        self.on_forged = on_forged
        self.localizer = Localizer(self.settings.language)
        self.text_factory = LocalizedWindowTextFactory.from_language(
            fonts, self.settings.language,
        )
        self.window_factory = WindowFactory(
            self.text_factory.font, text_style=self.text_factory.apply,
        )
        self.product_prompt = self._create_product_prompt()
        self.party_panel = ShopPartyPanel(
            party=party,
            window_factory=self.window_factory,
            faces=faces,
            fonts=fonts,
            palette_shifter=palette_shifter,
        )
        self.item_info_window: Window | None = None
        self.product_owned_text: WindowText | None = None
        self.ore: Item | None = None
        self.result: MessageOverlay | None = None
        self._show_choices(blacksmith.available_ores())

    def _create_product_prompt(self) -> Window:
        text_factory = LocalizedWindowTextFactory.from_language(
            self.fonts, self.settings.language, role=EVENT_MESSAGE_FONT_ROLE,
        )
        prompt = text_factory.create(
            self.texts.text("blacksmith.choose_product", self.localizer),
            EVENT_MESSAGE_TEXT_X,
            EVENT_MESSAGE_FIRST_TEXT_Y,
        )
        return self.window_factory.create(
            *PRODUCT_PROMPT_GRID,
            (prompt,),
            font=text_factory.font,
        )

    def _show_choices(self, items: tuple[Item, ...]) -> None:
        choosing_ore = self.ore is None
        rows = []
        if choosing_ore:
            prompt = self.texts.text("blacksmith.choose_ore", self.localizer)
            rows.append(self.text_factory.create(prompt, 3, 2))
        targets = []
        first_y = 7 if choosing_ore else 2
        row_step = 4 if choosing_ore else 3
        for index, item in enumerate(items):
            y = first_y + row_step * index
            name = item.localized_name(self.localizer)
            if choosing_ore:
                name = f"{name}  ×{self.blacksmith.inventory.quantity(item)}"
            rows.append(self.text_factory.create(name, 6, y))
            targets.append(CursorTarget(3, y, key=item))
        if choosing_ore:
            height = 8 + 4 * len(items)
            grid = (8, (60 - height) // 2, 48, height)
        else:
            grid = PRODUCT_LIST_GRID
        self.window = self.window_factory.create(*grid, rows)
        self.cursor = self.window.set_cursor(targets)
        self.item_info_window = None
        self.product_owned_text = None
        if not choosing_ore:
            self._refresh_item_info()

    def _refresh_item_info(self) -> None:
        item = self.cursor.selected_key
        owned_count = self.blacksmith.inventory.total_quantity(item, self.blacksmith.members)
        owned_text = self.texts.formatted_text(
            "shop.owned_display", self.localizer, {"COUNT": format_number(owned_count)},
        )
        if self.product_owned_text is not None:
            self.window.remove_text(self.product_owned_text)
        self.product_owned_text = self.window.add_text(
            owned_text, PRODUCT_OWNED_X, PRODUCT_OWNED_Y,
        )
        lines = item_detail_lines(item, self.spells, self.localizer, self.texts)
        self.item_info_window = self.window_factory.create(
            *PRODUCT_DETAIL_GRID,
            (
                self.text_factory.create(line, 2, 2 + 3 * index)
                for index, line in enumerate(lines)
                if line
            ),
        )

    def _choose_ore(self) -> bool:
        self.ore = None
        ores = self.blacksmith.available_ores()
        if not ores:
            return True
        self._show_choices(ores)
        return False

    def update(self, input_state: InputState) -> bool:
        if self.result is not None:
            if self.result.update(input_state):
                self.result = None
                return self._choose_ore()
            return False
        if input_state.cancel.triggered:
            return self.ore is None or self._choose_ore()
        if input_state.confirm.triggered:
            item = self.cursor.selected_key
            if self.ore is None:
                self.ore = item
                self._show_choices(self.blacksmith.products_for(item.key))
            elif self.blacksmith.forge(self.ore.key, item.key):
                lines = (item.localized_name(self.localizer), *self.texts.lines(
                    "blacksmith.forged", self.localizer,
                ))
                self.result = MessageOverlay(lines=lines, settings=self.settings, fonts=self.fonts)
                self.on_forged()
            else:
                self.on_invalid_action()
            return False
        if self.window.update(input_state.navigation) and self.ore is not None:
            self._refresh_item_info()
        return False

    def draw(self) -> None:
        if self.result is not None:
            self.result.draw()
            return
        if self.item_info_window is None:
            self.window.draw()
            return
        self.product_prompt.draw()
        self.item_info_window.draw()
        self.window.draw()
        self.party_panel.window.draw()
        self.party_panel.draw(self.cursor.selected_key)
