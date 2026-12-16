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

    def test_mage_trainee_covers_all_magic(self):
        c = get_class("Mage Trainee")
        for arts in ("fire magic", "wind magic", "healing magic"):
            self.assertEqual(c.mastery_exp_multiplier(arts), 2)
        self.assertEqual(c.mastery_exp_multiplier("axe"), 1)

    def test_beginner_list(self):
        self.assertEqual(beginner_classes(), ["Axe Trainee", "Bow Trainee", "Mage Trainee",
                                              "Spear Trainee", "Sword Trainee"])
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


if __name__ == "__main__":
    unittest.main()
