"""The town shop. It's shared: an item one party buys is gone for everyone.
Restocks at the start of each round."""

from . import config
from .items import Item, generate_item


class Shop(object):
    def __init__(self, items=None, level=1):
        self.items = items or []
        self.level = level

    def restock(self, rng, level):
        self.level = max(1, level)
        self.items = [generate_item(rng, self.level, luck=0.3)
                      for _ in range(config.SHOP_SIZE)]

    def buy(self, party, index):
        """Returns (ok, message)."""
        if not 0 <= index < len(self.items):
            return False, "No such item."
        item = self.items[index]
        if party.gold < item.value:
            return False, "Not enough gold ({}g needed).".format(item.value)
        party.gold -= item.value
        party.stash.append(item)
        del self.items[index]
        return True, "Bought {} for {}g.".format(item.name, item.value)

    @staticmethod
    def sell(party, item):
        party.remove_from_stash(item)
        party.gold += item.sell_value
        return item.sell_value

    def to_dict(self):
        return {"level": self.level, "items": [i.to_dict() for i in self.items]}

    @classmethod
    def from_dict(cls, d):
        return cls([Item.from_dict(i) for i in d["items"]], d["level"])
