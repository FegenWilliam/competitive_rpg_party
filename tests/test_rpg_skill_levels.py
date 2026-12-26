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
    def test_use_thresholds(self):
        normal, divine = skills_module.SKILLS["Revival"], skills_module.SKILLS["Varusa's Divine Arts"]
        self.assertEqual([normal.uses_needed(n) for n in (1, 2, 5, 10, 20)], [0, 10, 50, 168, 884])
        self.assertEqual([divine.uses_needed(n) for n in (1, 2, 5, 10, 20)], [0, 2, 10, 34, 177])
        self.assertEqual((divine.level_for_uses(1), divine.level_for_uses(177)), (1, 20))

    def test_level_one_is_the_skill_itself(self):
        s = strike(per_level={"damage_percent": 5})
        self.assertIs(s.at_level(1), s)
        plain = strike()
        self.assertIs(plain.at_level(20), plain)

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


class SunderTest(unittest.TestCase):
    def test_numbers(self):
        s = get_skill("Sunder")
        self.assertEqual((s.mp_cost, s.level, s.damage_percent, s.armor_break,
                          s.defense_ignore_percent, s.crit_rate_bonus), (25, 5, 200, 20, 0, 0))
        got = lambda n: (s.at_level(n).defense_ignore_percent, s.at_level(n).crit_rate_bonus)
        self.assertEqual([got(n) for n in (4, 5, 10, 14, 15, 20)],
                         [(0, 0), (10, 0), (10, 20), (10, 20), (25, 20), (50, 20)])
        lv20 = s.at_level(20)
        self.assertEqual((lv20.mp_cost, lv20.damage_percent, lv20.armor_break), (63, 485, 77))

    def setup(self, pdef, level=1, evade=False):
        c = Character("Ann", attributes={"STR": 30, "INT": 0, "DEX": 0, "VIT": 0,
                                         "AGI": 0, "LUK": 0}, strategy="aggressive",
                      arts_levels={"axe": 5})
        c.equip(Weapon("Axe", "axe", attack=10))
        if level > 1:
            c.skill_uses["Sunder"] = get_skill("Sunder").uses_needed(level)
        foe = Enemy("Ogre", {"hp": 10 ** 6, "physical_defense": pdef,
                             "evasion": 100 if evade else 0, "evasion_cap": 100})
        b = Battle([(c, (PARTY_ROW, 3), None, None)], [(foe, (PARTY_ROW - 1, 3))],
                   type("D", (), {"random": lambda self: 0.0 if evade else 0.99})())
        ann = [u for u in b.units if u.character is c][0]
        ogre = [u for u in b.units if u.enemy is not None][0]
        ann.mp = 10 ** 6
        sunder = [s for s in ann.usable_skills() if s.name == "Sunder"][0]
        return b, ann, ogre, sunder

    def test_armor_break_lands_before_the_hit(self):
        b, ann, ogre, sunder = self.setup(pdef=20)
        estimate = b.hit_amount(ann, ogre, sunder)
        b0, ann0, ogre0, _ = self.setup(pdef=0)
        self.assertEqual(estimate, b0.hit_amount(ann0, ogre0, sunder))  # 20 PDEF - 20 AB = 0
        dealt = b.strike(ann, ogre, sunder, "Sunder")
        self.assertEqual(dealt, estimate)
        self.assertEqual(ogre.armor_broken, 20)

    def test_no_armor_break_when_evaded(self):
        b, ann, ogre, sunder = self.setup(pdef=20, evade=True)
        b.strike(ann, ogre, sunder, "Sunder")
        self.assertEqual(ogre.armor_broken, 0)

    def test_ignores_pdef_after_armor_break(self):
        import copy
        b, ann, ogre, sunder = self.setup(pdef=200, level=20)
        self.assertEqual((sunder.armor_break, sunder.defense_ignore_percent), (77, 50))
        plain = copy.copy(sunder)
        plain.armor_break = plain.defense_ignore_percent = 0
        left = 200 - 77
        b2, ann2, ogre2, _ = self.setup(pdef=left - left * 50 // 100)    # 62 PDEF
        self.assertEqual(b.hit_amount(ann, ogre, sunder), b2.hit_amount(ann2, ogre2, plain))

    def test_crit_bonus(self):
        b, ann, ogre, sunder = self.setup(pdef=0, level=10)
        b.rng = type("D", (), {"random": lambda self: 0.15})()   # 15 < 20% CRIT
        self.assertIsNotNone(b.roll_crit(ann, ogre, sunder))
        self.assertIsNone(b.roll_crit(ann, ogre, None))


class CritEstimateTest(unittest.TestCase):
    def setup(self, crit_rate, crit_damage):
        c = Character("Ann", strategy="aggressive", arts_levels={"axe": 5})
        c.equip(Weapon("Axe", "axe", attack=50))
        foe = Enemy("Ogre", {"hp": 10 ** 6})
        b = Battle([(c, (PARTY_ROW, 3), None, None)], [(foe, (PARTY_ROW - 1, 3))], Dice())
        ann = [u for u in b.units if u.character is c][0]
        ogre = [u for u in b.units if u.enemy is not None][0]
        base = ann.stats()
        ann.stat_mods["crit_rate"] = crit_rate - base.get("crit_rate", 0)
        ann.stat_mods["crit_damage"] = crit_damage - base.get("crit_damage", 0)
        return b, ann, ogre

    def test_average_with_crits(self):
        b, ann, ogre = self.setup(30, 50)
        base = b.hit_amount(ann, ogre, None)
        crit = b.hit_amount(ann, ogre, None, crit_pct=50)
        self.assertGreater(crit, base)
        self.assertAlmostEqual(b.crit_ratio(ann, ogre, None) * base,
                               base + (crit - base) * 0.3)

    def test_no_crit_damage_no_change(self):
        b, ann, ogre = self.setup(30, 0)
        self.assertEqual(b.crit_ratio(ann, ogre, None), 1.0)
        b, ann, ogre = self.setup(0, 50)
        self.assertEqual(b.crit_ratio(ann, ogre, None), 1.0)

    def test_skill_crit_bonus_counts(self):
        b, ann, ogre = self.setup(0, 50)
        ann.character.skill_uses["Sunder"] = get_skill("Sunder").uses_needed(10)
        ann.mp = 10 ** 6
        sunder = [s for s in ann.usable_skills() if s.name == "Sunder"][0]
        self.assertGreater(b.crit_ratio(ann, ogre, sunder), 1.0)      # its +20% CRIT

    def test_kills_ignore_crits(self):
        b, ann, ogre = self.setup(100, 100)
        ogre.hp = b.hit_amount(ann, ogre, None) + 1     # only a crit would kill
        plans = [p for p in b.plans(ann) if p.skill is None]
        self.assertTrue(plans)
        self.assertFalse(any(p.kills for p in plans))


class SlamTest(unittest.TestCase):
    def test_numbers(self):
        s = get_skill("Slam")
        self.assertEqual((s.mp_cost, s.level, s.damage_percent, s.front_bonus_percent),
                         (30, 10, 300, 0))
        lv20 = s.at_level(20)
        self.assertEqual((lv20.mp_cost, lv20.damage_percent), (68, 490))
        self.assertEqual(s.at_level(10).front_bonus_percent, 100)
        self.assertEqual(len(s.at_level(19).area), 3)
        self.assertEqual(len(lv20.area), 9)

    def test_area_from_the_user(self):
        from rpg.skills import area_tiles
        s = get_skill("Slam")
        self.assertEqual(area_tiles(s, (4, 3), (3, 3)), [(3, 3), (2, 3), (1, 3)])
        block = set(area_tiles(s.at_level(20), (4, 3), (3, 3)))
        self.assertEqual(block, set((r, c) for r in (1, 2, 3) for c in (2, 3, 4)))

    def battle(self, level, foes):
        c = Character("Ann", attributes={"STR": 30, "INT": 0, "DEX": 0, "VIT": 0,
                                         "AGI": 0, "LUK": 0}, strategy="aggressive",
                      arts_levels={"axe": 10})
        c.equip(Weapon("Axe", "axe", attack=10))
        c.skill_uses["Slam"] = get_skill("Slam").uses_needed(level)
        enemies = [(Enemy("G%d" % i, {"hp": 10 ** 6}), tile) for i, tile in enumerate(foes)]
        b = Battle([(c, (4, 3), None, None)], enemies, Dice())
        ann = [u for u in b.units if u.character is c][0]
        ann.mp = 10 ** 6
        b.reachable = lambda unit, **kw: {unit.tile: []}       # stand still
        return b, ann

    def slam_plan(self, b, ann, target_tile):
        return [p for p in b.plans(ann) if p.skill is not None and p.skill.name == "Slam"
                and p.target.tile == target_tile][0]

    def test_front_bonus(self):
        b, ann = self.battle(10, [(3, 3), (2, 3)])
        plan = self.slam_plan(b, ann, (3, 3))
        dmg = dict((u.tile, d) for u, d in plan.hits)
        self.assertGreater(dmg[(3, 3)], dmg[(2, 3)])
        b9, ann9 = self.battle(9, [(3, 3), (2, 3)])
        dmg9 = dict((u.tile, d) for u, d in self.slam_plan(b9, ann9, (3, 3)).hits)
        self.assertEqual(dmg9[(3, 3)], dmg9[(2, 3)])

    def test_level_20_block(self):
        foes = [(3, 3), (2, 2), (1, 4), (3, 5)]
        b, ann = self.battle(19, foes)
        self.assertEqual(len(self.slam_plan(b, ann, (3, 3)).hits), 1)
        b, ann = self.battle(20, foes)
        hit = set(u.tile for u, _ in self.slam_plan(b, ann, (3, 3)).hits)
        self.assertEqual(hit, {(3, 3), (2, 2), (1, 4)})


class MeteorStrikeTest(unittest.TestCase):
    def test_numbers(self):
        s = get_skill("Meteor Strike")
        self.assertEqual((s.mp_cost, s.level, s.damage_percent, s.undodgeable), (40, 15, 1200, True))
        lv = lambda n: s.at_level(n)
        self.assertEqual([lv(n).crit_rate_multiplier for n in (4, 5, 20)], [1, 2, 2])
        self.assertEqual([lv(n).crit_unarmored for n in (9, 10)], [False, True])
        self.assertEqual([lv(n).crit_stun for n in (14, 15)], [0, 1])
        self.assertEqual([lv(n).fire_damage for n in (19, 20)], [False, True])
        self.assertEqual((lv(20).mp_cost, lv(20).damage_percent), (97, 1960))

    def setup(self, level, crit_rate, rng=0.99, evade=False, strategy="aggressive"):
        c = Character("Ann", attributes={"STR": 30, "INT": 0, "DEX": 0, "VIT": 0,
                                         "AGI": 0, "LUK": 0}, strategy=strategy,
                      arts_levels={"axe": 15})
        c.equip(Weapon("Axe", "axe", attack=10))
        c.skill_uses["Meteor Strike"] = get_skill("Meteor Strike").uses_needed(level)
        foe = Enemy("Ogre", {"hp": 10 ** 7, "physical_defense": 50,
                             "evasion": 100 if evade else 0, "evasion_cap": 100})
        b = Battle([(c, (PARTY_ROW, 3), None, None)], [(foe, (PARTY_ROW - 1, 3))],
                   type("D", (), {"random": lambda self: rng})())
        ann = [u for u in b.units if u.character is c][0]
        ogre = [u for u in b.units if u.enemy is not None][0]
        ann.mp = 10 ** 6
        base = ann.stats()
        ann.stat_mods["crit_rate"] = crit_rate - base.get("crit_rate", 0)
        ann.stat_mods["crit_damage"] = 50 - base.get("crit_damage", 0)
        meteor = [s for s in ann.usable_skills() if s.name == "Meteor Strike"][0]
        return b, ann, ogre, meteor

    def test_cannot_be_evaded(self):
        b, ann, ogre, meteor = self.setup(1, 0, rng=0.0, evade=True)
        self.assertGreater(b.strike(ann, ogre, meteor, "Meteor Strike"), 0)

    def test_double_crit_chance(self):
        b, ann, ogre, meteor = self.setup(5, 30)
        self.assertEqual(b.crit_rate(ann, ogre, meteor), 60)
        b, ann, ogre, meteor = self.setup(4, 30)
        self.assertEqual(b.crit_rate(ann, ogre, meteor), 30)

    def test_crit_unarmored_after_the_hit_and_stun(self):
        b, ann, ogre, meteor = self.setup(15, 100, rng=0.0)
        b.cycles = 1
        no_break = b.hit_amount(ann, ogre, meteor, crit_pct=50)
        dealt = b.strike(ann, ogre, meteor, "Meteor Strike")
        self.assertEqual(dealt, no_break)               # Unarmored didn't help this hit
        self.assertTrue(ogre.unarmored)
        self.assertEqual(ogre.stats()["physical_defense"], 0)
        self.assertEqual(ogre.stunned, 1)
        self.assertIn("unarmored", b.debuffs(ogre))

    def test_no_crit_no_effects(self):
        b, ann, ogre, meteor = self.setup(15, 0)
        b.strike(ann, ogre, meteor, "Meteor Strike")
        self.assertFalse(ogre.unarmored)
        self.assertEqual(ogre.stunned, 0)

    def test_true_meteor_burns(self):
        b, ann, ogre, meteor = self.setup(20, 0)
        b.strike(ann, ogre, meteor, "Meteor Strike")
        self.assertGreater(b.burn.pooled.get(ogre.uid, 0), 0)
        b, ann, ogre, meteor = self.setup(19, 0)
        b.strike(ann, ogre, meteor, "Meteor Strike")
        self.assertEqual(b.burn.pooled.get(ogre.uid, 0), 0)

    def test_guardian_counts_it_as_a_stun_at_100_crit(self):
        picks = {}
        for crit in (50, 49):                               # 50 x 2 = 100%
            b, ann, ogre, meteor = self.setup(15, crit, strategy="guardian")
            bob = Character("Bob", strategy="aggressive")
            from rpg.battle import Unit, ALLY
            friend = Unit("Bob", ALLY, (PARTY_ROW, 0), character=bob)
            friend.battle = b
            b.units.append(friend)
            b.reachable = lambda unit, **kw: {unit.tile: []}
            plan = b.decide(ann)
            picks[crit] = plan.skill.name if plan.skill is not None else None
        self.assertEqual(picks[50], "Meteor Strike")
        self.assertNotEqual(picks[49], "Meteor Strike")


class VarusaTest(unittest.TestCase):
    NAME = "Varusa's Divine Arts"

    def test_numbers(self):
        s = get_skill(self.NAME)
        self.assertEqual((s.mp_cost, s.level, s.combo_hits, s.final_percent, s.divine),
                         (80, 20, (250, 500, 750, 1000), 1000, True))
        lv = s.at_level
        self.assertEqual((lv(20).mp_cost, lv(20).final_percent, lv(20).combo_hits),
                         (175, 1950, (250, 500, 750, 1000)))
        self.assertEqual([lv(n).final_undodgeable for n in (4, 5)], [False, True])
        self.assertEqual([lv(n).final_unarmored for n in (9, 10)], [False, True])
        self.assertEqual([lv(n).final_defense_ignore for n in (14, 15)], [0, 50])
        self.assertEqual([lv(n).divine_form for n in (19, 20)], [False, True])

    def test_cone(self):
        from rpg.skills import area_tiles
        s = get_skill(self.NAME)
        tiles = set(area_tiles(s, (4, 3), (3, 3)))
        want = {(3, 3), (2, 2), (2, 3), (2, 4), (1, 1), (1, 2), (1, 3), (1, 4), (1, 5),
                (0, 0), (0, 1), (0, 2), (0, 3), (0, 4), (0, 5), (0, 6)}
        self.assertEqual(tiles, want)

    def setup(self, level, foes, hp=10 ** 7, floor=1):
        c = Character("Ann", attributes={"STR": 30, "INT": 0, "DEX": 0, "VIT": 0,
                                         "AGI": 0, "LUK": 0}, strategy="aggressive",
                      arts_levels={"axe": 20})
        c.equip(Weapon("Axe", "axe", attack=10))
        c.skill_uses[self.NAME] = get_skill(self.NAME).uses_needed(level)
        enemies = [(Enemy("G%d" % i, {"hp": hp}), t) for i, t in enumerate(foes)]
        b = Battle([(c, (4, 3), None, None)], enemies, Dice(), floor=floor)
        ann = [u for u in b.units if u.character is c][0]
        ann.mp = 10 ** 6
        b.reachable = lambda unit, **kw: {unit.tile: []}
        return b, ann, c

    def plan(self, b, ann):
        b.divine_ok = lambda unit, plan: True        # mechanics only (see VarusaUseTest)
        return [p for p in b.plans(ann) if p.skill is not None and p.skill.name == self.NAME]

    def test_melee_only_and_hits(self):
        b, ann, c = self.setup(1, [(3, 3), (1, 3)])
        plans = self.plan(b, ann)
        self.assertEqual(len(plans), 1)                  # only the adjacent enemy
        hits = dict((u.tile, d) for u, d in plans[0].hits)
        self.assertGreater(hits[(3, 3)], hits[(1, 3)])   # 4 hits + the slam vs the slam
        far, _, _ = self.setup(1, [(2, 3)])
        self.assertEqual(self.plan(far, [u for u in far.units if u.character][0]), [])

    def test_execute_and_once_per_floor(self):
        b, ann, c = self.setup(10, [(3, 3), (1, 3)])
        plan = self.plan(b, ann)[0]
        front, back = [u for u in b.units if u.enemy is not None]
        b.execute(ann, plan)
        self.assertLess(front.hp, 10 ** 7)
        self.assertLess(back.hp, 10 ** 7)
        self.assertTrue(front.unarmored and back.unarmored)     # level 10
        self.assertEqual(c.divine_used, {self.NAME: 1})
        self.assertNotIn(self.NAME, [s.name for s in ann.usable_skills()])
        b2, ann2, _ = self.setup(10, [(3, 3)], floor=2)
        b2.units = [u for u in b2.units if u.character is None] + [ann2]
        ann2.character = c
        self.assertIn(self.NAME, [s.name for s in ann2.usable_skills()])

    def test_final_hit_when_target_dies(self):
        b, ann, c = self.setup(1, [(3, 3), (1, 3)], hp=1)
        front, back = [u for u in b.units if u.enemy is not None]
        b.execute(ann, self.plan(b, ann)[0])
        self.assertFalse(front.alive)
        self.assertFalse(back.alive)                     # the slam still came

    def test_divine_form(self):
        b, ann, c = self.setup(20, [(3, 3)])
        before = ann.stats()
        b.execute(ann, self.plan(b, ann)[0])
        self.assertEqual(c.divine_form_floor, 1)
        after = ann.stats()
        self.assertEqual(after["heavy_hitter_times"], 2)
        self.assertGreater(after["physical_damage"], before["physical_damage"])
        self.assertNotIn("heavy_hitter_times", before)


class HeavyHitterTwiceTest(unittest.TestCase):
    def test_two_ticks(self):
        from rpg.damage import hit_ticks
        stats = {"physical_damage": 100, "heavy_hitter_damage": 40}
        foe = {"physical_defense": 0, "magical_defense": 0}
        once = hit_ticks(stats, foe, "physical")
        twice = hit_ticks(dict(stats, heavy_hitter_times=2), foe, "physical")
        self.assertEqual(len(twice), len(once) + 1)
        self.assertEqual(twice[-1], once[-1])


class VarusaUseTest(unittest.TestCase):
    """When strategies spend the Divine skill."""
    NAME = "Varusa's Divine Arts"

    def setup(self, foes, hp, boss=False, strategy="aggressive"):
        c = Character("Ann", attributes={"STR": 30, "INT": 0, "DEX": 0, "VIT": 0,
                                         "AGI": 0, "LUK": 0}, strategy=strategy,
                      arts_levels={"axe": 20})
        c.equip(Weapon("Axe", "axe", attack=10))
        enemies = [(Enemy("G%d" % i, {"hp": hp}, boss=boss and i == 0), t)
                   for i, t in enumerate(foes)]
        b = Battle([(c, (4, 3), None, None)], enemies, Dice())
        ann = [u for u in b.units if u.character is c][0]
        ann.mp = 10 ** 6
        b.reachable = lambda unit, **kw: {unit.tile: []}
        return b, ann

    def names(self, b, ann):
        return set(p.skill.name for p in b.plans(ann) if p.skill is not None)

    def damage(self, b, ann):
        b.divine_ok = lambda unit, plan: True
        plan = [p for p in b.plans(ann) if p.skill is not None and p.skill.name == self.NAME][0]
        del b.divine_ok
        return plan

    def test_boss_room_not_overkill(self):
        b, ann = self.setup([(3, 3)], 10 ** 7, boss=True)
        self.assertIn(self.NAME, self.names(b, ann))
        b, ann = self.setup([(3, 3)], 10 ** 7, boss=True, strategy="focus")
        self.assertIn(self.NAME, self.names(b, ann))

    def test_never_way_overkill(self):
        b, ann = self.setup([(3, 3)], 1, boss=True)        # a floor-1 boss
        self.assertNotIn(self.NAME, self.names(b, ann))

    def test_normal_battle_needs_5_in_the_cone(self):
        five = [(3, 3), (2, 2), (2, 3), (2, 4), (1, 3)]
        b, ann = self.setup(five[:4], 10 ** 7)
        self.assertNotIn(self.NAME, self.names(b, ann))
        b, ann = self.setup(five, 10 ** 7)
        self.assertIn(self.NAME, self.names(b, ann))
        b, ann = self.setup(five, 10 ** 7, strategy="focus")    # Focus: boss room only
        self.assertNotIn(self.NAME, self.names(b, ann))

    def test_overkill_edge(self):
        five = [(3, 3), (2, 2), (2, 3), (2, 4), (1, 3)]
        b, ann = self.setup(five, 10 ** 7)
        plan = self.damage(b, ann)
        per = plan.total_damage // (3 * 5) + 1            # just under 3x their HP
        b, ann = self.setup(five, per)
        self.assertIn(self.NAME, self.names(b, ann))
        b, ann = self.setup(five, per // 2)                # well over 3x
        self.assertNotIn(self.NAME, self.names(b, ann))

    def test_other_strategies_never(self):
        for strategy in ("turtle", "guardian", "kiting", "support"):
            b, ann = self.setup([(3, 3)], 10 ** 7, boss=True, strategy=strategy)
            self.assertNotIn(self.NAME, self.names(b, ann))


class VarusaSaveTest(unittest.TestCase):
    NAME = "Varusa's Divine Arts"

    def setup(self, strategy, ogre_hp):
        from rpg.battle import Unit, ALLY
        c = Character("Ann", attributes={"STR": 30, "INT": 0, "DEX": 0, "VIT": 0,
                                         "AGI": 0, "LUK": 0}, strategy=strategy,
                      arts_levels={"axe": 20})
        c.equip(Weapon("Axe", "axe", attack=10))
        ogre = Enemy("Ogre", {"hp": ogre_hp, "physical_damage": 500})
        b = Battle([(c, (4, 3), None, None), (Character("Bob", strategy="aggressive"),
                                                (4, 0), None, None)],
                   [(ogre, (3, 3))], Dice())
        ann = [u for u in b.units if u.character is c][0]
        bob = [u for u in b.units if u.uid == "Bob"][0]
        bob.hp = 1                                       # Low HP: one ogre hit kills him
        ann.mp = 10 ** 6
        b.reachable = lambda unit, **kw: {unit.tile: []}
        return b, ann

    def strongest_other(self, b, ann):
        return max(d for p in b.plans(ann) for u, d in p.hits)

    def test_saves_an_ally(self):
        b, ann = self.setup("guardian", 10 ** 6)
        hp = self.strongest_other(b, ann) + 1           # nothing else kills it
        for strategy in ("guardian", "kiting", "support", "aggressive", "focus"):
            b, ann = self.setup(strategy, hp)
            plan = b.decide(ann)
            self.assertEqual(plan.skill.name if plan.skill else None, self.NAME, strategy)

    def test_not_turtle(self):
        b, ann = self.setup("turtle", 10 ** 6)
        hp = self.strongest_other(b, ann) + 1
        b, ann = self.setup("turtle", hp)
        self.assertIsNone(b.save_plan(ann))

    def test_not_when_something_else_kills_it(self):
        b, ann = self.setup("guardian", 1)
        self.assertIsNone(b.save_plan(ann))


class SpinSlashTest(unittest.TestCase):
    NAME = "Spin Slash"

    def test_numbers(self):
        s = get_skill(self.NAME)
        self.assertEqual((s.mp_cost, s.level, s.damage_percent, s.ring), (12, 1, 90, 1))
        lv = s.at_level
        self.assertEqual((lv(20).mp_cost, lv(20).damage_percent), (31, 128))
        self.assertEqual([(lv(n).cleave_ring_step, lv(n).cleave_ring_max) for n in (4, 5, 15)],
                         [(0, 0), (4, 1), (4, 2)])
        self.assertEqual([(lv(n).pool_bonus_percent, lv(n).pool_bonus_targets)
                          for n in (9, 10, 20)], [(0, 0), (25, 3), (50, 5)])

    def setup(self, level, foes, cleave=0, hp=10 ** 6, rng=0.99, pdef=0):
        c = Character("Ann", attributes={"STR": 30, "INT": 0, "DEX": 0, "VIT": 0,
                                         "AGI": 0, "LUK": 0}, strategy="aggressive")
        c.equip(Weapon("Sword", "sword", attack=10))
        c.cleave = lambda: cleave
        c.skill_uses[self.NAME] = get_skill(self.NAME).uses_needed(level)
        enemies = [(Enemy("G%d" % i, {"hp": hp, "physical_defense": pdef}), t)
                   for i, t in enumerate(foes)]
        b = Battle([(c, (2, 3), None, None)], enemies,
                   type("D", (), {"random": lambda self: rng})())
        ann = [u for u in b.units if u.character is c][0]
        ann.mp = 10 ** 6
        b.reachable = lambda unit, **kw: {unit.tile: []}
        spin = [s for s in ann.usable_skills() if s.name == self.NAME][0]
        return b, ann, spin

    def tiles(self, b, ann, spin):
        return set(u.tile for u in b.ring_victims(ann, ann.tile, spin, b.opponents(ann)))

    def test_eight_tiles_around(self):
        ring = [(1, 2), (1, 3), (1, 4), (2, 2), (2, 4), (3, 2), (3, 3), (3, 4)]
        b, ann, spin = self.setup(1, ring + [(0, 3)])
        self.assertEqual(self.tiles(b, ann, spin), set(ring))

    def test_cleave_grows_it(self):
        foes = [(1, 3), (0, 3), (4, 5)]          # 1, 2 and 2 rings out
        b, ann, spin = self.setup(5, foes, cleave=3)
        self.assertEqual(self.tiles(b, ann, spin), {(1, 3)})
        b, ann, spin = self.setup(5, foes, cleave=8)          # max 1 before level 15
        self.assertEqual(self.tiles(b, ann, spin), {(1, 3), (0, 3), (4, 5)})
        b, ann, spin = self.setup(4, foes, cleave=8)
        self.assertEqual(self.tiles(b, ann, spin), {(1, 3)})
        b, ann, spin = self.setup(15, [(2, 0)], cleave=8)     # 3 out: max 2
        self.assertEqual(self.tiles(b, ann, spin), {(2, 0)})
        b, ann, spin = self.setup(15, [(2, 0)], cleave=7)
        self.assertEqual(self.tiles(b, ann, spin), set())

    def test_pooled_bonus(self):
        foes = [(1, 2), (1, 3), (1, 4), (3, 3)]
        b, ann, spin = self.setup(9, foes)
        b.spin_slash(ann, spin, self.NAME)
        plain = sum(10 ** 6 - u.hp for u in b.units if u.enemy is not None)
        b, ann, spin = self.setup(10, foes)
        per = b.hit_amount(ann, [u for u in b.units if u.enemy][0], spin)
        b.spin_slash(ann, spin, self.NAME)
        taken = [10 ** 6 - u.hp for u in b.units if u.enemy is not None]
        bonus = (per * 4) * 25 // 100
        self.assertEqual(sorted(taken), sorted([per + bonus] * 3 + [per]))   # 3 picked, once each

    def test_evaded_loses_the_bonus(self):
        b, ann, spin = self.setup(10, [(1, 3)], rng=0.0)      # everything evades / crits
        ogre = [u for u in b.units if u.enemy][0]
        ogre.stat_mods["evasion"] = 100
        ogre.stat_mods["evasion_cap"] = 100
        b.spin_slash(ann, spin, self.NAME)
        self.assertEqual(ogre.hp, 10 ** 6)

    def test_bonus_takes_defense(self):
        b, ann, spin = self.setup(10, [(1, 3)], pdef=20)
        per = b.hit_amount(ann, [u for u in b.units if u.enemy][0], spin)
        b.spin_slash(ann, spin, self.NAME)
        ogre = [u for u in b.units if u.enemy][0]
        self.assertEqual(10 ** 6 - ogre.hp, per + max(1, per * 25 // 100 - 20))

    def test_aggressive_counts_the_bonus_for_damage_only(self):
        from rpg.battle import Plan
        foes = [(1, 2), (1, 3), (1, 4), (3, 3)]
        b, ann, spin = self.setup(10, foes)
        plan = [p for p in b.plans(ann) if p.skill is not None and p.skill.name == self.NAME][0]
        per = plan.hits[0][1]
        pool = per * 4 * 25 // 100
        self.assertAlmostEqual(b.pool_bonus_estimate(ann, plan), pool * 4 * 0.75)
        self.assertAlmostEqual(b.aggressive_damage(ann, plan), per * 4 + pool * 3)
        self.assertEqual(plan.kills, 0)


class SwordComboTest(unittest.TestCase):
    NAME = "Sword Combo"

    def test_numbers(self):
        s = get_skill(self.NAME)
        self.assertEqual((s.mp_cost, s.level, s.hit_count, s.damage_min, s.damage_max),
                         (20, 3, 3, 60, 80))
        lv = s.at_level
        self.assertEqual((lv(20).mp_cost, lv(20).damage_min, lv(20).damage_max), (39, 79, 118))
        self.assertEqual([lv(n).hit_count for n in (9, 10, 19, 20)], [3, 4, 4, 5])
        self.assertEqual([(lv(n).hit_break_min, lv(n).hit_break_max) for n in (4, 5)],
                         [(0, 0), (5, 10)])
        self.assertEqual([lv(n).hit_break_before for n in (14, 15)], [False, True])
        self.assertEqual(lv(20).damage_percent, (79 + 118) // 2)

    def setup(self, level, rng=0.99, hp=10 ** 6, pdef=0):
        c = Character("Ann", attributes={"STR": 30, "INT": 0, "DEX": 0, "VIT": 0,
                                         "AGI": 0, "LUK": 0}, strategy="aggressive",
                      arts_levels={"sword": 3})
        c.equip(Weapon("Sword", "sword", attack=10))
        c.skill_uses[self.NAME] = get_skill(self.NAME).uses_needed(level)
        foe = Enemy("Ogre", {"hp": hp, "physical_defense": pdef})
        b = Battle([(c, (2, 3), None, None)], [(foe, (1, 3))],
                   type("D", (), {"random": lambda self: rng})())
        ann = [u for u in b.units if u.character is c][0]
        ogre = [u for u in b.units if u.enemy is not None][0]
        ann.mp = 10 ** 6
        combo = [s for s in ann.usable_skills() if s.name == self.NAME][0]
        return b, ann, ogre, combo

    def test_rolls_and_hit_count(self):
        import copy
        for level, hits in ((1, 3), (10, 4), (20, 5)):
            b, ann, ogre, combo = self.setup(level, rng=0.99)     # top roll, no crit/evade
            top = copy.copy(combo)
            top.hit_count, top.damage_percent = 0, combo.damage_max
            one = b.hit_amount(ann, ogre, top)
            b.rolled_hits(ann, ogre, combo, self.NAME)
            self.assertEqual(10 ** 6 - ogre.hp, one * hits, level)

    def test_armor_break_after_each_hit(self):
        b, ann, ogre, combo = self.setup(5, rng=0.99, pdef=100)
        b.rolled_hits(ann, ogre, combo, self.NAME)
        self.assertEqual(ogre.armor_broken, 10 * 3)                # top roll 10, 3 hits

    def test_break_before_helps_the_first_hit(self):
        import copy
        first = []
        for level in (14, 15):
            b, ann, ogre, combo = self.setup(level, rng=0.99, pdef=20)
            one = copy.copy(combo)
            one.hit_count = 1
            b.rolled_hits(ann, ogre, one, self.NAME)
            first.append(10 ** 6 - ogre.hp)
        self.assertGreater(first[1], first[0])

    def test_estimate_counts_the_breaks(self):
        b, ann, ogre, combo = self.setup(5, pdef=20)
        b0, ann0, ogre0, combo0 = self.setup(4, pdef=20)
        self.assertGreater(b.rolled_hits_estimate(ann, ogre, combo),
                           b0.rolled_hits_estimate(ann0, ogre0, combo0))
        self.assertEqual(ogre.stat_mods.get("physical_defense", 0), 0)   # restored


class CycloneTest(unittest.TestCase):
    NAME = "Cyclone"

    def test_numbers(self):
        s = get_skill(self.NAME)
        self.assertEqual((s.mp_cost, s.level, s.damage_percent, s.ring,
                          s.repeat_divisor, s.repeat_max), (35, 5, 100, 1, 4, 5))
        lv = s.at_level
        self.assertEqual((lv(20).mp_cost, lv(20).damage_percent), (73, 195))
        self.assertEqual([lv(n).hit_break_max for n in (4, 5)], [0, 5])
        self.assertEqual([lv(n).single_double for n in (9, 10)], [False, True])
        self.assertEqual([lv(n).repeat_max for n in (14, 15)], [5, 7])
        self.assertEqual([lv(n).repeat_divisor for n in (19, 20)], [4, 3])

    def setup(self, level, foes, extra=0, cleave=0, pdef=0, strategy="aggressive"):
        c = Character("Ann", attributes={"STR": 30, "INT": 0, "DEX": 0, "VIT": 0,
                                         "AGI": 0, "LUK": 0}, strategy=strategy,
                      arts_levels={"sword": 5})
        c.equip(Weapon("Sword", "sword", attack=10))
        c.cleave = lambda: cleave
        c.skill_uses[self.NAME] = get_skill(self.NAME).uses_needed(level)
        enemies = [(Enemy("G%d" % i, {"hp": 10 ** 6, "physical_defense": pdef}), t)
                   for i, t in enumerate(foes)]
        b = Battle([(c, (2, 3), None, None)], enemies, Dice())
        ann = [u for u in b.units if u.character is c][0]
        ann.mp = 10 ** 6
        ann.stat_mods["extra_attack"] = extra - ann.stats().get("extra_attack", 0)
        b.reachable = lambda unit, **kw: {unit.tile: []}
        skill = [s for s in ann.usable_skills() if s.name == self.NAME][0]
        return b, ann, skill

    def taken(self, b):
        return [10 ** 6 - u.hp for u in b.units if u.enemy is not None]

    def test_repeats(self):
        b, ann, s = self.setup(1, [(1, 3)], extra=10, cleave=3)
        self.assertEqual(b.cyclone_repeats(ann, s), 3)              # 13 / 4
        b, ann, s = self.setup(1, [(1, 3)], extra=100)
        self.assertEqual(b.cyclone_repeats(ann, s), 5)              # max 5
        b, ann, s = self.setup(15, [(1, 3)], extra=100)
        self.assertEqual(b.cyclone_repeats(ann, s), 7)
        b, ann, s = self.setup(20, [(1, 3)], extra=10, cleave=3)
        self.assertEqual(b.cyclone_repeats(ann, s), 4)              # 13 / 3

    def test_spins_hit_everyone(self):
        b, ann, s = self.setup(1, [(1, 3), (3, 3)], extra=8)       # 1 + 2 spins
        one = b.hit_amount(ann, [u for u in b.units if u.enemy][0], s)
        b.cyclone(ann, s, self.NAME)
        self.assertEqual(self.taken(b), [one * 3, one * 3])

    def test_lone_target_double_at_10(self):
        for level, hits in ((9, 3), (10, 6)):
            b, ann, s = self.setup(level, [(1, 3)], extra=8)
            one = b.hit_amount(ann, [u for u in b.units if u.enemy][0], s)
            b.cyclone(ann, s, self.NAME)
            self.assertEqual(self.taken(b), [one * hits])
        b, ann, s = self.setup(10, [(1, 3), (3, 3)], extra=8)       # 2 at the start: 1 each
        one = b.hit_amount(ann, [u for u in b.units if u.enemy][0], s)
        b.cyclone(ann, s, self.NAME)
        self.assertEqual(self.taken(b), [one * 3, one * 3])

    def test_armor_break_per_hit(self):
        b, ann, s = self.setup(5, [(1, 3)], extra=8, pdef=20)
        ogre = [u for u in b.units if u.enemy][0]
        estimate = b.cyclone_estimate(ann, ogre, s, 1)
        b.cyclone(ann, s, self.NAME)
        self.assertEqual(ogre.armor_broken, 15)                     # 3 hits x 5
        self.assertEqual(10 ** 6 - ogre.hp, estimate)

    def test_focus_lone_target_only_at_10(self):
        for level, foes, want in ((10, [(1, 3)], True), (9, [(1, 3)], False),
                                  (10, [(1, 3), (3, 3)], False)):
            b, ann, s = self.setup(level, foes, extra=100, strategy="focus")
            ogre = [u for u in b.units if u.enemy][0]
            ann.lock = ogre
            plan = b.decide(ann)
            got = plan.skill is not None and plan.skill.name == self.NAME
            self.assertEqual(got, want, (level, foes))


class SlashAuraTest(unittest.TestCase):
    NAME = "Slash Aura"

    def test_numbers(self):
        s = get_skill(self.NAME)
        self.assertEqual((s.mp_cost, s.level, s.damage_percent, s.wave_from), (30, 10, 150, 2))
        lv = s.at_level
        self.assertEqual((lv(20).mp_cost, lv(20).damage_percent), (87, 340))
        self.assertEqual([lv(n).stagger for n in (4, 5)], [0, 1])
        self.assertEqual([lv(n).disorient for n in (9, 10)], [False, True])
        self.assertEqual([(lv(n).hit_break_max, lv(n).hit_shatter) for n in (14, 15)],
                         [(0, 0), (30, 30)])
        self.assertEqual([lv(n).slow for n in (19, 20)], [False, True])

    def setup(self, level, foes, cleave=0, strategy="aggressive", hp=10 ** 6, friend=False):
        c = Character("Ann", attributes={"STR": 30, "INT": 0, "DEX": 0, "VIT": 0,
                                         "AGI": 0, "LUK": 0}, strategy=strategy,
                      arts_levels={"sword": 10})
        c.equip(Weapon("Sword", "sword", attack=10))
        c.cleave = lambda: cleave
        c.skill_uses[self.NAME] = get_skill(self.NAME).uses_needed(level)
        allies = [(c, (4, 3), None, None)]
        if friend:
            allies.append((Character("Bob", strategy="aggressive"), (4, 0), None, None))
        enemies = [(Enemy("G%d" % i, {"hp": hp, "physical_damage": 40}), t)
                   for i, t in enumerate(foes)]
        b = Battle(allies, enemies, Dice())
        ann = [u for u in b.units if u.character is c][0]
        ann.mp = 10 ** 6
        b.reachable = lambda unit, **kw: {unit.tile: []}
        skill = [s for s in ann.usable_skills() if s.name == self.NAME][0]
        return b, ann, skill

    def tiles(self, b, ann, s):
        return set(b.wave_tiles(ann, ann.tile, (3, 3), s))

    def test_shape(self):
        b, ann, s = self.setup(1, [(0, 3)])
        self.assertEqual(self.tiles(b, ann, s), {(2, 3), (1, 3), (0, 3)})      # skips (3, 3)
        b, ann, s = self.setup(1, [(0, 3)], cleave=4)                           # 1 each side
        self.assertEqual(self.tiles(b, ann, s),
                         set((r, c) for r in (0, 1, 2) for c in (2, 3, 4)))
        b, ann, s = self.setup(1, [(0, 3), (1, 2)], cleave=2)                   # odd: the low-HP side
        self.assertEqual(self.tiles(b, ann, s) - {(2, 3), (1, 3), (0, 3)},
                         {(2, 2), (1, 2), (0, 2)})
        for foes in ([(0, 3), (1, 2), (1, 4)], [(0, 3)]):                       # a tie / nobody: left
            b, ann, s = self.setup(1, foes, cleave=2)
            self.assertEqual(self.tiles(b, ann, s) - {(2, 3), (1, 3), (0, 3)},
                             {(2, 2), (1, 2), (0, 2)})

    def test_debuffs_on_hit(self):
        b, ann, s = self.setup(20, [(2, 3), (3, 3)])
        plan = [p for p in b.plans(ann) if p.skill is not None and p.skill.name == self.NAME][0]
        b.execute(ann, plan)
        far, near = [u for u in b.units if u.enemy is not None]
        self.assertLess(far.hp, 10 ** 6)
        self.assertEqual(near.hp, 10 ** 6)                   # the tile in front isn't hit
        self.assertTrue(far.disoriented and far.slowed)
        self.assertEqual((far.armor_broken, far.shattered), (30, 30))
        self.assertEqual(far.movement.staggered, 1)
        self.assertEqual(set(["disoriented", "slowness"]) - set(b.debuffs(far)), set())
        b.purify(far)
        self.assertFalse(far.disoriented or far.slowed)

    def test_disoriented_halves_damage_and_slowness(self):
        b, ann, s = self.setup(20, [(2, 3)])
        ogre = [u for u in b.units if u.enemy is not None][0]
        before_eva = ogre.stats().get("evasion", 0)
        full = b.strike(ogre, ann, None, "Basic Attack", dodgeable=False)
        ann.hp = ann.max_hp
        ogre.disoriented = ogre.slowed = True
        half = b.strike(ogre, ann, None, "Basic Attack", dodgeable=False)
        self.assertEqual(half, full * 50 // 100)
        self.assertEqual(ogre.stats().get("evasion", 0), max(0, before_eva - 50))

    def test_guardian_picks_it(self):
        for level, want in ((4, False), (5, True), (10, True)):
            b, ann, s = self.setup(level, [(2, 3)], strategy="guardian", friend=True)
            plan = b.decide(ann)
            got = plan is not None and plan.skill is not None and plan.skill.name == self.NAME
            self.assertEqual(got, want, level)


class HolySwordTest(unittest.TestCase):
    NAME = "Summon Holy Sword"

    def test_numbers(self):
        s = get_skill(self.NAME)
        self.assertEqual((s.mp_cost, s.level, s.holy_cycles, s.holy_bonus_percent), (50, 15, 3, 20))
        lv = s.at_level
        self.assertEqual([lv(n).mp_cost for n in (19, 20)], [140, 150])
        self.assertEqual([lv(n).holy_cycles for n in (4, 5, 10, 15, 20)], [3, 4, 5, 6, 7])
        self.assertEqual([lv(n).holy_slowness for n in (4, 5)], [False, True])
        self.assertEqual([lv(n).holy_ignore_pdef for n in (9, 10)], [0, 50])
        self.assertEqual((lv(15).holy_cleave, lv(15).holy_extra_attack), (3, 5))
        self.assertEqual([lv(n).holy_true_percent for n in (19, 20)], [0, 5])

    def setup(self, level, strategy="aggressive", pdef=0, boss=False, mp=10 ** 6):
        c = Character("Ann", attributes={"STR": 30, "INT": 0, "DEX": 0, "VIT": 0,
                                         "AGI": 0, "LUK": 0}, strategy=strategy,
                      arts_levels={"sword": 15})
        c.equip(Weapon("Sword", "sword", attack=10))
        c.cleave = lambda: 0
        c.skill_uses[self.NAME] = get_skill(self.NAME).uses_needed(level)
        foe = Enemy("Ogre", {"hp": 10 ** 6, "physical_defense": pdef}, boss=boss)
        b = Battle([(c, (2, 3), None, None)], [(foe, (1, 3))], Dice())
        ann = [u for u in b.units if u.character is c][0]
        ogre = [u for u in b.units if u.enemy is not None][0]
        ann.mp = mp
        b.reachable = lambda unit, **kw: {unit.tile: []}
        holy = [s for s in ann.usable_skills() if s.name == self.NAME][0]
        return b, ann, ogre, holy

    def cast(self, b, ann, holy):
        from rpg.battle import Plan
        b.cycles = 1
        b.execute(ann, Plan(holy, ann.tile, []))

    def test_duration_and_refresh(self):
        b, ann, ogre, holy = self.setup(1)
        self.cast(b, ann, holy)
        self.assertEqual(ann.holy_until, 4)                    # 3 full Cycles after Cycle 1
        b.cycles = 4
        self.assertIsNotNone(ann.holy_state())
        b.cycles = 5
        self.assertIsNone(ann.holy_state())
        b.cycles = 3
        from rpg.battle import Plan
        b.execute(ann, Plan(holy, ann.tile, []))
        self.assertEqual(ann.holy_until, 6)                    # refreshed

    def test_bonus_damage_every_hit(self):
        b, ann, ogre, holy = self.setup(1)
        before = b.hit_amount(ann, ogre, None)
        self.cast(b, ann, holy)
        patk = ann.stats()["physical_damage"]
        self.assertEqual(b.hit_amount(ann, ogre, None), before + patk * 20 // 100)

    def test_skills_ignore_pdef_and_cleave_extra(self):
        b, ann, ogre, holy = self.setup(15, pdef=40)
        combo = get_skill("Sword Combo")
        import copy
        part = copy.copy(combo)
        part.hit_count, part.damage_percent = 0, 100
        b20, ann20, ogre20, _ = self.setup(15, pdef=20)       # what 50% of 40 PDEF leaves
        at_20 = b20.hit_amount(ann20, ogre20, part)
        ea = ann.stats().get("extra_attack", 0)
        self.cast(b, ann, holy)
        patk = ann.stats()["physical_damage"]
        bonus = max(1, patk * 20 // 100 - 20)       # its own tick (the ignore covers it too)
        self.assertEqual(b.hit_amount(ann, ogre, part), at_20 + bonus)
        self.assertEqual(b.unit_cleave(ann), 3)
        self.assertEqual(ann.stats()["extra_attack"], ea + 5)

    def test_slowness_before_evasion_and_true_damage(self):
        b, ann, ogre, holy = self.setup(20)
        self.cast(b, ann, holy)
        b.acting = ann
        b.evades(ogre)
        self.assertTrue(ogre.slowed)
        b.acting = None
        amount = sum(b.hit_ticks(ann, ogre, None))
        estimate = b.hit_amount(ann, ogre, None)              # counts the True Damage
        dealt = b.strike(ann, ogre, None, "Basic Attack", dodgeable=False)
        self.assertEqual(dealt, amount + ann.stats()["physical_damage"] * 5 // 100)
        self.assertEqual(dealt, estimate)

    def test_aggressive_casts_it_first(self):
        b, ann, ogre, holy = self.setup(1)
        self.assertEqual(b.decide(ann).skill.name, self.NAME)
        self.cast(b, ann, holy)
        self.assertNotEqual(b.decide(ann).skill.name if b.decide(ann).skill else None, self.NAME)

    def test_not_without_mp_for_another_skill(self):
        cost = Character("x").skill_mp_cost(get_skill(self.NAME))
        b, ann, ogre, holy = self.setup(1, mp=cost + 5)
        plan = b.decide(ann)
        self.assertNotEqual(plan.skill.name if plan.skill else None, self.NAME)
        b, ann, ogre, holy = self.setup(1, mp=cost + 5, boss=True)      # boss room: always
        self.assertEqual(b.decide(ann).skill.name, self.NAME)

    def test_guardian_and_turtle(self):
        b, ann, ogre, holy = self.setup(20, strategy="turtle")
        plan = b.decide(ann)
        self.assertNotEqual(plan.skill.name if plan and plan.skill else None, self.NAME)
        b, ann, ogre, holy = self.setup(15, strategy="guardian")      # 1 enemy, no Low HP
        self.assertIsNone(b.holy_plan(ann, guardian=True))

    def test_guardian_edge_case(self):
        from rpg.battle import Unit, ALLY
        def battle(low, enemies, cleave):
            c = Character("Ann", strategy="guardian", arts_levels={"sword": 15})
            c.equip(Weapon("Sword", "sword", attack=10))
            c.cleave = lambda: cleave
            c.skill_uses[self.NAME] = get_skill(self.NAME).uses_needed(15)
            foes = [(Enemy("G%d" % i, {"hp": 100}), (0, 2 + i)) for i in range(enemies)]
            allies = [(c, (2, 3), None, None)] + [
                (Character("F%d" % i), (4, i), None, None) for i in range(2)]
            b = Battle(allies, foes, Dice())
            ann = [u for u in b.units if u.character is c][0]
            ann.mp = 10 ** 6
            for u in [u for u in b.units if u.side == ALLY and u is not ann][:low]:
                u.hp = 1
            return b, ann
        b, ann = battle(2, 3, cleave=2)          # 2 + 3 Cleave = 5: half 2, 1 each side
        self.assertIsNotNone(b.holy_plan(ann, guardian=True))
        b, ann = battle(1, 3, cleave=2)          # only 1 Low HP ally
        self.assertIsNone(b.holy_plan(ann, guardian=True))
        b, ann = battle(2, 2, cleave=2)          # only 2 enemies
        self.assertIsNone(b.holy_plan(ann, guardian=True))


class HolyLightBurstTest(unittest.TestCase):
    NAME = "Fukuta's Holy Light Burst"
    HOLY = "Summon Holy Sword"

    def test_numbers(self):
        s = get_skill(self.NAME)
        self.assertEqual((s.mp_cost, s.level, s.damage_percent, s.all_enemies, s.divine,
                          s.requires_holy), (100, 20, 2500, True, True, True))
        lv = s.at_level
        self.assertEqual((lv(20).mp_cost, lv(20).damage_percent), (480, 4020))
        self.assertEqual([lv(n).landed_stun for n in (4, 5)], [0, 1])
        self.assertEqual([(lv(n).landed_unarmored, lv(n).landed_barrierless) for n in (9, 10)],
                         [(False, False), (True, True)])
        self.assertEqual([lv(n).landed_disorient for n in (14, 15)], [False, True])
        self.assertEqual([lv(n).true_conversion for n in (19, 20)], [False, True])

    def setup(self, level, foes=((0, 0), (1, 7)), hp=10 ** 7, pdef=0, boss=True, mp=10 ** 6):
        c = Character("Ann", attributes={"STR": 30, "INT": 0, "DEX": 0, "VIT": 0,
                                         "AGI": 0, "LUK": 0}, strategy="aggressive",
                      arts_levels={"sword": 20})
        c.equip(Weapon("Sword", "sword", attack=10))
        c.cleave = lambda: 0
        c.skill_uses[self.NAME] = get_skill(self.NAME).uses_needed(level)
        enemies = [(Enemy("G%d" % i, {"hp": hp, "physical_defense": pdef}, boss=boss and i == 0), t)
                   for i, t in enumerate(foes)]
        b = Battle([(c, (4, 3), None, None)], enemies, Dice())
        ann = [u for u in b.units if u.character is c][0]
        ann.mp = mp
        b.cycles = 1
        b.reachable = lambda unit, **kw: {unit.tile: []}
        return b, ann

    def holy_up(self, b, ann):
        from rpg.battle import Plan
        b.execute(ann, Plan(get_skill(self.HOLY), ann.tile, []))

    def burst(self, b, ann):
        return [p for p in b.plans(ann) if p.skill is not None and p.skill.name == self.NAME]

    def test_needs_holy_sword(self):
        b, ann = self.setup(1)
        self.assertNotIn(self.NAME, [s.name for s in ann.usable_skills()])
        self.holy_up(b, ann)
        self.assertIn(self.NAME, [s.name for s in ann.usable_skills()])
        plan = self.burst(b, ann)[0]
        self.assertEqual(len(plan.hits), 2)                  # every enemy, anywhere

    def test_effects_on_survivors(self):
        b, ann = self.setup(15)
        self.holy_up(b, ann)
        b.execute(ann, self.burst(b, ann)[0])
        for foe in [u for u in b.units if u.enemy is not None]:
            self.assertLess(foe.hp, 10 ** 7)
            self.assertEqual(foe.stunned, 1)
            self.assertTrue(foe.unarmored and foe.barrierless and foe.disoriented)
            self.assertIn("barrierless", b.debuffs(foe))
            self.assertEqual(foe.stats()["magical_defense"], 0)
        self.assertIn(self.NAME, ann.character.divine_used)
        self.assertNotIn(self.NAME, [s.name for s in ann.usable_skills()])    # once per floor

    def test_true_damage_at_20(self):
        took = []
        for pdef in (0, 500):
            b, ann = self.setup(20, foes=((0, 0),), pdef=pdef)
            self.holy_up(b, ann)
            foe = [u for u in b.units if u.enemy is not None][0]
            b.block = lambda target: 90                      # would cut a normal hit by 90%
            b.execute(ann, self.burst(b, ann)[0])
            took.append(10 ** 7 - foe.hp)
        self.assertEqual(took[0], took[1])                   # defense and Block do nothing
        b, ann = self.setup(19, foes=((0, 0),), pdef=500)
        self.holy_up(b, ann)
        foe = [u for u in b.units if u.enemy is not None][0]
        b.execute(ann, self.burst(b, ann)[0])
        self.assertLess(10 ** 7 - foe.hp, took[0])

    def test_boss_room_keeps_mp_for_it(self):
        holy = Character("x").skill_mp_cost(get_skill(self.HOLY))
        b, ann = self.setup(1, mp=holy + 100)
        self.assertEqual(b.decide(ann).skill.name, self.HOLY)
        self.holy_up(b, ann)
        ann.mp = 10 ** 6
        self.assertEqual(b.decide(ann).skill.name, self.NAME)


class PunctureTest(unittest.TestCase):
    def test_numbers(self):
        s = get_skill("Puncture")
        self.assertEqual((s.mp_cost, s.level, s.damage_percent, s.defense_ignore_percent,
                          s.after_break, s.armor_break, s.skill_extra_attack),
                         (10, 1, 110, 10, 0, 0, 0))
        got = lambda n: (s.at_level(n).after_break, s.at_level(n).armor_break,
                         s.at_level(n).defense_ignore_percent, s.at_level(n).skill_extra_attack)
        self.assertEqual([got(n) for n in (4, 5, 10, 15, 19, 20)],
                         [(0, 0, 10, 0), (30, 0, 10, 0), (30, 20, 10, 0),
                          (30, 20, 20, 0), (30, 20, 20, 0), (30, 20, 20, 2)])
        lv20 = s.at_level(20)
        self.assertEqual((lv20.mp_cost, lv20.damage_percent), (29, 148))

    def setup(self, level=1, pdef=100, evade=False, extra_attack=0):
        c = Character("Ann", attributes={"STR": 30, "INT": 0, "DEX": 0, "VIT": 0,
                                         "AGI": 0, "LUK": 0}, strategy="aggressive")
        c.equip(Weapon("Spear", "spear", attack=10))
        if level > 1:
            c.skill_uses["Puncture"] = get_skill("Puncture").uses_needed(level)
        foe = Enemy("Ogre", {"hp": 10 ** 6, "physical_defense": pdef,
                             "evasion": 100 if evade else 0, "evasion_cap": 100})
        b = Battle([(c, (PARTY_ROW, 3), None, None)], [(foe, (PARTY_ROW - 1, 3))],
                   type("D", (), {"random": lambda self: 0.0 if evade else 0.99})())
        ann = [u for u in b.units if u.character is c][0]
        ogre = [u for u in b.units if u.enemy is not None][0]
        ann.mp = 10 ** 6
        if extra_attack:
            ann.stat_mods["extra_attack"] = extra_attack
        skill = [s for s in ann.usable_skills() if s.name == "Puncture"][0]
        return b, ann, ogre, skill

    def plan(self, b, ann, ogre, skill):
        return [p for p in b.plans(ann) if p.skill is not None
                and p.skill.name == "Puncture" and p.hits and p.hits[0][0] is ogre][0]

    def test_ignores_pdef(self):
        b, ann, ogre, skill = self.setup(pdef=100)
        b0, ann0, ogre0, _ = self.setup(pdef=90)
        plain = get_skill("Puncture")
        import copy
        no_ignore = copy.copy(plain); no_ignore.defense_ignore_percent = 0
        self.assertEqual(b.hit_amount(ann, ogre, skill), b0.hit_amount(ann0, ogre0, no_ignore))

    def test_armor_break_before_and_after(self):
        b, ann, ogre, skill = self.setup(level=10)
        b._execute(ann, self.plan(b, ann, ogre, skill))
        self.assertEqual(ogre.armor_broken, 50)          # 20 before + 30 after

    def test_level_5_breaks_after_only(self):
        b, ann, ogre, skill = self.setup(level=5)
        estimate = b.hit_amount(ann, ogre, skill)
        b._execute(ann, self.plan(b, ann, ogre, skill))
        self.assertEqual(ogre.armor_broken, 30)
        self.assertEqual(ogre.max_hp - ogre.hp, estimate)  # this hit didn't benefit

    def test_no_break_when_evaded(self):
        b, ann, ogre, skill = self.setup(level=5, evade=True)
        b._execute(ann, self.plan(b, ann, ogre, skill))
        self.assertEqual(ogre.armor_broken, 0)

    def test_skill_extra_attack_fills_meter(self):
        b, ann, ogre, skill = self.setup(level=20)
        before = ann.meter.fill
        bonus = b._execute(ann, self.plan(b, ann, ogre, skill))
        self.assertEqual((ann.meter.fill - before, bonus), (2, 0))
        # On an Extra Attack too (the exception to "only Basic Attacks").
        b._execute(ann, self.plan(b, ann, ogre, skill), extra_attack=True)
        self.assertEqual(ann.meter.fill - before, 4)
        # Plain Extra Attack stat still doesn't fill it on a skill.
        b2, ann2, ogre2, skill2 = self.setup(level=19, extra_attack=10)
        b2._execute(ann2, self.plan(b2, ann2, ogre2, skill2))
        self.assertEqual(ann2.meter.fill, 0)

    def test_skill_extra_attack_stat_on_any_skill(self):
        b, ann, ogre, skill = self.setup(level=1)
        ann.stat_mods["skill_extra_attack"] = 10
        bonus = b._execute(ann, self.plan(b, ann, ogre, skill))
        self.assertEqual(bonus, 1)                       # a full meter = 1 Extra Attack


class SpearThrowTest(unittest.TestCase):
    def test_numbers(self):
        s = get_skill("Spear Throw")
        self.assertEqual((s.mp_cost, s.level, s.damage_percent, s.hit_count, s.attack_range,
                          s.ranged, s.bleed_percent), (12, 3, 160, 1, (2, 2), True, 0))
        got = lambda n: (s.at_level(n).bleed_percent, s.at_level(n).defense_ignore_percent,
                         s.at_level(n).hit_count)
        self.assertEqual([got(n) for n in (4, 5, 10, 15, 19, 20)],
                         [(0, 0, 1), (20, 0, 1), (20, 10, 1), (20, 10, 2), (20, 10, 2),
                          (20, 10, 3)])
        lv20 = s.at_level(20)
        self.assertEqual((lv20.mp_cost, lv20.damage_min, lv20.damage_max, lv20.damage_percent),
                         (31, 236, 236, 236))

    def setup(self, level=3, foe_tile=None, pdef=0, evade=False, dagger=False):
        c = Character("Ann", attributes={"STR": 30, "INT": 0, "DEX": 0, "VIT": 0,
                                         "AGI": 0, "LUK": 0}, strategy="aggressive",
                      arts_levels={"spear": 3})
        c.equip(Weapon("Spear", "spear", attack=10))
        if dagger:
            from rpg.equipment import Subweapon
            c.equip(Subweapon("Dagger", "dagger"))
        if level > 1:
            c.skill_uses["Spear Throw"] = get_skill("Spear Throw").uses_needed(level)
        foe = Enemy("Ogre", {"hp": 10 ** 6, "physical_defense": pdef,
                             "evasion": 100 if evade else 0, "evasion_cap": 100})
        b = Battle([(c, (PARTY_ROW, 3), None, None)],
                   [(foe, foe_tile or (PARTY_ROW - 2, 5))],
                   type("D", (), {"random": lambda self: 0.0 if evade else 0.99})())
        ann = [u for u in b.units if u.character is c][0]
        ogre = [u for u in b.units if u.enemy is not None][0]
        ann.mp = 10 ** 6
        ann.movement.left = 0
        return b, ann, ogre

    def throws(self, b, ann):
        return [p for p in b.plans(ann) if p.skill is not None and p.skill.name == "Spear Throw"]

    def test_bow_range(self):
        b, ann, ogre = self.setup(foe_tile=(PARTY_ROW - 2, 5))   # 2 ahead, 2 aside
        self.assertTrue(self.throws(b, ann))
        self.assertFalse([p for p in b.plans(ann) if p.skill is None])  # spear can't reach
        b, ann, ogre = self.setup(foe_tile=(PARTY_ROW - 3, 3))   # 3 ahead: out of range
        self.assertFalse(self.throws(b, ann))

    def test_repeats_each_roll_and_estimate(self):
        b, ann, ogre = self.setup(level=20)
        plan = self.throws(b, ann)[0]
        b._execute(ann, plan)
        self.assertEqual(ogre.max_hp - ogre.hp, plan.hits[0][1])     # 3 throws, as estimated
        self.assertEqual(plan.hits[0][1] % 3, 0)

    def test_bleed_pools_and_ticks_minus_pdef(self):
        b, ann, ogre = self.setup(level=5, pdef=10)
        b._execute(ann, self.throws(b, ann)[0])
        dealt = ogre.max_hp - ogre.hp
        self.assertEqual(ogre.bleed // 100, dealt * 20 // 100)
        self.assertIn("bleed", b.debuffs(ogre))
        self.assertEqual(ogre.bleeder, ann.uid)

    def test_bleed_tick_value(self):
        b, ann, ogre = self.setup(level=5, pdef=10)
        ogre.bleed = 500 * 20                  # 20% of 500 = 100, minus 10 PDEF
        hp = ogre.hp
        ogre.movement.left = 0
        b.take_turn(ogre)
        self.assertEqual(hp - ogre.hp, 90)

    def test_no_bleed_when_evaded(self):
        b, ann, ogre = self.setup(level=5, evade=True)
        b._execute(ann, self.throws(b, ann)[0])
        self.assertEqual(ogre.bleed, 0)

    def test_purify_removes_bleed(self):
        b, ann, ogre = self.setup(level=5)
        ogre.bleed = 1000
        b.purify(ogre)
        self.assertEqual(ogre.bleed, 0)

    def test_no_dagger_follow_up(self):
        b, ann, ogre = self.setup(foe_tile=(PARTY_ROW - 1, 3), dagger=True)
        plan = self.throws(b, ann)[0]
        dealt_before = ogre.hp
        b._execute(ann, plan)
        self.assertEqual(dealt_before - ogre.hp, plan.hits[0][1])     # no Follow Up added
        # (A Basic Attack does get one, so the dagger is set up right.)
        b2, ann2, ogre2 = self.setup(foe_tile=(PARTY_ROW - 1, 3), dagger=True)
        basic = [p for p in b2.plans(ann2) if p.skill is None and p.target is ogre2][0]
        b2._execute(ann2, basic)
        self.assertGreater(ogre2.max_hp - ogre2.hp, basic.hits[0][1])


class QuickeningTest(unittest.TestCase):
    NAME = "Quickening (Spear)"

    def test_numbers(self):
        s = get_skill(self.NAME)
        self.assertEqual((s.mp_cost, s.level, s.buff_cycles, s.buff_stats),
                         (20, 5, 3, {"extra_attack": 2}))
        lv = s.at_level
        self.assertEqual(lv(20).mp_cost, 58)
        self.assertEqual([lv(n).buff_stats["extra_attack"] for n in (4, 5, 10, 15, 20)],
                         [2, 3, 4, 5, 6])
        for stat, amount, level in (("movement", 1, 5), ("evasion", 15, 10),
                                    ("skill_extra_attack", 1, 15),
                                    ("extra_attack_extra_attack", 1, 20)):
            self.assertEqual([lv(n).buff_stats.get(stat, 0) for n in (level - 1, level)],
                             [0, amount])

    def setup(self, level=1, strategy="aggressive", hp=10 ** 6, mp=10 ** 6):
        c = Character("Ann", attributes={"STR": 30, "INT": 0, "DEX": 0, "VIT": 0,
                                         "AGI": 0, "LUK": 0}, strategy=strategy,
                      arts_levels={"spear": 5})
        c.equip(Weapon("Spear", "spear", attack=10))
        c.skill_uses[self.NAME] = get_skill(self.NAME).uses_needed(level) if level > 1 else 0
        b = Battle([(c, (2, 3), None, None)], [(Enemy("Ogre", {"hp": hp}), (1, 3))], Dice())
        ann = [u for u in b.units if u.character is c][0]
        ann.mp = mp
        b.cycles = 1
        skill = [s for s in ann.usable_skills() if s.name == self.NAME][0]
        return b, ann, [u for u in b.units if u.enemy is not None][0], skill

    def cast(self, b, ann, skill):
        from rpg.battle import Plan
        return b.execute(ann, Plan(skill, ann.tile, []))

    def test_stats_duration_and_refresh(self):
        b, ann, ogre, skill = self.setup(20)
        before = ann.stats()
        self.assertEqual(self.cast(b, ann, skill), 0)
        gained = lambda: dict((s, ann.stats().get(s, 0) - before.get(s, 0))
                              for s in skill.buff_stats)
        self.assertEqual(gained(), skill.buff_stats)
        b.cycles = 4                                  # 3 full Cycles after Cycle 1
        self.assertEqual(gained(), skill.buff_stats)
        self.cast(b, ann, skill)                      # refresh: no stacking
        self.assertEqual(gained(), skill.buff_stats)
        b.cycles = 7
        self.assertTrue(ann.has_buff(self.NAME))
        b.cycles = 8
        self.assertEqual(set(gained().values()), {0})

    def test_movement_right_away_and_no_meter(self):
        b, ann, ogre, skill = self.setup(20)
        ann.movement.left, ann.meter.fill = 2, 0
        self.cast(b, ann, skill)
        self.assertEqual((ann.movement.left, ann.meter.fill), (3, 0))
        self.cast(b, ann, skill)                      # a refresh gives neither
        self.assertEqual((ann.movement.left, ann.meter.fill), (3, 0))

    def test_skills_fill_the_meter_while_active(self):
        b, ann, ogre, skill = self.setup(15)
        self.cast(b, ann, skill)
        plan = [p for p in b.plans(ann) if p.skill is not None and p.skill.name == "Puncture"][0]
        ann.meter.fill = 0
        b.execute(ann, plan)
        self.assertEqual(ann.meter.fill, 1)

    def test_eva_never_passes_the_cap(self):
        b, ann, ogre, skill = self.setup(10)
        ann.stat_mods["evasion"] = 45                 # e.g. Stealth
        self.cast(b, ann, skill)
        self.assertEqual(ann.stats()["evasion"], ann.stats()["evasion_cap"])
        ann.stat_mods["evasion_cap"] = 100
        ann.stat_mods["evasion"] = 200
        self.assertEqual(ann.stats()["evasion"], 95)

    def test_strategies(self):
        for strategy, casts in (("aggressive", True), ("focus", True), ("kiting", True),
                                ("turtle", False), ("guardian", False), ("support", False)):
            b, ann, ogre, skill = self.setup(1, strategy)
            plan = b.decide(ann)
            self.assertEqual(plan is not None and plan.skill is not None
                             and plan.skill.name == self.NAME, casts, strategy)
        b, ann, ogre, skill = self.setup(1)
        self.cast(b, ann, skill)                      # already up
        self.assertNotEqual(getattr(b.decide(ann).skill, "name", None), self.NAME)
        b, ann, ogre, skill = self.setup(1, mp=29)    # 20 + Puncture's 10 = 30
        self.assertNotEqual(getattr(b.decide(ann).skill, "name", None), self.NAME)
        b, ann, ogre, skill = self.setup(1, hp=1)     # a kill comes first
        self.assertEqual(b.decide(ann).kills, 1)


class RapidThrustTest(unittest.TestCase):
    NAME = "Rapid Thrust"

    def test_numbers(self):
        s = get_skill(self.NAME)
        lv = s.at_level
        self.assertEqual((s.mp_cost, s.level, s.damage_percent), (30, 10, 70))
        self.assertEqual((lv(20).mp_cost, lv(20).damage_percent), (68, 70))
        self.assertEqual([lv(n).extra_attack_hits for n in (1, 3, 4, 8, 12, 16, 19, 20)],
                         [10, 10, 11, 12, 13, 14, 14, 15])
        self.assertEqual([lv(n).hit_break_max for n in (4, 5, 20)], [0, 5, 5])
        self.assertEqual([lv(n).dex_damage_percent for n in (9, 10)], [0, 10])
        self.assertEqual([lv(n).crit_per_extra_attack for n in (14, 15)], [0, 5])
        self.assertEqual([(lv(n).bleed_percent, lv(n).bleeding_crit_damage) for n in (19, 20)],
                         [(0, 0), (20, 50)])

    def setup(self, level=1, extra_attack=0, pdef=0, hp=10 ** 6, dex=0, roll=0.99,
              strategy="aggressive"):
        c = Character("Ann", attributes={"STR": 30, "INT": 0, "DEX": dex, "VIT": 0,
                                         "AGI": 0, "LUK": 0}, strategy=strategy,
                      arts_levels={"spear": 10})
        c.equip(Weapon("Spear", "spear", attack=70))
        if level > 1:
            c.skill_uses[self.NAME] = get_skill(self.NAME).uses_needed(level)
        b = Battle([(c, (2, 3), None, None),
                    (Character("Bob", strategy="turtle"), (4, 7), None, None)],
                   [(Enemy("Ogre", {"hp": hp, "physical_defense": pdef}), (1, 3))],
                   type("D", (), {"random": lambda self: roll})())
        ann = [u for u in b.units if u.character is c][0]
        ann.mp = 10 ** 6
        ann.stat_mods["extra_attack"] = extra_attack - ann.stats()["extra_attack"]
        return b, ann, [u for u in b.units if u.enemy is not None][0]

    def plan(self, b, ann):
        return [p for p in b.plans(ann) if p.skill is not None and p.skill.name == self.NAME][0]

    def test_hits_follow_extra_attack_up_to_the_cap(self):
        for level, ea, hits in ((1, 0, 1), (1, 4, 4), (1, 30, 10), (20, 30, 15)):
            b, ann, ogre = self.setup(level, ea)
            self.assertEqual(self.plan(b, ann).skill.hit_count, hits)
        b, ann, ogre = self.setup(1, 4)
        fill = ann.meter.fill
        plan = self.plan(b, ann)
        b.execute(ann, plan)
        self.assertEqual(ogre.max_hp - ogre.hp, 4 * 70)            # 4 x 70% of 100
        self.assertEqual(plan.hits[0][1], 4 * 70)
        self.assertEqual(ann.meter.fill, fill)

    def test_quickening_adds_hits(self):
        b, ann, ogre = self.setup(1, 4)
        ann.buffs["Quickening (Spear)"] = ({"extra_attack": 2}, 99)
        self.assertEqual(self.plan(b, ann).skill.hit_count, 6)

    def test_armor_break_helps_the_next_hits(self):
        b, ann, ogre = self.setup(5, 4, pdef=20)
        plan = self.plan(b, ann)
        b.execute(ann, plan)
        self.assertEqual(ogre.max_hp - ogre.hp, 50 + 55 + 60 + 65)
        self.assertEqual(plan.hits[0][1], 50 + 55 + 60 + 65)
        self.assertEqual(ogre.armor_broken, 20)

    def test_dex_is_part_of_the_hit(self):
        b, ann, ogre = self.setup(10, 1, pdef=30, dex=100)
        patk = ann.stats()["physical_damage"]
        b.execute(ann, self.plan(b, ann))
        self.assertEqual(ogre.max_hp - ogre.hp, patk * 70 // 100 + 10 - 30)

    def test_crit_uses_all_extra_attack_and_staggers_add_up(self):
        b, ann, ogre = self.setup(15, 20, roll=0.5)
        skill = self.plan(b, ann).skill
        self.assertEqual(skill.crit_rate_bonus, 100)                # 20, not the cap of 13
        b.execute(ann, self.plan(b, ann))
        self.assertEqual(ogre.movement.staggered, 13)

    def test_bleeding_targets_take_more_crit_damage(self):
        b, ann, ogre = self.setup(20, 20, roll=0.5)
        plan = self.plan(b, ann)
        average = b.ranking_damage(ann, plan)
        b.execute(ann, plan)
        first, later = 70, 105                                      # it bleeds after the 1st
        self.assertEqual(ogre.max_hp - ogre.hp, first + 14 * later)
        self.assertEqual(ogre.bleed // 100, (first + 14 * later) * 20 // 100)
        self.assertAlmostEqual(average, first + 14 * later, delta=30)
        b, ann, ogre = self.setup(20, 20, roll=0.5)
        ogre.bleed = 100                                            # any Bleed counts
        self.assertEqual(b.crit_damage_on(ann, ogre, self.plan(b, ann).skill), 50)
        self.assertEqual(b.crit_damage_on(ann, ogre), 0)            # only for this skill

    def test_strategies(self):
        b, ann, ogre = self.setup(1, 10, strategy="focus")
        ann.buffs["Quickening (Spear)"] = ({}, 99)                  # cast first otherwise
        self.assertEqual(b.decide(ann).skill.name, self.NAME)
        for strategy in ("guardian", "turtle", "support"):
            b, ann, ogre = self.setup(20, 20, strategy=strategy)
            self.assertNotEqual(getattr(b.decide(ann).skill, "name", None), self.NAME)


class PierceTheHeavensTest(unittest.TestCase):
    NAME = "Pierce the Heavens"

    def test_numbers(self):
        s = get_skill(self.NAME)
        lv = s.at_level
        self.assertEqual((s.mp_cost, s.level, s.damage_percent, s.stance_max), (45, 15, 1000, 5))
        self.assertEqual((lv(20).mp_cost, lv(20).damage_percent), (102, 1570))
        self.assertEqual([lv(n).bleed_percent for n in (4, 5)], [0, 20])
        self.assertEqual([lv(n).defense_ignore_percent for n in (9, 10, 19, 20)],
                         [0, 50, 50, 100])
        self.assertEqual([lv(n).undodgeable for n in (14, 15)], [False, True])

    def setup(self, level=1, hps=0, strategy="aggressive", hp=10 ** 7, pdef=0, mastery=15,
              eva=0, roll=0.99):
        c = Character("Ann", attributes={"STR": 30, "INT": 0, "DEX": 0, "VIT": 0,
                                         "AGI": 0, "LUK": 0}, strategy=strategy,
                      arts_levels={"spear": mastery})
        c.equip(Weapon("Spear", "spear", attack=70))
        if level > 1:
            c.skill_uses[self.NAME] = get_skill(self.NAME).uses_needed(level)
        b = Battle([(c, (2, 3), None, None),
                    (Character("Bob", strategy="turtle"), (4, 7), None, None)],
                   [(Enemy("Ogre", {"hp": hp, "physical_defense": pdef, "evasion": eva}), (1, 3))],
                   type("D", (), {"random": lambda self: roll})())
        ann = [u for u in b.units if u.character is c][0]
        ann.mp, ann.hps = 10 ** 6, hps
        ann.buffs["Quickening (Spear)"] = ({}, 99)
        return b, ann, [u for u in b.units if u.enemy is not None][0]

    def use(self, b, ann, ogre):
        from rpg.battle import Plan
        skill = [s for s in ann.usable_skills() if s.name == self.NAME][0]
        return b.execute(ann, Plan(skill, ann.tile, [], ogre, hits=[(ogre, 1)]))

    def test_one_hit_for_every_stack_and_uses_them_all(self):
        for hps in (1, 3, 5):
            b, ann, ogre = self.setup(hps=hps, pdef=100)
            self.use(b, ann, ogre)
            self.assertEqual(ogre.max_hp - ogre.hp, 1000 * hps - 100)
            self.assertEqual(ann.hps, 0)
            self.assertNotIn(self.NAME, [s.name for s in ann.usable_skills()])

    def test_stacks_come_from_meter_fills(self):
        b, ann, ogre = self.setup()
        ann.meter.fill = 0
        self.assertEqual((ann.fill_meter(9), ann.hps), (0, 0))
        self.assertEqual((ann.fill_meter(21), ann.hps), (3, 3))
        ann.fill_meter(50)
        self.assertEqual(ann.hps, 5)
        b, ann, ogre = self.setup(mastery=14)                 # not unlocked yet
        ann.fill_meter(30)
        self.assertEqual(ann.hps, 0)

    def test_basic_attack_fills_and_its_own_fill_is_kept(self):
        b, ann, ogre = self.setup()
        ann.stat_mods["extra_attack"] = 10 - ann.stats()["extra_attack"]
        basic = [p for p in b.plans(ann) if p.is_basic][0]
        self.assertEqual((b.execute(ann, basic), ann.hps), (1, 1))
        ann.stat_mods["skill_extra_attack"] = 10
        self.use(b, ann, ogre)
        self.assertEqual(ann.hps, 1)                          # for the next action

    def test_level_bonuses(self):
        b, ann, ogre = self.setup(20, 1, pdef=500, eva=95, roll=0.5)
        ann.stat_mods["crit_rate"] = -100
        self.use(b, ann, ogre)                                # no evading, no PDEF
        self.assertEqual(ogre.max_hp - ogre.hp, 1570)
        self.assertEqual(ogre.bleed // 100, 314)
        b, ann, ogre = self.setup(1, 5, eva=95, roll=0.5)     # evaded: still used up
        self.use(b, ann, ogre)
        self.assertEqual((ogre.hp, ann.hps), (ogre.max_hp, 0))

    def test_strategies(self):
        uses = lambda *a, **k: self.uses(*a, **k)
        for strategy in ("aggressive", "focus"):
            self.assertFalse(uses(strategy, 4))
            self.assertTrue(uses(strategy, 5))
            self.assertTrue(uses(strategy, 2, hp=2000))       # only this kills
        for strategy in ("kiting", "support"):
            self.assertFalse(uses(strategy, 5))
            self.assertTrue(uses(strategy, 5, hp=2000))
        for strategy in ("guardian", "turtle"):
            self.assertFalse(uses(strategy, 5))
            self.assertFalse(uses(strategy, 5, hp=2000))

    def test_no_overkill_when_something_else_kills(self):
        for strategy in ("aggressive", "focus", "kiting", "support"):
            self.assertFalse(self.uses(strategy, 5, hp=50))

    def test_reserves_mp_from_the_start(self):
        for strategy in ("aggressive", "focus"):
            b, ann, ogre = self.setup(1, 0, strategy)
            ann.mp = 54                                       # Pierce costs 45
            for ann.hps in (0, 1):
                self.assertIsNone(b.decide(ann).skill)
            ann.mp = 45 + 30                                  # enough for both
            self.assertIsNotNone(b.decide(ann).skill)
            ann.mp = 44                                       # can't pay for it anyway
            self.assertIsNotNone(b.decide(ann).skill)

    def test_reserve_overrides(self):
        def skill_used(hp, extra_attack=0):
            b, ann, ogre = self.setup(1, 1, hp=hp)
            ann.stat_mods["extra_attack"] = extra_attack - ann.stats()["extra_attack"]
            ann.meter.fill = 0
            ann.mp = 54
            return b.decide(ann).skill is not None
        self.assertTrue(skill_used(150))                      # the skill kills
        self.assertTrue(skill_used(1500))                     # 5000 on 1500 = overkill
        self.assertFalse(skill_used(4000))
        # Other skills kill sooner than the HPS would fill: spend freely.
        # Spear Throw (160, 12 MP) x 11 kills 1700; 4 HPS take 40 / EA attacks.
        for extra_attack, spends in ((2, True), (10, False)):
            b, ann, ogre = self.setup(1, 1, hp=1700)
            ann.stat_mods["extra_attack"] = extra_attack - ann.stats()["extra_attack"]
            ann.meter.fill, ann.mp = 0, 135
            plans = [p for p in b._plans_from(ann, ann.tile, [], [ogre], None,
                     [s for s in ann.usable_skills() if s.name == "Spear Throw"], ann.tile)]
            self.assertEqual(bool(self.kept(b, ann, plans)), spends)

    def kept(self, b, ann, plans):
        from rpg import battle
        saved, battle.STANCE_OVERKILL = battle.STANCE_OVERKILL, 10     # not that rule
        try:
            ann.character.skill_mp_cost = lambda s: 130 if s.name == self.NAME else 12
            return [p for p in b.keep_reserve(ann, plans) if not p.is_basic]
        finally:
            battle.STANCE_OVERKILL = saved

    def test_quickening_leaves_the_reserve(self):
        for mp, casts in ((65, True), (64, False)):           # 20 + Pierce's 45
            b, ann, ogre = self.setup(1, 0)
            ann.buffs, ann.mp = {}, mp
            self.assertEqual(b.buff_plan(ann) is not None, casts)

    def uses(self, strategy, hps, **kw):
        b, ann, ogre = self.setup(1, hps, strategy, **kw)
        return getattr(b.decide(ann).skill, "name", None) == self.NAME


class SpearDanceTest(unittest.TestCase):
    NAME = "Irene's Divine Spear Dance"

    def test_numbers(self):
        s = get_skill(self.NAME)
        lv = s.at_level
        self.assertEqual((s.level, s.divine, s.favour_min, s.favour_max), (20, True, 10, 20))
        self.assertEqual([lv(n).mp_cost for n in (1, 2, 19, 20)], [70, 80, 250, 320])
        self.assertEqual([lv(n).favour_rate for n in (9, 10, 19, 20)], [1, 2, 2, 3])
        self.assertEqual(sum(p[0] for p in s.dance), 45)
        self.assertEqual(sum(p[0] * p[1] for p in s.dance), 10450)
        ignore = lambda n: [p[2] for p in lv(n).dance[:6]]
        self.assertEqual(ignore(1), [0, 0, 0, 50, 0, 100])
        self.assertEqual(ignore(5), [0, 0, 0, 100, 0, 100])
        self.assertEqual(ignore(10), [0, 0, 0, 100, 100, 100])
        self.assertEqual(ignore(15), [100] * 6)
        self.assertEqual([lv(n).always_crit for n in (19, 20)], [False, True])

    def setup(self, level=1, favour=20, strategy="aggressive", hp=10 ** 6, pdef=0, mastery=20,
              eva=0, roll=0.99, ally_hp=None, boss=False):
        c = Character("Ann", attributes={"STR": 30, "INT": 0, "DEX": 0, "VIT": 0,
                                         "AGI": 0, "LUK": 0}, strategy=strategy,
                      arts_levels={"spear": mastery})
        c.equip(Weapon("Spear", "spear", attack=70))
        if level > 1:
            c.skill_uses[self.NAME] = get_skill(self.NAME).uses_needed(level)
        c.irene_favour = favour
        b = Battle([(c, (2, 3), None, None),
                    (Character("Bob", strategy="turtle"), (4, 7), None, None)],
                   [(Enemy("Ogre", {"hp": hp, "physical_defense": pdef, "evasion": eva},
                           boss=boss), (1, 3))],
                   type("D", (), {"random": lambda self: roll})())
        ann, bob = [u for u in b.units if u.character is not None]
        ann.mp = 10 ** 6
        ann.buffs["Quickening (Spear)"] = ({}, 99)
        bob.hp = ally_hp or bob.max_hp
        return b, ann, [u for u in b.units if u.enemy is not None][0]

    def use(self, b, ann, ogre):
        from rpg.battle import Plan
        skill = [s for s in ann.usable_skills() if s.name == self.NAME][0]
        plan = Plan(skill, ann.tile, [], ogre, hits=[(ogre, b.dance_estimate(ann, ogre, skill))])
        b.execute(ann, plan)
        return plan

    def test_favour_gates_and_pays(self):
        b, ann, ogre = self.setup(favour=9)
        names = lambda: [s.name for s in ann.usable_skills()]
        self.assertNotIn(self.NAME, names())
        ann.character.irene_favour, ann.mp = 10, 100
        self.use(b, ann, ogre)
        self.assertEqual((ann.mp, ann.character.irene_favour), (30, 0))
        ann.character.irene_favour = 20
        self.assertNotIn(self.NAME, names())                  # Divine: once per floor
        b, ann, ogre = self.setup(favour=20)
        ann.mp = 0
        self.use(b, ann, ogre)
        self.assertEqual((ann.mp, ann.character.irene_favour), (0, 0))

    def test_favour_from_fills(self):
        for level, gained in ((1, 2), (10, 4), (20, 6)):
            b, ann, ogre = self.setup(level, 0)
            ann.meter.fill, ann.hps = 0, 5                    # full HPS: Favour still grows
            ann.fill_meter(20)
            self.assertEqual((ann.character.irene_favour, ann.hps), (gained, 5))
            ann.fill_meter(500)
            self.assertEqual(ann.character.irene_favour, 20)
        b, ann, ogre = self.setup(favour=0, mastery=19)       # not unlocked yet
        ann.fill_meter(20)
        self.assertEqual((ann.character.irene_favour, ann.hps), (0, 2))

    def test_damage_by_part(self):
        # 100 PATK, 50 PDEF.
        for level, dealt in ((1, 10450 - 15 * 50 - 5 * 25 - 5 * 50),
                             (5, 10450 - 15 * 50 - 5 * 50), (10, 10450 - 15 * 50),
                             (15, 10450)):
            b, ann, ogre = self.setup(level, pdef=50)
            plan = self.use(b, ann, ogre)
            self.assertEqual(ogre.max_hp - ogre.hp, dealt)
            self.assertEqual(plan.total_damage, dealt)

    def test_evasion_and_level_20(self):
        b, ann, ogre = self.setup(1, eva=95, roll=0.5)
        ann.stat_mods["crit_rate"] = -100
        self.use(b, ann, ogre)                                # hits 1-20 evaded
        self.assertEqual(ogre.max_hp - ogre.hp, 5 * 300 + 5 * 350 + 15 * 200)
        b, ann, ogre = self.setup(20, eva=95, roll=0.5)
        ann.stat_mods["crit_rate"] = -100
        plan = self.use(b, ann, ogre)
        self.assertEqual(ogre.max_hp - ogre.hp, plan.total_damage)
        self.assertGreaterEqual(plan.total_damage, 10450)
        self.assertEqual(ogre.movement.staggered, 45)

    def uses(self, *args, **kw):
        b, ann, ogre = self.setup(*args, **kw)
        return getattr(getattr(b.decide(ann), "skill", None), "name", None) == self.NAME

    def test_strategies(self):
        for strategy in ("aggressive", "focus", "kiting", "support", "turtle"):
            self.assertTrue(self.uses(1, 20, strategy), strategy)
            self.assertFalse(self.uses(1, 19, strategy), strategy)
            self.assertFalse(self.uses(1, 20, strategy, hp=3000), strategy)   # overkill
        self.assertFalse(self.uses(1, 20, "guardian", boss=True))
        self.assertTrue(self.uses(1, 20, "guardian", boss=True, ally_hp=1))
        self.assertFalse(self.uses(1, 19, "guardian", boss=True, ally_hp=1))

    def test_early_save(self):
        # 10-19 Favour: only when it kills an enemy about to kill an ally.
        for strategy, saves in (("aggressive", True), ("focus", True), ("kiting", True),
                                ("support", True), ("guardian", True), ("turtle", False)):
            for favour, ally_hp, hp, casts in ((10, 1, 9000, saves), (9, 1, 9000, False),
                                               (19, None, 9000, False), (10, 1, 20000, False)):
                b, ann, ogre = self.setup(1, favour, strategy, hp=hp, ally_hp=ally_hp)
                ogre.stat_mods["physical_damage"] = 500
                ann.mp = 100
                plan = b.decide(ann)
                self.assertEqual(getattr(getattr(plan, "skill", None), "name", None) == self.NAME,
                                 casts, (strategy, favour, ally_hp, hp))
        b, ann, ogre = self.setup(1, 10, hp=9000, ally_hp=1)
        ogre.stat_mods["physical_damage"], ann.mp = 500, 69          # can't pay 70 MP
        self.assertNotEqual(getattr(b.decide(ann).skill, "name", None), self.NAME)

    def test_favour_lasts_the_run(self):
        c = Character("Ann", arts_levels={"spear": 20})
        c.irene_favour = 7
        Battle([(c, (2, 3), None, None)], [(Enemy("Ogre", {"hp": 10}), (1, 3))], Dice())
        self.assertEqual(c.irene_favour, 7)


class SkillReviewTest(unittest.TestCase):
    """Bugs from the skill review (2026-12-22)."""

    def setup(self, name, level=20, pdef=0, rng=None):
        import random
        s = get_skill(name)
        c = Character("Ann", attributes={"STR": 30, "INT": 0, "DEX": 0, "VIT": 0,
                                         "AGI": 0, "LUK": 0}, arts_levels={s.weapon_type: 20})
        c.equip(Weapon("W", s.weapon_type, attack=70))
        c.irene_favour = 20
        c.skill_uses[name] = s.uses_needed(level)
        b = Battle([(c, (2, 3), None, None)],
                   [(Enemy("Ogre", {"hp": 10 ** 8, "physical_defense": pdef}), (1, 3))],
                   rng or random.Random(1))
        ann, ogre = b.units
        ann.mp, ann.hps, b.cycles = 10 ** 6, 5, 1
        ann.stat_mods.update(extra_attack=10, crit_rate=50 - ann.stats()["crit_rate"],
                             crit_damage=100 - ann.stats()["crit_damage"])
        plan = [p for p in b.plans(ann, tiles={ann.tile}, divine_only=s.divine)
                if p.skill is not None and p.skill.name == name][0]
        return b, ann, ogre, plan

    def test_crit_average_counts_the_armor_break_between_hits(self):
        # Against high PDEF the 1st hit deals 1: its crit isn't the average's.
        import random
        for name in ("Rapid Thrust", "Sword Combo", "Cyclone"):
            b, ann, ogre, plan = self.setup(name, pdef=90)
            ranked, real = b.ranking_damage(ann, plan), 0
            for seed in range(60):
                b, ann, ogre, plan = self.setup(name, pdef=90, rng=random.Random(seed))
                b.execute(ann, plan)
                real += (ogre.max_hp - ogre.hp) / 60.0
            self.assertLess(abs(ranked / real - 1), 0.15, name)

    def test_a_dead_user_stops_attacking(self):
        for name in ("Rapid Thrust", "Sword Combo", "Cyclone", "Irene's Divine Spear Dance",
                     "Varusa's Divine Arts"):
            b, ann, ogre, plan = self.setup(name)
            hits, real = [], b.damage

            def damage(attacker, target, *args, **kw):
                result = real(attacker, target, *args, **kw)
                if target is ogre:
                    hits.append(1)
                    ann.hp = 0                                # e.g. Thorns
                return result
            b.damage = damage
            b.execute(ann, plan)
            self.assertEqual(len(hits), 1, name)


class ParryExtraAttackTest(unittest.TestCase):
    def test_the_counterattack_adds_skill_extra_attack(self):
        c = Character("Ann", attributes={"STR": 30, "INT": 0, "DEX": 0, "VIT": 0,
                                         "AGI": 0, "LUK": 0})
        c.equip(Weapon("Sword", "sword", attack=10))
        b = Battle([(c, (2, 3), None, None)], [(Enemy("Ogre", {"hp": 10 ** 6}), (1, 3))], Dice())
        ann, ogre = b.units
        ann.meter.fill = 0
        ann.stat_mods["skill_extra_attack"] = 4
        b.strike(ogre, ann, None, "Basic Attack", dodgeable=False, amount=1)
        self.assertEqual(ann.meter.fill, 0)                   # no stance: nothing
        ann.parry = get_skill("Parry")
        b.strike(ogre, ann, None, "Basic Attack", dodgeable=False, amount=1)
        self.assertLess(ogre.hp, ogre.max_hp)
        self.assertEqual(ann.meter.fill, 4)
        ann.meter.fill = 8                                    # pays out at the next gain
        ann.parry = get_skill("Parry")
        b.strike(ogre, ann, None, "Basic Attack", dodgeable=False, amount=1)
        self.assertEqual((ann.meter.fill, ann.fill_meter(0), ann.meter.fill), (12, 1, 2))
