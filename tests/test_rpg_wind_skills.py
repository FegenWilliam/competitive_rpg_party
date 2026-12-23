"""Wind spells (designer's, from 2026-12-23)."""
import random
import unittest

from rpg.battle import Battle, Plan
from rpg.character import Character
from rpg.combat import Enemy
from rpg.equipment import Subweapon, Weapon
from rpg.skills import SKILLS
from rpg.strategies import EnemySkillTimer


class DelayTest(unittest.TestCase):
    def turns(self, timer, n, delay_before=()):
        out = []
        for i in range(1, n + 1):
            if i in delay_before:
                timer.delay()
            out.append(timer.next_turn_uses_skill())
        return [i for i, used in enumerate(out, 1) if used]

    def test_every_third_turn(self):
        self.assertEqual(self.turns(EnemySkillTimer(), 9), [3, 6, 9])

    def test_delayed_once_until_used(self):
        for when in (1, 2, 3):
            self.assertEqual(self.turns(EnemySkillTimer(), 8, [when]), [4, 7])
        # wind damage every single turn: every 4th turn, never locked
        self.assertEqual(self.turns(EnemySkillTimer(), 12, range(1, 13)), [4, 8, 12])
        self.assertEqual(self.turns(EnemySkillTimer(every=1), 6, range(1, 7)), [2, 4, 6])


class GustTest(unittest.TestCase):
    def setup(self, level, foes=((2, 2), (2, 3), (2, 4), (0, 3)), strategy="aggressive",
              skill="Hard Stab", friend=False):
        c = Character("Mia", attributes={"INT": 50}, strategy=strategy,
                      arts_levels={"wind magic": 1})
        c.equip(Weapon("Staff", "staff", attack=100, element="wind"))
        c.skill_uses["Gust"] = SKILLS["Gust"].uses_needed(level)
        party = [(c, (3, 3), None, None)]
        if friend:
            party.append((Character("Bo"), (4, 5), None, None))
        b = Battle(party, [(Enemy("Ogre", {"hp": 10 ** 6, "magical_defense": 10, "movement": 0},
                                  skill=skill), t) for t in foes], random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        return b, b.units[0], b.units[len(party):]

    def cast(self, b, m):
        plan = max((p for p in b.plans(m, tiles={m.tile}) if p.skill is not None
                    and p.skill.name == "Gust"), key=lambda p: len(p.hits))
        b.execute(m, plan)

    def test_numbers(self):
        for level, cost, pct in ((1, 15, 90), (14, 41, 129), (15, 38, 132), (20, 48, 147)):
            b, m, _ = self.setup(level)
            skill = m.character.leveled_skill("Gust")
            self.assertEqual((m.character.skill_mp_cost(skill), skill.damage_percent), (cost, pct))
            m.mp = cost
            self.assertIn("Gust", [s.name for s in m.usable_skills()])
            self.cast(b, m)
            self.assertEqual(m.mp, 0)
            m.mp = cost - 1
            self.assertNotIn("Gust", [s.name for s in m.usable_skills()])

    def test_gains(self):
        for level, shatter, wind in ((4, 0, 0), (5, 5, 0), (10, 5, 1), (20, 5, 2)):
            b, m, foes = self.setup(level)
            m.mp = 1000
            matk = m.stats()["magical_damage"]
            self.cast(b, m)
            for u in foes[:3]:
                self.assertEqual(10 ** 6 - u.hp, matk * (87 + 3 * level) // 100 - 10)
                self.assertEqual((u.shattered, u.windswept), (shatter, wind))
            self.assertEqual((foes[3].hp, foes[3].windswept), (10 ** 6, 0))

    def test_gust_sets_it_off_then_puts_it_back(self):
        b, m, foes = self.setup(10)
        m.mp = 1000
        self.cast(b, m)
        self.assertEqual(foes[0].skill_timer.left, 3)       # nothing by itself
        self.cast(b, m)
        self.assertEqual((foes[0].skill_timer.left, foes[0].windswept), (4, 1))
        self.cast(b, m)
        self.assertEqual(foes[0].skill_timer.left, 4)       # once until it's used

    def test_other_damage_and_evasion_leave_it(self):
        b, m, foes = self.setup(10)
        foes[0].windswept = 1
        b.strike(m, foes[0], SKILLS["Fireball"], "Fireball")
        b.strike(m, foes[0], None, "Basic Attack")
        self.assertEqual(foes[0].windswept, 1)
        b.evades = lambda *a, **k: True
        b.strike(m, foes[0], SKILLS["Gust"], "Gust")
        self.assertEqual((foes[0].windswept, foes[0].skill_timer.left), (1, 3))

    def test_wind_quiver_sets_it_off(self):
        for kind in ("magical", "physical"):
            for element, left in (("wind", 4), ("fire", 3)):
                c = Character("Ann", attributes={"DEX": 50})
                c.equip(Weapon("Bow", "bow", attack=50, damage_type=kind))
                c.equip(Subweapon("Quiver", "quiver", element=element))
                b = Battle([(c, (4, 3), None, None)],
                           [(Enemy("Ogre", {"hp": 10 ** 6}, skill="Hard Stab"), t)
                            for t in ((2, 3), (2, 4))], random.Random(1))
                b.evades = lambda *a, **k: False
                ann, ogre, beside = b.units
                ogre.windswept = beside.windswept = 1
                b.strike(ann, ogre, None, "Basic Attack")
                # the arrow that hits the enemy beside it is wind damage too
                self.assertEqual((ogre.skill_timer.left, beside.skill_timer.left), (left, left))

    def test_cycle_end_and_purify(self):
        for level, after in ((10, [0, 0]), (20, [1, 0])):
            b, m, foes = self.setup(level, foes=((2, 3),))
            m.mp = 1000
            self.cast(b, m)
            left = []
            for _ in range(2):
                b.cycle_end_debuffs()
                left.append(foes[0].windswept)
            self.assertEqual(left, after)
        m.windswept = 2
        self.assertIn("windswept", b.debuffs(m))
        b.purify(m)
        self.assertEqual(m.windswept, 0)

    def test_guardian(self):
        for level, skill, uses in ((9, "Hard Stab", False), (10, "Hard Stab", True),
                                   (10, None, False)):
            b, m, foes = self.setup(level, strategy="guardian", skill=skill, friend=True)
            b.reachable = lambda unit, **k: {unit.tile: []}
            m.mp = 1000
            plan = b.decide(m)
            self.assertEqual(plan is not None and plan.skill is not None
                             and plan.skill.name == "Gust", uses, (level, skill))
        b, m, foes = self.setup(10, strategy="guardian", friend=True)
        b.reachable = lambda unit, **k: {unit.tile: []}
        m.mp = 1000
        for u in foes:
            u.skill_timer.delay()
        plan = b.decide(m)
        self.assertFalse(plan.skill is not None and plan.skill.name == "Gust")

    def test_lone_mage_makes_skills_rarer_not_never(self):
        for level, first in ((9, 3), (20, 4)):
            b, m, foes = self.setup(level, foes=((2, 3),))
            m.mp = m.max_mp = 10 ** 6
            m.hp = m.max_hp = 10 ** 9
            used = []
            for cycle in range(1, 9):
                self.cast(b, m)
                if foes[0].skill_timer.next_turn_uses_skill():
                    used.append(cycle)
                b.cycle_end_debuffs()
            self.assertEqual(used, [3, 6] if level == 9 else [4, 8])


class WindBladesTest(unittest.TestCase):
    NAME = "Wind Blades"

    def setup(self, level=1, mdef=100, hp=10 ** 6, mastery=5):
        c = Character("Mia", attributes={"INT": 50}, strategy="aggressive",
                      arts_levels={"wind magic": mastery})
        c.equip(Weapon("Staff", "staff", attack=100, element="wind"))
        c.skill_uses[self.NAME] = SKILLS[self.NAME].uses_needed(level)
        b = Battle([(c, (4, 3), None, None)],
                   [(Enemy("Ogre", {"hp": hp, "magical_defense": mdef, "movement": 0},
                           skill="Hard Stab"), (2, 3))], random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        b.units[0].mp = b.units[0].max_mp = 5000
        return b, b.units[0], b.units[1]

    def plan(self, b, m):
        return [p for p in b.plans(m, tiles={m.tile}) if p.skill is not None
                and p.skill.name == self.NAME][0]

    def test_numbers(self):
        for level, mp, pct, hits in ((1, 20, 140, 3), (19, 56, 212, 3), (20, 58, 216, 5)):
            skill = SKILLS[self.NAME].at_level(level)
            self.assertEqual((skill.mp_cost, skill.damage_percent, skill.hit_count),
                             (mp, pct, hits))
        self.assertNotIn(self.NAME, [s.name for s in self.setup(mastery=4)[1].usable_skills()])

    def test_damage_and_estimate_match(self):
        for level, wind in ((1, 0), (9, 1), (10, 0), (10, 1), (15, 0), (20, 1)):
            b, m, ogre = self.setup(level)
            ogre.windswept = wind
            matk = m.stats()["magical_damage"]
            pct = 136 + 4 * level
            boost = 130 if wind and level >= 10 else 100
            hits, shatter = (5 if level == 20 else 3), (25 if level >= 15 else 0)
            want = sum(matk * pct * boost // 10000 - max(0, 100 - shatter * i)
                       for i in range(1, hits + 1))
            plan = self.plan(b, m)
            b.execute(m, plan)
            dealt = 10 ** 6 - ogre.hp
            self.assertAlmostEqual(dealt, want, delta=hits, msg=level)
            self.assertEqual(plan.hits[0][1], dealt)
            self.assertEqual(ogre.shattered, shatter * hits)

    def test_windswept_at_the_end(self):
        b, m, ogre = self.setup(4)
        b.execute(m, self.plan(b, m))
        self.assertEqual(ogre.windswept, 0)
        b, m, ogre = self.setup(5)
        b.execute(m, self.plan(b, m))
        # its own hits don't set it off: it's on only after the last one
        self.assertEqual((ogre.windswept, ogre.skill_timer.left), (1, 3))
        b.execute(m, self.plan(b, m))
        self.assertEqual((ogre.windswept, ogre.skill_timer.left), (1, 4))
        b, m, ogre = self.setup(20)
        b.evades = lambda *a, **k: True
        b.execute(m, self.plan(b, m))
        self.assertEqual((ogre.windswept, ogre.shattered), (0, 0))      # nothing landed

    def test_staff_range_and_a_dead_target(self):
        b, m, ogre = self.setup(5, hp=10)
        b.execute(m, self.plan(b, m))
        self.assertFalse(ogre.alive)
        self.assertEqual(b.run().winner, "ally")


if __name__ == "__main__":
    unittest.main()
