"""Combat rules (auto-battle). Pure rules only; the battle loop comes later.

How a battle flows (designer's rules):
- Add up the party initiative of every party member, and of every enemy.
  The higher total goes first.
- The party's turn order is set before entering the dungeon (the order of
  the members in the run).
- Each character follows a strategy picked during prep (see STRATEGIES).
- Movement is up/down/left/right only - no diagonal moves. A character can
  move and attack in the same turn, and can split its movement around the
  attack (move, attack, move again) until it's spent.
- Evasion is a straight % roll against each hit. There is no accuracy: a
  hit either lands or is evaded.
- A crit "staggers" the target: -1 movement on its next turn. That's the
  base effect; crit damage adds on top (base 0%).
- A floor is 5 battles: 4 normal battles, then a boss room. Each battle
  has up to 8 enemies.
- HP and MP carry over between battles. Between floors everyone heals 10%
  of max HP and max MP.
- Dead characters stay down; a few revival skills exist (high MP cost,
  rare).
"""

from .attributes import BASE_STATS
from .battlefield import COLUMNS, PARTY_ROW, ENEMY_ROW, UNARMED_RANGE

# --- Strategies ---------------------------------------------------------
# Picked per character during prep. Behaviour comes later; only the names
# and intent are set.
STRATEGIES = {
    "aggressive": "go close and hit as many enemies as possible; ignore your "
                  "own HP, never run; spam skills while MP lasts "
                  "(great with Mark of Aggression)",
}

# --- Floors -------------------------------------------------------------
BATTLES_PER_FLOOR = 5          # 4 normal battles, then the boss room
FLOOR_HEAL_PERCENT = 10        # % of max HP and max MP healed between floors


def floor_of(battle_number):
    """Battles are counted from 1 across the whole run. Returns the floor
    (from 1) the battle is on."""
    return (battle_number - 1) // BATTLES_PER_FLOOR + 1


def is_boss_battle(battle_number):
    """The 5th battle of every floor is the boss room."""
    return battle_number % BATTLES_PER_FLOOR == 0


def heal_between_floors(current, maximum):
    """HP or MP after the between-floor heal (10% of max, capped at max).
    Dead characters aren't healed - don't call this for them."""
    return min(maximum, current + maximum * FLOOR_HEAL_PERCENT // 100)


# --- Initiative ---------------------------------------------------------
def total_initiative(stats_list):
    """Combined party initiative of a side (list of stat dicts)."""
    return sum(s.get("party_initiative", 0) for s in stats_list)


def first_side(party_stats, enemy_stats):
    """"party" or "enemy": whoever has the higher combined initiative.
    PLACEHOLDER: a tie goes to the party."""
    if total_initiative(enemy_stats) > total_initiative(party_stats):
        return "enemy"
    return "party"


# --- Hits ---------------------------------------------------------------
def evades(evasion, rng):
    """True if the hit is evaded: a straight roll against evasion %
    (already capped by Character.stats)."""
    return rng.random() * 100 < evasion


def is_crit(crit_rate, rng):
    return rng.random() * 100 < crit_rate


def crit_damage(damage, crit_damage_percent):
    """Damage of a crit. Crit damage starts at 0%, so a crit with no bonus
    deals normal damage - it still staggers."""
    return damage * (100 + crit_damage_percent) // 100


STAGGER_MOVEMENT = 1           # movement lost on the next turn per crit


# --- Movement -----------------------------------------------------------
ROWS = 3


def is_orthogonal_step(a, b):
    """True if b is one tile up, down, left or right of a (no diagonals)."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1


def on_battlefield(tile):
    return 0 <= tile[0] < ROWS and 0 <= tile[1] < COLUMNS


class Movement(object):
    """One combatant's movement for the current turn. It can be split
    around the attack: move, attack, move again, until it's spent."""

    def __init__(self):
        self.left = 0
        self.staggered = 0      # movement lost next turn (from crits)

    def stagger(self):
        """Hit by a crit: -1 movement on the next turn."""
        self.staggered += STAGGER_MOVEMENT

    def start_turn(self, movement_stat):
        self.left = max(0, movement_stat - self.staggered)
        self.staggered = 0
        return self.left

    def step(self, position, target):
        """Move one tile. Returns the new position."""
        if self.left <= 0:
            raise ValueError("No movement left this turn.")
        if not on_battlefield(target):
            raise ValueError("Off the battlefield.")
        if not is_orthogonal_step(position, target):
            raise ValueError("Moves are one tile up, down, left or right.")
        self.left -= 1
        return target


# --- Enemies ------------------------------------------------------------
class Enemy(object):
    """A simple stat block (a goblin, a lesser demon...). Enemies don't use
    attributes or gear like characters do."""

    def __init__(self, name, stats=None, reach=UNARMED_RANGE, damage_type="physical",
                 boss=False):
        merged = dict(BASE_STATS)
        merged.update(stats or {})
        self.name = name
        self.stats = merged
        self.reach = tuple(reach)
        self.damage_type = damage_type
        self.boss = boss

    def to_dict(self):
        return {"name": self.name, "stats": dict(self.stats), "reach": list(self.reach),
                "damage_type": self.damage_type, "boss": self.boss}

    @classmethod
    def from_dict(cls, d):
        return cls(d["name"], d["stats"], d["reach"], d["damage_type"], d["boss"])
