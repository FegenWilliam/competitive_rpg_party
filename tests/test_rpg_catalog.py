import unittest

from rpg.catalog import ITEMS, create_item
from rpg.character import Character
from rpg.equipment import RARITIES, Equipment, Weapon, mod_slots_for


class RarityTest(unittest.TestCase):
    def test_mod_slots(self):
        self.assertEqual(RARITIES, ("normal", "rare", "epic", "legendary"))
        self.assertEqual([mod_slots_for(r) for r in RARITIES], [3, 4, 5, 6])

    def test_items_start_with_empty_slots(self):
        helm = Equipment("Helm", "helmet", rarity="epic")
        self.assertEqual(helm.mods, [None] * 5)

    def test_wrong_slot_count(self):
        with self.assertRaises(ValueError):
            Equipment("Helm", "helmet", mods=[None, None])
        with self.assertRaises(ValueError):
            Equipment("Helm", "helmet", rarity="mythic")


class IronSwordTest(unittest.TestCase):
    def test_reference_item(self):
        sword = create_item("Iron Sword")
        self.assertIsInstance(sword, Weapon)
        self.assertEqual(sword.weapon_type, "sword")
        self.assertEqual(sword.requirements, {"STR": 15, "DEX": 10})
        self.assertEqual(sword.attack, 16)
        self.assertEqual(sword.cleave, 0)
        self.assertEqual(sword.rarity, "normal")
        self.assertEqual(sword.mods, [None, None, None])

    def test_higher_rarity(self):
        self.assertEqual(len(create_item("Iron Sword", "legendary").mods), 6)

    def test_saved(self):
        c = Character("A")
        c.equip(create_item("Iron Sword", "rare"))
        sword = Character.from_dict(c.to_dict()).equipment["weapon"]
        self.assertEqual((sword.attack, sword.rarity, len(sword.mods)), (16, "rare", 4))

    def test_every_catalog_entry_builds(self):
        for name in ITEMS:
            create_item(name)


if __name__ == "__main__":
    unittest.main()
