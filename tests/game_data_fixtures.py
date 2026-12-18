"""Deterministic inputs for tests that exercise rules, scenes, and UI."""

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace
from functools import lru_cache
import json
from pathlib import Path
from unittest.mock import patch

from tools._bootstrap import APP_ROOT as _APP_ROOT

import game_data
from item import Item
from member import Member
from monster import MonsterDefinition
from shop import Shop
from skill import Skill
from spell import Spell
from spell_effect import SpellEffectDefinition, load_spell_effects
from text_catalog import TextCatalog


FIXTURE_DIR = Path(__file__).with_name("fixtures")
MOCK_PARTY_CHARACTER_KEYS = ("Fiora", "Cerion", "Alvan", "Elika", "Ragna", "Dain")
MOCK_BACK_ROW_CHARACTER_KEYS = frozenset(("Cerion", "Elika"))


def effects_with_test_sounds(*keys: str) -> dict[str, SpellEffectDefinition]:
    """Give timing tests their own sounds independently of the catalog assignments."""
    effects = dict(load_spell_effects(FIXTURE_DIR / "effects" / "spells.json"))
    for index, key in enumerate(keys):
        effects[key] = replace(effects[key], se_id=f"test_sound_{index}")
    return effects


@lru_cache(maxsize=None)
def _read_records(filename: str) -> list[dict[str, object]]:
    with (FIXTURE_DIR / filename).open(encoding="utf-8") as source:
        return json.load(source)


def load_fixture_records(filename: str) -> list[dict[str, object]]:
    """Return fresh records so each test can replace its scenario inputs."""
    return deepcopy(_read_records(filename))


def load_fixture_texts() -> TextCatalog:
    return TextCatalog.from_records(load_fixture_records("texts.json"))


@contextmanager
def use_fixture_game_data() -> Iterator[None]:
    with patch.object(game_data, "load_record_array", new=load_fixture_records):
        yield


def load_mock_character_records() -> tuple[dict[str, object], ...]:
    with use_fixture_game_data():
        return game_data.load_character_records()


def load_mock_items() -> dict[str, Item]:
    with use_fixture_game_data():
        return game_data.load_items()


def load_fixture_monsters() -> tuple[MonsterDefinition, ...]:
    with use_fixture_game_data():
        return game_data.load_monsters()


def load_mock_skills() -> dict[str, Skill]:
    with use_fixture_game_data():
        return game_data.load_skills()


def load_mock_spells() -> dict[str, Spell]:
    with use_fixture_game_data():
        return game_data.load_spells()


def load_fixture_shops(items: dict[str, Item]) -> tuple[Shop, ...]:
    with use_fixture_game_data():
        return game_data.load_shops(items)


def create_fixture_party(
    items: dict[str, Item],
    skills: dict[str, Skill],
    *,
    character_keys: Iterable[str],
    back_row_character_keys: Iterable[str] = (),
    internal_level: int | None = None,
) -> tuple[Member, ...]:
    with use_fixture_game_data():
        return game_data.create_party(
            items, skills,
            character_keys=character_keys,
            back_row_character_keys=back_row_character_keys,
            internal_level=internal_level,
        )


def load_mock_party(
    items: dict[str, Item],
    skills: dict[str, Skill],
    *,
    character_keys: Iterable[str] = MOCK_PARTY_CHARACTER_KEYS,
    internal_level: int | None = None,
) -> tuple[Member, ...]:
    return create_fixture_party(
        items,
        skills,
        character_keys=character_keys,
        back_row_character_keys=MOCK_BACK_ROW_CHARACTER_KEYS,
        internal_level=internal_level,
    )
