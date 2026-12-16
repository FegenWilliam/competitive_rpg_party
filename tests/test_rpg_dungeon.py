import random
import unittest

from rpg import battle as battle_module
from rpg.battle import ALLY, ENEMY, Battle, BattleResult
from rpg.battle_summary import BattleSummary
from rpg.battlefield import ENEMY_ROW, PARTY_BACK_ROW
from rpg.character import Character
from rpg.combat import Enemy
from rpg.dungeon import Dungeon, DungeonRun
from rpg.equipment import Weapon


def hero(name, attack=30, **attrs):
    base = {"STR": 0, "INT": 0, "DEX": 0, "VIT": 0, "AGI": 0, "LUK": 0}
    base.update(attrs)
    c = Character(name, attributes=base, strategy="aggressive")
    c.equip(Weapon("Sword", "sword", attack=attack))
    return c


def goblin(hp=20, dmg=5):
    return Enemy("Goblin", {"hp": hp, "physical_damage": dmg})


def ogre(dmg=10000):
    return Enemy("Ogre", {"hp": 100000, "physical_damage": dmg}, boss=True)


def per_enemy(enemies, floor, boss_room):
    return 10 * len(enemies), 5 * len(enemies), []


class RewardCountingTest(unittest.TestCase):
    def test_win_counts(self):
        self.assertTrue(BattleResult(ALLY, 1, BattleSummary(), {}).reward_counting)

    def test_party_wipe_does_not(self):
        self.assertFalse(BattleResult(ENEMY, 1, BattleSummary(), {}).reward_counting)

    def test_double_wipe_counts_but_the_party_loses(self):
        tank = Character("Tank", attributes={"STR": 0, "INT": 0, "DEX": 0, "VIT": 0,
                                             "AGI": 0, "LUK": 0}, strategy="turtle")
        statue = Enemy("Statue", {"hp": 10, "movement": 0})
        b = Battle([(tank, (PARTY_BACK_ROW, 0), 10, None)], [(statue, (ENEMY_ROW, 7))],
                   random.Random(1))
        result = b.run()
        self.assertEqual(result.winner, ENEMY)
        self.assertTrue(result.enemies_wiped)
        self.assertTrue(result.reward_counting)


class DungeonRunTest(unittest.TestCase):
    def dungeon(self, boss=None, **kw):
        return Dungeon("Cave", 1, [goblin(), goblin()], boss=boss or ogre(), **kw)

    def test_floor_is_four_battles_then_the_boss(self):
        run = DungeonRun([hero("Ann")], self.dungeon(), rng=random.Random(2))
        run.run()
        self.assertTrue(run.finished)
        self.assertEqual(len(run.battles), 5)
        self.assertEqual([b.boss_room for b in run.battles], [False] * 4 + [True])
        self.assertEqual(run.battles[-1].result.winner, ENEMY)
        self.assertEqual(run.floors_cleared, 0)

    def test_hp_carries_over(self):
        run = DungeonRun([hero("Ann")], self.dungeon(), rng=random.Random(3))
        first = run.fight_next()
        hp, _ = first.result.allies["Ann"]
        self.assertEqual(run.hp["Ann"], hp)
        second = run.fight_next()
        self.assertLessEqual(second.result.allies["Ann"][0], hp)

    def test_rewards_only_when_counting(self):
        run = DungeonRun([hero("Ann")], self.dungeon(rewards=per_enemy), rng=random.Random(4))
        run.run()
        counted = [b for b in run.battles if b.reward_counting]
        self.assertEqual(len(counted), 4)            # the boss wiped the party
        self.assertEqual(run.gold, 4 * 10)
        self.assertEqual(run.pending_exp, 4 * 20)
        self.assertEqual(run.battles[-1].rewards, (0, 0, []))

    def test_exp_given_after_the_wipe(self):
        run = DungeonRun([hero("Ann")], self.dungeon(rewards=lambda e, f, b: (1000, 0, [])),
                         rng=random.Random(5))
        ann = run.party[0]
        run.fight_next()
        self.assertEqual(ann.level, 1)
        gained = run.run()
        self.assertGreater(gained["Ann"], 0)
        self.assertGreater(ann.level, 1)

    def test_heal_between_floors_and_floor_two(self):
        weak_boss = Enemy("Ogre", {"hp": 10, "physical_damage": 1}, boss=True)
        calls = []

        def lineup(dungeon, floor, boss_room, rng):
            calls.append((floor, boss_room))
            if floor == 2:
                return [ogre()]
            return [weak_boss] if boss_room else [goblin()]
        run = DungeonRun([hero("Ann", VIT=20)], Dungeon("Cave", 1, [], lineup=lineup),
                         rng=random.Random(6))
        for _ in range(5):
            run.fight_next()
        self.assertEqual(run.floors_cleared, 1)
        run.run()
        self.assertEqual(calls[5], (2, False))

    def test_clearing_the_last_floor_ends_the_run(self):
        weak_boss = Enemy("Imp", {"hp": 1}, boss=True)
        d = Dungeon("Short", 1, [goblin(hp=1)], boss=weak_boss, floors=2, clear_reward="Crown")
        run = DungeonRun([hero("Ann")], d, rng=random.Random(8))
        run.run()
        self.assertTrue(run.cleared)
        self.assertEqual(len(run.battles), 10)
        self.assertEqual(run.floors_cleared, 2)
        self.assertEqual(run.clear_reward, "Crown")

    def test_a_dungeon_has_100_floors(self):
        self.assertEqual(Dungeon("Cave", 1, []).floors, 100)

    def test_heal_floor_adds_ten_percent(self):
        ann = hero("Ann", VIT=20)
        run = DungeonRun([ann], self.dungeon())
        max_hp = ann.stats()["hp"]
        run.hp["Ann"], run.mp["Ann"] = 1, 0
        run.heal_floor()
        self.assertEqual(run.hp["Ann"], 1 + max_hp // 10)

    def test_dead_stay_down(self):
        run = DungeonRun([hero("Ann"), hero("Bo")], self.dungeon())
        run.hp["Bo"] = 0
        self.assertEqual([c.name for c in run.alive()], ["Ann"])
        run.heal_floor()
        self.assertEqual(run.hp["Bo"], 0)

    def test_formation(self):
        run = DungeonRun([hero("Ann"), hero("Bo")], self.dungeon(), formation={"Ann": 0, "Bo": 7})
        self.assertEqual(run.tiles["Bo"][1], 7)
        with self.assertRaises(ValueError):
            DungeonRun([hero("Ann"), hero("Bo")], self.dungeon(), formation={"Ann": 0})

    def test_stall_damage_uses_floor_and_difficulty(self):
        seen = []
        real = battle_module.Battle.__init__

        def spy(self, *a, **kw):
            seen.append((kw.get("floor"), kw.get("difficulty")))
            real(self, *a, **kw)
        battle_module.Battle.__init__ = spy
        try:
            run = DungeonRun([hero("Ann")], Dungeon("Deep", 3, [goblin()], boss=ogre()),
                             rng=random.Random(7))
            run.run()
        finally:
            battle_module.Battle.__init__ = real
        self.assertEqual(seen[0], (1, 3))


if __name__ == "__main__":
    unittest.main()
