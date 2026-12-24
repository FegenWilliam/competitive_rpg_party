import unittest

from rpg.attributes import BASE_STATS, EVASION_HARD_CAP, ExtraAttackMeter, derive_stats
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
        self.assertEqual(STARTING_ABILITY_POINTS, 100)
        self.assertEqual(ABILITY_POINTS_PER_LEVEL, 5)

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

    def test_exp_counts_right_away(self):
        party = [Character("A"), Character("B")]
        run = DungeonRun(party, Dungeon("Test", 1, []))
        run.add_exp(exp_to_next(1) * 5)
        self.assertTrue(all(c.level > 1 for c in party))
        gained = run.finish()
        self.assertGreater(gained["A"], 0)
        self.assertEqual(gained["A"], party[0].level - 1)

    def test_dead_members_get_no_exp(self):
        party = [Character("A"), Character("B")]
        run = DungeonRun(party, Dungeon("Test", 1, []))
        run.hp["B"] = 0
        run.add_exp(exp_to_next(1) * 5)
        self.assertGreater(party[0].level, 1)
        self.assertEqual((party[1].level, party[1].exp), (1, 0))

    def test_no_attribute_points_spent_inside(self):
        a = Character("A")
        run = DungeonRun([a], Dungeon("Test", 1, []))
        with self.assertRaises(ValueError):
            a.allocate("STR")
        run.finish()
        a.allocate("STR")
        self.assertEqual(a.attributes["STR"], 1)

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
    def gain(self, attr, points, weapon=None):
        """What `points` of attr add on top of the base stats."""
        base = derive_stats({}, weapon)
        after = derive_stats({attr: points}, weapon)
        return dict((k, after[k] - base[k]) for k in base if after[k] != base[k])

    def test_base_stats(self):
        stats = derive_stats({})
        self.assertEqual(stats["hp"], 100)
        self.assertEqual(stats["mp"], 0)
        self.assertEqual(stats["physical_defense"], 5)
        self.assertEqual(stats["magical_defense"], 5)
        self.assertEqual(stats["attacks_per_turn"], 1)
        self.assertEqual(stats["evasion_cap"], 50)
        others = [k for k in stats if k not in BASE_STATS]
        self.assertTrue(all(stats[k] == 0 for k in others))

    def test_thresholds(self):
        self.assertEqual(self.gain("STR", 4), {"physical_damage": 4, "physical_defense": 2})
        self.assertEqual(self.gain("STR", 5), {"physical_damage": 5, "physical_defense": 2, "hp": 5})

    def test_str(self):
        self.assertEqual(self.gain("STR", 10), {"physical_damage": 10, "physical_defense": 5, "hp": 10})

    def test_int(self):
        self.assertEqual(self.gain("INT", 10), {"magical_damage": 10, "magical_defense": 5, "mp": 40})

    def test_dex(self):
        self.assertEqual(self.gain("DEX", 10, "bow"), {
            "physical_damage": 20, "magical_damage": 20, "crit_damage": 4})
        self.assertEqual(self.gain("DEX", 10, "sword"), {
            "physical_damage": 2, "magical_damage": 2, "crit_damage": 4})
        self.assertNotIn("extra_attack", self.gain("DEX", 99))
        self.assertEqual(self.gain("DEX", 100)["extra_attack"], 1)

    def test_vit(self):
        self.assertEqual(self.gain("VIT", 8), {"hp": 16, "physical_defense": 8, "magical_defense": 2})

    def test_agi(self):
        g = self.gain("AGI", 100)
        self.assertEqual(g["extra_attack"], 2)
        self.assertNotIn("extra_attack", self.gain("AGI", 49))
        self.assertEqual(g["initiative"], 5)
        self.assertEqual(g["evasion_cap"], 2)
        self.assertEqual(g["evasion"], 10)

    def test_evasion_caps(self):
        stats = derive_stats({"AGI": 600})        # 60% earned, cap 50 + 12
        self.assertEqual(stats["evasion_cap"], 62)
        self.assertEqual(stats["evasion"], 60)
        stats = derive_stats({"AGI": 10000})      # way past everything
        self.assertEqual(stats["evasion_cap"], EVASION_HARD_CAP)
        self.assertEqual(stats["evasion"], 95)

    def test_luk(self):
        self.assertEqual(self.gain("LUK", 100), {"crit_rate": 5, "exp_gold_gain": 10, "lucky_roll": 1})

    def test_extra_attack_meter(self):
        extra = derive_stats({"AGI": 100})["extra_attack"]
        self.assertEqual(extra, 2)
        bar = ExtraAttackMeter()
        hits = [bar.attack(extra) for _ in range(12)]
        self.assertEqual(hits, [1, 1, 1, 1, 1, 2, 1, 1, 1, 1, 2, 1])

    def test_allocate_points(self):
        c = Character("A")
        c.allocate("STR", 4)
        self.assertEqual(c.attributes["STR"], 4)
        self.assertEqual(c.ability_points, STARTING_ABILITY_POINTS - 4)
        self.assertEqual(c.stats()["physical_damage"], 4)
        with self.assertRaises(ValueError):
            c.allocate("STR", 999)

    def test_level_up_gives_points(self):
        c = Character("A", ability_points=0)
        c.gain_exp(exp_to_next(1))
        self.assertEqual(c.ability_points, ABILITY_POINTS_PER_LEVEL)


if __name__ == "__main__":
    unittest.main()
