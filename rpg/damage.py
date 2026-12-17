"""Damage calculation.

Names: ATK = Physical Damage, MATK = Magical Damage, PDEF / MDEF = the
defenses. The weapon's ATK is added to the character's ATK (or MATK for
a magical weapon), and skills deal a % of that total:

    physical hit = X% of (weapon ATK + ATK)  - enemy PDEF
    magical hit  = X% of (weapon ATK + MATK) - enemy MDEF

A basic attack is 100%.

A weapon's ATK only counts toward its own damage type (a staff's ATK is
magical, a sword's is physical). Axes add their Heavy Hitter bonus to
physical hits (always physical, before defense).

Weapon effect mods: "defense_bypass" ignores that much defense (not below
0); "magical_damage_to_attack" adds that % of Magical Damage to the
weapon's ATK (rounded down).

Every hit does at least MIN_DAMAGE. Crits aren't applied here yet.
"""

MIN_DAMAGE = 1


def true_damage(amount):
    """True damage ignores defense. Damage over time (e.g. Poison)
    is always true damage - it can't be defended."""
    return max(0, int(amount))


def total_attack(attacker_stats, damage_type, weapon=None, attack_bonus=0):
    """ATK (physical) or MATK (magical) with the equipped weapon: the
    character's stat + the weapon's ATK if the weapon deals that damage
    type (with its ATK effects and attack_bonus)."""
    attack = 0
    if weapon is not None and weapon.damage_type == damage_type:
        attack = weapon.attack + attack_bonus
        for percent in weapon.effects("magical_damage_to_attack"):
            attack += attacker_stats.get("magical_damage", 0) * percent // 100
    return attack + attacker_stats.get(damage_type + "_damage", 0)


def crit_multiply(damage, crit_damage_percent):
    """A crit is a direct multiplier on the hit's damage: CRIT DMG starts at
    0%, so a base crit deals normal damage (it still staggers)."""
    return damage * (100 + crit_damage_percent) // 100


def hit_damage(attacker_stats, defender_stats, damage_type, weapon=None,
               heavy_hitter_multiplier=1.0, attack_bonus=0, stat_percent=100,
               crit_damage_percent=None, bonus_damage=0):
    """Damage of one hit. Order: X% of PATK/MATK -> crit multiplier ->
    + Bonus Damage (Heavy Hitter) -> - defense -> at least 1.
    (Elven Bonus Damage is its own magical part: elven_bonus_damage.)
    attacker_stats/defender_stats: dicts from Character.stats().
    weapon: the attacker's Weapon (None = unarmed, ATK 0).
    heavy_hitter_multiplier: the skill's multiplier (1.0 = basic attack).
    attack_bonus: ATK added to the weapon's (Character.weapon_attack_bonus).
    stat_percent: the skill's % of ATK/MATK, weapon ATK included
    ("110% MATK" = 110; rounded down). Basic attack = 100.
    crit_damage_percent: None = not a crit; else the attacker's CRIT DMG.
    A dagger can be passed as the weapon for its Follow Up hit."""
    if damage_type not in ("physical", "magical"):
        raise ValueError("Unknown damage type: {}".format(damage_type))
    bypass = sum(weapon.effects("defense_bypass")) if weapon is not None else 0
    damage = total_attack(attacker_stats, damage_type, weapon, attack_bonus) * stat_percent // 100
    # % Damage (accessory implicit): basically an ATK buff.
    damage = damage * (100 + attacker_stats.get("damage_bonus", 0)) // 100
    if crit_damage_percent is not None:
        damage = crit_multiply(damage, crit_damage_percent)
    if damage_type == "physical":
        damage += int(attacker_stats.get("heavy_hitter_damage", 0) * heavy_hitter_multiplier)
    damage += bonus_damage     # other Bonus Damage (Backstab): after crit, before defense
    damage -= max(0, defender_stats[damage_type + "_defense"] - bypass)
    return max(MIN_DAMAGE, int(damage))


def elven_bonus_damage(attacker_stats, defender_stats, weapon, element, attack_bonus=0):
    """Extra magical damage a hit adds when its damage is Elven (e.g. Elf
    Queen's Bow sets the quiver element to Elven). Applies to every hit,
    barrage hits included.

        bonus = X% of ATK (weapon ATK included, see total_attack)
                - enemy MDEF (weapon defense bypass applies)

    Never negative; 0 when the hit isn't Elven or the weapon has no bonus."""
    if weapon is None or element != "elven":
        return 0
    percents = weapon.effects("elven_bonus_damage")
    if not percents:
        return 0
    bonus = total_attack(attacker_stats, "physical", weapon, attack_bonus) * sum(percents) // 100
    bypass = sum(weapon.effects("defense_bypass"))
    bonus -= max(0, defender_stats.get("magical_defense", 0) - bypass)
    return max(0, bonus)
