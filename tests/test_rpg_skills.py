import unittest

from rpg.character import Character
from rpg.damage import hit_damage
from rpg.equipment import Weapon
from rpg.skills import SPELL, WEAPON_ART, Skill, get_skill


class SkillTest(unittest.TestCase):
    def test_categories(self):
        with self.assertRaises(ValueError):
            Skill("X", "ultimate", 0, "")
        with self.assertRaises(ValueError):
            Skill("X", WEAPON_ART, 0, "")              # needs a weapon type
        with self.assertRaises(ValueError):
            Skill("X", SPELL, 0, "", weapon_type="axe")
        with self.assertRaises(ValueError):
            Skill("X", SPELL, -1, "")

    def test_unknown(self):
        with self.assertRaises(KeyError):
            get_skill("Nope")


class HeavyStrikeTest(unittest.TestCase):
    def setUp(self):
        self.skill = get_skill("Heavy Strike")

    def test_definition(self):
        self.assertEqual(self.skill.category, WEAPON_ART)
        self.assertEqual(self.skill.weapon_type, "axe")
        self.assertEqual(self.skill.mp_cost, 10)
        self.assertTrue(self.skill.basic_attack)
        self.assertEqual(self.skill.heavy_hitter_multiplier, 2.0)

    def test_needs_an_axe(self):
        self.assertTrue(self.skill.can_use("axe", 10))
        self.assertFalse(self.skill.can_use("sword", 100))
        self.assertFalse(self.skill.can_use(None, 100))

    def test_needs_mp(self):
        self.assertFalse(self.skill.can_use("axe", 9))
        self.assertIn("MP", self.skill.unusable_reason("axe", 9))

    def test_double_heavy_hitter(self):
        axe = Weapon("Axe", "axe", attack=20)
        c = Character("A", attributes={"STR": 40, "AGI": 10})
        c.equip(axe)
        stats = c.stats()
        enemy = {"physical_defense": 0, "magical_defense": 0}
        hh = stats["heavy_hitter_damage"]
        self.assertGreater(hh, 0)
        basic = hit_damage(stats, enemy, "physical", axe)
        strike = hit_damage(stats, enemy, "physical", axe,
                            heavy_hitter_multiplier=self.skill.heavy_hitter_multiplier)
        self.assertEqual(strike - basic, hh)


if __name__ == "__main__":
    unittest.main()
