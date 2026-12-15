"""A party: 4 heroes owned by one competitor (human or AI)."""

from . import config
from .hero import Hero, create_hero
from .items import Item

HUMAN = "human"
AI = "ai"

PARTY_COLORS = ["cyan", "yellow", "magenta", "green"]


class Party(object):
    def __init__(self, name, controller, heroes, gold=config.STARTING_GOLD,
                 stash=None, renown=0, record=None, ai_style=None, color="white"):
        self.name = name
        self.controller = controller
        self.heroes = heroes
        self.gold = gold
        self.stash = stash or []          # unequipped items
        self.renown = renown              # leaderboard score
        self.ai_style = ai_style          # only for AI parties
        self.color = color
        self.record = record or {
            "crawls": 0, "floors_cleared": 0, "kills": 0, "bosses": 0,
            "deepest": 0, "gold_earned": 0, "records_set": 0,
        }

    @property
    def is_human(self):
        return self.controller == HUMAN

    def label(self):
        from .ui import c
        tag = "" if self.is_human else " (AI)"
        return c(self.name + tag, self.color)

    def gear_score(self):
        return sum(h.gear_score() for h in self.heroes)

    def avg_level(self):
        return sum(h.level for h in self.heroes) / float(len(self.heroes))

    def unspent_points(self):
        return sum(h.stat_points for h in self.heroes)

    def remove_from_stash(self, item):
        self.stash = [i for i in self.stash if i.uid != item.uid]

    def to_dict(self):
        return {
            "name": self.name, "controller": self.controller,
            "heroes": [h.to_dict() for h in self.heroes],
            "gold": self.gold, "stash": [i.to_dict() for i in self.stash],
            "renown": self.renown, "record": dict(self.record),
            "ai_style": self.ai_style, "color": self.color,
        }

    @classmethod
    def from_dict(cls, d):
        return cls(d["name"], d["controller"],
                   [Hero.from_dict(h) for h in d["heroes"]],
                   d["gold"], [Item.from_dict(i) for i in d["stash"]],
                   d["renown"], dict(d["record"]), d.get("ai_style"),
                   d.get("color", "white"))


def create_party(rng, name, controller, classes, color="white", ai_style=None):
    heroes = []
    for cls_name in classes:
        heroes.append(create_hero(rng, cls_name, used_names=[h.name for h in heroes]))
    return Party(name, controller, heroes, color=color, ai_style=ai_style)
