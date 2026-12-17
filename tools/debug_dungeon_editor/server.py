"""Read, validate and atomically save the developer-owned dungeon catalog."""

import json
from pathlib import Path
from threading import Lock

from PIL import Image

from app.debug_dungeon import DEFAULT_BACKGROUND_ID, parse_dungeons
from app.resources.playthrough import parse_playthrough, read_playthrough_source, validate_menu_dungeons
from scripts.event_pipeline import load_event_battles, event_battle_ids
from scripts.event_pipeline.events import save_event_source
from scripts.event_pipeline.flags import event_flags_path
from tools.event_editor.server import VALIDATION_FAILURES, read_authoring_json


class DebugDungeonEditorApplication:
    def __init__(self, content_root: Path, app_root: Path, *, token: str, rebuild_events=None):
        self.content_root = content_root
        self.app_root = app_root
        self.source_path = app_root / "debug" / "dungeons.json"
        self.token = token
        self.rebuild_events = rebuild_events
        self.lock = Lock()

    def catalogs(self):
        result = {}
        for name in ("items", "monsters"):
            records = json.loads((self.content_root / "data" / f"{name}.json").read_text(encoding="utf-8"))
            result[name] = [{"key": record["name_en"], "name": record.get("name_ja") or record["name_en"]}
                            for record in records]
        result["bgm_ids"] = sorted(path.stem for path in (self.app_root / "audio").glob("*.ogg"))
        result["default_background_id"] = DEFAULT_BACKGROUND_ID
        result["background_ids"] = []
        for path in sorted((self.content_root / "images" / "background").glob("playthrough_*.png")):
            with Image.open(path) as image:
                if image.size == (256, 240):
                    result["background_ids"].append(f"background/{path.stem}")
        result["battles"] = load_event_battles(self.content_root)
        result["battle_ids"] = sorted(event_battle_ids(result["battles"]))
        flags = read_authoring_json(event_flags_path(self.content_root), [])
        result["flags"] = [
            flag for flag in flags if isinstance(flag, dict) and isinstance(flag.get("flag_id"), str)
        ] if isinstance(flags, list) else []
        source = read_playthrough_source(self.source_path.with_name("playthrough.json"))
        events = source.get("events") if isinstance(source, dict) else None
        result["simple_events"] = [
            {"id": event["id"], "name": event.get("name") or event["id"]}
            for event in (events if isinstance(events, list) else [])
            if isinstance(event, dict) and isinstance(event.get("id"), str)
        ]
        return result

    def validate(self, data):
        try:
            catalogs = self.catalogs()
            dungeons = parse_dungeons(
                data, item_keys={item["key"] for item in catalogs["items"]},
                monster_keys={monster["key"] for monster in catalogs["monsters"]},
                battle_ids=catalogs["battle_ids"],
                flag_ids={flag["flag_id"] for flag in catalogs["flags"]},
                bgm_ids=catalogs["bgm_ids"],
                background_ids=catalogs["background_ids"],
                simple_event_ids={event["id"] for event in catalogs["simple_events"]},
            )
            playthrough = parse_playthrough(read_playthrough_source(self.source_path.with_name("playthrough.json")))
            validate_menu_dungeons(playthrough, {dungeon.id for dungeon in dungeons})
        except VALIDATION_FAILURES as error:
            return [{"severity": "error", "message": str(error)}]
        return []

    def document_payload(self):
        data = (json.loads(self.source_path.read_text(encoding="utf-8")) if self.source_path.exists()
                else {"format_version": 1, "dungeons": []})
        return {"data": data, "catalogs": self.catalogs(), "diagnostics": self.validate(data)}

    def save(self, data):
        with self.lock:
            save_event_source(self.source_path, data)
            diagnostics = self.validate(data)
            if self.rebuild_events is not None:
                return self.rebuild_events(diagnostics)
            return {"saved": True, "diagnostics": diagnostics}
