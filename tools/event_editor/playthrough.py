"""Author and save the developer-only playthrough catalog."""

import json

from app.resources.playthrough import normalize_playthrough_source, read_playthrough_source
from scripts.event_pipeline import load_event_battles, event_battle_ids, load_event_flags, reference_catalogs
from scripts.event_pipeline.events import save_event_source
from scripts.event_pipeline.flags import reserved_event_flag_options
from scripts.event_pipeline.playthrough import validate_playthrough_sources


class PlaythroughEditorApplication:
    def __init__(self, event_editor, dungeon_editor):
        self.event_editor = event_editor
        self.dungeon_editor = dungeon_editor
        self.token = event_editor.token
        self.source_path = event_editor.app_root / "debug" / "playthrough.json"

    def _dungeons(self):
        path = self.dungeon_editor.source_path
        return json.loads(path.read_text(encoding="utf-8"))["dungeons"] if path.is_file() else []

    def validate(self, data):
        return [item.as_dict() for item in validate_playthrough_sources(
            data, self._dungeons(), catalogs=self._catalogs(),
            battle_ids=event_battle_ids(load_event_battles(self.event_editor.content_root)),
        )]

    def document_payload(self):
        data = read_playthrough_source(self.source_path)
        catalogs = self._catalogs()
        return {
            "data": data,
            "flags": load_event_flags(self.event_editor.content_root),
            "reserved_flags": reserved_event_flag_options(),
            "messages": [],
            "battles": load_event_battles(self.event_editor.content_root),
            "catalogs": {
                key: ({slot: sorted(items) for slot, items in values.items()}
                      if isinstance(values, dict) else sorted(values))
                for key, values in catalogs.items()
            } | {"dungeons": [{"id": dungeon["id"], "name": dungeon["name"]} for dungeon in self._dungeons()]},
            "diagnostics": self.validate(data),
            "is_new": False,
        }

    def _catalogs(self):
        return reference_catalogs(self.event_editor.content_root, app_root=self.event_editor.app_root)

    def save(self, data):
        with self.dungeon_editor.lock:
            data = normalize_playthrough_source(data)
            diagnostics = self.validate(data)
            if any(item["severity"] == "error" for item in diagnostics):
                return {"saved": False, "diagnostics": diagnostics}
            save_event_source(self.source_path, data)
            return {"saved": True, "diagnostics": diagnostics}
