"""Test fixtures: the early reference items, deleted from the game's
catalog on 2026-12-18 (outdated). Kept here only so tests of the mechanics
they show (Extra Attack mods, Elven, tomes, marks...) still have items."""

from rpg import catalog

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
    return catalog.create_item(name, rarity, items=ITEMS)
