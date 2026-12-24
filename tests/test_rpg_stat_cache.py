"""Stats are worked out on dungeon enter, then only redone when a buff or
debuff changes them. These check they never go stale."""

import os
import random
import unittest

from rpg.battle import Battle, Unit
from rpg.base_items import BASE_ITEMS
from rpg.character import DUNGEON_FACTS, Character
from rpg.combat import Enemy
from rpg.dungeon import Dungeon, DungeonRun
from rpg.enemies import EnemyTemplate
from rpg.equipment import Subweapon, Weapon
from rpg.skills import SKILLS, WEAPON_ART

ATTRIBUTES = ("STR", "INT", "DEX", "VIT", "AGI", "LUK")


def hero(name, weapon, strategy, rng, cls=None):
    c = Character(name, attributes=dict((a, rng.randint(60, 250)) for a in ATTRIBUTES),
                  strategy=strategy, arts_levels={weapon: 20})
    if cls:
        c.character_class, c.class_ranks = cls, {cls: 5}
    for base in rng.sample(BASE_ITEMS, len(BASE_ITEMS)):
        kind, _, sub = base.slot.partition(":")
        if (kind != "weapon" or sub == weapon) and rng.random() < 0.2:
            try:
                c.equip(base.create(60, "rare", rng=rng))
            except ValueError:
                pass
    if c.equipment["weapon"] is None:
        c.equip(Weapon("W", weapon, attack=60))
    for s in SKILLS.values():
        if s.category == WEAPON_ART and s.weapon_type == weapon:
            c.skill_uses[s.name] = s.uses_needed(20)
    return c


class StatsNeverStaleTest(unittest.TestCase):
    def setUp(self):
        self.real, self.checked = Unit.stats, 0

        def stats(unit, weapon=None):
            got, c = self.real(unit, weapon), unit.character
            kept = c._sheets if c is not None else None
            if c is not None:
                c._sheets = None                      # work everything out fresh
            try:
                fresh = unit.work_out_stats(weapon)
            finally:
                if c is not None:
                    c._sheets = kept
            self.checked += 1
            self.assertEqual(got, fresh, unit.uid)
            return got
        Unit.stats = stats

    def tearDown(self):
        Unit.stats = self.real

    def test_dungeon_run(self):
        rng = random.Random(3)
        party = [hero("A", "sword", "aggressive", rng, "Sword Adept"),
                 hero("B", "spear", "focus", rng, "Spear Adept"),
                 hero("C", "axe", "guardian", rng, "Axe Adept"),
                 hero("D", "bow", "kiting", rng, "Bow Adept")]
        for c in party:
            c.unmet_requirements = lambda: {}
        mob = EnemyTemplate("Mob", "physical", attack=60, hp=1500, physical_defense=60)
        boss = EnemyTemplate("Boss", "physical", attack=90, hp=9000, physical_defense=90,
                             boss=True)
        run = DungeonRun(party, Dungeon("Test", 1, [mob], boss=boss, floors=3), rng=rng)
        facts = 0
        while not run.finished:
            run.fight_next()
            for c in party:                           # gear facts: same as fresh?
                kept, c._sheets = dict(c._facts), None
                for (name, *args), value in kept.items():
                    self.assertEqual(getattr(c, name)(*args), value, name)
                    facts += 1
                if not run.finished:
                    c._sheets = {}
        self.assertGreater(facts, 50)
        self.assertGreater(self.checked, 500)
        self.assertTrue(all(c._sheets is None for c in party))    # out: fresh again


class RecheckTest(unittest.TestCase):
    def setUp(self):
        self.c = Character("Ann", attributes=dict((a, 50) for a in ATTRIBUTES))
        self.c.equip(Weapon("Sword", "sword", attack=10))
        self.b = Battle([(self.c, (2, 3), None, None)], [(Enemy("Ogre", {"hp": 100}), (1, 3))],
                        random.Random(1))
        self.ann = self.b.units[0]
        self.ann.stats()
        self.sheets = self.fresh = 0
        sheet, work = self.c.stats, self.ann.work_out_stats

        def count_sheet(*args, **kw):
            self.sheets += 1
            return sheet(*args, **kw)

        def count_work(*args, **kw):
            self.fresh += 1
            return work(*args, **kw)
        self.c.stats, self.ann.work_out_stats = count_sheet, count_work

    def read(self):
        for _ in range(5):
            self.ann.stats()
        return self.sheets, self.fresh

    def test_things_that_are_not_stats_dont_recheck(self):
        self.ann.movement.stagger(1)                  # a crit
        self.ann.stunned, self.ann.disoriented, self.ann.bleed = 1, True, 500
        self.ann.hp -= 5
        self.assertEqual(self.read(), (0, 0))

    def test_a_debuff_redoes_only_the_battle_part(self):
        self.b.apply_break(self.ann, "physical_defense", 5, self.b.units[1])
        self.ann.slowed = True
        self.assertEqual(self.read(), (0, 1))         # the gear sheet isn't touched
        self.ann.slowed = True                        # already slowed: nothing changed
        self.assertEqual(self.read(), (0, 1))


class SkillListTest(unittest.TestCase):
    """The usable list: on dungeon enter and Mastery level up. Skill Levels:
    on dungeon enter and Skill Level up."""

    def setUp(self):
        self.c = Character("Ann", arts_levels={"spear": 2})
        self.c.equip(Weapon("Spear", "spear", attack=10))
        self.need = SKILLS["Puncture"].uses_needed(2)
        self.c.skill_uses["Puncture"] = self.need - 1
        self.c.open_sheet()                           # dungeon enter

    def names(self):
        return [s.name for s in self.c.ready_skills()]

    def test_kept_until_a_level_up(self):
        first = self.c.ready_skills()
        self.assertIs(self.c.ready_skills(), first)
        self.assertEqual((first[0].skill_level, self.c.skill_mp_cost(first[0])), (1, 10))
        self.c.record_skill_use("Puncture")           # Skill Level 2
        now = self.c.ready_skills()[0]
        self.assertEqual((now.skill_level, self.c.skill_mp_cost(now)), (2, 11))
        kept = self.c.ready_skills()
        self.c.record_skill_use("Puncture")           # a use without a level up
        self.assertIs(self.c.ready_skills(), kept)

    def test_mastery_level_up_unlocks(self):
        self.assertEqual(self.names(), ["Puncture"])
        self.c.mastery_level_up("spear")
        self.assertEqual(self.names(), ["Puncture", "Spear Throw"])

    def test_same_as_fresh_after_a_battle(self):
        rng = random.Random(5)
        for name in ("Puncture", "Spear Throw"):
            self.c.skill_uses[name] = SKILLS[name].uses_needed(3) - 1
        self.c.arts_levels["spear"], self.c.in_dungeon = 3, True
        self.c.open_sheet()
        b = Battle([(self.c, (2, 3), None, None)], [(Enemy("Ogre", {"hp": 3000}), (1, 3))], rng)
        b.units[0].mp = 1000
        b.run()
        kept = [(s.name, s.skill_level, s.mp_cost) for s in self.c.ready_skills()]
        self.c.close_sheet()
        self.assertEqual(kept, [(s.name, s.skill_level, s.mp_cost)
                                for s in self.c.ready_skills()])
        self.assertGreater(max(level for _, level, _ in kept), 2)    # it did level up


class SameSeedSameBattleTest(unittest.TestCase):
    def test_full_ties_go_by_battle_order(self):
        for strategy in ("kiting", "focus"):
            for _ in range(5):
                c = Character("Ann", strategy=strategy)
                c.equip(Weapon("Bow", "bow", attack=10))
                b = Battle([(c, (4, 3), None, None)],
                           [(Enemy(n, {"hp": 1000}), (r, 3)) for n, r in
                            (("A", 2), ("B", 1), ("C", 0))], random.Random(1))
                units = list(b.units[1:])
                self.assertEqual(b.in_order(reversed(units)), units)
                self.assertEqual(b.in_order([units[1], units[1]]), [units[1]])

    def test_walk_distances_match_a_search_from_each_tile(self):
        from rpg.battle import _bfs, _steps_to
        rng = random.Random(4)
        tiles = [(r, c) for r in range(5) for c in range(7)]
        for _ in range(50):
            picked = rng.sample(tiles, 14)
            goals, blocked = set(picked[:4]), set(picked[4:])
            steps = _steps_to(goals, blocked)
            for start in set(tiles) - blocked:
                seen = _bfs(start, blocked)
                found = [seen[g][0] for g in goals if g in seen]
                self.assertEqual(steps.get(start), min(found) if found else None)

    def test_class_perks_follow_a_rank_up(self):
        c = Character("Ann")
        c.character_class = "Axe Adept"
        c.equip(Weapon("Axe", "axe", attack=10))
        c.open_sheet()
        before = c.active_perks()
        self.assertIs(c.active_perks(), before)       # kept for the run
        c.class_ranks["Axe Adept"] = 4
        c.rank_up()
        self.assertGreater(len(c.active_perks()), len(before))


class ForgetfulBattle(Battle):
    """Works everything out every time."""
    memo = property(lambda self: None, lambda self, value: None)


class DecisionMemoTest(unittest.TestCase):
    """What a unit remembers while it decides never changes a battle."""

    INNATE = {"fire": "Black Flame", "wind": "Soar", "water": "Tidal Wave",
              "earth": "Boulder Crush"}
    CLASSES = {"sword": ("Sword Adept", "Duelist", "Defender"), "axe": ("Axe Adept", "Duelist"),
               "spear": ("Spear Adept", "Duelist", "Defender"), "bow": ("Bow Adept",),
               "staff": ("Mage Adept", "Cleric Adept"), "dagger": ("Assassin",)}

    def fight(self, kind, seed, classes=False, healers=0):
        """healers: how many of the 4 are Clerics on support; the others start
        hurt, dead or debuffed, against enemies that last."""
        rng = random.Random(seed)
        party = []
        for i in range(4):
            weapon = rng.choice(("axe", "sword", "spear", "bow", "staff", "staff")
                                + (("dagger",) if classes else ()))
            if i < healers:
                weapon = "staff"
            element = rng.choice(("fire", "wind", "water", "earth")) if weapon == "staff" else None
            levels = dict((e + " magic", 20) for e in ("fire", "wind", "water", "earth", "holy"))
            levels[weapon] = rng.choice((5, 20))
            c = Character("P%d" % i, attributes=dict((a, rng.randint(40, 200)) for a in ATTRIBUTES),
                          arts_levels=levels, strategy=rng.choice(
                              ("aggressive", "focus", "guardian", "turtle", "kiting", "support")))
            stats = {"mp": 800, "extra_attack": rng.choice((0, 12))}
            if classes:
                c.character_class = rng.choice(self.CLASSES[weapon])
                c.class_ranks = {c.character_class: 5, c.class_info().prerequisite: 5}
            if weapon == "dagger":
                c.equip(Subweapon("W", "dagger", attack=80, stat_bonuses=stats), "weapon")
            else:
                c.equip(Weapon("W", weapon, attack=80, element=element, stat_bonuses=stats,
                               innate_spell=self.INNATE[element] if classes and element else None))
            if c.character_class == "Duelist":
                c.equip(Weapon("W2", weapon, attack=80), "subweapon")
            if i < healers:
                c.character_class, c.strategy = "Cleric Adept", "support"
                c.class_ranks = {"Cleric Adept": 5, "Cleric Trainee": 5}
            for name in SKILLS:
                c.skill_uses[name] = SKILLS[name].uses_needed(rng.choice((2, 10, 20)))
            c.irene_favour = rng.choice((0, 20))
            hp = None if i < healers or not healers else rng.choice((0, 30, 120))
            party.append((c, (3 + i % 2, 2 * i), hp, None))
        foes = [(Enemy("E%d" % i, {"hp": rng.choice((900, 6000)) * (10 if healers else 1),
                                   "physical_damage": 160,
                                   "physical_defense": 40, "magical_defense": 40,
                                   "movement": rng.choice((3, 4, 6))}, boss=(i == 0)),
                 (1, 1 + i)) for i in range(rng.randint(1, 5))]
        battle, seen = kind(party, foes, rng), []
        for u in battle.units:
            if healers and u.character is not None and u.alive:
                u.slowed, u.sluggish = rng.random() < 0.5, rng.random() < 0.5
        damage = battle.damage
        battle.damage = lambda who, target, amount, source: (
            seen.append((who and who.uid, target.uid, amount, source, target.tile)),
            damage(who, target, amount, source))[1]
        battle.run()
        return seen

    def test_same_battles_without_it(self):
        for seed in range(12):
            self.assertEqual(self.fight(Battle, seed), self.fight(ForgetfulBattle, seed), seed)

    def test_same_battles_with_classes_and_innate_spells(self):
        for seed in range(100, 116):
            self.assertEqual(self.fight(Battle, seed, True),
                             self.fight(ForgetfulBattle, seed, True), seed)

    def test_same_battles_with_healers(self):
        for seed in list(range(200, 208)) + [2228, 2301, 2320, 2321]:   # (Stealth's what if)
            self.assertEqual(self.fight(Battle, seed, True, 2),
                             self.fight(ForgetfulBattle, seed, True, 2), seed)


class LockedOnDungeonEnterTest(unittest.TestCase):
    def test_every_kept_fact_is_in_the_design_notes(self):
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "DESIGN_NOTES.md")
        with open(path, encoding="utf-8") as f:
            section = f.read().split("## Locked on dungeon enter")[1].split("\n## ")[0]
        for name in DUNGEON_FACTS:
            self.assertIn("`{}`".format(name), section)

    def test_open_sheet_reads_them_again(self):
        c = Character("Ann")
        c.equip(Weapon("Sword", "sword", attack=10))
        c.open_sheet()
        before = c.cleave()
        c.equipment["weapon"].cleave += 3
        self.assertEqual(c.cleave(), before)          # kept
        c.open_sheet()                                # a mid-run change says so
        self.assertEqual(c.cleave(), before + 3)


if __name__ == "__main__":
    unittest.main()
