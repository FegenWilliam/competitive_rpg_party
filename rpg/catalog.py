"""Item catalog: the base version of every item in the game.

Add an item by adding an entry to ITEMS. create_item() turns an entry into
a real item at a chosen rarity (which sets how many modifier slots it has).

Entry fields:
    type:          "weapon", "subweapon" or "equipment"
    weapon_type / subweapon_type / kind
    requirements:  {"STR": 15, "DEX": 10}
    attack:        weapon ATK
    rarity:        the item's usual rarity (default "normal"); create_item()
                   can still ask for another one
    mods:          filled modifier slots, e.g. [{"stat": "extra_attack", "value": 2}]
                   (the rest of the rarity's slots stay empty)
    ...plus any special field of that type (cleave, innate_skill, reach...)
"""

from .equipment import Equipment, Subweapon, Weapon

ITEMS = {
    # --- Weapons -----------------------------------------------------------
    "Iron Sword": {
        "type": "weapon",
        "weapon_type": "sword",
        "requirements": {"STR": 15, "DEX": 10},
        "attack": 16,
        "cleave": 0,
    },
    # "+2" = enhanced twice. Enhancement (improving gear, adding mods) is not
    # designed yet - see DESIGN_NOTES.md. For now it's only part of the name.
    "Bone Spear+2": {
        "type": "weapon",
        "weapon_type": "spear",
        "requirements": {"STR": 45, "INT": 15},
        "attack": 34,
        "mods": [{"stat": "extra_attack", "value": 2}],
    },
    # "+3" = enhanced three times. Written as "ATK: 75+15": 75 base, +15
    # (presumably from enhancement - not designed yet). Stored as the total.
    "Bucher's Axe+3": {
        "type": "weapon",
        "weapon_type": "axe",
        "requirements": {"STR": 120},
        "attack": 90,
        "rarity": "rare",
        "mods": [{"stat": "extra_attack", "value": 1},
                 {"stat": "STR", "value": 20}],
    },
}


def create_item(name, rarity=None):
    """rarity defaults to the entry's own (or "normal").
    Tomes are always Unique whatever rarity is passed."""
    entry = dict(ITEMS[name])
    item_type = entry.pop("type")
    default_rarity = entry.pop("rarity", "normal")
    rarity = rarity or default_rarity
    if item_type == "weapon":
        return Weapon(name, entry.pop("weapon_type"), rarity=rarity, **entry)
    if item_type == "subweapon":
        return Subweapon(name, entry.pop("subweapon_type"), rarity=rarity, **entry)
    return Equipment(name, entry.pop("kind"), rarity=rarity, **entry)
