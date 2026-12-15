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
# (columns to each side, rows ahead).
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
    "tome": None,      # every tome sets its own reach (see equipment.Weapon)
}
UNARMED_RANGE = (0, 1)


def attack_tiles(weapon_type, position, facing=PARTY_FACING, reach=None):
    """Tiles (row, col) an attacker at `position` can hit.
    reach overrides the weapon type's range (tomes always pass their own)."""
    row, col = position
    if reach is None:
        reach = WEAPON_RANGE[weapon_type] if weapon_type else UNARMED_RANGE
    if reach is None:
        raise ValueError("A {} needs its own reach.".format(weapon_type))
    sides, depth = reach
    tiles = []
    for step in range(1, depth + 1):
        target_row = row + facing * step
        if not 0 <= target_row <= PARTY_ROW:
            break
        tiles.extend((target_row, col + o) for o in range(-sides, sides + 1)
                     if 0 <= col + o < COLUMNS)
    return tiles


def weapon_attack_tiles(weapon, position, facing=PARTY_FACING):
    """attack_tiles for an equipped weapon (None = unarmed)."""
    if weapon is None:
        return attack_tiles(None, position, facing)
    return attack_tiles(weapon.weapon_type, position, facing, weapon.reach)
