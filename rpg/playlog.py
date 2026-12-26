"""The playtest log: one file per race, logs/<race>.jsonl, one JSON event per
line. Made for finding bugs and judging balance after a playtest:

  session  the game was started or continued: versions, a print of the code
  race     who plays: parties, classes, weapons, first points
  turn     a player's turn starts: the whole race as it is (packed)
  key      a question and what was typed, with the seconds it took
  orders   the same for a party played through the claude_player folder
  note     what the game answered (refused, enhanced, got...)
  comment  what a player wrote with "!..."
  run      one run of any party, rivals too: who went in, every floor, damage
           per skill, deaths, Trials, loot, what it earned
  win, quit, stopped, crash (with the error)

"turn" plus the keys after it replays any moment exactly: the dice are in it.

Logging never changes the game (it doesn't touch the dice) and never stops
it: if something goes wrong in here, that's one "log_error" line.
"""

import base64
import glob
import hashlib
import json
import os
import platform
import re
import sys
import time
import traceback
import zlib
from collections import Counter

from . import save
from .enhancement import CRYSTAL_KINDS
from .loot import POTION_KINDS, Bundle

STATS = ("hp", "mp", "physical_damage", "magical_damage", "physical_defense", "magical_defense",
         "evasion", "crit_rate", "crit_damage", "extra_attack", "movement", "initiative")
RIVALS_WHOLE_EVERY = 5        # a rival's stats and gear are only written every 5th run
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def folder():
    """logs/, next to saves/."""
    return os.path.join(os.path.dirname(save.FOLDER), "logs")


def log_path(race):
    return os.path.join(folder(), race + ".jsonl")


def code_print():
    """A short print of the code, to know which version was played."""
    h = hashlib.sha1()
    for path in sorted(glob.glob(os.path.join(ROOT, "rpg", "*.py"))):
        with open(path, "rb") as f:
            h.update(f.read().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:10]


def plain(text):
    return re.sub("\033\\[[0-9;]*m", "", str(text)).strip()


def pack(d):
    return base64.b64encode(zlib.compress(json.dumps(d, separators=(",", ":")).encode(),
                                          9)).decode()


def unpack(text):
    """The race of a "turn" event, for save.game_from_dict."""
    return json.loads(zlib.decompress(base64.b64decode(text)).decode())


def quietly(method):
    """A bug in the log is logged, not shown."""
    def call(self, *args, **kwargs):
        try:
            return method(self, *args, **kwargs)
        except Exception:                    # noqa: B902 - whatever it is, play on
            try:
                self.write("log_error", where=method.__name__, error=short_trace())
            except Exception:
                pass
    return call


def short_trace():
    """The error, with paths from the game's folder on (no user names)."""
    return traceback.format_exc().replace(ROOT + os.sep, "")


class PlayLog(object):
    def __init__(self, race=None):
        """race: its save's name; None = not known yet (a party is being
        made): events wait for start()."""
        self.path = None
        self.waiting = []
        self.began = time.time()
        self.before = None           # the party that's going in, from before_run
        self.write("session", date=time.strftime("%Y-%m-%d %H:%M"), code=code_print(),
                   python=platform.python_version(), system=platform.system(),
                   terminal=sys.stdout.isatty())
        if race is not None:
            self.start(race)

    def write(self, event, **fields):
        d = {"t": round(time.time() - self.began, 1), "e": event}
        d.update(fields)
        self.waiting.append(json.dumps(d, separators=(",", ":"), ensure_ascii=False))
        if self.path is not None:
            self.flush()

    def flush(self):
        lines, self.waiting = self.waiting, []
        if not os.path.isdir(folder()):
            os.makedirs(folder())
        with open(self.path, "a", encoding="utf-8") as f:       # safe on disk after each event
            f.write("".join(line + "\n" for line in lines))

    @quietly
    def start(self, race):
        self.path = log_path(race)
        self.flush()

    # --- What the screens tell (ui.listener) -------------------------------------
    @quietly
    def key(self, prompt, answer, seconds):
        self.write("key", q=plain(prompt)[:70], a=answer, s=round(seconds, 1))

    @quietly
    def orders(self, text):
        """What a party played through claude_player/ sent."""
        self.write("orders", text=text)

    @quietly
    def note(self, text):
        self.write("note", text=plain(text))

    @quietly
    def comment(self, text):
        self.write("comment", text=text)

    # --- The race --------------------------------------------------------------------
    @quietly
    def race(self, game):
        self.write("race", parties=[{
            "name": p.name, "human": p.human,
            "members": [[m.name, m.character_class, m.weapon_type(), m.strategy, m.attributes]
                        for m in p.members]} for p in game.parties])

    @quietly
    def turn(self, game):
        self.write("turn", round=game.round, party=game.party.name,
                   race=pack(save.game_to_dict(game)))

    @quietly
    def before_run(self, party, prep_seconds=None):
        """Right before it goes in."""
        whole = party.human or party.runs % RIVALS_WHOLE_EVERY == 0
        self.before = {"party": party_now(party) if whole else
                       [[m.name, m.character_class, m.class_rank(), m.level]
                        for m in party.members], "bag": bag_now(party.inventory),
                       "skill_uses": [dict(m.skill_uses) for m in party.members],
                       "potions": potions(party.inventory), "at": time.time(),
                       "prep": prep_seconds}

    @quietly
    def after_run(self, game_round, party, run):
        b = self.before
        self.write("run", round=game_round, party=party.name, human=party.human, run=party.runs,
                   prep_seconds=b["prep"], seconds=round(time.time() - b["at"], 1),
                   went_in=b["party"], bag_before=b["bag"], bag_after=bag_now(party.inventory),
                   tokens_now=party.tokens,
                   potions_used=dict((k, b["potions"][k] + run.crystals.get(k, 0) - n)
                                     for k, n in potions(party.inventory).items()),
                   casts=[dict((s, n - old.get(s, 0)) for s, n in m.skill_uses.items()
                               if n > old.get(s, 0))
                          for m, old in zip(party.members, b["skill_uses"])],
                   **run_facts(run))

    @quietly
    def end(self, event, game=None):
        """win, quit or stopped"""
        self.write(event, **({} if game is None else {"round": game.round, "board": [
            [p.name, p.tokens, p.best_floor, p.runs, p.clears] for p in game.leaderboard()]}))

    @quietly
    def crash(self):
        if self.path is None:                      # before the race had a name
            self.path = log_path("crash " + time.strftime("%Y-%m-%d %H%M%S"))
        self.write("crash", error=short_trace())


# --- What's worth knowing --------------------------------------------------------------
def item_line(item):
    """[name, +N, rarity, level, [mods]]"""
    return [item.name, item.enhancement, item.rarity, item.level_requirement,
            [repr(m) + " L{}".format(m.level) for m in item.mods if m is not None]]


def party_now(party):
    out = []
    for m in party.members:
        stats = m.stats()
        out.append({"name": m.name, "class": m.character_class, "rank": m.class_rank(),
                    "level": m.level, "points_left": m.ability_points, "strategy": m.strategy,
                    "attributes": m.total_attributes(),
                    "stats": dict((s, stats[s]) for s in STATS if stats.get(s)),
                    "mastery": m.arts_levels,
                    "gear": dict((slot, item_line(i)) for slot, i in m.equipment.items()
                                 if i is not None)})
    return out


def potions(inv):
    return dict((k, inv.crystals(k)) for k in POTION_KINDS)


def bag_now(inv):
    d = dict((k, inv.crystals(k)) for k in CRYSTAL_KINDS + POTION_KINDS if inv.crystals(k))
    bundles = inv.bundles()
    d.update(gold=inv.gold, slots=len(inv.slots), bundles=len(bundles),
             items=sum(hasattr(t, "mods") for t in inv.slots))
    return d


def loot_count(things):
    """{"rare Bundle": 3, "Demon Lord's Ring": 1}"""
    return dict(Counter(t.rarity + " Bundle" if isinstance(t, Bundle) else t.name
                        for t in things))


def run_facts(run):
    names = [m.name for m in run.party]
    dealt, healed, taken, deaths, floors, biggest = {}, Counter(), Counter(), [], [], None
    for r in run.battles:
        s = r.result.summary
        for (who, source), (hits, total) in s.dealt.items():
            if who.split("'s Golem")[0] in names:
                was = dealt.setdefault(who, {}).setdefault(source, [0, 0])
                was[0] += hits
                was[1] += total
        healed.update(s.healed)
        taken.update(dict((n, s.damage_taken.get(n, 0)) for n in names))
        deaths += [[r.floor, r.boss_room, victim, killer, source]
                   for victim, killer, source in s.deaths if victim in names]
        if s.biggest_hit and s.biggest_hit[1] in names and (
                biggest is None or s.biggest_hit[0] > biggest[0]):
            biggest = s.biggest_hit
        if r.boss_room or r is run.battles[-1]:
            enemies = sorted(n for n in s.damage_taken if n not in names and "Golem" not in n)
            floors.append([r.floor, [b.result.cycles for b in run.battles if b.floor == r.floor],
                           enemies, [r.result.allies[n][0] for n in names]])
    last = run.battles[-1]
    return {"floor": last.floor, "battle": (last.number - 1) % 5 + 1, "cleared": run.cleared,
            "result": last.result.winner, "tokens": run.tokens, "helped": run.helped,
            "trial_difficulty": run.trials.difficulty,
            "trials": [[f, offered, took] for f, offered, took in run.trials.history if took],
            "trials_passed": sum(not took for _, _, took in run.trials.history),
            "exp": run.exp_earned, "gold": run.gold, "levels": run.levels,
            "found": loot_count(run.loot), "left_behind": loot_count(run.left_behind),
            "crystals": run.crystals,
            "chests": [item_line(ch.item) if ch.item is not None else [ch.currency, ch.amount]
                       for ch in run.chests],
            "damage": dealt,            # {who: {skill: [hits, total]}}, overkill included
            "healed": dict(healed), "taken": dict(taken), "biggest_hit": biggest,
            "deaths": deaths,           # [floor, boss room, who, killer, with what]
            "floors": floors}           # [floor, Cycles per battle, last enemies hit, HP left]
