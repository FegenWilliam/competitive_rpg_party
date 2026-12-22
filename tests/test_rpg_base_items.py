import random
import unittest

from rpg.base_items import BaseItem, bases_for, pick_base
from rpg.equipment import Equipment, Subweapon, Weapon
from rpg.loot import Bundle

CAP = BaseItem("Leather Cap", "helmet", inherent={"physical_defense": (3, 5)},
               implicit={"evasion": {1: (1, 2), 2: (3, 4)}},
               requirements={1: {"STR": 10}, 2: {"STR": 30}})
ROBE = BaseItem("Silk Robe", "body_armor",
                inherent={"physical_defense": (1, 2), "magical_defense": (4, 6)})
PLATE = BaseItem("Plate", "body_armor", inherent={"physical_defense": (8, 10)}, level=30)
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
    def test_each_level_adds_20_percent_of_a_roll(self):
        self.assertEqual(CAP.roll_inherent(1, "normal", Fixed()), {"physical_defense": 5})
        self.assertEqual(CAP.roll_inherent(3, "normal", Fixed()), {"physical_defense": 7})
        rng = random.Random(1)
        for _ in range(100):      # Greatsword-like 60-70 at level 5: 108-126
            v = BaseItem("G", "weapon:sword", inherent={"attack": (60, 70)}) \
                .roll_inherent(5, "normal", rng)["attack"]
            self.assertTrue(108 <= v <= 126, v)

    def test_rarity_boost(self):
        f = Fixed()
        # 12 + 9 x 12 x 20% = 33
        self.assertEqual(SWORD.roll_inherent(10, "normal", f)["attack"], 33)
        self.assertEqual(SWORD.roll_inherent(10, "rare", f)["attack"], 34)        # +5%
        self.assertEqual(SWORD.roll_inherent(10, "epic", f)["attack"], 36)        # +10%
        self.assertEqual(SWORD.roll_inherent(10, "legendary", f)["attack"], 39)   # +20%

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
        self.assertEqual(cap.inherent, {"physical_defense": 6})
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

    def test_level_requirement(self):
        from rpg.character import Character
        plate = PLATE.create(1, "normal")
        self.assertEqual(plate.level_requirement, 30)
        c = Character("A")
        c.equip(plate)
        self.assertEqual(c.unmet_requirements()["body_armor"]["level"], (30, 1))
        c.level = 30
        self.assertEqual(c.unmet_requirements(), {})
        from rpg.equipment import item_from_dict
        self.assertEqual(item_from_dict(plate.to_dict()).level_requirement, 30)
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
        self.assertEqual(item.implicits, {"physical_defense_percent": 2})
        self.assertEqual(item.requirements, {"STR": 25})
        self.assertEqual(item.total_stat_bonuses()["physical_defense"], 25)

    def test_cards(self):
        from rpg.base_items import BASE_ITEMS, item_card
        plate = [b for b in BASE_ITEMS if b.name == "Iron Plate"][0]
        self.assertEqual(plate.card(), "Iron Plate\n15-25 PDEF\n"
                         "1-2% PDEF (Global)\nRequires: 25 STR, Level: 1")
        card = item_card(plate.create(1, "normal", rng=Fixed()))
        self.assertIn("25 PDEF", card)
        self.assertIn("Rarity: Normal", card)
        self.assertEqual(card.count("Empty"), 3)

    def test_basic_armors(self):
        from rpg.base_items import BASE_ITEMS
        by = dict((b.name, b) for b in BASE_ITEMS)
        self.assertEqual(by["Light Vest"].card(), "Light Vest\n5-8 PDEF\n5-10% EVA\n"
                         "Requires: 25 DEX, Level: 1")
        self.assertEqual(by["Worn-Out Robe"].card(), "Worn-Out Robe\n10-20 MDEF\n10-15 MATK\n"
                         "Requires: 25 INT, Level: 1")

    def test_dex_armors_and_robes(self):
        from rpg.base_items import BASE_ITEMS
        by = dict((b.name, b) for b in BASE_ITEMS)
        self.assertEqual(by["Scout's Garb"].card(), "Scout's Garb\n6-10 PDEF\n2-3 Initiative\n"
                         "Requires: 45 DEX, Level: 18")
        garb = by["Enchanted Nimble Garb"].create(1, "normal", rng=Fixed())
        self.assertEqual(garb.inherent, {"magical_defense": 15})
        self.assertEqual(garb.implicits, {"evasion": 10, "movement": 1})
        robes = by["Student Robes"].create(1, "normal", rng=Fixed())
        self.assertEqual(robes.implicits, {"magical_damage_percent": 5, "magical_damage": 10})
        self.assertEqual(by["Top Student Robes"].requirements_for(1), {"INT": 150})
        self.assertEqual(len([b for b in BASE_ITEMS if b.slot == "body_armor"]), 20)

    def test_hybrid_plates(self):
        from rpg.base_items import BASE_ITEMS
        by = dict((b.name, b) for b in BASE_ITEMS)
        self.assertEqual(by["Ianium Plate"].card(), "Ianium Plate\n10-15 PDEF/MDEF\n1-2 LUK\n"
                         "Requires: 20 STR, 20 INT, Level: 1")
        plate = by["Disanium-Reinforced Mythril-Ianium Alloy Plate"].create(
            1, "normal", rng=Fixed())
        self.assertEqual(plate.inherent, {"physical_defense": 72, "magical_defense": 72})
        self.assertEqual(plate.implicits, {"LUK": 15, "VIT": 20, "AGI": 8})

    def test_pants(self):
        from rpg.base_items import BASE_ITEMS
        by = dict((b.name, b) for b in BASE_ITEMS)
        self.assertEqual(len([b for b in BASE_ITEMS if b.slot == "pants"]), 15)
        layered = by["Layered Pants"].create(1, "normal", rng=Fixed())
        self.assertEqual(layered.implicits, {"physical_defense_percent": 3, "AGI": -3})
        self.assertEqual(by["Layered Steel Pants"].card(), "Layered Steel Pants\n35-45 PDEF\n"
                         "-1 Movement, 4-5% PDEF (Global)\nRequires: 120 STR, Level: 38")

    def test_helmets(self):
        from rpg.base_items import BASE_ITEMS
        by = dict((b.name, b) for b in BASE_ITEMS)
        self.assertEqual(len([b for b in BASE_ITEMS if b.slot == "helmet"]), 15)
        self.assertEqual(by["Hat"].card(), "Hat\n1-3 PDEF\n1-2 LUK\nRequires: 5 DEX, Level: 1")
        helm = by["Fortima Alloy Helmet"].create(1, "normal", rng=Fixed())
        self.assertEqual(helm.implicits, {"VIT": 80, "movement": -1,
                                          "physical_defense_percent": 10})
        self.assertEqual(helm.level_requirement, 60)

    def test_gloves(self):
        from rpg.base_items import BASE_ITEMS
        from rpg.skills import SKILLS, gear_skill_boost
        by = dict((b.name, b) for b in BASE_ITEMS)
        self.assertEqual(len([b for b in BASE_ITEMS if b.slot == "gloves"]), 17)
        sama = by["Sama's Gloves"]
        self.assertEqual(sama.card(), "Sama's Gloves\n5-10 PDEF\n"
                         "0-6 Extra Attack, 0-4 Extra Attack\nRequires: 150 DEX, Level: 48")
        self.assertEqual(sama.create(1, "normal", rng=Fixed()).implicits, {"extra_attack": 10})
        rolls = set(sama.roll_implicit(1, random.Random(i))["extra_attack"] for i in range(300))
        self.assertEqual(rolls, set(range(11)))
        grip = by["Caera's Grip"].create(1, "normal", rng=Fixed())
        self.assertEqual(grip.effects("finisher"), [5])
        self.assertEqual(by["Shatterer's Gloves"].create(1, "normal", rng=Fixed())
                         .effects("shatter"), [30])
        spell = [k for k in SKILLS.values() if k.category == "spell"][0]
        self.assertEqual(gear_skill_boost(spell, {"skill_damage_percent": 40}), 40)

    def test_boots_movement_by_item_level(self):
        from rpg.base_items import boots_movement
        self.assertEqual([boots_movement(n) for n in (1, 4, 5, 9, 10, 15)], [1, 1, 2, 2, 3, 4])
        boots = BaseItem("Test Boots", "boots", implicit={"evasion": {1: (1, 2)}})
        for rarity in ("normal", "legendary"):
            self.assertEqual(boots.create(5, rarity, rng=Fixed()).inherent, {"movement": 2})
        self.assertTrue(boots.card().startswith("Test Boots\nMovement (by item level)\n"))
        with self.assertRaises(ValueError):
            BaseItem("Bad", "boots", inherent={"movement": (1, 2)})

    def test_boots(self):
        from rpg.base_items import BASE_ITEMS
        by = dict((b.name, b) for b in BASE_ITEMS)
        self.assertEqual(len([b for b in BASE_ITEMS if b.slot == "boots"]), 16)
        self.assertEqual(by["Curia's Shoes"].card(), "Curia's Shoes\nMovement (by item level)\n"
                         "+2 Movement, -20-25% PDEF/MDEF (Global)\n"
                         "Requires: 70 DEX, 70 INT, Level: 35")
        greaves = by["Disanium Greaves"].create(5, "legendary", rng=Fixed())
        self.assertEqual(greaves.inherent, {"movement": 2})
        self.assertEqual(greaves.implicits, {"physical_defense": 35, "magical_defense": 35,
                                             "AGI": 30})
        earth = by["Caera's Earth"].create(1, "normal", rng=Fixed())
        self.assertEqual(earth.total_stat_bonuses()["movement"], 1 - 3)

    def test_rings(self):
        from rpg.base_items import BASE_ITEMS
        from rpg.character import Character
        by = dict((b.name, b) for b in BASE_ITEMS)
        self.assertEqual(len([b for b in BASE_ITEMS if b.slot == "ring"]), 51)
        ivan = by["Old Ivan's Ring"].create(1, "normal", rng=Fixed())
        self.assertEqual(ivan.implicits, {"exp": 60, "gold": 60})
        c = Character("A")
        c.equip(by["Ring of Weapon Mastery"].create(1, "normal", rng=Fixed()))
        c.equip(by["Ring of Elemental Mastery"].create(1, "normal", rng=Fixed()), slot="ring_2")
        self.assertEqual(c.mastery_exp_with_bonus("axe", 100), 140)
        self.assertEqual(c.mastery_exp_with_bonus("fire magic", 100), 140)
        self.assertEqual(c.mastery_exp_with_bonus("healing magic", 100), 100)
        replica = by["Demon Lord's Ring(Replica)"].create(1, "normal", rng=Fixed())
        self.assertEqual(replica.implicits["lords_presence"], 1)
        c2 = Character("B", attributes={"STR": 10, "INT": 0, "DEX": 0, "VIT": 0,
                                        "AGI": 0, "LUK": 0})
        c2.equip(by["Disanium-Mythril-Ianium-Fortima-Junassi-Nikalium-Vantanium "
                    "7-Way-Alloy Masterpiece Ring"].create(1, "normal", rng=Fixed()))
        self.assertEqual(c2.total_attributes()["STR"], 90)
        self.assertEqual(c2.total_attributes()["LUK"], 80)
        self.assertEqual(by["Nikalium Ring"].card().split("\n")[1], "-1-2 MP Cost, -5-10% MP Cost")
        from rpg.base_items import DUNGEON_REWARD_CHEST_POOL, bases_for
        for name in DUNGEON_REWARD_CHEST_POOL:
            self.assertFalse(by[name].in_bundles)
            self.assertNotIn(by[name], bases_for("ring"))
        self.assertEqual(by["Caera's Ring"].card(), "Caera's Ring\nVengeance Parry\n"
                         "Requires: 180 DEX, 100 STR, Level: 70")

    def test_all_attributes_amulet(self):
        from rpg.base_items import BASE_ITEMS
        from rpg.character import Character
        from rpg.enhancement import Purse, enhance
        base = [b for b in BASE_ITEMS if b.name == "7 Colored Amulet"][0]
        self.assertEqual(base.card(), "7 Colored Amulet\n10-16 ALL Attributes\n5-10% Damage\n"
                         "Requires: Level: 28")
        amulet = base.create(1, "normal", rng=Fixed())
        c = Character("A")
        c.equip(amulet)
        self.assertEqual(set(c.total_attributes().values()), {16})
        enhance(amulet, "buff", Purse(gold=10 ** 9, enhancement_crystals=10 ** 6), Fixed())
        self.assertEqual(set(c.total_attributes().values()), {17})      # one buff (12% of 16), all 6

    def test_playtest_1_rule(self):
        """Level 61-69: drops as if Level 60 (equip needs the real Level);
        70+: Dungeon Reward Chest, never from Bundles."""
        from rpg.base_items import BASE_ITEMS, DUNGEON_REWARD_CHEST_POOL, bases_for
        by = dict((b.name, b) for b in BASE_ITEMS)
        for name, real in (("Number 1 Belt", 65), ("Caera's Bloody Trinket", 66),
                           ("Ghastly Amulet", 67)):
            base = by[name]
            self.assertEqual((base.level, base.bundle_level), (real, 60))
            self.assertIn(base, bases_for(base.kind, 50))           # drops on floors 99-100
            self.assertEqual(base.create(1, "normal", rng=Fixed()).level_requirement, real)
        for b in BASE_ITEMS:
            if b.level >= 70:
                self.assertFalse(b.in_bundles, b.name)
                self.assertEqual(b.name in DUNGEON_REWARD_CHEST_POOL,
                                 b.name != "Demon Lord's Ring(Replica)")
        self.assertIn("Caera's Ring", DUNGEON_REWARD_CHEST_POOL)

    def test_weapon_amulets(self):
        from rpg.base_items import BASE_ITEMS
        from rpg.character import Character
        from rpg.equipment import Weapon
        by = dict((b.name, b) for b in BASE_ITEMS)
        self.assertEqual(len([b for b in BASE_ITEMS if b.kind == "amulet"]), 30)
        c = Character("A", attributes={"STR": 200, "INT": 0, "DEX": 200, "VIT": 0,
                                       "AGI": 0, "LUK": 0})
        c.equip(Weapon("Sword", "sword", attack=10, cleave=1))
        c.equip(by["Sword Amulet"].create(1, "normal", rng=Fixed()))
        self.assertEqual(c.cleave(), 2)                     # sword 1 + amulet 1
        self.assertFalse(by["Transcendant Mage Amulet"].in_bundles)

    def test_suppression(self):
        from rpg.damage import hit_ticks
        atk = {"physical_damage": 100, "magical_damage": 100}
        plain = {"physical_defense": 0, "magical_defense": 0}
        left = dict(plain, suppressed="magical")         # Left-Side of the World
        self.assertEqual(sum(hit_ticks(atk, left, "magical")), 0)
        self.assertEqual(sum(hit_ticks(atk, left, "physical")),
                         sum(hit_ticks(atk, plain, "physical")) * 3)   # 200% more

    def test_all_equipping(self):
        from rpg.base_items import BASE_ITEMS
        from rpg.character import Character
        by = dict((b.name, b) for b in BASE_ITEMS)
        c = Character("A", level=100)
        c.equip(by["Crushing Axe"].create(1, "normal", rng=Fixed()))       # 200 STR
        self.assertIn("weapon", c.unmet_requirements())
        c.equip(by["Empty Headed"].create(1, "normal", rng=Fixed()))
        self.assertEqual(c.unmet_requirements(), {})
        low = Character("B", level=10)
        low.equip(by["Empty Headed"].create(1, "normal", rng=Fixed()))
        self.assertIn("amulet", low.unmet_requirements())                  # Level still counts

    def test_item_only_percent_pdef_implicit(self):
        """A +% PDEF implicit without "Global" buffs only its own inherent,
        like the +% PDEF mod (none of the designer's bases use it yet)."""
        from rpg.base_items import BASE_ITEMS
        base = [b for b in BASE_ITEMS if b.name == "Layered Steel Pants"][0]
        pants = base.create(1, "normal", rng=Fixed())
        pants.inherent = {"physical_defense": 40}
        pants.implicits = {"movement": -1, "item_physical_defense_percent": 5}
        self.assertEqual(pants.total_inherent(), {"physical_defense": 42})
        bonuses = pants.total_stat_bonuses()
        self.assertEqual(bonuses["physical_defense"], 42)
        self.assertNotIn("item_physical_defense_percent", bonuses)
        self.assertEqual(bonuses["movement"], -1)

    def test_the_five_weapons(self):
        from rpg.base_items import BASE_ITEMS, item_card
        by = dict((b.name, b) for b in BASE_ITEMS)
        gs = by["Greatsword"].create(1, "normal", rng=Fixed())
        self.assertEqual((gs.attack, gs.cleave, gs.level_requirement), (90, 4, 45))
        self.assertEqual(gs.total_stat_bonuses()["extra_attack"], -5)
        bow = by["Bardainn's Bow"].create(1, "normal", rng=Fixed())
        self.assertEqual((bow.damage_type, bow.total_stat_bonuses()["mp"]), ("magical", 120))
        spear = by["Shining Spear"].create(1, "normal", rng=Fixed())
        self.assertEqual(spear.requirements, {"DEX": 70, "STR": 70})
        self.assertEqual(spear.total_stat_bonuses()["crit_rate"], 20)
        self.assertEqual(spear.level_requirement, 56)
        self.assertEqual(len([b for b in BASE_ITEMS if b.slot == "weapon:spear"]), 10)
        axe = by["Crushing Axe"].create(1, "normal", rng=Fixed())
        self.assertEqual(axe.effects("armor_break"), [60])
        self.assertEqual(len([b for b in BASE_ITEMS if b.slot == "weapon:axe"]), 10)
        staff = by["Soaring Staff"].create(1, "normal", rng=Fixed())
        self.assertEqual((staff.element, staff.innate_spell), ("wind", "Soar"))
        self.assertEqual(by["Greatsword"].card(),
                         "Greatsword\n70-90 PATK\n2-4 Cleave, -5-10 Extra Attack\n"
                         "Requires: 150 STR, Level: 45")
        self.assertIn("Innate Spell: Soar", item_card(staff))
        wooden = by["Wooden Staff"]
        self.assertIn("Element: Random", wooden.card())
        import random as _random
        rolled = set(wooden.create(1, "normal", rng=_random.Random(s)).element for s in range(40))
        self.assertEqual(rolled, {"fire", "wind", "water", "earth"})
        self.assertEqual(wooden.create(1, "normal").innate_spell, None)
        from rpg.base_items import BaseItem, RANDOM_ELEMENT
        with self.assertRaises(ValueError):        # Random: no innate
            BaseItem("S", "weapon:staff", extra={"element": RANDOM_ELEMENT, "innate_spell": "Soar"})
        with self.assertRaises(ValueError):        # its own element: one innate
            BaseItem("S", "weapon:staff", extra={"element": "wind"})
        swords = [b for b in BASE_ITEMS if b.slot == "weapon:sword"]
        self.assertEqual(len(swords), 10)
        self.assertFalse(by["Sword of the Hero(Replica)"].in_bundles)     # Lv 85: chest
        self.assertEqual(by["Rieva's Cursed Sword"].bundle_level, 60)
        cursed = by["Rieva's Cursed Sword"].create(1, "normal")
        self.assertEqual(sorted(cursed.effects("poison") + cursed.effects("shatter")
                                + cursed.effects("armor_break")) != [], True)
        self.assertIn("50-60 MATK", by["Bardainn's Bow"].card())
        self.assertEqual(len([b for b in BASE_ITEMS if b.slot == "weapon:bow"]), 10)
        self.assertIn("75-80 PATK/MATK", by["Sama's Bow"].card())
        self.assertEqual(by["Sama's Bow"].create(1, "normal").damage_type, "both")



class GlobalDefensePercentTest(unittest.TestCase):
    def test_plate_armor(self):
        from rpg.base_items import BASE_ITEMS
        from rpg.character import Character
        base = [b for b in BASE_ITEMS if b.name == "Plate Armor"][0]
        self.assertEqual(base.card(), "Plate Armor\n45-55 PDEF\n3-4% PDEF (Global)\n"
                         "Requires: 45 STR, Level: 10")
        armor = base.create(1, "normal", rng=random.Random(1))
        armor.inherent = {"physical_defense": 50}
        armor.implicits = {"physical_defense_percent": 4}
        c = Character("A")
        before = c.stats()["physical_defense"]
        c.equip(Equipment("Belt", "belt", inherent={"physical_defense": 50}))
        c.equip(armor)
        # Global: 4% of the whole PDEF (belt included), not only the armor's
        self.assertEqual(c.stats()["physical_defense"], (before + 100) * 104 // 100)


    def test_spiky_plate_and_the_vests(self):
        from rpg.base_items import BASE_ITEMS
        by = dict((b.name, b) for b in BASE_ITEMS)
        self.assertEqual(by["Spiky Plate"].card(), "Spiky Plate\n25-35 PDEF\n4-8% PATK\n"
                         "Requires: 60 STR, 20 DEX, Level: 15")
        vest = by["Bramble Vest"].create(1, "normal", rng=random.Random(1))
        self.assertEqual(vest.effects("thorns"), [8])
        self.assertEqual(by["Thorny Vest"].level, 22)


class BowAttackTagTest(unittest.TestCase):
    def test_every_bow_is_tagged(self):
        from rpg.base_items import BASE_ITEMS
        tags = dict((base.name, base.create(base.level, "normal").attack_tag)
                    for base in BASE_ITEMS if base.slot == "weapon:bow")
        self.assertEqual(tags, {
            "Wooden Bow": "P", "Junassi Bow": "P", "Disanium Bow": "P", "Vantanium Bow": "P",
            "Fortima Alloy Shooter": "P", "Silverbark Bow": "M", "Black Hail Bow": "M",
            "Bardainn's Bow": "M", "Star Shooter": "M", "Sama's Bow": "P/M"})


class SamasBowSkillTest(unittest.TestCase):
    def test_bow_arts_deal_both(self):
        from rpg.base_items import BASE_ITEMS
        from rpg.skills import Skill, WEAPON_ART, skill_ticks
        bow = [b for b in BASE_ITEMS if b.name == "Sama's Bow"][0].create(85, "normal")
        art = Skill("Test Shot", WEAPON_ART, mp_cost=0, weapon_type="bow",
                    description="", damage_type="physical", damage_percent=110)
        me = {"physical_damage": 200, "magical_damage": 100}
        foe = {"physical_defense": 20, "magical_defense": 30}
        self.assertEqual(skill_ticks(art, me, foe, bow), [200, 80])      # 220 - 20, 110 - 30
        self.assertEqual(bow.damage_type, "both")


if __name__ == "__main__":
    unittest.main()


class AreaLevelTest(unittest.TestCase):
    def test_half_the_floor(self):
        from rpg.dungeon import area_level
        self.assertEqual([area_level(f) for f in (1, 2, 3, 60, 100)], [1, 1, 2, 30, 50])

    def test_bundle_gets_the_area_level(self):
        from rpg.loot import roll_bundle
        self.assertEqual(roll_bundle(80, 1, rng=random.Random(1)).level, 40)

    def test_only_bases_within_10_levels(self):
        low = BaseItem("Low Plate", "body_armor", inherent={"physical_defense": (1, 2)}, level=1)
        mid = BaseItem("Mid Plate", "body_armor", inherent={"physical_defense": (5, 6)}, level=30)
        rng = random.Random(3)
        names = set(Bundle("normal", 1, "armor", level=25).open(rng, bases=[low, mid]).name
                    for _ in range(30))
        self.assertEqual(names, {"Mid Plate"})
        names = set(Bundle("normal", 1, "armor", level=11).open(rng, bases=[low, mid]).name
                    for _ in range(30))
        self.assertEqual(names, {"Low Plate"})

    def test_slot_with_nothing_in_window_tries_another(self):
        cap = BaseItem("Cap", "helmet", inherent={"physical_defense": (1, 2)}, level=40)
        low = BaseItem("Low Plate", "body_armor", inherent={"physical_defense": (1, 2)}, level=1)
        rng = random.Random(5)
        for _ in range(30):
            self.assertEqual(Bundle("normal", 1, "armor", level=40)
                             .open(rng, bases=[cap, low]).name, "Cap")

    def test_nothing_at_all_falls_back_to_the_nearest(self):
        low = BaseItem("Low Plate", "body_armor", inherent={"physical_defense": (1, 2)}, level=1)
        mid = BaseItem("Mid Plate", "body_armor", inherent={"physical_defense": (5, 6)}, level=30)
        item = Bundle("normal", 1, "armor", level=50).open(random.Random(1), bases=[low, mid])
        self.assertEqual(item.name, "Mid Plate")


class RingTest(unittest.TestCase):
    def ring(self, name):
        from rpg.base_items import BASE_ITEMS
        return [b for b in BASE_ITEMS if b.name == name][0].create(1, "normal", rng=Fixed())

    def test_rings_have_no_inherent(self):
        ring = self.ring("Nimble Ring")
        self.assertEqual(ring.inherent, {})
        self.assertEqual(ring.total_stat_bonuses()["movement"], 1)
        self.assertEqual(ring.level_requirement, 19)

    def test_percent_attribute(self):
        from rpg.character import Character
        c = Character("A", attributes={"STR": 50})
        c.equip(Equipment("Belt", "belt", attribute_bonuses={"STR": 10}))
        c.equip(self.ring("Ring of Strength"))
        self.assertEqual(c.total_attributes()["STR"], 66)        # (50 + 10) x 110%
        c.equip(self.ring("Ring of Strength"), slot="ring_2")
        self.assertEqual(c.total_attributes()["STR"], 72)        # +20%

    def test_card(self):
        from rpg.base_items import BASE_ITEMS
        ring = [b for b in BASE_ITEMS if b.name == "Ring of Strength"][0]
        self.assertEqual(ring.card(), "Ring of Strength\n8-10% STR\n"
                         "Requires: 60 STR, 40 INT, Level: 21")


class SwiftnessTest(unittest.TestCase):
    def test_flat_eva(self):
        from rpg.base_items import BASE_ITEMS
        base = [b for b in BASE_ITEMS if b.name == "Ring of Swiftness"][0]
        ring = base.create(1, "normal", rng=Fixed())
        self.assertEqual(ring.total_stat_bonuses(), {"evasion": 15})
        self.assertEqual(ring.level_requirement, 25)
        self.assertEqual(base.card(), "Ring of Swiftness\n13-15% EVA\nRequires: 90 DEX, Level: 25")


class StarterAmuletTest(unittest.TestCase):
    def test_series(self):
        from rpg.base_items import BASE_ITEMS
        amulets = dict((b.name, b) for b in BASE_ITEMS
                       if b.kind == "amulet" and b.level == 1)
        self.assertEqual(len(amulets), 6)
        glass = amulets["Glass Amulet"].create(1, "normal", rng=Fixed())
        self.assertEqual(glass.total_attribute_bonuses(), {"AGI": 10, "VIT": -1})
        self.assertEqual((glass.requirements, glass.level_requirement), ({}, 1))
        self.assertEqual(amulets["Red Amulet"].card(),
                         "Red Amulet\n7-10 STR\n-1-2 INT\nRequires: Level: 1")


class BeltTest(unittest.TestCase):
    def test_belts(self):
        from rpg.base_items import BASE_ITEMS
        by = dict((b.name, b) for b in BASE_ITEMS)
        belt = by["Belt of Strength"].create(1, "normal", rng=Fixed())
        self.assertEqual(belt.inherent, {"VIT": 15})          # belts: any one inherent
        self.assertEqual(belt.implicits, {"STR": 50, "STR_percent": 5})
        from rpg.character import Character
        c = Character("A", attributes={"STR": 100})
        c.equip(belt)
        self.assertEqual(c.total_attributes()["STR"], 157)          # (100 + 50) x 105%
        one = by["Number 1 Belt"].create(5, "legendary", rng=Fixed())
        self.assertEqual(one.inherent, {"magical_defense": 1})
        self.assertEqual(one.total_stat_bonuses()["attacks_per_turn"], 1)
        from rpg.enhancement import Purse, buff_stats, can_enhance, enhance, max_enhancement
        self.assertEqual(buff_stats(belt), ())                       # belts: no buff steps
        with self.assertRaises(ValueError):
            enhance(belt, "buff", Purse(gold=10 ** 9, enhancement_crystals=10 ** 6), Fixed())
        self.assertEqual(len([b for b in BASE_ITEMS if b.kind == "belt"]), 18)
        self.assertEqual(len([b for b in BASE_ITEMS if b.slot == "subweapon:orb"]), 8)
        self.assertEqual(by["Rainbow Kaleidoscope"].card(), "Rainbow Kaleidoscope\n160-200 MP\n"
                         "-10-15 MDEF\n30-50 ALL Attributes\nRequires: 190 INT, Level: 58")
        for _ in range(20):             # a negative inherent stays fixed (-15 to -10)
            orb = by["Rainbow Kaleidoscope"].create(5, "legendary")
            self.assertIn(orb.total_stat_bonuses()["magical_defense"], range(-15, -9))
        self.assertEqual(by["The White Flash"].requirements_for(1), {"INT": 160, "DEX": 60})
        mark = by["Mark of Aggression (Trace) I"]
        self.assertEqual(mark.card(), "Mark of Aggression (Trace) I\n5 Stacks, +1 PATK, +1 PDEF\n"
                         "1-5 VIT\nRequires: Level: 1")
        made = mark.create(5, "legendary")        # Legendary: +1 max stack
        self.assertEqual((made.mark_type, made.mark_cap, made.mark_bonus),
                         ("aggression", 6, {"physical_damage": 1, "physical_defense": 1}))
        self.assertEqual(mark.create(5, "epic").mark_cap, 5)
        self.assertEqual(len([b for b in BASE_ITEMS if b.extra.get("mark_type") == "aggression"]), 8)
        self.assertEqual(by["Mark of Aggression (Durability)"].card(),
                         "Mark of Aggression (Durability)\n5 Stacks, +2 PATK, +7 PDEF\n"
                         "15-20 VIT, 3-5% PDEF (Global)\nRequires: Level: 50")
        self.assertEqual(len([b for b in BASE_ITEMS if b.extra.get("mark_type") == "turtle"]), 8)
        self.assertEqual(by["Mark of the Turtle (Unmoving)"].card(),
                         "Mark of the Turtle (Unmoving)\n10 Stacks, +2 PDEF, +2 MDEF\n"
                         "30-40 VIT\nRequires: Level: 50")
        self.assertEqual(by["Mark of the Turtle (Quick)"].create(1, "legendary").mark_cap, 4)
        self.assertEqual(len([b for b in BASE_ITEMS if b.extra.get("mark_type") == "nimble"]), 8)
        self.assertEqual(by["Mark of the Nimble (Movement)"].card(),
                         "Mark of the Nimble (Movement)\n+4 Movement, -90 PDEF, -90 MDEF\n"
                         "40-60 AGI\nRequires: Level: 58")
        nimble = by["Mark of the Nimble (Movement)"].create(5, "legendary")
        self.assertIsNone(nimble.mark_cap)                   # no stacks, no Legendary stack
        self.assertEqual(nimble.mark_bonus, {"movement": 5, "physical_defense": -90,
                                             "magical_defense": -90})
        self.assertEqual(len([b for b in BASE_ITEMS if b.slot == "subweapon:quiver"]), 10)
        self.assertEqual(by["Sama's Quiver"].card(), "Sama's Quiver\n10-15 ATK to Bow\n"
                         "+1 Barrage Gain, +4 Barrage Cap, +1 Barrage Save\n"
                         "Requires: 120 DEX, Level: 56")
        self.assertEqual(by["Blazing Quiver"].create(1, "normal").element, "fire")
        from rpg.character import Character
        from rpg.equipment import Weapon
        c = Character("A")
        c.equip(Weapon("Bow", "bow", attack=10))
        before = c.barrage()
        c.equipment["subweapon"] = by["Sama's Quiver"].create(1, "normal")
        after = c.barrage()
        self.assertEqual((after[0] - before[0], after[1] - before[1], after[2] - before[2]),
                         (1, 4, 1))
        daggers = [b for b in BASE_ITEMS if b.slot == "subweapon:dagger"]
        self.assertEqual(len(daggers), 8)
        self.assertEqual(by["Vantanium Dagger"].card(), "Vantanium Dagger\n50-65 PATK\n"
                         "24-30 VIT/AGI/LUK\nRequires: 110 STR/DEX, Level: 46")
        self.assertEqual(by["Fortima Alloy Dagger"].requirements_for(1), {"STR": 130})
        dagger = by["Disanium Dagger"].create(31, "normal")
        self.assertEqual(dagger.subweapon_type, "dagger")
        self.assertIn("VIT", dagger.implicits)
        self.assertIn("AGI", dagger.implicits)
        self.assertEqual(by["Witch Doctor's Belt"].card(), "Witch Doctor's Belt\n10-15 INT/DEX\n"
                         "10-20 Poison\nRequires: 50 STR, 80 DEX, Level: 38")
        piercer = by["Piercer Belt"].create(1, "normal", rng=Fixed())
        self.assertEqual((piercer.effects("armor_break"), piercer.effects("shatter")), ([25], [25]))
        over = by["Over-Capacity Belt"].create(1, "normal", rng=Fixed())
        self.assertEqual(over.inherent, {"movement": -2})
        self.assertEqual((max_enhancement(over), max_enhancement(belt)), (200, 50))
        over.enhancement = 199
        self.assertTrue(can_enhance(over))
        self.assertFalse(by["Over-Capacity Belt"].in_bundles)        # Lv 95: the chest
        self.assertEqual(by["Number 1 Belt"].card(), "Number 1 Belt\n+1 MDEF\n"
                         "+1 Attacks per turn\nRequires: 111 STR, 111 DEX, 111 INT, Level: 65")
