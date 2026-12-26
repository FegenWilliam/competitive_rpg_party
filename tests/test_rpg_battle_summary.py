import random
import unittest

from rpg.battle import Battle
from rpg.base_items import starting_weapon
from rpg.battle_summary import BattleSummary
from rpg.character import Character
from rpg.combat import Enemy

PARTY = ["Ann", "Bo", "Cy", "Di"]


class SummaryTest(unittest.TestCase):
    def setUp(self):
        s = BattleSummary()
        s.hit("Ann", "Goblin 1", 120, "Heavy Strike")
        s.death("Goblin 1", "Ann", "Heavy Strike")
        s.hit("Goblin 2", "Bo", 40, "Basic Attack")
        s.hit("Goblin 2", "Bo", 45, "Basic Attack")
        s.hit("Goblin 3", "Cy", 70, "Bite")
        s.death("Bo", "Goblin 2", "Basic Attack")
        s.hit("Cy", "Goblin 2", 300, "Gust")
        s.death("Goblin 2", "Cy", "Gust")
        self.s = s

    def test_biggest_hit(self):
        self.assertEqual(self.s.biggest_hit, (300, "Cy", "Goblin 2", "Gust"))

    def test_kills(self):
        self.assertEqual(self.s.kills, {"Ann": 1, "Goblin 2": 1, "Cy": 1})

    def test_most_damage_taken_by_the_party(self):
        self.assertEqual(self.s.most_damage_taken(PARTY), ("Bo", 85))

    def test_lines(self):
        self.assertEqual(self.s.lines(PARTY), [
            "Biggest hit: Cy -> Goblin 2, 300 damage (Gust)",
            "Kills: Ann 1, Bo 0, Cy 1, Di 0",
            "Bo died to Goblin 2 (Basic Attack)",
            "Took the most damage: Bo (85)",
        ])

    def test_attacks_and_misses(self):
        """A battle counts every attack; an evaded one is a miss."""
        def fight(evasion):
            foe = Enemy("Dodger", {"hp": 5000, "physical_damage": 1, "evasion": evasion})
            hero = Character("Ann", character_class="Axe Trainee")
            hero.equip(starting_weapon("axe", random.Random(1)))
            hero.allocate("STR", 100)
            return Battle([(hero, (3, 1), None, None)], [(foe, (1, 1))],
                          random.Random(1)).run().summary
        sure, never = fight(0), fight(100)
        self.assertGreater(sure.attacks["Ann"], 0)
        self.assertEqual(sure.missed, {})
        self.assertEqual(never.missed["Ann"], never.attacks["Ann"])
        self.assertNotIn(("Ann", "Basic Attack"), never.dealt)

    def test_empty(self):
        self.assertEqual(BattleSummary().lines(PARTY), ["Kills: Ann 0, Bo 0, Cy 0, Di 0"])


if __name__ == "__main__":
    unittest.main()
