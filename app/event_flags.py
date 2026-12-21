"""Stable event flags owned by the game's progression rules."""

from collections.abc import Collection
from types import MappingProxyType


FIORA_AWAKENED = "progress.fiora_awakened"
MYSTIC_ULTIMATE_UNSEALED = "progress.mystic_ultimate_unsealed"
REVIVE2_UNSEALED = "progress.revive2_unsealed"
ABYSS_NOVA_UNSEALED = "progress.abyss_nova_unsealed"
HIDEOUT_ENABLED = "progress.hideout_enabled"
PARTY_MAGIC_BOOSTED = "progress.party_magic_boosted"
GOLD_ORE_FORGED = "progress.gold_ore_forged"
ITEM_INDEX_SHOW_ALL = "progress.item_index_show_all"

RESERVED_EVENT_FLAGS = MappingProxyType({
    FIORA_AWAKENED: "孤児院襲撃後にフィオラが覚醒し、通常適性が得意になる",
    MYSTIC_ULTIMATE_UNSEALED: "峠の道で理術の封印を解き、ディストーションを解放",
    REVIVE2_UNSEALED: "大雪原で聖術の封印を解き、リヴァイヴ2を解放",
    ABYSS_NOVA_UNSEALED: "漆黒の森で冥術の封印を解き、アビスノヴァを解放",
    HIDEOUT_ENABLED: "アジト有効。加入枠を超えた仲間はシルヴァリアで待機する",
    PARTY_MAGIC_BOOSTED: "魔力解放。ドラゴンの試練突破後、味方の呪文・装備品・呪文書にかかる魔力減衰を解除する",
    GOLD_ORE_FORGED: "アイゼンタールの鍛冶屋できんのこうせきからアイテムを1つ製造した",
    ITEM_INDEX_SHOW_ALL: "アイテム一覧を全表示する。未入手かつ店頭で見ていない品は「？」で表示し、記録数の分母に総数を表示する",
})
PERMANENT_EVENT_FLAGS = frozenset({FIORA_AWAKENED})

EVENT_SPELL_KEY_BY_FLAG = MappingProxyType({
    MYSTIC_ULTIMATE_UNSEALED: "DISTORTION",
    REVIVE2_UNSEALED: "REVIVE2",
    ABYSS_NOVA_UNSEALED: "ABYSS NOVA",
})
SEALED_SPELL_KEYS = frozenset(EVENT_SPELL_KEY_BY_FLAG.values())


def sub_pc_id(character_key: str, suffix: str) -> str:
    key = character_key.lower().replace("-", "_")
    return f"sub_pc.{key}.{suffix}"


def is_riannor_under_attack(event_flags: Collection[str]) -> bool:
    return "valens.event_1" in event_flags and "riannor.event_3" not in event_flags


def unlocked_event_spell_keys(event_flags: Collection[str]) -> frozenset[str]:
    """Return the party-wide spell unlocks from the current save flags."""

    return frozenset(
        key for flag_id, key in EVENT_SPELL_KEY_BY_FLAG.items() if flag_id in event_flags
    )
