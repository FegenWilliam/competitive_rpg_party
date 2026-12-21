import unittest

from rpg import skills as skills_module
from rpg.battle import Battle
from rpg.battlefield import ENEMY_ROW, PARTY_ROW
from rpg.character import Character
from rpg.combat import Enemy
from rpg.equipment import Weapon
from rpg.skills import (MAX_SKILL_LEVEL, SKILL_LEVEL_USES, WEAPON_ART, Skill,
                        get_skill)


def strike(**kw):
    return Skill("Test Strike", WEAPON_ART, 10, "test", weapon_type="axe",
                 damage_type="physical", damage_percent=100, **kw)


class Dice(object):
    def random(self):
        return 0.99


class SkillLevelTest(unittest.TestCase):
    def test_level_one_is_the_skill_itself(self):
        s = strike(per_level={"damage_percent": 5})
        self.assertIs(s.at_level(1), s)
        self.assertIs(get_skill("Heavy Strike").at_level(20), get_skill("Heavy Strike"))

    def test_per_level_bonus_adds_up(self):
        s = strike(per_level={"damage_percent": 5, "mp_cost": -1})
        lv = s.at_level(5)
        self.assertEqual(lv.damage_percent, 120)
        self.assertEqual(lv.mp_cost, 6)
        self.assertEqual(lv.skill_level, 5)
        self.assertEqual(s.damage_percent, 100)      # the original is unchanged

    def test_threshold_bonuses(self):
        s = strike(per_level={"damage_percent": 2},
                   at_levels={10: {"damage_percent": 30, "stagger": 1},
                              20: {"stun": 1}})
        self.assertEqual(s.at_level(9).damage_percent, 116)
        self.assertEqual(s.at_level(9).stagger, 0)
        lv10 = s.at_level(10)
        self.assertEqual((lv10.damage_percent, lv10.stagger, lv10.stun), (148, 1, 0))
        self.assertEqual(s.at_level(20).stun, 1)

    def test_non_numbers_are_replaced(self):
        s = strike(at_levels={5: {"cleanse": True, "area": ((0, 1),)}})
        self.assertTrue(s.at_level(5).cleanse)
        self.assertEqual(s.at_level(5).area, ((0, 1),))

    def test_level_capped_and_mp_never_negative(self):
        s = strike(per_level={"mp_cost": -1})
        self.assertEqual(s.at_level(99).skill_level, MAX_SKILL_LEVEL)
        self.assertEqual(s.at_level(20).mp_cost, 0)

    def test_bad_bonus_rejected(self):
        with self.assertRaises(ValueError):
            strike(per_level={"no_such_thing": 1})
        with self.assertRaises(ValueError):
            strike(at_levels={21: {"stun": 1}})
        with self.assertRaises(ValueError):
            strike(at_levels={1: {"stun": 1}})

    def test_uses_to_level(self):
        s = strike()
        self.assertEqual(len(SKILL_LEVEL_USES), MAX_SKILL_LEVEL - 1)
        self.assertEqual(s.level_for_uses(0), 1)
        self.assertEqual(s.level_for_uses(SKILL_LEVEL_USES[0] - 1), 1)
        self.assertEqual(s.level_for_uses(SKILL_LEVEL_USES[0]), 2)
        self.assertEqual(s.level_for_uses(10 ** 9), MAX_SKILL_LEVEL)
        custom = strike(level_uses=[1] * (MAX_SKILL_LEVEL - 1))
        self.assertEqual(custom.level_for_uses(1), MAX_SKILL_LEVEL)


class CharacterSkillUsesTest(unittest.TestCase):
    def setUp(self):
        self.saved = dict(skills_module.SKILLS)
        skills_module.SKILLS["Heavy Strike"] = Skill(
            "Heavy Strike", WEAPON_ART, 10, "test", weapon_type="axe",
            damage_type="physical", damage_percent=100,
            heavy_hitter_multiplier=2.0, per_level={"damage_percent": 10})

    def tearDown(self):
        skills_module.SKILLS.clear()
        skills_module.SKILLS.update(self.saved)

    def test_uses_give_level_and_save(self):
        c = Character("Ann")
        self.assertEqual(c.skill_level("Heavy Strike"), 1)
        for _ in range(SKILL_LEVEL_USES[1]):
            c.record_skill_use("Heavy Strike")
        self.assertEqual(c.skill_level("Heavy Strike"), 3)
        self.assertEqual(c.leveled_skill("Heavy Strike").damage_percent, 120)
        back = Character.from_dict(c.to_dict())
        self.assertEqual(back.skill_uses, {"Heavy Strike": SKILL_LEVEL_USES[1]})

    def test_battle_counts_uses_and_uses_the_leveled_skill(self):
        c = Character("Ann", attributes={"STR": 0, "INT": 0, "DEX": 0, "VIT": 0,
                                         "AGI": 0, "LUK": 0}, strategy="aggressive")
        c.equip(Weapon("Axe", "axe", attack=10))
        c.skill_uses["Heavy Strike"] = SKILL_LEVEL_USES[0]
        foe = Enemy("Goblin", {"hp": 10 ** 6, "physical_damage": 0,
                               "physical_defense": 0, "magical_defense": 0})
        b = Battle([(c, (PARTY_ROW, 0), None, None)], [(foe, (ENEMY_ROW, 0))], Dice())
        unit = b.units[0] if b.units[0].character is c else b.units[1]
        unit.mp = 10 ** 6
        usable = unit.usable_skills()
        self.assertEqual([s.damage_percent for s in usable if s.name == "Heavy Strike"], [110])
        b.run()
        self.assertGreater(c.skill_uses["Heavy Strike"], SKILL_LEVEL_USES[0])


class SkillListTest(unittest.TestCase):
    def test_innate_stays_on_the_list_but_not_usable(self):
        c = Character("Ann")
        staff = Weapon("Swirling Staff", "staff", attack=10, element="wind",
                       innate_spell="Gale")
        c.equip(staff)
        self.assertIn("Gale", c.skills())
        c.equipment["weapon"] = None
        c.equip(Weapon("Axe", "axe", attack=10))
        self.assertNotIn("Gale", c.skills())
        self.assertIn("Gale", c.skill_list())
        back = Character.from_dict(c.to_dict())
        self.assertIn("Gale", back.skill_list())

    def test_bolt_never_levels(self):
        c = Character("Ann")
        c.equip(Weapon("Staff", "staff", attack=10, element="wind", innate_spell="Gale"))
        foe = Enemy("Goblin", {"hp": 10 ** 6, "physical_damage": 0,
                               "physical_defense": 0, "magical_defense": 0})
        b = Battle([(c, (PARTY_ROW, 0), None, None)], [(foe, (ENEMY_ROW, 0))], Dice())
        b.run()
        self.assertNotIn("Bolt", c.skill_uses)


if __name__ == "__main__":
    unittest.main()
