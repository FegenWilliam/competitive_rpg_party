import io
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

from rpg import claude_player as cp
from rpg import menus, playlog, save, ui
from rpg.base_items import BASE_ITEMS
from rpg.dungeon import Dungeon
from rpg.enemies import EnemyTemplate
from rpg.game import Game, new_party
from rpg.loot import Bundle, Chest

PICKS = [("Tank", "Blocker", "sword"), ("Axe", "Axe Trainee", "axe"),
         ("Mage", "Mage Trainee", "staff"), ("Cleric", "Cleric Trainee", "staff")]


class FolderCase(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.old = cp.FOLDER, cp.wait_for_orders, ui.USE_COLOR, cp.TIME_TO_READ, save.FOLDER
        cp.FOLDER, cp.TIME_TO_READ = os.path.join(self.home, "claude_player"), 0
        save.FOLDER = os.path.join(self.home, "saves")
        os.makedirs(cp.FOLDER)

    def tearDown(self):
        cp.FOLDER, cp.wait_for_orders, ui.USE_COLOR, cp.TIME_TO_READ, save.FOLDER = self.old
        ui.listener = None
        shutil.rmtree(self.home)

    def party(self, name="Night"):
        p = new_party(name, PICKS, rng=random.Random(1))
        for m in p.members:
            m.allocate("INT" if m.weapon_type() == "staff" else "STR", 60)
            m.allocate("VIT", 40)
        p.claude = cp.Seat()
        return p

    def send(self, *messages):
        """What the player sends, message by message; the answers pile up in
        self.answers."""
        left, self.answers = [m.split("\n") for m in messages], []

        def wait():
            self.answers.append(self.said())
            if not left:
                raise KeyboardInterrupt
            return left.pop(0)
        cp.wait_for_orders = wait

    def said(self, name="game.txt"):
        with open(os.path.join(cp.FOLDER, name), encoding="utf-8") as f:
            return f.read()

    def quiet(self, call, *args):
        with redirect_stdout(io.StringIO()):
            return call(*args)


class TurnTest(FolderCase):
    def test_a_turn(self):
        g = Game([self.party()], seed=1)
        self.send("spend Tank STR 1\ntrials off", "strategy Tank guardian\ngo")
        self.assertTrue(self.quiet(menus.claude_turn, g, None))
        self.assertIn("YOUR TURN, round 1", self.answers[0])
        self.assertIn("NOT DONE: spend Tank STR 1 -> Tank has 0 points.", self.answers[1])
        self.assertIn("] WAIT", self.said())
        self.assertIn("Round 1: wiped on floor", self.said())
        self.assertRegex(self.said(), r"Whole run: Tank: [\d,]+ damage, \d+ attacks?, \d+ missed; "
                                      r"died on floor \d+, (boss|battle \d) to ")
        self.assertIn("HP% of Tank/Axe/Mage/Cleric after each floor: f1", self.said("log.txt"))
        self.assertEqual((g.party.runs, g.party.members[0].strategy), (1, "guardian"))

    def test_standing_orders_and_go_many(self):
        g = Game([self.party()], seed=1)
        self.send("standing\nopen all\nspend Axe all STR 3 VIT 2\nbad order\nend\ngo 3")
        self.quiet(menus.claude_turn, g, None)
        self.assertIn("then 2 more runs", self.said())       # send.py isn't kept waiting
        self.assertIn("Round 1:", self.said())
        for _ in range(2):
            self.quiet(menus.claude_turn, g, None)
        with self.assertRaises(KeyboardInterrupt):            # round 4 asks again
            self.quiet(cp.prep, g, g.party, lambda: None)
        p = g.party
        self.assertEqual((p.runs, p.claude.repeat, len(self.answers)), (3, 0, 2))
        self.assertIn("YOUR TURN, round 4", self.answers[1])
        self.assertEqual([self.answers[1].count("Round {}:".format(n)) for n in (1, 2, 3)],
                         [0, 1, 1])
        self.assertEqual(self.answers[1].count("NOT DONE: bad order"), 1)

    def test_the_others_see_that_go_many_is_no_skipped_turn(self):
        g = Game([self.party()], seed=1)
        self.send("go 3")
        screens = []
        for _ in range(3):
            out = io.StringIO()
            with redirect_stdout(out):
                menus.claude_turn(g, None)
            screens.append(out.getvalue())
        self.assertIn("Night plays its next 2 turns on its standing orders", screens[0])
        self.assertIn("Night plays its next turn on its standing orders", screens[1])
        self.assertNotIn("standing orders", screens[2])

    def test_help_when_stuck_is_told(self):
        ogre = EnemyTemplate("Ogre", "physical", attack=10 ** 7, hp=10 ** 7)
        g = Game([self.party()], [Dungeon("Cave", 1, [ogre], [ogre], floors=2)], seed=1)
        g.party.stuck_runs = 5
        self.send("go")
        self.quiet(menus.claude_turn, g, None)
        self.assertIn("Stuck on floor 1: you get 1 Rare Bundle, 1 Normal Bundle and 1,000 gold.",
                      self.said())

    def test_a_full_bag_stops_the_runs(self):
        g = Game([self.party()], seed=1)
        g.party.inventory.slots += [Bundle("normal", 1) for _ in range(g.party.inventory.free_slots)]
        self.send("go 5")
        self.quiet(menus.claude_turn, g, None)
        self.assertIn("the bag is full", self.said())
        self.assertEqual(g.party.claude.repeat, 0)

    def test_the_end(self):
        g = Game([self.party()], seed=1)
        g.winner = g.party
        cp.race_over(g)
        self.assertIn("THE RACE IS OVER\nNight won.", self.said())

    def test_typos_and_chests_keep_it_out_but_no_gold_doesnt(self):
        g = Game([self.party()], seed=1)
        g.party.chests = [Chest(currency="gold", amount=9)]
        self.send("waer #1 Tank\ngo", "go", "chest 1\nenhance Axe.weapon item 5\nrank Axe\ngo")
        self.quiet(menus.claude_turn, g, None)
        self.assertIn("Not gone in: check the order", self.answers[1])
        self.assertIn("Not gone in: pick a chest", self.answers[2])
        self.assertEqual((g.party.runs, len(self.answers)), (1, 3))

    def test_the_player_can_take_over(self):
        g = Game([self.party()], seed=1)
        read = ui._read
        try:
            for typed, left, runs in ((2, True, 0), (3, False, 0)):
                g.party.claude = cp.Seat()
                self.send()                             # Ctrl+C while waiting
                ui._read = lambda prompt: str(typed)
                self.assertTrue(self.quiet(menus.claude_turn, g, None))
                self.assertEqual((g.party.claude is not None, g.party.runs), (left, runs))
            g.party.claude = cp.Seat()
            ui._read = lambda prompt: "0"
            self.assertFalse(self.quiet(menus.claude_turn, g, None))
        finally:
            ui._read = read


class OrdersTest(FolderCase):
    def setUp(self):
        super(OrdersTest, self).setUp()
        self.g = Game([self.party()], seed=1)
        self.p = self.g.party
        self.o = cp.Orders(self.g, self.p)

    def do(self, line):
        return "\n".join(str(x) for x in self.o.do(line))

    def item(self, name, rarity="rare"):
        item = next(b for b in BASE_ITEMS if b.name == name).create(1, rarity, 1, random.Random(2))
        self.p.inventory.add(item)
        return item

    def test_the_bag(self):
        inv = self.p.inventory
        inv.add(Bundle("normal", 1))
        axe, helmet = self.item("Iron Axe"), self.item("Steel Helmet", "normal")
        self.assertRegex(self.do("open all"), r"^#\d+ ")
        self.assertIn("Iron Axe", self.do("bag"))
        number = "#{}".format(self.p.claude.number(axe))
        old = self.p.members[1].equipment["weapon"]
        self.assertIn("Axe:\n", self.do("gear"))
        self.assertIn(number, self.do("gear Axe weapon"))
        self.do("wear {} axe".format(number))
        self.assertIs(self.p.members[1].equipment["weapon"], axe)
        self.assertIn(old, inv.slots)
        bag = list(inv.slots)
        with self.assertRaisesRegex(cp.Refused, r"Axe can't use it: needs .*\(has "):
            self.do("wear #{} Axe".format(self.p.claude.number(helmet)))    # level 20
        self.assertEqual((inv.slots, self.p.members[1].equipment["helmet"]), (bag, None))
        self.do("keep #{}".format(self.p.claude.number(helmet)))
        self.assertIn("now ", self.do("sell all lv<5"))
        self.do("break all")
        self.assertEqual([t for t in inv.slots if hasattr(t, "mods")], [helmet])
        self.do("unkeep #{}".format(self.p.claude.number(helmet)))
        self.assertIn("Broke down 1", self.do("break all normal rare lv<30"))

    def test_crafting(self):
        inv = self.p.inventory
        inv.gold = 10 ** 6
        for k in ("enhancement", "reforging", "polishing", "removal", "upgrade", "altering",
                  "transcendence"):
            inv.add_crystals(k + "_crystals", 50)
        self.assertIn("+0 -> +2", self.do("enhance Axe.weapon item 2"))
        self.assertIn("+2 -> +5", self.do("enhance Axe.weapon mod 3"))
        for order in ("polish", "transcend", "reforge", "upgrade"):
            try:
                self.assertIn("Axe.weapon mod 1", self.do(order + " Axe.weapon 1"))
            except ValueError:                          # that mod can't take it
                pass
        with self.assertRaises(cp.Refused):
            self.do("remove Axe.weapon 9")

    def test_characters_and_settings(self):
        m = self.p.members[1]
        m.ability_points = 11
        self.do("spend Axe all STR 3 VIT 2")
        self.assertEqual((m.attributes["STR"], m.attributes["VIT"], m.ability_points), (67, 44, 0))
        self.do("set Axe hp 70")
        self.do("order Cleric Tank Axe Mage")
        self.assertEqual(self.p.formation["Tank"], 1)
        self.do("tiles 2 4 6 8")
        self.assertEqual((m.potion_at["hp_potions"], self.p.formation["Cleric"]), (70, 1))
        self.do("filter leave normal")
        self.do("filter max polishing 5")
        f = self.p.loot_filter
        self.assertEqual((f.ignore_bundle_rarities, f.crystal_limits),
                         ({"normal"}, {"polishing_crystals": 5}))
        self.assertEqual(self.do("trials off"), "Trials: off")
        self.assertIn("any but Swarm", self.do("trials allow swarm"))
        self.do("trials on")
        self.do("trials limit taken 1")
        self.assertEqual(self.p.trial_preference.limits, {"taken": 1})
        self.do("trials limit taken any")
        self.do("trials limit damage 50")
        self.do("trials want gold exp")
        t = self.p.trial_preference
        self.assertEqual((t.skip, t.limits, t.rewards), (set(), {"damage": 50}, ["gold", "exp"]))
        self.p.chests = [Chest(currency="gold", amount=9)]
        self.assertIn("CHEST 1: 9 gold", self.do("status"))
        self.do("chest 1")
        self.assertEqual((self.p.inventory.gold, self.p.chests), (9, []))
        with self.assertRaises(ValueError):
            self.do("ring_yes")

    def test_every_order_answers_and_none_crash(self):
        self.item("Iron Axe")
        self.do("bag")
        words = ["", "Axe", "Axe weapon", "#1", "Axe.weapon", "all", "x", "Axe.weapon item 1",
                 "Axe.weapon mod x", "#1 Axe", "1", "Axe hp", "swap", "limit", "Axe STR", "a b c d"]
        for name in [n[3:] for n in dir(cp.Orders) if n.startswith("do_")]:
            for w in words:
                out, _ = cp.follow(self.o.do, ["{} {}".format(name, w)])
                self.assertIsInstance("\n".join(map(str, out)), str)

    def test_numbers_and_orders_survive_saving(self):
        axe = self.item("Iron Axe")
        self.do("keep #{}".format(self.p.claude.number(axe)))
        self.p.claude.standing, self.p.claude.repeat = ["open all"], 2
        h = save.game_from_dict(json.loads(json.dumps(save.game_to_dict(self.g))))
        seat, back = h.party.claude, h.party.inventory.slots[0]
        self.assertEqual((seat.standing, seat.repeat, seat.keep, seat.number(back)),
                         (["open all"], 2, {1}, 1))
        self.assertEqual(set(vars(seat)), {"standing", "repeat", "numbers", "last", "keep", "news",
                                             "awaited"})


class MakePartyTest(FolderCase):
    def test_make_a_party(self):
        four = "\n".join("member {} / Axe Trainee / axe / STR 60 VIT 40 / aggressive".format(n)
                         for n in ("A", "B", "C", "D"))
        self.send("classes\nclass Blocker\nweapons\npoints axe\nstrategies\nstart", "party Humans\n"
                  "member Bob 2 / Axe Trainee / axe / STR 60 VIT 40 / aggressive\n"
                  "member Bob / Axe Trainee / axe / STR 60 / aggressive",
                  "party Night\n" + four + "\nmember A / Blocker / axe / VIT 100 / guardian\nstart",
                  "member A / Blocker / sword / STR 40 VIT 60 / guardian\nstart")
        p = self.quiet(cp.make_party, ["Humans"], random.Random(1))
        self.assertIn("It takes a party name and 4 members", self.answers[1])
        self.assertEqual(self.answers[2].count("NOT DONE"), 3)
        self.assertIn("weapon needs 40 STR (has 0)", self.answers[3])
        self.assertIn("B: 240 HP, 20 MP, 1 Initiative", self.answers[3])      # before "start"
        self.assertEqual((p.name, [m.name for m in p.members], p.members[0].character_class),
                         ("Night", ["A", "B", "C", "D"], "Blocker"))
        self.assertTrue(p.human)


class SendTest(FolderCase):
    def test_send_py(self):
        """The real script against real files."""
        script = os.path.join(cp.FOLDER, "send.py")
        shutil.copy(os.path.join(playlog.ROOT, "claude_player", "send.py"), script)
        cp.answer("YOUR TURN, round 1", ["Hello"])
        look = subprocess.run([sys.executable, script], stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE)
        self.assertIn(b"Hello", look.stdout)
        p = subprocess.Popen([sys.executable, script], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        p.stdin.write(b"status\n// a remark\n\ngo 2\n")
        p.stdin.close()
        self.assertEqual(self.old[1](), ["status", "go 2"])          # the real wait_for_orders
        self.assertFalse(os.path.exists(os.path.join(cp.FOLDER, "orders.txt")))
        cp.answer("WAIT", ["Bye"])
        self.assertIn(b"[2] WAIT\nBye", p.stdout.read())
        p.stdout.close()
        p.wait()
        late = subprocess.run([sys.executable, script], input=b"go", stdout=subprocess.PIPE)
        self.assertIn(b"it isn't your turn", late.stdout)
        self.assertFalse(os.path.exists(os.path.join(cp.FOLDER, "orders.txt")))


class FairTest(unittest.TestCase):
    def test_only_the_two_files_are_part_of_the_folder(self):
        """Nothing from behind the scenes: no code, notes or paths to them."""
        for name in ("GUIDE.md", "send.py"):
            with open(os.path.join(playlog.ROOT, "claude_player", name), encoding="utf-8") as f:
                text = f.read()
            for word in ("rpg/", "DESIGN_NOTES", "saves/", "logs/", "rivals.py"):
                self.assertNotIn(word, text)

    def test_the_guide_names_every_order(self):
        with open(os.path.join(playlog.ROOT, "claude_player", "GUIDE.md"), encoding="utf-8") as f:
            text = f.read()
        for name in [n[3:] for n in dir(cp.Orders) if n.startswith("do_")]:
            if name != "ring_yes":                      # "ring" tells it
                self.assertIn("`" + name, text)


if __name__ == "__main__":
    unittest.main()
