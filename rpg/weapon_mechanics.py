"""Unique weapon mechanics.

Enemy line: up to 8 positions in a row, 1 2 3 4 5 6 7 8 (index 0-7 here).
"""

# --- Sword: Cleave -------------------------------------------------------
# Only the sword's basic attack cleaves, never skills.
# Cleave works outward from the target in rings:
#   ring 1 = the two neighbours (4 and 6 when hitting 5)
#   ring 2 = the next two out (3 and 7), and so on.
# Every 2 cleave hits a whole ring; an odd point left over hits the
# lower-HP enemy of the next ring.
#   cleave 1: lower-HP of 4/6     cleave 2: 4 and 6
#   cleave 3: 4, 6 + lower of 3/7 cleave 4: 3, 4, 6, 7
#
# DEFAULT RULES (not confirmed yet):
#   - Empty or dead positions are not hit, and cleave does not skip
#     past them to the next enemy.
#   - At the edge of the line, the missing side is simply lost.
#   - HP tie for the lower-HP pick: the left one (lower position).
#   - Cleaved enemies take the same damage as the main target.


def cleave_targets(enemy_hp, target, cleave):
    """enemy_hp: list of HP per position (None or <= 0 = empty/dead).
    target: index of the enemy attacked.
    Returns the indices of the extra enemies hit, in position order."""
    def alive(i):
        return 0 <= i < len(enemy_hp) and enemy_hp[i] is not None and enemy_hp[i] > 0

    hits = []
    remaining = cleave
    distance = 1
    while remaining > 0 and distance < len(enemy_hp):
        ring = [i for i in (target - distance, target + distance) if alive(i)]
        if remaining >= 2:
            hits.extend(ring)
            remaining -= 2
        else:
            if ring:
                hits.append(min(ring, key=lambda i: (enemy_hp[i], i)))
            remaining -= 1
        distance += 1
    return sorted(hits)
