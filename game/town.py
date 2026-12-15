"""Town: the prep phase for human parties. This is where the game is played.

human_turn() returns the chosen Dungeon, or None if the player quits.
"""

from . import ai
from .items import SLOTS, SLOT_LABELS, describe_diff
from .leaderboard import show_dungeon_records, show_leaderboard
from .save import save_game
from .stats import PRIMARY_STATS, STAT_LABELS, DERIVED_STATS, format_stat
from .ui import c, confirm, header, menu, pause, prompt_int, prompt_text, subheader


def human_turn(state, party):
    while True:
        header("Round {}/{} - {} - {}g".format(
            state.round_no, state.max_rounds, party.label(), party.gold))
        points = party.unspent_points()
        options = [
            "View party",
            "Manage equipment",
            "Spend stat points" + (c(" ({} unspent)".format(points), "yellow") if points else ""),
            "Auto-equip best gear",
            "Shop ({} items)".format(len(state.shop.items)),
            "Stash ({} items)".format(len(party.stash)),
            "Leaderboard, records & news",
            c("Enter a dungeon", "bold"),
            "Save game as...",
            "Settings",
        ]
        choice = menu("Town", options, back_label="Save & quit to main menu")
        if choice is None:
            path = save_game(state)
            print("Saved to {}".format(path))
            return None
        if choice == 0:
            view_party(party)
        elif choice == 1:
            manage_equipment(party)
        elif choice == 2:
            spend_points(party)
        elif choice == 3:
            changes = ai.auto_equip(party)
            for hero, item in changes:
                print("  {} equips {}".format(hero.name, item.label()))
            if not changes:
                print("  No upgrades in the stash.")
            pause()
        elif choice == 4:
            shop_menu(state, party)
        elif choice == 5:
            stash_menu(state, party)
        elif choice == 6:
            show_leaderboard(state.parties)
            show_dungeon_records(state.dungeons)
            subheader("News")
            for e in state.events[-10:]:
                print("  " + e)
            pause()
        elif choice == 7:
            dungeon = pick_dungeon(state)
            if dungeon is not None:
                return dungeon
        elif choice == 8:
            name = prompt_text("Save name", state.save_name)
            state.save_name = name
            print("Saved to {}".format(save_game(state)))
        elif choice == 9:
            settings_menu(state)


# --- views ---------------------------------------------------------------
def print_hero(hero, detailed=False):
    primary, derived = hero.full_stats()
    print(c(hero.title(), "bold") + "  XP {}/{}".format(hero.xp, hero.xp_to_next())
          + (c("  +{} pts".format(hero.stat_points), "yellow") if hero.stat_points else ""))
    print("    " + "  ".join("{} {}".format(STAT_LABELS[k], format_stat(k, primary[k]))
                             for k in PRIMARY_STATS))
    print("    " + "  ".join("{} {}".format(STAT_LABELS[k], format_stat(k, derived[k]))
                             for k in DERIVED_STATS))
    if detailed:
        for slot in SLOTS:
            item = hero.equipment[slot]
            print("    {:<8} {}".format(SLOT_LABELS[slot], item.label() if item else c("-", "dim")))


def view_party(party):
    subheader(party.name)
    for hero in party.heroes:
        print_hero(hero, detailed=True)
        print()
    pause()


def choose_hero(party, title="Choose a hero"):
    idx = menu(title, [h.title() for h in party.heroes])
    return None if idx is None else party.heroes[idx]


def manage_equipment(party):
    while True:
        hero = choose_hero(party)
        if hero is None:
            return
        while True:
            print()
            print_hero(hero, detailed=True)
            options = []
            for slot in SLOTS:
                item = hero.equipment[slot]
                n = len([i for i in party.stash if i.slot == slot])
                options.append("{:<8} {}  {}".format(
                    SLOT_LABELS[slot], item.label() if item else c("-", "dim"),
                    c("({} in stash)".format(n), "dim") if n else ""))
            idx = menu("Slot", options)
            if idx is None:
                break
            slot_menu(party, hero, SLOTS[idx])


def slot_menu(party, hero, slot):
    current = hero.equipment[slot]
    candidates = [i for i in party.stash if i.slot == slot]
    if current:
        subheader("Equipped")
        for line in current.describe():
            print("  " + line)
    before = hero.stats()
    options = []
    for item in candidates:
        options.append("{}  -> {}".format(item.label(),
                                         describe_diff(before, hero.stats_if_equipped(item))))
    if current:
        options.append("Unequip")
    if not options:
        print("  Nothing in the stash for this slot.")
        pause()
        return
    idx = menu("Equip what?", options)
    if idx is None:
        return
    if current and idx == len(options) - 1:
        party.stash.append(hero.unequip(slot))
        return
    item = candidates[idx]
    for line in item.describe():
        print("  " + line)
    if confirm("Equip on {}?".format(hero.name)):
        party.remove_from_stash(item)
        old = hero.equip(item)
        if old:
            party.stash.append(old)


def spend_points(party):
    while True:
        heroes = [h for h in party.heroes if h.stat_points]
        if not heroes:
            print("  No unspent points.")
            pause()
            return
        idx = menu("Spend points", ["{} ({} pts)".format(h.title(), h.stat_points) for h in heroes]
                   + ["Auto-spend for everyone"])
        if idx is None:
            return
        if idx == len(heroes):
            for h in heroes:
                ai.auto_allocate(h)
            continue
        hero = heroes[idx]
        print_hero(hero)
        sidx = menu("Which stat?", [STAT_LABELS[s] for s in PRIMARY_STATS])
        if sidx is None:
            continue
        n = prompt_int("How many points", 1, hero.stat_points, hero.stat_points)
        hero.allocate(PRIMARY_STATS[sidx], n)


def shop_menu(state, party):
    shop = state.shop
    while True:
        subheader("Shop (shared - stock level {}) - you have {}g".format(shop.level, party.gold))
        if not shop.items:
            print("  Sold out until next round.")
            pause()
            return
        idx = menu(None, ["{}  {}g".format(i.label(), i.value) for i in shop.items])
        if idx is None:
            return
        item = shop.items[idx]
        for line in item.describe():
            print("  " + line)
        for hero in party.heroes:
            print("    {:<10} {}".format(hero.name, describe_diff(
                hero.stats(), hero.stats_if_equipped(item))))
        if confirm("Buy for {}g?".format(item.value), False):
            ok, msg = shop.buy(party, idx)
            print("  " + c(msg, "green" if ok else "red"))


def stash_menu(state, party):
    while True:
        subheader("Stash - {}g".format(party.gold))
        if not party.stash:
            print("  Empty.")
            pause()
            return
        idx = menu(None, ["{}  (sells {}g)".format(i.label(), i.sell_value) for i in party.stash])
        if idx is None:
            return
        item = party.stash[idx]
        for line in item.describe():
            print("  " + line)
        if confirm("Sell for {}g?".format(item.sell_value), False):
            state.shop.sell(party, item)


def pick_dungeon(state):
    options = []
    for d in state.dungeons:
        options.append("T{} {:<16} difficulty {}+   record: floor {} ({})".format(
            d.tier, d.name, d.start_difficulty, d.record_depth, d.record_holder or "-"))
    idx = menu("Choose a dungeon (you crawl until wiped)", options)
    if idx is None:
        return None
    return state.dungeons[idx]


def settings_menu(state):
    cur = state.settings.get("show_ai_turns", True)
    if confirm("Show AI turns in detail? (currently {})".format("on" if cur else "off"), cur):
        state.settings["show_ai_turns"] = True
    else:
        state.settings["show_ai_turns"] = False
