import random
import unittest

from rpg.battle import Battle
from rpg.battlefield import ENEMY_ROW, FRONT_ROW
from rpg.character import Character
from rpg.combat import Enemy
from rpg.enemies import EnemyTemplate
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
            self.assertEqual(totals, sorted(totals), t.name)     # never pays less

    def test_enough_trials_for_every_floor(self):
        empty = 0
        for seed in range(100):
            rng, ts = random.Random(seed), TrialSet()
            for floor in range(2, 101):
                offered = ts.offer(1, floor, rng)
                if not offered:
                    empty += 1
                else:
                    ts.take(offered[0])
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
        self.assertEqual(ts.offer(1, 2, random.Random(1)), [])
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

    def test_more_damage_is_a_damage_boost(self):
        """Floor Trial damage % goes in the enemy's % Damage pool (before
        defense)."""
        def hit(effects):
            e = Enemy("Goblin", {"hp": 100, "physical_damage": 40})
            apply_to_enemy(e, effects)
            b = Battle([(hero(), (FRONT_ROW, 3), None, None)], [(e, (ENEMY_ROW, 3))], Dice())
            a, g = b.units
            return b.hit_amount(g, a, None), a.stats()["physical_defense"]
        boosted, pdef = hit({"damage": 25})
        self.assertEqual(boosted, max(1, 40 * 125 // 100 - pdef))
        self.assertEqual(hit({})[0], max(1, 40 - pdef))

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
        self.assertTrue(all(len(h[1]) == 3 and h[2] in h[1] for h in run.trials.history))

    def test_passing(self):
        run = DungeonRun([hero()], self.dungeon(), rng=random.Random(2),
                         trial_choice=lambda offered, r: None)
        run.run()
        self.assertEqual(run.trials.grades, {})
        self.assertEqual(len(run.trials.history), 2)
        self.assertTrue(all(h[2] is None for h in run.trials.history))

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


class BalancePassTest(unittest.TestCase):
    def values(self, name, key, side="enemy"):
        return [g[side].get(key, 0) for g in TRIALS[name].grades]

    def test_designer_numbers(self):
        self.assertEqual(self.values("Scouts", "initiative"), [1, 2, 2, 2, 3])
        self.assertEqual(self.values("Scouts", "evasion"), [0, 0, 2, 4, 4])
        self.assertEqual(self.values("Scouts", "exp", "reward")[4], 50)
        self.assertEqual(self.values("Slippery", "evasion"), [2, 4, 6, 8, 10])
        self.assertEqual(self.values("Ambush", "evasion"), [5, 5, 5, 5, 10])
        self.assertEqual(self.values("Phantom Step", "evasion"), [5, 8, 10, 15, 20])
        for r in ("exp", "gold"):
            self.assertEqual(self.values("Phantom Step", r, "reward"), [20, 40, 60, 80, 100])
        for r in ("exp", "gold", "loot"):
            self.assertEqual(self.values("Overlord", r, "reward"), [50, 100, 150, 200, 200])
            self.assertEqual(self.values("Titan", r, "reward"), [20, 40, 60, 80, 100])
        self.assertEqual(TRIALS["Overlord"].grade(5)["reward"]["guarantee"],
                         "3 legendary items from the next boss")
        self.assertEqual(TRIALS["Titan"].grade(5)["reward"]["guarantee"],
                         "2 legendary items from the next boss")

    def test_new_trials_in_their_floors(self):
        self.assertIn("Earthen", pool_for(1, 41))
        self.assertIn("Armor Breaker", pool_for(1, 61))
        self.assertIn("Glass Body", pool_for(1, 81))
        self.assertEqual(TRIALS["Glass Body"].grade(5)["reward"]["guarantee"],
                         "epic item from the next boss")

    def test_glass_body(self):
        e = Enemy("Goblin", {"hp": 100, "physical_damage": 20, "physical_defense": 8,
                             "magical_defense": 4})
        apply_to_enemy(e, {"glass": 1, "pdef": 50})
        self.assertEqual((e.stats["physical_defense"], e.stats["magical_defense"]), (0, 0))
        self.assertEqual(e.stats["physical_damage"], 20 + 12 + 4)
        lich = Enemy("Lich", {"magical_damage": 30, "physical_defense": 5, "magical_defense": 5},
                     damage_type="magical")
        apply_to_enemy(lich, {"glass": 1})
        self.assertEqual(lich.stats["magical_damage"], 40)

    def test_armor_breaker(self):
        e = Enemy("Goblin", {"hp": 100, "physical_damage": 10})
        apply_to_enemy(e, {"armor_break": 3})
        tank = hero(VIT=0, STR=40)
        b = Battle([(tank, (FRONT_ROW, 3), None, None)], [(e, (ENEMY_ROW, 3))], Dice())
        a, g = b.units
        pdef = a.stats()["physical_defense"]
        b.strike(g, a, None, "Basic Attack")
        b.strike(g, a, None, "Basic Attack")
        self.assertEqual(a.stats()["physical_defense"], max(0, pdef - 6))

    def test_earthen_staggers_with_skills(self):
        e = Enemy("Goblin", {"hp": 100, "physical_damage": 10}, skill="Hard Stab")
        apply_to_enemy(e, TrialSet().enemy_effects(False, extra="Earthen"))
        self.assertEqual(e.element, "earth")
        b = Battle([(hero(), (FRONT_ROW, 3), None, None)], [(e, (ENEMY_ROW, 3))], Dice())
        a, g = b.units
        for _ in range(3):
            b.take_turn(g)
        self.assertEqual(a.movement.staggered, 1)


class SecretTest(unittest.TestCase):
    def test_overlord_v_and_titan_v(self):
        from rpg.trials import secret_rewards
        self.assertEqual(secret_rewards(1, {"Overlord": 5, "Titan": 4}), [])
        self.assertEqual(secret_rewards(1, {"Overlord": 5, "Titan": 5}),
                         [("Hell Crowned", "a 4th Dungeon Reward Chest")])
        self.assertEqual(secret_rewards(2, {"Overlord": 5, "Titan": 5}), [])

    def test_given_on_a_clear(self):
        boss = Enemy("Imp", {"hp": 1}, boss=True)
        d = Dungeon("Cave", 1, [Enemy("Rat", {"hp": 1})], boss=boss, floors=2)
        champ = Character("Champ", attributes={"STR": 100, "INT": 0, "DEX": 0, "VIT": 100,
                                               "AGI": 0, "LUK": 0}, strategy="aggressive")
        champ.equip(Weapon("Big Sword", "sword", attack=500))
        run = DungeonRun([champ], d, rng=random.Random(1),
                         trial_choice=lambda offered, r: None)
        for _ in range(5):
            run.trials.take("Overlord")
            run.trials.take("Titan")
        run.run()
        self.assertTrue(run.cleared)
        self.assertEqual(run.secret_rewards, [("Hell Crowned", "a 4th Dungeon Reward Chest")])


class GuaranteeTest(unittest.TestCase):
    def test_every_guarantee_text_has_its_bundles(self):
        from rpg.trials import GUARANTEED_BUNDLES
        texts = [g["reward"]["guarantee"] for t in TRIALS.values()
                 for g in (t.grade(n) for n in range(1, 6)) if "guarantee" in g["reward"]]
        self.assertTrue(texts)
        self.assertTrue(all(text in GUARANTEED_BUNDLES for text in texts))

    def test_next_boss_drops_it_once(self):
        champ = Character("Champ", attributes={"STR": 100, "INT": 0, "DEX": 0, "VIT": 10 ** 4,
                                               "AGI": 0, "LUK": 0}, strategy="aggressive")
        champ.equip(Weapon("Big Sword", "sword", attack=10 ** 6))
        d = Dungeon("Cave", 1, [EnemyTemplate("Rat", "physical", attack=1, hp=1)],
                    boss=EnemyTemplate("Imp", "physical", attack=1, hp=1, boss=True), floors=3)
        run = DungeonRun([champ], d, rng=random.Random(1),
                         trial_choice=lambda offered, r: "Overlord" if len(r.battles) == 5 else None)
        run.trials.offer = lambda *a, **k: ["Overlord"] if run.trials.grades["Overlord"] < 5 else []
        for _ in range(4):
            run.trials.take("Overlord")
        from rpg import dungeon
        old = dungeon.BUNDLE_DROP_PERCENT, dungeon.weights_for, dungeon.SURE_BUNDLE_FLOORS
        dungeon.SURE_BUNDLE_FLOORS = ()
        dungeon.BUNDLE_DROP_PERCENT = (0, 0)
        dungeon.weights_for = lambda *a: {"Overlord": 1}      # not offered this early
        try:
            run.run()
        finally:
            (dungeon.BUNDLE_DROP_PERCENT, dungeon.weights_for,
             dungeon.SURE_BUNDLE_FLOORS) = old
        self.assertEqual([len(b.rewards[2]) for b in run.battles], [0] * 9 + [3] + [0] * 5)
        self.assertEqual(set(b.rarity for b in run.loot), {"legendary"})


class RarityTest(unittest.TestCase):
    def test_every_trial_in_a_bucket_has_a_weight(self):
        from rpg.trials import WEIGHTS
        for buckets in WEIGHTS.values():
            for bucket in buckets:
                for name, w in bucket.items():
                    self.assertIn(name, TRIALS)
                    self.assertGreaterEqual(w, 1)

    def test_bigger_rewards_are_rarer_in_their_bucket(self):
        from rpg.trials import weights_for
        late = weights_for(1, 90)
        self.assertEqual(min(late, key=late.get), "Overlord")
        self.assertGreater(late["Iron Skin"], late["Titan"])
        early = weights_for(1, 5)
        self.assertGreater(early["Scouts"], early["Swarm"])

    def test_weights_decide_what_is_offered(self):
        counts = {}
        for seed in range(3000):
            for n in TrialSet().offer(1, 85, random.Random(seed)):
                counts[n] = counts.get(n, 0) + 1
        self.assertGreater(counts["Iron Skin"], 4 * counts["Overlord"])


class TokenTest(unittest.TestCase):
    def test_trial_difficulty_is_the_weight_inverted(self):
        from rpg.trials import trial_difficulty
        self.assertEqual((trial_difficulty(10), trial_difficulty(1)), (1, 10))
        ts = TrialSet()
        ts.take("Overlord", 1)
        ts.take("Iron Skin", 10)
        self.assertEqual(ts.difficulty, 11)

    def test_tokens_by_trial_difficulty(self):
        from rpg.dungeon import tokens_for
        self.assertEqual([tokens_for(d) for d in (0, 599, 600, 699, 700)], [1, 1, 2, 2, 3])

    def test_clear_gives_tokens(self):
        from rpg.dungeon import TOKENS_TO_WIN
        boss = Enemy("Imp", {"hp": 1}, boss=True)
        d = Dungeon("Cave", 1, [Enemy("Rat", {"hp": 1})], boss=boss, floors=3)
        run = DungeonRun([hero()], d, rng=random.Random(1))
        run.run()
        self.assertTrue(run.cleared)
        self.assertEqual(run.tokens, 1)
        self.assertGreater(run.trials.difficulty, 0)
        self.assertEqual(TOKENS_TO_WIN, 10)

    def test_no_tokens_without_a_clear(self):
        d = Dungeon("Cave", 1, [Enemy("Rat", {"hp": 1})], boss=Enemy("Ogre", {"hp": 10 ** 6,
                    "physical_damage": 10 ** 6}, boss=True))
        run = DungeonRun([hero()], d, rng=random.Random(1))
        run.run()
        self.assertEqual(run.tokens, 0)


class OfferTest(unittest.TestCase):
    def test_three_different_trials(self):
        ts = TrialSet()
        for seed in range(50):
            offered = ts.offer(1, 2, random.Random(seed))
            self.assertEqual(len(offered), 3)
            self.assertEqual(len(set(offered)), 3)

    def test_fewer_when_the_pool_is_nearly_empty(self):
        ts = TrialSet()
        pool = pool_for(1, 2)
        for name in pool[2:]:
            for _ in range(MAX_GRADE):
                ts.take(name)
        self.assertEqual(sorted(ts.offer(1, 2, random.Random(1))), sorted(pool[:2]))


class PreferenceTest(unittest.TestCase):
    def setUp(self):
        from rpg.trials import TrialPreference
        self.P = TrialPreference
        self.ts = TrialSet()

    def test_whitelist_first(self):
        p = self.P(take=["Thick Hide"])
        self.assertEqual(p.choose(["Swarm", "Thick Hide", "Scouts"], self.ts), "Thick Hide")

    def test_blacklist_picks_another(self):
        p = self.P(skip=["Swarm"])
        self.assertEqual(p.choose(["Swarm", "Scouts", "Big Game"], self.ts), "Scouts")

    def test_all_blacklisted_passes(self):
        p = self.P(skip=["Swarm", "Scouts", "Big Game"])
        self.assertIsNone(p.choose(["Swarm", "Scouts", "Big Game"], self.ts))

    def test_limit_on_a_stat(self):
        self.ts.take("Sharpened Blade")                       # damage 5
        p = self.P(limits={"damage": 10})
        # Sharpened Blade II would make damage 15: over the limit.
        self.assertEqual(p.choose(["Sharpened Blade", "Thick Hide"], self.ts), "Thick Hide")
        self.assertIsNone(p.choose(["Sharpened Blade"], self.ts))
        self.assertEqual(self.P(limits={"damage": 15}).choose(["Sharpened Blade"], self.ts),
                         "Sharpened Blade")

    def test_limit_counts_bosses_too(self):
        p = self.P(limits={"damage": 5})
        self.assertIsNone(p.choose(["Champion's Guard"], self.ts))     # boss damage 10

    def test_take_one_and_then_no_more(self):
        ts, p = TrialSet(), self.P(limits={"taken": 1})
        self.assertEqual(p.choose(["Swarm"], ts), "Swarm")
        ts.take("Swarm")
        self.assertIsNone(p.choose(["Swarm", "Sharpened Blade"], ts))
        self.assertIsNone(self.P(limits={"taken": 0}).choose(["Swarm"], TrialSet()))
        self.assertEqual(self.P(take=["Swarm"], limits={"taken": 1}).choose(["Swarm"], ts), "Swarm")

    def test_highest_level(self):
        ts, p = TrialSet(), self.P(limits={"level": 1})
        ts.take("Swarm")
        self.assertIsNone(p.choose(["Swarm"], ts))
        self.assertEqual(p.choose(["Swarm", "Sharpened Blade"], ts), "Sharpened Blade")

    def test_whitelist_ignores_limits(self):
        p = self.P(take=["Sharpened Blade"], limits={"damage": 0})
        self.assertEqual(p.choose(["Sharpened Blade"], self.ts), "Sharpened Blade")

    def test_gold_farm(self):
        p = self.P(rewards=["gold"])
        self.assertEqual(p.choose(["Sharpened Blade", "Thick Hide", "Scouts"], self.ts),
                         "Thick Hide")

    def test_ranked_rewards(self):
        # Swarm I: exp 10, gold 10. Thick Hide I: gold 10. Big Game I: loot 10.
        p = self.P(rewards=["gold", "exp"])
        self.assertEqual(p.choose(["Thick Hide", "Swarm", "Big Game"], self.ts), "Swarm")
        p = self.P(rewards=["loot", "gold"])
        self.assertEqual(p.choose(["Thick Hide", "Swarm", "Big Game"], self.ts), "Big Game")

    def test_two_whitelisted_use_the_ranking(self):
        p = self.P(take=["Sharpened Blade", "Thick Hide"], rewards=["gold"])
        self.assertEqual(p.choose(["Sharpened Blade", "Scouts", "Thick Hide"], self.ts),
                         "Thick Hide")

    def test_harder_or_easier_tiebreak(self):
        # No reward ranking: straight to the tiebreak.
        offered = ["Iron Skin", "Big Game", "Warded"]
        from rpg.trials import threat
        self.assertGreater(threat("Big Game", 1), threat("Iron Skin", 1))
        self.assertEqual(self.P(tiebreak="easier").choose(offered, self.ts), "Iron Skin")
        self.assertEqual(self.P(tiebreak="harder").choose(offered, self.ts), "Big Game")

    def test_bad_settings(self):
        with self.assertRaises(ValueError):
            self.P(take=["Nope"])
        with self.assertRaises(ValueError):
            self.P(take=["Swarm"], skip=["Swarm"])
        with self.assertRaises(ValueError):
            self.P(limits={"element": 1})
        with self.assertRaises(ValueError):
            self.P(rewards=["fame"])
        with self.assertRaises(ValueError):
            self.P(rewards=["gold", "gold"])
        with self.assertRaises(ValueError):
            self.P(tiebreak="whatever")

    def test_run_uses_it(self):
        boss = Enemy("Imp", {"hp": 1}, boss=True)
        d = Dungeon("Cave", 1, [Enemy("Rat", {"hp": 1})], boss=boss, floors=6)
        run = DungeonRun([hero()], d, rng=random.Random(5),
                         trial_choice=self.P(skip=pool_for(1, 2)))
        run.run()
        self.assertEqual(run.trials.grades, {})
        self.assertEqual(len(run.trials.history), 5)


if __name__ == "__main__":
    unittest.main()
