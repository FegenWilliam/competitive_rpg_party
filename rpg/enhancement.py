"""Enhancement: improving gear step by step (the "+N" in "Butcher's Axe+3").

Each step costs gold and Enhancement Crystals (part of loot). The player
picks one of two steps, and both add 1 to +N:

- **Buff:** the item's own base stat goes up. Weapons: ATK. Armor: the
  defense the item itself gives (PDEF, MDEF or EVA; all it has, in one
  step). Boots: +1 Movement after a number of buff steps (set by item level
  and rarity; at most about +5, on the best boots). Daggers and quivers:
  ATK. Orbs: MP. Aggression and Turtle marks: a little of their stack
  bonus as a passive (PATK + PDEF / PDEF + MDEF). Nimble marks: slowly
  lose their downside (the defense penalty shrinks, and can go positive).
  Accessories: their implicits (EXP / Gold / Loot %, an attribute,
  HP / MP / Damage %).
  Accessories: something else (not designed yet). Each buff rolls in a
  range set by the item's level and rarity; every step rolls that same
  range again.
- **Mod:** one random mod from the pool for the item's level and rarity.
  It fills an empty slot, or improves the item's mod of the same kind.
  With every slot full, a random existing mod is improved instead.

Mods have an internal level (a new mod is 1, each improvement +1). A
Reforging Crystal (rare) plus a lot of gold swaps a mod for another random
one at level 1, which lowers +N by the old mod's level - 1.

Max +50. No failure: the cost just keeps going up with +N and rarity
(item level doesn't change the cost). Unique items are fixed as they are.

Item level is a hidden stat: the floor section the item comes from
(1-20 = 1, 21-40 = 2, ... 81-100 = 5) times the dungeon's difficulty.

Numbers marked DRAFT are placeholders for the designer's balance pass.
"""

import random

from .constants import ATTRIBUTES
from .equipment import ACCESSORY_KINDS, RARITIES, Modifier, Subweapon, Weapon

MAX_ENHANCEMENT = 50          # may be lowered later
FLOORS_PER_SECTION = 20


def item_level_for(floor, difficulty):
    """Item level of an item from this floor of a dungeon."""
    if floor < 1:
        raise ValueError("Floors start at 1.")
    return ((floor - 1) // FLOORS_PER_SECTION + 1) * difficulty


# --- Cost -------------------------------------------------------------------
# DRAFT: goes up with +N and rarity, not with item level.
GOLD_PER_STEP = 100
CRYSTALS_PER_STEP = (1, 10)    # 1 crystal, +1 more every 10 levels of +N
RARITY_COST_PERCENT = {"normal": 100, "rare": 150, "epic": 200, "legendary": 300}


def enhancement_cost(item):
    """(gold, enhancement crystals) for the item's next step."""
    n = item.enhancement
    pct = RARITY_COST_PERCENT[item.rarity]
    gold = GOLD_PER_STEP * (n + 1) * pct // 100
    base, every = CRYSTALS_PER_STEP
    crystals = (base + n // every) * pct // 100
    return gold, crystals


class Purse(object):
    """What enhancement is paid with. Gold has no limit. Inventory and its
    limits (crystals included) come later."""

    def __init__(self, gold=0, enhancement_crystals=0, reforging_crystals=0):
        self.gold = gold
        self.enhancement_crystals = enhancement_crystals
        self.reforging_crystals = reforging_crystals

    def can_pay(self, gold=0, enhancement_crystals=0, reforging_crystals=0):
        return (self.gold >= gold and self.enhancement_crystals >= enhancement_crystals
                and self.reforging_crystals >= reforging_crystals)

    def pay(self, gold=0, enhancement_crystals=0, reforging_crystals=0):
        if not self.can_pay(gold, enhancement_crystals, reforging_crystals):
            raise ValueError("Not enough to pay: {} gold, {} Enhancement Crystals, "
                             "{} Reforging Crystals.".format(
                                 gold, enhancement_crystals, reforging_crystals))
        self.gold -= gold
        self.enhancement_crystals -= enhancement_crystals
        self.reforging_crystals -= reforging_crystals

    def to_dict(self):
        return {"gold": self.gold, "enhancement_crystals": self.enhancement_crystals,
                "reforging_crystals": self.reforging_crystals}

    @classmethod
    def from_dict(cls, d):
        return cls(d.get("gold", 0), d.get("enhancement_crystals", 0),
                   d.get("reforging_crystals", 0))


# --- Buff step ----------------------------------------------------------------
ARMOR_KINDS = ("helmet", "body_armor", "gloves", "pants")
DEFENSE_BUFF_STATS = ("physical_defense", "magical_defense", "evasion")

# DRAFT: (low, high) per item level, then the rarity percent.
BUFF_PER_ITEM_LEVEL = {
    "attack": (4, 6),
    "physical_defense": (4, 6),
    "magical_defense": (4, 6),
    "mp": (15, 25),
}
# DRAFT: marks get "just a little" (Aggression/Turtle passive, Nimble's
# penalty shrinking).
MARK_BUFF_PER_ITEM_LEVEL = (1, 2)
# Marks: which stats a buff gives as a passive.
MARK_PASSIVE_BUFFS = {
    "aggression": ("physical_damage", "physical_defense"),
    "turtle": ("physical_defense", "magical_defense"),
}
# DRAFT: doesn't grow with item level.
FLAT_BUFFS = {"evasion": (1, 1)}

# Boots: +1 Movement every this many buff steps. DRAFT numbers - the
# designer sets them by item level and rarity; no more than +5 from
# enhancement, and +5 only on the best boots (10 steps x 5 = all 50).
BOOTS_STEPS_PER_MOVEMENT = {"normal": 25, "rare": 20, "epic": 15, "legendary": 12}
BOOTS_MIN_STEPS_PER_MOVEMENT = 10


def boots_steps_per_movement(item):
    base = BOOTS_STEPS_PER_MOVEMENT[item.rarity]
    return max(BOOTS_MIN_STEPS_PER_MOVEMENT, base - (item.item_level - 1))


def buff_steps_taken(item):
    """Buff steps so far: +N minus the steps that went into mods."""
    return item.enhancement - sum(m.level for m in item.mods if m is not None)
RARITY_BUFF_PERCENT = {"normal": 100, "rare": 125, "epic": 150, "legendary": 200}


def nimble_downsides(item):
    """The stats a Nimble mark takes away (its buffs raise these)."""
    return tuple(sorted(s for s, v in item.mark_bonus.items() if v < 0))


# DRAFT: accessory implicit buffs. The attribute scales like other buffs;
# the % ones are flat.
IMPLICIT_BUFFS = {"exp": (1, 2), "gold": (1, 2), "loot": (1, 2),
                  "hp_percent": (1, 1), "mp_percent": (1, 1), "damage_percent": (1, 1)}
ATTRIBUTE_IMPLICIT_BUFF = (1, 2)    # per item level, then rarity


def buff_stats(item):
    """Which stats a buff step raises on this item (empty = can't buff)."""
    if isinstance(item, Weapon):
        return ("attack",)
    if isinstance(item, Subweapon):
        kind = item.subweapon_type
        if kind in ("dagger", "quiver"):
            return ("attack",)
        if kind == "orb":
            return ("mp",)
        if kind == "mark" and item.mark_type == "nimble":
            return nimble_downsides(item)
        if kind == "mark":
            return MARK_PASSIVE_BUFFS[item.mark_type]
        return ()
    if item.kind in ACCESSORY_KINDS:
        return tuple(sorted(item.implicits))
    if item.kind == "boots":
        return ("movement",)
    if item.kind in ARMOR_KINDS:
        return tuple(s for s in DEFENSE_BUFF_STATS if item.stat_bonuses.get(s, 0) > 0)
    return ()   # accessories and subweapons: not designed yet


def buff_range(item, stat):
    """(low, high) a buff step to `stat` rolls on this item."""
    if item.kind in ACCESSORY_KINDS:
        if stat in IMPLICIT_BUFFS:
            return IMPLICIT_BUFFS[stat]
        low, high = ATTRIBUTE_IMPLICIT_BUFF
    elif getattr(item, "subweapon_type", None) == "mark":
        low, high = MARK_BUFF_PER_ITEM_LEVEL
    elif stat in FLAT_BUFFS:
        return FLAT_BUFFS[stat]
    else:
        low, high = BUFF_PER_ITEM_LEVEL[stat]
    pct = RARITY_BUFF_PERCENT[item.rarity]
    level = item.item_level
    return low * level * pct // 100, high * level * pct // 100


# --- Mod step -------------------------------------------------------------------
class PoolMod(object):
    """One entry in the mod pool. value_per_item_level: (low, high), times
    the item level. min_item_level / min_rarity: when it can show up.
    kinds: item kinds it can roll on (None = any)."""

    def __init__(self, mod, value_per_item_level, min_item_level=1,
                 min_rarity="normal", kinds=None):
        self.mod = dict(mod)    # {"stat": "STR"} / {"effect": ...} / {..., "applies_to"}
        self.value_per_item_level = value_per_item_level
        self.min_item_level = min_item_level
        self.min_rarity = min_rarity
        self.kinds = tuple(kinds) if kinds else None

    def fits(self, item):
        return (item.item_level >= self.min_item_level
                and RARITIES.index(item.rarity) >= RARITIES.index(self.min_rarity)
                and (self.kinds is None or item.kind in self.kinds))

    def roll_value(self, item, rng):
        low, high = self.value_per_item_level
        return rng.randint(low * item.item_level, high * item.item_level)

    def roll(self, item, rng):
        d = dict(self.mod)
        d["value"] = self.roll_value(item, rng)
        return Modifier.from_dict(d)

    def matches(self, mod):
        return Modifier.from_dict(dict(self.mod, value=0)).same_kind(mod)


# DRAFT: a stand-in until the mod list session (what can roll on equipment).
MOD_POOL = [PoolMod({"stat": attr}, (2, 4)) for attr in ATTRIBUTES]


def mod_pool_for(item, pool=None):
    return [p for p in (MOD_POOL if pool is None else pool) if p.fits(item)]


def _improve_amount(item, mod, pool, rng):
    """How much one improvement adds: a new roll of that mod from the pool,
    or (a mod the pool doesn't have) its average per level."""
    for entry in pool:
        if entry.matches(mod):
            return entry.roll_value(item, rng)
    if isinstance(mod.value, bool) or not isinstance(mod.value, (int, float)):
        raise ValueError("{!r} can't be improved.".format(mod))
    return max(1, int(mod.value // mod.level))


# --- Steps ------------------------------------------------------------------------
BUFF = "buff"
MOD = "mod"


def can_enhance(item):
    return not item.is_unique and item.enhancement < MAX_ENHANCEMENT


def enhance(item, step, purse, rng=None, pool=None):
    """Pay for and do one enhancement step ("buff" or "mod").
    Returns what happened: {"stat": amount, ...} for a buff, the new or
    improved Modifier for a mod."""
    rng = rng or random
    if item.is_unique:
        raise ValueError("Unique items are fixed as they are.")
    if item.enhancement >= MAX_ENHANCEMENT:
        raise ValueError("Already +{}.".format(MAX_ENHANCEMENT))
    if step == BUFF:
        stats = buff_stats(item)
        if not stats:
            raise ValueError("{} has nothing to buff.".format(item.name))
    elif step == MOD:
        candidates = mod_pool_for(item, pool)
        if not candidates and None in item.mods:
            raise ValueError("No mod can roll on {}.".format(item.name))
    else:
        raise ValueError("A step is 'buff' or 'mod'.")
    gold, crystals = enhancement_cost(item)
    purse.pay(gold=gold, enhancement_crystals=crystals)

    if step == BUFF:
        if stats == ("movement",):       # boots: +1 every few steps
            steps = buff_steps_taken(item) + 1
            amounts = {"movement": 1} if steps % boots_steps_per_movement(item) == 0 else {}
        else:
            amounts = dict((s, rng.randint(*buff_range(item, s))) for s in stats)
        if "attack" in amounts:
            item.enhance_attack(amounts["attack"])
        elif item.kind in ACCESSORY_KINDS:
            item.enhance_implicits(amounts)
        else:
            item.enhance_stats(amounts)
        return amounts

    if None in item.mods:
        mod = rng.choice(candidates).roll(item, rng)
        item.enhance_with_mod(mod)
        for m in item.mods:
            if m is not None and m.same_kind(mod):
                return m
    index = rng.choice([i for i, m in enumerate(item.mods) if m is not None])
    item.improve_mod(index, _improve_amount(item, item.mods[index],
                                            mod_pool_for(item, pool), rng))
    return item.mods[index]


REFORGE_CRYSTALS = 1
REFORGE_GOLD_TIMES = 10   # DRAFT: "a lot" = 10x the item's next step's gold


def reforge_cost(item):
    """(gold, reforging crystals)."""
    return enhancement_cost(item)[0] * REFORGE_GOLD_TIMES, REFORGE_CRYSTALS


def reforge(item, index, purse, rng=None, pool=None):
    """Swap the mod in slot `index` for another random one at level 1.
    +N drops by the old mod's level - 1. The new mod isn't one the item
    already has. Returns the new Modifier."""
    rng = rng or random
    if item.is_unique:
        raise ValueError("Unique items are fixed as they are.")
    old = item.mods[index]
    if old is None:
        raise ValueError("That modifier slot is empty.")
    candidates = [p for p in mod_pool_for(item, pool)
                  if not any(m is not None and p.matches(m) for m in item.mods)]
    if not candidates:
        raise ValueError("No other mod can roll on {}.".format(item.name))
    gold, crystals = reforge_cost(item)
    purse.pay(gold=gold, reforging_crystals=crystals)
    new = rng.choice(candidates).roll(item, rng)
    item.mods[index] = new
    item.enhancement -= old.level - 1
    return new
