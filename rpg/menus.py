"""The menus: making a party, prep, watching a run, the race. Text only.

Every rule lives elsewhere (Game, Character, Inventory, enhancement...): a
menu shows things, asks, and calls them. Whatever a rule refuses is printed.
"""

import copy
import os
import sys
import time
import traceback

from . import enhancement as craft
from . import ui
from .attributes import effects_for
from .base_items import (BASE_ITEMS, NEGATED_IMPLICITS, SHORT_NAMES, STARTING_WEAPONS,
                         item_card)
from .character import BLOOD_SACRIFICE_MAX, MAX_MASTERY, exp_to_next, mastery_exp_to_next
from .classes import BEGINNER, CHOICE_SWAP_COST, CLASSES, MAX_RANK
from .combat import STRATEGIES, check_formation
from .constants import (ATTRIBUTES, EQUIPMENT_SLOTS, PARTY_SIZE, SUBWEAPON_TYPES,
                        WEAPON_TYPES)
from .dungeon import TOKENS_TO_WIN, EntryBlocked
from .equipment import RARITIES, SLOTS_FOR_KIND
from .game import (MAX_PARTIES, STUCK_BUNDLES, STUCK_GOLD, TOKEN_RING_COST, Game,
                   new_party)
from .loot import (BUNDLE_RARITIES, POTION_NAMES, STACK_KINDS, TOKEN_RING, Bundle, CrystalStack,
                   InventoryFull, break_down_crystals, sell_price)
from .playlog import PlayLog
from .rivals import fill_with_rivals
from .save import SaveError, load_game, new_path, race_name, save_game, saved_races
from .skills import SKILLS
from .trials import LIMIT_KEYS, TRIAL_LIMITS, TRIALS, pool_for
from .ui import (c, clear, confirm, header, menu, note, pause, pick_many, prompt_int, prompt_text,
                 show_list, subheader)

RARITY_COLORS = {"normal": None, "rare": "blue", "epic": "magenta", "legendary": "orange",
                 "unique": "yellow"}
STACK_NAMES = dict(craft.CRYSTAL_NAMES, **POTION_NAMES)
NAMES = dict(SHORT_NAMES, cleave_bonus="Cleave", block_chance="% Block Chance",
             block_reduction="% Block Damage Reduction", exp_gain="% Character EXP",
             gold_gain="% Gold Gain", exp_gold_gain="% EXP and Gold", lucky_roll="% Lucky Roll",
             damage_bonus="% Damage", arts_damage_percent="% Weapon Arts Damage",
             extra_attack_extra_attack="Extra Attack Extra Attack", challenger="Challenger", mark_cap="Stacks",
             attacks_per_turn="Attacks per turn", heavy_hitter_damage="Heavy Hitter Damage",
             item_physical_defense_percent="% PDEF (this item)",
             item_magical_defense_percent="% MDEF (this item)")
MAIN_STATS = ("hp", "mp", "physical_damage", "magical_damage", "physical_defense",
              "magical_defense", "crit_rate", "crit_damage", "evasion", "evasion_cap",
              "initiative", "movement", "attacks_per_turn", "extra_attack")
SLOT_NAMES = dict((s, s.replace("_", " ").capitalize()) for s in EQUIPMENT_SLOTS)
LIMIT_NAMES = {"taken": "Trials taken in a run", "level": "highest Trial level (V = 5)",
               "damage": "% damage", "skill_damage": "% skill damage", "hp": "% HP",
               "pdef": "% PDEF", "mdef": "% MDEF", "evasion": "EVA", "movement": "Movement",
               "initiative": "Initiative", "skill_every": "turns less between skills",
               "min_enemies": "minimum enemies", "max_enemies": "maximum enemies",
               "skill_stagger": "Stagger on skills", "armor_break": "Armor Break"}
LAUNCHER = "Rana's Aquatic Primordial Launcher"
REFUSALS = (ValueError, InventoryFull, EntryBlocked)


# --- Text -------------------------------------------------------------------------
def amount(n, key, sign=True):
    """+12% CRIT, -2 MP Cost..."""
    name = NAMES.get(key, key.replace("_", " "))
    if key in NEGATED_IMPLICITS:
        n = -n
    number = "{:+,}".format(n) if sign else "{:,}".format(n)
    return number + name if name.startswith("%") else "{} {}".format(number, name)


def mod_text(mod):
    if mod is None:
        return c("empty", "dim")
    value = ("{}: {}".format(NAMES.get(mod.effect, mod.effect), mod.value)
             if mod.effect and not isinstance(mod.value, int)
             else amount(mod.value, mod.effect or mod.stat))
    if mod.applies_to:
        value += " on the innate spell's target"
    return "{} ({}, level {})".format(value, c(mod.rarity.capitalize(), RARITY_COLORS[mod.rarity]),
                                      mod.level)


def item_name(item):
    """One line for lists."""
    if isinstance(item, Bundle):
        return "{} (level {})".format(c(item.name, RARITY_COLORS[item.rarity]), item.level)
    if isinstance(item, CrystalStack):
        return stack_text(item.kind, item.amount)
    kind = getattr(item, "weapon_type", None) if item.kind == "weapon" else \
        getattr(item, "subweapon_type", None) or SLOT_NAMES.get(item.kind, item.kind).lower()
    return "{} ({}, level {}, {})".format(
        c("{} +{}".format(item.name, item.enhancement), RARITY_COLORS[item.rarity]),
        kind, item.level_requirement, item.rarity) + (c(" [locked]", "yellow") if item.locked else "")


def item_text(item):
    if not hasattr(item, "mods"):
        return item_name(item)
    lines = item_card(item).split("\n")
    lines = lines[:lines.index("Mods:")]
    lines[0] = item_name(item)
    lines.append("Item Level: {}".format(item.item_level))
    lines.append("Mods:")
    lines.extend("  {}. {}".format(i, mod_text(m)) for i, m in enumerate(item.mods, 1))
    return "\n".join(lines)


def stat_changes(before, after):
    out = []
    for key in list(MAIN_STATS) + sorted(set(after) - set(MAIN_STATS)):
        old, new = before.get(key, 0), after.get(key, 0)
        if old != new and isinstance(new, int):
            name = NAMES.get(key, key.replace("_", " "))
            out.append(c("{} {} -> {}".format(name.replace("% ", ""), old, new),
                         "green" if new > old else "red"))
    return ", ".join(out) or "no stat changes"


def problems_text(character):
    out = []
    for slot, unmet in character.unmet_requirements().items():
        for what, (needed, have) in unmet.items():
            out.append("{}: {} needs {} {} (has {})".format(
                character.name, SLOT_NAMES[slot].lower(), needed, what, have))
    return out


def stack_text(kind, n):
    name = STACK_NAMES[kind]
    return "{} {}".format(n, name[:-1] if n == 1 else name)


def stacks_text(found):
    return ", ".join(stack_text(k, n) for k, n in found.items() if n)


def attempt(action, *args, **kwargs):
    """(did it work, what it returned). A refusal is printed."""
    try:
        return True, action(*args, **kwargs)
    except REFUSALS as e:
        note(c("  " + str(e), "red"))
        return False, None


# --- Making a party ------------------------------------------------------------------
def ask_name(prompt, default, taken):
    while True:
        name = prompt_text(prompt, default)
        if name in taken:
            print(c("  That name is taken.", "red"))
        elif name[-1].isdigit() and " " in name:       # "Goblin 1": how enemies are named
            print(c("  A name can't end in a separate number.", "red"))
        else:
            return name


def make_party(number, taken, rng):
    clear()
    header("Player {}: make your party".format(number))
    name = ask_name("Party name", "Party{}".format(number), taken)
    classes = [k for k in CLASSES.values() if k.tier == BEGINNER]
    while True:
        picks = []
        for i in range(PARTY_SIZE):
            clear()
            subheader("{}: character {} of {}".format(name, i + 1, PARTY_SIZE))
            who = ask_name("Name", "Hero{}".format(i + 1), [p[0] for p in picks])
            while True:
                k = classes[menu("Class", [k.name for k in classes], back_label=None)]
                print(k.describe())
                if confirm("Take {}?".format(k.name)):
                    break
            weapons = sorted(STARTING_WEAPONS)
            weapon = weapons[menu("Starting weapon", ["{} ({}), needs {}".format(
                STARTING_WEAPONS[w], w, weapon_needs(w)) for w in weapons], back_label=None)]
            picks.append((who, k.name, weapon))
        clear()
        subheader(name)
        for who, k, weapon in picks:
            print("  {}: {}, {}".format(who, k, weapon))
        if confirm("Start with this party?"):
            break
    party = new_party(name, picks, rng=rng)
    for m in party.members:
        clear()
        first_points(m)
        pick_strategy(m)
    return party


def weapon_needs(weapon_type):
    base = next(b for b in BASE_ITEMS if b.name == STARTING_WEAPONS[weapon_type])
    return ", ".join("{} {}".format(n, a) for a, n in base.requirements[1].items())


def basics_line(m):
    stats = m.stats()
    return "{}: {:,} HP, {:,} MP, {} Initiative".format(
        m.name, stats["hp"], stats["mp"], stats["initiative"])


def first_points(m):
    """The first 100 points can be redone until the player is happy; the only
    weapon they have must be usable."""
    points = m.ability_points
    while True:
        subheader("{}'s starting weapon".format(m.name))
        print(item_text(m.equipment["weapon"]).split("\nRarity")[0])
        spend_points(m)
        print("  " + basics_line(m))
        if not m.unmet_requirements() and confirm("Keep these points?"):
            return
        note("  Starting the points over.")
        clear()
        m.attributes, m.ability_points = dict((a, 0) for a in ATTRIBUTES), points


# --- One character ---------------------------------------------------------------------
def spend_points(m):
    """All in one line: "STR 40 VIT 60"."""
    if not m.ability_points:
        note("  {} has no points to spend.".format(m.name))
        return
    subheader("{}: what a point gives (can't be taken back)".format(m.name))
    effects = effects_for(m.weapon_type())
    for a in ATTRIBUTES:
        print("  {}  {}".format(a, c(", ".join(
            amount(n, s) + (" per {}".format(per) if per > 1 else "")
            for s, (n, per) in effects[a].items()), "dim")))
    while m.ability_points:
        total = m.total_attributes()
        print("  Now (gear included): " + "  ".join("{} {}".format(a, total.get(a, 0))
                                                    for a in ATTRIBUTES))
        for line in problems_text(m):
            print(c("  " + line, "red"))
        typed = prompt_text("{} points left. Like: STR 40 VIT 60 (Enter = done)".format(
            m.ability_points))
        if not typed:
            return
        wanted = read_points(typed)
        if wanted is None:
            print(c("  Type an attribute, then a number.", "red"))
        elif sum(wanted.values()) > m.ability_points:
            print(c("  That's {} points, more than {}.".format(sum(wanted.values()),
                                                             m.ability_points), "red"))
        else:
            for a, n in wanted.items():
                m.allocate(a, n)
    total = m.total_attributes()
    note("  {}: {}".format(m.name, "  ".join("{} {}".format(a, total.get(a, 0))
                                             for a in ATTRIBUTES)))


def read_points(typed):
    """{attribute: points} from "str 40, vit 60", or None."""
    words = typed.upper().replace(",", " ").split()
    wanted = {}
    if len(words) % 2:
        return None
    for a, n in zip(words[::2], words[1::2]):
        if a not in ATTRIBUTES or not n.isdigit() or int(n) < 1:
            return None
        wanted[a] = wanted.get(a, 0) + int(n)
    return wanted


def pick_strategy(m):
    names = list(STRATEGIES)
    pick = menu("{}'s strategy (now: {})".format(m.name, m.strategy or "aggressive"),
                ["{}: {}".format(s.replace("_", " ").capitalize(), STRATEGIES[s]) for s in names],
                back_label="Keep")
    if pick is not None:
        m.strategy = names[pick]


def show_sheet(m):
    stats, total = m.stats(), m.total_attributes()
    subheader("{}: {} rank {}, level {}".format(m.name, m.character_class, m.class_rank(), m.level))
    print("  EXP {:,} / {:,}   Strategy: {}   Points to spend: {}".format(
        m.exp, exp_to_next(m.level), (m.strategy or "aggressive").replace("_", " "),
        m.ability_points))
    print("  " + "  ".join("{} {}".format(a, total.get(a, 0)) for a in ATTRIBUTES))
    print("  " + ", ".join(amount(stats[s], s, sign=False) for s in MAIN_STATS if stats.get(s)))
    others = [amount(n, s) for s, n in sorted(stats.items())
              if s not in MAIN_STATS and s != "block_reduction" and isinstance(n, int) and n]
    if others:
        print("  " + ", ".join(others))
    empty = [SLOT_NAMES[slot].lower() for slot in EQUIPMENT_SLOTS if m.equipment[slot] is None]
    for slot in EQUIPMENT_SLOTS:
        if m.equipment[slot] is not None:
            print("  {:<11} {}".format(SLOT_NAMES[slot], item_name(m.equipment[slot])))
    if empty:
        print(c("  Empty: " + ", ".join(empty), "dim"))
    for line in problems_text(m):
        print(c("  " + line, "red"))


def character_menu(game, party, m):
    while True:
        clear()
        show_sheet(m)
        pick = menu(None, ["Spend points ({})".format(m.ability_points), "Gear",
                           "Class and rank", "Strategy", "Skills and Mastery", "Battle settings"])
        if pick is None:
            return
        if pick == 0:
            spend_points(m)
        elif pick == 1:
            gear_menu(party, m)
        elif pick == 2:
            class_menu(party, m)
        elif pick == 3:
            pick_strategy(m)
        elif pick == 4:
            clear()
            show_skills(m)
        else:
            settings_menu(m)


def possible_slots(m, item):
    """Every slot this item could go in on this character."""
    slots = list(SLOTS_FOR_KIND[item.kind])
    k = m.class_info()
    if item.kind == "weapon" and k.has("dual_wield"):
        slots.append("subweapon")
    if item.kind == "subweapon" and item.subweapon_type == "dagger" \
            and k.has("dagger_main", m.class_rank()):
        slots.append("weapon")
    return slots


def with_item(m, item, slot):
    """A copy of the character with the item on, to look at. Raises like equip."""
    other = copy.copy(m)
    other.equipment, other.seen_skills = dict(m.equipment), set(m.seen_skills)
    other.equip(item, slot)
    return other


def preview(m, item, slot):
    """What wearing it would change, for lists."""
    try:
        after = with_item(m, item, slot)
    except REFUSALS as e:
        return c(str(e), "red")
    text = stat_changes(m.stats(), after.stats())
    return text + (c(" (can't use it yet)", "red") if after.unmet_requirements() else "")


def equip_from_bag(party, m, item, slot):
    """The item goes on; what it replaces takes its place in the bag."""
    ok, after = attempt(with_item, m, item, slot)
    if not ok:
        return False
    print("  " + stat_changes(m.stats(), after.stats()))
    for line in problems_text(after):
        print(c("  " + line, "red"))
    if not confirm("Equip {}?".format(item.name)):
        return False
    old = m.equip(item, slot)
    bag = party.inventory.slots
    at = bag.index(item)
    bag[at:at + 1] = [old] if old is not None else []
    return True


def gear_menu(party, m):
    while True:
        clear()
        rows = ["{:<11} {}".format(SLOT_NAMES[s], item_name(m.equipment[s]) if m.equipment[s]
                                   else c("-", "dim")) for s in EQUIPMENT_SLOTS]
        pick = menu("{}'s gear".format(m.name), rows)
        if pick is None:
            return
        slot = EQUIPMENT_SLOTS[pick]
        worn = m.equipment[slot]
        clear()
        if worn is not None:
            print(item_text(worn))
        fits = [t for t in party.inventory.slots
                if hasattr(t, "mods") and slot in possible_slots(m, t)]
        rows = [item_name(t) + ": " + preview(m, t, slot) for t in fits]
        rows += ["Take it off"] if worn is not None else []
        if not rows:
            note("  Nothing in the bag goes there.")
            continue
        pick = menu("{}: what goes here?".format(SLOT_NAMES[slot]), rows)
        if pick is None:
            continue
        if pick == len(fits):
            if not party.inventory.free_slots:
                note(c("  The bag is full.", "red"))
            else:
                party.inventory.add(m.unequip(slot))
        else:
            clear()
            print(item_text(fits[pick]))
            equip_from_bag(party, m, fits[pick], slot)


def class_menu(party, m):
    while True:
        clear()
        k = m.class_info()
        subheader("{}: {} rank {}".format(m.name, k.name, m.class_rank()))
        print(k.describe())
        options, cost = [], m.rank_up_cost()
        if cost is not None:
            attribute, needed, have = m.rank_up_attribute()
            options.append(("rank", "Rank up to {}: {:,} gold (you have {:,}), needs {} {} (has {})"
                            .format(m.class_rank() + 1, cost, party.inventory.gold,
                                    needed, attribute, have)))
        choices = [(o, text) for p in k.active_perks(m.class_rank())
                   for o, text in p.choices.items()]
        if choices:
            options.append(("choice", "Perk pick (now: {})".format(m.class_choice() or "none")))
        options.append(("class", "Change class"))
        pick = menu(None, [text for _, text in options])
        if pick is None:
            return
        what = options[pick][0]
        if what == "rank":
            ok, rank = attempt(m.buy_rank_up, party.inventory)
            if ok:
                note(c("  {} is now rank {}.".format(k.name, rank), "green"))
        elif what == "choice":
            if m.class_choice():
                print("  Swapping costs {:,} gold and {} Reforging Crystal.".format(
                    CHOICE_SWAP_COST["gold"], CHOICE_SWAP_COST["reforging_crystals"]))
            pick = menu("Pick one", ["{}: {}".format(*x) for x in choices])
            if pick is not None:
                attempt(m.choose, choices[pick][0], party.inventory)
        else:
            others = [x for x in CLASSES.values() if x.name != m.character_class]
            pick = menu("Change to", ["{} ({}{})".format(
                x.name, x.tier, ", needs {} rank {}".format(x.prerequisite, MAX_RANK)
                if x.prerequisite else "") for x in others])
            if pick is not None:
                clear()
                print(others[pick].describe())
                if confirm("Change to {}?".format(others[pick].name), False):
                    attempt(m.change_class, others[pick].name)


def show_skills(m):
    subheader("{}'s Mastery".format(m.name))
    for arts in m.masteries_in_use():
        level = m.arts_level(arts)
        bar = "max" if level >= MAX_MASTERY else "{:,} / {:,} EXP".format(
            m.arts_exp.get(arts, 0), mastery_exp_to_next(level))
        print("  {} level {} ({})".format(arts.capitalize(), level, bar))
    subheader("{}'s skills".format(m.name))
    rows = []
    ready = dict((s.name, s) for s in m.ready_skills())
    for name in m.skill_list():
        if name not in SKILLS:
            continue
        skill = ready.get(name) or m.leveled_skill(name)
        line = "{} (level {}, used {} times): {}".format(
            name, m.skill_level(name), m.skill_uses.get(name, 0), skill.description)
        if name in ready:
            rows.append("  {} MP  {}".format(m.skill_mp_cost(skill), line))
        else:
            rows.append(c("  not usable now  " + line, "dim"))
    show_list(rows or ["  None yet."])


def settings_menu(m):
    while True:
        clear()
        rows = [("hp_potions", "Drink an HP Potion at {}% HP or less (0 = never)".format(
                    m.potion_at["hp_potions"])),
                ("mp_potions", "Drink an MP Potion at {}% MP or less (0 = never)".format(
                    m.potion_at["mp_potions"]))]
        if any(item is not None and item.effects("conduit") for item in m.equipment.values()):
            s = m.conduit_settings
            rows += [("normal", "Conduit: {}% of max MP each Cycle in normal battles".format(
                        s["normal"])),
                     ("boss", "Conduit: {}% of max MP each Cycle in boss battles".format(s["boss"])),
                     ("exact", "Conduit when short of MP: {}".format(
                         "skip" if s["exact"] else "spend what's left"))]
        if m.implicit_total("conduit_booster"):
            rows.append(("booster", "Conduit-Booster: {}-{} MP per attack (0-0 = off)".format(
                *m.conduit_booster)))
        if m.implicit_total("blood_sacrifice"):
            rows.append(("blood", "Blood Sacrifice: give up {}% of max HP".format(m.blood_sacrifice)))
        if LAUNCHER in m.skill_list():
            rows.append(("launcher", "Keep MP for {} until the boss: {}".format(
                LAUNCHER, "yes" if m.save_launcher_mp else "no")))
        pick = menu("{}'s battle settings".format(m.name), [text for _, text in rows])
        if pick is None:
            return
        key = rows[pick][0]
        if key in m.potion_at:
            m.potion_at[key] = prompt_int("At what %", 0, 100, m.potion_at[key])
        elif key in ("normal", "boss"):
            m.conduit_settings[key] = prompt_int("% of max MP", 0, 100, m.conduit_settings[key])
        elif key == "exact":
            m.conduit_settings["exact"] = not m.conduit_settings["exact"]
        elif key == "booster":
            low = prompt_int("Least MP", 0, 9999, m.conduit_booster[0])
            m.conduit_booster = (low, prompt_int("Most MP", low, 9999,
                                                 max(low, m.conduit_booster[1])))
        elif key == "blood":
            m.blood_sacrifice = prompt_int("% of max HP", 0, BLOOD_SACRIFICE_MAX, m.blood_sacrifice)
        else:
            m.save_launcher_mp = not m.save_launcher_mp


# --- The bag ------------------------------------------------------------------------------
BAG_SORTS = (("rarity", "Rarity, best first"), ("rarity up", "Rarity, worst first"),
             ("level", "Equip level, highest first"), ("level up", "Equip level, lowest first"),
             ("type", "Type, main weapons first"), ("type up", "Type, accessories first"),
             (None, "Off: as it dropped"))
TYPE_ORDER = WEAPON_TYPES + SUBWEAPON_TYPES + tuple(SLOTS_FOR_KIND)


def item_type(item):
    """The slot, or for main and sub weapons the type of weapon."""
    return (getattr(item, "weapon_type", None) or getattr(item, "subweapon_type", None)
            or item.kind)


def sort_text(bag_sort):
    if bag_sort is None:
        return dict(BAG_SORTS)[None]
    return "; then ".join(dict(BAG_SORTS)[s] for s in bag_sort.split("/"))


def pick_sort(party):
    pick = menu("Sort the bag by", [text for _, text in BAG_SORTS])
    if pick is None:
        return
    first = party.bag_sort = BAG_SORTS[pick][0]
    if first is None:
        return
    clear()
    rest = [(s, text) for s, text in BAG_SORTS if s and s.split()[0] != first.split()[0]]
    pick = menu("{}. And then by".format(BAG_SORTS[pick][1]), [text for _, text in rest],
                back_label="That's enough")
    if pick is not None:
        party.bag_sort = first + "/" + rest[pick][0]


def sort_bag(party):
    """Items the way the player picked, then Bundles, then crystals and
    potions. What's equal goes by the second sort, if one was picked
    ("level up/type"), then by what's left, best first."""
    if party.bag_sort is None:
        return
    names = ("rarity", "level", "type")
    order = [(names.index(by), up) for by, _, up in
             (s.partition(" ") for s in party.bag_sort.split("/"))]
    order += [(i, "") for i in (2, 1, 0) if i not in [n for n, _ in order]]

    def key(t):
        if isinstance(t, CrystalStack):
            return 2, STACK_KINDS.index(t.kind)
        rarity = -RARITIES.index(t.rarity)
        if isinstance(t, Bundle):
            keys = [rarity, -t.level, 0]
        else:
            keys = [rarity, -t.level_requirement, TYPE_ORDER.index(item_type(t))]
        return (1 if isinstance(t, Bundle) else 0,) + tuple(
            -keys[i] if up else keys[i] for i, up in order)
    party.inventory.slots.sort(key=key)


def bag_menu(game, party):
    inv = party.inventory
    while True:
        sort_bag(party)
        clear()
        subheader("Bag: {} of {} slots used, {:,} gold".format(len(inv.slots), inv.size, inv.gold))
        for line in bag_summary(inv):
            print("  " + line)
        pick = menu(None, ["Open Bundles", "Look at / equip an item", "Break down items",
                           "Sell items or Bundles", "Throw crystals or potions away",
                           "See everything", "Lock or unlock items",
                           "Sort: " + sort_text(party.bag_sort)])
        if pick is None:
            return
        clear()
        if pick == 0:
            opened = []
            for b in choose_many("Open which", inv.bundles()):
                item = b.open(game.rng, party=party.members)
                inv.slots[inv.slots.index(b)] = item
                opened.append("  " + item_name(item))
            if opened:
                clear()
                subheader("You got")
                show_list(opened)
        elif pick == 1:
            look_at_item(party)
        elif pick == 2:
            break_down_many(inv)
        elif pick == 3:
            things = choose_many("Sell which", unlocked(t for t in inv.slots
                                                        if not isinstance(t, CrystalStack)),
                                 lambda t: "{} for {:,} gold".format(item_name(t), sell_price(t))
                                 if t.rarity != "unique" else item_name(t))
            if things and confirm("Sell {}?".format(len(things)), False):
                for t in things:
                    attempt(inv.sell, t)
        elif pick == 5:
            show_list(["  " + item_name(t) for t in inv.slots] or ["  The bag is empty."])
        elif pick == 6:
            for t in choose_many("Lock or unlock which (locked: can't be sold or broken down)",
                                 bag_items(inv)):
                lock_or_unlock(t)
        elif pick == 7:
            pick_sort(party)
        else:
            stacks = [t for t in inv.slots if isinstance(t, CrystalStack)]
            for t in choose_many("Throw away which", stacks):
                inv.remove(t)


def bag_summary(inv):
    """The bag in a few lines."""
    lines = []
    for what, things in (("Bundles", inv.bundles()), ("Items", bag_items(inv))):
        counts = [(r, sum(t.rarity == r for t in things)) for r in BUNDLE_RARITIES + ("unique",)]
        lines.append("{}: {}".format(what, ", ".join(
            "{} {}".format(n, c(r, RARITY_COLORS[r])) for r, n in counts if n) or "none"))
    lines.append("Crystals and potions: " + (stacks_text(dict(
        (k, inv.crystals(k)) for k in STACK_KINDS)) or "none"))
    return lines


def choose_many(prompt, things, text=item_name):
    if not things:
        note("  Nothing there.")
        return []
    return [things[i] for i in pick_many(prompt, [text(t) for t in things])]


def bag_items(inv):
    return [t for t in inv.slots if hasattr(t, "mods")]


def lock_or_unlock(item):
    item.locked = not item.locked
    note("  {} {}.".format("Locked" if item.locked else "Unlocked", item.name))


def unlocked(things):
    """What can be sold or broken down; says how many are left out."""
    things = list(things)
    free = [t for t in things if not getattr(t, "locked", False)]
    if len(free) < len(things):
        print("  {} locked, not shown.".format(len(things) - len(free)))
    return free


def break_down_many(inv):
    items = unlocked(t for t in bag_items(inv) if t.rarity != "unique")
    chosen = choose_many("Break down which", items, lambda t: "{} into {}".format(
        item_name(t), stacks_text(break_down_crystals(t))))
    if chosen and confirm("Break down {}?".format(len(chosen)), False):
        got = {}
        for t in chosen:
            ok, crystals = attempt(inv.break_down, t)
            for kind, n in (crystals or {}).items():
                got[kind] = got.get(kind, 0) + n
        if got:
            note(c("  Got {}.".format(stacks_text(got)), "green"))


def look_at_item(party):
    items = bag_items(party.inventory)
    pick = menu("Which item", [item_name(t) for t in items])
    if pick is None:
        return
    item = items[pick]
    clear()
    print(item_text(item))
    pick = menu("Who puts it on", [m.name for m in party.members] + [
        "Unlock it" if item.locked else "Lock it (can't be sold or broken down)"],
        back_label="Nobody")
    if pick is None:
        return
    if pick == len(party.members):
        lock_or_unlock(item)
        return
    m = party.members[pick]
    slots = possible_slots(m, item)
    slot = slots[0]
    if len(slots) > 1:
        pick = menu("Where", ["{}: {}".format(SLOT_NAMES[s], item_name(m.equipment[s])
                                              if m.equipment[s] else "-") for s in slots])
        if pick is None:
            return
        slot = slots[pick]
    equip_from_bag(party, m, item, slot)


# --- Crafting ------------------------------------------------------------------------------
CRAFTS = (
    ("reforging_crystals", craft.reforge, "swap a mod for a random one at level 1"),
    ("removal_crystals", craft.remove_mod, "remove a mod; +N drops by its level"),
    ("transcendence_crystals", craft.transcend, "swap a mod for a random one, same level"),
    ("upgrade_crystals", craft.upgrade_mod, "50% a mod gains a level, 50% it loses one"),
    ("polishing_crystals", craft.polish_mod, "roll a mod's numbers again"),
    ("altering_crystals", craft.alter_implicit, "roll the implicit again"),
)


def craft_menu(game, party):
    while True:
        clear()
        who = menu("Craft on whose item", [m.name for m in party.members] + ["The bag"])
        if who is None:
            return
        items = bag_items(party.inventory) if who == PARTY_SIZE else [
            i for i in party.members[who].equipment.values() if i is not None]
        clear()
        pick = menu("Craft on which item", [item_name(i) for i in items])
        if pick is not None:
            craft_item(game, party.inventory, items[pick])


def craft_item(game, inv, item):
    while True:
        clear()
        subheader("Crafting")
        print(item_text(item))
        gold, crystals = craft.enhancement_cost(item)
        cost = "{:,} gold and {} Enhancement Crystals".format(gold, crystals)
        print("  You have {:,} gold, {} Enhancement Crystals. Next step: {}.".format(
            inv.gold, inv.crystals("enhancement_crystals"), cost))
        buffs = craft.buff_stats(item)
        rows = ["Enhance the item itself" + (": {}".format(", ".join(
                    NAMES.get(s, "ATK" if s == "attack" else s).replace("% ", "") for s in buffs))
                    if buffs else " (nothing to raise)"),
                "Enhance a mod (fills an empty slot, or improves a random mod)"]
        rows += ["{} (have {}): {}".format(STACK_NAMES[kind], inv.crystals(kind), text)
                 for kind, _, text in CRAFTS]
        pick = menu(None, rows)
        if pick is None:
            return
        if pick < 2:
            for _ in range(prompt_int("How many steps", 0, 200, 1)):
                ok, got = attempt(craft.enhance, item, (craft.BUFF, craft.MOD)[pick], inv, game.rng)
                if not ok:
                    break
                note(c("  +{}: ".format(item.enhancement), "green") + (
                    ", ".join(amount(n, s) if s != "attack" else "+{} ATK".format(n)
                              for s, n in got.items()) or "nothing this step"
                    if pick == 0 else mod_text(got)))
            continue
        kind, action, _ = CRAFTS[pick - 2]
        if kind == "altering_crystals":
            ok, got = attempt(action, item, inv, game.rng)
            if ok:
                note(c("  Implicit: ", "green") + ", ".join(amount(n, s) for s, n in got.items()))
            continue
        mods = [i for i, mod in enumerate(item.mods) if mod is not None]
        which = menu("Which mod", [mod_text(item.mods[i]) for i in mods])
        if which is None:
            continue
        args = [item, mods[which], inv] + ([] if action is craft.remove_mod else [game.rng])
        ok, got = attempt(action, *args)
        if ok:
            now = item.mods[mods[which]]
            note(c("  Now: ", "green") + mod_text(now))


# --- Item filter -----------------------------------------------------------------------------
def on_off(value):
    return c("yes", "green") if value else "no"


def toggle(group, thing):
    group.symmetric_difference_update([thing])


def filter_menu(party):
    f = party.loot_filter
    while True:
        clear()
        rows = ["Leave {} Bundles behind: {}".format(r.capitalize(),
                                                     on_off(r in f.ignore_bundle_rarities))
                for r in BUNDLE_RARITIES]
        rows += ["Full: swap a lower rarity Bundle: " + on_off(f.swap_lower_rarity),
                 "Full: swap a lower level Bundle: " + on_off(f.swap_lower_level),
                 "Crystals on the list (*): " + ("never" if f.crystal_list_mode == "black"
                                                 else "only these")]
        rows += ["{}{}: {}".format(
            "*" if k in f.crystal_list else "", STACK_NAMES[k],
            "none" if not f.wants_crystals(k, 1, -1)
            else "up to {}".format(f.crystal_limits[k]) if k in f.crystal_limits else "all")
            for k in STACK_KINDS]
        pick = menu("Item filter", rows)
        if pick is None:
            return
        n = len(BUNDLE_RARITIES)
        if pick < n:
            toggle(f.ignore_bundle_rarities, BUNDLE_RARITIES[pick])
        elif pick == n:
            f.swap_lower_rarity = not f.swap_lower_rarity
        elif pick == n + 1:
            f.swap_lower_level = not f.swap_lower_level
        elif pick == n + 2:
            f.crystal_list_mode = "white" if f.crystal_list_mode == "black" else "black"
        else:
            kind = STACK_KINDS[pick - n - 3]
            what = menu(STACK_NAMES[kind], ["Put it on / take it off the list", "Set the most to carry",
                                            "No limit"])
            if what == 0:
                toggle(f.crystal_list, kind)
            elif what == 1:
                f.crystal_limits[kind] = prompt_int("Carry at most", 0, 3000)
            elif what == 2:
                f.crystal_limits.pop(kind, None)


# --- Floor Trials --------------------------------------------------------------------------------
def trials_menu(party, dungeon):
    p = party.trial_preference
    names = []
    for floor in range(1, dungeon.floors + 1):
        names += [n for n in pool_for(dungeon.difficulty, floor) if n not in names]
    while True:
        clear()
        pick = menu("Floor Trials: 3 are offered after each boss", [
            "Always take: " + (", ".join(sorted(p.take)) or "none"),
            "Never take: " + (", ".join(sorted(p.skip)) or "none"),
            "Limits: " + (", ".join(
                "{}: {}".format(limit_name(k), n) for k, n in p.limits.items()) or "none"),
            "Rewards wanted, best first: " + (", ".join(p.rewards) or "no preference"),
            "Otherwise take the {} one".format(p.tiebreak),
            "Never take any Trial", "Clear both lists"])
        if pick is None:
            return
        if pick in (0, 1):
            group, other = (p.take, p.skip) if pick == 0 else (p.skip, p.take)
            for i in pick_trials(names, group):
                toggle(group, names[i])
                other.discard(names[i])
        elif pick == 2:
            which = menu("Limit what (+ is the enemies' total over the run)", [
                "{}: {}".format(limit_name(k), p.limits.get(k, "no limit"))
                for k in LIMIT_KEYS])
            if which is not None:
                key = LIMIT_KEYS[which]
                if key in p.limits and confirm("Remove this limit?", False):
                    del p.limits[key]
                else:
                    p.limits[key] = prompt_int("At most", 0, 1000, p.limits.get(
                        key, 1 if key in TRIAL_LIMITS else 50))
        elif pick == 3:
            p.rewards = []
            while len(p.rewards) < 3:
                left = [r for r in ("exp", "gold", "loot") if r not in p.rewards]
                which = menu("Want most, number {}".format(len(p.rewards) + 1), left,
                             back_label="Done")
                if which is None:
                    break
                p.rewards.append(left[which])
        elif pick == 4:
            p.tiebreak = "harder" if p.tiebreak == "easier" else "easier"
        elif pick == 5:
            p.take.clear()
            p.skip.update(names)
        else:
            p.take.clear()
            p.skip.clear()


def limit_name(key):
    name = LIMIT_NAMES.get(key, key)
    return name[0].upper() + name[1:] if key in TRIAL_LIMITS else "+" + name


def pick_trials(names, group):
    return pick_many("Put on or take off the list", ["{}{}: {}".format(
        c("* ", "green") if n in group else "", n, TRIALS[n].description) for n in names])


# --- Order and starting tiles --------------------------------------------------------------------
def order_menu(party):
    while True:
        columns = party.formation or dict((m.name, 1 + 2 * i) for i, m in enumerate(party.members))
        clear()
        subheader("Turn order and starting tiles")
        for i, m in enumerate(party.members, 1):
            print("  {}. {} starts on column {}".format(i, m.name, columns[m.name] + 1))
        pick = menu(None, ["Move someone in the turn order", "Change starting columns"])
        if pick is None:
            return
        party.formation = columns                # keep tiles when the order changes
        names = [m.name for m in party.members]
        if pick == 0:
            who = menu("Who moves", names)
            if who is not None:
                to = prompt_int("To place", 1, len(names), who + 1)
                party.members.insert(to - 1, party.members.pop(who))
        else:
            new = dict((n, prompt_int("{}'s column".format(n), 1, 8, columns[n] + 1) - 1)
                       for n in names)
            if attempt(check_formation, new)[0]:
                party.formation = new


# --- Prep ------------------------------------------------------------------------------------------
def show_leaderboard(game):
    subheader("Leaderboard: first to {} tokens, checked when a round ends".format(TOKENS_TO_WIN))
    for i, p in enumerate(game.leaderboard(), 1):
        print("  {}. {}: {} tokens, deepest floor {}, {} runs, {} clears".format(
            i, p.name if p.human else p.name + " (AI)", p.tokens, p.best_floor, p.runs, p.clears))


def prep(game, party, path=None):
    """The party's turn before its run. Returns the dungeon, or None to quit.
    path: the save file."""
    while True:
        sort_bag(party)
        saved = autosave(game, path)
        clear()
        inv = party.inventory
        header("Round {}: {}, your turn".format(game.round, party.name))
        print("  {} of {} tokens   {:,} gold   bag {}/{}   deepest floor {}".format(
            party.tokens, TOKENS_TO_WIN, inv.gold, len(inv.slots), inv.size, party.best_floor))
        if len(game.parties) > 1:
            print("  " + "   ".join("{}. {} {}/{}".format(i, p.name, p.tokens, p.best_floor)
                                    for i, p in enumerate(game.leaderboard(), 1))
                  + c("   (tokens/deepest floor)", "dim"))
        for m in party.members:
            extra = c("  {} points to spend".format(m.ability_points), "yellow") \
                if m.ability_points else ""
            print("  {}: {} rank {}, level {}{}".format(m.name, m.character_class, m.class_rank(),
                                                        m.level, extra))
        if ui.listener is not None:
            print(c("  Type !and anything, at any question, to leave a comment in the playtest log.",
                    "dim"))
        blocked = [line for m in party.members for line in problems_text(m)]
        for line in blocked:
            print(c("  " + line, "red"))
        rows = ["Enter a dungeon", "Characters", "Bag ({} Bundles)".format(len(inv.bundles())),
                "Crafting", "Item filter", "Floor Trials", "Turn order and tiles",
                "Token shop", "Leaderboard"]
        if party.chests:
            rows.append(c("Dungeon Reward Chests", "yellow"))
        pick = menu(None, rows, back_label="Quit the game")
        if pick is None:
            if confirm("Quit? The race is saved." if saved else
                       "Quit? The race isn't saved, so it will be lost.", saved):
                return None
        elif pick == 0:
            if party.chests:
                chest_menu(party)
                if party.chests:
                    continue
            if blocked:
                note(c("  Fix the gear below first.", "red"))
                continue
            which = 0
            if len(game.dungeons) > 1:
                which = menu("Which dungeon", [d.name for d in game.dungeons])
            if which is not None and confirm("Enter {}?".format(game.dungeons[which].name)):
                return game.dungeons[which]
        elif pick == 1:
            who = menu("Who", [m.name for m in party.members])
            if who is not None:
                character_menu(game, party, party.members[who])
        elif pick == 2:
            bag_menu(game, party)
        elif pick == 3:
            craft_menu(game, party)
        elif pick == 4:
            filter_menu(party)
        elif pick == 5:
            trials_menu(party, game.dungeons[0])
        elif pick == 6:
            order_menu(party)
        elif pick == 7:
            if confirm("Buy {} for {} token? It sets you back in the race.".format(
                    TOKEN_RING, TOKEN_RING_COST), False):
                ok, ring = attempt(party.buy_token_ring, game.rng)
                if ok:
                    note("  In the bag: " + item_name(ring))
        elif pick == 8:
            clear()
            show_leaderboard(game)
            pause()
        else:
            chest_menu(party)


# --- The run ------------------------------------------------------------------------------------------
def health_text(run):
    out = []
    for m in run.party:
        hp = run.hp.get(m.name)
        most = m.sheet()["hp"]
        percent = 100 if hp is None else min(100, -(-hp * 100 // most))
        out.append(m.name + (" {}%".format(percent) if percent else c(" dead", "red")))
    return ", ".join(out)


LAST_FLOORS = 8          # floor lines that stay above a long run's report


def watch(game, dungeon):
    """Play the run, one line per floor, then the report."""
    party = game.party
    best = party.best_floor
    game_round, log = game.round, ui.listener
    if log is not None:
        log.before_run(party)
    run = game.start_run(dungeon)
    clear()
    header("{} enters {}".format(party.name, dungeon.name))
    names = [m.name for m in party.members]
    levels, loot, crystals = dict((m.name, m.level) for m in party.members), 0, {}
    floors = []
    while not run.finished:
        record = run.fight_next()
        if not record.boss_room or run.finished and not run.cleared:
            continue
        boss = [e for e in record.result.summary.damage_taken if e not in names]
        parts = ["Floor {:>3}: beat {}".format(
                     record.floor, boss[0].rstrip("0123456789 ") if boss else "the boss"),
                 health_text(run)]
        new = run.loot[loot:]
        got = dict((k, n - crystals.get(k, 0)) for k, n in run.crystals.items())
        found = [item_name(t) for t in new] + ([stacks_text(got)] if any(got.values()) else [])
        loot, crystals = len(run.loot), dict(run.crystals)
        if found:
            parts.append("found " + ", ".join(found))
        ups = ["{} {}".format(m.name, m.level) for m in party.members if m.level > levels[m.name]]
        levels = dict((m.name, m.level) for m in party.members)
        if ups:
            parts.append(c("level up: " + ", ".join(ups), "green"))
        if not run.finished and run.trials.history and run.trials.history[-1][2]:
            parts.append(c("Trial: " + run.trials.history[-1][2], "yellow"))
        floors.append("  " + " | ".join(parts))
        print(floors[-1])
    game.end_turn()
    if log is not None:
        log.after_run(game_round, party, run)
    if len(floors) > LAST_FLOORS:                    # keep the report on one screen
        if confirm("See every floor again, page by page?", False):
            clear()
            show_list(floors)
        clear()
        print("\n".join(floors[-LAST_FLOORS:]))
    report(party, run, names, best)
    return run


def member_lines(run):
    """What each character did in the whole run, not only the last battle.
    A golem's part is its caster's."""
    out = []
    for m in run.party:
        damage = attacks = missed = 0
        deaths = []
        for r in run.battles:
            s = r.result.summary
            mine = (m.name, m.name + "'s Golem")
            damage += sum(total for (who, _), (_, total) in s.dealt.items() if who in mine)
            attacks += sum(s.attacks.get(who, 0) for who in mine)
            missed += sum(s.missed.get(who, 0) for who in mine)
            where = "floor {}, {}".format(r.floor, "boss" if r.boss_room else
                                          "battle {}".format((r.number - 1) % 5 + 1))
            deaths += ["{} to {}".format(where, killer if killer == source else
                                         "{} ({})".format(killer, source))
                       for victim, killer, source in s.deaths if victim == m.name]
        out.append("{}: {:,} damage, {} attack{}, {} missed{}".format(
            m.name, damage, attacks, "" if attacks == 1 else "s", missed,
            "; died on " + deaths[-1] if deaths else "")
            + (" ({} deaths)".format(len(deaths)) if len(deaths) > 1 else ""))
    return out


def help_line():
    return "Stuck on floor 1: you get {} and {:,} gold.".format(
        ", ".join("1 {} Bundle".format(r.capitalize()) for r in STUCK_BUNDLES), STUCK_GOLD)


def report(party, run, names, best):
    last = run.battles[-1]
    if run.cleared:
        print(c("\n  CLEARED! +{} token{}.".format(run.tokens, "" if run.tokens == 1 else "s"),
                "yellow"))
    else:
        where = "the boss room" if last.boss_room else \
            "battle {}".format((last.number - 1) % 5 + 1)
        print(c("\n  Wiped on floor {}, in {}.".format(last.floor, where), "red"))
    subheader("The last battle ({} Cycles)".format(last.result.cycles))
    for line in last.result.summary.lines(names):
        print("  " + line)
    subheader("This run")
    print("  Reached floor {}{}".format(last.floor, c(" (your deepest yet)", "green")
                                        if last.floor > best else ""))
    for line in member_lines(run):
        print("  " + line)
    print("  {:,} EXP, {:,} gold, {} Bundles and items{}".format(
        run.exp_earned, run.gold, len(run.loot),
        ", " + stacks_text(run.crystals) if run.crystals else ""))
    if run.left_behind:
        print("  {} left behind (item filter or full bag)".format(len(run.left_behind)))
    if run.helped:
        note("  " + c(help_line(), "green"))
    ups = ["{} +{}".format(n, v) for n, v in run.levels.items() if v]
    if ups:
        print("  Levels: " + ", ".join(ups))


def chest_menu(party):
    clear()
    rows = [item_name(ch.item) if ch.item is not None else "{:,} {}".format(
        ch.amount, STACK_NAMES.get(ch.currency, ch.currency)) for ch in party.chests]
    for ch in party.chests:
        if ch.item is not None:
            print(item_text(ch.item))
            print()
    pick = menu("Dungeon Reward Chests: pick one", rows, back_label="Later (make room first)")
    if pick is not None:
        attempt(party.pick_chest, pick)


# --- The race --------------------------------------------------------------------------------------------
def autosave(game, path):
    """At every turn screen and after every run. A full disk doesn't stop
    the game. Returns False if it didn't work."""
    if path is None:
        return False
    try:
        save_game(game, path)
    except OSError as e:
        note(c("  Couldn't save ({}). Quitting now loses what isn't saved.".format(
            e.strerror or e), "red"))
        return False
    return True


def play(game, path=None):
    """Until someone wins or a player quits. path: the save file (None: not
    saved); it's removed once the race is won. Returns the winner or None."""
    while game.winner is None:
        party = game.party
        if party.rival is not None:
            rival_turn(game)
            continue
        if ui.listener is not None:
            ui.listener.turn(game)
        if party.claude is not None:
            if not claude_turn(game, path):
                return None
            continue
        dungeon = prep(game, party, path)
        if dungeon is None:
            if ui.listener is not None:
                ui.listener.end("quit", game)
            return None
        watch(game, dungeon)
        autosave(game, path)
        if party.chests:
            chest_menu(party)
        pause()
    if ui.listener is not None:
        ui.listener.end("win", game)
    if any(p.claude is not None for p in game.parties):
        from . import claude_player
        claude_player.race_over(game)
    clear()
    header("{} wins the race with {} tokens!".format(game.winner.name, game.winner.tokens))
    show_leaderboard(game)
    if path is not None and os.path.exists(path):
        os.remove(path)
    pause()
    return game.winner


def claude_turn(game, path):
    """The turn of a party played through the claude_player folder. False:
    quit the game."""
    from . import claude_player as cp
    party, best, game_round, log = game.party, game.party.best_floor, game.round, ui.listener
    try:
        cp.prep(game, party, lambda: autosave(game, path))
    except KeyboardInterrupt:
        clear()
        pick = menu("{} is played by Claude".format(party.name), [
            "Keep waiting", "Run on its standing orders this turn", "Someone here plays it from now on"],
            back_label="Quit the game (the race is saved)")
        if pick is None:
            if log is not None:
                log.end("quit", game)
            return False
        if pick == 1:
            party.claude.repeat = 1
        elif pick == 2:
            party.claude = None
        return True
    full_hp = dict((m.name, m.stats()["hp"]) for m in party.members)
    if log is not None:
        log.before_run(party)
    run = game.take_turn()
    if log is not None:
        log.after_run(game_round, party, run)
    cp.after_run(party, run, best, full_hp, game_round)
    autosave(game, path)
    turn_line(party, run, best, "Claude")
    left = party.claude.repeat
    if left:                              # "go 5": or it looks like its turn is skipped
        note("  {} plays its next {} on its standing orders, without asking Claude.".format(
            party.name, "turn" if left == 1 else "{} turns".format(left)))
    return True


def rival_turn(game):
    """An AI rival preps and runs; the players see one line."""
    party, best = game.party, game.party.best_floor
    print("  {} (AI) is in the dungeon...".format(party.name))
    game_round, log, began = game.round, ui.listener, time.time()
    party.rival.prepare(game.rng, game.parties)
    if log is not None:
        log.before_run(party, round(time.time() - began, 1))
    run = game.take_turn()
    if log is not None:
        log.after_run(game_round, party, run)
    turn_line(party, run, best, "AI")


def turn_line(party, run, best, who):
    end = "CLEARED it: +{} token{}".format(run.tokens, "" if run.tokens == 1 else "s") \
        if run.cleared else "wiped on floor {}".format(run.battles[-1].floor)
    note("  {} ({}) {}{}. Levels {}.".format(
        c(party.name, "bold"), who, c(end, "yellow" if run.cleared else None),
        " (their deepest yet)" if party.best_floor > best else "",
        ", ".join(str(m.level) for m in party.members)))


def new_game():
    import random
    players = prompt_int("How many players (AI rivals fill the other seats)", 1, MAX_PARTIES, 1)
    rng = random.Random()
    parties = []
    for i in range(players):
        names = [p.name for p in parties]
        if i and menu("Who plays party {}".format(i + 1), [
                "Someone here", "Claude, through the claude_player folder"], back_label=None):
            from . import claude_player
            parties.append(claude_player.make_party(names, rng))
        else:
            parties.append(make_party(i + 1, names, rng))
    parties = fill_with_rivals(parties, rng)
    for p in parties:
        p.get_starting_bundles()
    return Game(parties, seed=rng.getrandbits(64))


def main():
    while True:
        clear()
        header("COMPETITIVE RPG PARTY")
        races = saved_races()
        rows = ["New race"] + ["Continue: " + race_name(p) for p in races]
        pick = menu(None, rows + (["Delete a saved race"] if races else []), back_label="Quit")
        if pick is None:
            return
        if pick == 0:
            logged(new_race, PlayLog())
        elif pick <= len(races):
            logged(continue_race, PlayLog(race_name(races[pick - 1])), races[pick - 1])
        else:
            clear()
            pick = menu("Delete which race", [race_name(p) for p in races])
            if pick is not None and confirm("Delete {} for good?".format(
                    race_name(races[pick])), False):
                os.remove(races[pick])


def logged(what, log, *args):
    """Play with the playtest log on. A crash goes into it."""
    ui.listener = log
    try:
        what(*args)
    except KeyboardInterrupt:
        log.end("stopped")
        raise
    except Exception:
        log.crash()
        traceback.print_exc()
        print(c("\nThe game broke. What happened is in {}\n"
                "The race is saved: start the game again and pick Continue. If it breaks at the "
                "same spot,\nchange something before the run (like the turn order).".format(
                    log.path), "red"))
        sys.exit(1)
    finally:
        ui.listener = None


def new_race():
    game = new_game()
    path = new_path(game)
    ui.listener.start(race_name(path))
    ui.listener.race(game)
    play(game, path)


def continue_race(path):
    try:
        game = load_game(path)
    except SaveError as e:
        note(c("  Can't continue {}. {}".format(race_name(path), e), "red"))
        return
    for p in game.parties:
        if p.claude is not None and menu("Who plays {}".format(p.name), [
                "Claude, through the claude_player folder", "Someone here, from now on"],
                back_label=None):
            p.claude = None
    play(game, path)
