"""Unique weapon mechanics.

Enemy line: up to 8 positions in a row, 1 2 3 4 5 6 7 8 (index 0-7 here).
"""

# --- Sword: Cleave -------------------------------------------------------
# Only the sword's basic attack cleaves, never skills.
# Cleave works outward from the target in rings:
#   ring 1 = the two neighbours (4 and 6 when hitting 5)
#   ring 2 = the next two out (3 and 7), and so on.
# Every 2 cleave hits a whole ring; an odd point left over hits the
# lower-HP enemy of the next ring.
#   cleave 1: lower-HP of 4/6     cleave 2: 4 and 6
#   cleave 3: 4, 6 + lower of 3/7 cleave 4: 3, 4, 6, 7
#
# Edge-case rules (confirmed):
#   - Empty or dead positions are not hit, and cleave does not skip
#     past them to the next enemy.
#   - At the edge of the line, the missing side is simply lost.
#   - HP tie for the lower-HP pick: the left one (lower position).
#   - Cleaved enemies take the same damage as the main target.


def cleave_targets(enemy_hp, target, cleave):
    """enemy_hp: list of HP per position (None or <= 0 = empty/dead).
    target: index of the enemy attacked.
    Returns the indices of the extra enemies hit, in position order."""
    def alive(i):
        return 0 <= i < len(enemy_hp) and enemy_hp[i] is not None and enemy_hp[i] > 0

    hits = []
    remaining = cleave
    distance = 1
    while remaining > 0 and distance < len(enemy_hp):
        ring = [i for i in (target - distance, target + distance) if alive(i)]
        if remaining >= 2:
            hits.extend(ring)
            remaining -= 2
        else:
            if ring:
                hits.append(min(ring, key=lambda i: (enemy_hp[i], i)))
            remaining -= 1
        distance += 1
    return sorted(hits)


# --- Bow: Barrage --------------------------------------------------------
# Barrage stacks = how many times a bow's basic attack hits.
#   - The first attack on a target hits once (stacks start at 1).
#   - Each further basic attack on the same target adds `gain` stacks,
#     up to `cap`.
#     e.g. gain 2 (base 1 + 1), cap 10: 1, 3, 5, 7, 9, 10, 10...
#   - Switching target keeps only `save` stacks; the first attack on the
#     new target then adds the usual 1 on top.
#     e.g. save 1, cap 2: once built, every attack hits 2 even when
#     switching. Higher caps need more save to keep up.
#   - A skill on the same target keeps the stacks but doesn't add any
#     (unless the skill says so). A skill on another target is a switch.
#   - Bows have no Extra Attack Meter (like axes; designer, 2026-12-24): a bow
#     never gets Extra Attacks. Its Extra Attack raises the Barrage stats
#     instead: +1 Cap per 5, +1 Gain per 10, +1 Save per 15.
BASE_BARRAGE_GAIN = 1
BASE_BARRAGE_CAP = 2
BASE_BARRAGE_SAVE = 0
EXTRA_ATTACK_PER_CAP = 5
EXTRA_ATTACK_PER_GAIN = 10
EXTRA_ATTACK_PER_SAVE = 15


def extra_attack_barrage(extra_attack):
    """The (gain, cap, save) a bow gets from its Extra Attack."""
    points = max(0, extra_attack)
    return (points // EXTRA_ATTACK_PER_GAIN, points // EXTRA_ATTACK_PER_CAP,
            points // EXTRA_ATTACK_PER_SAVE)


class BarrageTracker(object):
    """One per bow user, kept for the whole battle."""

    def __init__(self, last_target=None, stacks=0):
        self.last_target = last_target
        self.stacks = stacks

    def now(self, floor=0):
        """The stacks there are; Minimum Barrage (floor) counts even before
        the first attack."""
        return max(self.stacks, floor)

    def next_hits(self, target, gain, cap, save, floor=0):
        """Stacks (= hits) of a basic attack on target."""
        if target == self.last_target:
            return min(self.now(floor) + gain, cap)
        return min(max(min(self.now(floor), save) + 1, floor), cap)

    def _switch_to(self, target, save, floor=0):
        self.stacks = max(min(self.now(floor), save), floor)
        self.last_target = target

    def attack(self, target, gain=BASE_BARRAGE_GAIN, cap=BASE_BARRAGE_CAP,
               save=BASE_BARRAGE_SAVE, bar_hits=1, floor=0):
        """Call once per basic attack. bar_hits is 2 when the extra-attack
        meter triggers. Returns the total number of hits."""
        self.stacks = self.next_hits(target, gain, cap, save, floor)
        self.last_target = target
        return self.stacks * bar_hits

    def skill(self, target, save=BASE_BARRAGE_SAVE, adds=0, cap=BASE_BARRAGE_CAP,
              floor=0):
        """Call when the bow user uses a skill on a target. Keeps stacks on
        the same target; `adds` is for skills that say they build barrage."""
        if target != self.last_target:
            self._switch_to(target, save, floor)
        self.stacks = min(self.now(floor) + adds, cap)


# --- Dagger (subweapon): Follow Up ---------------------------------------
# After an attack (basic attack or skill) on an enemy right beside you -
# up, down, left or right - the dagger attacks one extra time. Any main
# weapon counts (unarmed too) EXCEPT a staff or a tome.
#   - At most once per turn, unless something says otherwise.
#   - It fills the Extra Attack Meter at half the normal rate
#     (ExtraAttackMeter.follow_up) and is never doubled by the meter.
#   - Axe users have no meter: the Follow Up is just extra damage.
NO_FOLLOW_UP_WEAPONS = ("staff", "tome")


def is_beside(a, b):
    """True if tile b is directly up, down, left or right of tile a."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1


def follow_up_triggers(subweapon_type, weapon_type, attacker, target):
    """attacker/target are (row, col) tiles. weapon_type: the main weapon's
    OWN type (a tome is "tome", whatever it mimics; None = unarmed).
    True if this attack qualifies for a dagger Follow Up (ignoring the
    once-per-turn limit)."""
    if subweapon_type != "dagger":
        return False
    if weapon_type in NO_FOLLOW_UP_WEAPONS:
        return False
    return is_beside(attacker, target)


class FollowUpTracker(object):
    """One per dagger user; enforces once per turn."""

    def __init__(self, per_turn=1):
        self.per_turn = per_turn   # raise this for effects that "say otherwise"
        self.used = 0

    def new_turn(self):
        self.used = 0

    def try_follow_up(self, subweapon_type, weapon_type, attacker, target):
        """True (and counts it) if the dagger follows up this attack."""
        if self.used >= self.per_turn:
            return False
        if not follow_up_triggers(subweapon_type, weapon_type, attacker, target):
            return False
        self.used += 1
        return True


# --- Marks: Aggression and Turtle stacks ---------------------------------
# Call end_turn once per turn for the mark's wearer.
#   aggression: +1 stack if you end the turn next to an enemy (any of the 8
#     surrounding tiles). If the enemy you were next to was killed (and is
#     gone), stacks are kept. Otherwise not being next to an enemy resets.
#   turtle: +1 stack if you didn't move by choice this turn; any chosen
#     move resets it. Knockback doesn't count as moving.


def is_near(a, b):
    """True if tiles a and b touch (including diagonally)."""
    return a != b and abs(a[0] - b[0]) <= 1 and abs(a[1] - b[1]) <= 1


class MarkTracker(object):
    def __init__(self, mark_type, cap, stacks=0):
        self.mark_type = mark_type
        self.cap = cap
        self.stacks = stacks

    def end_turn(self, near_enemy=False, killed=False, moved_by_choice=False):
        if self.mark_type == "aggression":
            if near_enemy:
                self.stacks = min(self.stacks + 1, self.cap)
            elif not killed:
                self.stacks = 0
        elif self.mark_type == "turtle":
            if moved_by_choice:
                self.stacks = 0
            else:
                self.stacks = min(self.stacks + 1, self.cap)
        return self.stacks


# --- Armor Break ---
# "Attacks from this weapon reduce enemy defense by N": applies on EVERY
# hit and stacks on that enemy. Hitting the same enemy over and over is a
# commitment with a dagger. It lowers PHYSICAL defense only and lasts the
# whole battle.


class ArmorBreakTracker(object):
    """Physical defense taken off each enemy by Armor Break this battle."""

    def __init__(self):
        self.reduced = {}   # enemy id -> total defense reduction

    def hit(self, enemy, amount):
        """Record one Armor Break hit; returns that enemy's total reduction."""
        self.reduced[enemy] = self.reduced.get(enemy, 0) + amount
        return self.reduced[enemy]

    def defense(self, enemy, base_defense):
        """The enemy's physical defense after Armor Break (never below 0)."""
        return max(0, base_defense - self.reduced.get(enemy, 0))
