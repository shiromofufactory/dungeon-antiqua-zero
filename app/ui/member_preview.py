"""Read-only status and spell pages for a single member."""

from collections.abc import Collection, Mapping

from input import Direction, InputDevice, InputState
from member import Member
from rendering import PaletteShifter
from resources import FontResources
from spell import Spell
from state import Settings
from text_catalog import TextCatalog

from .spell_menu import SpellMenuOverlay, SpellSelectionPhase
from .status_menu import StatusMenuOverlay, StatusSelectionPhase


class MemberPreviewOverlay:
    def __init__(
        self, *, member: Member, spells: Mapping[str, Spell], event_spell_keys: Collection[str],
        settings: Settings, texts: TextCatalog, fonts: FontResources, faces: object,
        input_device: InputDevice, palette_shifter: PaletteShifter | None = None,
    ) -> None:
        self._spells = spells
        self._event_spell_keys = event_spell_keys
        self._view_options = dict(
            party=(member,), settings=settings, texts=texts, fonts=fonts, faces=faces,
            palette_shifter=palette_shifter,
        )
        self.view: StatusMenuOverlay | SpellMenuOverlay = self._status(input_device)

    def _status(self, input_device: InputDevice) -> StatusMenuOverlay:
        return StatusMenuOverlay(
            **self._view_options, input_device=input_device, show_page_navigation=True,
        )

    def update(self, input_state: InputState) -> bool:
        if (
            not input_state.cancel.triggered
            and self.view.phase in (StatusSelectionPhase.STATUS, SpellSelectionPhase.CASTER)
            and (
                input_state.navigation in (Direction.LEFT, Direction.RIGHT)
                or input_state.previous_page.triggered
                or input_state.next_page.triggered
            )
        ):
            if isinstance(self.view, StatusMenuOverlay):
                self.view = SpellMenuOverlay(
                    **self._view_options, spells=self._spells,
                    event_spell_keys=self._event_spell_keys, read_only=True,
                )
            else:
                self.view = self._status(input_state.device)
            return False
        return self.view.update(input_state)

    def draw(self) -> None:
        self.view.draw()
