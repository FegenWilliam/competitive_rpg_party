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
        plain, more = (self.setup(1, e) for e in (0, 8))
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


class MassHealTest(unittest.TestCase):
    """MATK 1000 + 100 (staff), allies with 1000 Max HP."""

    def setup(self, level, healing=0, efficiency=0, strategy="support",
              tiles=((3, 4), (3, 5), (4, 4))):
        c = Character("Mia", strategy=strategy, arts_levels={"holy magic": 5})
        c.equip(Weapon("Staff", "staff", attack=100, stat_bonuses={
            "magical_damage": 1000, "healing_percent": healing,
            "healing_efficiency": efficiency}))
        c.skill_uses["Mass Heal"] = SKILLS["Mass Heal"].uses_needed(level)
        party = [(c, (3, 3), None, None)] + [
            (Character("A%d" % i), t, None, None) for i, t in enumerate(tiles)]
        b = Battle(party, [(Enemy("Ogre", {"hp": 10 ** 6}), (0, 0))], random.Random(1))
        mia, allies = b.units[0], b.units[1:-1]
        mia.mp = 1000
        for u in allies:
            u.max_hp, u.hp = 1000, 100
        return b, mia, allies, [s for s in mia.usable_skills() if s.name == "Mass Heal"][0]

    def amounts(self, *args, **kw):
        b, mia, allies, skill = self.setup(*args, **kw)
        b.execute(mia, Plan(skill, mia.tile, [], heal_target=allies[0], center=(3, 4)))
        return [u.hp - 100 for u in allies]

    def test_numbers(self):
        for level, mp, flat in ((1, 30, 15), (10, 39, 60), (20, 49, 110)):
            skill = self.setup(level)[3]
            self.assertEqual((skill.mp_cost, skill.heal, skill.level), (mp, flat, 5))

    def test_amounts(self):
        # own = 3% of 1000 + flat + 5% of 1100
        for level, healing, efficiency, middle, side in (
                (1, 0, 0, 100, 100),
                (5, 0, 0, 180, 120),                     # own 120; x 1.5
                (14, 10, 0, 272, 181),                   # own 165; + 10%
                (15, 10, 0, 331, 221),                   # own 170; + 10% + 20%
                (19, 0, 5, 441, 294),                 # own 105 + 30 + 110: 5% + 5% of MATK
                (20, 0, 5, 549, 366),                 # own 110 + 30 + 165: 5% + 2 x 5%
                (20, 10, 0, 380, 253)):               # own 195; + 10% + 20%
            self.assertEqual(self.amounts(level, healing, efficiency),
                             [middle, side, side], (level, healing, efficiency))

    def test_only_the_area_and_the_caster_too(self):
        b, mia, allies, skill = self.setup(1, tiles=((3, 4), (3, 7)))
        mia.hp = 1
        b.execute(mia, Plan(skill, mia.tile, [], heal_target=allies[0], center=(3, 4)))
        self.assertGreater(mia.hp, 1)
        self.assertEqual(allies[1].hp, 100)

    def test_one_random_debuff_each_from_level_10(self):
        lost = set()
        for level, left in ((9, 3), (10, 2)):
            for seed in range(12):
                b, mia, allies, skill = self.setup(level)
                b.rng = random.Random(seed)
                for u in allies[:2]:
                    u.poison, u.disoriented, u.stunned = [(5, "E 1")], True, 1
                b.execute(mia, Plan(skill, mia.tile, [], heal_target=allies[0], center=(3, 4)))
                for u in allies[:2]:
                    self.assertEqual(len(b.debuffs(u)), left)
                    lost |= {"poison", "stun", "disoriented"} - set(b.debuffs(u))
        self.assertEqual(lost, {"poison", "stun", "disoriented"})

    def test_curing_armor_break_gives_the_defense_back(self):
        b, _, allies, _ = self.setup(1)
        u = allies[0]
        u.stat_mods["physical_defense"] = 50
        before = u.stats()["physical_defense"]
        u.stat_mods["physical_defense"] -= 20
        u.armor_broken, u.breaks = 20, [("physical_defense", 20, "x", 1),
                                        ("magical_defense", 5, "x", 1)]
        b.cure(u, "armor break")
        self.assertEqual(u.stats()["physical_defense"], before)
        self.assertEqual([x[0] for x in u.breaks], ["magical_defense"])

    def test_support_and_guardian_use_it_for_2_or_more(self):
        for strategy in ("support", "guardian"):
            b, mia, allies, _ = self.setup(1, strategy=strategy)
            plan = b.decide(mia)
            self.assertEqual(plan.skill.name, "Mass Heal", strategy)
            b.execute(mia, plan)
            self.assertTrue(all(u.hp > 100 for u in allies))
            for u in allies[1:]:
                u.hp = u.max_hp
            mia.hp = mia.max_hp
            self.assertEqual(b.decide(mia).skill.name, "Heal", strategy)


if __name__ == "__main__":
    unittest.main()
