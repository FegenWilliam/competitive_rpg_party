import random
import unittest

from rpg.base_items import BaseItem, bases_for, pick_base
from rpg.equipment import Subweapon, Weapon
from rpg.loot import Bundle

CAP = BaseItem("Leather Cap", "helmet", inherent={"physical_defense": (3, 5)},
               implicit=("evasion", {1: (1, 2), 2: (3, 4)}),
               requirements={1: {"STR": 10}, 2: {"STR": 30}})
ROBE = BaseItem("Silk Robe", "body_armor",
                inherent={"physical_defense": (1, 2), "magical_defense": (4, 6)})
PLATE = BaseItem("Plate", "body_armor", inherent={"physical_defense": (8, 10)}, min_level=3)
SWORD = BaseItem("Short Sword", "weapon:sword", inherent={"attack": (10, 12)},
                 requirements={1: {"STR": 15}})
MOON = BaseItem("Moon Bow", "weapon:bow", inherent={"attack": (9, 11)},
                extra={"damage_type": "magical"})
DAGGER = BaseItem("Knife", "subweapon:dagger", inherent={"attack": (5, 6)})
ORB = BaseItem("Orb", "subweapon:orb", inherent={"mp": (40, 50), "magical_defense": (2, 3)})
BASES = [CAP, ROBE, PLATE, SWORD, MOON, DAGGER, ORB]


class Fixed(random.Random):
    """randint always gives the top of the range."""
    def randint(self, a, b):
        return b


class InherentTest(unittest.TestCase):
    def test_rolled_once_per_item_level(self):
        self.assertEqual(CAP.roll_inherent(1, "normal", Fixed()), {"physical_defense": 5})
        self.assertEqual(CAP.roll_inherent(3, "normal", Fixed()), {"physical_defense": 15})
        rng = random.Random(1)
        for _ in range(100):
            v = CAP.roll_inherent(4, "normal", rng)["physical_defense"]
            self.assertTrue(12 <= v <= 20)

    def test_rarity_boost(self):
        f = Fixed()
        self.assertEqual(SWORD.roll_inherent(10, "rare", f)["attack"], 126)       # 120 +5%
        self.assertEqual(SWORD.roll_inherent(10, "epic", f)["attack"], 132)       # +10%
        self.assertEqual(SWORD.roll_inherent(10, "legendary", f)["attack"], 144)  # +20%

    def test_hybrid_rolls_both(self):
        self.assertEqual(sorted(ROBE.roll_inherent(1, "normal", Fixed())),
                         ["magical_defense", "physical_defense"])


class ImplicitAndRequirementTest(unittest.TestCase):
    def test_implicit_range_by_difficulty(self):
        self.assertEqual(CAP.roll_implicit(1, Fixed()), {"evasion": 2})
        self.assertEqual(CAP.roll_implicit(2, Fixed()), {"evasion": 4})
        self.assertEqual(CAP.roll_implicit(5, Fixed()), {"evasion": 4})   # uses the last
        self.assertEqual(ROBE.roll_implicit(1), {})

    def test_requirements_by_difficulty(self):
        self.assertEqual(CAP.requirements_for(1), {"STR": 10})
        self.assertEqual(CAP.requirements_for(2), {"STR": 30})
        self.assertEqual(ROBE.requirements_for(1), {})


class CreateTest(unittest.TestCase):
    def test_armor(self):
        cap = CAP.create(2, "rare", difficulty=1, rng=Fixed())
        self.assertEqual(cap.kind, "helmet")
        self.assertEqual(cap.inherent, {"physical_defense": 10})
        self.assertEqual(cap.implicits, {"evasion": 2})
        self.assertEqual(cap.requirements, {"STR": 10})
        self.assertEqual((cap.rarity, cap.item_level, cap.enhancement), ("rare", 2, 0))

    def test_weapons_and_subweapons(self):
        moon = MOON.create(1, "normal", rng=Fixed())
        self.assertIsInstance(moon, Weapon)
        self.assertEqual((moon.attack, moon.damage_type), (11, "magical"))
        knife = DAGGER.create(1, "normal", rng=Fixed())
        self.assertIsInstance(knife, Subweapon)
        self.assertEqual(knife.attack, 6)
        orb = ORB.create(1, "normal", rng=Fixed())
        self.assertEqual(orb.total_stat_bonuses(), {"mp": 50, "magical_defense": 3})

    def test_min_level(self):
        self.assertFalse(PLATE.can_drop(2))
        self.assertEqual(bases_for("body_armor", 2, BASES), [ROBE])
        self.assertEqual(set(b.name for b in bases_for("body_armor", 3, BASES)),
                         {"Silk Robe", "Plate"})
        with self.assertRaises(ValueError):
            PLATE.create(1, "normal")
        with self.assertRaises(ValueError):
            pick_base("ring", 1, bases=BASES)


class BundleOpenTest(unittest.TestCase):
    def test_opens_at_bundle_rarity_and_level(self):
        rng = random.Random(4)
        for _ in range(50):
            item = Bundle("epic", 3, "armor", difficulty=2).open(rng, bases=BASES)
            self.assertEqual((item.rarity, item.item_level, item.enhancement), ("epic", 3, 0))
            self.assertIn(item.kind, ("helmet", "body_armor"))

    def test_weapon_bundle(self):
        item = Bundle("rare", 1, "weapon").open(random.Random(2), bases=BASES)
        self.assertIsInstance(item, Weapon)



class DesignerBasesTest(unittest.TestCase):
    def test_iron_plate(self):
        from rpg.base_items import BASE_ITEMS
        plate = [b for b in BASE_ITEMS if b.name == "Iron Plate"][0]
        item = plate.create(1, "normal", rng=Fixed())
        self.assertEqual(item.kind, "body_armor")
        self.assertEqual(item.inherent, {"physical_defense": 25})
        self.assertEqual(item.implicits, {"physical_defense": 6})
        self.assertEqual(item.requirements, {"STR": 25})
        self.assertEqual(item.total_stat_bonuses()["physical_defense"], 31)

    def test_cards(self):
        from rpg.base_items import BASE_ITEMS, item_card
        plate = [b for b in BASE_ITEMS if b.name == "Iron Plate"][0]
        self.assertEqual(plate.card(), "Iron Plate\n15-25 PDEF  <- Inherent\n"
                         "4-6 PDEF  <- Implicit\nRequires: 25 STR, Level: 1")
        card = item_card(plate.create(1, "normal", rng=Fixed()))
        self.assertIn("25 PDEF  <- Inherent", card)
        self.assertIn("Rarity: Normal", card)
        self.assertEqual(card.count("Empty"), 3)


if __name__ == "__main__":
    unittest.main()
