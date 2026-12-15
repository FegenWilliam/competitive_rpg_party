"""The shared map: a list of dungeons every party can enter, plus the crawl
loop (fight floor after floor until the party wipes, then respawn).

Shared state per dungeon: the deepest floor any party has reached and who
holds that record. Beating the record gives renown.
"""

from . import config
from .combat import Combatant, run_battle, MONSTERS as MONSTER_TEAM
from .items import generate_item
from .monsters import MONSTERS, monster_stats

DUNGEON_DEFS = [
    {"id": "warrens", "name": "Goblin Warrens", "tier": 1,
     "monsters": ["goblin", "goblin_archer", "goblin_shaman"], "boss": "goblin_king"},
    {"id": "crypt", "name": "Sunken Crypt", "tier": 2,
     "monsters": ["skeleton", "ghoul", "lich_acolyte"], "boss": "bone_lord"},
    {"id": "ember", "name": "Ember Depths", "tier": 3,
     "monsters": ["imp", "magma_golem", "fire_cultist"], "boss": "ember_drake"},
    {"id": "spire", "name": "Frost Spire", "tier": 4,
     "monsters": ["ice_wolf", "frost_knight", "snow_witch"], "boss": "frost_giant"},
    {"id": "abyss", "name": "The Abyss", "tier": 5,
     "monsters": ["void_spawn", "mind_flayer", "void_spawn"], "boss": "abyssal_horror"},
]


class Dungeon(object):
    def __init__(self, id, name, tier, monsters, boss,
                 record_depth=0, record_holder=None, times_entered=0):
        self.id = id
        self.name = name
        self.tier = tier
        self.monsters = monsters
        self.boss = boss
        self.record_depth = record_depth      # deepest floor cleared by anyone
        self.record_holder = record_holder    # party name
        self.times_entered = times_entered

    @property
    def start_difficulty(self):
        return (self.tier - 1) * config.FLOORS_PER_TIER + 1

    def difficulty(self, floor):
        return self.start_difficulty + floor - 1

    def is_boss_floor(self, floor):
        return floor % config.BOSS_EVERY == 0

    def spawn(self, floor, rng):
        """Monsters for a floor, as Combatants."""
        diff = self.difficulty(floor)
        group = []
        if self.is_boss_floor(floor):
            boss = MONSTERS[self.boss]
            group.append(Combatant(boss["name"], MONSTER_TEAM,
                                   monster_stats(self.boss, diff, boss=True),
                                   10 ** 9, boss["action"], boss=True))
            count = 1 + rng.randint(0, 1)
        else:
            count = min(5, 2 + floor // 3 + rng.randint(0, 1))
        for _ in range(count):
            key = rng.choice(self.monsters)
            t = MONSTERS[key]
            group.append(Combatant(t["name"], MONSTER_TEAM, monster_stats(key, diff),
                                   10 ** 9, t["action"]))
        return group

    def to_dict(self):
        return {"id": self.id, "record_depth": self.record_depth,
                "record_holder": self.record_holder,
                "times_entered": self.times_entered}


def create_dungeons():
    return [Dungeon(d["id"], d["name"], d["tier"], d["monsters"], d["boss"])
            for d in DUNGEON_DEFS]


def load_dungeons(saved):
    """Static data comes from DUNGEON_DEFS; only shared state is saved."""
    dungeons = create_dungeons()
    by_id = dict((d["id"], d) for d in saved)
    for dg in dungeons:
        s = by_id.get(dg.id)
        if s:
            dg.record_depth = s["record_depth"]
            dg.record_holder = s["record_holder"]
            dg.times_entered = s["times_entered"]
    return dungeons


# --- crawling ----------------------------------------------------------
class CrawlReport(object):
    def __init__(self, party, dungeon):
        self.party = party
        self.dungeon = dungeon
        self.floors_cleared = 0
        self.kills = 0
        self.bosses = 0
        self.gold = 0
        self.renown = 0
        self.loot = []
        self.levelups = []        # (hero name, new level)
        self.new_record = False
        self.floor_lines = []     # one summary line per floor
        self.battle_logs = []     # full combat logs per floor


def crawl(party, dungeon, rng):
    """Fight floor after floor until the party wipes. Mutates the party
    (gold, loot, xp, renown) and the dungeon's shared record."""
    report = CrawlReport(party, dungeon)
    dungeon.times_entered += 1
    hp = dict((h.uid, int(h.stats()["max_hp"])) for h in party.heroes)

    floor = 1
    while floor <= config.MAX_FLOORS_PER_CRAWL:
        diff = dungeon.difficulty(floor)
        fighters = [Combatant.from_hero(h, hp[h.uid]) for h in party.heroes if hp[h.uid] > 0]
        monsters = dungeon.spawn(floor, rng)
        result = run_battle(fighters, monsters, rng)
        report.battle_logs.append(result.log)
        for f in fighters:
            hp[f.ref.uid] = max(0, f.hp)

        if not result.won:
            report.floor_lines.append("Floor {} (diff {}): WIPED by {}".format(
                floor, diff, ", ".join(m.name for m in monsters if m.alive)))
            break

        # --- rewards -------------------------------------------------
        survivors = [f.ref for f in fighters if f.alive]
        gold = 0
        xp = 0
        drops = []
        for m in result.kills:
            mult = 10 if m.boss else 1
            gold += int((3 + diff * 2) * rng.uniform(0.8, 1.2)) * mult
            xp += (5 + diff * 3) * (5 if m.boss else 1)
            luck = diff * config.LUCK_PER_DIFFICULTY
            n_drops = config.BOSS_DROPS if m.boss else (
                1 if rng.random() < config.DROP_CHANCE_PER_MONSTER else 0)
            for _ in range(n_drops):
                drops.append(generate_item(rng, diff, luck=luck + (0.5 if m.boss else 0)))
            if m.boss:
                report.bosses += 1
                report.renown += dungeon.tier * config.RENOWN_PER_BOSS_TIER

        for h in survivors:
            for _ in range(h.gain_xp(xp)):
                report.levelups.append((h.name, h.level))
        report.gold += gold
        report.kills += len(result.kills)
        report.loot.extend(drops)
        report.renown += diff * config.RENOWN_PER_FLOOR_DIFFICULTY
        report.floors_cleared = floor

        loot_text = ", ".join(i.label() for i in drops) if drops else "none"
        report.floor_lines.append("Floor {} (diff {}): cleared in {} rounds, +{}g, loot: {}".format(
            floor, diff, result.rounds, gold, loot_text))

        # survivors patch up a bit, the fallen stay down until respawn
        for h in survivors:
            max_hp = int(h.stats()["max_hp"])
            hp[h.uid] = min(max_hp, hp[h.uid] + int(max_hp * config.BETWEEN_FLOOR_HEAL))
        floor += 1

    # --- shared record --------------------------------------------------
    if report.floors_cleared > dungeon.record_depth:
        dungeon.record_depth = report.floors_cleared
        dungeon.record_holder = party.name
        report.new_record = True
        report.renown += config.RENOWN_NEW_RECORD

    # --- apply to party (loot is kept even though the party wiped) ------
    party.gold += report.gold
    party.stash.extend(report.loot)
    party.renown += report.renown
    lost = int(party.gold * config.WIPE_GOLD_LOSS)
    party.gold -= lost
    rec = party.record
    rec["crawls"] += 1
    rec["floors_cleared"] += report.floors_cleared
    rec["kills"] += report.kills
    rec["bosses"] += report.bosses
    rec["gold_earned"] += report.gold
    rec["deepest"] = max(rec["deepest"], dungeon.difficulty(report.floors_cleared)
                         if report.floors_cleared else 0)
    if report.new_record:
        rec["records_set"] += 1
    return report
