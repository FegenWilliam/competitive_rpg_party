"""Dungeons and dungeon runs.

Each dungeon has its own enemies and difficulty. A run collects exp while
the party fights, and hands it out only when the run ends.
"""

from .constants import MAX_ENEMIES_PER_BATTLE


class Dungeon(object):
    def __init__(self, name, difficulty, enemies):
        self.name = name
        self.difficulty = difficulty
        self.enemies = list(enemies)   # enemy kinds that appear here (not designed yet)


class DungeonRun(object):
    def __init__(self, party, dungeon):
        self.party = party          # list of Character
        self.dungeon = dungeon
        self.pending_exp = 0
        self.finished = False

    def start_battle(self, enemies):
        if len(enemies) > MAX_ENEMIES_PER_BATTLE:
            raise ValueError("A battle can have at most {} enemies.".format(
                MAX_ENEMIES_PER_BATTLE))
        # Combat not designed yet.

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
