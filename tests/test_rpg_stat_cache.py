"""Stats are worked out on dungeon enter, then only redone when a buff or
debuff changes them. These check they never go stale."""

import random
import unittest

from rpg.battle import Battle, Unit
from rpg.base_items import BASE_ITEMS
from rpg.character import Character
from rpg.combat import Enemy
from rpg.dungeon import Dungeon, DungeonRun
from rpg.enemies import EnemyTemplate
from rpg.equipment import Weapon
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
        while not run.finished:
            run.fight_next()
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


if __name__ == "__main__":
    unittest.main()
