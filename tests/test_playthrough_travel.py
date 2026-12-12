"""Outdoor roads, paired entrances and saved playthrough positions."""

import unittest

from tools._bootstrap import APP_ROOT as _APP_ROOT
from resources.playthrough import parse_playthrough


def sample_field():
    locations = ["town", "forest_halwell", "forest_izayoi", "village"]
    return {
        "format_version": 2, "start_location_id": "town",
        "locations": [{"id": key, "name": key} for key in locations],
        "connections": [{"ends": locations[:2]}, {"ends": locations[2:]}],
        "passages": [locations[1:3]],
        "menu": [
            {"id": "town", "type": "simple_event", "location_id": "town", "target_id": "visit.town",
             "teleport_enabled": True},
            {"id": "west", "type": "dungeon", "location_id": locations[1], "target_id": "trial"},
            {"id": "east", "type": "dungeon", "location_id": locations[2], "target_id": "trial"},
            {"id": "village", "type": "simple_event", "location_id": "village", "target_id": "visit.town",
             "teleport_enabled": True},
        ],
        "events": [{"id": "visit.town", "name": "街に入る", "commands": []}],
    }


class PlaythroughTravelTest(unittest.TestCase):
    def test_only_neighbors_matching_conditions_and_local_operations(self):
        data = sample_field()
        data["locations"][0]["pass_through"] = True
        data["menu"][0]["condition"] = {"type": "flag_set", "flag_id": "test.story"}
        data["menu"].append({**data["menu"][0], "id": "harbor", "local_only": True})
        data["connections"][0]["condition"] = {"type": "flag_set", "flag_id": "test.road"}
        catalog = parse_playthrough(data)

        def ids(current, *flags):
            return [(e.id, e.type) for e in catalog.field_entries(
                current, lambda c: c is None or c["flag_id"] in flags)]

        self.assertEqual(ids("town", "test.story"), [("town", "simple_event"), ("harbor", "simple_event")])
        self.assertEqual(ids("town", "test.road"), [("west", "dungeon")])
        self.assertEqual(ids("forest_halwell", "test.road"), [("west", "dungeon"), ("town", "walk")])
        self.assertEqual(ids("forest_halwell", "test.road", "test.story"),
                         [("town", "simple_event"), ("west", "dungeon")])

    def test_closed_mouth_accepts_forced_arrival_but_no_normal_entry_or_crossing(self):
        data = sample_field()
        data["locations"][2]["arrival_only"] = True
        catalog = parse_playthrough(data)
        self.assertEqual(catalog.travel.exit_location("forest_halwell", True), "forest_halwell")
        for current in ("forest_izayoi", "village"):
            self.assertEqual([e.id for e in catalog.field_entries(current, lambda _: True)], ["village"])

    def test_saved_location_must_exist_and_match_the_dungeon(self):
        catalog = parse_playthrough(sample_field())
        catalog.validate_saved_location("town", None)
        for entrance in ("forest_halwell", "forest_izayoi"):
            catalog.validate_saved_location(entrance, "trial")
        for location, dungeon in ((None, None), (None, "trial"), ("deleted", None), ("town", "trial")):
            with self.subTest(location=location, dungeon=dungeon), self.assertRaises(ValueError):
                catalog.validate_saved_location(location, dungeon)

    def test_bad_roads_passages_and_nested_references_are_rejected(self):
        for key, record in [
            ("connections", {"ends": ["town", "town"]}), ("connections", {"ends": ["forest_halwell", "town"]}),
            ("connections", {"ends": ["town", "missing"]}), ("connections", {"ends": ["forest_halwell", "forest_izayoi"]}),
            ("passages", ["town", "village"]), ("passages", ["forest_izayoi", "forest_halwell"]),
            ("events", {"id": "visit.invalid", "name": "移動", "commands": [
                {"command": "branch", "condition": {"type": "playthrough_location", "location_id": "deleted"},
                 "then": [], "else": []}]}),
            ("events", {"id": "visit.invalid", "name": "移動", "commands": [
                {"command": "force_field_move", "location_id": "deleted"}]}),
        ]:
            with self.subTest(key=key, record=record):
                data = sample_field()
                data[key].append(record)
                with self.assertRaises(ValueError):
                    parse_playthrough(data)
