"""Outdoor roads, paired entrances and saved playthrough positions."""

import unittest

from tools._bootstrap import APP_ROOT as _APP_ROOT
from resources.playthrough import normalize_playthrough_source, parse_playthrough


def sample_field():
    locations = ["fairy_village", "forest_halwell", "forest_izayoi", "village"]
    return {
        "format_version": 2,
        "locations": [{"id": key, "name": key} for key in locations],
        "connections": [{"ends": locations[:2]}, {"ends": locations[2:]}],
        "passages": [locations[1:3]],
        "menu": [
            {"id": "town", "type": "simple_event", "location_id": "fairy_village", "target_id": "visit.town",
             "teleport_enabled": True},
            {"id": "west", "type": "dungeon", "location_id": locations[1], "target_id": "trial"},
            {"id": "east", "type": "dungeon", "location_id": locations[2], "target_id": "trial"},
            {"id": "village", "type": "simple_event", "location_id": "village", "target_id": "visit.town",
             "teleport_enabled": True},
        ],
        "events": [{"id": "visit.town", "name": "街に入る", "commands": []}],
    }


class PlaythroughTravelTest(unittest.TestCase):
    def test_start_is_fixed_even_if_old_editor_data_names_another_location(self):
        data = sample_field()
        data["start_location_id"] = "village"
        self.assertNotIn("start_location_id", normalize_playthrough_source(data))
        self.assertEqual(parse_playthrough(data).travel.start, "fairy_village")
        data["locations"].pop(0)
        with self.assertRaisesRegex(ValueError, "妖精の里"):
            parse_playthrough(data)

    def test_only_neighbors_matching_conditions_and_local_operations(self):
        data = sample_field()
        data["locations"][0]["pass_through"] = True
        data["menu"][0]["condition"] = {"type": "flag_set", "flag_id": "test.story"}
        data["menu"].append({**data["menu"][0], "id": "harbor", "local_only": True})
        data["menu"][1]["condition"] = {"type": "flag_set", "flag_id": "test.open"}
        catalog = parse_playthrough(data)

        def ids(current, *flags):
            return [(e.id, e.type) for e in catalog.field_entries(
                current, lambda c: c is None or c["flag_id"] in flags)]

        self.assertEqual(ids("fairy_village", "test.story"), [("town", "simple_event"), ("harbor", "simple_event")])
        self.assertEqual(ids("fairy_village", "test.open"), [("west", "dungeon")])
        self.assertEqual(ids("forest_halwell", "test.open"), [("west", "dungeon"), ("fairy_village", "walk")])
        self.assertEqual(ids("forest_halwell", "test.open", "test.story"),
                         [("town", "simple_event"), ("west", "dungeon")])

    def test_roads_only_connect_locations_and_cannot_have_conditions(self):
        data = sample_field()
        data["connections"][0]["condition"] = {"type": "flag_set", "flag_id": "test.open"}
        with self.assertRaisesRegex(ValueError, "ends"):
            parse_playthrough(data)

    def test_paired_passage_must_be_crossed_to_move_between_town_and_tower(self):
        data = sample_field()
        data["menu"][1]["condition"] = {"type": "flag_set", "flag_id": "test.open"}
        data["menu"][-1] = {"id": "tower", "type": "dungeon", "target_id": "tower", "location_id": "village"}
        catalog = parse_playthrough(data)

        def options(location, unlocked=True):
            return [entry.id for entry in catalog.field_entries(location, lambda c: c is None or unlocked)]

        self.assertEqual(options("fairy_village", False), ["town"])
        self.assertEqual(options("fairy_village"), ["town", "west"])
        for entrance, opposite, local in (
            ("forest_halwell", "forest_izayoi", ["town", "west"]),
            ("forest_izayoi", "forest_halwell", ["east", "tower"]),
        ):
            self.assertEqual(options(entrance), local)
            self.assertEqual(catalog.travel.exit_location(entrance, False), entrance)
            self.assertEqual(catalog.travel.exit_location(entrance, True), opposite)
        self.assertEqual(options("village"), ["east", "tower"])

    def test_map_coordinates_allow_edges_and_check_location_and_entry_bounds(self):
        data = sample_field()
        data["locations"][0]["map_point"] = [0, 143]
        data["menu"][0]["map_point"] = [255, 0]
        catalog = parse_playthrough(data)
        self.assertEqual(catalog.travel.locations["fairy_village"].map_point, (0, 143))
        self.assertEqual(catalog.entries[0].map_point, (255, 0))
        for record in (data["locations"][0], data["menu"][0]):
            for point in ([256, 0], [0, 144], [-1, 0], [True, 10], [1], [1, None]):
                with self.subTest(point=point), self.assertRaisesRegex(ValueError, "地図座標"):
                    record["map_point"] = point
                    parse_playthrough(data)
            record["map_point"] = [0, 0]

    def test_closed_mouth_accepts_forced_arrival_but_no_normal_entry_or_crossing(self):
        data = sample_field()
        data["locations"][2]["arrival_only"] = True
        catalog = parse_playthrough(data)
        self.assertEqual(catalog.travel.exit_location("forest_halwell", True), "forest_halwell")
        for current in ("forest_izayoi", "village"):
            self.assertEqual([e.id for e in catalog.field_entries(current, lambda _: True)], ["village"])

    def test_saved_location_must_exist_and_match_the_dungeon(self):
        catalog = parse_playthrough(sample_field())
        catalog.validate_saved_location("fairy_village", None)
        for entrance in ("forest_halwell", "forest_izayoi"):
            catalog.validate_saved_location(entrance, "trial")
        for location, dungeon in ((None, None), (None, "trial"), ("deleted", None), ("fairy_village", "trial")):
            with self.subTest(location=location, dungeon=dungeon), self.assertRaises(ValueError):
                catalog.validate_saved_location(location, dungeon)

    def test_bad_roads_passages_and_nested_references_are_rejected(self):
        for key, record in [
            ("connections", {"ends": ["fairy_village", "fairy_village"]}), ("connections", {"ends": ["forest_halwell", "fairy_village"]}),
            ("connections", {"ends": ["fairy_village", "missing"]}), ("connections", {"ends": ["forest_halwell", "forest_izayoi"]}),
            ("passages", ["fairy_village", "village"]), ("passages", ["forest_izayoi", "forest_halwell"]),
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
