"""Attributes -> stats.

Attributes (STR, INT, ...) are what you put points into.
Stats (HP, physical damage, ...) are what attributes produce.

Threshold system: every effect gives `amount` for each full `per` points.
"5 HP per 5 STR" means 4 STR gives 0 HP and 5 STR gives 5 HP.

Percent stats are stored as whole percents: crit_rate 3 means 3%.
"""

STATS = (
    "hp", "mp",
    "physical_damage", "magical_damage",   # healing uses magical_damage
    "physical_defense", "magical_defense",
    "attacks_per_turn",    # whole attacks each turn (base 1)
    "extra_attack",        # added to the Extra Attack Meter on every attack
    "crit_rate",           # %
    "crit_damage",         # % bonus damage on a crit (base 0: a crit can
                           # matter through weapon synergies, not damage)
    "evasion",             # % chance, limited by evasion_cap
    "evasion_cap",         # %
    "initiative",    # compared with the enemy's to decide who goes first
    "exp_gold_gain",       # % bonus to both exp and gold
    "exp_gain",            # % bonus to exp only (EXP mods)
    "gold_gain",           # % bonus to gold only (Gold mods)
    "lucky_roll",          # % chance to lucky roll an equipment drop
    "movement",            # tiles per move on the battlefield
    "heavy_hitter_damage", # axe only: bonus damage from extra attack x STR
    "damage_bonus",        # % multiplier on PATK/MATK in damage (accessory % Damage)
    "block_chance",        # % chance a hit that lands is Blocked (no hard cap)
    "block_reduction",     # % a Block takes off (base 90, hard cap 95)
    "physical_damage_percent",  # +% PATK (gear): joins the PATK % pool
    "magical_damage_percent",   # +% MATK (gear): joins the MATK % pool
    "hp_percent",          # +% HP (gear mods): joins the HP % pool
    "mp_percent",          # +% MP (gear mods): joins the MP % pool
    "item_physical_defense_percent",  # armor mod: +% of that item's own PDEF
    "item_magical_defense_percent",   # armor mod: +% of that item's own MDEF
    "skill_damage_percent",      # skill damage boost: every damaging skill
    "arts_damage_percent",       # skill damage boost: Weapon Arts
    "spell_damage_percent",      # skill damage boost: every spell
    "fire_spell_damage_percent", "wind_spell_damage_percent",
    "water_spell_damage_percent", "earth_spell_damage_percent",   # by element
    "healing_percent",     # healing x (100 + %), with Powerful Heals
    "healing_efficiency",  # added to the "% of MATK" of healing spells
    "physical_defense_ignore",   # % of the target's PDEF your hits ignore
    "magical_defense_ignore",    # % of the target's MDEF your hits ignore
    "hp_regen",            # % of max HP healed at Turn Start
    "mp_regen",            # flat MP regained at Turn Start
    "heavy_hitter_bonus",  # axes: + this % to Heavy Hitter's multiplier
    "extra_attack_extra_attack",  # spears: an Extra Attack adds this to the meter
    "challenger",          # party total: rare Floor Trials show up more
    "mp_cost_reduction",   # flat MP off every skill's cost
    "mp_cost_percent",     # % off every skill's cost (cost rounds up), hard cap 80
)

# Every character starts with these before attributes. Anything not listed is 0.
BASE_STATS = {
    "hp": 100,
    "mp": 20,              # enough for one early skill (designer, 2026-12-26)
    "physical_defense": 5,
    "magical_defense": 5,
    "attacks_per_turn": 1,
    "evasion_cap": 50,
    "movement": 4,         # changed by gear and weapon later
    "initiative": 1,       # (designer, 2026-12-25)
    "block_reduction": 90, # everyone can Block; Blockers get the chance
}

# Gear stats that add to another stat's % pool.
PERCENT_STATS = {"physical_damage_percent": "physical_damage",
                 "magical_damage_percent": "magical_damage",
                 "hp_percent": "hp", "mp_percent": "mp"}
# Item mods that raise that item's own implicit (not the character's stat).
ITEM_PERCENT_STATS = {"item_physical_defense_percent": "physical_defense",
                      "item_magical_defense_percent": "magical_defense"}

# Every spear has this much Extra Attack Extra Attack built in (2026-12-20),
# on top of the mod.
SPEAR_EXTRA_ATTACK_EXTRA_ATTACK = 1

# % MP cost reduction can never go above this.
MP_COST_PERCENT_CAP = 80

# Evasion cap can never go above this, by any means.
EVASION_HARD_CAP = 95

# attribute -> {stat: (amount, per points)}
ATTRIBUTE_EFFECTS = {
    "STR": {
        "physical_damage": (1, 1),
        "physical_defense": (1, 2),
        "hp": (5, 5),
    },
    "INT": {
        "magical_damage": (1, 1),
        "magical_defense": (1, 2),
        "mp": (4, 1),
    },
    "DEX": {
        "physical_damage": (1, 5),   # non-bow; bows override below
        "magical_damage": (1, 5),
        "extra_attack": (1, 50),   # same as AGI (designer, 2026-12-24)
        "crit_damage": (2, 5),
    },
    "VIT": {
        "hp": (2, 1),
        "physical_defense": (1, 1),
        "magical_defense": (1, 4),
    },
    "AGI": {
        "evasion": (1, 10),
        "extra_attack": (1, 50),   # 10x (designer, 2026-12-24)
        "initiative": (1, 20),
        "evasion_cap": (1, 50),
    },
    "LUK": {
        "crit_rate": (1, 20),
        "exp_gold_gain": (1, 10),
        "lucky_roll": (1, 100),
    },
}

# Weapon types that replace some of an attribute's effects.
WEAPON_OVERRIDES = {
    "bow": {"DEX": {"physical_damage": (2, 1), "magical_damage": (2, 1)}},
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


# --- Axe: Heavy Hitter ---------------------------------------------------
# Axe users attack at most once per turn and have no Extra Attack Meter.
# Instead, every point of extra_attack becomes bonus damage:
#   heavy_hitter_damage = extra_attack x HEAVY_HITTER_STR_RATIO x STR
# (rounded down). Expect balance passes on the ratio.
# Attacks per turn above the cap count as extra attack (a full attack =
# EXTRA_ATTACK_METER_SIZE points). Heavy Hitter also applies to skills, each
# skill with its own multiplier (the basic attack is 1.0).
EXTRA_ATTACK_METER_SIZE = 10
HEAVY_HITTER_STR_RATIO = 1.0    # balance lever (designer, 2026-12-24; was 0.5)
NO_METER_ATTACKS_PER_TURN_CAP = 1     # axes and bows; more = 10 Extra Attack each
WEAPONS_WITHOUT_EXTRA_ATTACK_METER = ("axe", "bow")


def uses_extra_attack_meter(weapon_type):
    return weapon_type not in WEAPONS_WITHOUT_EXTRA_ATTACK_METER


def cap_attacks_per_turn(stats, weapon_type):
    """Axes and bows act once per turn: each attack per turn over that
    becomes 10 Extra Attack (Number 1 Belt)."""
    overcap = stats["attacks_per_turn"] - NO_METER_ATTACKS_PER_TURN_CAP
    if overcap > 0 and not uses_extra_attack_meter(weapon_type):
        stats["attacks_per_turn"] = NO_METER_ATTACKS_PER_TURN_CAP
        stats["extra_attack"] += overcap * EXTRA_ATTACK_METER_SIZE


def heavy_hitter_damage(extra_attack, strength, skill_multiplier=1.0):
    """Bonus damage for one axe hit. skill_multiplier comes from the skill
    used (1.0 for the basic attack)."""
    return int(extra_attack * HEAVY_HITTER_STR_RATIO * strength * skill_multiplier)


def derive_stats(attributes, weapon_type=None, flat_bonuses=None):
    """attributes: {"STR": 10, ...} -> {"hp": ..., ...}
    flat_bonuses: flat stat bonuses from gear, added before weapon rules
    (Heavy Hitter) and caps."""
    stats = dict((s, BASE_STATS.get(s, 0)) for s in STATS)
    for stat, value in (flat_bonuses or {}).items():
        stats[stat] += value
    for attr, effects in effects_for(weapon_type).items():
        points = int(attributes.get(attr, 0))
        for stat, (amount, per) in effects.items():
            stats[stat] += (points // per) * amount
    cap_attacks_per_turn(stats, weapon_type)
    if weapon_type == "axe":
        stats["heavy_hitter_damage"] = heavy_hitter_damage(
            stats["extra_attack"], int(attributes.get("STR", 0)))
    stats["evasion_cap"] = min(stats["evasion_cap"], EVASION_HARD_CAP)
    stats["evasion"] = min(stats["evasion"], stats["evasion_cap"])
    return stats



class ExtraAttackMeter(object):
    """Every attack adds the character's extra_attack stat to the Extra Attack Meter. When
    the meter is full, the next attack is done twice and the meter drops by
    EXTRA_ATTACK_METER_SIZE.
    Example: 100 AGI = 2 per attack -> the 6th attack is doubled."""

    def __init__(self, fill=0):
        self.fill = fill

    def attack(self, extra_attack):
        """Call once per attack. Returns how many times it hits (1 or 2)."""
        hits = 1
        if self.fill >= EXTRA_ATTACK_METER_SIZE:
            self.fill -= EXTRA_ATTACK_METER_SIZE
            hits = 2
        self.fill += extra_attack
        return hits

    def gain(self, extra_attack):
        """A Basic Attack adds Extra Attack to the meter. Each time the meter
        is full it empties by EXTRA_ATTACK_METER_SIZE and gives one Extra
        Attack: a bonus action to attack once more. Returns how many."""
        self.fill += extra_attack
        bonus = 0
        while self.fill >= EXTRA_ATTACK_METER_SIZE:
            self.fill -= EXTRA_ATTACK_METER_SIZE
            bonus += 1
        return bonus

    def follow_up(self, extra_attack):
        """A dagger Follow Up fills the meter at half the normal rate."""
        self.fill += extra_attack / 2.0
