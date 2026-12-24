"""Validated debug-only dungeon definitions and map-free exploration progress."""

from __future__ import annotations

from dataclasses import dataclass, replace
import json
from pathlib import Path
import random
import re
from typing import Callable, Collection

if __package__:
    from .chaos_cave import ADVENTURERS, MANTLE_KEY, encounter_settings, treasure_item_keys
    from .resources.events import EVENT_ID_PATTERN, FLAG_ID_PATTERN
    from .resources.maps import MapActor, MapCell, MapRandomEncounter, MapTreasureContents
else:
    from chaos_cave import ADVENTURERS, MANTLE_KEY, encounter_settings, treasure_item_keys
    from resources.events import EVENT_ID_PATTERN, FLAG_ID_PATTERN
    from resources.maps import MapActor, MapCell, MapRandomEncounter, MapTreasureContents


DEFAULT_PATH = Path(__file__).resolve().parent / "debug" / "dungeons.json"
DEFAULT_BACKGROUND_ID = "background/playthrough_hyudora"
HEALING_SPRING_EVENT_ID = "common.event_1"
FIELD_WARP_TARGET = "@field"  # Outside the step ID alphabet.
ID_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")
DEFAULT_ENCOUNTER = {
    "monster_level": 1, "danger": "low", "polarity": "neutral",
    "allow_demons": False, "allow_humans": False,
    "allow_giants": False, "allow_large_animals": True,
}
ESCAPE_DISABLED_FIELDS = frozenset({"escape_disabled"})


class DebugDungeonDataError(ValueError):
    """Invalid debug dungeon source or reference."""


@dataclass(frozen=True)
class DungeonCheckpoint:
    """Stable IDs and progress needed to resume a visit between encounters."""

    dungeon_id: str
    step_id: str | None
    completed_in_step: int
    fade_active: bool
    last_forward_step_id: str | None = None

    def __post_init__(self) -> None:
        _id(self.dungeon_id, "debug_dungeon.dungeon_id")
        if self.step_id is not None:
            _id(self.step_id, "debug_dungeon.step_id")
        if self.last_forward_step_id is not None:
            _id(self.last_forward_step_id, "debug_dungeon.last_forward_step_id")
        _integer(self.completed_in_step, 0, 9998, "debug_dungeon.completed_in_step")
        _require(type(self.fade_active) is bool, "debug_dungeon.fade_active", "booleanが必要です")
        _require(self.step_id is not None or self.completed_in_step == 0,
                 "debug_dungeon", "最奥部到達後の回数は0です")

    def to_document(self) -> dict[str, object]:
        document = {"dungeon_id": self.dungeon_id, "step_id": self.step_id,
                    "completed_in_step": self.completed_in_step, "fade_active": self.fade_active}
        if self.last_forward_step_id is not None:
            document["last_forward_step_id"] = self.last_forward_step_id
        return document

    @classmethod
    def from_document(cls, document: object) -> DungeonCheckpoint:
        values = _fields(document, {"dungeon_id", "step_id", "completed_in_step", "fade_active"},
                         "debug_dungeon", optional=frozenset({"last_forward_step_id"}))
        return cls(**values)


@dataclass(frozen=True)
class DungeonStep:
    id: str
    type: str
    count: int = 1
    encounter: MapRandomEncounter | None = None
    contents: MapTreasureContents | None = None
    battle_id: str | None = None
    flag_id: str | None = None
    event_id: str | None = None
    target_step_id: str | None = None
    target_battle: int = 1
    floor_name: str | None = None

    def treasure_actor(self) -> MapActor:
        return MapActor(self.id, MapCell(0, 0), "treasure", 0, contents=self.contents)


@dataclass(frozen=True)
class DebugDungeon:
    id: str
    name: str
    bgm_id: str
    steps: tuple[DungeonStep, ...]
    background_id: str = DEFAULT_BACKGROUND_ID

    @property
    def total_steps(self) -> int:
        return sum(step.count for step in self.steps)

    @property
    def treasure_map_id(self) -> str:
        # A dot prevents collisions with real map IDs (which use underscores).
        return f"debug_dungeon.{self.id}"


def _require(condition: bool, path: str, message: str) -> None:
    if not condition:
        raise DebugDungeonDataError(f"{path}: {message}")


def _fields(
    value: object, expected: set[str], path: str, *, optional: frozenset[str] = frozenset(),
) -> dict:
    _require(isinstance(value, dict), path, "objectが必要です")
    _require(set(value) - optional == expected, path, f"必要な項目: {', '.join(sorted(expected))}")
    return value


def _id(value: object, path: str) -> str:
    _require(isinstance(value, str) and ID_PATTERN.fullmatch(value) is not None,
             path, "英小文字で始まる英小文字・数字・_のIDが必要です")
    return value


def _integer(value: object, low: int, high: int, path: str) -> int:
    _require(type(value) is int and low <= value <= high,
             path, f"{low}〜{high}の整数が必要です")
    return value


def parse_dungeons(
    document: object, *, item_keys: Collection[str] | None = None,
    battle_ids: Collection[str] = (), bgm_ids: Collection[str] | None = None,
    background_ids: Collection[str] | None = None,
    flag_ids: Collection[str] = (),
    simple_event_ids: Collection[str] | None = None,
    monster_keys: Collection[str] | None = None,
) -> tuple[DebugDungeon, ...]:
    root = _fields(document, {"format_version", "dungeons"}, "root")
    _require(type(root["format_version"]) is int and root["format_version"] == 1,
             "format_version", "version 1が必要です")
    _require(isinstance(root["dungeons"], list), "dungeons", "配列が必要です")
    result = []
    dungeon_ids = set()
    for index, raw in enumerate(root["dungeons"]):
        path = f"dungeons[{index}]"
        raw = _fields(raw, {"id", "name", "bgm_id", "steps"}, path, optional=frozenset({"background_id"}))
        dungeon_id = _id(raw["id"], f"{path}.id")
        _require(dungeon_id not in dungeon_ids, path, "ダンジョンIDが重複しています")
        dungeon_ids.add(dungeon_id)
        _require(isinstance(raw["name"], str) and bool(raw["name"].strip())
                 and len(raw["name"]) <= 24 and not any(c in raw["name"] for c in "\r\n"),
                 path, "名前は空白だけでない24文字以内の1行にしてください")
        bgm = raw["bgm_id"]
        _require(isinstance(bgm, str) and bool(bgm) and (bgm_ids is None or bgm in bgm_ids),
                 path, "存在するBGMを指定してください")
        background = raw.get("background_id", DEFAULT_BACKGROUND_ID)
        _require(isinstance(background, str) and background.startswith("background/playthrough_")
                 and (background_ids is None or background in background_ids),
                 f"{path}.background_id", f"256×240pxの通しテスト用背景を指定してください: {background}")
        _require(isinstance(raw["steps"], list), path, "stepsには配列が必要です")
        steps = []
        step_ids = set()
        for step_index, step in enumerate(raw["steps"]):
            current = f"{path}.steps[{step_index}]"
            _require(isinstance(step, dict), current, "objectが必要です")
            kind = step.get("type")
            extra = {"random_encounter": {"count", "encounter"},
                     "chaos_cave": {"count", "monster_level"},
                     "treasure": {"contents"}, "event_battle": {"battle_id"},
                     "dead_end": set(), "healing_spring": set(), "simple_event": {"event_id"},
                     "warp": {"flag_id", "target_step_id"}}
            _require(isinstance(kind, str) and kind in extra, current, "種類が不正です")
            fields = extra[kind]
            if kind == "event_battle" and "flag_id" in step:
                fields = fields | {"flag_id"}
            if kind == "warp" and "target_battle" in step:
                fields = fields | {"target_battle"}
            if "floor_name" in step:
                fields = fields | {"floor_name"}
                floor = step["floor_name"]
                _require(isinstance(floor, str) and bool(floor.strip()) and len(floor) <= 8
                         and not any(c in floor for c in "\r\n"), current, "フロア名は8文字以内の1行にしてください")
            _fields(step, {"id", "type"} | fields, current,
                    optional=ESCAPE_DISABLED_FIELDS if kind == "chaos_cave" else frozenset())
            step_id = _id(step["id"], current)
            _require(step_id not in step_ids, current, "ステップIDが重複しています")
            step_ids.add(step_id)
            if kind == "random_encounter":
                count = _integer(step["count"], 1, 9999, current)
                encounter_path = f"{current}.encounter"
                settings = _fields(step["encounter"], set(DEFAULT_ENCOUNTER), encounter_path,
                                   optional=ESCAPE_DISABLED_FIELDS)
                level = settings["monster_level"]
                _require(level == "dynamic" or (type(level) is int and 1 <= level <= 9),
                         current, "モンスターレベルは1〜9またはdynamicです")
                _require(settings["danger"] in ("low", "high"), current, "危険度が不正です")
                _require(settings["polarity"] in ("yang", "neutral", "yin"), current, "傾向が不正です")
                for key in ("allow_demons", "allow_humans", "allow_giants", "allow_large_animals"):
                    _require(type(settings[key]) is bool, current, f"{key}にはbooleanが必要です")
                _require(type(settings.get("escape_disabled", False)) is bool,
                         f"{encounter_path}.escape_disabled", "booleanが必要です")
                steps.append(DungeonStep(step_id, kind, count=count, encounter=MapRandomEncounter(**settings)))
            elif kind == "chaos_cave":
                count = _integer(step["count"], 1, 9999, f"{current}.count")
                level = _integer(step["monster_level"], 7, 9, f"{current}.monster_level")
                escape_disabled = step.get("escape_disabled", False)
                _require(type(escape_disabled) is bool, f"{current}.escape_disabled", "booleanが必要です")
                for required, available in ((treasure_item_keys(level) | {MANTLE_KEY}, item_keys),
                                            (set(ADVENTURERS), monster_keys)):
                    if available is not None:
                        missing = required.difference(available)
                        _require(not missing, current, f"混沌の洞窟の未登録データ: {', '.join(sorted(missing))}")
                settings = encounter_settings(level, escape_disabled=escape_disabled)
                steps.append(DungeonStep(step_id, kind, count=count, encounter=settings))
            elif kind == "treasure":
                contents = step["contents"]
                _require(isinstance(contents, dict), current, "contentsにはobjectが必要です")
                if contents.get("type") == "gold":
                    _fields(contents, {"type", "amount"}, current)
                    _integer(contents["amount"], 1, 999999, current)
                else:
                    _fields(contents, {"type", "item_key"}, current)
                    key = contents["item_key"]
                    _require(contents["type"] == "item" and isinstance(key, str) and bool(key)
                             and (item_keys is None or key in item_keys), current, "アイテムが不正です")
                steps.append(DungeonStep(step_id, kind, contents=MapTreasureContents(**contents)))
            elif kind == "event_battle":
                battle_id = _id(step["battle_id"], current)
                _require(battle_id in battle_ids, current, f"未登録のイベントバトルです: {battle_id}")
                flag_id = step.get("flag_id")
                _require(flag_id is None or (isinstance(flag_id, str)
                         and FLAG_ID_PATTERN.fullmatch(flag_id) is not None and flag_id in flag_ids),
                         current, "登録済みのフラグを指定してください")
                steps.append(DungeonStep(step_id, kind, battle_id=battle_id, flag_id=flag_id))
            elif kind == "simple_event":
                event_id = step["event_id"]
                _require(isinstance(event_id, str) and EVENT_ID_PATTERN.fullmatch(event_id) is not None
                         and (simple_event_ids is None or event_id in simple_event_ids),
                         current, f"未登録の簡易イベントです: {event_id}")
                steps.append(DungeonStep(step_id, kind, event_id=event_id))
            elif kind == "warp":
                flag_id = step["flag_id"]
                _require(isinstance(flag_id, str) and FLAG_ID_PATTERN.fullmatch(flag_id) is not None
                         and flag_id in flag_ids, f"{current}.flag_id", "登録済みのフラグを指定してください")
                target_id = step["target_step_id"]
                if target_id != FIELD_WARP_TARGET:
                    _id(target_id, f"{current}.target_step_id")
                target_battle = _integer(step.get("target_battle", 1), 1, 9999, f"{current}.target_battle")
                steps.append(DungeonStep(step_id, kind, flag_id=flag_id,
                                         target_step_id=target_id, target_battle=target_battle))
            else:
                steps.append(DungeonStep(step_id, kind))
            if "floor_name" in step:
                steps[-1] = replace(steps[-1], floor_name=step["floor_name"])
        targets = {step.id: step for step in steps}
        for step_index, step in enumerate(steps):
            if step.type != "warp":
                continue
            current = f"{path}.steps[{step_index}]"
            if step.target_step_id == FIELD_WARP_TARGET:
                _require(step.target_battle == 1, f"{current}.target_battle",
                         "フィールドには戦闘番号を指定できません")
                continue
            target = targets.get(step.target_step_id)
            _require(target is not None and target is not step, f"{current}.target_step_id",
                     "フィールドまたは同じダンジョン内の別のステップを指定してください")
            _require(step.target_battle <= target.count, f"{current}.target_battle",
                     "指定した戦闘番号が移動先の範囲外です")
        result.append(DebugDungeon(dungeon_id, raw["name"], bgm, tuple(steps), background))
    return tuple(result)


def load_dungeons(path: Path = DEFAULT_PATH, **catalogs) -> tuple[DebugDungeon, ...]:
    if not path.exists():
        return ()
    try:
        return parse_dungeons(json.loads(path.read_text(encoding="utf-8")), **catalogs)
    except (OSError, ValueError) as error:
        raise DebugDungeonDataError(str(error)) from error


class DungeonProgress:
    """One visit with a serializable checkpoint between encounters."""

    def __init__(self, dungeon: DebugDungeon, *, random_source=None) -> None:
        self.dungeon = dungeon
        self.index = 0
        self.completed_in_step = 0
        self._backtrack_from: tuple[int, int] | None = None
        self._last_forward_step_id: str | None = None
        self.fade_active = False
        self.random = random_source or random.Random()

    def checkpoint(self) -> DungeonCheckpoint:
        return DungeonCheckpoint(self.dungeon.id, self.current.id if self.current else None,
                                 self.completed_in_step, self.fade_active, self._last_forward_step_id)

    @classmethod
    def from_checkpoint(cls, dungeon: DebugDungeon, checkpoint: DungeonCheckpoint) -> DungeonProgress:
        _require(dungeon.id == checkpoint.dungeon_id, "debug_dungeon", "ダンジョンIDが一致しません")
        progress = cls(dungeon)
        if checkpoint.step_id is None:
            progress.index = len(dungeon.steps)
        else:
            progress.index = next((index for index, step in enumerate(dungeon.steps)
                                   if step.id == checkpoint.step_id), -1)
            _require(progress.index >= 0, "debug_dungeon", "保存したステップが存在しません")
            _require(checkpoint.completed_in_step < progress.current.count,
                     "debug_dungeon", "保存した消化回数がステップの範囲外です")
        progress.completed_in_step = checkpoint.completed_in_step
        progress.fade_active = checkpoint.fade_active
        progress._last_forward_step_id = checkpoint.last_forward_step_id
        return progress

    @property
    def current(self) -> DungeonStep | None:
        return self.dungeon.steps[self.index] if self.index < len(self.dungeon.steps) else None

    @property
    def completed_steps(self) -> int:
        return sum(step.count for step in self.dungeon.steps[:self.index]) + self.completed_in_step

    @property
    def step_number(self) -> int:
        return min(self.completed_steps + 1, self.dungeon.total_steps)

    @property
    def at_entrance(self) -> bool:
        return self.index == 0 and self.completed_in_step == 0

    @property
    def at_dead_end(self) -> bool:
        return self.current is not None and self.current.type == "dead_end"

    @property
    def display_name(self) -> str:
        for step in reversed(self.dungeon.steps[:self.index + 1]):
            if step.floor_name:
                return f"{self.dungeon.name}（{step.floor_name}）"
        return self.dungeon.name

    def select_step(self, *, backward: bool, skip: Callable[[DungeonStep], bool]) -> DungeonStep | None:
        """Pass silent steps and stop at the next action or the dungeon boundary."""
        if backward:
            return self._select_previous(skip)
        while self.current is not None and not self.at_dead_end:
            if not skip(self.current):
                return self.current
            self.complete(skipped=True)
        return None

    def _select_previous(self, skip: Callable[[DungeonStep], bool]) -> DungeonStep | None:
        if self._backtrack_from is not None:
            raise RuntimeError("cannot backtrack here")
        origin = self.index, self.completed_in_step
        steps = self.dungeon.steps
        leaving_end = self.current is None
        last_id = self._last_forward_step_id
        while not self.at_entrance:
            if self.completed_in_step == 0:
                if steps[self.index - 1].type == "dead_end":
                    # Return to the device before the branch, even after a reload.
                    destination = self.current.id if self.current else None
                    self.index = next((i for i in range(self.index - 2, -1, -1)
                                       if steps[i].type == "warp"
                                       and steps[i].target_step_id == destination), 0)
                    break
                self.index -= 1
                self.completed_in_step = self.current.count
            self.completed_in_step -= 1
            step = self.current
            # Only the first candidate can be the action we just finished, even in a repeated row.
            if not (leaving_end or step.id == last_id or skip(step)):
                self._backtrack_from = origin
                return step
            leaving_end = False
            last_id = None
        self._last_forward_step_id = None
        return None

    def cancel_step(self) -> None:
        if self._backtrack_from is not None:
            self.index, self.completed_in_step = self._backtrack_from
            self._backtrack_from = None

    @property
    def remaining_battles(self) -> int:
        battles = sum(step.count if step.type == "random_encounter" else int(step.type == "event_battle")
                      for step in self.dungeon.steps[self.index:])
        if self.current and self.current.type == "random_encounter":
            battles -= self.completed_in_step
        return battles

    def complete(self, *, skipped: bool = False) -> None:
        if self._backtrack_from is not None:
            # The next forward step is the one we just crossed in reverse.
            self._backtrack_from = None
            self._last_forward_step_id = None
            return
        step = self.current
        if step is None:
            raise RuntimeError("dungeon is already finished")
        self.completed_in_step += 1
        if self.completed_in_step == step.count:
            self.index += 1
            self.completed_in_step = 0
        self._last_forward_step_id = None if skipped or self.current is None else step.id

    def warp(self) -> None:
        step = self.current
        if step is None or step.type != "warp" or step.target_step_id == FIELD_WARP_TARGET:
            raise RuntimeError("dungeon is not at an internal warp step")
        self.index = next(index for index, target in enumerate(self.dungeon.steps)
                          if target.id == step.target_step_id)
        self.completed_in_step = step.target_battle - 1
        self._backtrack_from = None
        self._last_forward_step_id = None

    def activate_fade(self) -> bool:
        if self.fade_active:
            return False
        self.fade_active = True
        return True

    def skip_random_battle(self) -> bool:
        return bool(self.current and self.current.type in ("random_encounter", "chaos_cave")
                    and self.fade_active and self.random.randrange(2) == 0)
