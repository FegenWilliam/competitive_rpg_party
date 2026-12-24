"""Holy spells."""

import random
import unittest

from rpg.battle import Battle, Plan
from rpg.character import Character
from rpg.combat import Enemy
from rpg.dungeon import Dungeon, DungeonRun
from rpg.enemies import EnemyTemplate
from rpg.equipment import Weapon
from rpg.skills import SKILLS


class HealTest(unittest.TestCase):
    def setup(self, level, efficiency=0):
        c = Character("Mia", attributes={"INT": 50}, strategy="support")
        c.equip(Weapon("Staff", "staff", attack=100, stat_bonuses={
            "magical_damage": 1000, "healing_efficiency": efficiency}))
        c.skill_uses["Heal"] = SKILLS["Heal"].uses_needed(level)
        bo = Character("Bo", attributes={"VIT": 500})
        b = Battle([(c, (3, 3), None, None), (bo, (3, 4), None, None)],
                   [(Enemy("Ogre", {"hp": 10 ** 6}), (0, 0))], random.Random(1))
        mia, bo = b.units[:2]
        mia.mp, bo.hp = 1000, 1
        return b, mia, bo, [s for s in mia.usable_skills() if s.name == "Heal"][0]

    def cast(self, b, mia, target, skill):
        before = target.hp
        b.execute(mia, Plan(skill, mia.tile, [], heal_target=target))
        return target.hp - before

    def test_numbers(self):
        for level, mp, flat in ((1, 20, 20), (10, 29, 56), (20, 39, 96)):
            skill = self.setup(level)[3]
            self.assertEqual((skill.mp_cost, skill.heal), (mp, flat))

    def test_amount(self):
        for level, bonus in ((1, 0), (9, 0), (10, 10)):
            b, mia, bo, skill = self.setup(level)
            own = (skill.heal + bo.max_hp * 5 // 100
                   + mia.character.heal_amount(skill, mia.stats()) * 100 // (100 + bonus)
                   - skill.heal)
            self.assertAlmostEqual(self.cast(b, mia, bo, skill), own * (100 + bonus) // 100,
                                   delta=1)

    def test_heals_the_caster(self):
        b, mia, _, skill = self.setup(1)
        mia.hp = 1
        self.assertGreater(self.cast(b, mia, mia, skill), 0)

    def test_efficiency_boosts_only_the_matk_part(self):
        plain, more = (self.setup(1, e) for e in (0, 8))
        a, c = (s[1].character.heal_amount(s[3], s[1].stats(), 1000) for s in (plain, more))
        self.assertAlmostEqual(c - 70, 2 * (a - 70), delta=1)      # 20 + 5% of 1000

    def test_healing_buff_after_it_and_no_stacking(self):
        b, mia, bo, skill = self.setup(4)
        self.cast(b, mia, bo, skill)
        self.assertFalse(mia.buffs)
        b, mia, bo, skill = self.setup(5)
        first = self.cast(b, mia, bo, skill)
        for _ in range(2):                            # the 2nd refresh adds nothing
            bo.hp = 1
            self.assertEqual(self.cast(b, mia, bo, skill), first * 110 // 100)
        b.cycles += 1
        self.assertEqual(mia.stats()["healing_percent"], 10)
        b.cycles += 1
        self.assertEqual(mia.stats().get("healing_percent", 0), 0)

    def test_staggers(self):
        for level, left in ((14, 5), (15, 3), (19, 3), (20, 0)):
            b, mia, bo, skill = self.setup(level)
            bo.movement.stagger(5)
            self.cast(b, mia, bo, skill)
            self.assertEqual(bo.movement.staggered, left, level)
        b, mia, bo, skill = self.setup(15)
        bo.movement.stagger(1)
        self.cast(b, mia, bo, skill)
        self.assertEqual(bo.movement.staggered, 0)

    def test_old_mini_heal_progress(self):
        data = Character("Mia").to_dict()
        data["skill_uses"], data["seen_skills"] = {"Mini-Heal": 12}, ["Mini-Heal"]
        c = Character.from_dict(data)
        self.assertEqual((c.skill_uses, c.seen_skills), ({"Heal": 12}, {"Heal"}))


class MassHealTest(unittest.TestCase):
    """MATK 1000 + 100 (staff), allies with 1000 Max HP."""

    def setup(self, level, healing=0, efficiency=0, strategy="support",
              tiles=((3, 4), (3, 5), (4, 4))):
        c = Character("Mia", strategy=strategy, arts_levels={"holy magic": 5})
        c.equip(Weapon("Staff", "staff", attack=100, stat_bonuses={
            "magical_damage": 1000, "healing_percent": healing,
            "healing_efficiency": efficiency}))
        c.skill_uses["Mass Heal"] = SKILLS["Mass Heal"].uses_needed(level)
        party = [(c, (3, 3), None, None)] + [
            (Character("A%d" % i), t, None, None) for i, t in enumerate(tiles)]
        b = Battle(party, [(Enemy("Ogre", {"hp": 10 ** 6}), (0, 0))], random.Random(1))
        mia, allies = b.units[0], b.units[1:-1]
        mia.mp = 1000
        for u in allies:
            u.max_hp, u.hp = 1000, 100
        return b, mia, allies, [s for s in mia.usable_skills() if s.name == "Mass Heal"][0]

    def amounts(self, *args, **kw):
        b, mia, allies, skill = self.setup(*args, **kw)
        b.execute(mia, Plan(skill, mia.tile, [], heal_target=allies[0], center=(3, 4)))
        return [u.hp - 100 for u in allies]

    def test_numbers(self):
        for level, mp, flat in ((1, 30, 15), (10, 39, 60), (20, 49, 110)):
            skill = self.setup(level)[3]
            self.assertEqual((skill.mp_cost, skill.heal, skill.level), (mp, flat, 5))

    def test_amounts(self):
        # own = 3% of 1000 + flat + 5% of 1100
        for level, healing, efficiency, middle, side in (
                (1, 0, 0, 100, 100),
                (5, 0, 0, 180, 120),                     # own 120; x 1.5
                (14, 10, 0, 272, 181),                   # own 165; + 10%
                (15, 10, 0, 331, 221),                   # own 170; + 10% + 20%
                (19, 0, 5, 441, 294),                 # own 105 + 30 + 110: 5% + 5% of MATK
                (20, 0, 5, 549, 366),                 # own 110 + 30 + 165: 5% + 2 x 5%
                (20, 10, 0, 380, 253)):               # own 195; + 10% + 20%
            self.assertEqual(self.amounts(level, healing, efficiency),
                             [middle, side, side], (level, healing, efficiency))

    def test_only_the_area_and_the_caster_too(self):
        b, mia, allies, skill = self.setup(1, tiles=((3, 4), (3, 7)))
        mia.hp = 1
        b.execute(mia, Plan(skill, mia.tile, [], heal_target=allies[0], center=(3, 4)))
        self.assertGreater(mia.hp, 1)
        self.assertEqual(allies[1].hp, 100)

    def test_one_random_debuff_each_from_level_10(self):
        lost = set()
        for level, left in ((9, 3), (10, 2)):
            for seed in range(12):
                b, mia, allies, skill = self.setup(level)
                b.rng = random.Random(seed)
                for u in allies[:2]:
                    u.poison, u.disoriented, u.stunned = [(5, "E 1")], True, 1
                b.execute(mia, Plan(skill, mia.tile, [], heal_target=allies[0], center=(3, 4)))
                for u in allies[:2]:
                    self.assertEqual(len(b.debuffs(u)), left)
                    lost |= {"poison", "stun", "disoriented"} - set(b.debuffs(u))
        self.assertEqual(lost, {"poison", "stun", "disoriented"})

    def test_curing_armor_break_gives_the_defense_back(self):
        b, _, allies, _ = self.setup(1)
        u = allies[0]
        u.stat_mods["physical_defense"] = 50
        before = u.stats()["physical_defense"]
        u.stat_mods["physical_defense"] -= 20
        u.armor_broken, u.breaks = 20, [("physical_defense", 20, "x", 1),
                                        ("magical_defense", 5, "x", 1)]
        b.cure(u, "armor break")
        self.assertEqual(u.stats()["physical_defense"], before)
        self.assertEqual([x[0] for x in u.breaks], ["magical_defense"])

    def test_support_and_guardian_use_it_for_2_or_more(self):
        for strategy in ("support", "guardian"):
            b, mia, allies, _ = self.setup(1, strategy=strategy)
            plan = b.decide(mia)
            self.assertEqual(plan.skill.name, "Mass Heal", strategy)
            b.execute(mia, plan)
            self.assertTrue(all(u.hp > 100 for u in allies))
            for u in allies[1:]:
                u.hp = u.max_hp
            mia.hp = mia.max_hp
            self.assertEqual(b.decide(mia).skill.name, "Heal", strategy)


class HealingPoolTest(unittest.TestCase):
    """MATK 1000 + 100 (staff), allies with 1000 Max HP and 100 HP."""

    def setup(self, level, strategy="support", at=(3, 5), ogre=(0, 0)):
        c = Character("Mia", strategy=strategy, arts_levels={"holy magic": 10})
        c.equip(Weapon("Staff", "staff", attack=100, stat_bonuses={"magical_damage": 1000}))
        c.skill_uses["Healing Pool"] = SKILLS["Healing Pool"].uses_needed(level)
        b = Battle([(c, (4, 3), None, None), (Character("Bo", strategy="focus"), at, None, None)],
                   [(Enemy("Ogre", {"hp": 10 ** 6, "movement": 0}), ogre)], random.Random(1))
        mia, bo = b.units[:2]
        b.cycles, mia.mp = 1, 1000
        bo.max_hp, bo.hp = 1000, 100
        return b, mia, bo, [s for s in mia.usable_skills() if s.name == "Healing Pool"][0]

    def cast(self, b, mia, skill, tile=(3, 5)):
        b.execute(mia, Plan(skill, mia.tile, [], center=tile))

    def test_numbers(self):
        for level, mp, flat in ((1, 50, 40), (10, 68, 130), (20, 88, 230)):
            skill = self.setup(level)[3]
            self.assertEqual((skill.mp_cost, skill.heal, skill.level), (mp, flat, 10))

    def test_once_per_cycle_for_five_cycles(self):
        b, mia, bo, skill = self.setup(1)
        self.cast(b, mia, skill)
        self.assertEqual(bo.hp, 100 + 145)            # 50 + 40 + 55, at the cast
        b.pool_heal(bo)
        self.assertEqual(bo.hp, 245)
        for _ in range(5):
            self.assertTrue(b.pools)
            bo.hp = 100
            b.cycles += 1
            b.pool_ticks()
            self.assertEqual(bo.hp, 245)
        self.assertFalse(b.pools)

    def test_level_15_healing(self):
        for level, want in ((14, 50 + 170 + 55), (15, (50 + 180 + 55) * 130 // 100)):
            b, mia, bo, skill = self.setup(level)
            self.cast(b, mia, skill)
            self.assertEqual(bo.hp - 100, want)

    def test_walking_over_it(self):
        b, mia, bo, skill = self.setup(1, at=(3, 4))
        self.cast(b, mia, skill)
        self.assertEqual(bo.hp, 100)
        bo.movement.left = 2
        b.move(bo, [(3, 5), (3, 6)])
        self.assertEqual((bo.tile, bo.hp), ((3, 6), 245))

    def test_detour_and_as_short_a_way(self):
        b, mia, bo, skill = self.setup(1, at=(3, 4))
        self.cast(b, mia, skill)
        bo.movement.left = 2
        b.pool_detour(bo)
        self.assertEqual((bo.tile, bo.hp), ((3, 4), 245))      # there and back
        bo.hp, bo.movement.left = 1000, 2
        b.cycles += 1
        b.pool_detour(bo)
        self.assertEqual(bo.movement.left, 2)                  # not hurt
        bo.hp = 100
        b.move(bo, [(2, 4), (2, 5)])                           # over (3, 5) instead
        self.assertEqual((bo.tile, bo.hp), ((2, 5), 245))

    def test_not_for_enemies(self):
        b, mia, _, skill = self.setup(1)
        ogre = b.units[-1]
        ogre.hp = 1
        self.cast(b, mia, skill, ogre.tile)
        self.assertEqual(ogre.hp, 1)

    def test_debuff_and_blessed(self):
        for level, cured, blessed in ((4, False, False), (5, True, False), (10, True, True)):
            b, mia, bo, skill = self.setup(level)
            bo.disoriented = True
            self.cast(b, mia, skill)
            self.assertEqual((not bo.disoriented, bo.blessed), (cured, blessed))
        b.pools, before = {}, bo.hp
        b.cycles += 1
        for _ in range(2):                                     # once, then it's gone
            b.pool_ticks()
            self.assertEqual((bo.hp, bo.blessed), (before + 50, False))

    def test_second_tile_at_20(self):
        seen = set()
        for seed in range(30):
            b, mia, _, skill = self.setup(20)
            b.rng = random.Random(seed)
            self.cast(b, mia, skill)
            seen |= set(b.pools) - {(3, 5)}
            self.assertEqual(len(b.pools), 2)
        self.assertEqual(seen, {(2, 5), (4, 5), (3, 4), (3, 6)})
        b, mia, _, skill = self.setup(19)
        self.cast(b, mia, skill)
        self.assertEqual(list(b.pools), [(3, 5)])

    def test_once_per_cycle_for_each_caster(self):
        b, mia, bo, skill = self.setup(20)
        self.cast(b, mia, skill)
        first, other = bo.hp, [t for t in b.pools if t != (3, 5)][0]
        bo.movement.left = 1
        b.move(bo, [other])
        self.assertEqual(bo.hp, first)                # her 2nd tile: not this Cycle
        self.cast(b, mia, skill, bo.tile)
        self.assertEqual(bo.hp, first)                # nor a new pool of hers
        bo.hp = 100
        b.set_pool(b.units[1], skill, bo.tile)        # another caster's pool
        self.assertGreater(bo.hp, 100)

    def test_support_casts_one_at_a_time(self):
        b, mia, bo, _ = self.setup(10)
        plan = b.decide(mia)
        self.assertEqual((plan.skill.name, plan.center), ("Healing Pool", bo.tile))
        b.execute(mia, plan)
        bo.hp = 100
        self.assertNotEqual(b.decide(mia).skill.name, "Healing Pool")


class PurifyTest(unittest.TestCase):
    def setup(self, level):
        c = Character("Mia", attributes={"INT": 50}, strategy="support",
                      character_class="Cleric Adept")
        c.class_ranks = {"Cleric Adept": 5}
        c.equip(Weapon("Staff", "staff", attack=100, stat_bonuses={"mp": 1000}))
        c.skill_uses["Purify"] = SKILLS["Purify"].uses_needed(level)
        bo = Character("Bo", attributes={"VIT": 500, "INT": 200})
        b = Battle([(c, (3, 3), None, None), (bo, (3, 4), None, None)],
                   [(Enemy("Ogre", {"hp": 10 ** 6}), (0, 0))], random.Random(1))
        mia, bo = b.units[:2]
        b.cycles, bo.hp, bo.mp = 1, 1, 0
        skill = [s for s in mia.usable_skills() if s.name == "Purify"][0]
        bo.poison = [(5, "Ogre")]
        b.execute(mia, Plan(skill, mia.tile, [], heal_target=bo))
        return b, mia, bo, skill

    def test_skill_gains(self):
        # level: MP, Blessed, % back, repeats
        for level, mp, blessed, percent, repeats in (
                (1, 50, False, 0, 0), (5, 62, True, 0, 0), (10, 77, True, 5, 0),
                (15, 92, True, 5, 1), (20, 107, True, 5, 2)):
            b, mia, bo, skill = self.setup(level)
            self.assertEqual(mia.max_mp - mia.mp, mp)      # Efficient Healing doesn't count
            self.assertEqual((bo.poison, bo.blessed), ([], blessed))
            self.assertEqual((bo.hp, bo.mp), (1 + bo.max_hp * percent // 100,
                                              bo.max_mp * percent // 100))
            spent, restored = mia.mp, 0
            for cycle in range(1, 6):
                b.cycles = cycle
                bo.hp, bo.mp, bo.blessed, bo.poison = 1, 0, False, [(5, "Ogre")]
                b.purify_repeats()
                again = 2 <= cycle <= 1 + repeats          # cast in Cycle 1
                self.assertEqual((bo.poison == [], bo.blessed), (again, again))
                self.assertEqual(bo.hp > 1, again)
                self.assertEqual(bo.mp > 0, again)
            self.assertEqual(mia.mp, spent)
            self.assertEqual(b.purifies, {})

    def test_goes_on_without_the_caster_but_not_on_the_dead(self):
        b, mia, bo, _ = self.setup(20)
        mia.hp, b.cycles, bo.hp = 0, 2, 1
        b.purify_repeats()
        self.assertGreater(bo.hp, 1)
        bo.hp, b.cycles = 0, 3
        b.purify_repeats()
        self.assertEqual((bo.hp, b.purifies), (0, {}))

    def test_a_recast_starts_over(self):
        b, mia, bo, skill = self.setup(15)
        b.cycles = 2
        b.execute(mia, Plan(skill, mia.tile, [], heal_target=bo))
        bo.hp = 1
        b.purify_repeats()
        self.assertEqual(bo.hp, 1)
        b.cycles = 3
        b.purify_repeats()
        self.assertGreater(bo.hp, 1)

    def test_golem_only_loses_debuffs(self):
        b, mia, bo, skill = self.setup(10)
        bo.hp, bo.mp, bo.blessed, bo.poison = 1, 0, False, [(5, "Ogre")]
        real = type(bo).is_golem
        try:
            type(bo).is_golem = property(lambda u: u is bo)
            b.apply_purify(bo, skill)
        finally:
            type(bo).is_golem = real
        self.assertEqual((bo.hp, bo.mp, bo.blessed, bo.poison), (1, 0, False, []))


class RevivalTest(unittest.TestCase):
    """MATK 1000 + 100 (staff), a dead ally with 1000 Max HP."""

    def setup(self, level, strategy="support", extra=0):
        c = Character("Mia", strategy=strategy, arts_levels={"holy magic": 15})
        c.equip(Weapon("Staff", "staff", attack=100, stat_bonuses={
            "magical_damage": 1000, "extra_attack": extra}))
        c.skill_uses["Revival"] = SKILLS["Revival"].uses_needed(level)
        b = Battle([(c, (3, 3), None, None), (Character("Bo", strategy="focus"), (2, 4), None, None)],
                   [(Enemy("Ogre", {"hp": 10 ** 6, "physical_damage": 1}), (0, 0))],
                   random.Random(1))
        mia, bo, ogre = b.units
        b.cycles, mia.mp = 1, 1000
        bo.max_hp = 1000
        b.damage(ogre, bo, 10 ** 6, "Club")
        return b, mia, bo, [s for s in mia.usable_skills() if s.name == "Revival"][0]

    def cast(self, b, mia, bo, skill, tile=(4, 4)):
        b.execute(mia, Plan(skill, mia.tile, [], heal_target=bo, center=tile))

    def test_hp_and_mp(self):
        for level, mp, hp in ((1, 80, 50 + 110), (14, 119, 180 + 110), (15, 122, 190 + 220),
                              (20, 137, 240 + 220)):
            b, mia, bo, skill = self.setup(level)
            self.assertFalse(bo.alive)
            self.cast(b, mia, bo, skill)
            self.assertEqual((skill.mp_cost, bo.hp, bo.tile, skill.level), (mp, hp, (4, 4), 15))

    def test_comes_back_clean(self):
        b, mia, bo, skill = self.setup(1)
        bo.stunned, bo.poison, bo.buffs = 1, [(5, "Ogre")], {"Focus": ({"crit_rate": 5}, 99)}
        self.cast(b, mia, bo, skill)
        self.assertEqual((b.debuffs(bo), bo.buffs, bo.sanctified), ([], {}, None))

    def test_blessed_from_5(self):
        for level, blessed in ((4, False), (5, True)):
            b, mia, bo, skill = self.setup(level)
            self.cast(b, mia, bo, skill)
            self.assertEqual(bo.blessed, blessed)

    def test_sanctified_from_10(self):
        for level, holds in ((9, False), (10, True)):
            b, mia, bo, skill = self.setup(level)
            self.cast(b, mia, bo, skill)
            self.assertEqual(bo.sanctified is not None, holds)
        ogre = b.units[-1]
        b.apply_break(bo, "physical_defense", 30, ogre)
        bo.stunned = 1
        b.sanctify()                                  # the Stun goes, the other stays
        self.assertEqual((bo.stunned, bo.armor_broken, bo.sanctified), (0, 30, None))
        bo.stunned = 1
        b.sanctify()
        self.assertEqual(bo.stunned, 1)               # used up

    def test_sanctified_in_a_real_attack(self):
        b, mia, bo, skill = self.setup(10)
        self.cast(b, mia, bo, skill)
        ogre = b.units[-1]
        ogre.enemy.armor_break = 30                   # Trial: Armor Breaker
        b.evades = lambda *a, **k: False
        bo.hp = 1000
        b.strike(ogre, bo, None, "Club", amount=[5])
        self.assertEqual((bo.armor_broken, bo.sanctified), (0, None))
        b.strike(ogre, bo, None, "Club", amount=[5])
        self.assertEqual(bo.armor_broken, 30)

    def test_double_damage_at_20_for_3_cycles(self):
        b, mia, bo, skill = self.setup(20)
        self.cast(b, mia, bo, skill)
        self.assertEqual(bo.stats()["damage_bonus"], 100)
        b.cycles += 3
        self.assertEqual(bo.stats()["damage_bonus"], 100)
        b.cycles += 1
        self.assertEqual(bo.stats().get("damage_bonus", 0), 0)

    def test_support_and_guardian_revive_first(self):
        for strategy, uses in (("support", True), ("guardian", True), ("aggressive", False)):
            b, mia, bo, _ = self.setup(1, strategy, extra=20)   # not a Bolt first
            mia.hp = 1
            plan = b.next_plan(mia, False)
            name = plan.skill.name if plan is not None and plan.skill is not None else None
            self.assertEqual(name == "Revival", uses, strategy)
            if uses:
                b.move(mia, plan.path)
                b.execute(mia, plan)
                self.assertTrue(bo.alive)
                self.assertNotEqual(bo.tile, mia.tile)

    def run_with_a_dead_ally(self):
        mia = self.setup(1)[1].character
        bo = Character("Bo", attributes={"VIT": 100}, strategy="aggressive")
        foe = EnemyTemplate("Slime", "physical", attack=1, hp=5000)
        run = DungeonRun([bo, mia], Dungeon("Cave", 1, [foe], boss=foe), rng=random.Random(1))
        run.hp["Bo"] = 0                              # died in an earlier battle
        return run, bo, mia

    def test_dead_from_an_earlier_battle(self):
        run, bo, mia = self.run_with_a_dead_ally()
        run.mp["Mia"] = 1000
        run.fight_next()
        self.assertGreater(run.hp["Bo"], 0)
        self.assertEqual(mia.skill_uses["Revival"], 1)

    def test_stays_dead_without_it(self):
        run, bo, mia = self.run_with_a_dead_ally()
        run.mp["Mia"] = 0
        run.fight_next()
        self.assertEqual(run.hp["Bo"], 0)
        run, bo, mia = self.run_with_a_dead_ally()
        run.mp["Mia"], bo.no_revive = 1000, True      # The World's Time, earlier
        run.fight_next()
        self.assertEqual(run.hp["Bo"], 0)

    def test_who_cannot(self):
        b, mia, bo, _ = self.setup(1)
        bo.no_revive = True                           # The World's Time
        self.assertIsNone(b.revive_plan(mia))


class SanctuaryTest(unittest.TestCase):
    def setup(self, level, strategy="support", boss=True, attack=1):
        c = Character("Mia", strategy=strategy, arts_levels={"holy magic": 20})
        c.equip(Weapon("Staff", "staff", attack=100, stat_bonuses={"mp": 2000}))
        c.skill_uses["Clementis's Sanctuary"] = SKILLS["Clementis's Sanctuary"].uses_needed(level)
        b = Battle([(c, (4, 3), None, None), (Character("Bo", strategy="focus"), (4, 5), None, None)],
                   [(Enemy("Ogre", {"hp": 10 ** 6, "physical_damage": attack}, boss=boss), (0, 0))],
                   random.Random(1))
        mia, bo, ogre = b.units
        b.cycles = 1
        bo.max_hp = bo.hp = 1000
        return b, mia, bo, ogre

    def cast(self, *args, **kw):
        b, mia, bo, ogre = self.setup(*args, **kw)
        skill = [s for s in mia.usable_skills() if s.sanctuary_cycles][0]
        b.execute(mia, Plan(skill, mia.tile, []))
        return b, mia, bo, ogre

    def test_numbers(self):
        for level, mp, heal, life, saves in (
                (1, 200, 50, 80, 1), (4, 320, 60, 80, 1), (10, 560, 70, 100, 1),
                (15, 760, 80, 100, 2), (20, 960, 100, 100, 3)):
            skill = self.setup(level)[1].character.leveled_skill("Clementis's Sanctuary")
            self.assertEqual((skill.mp_cost, skill.sanctuary_heal, skill.sanctuary_life,
                              skill.sanctuary_saves), (mp, heal, life, saves))

    def test_heals_at_five_cycle_starts(self):
        b, mia, bo, _ = self.cast(1)
        for healed in (500, 500, 500, 500, 500, 0):
            bo.hp = 100
            b.cycles += 1
            b.sanctuary_ticks()
            self.assertEqual(bo.hp, 100 + healed)

    def test_saves(self):
        for level, saves, hp, mp in ((1, 1, 800, False), (10, 1, 1000, True), (15, 2, 1000, True),
                                     (20, 3, 1000, True)):
            b, mia, bo, ogre = self.cast(level)
            for _ in range(saves):
                bo.max_mp, bo.mp = 50, 0
                b.damage(ogre, bo, 10 ** 6, "Club")
                self.assertEqual((bo.hp, bo.mp), (hp, 50 if mp else 0))
            b.damage(ogre, bo, 10 ** 6, "Club")
            self.assertFalse(bo.alive)
            b.damage(ogre, mia, 10 ** 6, "Club")
            self.assertTrue(mia.alive)                # counted for each ally

    def test_dead_allies_use_a_save_to_come_back(self):
        for level, hp, left in ((1, 800, 0), (10, 1000, 0), (20, 1000, 2)):
            b, mia, bo, ogre = self.setup(level)
            bo.max_mp, bo.mp = 50, 0
            b.damage(ogre, bo, 10 ** 6, "Club")
            ogre.tile = (4, 5)                        # stands where Bo fell
            skill = [s for s in mia.usable_skills() if s.sanctuary_cycles][0]
            b.execute(mia, Plan(skill, mia.tile, []))
            self.assertEqual((bo.hp, bo.mp), (hp, 50 if level >= 10 else 0))
            self.assertEqual(abs(bo.tile[0] - 4) + abs(bo.tile[1] - 5), 1)
            for _ in range(left):
                b.damage(ogre, bo, 10 ** 6, "Club")
                self.assertTrue(bo.alive)
            b.damage(ogre, bo, 10 ** 6, "Club")
            self.assertFalse(bo.alive)

    def test_no_coming_back_from_the_worlds_time(self):
        b, mia, bo, ogre = self.setup(1)
        b.damage(ogre, bo, 10 ** 6, "Club")
        bo.no_revive = True
        skill = [s for s in mia.usable_skills() if s.sanctuary_cycles][0]
        b.execute(mia, Plan(skill, mia.tile, []))
        self.assertFalse(bo.alive)

    def test_a_dead_ally_counts_as_in_danger(self):
        b, mia, bo, ogre = self.setup(1)
        b.damage(ogre, bo, 10 ** 6, "Club")
        self.assertEqual(b.decide(mia).skill.name, "Clementis's Sanctuary")

    def test_debuffs_from_5(self):
        for level, left in ((4, ["stun", "poison"]), (5, [])):
            b, mia, bo, _ = self.cast(level)
            bo.stunned, bo.poison = 1, [(5, "Ogre 1")]
            b.cycles += 1
            b.sanctuary_ticks()
            self.assertEqual(b.debuffs(bo), left)

    def test_not_for_enemies_and_goes_on_without_the_caster(self):
        b, mia, bo, ogre = self.cast(1)
        b.damage(bo, ogre, 10 ** 7, "Sword")
        self.assertFalse(ogre.alive)
        for _ in range(2):
            b.damage(ogre, mia, 10 ** 6, "Club")
        self.assertFalse(mia.alive)
        bo.hp, b.cycles = 1, 2
        b.sanctuary_ticks()
        self.assertEqual(bo.hp, 501)

    def test_once_per_floor(self):
        b, mia, _, _ = self.cast(1)
        self.assertFalse([s for s in mia.usable_skills() if s.sanctuary_cycles])

    def test_when(self):
        for strategy, boss, hurt, uses in (
                ("support", True, 1, True), ("guardian", True, 1, True),
                ("support", True, 0, False), ("support", False, 1, False),
                ("support", False, 2, True), ("aggressive", True, 2, False)):
            b, mia, bo, _ = self.setup(1, strategy, boss)
            for u in (bo, mia)[:hurt]:
                u.hp = u.max_hp // 10
            plan = b.decide(mia)
            name = plan.skill.name if plan is not None and plan.skill is not None else None
            self.assertEqual(name == "Clementis's Sanctuary", uses, (strategy, boss, hurt))


if __name__ == "__main__":
    unittest.main()
