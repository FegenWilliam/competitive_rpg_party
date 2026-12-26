"""Equipment and requirements.

Every piece of gear can require STR (weight), INT (complexity) and/or DEX
(handling). Requirements are raw attribute values checked per item:
an item with STR 40 needs 40 STR.

Gear you don't meet the requirements for can still be equipped, but the
party can't enter a dungeon until it's fixed (or that member stays home).
The check happens at the dungeon door, and attribute bonuses from gear
count toward it.
"""

from .attributes import STATS
from .battlefield import WEAPON_RANGE
from .constants import ATTRIBUTES, SUBWEAPON_TYPES, WEAPON_TYPES
from .weapon_mechanics import BASE_BARRAGE_CAP, BASE_BARRAGE_GAIN, BASE_BARRAGE_SAVE

REQUIREMENT_ATTRIBUTES = ("STR", "INT", "DEX")

# Requirements that can be met with either attribute - the character's
# higher one counts. Daggers use "STR/DEX".
EITHER_REQUIREMENTS = {"STR/DEX": ("STR", "DEX")}
REQUIREMENT_NAMES = {"STR": "weight", "INT": "complexity", "DEX": "handling"}

# Which requirements each weapon type may have. The old split per weapon
# type (axe STR only, staff INT only...) was dropped 2026-12-18: every
# weapon can require any of STR / INT / DEX, set per base item.
WEAPON_REQUIREMENTS = dict((w, REQUIREMENT_ATTRIBUTES) for w in WEAPON_TYPES)

# Which equipment slots an item kind can go in.
SLOTS_FOR_KIND = {
    "weapon": ("weapon",),
    "subweapon": ("subweapon",),
    "helmet": ("helmet",),
    "body_armor": ("body_armor",),
    "gloves": ("gloves",),
    "boots": ("boots",),
    "belt": ("belt",),
    "pants": ("pants",),
    "ring": ("ring_1", "ring_2"),
    "amulet": ("amulet",),
}


# What each armor slot is for (design intent; mostly defense stat sticks and
# mod containers). Accessories get special mods only they can have (later).
SLOT_ROLES = {
    "body_armor": "most of your defenses",
    "pants": "2nd best source of defense",
    "gloves": "extra attack bonuses as a base on most gloves",
    "boots": "main source of movement",
    "helmet": "has some special mods (later)",
    "belt": "accessory: utility, special accessory-only mods, less defense",
    "ring": "accessory: utility, special accessory-only mods, less defense",
    "amulet": "accessory: utility, special accessory-only mods, less defense",
}
ACCESSORY_KINDS = ("belt", "ring", "amulet")

# Every item has two lines on top (2026-12-18):
# - Inherent: the stat its slot type has; the one enhancement buffs.
#   Weapons: PATK or MATK (their ATK and damage type). Armor: PDEF, MDEF
#   or both (hybrid: weaker on each). Belt: any one stat. Boots: Movement.
#   Amulet: one attribute. Rings: none (mod carriers). Subweapons: dagger
#   ATK, quiver ATK to the bow, orb MP / MDEF, marks their stacks / Nimble.
# - Implicit: what the base item type adds, separate from the inherent
#   (an armor with EVA, boots with Extra Attack...). One per item (2+ is a
#   future plan). Improved only by a planned crystal, not by enhancement.
INHERENT_STATS = {
    "helmet": ("physical_defense", "magical_defense"),
    "body_armor": ("physical_defense", "magical_defense"),
    "gloves": ("physical_defense", "magical_defense"),
    "pants": ("physical_defense", "magical_defense"),
    # Belts are special (2026-12-20): no fixed inherent - any one stat or
    # attribute (almost a second implicit). Set after STATS is known.
    "belt": (),
    "boots": ("movement",),
    "amulet": ATTRIBUTES + ("all_attributes",),   # one attribute, or all 6 (one roll)
    "ring": (),
}
ALL_ATTRIBUTES = "all_attributes"
# How many inherent stats a kind can have at most (armor: both = hybrid).
INHERENT_MAX = {"amulet": 1, "boots": 1}   # belts: their first line can hold several

# One implicit is one line, but the line can hold several stats: an upside
# with a downside to balance it (Greatsword: +Cleave, -Extra Attack).
# Implicits that aren't plain stats or attributes. exp / gold / loot work
# like Floor Trial rewards (% more); the rest are %.
SPECIAL_IMPLICITS = ("exp", "gold", "loot", "hp_percent", "mp_percent",
                     "damage_percent", "physical_defense_percent",
                     "magical_defense_percent", "weapon_mastery_exp",
                     "element_mastery_exp", "all_attributes")
# Global +% PDEF / MDEF (Plate Armor): % of the character's total PDEF /
# MDEF. Not the +% PDEF / MDEF mods, which buff only that item's inherent.
GLOBAL_DEFENSE_PERCENT_IMPLICITS = {"physical_defense_percent": "physical_defense",
                                    "magical_defense_percent": "magical_defense"}
MAX_IMPLICITS = 1           # lines (2+ is a future plan)
# Implicits that change a weapon's own field instead of a stat.
IMPLICIT_FIELDS = ("cleave",)
# +% of an attribute (Ring of Strength: +10% STR): the character's total
# of that attribute (points + every flat gear bonus) x (100 + %), rounded
# down. Counts toward requirements like other attribute bonuses.
ATTRIBUTE_PERCENT_IMPLICITS = dict((a + "_percent", a) for a in ATTRIBUTES)
# Gold and loot implicits count for the whole party; exp is personal (only
# Floor Trials give the party exp).
PARTY_IMPLICITS = ("gold", "loot")


def check_implicits(implicits):
    """implicits: {key: value} - one implicit line (its stats)."""
    for key in implicits:
        if (key not in SPECIAL_IMPLICITS and key not in ATTRIBUTES and key not in STATS
                and key not in EFFECTS and key not in IMPLICIT_FIELDS
                and key not in ATTRIBUTE_PERCENT_IMPLICITS):
            raise ValueError("Unknown implicit: {}".format(key))


def check_inherent(kind, inherent):
    allowed = (tuple(STATS) + tuple(ATTRIBUTES) + tuple(EFFECTS) if kind == "belt"
               else INHERENT_STATS.get(kind, ()))
    for key in inherent:
        if key not in allowed:
            raise ValueError("A {} can't have {} as its inherent.".format(kind, key))
    if len(inherent) > INHERENT_MAX.get(kind, len(allowed)):
        raise ValueError("A {} has one inherent stat.".format(kind))


# Unique items (rarity "unique") are also what used to be called Rare
# Special: they only drop as rare loot and can never be starting gear.


# What a skill modifier can change. Stored and saved; the battle loop
# applies them (e.g. Swirling Staff's MDEF debuff on Gale).
SKILL_MOD_TARGETS = ("innate_spell",)

# Effect mods: rules written on an item rather than a plain bonus.
# {effect name: what its value means}
EFFECTS = {
    "max_barrage_gain": "barrage gain can't go above this (e.g. 1)",
    "set_quiver_element": "the equipped quiver's element becomes this",
    "elven_bonus_damage": "Elven damage deals bonus magical damage equal to "
                          "this % of ATK, weapon ATK included (damage.elven_bonus_damage)",
    "defense_bypass": "attacks from this weapon ignore this much physical "
                      "and magical defense",
    "magical_damage_to_attack": "this weapon's ATK gains this % of Magical Damage",
    "barrage_cap_bonus": "+this Max Barrage Stack (barrage cap)",
    "barrage_gain_bonus": "+this Barrage Gain (bows)",
    "barrage_save_bonus": "+this Barrage Save (bows)",
    "cleave_bonus": "+this Cleave (swords)",
    # Combat effects - stored, applied once combat exists.
    "armor_break": "every hit reduces the enemy's physical defense by this, "
                   "stacking; every stack comes off at the end of the Cycle",
    "shatter": "Armor Break for MDEF: every hit reduces the enemy's magical "
               "defense by this, stacking; every stack comes off at Cycle End",
    "finisher": "a hit that leaves an enemy (bosses too) at or below this % "
                "of its max HP kills it (battle.finisher)",
    "lords_presence": "Lord's Presence (Demon Lord's Ring): at Cycle Start, stuns 1 "
                      "random enemy anywhere for the Cycle (battle.lords_presence)",
    "vengeance_parry": "Vengeance Parry (Caera's Ring): an always-up Parry Stance "
                       "against every attack, paid in HP (battle.vengeance_parry)",
    "immortality": "Immortality: fatal damage leaves the wearer at 1 HP and it can't "
                   "die for the rest of the Cycle; cooldown 1 floor (battle.immortality)",
    "bloodthirst": "Bloodthirst: locked to the Aggressive strategy; every kill this "
                   "run: +1% Damage and -2 max HP, up to 250 stacks (battle.bloodthirst)",
    "unmovable": "Unmovable: immune to knockback",
    "magical_suppression": "Magical Suppression: immune to magical damage, takes 200% "
                           "more physical damage (damage.suppress)",
    "physical_suppression": "Physical Suppression: immune to physical damage, takes 200% "
                            "more magical damage (damage.suppress)",
    "all_equipping": "All-Equipping: ignore the STR / DEX / INT requirements of all gear "
                     "while equipped (Character.unmet_requirements)",
    "over_limit": "Over-Limit: this item can be enhanced to +200 (enhancement.max_enhancement)",
    "dual_suppression": "Dual Suppression: immune to physical and magical damage",
    "explosive_attacks": "Explosive Attacks: each hit also deals 25% of the damage dealt "
                         "as physical damage to the target and the attacker",
    "blood_sacrifice": "Blood Sacrifice: give up a chosen % of max HP for the run, the "
                       "weapon gets +5% of its PATK per 1%",
    "finisher_threshold": "+this % to the Finisher threshold (needs Finisher)",
    "conduit_booster": "Conduit-Booster: each attack spends MP from a chosen range "
                       "for +1% Heavy Hitter Bonus per 2 MP (battle.conduit_booster)",
    "conduit": "Conduit N: takes MP at Cycle Start for 3 Cycles of PATK (rules pending)",
    "heros_power_fake": "Hero's Power (Fake): +10-20 to all attributes for the whole "
                        "party, rolled once per Cycle (rules pending)",
    "worlds_time": "The World's Time: the wearer dies after 3 Cycles (checked at its Turn "
                   "End, every battle) and can't be revived (battle.worlds_time)",
    "thorns": "this % of the damage taken (after defense) is dealt back to "
              "the attacker as true damage, melee attacks only (battle.thorns)",
    "poison": "deal this much true damage at the start of the enemy's "
                      "turn (damage over time can't be defended)",
    # Innate spell rules (skills.skill_mp_cost / skill_damage).
    "innate_spell_mp_cost": "the innate spell costs this % of its MP (50 = half)",
    "innate_spell_damage": "the innate spell deals this % damage (200 = double)",
    "innate_spell_ignores_defense": "the innate spell ignores enemy defense (true)",
    "after_innate_spell_gain": "gain these after using the innate spell, "
                               "e.g. {\"INT\": 100} or {\"magical_defense\": 250}",
    "only_element_spells": "spells of any other element are disabled (e.g. \"fire\")",
}


class Modifier(object):
    """One filled modifier slot.

    Character mods: a bonus to an attribute (STR...) or a stat
    (extra_attack, hp...). Modifier("extra_attack", 2) = +2 Extra Attack.

    Skill mods (applies_to="innate_spell"): change what a skill does to its
    target. Modifier("magical_defense", -10, applies_to="innate_spell") =
    "Innate Spell reduces Magical Defense of the target by 10". They don't
    change the character's own stats.

    level: the mod's internal level. A new mod is level 1; each enhancement
    step that improves it adds 1. Every level is one step of the item's +N,
    so reforging it back to level 1 lowers +N by level - 1.

    rarity: the mod's own rarity (Mod Rarity), Normal to Legendary, at most
    one step above the item's (see max_mod_rarity). It sets the range the
    mod rolled in. A Unique item's mods are all "unique".

    gains: what each improvement added, oldest first, so an Upgrade Crystal
    can take the last level away. Items from before 2026-12-26 lack them."""

    def __init__(self, stat, value, applies_to=None, effect=None, level=1,
                 rarity="normal", gains=()):
        if effect is not None:
            if effect not in EFFECTS:
                raise ValueError("Unknown effect: {}".format(effect))
            if stat is not None or applies_to is not None:
                raise ValueError("An effect mod has no stat.")
        elif stat not in ATTRIBUTES and stat not in STATS:
            raise ValueError("Unknown attribute or stat: {}".format(stat))
        self.effect = effect
        if applies_to is not None and applies_to not in SKILL_MOD_TARGETS:
            raise ValueError("Unknown skill mod target: {}".format(applies_to))
        if level < 1:
            raise ValueError("A mod's level starts at 1.")
        if rarity not in RARITIES:
            raise ValueError("Unknown mod rarity: {}".format(rarity))
        self.rarity = rarity
        self.stat = stat
        self.value = value
        self.applies_to = applies_to
        self.level = level
        self.gains = tuple(gains)

    def improved(self, amount):
        """This mod one level higher, `amount` stronger."""
        return Modifier(self.stat, self.value + amount, self.applies_to, self.effect,
                        self.level + 1, self.rarity, self.gains + (amount,))

    def lowered(self, amount):
        """This mod one level lower, `amount` weaker."""
        return Modifier(self.stat, self.value - amount, self.applies_to, self.effect,
                        self.level - 1, self.rarity, self.gains[:-1])

    @property
    def is_skill_mod(self):
        return self.applies_to is not None

    @property
    def is_attribute(self):
        return self.stat in ATTRIBUTES and not self.is_skill_mod

    @property
    def is_stat(self):
        return self.stat in STATS and not self.is_skill_mod

    def same_kind(self, other):
        """Same mod (for enhancement: a repeat improves it). Rarity doesn't
        matter: a repeat just improves the mod that's there."""
        return ((self.stat, self.applies_to, self.effect) ==
                (other.stat, other.applies_to, other.effect))

    def to_dict(self):
        if self.effect:
            d = {"effect": self.effect, "value": self.value}
        else:
            d = {"stat": self.stat, "value": self.value}
            if self.applies_to:
                d["applies_to"] = self.applies_to
        if self.level != 1:
            d["level"] = self.level
        if self.rarity != "normal":
            d["rarity"] = self.rarity
        if self.gains:
            d["gains"] = list(self.gains)
        return d

    @classmethod
    def from_dict(cls, d):
        return cls(d.get("stat"), d["value"], d.get("applies_to"), d.get("effect"),
                   d.get("level", 1), d.get("rarity", "normal"), d.get("gains", ()))

    def __repr__(self):
        tag = " ({})".format(RARITY_LETTERS[self.rarity])
        if self.effect:
            return "{}: {}{}".format(self.effect, self.value, tag)
        if self.applies_to:
            return "{}: target {:+} {}{}".format(self.applies_to, self.value, self.stat, tag)
        return "+{} {}{}".format(self.value, self.stat, tag)


def _to_mod(m):
    if m is None or isinstance(m, Modifier):
        return m
    return Modifier.from_dict(m)


# Rarity: every rarity step adds one modifier slot.
# "unique" always has 6 slots and means no duplicates. All tomes are
# Unique; other items can be Unique too.
RARITIES = ("normal", "rare", "epic", "legendary", "unique")
# Mods show their rarity as one letter: "+12 physical_damage (R)".
RARITY_LETTERS = {"normal": "N", "rare": "R", "epic": "E", "legendary": "L",
                  "unique": "U"}
# Rarities a rolled mod can have (Unique mods only exist on Unique items).
MOD_RARITIES = ("normal", "rare", "epic", "legendary")


def max_mod_rarity(item_rarity):
    """The best Mod Rarity an item can hold: one step above its own, at most
    Legendary (Normal -> Rare, Rare -> Epic, Epic and Legendary -> Legendary).
    A Unique item's mods are all Unique."""
    if item_rarity == "unique":
        return "unique"
    return MOD_RARITIES[min(RARITIES.index(item_rarity) + 1, len(MOD_RARITIES) - 1)]


def check_mod_rarity(mod, item_rarity):
    if item_rarity == "unique":
        return
    if (mod.rarity not in MOD_RARITIES or
            RARITIES.index(mod.rarity) > RARITIES.index(max_mod_rarity(item_rarity))):
        raise ValueError("A {} item can't hold a {} mod.".format(item_rarity, mod.rarity))


BASE_MOD_SLOTS = 3   # normal: 3, rare: 4, epic: 5, legendary: 6
UNIQUE_MOD_SLOTS = 6


def mod_slots_for(rarity):
    if rarity == "unique":
        return UNIQUE_MOD_SLOTS
    return BASE_MOD_SLOTS + RARITIES.index(rarity)


def can_be_starting_gear(item):
    """Unique items only come from rare loot."""
    return not item.is_unique


class Equipment(object):
    locked = False           # by the player: can't be sold or broken down

    def __init__(self, name, kind, requirements=None, attribute_bonuses=None,
                 stat_bonuses=None, rarity="normal", mods=None, enhancement=0,
                 item_level=1, enhancement_stats=None, implicits=None,
                 inherent=None, level_requirement=1):
        if rarity not in RARITIES:
            raise ValueError("Unknown rarity: {}".format(rarity))
        slots = mod_slots_for(rarity)
        mods = [_to_mod(m) for m in (mods or [])]
        if len(mods) > slots:
            raise ValueError("A {} item has {} modifier slots.".format(rarity, slots))
        mods += [None] * (slots - len(mods))
        for m in mods:
            if m is None:
                continue
            if rarity == "unique":
                m.rarity = "unique"
            check_mod_rarity(m, rarity)
        if kind not in SLOTS_FOR_KIND:
            raise ValueError("Unknown equipment kind: {}".format(kind))
        requirements = dict(requirements or {})
        for attr in requirements:
            if attr not in REQUIREMENT_ATTRIBUTES and attr not in EITHER_REQUIREMENTS:
                raise ValueError("{} can't be a requirement.".format(attr))
        attribute_bonuses = dict(attribute_bonuses or {})
        for attr in attribute_bonuses:
            if attr not in ATTRIBUTES:
                raise ValueError("Unknown attribute: {}".format(attr))
        self.name = name
        self.kind = kind
        self.requirements = requirements
        # Character level needed to use it ("Requires: ..., Level: 30").
        if level_requirement < 1:
            raise ValueError("Level requirements start at 1.")
        self.level_requirement = level_requirement
        stat_bonuses = dict(stat_bonuses or {})
        for stat in stat_bonuses:
            if stat not in STATS:
                raise ValueError("Unknown stat: {}".format(stat))
        self.attribute_bonuses = attribute_bonuses   # e.g. {"STR": 10}
        self.stat_bonuses = stat_bonuses             # flat stats, e.g. {"mp": 200}
        self.rarity = rarity
        self.mods = mods          # one Modifier per slot, None = empty
        # Times enhanced: "Butcher's Axe+3" has enhancement 3. Each step adds
        # or improves a mod, or buffs the item (see rpg/enhancement.py).
        if enhancement < 0:
            raise ValueError("Enhancement can't be negative.")
        self.enhancement = enhancement
        # Hidden: floor section (1-20 = 1 ... 81-100 = 5) x dungeon difficulty.
        if item_level < 1:
            raise ValueError("Item level starts at 1.")
        self.item_level = item_level
        # Inherent: the slot type's stat, e.g. {"physical_defense": 30}
        # (weapons and subweapons keep theirs in their own fields).
        inherent = dict(inherent or {})
        if kind in INHERENT_STATS:
            check_inherent(kind, inherent)
        elif inherent:
            raise ValueError("Weapons and subweapons keep their inherent in their own fields.")
        self.inherent = inherent
        # Added by buff steps (to the inherent), e.g. {"physical_defense": 12}.
        enhancement_stats = dict(enhancement_stats or {})
        for stat in enhancement_stats:
            if stat not in STATS and stat not in ATTRIBUTES and stat not in inherent:
                raise ValueError("Unknown stat: {}".format(stat))
        self.enhancement_stats = enhancement_stats
        # Implicit: what the base item type adds, e.g. {"evasion": 5},
        # {"exp": 5}, {"STR": 10}. One per item.
        implicits = dict(implicits or {})
        check_implicits(implicits)
        self.implicits = implicits
        self.difficulty = 1            # the dungeon's it dropped in: its implicit's range

    def enhance_with_mod(self, mod):
        """One enhancement step that adds a mod. If the item already has a mod
        for the same stat, that mod improves instead of taking a new slot
        (+1 Extra Attack, then +1 again = +2 Extra Attack)."""
        mod = _to_mod(mod)
        for i, existing in enumerate(self.mods):
            if existing is not None and existing.same_kind(mod):
                self.improve_mod(i, mod.value)
                return
        if None not in self.mods:
            raise ValueError("No empty modifier slot left.")
        check_mod_rarity(mod, self.rarity)
        self.mods[self.mods.index(None)] = mod
        self.enhancement += 1

    def improve_mod(self, index, amount):
        """One enhancement step that improves the mod in slot `index` by
        `amount` and raises its level by 1."""
        m = self.mods[index]
        if m is None:
            raise ValueError("That modifier slot is empty.")
        self.mods[index] = m.improved(amount)
        self.enhancement += 1

    def total_implicits(self):
        """The implicit line (not buffed by enhancement)."""
        return dict(self.implicits)

    def total_inherent(self):
        """Inherent + buff steps, with +% PDEF / MDEF mods and a non-Global
        +% PDEF / MDEF implicit applied (they only buff the inherent;
        rounded down)."""
        from .attributes import ITEM_PERCENT_STATS
        total = dict(self.inherent)
        for stat, n in self.enhancement_stats.items():
            total[stat] = total.get(stat, 0) + n
        for key, stat in ITEM_PERCENT_STATS.items():
            pct = sum(m.value for m in self.mods if m is not None and m.stat == key
                      and not m.is_skill_mod) + self.total_implicits().get(key, 0)
            if pct and total.get(stat, 0) > 0:
                total[stat] = total[stat] * (100 + pct) // 100
        return total

    def enhance_stats(self, amounts):
        """One enhancement step that buffs stats, e.g. {"physical_defense": 12}."""
        for stat, n in amounts.items():
            if stat not in STATS and stat not in ATTRIBUTES and stat != ALL_ATTRIBUTES:
                raise ValueError("Unknown stat: {}".format(stat))
            self.enhancement_stats[stat] = self.enhancement_stats.get(stat, 0) + n
        self.enhancement += 1

    @property
    def display_name(self):
        """The name with its enhancement, e.g. "Butcher's Axe+3"."""
        if self.enhancement:
            return "{}+{}".format(self.name, self.enhancement)
        return self.name

    @property
    def is_unique(self):
        """Unique items exist at most once per game (see UniqueRegistry)."""
        return self.rarity == "unique"

    def total_attribute_bonuses(self):
        """attribute_bonuses plus an attribute inherent (amulets) or implicit
        plus attribute modifiers."""
        total = dict(self.attribute_bonuses)
        lines = list(self.total_inherent().items()) + list(self.total_implicits().items())
        for key, n in lines:
            if key in ATTRIBUTES:
                total[key] = total.get(key, 0) + n
            elif key == ALL_ATTRIBUTES:          # one roll, all 6 attributes
                for attr in ATTRIBUTES:
                    total[attr] = total.get(attr, 0) + n
        for m in self.mods:
            if m is not None and m.is_attribute:
                total[m.stat] = total.get(m.stat, 0) + m.value
        return total

    def total_stat_bonuses(self):
        """stat_bonuses plus the inherent (buffed, % mods applied) plus a stat
        implicit plus stat modifiers. Flat mods add to the character, not
        the inherent."""
        from .attributes import ITEM_PERCENT_STATS
        total = dict(self.stat_bonuses)
        for stat, n in self.total_inherent().items():
            if stat in STATS:
                total[stat] = total.get(stat, 0) + n
        for key, n in self.total_implicits().items():
            if key in STATS and key not in SPECIAL_IMPLICITS and key not in ITEM_PERCENT_STATS:
                total[key] = total.get(key, 0) + n
        for m in self.mods:
            if m is not None and m.is_stat and m.stat not in ITEM_PERCENT_STATS:
                total[m.stat] = total.get(m.stat, 0) + m.value
        return total

    def effects(self, name):
        """Values of every effect with this name on the item: effect mods,
        and an effect Implicit (Armor Break 25)."""
        values = [m.value for m in self.mods if m is not None and m.effect == name]
        if name in self.implicits:
            values.insert(0, self.implicits[name])
        if name in getattr(self, "inherent", {}):     # a belt's effect inherent (Piercer Belt)
            values.insert(0, self.inherent[name])
        return values

    def skill_mods(self, applies_to):
        """Mods that change a skill, e.g. skill_mods("innate_spell")."""
        return [m for m in self.mods if m is not None and m.applies_to == applies_to]

    def unmet_requirements(self, attributes, level=None):
        """{attribute: (needed, have)} for every requirement not met;
        "level" too when the character's level is given and too low."""
        unmet = {}
        if level is not None and level < self.level_requirement:
            unmet["level"] = (self.level_requirement, level)
        for attr, needed in self.requirements.items():
            if attr in EITHER_REQUIREMENTS:
                have = max(attributes.get(a, 0) for a in EITHER_REQUIREMENTS[attr])
            else:
                have = attributes.get(attr, 0)
            if have < needed:
                unmet[attr] = (needed, have)
        return unmet

    def to_dict(self):
        return {"type": "equipment", "name": self.name, "kind": self.kind,
                "requirements": dict(self.requirements),
                "attribute_bonuses": dict(self.attribute_bonuses),
                "stat_bonuses": dict(self.stat_bonuses),
                "rarity": self.rarity,
                "mods": [m.to_dict() if m else None for m in self.mods],
                "enhancement": self.enhancement,
                "item_level": self.item_level,
                "enhancement_stats": dict(self.enhancement_stats),
                "implicits": dict(self.implicits),
                "inherent": dict(self.inherent),
                "level_requirement": self.level_requirement,
                "difficulty": self.difficulty,
                "inherent_ranges": dict((k, list(v)) for k, v in self.inherent_ranges.items())
                if hasattr(self, "inherent_ranges") else None,
                "locked": self.locked or None}


# Which damage a weapon's ATK counts toward.
WEAPON_DAMAGE_TYPE = {
    "sword": "physical", "spear": "physical", "axe": "physical", "bow": "physical",
    "staff": "magical",
    "tome": None,   # each tome sets its own (damage_type=)
}

# Weapon types where each item picks physical (PATK) or magical (MATK).
# Magical bows shoot normally but deal magical damage.
DAMAGE_TYPE_CHOICE = ("bow", "tome")

# Basic attack per weapon type. Staffs all use the skill "Bolt".
BASIC_ATTACKS = {"staff": "Bolt"}
DEFAULT_BASIC_ATTACK = "Attack"

# Weapon-only properties and which weapon types may have them.
WEAPON_PROPERTIES = {
    "cleave": ("sword",),        # see weapon_mechanics.cleave_targets
    "barrage": ("bow",),         # gain/cap/save, see weapon_mechanics.BarrageTracker
    "innate_spell": ("staff",),  # optional: a staff may grant its own skill
    "attack_range": ("tome",),          # a tome may override its mimicked range
    "unique_skills": ("tome",),  # usually a skill or two
}

# Tomes: their own special category. **A tome mimics another weapon type**
# (mimics="staff") and gets that type's things: range, damage type, basic
# attack, mechanics (a staff-tome has an innate spell and an element, a
# sword-tome can cleave...). On top: unique skills, stats unique to the tome,
# and it may override its range or damage type. Tomes are always Unique (no
# duplicates, only rare loot, never starting gear).
UNIQUE_WEAPON_TYPES = ("tome",)
# Subweapon tomes are Subweapons with tome=True: they mimic a subweapon type.
TOME_SUBWEAPON_TYPES = ("dagger", "quiver", "orb")   # no mark tomes

# Elements: staffs (and tomes mimicking one) and quivers. Each element has a
# special effect; no elemental damage or resistance.
ELEMENT_WEAPONS = ("staff",)
ELEMENT_SUBWEAPONS = ("quiver",)


class Weapon(Equipment):
    def __init__(self, name, weapon_type, requirements=None, attribute_bonuses=None,
                 cleave=0, barrage_gain=None, barrage_cap=None, barrage_save=None,
                 innate_spell=None, attack_range=None, unique_skills=None,
                 stat_bonuses=None, attack=0, rarity="normal",
                 mods=None, damage_type=None, enhancement=0, enhancement_attack=0,
                 element=None, mimics=None, item_level=1, enhancement_stats=None,
                 implicits=None):
        if weapon_type not in WEAPON_TYPES:
            raise ValueError("Unknown weapon type: {}".format(weapon_type))
        allowed = WEAPON_REQUIREMENTS[weapon_type]
        for attr in (requirements or {}):
            if attr not in allowed:
                raise ValueError("A {} can't require {} (allowed: {}).".format(
                    weapon_type, attr, ", ".join(allowed)))
        if mimics is not None:
            if weapon_type != "tome":
                raise ValueError("Only tomes mimic another weapon type.")
            if mimics not in WEAPON_TYPES or mimics == "tome":
                raise ValueError("A tome mimics sword, spear, axe, staff or bow.")
        elif weapon_type == "tome":
            raise ValueError("Every tome mimics another weapon type (mimics=...).")
        acts_as = mimics or weapon_type
        if cleave and acts_as not in WEAPON_PROPERTIES["cleave"]:
            raise ValueError("Only swords can cleave.")
        if cleave < 0:
            raise ValueError("Cleave can't be negative.")
        barrage = (barrage_gain, barrage_cap, barrage_save)
        if acts_as in WEAPON_PROPERTIES["barrage"]:
            barrage_gain = BASE_BARRAGE_GAIN if barrage_gain is None else barrage_gain
            barrage_cap = BASE_BARRAGE_CAP if barrage_cap is None else barrage_cap
            barrage_save = BASE_BARRAGE_SAVE if barrage_save is None else barrage_save
        elif any(v is not None for v in barrage):
            raise ValueError("Only bows have barrage.")
        # Not every staff has an innate spell (2026-12-21: "to avoid making
        # too many spells").
        has_innate = acts_as in WEAPON_PROPERTIES["innate_spell"]
        if innate_spell and not has_innate:
            raise ValueError("Only staffs (and staff-tomes) have an innate spell.")
        has_attack_range = weapon_type in WEAPON_PROPERTIES["attack_range"]
        if has_attack_range and attack_range is None and acts_as == "tome":
            raise ValueError("A tome that mimics nothing needs its own range.")
        if attack_range is not None and not has_attack_range:
            raise ValueError("Only tomes set their own range.")
        if unique_skills and weapon_type not in WEAPON_PROPERTIES["unique_skills"]:
            raise ValueError("Only tomes have unique skills.")
        if weapon_type in UNIQUE_WEAPON_TYPES:
            rarity = "unique"     # all tomes are Unique (other items can be too)
        if damage_type is not None:
            if weapon_type not in DAMAGE_TYPE_CHOICE:
                raise ValueError("Only bows and tomes choose their damage type.")
            if damage_type not in ("physical", "magical", "both"):
                raise ValueError("Damage type must be physical, magical or both.")
        if element and acts_as not in ELEMENT_WEAPONS:
            raise ValueError("Only staffs, tomes and quivers can have an element.")
        super(Weapon, self).__init__(name, "weapon", requirements, attribute_bonuses,
                                     stat_bonuses, rarity, mods,
                                     enhancement, item_level, enhancement_stats,
                                     implicits)
        self.base_attack = attack                     # ATK before enhancement
        self.enhancement_attack = enhancement_attack  # ATK added by enhancement
        self.weapon_type = weapon_type
        self.mimics = mimics               # tomes: the weapon type it acts as
        self.base_cleave = cleave
        if "cleave" in self.implicits and acts_as not in WEAPON_PROPERTIES["cleave"]:
            raise ValueError("Only swords can cleave.")
        self.barrage_gain = barrage_gain   # all three None for non-bows
        self.barrage_cap = barrage_cap
        self.barrage_save = barrage_save
        self.innate_spell = innate_spell   # skill name; skills not designed yet
        self._attack_range = tuple(attack_range) if attack_range is not None else None
        self.unique_skills = list(unique_skills or [])   # skill names for now
        self._damage_type = damage_type
        # e.g. "wind". Each element has a special effect (not designed yet);
        # no elemental damage or resistance.
        self.element = element.lower() if element else None

    def enhance_attack(self, amount):
        """One enhancement step that buffs ATK."""
        self.enhancement_attack += amount
        self.enhancement += 1

    @property
    def attack(self):
        """The weapon's ATK: base + enhancement ("ATK: 75+15" = 90)."""
        return self.base_attack + self.enhancement_attack

    @property
    def acts_as(self):
        """The weapon type this fights as: a tome's mimicked type, else its own."""
        return self.mimics or self.weapon_type

    @property
    def damage_type(self):
        """physical or magical - which damage the weapon's ATK adds to."""
        return self._damage_type or WEAPON_DAMAGE_TYPE.get(self.acts_as)

    @property
    def attack_tag(self):
        """P (PATK), M (MATK) or "P/M" (both): what a Bow Art's "Bow Attack"
        uses with this bow."""
        return {"physical": "P", "magical": "M", "both": "P/M"}.get(self.damage_type)

    @property
    def cleave(self):
        """Cleave: the weapon's own + a Cleave Implicit."""
        return self.base_cleave + self.implicits.get("cleave", 0)

    @cleave.setter
    def cleave(self, value):
        self.base_cleave = value

    @property
    def inherent_stat(self):
        """The weapon's inherent: PATK ("physical_damage") or MATK."""
        return (self.damage_type or "physical") + "_damage"

    def granted_skills(self):
        """Skills you get by equipping this weapon."""
        skills = [self.innate_spell] if self.innate_spell else []
        return skills + self.unique_skills

    @property
    def attack_range(self):
        """(columns to each side, rows ahead) - see battlefield.WEAPON_RANGE."""
        return self._attack_range if self._attack_range is not None else WEAPON_RANGE[self.acts_as]

    def to_dict(self):
        d = super(Weapon, self).to_dict()
        d["type"] = "weapon"
        d["weapon_type"] = self.weapon_type
        d["mimics"] = self.mimics
        d["cleave"] = self.base_cleave
        d["barrage_gain"] = self.barrage_gain
        d["barrage_cap"] = self.barrage_cap
        d["barrage_save"] = self.barrage_save
        d["innate_spell"] = self.innate_spell
        d["attack_range"] = list(self._attack_range) if self._attack_range is not None else None
        d["unique_skills"] = list(self.unique_skills)
        d["attack"] = self.base_attack
        d["enhancement_attack"] = self.enhancement_attack
        d["damage_type"] = self._damage_type
        d["element"] = self.element
        return d


def _item_from_dict(d):
    if d is None:
        return None
    bonuses = d.get("attribute_bonuses")
    if d["type"] == "weapon":
        return Weapon(d["name"], d["weapon_type"], d.get("requirements"), bonuses,
                      cleave=d.get("cleave", 0), barrage_gain=d.get("barrage_gain"),
                      barrage_cap=d.get("barrage_cap"), barrage_save=d.get("barrage_save"),
                      innate_spell=d.get("innate_spell"), attack_range=d.get("attack_range"),
                      unique_skills=d.get("unique_skills"),
                      stat_bonuses=d.get("stat_bonuses"), attack=d.get("attack", 0),
                      rarity=d.get("rarity", "normal"), mods=d.get("mods"),
                      damage_type=d.get("damage_type"),
                      enhancement=d.get("enhancement", 0),
                      enhancement_attack=d.get("enhancement_attack", 0),
                      element=d.get("element"), mimics=d.get("mimics"),
                      item_level=d.get("item_level", 1),
                      enhancement_stats=d.get("enhancement_stats"),
                      implicits=d.get("implicits"))
    if d["type"] == "subweapon":
        return Subweapon(d["name"], d["subweapon_type"], d.get("requirements"), bonuses,
                         d.get("arrow_effects"),
                         d.get("barrage_bonus"), d.get("mark_type"),
                         d.get("mark_bonus"), d.get("mark_cap"), d.get("stat_bonuses"),
                         d.get("rarity", "normal"), d.get("mods"),
                         d.get("enhancement", 0), d.get("element"),
                         d.get("tome", False), d.get("unique_skills"),
                         d.get("attack", 0), d.get("bow_attack", 0),
                         d.get("item_level", 1), d.get("enhancement_stats"),
                         d.get("enhancement_attack", 0), d.get("implicits"))
    return Equipment(d["name"], d["kind"], d.get("requirements"), bonuses,
                     d.get("stat_bonuses"),
                     d.get("rarity", "normal"), d.get("mods"),
                     d.get("enhancement", 0), d.get("item_level", 1),
                     d.get("enhancement_stats"), d.get("implicits"),
                     d.get("inherent"), d.get("level_requirement", 1))


def item_from_dict(d):
    item = _item_from_dict(d)
    if item is not None:
        item.level_requirement = d.get("level_requirement", 1)
        item.difficulty = d.get("difficulty", 1)
        if d.get("locked"):
            item.locked = True
        if d.get("inherent_ranges") is not None:
            item.inherent_ranges = dict((k, tuple(v)) for k, v in d["inherent_ranges"].items())
    return item


# Which requirements each subweapon type may have (None = not decided yet).
SUBWEAPON_REQUIREMENTS = {
    "dagger": ("STR/DEX", "STR", "DEX"),   # usually one value, met by the higher of
                                           # STR or DEX; some ask for one (2026-12-20)
    "quiver": None,
    "mark": (),               # marks never have requirements
    "orb": ("INT", "DEX"),    # INT, decently high; DEX on a few (The White Flash)
}

# --- Orbs ---
# The main source of MP in the game: lots of MP and some magical defense,
# nothing else. The cost is the subweapon slot itself.
SUBWEAPON_STATS = {"orb": ("mp", "magical_defense")}


# Subweapons that only fit with a certain main weapon.
SUBWEAPON_NEEDS_WEAPON = {"quiver": ("bow",)}

# --- Quiver: Arrows ---
# A quiver buffs the bow's attacks, skills included: arrow effects (e.g.
# "fire damage" - damage types aren't designed yet, so stored as names)
# and barrage bonuses added on top of the bow's gain/cap/save.
BARRAGE_KEYS = ("gain", "cap", "save")

# --- Marks: physical enhancement (see weapon_mechanics.MarkTracker) ---
#   aggression: physical damage + defense; stacks build each turn you end
#               next to an enemy
#   turtle:     physical + magical defense; stacks build each turn you
#               don't move by choice
#   nimble:     flat extra movement, paid for with a big defense cut
# Stacking bonus grows with each stack: a mark giving 5 at 5 stacks gives
# 5x1 + 5x2 + 5x3 + 5x4 + 5x5 = 75 (see mark_stack_bonus).
# mark_bonus holds stat changes (per stack step for aggression/turtle, flat
# for nimble). Marks have no requirements: their drawback is the cost.
MARK_TYPES = ("aggression", "turtle", "nimble")
STACKING_MARKS = ("aggression", "turtle")
BASE_MARK_CAP = 5


def mark_stack_bonus(per_stack, stacks):
    """per x 1 + per x 2 + ... + per x stacks."""
    return per_stack * stacks * (stacks + 1) // 2 if stacks > 0 else 0


class Subweapon(Equipment):
    """Dagger, quiver, mark or orb.

    Subweapon tomes: tome=True. The tome mimics subweapon_type and gets its
    things (Follow Up, arrows and barrage bonus, mark stacks, ...). As a tome
    it is always Unique (rare loot only), can have unique skills, and uses
    tome requirements (any of STR, INT, DEX). There are no mark tomes."""

    def __init__(self, name, subweapon_type, requirements=None, attribute_bonuses=None,
                 arrow_effects=None, barrage_bonus=None,
                 mark_type=None, mark_bonus=None, mark_cap=None, stat_bonuses=None,
                 rarity="normal", mods=None, enhancement=0, element=None,
                 tome=False, unique_skills=None, attack=0, bow_attack=0,
                 item_level=1, enhancement_stats=None, enhancement_attack=0,
                 implicits=None):
        if subweapon_type not in SUBWEAPON_TYPES:
            raise ValueError("Unknown subweapon type: {}".format(subweapon_type))
        if attack and subweapon_type != "dagger":
            raise ValueError("Only daggers have their own ATK.")
        if bow_attack and subweapon_type != "quiver":
            raise ValueError("Only quivers give ATK to the bow.")
        if unique_skills and not tome:
            raise ValueError("Only tomes have unique skills.")
        if tome and subweapon_type not in TOME_SUBWEAPON_TYPES:
            raise ValueError("Tomes can mimic {} (no {} tomes).".format(
                ", ".join(TOME_SUBWEAPON_TYPES), subweapon_type))
        if tome:
            rarity = "unique"
            allowed = WEAPON_REQUIREMENTS["tome"] + tuple(EITHER_REQUIREMENTS)
        else:
            allowed = SUBWEAPON_REQUIREMENTS[subweapon_type]
        if allowed is not None:
            for attr in (requirements or {}):
                if attr not in allowed:
                    raise ValueError("A {} can't require {} (allowed: {}).".format(
                        subweapon_type, attr, ", ".join(allowed) or "nothing"))
        if element and subweapon_type not in ELEMENT_SUBWEAPONS:
            raise ValueError("Only staffs and quivers can have an element.")
        if (arrow_effects or barrage_bonus) and subweapon_type != "quiver":
            raise ValueError("Only quivers have arrows.")
        barrage_bonus = dict(barrage_bonus or {})
        for key in barrage_bonus:
            if key not in BARRAGE_KEYS:
                raise ValueError("Unknown barrage bonus: {}".format(key))
        if subweapon_type == "mark":
            if mark_type not in MARK_TYPES:
                raise ValueError("A mark needs a type: {}".format(", ".join(MARK_TYPES)))
            if mark_type in STACKING_MARKS and mark_cap is None:
                mark_cap = BASE_MARK_CAP
        elif mark_type or mark_bonus or mark_cap is not None:
            raise ValueError("Only marks have mark effects.")
        allowed_stats = SUBWEAPON_STATS.get(subweapon_type)
        if allowed_stats is not None:
            for stat in (stat_bonuses or {}):
                if stat not in allowed_stats:
                    raise ValueError("A {} can only give {}.".format(
                        subweapon_type, " and ".join(allowed_stats)))
        super(Subweapon, self).__init__(name, "subweapon", requirements,
                                        attribute_bonuses, stat_bonuses,
                                        rarity, mods, enhancement, item_level,
                                        enhancement_stats, implicits)
        self.subweapon_type = subweapon_type   # a tome: the type it mimics
        self.base_attack = attack           # daggers: own ATK (Follow Up)
        self.base_bow_attack = bow_attack   # quivers: "+12 ATK to Bow"
        # Daggers and quivers: ATK added by enhancement buffs.
        self.enhancement_attack = enhancement_attack
        self.tome = tome
        self.unique_skills = list(unique_skills or [])
        self.element = element.lower() if element else None   # quivers only
        self.mark_type = mark_type
        self.mark_bonus = dict(mark_bonus or {})
        self.mark_cap = mark_cap
        self.arrow_effects = list(arrow_effects or [])   # e.g. ["fire damage"]
        self.barrage_bonus = barrage_bonus               # e.g. {"cap": 2, "save": 1}

    # A dagger in the main weapon slot (Thief's Dagger Specialist) acts like
    # a melee main weapon with its own ATK.
    cleave = 0
    innate_spell = None
    barrage_gain = barrage_cap = barrage_save = None

    @property
    def attack(self):
        """A dagger's ATK: base + enhancement."""
        if self.subweapon_type == "dagger":
            return self.base_attack + self.enhancement_attack
        return self.base_attack

    @property
    def bow_attack(self):
        """ATK a quiver adds to the bow: base + enhancement."""
        if self.subweapon_type == "quiver":
            return self.base_bow_attack + self.enhancement_attack
        return self.base_bow_attack

    def enhance_attack(self, amount):
        """One enhancement step that buffs a dagger's or quiver's ATK."""
        if self.subweapon_type not in ("dagger", "quiver"):
            raise ValueError("Only daggers and quivers have ATK to buff.")
        self.enhancement_attack += amount
        self.enhancement += 1

    @property
    def weapon_type(self):
        return self.subweapon_type

    @property
    def acts_as(self):
        return self.subweapon_type

    @property
    def attack_range(self):
        return WEAPON_RANGE.get(self.subweapon_type)

    def needs_weapon(self):
        """Main weapon types this subweapon needs, or None if any."""
        return SUBWEAPON_NEEDS_WEAPON.get(self.subweapon_type)

    @property
    def mimics(self):
        return self.subweapon_type if self.tome else None

    @property
    def damage_type(self):
        """Daggers hit physically with their own ATK."""
        return "physical" if self.subweapon_type == "dagger" else None

    def granted_skills(self):
        return list(self.unique_skills)

    def to_dict(self):
        d = super(Subweapon, self).to_dict()
        d["type"] = "subweapon"
        d["subweapon_type"] = self.subweapon_type
        d["arrow_effects"] = list(self.arrow_effects)
        d["barrage_bonus"] = dict(self.barrage_bonus)
        d["mark_type"] = self.mark_type
        d["mark_bonus"] = dict(self.mark_bonus)
        d["mark_cap"] = self.mark_cap
        d["element"] = self.element
        d["tome"] = self.tome
        d["attack"] = self.base_attack
        d["bow_attack"] = self.base_bow_attack
        d["enhancement_attack"] = self.enhancement_attack
        d["unique_skills"] = list(self.unique_skills)
        return d


class UniqueRegistry(object):
    """Tracks which Unique items already exist in a game, so the same one
    can never be created twice. Lives in the game state."""

    def __init__(self, names=None):
        self.names = set(names or [])

    def exists(self, name):
        return name in self.names

    def register(self, item):
        """Call when a unique item enters the game (e.g. drops as loot).
        Raises if it already exists. Non-unique items are ignored."""
        if not getattr(item, "is_unique", False):
            return
        if item.name in self.names:
            raise ValueError("{} already exists - Unique items have no duplicates.".format(item.name))
        self.names.add(item.name)

    def to_dict(self):
        return sorted(self.names)

    @classmethod
    def from_dict(cls, names):
        return cls(names)
