import random
import unittest

from rpg import battle as battle_module
from rpg.battle import ALLY, ENEMY, Battle, BattleResult
from rpg.battle_summary import BattleSummary
from rpg.battlefield import ENEMY_ROW, PARTY_BACK_ROW
from rpg.character import Character
from rpg.combat import Enemy
from rpg.dungeon import Dungeon, DungeonRun
from rpg.enemies import enemy_count
from rpg.enemies import EVASIONS, RANGES, SPEEDS, TEMPLATES, EnemyTemplate, Spawn, pick
from rpg.skills import get_skill
from rpg.battlefield import PARTY_ROW as PARTY_ROW_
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


class EnemyTemplateTest(unittest.TestCase):
    def test_classes_set_the_numbers(self):
        t = EnemyTemplate("Wisp", "magical", attack=20, hp=50, speed="fast", evasion="ghastly",
                          attack_range="mage", element="fire")
        e = t.create()
        self.assertEqual((e.stats["movement"], e.stats["initiative"]), (6, 3))
        self.assertEqual((e.stats["evasion"], e.stats["evasion_cap"]), (75, 75))
        self.assertEqual(e.stats["magical_damage"], 20)
        self.assertEqual(e.attack_range, (1, 2))
        self.assertEqual(e.element, "fire")
        self.assertEqual(e.stats.get("crit_rate", 0), 0)

    def test_speed_and_evasion_tables(self):
        self.assertEqual(SPEEDS, {"slow": (3, 1), "normal": (4, 2), "fast": (6, 3)})
        self.assertEqual(EVASIONS, {"normal": 0, "nimble": 15, "quick": 40, "ghastly": 75})
        self.assertEqual(RANGES["melee"], (0, 1))
        self.assertEqual(RANGES["ranged"], (2, 2))

    def test_enemies_cannot_crit(self):
        with self.assertRaises(ValueError):
            Enemy("Bad", {"crit_rate": 5})

    def test_goblin_hard_stab(self):
        goblin_t = TEMPLATES["Goblin"]
        self.assertEqual(goblin_t.skill, "Hard Stab")
        stab = get_skill("Hard Stab")
        self.assertEqual((stab.damage_percent, stab.damage_type, stab.mp_cost),
                         (130, "physical", 0))

    def test_spawns_by_floor_range(self):
        a = EnemyTemplate("A", "physical", 1, 1)
        b = EnemyTemplate("B", "physical", 1, 1)
        spawns = [Spawn(a, 1, 20), Spawn(b, 21, 40)]
        rng = random.Random(1)
        self.assertEqual(set(pick(spawns, 20, rng).name for _ in range(30)), {"A"})
        self.assertEqual(set(pick(spawns, 21, rng).name for _ in range(30)), {"B"})
        with self.assertRaises(ValueError):
            pick(spawns, 41, rng)

    def test_spawn_chance(self):
        a = EnemyTemplate("A", "physical", 1, 1)
        b = EnemyTemplate("B", "physical", 1, 1)
        rng = random.Random(2)
        names = [pick([Spawn(a, chance=9), Spawn(b, chance=1)], 1, rng).name for _ in range(1000)]
        self.assertTrue(850 < names.count("A") < 950)

    def test_lineup_sizes(self):
        d = Dungeon("Cave", 1, [TEMPLATES["Goblin"]], boss=ogre())
        rng = random.Random(3)
        sizes = set(len(d.lineup(1, False, rng)) for _ in range(200))
        self.assertEqual(sizes, {2, 3, 4})
        self.assertEqual(len(d.lineup(1, True, rng)), 1)

    def test_trials_raise_the_count_up_to_8(self):
        rng = random.Random(9)
        self.assertEqual(set(enemy_count(1, rng, extra_min=1, extra_max=2) for _ in range(200)),
                         {3, 4, 5, 6})
        self.assertEqual(set(enemy_count(1, rng, extra_min=20, extra_max=20) for _ in range(20)),
                         {8})

    def test_lineup_makes_fresh_enemies(self):
        d = Dungeon("Cave", 1, [TEMPLATES["Goblin"]])
        a, b = d.lineup(1, False, random.Random(4))[:2]
        self.assertIsNot(a, b)

    def test_final_boss_on_the_last_floor(self):
        king = EnemyTemplate("Goblin King", "physical", 50, 5000, boss=True)
        d = Dungeon("Cave", 1, [TEMPLATES["Goblin"]], boss=ogre(), final_boss=king)
        self.assertEqual(d.lineup(99, True, random.Random(5))[0].name, "Ogre")
        last = d.lineup(100, True, random.Random(5))[0]
        self.assertEqual(last.name, "Goblin King")
        self.assertTrue(last.final_boss and last.boss)

    def test_stall_damage_cannot_kill_the_final_boss(self):
        tank = hero("Tank")
        king = EnemyTemplate("Goblin King", "physical", 0, 15, speed="slow").create(final_boss=True)
        b = Battle([(tank, (PARTY_BACK_ROW, 0), None, None)], [(king, (ENEMY_ROW, 7))],
                   random.Random(6))
        b.stall_damage()
        b.stall_damage()
        self.assertEqual(b.units[1].hp, 1)

    def test_enemy_element_burns(self):
        imp = EnemyTemplate("Imp", "magical", 50, 100, attack_range="mage", element="fire").create()
        tank = hero("Tank")
        b = Battle([(tank, (PARTY_ROW_, 3), None, None)], [(imp, (ENEMY_ROW, 3))],
                   random.Random(7))
        t, i = b.units
        b.take_turn(i)
        self.assertGreater(b.burn.pooled.get(t.uid, 0), 0)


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
        fought = sum(len(b.result.summary.deaths) for b in counted)
        self.assertEqual(run.gold, 5 * fought)
        self.assertEqual(run.exp_earned, 10 * fought)
        self.assertEqual(run.battles[-1].rewards, (0, 0, []))

    def test_crystals_from_every_enemy_beaten(self):
        kind = "enhancement_crystals"
        run = DungeonRun([hero("Ann")], self.dungeon(rewards=per_enemy), rng=random.Random(4))
        run.party[0].loot_bonus = lambda: 9900       # 1% -> 100%
        run.run()
        counted = [b for b in run.battles if b.reward_counting]
        self.assertEqual(len(counted), 4)
        for b in counted:
            self.assertEqual(b.crystals[kind], len(b.result.summary.deaths))
        self.assertEqual(run.crystals[kind], sum(b.crystals[kind] for b in counted))
        self.assertEqual(run.battles[-1].crystals, {})      # the wipe pays nothing

    def test_accessory_exp_and_gold_for_the_whole_party(self):
        from rpg.equipment import Equipment
        ann = hero("Ann")
        ann.equip(Equipment("Ring", "ring", implicits={"gold": 50}))
        run = DungeonRun([ann, hero("Bob")], self.dungeon(rewards=lambda e, f, b: (0, 100, [])),
                         rng=random.Random(4))
        record = run.fight_next()
        self.assertTrue(record.reward_counting)
        self.assertEqual(run.gold, 150)

    def test_exp_given_right_away(self):
        run = DungeonRun([hero("Ann")], self.dungeon(rewards=lambda e, f, b: (1000, 0, [])),
                         rng=random.Random(5))
        ann = run.party[0]
        run.fight_next()
        self.assertGreater(ann.level, 1)          # mid-run, after one battle
        gained = run.run()
        self.assertEqual(gained["Ann"], ann.level - 1)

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



class GoblinBenchmarkTest(unittest.TestCase):
    def test_skeletons(self):
        from rpg.enemies import DIFFICULTY_1_ENEMIES
        keys = ("hp", "physical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        for name, one, ten in (
                ("Skeleton", [80, 60, 5, 5, 4, 2, 0], [116, 87, 7, 7, 4, 2, 0]),
                ("Skeleton Shielder", [150, 30, 70, 10, 4, 2, 0], [217, 43, 101, 14, 4, 2, 0])):
            t = TEMPLATES[name]
            self.assertFalse(t.boss)
            self.assertEqual([t.create().stats[k] for k in keys], one)
            self.assertEqual([t.create(area_level=10).stats[k] for k in keys], ten)
            spawn, = [s for s in DIFFICULTY_1_ENEMIES if s.template is t]
            self.assertEqual((spawn.first, spawn.last), (1, 20))
        self.assertEqual(dict((s.template.name, s.chance) for s in DIFFICULTY_1_ENEMIES
                              if s.last <= 20),
                         {"Goblin": 4, "Goblin Mage": 1, "Skeleton": 4, "Skeleton Shielder": 2,
                          "Goblin Scout": 2, "Skeleton Archer": 4, "Orc": 1})
        self.assertEqual((TEMPLATES["Skeleton"].skill, get_skill("Hard Strike").damage_percent),
                         ("Hard Strike", 140))

    def test_shield_up_lasts_until_its_next_turn_start(self):
        from rpg.battle import Battle
        shielder = TEMPLATES["Skeleton Shielder"].create()
        b = Battle([(Character("Ann"), (3, 3), None, None)], [(shielder, (1, 3))],
                   random.Random(1))
        ann, foe = b.units
        ann.hp = 10 ** 6
        b.cycles = 1
        pdef = lambda: foe.stats()["physical_defense"]
        for _ in range(2):
            b.take_turn(foe)
            self.assertEqual(pdef(), 70)
        hp = ann.hp
        b.take_turn(foe)                      # its 3rd turn: Shield Up, no attack
        self.assertEqual((pdef(), ann.hp), (120, hp))
        b.cycles += 1                         # still up while the party acts next Cycle
        self.assertEqual(pdef(), 120)
        b.take_turn(foe)
        self.assertEqual(pdef(), 70)
        self.assertLess(ann.hp, hp)

    def test_goblin_mage(self):
        from rpg.battle import Battle
        from rpg.enemies import DIFFICULTY_1_ENEMIES
        from rpg.skills import SKILLS
        t = TEMPLATES["Goblin Mage"]
        keys = ("hp", "magical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        self.assertEqual([t.create().stats[k] for k in keys], [80, 70, 5, 30, 3, 1, 0])
        self.assertEqual([t.create(area_level=10).stats[k] for k in keys],
                         [116, 101, 7, 43, 3, 1, 0])
        d = Dungeon("Cave", 1, DIFFICULTY_1_ENEMIES)
        rng = random.Random(1)
        names = [e.name for _ in range(1000) for e in d.lineup(5, False, rng)]
        self.assertAlmostEqual(names.count("Goblin") / names.count("Goblin Mage"), 4, delta=0.8)

        mage = t.create()
        mage.skill_damage_bonus = 100              # Trials: Green Hex only, never Bolt
        b = Battle([(Character("Ann"), (3, 3), None, None)], [(mage, (1, 3))], random.Random(1))
        ann, foe = b.units
        self.assertEqual(foe.basic_skill().name, "Bolt")
        self.assertEqual(b.hit_amount(foe, ann, foe.basic_skill()), 72)          # 77 - 5
        self.assertEqual(b.hit_amount(foe, ann, SKILLS["Green Hex"]), 247)       # 252 - 5
        mage.skill_damage_bonus = 0
        self.assertEqual(b.hit_amount(foe, ann, SKILLS["Green Hex"]), 121)       # 126 - 5
        goblin = TEMPLATES["Goblin"].create()
        b = Battle([(Character("Ann"), (3, 3), None, None)], [(goblin, (1, 3))], random.Random(1))
        self.assertIsNone(b.units[1].basic_skill())

    def test_goblin_general_is_the_boss_of_floors_1_to_20(self):
        from rpg.enemies import DIFFICULTY_1_BOSSES, DIFFICULTY_1_ENEMIES
        general = DIFFICULTY_1_BOSSES[0]
        d = Dungeon("Cave", 1, DIFFICULTY_1_ENEMIES, boss=[general])
        keys = ("hp", "physical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        for floor, numbers in ((1, [600, 80, 25, 25, 4, 2, 0]),
                               (20, [870, 116, 36, 36, 4, 2, 0])):
            boss, = d.lineup(floor, True, random.Random(1))
            self.assertTrue(boss.boss)
            self.assertEqual((boss.name, boss.skill), ("Goblin General", "Hard Stab"))
            self.assertEqual([boss.stats[k] for k in keys], numbers)
        with self.assertRaises(ValueError):
            d.lineup(21, True, random.Random(1))

    def test_swipe_hits_everyone_around_the_horseman(self):
        from rpg.battle import Battle
        boss = TEMPLATES["Skeleton Horseman"].create()
        names = ("Ann", "Ben", "Cat", "Dan")
        tiles = ((3, 2), (3, 3), (4, 3), (3, 7))       # Dan is far from the others
        b = Battle([(Character(n), t, None, None) for n, t in zip(names, tiles)],
                   [(boss, (1, 2))], random.Random(1))
        foe = b.units[-1]
        for u in b.units[:4]:
            u.hp = 5000
        b.units[0].hp = 4000                  # its target
        b.cycles = 1
        for _ in range(2):
            b.take_turn(foe)
        before = [u.hp for u in b.units[:4]]
        self.assertEqual(before[1:], [5000] * 3)       # basic attacks: one target
        b.take_turn(foe)
        lost = [x - u.hp for x, u in zip(before, b.units)]
        pdef = b.units[0].stats()["physical_defense"]
        self.assertEqual(lost, [150 - pdef] * 3 + [0])

    def test_skeleton_horseman_is_a_boss_from_floor_6(self):
        from rpg.enemies import DIFFICULTY_1_BOSSES, DIFFICULTY_1_ENEMIES, TEMPLATES
        d = Dungeon("Cave", 1, DIFFICULTY_1_ENEMIES, boss=DIFFICULTY_1_BOSSES)
        keys = ("hp", "physical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        stats = TEMPLATES["Skeleton Horseman"].create().stats
        self.assertEqual([stats[k] for k in keys], [900, 75, 35, 35, 4, 2, 0])
        rng = random.Random(1)
        met = lambda floor: set(d.lineup(floor, True, rng)[0].name for _ in range(60))
        self.assertEqual(met(5), {"Goblin General"})
        self.assertEqual(met(6), {"Goblin General", "Skeleton Horseman"})
        self.assertEqual(met(9), {"Goblin General", "Skeleton Horseman"})
        for floor in (10, 20):
            self.assertEqual(met(floor), {"Goblin General", "Skeleton Horseman", "Orc Shaman"})

    def test_scout_archer_orc_and_shaman(self):
        keys = ("hp", "physical_damage", "magical_damage", "physical_defense",
                "magical_defense", "movement", "initiative", "evasion")
        for name, one, ten in (
                ("Goblin Scout", [70, 35, 0, 10, 10, 6, 3, 15], [101, 50, 0, 14, 14, 6, 3, 15]),
                ("Skeleton Archer", [60, 55, 0, 5, 5, 4, 2, 0], [87, 79, 0, 7, 7, 4, 2, 0]),
                ("Orc", [250, 50, 0, 20, 20, 3, 1, 0], [362, 72, 0, 29, 29, 3, 1, 0]),
                ("Orc Shaman", [500, 0, 100, 30, 60, 3, 1, 0],
                 [725, 0, 145, 43, 87, 3, 1, 0])):
            t = TEMPLATES[name]
            self.assertEqual(t.boss, name == "Orc Shaman")
            for level, numbers in ((1, one), (10, ten)):
                stats = t.create(area_level=level).stats
                self.assertEqual([stats.get(k, 0) for k in keys], numbers)

    def skill_turn(self, name, tiles, start):
        """The battle, the enemy and each character's HP lost on its skill turn."""
        from rpg.battle import Battle
        b = Battle([(Character(n), t, None, None) for n, t in zip("ABCD", tiles)],
                   [(TEMPLATES[name].create(), start)], random.Random(1))
        foe = b.units[-1]
        for u in b.units[:-1]:
            u.hp = 5000
        b.units[0].hp = 4000                  # its target
        b.cycles, foe.skill_timer.left = 1, 1
        before = [u.hp for u in b.units[:-1]]
        b.take_turn(foe)
        return b, foe, [x - u.hp for x, u in zip(before, b.units)]

    def test_run_moves_further_and_dodges_until_its_next_turn(self):
        b, foe, lost = self.skill_turn("Goblin Scout", [(4, 7)], (0, 0))
        self.assertEqual(lost, [0])           # Run is its action
        self.assertEqual(sum(foe.tile), 8)    # 6 + 2 tiles
        self.assertEqual((foe.stats()["movement"], foe.stats()["evasion"]), (8, 30))
        b.take_turn(foe)
        self.assertEqual((foe.stats()["movement"], foe.stats()["evasion"]), (6, 15))

    def test_archer_aims_and_breaks_armor_after_the_hit(self):
        pdef = Character("A").stats()["physical_defense"]
        b, foe, lost = self.skill_turn("Skeleton Archer", [(3, 2)], (1, 2))
        self.assertEqual(lost, [82 - pdef])
        self.assertEqual(b.units[0].armor_broken, 20)

    def test_a_hit_deals_at_least_5_percent(self):
        from rpg.damage import hit_ticks
        hit = lambda patk, pdef, **k: hit_ticks({"physical_damage": patk},
                                                {"physical_defense": pdef}, "physical", **k)
        self.assertEqual(hit(180, 509), [9])
        self.assertEqual(hit(180, 509, stat_percent=120), [10])   # 216: 10.8
        self.assertEqual(hit(180, 172), [9])
        self.assertEqual(hit(180, 170), [10])
        self.assertEqual(hit(10, 509), [1])                       # never below 1

    def test_everything_else_deals_at_least_5_percent_too(self):
        from rpg.damage import Tick, hit_ticks, reduce_tick, scale_tick
        from rpg.elements import BurnTracker
        wall = {"physical_defense": 9999, "magical_defense": 9999}
        patk = {"physical_damage": 200, "heavy_hitter_damage": 400}
        # main hit, Heavy Hitter, Backstab
        self.assertEqual(hit_ticks(patk, wall, "physical", bonus_damage=600), [10, 20, 30])
        self.assertEqual(hit_ticks(patk, dict(wall, suppressed="physical"), "physical"), [0, 0])
        self.assertEqual(hit_ticks(patk, dict(wall, suppressed="magical"), "physical"), [30, 60])
        burn = BurnTracker()
        burn.fire_hit(1, 5000)
        self.assertEqual(burn.start_turn(1, 9999), 50)
        # Block, Parry, Taunt... stop at the hit's own 5%
        self.assertEqual(reduce_tick(Tick(100, 10), 50), 50)
        self.assertEqual(reduce_tick(Tick(100, 10), 95), 10)
        self.assertEqual(reduce_tick(0, 50), 0)
        self.assertEqual(scale_tick(Tick(1, 1), 25), 1)           # Wind Arrow
        # in a battle: Bleed, a Blocked hit, an explosion
        from tests.test_rpg_classes import BlockTest
        from rpg.battle import Battle
        from rpg.combat import Enemy
        b = Battle([(BlockTest().blocker(rank=3), (2, 3), None, None)],
                   [(Enemy("Ogre", {"hp": 10 ** 6, "physical_damage": 1000,
                                    "physical_defense": 9999}), (1, 3))],
                   type("D", (), {"random": lambda self: 0.0})())
        u, ogre = b.units
        u.max_hp = u.hp = 10 ** 5
        u.stat_mods["physical_defense"] = 9999
        u.stat_mods["block_reduction"] = 90
        b.strike(ogre, u, None, "Basic Attack", dodgeable=False)
        self.assertEqual(b.blocks[u.uid], 1)
        self.assertEqual(10 ** 5 - u.hp, 50)
        ogre.bleed, ogre.bleeder = 100 * 1000, u.uid
        b.take_turn(ogre)
        self.assertEqual(10 ** 6 - ogre.hp, 50)

    def test_skeleton_knight(self):
        from rpg.enemies import DIFFICULTY_1_ENEMIES
        keys = ("hp", "physical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        t = TEMPLATES["Skeleton Knight"]
        for level, numbers in ((1, [150, 75, 10, 10, 4, 2, 0]), (11, [225, 112, 15, 15, 4, 2, 0])):
            stats = t.create(area_level=level).stats
            self.assertEqual([stats[k] for k in keys], numbers)
        spawns = dict((s.template.name, s) for s in DIFFICULTY_1_ENEMIES)
        knight = spawns["Skeleton Knight"]
        self.assertEqual((knight.first, knight.last, knight.chance),
                         (21, 40, spawns["Giant Spider"].chance * 4))
        b, foe, lost = self.skill_turn("Skeleton Knight", [(3, 2)], (1, 2))
        self.assertEqual(lost, [105 - b.units[0].stats()["physical_defense"]])

    def test_skeleton_mage_and_archmage(self):
        from rpg.enemies import DIFFICULTY_1_BOSSES, DIFFICULTY_1_ENEMIES
        keys = ("hp", "magical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        for name, level, first, later in (
                ("Skeleton Mage", 11, [100, 80, 15, 35, 4, 2, 0], [150, 120, 22, 52, 4, 2, 0]),
                ("Skeleton Archmage", 14, [1100, 250, 40, 90, 4, 2, 0],
                 [1815, 412, 66, 148, 4, 2, 0])):
            t = TEMPLATES[name]
            for lv, numbers in ((1, first), (level, later)):
                stats = t.create(area_level=lv).stats
                self.assertEqual([stats[k] for k in keys], numbers)
            self.assertTrue(t.create().casts_bolt)
        spawns = dict((s.template.name, s) for s in DIFFICULTY_1_ENEMIES + DIFFICULTY_1_BOSSES)
        knight = spawns["Skeleton Knight"].chance
        for name in ("Skeleton Mage", "Lesser Cracked Golem"):
            self.assertEqual((spawns[name].first, spawns[name].last, spawns[name].chance * 2),
                             (21, 40, knight))
        boss = spawns["Skeleton Archmage"]
        self.assertEqual((boss.first, boss.last, boss.template.boss), (28, 40, True))
        b, foe, lost = self.skill_turn("Skeleton Mage", [(3, 2)], (1, 2))
        self.assertEqual(lost, [144 - b.units[0].stats()["magical_defense"]])
        b, foe, lost = self.skill_turn("Skeleton Archmage",
                                       [(3, 2), (3, 3), (4, 3), (3, 7)], (1, 2))
        mdef = b.units[0].stats()["magical_defense"]
        self.assertEqual(lost, [450 - mdef] * 3 + [0])

    def test_skeleton_sharpshooter(self):
        from rpg.enemies import DIFFICULTY_1_ENEMIES
        t, archer = TEMPLATES["Skeleton Sharpshooter"], TEMPLATES["Skeleton Archer"]
        keys = ("hp", "physical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        for level, numbers in ((1, [150, 80, 10, 10, 4, 2, 0]), (11, [225, 120, 15, 15, 4, 2, 0])):
            stats = t.create(area_level=level).stats
            self.assertEqual([stats[k] for k in keys], numbers)
        self.assertEqual((t.skill, t.attack_range), (archer.skill, archer.attack_range))
        spawns = dict((s.template.name, s) for s in DIFFICULTY_1_ENEMIES)
        self.assertAlmostEqual(spawns["Skeleton Sharpshooter"].chance,
                               spawns["Skeleton Knight"].chance * 0.7)

    def test_mimic_spawns_exactly_1_percent(self):
        from rpg.enemies import DIFFICULTY_1_ENEMIES, pick
        roll = lambda x: pick(DIFFICULTY_1_ENEMIES, 30, type("R", (), {"random": lambda s: x})()).name
        self.assertEqual([roll(x) for x in (0.0, 0.0099)], ["Mimic"] * 2)
        self.assertNotIn("Mimic", [roll(x) for x in (0.01, 0.5, 0.999)])
        self.assertNotIn("Mimic", [pick(DIFFICULTY_1_ENEMIES, 20, random.Random(i)).name
                                   for i in range(500)])

    def test_mimic_runs_away_after_3_cycles(self):
        from rpg.battle import Battle
        from rpg.combat import Enemy
        mimic = TEMPLATES["Mimic"].create()
        self.assertEqual([mimic.stats[k] for k in ("hp", "physical_damage", "physical_defense",
                          "magical_defense", "movement", "initiative", "evasion")],
                         [1000, 80, 50, 50, 6, 3, 15])
        self.assertEqual(Enemy.from_dict(mimic.to_dict()).flees_after, 3)
        mimic.stats["hp"] = 10 ** 6
        def battle(*foes):
            ann = Character("Ann", attributes=dict.fromkeys(("STR", "INT", "DEX", "VIT", "AGI", "LUK"), 10))
            b = Battle([(ann, (3, 3), None, None)],
                       [(e, (0, 2 + i)) for i, e in enumerate(foes)], random.Random(1))
            b.units[0].max_hp = b.units[0].hp = 10 ** 6
            return b
        b = battle(mimic)
        result = b.run()
        self.assertEqual((result.winner, result.cycles), ("ally", 3))
        self.assertEqual((result.fled, result.summary.deaths, b.units[1].fled), ([mimic], [], True))
        b = battle(mimic, Enemy("Rat", {"hp": 10 ** 6, "physical_damage": 1}))   # the rest fight on
        import rpg.battle as RB
        cap, RB.MAX_CYCLES = RB.MAX_CYCLES, 5
        try:
            result = b.run()
        finally:
            RB.MAX_CYCLES = cap
        self.assertEqual((result.winner, result.fled), ("stalemate", [mimic]))
        # it gives no rewards: only what was beaten counts
        seen = []
        d = Dungeon("Cave", 1, [mimic], boss=ogre(),
                    rewards=lambda enemies, floor, boss: seen.append(list(enemies)) or (0, 0, []))
        run = DungeonRun([hero("Ann")], d, {"Ann": 1}, random.Random(1))
        run.hp["Ann"] = 10 ** 6
        mimic.stats["physical_damage"] = 1
        run.fight_next()
        self.assertEqual(seen, [[]])

    def test_imp(self):
        from rpg.enemies import DIFFICULTY_1_ENEMIES
        t = TEMPLATES["Imp"]
        keys = ("hp", "physical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        for level, numbers in ((1, [300, 140, 50, 50, 6, 3, 0]), (21, [600, 280, 100, 100, 6, 3, 0])):
            stats = t.create(area_level=level).stats
            self.assertEqual([stats[k] for k in keys], numbers)
        spawn, = [s for s in DIFFICULTY_1_ENEMIES if s.template is t]
        self.assertEqual((spawn.first, spawn.last, t.skill, t.boss), (41, 60, "Claw Swipe", False))

    def test_demon_cultists(self):
        from rpg.enemies import DIFFICULTY_1_ENEMIES
        keys = ("hp", "physical_damage", "magical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        for name, one, floor_41 in (
                ("Demon Cultist", [400, 80, 0, 40, 40, 4, 2, 15], [800, 160, 0, 80, 80, 4, 2, 15]),
                ("Demon Cultist Mage", [250, 0, 170, 30, 70, 4, 2, 0],
                 [500, 0, 340, 60, 140, 4, 2, 0])):
            for level, numbers in ((1, one), (21, floor_41)):
                stats = TEMPLATES[name].create(area_level=level).stats
                self.assertEqual([stats.get(k, 0) for k in keys], numbers)
        self.assertTrue(TEMPLATES["Demon Cultist Mage"].create().casts_bolt)
        self.assertEqual(dict((s.template.name, s.chance) for s in DIFFICULTY_1_ENEMIES
                              if s.open_on(41)),
                         {"Demon Cultist": 16, "Demon Cultist Mage": 4, "Imp": 4,
                          "Demon Cultist Dagger Thrower": 8, "Flesh Golem": 4})
        stats = Character("A").stats()
        b, foe, lost = self.skill_turn("Demon Cultist", [(3, 2)], (1, 2))
        self.assertEqual(lost, [160 - stats["physical_defense"]])
        self.assertEqual((b.units[0].armor_broken, b.units[0].shattered), (30, 0))
        b, foe, lost = self.skill_turn("Demon Cultist Mage", [(3, 2)], (1, 2))
        self.assertEqual(lost, [340 - stats["magical_defense"]])
        self.assertEqual((b.units[0].armor_broken, b.units[0].shattered), (0, 30))

    def test_demon_controlled_cultist_and_the_normal_lesser_demon(self):
        from rpg.enemies import DIFFICULTY_1_ENEMIES
        t, basic = TEMPLATES["Demon-Controlled Cultist"], TEMPLATES["Demon Cultist"]
        keys = ("hp", "physical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        for level, numbers in ((1, [1000, 90, 60, 60, 4, 2, 15]),
                               (31, [2500, 225, 150, 150, 4, 2, 15])):
            stats = t.create(area_level=level).stats
            self.assertEqual([stats[k] for k in keys], numbers)
        self.assertEqual((t.skill, t.attack_range, t.boss),
                         (basic.skill, basic.attack_range, False))
        spawns = dict((s.template.name, s) for s in DIFFICULTY_1_ENEMIES if s.open_on(61))
        self.assertEqual(dict((n, s.chance) for n, s in spawns.items() if not s.percent),
                         {"Demonic Bow Cultist": 8, "Demon-Controlled Cultist": 16, "Demonic Mage": 8, "Lesser Demon": 4,
                          "Armored and Reinforced Flesh Golem": 8})
        demon = spawns["Lesser Demon"].template.create(area_level=31)
        boss = TEMPLATES["Lesser Demon"].create(area_level=31)
        self.assertEqual((demon.boss, boss.boss), (False, True))
        self.assertEqual((demon.stats["physical_damage"], boss.stats["physical_damage"]), (500, 875))
        self.assertEqual(dict(demon.stats, physical_damage=875), boss.stats)    # only the ATK
        self.assertEqual(demon.skill, boss.skill)

    def test_demonic_mage_hits_a_line_of_3_tiles(self):
        stats = TEMPLATES["Demonic Mage"].create(area_level=31).stats
        keys = ("hp", "magical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        self.assertEqual([stats[k] for k in keys], [1500, 375, 75, 250, 4, 2, 0])
        mdef = Character("A").stats()["magical_defense"]
        # 3 in a row are all hit; the one beside the line is not
        b, foe, lost = self.skill_turn("Demonic Mage", [(2, 3), (3, 3), (4, 3), (3, 4)], (1, 3))
        self.assertEqual(lost, [270 - mdef] * 3 + [0])
        # Never anyone off the line, wherever they stand.
        rng = random.Random(0)
        for _ in range(200):
            tiles = rng.sample([(r, c) for r in (2, 3, 4) for c in range(8)], 4)
            b, foe, lost = self.skill_turn("Demonic Mage", tiles, (0, rng.randrange(8)))
            hit = [t for t, x in zip(tiles, lost) if x > 200]    # (less: a Bolt instead)
            r, c = foe.tile
            lines = [{(r + dr * n, c + dc * n) for n in (1, 2, 3)}
                     for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1))]
            self.assertTrue(any(line.issuperset(hit) for line in lines))

    def test_demonic_mage_turns_to_any_side(self):
        from rpg.battle import Battle
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):      # front, back, right, left
            for away in ((1, 2) if dr else (1, 2, 3)):         # (5 rows: 2 fit)
                spot = (2 + dr * away, 3 + dc * away)
                b = Battle([(Character("A"), spot, None, None)],
                           [(TEMPLATES["Demonic Mage"].create(), (2, 3))], random.Random(1))
                target, foe = b.units
                target.hp = 5000
                foe.movement.left = 0                  # it can only turn, not walk
                foe.skill_turn = True
                plans = [p for p in b.plans(foe, tiles=[(2, 3)]) if not p.is_basic]
                self.assertEqual([(p.skill.name, p.target) for p in plans],
                                 [("Demon Magic #33!", target)])
                b.execute(foe, plans[0])
                self.assertEqual((foe.tile, 5000 - target.hp),
                                 ((2, 3), 270 - Character("A").stats()["magical_defense"]))

    def test_demon_reaches_like_a_staff_with_its_skill(self):
        from rpg.battle import Battle
        from rpg.enemies import DIFFICULTY_1_BOSSES
        stats = TEMPLATES["Demon"].create(area_level=31).stats
        keys = ("hp", "physical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        self.assertEqual([stats[k] for k in keys], [12500, 1250, 375, 375, 6, 3, 15])
        for floor in (61, 80):
            self.assertEqual([s.template.name for s in DIFFICULTY_1_BOSSES if s.open_on(floor)],
                             ["Demon", "Bird of Hell", "Crandro, Leader's Right Hand Man"])
        # 2 tiles away on any side: out of reach for its basic attack only.
        for spot in ((4, 3), (0, 3), (2, 5), (2, 1)):
            b = Battle([(Character("A"), spot, None, None)],
                       [(TEMPLATES["Demon"].create(), (2, 3))], random.Random(1))
            target, foe = b.units
            target.hp, foe.movement.left = 5000, 0
            self.assertEqual(b.plans(foe, tiles=[(2, 3)]), [])
            b.memo, foe.skill_turn = None, True
            plans = b.plans(foe, tiles=[(2, 3)])
            self.assertEqual([p.skill.name for p in plans], ["Demonic Hit"])
            b.execute(foe, plans[0])
            self.assertEqual(5000 - target.hp,
                             1000 - Character("A").stats()["physical_defense"])

    def test_armored_flesh_golem_is_a_flesh_golem_with_3000_hp(self):
        big = TEMPLATES["Armored and Reinforced Flesh Golem"].create(area_level=31)
        golem = TEMPLATES["Flesh Golem"].create(area_level=31)
        self.assertEqual(big.stats, dict(golem.stats, hp=7500))
        self.assertEqual((big.stats["physical_damage"], big.stats["physical_defense"]), (175, 250))
        self.assertEqual((big.skill, big.attack_range, big.boss),
                         ("Body Slam", golem.attack_range, False))

    def test_bird_of_hell_screams_at_everyone(self):
        stats = TEMPLATES["Bird of Hell"].create(area_level=31).stats
        keys = ("hp", "magical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        self.assertEqual([stats[k] for k in keys], [18750, 875, 300, 300, 6, 3, 15])
        mdef = Character("A").stats()["magical_defense"]
        # Everyone on the battlefield, near or far.
        for tiles in ([(4, 0), (4, 7), (2, 3), (3, 5)], [(4, 7), (4, 6), (3, 7), (4, 5)]):
            b, foe, lost = self.skill_turn("Bird of Hell", tiles, (0, 0))
            self.assertEqual(lost, [525 - mdef] * 4)

    def test_demonic_bow_cultist_epic_mimic_and_crandro(self):
        from rpg.battle import Battle
        from rpg.enemies import DIFFICULTY_1_BOSSES, DIFFICULTY_1_ENEMIES
        crandro = "Crandro, Leader's Right Hand Man"
        keys = ("hp", "physical_defense", "magical_defense", "movement", "initiative", "evasion")
        for name, stat, numbers in (
                ("Demonic Bow Cultist", "magical_damage", [2000, 100, 100, 4, 2, 0, 275]),
                ("Epic Mimic", "physical_damage", [6250, 250, 250, 4, 2, 0, 375]),
                (crandro, "magical_damage", [25000, 325, 325, 3, 1, 15, 1500])):
            stats = TEMPLATES[name].create(area_level=31).stats
            self.assertEqual([stats[k] for k in keys + (stat,)], numbers)
        mdef = Character("A").stats()["magical_defense"]
        b, foe, lost = self.skill_turn("Demonic Bow Cultist", [(3, 2), (3, 3)], (1, 2))
        self.assertEqual(lost, [(132 - mdef) * 3, 0])          # MDEF on every arrow
        b, foe, lost = self.skill_turn(crandro, [(3, 2), (3, 3)], (1, 2))
        self.assertEqual(lost, [2400 - mdef, 0])

        class Roll:
            def __init__(self, x):
                self.x = x

            def random(self):
                return self.x
        for pool, name, share in ((DIFFICULTY_1_ENEMIES, "Epic Mimic", 0.01),
                                  (DIFFICULTY_1_BOSSES, crandro, 0.05)):
            got = [pick(pool, 61, Roll(x)).name for x in (0.0, share - 0.0001, share, 0.999)]
            self.assertEqual([n == name for n in got], [True, True, False, False])
        b = Battle([(Character("A"), (4, 0), None, None)],
                   [(TEMPLATES["Epic Mimic"].create(), (0, 7))], random.Random(1))
        self.assertEqual(TEMPLATES["Epic Mimic"].flees_after, 3)
        b.units[0].hp = 10 ** 6
        self.assertEqual(len(b.run().fled), 1)

    def test_ascended_cultist_ida_comes_back_after_a_kill(self):
        stats = TEMPLATES["Ascended Cultist"].create(area_level=41).stats
        keys = ("hp", "physical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        self.assertEqual([stats[k] for k in keys], [15000, 600, 360, 360, 6, 3, 15])
        from rpg.battle import Battle
        pdef = Character("A").stats()["physical_defense"]

        def turns(hps):
            """[(HP lost by everyone, turns left until the skill)] of each turn,
            starting on a skill turn."""
            b = Battle([(Character(n), t, None, None)
                        for n, t in zip("ABCD", [(4, 0), (4, 1), (4, 2), (4, 3)])],
                       [(TEMPLATES["Ascended Cultist"].create(), (3, 1))], random.Random(1))
            foe = b.units[-1]
            for u, hp in zip(b.units, hps):
                u.hp = hp
            b.cycles, foe.skill_timer.left = 1, 1
            seen = []
            for _ in range(4):
                before = sum(max(0, u.hp) for u in b.units[:-1])
                b.memo = None
                b.take_turn(foe)
                seen.append((before - sum(max(0, u.hp) for u in b.units[:-1]),
                             foe.skill_timer.left))
            return seen
        ida, basic = 500 - pdef, 200 - pdef
        # No kill: every 3rd turn, as usual.
        self.assertEqual(turns([5000, 6000, 6000, 6000]),
                         [(ida, 3), (basic, 2), (basic, 1), (ida, 3)])
        # After a kill it's every 2nd turn; the 2nd one doesn't kill.
        self.assertEqual(turns([100, 5000, 6000, 7000]),
                         [(100, 2), (basic, 1), (ida, 3), (basic, 2)])

    def test_ascended_cultist_mage_breaks_everyone_else(self):
        stats = TEMPLATES["Ascended Cultist Mage"].create(area_level=41).stats
        keys = ("hp", "magical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        self.assertEqual([stats[k] for k in keys], [12000, 1200, 330, 750, 4, 2, 15])
        mdef = Character("A").stats()["magical_defense"]
        b, foe, lost = self.skill_turn("Ascended Cultist Mage",
                                       [(3, 2), (3, 3), (4, 7), (4, 0)], (1, 2))
        self.assertEqual(lost, [1200 - mdef, 0, 0, 0])
        self.assertEqual([(u.armor_broken, u.shattered) for u in b.units[:-1]],
                         [(0, 0)] + [(50, 50)] * 3)
        b.apply_break(b.units[1], "physical_defense", 7, foe)     # an ordinary one
        for left in ([(0, 0)] + [(50, 50)] * 3, [(0, 0)] * 4):    # off at the next Cycle End
            b.cycle_end_debuffs()
            self.assertEqual([(u.armor_broken, u.shattered) for u in b.units[:-1]], left)
            b.cycles += 1
        self.assertEqual(b.units[1].stats()["physical_defense"],
                         Character("B").stats()["physical_defense"])

    def test_demon_possessed_golem(self):
        stats = TEMPLATES["Demon-Possessed Golem"].create(area_level=41).stats
        keys = ("hp", "physical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        self.assertEqual([stats[k] for k in keys], [30000, 450, 750, 750, 3, 1, 0])
        pdef = Character("A").stats()["physical_defense"]
        b, foe, lost = self.skill_turn("Demon-Possessed Golem", [(4, 1)], (3, 1))
        self.assertEqual(lost, [450 - pdef])
        self.assertEqual(b.units[0].movement.staggered, 3)

    def test_ascended_cultist_shaman(self):
        stats = TEMPLATES["Ascended Cultist Shaman"].create(area_level=41).stats
        keys = ("hp", "magical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        self.assertEqual([stats[k] for k in keys], [9000, 450, 750, 1200, 4, 2, 0])
        # Ten: nobody loses HP, everyone is Disoriented until the next Cycle End.
        b, foe, lost = self.skill_turn("Ascended Cultist Shaman",
                                       [(3, 2), (3, 3), (4, 7), (4, 0)], (0, 2))
        party = b.units[:-1]
        self.assertEqual(lost, [0, 0, 0, 0])
        self.assertEqual([u.disoriented for u in party], [True] * 4)
        b.cure(party[0], "disoriented")
        for expected in ([False, True, True, True], [False] * 4):
            b.cycle_end_debuffs()
            self.assertEqual([u.disoriented for u in party], expected)
            b.cycles += 1
        # Save Me!: 1 HP and no death this Cycle, half its HP at Cycle Start, once.
        foe.max_hp = foe.hp = 3000
        for _ in range(3):
            b.damage(party[0], foe, 99999, "test")
            self.assertEqual(foe.hp, 1)
        b.save_me()
        self.assertEqual(foe.hp, 1)           # not in the same Cycle
        b.cycles += 1
        b.save_me()
        self.assertEqual(foe.hp, 1501)
        b.damage(party[0], foe, 99999, "test")
        self.assertFalse(foe.alive)
        again = Enemy.from_dict(TEMPLATES["Ascended Cultist Shaman"].create().to_dict())
        self.assertEqual(again.save_me, 50)

    def test_legendary_mimic_comes_alone(self):
        from rpg.enemies import DIFFICULTY_1_BOSSES, DIFFICULTY_1_ENEMIES, pick_alone
        stats = TEMPLATES["Legendary Mimic"].create(area_level=41).stats
        keys = ("hp", "physical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        self.assertEqual([stats[k] for k in keys], [300000, 1500, 1500, 1500, 4, 2, 0])
        self.assertEqual(TEMPLATES["Legendary Mimic"].flees_after, 3)

        class Roll:
            def __init__(self, x):
                self.x = x

            def random(self):
                return self.x
        self.assertEqual([getattr(pick_alone(DIFFICULTY_1_ENEMIES, 81, Roll(x)), "name", None)
                          for x in (0.0, 0.0049, 0.005, 0.999)],
                         ["Legendary Mimic"] * 2 + [None] * 2)       # 0.5% of battles
        self.assertIsNone(pick_alone(DIFFICULTY_1_ENEMIES, 80, Roll(0.0)))
        d = Dungeon("D", 1, DIFFICULTY_1_ENEMIES, DIFFICULTY_1_BOSSES)
        rng, found = random.Random(3), 0
        for _ in range(4000):                 # Trials adding enemies change nothing
            names = [e.name for e in d.lineup(90, False, rng, 4, 4)]
            if "Legendary Mimic" in names:
                self.assertEqual(len(names), 1)
                found += 1
        self.assertTrue(8 <= found <= 35, found)

    def test_higher_demon_and_braka(self):
        from rpg.enemies import DIFFICULTY_1_BOSSES, pick
        keys = ("hp", "physical_defense", "magical_defense", "movement", "initiative", "evasion")
        for name, stat, numbers in (
                ("Higher Demon", "physical_damage", [180000, 999, 999, 4, 2, 0, 1500]),
                ("Braka, Son of Idatenmystar", "magical_damage",
                 [300000, 1200, 1800, 4, 2, 15, 1800])):
            stats = TEMPLATES[name].create(area_level=41).stats
            self.assertEqual([stats[k] for k in keys + (stat,)], numbers)
            self.assertTrue(TEMPLATES[name].boss)
        sheet = Character("A").stats()
        b, foe, lost = self.skill_turn("Higher Demon", [(3, 2), (3, 3), (4, 7), (4, 0)], (1, 2))
        self.assertEqual(lost, [600 - sheet["physical_defense"]] * 4)       # wherever they are
        b, foe, lost = self.skill_turn("Braka, Son of Idatenmystar", [(3, 2), (3, 3)], (1, 2))
        self.assertEqual(lost, [3000 - sheet["magical_defense"], 0])
        for floor in (81, 99):
            rng = random.Random(1)
            got = [pick(DIFFICULTY_1_BOSSES, floor, rng).name for _ in range(2000)]
            self.assertEqual(set(got), {"Higher Demon", "Braka, Son of Idatenmystar"})
            self.assertTrue(340 <= got.count("Braka, Son of Idatenmystar") <= 460)
        with self.assertRaises(ValueError):   # floor 100 is the Leader's
            pick(DIFFICULTY_1_BOSSES, 100, random.Random(1))

    def test_aggro_does_not_cancel_buffs_and_whole_map_skills(self):
        from rpg.battle import Battle

        def taunted(name):
            """Its skill turn under B's Aggro, its own target being A."""
            b = Battle([(Character("A"), (4, 0), None, None), (Character("B"), (4, 7), None, None)],
                       [(TEMPLATES[name].create(), (0, 0))], random.Random(1))
            foe = b.units[-1]
            for u in b.units[:-1]:
                u.hp = 10 ** 6
            b.units[0].hp -= 1
            foe.aggro_on, foe.aggro_turns = b.units[1].uid, 1
            b.cycles, foe.skill_timer.left = 1, 1
            before = [u.hp for u in b.units[:-1]]
            b.take_turn(foe)
            return b, foe, [x > u.hp for x, u in zip(before, b.units)]
        for name in ("Higher Demon", "Bird of Hell"):
            self.assertEqual(taunted(name)[2], [True, True], name)
        b, foe, lost = taunted("Ascended Cultist Shaman")
        self.assertEqual([u.disoriented for u in b.units[:-1]], [True, True])
        for name, buff in (("Goblin Scout", "Run"), ("Skeleton Shielder", "Shield Up")):
            b, foe, lost = taunted(name)
            self.assertTrue(foe.has_buff(buff), name)
            self.assertGreater(foe.tile[1], 3 if buff == "Run" else 0, name)     # towards B

    def test_idatenmystar(self):
        from rpg.battle import Battle
        from rpg.enemies import DIFFICULTY_1_BOSSES, DIFFICULTY_1_ENEMIES, DIFFICULTY_1_FINAL_BOSS
        from rpg.strategies import SkillClock
        d = Dungeon("D", 1, DIFFICULTY_1_ENEMIES, DIFFICULTY_1_BOSSES,
                    final_boss=DIFFICULTY_1_FINAL_BOSS)
        boss, = d.lineup(100, True, random.Random(1))
        self.assertTrue(boss.final_boss)
        keys = ("hp", "magical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        self.assertEqual([boss.stats[k] for k in keys], [690000, 2760, 1725, 1725, 6, 3, 15])
        again = Enemy.from_dict(boss.to_dict())
        self.assertEqual((again.skill_clock, again.power), (boss.skill_clock, 345))
        b = Battle([(Character(n), t, None, None) for n, t in zip("AB", [(3, 2), (4, 7)])],
                   [(boss, (1, 2))], random.Random(1))
        foe, mdef, seen = b.units[-1], b.units[0].stats()["magical_defense"], {}
        for b.cycles in range(1, 27):
            for u in b.units[:-1]:
                u.hp = 10 ** 6
            foe.hp = foe.max_hp
            b.memo = None
            b.take_turn(foe)
            seen[b.cycles] = [10 ** 6 - u.hp for u in b.units[:-1]]
            if b.cycles in (4, 5, 26):        # Demonic Advent stays
                grown = b.cycles > 4
                self.assertEqual([foe.stats()[k] for k in keys[1:4]],
                                 [4140, 2415, 2415] if grown else [2760, 1725, 1725])
        self.assertEqual(seen[5], [0, 0])     # the buff is that turn's action
        self.assertEqual([c for c in seen if min(seen[c]) > 0], [15, 20, 25])
        self.assertEqual(seen[15], [20700 - mdef] * 2)
        # Aggro doesn't cancel them, and it still goes for the taunter on the other turns.
        b = Battle([(Character(n), t, None, None) for n, t in zip("AB", [(3, 2), (4, 7)])],
                   [(DIFFICULTY_1_FINAL_BOSS.create(final_boss=True, area_level=50), (1, 2))],
                   random.Random(1))
        foe, seen = b.units[-1], {}
        for b.cycles in range(1, 17):
            for u in b.units[:-1]:
                u.hp = 10 ** 6
            b.units[0].hp -= 1                # its own target would be A
            foe.aggro_on, foe.aggro_turns, b.memo = b.units[1].uid, 1, None
            before = [u.hp for u in b.units[:-1]]
            b.take_turn(foe)
            seen[b.cycles] = [x > u.hp for x, u in zip(before, b.units)]
        self.assertEqual((seen[1], seen[5], seen[6], seen[15]),
                         ([False, True], [False] * 2, [False, True], [True] * 2))
        self.assertEqual(foe.stats()["magical_damage"], 4140)
        # A Cycle spent Stunned: the skill comes on the next turn, the rest stay on time.
        clock = SkillClock((("X", 5, 0), ("Y", 15, 5)))
        self.assertEqual([c for c in range(1, 32) if c not in (5, 15)
                          and clock.next_turn_uses_skill(c)], [6, 16, 20, 25, 30])
        clock = SkillClock((("X", 5, 0),))    # Windswept: 1 Cycle later
        clock.delay()
        clock.delay()
        self.assertEqual([c for c in range(1, 9) if clock.next_turn_uses_skill(c)], [6])

    def test_exp_curve_and_penalty(self):
        from rpg.character import exp_to_next
        from rpg.dungeon import default_rewards, enemy_exp, exp_percent
        self.assertEqual([exp_to_next(n) for n in (1, 2, 3)], [600, 648, 700])
        self.assertGreater(exp_to_next(75), 10 * exp_to_next(74))     # the desert
        self.assertEqual([enemy_exp(f) for f in (1, 21, 41, 61, 81)], [10, 30, 70, 137, 240])
        self.assertEqual(enemy_exp(1, boss=True), 50)
        # each enemy's own %: 100 + 105 + 105 + 150 of 10
        some = [TEMPLATES[n].create() for n in ("Goblin", "Skeleton Archer", "Skeleton Archer", "Orc")]
        self.assertEqual(default_rewards(some, 1, False)[0], 46)
        self.assertEqual(default_rewards([TEMPLATES["Orc Shaman"].create()], 1, True)[0], 70)
        demon = TEMPLATES["Lesser Demon"].as_normal(attack=200).create()
        self.assertEqual(default_rewards([demon], 61, False)[0], 275)
        self.assertEqual(type(demon).from_dict(demon.to_dict()).exp, 200)
        # Area Level 20 (floor 40): levels 10-30 get full exp
        self.assertEqual([exp_percent(n, 40) for n in (10, 30, 31, 35, 39, 40, 60, 9, 1)],
                         [100, 100, 90, 50, 10, 5, 5, 90, 10])
        self.assertEqual([exp_percent(75, f) for f in (94, 95, 100)], [5, 100, 100])

    def test_exp_penalty_is_per_member(self):
        low, high = hero("Ann"), hero("Bob")
        high.level = 60
        run = DungeonRun([low, high], Dungeon("t", 1, []), rng=random.Random(4))
        run.add_exp(100, 1)
        self.assertEqual((low.exp, high.exp), (100, 5))

    def test_crystal_drops(self):
        from rpg.dungeon import CRYSTAL_DROP_PERCENT, drop_percent, roll_crystals
        from rpg.enhancement import CRYSTAL_KINDS
        self.assertEqual([drop_percent(1), drop_percent(1, 700), drop_percent(5, 1000),
                          drop_percent(5, 9900)], [1, 8, 55, 100])
        roll = lambda x: type("R", (), {"random": lambda s: x})()
        kind = "enhancement_crystals"
        self.assertEqual(roll_crystals(4, False, 0, roll(0.0099)), {kind: 4})   # each enemy rolls
        self.assertEqual([CRYSTAL_DROP_PERCENT[k + "_crystals"] for k in
                          ("enhancement", "upgrade", "removal", "reforging", "polishing", "altering",
                           "transcendence")],
                         [(1, 5), (0.4, 2), (0.24, 1.2), (0.16, 0.8), (0.125, 0.625), (0.125, 0.625),
                          (0.025, 0.125)])
        self.assertEqual(set(CRYSTAL_DROP_PERCENT), set(CRYSTAL_KINDS))
        self.assertEqual(roll_crystals(4, False, 0, roll(0.01)), {})
        self.assertEqual(roll_crystals(1, True, 0, roll(0.0499)), {kind: 1})
        self.assertEqual(roll_crystals(1, True, 0, roll(0.05)), {})
        self.assertEqual(roll_crystals(2, False, 700, roll(0.0799)), {kind: 2})
        n = roll_crystals(100000, False, 0, random.Random(1))[kind]
        self.assertAlmostEqual(n / 1000.0, 1.0, delta=0.15)

    def test_gold(self):
        from rpg.dungeon import default_rewards
        rats = [Enemy("Rat", {"hp": 1, "physical_damage": 1}) for _ in range(3)]
        self.assertEqual([default_rewards(rats, 1, False)[1], default_rewards(rats, 99, False)[1],
                          default_rewards(rats[:1], 50, True)[1]], [30, 30, 100])
        run = DungeonRun([hero("Ann", attack=500)], Dungeon("t", 1, [rats[0]], [rats[1]], floors=1),
                         rng=random.Random(4))
        spy = TEMPLATES["Daemian, the Cultist's Spy and Looter"].create(area_level=25)
        self.assertEqual(default_rewards([spy], 50, True)[1], 5000)
        self.assertEqual(type(spy).from_dict(spy.to_dict()).gold, 5000)
        run.party[0].gold_bonus = lambda: 50
        run.run()
        killed = sum(len(b.result.summary.deaths) for b in run.battles)
        self.assertEqual(run.gold, (killed - 1) * 15 + 150)

    def test_floor_100_gives_one_of_three_chests(self):
        from rpg.loot import Chest, InventoryFull
        weak = EnemyTemplate("Rat", "physical", attack=1, hp=1)     # a new one each fight
        def cleared(floors, secret=()):
            ann = hero("Ann", attack=10 ** 6, VIT=10 ** 5)
            run = DungeonRun([ann], Dungeon("t", 1, [weak], [weak], floors=floors),
                             rng=random.Random(4), trial_choice=lambda offered, run: None)
            for name in secret:
                run.trials.grades[name] = 5
            run.run()
            self.assertTrue(run.cleared)
            return run
        with self.assertRaises(ValueError):               # only floor 100
            cleared(3).pick_chest(0)
        run = cleared(100)
        self.assertEqual(len(run.chests), 3)
        self.assertEqual(len(cleared(100, ("Overlord", "Titan")).chests), 4)
        with self.assertRaises(ValueError):
            run.pick_chest(3)
        item, loot_before = run.chests[0].item, len(run.loot)
        run.pick_chest(0)
        self.assertEqual((run.loot[-1], len(run.loot)), (item, loot_before + 1))
        with self.assertRaises(ValueError):               # just one
            run.pick_chest(1)
        gold = run.gold
        run.chests = [Chest(currency="gold", amount=50000)]
        run.pick_chest(0)
        self.assertEqual(run.gold, gold + 50000)
        had = run.crystals.get("polishing_crystals", 0)
        run.chests = [Chest(currency="polishing_crystals", amount=5)]
        size, run.inventory.size = run.inventory.size, len(run.inventory.slots)
        if not run.inventory.polishing_crystals:
            with self.assertRaises(InventoryFull):        # make room, then pick
                run.pick_chest(0)
            self.assertEqual(len(run.chests), 1)
        run.inventory.size = size
        run.pick_chest(0)
        self.assertEqual(run.crystals["polishing_crystals"], had + 5)

    def test_mimics_and_daemian_always_drop_loot(self):
        from rpg.dungeon import guaranteed_drops
        rng = random.Random(2)
        for name, rarity in (("Mimic", "rare"), ("Epic Mimic", "epic"),
                             ("Legendary Mimic", "legendary")):
            bundles, crystals = guaranteed_drops([TEMPLATES[name].create()], 90, 1, 0, rng)
            self.assertEqual(([b.rarity for b in bundles], crystals), ([rarity], {}))
        spy = TEMPLATES["Daemian, the Cultist's Spy and Looter"].create()
        self.assertEqual(type(spy).from_dict(spy.to_dict()).drops, spy.drops)
        rarities, amounts = set(), {"enhancement_crystals": set(), "reforging_crystals": set()}
        for _ in range(500):
            bundles, crystals = guaranteed_drops([spy], 50, 1, 0, rng)
            self.assertEqual((len(bundles), bundles[0].level), (1, 25))
            rarities.add(bundles[0].rarity)
            for kind, n in crystals.items():
                amounts[kind].add(n)
        self.assertEqual(rarities, {"normal", "rare", "epic", "legendary"})
        self.assertEqual(amounts, {"enhancement_crystals": set(range(10, 21)),
                                   "reforging_crystals": {3, 4, 5}})
        self.assertEqual(guaranteed_drops([TEMPLATES["Goblin"].create()], 1, 1, 0, rng), ([], {}))

    def test_loot_goes_into_the_party_inventory(self):
        from rpg.loot import Bundle, Inventory, LootFilter
        weak = EnemyTemplate("Rat", "physical", attack=1, hp=1)
        def go(inventory, loot_filter=None):
            return DungeonRun([hero("Ann", attack=500)], Dungeon("t", 1, [weak], [weak], floors=1),
                              rng=random.Random(4), inventory=inventory, loot_filter=loot_filter)
        inv = Inventory(gold=7, size=3)
        old = Bundle("normal", 1)
        inv.add(old)
        run = go(inv, LootFilter(["normal"], swap_lower_rarity=True))
        ignored, a, b, c = (Bundle(r, 1) for r in ("normal", "rare", "epic", "rare"))
        run.add_rewards(5, [ignored, a, b, c])
        self.assertEqual(inv.slots, [a, b, c])                 # `old` swapped out for c
        self.assertEqual((run.loot, run.left_behind, inv.gold), ([a, b, c], [ignored, old], 12))
        better = Bundle("legendary", 1)
        run.add_rewards(0, [better])
        self.assertEqual(run.loot, [b, c, better])
        run.add_crystals("upgrade_crystals", 4)                 # no room
        self.assertEqual((run.crystals, inv.upgrade_crystals), ({}, 0))
        inv = Inventory()
        run = go(inv, LootFilter(crystal_limits={"upgrade_crystals": 5},
                                 crystal_list=["removal_crystals"]))
        inv.add_crystals("upgrade_crystals", 3)
        run.pick_up_crystals("upgrade_crystals", 4)
        run.pick_up_crystals("removal_crystals", 4)
        self.assertEqual((run.crystals, inv.upgrade_crystals), ({"upgrade_crystals": 2}, 5))
        run.add_crystals("removal_crystals", 4)      # a picked chest: no filter
        self.assertEqual(inv.removal_crystals, 4)
        inv = Inventory()
        run = go(inv)
        run.run()
        self.assertEqual((inv.gold, len(inv.bundles())), (run.gold, len(run.loot)))
        self.assertGreater(run.gold, 0)

    def test_potions(self):
        from rpg.dungeon import POTION_DROP_PERCENT, roll_crystals
        from rpg.loot import Inventory
        self.assertEqual(POTION_DROP_PERCENT, {"hp_potions": (0.1, 1), "mp_potions": (0.1, 1)})
        n = roll_crystals(100000, True, 0, random.Random(1), POTION_DROP_PERCENT)
        self.assertEqual(set(n), {"hp_potions", "mp_potions"})
        self.assertAlmostEqual(n["hp_potions"] / 1000.0, 1, delta=0.15)
        bag = Inventory()
        bag.add_crystals("hp_potions", 2)
        bag.add_crystals("mp_potions", 1)
        ann = hero("Ann", VIT=50, INT=50)
        rat = Enemy("Rat", {"hp": 50, "physical_damage": 1})
        fight = Battle([(ann, (PARTY_ROW_, 1), None, None)], [(rat, (ENEMY_ROW, 1))],
                       random.Random(1), potions=bag)
        unit = next(u for u in fight.units if u.character is ann)
        fight.drink_potions(unit)                                   # full: nothing
        self.assertEqual(fight.potions_used, {})
        unit.hp, unit.mp = unit.max_hp * 51 // 100 + 1, unit.max_mp * 30 // 100
        hp, mp = unit.hp, unit.mp
        fight.drink_potions(unit)                                   # MP only: at 30%
        self.assertEqual((unit.hp, unit.mp - mp), (hp, unit.max_mp // 10))
        unit.hp = 1
        for _ in range(5):                                          # one each time, 2 in all
            fight.drink_potions(unit)
        self.assertEqual(unit.hp, 1 + 2 * (unit.max_hp // 10))
        self.assertEqual((fight.potions_used, len(bag.slots)),
                         ({"hp_potions": 2, "mp_potions": 1}, 0))
        bag.add_crystals("hp_potions", 1)
        unit.hp, ann.potion_at["hp_potions"] = 1, 0                 # never
        fight.drink_potions(unit)
        self.assertEqual(bag.hp_potions, 1)
        self.assertEqual(Character.from_dict(ann.to_dict()).potion_at, ann.potion_at)

    def test_bundle_drops(self):
        from rpg.dungeon import roll_bundles
        n = len(roll_bundles(100000, 1, 1, False, 0, 0, random.Random(1)))
        self.assertAlmostEqual(n / 1000.0, 0.5, delta=0.1)
        n = len(roll_bundles(20000, 1, 1, True, 0, 0, random.Random(1)))
        self.assertAlmostEqual(n / 200.0, 3, delta=0.4)
        n = len(roll_bundles(20000, 100, 1, False, 539, 0, random.Random(1)))
        self.assertAlmostEqual(n / 200.0, 3.195, delta=0.4)
        found = roll_bundles(300, 100, 1, True, 9900, 0, random.Random(2))
        self.assertEqual((len(found), found[0].level, found[0].item_level), (300, 50, 5))

    def test_every_tenth_boss_always_drops_a_bundle(self):
        from rpg.dungeon import roll_bundles
        never = type("R", (random.Random,), {"random": lambda s: 0.999})(1)
        sure = [f for f in range(1, 101) if roll_bundles(1, f, 1, True, 0, 0, never)]
        self.assertEqual(sure, [10, 20, 30, 40, 50, 60, 70, 80, 90])
        self.assertEqual(roll_bundles(4, 10, 1, False, 0, 0, never), [])    # only the boss

    def test_run_collects_bundles_and_area_level_counts(self):
        from rpg.loot import Bundle
        weak = Enemy("Rat", {"hp": 1, "physical_damage": 1})
        run = DungeonRun([hero("Ann", attack=500)], Dungeon("t", 1, [weak], [weak], floors=3),
                         rng=random.Random(4))
        run.party[0].loot_bonus = lambda: 19900      # 0.5% -> 100%
        run.run()
        self.assertTrue(run.cleared)
        self.assertEqual([b.loot_bonus - 19900 for b in run.battles], [0] * 10 + [11] * 5)
        self.assertEqual(len(run.loot), sum(len(b.result.summary.deaths) for b in run.battles))
        self.assertTrue(all(isinstance(x, Bundle) for x in run.loot))

    def test_mastery_exp(self):
        from rpg.character import Character, mastery_exp_to_next
        from rpg.skills import HOLY_MAGIC, magic_type
        self.assertEqual([mastery_exp_to_next(n) for n in (1, 2)], [5200, 5980])
        self.assertAlmostEqual(sum(mastery_exp_to_next(n) for n in range(1, 20)), 458700, delta=100)
        # in a run: same exp and penalty as the character's; the dead get none
        low, high, dead = hero("Ann"), hero("Bob"), hero("Cy")
        high.level = 60
        run = DungeonRun([low, high, dead], Dungeon("t", 1, []), rng=random.Random(4))
        run.hp["Cy"] = 0
        run.add_exp(6000, 1)
        kind = low.weapon_type()
        self.assertEqual((low.arts_level(kind), low.arts_exp[kind]), (2, 800))
        self.assertEqual((high.arts_level(kind), high.arts_exp[kind]), (1, 300))
        self.assertEqual(dead.arts_exp, {})
        self.assertEqual(low.masteries_in_use(), [kind])
        again = Character.from_dict(low.to_dict())
        self.assertEqual((again.arts_levels, again.arts_exp), (low.arts_levels, low.arts_exp))
        # a staff trains its element and Holy; the class doubles only its own
        mage = hero("Di")
        mage.masteries_in_use = lambda: [magic_type("fire"), HOLY_MAGIC]
        mage.character_class = "Mage Trainee"
        mage.gain_mastery_exp(100)
        self.assertEqual(mage.arts_exp, {"fire magic": 200, HOLY_MAGIC: 100})
        # stops at 50
        low.arts_levels[kind] = 49
        low.gain_mastery_exp(10 ** 9)
        self.assertEqual((low.arts_level(kind), low.arts_exp[kind]), (50, 0))

    def test_daemian(self):
        from rpg.enemies import DIFFICULTY_1_BOSSES, pick
        name = "Daemian, the Cultist's Spy and Looter"
        keys = ("hp", "physical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        for level, numbers in ((1, [5000, 450, 150, 150, 4, 2, 0]),
                               (21, [10000, 900, 300, 300, 4, 2, 0])):
            stats = TEMPLATES[name].create(area_level=level).stats
            self.assertEqual([stats[k] for k in keys], numbers)
        roll = lambda x, floor: pick(DIFFICULTY_1_BOSSES, floor,
                                     type("R", (), {"random": lambda s: x})()).name
        for floor in (41, 60):                    # exactly 1%
            self.assertEqual([roll(x, floor) == name for x in (0.0, 0.0099, 0.01, 0.999)],
                             [True, True, False, False])
        self.assertNotEqual(roll(0.0, 40), name)
        b, foe, lost = self.skill_turn(name, [(3, 2), (3, 3)], (1, 2))
        self.assertEqual(lost, [1125 - b.units[0].stats()["physical_defense"], 0])

    def test_dagger_thrower_and_flesh_golem(self):
        keys = ("hp", "physical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        for name, one, floor_41 in (
                ("Demon Cultist Dagger Thrower", [300, 120, 20, 20, 4, 2, 15],
                 [600, 240, 40, 40, 4, 2, 15]),
                ("Flesh Golem", [1500, 70, 100, 100, 3, 1, 0], [3000, 140, 200, 200, 3, 1, 0])):
            for level, numbers in ((1, one), (21, floor_41)):
                stats = TEMPLATES[name].create(area_level=level).stats
                self.assertEqual([stats[k] for k in keys], numbers)
        self.assertEqual(TEMPLATES["Flesh Golem"].skill, "Body Slam")
        self.assertEqual(TEMPLATES["Demon Cultist Dagger Thrower"].attack_range, "ranged")
        pdef = Character("A").stats()["physical_defense"]
        b, foe, lost = self.skill_turn("Demon Cultist Dagger Thrower", [(3, 2), (3, 3)], (1, 2))
        self.assertEqual(lost, [2 * (156 - pdef), 0])       # PDEF counts on each dagger
        self.assertEqual(b.real_hits, 2)

    def test_demon_cultist_bosses(self):
        from rpg.enemies import DIFFICULTY_1_BOSSES
        keys = ("hp", "physical_damage", "magical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        for name, one, floor_41, basic in (
                ("Demon Cultist Devout", [3500, 240, 0, 70, 70, 4, 2, 0],
                 [7000, 480, 0, 140, 140, 4, 2, 0], "Demon Cultist"),
                ("Demon Cultist Archmage", [2500, 0, 300, 40, 100, 4, 2, 0],
                 [5000, 0, 600, 80, 200, 4, 2, 0], "Demon Cultist Mage")):
            t = TEMPLATES[name]
            for level, numbers in ((1, one), (21, floor_41)):
                stats = t.create(area_level=level).stats
                self.assertEqual([stats.get(k, 0) for k in keys], numbers)
            self.assertEqual((t.boss, t.skill, t.attack_range),
                             (True, TEMPLATES[basic].skill, TEMPLATES[basic].attack_range))
        spawns = dict((s.template.name, s) for s in DIFFICULTY_1_BOSSES if s.last == 60)
        devout, archmage = (spawns["Demon Cultist " + n] for n in ("Devout", "Archmage"))
        self.assertEqual((devout.first, archmage.first), (41, 45))
        self.assertLess(archmage.chance, devout.chance)

    def test_lesser_demon(self):
        from rpg.enemies import DIFFICULTY_1_BOSSES
        t = TEMPLATES["Lesser Demon"]
        keys = ("hp", "physical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        for level, numbers in ((1, [3000, 350, 60, 60, 6, 3, 0]),
                               (18, [5550, 647, 111, 111, 6, 3, 0])):
            stats = t.create(area_level=level).stats
            self.assertEqual([stats[k] for k in keys], numbers)
        spawn, = [s for s in DIFFICULTY_1_BOSSES if s.template is t]
        self.assertEqual((spawn.first, spawn.last, t.boss), (35, 40, True))
        others = [s.chance for s in DIFFICULTY_1_BOSSES if s.open_on(35) and s is not spawn]
        self.assertEqual(others, [spawn.chance * 2] * 2)      # the rarest of the 3
        b, foe, lost = self.skill_turn("Lesser Demon", [(3, 2), (3, 3)], (1, 2))
        self.assertEqual(lost, [700 - b.units[0].stats()["physical_defense"], 0])

    def test_golems_slam_and_stagger(self):
        from rpg.enemies import DIFFICULTY_1_BOSSES, DIFFICULTY_1_ENEMIES
        keys = ("hp", "physical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        for name, first, floor21, boss in (
                ("Lesser Cracked Golem", [600, 40, 35, 35, 3, 1, 0], [900, 60, 52, 52, 3, 1, 0], False),
                ("Rock Golem", [3500, 180, 60, 60, 3, 1, 0], [5250, 270, 90, 90, 3, 1, 0], True)):
            t = TEMPLATES[name]
            for level, numbers in ((1, first), (11, floor21)):
                stats = t.create(area_level=level).stats
                self.assertEqual([stats[k] for k in keys], numbers)
            self.assertEqual((t.boss, t.skill), (boss, "Body Slam"))
            spawn, = [s for s in (DIFFICULTY_1_BOSSES if boss else DIFFICULTY_1_ENEMIES)
                      if s.template is t]
            self.assertEqual((spawn.first, spawn.last), (21, 40))
            b, foe, lost = self.skill_turn(name, [(3, 2)], (1, 2))
            u = b.units[0]
            self.assertEqual(lost, [first[1] - u.stats()["physical_defense"]])
            self.assertEqual(u.movement.staggered, 2)

    def test_lost_soul_possesses(self):
        from rpg.enemies import DIFFICULTY_1_ENEMIES
        keys = ("hp", "magical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        t = TEMPLATES["Lost Soul"]
        for level, numbers in ((1, [50, 200, 0, 0, 3, 1, 75]), (11, [75, 300, 0, 0, 3, 1, 75])):
            stats = t.create(area_level=level).stats
            self.assertEqual([stats[k] for k in keys], numbers)
        self.assertTrue(t.create().casts_bolt)
        spawns = dict((s.template.name, s) for s in DIFFICULTY_1_ENEMIES)
        soul = spawns["Lost Soul"]
        self.assertEqual((soul.first, soul.last, soul.chance * 2),
                         (21, 40, spawns["Giant Spider"].chance))
        b, foe, lost = self.skill_turn("Lost Soul", [(3, 2)], (1, 2))
        self.assertEqual(lost, [300 - b.units[0].stats()["magical_defense"]])

    def test_giant_spider_webs_and_stuns(self):
        from rpg.enemies import DIFFICULTY_1_ENEMIES
        keys = ("hp", "physical_damage", "physical_defense", "magical_defense",
                "movement", "initiative", "evasion")
        t = TEMPLATES["Giant Spider"]
        for level, numbers in ((1, [350, 70, 35, 35, 4, 2, 0]),
                               (11, [525, 105, 52, 52, 4, 2, 0])):
            stats = t.create(area_level=level).stats
            self.assertEqual([stats[k] for k in keys], numbers)
        spawn, = [s for s in DIFFICULTY_1_ENEMIES if s.template is t]
        self.assertEqual((spawn.first, spawn.last), (21, 40))
        pdef = Character("A").stats()["physical_defense"]
        b, foe, lost = self.skill_turn("Giant Spider", [(3, 2)], (1, 2))
        self.assertEqual((lost, b.units[0].stunned), ([84 - pdef], 1))

    def test_club_hit_and_dark_hex(self):
        self.assertEqual((get_skill("Club Hit").damage_percent, TEMPLATES["Orc"].skill),
                         (200, "Club Hit"))
        b, foe, lost = self.skill_turn("Orc Shaman", [(3, 2), (3, 3), (4, 3), (3, 7)], (1, 2))
        mdef = b.units[0].stats()["magical_defense"]
        self.assertEqual(lost, [150 - mdef] * 3 + [0])

    def test_goblin_grows_5_percent_per_area_level(self):
        from rpg.enemies import TEMPLATES
        d = Dungeon("Cave", 1, [TEMPLATES["Goblin"]])
        keys = ("hp", "physical_damage", "physical_defense", "magical_defense",
                "movement", "initiative")
        for floor, numbers in ((1, [100, 35, 15, 15, 4, 2]), (2, [100, 35, 15, 15, 4, 2]),
                               (3, [105, 36, 15, 15, 4, 2]), (20, [145, 50, 21, 21, 4, 2])):
            stats = d.lineup(floor, False, random.Random(1))[0].stats
            self.assertEqual([stats[k] for k in keys], numbers)

    def test_goblin_numbers_at_area_level_1(self):
        from rpg.enemies import TEMPLATES
        stats = TEMPLATES["Goblin"].create().stats
        self.assertEqual([stats[k] for k in ("hp", "physical_damage", "physical_defense",
                                             "magical_defense")], [100, 35, 15, 15])


if __name__ == "__main__":
    unittest.main()
