"""Fire staff skills: Fireball, Scorch."""
import random
import unittest

from rpg.battle import Battle, Plan
from rpg.character import Character
from rpg.combat import Enemy
from rpg.equipment import Weapon
from rpg.skills import SKILLS, spells


class FireballTest(unittest.TestCase):
    def setup(self, level=1, strategy="aggressive", hp=10 ** 6, mdef=0, foe=None, mages=1):
        def mage(name):
            c = Character(name, attributes={"INT": 50}, strategy=strategy)
            c.equip(Weapon("Staff", "staff", attack=100, element="fire"))
            c.skill_uses["Fireball"] = SKILLS["Fireball"].uses_needed(level)
            return c
        stats = {"hp": hp, "magical_defense": mdef, "movement": 0}
        b = Battle([(mage("M%d" % i), (4, 3 + i), None, None) for i in range(mages)],
                   [(foe or Enemy("Ogre", stats), (2, 3))], random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        for u in b.units[:mages]:
            u.mp = u.max_mp = 1000
        return b, b.units[0], b.units[-1]

    def cast(self, b, unit, target):
        skill = [s for s in unit.usable_skills() if s.name == "Fireball"][0]
        before = target.hp
        b.execute(unit, Plan(skill, unit.tile, [], target, hits=[(target, 0)]))
        return before - target.hp

    def test_numbers_and_unlock(self):
        self.assertEqual(spells("fire"), ["Fireball"])
        self.assertEqual(spells("fire", 5), ["Burning Ground", "Fireball"])
        for level, mp, pct in ((1, 15, 130), (20, 53, 206)):
            skill = SKILLS["Fireball"].at_level(level)
            self.assertEqual((skill.mp_cost, skill.damage_percent), (mp, pct))

    def test_burn_25_from_level_5(self):
        for level, pct in ((4, 20), (5, 25)):
            b, m, ogre = self.setup(level)
            dealt = self.cast(b, m, ogre)
            self.assertEqual(b.burn.start_turn(ogre.uid), dealt * pct // 100)

    def test_highest_burn_wins(self):
        for level in (1, 5):
            b, m, ogre = self.setup(level)
            m.character.perk_flag = lambda name: name == "fire_affinity"
            dealt = self.cast(b, m, ogre)
            self.assertEqual(b.burn.start_turn(ogre.uid), dealt * 25 // 100)

    def test_scorch_boosts_the_burn_then_ends(self):
        b, m, ogre = self.setup(10)
        first = self.cast(b, m, ogre)
        self.assertEqual(ogre.scorched, 1)
        before = ogre.hp
        b.take_turn(ogre)
        self.assertEqual(before - ogre.hp, first * 25 // 100 * 125 // 100)
        self.assertEqual(ogre.scorched, 0)
        self.assertEqual(self.cast(b, m, ogre), first)      # a lone mage: gone again

    def test_second_mage_and_the_20_percent(self):
        for level, factor in ((10, 1.25), (15, 1.5)):
            b, m, ogre = self.setup(level, mages=2)
            first = self.cast(b, m, ogre)                    # not on its own hit
            self.assertAlmostEqual(self.cast(b, b.units[1], ogre) / float(first), factor, 1)

    def test_only_fire_damage(self):
        b, m, ogre = self.setup(10)
        bolt = b.hit_amount(m, ogre, SKILLS["Bolt"])
        ogre.scorched = 1
        self.assertEqual(b.hit_amount(m, ogre, SKILLS["Bolt"]), bolt)

    def test_longer_scorch_stays(self):
        b, m, ogre = self.setup(20)
        self.cast(b, m, ogre)
        self.assertEqual(ogre.scorched, 2)
        b.execute(m, Plan(SKILLS["Fireball"].at_level(10), m.tile, [], ogre, hits=[(ogre, 0)]))
        self.assertEqual(ogre.scorched, 2)
        b.take_turn(ogre)
        self.assertEqual(ogre.scorched, 1)
        ogre.stunned = 1                                    # a stunned turn counts
        b.take_turn(ogre)
        self.assertEqual(ogre.scorched, 0)

    def test_purify(self):
        b, m, ogre = self.setup(10)
        self.cast(b, m, ogre)
        self.assertIn("scorch", b.debuffs(ogre))
        b.purify(ogre)
        self.assertEqual(ogre.scorched, 0)

    def test_burn_estimate_is_what_burns(self):
        for level in (1, 5, 10, 20):
            b, m, ogre = self.setup(level, mdef=30)
            skill = [s for s in m.usable_skills() if s.name == "Fireball"][0]
            guess = b.burn_estimate(m, ogre, skill, b.hit_amount(m, ogre, skill))
            self.cast(b, m, ogre)
            before = ogre.hp
            b.take_turn(ogre)
            self.assertEqual(before - ogre.hp, guess)

    def test_who_uses_it(self):
        for strategy, uses in (("aggressive", True), ("focus", True), ("turtle", False),
                               ("support", False), ("kiting", False)):
            b, m, _ = self.setup(1, strategy=strategy)
            plan = b.decide(m)
            self.assertEqual(plan.skill is not None and plan.skill.name == "Fireball",
                             uses, strategy)


class BurningGroundTest(unittest.TestCase):
    NAME = "Burning Ground"

    def setup(self, level=1, foes=((2, 3),), movement=0, hp=10 ** 6, strategy="aggressive"):
        c = Character("Mia", attributes={"INT": 50}, strategy=strategy,
                      arts_levels={"fire magic": 5})
        c.equip(Weapon("Staff", "staff", attack=100, element="fire"))
        c.skill_uses[self.NAME] = SKILLS[self.NAME].uses_needed(level)
        b = Battle([(c, (4, 3), None, None)],
                   [(Enemy("Ogre", {"hp": hp, "movement": movement}), t) for t in foes],
                   random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        b.units[0].mp = b.units[0].max_mp = 2000
        return b, b.units[0], b.units[1:]

    def cast(self, b, unit, target, extra=None):
        skill = [s for s in unit.usable_skills() if s.name == self.NAME][0]
        hits = [(o, 0) for o in b.opponents(unit) if o is target or o.tile == extra]
        before = target.hp
        b.execute(unit, Plan(skill, unit.tile, [], target, hits=hits, extra_tile=extra))
        return before - target.hp

    def test_numbers(self):
        for level, mp, pct in ((1, 25, 120), (20, 82, 215)):
            skill = SKILLS[self.NAME].at_level(level)
            self.assertEqual((skill.mp_cost, skill.damage_percent), (mp, pct))

    def test_five_more_hits_and_never_evaded(self):
        b, m, (ogre,) = self.setup()
        first = self.cast(b, m, ogre)
        b.evades = lambda *a, **k: True
        for left in (4, 3, 2, 1, 0, 0):
            b.ground_ticks()
            self.assertEqual(b.grounds[(2, 3)].left if b.grounds else 0, left)
        self.assertEqual(10 ** 6 - ogre.hp, 6 * first)

    def test_only_enemies_standing_on_it(self):
        b, m, (ogre,) = self.setup()
        self.cast(b, m, ogre)
        before, mine = ogre.hp, m.hp
        ogre.tile, m.tile = (1, 3), (2, 3)
        b.ground_ticks()
        self.assertEqual((ogre.hp, m.hp), (before, mine))

    def test_damage_locked_at_the_cast_even_if_the_caster_dies(self):
        b, m, (ogre,) = self.setup()
        first = self.cast(b, m, ogre)
        m.stat_mods["magical_damage"] = -50
        m.hp = 0
        before = ogre.hp
        b.ground_ticks()
        self.assertEqual(before - ogre.hp, first)
        self.assertNotIn("stats", m.__dict__)

    def test_shatter_scorch_and_burn_on_a_ground_hit(self):
        b, m, (ogre,) = self.setup(20)
        first = self.cast(b, m, ogre)
        self.assertEqual(ogre.shattered, 20)
        b.burn.start_turn(ogre.uid)
        ogre.scorched = 1
        before = ogre.hp
        b.ground_ticks()
        dealt = before - ogre.hp
        self.assertGreater(dealt, first * 1.6)              # x1.3 x1.25, Shatter 20
        self.assertEqual(ogre.shattered, 40)
        self.assertEqual(b.burn.start_turn(ogre.uid), dealt * 50 // 100)

    def test_second_tile_from_15(self):
        b, m, (x, y) = self.setup(15, foes=((2, 3), (2, 4)))
        plan = [p for p in b.plans(m) if p.skill and p.skill.name == self.NAME
                and p.target is x][0]
        self.assertEqual(plan.extra_tile, (2, 4))
        b.execute(m, plan)
        self.assertLess(y.hp, 10 ** 6)
        self.assertEqual(sorted(b.grounds), [(2, 3), (2, 4)])
        b, m, (x,) = self.setup(15)                         # nobody there: a way out
        plan = [p for p in b.plans(m) if p.skill and p.skill.name == self.NAME][0]
        self.assertEqual(plan.extra_tile, (3, 3))

    def test_recast_replaces(self):
        b, m, (ogre,) = self.setup()
        self.cast(b, m, ogre)
        b.ground_ticks()
        self.cast(b, m, ogre)
        self.assertEqual([g.left for g in b.grounds.values()], [5])

    def test_enemies_step_off(self):
        for roll, off in ((0.0, True), (0.99, False)):      # notices it or not
            b, m, (ogre,) = self.setup(movement=2, foes=((3, 3),))
            self.cast(b, m, ogre)
            b.rng.random = lambda: roll
            b.take_turn(ogre)
            self.assertEqual(ogre.tile not in b.grounds, off)
            self.assertLess(m.hp, m.max_hp)                 # and still attacks

    def test_used_on_a_target_that_cannot_leave(self):
        for movement, uses in ((0, True), (3, False)):
            b, m, _ = self.setup(movement=movement)
            self.assertEqual(b.decide(m).skill.name == self.NAME, uses)
        b, m, (ogre,) = self.setup()
        b.execute(m, b.decide(m))
        self.assertNotEqual(b.decide(m).skill.name, self.NAME)   # still burning

    def test_a_ground_kill_ends_the_battle(self):
        b, m, (ogre,) = self.setup()
        self.cast(b, m, ogre)
        ogre.hp = 1
        self.assertEqual(b.run().cycles, 1)
        self.assertFalse(ogre.alive)


class BlackFlameTest(BurningGroundTest):
    """Burning Ground's rules (all its tests), but it lasts all battle."""
    NAME = "Black Flame"

    def setup(self, *args, **kw):
        b, m, foes = super(BlackFlameTest, self).setup(*args, **kw)
        m.character.equip(Weapon("Staff", "staff", attack=100, element="fire",
                                 innate_spell="Black Flame"))
        m.stats_changed()
        return b, m, foes

    def test_numbers(self):
        for level, mp, pct in ((1, 50, 230), (10, 86, 275), (20, 126, 325)):
            skill = SKILLS[self.NAME].at_level(level)
            self.assertEqual((skill.mp_cost, skill.damage_percent), (mp, pct))

    def test_five_more_hits_and_never_evaded(self):
        b, m, (ogre,) = self.setup()
        first = self.cast(b, m, ogre)
        b.evades = lambda *a, **k: True
        for _ in range(30):                           # never goes out
            b.ground_ticks()
        self.assertEqual(10 ** 6 - ogre.hp, 31 * first)

    def test_recast_replaces(self):
        b, m, (ogre,) = self.setup()
        self.cast(b, m, ogre)
        old = b.grounds[(2, 3)]
        b.set_ground(m, SKILLS["Burning Ground"], [(2, 3)])   # not a weaker fire
        self.assertIs(b.grounds[(2, 3)], old)
        self.cast(b, m, ogre)
        self.assertIsNot(b.grounds[(2, 3)], old)

    def test_used_on_a_target_that_cannot_leave(self):
        for movement in (0, 3):                       # 230% is worth it either way
            b, m, (ogre,) = self.setup(movement=movement)
            b.execute(m, b.decide(m))
            self.assertIn((2, 3), b.grounds)
            self.assertNotEqual(b.decide(m).skill.name, self.NAME)   # still burning

    def test_only_until_the_battle_ends(self):
        b, m, (ogre,) = self.setup()
        self.cast(b, m, ogre)
        self.assertFalse(self.setup()[0].grounds)


class FireMeteorTest(unittest.TestCase):
    NAME = "Meteor"

    def setup(self, level, foes=((1, 2), (1, 3), (2, 4), (0, 7)), strategy="aggressive",
              mdef=10, hp=10 ** 6, friend=False):
        c = Character("Mia", attributes={"INT": 50}, strategy=strategy,
                      arts_levels={"fire magic": 10})
        c.equip(Weapon("Staff", "staff", attack=100, element="fire"))
        c.skill_uses[self.NAME] = SKILLS[self.NAME].uses_needed(level)
        party = [(c, (4, 3), None, None)]
        if friend:
            party.append((Character("Bo"), (4, 5), None, None))
        b = Battle(party, [(Enemy("Ogre", {"hp": hp, "magical_defense": mdef, "movement": 5}), t)
                           for t in foes], random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        b.units[0].mp = b.units[0].max_mp = 2000
        return b, b.units[0], b.units[len(party):]

    def plan(self, b, m):
        return max((p for p in b.plans(m, tiles={m.tile}) if p.skill is not None
                    and p.skill.name == self.NAME), key=lambda p: len(p.hits))

    def test_numbers_and_the_axe_one_is_another_skill(self):
        for level, mp, pct in ((1, 50, 250), (20, 145, 440)):
            skill = SKILLS[self.NAME].at_level(level)
            self.assertEqual((skill.mp_cost, skill.damage_percent), (mp, pct))
        self.assertEqual(SKILLS["Meteor Strike"].weapon_type, "axe")

    def test_area_stagger_and_burn(self):
        for level, stagger, burn in ((9, 0, 20), (10, 2, 20), (15, 2, 40)):
            b, m, foes = self.setup(level)
            b.execute(m, self.plan(b, m))
            self.assertEqual([u.hp < 10 ** 6 for u in foes], [True, True, True, False])
            for u in foes[:3]:
                self.assertEqual(u.movement.staggered, stagger)
                self.assertEqual(b.burn.start_turn(u.uid), (10 ** 6 - u.hp) * burn // 100)

    def test_bonus_damage_is_its_own_tick(self):
        b, m, foes = self.setup(20)
        skill = [s for s in m.usable_skills() if s.name == self.NAME][0]
        matk = m.stats()["magical_damage"]
        self.assertEqual(b.hit_ticks(m, foes[0], skill), [matk * 440 // 100 - 10, matk - 10])
        foes[0].scorched = 1                    # x1.5 is the skill's; Scorch is on both
        main, bonus = b.hit_ticks(m, foes[0], skill)
        self.assertEqual(bonus, matk * 125 // 100 - 10)
        self.assertAlmostEqual(main, matk * 4.4 * 1.5 * 1.25 - 10, delta=3)

    def test_who_uses_it(self):
        for strategy, level, uses in (("aggressive", 1, True), ("focus", 1, True),
                                      ("guardian", 9, False), ("guardian", 10, True),
                                      ("turtle", 10, False)):
            b, m, _ = self.setup(level, strategy=strategy, friend=True)
            plan = b.decide(m)
            self.assertEqual(plan.skill is not None and plan.skill.name == self.NAME, uses,
                             (strategy, level))


class VolcanoTest(unittest.TestCase):
    def setup(self, level=1, mastery=15, innate=None, mdef=0, element="fire"):
        c = Character("Mia", attributes={"INT": 50}, strategy="aggressive",
                      arts_levels={"fire magic": mastery})
        c.equip(Weapon("Staff", "staff", attack=100, element=element, innate_spell=innate))
        c.skill_uses["Volcano"] = SKILLS["Volcano"].uses_needed(level)
        b = Battle([(c, (4, 3), None, None)],
                   [(Enemy("Ogre", {"hp": 10 ** 6, "magical_defense": mdef, "movement": 0}), t)
                    for t in ((0, 0), (1, 3), (0, 7))], random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        b.units[0].mp = b.units[0].max_mp = 5000
        return b, b.units[0], b.units[1:]

    def cast(self, b, m):
        plan = [p for p in b.plans(m, tiles={m.tile}) if p.skill is not None
                and p.skill.name == "Volcano"][0]
        before = [u.hp for u in b.opponents(m)]
        b.execute(m, plan)
        return [x - u.hp for x, u in zip(before, b.opponents(m))]

    def test_numbers(self):
        for level, mp, pct in ((1, 100, 350), (20, 290, 635)):
            skill = SKILLS["Volcano"].at_level(level)
            self.assertEqual((skill.mp_cost, skill.damage_percent), (mp, pct))

    def test_learned_at_15_or_from_the_weapon(self):
        for mastery, innate, count in ((14, None, 0), (15, None, 1), (1, "Volcano", 1),
                                       (15, "Volcano", 1)):
            b, m, _ = self.setup(mastery=mastery, innate=innate)
            self.assertEqual(m.character.skills().count("Volcano"), count)
            self.assertEqual([s.name for s in m.usable_skills()].count("Volcano"), count)

    def test_innate_bonus_only_as_the_weapons_innate(self):
        for innate, factor in ((None, 1.0), ("Volcano", 1.3)):
            b, m, foes = self.setup(innate=innate)
            plain = b.hit_amount(m, foes[0], SKILLS["Volcano"])
            m.character.perk_total = lambda name: 30 if name == "innate_damage_percent" else 0
            self.assertAlmostEqual(b.hit_amount(m, foes[0], SKILLS["Volcano"]) / float(plain),
                                   factor, 1)

    def test_gains(self):
        for level, scorch, burn in ((4, 0, 20), (5, 1, 20), (10, 1, 60), (20, 3, 60)):
            b, m, foes = self.setup(level)
            dealt = self.cast(b, m)
            for u, d in zip(foes, dealt):
                self.assertEqual(u.scorched, scorch)
                self.assertEqual(b.burn.start_turn(u.uid), d * burn // 100)
        high = self.setup(15, mdef=100)            # ignores 25
        matk = high[1].stats()["magical_damage"]
        self.assertEqual(self.cast(*high[:2])[0], matk * 560 // 100 - 75)

    def test_a_lone_mage_keeps_scorch_at_20(self):
        b, m, foes = self.setup(20)
        first = self.cast(b, m)[0]
        b.take_turn(foes[0])
        self.assertEqual(foes[0].scorched, 2)
        self.assertAlmostEqual(self.cast(b, m)[0] / float(first), 1.5 * 1.25, 1)


class PrimordialFlameTest(unittest.TestCase):
    NAME = "Husna's Primordial Flame"

    def setup(self, level=1, foes=((2, 3),), hp=10 ** 7, mdef=0, boss=False,
              strategy="aggressive", fires=(), character=None, movement=0):
        c = character
        if c is None:
            c = Character("Mia", attributes={"INT": 50}, strategy=strategy,
                          arts_levels={"fire magic": 20})
            c.equip(Weapon("Staff", "staff", attack=100, element="fire"))
            c.skill_uses[self.NAME] = SKILLS[self.NAME].uses_needed(level)
        b = Battle([(c, (4, 3), None, None)],
                   [(Enemy("Ogre", {"hp": hp, "magical_defense": mdef, "movement": movement},
                           boss=boss), t) for t in foes], random.Random(1), fires=fires)
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        b.units[0].mp = b.units[0].max_mp = 5000
        return b, b.units[0], b.units[1:]

    def cast(self, b, m, target):
        skill = m.character.leveled_skill(self.NAME)
        b.execute(m, Plan(skill, m.tile, [], target, hits=[(target, 1)]))

    def test_numbers(self):
        for level, mp, pct in ((1, 150, 500), (19, 420, 950), (20, 450, 1000)):
            skill = SKILLS[self.NAME].at_level(level)
            self.assertEqual((skill.mp_cost, skill.damage_percent), (mp, pct))
            self.assertEqual(skill.flood_percent, 5000)

    def test_spreads_ticks_and_floods_once(self):
        b, m, (ogre, far) = self.setup(foes=((2, 3), (0, 7)))
        matk = m.stats()["magical_damage"]
        self.cast(b, m, ogre)
        self.assertEqual(10 ** 7 - ogre.hp, matk * 5)
        sizes = []
        for _ in range(3):
            b.spread_fire()
            sizes.append(len(b.grounds))
        self.assertEqual(sizes, [9, 25, 35])
        self.assertEqual(far.hp, 10 ** 7)
        before = ogre.hp
        b.ground_ticks()
        self.assertEqual(before - ogre.hp, matk * 250 // 100)
        self.assertEqual(len(b.grounds), 35)                # never runs out
        before = ogre.hp
        b.spread_fire()                                     # the 4th covers it all
        self.assertEqual((before - ogre.hp, 10 ** 7 - far.hp), (matk * 50, matk * 50))
        self.assertEqual(b.grounds, {})
        self.assertEqual(m.hp, m.max_hp)
        b.spread_fire()
        self.assertEqual(10 ** 7 - far.hp, matk * 50)

    def test_normal_burning_ground_gives_way(self):
        b, m, (ogre,) = self.setup()
        b.set_ground(m, SKILLS["Burning Ground"], [(0, 0), (2, 3)])
        self.cast(b, m, ogre)
        self.assertTrue(b.grounds[(2, 3)].primordial)
        b.set_ground(m, SKILLS["Burning Ground"], [(2, 3)])
        self.assertTrue(b.grounds[(2, 3)].primordial)
        for _ in range(4):
            b.spread_fire()
        self.assertEqual(b.grounds, {})

    def test_level_effects_on_the_ground_too(self):
        for level, scorch, barrierless in ((4, 0, False), (5, 1, False), (10, 1, True)):
            b, m, (ogre,) = self.setup(level)
            self.cast(b, m, ogre)
            self.assertEqual((ogre.scorched, bool(ogre.barrierless)), (scorch, barrierless))
            ogre.scorched, ogre.barrierless = 0, False
            b.ground_ticks()
            self.assertEqual((ogre.scorched, bool(ogre.barrierless)), (scorch, barrierless))
        b, m, (ogre,) = self.setup(15, mdef=10 ** 5)
        self.cast(b, m, ogre)
        self.assertEqual(10 ** 7 - ogre.hp, m.stats()["magical_damage"] * 850 // 100)

    def test_later_battles_from_20(self):
        for level in (19, 20):
            b, m, (ogre,) = self.setup(level)
            self.cast(b, m, ogre)
            self.assertEqual(m.character.primordial_fire is not None, level == 20)
        mia = m.character
        b, m, _ = self.setup(character=mia, fires=[mia])
        self.assertEqual(len(b.grounds), 1)
        self.assertNotIn(self.NAME, [s.name for s in m.usable_skills()])    # once per floor

    def test_a_dead_casters_fire_still_burns(self):
        b, m, (ogre,) = self.setup(20)
        self.cast(b, m, ogre)
        bo = Character("Bo", attributes={"STR": 1, "VIT": 10 ** 5}, strategy="turtle")
        b = Battle([(bo, (4, 3), None, None)],
                   [(Enemy("Ogre", {"hp": 5000, "movement": 0}), (0, 7))],
                   random.Random(1), fires=[m.character])
        self.assertEqual(b.run().winner, "ally")
        self.assertLessEqual(b.cycles, 10)

    def test_who_uses_it(self):
        for strategy, level, boss, hp, uses in (
                ("aggressive", 1, True, 10 ** 6, True), ("focus", 1, True, 10 ** 6, True),
                ("aggressive", 1, False, 10 ** 6, False), ("aggressive", 20, False, 10 ** 6, True),
                ("focus", 20, False, 10 ** 6, True), ("aggressive", 20, False, 10, False),
                ("aggressive", 1, True, 10, False), ("turtle", 20, True, 10 ** 6, False),
                ("guardian", 20, True, 10 ** 6, False)):
            b, m, _ = self.setup(level, hp=hp, boss=boss, strategy=strategy)
            plan = b.decide(m)
            self.assertEqual(plan is not None and plan.skill is not None
                             and plan.skill.name == self.NAME, uses, (strategy, level, boss, hp))

    def test_dungeon_floor(self):
        import rpg.dungeon as dungeon
        c = Character("Mia", attributes={"INT": 200, "VIT": 5000}, strategy="aggressive",
                      arts_levels={"fire magic": 20})
        c.equip(Weapon("Staff", "staff", attack=100, element="fire"))
        c.skill_uses[self.NAME] = SKILLS[self.NAME].uses_needed(20)
        seen, real = [], dungeon.Battle

        def spy(*args, **kw):
            seen.append((kw["floor"], len(kw["fires"])))
            return real(*args, **kw)

        dungeon.Battle = spy
        try:
            foe = Enemy("Ogre", {"hp": 1500, "physical_damage": 1, "movement": 4})
            run = dungeon.DungeonRun([c], dungeon.Dungeon(
                "Cave", 1, [foe], floors=2, lineup=lambda d, f, b, r: [foe]),
                rng=random.Random(1))
            run.mp["Mia"] = 450
            run.run()
        finally:
            dungeon.Battle = real
        self.assertEqual([n for f, n in seen if f == 1], [0, 1, 1, 1, 1])
        self.assertEqual([n for f, n in seen if f == 2][0], 0)     # over with the floor

    def test_full_battles(self):
        for seed in range(5):
            b, m, _ = self.setup(20, foes=((0, 2), (1, 5)), hp=60000, movement=4)
            b.rng.seed(seed)
            m.hp = m.max_hp = 10 ** 6
            self.assertEqual(b.run().winner, "ally")


if __name__ == "__main__":
    unittest.main()
