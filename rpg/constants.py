"""Base rules of the game. Everything else builds on these."""

LEVEL_CAP = 100

PARTY_SIZE = 4
MAX_ENEMIES_PER_BATTLE = PARTY_SIZE * 2   # 8

# Stats are their own rabbit hole: only the names are fixed so far.
STATS = ("STR", "INT", "DEX", "VIT", "AGI", "LUK")

# Weapons are their own rabbit hole: only the types are fixed so far.
WEAPON_TYPES = ("sword", "spear", "axe", "staff", "bow", "tome")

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
