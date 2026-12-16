"""Strategy decisions: what each strategy does in a given situation.

Every character follows the strategy picked during prep (combat.STRATEGIES).
This file grows into the automatic decision-making for each one; for now
it holds Aggressive's choices.

Aggressive - the reckless DPS. Priority:
1. kill: the choice that finishes off the most enemies (a dead enemy
   can't attack anymore);
2. then the most TOTAL calculated damage: Gust hitting 3 enemies (3 x 60%
   = 180%) beats Shake on one (120%); Gust hitting only 1 (60%) doesn't.
Positioning feeds into this: a sword user looks for the target whose
cleave hits the most enemies, Gale is centered where it hits the most.
Ties: the lowest-HP main target (the general fallback), then the right.
"""

from .skills import centered_area_tiles
from .weapon_mechanics import cleave_targets


def best_cleave_target(enemy_hp, candidates, cleave):
    """Aggressive sword user: which enemy to attack so the cleave hits the
    most enemies. enemy_hp: HP per column of that row (None/0 = no enemy).
    candidates: columns it can attack from where it is (or can get to).
    Returns (column, enemies hit including the target), or None."""
    best = None
    for col in candidates:
        if enemy_hp[col] is None or enemy_hp[col] <= 0:
            continue
        hits = 1 + len(cleave_targets(enemy_hp, col, cleave))
        key = (hits, -enemy_hp[col], col)       # most hits, lowest HP, rightmost
        if best is None or key > best[0]:
            best = (key, col, hits)
    return (best[1], best[2]) if best else None


def best_area_center(skill, centers, enemy_tiles):
    """Aggressive caster with a centered AOE (Gale): the center tile, among
    those in range, that hits the most enemies. enemy_tiles: tiles of
    living enemies. Returns (tile, enemies hit), or None if none is hit.
    Ties go right, then down (toward the bottom)."""
    enemies = set(enemy_tiles)
    best = None
    for center in centers:
        hits = len(enemies.intersection(centered_area_tiles(skill, center)))
        if hits == 0:
            continue
        key = (hits, center[1], center[0])
        if best is None or key > best[0]:
            best = (key, center, hits)
    return (best[1], best[2]) if best else None


class Option(object):
    """One thing a unit could do now: a basic attack or a skill, aimed
    somewhere. hits: [(enemy id, enemy current HP, calculated damage)] for
    every enemy it would hit (main target first)."""

    def __init__(self, name, hits, column=0):
        self.name = name
        self.hits = list(hits)
        self.column = column            # main target's column (ties go right)

    @property
    def kills(self):
        return sum(1 for _, hp, dmg in self.hits if dmg >= hp)

    @property
    def total_damage(self):
        return sum(dmg for _, _, dmg in self.hits)

    @property
    def main_target_hp(self):
        return self.hits[0][1] if self.hits else 0


def aggressive_choice(options):
    """Aggressive: most kills, then most total damage, then the lowest-HP
    main target, then the rightmost. Returns the Option, or None."""
    options = [o for o in options if o.hits]
    if not options:
        return None
    return max(options, key=lambda o: (o.kills, o.total_damage, -o.main_target_hp, o.column))
