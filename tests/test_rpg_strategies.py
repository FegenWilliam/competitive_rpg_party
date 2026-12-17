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


class LowHpTest(unittest.TestCase):
    def test_forty_percent(self):
        from rpg.strategies import is_low_hp
        self.assertTrue(is_low_hp(40, 100))
        self.assertFalse(is_low_hp(41, 100))

    def test_heal_the_lowest_current_low_hp(self):
        from rpg.strategies import low_hp_target
        # tank 300/1000 and mage 30/100 both Low HP: the lowest current wins
        units = [("tank", 300, 1000), ("mage", 30, 100), ("archer", 90, 100)]
        self.assertEqual(low_hp_target(units), "mage")
        self.assertIsNone(low_hp_target([("a", 90, 100)]))
        self.assertIsNone(low_hp_target([("dead", 0, 100)]))


class AggressiveMoveTest(unittest.TestCase):
    def test_mark_of_aggression_stays(self):
        from rpg.strategies import aggressive_moves_after
        self.assertFalse(aggressive_moves_after("aggression", False))
        self.assertTrue(aggressive_moves_after("aggression", True))
        self.assertTrue(aggressive_moves_after(None, False))


class KitingTest(unittest.TestCase):
    def test_skill_only_to_kill_or_save_movement(self):
        from rpg.strategies import kiting_uses_skill
        self.assertTrue(kiting_uses_skill(True, False))
        self.assertTrue(kiting_uses_skill(False, True))
        self.assertFalse(kiting_uses_skill(False, False))


class GuardianTest(unittest.TestCase):
    def test_cc_order(self):
        from rpg.skills import SPELL, Skill
        from rpg.strategies import guardian_skill_priority
        stun = Skill("Bash", SPELL, 10, "", stun=1)
        taunt = Skill("Taunt", SPELL, 10, "", aggro=True)
        order = sorted([taunt, get_skill("Push"), get_skill("Gust"), get_skill("Shake"), stun],
                       key=guardian_skill_priority)
        self.assertEqual([s.name for s in order], ["Bash", "Shake", "Push", "Taunt", "Gust"])


class TurtleTest(unittest.TestCase):
    def test_defensive_and_aggro_first(self):
        from rpg.skills import SPELL, Skill
        from rpg.strategies import turtle_skill_priority
        taunt = Skill("Taunt", SPELL, 10, "", aggro=True)
        self.assertLess(turtle_skill_priority(taunt), turtle_skill_priority(get_skill("Shake")))


class SupportMpTest(unittest.TestCase):
    def test_rules(self):
        from rpg.strategies import support_may_spend_mp
        heal, shake = get_skill("Mini-Heal"), get_skill("Shake")
        self.assertTrue(support_may_spend_mp(heal, 10, 100))
        self.assertFalse(support_may_spend_mp(shake, 100, 100))
        self.assertTrue(support_may_spend_mp(shake, 100, 100, would_kill=True))
        self.assertFalse(support_may_spend_mp(shake, 25, 100, would_kill=True))
        self.assertTrue(support_may_spend_mp(shake, 26, 100, would_kill=True))


class EnemySkillTimerTest(unittest.TestCase):
    def test_every_third_turn(self):
        from rpg.strategies import EnemySkillTimer
        t = EnemySkillTimer()
        self.assertEqual([t.next_turn_uses_skill() for _ in range(7)],
                         [False, False, True, False, False, True, False])


if __name__ == "__main__":
    unittest.main()
