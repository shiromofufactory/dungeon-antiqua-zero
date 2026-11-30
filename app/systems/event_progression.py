"""Update event flags and apply their progression rules."""

from collections.abc import Iterable

if __package__ == "systems":
    from event_flags import FIORA_AWAKENED, PERMANENT_EVENT_FLAGS
    from member import FIORA_CHARACTER_KEY, Member
else:
    from ..event_flags import FIORA_AWAKENED, PERMANENT_EVENT_FLAGS
    from ..member import FIORA_CHARACTER_KEY, Member


def set_event_flag(
    flag_id: str, event_flags: set[str], members: Iterable[Member],
) -> None:
    if flag_id == FIORA_AWAKENED:
        for member in members:
            if member.definition.key == FIORA_CHARACTER_KEY:
                member.awaken()
                break
    event_flags.add(flag_id)


def clear_event_flag(flag_id: str, event_flags: set[str]) -> bool:
    if flag_id in PERMANENT_EVENT_FLAGS:
        return False
    event_flags.discard(flag_id)
    return True
