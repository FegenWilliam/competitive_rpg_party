"""Enemy templates and where they spawn.

An enemy is a template: a name, PATK or MATK (its damage type), PDEF and
MDEF, a speed class, an evasion class, a range class, an element (none
if not given) and usually one skill. Enemies don't crit.

- Speed: Slow (Movement 3, Initiative 1), Normal (4, 2), Fast (6, 3).
- Evasion: Normal 0%, Nimble 15%, Quick 40%, Ghastly 75%.
- Range: Melee (sword/axe range), Mage (staff range), Ranged (bow range).

Templates spawn in a dungeon by chance, inside a floor range (Goblins on
floors 1-20 of the first dungeon, say). Bosses are picked the same way
from a boss pool; only the floor-100 boss is truly unique.

A template has its Area Level 1 numbers and a growth: + that % of them (HP,
ATK, PDEF, MDEF) for every Area Level above 1, rounded down, not compounding.
Speed, evasion and range never grow. The Goblin is the benchmark for the others.
"""

import copy

from .battlefield import WEAPON_RANGE
from .combat import Enemy

SPEEDS = {"slow": (3, 1), "normal": (4, 2), "fast": (6, 3)}   # (Movement, Initiative)
EVASIONS = {"normal": 0, "nimble": 15, "quick": 40, "ghastly": 75}
RANGES = {"melee": WEAPON_RANGE["sword"], "mage": WEAPON_RANGE["staff"],
          "ranged": WEAPON_RANGE["bow"]}
DAMAGE_STATS = {"physical": "physical_damage", "magical": "magical_damage"}

# Non-boss battles hold 2-4 enemies without Floor Trials; Trials can raise
# the minimum or maximum, never past 8. A boss room holds only the boss.
MIN_ENEMIES, MAX_ENEMIES = 2, 4
ENEMY_HARD_CAP = 8


class EnemyTemplate(object):
    def __init__(self, name, damage_type, attack, hp, physical_defense=0,
                 magical_defense=0, speed="normal", evasion="normal", attack_range="melee",
                 element=None, skill=None, boss=False, growth=0, flees_after=0,
                 save_me=0, alone=False, skill_clock=(), exp=100, gold=None):
        """growth: + this % of HP, ATK, PDEF and MDEF per Area Level above 1.
        flees_after: it runs away at the end of this Cycle (0 = never).
        save_me: the passive "Save Me!" - Immortality once a battle, and it
        heals this % of its max HP at the next Cycle Start (0 = none).
        alone: it's the only enemy of its battle (pick_alone).
        skill_clock: skills at set Cycles instead of every 3rd turn,
        ((name, first Cycle, then every N Cycles; 0 = once), ...).
        exp: % of its floors' normal exp (EXP_PERCENT below). gold: its own
        gold (GOLD below); None = the usual."""
        if damage_type not in DAMAGE_STATS:
            raise ValueError("An enemy deals physical (PATK) or magical (MATK) damage.")
        for value, table, what in ((speed, SPEEDS, "speed"), (evasion, EVASIONS, "evasion"),
                                   (attack_range, RANGES, "range")):
            if value not in table:
                raise ValueError("Unknown {}: {}".format(what, value))
        self.name = name
        self.damage_type = damage_type
        self.attack = attack
        self.hp = hp
        self.physical_defense = physical_defense
        self.magical_defense = magical_defense
        self.speed = speed
        self.evasion = evasion
        self.attack_range = attack_range
        self.element = element
        self.skill = skill
        self.boss = boss
        self.growth = growth
        self.flees_after = flees_after
        self.save_me = save_me
        self.alone = alone
        self.skill_clock = skill_clock
        self.exp = exp
        self.gold = gold
        self.drops = {}                # guaranteed drops (DROPS below)

    def stats(self, area_level=1):
        percent = 100 + self.growth * (area_level - 1)
        movement, initiative = SPEEDS[self.speed]
        eva = EVASIONS[self.evasion]
        return {
            "hp": self.hp * percent // 100, "mp": 0,
            DAMAGE_STATS[self.damage_type]: self.attack * percent // 100,
            "physical_defense": self.physical_defense * percent // 100,
            "magical_defense": self.magical_defense * percent // 100,
            "movement": movement, "initiative": initiative,
            "evasion": eva, "evasion_cap": max(50, eva),
        }

    def as_normal(self, attack=None):
        """The same enemy as a normal one, with its own ATK if given: a boss
        that later floors meet in ordinary battles (Lesser Demon)."""
        normal = copy.copy(self)
        normal.boss = False
        if attack is not None:
            normal.attack = attack
        return normal

    def create(self, final_boss=False, area_level=1):
        return Enemy(self.name, self.stats(area_level), RANGES[self.attack_range], self.damage_type,
                     boss=self.boss or final_boss, skill=self.skill, element=self.element,
                     final_boss=final_boss, flees_after=self.flees_after,
                     save_me=self.save_me, skill_clock=self.skill_clock,
                     power=100 + self.growth * (area_level - 1), exp=self.exp,
                     gold=self.gold, drops=self.drops)


class Spawn(object):
    """A template's chance to appear on floors first..last of a dungeon.
    chance is a weight against the other spawns open on that floor. percent:
    exactly this % instead (Mimic); the others share the rest by chance."""

    def __init__(self, template, first=1, last=None, chance=1, percent=0):
        self.template = template
        self.first = first
        self.last = last
        self.chance = 0 if percent else chance
        self.percent = percent

    def open_on(self, floor):
        return self.first <= floor and (self.last is None or floor <= self.last)


def pick(spawns, floor, rng):
    """One template from the spawns open on this floor, by chance. (The ones
    that come alone have their own roll: pick_alone.)"""
    pool = [s for s in spawns if s.open_on(floor) and not is_alone(s)]
    if not pool:
        raise ValueError("Nothing spawns on floor {}.".format(floor))
    fixed = [s for s in pool if s.percent]
    if fixed:
        roll = rng.random() * 100
        for s in fixed:
            roll -= s.percent
            if roll < 0:
                return s.template
        pool = [s for s in pool if not s.percent]
    roll = rng.random() * sum(s.chance for s in pool)
    for s in pool:
        roll -= s.chance
        if roll < 0:
            return s.template
    return pool[-1].template


def is_alone(spawn):
    return getattr(spawn.template, "alone", False)


def pick_alone(spawns, floor, rng):
    """The Legendary Mimic: its percent is of normal battles, and that battle
    has no other enemy. Its template, or None for an ordinary battle."""
    pool = [s for s in spawns if s.open_on(floor) and is_alone(s)]
    if pool:
        roll = rng.random() * 100
        for s in pool:
            roll -= s.percent
            if roll < 0:
                return s.template
    return None


def enemy_count(floor, rng, extra_min=0, extra_max=0):
    """How many enemies a normal battle has: 2-4 at random, plus what
    Floor Trials add to the minimum and maximum (hard cap 8)."""
    high = min(ENEMY_HARD_CAP, MAX_ENEMIES + extra_max)
    low = min(high, MIN_ENEMIES + extra_min)
    return rng.randint(low, high)


TEMPLATES = {
    # The benchmark enemy (designer, 2026-12-24): its numbers at Area Level 1.
    # +5% per Area Level (designer, 2026-12-25).
    "Goblin": EnemyTemplate("Goblin", "physical", attack=35, hp=100, physical_defense=15,
                            magical_defense=15, speed="normal", evasion="normal",
                            attack_range="melee", skill="Hard Stab", growth=5),
    # Locked in (designer, 2026-12-25). Mage range + MATK: its Basic Attack is Bolt.
    "Goblin Mage": EnemyTemplate("Goblin Mage", "magical", attack=70, hp=80, physical_defense=5,
                                 magical_defense=30, speed="slow", evasion="normal",
                                 attack_range="mage", skill="Green Hex", growth=5),
    # Locked in (designer, 2026-12-25).
    "Skeleton": EnemyTemplate("Skeleton", "physical", attack=60, hp=80, physical_defense=5,
                              magical_defense=5, speed="normal", evasion="normal",
                              attack_range="melee", skill="Hard Strike", growth=5),
    "Skeleton Shielder": EnemyTemplate("Skeleton Shielder", "physical", attack=30, hp=150,
                                       physical_defense=70, magical_defense=10,
                                       speed="normal", evasion="normal",
                                       attack_range="melee", skill="Shield Up", growth=5),
    # Locked in, the Orc Shaman too (designer, 2026-12-25).
    "Goblin Scout": EnemyTemplate("Goblin Scout", "physical", attack=35, hp=70,
                                  physical_defense=10, magical_defense=10, speed="fast",
                                  evasion="nimble", attack_range="melee", skill="Run",
                                  growth=5),
    "Skeleton Archer": EnemyTemplate("Skeleton Archer", "physical", attack=55, hp=60,
                                     physical_defense=5, magical_defense=5, speed="normal",
                                     evasion="normal", attack_range="ranged",
                                     skill="Aimed Shot (Enemy)", growth=5),
    "Orc": EnemyTemplate("Orc", "physical", attack=50, hp=250, physical_defense=20,
                         magical_defense=20, speed="slow", evasion="normal",
                         attack_range="melee", skill="Club Hit", growth=5),
    # Floors 21-40's common enemy, an upgraded Skeleton. Locked in
    # (designer, 2026-12-25).
    "Skeleton Knight": EnemyTemplate("Skeleton Knight", "physical", attack=75, hp=150,
                                     physical_defense=10, magical_defense=10, speed="normal",
                                     evasion="normal", attack_range="melee",
                                     skill="Hard Strike", growth=5),
    # Floors 21-40. Locked in (designer, 2026-12-25).
    "Giant Spider": EnemyTemplate("Giant Spider", "physical", attack=70, hp=350,
                                  physical_defense=35, magical_defense=35, speed="normal",
                                  evasion="normal", attack_range="melee", skill="Shoot Web",
                                  growth=5),
    # Locked in (designer, 2026-12-25). Mage range + MATK: its Basic Attack is Bolt.
    "Lost Soul": EnemyTemplate("Lost Soul", "magical", attack=200, hp=50, physical_defense=0,
                               magical_defense=0, speed="slow", evasion="ghastly",
                               attack_range="mage", skill="Possess", growth=5),
    # Locked in (designer, 2026-12-25).
    "Lesser Cracked Golem": EnemyTemplate("Lesser Cracked Golem", "physical", attack=40, hp=600,
                                          physical_defense=35, magical_defense=35, speed="slow",
                                          evasion="normal", attack_range="melee",
                                          skill="Body Slam", growth=5),
    # Locked in (designer, 2026-12-25). Mage range + MATK: its Basic Attack is Bolt.
    "Skeleton Mage": EnemyTemplate("Skeleton Mage", "magical", attack=80, hp=100,
                                   physical_defense=15, magical_defense=35, speed="normal",
                                   evasion="normal", attack_range="mage", skill="Energy Blast",
                                   growth=5),
    # Locked in (designer, 2026-12-25): an upgraded Skeleton Archer.
    "Skeleton Sharpshooter": EnemyTemplate("Skeleton Sharpshooter", "physical", attack=80, hp=150,
                                           physical_defense=10, magical_defense=10,
                                           speed="normal", evasion="normal",
                                           attack_range="ranged", skill="Aimed Shot (Enemy)",
                                           growth=5),
    # Locked in (designer, 2026-12-25). Runs away; its point is its loot (later).
    "Mimic": EnemyTemplate("Mimic", "physical", attack=80, hp=1000, physical_defense=50,
                           magical_defense=50, speed="fast", evasion="nimble",
                           attack_range="melee", growth=5, flees_after=3),
    # --- floors 41-60 ---
    # Locked in (designer, 2026-12-25): the baseline of these floors.
    "Demon Cultist": EnemyTemplate("Demon Cultist", "physical", attack=80, hp=400,
                                   physical_defense=40, magical_defense=40, speed="normal",
                                   evasion="nimble", attack_range="melee",
                                   skill="Leader's Power Slash!", growth=5),
    # Locked in (designer, 2026-12-25).
    "Demon Cultist Mage": EnemyTemplate("Demon Cultist Mage", "magical", attack=170, hp=250,
                                        physical_defense=30, magical_defense=70,
                                        speed="normal", evasion="normal", attack_range="mage",
                                        skill="Leader's Great Magic!", growth=5),
    # Locked in (designer, 2026-12-25).
    "Imp": EnemyTemplate("Imp", "physical", attack=140, hp=300, physical_defense=50,
                         magical_defense=50, speed="fast", evasion="normal",
                         attack_range="melee", skill="Claw Swipe", growth=5),
    # Locked in (designer, 2026-12-25).
    "Demon Cultist Dagger Thrower": EnemyTemplate(
        "Demon Cultist Dagger Thrower", "physical", attack=120, hp=300, physical_defense=20,
        magical_defense=20, speed="normal", evasion="nimble", attack_range="ranged",
        skill="Leader's Fast Dagger Combo!", growth=5),
    # Locked in (designer, 2026-12-25).
    "Flesh Golem": EnemyTemplate("Flesh Golem", "physical", attack=70, hp=1500,
                                 physical_defense=100, magical_defense=100, speed="slow",
                                 evasion="normal", attack_range="melee", skill="Body Slam",
                                 growth=5),
    # --- floors 61-80 ---
    # Locked in (designer, 2026-12-25): the baseline of these floors.
    "Demon-Controlled Cultist": EnemyTemplate(
        "Demon-Controlled Cultist", "physical", attack=90, hp=1000, physical_defense=60,
        magical_defense=60, speed="normal", evasion="nimble", attack_range="melee",
        skill="Leader's Power Slash!", growth=5),
    # Locked in (designer, 2026-12-25)
    "Demonic Mage": EnemyTemplate(
        "Demonic Mage", "magical", attack=150, hp=600, physical_defense=30,
        magical_defense=100, speed="normal", evasion="normal", attack_range="mage",
        skill="Demon Magic #33!", growth=5),
    # Locked in (designer, 2026-12-25)
    "Armored and Reinforced Flesh Golem": EnemyTemplate(
        "Armored and Reinforced Flesh Golem", "physical", attack=70, hp=3000,
        physical_defense=100, magical_defense=100, speed="slow", evasion="normal",
        attack_range="melee", skill="Body Slam", growth=5),
    # Locked in (designer, 2026-12-25): a bow that deals MATK.
    "Demonic Bow Cultist": EnemyTemplate(
        "Demonic Bow Cultist", "magical", attack=110, hp=800, physical_defense=40,
        magical_defense=40, speed="normal", evasion="normal", attack_range="ranged",
        skill="Demonic Barrage!", growth=5),
    # Locked in (designer, 2026-12-25). Runs away like the Mimic. Loot (later): always an
    # Epic Bundle.
    "Epic Mimic": EnemyTemplate(
        "Epic Mimic", "physical", attack=150, hp=2500, physical_defense=100,
        magical_defense=100, speed="normal", evasion="normal", attack_range="melee",
        growth=5, flees_after=3),
    # --- floors 81-100 ---
    # Locked in (designer, 2026-12-25): the baseline of these floors.
    "Ascended Cultist": EnemyTemplate(
        "Ascended Cultist", "physical", attack=200, hp=5000, physical_defense=120,
        magical_defense=120, speed="fast", evasion="nimble", attack_range="melee",
        skill="Ida", growth=5),
    # Locked in (designer, 2026-12-25)
    "Ascended Cultist Mage": EnemyTemplate(
        "Ascended Cultist Mage", "magical", attack=400, hp=4000, physical_defense=110,
        magical_defense=250, speed="normal", evasion="nimble", attack_range="mage",
        skill="Mys", growth=5),
    # Locked in (designer, 2026-12-25)
    "Demon-Possessed Golem": EnemyTemplate(
        "Demon-Possessed Golem", "physical", attack=150, hp=10000, physical_defense=250,
        magical_defense=250, speed="slow", evasion="normal", attack_range="melee",
        skill="Tar", growth=5),
    # Locked in (designer, 2026-12-25)
    "Ascended Cultist Shaman": EnemyTemplate(
        "Ascended Cultist Shaman", "magical", attack=150, hp=3000, physical_defense=250,
        magical_defense=400, speed="normal", evasion="normal", attack_range="mage",
        skill="Ten", growth=5, save_me=50),
    # Locked in (designer, 2026-12-25). Its skill "The Legendary Mimic": it's always the only
    # enemy of its battle. Runs away like the Mimic. Loot (later): always a Legendary
    # Bundle, so it is a DPS check.
    "Legendary Mimic": EnemyTemplate(
        "Legendary Mimic", "physical", attack=500, hp=100000, physical_defense=500,
        magical_defense=500, speed="normal", evasion="normal", attack_range="melee",
        growth=5, flees_after=3, alone=True),
    # --- bosses ---
    # Locked in (designer, 2026-12-25): the hard, rare boss of floors 41-60.
    # Its point is its loot (GOLD and DROPS below).
    # Locked in (designer, 2026-12-25)
    "Demon": EnemyTemplate(
        "Demon", "physical", attack=500, hp=5000, physical_defense=150,
        magical_defense=150, speed="fast", evasion="nimble", attack_range="melee",
        boss=True, skill="Demonic Hit", growth=5),
    # Locked in (designer, 2026-12-25)
    "Bird of Hell": EnemyTemplate(
        "Bird of Hell", "magical", attack=350, hp=7500, physical_defense=120,
        magical_defense=120, speed="fast", evasion="nimble", attack_range="mage",
        boss=True, skill="Agonizing Scream", growth=5),
    # Locked in (designer, 2026-12-25): the hard boss of floors 61-80.
    "Crandro, Leader's Right Hand Man": EnemyTemplate(
        "Crandro, Leader's Right Hand Man", "magical", attack=600, hp=10000,
        physical_defense=130, magical_defense=130, speed="slow", evasion="nimble",
        attack_range="mage", boss=True, skill="This is our great POWER!", growth=5),
    "Daemian, the Cultist's Spy and Looter": EnemyTemplate(
        "Daemian, the Cultist's Spy and Looter", "physical", attack=450, hp=5000,
        physical_defense=150, magical_defense=150, speed="normal", evasion="normal",
        attack_range="melee", boss=True, skill="See ya!", growth=5),
    # Locked in (designer, 2026-12-25): both harder than the Rock Golem,
    # slightly easier than the Lesser Demon.
    "Demon Cultist Devout": EnemyTemplate("Demon Cultist Devout", "physical", attack=240,
                                          hp=3500, physical_defense=70, magical_defense=70,
                                          speed="normal", evasion="normal",
                                          attack_range="melee", boss=True,
                                          skill="Leader's Power Slash!", growth=5),
    "Demon Cultist Archmage": EnemyTemplate("Demon Cultist Archmage", "magical", attack=300,
                                            hp=2500, physical_defense=40, magical_defense=100,
                                            speed="normal", evasion="normal",
                                            attack_range="mage", boss=True,
                                            skill="Leader's Great Magic!", growth=5),
    # Locked in (designer, 2026-12-25).
    "Lesser Demon": EnemyTemplate("Lesser Demon", "physical", attack=350, hp=3000,
                                  physical_defense=60, magical_defense=60, speed="fast",
                                  evasion="normal", attack_range="melee", boss=True,
                                  skill="Claw Swipe", growth=5),
    # Locked in (designer, 2026-12-25).
    "Skeleton Archmage": EnemyTemplate("Skeleton Archmage", "magical", attack=250, hp=1100,
                                       physical_defense=40, magical_defense=90, speed="normal",
                                       evasion="normal", attack_range="mage", boss=True,
                                       skill="Energy Blast Cascade", growth=5),
    # Locked in (designer, 2026-12-25).
    "Rock Golem": EnemyTemplate("Rock Golem", "physical", attack=180, hp=3500,
                                physical_defense=60, magical_defense=60, speed="slow",
                                evasion="normal", attack_range="melee", boss=True,
                                skill="Body Slam", growth=5),
    # Locked in (designer, 2026-12-25).
    "Goblin General": EnemyTemplate("Goblin General", "physical", attack=80, hp=600,
                                    physical_defense=25, magical_defense=25, speed="normal",
                                    evasion="normal", attack_range="melee", boss=True,
                                    skill="Hard Stab", growth=5),
    # Locked in (designer, 2026-12-25). Floors 6-20.
    "Skeleton Horseman": EnemyTemplate("Skeleton Horseman", "physical", attack=75, hp=900,
                                       physical_defense=35, magical_defense=35,
                                       speed="normal", evasion="normal",
                                       attack_range="melee", boss=True, skill="Swipe",
                                       growth=5),
    "Orc Shaman": EnemyTemplate("Orc Shaman", "magical", attack=100, hp=500,
                                physical_defense=30, magical_defense=60, speed="slow",
                                evasion="normal", attack_range="mage", boss=True,
                                skill="Dark Hex", growth=5),
    # Locked in (designer, 2026-12-25): the usual boss of floors 81-99.
    "Higher Demon": EnemyTemplate(
        "Higher Demon", "physical", attack=500, hp=60000, physical_defense=333,
        magical_defense=333, speed="normal", evasion="normal", attack_range="melee",
        skill="Demonic Devastation", boss=True, growth=5),
    # Locked in (designer, 2026-12-25): the rare, harder one.
    "Braka, Son of Idatenmystar": EnemyTemplate(
        "Braka, Son of Idatenmystar", "magical", attack=600, hp=100000, physical_defense=400,
        magical_defense=600, speed="normal", evasion="nimble", attack_range="mage",
        skill="You will Submit!", boss=True, growth=5),
    # --- floor 100 ---
    # Locked in (designer, 2026-12-25): the Leader. Demonic Advent on Cycle 5, Hyper Demonic
    # Devastation on Cycle 15 and every 5 Cycles after.
    "Idatenmystar, Leader of the Demonic Cult": EnemyTemplate(
        "Idatenmystar, Leader of the Demonic Cult", "magical", attack=800, hp=200000,
        physical_defense=500, magical_defense=500, speed="fast", evasion="nimble",
        attack_range="mage", boss=True, growth=5, skill="Demonic Advent",
        skill_clock=(("Demonic Advent", 5, 0), ("Hyper Demonic Devastation", 15, 5))),
}

# What spawns in the difficulty 1 dungeon.
# % of the floors' exp per enemy (dungeon.ENEMY_EXP; bosses: of a boss's).
# Not listed = 100%. (designer, 2026-12-25)
EXP_PERCENT = {
    # floors 1-20
    "Skeleton Archer": 105, "Skeleton Shielder": 110, "Goblin Scout": 80, "Goblin Mage": 120,
    "Orc": 150, "Skeleton Horseman": 120, "Orc Shaman": 140,
    # floors 21-40 (Lesser Demon: also as a normal enemy on 61-80)
    "Lesser Cracked Golem": 130, "Skeleton Mage": 120, "Giant Spider": 130, "Lost Soul": 120,
    "Mimic": 500, "Skeleton Archmage": 150, "Lesser Demon": 200,
    # floors 41-60 (Daemian: his reward is gold, not exp)
    "Demon Cultist Mage": 110, "Imp": 120, "Flesh Golem": 130, "Demon Cultist Archmage": 110,
    "Daemian, the Cultist's Spy and Looter": 300,
    # floors 61-80
    "Armored and Reinforced Flesh Golem": 150, "Demonic Bow Cultist": 120, "Epic Mimic": 300,
    "Bird of Hell": 130, "Crandro, Leader's Right Hand Man": 300,
    # floors 81-100
    "Demon-Possessed Golem": 150, "Ascended Cultist Mage": 120, "Ascended Cultist Shaman": 120,
    "Legendary Mimic": 1000, "Braka, Son of Idatenmystar": 200,
    "Idatenmystar, Leader of the Demonic Cult": 500,
}
for _name, _percent in EXP_PERCENT.items():
    TEMPLATES[_name].exp = _percent

# Enemies with their own gold, before gold bonuses (designer, 2026-12-26).
GOLD = {"Daemian, the Cultist's Spy and Looter": 5000}
for _name, _gold in GOLD.items():
    TEMPLATES[_name].gold = _gold

# What an enemy always drops when beaten, on top of the usual chances
# (designer, 2026-12-26). bundle: its rarity, or "floor" for the floor's
# rarity chances. Crystals: (min, max).
DROPS = {
    "Mimic": {"bundle": "rare"},
    "Epic Mimic": {"bundle": "epic"},
    "Legendary Mimic": {"bundle": "legendary"},
    "Daemian, the Cultist's Spy and Looter": {
        "bundle": "floor", "enhancement_crystals": (10, 20), "reforging_crystals": (3, 5)},
}
for _name, _drops in DROPS.items():
    TEMPLATES[_name].drops = _drops

DIFFICULTY_1_ENEMIES = [Spawn(TEMPLATES["Goblin"], 1, 20, chance=4),
                        Spawn(TEMPLATES["Goblin Mage"], 1, 20, chance=1),
                        Spawn(TEMPLATES["Skeleton"], 1, 20, chance=4),
                        Spawn(TEMPLATES["Skeleton Shielder"], 1, 20, chance=2),
                        Spawn(TEMPLATES["Goblin Scout"], 1, 20, chance=2),
                        Spawn(TEMPLATES["Skeleton Archer"], 1, 20, chance=4),
                        Spawn(TEMPLATES["Orc"], 1, 20, chance=1),
                        Spawn(TEMPLATES["Skeleton Knight"], 21, 40, chance=16),
                        Spawn(TEMPLATES["Giant Spider"], 21, 40, chance=4),
                        Spawn(TEMPLATES["Lost Soul"], 21, 40, chance=2),
                        Spawn(TEMPLATES["Lesser Cracked Golem"], 21, 40, chance=8),
                        Spawn(TEMPLATES["Skeleton Mage"], 21, 40, chance=8),
                        # 30% rarer than the Knight
                        Spawn(TEMPLATES["Skeleton Sharpshooter"], 21, 40, chance=11.2),
                        Spawn(TEMPLATES["Mimic"], 21, 40, percent=1),
                        Spawn(TEMPLATES["Demon Cultist"], 41, 60, chance=16),
                        Spawn(TEMPLATES["Demon Cultist Mage"], 41, 60, chance=4),
                        Spawn(TEMPLATES["Imp"], 41, 60, chance=4),
                        Spawn(TEMPLATES["Demon Cultist Dagger Thrower"], 41, 60, chance=8),
                        Spawn(TEMPLATES["Flesh Golem"], 41, 60, chance=4),
                        Spawn(TEMPLATES["Demon-Controlled Cultist"], 61, 80, chance=16),
                        Spawn(TEMPLATES["Demonic Mage"], 61, 80, chance=8),
                        Spawn(TEMPLATES["Armored and Reinforced Flesh Golem"], 61, 80, chance=8),
                        Spawn(TEMPLATES["Demonic Bow Cultist"], 61, 80, chance=8),
                        Spawn(TEMPLATES["Epic Mimic"], 61, 80, percent=1),
                        Spawn(TEMPLATES["Lesser Demon"].as_normal(attack=200), 61, 80, chance=4),
                        Spawn(TEMPLATES["Ascended Cultist"], 81, 100, chance=16),
                        Spawn(TEMPLATES["Ascended Cultist Mage"], 81, 100, chance=4),
                        Spawn(TEMPLATES["Demon-Possessed Golem"], 81, 100, chance=8),
                        Spawn(TEMPLATES["Ascended Cultist Shaman"], 81, 100, chance=2),
                        Spawn(TEMPLATES["Legendary Mimic"], 81, 100, percent=0.5)]  # of battles
DIFFICULTY_1_BOSSES = [Spawn(TEMPLATES["Goblin General"], 1, 20),
                       Spawn(TEMPLATES["Skeleton Horseman"], 6, 20),
                       Spawn(TEMPLATES["Orc Shaman"], 10, 20),
                       Spawn(TEMPLATES["Rock Golem"], 21, 40, chance=2),
                       Spawn(TEMPLATES["Skeleton Archmage"], 28, 40, chance=2),
                       Spawn(TEMPLATES["Lesser Demon"], 35, 40, chance=1),   # the rarest
                       Spawn(TEMPLATES["Demon Cultist Devout"], 41, 60, chance=4),
                       # slightly rarer than the Devout
                       Spawn(TEMPLATES["Demon Cultist Archmage"], 45, 60, chance=3),
                       Spawn(TEMPLATES["Demon"], 61, 80),
                       Spawn(TEMPLATES["Bird of Hell"], 61, 80),
                       Spawn(TEMPLATES["Crandro, Leader's Right Hand Man"], 61, 80, percent=5),
                       Spawn(TEMPLATES["Higher Demon"], 81, 99, chance=4),
                       Spawn(TEMPLATES["Braka, Son of Idatenmystar"], 81, 99, chance=1),
                       Spawn(TEMPLATES["Daemian, the Cultist's Spy and Looter"], 41, 60, percent=1)]
# The unique boss of the last floor: Dungeon(final_boss=...).
DIFFICULTY_1_FINAL_BOSS = TEMPLATES["Idatenmystar, Leader of the Demonic Cult"]
