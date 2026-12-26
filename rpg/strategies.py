"""Strategy decisions: what each strategy does in a given situation.

Every turn, for every strategy:
1. Turn Start: Burn and Poison tick; a Stunned unit skips its turn;
   movement = Movement - Stagger.
2. Low HP (40% of max HP or less): Kiting, Support and Focus retreat -
   behind an ally or next to one - instead of pushing forward.
3. Pick an action (Basic Attack or an affordable skill) and a target by
   the strategy's rule. "Can reach" = in range now, or after moving this
   turn.
4. Move to a tile where it's in range (shortest path, ties go right).
5. Act. Each Extra Attack: pick again, with the movement left.
6. Spend leftover movement the strategy's way.
7. Turn End: marks update.

Every character follows the strategy picked during prep (combat.STRATEGIES).
This file grows into the automatic decision-making for each one; for now
it holds Aggressive's choices.

Aggressive - the reckless DPS. Priority:
1. kill: the choice that finishes off the most enemies (a dead enemy
   can't attack anymore);
2. then the most TOTAL calculated damage: Gust hitting 3 enemies (3 x 90%
   = 270%) beats Shake on one (120%); Gust hitting only 1 (90%) doesn't.
Positioning feeds into this: a sword user looks for the target whose
cleave hits the most enemies, Gale is centered where it hits the most.
Ties: the lowest-HP main target (the general fallback), then the right.
"""

from .skills import centered_area_tiles
from .weapon_mechanics import cleave_targets


def best_cleave_target(enemy_hp, candidates, cleave):
    """Aggressive sword user: which enemy to attack so the cleave hits the
    most enemies. enemy_hp: HP per column of that row (None/0 = no enemy).
    candidates: columns it can attack from where it is (or can get to).
    Returns (column, enemies hit including the target), or None."""
    best = None
    for col in candidates:
        if enemy_hp[col] is None or enemy_hp[col] <= 0:
            continue
        hits = 1 + len(cleave_targets(enemy_hp, col, cleave))
        key = (hits, -enemy_hp[col], col)       # most hits, lowest HP, rightmost
        if best is None or key > best[0]:
            best = (key, col, hits)
    return (best[1], best[2]) if best else None


def best_area_center(skill, centers, enemy_tiles):
    """Aggressive caster with a centered AOE (Gale): the center tile, among
    those in range, that hits the most enemies. enemy_tiles: tiles of
    living enemies. Returns (tile, enemies hit), or None if none is hit.
    Ties go right, then down (toward the bottom)."""
    enemies = set(enemy_tiles)
    best = None
    for center in centers:
        hits = len(enemies.intersection(centered_area_tiles(skill, center)))
        if hits == 0:
            continue
        key = (hits, center[1], center[0])
        if best is None or key > best[0]:
            best = (key, center, hits)
    return (best[1], best[2]) if best else None


class Option(object):
    """One thing a unit could do now: a basic attack or a skill, aimed
    somewhere. hits: [(enemy id, enemy current HP, calculated damage)] for
    every enemy it would hit (main target first)."""

    def __init__(self, name, hits, column=0):
        self.name = name
        self.hits = list(hits)
        self.column = column            # main target's column (ties go right)

    @property
    def kills(self):
        return sum(1 for _, hp, dmg in self.hits if dmg >= hp)

    @property
    def total_damage(self):
        return sum(dmg for _, _, dmg in self.hits)

    @property
    def main_target_hp(self):
        return self.hits[0][1] if self.hits else 0


def aggressive_choice(options):
    """Aggressive: most kills, then most total damage, then the lowest-HP
    main target, then the rightmost. Returns the Option, or None."""
    options = [o for o in options if o.hits]
    if not options:
        return None
    return max(options, key=lambda o: (o.kills, o.total_damage, -o.main_target_hp, o.column))


# --- Shared -------------------------------------------------------------
LOW_HP_PERCENT = 40          # "Low HP" = this % of max HP or less


def is_low_hp(hp, max_hp):
    return hp <= max_hp * LOW_HP_PERCENT // 100


def low_hp_target(units):
    """Who to heal or protect: among units at Low HP, the lowest CURRENT
    HP. units: [(id, hp, max_hp)]. None if nobody is at Low HP."""
    low = [(hp, uid) for uid, hp, max_hp in units if hp > 0 and is_low_hp(hp, max_hp)]
    return min(low)[1] if low else None


def lowest_current_hp(units):
    """[(id, hp, max_hp)] -> id of the living unit with the lowest HP."""
    alive = [(hp, uid) for uid, hp, _ in units if hp > 0]
    return min(alive)[1] if alive else None


# --- Aggressive: leftover movement ----------------------------------------
def aggressive_moves_after(mark_type, can_reach_next_enemy):
    """After attacking (e.g. after a kill): with a Mark of Aggression it
    stays put unless it can get next to the nearest enemy; without that
    mark it moves on."""
    if mark_type == "aggression":
        return can_reach_next_enemy
    return True


# --- Kiting ----------------------------------------------------------------
def kiting_uses_skill(skill_kills, skill_saves_movement):
    """Kiting picks a skill over the Basic Attack only if the skill kills,
    or lets it attack with less movement. Otherwise Basic Attack."""
    return skill_kills or skill_saves_movement


# --- Turtle ----------------------------------------------------------------
def turtle_skill_priority(skill):
    """Lower = first. Defensive and aggro skills first, then the rest."""
    return 0 if (skill.defensive or skill.aggro) else 1


# --- Guardian --------------------------------------------------------------
def guardian_skill_priority(skill):
    """Lower = first: Stun -> Stagger -> Knockback -> Aggro -> anything
    else (then it attacks the lowest-HP enemy in range)."""
    if skill.stun:
        return 0
    if skill.stagger or skill.landed_stagger:
        return 1
    if skill.knockback:
        return 2
    if skill.aggro:
        return 3
    return 4


# --- Support ---------------------------------------------------------------
SUPPORT_MP_FLOOR_PERCENT = 25   # at or below: no MP on anything but healing


def support_may_spend_mp(skill, mp, max_mp, would_kill=False):
    """Support saves MP for healing. Healing spells: yes. Anything else
    only to finish off an enemy, and never at 25% MP or less."""
    if skill.heal or skill.revives or skill.sanctuary_cycles:
        return True
    if mp <= max_mp * SUPPORT_MP_FLOOR_PERCENT // 100:
        return False
    return would_kill


# --- Enemies (heat-seeking) ------------------------------------------------
ENEMY_SKILL_EVERY = 3   # enemies have no MP: their skill every 3 turns


class EnemySkillTimer(object):
    """Counts an enemy's turns. Its skill comes on every 3rd turn (3, 6,
    9...); the other turns are Basic Attacks. Windswept can delay it by 1
    turn, once until the skill is used (no permanent lock)."""

    def __init__(self, turns=0, every=ENEMY_SKILL_EVERY):
        self.turns = turns
        self.every = max(1, every)     # Floor Trials can make it more often
        self.left = self.every - turns % self.every    # turns until the skill
        self.delayed = False

    skill = None                       # which one, if it has several (SkillClock)

    def next_turn_uses_skill(self, cycle=None):
        self.turns += 1
        self.left -= 1
        if self.left > 0:
            return False
        self.left = self.every
        self.delayed = False
        return True

    def reduce(self, turns):
        """Cooldown reduction: the skill comes that many turns sooner, on its
        next turn at the earliest."""
        self.left = max(1, self.left - turns)

    def delay(self, again=False):
        """The skill comes 1 turn later, unless it was already delayed
        (again: even then - Acva's Primordial Stormwinds)."""
        if again or not self.delayed:
            self.left += 1
            self.delayed = True


class SkillClock(object):
    """An enemy whose skills come at set Cycles, not every 3rd turn
    (Idatenmystar): plan = ((skill name, first Cycle, then every N Cycles; 0
    = only once), ...). A skill whose Cycle passed (it was Stunned) comes on
    its next turn. sooner: Floor Trials take this much off every number."""

    def __init__(self, plan, sooner=0):
        self.plan = [[name, max(1, first - sooner), max(1, every - sooner) if every else 0]
                     for name, first, every in plan]
        self.skill = None
        self.late = 0
        self.delayed = False

    def next_turn_uses_skill(self, cycle):
        for entry in self.plan:
            name, due, every = entry
            if due is None or cycle < due + self.late:
                continue
            while every and entry[1] <= cycle:
                entry[1] += every
            if not every:
                entry[1] = None
            self.skill, self.late, self.delayed = name, 0, False
            return True
        return False

    def reduce(self, turns):
        """Cooldown reduction on kill: not for skills at set Cycles."""

    def delay(self, again=False):
        """Windswept: the next skill comes 1 Cycle later."""
        if again or not self.delayed:
            self.late += 1
            self.delayed = True
