"""Combat rules (auto-battle). Pure rules only; the battle loop comes later.

How a battle flows (designer's rules):
- Add up the Initiative of every ally, and of every enemy.
  The higher total goes first (a tie goes to the party). The WHOLE side
  acts, then the whole other side. (Expect "initiative stick" members -
  a strategy that sacrifices one slot.)
- The party's turn order is set before entering the dungeon (the order of
  the members in the run).
- Each character follows a strategy picked during prep (see STRATEGIES).
- Movement is up/down/left/right only - no diagonal moves. Any row can be
  entered. Two units can never END on the same tile: allies can pass
  through each other as long as they don't stop there; enemies block. A character can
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
- Setup: enemies are placed at random in their row; the party's tiles are
  picked before entering (who stands where in the party row).
- A battle has no turn limit: it ends when one side is wiped. A party wipe
  ends the run and the party gets its results.
- A run only ends in a wipe - there's no reason to leave early (no
  downside, it all resolves in seconds).
- Enemies: usually 1 skill per enemy type, otherwise the basic attack.
  They can evade, but never crit and get no extra attacks.
- Rewards: exp, gold and loot (equipment).
- When per-turn effects tick (marks, poison, Follow Up limit) is
  defined per mechanic.
"""


from .attributes import BASE_STATS
from .damage import crit_multiply
from .battlefield import COLUMNS, ENEMY_ROW, PARTY_ROW, ROWS, UNARMED_RANGE, WEAPON_RANGE

# --- Strategies ---------------------------------------------------------
# Picked per character during prep. Behaviour comes later; only the names
# and intent are set. Aggressive and heat_seeking came from the designer;
# the rest were proposed from the archetypes and confirmed.
STRATEGIES = {
    "aggressive": "go close and hit as many enemies as possible; ignore your "
                  "own HP, never run; spam skills while MP lasts "
                  "(great with Mark of Aggression)",
    "kiting": "keep away from enemies: attack from the edge of your range, "
              "then use leftover movement to back off (bows, staffs)",
    "turtle": "never move by choice; attack whatever is in range "
              "(Mark of the Turtle)",
    "guardian": "stand between enemies and your back line to block them; "
                "hit what comes close",
    "support": "stay back; heal or buff the ally who needs it most, attack "
               "only when nobody does (healers)",
    "focus": "pick one target and stay on it until it dies (bows' Barrage, "
             "daggers' Armor Break)",
    # Most enemies: like aggressive, for everyone.
    "heat_seeking": "pick a target, move to it and attack until it dies, "
                    "then the next",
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
    """Combined Initiative of a side (list of stat dicts)."""
    return sum(s.get("initiative", 0) for s in stats_list)


def first_side(party_stats, enemy_stats):
    """"party" or "enemy": whoever has the higher combined initiative.
    A tie goes to the party ("you win it if you can tie it")."""
    if total_initiative(enemy_stats) > total_initiative(party_stats):
        return "enemy"
    return "party"


def side_order(party_stats, enemy_stats):
    """The order sides act in each round: the whole first side, then the
    whole other side."""
    first = first_side(party_stats, enemy_stats)
    return (first, "enemy" if first == "party" else "party")


# --- Hits ---------------------------------------------------------------
# An evaded hit deals this % of its damage. 0 = no damage; mods may raise
# it later.
DAMAGE_ON_EVASION = 0


def evades(evasion, rng):
    """True if the hit is evaded: a straight roll against EVA %
    (already capped by MAX EVA in Character.stats). No accuracy stat."""
    return rng.random() * 100 < evasion


def evaded_damage(damage, percent=DAMAGE_ON_EVASION):
    """Damage an evaded hit still deals (0 by default)."""
    return damage * percent // 100


def is_crit(crit_rate, rng):
    return rng.random() * 100 < crit_rate


def crit_damage(damage, crit_damage_percent):
    """The crit multiplier (see damage.crit_multiply). It applies to the
    hit's damage BEFORE Bonus Damage and defense - hit_damage does that
    when given crit_damage_percent."""
    return crit_multiply(damage, crit_damage_percent)


CRIT_STAGGER = 1           # movement lost on the next turn per crit


# --- Movement -----------------------------------------------------------


def is_orthogonal_step(a, b):
    """True if b is one tile up, down, left or right of a (no diagonals)."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1


def on_battlefield(tile):
    return 0 <= tile[0] < ROWS and 0 <= tile[1] < COLUMNS


# --- Knockback ----------------------------------------------------------
# "Moves the target in a direction from an attack." Most water spells do
# it. The attack sets the distance (tiles) and where the push comes from
# (the origin - often the caster, not always). The target is pushed
# straight away from the origin, one tile at a time,
# and stops at the furthest tile it can get to: any unit (ally or enemy) or
# the edge of the battlefield blocks it. Knockback is not a chosen move
# (Mark of the Turtle keeps its stacks).
#   caster bottom row col 5, enemy middle row col 5 -> top row col 5
#   caster middle row col 6, enemy middle row col 5 -> middle row col 4
#   ...a unit on middle col 4 blocks it (no push); one on col 3 doesn't.
# No diagonal pushes: the target must be in the origin's row or column
# (for a Self skill like Push: skills.can_target).


def push_direction(origin, target):
    """(row step, column step) straight away from the origin. The target
    must be in the origin's row or column."""
    dr, dc = target[0] - origin[0], target[1] - origin[1]
    if dr and dc:
        raise ValueError("No diagonal pushes or aims.")
    if not dr and not dc:
        raise ValueError("Origin and target share a tile.")
    return ((dr > 0) - (dr < 0), (dc > 0) - (dc < 0))


def push_side(origin, target):
    """push_direction for a target anywhere: a diagonal one is pushed along
    the longer distance (a tie: up or down). Never diagonally."""
    dr, dc = target[0] - origin[0], target[1] - origin[1]
    if abs(dr) >= abs(dc):
        dc = 0
    else:
        dr = 0
    return push_direction((0, 0), (dr, dc))


def knockback(origin, target, distance, occupied=(), step=None):
    """Where the target ends up. origin: the tile the push comes from.
    occupied: tiles of every other unit. step: a direction of its own (Water
    Ball: diagonals too)."""
    if step is None:
        step = push_side(origin, target)
    tile = target
    for _ in range(distance):
        nxt = (tile[0] + step[0], tile[1] + step[1])
        if not on_battlefield(nxt) or nxt in occupied:
            break
        tile = nxt
    return tile



class Movement(object):
    """One combatant's movement for the current turn. It can be split
    around the attack: move, attack, move again, until it's spent."""

    def __init__(self):
        self.left = 0
        self.staggered = 0      # movement lost next turn (crits, earth)
        self.last_lost = 0      # Movement missing on its last turn (Rock Barrage)
        self.on_stagger = None  # called after a Stagger (Concussion)

    def stagger(self, amount=CRIT_STAGGER):
        """Staggered: less movement on the next turn. A crit is 1; earth
        spells can stagger by more. Staggers add up."""
        if amount < 0:
            raise ValueError("Stagger can't be negative.")
        self.staggered += amount
        if self.on_stagger is not None:
            self.on_stagger()

    def start_turn(self, movement_stat):
        self.left = max(0, movement_stat - self.staggered)
        self.staggered = 0
        return self.left

    def step(self, position, target, enemies=()):
        """Move one tile. enemies: tiles where opposing units stand (they
        block). Allies can be passed through - see can_stop_on.
        Returns the new position."""
        if self.left <= 0:
            raise ValueError("No movement left this turn.")
        if not on_battlefield(target):
            raise ValueError("Off the battlefield.")
        if target in enemies:
            raise ValueError("An enemy is on that tile.")
        if not is_orthogonal_step(position, target):
            raise ValueError("Moves are one tile up, down, left or right.")
        self.left -= 1
        return target

    @staticmethod
    def can_stop_on(tile, allies):
        """allies: tiles other allies stand on. You may pass through them
        but never end your movement on one."""
        return tile not in allies


# --- Enemies ------------------------------------------------------------
class Enemy(object):
    """A simple stat block (a goblin, a lesser demon...). Enemies don't use
    attributes or gear like characters do. Usually one skill per enemy type,
    otherwise the basic attack. They evade but never crit and never get
    extra attacks. Usually built from an EnemyTemplate (rpg/enemies.py).
    element: the element of all its attacks (None = none). final_boss:
    the dungeon's last boss - stall damage can't kill it. stun_immune:
    can never be stunned (some bosses, not all)."""

    def __init__(self, name, stats=None, attack_range=UNARMED_RANGE, damage_type="physical",
                 boss=False, strategy="heat_seeking", skill=None, element=None,
                 final_boss=False, stun_immune=False, flees_after=0, save_me=0,
                 skill_clock=(), power=100, exp=100, gold=None,
                 drops=None):
        if strategy not in STRATEGIES:
            raise ValueError("Unknown strategy: {}".format(strategy))
        merged = dict(BASE_STATS)
        merged["initiative"] = merged["mp"] = 0       # the base is for characters only
        merged.update(stats or {})
        if merged.get("extra_attack"):
            raise ValueError("Enemies don't get extra attacks.")
        if merged.get("crit_rate") or merged.get("crit_damage"):
            raise ValueError("Enemies don't crit.")
        merged["attacks_per_turn"] = 1
        self.skill = skill         # skill name (an enemy skill)
        self.element = element
        self.final_boss = final_boss
        self.stun_immune = stun_immune
        self.flees_after = flees_after    # Mimic: gone at the end of this Cycle (0 = never)
        self.save_me = save_me            # Immortality once a battle, then heals this %
        # Skills at set Cycles: ((name, first Cycle, every), ...). power: its
        # numbers are this % of the Area Level 1 ones.
        self.skill_clock = tuple(tuple(entry) for entry in skill_clock)
        self.power = power
        self.exp = exp                 # % of its floors' exp per enemy (dungeon.enemy_exp)
        self.gold = gold               # its own gold; None = the usual (dungeon.ENEMY_GOLD)
        self.drops = dict(drops or {}) # guaranteed drops (enemies.DROPS)
        self.damage_bonus = 0          # Floor Trials (rpg/trials.py)
        self.skill_damage_bonus = 0
        self.skill_every_cut = 0
        self.skill_stagger = 0
        self.armor_break = 0
        self.name = name
        self.stats = merged
        self.attack_range = tuple(attack_range)
        self.damage_type = damage_type
        self.boss = boss
        self.strategy = strategy   # most enemies are heat-seeking missiles

    @property
    def casts_bolt(self):
        """Mage enemies (staff range, MATK): their Basic Attack is Bolt, as
        for a staff."""
        return self.damage_type == "magical" and self.attack_range == tuple(WEAPON_RANGE["staff"])

    def to_dict(self):
        return {"name": self.name, "stats": dict(self.stats), "attack_range": list(self.attack_range),
                "damage_type": self.damage_type, "boss": self.boss,
                "strategy": self.strategy, "skill": self.skill,
                "element": self.element, "final_boss": self.final_boss,
                "stun_immune": self.stun_immune, "flees_after": self.flees_after,
                "save_me": self.save_me,
                "skill_clock": [list(entry) for entry in self.skill_clock], "power": self.power,
                "exp": self.exp, "gold": self.gold,
                "drops": self.drops}

    @classmethod
    def from_dict(cls, d):
        return cls(d["name"], d["stats"], d["attack_range"], d["damage_type"], d["boss"],
                   d.get("strategy", "heat_seeking"), d.get("skill"), d.get("element"),
                   d.get("final_boss", False), d.get("stun_immune", False),
                   d.get("flees_after", 0), d.get("save_me", 0),
                   d.get("skill_clock", ()), d.get("power", 100), d.get("exp", 100), d.get("gold"),
                   d.get("drops"))


class TargetLock(object):
    """Heat-seeking targeting: keep the same target until it dies.
    PLACEHOLDER first pick: the nearest living target (fewest steps; ties
    go to the leftmost column)."""

    def __init__(self):
        self.target = None

    def choose(self, position, targets):
        """targets: {target id: (tile, alive)}. Returns the target id or None."""
        if self.target in targets and targets[self.target][1]:
            return self.target
        alive = [(abs(t[0] - position[0]) + abs(t[1] - position[1]), t[1], tid)
                 for tid, (t, ok) in targets.items() if ok]
        self.target = min(alive)[2] if alive else None
        return self.target


# --- Setup --------------------------------------------------------------
def place_enemies(enemies, rng):
    """Random distinct tiles in the enemy row. A full battle (8 enemies)
    fills the row. Returns a list of tiles, one per enemy."""
    if len(enemies) > COLUMNS:
        raise ValueError("At most {} enemies.".format(COLUMNS))
    columns = rng.sample(range(COLUMNS), len(enemies))
    return [(ENEMY_ROW, col) for col in columns]


def check_formation(formation):
    """formation: {character name: column in the party row}, picked before
    entering. Returns {name: tile}."""
    used = set()
    tiles = {}
    for name, col in formation.items():
        if not 0 <= col < COLUMNS:
            raise ValueError("{}: column {} is off the battlefield.".format(name, col))
        if col in used:
            raise ValueError("Two characters can't start on the same tile.")
        used.add(col)
        tiles[name] = (PARTY_ROW, col)
    return tiles


# --- End of battle -------------------------------------------------------
def battle_winner(party_alive, enemies_alive):
    """None while both sides stand (no turn limit), else "party" or "enemy"."""
    if not any(enemies_alive):
        return "party"
    if not any(party_alive):
        return "enemy"
    return None
