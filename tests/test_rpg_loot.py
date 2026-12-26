import random
import unittest

from rpg import loot
from rpg.enhancement import BUFF, enhance
from rpg.equipment import Weapon
from rpg.loot import (ACCESSORY_BUNDLE_KINDS, ARMOR_KINDS, ITEM_KINDS, Bundle,
                      Inventory, InventoryFull, LootFilter, roll_bundle, roll_rarity)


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
        b = Bundle("legendary", 4, "armor", difficulty=2)
        c = Bundle.from_dict(b.to_dict())
        self.assertEqual((c.rarity, c.item_level, c.category, c.difficulty),
                         ("legendary", 4, "armor", 2))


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


class InventoryTests(unittest.TestCase):
    def test_main_and_subweapons_are_separate_slots(self):
        self.assertIn("weapon", ITEM_KINDS)
        self.assertIn("subweapon", ITEM_KINDS)
        self.assertEqual(Bundle("rare", 1, "subweapon").roll_kind(), "subweapon")

    def test_sixty_slots_bundle_takes_one(self):
        inv = Inventory()
        self.assertEqual(inv.free_slots, 60)
        for _ in range(60):
            inv.add(Bundle("normal", 1))
        self.assertEqual(inv.free_slots, 0)
        with self.assertRaises(InventoryFull):
            inv.add(Bundle("rare", 1))
        self.assertEqual(len(inv.bundles()), 60)

    def test_gold_takes_no_slot(self):
        inv = Inventory(gold=10 ** 9)
        self.assertEqual(inv.free_slots, 60)

    def test_crystals_stack(self):
        inv = Inventory()
        cap = loot.CRYSTAL_STACK_SIZE["enhancement_crystals"]
        self.assertEqual(inv.add_crystals("enhancement_crystals", cap + 1), 0)
        self.assertEqual(inv.free_slots, 58)
        self.assertEqual(inv.enhancement_crystals, cap + 1)
        inv.add_crystals("enhancement_crystals", 1)          # fills the 2nd stack
        self.assertEqual(inv.free_slots, 58)
        inv.add_crystals("reforging_crystals", 1)            # its own stack
        self.assertEqual(inv.free_slots, 57)

    def test_crystals_that_dont_fit_are_left(self):
        inv = Inventory(size=2)
        cap = loot.CRYSTAL_STACK_SIZE["enhancement_crystals"]
        self.assertEqual(inv.add_crystals("enhancement_crystals", cap * 2 + 5), 5)

    def test_using_crystals_frees_slots(self):
        inv = Inventory()
        cap = loot.CRYSTAL_STACK_SIZE["enhancement_crystals"]
        inv.add_crystals("enhancement_crystals", cap + 3)
        inv.remove_crystals("enhancement_crystals", 3)
        self.assertEqual(inv.free_slots, 59)
        with self.assertRaises(ValueError):
            inv.remove_crystals("enhancement_crystals", cap + 1)

    def test_inventory_pays_for_enhancement(self):
        inv = Inventory(gold=1000)
        inv.add_crystals("enhancement_crystals", 5)
        sword = Weapon("Iron Sword", "sword", attack=16)
        enhance(sword, BUFF, inv, rng=random.Random(1))
        self.assertEqual(sword.enhancement, 1)
        self.assertLess(inv.gold, 1000)
        self.assertLess(inv.enhancement_crystals, 5)


class ChestTests(unittest.TestCase):
    def test_three_chests(self):
        from rpg.base_items import DUNGEON_REWARD_CHEST_POOL
        rng, kinds, thirds = random.Random(1), set(), []
        for _ in range(300):
            a, b, c = loot.roll_chests(100, 1, rng=rng)
            self.assertIn(a.item.name, DUNGEON_REWARD_CHEST_POOL)
            self.assertEqual(a.item.item_level, 5)
            self.assertIsNone(b.item)
            self.assertEqual(b.amount, loot.CHEST_CURRENCY[b.currency])
            kinds.add(b.currency)
            thirds.append(c.item is not None)
        self.assertEqual(kinds, set(loot.CHEST_CURRENCY))
        self.assertTrue(100 < sum(thirds) < 200)

    def test_item_rarity_follows_the_drop_chance(self):
        def share(lucky):
            rng = random.Random(3)
            got = [loot.item_chest(100, 1, lucky, rng).item.rarity for _ in range(3000)]
            return [got.count(r) / 30.0 for r in ("normal", "rare", "epic", "legendary")]
        for lucky, expected in ((0, (20, 40, 30, 10)), (20, (0, 50, 35, 15))):
            for have, want in zip(share(lucky), expected):
                self.assertAlmostEqual(have, want, delta=3)

    def test_amounts(self):
        self.assertEqual(loot.CHEST_CURRENCY, {
            "gold": 50000, "enhancement_crystals": 50, "upgrade_crystals": 20,
            "removal_crystals": 15, "reforging_crystals": 8, "polishing_crystals": 5,
            "altering_crystals": 5,
            "transcendence_crystals": 1})


class SellTests(unittest.TestCase):
    RARITIES = ("normal", "rare", "epic", "legendary")

    def item(self, rarity, level):
        return Weapon("Iron Sword", "sword", attack=16, rarity=rarity, item_level=level)

    def test_prices(self):
        price = lambda lv: [loot.sell_price(self.item(r, lv)) for r in self.RARITIES]
        self.assertEqual(price(1), [200, 300, 400, 800])
        self.assertEqual(price(5), [1000, 1500, 2000, 4000])
        self.assertEqual(loot.sell_price(Bundle("epic", 3)), 1200)
        crystals = lambda lv: [loot.break_down_crystals(self.item(r, lv))["enhancement_crystals"]
                               for r in self.RARITIES]
        self.assertEqual(crystals(1), [1, 1, 2, 4])          # Rare 1.5, rounded down
        self.assertEqual(crystals(2), [2, 3, 4, 8])
        self.assertEqual(crystals(5), [5, 7, 10, 20])

    def test_enhancement_adds_a_flat_bit(self):
        for rarity, level, plus, gold, crystals in (("normal", 1, 1, 1200, 2),
                                                    ("rare", 1, 10, 10300, 11),
                                                    ("legendary", 5, 50, 54000, 70)):
            item = self.item(rarity, level)
            item.enhancement = plus
            self.assertEqual((loot.sell_price(item), loot.break_down_crystals(item)),
                             (gold, {"enhancement_crystals": crystals}))

    def test_selling_and_breaking_down(self):
        inv = Inventory(gold=50, size=2)
        a, b = self.item("legendary", 5), Bundle("normal", 2)
        inv.add(a)
        inv.add(b)
        with self.assertRaises(ValueError):                  # open it first
            inv.break_down(b)
        self.assertEqual((inv.break_down(a), inv.enhancement_crystals),
                         ({"enhancement_crystals": 20}, 20))
        self.assertEqual((inv.sell(b), inv.gold, inv.free_slots), (400, 450, 1))
        with self.assertRaises(ValueError):                  # not in there any more
            inv.sell(b)
        self.assertEqual(inv.gold, 450)

    def test_reward_chest_items_break_down_into_other_crystals(self):
        from rpg.base_items import BASE_ITEMS, DUNGEON_REWARD_CHEST_POOL
        got = {}
        for b in BASE_ITEMS:
            if b.name in DUNGEON_REWARD_CHEST_POOL:
                for rarity in ("normal", "legendary"):       # rarity doesn't matter
                    item = b.create(5, rarity, 1, random.Random(1))
                    self.assertEqual(loot.break_down_crystals(item), got.setdefault(
                        b.level, loot.break_down_crystals(item)))
        t = "transcendence_crystals"
        self.assertEqual(got, dict(
            [(lv, {"reforging_crystals": 10}) for lv in (70, 72, 74, 75)]
            + [(lv, {"polishing_crystals": 10}) for lv in (77, 78, 80)]
            + [(85, {t: 2}), (90, {t: 3}), (95, {t: 5}), (100, {t: 10})]))
        item.enhancement = 7
        self.assertEqual(loot.break_down_crystals(item)["enhancement_crystals"], 7)
        inv = Inventory(size=1)
        inv.add(item)
        with self.assertRaises(InventoryFull):               # two kinds, one slot
            inv.break_down(item)
        self.assertEqual(inv.slots, [item])
        inv = Inventory(size=2)
        inv.add(item)
        inv.break_down(item)
        self.assertEqual((inv.free_slots, inv.enhancement_crystals), (0, 7))

    def test_token_ring_breaks_down_like_a_level_85_chest_item(self):
        from rpg.base_items import BASE_ITEMS
        ring = next(b for b in BASE_ITEMS if b.name == loot.TOKEN_RING).create(5, "normal")
        self.assertEqual(loot.break_down_crystals(ring), {"transcendence_crystals": 2})

    def test_starting_weapons(self):
        from rpg.base_items import starting_weapon
        for kind in ("sword", "bow", "spear", "axe", "staff"):
            w = starting_weapon(kind, random.Random(1))
            self.assertEqual((w.weapon_type, w.rarity, w.enhancement, w.item_level,
                              w.level_requirement), (kind, "normal", 0, 1, 1))

    def test_potions_stack_and_are_filtered(self):
        inv = Inventory(size=2)
        self.assertEqual(inv.add_crystals("hp_potions", 60), 0)
        self.assertEqual((inv.hp_potions, inv.free_slots), (60, 0))
        self.assertEqual(LootFilter(crystal_limits={"hp_potions": 5}).wants_crystals(
            "hp_potions", 3, 4), 1)

    def test_unique_items_have_no_price(self):
        with self.assertRaises(ValueError):
            loot.sell_price(self.item("unique", 5))


class LootFilterTests(unittest.TestCase):
    def test_ignored_bundles_are_left(self):
        inv = Inventory()
        f = LootFilter(ignore_bundle_rarities=["normal"])
        self.assertFalse(inv.pick_up(Bundle("normal", 3), f))
        self.assertTrue(inv.pick_up(Bundle("rare", 3), f))
        self.assertEqual(inv.free_slots, 59)

    def test_full_inventory_leaves_drops(self):
        inv = Inventory(size=1)
        self.assertTrue(inv.pick_up(Bundle("rare", 1)))
        self.assertFalse(inv.pick_up(Bundle("epic", 1)))

    def test_full_inventory_swaps(self):
        def swap(new, *have, **settings):
            inv = Inventory(size=len(have))
            for r, lv in have:
                inv.add(Bundle(r, 1, level=lv))
            took, out = inv.pick_up_or_swap(Bundle(new[0], 1, level=new[1]), LootFilter(**settings))
            self.assertEqual((took, inv.free_slots), (out is not None, 0))
            return out and (out.rarity, out.level)
        rarity, level = {"swap_lower_rarity": True}, {"swap_lower_level": True}
        both = dict(rarity, **level)
        have = [("rare", 5), ("normal", 9), ("normal", 7), ("epic", 2)]
        self.assertIsNone(swap(("legendary", 50), *have))                # off
        self.assertEqual(swap(("rare", 5), *have, **rarity), ("normal", 7))
        self.assertIsNone(swap(("normal", 50), *have, **rarity))
        self.assertEqual(swap(("epic", 9), *have, **level), ("epic", 2))
        self.assertEqual(swap(("normal", 9), *have, **level), ("normal", 7))
        self.assertIsNone(swap(("normal", 9), ("epic", 2), **both))      # never a better rarity
        self.assertEqual(swap(("epic", 9), *have, **both), ("normal", 7))
        self.assertEqual(swap(("rare", 6), ("rare", 5), ("epic", 2), **both), ("rare", 5))

    def test_crystal_limits_and_lists(self):
        up, rem = "upgrade_crystals", "removal_crystals"
        self.assertEqual(LootFilter().wants_crystals(up, 3, 500), 3)
        f = LootFilter(crystal_limits={up: 20})
        self.assertEqual([f.wants_crystals(up, 5, n) for n in (0, 18, 20, 30)], [5, 2, 0, 0])
        self.assertEqual(f.wants_crystals(rem, 5, 100), 5)
        black = LootFilter(crystal_list=[up])
        self.assertEqual((black.wants_crystals(up, 5, 0), black.wants_crystals(rem, 5, 0)), (0, 5))
        white = LootFilter(crystal_list=[up], crystal_list_mode="white", crystal_limits={up: 3})
        self.assertEqual((white.wants_crystals(up, 5, 0), white.wants_crystals(rem, 5, 0)), (3, 0))
        for bad in ({"crystal_list": ["gold"]}, {"crystal_limits": {"gold": 1}},
                    {"crystal_limits": {up: -1}}, {"crystal_list_mode": "grey"}):
            with self.assertRaises(ValueError):
                LootFilter(**bad)

    def test_stacks_of_50(self):
        inv = Inventory()
        inv.add_crystals("enhancement_crystals", 101)
        self.assertEqual(inv.free_slots, 57)

    def test_only_bundles_are_swapped(self):
        inv = Inventory(size=2)
        inv.add(Weapon("Iron Sword", "sword", attack=16))
        inv.add_crystals("upgrade_crystals", 1)
        f = LootFilter(swap_lower_rarity=True, swap_lower_level=True)
        self.assertFalse(inv.pick_up(Bundle("legendary", 5, level=50), f))

    def test_bad_rarity(self):
        with self.assertRaises(ValueError):
            LootFilter(ignore_bundle_rarities=["unique"])


if __name__ == "__main__":
    unittest.main()


class SlotWeightTest(unittest.TestCase):
    def test_weights_add_to_100(self):
        self.assertAlmostEqual(sum(loot.KIND_WEIGHTS.values()), 100)
        self.assertEqual(set(loot.KIND_WEIGHTS), set(ITEM_KINDS))

    def test_rolls_follow_the_weights(self):
        rng = random.Random(8)
        n = 20000
        rolls = [Bundle("normal", 1).roll_kind(rng) for _ in range(n)]
        for kind, pct in loot.KIND_WEIGHTS.items():
            self.assertAlmostEqual(rolls.count(kind) * 100.0 / n, pct, delta=1.0)
