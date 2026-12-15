"""Equipment and requirements.

Every piece of gear can require STR (weight), INT (complexity) and/or DEX
(handling). Requirements are raw attribute values checked per item:
an item with STR 40 needs 40 STR.

Gear you don't meet the requirements for can still be equipped, but the
party can't enter a dungeon until it's fixed (or that member stays home).
The check happens at the dungeon door, and attribute bonuses from gear
count toward it.
"""

from .constants import ATTRIBUTES, WEAPON_TYPES
from .weapon_mechanics import BASE_BARRAGE_CAP

REQUIREMENT_ATTRIBUTES = ("STR", "INT", "DEX")
REQUIREMENT_NAMES = {"STR": "weight", "INT": "complexity", "DEX": "handling"}

# Which requirements each weapon type may have. The values are set per weapon.
WEAPON_REQUIREMENTS = {
    "axe": ("STR",),
    "staff": ("INT",),
    "bow": ("DEX",),
    "spear": ("STR", "INT"),          # INT much lower than STR
    "sword": ("STR", "DEX"),
    "tome": ("STR", "DEX", "INT"),    # which is highest depends on the tome
}

# Which equipment slots an item kind can go in.
SLOTS_FOR_KIND = {
    "weapon": ("weapon",),
    "subweapon": ("subweapon",),      # what fits here is not designed yet
    "helmet": ("helmet",),
    "body_armor": ("body_armor",),
    "gloves": ("gloves",),
    "boots": ("boots",),
    "belt": ("belt",),
    "pants": ("pants",),
    "ring": ("ring_1", "ring_2"),
    "amulet": ("amulet",),
}


class Equipment(object):
    def __init__(self, name, kind, requirements=None, attribute_bonuses=None):
        if kind not in SLOTS_FOR_KIND:
            raise ValueError("Unknown equipment kind: {}".format(kind))
        requirements = dict(requirements or {})
        for attr in requirements:
            if attr not in REQUIREMENT_ATTRIBUTES:
                raise ValueError("{} can't be a requirement.".format(attr))
        attribute_bonuses = dict(attribute_bonuses or {})
        for attr in attribute_bonuses:
            if attr not in ATTRIBUTES:
                raise ValueError("Unknown attribute: {}".format(attr))
        self.name = name
        self.kind = kind
        self.requirements = requirements
        self.attribute_bonuses = attribute_bonuses   # e.g. {"STR": 10}

    def unmet_requirements(self, attributes):
        """{attribute: (needed, have)} for every requirement not met."""
        unmet = {}
        for attr, needed in self.requirements.items():
            have = attributes.get(attr, 0)
            if have < needed:
                unmet[attr] = (needed, have)
        return unmet

    def to_dict(self):
        return {"type": "equipment", "name": self.name, "kind": self.kind,
                "requirements": dict(self.requirements),
                "attribute_bonuses": dict(self.attribute_bonuses)}


# Weapon-only properties and which weapon types may have them.
WEAPON_PROPERTIES = {
    "cleave": ("sword",),        # see weapon_mechanics.cleave_targets
    "barrage_cap": ("bow",),     # see weapon_mechanics.BarrageTracker
}


class Weapon(Equipment):
    def __init__(self, name, weapon_type, requirements=None, attribute_bonuses=None,
                 cleave=0, barrage_cap=None):
        if weapon_type not in WEAPON_TYPES:
            raise ValueError("Unknown weapon type: {}".format(weapon_type))
        allowed = WEAPON_REQUIREMENTS[weapon_type]
        for attr in (requirements or {}):
            if attr not in allowed:
                raise ValueError("A {} can't require {} (allowed: {}).".format(
                    weapon_type, attr, ", ".join(allowed)))
        if cleave and weapon_type not in WEAPON_PROPERTIES["cleave"]:
            raise ValueError("Only swords can cleave.")
        if cleave < 0:
            raise ValueError("Cleave can't be negative.")
        if barrage_cap is not None and weapon_type not in WEAPON_PROPERTIES["barrage_cap"]:
            raise ValueError("Only bows have barrage.")
        if weapon_type == "bow" and barrage_cap is None:
            barrage_cap = BASE_BARRAGE_CAP
        super(Weapon, self).__init__(name, "weapon", requirements, attribute_bonuses)
        self.weapon_type = weapon_type
        self.cleave = cleave
        self.barrage_cap = barrage_cap   # None for non-bows

    def to_dict(self):
        d = super(Weapon, self).to_dict()
        d["type"] = "weapon"
        d["weapon_type"] = self.weapon_type
        d["cleave"] = self.cleave
        d["barrage_cap"] = self.barrage_cap
        return d


def item_from_dict(d):
    if d is None:
        return None
    bonuses = d.get("attribute_bonuses")
    if d["type"] == "weapon":
        return Weapon(d["name"], d["weapon_type"], d["requirements"], bonuses,
                      cleave=d.get("cleave", 0), barrage_cap=d.get("barrage_cap"))
    return Equipment(d["name"], d["kind"], d["requirements"], bonuses)
