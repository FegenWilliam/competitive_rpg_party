"""AI competitors: spend points, equip gear, shop, and pick a dungeon.
auto_equip / auto_allocate are also offered to human players as shortcuts."""

from .stats import PRIMARY_STATS

# How much each derived stat is worth to a class, for comparing gear.
CLASS_WEIGHTS = {
    "Warrior": {"max_hp": 0.25, "attack": 1.0, "magic": 0.0, "defense": 1.5,
                "speed": 0.5, "crit_chance": 20, "crit_damage": 5, "dodge": 25},
    "Rogue":   {"max_hp": 0.12, "attack": 1.5, "magic": 0.0, "defense": 0.5,
                "speed": 1.0, "crit_chance": 60, "crit_damage": 15, "dodge": 30},
    "Mage":    {"max_hp": 0.15, "attack": 0.0, "magic": 1.6, "defense": 0.5,
                "speed": 0.8, "crit_chance": 25, "crit_damage": 8, "dodge": 10},
    "Cleric":  {"max_hp": 0.2, "attack": 0.0, "magic": 1.3, "defense": 0.8,
                "speed": 0.8, "crit_chance": 5, "crit_damage": 2, "dodge": 10},
    "Ranger":  {"max_hp": 0.12, "attack": 1.3, "magic": 0.0, "defense": 0.5,
                "speed": 1.2, "crit_chance": 40, "crit_damage": 10, "dodge": 20},
}

# AI styles: how far above its estimated strength it dares to dive.
AI_STYLES = {
    "bold": {"desc": "Dives into dungeons above its level.", "reach": 3},
    "steady": {"desc": "Picks dungeons around its level.", "reach": 1},
    "cautious": {"desc": "Farms safe dungeons.", "reach": -1},
}


def hero_value(hero, stats=None):
    stats = stats or hero.stats()
    weights = CLASS_WEIGHTS[hero.hero_class]
    return sum(stats[k] * w for k, w in weights.items())


def auto_allocate(hero):
    """Spend all free points following the class priority list."""
    priority = hero.info["priority"]
    i = 0
    while hero.stat_points > 0:
        stat = priority[i % len(priority)]
        if stat in PRIMARY_STATS:
            hero.allocate(stat, 1)
        i += 1


def best_upgrade(party, items):
    """Find the (hero, item, gain) with the biggest value gain, or None."""
    best = None
    for hero in party.heroes:
        current = hero_value(hero)
        for item in items:
            gain = hero_value(hero, hero.stats_if_equipped(item)) - current
            if gain > 0.01 and (best is None or gain > best[2]):
                best = (hero, item, gain)
    return best


def auto_equip(party):
    """Greedily equip stash items while they improve a hero. Returns a list of
    (hero, item) equipped."""
    changes = []
    while True:
        found = best_upgrade(party, party.stash)
        if not found:
            return changes
        hero, item, _ = found
        party.remove_from_stash(item)
        old = hero.equip(item)
        if old is not None:
            party.stash.append(old)
        changes.append((hero, item))


def party_rating(party):
    """Rough strength estimate on the difficulty scale."""
    items = [i for h in party.heroes for i in h.equipment.values() if i]
    avg_ilvl = sum(i.ilvl for i in items) / float(len(items)) if items else 1
    return (party.avg_level() + avg_ilvl) / 2.0


def choose_dungeon(party, dungeons):
    reach = AI_STYLES.get(party.ai_style, AI_STYLES["steady"])["reach"]
    target = party_rating(party) + reach
    ok = [d for d in dungeons if d.start_difficulty <= target]
    return max(ok, key=lambda d: d.tier) if ok else dungeons[0]


def prepare(party, shop):
    """Everything an AI party does in town before a crawl. Returns log lines."""
    log = []
    for hero in party.heroes:
        if hero.stat_points:
            auto_allocate(hero)
    for hero, item in auto_equip(party):
        log.append("{} equips {}".format(hero.name, item.label()))

    # sell leftovers nobody wants
    for item in list(party.stash):
        if best_upgrade(party, [item]) is None:
            shop.sell(party, item)

    # buy the best affordable upgrade(s)
    while True:
        affordable = [i for i in shop.items if i.value <= party.gold]
        found = best_upgrade(party, affordable)
        if not found:
            break
        hero, item, _ = found
        shop.buy(party, shop.items.index(item))
        party.remove_from_stash(item)
        old = hero.equip(item)
        if old is not None:
            party.stash.append(old)
        log.append("{} buys and equips {}".format(hero.name, item.label()))
    return log
