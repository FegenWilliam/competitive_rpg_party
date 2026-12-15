"""Heroes: class, level, primary stats, equipment."""

from . import config
from .items import Item, SLOTS, generate_item, new_uid
from .stats import compute_stats, PRIMARY_STATS

# action: what the hero does each turn in auto-battle (see combat.py).
# growth: primary stats gained automatically per level.
# priority: stat order the AI follows when spending free points.
HERO_CLASSES = {
    "Warrior": {
        "desc": "Frontliner. Enemies prefer to attack taunting heroes.",
        "base": {"str": 6, "dex": 3, "int": 1, "vit": 6},
        "growth": {"str": 1, "vit": 1},
        "action": "strike", "taunt": True,
        "priority": ["vit", "str", "str", "dex"],
        "start_weapon": "Sword",
    },
    "Rogue": {
        "desc": "Stabs the weakest enemy, with bonus crit chance.",
        "base": {"str": 3, "dex": 7, "int": 1, "vit": 4},
        "growth": {"dex": 1, "str": 1},
        "action": "backstab", "taunt": False,
        "priority": ["dex", "dex", "str", "vit"],
        "start_weapon": "Dagger",
    },
    "Mage": {
        "desc": "Fireball hits every enemy for reduced damage.",
        "base": {"str": 1, "dex": 3, "int": 7, "vit": 4},
        "growth": {"int": 2},
        "action": "fireball", "taunt": False,
        "priority": ["int", "int", "vit", "dex"],
        "start_weapon": "Staff",
    },
    "Cleric": {
        "desc": "Heals the most wounded ally; smites when nobody needs it.",
        "base": {"str": 3, "dex": 2, "int": 5, "vit": 5},
        "growth": {"int": 1, "vit": 1},
        "action": "heal", "taunt": False,
        "priority": ["int", "vit", "int", "vit"],
        "start_weapon": "Wand",
    },
    "Ranger": {
        "desc": "Fast. Fires two weaker shots at random enemies.",
        "base": {"str": 4, "dex": 6, "int": 1, "vit": 4},
        "growth": {"dex": 1, "str": 1},
        "action": "volley", "taunt": False,
        "priority": ["dex", "str", "dex", "vit"],
        "start_weapon": "Bow",
    },
}

CLASS_NAMES = list(HERO_CLASSES.keys())
DEFAULT_COMP = ["Warrior", "Rogue", "Mage", "Cleric"]

HERO_NAMES = [
    "Aldric", "Brenna", "Cassius", "Dagny", "Edric", "Fiora", "Gareth",
    "Hilde", "Ivo", "Jessa", "Kael", "Lyra", "Magnus", "Nessa", "Orin",
    "Petra", "Quill", "Rhea", "Soren", "Tamsin", "Ulric", "Vera", "Wren",
    "Yara", "Zane", "Bram", "Corra", "Dorn", "Elske", "Finn",
]


class Hero(object):
    def __init__(self, uid, name, hero_class, level=1, xp=0, base=None,
                 stat_points=0, equipment=None):
        self.uid = uid
        self.name = name
        self.hero_class = hero_class
        self.level = level
        self.xp = xp
        self.base = base or dict(HERO_CLASSES[hero_class]["base"])
        self.stat_points = stat_points
        self.equipment = equipment or dict((s, None) for s in SLOTS)

    @property
    def info(self):
        return HERO_CLASSES[self.hero_class]

    # --- stats -------------------------------------------------------
    def modifiers(self, equipment=None):
        equipment = self.equipment if equipment is None else equipment
        mods = []
        for item in equipment.values():
            if item is not None:
                mods.extend(item.mods)
        return mods

    def full_stats(self, equipment=None):
        """(primary, derived) including gear."""
        return compute_stats(self.base, self.level, self.modifiers(equipment))

    def stats(self, equipment=None):
        return self.full_stats(equipment)[1]

    def stats_if_equipped(self, item):
        trial = dict(self.equipment)
        trial[item.slot] = item
        return self.stats(trial)

    # --- progression -------------------------------------------------
    def xp_to_next(self):
        return int(config.XP_BASE * self.level ** config.XP_EXPONENT)

    def gain_xp(self, amount):
        """Adds xp, returns number of levels gained."""
        self.xp += amount
        gained = 0
        while self.xp >= self.xp_to_next():
            self.xp -= self.xp_to_next()
            self.level += 1
            for stat, n in self.info["growth"].items():
                self.base[stat] += n
            self.stat_points += config.STAT_POINTS_PER_LEVEL
            gained += 1
        return gained

    def allocate(self, stat, points=1):
        if stat not in PRIMARY_STATS:
            raise ValueError(stat)
        points = min(points, self.stat_points)
        self.base[stat] += points
        self.stat_points -= points
        return points

    # --- equipment ---------------------------------------------------
    def equip(self, item):
        """Equip item, returning whatever was in that slot (or None)."""
        old = self.equipment.get(item.slot)
        self.equipment[item.slot] = item
        return old

    def unequip(self, slot):
        old = self.equipment.get(slot)
        self.equipment[slot] = None
        return old

    def gear_score(self):
        return sum(i.value for i in self.equipment.values() if i is not None)

    def title(self):
        return "{} the {} (Lv {})".format(self.name, self.hero_class, self.level)

    # --- save/load ---------------------------------------------------
    def to_dict(self):
        return {
            "uid": self.uid, "name": self.name, "hero_class": self.hero_class,
            "level": self.level, "xp": self.xp, "base": dict(self.base),
            "stat_points": self.stat_points,
            "equipment": dict((s, i.to_dict() if i else None)
                              for s, i in self.equipment.items()),
        }

    @classmethod
    def from_dict(cls, d):
        equipment = dict((s, None) for s in SLOTS)
        for slot, item in d.get("equipment", {}).items():
            equipment[slot] = Item.from_dict(item) if item else None
        return cls(d["uid"], d["name"], d["hero_class"], d["level"], d["xp"],
                   dict(d["base"]), d["stat_points"], equipment)


def create_hero(rng, hero_class, name=None, used_names=None):
    used = set(used_names or [])
    if name is None:
        free = [n for n in HERO_NAMES if n not in used] or HERO_NAMES
        name = rng.choice(free)
    hero = Hero(new_uid(rng), name, hero_class)
    weapon = generate_item(rng, 1, rarity="common",
                           base_name=HERO_CLASSES[hero_class]["start_weapon"])
    hero.equip(weapon)
    return hero
