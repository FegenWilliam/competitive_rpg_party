"""Base rules of the game. Everything else builds on these."""

LEVEL_CAP = 100

PARTY_SIZE = 4
MAX_ENEMIES_PER_BATTLE = PARTY_SIZE * 2   # 8

# Attributes are what points go into; they produce stats (see attributes.py).
ATTRIBUTES = ("STR", "INT", "DEX", "VIT", "AGI", "LUK")

# Ability points: given at character creation and on every level up.
STARTING_ABILITY_POINTS = 100
ABILITY_POINTS_PER_LEVEL = 5

# Weapons are their own rabbit hole: only the types are fixed so far.
WEAPON_TYPES = ("sword", "spear", "axe", "staff", "bow", "tome")

# Subweapons go in the subweapon slot. Some tomes are subweapons too.
SUBWEAPON_TYPES = ("dagger", "quiver", "mark", "orb")

# Every character has these slots. Two ring slots.
EQUIPMENT_SLOTS = (
    "weapon",
    "subweapon",
    "helmet",
    "body_armor",
    "gloves",
    "boots",
    "belt",
    "pants",
    "ring_1",
    "ring_2",
    "amulet",
)
