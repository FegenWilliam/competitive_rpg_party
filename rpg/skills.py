"""Skills.

Two categories:
- Spells: the simple kind. Anyone with a staff (or a tome that mimics a
  staff) can cast them. Bolt is a spell. Spells are gained like Weapon
  Arts, but by the staff's ELEMENT: a Wind staff gives level 1 Wind
  spells.
- Weapon Arts: belong to a weapon type. Equipping the weapon gives its
  level 1 Arts; higher levels need more experience with that weapon
  (weapon experience: its own exp bar, designed with progression).

Skill damage = weapon ATK + X% of the damage stat (PATK = physical
damage, MATK = magical damage) - defense. Bolt: staff ATK + 110% MATK.
A skill's range is the weapon's range unless it says otherwise.

Each skill costs MP. A unit either basic attacks or uses a skill on its
turn - a skill replaces the attack.

"100% PATK" = basic attack damage (weapon ATK + physical damage). A skill
dealing it is still NOT a basic attack: it doesn't fill the extra-attack
bar (only basic attacks do - and Bolt, uniquely) and doesn't cleave.
A dagger's Follow Up triggers on any melee-range attack, skill or basic
attack.
"""

from .damage import hit_damage

# Spells need one of these (Character.weapon_type(): a tome gives the type
# it mimics).
SPELL_WEAPONS = ("staff",)

SPELL = "spell"
WEAPON_ART = "weapon_art"
SKILL_CATEGORIES = (SPELL, WEAPON_ART)


class Skill(object):
    def __init__(self, name, category, mp_cost, description, weapon_type=None,
                 element=None, level=1, damage_type=None, damage_percent=0,
                 heavy_hitter_multiplier=1.0, fills_extra_attack_bar=False):
        if category not in SKILL_CATEGORIES:
            raise ValueError("Unknown skill category: {}".format(category))
        if category == WEAPON_ART and weapon_type is None:
            raise ValueError("A Weapon Art belongs to a weapon type.")
        if category == SPELL and weapon_type is not None:
            raise ValueError("Spells don't belong to a weapon type.")
        if category == WEAPON_ART and element is not None:
            raise ValueError("Weapon Arts go by weapon type, not element.")
        if damage_type not in (None, "physical", "magical"):
            raise ValueError("Unknown damage type: {}".format(damage_type))
        if level < 1:
            raise ValueError("Skill levels start at 1.")
        if mp_cost < 0:
            raise ValueError("MP cost can't be negative.")
        self.name = name
        self.category = category
        self.mp_cost = mp_cost
        self.description = description
        self.weapon_type = weapon_type        # Weapon Arts only
        self.element = element                # Spells: None = any staff (Bolt)
        self.level = level                    # weapon experience needed
        self.damage_type = damage_type        # None = deals no damage
        self.damage_percent = damage_percent  # % of PATK / MATK added to weapon ATK
        self.heavy_hitter_multiplier = heavy_hitter_multiplier
        self.fills_extra_attack_bar = fills_extra_attack_bar     # only Bolt so far

    def unusable_reason(self, weapon_type, mp):
        """None if the skill can be used, else why not.
        weapon_type: Character.weapon_type() (a tome gives its mimicked type)."""
        if self.category == WEAPON_ART and weapon_type != self.weapon_type:
            return "{} needs a {}.".format(self.name, self.weapon_type)
        if self.category == SPELL and weapon_type not in SPELL_WEAPONS:
            return "Spells need a staff."
        if mp < self.mp_cost:
            return "Not enough MP for {} ({} needed).".format(self.name, self.mp_cost)
        return None

    def can_use(self, weapon_type, mp):
        return self.unusable_reason(weapon_type, mp) is None


SKILLS = {
    "Heavy Strike": Skill(
        "Heavy Strike", WEAPON_ART, mp_cost=10, weapon_type="axe",
        description="Deal 100% PATK with Double Heavy Hitter Bonus.",
        level=1, damage_type="physical", damage_percent=100,
        heavy_hitter_multiplier=2.0),
    # The staff basic attack, for every staff (no element). Staff range.
    "Bolt": Skill(
        "Bolt", SPELL, mp_cost=0,
        description="Deal Staff ATK + 110% MATK. The staff basic attack: "
                    "free, and unlike other skills it fills the extra-attack bar.",
        damage_type="magical", damage_percent=110, fills_extra_attack_bar=True),
}

BASIC_ATTACK_SKILLS = ("Bolt",)   # basic attacks, not listed as skills


def get_skill(name):
    if name not in SKILLS:
        raise KeyError("Unknown skill: {}".format(name))
    return SKILLS[name]


def weapon_arts(weapon_type, weapon_level=1):
    """Names of the Weapon Arts known with this weapon type at this level
    of weapon experience (1 = just equipped)."""
    return sorted(sk.name for sk in SKILLS.values()
                  if sk.category == WEAPON_ART and sk.weapon_type == weapon_type
                  and sk.level <= weapon_level)


def spells(element, weapon_level=1):
    """Names of the Spells a staff of this element gives at this level of
    weapon experience (1 = just equipped). Basic attacks (Bolt) aren't
    listed."""
    return sorted(sk.name for sk in SKILLS.values()
                  if sk.category == SPELL and sk.element is not None
                  and sk.element == element and sk.level <= weapon_level)


def skill_damage(skill, attacker_stats, defender_stats, weapon=None,
                 attack_bonus=0):
    """One hit of a damaging skill: weapon ATK + damage_percent% of the
    damage stat - defense (min 1). Uses damage.hit_damage, so weapon
    effects (defense bypass...) and Heavy Hitter apply."""
    if skill.damage_type is None:
        raise ValueError("{} deals no damage.".format(skill.name))
    return hit_damage(attacker_stats, defender_stats, skill.damage_type, weapon,
                      heavy_hitter_multiplier=skill.heavy_hitter_multiplier,
                      attack_bonus=attack_bonus, stat_percent=skill.damage_percent)
