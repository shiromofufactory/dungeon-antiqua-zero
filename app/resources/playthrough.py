"""Load the developer-authored menu and simple events for a playthrough."""

from __future__ import annotations

from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
import json
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from .playthrough_travel import PlaythroughTravel, parse_travel, read_map_point, validate_location_references
from .events import (
    EVENT_ID_PATTERN, LOCAL_ID_PATTERN, EventDefinition, _commands_are_valid,
    _condition_is_valid, _freeze, normalize_event_commands,
)


PLAYTHROUGH_PATH = Path(__file__).resolve().parents[1] / "debug" / "playthrough.json"
PLAYTHROUGH_NAME_MAX_LENGTH = 24


@dataclass(frozen=True)
class PlaythroughEntry:
    id: str
    type: str
    target_id: str
    condition: Mapping[str, object] | None = None
    teleport_enabled: bool = False
    location_id: str | None = None
    local_only: bool = False
    map_point: tuple[int, int] | None = None
    bgm_id: str | None = None


@dataclass(frozen=True)
class PlaythroughEvent:
    name: str
    definition: EventDefinition


@dataclass(frozen=True)
class PlaythroughCatalog:
    entries: tuple[PlaythroughEntry, ...]
    events: Mapping[str, PlaythroughEvent]
    travel: PlaythroughTravel | None = None

    def event(self, event_id: str) -> EventDefinition:
        return self.events[event_id].definition

    def validate_saved_location(self, location_id: str | None, dungeon_id: str | None) -> None:
        if self.travel is None:
            return
        if location_id not in self.travel.locations:
            raise ValueError(f"保存地点を確認してください: {location_id}")
        if dungeon_id is not None and not any(
            entry.type == "dungeon" and entry.location_id == location_id and entry.target_id == dungeon_id
            for entry in self.entries
        ):
            raise ValueError(f"保存地点とダンジョンが一致しません: {location_id}, {dungeon_id}")

    def field_entries(self, current, allowed):
        if self.travel is None:
            return tuple(entry for entry in self.entries if allowed(entry.condition))
        reachable = self.travel.roads[current] | {current}
        visible = []
        for entry in self.entries:
            place = entry.location_id
            if (place in reachable and (not entry.local_only or place == current)
                    and not self.travel.locations[place].arrival_only and allowed(entry.condition)):
                visible.append(entry)
        occupied = {entry.location_id for entry in visible}
        for key, location in self.travel.locations.items():
            if key in reachable and key != current and key not in occupied and location.pass_through:
                visible.append(PlaythroughEntry(key, "walk", key, location_id=key))
        return tuple(visible)


def read_playthrough_source(path: Path = PLAYTHROUGH_PATH) -> object:
    if not path.exists():
        return {"format_version": 1, "menu": [], "events": []}
    return normalize_playthrough_source(json.loads(path.read_text(encoding="utf-8")))


def _valid_name(name: object) -> bool:
    return (
        isinstance(name, str)
        and bool(name.strip())
        and len(name) <= PLAYTHROUGH_NAME_MAX_LENGTH
        and name.splitlines() == [name]
    )


def normalize_playthrough_source(document: object, *, expand_messages: bool = False) -> object:
    """Migrate legacy menu labels and omit obsolete event notes."""

    if (
        not isinstance(document, dict)
        or not isinstance(document.get("menu"), list)
        or not isinstance(document.get("events"), list)
    ):
        return document

    legacy_names = {}
    menu = []
    for entry in document["menu"]:
        if isinstance(entry, dict) and "name" in entry:
            target_id, name = entry.get("target_id"), entry["name"]
            if entry.get("type") == "simple_event" and isinstance(target_id, str) and _valid_name(name):
                legacy_names.setdefault(target_id, name)
            entry = {key: value for key, value in entry.items() if key != "name"}
        menu.append(entry)

    events = []
    for event in document["events"]:
        if isinstance(event, dict):
            event = {key: value for key, value in event.items() if key != "note"}
            if "commands" in event:
                event["commands"] = normalize_event_commands(
                    event["commands"], expand_messages=expand_messages
                )
            if "name" not in event and isinstance(event.get("id"), str):
                event_id = event["id"]
                event["name"] = legacy_names.get(event_id, event_id[:PLAYTHROUGH_NAME_MAX_LENGTH])
        events.append(event)
    normalized = {**document, "menu": menu, "events": events}
    if normalized.get("format_version") == 2:
        normalized.pop("start_location_id", None)
    return normalized


def _custom_facilities(commands):
    for command in commands:
        if command["command"] == "branch":
            yield from _custom_facilities(command["then"])
            yield from _custom_facilities(command["else"])
        elif command["command"] == "choose_facility":
            for facility in command["facilities"]:
                if facility["command"] == "custom_facility":
                    yield facility


def _validate_facility_events(events: Mapping[str, PlaythroughEvent]) -> None:
    references = TopologicalSorter()
    for event_id, event in events.items():
        for facility in _custom_facilities(event.definition.commands):
            if not _valid_name(facility["name"]):
                raise ValueError(f"{event_id}: 施設名は{PLAYTHROUGH_NAME_MAX_LENGTH}文字以内の1行で指定してください。")
            target = facility["event_id"]
            if target not in events:
                raise ValueError(f"{event_id}「{facility['name']}」: 未登録の簡易イベントです: {target}")
            references.add(event_id, target)
    try:
        references.prepare()
    except CycleError as error:
        raise ValueError(f"施設の起動イベントが循環しています: {' → '.join(error.args[1])}") from error


def parse_playthrough(document: object, *, bgm_ids: set[str] | None = None) -> PlaythroughCatalog:
    document = normalize_playthrough_source(document, expand_messages=True)
    graph = isinstance(document, dict) and document.get("format_version") == 2
    fields = {"format_version", "menu", "events"}
    if graph:
        fields.update(("locations", "connections", "passages"))
    if (
        not isinstance(document, dict)
        or set(document) != fields
        or type(document["format_version"]) is not int
        or document["format_version"] not in (1, 2)
        or not isinstance(document["menu"], list)
        or not isinstance(document["events"], list)
    ):
        raise ValueError("通しテストデータの形式と必須項目を確認してください。")

    events = {}
    for index, event in enumerate(document["events"]):
        path = f"events[{index}]"
        if not isinstance(event, dict) or set(event) != {"id", "name", "commands"}:
            raise ValueError(f"{path}: id・name・commandsを指定してください。")
        event_id = event["id"]
        if (
            not isinstance(event_id, str)
            or EVENT_ID_PATTERN.fullmatch(event_id) is None
            or event_id in events
        ):
            raise ValueError(f"{path}: 重複しない完全IDを指定してください。")
        if not _valid_name(event["name"]):
            raise ValueError(f"{path}.name: {PLAYTHROUGH_NAME_MAX_LENGTH}文字以内の1行で指定してください。")
        if not _commands_are_valid(event["commands"], simple=True):
            raise ValueError(f"{path}.commands: 簡易イベントのコマンドを確認してください。")
        events[event_id] = PlaythroughEvent(
            event["name"], EventDefinition(event_id, _freeze(event["commands"]), simple=True)
        )
    _validate_facility_events(events)

    entries = []
    entry_ids = set()
    required = {"id", "type", "target_id"}
    if graph:
        required.add("location_id")
    optional = {"condition", "teleport_enabled", "bgm_id"}
    if graph:
        optional.update(("local_only", "map_point"))
    for index, entry in enumerate(document["menu"]):
        path = f"menu[{index}]"
        if (
            not isinstance(entry, dict)
            or not required <= set(entry)
            or set(entry) - required - optional
        ):
            raise ValueError(f"{path}: id・type・target_idを指定してください。")
        entry_id, kind, target = (entry[key] for key in ("id", "type", "target_id"))
        if (
            not isinstance(entry_id, str)
            or LOCAL_ID_PATTERN.fullmatch(entry_id) is None
            or entry_id in entry_ids
        ):
            raise ValueError(f"{path}.id: 重複しない英小文字のIDを指定してください。")
        if not isinstance(target, str) or not (
            kind == "simple_event" and target in events
            or kind == "dungeon" and LOCAL_ID_PATTERN.fullmatch(target) is not None
        ):
            raise ValueError(f"{path}.target_id: 登録済みの簡易イベントか簡易ダンジョンを指定してください。")
        condition = entry.get("condition")
        if "condition" in entry and not _condition_is_valid(condition, simple=graph):
            raise ValueError(f"{path}.condition: 選択条件を確認してください。")
        teleport_enabled = entry.get("teleport_enabled", False)
        if "teleport_enabled" in entry and (
            kind != "simple_event" or type(teleport_enabled) is not bool
        ):
            raise ValueError(f"{path}.teleport_enabled: 簡易イベントに真偽値を指定してください。")
        bgm_id = entry.get("bgm_id")
        if "bgm_id" in entry:
            if kind != "simple_event" or not isinstance(bgm_id, str) or not bgm_id.strip():
                raise ValueError(f"{path}.bgm_id: 簡易イベントにBGM IDを指定してください。")
            if bgm_ids is not None and bgm_id not in bgm_ids:
                raise ValueError(f"{path}.bgm_id: 存在しないBGM IDです: {bgm_id}")
        if graph and (not isinstance(entry["location_id"], str) or type(entry.get("local_only", False)) is not bool):
            raise ValueError(f"{path}: 所属地点と現在地限定の設定を確認してください。")
        entries.append(PlaythroughEntry(entry_id, kind, target, _freeze(condition), teleport_enabled,
                                        entry.get("location_id"), entry.get("local_only", False), read_map_point(entry),
                                        bgm_id=bgm_id))
        entry_ids.add(entry_id)
    travel = parse_travel(document, entries) if graph else None
    known_locations = travel.locations if travel else {}
    for key in ("menu", "events"):
        validate_location_references(document.get(key), known_locations)
    return PlaythroughCatalog(tuple(entries), MappingProxyType(events), travel)


def validate_menu_dungeons(catalog: PlaythroughCatalog, dungeon_ids: set[str]) -> None:
    for entry in catalog.entries:
        if entry.type == "dungeon" and entry.target_id not in dungeon_ids:
            raise ValueError(f"{entry.id}: 未登録の簡易ダンジョンです: {entry.target_id}")
