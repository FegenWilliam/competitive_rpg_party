import random
import unittest

from rpg.battle import Battle
from rpg.battlefield import ENEMY_ROW, FRONT_ROW
from rpg.character import Character
from rpg.combat import Enemy
from rpg.dungeon import Dungeon, DungeonRun
from rpg.enemies import TEMPLATES
from rpg.equipment import Weapon
from rpg.trials import (BOSS, MAX_GRADE, NON_BOSS, POOLS, TRIALS, Trial, TrialSet,
                        apply_to_enemy, pool_for, tier_of)


class Dice(object):
    def random(self):
        return 0.99


def hero(name="Ann", **attrs):
    base = {"STR": 0, "INT": 0, "DEX": 0, "VIT": 0, "AGI": 0, "LUK": 0}
    base.update(attrs)
    c = Character(name, attributes=base, strategy="turtle")
    c.equip(Weapon("Sword", "sword", attack=10))
    return c


class TrialDefinitionTest(unittest.TestCase):
    def test_sharpened_blade_grades(self):
        t = TRIALS["Sharpened Blade"]
        self.assertEqual([g["enemy"]["damage"] for g in t.grades][:3], [5, 15, 25])
        self.assertEqual([g["reward"]["exp"] for g in t.grades][:3], [10, 25, 50])
        self.assertEqual(MAX_GRADE, 5)
        self.assertEqual(t.title(5), "Sharpened Blade V")

    def test_grades_get_harder_and_pay_more(self):
        for t in TRIALS.values():
            for key in ("hp", "damage", "pdef", "mdef", "evasion", "skill_damage"):
                values = [g["enemy"].get(key, 0) for g in t.grades]
                if any(v > 0 for v in values):
                    self.assertEqual(values, sorted(values), (t.name, key))
            totals = [sum(v for k, v in g["reward"].items() if k != "guarantee")
                      for g in t.grades]
            self.assertEqual(totals, sorted(set(totals)), t.name)

    def test_enough_trials_for_every_floor(self):
        empty = 0
        for seed in range(100):
            rng, ts = random.Random(seed), TrialSet()
            for floor in range(2, 101):
                name = ts.offer(1, floor, rng)
                if name is None:
                    empty += 1
                else:
                    ts.take(name)
        self.assertEqual(empty, 0)

    def test_every_trial_has_three_grades_and_known_effects(self):
        for t in TRIALS.values():
            self.assertEqual(len(t.grades), MAX_GRADE)
        with self.assertRaises(ValueError):
            Trial("Bad", "", [{"enemy": {"lasers": 1}}] * 3)

    def test_targets(self):
        self.assertTrue(TRIALS["Big Game"].hits(boss=True))
        self.assertFalse(TRIALS["Big Game"].hits(boss=False))
        self.assertFalse(TRIALS["Swarm"].hits(boss=True))
        self.assertTrue(TRIALS["Sharpened Blade"].hits(boss=True))


class PoolTest(unittest.TestCase):
    def test_tiers_of_20_floors(self):
        self.assertEqual([tier_of(f) for f in (1, 20, 21, 40, 41, 100)], [0, 0, 1, 1, 2, 4])

    def test_difficulty_1_has_five_pools_of_real_trials(self):
        self.assertEqual(len(POOLS[1]), 5)
        for pool in POOLS[1]:
            for name in pool:
                self.assertIn(name, TRIALS)

    def test_pool_changes_with_floor(self):
        self.assertIn("Swarm", pool_for(1, 5))
        self.assertNotIn("Legion", pool_for(1, 5))
        self.assertIn("Legion", pool_for(1, 85))


class TrialSetTest(unittest.TestCase):
    def test_grades_replace_not_multiply(self):
        ts = TrialSet()
        ts.take("Sharpened Blade")
        ts.take("Sharpened Blade")
        self.assertEqual(ts.enemy_effects(boss=False)["damage"], 15)
        self.assertEqual(ts.reward_bonus()["exp"], 25)

    def test_different_trials_add_up(self):
        ts = TrialSet()
        ts.take("Sharpened Blade")
        ts.take("Champion's Guard")
        self.assertEqual(ts.enemy_effects(boss=True)["damage"], 15)
        self.assertEqual(ts.enemy_effects(boss=False)["damage"], 5)

    def test_grade_iii_leaves_the_pool(self):
        ts = TrialSet()
        for name in pool_for(1, 1):
            for _ in range(MAX_GRADE):
                ts.take(name)
        self.assertIsNone(ts.offer(1, 2, random.Random(1)))
        with self.assertRaises(ValueError):
            ts.take("Sharpened Blade")

    def test_guarantees_collected(self):
        ts = TrialSet()
        for _ in range(3):
            ts.take("Champion's Guard")
        self.assertEqual(ts.reward_bonus()["guarantee"], ["rare item from the next boss"])
        ts.take("Champion's Guard")
        self.assertEqual(ts.reward_bonus()["guarantee"], [])


class EnemyEffectTest(unittest.TestCase):
    def test_stats_change(self):
        e = Enemy("Goblin", {"hp": 100, "physical_defense": 10, "movement": 4})
        apply_to_enemy(e, {"hp": 25, "pdef": 50, "movement": 1, "evasion": 60, "element": "fire"})
        self.assertEqual((e.stats["hp"], e.stats["physical_defense"], e.stats["movement"]),
                         (125, 15, 5))
        self.assertEqual((e.stats["evasion"], e.stats["evasion_cap"]), (60, 60))
        self.assertEqual(e.element, "fire")

    def test_element_does_not_replace_one(self):
        e = Enemy("Wisp", {}, element="wind")
        apply_to_enemy(e, {"element": "fire"})
        self.assertEqual(e.element, "wind")

    def test_more_damage_after_defense(self):
        def hit(effects):
            e = Enemy("Goblin", {"hp": 100, "physical_damage": 40})
            apply_to_enemy(e, effects)
            b = Battle([(hero(), (FRONT_ROW, 3), None, None)], [(e, (ENEMY_ROW, 3))], Dice())
            a, g = b.units
            return b.hit_amount(g, a, None)
        self.assertEqual(hit({"damage": 25}), hit({}) * 125 // 100)

    def test_skill_more_often(self):
        e = Enemy("Goblin", {"hp": 100}, skill="Hard Stab")
        apply_to_enemy(e, {"skill_every": 1})
        b = Battle([(hero(), (FRONT_ROW, 0), None, None)], [(e, (ENEMY_ROW, 7))], Dice())
        self.assertEqual(b.units[1].skill_timer.every, 2)


class RunTest(unittest.TestCase):
    def dungeon(self):
        boss = Enemy("Imp", {"hp": 1}, boss=True)
        return Dungeon("Cave", 1, [Enemy("Rat", {"hp": 1})], boss=boss, floors=3,
                       rewards=lambda e, f, b: (100, 100, []))

    def test_a_trial_after_each_boss_but_the_last(self):
        run = DungeonRun([hero()], self.dungeon(), rng=random.Random(2))
        run.run()
        self.assertTrue(run.cleared)
        self.assertEqual([h[0] for h in run.trials.history], [1, 2])
        self.assertTrue(all(h[2] for h in run.trials.history))

    def test_passing(self):
        run = DungeonRun([hero()], self.dungeon(), rng=random.Random(2),
                         trial_choice=lambda name, grade, r: False)
        run.run()
        self.assertEqual(run.trials.grades, {})
        self.assertEqual(len(run.trials.history), 2)
        self.assertFalse(any(h[2] for h in run.trials.history))

    def test_reward_bonus_applies_after_taking(self):
        run = DungeonRun([hero()], self.dungeon(), rng=random.Random(3))
        run.trials.take("Sharpened Blade")       # +10% exp
        run.trials.take("Thick Hide")            # +10% gold
        run.fight_next()
        self.assertEqual(run.battles[0].rewards[:2], (110, 110))

    def test_trials_reach_the_lineup(self):
        run = DungeonRun([hero()], Dungeon("Cave", 1, [TEMPLATES["Goblin"]]),
                         rng=random.Random(4))
        for _ in range(3):
            run.trials.take("Swarm")             # III: min +1, max +2
        sizes = set(len(run.dungeon.lineup(1, False, run.rng, 1, 2)) for _ in range(100))
        self.assertEqual(sizes, {3, 4, 5, 6})


if __name__ == "__main__":
    unittest.main()


class PreferenceTest(unittest.TestCase):
    def test_lists(self):
        from rpg.trials import TrialPreference
        p = TrialPreference(take=["Thick Hide"], skip=["Bloodlust"], unlisted="skip")
        self.assertTrue(p("Thick Hide", 1))
        self.assertFalse(p("Bloodlust", 1))
        self.assertFalse(p("Swarm", 1))
        self.assertTrue(TrialPreference()("Swarm", 1))

    def test_bad_lists(self):
        from rpg.trials import TrialPreference
        with self.assertRaises(ValueError):
            TrialPreference(take=["Nope"])
        with self.assertRaises(ValueError):
            TrialPreference(take=["Swarm"], skip=["Swarm"])

    def test_run_uses_it(self):
        from rpg.trials import TrialPreference
        boss = Enemy("Imp", {"hp": 1}, boss=True)
        d = Dungeon("Cave", 1, [Enemy("Rat", {"hp": 1})], boss=boss, floors=6)
        pool = pool_for(1, 2)
        run = DungeonRun([hero()], d, rng=random.Random(5),
                         trial_choice=TrialPreference(skip=pool))
        run.run()
        self.assertEqual(run.trials.grades, {})
