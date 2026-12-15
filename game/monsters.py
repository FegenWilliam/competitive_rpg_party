"""Monster templates and scaling by difficulty."""

# Base stats are for difficulty 1. action uses the same names as hero actions.
MONSTERS = {
    # Goblin Warrens
    "goblin": {"name": "Goblin", "hp": 28, "attack": 8, "defense": 2, "speed": 6, "action": "strike"},
    "goblin_archer": {"name": "Goblin Archer", "hp": 20, "attack": 7, "defense": 1, "speed": 8, "action": "volley"},
    "goblin_shaman": {"name": "Goblin Shaman", "hp": 22, "attack": 6, "defense": 1, "speed": 5, "action": "fireball"},
    "goblin_king": {"name": "Goblin King", "hp": 60, "attack": 10, "defense": 4, "speed": 6, "action": "strike"},
    # Sunken Crypt
    "skeleton": {"name": "Skeleton", "hp": 26, "attack": 8, "defense": 4, "speed": 5, "action": "strike"},
    "ghoul": {"name": "Ghoul", "hp": 32, "attack": 9, "defense": 2, "speed": 7, "action": "backstab"},
    "lich_acolyte": {"name": "Lich Acolyte", "hp": 20, "attack": 7, "defense": 1, "speed": 6, "action": "heal"},
    "bone_lord": {"name": "Bone Lord", "hp": 70, "attack": 10, "defense": 6, "speed": 5, "action": "fireball"},
    # Ember Depths
    "imp": {"name": "Imp", "hp": 18, "attack": 8, "defense": 1, "speed": 10, "action": "backstab"},
    "magma_golem": {"name": "Magma Golem", "hp": 45, "attack": 9, "defense": 6, "speed": 3, "action": "strike"},
    "fire_cultist": {"name": "Fire Cultist", "hp": 22, "attack": 8, "defense": 2, "speed": 6, "action": "fireball"},
    "ember_drake": {"name": "Ember Drake", "hp": 80, "attack": 11, "defense": 5, "speed": 7, "action": "fireball"},
    # Frost Spire
    "ice_wolf": {"name": "Ice Wolf", "hp": 26, "attack": 9, "defense": 2, "speed": 9, "action": "backstab"},
    "frost_knight": {"name": "Frost Knight", "hp": 38, "attack": 9, "defense": 7, "speed": 4, "action": "strike"},
    "snow_witch": {"name": "Snow Witch", "hp": 22, "attack": 8, "defense": 2, "speed": 6, "action": "heal"},
    "frost_giant": {"name": "Frost Giant", "hp": 95, "attack": 12, "defense": 7, "speed": 4, "action": "strike"},
    # The Abyss
    "void_spawn": {"name": "Void Spawn", "hp": 30, "attack": 9, "defense": 3, "speed": 7, "action": "strike"},
    "mind_flayer": {"name": "Mind Flayer", "hp": 26, "attack": 9, "defense": 3, "speed": 7, "action": "fireball"},
    "abyssal_horror": {"name": "Abyssal Horror", "hp": 110, "attack": 13, "defense": 7, "speed": 6, "action": "fireball"},
}

BOSS_HP_MULT = 2.5
BOSS_ATK_MULT = 1.3

# Per-difficulty growth multipliers.
HP_GROWTH = 1.16
ATK_GROWTH = 1.12
DEF_GROWTH = 1.08


def monster_stats(key, difficulty, boss=False):
    """Scaled combat stats dict (same keys combat.Combatant expects)."""
    t = MONSTERS[key]
    steps = max(0, difficulty - 1)
    # Exponential so monsters always outgrow a party eventually: every crawl
    # ends in a wipe, and better prep just pushes that point deeper.
    hp = t["hp"] * (HP_GROWTH ** steps)
    atk = t["attack"] * (ATK_GROWTH ** steps)
    if boss:
        hp *= BOSS_HP_MULT
        atk *= BOSS_ATK_MULT
    return {
        "max_hp": int(hp),
        "attack": atk,
        "magic": atk,
        "defense": t["defense"] * (DEF_GROWTH ** steps),
        "speed": t["speed"],
        "crit_chance": 0.05,
        "crit_damage": 1.5,
        "dodge": 0.02,
    }
