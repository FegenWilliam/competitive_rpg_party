import unittest

from tests.example_items import ITEMS, create_item
from rpg.attributes import heavy_hitter_damage
from rpg.character import Character
from rpg.damage import hit_damage, hit_ticks
from rpg.equipment import RARITIES, Equipment, Subweapon, Weapon, can_be_starting_gear, mod_slots_for


class RarityTest(unittest.TestCase):
    def test_mod_slots(self):
        self.assertEqual(RARITIES, ("normal", "rare", "epic", "legendary", "unique"))
        self.assertEqual([mod_slots_for(r) for r in RARITIES], [3, 4, 5, 6, 6])

    def test_tomes_are_always_unique(self):
        tome = Weapon("Codex", "tome", mimics="sword", rarity="normal")
        self.assertEqual(tome.rarity, "unique")
        self.assertEqual(len(tome.mods), 6)

    def test_other_items_can_be_unique(self):
        sword = Weapon("Kingsblade", "sword", rarity="unique")
        helm = Equipment("Crown of Ash", "helmet", rarity="unique")
        dirk = Subweapon("Fang", "dagger", rarity="unique")
        self.assertTrue(all(i.is_unique for i in (sword, helm, dirk)))
        self.assertEqual(len(helm.mods), 6)
        self.assertFalse(create_item("Iron Sword", "legendary").is_unique)

    def test_unique_items_have_no_duplicates(self):
        from rpg.equipment import UniqueRegistry
        registry = UniqueRegistry()
        registry.register(Equipment("Crown of Ash", "helmet", rarity="unique"))
        with self.assertRaises(ValueError):
            registry.register(Equipment("Crown of Ash", "helmet", rarity="unique"))

    def test_tome_damage_type(self):
        tome = Weapon("Codex", "tome", mimics="staff", innate_spell="X", damage_type="physical", attack=10)
        self.assertEqual(tome.damage_type, "physical")
        self.assertEqual(hit_damage({"physical_damage": 5 + 10}, {"physical_defense": 0},
                                    "physical", tome), 15)      # PATK holds the tome's ATK
        with self.assertRaises(ValueError):
            Weapon("Sword", "sword", damage_type="magical")

    def test_items_start_with_empty_slots(self):
        helm = Equipment("Helm", "helmet", rarity="epic")
        self.assertEqual(helm.mods, [None] * 5)

    def test_wrong_slot_count(self):
        with self.assertRaises(ValueError):
            Equipment("Helm", "helmet", mods=[None, None, None, None])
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


class ModifierTest(unittest.TestCase):
    def test_bone_spear(self):
        spear = create_item("Bone Spear+2")
        self.assertEqual(spear.weapon_type, "spear")
        self.assertEqual(spear.requirements, {"STR": 45, "INT": 15})
        self.assertEqual(spear.attack, 34)
        self.assertEqual(spear.rarity, "normal")
        self.assertEqual(spear.mods[0].to_dict(), {"stat": "extra_attack", "value": 2, "level": 2})
        self.assertEqual(spear.mods[1:], [None, None])

    def test_stat_mod_feeds_stats(self):
        c = Character("A")
        base = c.stats()["extra_attack"]
        c.equip(create_item("Bone Spear+2"))
        self.assertEqual(c.stats()["extra_attack"], base + 2)

    def test_attribute_mod_counts_for_requirements(self):
        from rpg.equipment import Modifier
        ring = Equipment("Ring", "ring", mods=[Modifier("STR", 5)])
        c = Character("A")
        c.equip(ring)
        self.assertEqual(c.total_attributes()["STR"], 5)

    def test_gear_extra_attack_powers_heavy_hitter(self):
        from rpg.equipment import Modifier
        c = Character("A", ability_points=100)
        c.allocate("STR", 40)
        c.equip(Weapon("Hatchet", "axe", mods=[Modifier("extra_attack", 2)]))
        self.assertEqual(c.stats()["heavy_hitter_damage"], heavy_hitter_damage(2, 40))

    def test_mods_saved(self):
        c = Character("A")
        c.equip(create_item("Bone Spear+2"))
        spear = Character.from_dict(c.to_dict()).equipment["weapon"]
        self.assertEqual(spear.mods[0].stat, "extra_attack")
        self.assertIsNone(spear.mods[2])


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
        staff = Weapon("Oak Staff", "staff", attack=12, innate_spell="Spark")
        c.equip(staff)
        enemy = {"physical_defense": 0, "magical_defense": 8}
        self.assertEqual(hit_damage(c.stats(), enemy, "magical", staff), 12 + 30 - 8)
        # a staff's ATK doesn't count for physical hits
        self.assertEqual(hit_damage(c.stats(), enemy, "physical", staff), 1)

    def test_sword_atk_not_magical(self):
        sword = create_item("Iron Sword")
        attacker = {"physical_damage": 0, "magical_damage": 10}
        self.assertEqual(hit_damage(attacker, {"magical_defense": 0}, "magical", sword), 10)

    def test_minimum_1(self):
        attacker = {"physical_damage": 5}
        self.assertEqual(hit_damage(attacker, {"physical_defense": 50}, "physical"), 1)

    def test_axe_adds_heavy_hitter(self):
        axe = Weapon("Hatchet", "axe", attack=20)
        attacker = {"physical_damage": 40 + 20, "heavy_hitter_damage": 30}
        defender = {"physical_defense": 10}
        # Heavy Hitter is its own tick and loses defense on its own:
        # (60 - 10) + (30 - 10)
        self.assertEqual(hit_damage(attacker, defender, "physical", axe), 70)
        self.assertEqual(hit_ticks(attacker, defender, "physical", axe), [50, 20])
        self.assertEqual(hit_damage(attacker, defender, "physical", axe,
                                    heavy_hitter_multiplier=2.0), 100)


if __name__ == "__main__":
    unittest.main()


class ButchersAxeTest(unittest.TestCase):
    def test_reference_item(self):
        axe = create_item("Butcher's Axe+3")
        self.assertEqual(axe.weapon_type, "axe")
        self.assertEqual(axe.requirements, {"STR": 120})
        self.assertEqual(axe.name, "Butcher's Axe")
        self.assertEqual(axe.display_name, "Butcher's Axe+3")
        self.assertEqual((axe.base_attack, axe.enhancement_attack, axe.attack), (75, 15, 90))
        self.assertEqual(axe.enhancement, 3)
        self.assertEqual(axe.rarity, "rare")
        self.assertEqual(len(axe.mods), 4)
        self.assertEqual(axe.mods[2:], [None, None])

    def test_str_mod_counts_toward_its_own_requirement(self):
        c = Character("Brute")
        c.allocate("STR", 100)
        c.equip(create_item("Butcher's Axe+3"))
        self.assertEqual(c.total_attributes()["STR"], 120)
        self.assertEqual(c.unmet_requirements(), {})

    def test_heavy_hitter(self):
        c = Character("Brute")
        c.allocate("STR", 100)
        c.equip(create_item("Butcher's Axe+3"))
        stats = c.stats()
        # 1 extra attack from the mod, 120 STR
        heavy = heavy_hitter_damage(1, 120)
        self.assertEqual(stats["heavy_hitter_damage"], heavy)
        self.assertEqual(stats["attacks_per_turn"], 1)
        # 90 ATK + 120 phys damage + Heavy Hitter - 0 defense
        self.assertEqual(hit_damage(stats, {"physical_defense": 0},
                                    "physical", c.equipment["weapon"]), 210 + heavy)


class EnhancementTest(unittest.TestCase):
    def test_display_name(self):
        self.assertEqual(create_item("Iron Sword").display_name, "Iron Sword")
        self.assertEqual(create_item("Bone Spear+2").display_name, "Bone Spear+2")

    def test_saved(self):
        c = Character("A")
        c.equip(create_item("Butcher's Axe+3"))
        axe = Character.from_dict(c.to_dict()).equipment["weapon"]
        self.assertEqual((axe.display_name, axe.base_attack, axe.attack),
                         ("Butcher's Axe+3", 75, 90))
        helm = Equipment("Helm", "helmet", enhancement=1)
        from rpg.equipment import item_from_dict
        self.assertEqual(item_from_dict(helm.to_dict()).display_name, "Helm+1")

    def test_negative(self):
        with self.assertRaises(ValueError):
            Equipment("Helm", "helmet", enhancement=-1)


class EnhanceStepTest(unittest.TestCase):
    def test_bone_spear_from_scratch(self):
        spear = Weapon("Bone Spear", "spear", {"STR": 45, "INT": 15}, attack=34)
        spear.enhance_with_mod({"stat": "extra_attack", "value": 1})
        spear.enhance_with_mod({"stat": "extra_attack", "value": 1})
        self.assertEqual(spear.display_name, "Bone Spear+2")
        self.assertEqual(without_history(spear)["mods"], create_item("Bone Spear+2").to_dict()["mods"])
        self.assertEqual(spear.mods[1:], [None, None])

    def test_butchers_axe_from_scratch(self):
        axe = Weapon("Butcher's Axe", "axe", {"STR": 120}, attack=75, rarity="rare")
        axe.enhance_with_mod({"stat": "extra_attack", "value": 1})
        axe.enhance_with_mod({"stat": "STR", "value": 20})
        axe.enhance_attack(15)
        self.assertEqual(axe.to_dict(), create_item("Butcher's Axe+3").to_dict())

    def test_no_empty_slot(self):
        helm = Equipment("Helm", "helmet", mods=[{"stat": "hp", "value": 1},
                                                 {"stat": "mp", "value": 1},
                                                 {"stat": "VIT", "value": 1}])
        helm.enhance_with_mod({"stat": "hp", "value": 5})   # improves, fine
        self.assertEqual(helm.mods[0].value, 6)
        with self.assertRaises(ValueError):
            helm.enhance_with_mod({"stat": "STR", "value": 1})


class SwirlingStaffTest(unittest.TestCase):
    def test_reference_item(self):
        staff = create_item("Swirling Staff+2")
        self.assertEqual(staff.display_name, "Swirling Staff+2")
        self.assertEqual((staff.weapon_type, staff.attack, staff.element),
                         ("staff", 60, "wind"))
        self.assertEqual(staff.requirements, {"INT": 150})
        self.assertEqual(staff.innate_spell, "Gale")
        self.assertEqual(staff.damage_type, "magical")
        self.assertEqual(staff.mods[2], None)

    def test_skill_mod_does_not_touch_own_stats(self):
        c = Character("Mage")
        c.allocate("INT", 100)
        plain = c.stats()
        c.equip(create_item("Swirling Staff+2"))
        stats = c.stats()
        self.assertEqual(stats["magical_defense"], plain["magical_defense"])
        self.assertEqual(stats["mp"], plain["mp"] + 50)
        self.assertEqual(c.skills(), ["Gust", "Heal", "Gale"])   # Wind spells + healing
        self.assertEqual(c.basic_attack(), "Bolt")

    def test_skill_mods(self):
        staff = create_item("Swirling Staff+2")
        (mod,) = staff.skill_mods("innate_spell")
        self.assertEqual((mod.stat, mod.value), ("magical_defense", -10))

    def test_saved(self):
        c = Character("Mage")
        c.equip(create_item("Swirling Staff+2"))
        staff = Character.from_dict(c.to_dict()).equipment["weapon"]
        self.assertEqual(staff.to_dict(), create_item("Swirling Staff+2").to_dict())

    def test_repeated_skill_mod_improves(self):
        staff = Weapon("Staff", "staff", innate_spell="Gale")
        staff.enhance_with_mod({"stat": "magical_defense", "value": -10, "applies_to": "innate_spell"})
        staff.enhance_with_mod({"stat": "magical_defense", "value": -5, "applies_to": "innate_spell"})
        staff.enhance_with_mod({"stat": "magical_defense", "value": 5})   # a different mod
        self.assertEqual(staff.mods[0].value, -15)
        self.assertTrue(staff.mods[1].is_stat)


class ElementTest(unittest.TestCase):
    def test_staff_only(self):
        self.assertEqual(Weapon("S", "staff", innate_spell="Gale", element="Wind").element, "wind")
        for wtype in ("sword", "spear", "axe", "bow"):
            with self.assertRaises(ValueError):
                Weapon("W", wtype, element="wind")


class QuiverElementTest(unittest.TestCase):
    def test_quivers_can_have_one(self):
        from rpg.equipment import item_from_dict
        quiver = Subweapon("Ember Quiver", "quiver", element="Fire")
        self.assertEqual(quiver.element, "fire")
        self.assertEqual(item_from_dict(quiver.to_dict()).element, "fire")
        for stype, extra in (("dagger", {}), ("orb", {}), ("mark", {"mark_type": "nimble"})):
            with self.assertRaises(ValueError):
                Subweapon("X", stype, element="fire", **extra)


def without_history(item):
    """Saved, without what each mod level added (the hand-written examples
    don't have it)."""
    d = item.to_dict()
    for m in d["mods"]:
        if m:
            m.pop("gains", None)
    return d


def _archer(quiver=None):
    c = Character("Queen")
    c.allocate("DEX", 100)
    c.equip(create_item("Elf Queen's Bow"))
    if quiver is not None:
        c.equip(quiver)
    return c


class ElfQueensBowTest(unittest.TestCase):
    def test_reference_item(self):
        bow = create_item("Elf Queen's Bow")
        self.assertEqual((bow.weapon_type, bow.attack, bow.rarity, len(bow.mods)),
                         ("bow", 45, "unique", 6))
        self.assertTrue(bow.is_unique)
        self.assertEqual((bow.barrage_gain, bow.barrage_cap, bow.barrage_save), (1, 20, 20))
        self.assertEqual(bow.requirements, {"DEX": 300})

    def test_max_barrage_gain(self):
        quiver = Subweapon("Q", "quiver", barrage_bonus={"gain": 3, "cap": 5, "save": 1})
        self.assertEqual(_archer(quiver).barrage(), (1, 25, 21))

    def test_sets_quiver_element(self):
        self.assertEqual(_archer(Subweapon("Q", "quiver", element="fire")).quiver_element(), "elven")
        self.assertEqual(_archer(Subweapon("Q", "quiver")).quiver_element(), "elven")
        self.assertIsNone(_archer().quiver_element())   # no quiver

    def test_physical_damage_mod(self):
        c = _archer()
        plain = Character("B")
        plain.allocate("DEX", 100)
        plain.equip(Weapon("Plain Bow", "bow"))
        # 100 DEX with a bow = 200 phys damage, +25 from the mod, + the bow's
        # ATK (45 + half of MATK)
        stats = c.stats()
        self.assertEqual(stats["physical_damage"], 225 + 45 + stats["magical_damage"] // 2)
        self.assertEqual(plain.stats()["physical_damage"], 200)

    def test_defense_bypass_and_magic_to_attack(self):
        bow = create_item("Elf Queen's Bow")
        # PATK 100 + bow ATK (45 + 30 // 2 = 60) = 160; defense 50 - 20 bypass = 30
        attacker = {"physical_damage": 160, "magical_damage": 30}
        self.assertEqual(hit_damage(attacker, {"physical_defense": 50}, "physical", bow), 130)
        # bypass never makes defense negative: 10 defense -> 0
        self.assertEqual(hit_damage(attacker, {"physical_defense": 10}, "physical", bow), 160)
        # magical hits bypass too (ATK is physical, so it doesn't count)
        self.assertEqual(hit_damage(attacker, {"magical_defense": 25}, "magical", bow), 25)

    def test_saved(self):
        c = _archer()
        bow = Character.from_dict(c.to_dict()).equipment["weapon"]
        self.assertEqual(bow.to_dict(), create_item("Elf Queen's Bow").to_dict())


class ElvenBonusTest(unittest.TestCase):
    def test_bonus(self):
        from rpg.damage import elven_bonus_damage
        bow = create_item("Elf Queen's Bow")
        attacker = {"physical_damage": 225 + 45, "magical_damage": 0}
        # 100% of ATK = 45 bow ATK + 225; MDEF 50 - 20 bypass = 30
        self.assertEqual(elven_bonus_damage(attacker, {"magical_defense": 50}, bow, "elven"), 240)
        self.assertEqual(elven_bonus_damage(attacker, {"magical_defense": 10}, bow, "elven"), 270)
        self.assertEqual(elven_bonus_damage(attacker, {"magical_defense": 999}, bow, "elven"), 13)  # 5%
        self.assertEqual(elven_bonus_damage(attacker, {"magical_defense": 0}, bow, "fire"), 0)

    def test_full_archer(self):
        from rpg.damage import elven_bonus_damage
        c = _archer(Subweapon("Q", "quiver"))
        stats = c.stats()
        bow = c.equipment["weapon"]
        enemy = {"physical_defense": 50, "magical_defense": 50}
        # 100 DEX with a bow also gives 200 magical damage -> ATK 45 + 100.
        # 145 bow ATK + 225 = 370 ATK - (50 - 20) = 340; Elven: 370 - 30 = 340
        self.assertEqual(stats["magical_damage"], 200)
        self.assertEqual(hit_damage(stats, enemy, "physical", bow), 340)
        self.assertEqual(elven_bonus_damage(stats, enemy, bow, c.quiver_element()), 340)

    def test_rare_loot_only(self):
        from rpg.equipment import can_be_starting_gear
        self.assertFalse(can_be_starting_gear(create_item("Elf Queen's Bow")))


class TomeOfVolcanoTest(unittest.TestCase):
    def test_reference_item(self):
        from rpg.equipment import can_be_starting_gear
        tome = create_item("Tome of Volcano")
        self.assertEqual((tome.weapon_type, tome.attack, tome.element, tome.innate_spell),
                         ("tome", 60, "fire", "Volcano"))
        self.assertEqual(tome.requirements, {"STR": 100, "INT": 200})
        self.assertEqual((tome.rarity, tome.kind, len(tome.mods)), ("unique", "weapon", 6))
        self.assertFalse(can_be_starting_gear(tome))
        self.assertEqual(tome.effects("after_innate_spell_gain"),
                         [{"INT": 100}, {"magical_defense": 250}])

    def test_grants_its_skill(self):
        c = Character("Pyro")
        c.equip(create_item("Tome of Volcano"))
        self.assertIn("Volcano", c.skills())

    def test_only_staffs_have_one(self):
        Weapon("Stick", "staff")                  # optional since 2026-12-21
        with self.assertRaises(ValueError):
            Weapon("Blade", "sword", innate_spell="Slash")

    def test_saved(self):
        c = Character("Pyro")
        c.equip(create_item("Tome of Volcano"))
        tome = Character.from_dict(c.to_dict()).equipment["weapon"]
        self.assertEqual(tome.to_dict(), create_item("Tome of Volcano").to_dict())


class TomeMimicTest(unittest.TestCase):
    def test_volcano_acts_as_staff(self):
        tome = create_item("Tome of Volcano")
        self.assertEqual((tome.mimics, tome.acts_as), ("staff", "staff"))
        self.assertEqual(tome.attack_range, (1, 2))
        self.assertEqual(tome.damage_type, "magical")
        c = Character("Pyro")
        c.equip(tome)
        self.assertEqual(c.basic_attack(), "Bolt")
        self.assertEqual(c.weapon_type(), "staff")

    def test_every_main_tome_mimics(self):
        with self.assertRaises(ValueError):
            Weapon("Blank", "tome", attack_range=(1, 1))
        with self.assertRaises(ValueError):
            Weapon("Loop", "tome", mimics="tome")
        with self.assertRaises(ValueError):
            Weapon("Sword", "sword", mimics="axe")

    def test_gets_the_mimicked_type_s_things(self):
        sword_tome = Weapon("Blade Codex", "tome", mimics="sword", cleave=2)
        self.assertEqual((sword_tome.cleave, sword_tome.attack_range), (2, (0, 1)))
        with self.assertRaises(ValueError):
            Weapon("Blade Codex", "tome", mimics="sword", element="fire")
        Weapon("Ember Codex", "tome", mimics="staff")    # innate optional now
        bow_tome = Weapon("Wind Codex", "tome", mimics="bow")
        self.assertEqual((bow_tome.barrage_gain, bow_tome.barrage_cap), (1, 2))
        c = Character("Archer")
        c.equip(bow_tome)
        c.equip(Subweapon("Q", "quiver", barrage_bonus={"cap": 1}))   # bow-tome takes quivers
        self.assertEqual(c.barrage(), (1, 3, 0))

    def test_axe_tome_is_an_axe(self):
        c = Character("Brute")
        c.allocate("STR", 40)
        c.attributes["AGI"] = 100
        c.equip(Weapon("Brute Codex", "tome", mimics="axe"))
        self.assertEqual(c.stats()["heavy_hitter_damage"], heavy_hitter_damage(2, 40))

    def test_still_a_tome(self):
        tome = Weapon("Codex", "tome", mimics="spear", attack_range=(3, 2), damage_type="magical")
        self.assertEqual((tome.attack_range, tome.damage_type, tome.rarity), ((3, 2), "magical", "unique"))
        self.assertFalse(can_be_starting_gear(tome))


class MythrilDaggerTest(unittest.TestCase):
    def test_reference_item(self):
        dagger = create_item("Mythril Dagger+3")
        self.assertEqual((dagger.subweapon_type, dagger.attack, dagger.display_name),
                         ("dagger", 35, "Mythril Dagger+3"))
        self.assertEqual(dagger.requirements, {"STR/DEX": 45})
        self.assertEqual(dagger.unmet_requirements({"STR": 10, "DEX": 45}), {})
        self.assertEqual(dagger.unmet_requirements({"STR": 40, "DEX": 30}),
                         {"STR/DEX": (45, 40)})
        self.assertEqual((dagger.effects("armor_break"), dagger.effects("poison")),
                         ([20], [20]))
        self.assertEqual(dagger.mods[2], None)

    def test_follow_up_hit_uses_dagger_atk(self):
        dagger = create_item("Mythril Dagger+3")
        c = Character("T")
        c.allocate("STR", 25)
        own = c.stats()["physical_damage"]
        # the Follow Up hit counts the dagger's ATK instead of the main weapon's
        self.assertEqual(c.stats(attack_weapon=dagger)["physical_damage"], own + 35)
        self.assertEqual(hit_damage({"physical_damage": 50 + 35}, {"physical_defense": 10},
                                    "physical", dagger), 75)

    def test_poison_is_true_damage(self):
        from rpg.damage import true_damage
        dagger = create_item("Mythril Dagger+3")
        self.assertEqual(true_damage(sum(dagger.effects("poison"))), 20)

    def test_built_step_by_step(self):
        dagger = Subweapon("Mythril Dagger", "dagger", {"STR/DEX": 45}, attack=35)
        dagger.enhance_with_mod({"effect": "armor_break", "value": 10})
        dagger.enhance_with_mod({"effect": "armor_break", "value": 10})
        dagger.enhance_with_mod({"effect": "poison", "value": 20})
        self.assertEqual(without_history(dagger), create_item("Mythril Dagger+3").to_dict())

    def test_only_daggers_have_atk(self):
        with self.assertRaises(ValueError):
            Subweapon("Orb", "orb", attack=5)


class LeatherQuiverTest(unittest.TestCase):
    def test_reference_item(self):
        quiver = create_item("Leather Quiver+1")
        self.assertEqual((quiver.bow_attack, quiver.element, quiver.rarity, len(quiver.mods)),
                         (12, None, "legendary", 6))
        self.assertEqual(quiver.requirements, {"DEX": 25})

    def test_on_a_bow(self):
        c = Character("Archer")
        c.equip(Weapon("Bow", "bow", attack=20))
        c.equip(create_item("Leather Quiver+1"))
        self.assertEqual(c.barrage(), (1, 3, 0))        # +1 max barrage stack
        self.assertEqual(c.weapon_attack_bonus(), 12)
        # bow 20 + quiver 12, in PATK
        self.assertEqual(c.stats()["physical_damage"], Character("B").stats()["physical_damage"] + 32)

    def test_saved(self):
        for name in ("Leather Quiver+1", "Mythril Dagger+3"):
            from rpg.equipment import item_from_dict
            item = create_item(name)
            self.assertEqual(item_from_dict(item.to_dict()).to_dict(), item.to_dict())


class ArmorBreakTest(unittest.TestCase):
    def test_every_hit_stacks_on_that_enemy(self):
        from rpg.weapon_mechanics import ArmorBreakTracker
        tracker = ArmorBreakTracker()
        dagger = create_item("Mythril Dagger+3")
        (amount,) = dagger.effects("armor_break")
        for _ in range(3):
            tracker.hit("enemy 5", amount)
        self.assertEqual(tracker.defense("enemy 5", 100), 40)
        self.assertEqual(tracker.defense("enemy 4", 100), 100)   # other enemies untouched
        tracker.hit("enemy 5", amount)
        tracker.hit("enemy 5", amount)
        self.assertEqual(tracker.defense("enemy 5", 50), 0)      # never below 0


class GlowingOrbTest(unittest.TestCase):
    def test_reference_item(self):
        orb = create_item("Glowing Orb+1")
        self.assertEqual((orb.subweapon_type, orb.display_name, orb.requirements),
                         ("orb", "Glowing Orb+1", {"INT": 150}))
        self.assertEqual(orb.total_stat_bonuses(),
                         {"mp": 250, "magical_defense": 25, "magical_damage": 5})

    def test_on_a_mage(self):
        c = Character("Mage")
        c.allocate("INT", 100)
        before = c.stats()
        c.equip(create_item("Glowing Orb+1"))
        after = c.stats()
        self.assertEqual(after["mp"] - before["mp"], 250)
        self.assertEqual(after["magical_defense"] - before["magical_defense"], 25)
        self.assertEqual(after["magical_damage"] - before["magical_damage"], 5)
        self.assertEqual(c.unmet_requirements(), {"subweapon": {"INT": (150, 100)}})


class NimbleMarkTest(unittest.TestCase):
    def test_reference_item(self):
        mark = create_item("Mark of The Nimble III")
        self.assertEqual((mark.subweapon_type, mark.mark_type, mark.requirements, len(mark.mods)),
                         ("mark", "nimble", {}, 3))

    def test_on_a_character(self):
        c = Character("Scout")
        c.allocate("VIT", 40)          # 45 phys defense, 15 mag defense
        c.equip(create_item("Mark of The Nimble III"))
        stats = c.stats()
        self.assertEqual(stats["movement"], 7)
        self.assertEqual(stats["physical_defense"], 0)   # 45 - 50, floored at 0
        self.assertEqual(stats["magical_defense"], 0)
