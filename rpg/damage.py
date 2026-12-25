"""Damage calculation (designer, 2026-12-17).

Names: ATK = Physical Damage (PATK), MATK = Magical Damage, PDEF / MDEF =
the defenses. A character's PATK / MATK already holds the weapon's ATK
and every +% stat bonus (Character.stats). That number is the
**Base Damage**. One hit:

    main tick = Base Damage
                x skill %                 (Basic Attack = 100%)
                x (100 + skill boosts)%   (Magic User, "+20% Fire Spell
                                           damage"... - they add up)
                x (100 + % Damage)%       (accessory % Damage, Multi-Weapon
                                           Boost, Wind affinity, Floor
                                           Trial damage... - they add up)
                x "Deals Double Damage" mods
                x crit (100 + CRIT DMG)%
                x (100 + damage taken)%   (debuffs on the target: Earth)
                - defense                 (at least 5% of the damage before
                                           defense, rounded down, and 1)

Bonus Damage (Heavy Hitter, Backstab, Elven) is its own tick of the same
hit: its own number, % Damage and the target's debuffs apply, then its
own defense (the same 5% minimum). It doesn't crit unless its rule says so.
True damage ignores all of it: nothing buffs true damage.

Weapon effect mods: "defense_bypass" ignores that much defense (not below
0).
"""

MIN_DAMAGE = 1
MIN_DAMAGE_PERCENT = 5    # of the damage before defense (designer, 2026-12-25)


class Tick(int):
    """Damage after defense that remembers its floor: the least it can
    deal, so Block, Parry, Taunt... can't take it lower either."""

    def __new__(cls, amount, floor=0):
        tick = int.__new__(cls, amount)
        tick.floor = floor
        return tick

    def __getnewargs__(self):
        return int(self), self.floor


def after_defense(amount, defense):
    """THE defense rule, for everything defense reduces (hits, Bonus Damage,
    Burn, Bleed, Drowning, Explosive Attacks): amount - defense, but at
    least 5% of the amount (rounded down, never below 1)."""
    floor = max(MIN_DAMAGE, int(amount * MIN_DAMAGE_PERCENT // 100))
    return Tick(max(floor, int(amount - defense)), floor)


def scale_tick(tick, percent):
    """percent% of a tick, its floor too (Wind Arrow, Suppression). A hit
    never rounds down to 0."""
    if tick <= 0:
        return 0
    floor = max(MIN_DAMAGE, getattr(tick, "floor", 0) * percent // 100)
    return Tick(max(floor, tick * percent // 100), floor)


def reduce_tick(tick, percent):
    """% damage reduction (Block, Parry, Taunt...), never below the floor.
    0 stays 0 (Suppression)."""
    if tick <= 0:
        return 0
    floor = max(MIN_DAMAGE, getattr(tick, "floor", 0))
    return Tick(max(floor, tick * (100 - percent) // 100), floor)


def true_damage(amount):
    """True damage ignores defense. Damage over time (e.g. Poison)
    is always true damage - it can't be defended."""
    return max(0, int(amount))


def total_attack(attacker_stats, damage_type, weapon=None, attack_bonus=0):
    """Base Damage: the attacker's PATK or MATK. Weapon ATK is already in
    it (Character.stats); weapon and attack_bonus are kept for old callers."""
    return attacker_stats.get(damage_type + "_damage", 0)


def crit_multiply(damage, crit_damage_percent):
    """A crit is a direct multiplier on the hit's damage: CRIT DMG starts at
    0%, so a base crit deals normal damage (it still staggers)."""
    return damage * (100 + crit_damage_percent) // 100


def defense_of(defender_stats, damage_type, weapon=None, attacker_stats=None):
    """The defense a hit of this type meets: after the weapon's bypass, then
    the attacker's % Ignore PDEF / MDEF (that % of what's left, rounded
    down, is ignored)."""
    bypass = sum(weapon.effects("defense_bypass")) if weapon is not None else 0
    defense = max(0, defender_stats.get(damage_type + "_defense", 0) - bypass)
    ignore = (attacker_stats or {}).get(damage_type + "_defense_ignore", 0)
    if ignore:
        defense -= defense * min(ignore, 100) // 100
    return defense


def boost(amount, attacker_stats, defender_stats, damage_boost=0):
    """% Damage, then the target's damage-taken debuffs (Earth)."""
    amount = amount * (100 + attacker_stats.get("damage_bonus", 0) + damage_boost) // 100
    taken = defender_stats.get("damage_taken", 0)
    return amount * (100 + taken) // 100 if taken else amount


def bonus_tick(amount, attacker_stats, defender_stats, damage_type, weapon=None,
               damage_boost=0, crit_damage_percent=None):
    """One Bonus Damage tick: % Damage, debuffs, (crit if its rule says),
    its own defense (after_defense). 0 only if there's no Bonus Damage."""
    if amount <= 0:
        return 0
    amount = boost(amount, attacker_stats, defender_stats, damage_boost)
    if crit_damage_percent is not None:
        amount = crit_multiply(amount, crit_damage_percent)
    return after_defense(amount, defense_of(defender_stats, damage_type, weapon, attacker_stats))


def hit_ticks(attacker_stats, defender_stats, damage_type, weapon=None,
              heavy_hitter_multiplier=1.0, attack_bonus=0, stat_percent=100,
              crit_damage_percent=None, bonus_damage=0, skill_boost=0,
              damage_boost=0, damage_multiplier=100, heavy_hitter_crits=False,
              flat_damage=0):
    """The ticks of one hit, after defense: [main, Bonus Damage ticks...].
    stat_percent: the skill's % (Basic Attack = 100). skill_boost: added-up
    skill damage boosts (skills only). damage_boost: % Damage on top of
    the attacker's own (Wind affinity, Rapid Fire, Floor Trials).
    damage_multiplier: % - "Deals Double Damage" = 200. crit_damage_percent: None
    = not a crit. bonus_damage: Backstab's Bonus Damage (before boosts).
    weapon: only for its effects (defense bypass); its ATK is in the stats.
    flat_damage: added to the hit after the skill's % (Rapid Thrust's DEX)."""
    if damage_type not in ("physical", "magical"):
        raise ValueError("Unknown damage type: {}".format(damage_type))
    damage = total_attack(attacker_stats, damage_type) * stat_percent // 100 + flat_damage
    if skill_boost:
        damage = damage * (100 + skill_boost) // 100
    damage = boost(damage, attacker_stats, defender_stats, damage_boost)
    damage = damage * damage_multiplier // 100
    if crit_damage_percent is not None:
        damage = crit_multiply(damage, crit_damage_percent)
    ticks = [after_defense(damage, defense_of(defender_stats, damage_type, weapon,
                                              attacker_stats))]
    if damage_type == "physical":
        # Heavy Hitter Bonus mods: + % on the skill's own % (100% basic).
        bonus_pct = attacker_stats.get("heavy_hitter_bonus", 0)
        heavy = int(attacker_stats.get("heavy_hitter_damage", 0)
                    * (heavy_hitter_multiplier + bonus_pct / 100.0))
        if heavy > 0:                       # Heavy Hitter: its own tick
            # Varusa's Divine Form: Heavy Hitter triggers twice.
            for _ in range(max(1, int(attacker_stats.get("heavy_hitter_times", 1)))):
                ticks.append(bonus_tick(heavy, attacker_stats, defender_stats, "physical",
                                        weapon, damage_boost,
                                        crit_damage_percent if heavy_hitter_crits else None))
    if bonus_damage > 0:                    # Backstab: its own tick, no crit
        ticks.append(bonus_tick(bonus_damage, attacker_stats, defender_stats, damage_type,
                                weapon, damage_boost))
    return suppress(ticks, defender_stats, damage_type)


# Suppression (Left / Right-Side of the World): immune to one damage type,
# and take this % more from the other.
SUPPRESSION_MORE_PERCENT = 200


def suppress(ticks, defender_stats, damage_type):
    """defender_stats["suppressed"]: the damage type it's immune to."""
    immune = defender_stats.get("suppressed")
    if not immune:
        return ticks
    if immune in (damage_type, "both"):        # Dual Suppression: immune to both
        return [0 for _ in ticks]
    return [scale_tick(t, 100 + SUPPRESSION_MORE_PERCENT) for t in ticks]


def hit_damage(*args, **kwargs):
    """Total damage of one hit (every tick), after defense."""
    return sum(hit_ticks(*args, **kwargs))


def elven_bonus_damage(attacker_stats, defender_stats, weapon, element, attack_bonus=0):
    """Extra magical damage a hit adds when its damage is Elven (e.g. Elf
    Queen's Bow sets the quiver element to Elven). Applies to every hit,
    barrage hits included.

        bonus = X% of ATK (weapon ATK included, see total_attack)
                - enemy MDEF (weapon defense bypass applies)

    At least 5% of the bonus; 0 when the hit isn't Elven or the weapon has no bonus."""
    if weapon is None or element != "elven":
        return 0
    percents = weapon.effects("elven_bonus_damage")
    if not percents:
        return 0
    bonus = total_attack(attacker_stats, "physical") * sum(percents) // 100
    return bonus_tick(bonus, attacker_stats, defender_stats, "magical", weapon)
