"""Validate and compile the event-only localized message catalog."""

from __future__ import annotations

import json
from pathlib import Path
import re
import tempfile
from typing import Iterable, Mapping, Sequence

from .events import EventDiagnostic, EventSourceError


MESSAGE_ID_PATTERN = re.compile(
    r"^[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+$"
)
FACE_SIZE = 32
FACE_SHEET_WIDTH = 128
FACE_SHEET_HEIGHT = 256
MESSAGE_FIELDS = frozenset(
    (
        "message_id",
        "portrait_character_key",
        "portrait_x",
        "portrait_y",
        "text_ja",
        "text_en",
        "text_zhcn",
    )
)
LOCALIZED_FIELDS = ("text_ja", "text_en", "text_zhcn")


def event_messages_path(content_root: Path) -> Path:
    return content_root / "events" / "messages.json"


def load_event_messages(content_root: Path) -> list[dict[str, object]]:
    path = event_messages_path(content_root)
    if not path.is_file():
        return []
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise EventSourceError(
            f"イベントメッセージJSONを読み込めません: {path}: {error}"
        ) from error
    if not isinstance(value, list):
        raise EventSourceError("messages.jsonのルートは配列である必要があります。")
    return value


def validate_event_messages(
    value: object,
    *,
    character_keys: Iterable[str] | None = None,
) -> list[EventDiagnostic]:
    diagnostics: list[EventDiagnostic] = []
    known_character_keys = (
        None if character_keys is None else frozenset(character_keys)
    )
    if not isinstance(value, list):
        return [
            EventDiagnostic(
                "error",
                "invalid_messages",
                "messages",
                "messages.jsonのルートは配列である必要があります。",
            )
        ]
    seen: set[str] = set()
    for index, record in enumerate(value):
        path = f"messages[{index}]"
        if not isinstance(record, Mapping):
            diagnostics.append(
                EventDiagnostic(
                    "error", "invalid_message", path, "messageはobjectで指定してください。"
                )
            )
            continue
        for field in record.keys() - MESSAGE_FIELDS:
            diagnostics.append(
                EventDiagnostic(
                    "error",
                    "unknown_field",
                    f"{path}.{field}",
                    f"未対応の属性です: {field}",
                )
            )
        message_id = record.get("message_id")
        if (
            not isinstance(message_id, str)
            or MESSAGE_ID_PATTERN.fullmatch(message_id) is None
        ):
            diagnostics.append(
                EventDiagnostic(
                    "error",
                    "invalid_message_id",
                    f"{path}.message_id",
                    "message_idはドット区切りのlower_snake_caseで指定してください。",
                )
            )
        elif message_id in seen:
            diagnostics.append(
                EventDiagnostic(
                    "error",
                    "duplicate_message_id",
                    f"{path}.message_id",
                    f"message_idが重複しています: {message_id}",
                )
            )
        else:
            seen.add(message_id)
        portrait = record.get("portrait_character_key")
        if portrait is not None and (
            not isinstance(portrait, str)
            or not portrait
            or (
                known_character_keys is not None
                and portrait not in known_character_keys
            )
        ):
            diagnostics.append(
                EventDiagnostic(
                    "error",
                    "unknown_character",
                    f"{path}.portrait_character_key",
                    f"存在しない顔キャラクターです: {portrait}",
                )
            )
        has_portrait_x = "portrait_x" in record
        has_portrait_y = "portrait_y" in record
        if portrait is not None and (has_portrait_x or has_portrait_y):
            diagnostics.append(
                EventDiagnostic(
                    "error",
                    "conflicting_portrait",
                    path,
                    (
                        "portrait_character_keyとportrait_x/portrait_yは"
                        "同時に指定できません。"
                    ),
                )
            )
        if has_portrait_x != has_portrait_y:
            diagnostics.append(
                EventDiagnostic(
                    "error",
                    "incomplete_portrait_position",
                    path,
                    "portrait_xとportrait_yは必ずペアで指定してください。",
                )
            )
        elif has_portrait_x:
            for field, limit in (
                ("portrait_x", FACE_SHEET_WIDTH),
                ("portrait_y", FACE_SHEET_HEIGHT),
            ):
                coordinate = record.get(field)
                if (
                    not isinstance(coordinate, int)
                    or isinstance(coordinate, bool)
                    or coordinate < 0
                    or coordinate % FACE_SIZE != 0
                    or coordinate + FACE_SIZE > limit
                ):
                    diagnostics.append(
                        EventDiagnostic(
                            "error",
                            "invalid_portrait_position",
                            f"{path}.{field}",
                            (
                                f"{field}はfaces.png内の{FACE_SIZE}px単位の"
                                "座標で指定してください。"
                            ),
                        )
                    )
        diagnostics.extend(validate_localized_message_text(record, path))
        lines = record.get("text_ja")
        if isinstance(lines, list):
            has_face = portrait is not None or has_portrait_x
            limit = 17 if has_face else 19
            for row, line in enumerate(lines):
                if isinstance(line, str) and len(line) > limit:
                    diagnostics.append(
                        EventDiagnostic(
                            "warning" if has_face else "error",
                            "message_line_too_long",
                            f"{path}.text_ja[{row}]",
                            f"{message_id} 日本語の{row + 1}行目は{len(line)}文字です。"
                            f"1行{limit}文字以内になるよう改行してください。",
                        )
                    )
    return diagnostics


def validate_localized_message_text(
    record: Mapping[str, object], path: str,
) -> list[EventDiagnostic]:
    diagnostics: list[EventDiagnostic] = []
    for field in LOCALIZED_FIELDS:
        lines = record.get(field)
        valid_lines = isinstance(lines, list) and all(
            isinstance(line, str) for line in lines
        ) and (
            not lines or (bool(lines[0].strip()) and bool(lines[-1].strip()))
        )
        if not valid_lines or (field == "text_ja" and not lines):
            diagnostics.append(
                EventDiagnostic(
                    "error",
                    "invalid_message_text",
                    f"{path}.{field}",
                    (
                        "text_jaは文字列配列で1行以上指定し、先頭・末尾を空行にしないでください。"
                        if field == "text_ja"
                        else f"{field}は先頭・末尾が空行でない文字列配列または空配列で指定してください。"
                    ),
                )
            )
    return diagnostics


def event_message_ids(value: object) -> set[str]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return set()
    return {
        record["message_id"]
        for record in value
        if isinstance(record, Mapping)
        and isinstance(record.get("message_id"), str)
        and MESSAGE_ID_PATTERN.fullmatch(record["message_id"]) is not None
    }


def compile_event_messages(
    value: object,
    *,
    character_keys: Iterable[str] | None = None,
) -> list[dict[str, object]]:
    diagnostics = validate_event_messages(value, character_keys=character_keys)
    errors = [item for item in diagnostics if item.severity == "error"]
    if errors:
        raise EventSourceError(errors[0].message)
    assert isinstance(value, list)
    compiled = []
    for record in value:
        assert isinstance(record, Mapping)
        compiled.append(
            {
                "message_id": record["message_id"],
                **(
                    {"portrait_character_key": record["portrait_character_key"]}
                    if "portrait_character_key" in record
                    else {}
                ),
                **(
                    {
                        "portrait_x": record["portrait_x"],
                        "portrait_y": record["portrait_y"],
                    }
                    if "portrait_x" in record and "portrait_y" in record
                    else {}
                ),
                **{field: list(record[field]) for field in LOCALIZED_FIELDS},
            }
        )
    return sorted(compiled, key=lambda record: str(record["message_id"]))


def _atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=path.parent,
            prefix=f".{path.name}.",
            delete=False,
        ) as temporary:
            temporary.write(content)
            temporary.flush()
            temporary_path = Path(temporary.name)
        temporary_path.replace(path)
    except BaseException:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        raise


def save_event_messages(path: Path, value: object) -> None:
    _atomic_write(
        path,
        (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
    )


__all__ = [
    "FACE_SIZE",
    "FACE_SHEET_HEIGHT",
    "FACE_SHEET_WIDTH",
    "LOCALIZED_FIELDS",
    "MESSAGE_ID_PATTERN",
    "compile_event_messages",
    "event_message_ids",
    "event_messages_path",
    "load_event_messages",
    "save_event_messages",
    "validate_event_messages",
]
