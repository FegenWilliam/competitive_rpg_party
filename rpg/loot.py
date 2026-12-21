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
from .enhancement import item_level_for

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
    def __init__(self, rarity, item_level, category=None, difficulty=1, level=1):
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

    @property
    def name(self):
        words = [self.rarity.capitalize()]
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

    def open(self, rng=random, bases=None):
        """What's inside: a slot, then a base item for it, made at exactly
        this Bundle's rarity and item level (+0). Only outside a dungeon
        (the caller checks)."""
        from .base_items import bases_for, nearest_bases, pick_base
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
        return {"rarity": self.rarity, "item_level": self.item_level,
                "category": self.category, "difficulty": self.difficulty,
                "level": self.level}

    @classmethod
    def from_dict(cls, d):
        return cls(d["rarity"], d["item_level"], d.get("category"), d.get("difficulty", 1),
                   d.get("level", 1))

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


def roll_bundle(floor, difficulty, lucky_roll=0, category=None, rng=random):
    """An equipment drop: only its rarity (floor table + Lucky Roll), item
    level (floor, difficulty) and level (the floor's Area Level)."""
    rarity = roll_rarity(drop_rarity_weights(floor, lucky_roll), rng)
    return Bundle(rarity, item_level_for(floor, difficulty), category, difficulty,
                  area_level(floor))


# --- Inventory ------------------------------------------------------------------
# The party shares one fixed inventory. Every item and every Bundle takes a
# whole slot; crystals stack per slot. Gold takes no slot: just a number,
# no limit.
INVENTORY_SLOTS = 60
CRYSTAL_KINDS = ("enhancement_crystals", "reforging_crystals")
# DRAFT: how many crystals fit in one slot. Important: it sets how much a
# party can hoard.
CRYSTAL_STACK_SIZE = {"enhancement_crystals": 99, "reforging_crystals": 99}


class InventoryFull(Exception):
    pass


class LootFilter(object):
    """What the party leaves on the floor instead of picking up, e.g. a
    mid-late game party ignoring Normal Bundles. Only Bundle rarities so
    far; more rules can come later."""

    def __init__(self, ignore_bundle_rarities=()):
        for r in ignore_bundle_rarities:
            if r not in BUNDLE_RARITIES:
                raise ValueError("Unknown Bundle rarity: %r" % (r,))
        self.ignore_bundle_rarities = set(ignore_bundle_rarities)

    def ignores(self, thing):
        return isinstance(thing, Bundle) and thing.rarity in self.ignore_bundle_rarities


class CrystalStack(object):
    def __init__(self, kind, amount):
        if kind not in CRYSTAL_KINDS:
            raise ValueError("Unknown crystal: %r" % (kind,))
        self.kind = kind
        self.amount = amount

    def __repr__(self):
        return "<%s x%d>" % (self.kind, self.amount)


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
        behind)."""
        if loot_filter is not None and loot_filter.ignores(thing):
            return False
        if self.free_slots <= 0:
            return False
        self.add(thing)
        return True

    def remove(self, thing):
        """Sold, traded, opened, equipped... any way out."""
        self.slots.remove(thing)

    def bundles(self):
        return [t for t in self.slots if isinstance(t, Bundle)]

    # Crystals
    def _stacks(self, kind):
        return [t for t in self.slots if isinstance(t, CrystalStack) and t.kind == kind]

    def crystals(self, kind):
        return sum(s.amount for s in self._stacks(kind))

    @property
    def enhancement_crystals(self):
        return self.crystals("enhancement_crystals")

    @property
    def reforging_crystals(self):
        return self.crystals("reforging_crystals")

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
    def can_pay(self, gold=0, enhancement_crystals=0, reforging_crystals=0):
        return (self.gold >= gold and self.enhancement_crystals >= enhancement_crystals
                and self.reforging_crystals >= reforging_crystals)

    def pay(self, gold=0, enhancement_crystals=0, reforging_crystals=0):
        if not self.can_pay(gold, enhancement_crystals, reforging_crystals):
            raise ValueError("Not enough to pay: {} gold, {} Enhancement Crystals, "
                             "{} Reforging Crystals.".format(
                                 gold, enhancement_crystals, reforging_crystals))
        self.gold -= gold
        if enhancement_crystals:
            self.remove_crystals("enhancement_crystals", enhancement_crystals)
        if reforging_crystals:
            self.remove_crystals("reforging_crystals", reforging_crystals)
