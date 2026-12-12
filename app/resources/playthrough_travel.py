"""The outdoor roads and paired dungeon entrances of the playthrough field."""

from dataclasses import dataclass
from typing import ClassVar, Mapping

from .events import LOCAL_ID_PATTERN, _condition_is_valid, _freeze


@dataclass(frozen=True)
class FieldLocation:
    name: str
    pass_through: bool
    arrival_only: bool
    map_point: tuple[int, int] | None


@dataclass
class PlaythroughTravel:
    start: ClassVar[str] = "fairy_village"
    locations: dict[str, FieldLocation]
    roads: dict[str, dict[str, Mapping | None]]
    opposite: dict[str, str]

    def exit_location(self, entrance, completed):
        other = self.opposite.get(entrance)
        if completed and other and not self.locations[other].arrival_only:
            return other
        return entrance


def _ends(value, locations, label):
    if (not isinstance(value, list) or len(value) != 2 or value[0] == value[1]
            or not all(isinstance(key, str) and key in locations for key in value)):
        raise ValueError(f"{label}: 異なる登録済み地点を2つ指定してください。")
    return value


def read_map_point(row: dict) -> tuple[int, int] | None:
    if "map_point" not in row:
        return None
    point = row["map_point"]
    if (not isinstance(point, list) or len(point) != 2 or not all(type(n) is int for n in point)
            or not (0 <= point[0] < 256 and 0 <= point[1] < 144)):
        raise ValueError(f"{row.get('id')}: 地図座標はX=0〜255、Y=0〜143の整数で指定してください。")
    return tuple(point)


def parse_travel(data, entries):
    locations = {}
    if not all(isinstance(data[key], list) for key in ("locations", "connections", "passages")):
        raise ValueError("locations・connections・passagesは配列で指定してください。")
    for row in data["locations"]:
        if (not isinstance(row, dict) or set(row) - {"id", "name", "pass_through", "arrival_only", "map_point"}
                or not isinstance(row.get("id"), str) or not LOCAL_ID_PATTERN.fullmatch(row["id"])
                or row["id"] in locations or not isinstance(row.get("name"), str)
                or not row["name"].strip() or len(row["name"]) > 24 or row["name"].splitlines() != [row["name"]]
                or any(type(row[key]) is not bool for key in ("pass_through", "arrival_only") if key in row)):
            raise ValueError(f"地点のID・名前・設定を確認してください: {row}")
        locations[row["id"]] = FieldLocation(
            row["name"], row.get("pass_through", False), row.get("arrival_only", False), read_map_point(row),
        )
    if PlaythroughTravel.start not in locations:
        raise ValueError("開始地点「妖精の里」(fairy_village) が地点一覧にありません。")
    dungeon_targets = {key: [] for key in locations}
    for entry in entries:
        if entry.location_id not in locations:
            raise ValueError(f"{entry.id}: 未登録の所属地点です。")
        if entry.type == "dungeon":
            dungeon_targets[entry.location_id].append(entry.target_id)
    roads = {key: {} for key in locations}
    for row in data["connections"]:
        if not isinstance(row, dict) or set(row) - {"ends", "condition"}:
            raise ValueError("隣接する行き先の設定を確認してください。")
        a, b = _ends(row.get("ends"), locations, "隣接する行き先")
        if b in roads[a] or ("condition" in row and not _condition_is_valid(row["condition"], simple=True)):
            raise ValueError(f"{a} ↔ {b}: 道の重複または通行条件を確認してください。")
        roads[a][b] = roads[b][a] = _freeze(row.get("condition"))
    opposite = {}
    for pair in data["passages"]:
        a, b = _ends(pair, locations, "反対側の出入口")
        if (a in opposite or b in opposite or b in roads[a] or len(dungeon_targets[a]) != 1
                or dungeon_targets[a] != dungeon_targets[b]):
            raise ValueError(f"{a} ↔ {b}: 同一ダンジョンの出入口を一組だけ指定し、外の道を解除してください。")
        opposite[a], opposite[b] = b, a
    return PlaythroughTravel(locations, roads, opposite)


def validate_location_references(value, locations):
    if isinstance(value, dict):
        if "location_id" in value and value["location_id"] not in locations:
            raise ValueError(f"未登録の地点です: {value['location_id']}")
        for child in value.values():
            validate_location_references(child, locations)
    elif isinstance(value, list):
        for child in value:
            validate_location_references(child, locations)
