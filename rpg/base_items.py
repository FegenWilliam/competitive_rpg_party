"""Base items (economy, 2026-12-18): what a Bundle can open into.

A base item fixes an item's name, slot, Inherent range, Implicit and
requirements. The numbers come from the item level, rarity and the
dungeon's difficulty:

- **Inherent** has a range. Rolled once, then **each item level above 1
  adds 20% of another roll** (keeps numbers sane: Greatsword 60-70 at item
  level 5 = 60-70 + 4 x 12-14 = 108-126), then boosted by rarity: Rare
  +5%, Epic +10%, Legendary +20% (rounded down).
- **Implicit** has a range **per dungeon difficulty** (like mods by item
  level, but by difficulty). Rolled once when the item is made.
- **Requirements** are fixed inside a dungeon difficulty; they go up when
  the difficulty does.
- **Level:** the character level needed to use the item ("Requires: 150
  STR, Level 30"; default 1).

Every item made from a base is +0.
"""

import copy
import random

from .equipment import Equipment, Subweapon, Weapon
from .constants import ATTRIBUTES

def _closest(by_difficulty, difficulty):
    """The highest difficulty given at or under this one (else the lowest):
    a difficulty with no numbers of its own uses the last ones."""
    under = [d for d in by_difficulty if d <= difficulty]
    return max(under) if under else min(by_difficulty)


# Boots: every boot's Movement is fixed by item level (balance): 1 at item
# level 1-4, 2 at 5-9, 3 at 10-14, ... (+1 every 5 item levels).
BOOTS_MOVEMENT_STEP = 5


def boots_movement(item_level):
    return 1 + item_level // BOOTS_MOVEMENT_STEP


def _rolls(entry):
    """An implicit's ranges at one difficulty: one (low, high), or a list of
    them rolled separately and added together."""
    return entry if isinstance(entry, list) else [entry]


# "Element: Random": the item rolls one of the 4 base elements when it's made.
RANDOM_ELEMENT = "random"
# "PATK/MATK" (Sama's Bow): the bow deals both, its ATK goes to PATK and MATK.
BOTH_DAMAGE_TYPES = "both"
ALL_ELEMENTS = "all"           # Rainbow Staff: every element (skills.ALL_ELEMENTS)

# Each item level above 1 adds this % of another inherent roll.
INHERENT_PERCENT_PER_LEVEL = 20

# Legendary Aggression / Turtle marks: +1 max stack (no other rarity growth).
LEGENDARY_MARK_STACKS = 1
# Legendary Nimble marks: +1 Movement instead (2026-12-20).
LEGENDARY_NIMBLE_MOVEMENT = 1

# DRAFT: Inherent boost by rarity, %.
RARITY_INHERENT_PERCENT = {"normal": 0, "rare": 5, "epic": 10, "legendary": 20}


class BaseItem(object):
    def __init__(self, name, slot, inherent=None, implicit=None, requirements=None,
                 level=1, extra=None, in_bundles=True, bundle_level=None):
        """slot: an item kind ("body_armor", "ring"...), "weapon:<type>" or
        "subweapon:<type>".
        inherent: {stat: (low, high)} at item level 1 (weapons, daggers,
        quivers: {"attack": (low, high)}).
        implicit: one line: {key: {difficulty: (low, high)}} (an upside and a
        downside count as one line), or None.
        requirements: {difficulty: {"STR": 20, ...}}.
        level: character level needed to use it.
        bundle_level: the Level Bundles treat it as (default: level). A
        playtest-1 stand-in so high-Level items can drop; equipping still
        needs the real level.
        in_bundles: False = never from a Bundle (comes some other way: a
        token shop, one specific floor...).
        extra: fixed fields for the item (innate_spell, element,
        damage_type, mark_type...)."""
        if level < 1:
            raise ValueError("Level requirements start at 1.")
        self.in_bundles = in_bundles
        if slot == "boots" and inherent:
            raise ValueError("Boots' Movement is fixed by item level: give no inherent.")
        for stat, (low, high) in (inherent or {}).items():
            if low > high:
                raise ValueError("{}: {} range is backwards.".format(name, stat))
        self.name = name
        self.slot = slot
        self.inherent = dict(inherent or {})
        self.implicit = implicit
        self.requirements = dict(requirements or {})
        self.level = level
        self.bundle_level = level if bundle_level is None else bundle_level
        self.extra = dict(extra or {})
        if slot == "weapon:staff":        # 2026-12-21: Random / All element = no innate;
            random_element = self.extra.get("element") in (RANDOM_ELEMENT, ALL_ELEMENTS)
            if random_element and self.extra.get("innate_spell"):
                raise ValueError("{}: a Random-element staff has no innate spell.".format(name))
            if not random_element and not self.extra.get("innate_spell"):
                raise ValueError("{}: a staff with its own element has an innate spell."
                                 .format(name))

    @property
    def kind(self):
        """The Bundle slot: "weapon", "subweapon", "helmet"..."""
        return self.slot.split(":")[0]

    def can_drop(self, item_level):
        return True        # every base drops at any item level (for now)

    def roll_inherent(self, item_level, rarity, rng=random):
        if self.slot == "boots":           # fixed, not rolled; rarity doesn't change it
            return {"movement": boots_movement(item_level)}
        if self.slot == "subweapon:mark":  # marks grow their own way (2026-12-20)
            out = dict((stat, rng.randint(low, high))
                       for stat, (low, high) in self.inherent.items())
            if rarity == "legendary" and "stacks" in out:
                out["stacks"] += LEGENDARY_MARK_STACKS
            elif rarity == "legendary" and "movement" in out:   # Nimble
                out["movement"] += LEGENDARY_NIMBLE_MOVEMENT
            return out
        pct = RARITY_INHERENT_PERCENT[rarity]
        out = {}
        for stat, (low, high) in self.inherent.items():
            first = rng.randint(low, high)
            if high < 0:                   # a penalty stays fixed: no level or rarity growth
                out[stat] = first
                continue
            extra = sum(rng.randint(low, high) for _ in range(item_level - 1))
            total = first + extra * INHERENT_PERCENT_PER_LEVEL // 100
            out[stat] = total * (100 + pct) // 100
        return out

    def roll_implicit(self, difficulty, rng=random):
        if self.implicit is None:
            return {}
        out = {}
        for key, ranges in self.implicit.items():
            # A list of ranges = split rolls added together (Sama's Gloves).
            for low, high in _rolls(ranges[_closest(ranges, difficulty)]):
                out[key] = out.get(key, 0) + rng.randint(low, high)
        return out

    def implicit_can_change(self, difficulty):
        """Does rolling the implicit again ever change it?"""
        rolls = [roll for ranges in (self.implicit or {}).values()
                 for roll in _rolls(ranges[_closest(ranges, difficulty)])]
        return any(low < high for low, high in rolls)

    def requirements_for(self, difficulty):
        if not self.requirements:
            return {}
        return dict(self.requirements[_closest(self.requirements, difficulty)])

    def create(self, item_level, rarity, difficulty=1, rng=random):
        """A +0 item of this base."""
        inherent = self.roll_inherent(item_level, rarity, rng)
        implicits = self.roll_implicit(difficulty, rng)
        reqs = self.requirements_for(difficulty)
        common = dict(requirements=reqs, rarity=rarity, item_level=item_level,
                      implicits=implicits)
        extra = self.extra
        if extra.get("element") == RANDOM_ELEMENT:     # rolled when the item is made
            from .elements import BASE_ELEMENTS
            self.extra = dict(extra, element=rng.choice(BASE_ELEMENTS))
        try:
            item = self._make(inherent, common)
        finally:
            self.extra = extra
        item.level_requirement = self.level
        item.difficulty = difficulty       # its implicit's range (Altering Crystal)
        if self.slot not in ("boots", "belt", "subweapon:mark"):
            item.inherent_ranges = dict(self.inherent)   # buff steps re-roll these
        return item

    def _make(self, inherent, common):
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
            elif sub == "mark":            # "5 Stacks, +1 PATK, +1 PDEF"
                if "stacks" in inherent:
                    fields["mark_cap"] = inherent.pop("stacks")
                fields["mark_bonus"] = inherent
            return Subweapon(self.name, sub, **fields)
        return Equipment(self.name, kind, inherent=inherent, **dict(common, **self.extra))


    def _stat_name(self, stat):
        if stat != "attack":
            return _short(stat)
        kind, _, sub = self.slot.partition(":")
        if kind == "subweapon":
            return "ATK to Bow" if sub == "quiver" else "PATK"   # daggers: PATK
        if self.extra.get("damage_type") == BOTH_DAMAGE_TYPES:
            return "PATK/MATK"
        magical = self.extra.get("damage_type") == "magical" or sub == "staff"
        return "MATK" if magical else "PATK"

    def card(self, difficulty=1):
        """The base item as the designer writes it (ranges)."""
        lines = [self.name]
        inherent = self.inherent
        if self.slot == "boots":
            lines.append("Movement (by item level)")
        pdef, mdef = inherent.get("physical_defense"), inherent.get("magical_defense")
        if pdef is not None and pdef == mdef and self.slot != "subweapon:mark":
            # hybrid, one range: PDEF/MDEF
            lines.append(_join(_range(*pdef), "PDEF/MDEF"))
            inherent = {}
        if self.slot == "subweapon:mark":      # stacks and effect per stack: one line
            lines.append(", ".join(
                _join(lo if (s == "stacks" and lo == hi) else _range(lo, hi), _mark_name(s))
                for s, (lo, hi) in inherent.items()))
            inherent = {}
        if self.slot == "belt" and len(inherent) > 1:     # a belt's first line: one line
            ranges = set(inherent.values())
            if len(ranges) == 1:                         # same range: "10-15 INT/DEX"
                lines.append(_join(_range(*ranges.pop()),
                                   "/".join(self._stat_name(s) for s in inherent)))
            else:
                lines.append(", ".join(_join(_range(lo, hi), self._stat_name(s))
                                       for s, (lo, hi) in inherent.items()))
            inherent = {}
        for stat, (low, high) in inherent.items():
            lines.append(_join(_range(low, high), self._stat_name(stat)))
        if self.implicit:
            parts = []
            shown = set()
            for key, ranges in self.implicit.items():
                if key in shown:
                    continue
                twin = _TWINS.get(key)
                same = [k for k in self.implicit if k in ATTRIBUTES and k != key
                        and self.implicit[k] == ranges] if key in ATTRIBUTES else []
                if same:                   # same-range attributes: "14-20 VIT/AGI"
                    shown.update(same)     # (each still rolls on its own)
                    name = "/".join(_short(k) for k in [key] + same)
                elif twin in self.implicit and ranges == self.implicit[twin]:
                    if key.startswith("magical"):
                        continue           # shown once, with its PDEF twin
                    name = _short(key).replace("PDEF", "PDEF/MDEF")
                else:
                    name = _short(key)
                for low, high in _rolls(ranges[_closest(ranges, difficulty)]):
                    if key in NEGATED_IMPLICITS:
                        low, high = -high, -low
                    parts.append(name if key in FLAG_IMPLICITS
                                 else _join(_range(low, high), name))
            lines.append(", ".join(parts))
        lines.extend(_extra_lines(self.extra))
        reqs = self.requirements_for(difficulty)
        lines.append("Requires: {}Level: {}".format(
            "".join("{} {}, ".format(v, k) for k, v in reqs.items()), self.level))
        return "\n".join(lines)


def _join(number, name):
    """15-25 PDEF; +10% STR (a % name sticks to the number)."""
    return "{}{}{}".format(number, "" if str(name).startswith("%") else " ", name)


def _range(low, high):
    """As the designer writes it: 15-25, a downside -3-5 (= -3 to -5), a
    fixed number +1."""
    if low == high:
        return "{:+}".format(low)
    if high < 0:
        return "-{}-{}".format(-high, -low)
    return "{}-{}".format(low, high)


def _extra_lines(extra):
    lines = []
    if extra.get("element"):
        lines.append("Element: {}".format(extra["element"].capitalize()))
    if extra.get("innate_spell"):
        lines.append("Innate Spell: {}".format(extra["innate_spell"]))
    return lines


SHORT_NAMES = {"physical_defense": "PDEF", "magical_defense": "MDEF",
               "physical_damage": "PATK", "magical_damage": "MATK", "evasion": "% EVA",
               "movement": "Movement", "hp": "HP", "mp": "MP", "crit_rate": "% CRIT",
               "crit_damage": "% CRIT DMG", "extra_attack": "Extra Attack",
               "exp": "% Character EXP", "gold": "% Gold Gain", "loot": "% Loot",
               "hp_percent": "% HP", "mp_percent": "% MP", "damage_percent": "% Damage",
               "physical_defense_percent": "% PDEF (Global)",
               "magical_defense_percent": "% MDEF (Global)",
               "physical_damage_percent": "% PATK", "magical_damage_percent": "% MATK",
               "item_physical_defense_percent": "% PDEF",
               "item_magical_defense_percent": "% MDEF",
               "thorns": "Thorns", "evasion_cap": "% MAX EVA",
               "hp_regen": "HP Regen", "mp_regen": "MP Regen",
               "healing_percent": "% Healing", "healing_efficiency": "Healing Efficiency",
               "mp_cost_reduction": "MP Cost", "mp_cost_percent": "% MP Cost",
               "physical_defense_ignore": "% Ignore PDEF",
               "magical_defense_ignore": "% Ignore MDEF",
               "all_attributes": "ALL Attributes", "immortality": "Immortality",
               "bloodthirst": "Bloodthirst", "unmovable": "Unmovable",
               "magical_suppression": "Magical Suppression",
               "physical_suppression": "Physical Suppression",
               "all_equipping": "All-Equipping", "over_limit": "Over-Limit",
               "dual_suppression": "Dual Suppression", "worlds_time": "The World's Time",
               "conduit": "Conduit", "heros_power_fake": "Hero's Power (Fake)",
               "explosive_attacks": "Explosive Attacks", "blood_sacrifice": "Blood Sacrifice",
               "finisher_threshold": "% Finisher Threshold", "conduit_booster": "Conduit-Booster",
               "poison": "Poison",
               "heavy_hitter_bonus": "% Heavy Hitter Bonus",
               "spell_damage_percent": "% Spell Damage",
               "fire_spell_damage_percent": "% Fire Spell Damage",
               "wind_spell_damage_percent": "% Wind Spell Damage",
               "water_spell_damage_percent": "% Water Spell Damage",
               "earth_spell_damage_percent": "% Earth Spell Damage",
               "barrage_cap_bonus": "Barrage Cap",
               "barrage_gain_bonus": "Barrage Gain", "barrage_save_bonus": "Barrage Save",
               "weapon_mastery_exp": "% Weapon Mastery EXP",
               "element_mastery_exp": "% Element Mastery EXP",
               "lords_presence": "Lord's Presence", "vengeance_parry": "Vengeance Parry", "finisher": "Finisher", "shatter": "Shatter",
               "skill_damage_percent": "% Skill Damage", "initiative": "Initiative",
               "cleave": "Cleave", "armor_break": "Armor Break",
               "attacks_per_turn": "Attacks per turn"}
SHORT_NAMES.update(("{}_percent".format(a), "% " + a)
                   for a in ("STR", "INT", "DEX", "VIT", "AGI", "LUK"))


# Implicits shown by name only (Finisher: its % is fixed at 5).
FLAG_IMPLICITS = ("finisher", "lords_presence", "vengeance_parry", "immortality",
                  "bloodthirst", "unmovable", "magical_suppression",
                  "physical_suppression", "all_equipping", "over_limit",
                  "dual_suppression", "worlds_time", "heros_power_fake",
                  "explosive_attacks", "blood_sacrifice", "conduit_booster")
# Implicits stored as a reduction but shown with a minus (-1-2 MP Cost).
NEGATED_IMPLICITS = ("mp_cost_reduction", "mp_cost_percent")
FINISHER_PERCENT = 5


# Same ranges on PDEF and MDEF show as one "PDEF/MDEF" (each still rolls).
_TWINS = {"physical_defense": "magical_defense", "magical_defense": "physical_defense",
          "physical_defense_percent": "magical_defense_percent",
          "magical_defense_percent": "physical_defense_percent",
          "physical_defense_ignore": "magical_defense_ignore",
          "magical_defense_ignore": "physical_defense_ignore"}


def _mark_name(stat):
    return "Stacks" if stat == "stacks" else _short(stat)


def _short(stat):
    return SHORT_NAMES.get(stat, stat)


def item_card(item):
    """An item as the designer writes it: name, Inherent, Implicit,
    requirements, rarity, mod slots."""
    lines = [item.display_name]
    if hasattr(item, "inherent_stat"):                     # main weapons
        stat = item.inherent_stat
        lines.append(_join(item.attack, "PATK/MATK" if stat == "both_damage" else _short(stat)))
    elif getattr(item, "subweapon_type", None) in ("dagger", "quiver"):
        atk = item.attack if item.subweapon_type == "dagger" else item.bow_attack
        lines.append("{} {}".format(
            atk, "ATK to Bow" if item.subweapon_type == "quiver" else "PATK"))
    else:
        inherent = item.total_inherent()
        if getattr(item, "subweapon_type", None) == "orb":
            inherent = item.total_stat_bonuses()
        if getattr(item, "subweapon_type", None) == "mark":
            parts = ["{} Stacks".format(item.mark_cap)] if item.mark_cap else []
            lines.append(", ".join(parts + [_join(n, _short(s))
                                            for s, n in item.mark_bonus.items()]))
            inherent = {}
        for stat, n in inherent.items():
            lines.append(_join(n, _short(stat)))
    if item.implicits:
        lines.append(", ".join(_short(k) if k in FLAG_IMPLICITS
                               else _join(-n if k in NEGATED_IMPLICITS else n, _short(k))
                               for k, n in item.implicits.items()))
    lines.extend(_extra_lines({"element": getattr(item, "element", None),
                               "innate_spell": getattr(item, "innate_spell", None)}))
    reqs = "".join("{} {}, ".format(v, k) for k, v in item.requirements.items())
    lines.append("Requires: {}Level: {}".format(reqs, item.level_requirement))
    lines.append("Rarity: {}".format(item.rarity.capitalize()))
    lines.append("Mods:")
    for m in item.mods:
        lines.append("  {}".format("Empty" if m is None else repr(m)))
    return "\n".join(lines)


# The designer's base items (no limit; probably 200+). Difficulty 1.
BASE_ITEMS = [
    # --- Body armor -------------------------------------------------------
    # The basic armors, one per attribute (STR, DEX, INT), Level 1.
    BaseItem("Iron Plate", "body_armor",
             inherent={"physical_defense": (15, 25)},
             implicit={"physical_defense_percent": {1: (1, 2)}},
             requirements={1: {"STR": 25}}),
    BaseItem("Light Vest", "body_armor",
             inherent={"physical_defense": (5, 8)},
             implicit={"evasion": {1: (5, 10)}},
             requirements={1: {"DEX": 25}}),
    BaseItem("Worn-Out Robe", "body_armor",
             inherent={"magical_defense": (10, 20)},
             implicit={"magical_damage": {1: (10, 15)}},
             requirements={1: {"INT": 25}}),
    # Hybrid armors: PDEF and MDEF, the same range, each rolled on its own.
    BaseItem("Ianium Plate", "body_armor",
             inherent={"physical_defense": (10, 15), "magical_defense": (10, 15)},
             implicit={"LUK": {1: (1, 2)}},
             requirements={1: {"STR": 20, "INT": 20}}),
    BaseItem("Reinforced Ianium Plate", "body_armor",
             inherent={"physical_defense": (18, 27), "magical_defense": (18, 27)},
             implicit={"LUK": {1: (9, 14)}},
             requirements={1: {"STR": 50, "INT": 40}}, level=15),
    BaseItem("Mythril-Ianium Alloy Plate", "body_armor",
             inherent={"physical_defense": (30, 42), "magical_defense": (30, 42)},
             implicit={"LUK": {1: (6, 10)}, "VIT": {1: (2, 4)}},
             requirements={1: {"STR": 80, "INT": 70}}, level=29),
    BaseItem("Disanium-Reinforced Mythril-Ianium Alloy Plate", "body_armor",
             inherent={"physical_defense": (50, 72), "magical_defense": (50, 72)},
             implicit={"LUK": {1: (10, 15)}, "VIT": {1: (15, 20)}, "AGI": {1: (5, 8)}},
             requirements={1: {"STR": 130, "INT": 160}}, level=45),
    # DEX armors (EVA, Initiative) and INT robes (MP, MATK).
    BaseItem("Thief's Shirt", "body_armor",
             inherent={"physical_defense": (7, 12)},
             implicit={"evasion": {1: (8, 13)}},
             requirements={1: {"DEX": 50}}, level=14),
    BaseItem("Thief's Garb", "body_armor",
             inherent={"physical_defense": (10, 15)},
             implicit={"evasion": {1: (10, 15)}},
             requirements={1: {"DEX": 65}}, level=21),
    BaseItem("Scout's Garb", "body_armor",
             inherent={"physical_defense": (6, 10)},
             implicit={"initiative": {1: (2, 3)}},
             requirements={1: {"DEX": 45}}, level=18),
    BaseItem("Enchanted Nimble Garb", "body_armor",
             inherent={"magical_defense": (10, 15)},
             implicit={"evasion": {1: (5, 10)}, "movement": {1: (1, 1)}},
             requirements={1: {"DEX": 75}}, level=34),
    BaseItem("Cloth Robe", "body_armor",
             inherent={"magical_defense": (12, 21)},
             implicit={"mp": {1: (30, 50)}},
             requirements={1: {"INT": 35}}, level=9),
    BaseItem("Apprentice Robes", "body_armor",
             inherent={"magical_defense": (15, 28)},
             implicit={"magical_damage": {1: (20, 28)}},
             requirements={1: {"INT": 60}}, level=16),
    BaseItem("Silk Robe", "body_armor",
             inherent={"magical_defense": (15, 26)},
             implicit={"mp": {1: (40, 80)}},
             requirements={1: {"INT": 60}}, level=23),
    BaseItem("Student Robes", "body_armor",
             inherent={"magical_defense": (20, 34)},
             implicit={"magical_damage_percent": {1: (3, 5)}, "magical_damage": {1: (8, 10)}},
             requirements={1: {"INT": 120}}, level=28),
    BaseItem("Top Student Robes", "body_armor",
             inherent={"magical_defense": (25, 40)},
             implicit={"magical_damage_percent": {1: (6, 8)}, "mp": {1: (35, 60)}},
             requirements={1: {"INT": 150}}, level=37),
    # Implicit is Global: % of the character's total PDEF, not the item's.
    BaseItem("Plate Armor", "body_armor",
             inherent={"physical_defense": (45, 55)},
             implicit={"physical_defense_percent": {1: (3, 4)}},
             requirements={1: {"STR": 45}}, level=10),
    BaseItem("Spiky Plate", "body_armor",
             inherent={"physical_defense": (25, 35)},
             implicit={"physical_damage_percent": {1: (4, 8)}},
             requirements={1: {"STR": 60, "DEX": 20}}, level=15),
    # Thorns: % of the damage taken (after defense) back to the attacker.
    BaseItem("Thorny Vest", "body_armor",
             inherent={"physical_defense": (15, 25)},
             implicit={"thorns": {1: (5, 5)}},
             requirements={1: {"STR": 50, "INT": 40}}, level=22),
    BaseItem("Bramble Vest", "body_armor",
             inherent={"physical_defense": (30, 45)},
             implicit={"thorns": {1: (8, 8)}},
             requirements={1: {"STR": 75, "INT": 50}}, level=32),
    # --- Boots ------------------------------------------------------------
    # Boots have no rolled inherent: Movement is fixed by item level.
    # STR boots (PDEF)
    BaseItem("Plated Boots", "boots",
             implicit={"physical_defense": {1: (5, 10)}},
             requirements={1: {"STR": 15}}),
    BaseItem("Iron Greaves", "boots",
             implicit={"physical_defense": {1: (15, 20)}},
             requirements={1: {"STR": 40}}, level=12),
    BaseItem("Steel Greaves", "boots",
             implicit={"physical_defense": {1: (30, 40)}},
             requirements={1: {"STR": 70}}, level=29),
    BaseItem("Disanium Greaves", "boots",
             implicit={"physical_defense": {1: (25, 35)}, "magical_defense": {1: (25, 35)}, "AGI": {1: (20, 30)}},
             requirements={1: {"STR": 90, "DEX": 45}}, level=39),
    BaseItem("Grounded Boots", "boots",
             implicit={"physical_defense_percent": {1: (15, 15)}, "movement": {1: (-1, -1)}},
             requirements={1: {"STR": 120}}, level=41),
    # DEX boots (EVA)
    BaseItem("Leather Boots", "boots",
             implicit={"evasion": {1: (2, 4)}},
             requirements={1: {"DEX": 15}}),
    BaseItem("Hide Boots", "boots",
             implicit={"evasion": {1: (3, 6)}},
             requirements={1: {"DEX": 35}}, level=13),
    BaseItem("Harusian's Threads", "boots",
             implicit={"evasion": {1: (10, 15)}, "physical_defense": {1: (-20, -20)}},
             requirements={1: {"DEX": 60}}, level=29),
    BaseItem("Curia's Shoes", "boots",
             implicit={"movement": {1: (2, 2)}, "physical_defense_percent": {1: (-25, -20)}, "magical_defense_percent": {1: (-25, -20)}},
             requirements={1: {"DEX": 70, "INT": 70}}, level=35),
    BaseItem("Junassi Boots", "boots",
             implicit={"evasion": {1: (10, 15)}, "VIT": {1: (20, 25)}},
             requirements={1: {"DEX": 80, "STR": 30}}, level=38),
    # INT boots (MP)
    BaseItem("Old Woven Boots", "boots",
             implicit={"mp": {1: (10, 15)}},
             requirements={1: {"INT": 15}}),
    BaseItem("Apprentice's Shoes", "boots",
             implicit={"mp": {1: (35, 50)}},
             requirements={1: {"INT": 40}}, level=18),
    BaseItem("Student's Shoes", "boots",
             implicit={"mp": {1: (40, 70)}},
             requirements={1: {"INT": 80}}, level=28),
    BaseItem("Instructor's Shoes", "boots",
             implicit={"mp": {1: (50, 90)}},
             requirements={1: {"INT": 110}}, level=39),
    # Endgame boots
    BaseItem("Caera's Earth", "boots",
             implicit={"movement": {1: (-3, -3)}, "skill_damage_percent": {1: (50, 50)}, "physical_damage_percent": {1: (50, 50)}},
             requirements={1: {"STR": 180, "INT": 30}}, level=55),
    # Level 70: playtest 1 Dungeon Reward Chest (see the playtest 1 rule).
    BaseItem("Fortima Alloy Plated Junassi Greaves", "boots",
             implicit={"VIT": {1: (60, 90)}, "movement": {1: (-2, -2)}, "physical_defense_percent": {1: (20, 20)}},
             requirements={1: {"STR": 200, "INT": 60}}, level=70),
    # --- Gloves -----------------------------------------------------------
    # STR gloves (Extra Attack)
    BaseItem("Iron Gloves", "gloves",
             inherent={"physical_defense": (10, 12)},
             implicit={"extra_attack": {1: (0, 1)}},
             requirements={1: {"STR": 15}}),
    BaseItem("Steel Gloves", "gloves",
             inherent={"physical_defense": (20, 25)},
             implicit={"extra_attack": {1: (0, 1)}},
             requirements={1: {"STR": 30}}, level=9),
    BaseItem("Plate Gloves", "gloves",
             inherent={"physical_defense": (30, 35)},
             implicit={"extra_attack": {1: (1, 2)}},
             requirements={1: {"STR": 50}}, level=21),
    BaseItem("Spiky Gloves", "gloves",
             inherent={"physical_defense": (30, 40)},
             implicit={"physical_damage_percent": {1: (4, 10)}},
             requirements={1: {"STR": 80}}, level=34),
    BaseItem("Heavy Gloves", "gloves",
             inherent={"physical_defense": (40, 50)},
             implicit={"extra_attack": {1: (1, 2)}},
             requirements={1: {"STR": 100}}, level=36),
    # DEX gloves (Extra Attack)
    BaseItem("Leather Gloves", "gloves",
             inherent={"physical_defense": (4, 6)},
             implicit={"extra_attack": {1: (1, 2)}},
             requirements={1: {"DEX": 20}}),
    BaseItem("Beast Hide Gloves", "gloves",
             inherent={"physical_defense": (8, 10)},
             implicit={"extra_attack": {1: (1, 2)}},
             requirements={1: {"DEX": 35}}, level=9),
    BaseItem("Monster Skin Gloves", "gloves",
             inherent={"physical_defense": (12, 14)},
             implicit={"extra_attack": {1: (1, 3)}},
             requirements={1: {"DEX": 60}}, level=24),
    BaseItem("Fast Hide Gloves", "gloves",
             inherent={"physical_defense": (16, 18)},
             implicit={"extra_attack": {1: (1, 3)}, "AGI": {1: (10, 15)}},
             requirements={1: {"DEX": 90}}, level=35),
    # INT gloves (% Skill Damage)
    BaseItem("Old Gloves", "gloves",
             inherent={"magical_defense": (2, 4)},
             implicit={"skill_damage_percent": {1: (10, 30)}},
             requirements={1: {"INT": 25}}),
    BaseItem("Apprentice Gloves", "gloves",
             inherent={"magical_defense": (5, 8)},
             implicit={"skill_damage_percent": {1: (20, 45)}},
             requirements={1: {"INT": 50}}, level=15),
    BaseItem("Student Gloves", "gloves",
             inherent={"magical_defense": (10, 15)},
             implicit={"skill_damage_percent": {1: (40, 70)}},
             requirements={1: {"INT": 80}}, level=29),
    BaseItem("Instructor Gloves", "gloves",
             inherent={"magical_defense": (15, 23)},
             implicit={"skill_damage_percent": {1: (50, 100)}},
             requirements={1: {"INT": 120}}, level=38),
    # Mixed and hybrid gloves
    BaseItem("Shatterer's Gloves", "gloves",
             inherent={"physical_defense": (25, 30)},
             implicit={"shatter": {1: (10, 30)}},
             requirements={1: {"STR": 50, "INT": 20}}, level=28),
    BaseItem("Disanium Gloves", "gloves",
             inherent={"physical_defense": (25, 35), "magical_defense": (25, 35)},
             implicit={"extra_attack": {1: (2, 3)}, "AGI": {1: (20, 30)}},
             requirements={1: {"STR": 60, "DEX": 60}}, level=37),
    BaseItem("Caera's Grip", "gloves",
             inherent={"physical_defense": (40, 50), "magical_defense": (40, 50)},
             implicit={"finisher": {1: (FINISHER_PERCENT, FINISHER_PERCENT)}},
             requirements={1: {"STR": 80, "INT": 20, "DEX": 50}}, level=50),
    # Two split rolls, added together: 0-10 total, most often near 5.
    BaseItem("Sama's Gloves", "gloves",
             inherent={"physical_defense": (5, 10)},
             implicit={"extra_attack": {1: [(0, 6), (0, 4)]}},
             requirements={1: {"DEX": 150}}, level=48),
    # --- Helmets -----------------------------------------------------------
    # Starter helmets (+1-2 LUK), one per attribute
    BaseItem("Iron Bucket", "helmet",
             inherent={"physical_defense": (5, 10)},
             implicit={"LUK": {1: (1, 2)}},
             requirements={1: {"STR": 5}}),
    BaseItem("Hat", "helmet",
             inherent={"physical_defense": (1, 3)},
             implicit={"LUK": {1: (1, 2)}},
             requirements={1: {"DEX": 5}}),
    BaseItem("Pointy Hat", "helmet",
             inherent={"magical_defense": (1, 4)},
             implicit={"LUK": {1: (1, 2)}},
             requirements={1: {"INT": 5}}),
    # STR helmets (VIT)
    BaseItem("Iron Helmet", "helmet",
             inherent={"physical_defense": (10, 20)},
             implicit={"VIT": {1: (3, 5)}},
             requirements={1: {"STR": 30}}, level=12),
    BaseItem("Steel Helmet", "helmet",
             inherent={"physical_defense": (20, 35)},
             implicit={"VIT": {1: (9, 15)}},
             requirements={1: {"STR": 50}}, level=20),
    BaseItem("Junassi Helmet", "helmet",
             inherent={"physical_defense": (30, 50)},
             implicit={"VIT": {1: (20, 35)}},
             requirements={1: {"STR": 80}}, level=34),
    # DEX hoods (AGI, EVA)
    BaseItem("Bear Hood", "helmet",
             inherent={"physical_defense": (5, 8)},
             implicit={"AGI": {1: (2, 4)}},
             requirements={1: {"DEX": 30}}, level=11),
    BaseItem("Thick Hood", "helmet",
             inherent={"physical_defense": (9, 14)},
             implicit={"AGI": {1: (9, 12)}},
             requirements={1: {"DEX": 50}}, level=19),
    BaseItem("Watcher's Hood", "helmet",
             inherent={"physical_defense": (5, 10)},
             implicit={"evasion": {1: (10, 12)}},
             requirements={1: {"DEX": 120}}, level=37),
    # INT hats (MATK, MP)
    BaseItem("Apprentice's Hat", "helmet",
             inherent={"magical_defense": (10, 15)},
             implicit={"magical_damage": {1: (12, 20)}},
             requirements={1: {"INT": 30}}, level=15),
    BaseItem("Student's Hat", "helmet",
             inherent={"magical_defense": (20, 25)},
             implicit={"magical_damage": {1: (24, 30)}},
             requirements={1: {"INT": 60}}, level=28),
    BaseItem("Silk Hat", "helmet",
             inherent={"magical_defense": (10, 15)},
             implicit={"mp": {1: (50, 100)}},
             requirements={1: {"INT": 80}}, level=31),
    BaseItem("Instructor's Hat", "helmet",
             inherent={"magical_defense": (30, 40)},
             implicit={"magical_damage": {1: (40, 50)}},
             requirements={1: {"INT": 120}}, level=40),
    # Hybrid helmets
    BaseItem("Disanium Hood", "helmet",
             inherent={"physical_defense": (20, 30), "magical_defense": (20, 30)},
             implicit={"evasion": {1: (5, 10)}, "AGI": {1: (30, 40)}},
             requirements={1: {"DEX": 80, "STR": 60}}, level=39),
    BaseItem("Fortima Alloy Helmet", "helmet",
             inherent={"physical_defense": (50, 60), "magical_defense": (50, 60)},
             implicit={"VIT": {1: (60, 80)}, "movement": {1: (-1, -1)}, "physical_defense_percent": {1: (10, 10)}},
             requirements={1: {"STR": 160, "INT": 80}}, level=60),
    # --- Pants ------------------------------------------------------------
    # STR pants
    BaseItem("Leather Pants", "pants",
             inherent={"physical_defense": (5, 10)},
             implicit={"AGI": {1: (1, 2)}},
             requirements={1: {"STR": 11}}),
    BaseItem("Plated Pants", "pants",
             inherent={"physical_defense": (15, 20)},
             implicit={"physical_defense_percent": {1: (1, 2)}},
             requirements={1: {"STR": 48}}, level=14),
    BaseItem("Layered Pants", "pants",
             inherent={"physical_defense": (25, 40)},
             implicit={"physical_defense_percent": {1: (2, 3)}, "AGI": {1: (-5, -3)}},
             requirements={1: {"STR": 80}}, level=29),
    BaseItem("Layered Steel Pants", "pants",
             inherent={"physical_defense": (35, 45)},
             implicit={"movement": {1: (-1, -1)}, "physical_defense_percent": {1: (4, 5)}},
             requirements={1: {"STR": 120}}, level=38),
    # DEX pants
    BaseItem("Cloth Pants", "pants",
             inherent={"physical_defense": (3, 6)},
             implicit={"evasion": {1: (3, 6)}},
             requirements={1: {"DEX": 11}}),
    BaseItem("Scout's Shorts", "pants",
             inherent={"physical_defense": (5, 10)},
             implicit={"initiative": {1: (1, 2)}},
             requirements={1: {"DEX": 30}}, level=16),
    BaseItem("Thief's Shorts", "pants",
             inherent={"physical_defense": (5, 10)},
             implicit={"evasion": {1: (5, 10)}},
             requirements={1: {"DEX": 35}}, level=18),
    BaseItem("Enchanted Nimble Shorts", "pants",
             inherent={"magical_defense": (15, 20)},
             implicit={"movement": {1: (1, 1)}, "evasion": {1: (3, 6)}},
             requirements={1: {"DEX": 60}}, level=30),
    # INT pants
    BaseItem("Barely-Enchanted Pants", "pants",
             inherent={"magical_defense": (5, 10)},
             implicit={"magical_damage": {1: (10, 14)}},
             requirements={1: {"INT": 11}}),
    BaseItem("Apprentice Pants", "pants",
             inherent={"magical_defense": (6, 12)},
             implicit={"magical_damage": {1: (15, 20)}},
             requirements={1: {"INT": 35}}, level=14),
    BaseItem("Student Pants", "pants",
             inherent={"magical_defense": (8, 15)},
             implicit={"magical_damage": {1: (20, 25)}},
             requirements={1: {"INT": 50}}, level=23),
    BaseItem("Silk Pants", "pants",
             inherent={"magical_defense": (10, 20)},
             implicit={"mp": {1: (30, 50)}},
             requirements={1: {"INT": 40}}, level=23),
    BaseItem("Top Student Pants", "pants",
             inherent={"magical_defense": (10, 18)},
             implicit={"magical_damage": {1: (25, 30)}},
             requirements={1: {"INT": 70}}, level=31),
    # Hybrid pants
    BaseItem("Junassi Leggings", "pants",
             inherent={"physical_defense": (20, 30), "magical_defense": (20, 30)},
             implicit={"VIT": {1: (10, 20)}},
             requirements={1: {"STR": 50, "DEX": 50}}, level=27),
    BaseItem("Disanium Leggings", "pants",
             inherent={"physical_defense": (50, 70), "magical_defense": (50, 70)},
             implicit={"AGI": {1: (30, 40)}},
             requirements={1: {"DEX": 100, "STR": 50}}, level=49),
    # --- Amulets: the starter series (Inherent attribute, a small
    # attribute downside as the Implicit), no requirements, Level 1 -------
    BaseItem("Glass Amulet", "amulet", inherent={"AGI": (7, 10)},
             implicit={"VIT": {1: (-2, -1)}}),
    BaseItem("Meaty Amulet", "amulet", inherent={"VIT": (7, 10)},
             implicit={"AGI": {1: (-2, -1)}}),
    BaseItem("Red Amulet", "amulet", inherent={"STR": (7, 10)},
             implicit={"INT": {1: (-2, -1)}}),
    BaseItem("Dot Amulet", "amulet", inherent={"INT": (7, 10)},
             implicit={"STR": {1: (-2, -1)}}),
    BaseItem("Clover Amulet", "amulet", inherent={"LUK": (7, 10)},
             implicit={"DEX": {1: (-2, -1)}}),
    BaseItem("Finger Amulet", "amulet", inherent={"DEX": (7, 10)},
             implicit={"LUK": {1: (-2, -1)}}),
    # Early amulets (HP / MP)
    BaseItem("Vigor Amulet", "amulet",
             inherent={"VIT": (6, 12)},
             implicit={"hp": {1: (30, 50)}},
             requirements={1: {"STR": 30}}, level=11),
    BaseItem("Magical Amulet", "amulet",
             inherent={"INT": (6, 12)},
             implicit={"mp": {1: (20, 40)}},
             requirements={1: {"INT": 30}}, level=11),
    # Weapon amulets
    BaseItem("Sword Amulet", "amulet",
             inherent={"STR": (10, 15)},
             implicit={"cleave": {1: (0, 1)}},
             requirements={1: {"STR": 50}}, level=25),
    BaseItem("Spear Amulet", "amulet",
             inherent={"DEX": (10, 15)},
             implicit={"extra_attack": {1: (1, 2)}},
             requirements={1: {"DEX": 50}}, level=25),
    BaseItem("Axe Amulet", "amulet",
             inherent={"STR": (5, 20)},
             implicit={"heavy_hitter_bonus": {1: (20, 50)}},
             requirements={1: {"STR": 60}}, level=25),
    BaseItem("Staff Amulet", "amulet",
             inherent={"INT": (10, 15)},
             implicit={"spell_damage_percent": {1: (20, 40)}},
             requirements={1: {"INT": 50}}, level=25),
    BaseItem("Bow Amulet", "amulet",
             inherent={"DEX": (10, 15)},
             implicit={"barrage_cap_bonus": {1: (0, 1)}},
             requirements={1: {"DEX": 50}}, level=25),
    BaseItem("Kratina's Gilded Amulet", "amulet",
             inherent={"LUK": (10, 20)},
             implicit={"gold": {1: (50, 60)}},
             requirements={1: {"DEX": 80}}, level=32),
    # Gem amulets: +20-26 of one attribute, +2-4% of it
    BaseItem("Blue Gem Amulet", "amulet",
             inherent={"INT": (20, 26)},
             implicit={"INT_percent": {1: (2, 4)}},
             requirements={1: {"DEX": 20}}, level=38),
    BaseItem("White Gem Amulet", "amulet",
             inherent={"AGI": (20, 26)},
             implicit={"AGI_percent": {1: (2, 4)}},
             requirements={1: {"STR": 20}}, level=38),
    BaseItem("Red Gem Amulet", "amulet",
             inherent={"STR": (20, 26)},
             implicit={"STR_percent": {1: (2, 4)}},
             requirements={1: {"INT": 20}}, level=38),
    BaseItem("Green Gem Amulet", "amulet",
             inherent={"DEX": (20, 26)},
             implicit={"DEX_percent": {1: (2, 4)}},
             requirements={1: {"INT": 20}}, level=38),
    BaseItem("Rainbow Gem Amulet", "amulet",
             inherent={"LUK": (20, 26)},
             implicit={"LUK_percent": {1: (2, 4)}},
             requirements={1: {"STR": 20}}, level=38),
    BaseItem("Yellow Gem Amulet", "amulet",
             inherent={"VIT": (20, 26)},
             implicit={"VIT_percent": {1: (2, 4)}},
             requirements={1: {"DEX": 20}}, level=38),
    BaseItem("Unmovable Amulet", "amulet",
             inherent={"VIT": (20, 25)},
             implicit={"unmovable": {1: (1, 1)}},
             requirements={1: {"STR": 80}}, level=38),
    BaseItem("Dragon's Blood Amulet", "amulet",
             inherent={"VIT": (30, 35)},
             implicit={"hp": {1: (100, 150)}, "hp_percent": {1: (5, 10)}},
             requirements={1: {"STR": 100}}, level=45),
    # Dungeon Reward Chest pool (playtest 1)
    BaseItem("Transcendant Mage Amulet", "amulet",
             inherent={"INT": (40, 50)},
             implicit={"mp": {1: (50, 100)}, "spell_damage_percent": {1: (40, 60)}, "magical_damage_percent": {1: (10, 15)}},
             requirements={1: {"INT": 200}}, level=75,
             in_bundles=False),
    # Odd amulets (2026-12-20). Level 61-69 / 70+: the playtest 1 rule.
    BaseItem("Reckless Strike Amulet", "amulet",
             inherent={"STR": (10, 15)},
             implicit={"crit_damage": {1: (50, 100)}, "crit_rate": {1: (-25, -20)}},
             requirements={1: {"STR": 100, "DEX": 50}}, level=45),
    BaseItem("Ghastly Amulet", "amulet",
             inherent={"AGI": (15, 20)},
             implicit={"evasion_cap": {1: (25, 25)}, "evasion": {1: (75, 75)}, "physical_defense_percent": {1: (-100, -100)}, "magical_defense_percent": {1: (-100, -100)}},
             requirements={1: {"DEX": 100, "INT": 20}}, level=67),
    BaseItem("Left-Side of the World", "amulet",
             inherent={"all_attributes": (10, 15)},
             implicit={"magical_suppression": {1: (1, 1)}}, level=80),
    BaseItem("Right-Side of the World", "amulet",
             inherent={"all_attributes": (10, 15)},
             implicit={"physical_suppression": {1: (1, 1)}}, level=80),
    BaseItem("Empty Headed", "amulet",
             inherent={"LUK": (10, 15)},
             implicit={"all_equipping": {1: (1, 1)}}, level=80),
    # Level 66: drops as if Level 60 in playtest 1 (see the rule below).
    BaseItem("Caera's Bloody Trinket", "amulet",
             inherent={"STR": (20, 26)},
             implicit={"bloodthirst": {1: (1, 1)}},
             requirements={1: {"STR": 120, "DEX": 120}}, level=66),
    # Amulets can roll ALL attributes as the inherent (one roll, all 6).
    BaseItem("7 Colored Amulet", "amulet",
             inherent={"all_attributes": (10, 16)},
             implicit={"damage_percent": {1: (5, 10)}}, level=28),
    # --- Belts: effectively 2 implicits (the first line can be anything,
    # several stats too, and is never buffed) ----------------------------------
    # Starter belts, Level 1
    BaseItem("Leather Belt", "belt",
             inherent={"hp": (10, 15)},
             implicit={"physical_defense": {1: (5, 10)}},
             requirements={1: {"STR": 10}}),
    BaseItem("Rope Belt", "belt",
             inherent={"AGI": (2, 5)},
             implicit={"evasion": {1: (2, 5)}},
             requirements={1: {"DEX": 10}}),
    BaseItem("Chain Belt", "belt",
             inherent={"INT": (2, 5)},
             implicit={"mp": {1: (10, 15)}},
             requirements={1: {"INT": 10}}),
    BaseItem("Belt of Magic Power", "belt",
             inherent={"magical_damage": (20, 24)},
             implicit={"INT_percent": {1: (2, 4)}},
             requirements={1: {"DEX": 30, "INT": 50}}, level=15),
    BaseItem("Steel Belt", "belt",
             inherent={"physical_defense": (30, 40)},
             implicit={"physical_defense_percent": {1: (3, 5)}},
             requirements={1: {"STR": 60}}, level=26),
    BaseItem("Belt of Evasion", "belt",
             inherent={"AGI": (15, 20)},
             implicit={"evasion": {1: (10, 15)}},
             requirements={1: {"DEX": 65}}, level=28),
    BaseItem("Belt of Mana", "belt",
             inherent={"INT": (20, 25)},
             implicit={"mp": {1: (50, 100)}},
             requirements={1: {"INT": 80}}, level=29),
    BaseItem("Cleric's Belt", "belt",
             inherent={"healing_efficiency": (1, 4)},
             implicit={"healing_percent": {1: (20, 25)}},
             requirements={1: {"INT": 80, "DEX": 30}}, level=32),
    BaseItem("Belt of Dexterity", "belt",
             inherent={"AGI": (10, 15)},
             implicit={"DEX": {1: (40, 50)}, "DEX_percent": {1: (4, 5)}},
             requirements={1: {"DEX": 110, "INT": 40}}, level=35),
    BaseItem("Belt of Intelligence", "belt",
             inherent={"LUK": (10, 15)},
             implicit={"INT": {1: (40, 50)}, "INT_percent": {1: (4, 5)}},
             requirements={1: {"INT": 110, "STR": 40}}, level=35),
    BaseItem("Witch Doctor's Belt", "belt",
             inherent={"INT": (10, 15), "DEX": (10, 15)},
             implicit={"poison": {1: (10, 20)}},
             requirements={1: {"STR": 50, "DEX": 80}}, level=38),
    BaseItem("Piercer Belt", "belt",
             inherent={"armor_break": (20, 25)},
             implicit={"shatter": {1: (20, 25)}},
             requirements={1: {"DEX": 80, "INT": 80}}, level=44),
    BaseItem("Caera's Brutal Belt", "belt",
             inherent={"movement": (-1, -1)},
             implicit={"physical_damage_percent": {1: (100, 100)}, "magical_damage_percent": {1: (-100, -100)}},
             requirements={1: {"STR": 120}}, level=55),
    BaseItem("Fortima Alloy Belt", "belt",
             inherent={"movement": (-2, -2)},
             implicit={"physical_defense": {1: (60, 80)}, "magical_defense": {1: (60, 80)}, "physical_defense_percent": {1: (1, 2)}, "magical_defense_percent": {1: (1, 2)}, "VIT": {1: (100, 100)}},
             requirements={1: {"STR": 160}}, level=69),
    BaseItem("The World's Center", "belt",
             inherent={"movement": (-1, -1)},
             implicit={"dual_suppression": {1: (1, 1)}, "worlds_time": {1: (1, 1)}}, level=100),
    BaseItem("Belt of Strength", "belt",
             inherent={"VIT": (10, 15)},
             implicit={"STR": {1: (40, 50)}, "STR_percent": {1: (4, 5)}},
             requirements={1: {"STR": 110, "DEX": 40}}, level=39),
    # "That forbidden stat": +1 Attacks per turn. Level 65; Bundles treat it
    # as 60 for playtest 1 (highest Bundle level 50 + 10 window).
    BaseItem("Number 1 Belt", "belt",
             inherent={"magical_defense": (1, 1)},
             implicit={"attacks_per_turn": {1: (1, 1)}},
             requirements={1: {"STR": 111, "DEX": 111, "INT": 111}}, level=65),
    BaseItem("Over-Capacity Belt", "belt",
             inherent={"movement": (-2, -2)},
             implicit={"over_limit": {1: (1, 1)}}, level=95),
    # --- Rings (no Inherent: the line is the Implicit) --------------------
    BaseItem("Nimble Ring", "ring",
             implicit={"movement": {1: (1, 1)}},
             requirements={1: {"DEX": 60}}, level=19),
    BaseItem("Ring of Strength", "ring",
             implicit={"STR_percent": {1: (8, 10)}},
             requirements={1: {"STR": 60, "INT": 40}}, level=21),
    BaseItem("Ring of Dexterity", "ring",
             implicit={"DEX_percent": {1: (8, 10)}},
             requirements={1: {"STR": 40, "DEX": 60}}, level=21),
    # Requirements GUESSED (designer wrote "DEX STR, 20 INT").
    BaseItem("Ring of Intelligence", "ring",
             implicit={"INT_percent": {1: (8, 10)}},
             requirements={1: {"DEX": 40, "INT": 60}}, level=21),
    # "+15% EVA": EVA is a chance, so flat +15 (same for CRIT).
    BaseItem("Ring of Swiftness", "ring",
             implicit={"evasion": {1: (13, 15)}},
             requirements={1: {"DEX": 90}}, level=25),
    # Starter and early rings
    BaseItem("Metal Ring", "ring",
             implicit={"physical_defense": {1: (5, 10)}}),
    BaseItem("Ornament Ring", "ring",
             implicit={"magical_defense": {1: (5, 10)}}),
    BaseItem("Offensive Ring", "ring",
             implicit={"physical_damage": {1: (12, 20)}}, level=9),
    BaseItem("Slightly-Magical Ring", "ring",
             implicit={"magical_damage": {1: (12, 20)}}, level=9),
    BaseItem("Gilded Ring", "ring",
             implicit={"gold": {1: (10, 20)}}, level=12),
    BaseItem("Study Ring", "ring",
             implicit={"exp": {1: (10, 20)}}, level=12),
    # +% attribute rings (with Strength / Dexterity / Intelligence above)
    BaseItem("Ring of Vitality", "ring",
             implicit={"VIT_percent": {1: (8, 10)}},
             requirements={1: {"STR": 50, "INT": 50}}, level=21),
    BaseItem("Ring of Agility", "ring",
             implicit={"AGI_percent": {1: (8, 10)}},
             requirements={1: {"INT": 50, "DEX": 50}}, level=21),
    BaseItem("Ring of Luck", "ring",
             implicit={"LUK_percent": {1: (8, 10)}},
             requirements={1: {"DEX": 50, "STR": 50, "INT": 50}}, level=29),
    # Combat rings
    BaseItem("Weakpoint Strike Ring", "ring",
             implicit={"crit_damage": {1: (20, 40)}},
             requirements={1: {"DEX": 60, "STR": 30}}, level=22),
    BaseItem("Ring of Thorns", "ring",
             implicit={"thorns": {1: (3, 5)}},
             requirements={1: {"INT": 45, "DEX": 45}}, level=23),
    BaseItem("Armor Breaker Ring", "ring",
             implicit={"armor_break": {1: (15, 30)}},
             requirements={1: {"STR": 50, "DEX": 40}}, level=27),
    BaseItem("Shattering Ring", "ring",
             implicit={"shatter": {1: (15, 30)}},
             requirements={1: {"INT": 50, "DEX": 40}}, level=27),
    BaseItem("Weakpoint Ring", "ring",
             implicit={"crit_rate": {1: (10, 15)}},
             requirements={1: {"DEX": 50, "STR": 50}}, level=27),
    BaseItem("Ring of Weakpoint Detection", "ring",
             implicit={"crit_rate": {1: (15, 20)}, "crit_damage": {1: (30, 50)}},
             requirements={1: {"DEX": 120, "STR": 80}}, level=52),
    BaseItem("Ring of Magic", "ring",
             implicit={"magical_damage": {1: (30, 40)}, "magical_damage_percent": {1: (5, 10)}},
             requirements={1: {"INT": 150}}, level=56),
    BaseItem("Ring of Prowess", "ring",
             implicit={"physical_damage": {1: (30, 40)}, "physical_damage_percent": {1: (5, 10)}},
             requirements={1: {"STR": 80, "DEX": 80}}, level=56),
    # Gold, EXP and Mastery rings
    BaseItem("Gold Ring", "ring",
             implicit={"gold": {1: (30, 40)}},
             requirements={1: {"STR": 20, "DEX": 20, "INT": 20}}, level=29),
    BaseItem("Research Ring", "ring",
             implicit={"exp": {1: (30, 40)}},
             requirements={1: {"STR": 20, "DEX": 20, "INT": 20}}, level=29),
    BaseItem("Ring of the Golden King", "ring",
             implicit={"gold": {1: (50, 70)}},
             requirements={1: {"STR": 50, "DEX": 50, "INT": 50}}, level=38),
    BaseItem("Academic Ring", "ring",
             implicit={"exp": {1: (50, 70)}},
             requirements={1: {"STR": 50, "DEX": 50, "INT": 50}}, level=38),
    BaseItem("Ring of Weapon Mastery", "ring",
             implicit={"weapon_mastery_exp": {1: (20, 40)}},
             requirements={1: {"DEX": 80, "STR": 80}}, level=45),
    BaseItem("Ring of Elemental Mastery", "ring",
             implicit={"element_mastery_exp": {1: (20, 40)}},
             requirements={1: {"INT": 80, "STR": 40, "DEX": 40}}, level=45),
    BaseItem("Old Ivan's Ring", "ring",
             implicit={"exp": {1: (50, 60)}, "gold": {1: (50, 60)}},
             requirements={1: {"STR": 80, "DEX": 80, "INT": 80}}, level=55),
    # Level 70+: playtest 1 Dungeon Reward Chest (the playtest 1 rule); the
    # Replica is bought with a token instead.
    BaseItem("Caera's Ring", "ring",
             implicit={"vengeance_parry": {1: (1, 1)}},
             requirements={1: {"DEX": 180, "STR": 100}}, level=70),
    BaseItem("Transcendant Flash Ring", "ring",
             implicit={"evasion": {1: (25, 35)}, "evasion_cap": {1: (5, 10)}, "AGI": {1: (50, 100)}},
             requirements={1: {"DEX": 300, "INT": 50}}, level=74,
             in_bundles=False),     # playtest 1: Dungeon Reward Chest only (floor 100)
    BaseItem("Demon Lord's Ring(Replica)", "ring",
             implicit={"lords_presence": {1: (1, 1)}, "VIT_percent": {1: (-50, -50)}, "hp_percent": {1: (-25, -25)}, "mp_percent": {1: (-25, -25)}},
             requirements={1: {"STR": 150, "DEX": 150, "INT": 150}}, level=85,
             in_bundles=False),     # playtest 1: bought with a Demon Lord's Token (shop, later)
    # Regen, healing, HP / MP and MP cost rings
    BaseItem("Health Ring", "ring",
             implicit={"hp": {1: (10, 15)}}, level=12),
    BaseItem("Mana Ring", "ring",
             implicit={"mp": {1: (20, 25)}}, level=12),
    BaseItem("Healer Ring", "ring",
             implicit={"healing_percent": {1: (10, 15)}},
             requirements={1: {"INT": 40}}, level=21),
    BaseItem("Reinvigorating Ring", "ring",
             implicit={"hp_regen": {1: (4, 5)}},
             requirements={1: {"STR": 60, "INT": 30}}, level=22),
    BaseItem("Wizard's Ring", "ring",
             implicit={"mp_regen": {1: (5, 10)}},
             requirements={1: {"INT": 80}}, level=28),
    BaseItem("Vigor Ring", "ring",
             implicit={"hp_percent": {1: (5, 10)}}, level=32),
    BaseItem("Surging Ring", "ring",
             implicit={"mp_percent": {1: (5, 10)}}, level=32),
    BaseItem("Cleric's Ring", "ring",
             implicit={"healing_percent": {1: (15, 20)}, "healing_efficiency": {1: (1, 3)}},
             requirements={1: {"INT": 90}}, level=38),
    BaseItem("Nikalium Ring", "ring",
             implicit={"mp_cost_reduction": {1: (1, 2)}, "mp_cost_percent": {1: (5, 10)}},
             requirements={1: {"INT": 80}}, level=40),
    BaseItem("Ring of the Source", "ring",
             implicit={"mp_regen": {1: (20, 30)}, "mp": {1: (100, 150)}},
             requirements={1: {"INT": 200}}, level=59),
    # Initiative, Extra Attack and damage rings
    BaseItem("Scout's Ring", "ring",
             implicit={"initiative": {1: (1, 2)}},
             requirements={1: {"DEX": 30}}, level=18),
    BaseItem("Attacker's Ring", "ring",
             implicit={"extra_attack": {1: (1, 2)}},
             requirements={1: {"DEX": 40}}, level=21),
    BaseItem("Spy's Ring", "ring",
             implicit={"initiative": {1: (2, 3)}},
             requirements={1: {"DEX": 70}}, level=43),
    BaseItem("Weaponmaster's Ring", "ring",
             implicit={"damage_percent": {1: (40, 40)}, "skill_damage_percent": {1: (20, 20)}},
             requirements={1: {"INT": 70, "STR": 70}}, level=43),
    BaseItem("Ignorant's Ring", "ring",
             implicit={"physical_defense_ignore": {1: (5, 10)}, "magical_defense_ignore": {1: (5, 10)}, "physical_defense": {1: (-20, -10)}, "magical_defense": {1: (-20, -10)}},
             requirements={1: {"INT": 60, "DEX": 100}}, level=48),
    BaseItem("Ring of the Relentless", "ring",
             implicit={"extra_attack": {1: (3, 5)}},
             requirements={1: {"DEX": 120}}, level=55),
    BaseItem("Ring of a Certain Goddess", "ring",
             implicit={"LUK": {1: (0, 100)}, "loot": {1: (0, 100)}}, level=58),
    # Playtest 1: Dungeon Reward Chest pool only (never from Bundles).
    BaseItem("Ring of Immortality", "ring",
             implicit={"immortality": {1: (1, 1)}},
             requirements={1: {"INT": 120, "STR": 120}}, level=72,
             in_bundles=False),
    BaseItem("Disanium-Mythril-Ianium-Fortima-Junassi-Nikalium-Vantanium 7-Way-Alloy Masterpiece Ring", "ring",
             implicit={"all_attributes": {1: (50, 80)}},
             requirements={1: {"STR": 100, "DEX": 100, "INT": 100}}, level=90,
             in_bundles=False),
    # --- Subweapons: daggers (Inherent: PATK; most need one STR/DEX value) ----
    BaseItem("Iron Dagger", "subweapon:dagger",
             inherent={"attack": (10, 12)},
             implicit={"physical_damage_percent": {1: (1, 2)}},
             requirements={1: {"STR/DEX": 25}}, level=1),
    BaseItem("Ianium Dagger", "subweapon:dagger",
             inherent={"attack": (15, 21)},
             implicit={"LUK": {1: (10, 15)}},
             requirements={1: {"STR/DEX": 40}}, level=13),
    BaseItem("Mythril Dagger", "subweapon:dagger",
             inherent={"attack": (28, 36)},
             implicit={"AGI": {1: (16, 24)}},
             requirements={1: {"STR/DEX": 60}}, level=24),
    BaseItem("Disanium Dagger", "subweapon:dagger",
             inherent={"attack": (34, 48)},
             implicit={"VIT": {1: (14, 20)}, "AGI": {1: (14, 20)}},
             requirements={1: {"STR/DEX": 75}}, level=31),
    BaseItem("Nikalium-Junassi Alloy Dagger", "subweapon:dagger",
             inherent={"attack": (40, 54)},
             implicit={"mp": {1: (30, 50)}, "VIT": {1: (10, 15)}},
             requirements={1: {"STR/DEX": 90}}, level=39),
    BaseItem("Fortima Alloy Dagger", "subweapon:dagger",
             inherent={"attack": (38, 46)},
             implicit={"movement": {1: (-1, -1)}, "physical_defense": {1: (30, 40)}, "magical_defense": {1: (30, 40)}, "VIT": {1: (30, 40)}},
             requirements={1: {"STR": 130}}, level=44),
    BaseItem("Disanium-Vantanium Ghastly Alloy Dagger", "subweapon:dagger",
             inherent={"attack": (45, 60)},
             implicit={"crit_rate": {1: (25, 25)}, "crit_damage": {1: (-20, -20)}},
             requirements={1: {"DEX": 130}}, level=45),
    BaseItem("Vantanium Dagger", "subweapon:dagger",
             inherent={"attack": (50, 65)},
             implicit={"VIT": {1: (24, 30)}, "AGI": {1: (24, 30)}, "LUK": {1: (24, 30)}},
             requirements={1: {"STR/DEX": 110}}, level=46),
    # --- Subweapons: orbs (Inherent: MP and MDEF; INT requirement) ---------
    BaseItem("Cracked Orb", "subweapon:orb",
             inherent={"mp": (10, 25), "magical_defense": (2, 5)},
             implicit={"LUK": {1: (-1, -1)}},
             requirements={1: {"INT": 25}}, level=1),
    BaseItem("Non-Cracked Orb", "subweapon:orb",
             inherent={"mp": (40, 50), "magical_defense": (5, 10)},
             implicit={"VIT": {1: (1, 1)}},
             requirements={1: {"INT": 45}}, level=11),
    BaseItem("Cyan Orb", "subweapon:orb",
             inherent={"mp": (70, 90), "magical_defense": (10, 12)},
             implicit={"INT": {1: (10, 12)}},
             requirements={1: {"INT": 80}}, level=24),
    BaseItem("Blue Orb", "subweapon:orb",
             inherent={"mp": (120, 150), "magical_defense": (15, 20)},
             implicit={"INT": {1: (20, 30)}},
             requirements={1: {"INT": 120}}, level=36),
    BaseItem("The Red Coral", "subweapon:orb",
             inherent={"mp": (150, 200), "magical_defense": (15, 30)},
             implicit={"hp_percent": {1: (10, 15)}, "VIT": {1: (30, 50)}},
             requirements={1: {"INT": 180}}, level=45),
    BaseItem("Of the Sea Blue", "subweapon:orb",
             inherent={"mp": (200, 250), "magical_defense": (30, 50)},
             implicit={"magical_damage_percent": {1: (7, 10)}},
             requirements={1: {"INT": 200}}, level=47),
    BaseItem("The White Flash", "subweapon:orb",
             inherent={"mp": (100, 120), "magical_defense": (14, 20)},
             implicit={"movement": {1: (1, 1)}, "AGI": {1: (40, 70)}, "evasion": {1: (10, 15)}},
             requirements={1: {"INT": 160, "DEX": 60}}, level=48),
    BaseItem("Rainbow Kaleidoscope", "subweapon:orb",
             inherent={"mp": (160, 200), "magical_defense": (-15, -10)},
             implicit={"all_attributes": {1: (30, 50)}},
             requirements={1: {"INT": 190}}, level=58),
    # --- Subweapons: marks (Inherent: stacks + effect per stack, or Nimble's
    # Movement + defense cut; fixed - marks come in tiers; no requirements) ---
    BaseItem("Mark of Aggression (Trace) I", "subweapon:mark",
             inherent={"stacks": (5, 5), "physical_damage": (1, 1),
                       "physical_defense": (1, 1)},
             implicit={"VIT": {1: (1, 5)}},
             extra={"mark_type": "aggression"}, level=1),
    BaseItem("Mark of Aggression (Trace) II", "subweapon:mark",
             inherent={"stacks": (5, 5), "physical_damage": (2, 2),
                       "physical_defense": (1, 1)},
             implicit={"VIT": {1: (2, 7)}},
             extra={"mark_type": "aggression"}, level=8),
    BaseItem("Mark of Aggression (Faint) I", "subweapon:mark",
             inherent={"stacks": (5, 5), "physical_damage": (3, 3),
                       "physical_defense": (1, 1)},
             implicit={"VIT": {1: (3, 9)}},
             extra={"mark_type": "aggression"}, level=18),
    BaseItem("Mark of Aggression (Faint) II", "subweapon:mark",
             inherent={"stacks": (5, 5), "physical_damage": (3, 3),
                       "physical_defense": (2, 2)},
             implicit={"VIT": {1: (5, 10)}},
             extra={"mark_type": "aggression"}, level=26),
    BaseItem("Mark of Aggression (Beating) I", "subweapon:mark",
             inherent={"stacks": (5, 5), "physical_damage": (4, 4),
                       "physical_defense": (3, 3)},
             implicit={"VIT": {1: (8, 15)}},
             extra={"mark_type": "aggression"}, level=34),
    BaseItem("Mark of Aggression (Beating) II", "subweapon:mark",
             inherent={"stacks": (5, 5), "physical_damage": (5, 5),
                       "physical_defense": (3, 3)},
             implicit={"VIT": {1: (10, 18)}},
             extra={"mark_type": "aggression"}, level=40),
    BaseItem("Mark of Aggression (Power)", "subweapon:mark",
             inherent={"stacks": (5, 5), "physical_damage": (8, 8),
                       "physical_defense": (1, 1)},
             implicit={"STR": {1: (15, 20)}, "physical_damage_percent": {1: (3, 5)}},
             extra={"mark_type": "aggression"}, level=50),
    BaseItem("Mark of Aggression (Durability)", "subweapon:mark",
             inherent={"stacks": (5, 5), "physical_damage": (2, 2),
                       "physical_defense": (7, 7)},
             implicit={"VIT": {1: (15, 20)}, "physical_defense_percent": {1: (3, 5)}},
             extra={"mark_type": "aggression"}, level=50),
    BaseItem("Mark of the Turtle (Trace) I", "subweapon:mark",
             inherent={"stacks": (5, 5), "physical_defense": (1, 1),
                       "magical_defense": (1, 1)},
             implicit={"VIT": {1: (2, 5)}},
             extra={"mark_type": "turtle"}, level=1),
    BaseItem("Mark of the Turtle (Trace) II", "subweapon:mark",
             inherent={"stacks": (5, 5), "physical_defense": (2, 2),
                       "magical_defense": (1, 1)},
             implicit={"VIT": {1: (3, 8)}},
             extra={"mark_type": "turtle"}, level=8),
    BaseItem("Mark of the Turtle (Faint) I", "subweapon:mark",
             inherent={"stacks": (5, 5), "physical_defense": (2, 2),
                       "magical_defense": (2, 2)},
             implicit={"VIT": {1: (5, 10)}},
             extra={"mark_type": "turtle"}, level=18),
    BaseItem("Mark of the Turtle (Faint) II", "subweapon:mark",
             inherent={"stacks": (5, 5), "physical_defense": (3, 3),
                       "magical_defense": (2, 2)},
             implicit={"VIT": {1: (8, 15)}},
             extra={"mark_type": "turtle"}, level=27),
    BaseItem("Mark of the Turtle (Beating) I", "subweapon:mark",
             inherent={"stacks": (5, 5), "physical_defense": (3, 3),
                       "magical_defense": (3, 3)},
             implicit={"VIT": {1: (12, 18)}},
             extra={"mark_type": "turtle"}, level=35),
    BaseItem("Mark of the Turtle (Beating) II", "subweapon:mark",
             inherent={"stacks": (5, 5), "physical_defense": (4, 4),
                       "magical_defense": (4, 4)},
             implicit={"VIT": {1: (15, 20)}},
             extra={"mark_type": "turtle"}, level=41),
    BaseItem("Mark of the Turtle (Unmoving)", "subweapon:mark",
             inherent={"stacks": (10, 10), "physical_defense": (2, 2),
                       "magical_defense": (2, 2)},
             implicit={"VIT": {1: (30, 40)}},
             extra={"mark_type": "turtle"}, level=50),
    BaseItem("Mark of the Turtle (Quick)", "subweapon:mark",
             inherent={"stacks": (3, 3), "physical_defense": (10, 10),
                       "magical_defense": (10, 10)},
             implicit={"AGI": {1: (10, 15)}},
             extra={"mark_type": "turtle"}, level=55),
    BaseItem("Mark of the Nimble (Trace) I", "subweapon:mark",
             inherent={"movement": (1, 1), "physical_defense": (-10, -10),
                       "magical_defense": (-10, -10)},
             implicit={"AGI": {1: (5, 10)}},
             extra={"mark_type": "nimble"}, level=1),
    BaseItem("Mark of the Nimble (Trace) II", "subweapon:mark",
             inherent={"movement": (1, 1), "physical_defense": (-15, -15),
                       "magical_defense": (-15, -15)},
             implicit={"AGI": {1: (10, 15)}},
             extra={"mark_type": "nimble"}, level=8),
    BaseItem("Mark of the Nimble (Faint) I", "subweapon:mark",
             inherent={"movement": (2, 2), "physical_defense": (-25, -25),
                       "magical_defense": (-25, -25)},
             implicit={"AGI": {1: (20, 25)}},
             extra={"mark_type": "nimble"}, level=16),
    BaseItem("Mark of the Nimble (Faint) II", "subweapon:mark",
             inherent={"movement": (2, 2), "physical_defense": (-30, -30),
                       "magical_defense": (-30, -30)},
             implicit={"AGI": {1: (30, 40)}},
             extra={"mark_type": "nimble"}, level=24),
    BaseItem("Mark of the Nimble (Beating) I", "subweapon:mark",
             inherent={"movement": (3, 3), "physical_defense": (-50, -50),
                       "magical_defense": (-50, -50)},
             implicit={"AGI": {1: (50, 60)}},
             extra={"mark_type": "nimble"}, level=38),
    BaseItem("Mark of the Nimble (Beating) II", "subweapon:mark",
             inherent={"movement": (3, 3), "physical_defense": (-60, -60),
                       "magical_defense": (-60, -60)},
             implicit={"AGI": {1: (70, 85)}},
             extra={"mark_type": "nimble"}, level=47),
    BaseItem("Mark of the Nimble (Agility)", "subweapon:mark",
             inherent={"movement": (2, 2), "physical_defense": (-75, -75),
                       "magical_defense": (-75, -75)},
             implicit={"AGI": {1: (100, 130)}},
             extra={"mark_type": "nimble"}, level=56),
    BaseItem("Mark of the Nimble (Movement)", "subweapon:mark",
             inherent={"movement": (4, 4), "physical_defense": (-90, -90),
                       "magical_defense": (-90, -90)},
             implicit={"AGI": {1: (40, 60)}},
             extra={"mark_type": "nimble"}, level=58),
    # --- Subweapons: quivers (Inherent: ATK to Bow; bow only) --------------
    BaseItem("Leather Quiver", "subweapon:quiver",
             inherent={"attack": (5, 10)},
             implicit={"VIT": {1: (4, 8)}},
             requirements={1: {"DEX": 20}}, level=1),
    BaseItem("Junassi Quiver", "subweapon:quiver",
             inherent={"attack": (10, 14)},
             implicit={"barrage_cap_bonus": {1: (1, 1)}},
             requirements={1: {"DEX": 45}}, level=12),
    BaseItem("Nikalium Quiver", "subweapon:quiver",
             inherent={"attack": (20, 32)},
             implicit={"barrage_cap_bonus": {1: (1, 1)}, "mp": {1: (20, 30)}},
             requirements={1: {"DEX": 70}}, level=28),
    BaseItem("Blazing Quiver", "subweapon:quiver",
             inherent={"attack": (15, 20)},
             implicit={"barrage_cap_bonus": {1: (1, 1)}},
             requirements={1: {"DEX": 60, "INT": 40}}, level=32, extra={"element": "fire"}),
    BaseItem("Windy Quiver", "subweapon:quiver",
             inherent={"attack": (15, 20)},
             implicit={"barrage_cap_bonus": {1: (1, 1)}},
             requirements={1: {"DEX": 60, "INT": 40}}, level=32, extra={"element": "wind"}),
    BaseItem("Splashing Quiver", "subweapon:quiver",
             inherent={"attack": (15, 20)},
             implicit={"barrage_cap_bonus": {1: (1, 1)}},
             requirements={1: {"DEX": 60, "INT": 40}}, level=32, extra={"element": "water"}),
    BaseItem("Stony Quiver", "subweapon:quiver",
             inherent={"attack": (15, 20)},
             implicit={"barrage_cap_bonus": {1: (1, 1)}},
             requirements={1: {"DEX": 60, "INT": 40}}, level=32, extra={"element": "earth"}),
    BaseItem("Vantanium Quiver", "subweapon:quiver",
             inherent={"attack": (30, 45)},
             implicit={"barrage_cap_bonus": {1: (2, 2)}},
             requirements={1: {"DEX": 100}}, level=40),
    BaseItem("Sama's Quiver", "subweapon:quiver",
             inherent={"attack": (10, 15)},
             implicit={"barrage_gain_bonus": {1: (1, 1)}, "barrage_cap_bonus": {1: (4, 4)}, "barrage_save_bonus": {1: (1, 1)}},
             requirements={1: {"DEX": 120}}, level=56),
    BaseItem("Fortima-Mythril-Vantanium Mix Alloy Quiver", "subweapon:quiver",
             inherent={"attack": (50, 70)},
             implicit={"barrage_cap_bonus": {1: (2, 2)}, "barrage_save_bonus": {1: (1, 1)}, "movement": {1: (-1, -1)}},
             requirements={1: {"DEX": 150}}, level=60),
    # --- Weapons (character level 30) -----------------------------------
    BaseItem("Iron Sword", "weapon:sword",
             inherent={"attack": (15, 20)},
             implicit={"cleave": {1: (0, 1)}},
             requirements={1: {"STR": 25}}, level=1),
    BaseItem("Ianium Sword", "weapon:sword",
             inherent={"attack": (24, 32)},
             implicit={"cleave": {1: (0, 1)}, "VIT": {1: (5, 10)}},
             requirements={1: {"STR": 40}}, level=12),
    BaseItem("Disanium Sword", "weapon:sword",
             inherent={"attack": (28, 40)},
             implicit={"cleave": {1: (1, 2)}, "AGI": {1: (10, 15)}},
             requirements={1: {"STR": 65}}, level=24),
    BaseItem("Vantanium Sword", "weapon:sword",
             inherent={"attack": (45, 60)},
             implicit={"cleave": {1: (1, 2)}, "AGI": {1: (15, 25)}},
             requirements={1: {"STR": 90}}, level=36),
    BaseItem("Rieva's Ring Sword", "weapon:sword",
             inherent={"attack": (50, 60)},
             implicit={"cleave": {1: (1, 3)}, "crit_damage": {1: (50, 50)}},
             requirements={1: {"STR": 90, "DEX": 40}}, level=47),
    BaseItem("Nikalium-Vantanium Conduit Sword", "weapon:sword",
             inherent={"attack": (10, 10)},
             implicit={"cleave": {1: (1, 2)}, "conduit": {1: (20, 20)}},
             requirements={1: {"STR": 60, "INT": 100}}, level=55),
    BaseItem("Rieva's Cursed Sword", "weapon:sword",
             inherent={"attack": (20, 25)},
             implicit={"cleave": {1: (2, 3)}, "poison": {1: (20, 30)}, "armor_break": {1: (20, 30)}, "shatter": {1: (20, 30)}},
             requirements={1: {"STR": 60, "DEX": 60, "INT": 60}}, level=66),
    BaseItem("Fortima Alloy Greatsword", "weapon:sword",
             inherent={"attack": (140, 180)},
             implicit={"cleave": {1: (1, 2)}, "movement": {1: (-4, -4)}, "extra_attack": {1: (-10, -5)}},
             requirements={1: {"STR": 250}}, level=72),
    BaseItem("Sword of the Hero(Replica)", "weapon:sword",
             inherent={"attack": (100, 110)},
             implicit={"cleave": {1: (2, 4)}, "heros_power_fake": {1: (1, 1)}},
             requirements={1: {"STR": 140, "INT": 60}}, level=85),
    BaseItem("Greatsword", "weapon:sword",          # revamped 2026-12-20
             inherent={"attack": (70, 90)},
             implicit={"cleave": {1: (2, 4)}, "extra_attack": {1: (-10, -5)}},
             requirements={1: {"STR": 150}}, level=45),
    BaseItem("Wooden Bow", "weapon:bow",
             inherent={"attack": (10, 15)},
             implicit={"physical_damage_percent": {1: (1, 2)}},
             requirements={1: {"DEX": 40}}, level=1),
    BaseItem("Junassi Bow", "weapon:bow",
             inherent={"attack": (18, 27)},
             implicit={"VIT": {1: (10, 15)}},
             requirements={1: {"DEX": 60}}, level=18),
    BaseItem("Silverbark Bow", "weapon:bow",
             inherent={"attack": (15, 20)},
             implicit={"mp": {1: (50, 80)}},
             requirements={1: {"INT": 60, "DEX": 40}}, level=21, extra={"damage_type": "magical"}),
    BaseItem("Disanium Bow", "weapon:bow",
             inherent={"attack": (26, 35)},
             implicit={"AGI": {1: (20, 25)}},
             requirements={1: {"DEX": 80}}, level=29),
    BaseItem("Vantanium Bow", "weapon:bow",
             inherent={"attack": (40, 48)},
             implicit={"AGI": {1: (30, 35)}, "barrage_cap_bonus": {1: (1, 1)}},
             requirements={1: {"DEX": 100}}, level=36),
    BaseItem("Black Hail Bow", "weapon:bow",
             inherent={"attack": (30, 40)},
             implicit={"barrage_cap_bonus": {1: (2, 2)}},
             requirements={1: {"INT": 80, "DEX": 45}}, level=37, extra={"damage_type": "magical"}),
    BaseItem("Bardainn's Bow", "weapon:bow",
             inherent={"attack": (50, 60)},
             implicit={"mp": {1: (80, 120)}},
             requirements={1: {"INT": 100, "DEX": 50}}, level=48, extra={"damage_type": "magical"}),
    BaseItem("Star Shooter", "weapon:bow",
             inherent={"attack": (80, 90)},
             implicit={"barrage_cap_bonus": {1: (3, 3)}, "barrage_gain_bonus": {1: (1, 1)}},
             requirements={1: {"INT": 110, "DEX": 70}}, level=66, extra={"damage_type": "magical"}),
    BaseItem("Fortima Alloy Shooter", "weapon:bow",
             inherent={"attack": (100, 110)},
             implicit={"movement": {1: (-1, -1)}, "extra_attack": {1: (-4, -2)}, "barrage_cap_bonus": {1: (-1, -1)}, "barrage_save_bonus": {1: (1, 1)}},
             requirements={1: {"STR": 100, "DEX": 100}}, level=72),
    BaseItem("Sama's Bow", "weapon:bow",
             inherent={"attack": (75, 80)},
             implicit={"barrage_cap_bonus": {1: (4, 4)}, "barrage_save_bonus": {1: (1, 1)}, "barrage_gain_bonus": {1: (1, 1)}},
             requirements={1: {"DEX": 200, "INT": 100}}, level=85, extra={"damage_type": BOTH_DAMAGE_TYPES}),
    BaseItem("Iron Spear", "weapon:spear",
             inherent={"attack": (7, 10)},
             implicit={"extra_attack": {1: (0, 1)}},
             requirements={1: {"DEX": 20, "STR": 10}}, level=1),
    BaseItem("Disanium Spear", "weapon:spear",
             inherent={"attack": (14, 18)},
             implicit={"extra_attack": {1: (0, 1)}, "AGI": {1: (5, 10)}},
             requirements={1: {"DEX": 30, "STR": 15}}, level=14),
    BaseItem("Bone Spear", "weapon:spear",
             inherent={"attack": (16, 22)},
             implicit={"extra_attack": {1: (1, 2)}, "armor_break": {1: (5, 10)}},
             requirements={1: {"DEX": 40, "STR": 30}}, level=25),
    BaseItem("Vantanium Spear", "weapon:spear",
             inherent={"attack": (25, 34)},
             implicit={"extra_attack": {1: (1, 2)}, "AGI": {1: (20, 30)}},
             requirements={1: {"DEX": 60, "STR": 30}}, level=36),
    BaseItem("Spear of Vitality", "weapon:spear",
             inherent={"attack": (10, 15)},
             implicit={"VIT": {1: (50, 60)}, "hp": {1: (40, 60)}, "extra_attack": {1: (1, 2)}},
             requirements={1: {"STR": 60, "DEX": 40}}, level=38),
    BaseItem("Rieva's Puncturing Spear", "weapon:spear",
             inherent={"attack": (24, 38)},
             implicit={"extra_attack": {1: (2, 3)}, "physical_defense_ignore": {1: (10, 10)}},
             requirements={1: {"DEX": 80, "STR": 60}}, level=54),
    BaseItem("Ianium-Vantanium Explosive Spear", "weapon:spear",
             inherent={"attack": (70, 80)},
             implicit={"explosive_attacks": {1: (1, 1)}, "extra_attack": {1: (2, 3)}},
             requirements={1: {"DEX": 100, "STR": 50, "INT": 1}}, level=67),
    BaseItem("Heaven-Piercing Spear", "weapon:spear",
             inherent={"attack": (50, 75)},
             implicit={"physical_defense_ignore": {1: (25, 25)}, "extra_attack": {1: (3, 5)}},
             requirements={1: {"DEX": 120, "STR": 60}}, level=80),
    BaseItem("Bloody Self", "weapon:spear",
             inherent={"attack": (20, 25)},
             implicit={"blood_sacrifice": {1: (1, 1)}, "extra_attack": {1: (2, 3)}},
             requirements={1: {"DEX": 150, "INT": 100}}, level=85),
    BaseItem("Shining Spear", "weapon:spear",       # revamped 2026-12-20
             inherent={"attack": (45, 55)},
             implicit={"crit_rate": {1: (15, 20)}, "extra_attack": {1: (2, 3)}},
             requirements={1: {"DEX": 70, "STR": 70}}, level=56),
    BaseItem("Iron Axe", "weapon:axe",
             inherent={"attack": (30, 35)},
             implicit={"physical_damage_percent": {1: (1, 2)}},
             requirements={1: {"STR": 40}}, level=1),
    BaseItem("Disanium Axe", "weapon:axe",
             inherent={"attack": (40, 50)},
             implicit={"AGI": {1: (15, 25)}},
             requirements={1: {"STR": 60}}, level=14),
    BaseItem("Vantanium Axe", "weapon:axe",
             inherent={"attack": (65, 75)},
             implicit={"AGI": {1: (20, 30)}},
             requirements={1: {"STR": 85}}, level=28),
    BaseItem("Fortima Alloy Axe", "weapon:axe",
             inherent={"attack": (80, 100)},
             implicit={"VIT": {1: (30, 50)}, "physical_defense_percent": {1: (2, 5)}},
             requirements={1: {"STR": 150}}, level=39),
    BaseItem("The Big Hitter", "weapon:axe",
             inherent={"attack": (70, 90)},
             implicit={"extra_attack": {1: (2, 5)}},
             requirements={1: {"STR": 160, "DEX": 30}}, level=48),
    BaseItem("Crushing Axe", "weapon:axe",          # revamped 2026-12-21
             inherent={"attack": (110, 130)},
             implicit={"armor_break": {1: (40, 60)}},
             requirements={1: {"STR": 200}}, level=54),
    BaseItem("Nikalium-Vantanium Ianium-Tipped Boosted Axe", "weapon:axe",
             inherent={"attack": (50, 60)},
             implicit={"conduit_booster": {1: (1, 1)}},
             requirements={1: {"STR": 120, "INT": 80}}, level=75),
    BaseItem("Caera's Butchering Axe", "weapon:axe",
             inherent={"attack": (130, 150)},
             implicit={"finisher": {1: (5, 5)}, "finisher_threshold": {1: (5, 5)}},
             requirements={1: {"STR": 240}}, level=77),
    BaseItem("Earth Splitter", "weapon:axe",
             inherent={"attack": (160, 180)},
             implicit={"movement": {1: (-1, -1)}, "heavy_hitter_bonus": {1: (30, 50)}},
             requirements={1: {"STR": 300}}, level=80),
    BaseItem("Rieva's Mythical Axe", "weapon:axe",
             inherent={"attack": (120, 150)},
             implicit={"extra_attack": {1: (2, 5)}, "heavy_hitter_bonus": {1: (20, 40)}, "physical_defense_ignore": {1: (10, 10)}, "STR_percent": {1: (10, 15)}},
             requirements={1: {"STR": 280}}, level=85),
    BaseItem("Wooden Staff", "weapon:staff",
             inherent={"attack": (10, 15)},
             implicit={"mp": {1: (10, 15)}},
             requirements={1: {"INT": 30}}, level=1,
             extra={"element": RANDOM_ELEMENT}),
    BaseItem("Apprentice Staff", "weapon:staff",
             inherent={"attack": (20, 26)},
             implicit={"mp": {1: (20, 40)}},
             requirements={1: {"INT": 50}}, level=15,
             extra={"element": RANDOM_ELEMENT}),
    BaseItem("Student Staff", "weapon:staff",
             inherent={"attack": (30, 38)},
             implicit={"mp": {1: (50, 60)}},
             requirements={1: {"INT": 70}}, level=28,
             extra={"element": RANDOM_ELEMENT}),
    BaseItem("Instructor Staff", "weapon:staff",
             inherent={"attack": (40, 55)},
             implicit={"mp": {1: (80, 100)}},
             requirements={1: {"INT": 100}}, level=39,
             extra={"element": RANDOM_ELEMENT}),
    BaseItem("Tidal Wave Staff", "weapon:staff",
             inherent={"attack": (40, 50)},
             implicit={"hp": {1: (50, 100)}},
             requirements={1: {"INT": 70, "STR": 40}}, level=44,
             extra={"element": "water", "innate_spell": "Tidal Wave"}),
    BaseItem("Soaring Staff", "weapon:staff",       # revamped 2026-12-21
             inherent={"attack": (40, 55)},
             implicit={"movement": {1: (1, 1)}, "AGI": {1: (20, 35)}},
             requirements={1: {"INT": 90, "DEX": 50}}, level=45,
             extra={"element": "wind", "innate_spell": "Soar"}),
    BaseItem("Black Flame Staff", "weapon:staff",
             inherent={"attack": (50, 70)},
             implicit={"fire_spell_damage_percent": {1: (30, 50)}},
             requirements={1: {"INT": 110, "DEX": 40}}, level=48,
             extra={"element": "fire", "innate_spell": "Black Flame"}),
    BaseItem("Boulder Crush Staff", "weapon:staff",
             inherent={"attack": (60, 80)},
             implicit={"VIT": {1: (20, 50)}},
             requirements={1: {"INT": 100, "STR": 70}}, level=51,
             extra={"element": "earth", "innate_spell": "Boulder Crush"}),
    BaseItem("Mana Conduit", "weapon:staff",
             inherent={"attack": (120, 130)},
             implicit={"mp": {1: (300, 400)}, "hp_percent": {1: (-10, -10)}},
             requirements={1: {"INT": 200}}, level=78,
             extra={"element": RANDOM_ELEMENT}),
    BaseItem("Rainbow Staff", "weapon:staff",
             inherent={"attack": (100, 110)},
             implicit={"all_attributes": {1: (30, 40)}},
             requirements={1: {"INT": 250}}, level=85,
             extra={"element": ALL_ELEMENTS}),
]


# A Bundle only gives a base whose Level is within this of the Bundle's.
BUNDLE_LEVEL_WINDOW = 10


# --- Playtest 1 rule (designer, 2026-12-20) -----------------------------------
# Bundles stop at level 50 (+-10 window = Level 60), so for playtest 1:
# Level 61-69 bases drop as if Level 60 (equipping still needs the real
# Level); Level 70+ bases never come from Bundles - they go into the
# Dungeon Reward Chest (floor 100's final reward; how it picks is still
# undesigned). Remove once Area Levels go higher.
PLAYTEST_1_DROP_LEVEL = 60
PLAYTEST_1_CHEST_LEVEL = 70
# Never from Bundles and not in the chest either.
PLAYTEST_1_OTHER_SOURCE = {
    "Demon Lord's Ring(Replica)": "bought with one Demon Lord's Token (shop, later)",
}


def _apply_playtest_1_rule(bases):
    for b in bases:
        if b.name in PLAYTEST_1_OTHER_SOURCE:
            b.in_bundles = False
        elif b.level >= PLAYTEST_1_CHEST_LEVEL:
            b.in_bundles = False
        elif b.level > PLAYTEST_1_DROP_LEVEL:
            b.bundle_level = PLAYTEST_1_DROP_LEVEL


_apply_playtest_1_rule(BASE_ITEMS)
DUNGEON_REWARD_CHEST_POOL = tuple(b.name for b in BASE_ITEMS
                                  if b.level >= PLAYTEST_1_CHEST_LEVEL
                                  and b.name not in PLAYTEST_1_OTHER_SOURCE)


# A new party: the player picks a weapon type per character and gets this
# Level 1 weapon, Normal, +0. Nothing else, no gold (designer, 2026-12-26).
STARTING_WEAPONS = {"sword": "Iron Sword", "bow": "Wooden Bow", "spear": "Iron Spear",
                    "axe": "Iron Axe", "staff": "Wooden Staff"}


def starting_weapon(weapon_type, rng=random):
    base = next(b for b in BASE_ITEMS if b.name == STARTING_WEAPONS[weapon_type])
    return base.create(1, "normal", 1, rng)


def bases_for(kind, level=None, bases=None):
    """Base items of this Bundle slot whose Level is within +-10 of the
    Bundle's level (any Level when level is None)."""
    return [b for b in (BASE_ITEMS if bases is None else bases)
            if b.kind == kind and b.in_bundles and (level is None
                                   or abs(b.bundle_level - level) <= BUNDLE_LEVEL_WINDOW)]


def pick_base(kind, level=None, rng=random, bases=None):
    """Even odds among the bases that fit (DRAFT)."""
    options = bases_for(kind, level, bases)
    if not options:
        raise ValueError("No {} base item near level {}.".format(kind, level))
    return rng.choice(options)


def wearable_bases(party, kinds, bases=None):
    """Level 1 bases of these slots that someone in the party can put on now,
    for a starting Bundle. No main weapons."""
    found = []
    clones = [copy.deepcopy(m) for m in party]
    for b in (BASE_ITEMS if bases is None else bases):
        if b.kind not in kinds or b.kind == "weapon" or not b.in_bundles or b.bundle_level != 1:
            continue
        item = b.create(1, "normal", 1, random.Random(0))
        for m in clones:
            worn = dict(m.equipment)
            try:
                m.equip(item)
                unmet = m.unmet_requirements()
                fits = not any(i is item and slot in unmet for slot, i in m.equipment.items())
            except ValueError:
                fits = False
            m.equipment.update(worn)
            m.close_sheet()
            if fits:
                found.append(b)
                break
    return found


def nearest_bases(kinds, level, bases=None):
    """Fallback when no slot has a base in the window: the bases of these
    slots with the closest Level, outside the window."""
    pool = [b for b in (BASE_ITEMS if bases is None else bases)
            if b.kind in kinds and b.in_bundles]
    if not pool:
        return []
    best = min(abs(b.bundle_level - level) for b in pool)
    return [b for b in pool if abs(b.bundle_level - level) == best]
