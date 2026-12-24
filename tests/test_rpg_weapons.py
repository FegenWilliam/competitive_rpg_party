import unittest

from rpg import attributes
from rpg.attributes import (HEAVY_HITTER_STR_RATIO, derive_stats, heavy_hitter_damage,
                            uses_extra_attack_meter)
from rpg.battlefield import (ENEMY_FACING, ENEMY_ROW, FRONT_ROW, PARTY_ROW,
                             attack_tiles)
from rpg.character import Character
from rpg.battlefield import weapon_attack_tiles
from rpg.equipment import (Equipment, UniqueRegistry, Weapon,
                           can_be_starting_gear)
from rpg.weapon_mechanics import BarrageTracker, cleave_targets

FULL = [100, 100, 100, 100, 100, 100, 100, 100]


def pos(*positions):
    """1-based positions -> indices."""
    return [p - 1 for p in positions]


class CleaveTest(unittest.TestCase):
    def test_no_cleave(self):
        self.assertEqual(cleave_targets(FULL, 4, 0), [])

    def test_cleave_1_hits_lower_hp_neighbour(self):
        hp = list(FULL)
        hp[5] = 30                      # enemy 6 is weaker
        self.assertEqual(cleave_targets(hp, 4, 1), pos(6))
        hp[3] = 10                      # now enemy 4 is weaker
        self.assertEqual(cleave_targets(hp, 4, 1), pos(4))

    def test_cleave_2_hits_both(self):
        self.assertEqual(cleave_targets(FULL, 4, 2), pos(4, 6))

    def test_cleave_3(self):
        hp = list(FULL)
        hp[6] = 5                       # enemy 7 weaker than 3
        self.assertEqual(cleave_targets(hp, 4, 3), pos(4, 6, 7))

    def test_cleave_4_hits_3_and_7(self):
        self.assertEqual(cleave_targets(FULL, 4, 4), pos(3, 4, 6, 7))

    def test_edge_of_line(self):
        self.assertEqual(cleave_targets(FULL, 0, 2), pos(2))
        self.assertEqual(cleave_targets(FULL, 0, 4), pos(2, 3))

    def test_dead_and_empty_not_hit(self):
        hp = [100, 100, 100, 0, 100, None, 100, 100]
        self.assertEqual(cleave_targets(hp, 4, 2), [])
        self.assertEqual(cleave_targets(hp, 4, 4), pos(3, 7))

    def test_tie_picks_left(self):
        self.assertEqual(cleave_targets(FULL, 4, 1), pos(4))

    def test_short_line(self):
        self.assertEqual(cleave_targets([50, 50, 50], 1, 4), [0, 2])


class SwordTest(unittest.TestCase):
    def test_only_swords_cleave(self):
        Weapon("Broadsword", "sword", cleave=2)
        with self.assertRaises(ValueError):
            Weapon("Cleaving Axe", "axe", cleave=1)

    def test_cleave_saved(self):
        c = Character("A")
        c.equip(Weapon("Broadsword", "sword", {"STR": 20}, cleave=3))
        again = Character.from_dict(c.to_dict())
        self.assertEqual(again.equipment["weapon"].cleave, 3)


class BarrageTest(unittest.TestCase):
    def test_base(self):
        b = BarrageTracker()
        self.assertEqual([b.attack(5) for _ in range(4)], [1, 2, 2, 2])

    def test_gain_and_cap(self):
        b = BarrageTracker()
        hits = [b.attack(5, gain=2, cap=10) for _ in range(8)]
        self.assertEqual(hits, [1, 3, 5, 7, 9, 10, 10, 10])

    def test_save_0_loses_everything(self):
        b = BarrageTracker()
        self.assertEqual([b.attack(t) for t in (5, 5, 4, 4, 5)], [1, 2, 1, 2, 1])

    def test_save_1_cap_2_stays_at_2(self):
        b = BarrageTracker()
        hits = [b.attack(t, save=1) for t in (5, 5, 4, 3, 6)]
        self.assertEqual(hits, [1, 2, 2, 2, 2])

    def test_save_1_with_high_cap_drops_low(self):
        b = BarrageTracker()
        for _ in range(4):
            b.attack(5, cap=10)
        self.assertEqual(b.attack(4, cap=10, save=1), 2)

    def test_skill_keeps_but_does_not_add(self):
        b = BarrageTracker()
        b.attack(5, cap=10)
        b.attack(5, cap=10)               # 2 stacks
        b.skill(5, cap=10)
        self.assertEqual(b.stacks, 2)
        b.skill(5, cap=10, adds=1)        # a skill that says it builds barrage
        self.assertEqual(b.stacks, 3)
        b.skill(4, cap=10)                # switching with a skill, save 0
        self.assertEqual(b.stacks, 0)

    def test_extra_attack_multiplies(self):
        b = BarrageTracker()
        b.attack(5, cap=3)
        b.attack(5, cap=3)
        self.assertEqual(b.attack(5, cap=3, bar_hits=2), 6)

    def test_bows_get_base_stats(self):
        bow = Weapon("Longbow", "bow")
        self.assertEqual((bow.barrage_gain, bow.barrage_cap, bow.barrage_save), (1, 2, 0))
        sword = Weapon("Sword", "sword")
        self.assertIsNone(sword.barrage_cap)
        with self.assertRaises(ValueError):
            Weapon("Sword", "sword", barrage_save=1)

    def test_barrage_saved(self):
        c = Character("A")
        c.equip(Weapon("Longbow", "bow", barrage_gain=2, barrage_cap=10, barrage_save=1))
        bow = Character.from_dict(c.to_dict()).equipment["weapon"]
        self.assertEqual((bow.barrage_gain, bow.barrage_cap, bow.barrage_save), (2, 10, 1))


class HeavyHitterTest(unittest.TestCase):
    def test_extra_attack_becomes_damage(self):
        # 100 AGI = 2 extra attack; 2 x the lever x 40 STR
        stats = derive_stats({"STR": 40, "AGI": 100}, "axe")
        self.assertEqual(stats["extra_attack"], 2)
        self.assertEqual(stats["heavy_hitter_damage"], int(80 * HEAVY_HITTER_STR_RATIO))

    def test_one_extra_attack_is_str_times_the_lever(self):
        stats = derive_stats({"STR": 30, "AGI": 50}, "axe")     # 1 extra attack
        self.assertEqual(stats["heavy_hitter_damage"], int(30 * HEAVY_HITTER_STR_RATIO))

    def test_rounds_down(self):
        self.assertEqual(heavy_hitter_damage(1, 31, 0.5 / HEAVY_HITTER_STR_RATIO), 15)

    def test_only_axes(self):
        self.assertEqual(derive_stats({"STR": 40, "AGI": 100}, "sword")["heavy_hitter_damage"], 0)

    def test_no_bar_for_axes(self):
        self.assertFalse(uses_extra_attack_meter("axe"))
        self.assertTrue(uses_extra_attack_meter("sword"))
        self.assertTrue(uses_extra_attack_meter(None))

    def test_attacks_per_turn_capped(self):
        self.assertEqual(derive_stats({}, "axe")["attacks_per_turn"], 1)

    def test_overcap_attacks_become_extra_attack(self):
        old = dict(attributes.BASE_STATS)
        attributes.BASE_STATS["attacks_per_turn"] = 2     # pretend gear gave +1
        try:
            stats = derive_stats({"STR": 10}, "axe")
        finally:
            attributes.BASE_STATS.clear()
            attributes.BASE_STATS.update(old)
        self.assertEqual(stats["attacks_per_turn"], 1)
        self.assertEqual(stats["extra_attack"], 10)
        self.assertEqual(stats["heavy_hitter_damage"], int(100 * HEAVY_HITTER_STR_RATIO))

    def test_skill_multiplier(self):
        for multiplier in (1, 1.5, 0.25):
            self.assertEqual(heavy_hitter_damage(2, 40, skill_multiplier=multiplier),
                             int(80 * HEAVY_HITTER_STR_RATIO * multiplier))


class InnateSpellTest(unittest.TestCase):
    def test_optional_on_staffs(self):
        self.assertEqual(Weapon("Plain Staff", "staff").innate_spell, None)
        Weapon("Ember Staff", "staff", {"INT": 20}, innate_spell="Fireball")

    def test_only_staffs(self):
        with self.assertRaises(ValueError):
            Weapon("Sword", "sword", innate_spell="Fireball")

    def test_gained_by_equipping(self):
        c = Character("A")
        self.assertEqual(c.skills(), [])
        c.equip(Weapon("Ember Staff", "staff", innate_spell="Fireball"))
        self.assertEqual(c.skills(), ["Heal", "Fireball"])
        c.unequip("weapon")
        self.assertEqual(c.skills(), [])

    def test_staff_basic_attack_is_bolt(self):
        c = Character("A")
        self.assertEqual(c.basic_attack(), "Attack")
        c.equip(Weapon("Ember Staff", "staff", innate_spell="Fireball"))
        self.assertEqual(c.basic_attack(), "Bolt")

    def test_saved(self):
        c = Character("A")
        c.equip(Weapon("Ember Staff", "staff", innate_spell="Fireball"))
        self.assertEqual(Character.from_dict(c.to_dict()).skills(), ["Heal", "Fireball"])


class TomeTest(unittest.TestCase):
    def make(self, **kw):
        kw.setdefault("attack_range", (3, 2))
        kw.setdefault("mimics", "spear")
        return Weapon("Codex of Storms", "tome", {"INT": 60, "DEX": 10, "STR": 5}, **kw)

    def test_needs_its_own_range(self):
        with self.assertRaises(ValueError):
            Weapon("Blank Tome", "tome")
        with self.assertRaises(ValueError):
            Weapon("Sword", "sword", attack_range=(3, 3))

    def test_uses_its_own_range(self):
        tiles = weapon_attack_tiles(self.make(), (PARTY_ROW, 4))
        self.assertEqual([t for t in tiles if t[0] == ENEMY_ROW],
                         [(ENEMY_ROW, c) for c in range(1, 8)])
        narrow = weapon_attack_tiles(self.make(attack_range=(0, 2)), (PARTY_ROW, 4))
        self.assertEqual([t for t in narrow if t[0] == ENEMY_ROW], [(ENEMY_ROW, 4)])

    def test_unique_and_never_starting_gear(self):
        tome = self.make()
        self.assertTrue(tome.is_unique)
        self.assertFalse(can_be_starting_gear(tome))
        self.assertTrue(can_be_starting_gear(Weapon("Sword", "sword")))
        self.assertTrue(can_be_starting_gear(Equipment("Helm", "helmet")))

    def test_unique_skills(self):
        tome = self.make(unique_skills=["Chain Lightning", "Static Field"])
        c = Character("A")
        c.equip(tome)
        self.assertEqual(c.skills(), ["Puncture", "Chain Lightning", "Static Field"])  # mimics a spear
        with self.assertRaises(ValueError):
            Weapon("Sword", "sword", unique_skills=["Spin"])

    def test_no_duplicates(self):
        registry = UniqueRegistry()
        registry.register(self.make())
        with self.assertRaises(ValueError):
            registry.register(self.make())
        self.assertTrue(registry.exists("Codex of Storms"))

    def test_normal_weapons_can_repeat(self):
        registry = UniqueRegistry()
        registry.register(Weapon("Iron Sword", "sword"))
        registry.register(Weapon("Iron Sword", "sword"))
        self.assertFalse(registry.exists("Iron Sword"))

    def test_registry_saved(self):
        registry = UniqueRegistry()
        registry.register(self.make())
        again = UniqueRegistry.from_dict(registry.to_dict())
        self.assertTrue(again.exists("Codex of Storms"))

    def test_other_weapons_keep_type_range(self):
        self.assertEqual(Weapon("Longbow", "bow").attack_range, (2, 2))

    def test_saved(self):
        c = Character("A")
        c.equip(self.make())
        tome = Character.from_dict(c.to_dict()).equipment["weapon"]
        self.assertEqual(tome.attack_range, (3, 2))
        self.assertTrue(tome.is_unique)

    def test_unique_skills_saved(self):
        c = Character("A")
        c.equip(self.make(unique_skills=["Chain Lightning"]))
        self.assertEqual(Character.from_dict(c.to_dict()).skills(), ["Puncture", "Chain Lightning"])


class RangeTest(unittest.TestCase):
    def test_melee_hits_only_directly_in_front(self):
        self.assertEqual(attack_tiles("sword", (FRONT_ROW, 4)), [(ENEMY_ROW, 4)])
        self.assertEqual(attack_tiles("axe", (FRONT_ROW, 0)), [(ENEMY_ROW, 0)])
        self.assertEqual(attack_tiles(None, (FRONT_ROW, 2)), [(ENEMY_ROW, 2)])   # unarmed

    def test_spear_hits_diagonally(self):
        self.assertEqual(attack_tiles("spear", (FRONT_ROW, 4)),
                         [(ENEMY_ROW, 3), (ENEMY_ROW, 4), (ENEMY_ROW, 5)])
        self.assertEqual(attack_tiles("spear", (FRONT_ROW, 0)), [(ENEMY_ROW, 0), (ENEMY_ROW, 1)])

    def test_from_start_row_only_ranges_to_front_row(self):
        # Nothing is there unless an enemy moved up to the party.
        self.assertEqual(attack_tiles("sword", (PARTY_ROW, 4)), [(FRONT_ROW, 4)])

    def test_enemy_that_moved_up_can_be_hit_without_moving(self):
        enemy = (FRONT_ROW, 5)
        self.assertNotIn(enemy, attack_tiles("sword", (PARTY_ROW, 4)))
        self.assertIn(enemy, attack_tiles("spear", (PARTY_ROW, 4)))

    def test_enemies_attack_downward(self):
        self.assertEqual(attack_tiles("sword", (FRONT_ROW, 3), ENEMY_FACING), [(PARTY_ROW, 3)])

    def test_bow_hits_3_to_7_from_start_without_moving(self):
        enemies = [t for t in attack_tiles("bow", (PARTY_ROW, 4)) if t[0] == ENEMY_ROW]
        self.assertEqual(enemies, [(ENEMY_ROW, c) for c in pos(3, 4, 5, 6, 7)])

    def test_bow_also_hits_enemies_that_moved_up(self):
        self.assertIn((FRONT_ROW, 2), attack_tiles("bow", (PARTY_ROW, 4)))

    def test_staff_range(self):
        tiles = attack_tiles("staff", (PARTY_ROW, 4))
        self.assertEqual([t for t in tiles if t[0] == ENEMY_ROW],
                         [(ENEMY_ROW, c) for c in pos(4, 5, 6)])
        self.assertIn((FRONT_ROW, 3), tiles)

    def test_tome_type_has_no_default_range(self):
        with self.assertRaises(ValueError):
            attack_tiles("tome", (PARTY_ROW, 4))

    def test_base_movement(self):
        self.assertEqual(derive_stats({})["movement"], 4)



class InherentAttackTest(unittest.TestCase):
    def test_weapon_inherent_is_patk_or_matk(self):
        self.assertEqual(Weapon("S", "sword", attack=10).inherent_stat, "physical_damage")
        self.assertEqual(Weapon("St", "staff", attack=10, innate_spell="Gale",
                                element="wind").inherent_stat, "magical_damage")
        self.assertEqual(Weapon("B", "bow", attack=10).inherent_stat, "physical_damage")
        self.assertEqual(Weapon("MB", "bow", attack=10, damage_type="magical").inherent_stat,
                         "magical_damage")
        with self.assertRaises(ValueError):          # only bows (and tomes) choose
            Weapon("S", "sword", attack=10, damage_type="magical")

    def test_magical_bow_adds_to_matk(self):
        c = Character("A")
        base = c.stats()
        c.equip(Weapon("Moon Bow", "bow", attack=20, damage_type="magical"))
        stats = c.stats()
        self.assertEqual(stats["magical_damage"], base["magical_damage"] + 20)
        self.assertEqual(stats["physical_damage"], base["physical_damage"])

    def test_weapon_implicit(self):
        bow = Weapon("B", "bow", attack=10, implicits={"crit_rate": 5})
        self.assertEqual(bow.total_stat_bonuses().get("crit_rate"), 5)
        from rpg.equipment import item_from_dict
        self.assertEqual(item_from_dict(bow.to_dict()).implicits, {"crit_rate": 5})


    def test_implicit_with_a_downside(self):
        gs = Weapon("Greatsword", "sword", attack=60,
                    implicits={"cleave": 2, "extra_attack": -4})
        self.assertEqual(gs.cleave, 2)
        self.assertEqual(gs.total_stat_bonuses().get("extra_attack"), -4)
        c = Character("A")
        c.equip(gs)
        self.assertEqual(c.cleave(), 2)
        with self.assertRaises(ValueError):
            Weapon("Axe", "axe", attack=10, implicits={"cleave": 1})

    def test_effect_implicit(self):
        axe = Weapon("Crushing Axe", "axe", attack=90, implicits={"armor_break": 25},
                     mods=[{"effect": "armor_break", "value": 5}])
        self.assertEqual(axe.effects("armor_break"), [25, 5])
        self.assertNotIn("armor_break", axe.total_stat_bonuses())


if __name__ == "__main__":
    unittest.main()
