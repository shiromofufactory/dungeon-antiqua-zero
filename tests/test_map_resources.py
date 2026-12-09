from __future__ import annotations

from dataclasses import replace
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app.resources.maps import (
    MapCell, MapConditionalCell, MapDestination, MapObjectCellEffect,
    MapResourceError, MapResources, MapVisibilityCondition,
)


class FakeImage:
    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.data = bytearray(width * height)

    def data_ptr(self) -> bytearray:
        return self.data


class FakePyxel:
    def __init__(self) -> None:
        self.images: list[FakeImage] = []

    def Image(self, width: int, height: int) -> FakeImage:
        image = FakeImage(width, height)
        self.images.append(image)
        return image


class MapResourcesTest(unittest.TestCase):
    def test_hidden_border_stays_blocked_with_conditional_passable_overrides(self) -> None:
        loaded = MapResources(self.maps_dir, pyxel_api=FakePyxel()).map("test_map")
        override = MapConditionalCell(
            True, (MapObjectCellEffect("bridge", "passable_override", False),),
        )
        for profile in ("world", "town", "dungeon"):
            map_data = replace(
                loaded, profile=profile, width=5, height=5,
                collision_rows=("00000",) * 5,
                conditional_cells={(x, y): override for y in range(5) for x in range(5)},
                object_conditions={"bridge": MapVisibilityCondition("story.bridge", True)},
            )
            for flags in ((), ("story.bridge",)):
                for y in range(5):
                    for x in range(5):
                        with self.subTest(profile=profile, flags=flags, position=(x, y)):
                            border = x in (0, 4) or y in (0, 4)
                            self.assertEqual(
                                map_data.is_blocked(x, y, event_flags=flags),
                                border or not flags,
                            )
                            self.assertEqual(
                                map_data.is_blocked(x, y, event_flags=flags, allow_hidden_border=True),
                                not flags,
                            )
            for position in ((-1, 0), (0, -1), (5, 0), (0, 5)):
                self.assertTrue(map_data.is_blocked(*position, allow_hidden_border=True))

    def setUp(self) -> None:
        self.temporary = TemporaryDirectory()
        self.maps_dir = Path(self.temporary.name)
        self.atlas = bytes([0] * (32 * 16))
        (self.maps_dir / "test_map.bin").write_bytes(self.atlas)
        self.runtime = {
            "format_version": 9,
            "map_id": "test_map",
            "profile": "world",
            "tileset_id": "worldmap",
            "bgm_id": "da3-field",
            "tile_size": 16,
            "size": [2, 2],
            "atlas": {
                "file": "test_map.bin",
                "pixel_format": "pyxel-palette-index-u8",
                "width": 32,
                "height": 16,
                "columns": 2,
                "tile_count": 2,
                "sha256": hashlib.sha256(self.atlas).hexdigest(),
            },
            "ground_tiles": [0, 0, 0, 0],
            "object_tiles": [
                {
                    "instance_id": "tree_1",
                    "definition_id": "tree",
                    "position": [1, 1],
                    "draw_group": "object",
                    "order": 0,
                    "sort_y": 1,
                    "tile": 1,
                }
            ],
            "animations": [
                {
                    "target": "ground",
                    "index": 0,
                    "frames": [
                        {"duration": 2, "tile": 0},
                        {"duration": 3, "tile": 1},
                    ],
                }
            ],
            "collision_rows": ["10", "01"],
            "interact_through_rows": ["00", "10"],
            "sites": [
                {
                    "id": "sample_town",
                    "name_text_key": "location.sample_town",
                    "entrance_cells": [[1, 0]],
                    "destination": {
                        "map_id": "sample_town",
                        "arrival_id": "from_world",
                    },
                }
            ],
            "arrival_points": [
                {
                    "id": "from_world",
                    "position": [1, 0],
                    "facing": "left",
                    "teleport_enabled": True,
                    "site_id": "sample_town",
                }
            ],
            "actors": [
                {
                    "id": "elder",
                    "position": [0, 1],
                    "kind": "stationary",
                    "sprite_index": 0,
                    "sprite_source": "pc",
                    "facing": "down",
                    "floating": True,
                },
                {
                    "id": "entrance_potion",
                    "position": [1, 0],
                    "kind": "treasure",
                    "contents": {"type": "item", "item_key": "POTION"},
                }
            ],
            "event_triggers": [
                {
                    "id": "sign",
                    "event_id": "sample.sign",
                    "activations": ["touch"],
                    "target": {"kind": "cells", "cells": [[1, 0]]},
                },
                {
                    "id": "elder_talk",
                    "event_id": "sample.elder_talk",
                    "activations": ["touch", "interact"],
                    "target": {
                        "kind": "actor",
                        "actor_id": "elder",
                        "offsets": [[0, 0]],
                    },
                },
            ],
        }
        self._write_runtime()
        self.pyxel = FakePyxel()

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def _write_runtime(self) -> None:
        (self.maps_dir / "test_map.json").write_text(
            json.dumps(self.runtime),
            encoding="utf-8",
        )

    def test_loads_area_parent_and_supports_legacy_area_ids(self) -> None:
        self.runtime["area_parent_id"] = "parent_dungeon"
        self._write_runtime()
        loaded = MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")
        self.assertEqual(loaded.area_parent_id, "parent_dungeon")

        self.runtime.pop("area_parent_id")
        self.runtime["map_id"] = "parent_dungeon_area_first"
        (self.maps_dir / "parent_dungeon_area_first.json").write_text(
            json.dumps(self.runtime), encoding="utf-8",
        )
        loaded = MapResources(self.maps_dir, pyxel_api=self.pyxel).map(
            "parent_dungeon_area_first"
        )
        self.assertEqual(loaded.area_parent_id, "parent_dungeon")

    def test_rejects_invalid_or_self_referencing_area_parent(self) -> None:
        for parent in ("test_map", "Invalid Parent", 123):
            with self.subTest(parent=parent):
                self.runtime["area_parent_id"] = parent
                self._write_runtime()
                with self.assertRaises(MapResourceError):
                    MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")

    def test_actor_visibility_filters_triggers_using_live_flags_and_positions(self) -> None:
        self.runtime["actors"][0]["visibility_condition"] = {"flag_id": "story.open", "value": False}
        self._write_runtime()
        loaded = MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")
        flags = set()
        positions = {"elder": MapCell(0, 1)}
        self.assertTrue(loaded.is_actor_visible("elder", flags))
        self.assertTrue(loaded.is_actor_visible("entrance_potion", flags))
        self.assertEqual(loaded.event_trigger_at("interact", 0, 1, actor_positions=positions, event_flags=flags).id, "elder_talk")
        flags.add("story.open")
        self.assertFalse(loaded.is_actor_visible("elder", flags))
        self.assertIsNone(loaded.event_trigger_at("interact", 0, 1, actor_positions=positions, event_flags=flags))
        flags.clear()
        positions["elder"] = MapCell(1, 1)
        self.assertIsNone(loaded.event_trigger_at("interact", 0, 1, actor_positions=positions, event_flags=flags))
        self.assertIsNotNone(loaded.event_trigger_at("interact", 1, 1, actor_positions=positions, event_flags=flags))

    def test_rejects_invalid_actor_visibility_conditions(self) -> None:
        for condition in (None, {}, {"flag_id": "story.open", "value": 1}, {"flag_id": "Bad", "value": False}, {"flag_id": "story.open", "value": True, "conditions": []}):
            with self.subTest(condition=condition):
                self.runtime["actors"][0]["visibility_condition"] = condition
                self._write_runtime()
                with self.assertRaisesRegex(MapResourceError, r"actors\[0\].visibility_condition"):
                    MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")

    def test_rejects_invalid_visibility_conditions_and_cell_effects(self) -> None:
        for condition in (None, {}, {"flag_id": "story.open", "value": 1}, {"flag_id": "Bad", "value": False}, {"flag_id": "story.open", "value": True, "conditions": []}):
            with self.subTest(condition=condition):
                self.runtime["object_conditions"] = {"tree_1": condition}
                self._write_runtime()
                with self.assertRaises(MapResourceError):
                    MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")
        self.runtime["object_conditions"] = {"tree_1": {"flag_id": "story.open", "value": True}}
        self.runtime["conditional_cells"] = [{"position": [1, 1], "ground_blocked": False, "objects": [{"instance_id": "tree_1", "collision": "invalid", "interact_through": False}]}]
        self._write_runtime()
        with self.assertRaises(MapResourceError):
            MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")

    def test_preview_names_use_site_destinations_and_area_parents_without_atlases(self) -> None:
        resources = MapResources(self.maps_dir, pyxel_api=self.pyxel)
        world = resources.map("test_map")
        for map_id, runtime in (
            ("town_floor", {"area_parent_id": "sample_town"}),
            ("sample_town_area_previous", {}),
            ("unknown_floor", {"area_parent_id": "unknown_dungeon"}),
            ("broken_map", []),
        ):
            (self.maps_dir / f"{map_id}.json").write_text(json.dumps(runtime))
        (self.maps_dir / "bad_json.json").write_text("{")

        keys = resources.location_text_keys(world)

        self.assertEqual(keys["test_map"], "location.worldmap")
        self.assertEqual(keys["sample_town"], "location.sample_town")
        self.assertEqual(keys["town_floor"], "location.sample_town")
        self.assertEqual(keys["sample_town_area_previous"], "location.sample_town")
        self.assertEqual(keys["unknown_floor"], "location.unknown_dungeon")
        self.assertNotIn("broken_map", keys)
        self.assertNotIn("bad_json", keys)
        self.assertEqual(len(self.pyxel.images), 1)

    def test_loads_atlas_collision_objects_and_animation(self) -> None:
        resources = MapResources(self.maps_dir, pyxel_api=self.pyxel)

        map_data = resources.map("test_map")

        self.assertEqual((map_data.width, map_data.height), (2, 2))
        self.assertEqual(map_data.bgm_id, "da3-field")
        self.assertEqual(map_data.ground_tiles, (0, 0, 0, 0))
        self.assertEqual(len(map_data.object_tiles), 1)
        self.assertEqual(
            (map_data.object_tiles[0].x, map_data.object_tiles[0].y),
            (1, 1),
        )
        self.assertTrue(map_data.is_blocked(0, 0))
        self.assertTrue(map_data.is_blocked(1, 0))
        self.assertTrue(map_data.is_blocked(-1, 0))
        self.assertFalse(map_data.allows_interaction_through(0, 0))
        self.assertTrue(map_data.allows_interaction_through(0, 1))
        self.assertFalse(map_data.allows_interaction_through(-1, 1))
        self.assertEqual(map_data.sites[0].id, "sample_town")
        self.assertEqual(map_data.sites[0].entrance_cells, (MapCell(1, 0),))
        self.assertEqual(map_data.sites[0].destination.arrival_id, "from_world")
        self.assertEqual(map_data.arrival_points[0].position, MapCell(1, 0))
        self.assertEqual(map_data.arrival_points[0].facing, "left")
        self.assertTrue(map_data.arrival_points[0].teleport_enabled)
        self.assertEqual(map_data.arrival_points[0].site_id, "sample_town")
        self.assertEqual(
            resources.teleport_destination("sample_town"),
            MapDestination("test_map", "from_world"),
        )
        self.assertIs(map_data.arrival_point("from_world"), map_data.arrival_points[0])
        self.assertEqual(map_data.actors[0].id, "elder")
        self.assertEqual(map_data.actors[0].kind, "stationary")
        self.assertEqual(map_data.actors[0].sprite_index, 0)
        self.assertEqual(map_data.actors[0].sprite_source, "pc")
        self.assertTrue(map_data.actors[0].floating)
        self.assertEqual(map_data.actors[1].kind, "treasure")
        self.assertEqual(map_data.actors[1].contents.type, "item")
        self.assertEqual(map_data.actors[1].contents.item_key, "POTION")
        self.assertEqual(map_data.actors[1].sprite_source, "npc")
        self.assertFalse(map_data.actors[1].floating)
        self.assertEqual(
            map_data.event_trigger_at("touch", 1, 0).event_id,
            "sample.sign",
        )
        self.assertEqual(
            map_data.event_trigger_at(
                "touch",
                0,
                1,
                actor_positions={"elder": MapCell(0, 1)},
            ).event_id,
            "sample.elder_talk",
        )
        self.assertEqual(
            [map_data.ground_tile_at(0, frame) for frame in range(6)],
            [0, 0, 1, 1, 1, 0],
        )
        self.assertEqual(self.pyxel.images[0].data, self.atlas)
        self.assertIs(resources.map("test_map"), map_data)
        self.assertEqual(len(self.pyxel.images), 1)

    def test_rejects_hash_mismatch_and_invalid_runtime_shapes(self) -> None:
        self.runtime["atlas"]["sha256"] = "0" * 64
        self._write_runtime()
        with self.assertRaisesRegex(MapResourceError, "SHA-256"):
            MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")

        self.runtime["atlas"]["sha256"] = hashlib.sha256(self.atlas).hexdigest()
        self.runtime["collision_rows"] = ["10"]
        self._write_runtime()
        with self.assertRaisesRegex(MapResourceError, "collision_rows"):
            MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")

        self.runtime["collision_rows"] = ["10", "01"]
        self.runtime["interact_through_rows"] = ["00"]
        self._write_runtime()
        with self.assertRaisesRegex(MapResourceError, "interact_through_rows"):
            MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")

    def test_loads_and_validates_dungeon_random_encounter_settings(self) -> None:
        self.runtime["profile"] = "dungeon"
        self.runtime["random_encounter"] = {
            "monster_level": "dynamic",
            "danger": "low",
            "polarity": "neutral",
            "allow_demons": True,
            "allow_humans": True,
            "allow_giants": True,
            "allow_large_animals": True,
        }
        self._write_runtime()

        loaded = MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")

        self.assertEqual(loaded.random_encounter.monster_level, "dynamic")
        self.assertEqual(loaded.random_encounter.danger, "low")
        self.assertEqual(loaded.random_encounter.polarity, "neutral")
        self.assertTrue(loaded.random_encounter.allow_demons)
        self.assertTrue(loaded.random_encounter.enabled)
        self.assertFalse(loaded.random_encounter.escape_disabled)

        self.runtime["random_encounter"]["enabled"] = False
        self._write_runtime()
        loaded = MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")
        self.assertFalse(loaded.random_encounter.enabled)
        self.assertEqual(loaded.random_encounter.monster_level, "dynamic")
        for enabled in (0, "false", None):
            with self.subTest(enabled=enabled):
                self.runtime["random_encounter"]["enabled"] = enabled
                self._write_runtime()
                with self.assertRaisesRegex(MapResourceError, "random_encounter.enabled"):
                    MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")
        self.runtime["random_encounter"]["enabled"] = True
        self.runtime["random_encounter"]["escape_disabled"] = True

        self.runtime["random_encounter"].update(
            {"monster_level": 9, "danger": "high", "polarity": "yin"}
        )
        self.runtime["random_encounter"]["allow_humans"] = False
        self._write_runtime()
        loaded = MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")
        self.assertEqual(loaded.random_encounter.monster_level, 9)
        self.assertEqual(loaded.random_encounter.danger, "high")
        self.assertEqual(loaded.random_encounter.polarity, "yin")
        self.assertFalse(loaded.random_encounter.allow_humans)
        self.assertTrue(loaded.random_encounter.escape_disabled)

        for escape_disabled in (0, "true", None):
            with self.subTest(escape_disabled=escape_disabled):
                self.runtime["random_encounter"]["escape_disabled"] = escape_disabled
                self._write_runtime()
                with self.assertRaisesRegex(MapResourceError, "random_encounter.escape_disabled"):
                    MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")
        self.runtime["random_encounter"]["escape_disabled"] = False

        self.runtime["random_encounter"]["monster_level"] = 10
        self._write_runtime()
        with self.assertRaisesRegex(MapResourceError, "monster_level"):
            MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")

        self.runtime["random_encounter"]["monster_level"] = 1
        self.runtime["random_encounter"]["allow_giants"] = 1
        self._write_runtime()
        with self.assertRaisesRegex(MapResourceError, "allow_giants"):
            MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")

    def test_accepts_depth_groups_and_rejects_unknown_object_draw_group(self) -> None:
        for draw_group in ("object_y_sorted", "object_foreground"):
            with self.subTest(draw_group=draw_group):
                self.runtime["object_tiles"][0]["draw_group"] = draw_group
                self._write_runtime()
                loaded = MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")
                self.assertEqual(loaded.object_tiles[0].draw_group, draw_group)

        self.runtime["object_tiles"][0]["draw_group"] = "unknown"
        self._write_runtime()
        with self.assertRaisesRegex(MapResourceError, "draw_group"):
            MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")

    def test_rejects_invalid_object_sort_y(self) -> None:
        for sort_y in (None, True, -1, 1.5):
            with self.subTest(sort_y=sort_y):
                self.runtime["object_tiles"][0]["sort_y"] = sort_y
                self._write_runtime()
                with self.assertRaisesRegex(MapResourceError, "sort_y"):
                    MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")

    def test_accepts_object_sort_y_beyond_map_for_a_clipped_object(self) -> None:
        self.runtime["object_tiles"][0]["sort_y"] = 3
        self._write_runtime()
        loaded = MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")
        self.assertEqual(loaded.object_tiles[0].sort_y, 3)

    def test_rejects_missing_and_unsafe_map_ids(self) -> None:
        resources = MapResources(self.maps_dir, pyxel_api=self.pyxel)
        with self.assertRaises(MapResourceError):
            resources.map("missing")
        for map_id in ("../test_map", "/test_map", "TestMap"):
            with self.subTest(map_id=map_id), self.assertRaises(ValueError):
                resources.map(map_id)

    def test_rejects_invalid_or_non_character_floating(self) -> None:
        self.runtime["actors"][0]["floating"] = "yes"
        self._write_runtime()
        with self.assertRaisesRegex(MapResourceError, "floating"):
            MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")

        self.runtime["actors"][0]["floating"] = True
        self.runtime["actors"][1]["floating"] = False
        self._write_runtime()
        with self.assertRaisesRegex(MapResourceError, "floating"):
            MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")

    def test_allows_actor_on_blocked_cell_and_rejects_overlapping_actors(self) -> None:
        self.runtime["actors"][0]["position"] = [0, 0]
        self._write_runtime()

        loaded = MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")

        self.assertEqual(loaded.actors[0].position, MapCell(0, 0))

        self.runtime["actors"][1]["position"] = [0, 0]
        self._write_runtime()
        with self.assertRaisesRegex(MapResourceError, "actorが重複"):
            MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")

    def test_requires_exact_actor_trigger_and_rejects_standalone_interact(self) -> None:
        self.runtime["event_triggers"] = self.runtime["event_triggers"][:1]
        self._write_runtime()
        with self.assertRaisesRegex(MapResourceError, "actor elder"):
            MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")

        self.runtime["event_triggers"][0]["activations"] = ["interact"]
        self._write_runtime()
        with self.assertRaisesRegex(MapResourceError, "actor target"):
            MapResources(self.maps_dir, pyxel_api=self.pyxel).map("test_map")


if __name__ == "__main__":
    unittest.main()
