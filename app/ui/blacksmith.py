"""Simple-event menu for choosing an ore and the item to forge."""

from __future__ import annotations

from collections.abc import Callable

from input import InputState
from item import Item
from localization import Localizer
from resources import FontResources
from state import Language, Settings
from systems.blacksmith import BlacksmithSystem
from text_catalog import TextCatalog

from .event_message import MessageOverlay
from .localized_text import LocalizedWindowTextFactory
from .window import CursorTarget, WindowFactory


class BlacksmithOverlay:
    def __init__(
        self,
        blacksmith: BlacksmithSystem,
        *,
        settings: Settings,
        texts: TextCatalog,
        fonts: FontResources,
        on_invalid_action: Callable[[], None],
    ) -> None:
        self.blacksmith = blacksmith
        self.settings = settings.with_language(Language.JAPANESE)
        self.texts = texts
        self.fonts = fonts
        self.on_invalid_action = on_invalid_action
        self.localizer = Localizer(self.settings.language)
        self.text_factory = LocalizedWindowTextFactory.from_language(
            fonts, self.settings.language,
        )
        self.window_factory = WindowFactory(self.text_factory.font)
        self.ore: Item | None = None
        self.result: MessageOverlay | None = None
        self._show_choices("blacksmith.choose_ore", blacksmith.available_ores())

    def _show_choices(self, prompt_key: str, items: tuple[Item, ...]) -> None:
        rows = [self.text_factory.create(self.texts.text(prompt_key, self.localizer), 3, 2)]
        targets = []
        for index, item in enumerate(items):
            y = 7 + 4 * index
            name = item.localized_name(self.localizer)
            if self.ore is None:
                name = f"{name}  ×{self.blacksmith.inventory.quantity(item)}"
            rows.append(self.text_factory.create(name, 6, y))
            targets.append(CursorTarget(3, y, key=item))
        height = 8 + 4 * len(items)
        self.window = self.window_factory.create(8, (60 - height) // 2, 48, height, rows)
        self.cursor = self.window.set_cursor(targets)

    def _choose_ore(self) -> bool:
        self.ore = None
        ores = self.blacksmith.available_ores()
        if not ores:
            return True
        self._show_choices("blacksmith.choose_ore", ores)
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
                self._show_choices("blacksmith.choose_product", self.blacksmith.products_for(item.key))
            elif self.blacksmith.forge(self.ore.key, item.key):
                lines = (item.localized_name(self.localizer), *self.texts.lines(
                    "blacksmith.forged", self.localizer,
                ))
                self.result = MessageOverlay(lines=lines, settings=self.settings, fonts=self.fonts)
            else:
                self.on_invalid_action()
            return False
        self.window.update(input_state.navigation)
        return False

    def draw(self) -> None:
        if self.result is not None:
            self.result.draw()
        else:
            self.window.draw()
