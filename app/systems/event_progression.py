"""Update event flags and apply their progression rules."""

from collections.abc import Iterable

if __package__ == "systems":
    from event_flags import (
        EVENT_SPELL_KEY_BY_FLAG, FIORA_AWAKENED, HIDEOUT_ENABLED, PERMANENT_EVENT_FLAGS,
    )
    from member import FIORA_CHARACTER_KEY, Member
    from state import SaveData
else:
    from ..event_flags import (
        EVENT_SPELL_KEY_BY_FLAG, FIORA_AWAKENED, HIDEOUT_ENABLED, PERMANENT_EVENT_FLAGS,
    )
    from ..member import FIORA_CHARACTER_KEY, Member
    from ..state import SaveData


def party_magic_power_permille(internal_level: int, *, trial_cleared: bool) -> int:
    """Return the caster's offensive spell power in thousandths, without float rounding."""

    return 1000 if trial_cleared else 1000 - 5 * internal_level


def set_event_flag(
    flag_id: str, save_data: SaveData, members: Iterable[Member],
) -> str | None:
    """Apply the flag and return the spell key when a seal is newly broken."""

    was_set = flag_id in save_data.event_flags
    if flag_id == FIORA_AWAKENED:
        for member in members:
            if member.definition.key == FIORA_CHARACTER_KEY:
                member.awaken()
                break
    if flag_id == HIDEOUT_ENABLED and not was_set:
        save_data.hideout_eligible_character_keys.update(member.definition.key for member in members)
    save_data.event_flags.add(flag_id)
    return None if was_set else EVENT_SPELL_KEY_BY_FLAG.get(flag_id)


def clear_event_flag(flag_id: str, event_flags: set[str]) -> bool:
    if flag_id in PERMANENT_EVENT_FLAGS:
        return False
    event_flags.discard(flag_id)
    return True
