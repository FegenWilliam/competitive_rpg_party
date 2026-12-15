"""A character: level, exp, attributes, ability points, equipment slots."""

from .attributes import derive_stats
from .constants import (ABILITY_POINTS_PER_LEVEL, ATTRIBUTES, EQUIPMENT_SLOTS,
                        LEVEL_CAP, STARTING_ABILITY_POINTS)


def exp_to_next(level):
    """Exp needed to go from `level` to `level + 1`.
    PLACEHOLDER curve until we design it."""
    return 100 * level


class Character(object):
    def __init__(self, name, level=1, exp=0, attributes=None,
                 ability_points=STARTING_ABILITY_POINTS, equipment=None):
        self.name = name
        self.level = level
        self.exp = exp
        self.attributes = attributes or dict((a, 0) for a in ATTRIBUTES)
        self.ability_points = ability_points
        self.equipment = equipment or dict((slot, None) for slot in EQUIPMENT_SLOTS)

    @property
    def at_cap(self):
        return self.level >= LEVEL_CAP

    # --- attributes / stats ------------------------------------------
    def allocate(self, attribute, points=1):
        """Spend ability points on an attribute."""
        if attribute not in ATTRIBUTES:
            raise ValueError("Unknown attribute: {}".format(attribute))
        if points < 1 or points > self.ability_points:
            raise ValueError("Can't spend {} points (have {}).".format(
                points, self.ability_points))
        self.attributes[attribute] += points
        self.ability_points -= points

    def total_attributes(self):
        """Allocated attributes. Gear bonuses get added here once gear exists."""
        return dict(self.attributes)

    def weapon_type(self):
        return None   # weapons not designed yet

    def stats(self):
        return derive_stats(self.total_attributes(), self.weapon_type())

    # --- exp ----------------------------------------------------------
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
            self.ability_points += ABILITY_POINTS_PER_LEVEL
            gained += 1
        if self.at_cap:
            self.exp = 0   # extra exp at the cap is discarded
        return gained

    # --- save/load ----------------------------------------------------
    def to_dict(self):
        return {
            "name": self.name,
            "level": self.level,
            "exp": self.exp,
            "attributes": dict(self.attributes),
            "ability_points": self.ability_points,
            "equipment": dict(self.equipment),   # items not designed yet
        }

    @classmethod
    def from_dict(cls, d):
        return cls(d["name"], d["level"], d["exp"], dict(d["attributes"]),
                   d["ability_points"], dict(d["equipment"]))
