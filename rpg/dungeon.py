"""Dungeons and dungeon runs.

Each dungeon has its own enemies and difficulty. A run fights battle after
battle - floors of 4 battles and a boss room - until the party wipes or
clears all 100 floors. Clearing floor 100 grants the dungeon's own
special clear reward.
HP and MP carry over between battles; after each boss room the survivors
heal 10% of max HP and MP. Dead members stay down.

Reward Counting: a battle counts for exp, gold and loot when the enemies
are wiped - the party wins, or both sides are wiped at once (the run still
ends then). A battle the party loses doesn't count.

Exp is handed out right away, battle by battle (2026-12-21; it used to
be held until the run ended). Level ups still give Attribute Points,
but they can't be spent inside a dungeon. Nobody can enter while wearing gear they
don't meet the requirements for. Members left out of `members` stay home.
"""

import random

from .battle import ALLY, Battle
from .combat import (check_formation, floor_of, heal_between_floors,
                     is_boss_battle, place_enemies)
from .constants import MAX_ENEMIES_PER_BATTLE
from .enemies import EnemyTemplate, Spawn, enemy_count, pick, pick_alone
from .trials import (FOURTH_CHEST, GUARANTEED_BUNDLES, TRIALS, TrialSet, apply_to_enemy,
                     secret_rewards, weights_for)

# TEMPORARY, first playtest only: clearing floor 100 gives Demon Lord's
# Tokens - 1, or 2 / 3 with enough Trial Difficulty (600 / 700, confirmed
# 2026-12-18).
# The first party to collect TOKENS_TO_WIN wins the playtest.
TOKEN = "Demon Lord's Token"
TOKEN_THRESHOLDS = ((700, 3), (600, 2), (0, 1))   # (Trial Difficulty at least, tokens)
TOKENS_TO_WIN = 10


def tokens_for(trial_difficulty):
    for least, tokens in TOKEN_THRESHOLDS:
        if trial_difficulty >= least:
            return tokens
    return 0

FLOORS_PER_DUNGEON = 100


def area_level(floor):
    """Area Level: the character level equivalent of a floor's monsters.
    Playtest 1: half the floor (floor 100 = 50). DRAFT - may change, or
    grow with difficulty once the level cap does."""
    if floor < 1:
        raise ValueError("Floors start at 1.")
    return (floor + 1) // 2

# Equipment drop rarity by floor (difficulty 1; "about something like
# this" - DRAFT). Not used yet: loot comes with the rewards session.
# Unique items are separate (rare loot only).
DROP_RARITY_WEIGHTS = (
    (40, {"normal": 60, "rare": 35, "epic": 5}),
    (80, {"normal": 40, "rare": 40, "epic": 15, "legendary": 5}),
    (FLOORS_PER_DUNGEON, {"normal": 20, "rare": 40, "epic": 30, "legendary": 10}),
)


def drop_rarity_weights(floor, lucky_roll=0):
    """{rarity: weight %} for an equipment drop on this floor.

    Lucky Roll X% (the party's) is a flat rarity increase, as a cascade:
    X% moves from Normal to Rare, half of that moves on from Rare to Epic,
    and half again from Epic to Legendary (where the floor drops it). Net:
    Rare +X/2, Epic +X/4, Legendary +X/4 (Epic +X/2 with no Legendary).
    Once Normal is empty, the rest keeps moving up: it takes from the
    lowest rarity left (Rare, then Epic) the same way."""
    weights = None
    for last_floor, w in DROP_RARITY_WEIGHTS:
        if floor <= last_floor:
            weights = dict(w)
            break
    if weights is None:
        weights = dict(DROP_RARITY_WEIGHTS[-1][1])
    order = [r for r in ("normal", "rare", "epic", "legendary") if r in weights]
    left = lucky_roll
    for start in range(len(order) - 1):
        if left <= 0:
            break
        moved = min(left, weights[order[start]])
        left -= moved
        for i in range(start, len(order) - 1):
            weights[order[i]] -= moved
            weights[order[i + 1]] += moved
            moved = moved / 2.0
    return weights


def always_take(offered, run):
    """Default Trial choice: take the first of the Trials offered."""
    return offered[0] if offered else None


# Exp per enemy (2026-12-25): a normal enemy's exp by floor section (1-20,
# 21-40...), a boss 5x that, +5% of it per Area Level above 1 (like stats).
ENEMY_EXP = (10, 20, 35, 55, 80)
BOSS_EXP_TIMES = 5
EXP_GROWTH_PERCENT = 5
# Exp penalty by Area Level (designer, 2026-12-25): full exp within 10 levels
# of it, both ways; -10% per level beyond that, never below 5%.
EXP_FULL_WITHIN = 10
EXP_PENALTY_PERCENT = 10
EXP_MIN_PERCENT = 5
# TEMPORARY (playtest 1): these floors have no penalty.
EXP_NO_PENALTY_FLOORS = range(95, 101)


def enemy_exp(floor, boss=False, percents=(100,)):
    """Exp of these enemies on this floor, before bonuses and the penalty.
    percents: each one's own % (enemies.EXP_PERCENT). Rounded down once, for
    all of them together."""
    base = ENEMY_EXP[min((floor - 1) // 20, len(ENEMY_EXP) - 1)]
    exp = base * (BOSS_EXP_TIMES if boss else 1) * sum(percents)
    return exp * (100 + EXP_GROWTH_PERCENT * (area_level(floor) - 1)) // 10000


def exp_percent(level, floor):
    """% of a floor's exp a character of this level gets."""
    if floor in EXP_NO_PENALTY_FLOORS:
        return 100
    beyond = max(0, abs(level - area_level(floor)) - EXP_FULL_WITHIN)
    return max(EXP_MIN_PERCENT, 100 - EXP_PENALTY_PERCENT * beyond)


# Crystal drops (designer, 2026-12-26): every enemy beaten has its own chance,
# {kind: (% normal enemy, % boss)}. Loot bonus raises the chance, Bundles' too.
# Mod crystals: tuned to about 25 / 15 / 10 / 8 / 1.5 per full clear without
# Trials (Enhancement: 63).
CRYSTAL_DROP_PERCENT = {
    "enhancement_crystals": (1, 5),
    "upgrade_crystals": (0.4, 2),
    "removal_crystals": (0.24, 1.2),
    "reforging_crystals": (0.16, 0.8),
    "polishing_crystals": (0.125, 0.625),
    "altering_crystals": (0.125, 0.625),       # the same as Polishing (designer)
    "transcendence_crystals": (0.025, 0.125),
}
CRYSTALS_PER_DROP = 1
# EXPERIMENTAL potions, the same way (designer, 2026-12-26). Each kind.
POTION_DROP_PERCENT = {"hp_potions": (0.1, 1), "mp_potions": (0.1, 1)}
# Bundles, the same way (designer, 2026-12-26): (% normal enemy, % boss).
BUNDLE_DROP_PERCENT = (0.5, 3)
# Every boss always drops one (designer, 2026-12-26: so there's no Bundle drought).
SURE_BUNDLE_FLOORS = range(1, 101)
# % loot bonus per Area Level above 1, added to the party's (floor 100: +539%).
LOOT_PER_AREA_LEVEL = 11


def drop_percent(percent, loot_bonus=0):
    """A drop chance with the party's % loot bonus: 1% at +700% = 8%."""
    return min(100.0, percent * (100 + loot_bonus) / 100.0)


def roll_crystals(count, boss, loot_bonus, rng, chances=None):
    """{kind: amount} dropped by `count` beaten enemies. chances: another
    table than the crystals' (POTION_DROP_PERCENT)."""
    found = {}
    for kind, percents in (CRYSTAL_DROP_PERCENT if chances is None else chances).items():
        chance = drop_percent(percents[1 if boss else 0], loot_bonus)
        n = sum(CRYSTALS_PER_DROP for _ in range(count) if rng.random() * 100 < chance)
        if n:
            found[kind] = n
    return found


def roll_bundles(count, floor, difficulty, boss, loot_bonus, lucky_roll, rng):
    """[Bundle] dropped by `count` beaten enemies."""
    from .loot import roll_bundle
    chance = drop_percent(BUNDLE_DROP_PERCENT[1 if boss else 0], loot_bonus)
    if boss and floor in SURE_BUNDLE_FLOORS:
        chance = 100
    return [roll_bundle(floor, difficulty, lucky_roll, rng=rng)
            for _ in range(count) if rng.random() * 100 < chance]


# Gold per enemy beaten, any floor (designer, 2026-12-26), before bonuses.
ENEMY_GOLD, BOSS_GOLD = 10, 100


def guaranteed_drops(enemies, floor, difficulty, lucky_roll, rng):
    """([Bundle], {crystal kind: amount}) these beaten enemies always drop
    (enemies.DROPS), on top of the rolls."""
    from .loot import roll_bundle
    bundles, crystals = [], {}
    for enemy in enemies:
        for kind, what in enemy.drops.items():
            if kind == "bundle":
                bundles.append(roll_bundle(floor, difficulty, lucky_roll, rng=rng,
                                           rarity=None if what == "floor" else what))
            else:
                crystals[kind] = crystals.get(kind, 0) + rng.randint(*what)
    return bundles, crystals


def default_rewards(enemies, floor, boss):
    """(exp, gold, loot). Bundles are rolled by the run (roll_bundles): they
    need its loot bonus."""
    usual = BOSS_GOLD if boss else ENEMY_GOLD
    gold = sum(usual if e.gold is None else e.gold for e in enemies)
    return enemy_exp(floor, boss, [e.exp for e in enemies]), gold, []


class Dungeon(object):
    def __init__(self, name, difficulty, enemies, boss=None, lineup=None, rewards=None,
                 clear_reward=None, floors=FLOORS_PER_DUNGEON, final_boss=None):
        """enemies: Spawns (or plain templates/Enemies, open on every floor)
        for normal battles. boss: the boss pool, Spawns the same way (or one
        template/Enemy). final_boss: the unique last-floor boss (a template
        or Enemy); stall damage can't kill it. Without one the boss pool is
        used. lineup(dungeon, floor, boss_room, rng) -> [Enemy] and
        rewards(enemies, floor, boss_room) -> (exp, gold, loot) can replace
        the defaults (default_rewards: exp only so far). clear_reward: the special
        reward for clearing the last floor (not designed yet). difficulty
        feeds stall damage and Floor Trials."""
        self.name = name
        self.difficulty = difficulty
        self.enemies = [_spawn(e) for e in enemies]
        if boss is None:
            boss = []
        elif not isinstance(boss, (list, tuple)):
            boss = [boss]
        self.bosses = [_spawn(b) for b in boss]
        self.final_boss = final_boss
        self.lineup_rule = lineup
        self.rewards_rule = rewards or default_rewards
        self.clear_reward = clear_reward
        self.floors = floors

    def lineup(self, floor, boss_room, rng, extra_min=0, extra_max=0):
        """The enemies of one battle: 2-4 (Floor Trials can add, max 8)
        picked by chance from what spawns on this floor; a boss room holds
        only one boss."""
        if self.lineup_rule is not None:
            return self.lineup_rule(self, floor, boss_room, rng)
        if boss_room:
            if floor >= self.floors and self.final_boss is not None:
                return [_create(self.final_boss, floor, final_boss=True)]
            if not self.bosses:
                raise ValueError("{} has no boss.".format(self.name))
            return [_create(pick(self.bosses, floor, rng), floor)]
        alone = pick_alone(self.enemies, floor, rng)
        if alone is not None:                 # Legendary Mimic: nothing else, Trials or not
            return [_create(alone, floor)]
        return [_create(pick(self.enemies, floor, rng), floor)
                for _ in range(enemy_count(floor, rng, extra_min, extra_max))]

    def rewards(self, enemies, floor, boss_room):
        return self.rewards_rule(enemies, floor, boss_room)


def _spawn(entry):
    return entry if isinstance(entry, Spawn) else Spawn(entry)


def _create(entry, floor, final_boss=False):
    """A fresh Enemy from a template, at the floor's Area Level; a plain
    Enemy is used as is."""
    if isinstance(entry, EnemyTemplate):
        return entry.create(final_boss=final_boss, area_level=area_level(floor))
    if final_boss:
        entry.final_boss = True
    return entry


class EntryBlocked(Exception):
    def __init__(self, problems):
        self.problems = problems    # {character name: {slot: {attr: (needed, have)}}}
        super(EntryBlocked, self).__init__(describe_entry_problems(problems))


def entry_problems(members):
    """{character name: unmet requirements} for everyone who can't enter."""
    problems = {}
    for c in members:
        unmet = c.unmet_requirements()
        if unmet:
            problems[c.name] = unmet
    return problems


def describe_entry_problems(problems):
    lines = []
    for name, slots in problems.items():
        for slot, unmet in slots.items():
            for attr, (needed, have) in unmet.items():
                lines.append("{}: {} needs {} {} (has {})".format(
                    name, slot, needed, attr, have))
    return "; ".join(lines)


class BattleRecord(object):
    """What happened in one battle of the run."""

    def __init__(self, number, floor, boss_room, result):
        self.number = number
        self.floor = floor
        self.boss_room = boss_room
        self.result = result
        self.reward_counting = result.reward_counting
        self.rewards = (0, 0, [])     # (exp, gold, loot) if it counted
        self.loot_bonus = 0           # % on drop chances (Trials, accessories, Lucky, Area Level)
        self.crystals = {}            # {kind: amount} dropped
        self.potions = {}
        self.lucky_roll = 0           # % party Lucky Roll chance, for the rewards session


class DungeonRun(object):
    """A run ends in a wipe or by clearing the last floor (there's no
    reason to leave early)."""

    def __init__(self, members, dungeon, formation=None, rng=None, trial_choice=None,
                 inventory=None, loot_filter=None):
        """members: the characters going in, in turn order (set before going
        in). Anyone left out stays home. formation: {name: party-row
        column}; default columns 1, 3, 5, 7. trial_choice(offered names, run)
        -> the name to take after a boss, or None to pass; usually a
        TrialPreference (default: always take the first offered).
        Raises EntryBlocked if any of them can't use their gear."""
        if not members:
            raise ValueError("At least one member has to enter.")
        problems = entry_problems(members)
        if problems:
            raise EntryBlocked(problems)
        self.party = list(members)
        for c in self.party:                  # Immortality is ready when a run starts
            c.immortality_ready = True
            c.bloodthirst_stacks = 0          # Bloodthirst counts this run's kills
            c.divine_used = {}                # Divine skills: once per floor
            c.divine_form_floor = None
            c.divine_barrage = None
            c.primordial_fire = None
            c.primordial_storm = None
            c.golem = None
            c.no_revive = False
            c.irene_favour = 0                # Irene's Favour: lasts the run
            c.open_sheet()                    # stats: worked out once, here
        self.dungeon = dungeon
        if formation is None:
            formation = dict((c.name, 1 + 2 * i) for i, c in enumerate(self.party))
        self.tiles = check_formation(formation)
        missing = [c.name for c in self.party if c.name not in self.tiles]
        if missing:
            raise ValueError("No starting tile for: {}".format(", ".join(missing)))
        self.rng = rng or random.Random()
        self.exp_earned = 0    # this run's exp, before personal bonuses
        self.levels = dict((c.name, 0) for c in self.party)   # levels gained
        for c in self.party:
            c.in_dungeon = True                # no Attribute Points spent inside
        self.gold = 0          # rewards: exp, gold and loot (Bundles, items)
        # The party's Inventory (60 slots; a new one if none is given): what
        # drops goes straight in, as its LootFilter says.
        from .loot import Inventory
        self.inventory = Inventory() if inventory is None else inventory
        self.loot_filter = loot_filter
        self.loot = []         # this run's Bundles and items still carried
        self.left_behind = []  # ignored, no room, or swapped out
        self.crystals = {}     # {kind: how many were picked up this run}, potions too
        self.battles = []      # BattleRecord per battle fought
        self.hp = {}           # name -> current HP / MP (None = full)
        self.mp = {}
        self.finished = False
        self.levels_gained = None
        self.trials = TrialSet()
        self.trial_choice = trial_choice or always_take
        self.next_boss_bundles = None   # (rarity, how many) a Trial guarantees
        self.cleared = False   # cleared all floors
        self.clear_reward = None
        self.chests = []       # floor 100's Dungeon Reward Chests (3, a secret adds 1): pick_chest
        self.secret_rewards = []   # [(secret name, reward)] earned on a clear
        self.tokens = 0            # Demon Lord's Tokens (temporary playtest item)
        self.helped = False        # stuck on floor 1: got help (Party.help_if_stuck)

    def start_battle(self, enemies):
        if len(enemies) > MAX_ENEMIES_PER_BATTLE:
            raise ValueError("A battle can have at most {} enemies.".format(
                MAX_ENEMIES_PER_BATTLE))

    def alive(self):
        return [c for c in self.party if self.hp.get(c.name) is None or self.hp[c.name] > 0]

    def fight_next(self):
        """Fight the next battle. Returns its BattleRecord."""
        if self.finished:
            raise RuntimeError("This run is already finished.")
        number = len(self.battles) + 1
        floor, boss_room = floor_of(number), is_boss_battle(number)
        effects = self.trials.enemy_effects(boss_room)
        if self.dungeon.lineup_rule is not None:
            enemies = self.dungeon.lineup(floor, boss_room, self.rng)
        else:
            enemies = self.dungeon.lineup(floor, boss_room, self.rng,
                                          effects.get("min_enemies", 0),
                                          effects.get("max_enemies", 0))
        for e in enemies:
            apply_to_enemy(e, effects)
        self.start_battle(enemies)
        allies = [(c, self.tiles[c.name], self.hp.get(c.name), self.mp.get(c.name))
                  for c in self.party]        # the dead too, at 0 HP: for Revival
        placed = list(zip(enemies, place_enemies(enemies, self.rng)))
        fires = [c for c in self.party if c.primordial_fire is not None
                 and c.primordial_fire[2] == floor]      # dead casters' too
        storms = [c for c in self.party if c.primordial_storm is not None
                  and c.primordial_storm[2] == floor]
        result = Battle(allies, placed, self.rng, floor=floor,
                        difficulty=self.dungeon.difficulty, fires=fires,
                        storms=storms, potions=self.inventory).run()
        for name, (hp, mp) in result.allies.items():
            self.hp[name], self.mp[name] = hp, mp
        record = BattleRecord(number, floor, boss_room, result)
        self.battles.append(record)
        if record.reward_counting:
            beaten = [e for e in enemies if not any(e is f for f in result.fled)]
            exp, gold, loot = self.dungeon.rewards(beaten, floor, boss_room)
            bonus = dict(self.trials.reward_bonus())   # Trials: exp for the party
            for c in self.alive():          # gold / loot gear, like Trials
                for key, n in c.party_bonus().items():
                    bonus[key] = bonus.get(key, 0) + n
            exp = exp * (100 + bonus["exp"]) // 100    # personal exp: in add_exp
            finders = sum(c.gold_bonus() for c in self.alive())    # Gold Finder
            gold = gold * (100 + bonus["gold"] + finders) // 100
            # Loot %: Trials, accessories, Lucky, Area Level. Raises drop chances.
            record.loot_bonus = (bonus.get("loot", 0) + sum(c.loot_bonus() for c in self.alive())
                                 + LOOT_PER_AREA_LEVEL * (area_level(floor) - 1))
            record.lucky_roll = bonus.get("lucky_roll", 0)     # party's, for loot later
            if self.dungeon.rewards_rule is default_rewards:
                loot = list(loot) + roll_bundles(len(beaten), floor, self.dungeon.difficulty,
                                                 boss_room, record.loot_bonus,
                                                 record.lucky_roll, self.rng)
                sure, sure_crystals = guaranteed_drops(
                    beaten, floor, self.dungeon.difficulty, record.lucky_roll, self.rng)
                loot += sure
                if boss_room and self.next_boss_bundles:
                    from .loot import roll_bundle
                    rarity, count = self.next_boss_bundles
                    loot += [roll_bundle(floor, self.dungeon.difficulty, rng=self.rng,
                                         rarity=rarity) for _ in range(count)]
                    self.next_boss_bundles = None
            else:
                sure_crystals = {}
            record.rewards = (exp, gold, list(loot))
            self.add_exp(exp, floor)
            record.crystals = roll_crystals(len(beaten), boss_room, record.loot_bonus, self.rng)
            for kind, n in sure_crystals.items():
                record.crystals[kind] = record.crystals.get(kind, 0) + n
            record.potions = roll_crystals(len(beaten), boss_room, record.loot_bonus, self.rng,
                                           POTION_DROP_PERCENT)
            for found in (record.crystals, record.potions):
                for kind, n in found.items():
                    self.pick_up_crystals(kind, n)
            self.add_rewards(gold, loot)
        if result.winner != ALLY:
            self.levels_gained = self.finish()
        elif boss_room and floor >= self.dungeon.floors:
            self.cleared = True
            self.clear_reward = self.dungeon.clear_reward
            if floor == FLOORS_PER_DUNGEON and self.dungeon.rewards_rule is default_rewards:
                from .loot import either_chest, roll_chests
                self.chests = roll_chests(floor, self.dungeon.difficulty, record.lucky_roll,
                                          self.rng)
            self.secret_rewards = secret_rewards(self.dungeon.difficulty, self.trials.grades)
            if self.chests and FOURTH_CHEST in [reward for _, reward in self.secret_rewards]:
                self.chests.append(either_chest(floor, self.dungeon.difficulty,
                                                record.lucky_roll, self.rng))
            self.tokens = tokens_for(self.trials.difficulty)
            self.levels_gained = self.finish()
        elif boss_room:
            self.heal_floor()
            for c in self.party:              # Immortality's cooldown: 1 floor
                c.immortality_ready = True
            self.offer_trial(floor + 1)
        return record

    def offer_trial(self, next_floor):
        """After a boss: 3 Trials at random for the next floor; the Trial
        Preference takes one or passes. Returns the name taken, or None."""
        challenger = sum(c.sheet().get("challenger", 0) for c in self.alive())
        offered = self.trials.offer(self.dungeon.difficulty, next_floor, self.rng,
                                    challenger=challenger)
        if not offered:
            return None
        titles = [TRIALS[n].title(self.trials.next_grade(n)) for n in offered]
        name = self.trial_choice(list(offered), self)
        if name is not None and name not in offered:
            raise ValueError("{} wasn't offered.".format(name))
        taken = None
        if name is not None:
            taken = TRIALS[name].title(self.trials.next_grade(name))
            weight = weights_for(self.dungeon.difficulty, next_floor)[name]
            grade = self.trials.take(name, weight)
            text = TRIALS[name].grade(grade)["reward"].get("guarantee")
            self.next_boss_bundles = GUARANTEED_BUNDLES[text] if text else None
        self.trials.history.append((next_floor - 1, titles, taken))
        return name

    def heal_floor(self):
        """Between floors: survivors heal 10% of max HP and MP."""
        for c in self.alive():
            hp, mp = self.hp.get(c.name), self.mp.get(c.name)
            stats = c.sheet()
            if hp is not None:
                self.hp[c.name] = heal_between_floors(hp, stats["hp"])
            if mp is not None:
                self.mp[c.name] = heal_between_floors(mp, stats["mp"])
            if c.golem is not None:           # only MP: a golem can't be healed
                c.golem.mp = heal_between_floors(c.golem.mp, c.golem.stats()["mp"])

    def run(self):
        """Fight until the party wipes or clears the last floor.
        Returns {name: levels gained}."""
        while not self.finished:
            self.fight_next()
        return self.levels_gained

    @property
    def floors_cleared(self):
        return sum(1 for b in self.battles if b.boss_room and b.result.winner == ALLY)

    def pick_chest(self, index):
        """Take one of the Dungeon Reward Chests; the others are gone.
        Its reward joins the run's. Gold bonuses don't count (assumed)."""
        if not self.chests:
            raise ValueError("There's no chest to pick.")
        if index not in range(len(self.chests)):
            raise ValueError("Pick one of the chests shown, from 0.")
        chest = self.chests[index]
        if chest.item is not None:
            self.inventory.add(chest.item)     # InventoryFull: make room first
            self.loot.append(chest.item)
        elif chest.currency == "gold":
            self.add_rewards(chest.amount)
        else:
            if not self.inventory.fits_crystals({chest.currency: chest.amount}):
                from .loot import InventoryFull
                raise InventoryFull("No room for the crystals.")
            self.add_crystals(chest.currency, chest.amount)
        self.chests = []
        return chest

    def pick_up_crystals(self, kind, amount):
        """Dropped crystals: as many as the LootFilter wants."""
        if self.loot_filter is not None:
            amount = self.loot_filter.wants_crystals(kind, amount, self.inventory.crystals(kind))
        self.add_crystals(kind, amount)

    def add_crystals(self, kind, amount):
        """Crystals into the Inventory; what doesn't fit is left behind."""
        kept = amount - self.inventory.add_crystals(kind, amount)
        if kept:
            self.crystals[kind] = self.crystals.get(kind, 0) + kept

    def add_rewards(self, gold=0, loot=()):
        """Gold and loot (equipment) earned in a battle."""
        self.gold += gold
        self.inventory.gold += gold
        for thing in loot:
            took, out = self.inventory.pick_up_or_swap(thing, self.loot_filter)
            if out is not None:
                self.left_behind.append(out)
                self.loot = [t for t in self.loot if t is not out]
            (self.loot if took else self.left_behind).append(thing)

    def add_exp(self, amount, floor=None):
        """Exp earned in a battle: every member still alive gets it right
        away (with their personal exp bonus), and the same amount as Mastery
        EXP (class perks and rings on top instead). The dead get nothing. floor:
        where it was earned, for the exp penalty (None = no penalty)."""
        self.exp_earned += amount
        for c in self.alive():
            percent = 100 if floor is None else exp_percent(c.level, floor)
            exp = amount * percent // 100
            self.levels[c.name] += c.gain_exp(c.character_exp_with_bonus(exp))
            c.gain_mastery_exp(exp)

    def finish(self):
        """The run is over (wipe or clear). Returns {character name: levels
        gained during the run}."""
        if self.finished:
            raise RuntimeError("This run is already finished.")
        self.finished = True
        for c in self.party:
            c.in_dungeon = False
            c.golem = None
            c.close_sheet()
        return dict(self.levels)
