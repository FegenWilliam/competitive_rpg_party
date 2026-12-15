"""Tunable numbers. Balance changes should start here."""

SAVE_VERSION = 1

# --- Game setup ---------------------------------------------------------
PARTY_SIZE = 4
MIN_PARTIES = 2
MAX_PARTIES = 4
MAX_HUMAN_PARTIES = 2
DEFAULT_ROUNDS = 20
STARTING_GOLD = 100

# --- Progression --------------------------------------------------------
XP_BASE = 50                 # xp to next level = XP_BASE * level ** XP_EXPONENT
XP_EXPONENT = 1.8
STAT_POINTS_PER_LEVEL = 3    # free points the player allocates in prep

# --- Crawling -----------------------------------------------------------
FLOORS_PER_TIER = 5          # dungeon tier N starts at difficulty (N-1)*this + 1
BOSS_EVERY = 5               # every Nth floor of a crawl is a boss floor
BETWEEN_FLOOR_HEAL = 0.25    # survivors heal this fraction of max HP between floors
WIPE_GOLD_LOSS = 0.0         # fraction of gold lost when the party wipes
MAX_FLOORS_PER_CRAWL = 100   # safety cap so a crawl always ends
MAX_BATTLE_ROUNDS = 60       # a battle that lasts longer counts as a loss

# --- Loot ---------------------------------------------------------------
DROP_CHANCE_PER_MONSTER = 0.25
BOSS_DROPS = 2
LUCK_PER_DIFFICULTY = 0.04   # shifts rarity odds upward the deeper you go

# --- Shop (shared by all parties) ---------------------------------------
SHOP_SIZE = 6
SELL_RATIO = 0.4

# --- Renown (leaderboard score) -----------------------------------------
RENOWN_PER_FLOOR_DIFFICULTY = 1   # clearing a floor gives difficulty * this
RENOWN_PER_BOSS_TIER = 10         # boss kill gives tier * this
RENOWN_NEW_RECORD = 20            # beating a dungeon's shared depth record
