"""Core tests. Run: python -m unittest discover tests"""

import json
import os
import random
import shutil
import tempfile
import unittest

from game import ai, save
from game.combat import Combatant, run_battle
from game.dungeon import create_dungeons, crawl
from game.game import GameState, new_game, play
from game.hero import Hero, DEFAULT_COMP, create_hero
from game.items import Item, generate_item, RARITY_ORDER
from game.party import AI, create_party
from game.stats import Modifier, compute_stats, FLAT, PCT


class StatsTest(unittest.TestCase):
    def test_flat_and_pct_mods(self):
        base = {"str": 10, "dex": 0, "int": 0, "vit": 0}
        _, plain = compute_stats(base, 1, [])
        _, modded = compute_stats(base, 1, [Modifier("attack", FLAT, 10),
                                            Modifier("attack", PCT, 0.5)])
        self.assertAlmostEqual(modded["attack"], (plain["attack"] + 10) * 1.5)

    def test_primary_mods_feed_derived(self):
        base = {"str": 0, "dex": 0, "int": 0, "vit": 5}
        _, a = compute_stats(base, 1, [])
        _, b = compute_stats(base, 1, [Modifier("vit", FLAT, 2)])
        self.assertGreater(b["max_hp"], a["max_hp"])

    def test_caps(self):
        base = {"str": 0, "dex": 0, "int": 0, "vit": 0}
        _, d = compute_stats(base, 1, [Modifier("dodge", FLAT, 5.0)])
        self.assertEqual(d["dodge"], 0.5)


class ItemTest(unittest.TestCase):
    def test_rarity_affix_count(self):
        rng = random.Random(1)
        for r in RARITY_ORDER:
            item = generate_item(rng, 5, rarity=r, base_name="Sword")
            self.assertEqual(len(item.mods), 1 + RARITY_ORDER.index(r))

    def test_roundtrip(self):
        item = generate_item(random.Random(2), 7, rarity="epic")
        again = Item.from_dict(json.loads(json.dumps(item.to_dict())))
        self.assertEqual(item.to_dict(), again.to_dict())


class HeroTest(unittest.TestCase):
    def test_level_up_gives_points(self):
        hero = create_hero(random.Random(3), "Warrior")
        levels = hero.gain_xp(hero.xp_to_next())
        self.assertEqual(levels, 1)
        self.assertEqual(hero.level, 2)
        self.assertGreater(hero.stat_points, 0)

    def test_roundtrip(self):
        hero = create_hero(random.Random(4), "Mage")
        again = Hero.from_dict(json.loads(json.dumps(hero.to_dict())))
        self.assertEqual(hero.to_dict(), again.to_dict())

    def test_auto_equip_takes_upgrade(self):
        rng = random.Random(5)
        party = create_party(rng, "P", AI, DEFAULT_COMP)
        party.stash.append(generate_item(rng, 10, rarity="legendary", base_name="Plate"))
        self.assertTrue(ai.auto_equip(party))
        self.assertTrue(any(h.equipment["chest"] for h in party.heroes))


class CombatTest(unittest.TestCase):
    def test_battle_terminates(self):
        rng = random.Random(6)
        party = create_party(rng, "P", AI, DEFAULT_COMP)
        dungeon = create_dungeons()[0]
        heroes = [Combatant.from_hero(h, 9999) for h in party.heroes]
        result = run_battle(heroes, dungeon.spawn(1, rng), rng)
        self.assertIn(result.won, (True, False))

    def test_crawl_ends_in_wipe_and_keeps_loot(self):
        rng = random.Random(7)
        party = create_party(rng, "P", AI, DEFAULT_COMP)
        dungeon = create_dungeons()[0]
        report = crawl(party, dungeon, rng)
        self.assertGreater(report.floors_cleared, 0)
        self.assertEqual(len(party.stash), len(report.loot))
        self.assertEqual(dungeon.record_holder, "P")


class SaveLoadAndGameTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._old = save.SAVE_DIR
        save.SAVE_DIR = self.tmp

    def tearDown(self):
        save.SAVE_DIR = self._old
        shutil.rmtree(self.tmp)

    def make_state(self, rounds=3):
        rng = random.Random(8)
        parties = [create_party(rng, "AI {}".format(i), AI, DEFAULT_COMP, ai_style="steady")
                   for i in range(4)]
        state = new_game(parties, rounds, "test", seed=8)
        state.settings["show_ai_turns"] = False
        return state

    def test_save_load_roundtrip(self):
        state = self.make_state()
        save.save_game(state)
        loaded = save.load_game("test")
        self.assertEqual(state.to_dict(), loaded.to_dict())

    def test_loaded_game_replays_identically(self):
        a = self.make_state(rounds=4)
        save.save_game(a, "copy")
        b = save.load_game("copy")
        b.save_name = "copy"
        play(a)
        play(b)
        self.assertEqual([p.renown for p in a.parties], [p.renown for p in b.parties])

    def test_full_ai_game(self):
        state = self.make_state(rounds=5)
        play(state)
        self.assertTrue(state.finished)
        self.assertTrue(os.path.exists(save.save_path("test")))
        self.assertTrue(all(p.record["crawls"] == 5 for p in state.parties))


if __name__ == "__main__":
    unittest.main()
