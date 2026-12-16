"""Strategy decisions: what each strategy does in a given situation.

Every character follows the strategy picked during prep (combat.STRATEGIES).
This file grows into the automatic decision-making for each one; for now
it holds Aggressive's choices.

Aggressive - "deal the most damage": the reckless DPS. It looks for the
choice that hits the most enemies:
- a sword user picks the target whose cleave hits the most enemies;
- an AOE spell like Gale is centered where it hits the most enemies.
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
