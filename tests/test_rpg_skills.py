import unittest

from rpg.character import Character
from rpg.damage import hit_damage
from rpg.equipment import Weapon
from rpg import skills as skills_module
from rpg.skills import (SPELL, WEAPON_ART, Skill, get_skill, skill_damage, spells,
                        weapon_arts)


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
        self.assertEqual(self.skill.level, 1)
        self.assertEqual(self.skill.damage_type, "physical")
        self.assertEqual(self.skill.damage_percent, 100)
        self.assertFalse(self.skill.fills_extra_attack_bar)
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
        self.assertEqual(skill_damage(self.skill, stats, enemy, axe), strike)


class WeaponArtsTest(unittest.TestCase):
    def test_level_one_arts_by_equipping(self):
        c = Character("A")
        self.assertEqual(c.skills(), [])
        c.equip(Weapon("Axe", "axe", attack=20))
        self.assertEqual(c.skills(), ["Heavy Strike"])
        c.unequip("weapon")
        self.assertEqual(c.skills(), [])

    def test_by_level(self):
        self.assertEqual(weapon_arts("axe", 1), ["Heavy Strike"])
        self.assertEqual(weapon_arts("sword", 1), [])

    def test_axe_tome_gets_axe_arts(self):
        tome = Weapon("Tome of Axes", "tome", mimics="axe", attack=10,
                      damage_type="physical")
        c = Character("A")
        c.equip(tome)
        self.assertIn("Heavy Strike", c.skills())

    def test_level_starts_at_one(self):
        with self.assertRaises(ValueError):
            Skill("X", WEAPON_ART, 0, "", weapon_type="axe", level=0)


class SpellTest(unittest.TestCase):
    def test_bolt(self):
        bolt = get_skill("Bolt")
        self.assertEqual(bolt.category, SPELL)
        self.assertEqual(bolt.mp_cost, 0)
        self.assertTrue(bolt.fills_extra_attack_bar)

    def test_spells_need_a_staff(self):
        bolt = get_skill("Bolt")
        self.assertTrue(bolt.can_use("staff", 0))      # a staff-tome gives "staff" too
        self.assertFalse(bolt.can_use("sword", 100))
        self.assertFalse(bolt.can_use(None, 100))


class BoltDamageTest(unittest.TestCase):
    def test_staff_atk_plus_110_percent_matk(self):
        staff = Weapon("Staff", "staff", attack=60, innate_skill="Gale", element="wind")
        attacker = {"magical_damage": 50, "physical_damage": 0}
        enemy = {"physical_defense": 0, "magical_defense": 10}
        # 60 + 55 - 10
        self.assertEqual(skill_damage(get_skill("Bolt"), attacker, enemy, staff), 105)

    def test_rounds_down(self):
        staff = Weapon("Staff", "staff", attack=0, innate_skill="Gale")
        attacker = {"magical_damage": 15}
        enemy = {"magical_defense": 0}
        self.assertEqual(skill_damage(get_skill("Bolt"), attacker, enemy, staff), 16)

    def test_no_damage_skill(self):
        with self.assertRaises(ValueError):
            skill_damage(Skill("Buff", SPELL, 5, ""), {}, {})


class ElementSpellsTest(unittest.TestCase):
    def setUp(self):
        self.added = Skill("Breeze", SPELL, 5, "", element="wind",
                           damage_type="magical", damage_percent=100)
        skills_module.SKILLS["Breeze"] = self.added

    def tearDown(self):
        del skills_module.SKILLS["Breeze"]

    def test_by_staff_element(self):
        self.assertEqual(spells("wind"), ["Breeze"])
        self.assertEqual(spells("fire"), [])
        self.assertNotIn("Bolt", spells(None))

    def test_staff_gives_its_element_spells(self):
        c = Character("A")
        c.equip(Weapon("Wind Staff", "staff", attack=10, innate_skill="Gale", element="wind"))
        self.assertEqual(c.skills(), ["Breeze", "Gale"])
        c.equip(Weapon("Plain Staff", "staff", attack=10, innate_skill="Gale"))
        self.assertEqual(c.skills(), ["Gale"])

    def test_arts_have_no_element(self):
        with self.assertRaises(ValueError):
            Skill("X", WEAPON_ART, 0, "", weapon_type="axe", element="wind")


class ArtsLevelTest(unittest.TestCase):
    def setUp(self):
        self.extra = {
            "Cleaver": Skill("Cleaver", WEAPON_ART, 20, "", weapon_type="axe", level=2,
                             damage_type="physical", damage_percent=150),
            "Breeze": Skill("Breeze", SPELL, 5, "", element="wind"),
            "Gust": Skill("Gust", SPELL, 15, "", element="wind", level=2),
        }
        skills_module.SKILLS.update(self.extra)

    def tearDown(self):
        for name in self.extra:
            del skills_module.SKILLS[name]

    def test_every_type_starts_at_one(self):
        c = Character("A")
        self.assertEqual(c.arts_level("axe"), 1)
        self.assertEqual(c.arts_level("fire magic"), 1)

    def test_arts_type(self):
        self.assertEqual(get_skill("Heavy Strike").arts_type, "axe")
        self.assertEqual(get_skill("Breeze").arts_type, "wind magic")
        self.assertIsNone(get_skill("Bolt").arts_type)

    def test_level_unlocks_more_arts(self):
        c = Character("A")
        c.equip(Weapon("Axe", "axe", attack=20))
        self.assertEqual(c.skills(), ["Heavy Strike"])
        c.arts_levels["axe"] = 2
        self.assertEqual(c.skills(), ["Cleaver", "Heavy Strike"])

    def test_wind_and_fire_magic_are_separate(self):
        c = Character("A", arts_levels={"fire magic": 5})
        c.equip(Weapon("Wind Staff", "staff", attack=10, innate_skill="Gale", element="wind"))
        self.assertEqual(c.skills(), ["Breeze", "Gale"])
        c.arts_levels["wind magic"] = 2
        self.assertEqual(c.skills(), ["Breeze", "Gust", "Gale"])

    def test_spell_needs_its_element(self):
        breeze = get_skill("Breeze")
        self.assertTrue(breeze.can_use("staff", 10, "wind"))
        self.assertFalse(breeze.can_use("staff", 10, "fire"))
        self.assertIn("wind staff", breeze.unusable_reason("staff", 10, "fire"))
        self.assertTrue(get_skill("Bolt").can_use("staff", 0, "fire"))

    def test_saved(self):
        c = Character("A", arts_levels={"axe": 3, "wind magic": 2})
        loaded = Character.from_dict(c.to_dict())
        self.assertEqual(loaded.arts_level("axe"), 3)
        self.assertEqual(loaded.arts_level("wind magic"), 2)
        self.assertEqual(loaded.arts_level("sword"), 1)


if __name__ == "__main__":
    unittest.main()
