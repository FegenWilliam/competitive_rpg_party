import random
import unittest

from rpg.battlefield import ENEMY_ROW, FRONT_ROW, PARTY_ROW
from rpg.character import Character
from rpg.combat import (BATTLES_PER_FLOOR, STRATEGIES, Enemy, Movement, TargetLock,
                        crit_damage, side_order, battle_winner, check_formation,
                        place_enemies,
                        evades, first_side, floor_of, heal_between_floors, is_boss_battle,
                        is_crit, total_initiative)


class FixedRng(object):
    def __init__(self, value):
        self.value = value

    def random(self):
        return self.value


class InitiativeTest(unittest.TestCase):
    def test_combined_totals(self):
        party = [{"initiative": 3}, {"initiative": 1}, {"initiative": 0}]
        enemies = [{"initiative": 2}, {"initiative": 1}]
        self.assertEqual(total_initiative(party), 4)
        self.assertEqual(first_side(party, enemies), "party")
        self.assertEqual(first_side(enemies[:1], party), "enemy")

    def test_from_agi(self):
        fast = Character("Fast")
        fast.allocate("AGI", 40)        # 1 base + 2 initiative
        goblins = [Enemy("Goblin", {"initiative": 1}).stats] * 4
        self.assertEqual(first_side([fast.stats()], goblins), "enemy")
        self.assertEqual(first_side([fast.stats()], goblins[:3]), "party")   # a tie

    def test_characters_have_1_base_initiative_and_enemies_none(self):
        self.assertEqual(Character("Ann").stats()["initiative"], 1)
        self.assertEqual(Enemy("Goblin").stats["initiative"], 0)


class HitRollTest(unittest.TestCase):
    def test_evasion_is_a_straight_roll(self):
        self.assertTrue(evades(30, FixedRng(0.29)))
        self.assertFalse(evades(30, FixedRng(0.30)))
        self.assertFalse(evades(0, FixedRng(0.0)))

    def test_crit(self):
        self.assertTrue(is_crit(10, FixedRng(0.05)))
        self.assertFalse(is_crit(10, FixedRng(0.5)))
        self.assertEqual(crit_damage(100, 0), 100)      # base: no extra damage
        self.assertEqual(crit_damage(100, 24), 124)

    def test_roughly_right_with_a_real_rng(self):
        rng = random.Random(1)
        hits = sum(evades(25, rng) for _ in range(10000))
        self.assertTrue(2300 < hits < 2700)


class MovementTest(unittest.TestCase):
    def test_orthogonal_only(self):
        m = Movement()
        m.start_turn(4)
        pos = m.step((PARTY_ROW, 4), (FRONT_ROW, 4))
        with self.assertRaises(ValueError):
            m.step(pos, (PARTY_ROW, 5))                # diagonal
        with self.assertRaises(ValueError):
            m.step(pos, (FRONT_ROW, 6))                # two tiles
        with self.assertRaises(ValueError):
            m.step((PARTY_ROW, 0), (PARTY_ROW, -1))    # off the field

    def test_split_around_the_attack(self):
        m = Movement()
        m.start_turn(2)
        pos = m.step((PARTY_ROW, 4), (FRONT_ROW, 4))
        # ...attack here...
        pos = m.step(pos, (FRONT_ROW, 5))
        self.assertEqual((pos, m.left), ((FRONT_ROW, 5), 0))
        with self.assertRaises(ValueError):
            m.step(pos, (FRONT_ROW, 6))

    def test_stagger(self):
        m = Movement()
        m.stagger()
        self.assertEqual(m.start_turn(4), 3)
        self.assertEqual(m.start_turn(4), 4)           # only the next turn
        m.stagger()
        m.stagger()
        self.assertEqual(m.start_turn(1), 0)           # never negative


class FloorTest(unittest.TestCase):
    def test_five_battles_boss_last(self):
        self.assertEqual(BATTLES_PER_FLOOR, 5)
        self.assertEqual([is_boss_battle(n) for n in range(1, 11)],
                         [False] * 4 + [True] + [False] * 4 + [True])
        self.assertEqual([floor_of(n) for n in (1, 5, 6, 10, 11)], [1, 1, 2, 2, 3])

    def test_heal_between_floors(self):
        self.assertEqual(heal_between_floors(50, 400), 90)
        self.assertEqual(heal_between_floors(395, 400), 400)


class EnemyAndStrategyTest(unittest.TestCase):
    def test_enemy_stat_block(self):
        imp = Enemy("Lesser Demon", {"hp": 900, "magical_damage": 60},
                    attack_range=(1, 2), damage_type="magical", boss=True)
        self.assertEqual(imp.stats["physical_defense"], 5)   # base stats fill the rest
        self.assertEqual(Enemy.from_dict(imp.to_dict()).to_dict(), imp.to_dict())

    def test_strategy_saved(self):
        self.assertIn("aggressive", STRATEGIES)
        c = Character("Brute", strategy="aggressive")
        self.assertEqual(Character.from_dict(c.to_dict()).strategy, "aggressive")


class RoundRulesTest(unittest.TestCase):
    def test_whole_side_then_the_other(self):
        party = [{"initiative": 2}]
        enemies = [{"initiative": 3}]
        self.assertEqual(side_order(party, enemies), ("enemy", "party"))
        self.assertEqual(side_order(enemies, party), ("party", "enemy"))

    def test_tie_goes_to_the_party(self):
        self.assertEqual(side_order([{"initiative": 2}], [{"initiative": 2}]),
                         ("party", "enemy"))

    def test_enemies_block(self):
        m = Movement()
        m.start_turn(4)
        with self.assertRaises(ValueError):
            m.step((PARTY_ROW, 4), (FRONT_ROW, 4), enemies={(FRONT_ROW, 4)})

    def test_pass_through_allies_but_not_stop(self):
        m = Movement()
        m.start_turn(2)
        allies = {(PARTY_ROW, 5)}
        pos = m.step((PARTY_ROW, 4), (PARTY_ROW, 5))     # through the ally
        self.assertFalse(Movement.can_stop_on(pos, allies))
        pos = m.step(pos, (PARTY_ROW, 6))
        self.assertTrue(Movement.can_stop_on(pos, allies))

    def test_any_row(self):
        m = Movement()
        m.start_turn(4)
        pos = m.step((FRONT_ROW, 4), (ENEMY_ROW, 4))
        self.assertEqual(m.step(pos, (FRONT_ROW, 4)), (FRONT_ROW, 4))
        self.assertEqual(m.step((FRONT_ROW, 4), (PARTY_ROW, 4)), (PARTY_ROW, 4))


class HeatSeekingTest(unittest.TestCase):
    def test_enemies_default_to_heat_seeking(self):
        self.assertEqual(Enemy("Goblin").strategy, "heat_seeking")
        self.assertEqual(Enemy("Warlock", strategy="aggressive").strategy, "aggressive")
        with self.assertRaises(ValueError):
            Enemy("Goblin", strategy="napping")

    def test_sticks_to_a_target_until_it_dies(self):
        lock = TargetLock()
        targets = {"Mage": ((PARTY_ROW, 2), True), "Knight": ((FRONT_ROW, 4), True)}
        self.assertEqual(lock.choose((ENEMY_ROW, 4), targets), "Knight")   # nearest
        targets["Knight"] = ((PARTY_ROW, 7), True)                         # it moved away
        self.assertEqual(lock.choose((ENEMY_ROW, 4), targets), "Knight")   # still locked
        targets["Knight"] = ((PARTY_ROW, 7), False)                        # dead
        self.assertEqual(lock.choose((ENEMY_ROW, 4), targets), "Mage")
        targets["Mage"] = ((PARTY_ROW, 2), False)
        self.assertIsNone(lock.choose((ENEMY_ROW, 4), targets))


class SetupTest(unittest.TestCase):
    def test_enemies_random_in_their_row(self):
        tiles = place_enemies(["Goblin"] * 5, random.Random(3))
        self.assertEqual(len(set(tiles)), 5)
        self.assertTrue(all(row == ENEMY_ROW for row, _ in tiles))

    def test_eight_fill_the_row(self):
        tiles = place_enemies(["Goblin"] * 8, random.Random(3))
        self.assertEqual(sorted(col for _, col in tiles), list(range(8)))
        with self.assertRaises(ValueError):
            place_enemies(["Goblin"] * 9, random.Random(3))

    def test_formation(self):
        self.assertEqual(check_formation({"Knight": 3, "Mage": 4}),
                         {"Knight": (PARTY_ROW, 3), "Mage": (PARTY_ROW, 4)})
        with self.assertRaises(ValueError):
            check_formation({"Knight": 3, "Mage": 3})
        with self.assertRaises(ValueError):
            check_formation({"Knight": 8})


class EndOfBattleTest(unittest.TestCase):
    def test_wipes(self):
        self.assertIsNone(battle_winner([True, False], [False, True]))
        self.assertEqual(battle_winner([True], [False, False]), "party")
        self.assertEqual(battle_winner([False, False], [True]), "enemy")


class EnemyRulesTest(unittest.TestCase):
    def test_no_extra_attacks(self):
        with self.assertRaises(ValueError):
            Enemy("Goblin", {"extra_attack": 3})
        self.assertEqual(Enemy("Goblin").stats["attacks_per_turn"], 1)

    def test_one_skill(self):
        shaman = Enemy("Goblin Shaman", skill="Hex")
        self.assertEqual(Enemy.from_dict(shaman.to_dict()).skill, "Hex")


class RewardsTest(unittest.TestCase):
    def test_gold_and_loot(self):
        from rpg.dungeon import Dungeon, DungeonRun
        from tests.example_items import create_item
        run = DungeonRun([Character("A")], Dungeon("Cave", 1, []))
        run.add_rewards(gold=30, loot=[create_item("Iron Sword")])
        run.add_rewards(gold=12)
        self.assertEqual((run.gold, [i.name for i in run.loot]), (42, ["Iron Sword"]))


class EvasionDamageTest(unittest.TestCase):
    def test_evaded_hit_deals_nothing_by_default(self):
        from rpg.combat import DAMAGE_ON_EVASION, evaded_damage
        self.assertEqual(DAMAGE_ON_EVASION, 0)
        self.assertEqual(evaded_damage(100), 0)
        self.assertEqual(evaded_damage(100, 25), 25)   # a mod could raise it


class RowNamesTest(unittest.TestCase):
    def test_names(self):
        from rpg.battlefield import ENEMY_ROW, PARTY_ROW, ROW_NAMES
        self.assertEqual(ROW_NAMES[ENEMY_ROW], "Top Middle")
        self.assertEqual(ROW_NAMES[PARTY_ROW], "Bottom Middle")


class CritOrderTest(unittest.TestCase):
    """Crit multiplies the main hit; Bonus Damage is its own tick (no crit);
    each tick loses defense."""

    def test_crit_before_bonus_and_defense(self):
        from rpg.damage import hit_damage
        from rpg.equipment import Weapon
        axe = Weapon("Axe", "axe", attack=50)
        attacker = {"physical_damage": 50 + 50, "heavy_hitter_damage": 30}
        enemy = {"physical_defense": 20}
        # (50 + 50) x 150% = 150 - 20 PDEF = 130, + Heavy Hitter tick 30 - 20 = 10
        self.assertEqual(hit_damage(attacker, enemy, "physical", axe,
                                    crit_damage_percent=50), 140)
        # no crit: (100 - 20) + (30 - 20)
        self.assertEqual(hit_damage(attacker, enemy, "physical", axe), 90)

    def test_base_crit_deals_normal_damage(self):
        from rpg.damage import hit_damage
        attacker = {"physical_damage": 50}
        enemy = {"physical_defense": 10}
        self.assertEqual(hit_damage(attacker, enemy, "physical", crit_damage_percent=0),
                         hit_damage(attacker, enemy, "physical"))

    def test_skill_crit(self):
        from rpg.equipment import Weapon
        from rpg.skills import get_skill, skill_damage
        staff = Weapon("Staff", "staff", attack=50, innate_spell="Gale", element="earth")
        # 110% of 100 = 110, x 200% = 220, - 40
        self.assertEqual(skill_damage(get_skill("Shake"), {"magical_damage": 50 + 50},
                                      {"magical_defense": 40}, staff,
                                      crit_damage_percent=100), 180)
