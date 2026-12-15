import unittest

from rpg.character import Character
from rpg.equipment import Weapon
from rpg.weapon_mechanics import cleave_targets

FULL = [100, 100, 100, 100, 100, 100, 100, 100]


def pos(*positions):
    """1-based positions -> indices."""
    return [p - 1 for p in positions]


class CleaveTest(unittest.TestCase):
    def test_no_cleave(self):
        self.assertEqual(cleave_targets(FULL, 4, 0), [])

    def test_cleave_1_hits_lower_hp_neighbour(self):
        hp = list(FULL)
        hp[5] = 30                      # enemy 6 is weaker
        self.assertEqual(cleave_targets(hp, 4, 1), pos(6))
        hp[3] = 10                      # now enemy 4 is weaker
        self.assertEqual(cleave_targets(hp, 4, 1), pos(4))

    def test_cleave_2_hits_both(self):
        self.assertEqual(cleave_targets(FULL, 4, 2), pos(4, 6))

    def test_cleave_3(self):
        hp = list(FULL)
        hp[6] = 5                       # enemy 7 weaker than 3
        self.assertEqual(cleave_targets(hp, 4, 3), pos(4, 6, 7))

    def test_cleave_4_hits_3_and_7(self):
        self.assertEqual(cleave_targets(FULL, 4, 4), pos(3, 4, 6, 7))

    def test_edge_of_line(self):
        self.assertEqual(cleave_targets(FULL, 0, 2), pos(2))
        self.assertEqual(cleave_targets(FULL, 0, 4), pos(2, 3))

    def test_dead_and_empty_not_hit(self):
        hp = [100, 100, 100, 0, 100, None, 100, 100]
        self.assertEqual(cleave_targets(hp, 4, 2), [])
        self.assertEqual(cleave_targets(hp, 4, 4), pos(3, 7))

    def test_tie_picks_left(self):
        self.assertEqual(cleave_targets(FULL, 4, 1), pos(4))

    def test_short_line(self):
        self.assertEqual(cleave_targets([50, 50, 50], 1, 4), [0, 2])


class SwordTest(unittest.TestCase):
    def test_only_swords_cleave(self):
        Weapon("Broadsword", "sword", cleave=2)
        with self.assertRaises(ValueError):
            Weapon("Cleaving Axe", "axe", cleave=1)

    def test_cleave_saved(self):
        c = Character("A")
        c.equip(Weapon("Broadsword", "sword", {"STR": 20}, cleave=3))
        again = Character.from_dict(c.to_dict())
        self.assertEqual(again.equipment["weapon"].cleave, 3)


if __name__ == "__main__":
    unittest.main()
