from __future__ import annotations

from copy import deepcopy
import unittest

from app.event_flags import FIORA_AWAKENED, ITEM_INDEX_SHOW_ALL
from app.item import ELVEN_ARCANUM_KEY
from scripts.event_pipeline import compile_event_flags, compile_event_sources, validate_event_sources
from app.resources.events import EventCatalog, EventResourceError
from app.resources.playthrough import parse_playthrough


CATALOGS = {
    "flag_ids": {"story.met_alvan"},
    "character_keys": {"Fiora", "Alvan"},
    "item_keys": {"POTION"},
    "monster_keys": {"SLIME"},
    "battles": [{"battle_id":"guard", "monster_keys":["SLIME"]}, {"battle_id":"shrine_guard", "monster_keys":["SLIME", "SLIME"]}],
    "shop_keys": {"FAIRY_HAMLET_ITEMS"},
    "message_ids": {"sample.greeting"},
    "bgm_ids": {"field/world"},
    "se_ids": {"confirm"},
}


def sample_source() -> dict[str, object]:
    return {
        "format_version": 1,
        "events": [
            {
                "id": "sample.greeting",
                "note": "sample",
                "commands": [
                    {
                        "command": "branch",
                        "condition": {
                            "type": "flag_set",
                            "flag_id": "story.met_alvan",
                        },
                        "then": [],
                        "else": [
                            {
                                "command": "message",
                                "message_id": "sample.greeting",
                            },
                            {"command": "give_item", "item_key": "POTION", "quantity": 1},
                            {"command": "set_flag", "flag_id": "story.met_alvan"},
                        ],
                    }
                ],
            }
        ],
    }


class EventPipelineTest(unittest.TestCase):
    def test_switch_event_checks_nested_references_and_cycles_on_compile_and_load(self):
        source = sample_source()
        switch = {"command": "switch_event", "event_id": "other.next"}
        source["events"][0]["commands"][0]["then"] = [switch]
        source["events"].append({"id": "other.next", "commands": [{"command": "end_event"}]})
        compiled = compile_event_sources({"sample": source}, **CATALOGS)
        catalog = EventCatalog.from_document(compiled)
        self.assertEqual(catalog.event("sample.greeting").commands[0]["then"][0], switch)
        for value, code in (
            ({}, "invalid_event_id"),
            ({"event_id": "next"}, "invalid_event_id"),
            ({"event_id": "other.missing"}, "unknown_event_id"),
            ({"event_id": "other.next", "extra": True}, "unknown_field"),
            ({"event_id": "sample.greeting"}, "event_cycle"),
        ):
            with self.subTest(value=value):
                command = {"command": "switch_event", **value}
                source["events"][0]["commands"][0]["then"] = [command]
                self.assertIn(code, {item.code for item in validate_event_sources({"sample": source}, **CATALOGS)})
                compiled["events"]["sample.greeting"]["commands"][0]["then"] = [command]
                with self.assertRaises(EventResourceError):
                    EventCatalog.from_document(compiled)

    def test_switch_chain_inherits_battle_start_and_defeat_restrictions(self):
        source = sample_source()
        source["events"][0]["commands"][0]["then"] = [{"command": "switch_event", "event_id": "sample.mid"}]
        source["events"].extend([
            {"id": "sample.mid", "commands": [{"command": "switch_event", "event_id": "sample.last"}]},
            {"id": "sample.last", "commands": [{"command": "start_battle", "battle_id": "guard"}]},
        ])
        catalogs = deepcopy(CATALOGS)
        def codes():
            return {item.code for item in validate_event_sources({"sample": source}, **catalogs)}
        self.assertFalse(codes())
        source["events"][0]["battle_start_id"] = "guard"
        self.assertEqual(codes(), {"field_only_battle_command"})
        del source["events"][0]["battle_start_id"]
        catalogs["battles"][0]["defeat_event_id"] = "sample.greeting"
        self.assertEqual(codes(), {"transition_during_defeat"})

    def test_member_conditions_survive_message_expansion_and_validate_each_entry(self):
        source = sample_source()
        entry = {"message_id": "sample.greeting", "if_member": "Alvan"}
        commands = [{"command": "message", "message_ids": ["sample.greeting", entry]}]
        source["events"][0]["commands"] = commands
        expected = [{"command": "message", "message_id": "sample.greeting"}, {"command": "message", **entry}]
        compiled = compile_event_sources({"sample": source}, **CATALOGS)
        self.assertEqual(compiled["events"]["sample.greeting"]["commands"], expected)
        simple = {"format_version": 1, "menu": [], "events": [
            {"id": "sample.test", "name": "会話", "commands": commands},
        ]}
        self.assertEqual(parse_playthrough(simple).events["sample.test"].definition.commands, tuple(expected))
        entry["if_member"] = "Unknown"
        errors = validate_event_sources({"sample": source}, **CATALOGS)
        self.assertEqual(errors[0].code, "unknown_character")
        self.assertTrue(errors[0].path.endswith("message_ids[1].if_member"))
        for invalid in ("", None, True):
            entry["if_member"] = invalid
            with self.assertRaises(ValueError):
                parse_playthrough(simple)
        commands[:] = [{"command": "message", **entry}]
        self.assertEqual(validate_event_sources({"sample": source}, **CATALOGS)[0].code, "unknown_character")

    def test_message_sequences_expand_in_order_in_both_event_types(self):
        source = sample_source()
        branch = source["events"][0]["commands"][0]
        ids = ["sample.a", "sample.b", "sample.a"]
        sequence = {"command": "message", "message_ids": ids}
        branch["else"] = [sequence, {"command": "end_event"}]
        expected = [{"command": "message", "message_id": key} for key in ids]
        expected.append({"command": "end_event"})
        refs = {**CATALOGS, "message_ids": set(ids)}
        compiled = compile_event_sources({"sample": source}, **refs)
        self.assertEqual(compiled["events"]["sample.greeting"]["commands"][0]["else"], expected)
        simple = {"format_version": 1, "menu": [], "events": [
            {"id": "sample.test", "name": "会話", "commands": [branch]},
        ]}
        commands = parse_playthrough(simple).events["sample.test"].definition.commands
        self.assertEqual(commands[0]["else"], tuple(expected))
        self.assertIs(branch["else"][0], sequence)
        for invalid in ([], "sample.a", ["sample.a", ""], ["sample.a", None]):
            sequence["message_ids"] = invalid
            self.assertTrue(validate_event_sources({"sample": source}, **refs))
            with self.assertRaises(ValueError):
                parse_playthrough(simple)
        sequence["message_ids"] = ["sample.a", "sample.unknown"]
        errors = validate_event_sources({"sample": source}, **refs)
        self.assertEqual(errors[0].code, "unknown_message")
        self.assertTrue(errors[0].path.endswith(".message_ids[1]"))

    def test_full_item_index_is_a_clearable_reserved_flag(self) -> None:
        flags = compile_event_flags([])
        self.assertIn(ITEM_INDEX_SHOW_ALL, flags)
        source = sample_source()
        commands = [
            {"command": "set_flag", "flag_id": ITEM_INDEX_SHOW_ALL},
            {"command": "clear_flag", "flag_id": ITEM_INDEX_SHOW_ALL},
        ]
        source["events"][0]["commands"] = commands
        document = compile_event_sources(
            {"sample": source}, **{**CATALOGS, "flag_ids": set(flags)}
        )
        self.assertEqual(EventCatalog.from_document(document).event("sample.greeting").commands, tuple(commands))

    def test_clear_flag_compiles_in_battle_and_rejects_unknown_or_permanent_flags(self) -> None:
        source = sample_source()
        event = source["events"][0]
        event["battle_start_id"] = "guard"
        command = {"command": "clear_flag", "flag_id": "story.met_alvan"}
        event["commands"] = [command]
        catalogs = {**CATALOGS, "flag_ids": CATALOGS["flag_ids"] | {FIORA_AWAKENED}}

        compiled = compile_event_sources({"sample": source}, **catalogs)
        self.assertEqual(EventCatalog.from_document(compiled).event("sample.greeting").commands, (command,))

        for flag_id, code in (("story.unknown", "unknown_flag"), (FIORA_AWAKENED, "permanent_flag")):
            with self.subTest(flag_id=flag_id):
                command["flag_id"] = flag_id
                diagnostics = validate_event_sources({"sample": source}, **catalogs)
                self.assertEqual([item.code for item in diagnostics], [code])
        compiled["events"]["sample.greeting"]["commands"][0]["flag_id"] = FIORA_AWAKENED
        with self.assertRaises(EventResourceError):
            EventCatalog.from_document(compiled)

    def test_hide_leave_message_is_boolean_for_individual_and_bulk_departure(self):
        for command in (
            {"command": "leave_party", "character_key": "Alvan", "optional": True},
            {"command": "leave_all_sub_pcs"},
        ):
            source = sample_source()
            source["events"][0]["commands"] = [command]
            simple = {"format_version": 1, "menu": [], "events": [
                {"id": "sample.test", "name": "離脱", "commands": [command]},
            ]}
            for hidden in (True, False):
                command["hide_leave_message"] = hidden
                doc = compile_event_sources({"sample": source}, **CATALOGS)
                self.assertEqual(EventCatalog.from_document(doc).event("sample.greeting").commands, (command,))
                self.assertEqual(parse_playthrough(simple).events["sample.test"].definition.commands, (command,))
            command["hide_leave_message"] = 1
            errors = validate_event_sources({"sample": source}, **CATALOGS)
            self.assertEqual(errors[0].code, "invalid_hide_leave_message")
            with self.assertRaises(ValueError):
                parse_playthrough(simple)

    def test_hide_join_message_is_boolean_in_both_editors(self):
        source = sample_source()
        join = {"command": "join_party", "character_key": "Alvan", "hide_join_message": True}
        source["events"][0]["commands"] = [join]
        simple = {"format_version": 1, "menu": [], "events": [
            {"id": "sample.test", "name": "加入", "commands": [join]},
        ]}
        for enabled in (True, False):
            join["hide_join_message"] = enabled
            doc = compile_event_sources({"sample": source}, **CATALOGS)
            self.assertEqual(EventCatalog.from_document(doc).event("sample.greeting").commands, (join,))
            self.assertEqual(parse_playthrough(simple).events["sample.test"].definition.commands, (join,))
        join["hide_join_message"] = 1
        self.assertEqual(validate_event_sources({"sample": source}, **CATALOGS)[0].code, "invalid_hide_join_message")
        with self.assertRaises(ValueError):
            parse_playthrough(simple)

    def test_join_party_compiles_only_boolean_optional_values(self) -> None:
        source = sample_source()
        event = source["events"][0]
        for option in ({}, {"optional": False}, {"optional": True}):
            with self.subTest(option=option):
                command = {"command": "join_party", "character_key": "Alvan", **option}
                event["commands"] = [command]
                document = compile_event_sources({"sample": source}, **CATALOGS)
                self.assertEqual(EventCatalog.from_document(document).event("sample.greeting").commands, (command,))

        event["commands"] = [{"command": "join_party", "character_key": "Alvan", "optional": "false"}]
        self.assertEqual(
            {diagnostic.code for diagnostic in validate_event_sources({"sample": source}, **CATALOGS)},
            {"invalid_optional_join"},
        )
        event["commands"][0].update(command="leave_party", optional="false")
        self.assertEqual(
            {diagnostic.code for diagnostic in validate_event_sources({"sample": source}, **CATALOGS)},
            {"invalid_optional_leave"},
        )

    def test_trial_party_compiles_without_arguments_and_is_field_only(self) -> None:
        source = sample_source()
        event = source["events"][0]
        command = {"command": "open_trial_party"}
        event["commands"] = [command]
        document = compile_event_sources({"sample": source}, **CATALOGS)
        self.assertEqual(EventCatalog.from_document(document).event("sample.greeting").commands, (command,))
        event["battle_start_id"] = "guard"
        self.assertEqual(
            [issue.code for issue in validate_event_sources({"sample": source}, **CATALOGS)],
            ["field_only_battle_command"],
        )

    def test_elven_arcanum_merchant_requires_a_registered_item_and_field_context(self) -> None:
        source = sample_source()
        event = source["events"][0]
        command = {"command": "open_elven_arcanum_merchant"}
        event["commands"] = [command]
        catalogs = {**CATALOGS, "item_keys": {ELVEN_ARCANUM_KEY}}
        document = compile_event_sources({"sample": source}, **catalogs)
        self.assertEqual(EventCatalog.from_document(document).event(event["id"]).commands, (command,))
        self.assertEqual(
            [issue.code for issue in validate_event_sources({"sample": source}, **CATALOGS)],
            ["unknown_item"],
        )
        event["battle_start_id"] = "guard"
        self.assertEqual(
            [issue.code for issue in validate_event_sources({"sample": source}, **catalogs)],
            ["field_only_battle_command"],
        )

    def test_leave_all_sub_pcs_compiles_without_arguments_and_is_field_only(self) -> None:
        source = sample_source()
        event = source["events"][0]
        command = {"command": "leave_all_sub_pcs"}
        event["commands"] = [command]
        document = compile_event_sources({"sample": source}, **CATALOGS)
        self.assertEqual(EventCatalog.from_document(document).event("sample.greeting").commands, (command,))

        event["battle_start_id"] = "guard"
        issues = validate_event_sources({"sample": source}, **CATALOGS)
        self.assertEqual([issue.code for issue in issues], ["field_only_battle_command"])
        document["events"]["sample.greeting"]["commands"][0]["character_key"] = "Alvan"
        with self.assertRaises(EventResourceError):
            EventCatalog.from_document(document)

    def test_departure_lock_and_optional_leave_compile_with_character_reference(self) -> None:
        source = sample_source()
        lock = {"command": "set_party_departure_lock", "character_key": "Alvan", "locked": False}
        leave = {"command": "leave_party", "character_key": "Alvan", "optional": True}
        source["events"][0]["commands"] = [lock, leave]
        document = compile_event_sources({"sample": source}, **CATALOGS)
        self.assertEqual(EventCatalog.from_document(document).event("sample.greeting").commands, (lock, leave))

        lock.update(locked=1, character_key="Unknown")
        diagnostics = validate_event_sources({"sample": source}, **CATALOGS)
        self.assertEqual({item.code for item in diagnostics}, {"invalid_departure_lock", "unknown_character"})
        document["events"]["sample.greeting"]["commands"][0]["locked"] = 1
        with self.assertRaises(EventResourceError):
            EventCatalog.from_document(document)

    def test_hideout_eligibility_compiles_and_validates_the_character_and_boolean(self) -> None:
        source = sample_source()
        command = {"command": "set_hideout_eligibility", "character_key": "Alvan", "eligible": False}
        source["events"][0]["commands"] = [command]
        document = compile_event_sources({"sample": source}, **CATALOGS)
        self.assertEqual(EventCatalog.from_document(document).event("sample.greeting").commands, (command,))

        command.update(character_key="Unknown", eligible=1)
        diagnostics = validate_event_sources({"sample": source}, **CATALOGS)
        self.assertEqual({item.code for item in diagnostics}, {"unknown_character", "invalid_hideout_eligibility"})
        document["events"]["sample.greeting"]["commands"][0]["eligible"] = 1
        with self.assertRaises(EventResourceError):
            EventCatalog.from_document(document)

    def test_sub_pc_limit_and_recruitment_message_compile_and_validate(self) -> None:
        source = sample_source()
        limit = {"command": "set_sub_pc_limit", "delta": 0}
        join = {"command": "join_party", "character_key": "Alvan", "limit_message_id": "sample.greeting"}
        source["events"][0]["commands"] = [limit, join]
        compiled = compile_event_sources({"sample": source}, **CATALOGS)
        self.assertEqual(EventCatalog.from_document(compiled).event("sample.greeting").commands, (limit, join))
        for value in (None, True, -4, "1", 1.0, 4):
            with self.subTest(value=value):
                limit["delta"] = value
                issues = validate_event_sources({"sample": source}, **CATALOGS)
                self.assertEqual([issue.code for issue in issues], ["invalid_sub_pc_limit_delta"])
                compiled["events"]["sample.greeting"]["commands"][0]["delta"] = value
                with self.assertRaises(EventResourceError):
                    EventCatalog.from_document(compiled)
        limit["delta"] = -1
        join["limit_message_id"] = "sample.missing"
        issues = validate_event_sources({"sample": source}, **CATALOGS)
        self.assertEqual([issue.code for issue in issues], ["unknown_message"])

    def test_party_member_limit_command_compiles_and_requires_an_integer_from_one_to_six(self) -> None:
        source = sample_source()
        command = {"command": "set_party_member_limit", "limit": 5}
        source["events"][0]["commands"] = [command]
        compiled = compile_event_sources({"sample": source}, **CATALOGS)
        self.assertEqual(EventCatalog.from_document(compiled).event("sample.greeting").commands, (command,))
        for value in (None, True, "5", 5.0, 0, 7):
            with self.subTest(value=value):
                command["limit"] = value
                issues = validate_event_sources({"sample": source}, **CATALOGS)
                self.assertEqual([issue.code for issue in issues], ["invalid_party_member_limit"])
                compiled["events"]["sample.greeting"]["commands"][0]["limit"] = value
                with self.assertRaises(EventResourceError):
                    EventCatalog.from_document(compiled)

    def test_nested_npc_equipment_compiles_and_is_field_only(self) -> None:
        source = sample_source()
        command = {
            "command": "replace_npc_equipment", "character_key": "Alvan",
            "slot": "RIGHT", "item_key": "AXE",
        }
        event = source["events"][0]
        event["commands"][0]["else"].insert(0, command)
        catalogs = {
            **CATALOGS, "npc_keys": {"Alvan"}, "item_keys": {"POTION", "AXE"},
            "equipment_item_keys_by_slot": {"RIGHT": {"AXE"}},
        }
        compiled = compile_event_sources({"events": source}, **catalogs)
        self.assertEqual(
            EventCatalog.from_document(compiled).event("sample.greeting").commands[0]["else"][0],
            command,
        )
        event["battle_start_id"] = "guard"
        diagnostics = validate_event_sources({"events": source}, **catalogs)
        self.assertEqual({issue.code for issue in diagnostics}, {"field_only_battle_command"})

    def test_remove_character_equipment_validates_the_character_and_context(self) -> None:
        source = sample_source()
        event = source["events"][0]
        command = {"command": "remove_character_equipment", "character_key": "Fiora"}
        event["commands"] = [command]
        sources = {"sample": source}
        compiled = compile_event_sources(sources, **CATALOGS)
        self.assertEqual(EventCatalog.from_document(compiled).event("sample.greeting").commands, (command,))

        for changes, code in (
            ({"character_key": "Missing"}, "unknown_character"),
            ({"character_key": ""}, "unknown_character"),
            ({"optional": True}, "unknown_field"),
        ):
            with self.subTest(changes=changes):
                event["commands"] = [{**command, **changes}]
                self.assertEqual([issue.code for issue in validate_event_sources(sources, **CATALOGS)], [code])
        compiled["events"]["sample.greeting"]["commands"] = [{"command": command["command"]}]
        with self.assertRaises(EventResourceError):
            EventCatalog.from_document(compiled)

        event["commands"] = [command]
        event["battle_start_id"] = "guard"
        self.assertEqual(
            [issue.code for issue in validate_event_sources(sources, **CATALOGS)],
            ["field_only_battle_command"],
        )

    def test_complete_ids_with_shared_suffix_compile_without_extra_prefix(self) -> None:
        source = {"format_version": 1, "events": [
            {"id": "common.event_0", "commands": [{"command": "end_event"}]},
            {"id": "forest.event_0", "commands": [{"command": "end_event"}]},
        ]}
        compiled = compile_event_sources({"events": source}, **CATALOGS)
        self.assertEqual(list(compiled["events"]), ["common.event_0", "forest.event_0"])
        EventCatalog.from_document(compiled)
        source["events"].append(deepcopy(source["events"][0]))
        self.assertIn("duplicate_event_id", {
            item.code for item in validate_event_sources({"events": source}, **CATALOGS)
        })

    def test_reset_game_compiles_and_loads_in_both_contexts_without_attributes(self) -> None:
        source = sample_source()
        source["events"][0]["commands"] = [{"command": "reset_game"}]
        for battle_start_id in (None, "guard"):
            with self.subTest(battle_start_id=battle_start_id):
                if battle_start_id is not None:
                    source["events"][0]["battle_start_id"] = battle_start_id
                self.assertEqual(validate_event_sources({"sample": source}, **CATALOGS), [])
                compiled = compile_event_sources({"sample": source}, **CATALOGS)
                self.assertEqual(compiled["events"]["sample.greeting"]["commands"], [{"command": "reset_game"}])
                EventCatalog.from_document(compiled)
                invalid = deepcopy(compiled)
                invalid["events"]["sample.greeting"]["commands"][0]["mode"] = "exhibition"
                with self.assertRaises(EventResourceError):
                    EventCatalog.from_document(invalid)
        source["events"][0]["commands"][0]["mode"] = "exhibition"
        self.assertEqual({item.code for item in validate_event_sources({"sample": source}, **CATALOGS)}, {"unknown_field"})

    def test_launch_mode_condition_compiles_and_loads(self) -> None:
        source = sample_source()
        branch = source["events"][0]["commands"][0]
        for mode in ("normal", "exhibition", "demo", "beta"):
            with self.subTest(mode=mode):
                condition = {"type": "launch_mode", "mode": mode}
                branch["condition"] = condition
                self.assertEqual(validate_event_sources({"sample": source}, **CATALOGS), [])
                compiled = compile_event_sources({"sample": source}, **CATALOGS)
                loaded = EventCatalog.from_document(compiled)
                self.assertEqual(dict(loaded.event("sample.greeting").commands[0]["condition"]), condition)

        for condition, code in (
            ({"type": "launch_mode"}, "invalid_launch_mode"),
            *(({"type": "launch_mode", "mode": value}, "invalid_launch_mode")
              for value in (None, True, 1, [], {}, "unknown", "NORMAL")),
            ({"type": "launch_mode", "mode": "normal", "extra": True}, "unknown_field"),
        ):
            with self.subTest(condition=condition):
                branch["condition"] = condition
                self.assertEqual({item.code for item in validate_event_sources({"sample": source}, **CATALOGS)}, {code})
                compiled["events"]["sample.greeting"]["commands"][0]["condition"] = condition
                with self.assertRaises(EventResourceError):
                    EventCatalog.from_document(compiled)

    def test_flag_not_set_compiles_and_checks_flag_reference(self) -> None:
        source = sample_source()
        branch = source["events"][0]["commands"][0]
        condition = {"type": "flag_not_set", "flag_id": "story.met_alvan"}
        branch["condition"] = condition
        compiled = compile_event_sources({"sample": source}, **CATALOGS)
        loaded = EventCatalog.from_document(compiled)
        self.assertEqual(loaded.event("sample.greeting").commands[0]["condition"], condition)

        branch["condition"] = {**condition, "flag_id": "story.missing"}
        diagnostics = validate_event_sources({"sample": source}, **CATALOGS)
        self.assertEqual([item.code for item in diagnostics], ["unknown_flag"])

        for invalid in ({"type": "flag_not_set"}, {**condition, "condition": {}}, {**condition, "flag_id": True}):
            with self.subTest(condition=invalid):
                compiled["events"]["sample.greeting"]["commands"][0]["condition"] = invalid
                with self.assertRaises(EventResourceError):
                    EventCatalog.from_document(compiled)

    def test_death_condition_compiles_and_loads_without_attributes(self) -> None:
        source = sample_source()
        branch = source["events"][0]["commands"][0]
        for condition in (
            {"type": "any_member_dead"},
            {"type": "not", "condition": {"type": "any_member_dead"}},
            {"type": "all", "conditions": [{"type": "any", "conditions": [{"type": "any_member_dead"}]}]},
        ):
            with self.subTest(condition=condition):
                branch["condition"] = condition
                self.assertEqual(validate_event_sources({"sample": source}, **CATALOGS), [])
                compiled = compile_event_sources({"sample": source}, **CATALOGS)
                self.assertEqual(compiled["events"]["sample.greeting"]["commands"][0]["condition"], condition)
                EventCatalog.from_document(compiled)

        branch["condition"] = {"type": "any_member_dead", "character_key": "Fiora"}
        self.assertEqual({item.code for item in validate_event_sources({"sample": source}, **CATALOGS)}, {"unknown_field"})
        compiled["events"]["sample.greeting"]["commands"][0]["condition"] = branch["condition"]
        with self.assertRaises(EventResourceError):
            EventCatalog.from_document(compiled)

    def test_party_size_condition_requires_a_positive_integer_count(self) -> None:
        source = sample_source()
        branch = source["events"][0]["commands"][0]
        condition = {"type": "party_size_below", "count": 6}
        branch["condition"] = condition
        compiled = compile_event_sources({"sample": source}, **CATALOGS)
        catalog = EventCatalog.from_document(compiled)
        self.assertEqual(catalog.event("sample.greeting").commands[0]["condition"], condition)

        for invalid in ({"type": "party_size_below"}, *(
            {**condition, "count": count} for count in (0, -1, 2.5, 2.0, "2", True)
        )):
            with self.subTest(condition=invalid):
                branch["condition"] = invalid
                diagnostics = validate_event_sources({"sample": source}, **CATALOGS)
                self.assertEqual([item.code for item in diagnostics], ["invalid_party_count"])
                compiled["events"]["sample.greeting"]["commands"][0]["condition"] = invalid
                with self.assertRaises(EventResourceError):
                    EventCatalog.from_document(compiled)

    def test_level_nine_spell_condition_requires_one_spell_school(self) -> None:
        source = sample_source()
        branch = source["events"][0]["commands"][0]
        condition = {"type": "any_member_spell_level_9"}
        for spell_type in ("mystic", "sacred", "nether"):
            with self.subTest(spell_type=spell_type):
                branch["condition"] = {**condition, "spell_type": spell_type}
                compiled = compile_event_sources({"sample": source}, **CATALOGS)
                catalog = EventCatalog.from_document(compiled)
                self.assertEqual(catalog.event("sample.greeting").commands[0]["condition"], branch["condition"])

        for invalid, code in (
            (condition, "invalid_spell_type"),
            *(({**condition, "spell_type": value}, "invalid_spell_type")
              for value in (None, True, 9, [], {}, "item", "MYSTIC")),
            ({**condition, "spell_type": "mystic", "level": 8}, "unknown_field"),
        ):
            with self.subTest(condition=invalid):
                branch["condition"] = invalid
                diagnostics = validate_event_sources({"sample": source}, **CATALOGS)
                self.assertEqual([item.code for item in diagnostics], [code])
                compiled["events"]["sample.greeting"]["commands"][0]["condition"] = invalid
                with self.assertRaises(EventResourceError):
                    EventCatalog.from_document(compiled)

    def test_bgm_stop_compiles_in_both_contexts_and_rejects_extra_fields(self) -> None:
        source = sample_source()
        source["events"][0]["commands"] = [{"command": "stop_bgm"}]
        for battle_start_id in (None, "guard"):
            if battle_start_id is not None:
                source["events"][0]["battle_start_id"] = battle_start_id
            self.assertEqual(validate_event_sources({"sample": source}, **CATALOGS), [])
            self.assertEqual(compile_event_sources({"sample": source}, **CATALOGS)["events"]["sample.greeting"]["commands"], [{"command": "stop_bgm"}])
        source["events"][0]["commands"][0]["bgm_id"] = "field/world"
        self.assertEqual({item.code for item in validate_event_sources({"sample": source}, **CATALOGS)}, {"unknown_field"})

    def test_screen_effects_compile_in_both_contexts_and_reject_invalid_values(self) -> None:
        source = sample_source()
        commands = [{"command": "change_brightness", "percent": value} for value in (0, 25, 50, 75, 100)]
        commands += [{"command": "shake_screen", "frames": value} for value in (6, 12, 18)]
        source["events"][0]["commands"] = commands
        for battle_start_id in (None, "guard"):
            if battle_start_id is not None:
                source["events"][0]["battle_start_id"] = battle_start_id
            self.assertEqual(validate_event_sources({"sample": source}, **CATALOGS), [])
            self.assertEqual(compile_event_sources({"sample": source}, **CATALOGS)["events"]["sample.greeting"]["commands"], commands)
        for command_type, field, values, code in (
            ("change_brightness", "percent", (None, True, False, 0.0, 25.0, "50", -25, 26, 125), "invalid_brightness_percent"),
            ("shake_screen", "frames", (None, True, 6.0, "6", 0, -6, 7), "invalid_shake_screen_frames"),
        ):
            for value in values:
                with self.subTest(command=command_type, value=value):
                    source["events"][0]["commands"] = [{"command": command_type, field: value}]
                    self.assertEqual({item.code for item in validate_event_sources({"sample": source}, **CATALOGS)}, {code})

    def test_give_item_compiles_optional_boolean_message_setting(self) -> None:
        source = sample_source()
        for option in ({}, {"show_message": False}, {"show_message": True}):
            with self.subTest(option=option):
                command = {"command": "give_item", "item_key": "POTION", "quantity": 3, **option}
                source["events"][0]["commands"] = [command]
                self.assertEqual(validate_event_sources({"sample": source}, **CATALOGS), [])
                self.assertEqual(compile_event_sources({"sample": source}, **CATALOGS)["events"]["sample.greeting"]["commands"], [command])

    def test_give_item_rejects_nonboolean_message_option_and_take_item_option(self) -> None:
        source = sample_source()
        command = {"command": "give_item", "item_key": "POTION", "quantity": 1}
        source["events"][0]["commands"] = [command]
        for value in (None, 0, 1, "on", "false"):
            with self.subTest(value=value):
                command["show_message"] = value
                self.assertEqual({item.code for item in validate_event_sources({"sample": source}, **CATALOGS)}, {"invalid_show_message"})
        command.update(command="take_item", show_message=True)
        self.assertEqual({item.code for item in validate_event_sources({"sample": source}, **CATALOGS)}, {"unknown_field"})

    def test_wait_compiles_in_six_frame_units_in_field_and_battle_events(self) -> None:
        source = sample_source()
        source["events"][0]["commands"] = [{"command": "wait", "frames": 6}, {"command": "wait", "frames": 12}]
        for battle_start_id in (None, "guard"):
            with self.subTest(battle_start_id=battle_start_id):
                if battle_start_id is not None:
                    source["events"][0]["battle_start_id"] = battle_start_id
                self.assertEqual(validate_event_sources({"sample": source}, **CATALOGS), [])
                compiled = compile_event_sources({"sample": source}, **CATALOGS)
                self.assertEqual(compiled["events"]["sample.greeting"]["commands"], source["events"][0]["commands"])

    def test_wait_rejects_missing_nonpositive_nonmultiple_and_noninteger_frames(self) -> None:
        source = sample_source()
        for frames in (None, 0, -6, 1, 7, 6.0, True, "6"):
            with self.subTest(frames=frames):
                source["events"][0]["commands"] = [{"command": "wait", "frames": frames}]
                diagnostics = validate_event_sources({"sample": source}, **CATALOGS)
                self.assertEqual([(item.code, item.path) for item in diagnostics], [
                    ("invalid_wait_frames", "sample.events[0].commands[0].frames"),
                ])
        source["events"][0]["commands"] = [{"command": "wait"}]
        self.assertIn("invalid_wait_frames", {item.code for item in validate_event_sources({"sample": source}, **CATALOGS)})

    def test_facing_commands_compile_and_validate_field_only_attributes(self) -> None:
        commands = [
            {"command": "face_party", "direction": "right"},
            {"command": "face_actor", "actor_id": "elder", "direction": "up"},
        ]
        source = sample_source()
        source["events"][0]["commands"] = commands
        compiled = compile_event_sources({"sample": source}, **CATALOGS)
        self.assertEqual(compiled["events"]["sample.greeting"]["commands"], commands)
        source["events"][0]["battle_start_id"] = "guard"
        self.assertEqual([
            item.code for item in validate_event_sources({"sample": source}, **CATALOGS)
        ], ["field_only_battle_command"] * 2)

    def test_facing_commands_reject_invalid_direction_actor_and_steps(self) -> None:
        source = sample_source()
        source["events"][0]["commands"] = [
            {"command": "face_party", "direction": "north", "steps": 1},
            {"command": "face_actor", "actor_id": "Bad ID", "direction": "up"},
        ]
        self.assertEqual({
            item.code for item in validate_event_sources({"sample": source}, **CATALOGS)
        }, {"unknown_field", "invalid_direction", "invalid_actor_id"})

    def test_flash_screen_accepts_white_and_rejects_other_colors(self) -> None:
        source = sample_source()
        source["events"][0]["commands"] = [{"command": "flash_screen", "color": "white"}]

        self.assertEqual(validate_event_sources({"sample": source}, **CATALOGS), [])
        self.assertEqual(
            compile_event_sources({"sample": source}, **CATALOGS)["events"]["sample.greeting"]["commands"],
            [{"command": "flash_screen", "color": "white"}],
        )
        source["events"][0]["commands"][0]["color"] = "red"
        self.assertIn("invalid_flash_color", {
            item.code for item in validate_event_sources({"sample": source}, **CATALOGS)
        })

    def test_empty_then_with_commands_in_else_is_not_a_warning(self) -> None:
        source = sample_source()

        diagnostics = validate_event_sources({"sample": source}, **CATALOGS)
        compiled = compile_event_sources({"sample": source}, **CATALOGS)

        self.assertEqual(diagnostics, [])
        self.assertEqual(
            compiled["events"]["sample.greeting"]["commands"][0]["then"],
            [],
        )

    def test_branch_with_both_sides_empty_still_warns(self) -> None:
        source = sample_source()
        source["events"][0]["commands"][0]["else"] = []

        diagnostics = validate_event_sources({"sample": source}, **CATALOGS)

        self.assertEqual(
            [(item.code, item.path) for item in diagnostics],
            [("empty_commands", "sample.events[0].commands[0].then")],
        )

    def test_compiles_event_battle_and_start_trigger(self) -> None:
        source = sample_source()
        source["events"][0]["commands"] = [{
            "command": "start_battle",
            "battle_id": "shrine_guard",
        }]
        source["events"].append({
            "id": "sample.guard_opens",
            "battle_start_id": "shrine_guard",
            "commands": [{"command": "set_flag", "flag_id": "story.met_alvan"}],
        })

        compiled = compile_event_sources({"sample": source}, **CATALOGS)

        self.assertEqual(compiled["battle_start_events"], {
            "shrine_guard": "sample.guard_opens"
        })
        self.assertEqual(
            compiled["battles"]["shrine_guard"],
            ["SLIME", "SLIME"],
        )

    def test_battle_start_timing_requires_a_valid_trigger(self) -> None:
        source = sample_source()
        event = source["events"][0]
        event["commands"] = [{"command": "set_flag", "flag_id": "story.met_alvan"}]
        event["battle_start_timing"] = "immediate"
        for has_id in (False, True):
            if has_id:
                event.update(battle_start_id="shrine_guard", battle_start_timing="unknown")
            diagnostics = validate_event_sources({"sample": source}, **CATALOGS)
            self.assertIn("invalid_battle_start_timing", {item.code for item in diagnostics})
        for timing, expected in (("immediate", ["shrine_guard"]), ("first_party_command", [])):
            event["battle_start_timing"] = timing
            compiled = compile_event_sources({"sample": source}, **CATALOGS)
            self.assertEqual(compiled.get("immediate_battle_starts", []), expected)

    def test_rejects_duplicate_battle_trigger_and_unknown_monster(self) -> None:
        source = sample_source()
        source["events"][0]["battle_start_id"] = "shrine_guard"
        source["events"][0]["commands"] = [{
            "command": "start_battle",
            "battle_id": "shrine_guard",
        }]
        source["events"].append({
            "id": "sample.again", "battle_start_id": "shrine_guard", "commands": []
        })

        codes = {item.code for item in validate_event_sources(
            {"sample": source}, **{**CATALOGS, "battles": [{"battle_id":"shrine_guard", "monster_keys":["MISSING"]}]}
        )}

        self.assertIn("duplicate_battle_start_id", codes)
        self.assertIn("unknown_monster", codes)

    def test_rejects_field_command_nested_in_battle_start_event(self) -> None:
        source = sample_source()
        source["events"][0]["battle_start_id"] = "shrine_guard"
        source["events"][0]["commands"] = [{
            "command": "branch",
            "condition": {"type": "flag_set", "flag_id": "story.met_alvan"},
            "then": [{"command": "start_battle", "battle_id": "again"}],
            "else": [],
        }]

        codes = {item.code for item in validate_event_sources(
            {"sample": source}, **CATALOGS
        )}

        self.assertIn("field_only_battle_command", codes)

    def test_compiles_all_five_monsters_with_tall_monster_first(self) -> None:
        source = sample_source()
        source["events"][0]["commands"] = [{
            "command": "start_battle", "battle_id": "forest_guard",
        }]
        lineup = ["TREANT", "SLIME", "SLIME", "SLIME", "SLIME"]
        catalogs = {**CATALOGS, "monster_keys": {"TREANT", "SLIME"}, "battles": [
            {"battle_id": "forest_guard", "monster_keys": lineup},
        ]}

        compiled = compile_event_sources({"sample": source}, **catalogs)

        self.assertEqual(compiled["battles"]["forest_guard"], lineup)

    def test_validates_and_compiles_fully_qualified_ids(self) -> None:
        sources = {"sample": sample_source()}

        diagnostics = validate_event_sources(sources, **CATALOGS)
        compiled = compile_event_sources(sources, **CATALOGS)

        self.assertEqual(
            [item for item in diagnostics if item.severity == "error"], []
        )
        self.assertEqual(compiled["flags"], ["story.met_alvan"])
        self.assertEqual(tuple(compiled["events"]), ("sample.greeting",))
        self.assertNotIn("note", compiled["events"]["sample.greeting"])

    def test_rejects_unknown_references_and_invalid_full_id(self) -> None:
        source = sample_source()
        source["events"][0]["id"] = "greeting"
        command = source["events"][0]["commands"][0]["else"][0]
        command["message_id"] = "sample.missing"
        source["events"][0]["commands"][0]["condition"]["flag_id"] = (
            "missing_flag"
        )

        codes = {
            item.code
            for item in validate_event_sources({"sample": source}, **CATALOGS)
            if item.severity == "error"
        }

        self.assertIn("invalid_event_id", codes)
        self.assertIn("unknown_message", codes)
        self.assertIn("unknown_flag", codes)

    def test_rejects_unknown_fields_and_invalid_movement(self) -> None:
        source = deepcopy(sample_source())
        source["events"][0]["commands"] = [
            {
                "command": "move_party",
                "direction": "north",
                "steps": 0,
                "typo": True,
            }
        ]

        codes = {
            item.code
            for item in validate_event_sources({"sample": source}, **CATALOGS)
        }

        self.assertEqual(
            {"unknown_field", "invalid_direction", "invalid_steps"} - codes,
            set(),
        )

    def test_rejects_portrait_on_message_command(self) -> None:
        source = deepcopy(sample_source())
        command = source["events"][0]["commands"][0]["else"][0]
        command["portrait_character_key"] = "Alvan"

        codes = {
            item.code
            for item in validate_event_sources({"sample": source}, **CATALOGS)
        }

        self.assertIn("unknown_field", codes)

    def test_accepts_attribute_free_end_event_inside_branch(self) -> None:
        source = deepcopy(sample_source())
        source["events"][0]["commands"][0]["then"] = [
            {"command": "end_event"}
        ]

        diagnostics = validate_event_sources({"sample": source}, **CATALOGS)
        compiled = compile_event_sources({"sample": source}, **CATALOGS)

        self.assertEqual(
            [item for item in diagnostics if item.severity == "error"], []
        )
        self.assertEqual(
            compiled["events"]["sample.greeting"]["commands"][0]["then"],
            [{"command": "end_event"}],
        )

    def test_rejects_attributes_on_end_event(self) -> None:
        source = deepcopy(sample_source())
        source["events"][0]["commands"] = [
            {"command": "end_event", "unexpected": True}
        ]

        codes = {
            item.code
            for item in validate_event_sources({"sample": source}, **CATALOGS)
        }

        self.assertIn("unknown_field", codes)

    def test_accepts_party_recovery_and_known_shop(self) -> None:
        source = deepcopy(sample_source())
        source["events"][0]["commands"] = [
            {"command": "recover_party"},
            {"command": "open_shop", "shop_key": "FAIRY_HAMLET_ITEMS"},
        ]

        diagnostics = validate_event_sources({"sample": source}, **CATALOGS)

        self.assertEqual(
            [item for item in diagnostics if item.severity == "error"], []
        )

    def test_recovery_message_requires_boolean_and_registered_shared_message(self) -> None:
        source = sample_source()
        command = {"command": "recover_party", "show_message": True}
        source["events"][0]["commands"] = [command]
        simple = {"format_version": 1, "menu": [], "events": [
            {"id": "sample.test", "name": "回復", "commands": [command]},
        ]}
        catalogs = {**CATALOGS, "message_ids": {"common.message_1"}}
        compiled = compile_event_sources({"sample": source}, **catalogs)
        self.assertEqual(EventCatalog.from_document(compiled).event("sample.greeting").commands, (command,))
        self.assertEqual(parse_playthrough(simple).event("sample.test").commands, (command,))
        self.assertEqual([d.code for d in validate_event_sources({"sample": source}, **CATALOGS)], ["unknown_message"])
        command["show_message"] = False
        self.assertEqual(validate_event_sources({"sample": source}, **CATALOGS), [])
        for invalid in (1, "true", None):
            command["show_message"] = invalid
            self.assertEqual([d.code for d in validate_event_sources({"sample": source}, **catalogs)], ["invalid_show_message"])
            with self.assertRaises(ValueError):
                parse_playthrough(simple)
        command.update(command="recover_party_without_revive", show_message=True)
        self.assertEqual([d.code for d in validate_event_sources({"sample": source}, **catalogs)], ["unknown_field"])
        with self.assertRaises(ValueError):
            parse_playthrough(simple)

    def test_rejects_unknown_shop(self) -> None:
        source = deepcopy(sample_source())
        source["events"][0]["commands"] = [
            {"command": "open_shop", "shop_key": "MISSING"}
        ]

        codes = {
            item.code
            for item in validate_event_sources({"sample": source}, **CATALOGS)
        }

        self.assertIn("unknown_shop", codes)


if __name__ == "__main__":
    unittest.main()
