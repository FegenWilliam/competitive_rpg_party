"""Earth spells (designer's, from 2026-12-23)."""
import random
import unittest

from rpg.battle import Battle, Plan
from rpg.character import Character
from rpg.combat import Enemy
from rpg.equipment import Weapon
from rpg.skills import SKILLS, SPELL, Skill


class ConcussionTest(unittest.TestCase):
    def setup(self, movement=4, **enemy):
        c = Character("Mia", attributes={"INT": 50})
        c.equip(Weapon("Staff", "staff", attack=100, element="earth"))
        b = Battle([(c, (2, 3), None, None)],
                   [(Enemy("Ogre", {"hp": 10 ** 6, "movement": movement}, **enemy), (0, 3))],
                   random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        b.cycles = 1
        return b, b.units[0], b.units[1]

    def test_stuns_only_when_stagger_takes_all_movement(self):
        # (Movement, Stagger, Sluggish): Stunned?
        for movement, stagger, sluggish, stunned in (
                (4, 3, False, False), (4, 4, False, True), (4, 9, False, True),
                (3, 3, False, True), (4, 3, True, True), (4, 2, True, False),
                (1, 0, True, False), (4, 0, False, False), (0, 2, False, False)):
            b, _, ogre = self.setup(movement)
            ogre.movement.stagger(stagger)
            ogre.sluggish = sluggish
            self.assertEqual(b.concuss(ogre), stunned, (movement, stagger, sluggish))
            self.assertEqual(ogre.stunned, int(stunned))
            self.assertEqual(ogre.movement.staggered, stagger)      # not used up

    def test_usual_stun_rules(self):
        b, _, ogre = self.setup()
        ogre.movement.stagger(4)
        self.assertTrue(b.concuss(ogre))
        b.take_turn(ogre)                                    # the Stunned turn
        for cycle, stunned in ((2, False), (3, True)):       # not in the Cycle right after
            b.cycles = cycle
            ogre.movement.staggered = 4
            self.assertEqual(b.concuss(ogre), stunned)
        b, _, ogre = self.setup(stun_immune=True)
        ogre.movement.stagger(4)
        self.assertFalse(b.concuss(ogre))

    def test_later_staggers_set_it_off_until_cycle_end(self):
        b, _, ogre = self.setup(1)
        self.assertFalse(b.concuss(ogre))
        self.assertEqual(b.debuffs(ogre), ["concussion"])
        ogre.movement.stagger(1)
        self.assertEqual(ogre.stunned, 1)
        b, _, ogre = self.setup()
        b.concuss(ogre)
        ogre.movement.stagger(3)
        self.assertEqual(ogre.stunned, 0)
        b.cycle_end_debuffs()                                # over
        ogre.movement.stagger(1)
        self.assertEqual((ogre.stunned, ogre.concussed), (0, False))
        b, _, ogre = self.setup(1)
        b.concuss(ogre)
        b.purify(ogre)
        ogre.movement.stagger(1)
        self.assertEqual(ogre.stunned, 0)

    def test_a_crit_sets_it_off(self):
        b, m, ogre = self.setup(1)
        b.concuss(ogre)
        b.strike(m, ogre, None, "Basic Attack", amount=5, crit=True)
        self.assertEqual(ogre.stunned, 1)

    def test_from_a_skill_after_its_own_stagger(self):
        for evaded in (False, True):
            b, m, ogre = self.setup()
            b.evades = lambda *a, **k: evaded
            quake = Skill("Quake", SPELL, 0, "", element="earth", damage_type="magical",
                          damage_percent=100, landed_stagger=4, concussion=True)
            b.execute(m, Plan(quake, m.tile, [], ogre, hits=[(ogre, 1)]))
            self.assertEqual(ogre.stunned, 0 if evaded else 1)


class ShakeTest(unittest.TestCase):
    def setup(self, level=1, strategy="aggressive", movement=4, foes=((0, 3),), hp=10 ** 6):
        c = Character("Mia", attributes={"INT": 50}, strategy=strategy)
        c.equip(Weapon("Staff", "staff", attack=100, element="earth"))
        c.skill_uses["Shake"] = SKILLS["Shake"].uses_needed(level)
        b = Battle([(c, (2, 3), None, None), (Character("Bo"), (4, 5), None, None)],
                   [(Enemy("Ogre", {"hp": hp, "magical_defense": 0, "movement": movement}), t)
                    for t in foes], random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        b.cycles = 1
        b.units[0].mp = b.units[0].max_mp = 5000
        self.matk = b.units[0].stats()["magical_damage"]
        return b, b.units[0], b.units[2:]

    def cast(self, b, m, ogre):
        plan = [p for p in b.plans(m, tiles={m.tile}) if p.skill is not None
                and p.skill.name == "Shake" and p.target is ogre][0]
        before = ogre.hp
        b.execute(m, plan)
        self.assertEqual(before - ogre.hp, plan.hits[0][1])
        return before - ogre.hp

    def test_numbers(self):
        for level, mp, pct, stagger in ((1, 15, 110, 1), (5, 23, 126, 2), (20, 53, 186, 2)):
            skill = SKILLS["Shake"].at_level(level)
            self.assertEqual((skill.mp_cost, skill.damage_percent, skill.landed_stagger),
                             (mp, pct, stagger))

    def test_damage_boosts(self):
        # checked before the hit: its own Stagger doesn't count
        for level, lost, stunned, boost in ((14, 4, 0, 0), (15, 4, 0, 20), (15, 2, 0, 0),
                                            (19, 4, 1, 20), (20, 4, 1, 60), (20, 0, 1, 40)):
            b, m, (ogre,) = self.setup(level)
            ogre.movement.stagger(lost)
            ogre.stunned = stunned
            pct = 110 + 4 * (level - 1)
            self.assertEqual(self.cast(b, m, ogre), self.matk * pct // 100 * (100 + boost) // 100)

    def test_stagger_and_concussion(self):
        for level, movement, staggered, stunned in ((4, 1, 1, 0), (9, 2, 2, 0), (10, 2, 2, 1),
                                                    (10, 3, 2, 0)):
            b, m, (ogre,) = self.setup(level, movement=movement)
            self.cast(b, m, ogre)
            self.assertEqual((ogre.movement.staggered, ogre.stunned), (staggered, stunned))
        b, m, (ogre,) = self.setup(10)                       # two of them: 4
        self.cast(b, m, ogre)
        self.cast(b, m, ogre)
        self.assertEqual(ogre.stunned, 1)
        b, m, (ogre,) = self.setup(10)
        b.evades = lambda *a, **k: True
        b.execute(m, Plan(m.character.leveled_skill("Shake"), m.tile, [], ogre, hits=[(ogre, 1)]))
        self.assertEqual((ogre.movement.staggered, ogre.concussed), (0, False))

    def test_earth_affinity(self):
        b, m, (ogre,) = self.setup()
        m.character.perk_flag = lambda name: name == "earth_affinity"
        self.cast(b, m, ogre)
        self.assertTrue(ogre.earth_marked)

    def test_guardian_goes_for_the_stun(self):
        b, m, (one, two) = self.setup(10, "guardian", foes=((1, 3), (1, 4)))
        for near in (one, two):
            one.movement.staggered = two.movement.staggered = 0
            near.movement.stagger(2)
            self.assertIs(b.decide(m).target, near)


class RockBarrageTest(unittest.TestCase):
    def setup(self, level=1, strategy="aggressive", movement=4, foes=((0, 3),), lost=0,
              sluggish=False):
        c = Character("Mia", attributes={"INT": 50}, strategy=strategy,
                      arts_levels={"earth magic": 5})
        c.equip(Weapon("Staff", "staff", attack=100, element="earth"))
        c.skill_uses["Rock Barrage"] = SKILLS["Rock Barrage"].uses_needed(level)
        b = Battle([(c, (2, 3), None, None), (Character("Bo"), (4, 5), None, None)],
                   [(Enemy("Ogre", {"hp": 10 ** 6, "magical_defense": 0, "movement": movement}), t)
                    for t in foes], random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        b.cycles = 1
        b.units[0].mp = b.units[0].max_mp = 5000
        self.matk = b.units[0].stats()["magical_damage"]
        b.units[2].movement.staggered = lost
        b.units[2].sluggish = sluggish
        return b, b.units[0], b.units[2]

    def cast(self, b, m, ogre):
        plan = [p for p in b.plans(m, tiles={m.tile}) if p.skill is not None
                and p.skill.name == "Rock Barrage" and p.target is ogre][0]
        before = ogre.hp
        b.execute(m, plan)
        self.assertEqual(before - ogre.hp, plan.hits[0][1])
        return before - ogre.hp

    def test_numbers(self):
        for level, mp, pct in ((1, 30, 60), (20, 68, 117)):
            skill = SKILLS["Rock Barrage"].at_level(level)
            self.assertEqual((skill.mp_cost, skill.damage_min, skill.damage_max), (mp, pct, pct))

    def test_hits_per_movement_lost(self):
        for movement, lost, sluggish, hits in ((4, 0, False, 1), (4, 1, False, 2), (4, 4, False, 5),
                                               (4, 9, False, 5), (4, 0, True, 3), (4, 2, True, 4),
                                               (6, 6, False, 7), (0, 3, False, 1)):
            b, m, ogre = self.setup(1, movement=movement, lost=lost, sluggish=sluggish)
            self.assertEqual(self.cast(b, m, ogre), self.matk * 60 // 100 * hits)

    def test_gains(self):
        # the designer's example: 4 Movement, 0 left = 5 shots
        for level, stagger, stunned in ((4, 4, 0), (5, 6, 0), (10, 6, 1)):
            b, m, ogre = self.setup(level, lost=4)
            self.cast(b, m, ogre)
            self.assertEqual((ogre.movement.staggered, ogre.stunned), (stagger, stunned))
        b, m, ogre = self.setup(10)                          # X = 1: neither
        self.cast(b, m, ogre)
        self.assertEqual((ogre.movement.staggered, ogre.concussed), (0, False))
        for level, base, more in ((14, 99, 0), (15, 102, 20), (20, 117, 20)):
            b, m, ogre = self.setup(level, lost=4)
            boost = 130 if level == 20 else 100
            self.assertEqual(self.cast(b, m, ogre), sum(
                self.matk * (base + more * i) // 100 * boost // 100 for i in range(5)))

    def test_counts_its_last_turn_too(self):
        # (lost last turn, waiting for the next): the bigger one, not both
        for last, waiting, hits in ((2, 0, 3), (2, 1, 3), (1, 3, 4), (0, 0, 1)):
            b, m, ogre = self.setup(1, lost=last)
            b.decide = b.leftover = lambda unit: None        # it stays where it is
            b.take_turn(ogre)
            ogre.movement.staggered = waiting
            self.assertEqual(self.cast(b, m, ogre), self.matk * 60 // 100 * hits)
        b.take_turn(ogre)
        b.take_turn(ogre)                                    # a full turn: forgotten
        self.assertEqual(ogre.movement.last_lost, 0)
        b, m, ogre = self.setup(1, sluggish=True)
        b.take_turn(ogre)
        self.assertEqual(ogre.movement.last_lost, 2)

    def test_all_evaded_does_nothing(self):
        b, m, ogre = self.setup(10, lost=4)
        b.evades = lambda *a, **k: True
        b.execute(m, Plan(m.character.leveled_skill("Rock Barrage"), m.tile, [], ogre,
                          hits=[(ogre, 1)]))
        self.assertEqual((ogre.movement.staggered, ogre.concussed), (4, False))

    def test_strategies(self):
        for strategy, uses in (("aggressive", True), ("focus", True), ("guardian", True),
                               ("turtle", False)):
            b, m, ogre = self.setup(10, strategy, lost=4)
            plan = b.decide(m)
            self.assertEqual(plan is not None and plan.skill is not None
                             and plan.skill.name == "Rock Barrage", uses, strategy)


if __name__ == "__main__":
    unittest.main()
