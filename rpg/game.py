"""The main game loop: rival parties, turns, the dungeon list, the
leaderboard and the race for Demon Lord's Tokens.

A round is one turn per party, always in the same order. A turn: prep (free:
gear, points, enhancing... on the party's own Inventory), then one dungeon
run until the party wipes or clears it, then everyone respawns and it's the
next party's turn. The race is checked when a round ends, so everyone has had
the same number of runs: with TOKENS_TO_WIN tokens or more, the most tokens
wins; a tie for the most plays another round (TEMPORARY, playtest 1).

No menus here: whoever drives a party (a menu, an AI, a test) changes the
Party during its turn and calls Game.take_turn, or start_run / end_turn to
watch the battles one by one.
"""

import random

from .base_items import BASE_ITEMS, starting_weapon
from .character import Character
from .classes import BEGINNER, get_class
from .constants import PARTY_SIZE
from .dungeon import TOKENS_TO_WIN, Dungeon, DungeonRun
from .enemies import DIFFICULTY_1_BOSSES, DIFFICULTY_1_ENEMIES, DIFFICULTY_1_FINAL_BOSS
from .enhancement import item_level_for
from .loot import TOKEN_RING, Bundle, Inventory, LootFilter, roll_bundle, take_chest
from .trials import TrialPreference

MAX_PARTIES = 4
TOKEN_RING_COST = 1
# A way out for a party too weak to earn anything (designer, 2026-12-26): more
# than this many runs in a row that end on floor 1, and it gets these, once a race.
STUCK_RUNS = 5
STUCK_BUNDLES = ("rare", "normal")
STUCK_GOLD = 1000
STARTING_BUNDLES = 2       # Normal, with Level 1 gear someone can wear (designer, 2026-12-26)


def dungeon_list():
    """Every dungeon the parties can pick. Playtest 1: one, difficulty 1."""
    return [Dungeon("Dungeon 1", 1, DIFFICULTY_1_ENEMIES, DIFFICULTY_1_BOSSES,
                    final_boss=DIFFICULTY_1_FINAL_BOSS)]


class Party(object):
    """One competitor: 4 characters (in turn order), their Inventory, the
    settings picked before a run, and how the race goes for them."""

    def __init__(self, name, members, human=True):
        names = [c.name for c in members]
        if len(members) != PARTY_SIZE or len(set(names)) != PARTY_SIZE:
            raise ValueError("A party is {} characters with different names.".format(PARTY_SIZE))
        self.name = name
        self.human = human
        self.rival = None             # who plays it when it isn't human (rivals.Rival)
        self.claude = None            # played through files (claude_player.Seat)
        self.members = list(members)
        self.inventory = Inventory()
        self.loot_filter = LootFilter()
        self.trial_preference = TrialPreference()
        self.bag_sort = None          # menus.BAG_SORTS, one or two ("level up/type"); None = off
        self.formation = None         # {character name: column}; None = the default
        self.tokens = 0
        self.runs = 0
        self.clears = 0
        self.best_floor = 0           # the deepest floor reached, and the run it was
        self.best_floor_run = 0
        self.stuck_runs = 0           # in a row that ended on floor 1
        self.helped = False           # got the help for that: only once a race
        self.chests = []              # Dungeon Reward Chests still waiting for a pick

    def pick_chest(self, index):
        """Any time before the next run: the bag may need room first."""
        if not self.chests:
            raise ValueError("There's no chest to pick.")
        if index not in range(len(self.chests)):
            raise ValueError("Pick one of the chests shown, from 0.")
        chest = self.chests[index]
        take_chest(chest, self.inventory)
        self.chests = []
        return chest

    def get_starting_bundles(self):
        for _ in range(STARTING_BUNDLES):
            self.inventory.add(Bundle("normal", 1, starting=True))

    def help_if_stuck(self, floor, difficulty, rng):
        """After a run that ended on this floor. True if it got the help, which
        comes only once. No room in the bag: it comes after a later run."""
        self.stuck_runs = self.stuck_runs + 1 if floor == 1 else 0
        if self.helped or self.stuck_runs <= STUCK_RUNS or self.inventory.free_slots < len(STUCK_BUNDLES):
            return False
        for rarity in STUCK_BUNDLES:
            self.inventory.add(roll_bundle(floor, difficulty, rng=rng, rarity=rarity))
        self.inventory.gold += STUCK_GOLD
        self.helped = True
        return True

    def buy_token_ring(self, rng=random):
        """A Demon Lord's Ring(Replica) for 1 token: sets the party back in the
        race (designer, 2026-12-26). Assumed: Normal, +0, floor 100's Item Level."""
        if self.tokens < TOKEN_RING_COST:
            raise ValueError("The ring costs {} token.".format(TOKEN_RING_COST))
        base = next(b for b in BASE_ITEMS if b.name == TOKEN_RING)
        ring = base.create(item_level_for(100, 1), "normal", 1, rng)
        self.inventory.add(ring)      # InventoryFull: nothing is paid
        self.tokens -= TOKEN_RING_COST
        return ring


def new_party(name, picks, human=True, rng=random):
    """picks: [(character name, beginner class, weapon type)] x 4, in turn
    order. Each starts with that Level 1 weapon, 100 points and nothing else."""
    members = []
    for who, class_name, weapon_type in picks:
        if get_class(class_name).tier != BEGINNER:
            raise ValueError("A new character picks a beginner class.")
        c = Character(who, character_class=class_name)
        c.equip(starting_weapon(weapon_type, rng))
        members.append(c)
    return Party(name, members, human)


class Game(object):
    def __init__(self, parties, dungeons=None, seed=None):
        """parties: in turn order."""
        if not 1 <= len(parties) <= MAX_PARTIES:
            raise ValueError("1 to {} parties.".format(MAX_PARTIES))
        if len(set(p.name for p in parties)) < len(parties):
            raise ValueError("Every party needs its own name.")
        self.parties = list(parties)
        self.dungeons = dungeon_list() if dungeons is None else list(dungeons)
        self.rng = random.Random(seed)
        self.round = 1
        self.turn = 0                 # whose turn: an index into parties
        self.run = None               # the current party's run, while it's inside
        self.winner = None

    @property
    def party(self):
        """The party whose turn it is."""
        return self.parties[self.turn]

    def start_run(self, dungeon=None):
        """The current party goes in (default: the first dungeon). Raises
        EntryBlocked if someone can't use their gear: the turn goes on."""
        if self.winner is not None:
            raise RuntimeError("The race is over.")
        if self.run is not None:
            raise RuntimeError("{} is already in a dungeon.".format(self.party.name))
        p = self.party
        if p.chests:
            raise ValueError("Pick a Dungeon Reward Chest first.")
        self.run = DungeonRun(p.members, dungeon or self.dungeons[0], formation=p.formation,
                              rng=self.rng, trial_choice=p.trial_preference,
                              inventory=p.inventory, loot_filter=p.loot_filter)
        return self.run

    def end_turn(self):
        """After the run: count it, and it's the next party's turn. The last
        turn of a round may end the race. Returns the finished DungeonRun."""
        run, p = self.run, self.party
        if run is None or not run.finished:
            raise RuntimeError("The run isn't over yet.")
        self.run, p.chests = None, list(run.chests)
        p.runs += 1
        p.clears += run.cleared
        p.tokens += run.tokens
        floor = run.battles[-1].floor
        if floor > p.best_floor:
            p.best_floor, p.best_floor_run = floor, p.runs
        run.helped = p.help_if_stuck(floor, run.dungeon.difficulty, self.rng)
        self.turn += 1
        if self.turn == len(self.parties):
            self.turn = 0
            self.winner = self.race_winner()
            if self.winner is None:
                self.round += 1
        return run

    def race_winner(self):
        """At the end of a round: the party with the most tokens, if that's
        enough to win and no one else has as many. Else None: play on."""
        most = max(p.tokens for p in self.parties)
        best = [p for p in self.parties if p.tokens == most]
        return best[0] if most >= TOKENS_TO_WIN and len(best) == 1 else None

    def take_turn(self, dungeon=None):
        """The whole run at once, then the next party's turn."""
        self.start_run(dungeon).run()
        return self.end_turn()

    def play(self, prepare, max_rounds=None):
        """Until someone wins (or max_rounds are done). prepare(game, party)
        does the party's prep and returns the dungeon it goes to (None = the
        first). Returns the winner, or None."""
        while self.winner is None and (max_rounds is None or self.round <= max_rounds):
            self.take_turn(prepare(self, self.party))
        return self.winner

    def leaderboard(self):
        """Parties, best first: most tokens, then the deepest floor, then who
        got that deep in fewer runs (the last two: assumed)."""
        return sorted(self.parties, key=lambda p: (-p.tokens, -p.best_floor, p.best_floor_run))
