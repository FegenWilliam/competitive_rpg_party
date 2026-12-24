"""The battlefield: 5 rows of 8 tiles.

    1 Top            1 2 3 4 5 6 7 8   enemy back row
    2 Top Middle     1 2 3 4 5 6 7 8   enemy starting tiles
    3 Middle         1 2 3 4 5 6 7 8   empty middle row
    4 Bottom Middle  1 2 3 4 5 6 7 8   ally (party) starting tiles
    5 Bottom         1 2 3 4 5 6 7 8   ally back row

Both sides start on their starting rows; the back rows start empty. Any
row can be entered.

Positions are (row, column) counted from 0 in code: row 0 = Top (1),
column 0 = column 1.
"""

COLUMNS = 8
ROWS = 5
# Row names, top to bottom (also numbered 1-5).
ROW_NAMES = ("Top", "Top Middle", "Middle", "Bottom Middle", "Bottom")
ENEMY_BACK_ROW = 0
ENEMY_ROW = 1      # where enemies start
FRONT_ROW = 2      # the empty middle row, between both sides
PARTY_ROW = 3      # where the party starts
PARTY_BACK_ROW = 4

# Which way each side attacks: the party faces up (toward the enemies), enemies
# face down. Enemies can move toward the party too.
PARTY_FACING = -1
ENEMY_FACING = 1

# Range: how far each weapon type hits, relative to the attacker:
# (columns to each side, rows ahead). Units turn around, so in battle it
# counts in all 4 directions (tiles_around).
#   sword/axe (melee):  (0, 1) only the tile directly in front
#   spear (long range): (1, 1) in front and the two diagonals
#   staff:              (1, 2) like a bow, but 1 column to each side
#   bow:                (2, 2) from the starting row a bow at column 5 hits
#                       enemies 3-7 without moving
# Melee and spears usually need to move up to attack, unless an enemy came
# to you.
WEAPON_RANGE = {
    "sword": (0, 1),
    "axe": (0, 1),
    "spear": (1, 1),
    "staff": (1, 2),
    "bow": (2, 2),
    "tome": None,      # every tome sets its own range (see equipment.Weapon)
    "dagger": (0, 1),  # a dagger in the main weapon slot (Thief): melee
}
UNARMED_RANGE = (0, 1)


def attack_tiles(weapon_type, position, facing=PARTY_FACING, attack_range=None):
    """Tiles (row, col) an attacker at `position` can hit.
    attack_range overrides the weapon type's range (tomes always pass their own)."""
    row, col = position
    if attack_range is None:
        attack_range = WEAPON_RANGE[weapon_type] if weapon_type else UNARMED_RANGE
    if attack_range is None:
        raise ValueError("A {} needs its own range.".format(weapon_type))
    sides, depth = attack_range
    tiles = []
    for step in range(1, depth + 1):
        target_row = row + facing * step
        if not 0 <= target_row < ROWS:
            break
        tiles.extend((target_row, col + o) for o in range(-sides, sides + 1)
                     if 0 <= col + o < COLUMNS)
    return tiles


_AROUND = {}


def tiles_around(attack_range, position):
    """Every tile an attack range reaches from `position`: units turn to face
    their target, so ahead, behind and to both sides, plus the 4 tiles right
    beside it (designer, 2026-12-24)."""
    key = (tuple(attack_range), position)
    if key not in _AROUND:
        sides, depth = attack_range
        row, col = position
        tiles = {(row - 1, col), (row + 1, col), (row, col - 1), (row, col + 1)}
        for step in range(1, depth + 1):
            for o in range(-sides, sides + 1):
                tiles |= {(row - step, col + o), (row + step, col + o),
                          (row + o, col - step), (row + o, col + step)}
        _AROUND[key] = frozenset(t for t in tiles if t != position
                                 and 0 <= t[0] < ROWS and 0 <= t[1] < COLUMNS)
    return _AROUND[key]


def weapon_attack_tiles(weapon, position, facing=PARTY_FACING):
    """attack_tiles for an equipped weapon (None = unarmed)."""
    if weapon is None:
        return attack_tiles(None, position, facing)
    return attack_tiles(weapon.weapon_type, position, facing, weapon.attack_range)
