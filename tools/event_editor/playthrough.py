"""Author and save the developer-only playthrough catalog."""

from app.resources.playthrough import normalize_playthrough_source, read_playthrough_source
from scripts.event_pipeline import (
    event_battle_ids, event_message_ids, load_event_battles,
    reference_catalogs, registered_event_flag_ids,
)
from scripts.event_pipeline.events import save_event_source
from scripts.event_pipeline.flags import reserved_event_flag_options
from scripts.event_pipeline.playthrough import validate_playthrough_sources
from tools.event_editor.server import VALIDATION_FAILURES, error_diagnostic, read_authoring_json


class PlaythroughEditorApplication:
    def __init__(self, event_editor, dungeon_editor):
        self.event_editor = event_editor
        self.dungeon_editor = dungeon_editor
        self.token = event_editor.token
        self.source_path = event_editor.app_root / "debug" / "playthrough.json"

    def _dungeons(self):
        data = read_authoring_json(self.dungeon_editor.source_path, {})
        dungeons = data.get("dungeons") if isinstance(data, dict) else None
        return [dungeon for dungeon in dungeons if isinstance(dungeon, dict)] if isinstance(dungeons, list) else []

    def validate(self, data):
        try:
            return [item.as_dict() for item in validate_playthrough_sources(
                data, self._dungeons(), catalogs=self._catalogs(),
                battle_ids=event_battle_ids(load_event_battles(self.event_editor.content_root)),
            )]
        except VALIDATION_FAILURES as error:
            return [error_diagnostic("validation_failed", "playthrough", str(error))]

    def document_payload(self):
        data = read_playthrough_source(self.source_path)
        catalogs = self._catalogs()
        return {
            "data": data,
            "flags": self.event_editor.load_flags(),
            "reserved_flags": reserved_event_flag_options(),
            "messages": self.event_editor.load_messages(),
            "face_sheet": self.event_editor.face_sheet_payload(),
            "battles": load_event_battles(self.event_editor.content_root),
            "catalogs": {
                key: ({slot: sorted(items) for slot, items in values.items()}
                      if isinstance(values, dict) else sorted(values))
                for key, values in catalogs.items()
            } | {"dungeons": [{"id": dungeon["id"], "name": dungeon.get("name") or dungeon["id"]}
                               for dungeon in self._dungeons() if isinstance(dungeon.get("id"), str)]},
            "diagnostics": self.validate(data),
            "is_new": False,
        }

    def _catalogs(self):
        return reference_catalogs(
            self.event_editor.content_root, app_root=self.event_editor.app_root,
            flag_ids=registered_event_flag_ids(self.event_editor.load_flags()),
            message_ids=event_message_ids(self.event_editor.load_messages()),
        )

    def save(self, data):
        with self.dungeon_editor.lock:
            data = normalize_playthrough_source(data)
            save_event_source(self.source_path, data)
            return self.event_editor.rebuild_after_playthrough_save(self.validate(data))
