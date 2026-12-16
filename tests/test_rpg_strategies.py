import unittest

from rpg.skills import get_skill
from rpg.strategies import Option, aggressive_choice, best_area_center, best_cleave_target


class AggressiveCleaveTest(unittest.TestCase):
    def test_most_enemies_cleaved(self):
        #        1     2    3    4    5    6    7    8
        hp = [None, None, 50, None, 80, 90, 70, None]
        # cleave 2 on col 6 (index 5) hits 5, 6, 7 - three enemies
        self.assertEqual(best_cleave_target(hp, range(8), 2), (5, 3))

    def test_only_reachable_targets(self):
        hp = [None, None, 50, None, 80, 90, 70, None]
        self.assertEqual(best_cleave_target(hp, [2, 4], 2), (4, 2))

    def test_tie_lowest_hp(self):
        hp = [40, 30, None, None, None, None, 20, 10]
        # cols 1/2 and 7/8 each give 2 hits; lowest-HP main target is col 8
        self.assertEqual(best_cleave_target(hp, range(8), 1), (7, 2))

    def test_no_enemy(self):
        self.assertIsNone(best_cleave_target([None] * 8, range(8), 2))


class AggressiveAreaTest(unittest.TestCase):
    def setUp(self):
        self.gale = get_skill("Gale")

    def test_center_hits_most(self):
        enemies = [(1, 0), (1, 4), (1, 5), (0, 5), (2, 6)]
        centers = [(r, c) for r in range(3) for c in range(8)]
        tile, hits = best_area_center(self.gale, centers, enemies)
        self.assertEqual(hits, 4)
        self.assertIn(tile, [(1, 5)])

    def test_limited_by_range(self):
        enemies = [(1, 0), (1, 4), (1, 5), (0, 5), (2, 6)]
        self.assertEqual(best_area_center(self.gale, [(1, 1)], enemies), ((1, 1), 1))

    def test_nothing_in_reach(self):
        self.assertIsNone(best_area_center(self.gale, [(4, 0)], [(0, 7)]))


class AggressiveChoiceTest(unittest.TestCase):
    def test_gust_on_three_beats_shake(self):
        gust = Option("Gust", [("a", 500, 60), ("b", 500, 60), ("c", 500, 60)])
        shake = Option("Shake", [("a", 500, 120)])
        self.assertIs(aggressive_choice([shake, gust]), gust)

    def test_shake_beats_gust_on_one(self):
        gust = Option("Gust", [("a", 500, 60)])
        shake = Option("Shake", [("a", 500, 120)])
        self.assertIs(aggressive_choice([gust, shake]), shake)

    def test_kill_first(self):
        finish = Option("Attack", [("weak", 30, 40)])
        big = Option("Shake", [("a", 500, 200), ("b", 500, 200)])
        self.assertIs(aggressive_choice([big, finish]), finish)

    def test_more_kills_win(self):
        one = Option("Attack", [("a", 30, 40)])
        two = Option("Gust", [("a", 30, 35), ("b", 20, 35)])
        self.assertIs(aggressive_choice([one, two]), two)

    def test_ties(self):
        left = Option("Attack", [("a", 100, 50)], column=1)
        right = Option("Attack", [("b", 100, 50)], column=6)
        low = Option("Attack", [("c", 90, 50)], column=0)
        self.assertIs(aggressive_choice([left, right]), right)
        self.assertIs(aggressive_choice([left, right, low]), low)

    def test_nothing_to_hit(self):
        self.assertIsNone(aggressive_choice([Option("Gust", [])]))


if __name__ == "__main__":
    unittest.main()
