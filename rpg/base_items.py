"""Base items (economy, 2026-12-18): what a Bundle can open into.

A base item fixes an item's name, slot, Inherent range, Implicit and
requirements. The numbers come from the item level, rarity and the
dungeon's difficulty:

- **Inherent** has a range. It's rolled **once per item level** and added
  up (item level 3 = three rolls of the level-1 range), then boosted by
  rarity: Rare +5%, Epic +10%, Legendary +20% (rounded down).
- **Implicit** has a range **per dungeon difficulty** (like mods by item
  level, but by difficulty). Rolled once when the item is made.
- **Requirements** are fixed inside a dungeon difficulty; they go up when
  the difficulty does.
- **Minimum item level:** some bases only drop from that item level up
  (default 1).

Every item made from a base is +0.
"""

import random

from .equipment import Equipment, Subweapon, Weapon

def _closest(by_difficulty, difficulty):
    """The highest difficulty given at or under this one (else the lowest):
    a difficulty with no numbers of its own uses the last ones."""
    under = [d for d in by_difficulty if d <= difficulty]
    return max(under) if under else min(by_difficulty)


# DRAFT: Inherent boost by rarity, %.
RARITY_INHERENT_PERCENT = {"normal": 0, "rare": 5, "epic": 10, "legendary": 20}


class BaseItem(object):
    def __init__(self, name, slot, inherent=None, implicit=None, requirements=None,
                 min_level=1, extra=None):
        """slot: an item kind ("body_armor", "ring"...), "weapon:<type>" or
        "subweapon:<type>".
        inherent: {stat: (low, high)} at item level 1 (weapons, daggers,
        quivers: {"attack": (low, high)}).
        implicit: (key, {difficulty: (low, high)}) or None.
        requirements: {difficulty: {"STR": 20, ...}}.
        extra: fixed fields for the item (cleave, innate_spell, element,
        damage_type, mark_type...)."""
        if min_level < 1:
            raise ValueError("Item level starts at 1.")
        for stat, (low, high) in (inherent or {}).items():
            if low > high:
                raise ValueError("{}: {} range is backwards.".format(name, stat))
        self.name = name
        self.slot = slot
        self.inherent = dict(inherent or {})
        self.implicit = implicit
        self.requirements = dict(requirements or {})
        self.min_level = min_level
        self.extra = dict(extra or {})

    @property
    def kind(self):
        """The Bundle slot: "weapon", "subweapon", "helmet"..."""
        return self.slot.split(":")[0]

    def can_drop(self, item_level):
        return item_level >= self.min_level

    def roll_inherent(self, item_level, rarity, rng=random):
        pct = RARITY_INHERENT_PERCENT[rarity]
        out = {}
        for stat, (low, high) in self.inherent.items():
            total = sum(rng.randint(low, high) for _ in range(item_level))
            out[stat] = total * (100 + pct) // 100
        return out

    def roll_implicit(self, difficulty, rng=random):
        if self.implicit is None:
            return {}
        key, ranges = self.implicit
        low, high = ranges[_closest(ranges, difficulty)]
        return {key: rng.randint(low, high)}

    def requirements_for(self, difficulty):
        if not self.requirements:
            return {}
        return dict(self.requirements[_closest(self.requirements, difficulty)])

    def create(self, item_level, rarity, difficulty=1, rng=random):
        """A +0 item of this base."""
        if not self.can_drop(item_level):
            raise ValueError("{} drops from item level {}.".format(self.name, self.min_level))
        inherent = self.roll_inherent(item_level, rarity, rng)
        implicits = self.roll_implicit(difficulty, rng)
        reqs = self.requirements_for(difficulty)
        common = dict(requirements=reqs, rarity=rarity, item_level=item_level,
                      implicits=implicits)
        kind, _, sub = self.slot.partition(":")
        if kind == "weapon":
            return Weapon(self.name, sub, attack=inherent.pop("attack", 0),
                          **dict(common, **self.extra))
        if kind == "subweapon":
            fields = dict(common, **self.extra)
            if sub == "dagger":
                fields["attack"] = inherent.pop("attack", 0)
            elif sub == "quiver":
                fields["bow_attack"] = inherent.pop("attack", 0)
            elif sub == "orb":
                fields["stat_bonuses"] = inherent
            return Subweapon(self.name, sub, **fields)
        return Equipment(self.name, kind, inherent=inherent, **dict(common, **self.extra))


    def card(self, difficulty=1):
        """The base item as the designer writes it (ranges)."""
        lines = [self.name]
        for stat, (low, high) in self.inherent.items():
            lines.append("{}-{} {}  <- Inherent".format(low, high, _short(stat, self.slot)))
        if self.implicit:
            key, ranges = self.implicit
            low, high = ranges[_closest(ranges, difficulty)]
            lines.append("{}-{} {}  <- Implicit".format(low, high, _short(key, self.slot)))
        reqs = self.requirements_for(difficulty)
        lines.append("Requires: {}, Level: {}".format(
            ", ".join("{} {}".format(v, k) for k, v in reqs.items()) or "nothing",
            self.min_level))
        return "\n".join(lines)


SHORT_NAMES = {"physical_defense": "PDEF", "magical_defense": "MDEF",
               "physical_damage": "PATK", "magical_damage": "MATK", "evasion": "EVA",
               "movement": "Movement", "hp": "HP", "mp": "MP", "crit_rate": "CRIT",
               "crit_damage": "CRIT DMG", "extra_attack": "Extra Attack",
               "exp": "% EXP", "gold": "% Gold", "loot": "% Loot",
               "hp_percent": "% HP", "mp_percent": "% MP", "damage_percent": "% Damage"}


def _short(stat, slot=""):
    if stat == "attack":
        return "ATK"
    return SHORT_NAMES.get(stat, stat)


def item_card(item):
    """An item as the designer writes it: name, Inherent, Implicit,
    requirements, rarity, mod slots."""
    lines = [item.display_name]
    if hasattr(item, "inherent_stat"):                     # main weapons
        lines.append("{} {}  <- Inherent".format(item.attack, _short(item.inherent_stat)))
    elif getattr(item, "subweapon_type", None) in ("dagger", "quiver"):
        atk = item.attack if item.subweapon_type == "dagger" else item.bow_attack
        lines.append("{} ATK{}  <- Inherent".format(
            atk, " to Bow" if item.subweapon_type == "quiver" else ""))
    else:
        inherent = item.total_inherent()
        if getattr(item, "subweapon_type", None) == "orb":
            inherent = item.total_stat_bonuses()
        for stat, n in inherent.items():
            lines.append("{} {}  <- Inherent".format(n, _short(stat)))
    for key, n in item.total_implicits().items():
        lines.append("{} {}  <- Implicit".format(n, _short(key)))
    reqs = ", ".join("{} {}".format(v, k) for k, v in item.requirements.items())
    lines.append("Requires: {}".format(reqs or "nothing"))
    lines.append("Rarity: {}".format(item.rarity.capitalize()))
    lines.append("Mods:")
    for m in item.mods:
        lines.append("  {}".format("Empty" if m is None else repr(m)))
    return "\n".join(lines)


# The designer's base items (goal about 80 for playtest 1). Difficulty 1.
BASE_ITEMS = [
    # --- Body armor -------------------------------------------------------
    # The baseline body armor.
    BaseItem("Iron Plate", "body_armor",
             inherent={"physical_defense": (15, 25)},
             implicit=("physical_defense", {1: (4, 6)}),
             requirements={1: {"STR": 25}}),
]


def bases_for(kind, item_level, bases=None):
    """Base items of this Bundle slot that can drop at this item level."""
    return [b for b in (BASE_ITEMS if bases is None else bases)
            if b.kind == kind and b.can_drop(item_level)]


def pick_base(kind, item_level, rng=random, bases=None):
    """Even odds among the bases that can drop (DRAFT)."""
    options = bases_for(kind, item_level, bases)
    if not options:
        raise ValueError("No {} base item at item level {}.".format(kind, item_level))
    return rng.choice(options)
