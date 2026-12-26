import random
import unittest

from rpg import loot
from rpg.dungeon import Dungeon, EntryBlocked
from rpg.enemies import EnemyTemplate
from rpg.game import Game, Party, dungeon_list, new_party

PICKS = [("Tank", "Blocker", "sword"), ("Axe", "Axe Trainee", "axe"),
         ("Mage", "Mage Trainee", "staff"), ("Cleric", "Cleric Trainee", "staff")]


def ready(name, human=False, strong=False):
    p = new_party(name, PICKS, human, random.Random(1))
    for c in p.members:
        main = "INT" if c.weapon_type() == "staff" else "STR"
        c.allocate(main, 60)
        c.allocate("VIT", 40)
        if strong:
            c.attributes[main] = c.attributes["VIT"] = 10 ** 6
        c.close_sheet()
    return p


def cave(floors=2, attack=1):
    rat = EnemyTemplate("Rat", "physical", attack=attack, hp=1)
    return Dungeon("Cave", 1, [rat], [rat], floors=floors)


class NewPartyTest(unittest.TestCase):
    def test_starts_with_four_weapons_and_nothing_else(self):
        p = new_party("A", PICKS)
        for c in p.members:
            self.assertEqual([s for s, i in c.equipment.items() if i is not None], ["weapon"])
            self.assertEqual((c.level, c.ability_points), (1, 100))
        self.assertEqual((p.inventory.gold, len(p.inventory.slots), p.tokens), (0, 0, 0))

    def test_rules(self):
        with self.assertRaises(ValueError):
            new_party("A", PICKS[:3])
        with self.assertRaises(ValueError):
            new_party("A", PICKS[:3] + [PICKS[0]])                    # same name twice
        with self.assertRaises(ValueError):
            new_party("A", PICKS[:3] + [("X", "Defender", "sword")])  # not a beginner class
        with self.assertRaises(ValueError):
            Game([ready("A"), ready("A")])
        Game([ready(n, human=True) for n in "ABCD"])                  # up to 4 players
        with self.assertRaises(ValueError):
            Game([ready(n) for n in "ABCDE"])


class LoopTest(unittest.TestCase):
    def test_turns_rounds_and_records(self):
        g = Game([ready("A", strong=True), ready("B")], [cave(), cave(attack=10 ** 7)], seed=1)
        self.assertEqual((g.round, g.party.name), (1, "A"))
        run = g.take_turn()
        self.assertTrue(run.cleared)
        a, b = g.parties
        self.assertEqual((a.runs, a.clears, a.best_floor, a.tokens), (1, 1, 2, 1))
        self.assertGreater(a.inventory.gold, 0)
        self.assertEqual((g.round, g.party.name), (1, "B"))
        g.take_turn(g.dungeons[1])                                    # wipes, then respawns
        self.assertEqual((b.runs, b.clears, b.best_floor), (1, 0, 1))
        self.assertFalse(any(c.in_dungeon for c in b.members))
        self.assertEqual((g.round, g.party.name), (2, "A"))
        self.assertEqual([p.name for p in g.leaderboard()], ["A", "B"])

    def test_a_turn_is_one_run(self):
        g = Game([ready("A", strong=True), ready("B")], [cave()], seed=1)
        with self.assertRaises(RuntimeError):
            g.end_turn()
        run = g.start_run()
        with self.assertRaises(RuntimeError):
            g.start_run()
        run.fight_next()
        with self.assertRaises(RuntimeError):
            g.end_turn()
        run.run()
        self.assertIs(g.end_turn(), run)
        self.assertEqual(g.party.name, "B")

    def test_unusable_gear_keeps_the_turn(self):
        g = Game([new_party("A", PICKS), ready("B")], [cave()])       # no points spent
        with self.assertRaises(EntryBlocked):
            g.take_turn()
        self.assertEqual((g.party.name, g.run, g.party.runs), ("A", None, 0))

    def race(self, a_tokens, b_tokens, b_strong=False):
        g = Game([ready("A", strong=True), ready("B", strong=b_strong)],
                 [cave(floors=100), cave(attack=10 ** 7)], seed=1)
        a, b = g.parties
        a.tokens, b.tokens = a_tokens, b_tokens
        a.inventory.size = b.inventory.size = 500
        return g, a, b

    def test_the_round_is_finished_before_anyone_wins(self):
        g, a, b = self.race(9, 5)
        g.take_turn()
        self.assertEqual((a.tokens, g.winner, g.party), (10, None, b))
        g.take_turn(g.dungeons[1])
        self.assertEqual((g.winner, g.round, a.runs, b.runs), (a, 1, 1, 1))
        with self.assertRaises(RuntimeError):
            g.take_turn()

    def test_most_tokens_wins_even_if_someone_got_to_ten_first(self):
        g, a, b = self.race(9, 10, b_strong=True)
        g.take_turn()
        g.take_turn()
        self.assertEqual((a.tokens, b.tokens, g.winner), (10, 11, b))

    def test_a_tie_plays_another_round(self):
        g, a, b = self.race(9, 9, b_strong=True)
        g.take_turn()
        g.take_turn()
        self.assertEqual((a.tokens, b.tokens, g.winner, g.round), (10, 10, None, 2))
        a.pick_chest(1)
        g.take_turn()
        b.pick_chest(1)
        b.tokens -= 1                                                 # b falls short: 10 to 11
        g.take_turn()
        self.assertEqual((a.tokens, b.tokens, g.winner), (11, 10, a))

    def test_chest_has_to_be_picked_before_the_next_run(self):
        g = Game([ready("A", strong=True)], [cave(floors=100)], seed=1)
        p = g.party
        p.inventory.size = 500
        with self.assertRaises(ValueError):
            p.pick_chest(0)
        g.take_turn()
        self.assertEqual(len(p.chests), 3)
        with self.assertRaises(ValueError):
            g.start_run()
        p.pick_chest(1)
        self.assertEqual(p.chests, [])
        g.take_turn()
        self.assertEqual((p.clears, p.tokens, g.round), (2, 2, 3))

    def test_leaderboard_ties(self):
        g = Game([ready(n) for n in "ABCD"])
        for p, (tokens, floor, run) in zip(g.parties, [(0, 50, 9), (1, 100, 30), (0, 50, 4), (0, 60, 40)]):
            p.tokens, p.best_floor, p.best_floor_run = tokens, floor, run
        self.assertEqual([p.name for p in g.leaderboard()], list("BDCA"))

    def test_same_seed_same_game(self):
        def floors():
            g = Game([ready("A"), ready("B")], seed=5)
            g.play(lambda game, party: None, max_rounds=3)
            return [(p.best_floor, p.inventory.gold, [c.exp for c in p.members]) for p in g.parties]
        self.assertEqual(floors(), floors())


class StartingBundleTest(unittest.TestCase):
    def party(self, points):
        p = new_party("A", [("A%d" % i, "Blocker", "sword") for i in range(4)], rng=random.Random(1))
        for m in p.members:
            for a, n in points.items():
                m.allocate(a, n)
        p.get_starting_bundles()
        return p

    def test_level_1_gear_someone_can_wear(self):
        rng = random.Random(1)
        for points in ({"STR": 60, "VIT": 40}, {"VIT": 100}, {"INT": 100}, {"DEX": 50, "INT": 50}):
            p = self.party(points)
            self.assertEqual([b.name for b in p.inventory.slots], ["Normal Starting Bundle"] * 2)
            before = [dict(m.equipment) for m in p.members]
            for _ in range(60):
                item = p.inventory.slots[0].open(rng, party=p.members)
                self.assertEqual((item.rarity, item.level_requirement), ("normal", 1))
                self.assertNotEqual(item.kind, "weapon")
                self.assertEqual(item.unmet_requirements(p.members[0].total_attributes(), 1), {})
                self.assertNotEqual(getattr(item, "subweapon_type", None), "quiver")    # no bow
            self.assertEqual([m.equipment for m in p.members], before)       # only tried on copies

    def test_gear_that_doesnt_fit_yet_changes_nothing(self):
        """Bases are checked one by one, whatever else is worn."""
        p = self.party({"VIT": 100})           # the sword needs STR
        self.assertTrue(p.members[0].unmet_requirements())
        self.assertEqual(p.inventory.slots[1].open(random.Random(2), party=p.members).level_requirement, 1)

    def test_it_survives_saving(self):
        b = self.party({"STR": 100}).inventory.slots[0]
        self.assertTrue(loot.Bundle.from_dict(b.to_dict()).starting)
        self.assertNotIn("starting", loot.Bundle("normal", 1).to_dict())


class StuckTest(unittest.TestCase):
    def setUp(self):
        self.p = new_party("A", [("A%d" % i, "Axe Trainee", "axe") for i in range(4)],
                           rng=random.Random(1))
        for m in self.p.members:
            m.allocate("STR", 100)

    def test_help_once_after_more_than_5_runs_in_a_row(self):
        ogre = EnemyTemplate("Ogre", "physical", attack=10 ** 7, hp=10 ** 7)
        g = Game([self.p], [Dungeon("Cave", 1, [ogre], [ogre], floors=2)], seed=1)
        helped = [g.take_turn().helped for _ in range(12)]
        self.assertEqual(helped, [False] * 5 + [True] + [False] * 6)
        self.assertEqual((self.p.inventory.gold, [b.rarity for b in self.p.inventory.slots]),
                         (1000, ["rare", "normal"]))

    def test_a_deeper_run_starts_the_count_over(self):
        rng = random.Random(1)
        self.assertFalse(any(self.p.help_if_stuck(f, 1, rng) for f in (1, 1, 1, 1, 1, 2, 1, 1)))
        self.assertEqual(self.p.stuck_runs, 2)

    def test_a_full_bag_gets_it_later(self):
        bag, rng = self.p.inventory, random.Random(1)
        bag.slots = [loot.Bundle("normal", 1) for _ in range(bag.size - 1)]
        self.assertFalse(any(self.p.help_if_stuck(1, 1, rng) for _ in range(8)))
        self.assertEqual(bag.gold, 0)
        bag.slots = []
        self.assertTrue(self.p.help_if_stuck(1, 1, rng))


class TokenRingTest(unittest.TestCase):
    def test_costs_a_token(self):
        p = ready("A")
        with self.assertRaises(ValueError):
            p.buy_token_ring()
        p.tokens = 2
        p.inventory.size = 0
        with self.assertRaises(loot.InventoryFull):
            p.buy_token_ring()
        self.assertEqual(p.tokens, 2)
        p.inventory.size = 60
        ring = p.buy_token_ring()
        self.assertEqual((p.tokens, p.inventory.slots), (1, [ring]))
        p.inventory.break_down(ring)
        self.assertEqual(p.inventory.transcendence_crystals, 2)


class DungeonListTest(unittest.TestCase):
    def test_playtest_1_has_one(self):
        d, = dungeon_list()
        self.assertEqual((d.difficulty, d.floors, d.final_boss is not None), (1, 100, True))


if __name__ == "__main__":
    unittest.main()
