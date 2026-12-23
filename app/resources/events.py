"""Load the generated event catalog used by the runtime."""

from __future__ import annotations

from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
import json
from pathlib import Path
import re
from types import MappingProxyType
from typing import Mapping

if __package__ == "resources":
    from event_flags import PERMANENT_EVENT_FLAGS
    from item import EquipmentSlot
    from skill import EVENT_SKILL_CHARACTER_KEYS
    from state import LaunchMode, valid_party_member_limit, valid_sub_pc_limit_delta
else:
    from ..event_flags import PERMANENT_EVENT_FLAGS
    from ..item import EquipmentSlot
    from ..skill import EVENT_SKILL_CHARACTER_KEYS
    from ..state import LaunchMode, valid_party_member_limit, valid_sub_pc_limit_delta


EVENT_FORMAT_VERSION = 1
RECOVERY_MESSAGE_ID = "common.message_1"
EVENT_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")
FLAG_ID_PATTERN = re.compile(
    r"^[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*$"
)
MESSAGE_ID_PATTERN = re.compile(
    r"^[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+$"
)
LOCAL_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")
MOVEMENT_DIRECTIONS = frozenset(("up", "right", "down", "left"))
FLASH_COLORS = frozenset(("white",))
FIELD_MOVEMENT_COMMANDS = ("move_party", "move_actor", "face_party", "face_actor")
SIMPLE_EVENT_EXCLUDED_COMMANDS = (*FIELD_MOVEMENT_COMMANDS, "flash_screen", "change_brightness", "shake_screen", "wait")
FACILITY_COMMAND_TYPES = (
    "recover_party", "open_blacksmith", "open_shop", "open_trial_party", "open_magic_circle", "custom_facility",
)


class EventResourceError(RuntimeError):
    """Raised when generated event data is malformed or unavailable."""


def _freeze(value: object) -> object:
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    return value


def iter_event_commands(commands):
    """Visit both sides of branches, including in incomplete editor documents."""
    if not isinstance(commands, (list, tuple)):
        return
    for command in commands:
        if not isinstance(command, Mapping):
            continue
        yield command
        if command.get("command") == "branch":
            yield from iter_event_commands(command.get("then"))
            yield from iter_event_commands(command.get("else"))


def validate_event_cycles(references: Mapping[str, list[str]]) -> None:
    try:
        TopologicalSorter(references).prepare()
    except CycleError as error:
        cycle = " → ".join(reversed(error.args[1]))
        raise ValueError(f"イベントの参照が循環しています: {cycle}") from error


def normalize_event_commands(commands: object, *, depth: int = 0, expand_messages: bool = False) -> object:
    """Normalize legacy commands and optionally expand dialogue for EventRunner."""

    if not isinstance(commands, list) or depth > 16:
        return commands
    normalized = []
    for command in commands:
        if isinstance(command, dict):
            if (
                expand_messages and command.get("command") == "message"
                and set(command) == {"command", "message_ids"}
                and isinstance(command["message_ids"], list) and command["message_ids"]
            ):
                normalized.extend(
                    {"command": "message", **entry}
                    if isinstance(entry, dict) and set(entry) == {"message_id", "if_member"}
                    else {"command": "message", "message_id": entry}
                    for entry in command["message_ids"]
                )
                continue
            if command.get("command") == "add_skill" and "skill_key" in command:
                command = {key: value for key, value in command.items() if key != "skill_key"}
            elif command.get("command") == "branch":
                command = dict(command)
                for key in ("then", "else"):
                    if key in command:
                        command[key] = normalize_event_commands(
                            command[key], depth=depth + 1, expand_messages=expand_messages
                        )
        normalized.append(command)
    return normalized


def _positive_integer(value: object, *, maximum: int | None = None) -> bool:
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and value > 0
        and (maximum is None or value <= maximum)
    )


def _condition_is_valid(value: object, *, depth: int = 0, simple: bool = False) -> bool:
    if depth > 16:
        return False
    if not isinstance(value, dict) or not isinstance(value.get("type"), str):
        return False
    condition_type = value["type"]
    if simple and condition_type == "playthrough_location":
        return (set(value) == {"type", "location_id"} and isinstance(value["location_id"], str)
                and LOCAL_ID_PATTERN.fullmatch(value["location_id"]) is not None)
    if condition_type == "launch_mode":
        return (
            set(value) == {"type", "mode"}
            and isinstance(value.get("mode"), str)
            and value["mode"] in tuple(mode.value for mode in LaunchMode)
        )
    if condition_type == "any_member_dead":
        return set(value) == {"type"}
    if condition_type == "any_member_spell_level_9":
        # Spell imports Member, whose text catalog loads the resources package.
        if __package__ == "resources":
            from spell import SPELL_PROFICIENCY_BY_TYPE
        else:
            from ..spell import SPELL_PROFICIENCY_BY_TYPE
        return (
            set(value) == {"type", "spell_type"}
            and isinstance(value.get("spell_type"), str)
            and value["spell_type"] in SPELL_PROFICIENCY_BY_TYPE
        )
    if condition_type in ("flag_set", "flag_not_set"):
        return set(value) == {"type", "flag_id"} and isinstance(
            value.get("flag_id"), str
        ) and FLAG_ID_PATTERN.fullmatch(value["flag_id"]) is not None
    if condition_type == "member_in_party":
        return set(value) == {"type", "character_key"} and isinstance(
            value.get("character_key"), str
        ) and bool(value["character_key"])
    if condition_type == "party_size_below":
        return set(value) == {"type", "count"} and _positive_integer(value.get("count"))
    if condition_type == "item_at_least":
        return (
            set(value) == {"type", "item_key", "quantity"}
            and isinstance(value.get("item_key"), str)
            and bool(value["item_key"])
            and _positive_integer(value.get("quantity"))
        )
    if condition_type in ("all", "any"):
        children = value.get("conditions")
        return (
            set(value) == {"type", "conditions"}
            and isinstance(children, list)
            and bool(children)
            and all(_condition_is_valid(child, depth=depth + 1, simple=simple) for child in children)
        )
    if condition_type == "not":
        return set(value) == {"type", "condition"} and _condition_is_valid(
            value.get("condition"), depth=depth + 1, simple=simple
        )
    return False


def _facility_is_valid(facility: object) -> bool:
    if not isinstance(facility, dict) or facility.get("command") not in FACILITY_COMMAND_TYPES:
        return False
    fields = {"command"}
    if facility["command"] == "open_shop":
        fields.add("shop_key")
        if not isinstance(facility.get("shop_key"), str) or not facility["shop_key"]:
            return False
    elif facility["command"] == "custom_facility":
        fields.update(("name", "event_id"))
        if not isinstance(facility.get("name"), str) or not isinstance(facility.get("event_id"), str):
            return False
    if "condition" in facility:
        fields.add("condition")
        if not _condition_is_valid(facility["condition"], simple=True):
            return False
    return set(facility) == fields


def _commands_are_valid(value: object, *, depth: int = 0, simple: bool = False) -> bool:
    if not isinstance(value, list) or depth > 16:
        return False
    for command in value:
        if not isinstance(command, dict):
            return False
        command_type = command.get("command")
        if simple and command_type in SIMPLE_EVENT_EXCLUDED_COMMANDS:
            return False
        if command_type in ("set_flag", "clear_flag"):
            flag_id = command.get("flag_id")
            if (
                set(command) != {"command", "flag_id"}
                or not isinstance(flag_id, str)
                or FLAG_ID_PATTERN.fullmatch(flag_id) is None
                or (command_type == "clear_flag" and flag_id in PERMANENT_EVENT_FLAGS)
            ):
                return False
        elif command_type in (
            "join_party", "leave_party", "set_party_departure_lock", "remove_character_equipment",
        ):
            fields = {"command", "character_key"}
            if command_type == "set_party_departure_lock":
                fields.add("locked")
                if not isinstance(command.get("locked"), bool):
                    return False
            elif command_type in ("join_party", "leave_party") and "optional" in command:
                fields.add("optional")
            if command_type == "leave_party" and "hide_leave_message" in command:
                fields.add("hide_leave_message")
                if not isinstance(command["hide_leave_message"], bool):
                    return False
            if command_type == "join_party" and "hide_join_message" in command:
                fields.add("hide_join_message")
                if not isinstance(command["hide_join_message"], bool):
                    return False
            if command_type == "join_party" and not simple and "limit_message_id" in command:
                fields.add("limit_message_id")
                message_id = command["limit_message_id"]
                if not isinstance(message_id, str) or MESSAGE_ID_PATTERN.fullmatch(message_id) is None:
                    return False
            if (
                set(command) != fields
                or not isinstance(command.get("character_key"), str)
                or not command["character_key"]
                or ("optional" in fields and not isinstance(command["optional"], bool))
            ):
                return False
        elif command_type == "set_hideout_eligibility":
            if (
                set(command) != {"command", "character_key", "eligible"}
                or not isinstance(command["character_key"], str)
                or not command["character_key"]
                or not isinstance(command["eligible"], bool)
            ):
                return False
        elif command_type == "add_skill":
            if (
                set(command) != {"command", "character_key"}
                or command["character_key"] not in EVENT_SKILL_CHARACTER_KEYS
            ):
                return False
        elif command_type == "replace_npc_equipment":
            if (
                set(command) != {"command", "character_key", "slot", "item_key"}
                or not isinstance(command["character_key"], str)
                or not command["character_key"]
                or not isinstance(command["item_key"], str)
                or not command["item_key"]
                or not isinstance(command["slot"], str)
                or command["slot"] not in {slot.value for slot in EquipmentSlot}
            ):
                return False
        elif command_type in ("give_item", "take_item"):
            fields = {"command", "item_key", "quantity"}
            if command_type == "give_item" and "show_message" in command:
                fields.add("show_message")
            if (
                set(command) != fields
                or not isinstance(command.get("item_key"), str)
                or not command["item_key"]
                or not _positive_integer(command.get("quantity"))
                or ("show_message" in fields and not isinstance(command["show_message"], bool))
            ):
                return False
        elif command_type == "branch":
            if (
                set(command) != {"command", "condition", "then", "else"}
                or not _condition_is_valid(command.get("condition"), simple=simple)
                or not _commands_are_valid(command.get("then"), depth=depth + 1, simple=simple)
                or not _commands_are_valid(command.get("else"), depth=depth + 1, simple=simple)
            ):
                return False
        elif command_type == "switch_event":
            if (
                set(command) != {"command", "event_id"}
                or not isinstance(command.get("event_id"), str)
                or EVENT_ID_PATTERN.fullmatch(command["event_id"]) is None
            ):
                return False
        elif command_type == "recover_party":
            if set(command) - {"command", "show_message"} or not isinstance(command.get("show_message", False), bool):
                return False
        elif command_type in (
            "end_event", "stop_bgm", "reset_game", "recover_party_without_revive",
            "open_trial_party", "open_elven_arcanum_merchant",
        ):
            if set(command) != {"command"}:
                return False
        elif command_type == "leave_all_sub_pcs":
            if set(command) - {"command", "hide_leave_message"} or not isinstance(command.get("hide_leave_message", False), bool):
                return False
        elif command_type == "message":
            fields = set(command) - {"if_member"}
            if "if_member" in command and (
                not isinstance(command["if_member"], str) or not command["if_member"].strip()
            ):
                return False
            if simple and "message_id" not in command:
                if fields != {"command", "text_ja"} or not simple_message_is_valid(command["text_ja"]):
                    return False
                continue
            if fields != {"command", "message_id"}:
                return False
            if (
                not isinstance(command.get("message_id"), str)
                or MESSAGE_ID_PATTERN.fullmatch(command["message_id"]) is None
            ):
                return False
        elif simple and command_type == "set_monster_level":
            if set(command) != {"command", "level"} or not valid_monster_level(command.get("level")):
                return False
        elif simple and command_type == "open_blacksmith":
            if set(command) != {"command"}:
                return False
        elif simple and command_type == "choose_facility":
            facilities = command.get("facilities")
            if (
                set(command) != {"command", "facilities"}
                or not isinstance(facilities, list)
                or not facilities
                or not all(_facility_is_valid(facility) for facility in facilities)
            ):
                return False
        elif command_type == "set_sub_pc_limit":
            if set(command) != {"command", "delta"} or not valid_sub_pc_limit_delta(command.get("delta")):
                return False
        elif command_type == "set_party_member_limit":
            if set(command) != {"command", "limit"} or not valid_party_member_limit(command.get("limit")):
                return False
        elif command_type in ("play_se", "change_bgm"):
            key = "se_id" if command_type == "play_se" else "bgm_id"
            if set(command) != {"command", key} or not isinstance(
                command.get(key), str
            ) or not command[key]:
                return False
        elif command_type == "flash_screen":
            color = command.get("color")
            if (
                set(command) != {"command", "color"}
                or not isinstance(color, str)
                or color not in FLASH_COLORS
            ):
                return False
        elif command_type == "change_brightness":
            percent = command.get("percent")
            if (
                set(command) != {"command", "percent"}
                or type(percent) is not int
                or percent not in (0, 25, 50, 75, 100)
            ):
                return False
        elif command_type in ("wait", "shake_screen"):
            frames = command.get("frames")
            if (
                set(command) != {"command", "frames"}
                or not _positive_integer(frames)
                or frames % 6 != 0
            ):
                return False
        elif command_type == "open_shop":
            if set(command) != {"command", "shop_key"} or not isinstance(
                command.get("shop_key"), str
            ) or not command["shop_key"]:
                return False
        elif command_type == "start_battle":
            if (
                set(command) != {"command", "battle_id"}
                or not isinstance(command.get("battle_id"), str)
                or LOCAL_ID_PATTERN.fullmatch(command["battle_id"]) is None
            ):
                return False
        elif command_type == "force_field_move":
            if simple:
                if set(command) != {"command"} and not (
                    set(command) == {"command", "location_id"} and isinstance(command["location_id"], str)
                    and LOCAL_ID_PATTERN.fullmatch(command["location_id"])
                ):
                    return False
            elif set(command) != {"command", "map_id", "arrival_id"} or not all(
                isinstance(command[key], str) and LOCAL_ID_PATTERN.fullmatch(command[key])
                for key in ("map_id", "arrival_id")
            ):
                return False
        elif command_type in ("move_party", "move_actor", "face_party", "face_actor"):
            fields = {"command", "direction"}
            if command_type in ("move_party", "move_actor"):
                fields.add("steps")
            if command_type in ("move_actor", "face_actor"):
                fields.add("actor_id")
            if (
                set(command) != fields
                or command.get("direction") not in MOVEMENT_DIRECTIONS
                or ("steps" in fields and not _positive_integer(command.get("steps"), maximum=255))
            ):
                return False
            if command_type in ("move_actor", "face_actor") and (
                not isinstance(command.get("actor_id"), str)
                or LOCAL_ID_PATTERN.fullmatch(command["actor_id"]) is None
            ):
                return False
        else:
            return False
    return True


def simple_message_is_valid(value: object) -> bool:
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(line, str) and "\n" not in line and "\r" not in line for line in value)
        and any(line.strip() for line in value)
    )


def valid_monster_level(value: object) -> bool:
    return type(value) is int and 2 <= value <= 9


@dataclass(frozen=True)
class EventDefinition:
    id: str
    commands: tuple[Mapping[str, object], ...]
    simple: bool = False


@dataclass(frozen=True)
class MissionDefinition:
    id: str
    message_id: str
    condition: Mapping[str, object] | None = None


class EventCatalog:
    """Own immutable, fully qualified event definitions."""

    def __init__(
        self,
        events: Mapping[str, EventDefinition] | None = None,
        *,
        flag_ids: frozenset[str] = frozenset(),
        missions: tuple[MissionDefinition, ...] = (),
        battle_start_events: Mapping[str, str] | None = None,
        battles: Mapping[str, tuple[str, ...]] | None = None,
        battle_defeat_events: Mapping[str, str] | None = None,
        knockout_battles: tuple[str, ...] = (),
        immediate_battle_starts: tuple[str, ...] = (),
    ) -> None:
        normalized = {} if events is None else dict(events)
        if not all(
            isinstance(key, str)
            and isinstance(value, EventDefinition)
            and value.id == key
            for key, value in normalized.items()
        ):
            raise TypeError("events must map IDs to matching EventDefinition values")
        if not isinstance(flag_ids, frozenset) or not all(
            isinstance(flag_id, str) and FLAG_ID_PATTERN.fullmatch(flag_id)
            for flag_id in flag_ids
        ):
            raise TypeError("flag_ids must be fully qualified event IDs")
        if not isinstance(missions, tuple) or not all(
            isinstance(mission, MissionDefinition) for mission in missions
        ):
            raise TypeError("missions must contain MissionDefinition values")
        self._missions = missions
        self._events = MappingProxyType(normalized)
        self._flag_ids = flag_ids
        triggers = {} if battle_start_events is None else dict(battle_start_events)
        if not all(
            isinstance(battle_id, str)
            and LOCAL_ID_PATTERN.fullmatch(battle_id) is not None
            and event_id in normalized
            for battle_id, event_id in triggers.items()
        ):
            raise TypeError("battle start events must reference known events")
        self._battle_start_events = MappingProxyType(triggers)
        if not all(
            isinstance(key, str) and key in triggers for key in immediate_battle_starts
        ) or len(set(immediate_battle_starts)) != len(immediate_battle_starts):
            raise EventResourceError("戦闘開始直後のイベント指定が不正です。")
        self._immediate_battle_starts = frozenset(immediate_battle_starts)
        definitions = {} if battles is None else dict(battles)
        if not all(isinstance(key, str) and LOCAL_ID_PATTERN.fullmatch(key)
                   and isinstance(lineup, tuple) and 1 <= len(lineup) <= 5
                   and all(isinstance(monster, str) and monster for monster in lineup)
                   for key, lineup in definitions.items()):
            raise EventResourceError("イベントバトルの登録が不正です。")
        self._battles = MappingProxyType(definitions)
        if not all(
            isinstance(battle_id, str)
            and battle_id in definitions
            and len(definitions[battle_id]) == 5
            for battle_id in knockout_battles
        ) or len(set(knockout_battles)) != len(knockout_battles):
            raise EventResourceError("勝ち抜き戦の登録が不正です。")
        self._knockout_battles = frozenset(knockout_battles)
        defeat_triggers = {} if battle_defeat_events is None else dict(battle_defeat_events)
        if not all(
            battle_id in definitions
            and isinstance(event_id, str)
            and event_id in normalized
            and event_id not in triggers.values()
            for battle_id, event_id in defeat_triggers.items()
        ):
            raise EventResourceError("バトル全滅時イベントの定義が不正です。")
        self._battle_defeat_events = MappingProxyType(defeat_triggers)

    @property
    def battle_ids(self) -> tuple[str, ...]:
        return tuple(self._battles)

    def battle_monster_keys(self, battle_id: str) -> tuple[str, ...]:
        try:
            return self._battles[battle_id]
        except KeyError as error:
            raise EventResourceError(f"未登録のイベントバトルです: {battle_id}") from error

    def is_knockout_battle(self, battle_id: str) -> bool:
        return battle_id in self._knockout_battles

    @property
    def missions(self) -> tuple[MissionDefinition, ...]:
        return self._missions

    @property
    def ids(self) -> tuple[str, ...]:
        return tuple(self._events)

    @property
    def flag_ids(self) -> frozenset[str]:
        return self._flag_ids

    def is_immediate_battle_start(self, battle_id: str) -> bool:
        return battle_id in self._immediate_battle_starts

    def battle_start_event(self, battle_id: str) -> str | None:
        return self._battle_start_events.get(battle_id)

    def battle_defeat_event(self, battle_id: str) -> str | None:
        return self._battle_defeat_events.get(battle_id)

    def event(self, event_id: str) -> EventDefinition:
        if not isinstance(event_id, str) or EVENT_ID_PATTERN.fullmatch(event_id) is None:
            raise ValueError("event ID must be namespace.local_id")
        try:
            return self._events[event_id]
        except KeyError as error:
            raise KeyError(f"unknown event: {event_id}") from error

    @classmethod
    def from_json(cls, path: Path | None = None) -> EventCatalog:
        if path is None:
            path = Path(__file__).resolve().parents[1] / "events" / "events.json"
        if not isinstance(path, Path):
            raise TypeError("event catalog path must be a pathlib.Path")
        if not path.is_file():
            return cls()
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise EventResourceError(f"イベントJSONを読み込めません: {path}: {error}") from error
        return cls.from_document(document)

    @classmethod
    def from_document(cls, document: object) -> EventCatalog:
        if not isinstance(document, dict):
            raise EventResourceError("イベントJSONのルートが不正です。")
        if set(document) - {"missions", "battle_start_events", "immediate_battle_starts", "battles", "battle_defeat_events", "knockout_battles"} != {"format_version", "source_sha256", "flags", "events"}:
            raise EventResourceError("イベントJSONのルート属性が不正です。")
        if document.get("format_version") != EVENT_FORMAT_VERSION:
            raise EventResourceError("イベントJSONのformat_versionが不正です。")
        source_hash = document.get("source_sha256")
        if (
            not isinstance(source_hash, str)
            or re.fullmatch(r"[0-9a-f]{64}", source_hash) is None
        ):
            raise EventResourceError("イベントJSONのsource_sha256が不正です。")
        flag_values = document.get("flags")
        if not isinstance(flag_values, list) or not all(
            isinstance(value, str) and FLAG_ID_PATTERN.fullmatch(value)
            for value in flag_values
        ) or len(flag_values) != len(set(flag_values)):
            raise EventResourceError("イベントJSONのflagsが不正です。")
        event_values = document.get("events")
        if not isinstance(event_values, dict):
            raise EventResourceError("イベントJSONのeventsが不正です。")
        loaded: dict[str, EventDefinition] = {}
        for event_id, event in event_values.items():
            if not isinstance(event_id, str) or EVENT_ID_PATTERN.fullmatch(event_id) is None:
                raise EventResourceError(f"イベントIDが不正です: {event_id}")
            if not isinstance(event, dict) or set(event) != {"commands"}:
                raise EventResourceError(f"イベント定義が不正です: {event_id}")
            commands = normalize_event_commands(event.get("commands"))
            if not _commands_are_valid(commands):
                raise EventResourceError(f"イベントcommandsが不正です: {event_id}")
            frozen = _freeze(commands)
            if not isinstance(frozen, tuple):
                raise AssertionError("event commands must freeze to a tuple")
            loaded[event_id] = EventDefinition(event_id, frozen)
        mission_values = document.get("missions", [])
        if not isinstance(mission_values, list):
            raise EventResourceError("ミッション一覧が不正です。")
        missions: list[MissionDefinition] = []
        seen: set[str] = set()
        for mission in mission_values:
            if not isinstance(mission, dict) or set(mission) - {"condition"} != {"id", "message_id"}:
                raise EventResourceError("ミッション定義が不正です。")
            mission_id = mission.get("id")
            message_id = mission.get("message_id")
            if (
                not isinstance(mission_id, str)
                or not LOCAL_ID_PATTERN.fullmatch(mission_id)
                or mission_id in seen
            ):
                raise EventResourceError("ミッションIDが不正です。")
            if not isinstance(message_id, str) or not MESSAGE_ID_PATTERN.fullmatch(message_id):
                raise EventResourceError("ミッションメッセージIDが不正です。")
            if "condition" in mission and not _condition_is_valid(mission["condition"]):
                raise EventResourceError("ミッション条件が不正です。")
            seen.add(mission_id)
            missions.append(MissionDefinition(
                mission_id, message_id, _freeze(mission.get("condition"))
            ))
        battle_start_events = document.get("battle_start_events", {})
        if not isinstance(battle_start_events, dict) or not all(
            isinstance(battle_id, str)
            and LOCAL_ID_PATTERN.fullmatch(battle_id) is not None
            and isinstance(event_id, str)
            and event_id in loaded
            for battle_id, event_id in battle_start_events.items()
        ):
            raise EventResourceError("バトル開始イベントの定義が不正です。")
        immediate_battle_starts = document.get("immediate_battle_starts", [])
        if not isinstance(immediate_battle_starts, list):
            raise EventResourceError("戦闘開始直後のイベント指定が不正です。")
        battles = document.get("battles", {})
        if not isinstance(battles, dict) or not all(isinstance(lineup, list) for lineup in battles.values()):
            raise EventResourceError("イベントバトルの登録が不正です。")
        battle_defeat_events = document.get("battle_defeat_events", {})
        if not isinstance(battle_defeat_events, dict):
            raise EventResourceError("バトル全滅時イベントの定義が不正です。")
        knockout_battles = document.get("knockout_battles", [])
        if not isinstance(knockout_battles, list):
            raise EventResourceError("勝ち抜き戦の登録が不正です。")
        catalog = cls(loaded, flag_ids=frozenset(flag_values), missions=tuple(missions),
                      battle_start_events=battle_start_events,
                      immediate_battle_starts=tuple(immediate_battle_starts),
                      battles={key: tuple(lineup) for key, lineup in battles.items()},
                      battle_defeat_events=battle_defeat_events,
                      knockout_battles=tuple(knockout_battles))
        references = {event_id: [] for event_id in loaded}
        for event in loaded.values():
            for command in iter_event_commands(event.commands):
                if command["command"] == "start_battle":
                    catalog.battle_monster_keys(command["battle_id"])
                elif command["command"] == "switch_event":
                    target = command["event_id"]
                    if target not in loaded:
                        raise EventResourceError(f"{event.id}: 未登録のイベントです: {target}")
                    references[event.id].append(target)
        try:
            validate_event_cycles(references)
        except ValueError as error:
            raise EventResourceError(str(error)) from error
        for battle_id in battle_start_events:
            catalog.battle_monster_keys(battle_id)
        return catalog


__all__ = [
    "EVENT_FORMAT_VERSION",
    "EventCatalog",
    "EventDefinition",
    "EventResourceError",
    "MissionDefinition",
]
