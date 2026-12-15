import unittest

from rpg.attributes import ExtraAttackBar
from rpg.battlefield import ENEMY_ROW, FRONT_ROW, PARTY_ROW
from rpg.character import Character
from rpg.equipment import Subweapon, Weapon
from rpg.weapon_mechanics import FollowUpTracker, follow_up_triggers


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

    def test_dagger_requirement_uses_higher_of_str_dex(self):
        dirk = Subweapon("Dirk", "dagger", {"STR/DEX": 20})
        self.assertEqual(dirk.unmet_requirements({"STR": 20, "DEX": 5}), {})
        self.assertEqual(dirk.unmet_requirements({"STR": 5, "DEX": 20}), {})
        self.assertEqual(dirk.unmet_requirements({"STR": 15, "DEX": 18}), {"STR/DEX": (20, 18)})
        with self.assertRaises(ValueError):
            Subweapon("Dirk", "dagger", {"INT": 5})
        with self.assertRaises(ValueError):
            Subweapon("Dirk", "dagger", {"DEX": 5})

    def test_saved(self):
        c = Character("A")
        c.equip(Subweapon("Dirk", "dagger", {"STR/DEX": 10}))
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

    def test_unarmed_counts(self):
        self.assertTrue(follow_up_triggers("dagger", None, self.me, self.ahead))

    def test_once_per_turn(self):
        t = FollowUpTracker()
        self.assertTrue(t.try_follow_up("dagger", "sword", self.me, self.ahead))
        self.assertFalse(t.try_follow_up("dagger", "sword", self.me, self.ahead))
        t.new_turn()
        self.assertTrue(t.try_follow_up("dagger", "sword", self.me, self.ahead))

    def test_more_per_turn_if_something_says_so(self):
        t = FollowUpTracker(per_turn=2)
        hits = [t.try_follow_up("dagger", "sword", self.me, self.ahead) for _ in range(3)]
        self.assertEqual(hits, [True, True, False])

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
