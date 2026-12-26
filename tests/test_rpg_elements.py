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
        self.assertEqual(burn.start_turn(1), 1)     # at least 1, like any hit

    def test_mdef_reduces_it(self):
        burn = BurnTracker()
        burn.fire_hit(1, 300)
        self.assertEqual(burn.start_turn(1, magical_defense=25), 35)
        burn.fire_hit(1, 300)
        self.assertEqual(burn.start_turn(1, magical_defense=999), 3)   # 5% of 60

    def test_no_fire_no_burn(self):
        self.assertEqual(BurnTracker().start_turn(1, magical_defense=0), 0)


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


from rpg.character import Character
from rpg.combat import knockback, push_direction
from rpg.equipment import Subweapon, Weapon
from rpg.skills import get_skill, skill_damage

from rpg.battlefield import ENEMY_BACK_ROW, ENEMY_ROW, FRONT_ROW, PARTY_BACK_ROW, PARTY_ROW

# The designer's examples use the 3 old rows: top = enemy start row,
# middle = middle row, bottom = party start row.
TOP, MIDDLE, BOTTOM = ENEMY_ROW, FRONT_ROW, PARTY_ROW


def col(n):
    return n - 1


class KnockbackTest(unittest.TestCase):
    def test_example_1_pushed_up(self):
        self.assertEqual(knockback((BOTTOM, col(5)), (MIDDLE, col(5)), 1), (TOP, col(5)))

    def test_example_2_pushed_sideways(self):
        self.assertEqual(knockback((MIDDLE, col(6)), (MIDDLE, col(5)), 1), (MIDDLE, col(4)))

    def test_example_3_blocked(self):
        self.assertEqual(knockback((MIDDLE, col(6)), (MIDDLE, col(5)), 1, [(MIDDLE, col(4))]),
                         (MIDDLE, col(5)))

    def test_example_4_goes_through(self):
        self.assertEqual(knockback((MIDDLE, col(6)), (MIDDLE, col(5)), 1, [(MIDDLE, col(3))]),
                         (MIDDLE, col(4)))

    def test_stops_at_max_distance(self):
        self.assertEqual(knockback((MIDDLE, col(6)), (MIDDLE, col(5)), 3, [(MIDDLE, col(2))]),
                         (MIDDLE, col(3)))

    def test_wall(self):
        self.assertEqual(knockback((MIDDLE, col(2)), (MIDDLE, col(1)), 2), (MIDDLE, col(1)))
        self.assertEqual(knockback((BOTTOM, col(5)), (ENEMY_BACK_ROW, col(5)), 1),
                         (ENEMY_BACK_ROW, col(5)))

    def test_into_the_back_row(self):
        self.assertEqual(knockback((BOTTOM, col(5)), (TOP, col(5)), 1), (ENEMY_BACK_ROW, col(5)))

    def test_away_from_caster_at_range(self):
        self.assertEqual(push_direction((BOTTOM, col(5)), (TOP, col(5))), (-1, 0))

    def test_no_diagonal_push(self):
        # a diagonal target goes the longer way; a tie: straight up or down
        self.assertEqual(knockback((BOTTOM, col(4)), (MIDDLE, col(5)), 1), (TOP, col(5)))
        self.assertEqual(knockback((BOTTOM, col(4)), (MIDDLE, col(6)), 1), (MIDDLE, col(7)))
        with self.assertRaises(ValueError):
            push_direction((BOTTOM, col(4)), (TOP, col(5)))

    def test_enemy_pushes_party_back(self):
        self.assertEqual(knockback((MIDDLE, col(5)), (BOTTOM, col(5)), 3),
                         (PARTY_BACK_ROW, col(5)))


class PushTest(unittest.TestCase):
    def test_definition(self):
        push = get_skill("Push")
        self.assertEqual((push.category, push.element, push.mp_cost), ("spell", "water", 15))
        self.assertEqual(push.knockback, 1)
        self.assertEqual(push.arts_type, "water magic")

    def test_damage(self):
        staff = Weapon("Staff", "staff", attack=0, innate_spell="Gale", element="water")
        self.assertEqual(skill_damage(get_skill("Push"), {"magical_damage": 100},
                                      {"magical_defense": 10}, staff), 110)

    def test_water_staff_gives_push(self):
        c = Character("A")
        c.equip(Weapon("Tide Staff", "staff", attack=10, innate_spell="Gale", element="water"))
        self.assertIn("Push", c.skills())


class AttackElementTest(unittest.TestCase):
    def test_bolt_never_has_one(self):
        c = Character("A")
        c.equip(Weapon("Fire Staff", "staff", attack=10, innate_spell="Gale", element="fire"))
        self.assertIsNone(c.attack_element(get_skill("Bolt")))
        self.assertIsNone(c.attack_element())

    def test_spell_has_its_own(self):
        self.assertEqual(Character("A").attack_element(get_skill("Push")), "water")

    def test_fire_quiver_makes_bow_attacks_fire(self):
        c = Character("A")
        c.equip(Weapon("Bow", "bow", attack=10))
        c.equip(Subweapon("Fire Quiver", "quiver", element="fire"))
        self.assertEqual(c.attack_element(), "fire")

    def test_party_can_burn(self):
        burn = BurnTracker()
        burn.fire_hit("hero", 50)
        self.assertEqual(burn.start_turn("hero"), 10)
