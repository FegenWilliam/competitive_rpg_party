import unittest

from rpg.character import Character
from rpg.damage import hit_damage
from rpg.equipment import Weapon
from rpg import skills as skills_module
from rpg.skills import (SPELL, WEAPON_ART, Skill, get_skill, skill_damage, spells,
                        weapon_arts)


class SkillTest(unittest.TestCase):
    def test_categories(self):
        with self.assertRaises(ValueError):
            Skill("X", "ultimate", 0, "")
        with self.assertRaises(ValueError):
            Skill("X", WEAPON_ART, 0, "")              # needs a weapon type
        with self.assertRaises(ValueError):
            Skill("X", SPELL, 0, "", weapon_type="axe")
        with self.assertRaises(ValueError):
            Skill("X", SPELL, -1, "")

    def test_unknown(self):
        with self.assertRaises(KeyError):
            get_skill("Nope")


class HeavyStrikeTest(unittest.TestCase):
    def setUp(self):
        self.skill = get_skill("Heavy Strike")

    def test_definition(self):
        self.assertEqual(self.skill.category, WEAPON_ART)
        self.assertEqual(self.skill.weapon_type, "axe")
        self.assertEqual(self.skill.mp_cost, 10)
        self.assertEqual(self.skill.level, 1)
        self.assertEqual(self.skill.damage_type, "physical")
        self.assertEqual(self.skill.damage_percent, 122)
        self.assertFalse(self.skill.fills_extra_attack_meter)
        self.assertEqual(self.skill.heavy_hitter_multiplier, 1.4)

    def test_needs_an_axe(self):
        self.assertTrue(self.skill.can_use("axe", 10))
        self.assertFalse(self.skill.can_use("sword", 100))
        self.assertFalse(self.skill.can_use(None, 100))

    def test_needs_mp(self):
        self.assertFalse(self.skill.can_use("axe", 9))
        self.assertIn("MP", self.skill.unusable_reason("axe", 9))

    def test_heavy_hitter_bonus(self):
        axe = Weapon("Axe", "axe", attack=20)
        c = Character("A", attributes={"STR": 40, "AGI": 10})
        c.equip(axe)
        stats = c.stats()
        enemy = {"physical_defense": 0, "magical_defense": 0}
        hh = stats["heavy_hitter_damage"]
        self.assertGreater(hh, 0)
        basic = hit_damage(stats, enemy, "physical", axe)
        strike = hit_damage(stats, enemy, "physical", axe,
                            heavy_hitter_multiplier=self.skill.heavy_hitter_multiplier)
        self.assertEqual(strike - basic, int(hh * 1.4) - hh)    # +40% Heavy Hitter
        self.assertGreater(skill_damage(self.skill, stats, enemy, axe), strike)   # 122%


class WeaponArtsTest(unittest.TestCase):
    def test_level_one_arts_by_equipping(self):
        c = Character("A")
        self.assertEqual(c.skills(), [])
        c.equip(Weapon("Axe", "axe", attack=20))
        self.assertEqual(c.skills(), ["Heavy Strike"])
        c.unequip("weapon")
        self.assertEqual(c.skills(), [])

    def test_by_level(self):
        self.assertEqual(weapon_arts("axe", 1), ["Heavy Strike"])
        self.assertEqual(weapon_arts("sword", 1), ["Spin Slash"])
        self.assertEqual(weapon_arts("spear", 1), ["Puncture"])

    def test_axe_tome_gets_axe_arts(self):
        tome = Weapon("Tome of Axes", "tome", mimics="axe", attack=10,
                      damage_type="physical")
        c = Character("A")
        c.equip(tome)
        self.assertIn("Heavy Strike", c.skills())

    def test_level_starts_at_one(self):
        with self.assertRaises(ValueError):
            Skill("X", WEAPON_ART, 0, "", weapon_type="axe", level=0)


class BoltTest(unittest.TestCase):
    def test_basic_attack_not_a_spell(self):
        from rpg.skills import BASIC_ATTACK
        bolt = get_skill("Bolt")
        self.assertEqual(bolt.category, BASIC_ATTACK)
        self.assertEqual(bolt.mp_cost, 0)
        self.assertTrue(bolt.fills_extra_attack_meter)
        self.assertIsNone(bolt.arts_type)

    def test_needs_a_staff(self):
        bolt = get_skill("Bolt")
        self.assertTrue(bolt.can_use("staff", 0))      # a staff-tome gives "staff" too
        self.assertFalse(bolt.can_use("sword", 100))
        self.assertFalse(bolt.can_use(None, 100))

    def test_spells_need_a_staff(self):
        self.assertFalse(get_skill("Shake").can_use("sword", 100))
        self.assertTrue(get_skill("Shake").can_use("staff", 100, "earth"))


class BoltDamageTest(unittest.TestCase):
    def test_110_percent_matk_with_staff_atk(self):
        staff = Weapon("Staff", "staff", attack=60, innate_spell="Gale", element="wind")
        attacker = {"magical_damage": 50 + 60, "physical_damage": 0}   # MATK holds the staff ATK
        enemy = {"physical_defense": 0, "magical_defense": 10}
        # 110% of (60 staff ATK + 50 MATK) = 121, - 10 MDEF
        self.assertEqual(skill_damage(get_skill("Bolt"), attacker, enemy, staff), 111)

    def test_rounds_down(self):
        staff = Weapon("Staff", "staff", attack=0, innate_spell="Gale")
        attacker = {"magical_damage": 15}
        enemy = {"magical_defense": 0}
        self.assertEqual(skill_damage(get_skill("Bolt"), attacker, enemy, staff), 16)

    def test_no_damage_skill(self):
        with self.assertRaises(ValueError):
            skill_damage(Skill("Buff", SPELL, 5, ""), {}, {})


class ElementSpellsTest(unittest.TestCase):
    def setUp(self):
        self.added = Skill("Breeze", SPELL, 5, "", element="wind",
                           damage_type="magical", damage_percent=100)
        skills_module.SKILLS["Breeze"] = self.added

    def tearDown(self):
        del skills_module.SKILLS["Breeze"]

    def test_by_staff_element(self):
        self.assertEqual(spells("wind"), ["Breeze", "Gust"])
        self.assertEqual(spells("fire"), ["Fireball"])
        self.assertNotIn("Bolt", spells(None))

    def test_staff_gives_its_element_spells(self):
        c = Character("A")
        c.equip(Weapon("Wind Staff", "staff", attack=10, innate_spell="Gale", element="wind"))
        self.assertEqual(c.skills(), ["Breeze", "Gust", "Mini-Heal", "Gale"])
        c.equip(Weapon("Plain Staff", "staff", attack=10, innate_spell="Gale"))
        self.assertEqual(c.skills(), ["Mini-Heal", "Gale"])

    def test_arts_have_no_element(self):
        with self.assertRaises(ValueError):
            Skill("X", WEAPON_ART, 0, "", weapon_type="axe", element="wind")


class ArtsLevelTest(unittest.TestCase):
    def setUp(self):
        self.extra = {
            "Cleaver": Skill("Cleaver", WEAPON_ART, 20, "", weapon_type="axe", level=2,
                             damage_type="physical", damage_percent=150),
            "Breeze": Skill("Breeze", SPELL, 5, "", element="wind"),
            "Tempest": Skill("Tempest", SPELL, 15, "", element="wind", level=2),
        }
        skills_module.SKILLS.update(self.extra)

    def tearDown(self):
        for name in self.extra:
            del skills_module.SKILLS[name]

    def test_every_type_starts_at_one(self):
        c = Character("A")
        self.assertEqual(c.arts_level("axe"), 1)
        self.assertEqual(c.arts_level("fire magic"), 1)

    def test_arts_type(self):
        self.assertEqual(get_skill("Heavy Strike").arts_type, "axe")
        self.assertEqual(get_skill("Breeze").arts_type, "wind magic")
        self.assertIsNone(get_skill("Bolt").arts_type)

    def test_level_unlocks_more_arts(self):
        c = Character("A")
        c.equip(Weapon("Axe", "axe", attack=20))
        self.assertEqual(c.skills(), ["Heavy Strike"])
        c.arts_levels["axe"] = 2
        self.assertEqual(c.skills(), ["Cleaver", "Heavy Strike"])

    def test_wind_and_fire_magic_are_separate(self):
        c = Character("A", arts_levels={"fire magic": 5})
        c.equip(Weapon("Wind Staff", "staff", attack=10, innate_spell="Gale", element="wind"))
        self.assertEqual(c.skills(), ["Breeze", "Gust", "Mini-Heal", "Gale"])
        c.arts_levels["wind magic"] = 2
        self.assertEqual(c.skills(), ["Breeze", "Gust", "Tempest", "Mini-Heal", "Gale"])

    def test_spell_needs_its_element(self):
        breeze = get_skill("Breeze")
        self.assertTrue(breeze.can_use("staff", 10, "wind"))
        self.assertFalse(breeze.can_use("staff", 10, "fire"))
        self.assertIn("wind staff", breeze.unusable_reason("staff", 10, "fire"))
        self.assertTrue(get_skill("Bolt").can_use("staff", 0, "fire"))

    def test_saved(self):
        c = Character("A", arts_levels={"axe": 3, "wind magic": 2})
        loaded = Character.from_dict(c.to_dict())
        self.assertEqual(loaded.arts_level("axe"), 3)
        self.assertEqual(loaded.arts_level("wind magic"), 2)
        self.assertEqual(loaded.arts_level("sword"), 1)


class GustTest(unittest.TestCase):
    def test_definition(self):
        gust = get_skill("Gust")
        self.assertEqual((gust.category, gust.element, gust.mp_cost), (SPELL, "wind", 15))
        self.assertEqual(gust.damage_percent, 90)

    def test_three_tiles_in_front(self):
        from rpg.skills import area_tiles
        self.assertEqual(area_tiles(get_skill("Gust"), (3, 4), (2, 4)), [(2, 3), (2, 4), (2, 5)])
        # aim at an enemy further up the same column: same tiles
        self.assertEqual(area_tiles(get_skill("Gust"), (3, 4), (1, 4)), [(2, 3), (2, 4), (2, 5)])

    def test_pointed_like_knockback(self):
        from rpg.skills import area_tiles
        # caster middle row col 6 (index 5), target to its left
        self.assertEqual(area_tiles(get_skill("Gust"), (2, 5), (2, 4)), [(1, 4), (2, 4), (3, 4)])
        # target to its right
        self.assertEqual(area_tiles(get_skill("Gust"), (2, 5), (2, 6)), [(1, 6), (2, 6), (3, 6)])

    def test_no_diagonal_aim(self):
        from rpg.skills import area_tiles, can_target
        with self.assertRaises(ValueError):
            area_tiles(get_skill("Gust"), (3, 4), (2, 5))
        self.assertFalse(can_target(get_skill("Gust"), (3, 4), (2, 5)))
        self.assertTrue(can_target(get_skill("Gust"), (3, 4), (1, 4)))

    def test_edge(self):
        from rpg.skills import area_tiles
        self.assertEqual(area_tiles(get_skill("Gust"), (3, 0), (2, 0)), [(2, 0), (2, 1)])

    def test_enemy_faces_down(self):
        from rpg.skills import area_tiles
        self.assertEqual(area_tiles(get_skill("Gust"), (1, 4), (2, 4)),
                         [(2, 3), (2, 4), (2, 5)])

    def test_single_target_has_no_area(self):
        from rpg.skills import area_tiles
        with self.assertRaises(ValueError):
            area_tiles(get_skill("Shake"), (3, 4), (2, 4))


class ShakeTest(unittest.TestCase):
    def test_definition(self):
        shake = get_skill("Shake")
        self.assertEqual((shake.category, shake.element, shake.mp_cost), (SPELL, "earth", 15))
        self.assertEqual((shake.damage_percent, shake.landed_stagger), (110, 1))
        self.assertIsNone(shake.area)


class StandardDamageTest(unittest.TestCase):
    def test_basic_attack_is_100_percent(self):
        sword = Weapon("Sword", "sword", attack=16)
        attacker = {"physical_damage": 20 + 16}      # PATK holds the sword's ATK
        enemy = {"physical_defense": 6}
        self.assertEqual(hit_damage(attacker, enemy, "physical", sword), 30)

    def test_percent_includes_weapon_atk(self):
        staff = Weapon("Staff", "staff", attack=50, innate_spell="Gale", element="water")
        # 120% of (50 + 100) = 180
        self.assertEqual(skill_damage(get_skill("Push"), {"magical_damage": 100 + 50},
                                      {"magical_defense": 0}, staff), 180)


class TargetingTest(unittest.TestCase):
    def test_push_targets_anyone_in_range(self):
        from rpg.skills import can_target
        push = get_skill("Push")
        self.assertFalse(push.is_self)
        self.assertTrue(can_target(push, (3, 4), (2, 5)))
        self.assertTrue(can_target(push, (3, 4), (2, 4)))
        self.assertTrue(can_target(push, (2, 5), (2, 4)))

    def test_untied_spells_can_go_diagonal(self):
        from rpg.skills import can_target
        for name in ("Shake", "Gale", "Bolt"):
            self.assertFalse(get_skill(name).is_self)
            self.assertTrue(can_target(get_skill(name), (3, 4), (2, 5)))


class GaleTest(unittest.TestCase):
    def test_definition(self):
        gale = get_skill("Gale")
        self.assertEqual((gale.element, gale.mp_cost, gale.innate), ("wind", 35, True))
        self.assertIsNone(gale.arts_type)          # comes with the staff
        self.assertNotIn("Gale", spells("wind"))

    def test_nine_tiles_around_chosen_center(self):
        from rpg.skills import centered_area_tiles
        tiles = centered_area_tiles(get_skill("Gale"), (1, 4))
        self.assertEqual(len(tiles), 9)
        self.assertIn((0, 3), tiles)
        self.assertIn((2, 5), tiles)

    def test_corner(self):
        from rpg.skills import centered_area_tiles
        self.assertEqual(sorted(centered_area_tiles(get_skill("Gale"), (0, 0))),
                         [(0, 0), (0, 1), (1, 0), (1, 1)])

    def test_damage_90_percent(self):
        staff = Weapon("Staff", "staff", attack=50, innate_spell="Gale", element="wind")
        # 90% of (50 + 50) = 90
        self.assertEqual(skill_damage(get_skill("Gale"), {"magical_damage": 50 + 50},
                                      {"magical_defense": 0}, staff), 90)


class VolcanoTest(unittest.TestCase):
    def test_definition(self):
        volcano = get_skill("Volcano")
        self.assertEqual((volcano.element, volcano.mp_cost, volcano.level),
                         ("fire", 100, 15))
        self.assertTrue(volcano.all_enemies and not volcano.innate)   # learned too

    def test_from_the_tome(self):
        from tests.example_items import create_item
        c = Character("A")
        c.equip(create_item("Tome of Volcano"))
        self.assertIn("Volcano", c.skills())
        self.assertEqual(c.skills().count("Volcano"), 1)


class TomeOfVolcanoTest(unittest.TestCase):
    def setUp(self):
        from tests.example_items import create_item
        self.tome = create_item("Tome of Volcano")
        self.volcano = get_skill("Volcano")

    def test_350_percent(self):
        plain = Weapon("Fire Staff", "staff", attack=60, innate_spell="Volcano", element="fire")
        # 350% of (60 + 40) - 50 MDEF
        self.assertEqual(skill_damage(self.volcano, {"magical_damage": 40 + 60},
                                      {"magical_defense": 50}, plain), 300)

    def test_half_mp(self):
        from rpg.skills import skill_mp_cost
        self.assertEqual(skill_mp_cost(self.volcano), 100)
        self.assertEqual(skill_mp_cost(self.volcano, self.tome), 50)

    def test_double_damage_ignoring_defense(self):
        # 350% of (60 tome ATK + 40), x2 (Deals Double Damage), defense ignored
        self.assertEqual(skill_damage(self.volcano, {"magical_damage": 40 + 60},
                                      {"magical_defense": 500}, self.tome), 700)

    def test_mods_only_for_its_innate_spell(self):
        from rpg.skills import skill_mp_cost
        self.assertEqual(skill_mp_cost(get_skill("Gale"), self.tome), 35)
        self.assertEqual(skill_damage(get_skill("Bolt"), {"magical_damage": 40 + 60},
                                      {"magical_defense": 10}, self.tome), 100)


class MiniHealTest(unittest.TestCase):
    def test_40_plus_5_percent_matk(self):
        from rpg.skills import heal_amount
        staff = Weapon("Staff", "staff", attack=100, innate_spell="Gale")
        # 40 + 5% of (100 + 100)
        self.assertEqual(heal_amount(get_skill("Mini-Heal"), {"magical_damage": 100 + 100}, staff), 50)
        self.assertEqual(heal_amount(get_skill("Mini-Heal"), {"magical_damage": 19}), 40)
        with self.assertRaises(ValueError):
            heal_amount(get_skill("Bolt"), {"magical_damage": 10})

    def test_definition(self):
        heal = get_skill("Mini-Heal")
        self.assertEqual((heal.mp_cost, heal.heal, heal.level, heal.element), (20, 40, 1, None))
        self.assertEqual(heal.arts_type, "holy magic")

    def test_old_saves_keep_their_healing_level(self):
        from rpg.character import Character
        data = Character("Mia", arts_levels={"holy magic": 7}).to_dict()
        data["arts_levels"] = {"healing magic": 7}
        self.assertEqual(Character.from_dict(data).arts_level("holy magic"), 7)
        self.assertEqual(get_skill("Purify").arts_type, "holy magic")

    def test_any_staff(self):
        heal = get_skill("Mini-Heal")
        for element in ("fire", "wind", None):
            self.assertTrue(heal.can_use("staff", 20, element))
        self.assertFalse(heal.can_use("sword", 20))

    def test_own_arts_level(self):
        from rpg.skills import healing_spells
        self.assertEqual(healing_spells(1), ["Mini-Heal"])
        c = Character("A", arts_levels={"fire magic": 3})
        c.equip(Weapon("Fire Staff", "staff", attack=10, innate_spell="Gale", element="fire"))
        self.assertIn("Mini-Heal", c.skills())



class BowArtsDamageTypeTest(unittest.TestCase):
    def setUp(self):
        from rpg.skills import Skill, WEAPON_ART
        self.art = Skill("Test Shot", WEAPON_ART, mp_cost=0, weapon_type="bow",
                         description="", damage_type="physical", damage_percent=100)

    def test_follows_the_bow(self):
        from rpg.equipment import Weapon
        from rpg.skills import skill_damage_type
        self.assertEqual(skill_damage_type(self.art, Weapon("B", "bow", attack=10)), "physical")
        moon = Weapon("Moon Bow", "bow", attack=10, damage_type="magical")
        self.assertEqual(skill_damage_type(self.art, moon), "magical")

    def test_magical_bow_art_hits_mdef(self):
        from rpg.equipment import Weapon
        from rpg.skills import skill_ticks
        moon = Weapon("Moon Bow", "bow", attack=10, damage_type="magical")
        attacker = {"physical_damage": 0, "magical_damage": 50}
        soft = sum(skill_ticks(self.art, attacker, {"physical_defense": 40,
                                                    "magical_defense": 0}, moon))
        hard = sum(skill_ticks(self.art, attacker, {"physical_defense": 0,
                                                    "magical_defense": 40}, moon))
        self.assertGreater(soft, hard)

    def test_other_arts_keep_theirs(self):
        from rpg.equipment import Weapon
        from rpg.skills import get_skill, skill_damage_type
        moon = Weapon("Moon Bow", "bow", attack=10, damage_type="magical")
        self.assertEqual(skill_damage_type(get_skill("Heavy Strike"), moon), "physical")


if __name__ == "__main__":
    unittest.main()
