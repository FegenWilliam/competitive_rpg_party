"""Holy spells."""

import random
import unittest

from rpg.battle import Battle, Plan
from rpg.character import Character
from rpg.combat import Enemy
from rpg.equipment import Weapon
from rpg.skills import SKILLS


class HealTest(unittest.TestCase):
    def setup(self, level, efficiency=0):
        c = Character("Mia", attributes={"INT": 50}, strategy="support")
        c.equip(Weapon("Staff", "staff", attack=100, stat_bonuses={
            "magical_damage": 1000, "healing_efficiency": efficiency}))
        c.skill_uses["Heal"] = SKILLS["Heal"].uses_needed(level)
        bo = Character("Bo", attributes={"VIT": 500})
        b = Battle([(c, (3, 3), None, None), (bo, (3, 4), None, None)],
                   [(Enemy("Ogre", {"hp": 10 ** 6}), (0, 0))], random.Random(1))
        mia, bo = b.units[:2]
        mia.mp, bo.hp = 1000, 1
        return b, mia, bo, [s for s in mia.usable_skills() if s.name == "Heal"][0]

    def cast(self, b, mia, target, skill):
        before = target.hp
        b.execute(mia, Plan(skill, mia.tile, [], heal_target=target))
        return target.hp - before

    def test_numbers(self):
        for level, mp, flat in ((1, 20, 20), (10, 29, 56), (20, 39, 96)):
            skill = self.setup(level)[3]
            self.assertEqual((skill.mp_cost, skill.heal), (mp, flat))

    def test_amount(self):
        for level, bonus in ((1, 0), (9, 0), (10, 10)):
            b, mia, bo, skill = self.setup(level)
            own = (skill.heal + bo.max_hp * 5 // 100
                   + mia.character.heal_amount(skill, mia.stats()) * 100 // (100 + bonus)
                   - skill.heal)
            self.assertAlmostEqual(self.cast(b, mia, bo, skill), own * (100 + bonus) // 100,
                                   delta=1)

    def test_heals_the_caster(self):
        b, mia, _, skill = self.setup(1)
        mia.hp = 1
        self.assertGreater(self.cast(b, mia, mia, skill), 0)

    def test_efficiency_boosts_only_the_matk_part(self):
        plain, more = (self.setup(1, e) for e in (0, 100))
        a, c = (s[1].character.heal_amount(s[3], s[1].stats(), 1000) for s in (plain, more))
        self.assertAlmostEqual(c - 70, 2 * (a - 70), delta=1)      # 20 + 5% of 1000

    def test_healing_buff_after_it_and_no_stacking(self):
        b, mia, bo, skill = self.setup(4)
        self.cast(b, mia, bo, skill)
        self.assertFalse(mia.buffs)
        b, mia, bo, skill = self.setup(5)
        first = self.cast(b, mia, bo, skill)
        for _ in range(2):                            # the 2nd refresh adds nothing
            bo.hp = 1
            self.assertEqual(self.cast(b, mia, bo, skill), first * 110 // 100)
        b.cycles += 1
        self.assertEqual(mia.stats()["healing_percent"], 10)
        b.cycles += 1
        self.assertEqual(mia.stats().get("healing_percent", 0), 0)

    def test_staggers(self):
        for level, left in ((14, 5), (15, 3), (19, 3), (20, 0)):
            b, mia, bo, skill = self.setup(level)
            bo.movement.stagger(5)
            self.cast(b, mia, bo, skill)
            self.assertEqual(bo.movement.staggered, left, level)
        b, mia, bo, skill = self.setup(15)
        bo.movement.stagger(1)
        self.cast(b, mia, bo, skill)
        self.assertEqual(bo.movement.staggered, 0)

    def test_old_mini_heal_progress(self):
        data = Character("Mia").to_dict()
        data["skill_uses"], data["seen_skills"] = {"Mini-Heal": 12}, ["Mini-Heal"]
        c = Character.from_dict(data)
        self.assertEqual((c.skill_uses, c.seen_skills), ({"Heal": 12}, {"Heal"}))


if __name__ == "__main__":
    unittest.main()
