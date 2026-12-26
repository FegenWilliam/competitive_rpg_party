"""Enhancement: improving gear step by step (the "+N" in "Butcher's Axe+3").

Each step costs gold and Enhancement Crystals (part of loot). The player
picks one of two steps, and both add 1 to +N:

- **Buff:** the item's **Inherent** stat goes up (never the Implicit -
  that's a planned crystal). Weapons: their PATK or MATK. Belts: nothing
  (mod steps only). Armor: their PDEF and/or MDEF (a hybrid: both, in one step). Boots: +1 Movement
  every 10 buff steps (up to +5 at +50, all buffs). Amulets: their attribute. Rings: nothing
  (mod carriers). Daggers and quivers: ATK. Orbs: MP. Aggression and
  Turtle marks: a little of their stack bonus as a passive (PATK + PDEF /
  PDEF + MDEF). Nimble marks: slowly lose their downside (the defense
  penalty shrinks, and can go positive). Each buff **re-rolls the item's
  own inherent range and adds 12% of it** (+1% per rarity: Legendary 15%),
  at least 1 (2026-12-20). Marks: one stack's worth per buff (Nimble: 5% of
  the downside).
- **Mod:** one random mod from the pool for the item's level and rarity.
  It rolls its own Mod Rarity (at most one above the item's), then a value
  in that mod's range for its rarity and the item level.
  It fills an empty slot, or improves the item's mod of the same kind.
  With every slot full, a random existing mod is improved instead.

Mods have an internal level (a new mod is 1, each improvement +1). A
Reforging Crystal (rare; no gold) swaps a mod for another random
one at level 1, which lowers +N by the old mod's level - 1. The other mod
crystals: Transcendence (swap, keeps the level), Removal, Upgrade, Polishing
(rerolls the mod's values). The Altering Crystal rerolls the item's implicit.

Max +50. No failure: the cost just keeps going up with +N (rarity and
item level don't change it). Unique items are fixed as they are.

Item level is a hidden stat: the floor section the item comes from
(1-20 = 1, 21-40 = 2, ... 81-100 = 5) times the dungeon's difficulty.

Numbers marked DRAFT are placeholders for the designer's balance pass.
"""

import random

from .constants import ATTRIBUTES
from .equipment import (ACCESSORY_KINDS, MOD_RARITIES, Modifier, Subweapon, Weapon,
                        max_mod_rarity)

MAX_ENHANCEMENT = 50          # may be lowered later
OVER_LIMIT_ENHANCEMENT = 200  # Over-Limit (Over-Capacity Belt): this item goes to +200


def max_enhancement(item):
    return OVER_LIMIT_ENHANCEMENT if item.effects("over_limit") else MAX_ENHANCEMENT
FLOORS_PER_SECTION = 20


def item_level_for(floor, difficulty):
    """Item level of an item from this floor of a dungeon."""
    if floor < 1:
        raise ValueError("Floors start at 1.")
    return ((floor - 1) // FLOORS_PER_SECTION + 1) * difficulty


# --- Cost -------------------------------------------------------------------
# Going to +N costs N x 1000 gold and N crystals (designer, 2026-12-25), the
# same for every rarity and item level. +1 is at half price, rising evenly to
# the full price at +25 (designer, 2026-12-26). Assumed: gold rounds to the
# nearest 100, crystals round up.
GOLD_PER_STEP = 1000
CRYSTALS_PER_STEP = 1
FULL_COST_FROM = 25


def enhancement_cost(item):
    """(gold, enhancement crystals) for the item's next step."""
    n = item.enhancement + 1
    gold, crystals = GOLD_PER_STEP * n, CRYSTALS_PER_STEP * n
    if n < FULL_COST_FROM:
        part, whole = FULL_COST_FROM + n - 2, 2 * (FULL_COST_FROM - 1)     # 24/48 at +1
        gold = (gold * part + 50 * whole) // (100 * whole) * 100
        crystals = -(-crystals * part // whole)
    return gold, crystals


CRYSTAL_NAMES = {"enhancement_crystals": "Enhancement Crystals",
                 "reforging_crystals": "Reforging Crystals",
                 "removal_crystals": "Removal Crystals",
                 "transcendence_crystals": "Transcendence Crystals",
                 "upgrade_crystals": "Upgrade Crystals",
                 "polishing_crystals": "Polishing Crystals",
                 "altering_crystals": "Altering Crystals"}
CRYSTAL_KINDS = tuple(CRYSTAL_NAMES)


class Purse(object):
    """What enhancement is paid with: gold and each kind of crystal
    (Purse(gold=5, upgrade_crystals=1)). Gold has no limit. The party's own
    is loot.Inventory."""

    def __init__(self, gold=0, **crystals):
        self.gold = gold
        for kind in crystals:
            check_crystal_kind(kind)
        for kind in CRYSTAL_KINDS:
            setattr(self, kind, crystals.get(kind, 0))

    def can_pay(self, gold=0, **crystals):
        return can_pay(self, gold, crystals)

    def pay(self, gold=0, **crystals):
        check_payment(self, gold, crystals)
        self.gold -= gold
        for kind, n in crystals.items():
            setattr(self, kind, getattr(self, kind) - n)

    def to_dict(self):
        return dict([("gold", self.gold)] + [(k, getattr(self, k)) for k in CRYSTAL_KINDS])

    @classmethod
    def from_dict(cls, d):
        return cls(d.get("gold", 0), **dict((k, d.get(k, 0)) for k in CRYSTAL_KINDS))


def check_crystal_kind(kind):
    if kind not in CRYSTAL_KINDS:
        raise ValueError("Unknown crystal: {!r}".format(kind))


def can_pay(purse, gold, crystals):
    for kind in crystals:
        check_crystal_kind(kind)
    return purse.gold >= gold and all(getattr(purse, k) >= n for k, n in crystals.items())


def check_payment(purse, gold, crystals):
    if not can_pay(purse, gold, crystals):
        raise ValueError("Not enough to pay: " + ", ".join(
            ["{} gold".format(gold)] + ["{} {}".format(n, CRYSTAL_NAMES[k])
                                        for k, n in crystals.items()]))


# --- Buff step ----------------------------------------------------------------
ARMOR_KINDS = ("helmet", "body_armor", "gloves", "pants")

# DRAFT: the small range a mark buff rolls (unused now: Aggression / Turtle
# add one stack's worth, Nimble 5% of its downside).
MARK_BUFF_PER_ITEM_LEVEL = (1, 2)
# Marks: which stats a buff gives as a passive.
MARK_PASSIVE_BUFFS = {
    "aggression": ("physical_damage", "physical_defense"),
    "turtle": ("physical_defense", "magical_defense"),
}
# DRAFT: doesn't grow with item level.
FLAT_BUFFS = {"evasion": (1, 1)}

# Boots: +1 Movement every 10 buff steps, any rarity and item level (the
# designer, 2026-12-19: massive Movement is fine if it's invested in).
# On top of the base Movement fixed by item level (base_items).
BOOTS_STEPS_PER_MOVEMENT = 10
# Aggression / Turtle marks: +1 max stack every 12 buff steps (2026-12-20,
# "for now"); every buff step also adds one stack's worth of the mark's
# effect as a flat passive (+3 = +3 PATK, +3 PDEF on a +1/+1 mark).
MARK_STEPS_PER_STACK = 12


def boots_steps_per_movement(item):
    return BOOTS_STEPS_PER_MOVEMENT


def buff_steps_taken(item):
    """Buff steps so far: +N minus the steps that went into mods."""
    return item.enhancement - sum(m.level for m in item.mods if m is not None)
RARITY_BUFF_PERCENT = {"normal": 100, "rare": 125, "epic": 150, "legendary": 200}


def nimble_downsides(item):
    """The stats a Nimble mark takes away (its buffs raise these)."""
    return tuple(sorted(s for s, v in item.mark_bonus.items() if v < 0))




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
        if kind == "mark":         # one stack's worth of its effect, as a passive
            return tuple(sorted(s for s, v in item.mark_bonus.items() if v > 0)) \
                or MARK_PASSIVE_BUFFS[item.mark_type]
        return ()
    if item.kind == "boots":
        return ("movement",)
    if item.kind == "belt":    # belts: the inherent can't be enhanced (mod steps only)
        return ()
    return tuple(sorted(s for s, v in item.inherent.items() if v > 0))


# A buff step re-rolls the item's own inherent range (its base item's) and
# adds this % of the roll, rounded down, at least 1 (designer, 2026-12-20).
# +1 per rarity: Normal 12%, Rare 13%, Epic 14%, Legendary 15%.
INHERENT_BUFF_PERCENT = {"normal": 12, "rare": 13, "epic": 14, "legendary": 15}
MIN_INHERENT_BUFF = 1


def inherent_range(item, stat):
    """The (low, high) the item's inherent `stat` was rolled from: its base
    item's range, or (for items made by hand) its own base value."""
    ranges = getattr(item, "inherent_ranges", None) or {}
    if stat in ranges:
        return tuple(ranges[stat])
    if stat == "attack":
        value = item.base_bow_attack if getattr(item, "subweapon_type", None) == "quiver" \
            else item.base_attack
    else:
        value = item.inherent.get(stat, item.stat_bonuses.get(stat,
                                  item.attribute_bonuses.get(stat, 0)))
    return value, value


def _inherent_buff(item, stat, roll):
    return max(MIN_INHERENT_BUFF, roll * INHERENT_BUFF_PERCENT[item.rarity] // 100)


def _stack_passive(item, stat):
    """Aggression / Turtle: a buff step adds one stack's worth as a flat passive
    (+1 PATK, +1 PDEF on a "+1 PATK, +1 PDEF" mark; doesn't stack up)."""
    if getattr(item, "subweapon_type", None) == "mark" and item.mark_type in MARK_PASSIVE_BUFFS:
        return item.mark_bonus.get(stat) or 1
    return None


# Nimble marks: each buff step takes 5% of the downside away, so 20 buffs
# clear it; after that each step keeps adding the same 5% as a positive
# (2026-12-20: "if they invest that much, then it's fair").
NIMBLE_PERCENT_PER_STEP = 5


def _nimble_step(item, stat, step):
    """What buff step `step` (1st, 2nd...) adds to a Nimble downside. Counted
    from the total so 20 steps land exactly on 0."""
    down = -item.mark_bonus[stat]
    total = lambda n: down * n * NIMBLE_PERCENT_PER_STEP // 100
    return total(step) - total(step - 1)


def _is_nimble(item):
    return getattr(item, "subweapon_type", None) == "mark" and item.mark_type == "nimble"


def buff_range(item, stat):
    """(low, high) a buff step to `stat` adds on this item."""
    if _is_nimble(item):
        down = -item.mark_bonus[stat]
        return (down * NIMBLE_PERCENT_PER_STEP // 100,
                -(-down * NIMBLE_PERCENT_PER_STEP // 100))
    one = _stack_passive(item, stat)
    if one is not None:
        return one, one
    if getattr(item, "subweapon_type", None) == "mark":
        low, high = MARK_BUFF_PER_ITEM_LEVEL
        pct = RARITY_BUFF_PERCENT[item.rarity]
        level = item.item_level
        return low * level * pct // 100, high * level * pct // 100
    if stat in FLAT_BUFFS:
        return FLAT_BUFFS[stat]
    low, high = inherent_range(item, stat)
    return _inherent_buff(item, stat, low), _inherent_buff(item, stat, high)


def buff_roll(item, stat, rng):
    """One buff step's amount for `stat`."""
    if _is_nimble(item):
        return _nimble_step(item, stat, buff_steps_taken(item) + 1)
    one = _stack_passive(item, stat)
    if one is not None:
        return one
    if getattr(item, "subweapon_type", None) == "mark" or stat in FLAT_BUFFS:
        return rng.randint(*buff_range(item, stat))
    return _inherent_buff(item, stat, rng.randint(*inherent_range(item, stat)))


# --- Mod step -------------------------------------------------------------------
# Mod Rarity: every rolled mod has its own rarity, at most one step above
# the item's (equipment.max_mod_rarity). Higher rarity items skew to higher
# rarity mods. Rolled first, then a mod that can have that rarity.
# DRAFT weights (designer: Legendary items mostly Rare-Epic, Normal mods rare
# on them, Legendary mods about 10%). LUK doesn't change them (no LUK
# cheese); items that guarantee or skew Mod Rarity come later.
MOD_RARITY_WEIGHTS = {
    "normal":    {"normal": 85, "rare": 15},
    "rare":      {"normal": 50, "rare": 35, "epic": 15},
    "epic":      {"normal": 25, "rare": 40, "epic": 30, "legendary": 5},
    "legendary": {"normal": 10, "rare": 40, "epic": 40, "legendary": 10},
}


def shifted_ranges(rows, start="normal", step=1):
    """Shorthand for a mod's table: `rows` is the lowest rarity's (low, high)
    per item level (item level 1 first); each rarity above adds `step` to
    both ends. +PATK = shifted_ranges([(5, 10), (7, 12), ...])."""
    table = {}
    first = MOD_RARITIES.index(start)
    for i, rarity in enumerate(MOD_RARITIES[first:]):
        table[rarity] = dict((level, (low + i * step, high + i * step))
                             for level, (low, high) in enumerate(rows, 1))
    return table


class PoolMod(object):
    """One mod in the pool. ranges: {mod rarity: {item level: (low, high)}};
    a value rolls evenly in its range, both ends included. A rarity missing
    from the table can't roll (a minimum rarity), nor can an item
    level missing from it. kinds: item kinds it can roll on (None = any;
    some mods are slot exclusive). A kind can name a weapon or subweapon
    type: "weapon:staff", "subweapon:orb" ("weapon" = every main weapon).

    improve: only for **Exceptional Mods** - mods that grow their own way
    when improved: improve(new_level) -> what that improvement adds (e.g.
    Movement +1 a level, +2 from level 5). Every other mod improves by a
    new roll in its range at its own rarity.

    improve_roll: also Exceptional - an improvement rolls the range as usual
    and this turns that roll into what it adds (% Damage: half, rounded
    down).

    improve_every: with improve_roll, only every this many improvements
    add anything (% HP / MP: a half roll every 2).

    requires_stat: the item must have this Inherent to roll it (+% PDEF
    needs a PDEF armor or belt; never boots).

    requires_element: the item's element must be this (+% Fire Spell
    damage only on fire staffs).

    roll_step: values come in blocks of this (HP: 10 -> 10, 20, ... 50).

    fixed: can never be improved (Extra Attack Extra Attack): mod steps
    skip it."""

    def __init__(self, mod, ranges, kinds=None, improve=None, roll_step=1,
                 improve_roll=None, improve_every=1, requires_stat=None,
                 requires_element=None, fixed=False):
        self.mod = dict(mod)    # {"stat": "STR"} / {"effect": ...} / {..., "applies_to"}
        for rarity in ranges:
            if rarity not in MOD_RARITIES:
                raise ValueError("Unknown mod rarity: {}".format(rarity))
        self.ranges = ranges
        self.kinds = tuple(kinds) if kinds else None
        self.improve = improve
        self.improve_roll = improve_roll
        self.improve_every = improve_every
        self.requires_stat = requires_stat
        self.requires_element = requires_element
        self.fixed = fixed
        self.roll_step = roll_step

    @property
    def is_exceptional(self):
        return self.improve is not None or self.improve_roll is not None or self.fixed

    @property
    def min_rarity(self):
        return min(self.ranges, key=MOD_RARITIES.index)

    def range_for(self, rarity, item_level):
        """(low, high), or None when it can't roll at this rarity/level."""
        return self.ranges.get(rarity, {}).get(item_level)

    def fits_kind(self, item):
        if self.kinds is None or item.kind in self.kinds:
            return True
        sub_type = getattr(item, "weapon_type", None) or getattr(item, "subweapon_type", None)
        return "{}:{}".format(item.kind, sub_type) in self.kinds

    def fits(self, item):
        """Can roll on this item at some rarity the item allows."""
        if self.requires_stat and getattr(item, "inherent", {}).get(self.requires_stat, 0) <= 0:
            return False
        if self.requires_element and getattr(item, "element", None) not in (
                self.requires_element, "all"):
            return False
        return (self.fits_kind(item)
                and any(self.range_for(r, item.item_level) for r in allowed_mod_rarities(item)))

    def roll_value(self, rarity, item_level, rng):
        bounds = self.range_for(rarity, item_level)
        if bounds is None:
            raise ValueError("{} can't roll {} at item level {}.".format(
                self.mod, rarity, item_level))
        low, high = bounds
        return rng.randrange(low, high + 1, self.roll_step)

    def roll(self, item, rarity, rng):
        d = dict(self.mod, rarity=rarity)
        d["value"] = self.roll_value(rarity, item.item_level, rng)
        return Modifier.from_dict(d)

    def matches(self, mod):
        return Modifier.from_dict(dict(self.mod, value=0)).same_kind(mod)


def allowed_mod_rarities(item):
    top = MOD_RARITIES.index(max_mod_rarity(item.rarity))
    return MOD_RARITIES[:top + 1]


ARMOR_AND_ACCESSORY_KINDS = ARMOR_KINDS + ("boots",) + ACCESSORY_KINDS
# Which weapons roll PATK / MATK (tomes are always Unique, so never roll).
# Bows, quivers and marks roll both. Accessories roll both.
PATK_KINDS = ("weapon:sword", "weapon:spear", "weapon:axe", "weapon:bow",
              "subweapon:dagger", "subweapon:quiver", "subweapon:mark") + ACCESSORY_KINDS
MATK_KINDS = ("weapon:staff", "weapon:bow", "subweapon:quiver", "subweapon:mark",
              "subweapon:orb") + ACCESSORY_KINDS

# Normal row per item level 1-5 (confirmed). Each rarity +1 both ends.
PATK_RANGES = shifted_ranges([(5, 10), (7, 12), (10, 15), (14, 18), (20, 25)])
# Every attribute mod (+STR ... +LUK) rolls these (confirmed). Normal row,
# each rarity +1 both ends. Armor and accessories only (not weapons or
# subweapons).
ATTRIBUTE_RANGES = shifted_ranges([(3, 5), (4, 8), (6, 10), (9, 15), (12, 18)])

# MATK rolls the same table as PATK (its own item kinds).
MATK_RANGES = PATK_RANGES
# HP: Normal row, each rarity +20 both ends, in blocks of 10. Armor and
# accessories (not weapons or subweapons), like attributes.
HP_RANGES = shifted_ranges([(10, 50), (40, 90), (80, 150), (120, 200), (180, 300)], step=20)

# Initiative: an Exceptional Mod, accessories only. A fixed value per
# rarity and item level (base cap 3 for now; better at higher item levels
# later). Higher rarity starts higher; every rarity improves the same way.
def table(rows):
    """{rarity: (range per item level 1-5)}; a range is (low, high) or one
    number (fixed)."""
    return dict((rarity, dict((level, r if isinstance(r, tuple) else (r, r))
                              for level, r in enumerate(row, 1)))
                for rarity, row in rows.items())


def growing_gap_improve(first_gap):
    """+1 after `first_gap` improvements, then 2x that more, then 3x...
    (Initiative 4: mod levels 5, 13, 25; MAX EVA 5: 6, 16, 31)."""
    def improve(new_level):
        improvements = new_level - 1
        gap = at = first_gap
        while at < improvements:
            gap += first_gap
            at += gap
        return 1 if at == improvements else 0
    return improve


INITIATIVE_RANGES = table({
    "normal": (1, 1, (1, 2), 2, (2, 3)),
    "rare": ((1, 2), (1, 2), 2, (2, 3), (2, 3)),
    "epic": ((1, 2), 2, (2, 3), (2, 4), (3, 4)),
    "legendary": ((1, 2), (1, 3), (2, 3), 3, (3, 4)),
})
initiative_improve = growing_gap_improve(4)


# PDEF / MDEF: the same table, each rarity +1 both ends. Armor (boots
# included) and marks only.
DEFENSE_KINDS = ARMOR_KINDS + ("boots", "subweapon:mark")
DEFENSE_RANGES = shifted_ranges([(2, 4), (3, 6), (5, 10), (9, 14), (12, 16)])


# EVA: an Exceptional Mod, helmet, boots and pants only. Rare: min +1,
# Epic: min +1 again, Legendary: max +1. A min above the max is held at
# the max (Epic item level 1: 4-3 -> 3-3; confirmed). Improving: +1 a level.
EVA_NORMAL = [(2, 3), (3, 6), (5, 8), (7, 9), (8, 10)]
EVA_SHIFTS = {"normal": (0, 0), "rare": (1, 0), "epic": (2, 0), "legendary": (2, 1)}
EVA_RANGES = dict(
    (rarity, dict((level, (min(low + dl, high + dh), high + dh))
                  for level, (low, high) in enumerate(EVA_NORMAL, 1)))
    for rarity, (dl, dh) in EVA_SHIFTS.items())


# MAX EVA (evasion cap): an Exceptional Mod, Epic minimum, same slots as
# EVA. Improving like Initiative, gaps of 5, 10, 15... (mod levels 6, 16, 31).
MAX_EVA_RANGES = {
    "epic": {1: (1, 2), 2: (1, 2), 3: (2, 3), 4: (2, 4), 5: (3, 4)},
    "legendary": {1: (2, 3), 2: (2, 4), 3: (3, 4), 4: (3, 5), 5: (4, 6)},
}
max_eva_improve = growing_gap_improve(5)


# Movement: an Exceptional Mod, boots and belts only. Fixed values.
# Improving: +1 every 10 improvements (mod levels 11, 21, 31, 41).
MOVEMENT_RANGES = table({
    "normal": (1, 1, 1, 1, (1, 2)),
    "rare": (1, 1, 1, (1, 2), 2),
    "epic": (1, 1, (1, 2), 2, (2, 3)),
    "legendary": ((1, 2), 2, 2, (2, 3), (2, 4)),
})
MOVEMENT_EVERY = 10


def movement_improve(new_level):
    improvements = new_level - 1
    return 1 if improvements % MOVEMENT_EVERY == 0 else 0


def max_shifted_ranges(rows, start="normal", step=1):
    """Like shifted_ranges, but each rarity raises only the max."""
    first = MOD_RARITIES.index(start)
    return dict((rarity, dict((level, (low, high + i * step))
                              for level, (low, high) in enumerate(rows, 1)))
                for i, rarity in enumerate(MOD_RARITIES[first:]))


WEAPON_KINDS = ("weapon", "subweapon")
# CRIT: an Exceptional Mod. Each rarity: max +1. Improving: +1 every 2
# improvements (mod levels 3, 5, 7...). All weapons, subweapons, gloves,
# amulets.
CRIT_RANGES = max_shifted_ranges([(2, 4), (3, 5), (4, 8), (6, 10), (8, 12)])


def crit_improve(new_level):
    return 1 if (new_level - 1) % 2 == 0 else 0


# CRIT DMG: Rare minimum, each rarity max +5, a normal mod (improvements
# roll again). Weapons, subweapons, rings.
CRIT_DMG_RANGES = max_shifted_ranges([(5, 15), (10, 20), (15, 30), (20, 35), (20, 40)],
                                     start="rare", step=5)

# MP: each rarity +10 both ends, in blocks of 10. Accessories, staffs, orbs.
MP_RANGES = shifted_ranges([(10, 30), (20, 40), (30, 50), (50, 80), (70, 100)], step=10)
MP_KINDS = ACCESSORY_KINDS + ("weapon:staff", "subweapon:orb")


def every_n_improve(n):
    """+1 every n improvements, the same gap each time (Movement 10: mod
    levels 11, 21, 31; Extra Attack 5: 6, 11, 16)."""
    return lambda new_level: 1 if (new_level - 1) % n == 0 else 0


# Extra Attack: an Exceptional Mod, Rare minimum. +1 every 5 improvements.
# Gloves, rings, spears, quivers.
EXTRA_ATTACK_RANGES = table({
    "rare": ((1, 2), 2, (2, 3), 3, (3, 4)),
    "epic": (2, (2, 3), (2, 4), (3, 4), (3, 4)),
    "legendary": (2, 3, (3, 4), (3, 5), (4, 5)),
})
EXTRA_ATTACK_KINDS = ("gloves", "ring", "weapon:spear", "subweapon:quiver")

# Block Chance: Exceptional, Legendary only, gloves only. +1 every 3
# improvements (mod levels 4, 7, 10...).
BLOCK_CHANCE_RANGES = {"legendary": {1: (2, 5), 2: (4, 8), 3: (6, 10), 4: (9, 15),
                                     5: (10, 18)}}
# Block Damage Reduction: Exceptional, Legendary only, helmet only. +1 every
# 15 improvements (mod levels 16, 31, 46): a level-46 2% roll on an item
# level 5 helmet = +5, 90 -> the 95 cap.
BLOCK_REDUCTION_RANGES = {"legendary": {1: (1, 1), 2: (1, 1), 3: (1, 1), 4: (1, 1),
                                        5: (1, 2)}}

# EXP / Gold gain: Exceptional, Epic minimum, amulet only. Legendary +10
# both ends. Improving: +2 a level (no new roll).
GAIN_RANGES = {"epic": {1: (10, 20), 2: (20, 30), 3: (30, 40), 4: (40, 50), 5: (50, 60)}}
GAIN_RANGES["legendary"] = dict((lvl, (lo + 10, hi + 10))
                                for lvl, (lo, hi) in GAIN_RANGES["epic"].items())

# Lucky Roll: Exceptional, Legendary only, amulet only. +1 at mod level 25
# and at mod level 50 (exactly those), nothing else. The rare item grinder
# mod: counts for the whole party.
LUCKY_ROLL_RANGES = {"legendary": {1: (1, 2), 2: (1, 2), 3: (2, 3), 4: (2, 4), 5: (3, 5)}}
LUCKY_ROLL_LEVELS = (25, 50)

# -MP Cost (flat): Exceptional, Epic minimum, ring only. +1 every 10
# improvements (mod levels 11, 21, 31...).
MP_COST_RANGES = table({
    "epic": (1, (1, 2), (1, 3), (2, 3), (2, 3)),
    "legendary": ((1, 2), (1, 3), (2, 3), (2, 4), (3, 4)),
})
# -% MP Cost: Rare minimum, a normal mod (improvements roll again). Orbs,
# rings, helmets, staffs. The stat is hard capped at 80%.
MP_COST_PERCENT_RANGES = table({
    "rare": (1, (1, 2), (1, 2), (2, 3), (2, 3)),
    "epic": ((1, 2), (1, 2), (2, 3), (2, 3), 3),
    "legendary": ((1, 2), (1, 2), (2, 3), (2, 4), (3, 4)),
})

# +% PATK / +% MATK: the same table, the same items as the flat versions.
# Rare: max +1, Epic: max +1 again, Legendary: min +1 (on top of Epic's).
ATK_PERCENT_NORMAL = [(1, 3), (2, 4), (3, 7), (5, 10), (8, 12)]
ATK_PERCENT_SHIFTS = {"normal": (0, 0), "rare": (0, 1), "epic": (0, 2), "legendary": (1, 2)}
ATK_PERCENT_RANGES = dict(
    (rarity, dict((level, (low + dl, high + dh))
                  for level, (low, high) in enumerate(ATK_PERCENT_NORMAL, 1)))
    for rarity, (dl, dh) in ATK_PERCENT_SHIFTS.items())

# +% Damage: Exceptional, joins the % Damage pool (with the accessory
# implicit). Each rarity: max +1. Improving: a roll of the range, halved and
# rounded down. Main weapons, daggers, quivers, belts, gloves.
DAMAGE_PERCENT_RANGES = max_shifted_ranges([(1, 2), (2, 5), (4, 7), (6, 9), (8, 10)])
DAMAGE_PERCENT_KINDS = ("weapon", "subweapon:dagger", "subweapon:quiver", "belt", "gloves")

# +% HP / +% MP: Exceptional; join the stat's % pool. Epic: min +1 (no
# range left), Legendary: max +1. HP: accessories; MP: accessories and orbs.
# Improving: every 2 improvements, a roll of the range halved (rounded down).
HP_MP_PERCENT_RANGES = {"rare": {1: (1, 2), 2: (2, 3), 3: (3, 4), 4: (4, 5), 5: (5, 6)}}
HP_MP_PERCENT_RANGES["epic"] = dict((l, (lo + 1, hi)) for l, (lo, hi)
                                    in HP_MP_PERCENT_RANGES["rare"].items())
HP_MP_PERCENT_RANGES["legendary"] = dict((l, (lo, hi + 1)) for l, (lo, hi)
                                         in HP_MP_PERCENT_RANGES["epic"].items())
# +% PDEF / +% MDEF: armor only; +% of that armor's own defense implicit.
ITEM_DEFENSE_PERCENT_RANGES = shifted_ranges([(2, 3), (3, 5), (4, 6), (5, 7), (6, 8)])

# +% Weapon Arts / +% Spell damage: skill damage boosts. Exceptional:
# improving adds a roll halved (rounded down). Arts: main weapons and
# daggers; Spell: staffs and orbs.
SKILL_DAMAGE_RANGES = shifted_ranges([(1, 3), (2, 5), (4, 7), (6, 8), (7, 10)])
# +% <element> Spell damage: Rare minimum, staffs only, the staff's own
# element. Exceptional the same way (half roll).
ELEMENT_SPELL_RANGES = shifted_ranges([(4, 8), (6, 12), (8, 16), (10, 20), (15, 30)],
                                      start="rare")
HALF_ROLL = lambda roll: roll // 2


def at_levels(*levels):
    """+1 at exactly these mod levels, nothing else."""
    return lambda new_level: 1 if new_level in levels else 0


# Weapon-specific mods (all Exceptional).
BARRAGE_GAIN_RANGES = {"epic": {4: (1, 1), 5: (2, 2)}, "legendary": {4: (2, 2), 5: (2, 2)}}
BARRAGE_CAP_RANGES = table({
    "epic": (1, (1, 2), (1, 2), (2, 3), (2, 3)),
    "legendary": (1, (1, 2), (1, 2), (2, 3), (2, 4)),
})
BARRAGE_SAVE_RANGES = {"legendary": {5: (1, 1)}}
CLEAVE_RANGES = {"epic": {3: (1, 1), 4: (1, 2), 5: (2, 3)},
                 "legendary": {3: (1, 2), 4: (1, 3), 5: (2, 3)}}
HEAVY_HITTER_BONUS_RANGES = {"epic": {2: (10, 15), 3: (20, 25), 4: (30, 35), 5: (40, 45)}}
HEAVY_HITTER_BONUS_RANGES["legendary"] = dict(          # Legendary: max +5
    (lvl, (lo, hi + 5)) for lvl, (lo, hi) in HEAVY_HITTER_BONUS_RANGES["epic"].items())
# Challenger: helmets only, can't be improved; the party's total makes
# rare Floor Trials show up more (trials.challenger_weights).
CHALLENGER_RANGES = {"epic": {3: (1, 1), 4: (1, 2), 5: (2, 2)},
                     "legendary": {3: (1, 2), 4: (1, 2), 5: (2, 2)}}
# Spears: may be deleted after playtest 1. Can't be improved.
EXTRA_ATTACK_EXTRA_ATTACK_RANGES = {"legendary": {4: (1, 1), 5: (2, 2)}}

# HP Regen (% of max HP at Turn Start): Exceptional, Rare minimum, each
# rarity max +1; body armor and pants; +1 every 4 improvements (5, 9, 13).
HP_REGEN_RANGES = max_shifted_ranges([(1, 2), (2, 3), (4, 5), (4, 6), (5, 6)], start="rare")
# MP Regen (flat MP at Turn Start): Epic minimum, Legendary max +1; a
# normal mod. All armor, staffs, orbs, quivers.
MP_REGEN_RANGES = max_shifted_ranges([(1, 1), (1, 2), (2, 3), (2, 4), (3, 4)], start="epic")

# % Ignore PDEF / MDEF: Exceptional, Legendary only, item level 4+ only,
# main weapons only (PDEF: swords, spears, axes, bows; MDEF: staffs, bows).
# +1 every 5 improvements (mod levels 6, 11, 16...).
DEFENSE_IGNORE_RANGES = {"legendary": {4: (5, 5), 5: (10, 10)}}

# Debuff mods: Armor Break (PDEF), Shatter (MDEF), Poison. The same table,
# each rarity +1 both ends. Each Armor Break / Shatter stack lasts 1 Cycle.
# Poison: Exceptional, +1 a level. Main weapons, daggers, quivers, marks,
# gloves (quivers, marks and gloves give it to the main weapon's hits).
DEBUFF_RANGES = shifted_ranges([(1, 2), (3, 4), (4, 5), (5, 7), (6, 8)])
DEBUFF_KINDS = ("weapon", "subweapon:dagger", "subweapon:quiver", "subweapon:mark", "gloves")

# +% Healing: Rare minimum, each rarity max +1. +% Healing Efficiency: Epic
# minimum. Both normal mods (improvements roll again); staffs and amulets.
HEALING_RANGES = max_shifted_ranges([(1, 2), (2, 4), (3, 5), (4, 5), (5, 6)], start="rare")
HEALING_EFFICIENCY_RANGES = table({
    "epic": (1, (1, 2), (2, 3), 3, (3, 4)),
    "legendary": ((1, 2), 2, (2, 3), (3, 4), (3, 5)),
})

MOD_POOL = ([PoolMod({"stat": "physical_damage"}, PATK_RANGES, kinds=PATK_KINDS),
             PoolMod({"stat": "magical_damage"}, MATK_RANGES, kinds=MATK_KINDS),
             PoolMod({"stat": "hp"}, HP_RANGES, kinds=ARMOR_AND_ACCESSORY_KINDS,
                     roll_step=10),
             PoolMod({"stat": "initiative"}, INITIATIVE_RANGES, kinds=ACCESSORY_KINDS,
                     improve=initiative_improve),
             PoolMod({"stat": "movement"}, MOVEMENT_RANGES, kinds=("boots", "belt"),
                     improve=movement_improve),
             PoolMod({"stat": "physical_defense"}, DEFENSE_RANGES, kinds=DEFENSE_KINDS),
             PoolMod({"stat": "magical_defense"}, DEFENSE_RANGES, kinds=DEFENSE_KINDS),
             PoolMod({"stat": "evasion"}, EVA_RANGES, kinds=("helmet", "boots", "pants"),
                     improve=lambda new_level: 1),
             PoolMod({"stat": "evasion_cap"}, MAX_EVA_RANGES,
                     kinds=("helmet", "boots", "pants"), improve=max_eva_improve),
             PoolMod({"stat": "crit_rate"}, CRIT_RANGES,
                     kinds=WEAPON_KINDS + ("gloves", "amulet"), improve=crit_improve),
             PoolMod({"stat": "crit_damage"}, CRIT_DMG_RANGES, kinds=WEAPON_KINDS + ("ring",)),
             PoolMod({"stat": "mp"}, MP_RANGES, kinds=MP_KINDS, roll_step=10),
             PoolMod({"stat": "extra_attack"}, EXTRA_ATTACK_RANGES, kinds=EXTRA_ATTACK_KINDS,
                     improve=every_n_improve(5)),
             PoolMod({"stat": "block_chance"}, BLOCK_CHANCE_RANGES, kinds=("gloves",),
                     improve=every_n_improve(3)),
             PoolMod({"stat": "block_reduction"}, BLOCK_REDUCTION_RANGES, kinds=("helmet",),
                     improve=every_n_improve(15)),
             PoolMod({"stat": "exp_gain"}, GAIN_RANGES, kinds=("amulet",),
                     improve=lambda new_level: 2),
             PoolMod({"stat": "gold_gain"}, GAIN_RANGES, kinds=("amulet",),
                     improve=lambda new_level: 2),
             PoolMod({"stat": "lucky_roll"}, LUCKY_ROLL_RANGES, kinds=("amulet",),
                     improve=lambda new_level: 1 if new_level in LUCKY_ROLL_LEVELS else 0),
             PoolMod({"stat": "mp_cost_reduction"}, MP_COST_RANGES, kinds=("ring",),
                     improve=every_n_improve(10)),
             PoolMod({"stat": "mp_cost_percent"}, MP_COST_PERCENT_RANGES,
                     kinds=("subweapon:orb", "ring", "helmet", "weapon:staff")),
             PoolMod({"stat": "physical_damage_percent"}, ATK_PERCENT_RANGES, kinds=PATK_KINDS),
             PoolMod({"stat": "magical_damage_percent"}, ATK_PERCENT_RANGES, kinds=MATK_KINDS),
             PoolMod({"stat": "damage_bonus"}, DAMAGE_PERCENT_RANGES, kinds=DAMAGE_PERCENT_KINDS,
                     improve_roll=lambda roll: roll // 2),
             PoolMod({"stat": "hp_percent"}, HP_MP_PERCENT_RANGES, kinds=ACCESSORY_KINDS,
                     improve_roll=lambda roll: roll // 2, improve_every=2),
             PoolMod({"stat": "mp_percent"}, HP_MP_PERCENT_RANGES,
                     kinds=ACCESSORY_KINDS + ("subweapon:orb",),
                     improve_roll=lambda roll: roll // 2, improve_every=2),
             PoolMod({"stat": "item_physical_defense_percent"}, ITEM_DEFENSE_PERCENT_RANGES,
                     kinds=ARMOR_KINDS + ("belt",), requires_stat="physical_defense"),
             PoolMod({"stat": "item_magical_defense_percent"}, ITEM_DEFENSE_PERCENT_RANGES,
                     kinds=ARMOR_KINDS + ("belt",), requires_stat="magical_defense"),
             PoolMod({"stat": "arts_damage_percent"}, SKILL_DAMAGE_RANGES,
                     kinds=("weapon:sword", "weapon:spear", "weapon:axe", "weapon:bow",
                            "subweapon:dagger"), improve_roll=HALF_ROLL),
             PoolMod({"stat": "spell_damage_percent"}, SKILL_DAMAGE_RANGES,
                     kinds=("weapon:staff", "subweapon:orb"), improve_roll=HALF_ROLL)] +
            [PoolMod({"stat": "{}_spell_damage_percent".format(el)}, ELEMENT_SPELL_RANGES,
                     kinds=("weapon:staff",), requires_element=el, improve_roll=HALF_ROLL)
             for el in ("fire", "wind", "water", "earth")] +
            [PoolMod({"stat": "physical_defense_ignore"}, DEFENSE_IGNORE_RANGES,
                     kinds=("weapon:sword", "weapon:spear", "weapon:axe", "weapon:bow"),
                     improve=every_n_improve(5)),
             PoolMod({"stat": "magical_defense_ignore"}, DEFENSE_IGNORE_RANGES,
                     kinds=("weapon:staff", "weapon:bow"), improve=every_n_improve(5))] +
            [PoolMod({"effect": "barrage_gain_bonus"}, BARRAGE_GAIN_RANGES,
                     kinds=("weapon:bow",), improve=at_levels(20)),
             PoolMod({"effect": "barrage_cap_bonus"}, BARRAGE_CAP_RANGES,
                     kinds=("weapon:bow", "subweapon:quiver"), improve=at_levels(10, 25, 30)),
             PoolMod({"effect": "barrage_save_bonus"}, BARRAGE_SAVE_RANGES,
                     kinds=("weapon:bow",), improve=at_levels(20)),
             PoolMod({"effect": "cleave_bonus"}, CLEAVE_RANGES, kinds=("weapon:sword",),
                     improve=at_levels(15, 30)),
             PoolMod({"stat": "heavy_hitter_bonus"}, HEAVY_HITTER_BONUS_RANGES,
                     kinds=("weapon:axe",), improve=lambda lvl: 5 if (lvl - 1) % 10 == 0 else 0),
             PoolMod({"stat": "extra_attack_extra_attack"}, EXTRA_ATTACK_EXTRA_ATTACK_RANGES,
                     kinds=("weapon:spear",), fixed=True),
             PoolMod({"stat": "challenger"}, CHALLENGER_RANGES, kinds=("helmet",), fixed=True)] +
            [PoolMod({"stat": "hp_regen"}, HP_REGEN_RANGES, kinds=("body_armor", "pants"),
                     improve=every_n_improve(4)),
             PoolMod({"stat": "mp_regen"}, MP_REGEN_RANGES,
                     kinds=ARMOR_KINDS + ("boots", "weapon:staff", "subweapon:orb",
                                          "subweapon:quiver"))] +
            [PoolMod({"effect": "armor_break"}, DEBUFF_RANGES, kinds=DEBUFF_KINDS),
             PoolMod({"effect": "shatter"}, DEBUFF_RANGES, kinds=DEBUFF_KINDS),
             PoolMod({"effect": "poison"}, DEBUFF_RANGES, kinds=DEBUFF_KINDS,
                     improve=lambda new_level: 1)] +
            [PoolMod({"stat": "healing_percent"}, HEALING_RANGES,
                     kinds=("weapon:staff", "amulet")),
             PoolMod({"stat": "healing_efficiency"}, HEALING_EFFICIENCY_RANGES,
                     kinds=("weapon:staff", "amulet"))] +
            [PoolMod({"stat": attr}, ATTRIBUTE_RANGES, kinds=ARMOR_AND_ACCESSORY_KINDS)
             for attr in ATTRIBUTES])


def mod_pool_for(item, pool=None):
    return [p for p in (MOD_POOL if pool is None else pool) if p.fits(item)]


def roll_mod(item, rng, pool=None, exclude=()):
    """One random mod for this item: Mod Rarity first (weights by item
    rarity, only rarities some mod can roll at), then a mod that has that
    rarity, then its value. `exclude`: mods the roll can't be (reforge)."""
    candidates = [p for p in mod_pool_for(item, pool)
                  if not any(p.matches(m) for m in exclude)]
    weights = MOD_RARITY_WEIGHTS[item.rarity]
    rarities = [r for r in allowed_mod_rarities(item)
                if any(p.range_for(r, item.item_level) for p in candidates)]
    if not rarities:
        raise ValueError("No mod can roll on {}.".format(item.name))
    total = sum(weights[r] for r in rarities)
    pick = rng.uniform(0, total)
    rarity = rarities[-1]
    for r in rarities:
        pick -= weights[r]
        if pick <= 0:
            rarity = r
            break
    entry = rng.choice([p for p in candidates if p.range_for(rarity, item.item_level)])
    return entry.roll(item, rarity, rng)


def _improve_amount(item, mod, pool, rng):
    """How much one improvement adds: a new roll of that mod in its range at
    its own rarity and the item level. Exceptional Mods use their own rule.
    A mod the pool doesn't have: its average per level."""
    for entry in pool:
        if entry.matches(mod) and entry.improve is not None:
            return entry.improve(mod.level + 1)
        if entry.matches(mod) and entry.improve_roll is not None:
            if mod.level % entry.improve_every != 0:     # improvements so far + 1
                return 0
            return entry.improve_roll(entry.roll_value(mod.rarity, item.item_level, rng))
        if entry.matches(mod) and entry.range_for(mod.rarity, item.item_level):
            return entry.roll_value(mod.rarity, item.item_level, rng)
    if isinstance(mod.value, bool) or not isinstance(mod.value, (int, float)):
        raise ValueError("{!r} can't be improved.".format(mod))
    return max(1, int(mod.value // mod.level))


# --- Steps ------------------------------------------------------------------------
BUFF = "buff"
MOD = "mod"


def can_enhance(item):
    return not item.is_unique and item.enhancement < max_enhancement(item)


def enhance(item, step, purse, rng=None, pool=None):
    """Pay for and do one enhancement step ("buff" or "mod").
    Returns what happened: {"stat": amount, ...} for a buff, the new or
    improved Modifier for a mod."""
    rng = rng or random
    if item.is_unique:
        raise ValueError("Unique items are fixed as they are.")
    if item.enhancement >= max_enhancement(item):
        raise ValueError("Already +{}.".format(max_enhancement(item)))
    if step == BUFF:
        stats = buff_stats(item)
        if not stats:
            raise ValueError("{} has nothing to buff.".format(item.name))
    elif step == MOD:
        candidates = mod_pool_for(item, pool)
        if not candidates and None in item.mods:
            raise ValueError("No mod can roll on {}.".format(item.name))
        entries = MOD_POOL if pool is None else pool
        fixed = [m for m in item.mods if m is not None
                 and any(p.fixed and p.matches(m) for p in entries)]
        improvable = [i for i, m in enumerate(item.mods) if m is not None and m not in fixed]
        if None not in item.mods and not improvable:
            raise ValueError("No mod on {} can be improved.".format(item.name))
    else:
        raise ValueError("A step is 'buff' or 'mod'.")
    gold, crystals = enhancement_cost(item)
    purse.pay(gold=gold, enhancement_crystals=crystals)

    if step == BUFF:
        if stats == ("movement",):       # boots: +1 every few steps
            steps = buff_steps_taken(item) + 1
            amounts = {"movement": 1} if steps % boots_steps_per_movement(item) == 0 else {}
        else:
            amounts = dict((s, buff_roll(item, s, rng)) for s in stats)
        stacks_up = (getattr(item, "subweapon_type", None) == "mark" and item.mark_cap
                     and (buff_steps_taken(item) + 1) % MARK_STEPS_PER_STACK == 0)
        if "attack" in amounts:
            item.enhance_attack(amounts["attack"])
        else:
            item.enhance_stats(amounts)
        if stacks_up:
            item.mark_cap += 1
            amounts = dict(amounts, mark_cap=1)
        return amounts

    index = None
    if None in item.mods:
        mod = roll_mod(item, rng, pool, exclude=fixed)
        have = [i for i, m in enumerate(item.mods) if m is not None and m.same_kind(mod)]
        if not have:
            item.enhance_with_mod(mod)
            return mod
        index = have[0]    # a mod it has: just improves that one (no new rarity)
    if index is None:      # fixed mods (can't be improved) are skipped
        index = rng.choice(improvable)
    item.improve_mod(index, _improve_amount(item, item.mods[index],
                                            mod_pool_for(item, pool), rng))
    return item.mods[index]


# --- Mod crystals ------------------------------------------------------------------
# Each costs one crystal and no gold: the crystals are just rare (designer,
# 2026-12-25/26). +N always stays buff steps + mod levels, so whatever happens
# to a mod's level happens to +N.
UPGRADE_CHANCE = 50       # % for +1 level; otherwise -1


def _is_fixed(mod, pool):
    return any(p.fixed and p.matches(mod) for p in (MOD_POOL if pool is None else pool))


def _picked_mod(item, index):
    if item.is_unique:
        raise ValueError("Unique items are fixed as they are.")
    if item.mods[index] is None:
        raise ValueError("That modifier slot is empty.")
    return item.mods[index]


def _swap_choices(item, pool):
    """The pool a swapped-in mod rolls from: none the item already has."""
    have = [m for m in item.mods if m is not None]
    choices = [p for p in mod_pool_for(item, pool)
               if not any(p.matches(m) for m in have)]
    if not choices:
        raise ValueError("No other mod can roll on {}.".format(item.name))
    return choices


def reforge(item, index, purse, rng=None, pool=None):
    """Reforging Crystal: swap the mod in slot `index` for another random one
    at level 1. +N drops by the old mod's level - 1. The new mod isn't one the
    item already has. Returns the new Modifier."""
    rng = rng or random
    old = _picked_mod(item, index)
    choices = _swap_choices(item, pool)
    purse.pay(reforging_crystals=1)
    item.mods[index] = roll_mod(item, rng, choices)
    item.enhancement -= old.level - 1
    return item.mods[index]


def transcend(item, index, purse, rng=None, pool=None):
    """Transcendence Crystal: swap the mod in slot `index` for another random
    one that keeps its level (+N stays). The new mod rolls as new, then once
    per level like any improvement. A mod that can't be improved comes at level
    1 and +N drops by the levels lost: it's a gamble (designer, 2026-12-26).
    Returns the new Modifier."""
    rng = rng or random
    old = _picked_mod(item, index)
    choices = _swap_choices(item, pool)
    purse.pay(transcendence_crystals=1)
    new = roll_mod(item, rng, choices)
    if not _is_fixed(new, pool):
        new = _leveled_to(item, new, old.level, choices, rng)
    item.mods[index] = new
    item.enhancement -= old.level - new.level
    return new


def _leveled_to(item, mod, level, entries, rng):
    """The mod improved up to `level`, each step rolled like any improvement."""
    while mod.level < level:
        mod = mod.improved(_improve_amount(item, mod, entries, rng))
    return mod


def polish_mod(item, index, purse, rng=None, pool=None):
    """Polishing Crystal: the mod in slot `index` keeps its kind, Mod Rarity
    and level, but its first roll and every level's roll are rolled again (can
    end up lower). +N stays. Returns the new Modifier."""
    rng = rng or random
    old = _picked_mod(item, index)
    entries = [p for p in mod_pool_for(item, pool)
               if p.matches(old) and p.range_for(old.rarity, item.item_level)]
    if not entries:
        raise ValueError("That mod has no range to roll on {}.".format(item.name))
    low, high = entries[0].range_for(old.rarity, item.item_level)
    if low + entries[0].roll_step > high:
        raise ValueError("That mod always rolls the same value.")
    purse.pay(polishing_crystals=1)
    item.mods[index] = _leveled_to(item, entries[0].roll(item, old.rarity, rng),
                                   old.level, entries, rng)
    return item.mods[index]


def alter_implicit(item, purse, rng=None):
    """Altering Crystal: the item's implicit is rolled again in its base's
    range (every stat of the line; can end up lower). Never the inherent, a
    belt's first line included. Returns the new implicits."""
    from .base_items import BASE_ITEMS
    rng = rng or random
    base = next((b for b in BASE_ITEMS if b.name == item.name), None)
    if item.rarity == "unique" or base is None:
        raise ValueError("{} has no implicit to roll.".format(item.name))
    if not base.implicit_can_change(item.difficulty):
        raise ValueError("The implicit on {} always rolls the same.".format(item.name))
    purse.pay(altering_crystals=1)
    item.implicits = base.roll_implicit(item.difficulty, rng)
    return dict(item.implicits)


def remove_mod(item, index, purse):
    """Removal Crystal: the mod in slot `index` is gone and +N drops by its
    whole level, as if it was never there. Returns the removed Modifier."""
    old = _picked_mod(item, index)
    purse.pay(removal_crystals=1)
    item.mods[index] = None
    item.enhancement -= old.level
    return old


def upgrade_mod(item, index, purse, rng=None, pool=None):
    """Upgrade Crystal: 50% the mod in slot `index` gains a level (and the
    item +1), 50% it loses one (and the item -1); a level 1 mod that loses one
    is removed. Returns the Modifier after it, or None."""
    rng = rng or random
    mod = _picked_mod(item, index)
    if _is_fixed(mod, pool):
        raise ValueError("That mod can't be improved.")
    if item.enhancement >= max_enhancement(item):
        raise ValueError("Already +{}.".format(max_enhancement(item)))
    entries = mod_pool_for(item, pool)
    purse.pay(upgrade_crystals=1)
    if rng.randrange(100) < UPGRADE_CHANCE:
        item.improve_mod(index, _improve_amount(item, mod, entries, rng))
    else:
        item.mods[index] = (None if mod.level == 1
                            else mod.lowered(_last_gain(mod, entries)))
        item.enhancement -= 1
    return item.mods[index]


def _last_gain(mod, entries):
    """What the mod's last level added. An older mod without its history: its
    fixed amount at that level, or its average per level."""
    if mod.gains:
        return mod.gains[-1]
    for p in entries:
        if p.matches(mod) and p.improve is not None:
            return p.improve(mod.level)
    return int(mod.value // mod.level)
