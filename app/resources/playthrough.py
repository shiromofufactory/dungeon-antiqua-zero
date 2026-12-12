"""Load the developer-authored menu and simple events for a playthrough."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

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


@dataclass(frozen=True)
class PlaythroughEvent:
    name: str
    definition: EventDefinition


@dataclass(frozen=True)
class PlaythroughCatalog:
    entries: tuple[PlaythroughEntry, ...]
    events: Mapping[str, PlaythroughEvent]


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


def normalize_playthrough_source(document: object) -> object:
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
                event["commands"] = normalize_event_commands(event["commands"])
            if "name" not in event and isinstance(event.get("id"), str):
                event_id = event["id"]
                event["name"] = legacy_names.get(event_id, event_id[:PLAYTHROUGH_NAME_MAX_LENGTH])
        events.append(event)
    return {**document, "menu": menu, "events": events}


def parse_playthrough(document: object) -> PlaythroughCatalog:
    document = normalize_playthrough_source(document)
    if (
        not isinstance(document, dict)
        or set(document) != {"format_version", "menu", "events"}
        or type(document["format_version"]) is not int
        or document["format_version"] != 1
        or not isinstance(document["menu"], list)
        or not isinstance(document["events"], list)
    ):
        raise ValueError("通しテストデータはversion 1のmenu・events配列で指定してください。")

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

    entries = []
    entry_ids = set()
    required = {"id", "type", "target_id"}
    for index, entry in enumerate(document["menu"]):
        path = f"menu[{index}]"
        if (
            not isinstance(entry, dict)
            or not required <= set(entry)
            or set(entry) - required - {"condition", "teleport_enabled"}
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
        if "condition" in entry and not _condition_is_valid(condition):
            raise ValueError(f"{path}.condition: 選択条件を確認してください。")
        teleport_enabled = entry.get("teleport_enabled", False)
        if "teleport_enabled" in entry and (
            kind != "simple_event" or type(teleport_enabled) is not bool
        ):
            raise ValueError(f"{path}.teleport_enabled: 簡易イベントに真偽値を指定してください。")
        entries.append(PlaythroughEntry(entry_id, kind, target, _freeze(condition), teleport_enabled))
        entry_ids.add(entry_id)
    return PlaythroughCatalog(tuple(entries), MappingProxyType(events))


def validate_menu_dungeons(catalog: PlaythroughCatalog, dungeon_ids: set[str]) -> None:
    for entry in catalog.entries:
        if entry.type == "dungeon" and entry.target_id not in dungeon_ids:
            raise ValueError(f"{entry.id}: 未登録の簡易ダンジョンです: {entry.target_id}")
