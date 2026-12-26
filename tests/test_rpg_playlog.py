import io
import json
import os
import random
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from rpg import menus, playlog, save, ui
from rpg.game import Game, new_party
from rpg.rivals import RIVAL_PARTIES, make_rival

PICKS = [("Tank", "Blocker", "sword"), ("Axe", "Axe Trainee", "axe"),
         ("Mage", "Mage Trainee", "staff"), ("Cleric", "Cleric Trainee", "staff")]


class LogCase(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.old = ui._input, ui.USE_COLOR, save.FOLDER, ui.listener
        ui.USE_COLOR = False
        save.FOLDER = os.path.join(self.home, "saves")

    def tearDown(self):
        ui._input, ui.USE_COLOR, save.FOLDER, ui.listener = self.old
        shutil.rmtree(self.home)

    def typed(self, answers, call, *args):
        left = list(answers)
        ui._input = lambda prompt: str(left.pop(0))
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            try:
                call(*args)
            finally:
                self.said = out.getvalue()
        self.assertEqual(left, [])

    def game(self):
        p = new_party("Wolves", PICKS, rng=random.Random(1))
        for m in p.members:
            m.allocate("INT" if m.weapon_type() == "staff" else "STR", 60)
            m.allocate("VIT", 40)
        return Game([p, make_rival(*RIVAL_PARTIES[0], rng=random.Random(2))], seed=3)

    def events(self, name="Test"):
        with open(playlog.log_path(name), encoding="utf-8") as f:
            return [json.loads(line) for line in f]


class PlayLogTest(LogCase):
    TURN = [3, 1, "all", "", 0,                # open the Bundles
            7, 1, 4, 1, 0, 1, "y", ""]         # the cleric first, then in

    def play(self, answers):
        g = self.game()
        self.typed(answers, menus.logged, lambda: menus.play(g), playlog.PlayLog("Test"))
        return self.events()

    def test_any_turn_can_be_played_again_from_the_log(self):
        events = self.play([1, "y", ""] + self.TURN + ["!so far so good", 0, "y"])
        turns = [i for i, e in enumerate(events) if e["e"] == "turn"]
        self.assertEqual(len(turns), 3)
        first, second = turns[1:]
        keys = [e["a"] for e in events[first:second] if e["e"] == "key"]
        self.assertEqual(keys, [str(a) for a in self.TURN])
        again = save.game_from_dict(playlog.unpack(events[first]["race"]))
        self.typed(keys + ["0", "y"], menus.play, again)
        self.assertEqual(json.loads(json.dumps(save.game_to_dict(again))),
                         playlog.unpack(events[second]["race"]))

    def test_what_a_run_tells(self):
        events = self.play([1, "y", "", 0, "y"])
        mine, rivals = [e for e in events if e["e"] == "run"]
        self.assertEqual((mine["party"], mine["human"], rivals["human"]), ("Wolves", True, False))
        self.assertEqual([m["name"] for m in mine["went_in"]], ["Tank", "Axe", "Mage", "Cleric"])
        self.assertGreater(mine["damage"]["Axe"]["Basic Attack"][1], 0)
        self.assertEqual(len(mine["floors"]), mine["floor"])
        self.assertFalse(mine["cleared"])
        self.assertTrue(mine["deaths"])
        self.assertEqual([e["e"] for e in events[-1:]], ["quit"])
        self.assertEqual([e for e in events if e["e"] == "log_error"], [])

    def test_comments_are_not_answers(self):
        events = self.play(["!hello there", 0, "y"])
        self.assertEqual([e["text"] for e in events if e["e"] == "comment"], ["hello there"])
        self.assertIn("Noted", self.said)

    def test_a_crash_is_logged(self):
        def broken():
            raise KeyError("boom")
        with self.assertRaises(SystemExit):
            self.typed([], menus.logged, broken, playlog.PlayLog("Test"))
        self.assertIn("The game broke", self.said)
        crash = self.events()[-1]
        self.assertIn("KeyError: 'boom'", crash["error"])
        self.assertNotIn(playlog.ROOT, crash["error"])
        with self.assertRaises(SystemExit):                   # before the race has a name
            self.typed([], menus.logged, broken, playlog.PlayLog())
        self.assertEqual(len(os.listdir(playlog.folder())), 2)

    def test_a_broken_log_never_stops_the_game(self):
        real, playlog.run_facts = playlog.run_facts, None
        try:
            events = self.play([1, "y", "", 0, "y"])
        finally:
            playlog.run_facts = real
        self.assertEqual([e["where"] for e in events if e["e"] == "log_error"], ["after_run"] * 2)

        def full(self):
            raise OSError("disk full")
        real, playlog.PlayLog.flush = playlog.PlayLog.flush, full
        try:
            g = self.game()
            self.typed([1, "y", "", 0, "y"], menus.logged, lambda: menus.play(g),
                       playlog.PlayLog())
        finally:
            playlog.PlayLog.flush = real

    def test_the_log_doesnt_change_the_game(self):
        with_log, without = self.game(), self.game()
        answers = [1, "y", "", 0, "y"]
        self.typed(answers, menus.logged, lambda: menus.play(with_log), playlog.PlayLog("Test"))
        self.typed(answers, menus.play, without)
        self.assertEqual(save.game_to_dict(with_log), save.game_to_dict(without))

    def test_a_new_race_gets_a_new_log(self):
        g = self.game()
        self.assertEqual(save.race_name(save.new_path(g)), "Wolves")
        playlog.PlayLog("Wolves")
        self.assertEqual(save.race_name(save.new_path(g)), "Wolves 2")


if __name__ == "__main__":
    unittest.main()
