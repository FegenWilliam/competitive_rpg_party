import unittest

from rpg.battle_summary import BattleSummary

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

    def test_empty(self):
        self.assertEqual(BattleSummary().lines(PARTY), ["Kills: Ann 0, Bo 0, Cy 0, Di 0"])


if __name__ == "__main__":
    unittest.main()
