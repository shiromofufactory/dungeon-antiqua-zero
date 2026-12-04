"""Apply proficiency growth caused by using a spell from the field menu."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import isqrt

if __package__ == "systems":
    from member import (
        SPELL_PROFICIENCY_KINDS,
        WEAPON_PROFICIENCY_KINDS,
        Member,
        ProficiencyKind,
    )
else:
    from ..member import (
        SPELL_PROFICIENCY_KINDS,
        WEAPON_PROFICIENCY_KINDS,
        Member,
        ProficiencyKind,
    )


@dataclass(frozen=True)
class MenuSpellProficiencyGrowth:
    """One menu spell's applied before/after proficiency totals."""

    kind: ProficiencyKind
    before_total: int
    after_total: int

    @property
    def applied_amount(self) -> int:
        return self.after_total - self.before_total


def menu_spell_proficiency_gain(
    member: Member,
    kind: ProficiencyKind,
    *,
    party: Sequence[Member],
    mp_spent: int,
) -> int:
    """Return the non-negative proficiency award for one menu spell use."""

    if not isinstance(member, Member):
        raise TypeError("member must be a Member")
    if not isinstance(kind, ProficiencyKind):
        raise TypeError("kind must be a ProficiencyKind")
    if kind not in SPELL_PROFICIENCY_KINDS:
        raise ValueError("kind must identify a spell school")
    if isinstance(mp_spent, bool) or not isinstance(mp_spent, int):
        raise TypeError("mp_spent must be an integer")
    if mp_spent < 0:
        raise ValueError("mp_spent must not be negative")

    proficiency = member.proficiency(kind)
    reference_kinds = WEAPON_PROFICIENCY_KINDS | {ProficiencyKind.MYSTIC, ProficiencyKind.NETHER}
    highest_party_level = max(
        party_member.proficiency(reference_kind).level
        for party_member in party
        for reference_kind in reference_kinds
    )
    level_factor = (
        int(proficiency.aptitude) + highest_party_level - proficiency.level
    )
    return max(0, isqrt(mp_spent) * level_factor) * member.proficiency_gain_multiplier


def apply_menu_spell_proficiency_growth(
    member: Member,
    kind: ProficiencyKind,
    *,
    party: Sequence[Member],
    mp_spent: int,
    proficiency_level_limit: int | None = None,
) -> MenuSpellProficiencyGrowth:
    """Apply one menu spell's proficiency and any resulting max-MP growth."""

    amount = menu_spell_proficiency_gain(member, kind, party=party, mp_spent=mp_spent)
    proficiency = member.proficiency(kind)
    before_total = proficiency.level * 100 + proficiency.progress
    before_level = proficiency.level
    before_maximum_spell_level = member.maximum_spell_level()
    proficiency.add_progress(amount, level_limit=proficiency_level_limit)
    after_total = proficiency.level * 100 + proficiency.progress

    if proficiency.level > before_level:
        member.apply_max_mp_growth(
            maximum_spell_level_increased=(
                member.maximum_spell_level() > before_maximum_spell_level
            )
        )

    return MenuSpellProficiencyGrowth(kind, before_total, after_total)


__all__ = [
    "MenuSpellProficiencyGrowth",
    "SPELL_PROFICIENCY_KINDS",
    "apply_menu_spell_proficiency_growth",
    "menu_spell_proficiency_gain",
]
