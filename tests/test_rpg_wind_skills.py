"""Wind spells (designer's, from 2026-12-23)."""
import random
import unittest

from rpg.battle import Battle, Plan, is_melee
from rpg.character import Character
from rpg.combat import Enemy
from rpg.equipment import Subweapon, Weapon
from rpg.skills import SKILLS
from rpg.strategies import EnemySkillTimer


class DelayTest(unittest.TestCase):
    def turns(self, timer, n, delay_before=()):
        out = []
        for i in range(1, n + 1):
            if i in delay_before:
                timer.delay()
            out.append(timer.next_turn_uses_skill())
        return [i for i, used in enumerate(out, 1) if used]

    def test_every_third_turn(self):
        self.assertEqual(self.turns(EnemySkillTimer(), 9), [3, 6, 9])

    def test_delayed_once_until_used(self):
        for when in (1, 2, 3):
            self.assertEqual(self.turns(EnemySkillTimer(), 8, [when]), [4, 7])
        # wind damage every single turn: every 4th turn, never locked
        self.assertEqual(self.turns(EnemySkillTimer(), 12, range(1, 13)), [4, 8, 12])
        self.assertEqual(self.turns(EnemySkillTimer(every=1), 6, range(1, 7)), [2, 4, 6])


class GustTest(unittest.TestCase):
    def setup(self, level, foes=((2, 2), (2, 3), (2, 4), (0, 3)), strategy="aggressive",
              skill="Hard Stab", friend=False):
        c = Character("Mia", attributes={"INT": 50}, strategy=strategy,
                      arts_levels={"wind magic": 1})
        c.equip(Weapon("Staff", "staff", attack=100, element="wind"))
        c.skill_uses["Gust"] = SKILLS["Gust"].uses_needed(level)
        party = [(c, (3, 3), None, None)]
        if friend:
            party.append((Character("Bo"), (4, 5), None, None))
        b = Battle(party, [(Enemy("Ogre", {"hp": 10 ** 6, "magical_defense": 10, "movement": 0},
                                  skill=skill), t) for t in foes], random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        return b, b.units[0], b.units[len(party):]

    def cast(self, b, m):
        plan = max((p for p in b.plans(m, tiles={m.tile}) if p.skill is not None
                    and p.skill.name == "Gust"), key=lambda p: len(p.hits))
        b.execute(m, plan)

    def test_numbers(self):
        for level, cost, pct in ((1, 15, 90), (14, 41, 129), (15, 38, 132), (20, 48, 147)):
            b, m, _ = self.setup(level)
            skill = m.character.leveled_skill("Gust")
            self.assertEqual((m.character.skill_mp_cost(skill), skill.damage_percent), (cost, pct))
            m.mp = cost
            self.assertIn("Gust", [s.name for s in m.usable_skills()])
            self.cast(b, m)
            self.assertEqual(m.mp, 0)
            m.mp = cost - 1
            self.assertNotIn("Gust", [s.name for s in m.usable_skills()])

    def test_gains(self):
        for level, shatter, wind in ((4, 0, 0), (5, 5, 0), (10, 5, 1), (20, 5, 2)):
            b, m, foes = self.setup(level)
            m.mp = 1000
            matk = m.stats()["magical_damage"]
            self.cast(b, m)
            for u in foes[:3]:
                self.assertEqual(10 ** 6 - u.hp, matk * (87 + 3 * level) // 100 - 10)
                self.assertEqual((u.shattered, u.windswept), (shatter, wind))
            self.assertEqual((foes[3].hp, foes[3].windswept), (10 ** 6, 0))

    def test_gust_sets_it_off_then_puts_it_back(self):
        b, m, foes = self.setup(10)
        m.mp = 1000
        self.cast(b, m)
        self.assertEqual(foes[0].skill_timer.left, 3)       # nothing by itself
        self.cast(b, m)
        self.assertEqual((foes[0].skill_timer.left, foes[0].windswept), (4, 1))
        self.cast(b, m)
        self.assertEqual(foes[0].skill_timer.left, 4)       # once until it's used

    def test_other_damage_and_evasion_leave_it(self):
        b, m, foes = self.setup(10)
        foes[0].windswept = 1
        b.strike(m, foes[0], SKILLS["Fireball"], "Fireball")
        b.strike(m, foes[0], None, "Basic Attack")
        self.assertEqual(foes[0].windswept, 1)
        b.evades = lambda *a, **k: True
        b.strike(m, foes[0], SKILLS["Gust"], "Gust")
        self.assertEqual((foes[0].windswept, foes[0].skill_timer.left), (1, 3))

    def test_wind_quiver_sets_it_off(self):
        for kind in ("magical", "physical"):
            for element, left in (("wind", 4), ("fire", 3)):
                c = Character("Ann", attributes={"DEX": 50})
                c.equip(Weapon("Bow", "bow", attack=50, damage_type=kind))
                c.equip(Subweapon("Quiver", "quiver", element=element))
                b = Battle([(c, (4, 3), None, None)],
                           [(Enemy("Ogre", {"hp": 10 ** 6}, skill="Hard Stab"), t)
                            for t in ((2, 3), (2, 4))], random.Random(1))
                b.evades = lambda *a, **k: False
                ann, ogre, beside = b.units
                ogre.windswept = beside.windswept = 1
                b.strike(ann, ogre, None, "Basic Attack")
                # the arrow that hits the enemy beside it is wind damage too
                self.assertEqual((ogre.skill_timer.left, beside.skill_timer.left), (left, left))

    def test_cycle_end_and_purify(self):
        for level, after in ((10, [0, 0]), (20, [1, 0])):
            b, m, foes = self.setup(level, foes=((2, 3),))
            m.mp = 1000
            self.cast(b, m)
            left = []
            for _ in range(2):
                b.cycle_end_debuffs()
                left.append(foes[0].windswept)
            self.assertEqual(left, after)
        m.windswept = 2
        self.assertIn("windswept", b.debuffs(m))
        b.purify(m)
        self.assertEqual(m.windswept, 0)

    def test_guardian(self):
        for level, skill, uses in ((9, "Hard Stab", False), (10, "Hard Stab", True),
                                   (10, None, False)):
            b, m, foes = self.setup(level, strategy="guardian", skill=skill, friend=True)
            b.reachable = lambda unit, **k: {unit.tile: []}
            m.mp = 1000
            plan = b.decide(m)
            self.assertEqual(plan is not None and plan.skill is not None
                             and plan.skill.name == "Gust", uses, (level, skill))
        b, m, foes = self.setup(10, strategy="guardian", friend=True)
        b.reachable = lambda unit, **k: {unit.tile: []}
        m.mp = 1000
        for u in foes:
            u.skill_timer.delay()
        plan = b.decide(m)
        self.assertFalse(plan.skill is not None and plan.skill.name == "Gust")

    def test_lone_mage_makes_skills_rarer_not_never(self):
        for level, first in ((9, 3), (20, 4)):
            b, m, foes = self.setup(level, foes=((2, 3),))
            m.mp = m.max_mp = 10 ** 6
            m.hp = m.max_hp = 10 ** 9
            used = []
            for cycle in range(1, 9):
                self.cast(b, m)
                if foes[0].skill_timer.next_turn_uses_skill():
                    used.append(cycle)
                b.cycle_end_debuffs()
            self.assertEqual(used, [3, 6] if level == 9 else [4, 8])


class WindBladesTest(unittest.TestCase):
    NAME = "Wind Blades"

    def setup(self, level=1, mdef=100, hp=10 ** 6, mastery=5):
        c = Character("Mia", attributes={"INT": 50}, strategy="aggressive",
                      arts_levels={"wind magic": mastery})
        c.equip(Weapon("Staff", "staff", attack=100, element="wind"))
        c.skill_uses[self.NAME] = SKILLS[self.NAME].uses_needed(level)
        b = Battle([(c, (4, 3), None, None)],
                   [(Enemy("Ogre", {"hp": hp, "magical_defense": mdef, "movement": 0},
                           skill="Hard Stab"), (2, 3))], random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        b.units[0].mp = b.units[0].max_mp = 5000
        return b, b.units[0], b.units[1]

    def plan(self, b, m):
        return [p for p in b.plans(m, tiles={m.tile}) if p.skill is not None
                and p.skill.name == self.NAME][0]

    def test_numbers(self):
        for level, mp, pct, hits in ((1, 30, 100, 3), (19, 66, 172, 3), (20, 68, 176, 5)):
            skill = SKILLS[self.NAME].at_level(level)
            self.assertEqual((skill.mp_cost, skill.damage_percent, skill.hit_count),
                             (mp, pct, hits))
        self.assertNotIn(self.NAME, [s.name for s in self.setup(mastery=4)[1].usable_skills()])

    def test_damage_and_estimate_match(self):
        for level, wind in ((1, 0), (9, 1), (10, 0), (10, 1), (15, 0), (20, 1)):
            b, m, ogre = self.setup(level)
            ogre.windswept = wind
            matk = m.stats()["magical_damage"]
            pct = 96 + 4 * level
            boost = 130 if wind and level >= 10 else 100
            hits, shatter = (5 if level == 20 else 3), (25 if level >= 15 else 0)
            want = sum(matk * pct * boost // 10000 - max(0, 100 - shatter * i)
                       for i in range(1, hits + 1))
            plan = self.plan(b, m)
            b.execute(m, plan)
            dealt = 10 ** 6 - ogre.hp
            self.assertAlmostEqual(dealt, want, delta=hits, msg=level)
            self.assertEqual(plan.hits[0][1], dealt)
            self.assertEqual(ogre.shattered, shatter * hits)

    def test_windswept_at_the_end(self):
        b, m, ogre = self.setup(4)
        b.execute(m, self.plan(b, m))
        self.assertEqual(ogre.windswept, 0)
        b, m, ogre = self.setup(5)
        b.execute(m, self.plan(b, m))
        # its own hits don't set it off: it's on only after the last one
        self.assertEqual((ogre.windswept, ogre.skill_timer.left), (1, 3))
        b.execute(m, self.plan(b, m))
        self.assertEqual((ogre.windswept, ogre.skill_timer.left), (1, 4))
        b, m, ogre = self.setup(20)
        b.evades = lambda *a, **k: True
        b.execute(m, self.plan(b, m))
        self.assertEqual((ogre.windswept, ogre.shattered), (0, 0))      # nothing landed

    def test_staff_range_and_a_dead_target(self):
        b, m, ogre = self.setup(5, hp=10)
        b.execute(m, self.plan(b, m))
        self.assertFalse(ogre.alive)
        self.assertEqual(b.run().winner, "ally")


class WindBarrierTest(unittest.TestCase):
    NAME = "Wind Barrier"

    def setup(self, level=1, strategy="support", reach=None, foes=((1, 3),), mdef=10,
              bo_tile=(2, 3), hp=10 ** 6):
        c = Character("Mia", attributes={"INT": 50}, strategy=strategy,
                      arts_levels={"wind magic": 10})
        c.equip(Weapon("Staff", "staff", attack=100, element="wind"))
        c.skill_uses[self.NAME] = SKILLS[self.NAME].uses_needed(level)
        b = Battle([(c, (4, 3), None, None), (Character("Bo", attributes={"VIT": 5000}),
                                              bo_tile, None, None)],
                   [(Enemy("Ogre", {"hp": hp, "magical_defense": mdef, "movement": 0,
                                    "physical_damage": 10 ** 5}, skill="Hard Stab",
                           **({"attack_range": reach} if reach else {})), t) for t in foes],
                   random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        b.cycles = 1
        b.units[0].mp = b.units[0].max_mp = 1000
        b.units[1].hp = b.units[1].max_hp = 10 ** 8 - 1
        b.units[0].hp = b.units[0].max_hp = 10 ** 8
        return b, b.units[0], b.units[1], b.units[2]

    def cast(self, b, mia, ally):
        skill = mia.character.leveled_skill(self.NAME)
        b.execute(mia, Plan(skill, mia.tile, [], heal_target=ally))

    def test_numbers(self):
        for level, mp, pct in ((1, 35, 110), (20, 92, 186)):
            skill = SKILLS[self.NAME].at_level(level)
            self.assertEqual((skill.mp_cost, skill.barrier_percent), (mp, pct))

    def test_every_melee_hit_is_answered(self):
        b, mia, bo, ogre = self.setup()
        matk = mia.stats()["magical_damage"]
        self.cast(b, mia, bo)
        self.assertEqual(mia.mp, 965)
        back = matk * 110 // 100 - 10
        for n, skill in ((1, None), (2, None), (3, SKILLS["Hard Stab"])):
            b.strike(ogre, bo, skill, "hit")
            self.assertEqual(10 ** 6 - ogre.hp, n * back)
        b.strike(ogre, mia, None, "hit")                    # nobody else is covered
        b.evades = lambda *a, **k: True
        b.strike(ogre, bo, None, "hit")                     # an evaded attack does nothing
        self.assertEqual(10 ** 6 - ogre.hp, 3 * back)

    def test_ranged_attacks_are_not_answered(self):
        for level, taken in ((1, 100), (5, 80)):
            b, mia, bo, ogre = self.setup(level, reach=(3, 4))
            self.assertFalse(is_melee(ogre))
            before = bo.hp
            b.strike(ogre, bo, None, "hit")
            plain = before - bo.hp
            self.cast(b, mia, bo)
            before = bo.hp
            b.strike(ogre, bo, None, "hit")
            self.assertGreater(plain, 100)
            self.assertEqual(before - bo.hp, plain * taken // 100)
            self.assertEqual(ogre.hp, 10 ** 6)

    def test_three_full_cycles_and_refresh(self):
        b, mia, bo, _ = self.setup(15)
        moves = bo.stats()["movement"]
        self.cast(b, mia, bo)
        up = []
        for b.cycles in range(1, 7):
            up.append(bo.barrier() is not None)
            self.assertEqual(bo.stats()["movement"], moves + (1 if up[-1] else 0))
        self.assertEqual(up, [True] * 4 + [False] * 2)
        b.cycles = 3
        self.cast(b, mia, bo)
        self.assertEqual(bo.wind_barrier.until, 6)

    def test_gone_with_its_caster_and_stats_as_cast(self):
        b, mia, bo, ogre = self.setup()
        self.cast(b, mia, bo)
        b.strike(ogre, bo, None, "hit")
        first = 10 ** 6 - ogre.hp
        mia.stat_mods["magical_damage"] = 10 ** 5
        b.strike(ogre, bo, None, "hit")
        self.assertEqual(10 ** 6 - ogre.hp, 2 * first)
        b.damage(ogre, mia, 10 ** 9, "hit")
        self.assertFalse(mia.alive)
        self.assertIsNone(bo.barrier())
        b.strike(ogre, bo, None, "hit")
        self.assertEqual(10 ** 6 - ogre.hp, 2 * first)

    def test_breaks_windswept_and_evasion(self):
        for level, breaks in ((9, (0, 0)), (10, (10, 15))):
            b, mia, bo, ogre = self.setup(level)
            self.cast(b, mia, bo)
            ogre.windswept = 1
            b.strike(ogre, bo, None, "hit")
            self.assertEqual((ogre.armor_broken, ogre.shattered), breaks)
            self.assertEqual((ogre.windswept, ogre.skill_timer.left), (0, 4))
        for level, lands in ((19, False), (20, True)):
            b, mia, bo, ogre = self.setup(level)
            self.cast(b, mia, bo)
            b.evades = lambda unit, *a, **k: unit is ogre
            b.strike(ogre, bo, None, "hit")
            self.assertEqual(ogre.hp < 10 ** 6, lands)

    def test_who_casts_it_on_whom(self):
        for strategy, on in (("support", "Bo"), ("guardian", "Bo"), ("turtle", "Mia"),
                             ("aggressive", None), ("focus", None), ("kiting", None)):
            b, mia, bo, ogre = self.setup(strategy=strategy)
            ogre.skill_timer.delay()                        # no Windswept worth putting on
            plan = b.decide(mia)
            cast = plan is not None and plan.skill is not None and plan.skill.name == self.NAME
            self.assertEqual(plan.heal_target.uid if cast else None, on, strategy)
            if cast:
                b.execute(mia, plan)
                again = b.decide(mia)                       # it's up: something else
                self.assertFalse(again is not None and again.skill is not None
                                 and again.skill.name == self.NAME, strategy)
        b, mia, bo, ogre = self.setup()
        mia.mp = 250                                        # Support at 25% MP
        plan = b.decide(mia)
        self.assertIsNone(plan.heal_target if plan is not None else None)

    def test_guardian_follows_the_enemies(self):
        for prey in (0, 1):
            b, mia, bo, ogre = self.setup(strategy="guardian")
            ogre.skill_timer.delay()
            ogre.lock = (mia, bo)[prey]
            self.assertIs(b.decide(mia).heal_target, ogre.lock)

    def test_likely_target_is_who_the_enemies_are_after(self):
        b, mia, bo, first = self.setup(foes=((1, 3), (1, 4)))
        second = b.units[3]
        bo.hp, mia.hp = 500, 400
        self.assertIs(b.likely_target(mia), mia)            # no target yet: the lowest HP
        first.lock = second.lock = bo
        self.assertIs(b.likely_target(mia), bo)             # they stay on theirs
        first.aggro_on, first.aggro_turns = mia.uid, 1
        self.assertIs(b.likely_target(mia), mia)            # Aggro first

    def test_full_battle(self):
        for strategy in ("support", "guardian", "turtle"):
            b, mia, bo, ogre = self.setup(20, strategy=strategy, hp=3000)
            self.assertIn(b.run().winner, ("ally", "enemy"))


class TyphoonTest(unittest.TestCase):
    NAME = "Typhoon"

    def setup(self, level=1, strategy="aggressive", friend=False, hp=10 ** 6, evasion=0):
        c = Character("Mia", attributes={"INT": 50}, strategy=strategy,
                      arts_levels={"wind magic": 15})
        c.equip(Weapon("Staff", "staff", attack=100, element="wind"))
        c.skill_uses[self.NAME] = SKILLS[self.NAME].uses_needed(level)
        party = [(c, (4, 3), None, None)]
        if friend:
            party.append((Character("Bo"), (4, 5), None, None))
        b = Battle(party, [(Enemy("Ogre", {"hp": hp, "magical_defense": 10, "movement": 4,
                                           "evasion": evasion}, skill="Hard Stab"), t)
                           for t in ((0, 0), (0, 7))], random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        b.cycles = 1
        b.units[0].mp = b.units[0].max_mp = 5000
        return b, b.units[0], b.units[len(party):]

    def cast(self, b, m):
        plan = [p for p in b.plans(m, tiles={m.tile}) if p.skill is not None
                and p.skill.name == self.NAME][0]
        b.execute(m, plan)

    def test_numbers(self):
        for level, mp, pct in ((1, 50, 100), (20, 145, 195)):
            skill = SKILLS[self.NAME].at_level(level)
            self.assertEqual((skill.mp_cost, skill.damage_percent, skill.typhoon_hits),
                             (mp, pct, 3))

    def test_three_growing_hits_on_everyone(self):
        b, m, foes = self.setup()
        matk = m.stats()["magical_damage"]
        self.cast(b, m)
        m.stat_mods["magical_damage"] = 10 ** 5              # as at the cast
        uses, mp = m.character.skill_uses[self.NAME], m.mp
        want = matk - 10
        for n in (2, 3, 4, 5):
            self.assertEqual([10 ** 6 - u.hp for u in foes], [want] * 2)
            b.typhoon_ticks()
            want += matk * n - 10 if n <= 3 else 0
        self.assertEqual((m.character.skill_uses[self.NAME], m.mp), (uses, mp))

    def test_caster_dies_and_evasion(self):
        b, m, foes = self.setup(5)
        self.cast(b, m)
        m.hp = 0
        before = foes[0].hp
        foes[0].windswept = 0
        b.evades = lambda unit, *a, **k: unit is foes[0]
        other = foes[1].hp
        b.typhoon_ticks()
        self.assertEqual((foes[0].hp, foes[0].windswept), (before, 0))
        self.assertLess(foes[1].hp, other)

    def test_debuffs(self):
        for level, wind, stagger, dis, slow in ((4, 0, 0, False, False), (5, 1, 0, False, False),
                                                (10, 1, 1, False, False), (15, 1, 1, True, False),
                                                (20, 1, 1, True, True)):
            b, m, (ogre, _) = self.setup(level)
            self.cast(b, m)
            # Stagger only if it was Windswept before the hit
            self.assertEqual((ogre.windswept, ogre.movement.staggered, ogre.disoriented,
                              ogre.slowed), (wind, 0, dis, slow))
            self.assertEqual(ogre.skill_timer.left, 3)
            b.cycle_end_debuffs()
            self.assertEqual((ogre.windswept, ogre.disoriented, ogre.slowed), (wind, False, False))
            b.cycles = 2
            b.typhoon_ticks()
            self.assertEqual((ogre.windswept, ogre.movement.staggered, ogre.disoriented,
                              ogre.slowed), (wind, stagger, dis, slow))
            self.assertEqual(ogre.skill_timer.left, 4 if wind else 3)
            b.cycle_end_debuffs()
            b.cycles = 3
            b.typhoon_ticks()
            self.assertEqual(ogre.skill_timer.left, 4 if wind else 3)     # delayed once only
            b.cycle_end_debuffs()                           # it's over: Windswept ends too
            self.assertEqual(ogre.windswept, 0)

    def test_one_per_caster_no_recast_while_it_hits(self):
        def offered():
            return any(p.skill is not None and p.skill.name == self.NAME for p in b.plans(m))
        b, m, foes = self.setup()
        self.cast(b, m)
        self.assertFalse(offered())
        b.typhoon_ticks()
        self.assertFalse(offered())
        b.typhoon_ticks()
        self.assertTrue(offered())                          # its last hit is done
        self.cast(b, m)
        self.assertEqual((len(b.typhoons), b.typhoons[m.uid].hits), (1, 1))

    def test_who_uses_it(self):
        for strategy, level, uses in (("aggressive", 1, True), ("focus", 1, True),
                                      ("guardian", 4, False), ("guardian", 5, True),
                                      ("support", 5, False), ("kiting", 5, False),
                                      ("turtle", 5, False)):
            b, m, _ = self.setup(level, strategy=strategy, friend=True)
            b.reachable = lambda unit, **k: {unit.tile: []}
            plan = b.decide(m)
            self.assertEqual(plan is not None and plan.skill is not None
                             and plan.skill.name == self.NAME, uses, (strategy, level))

    def test_later_hits_can_win(self):
        b, m, foes = self.setup(hp=600)
        m.hp = m.max_hp = 10 ** 6
        self.assertEqual(b.run().winner, "ally")


class StormwindsTest(unittest.TestCase):
    NAME = "Acva's Primordial Stormwinds"

    def setup(self, level=1, strategy="aggressive", mdef=0, foes=((0, 1), (0, 6)), hp=(10 ** 6, 10 ** 5),
              storms=(), mia=None, **enemy):
        c = mia
        if c is None:
            c = Character("Mia", attributes={"INT": 50}, strategy=strategy,
                          arts_levels={"wind magic": 20})
            c.equip(Weapon("Staff", "staff", attack=100, element="wind"))
            c.skill_uses[self.NAME] = SKILLS[self.NAME].uses_needed(level)
        b = Battle([(c, (4, 3), None, None), (Character("Bo"), (4, 5), None, None)],
                   [(Enemy("Ogre", {"hp": h, "magical_defense": mdef, "movement": 4},
                           skill="Hard Stab", **enemy), t) for t, h in zip(foes, hp)],
                   random.Random(1), storms=storms)
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        b.cycles = 1
        b.units[0].mp = b.units[0].max_mp = 5000
        return b, b.units[0], b.units[1], b.units[2:]

    def cast(self, b, m):
        b.execute(m, Plan(m.character.leveled_skill(self.NAME), m.tile, []))

    def test_numbers(self):
        for level, mp, ignore in ((1, 200, 50), (2, 210, 52.5), (19, 380, 95), (20, 400, 100)):
            skill = SKILLS[self.NAME].at_level(level)
            self.assertEqual((skill.mp_cost, skill.magic_defense_ignore_percent, skill.storm_percent),
                             (mp, ignore, 300))

    def test_strikes_the_highest_hp_now_and_every_cycle_start(self):
        for level, mdef in ((1, 50), (2, 48), (20, 0)):       # of 100 MDEF, what's left
            b, m, _, (big, small) = self.setup(level, mdef=100)
            each = m.stats()["magical_damage"] * 3 - mdef
            self.cast(b, m)
            self.assertEqual((10 ** 6 - big.hp, 10 ** 5 - small.hp), (each, 0))
            big.hp = 10
            b.storm_ticks()
            self.assertEqual((big.hp, 10 ** 5 - small.hp), (10, each))
            self.assertIsInstance(small.hp, int)

    def test_debuffs_stay(self):
        b, m, _, foes = self.setup()
        self.cast(b, m)
        for _ in range(3):
            for u in foes:
                self.assertEqual((u.windswept, u.disoriented, u.slowed, u.sluggish),
                                 (1, True, True, True))
            b.cycle_end_debuffs()
        self.assertFalse(m.disoriented)

    def test_skills_can_be_locked(self):
        b, m, _, (big, small) = self.setup()
        self.cast(b, m)
        self.assertEqual((big.skill_timer.left, small.skill_timer.left), (4, 3))
        b.execute(m, Plan(SKILLS["Wind Blades"].at_level(20), m.tile, [], small,
                          hits=[(small, 1)]))
        self.assertEqual(small.skill_timer.left, 8)
        for _ in range(9):                                   # a boss alone never gets there
            b.storm_ticks()
            self.assertFalse(big.skill_timer.next_turn_uses_skill())

    def test_sluggish_stagger_and_stun(self):
        for level, left in ((4, 2), (5, 1)):
            b, m, _, (big, small) = self.setup(level)
            self.cast(b, m)
            b.storm_ticks()
            seen = []
            b.decide = lambda unit: seen.append(unit.movement.left)
            b.leftover = lambda unit: None
            b.take_turn(small)
            self.assertEqual(seen, [left])
        for level, stunned in ((9, 0), (10, 1)):
            b, m, _, (big, small) = self.setup(level)
            self.cast(b, m)
            self.assertEqual((big.stunned, small.stunned), (stunned, 0))
        b, m, _, (big, _) = self.setup(10, stun_immune=True)
        self.cast(b, m)
        self.assertEqual(big.stunned, 0)

    def test_ally_buffs(self):
        for level, move, eva in ((14, 0, None), (15, 3, None), (20, 3, 95)):
            b, m, bo, _ = self.setup(level)
            before = bo.stats()
            now = (before["movement"], before["evasion"])
            self.cast(b, m)
            self.assertEqual(bo.stats()["movement"], now[0] + move)
            self.assertEqual(bo.stats()["evasion"], now[1] if eva is None else eva)

    def test_rest_of_the_floor_even_if_the_caster_died(self):
        b, m, _, _ = self.setup()
        self.cast(b, m)
        mia = m.character
        b, m, _, (big, _) = self.setup(mia=mia, storms=[mia])
        self.assertTrue(big.disoriented and big.sluggish)
        self.assertNotIn(self.NAME, [s.name for s in m.usable_skills()])    # once per floor
        b = Battle([(Character("Bo"), (4, 5), None, None)],
                   [(Enemy("Ogre", {"hp": 10 ** 6, "movement": 0}), (0, 0))],
                   random.Random(1), storms=[mia])
        b.cycles = 1
        b.evades = lambda *a, **k: False
        b.storm_ticks()
        self.assertLess(b.units[1].hp, 10 ** 6)

    def test_who_casts_it(self):
        for strategy, hp, uses in (("aggressive", 10 ** 6, True), ("focus", 10 ** 6, True),
                                   ("guardian", 10 ** 6, True), ("support", 10 ** 6, True),
                                   ("kiting", 10 ** 6, True), ("turtle", 10 ** 6, False),
                                   ("aggressive", 10, False)):
            b, m, _, _ = self.setup(strategy=strategy, hp=(hp, hp))
            plan = b.decide(m)
            self.assertEqual(plan is not None and plan.skill is not None
                             and plan.skill.name == self.NAME, uses, (strategy, hp))

    def test_dungeon_floor(self):
        import rpg.dungeon as dungeon
        c = Character("Mia", attributes={"INT": 200, "VIT": 5000}, strategy="aggressive",
                      arts_levels={"wind magic": 20})
        c.equip(Weapon("Staff", "staff", attack=100, element="wind"))
        seen, real = [], dungeon.Battle

        def spy(*args, **kw):
            seen.append((kw["floor"], len(kw["storms"])))
            return real(*args, **kw)

        dungeon.Battle = spy
        try:
            foe = Enemy("Ogre", {"hp": 5000, "physical_damage": 1, "movement": 4})
            run = dungeon.DungeonRun([c], dungeon.Dungeon(
                "Cave", 1, [foe], floors=2, lineup=lambda d, f, b, r: [foe]),
                rng=random.Random(1))
            run.mp["Mia"] = 200
            run.run()
        finally:
            dungeon.Battle = real
        self.assertEqual([n for f, n in seen if f == 1], [0, 1, 1, 1, 1])
        self.assertEqual([n for f, n in seen if f == 2][0], 0)


if __name__ == "__main__":
    unittest.main()
