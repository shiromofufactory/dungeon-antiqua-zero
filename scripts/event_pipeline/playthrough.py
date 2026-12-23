"""Validate developer-authored playthrough operations against shared records."""

from collections.abc import Mapping

from app.resources.playthrough import parse_playthrough, validate_menu_dungeons
from .events import EventDiagnostic, _validate_command_list, _validate_condition


def validate_playthrough_sources(data, dungeons, *, catalogs, battle_ids):
    diagnostics = []
    if isinstance(data, dict):
        condition_refs = {
            name: catalogs[name] for name in ("flag_ids", "character_keys", "item_keys")
        }
        command_refs = {
            **condition_refs,
            **{name: catalogs[name] for name in (
                "npc_keys", "equipment_item_keys_by_slot", "shop_keys", "message_ids",
                "bgm_ids", "se_ids",
            )},
        }
        if isinstance(data.get("events"), list):
            event_ids = {
                event["id"] for event in data["events"]
                if isinstance(event, dict) and isinstance(event.get("id"), str)
            }
            for index, event in enumerate(data["events"]):
                if isinstance(event, dict):
                    _validate_command_list(
                        event.get("commands"), diagnostics, f"events[{index}].commands",
                        **command_refs, battle_ids=battle_ids, event_ids=event_ids, simple_context=True,
                    )
        if isinstance(data.get("menu"), list):
            for index, entry in enumerate(data["menu"]):
                if isinstance(entry, dict) and "condition" in entry:
                    _validate_condition(
                        entry["condition"], diagnostics, f"menu[{index}].condition", simple_context=True, **condition_refs,
                    )
    try:
        catalog = parse_playthrough(data, bgm_ids=catalogs["bgm_ids"])
        validate_menu_dungeons(catalog, {
            dungeon["id"] for dungeon in dungeons
            if isinstance(dungeon, Mapping) and isinstance(dungeon.get("id"), str)
        })
        for dungeon in dungeons:
            if not isinstance(dungeon, Mapping) or not isinstance(dungeon.get("steps"), list):
                continue
            for step in dungeon["steps"]:
                if (isinstance(step, Mapping) and step.get("type") == "simple_event"
                        and step.get("event_id") not in catalog.events):
                    diagnostics.append(EventDiagnostic(
                        "error", "referenced_simple_event", f"dungeons.{dungeon.get('id')}.{step.get('id')}",
                        f"簡易ダンジョンが未登録の簡易イベントを参照しています: {step.get('event_id')}",
                    ))
    except (TypeError, ValueError) as error:
        diagnostics.append(EventDiagnostic("error", "invalid_playthrough", "playthrough", str(error)))
    return diagnostics
