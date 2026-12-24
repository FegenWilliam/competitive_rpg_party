"""Earth spells (designer's, from 2026-12-23)."""
import random
import unittest

from rpg.battle import Battle, Plan
from rpg.character import Character
from rpg.combat import Enemy
from rpg.equipment import Weapon
from rpg.skills import SKILLS, SPELL, Skill


class ConcussionTest(unittest.TestCase):
    def setup(self, movement=4, **enemy):
        c = Character("Mia", attributes={"INT": 50})
        c.equip(Weapon("Staff", "staff", attack=100, element="earth"))
        b = Battle([(c, (2, 3), None, None)],
                   [(Enemy("Ogre", {"hp": 10 ** 6, "movement": movement}, **enemy), (0, 3))],
                   random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        b.cycles = 1
        return b, b.units[0], b.units[1]

    def test_stuns_only_when_stagger_takes_all_movement(self):
        # (Movement, Stagger, Sluggish): Stunned?
        for movement, stagger, sluggish, stunned in (
                (4, 3, False, False), (4, 4, False, True), (4, 9, False, True),
                (3, 3, False, True), (4, 3, True, True), (4, 2, True, False),
                (1, 0, True, False), (4, 0, False, False), (0, 2, False, False)):
            b, _, ogre = self.setup(movement)
            ogre.movement.stagger(stagger)
            ogre.sluggish = sluggish
            self.assertEqual(b.concuss(ogre), stunned, (movement, stagger, sluggish))
            self.assertEqual(ogre.stunned, int(stunned))
            self.assertEqual(ogre.movement.staggered, stagger)      # not used up

    def test_usual_stun_rules(self):
        b, _, ogre = self.setup()
        ogre.movement.stagger(4)
        self.assertTrue(b.concuss(ogre))
        b.take_turn(ogre)                                    # the Stunned turn
        for cycle, stunned in ((2, False), (3, True)):       # not in the Cycle right after
            b.cycles = cycle
            ogre.movement.staggered = 4
            self.assertEqual(b.concuss(ogre), stunned)
        b, _, ogre = self.setup(stun_immune=True)
        ogre.movement.stagger(4)
        self.assertFalse(b.concuss(ogre))

    def test_later_staggers_set_it_off_until_cycle_end(self):
        b, _, ogre = self.setup(1)
        self.assertFalse(b.concuss(ogre))
        self.assertEqual(b.debuffs(ogre), ["concussion"])
        ogre.movement.stagger(1)
        self.assertEqual(ogre.stunned, 1)
        b, _, ogre = self.setup()
        b.concuss(ogre)
        ogre.movement.stagger(3)
        self.assertEqual(ogre.stunned, 0)
        b.cycle_end_debuffs()                                # over
        ogre.movement.stagger(1)
        self.assertEqual((ogre.stunned, ogre.concussed), (0, False))
        b, _, ogre = self.setup(1)
        b.concuss(ogre)
        b.purify(ogre)
        ogre.movement.stagger(1)
        self.assertEqual(ogre.stunned, 0)

    def test_a_crit_sets_it_off(self):
        b, m, ogre = self.setup(1)
        b.concuss(ogre)
        b.strike(m, ogre, None, "Basic Attack", amount=5, crit=True)
        self.assertEqual(ogre.stunned, 1)

    def test_from_a_skill_after_its_own_stagger(self):
        for evaded in (False, True):
            b, m, ogre = self.setup()
            b.evades = lambda *a, **k: evaded
            quake = Skill("Quake", SPELL, 0, "", element="earth", damage_type="magical",
                          damage_percent=100, landed_stagger=4, concussion=True)
            b.execute(m, Plan(quake, m.tile, [], ogre, hits=[(ogre, 1)]))
            self.assertEqual(ogre.stunned, 0 if evaded else 1)


class ShakeTest(unittest.TestCase):
    def setup(self, level=1, strategy="aggressive", movement=4, foes=((0, 3),), hp=10 ** 6):
        c = Character("Mia", attributes={"INT": 50}, strategy=strategy)
        c.equip(Weapon("Staff", "staff", attack=100, element="earth"))
        c.skill_uses["Shake"] = SKILLS["Shake"].uses_needed(level)
        b = Battle([(c, (2, 3), None, None), (Character("Bo"), (4, 5), None, None)],
                   [(Enemy("Ogre", {"hp": hp, "magical_defense": 0, "movement": movement}), t)
                    for t in foes], random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        b.cycles = 1
        b.units[0].mp = b.units[0].max_mp = 5000
        self.matk = b.units[0].stats()["magical_damage"]
        return b, b.units[0], b.units[2:]

    def cast(self, b, m, ogre):
        plan = [p for p in b.plans(m, tiles={m.tile}) if p.skill is not None
                and p.skill.name == "Shake" and p.target is ogre][0]
        before = ogre.hp
        b.execute(m, plan)
        self.assertEqual(before - ogre.hp, plan.hits[0][1])
        return before - ogre.hp

    def test_numbers(self):
        for level, mp, pct, stagger in ((1, 15, 110, 1), (5, 23, 126, 2), (20, 53, 186, 2)):
            skill = SKILLS["Shake"].at_level(level)
            self.assertEqual((skill.mp_cost, skill.damage_percent, skill.landed_stagger),
                             (mp, pct, stagger))

    def test_damage_boosts(self):
        # checked before the hit: its own Stagger doesn't count
        for level, lost, stunned, boost in ((14, 4, 0, 0), (15, 4, 0, 20), (15, 2, 0, 0),
                                            (19, 4, 1, 20), (20, 4, 1, 60), (20, 0, 1, 40)):
            b, m, (ogre,) = self.setup(level)
            ogre.movement.stagger(lost)
            ogre.stunned = stunned
            pct = 110 + 4 * (level - 1)
            self.assertEqual(self.cast(b, m, ogre), self.matk * pct // 100 * (100 + boost) // 100)

    def test_stagger_and_concussion(self):
        for level, movement, staggered, stunned in ((4, 1, 1, 0), (9, 2, 2, 0), (10, 2, 2, 1),
                                                    (10, 3, 2, 0)):
            b, m, (ogre,) = self.setup(level, movement=movement)
            self.cast(b, m, ogre)
            self.assertEqual((ogre.movement.staggered, ogre.stunned), (staggered, stunned))
        b, m, (ogre,) = self.setup(10)                       # two of them: 4
        self.cast(b, m, ogre)
        self.cast(b, m, ogre)
        self.assertEqual(ogre.stunned, 1)
        b, m, (ogre,) = self.setup(10)
        b.evades = lambda *a, **k: True
        b.execute(m, Plan(m.character.leveled_skill("Shake"), m.tile, [], ogre, hits=[(ogre, 1)]))
        self.assertEqual((ogre.movement.staggered, ogre.concussed), (0, False))

    def test_earth_affinity(self):
        b, m, (ogre,) = self.setup()
        m.character.perk_flag = lambda name: name == "earth_affinity"
        self.cast(b, m, ogre)
        self.assertTrue(ogre.earth_marked)

    def test_guardian_goes_for_the_stun(self):
        b, m, (one, two) = self.setup(10, "guardian", foes=((1, 3), (1, 4)))
        for near in (one, two):
            one.movement.staggered = two.movement.staggered = 0
            near.movement.stagger(2)
            self.assertIs(b.decide(m).target, near)


class RockBarrageTest(unittest.TestCase):
    def setup(self, level=1, strategy="aggressive", movement=4, foes=((0, 3),), lost=0,
              sluggish=False):
        c = Character("Mia", attributes={"INT": 50}, strategy=strategy,
                      arts_levels={"earth magic": 5})
        c.equip(Weapon("Staff", "staff", attack=100, element="earth"))
        c.skill_uses["Rock Barrage"] = SKILLS["Rock Barrage"].uses_needed(level)
        b = Battle([(c, (2, 3), None, None), (Character("Bo"), (4, 5), None, None)],
                   [(Enemy("Ogre", {"hp": 10 ** 6, "magical_defense": 0, "movement": movement}), t)
                    for t in foes], random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        b.cycles = 1
        b.units[0].mp = b.units[0].max_mp = 5000
        self.matk = b.units[0].stats()["magical_damage"]
        b.units[2].movement.staggered = lost
        b.units[2].sluggish = sluggish
        return b, b.units[0], b.units[2]

    def cast(self, b, m, ogre):
        plan = [p for p in b.plans(m, tiles={m.tile}) if p.skill is not None
                and p.skill.name == "Rock Barrage" and p.target is ogre][0]
        before = ogre.hp
        b.execute(m, plan)
        self.assertEqual(before - ogre.hp, plan.hits[0][1])
        return before - ogre.hp

    def test_numbers(self):
        for level, mp, pct in ((1, 30, 60), (20, 68, 117)):
            skill = SKILLS["Rock Barrage"].at_level(level)
            self.assertEqual((skill.mp_cost, skill.damage_min, skill.damage_max), (mp, pct, pct))

    def test_hits_per_movement_lost(self):
        for movement, lost, sluggish, hits in ((4, 0, False, 1), (4, 1, False, 2), (4, 4, False, 5),
                                               (4, 9, False, 5), (4, 0, True, 3), (4, 2, True, 4),
                                               (6, 6, False, 7), (0, 3, False, 1)):
            b, m, ogre = self.setup(1, movement=movement, lost=lost, sluggish=sluggish)
            self.assertEqual(self.cast(b, m, ogre), self.matk * 60 // 100 * hits)

    def test_gains(self):
        # the designer's example: 4 Movement, 0 left = 5 shots
        for level, stagger, stunned in ((4, 4, 0), (5, 6, 0), (10, 6, 1)):
            b, m, ogre = self.setup(level, lost=4)
            self.cast(b, m, ogre)
            self.assertEqual((ogre.movement.staggered, ogre.stunned), (stagger, stunned))
        b, m, ogre = self.setup(10)                          # X = 1: neither
        self.cast(b, m, ogre)
        self.assertEqual((ogre.movement.staggered, ogre.concussed), (0, False))
        for level, base, more in ((14, 99, 0), (15, 102, 20), (20, 117, 20)):
            b, m, ogre = self.setup(level, lost=4)
            boost = 130 if level == 20 else 100
            self.assertEqual(self.cast(b, m, ogre), sum(
                self.matk * (base + more * i) // 100 * boost // 100 for i in range(5)))

    def test_counts_its_last_turn_too(self):
        # (lost last turn, waiting for the next): the bigger one, not both
        for last, waiting, hits in ((2, 0, 3), (2, 1, 3), (1, 3, 4), (0, 0, 1)):
            b, m, ogre = self.setup(1, lost=last)
            b.decide = b.leftover = lambda unit: None        # it stays where it is
            b.take_turn(ogre)
            ogre.movement.staggered = waiting
            self.assertEqual(self.cast(b, m, ogre), self.matk * 60 // 100 * hits)
        b.take_turn(ogre)
        b.take_turn(ogre)                                    # a full turn: forgotten
        self.assertEqual(ogre.movement.last_lost, 0)
        b, m, ogre = self.setup(1, sluggish=True)
        b.take_turn(ogre)
        self.assertEqual(ogre.movement.last_lost, 2)

    def test_all_evaded_does_nothing(self):
        b, m, ogre = self.setup(10, lost=4)
        b.evades = lambda *a, **k: True
        b.execute(m, Plan(m.character.leveled_skill("Rock Barrage"), m.tile, [], ogre,
                          hits=[(ogre, 1)]))
        self.assertEqual((ogre.movement.staggered, ogre.concussed), (4, False))

    def test_strategies(self):
        for strategy, uses in (("aggressive", True), ("focus", True), ("guardian", True),
                               ("turtle", False)):
            b, m, ogre = self.setup(10, strategy, lost=4)
            plan = b.decide(m)
            self.assertEqual(plan is not None and plan.skill is not None
                             and plan.skill.name == "Rock Barrage", uses, strategy)


class EarthWallTest(unittest.TestCase):
    def mage(self, level=1, strategy="aggressive", name="Mia"):
        c = Character(name, attributes={"INT": 50, "VIT": 50}, strategy=strategy,
                      arts_levels={"earth magic": 10})
        c.equip(Weapon("Staff", "staff", attack=100, element="earth"))
        c.skill_uses["Earth Wall"] = SKILLS["Earth Wall"].uses_needed(level)
        return c

    def setup(self, level=1, strategy="aggressive", foes=((0, 3),), at=(3, 3), bo=(4, 5),
              attack_range=(0, 1), movement=4, bo_hp=None):
        b = Battle([(self.mage(level, strategy), at, None, None), (Character("Bo"), bo, bo_hp, None)],
                   [(Enemy("Ogre", {"hp": 10 ** 6, "magical_defense": 0, "movement": movement,
                                    "physical_damage": 1}, attack_range=attack_range), t)
                    for t in foes], random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        b.cycles = 1
        for u in b.units:
            u.movement.left = u.stats().get("movement", 0)
        b.units[0].mp = b.units[0].max_mp = 5000
        return b, b.units[0], b.units[1], b.units[2]

    def wall(self, b, m, tiles):
        b.execute(m, Plan(m.character.leveled_skill("Earth Wall"), m.tile, [], wall=tiles))

    ROW = ((1, 2), (1, 3), (1, 4))

    def test_numbers(self):
        for level, mp, pdef, mdef, stagger, through in (
                (1, 25, 0, 0, 0, False), (5, 33, 5, 0, 0, False), (10, 43, 5, 5, 0, False),
                (15, 53, 5, 5, 1, False), (20, 63, 5, 5, 1, True)):
            w = SKILLS["Earth Wall"].at_level(level)
            self.assertEqual((w.mp_cost, w.wall_pdef, w.wall_mdef, w.wall_stagger, w.wall_pass),
                             (mp, pdef, mdef, stagger, through))

    def test_three_cycles_and_one_per_caster(self):
        b, m, bo, ogre = self.setup()
        self.wall(b, m, self.ROW)
        for cycle, up in ((1, True), (2, True), (3, False)):
            b.cycles = cycle
            b.cycle_end_debuffs()
            self.assertEqual(bool(b.wall_tiles), up)
        b.cycles = 1
        self.wall(b, m, self.ROW)
        b.cycles = 2
        self.wall(b, m, ((2, 0), (2, 1), (2, 2)))
        self.assertEqual(b.wall_tiles, {(2, 0), (2, 1), (2, 2)})
        self.assertEqual(b.walls[m.uid].until, 4)
        m.hp = 0
        b.cycle_end_debuffs()
        self.assertTrue(b.wall_tiles)                        # stays without its caster

    def test_nobody_walks_through_but_soar_passes(self):
        for level in (1, 20):
            b, m, bo, ogre = self.setup(level, at=(2, 0), movement=2)
            self.wall(b, m, ((2, 1), (2, 2), (2, 3)))
            self.assertFalse(b.wall_tiles & set(b.reachable(m)))
            m.movement.left = 2
            self.assertNotIn((2, 2), b.reachable(m, soaring=True))
            m.tile, m.movement.left = (3, 2), 2
            self.assertNotIn((1, 2), b.reachable(m, soaring=False))
            self.assertIn((1, 2), b.reachable(m, soaring=True))

    def names(self, b, unit):
        return set(p.target.uid for p in b.plans(unit, tiles={unit.tile}))

    def test_ranged_attacks(self):
        # (2 tiles away, wall between): both sides blocked; 20: allies pass
        for level, passes in ((1, False), (20, True)):
            b, m, bo, ogre = self.setup(level, foes=((1, 3),), attack_range=(1, 2))
            self.assertTrue(self.names(b, m) and self.names(b, ogre))
            self.wall(b, m, ((2, 2), (2, 3), (2, 4)))
            self.assertEqual(bool(self.names(b, m)), passes)
            self.assertFalse(self.names(b, ogre))
        b, m, bo, ogre = self.setup(foes=((2, 4),), attack_range=(1, 2))
        self.wall(b, m, ((2, 1), (2, 2), (2, 3)))
        self.assertTrue(self.names(b, m))                    # past its end

    def test_areas_go_over(self):
        b, m, bo, ogre = self.setup(foes=((1, 3),))
        self.wall(b, m, ((2, 2), (2, 3), (2, 4)))
        for skill in ("Meteor", "Volcano"):
            plans = b._plans_from(m, m.tile, [], [ogre], False, [SKILLS[skill]], m.tile)
            self.assertTrue(any(ogre in [v for v, _ in p.hits] for p in plans))
            self.assertFalse(any(p.center in b.wall_tiles for p in plans))

    def test_waves_stop(self):
        b, m, bo, ogre = self.setup(foes=((1, 3), (1, 5), (2, 5)))
        wave = SKILLS["Tidal Wave"]                          # every enemy: goes over it
        def hit():
            plans = b._plans_from(m, m.tile, [], b.units[2:], False, [wave], m.tile)
            return max([len(p.hits) for p in plans] or [0])
        m.tile = (3, 5)
        self.assertEqual(hit(), 3)
        self.wall(b, m, ((2, 2), (2, 3), (2, 4)))
        self.assertEqual(hit(), 3)
        aura = SKILLS["Slash Aura"]
        m.tile = (4, 3)
        self.assertEqual(b.wave_victims(m, m.tile, (3, 3), aura, b.units[2:]), [])

    def test_pushes_and_fire_stop(self):
        b, m, bo, ogre = self.setup(foes=((2, 3),))
        self.wall(b, m, self.ROW)
        ogre.waterlogged = True
        before = ogre.hp
        b.push(m, ogre, m.tile, 2)
        self.assertEqual(ogre.tile, (2, 3))
        self.assertEqual(before - ogre.hp, 2 * (m.stats()["magical_damage"] * 80 // 100))
        b.set_ground(m, SKILLS["Burning Ground"], [(1, 3), (2, 3)])
        self.assertEqual(set(b.grounds), {(2, 3)})
        self.wall(b, m, ((2, 0), (2, 1), (2, 2)))
        b.set_ground(m, SKILLS["Burning Ground"], [(1, 3)])
        self.wall(b, m, self.ROW)
        self.assertEqual(set(b.grounds), {(2, 3)})           # the fire under it goes out

    def test_defense_near_it(self):
        for level, pdef, mdef in ((1, 0, 0), (5, 5, 0), (10, 5, 5)):
            b, m, bo, ogre = self.setup(level)
            c = m.character
            bo.tile = (3, 5)
            plain = m.stats()
            self.wall(b, m, ((2, 0), (2, 1), (2, 2)))        # diagonal counts as near
            want = c.stats(extra_percent={"physical_defense": pdef, "magical_defense": mdef})
            for stat in ("physical_defense", "magical_defense"):
                self.assertEqual(m.stats()[stat], want[stat])
            m.tile = (4, 4)
            self.assertEqual(m.stats()["physical_defense"], plain["physical_defense"])

    def test_concussion_and_stagger(self):
        for movement, stunned in ((1, 1), (4, 0)):
            b, m, bo, ogre = self.setup(15, foes=((0, 3), (0, 6)), movement=movement)
            self.wall(b, m, self.ROW)
            self.assertEqual((ogre.movement.staggered, ogre.concussed, ogre.stunned),
                             (1, True, stunned))
            self.assertFalse(b.units[3].concussed)           # not near
            b.wall_stagger(b.walls[m.uid])                   # the next Cycle Start
            self.assertEqual(ogre.movement.staggered, 2)
        b, m, bo, ogre = self.setup(14)
        self.wall(b, m, self.ROW)
        self.assertFalse(ogre.concussed)

    def used(self, plan):
        return plan is not None and plan.skill is not None and plan.skill.name == "Earth Wall"

    def test_guardian(self):
        # the Ogre could attack Bo next turn; with the wall it can't
        b, m, bo, ogre = self.setup(20, strategy="guardian", at=(3, 3), bo=(4, 3), foes=((1, 3),))
        plan = b.decide(m)
        self.assertTrue(self.used(plan))
        before = b.turns_to_attack(ogre, bo, {m.tile, bo.tile})
        b.move(m, plan.path)
        b.execute(m, plan)
        self.assertGreater(b.turns_to_attack(ogre, bo, {m.tile, bo.tile}), before)
        self.assertFalse(self.used(b.decide(m)))             # one is up

    def test_turtle(self):
        for level, uses in ((4, False), (5, True)):
            b, m, bo, ogre = self.setup(level, "turtle")
            before = b.turns_to_attack(ogre, m, {m.tile, bo.tile})
            plan = b.decide(m)
            self.assertEqual(self.used(plan), uses)
        b.execute(m, plan)
        self.assertGreater(m.wall_cover()[0], 0)
        self.assertLessEqual(b.turns_to_attack(ogre, m, {m.tile, bo.tile}), before)

    def test_support_and_kiting_to_save_an_ally(self):
        for strategy in ("support", "kiting"):
            for hp, uses in ((None, False), (1, True)):
                b, m, bo, ogre = self.setup(1, strategy, at=(4, 1), bo=(4, 0),
                                            foes=((2, 0),), movement=1, bo_hp=hp)
                plan = b.decide(m)
                self.assertEqual(self.used(plan), uses, (strategy, hp))
                if uses:
                    b.move(m, plan.path)
                    b.execute(m, plan)
                    self.assertGreater(b.turns_to_attack(ogre, bo, {m.tile, bo.tile}), 1)

    def test_attackers_never(self):
        for strategy in ("aggressive", "focus"):
            b, m, bo, ogre = self.setup(20, strategy, bo_hp=1)
            self.assertFalse(self.used(b.decide(m)))

    def test_not_in_the_partys_way(self):
        b, m, bo, ogre = self.setup(1, foes=((1, 3),))
        m.movement.left = 0
        m.stat_mods["movement"] = -9                         # it can't walk around
        skill = m.character.leveled_skill("Earth Wall")
        option = (((2, 2), (2, 3), (2, 4)), m.tile, [])
        self.assertIsNone(b.best_wall(m, skill, [((1,), option)]))
        self.assertIsNotNone(b.best_wall(m, skill, [((1,), option)], lambda o: True))
        self.assertIsNotNone(b.best_wall(m, SKILLS["Earth Wall"].at_level(20), [((1,), option)]))


class EarthquakeTest(unittest.TestCase):
    def setup(self, level=1, strategy="aggressive", movement=4, hp=10 ** 6):
        c = Character("Mia", attributes={"INT": 50}, strategy=strategy,
                      arts_levels={"earth magic": 15})
        c.equip(Weapon("Staff", "staff", attack=100, element="earth"))
        c.skill_uses["Earthquake"] = SKILLS["Earthquake"].uses_needed(level)
        b = Battle([(c, (4, 3), None, None), (Character("Bo"), (4, 5), None, None)],
                   [(Enemy("Ogre", {"hp": hp, "magical_defense": 0, "movement": movement}), t)
                    for t in ((0, 0), (0, 3), (0, 7))], random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        b.cycles = 1
        b.units[0].mp = b.units[0].max_mp = 5000
        self.matk = b.units[0].stats()["magical_damage"]
        return b, b.units[0], b.units[2:]

    def cast(self, b, m, foes):
        b.execute(m, Plan(m.character.leveled_skill("Earthquake"), m.tile, [], foes[0],
                          hits=[(o, 1) for o in foes]))

    def test_numbers(self):
        for level, mp, stagger, shocks, pct in ((1, 50, 2, 0, 50), (10, 86, 3, 1, 50),
                                                (15, 106, 3, 2, 50), (20, 126, 4, 2, 100)):
            q = SKILLS["Earthquake"].at_level(level)
            self.assertEqual((q.mp_cost, q.damage_percent, q.landed_stagger, q.aftershocks,
                              q.aftershock_percent), (mp, 200, stagger, shocks, pct))

    def test_cast(self):
        for level, movement, stagger, stunned, disoriented in (
                (1, 2, 2, 1, False), (4, 4, 2, 0, False), (5, 4, 2, 0, True), (20, 4, 4, 1, True)):
            b, m, foes = self.setup(level, movement=movement)
            self.cast(b, m, foes)
            for o in foes:
                self.assertEqual(o.max_hp - o.hp, self.matk * 2)
                self.assertEqual((o.movement.staggered, o.stunned, o.disoriented, o.concussed),
                                 (stagger, stunned, disoriented, True))
            self.assertFalse(b.units[1].concussed)

    def test_aftershocks(self):
        # level: % of MATK and Stagger of each one, how many
        for level, pct, stagger, count in ((9, 0, 0, 0), (10, 100, 1, 1), (15, 100, 1, 2),
                                           (20, 200, 4, 2)):
            b, m, foes = self.setup(level)
            self.cast(b, m, foes)
            m.hp = 0                                         # they come anyway
            for i in range(3):
                b.cycle_end_debuffs()
                for o in foes:
                    o.movement.staggered = 0
                before = foes[2].hp
                b.quake_ticks()
                hit = i < count
                self.assertEqual(before - foes[2].hp, self.matk * pct // 100 if hit else 0)
                self.assertEqual((foes[2].movement.staggered, foes[2].concussed),
                                 (stagger if hit else 0, hit))
                self.assertFalse(foes[2].disoriented)

    def test_every_cast_has_its_own(self):
        b, m, foes = self.setup(15)
        self.cast(b, m, foes)
        b.quake_ticks()
        self.cast(b, m, foes)
        before = foes[0].hp
        b.quake_ticks()
        self.assertEqual(before - foes[0].hp, 2 * self.matk)

    def test_guardian_casts_from_its_blocking_tile(self):
        b, m, foes = self.setup(10, "guardian", movement=3)
        for tile in ((4, 3), (3, 3)):                        # where it stands, or not
            m.movement.left = 2
            plans = b.plans(m, tiles={tile})
            quakes = [p for p in plans if p.skill is not None and p.skill.name == "Earthquake"]
            self.assertEqual([(p.tile, len(p.hits)) for p in quakes], [(tile, 3)])

    def test_evaded(self):
        b, m, foes = self.setup(10)
        b.evades = lambda *a, **k: True
        self.cast(b, m, foes)
        b.quake_ticks()
        self.assertEqual((foes[0].movement.staggered, foes[0].concussed), (0, False))

    def test_strategies(self):
        for strategy, hp, uses in (("aggressive", 10 ** 6, True), ("focus", 10 ** 6, True),
                                   ("kiting", 10 ** 6, False), ("kiting", 100, True),
                                   ("support", 10 ** 6, False), ("support", 100, True),
                                   ("guardian", 10 ** 6, True), ("turtle", 100, False)):
            b, m, foes = self.setup(10, strategy, hp=hp, movement=3)     # it Stuns them
            plan = b.decide(m)
            self.assertEqual(plan is not None and plan.skill is not None
                             and plan.skill.name == "Earthquake", uses, (strategy, hp))


GOLEM = "Keo's Primordial Golem Summoning"


class GolemTest(unittest.TestCase):
    def setup(self, level=1, strategy="aggressive", hp=10 ** 6, run=True, bo_strategy=None):
        c = Character("Mia", attributes={"INT": 50, "VIT": 50, "AGI": 20}, strategy=strategy,
                      character_class="Mage Adept", arts_levels={"earth magic": 20})
        c.equip(Weapon("Staff", "staff", attack=100, element="earth"))
        c.skill_uses[GOLEM] = SKILLS[GOLEM].uses_needed(level)
        c.skill_uses["Shake"] = SKILLS["Shake"].uses_needed(10)
        bo = Character("Bo", strategy=bo_strategy)
        if bo_strategy == "support":
            bo.equip(Weapon("Staff", "staff", attack=10))
        if run:
            for x in (c, bo):
                x.open_sheet()
                x.in_dungeon = True
        self.party = (c, bo)
        return self.battle(hp)

    def battle(self, hp=10 ** 6):
        c, bo = self.party
        b = Battle([(c, (4, 3), None, None), (bo, (4, 5), None, None)],
                   [(Enemy("Ogre", {"hp": hp, "magical_defense": 0, "movement": 4,
                                    "physical_damage": 1}), (0, 3))], random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        b.cycles = 1
        b.units[0].mp = b.units[0].max_mp = 5000
        return b, b.units[0], b.units[1], b.units[2]

    def summon(self, b, m):
        b.execute(m, Plan(m.character.leveled_skill(GOLEM), m.tile, []))
        return b.units[-1]

    def used(self, plan):
        return plan is not None and plan.skill is not None and plan.skill.name == GOLEM

    def test_numbers(self):
        for level, mp, percent, stagger in ((1, 200, 70, 0), (5, 300, 70, 1), (10, 425, 85, 1),
                                            (15, 550, 95, 1), (19, 650, 95, 1), (20, 700, 110, 1)):
            g = SKILLS[GOLEM].at_level(level)
            self.assertEqual((g.mp_cost, g.golem_percent, g.golem_stagger),
                             (mp, percent, stagger))

    def test_stats(self):
        for level, percent in ((1, 70), (20, 110)):
            b, m, bo, ogre = self.setup(level)
            g = self.summon(b, m)
            caster, golem = m.character.sheet(), g.stats()
            for stat in ("hp", "mp", "magical_damage", "physical_defense", "magical_defense"):
                self.assertEqual(golem[stat], caster[stat] * percent // 100, stat)
            for stat in ("movement", "attacks_per_turn"):
                self.assertEqual(golem[stat], caster[stat])
            self.assertEqual((g.hp, g.mp), (golem["hp"], golem["mp"]))
            self.assertEqual(g.total_attribute("INT"), 50 * percent // 100)
            self.assertFalse(g.character.active_perks())

    def test_skills(self):
        b, m, bo, ogre = self.setup()
        g = self.summon(b, m)
        self.assertEqual(set(s.name for s in g.character.ready_skills()),
                         {"Shake", "Rock Barrage", "Earth Wall", "Earthquake"})
        self.assertEqual(g.basic_skill().name, "Bolt")
        self.assertTrue(g.character.leveled_skill("Shake").concussion)   # the caster's level 10
        uses, mp = dict(m.character.skill_uses), g.mp
        b.execute(g, Plan(g.character.leveled_skill("Shake"), g.tile, [], ogre, hits=[(ogre, 1)]))
        self.assertEqual(m.character.skill_uses, uses)
        self.assertEqual(g.mp, mp - SKILLS["Shake"].at_level(10).mp_cost)

    def test_extra_stagger(self):
        for level, shake, quake, wall in ((4, 2, 2, 0), (5, 3, 3, 0)):
            b, m, bo, ogre = self.setup(level)
            g = self.summon(b, m)
            self.assertEqual(g.character.leveled_skill("Shake").landed_stagger, shake)
            self.assertEqual(g.character.leveled_skill("Earthquake").landed_stagger, quake)
            self.assertEqual(g.character.leveled_skill("Earth Wall").wall_stagger, wall)
            self.assertEqual(m.character.leveled_skill("Shake").landed_stagger, 2)
        m.character.skill_uses["Rock Barrage"] = SKILLS["Rock Barrage"].uses_needed(5)
        m.character.golem = None
        g = self.summon(b, m)
        for lost, more in ((4, 3), (0, 0)):                  # 5 hits: 2 + 1; 1 hit: none
            ogre.movement.staggered = lost
            b.execute(g, Plan(g.character.leveled_skill("Rock Barrage"), g.tile, [], ogre,
                              hits=[(ogre, 1)]))
            self.assertEqual(ogre.movement.staggered, lost + more)

    def test_appears_next_to_its_caster(self):
        b, m, bo, ogre = self.setup()
        self.assertEqual(self.summon(b, m).tile, (3, 3))
        self.assertIs(b.friends(m)[-1], b.units[-1])

    def test_one_at_a_time_and_once_per_floor(self):
        b, m, bo, ogre = self.setup()
        g = self.summon(b, m)
        b.floor = 2
        self.assertNotIn(GOLEM, [s.name for s in m.usable_skills()])
        b.damage(ogre, g, g.hp, "Basic Attack")
        self.assertIsNone(m.character.golem)
        self.assertIn(GOLEM, [s.name for s in m.usable_skills()])
        b.floor = 1
        self.assertNotIn(GOLEM, [s.name for s in m.usable_skills()])

    def test_dies_with_its_caster(self):
        b, m, bo, ogre = self.setup()
        g = self.summon(b, m)
        b.damage(ogre, bo, bo.hp, "Basic Attack")
        self.assertTrue(g.alive)
        b.damage(ogre, m, m.hp, "Basic Attack")
        self.assertFalse(g.alive)
        self.assertEqual(b.winner(), "enemy")

    def test_never_healed(self):
        b, m, bo, ogre = self.setup(bo_strategy="support")
        g = self.summon(b, m)
        g.hp = 1
        plan = b.decide(bo)
        self.assertFalse(plan is not None and plan.heal_target is g)
        b.execute(bo, Plan(SKILLS["Heal"], bo.tile, [], heal_target=g))
        self.assertEqual(g.hp, 1)
        g.stat_mods["hp_regen"] = 50
        self.assertEqual(m.character.golem.stats().get("hp_regen", 0), 0)

    def test_guardians_dont_guard_it(self):
        b, m, bo, ogre = self.setup(1, "guardian")
        g = self.summon(b, m)
        g.hp = 1
        wards = []
        b.guardian_wall = lambda unit, ward, block: wards.append((unit.uid, ward.uid))
        b.decide(m)
        b.decide(g)
        self.assertEqual(wards, [("Mia", "Bo"), (g.uid, "Mia")])

    def test_next_battle(self):
        b, m, bo, ogre = self.setup()
        g = self.summon(b, m)
        g.hp, g.mp = 40, 30
        ogre.hp = 0
        b.run()
        b, m, bo, ogre = self.battle()
        self.assertEqual((b.units[-1].hp, b.units[-1].mp, b.units[-1].tile), (40, 30, (3, 3)))
        result = b.run()
        self.assertEqual(set(result.allies), {"Mia", "Bo"})

    def test_outside_a_run_it_ends_with_the_battle(self):
        b, m, bo, ogre = self.setup(run=False)
        self.summon(b, m)
        ogre.hp = 0
        b.run()
        self.assertIsNone(m.character.golem)

    def test_between_floors(self):
        from rpg.dungeon import Dungeon, DungeonRun
        b, m, bo, ogre = self.setup()
        run = DungeonRun(list(self.party), Dungeon("Test", 1, [Enemy("Ogre", {"hp": 1})],
                                                       floors=2), rng=random.Random(1))
        self.assertIsNone(m.character.golem)
        g = self.summon(b, m).character
        g.hp, g.mp = 5, 10
        run.heal_floor()
        self.assertEqual((g.hp, g.mp), (5, 10 + g.stats()["mp"] // 10))
        run.finish()
        self.assertIsNone(m.character.golem)

    def test_strategies(self):
        for strategy, uses in (("aggressive", True), ("focus", True), ("kiting", True),
                               ("support", True), ("guardian", True), ("turtle", False)):
            b, m, bo, ogre = self.setup(1, strategy)
            self.assertEqual(self.used(b.decide(m)), uses, strategy)
            b, m, bo, ogre = self.setup(1, strategy, hp=1)   # one action ends it
            self.assertFalse(self.used(b.decide(m)), strategy)


class BoulderCrushTest(unittest.TestCase):
    def cast(self, level=1, movement=4, mdef=100, evaded=False):
        c = Character("Mia", attributes={"INT": 50})
        c.equip(Weapon("Staff", "staff", attack=100, element="earth",
                       innate_spell="Boulder Crush"))
        c.skill_uses["Boulder Crush"] = SKILLS["Boulder Crush"].uses_needed(level)
        b = Battle([(c, (2, 3), None, None)],
                   [(Enemy("Ogre", {"hp": 10 ** 6, "movement": movement, "physical_defense": 80,
                                    "magical_defense": mdef}), (0, 3))], random.Random(1))
        b.evades = lambda *a, **k: evaded
        b.roll_crit = lambda *a, **k: None
        b.cycles = 1
        m, ogre = b.units
        m.mp = 500
        self.matk = m.stats()["magical_damage"]
        plan = [p for p in b.plans(m, tiles={m.tile}) if p.skill is not None
                and p.skill.name == "Boulder Crush"][0]
        b.execute(m, plan)
        self.mp, self.expected = 500 - m.mp, plan.hits[0][1]
        return b, ogre, 10 ** 6 - ogre.hp

    def test_skill_gains(self):
        # (level, MP, % of MATK, Stagger, Slowness, Armor Break, Shatter before it)
        for level, mp, pct, stagger, slow, broken, shatter in (
                (1, 35, 350, 2, False, 0, 0), (5, 43, 350, 2, True, 0, 0),
                (10, 53, 350, 3, True, 50, 0), (15, 63, 350, 3, True, 50, 30),
                (20, 73, 500, 4, True, 50, 30)):
            _, ogre, dealt = self.cast(level, movement=9)
            self.assertEqual(dealt, self.matk * pct // 100 - (100 - shatter))
            self.assertEqual(self.expected, dealt)
            self.assertEqual((self.mp, ogre.movement.staggered, ogre.slowed, ogre.armor_broken,
                              ogre.shattered, ogre.concussed),
                             (mp, stagger, slow, broken, 2 * shatter, True))

    def test_stuns_what_it_can_stop(self):
        for level, movement, stunned in ((1, 2, 1), (1, 3, 0), (10, 3, 1), (10, 4, 0), (20, 4, 1)):
            self.assertEqual(self.cast(level, movement)[1].stunned, stunned, (level, movement))

    def test_an_evaded_hit_does_nothing_else(self):
        b, ogre, dealt = self.cast(20, evaded=True)
        self.assertEqual((dealt, b.debuffs(ogre), ogre.stunned), (0, [], 0))


if __name__ == "__main__":
    unittest.main()
