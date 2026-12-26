"""A party played by Claude (or anyone) through text files in claude_player/.

That folder is all the player gets, so nothing goes in it that a player at the
keyboard can't see: no code, no saves, no numbers from behind the scenes.

  GUIDE.md    how to play                 (part of the game)
  send.py     sends orders, prints the answer   (part of the game)
  orders.txt  the player's orders, one per line; the game takes it away
  game.txt    the game's answer to the last orders
  log.txt     every run of the party, floor by floor
  notes.md    the player's own

Answers are short on purpose: every word costs the player tokens. Standing
orders ("standing" ... "end") are done at the start of every turn that "go N"
plays without asking.
"""

import os
import random
import re
import time

from . import enhancement as craft
from . import menus as m_
from . import ui
from .attributes import effects_for
from .base_items import STARTING_WEAPONS, starting_weapon
from .character import Character
from .classes import BEGINNER, CLASSES
from .combat import STRATEGIES, check_formation
from .constants import ATTRIBUTES, EQUIPMENT_SLOTS, PARTY_SIZE
from .dungeon import TOKENS_TO_WIN
from .game import TOKEN_RING_COST, new_party
from .loot import BUNDLE_RARITIES, STACK_KINDS, Bundle, CrystalStack
from .playlog import plain
from .skills import SKILLS
from .trials import LIMIT_KEYS, TRIALS, pool_for

FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "claude_player")
LOOK_EVERY = 0.3          # seconds
TIME_TO_READ = 2.0        # seconds an answer stays before the next one replaces it
MOST_PER_SLOT = 3         # items "gear" shows, highest level first
MOST_RUNS = 10            # in one "go N"
RARITIES = BUNDLE_RARITIES + ("unique",)
CRAFTS = {"reforge": craft.reforge, "remove": craft.remove_mod, "transcend": craft.transcend,
          "upgrade": craft.upgrade_mod, "polish": craft.polish_mod}


class Refused(Exception):
    """An order that can't be done, in words."""


REFUSALS = m_.REFUSALS + (Refused,)


class Seat(object):
    """What the game remembers for a party played this way (Party.claude)."""

    def __init__(self, standing=(), repeat=0):
        self.standing = list(standing)      # orders for the turns it isn't asked
        self.repeat = repeat                # how many of those turns are left
        self.numbers = {}                   # {id(item): (number, item)}: "#12"
        self.last = 0
        self.keep = set()                   # numbers "all" leaves alone
        self.news = []                      # what it hasn't been told yet
        self.awaited = False                # send.py is waiting for this run's answer

    def number(self, thing):
        if id(thing) not in self.numbers:
            self.last += 1
            self.numbers[id(thing)] = self.last, thing
        return self.numbers[id(thing)][0]

    def to_dict(self, bag):
        return {"standing": self.standing, "repeat": self.repeat, "last": self.last,
                "keep": sorted(self.keep), "news": self.news,
                "numbers": [self.numbers.get(id(t), (0,))[0] for t in bag]}

    @classmethod
    def from_dict(cls, d, bag):
        s = cls(d["standing"], d["repeat"])
        s.last, s.keep, s.news = d["last"], set(d["keep"]), d["news"]
        s.numbers = dict((id(t), (n, t)) for t, n in zip(bag, d["numbers"]) if n)
        return s


# --- The files -----------------------------------------------------------------------
def _path(name):
    return os.path.join(FOLDER, name)


def _patiently(action, *args):
    """Windows refuses while the other side has the file open: try again."""
    for left in range(20, -1, -1):
        try:
            return action(*args)
        except PermissionError:
            if not left:
                raise
            time.sleep(0.1)


def answer(state, lines, reply=False):
    """game.txt: "[number] STATE", then the text. The number tells send.py
    that it's new. reply: to orders just sent, so the last answer was read."""
    number = 1
    try:
        age = time.time() - os.path.getmtime(_path("game.txt"))
        if not reply and 0 <= age < TIME_TO_READ:                  # send.py may not have seen it yet
            time.sleep(TIME_TO_READ - age)
        with open(_path("game.txt"), encoding="utf-8") as f:
            number = int(re.match(r"\[(\d+)\]", f.readline()).group(1)) + 1
    except (OSError, AttributeError):
        pass
    if not os.path.isdir(FOLDER):
        os.makedirs(FOLDER)
    with open(_path("game.tmp"), "w", encoding="utf-8") as f:
        f.write("[{}] {}\n{}\n".format(number, state, "\n".join(plain_line(x) for x in lines)))
    _patiently(os.replace, _path("game.tmp"), _path("game.txt"))


def plain_line(text):
    return re.sub("\033\\[[0-9;]*m", "", str(text)).rstrip()


def take_orders():
    """The orders, or None if there are none yet."""
    if not os.path.exists(_path("orders.txt")):
        return None
    with open(_path("orders.txt"), encoding="utf-8-sig") as f:
        text = f.read()
    _patiently(os.remove, _path("orders.txt"))
    if ui.listener is not None:
        ui.listener.orders(text)
    return [line.strip() for line in text.splitlines()
            if line.strip() and not line.strip().startswith("//")]


def wait_for_orders():
    while True:
        orders = take_orders()
        if orders is not None:
            return orders
        time.sleep(LOOK_EVERY)


def write_log(lines, fresh=False):
    if fresh and os.path.exists(_path("log.txt")):
        _patiently(os.replace, _path("log.txt"), _path("log_of_the_last_race.txt"))
    with open(_path("log.txt"), "a", encoding="utf-8") as f:
        f.write("\n".join(plain_line(x) for x in lines) + "\n")


# --- Short texts --------------------------------------------------------------------------
def item_line(item):
    """Everything on the item's card, in one line."""
    lines = [x.strip() for x in plain(m_.item_text(item)).split("\n")]
    if hasattr(item, "mods"):
        at = lines.index("Mods:")
        mods = [x for x in lines[at + 1:] if not x.endswith(". empty")]
        free = len(lines) - at - 1 - len(mods)
        lines = lines[:at] + ["Mods: " + ("; ".join(mods) or "none")
                              + (" ({} free)".format(free) if free else "")]
    return " | ".join(x for x in lines if x and not x.startswith("Rarity"))


def attributes_line(m):
    return " ".join("{} {}".format(a, n) for a, n in m.total_attributes().items() if n)


def stats_line(m):
    stats = m.stats()
    keys = [s for s in m_.MAIN_STATS if stats.get(s)]
    keys += [s for s in sorted(stats) if s not in m_.MAIN_STATS and s != "block_reduction"
             and isinstance(stats[s], int) and stats[s]]
    return ", ".join(m_.amount(stats[s], s, sign=False) for s in keys)


def member_line(m):
    need = m.rank_up_attribute()
    rank = "" if m.rank_up_cost() is None else ", rank {} costs {:,}g and {} {}".format(
        m.class_rank() + 1, m.rank_up_cost(), need[1], need[0])
    return "{}: {} rank {}, level {}, {}{}{}".format(
        m.name, m.character_class, m.class_rank(), m.level, attributes_line(m),
        ", {} POINTS TO SPEND".format(m.ability_points) if m.ability_points else "", rank)


def status(game, party):
    inv = party.inventory
    lines = ["{} tokens of {}, deepest floor {}, {:,} gold, bag {}/{}".format(
        party.tokens, TOKENS_TO_WIN, party.best_floor, inv.gold, len(inv.slots), inv.size)]
    lines += [plain(x) for x in m_.bag_summary(inv)]
    lines += [member_line(m) for m in party.members]
    lines += ["CAN'T ENTER: " + x for m in party.members for x in m_.problems_text(m)]
    if party.chests:
        lines += ["CHEST {}: {}".format(i, chest_text(ch)) for i, ch in enumerate(party.chests, 1)]
        lines.append('Pick one before the next run: "chest 1"')
    return lines + [board_line(game)]


def chest_text(ch):
    return item_line(ch.item) if ch.item is not None else "{:,} {}".format(
        ch.amount, m_.STACK_NAMES.get(ch.currency, ch.currency))


def board_line(game):
    return "Race (tokens/deepest floor): " + ", ".join(
        "{} {}/{}".format(p.name, p.tokens, p.best_floor) for p in game.leaderboard())


def run_lines(party, run, best, full_hp, game_round):
    """(short, for the log): what a player sees after a run."""
    names = [m.name for m in run.party]
    last = run.battles[-1]
    floors = []
    took = dict((f, name) for f, _, name in run.trials.history if name)
    for r in run.battles:
        if r.boss_room and r.result.winner == "ally":
            hp = ["{}".format(max(0, r.result.allies[n][0]) * 100 // full_hp[n]) for n in names]
            floors.append("f{} {}{}".format(r.floor, "/".join(hp), " " + took[r.floor + 1]
                                            if r.floor + 1 in took else ""))
    where = "boss" if last.boss_room else "battle {}".format((last.number - 1) % 5 + 1)
    head = "Round {}: {}{}. {:,} EXP, {:,} gold, {} Bundles/items{}{}{}".format(
        game_round, "CLEARED, +{} token(s)".format(run.tokens) if run.cleared
        else "wiped on floor {}, {}".format(last.floor, where),
        " (deepest yet)" if last.floor > best else "", run.exp_earned, run.gold, len(run.loot),
        ", " + m_.stacks_text(run.crystals) if any(run.crystals.values()) else "",
        ", {} left behind".format(len(run.left_behind)) if run.left_behind else "",
        "".join(", {} +{} level".format(n, v) for n, v in run.levels.items() if v))
    if run.helped:
        head += ". " + m_.help_line()
    enemies = sorted(set(re.sub(r" \d+$", "", n) for n in last.result.summary.damage_taken
                         if n not in names))
    fight = "Last battle ({} Cycles, against {}): {}".format(
        last.result.cycles, ", ".join(enemies) or "?", "; ".join(last.result.summary.lines(names)))
    hp = "HP% of {} after each floor: ".format("/".join(names))
    each = "Whole run: " + ". ".join(m_.member_lines(run))
    short = [head, each, fight] + ([hp + ", ".join(floors[-3:])] if floors else [])
    return short, ["", head, each, fight] + ([hp + ", ".join(floors)] if floors else [])


# --- Orders -------------------------------------------------------------------------------------
class Orders(object):
    """Does one party's orders. Every one goes through the same rules as the
    menus."""

    def __init__(self, game, party):
        self.game, self.party, self.seat = game, party, party.claude
        self.inv = party.inventory

    def do(self, line):
        """The answer, as lines. Raises one of REFUSALS."""
        words = (line if line.lower().startswith("comment") else line.replace(",", " ")).split()
        order = getattr(self, "do_" + words[0].lower(), None)
        if order is None:
            raise Refused("Unknown order.")
        out = order(*words[1:])
        return [out] if isinstance(out, str) else out or []

    # Finding things
    def who(self, name):
        for m in self.party.members:
            if m.name.lower() == name.lower():
                return m
        raise Refused("No {} in the party.".format(name))

    def item(self, ref):
        """#12 or Bob.weapon"""
        if ref.startswith("#"):
            for t in self.inv.slots:
                if not isinstance(t, CrystalStack) and "#{}".format(self.seat.number(t)) == ref:
                    return t
            raise Refused("No {} in the bag.".format(ref))
        name, _, slot = ref.partition(".")
        item = self.who(name).equipment[self.slot(slot)]
        if item is None:
            raise Refused("{} is empty.".format(ref))
        return item

    @staticmethod
    def slot(name):
        name = {"body": "body_armor", "armor": "body_armor", "ring1": "ring_1", "ring2": "ring_2",
                "ring": "ring_1", "sub": "subweapon"}.get(name.lower(), name.lower())
        if name not in EQUIPMENT_SLOTS:
            raise Refused("Slots: " + ", ".join(EQUIPMENT_SLOTS))
        return name

    def chosen(self, refs):
        """#1 #2, or: all [rarities] [lv<30] (kept ones stay out)"""
        if not refs:
            raise Refused("Which? #1 #2, or all [rarity...] [lv<30].")
        if refs[0].lower() != "all":
            return [self.item(r) for r in refs]
        rarities, below = [], None
        for w in refs[1:]:
            if w.lower() in RARITIES:
                rarities.append(w.lower())
            elif re.match(r"lv<\d+$", w.lower()):
                below = int(w[3:])
            else:
                raise Refused("all [normal rare epic legendary] [lv<30]")
        return [t for t in self.inv.slots
                if not isinstance(t, CrystalStack) and self.seat.number(t) not in self.seat.keep
                and (not rarities or t.rarity in rarities)
                and (below is None or getattr(t, "level_requirement", 0) < below)]

    def tag(self, t):
        n = self.seat.number(t)
        return "#{}{} {}".format(n, "k" if n in self.seat.keep else "", plain(m_.item_name(t)))

    @staticmethod
    def kind(word):
        for k in STACK_KINDS:
            if k.startswith(word.lower()):
                return k
        raise Refused("Kinds: " + ", ".join(k.replace("_crystals", "") for k in STACK_KINDS))

    # Looking
    def do_status(self):
        return status(self.game, self.party)

    def do_sheet(self, *names):
        out = []
        for m in [self.who(n) for n in names] or self.party.members:
            out += [member_line(m), "  " + stats_line(m),
                    "  Strategy {}, HP Potion at {}%, MP Potion at {}%".format(
                        m.strategy or "aggressive", m.potion_at["hp_potions"],
                        m.potion_at["mp_potions"])]
            out += ["  {}: {}".format(slot, item_line(i)) for slot, i in m.equipment.items() if i]
            empty = [s for s, i in m.equipment.items() if i is None]
            out += ["  empty: " + ", ".join(empty)] if empty else []
        return out

    def do_bag(self):
        things = [t for t in self.inv.slots if hasattr(t, "mods")]
        out = [self.tag(t) for t in sorted(things, key=lambda t: (t.kind, -t.level_requirement))]
        bundles = {}
        for b in self.inv.bundles():
            text = plain(m_.item_name(b))
            bundles[text] = bundles.get(text, 0) + 1
        return (out or ["No items."]) + ["{} x {}".format(n, text) for text, n in bundles.items()]

    def do_item(self, *refs):
        return ["{}: {}".format(r, item_line(self.item(r))) for r in refs]

    def do_gear(self, *words):
        """Bag items a character (or everyone) could wear now, and what each
        changes."""
        if not words:
            return [x for m in self.party.members for x in self.gear(m)]
        return self.gear(self.who(words[0]), words[1:])

    def gear(self, m, slots=()):
        out, not_yet = [], 0
        for slot in [self.slot(s) for s in slots] or EQUIPMENT_SLOTS:
            rows = []
            for t in sorted((t for t in self.inv.slots if hasattr(t, "mods")),
                            key=lambda t: -t.level_requirement):
                if slot in m_.possible_slots(m, t):
                    if slot == "ring_2" and not slots:
                        continue                      # the same rings as ring_1
                    try:
                        after = m_.with_item(m, t, slot)
                    except m_.REFUSALS:
                        not_yet += 1
                        continue
                    if after.unmet_requirements():
                        not_yet += 1
                        continue
                    rows.append("  {} #{} {}{} lv{} {}: {}".format(
                        slot, self.seat.number(t), t.name,
                        " +{}".format(t.enhancement) if t.enhancement else "",
                        t.level_requirement, t.rarity,
                        plain(m_.stat_changes(m.stats(), after.stats()))))
            out += rows if slots else rows[:MOST_PER_SLOT]
            if len(rows) > MOST_PER_SLOT and not slots:
                out.append("  {} more: gear {} {}".format(len(rows) - MOST_PER_SLOT, m.name, slot))
        if not_yet:
            out.append("  {} can't be worn yet (level or attributes)".format(not_yet))
        return [m.name + ":"] + (out or ["  nothing"])

    def do_skills(self, name):
        m = self.who(name)
        out = ["Mastery: " + ", ".join("{} {}".format(a, m.arts_level(a))
                                       for a in m.masteries_in_use())]
        ready = dict((s.name, s) for s in m.ready_skills())
        for n in m.skill_list():
            if n in ready:
                out.append("{} (level {}, {} MP): {}".format(
                    n, m.skill_level(n), m.skill_mp_cost(ready[n]), SKILLS[n].description))
        return out

    def do_class(self, *words):
        name = " ".join(words)
        if name.lower() in [m.name.lower() for m in self.party.members]:
            return class_lines(self.who(name).class_info())
        return class_lines(find_class(name))

    def do_classes(self):
        return ["{} ({}{})".format(k.name, k.tier, ", needs {} rank 5".format(k.prerequisite)
                                   if k.prerequisite else "") for k in CLASSES.values()]

    def do_points(self, name):
        return points_lines(self.who(name).weapon_type())

    def do_strategies(self):
        return ["{}: {}".format(s, text) for s, text in STRATEGIES.items()]

    # Characters
    def do_spend(self, name, *words):
        """spend Bob STR 30 VIT 20 / spend Bob all STR 3 VIT 2 (shares)"""
        m = self.who(name)
        everything = bool(words) and words[0].lower() == "all"
        wanted = m_.read_points(" ".join(words[1:] if everything else words))
        if not wanted:
            raise Refused("spend {0} STR 30 VIT 20, or spend {0} all STR 3 VIT 2".format(name))
        if everything:
            left, shares, whole = m.ability_points, wanted, sum(wanted.values())
            wanted = dict((a, left * n // whole) for a, n in shares.items())
            first = max(shares, key=lambda a: shares[a])
            wanted[first] += left - sum(wanted.values())
        if sum(wanted.values()) > m.ability_points:
            raise Refused("{} has {} points.".format(m.name, m.ability_points))
        for a, n in wanted.items():
            if n:
                m.allocate(a, n)
        return "{}: {}".format(m.name, attributes_line(m))

    def do_wear(self, ref, name, slot=None):
        m, item = self.who(name), self.item(ref)
        if not hasattr(item, "mods"):
            raise Refused("Open it first.")
        slots = m_.possible_slots(m, item)
        slot = self.slot(slot) if slot else next((s for s in slots if m.equipment[s] is None),
                                                 slots[0])
        unmet = m_.with_item(m, item, slot).unmet_requirements().get(slot)
        if unmet:                      # it would only keep the party out
            raise Refused("{} can't use it: needs {}. Nothing changed.".format(m.name, ", ".join(
                "{} {} (has {})".format(what, needed, have)
                for what, (needed, have) in unmet.items())))
        before = m.stats()
        old = m.equip(item, slot)
        at = self.inv.slots.index(item)
        self.inv.slots[at:at + 1] = [old] if old is not None else []
        out = "{} {}: {}".format(m.name, slot, plain(m_.stat_changes(before, m.stats())))
        if old is not None:
            out += "; back in the bag: " + self.tag(old)
        return [out] + ["CAN'T ENTER: " + x for x in m_.problems_text(m)]

    def do_off(self, ref):
        name, _, slot = ref.partition(".")
        self.item(ref)
        if not self.inv.free_slots:
            raise Refused("The bag is full.")
        item = self.who(name).unequip(self.slot(slot))
        self.inv.add(item)
        return "In the bag: " + self.tag(item)

    def do_rank(self, name):
        m = self.who(name)
        return "{} is rank {}.".format(m.name, m.buy_rank_up(self.inv))

    def do_become(self, name, *words):
        m = self.who(name)
        m.change_class(find_class(" ".join(words)).name)
        return member_line(m)

    def do_pick(self, name, *words):
        m = self.who(name)
        options = [o for p in m.class_info().active_perks(m.class_rank()) for o in p.choices]
        for o in options:
            if o.lower() == " ".join(words).lower():
                m.choose(o, self.inv)
                return "{} picked {}.".format(m.name, o)
        raise Refused("Options: " + (", ".join(options) or "none now"))

    def do_strategy(self, name, strategy):
        if strategy.lower() not in STRATEGIES:
            raise Refused("Strategies: " + ", ".join(STRATEGIES))
        self.who(name).strategy = strategy.lower()

    def do_set(self, name, key, *values):
        """Battle settings."""
        m = self.who(name)
        n = [int(v) for v in values if v.isdigit()]
        if key in ("hp", "mp") and len(n) == 1 and n[0] <= 100:
            m.potion_at[key + "_potions"] = n[0]
        elif key in ("conduit_normal", "conduit_boss") and len(n) == 1 and n[0] <= 100:
            m.conduit_settings[key[8:]] = n[0]
        elif key == "conduit_exact" and values and values[0] in ("on", "off"):
            m.conduit_settings["exact"] = values[0] == "on"
        elif key == "booster" and len(n) == 2 and n[0] <= n[1]:
            m.conduit_booster = tuple(n)
        elif key == "blood" and len(n) == 1 and n[0] <= m_.BLOOD_SACRIFICE_MAX:
            m.blood_sacrifice = n[0]
        elif key == "launcher" and values and values[0] in ("on", "off"):
            m.save_launcher_mp = values[0] == "on"
        else:
            raise Refused("set {} hp 50 | mp 30 | conduit_normal 10 | conduit_boss 10 | conduit_exact "
                          "on | booster 2 10 | blood 10 | launcher on".format(name))

    def do_order(self, *names):
        members = [self.who(n) for n in names]
        if len(set(names)) != PARTY_SIZE or len(members) != PARTY_SIZE:
            raise Refused("Name all four, first to act first.")
        if self.party.formation is None:            # tiles stay when the order changes
            self.party.formation = dict((m.name, 1 + 2 * i)
                                        for i, m in enumerate(self.party.members))
        self.party.members[:] = members

    def do_tiles(self, *numbers):
        if len(numbers) != PARTY_SIZE or not all(n.isdigit() and 1 <= int(n) <= 8 for n in numbers):
            raise Refused("Four starting columns 1-8, in turn order: tiles 2 4 6 8")
        new = dict((m.name, int(n) - 1) for m, n in zip(self.party.members, numbers))
        check_formation(new)
        self.party.formation = new

    # The bag
    def do_open(self, *refs):
        """open all [rarity...]"""
        opened = [t for t in self.chosen(refs or ("all",)) if isinstance(t, Bundle)]
        out = []
        for b in opened:
            item = b.open(self.game.rng, party=self.party.members)
            self.inv.slots[self.inv.slots.index(b)] = item
            out.append(self.tag(item))
        return out or ["No Bundles."]

    def do_keep(self, *refs):
        self.seat.keep.update(self.seat.number(self.item(r)) for r in refs)

    def do_unkeep(self, *refs):
        self.seat.keep.difference_update(self.seat.number(self.item(r)) for r in refs)

    def do_sell(self, *refs):
        things = [t for t in self.chosen(refs) if t.rarity != "unique"]
        gold = sum(self.inv.sell(t) for t in things)
        return "Sold {} for {:,} gold, now {:,}.".format(len(things), gold, self.inv.gold)

    def do_break(self, *refs):
        got, n = {}, 0
        for t in self.chosen(refs):
            if hasattr(t, "mods") and t.rarity != "unique":
                for kind, k in self.inv.break_down(t).items():
                    got[kind] = got.get(kind, 0) + k
                n += 1
        return "Broke down {}: {}.".format(n, m_.stacks_text(got) or "nothing")

    def do_throw(self, kind):
        kind = self.kind(kind)
        for t in [t for t in self.inv.slots if isinstance(t, CrystalStack) and t.kind == kind]:
            self.inv.remove(t)

    # Crafting
    def do_enhance(self, ref, what="", steps="1"):
        """enhance Bob.weapon item 5 / enhance Bob.weapon mod 5"""
        item = self.item(ref)
        if what not in ("item", "mod") or not steps.isdigit():
            raise Refused("enhance Bob.weapon item 5 (raises its own stats) or mod 5")
        before, got, why = item.enhancement, {}, ""
        for _ in range(min(200, int(steps))):
            try:
                step = craft.enhance(item, craft.BUFF if what == "item" else craft.MOD, self.inv,
                                     self.game.rng)
            except ValueError as e:
                why = " Stopped: {}".format(e)
                break
            if what == "item":
                for s, n in step.items():
                    got[s] = got.get(s, 0) + n
        if item.enhancement == before:
            raise ValueError(why.replace(" Stopped: ", "") or "No steps.")
        gold, crystals = craft.enhancement_cost(item)
        return "{} +{} -> +{}: {}. Next step {:,}g and {} crystals; you have {:,}g and {}.{}".format(
            ref, before, item.enhancement,
            ", ".join("+{} ATK".format(n) if s == "attack" else m_.amount(n, s)
                      for s, n in got.items()) if what == "item"
            else "; ".join(plain(m_.mod_text(x)) for x in item.mods if x is not None),
            gold, crystals, self.inv.gold, self.inv.crystals("enhancement_crystals"), why)

    def crystal(self, name, ref, number=""):
        item = self.item(ref)
        if not number.isdigit() or not 1 <= int(number) <= len(item.mods) \
                or item.mods[int(number) - 1] is None:
            raise Refused("Which mod? {} {} 1".format(name, ref))
        i = int(number) - 1
        CRAFTS[name](*[item, i, self.inv] + ([] if name == "remove" else [self.game.rng]))
        return "{} mod {}: {}, item +{}".format(ref, number, plain(m_.mod_text(item.mods[i])),
                                                item.enhancement)

    def do_reforge(self, *a):
        return self.crystal("reforge", *a)

    def do_remove(self, *a):
        return self.crystal("remove", *a)

    def do_transcend(self, *a):
        return self.crystal("transcend", *a)

    def do_upgrade(self, *a):
        return self.crystal("upgrade", *a)

    def do_polish(self, *a):
        return self.crystal("polish", *a)

    def do_alter(self, ref):
        got = craft.alter_implicit(self.item(ref), self.inv, self.game.rng)
        return "{} implicit: {}".format(ref, ", ".join(m_.amount(n, s) for s, n in got.items()))

    # Settings
    def do_filter(self, *w):
        f, w = self.party.loot_filter, [x.lower() for x in w]
        if not w:
            pass
        elif w[0] in ("leave", "take") and len(w) > 1 and all(r in BUNDLE_RARITIES for r in w[1:]):
            (f.ignore_bundle_rarities.update if w[0] == "leave"
             else f.ignore_bundle_rarities.difference_update)(w[1:])
        elif w[0] == "swap" and len(w) == 3 and w[1] in ("rarity", "level") and w[2] in ("on", "off"):
            setattr(f, "swap_lower_" + w[1], w[2] == "on")
        elif w[0] == "max" and len(w) == 3 and (w[2].isdigit() or w[2] == "any"):
            if w[2] == "any":
                f.crystal_limits.pop(self.kind(w[1]), None)
            else:
                f.crystal_limits[self.kind(w[1])] = int(w[2])
        else:
            raise Refused("filter leave normal | take normal | swap rarity on | swap level on | "
                          "max polishing 20 (0 = none, any = no limit)")
        return "Leave behind: {}. Full bag swaps: lower rarity {}, lower level {}. Limits: {}".format(
            ", ".join(sorted(f.ignore_bundle_rarities)) or "nothing",
            "on" if f.swap_lower_rarity else "off", "on" if f.swap_lower_level else "off",
            ", ".join("{} {}".format(k, n) for k, n in f.crystal_limits.items()) or "none")

    def trial_names(self):
        names, d = [], self.game.dungeons[0]
        for floor in range(1, d.floors + 1):
            names += [n for n in pool_for(d.difficulty, floor) if n not in names]
        return names

    def do_trials(self, *w):
        p, names, w = self.party.trial_preference, self.trial_names(), [x.lower() for x in w]
        what, rest = (w[0], " ".join(w[1:])) if w else ("", "")
        if what == "list":
            return ["{}: {}".format(n, TRIALS[n].description) for n in names]
        if what == "off":
            p.take.clear()
            p.skip.update(names)
        elif what == "on":
            p.take.clear()
            p.skip.clear()
        elif what in ("take", "skip", "allow"):
            name = next((n for n in names if n.lower() == rest), None)
            if name is None:
                raise Refused("One Trial's name (trials list).")
            p.take.discard(name)
            p.skip.discard(name)
            if what != "allow":
                getattr(p, what).add(name)
        elif what == "limit" and len(w) == 3 and w[1] in LIMIT_KEYS and (w[2].isdigit()
                                                                       or w[2] == "any"):
            if w[2] == "any":
                p.limits.pop(w[1], None)
            else:
                p.limits[w[1]] = int(w[2])
        elif what == "want" and len(set(w[1:])) == len(w[1:]) and all(
                r in ("exp", "gold", "loot") for r in w[1:]):
            p.rewards = w[1:]
        elif what == "prefer" and rest in ("harder", "easier"):
            p.tiebreak = rest
        elif what:
            raise Refused("trials list | off | on | take/skip/allow NAME | limit KEY 50 (or any) | "
                          "want exp gold loot | prefer harder/easier. Limit keys: "
                          + ", ".join(LIMIT_KEYS))
        if len(p.skip) == len(names):
            return "Trials: off"
        return "Trials: always take {}; never {}; limits {}; want {}; else the {} one".format(
            ", ".join(sorted(p.take)) or "none",
            "any but " + ", ".join(sorted(set(names) - p.skip)) if len(p.skip) > len(names) // 2
            else ", ".join(sorted(p.skip)) or "none",
            ", ".join("{} {}".format(k, n) for k, n in p.limits.items()) or "none",
            ", ".join(p.rewards) or "nothing special", p.tiebreak)

    # The race
    def do_ring(self):
        """Not by accident."""
        raise Refused("{} for {} token sets you back in the race: ring_yes".format(
            m_.TOKEN_RING, TOKEN_RING_COST))

    def do_ring_yes(self):
        return "In the bag: " + self.tag(self.party.buy_token_ring(self.game.rng))

    def do_chest(self, number=""):
        if not number.isdigit():
            raise Refused("chest 1")
        self.party.pick_chest(int(number) - 1)
        return "Taken."

    def do_comment(self, *words):
        if ui.listener is not None:
            ui.listener.comment("{}: {}".format(self.party.name, " ".join(words)))


def find_class(name):
    for k in CLASSES.values():
        if k.name.lower() == name.lower():
            return k
    raise Refused("No class {}. See: classes".format(name or "without a name"))


def class_lines(k):
    return [x for x in plain(k.describe()).split("\n") if x.strip()]


def points_lines(weapon_type):
    return ["{}: {}".format(a, ", ".join(
        m_.amount(n, s) + (" per {}".format(per) if per > 1 else "") for s, (n, per) in e.items()))
        for a, e in effects_for(weapon_type).items()]


# --- Making the party ----------------------------------------------------------------------------
class Maker(object):
    """Orders before the race: party NAME, member NAME / CLASS / WEAPON /
    POINTS / STRATEGY four times (again to change one), start."""

    def __init__(self, taken, rng):
        self.taken, self.rng = taken, rng
        self.name, self.members, self.party = None, {}, None

    def do(self, line):
        word, _, rest = line.partition(" ")
        word, rest = word.lower(), rest.strip()
        if word == "classes":
            return [k.name for k in CLASSES.values() if k.tier == BEGINNER]
        if word == "class":
            return class_lines(find_class(rest))
        if word == "weapons":
            return ["{}: {}, needs {}".format(w, name, m_.weapon_needs(w))
                    for w, name in sorted(STARTING_WEAPONS.items())]
        if word == "points" and rest in STARTING_WEAPONS:
            return points_lines(rest)
        if word == "strategies":
            return ["{}: {}".format(s, text) for s, text in STRATEGIES.items()]
        if word == "party" and rest:
            if rest in self.taken:
                raise Refused("That name is taken.")
            self.name = rest
            return []
        if word == "member":
            return self.member([x.strip() for x in rest.split("/")])
        if word == "forget" and rest in self.members:
            del self.members[rest]
            return []
        if word == "start":
            return self.start()
        raise Refused("Orders now: classes, class NAME, weapons, points WEAPON, strategies, party "
                      "NAME, member NAME / CLASS / WEAPON / STR 60 VIT 40 / STRATEGY, start")

    def member(self, parts):
        if len(parts) != 5:
            raise Refused("member Bob / Axe Trainee / axe / STR 60 VIT 40 / aggressive")
        name, k, weapon, points, strategy = parts
        if not re.match(r"[^\W\d_]\w*$", name):
            raise Refused("A name is one word that starts with a letter.")
        k, wanted = find_class(k), m_.read_points(points)
        if k.tier != BEGINNER:
            raise Refused("Start with a beginner class.")
        if weapon.lower() not in STARTING_WEAPONS:
            raise Refused("Weapons: " + ", ".join(sorted(STARTING_WEAPONS)))
        if wanted is None or sum(wanted.values()) != 100:
            raise Refused("Spend exactly 100 points.")
        if strategy.lower() not in STRATEGIES:
            raise Refused("Strategies: " + ", ".join(STRATEGIES))
        if name not in self.members and len(self.members) == PARTY_SIZE:
            raise Refused("That's a fifth one. Say forget NAME first.")
        self.members[name] = k.name, weapon.lower(), wanted, strategy.lower()
        return []

    def preview(self):
        """HP, MP and Initiative of who's in so far, while the points can
        still be changed. With its own dice (the starting weapon's rolls)."""
        out = []
        for n, (k, w, wanted, _) in self.members.items():
            m = Character(n, character_class=k)
            m.equip(starting_weapon(w, random.Random(0)))
            for a, amount in wanted.items():
                m.allocate(a, amount)
            out.append(m_.basics_line(m))
        return out

    def start(self):
        if not self.name or len(self.members) != PARTY_SIZE:
            raise Refused("It takes a party name and 4 members.")
        party = new_party(self.name, [(n, k, w) for n, (k, w, _, _) in self.members.items()],
                          rng=self.rng)
        for m in party.members:
            _, _, wanted, m.strategy = self.members[m.name]
            for a, n in wanted.items():
                m.allocate(a, n)
        problems = [x for m in party.members for x in m_.problems_text(m)]
        if problems:
            raise Refused("; ".join(problems))
        party.claude = Seat()
        self.party = party
        return []


def make_party(taken, rng):
    print("  Waiting for Claude to make its party (claude_player folder)...")
    if not os.path.isdir(FOLDER):
        os.makedirs(FOLDER)
    if os.path.exists(_path("orders.txt")):
        _patiently(os.remove, _path("orders.txt"))         # from an older race
    maker = Maker(taken, rng)
    answer("MAKE YOUR PARTY", ["See GUIDE.md. Names taken: " + (", ".join(taken) or "none")])
    while maker.party is None:
        out, _ = follow(maker.do, wait_for_orders())
        if maker.party is None:
            answer("MAKE YOUR PARTY", out + ["So far: {}; {}".format(
                maker.name or "no party name", ", ".join(maker.members) or "no members")]
                + maker.preview(), reply=True)
    p = maker.party
    write_log(["{}: {}".format(p.name, "; ".join("{}, {}, {}".format(
        m.name, m.character_class, m.weapon_type()) for m in p.members))], fresh=True)
    answer("WAIT", out + ["The party is ready. The others go first: end your message now."],
           reply=True)
    print("  Claude plays {}: {}.".format(p.name, ", ".join(
        "{} ({})".format(m.name, m.character_class) for m in p.members)))
    return p


def follow(do, orders, quiet=False):
    """(answers, was every order understood). Stops for nothing: what's
    refused is said, the rest goes on. Too little gold and such is no mistake;
    quiet: not worth a word either."""
    out, fine = [], True
    for line in orders:
        try:
            out += do(line)
        except REFUSALS as e:
            if not quiet or isinstance(e, Refused):
                out.append("NOT DONE: {} -> {}".format(line, e))
            fine = fine and not isinstance(e, Refused)
        except TypeError as e:              # too few or too many words
            if "argument" not in str(e):
                raise
            out.append("NOT DONE: {} -> wrong number of words (see GUIDE.md)".format(line))
            fine = False
    return out, fine


# --- A turn -----------------------------------------------------------------------------------------
def split(orders):
    """(orders, standing orders or None, the go line or None)"""
    now, standing, go, inside = [], None, None, False
    for line in orders:
        word = line.lower()
        if word == "standing":
            inside, standing = True, []
        elif word == "end" and inside:
            inside = False
        elif inside:
            standing.append(line)
        elif re.match(r"go( \d+)?$", word):
            go = line
        else:
            now.append(line)
    return now, standing, go


def why_not(party):
    """What keeps the party out, or None."""
    problems = [x for m in party.members for x in m_.problems_text(m)]
    if party.chests:
        problems.append("pick a chest first")
    return "; ".join(problems) or None


def prep(game, party, save):
    """The whole turn before the run. save(): after every set of orders."""
    seat, orders = party.claude, Orders(game, party)
    if seat.repeat > 0:
        seat.repeat -= 1
        out, _ = follow(orders.do, seat.standing, True)
        seat.news += [x for x in out if x.startswith("NOT DONE") and x not in seat.news]
        blocked = why_not(party)
        if blocked is None:
            return
        seat.repeat = 0
        seat.news.append("Stopped the runs on your standing orders: " + blocked)
    print('  Waiting for Claude (tell it: "your turn"). Ctrl+C: other choices.')
    news, seat.news = seat.news, []
    answer("YOUR TURN, round {}".format(game.round), news + status(game, party))
    while True:
        now, standing, go = split(wait_for_orders())
        out, fine = follow(orders.do, now)
        if standing is not None:
            seat.standing = standing
            out.append("Standing orders: {} lines.".format(len(standing)))
        if go is not None:
            blocked = why_not(party)
            if not fine:
                out.append("Not gone in: check the order above, then send go.")
            elif blocked:
                out.append("Not gone in: " + blocked)
            else:
                seat.repeat = min(MOST_RUNS, max(1, int((go.split() + ["1"])[1]))) - 1
                seat.news = out
                save()
                seat.awaited = True
                return
        save()
        answer("YOUR TURN, round {}".format(game.round), out or ["Done."], reply=True)


def after_run(party, run, best, full_hp, game_round):
    """The log, and the answer unless more runs follow by themselves."""
    seat = party.claude
    short, whole = run_lines(party, run, best, full_hp, game_round)
    write_log(whole)
    seat.news += short if seat.awaited or not seat.repeat else short[:1]
    if seat.repeat and (party.chests or not party.inventory.free_slots):
        seat.repeat = 0
        seat.news.append("Your other runs wait: " + (
            "there's a chest to pick." if party.chests else "the bag is full."))
    if seat.awaited:                       # what follows is told on the next turn
        news, seat.news, seat.awaited = seat.news, [], False
        answer("WAIT", news + ["The others play now{}: end your message.".format(
            ", then {} more runs on your standing orders".format(seat.repeat)
            if seat.repeat else "")], reply=True)


def race_over(game):
    news = [x for p in game.parties if p.claude is not None for x in p.claude.news]
    answer("THE RACE IS OVER", news + ["{} won.".format(game.winner.name), board_line(game)])
