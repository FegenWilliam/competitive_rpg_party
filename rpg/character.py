"""A character: level, exp, stats, equipment slots."""

from .constants import EQUIPMENT_SLOTS, LEVEL_CAP, STATS


def exp_to_next(level):
    """Exp needed to go from `level` to `level + 1`.
    PLACEHOLDER curve until we design it."""
    return 100 * level


class Character(object):
    def __init__(self, name, level=1, exp=0, stats=None, equipment=None):
        self.name = name
        self.level = level
        self.exp = exp
        self.stats = stats or dict((s, 0) for s in STATS)
        self.equipment = equipment or dict((slot, None) for slot in EQUIPMENT_SLOTS)

    @property
    def at_cap(self):
        return self.level >= LEVEL_CAP

    def gain_exp(self, amount):
        """Add exp and level up. Only call this when a dungeon ends
        (see DungeonRun.finish) - nobody levels up mid-dungeon.
        Returns the number of levels gained."""
        if self.at_cap:
            return 0
        self.exp += amount
        gained = 0
        while not self.at_cap and self.exp >= exp_to_next(self.level):
            self.exp -= exp_to_next(self.level)
            self.level += 1
            gained += 1
        if self.at_cap:
            self.exp = 0   # extra exp at the cap is discarded
        return gained

    def to_dict(self):
        return {
            "name": self.name,
            "level": self.level,
            "exp": self.exp,
            "stats": dict(self.stats),
            "equipment": dict(self.equipment),   # items not designed yet
        }

    @classmethod
    def from_dict(cls, d):
        return cls(d["name"], d["level"], d["exp"], dict(d["stats"]), dict(d["equipment"]))
