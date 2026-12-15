"""GameState (everything that gets saved) and the main turn loop.

Loop: each round, every party takes one turn in order:
    prep in town (human menus / AI logic) -> pick a dungeon -> crawl until wiped
After the last round the leaderboard decides the winner.
"""

import random

from . import ai, config, town
from .dungeon import crawl, create_dungeons, load_dungeons
from .leaderboard import ranked, show_dungeon_records, show_leaderboard
from .party import Party
from .save import save_game
from .shop import Shop
from .ui import c, header, pause, confirm


class GameState(object):
    def __init__(self, parties, dungeons, shop, rng, max_rounds,
                 round_no=1, turn=0, finished=False, save_name="game",
                 settings=None, events=None):
        self.parties = parties
        self.dungeons = dungeons
        self.shop = shop
        self.rng = rng
        self.max_rounds = max_rounds
        self.round_no = round_no
        self.turn = turn                  # index into parties
        self.finished = finished
        self.save_name = save_name
        self.settings = settings or {"show_ai_turns": True}
        self.events = events or []        # recent news feed

    def current_party(self):
        return self.parties[self.turn]

    @property
    def has_humans(self):
        return any(p.is_human for p in self.parties)

    def add_event(self, text):
        self.events.append("R{}: {}".format(self.round_no, text))
        self.events = self.events[-30:]

    def restock_shop(self):
        avg = sum(p.avg_level() for p in self.parties) / float(len(self.parties))
        self.shop.restock(self.rng, int(round(avg)))

    def advance_turn(self):
        self.turn += 1
        if self.turn >= len(self.parties):
            self.turn = 0
            self.round_no += 1
            if self.round_no > self.max_rounds:
                self.finished = True
            else:
                self.restock_shop()

    # --- save/load -----------------------------------------------------
    def to_dict(self):
        version, internal, gauss = self.rng.getstate()
        return {
            "version": config.SAVE_VERSION,
            "save_name": self.save_name,
            "max_rounds": self.max_rounds,
            "round_no": self.round_no,
            "turn": self.turn,
            "finished": self.finished,
            "settings": self.settings,
            "events": self.events,
            "parties": [p.to_dict() for p in self.parties],
            "dungeons": [d.to_dict() for d in self.dungeons],
            "shop": self.shop.to_dict(),
            "rng_state": [version, list(internal), gauss],
        }

    @classmethod
    def from_dict(cls, d):
        rng = random.Random()
        v, internal, gauss = d["rng_state"]
        rng.setstate((v, tuple(internal), gauss))
        return cls([Party.from_dict(p) for p in d["parties"]],
                   load_dungeons(d["dungeons"]), Shop.from_dict(d["shop"]), rng,
                   d["max_rounds"], d["round_no"], d["turn"], d["finished"],
                   d["save_name"], d.get("settings"), d.get("events"))


def new_game(parties, max_rounds, save_name, seed=None):
    rng = random.Random(seed)
    state = GameState(parties, create_dungeons(), Shop(), rng, max_rounds,
                      save_name=save_name)
    state.restock_shop()
    return state


# --- turns ---------------------------------------------------------------
def ai_turn(state, party):
    log = ai.prepare(party, state.shop)
    dungeon = ai.choose_dungeon(party, state.dungeons)
    if state.settings.get("show_ai_turns", True):
        header("Round {}/{} - {}".format(state.round_no, state.max_rounds, party.label()))
        for line in log:
            print("  " + line)
        print("  Enters {} (tier {}).".format(c(dungeon.name, "bold"), dungeon.tier))
    return dungeon


def show_report(state, report):
    party, dungeon = report.party, report.dungeon
    verbose = party.is_human or state.settings.get("show_ai_turns", True)
    if not verbose:
        return
    print()
    print(c("{} crawl through {}:".format(party.label(), dungeon.name), "bold"))
    for line in report.floor_lines:
        print("  " + line)
    final_levels = {}
    for name, lvl in report.levelups:
        final_levels[name] = lvl
    if final_levels:
        print(c("  Level up: " + ", ".join("{} -> {}".format(n, l)
                                           for n, l in final_levels.items()), "green"))
    if report.new_record:
        print(c("  NEW DUNGEON RECORD: floor {}!".format(report.floors_cleared), "yellow"))
    print("  Total: {} floors, {} kills, +{}g, {} items, +{} renown".format(
        report.floors_cleared, report.kills, report.gold, len(report.loot), report.renown))
    print(c("  The party wipes and respawns in town.", "dim"))
    if party.is_human and report.battle_logs and confirm("View the final battle's log?", False):
        for line in report.battle_logs[-1]:
            print(line)


def play(state):
    """Run until the game ends or a human quits to the menu."""
    while not state.finished:
        save_game(state)   # autosave at the start of every turn
        party = state.current_party()
        if party.is_human:
            dungeon = town.human_turn(state, party)
            if dungeon is None:
                return
        else:
            dungeon = ai_turn(state, party)

        report = crawl(party, dungeon, state.rng)
        show_report(state, report)
        state.add_event("{} reached floor {} of {} (+{} renown){}".format(
            party.name, report.floors_cleared, dungeon.name, report.renown,
            " - NEW RECORD" if report.new_record else ""))
        state.advance_turn()
        if state.has_humans:
            pause()

    save_game(state)
    header("GAME OVER")
    show_leaderboard(state.parties)
    show_dungeon_records(state.dungeons)
    winner = ranked(state.parties)[0]
    print()
    print(c("  {} wins with {} renown!".format(winner.name, winner.renown), "yellow"))
    if state.has_humans:
        pause()
