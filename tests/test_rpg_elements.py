import unittest

from rpg.combat import Movement
from rpg.damage import elven_bonus_damage
from rpg.elements import BASE_ELEMENTS, ELEMENTS, BurnTracker


class ElementsTest(unittest.TestCase):
    def test_lists(self):
        self.assertEqual(BASE_ELEMENTS, ("fire", "wind", "water", "earth"))
        self.assertIn("elven", ELEMENTS)


class BurnTest(unittest.TestCase):
    def test_designer_example(self):
        burn = BurnTracker()
        burn.fire_hit(1, 100)
        burn.fire_hit(2, 200)
        burn.fire_hit(3, 300)
        self.assertEqual([burn.start_turn(e) for e in (1, 2, 3)], [20, 40, 60])

    def test_one_tick(self):
        burn = BurnTracker()
        burn.fire_hit(1, 100)
        self.assertEqual(burn.start_turn(1), 20)
        self.assertEqual(burn.start_turn(1), 0)

    def test_pooled_from_two_attackers(self):
        burn = BurnTracker()
        burn.fire_hit(3, 150)
        burn.fire_hit(3, 150)
        self.assertEqual(burn.start_turn(3), 60)

    def test_rounds_down(self):
        burn = BurnTracker()
        burn.fire_hit(1, 9)
        self.assertEqual(burn.start_turn(1), 1)
        burn.fire_hit(1, 4)
        self.assertEqual(burn.start_turn(1), 0)


class EarthStaggerTest(unittest.TestCase):
    def test_bigger_stagger(self):
        m = Movement()
        m.stagger(3)
        self.assertEqual(m.start_turn(4), 1)

    def test_adds_to_crit_stagger(self):
        m = Movement()
        m.stagger()
        m.stagger(2)
        self.assertEqual(m.start_turn(4), 1)

    def test_not_below_zero(self):
        m = Movement()
        m.stagger(10)
        self.assertEqual(m.start_turn(4), 0)
        with self.assertRaises(ValueError):
            m.stagger(-1)


class ElvenTest(unittest.TestCase):
    def test_only_a_check(self):
        # Elven bonus comes from the item's own effect, not the element.
        self.assertEqual(elven_bonus_damage({"physical_damage": 50}, {"magical_defense": 0},
                                            None, "elven"), 0)


if __name__ == "__main__":
    unittest.main()
