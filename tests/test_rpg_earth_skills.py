"""Earth spells (designer's, from 2026-12-23)."""
import random
import unittest

from rpg.battle import Battle, Plan
from rpg.character import Character
from rpg.combat import Enemy
from rpg.equipment import Weapon
from rpg.skills import SPELL, Skill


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


if __name__ == "__main__":
    unittest.main()
