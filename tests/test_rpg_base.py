import unittest

from rpg.character import Character, exp_to_next
from rpg.constants import (EQUIPMENT_SLOTS, LEVEL_CAP, MAX_ENEMIES_PER_BATTLE,
                           STATS, WEAPON_TYPES)
from rpg.dungeon import Dungeon, DungeonRun


class BaseRulesTest(unittest.TestCase):
    def test_constants(self):
        self.assertEqual(LEVEL_CAP, 100)
        self.assertEqual(MAX_ENEMIES_PER_BATTLE, 8)
        self.assertEqual(len(STATS), 6)
        self.assertEqual(len(WEAPON_TYPES), 6)
        self.assertEqual(len(EQUIPMENT_SLOTS), 11)

    def test_new_character_has_every_slot_and_stat(self):
        c = Character("A")
        self.assertEqual(set(c.equipment), set(EQUIPMENT_SLOTS))
        self.assertEqual(set(c.stats), set(STATS))

    def test_level_cap(self):
        c = Character("A")
        c.gain_exp(10 ** 9)
        self.assertEqual(c.level, LEVEL_CAP)
        self.assertEqual(c.gain_exp(1000), 0)

    def test_no_level_up_until_run_finishes(self):
        party = [Character("A"), Character("B")]
        run = DungeonRun(party, Dungeon("Test", 1, []))
        run.add_exp(exp_to_next(1) * 5)
        self.assertTrue(all(c.level == 1 for c in party))
        gained = run.finish()
        self.assertTrue(all(c.level > 1 for c in party))
        self.assertGreater(gained["A"], 0)

    def test_battle_enemy_limit(self):
        run = DungeonRun([Character("A")], Dungeon("Test", 1, []))
        run.start_battle(["e"] * 8)
        with self.assertRaises(ValueError):
            run.start_battle(["e"] * 9)

    def test_character_roundtrip(self):
        c = Character("A")
        c.gain_exp(250)
        self.assertEqual(Character.from_dict(c.to_dict()).to_dict(), c.to_dict())


if __name__ == "__main__":
    unittest.main()
