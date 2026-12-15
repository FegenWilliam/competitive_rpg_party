import unittest

from rpg.attributes import derive_stats
from rpg.battlefield import (ENEMY_FACING, ENEMY_ROW, FRONT_ROW, PARTY_ROW,
                             attack_tiles)
from rpg.character import Character
from rpg.equipment import Weapon
from rpg.weapon_mechanics import BarrageTracker, cleave_targets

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


class BarrageTest(unittest.TestCase):
    def test_same_target_twice_hits_twice(self):
        b = BarrageTracker()
        self.assertEqual(b.attack(5), 1)
        self.assertEqual(b.attack(5), 2)

    def test_capped_at_2(self):
        b = BarrageTracker()
        self.assertEqual([b.attack(5) for _ in range(4)], [1, 2, 2, 2])

    def test_higher_cap(self):
        b = BarrageTracker()
        self.assertEqual([b.attack(5, cap=3) for _ in range(4)], [1, 2, 3, 3])

    def test_switching_target_restarts(self):
        b = BarrageTracker()
        self.assertEqual([b.attack(t) for t in (5, 5, 4, 4, 5)], [1, 2, 1, 2, 1])

    def test_bows_get_base_cap(self):
        self.assertEqual(Weapon("Longbow", "bow").barrage_cap, 2)
        self.assertIsNone(Weapon("Sword", "sword").barrage_cap)
        with self.assertRaises(ValueError):
            Weapon("Sword", "sword", barrage_cap=3)


class RangeTest(unittest.TestCase):
    def test_melee_hits_only_directly_in_front(self):
        self.assertEqual(attack_tiles("sword", (FRONT_ROW, 4)), [(ENEMY_ROW, 4)])
        self.assertEqual(attack_tiles("axe", (FRONT_ROW, 0)), [(ENEMY_ROW, 0)])
        self.assertEqual(attack_tiles(None, (FRONT_ROW, 2)), [(ENEMY_ROW, 2)])   # unarmed

    def test_spear_hits_diagonally(self):
        self.assertEqual(attack_tiles("spear", (FRONT_ROW, 4)),
                         [(ENEMY_ROW, 3), (ENEMY_ROW, 4), (ENEMY_ROW, 5)])
        self.assertEqual(attack_tiles("spear", (FRONT_ROW, 0)), [(ENEMY_ROW, 0), (ENEMY_ROW, 1)])

    def test_from_start_row_only_reaches_front_row(self):
        # Nothing is there unless an enemy moved up to the party.
        self.assertEqual(attack_tiles("sword", (PARTY_ROW, 4)), [(FRONT_ROW, 4)])

    def test_enemy_that_moved_up_can_be_hit_without_moving(self):
        enemy = (FRONT_ROW, 5)
        self.assertNotIn(enemy, attack_tiles("sword", (PARTY_ROW, 4)))
        self.assertIn(enemy, attack_tiles("spear", (PARTY_ROW, 4)))

    def test_enemies_attack_downward(self):
        self.assertEqual(attack_tiles("sword", (FRONT_ROW, 3), ENEMY_FACING), [(PARTY_ROW, 3)])

    def test_bow_hits_3_to_7_from_start_without_moving(self):
        enemies = [t for t in attack_tiles("bow", (PARTY_ROW, 4)) if t[0] == ENEMY_ROW]
        self.assertEqual(enemies, [(ENEMY_ROW, c) for c in pos(3, 4, 5, 6, 7)])

    def test_bow_also_hits_enemies_that_moved_up(self):
        self.assertIn((FRONT_ROW, 2), attack_tiles("bow", (PARTY_ROW, 4)))

    def test_undesigned_ranges(self):
        with self.assertRaises(NotImplementedError):
            attack_tiles("staff", (PARTY_ROW, 4))

    def test_base_movement(self):
        self.assertEqual(derive_stats({})["movement"], 4)


if __name__ == "__main__":
    unittest.main()
