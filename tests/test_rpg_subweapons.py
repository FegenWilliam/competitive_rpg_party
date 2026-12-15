import unittest

from rpg.attributes import ExtraAttackBar
from rpg.battlefield import ENEMY_ROW, FRONT_ROW, PARTY_ROW
from rpg.character import Character
from rpg.equipment import Subweapon, Weapon
from rpg.weapon_mechanics import follow_up_triggers


class SubweaponTest(unittest.TestCase):
    def test_types(self):
        for t in ("dagger", "quiver", "mark", "orb"):
            Subweapon(t.title(), t)
        with self.assertRaises(ValueError):
            Subweapon("Shield", "shield")

    def test_goes_in_subweapon_slot_only(self):
        c = Character("A")
        c.equip(Subweapon("Dirk", "dagger"))
        self.assertEqual(c.subweapon_type(), "dagger")
        with self.assertRaises(ValueError):
            c.equip(Subweapon("Dirk", "dagger"), slot="weapon")

    def test_tome_subweapon(self):
        tome = Weapon("Pocket Grimoire", "tome", reach=(1, 2), is_subweapon=True,
                      unique_skills=["Hex"])
        c = Character("A")
        c.equip(Weapon("Sword", "sword"))
        c.equip(tome)
        self.assertEqual(c.equipment["subweapon"].name, "Pocket Grimoire")
        self.assertEqual(c.weapon_type(), "sword")
        self.assertEqual(c.subweapon_type(), "tome")
        self.assertEqual(c.skills(), ["Hex"])
        with self.assertRaises(ValueError):
            Weapon("Sword", "sword", is_subweapon=True)

    def test_saved(self):
        c = Character("A")
        c.equip(Subweapon("Dirk", "dagger", {"DEX": 10}))
        again = Character.from_dict(c.to_dict())
        self.assertEqual(again.subweapon_type(), "dagger")
        c.equip(Weapon("Pocket Grimoire", "tome", reach=(1, 2), is_subweapon=True))
        again = Character.from_dict(c.to_dict())
        self.assertEqual(again.equipment["subweapon"].kind, "subweapon")


class FollowUpTest(unittest.TestCase):
    me = (FRONT_ROW, 4)
    ahead = (ENEMY_ROW, 4)

    def test_melee_weapons(self):
        self.assertTrue(follow_up_triggers("dagger", "sword", self.me, self.ahead))
        self.assertTrue(follow_up_triggers("dagger", "axe", self.me, self.ahead))

    def test_not_spear_or_staff(self):
        self.assertFalse(follow_up_triggers("dagger", "spear", self.me, self.ahead))
        self.assertFalse(follow_up_triggers("dagger", "staff", self.me, self.ahead))

    def test_needs_a_dagger(self):
        self.assertFalse(follow_up_triggers("orb", "sword", self.me, self.ahead))
        self.assertFalse(follow_up_triggers(None, "sword", self.me, self.ahead))

    def test_bow_only_at_melee_range(self):
        self.assertTrue(follow_up_triggers("dagger", "bow", self.me, self.ahead))
        self.assertFalse(follow_up_triggers("dagger", "bow", self.me, (ENEMY_ROW, 5)))
        self.assertFalse(follow_up_triggers("dagger", "bow", (PARTY_ROW, 4), self.ahead))

    def test_fills_bar_at_half_rate(self):
        bar = ExtraAttackBar()
        bar.attack(4)
        bar.follow_up(4)
        self.assertEqual(bar.fill, 6)


if __name__ == "__main__":
    unittest.main()
