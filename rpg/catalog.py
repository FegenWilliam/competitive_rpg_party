"""Item catalog: the base version of every item in the game.

Add an item by adding an entry to ITEMS. create_item() turns an entry into
a real item at a chosen rarity (which sets how many modifier slots it has).

Entry fields:
    type:          "weapon", "subweapon" or "equipment"
    weapon_type / subweapon_type / kind
    requirements:  {"STR": 15, "DEX": 10}
    name:          the item's own name, when the key is an enhanced example
                   ("Butcher's Axe+3" -> "Butcher's Axe")
    attack:        weapon ATK before enhancement
    enhancement:   times enhanced (the "+3"); each step is a mod or an ATK buff
    enhancement_attack: ATK added by enhancement ("ATK: 75+15" -> 15)
    rarity:        the item's usual rarity (default "normal"); create_item()
                   can still ask for another one
    mods:          filled modifier slots, e.g. [{"stat": "extra_attack", "value": 2}],
                   skill mods {"stat", "value", "applies_to"} or effect
                   mods {"effect", "value"} (see equipment.EFFECTS); "level"
                   when a mod was improved (Bone Spear's +2 = level 2)
                   (the rest of the rarity's slots stay empty)
    element:       e.g. "wind" (elements not designed yet)
    mimics:        tomes: the weapon type it acts as ("staff")
    ...plus any special field of that type (cleave, innate_spell, attack_range...)
"""

from .equipment import Equipment, Subweapon, Weapon

# The game's base items. The early reference items (Iron Sword, Bone
# Spear+2, ...) were deleted on 2026-12-18 (outdated by the Inherent /
# Implicit rework); the designer gives new examples after equipment. The
# old ones live on only as test fixtures (tests/example_items.py).
ITEMS = {}


def create_item(name, rarity=None, items=None):
    """rarity defaults to the entry's own (or "normal").
    Tomes are always Unique whatever rarity is passed.
    items: the table to look in (default ITEMS)."""
    entry = dict((ITEMS if items is None else items)[name])
    item_type = entry.pop("type")
    default_rarity = entry.pop("rarity", "normal")
    rarity = rarity or default_rarity
    name = entry.pop("name", name)
    if item_type == "weapon":
        return Weapon(name, entry.pop("weapon_type"), rarity=rarity, **entry)
    if item_type == "subweapon":
        return Subweapon(name, entry.pop("subweapon_type"), rarity=rarity, **entry)
    return Equipment(name, entry.pop("kind"), rarity=rarity, **entry)
