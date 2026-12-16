"""Classes.

Every character picks a beginner class at the start. A class has several
perks (upsides), so the choice matters.

Beginner classes so far - the Weapon Trainees, for a character who wants
to focus on one weapon:
  Class: Axe Trainee
  Perks:
    Axe Learner: 2x Axe Weapon Mastery EXP
    Studious: +25% Character EXP
(the same for Sword, Spear, Bow; Mage Trainee doubles every element's
Magic; Cleric Trainee doubles Healing Magic).

Also beginner: All-Rounder (+10% PATK, MATK, PDEF, MDEF) and Novice
Duelist (Dual-Wield: a second melee main weapon in the subweapon slot).

Ranks: every class goes from rank 1 to 5. A rank up costs gold and a test
(a stat check) - numbers not designed yet. An intermediate class needs its
prerequisite class at rank 5.

Weapon Mastery EXP is the exp bar of an arts type (see Character
arts_levels); how it is earned is still to design (progression).
"""

from .skills import HEALING_MAGIC

BEGINNER = "beginner"
INTERMEDIATE = "intermediate"
MIN_RANK, MAX_RANK = 1, 5
ELEMENT_MAGIC = "element magic"  # every element's Magic (not Healing Magic)

# Dual-Wield: which main weapons can go in the subweapon slot.
DUAL_WIELD_TYPES = ("sword", "axe", "spear")
OFF_HAND_ATK_PERCENT = 50        # the second weapon's ATK is halved


class Perk(object):
    def __init__(self, name, description, mastery_exp=None, character_exp=0,
                 stat_percent=None, stat_flat=None, flags=()):
        """mastery_exp: {arts type (or ELEMENT_MAGIC): multiplier}.
        character_exp: % bonus to Character EXP.
        stat_percent: {stat: % change} (e.g. physical_damage +10).
        stat_flat: {stat: change} (e.g. movement -1).
        flags: special rules ("dual_wield", "second_weapon_follow_up")."""
        self.name = name
        self.description = description
        self.mastery_exp = dict(mastery_exp or {})
        self.character_exp = character_exp
        self.stat_percent = dict(stat_percent or {})
        self.stat_flat = dict(stat_flat or {})
        self.flags = set(flags)


class CharacterClass(object):
    def __init__(self, name, tier, perks, prerequisite=None):
        """prerequisite: the class needed at rank 5 (intermediate classes)."""
        self.name = name
        self.tier = tier
        self.perks = list(perks)
        self.prerequisite = prerequisite

    def mastery_exp_multiplier(self, arts_type):
        """Multiplier on Weapon Mastery EXP for an arts type."""
        mult = 1
        is_element_magic = arts_type.endswith(" magic") and arts_type != HEALING_MAGIC
        for perk in self.perks:
            for kind, m in perk.mastery_exp.items():
                if kind == arts_type or (kind == ELEMENT_MAGIC and is_element_magic):
                    mult *= m
        return mult

    def character_exp_bonus(self):
        """% bonus to Character EXP."""
        return sum(p.character_exp for p in self.perks)

    def stat_percent(self):
        total = {}
        for p in self.perks:
            for stat, v in p.stat_percent.items():
                total[stat] = total.get(stat, 0) + v
        return total

    def stat_flat(self):
        total = {}
        for p in self.perks:
            for stat, v in p.stat_flat.items():
                total[stat] = total.get(stat, 0) + v
        return total

    def has(self, flag):
        return any(flag in p.flags for p in self.perks)

    def describe(self):
        lines = ["Class: {}".format(self.name), "Perks:"]
        lines.extend("  {}: {}".format(p.name, p.description) for p in self.perks)
        return "\n".join(lines)


def _studious():
    return Perk("Studious", "+25% Character EXP", character_exp=25)


def _trainee(name, arts, label):
    return CharacterClass(
        "{} Trainee".format(name), BEGINNER,
        [Perk("{} Learner".format(label), "2x {} Weapon Mastery EXP".format(label),
              mastery_exp={arts: 2}),
         _studious()])


CLASSES = dict((c.name, c) for c in [
    _trainee("Sword", "sword", "Sword"),
    _trainee("Axe", "axe", "Axe"),
    _trainee("Spear", "spear", "Spear"),
    _trainee("Bow", "bow", "Bow"),
    _trainee("Mage", ELEMENT_MAGIC, "Magic"),
    _trainee("Cleric", HEALING_MAGIC, "Healing Magic"),
    CharacterClass("All-Rounder", BEGINNER, [
        Perk("Jack of All Trades", "+10% PATK and MATK, +10% PDEF and MDEF",
             stat_percent={"physical_damage": 10, "magical_damage": 10,
                           "physical_defense": 10, "magical_defense": 10}),
    ]),
    CharacterClass("Novice Duelist", BEGINNER, [
        Perk("Dual-Wield", "A melee main weapon can go in the subweapon slot, at half "
             "ATK. Both weapons must be the same type. Enables some new skills.",
             flags=("dual_wield",)),
        Perk("Second-Weapon", "The second weapon Follows Up like a dagger.",
             flags=("second_weapon_follow_up",)),
        Perk("Novice", "-20% PATK, -30% MAX EVA, -1 Movement",
             stat_percent={"physical_damage": -20, "evasion_cap": -30},
             stat_flat={"movement": -1}),
    ]),
])


def get_class(name):
    if name not in CLASSES:
        raise ValueError("Unknown class: {}".format(name))
    return CLASSES[name]


def beginner_classes():
    return sorted(n for n, c in CLASSES.items() if c.tier == BEGINNER)


class OffHand(object):
    """A Dual-Wield second weapon as used for its Follow Up: the same
    weapon at half ATK."""

    subweapon_type = "dagger"      # follows up just like a dagger

    def __init__(self, weapon):
        self._weapon = weapon
        self.attack = weapon.attack * OFF_HAND_ATK_PERCENT // 100

    def __getattr__(self, name):
        return getattr(self._weapon, name)
