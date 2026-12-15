"""Equipment and requirements.

Every piece of gear can require STR (weight), INT (complexity) and/or DEX
(handling). Requirements are raw attribute values checked per item:
an item with STR 40 needs 40 STR.

Gear you don't meet the requirements for can still be equipped, but the
party can't enter a dungeon until it's fixed (or that member stays home).
"""

from .constants import WEAPON_TYPES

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
    def __init__(self, name, kind, requirements=None):
        if kind not in SLOTS_FOR_KIND:
            raise ValueError("Unknown equipment kind: {}".format(kind))
        requirements = dict(requirements or {})
        for attr in requirements:
            if attr not in REQUIREMENT_ATTRIBUTES:
                raise ValueError("{} can't be a requirement.".format(attr))
        self.name = name
        self.kind = kind
        self.requirements = requirements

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
                "requirements": dict(self.requirements)}


class Weapon(Equipment):
    def __init__(self, name, weapon_type, requirements=None):
        if weapon_type not in WEAPON_TYPES:
            raise ValueError("Unknown weapon type: {}".format(weapon_type))
        allowed = WEAPON_REQUIREMENTS[weapon_type]
        for attr in (requirements or {}):
            if attr not in allowed:
                raise ValueError("A {} can't require {} (allowed: {}).".format(
                    weapon_type, attr, ", ".join(allowed)))
        super(Weapon, self).__init__(name, "weapon", requirements)
        self.weapon_type = weapon_type

    def to_dict(self):
        d = super(Weapon, self).to_dict()
        d["type"] = "weapon"
        d["weapon_type"] = self.weapon_type
        return d


def item_from_dict(d):
    if d is None:
        return None
    if d["type"] == "weapon":
        return Weapon(d["name"], d["weapon_type"], d["requirements"])
    return Equipment(d["name"], d["kind"], d["requirements"])
