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

ITEMS = {
    # --- Weapons -----------------------------------------------------------
    "Iron Sword": {
        "type": "weapon",
        "weapon_type": "sword",
        "requirements": {"STR": 15, "DEX": 10},
        "attack": 16,
        "cleave": 0,
    },
    # Enhanced twice: +1 Extra Attack, then the same mod again, which
    # improved it to +2 instead of taking a second slot.
    "Bone Spear+2": {
        "type": "weapon",
        "name": "Bone Spear",
        "weapon_type": "spear",
        "requirements": {"STR": 45, "INT": 15},
        "attack": 34,
        "enhancement": 2,
        "mods": [{"stat": "extra_attack", "value": 2, "level": 2}],
    },
    # Enhanced three times: 2 mods + 1 ATK buff. "ATK: 75+15".
    "Butcher's Axe+3": {
        "type": "weapon",
        "name": "Butcher's Axe",
        "weapon_type": "axe",
        "requirements": {"STR": 120},
        "attack": 75,
        "enhancement": 3,
        "enhancement_attack": 15,
        "rarity": "rare",
        "mods": [{"stat": "extra_attack", "value": 1},
                 {"stat": "STR", "value": 20}],
    },
    # Enhanced twice: both steps were mods.
    "Swirling Staff+2": {
        "type": "weapon",
        "name": "Swirling Staff",
        "weapon_type": "staff",
        "requirements": {"INT": 150},
        "attack": 60,
        "element": "wind",
        "innate_spell": "Gale",
        "enhancement": 2,
        "mods": [{"stat": "magical_defense", "value": -10, "applies_to": "innate_spell"},
                 {"stat": "mp", "value": 50}],
    },
    # The first Unique. Hyper late game, very powerful. Super rare loot from
    # one of the hardest dungeons. Elven is an element unique to this bow.
    "Elf Queen's Bow": {
        "type": "weapon",
        "weapon_type": "bow",
        "requirements": {"DEX": 300},
        "attack": 45,
        "barrage_gain": 1,
        "barrage_cap": 20,
        "barrage_save": 20,
        "rarity": "unique",
        "mods": [{"effect": "max_barrage_gain", "value": 1},
                 {"effect": "set_quiver_element", "value": "elven"},
                 {"effect": "elven_bonus_damage", "value": 100},
                 {"stat": "physical_damage", "value": 25},
                 {"effect": "defense_bypass", "value": 20},
                 {"effect": "magical_damage_to_attack", "value": 50}],
    },
    # --- Tomes (all Unique, Rare Special) ---------------------------------
    # Mimics a staff, so it has staff things (innate spell, element).
    "Tome of Volcano": {
        "type": "weapon",
        "weapon_type": "tome",
        "requirements": {"STR": 100, "INT": 200},
        "attack": 60,
        "innate_spell": "Volcano",
        "element": "fire",
        "mimics": "staff",   # staff range, magical, basic attack Bolt
        "mods": [{"effect": "innate_spell_mp_cost", "value": 50},
                 {"effect": "innate_spell_damage", "value": 200},
                 {"effect": "innate_spell_ignores_defense", "value": True},
                 {"effect": "after_innate_spell_gain", "value": {"INT": 100}},
                 {"effect": "after_innate_spell_gain", "value": {"magical_defense": 250}},
                 {"effect": "only_element_spells", "value": "fire"}],
    },
    # --- Subweapons -------------------------------------------------------
    # Enhanced 3 times: the defense reduction took 2 steps (improved once),
    # then the Poison. Mod wording isn't final (e.g. "Armor Break 20").
    "Mythril Dagger+3": {
        "type": "subweapon",
        "name": "Mythril Dagger",
        "subweapon_type": "dagger",
        "requirements": {"STR/DEX": 45},   # "45 STR or DEX"
        "attack": 35,
        "enhancement": 3,
        "mods": [{"effect": "armor_break", "value": 20, "level": 2},
                 {"effect": "poison", "value": 20}],
    },
    "Leather Quiver+1": {
        "type": "subweapon",
        "name": "Leather Quiver",
        "subweapon_type": "quiver",
        "requirements": {"DEX": 25},
        "bow_attack": 12,
        "rarity": "legendary",
        "enhancement": 1,
        "mods": [{"effect": "barrage_cap_bonus", "value": 1}],
    },
    "Glowing Orb+1": {
        "type": "subweapon",
        "name": "Glowing Orb",
        "subweapon_type": "orb",
        "requirements": {"INT": 150},
        "stat_bonuses": {"mp": 250, "magical_defense": 25},
        "enhancement": 1,
        "mods": [{"stat": "magical_damage", "value": 5}],   # "+5 MATK"
    },
    "Mark of The Nimble III": {
        "type": "subweapon",
        "subweapon_type": "mark",
        "mark_type": "nimble",
        "mark_bonus": {"movement": 3, "physical_defense": -50, "magical_defense": -50},
    },
}


def create_item(name, rarity=None):
    """rarity defaults to the entry's own (or "normal").
    Tomes are always Unique whatever rarity is passed."""
    entry = dict(ITEMS[name])
    item_type = entry.pop("type")
    default_rarity = entry.pop("rarity", "normal")
    rarity = rarity or default_rarity
    name = entry.pop("name", name)
    if item_type == "weapon":
        return Weapon(name, entry.pop("weapon_type"), rarity=rarity, **entry)
    if item_type == "subweapon":
        return Subweapon(name, entry.pop("subweapon_type"), rarity=rarity, **entry)
    return Equipment(name, entry.pop("kind"), rarity=rarity, **entry)
