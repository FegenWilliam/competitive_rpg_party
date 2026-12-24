"""Bow Weapon Arts: what they do follows the equipped bow (P, M or both)."""

import random
import unittest

from rpg.attributes import uses_extra_attack_meter
from rpg.base_items import BASE_ITEMS
from rpg.battle import Battle, Plan
from rpg.character import Character
from rpg.combat import Enemy
from rpg.equipment import Subweapon, Weapon
from rpg.skills import SKILLS


class ExtraAttackIsBarrageTest(unittest.TestCase):
    """Bows have no Extra Attack Meter: Extra Attack raises the Barrage stats."""

    def setup(self, extra, **bow):
        c = Character("Ann", strategy="aggressive")
        c.equip(Weapon("Bow", "bow", attack=100, stat_bonuses={"extra_attack": extra}, **bow))
        foe = Enemy("Ogre", {"hp": 10 ** 6})
        b = Battle([(c, (3, 3), None, None)], [(foe, (1, 3))], random.Random(1))
        b.evades = lambda *a, **k: False
        return b, b.units[0], b.units[1]

    def test_steps(self):
        for extra, want in ((0, (1, 2, 0)), (4, (1, 2, 0)), (5, (1, 3, 0)), (10, (2, 4, 0)),
                            (14, (2, 4, 0)), (15, (2, 5, 1)), (62, (7, 14, 4)), (-4, (1, 2, 0))):
            self.assertEqual(self.setup(extra)[1].barrage_stats(), want, extra)

    def test_never_an_extra_attack(self):
        b, ann, ogre = self.setup(60)                 # Gain 7, Cap 14, Save 4
        shots = []
        for _ in range(3):
            before = ann.barrage.stacks
            b.take_turn(ann)
            shots.append(ann.barrage.stacks - before)
            self.assertEqual(ann.meter.fill, 0)
        self.assertEqual(shots, [1, 7, 6])            # 1, 8, then the Cap: 14

    def test_buffed_extra_attack_counts(self):
        _, ann, _ = self.setup(8)
        self.assertEqual(ann.barrage_stats(), (1, 3, 0))
        stats = dict(ann.stats(), extra_attack=10)    # +2, like Focus at level 15
        ann.stats = lambda: stats
        self.assertEqual(ann.barrage_stats(), (2, 4, 0))

    def test_number_1_belt_is_10_extra_attack(self):
        _, ann, _ = self.setup(0)
        belt = next(b for b in BASE_ITEMS if b.name == "Number 1 Belt")
        ann.character.equip(belt.create(65, "rare", rng=random.Random(1)))
        ann.character.open_sheet()
        stats = ann.character.stats()
        self.assertEqual((stats["attacks_per_turn"], stats["extra_attack"]), (1, 10))

    def test_max_barrage_gain_still_limits(self):
        _, ann, _ = self.setup(60, mods=[{"effect": "max_barrage_gain", "value": 1}])
        self.assertEqual(ann.barrage_stats()[0], 1)

    def test_other_weapons_keep_the_meter(self):
        self.assertFalse(uses_extra_attack_meter("bow"))
        self.assertTrue(uses_extra_attack_meter("sword"))


class AimedShotTest(unittest.TestCase):
    def setup(self, level, damage_type="physical", gain=1, foe=None, element=None):
        c = Character("Ann", attributes={"DEX": 40, "INT": 50})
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

    def test_barrage_multiplies_it(self):
        # x (1 + stacks / 4 x Save / 2 x Gain / 4)
        for level, stacks, cap, save, gain, want in (
                (1, 2, 2, 0, 1, 150), (1, 0, 2, 1, 1, 150), (1, 2, 2, 1, 1, 159),
                (1, 8, 8, 2, 3, 375), (20, 8, 8, 2, 3, 565), (1, 8, 4, 2, 2, 225)):
            b, ann, ogre, _ = self.setup(level, gain=gain)
            ann.weapon.barrage_cap, ann.weapon.barrage_save = cap, save
            ann.character.open_sheet()
            ann.barrage.last_target, ann.barrage.stacks = ogre.uid, stacks
            skill = [s for s in ann.usable_skills() if s.name == "Aimed Shot"][0]
            self.assertEqual(skill.damage_percent, want, (level, stacks, cap, save, gain))

    def test_level_10_disoriented_after_the_hit(self):
        self.assertFalse(self.shoot(9)[2].disoriented)
        self.assertTrue(self.shoot(10)[2].disoriented)

    def test_guardian_from_level_10(self):
        for level, uses in ((9, False), (10, True)):
            c = Character("Gus", attributes={"DEX": 40}, strategy="guardian")
            c.equip(Weapon("Bow", "bow", attack=100))
            c.skill_uses["Aimed Shot"] = SKILLS["Aimed Shot"].uses_needed(level)
            b = Battle([(c, (3, 3), None, None), (Character("Bo"), (4, 3), None, None)],
                       [(Enemy("Ogre", {"hp": 10 ** 6}), (1, 3))], random.Random(1))
            b.units[0].mp = 1000
            plan = b.decide(b.units[0])
            self.assertEqual(plan.skill is not None and plan.skill.name == "Aimed Shot", uses)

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
        b, ann, ogre, _ = self.setup(level, foe={"hp": hp, "physical_defense": 0})
        ann.character.strategy = strategy
        ann.weapon.barrage_cap = cap
        ann.character.open_sheet()
        ogre.hp = hp
        return sorted(set(p.skill.name for p in b.plans(ann) if p.skill is not None))

    def test_only_when_it_beats_the_barrage_it_delays(self):
        for strategy in ("aggressive", "focus"):
            self.assertEqual(self.picks(strategy, 1, 5, 10 ** 6), [])       # 150% < 500%
            self.assertEqual(self.picks(strategy, 20, 2, 10 ** 6), ["Aimed Shot"])  # 226% > 200%
            self.assertEqual(self.picks(strategy, 20, 5, 10 ** 6), [])
            self.assertEqual(self.picks(strategy, 1, 5, 10), ["Aimed Shot"])        # kills
        self.assertEqual(self.picks("kiting", 1, 5, 10 ** 6), ["Aimed Shot"])


class FocusTest(unittest.TestCase):
    def setup(self, level, mp=1000, cap=8, gain=1, strategy="aggressive", hp=10 ** 6):
        c = Character("Ann", attributes={"DEX": 40}, strategy=strategy, arts_levels={"bow": 3})
        bow = Weapon("Bow", "bow", attack=100)
        bow.barrage_gain, bow.barrage_cap = gain, cap
        c.equip(bow)
        for name in ("Focus (Bow)", "Aimed Shot"):
            c.skill_uses[name] = SKILLS[name].uses_needed(level)
        b = Battle([(c, (3, 3), None, None)],
                   [(Enemy("Ogre", {"hp": hp, "movement": 0}), (1, 3))], random.Random(1))
        ann = b.units[0]
        ann.mp = ann.max_mp = mp
        return b, ann, b.units[1]

    def cast(self, b, ann, bonus=False):
        skill = [s for s in ann.usable_skills() if s.buff_cycles][0]
        b.execute(ann, Plan(skill, ann.tile, [], bonus=bonus))
        return skill

    def test_levels(self):
        for level, mp, stats in (
                (1, 15, (1, 0, 0, 0)), (5, 23, (1, 10, 0, 0)), (10, 33, (1, 10, 25, 0)),
                (15, 43, (1, 10, 25, 2)), (20, 53, (2, 20, 25, 2))):
            b, ann, _ = self.setup(level)
            before, gain = dict(ann.stats()), ann.barrage_stats()[0]
            self.assertEqual(self.cast(b, ann).mp_cost, mp)
            now = ann.stats()
            got = (ann.barrage_stats()[0] - gain,) + tuple(
                now.get(s, 0) - before.get(s, 0)
                for s in ("crit_rate", "crit_damage", "extra_attack"))
            self.assertEqual(got, stats, level)

    def test_three_full_cycles_after(self):
        b, ann, _ = self.setup(1)
        self.cast(b, ann)
        b.cycles += 3
        self.assertEqual(ann.barrage_stats()[0], 2)
        b.cycles += 1
        self.assertEqual(ann.barrage_stats()[0], 1)

    def test_bonus_action_costs_double_and_keeps_the_turn(self):
        b, ann, ogre = self.setup(1)
        b.take_turn(ann)
        self.assertEqual(ann.mp, 1000 - 30)
        self.assertTrue(ann.has_buff("Focus (Bow)"))
        self.assertLess(ogre.hp, 10 ** 6)             # it still attacked
        mp = ann.mp
        b.take_turn(ann)
        self.assertEqual(ann.mp, mp)                  # already up
        self.assertEqual(ann.barrage.stacks, 3)       # 1, +2

    def test_normal_cast_only_if_it_pays_off(self):
        b, ann, ogre = self.setup(1, mp=30, cap=8)    # no MP for 2x and a skill
        self.assertIsNone(b.bonus_plan(ann))
        self.assertIsNotNone(b.buff_plan(ann))        # a long fight
        ogre.hp = 900
        self.assertIsNone(b.buff_plan(ann))           # over too soon
        b, ann, _ = self.setup(1, mp=30, cap=2)       # +1 Gain does nothing at Cap 2
        self.assertIsNone(b.buff_plan(ann))

    def test_who_and_when(self):
        for strategy, uses in (("aggressive", True), ("focus", True), ("kiting", True),
                               ("turtle", False), ("guardian", False), ("support", False)):
            b, ann, _ = self.setup(1, strategy=strategy)
            self.assertEqual(b.bonus_plan(ann) is not None, uses, strategy)
        b, ann, _ = self.setup(1, hp=10)
        self.assertIsNone(b.bonus_plan(ann))          # it can kill now

    def test_aimed_shot_counts_it(self):
        def percent(ann):
            return [s for s in ann.usable_skills() if s.name == "Aimed Shot"][0].damage_percent
        b, ann, ogre = self.setup(1)
        ann.weapon.barrage_save = 1
        ann.character.open_sheet()
        ann.barrage.last_target, ann.barrage.stacks = ogre.uid, 8
        self.assertEqual(percent(ann), 187)            # 150 x (1 + 2 x 1 x 1/4)
        self.cast(b, ann)
        self.assertEqual(percent(ann), 225)            # Gain 2

    def test_max_barrage_gain_still_limits(self):
        b, ann, _ = self.setup(20)
        real = ann.weapon.effects
        ann.weapon.effects = lambda name: [1] if name == "max_barrage_gain" else real(name)
        self.cast(b, ann)
        self.assertEqual(ann.barrage_stats()[0], 1)


class SharpshooterTest(unittest.TestCase):
    def setup(self, level, mp=1000, cap=5, damage_type="physical", mastery=5, hp=10 ** 6,
              strategy="aggressive"):
        c = Character("Ann", attributes={"DEX": 40, "INT": 50}, strategy=strategy,
                      arts_levels={"bow": mastery})
        bow = Weapon("Bow", "bow", attack=100, damage_type=damage_type)
        bow.barrage_cap = cap
        c.equip(bow)
        c.skill_uses["Sharpshooter"] = SKILLS["Sharpshooter"].uses_needed(level)
        b = Battle([(c, (3, 3), None, None)], [(Enemy("Ogre", {"hp": hp}), (1, 3))],
                   random.Random(1))
        ann = b.units[0]
        ann.mp = ann.max_mp = mp
        return b, ann, b.units[1]

    def cast(self, b, ann):
        skill = [s for s in ann.usable_skills() if s.name == "Sharpshooter"][0]
        b.execute(ann, Plan(skill, ann.tile, []))
        return skill

    def test_levels(self):
        for level, mp, want in ((1, 20, (25, 30, 0)), (5, 28, (25, 35, 1)),
                                (10, 38, (25, 40, 1)), (15, 48, (25, 45, 2)),
                                (20, 58, (35, 50, 2))):
            b, ann, _ = self.setup(level)
            before, cap = dict(ann.stats()), ann.barrage_stats()[1]
            self.assertEqual(self.cast(b, ann).mp_cost, mp)
            now = ann.stats()
            self.assertEqual((now["crit_rate"] - before.get("crit_rate", 0),
                              now["crit_damage"] - before.get("crit_damage", 0),
                              ann.barrage_stats()[1] - cap), want, level)

    def test_attack_percent_follows_the_bow(self):
        for kind, more in (("physical", (True, False)), ("magical", (False, True)),
                           ("both", (True, True))):
            b, ann, _ = self.setup(10, damage_type=kind)
            before = dict(ann.stats())
            self.cast(b, ann)
            for stat, up in zip(("physical_damage", "magical_damage"), more):
                want = before[stat] * 110 // 100 if up else before[stat]
                self.assertAlmostEqual(ann.stats()[stat], want, delta=1)
        b, ann, _ = self.setup(9)
        before = ann.stats()["physical_damage"]
        self.cast(b, ann)
        self.assertEqual(ann.stats()["physical_damage"], before)

    def test_extra_stacks_are_lost_when_it_ends(self):
        b, ann, ogre = self.setup(15, cap=2)
        self.cast(b, ann)
        ann.barrage.last_target, ann.barrage.stacks = ogre.uid, 4
        self.assertEqual(b.barrage_hits(ann, ogre), 4)
        b.cycles += 4
        self.assertEqual(b.barrage_hits(ann, ogre), 2)

    def test_both_bonus_actions_in_one_turn(self):
        b, ann, ogre = self.setup(1)
        b.take_turn(ann)
        self.assertTrue(ann.has_buff("Sharpshooter") and ann.has_buff("Focus (Bow)"))
        self.assertEqual(ann.mp, 1000 - 40 - 30)
        self.assertLess(ogre.hp, 10 ** 6)

    def test_the_better_one_first(self):
        b, ann, _ = self.setup(1, mp=60, cap=2)       # enough for one; Gain is useless here
        self.assertEqual(b.bonus_plan(ann).skill.name, "Sharpshooter")

    def test_strategies(self):
        for strategy, uses in (("aggressive", True), ("focus", True), ("kiting", True),
                               ("turtle", False), ("guardian", False), ("support", False)):
            b, ann, _ = self.setup(1, strategy=strategy)
            self.assertEqual(b.bonus_plan(ann) is not None, uses, strategy)


class ArrowRainTest(unittest.TestCase):
    def setup(self, level, stacks=4, cap=8, damage_type="physical", foes=((1, 3), (1, 4), (1, 7)),
              strategy="aggressive", hp=10 ** 6):
        c = Character("Ann", attributes={"DEX": 40, "INT": 50}, strategy=strategy,
                      arts_levels={"bow": 10})
        bow = Weapon("Bow", "bow", attack=100, damage_type=damage_type)
        bow.barrage_cap = cap
        c.equip(bow)
        c.skill_uses["Arrow Rain"] = SKILLS["Arrow Rain"].uses_needed(level)
        b = Battle([(c, (3, 3), None, None)],
                   [(Enemy("Ogre", {"hp": hp, "physical_defense": 100, "magical_defense": 100}),
                     t) for t in foes], random.Random(1))
        b.evades = lambda *a, **k: False
        b.roll_crit = lambda *a, **k: None
        ann = b.units[0]
        ann.mp = 1000
        ann.barrage.last_target, ann.barrage.stacks = b.units[1].uid, stacks
        return b, ann, b.units[1:]

    def rain(self, ann):
        found = [s for s in ann.usable_skills() if s.name == "Arrow Rain"]
        return found[0] if found else None

    def plan(self, b, ann, center):
        return [p for p in b.plans(ann, tiles={ann.tile}) if p.skill is not None
                and p.skill.name == "Arrow Rain" and p.center == center][0]

    def test_x(self):
        for level, stacks, hits in ((1, 2, 1), (1, 5, 2), (9, 8, 4), (10, 1, 1), (10, 8, 5),
                                    (20, 0, 2), (20, 8, 6)):
            self.assertEqual(self.rain(self.setup(level, stacks)[1]).rain_hits, hits)
        self.assertIsNone(self.rain(self.setup(1, 1)[1]))        # X = 0
        skill = self.rain(self.setup(20)[1])
        self.assertEqual((skill.mp_cost, skill.damage_percent), (97, 250))

    def test_hits_the_area_and_estimates_match(self):
        for kind in ("physical", "magical", "both"):
            for level in (1, 5, 20):
                b, ann, (x, y, far) = self.setup(level, damage_type=kind, strategy="kiting")
                p = self.plan(b, ann, (1, 3))
                guess = dict((u.uid, d) for u, d in p.hits)
                self.assertEqual(set(guess), {x.uid, y.uid})
                b.execute(ann, p)
                self.assertEqual((10 ** 6 - x.hp, 10 ** 6 - y.hp, far.hp),
                                 (guess[x.uid], guess[y.uid], 10 ** 6))

    def test_break_and_bleed_per_hit(self):
        b, ann, (x, _, _) = self.setup(5, strategy="kiting")     # X = 2
        b.execute(ann, self.plan(b, ann, (1, 3)))
        self.assertEqual((x.armor_broken, x.shattered, x.bleed), (80, 0, 0))
        b, ann, (x, _, _) = self.setup(15, damage_type="magical", strategy="kiting")   # X = 3
        b.execute(ann, self.plan(b, ann, (1, 3)))
        self.assertEqual((x.armor_broken, x.shattered, x.bleed), (0, 120, 0))
        self.assertEqual(b.burn.pooled[x.uid], 10 ** 6 - x.hp)

    def test_barrage_after(self):
        def after(level, center):
            b, ann, foes = self.setup(level, strategy="kiting",
                                      foes=((1, 2), (1, 3), (1, 4), (1, 5)))
            b.execute(ann, self.plan(b, ann, center))
            return [u.uid for u in foes].index(ann.barrage.last_target), ann.barrage.stacks
        self.assertEqual(after(1, (1, 2)), (0, 4))       # kept, nothing added
        self.assertEqual(after(10, (1, 3)), (0, 5))      # its target is in the area: +1
        self.assertEqual(after(1, (1, 4)), (2, 0))       # not in it: the middle one, reset
        self.assertEqual(after(10, (1, 4)), (2, 1))

    def test_no_stack_over_the_cap(self):
        b, ann, _ = self.setup(10, stacks=8, strategy="kiting")
        b.execute(ann, self.plan(b, ann, (1, 3)))
        self.assertEqual(ann.barrage.stacks, 8)

    def names(self, b, unit):
        return set(p.skill.name for p in b.plans(unit) if p.skill is not None)

    def test_one_enemy_only_with_mp_for_the_buffs(self):
        b, ann, _ = self.setup(20, foes=((1, 3),), hp=20000)
        ann.mp = 150
        self.assertNotIn("Arrow Rain", self.names(b, ann))       # the buffs come first
        ann.mp = 10 ** 6
        self.assertIn("Arrow Rain", self.names(b, ann))
        b, ann, _ = self.setup(20, foes=((1, 3), (1, 4), (1, 5)), hp=20000)
        self.assertIn("Arrow Rain", self.names(b, ann))          # a group: worth it

    def test_kiting_not_for_a_kill_a_basic_attack_gets(self):
        for foes, rain in ((((1, 3),), False), (((1, 3), (1, 4)), True)):
            b, ann, _ = self.setup(20, foes=foes, strategy="kiting", hp=150)
            plan = b.decide(ann)
            self.assertEqual(plan.skill is not None and plan.skill.name == "Arrow Rain", rain)


class ArrowOfOptikaTest(unittest.TestCase):
    def setup(self, level, mp=2000, cap=2, foes=2, mastery=15, strategy="aggressive"):
        c = Character("Ann", attributes={"DEX": 40}, strategy=strategy,
                      arts_levels={"bow": mastery})
        bow = Weapon("Bow", "bow", attack=100)
        bow.barrage_cap = cap
        c.equip(bow)
        c.skill_uses["Arrow of Optika"] = SKILLS["Arrow of Optika"].uses_needed(level)
        b = Battle([(c, (3, 3), None, None)],
                   [(Enemy("Ogre", {"hp": 10 ** 6}), (1, 3 + i)) for i in range(foes)],
                   random.Random(1))
        ann = b.units[0]
        ann.mp = ann.max_mp = mp
        return b, ann, b.units[1:]

    def cast(self, b, ann):
        skill = [s for s in ann.usable_skills() if s.name == "Arrow of Optika"][0]
        b.execute(ann, Plan(skill, ann.tile, []))
        return skill

    def test_levels(self):
        for level, mp, want in ((1, 25, (1, 2, 1)), (5, 45, (1, 4, 1)), (10, 70, (2, 4, 1)),
                                (15, 95, (2, 5, 1)), (20, 120, (2, 5, 2))):
            b, ann, _ = self.setup(level)
            self.assertEqual(self.cast(b, ann).mp_cost, mp)
            self.assertEqual(ann.barrage_stats(), want, level)    # (gain, cap, save)

    def test_save_keeps_stacks_on_a_new_target(self):
        b, ann, (x, y) = self.setup(1, cap=5)
        ann.barrage.last_target, ann.barrage.stacks = x.uid, 5
        self.assertEqual(b.barrage_hits(ann, y), 1)
        self.cast(b, ann)
        self.assertEqual(b.barrage_hits(ann, y), 2)

    def test_minimum_barrage_is_passive_at_20(self):
        for level, first, second in ((19, 1, 2), (20, 2, 3)):
            b, ann, (x, y) = self.setup(level, cap=8)       # never cast
            self.assertEqual(b.barrage_hits(ann, x), first)
            b.execute(ann, Plan(None, ann.tile, [], x, hits=[(x, 0)]))
            self.assertEqual((ann.barrage.stacks, b.barrage_hits(ann, x)), (first, second))
            self.assertEqual(b.barrage_hits(ann, y), first)  # a new target too
        b, ann, _ = self.setup(20)                           # 2 stacks before turn 1
        rain = [s for s in ann.usable_skills() if s.name == "Arrow Rain"]
        self.assertEqual(rain[0].rain_hits, 1)
        self.assertEqual(self.setup(20, mastery=14)[1].barrage_floor(), 0)   # not owned

    def test_all_three_bonus_actions_in_one_turn(self):
        b, ann, _ = self.setup(1)
        b.take_turn(ann)
        self.assertEqual(sorted(ann.buffs), ["Arrow of Optika", "Focus (Bow)", "Sharpshooter"])

    def test_not_for_nothing_on_a_lone_enemy(self):
        for level, foes, uses in ((1, 1, False), (1, 2, True), (5, 1, True)):
            b, ann, _ = self.setup(level, foes=foes)
            b.take_turn(ann)
            self.assertEqual(ann.has_buff("Arrow of Optika"), uses, (level, foes))


class DivineBarrageTest(unittest.TestCase):
    NAME = "Optika's Divine Barrage"

    def setup(self, level, mp=5000, cap=2, hp=10 ** 6, boss=True, strategy="aggressive",
              kind="physical", foes=1, char=None, floor=1):
        c = char or Character("Ann", attributes={"DEX": 40}, strategy=strategy,
                              arts_levels={"bow": 20})
        if char is None:
            bow = Weapon("Bow", "bow", attack=100, damage_type=kind)
            bow.barrage_cap = cap
            c.equip(bow)
            c.skill_uses[self.NAME] = SKILLS[self.NAME].uses_needed(level)
        b = Battle([(c, (3, 3), None, None)],
                   [(Enemy("Ogre", {"hp": hp, "physical_defense": 40, "magical_defense": 40},
                           boss=boss), (1, 3 + i)) for i in range(foes)],
                   random.Random(1), floor=floor)
        b.roll_crit = lambda *a, **k: None
        ann = b.units[0]
        ann.mp = ann.max_mp = mp
        return b, ann, b.units[1:]

    def bless(self, b, ann):
        b.execute(ann, Plan(SKILLS["Arrow of Optika"], ann.tile, []))
        skill = [s for s in ann.usable_skills() if s.name == self.NAME][0]
        b.execute(ann, Plan(skill, ann.tile, []))
        ann.buffs.clear()                    # only the blessing left
        return skill

    def shoot(self, b, ann, target):
        before = target.hp
        b.execute(ann, Plan(None, ann.tile, [], target, hits=[(target, 0)]))
        return before - target.hp

    def test_levels(self):
        for level, mp, want in ((1, 70, (6, 6, 5)), (10, 160, (7, 6, 6)),
                                (15, 210, (7, 11, 6)), (20, 260, (8, 11, 7))):
            b, ann, _ = self.setup(level)
            self.assertEqual(self.bless(b, ann).mp_cost, mp)
            self.assertEqual(ann.barrage_stats(), want, level)       # (gain, cap, save)

    def test_only_the_bows_own_cap_is_tripled(self):
        b, ann, _ = self.setup(20)
        self.bless(b, ann)
        for name in ("Arrow of Optika", "Sharpshooter"):
            b.execute(ann, Plan(ann.character.leveled_skill(name), ann.tile, []))
        self.assertEqual(ann.barrage_stats()[1], 2 * 3 + 5)          # level 1: no Cap

    def test_needs_the_state_and_once_per_floor(self):
        b, ann, _ = self.setup(1)
        names = lambda: [s.name for s in ann.usable_skills()]
        self.assertNotIn(self.NAME, names())
        self.bless(b, ann)
        b.execute(ann, Plan(SKILLS["Arrow of Optika"], ann.tile, []))
        self.assertNotIn(self.NAME, names())

    def test_three_basic_attacks(self):
        b, ann, (x,) = self.setup(1)
        self.bless(b, ann)
        b.evades = lambda *a, **k: False
        caps = []
        for _ in range(4):
            caps.append(ann.barrage_stats()[1])
            self.shoot(b, ann, x)
        self.assertEqual(caps, [6, 6, 6, 2])
        self.assertEqual(ann.barrage.stacks, 2)

    def test_skills_use_none_and_it_lasts_only_this_floor(self):
        b, ann, (x,) = self.setup(5)
        self.bless(b, ann)
        aimed = [s for s in ann.usable_skills() if s.name == "Aimed Shot"][0]
        b.execute(ann, Plan(aimed, ann.tile, [], x, hits=[(x, 0)]))
        self.assertEqual(ann.character.divine_barrage[1], 3)
        same = self.setup(5, char=ann.character)[1]
        self.assertTrue(same.blessing())
        self.assertFalse(self.setup(5, char=ann.character, floor=2)[1].blessing())

    def test_ignore_def_evasion_and_double_damage(self):
        for kind, per in (("physical", 1), ("magical", 1), ("both", 2)):
            def hit(level):
                b, ann, (x,) = self.setup(level, kind=kind)
                self.bless(b, ann)
                return b.hit_amount(ann, x, None), b, ann, x
            low, plain, full = hit(1)[0], hit(5)[0], hit(20)[0]
            self.assertEqual(plain - low, 40 * per)
            self.assertEqual(full, 2 * plain)
        for level, evaded in ((9, True), (10, False)):
            _, b, ann, x = hit(level)
            b.evades = lambda *a, **k: True
            got = self.shoot(b, ann, x)
            self.assertEqual(got < ann.barrage.stacks * b.hit_amount(ann, x, None), evaded)

    def test_strategy(self):
        for strategy in ("aggressive", "focus", "kiting"):
            b, ann, (x,) = self.setup(1, strategy=strategy)
            b.take_turn(ann)                     # waits for full stacks
            self.assertFalse(ann.blessing(), strategy)
            ann.barrage.last_target, ann.barrage.stacks = x.uid, 4
            b.take_turn(ann)
            self.assertTrue(ann.blessing(), strategy)
        for more in (dict(strategy="guardian"), dict(strategy="turtle"),
                     dict(strategy="support"), dict(boss=False), dict(hp=600)):
            b, ann, (x,) = self.setup(1, **more)
            ann.barrage.last_target, ann.barrage.stacks = x.uid, 4
            b.take_turn(ann)
            self.assertFalse(ann.blessing(), more)

    def test_aimed_shot_spam_keeps_the_last_basic_attack(self):
        for strategy in ("aggressive", "focus"):
            b, ann, (x,) = self.setup(20, strategy=strategy, hp=10 ** 9)
            ann.character.skill_uses["Aimed Shot"] = SKILLS["Aimed Shot"].uses_needed(20)
            ann.character.open_sheet()
            ann.barrage.last_target, ann.barrage.stacks = x.uid, 2
            self.bless(b, ann)
            used = []
            for _ in range(8):
                plan = b.decide(ann)
                used.append(plan.skill.name if plan.skill is not None else "Basic")
                b.execute(ann, plan)
                self.assertTrue(ann.blessing())
            self.assertIn("Basic", used)                    # builds the stacks first
            self.assertEqual(used[2:], ["Aimed Shot"] * 6)

    def test_two_turns_without_mp_for_the_bonus_action(self):
        b, ann, (x,) = self.setup(1, mp=100)         # 25 + 70, not 50 + 70
        ann.barrage.last_target, ann.barrage.stacks = x.uid, 4
        b.take_turn(ann)
        self.assertTrue(ann.has_buff("Arrow of Optika"))
        self.assertFalse(ann.blessing())
        b.take_turn(ann)
        self.assertTrue(ann.blessing())

    def test_saves_mp_for_the_boss(self):
        b, ann, _ = self.setup(1, mp=150, boss=False, foes=3)
        for _ in range(4):
            b.take_turn(ann)
        self.assertGreaterEqual(ann.mp, 95)


if __name__ == "__main__":
    unittest.main()
