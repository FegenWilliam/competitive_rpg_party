import unittest

from rpg.catalog import ITEMS, create_item
from rpg.character import Character
from rpg.damage import hit_damage
from rpg.equipment import RARITIES, Equipment, Subweapon, Weapon, mod_slots_for


class RarityTest(unittest.TestCase):
    def test_mod_slots(self):
        self.assertEqual(RARITIES, ("normal", "rare", "epic", "legendary", "unique"))
        self.assertEqual([mod_slots_for(r) for r in RARITIES], [3, 4, 5, 6, 6])

    def test_tomes_are_always_unique(self):
        tome = Weapon("Codex", "tome", reach=(1, 2), rarity="normal")
        self.assertEqual(tome.rarity, "unique")
        self.assertEqual(len(tome.mods), 6)

    def test_only_tomes_are_unique(self):
        with self.assertRaises(ValueError):
            Weapon("Sword", "sword", rarity="unique")
        with self.assertRaises(ValueError):
            Equipment("Helm", "helmet", rarity="unique")
        with self.assertRaises(ValueError):
            Subweapon("Dirk", "dagger", rarity="unique")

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


class DamageTest(unittest.TestCase):
    def test_physical(self):
        c = Character("A", ability_points=100)
        c.allocate("STR", 20)
        c.equip(create_item("Iron Sword"))
        enemy = {"physical_defense": 10, "magical_defense": 5}
        # ATK 16 + 20 physical damage (20 STR) - 10 defense
        self.assertEqual(hit_damage(c.stats(), enemy, "physical", c.equipment["weapon"]), 26)

    def test_magical_uses_staff_atk(self):
        c = Character("A", ability_points=100)
        c.allocate("INT", 30)
        staff = Weapon("Oak Staff", "staff", attack=12, innate_skill="Spark")
        c.equip(staff)
        enemy = {"physical_defense": 0, "magical_defense": 8}
        self.assertEqual(hit_damage(c.stats(), enemy, "magical", staff), 12 + 30 - 8)
        # a staff's ATK doesn't count for physical hits
        self.assertEqual(hit_damage(c.stats(), enemy, "physical", staff), 0)

    def test_sword_atk_not_magical(self):
        sword = create_item("Iron Sword")
        attacker = {"physical_damage": 0, "magical_damage": 10}
        self.assertEqual(hit_damage(attacker, {"magical_defense": 0}, "magical", sword), 10)

    def test_never_negative(self):
        attacker = {"physical_damage": 5}
        self.assertEqual(hit_damage(attacker, {"physical_defense": 50}, "physical"), 0)

    def test_axe_adds_heavy_hitter(self):
        axe = Weapon("Hatchet", "axe", attack=20)
        attacker = {"physical_damage": 40, "heavy_hitter_damage": 30}
        defender = {"physical_defense": 10}
        self.assertEqual(hit_damage(attacker, defender, "physical", axe), 80)
        self.assertEqual(hit_damage(attacker, defender, "physical", axe,
                                    heavy_hitter_multiplier=2.0), 110)


if __name__ == "__main__":
    unittest.main()
