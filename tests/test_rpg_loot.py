import random
import unittest

from rpg.loot import (ACCESSORY_BUNDLE_KINDS, ARMOR_KINDS, ITEM_KINDS, Bundle,
                      roll_bundle, roll_rarity)


class BundleTests(unittest.TestCase):
    def test_name(self):
        self.assertEqual(Bundle("rare", 1).name, "Rare Bundle")
        self.assertEqual(Bundle("epic", 2, "armor").name, "Epic Armor Bundle")
        self.assertEqual(Bundle("normal", 1, "accessory").name, "Normal Accessory Bundle")

    def test_no_unique_bundles(self):
        with self.assertRaises(ValueError):
            Bundle("unique", 1)

    def test_bad_category_and_level(self):
        with self.assertRaises(ValueError):
            Bundle("rare", 1, "weapon_only")
        with self.assertRaises(ValueError):
            Bundle("rare", 0)

    def test_every_kind_can_come_out(self):
        rng = random.Random(1)
        seen = set(Bundle("normal", 1).roll_kind(rng) for _ in range(500))
        self.assertEqual(seen, set(ITEM_KINDS))

    def test_special_bundles_only_roll_their_group(self):
        rng = random.Random(2)
        armor = set(Bundle("rare", 1, "armor").roll_kind(rng) for _ in range(300))
        self.assertEqual(armor, set(ARMOR_KINDS))
        acc = set(Bundle("rare", 1, "accessory").roll_kind(rng) for _ in range(300))
        self.assertEqual(acc, set(ACCESSORY_BUNDLE_KINDS))

    def test_save_load(self):
        b = Bundle("legendary", 4, "armor")
        c = Bundle.from_dict(b.to_dict())
        self.assertEqual((c.rarity, c.item_level, c.category), ("legendary", 4, "armor"))


class RollBundleTests(unittest.TestCase):
    def test_item_level_from_floor_and_difficulty(self):
        rng = random.Random(3)
        self.assertEqual(roll_bundle(1, 1, rng=rng).item_level, 1)
        self.assertEqual(roll_bundle(90, 1, rng=rng).item_level, 5)
        self.assertEqual(roll_bundle(21, 2, rng=rng).item_level, 4)

    def test_rarity_follows_floor_table(self):
        rng = random.Random(4)
        rarities = set(roll_bundle(10, 1, rng=rng).rarity for _ in range(500))
        self.assertEqual(rarities, {"normal", "rare", "epic"})   # no Legendary on 1-40

    def test_lucky_roll_raises_rarity(self):
        rng = random.Random(5)
        plain = [roll_bundle(90, 1, rng=rng).rarity for _ in range(2000)]
        lucky = [roll_bundle(90, 1, lucky_roll=20, rng=rng).rarity for _ in range(2000)]
        self.assertGreater(plain.count("normal"), 200)
        self.assertEqual(lucky.count("normal"), 0)

    def test_roll_rarity_skips_zero_weights(self):
        rng = random.Random(6)
        for _ in range(100):
            self.assertEqual(roll_rarity({"normal": 0, "rare": 100}, rng), "rare")


if __name__ == "__main__":
    unittest.main()
