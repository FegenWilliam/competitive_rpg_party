import random
import unittest

from rpg.battlefield import PARTY_ROW, FRONT_ROW
from rpg.character import Character
from rpg.combat import (BATTLES_PER_FLOOR, STRATEGIES, Enemy, Movement, crit_damage,
                        evades, first_side, floor_of, heal_between_floors, is_boss_battle,
                        is_crit, total_initiative)


class FixedRng(object):
    def __init__(self, value):
        self.value = value

    def random(self):
        return self.value


class InitiativeTest(unittest.TestCase):
    def test_combined_totals(self):
        party = [{"party_initiative": 3}, {"party_initiative": 1}, {"party_initiative": 0}]
        enemies = [{"party_initiative": 2}, {"party_initiative": 1}]
        self.assertEqual(total_initiative(party), 4)
        self.assertEqual(first_side(party, enemies), "party")
        self.assertEqual(first_side(enemies[:1], party), "enemy")

    def test_from_agi(self):
        fast = Character("Fast")
        fast.allocate("AGI", 40)        # 2 initiative
        goblins = [Enemy("Goblin", {"party_initiative": 1})] * 3
        self.assertEqual(first_side([fast.stats()], [g.stats for g in goblins]), "enemy")


class HitRollTest(unittest.TestCase):
    def test_evasion_is_a_straight_roll(self):
        self.assertTrue(evades(30, FixedRng(0.29)))
        self.assertFalse(evades(30, FixedRng(0.30)))
        self.assertFalse(evades(0, FixedRng(0.0)))

    def test_crit(self):
        self.assertTrue(is_crit(10, FixedRng(0.05)))
        self.assertFalse(is_crit(10, FixedRng(0.5)))
        self.assertEqual(crit_damage(100, 0), 100)      # base: no extra damage
        self.assertEqual(crit_damage(100, 24), 124)

    def test_roughly_right_with_a_real_rng(self):
        rng = random.Random(1)
        hits = sum(evades(25, rng) for _ in range(10000))
        self.assertTrue(2300 < hits < 2700)


class MovementTest(unittest.TestCase):
    def test_orthogonal_only(self):
        m = Movement()
        m.start_turn(4)
        pos = m.step((PARTY_ROW, 4), (FRONT_ROW, 4))
        with self.assertRaises(ValueError):
            m.step(pos, (PARTY_ROW, 5))                # diagonal
        with self.assertRaises(ValueError):
            m.step(pos, (FRONT_ROW, 6))                # two tiles
        with self.assertRaises(ValueError):
            m.step((PARTY_ROW, 0), (PARTY_ROW, -1))    # off the field

    def test_split_around_the_attack(self):
        m = Movement()
        m.start_turn(2)
        pos = m.step((PARTY_ROW, 4), (FRONT_ROW, 4))
        # ...attack here...
        pos = m.step(pos, (FRONT_ROW, 5))
        self.assertEqual((pos, m.left), ((FRONT_ROW, 5), 0))
        with self.assertRaises(ValueError):
            m.step(pos, (FRONT_ROW, 6))

    def test_stagger(self):
        m = Movement()
        m.stagger()
        self.assertEqual(m.start_turn(4), 3)
        self.assertEqual(m.start_turn(4), 4)           # only the next turn
        m.stagger()
        m.stagger()
        self.assertEqual(m.start_turn(1), 0)           # never negative


class FloorTest(unittest.TestCase):
    def test_five_battles_boss_last(self):
        self.assertEqual(BATTLES_PER_FLOOR, 5)
        self.assertEqual([is_boss_battle(n) for n in range(1, 11)],
                         [False] * 4 + [True] + [False] * 4 + [True])
        self.assertEqual([floor_of(n) for n in (1, 5, 6, 10, 11)], [1, 1, 2, 2, 3])

    def test_heal_between_floors(self):
        self.assertEqual(heal_between_floors(50, 400), 90)
        self.assertEqual(heal_between_floors(395, 400), 400)


class EnemyAndStrategyTest(unittest.TestCase):
    def test_enemy_stat_block(self):
        imp = Enemy("Lesser Demon", {"hp": 900, "magical_damage": 60},
                    reach=(1, 2), damage_type="magical", boss=True)
        self.assertEqual(imp.stats["physical_defense"], 5)   # base stats fill the rest
        self.assertEqual(Enemy.from_dict(imp.to_dict()).to_dict(), imp.to_dict())

    def test_strategy_saved(self):
        self.assertIn("aggressive", STRATEGIES)
        c = Character("Brute", strategy="aggressive")
        self.assertEqual(Character.from_dict(c.to_dict()).strategy, "aggressive")
