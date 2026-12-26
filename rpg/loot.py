"""Loot: equipment drops come as Bundles (economy, 2026-12-18).

A Bundle only has a rarity and an item level until it's opened. Opening
(outside a dungeon) decides what's inside; the item gets exactly the
Bundle's rarity and item level, at +0 (everything that drops is +0). Unopened Bundles can be sold or traded and
stay in the inventory until removed. Non-equipment loot (gold, crystals...)
comes directly, no Bundle. Unique items also come directly (named items with
fixed mods), never in a Bundle.
"""

import random

from .dungeon import area_level, drop_rarity_weights
from .enhancement import CRYSTAL_KINDS, can_pay, check_payment, item_level_for

BUNDLE_RARITIES = ("normal", "rare", "epic", "legendary")

# Every slot has the same chance for now (designer: accessories may become
# slightly rarer later). Ring counts once: it's one item kind for two slots.
# Main weapons and subweapons are separate slots (2026-12-18).
ARMOR_KINDS = ("helmet", "body_armor", "gloves", "boots", "pants")
ACCESSORY_BUNDLE_KINDS = ("belt", "ring", "amulet")
ITEM_KINDS = ("weapon", "subweapon") + ARMOR_KINDS + ACCESSORY_BUNDLE_KINDS

# Special Bundles only roll one group of kinds ("Armor Bundle"...).
# None = a plain Bundle (any kind).
BUNDLE_CATEGORIES = {
    None: ITEM_KINDS,
    "armor": ARMOR_KINDS,
    "accessory": ACCESSORY_BUNDLE_KINDS,
    "weapon": ("weapon",),
    "subweapon": ("subweapon",),
}

# Slot chances when a Bundle is opened, % (designer, 2026-12-18). The four
# rare slots, a large gap, then the common ones. Special Bundles (Armor,
# Accessory...) use the same weights inside their group; a slot with no
# base item in range is skipped and the rest share its chance.
KIND_WEIGHTS = {
    "amulet": 6.25, "ring": 6.25, "subweapon": 6.25, "belt": 6.25,   # 25% together
    "weapon": 8,
    "boots": 10,
    "body_armor": 12,
    "gloves": 15, "helmet": 15, "pants": 15,
}


class Bundle(object):
    def __init__(self, rarity, item_level, category=None, difficulty=1, level=1,
                 starting=False):
        if rarity not in BUNDLE_RARITIES:
            raise ValueError("Bundles are Normal, Rare, Epic or Legendary.")
        if category not in BUNDLE_CATEGORIES:
            raise ValueError("Unknown Bundle category: %r" % (category,))
        if item_level < 1:
            raise ValueError("Item level starts at 1.")
        self.rarity = rarity
        self.item_level = item_level
        self.category = category
        self.difficulty = difficulty     # the dungeon's: sets implicit ranges
        # Bundle level: the Area Level it dropped at (a character level). It
        # only gives a base whose Level is within +-10 of it.
        self.level = level
        # A gift at the start of a race: Level 1 gear someone in the party can
        # wear when it's opened, never a main weapon (they have one).
        self.starting = starting

    @property
    def name(self):
        words = [self.rarity.capitalize()] + (["Starting"] if self.starting else [])
        if self.category:
            words.append(self.category.capitalize())
        words.append("Bundle")
        return " ".join(words)

    def kinds(self):
        return BUNDLE_CATEGORIES[self.category]

    def roll_kind(self, rng=random, only=None):
        """Which item kind is inside (decided when it's opened). only: the
        kinds allowed (e.g. those with a base item at this level)."""
        kinds = [k for k in self.kinds() if only is None or k in only]
        if not kinds:
            raise ValueError("Nothing can come out of a {}.".format(self.name))
        weights = [KIND_WEIGHTS[k] for k in kinds]
        roll = rng.uniform(0, sum(weights))
        for kind, w in zip(kinds, weights):
            roll -= w
            if roll < 0:
                return kind
        return kinds[-1]

    def open(self, rng=random, bases=None, party=()):
        """What's inside: a slot, then a base item for it, made at exactly
        this Bundle's rarity and item level (+0). Only outside a dungeon
        (the caller checks). party: whose it is (for a starting Bundle)."""
        from .base_items import bases_for, nearest_bases, pick_base, wearable_bases
        if self.starting:
            bases = wearable_bases(party, self.kinds(), bases)
        have = [k for k in self.kinds() if bases_for(k, self.level, bases)]
        if have:     # a slot with nothing in the window: another slot
            base = pick_base(self.roll_kind(rng, have), self.level, rng, bases)
        else:        # genuinely nothing: the nearest Level, outside the window
            options = nearest_bases(self.kinds(), self.level, bases)
            if not options:
                raise ValueError("No base item for a {}.".format(self.name))
            base = rng.choice(options)
        return base.create(self.item_level, self.rarity, self.difficulty, rng)

    def to_dict(self):
        d = {"rarity": self.rarity, "item_level": self.item_level,
             "category": self.category, "difficulty": self.difficulty,
             "level": self.level}
        if self.starting:
            d["starting"] = True
        return d

    @classmethod
    def from_dict(cls, d):
        return cls(d["rarity"], d["item_level"], d.get("category"), d.get("difficulty", 1),
                   d.get("level", 1), d.get("starting", False))

    def __repr__(self):
        return "<%s, level %d, item level %d>" % (self.name, self.level, self.item_level)


def roll_rarity(weights, rng=random):
    rarities = [r for r in BUNDLE_RARITIES if weights.get(r, 0) > 0]
    roll = rng.uniform(0, sum(weights[r] for r in rarities))
    for r in rarities:
        roll -= weights[r]
        if roll < 0:
            return r
    return rarities[-1]


def roll_bundle(floor, difficulty, lucky_roll=0, category=None, rng=random, rarity=None):
    """An equipment drop: only its rarity (floor table + Lucky Roll), item
    level (floor, difficulty) and level (the floor's Area Level). rarity:
    a guaranteed one instead of a roll."""
    if rarity is None:
        rarity = roll_rarity(drop_rarity_weights(floor, lucky_roll), rng)
    return Bundle(rarity, item_level_for(floor, difficulty), category, difficulty,
                  area_level(floor))


# --- Dungeon Reward Chests -----------------------------------------------------------
# Clearing floor 100 shows three chests with what's inside; the party picks
# one (designer, 2026-12-26): an item of the pool, a currency reward, and one
# that is either.
CHEST_CURRENCY = {"gold": 50000, "enhancement_crystals": 50, "upgrade_crystals": 20,
                  "removal_crystals": 15, "reforging_crystals": 8,
                  "polishing_crystals": 5, "altering_crystals": 5,
                  "transcendence_crystals": 1}


class Chest(object):
    """Holds an item, or an amount of one currency ("gold" or a crystal)."""

    def __init__(self, item=None, currency=None, amount=0):
        self.item = item
        self.currency = currency
        self.amount = amount


def take_chest(chest, inventory):
    """What's inside goes into the inventory. InventoryFull: make room first."""
    if chest.item is not None:
        inventory.add(chest.item)
    elif chest.currency == "gold":
        inventory.gold += chest.amount
    else:
        if not inventory.fits_crystals({chest.currency: chest.amount}):
            raise InventoryFull("No room for the crystals.")
        inventory.add_crystals(chest.currency, chest.amount)


def item_chest(floor, difficulty, lucky_roll=0, rng=random):
    """Its rarity follows the floor's drop chances, like a Bundle's."""
    from .base_items import BASE_ITEMS, DUNGEON_REWARD_CHEST_POOL
    base = rng.choice([b for b in BASE_ITEMS if b.name in DUNGEON_REWARD_CHEST_POOL])
    rarity = roll_rarity(drop_rarity_weights(floor, lucky_roll), rng)
    return Chest(item=base.create(item_level_for(floor, difficulty), rarity, difficulty, rng))


def currency_chest(rng=random):
    kind = rng.choice(list(CHEST_CURRENCY))          # even odds (assumed)
    return Chest(currency=kind, amount=CHEST_CURRENCY[kind])


def either_chest(floor, difficulty, lucky_roll=0, rng=random):
    """An item or a currency reward (even odds, assumed)."""
    if rng.random() < 0.5:
        return item_chest(floor, difficulty, lucky_roll, rng)
    return currency_chest(rng)


def roll_chests(floor, difficulty, lucky_roll=0, rng=random):
    """[item, currency, either]"""
    return [item_chest(floor, difficulty, lucky_roll, rng), currency_chest(rng),
            either_chest(floor, difficulty, lucky_roll, rng)]


# --- Selling and breaking down ------------------------------------------------------
# Designer, 2026-12-26: a Normal item is worth 200 gold or 1 Enhancement
# Crystal per item level; better rarities a multiple of that, rounded down.
# Each enhancement level adds a flat bit on top, far less than it cost: that
# punishes overcommitting on purpose.
SELL_GOLD = 200
BREAK_DOWN_CRYSTALS = 1
SELL_GOLD_PER_ENHANCEMENT = 1000
BREAK_DOWN_CRYSTALS_PER_ENHANCEMENT = 1
RARITY_VALUE_PERCENT = {"normal": 100, "rare": 150, "epic": 200, "legendary": 400}


def _worth(thing, base, per_enhancement):
    if thing.rarity not in RARITY_VALUE_PERCENT:
        raise ValueError("{} items have no price.".format(thing.rarity.capitalize()))
    return (base * thing.item_level * RARITY_VALUE_PERCENT[thing.rarity] // 100
            + per_enhancement * getattr(thing, "enhancement", 0))      # Bundles have none


def sell_price(thing):
    """Gold for an item or an unopened Bundle."""
    return _worth(thing, SELL_GOLD, SELL_GOLD_PER_ENHANCEMENT)


# TEMPORARY, playtest 1 only (designer, 2026-12-26): the Dungeon Reward Chest
# items break down into these instead of their base Enhancement Crystals, at
# any rarity. Back to normal once level 75+ isn't an exp desert and dungeon 2
# exists: empty this table. (highest item Level, crystal, amount)
CHEST_ITEM_BREAK_DOWN = (
    (75, "reforging_crystals", 10),
    (80, "polishing_crystals", 10),
    (85, "transcendence_crystals", 2),
    (90, "transcendence_crystals", 3),
    (95, "transcendence_crystals", 5),
    (100, "transcendence_crystals", 10),
)
# Bought with a Demon Lord's Token, mainly to turn it into Transcendence
# Crystals (designer): breaks down like the chest items of its Level.
TOKEN_RING = "Demon Lord's Ring(Replica)"


def _chest_item_crystals(item):
    from .base_items import BASE_ITEMS, DUNGEON_REWARD_CHEST_POOL
    if item.name in DUNGEON_REWARD_CHEST_POOL or item.name == TOKEN_RING:
        level = next(b.level for b in BASE_ITEMS if b.name == item.name)
        for highest, kind, amount in CHEST_ITEM_BREAK_DOWN:
            if level <= highest:
                return {kind: amount}
    return None


def break_down_crystals(item):
    """{crystal kind: amount} for an item. A Bundle has to be opened first."""
    if isinstance(item, Bundle):
        raise ValueError("Open the Bundle first.")
    special = _chest_item_crystals(item)
    if special is None:
        return {"enhancement_crystals": _worth(item, BREAK_DOWN_CRYSTALS,
                                               BREAK_DOWN_CRYSTALS_PER_ENHANCEMENT)}
    if item.enhancement:          # still gives its bit per level (assumed)
        special["enhancement_crystals"] = item.enhancement * BREAK_DOWN_CRYSTALS_PER_ENHANCEMENT
    return special


# --- Inventory ------------------------------------------------------------------
# The party shares one fixed inventory. Every item and every Bundle takes a
# whole slot; crystals stack per slot. Gold takes no slot: just a number,
# no limit.
INVENTORY_SLOTS = 60
# How many crystals fit in one slot (designer, 2026-12-26). It sets how much a
# party can hoard.
# Potions (EXPERIMENTAL, designer 2026-12-26: to see how strong consumables
# are) stack like them (assumed). They have no price.
POTION_NAMES = {"hp_potions": "HP Potions", "mp_potions": "MP Potions"}
POTION_KINDS = tuple(POTION_NAMES)
POTION_PERCENT = 10          # of max HP / MP
STACK_KINDS = CRYSTAL_KINDS + POTION_KINDS
CRYSTAL_STACK_SIZE = dict((kind, 50) for kind in STACK_KINDS)


class InventoryFull(Exception):
    pass


class LootFilter(object):
    """What the party leaves on the floor instead of picking up, e.g. a
    mid-late game party ignoring Normal Bundles, and what it swaps out when
    the inventory is full (the player's choice, designer 2026-12-26):
    swap_lower_rarity / swap_lower_level: a new Bundle takes the place of the
    worst Bundle of a lower rarity / level. Both off: it's left behind.

    Crystals (designer, 2026-12-26): crystal_limits {kind: the most to
    carry}, the rest is left behind (no entry: no limit); crystal_list with
    crystal_list_mode "black" (never pick these up) or "white" (only these)."""

    def __init__(self, ignore_bundle_rarities=(), swap_lower_rarity=False,
                 swap_lower_level=False, crystal_limits=None, crystal_list=(),
                 crystal_list_mode="black"):
        if crystal_list_mode not in ("black", "white"):
            raise ValueError("The crystal list is black or white.")
        for kind in list(crystal_limits or {}) + list(crystal_list):   # potions too
            if kind not in STACK_KINDS:
                raise ValueError("Unknown crystal: %r" % (kind,))
        if any(n < 0 for n in (crystal_limits or {}).values()):
            raise ValueError("A crystal limit can't be negative.")
        self.crystal_limits = dict(crystal_limits or {})
        self.crystal_list = set(crystal_list)
        self.crystal_list_mode = crystal_list_mode
        for r in ignore_bundle_rarities:
            if r not in BUNDLE_RARITIES:
                raise ValueError("Unknown Bundle rarity: %r" % (r,))
        self.ignore_bundle_rarities = set(ignore_bundle_rarities)
        self.swap_lower_rarity = swap_lower_rarity
        self.swap_lower_level = swap_lower_level

    def ignores(self, thing):
        return isinstance(thing, Bundle) and thing.rarity in self.ignore_bundle_rarities

    def wants_crystals(self, kind, amount, carried):
        """How many of `amount` dropped crystals to pick up, with `carried` of
        that kind in the inventory already."""
        if (kind in self.crystal_list) == (self.crystal_list_mode == "black"):
            return 0
        if kind not in self.crystal_limits:
            return amount
        return max(0, min(amount, self.crystal_limits[kind] - carried))

    def swap_out(self, new, bundles):
        """The Bundle to drop so `new` fits, or None. Only Bundles are ever
        swapped. A lower level alone never costs a better rarity (assumed)."""
        if not isinstance(new, Bundle):
            return None
        rank = BUNDLE_RARITIES.index
        worse = [b for b in bundles
                 if (self.swap_lower_rarity and rank(b.rarity) < rank(new.rarity))
                 or (self.swap_lower_level and b.level < new.level
                     and rank(b.rarity) <= rank(new.rarity))]
        if not worse:
            return None
        if self.swap_lower_rarity:
            return min(worse, key=lambda b: (rank(b.rarity), b.level))
        return min(worse, key=lambda b: (b.level, rank(b.rarity)))


class CrystalStack(object):
    """Crystals or potions of one kind, in one slot."""

    def __init__(self, kind, amount):
        if kind not in STACK_KINDS:
            raise ValueError("Unknown crystal: %r" % (kind,))
        self.kind = kind
        self.amount = amount

    def __repr__(self):
        return "<%s x%d>" % (self.kind, self.amount)


def check_unlocked(thing):
    if getattr(thing, "locked", False):
        raise ValueError("{} is locked.".format(thing.name))


class Inventory(object):
    """The party's inventory. Pays for enhancement and reforging like a
    Purse (gold + crystals), so it can be passed wherever a Purse is."""

    def __init__(self, gold=0, size=INVENTORY_SLOTS):
        self.gold = gold
        self.size = size
        self.slots = []          # items, Bundles and CrystalStacks

    # Slots
    @property
    def free_slots(self):
        return self.size - len(self.slots)

    def add(self, thing):
        """An item or a Bundle: one whole slot."""
        if isinstance(thing, CrystalStack):
            raise ValueError("Add crystals with add_crystals.")
        if self.free_slots <= 0:
            raise InventoryFull("The inventory is full (%d slots)." % self.size)
        self.slots.append(thing)

    def pick_up(self, thing, loot_filter=None):
        """A drop: True if it went in. Filtered or no room: False (left
        behind). Full: the filter may swap out a worse Bundle."""
        return self.pick_up_or_swap(thing, loot_filter)[0]

    def pick_up_or_swap(self, thing, loot_filter=None):
        """(did it go in, the Bundle swapped out for it or None)"""
        if loot_filter is not None and loot_filter.ignores(thing):
            return False, None
        out = None
        if self.free_slots <= 0:
            if loot_filter is not None:
                out = loot_filter.swap_out(thing, self.bundles())
            if out is None:
                return False, None
            self.remove(out)
        self.add(thing)
        return True, out

    def remove(self, thing):
        """Sold, traded, opened, equipped... any way out."""
        self.slots.remove(thing)

    def sell(self, thing):
        """Sell an item or Bundle (only outside a dungeon: the caller checks).
        Returns the gold."""
        check_unlocked(thing)
        gold = sell_price(thing)
        self.remove(thing)
        self.gold += gold
        return gold

    def break_down(self, item):
        """Turn an item into crystals (only outside a dungeon). Returns
        {kind: amount}. Refused if they don't all fit."""
        check_unlocked(item)
        crystals = break_down_crystals(item)
        if item not in self.slots:
            raise ValueError("That item isn't in the inventory.")
        if not self.fits_crystals(crystals, 1):          # + the item's own slot
            raise InventoryFull("No room for the crystals.")
        self.remove(item)
        for kind, n in crystals.items():
            self.add_crystals(kind, n)
        return crystals

    def bundles(self):
        return [t for t in self.slots if isinstance(t, Bundle)]

    # Crystals
    def _stacks(self, kind):
        return [t for t in self.slots if isinstance(t, CrystalStack) and t.kind == kind]

    def crystals(self, kind):
        return sum(s.amount for s in self._stacks(kind))

    def fits_crystals(self, crystals, extra_slots=0):
        """Would all of {kind: amount} fit?"""
        slots = 0
        for kind, n in crystals.items():
            cap = CRYSTAL_STACK_SIZE[kind]
            over = n - sum(cap - stack.amount for stack in self._stacks(kind))
            slots += max(0, -(-over // cap))
        return slots <= self.free_slots + extra_slots

    def add_crystals(self, kind, amount):
        """Fills existing stacks, then new slots. Returns how many didn't fit
        (left behind)."""
        cap = CRYSTAL_STACK_SIZE[kind]
        for stack in self._stacks(kind):
            put = min(amount, cap - stack.amount)
            stack.amount += put
            amount -= put
        while amount > 0 and self.free_slots > 0:
            put = min(amount, cap)
            self.slots.append(CrystalStack(kind, put))
            amount -= put
        return amount

    def remove_crystals(self, kind, amount):
        if self.crystals(kind) < amount:
            raise ValueError("Not enough %s." % kind)
        for stack in reversed(self._stacks(kind)):    # the last stacks first
            take = min(amount, stack.amount)
            stack.amount -= take
            amount -= take
            if stack.amount == 0:
                self.slots.remove(stack)
            if amount == 0:
                break

    # Paying (same as Purse)
    def can_pay(self, gold=0, **crystals):
        return can_pay(self, gold, crystals)

    def pay(self, gold=0, **crystals):
        check_payment(self, gold, crystals)
        self.gold -= gold
        for kind, n in crystals.items():
            if n:
                self.remove_crystals(kind, n)


for _kind in STACK_KINDS:         # inventory.upgrade_crystals... like a Purse
    setattr(Inventory, _kind, property(lambda self, kind=_kind: self.crystals(kind)))
