"""Stat system: primary stats -> derived stats, plus gear modifiers.

Calculation order (see compute_stats):
  1. primary = (base + flat primary mods) * (1 + pct primary mods)
  2. derived = derive_stats(primary, level)
  3. derived = (derived + flat derived mods) * (1 + pct derived mods)
  4. clamp to STAT_CAPS
"""

PRIMARY_STATS = ("str", "dex", "int", "vit")
DERIVED_STATS = ("max_hp", "attack", "magic", "defense", "speed",
                 "crit_chance", "crit_damage", "dodge")
ALL_STATS = PRIMARY_STATS + DERIVED_STATS

STAT_LABELS = {
    "str": "STR", "dex": "DEX", "int": "INT", "vit": "VIT",
    "max_hp": "Max HP", "attack": "Attack", "magic": "Magic",
    "defense": "Defense", "speed": "Speed", "crit_chance": "Crit Chance",
    "crit_damage": "Crit Damage", "dodge": "Dodge",
}

# Stored as fractions (0.05 == 5%). Flat mods on these display as percents.
FRACTION_STATS = ("crit_chance", "crit_damage", "dodge")

STAT_CAPS = {"crit_chance": 0.75, "dodge": 0.50}

FLAT = "flat"
PCT = "pct"


def format_stat(stat, value):
    if stat in FRACTION_STATS:
        return "{:.1f}%".format(value * 100)
    if abs(value - round(value)) < 0.05:
        return str(int(round(value)))
    return "{:.1f}".format(value)


class Modifier(object):
    """One stat bonus on an item: e.g. +5 Attack (flat) or +10% Max HP (pct)."""

    def __init__(self, stat, kind, value):
        if stat not in ALL_STATS:
            raise ValueError("Unknown stat: {}".format(stat))
        if kind not in (FLAT, PCT):
            raise ValueError("Unknown modifier kind: {}".format(kind))
        self.stat = stat
        self.kind = kind
        self.value = value

    def describe(self):
        label = STAT_LABELS[self.stat]
        if self.kind == PCT:
            return "+{:.0f}% {}".format(self.value * 100, label)
        return "+{} {}".format(format_stat(self.stat, self.value), label)

    def to_dict(self):
        return {"stat": self.stat, "kind": self.kind, "value": self.value}

    @classmethod
    def from_dict(cls, d):
        return cls(d["stat"], d["kind"], d["value"])

    def __repr__(self):
        return "Modifier({!r}, {!r}, {!r})".format(self.stat, self.kind, self.value)


def derive_stats(primary, level):
    """Primary stats -> derived combat stats. The core formulas live here."""
    s = primary["str"]
    d = primary["dex"]
    i = primary["int"]
    v = primary["vit"]
    return {
        "max_hp": 40 + v * 8 + level * 4,
        "attack": 2 + s * 1.5 + d * 1.0,
        "magic": 2 + i * 2.0,
        "defense": s * 0.5 + v * 0.5,
        "speed": 5 + d * 0.8,
        "crit_chance": 0.05 + d * 0.005,
        "crit_damage": 1.5,
        "dodge": d * 0.003,
    }


def compute_stats(base_primary, level, modifiers):
    """Returns (primary, derived) dicts after applying all modifiers."""
    flat = dict((k, 0.0) for k in ALL_STATS)
    pct = dict((k, 0.0) for k in ALL_STATS)
    for m in modifiers:
        (flat if m.kind == FLAT else pct)[m.stat] += m.value

    primary = {}
    for k in PRIMARY_STATS:
        primary[k] = (base_primary.get(k, 0) + flat[k]) * (1 + pct[k])

    derived = derive_stats(primary, level)
    for k in DERIVED_STATS:
        value = (derived[k] + flat[k]) * (1 + pct[k])
        if k in STAT_CAPS:
            value = min(value, STAT_CAPS[k])
        derived[k] = value
    return primary, derived
