"""The battlefield: 3 rows of 8 tiles.

    row 0   1 2 3 4 5 6 7 8   enemy tiles
    row 1   1 2 3 4 5 6 7 8   empty tiles the party can move into
    row 2   1 2 3 4 5 6 7 8   party starting tiles

Positions are (row, column) with columns 0-7 here (shown as 1-8).
"""

COLUMNS = 8
ENEMY_ROW = 0
FRONT_ROW = 1      # the empty movable row, directly in front of the enemies
PARTY_ROW = 2      # where the party starts

# Which way each side attacks: the party faces up (toward row 0), enemies
# face down. Enemies can move toward the party too.
PARTY_FACING = -1
ENEMY_FACING = 1

# How far each weapon type reaches, relative to the attacker:
#   melee: only the tile directly in front
#   long:  directly in front and the two diagonals in front
#   bow:   2 columns to each side, up to 2 rows ahead - from the starting
#          row a bow at column 5 hits enemies 3-7 without moving
# Melee/long usually need to move up to attack, unless an enemy came to you.
WEAPON_RANGE = {
    "sword": "melee",
    "axe": "melee",
    "spear": "long",
    "staff": None,     # not designed yet
    "bow": "bow",
    "tome": None,      # not designed yet
}
UNARMED_RANGE = "melee"


def attack_tiles(weapon_type, position, facing=PARTY_FACING):
    """Tiles (row, col) an attacker at `position` can hit with this weapon.
    Raises NotImplementedError for weapon types whose range isn't designed."""
    row, col = position
    reach = WEAPON_RANGE[weapon_type] if weapon_type else UNARMED_RANGE
    if reach is None:
        raise NotImplementedError("Range for {} isn't designed yet.".format(weapon_type))
    if reach == "melee":
        offsets, depth = (0,), 1
    elif reach == "long":
        offsets, depth = (-1, 0, 1), 1
    else:   # bow
        offsets, depth = (-2, -1, 0, 1, 2), 2
    tiles = []
    for step in range(1, depth + 1):
        target_row = row + facing * step
        if not 0 <= target_row <= PARTY_ROW:
            break
        tiles.extend((target_row, col + o) for o in offsets if 0 <= col + o < COLUMNS)
    return tiles
