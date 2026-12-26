"""Saving a whole race: one JSON file per race, in saves/ next to play.py.

What's in it: whose turn it is, the dice, and every party (characters, bag,
settings, waiting chests, how the race goes for it; for an AI rival also what
it remembers). A run isn't saved halfway: a race is saved before and after one.
The dice are saved too, so loading and doing the same things gives the same
results.

Adding a field to Party, Game, Inventory, LootFilter, TrialPreference or Rival?
Add it here: tests/test_rpg_save.py compares everything they hold.
"""

import json
import os

from .character import Character
from .equipment import item_from_dict
from .game import Game, Party
from .loot import Bundle, Chest, CrystalStack, Inventory, LootFilter
from .rivals import Rival
from .trials import TrialPreference

VERSION = 1
FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "saves")
COUNTERS = ("tokens", "runs", "clears", "best_floor", "best_floor_run",
            "stuck_runs", "helped", "bag_sort")


class SaveError(Exception):
    """A file that can't be loaded, in words for the player."""


# --- Things in slots ----------------------------------------------------------
def small(d):
    """An item's dict without its empty fields: loading fills them in."""
    return dict((k, v) for k, v in d.items() if v is not None and v != {} and v != []
                or k == "inherent_ranges" and v is not None)


def item_to_dict(item):
    return None if item is None else small(item.to_dict())


def thing_to_dict(thing):
    if isinstance(thing, CrystalStack):
        return {"stack": thing.kind, "amount": thing.amount}
    if isinstance(thing, Bundle):
        return {"bundle": thing.to_dict()}
    return item_to_dict(thing)


def thing_from_dict(d):
    if "stack" in d:
        return CrystalStack(d["stack"], d["amount"])
    if "bundle" in d:
        return Bundle.from_dict(d["bundle"])
    return item_from_dict(d)


# --- A party --------------------------------------------------------------------
def member_to_dict(m):
    d = m.to_dict()
    d["equipment"] = dict((slot, item_to_dict(item)) for slot, item in m.equipment.items())
    return d


def filter_to_dict(f):
    return {"ignore_bundle_rarities": sorted(f.ignore_bundle_rarities),
            "swap_lower_rarity": f.swap_lower_rarity, "swap_lower_level": f.swap_lower_level,
            "crystal_limits": f.crystal_limits, "crystal_list": sorted(f.crystal_list),
            "crystal_list_mode": f.crystal_list_mode}


def trials_to_dict(p):
    return {"take": sorted(p.take), "skip": sorted(p.skip), "limits": p.limits,
            "rewards": p.rewards, "tiebreak": p.tiebreak}


def rival_to_dict(r):
    """wanted: by where the item is worn. hit and the Trial plan are worked
    out again every turn."""
    return {"roles": r.role_names, "income": r.income,
            "wanted": [[m.name, slot, r.wanted[id(item)]] for m, slot, item in r.worn()
                       if id(item) in r.wanted]}


def party_to_dict(p):
    d = {"name": p.name, "human": p.human,
         "members": [member_to_dict(m) for m in p.members],
         "gold": p.inventory.gold, "bag_size": p.inventory.size,
         "bag": [thing_to_dict(t) for t in p.inventory.slots],
         "formation": p.formation,
         "chests": [{"item": item_to_dict(ch.item), "currency": ch.currency,
                     "amount": ch.amount} for ch in p.chests]}
    d.update((k, getattr(p, k)) for k in COUNTERS)
    if p.claude is not None:
        d["claude"] = p.claude.to_dict(p.inventory.slots)
    if p.rival is not None:
        d["rival"] = rival_to_dict(p.rival)
    else:
        d["loot_filter"] = filter_to_dict(p.loot_filter)
        d["trials"] = trials_to_dict(p.trial_preference)
    return d


def party_from_dict(d):
    p = Party(d["name"], [Character.from_dict(m) for m in d["members"]], d["human"])
    p.inventory = Inventory(d["gold"], d["bag_size"])
    p.inventory.slots = [thing_from_dict(t) for t in d["bag"]]
    p.formation = d["formation"]
    p.chests = [Chest(item_from_dict(ch["item"]), ch["currency"], ch["amount"])
                for ch in d["chests"]]
    for k in COUNTERS:
        if k in d or k not in ("stuck_runs", "helped", "bag_sort"):
            setattr(p, k, d[k])
    if "stuck_runs" not in d:                 # saved before it was counted
        p.stuck_runs = d["runs"] if d["best_floor"] == 1 else 0
    if "claude" in d:
        from .claude_player import Seat
        p.claude = Seat.from_dict(d["claude"], p.inventory.slots)
    if "rival" in d:
        r = p.rival = Rival(p, d["rival"]["roles"])     # sets its own filter and Trials
        r.income = d["rival"]["income"]
        gear = dict((m.name, m.equipment) for m in p.members)
        r.wanted = dict((id(gear[name][slot]), n) for name, slot, n in d["rival"]["wanted"])
    else:
        p.loot_filter = LootFilter(**d["loot_filter"])
        p.trial_preference = TrialPreference(**d["trials"])
    return p


# --- The race ---------------------------------------------------------------------
def game_to_dict(game):
    if game.run is not None:
        raise RuntimeError("Can't save in the middle of a run.")
    version, numbers, gauss = game.rng.getstate()
    return {"round": game.round, "turn": game.turn,
            "winner": None if game.winner is None else game.parties.index(game.winner),
            "dice": [version, list(numbers), gauss],
            "parties": [party_to_dict(p) for p in game.parties]}


def game_from_dict(d, dungeons=None):
    game = Game([party_from_dict(p) for p in d["parties"]], dungeons)
    game.round, game.turn = d["round"], d["turn"]
    game.winner = None if d["winner"] is None else game.parties[d["winner"]]
    version, numbers, gauss = d["dice"]
    game.rng.setstate((version, tuple(numbers), gauss))
    return game


# --- Files --------------------------------------------------------------------------
def save_game(game, path):
    """Written next to the old file first, then swapped in: if the computer
    stops halfway, the old save is still whole."""
    text = json.dumps({"version": VERSION, "game": game_to_dict(game)}, separators=(",", ":"))
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + ".tmp", path)


def load_game(path, dungeons=None):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        if d["version"] > VERSION:
            raise SaveError("It was saved by a newer version of the game.")
        return game_from_dict(d["game"], dungeons)
    except OSError as e:
        raise SaveError("The file can't be opened ({}).".format(e.strerror))
    except (ValueError, KeyError, TypeError, AttributeError, IndexError) as e:
        raise SaveError("The file is damaged or no longer fits the game ({}: {}).".format(
            type(e).__name__, e))


def saved_races(folder=None):
    """Paths of the saved races, the last played first."""
    folder = folder or FOLDER
    if not os.path.isdir(folder):
        return []
    paths = [os.path.join(folder, n) for n in os.listdir(folder) if n.endswith(".json")]
    return sorted(paths, key=lambda p: (-os.path.getmtime(p), p))


def new_path(game, folder=None):
    """A free file name after the players' parties: "Wolves, Bears.json"."""
    names = ", ".join(p.name for p in game.parties if p.human) or "race"
    base = "".join(ch for ch in names if ch.isalnum() or ch in " ,-_").strip(" ,")[:60] or "race"
    folder, n = folder or FOLDER, 1
    while True:
        name = base + ("" if n == 1 else " {}".format(n))
        path = os.path.join(folder, name + ".json")
        log = os.path.join(os.path.dirname(folder), "logs", name + ".jsonl")   # of a finished race
        if not os.path.exists(path) and not os.path.exists(log):
            return path
        n += 1


def race_name(path):
    return os.path.splitext(os.path.basename(path))[0]
