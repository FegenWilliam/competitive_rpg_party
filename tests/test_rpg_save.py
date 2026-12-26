import io
import json
import os
import random
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout

from rpg import enhancement as craft
from rpg import menus, save, ui
from rpg.base_items import BASE_ITEMS
from rpg.dungeon import Dungeon
from rpg.enemies import EnemyTemplate
from rpg.enhancement import CRYSTAL_KINDS
from rpg.equipment import item_from_dict
from rpg.game import Game, new_party
from rpg.loot import Bundle, LootFilter, roll_chests
from rpg.rivals import RIVAL_PARTIES, fill_with_rivals, make_rival, rich
from rpg.trials import TrialPreference

PICKS = [("Tank", "Blocker", "sword"), ("Axe", "Axe Trainee", "axe"),
         ("Mage", "Mage Trainee", "staff"), ("Cleric", "Cleric Trainee", "staff")]
RUN_ONLY = {"no_revive", "bloodthirst_stacks", "immortality_ready"}     # set when a run starts


def everything(o):
    """All an object holds, types included, to compare two of them."""
    if o is None or isinstance(o, (int, float, str)):
        return o
    if isinstance(o, dict):
        return "dict", [(k, everything(v)) for k, v in o.items()]
    if isinstance(o, (list, tuple)):
        return type(o).__name__, [everything(v) for v in o]
    if isinstance(o, set):
        return "set", sorted(o)
    return type(o).__name__, [(k, everything(v)) for k, v in sorted(vars(o).items())
                              if k not in RUN_ONLY]


def through_json(d):
    return json.loads(json.dumps(d))


def cave(floors=2):
    rat = EnemyTemplate("Rat", "physical", attack=1, hp=1)
    return Dungeon("Cave", 1, [rat], [rat], floors=floors)


class SaveCase(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.path = os.path.join(self.folder, "race.json")
        self.old = ui._read, ui.USE_COLOR, save.FOLDER
        ui.USE_COLOR = False
        save.FOLDER = os.path.join(self.folder, "saves")

    def tearDown(self):
        ui._read, ui.USE_COLOR, save.FOLDER = self.old
        shutil.rmtree(self.folder)

    def typed(self, answers, call, *args):
        left = list(answers)

        def read(prompt):
            print(prompt)
            return str(left.pop(0))
        ui._read = read
        out = io.StringIO()
        with redirect_stdout(out):
            result = call(*args)
        self.assertEqual(left, [])
        return result, out.getvalue()

    def player(self, name="Wolves"):
        """Everything a player can change is changed."""
        rng = random.Random(3)
        p = new_party(name, PICKS, rng=rng)
        bag = p.inventory
        bag.gold, bag.size = 1234, 61
        bag.add(Bundle("rare", 2, "armor", 1, 20))
        for b in rng.sample(BASE_ITEMS, 20):
            bag.add(b.create(3, "epic", 1, rng))
        for k in CRYSTAL_KINDS:
            bag.add_crystals(k, 7)
        p.loot_filter = LootFilter(["normal"], True, True, {"hp_potions": 5},
                                   ["polishing_crystals"], "white")
        p.trial_preference = TrialPreference(["Swarm"], ["Warded"], {"damage": 50}, ["gold", "exp"],
                                             "harder")
        p.bag_sort = "level up/type"
        p.formation = {"Tank": 0, "Axe": 2, "Mage": 4, "Cleric": 6}
        p.tokens, p.runs, p.clears, p.best_floor, p.best_floor_run = 3, 40, 2, 100, 38
        p.chests = roll_chests(100, 1, 0, rng)
        m = p.members[0]
        m.allocate("STR", 60)
        m.allocate("VIT", 40)
        m.level, m.exp, m.strategy = 30, 55, "guardian"
        m.arts_levels, m.arts_exp = {"sword": 9}, {"sword": 12}
        m.skill_uses, m.seen_skills = {"Slam": 14}, {"Slam", "Heal"}
        m.class_ranks, m.class_choices = {"Blocker": 5}, {"Defender": "x"}
        m.conduit_settings = dict((k, 7) for k in m.conduit_settings)
        m.potion_at, m.conduit_booster = {"hp_potions": 1, "mp_potions": 2}, (3, 9)
        m.blood_sacrifice, m.save_launcher_mp = 10, False
        return p


class ExactTest(SaveCase):
    """What's loaded is what was saved, field by field."""

    def test_a_race_saved_before_stuck_runs_were_counted(self):
        p = new_party("A", PICKS, rng=random.Random(1))
        for best, stuck in ((1, 7), (2, 0)):
            p.runs, p.best_floor = 7, best
            d = through_json(save.party_to_dict(p))
            del d["stuck_runs"], d["helped"], d["bag_sort"]
            self.assertEqual(save.party_from_dict(d).stuck_runs, stuck)
        p.helped = True                       # and it stays used up
        self.assertTrue(save.party_from_dict(through_json(save.party_to_dict(p))).helped)

    def test_every_base_item(self):
        rng = random.Random(1)
        for base in BASE_ITEMS:
            for rarity in ("normal", "legendary"):
                item = base.create(5, rarity, 1, rng)
                for _ in range(12):
                    kind = rng.choice([craft.BUFF, craft.MOD]) if craft.buff_stats(item) else craft.MOD
                    try:
                        craft.enhance(item, kind, rich(), rng)
                    except ValueError:
                        pass
                back = item_from_dict(through_json(save.item_to_dict(item)))
                self.assertEqual(everything(back), everything(item), base.name)

    def test_a_players_party(self):
        p = self.player()
        q = save.party_from_dict(through_json(save.party_to_dict(p)))
        self.assertEqual(everything(q), everything(p))

    def test_a_rival_remembers(self):
        r = make_rival(*RIVAL_PARTIES[0], rng=random.Random(1))
        ring = r.members[1].equipment["weapon"]
        r.rival.income, r.rival.wanted = 12.5, {id(ring): 9}
        q = save.party_from_dict(through_json(save.party_to_dict(r)))
        self.assertEqual((q.rival.income, q.rival.role_names, q.human),
                         (12.5, r.rival.role_names, False))
        self.assertEqual(q.rival.wanted, {id(q.members[1].equipment["weapon"]): 9})
        self.assertIs(q.rival.bag, q.inventory)
        for a, b in ((q.members, r.members), (q.inventory, r.inventory),
                     (q.loot_filter, r.loot_filter), (q.trial_preference, r.trial_preference)):
            self.assertEqual(everything(a), everything(b))
        self.assertEqual(set(vars(r.rival)), {"party", "role_names", "roles", "bag", "income",
                                              "wanted", "hit"})   # new? save it, or say why not

    def test_the_race(self):
        g = Game([self.player("A"), self.player("B")], seed=5)
        g.round, g.turn, g.winner = 9, 1, g.parties[1]
        h = save.game_from_dict(through_json(save.game_to_dict(g)))
        self.assertEqual((h.round, h.turn, h.winner.name), (9, 1, "B"))
        self.assertEqual(h.rng.getstate(), g.rng.getstate())
        self.assertEqual(set(vars(g)), {"parties", "dungeons", "rng", "round", "turn", "run",
                                        "winner"})

    def test_same_future(self):
        """A loaded race goes on exactly like the one that wasn't stopped."""
        g = Game(fill_with_rivals([], random.Random(1)), seed=2)

        def turns(game, n):
            for _ in range(n):
                game.party.rival.prepare(game.rng, game.parties)
                game.take_turn()
        turns(g, 10)
        save.save_game(g, self.path)
        h = save.load_game(self.path)
        turns(g, 6)
        turns(h, 6)
        self.assertEqual(save.game_to_dict(g), save.game_to_dict(h))


class FileTest(SaveCase):
    def test_not_in_the_middle_of_a_run(self):
        g = Game([self.player()], [cave()])
        g.party.chests, g.party.formation = [], None
        for m in g.party.members[1:]:
            m.allocate("INT" if m.weapon_type() == "staff" else "STR", 60)
        g.start_run()
        with self.assertRaises(RuntimeError):
            save.save_game(g, self.path)

    def test_a_failed_save_keeps_the_old_one(self):
        g = Game([self.player()])
        save.save_game(g, self.path)
        before = open(self.path).read()
        real, save.os.replace = save.os.replace, self.full
        try:
            with self.assertRaises(OSError):
                save.save_game(g, self.path)
            _, text = self.typed([], menus.autosave, g, self.path)      # the game goes on
        finally:
            save.os.replace = real
        self.assertIn("Couldn't save", text)
        self.assertEqual(open(self.path).read(), before)

    @staticmethod
    def full(a, b):
        raise OSError(28, "No space left on device")

    def test_damaged_files_are_refused_in_words(self):
        save.save_game(Game([self.player()]), self.path)
        whole = open(self.path).read()
        for text in ("", "{}", "[]", whole[:5000], whole.replace('"version":1', '"version":99'),
                     whole.replace("Blocker", "Nobody")):
            with open(self.path, "w") as f:
                f.write(text)
            with self.assertRaises(save.SaveError):
                save.load_game(self.path)
        with self.assertRaises(save.SaveError):
            save.load_game(self.path + "x")

    def test_file_names(self):
        g = Game([self.player("../Wolves: <1st>")])
        path = save.new_path(g)
        self.assertEqual((os.path.dirname(path), save.race_name(path)), (save.FOLDER, "Wolves 1st"))
        self.assertEqual(save.saved_races(), [])
        save.save_game(g, path)
        self.assertEqual(save.race_name(save.new_path(g)), "Wolves 1st 2")
        self.assertEqual(save.saved_races(), [path])


class MenuTest(SaveCase):
    def test_quit_and_continue(self):
        g = Game([self.player()], seed=1)
        path = save.new_path(g)
        _, text = self.typed([0, "y"], menus.play, g, path)
        self.assertIn("The race is saved.", text)
        _, text = self.typed([2, 0, "y", 0], menus.main)             # continue, quit, quit
        self.assertIn("Continue: Wolves", text)
        self.assertIn("Round 1: Wolves, your turn", text)
        self.typed([3, 1, "n", 3, 1, "y", 0], menus.main)            # delete it, on second thought
        self.assertEqual(save.saved_races(), [])

    def test_a_bad_file_goes_back_to_the_start(self):
        os.makedirs(save.FOLDER)
        with open(os.path.join(save.FOLDER, "Old.json"), "w") as f:
            f.write("nope")
        _, text = self.typed([2, 0], menus.main)
        self.assertIn("Can't continue Old. The file is damaged", text)

    def test_a_won_race_is_removed(self):
        g = Game([self.player()], [cave()], seed=1)
        g.winner = g.party
        save.save_game(g, self.path)
        self.typed([""], menus.play, g, self.path)
        self.assertFalse(os.path.exists(self.path))


if __name__ == "__main__":
    unittest.main()
