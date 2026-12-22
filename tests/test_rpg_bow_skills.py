"""Bow Weapon Arts: what they do follows the equipped bow (P, M or both)."""

import random
import unittest

from rpg.battle import Battle, Plan
from rpg.character import Character
from rpg.combat import Enemy
from rpg.equipment import Subweapon, Weapon
from rpg.skills import SKILLS


class AimedShotTest(unittest.TestCase):
    def setup(self, level, damage_type="physical", gain=1, foe=None, element=None):
        c = Character("Ann", attributes={"DEX": 50, "INT": 50})
        bow = Weapon("Bow", "bow", attack=100, damage_type=damage_type)
        bow.barrage_gain = gain
        c.equip(bow)
        if element:
            c.equip(Subweapon("Quiver", "quiver", element=element))
        c.skill_uses["Aimed Shot"] = SKILLS["Aimed Shot"].uses_needed(level)
        stats = {"hp": 10 ** 6, "physical_defense": 100, "magical_defense": 100}
        stats.update(foe or {})
        b = Battle([(c, (3, 3), None, None)], [(Enemy("Ogre", stats), (1, 3))], random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        ann, ogre = b.units
        ann.mp = 1000
        return b, ann, ogre, [s for s in ann.usable_skills() if s.name == "Aimed Shot"][0]

    def shoot(self, *args, **kw):
        b, ann, ogre, skill = self.setup(*args, **kw)
        b.execute(ann, Plan(skill, ann.tile, [], ogre, hits=[(ogre, 0)]))
        return b, ann, ogre, 10 ** 6 - ogre.hp

    def test_numbers(self):
        skill = self.setup(1)[3]
        self.assertEqual((skill.mp_cost, skill.damage_percent), (14, 150))
        skill = self.setup(20)[3]
        self.assertEqual((skill.mp_cost, skill.damage_percent), (33, 226))

    def test_barrage_gain_from_level_10(self):
        self.assertEqual(self.setup(9, gain=3)[3].damage_percent, 182)
        self.assertEqual(self.setup(10, gain=1)[3].damage_percent, 186)
        self.assertEqual(self.setup(10, gain=3)[3].damage_percent, 286)

    def test_level_5_break_follows_the_bow(self):
        for kind, broken in (("physical", (30, 0)), ("magical", (0, 30)), ("both", (30, 30))):
            _, _, ogre, _ = self.shoot(5, kind)
            self.assertEqual((ogre.armor_broken, ogre.shattered), broken, kind)
        self.assertEqual(self.shoot(4)[2].armor_broken, 0)

    def test_level_15_bleed_or_burn(self):
        b, _, ogre, dealt = self.shoot(15)
        self.assertEqual((ogre.bleed, b.burn.pooled), (dealt * 20, {}))
        b, _, ogre, dealt = self.shoot(15, "magical")
        self.assertEqual((ogre.bleed, b.burn.pooled[ogre.uid]), (0, dealt))
        b, _, ogre, dealt = self.shoot(15, "both")      # each from its own half
        self.assertGreater(ogre.bleed, 0)
        self.assertEqual(ogre.bleed // 20 + b.burn.pooled[ogre.uid], dealt)
        b, _, ogre, dealt = self.shoot(15, "magical", element="fire")
        self.assertEqual(b.burn.pooled[ogre.uid], dealt)       # doesn't stack

    def test_level_20_ignores_the_defense_it_hits(self):
        for kind, mine, other in (("physical", "physical_defense", "magical_defense"),
                                  ("magical", "magical_defense", "physical_defense")):
            none = self.shoot(20, kind, foe={mine: 0})[3]
            self.assertEqual(self.shoot(20, kind, foe={other: 500})[3], none - 80)

    def test_estimate_matches(self):
        for kind in ("physical", "magical", "both"):
            b, ann, ogre, skill = self.setup(20, kind)
            guess = b.hit_amount(ann, ogre, skill)
            b.execute(ann, Plan(skill, ann.tile, [], ogre, hits=[(ogre, 0)]))
            self.assertEqual(10 ** 6 - ogre.hp, guess)

    def test_barrage_is_kept_but_not_added(self):
        b, ann, ogre, skill = self.setup(1)
        ann.barrage.last_target, ann.barrage.stacks = ogre.uid, 2
        b.execute(ann, Plan(skill, ann.tile, [], ogre, hits=[(ogre, 0)]))
        self.assertEqual(ann.barrage.stacks, 2)

    def picks(self, strategy, level, cap, hp):
        b, ann, ogre, _ = self.setup(level, foe={"hp": hp})
        ann.character.strategy = strategy
        ann.weapon.barrage_cap = cap
        ann.character.open_sheet()
        ogre.hp = hp
        return sorted(set(p.skill.name for p in b.plans(ann) if p.skill is not None))

    def test_only_when_it_beats_the_barrage_it_delays(self):
        for strategy in ("aggressive", "focus"):
            self.assertEqual(self.picks(strategy, 1, 5, 10 ** 6), [])       # 150% < 500%
            self.assertEqual(self.picks(strategy, 20, 2, 10 ** 6), ["Aimed Shot"])  # > 200%
            self.assertEqual(self.picks(strategy, 20, 5, 10 ** 6), [])
            self.assertEqual(self.picks(strategy, 1, 5, 10), ["Aimed Shot"])        # kills
        self.assertEqual(self.picks("kiting", 1, 5, 10 ** 6), ["Aimed Shot"])


if __name__ == "__main__":
    unittest.main()
