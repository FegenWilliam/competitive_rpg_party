"""Damage calculation.

    physical hit = weapon ATK + physical damage - enemy physical defense
    magical hit  = weapon ATK + magical damage  - enemy magical defense

A weapon's ATK only counts toward its own damage type (a staff's ATK is
magical, a sword's is physical). Axes add their Heavy Hitter bonus to
physical hits.

Not decided yet: whether a hit can do 0 damage or always at least 1
(MIN_DAMAGE), and how crits apply.
"""

MIN_DAMAGE = 0


def hit_damage(attacker_stats, defender_stats, damage_type, weapon=None,
               heavy_hitter_multiplier=1.0):
    """Damage of one hit before crits and other effects.
    attacker_stats/defender_stats: dicts from Character.stats().
    weapon: the attacker's Weapon (None = unarmed, ATK 0).
    heavy_hitter_multiplier: the skill's multiplier (1.0 = basic attack)."""
    if damage_type not in ("physical", "magical"):
        raise ValueError("Unknown damage type: {}".format(damage_type))
    attack = 0
    if weapon is not None and weapon.damage_type == damage_type:
        attack = weapon.attack
    damage = attack + attacker_stats[damage_type + "_damage"]
    if damage_type == "physical":
        damage += int(attacker_stats.get("heavy_hitter_damage", 0) * heavy_hitter_multiplier)
    damage -= defender_stats[damage_type + "_defense"]
    return max(MIN_DAMAGE, int(damage))
