"""Skills.

Two categories:
- Spells: the simple kind.
- Weapon Arts: depend on the weapon equipped (an Axe Weapon Art needs an
  axe).

Each skill costs MP. A skill can be "a basic attack with something
changed" - e.g. Heavy Strike is a basic attack with double Heavy Hitter
bonus.
"""

SPELL = "spell"
WEAPON_ART = "weapon_art"
SKILL_CATEGORIES = (SPELL, WEAPON_ART)


class Skill(object):
    def __init__(self, name, category, mp_cost, description, weapon_type=None,
                 basic_attack=False, heavy_hitter_multiplier=1.0):
        if category not in SKILL_CATEGORIES:
            raise ValueError("Unknown skill category: {}".format(category))
        if category == WEAPON_ART and weapon_type is None:
            raise ValueError("A Weapon Art belongs to a weapon type.")
        if category == SPELL and weapon_type is not None:
            raise ValueError("Spells don't belong to a weapon type.")
        if mp_cost < 0:
            raise ValueError("MP cost can't be negative.")
        self.name = name
        self.category = category
        self.mp_cost = mp_cost
        self.description = description
        self.weapon_type = weapon_type        # Weapon Arts only
        self.basic_attack = basic_attack      # performs a basic attack
        self.heavy_hitter_multiplier = heavy_hitter_multiplier

    def unusable_reason(self, weapon_type, mp):
        """None if the skill can be used, else why not.
        weapon_type: Character.weapon_type() (a tome gives its mimicked type)."""
        if self.category == WEAPON_ART and weapon_type != self.weapon_type:
            return "{} needs a {}.".format(self.name, self.weapon_type)
        if mp < self.mp_cost:
            return "Not enough MP for {} ({} needed).".format(self.name, self.mp_cost)
        return None

    def can_use(self, weapon_type, mp):
        return self.unusable_reason(weapon_type, mp) is None


SKILLS = {
    "Heavy Strike": Skill(
        "Heavy Strike", WEAPON_ART, mp_cost=10, weapon_type="axe",
        description="Deal a Basic Attack with Double Heavy Hitter Bonus.",
        basic_attack=True, heavy_hitter_multiplier=2.0),
}


def get_skill(name):
    if name not in SKILLS:
        raise KeyError("Unknown skill: {}".format(name))
    return SKILLS[name]
