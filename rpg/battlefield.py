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

# How far each weapon type reaches.
#   melee: only the enemy directly in front (same column, from FRONT_ROW)
#   long:  directly in front and diagonally (columns -1/+1, from FRONT_ROW)
WEAPON_RANGE = {
    "sword": "melee",
    "axe": "melee",
    "spear": "long",
    "staff": None,     # not designed yet
    "bow": None,       # not designed yet
    "tome": None,      # not designed yet
}
UNARMED_RANGE = "melee"


def attackable_columns(weapon_type, position):
    """Enemy columns a character at `position` can attack with this weapon.
    Raises NotImplementedError for weapon types whose range isn't designed."""
    row, col = position
    reach = WEAPON_RANGE[weapon_type] if weapon_type else UNARMED_RANGE
    if reach is None:
        raise NotImplementedError("Range for {} isn't designed yet.".format(weapon_type))
    if row != FRONT_ROW:
        return []
    if reach == "melee":
        offsets = (0,)
    else:   # long
        offsets = (-1, 0, 1)
    return [col + o for o in offsets if 0 <= col + o < COLUMNS]
