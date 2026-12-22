"""Fire staff skills: Fireball, Scorch."""
import random
import unittest

from rpg.battle import Battle, Plan
from rpg.character import Character
from rpg.combat import Enemy
from rpg.equipment import Weapon
from rpg.skills import SKILLS, spells


class FireballTest(unittest.TestCase):
    def setup(self, level=1, strategy="aggressive", hp=10 ** 6, mdef=0, foe=None, mages=1):
        def mage(name):
            c = Character(name, attributes={"INT": 50}, strategy=strategy)
            c.equip(Weapon("Staff", "staff", attack=100, element="fire"))
            c.skill_uses["Fireball"] = SKILLS["Fireball"].uses_needed(level)
            return c
        stats = {"hp": hp, "magical_defense": mdef, "movement": 0}
        b = Battle([(mage("M%d" % i), (4, 3 + i), None, None) for i in range(mages)],
                   [(foe or Enemy("Ogre", stats), (2, 3))], random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        for u in b.units[:mages]:
            u.mp = u.max_mp = 1000
        return b, b.units[0], b.units[-1]

    def cast(self, b, unit, target):
        skill = [s for s in unit.usable_skills() if s.name == "Fireball"][0]
        before = target.hp
        b.execute(unit, Plan(skill, unit.tile, [], target, hits=[(target, 0)]))
        return before - target.hp

    def test_numbers_and_unlock(self):
        self.assertEqual(spells("fire"), ["Fireball"])
        for level, mp, pct in ((1, 15, 130), (20, 53, 206)):
            skill = SKILLS["Fireball"].at_level(level)
            self.assertEqual((skill.mp_cost, skill.damage_percent), (mp, pct))

    def test_burn_25_from_level_5(self):
        for level, pct in ((4, 20), (5, 25)):
            b, m, ogre = self.setup(level)
            dealt = self.cast(b, m, ogre)
            self.assertEqual(b.burn.start_turn(ogre.uid), dealt * pct // 100)

    def test_fire_affinity_adds(self):
        b, m, ogre = self.setup(5)
        m.character.perk_flag = lambda name: name == "fire_affinity"
        dealt = self.cast(b, m, ogre)
        self.assertEqual(b.burn.start_turn(ogre.uid), dealt * 30 // 100)

    def test_scorch_boosts_the_burn_then_ends(self):
        b, m, ogre = self.setup(10)
        first = self.cast(b, m, ogre)
        self.assertEqual(ogre.scorched, 1)
        before = ogre.hp
        b.take_turn(ogre)
        self.assertEqual(before - ogre.hp, first * 25 // 100 * 125 // 100)
        self.assertEqual(ogre.scorched, 0)
        self.assertEqual(self.cast(b, m, ogre), first)      # a lone mage: gone again

    def test_second_mage_and_the_20_percent(self):
        for level, factor in ((10, 1.25), (15, 1.5)):
            b, m, ogre = self.setup(level, mages=2)
            first = self.cast(b, m, ogre)                    # not on its own hit
            self.assertAlmostEqual(self.cast(b, b.units[1], ogre) / float(first), factor, 1)

    def test_only_fire_damage(self):
        b, m, ogre = self.setup(10)
        bolt = b.hit_amount(m, ogre, SKILLS["Bolt"])
        ogre.scorched = 1
        self.assertEqual(b.hit_amount(m, ogre, SKILLS["Bolt"]), bolt)

    def test_longer_scorch_stays(self):
        b, m, ogre = self.setup(20)
        self.cast(b, m, ogre)
        self.assertEqual(ogre.scorched, 2)
        b.execute(m, Plan(SKILLS["Fireball"].at_level(10), m.tile, [], ogre, hits=[(ogre, 0)]))
        self.assertEqual(ogre.scorched, 2)
        b.take_turn(ogre)
        self.assertEqual(ogre.scorched, 1)
        ogre.stunned = 1                                    # a stunned turn counts
        b.take_turn(ogre)
        self.assertEqual(ogre.scorched, 0)

    def test_purify(self):
        b, m, ogre = self.setup(10)
        self.cast(b, m, ogre)
        self.assertIn("scorch", b.debuffs(ogre))
        b.purify(ogre)
        self.assertEqual(ogre.scorched, 0)

    def test_burn_estimate_is_what_burns(self):
        for level in (1, 5, 10, 20):
            b, m, ogre = self.setup(level, mdef=30)
            skill = [s for s in m.usable_skills() if s.name == "Fireball"][0]
            guess = b.burn_estimate(m, ogre, skill, b.hit_amount(m, ogre, skill))
            self.cast(b, m, ogre)
            before = ogre.hp
            b.take_turn(ogre)
            self.assertEqual(before - ogre.hp, guess)

    def test_who_uses_it(self):
        for strategy, uses in (("aggressive", True), ("focus", True), ("turtle", False),
                               ("support", False), ("kiting", False)):
            b, m, _ = self.setup(1, strategy=strategy)
            plan = b.decide(m)
            self.assertEqual(plan.skill is not None and plan.skill.name == "Fireball",
                             uses, strategy)


if __name__ == "__main__":
    unittest.main()
