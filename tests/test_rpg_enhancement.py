import random
import unittest

from tests.example_items import create_item
from rpg.character import Character
from rpg.enhancement import (MAX_ENHANCEMENT, MOD_POOL, MOD_RARITY_WEIGHTS, PATK_RANGES,
                             PoolMod, Purse, boots_steps_per_movement, roll_mod,
                             shifted_ranges,
                             buff_range, buff_stats, buff_steps_taken, enhance,
                             enhancement_cost, item_level_for, reforge,
                             polish_mod, remove_mod, transcend, upgrade_mod)
from rpg.equipment import (Equipment, Modifier, Subweapon, Weapon, item_from_dict,
                           max_mod_rarity)


def per_level(low, high):
    """Old-style draft table: (low, high) x item level, every rarity."""
    return shifted_ranges([(low * n, high * n) for n in range(1, 6)], step=0)


def rich():
    return Purse(gold=10 ** 9, enhancement_crystals=10 ** 6, reforging_crystals=100,
                 removal_crystals=100, transcendence_crystals=100, upgrade_crystals=100,
                 polishing_crystals=100)


class ItemLevelTest(unittest.TestCase):
    def test_floor_sections_times_difficulty(self):
        self.assertEqual([item_level_for(f, 1) for f in (1, 20, 21, 40, 41, 81, 100)],
                         [1, 1, 2, 2, 3, 5, 5])
        self.assertEqual(item_level_for(55, 2), 6)

    def test_saved_and_hidden_default(self):
        helm = Equipment("Helm", "helmet", item_level=3)
        self.assertEqual(item_from_dict(helm.to_dict()).item_level, 3)
        self.assertEqual(Equipment("Cap", "helmet").item_level, 1)


class ModLevelTest(unittest.TestCase):
    def test_new_mod_is_level_1_and_improving_adds_1(self):
        spear = Weapon("Bone Spear", "spear", {"STR": 45, "INT": 15}, attack=34)
        spear.enhance_with_mod({"stat": "extra_attack", "value": 1})
        self.assertEqual(spear.mods[0].level, 1)
        spear.enhance_with_mod({"stat": "extra_attack", "value": 1})
        self.assertEqual((spear.mods[0].value, spear.mods[0].level), (2, 2))

    def test_reference_items(self):
        self.assertEqual(create_item("Bone Spear+2").mods[0].level, 2)
        dagger = create_item("Mythril Dagger+3")
        self.assertEqual([m.level for m in dagger.mods if m], [2, 1])

    def test_saved(self):
        m = Modifier("STR", 5, level=3)
        self.assertEqual(Modifier.from_dict(m.to_dict()).level, 3)


class CostTest(unittest.TestCase):
    def test_only_plus_n_sets_the_cost(self):
        for rarity in ("normal", "rare", "epic", "legendary"):
            sword = Weapon("A", "sword", attack=10, rarity=rarity, item_level=5)
            costs = []
            for _ in range(3):
                costs.append(enhancement_cost(sword))
                sword.enhance_attack(1)
            self.assertEqual(costs, [(500, 1), (1000, 2), (1600, 2)])

    def test_cost_rises_from_half_to_full_at_25(self):
        sword, costs = Weapon("A", "sword", attack=10), {}
        for n in range(1, 51):
            costs[n] = enhancement_cost(sword)
            sword.enhance_attack(1)
        self.assertEqual((costs[10], costs[24], costs[25], costs[26], costs[50]),
                         ((6900, 7), (23500, 24), (25000, 25), (26000, 26), (50000, 50)))
        self.assertEqual([sum(c[i] for n, c in costs.items() if n <= 25) for i in (0, 1)],
                         [271000, 281])

    def test_paid_from_purse(self):
        sword = Weapon("A", "sword", attack=10)
        gold, crystals = enhancement_cost(sword)
        purse = Purse(gold=gold, enhancement_crystals=crystals)
        enhance(sword, "buff", purse, random.Random(1))
        self.assertEqual((purse.gold, purse.enhancement_crystals), (0, 0))

    def test_cant_pay_changes_nothing(self):
        sword = Weapon("A", "sword", attack=10)
        with self.assertRaises(ValueError):
            enhance(sword, "buff", Purse(gold=10 ** 6), random.Random(1))
        self.assertEqual((sword.enhancement, sword.attack), (0, 10))


class BuffTest(unittest.TestCase):
    def test_weapon_attack_rolls_the_same_range_each_step(self):
        sword = Weapon("A", "sword", attack=10, item_level=3, rarity="rare")
        low, high = buff_range(sword, "attack")
        rng, purse = random.Random(2), rich()
        for _ in range(10):
            before = sword.attack
            enhance(sword, "buff", purse, rng)
            self.assertTrue(low <= sword.attack - before <= high)
        self.assertEqual(sword.enhancement, 10)
        self.assertEqual(sword.display_name, "A+10")

    def test_buff_is_12_to_15_percent_of_an_inherent_reroll(self):
        from rpg.base_items import BASE_ITEMS
        base = [b for b in BASE_ITEMS if b.name == "Greatsword"][0]     # 70-90 PATK
        for rarity, pct in (("normal", 12), ("rare", 13), ("epic", 14), ("legendary", 15)):
            sword = base.create(5, rarity)
            self.assertEqual(buff_range(sword, "attack"), (70 * pct // 100, 90 * pct // 100))
        # By hand (no base item): its own base value; at least 1.
        self.assertEqual(buff_range(Weapon("A", "sword", attack=100), "attack"), (12, 12))
        self.assertEqual(buff_range(Weapon("A", "sword", attack=1), "attack"), (1, 1))

    def test_armor_buffs_its_inherent_not_its_implicit(self):
        robe = Equipment("Robe", "body_armor", inherent={"magical_defense": 20},
                         implicits={"evasion": 3})
        self.assertEqual(buff_stats(robe), ("magical_defense",))
        self.assertEqual(buff_stats(Equipment("Ring", "ring", implicits={"exp": 5})), ())
        amounts = enhance(robe, "buff", rich(), random.Random(3))
        self.assertEqual(list(amounts), ["magical_defense"])
        self.assertEqual(robe.total_stat_bonuses()["magical_defense"],
                         20 + amounts["magical_defense"])

    def test_boots_gain_1_movement_every_few_steps(self):
        boots = Equipment("Boots", "boots", stat_bonuses={"movement": 1})
        every = boots_steps_per_movement(boots)
        purse = rich()
        for _ in range(every - 1):
            self.assertEqual(enhance(boots, "buff", purse), {})
        self.assertEqual(enhance(boots, "buff", purse), {"movement": 1})
        c = Character("A")
        base = c.stats()["movement"]
        c.equip(boots)
        self.assertEqual(c.stats()["movement"], base + 2)

    def test_marks_gain_a_stack_every_12_buff_steps(self):
        from rpg.equipment import Subweapon
        mark = Subweapon("M", "mark", mark_type="aggression",
                         mark_bonus={"physical_damage": 1, "physical_defense": 1})
        nimble = Subweapon("N", "mark", mark_type="nimble",
                           mark_bonus={"movement": 1, "physical_defense": -20})
        purse = rich()
        for _ in range(24):
            enhance(mark, "buff", purse)
            enhance(nimble, "buff", purse)
        self.assertEqual(mark.mark_cap, 5 + 2)
        self.assertEqual(mark.enhancement_stats, {"physical_damage": 24, "physical_defense": 24})
        self.assertIsNone(nimble.mark_cap)

    def test_boots_mod_steps_dont_count(self):
        boots = Equipment("Boots", "boots", stat_bonuses={"movement": 1},
                          mods=[{"stat": "STR", "value": 2, "level": 3}], enhancement=3)
        self.assertEqual(buff_steps_taken(boots), 0)

    def test_boots_every_10_buff_steps_any_rarity(self):
        for rarity in ("normal", "rare", "epic", "legendary"):
            for level in (1, 5, 25):
                boots = Equipment("Boots", "boots", rarity=rarity, item_level=level)
                self.assertEqual(boots_steps_per_movement(boots), 10)   # +5 at +50

    def test_armor_with_two_defenses_buffs_both(self):
        plate = Equipment("Plate", "body_armor",
                          inherent={"physical_defense": 20, "magical_defense": 10})
        amounts = enhance(plate, "buff", rich(), random.Random(3))
        self.assertEqual(sorted(amounts), ["magical_defense", "physical_defense"])
        self.assertEqual(plate.enhancement, 1)

    def test_saved(self):
        robe = Equipment("Robe", "body_armor", inherent={"magical_defense": 20},
                         implicits={"evasion": 3})
        enhance(robe, "buff", rich(), random.Random(3))
        again = item_from_dict(robe.to_dict())
        self.assertEqual(again.total_stat_bonuses(), robe.total_stat_bonuses())
        self.assertEqual(again.enhancement, 1)


class SubweaponBuffTest(unittest.TestCase):
    def test_dagger_atk(self):
        dagger = create_item("Mythril Dagger+3")
        amounts = enhance(dagger, "buff", rich(), random.Random(1))
        self.assertEqual(dagger.attack, 35 + amounts["attack"])
        self.assertEqual(dagger.display_name, "Mythril Dagger+4")
        again = item_from_dict(dagger.to_dict())
        self.assertEqual((again.attack, again.base_attack), (dagger.attack, 35))

    def test_quiver_atk_goes_to_the_bow(self):
        quiver = create_item("Leather Quiver+1")
        amounts = enhance(quiver, "buff", rich(), random.Random(1))
        self.assertEqual(quiver.bow_attack, 12 + amounts["attack"])
        c = Character("A")
        c.equip(create_item("Iron Sword"))
        c.equipment["weapon"] = Weapon("Bow", "bow", attack=10)
        c.equipment["subweapon"] = quiver
        self.assertEqual(c.weapon_attack_bonus(), quiver.bow_attack)
        self.assertEqual(item_from_dict(quiver.to_dict()).bow_attack, quiver.bow_attack)

    def test_orb_mp(self):
        orb = create_item("Glowing Orb+1")
        amounts = enhance(orb, "buff", rich(), random.Random(1))
        self.assertEqual(list(amounts), ["mp"])
        self.assertEqual(orb.total_stat_bonuses()["mp"], 250 + amounts["mp"])

    def test_aggression_and_turtle_get_one_stack_as_a_passive(self):
        for mark_type, bonus in (("aggression", {"physical_damage": 2, "physical_defense": 1}),
                                 ("turtle", {"magical_defense": 3, "physical_defense": 1})):
            mark = Subweapon("Mark", "mark", mark_type=mark_type, mark_bonus=bonus)
            amounts = enhance(mark, "buff", rich(), random.Random(1))
            self.assertEqual(amounts, bonus)
            stats = list(bonus)
            c = Character("A")
            before = c.stats()
            c.equipment["subweapon"] = mark          # 0 stacks: passive only
            after = c.stats()
            for stat in stats:
                self.assertEqual(after[stat] - before[stat], amounts[stat])

    def test_nimble_slowly_loses_its_downside(self):
        mark = create_item("Mark of The Nimble III")     # +3 Move, -50 PDEF, -50 MDEF
        rng, purse = random.Random(1), rich()
        enhance(mark, "buff", purse, rng)
        self.assertIn(mark.enhancement_stats["physical_defense"], (2, 3))   # 5% of 50
        while mark.enhancement < 20:
            enhance(mark, "buff", purse, rng)
        self.assertEqual(mark.enhancement_stats, {"physical_defense": 50,
                                                  "magical_defense": 50})  # 20 buffs: gone
        while mark.enhancement < 50:
            enhance(mark, "buff", purse, rng)
        self.assertEqual(mark.enhancement_stats["physical_defense"], 125)   # then +75
        c = Character("A")
        before = c.stats()
        c.equipment["subweapon"] = mark
        gain = mark.enhancement_stats["physical_defense"] - 50
        self.assertEqual(c.stats()["physical_defense"], before["physical_defense"] + gain)
        self.assertEqual(c.stats()["movement"], before["movement"] + 3)


class AccessoryImplicitTest(unittest.TestCase):
    def test_one_implicit_on_any_item(self):
        for key in ("exp", "gold", "loot", "STR", "LUK", "hp_percent", "mp_percent",
                    "damage_percent", "crit_rate"):
            Equipment("Ring", "ring", implicits={key: 5})
        Equipment("Helm", "helmet", implicits={"exp": 5})          # any item now
        Equipment("Boots", "boots", implicits={"extra_attack": 1})
        # one line can hold an upside and a downside
        Equipment("Ring", "ring", implicits={"exp": 5, "gold": -5})
        with self.assertRaises(ValueError):
            Equipment("Ring", "ring", implicits={"nonsense": 5})

    def test_attribute_counts_like_gear_attributes(self):
        c = Character("A")
        before = c.total_attributes().get("STR", 0)
        c.equip(Equipment("Belt", "belt", implicits={"STR": 10}))
        self.assertEqual(c.total_attributes()["STR"], before + 10)

    def test_hp_mp_percent(self):
        for key, stat in (("hp_percent", "hp"), ("mp_percent", "mp")):
            c = Character("A", attributes={"VIT": 20, "INT": 20})
            before = c.stats()[stat]
            c.equip(Equipment("Amulet", "amulet", implicits={key: 10}))
            self.assertEqual(c.stats()[stat], before * 110 // 100)

    def test_damage_percent_multiplies_the_attack_side(self):
        from rpg.damage import hit_damage
        c = Character("A", attributes={"STR": 20})
        sword = Weapon("Sword", "sword", attack=40)
        c.equip(sword)
        target = {"physical_defense": 10, "magical_defense": 0}
        plain = hit_damage(c.stats(), target, "physical", sword)
        c.equip(Equipment("Amulet", "amulet", implicits={"damage_percent": 50}))
        stats = c.stats()
        attack = stats["physical_damage"]           # holds the sword's 40
        self.assertEqual(hit_damage(stats, target, "physical", sword),
                         attack * 150 // 100 - 10)
        self.assertEqual(plain, attack - 10)

    def test_party_bonus_like_trials(self):
        c = Character("A")
        c.equip(Equipment("Ring", "ring", implicits={"gold": 10}))
        bonus = c.party_bonus()
        self.assertEqual((bonus["gold"], bonus["loot"]), (10, 0))
        self.assertEqual(set(bonus), {"gold", "loot", "lucky_roll"})

    def test_gold_is_party_exp_is_personal(self):
        c = Character("A")
        base_gold = c.party_bonus()["gold"]
        base_exp = c.personal_exp_bonus()
        c.equip(Equipment("Amulet", "amulet", rarity="epic", implicits={"exp": 5},
                          mods=[{"stat": "gold_gain", "value": 20, "rarity": "epic"},
                                {"stat": "exp_gain", "value": 30, "rarity": "epic"}]))
        self.assertEqual(c.party_bonus()["gold"], base_gold + 20)
        self.assertNotIn("exp", c.party_bonus())
        self.assertEqual(c.personal_exp_bonus(), base_exp + 35)
        self.assertEqual(c.character_exp_with_bonus(100), 100 + base_exp + 35)

    def test_amulet_buffs_its_attribute_inherent(self):
        amulet = Equipment("Amulet", "amulet", inherent={"DEX": 4}, implicits={"exp": 5},
                           item_level=2)
        amounts = enhance(amulet, "buff", rich(), random.Random(1))
        self.assertEqual(list(amounts), ["DEX"])
        self.assertEqual(amulet.total_attribute_bonuses(), {"DEX": 4 + amounts["DEX"]})
        self.assertEqual(amulet.total_implicits(), {"exp": 5})      # never buffed
        self.assertEqual(item_from_dict(amulet.to_dict()).total_attribute_bonuses(),
                         amulet.total_attribute_bonuses())

    def test_rings_have_nothing_to_buff(self):
        ring = Equipment("Ring", "ring", implicits={"gold": 5})
        with self.assertRaises(ValueError):
            enhance(ring, "buff", rich(), random.Random(1))

    def test_inherent_by_slot(self):
        Equipment("Robe", "body_armor", inherent={"physical_defense": 5, "magical_defense": 5})
        Equipment("Belt", "belt", inherent={"INT": 5, "DEX": 5})   # belts: anything
        with self.assertRaises(ValueError):          # rings: none
            Equipment("Ring", "ring", inherent={"physical_defense": 5})
        with self.assertRaises(ValueError):          # boots: Movement
            Equipment("Boots", "boots", inherent={"physical_defense": 5})
        with self.assertRaises(ValueError):          # amulets: one attribute
            Equipment("Amulet", "amulet", inherent={"STR": 5, "DEX": 5})

    def test_no_implicit_nothing_to_buff(self):
        with self.assertRaises(ValueError):
            enhance(Equipment("Ring", "ring"), "buff", rich())


class StatOrderTest(unittest.TestCase):
    def test_flats_first_then_percent(self):
        """Every flat source adds up first, then +% multiplies the total:
        (40 from STR + 20 mod) x 115% (Duelling)."""
        flat = Character("D", attributes={"STR": 40}).stats()["physical_damage"]
        c = Character("D", attributes={"STR": 40}, character_class="Duelist")
        c.equip(Equipment("Gloves", "gloves", mods=[{"stat": "physical_damage", "value": 20}]))
        self.assertEqual(c.stats()["physical_damage"], (flat + 20) * 115 // 100)

    def test_percents_add_up(self):
        """+15% Duelling and +5% True... any two % on one stat add: one
        multiply. Two classes' % perks add too."""
        c = Character("D", attributes={"STR": 40}, character_class="Duelist")
        flat = Character("D", attributes={"STR": 40}).stats()["physical_damage"]
        stats = c.stats(extra_percent={"physical_damage": 20})
        self.assertEqual(stats["physical_damage"], flat * 135 // 100)

    def test_weapon_atk_is_flat_and_gets_the_percent(self):
        c = Character("D", attributes={"STR": 40}, character_class="Duelist")
        flat = Character("D", attributes={"STR": 40}).stats()["physical_damage"]
        c.equip(Weapon("Sword", "sword", attack=40))
        self.assertEqual(c.stats()["physical_damage"], (flat + 40) * 115 // 100)

    def test_gear_attributes_go_through_class_perks(self):
        c = Character("D", attributes={"STR": 40}, character_class="Duelist")
        c.equip(Equipment("Gloves", "gloves", attribute_bonuses={"STR": 40}))
        same = Character("D", attributes={"STR": 80}, character_class="Duelist")
        self.assertEqual(c.stats()["physical_damage"], same.stats()["physical_damage"])


class ModStepTest(unittest.TestCase):
    POOL = [PoolMod({"stat": "STR"}, per_level(2, 4)), PoolMod({"stat": "hp"}, per_level(10, 20))]

    def test_fills_or_improves(self):
        helm = Equipment("Helm", "helmet", item_level=2)
        rng, purse = random.Random(4), rich()
        for _ in range(6):
            enhance(helm, "mod", purse, rng, self.POOL)
        mods = [m for m in helm.mods if m]
        self.assertTrue(1 <= len(mods) <= 2)        # only 2 kinds in the pool
        self.assertEqual(sum(m.level for m in mods), 6)
        self.assertEqual(helm.enhancement, 6)

    def test_value_rolls_by_item_level(self):
        helm = Equipment("Helm", "helmet", item_level=3)
        m = enhance(helm, "mod", rich(), random.Random(5), [PoolMod({"stat": "STR"}, per_level(2, 4))])
        self.assertTrue(6 <= m.value <= 12)

    def test_full_slots_improve_a_random_mod(self):
        helm = Equipment("Helm", "helmet", mods=[{"stat": "hp", "value": 1},
                                                 {"stat": "mp", "value": 1},
                                                 {"stat": "VIT", "value": 1}])
        enhance(helm, "mod", rich(), random.Random(6), [PoolMod({"stat": "STR"}, per_level(2, 4))])
        self.assertEqual(sorted(m.level for m in helm.mods), [1, 1, 2])
        self.assertFalse(any(m.stat == "STR" for m in helm.mods))
        self.assertEqual(helm.enhancement, 1)

    def test_pool_by_item_level_and_rarity(self):
        late = dict((r, {3: (1, 1)}) for r in ("normal", "rare"))
        pool = [PoolMod({"stat": "STR"}, per_level(1, 1)),
                PoolMod({"stat": "LUK"}, late),                       # item level 3 only
                PoolMod({"stat": "AGI"}, {"legendary": {1: (1, 1)}})]   # Legendary mods only
        rng = random.Random(7)
        low = Equipment("Helm", "helmet")
        for _ in range(3):
            enhance(low, "mod", rich(), rng, pool)
        self.assertEqual({m.stat for m in low.mods if m}, {"STR"})


class ModRarityTest(unittest.TestCase):
    def test_item_rarity_plus_one(self):
        self.assertEqual([max_mod_rarity(r) for r in ("normal", "rare", "epic", "legendary")],
                         ["rare", "epic", "legendary", "legendary"])

    def test_item_cant_hold_a_mod_too_rare(self):
        with self.assertRaises(ValueError):
            Equipment("Helm", "helmet", mods=[{"stat": "STR", "value": 1, "rarity": "epic"}])
        Equipment("Helm", "helmet", mods=[{"stat": "STR", "value": 1, "rarity": "rare"}])
        helm = Equipment("Helm", "helmet")
        with self.assertRaises(ValueError):
            helm.enhance_with_mod(Modifier("STR", 1, rarity="legendary"))

    def test_unique_items_have_unique_mods(self):
        bow = create_item("Elf Queen's Bow")
        self.assertTrue(all(m.rarity == "unique" for m in bow.mods if m))

    def test_letter_and_save(self):
        m = Modifier("physical_damage", 12, rarity="rare")
        self.assertEqual(repr(m), "+12 physical_damage (R)")
        self.assertEqual(Modifier.from_dict(m.to_dict()).rarity, "rare")
        self.assertNotIn("rarity", Modifier("STR", 1).to_dict())

    def test_patk_table(self):
        self.assertEqual(PATK_RANGES["normal"], {1: (5, 10), 2: (7, 12), 3: (10, 15),
                                                 4: (14, 18), 5: (20, 25)})
        self.assertEqual(PATK_RANGES["rare"][1], (6, 11))
        self.assertEqual(PATK_RANGES["epic"][3], (12, 17))
        self.assertEqual(PATK_RANGES["legendary"][5], (23, 28))

    def test_rolls_never_above_item_rarity_plus_one(self):
        rng = random.Random(1)
        for rarity in ("normal", "rare", "epic", "legendary"):
            item = Equipment("Helm", "helmet", rarity=rarity, item_level=3)
            seen = {roll_mod(item, rng).rarity for _ in range(400)}
            self.assertEqual(seen, set(MOD_RARITY_WEIGHTS[rarity]))

    def test_value_in_its_rarity_range(self):
        rng = random.Random(2)
        item = Equipment("Helm", "helmet", rarity="epic", item_level=4)
        pool = [PoolMod({"stat": "physical_damage"}, PATK_RANGES)]
        for _ in range(200):
            m = roll_mod(item, rng, pool)
            low, high = PATK_RANGES[m.rarity][4]
            self.assertTrue(low <= m.value <= high)

    def test_higher_rarity_items_skew_higher(self):
        rng = random.Random(3)
        def legendary_share(rarity):
            item = Equipment("Helm", "helmet", rarity=rarity)
            rolls = [roll_mod(item, rng).rarity for _ in range(2000)]
            return rolls.count("normal") / 2000.0, rolls.count("legendary") / 2000.0
        normal_on_leg, leg_on_leg = legendary_share("legendary")
        self.assertLess(normal_on_leg, 0.2)
        self.assertTrue(0.05 < leg_on_leg < 0.15)

    def test_min_rarity_mod_needs_that_rarity(self):
        movement = PoolMod({"stat": "movement"}, {"rare": {1: (1, 1)}}, kinds=["boots"])
        self.assertEqual(movement.min_rarity, "rare")
        pool = [PoolMod({"stat": "STR"}, per_level(1, 1)), movement]
        rng = random.Random(4)
        for _ in range(200):
            m = roll_mod(Equipment("Boots", "boots"), rng, pool)
            self.assertTrue(m.stat == "STR" or m.rarity == "rare")
            self.assertEqual(roll_mod(Equipment("Helm", "helmet"), rng, pool).stat, "STR")

    def test_repeat_improves_without_new_rarity(self):
        helm = Equipment("Helm", "helmet", rarity="rare",
                         mods=[{"stat": "STR", "value": 3, "rarity": "epic"}, None, None, None])
        pool = [PoolMod({"stat": "STR"}, per_level(2, 4))]
        m = enhance(helm, "mod", rich(), random.Random(5), pool)
        self.assertEqual((m.level, m.rarity), (2, "epic"))
        self.assertEqual(len([x for x in helm.mods if x]), 1)

    def test_attribute_table(self):
        from rpg.enhancement import ATTRIBUTE_RANGES
        self.assertEqual(ATTRIBUTE_RANGES["normal"], {1: (3, 5), 2: (4, 8), 3: (6, 10),
                                                      4: (9, 15), 5: (12, 18)})
        self.assertEqual(ATTRIBUTE_RANGES["rare"][1], (4, 6))
        self.assertEqual(ATTRIBUTE_RANGES["legendary"][5], (15, 21))
        attrs = [p for p in MOD_POOL if p.mod.get("stat") in ("STR", "INT", "DEX", "VIT",
                                                               "AGI", "LUK")]
        self.assertEqual(len(attrs), 6)
        self.assertTrue(all(p.ranges is ATTRIBUTE_RANGES for p in attrs))
        for kind in ("helmet", "body_armor", "gloves", "pants", "boots", "belt", "ring",
                     "amulet"):
            self.assertTrue(attrs[0].fits(Equipment("A", kind)))
        self.assertFalse(attrs[0].fits(Weapon("S", "sword", attack=10)))
        self.assertFalse(attrs[0].fits(Subweapon("D", "dagger", attack=5)))

    def test_matk_same_table_as_patk(self):
        matk = [p for p in MOD_POOL if p.mod == {"stat": "magical_damage"}][0]
        patk = [p for p in MOD_POOL if p.mod == {"stat": "physical_damage"}][0]
        self.assertEqual(matk.ranges, patk.ranges)

    def test_hp_table_in_blocks_of_10(self):
        from rpg.enhancement import HP_RANGES
        self.assertEqual(HP_RANGES["normal"], {1: (10, 50), 2: (40, 90), 3: (80, 150),
                                               4: (120, 200), 5: (180, 300)})
        self.assertEqual(HP_RANGES["rare"][1], (30, 70))
        self.assertEqual(HP_RANGES["legendary"][5], (240, 360))
        hp = [p for p in MOD_POOL if p.mod == {"stat": "hp"}][0]
        rng = random.Random(3)
        seen = {hp.roll_value("normal", 1, rng) for _ in range(300)}
        self.assertEqual(seen, {10, 20, 30, 40, 50})

    def test_initiative_exceptional_mod(self):
        from rpg.enhancement import INITIATIVE_RANGES, initiative_improve
        ini = [p for p in MOD_POOL if p.mod == {"stat": "initiative"}][0]
        self.assertTrue(ini.is_exceptional)
        self.assertEqual(ini.kinds, ("belt", "ring", "amulet"))
        self.assertEqual([INITIATIVE_RANGES["legendary"][n] for n in range(1, 6)],
                         [(1, 2), (1, 3), (2, 3), (3, 3), (3, 4)])
        self.assertEqual(INITIATIVE_RANGES["normal"][3], (1, 2))
        self.assertEqual(INITIATIVE_RANGES["epic"][4], (2, 4))
        # +1 after 4 improvements (mod level 5), 8 more (13), 12 more (25).
        gains = [lvl for lvl in range(2, 51) if initiative_improve(lvl)]
        self.assertEqual(gains[:3], [5, 13, 25])
        ring = Equipment("Ring", "ring", rarity="rare", item_level=3,
                         mods=[{"stat": "initiative", "value": 2, "rarity": "rare"}, None, None,
                               None])
        rng = random.Random(1)
        values = []
        for _ in range(12):
            enhance(ring, "mod", rich(), rng, [ini])
            values.append(ring.mods[0].value)
        self.assertEqual(values, [2, 2, 2, 3] + [3] * 7 + [4])

    def test_movement_exceptional_mod(self):
        from rpg.enhancement import MOVEMENT_RANGES, movement_improve
        mv = [p for p in MOD_POOL if p.mod == {"stat": "movement"}][0]
        self.assertTrue(mv.is_exceptional)
        self.assertEqual(mv.kinds, ("boots", "belt"))
        self.assertEqual(mv.min_rarity, "normal")
        self.assertEqual([MOVEMENT_RANGES["rare"][n] for n in range(1, 6)],
                         [(1, 1), (1, 1), (1, 1), (1, 2), (2, 2)])
        self.assertEqual([MOVEMENT_RANGES["legendary"][n] for n in range(1, 6)],
                         [(1, 2), (2, 2), (2, 2), (2, 3), (2, 4)])
        self.assertEqual([lvl for lvl in range(2, 51) if movement_improve(lvl)],
                         [11, 21, 31, 41])

    def test_defense_tables(self):
        from rpg.enhancement import DEFENSE_RANGES
        self.assertEqual(DEFENSE_RANGES["normal"], {1: (2, 4), 2: (3, 6), 3: (5, 10),
                                                    4: (9, 14), 5: (12, 16)})
        self.assertEqual(DEFENSE_RANGES["legendary"][5], (15, 19))
        for stat in ("physical_defense", "magical_defense"):
            p = [m for m in MOD_POOL if m.mod == {"stat": stat}][0]
            self.assertIs(p.ranges, DEFENSE_RANGES)
            for kind in ("helmet", "body_armor", "gloves", "pants", "boots"):
                self.assertTrue(p.fits(Equipment("A", kind)))
            for kind in ("belt", "ring", "amulet"):
                self.assertFalse(p.fits(Equipment("A", kind)))
            self.assertTrue(p.fits_kind(Subweapon("M", "mark", mark_type="nimble")))
            self.assertFalse(p.fits_kind(Subweapon("D", "dagger", attack=5)))
            self.assertFalse(p.fits_kind(Weapon("S", "sword", attack=10)))

    def test_eva_exceptional_mod(self):
        from rpg.enhancement import EVA_RANGES
        eva = [p for p in MOD_POOL if p.mod == {"stat": "evasion"}][0]
        self.assertTrue(eva.is_exceptional)
        self.assertEqual(eva.kinds, ("helmet", "boots", "pants"))
        self.assertEqual(EVA_RANGES["normal"][2], (3, 6))
        self.assertEqual(EVA_RANGES["rare"][2], (4, 6))
        self.assertEqual(EVA_RANGES["epic"][2], (5, 6))
        self.assertEqual(EVA_RANGES["legendary"][5], (10, 11))
        self.assertEqual(EVA_RANGES["epic"][1], (3, 3))     # 4-3 held at the max
        boots = Equipment("Boots", "boots", mods=[{"stat": "evasion", "value": 5}])
        rng = random.Random(1)
        for _ in range(3):
            enhance(boots, "mod", rich(), rng, [eva])
        self.assertEqual((boots.mods[0].value, boots.mods[0].level), (8, 4))

    def test_max_eva_epic_minimum(self):
        from rpg.enhancement import max_eva_improve
        cap = [p for p in MOD_POOL if p.mod == {"stat": "evasion_cap"}][0]
        self.assertTrue(cap.is_exceptional)
        self.assertEqual(cap.min_rarity, "epic")
        self.assertEqual(cap.kinds, ("helmet", "boots", "pants"))
        self.assertEqual([lvl for lvl in range(2, 51) if max_eva_improve(lvl)], [6, 16, 31])
        # Normal items (up to Rare mods) can't roll it; Rare items (up to Epic) can.
        self.assertFalse(cap.fits(Equipment("H", "helmet")))
        self.assertTrue(cap.fits(Equipment("H", "helmet", rarity="rare")))
        rng = random.Random(4)
        for _ in range(100):
            m = roll_mod(Equipment("H", "helmet", rarity="rare", item_level=5), rng, [cap])
            self.assertEqual(m.rarity, "epic")
            self.assertTrue(3 <= m.value <= 4)

    def test_crit_and_crit_dmg(self):
        from rpg.enhancement import CRIT_DMG_RANGES, CRIT_RANGES, crit_improve
        crit = [p for p in MOD_POOL if p.mod == {"stat": "crit_rate"}][0]
        cdmg = [p for p in MOD_POOL if p.mod == {"stat": "crit_damage"}][0]
        self.assertTrue(crit.is_exceptional)
        self.assertFalse(cdmg.is_exceptional)
        self.assertEqual(CRIT_RANGES["normal"][3], (4, 8))
        self.assertEqual(CRIT_RANGES["legendary"][3], (4, 11))
        self.assertEqual([lvl for lvl in range(2, 10) if crit_improve(lvl)], [3, 5, 7, 9])
        self.assertEqual(cdmg.min_rarity, "rare")
        self.assertEqual(CRIT_DMG_RANGES["rare"][5], (20, 40))
        self.assertEqual(CRIT_DMG_RANGES["legendary"][1], (5, 25))
        self.assertNotIn("normal", CRIT_DMG_RANGES)
        self.assertEqual(crit.kinds, ("weapon", "subweapon", "gloves", "amulet"))
        self.assertEqual(cdmg.kinds, ("weapon", "subweapon", "ring"))

    def test_mp_and_extra_attack(self):
        from rpg.enhancement import EXTRA_ATTACK_RANGES, MP_RANGES
        mp = [p for p in MOD_POOL if p.mod == {"stat": "mp"}][0]
        ea = [p for p in MOD_POOL if p.mod == {"stat": "extra_attack"}][0]
        self.assertEqual(MP_RANGES["normal"][4], (50, 80))
        self.assertEqual(MP_RANGES["legendary"][5], (100, 130))
        self.assertEqual(mp.roll_step, 10)
        self.assertEqual(mp.kinds, ("belt", "ring", "amulet", "weapon:staff", "subweapon:orb"))
        self.assertTrue(ea.is_exceptional)
        self.assertEqual(ea.min_rarity, "rare")
        self.assertEqual(EXTRA_ATTACK_RANGES["legendary"][4], (3, 5))
        self.assertEqual(EXTRA_ATTACK_RANGES["epic"][1], (2, 2))
        self.assertEqual([lvl for lvl in range(2, 20) if ea.improve(lvl)], [6, 11, 16])
        self.assertEqual(ea.kinds, ("gloves", "ring", "weapon:spear", "subweapon:quiver"))

    def test_block_mods(self):
        bc = [p for p in MOD_POOL if p.mod == {"stat": "block_chance"}][0]
        br = [p for p in MOD_POOL if p.mod == {"stat": "block_reduction"}][0]
        for p in (bc, br):
            self.assertTrue(p.is_exceptional)
            self.assertEqual(p.min_rarity, "legendary")
        self.assertEqual((bc.kinds, br.kinds), (("gloves",), ("helmet",)))
        self.assertEqual([lvl for lvl in range(2, 12) if bc.improve(lvl)], [4, 7, 10])
        self.assertEqual([lvl for lvl in range(2, 51) if br.improve(lvl)], [16, 31, 46])
        # Rare items top out at Epic mods: no Block mods.
        self.assertFalse(bc.fits(Equipment("G", "gloves", rarity="rare")))
        self.assertTrue(bc.fits(Equipment("G", "gloves", rarity="epic")))

    def test_everyone_can_block_and_the_cap_holds(self):
        c = Character("A")
        self.assertEqual((c.stats()["block_chance"], c.stats()["block_reduction"]), (0, 90))
        helm = Equipment("Helm", "helmet", rarity="legendary", item_level=5,
                         mods=[{"stat": "block_reduction", "value": 5, "rarity": "legendary"}])
        c.equip(helm)
        self.assertEqual(c.stats()["block_reduction"], 95)
        helm.mods[0].value = 9
        self.assertEqual(c.stats()["block_reduction"], 95)

    def test_exp_and_gold_gain(self):
        from rpg.enhancement import GAIN_RANGES
        self.assertEqual(GAIN_RANGES["legendary"][1], (20, 30))
        self.assertEqual(GAIN_RANGES["legendary"][5], (60, 70))
        for stat in ("exp_gain", "gold_gain"):
            p = [m for m in MOD_POOL if m.mod == {"stat": stat}][0]
            self.assertTrue(p.is_exceptional)
            self.assertEqual((p.min_rarity, p.kinds, p.improve(7)), ("epic", ("amulet",), 2))

    def test_lucky_roll(self):
        lr = [p for p in MOD_POOL if p.mod == {"stat": "lucky_roll"}][0]
        self.assertTrue(lr.is_exceptional)
        self.assertEqual((lr.min_rarity, lr.kinds), ("legendary", ("amulet",)))
        self.assertEqual([lvl for lvl in range(2, 51) if lr.improve(lvl)], [25, 50])
        c = Character("A")
        base = c.party_bonus()["lucky_roll"]
        c.equip(Equipment("Amulet", "amulet", rarity="legendary",
                          mods=[{"stat": "lucky_roll", "value": 4, "rarity": "legendary"}]))
        self.assertEqual(c.party_bonus()["lucky_roll"], base + 4)

    def test_drop_rarity_by_floor(self):
        from rpg.dungeon import drop_rarity_weights
        self.assertEqual(drop_rarity_weights(40), {"normal": 60, "rare": 35, "epic": 5})
        self.assertEqual(drop_rarity_weights(41)["legendary"], 5)
        self.assertEqual(drop_rarity_weights(100)["epic"], 30)

    def test_lucky_roll_cascades_up(self):
        from rpg.dungeon import drop_rarity_weights
        self.assertEqual(drop_rarity_weights(10, 10),
                         {"normal": 50, "rare": 40, "epic": 10})
        self.assertEqual(drop_rarity_weights(90, 20),
                         {"normal": 0, "rare": 50, "epic": 35, "legendary": 15})
        # Past Normal, the rest moves up from Rare (then Epic).
        self.assertEqual(drop_rarity_weights(90, 28),
                         {"normal": 0, "rare": 42, "epic": 39, "legendary": 19})
        self.assertEqual(drop_rarity_weights(90, 1000),
                         {"normal": 0, "rare": 0, "epic": 0, "legendary": 100})
        for floor, luck in ((10, 7), (50, 13), (90, 4), (90, 61), (10, 77)):
            self.assertAlmostEqual(sum(drop_rarity_weights(floor, luck).values()), 100)

    def test_mp_cost_mods(self):
        flat = [p for p in MOD_POOL if p.mod == {"stat": "mp_cost_reduction"}][0]
        pct = [p for p in MOD_POOL if p.mod == {"stat": "mp_cost_percent"}][0]
        self.assertTrue(flat.is_exceptional)
        self.assertFalse(pct.is_exceptional)
        self.assertEqual((flat.min_rarity, flat.kinds), ("epic", ("ring",)))
        self.assertEqual([lvl for lvl in range(2, 40) if flat.improve(lvl)], [11, 21, 31])
        self.assertEqual(pct.min_rarity, "rare")
        self.assertEqual(pct.kinds, ("subweapon:orb", "ring", "helmet", "weapon:staff"))
        self.assertEqual(pct.ranges["epic"][5], (3, 3))
        self.assertEqual(flat.ranges["legendary"][4], (2, 4))

    def test_mp_cost_reduction_applies(self):
        from rpg.skills import SKILLS
        skill = [s for s in SKILLS.values() if s.mp_cost >= 10][0]
        c = Character("A")
        base = c.skill_mp_cost(skill)
        ring = Equipment("Ring", "ring", rarity="epic",
                         mods=[{"stat": "mp_cost_reduction", "value": 3, "rarity": "epic"}])
        c.equip(ring)
        self.assertEqual(c.skill_mp_cost(skill), base - 3)
        ring.mods[1] = Modifier("mp_cost_percent", 25, rarity="rare")
        after_flat = base - 3
        self.assertEqual(c.skill_mp_cost(skill), -(-after_flat * 75 // 100))   # rounds up
        ring.mods[1] = Modifier("mp_cost_percent", 500, rarity="rare")
        self.assertEqual(c.stats()["mp_cost_percent"], 80)

    def test_percent_cant_reach_zero_flat_can(self):
        from rpg.skills import SKILLS
        skill = [s for s in SKILLS.values() if s.mp_cost >= 10][0]
        c = Character("A")
        base = c.skill_mp_cost(skill)
        ring = Equipment("Ring", "ring", rarity="epic", mods=[
            {"stat": "mp_cost_reduction", "value": base - 1, "rarity": "epic"},
            {"stat": "mp_cost_percent", "value": 80, "rarity": "rare"}])
        c.equip(ring)
        self.assertEqual(c.skill_mp_cost(skill), 1)       # 1 MP: % can't touch it
        ring.mods[0] = Modifier("mp_cost_reduction", base + 5, rarity="epic")
        self.assertEqual(c.skill_mp_cost(skill), 0)       # flat can, never below 0

    def test_atk_percent_mods(self):
        from rpg.enhancement import ATK_PERCENT_RANGES, MATK_KINDS, PATK_KINDS
        self.assertEqual(ATK_PERCENT_RANGES["normal"][3], (3, 7))
        self.assertEqual(ATK_PERCENT_RANGES["rare"][3], (3, 8))
        self.assertEqual(ATK_PERCENT_RANGES["epic"][3], (3, 9))
        self.assertEqual(ATK_PERCENT_RANGES["legendary"][3], (4, 9))
        p = [m for m in MOD_POOL if m.mod == {"stat": "physical_damage_percent"}][0]
        m = [m for m in MOD_POOL if m.mod == {"stat": "magical_damage_percent"}][0]
        self.assertEqual((p.kinds, m.kinds), (PATK_KINDS, MATK_KINDS))
        self.assertFalse(p.is_exceptional)

    def test_atk_percent_joins_the_pool(self):
        c = Character("A")
        ring = Equipment("Ring", "ring", stat_bonuses={"physical_damage": 50})
        c.equip(ring)
        flat = c.stats()["physical_damage"]
        ring.mods[0] = Modifier("physical_damage_percent", 10)
        self.assertEqual(c.stats()["physical_damage"], flat * 110 // 100)

    def test_damage_percent_mod(self):
        from rpg.enhancement import DAMAGE_PERCENT_RANGES
        dmg = [p for p in MOD_POOL if p.mod == {"stat": "damage_bonus"}][0]
        self.assertTrue(dmg.is_exceptional)
        self.assertEqual(DAMAGE_PERCENT_RANGES["legendary"][2], (2, 8))
        self.assertEqual(dmg.kinds, ("weapon", "subweapon:dagger", "subweapon:quiver", "belt",
                                     "gloves"))
        belt = Equipment("Belt", "belt", item_level=5,
                         mods=[{"stat": "damage_bonus", "value": 9}])
        rng = random.Random(3)
        for _ in range(20):
            before = belt.mods[0].value
            enhance(belt, "mod", rich(), rng, [dmg])
            self.assertIn(belt.mods[0].value - before, (4, 5))       # 8-10 halved
        c = Character("A")
        base = c.stats()["damage_bonus"]
        c.equip(Equipment("Belt", "belt", implicits={"damage_percent": 3},
                          mods=[{"stat": "damage_bonus", "value": 9}]))
        self.assertEqual(c.stats()["damage_bonus"], base + 12)      # one pool

    def test_hp_mp_percent_mods(self):
        from rpg.enhancement import HP_MP_PERCENT_RANGES as R
        self.assertEqual((R["rare"][1], R["epic"][1], R["legendary"][1]), ((1, 2), (2, 2), (2, 3)))
        self.assertEqual(R["legendary"][5], (6, 7))
        hp = [p for p in MOD_POOL if p.mod == {"stat": "hp_percent"}][0]
        mp = [p for p in MOD_POOL if p.mod == {"stat": "mp_percent"}][0]
        self.assertEqual(hp.kinds, ("belt", "ring", "amulet"))
        self.assertEqual(mp.kinds, ("belt", "ring", "amulet", "subweapon:orb"))
        c = Character("A")
        hp_before = c.stats()["hp"]
        c.equip(Equipment("Ring", "ring", rarity="rare",
                          mods=[{"stat": "hp_percent", "value": 10, "rarity": "rare"}]))
        self.assertEqual(c.stats()["hp"], hp_before * 110 // 100)
        ring = Equipment("Ring", "ring", rarity="rare", item_level=5,
                         mods=[{"stat": "hp_percent", "value": 5, "rarity": "rare"}])
        rng, gains = random.Random(2), []
        for _ in range(6):
            before = ring.mods[0].value
            enhance(ring, "mod", rich(), rng, [hp])
            gains.append(ring.mods[0].value - before)
        self.assertEqual(gains[0::2], [0, 0, 0])                      # levels 2, 4, 6
        self.assertTrue(all(g in (2, 3) for g in gains[1::2]))        # 5-6 halved

    def test_item_defense_percent_raises_the_implicit(self):
        body = Equipment("Plate", "body_armor", inherent={"physical_defense": 50},
                         mods=[{"stat": "item_physical_defense_percent", "value": 7},
                               {"stat": "physical_defense", "value": 10}])
        self.assertEqual(body.total_stat_bonuses()["physical_defense"], 53 + 10)
        self.assertNotIn("item_physical_defense_percent", body.total_stat_bonuses())
        pdef = [p for p in MOD_POOL if p.mod == {"stat": "item_physical_defense_percent"}][0]
        mdef = [p for p in MOD_POOL if p.mod == {"stat": "item_magical_defense_percent"}][0]
        self.assertTrue(pdef.fits(body))
        self.assertFalse(mdef.fits(body))                     # no MDEF inherent
        self.assertFalse(pdef.fits(Equipment("Boots", "boots", inherent={"movement": 1})))
        self.assertTrue(pdef.fits(Equipment("Belt", "belt", inherent={"physical_defense": 5})))
        # a PDEF implicit isn't the inherent: no +% PDEF there
        self.assertFalse(pdef.fits(Equipment("Helm", "helmet", implicits={"physical_defense": 5})))
        c = Character("A")
        before = c.stats()["physical_defense"]
        c.equip(body)
        self.assertEqual(c.stats()["physical_defense"], before + 63)

    def test_skill_damage_mods(self):
        from rpg.enhancement import ELEMENT_SPELL_RANGES, SKILL_DAMAGE_RANGES
        self.assertEqual(SKILL_DAMAGE_RANGES["legendary"][5], (10, 13))
        self.assertEqual(ELEMENT_SPELL_RANGES["rare"][5], (15, 30))
        self.assertEqual(ELEMENT_SPELL_RANGES["legendary"][1], (6, 10))
        arts = [p for p in MOD_POOL if p.mod == {"stat": "arts_damage_percent"}][0]
        spell = [p for p in MOD_POOL if p.mod == {"stat": "spell_damage_percent"}][0]
        self.assertEqual(arts.kinds, ("weapon:sword", "weapon:spear", "weapon:axe", "weapon:bow",
                                      "subweapon:dagger"))
        self.assertEqual(spell.kinds, ("weapon:staff", "subweapon:orb"))
        self.assertTrue(arts.is_exceptional and spell.is_exceptional)
        fire = [p for p in MOD_POOL if p.mod == {"stat": "fire_spell_damage_percent"}][0]
        staff = Weapon("S", "staff", attack=10, innate_spell="Gale", element="wind", rarity="rare")
        self.assertFalse(fire.fits(staff))
        wind = [p for p in MOD_POOL if p.mod == {"stat": "wind_spell_damage_percent"}][0]
        self.assertTrue(wind.fits(staff))
        self.assertFalse(arts.fits(staff))          # staffs can't use Weapon Arts
        self.assertEqual(fire.min_rarity, "rare")

    def test_gear_skill_boost(self):
        from rpg.skills import SKILLS, SPELL, WEAPON_ART, gear_skill_boost
        stats = {"arts_damage_percent": 5, "spell_damage_percent": 7,
                 "fire_spell_damage_percent": 20}
        art = [s for s in SKILLS.values() if s.category == WEAPON_ART][0]
        fire = [s for s in SKILLS.values() if s.category == SPELL and s.element == "fire"][0]
        wind = [s for s in SKILLS.values() if s.category == SPELL and s.element == "wind"][0]
        self.assertEqual(gear_skill_boost(art, stats), 5)
        self.assertEqual(gear_skill_boost(fire, stats), 27)
        self.assertEqual(gear_skill_boost(wind, stats), 7)

    def test_healing_mods(self):
        from rpg.enhancement import HEALING_RANGES
        from rpg.skills import SKILLS
        self.assertEqual(HEALING_RANGES["legendary"][2], (2, 6))
        heal = [p for p in MOD_POOL if p.mod == {"stat": "healing_percent"}][0]
        eff = [p for p in MOD_POOL if p.mod == {"stat": "healing_efficiency"}][0]
        self.assertEqual((heal.min_rarity, eff.min_rarity), ("rare", "epic"))
        self.assertEqual(heal.kinds, ("weapon:staff", "amulet"))
        mini = SKILLS["Heal"]                   # 20 + 8% MATK (+ 5% of Max HP)
        c = Character("A")
        stats = dict(c.stats(), magical_damage=1000)
        self.assertEqual(c.heal_amount(mini, stats), 20 + 80)
        stats["healing_efficiency"] = 8              # 8% -> 16%
        self.assertEqual(c.heal_amount(mini, stats), 20 + 160)
        stats["healing_percent"] = 10
        self.assertEqual(c.heal_amount(mini, stats), 180 * 110 // 100)

    def test_debuff_mods(self):
        from rpg.enhancement import DEBUFF_RANGES
        self.assertEqual(DEBUFF_RANGES["normal"][4], (5, 7))
        self.assertEqual(DEBUFF_RANGES["legendary"][5], (9, 11))
        mods = dict((p.mod["effect"], p) for p in MOD_POOL if "effect" in p.mod)
        self.assertTrue({"armor_break", "shatter", "poison"} <= set(mods))
        self.assertTrue(mods["poison"].is_exceptional)
        self.assertFalse(mods["armor_break"].is_exceptional)
        self.assertEqual(mods["poison"].improve(9), 1)
        m = roll_mod(Equipment("G", "gloves"), random.Random(1), [mods["shatter"]])
        self.assertEqual((m.effect, m.stat), ("shatter", None))

    def test_defense_ignore_mods(self):
        from rpg.damage import defense_of
        pi = [p for p in MOD_POOL if p.mod == {"stat": "physical_defense_ignore"}][0]
        mi = [p for p in MOD_POOL if p.mod == {"stat": "magical_defense_ignore"}][0]
        self.assertEqual(pi.kinds, ("weapon:sword", "weapon:spear", "weapon:axe", "weapon:bow"))
        self.assertEqual(mi.kinds, ("weapon:staff", "weapon:bow"))
        self.assertEqual([l for l in range(2, 20) if pi.improve(l)], [6, 11, 16])
        sword = lambda lvl: Weapon("S", "sword", attack=10, rarity="legendary", item_level=lvl)
        self.assertFalse(pi.fits(sword(3)))         # item level 4+ only
        self.assertTrue(pi.fits(sword(4)))
        self.assertFalse(pi.fits(Weapon("S", "sword", attack=10, rarity="rare", item_level=5)))
        self.assertEqual(defense_of({"physical_defense": 100}, "physical", None,
                                    {"physical_defense_ignore": 10}), 90)
        self.assertEqual(defense_of({"magical_defense": 55}, "magical", None,
                                    {"magical_defense_ignore": 10}), 50)   # 5.5 ignored -> 5

    def test_regen_mods(self):
        from rpg.enhancement import HP_REGEN_RANGES, MP_REGEN_RANGES
        hp = [p for p in MOD_POOL if p.mod == {"stat": "hp_regen"}][0]
        mp = [p for p in MOD_POOL if p.mod == {"stat": "mp_regen"}][0]
        self.assertEqual((hp.min_rarity, hp.kinds), ("rare", ("body_armor", "pants")))
        self.assertEqual([l for l in range(2, 15) if hp.improve(l)], [5, 9, 13])
        self.assertEqual(HP_REGEN_RANGES["legendary"][3], (4, 7))
        self.assertEqual((mp.min_rarity, mp.is_exceptional), ("epic", False))
        self.assertEqual(MP_REGEN_RANGES["legendary"][1], (1, 2))
        self.assertIn("subweapon:quiver", mp.kinds)

    def test_weapon_specific_mods(self):
        by = dict(((p.mod.get("stat") or p.mod.get("effect")), p) for p in MOD_POOL)
        bow = Weapon("B", "bow", attack=10, rarity="legendary", item_level=5)
        sword = Weapon("S", "sword", attack=10, rarity="legendary", item_level=5)
        axe = Weapon("A", "axe", attack=10, rarity="epic", item_level=2)
        for key in ("barrage_gain_bonus", "barrage_cap_bonus", "barrage_save_bonus"):
            self.assertTrue(by[key].fits(bow))
            self.assertFalse(by[key].fits(sword))
        self.assertTrue(by["cleave_bonus"].fits(sword))
        self.assertFalse(by["cleave_bonus"].fits(Weapon("S", "sword", attack=1, rarity="epic",
                                                        item_level=2)))   # level 3+
        self.assertTrue(by["heavy_hitter_bonus"].fits(axe))
        self.assertEqual([l for l in range(2, 41) if by["barrage_gain_bonus"].improve(l)], [20])
        self.assertEqual([l for l in range(2, 41) if by["barrage_cap_bonus"].improve(l)],
                         [10, 25, 30])
        self.assertEqual([l for l in range(2, 41) if by["cleave_bonus"].improve(l)], [15, 30])
        self.assertEqual([by["heavy_hitter_bonus"].improve(l) for l in (11, 12, 21)], [5, 0, 5])
        self.assertEqual(by["barrage_cap_bonus"].kinds, ("weapon:bow", "subweapon:quiver"))
        self.assertEqual(by["heavy_hitter_bonus"].ranges["legendary"][5], (40, 50))

    def test_weapon_mods_change_the_mechanics(self):
        c = Character("A", attributes={"DEX": 300, "STR": 300, "INT": 300})
        bow = Weapon("B", "bow", attack=10, barrage_gain=1, barrage_cap=5, barrage_save=0,
                     rarity="legendary", item_level=5,
                     mods=[{"effect": "barrage_gain_bonus", "value": 2, "rarity": "legendary"},
                           {"effect": "barrage_cap_bonus", "value": 3, "rarity": "legendary"},
                           {"effect": "barrage_save_bonus", "value": 1, "rarity": "legendary"}])
        c.equip(bow)
        plain = Character("P", attributes={"DEX": 300, "STR": 300, "INT": 300})
        plain.equip(Weapon("B", "bow", attack=10, barrage_gain=1, barrage_cap=5, barrage_save=0))
        g0, c0, s0 = plain.barrage()
        self.assertEqual(c.barrage(), (g0 + 2, c0 + 3, s0 + 1))
        sword = Character("S", attributes={"STR": 300, "DEX": 300})
        sword.equip(Weapon("S", "sword", attack=10, cleave=1, rarity="epic", item_level=5,
                           mods=[{"effect": "cleave_bonus", "value": 2, "rarity": "epic"}]))
        plain_sword = Character("T", attributes={"STR": 300, "DEX": 300})
        plain_sword.equip(Weapon("S", "sword", attack=10, cleave=1))
        self.assertEqual(sword.cleave(), plain_sword.cleave() + 2)

    def test_heavy_hitter_bonus_adds_to_the_skill_percent(self):
        from rpg.damage import hit_ticks
        stats = {"physical_damage": 100, "heavy_hitter_damage": 200, "heavy_hitter_bonus": 20}
        target = {"physical_defense": 0, "magical_defense": 0}
        plain = dict(stats, heavy_hitter_bonus=0)
        self.assertEqual(hit_ticks(stats, target, "physical")[1] - hit_ticks(plain, target,
                                                                              "physical")[1], 40)
        # A 150% Heavy Hitter skill: 150% + 20% = 170%.
        self.assertEqual(hit_ticks(stats, target, "physical", heavy_hitter_multiplier=1.5)[1],
                         200 * 170 // 100)

    def test_challenger(self):
        from rpg.trials import challenger_weights
        ch = [p for p in MOD_POOL if p.mod == {"stat": "challenger"}][0]
        self.assertTrue(ch.fixed)
        self.assertEqual(ch.kinds, ("helmet",))
        self.assertEqual(ch.ranges["legendary"][3], (1, 2))
        self.assertEqual(challenger_weights({"A": 10, "B": 5, "C": 1, "D": 9}, 4),
                         {"A": 10, "B": 9, "C": 5, "D": 10})

    def test_fixed_mod_is_never_improved(self):
        eaea = [p for p in MOD_POOL if p.mod == {"stat": "extra_attack_extra_attack"}][0]
        self.assertTrue(eaea.fixed)
        spear = Weapon("Sp", "spear", attack=10, rarity="legendary", item_level=5,
                       mods=[{"stat": "extra_attack_extra_attack", "value": 2, "rarity": "legendary"},
                             {"stat": "physical_damage", "value": 5}, None, None, None, None])
        rng = random.Random(1)
        for _ in range(30):
            enhance(spear, "mod", rich(), rng)
        self.assertEqual((spear.mods[0].value, spear.mods[0].level), (2, 1))

    def test_which_items_roll_patk_matk_hp(self):
        from types import SimpleNamespace
        def item(kind, weapon_type=None, subweapon_type=None):
            return SimpleNamespace(kind=kind, weapon_type=weapon_type,
                                   subweapon_type=subweapon_type, rarity="normal",
                                   item_level=1)
        def mod(stat):
            return [p for p in MOD_POOL if p.mod == {"stat": stat}][0]
        mains = dict((t, item("weapon", weapon_type=t)) for t in ("sword", "spear", "axe",
                                                                   "staff", "bow"))
        subs = dict((t, item("subweapon", subweapon_type=t)) for t in ("dagger", "quiver",
                                                                        "mark", "orb"))
        armor = [item(k) for k in ("helmet", "body_armor", "gloves", "pants", "boots")]
        accessories = [item(k) for k in ("belt", "ring", "amulet")]
        rolls = lambda stat, items: [t for t, i in items.items() if mod(stat).fits(i)]
        self.assertEqual(sorted(rolls("physical_damage", mains)), ["axe", "bow", "spear", "sword"])
        self.assertEqual(sorted(rolls("physical_damage", subs)), ["dagger", "mark", "quiver"])
        self.assertEqual(sorted(rolls("magical_damage", mains)), ["bow", "staff"])
        self.assertEqual(sorted(rolls("magical_damage", subs)), ["mark", "orb", "quiver"])
        for stat in ("physical_damage", "magical_damage"):
            self.assertFalse(any(mod(stat).fits(i) for i in armor))
            self.assertTrue(all(mod(stat).fits(i) for i in accessories))
        self.assertTrue(all(mod("hp").fits(i) for i in armor + accessories))
        self.assertFalse(any(mod("hp").fits(i) for i in list(mains.values()) + list(subs.values())))

    def test_improve_rolls_its_own_rarity_range(self):
        helm = Equipment("Helm", "helmet", rarity="epic", item_level=2,
                         mods=[{"stat": "STR", "value": 9, "rarity": "legendary"}, None, None,
                               None, None])
        pool = [PoolMod({"stat": "STR"}, {"normal": {2: (1, 1)}, "legendary": {2: (50, 50)}})]
        m = enhance(helm, "mod", rich(), random.Random(1), pool)
        self.assertEqual((m.value, m.level), (59, 2))

    def test_exceptional_mod_improves_its_own_way(self):
        # The designer's example: Movement +1 a level, +2 from level 5.
        movement = PoolMod({"stat": "movement"}, {"rare": {1: (1, 1)}}, kinds=["boots"],
                           improve=lambda level: 2 if level >= 5 else 1)
        self.assertTrue(movement.is_exceptional)
        boots = Equipment("Boots", "boots", rarity="rare",
                          mods=[{"stat": "movement", "value": 1, "rarity": "rare"}, None, None, None])
        rng = random.Random(2)
        for _ in range(5):
            enhance(boots, "mod", rich(), rng, [movement])
        m = boots.mods[0]
        self.assertEqual((m.level, m.value), (6, 1 + 1 + 1 + 1 + 2 + 2))

    def test_reforge_rolls_rarity_from_same_pool(self):
        spear = create_item("Bone Spear+2")
        new = reforge(spear, 0, rich(), random.Random(9))
        self.assertIn(new.rarity, ("normal", "rare"))
        self.assertTrue(any(p.matches(new) for p in MOD_POOL))


class LimitsTest(unittest.TestCase):
    def test_max_plus_50(self):
        sword = Weapon("A", "sword", attack=10, enhancement=MAX_ENHANCEMENT)
        with self.assertRaises(ValueError):
            enhance(sword, "buff", rich())

    def test_unique_is_fixed(self):
        bow = create_item("Elf Queen's Bow")
        with self.assertRaises(ValueError):
            enhance(bow, "buff", rich())
        with self.assertRaises(ValueError):
            reforge(bow, 0, rich())


class ReforgeTest(unittest.TestCase):
    def test_swaps_mod_resets_level_lowers_plus_n(self):
        spear = create_item("Bone Spear+2")      # +2 Extra Attack, level 2
        purse = rich()
        new = reforge(spear, 0, purse, random.Random(8), [PoolMod({"stat": "STR"}, per_level(2, 4))])
        self.assertEqual((new.stat, new.level), ("STR", 1))
        self.assertEqual(spear.display_name, "Bone Spear+1")
        self.assertEqual(purse.reforging_crystals, 99)

    def test_costs_one_crystal_and_no_gold(self):
        spear = Weapon("S", "spear", attack=10)
        spear.enhance_with_mod(Modifier("STR", 3))
        purse = Purse(reforging_crystals=1)
        reforge(spear, 0, purse, random.Random(8))
        self.assertEqual((purse.gold, purse.reforging_crystals), (0, 0))

    def test_needs_a_reforging_crystal(self):
        spear = create_item("Bone Spear+2")
        with self.assertRaises(ValueError):
            reforge(spear, 0, Purse(gold=10 ** 9), random.Random(8))
        self.assertEqual(spear.mods[0].stat, "extra_attack")


class ModCrystalTest(unittest.TestCase):
    """Removal, Transcendence and Upgrade Crystals (2026-12-26)."""
    WIN = type("R", (random.Random,), {"randrange": lambda s, *a: a[0]
                                       if len(a) > 1 else 0})
    LOSE = type("R", (random.Random,), {"randrange": lambda s, *a: a[0]
                                        if len(a) > 1 else 50})

    def spear(self):
        """+7: two buffs, a level 4 STR mod and a level 1 HP mod."""
        s = Weapon("S", "spear", attack=10, rarity="rare", item_level=3)
        s.enhance_attack(2)
        s.enhance_attack(2)
        s.enhance_with_mod(Modifier("STR", 8))
        for n in (6, 7, 9):
            s.improve_mod(0, n)
        s.enhance_with_mod(Modifier("hp", 50))
        self.assertEqual((s.enhancement, s.mods[0].level, s.mods[0].value), (7, 4, 30))
        return s

    def test_removal(self):
        s, purse = self.spear(), Purse(removal_crystals=1)
        self.assertEqual(remove_mod(s, 0, purse).stat, "STR")
        self.assertEqual((s.enhancement, s.mods[0], s.mods[1].stat), (3, None, "hp"))
        self.assertEqual((purse.removal_crystals, purse.gold), (0, 0))
        with self.assertRaises(ValueError):          # empty slot
            remove_mod(s, 0, Purse(removal_crystals=1))
        with self.assertRaises(ValueError):          # no crystal, nothing happens
            remove_mod(s, 1, Purse(gold=10 ** 9, reforging_crystals=5))
        self.assertEqual(s.mods[1].stat, "hp")

    def test_transcendence_keeps_the_level(self):
        for seed in range(60):
            s, purse = self.spear(), Purse(transcendence_crystals=1)
            new = transcend(s, 0, purse, random.Random(seed))
            if new.stat != "extra_attack_extra_attack":
                self.assertEqual((new.level, s.enhancement, len(new.gains)), (4, 7, 3))
            self.assertIs(s.mods[0], new)
            self.assertNotIn(new.stat, ("STR", "hp"))
            self.assertEqual(purse.transcendence_crystals, 0)

    def test_transcendence_into_a_mod_that_cant_be_improved(self):
        s = self.spear()
        only = [p for p in MOD_POOL if p.mod.get("stat") == "extra_attack_extra_attack"]
        s.rarity, s.item_level = "legendary", 5
        new = transcend(s, 0, rich(), random.Random(1), only)
        self.assertEqual((new.stat, new.level, s.enhancement), ("extra_attack_extra_attack", 1, 4))

    def test_polishing_rerolls_every_step(self):
        pool = [PoolMod({"stat": "STR"}, per_level(2, 4)), PoolMod({"stat": "hp"}, per_level(10, 20))]
        low, high = pool[0].range_for("normal", 3)
        seen = set()
        for seed in range(300):
            s, purse = self.spear(), Purse(polishing_crystals=1)
            new = polish_mod(s, 0, purse, random.Random(seed), pool)
            self.assertEqual((new.stat, new.rarity, new.level, s.enhancement), ("STR", "normal", 4, 7))
            self.assertEqual(purse.polishing_crystals, 0)
            first = new.value - sum(new.gains)
            for roll in (first,) + new.gains:
                self.assertTrue(low <= roll <= high)
            self.assertIs(s.mods[0], new)
            seen.add(new.value)
        self.assertTrue(min(seen) < 3 * low + high and max(seen) > 3 * high + low)

    def test_altering_rerolls_the_implicit(self):
        from rpg.base_items import BASE_ITEMS
        from rpg.enhancement import alter_implicit
        from rpg.equipment import item_from_dict
        base = dict((b.name, b) for b in BASE_ITEMS)
        rng = random.Random(3)
        robe = base["Student Robes"].create(5, "epic", 1, rng)        # 3-5% MATK, 8-10 MATK
        robe = item_from_dict(robe.to_dict())
        inherent, seen = dict(robe.inherent), set()
        for _ in range(200):
            alter_implicit(robe, Purse(altering_crystals=1), rng)
            seen.add(tuple(sorted(robe.implicits.items())))
        self.assertEqual(len(seen), 9)                                # both roll, apart
        self.assertEqual(robe.inherent, inherent)
        belt, lines = base["Leather Belt"].create(1, "normal", 1, rng), set()
        first_line = belt.inherent["hp"]
        for _ in range(300):
            alter_implicit(belt, Purse(altering_crystals=1), rng)
            lines.add((belt.inherent["hp"], belt.implicits["physical_defense"]))
        self.assertEqual(lines, set((first_line, n) for n in range(5, 11)))   # only its implicit
        purse = Purse(altering_crystals=1)
        fixed = [b for b in BASE_ITEMS if not b.implicit_can_change(1)]
        self.assertTrue(fixed)
        for item in [b.create(1, "normal", 1, rng) for b in fixed] + [Weapon("X", "sword", attack=5)]:
            with self.assertRaises(ValueError):
                alter_implicit(item, purse, rng)
        self.assertEqual(purse.altering_crystals, 1)                  # none wasted

    def test_every_base_can_be_altered_or_is_refused(self):
        from rpg.base_items import BASE_ITEMS
        from rpg.enhancement import alter_implicit
        rng = random.Random(4)
        for b in BASE_ITEMS:
            if b.implicit_can_change(1):
                item = b.create(3, "rare", 1, rng)
                keys = set(item.implicits)
                alter_implicit(item, Purse(altering_crystals=1), rng)
                self.assertEqual(set(item.implicits), keys)

    def test_polishing_needs_a_range(self):
        # a mod that always rolls the same (Challenger): no crystal wasted
        helm = Equipment("H", "helmet", rarity="legendary", item_level=5)
        entry = [p for p in MOD_POOL if p.mod.get("stat") == "challenger"][0]
        helm.enhance_with_mod(entry.roll(helm, "legendary", random.Random(1)))
        purse = rich()
        with self.assertRaises(ValueError):
            polish_mod(helm, 0, purse)
        self.assertEqual(purse.polishing_crystals, 100)

    def test_upgrade_up_and_down(self):
        s, purse = self.spear(), Purse(upgrade_crystals=9)
        pool = [PoolMod({"stat": "STR"}, per_level(2, 4)), PoolMod({"stat": "hp"}, per_level(10, 20))]
        before = s.mods[0].value
        up = upgrade_mod(s, 0, purse, self.WIN(), pool)
        self.assertEqual((up.level, s.enhancement), (5, 8))
        self.assertGreater(up.value, before)
        down = upgrade_mod(s, 0, purse, self.LOSE(), pool)     # exactly back
        self.assertEqual((down.level, down.value, s.enhancement), (4, before, 7))
        down = upgrade_mod(s, 0, purse, self.LOSE(), pool)     # loses the 9
        self.assertEqual((down.level, down.value, s.enhancement), (3, 21, 6))
        self.assertIsNone(upgrade_mod(s, 1, purse, self.LOSE(), pool))   # level 1: removed
        self.assertEqual((s.mods[1], s.enhancement, purse.upgrade_crystals), (None, 5, 5))

    def test_upgrade_is_half_and_half(self):
        rng, up = random.Random(3), 0
        for _ in range(2000):
            s = self.spear()
            up += upgrade_mod(s, 0, rich(), rng).level == 5
        self.assertAlmostEqual(up / 2000.0, 0.5, delta=0.04)

    def test_upgrade_limits(self):
        s = self.spear()
        s.enhancement = MAX_ENHANCEMENT
        with self.assertRaises(ValueError):
            upgrade_mod(s, 0, rich())
        s = Weapon("S", "spear", attack=10, rarity="epic")
        s.enhance_with_mod(Modifier("extra_attack_extra_attack", 1, rarity="epic"))
        with self.assertRaises(ValueError):          # can't be improved
            upgrade_mod(s, 0, rich())

    def test_gains_are_saved_and_older_items_still_work(self):
        s = self.spear()
        again = Modifier.from_dict(s.mods[0].to_dict())
        self.assertEqual(again.gains, (6, 7, 9))
        s.mods[0] = Modifier("STR", 30, level=4)     # no history: the average, 7
        self.assertEqual(upgrade_mod(s, 0, rich(), self.LOSE()).value, 23)

    def test_unique_is_fixed(self):
        for use in (remove_mod, transcend, upgrade_mod, polish_mod):
            with self.assertRaises(ValueError):
                use(create_item("Elf Queen's Bow"), 0, rich())


if __name__ == "__main__":
    unittest.main()
