import io
import random
import unittest
from contextlib import redirect_stdout

from rpg import menus, ui
from rpg.base_items import BASE_ITEMS
from rpg.dungeon import Dungeon
from rpg.enemies import EnemyTemplate
from rpg.enhancement import CRYSTAL_KINDS
from rpg.equipment import item_from_dict
from rpg.game import Game, dungeon_list, new_party
from rpg.loot import Bundle

PICKS = [("Tank", "Blocker", "sword"), ("Axe", "Axe Trainee", "axe"),
         ("Mage", "Mage Trainee", "staff"), ("Cleric", "Cleric Trainee", "staff")]


def cave(floors=2, attack=1):
    rat = EnemyTemplate("Rat", "physical", attack=attack, hp=1)
    return Dungeon("Cave", 1, [rat], [rat], floors=floors)


class MenuCase(unittest.TestCase):
    def setUp(self):
        self.read, self.color = ui._read, ui.USE_COLOR
        ui.USE_COLOR = False

    def tearDown(self):
        ui._read, ui.USE_COLOR = self.read, self.color

    def typed(self, answers, call, *args):
        """Run call(*args) with these answers typed in. Returns (result, text)."""
        left = list(answers)
        ui._read = lambda prompt: str(left.pop(0))
        out = io.StringIO()
        with redirect_stdout(out):
            result = call(*args)
        self.assertEqual(left, [])
        return result, out.getvalue()

    def party(self, spend=True):
        p = new_party("A", PICKS, rng=random.Random(1))
        for m in p.members:
            if spend:
                m.allocate("INT" if m.weapon_type() == "staff" else "STR", 60)
                m.allocate("VIT", 40)
        return p


class MakePartyTest(MenuCase):
    def test_new_game(self):
        answers = [1, "Wolves"]
        for who in ("Ann", "Bob", "Cat", "Dan"):
            answers += [who, 1, "n", 2, "y", 1]                 # class 1 refused, then Axe Trainee
        answers += ["y"]
        for _ in range(4):
            answers += ["str 10 vit 90"]                          # can't use the axe: starts over
            answers += ["STR 90", "", "n"]                        # changed their mind
            answers += ["STR", "STR 200", "str 60, vit 40", "y", 1]     # two refused; Aggressive
        game, text = self.typed(answers, menus.new_game)
        p = game.parties[0]
        self.assertEqual([q.human for q in game.parties], [True, False, False, False])
        self.assertEqual([[b.name for b in q.inventory.slots] for q in game.parties],
                         [["Normal Starting Bundle"] * 2] * 4)
        self.assertEqual((p.name, [m.name for m in p.members]), ("Wolves", ["Ann", "Bob", "Cat", "Dan"]))
        for m in p.members:
            self.assertEqual((m.character_class, m.weapon_type(), m.strategy), ("Axe Trainee", "axe", "aggressive"))
            self.assertEqual((m.attributes["STR"], m.attributes["VIT"], m.ability_points), (60, 40, 0))

    def test_names(self):
        name, text = self.typed(["Ann", "Rat 1", "Bob"], menus.ask_name, "Name", "X", ["Ann"])
        self.assertEqual(name, "Bob")
        self.assertIn("taken", text)


class PrepTest(MenuCase):
    def test_a_whole_turn(self):
        g = Game([self.party()], [cave()], seed=1)
        dungeon, _ = self.typed([1, "y"], menus.prep, g, g.party)
        run, text = self.typed([], menus.watch, g, dungeon)
        self.assertTrue(run.cleared)
        self.assertIn("Floor   1: beat Rat", text)
        self.assertIn("CLEARED! +1 token.", text)
        self.assertEqual(g.party.runs, 1)

    def test_unusable_gear_keeps_you_out(self):
        g = Game([self.party(spend=False)], [cave()], seed=1)
        result, text = self.typed([1, 0, "y"], menus.prep, g, g.party)   # refused, then quit
        self.assertIsNone(result)
        self.assertIn("Fix the gear below first.", text)

    def test_a_wipe_is_reported(self):
        g = Game([self.party()], [cave(attack=10 ** 7)], seed=1)
        run, text = self.typed([], menus.watch, g, g.dungeons[0])
        self.assertRegex(text, "Wiped on floor 1, in battle [1-4]")

    def test_equipping_swaps_with_the_bag(self):
        p = self.party()
        axe = next(b for b in BASE_ITEMS if b.name == "Iron Axe").create(1, "rare", 1, random.Random(2))
        other = Bundle("normal", 1)
        p.inventory.slots = [axe, other]
        m, old = p.members[1], p.members[1].equipment["weapon"]
        self.typed(["n"], menus.equip_from_bag, p, m, axe, "weapon")
        self.assertIs(m.equipment["weapon"], old)
        self.typed(["y"], menus.equip_from_bag, p, m, axe, "weapon")
        self.assertIs(m.equipment["weapon"], axe)
        self.assertEqual(p.inventory.slots, [old, other])

    def test_open_bundles(self):
        g = Game([self.party()], [cave()], seed=1)
        g.party.inventory.slots = [Bundle("normal", 1), Bundle("epic", 1)]
        self.typed([1, "all", "", 0], menus.bag_menu, g, g.party)
        self.assertEqual([t.rarity for t in menus.bag_items(g.party.inventory)], ["normal", "epic"])

    def test_sorting_the_bag(self):
        g = Game([self.party()], [cave()], seed=1)
        bag, rng = g.party.inventory, random.Random(1)
        make = lambda name, rarity: next(b for b in BASE_ITEMS if b.name == name).create(
            1, rarity, 1, rng)
        bag.add_crystals("polishing_crystals", 1)
        bag.add(Bundle("epic", 1))
        for name, rarity, level in (("Leather Pants", "rare", 1), ("Iron Dagger", "epic", 3),
                                    ("Iron Axe", "normal", 9), ("Hat", "normal", 1),
                                    ("Iron Sword", "normal", 5), ("Iron Bucket", "rare", 2)):
            bag.add(make(name, rarity))
            bag.slots[-1].level_requirement = level
        dropped = list(bag.slots)

        def sort(option, then=0):
            self.typed([8, option, then, 0], menus.bag_menu, g, g.party)
            self.assertEqual(len(bag.slots), len(dropped))
            self.assertIsInstance(bag.slots[-2], Bundle)            # then the crystals
            return [t.name for t in menus.bag_items(bag)]
        self.assertEqual(sort(1), ["Iron Dagger", "Iron Bucket", "Leather Pants", "Iron Sword",
                                   "Iron Axe", "Hat"])
        self.assertEqual(sort(2), ["Iron Sword", "Iron Axe", "Hat", "Iron Bucket", "Leather Pants",
                                   "Iron Dagger"])
        self.assertEqual(sort(3), ["Iron Axe", "Iron Sword", "Iron Dagger", "Iron Bucket",
                                   "Hat", "Leather Pants"])
        self.assertEqual(sort(4), ["Hat", "Leather Pants", "Iron Bucket", "Iron Dagger",
                                   "Iron Sword", "Iron Axe"])
        self.assertEqual(sort(5), ["Iron Sword", "Iron Axe", "Iron Dagger", "Iron Bucket", "Hat",
                                   "Leather Pants"])
        self.assertEqual(sort(6), ["Leather Pants", "Iron Bucket", "Hat", "Iron Dagger", "Iron Axe",
                                   "Iron Sword"])
        for t in menus.bag_items(bag):                              # two sorts: equal levels
            t.level_requirement = 1 if t.name in ("Iron Sword", "Hat", "Iron Dagger") else 8
        self.assertEqual(sort(4, 3), ["Iron Sword", "Iron Dagger", "Hat", "Iron Axe", "Iron Bucket",
                                      "Leather Pants"])             # lowest, main weapons first
        self.assertEqual(sort(4, 4), ["Hat", "Iron Dagger", "Iron Sword", "Leather Pants",
                                      "Iron Bucket", "Iron Axe"])
        self.assertEqual(sort(4, 1)[:3], ["Iron Dagger", "Iron Sword", "Hat"])       # best rarity
        self.assertEqual(g.party.bag_sort, "level up/rarity")
        self.typed([8, 7, 0], menus.bag_menu, g, g.party)           # off: no second question
        self.assertIsNone(g.party.bag_sort)
        for b in BASE_ITEMS:                                        # every type has its place
            self.assertIn(menus.item_type(b.create(1, "normal", 1, rng)), menus.TYPE_ORDER)

    def test_locked_items_stay(self):
        g = Game([self.party()], [cave()], seed=1)
        bag, rng = g.party.inventory, random.Random(1)
        keep, sold, broken = [next(b for b in BASE_ITEMS if b.name == n).create(1, "normal", 1, rng)
                              for n in ("Iron Sword", "Hat", "Hat")]
        bag.slots = [keep, sold]
        _, text = self.typed([7, "1", 4, "all", "y", 0], menus.bag_menu, g, g.party)
        self.assertIn("1 locked, not shown", text)
        self.assertEqual((bag.slots, keep.locked), ([keep], True))
        bag.slots.append(broken)
        self.typed([3, "all", "y", 0], menus.bag_menu, g, g.party)
        self.assertEqual(menus.bag_items(bag), [keep])
        for refused in (bag.sell, bag.break_down):
            self.assertRaises(ValueError, refused, keep)
        self.assertTrue(item_from_dict(keep.to_dict()).locked)          # saved
        self.typed([2, 1, 5, 0], menus.bag_menu, g, g.party)            # its own screen
        self.assertFalse(keep.locked)
        bag.sell(keep)

    def test_filter(self):
        p = self.party()
        self.typed([1, 5, 8, 2, 30, 7, 0], menus.filter_menu, p)
        f = p.loot_filter
        self.assertEqual((f.ignore_bundle_rarities, f.swap_lower_rarity, f.crystal_limits,
                          f.crystal_list_mode), ({"normal"}, True, {"enhancement_crystals": 30}, "white"))

    def test_limit_how_many_trials(self):
        p = self.party()
        _, text = self.typed([3, 1, 1, 0], menus.trials_menu, p, dungeon_list()[0])
        self.assertEqual(p.trial_preference.limits, {"taken": 1})
        self.assertIn("Limits: Trials taken in a run: 1", text)

    def test_no_trials(self):
        g = Game([self.party()], [cave()], seed=1)
        self.typed([6, 0], menus.trials_menu, g.party, g.dungeons[0])
        self.assertIsNone(g.party.trial_preference.choose(["Swarm", "Warded"], None))

    def test_turn_order_keeps_tiles(self):
        p = self.party()
        self.typed([1, 4, 1, 0], menus.order_menu, p)
        self.assertEqual([m.name for m in p.members], ["Cleric", "Tank", "Axe", "Mage"])
        self.assertEqual(p.formation, {"Tank": 1, "Axe": 3, "Mage": 5, "Cleric": 7})


class RaceTest(MenuCase):
    def test_two_players_to_the_win(self):
        a, b = self.party(), self.party()
        b.name = "B"
        a.tokens = 9
        g = Game([a, b], [cave(100), cave(attack=10 ** 7)], seed=1)
        a.inventory.size = 500
        answers = [1, 1, "y", "n", 0, "",                   # A clears it, leaves the chest for later
                   1, 2, "y", "", ""]                  # B wipes; the round is over
        winner, text = self.typed(answers, menus.play, g)
        self.assertIs(winner, a)
        self.assertIn("A wins the race with 10 tokens!", text)
        self.assertEqual(len(a.chests), 3)

    def test_chest_before_the_next_run(self):
        g = Game([self.party()], [cave(100)], seed=1)
        p = g.party
        p.inventory.size = 500
        self.typed([1, "y", "n", 0, "", 10, 2, 0, "y"], menus.play, g)       # later, then picked, quit
        self.assertEqual((p.chests, p.tokens, p.clears), ([], 1, 1))

    def test_full_bag_keeps_the_chest(self):
        g = Game([self.party()], [cave(100)], seed=1)
        self.typed(["y"] + [""] * 7, menus.watch, g, g.dungeons[0])     # every floor: 7 pages
        g.party.inventory.size = 0
        _, text = self.typed([1], menus.chest_menu, g.party)
        self.assertIn("full", text)
        self.assertEqual(len(g.party.chests), 3)


class CharacterMenuTest(MenuCase):
    def test_rank_up_and_perk_pick(self):
        p = self.party()
        m = p.members[0]
        self.typed([1, 0], menus.class_menu, p, m)                      # no gold: refused
        self.assertEqual(m.class_rank(), 1)
        p.inventory.gold, m.attributes["VIT"] = 10 ** 6, 400
        self.typed([1, 1, 1, 1, 0], menus.class_menu, p, m)
        self.assertEqual((m.class_rank(), p.inventory.gold), (5, 975000))
        m.character_class, m.class_ranks["Defender"] = "Defender", 5
        self.typed([1, 1, 0], menus.class_menu, p, m)
        first = m.class_choice()
        self.assertTrue(first)
        self.typed([1, 2, 0], menus.class_menu, p, m)                   # no crystal: refused
        self.assertEqual(m.class_choice(), first)
        p.inventory.add_crystals("reforging_crystals", 1)
        self.typed([1, 2, 0], menus.class_menu, p, m)
        self.assertNotEqual(m.class_choice(), first)

    def test_rare_item_settings(self):
        m = self.party().members[0]
        m.implicit_total = lambda key: key in ("blood_sacrifice", "conduit_booster")
        m.seen_skills.add(menus.LAUNCHER)
        self.typed([1, 70, 3, 10, 20, 4, 25, 5, 0], menus.settings_menu, m)
        self.assertEqual((m.potion_at["hp_potions"], m.conduit_booster, m.blood_sacrifice,
                          m.save_launcher_mp), (70, (10, 20), 25, False))


class PickManyTest(MenuCase):
    def test_ranges(self):
        self.assertEqual(self.typed(["9", "x", "1, 3-4"], ui.pick_many, "?", list("abcde"))[0], [0, 2, 3])
        self.assertEqual(self.typed(["all"], ui.pick_many, "?", list("abc"))[0], [0, 1, 2])
        self.assertEqual(self.typed([""], ui.pick_many, "?", list("abc"))[0], [])


class ScreenTest(MenuCase):
    """No scrolling: every screen of a full bag fits, and replaces the last."""
    FITS = 40

    def test_long_lists_come_in_pages(self):
        rows = ["row {} {}".format(i, "x" * 60) for i in range(1, 41)]
        pick, text = self.typed(["n", "n", "n", "p", 33], ui.menu, None, rows)
        self.assertEqual(pick, 32)
        self.assertLessEqual(max(len(s.split("Back")[0].splitlines()) for s in text.split("0. ")),
                             ui.PAGE + 1)

    def test_columns_keep_the_order(self):
        self.assertEqual([line.split() for line in ui.columns(["a" * 30, "b", "c", "d"])],
                         [["a" * 30, "c"], ["b", "d"]])

    def test_a_note_shows_once_on_the_next_screen(self):
        real, ui.can_clear = ui.can_clear, lambda: True             # like PyCharm's window
        try:
            _, text = self.typed([], lambda: (ui.note("Hi"), ui.clear(), ui.clear()))
        finally:
            ui.can_clear = real
        self.assertEqual(text.split(), ["Hi", "Hi"])

    def test_every_screen_fits(self):
        g = Game([self.party()], [cave()], seed=1)
        rng, p = random.Random(1), g.party
        for k in CRYSTAL_KINDS:
            p.inventory.add_crystals(k, 40)
        while p.inventory.free_slots > 20:
            p.inventory.add(rng.choice(BASE_ITEMS).create(3, "legendary", 1, rng))
        while p.inventory.free_slots:
            p.inventory.add(Bundle("rare", 2, level=20))
        screens, out = [], io.StringIO()

        def cut():
            screens.append(out.getvalue())
            out.truncate(0)
            out.seek(0)
        real, menus.clear = menus.clear, cut
        answers = [2, 1, 0, 2, 2, 1, 0, 0, 0,       # sheet, gear, a slot
                   0, 3, 2, 1, "n", 0, 4, 5, 1, 0, 0, 0,
                   5, 0, 6, 1, "", 0, 7, 0, 9, "", 0, "y"]
        ui._read = lambda prompt: str(answers.pop(0)) if answers else "0"
        try:
            with redirect_stdout(out):
                for _ in range(3):
                    if menus.prep(g, p) is None:
                        break
        finally:
            menus.clear = real
        self.assertGreater(len(screens), 12)
        for text in screens:
            self.assertLessEqual(len(text.splitlines()), self.FITS, text)


class MonkeyTest(MenuCase):
    def test_random_presses_never_crash(self):
        """Anything can be pressed on every screen, with a full and rich bag."""
        class Enough(Exception):
            pass
        special = [b for b in BASE_ITEMS if any(
            key in (b.implicit or {}) for key in ("conduit", "conduit_booster", "blood_sacrifice"))]
        self.assertTrue(special)
        for seed in range(8):
            rng = random.Random(seed)
            left = [1200]

            def press(prompt):
                left[0] -= 1
                if left[0] < 0:
                    raise Enough()
                if "points left" in prompt:
                    return rng.choice(["STR 40 VIT 9", "", "agi 1", "x"])
                if "n = next" in prompt and rng.random() < .3:
                    return rng.choice("np")
                if "Enter = none" in prompt:
                    return rng.choice(["1", "1-2", "", "all"])
                if "y/N" in prompt or "Y/n" in prompt:
                    return "n" if "Quit?" in prompt else rng.choice("yyn")
                return str(rng.randint(0, 14))
            g = Game([self.party()], [cave(attack=30), cave(100)] if seed % 2 else [cave(3, 10 ** 4)],
                     seed=seed)
            p, inv = g.party, g.party.inventory
            inv.gold, inv.size, p.tokens = 10 ** 6, rng.choice([100, 200]), 8
            for k in CRYSTAL_KINDS:
                inv.add_crystals(k, 60)
            for m in p.members:
                m.level, m.ability_points, m.exp = 70, 700, 10 ** 5
                m.character_class = rng.choice(["Defender", "Novice Duelist", "Thief", "Axe Trainee"])
                m.class_ranks[m.character_class] = rng.choice([1, 5])
                item = rng.choice(special).create(5, "normal", 1, rng)
                try:
                    m.equip(item)
                except ValueError:
                    pass
            for b in rng.sample(BASE_ITEMS, 40):
                inv.add(b.create(rng.randint(1, 5), rng.choice(["normal", "epic", "legendary"]), 1, rng))
            for _ in range(20):
                inv.add(Bundle("rare", 2, level=20))
            ui._read = press
            with redirect_stdout(io.StringIO()):
                try:
                    menus.play(g)
                except Enough:
                    pass


if __name__ == "__main__":
    unittest.main()
