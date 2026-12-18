"""Loot: equipment drops come as Bundles (economy, 2026-12-18).

A Bundle only has a rarity and an item level until it's opened. Opening
(outside a dungeon) decides what's inside; the item gets exactly the
Bundle's rarity and item level. Unopened Bundles can be sold or traded and
stay in the inventory until removed. Non-equipment loot (gold, crystals...)
comes directly, no Bundle. Unique items also come directly (named items with
fixed mods), never in a Bundle.
"""

import random

from .dungeon import drop_rarity_weights
from .enhancement import item_level_for

BUNDLE_RARITIES = ("normal", "rare", "epic", "legendary")

# Every slot has the same chance for now (designer: accessories may become
# slightly rarer later). Ring counts once: it's one item kind for two slots.
ARMOR_KINDS = ("helmet", "body_armor", "gloves", "boots", "pants")
ACCESSORY_BUNDLE_KINDS = ("belt", "ring", "amulet")
ITEM_KINDS = ("weapon", "subweapon") + ARMOR_KINDS + ACCESSORY_BUNDLE_KINDS

# Special Bundles only roll one group of kinds ("Armor Bundle"...).
# None = a plain Bundle (any kind).
BUNDLE_CATEGORIES = {
    None: ITEM_KINDS,
    "armor": ARMOR_KINDS,
    "accessory": ACCESSORY_BUNDLE_KINDS,
}

# How much each kind weighs when a Bundle is opened (all equal for now).
KIND_WEIGHTS = dict((kind, 1) for kind in ITEM_KINDS)


class Bundle(object):
    def __init__(self, rarity, item_level, category=None):
        if rarity not in BUNDLE_RARITIES:
            raise ValueError("Bundles are Normal, Rare, Epic or Legendary.")
        if category not in BUNDLE_CATEGORIES:
            raise ValueError("Unknown Bundle category: %r" % (category,))
        if item_level < 1:
            raise ValueError("Item level starts at 1.")
        self.rarity = rarity
        self.item_level = item_level
        self.category = category

    @property
    def name(self):
        words = [self.rarity.capitalize()]
        if self.category:
            words.append(self.category.capitalize())
        words.append("Bundle")
        return " ".join(words)

    def kinds(self):
        return BUNDLE_CATEGORIES[self.category]

    def roll_kind(self, rng=random):
        """Which item kind is inside (decided when it's opened)."""
        kinds = self.kinds()
        weights = [KIND_WEIGHTS[k] for k in kinds]
        roll = rng.uniform(0, sum(weights))
        for kind, w in zip(kinds, weights):
            roll -= w
            if roll < 0:
                return kind
        return kinds[-1]

    def to_dict(self):
        return {"rarity": self.rarity, "item_level": self.item_level,
                "category": self.category}

    @classmethod
    def from_dict(cls, d):
        return cls(d["rarity"], d["item_level"], d.get("category"))

    def __repr__(self):
        return "<%s, item level %d>" % (self.name, self.item_level)


def roll_rarity(weights, rng=random):
    rarities = [r for r in BUNDLE_RARITIES if weights.get(r, 0) > 0]
    roll = rng.uniform(0, sum(weights[r] for r in rarities))
    for r in rarities:
        roll -= weights[r]
        if roll < 0:
            return r
    return rarities[-1]


def roll_bundle(floor, difficulty, lucky_roll=0, category=None, rng=random):
    """An equipment drop: only its rarity (floor table + Lucky Roll) and item
    level (floor, difficulty) are rolled."""
    rarity = roll_rarity(drop_rarity_weights(floor, lucky_roll), rng)
    return Bundle(rarity, item_level_for(floor, difficulty), category)
