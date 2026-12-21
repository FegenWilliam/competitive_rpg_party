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
        self.assertIs(get_skill("Taunt").at_level(20), get_skill("Taunt"))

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

    def test_every_levels(self):
        s = strike(every_levels={5: {"stagger": 1}})
        self.assertEqual([s.at_level(n).stagger for n in (4, 5, 9, 10, 20)], [0, 1, 1, 2, 4])


class HeavyStrikeTest(unittest.TestCase):
    def test_level_1(self):
        s = get_skill("Heavy Strike")
        self.assertEqual((s.mp_cost, s.damage_percent, s.heavy_hitter_multiplier,
                          s.stagger, s.stun), (10, 122, 1.4, 0, 0))

    def test_gains(self):
        s = get_skill("Heavy Strike")
        lv5 = s.at_level(5)
        self.assertEqual((lv5.damage_percent, lv5.stagger, lv5.stun), (138, 1, 0))
        self.assertAlmostEqual(lv5.heavy_hitter_multiplier, 1.6)
        lv19 = s.at_level(19)
        self.assertEqual((lv19.damage_percent, lv19.stagger, lv19.stun), (194, 3, 0))
        lv20 = s.at_level(20)
        self.assertEqual((lv20.damage_percent, lv20.stagger, lv20.stun), (198, 0, 1))
        self.assertEqual((lv5.mp_cost, lv20.mp_cost), (14, 29))      # +1 MP per level
        self.assertAlmostEqual(lv20.heavy_hitter_multiplier, 2.35)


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


class StunImmunityTest(unittest.TestCase):
    def battle(self, **enemy_kw):
        c = Character("Ann")
        foe = Enemy("Ogre", {"hp": 100}, **enemy_kw)
        b = Battle([(c, (PARTY_ROW, 0), None, None)], [(foe, (ENEMY_ROW, 7))], Dice())
        unit = [u for u in b.units if u.enemy is not None][0]
        return b, unit

    def test_one_cycle_immune_after_the_stunned_turn(self):
        b, ogre = self.battle()
        b.cycles = 1
        self.assertTrue(b.stun(ogre, 1))
        self.assertFalse(b.stun(ogre, 1))          # already stunned: no stacking
        b.take_turn(ogre)                          # the stunned turn (Cycle 1)
        self.assertEqual(ogre.stunned, 0)
        b.cycles = 2
        self.assertFalse(b.stun(ogre, 1))          # the Cycle after: immune
        b.cycles = 3
        self.assertTrue(b.stun(ogre, 1))

    def test_stun_immune_enemy(self):
        b, ogre = self.battle(boss=True, stun_immune=True)
        b.cycles = 1
        self.assertFalse(b.stun(ogre, 1))
        self.assertEqual(ogre.stunned, 0)
        back = Enemy.from_dict(ogre.enemy.to_dict())
        self.assertTrue(back.stun_immune)


class SpinningStrikeTest(unittest.TestCase):
    def test_numbers(self):
        s = get_skill("Spinning Strike")
        self.assertEqual((s.mp_cost, s.level, s.damage_percent), (18, 3, 240))
        self.assertAlmostEqual(s.heavy_hitter_multiplier, 1.1)
        lv20 = s.at_level(20)
        self.assertEqual((lv20.mp_cost, lv20.damage_percent), (56, 430))
        self.assertAlmostEqual(lv20.heavy_hitter_multiplier, 1.1)   # no Heavy Hitter growth

    def test_consecutive_spins(self):
        s = get_skill("Spinning Strike")
        self.assertEqual([s.at_level(9).chain_bonus(n) for n in (1, 2, 3)], [0, 0, 0])
        self.assertEqual([s.at_level(10).chain_bonus(n) for n in (1, 2, 3, 9)], [0, 60, 60, 60])
        self.assertEqual([s.at_level(20).chain_bonus(n) for n in (1, 2, 3, 9)], [0, 60, 160, 160])
        self.assertEqual(430 + s.at_level(20).chain_bonus(3), 590)

    def test_chain_in_battle(self):
        c = Character("Ann", attributes={"STR": 50, "INT": 0, "DEX": 0, "VIT": 50,
                                         "AGI": 0, "LUK": 0}, strategy="aggressive",
                      arts_levels={"axe": 3})
        c.equip(Weapon("Axe", "axe", attack=10))
        foe = Enemy("Ogre", {"hp": 10 ** 7, "physical_damage": 0})
        b = Battle([(c, (PARTY_ROW, 3), None, None)], [(foe, (PARTY_ROW - 1, 3))], Dice())
        ann = [u for u in b.units if u.character is c][0]
        ann.mp = 10 ** 6
        spins = []
        for _ in range(3):
            b.take_turn(ann)
            spins.append(ann.skill_chain)
        self.assertEqual([n for _, n in spins], [1, 2, 3])
        self.assertTrue(all(name == "Spinning Strike" for name, _ in spins))
        from rpg.battle import Plan
        b.execute(ann, Plan(None, ann.tile, [], target=[u for u in b.units if u.enemy][0]))
        self.assertEqual(ann.skill_chain, (None, 0))     # a Basic Attack breaks it


class ChainEstimateTest(unittest.TestCase):
    def test_usable_skills_show_the_next_spin(self):
        c = Character("Ann", arts_levels={"axe": 3})
        c.equip(Weapon("Axe", "axe", attack=10))
        c.skill_uses["Spinning Strike"] = 10 ** 6          # level 20
        foe = Enemy("Ogre", {"hp": 100})
        b = Battle([(c, (PARTY_ROW, 3), None, None)], [(foe, (ENEMY_ROW, 3))], Dice())
        ann = [u for u in b.units if u.character is c][0]
        ann.mp = 10 ** 6
        pct = lambda: [s.damage_percent for s in ann.usable_skills() if s.name == "Spinning Strike"][0]
        self.assertEqual(pct(), 430)
        ann.skill_chain = ("Spinning Strike", 1)
        self.assertEqual(pct(), 490)
        ann.skill_chain = ("Spinning Strike", 2)
        self.assertEqual(pct(), 590)
        ann.skill_chain = ("Heavy Strike", 5)
        self.assertEqual(pct(), 430)


class AggressiveChainTest(unittest.TestCase):
    """Heavy Strike swapped for a 500% axe art: beats Spinning Strike's
    first use at level 20 (430%), loses to its full spin (590%)."""

    def setUp(self):
        self.saved = dict(skills_module.SKILLS)
        skills_module.SKILLS["Heavy Strike"] = Skill(
            "Heavy Strike", WEAPON_ART, 10, "test", weapon_type="axe",
            damage_type="physical", damage_percent=500, heavy_hitter_multiplier=1.1)

    def tearDown(self):
        skills_module.SKILLS.clear()
        skills_module.SKILLS.update(self.saved)

    def setup(self, boss, hp=10 ** 7, mp=10 ** 6):
        c = Character("Ann", attributes={"STR": 30, "INT": 0, "DEX": 0, "VIT": 0,
                                         "AGI": 0, "LUK": 0}, strategy="aggressive",
                      arts_levels={"axe": 3})
        c.equip(Weapon("Axe", "axe", attack=10))
        c.skill_uses["Spinning Strike"] = 10 ** 6          # level 20
        foe = Enemy("Ogre", {"hp": hp, "physical_damage": 0}, boss=boss)
        b = Battle([(c, (PARTY_ROW, 3), None, None)], [(foe, (PARTY_ROW - 1, 3))], Dice())
        ann = [u for u in b.units if u.character is c][0]
        ann.mp = mp
        return b, ann

    def test_plans_ahead_on_a_boss_only(self):
        b, ann = self.setup(boss=True)
        self.assertEqual(b.decide(ann).skill.name, "Spinning Strike")
        b, ann = self.setup(boss=False)
        self.assertEqual(b.decide(ann).skill.name, "Heavy Strike")

    def test_not_without_mp_for_the_chain(self):
        cost = Character("x").skill_mp_cost(get_skill("Spinning Strike").at_level(20))
        b, ann = self.setup(boss=True, mp=cost * 2)    # 3 uses needed
        self.assertEqual(b.decide(ann).skill.name, "Heavy Strike")

    def test_keeps_the_chain(self):
        b, ann = self.setup(boss=False)
        ann.skill_chain = ("Spinning Strike", 1)       # next: 490%, Heavy is 500%
        self.assertEqual(b.decide(ann).skill.name, "Spinning Strike")

    def test_breaks_the_chain_only_for_a_kill(self):
        b, ann = self.setup(boss=False)
        ogre = [u for u in b.units if u.enemy is not None][0]
        ann.skill_chain = ("Spinning Strike", 1)
        spin = [s for s in ann.usable_skills() if s.name == "Spinning Strike"][0]
        heavy = [s for s in ann.usable_skills() if s.name == "Heavy Strike"][0]
        ogre.hp = (b.hit_amount(ann, ogre, spin) + b.hit_amount(ann, ogre, heavy)) // 2 + 1
        self.assertGreater(b.hit_amount(ann, ogre, heavy), ogre.hp - 1)
        self.assertEqual(b.decide(ann).skill.name, "Heavy Strike")
