"""AI rivals: parties that play the race by themselves, as well as they can.

No cheating: a rival has the same bag, prices, drops and rolls as a player.
To compare choices it tries things on copies with its own dice, never with
the game's, so it can't see what a real roll will be.

A turn's prep (Rival.prepare): spend points, open Bundles, put on what
helps, rank up, clear the bag, then crystals and enhancing, each step where
it adds the most.
"""

import copy
import math
import random
from contextlib import contextmanager

from . import enhancement as craft
from .classes import BETTER_BLOCK, MAX_RANK
from .constants import ATTRIBUTES
from .dungeon import TOKENS_TO_WIN, area_level
from .equipment import SLOTS_FOR_KIND
from .game import MAX_PARTIES, new_party
from .loot import (CRYSTAL_KINDS, InventoryFull, LootFilter, break_down_crystals,
                   sell_price)
from .trials import threat, trial_difficulty, weights_for


class Role(object):
    """How one kind of character is played. points: [(level, attribute
    shares)], blended in between. offense: how much damage counts against
    staying alive (0-1) when gear is compared."""

    def __init__(self, beginner, intermediate, weapon, strategy, points, offense=0.5):
        self.beginner = beginner
        self.intermediate = intermediate
        self.weapon = weapon
        self.strategy = strategy
        self.points = points
        self.offense = offense

    def shares(self, level):
        """{attribute: share of all points} at this level."""
        def even(d):
            whole = float(sum(d.values()))
            return dict((a, d.get(a, 0) / whole) for a in ATTRIBUTES)
        for (low, a), (high, b) in zip(self.points, self.points[1:]):
            if level <= high:
                f = (level - low) / float(high - low)
                a, b = even(a), even(b)
                return dict((k, a[k] * (1 - f) + b[k] * f) for k in ATTRIBUTES)
        return even(self.points[-1][1])


def _points(start, at_35, at_44, at_58):
    return [(1, start), (35, at_35), (44, at_44), (58, at_58)]


ROLES = {
    "tank": Role("Blocker", "Defender", "sword", "guardian", _points(
        {"STR": 25, "VIT": 55, "INT": 20}, {"STR": 80, "VIT": 120, "INT": 70},
        {"STR": 120, "VIT": 125, "INT": 70}, {"STR": 130, "INT": 160, "VIT": 95}), 0.3),
    "sword": Role("Sword Trainee", "Sword Adept", "sword", "aggressive", _points(
        {"STR": 60, "VIT": 40}, {"STR": 162, "VIT": 108},
        {"STR": 165, "VIT": 105, "DEX": 45}, {"STR": 170, "DEX": 100, "INT": 20, "VIT": 95})),
    "axe": Role("Axe Trainee", "Axe Adept", "axe", "aggressive", _points(
        {"STR": 70, "VIT": 30}, {"STR": 189, "VIT": 81},
        {"STR": 195, "VIT": 75, "DEX": 45}, {"STR": 200, "DEX": 100, "INT": 20, "VIT": 65})),
    "spear": Role("Spear Trainee", "Spear Adept", "spear", "aggressive", _points(
        {"STR": 50, "DEX": 20, "VIT": 30}, {"STR": 135, "DEX": 54, "VIT": 81},
        {"STR": 150, "DEX": 65, "VIT": 100}, {"STR": 150, "DEX": 100, "INT": 20, "VIT": 115})),
    "bow": Role("Bow Trainee", "Bow Adept", "bow", "kiting", _points(
        {"DEX": 80, "VIT": 20}, {"DEX": 216, "VIT": 54},
        {"DEX": 235, "VIT": 50, "STR": 30}, {"DEX": 240, "STR": 80, "VIT": 65})),
    "mage": Role("Mage Trainee", "Mage Adept", "staff", "aggressive", _points(
        {"INT": 80, "VIT": 20}, {"INT": 216, "VIT": 54},
        {"INT": 252, "VIT": 63}, {"INT": 280, "DEX": 40, "VIT": 65})),
    "cleric": Role("Cleric Trainee", "Cleric Adept", "staff", "support", _points(
        {"INT": 70, "VIT": 30}, {"INT": 189, "VIT": 81},
        {"INT": 221, "VIT": 94}, {"INT": 250, "DEX": 40, "VIT": 95}), 0.45),
    "all": Role("All-Rounder", "Generalist", "sword", "aggressive", _points(
        {"STR": 50, "VIT": 30, "AGI": 20}, {"STR": 135, "VIT": 81, "AGI": 54},
        {"STR": 140, "VIT": 80, "DEX": 45, "AGI": 50},
        {"STR": 150, "DEX": 100, "INT": 20, "VIT": 75, "AGI": 40})),
}

# (party name, [(character name, role)] in turn order)
RIVAL_PARTIES = [
    ("Iron Wolves", [("Bram", "tank"), ("Hilda", "axe"), ("Rook", "sword"), ("Mercy", "cleric")]),
    ("Crimson Pact", [("Gorm", "tank"), ("Vex", "axe"), ("Cinder", "mage"), ("Lumen", "cleric")]),
    ("Gilded Ravens", [("Tarn", "axe"), ("Quill", "all"), ("Wren", "bow"), ("Sable", "cleric")]),
    ("Ashen Order", [("Mason", "axe"), ("Ember", "axe"), ("Frost", "mage"), ("Ivory", "cleric")]),
]

FULL_TRIES = 3              # copies tried to see what a random step adds on average


class TrialPlan(object):
    """Which Trials a rival takes (Party.trial_preference): none. Tested, that
    gets deep the fastest, and 0 of 7 tries at 2 tokens worked with the gear
    they win the race with. Only when a safe clear would lose the race anyway
    does it gamble on 2+ tokens: the rarest Trial every time."""

    def __init__(self):
        self.pushing = False

    def look(self, party, parties):
        """Before a run: has someone got enough to win, more than 1 ahead?"""
        most = max([p.tokens for p in parties if p is not party] or [0])
        self.pushing = most >= TOKENS_TO_WIN and most > party.tokens + 1

    def __call__(self, offered, run):
        if not self.pushing:
            return None
        weights = weights_for(run.dungeon.difficulty, run.battles[-1].floor + 1)
        return max(offered, key=lambda n: (trial_difficulty(weights[n]),
                                           -threat(n, run.trials.next_grade(n))))


@contextmanager
def wearing(m, slot, item):
    """Try an item on: everything is put back afterwards."""
    old = m.equipment[slot]
    m.equipment[slot] = item
    m.close_sheet()
    try:
        yield
    finally:
        m.equipment[slot] = old
        m.close_sheet()


@contextmanager
def without_mod(m, item, index):
    mod, item.mods[index] = item.mods[index], None
    m.close_sheet()
    try:
        yield
    finally:
        item.mods[index] = mod
        m.close_sheet()


def rich():
    return craft.Purse(10 ** 9, **dict((k, 10 ** 6) for k in CRYSTAL_KINDS))


class Rival(object):
    """The player of one AI party."""

    def __init__(self, party, roles):
        """roles: {character name: ROLES key}"""
        self.party = party
        self.role_names = dict(roles)
        self.roles = dict((name, ROLES[r]) for name, r in roles.items())
        self.bag = party.inventory
        self.income = 0.0            # Enhancement Crystals used per run, lately
        self.wanted = {}             # {id(item): the +N it was put on for}
        self.hit = 35.0              # a typical enemy hit where the party fights
        for m in party.members:
            m.strategy = self.roles[m.name].strategy
        party.trial_preference = TrialPlan()
        most = dict((k, 50) for k in ("removal_crystals", "polishing_crystals", "altering_crystals",
                                      "transcendence_crystals", "hp_potions", "mp_potions"))
        most.update(reforging_crystals=100, upgrade_crystals=100)
        party.loot_filter = LootFilter(swap_lower_rarity=True, swap_lower_level=True,
                                       crystal_limits=most)

    # --- A turn -------------------------------------------------------------
    def prepare(self, rng, parties=()):
        """Everything before going in. rng: the game's. parties: everyone in
        the race."""
        party, bag = self.party, self.bag
        party.trial_preference.look(party, parties)
        area = area_level(max(5, party.best_floor * 4 // 5))
        self.hit = 35 * (1 + .05 * (area - 1)) * (1 + area / 8.0)
        for m in party.members:
            self.spend(m)
        for b in bag.bundles():
            bag.slots[bag.slots.index(b)] = b.open(rng, party=party.members)
        self.dress()
        self.rank_up()
        self.clear_bag()
        if party.chests:
            self.take_chest()
            self.clear_bag()
        self.dress()
        self.reforge(rng)
        self.tidy_mods(rng)
        self.enhance(rng)
        self.upgrade(rng)
        self.rank_up()
        self.fix_gear()

    def spend(self, m):
        shares = self.roles[m.name].shares(m.level)
        whole = sum(m.attributes.values()) + m.ability_points
        while m.ability_points:
            m.allocate(max(ATTRIBUTES, key=lambda a: shares[a] * whole - m.attributes[a]))

    # --- How good is a character right now -------------------------------------
    def score(self, m):
        """Damage and staying alive in one number (logs: +0.01 is about 1%)."""
        role, s = self.roles[m.name], m.stats()

        def g(key):
            return max(0, s.get(key, 0))
        staff = role.weapon == "staff"
        damage = max(1, g("magical_damage" if staff else "physical_damage"))
        damage *= 1 + .08 * g("extra_attack") + .1 * m.cleave()
        damage *= 1 + min(100, g("crit_rate")) / 100.0 * (.5 + g("crit_damage") / 100.0)
        damage *= 1 + g("damage_bonus") / 100.0
        skills = g("skill_damage_percent")
        if staff:
            element = m.staff_element()
            skills += g("spell_damage_percent") + g("{}_spell_damage_percent".format(element))
        else:
            skills += g("arts_damage_percent")
        damage *= 1 + .7 * skills / 100          # most damage comes from skills
        damage *= 1 + .35 * g(("magical" if staff else "physical") + "_defense_ignore") / 100
        if role.strategy == "support":
            damage *= 1 + (g("healing_percent") + g("healing_efficiency")) / 100.0

        def through(defense):                    # how much of a hit gets past it, smoothly
            hit = self.hit * 1.6
            return .3 * math.log(1 + math.exp((hit - defense) / hit / .3))
        taken = .55 * through(g("physical_defense")) + .45 * through(g("magical_defense"))
        life = max(1, g("hp")) / taken / (1 - min(75, g("evasion")) * .006)
        life /= 1 - min(75, g("block_chance")) / 200.0
        return (role.offense * math.log(damage) + (1 - role.offense) * math.log(life)
                + .08 * math.log(1 + g("mp")) + .02 * g("movement") + .002 * g("initiative")
                + .01 * min(10, g("hp_regen")) + .01 * min(10, g("mp_regen")))

    def average(self, m, slot, item, change, tries=FULL_TRIES):
        """What change(copy, dice) of this worn item adds on average, or None
        if it can't be done."""
        now, total = self.score(m), 0.0
        for n in range(tries):
            other = copy.deepcopy(item)
            try:
                change(other, random.Random(7 * n + item.enhancement))
            except ValueError:
                return None
            with wearing(m, slot, other):
                total += self.score(m) - now
        return total / tries

    def mod_worth(self, m, item, index):
        """What one level of a worn mod adds."""
        now, level = self.score(m), item.mods[index].level
        with without_mod(m, item, index):
            return (now - self.score(m)) / level

    # --- Gear ---------------------------------------------------------------
    def bag_items(self):
        return [t for t in self.bag.slots if hasattr(t, "mods")]

    def worn(self):
        return [(m, slot, item) for m in self.party.members
                for slot, item in m.equipment.items() if item is not None]

    def dress(self):
        for _ in range(2):
            if not any([self.try_on(m, item) for m in self.party.members
                        for item in self.bag_items()]):
                return

    def try_on(self, m, item):
        """Wear it if that's better, now or once it's enhanced. True if worn."""
        if item not in self.bag.slots or item.level_requirement > m.level \
                or (item.kind == "weapon" and item.weapon_type != self.roles[m.name].weapon):
            return False
        now = self.score(m) + .002
        for slot in SLOTS_FOR_KIND[item.kind]:
            old = m.equipment[slot]
            with wearing(m, slot, item):
                usable = not m.unmet_requirements()
                better = usable and self.score(m) > now
            if usable and not better and old is not None and old.enhancement \
                    and item.level_requirement > old.level_requirement:
                better = self.better_later(m, slot, item, old, now)
            if better:
                m.equip(item, slot)
                at = self.bag.slots.index(item)
                self.bag.slots[at:at + 1] = [old] if old is not None else []
                return True
        return False

    def better_later(self, m, slot, item, old, now):
        """Would it win with the steps the party can pay for soon?"""
        crystals = (min(self.bag.enhancement_crystals + old.enhancement, self.bag.gold / 1000.0)
                    + 3 * self.income) * (.8 if item.kind == "weapon" else .25)
        steps = 0
        while (steps + 1) * (steps + 2) / 4.0 <= crystals and steps < old.enhancement:
            steps += 1
        if not steps:
            return False
        later, dice, purse = copy.deepcopy(item), random.Random(1), rich()
        kind = craft.BUFF if craft.buff_stats(later) else craft.MOD
        try:
            for _ in range(steps):
                craft.enhance(later, kind, purse, dice)
        except ValueError:
            pass
        with wearing(m, slot, later):
            if m.unmet_requirements() or self.score(m) <= now:
                return False
        self.wanted[id(item)] = steps
        return True

    def fix_gear(self):
        """Nothing worn may keep the party out (a ring that gave STR is gone...)."""
        for m in self.party.members:
            while m.unmet_requirements():
                for slot in list(m.unmet_requirements()):
                    item = m.unequip(slot)
                    if self.bag.free_slots:
                        self.bag.add(item)
                    else:
                        self.bag.gold += sell_price(item)
        self.dress()

    def clear_bag(self):
        """Keep good items the party grows into soon; the rest turns into
        whichever of gold and crystals is short."""
        bag, level, kept = self.bag, max(m.level for m in self.party.members), 0
        for item in sorted(self.bag_items(), key=lambda i: i.level_requirement):
            if level < item.level_requirement <= level + 6 and item.rarity != "normal" and kept < 12:
                kept += 1
                continue
            special = "enhancement_crystals" not in break_down_crystals(item)
            try:
                if special or bag.gold > bag.enhancement_crystals * 1000:
                    bag.break_down(item)
                else:
                    bag.sell(item)
            except InventoryFull:
                bag.sell(item)

    def take_chest(self):
        """Gold first (it's what runs out), else the item."""
        chests = self.party.chests
        order = sorted(range(len(chests)), key=lambda i: (chests[i].currency != "gold",
                                                          chests[i].item is None))
        for i in order:
            try:
                self.party.pick_chest(i)
                return
            except InventoryFull:
                pass
        self.bag.sell(min(self.bag_items() or self.bag.bundles(), key=lambda i: i.item_level))
        self.party.pick_chest(order[0])

    # --- Classes ------------------------------------------------------------------
    def rank_up(self):
        for m in self.party.members:
            role = self.roles[m.name]
            try:
                while True:
                    if m.class_rank() < MAX_RANK:
                        m.buy_rank_up(self.bag)
                    elif m.character_class != role.intermediate:
                        m.change_class(role.intermediate)
                    else:
                        break
            except ValueError:
                pass                             # not enough gold, points or levels yet
            if BETTER_BLOCK in self.choices(m) and m.class_choice() is None:
                m.choose(BETTER_BLOCK)

    @staticmethod
    def choices(m):
        return [o for p in m.class_info().active_perks(m.class_rank()) for o in p.choices]

    def gold_for_ranks(self):
        """Gold for rank ups that only wait for gold."""
        total = 0
        for m in self.party.members:
            needs = m.rank_up_attribute()
            if needs and needs[2] >= needs[1]:
                total += m.rank_up_cost()
        return total

    # --- Crystals -------------------------------------------------------------------
    def reforge(self, rng):
        """Level 1 mods that do nothing for their wearer."""
        for m, _, item in self.worn():
            for i, mod in enumerate(item.mods):
                if not self.bag.reforging_crystals:
                    return
                if mod is not None and mod.level == 1 and self.mod_worth(m, item, i) < .001:
                    self.use(craft.reforge, m, item, i, self.bag, rng)

    def tidy_mods(self, rng):
        """Removal: grown mods that do nothing. Polishing and Altering: rolls
        that should come out better."""
        bag = self.bag
        for m, slot, item in self.worn():
            for i in range(len(item.mods)):
                if item.mods[i] is None:
                    continue
                if bag.removal_crystals and self.mod_worth(m, item, i) < .0005:
                    self.use(craft.remove_mod, m, item, i, bag)
                elif bag.polishing_crystals and item.mods[i].level >= 2:
                    adds = self.average(m, slot, item, lambda it, dice, i=i: craft.polish_mod(
                        it, i, rich(), dice))
                    if adds is not None and adds > .003:
                        self.use(craft.polish_mod, m, item, i, bag, rng)
            if bag.altering_crystals:
                adds = self.average(m, slot, item, lambda it, dice: craft.alter_implicit(
                    it, rich(), dice))
                if adds is not None and adds > .006:
                    self.use(craft.alter_implicit, m, item, bag, rng)

    def upgrade(self, rng):
        """Transcendence on big useless mods, then Upgrade Crystals on the best."""
        bag, best = self.bag, []
        for m, slot, item in self.worn():
            goal = 20 if slot == "weapon" else 12
            for i, mod in enumerate(item.mods):
                if mod is None:
                    continue
                worth = self.mod_worth(m, item, i)
                if mod.level >= 3 and worth < .0005 and bag.transcendence_crystals:
                    self.use(craft.transcend, m, item, i, bag, rng)
                elif mod.level < goal and worth > .001:
                    best.append((worth, m, item, i, goal))
        for _, m, item, i, goal in sorted(best, key=lambda b: -b[0]):
            while bag.upgrade_crystals and item.mods[i] is not None and item.mods[i].level < goal:
                if not self.use(craft.upgrade_mod, m, item, i, bag, rng):
                    break

    @staticmethod
    def use(crystal, m, *args):
        try:
            crystal(*args)
        except ValueError:                       # that mod can't take it: nothing is paid
            return False
        finally:
            m.close_sheet()
        return True

    # --- Enhancing ----------------------------------------------------------------------
    def best_step(self, m, slot, item):
        """(what it adds, "buff" or "mod") or None"""
        found = []
        for step, tries in ((craft.BUFF, 1), (craft.MOD, FULL_TRIES)):
            if step == craft.BUFF and not craft.buff_stats(item):
                continue
            adds = self.average(m, slot, item, lambda it, dice, step=step: craft.enhance(
                it, step, rich(), dice), tries)
            if adds is not None and adds > 0:
                found.append((adds, step))
        return max(found) if found else None

    def enhance(self, rng):
        """Always the step that adds the most per crystal. Gear that will be
        replaced soon (low level) is only taken so far."""
        bag, known, spent = self.bag, {}, 0
        while True:
            best = None
            for m, slot, item in self.worn():
                if item.enhancement >= craft.max_enhancement(item):
                    continue
                gold, crystals = craft.enhancement_cost(item)
                level = item.level_requirement
                most = 8 + .6 * level if slot == "weapon" else 3 + .35 * level
                cheap = gold < bag.gold * .2 and crystals < bag.enhancement_crystals * .2
                if item.enhancement >= most and level < 54 and m.level < 62 and not cheap:
                    continue
                if id(item) not in known:
                    known[id(item)] = self.best_step(m, slot, item)
                if known[id(item)] is None:
                    continue
                adds, step = known[id(item)]
                value = adds / crystals
                if self.wanted.get(id(item), 0) > item.enhancement:
                    value *= 5                   # put on to be enhanced
                if best is None or value > best[0]:
                    best = value, m, item, step, gold, crystals
            if best is None:
                break
            _, m, item, step, gold, crystals = best
            if bag.gold - self.gold_for_ranks() / 2 < gold or bag.enhancement_crystals < crystals:
                break
            craft.enhance(item, step, bag, rng)
            m.close_sheet()
            known.pop(id(item))
            spent += crystals
        self.income = .7 * self.income + .3 * spent
        worn = set(id(item) for _, _, item in self.worn())
        self.wanted = dict((k, n) for k, n in self.wanted.items() if k in worn)


# --- Joining a game -------------------------------------------------------------------------
def make_rival(name, picks, rng=random):
    """An AI Party. picks: [(character name, ROLES key)]"""
    party = new_party(name, [(who, ROLES[r].beginner, ROLES[r].weapon) for who, r in picks],
                      human=False, rng=rng)
    party.rival = Rival(party, dict(picks))
    return party


def fill_with_rivals(parties, rng=random):
    """parties plus AI rivals in every empty seat. A name a player
    already took gets "II" behind it."""
    taken = set(p.name for p in parties)
    choices = list(RIVAL_PARTIES)
    rng.shuffle(choices)
    out = list(parties)
    for name, picks in choices[:MAX_PARTIES - len(parties)]:
        out.append(make_rival(name if name not in taken else name + " II", picks, rng))
    return out
