import unittest

from rpg.attributes import derive_stats
from rpg.character import Character, exp_to_next
from rpg.constants import (ABILITY_POINTS_PER_LEVEL, ATTRIBUTES, EQUIPMENT_SLOTS,
                           LEVEL_CAP, MAX_ENEMIES_PER_BATTLE,
                           STARTING_ABILITY_POINTS, WEAPON_TYPES)
from rpg.dungeon import Dungeon, DungeonRun


class BaseRulesTest(unittest.TestCase):
    def test_constants(self):
        self.assertEqual(LEVEL_CAP, 100)
        self.assertEqual(MAX_ENEMIES_PER_BATTLE, 8)
        self.assertEqual(len(ATTRIBUTES), 6)
        self.assertEqual(len(WEAPON_TYPES), 6)
        self.assertEqual(len(EQUIPMENT_SLOTS), 11)

    def test_new_character_has_every_slot_and_attribute(self):
        c = Character("A")
        self.assertEqual(set(c.equipment), set(EQUIPMENT_SLOTS))
        self.assertEqual(set(c.attributes), set(ATTRIBUTES))
        self.assertEqual(c.ability_points, STARTING_ABILITY_POINTS)

    def test_level_cap(self):
        c = Character("A")
        c.gain_exp(10 ** 9)
        self.assertEqual(c.level, LEVEL_CAP)
        self.assertEqual(c.gain_exp(1000), 0)

    def test_no_level_up_until_run_finishes(self):
        party = [Character("A"), Character("B")]
        run = DungeonRun(party, Dungeon("Test", 1, []))
        run.add_exp(exp_to_next(1) * 5)
        self.assertTrue(all(c.level == 1 for c in party))
        gained = run.finish()
        self.assertTrue(all(c.level > 1 for c in party))
        self.assertGreater(gained["A"], 0)

    def test_battle_enemy_limit(self):
        run = DungeonRun([Character("A")], Dungeon("Test", 1, []))
        run.start_battle(["e"] * 8)
        with self.assertRaises(ValueError):
            run.start_battle(["e"] * 9)

    def test_character_roundtrip(self):
        c = Character("A")
        c.gain_exp(250)
        self.assertEqual(Character.from_dict(c.to_dict()).to_dict(), c.to_dict())


class AttributeTest(unittest.TestCase):
    def one(self, attr, weapon=None):
        return derive_stats({attr: 1}, weapon)

    def test_each_attribute(self):
        self.assertEqual(self.one("STR")["physical_damage"], 1.0)
        self.assertEqual(self.one("STR")["physical_defense"], 0.5)
        self.assertEqual(self.one("STR")["hp"], 0.25)
        self.assertEqual(self.one("INT")["magical_damage"], 1.0)
        self.assertEqual(self.one("INT")["magical_defense"], 0.5)
        self.assertEqual(self.one("INT")["mp"], 1.5)
        self.assertEqual(self.one("DEX")["physical_damage"], 0.25)
        self.assertEqual(self.one("DEX")["magical_damage"], 0.25)
        self.assertEqual(self.one("DEX")["attacks_per_turn"], 0.1)
        self.assertEqual(self.one("DEX")["crit_damage"], 1.0)
        self.assertEqual(self.one("VIT")["hp"], 1.0)
        self.assertEqual(self.one("VIT")["physical_defense"], 1.0)
        self.assertEqual(self.one("VIT")["magical_defense"], 0.25)
        self.assertEqual(self.one("AGI")["evasion"], 1.0)
        self.assertEqual(self.one("AGI")["attacks_per_turn"], 0.2)
        self.assertEqual(self.one("AGI")["party_initiative"], 1.0)
        self.assertEqual(self.one("LUK")["crit_rate"], 1.0)
        self.assertEqual(self.one("LUK")["exp_gain"], 0.2)
        self.assertEqual(self.one("LUK")["gold_gain"], 0.2)
        self.assertEqual(self.one("LUK")["item_rarity"], 0.01)

    def test_bow_boosts_dex_damage(self):
        bow = self.one("DEX", "bow")
        self.assertEqual(bow["physical_damage"], 1.5)
        self.assertEqual(bow["magical_damage"], 1.5)
        self.assertEqual(self.one("DEX", "sword")["physical_damage"], 0.25)

    def test_allocate_points(self):
        c = Character("A")
        c.allocate("STR", 4)
        self.assertEqual(c.attributes["STR"], 4)
        self.assertEqual(c.ability_points, STARTING_ABILITY_POINTS - 4)
        self.assertEqual(c.stats()["physical_damage"], 4.0)
        with self.assertRaises(ValueError):
            c.allocate("STR", 999)

    def test_level_up_gives_points(self):
        c = Character("A", ability_points=0)
        c.gain_exp(exp_to_next(1))
        self.assertEqual(c.ability_points, ABILITY_POINTS_PER_LEVEL)


if __name__ == "__main__":
    unittest.main()
