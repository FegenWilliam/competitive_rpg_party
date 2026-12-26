"""Water spells (designer's, from 2026-12-23)."""
import random
import unittest

from rpg.battle import Battle, Plan
from rpg.character import Character
from rpg.combat import Enemy
from rpg.equipment import Subweapon, Weapon
from rpg.skills import SKILLS


class PushTest(unittest.TestCase):
    def setup(self, level=1, foes=((0, 3),), strategy="aggressive", mdef=0, tile=(2, 3),
              friend=None, hp=10 ** 6, innate=None):
        c = Character("Mia", attributes={"INT": 50}, strategy=strategy,
                      arts_levels={"water magic": 1})
        c.equip(Weapon("Staff", "staff", attack=100, element="water", innate_spell=innate))
        c.skill_uses["Push"] = SKILLS["Push"].uses_needed(level)
        party = [(c, tile, None, None)]
        if friend:
            party.append((Character("Bo"), friend, None, None))
        b = Battle(party, [(Enemy("Ogre", {"hp": hp, "magical_defense": mdef, "movement": 0}), t)
                           for t in foes], random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        b.units[0].mp = b.units[0].max_mp = 5000
        self.matk = b.units[0].stats()["magical_damage"]
        return b, b.units[0], b.units[len(party):]

    def push(self, b, m, foe, name="Push"):
        """Cast it from where it stands; the damage and what the plan expected."""
        plan = [p for p in b.plans(m, tiles={m.tile}) if p.skill is not None
                and p.skill.name == name and p.target is foe][0]
        before = foe.hp
        b.execute(m, plan)
        return before - foe.hp, dict((u.uid, d) for u, d in plan.hits)[foe.uid]

    def test_numbers(self):
        for level, mp, pct, tiles in ((1, 15, 120, 1), (15, 43, 176, 2), (20, 53, 196, 2)):
            skill = SKILLS["Push"].at_level(level)
            self.assertEqual((skill.mp_cost, skill.damage_percent, skill.knockback),
                             (mp, pct, tiles))

    def test_direction_comes_from_the_caster(self):
        for foe, end in (((1, 3), (0, 3)), ((2, 4), (2, 5)), ((2, 2), (2, 1)), ((3, 3), (4, 3)),
                         ((1, 4), (0, 4))):
            b, m, (ogre,) = self.setup(foes=(foe,))
            skill = m.character.leveled_skill("Push")
            b.execute(m, Plan(skill, m.tile, [], ogre, hits=[(ogre, 1)]))
            self.assertEqual(ogre.tile, end)

    def test_an_evaded_push_does_not_push(self):
        b, m, (ogre,) = self.setup(5, foes=((1, 3),))
        b.evades = lambda *a, **k: True
        b.execute(m, Plan(m.character.leveled_skill("Push"), m.tile, [], ogre, hits=[(ogre, 1)]))
        self.assertEqual((ogre.tile, ogre.waterlogged), ((1, 3), False))

    def test_waterlogged_per_tile_short(self):
        for distance, foe, short in ((1, (0, 3), 1), (2, (0, 3), 2), (2, (1, 3), 1),
                                     (1, (1, 3), 0), (10, (0, 3), 10)):
            b, m, (ogre,) = self.setup(foes=(foe,), mdef=10)
            b.push(m, ogre, m.tile, distance)
            self.assertEqual(ogre.hp, 10 ** 6)               # not Waterlogged: nothing
            b, m, (ogre,) = self.setup(foes=(foe,), mdef=10)
            ogre.waterlogged = True
            b.push(m, ogre, m.tile, distance)
            self.assertEqual(10 ** 6 - ogre.hp,
                             self.matk * 80 * short // 100 - 10 if short else 0)
            self.assertTrue(ogre.waterlogged)                # not used up
        b, m, (ogre, behind) = self.setup(foes=((1, 3), (0, 3)))
        ogre.waterlogged = True
        b.push(m, ogre, m.tile, 1)                           # into a unit, which is fine
        self.assertEqual((10 ** 6 - ogre.hp, behind.hp), (self.matk * 80 // 100, 10 ** 6))

    def test_unmovable_takes_it_in_full(self):
        b, m, (ogre,) = self.setup(foes=((1, 3),))
        b.has_gear_effect = lambda unit, name: unit is ogre and name == "unmovable"
        ogre.waterlogged = True
        b.push(m, ogre, m.tile, 1)
        self.assertEqual((ogre.tile, 10 ** 6 - ogre.hp), ((1, 3), self.matk * 80 // 100))

    def test_gains(self):
        # (level, already Waterlogged): damage in % of MATK, at the wall
        for level, wet, pct, wall in ((4, False, 132, 0), (5, False, 136, 0), (5, True, 136, 80),
                                      (10, False, 156, 0), (10, True, 156 * 1.5, 80),
                                      (15, True, 176 * 1.5, 160), (20, False, 196 * 1.5, 160)):
            b, m, (ogre,) = self.setup(level)
            ogre.waterlogged = wet
            dealt, expected = self.push(b, m, ogre)
            self.assertAlmostEqual(dealt, self.matk * (pct + wall) / 100., delta=2)
            self.assertEqual(expected, dealt)
            self.assertEqual(ogre.waterlogged, level >= 5)
            b.cycle_end_debuffs()
            self.assertFalse(ogre.waterlogged)

    def test_water_quiver(self):
        c = Character("Ann", attributes={"DEX": 50})
        c.equip(Weapon("Bow", "bow", attack=50))
        c.equip(Subweapon("Quiver", "quiver", element="water"))
        b = Battle([(c, (4, 3), None, None)], [(Enemy("Ogre", {"hp": 10 ** 6}), (0, 4))],
                   random.Random(1))
        b.evades = lambda *a, **k: False
        ann, ogre = b.units
        ogre.waterlogged = True
        for crit in (False, True):
            before = ogre.hp
            b.strike(ann, ogre, None, "Basic Attack", amount=5, crit=crit)
            self.assertEqual(before - ogre.hp > 5, crit)

    def test_purify_and_strategies(self):
        b, m, foes = self.setup(5)
        m.waterlogged = True
        self.assertIn("waterlogged", b.debuffs(m))
        b.purify(m)
        self.assertFalse(m.waterlogged)
        for strategy, uses in (("aggressive", True), ("focus", True), ("guardian", True),
                               ("turtle", False), ("support", False)):
            b, m, foes = self.setup(20, strategy=strategy, friend=(4, 5))
            plan = b.decide(m)
            self.assertEqual(plan is not None and plan.skill is not None
                             and plan.skill.name == "Push", uses, strategy)


class WaterBallTest(unittest.TestCase):
    def setup(self, level=1, foes=((1, 3),), strategy="aggressive", hp=10 ** 6, tile=(3, 3),
              friend=None, affinity=False):
        c = Character("Mia", attributes={"INT": 50}, strategy=strategy,
                      arts_levels={"water magic": 5})
        c.equip(Weapon("Staff", "staff", attack=100, element="water"))
        c.skill_uses["Water Ball"] = SKILLS["Water Ball"].uses_needed(level)
        party = [(c, tile, None, None)]
        if friend:
            party.append((Character("Bo"), friend, None, None))
        b = Battle(party, [(Enemy("Ogre", {"hp": hp, "magical_defense": 0, "movement": 0}), t) for t in foes],
                   random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        b.cycles = 1
        b.units[0].mp = b.units[0].max_mp = 5000
        self.matk = b.units[0].stats()["magical_damage"]
        return b, b.units[0], b.units[len(party):]

    def plan(self, b, m, center):
        return [p for p in b.plans(m, tiles={m.tile}) if p.skill is not None
                and p.skill.name == "Water Ball" and p.center == center][0]

    def test_numbers(self):
        for level, mp, pct in ((1, 30, 140), (20, 87, 216)):
            skill = SKILLS["Water Ball"].at_level(level)
            self.assertEqual((skill.mp_cost, skill.damage_percent), (mp, pct))

    def test_everyone_goes_straight_out(self):
        ring = [(r, c) for r in (1, 2, 3) for c in (2, 3, 4) if (r, c) != (2, 3)]
        b, m, foes = self.setup(foes=ring, tile=(4, 0))
        b.execute(m, Plan(m.character.leveled_skill("Water Ball"), m.tile, [], foes[0],
                          center=(2, 3), hits=[(f, 1) for f in foes]))
        self.assertEqual([f.tile for f in foes],
                         [(2 + 2 * (r - 2), 3 + 2 * (c - 3)) for r, c in ring])

    def test_center_goes_two_tiles_any_way(self):
        ends = set()
        for i in range(8):
            b, m, (ogre,) = self.setup(foes=((2, 3),), tile=(4, 0))
            b.rng.random = lambda i=i: (i + 0.5) / 8
            b.execute(m, Plan(m.character.leveled_skill("Water Ball"), m.tile, [], ogre,
                              center=(2, 3), hits=[(ogre, 1)]))
            ends.add(ogre.tile)
        self.assertEqual(ends, set((2 + 2 * r, 3 + 2 * c) for r in (-1, 0, 1)
                                   for c in (-1, 0, 1) if r or c))

    def test_outer_first_and_evaded_stays(self):
        b, m, (mid, left) = self.setup(foes=((2, 3), (2, 2)), tile=(4, 0))
        b.rng.random = lambda: 3.5 / 8                      # to the left
        hit = Plan(m.character.leveled_skill("Water Ball"), m.tile, [], mid,
                   center=(2, 3), hits=[(mid, 1), (left, 1)])
        b.execute(m, hit)
        self.assertEqual((left.tile, mid.tile), ((2, 1), (2, 2)))
        b, m, (mid, left) = self.setup(20, foes=((2, 3), (2, 2)), tile=(4, 0))
        b.evades = lambda *a, **k: True
        hit.skill, hit.hits, hit.target = m.character.leveled_skill("Water Ball"), \
            [(mid, 1), (left, 1)], mid
        b.execute(m, hit)
        self.assertEqual((left.tile, mid.tile, mid.stunned, mid.waterlogged,
                          left.movement.staggered), ((2, 2), (2, 3), 0, False, 0))

    def test_gains(self):
        for level, pct, center, stagger, wet, stun in (
                (4, 152, 1, 0, False, 0), (5, 156, 1, 1, False, 0), (10, 176, 1, 1, True, 0),
                (15, 196, 2, 1, True, 0), (20, 216, 2, 1, True, 1)):
            b, m, (mid, left) = self.setup(level, foes=((2, 3), (2, 2)), tile=(4, 3))
            plan = self.plan(b, m, (2, 3))
            expected = dict((u.uid, d) for u, d in plan.hits)
            b.execute(m, plan)
            for foe, times in ((mid, center), (left, 1)):
                self.assertEqual(10 ** 6 - foe.hp, self.matk * pct * times // 100)
                self.assertEqual(expected[foe.uid], 10 ** 6 - foe.hp)
                self.assertEqual((foe.movement.staggered, foe.waterlogged), (stagger, wet))
            self.assertEqual((mid.stunned, left.stunned), (stun, 0))

    def test_walls(self):
        # a corner enemy at the top wall: 1 tile short, sure
        b, m, (ogre,) = self.setup(foes=((0, 2),))
        ogre.waterlogged = True
        plan = self.plan(b, m, (1, 3))
        expected = plan.hits[0][1]
        b.execute(m, plan)
        self.assertEqual(ogre.tile, (0, 2))
        self.assertEqual(10 ** 6 - ogre.hp, expected)
        self.assertEqual(expected, self.matk * 140 // 100 + self.matk * 80 // 100)
        # the center in the top row: 3 of 8 directions are 2 short
        b, m, (ogre,) = self.setup(foes=((0, 3),), tile=(2, 2))
        ogre.waterlogged = True
        plan = self.plan(b, m, (0, 3))
        self.assertEqual(plan.walls[ogre.uid], self.matk * 160 // 100 * 3 // 8)
        # luck isn't a sure kill
        b, m, (ogre,) = self.setup(foes=((0, 3),), tile=(2, 2), hp=self.matk * 150 // 100)
        ogre.waterlogged = True
        self.assertEqual(self.plan(b, m, (0, 3)).kills, 0)

    def test_strategies(self):
        for strategy, level, uses in (("aggressive", 1, True), ("focus", 1, True),
                                      ("guardian", 1, True), ("turtle", 1, False),
                                      ("support", 1, False)):
            b, m, _ = self.setup(level, foes=((1, 3), (1, 4)), strategy=strategy, friend=(4, 5))
            plan = b.decide(m)
            self.assertEqual(plan is not None and plan.skill is not None
                             and plan.skill.name == "Water Ball", uses, strategy)

    def test_focus_puts_it_in_the_center(self):
        b, m, (ogre,) = self.setup(15, foes=((1, 3),), strategy="focus")
        self.assertEqual(b.decide(m).center, ogre.tile)

    def test_guardian_never_pushes_closer(self):
        b, m, foes = self.setup(20, foes=((1, 3), (1, 4)), strategy="guardian", friend=(4, 5))
        plan = b.decide(m)
        self.assertEqual(plan.skill.name, "Water Ball")
        self.assertFalse(b.pushes_closer(m, plan))
        self.assertEqual(plan.target.tile, plan.center)      # and Stuns
        self.assertTrue(b.pushes_closer(m, Plan(plan.skill, m.tile, [], foes[0], center=(0, 3),
                                                hits=[(f, 1) for f in foes])))


class WaterJetTest(unittest.TestCase):
    def setup(self, level=1, foe=(1, 3), strategy="aggressive", hp=10 ** 6, friend=None, mdef=0):
        c = Character("Mia", attributes={"INT": 50}, strategy=strategy,
                      arts_levels={"water magic": 10})
        c.equip(Weapon("Staff", "staff", attack=100, element="water"))
        c.skill_uses["Water Jet"] = SKILLS["Water Jet"].uses_needed(level)
        party = [(c, (2, 3), None, None)]
        if friend:
            party.append((Character("Bo"), friend, None, None))
        b = Battle(party, [(Enemy("Ogre", {"hp": hp, "magical_defense": mdef, "movement": 0}), foe)],
                   random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        b.units[0].mp = b.units[0].max_mp = 5000
        self.matk = b.units[0].stats()["magical_damage"]
        return b, b.units[0], b.units[-1]

    def cast(self, b, m, ogre):
        plan = [p for p in b.plans(m, tiles={m.tile}) if p.skill is not None
                and p.skill.name == "Water Jet"][0]
        before = ogre.hp
        b.execute(m, plan)
        return before - ogre.hp, plan.hits[0][1]

    def test_numbers(self):
        for level, mp, pct, hits in ((1, 45, 200, 2), (15, 87, 312, 3), (20, 102, 352, 3)):
            skill = SKILLS["Water Jet"].at_level(level)
            self.assertEqual((skill.mp_cost, skill.damage_min, skill.damage_max, skill.hit_count),
                             (mp, pct, pct, hits))

    def test_hits_pushes_and_walls(self):
        # (level, from, already Waterlogged): % of MATK, where it ends up
        for level, foe, wet, pct, end in (
                (1, (1, 3), False, 400, (0, 3)), (1, (0, 3), True, 400 + 160, (0, 3)),
                (5, (2, 4), False, 464, (2, 6)), (5, (1, 3), False, 464 + 80, (0, 3)),
                (5, (0, 3), False, 464 + 80, (0, 3)), (15, (0, 3), False, 936 + 160, (0, 3)),
                (20, (0, 3), False, 1056 + 240, (0, 3)), (20, (0, 3), True, 1056 + 360, (0, 3))):
            b, m, ogre = self.setup(level, foe)
            ogre.waterlogged = wet
            dealt, expected = self.cast(b, m, ogre)
            self.assertEqual((dealt, expected), (self.matk * pct // 100,) * 2, (level, foe, wet))
            self.assertEqual((ogre.tile, ogre.waterlogged), (end, wet or level >= 5))
        b, m, ogre = self.setup(20, (0, 3), mdef=10)         # 3 hits and 2 pushes
        dealt, expected = self.cast(b, m, ogre)
        self.assertEqual((dealt, expected), (self.matk * 1296 // 100 - 50,) * 2)

    def test_evasion(self):
        # the evasion rolls it makes: does each hit land?
        for level, rolls, hits in ((9, [False, True], 1), (10, [False, True], 2),
                                   (15, [False, True, True], 3), (15, [True, False, True], 1),
                                   (15, [True, True, False], 1)):
            b, m, ogre = self.setup(level, (0, 3))
            left, pushes = list(rolls), []
            b.evades = lambda *a, **k: left.pop(0)
            real = b.push
            b.push = lambda *a, **k: pushes.append(1) or real(*a, **k)
            self.cast(b, m, ogre)
            self.assertEqual(len(pushes), hits, (level, rolls))

    def test_water_affinity_each_push(self):
        b, m, ogre = self.setup(15)
        m.character.perk_flag = lambda name: name == "water_affinity"
        self.cast(b, m, ogre)
        self.assertEqual(ogre.movement.staggered, 3)

    def test_strategies(self):
        for strategy, uses in (("aggressive", True), ("focus", True), ("guardian", True),
                               ("turtle", False), ("support", False)):
            b, m, _ = self.setup(strategy=strategy, friend=(4, 5))
            plan = b.decide(m)
            self.assertEqual(plan is not None and plan.skill is not None
                             and plan.skill.knockback > 0, uses, strategy)


class SummonOceanTest(unittest.TestCase):
    def setup(self, level=1, foes=((0, 3),), strategy="aggressive", hp=10 ** 6, mdef=0,
              tile=(2, 3), **other):
        c = Character("Mia", attributes={"INT": 50}, strategy=strategy,
                      arts_levels={"water magic": 15})
        c.equip(Weapon("Staff", "staff", attack=100, element="water"))
        for name, at in [("Summon Ocean", level)] + [(k.replace("_", " "), v)
                                                     for k, v in other.items()]:
            c.skill_uses[name] = SKILLS[name].uses_needed(at)
        b = Battle([(c, tile, None, None), (Character("Bo"), (4, 5), None, None)],
                   [(Enemy("Ogre", {"hp": hp, "magical_defense": mdef, "movement": 4}), t)
                    for t in foes], random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        b.cycles = 1
        b.units[0].mp = b.units[0].max_mp = 5000
        self.matk = b.units[0].stats()["magical_damage"]
        return b, b.units[0], b.units[1], b.units[2:]

    def cast(self, b, m):
        b.execute(m, Plan(m.character.leveled_skill("Summon Ocean"), m.tile, []))

    def use(self, b, m, name, foe):
        plan = [p for p in b.plans(m, tiles={m.tile}) if p.skill is not None
                and p.skill.name == name and p.target is foe
                and p.center in (None, foe.tile)][0]
        before = foe.hp
        b.execute(m, plan)
        return before - foe.hp, dict((u.uid, d) for u, d in plan.hits)[foe.uid]

    def test_debuffs_movement_and_duration(self):
        b, m, bo, (ogre,) = self.setup(4)
        before = bo.stats()["movement"]
        self.cast(b, m)
        for cycle in (1, 2, 3):
            b.cycles = cycle
            self.assertEqual((ogre.waterlogged, ogre.sluggish, ogre.disoriented,
                              bo.stats()["movement"]), (True, True, False, before + 1))
            self.assertIn("drowning", b.debuffs(ogre))
            b.cycle_end_debuffs()
        self.assertEqual((ogre.waterlogged, ogre.sluggish, bo.stats()["movement"], b.oceans),
                         (False, False, before, {}))
        self.assertEqual(b.debuffs(ogre), [])
        b, m, bo, (ogre,) = self.setup(5)
        self.cast(b, m)
        self.assertEqual((ogre.disoriented, m.disoriented), (True, False))

    def test_drowning(self):
        for mdef, each in ((0, 10000), (100, 9900), (20000, 500)):   # at least 5%
            b, m, bo, (ogre,) = self.setup(mdef=mdef)
            self.cast(b, m)
            self.assertEqual(10 ** 6 - ogre.hp, each)
            m.hp = 0                                         # goes on if the caster dies
            b.drown("ally")
            self.assertEqual(10 ** 6 - ogre.hp, 2 * each)

    def test_two_oceans_do_not_add_up(self):
        b, m, bo, (ogre,) = self.setup()
        self.cast(b, m)
        b.oceans[bo.uid] = b.oceans[m.uid]
        ogre.hp = 10 ** 6
        b.drown("ally")
        self.assertEqual((10 ** 6 - ogre.hp, b.ocean_value("ally", "ocean_movement")), (10000, 1))

    def test_knockback(self):
        for level, more in ((9, 0), (10, 1)):
            b, m, _, (ogre,) = self.setup(level, foes=((2, 4),))
            self.cast(b, m)
            self.use(b, m, "Push", ogre)
            self.assertEqual(ogre.tile, (2, 5 + more))
        b, m, _, (ogre, mid) = self.setup(10, foes=((2, 5), (2, 4)), tile=(4, 3))
        self.cast(b, m)
        b.rng.random = lambda: 3.5 / 8                       # the center one goes left
        b.execute(m, Plan(m.character.leveled_skill("Water Ball"), m.tile, [], mid,
                          center=(2, 4), hits=[(mid, 1), (ogre, 1)]))
        self.assertEqual((ogre.tile, mid.tile), ((2, 7), (2, 1)))

    def test_waterlogged_takes_the_highest(self):
        for level, jet, pct in ((14, 1, 80), (15, 1, 100), (15, 20, 120)):
            b, m, _, (ogre,) = self.setup(level, Water_Jet=jet)
            self.cast(b, m)
            skill = m.character.leveled_skill("Water Jet")
            self.assertEqual(sum(b.waterlogged_ticks(m, ogre, 2, skill.waterlogged_percent)),
                             self.matk * pct * 2 // 100)

    def test_water_spells_hit_harder(self):
        # Push 10 and its +50%: they add up; the wall damage isn't raised
        for level, boost, tiles in ((19, 150, 2), (20, 200, 2)):
            b, m, _, (ogre,) = self.setup(level, Push=10)
            self.cast(b, m)
            dealt, expected = self.use(b, m, "Push", ogre)
            self.assertEqual(dealt, self.matk * 156 // 100 * boost // 100 + self.matk * tiles)
            self.assertEqual(expected, dealt)
        b, m, _, (ogre,) = self.setup(20, Water_Jet=20)      # the big combo
        self.cast(b, m)
        dealt, expected = self.use(b, m, "Water Jet", ogre)
        self.assertEqual((dealt, expected), (self.matk * (352 * 3 * 3 // 2 + 720) // 100,) * 2)

    def test_strategies(self):
        def casts(b, m):
            plan = b.decide(m)
            return plan is not None and plan.skill is not None and plan.skill.ocean_cycles > 0
        for strategy, uses in (("aggressive", True), ("focus", True), ("guardian", True),
                               ("support", True), ("kiting", True), ("turtle", False)):
            b, m, _, _ = self.setup(strategy=strategy)
            self.assertEqual(casts(b, m), uses, strategy)
            self.cast(b, m)                                  # not while it's up
            self.assertFalse(casts(b, m), strategy)
            b, m, _, _ = self.setup(strategy=strategy, hp=500)       # over soon
            self.assertFalse(casts(b, m), strategy)
        for mp, uses in ((84, False), (85, True)):           # and a Push after it
            b, m, _, _ = self.setup()
            m.mp = mp
            self.assertEqual(casts(b, m), uses)


class PrimordialLauncherTest(unittest.TestCase):
    NAME = "Rana's Aquatic Primordial Launcher"

    def mia(self, level=1, strategy="aggressive"):
        c = Character("Mia", attributes={"INT": 50, "VIT": 100}, strategy=strategy,
                      arts_levels={"water magic": 20})
        c.equip(Weapon("Staff", "staff", attack=100, element="water"))
        c.skill_uses[self.NAME] = SKILLS[self.NAME].uses_needed(level)
        return c

    def setup(self, level=1, strategy="aggressive", hps=(10 ** 6, 5000), boss=True, atk=1, mp=5000):
        b = Battle([(self.mia(level, strategy), (4, 0), None, None),
                    (Character("Bo", attributes={"VIT": 50}), (3, 3), None, None)],
                   [(Enemy("Ogre", {"hp": h, "physical_damage": atk, "movement": 0},
                           boss=boss and i == 0), (0, 3 + i)) for i, h in enumerate(hps)],
                   random.Random(1))
        b.cycles = 1
        m = b.units[0]
        m.max_mp = max(mp, 5000)
        m.mp = mp
        return b, m, b.units[1], b.units[2:]

    def cast(self, b, m):
        b.execute(m, Plan(m.character.leveled_skill(self.NAME), m.tile, []))

    def test_numbers(self):
        for level, mp, taken, cycles in ((1, 400, 300, 3), (5, 480, 200, 3), (10, 580, 50, 3),
                                         (15, 680, -50, 3), (20, 780, -50, 2)):
            skill = SKILLS[self.NAME].at_level(level)
            self.assertEqual((skill.mp_cost, skill.charge_taken, skill.charge_cycles),
                             (mp, taken, cycles))

    def test_fires_at_cycle_end_on_the_most_hp(self):
        for level, last in ((1, 3), (20, 2)):
            b, m, _, (boss, small) = self.setup(level)
            self.cast(b, m)
            for cycle in range(1, last):
                b.cycles = cycle
                self.assertFalse(b.launch())
                self.assertTrue(boss.alive)
            b.cycles = last
            self.assertTrue(b.launch())
            self.assertEqual((boss.alive, small.alive, m.charge), (False, True, None))

    def test_only_death_or_immunity_stops_it(self):
        b, m, _, (boss, small) = self.setup()
        boss.enemy.launch_immune = True
        self.cast(b, m)
        b.stun(m, 1)
        b.cycles = 3
        b.launch()
        self.assertEqual((boss.alive, small.alive), (True, False))
        b, m, _, (boss, small) = self.setup()
        self.cast(b, m)
        m.hp = 0
        b.cycles = 3
        self.assertFalse(b.launch())
        self.assertTrue(boss.alive)

    def test_damage_taken_from_everything(self):
        for level, taken in ((1, 400), (5, 300), (10, 150), (15, 50)):
            b, m, _, (boss, _) = self.setup(level)
            self.cast(b, m)
            for source in ("Basic Attack", "Burn"):
                before = m.hp
                b.damage(boss, m, 20, source)
                self.assertEqual(before - m.hp, 20 * taken // 100)

    def test_no_turn_no_block_no_evasion(self):
        b, m, _, _ = self.setup()
        m.stats = lambda weapon=None: {"evasion": 100, "block_chance": 100, "block_reduction": 50,
                                       "movement": 5}
        self.assertTrue(b.evades(m) and b.block(m))
        del m.stats
        self.cast(b, m)
        m.stats = lambda weapon=None: {"evasion": 100, "block_chance": 100, "block_reduction": 50,
                                       "movement": 5}
        self.assertFalse(b.evades(m) or b.block(m))
        b.decide = lambda unit: self.fail("it has no turn")
        b.take_turn(m)

    def test_who_casts_it(self):
        def casts(b, m):
            plan = b.decide(m)
            return plan is not None and plan.skill is not None and plan.skill.name == self.NAME
        for strategy, level, uses in (("aggressive", 1, True), ("focus", 1, True),
                                      ("kiting", 1, True), ("guardian", 14, False),
                                      ("guardian", 15, True), ("support", 14, False),
                                      ("support", 15, True), ("turtle", 20, False)):
            self.assertEqual(casts(*self.setup(level, strategy)[:2]), uses, (strategy, level))
        self.assertFalse(casts(*self.setup(boss=False)[:2]))     # the boss room only
        self.assertFalse(casts(*self.setup(hps=(100,))[:2]))     # the party wins first
        b, m, _, (boss, _) = self.setup(atk=1000)
        boss.lock = m
        self.assertFalse(casts(b, m))                            # it wouldn't survive

    def test_keeps_mp_for_it(self):
        for save, mp, spells in ((True, 420, False), (True, 450, True), (True, 300, True),
                                 (False, 420, True)):
            b, m, _, _ = self.setup(boss=False, mp=mp)
            self.assertTrue(m.character.save_launcher_mp)    # on unless switched off
            m.character.save_launcher_mp = save
            again = Character.from_dict(m.character.to_dict())
            self.assertEqual(again.save_launcher_mp, save)
            m.tile = (2, 3)
            found = any(p.skill is not None and not p.is_basic and p.skill.mp_cost > 20
                        for p in b.plans(m, tiles={m.tile}))
            self.assertEqual(found, spells, (save, mp))

    def test_guardian_protects_the_caster(self):
        g = Character("Gus", strategy="guardian")
        b = Battle([(self.mia(), (4, 0), None, None),
                    (Character("Bo"), (4, 7), 1, None), (g, (4, 3), None, None)],
                   [(Enemy("Ogre", {"hp": 10 ** 6, "movement": 4}, boss=True), (0, 3))],
                   random.Random(1))
        b.cycles = 1
        mia, gus = b.units[0], b.units[2]
        mia.charge = (SKILLS[self.NAME], 3)
        gus.movement.start_turn(5)
        plan = b.decide(gus)
        self.assertLess(abs(plan.tile[1] - 0), abs(plan.tile[1] - 7))

    def test_real_battle(self):
        b, m, _, (boss, _) = self.setup()
        b.cycles = 0
        result = b.run()
        self.assertEqual(result.winner, "ally")
        self.assertFalse(boss.alive)
        self.assertGreaterEqual(result.cycles, 3)


class TidalWaveTest(unittest.TestCase):
    """Every enemy, each pushed 2-3 tiles."""
    setup = PushTest.setup

    def wave(self, level=1, foes=((1, 3),), seed=1, **kw):
        b, m, ogres = self.setup(foes=foes, innate="Tidal Wave", **kw)
        m.character.skill_uses["Tidal Wave"] = SKILLS["Tidal Wave"].uses_needed(level)
        b.rng = random.Random(seed)
        plan = [p for p in b.plans(m) if p.skill is not None and p.skill.name == "Tidal Wave"][0]
        return b, m, ogres, plan

    def test_skill_gains(self):
        for level, mp, pct, push, dis, shatter, slug in (
                (1, 40, 250, 2, False, 0, False), (5, 52, 282, 2, True, 0, False),
                (10, 67, 322, 2, True, 30, False), (15, 82, 362, 2, True, 30, True),
                (20, 97, 402, 3, True, 30, True)):
            s = SKILLS["Tidal Wave"].at_level(level)
            self.assertEqual((s.mp_cost, s.damage_percent, s.knockback, bool(s.landed_disorient),
                              s.after_shatter, bool(s.landed_sluggish)),
                             (mp, pct, push, dis, shatter, slug))

    def test_pushes_every_enemy_somewhere_else(self):
        seen, sizes = set(), {1: set(), 20: set()}
        for level in (1, 20):
            for seed in range(60):
                b, m, (a, far), plan = self.wave(level, ((2, 4), (0, 0)), seed, tile=(4, 7))
                home, hp = a.tile, a.hp
                b.execute(m, plan)
                self.assertTrue(a.waterlogged and far.waterlogged)
                self.assertLess(far.hp, 10 ** 6)
                dr, dc = a.tile[0] - home[0], a.tile[1] - home[1]
                size = max(abs(dr), abs(dc))
                short = round((hp - a.hp - self.matk * plan.skill.damage_percent / 100.)
                              / (self.matk * .8))
                sizes[level].add(size + short)
                if size:
                    seen.add(((dr > 0) - (dr < 0), (dc > 0) - (dc < 0)))
        self.assertEqual(sizes, {1: {2, 3}, 20: {3, 4}})
        self.assertEqual(len(seen), 8)

    def test_debuffs_come_after_the_pushes(self):
        # In a corner with MDEF 30: the Shatter doesn't help the wall damage.
        b, m, (ogre,), plan = self.wave(20, ((0, 0),), mdef=30)
        b.has_gear_effect = lambda unit, name: unit is ogre and name == "unmovable"
        b.execute(m, plan)
        dealt = 10 ** 6 - ogre.hp
        spell = self.matk * 402 // 100 - 30
        self.assertIn(dealt - spell, [self.matk * 80 * n // 100 - 30 for n in (3, 4)])
        self.assertEqual((ogre.disoriented, ogre.shattered, ogre.sluggish), (True, 30, True))

    def test_an_evaded_hit_does_nothing_else(self):
        b, m, (ogre,), plan = self.wave(20)
        b.evades = lambda *a, **k: True
        b.execute(m, plan)
        self.assertEqual((ogre.tile, ogre.hp, b.debuffs(ogre)), ((1, 3), 10 ** 6, []))

    def test_estimate_is_the_average_and_never_a_lucky_kill(self):
        total = 0
        for seed in range(400):
            b, m, (ogre,), plan = self.wave(1, ((1, 3),), seed)
            b.execute(m, plan)
            total += 10 ** 6 - ogre.hp
        self.assertAlmostEqual(plan.hits[0][1] / (total / 400.), 1, delta=.08)
        b, m, (ogre,), plan = self.wave(1, ((1, 3),), hp=self.matk * 250 // 100 + 5)
        self.assertEqual(plan.kills, 0)


if __name__ == "__main__":
    unittest.main()
