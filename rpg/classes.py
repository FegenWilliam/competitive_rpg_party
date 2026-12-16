"""Classes.

Every character picks a beginner class at the start. A class has several
perks (upsides), so the choice matters.

Beginner classes so far - the Weapon Trainees, for a character who wants
to focus on one weapon:
  Class: Axe Trainee
  Perks:
    Axe Learner: 2x Axe Weapon Mastery EXP
    Studious: +25% Character EXP
(the same for Sword, Spear, Bow; Mage Trainee is the staff one).

Weapon Mastery EXP is the exp bar of an arts type (see Character
arts_levels); how it is earned is still to design (progression).
"""

from .skills import HEALING_MAGIC

BEGINNER = "beginner"
MAGIC = "magic"          # stands for every magic arts type (all elements + healing)


class Perk(object):
    def __init__(self, name, description, mastery_exp=None, character_exp=0):
        """mastery_exp: {arts type (or MAGIC): multiplier}.
        character_exp: % bonus to Character EXP."""
        self.name = name
        self.description = description
        self.mastery_exp = dict(mastery_exp or {})
        self.character_exp = character_exp


class CharacterClass(object):
    def __init__(self, name, tier, perks):
        self.name = name
        self.tier = tier
        self.perks = list(perks)

    def mastery_exp_multiplier(self, arts_type):
        """Multiplier on Weapon Mastery EXP for an arts type."""
        mult = 1
        is_magic = arts_type == HEALING_MAGIC or arts_type.endswith(" magic")
        for perk in self.perks:
            for kind, m in perk.mastery_exp.items():
                if kind == arts_type or (kind == MAGIC and is_magic):
                    mult *= m
        return mult

    def character_exp_bonus(self):
        """% bonus to Character EXP."""
        return sum(p.character_exp for p in self.perks)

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
    _trainee("Mage", MAGIC, "Magic"),
])


def get_class(name):
    if name not in CLASSES:
        raise ValueError("Unknown class: {}".format(name))
    return CLASSES[name]


def beginner_classes():
    return sorted(n for n, c in CLASSES.items() if c.tier == BEGINNER)
