"""Items: slots, rarity, base items, affixes, random generation."""

from .stats import (Modifier, FLAT, PCT, FRACTION_STATS, PRIMARY_STATS,
                    format_stat, STAT_LABELS)
from .ui import c

SLOTS = ("weapon", "offhand", "head", "chest", "ring", "trinket")
SLOT_LABELS = {
    "weapon": "Weapon", "offhand": "Offhand", "head": "Head",
    "chest": "Chest", "ring": "Ring", "trinket": "Trinket",
}

RARITY_ORDER = ("common", "uncommon", "rare", "epic", "legendary")
RARITY_INFO = {
    #              affixes  drop weight  value mult  colour
    "common":    {"affixes": 0, "weight": 55, "value": 1.0, "color": "white"},
    "uncommon":  {"affixes": 1, "weight": 28, "value": 1.6, "color": "green"},
    "rare":      {"affixes": 2, "weight": 12, "value": 2.5, "color": "blue"},
    "epic":      {"affixes": 3, "weight": 4, "value": 4.0, "color": "magenta"},
    "legendary": {"affixes": 4, "weight": 1, "value": 7.0, "color": "orange"},
}

# Base items: every item of this base has these mods (scaled by item level).
BASE_ITEMS = {
    "weapon": [
        {"name": "Sword", "mods": [("attack", FLAT, 6)]},
        {"name": "Axe", "mods": [("attack", FLAT, 7), ("speed", FLAT, -1)]},
        {"name": "Dagger", "mods": [("attack", FLAT, 4), ("crit_chance", FLAT, 0.05)]},
        {"name": "Bow", "mods": [("attack", FLAT, 5), ("speed", FLAT, 1)]},
        {"name": "Staff", "mods": [("magic", FLAT, 6)]},
        {"name": "Wand", "mods": [("magic", FLAT, 4), ("speed", FLAT, 1)]},
    ],
    "offhand": [
        {"name": "Shield", "mods": [("defense", FLAT, 4)]},
        {"name": "Buckler", "mods": [("defense", FLAT, 2), ("dodge", FLAT, 0.02)]},
        {"name": "Tome", "mods": [("magic", FLAT, 3)]},
        {"name": "Quiver", "mods": [("attack", FLAT, 2), ("crit_damage", FLAT, 0.1)]},
    ],
    "head": [
        {"name": "Helm", "mods": [("defense", FLAT, 3)]},
        {"name": "Hood", "mods": [("dodge", FLAT, 0.02)]},
        {"name": "Circlet", "mods": [("magic", FLAT, 2)]},
    ],
    "chest": [
        {"name": "Plate", "mods": [("defense", FLAT, 5), ("max_hp", FLAT, 10)]},
        {"name": "Leather", "mods": [("defense", FLAT, 2), ("dodge", FLAT, 0.03)]},
        {"name": "Robe", "mods": [("magic", FLAT, 3), ("max_hp", FLAT, 5)]},
    ],
    "ring": [
        {"name": "Band", "mods": [("max_hp", FLAT, 8)]},
        {"name": "Signet", "mods": [("crit_damage", FLAT, 0.10)]},
    ],
    "trinket": [
        {"name": "Charm", "mods": [("speed", FLAT, 1)]},
        {"name": "Idol", "mods": [("vit", FLAT, 1)]},
    ],
}

# Random affixes rolled on top of the base, count set by rarity.
AFFIXES = [
    {"name": "of the Bull", "pos": "suffix", "stat": "str", "kind": FLAT, "value": 2},
    {"name": "of the Fox", "pos": "suffix", "stat": "dex", "kind": FLAT, "value": 2},
    {"name": "of the Owl", "pos": "suffix", "stat": "int", "kind": FLAT, "value": 2},
    {"name": "of the Bear", "pos": "suffix", "stat": "vit", "kind": FLAT, "value": 2},
    {"name": "Vicious", "pos": "prefix", "stat": "attack", "kind": PCT, "value": 0.08},
    {"name": "Arcane", "pos": "prefix", "stat": "magic", "kind": PCT, "value": 0.08},
    {"name": "Sturdy", "pos": "prefix", "stat": "defense", "kind": PCT, "value": 0.10},
    {"name": "Vital", "pos": "prefix", "stat": "max_hp", "kind": PCT, "value": 0.08},
    {"name": "Swift", "pos": "prefix", "stat": "speed", "kind": FLAT, "value": 1},
    {"name": "Keen", "pos": "prefix", "stat": "crit_chance", "kind": FLAT, "value": 0.03},
    {"name": "Brutal", "pos": "prefix", "stat": "crit_damage", "kind": FLAT, "value": 0.15},
    {"name": "Evasive", "pos": "prefix", "stat": "dodge", "kind": FLAT, "value": 0.02},
]


def scale_value(stat, kind, base, ilvl, roll=1.0):
    """Scale a base modifier value to an item level. roll adds variance."""
    steps = max(0, ilvl - 1)
    if kind == PCT:
        return round(base * (1 + 0.03 * steps) * roll, 3)
    if stat in FRACTION_STATS:
        return round(base * (1 + 0.04 * steps) * roll, 3)
    if stat in PRIMARY_STATS:
        rate = 0.25
    else:
        rate = 0.20
    value = int(round(base * (1 + rate * steps) * roll))
    if base > 0:
        return max(1, value)
    return min(-1, value)


class Item(object):
    def __init__(self, uid, name, slot, rarity, ilvl, mods, value, base_name=""):
        self.uid = uid
        self.name = name
        self.slot = slot
        self.rarity = rarity
        self.ilvl = ilvl
        self.mods = mods
        self.value = value
        self.base_name = base_name

    @property
    def sell_value(self):
        from .config import SELL_RATIO
        return max(1, int(self.value * SELL_RATIO))

    def label(self):
        color = RARITY_INFO[self.rarity]["color"]
        return c("[{}]".format(self.name), color) + c(" i{}".format(self.ilvl), "dim")

    def describe(self):
        lines = ["{}  ({} {})".format(self.label(), self.rarity.title(),
                                      SLOT_LABELS[self.slot])]
        for m in self.mods:
            lines.append("    " + m.describe())
        lines.append(c("    Value: {}g".format(self.value), "dim"))
        return lines

    def to_dict(self):
        return {
            "uid": self.uid, "name": self.name, "slot": self.slot,
            "rarity": self.rarity, "ilvl": self.ilvl, "value": self.value,
            "base_name": self.base_name,
            "mods": [m.to_dict() for m in self.mods],
        }

    @classmethod
    def from_dict(cls, d):
        return cls(d["uid"], d["name"], d["slot"], d["rarity"], d["ilvl"],
                   [Modifier.from_dict(m) for m in d["mods"]], d["value"],
                   d.get("base_name", ""))


def new_uid(rng):
    return "{:08x}".format(rng.getrandbits(32))


def roll_rarity(rng, luck=0.0):
    """Pick a rarity. luck > 0 multiplies higher tiers' weights."""
    weights = []
    for i, r in enumerate(RARITY_ORDER):
        weights.append(RARITY_INFO[r]["weight"] * ((1.0 + luck) ** i))
    return rng.choices(RARITY_ORDER, weights=weights)[0]


def find_base(base_name):
    for slot, bases in BASE_ITEMS.items():
        for base in bases:
            if base["name"] == base_name:
                return slot, base
    raise KeyError(base_name)


def generate_item(rng, ilvl, rarity=None, slot=None, base_name=None, luck=0.0):
    ilvl = max(1, ilvl)
    if base_name:
        slot, base = find_base(base_name)
    else:
        slot = slot or rng.choice(SLOTS)
        base = rng.choice(BASE_ITEMS[slot])
    rarity = rarity or roll_rarity(rng, luck)

    mods = [Modifier(stat, kind, scale_value(stat, kind, value, ilvl))
            for stat, kind, value in base["mods"]]

    count = RARITY_INFO[rarity]["affixes"]
    affixes = rng.sample(AFFIXES, count)
    for a in affixes:
        roll = rng.uniform(0.8, 1.2)
        mods.append(Modifier(a["stat"], a["kind"],
                             scale_value(a["stat"], a["kind"], a["value"], ilvl, roll)))

    prefix = next((a["name"] for a in affixes if a["pos"] == "prefix"), None)
    suffix = next((a["name"] for a in affixes if a["pos"] == "suffix"), None)
    name = base["name"]
    if prefix:
        name = prefix + " " + name
    if suffix:
        name = name + " " + suffix

    value = int((10 + ilvl * 5) * RARITY_INFO[rarity]["value"])
    return Item(new_uid(rng), name, slot, rarity, ilvl, mods, value, base["name"])


def describe_diff(before, after):
    """Short text of derived-stat changes, e.g. '+4 Attack, -1.0% Dodge'."""
    parts = []
    for k in before:
        delta = after[k] - before[k]
        if abs(delta) < 1e-6:
            continue
        sign = "+" if delta > 0 else "-"
        text = "{}{} {}".format(sign, format_stat(k, abs(delta)), STAT_LABELS[k])
        parts.append(c(text, "green" if delta > 0 else "red"))
    return ", ".join(parts) if parts else c("no change", "dim")
