"""Update event flags and apply their progression rules."""

from collections.abc import Iterable

if __package__ == "systems":
    from event_flags import FIORA_AWAKENED, HIDEOUT_ENABLED, PERMANENT_EVENT_FLAGS
    from member import FIORA_CHARACTER_KEY, Member
    from state import SaveData
else:
    from ..event_flags import FIORA_AWAKENED, HIDEOUT_ENABLED, PERMANENT_EVENT_FLAGS
    from ..member import FIORA_CHARACTER_KEY, Member
    from ..state import SaveData


def set_event_flag(
    flag_id: str, save_data: SaveData, members: Iterable[Member],
) -> None:
    if flag_id == FIORA_AWAKENED:
        for member in members:
            if member.definition.key == FIORA_CHARACTER_KEY:
                member.awaken()
                break
    if flag_id == HIDEOUT_ENABLED and flag_id not in save_data.event_flags:
        save_data.hideout_eligible_character_keys.update(member.definition.key for member in members)
    save_data.event_flags.add(flag_id)


def clear_event_flag(flag_id: str, event_flags: set[str]) -> bool:
    if flag_id in PERMANENT_EVENT_FLAGS:
        return False
    event_flags.discard(flag_id)
    return True
