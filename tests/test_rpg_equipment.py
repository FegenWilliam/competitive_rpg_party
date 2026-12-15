import unittest

from rpg.character import Character
from rpg.dungeon import Dungeon, DungeonRun, EntryBlocked
from rpg.equipment import WEAPON_REQUIREMENTS, Equipment, Weapon


def strong(name="A", **attrs):
    c = Character(name, ability_points=1000)
    for attr, n in attrs.items():
        c.allocate(attr, n)
    return c


class WeaponRequirementTest(unittest.TestCase):
    def test_requirement_types_per_weapon(self):
        self.assertEqual(WEAPON_REQUIREMENTS["axe"], ("STR",))
        self.assertEqual(WEAPON_REQUIREMENTS["staff"], ("INT",))
        self.assertEqual(WEAPON_REQUIREMENTS["bow"], ("DEX",))
        self.assertEqual(set(WEAPON_REQUIREMENTS["spear"]), {"STR", "INT"})
        self.assertEqual(set(WEAPON_REQUIREMENTS["sword"]), {"STR", "DEX"})
        self.assertEqual(set(WEAPON_REQUIREMENTS["tome"]), {"STR", "DEX", "INT"})

    def test_weapon_rejects_wrong_requirement(self):
        Weapon("Axe", "axe", {"STR": 30})
        with self.assertRaises(ValueError):
            Weapon("Bad Axe", "axe", {"INT": 5})
        with self.assertRaises(ValueError):
            Equipment("Ring", "ring", {"LUK": 5})   # only STR/INT/DEX

    def test_requirements_are_raw_values(self):
        sword = Weapon("Sword", "sword", {"STR": 20, "DEX": 10})
        self.assertEqual(sword.unmet_requirements({"STR": 20, "DEX": 9}), {"DEX": (10, 9)})
        self.assertEqual(sword.unmet_requirements({"STR": 20, "DEX": 10}), {})


class EquipTest(unittest.TestCase):
    def test_equip_sets_weapon_type(self):
        c = Character("A")
        c.equip(Weapon("Bow", "bow"))
        self.assertEqual(c.weapon_type(), "bow")

    def test_two_rings(self):
        c = Character("A")
        c.equip(Equipment("R1", "ring"))
        c.equip(Equipment("R2", "ring"))
        self.assertEqual(c.equipment["ring_1"].name, "R1")
        self.assertEqual(c.equipment["ring_2"].name, "R2")
        with self.assertRaises(ValueError):
            c.equip(Equipment("Helm", "helmet"), slot="ring_1")

    def test_can_equip_gear_you_dont_meet(self):
        c = Character("A")
        c.equip(Equipment("Full Plate", "body_armor", {"STR": 80}))
        self.assertEqual(c.unmet_requirements(), {"body_armor": {"STR": (80, 0)}})

    def test_roundtrip_with_gear(self):
        c = Character("A")
        c.equip(Weapon("Tome", "tome", {"INT": 30, "DEX": 5, "STR": 2}, mimics="spear"))
        c.equip(Equipment("Ring", "ring", attribute_bonuses={"LUK": 5}))
        again = Character.from_dict(c.to_dict())
        self.assertEqual(again.to_dict(), c.to_dict())
        self.assertEqual(again.equipment["weapon"].weapon_type, "tome")
        self.assertEqual(again.weapon_type(), "spear")


class DungeonEntryTest(unittest.TestCase):
    def setUp(self):
        self.dungeon = Dungeon("Test", 1, [])

    def test_one_member_blocks_whole_party(self):
        ok = strong("Warrior", STR=80)
        ok.equip(Equipment("Full Plate", "body_armor", {"STR": 80}))
        mage = strong("Mage", INT=50)
        mage.equip(Equipment("Full Plate", "body_armor", {"STR": 80}))
        with self.assertRaises(EntryBlocked) as ctx:
            DungeonRun([ok, mage], self.dungeon)
        self.assertEqual(list(ctx.exception.problems), ["Mage"])

    def test_leave_member_home(self):
        ok = strong("Warrior", STR=80)
        mage = strong("Mage")
        mage.equip(Equipment("Full Plate", "body_armor", {"STR": 80}))
        run = DungeonRun([ok], self.dungeon)
        self.assertEqual([c.name for c in run.party], ["Warrior"])

    def test_gear_bonuses_count_toward_requirements(self):
        mage = strong("Mage", STR=70)
        mage.equip(Equipment("Full Plate", "body_armor", {"STR": 80}))
        with self.assertRaises(EntryBlocked):
            DungeonRun([mage], self.dungeon)
        mage.equip(Equipment("Ring of Might", "ring", attribute_bonuses={"STR": 10}))
        self.assertEqual(mage.total_attributes()["STR"], 80)
        DungeonRun([mage], self.dungeon)

    def test_gear_bonuses_feed_stats(self):
        c = Character("A")
        c.equip(Equipment("Belt", "belt", attribute_bonuses={"VIT": 10}))
        self.assertEqual(c.stats()["hp"], 120)

    def test_fixing_gear_unblocks(self):
        mage = strong("Mage", INT=50)
        mage.equip(Equipment("Full Plate", "body_armor", {"STR": 80}))
        mage.unequip("body_armor")
        DungeonRun([mage], self.dungeon)


if __name__ == "__main__":
    unittest.main()
