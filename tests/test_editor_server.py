from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from PIL import Image

from app.event_flags import MYSTIC_ULTIMATE_UNSEALED
from scripts.map_pipeline import initial_worldmap_tileset, load_map_source, save_tileset
from tools.editor.server import create_server, make_handler
from tools.event_editor.server import EventEditorApplication
from tools.map_editor.server import MapEditorApplication
from tools.mapchip_metadata.server import MetadataApplication


class EditorServerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.content_root = self.root / "content"

        data_root = self.content_root / "data"
        data_root.mkdir(parents=True)
        (data_root / "characters.json").write_text("[]\n", encoding="utf-8")
        (data_root / "items.json").write_text("[]\n", encoding="utf-8")
        (data_root / "shops.json").write_text("[]\n", encoding="utf-8")
        (data_root / "monsters.json").write_text("[]\n", encoding="utf-8")

        events_root = self.content_root / "events"
        events_root.mkdir(parents=True)
        (events_root / "flags.json").write_text("[]\n", encoding="utf-8")
        (events_root / "messages.json").write_text("[]\n", encoding="utf-8")
        (events_root / "events.json").write_text(
            json.dumps(
                {
                    "format_version": 1,
                    "events": [{"id": "sample.talk", "commands": []}],
                }
            ),
            encoding="utf-8",
        )

        backgrounds = self.content_root / "images" / "background"
        backgrounds.mkdir(parents=True)
        Image.new("P", (256, 240)).save(backgrounds / "playthrough_hyudora.png")
        image_path = self.content_root / "images" / "mapchips" / "worldmap.png"
        image_path.parent.mkdir(parents=True)
        Image.new("RGBA", (64, 96), (0, 0, 0, 255)).save(image_path)
        actor_image_root = self.content_root / "images" / "actors"
        actor_image_root.mkdir(parents=True)
        Image.new("RGB", (48, 16), (255, 0, 128)).save(
            actor_image_root / "props.png"
        )
        Image.new("P", (96, 128), 1).save(
            actor_image_root / "characters.gif"
        )
        pc_image_root = self.content_root / "images" / "characters"
        pc_image_root.mkdir(parents=True)
        Image.new("P", (384, 384), 1).save(pc_image_root / "ch_walk.gif")
        face_image_root = self.content_root / "images" / "faces"
        face_image_root.mkdir(parents=True)
        Image.new("P", (128, 256), 1).save(face_image_root / "faces.png")
        save_tileset(
            self.content_root / "maps" / "tilesets" / "worldmap.json",
            initial_worldmap_tileset(),
        )
        palette_path = self.root / "palette.pyxpal"
        palette_path.write_text("000000\nFF0080\n", encoding="utf-8")

        app_root = self.root / "app"
        (app_root / "audio").mkdir(parents=True)
        (app_root / "audio" / "catalog.json").write_text(
            json.dumps(
                {
                    "format_version": 2,
                    "sound_effects": {
                        "confirm": {"sound": 9}
                    },
                }
            ),
            encoding="utf-8",
        )
        (app_root / "audio" / "da3-field.ogg").write_bytes(b"")
        self.map_application = MapEditorApplication(
            self.content_root,
            app_root / "maps",
            "test_world",
            "worldmap",
            "world",
            16,
            15,
            palette_path=palette_path,
            token="shared-token",
            audio_root=app_root / "audio",
        )
        self.event_application = EventEditorApplication(
            self.content_root,
            app_root / "events" / "events.json",
            token="shared-token",
            app_root=app_root,
        )
        self.metadata_application = MetadataApplication(
            self.content_root,
            "worldmap",
            token="shared-token",
            palette_path=palette_path,
            runtime_root=app_root / "maps",
        )
        self.server = create_server(
            self.map_application,
            self.event_application,
            self.metadata_application,
            0,
        )
        self.thread = threading.Thread(
            target=self.server.serve_forever, daemon=True
        )
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temporary.cleanup()

    def get_json(
        self, path: str, headers: dict[str, str] | None = None
    ) -> dict[str, object]:
        request = Request(f"{self.base_url}{path}", headers=headers or {})
        with urlopen(request, timeout=3) as response:
            return json.loads(response.read())

    def get_text(self, path: str) -> str:
        with urlopen(f"{self.base_url}{path}", timeout=3) as response:
            return response.read().decode("utf-8")

    def post_json(
        self, path: str, payload: object, token_header: str
    ) -> dict[str, object]:
        request = Request(
            f"{self.base_url}{path}",
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json", token_header: "shared-token"},
        )
        with urlopen(request, timeout=4) as response:
            return json.loads(response.read())

    def test_both_event_editors_save_only_the_character_for_skill_choice(self) -> None:
        data_root = self.content_root / "data"
        (data_root / "characters.json").write_text(json.dumps([
            {"name_en": "Fiora", "skills": []},
            {"name_en": "Cerion", "skills": ["Aim"]},
            {"name_en": "Alvan", "skills": ["Focus"]},
        ]), encoding="utf-8")
        for editor in ("event", "playthrough"):
            with self.subTest(editor=editor):
                base = f"/{editor}/api"
                document_url = f"{base}/document?token=shared-token"
                command = {"command": "add_skill", "character_key": "Fiora"}
                data = {"format_version": 1, "events": [{"id": "sample.learn", "commands": [command]}]}
                source_path = self.event_application.source_path
                if editor == "playthrough":
                    data["events"][0]["name"] = "スキル習得"
                    data["menu"] = []
                    source_path = self.event_application.app_root / "debug" / "playthrough.json"
                def save():
                    return self.post_json(f"{base}/save", {"data": data}, "X-Event-Editor-Token")

                self.assertTrue(save()["saved"])
                command.update(character_key="Cerion", skill_key="Hide")
                source_path.write_text(json.dumps(data), encoding="utf-8")
                normalized = self.get_json(document_url)["data"]["events"][0]["commands"][0]
                self.assertEqual(normalized, {"command": "add_skill", "character_key": "Cerion"})
                self.assertTrue(save()["saved"])
                persisted = json.loads(source_path.read_text(encoding="utf-8"))["events"][0]["commands"][0]
                self.assertEqual(persisted, normalized)
                command["character_key"] = "Alvan"
                saved = save()
                self.assertTrue(saved["saved"])
                self.assertIn("invalid_skill_character", {item["code"] for item in saved["diagnostics"]})

    def test_fixing_playthrough_rebuilds_blocked_events_and_messages(self):
        editor = self.event_application
        header = "X-Event-Editor-Token"
        command = {"command": "message", "message_id": "sample.missing"}
        data = {"format_version": 1, "menu": [], "events": [
            {"id": "sample.visit", "name": "訪問", "commands": [command]},
        ]}

        def save_playthrough():
            return self.post_json("/playthrough/api/save", {"data": data}, header)

        self.assertFalse(save_playthrough()["generated"])
        messages = [{"message_id": "sample.new", "text_ja": ["新規"], "text_en": [], "text_zhcn": []}]
        main = {"format_version": 1, "events": [{"id": "sample.new_event", "commands": []}]}
        blocked = self.post_json("/event/api/save", {"data": main, "messages": messages}, header)
        self.assertTrue(blocked["saved"])
        self.assertFalse(blocked["generated"])
        self.assertIn("unknown_message", {item["code"] for item in blocked["diagnostics"]})
        self.assertFalse(editor.runtime_messages_path.exists())

        command["message_id"] = "sample.new"
        result = save_playthrough()
        self.assertTrue(result["generated"], result["diagnostics"])
        self.assertEqual(json.loads(editor.runtime_messages_path.read_text()), messages)
        self.assertIn("sample.new_event", json.loads(editor.runtime_path.read_text())["events"])

    def test_dungeon_save_rebuilds_events_only_when_main_messages_are_valid(self):
        editor = self.event_application
        source = self.content_root / "events" / "messages.json"

        def save_dungeons():
            return self.post_json("/dungeon/api/save", {
                "data": {"format_version": 1, "dungeons": []},
            }, "X-Dungeon-Editor-Token")

        self.assertTrue(save_dungeons()["generated"])
        original = editor.runtime_messages_path.read_bytes()
        source.write_text('[{"message_id": "invalid"}]', encoding="utf-8")
        result = save_dungeons()
        self.assertTrue(result["saved"])
        self.assertFalse(result["generated"])
        self.assertTrue(result["diagnostics"])
        self.assertEqual(editor.runtime_messages_path.read_bytes(), original)

    def test_playthrough_message_references_use_main_event_catalog(self):
        messages = [{"message_id": "sample.welcome", "text_ja": ["ようこそ"], "text_en": [], "text_zhcn": []}]
        source = self.content_root / "events" / "messages.json"
        source.write_text(json.dumps(messages), encoding="utf-8")
        command = {"command": "message", "message_id": "sample.welcome"}
        data = {"format_version": 1, "menu": [], "events": [
            {"id": "sample.visit", "name": "訪問", "commands": [command]},
        ]}

        def diagnostics():
            result = self.post_json("/playthrough/api/save", {"data": data}, "X-Event-Editor-Token")
            return {item["code"] for item in result["diagnostics"]}

        self.assertEqual(diagnostics(), set())
        document = self.get_json("/playthrough/api/document?token=shared-token")
        self.assertEqual(document["messages"], messages)
        self.assertEqual(document["face_sheet"], self.get_json(
            "/event/api/document?token=shared-token"
        )["face_sheet"])
        self.assertEqual(document["data"], data)
        command["text_ja"] = ["重複"]
        self.assertIn("unknown_field", diagnostics())
        del command["text_ja"]
        command["message_id"] = "sample.missing"
        self.assertIn("unknown_message", diagnostics())
        self.assertEqual(json.loads(source.read_text(encoding="utf-8")), messages)

    def test_playthrough_editor_saves_separate_data_and_validates_dungeon_references(self):
        self.assertIn('data-list-tab="menu"', self.get_text("/playthrough/"))
        base = "/playthrough/api"
        save = f"{base}/save"
        headers = "X-Event-Editor-Token"
        original_events = self.event_application.source_path.read_bytes()
        dungeon = {"id": "trial", "name": "試行", "bgm_id": "da3-field", "steps": []}
        dungeon_data = {"format_version": 1, "dungeons": [dungeon]}
        self.assertTrue(self.post_json("/dungeon/api/save", {"data": dungeon_data}, "X-Dungeon-Editor-Token")["saved"])
        playthrough = {
            "format_version": 1,
            "events": [{"id": "trial.intro", "name": "出発の案内", "commands": [
                {"command": "message", "text_ja": ["出発します。"]},
                {"command": "set_monster_level", "level": 4},
                {"command": "clear_flag", "flag_id": MYSTIC_ULTIMATE_UNSEALED},
                {"command": "force_field_move"},
            ]}],
            "menu": [{"id": "go", "type": "dungeon", "target_id": "trial",
                      "condition": {"type": "all", "conditions": [
                          {"type": "launch_mode", "mode": "playthrough"},
                          {"type": "not", "condition": {"type": "any_member_dead"}},
                      ]}}],
        }
        self.assertTrue(self.post_json(save, {"data": playthrough}, headers)["saved"])
        self.assertEqual(self.event_application.source_path.read_bytes(), original_events)
        loaded = self.get_json(f"{base}/document?token=shared-token")
        self.assertEqual(loaded["data"], playthrough)
        self.assertEqual(loaded["catalogs"]["dungeons"], [{"id": "trial", "name": "試行"}])
        dungeon_catalog = self.get_json("/dungeon/api/document?token=shared-token")["catalogs"]
        self.assertEqual(dungeon_catalog["simple_events"], [
            {"id": "trial.intro", "name": "出発の案内"},
        ])

        dungeon["steps"].append({"id": "intro", "type": "simple_event", "event_id": "trial.intro"})
        self.assertTrue(self.post_json("/dungeon/api/save", {"data": dungeon_data}, "X-Dungeon-Editor-Token")["saved"])
        deleted = self.post_json("/dungeon/api/save", {
            "data": {"format_version": 1, "dungeons": []},
        }, "X-Dungeon-Editor-Token")
        self.assertTrue(deleted["saved"])
        self.assertTrue(deleted["diagnostics"])
        self.assertTrue(self.post_json("/dungeon/api/save", {"data": dungeon_data}, "X-Dungeon-Editor-Token")["saved"])
        absent_event = self.post_json(save, {"data": {**playthrough, "events": []}}, headers)
        self.assertTrue(absent_event["saved"])
        self.assertTrue(any(item["code"] == "referenced_simple_event" for item in absent_event["diagnostics"]))
        commands = playthrough["events"][0]["commands"]
        commands.append({
            "command": "branch", "condition": {"type": "any_member_dead"},
            "then": [{"command": "flash_screen", "color": "white"}], "else": [],
        })
        commands[1]["level"] = 10
        invalid_commands = self.post_json(save, {"data": playthrough}, headers)
        self.assertTrue(invalid_commands["saved"])
        self.assertTrue({"unavailable_simple_command", "invalid_monster_level"} <= {
            item["code"] for item in invalid_commands["diagnostics"]
        })

    def test_playthrough_editor_validates_and_round_trips_menu_bgm(self):
        data = {
            "format_version": 1,
            "events": [{"id": "trial.intro", "name": "出発の案内", "commands": [
                {"command": "message", "text_ja": ["出発します。"]},
            ]}],
            "menu": [{"id": "intro", "type": "simple_event", "target_id": "trial.intro", "bgm_id": "da3-field"}],
        }

        def save():
            return self.post_json("/playthrough/api/save", {"data": data}, "X-Event-Editor-Token")

        self.assertEqual(save()["diagnostics"], [])
        self.assertEqual(self.get_json("/playthrough/api/document?token=shared-token")["data"], data)
        for kind, bgm_id in (("simple_event", "missing"), ("simple_event", ""), ("dungeon", "da3-field")):
            with self.subTest(kind=kind, bgm_id=bgm_id):
                data["menu"][0].update(type=kind, target_id="trial" if kind == "dungeon" else "trial.intro",
                                       bgm_id=bgm_id)
                self.assertTrue(any("menu[0].bgm_id" in item["message"] for item in save()["diagnostics"]))

    def test_playthrough_editor_saves_and_validates_teleport_settings(self):
        save_url = "/playthrough/api/save"
        header = "X-Event-Editor-Token"
        data = {
            "format_version": 1,
            "events": [{"id": "trial.intro", "name": "出発の案内", "commands": [
                {"command": "message", "text_ja": ["出発します。"]},
            ]}],
            "menu": [{"id": "intro", "type": "simple_event", "target_id": "trial.intro", "teleport_enabled": True}],
        }
        result = self.post_json(save_url, {"data": data}, header)
        self.assertTrue(result["saved"])
        self.assertEqual(result["diagnostics"], [])
        self.assertEqual(self.get_json("/playthrough/api/document?token=shared-token")["data"], data)

        for kind, target, enabled in (("dungeon", "trial", True), ("simple_event", "trial.intro", "true")):
            with self.subTest(kind=kind):
                data["menu"][0].update(type=kind, target_id=target, teleport_enabled=enabled)
                result = self.post_json(save_url, {"data": data}, header)
                self.assertTrue(result["saved"])
                self.assertTrue(any(
                    item["code"] == "invalid_playthrough" and "teleport_enabled" in item["message"]
                    for item in result["diagnostics"]
                ))

    def test_playthrough_facilities_save_and_validate_shop_and_condition_references(self):
        shops_path = self.content_root / "data" / "shops.json"
        shops_path.write_text(json.dumps([{"shop_key": "TEST_SHOP"}]), encoding="utf-8")
        facility = {"command": "open_shop", "shop_key": "TEST_SHOP", "condition": {
            "type": "flag_set", "flag_id": MYSTIC_ULTIMATE_UNSEALED,
        }}
        data = {"format_version": 1, "menu": [], "events": [{
            "id": "test.town", "name": "街", "commands": [
                {"command": "choose_facility", "facilities": [
                    {"command": "recover_party"}, facility, {"command": "open_magic_circle"},
                    {"command": "open_trial_party", "condition": {
                        "type": "flag_set", "flag_id": "progress.hideout_enabled",
                    }},
                ]},
            ],
        }]}
        result = self.post_json("/playthrough/api/save", {"data": data}, "X-Event-Editor-Token")
        self.assertTrue(result["saved"])
        self.assertEqual(result["diagnostics"], [])
        self.assertEqual(self.get_json("/playthrough/api/document?token=shared-token")["data"], data)

        facility["shop_key"] = "UNKNOWN_SHOP"
        facility["condition"]["flag_id"] = "unknown.flag"
        result = self.post_json("/playthrough/api/save", {"data": data}, "X-Event-Editor-Token")
        self.assertEqual({item["code"] for item in result["diagnostics"]}, {"unknown_shop", "unknown_flag"})

    def test_simple_event_switch_saves_and_reports_missing_or_cyclic_targets(self):
        switch = {"command": "switch_event", "event_id": "test.next"}
        data = {"format_version": 1, "menu": [], "events": [
            {"id": "test.start", "name": "入口", "commands": [switch]},
            {"id": "test.next", "name": "会話", "commands": [{"command": "end_event"}]},
        ]}
        def save():
            return self.post_json("/playthrough/api/save", {"data": data}, "X-Event-Editor-Token")["diagnostics"]
        self.assertEqual(save(), [])
        self.assertEqual(self.get_json("/playthrough/api/document?token=shared-token")["data"], data)
        data["events"][1]["commands"] = [{"command": "switch_event", "event_id": "test.start"}]
        self.assertTrue(any("循環" in issue["message"] for issue in save()))
        data["events"].pop()
        self.assertTrue(any("未登録の簡易イベント" in issue["message"] for issue in save()))

    def test_custom_facility_saves_name_and_checks_nested_event_references(self):
        facility = {"command": "custom_facility", "name": "教会", "event_id": "test.church"}
        town = {"id": "test.town", "name": "街", "commands": [
            {"command": "branch", "condition": {"type": "any_member_dead"}, "then": [], "else": [
                {"command": "choose_facility", "facilities": [facility]},
            ]},
        ]}
        church = {"id": "test.church", "name": "会話", "commands": [
            {"command": "message", "text_ja": ["こんにちは"]},
        ]}
        data = {"format_version": 1, "menu": [], "events": [town, church]}

        def save():
            result = self.post_json("/playthrough/api/save", {"data": data}, "X-Event-Editor-Token")
            self.assertTrue(result["saved"])
            return [item["message"] for item in result["diagnostics"]]

        self.assertEqual(save(), [])
        self.assertEqual(self.get_json("/playthrough/api/document?token=shared-token")["data"], data)
        for name in ("　", "あ" * 25, "教\n会"):
            with self.subTest(name=name):
                facility["name"] = name
                self.assertTrue(any("施設名" in message for message in save()))
        facility["name"] = "教会"
        for target in ("", "test.missing"):
            facility["event_id"] = target
            self.assertTrue(any("未登録の簡易イベント" in message for message in save()))
        facility["event_id"] = "test.church"
        church["commands"] = [{"command": "switch_event", "event_id": "test.town"}]
        self.assertTrue(any("循環" in message for message in save()))
        church["commands"] = [{"command": "choose_facility", "facilities": [
            {"command": "custom_facility", "name": "街", "event_id": "test.town"},
        ]}]
        self.assertTrue(any("循環" in message for message in save()))

    def test_playthrough_editor_migrates_old_menu_labels_and_omits_event_notes(self):
        source = self.event_application.app_root / "debug" / "playthrough.json"
        source.parent.mkdir(parents=True)
        legacy = {
            "format_version": 1,
            "events": [
                {"id": "trial.intro", "note": "旧メモ", "commands": []},
                {"id": "trial.hidden", "commands": []},
            ],
            "menu": [{"id": "go", "name": "案内", "type": "simple_event", "target_id": "trial.intro",
                      "condition": {"type": "any_member_dead"}}],
        }
        source.write_text(json.dumps(legacy), encoding="utf-8")
        loaded = self.get_json("/playthrough/api/document?token=shared-token")["data"]
        expected_events = [
            {"id": "trial.intro", "name": "案内", "commands": []},
            {"id": "trial.hidden", "name": "trial.hidden", "commands": []},
        ]
        self.assertEqual(loaded["events"], expected_events)
        self.assertEqual(json.loads(source.read_text(encoding="utf-8")), legacy)
        self.assertEqual(loaded["menu"], [{
            "id": "go", "type": "simple_event", "target_id": "trial.intro",
            "condition": {"type": "any_member_dead"},
        }])
        for name in (" ", "あ" * 25, "案内\n"):
            loaded["events"][0]["name"] = name
            saved = self.post_json("/playthrough/api/save", {"data": loaded}, "X-Event-Editor-Token")
            self.assertTrue(saved["saved"])
            self.assertTrue(saved["diagnostics"])
            self.assertEqual(json.loads(source.read_bytes()), loaded)
        self.assertTrue(self.post_json("/playthrough/api/save", {"data": legacy}, "X-Event-Editor-Token")["saved"])
        self.assertEqual(json.loads(source.read_text(encoding="utf-8")), {
            "format_version": 1, "events": expected_events, "menu": loaded["menu"],
        })

    def test_dungeon_is_the_third_playthrough_tab_and_old_bookmarks_redirect(self) -> None:
        for path in ("/map/", "/tileset/", "/event/", "/playthrough/", "/playthrough/dungeon/"):
            with self.subTest(path=path):
                header = self.get_text(path).split("</header>", 1)[0]
                self.assertIn('data-editor-link="playthrough"', header)
                self.assertNotIn('data-editor-link="dungeon"', header)
        playthrough = self.get_text("/playthrough/")
        self.assertLess(playthrough.index('id="list-tab-menu"'), playthrough.index('id="list-tab-event"'))
        self.assertLess(playthrough.index('id="list-tab-event"'), playthrough.index('id="playthrough-dungeon-tab"'))

        dungeon = self.get_text("/playthrough/dungeon/")
        self.assertIn('data-editor-link="playthrough" aria-current="page"', dungeon)
        self.assertLess(dungeon.index('data-playthrough-tab="menu"'), dungeon.index('data-playthrough-tab="event"'))
        self.assertLess(dungeon.index('data-playthrough-tab="event"'), dungeon.index('id="list-tab-dungeon"'))
        self.assertIn("export class History", self.get_text("/playthrough/dungeon/model.js"))
        payload = self.get_json("/playthrough/dungeon/api/document?token=shared-token")
        self.assertEqual(payload["data"]["dungeons"], [])
        with urlopen(f"{self.base_url}/dungeon/?token=shared-token", timeout=3) as response:
            self.assertEqual(response.geturl(), f"{self.base_url}/playthrough/dungeon/?token=shared-token")

    def test_serves_all_editors_and_their_static_assets(self) -> None:
        map_page = self.get_text("/map/?token=shared-token")
        event_page = self.get_text("/event/?token=shared-token")
        tileset_page = self.get_text("/tileset/?token=shared-token")

        self.assertIn("Map Editor", map_page)
        self.assertIn("Event Editor", event_page)
        self.assertIn("Map Chip Metadata", tileset_page)
        self.assertNotIn(">DA0<", map_page)
        self.assertNotIn(">DA0<", event_page)
        self.assertNotIn(">DA0<", tileset_page)
        self.assertNotIn('id="validate-button"', map_page)
        self.assertNotIn('id="validate-button"', tileset_page)
        self.assertNotIn('id="validate"', event_page)
        self.assertNotIn('id="document-path"', map_page)
        self.assertNotIn('id="document-path"', event_page)
        self.assertNotIn('id="document-path"', tileset_page)
        event_header = event_page.split("</header>", 1)[0]
        self.assertIn('class="header-actions"', event_header)
        self.assertNotIn("event-context-bar", event_page)
        self.assertIn('id="face-picker-dialog"', event_page)
        for page in (map_page, event_page, tileset_page):
            self.assertIn('id="unsaved-navigation-dialog"', page)
            self.assertIn('data-navigation-choice="save"', page)
            self.assertIn('data-navigation-choice="discard"', page)
            self.assertIn('data-navigation-choice="cancel"', page)
        self.assertNotIn('data-action="open-namespace"', event_page)
        self.assertIn('data-list-tab="flag"', event_page)
        self.assertIn('data-list-tab="event"', event_page)
        self.assertIn('data-list-tab="message"', event_page)
        self.assertIn('id="editor-switch"', map_page)
        self.assertIn('id="editor-switch"', event_page)
        self.assertIn('id="editor-switch"', tileset_page)
        self.assertIn('data-editor-link="tileset"', map_page)
        self.assertIn('data-editor-link="tileset"', event_page)
        self.assertIn('data-editor-link="map"', tileset_page)
        self.assertIn('data-editor-link="event"', tileset_page)
        self.assertIn('<select id="new-tileset-profile">', tileset_page)
        self.assertNotIn('name="new-tileset-profile"', tileset_page)
        self.assertIn('id="delete-tileset-button"', tileset_page)
        self.assertNotIn('id="change-source-button"', tileset_page)
        self.assertIn('id="change-map-tileset-button"', map_page)
        self.assertIn('id="delete-map-button"', map_page)
        self.assertIn('id="actor-sprite-dialog"', map_page)
        self.assertIn("editorApiPath", self.get_text("/map/app.js"))
        self.assertIn("editorApiPath", self.get_text("/event/app.js"))
        self.assertIn("editorApiPath", self.get_text("/tileset/app.js"))
        self.assertIn("object_id_renames", self.get_text("/tileset/app.js"))
        self.assertIn(".editor-switch", self.get_text("/tileset/styles.css"))
        for editor in ("map", "event", "tileset"):
            header_css = self.get_text(f"/{editor}/editor-header.css")
            self.assertIn("--editor-header-height", header_css)
            self.assertIn(".app-header .editor-switch", header_css)
        dungeon_page = self.get_text("/playthrough/dungeon/")
        self.assertIn('href="/event/editor-header.css"', dungeon_page)
        self.assertIn('href="/event/event-layout.css"', dungeon_page)
        self.assertIn('class="app-header"', dungeon_page)
        self.assertIn('id="editor-switch" class="editor-switch"', dungeon_page)
        self.assertIn('id="unsaved-navigation-dialog"', dungeon_page)
        self.assertIn(
            ".namespace-dialog",
            self.get_text("/event/event-layout.css"),
        )
        event_script = self.get_text("/event/app.js")
        self.assertIn("localStorage.getItem(UI_STORAGE_KEY)", event_script)
        map_script = self.get_text("/map/app.js")
        tileset_script = self.get_text("/tileset/app.js")
        self.assertIn("LAST_MAP_STORAGE_KEY", map_script)
        self.assertIn("loadLastMapId()", map_script)
        self.assertIn("saveLastMapId()", map_script)
        self.assertIn("LAST_TILESET_STORAGE_KEY", tileset_script)
        self.assertIn("loadLastTilesetId()", tileset_script)
        self.assertIn("saveLastTilesetId()", tileset_script)
        self.assertIn("function focusObjectFrameInSource(element)", tileset_script)
        self.assertIn("focusObjectFrameInSource(objectFrame)", tileset_script)
        self.assertIn("function focusVisualFrameInSource(element)", tileset_script)
        self.assertIn("focusVisualFrameInSource(visualFrame)", tileset_script)
        self.assertIn("centerSourceSelection()", tileset_script)
        for script in (map_script, event_script, tileset_script):
            self.assertIn("handleNavigationChoice(choice)", script)
            self.assertIn("navigateToEditor(link.href)", script)
        self.assertIn('data-action="add-actor-event"', map_script)
        self.assertIn("new_actor_event: draftId", map_script)
        self.assertIn("savePendingActorEventLink()", event_script)
        self.assertIn("discardPendingActorEventDraft()", event_script)
        self.assertIn('draggable="true"', event_script)
        self.assertIn('data-drop-list-path', event_script)
        self.assertIn('data-list-item-drag', event_script)
        self.assertIn('data-list-drop-kind', event_script)
        self.assertIn('function moveListItem(', event_script)
        self.assertIn('function renderMessagePreview(', event_script)
        self.assertIn('data-message-preview', event_script)
        self.assertNotIn('日本語プレビュー', event_script)
        self.assertIn('特定キャラがいるときのみ', event_script)
        self.assertIn('["end_event", "イベント終了"]', event_script)
        self.assertIn('["recover_party", "パーティ全快（復活含む）"]', event_script)
        self.assertIn('["recover_party_without_revive", "パーティ全快（復活除く）"]', event_script)
        self.assertIn('["open_shop", "ショップを開く"]', event_script)
        self.assertNotIn('data-message-field="note"', event_script)
        self.assertNotIn('data-action="move-command-up"', event_script)
        self.assertNotIn('data-action="move-command-down"', event_script)
        self.assertIn('id="id-filter"', event_header)
        self.assertNotIn('id="namespace-select"', event_page)
        self.assertNotIn('id="namespace-dialog"', event_page)
        self.assertIn('$("id-filter").addEventListener("input"', event_script)


        with urlopen(
            f"{self.base_url}/map/api/actor-image?asset=pc_character&token=shared-token",
            timeout=3,
        ) as response:
            self.assertEqual(response.headers.get_content_type(), "image/gif")
            self.assertTrue(response.read().startswith(b"GIF"))

        with urlopen(
            f"{self.base_url}/map/api/actor-image?asset=character&token=shared-token",
            timeout=3,
        ) as response:
            self.assertEqual(response.headers.get_content_type(), "image/gif")
            self.assertTrue(response.read().startswith(b"GIF"))

        for editor in ("event", "playthrough"):
            with urlopen(
                f"{self.base_url}/{editor}/api/face-sheet?token=shared-token",
                timeout=3,
            ) as response:
                self.assertEqual(response.headers.get_content_type(), "image/png")
                self.assertTrue(response.read().startswith(b"\x89PNG\r\n\x1a\n"))

    def test_root_redirects_to_the_map_editor(self) -> None:
        with urlopen(
            f"{self.base_url}/?token=shared-token", timeout=3
        ) as response:
            self.assertEqual(
                response.geturl(),
                f"{self.base_url}/map/?token=shared-token",
            )
            self.assertIn("Map Editor", response.read().decode("utf-8"))

    def test_routes_each_editor_api_with_one_shared_token(self) -> None:
        map_payload = self.get_json("/map/api/document?token=shared-token")
        event_payload = self.get_json(
            "/event/api/document?namespace=sample&token=shared-token"
        )
        tileset_payload = self.get_json(
            "/tileset/api/document?token=shared-token"
        )

        self.assertEqual(map_payload["data"]["map_id"], "test_world")
        self.assertEqual(event_payload["data"]["events"][0]["id"], "sample.talk")
        self.assertEqual(tileset_payload["data"]["tileset_id"], "worldmap")

        with self.assertRaises(HTTPError) as context:
            self.get_json("/event/api/document")
        self.assertEqual(context.exception.code, 403)

    def test_creates_area_through_unified_map_editor(self) -> None:
        root = self.get_json("/map/api/document?token=shared-token")["data"]
        saved = self.post_json(
            "/map/api/save", {"data": root, "site_names_ja": {}},
            "X-Map-Editor-Token",
        )
        self.assertTrue(saved["saved"])
        area = self.post_json(
            "/map/api/create-area",
            {"parent_id": "test_world", "area_name": "地下2階", "width": 20, "height": 18},
            "X-Map-Editor-Token",
        )["data"]
        self.assertRegex(area["map_id"], r"^test_world_area_[0-9a-f]{12}$")
        self.assertEqual(area["area_parent_id"], "test_world")
        self.assertEqual(area["area_name"], "地下2階")
        self.assertEqual(area["size"], [20, 18])

    def test_renames_arrival_references_through_unified_map_editor(self) -> None:
        root = self.get_json("/map/api/document?token=shared-token")["data"]
        root["grounds"][2][2] = "plain"
        self.assertTrue(self.post_json(
            "/map/api/save", {"data": root, "site_names_ja": {}},
            "X-Map-Editor-Token",
        )["saved"])
        area = self.post_json(
            "/map/api/create-area",
            {"parent_id": "test_world", "area_name": "地下2階", "width": 16, "height": 15},
            "X-Map-Editor-Token",
        )["data"]
        area["grounds"][2][2] = "plain"
        area["arrival_points"] = [{
            "id": "from_a", "position": [2, 2], "facing": "up",
            "teleport_enabled": False, "site_id": None,
        }]
        self.assertTrue(self.post_json(
            "/map/api/save", {"data": area, "site_names_ja": {}},
            "X-Map-Editor-Token",
        )["saved"])
        root["sites"] = [{
            "id": "stairs_1", "anchor": {"kind": "cell", "position": [2, 2]},
            "entrance_offsets": [[0, 0]],
            "destination": {"map_id": area["map_id"], "arrival_id": "from_a"},
        }]
        self.assertTrue(self.post_json(
            "/map/api/save", {"data": root, "site_names_ja": {"stairs_1": "階段"}},
            "X-Map-Editor-Token",
        )["saved"])
        area["arrival_points"][0]["id"] = "from_b"
        result = self.post_json(
            "/map/api/save",
            {"data": area, "site_names_ja": {}, "arrival_id_renames": {"from_a": "from_b"}},
            "X-Map-Editor-Token",
        )
        self.assertTrue(result["saved"], result["diagnostics"])
        saved_root = load_map_source(self.map_application.source_path_for("test_world"))
        self.assertEqual(saved_root["sites"][0]["destination"]["arrival_id"], "from_b")

    def test_routes_validate_requests_to_the_selected_editor(self) -> None:
        map_payload = self.get_json("/map/api/document?token=shared-token")
        map_result = self.post_json(
            "/map/api/resolve",
            {"data": map_payload["data"], "site_names_ja": {}},
            "X-Map-Editor-Token",
        )
        event_payload = self.get_json(
            "/event/api/document?namespace=sample&token=shared-token"
        )
        event_result = self.post_json(
            "/event/api/validate",
            {
                "data": event_payload["data"],
                "flags": event_payload["flags"],
                "messages": event_payload["messages"],
            },
            "X-Event-Editor-Token",
        )
        tileset_payload = self.get_json(
            "/tileset/api/document?token=shared-token"
        )
        tileset_result = self.post_json(
            "/tileset/api/validate",
            {"data": tileset_payload["data"]},
            "X-Mapchip-Token",
        )

        self.assertIsNotNone(map_result["resolved"])
        self.assertIn(
            "empty_commands",
            {item["code"] for item in event_result["diagnostics"]},
        )
        self.assertFalse(
            any(
                item["severity"] == "error"
                for item in tileset_result["diagnostics"]
            )
        )

    def test_routes_mission_save_and_validation_through_event_editor(self) -> None:
        payload = self.get_json("/event/api/document?namespace=sample&token=shared-token")
        body = {
            "data": payload["data"], "flags": payload["flags"],
            "messages": payload["messages"],
            "missions": [{"id": "hello", "message": {"text_ja": ["こんにちは"], "text_en": [], "text_zhcn": []}}],
        }
        result = self.post_json("/event/api/save", body, "X-Event-Editor-Token")
        self.assertTrue(result["saved"])
        saved = self.get_json("/event/api/document?namespace=sample&token=shared-token")
        self.assertEqual(saved["missions"], body["missions"])
        body["missions"][0]["message"] = []
        result = self.post_json("/event/api/validate", body, "X-Event-Editor-Token")
        self.assertIn("invalid_message", {item["code"] for item in result["diagnostics"]})

    def test_routes_tileset_save_requests(self) -> None:
        payload = self.get_json(
            "/tileset/api/document?token=shared-token"
        )
        payload["data"]["grounds"][0]["base_visual"]["frame_interval"] = 12

        result = self.post_json(
            "/tileset/api/save",
            {"data": payload["data"]},
            "X-Mapchip-Token",
        )

        self.assertTrue(result["saved"])
        saved = json.loads(
            self.metadata_application.metadata_path.read_text(encoding="utf-8")
        )
        self.assertEqual(saved["grounds"][0]["base_visual"]["frame_interval"], 12)

    def test_previews_source_image_before_new_tileset_is_saved(self) -> None:
        created = self.post_json(
            "/tileset/api/create",
            {
                "tileset_id": "new_town",
                "source_image_id": "mapchips/worldmap",
                "profile": "town",
                "base_ground_id": "ground",
                "base_collision": "passable",
            },
            "X-Mapchip-Token",
        )

        self.assertTrue(created["is_new"])
        with urlopen(f"{self.base_url}/tileset{created['image_url']}", timeout=3) as response:
            self.assertEqual(response.headers.get_content_type(), "image/png")
            self.assertTrue(response.read().startswith(b"\x89PNG\r\n\x1a\n"))
        saved = self.post_json(
            "/tileset/api/save",
            {"data": created["data"]},
            "X-Mapchip-Token",
        )
        self.assertTrue(saved["saved"])
        deleted = self.post_json(
            "/tileset/api/delete",
            {"tileset_id": "new_town"},
            "X-Mapchip-Token",
        )
        self.assertTrue(deleted["deleted"])

    def test_refreshes_each_editor_session_token(self) -> None:
        map_token = self.get_json(
            "/map/api/session-token",
            {"X-Map-Editor-Client": "map-editor-ui"},
        )
        event_token = self.get_json(
            "/event/api/session-token",
            {"X-Event-Editor-Client": "event-editor-ui"},
        )
        tileset_token = self.get_json(
            "/tileset/api/session-token",
            {"X-Mapchip-Client": "mapchip-metadata-ui"},
        )

        self.assertEqual(map_token["token"], "shared-token")
        self.assertEqual(event_token["token"], "shared-token")
        self.assertEqual(tileset_token["token"], "shared-token")

    def test_shared_battle_registration_updates_both_editors_and_rejects_broken_references(self) -> None:
        (self.content_root / "data" / "monsters.json").write_text('[{"name_en":"SLIME"}]', encoding="utf-8")
        data = {"format_version":1,"events":[{"id":"sample.guard","commands":[{
            "command":"start_battle","battle_id":"shared_guard",
        }]}]}
        battles = [{"battle_id":"shared_guard","monster_keys":["SLIME"]}]
        payload = {"data":data,"flags":[],"messages":[],"missions":[],"battles":battles}
        self.assertTrue(self.post_json("/event/api/save",payload,"X-Event-Editor-Token")["saved"])
        debug_payload = self.get_json("/dungeon/api/document?token=shared-token")
        self.assertEqual(debug_payload["catalogs"]["battle_ids"], ["shared_guard"])
        trial = {"format_version":1,"dungeons":[{"id":"trial","name":"調整用","bgm_id":"da3-field","steps":[{
            "id":"boss","type":"event_battle","battle_id":"shared_guard",
        }]}]}
        self.assertTrue(self.post_json("/dungeon/api/save",{"data":trial},"X-Dungeon-Editor-Token")["saved"])
        battles[0]["monster_keys"] = ["SLIME","SLIME"]
        self.assertTrue(self.post_json("/event/api/save",payload,"X-Event-Editor-Token")["saved"])
        compiled = self.event_application.runtime_path.read_bytes()
        self.assertEqual(json.loads(compiled)["battles"]["shared_guard"], ["SLIME","SLIME"])
        result = self.post_json("/event/api/save",{**payload,"battles":battles * 2},"X-Event-Editor-Token")
        self.assertTrue(result["saved"])
        self.assertFalse(result["generated"])
        self.assertIn("duplicate_battle_id", {issue["code"] for issue in result["diagnostics"]})
        result = self.post_json("/event/api/save",{**payload,"battles":[]},"X-Event-Editor-Token")
        self.assertTrue(result["saved"])
        self.assertFalse(result["generated"])
        self.assertIn("referenced_debug_battle", {issue["code"] for issue in result["diagnostics"]})
        self.assertEqual(self.event_application.runtime_path.read_bytes(), compiled)

    def test_dungeon_editor_shares_authentication_and_saves_only_its_debug_source(self) -> None:
        backgrounds = self.content_root / "images" / "background"
        Image.new("P", (256, 240)).save(backgrounds / "playthrough_forest.png")
        Image.new("P", (16, 16)).save(backgrounds / "playthrough_small.png")
        Image.new("P", (256, 240)).save(backgrounds / "worldmap.png")
        with self.assertRaises(HTTPError) as error:
            self.get_json("/dungeon/api/document")
        self.assertEqual(error.exception.code, 403)
        payload = self.get_json("/dungeon/api/document?token=shared-token")
        self.assertEqual(payload["data"], {"format_version": 1, "dungeons": []})
        self.assertIn("da3-field", payload["catalogs"]["bgm_ids"])
        self.assertEqual(payload["catalogs"]["background_ids"], [
            "background/playthrough_forest", "background/playthrough_hyudora",
        ])
        data = {"format_version": 1, "dungeons": [{
            "background_id": "background/playthrough_forest",
            "id": "trial", "name": "調整用", "bgm_id": "da3-field", "steps": [{
                "id": "chest", "type": "treasure", "contents": {"type": "gold", "amount": 100},
            }],
        }]}
        result = self.post_json("/dungeon/api/save", {"data": data}, "X-Dungeon-Editor-Token")
        self.assertTrue(result["saved"])
        self.assertFalse(result["diagnostics"])
        path = self.event_application.app_root / "debug" / "dungeons.json"
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), data)
        data["dungeons"][0]["steps"][0]["contents"]["amount"] = 0
        result = self.post_json("/dungeon/api/save", {"data": data}, "X-Dungeon-Editor-Token")
        self.assertTrue(result["saved"])
        self.assertTrue(result["diagnostics"])
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["dungeons"][0]["steps"][0]["contents"]["amount"], 0)
        (backgrounds / "playthrough_forest.png").unlink()
        payload = self.get_json("/dungeon/api/document?token=shared-token")
        self.assertIn("background_id", payload["diagnostics"][0]["message"])
        self.assertIn('type="module"', self.get_text("/dungeon/"))
        session = self.get_json("/dungeon/api/session-token", {"X-Dungeon-Editor-Client":"dungeon-editor-ui"})
        self.assertEqual(session["token"], "shared-token")

    def test_dungeon_warp_reports_flag_deletion_and_follows_flag_rename(self) -> None:
        data = {"format_version": 1, "events": []}
        flags = [{"flag_id": "trial.shortcut", "note": "開通"}]
        event_payload = {"data": data, "flags": flags, "messages": [], "missions": [], "battles": []}
        self.assertTrue(self.post_json("/event/api/save", event_payload, "X-Event-Editor-Token")["saved"])
        trial = {"format_version": 1, "dungeons": [{
            "id": "trial", "name": "調整用", "bgm_id": "da3-field", "steps": [
                {"id": "shortcut", "type": "warp", "flag_id": "trial.shortcut", "target_step_id": "spring"},
                {"id": "spring", "type": "healing_spring"},
            ],
        }]}
        self.assertTrue(self.post_json("/dungeon/api/save", {"data": trial}, "X-Dungeon-Editor-Token")["saved"])
        result = self.post_json("/event/api/save", {**event_payload, "flags": []}, "X-Event-Editor-Token")
        self.assertTrue(result["saved"])
        self.assertFalse(result["generated"])
        self.assertIn("referenced_debug_warp_flag", {issue["code"] for issue in result["diagnostics"]})
        self.assertTrue(self.post_json("/event/api/save", event_payload, "X-Event-Editor-Token")["generated"])
        rename = {
            **event_payload,
            "flags": [{"flag_id": "trial.basement", "note": "開通"}],
            "flag_renames": {"trial.shortcut": "trial.basement"},
        }
        result = self.post_json("/event/api/save", rename, "X-Event-Editor-Token")
        self.assertTrue(result["saved"], result["diagnostics"])
        dungeon_path = self.event_application.app_root / "debug" / "dungeons.json"
        saved = json.loads(dungeon_path.read_bytes())
        self.assertEqual(saved["dungeons"][0]["steps"][0]["flag_id"], "trial.basement")

    def test_rejects_applications_with_different_tokens(self) -> None:
        self.event_application.token = "different-token"

        with self.assertRaisesRegex(ValueError, "共通の認証トークン"):
            make_handler(
                self.map_application,
                self.event_application,
                self.metadata_application,
            )

    def test_rejects_metadata_application_with_a_different_token(self) -> None:
        self.metadata_application.token = "different-token"

        with self.assertRaisesRegex(ValueError, "共通の認証トークン"):
            make_handler(
                self.map_application,
                self.event_application,
                self.metadata_application,
            )


if __name__ == "__main__":
    unittest.main()
