"""Water spells (designer's, from 2026-12-23)."""
import random
import unittest

from rpg.battle import Battle, Plan
from rpg.character import Character
from rpg.combat import Enemy
from rpg.equipment import Subweapon, Weapon
from rpg.skills import SKILLS


class PushTest(unittest.TestCase):
    def setup(self, level=1, foes=((0, 3),), strategy="aggressive", mdef=0, tile=(2, 3),
              friend=None, hp=10 ** 6, innate=None):
        c = Character("Mia", attributes={"INT": 50}, strategy=strategy,
                      arts_levels={"water magic": 1})
        c.equip(Weapon("Staff", "staff", attack=100, element="water", innate_spell=innate))
        c.skill_uses["Push"] = SKILLS["Push"].uses_needed(level)
        party = [(c, tile, None, None)]
        if friend:
            party.append((Character("Bo"), friend, None, None))
        b = Battle(party, [(Enemy("Ogre", {"hp": hp, "magical_defense": mdef, "movement": 0}), t)
                           for t in foes], random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        b.units[0].mp = b.units[0].max_mp = 5000
        self.matk = b.units[0].stats()["magical_damage"]
        return b, b.units[0], b.units[len(party):]

    def push(self, b, m, foe, name="Push"):
        """Cast it from where it stands; the damage and what the plan expected."""
        plan = [p for p in b.plans(m, tiles={m.tile}) if p.skill is not None
                and p.skill.name == name and p.target is foe][0]
        before = foe.hp
        b.execute(m, plan)
        return before - foe.hp, dict((u.uid, d) for u, d in plan.hits)[foe.uid]

    def test_numbers(self):
        for level, mp, pct, tiles in ((1, 15, 120, 1), (15, 43, 176, 2), (20, 53, 196, 2)):
            skill = SKILLS["Push"].at_level(level)
            self.assertEqual((skill.mp_cost, skill.damage_percent, skill.knockback),
                             (mp, pct, tiles))

    def test_direction_comes_from_the_caster(self):
        for foe, end in (((1, 3), (0, 3)), ((2, 4), (2, 5)), ((2, 2), (2, 1)), ((3, 3), (4, 3)),
                         ((1, 4), (0, 4))):
            b, m, (ogre,) = self.setup(foes=(foe,))
            skill = m.character.leveled_skill("Push")
            b.execute(m, Plan(skill, m.tile, [], ogre, hits=[(ogre, 1)]))
            self.assertEqual(ogre.tile, end)

    def test_an_evaded_push_does_not_push(self):
        b, m, (ogre,) = self.setup(5, foes=((1, 3),))
        b.evades = lambda *a, **k: True
        b.execute(m, Plan(m.character.leveled_skill("Push"), m.tile, [], ogre, hits=[(ogre, 1)]))
        self.assertEqual((ogre.tile, ogre.waterlogged), ((1, 3), False))

    def test_waterlogged_per_tile_short(self):
        for distance, foe, short in ((1, (0, 3), 1), (2, (0, 3), 2), (2, (1, 3), 1),
                                     (1, (1, 3), 0), (10, (0, 3), 10)):
            b, m, (ogre,) = self.setup(foes=(foe,), mdef=10)
            b.push(m, ogre, m.tile, distance)
            self.assertEqual(ogre.hp, 10 ** 6)               # not Waterlogged: nothing
            b, m, (ogre,) = self.setup(foes=(foe,), mdef=10)
            ogre.waterlogged = True
            b.push(m, ogre, m.tile, distance)
            self.assertEqual(10 ** 6 - ogre.hp,
                             self.matk * 80 * short // 100 - 10 if short else 0)
            self.assertTrue(ogre.waterlogged)                # not used up
        b, m, (ogre, behind) = self.setup(foes=((1, 3), (0, 3)))
        ogre.waterlogged = True
        b.push(m, ogre, m.tile, 1)                           # into a unit, which is fine
        self.assertEqual((10 ** 6 - ogre.hp, behind.hp), (self.matk * 80 // 100, 10 ** 6))

    def test_unmovable_takes_it_in_full(self):
        b, m, (ogre,) = self.setup(foes=((1, 3),))
        b.has_gear_effect = lambda unit, name: unit is ogre and name == "unmovable"
        ogre.waterlogged = True
        b.push(m, ogre, m.tile, 1)
        self.assertEqual((ogre.tile, 10 ** 6 - ogre.hp), ((1, 3), self.matk * 80 // 100))

    def test_gains(self):
        # (level, already Waterlogged): damage in % of MATK, at the wall
        for level, wet, pct, wall in ((4, False, 132, 0), (5, False, 136, 0), (5, True, 136, 80),
                                      (10, False, 156, 0), (10, True, 156 * 1.5, 80),
                                      (15, True, 176 * 1.5, 160), (20, False, 196 * 1.5, 160)):
            b, m, (ogre,) = self.setup(level)
            ogre.waterlogged = wet
            dealt, expected = self.push(b, m, ogre)
            self.assertAlmostEqual(dealt, self.matk * (pct + wall) / 100., delta=2)
            self.assertEqual(expected, dealt)
            self.assertEqual(ogre.waterlogged, level >= 5)
            b.cycle_end_debuffs()
            self.assertFalse(ogre.waterlogged)

    def test_tidal_wave_has_no_limit(self):
        b, m, (ogre,) = self.setup(foes=((0, 3),), innate="Tidal Wave")
        ogre.waterlogged = True
        dealt, expected = self.push(b, m, ogre, "Tidal Wave")
        self.assertEqual((dealt, expected), (self.matk * 150 // 100 + self.matk * 8,) * 2)

    def test_water_quiver(self):
        c = Character("Ann", attributes={"DEX": 50})
        c.equip(Weapon("Bow", "bow", attack=50))
        c.equip(Subweapon("Quiver", "quiver", element="water"))
        b = Battle([(c, (4, 3), None, None)], [(Enemy("Ogre", {"hp": 10 ** 6}), (0, 4))],
                   random.Random(1))
        b.evades = lambda *a, **k: False
        ann, ogre = b.units
        ogre.waterlogged = True
        for crit in (False, True):
            before = ogre.hp
            b.strike(ann, ogre, None, "Basic Attack", amount=5, crit=crit)
            self.assertEqual(before - ogre.hp > 5, crit)

    def test_purify_and_strategies(self):
        b, m, foes = self.setup(5)
        m.waterlogged = True
        self.assertIn("waterlogged", b.debuffs(m))
        b.purify(m)
        self.assertFalse(m.waterlogged)
        for strategy, uses in (("aggressive", True), ("focus", True), ("guardian", True),
                               ("turtle", False), ("support", False)):
            b, m, foes = self.setup(20, strategy=strategy, friend=(4, 5))
            plan = b.decide(m)
            self.assertEqual(plan is not None and plan.skill is not None
                             and plan.skill.name == "Push", uses, strategy)


if __name__ == "__main__":
    unittest.main()
