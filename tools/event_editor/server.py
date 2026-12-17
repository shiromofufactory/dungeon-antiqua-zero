"""Serve the local structured event-authoring UI."""

from __future__ import annotations

import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import sys
from urllib.parse import parse_qs, urlencode, urlparse
import webbrowser

from app.resources.playthrough import normalize_playthrough_source
from scripts.event_pipeline import (
    load_event_battles,
    save_event_battles,
    event_battle_ids,
    load_missions,
    mission_message_records,
    save_missions,
    validate_missions,
    FACE_SIZE,
    FACE_SHEET_HEIGHT,
    FACE_SHEET_WIDTH,
    compile_event_flags,
    compile_event_messages,
    compile_event_sources,
    event_flags_path,
    event_message_ids,
    event_messages_path,
    reference_catalogs,
    registered_event_flag_ids,
    reserved_event_flag_options,
    save_compiled_events,
    save_event_flags,
    save_event_messages,
    save_event_source,
    validate_event_flags,
    validate_event_messages,
    validate_event_sources,
)
from scripts.event_pipeline.playthrough import validate_playthrough_sources
from scripts.event_pipeline.events import normalize_event_source
from scripts.event_pipeline.flags import event_flag_ids, rename_flag_references, validate_flag_renames
from scripts.map_pipeline import compile_map, load_tileset, resolve_source_image, save_compiled_map


PROJECT_ROOT = Path(__file__).resolve().parents[2]
STATIC_ROOT = Path(__file__).resolve().parent / "static"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8768
SESSION_CLIENT_HEADER = "event-editor-ui"
MAX_REQUEST_BYTES = 8 * 1024 * 1024
MIME_TYPES = {
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".png": "image/png",
}
UNSET = object()
VALIDATION_FAILURES = (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError)


def read_authoring_json(path: Path, default: object) -> object:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def error_diagnostic(code: str, path: str, message: str) -> dict[str, str]:
    return {"severity": "error", "code": code, "path": path, "message": message}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    content_root = Path(
        os.environ.get("DA0_CONTENT_DIR", PROJECT_ROOT / "content")
    ).resolve()
    parser = argparse.ArgumentParser(description="イベント定義を構造化フォームで制作します。")
    parser.add_argument("--content-root", type=Path, default=content_root, help=argparse.SUPPRESS)
    parser.add_argument("--runtime", type=Path, default=PROJECT_ROOT / "app" / "events" / "events.json", help=argparse.SUPPRESS)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-browser", action="store_true")
    return parser.parse_args(argv)


class EventEditorApplication:
    def __init__(
        self,
        content_root: Path,
        runtime_path: Path,
        *,
        token: str | None = None,
        app_root: Path | None = None,
        map_runtime_root: Path | None = None,
        palette_path: Path | None = None,
    ) -> None:
        self.content_root = content_root.resolve()
        self.runtime_path = runtime_path.resolve()
        self.runtime_messages_path = self.runtime_path.with_name("messages.json")
        self.token = token or secrets.token_urlsafe(24)
        self.app_root = (app_root or PROJECT_ROOT / "app").resolve()
        self.map_runtime_root = (map_runtime_root or self.app_root / "maps").resolve()
        self.palette_path = (palette_path or self.app_root / "assets.pyxpal").resolve()
        self.source_path = self.content_root / "events" / "events.json"

    @property
    def face_sheet_path(self) -> Path:
        return self.content_root / "images" / "faces" / "faces.png"

    def face_sheet_payload(self) -> dict[str, object]:
        return {
            "width": FACE_SHEET_WIDTH,
            "height": FACE_SHEET_HEIGHT,
            "face_size": FACE_SIZE,
            "character_faces": self.character_faces(),
        }

    def character_faces(self) -> list[dict[str, object]]:
        path = self.content_root / "data" / "characters.json"
        records = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(records, list):
            raise ValueError(f"{path}のルートは配列である必要があります。")
        return [
            {
                "character_key": record["name_en"],
                "x": record["face_x"],
                "y": record["face_y"],
            }
            for record in records
            if isinstance(record, dict)
            and isinstance(record.get("name_en"), str)
            and isinstance(record.get("face_x"), int)
            and not isinstance(record["face_x"], bool)
            and isinstance(record.get("face_y"), int)
            and not isinstance(record["face_y"], bool)
        ]

    def load_source(self) -> tuple[object, bool]:
        if self.source_path.is_file():
            data = read_authoring_json(self.source_path, {})
            return normalize_event_source(data) if isinstance(data, dict) else data, False
        return {"format_version": 1, "events": []}, True

    def load_flags(self) -> object:
        return read_authoring_json(event_flags_path(self.content_root), [])

    def load_messages(self) -> object:
        return read_authoring_json(event_messages_path(self.content_root), [])

    def sources_with(self, data: object) -> dict[str, dict[str, object]]:
        return {"events": normalize_event_source(data)} if isinstance(data, dict) else {}

    def catalogs(
        self,
        flags: object,
        messages: object,
    ) -> dict[str, set[str] | dict[str, set[str]]]:
        catalogs = reference_catalogs(
            self.content_root, app_root=self.app_root,
            flag_ids=registered_event_flag_ids(flags), message_ids=event_message_ids(messages),
        )
        maps_root = self.content_root / "maps" / "sources"
        actor_ids: set[str] = set()
        for path in sorted(maps_root.glob("*.json")) if maps_root.is_dir() else ():
            try:
                source = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(source, dict):
                continue
            actor_ids.update(
                actor["id"]
                for actor in source.get("actors", [])
                if isinstance(actor, dict) and isinstance(actor.get("id"), str)
            )
        catalogs["actor_ids"] = actor_ids
        return catalogs

    def validate(
        self,
        data: object,
        flags: object,
        messages: object,
        missions: object = UNSET,
        battles: object = UNSET,
        *,
        flag_renames: object = None,
    ) -> list[dict[str, str]]:
        updates, diagnostics = self._plan_flag_updates(flags, flag_renames)
        try:
            missions = load_missions(self.content_root) if missions is UNSET else missions
            battles = load_event_battles(self.content_root) if battles is UNSET else battles
        except (OSError, ValueError) as error:
            return [*diagnostics, error_diagnostic("validation_failed", "events", str(error))]
        return [*diagnostics, *self._validate_documents(data, flags, messages, missions, battles, updates)]

    def _plan_flag_updates(self, flags: object, flag_renames: object) -> tuple[dict[Path, object], list[dict[str, str]]]:
        if flag_renames is None or flag_renames == {}:
            return {}, []
        try:
            renames = validate_flag_renames(
                flag_renames, event_flag_ids(self.load_flags()), event_flag_ids(flags),
            )
        except VALIDATION_FAILURES as error:
            return {}, [error_diagnostic("invalid_flag_renames", "flags", str(error))]
        debug_root = self.app_root / "debug"
        maps_root = self.content_root / "maps" / "sources"
        paths = [debug_root / "dungeons.json", debug_root / "playthrough.json", *sorted(maps_root.glob("*.json"))]
        updates = {}
        diagnostics = []
        for path in paths:
            try:
                document = read_authoring_json(path, {})
                if rename_flag_references(document, renames):
                    updates[path] = document
            except VALIDATION_FAILURES as error:
                diagnostics.append(error_diagnostic("flag_reference_update_failed", self._display_path(path), str(error)))
        return updates, diagnostics

    def _validate_documents(self, data, flags, messages, missions, battles, updates) -> list[dict[str, str]]:
        try:
            return self._collect_diagnostics(data, flags, messages, missions, battles, updates)
        except VALIDATION_FAILURES as error:
            return [error_diagnostic("validation_failed", "events", str(error))]

    def _collect_diagnostics(
        self,
        data: object,
        flags: object,
        messages: object,
        missions: object,
        battles: object,
        updates: dict[Path, object],
    ) -> list[dict[str, str]]:
        catalogs = self.catalogs(flags, messages)
        diagnostics = [
            item.as_dict()
            for item in (
                *validate_missions(missions, **catalogs),
                *validate_event_flags(flags),
                *validate_event_messages(
                    messages,
                    character_keys=catalogs["character_keys"],
                ),
                *validate_event_sources(
                    self.sources_with(data) if isinstance(data, dict) else {"events": data},
                    battles=battles,
                    **{
                        key: value
                        for key, value in catalogs.items()
                        if key != "actor_ids"
                    },
                ),
            )
        ]
        if battles is None:
            diagnostics.append(error_diagnostic("invalid_battles", "battles", "イベントバトルは配列で指定してください。"))
        debug_path = self.app_root / "debug" / "dungeons.json"
        registered = event_battle_ids(battles)
        dungeons = []
        if debug_path.is_file():
            debug_data = updates[debug_path] if debug_path in updates else json.loads(debug_path.read_text(encoding="utf-8"))
            dungeons = debug_data.get("dungeons", [])
            for dungeon in dungeons:
                for step in dungeon.get("steps", []):
                    step_path = f"debug_dungeons.{dungeon.get('id')}.{step.get('id')}"
                    if step.get("type") == "event_battle" and step.get("battle_id") not in registered:
                        diagnostics.append({"severity": "error", "code": "referenced_debug_battle",
                            "path": step_path,
                            "message": f"簡易ダンジョンが未登録のバトルを参照しています: {step.get('battle_id')}"})
                    if step.get("type") == "warp":
                        flag_id = step.get("flag_id")
                        if not isinstance(flag_id, str) or flag_id not in catalogs["flag_ids"]:
                            diagnostics.append({"severity": "error", "code": "referenced_debug_warp_flag",
                                "path": f"{step_path}.flag_id",
                                "message": f"簡易ダンジョンのワープが未登録のフラグを参照しています: {flag_id}"})
        playthrough_path = debug_path.with_name("playthrough.json")
        if playthrough_path.is_file():
            playthrough = updates[playthrough_path] if playthrough_path in updates else json.loads(playthrough_path.read_text(encoding="utf-8"))
            diagnostics.extend(item.as_dict() for item in validate_playthrough_sources(
                normalize_playthrough_source(playthrough), dungeons,
                catalogs=catalogs, battle_ids=registered,
            ) if item.severity == "error")
        return diagnostics

    def document_payload(self) -> dict[str, object]:
        data, is_new = self.load_source()
        flags = self.load_flags()
        messages = self.load_messages()
        catalogs = self.catalogs(flags, messages)
        events = data.get("events") if isinstance(data, dict) else None
        event_ids = sorted(
            event["id"]
            for event in (events if isinstance(events, list) else [])
            if isinstance(event, dict) and isinstance(event.get("id"), str)
        )
        return {
            "data": data,
            "flags": flags,
            "reserved_flags": reserved_event_flag_options(),
            "messages": messages,
            "missions": load_missions(self.content_root),
            "battles": load_event_battles(self.content_root),
            "catalogs": {
                key: (
                    {slot: sorted(items) for slot, items in values.items()}
                    if isinstance(values, dict) else sorted(values)
                )
                for key, values in catalogs.items()
            },
            "face_sheet": self.face_sheet_payload(),
            "event_ids": event_ids,
            "flag_ids": sorted(catalogs["flag_ids"]),
            "diagnostics": self.validate(data, flags, messages),
            "is_new": is_new,
            "source_path": self._display_path(self.source_path),
            "flags_path": self._display_path(event_flags_path(self.content_root)),
            "messages_path": self._display_path(
                event_messages_path(self.content_root)
            ),
            "runtime_path": self._display_path(self.runtime_path),
        }

    def save(
        self,
        data: object,
        flags: object,
        messages: object,
        missions: object = UNSET,
        battles: object = UNSET,
        *,
        flag_renames: object = None,
    ) -> dict[str, object]:
        missions = load_missions(self.content_root) if missions is UNSET else missions
        battles = load_event_battles(self.content_root) if battles is UNSET else battles
        updates, diagnostics = self._plan_flag_updates(flags, flag_renames)
        data = normalize_event_source(data) if isinstance(data, dict) else data
        save_event_source(self.source_path, data)
        save_event_flags(event_flags_path(self.content_root), flags)
        save_event_messages(event_messages_path(self.content_root), messages)
        save_missions(self.content_root / "events" / "missions.json", missions)
        save_event_battles(self.content_root / "events" / "battles.json", battles)

        for path, document in updates.items():
            try:
                save_event_source(path, document)
            except OSError as error:
                diagnostics.append(error_diagnostic("flag_reference_update_failed", self._display_path(path), str(error)))
                continue
            if path.parent == self.content_root / "maps" / "sources":
                try:
                    self._generate_map(path, document)
                except VALIDATION_FAILURES as error:
                    diagnostics.append(error_diagnostic("generation_failed", self._display_path(path), str(error)))

        return self._build_after_save(data, flags, messages, missions, battles, diagnostics)

    def rebuild_after_playthrough_save(self, diagnostics):
        """Rebuild from saved sources without rewriting the main editor's documents."""
        if any(item["severity"] == "error" for item in diagnostics):
            return {"saved": True, "generated": False, "diagnostics": diagnostics}
        try:
            data, _ = self.load_source()
            result = self._build_after_save(
                data, self.load_flags(), self.load_messages(),
                load_missions(self.content_root), load_event_battles(self.content_root), [],
            )
            # 本編側の警告はイベントエディタにのみ表示する。
            diagnostics.extend(item for item in result["diagnostics"] if item["severity"] == "error")
            return {**result, "diagnostics": diagnostics}
        except VALIDATION_FAILURES as error:
            diagnostics.append(error_diagnostic("generation_failed", "events", str(error)))
            return {"saved": True, "generated": False, "diagnostics": diagnostics}

    def _build_after_save(self, data, flags, messages, missions, battles, diagnostics):
        diagnostics.extend(self._validate_documents(data, flags, messages, missions, battles, {}))
        result = {"saved": True, "generated": False, "diagnostics": diagnostics}
        if any(item["severity"] == "error" for item in diagnostics):
            return result
        try:
            source_sha256 = self._generate_events(data, flags, messages, missions, battles)
        except VALIDATION_FAILURES as error:
            diagnostics.append(error_diagnostic("generation_failed", "events", str(error)))
            return result
        return {**result, "generated": True, "source_sha256": source_sha256}

    def _generate_map(self, path: Path, document: dict) -> None:
        tileset = load_tileset(path.parent.parent / "tilesets" / f"{document['tileset_id']}.json")
        image = resolve_source_image(self.content_root, tileset["source_image_id"])
        compiled = compile_map(document, tileset, image, self.palette_path)
        save_compiled_map(self.map_runtime_root / path.name, compiled)

    def _generate_events(self, data, flags, messages, missions, battles) -> str:
        catalogs = self.catalogs(flags, messages)
        compiled_flags = compile_event_flags(flags)
        catalogs["flag_ids"] = set(compiled_flags)
        compiled = compile_event_sources(
            {"events": data},
            missions=missions,
            battles=battles,
            **{key: value for key, value in catalogs.items() if key != "actor_ids"},
        )
        compiled_messages = compile_event_messages(
            [*messages, *mission_message_records(missions)],
            character_keys=catalogs["character_keys"],
        )
        save_compiled_events(self.runtime_path, compiled)
        save_event_messages(self.runtime_messages_path, compiled_messages)
        return compiled["source_sha256"]

    def editor_response(self, path: str, payload: object) -> dict[str, object]:
        if not isinstance(payload, dict) or "data" not in payload:
            raise ValueError("保存・検証する編集データを指定してください。")
        data = payload["data"]
        flags = payload["flags"] if "flags" in payload else self.load_flags()
        messages = payload["messages"] if "messages" in payload else self.load_messages()
        missions = payload.get("missions", UNSET)
        battles = payload.get("battles", UNSET)
        flag_renames = payload.get("flag_renames")
        if path == "/api/save":
            return self.save(data, flags, messages, missions, battles, flag_renames=flag_renames)
        return {"saved": False, "diagnostics": self.validate(
            data, flags, messages, missions, battles, flag_renames=flag_renames,
        )}

    @staticmethod
    def _display_path(path: Path) -> str:
        return (
            path.relative_to(PROJECT_ROOT).as_posix()
            if PROJECT_ROOT in path.parents
            else path.as_posix()
        )


def make_handler(application: EventEditorApplication) -> type[BaseHTTPRequestHandler]:
    class EventEditorHandler(BaseHTTPRequestHandler):
        server_version = "DA0EventEditor/1"

        def log_message(self, format: str, *args: object) -> None:
            if self.path.startswith("/api/") and args and str(args[1]) >= "400":
                super().log_message(format, *args)

        def _authorized(self, parsed=None) -> bool:
            parsed = parsed or urlparse(self.path)
            query_token = parse_qs(parsed.query).get("token", [None])[0]
            return query_token == application.token or self.headers.get(
                "X-Event-Editor-Token"
            ) == application.token

        def _session_allowed(self) -> bool:
            host = urlparse(f"//{self.headers.get('Host', '')}").hostname
            return host == DEFAULT_HOST and self.headers.get(
                "X-Event-Editor-Client"
            ) == SESSION_CLIENT_HEADER

        def _send_bytes(self, content: bytes, content_type: str, status=HTTPStatus.OK) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(content)

        def _send_json(self, value: object, status=HTTPStatus.OK) -> None:
            self._send_bytes(
                (json.dumps(value, ensure_ascii=False) + "\n").encode("utf-8"),
                "application/json; charset=utf-8",
                status,
            )

        def _error(self, status: HTTPStatus, message: str) -> None:
            self._send_json({"error": message}, status)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path == "/api/session-token":
                if not self._session_allowed():
                    self._error(HTTPStatus.FORBIDDEN, "セッション更新要求が不正です。")
                    return
                self._send_json({"token": application.token})
                return
            if parsed.path == "/api/document":
                if not self._authorized(parsed):
                    self._error(HTTPStatus.FORBIDDEN, "認証トークンが不正です。")
                    return
                try:
                    self._send_json(application.document_payload())
                except (OSError, ValueError) as error:
                    self._error(HTTPStatus.INTERNAL_SERVER_ERROR, str(error))
                return
            if parsed.path == "/api/face-sheet":
                if not self._authorized(parsed):
                    self._error(HTTPStatus.FORBIDDEN, "認証トークンが不正です。")
                    return
                try:
                    self._send_bytes(
                        application.face_sheet_path.read_bytes(),
                        "image/png",
                    )
                except OSError as error:
                    self._error(HTTPStatus.NOT_FOUND, str(error))
                return
            relative = "index.html" if parsed.path in ("", "/") else parsed.path.lstrip("/")
            static_path = (STATIC_ROOT / relative).resolve()
            if STATIC_ROOT not in static_path.parents or not static_path.is_file():
                self._error(HTTPStatus.NOT_FOUND, "ページが見つかりません。")
                return
            self._send_bytes(
                static_path.read_bytes(),
                MIME_TYPES.get(static_path.suffix.lower(), "application/octet-stream"),
            )

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path not in ("/api/validate", "/api/save"):
                self._error(HTTPStatus.NOT_FOUND, "APIが見つかりません。")
                return
            if not self._authorized(parsed):
                self._error(HTTPStatus.FORBIDDEN, "認証トークンが不正です。")
                return
            try:
                length = int(self.headers.get("Content-Length") or "0")
            except ValueError:
                self._error(HTTPStatus.BAD_REQUEST, "Content-Lengthが不正です。")
                return
            if length <= 0 or length > MAX_REQUEST_BYTES:
                self._error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "リクエストサイズが不正です。")
                return
            try:
                payload = json.loads(self.rfile.read(length))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._error(HTTPStatus.BAD_REQUEST, "JSONを読み込めません。")
                return
            try:
                self._send_json(application.editor_response(parsed.path, payload))
            except (OSError, ValueError) as error:
                self._error(HTTPStatus.INTERNAL_SERVER_ERROR, str(error))

    return EventEditorHandler


def create_server(application: EventEditorApplication, port: int) -> ThreadingHTTPServer:
    if not 0 <= port <= 65535:
        raise ValueError("portは0から65535で指定してください。")
    return ThreadingHTTPServer((DEFAULT_HOST, port), make_handler(application))


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        application = EventEditorApplication(
            args.content_root, args.runtime
        )
        server = create_server(application, args.port)
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    actual_port = server.server_address[1]
    query = urlencode({"token": application.token})
    url = f"http://{DEFAULT_HOST}:{actual_port}/?{query}"
    print("Event Editorを起動しました。")
    print(url)
    print("終了するにはこのターミナルでCtrl+Cを押してください。")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n終了します。")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
