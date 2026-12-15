"""Attributes -> stats.

Attributes (STR, INT, ...) are what you put points into.
Stats (HP, physical damage, ...) are what attributes produce.
"""

from .constants import ATTRIBUTES

STATS = (
    "hp", "mp",
    "physical_damage", "magical_damage",   # healing uses magical_damage
    "physical_defense", "magical_defense",
    "attacks_per_turn",    # whole attacks each turn (base 1)
    "extra_attack",        # fills the extra-attack bar on every attack
    "crit_rate", "crit_damage",
    "evasion", "party_initiative",
    "exp_gain", "gold_gain", "item_rarity",
)

# Every character starts with these before attributes. Anything not listed is 0.
BASE_STATS = {
    "hp": 100,
    "mp": 0,
    "physical_defense": 5,
    "magical_defense": 5,
    "attacks_per_turn": 1,
}

# attribute -> {stat: points of stat per attribute point}
ATTRIBUTE_EFFECTS = {
    "STR": {"physical_damage": 1.0, "physical_defense": 0.5, "hp": 0.25},
    "INT": {"magical_damage": 1.0, "magical_defense": 0.5, "mp": 1.5},
    "DEX": {"physical_damage": 0.25, "magical_damage": 0.25,
            "extra_attack": 0.1, "crit_damage": 1.0},
    "VIT": {"hp": 1.0, "physical_defense": 1.0, "magical_defense": 0.25},
    "AGI": {"evasion": 1.0, "extra_attack": 0.2, "party_initiative": 1.0},
    "LUK": {"crit_rate": 1.0, "exp_gain": 0.2, "gold_gain": 0.2, "item_rarity": 0.01},
}

# Weapon types that change an attribute's effects (replaces the base value).
WEAPON_OVERRIDES = {
    "bow": {"DEX": {"physical_damage": 1.5, "magical_damage": 1.5}},
}

# Which attribute governs each equipment requirement (mechanics come later).
MAIN_ATTRIBUTE_FOR = {
    "equipment_weight": "STR",
    "equipment_complexity": "INT",
    "weapon_handling": "DEX",
}


def effects_for(weapon_type=None):
    """The ATTRIBUTE_EFFECTS table with weapon overrides applied."""
    table = dict((a, dict(e)) for a, e in ATTRIBUTE_EFFECTS.items())
    for attr, changes in WEAPON_OVERRIDES.get(weapon_type, {}).items():
        table[attr].update(changes)
    return table


def derive_stats(attributes, weapon_type=None):
    """attributes: {"STR": 10, ...} -> {"hp": ..., ...}"""
    stats = dict((s, float(BASE_STATS.get(s, 0))) for s in STATS)
    for attr, effects in effects_for(weapon_type).items():
        points = attributes.get(attr, 0)
        for stat, per_point in effects.items():
            stats[stat] += points * per_point
    return stats


EXTRA_ATTACK_BAR_SIZE = 10


class ExtraAttackBar(object):
    """Every attack adds the character's extra_attack stat to the bar. When
    the bar is full, the next attack is done twice and the bar drops by
    EXTRA_ATTACK_BAR_SIZE.
    Example: 10 AGI = 2 per attack -> the 6th attack is doubled."""

    def __init__(self, fill=0.0):
        self.fill = fill

    def attack(self, extra_attack):
        """Call once per attack. Returns how many times it hits (1 or 2)."""
        hits = 1
        if self.fill >= EXTRA_ATTACK_BAR_SIZE:
            self.fill -= EXTRA_ATTACK_BAR_SIZE
            hits = 2
        self.fill += extra_attack
        return hits
