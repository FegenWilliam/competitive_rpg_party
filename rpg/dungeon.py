"""Dungeons and dungeon runs.

Each dungeon has its own enemies and difficulty. A run collects exp while
the party fights, and hands it out only when the run ends.

Nobody can enter while wearing gear they don't meet the requirements for.
Members left out of `members` stay home.
"""

from .constants import MAX_ENEMIES_PER_BATTLE


class Dungeon(object):
    def __init__(self, name, difficulty, enemies):
        self.name = name
        self.difficulty = difficulty
        self.enemies = list(enemies)   # enemy kinds that appear here (not designed yet)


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


class DungeonRun(object):
    """A run always ends in a wipe (there's no reason to leave early)."""

    def __init__(self, members, dungeon):
        """members: the characters going in, in turn order (set before going
        in). Anyone left out stays home.
        Raises EntryBlocked if any of them can't use their gear."""
        if not members:
            raise ValueError("At least one member has to enter.")
        problems = entry_problems(members)
        if problems:
            raise EntryBlocked(problems)
        self.party = list(members)
        self.dungeon = dungeon
        self.pending_exp = 0
        self.gold = 0          # rewards: exp, gold and loot (equipment)
        self.loot = []
        self.finished = False

    def start_battle(self, enemies):
        if len(enemies) > MAX_ENEMIES_PER_BATTLE:
            raise ValueError("A battle can have at most {} enemies.".format(
                MAX_ENEMIES_PER_BATTLE))
        # Combat not designed yet.

    def add_rewards(self, gold=0, loot=()):
        """Gold and loot (equipment) earned in a battle."""
        self.gold += gold
        self.loot.extend(loot)

    def add_exp(self, amount):
        """Exp earned during the run is held here, not given out yet."""
        self.pending_exp += amount

    def finish(self):
        """The party has wiped: hand out the run's exp now.
        Returns {character name: levels gained}."""
        if self.finished:
            raise RuntimeError("This run is already finished.")
        self.finished = True
        return dict((c.name, c.gain_exp(self.pending_exp)) for c in self.party)
