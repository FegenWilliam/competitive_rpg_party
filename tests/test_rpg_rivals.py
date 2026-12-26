import io
import random
import unittest
from contextlib import redirect_stdout

from rpg import menus
from rpg.base_items import BASE_ITEMS
from rpg.dungeon import entry_problems
from rpg.enhancement import CRYSTAL_KINDS
from rpg.game import Game, new_party
from rpg.loot import Bundle, CrystalStack
from rpg.rivals import RIVAL_PARTIES, ROLES, TrialPlan, fill_with_rivals, make_rival

PICKS = [("Tank", "Blocker", "sword"), ("Axe", "Axe Trainee", "axe"),
         ("Mage", "Mage Trainee", "staff"), ("Cleric", "Cleric Trainee", "staff")]


class FillTest(unittest.TestCase):
    def test_empty_seats_get_rivals(self):
        for humans in (1, 2, 3, 4):
            players = [new_party(n, PICKS) for n in ("Iron Wolves", "B", "C", "D")[:humans]]
            parties = fill_with_rivals(players, random.Random(humans))
            self.assertEqual([p.human for p in parties], [True] * humans + [False] * (4 - humans))
            self.assertEqual(len(Game(parties).parties), 4)          # every name is different

    def test_roles(self):
        for name, picks in RIVAL_PARTIES:
            p = make_rival(name, picks, random.Random(1))
            p.rival.prepare(random.Random(1))
            for m, (_, role) in zip(p.members, picks):
                self.assertEqual((m.strategy, m.ability_points), (ROLES[role].strategy, 0))
            self.assertEqual(entry_problems(p.members), {})
        for role in ROLES.values():
            for level in (1, 20, 35, 50, 80):
                self.assertAlmostEqual(sum(role.shares(level).values()), 1)


class PrepareTest(unittest.TestCase):
    def rich_rival(self, seed, level=40):
        rng = random.Random(seed)
        name, picks = RIVAL_PARTIES[seed % len(RIVAL_PARTIES)]
        p = make_rival(name, picks, rng)
        for m in p.members:
            m.level, m.ability_points = level, m.ability_points + 5 * (level - 1)
        p.best_floor = 60
        bag = p.inventory
        bag.gold = 300000
        for k in CRYSTAL_KINDS:
            bag.add_crystals(k, 100 if k == "enhancement_crystals" else 10)
        while bag.free_slots:
            if rng.random() < .5:
                bag.add(Bundle(rng.choice(["normal", "rare", "epic"]), 2, level=rng.randint(10, 40)))
            else:
                bag.add(rng.choice(BASE_ITEMS).create(2, "rare", 1, rng))
        return p, rng

    def test_a_full_bag_becomes_a_stronger_party(self):
        for seed in range(4):
            p, rng = self.rich_rival(seed)
            before = sum(p.rival.score(m) for m in p.members)
            p.rival.prepare(rng)
            bag = p.inventory
            self.assertGreater(sum(p.rival.score(m) for m in p.members), before + 1)
            self.assertEqual(entry_problems(p.members), {})
            self.assertLessEqual(len(bag.slots), bag.size)
            self.assertEqual(bag.bundles(), [])
            self.assertGreaterEqual(bag.gold, 0)
            self.assertTrue(any(m.class_rank() > 1 or m.class_ranks for m in p.members))
            self.assertGreater(max(i.enhancement for _, _, i in p.rival.worn()), 3)
            things = [i for i in bag.slots if not isinstance(i, CrystalStack)] \
                + [i for _, _, i in p.rival.worn()]
            self.assertEqual(len(set(map(id, things))), len(things))  # nothing is copied

    def test_it_never_looks_at_the_games_dice(self):
        """Weighing options must not use up the game's rolls."""
        p, rng = self.rich_rival(1)
        p.rival.spend(p.members[0])
        state = rng.getstate()
        for m, slot, item in p.rival.worn():
            p.rival.best_step(m, slot, item)
        self.assertEqual(rng.getstate(), state)

    def test_same_seed_same_rival(self):
        def play():
            g = Game([make_rival(*RIVAL_PARTIES[0], rng=random.Random(3))], seed=4)
            for _ in range(4):
                g.party.rival.prepare(g.rng)
                g.take_turn()
            p = g.party
            return p.best_floor, p.inventory.gold, [m.exp for m in p.members]
        self.assertEqual(play(), play())


class TrialPlanTest(unittest.TestCase):
    def test_gambles_only_when_a_safe_clear_loses_anyway(self):
        me, other = [make_rival(*p, rng=random.Random(1)) for p in RIVAL_PARTIES[:2]]
        plan = me.trial_preference
        for mine, theirs, gamble in ((0, 9, False), (9, 9, False), (9, 10, False),
                                     (8, 10, True), (10, 10, False), (10, 12, True)):
            me.tokens, other.tokens = mine, theirs
            plan.look(me, [me, other])
            self.assertEqual(plan.pushing, gamble)
        self.assertEqual(TrialPlan()(["Swarm"], None), None)

    def test_a_gamble_takes_the_rarest(self):
        class Run(object):
            battles = [type("B", (), {"floor": 3})]
            dungeon = type("D", (), {"difficulty": 1})
            trials = type("T", (), {"next_grade": staticmethod(lambda name: 1)})
        plan = TrialPlan()
        plan.pushing = True
        self.assertEqual(plan(["Scouts", "Swarm", "Warded"], Run), "Swarm")


class MenuTest(unittest.TestCase):
    def test_a_rivals_turn_is_one_short_report(self):
        g = Game([make_rival(*RIVAL_PARTIES[0], rng=random.Random(3))], seed=4)
        out = io.StringIO()
        with redirect_stdout(out):
            menus.rival_turn(g)
        self.assertIn("wiped on floor", out.getvalue())
        self.assertEqual(g.round, 2)


if __name__ == "__main__":
    unittest.main()
