import unittest

from rpg.character import Character
from rpg.classes import CLASSES, beginner_classes, get_class
from rpg.dungeon import Dungeon, DungeonRun


class TraineeTest(unittest.TestCase):
    def test_axe_trainee(self):
        c = get_class("Axe Trainee")
        self.assertEqual([p.name for p in c.perks], ["Axe Learner", "Studious"])
        self.assertEqual(c.mastery_exp_multiplier("axe"), 2)
        self.assertEqual(c.mastery_exp_multiplier("sword"), 1)
        self.assertEqual(c.character_exp_bonus(), 25)
        self.assertEqual(c.describe(), "Class: Axe Trainee\nPerks:\n"
                         "  Axe Learner: 2x Axe Weapon Mastery EXP\n"
                         "  Studious: +25% Character EXP")

    def test_mage_trainee_covers_every_element(self):
        c = get_class("Mage Trainee")
        for arts in ("fire magic", "wind magic", "earth magic", "water magic"):
            self.assertEqual(c.mastery_exp_multiplier(arts), 2)
        self.assertEqual(c.mastery_exp_multiplier("healing magic"), 1)
        self.assertEqual(c.mastery_exp_multiplier("axe"), 1)

    def test_cleric_trainee_is_healing(self):
        c = get_class("Cleric Trainee")
        self.assertEqual(c.mastery_exp_multiplier("healing magic"), 2)
        self.assertEqual(c.mastery_exp_multiplier("fire magic"), 1)

    def test_beginner_list(self):
        self.assertEqual(beginner_classes(), ["All-Rounder", "Axe Trainee", "Bow Trainee",
                                              "Cleric Trainee", "Mage Trainee",
                                              "Novice Duelist", "Spear Trainee",
                                              "Sword Trainee"])
        with self.assertRaises(ValueError):
            Character("A", character_class="Wizard King")


class CharacterClassTest(unittest.TestCase):
    def test_bonuses(self):
        a = Character("A", character_class="Axe Trainee")
        self.assertEqual(a.character_exp_with_bonus(100), 125)
        self.assertEqual(a.mastery_exp_with_bonus("axe", 10), 20)
        plain = Character("B")
        self.assertEqual(plain.character_exp_with_bonus(100), 100)

    def test_saved(self):
        a = Character("A", character_class="Bow Trainee")
        self.assertEqual(Character.from_dict(a.to_dict()).character_class, "Bow Trainee")

    def test_studious_at_run_end(self):
        a = Character("A", character_class="Sword Trainee")
        b = Character("B")
        run = DungeonRun([a, b], Dungeon("Test", 1, []))
        run.add_exp(80)
        run.finish()
        # 80 exp, +25% = 100: exactly one level for A (100 exp to level 2).
        self.assertEqual((a.level, a.exp), (2, 0))
        self.assertEqual((b.level, b.exp), (1, 80))


ATTRS = {"STR": 40, "INT": 40, "DEX": 0, "VIT": 40, "AGI": 0, "LUK": 0}


class AllRounderTest(unittest.TestCase):
    def test_ten_percent(self):
        plain = Character("P", attributes=dict(ATTRS)).stats()
        jack = Character("J", attributes=dict(ATTRS), character_class="All-Rounder").stats()
        for stat in ("physical_damage", "magical_damage", "physical_defense", "magical_defense"):
            self.assertEqual(jack[stat], plain[stat] * 110 // 100, stat)
        self.assertEqual(jack["hp"], plain["hp"])


class DuelistTest(unittest.TestCase):
    def duelist(self, main="sword", off="sword"):
        from rpg.equipment import Weapon
        c = Character("D", attributes=dict(ATTRS), character_class="Novice Duelist")
        c.equip(Weapon("Main", main, attack=40))
        c.equip(Weapon("Off", off, attack=30), slot="subweapon")
        return c

    def test_novice_penalties(self):
        plain = Character("P", attributes=dict(ATTRS)).stats()
        d = Character("D", attributes=dict(ATTRS), character_class="Novice Duelist").stats()
        self.assertEqual(d["physical_damage"], plain["physical_damage"] * 80 // 100)
        self.assertEqual(d["evasion_cap"], plain["evasion_cap"] * 70 // 100)
        self.assertEqual(d["movement"], plain["movement"] - 1)

    def test_dual_wield_rules(self):
        from rpg.equipment import Weapon
        d = self.duelist()
        self.assertTrue(d.dual_wielding())
        with self.assertRaises(ValueError):
            self.duelist("sword", "axe")            # two different types
        with self.assertRaises(ValueError):
            self.duelist("bow", "bow")              # not melee
        other = Character("O", character_class="Sword Trainee")
        other.equip(Weapon("Main", "sword", attack=40))
        with self.assertRaises(ValueError):
            other.equip(Weapon("Off", "sword", attack=30), slot="subweapon")
        with self.assertRaises(ValueError):
            d.equip(Weapon("Axe", "axe", attack=50))  # main must match the second weapon

    def test_second_weapon_follows_up_at_half_atk(self):
        import random
        from rpg.battle import Battle
        from rpg.battlefield import ENEMY_ROW, FRONT_ROW
        from rpg.combat import Enemy

        class Dice(object):
            def random(self):
                return 0.99
        d = self.duelist()
        d.strategy = "aggressive"
        b = Battle([(d, (FRONT_ROW, 3), None, None)], [(Enemy("Dummy", {"hp": 5000,
                    "physical_defense": 0}), (ENEMY_ROW, 3))], Dice())
        u, e = b.units
        patk = u.stats()["physical_damage"]
        b.take_turn(u)
        main_hit = 40 + patk
        off_hit = 15 + patk
        self.assertEqual(5000 - e.hp, main_hit + off_hit)


class RankTest(unittest.TestCase):
    def test_ranks_1_to_5(self):
        c = Character("A", character_class="Axe Trainee")
        self.assertEqual(c.class_rank(), 1)
        for n in range(2, 6):
            self.assertEqual(c.rank_up(), n)
        with self.assertRaises(ValueError):
            c.rank_up()
        self.assertEqual(Character.from_dict(c.to_dict()).class_rank(), 5)

    def test_intermediate_needs_rank_5(self):
        from rpg.classes import CLASSES, INTERMEDIATE, CharacterClass
        CLASSES["Axe Warrior"] = CharacterClass("Axe Warrior", INTERMEDIATE, [],
                                                prerequisite="Axe Trainee")
        try:
            c = Character("A", character_class="Axe Trainee")
            with self.assertRaises(ValueError):
                c.change_class("Axe Warrior")
            for _ in range(4):
                c.rank_up()
            c.change_class("Axe Warrior")
            self.assertEqual(c.character_class, "Axe Warrior")
            self.assertEqual(c.class_rank("Axe Trainee"), 5)
        finally:
            del CLASSES["Axe Warrior"]


if __name__ == "__main__":
    unittest.main()
