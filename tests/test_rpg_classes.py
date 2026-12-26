import unittest

from rpg.character import Character
from rpg.enhancement import Purse
from rpg.classes import CLASSES, beginner_classes, get_class
from rpg.dungeon import Dungeon, DungeonRun


def take_class(character, name):
    """change_class with 200 of every attribute for a moment: most tests want
    the class on a weak character. (The 200 itself: RankTest.)"""
    old = dict(character.attributes)
    character.attributes = dict((a, max(n, 200)) for a, n in old.items())
    try:
        character.change_class(name)
    finally:
        character.attributes = old
        character.close_sheet()


class TraineeTest(unittest.TestCase):
    def test_axe_trainee(self):
        c = get_class("Axe Trainee")
        self.assertEqual([p.name for p in c.perks],
                         ["Axe Learner", "Studious", "Axe Experience", "Axe Graduate"])
        self.assertEqual([p.rank for p in c.perks], [1, 1, 3, 5])
        self.assertEqual(c.mastery_exp_multiplier("axe"), 2)
        self.assertEqual(c.mastery_exp_multiplier("sword"), 1)
        self.assertEqual(c.character_exp_bonus(), 25)
        self.assertEqual(c.describe(), "Class: Axe Trainee\nPerks:\n"
                         "  Axe Learner: 2x Axe Weapon Mastery EXP\n"
                         "  Studious: +25% Character EXP\n"
                         "  Axe Experience (Rank 3): +15% PATK while an axe is equipped\n"
                         "  Axe Graduate (Rank 5): +1 Initiative and +1 Extra Attack while an "
                         "axe is equipped")

    def test_mage_trainee_covers_every_element(self):
        c = get_class("Mage Trainee")
        for arts in ("fire magic", "wind magic", "earth magic", "water magic"):
            self.assertEqual(c.mastery_exp_multiplier(arts), 2)
        self.assertEqual(c.mastery_exp_multiplier("holy magic"), 1)
        self.assertEqual(c.mastery_exp_multiplier("axe"), 1)

    def test_cleric_trainee_is_healing(self):
        c = get_class("Cleric Trainee")
        self.assertEqual(c.mastery_exp_multiplier("holy magic"), 2)
        self.assertEqual(c.mastery_exp_multiplier("fire magic"), 1)

    def test_beginner_list(self):
        self.assertEqual(beginner_classes(), ["All-Rounder", "Axe Trainee", "Blocker", "Bow Trainee",
                                              "Cleric Trainee", "Mage Trainee",
                                              "Novice Duelist", "Spear Trainee",
                                              "Sword Trainee", "Thief"])
        with self.assertRaises(ValueError):
            Character("A", character_class="Wizard King")


class CharacterClassTest(unittest.TestCase):
    def test_bonuses(self):
        a = Character("A", character_class="Axe Trainee")
        self.assertEqual(a.character_exp_with_bonus(100), 125)
        self.assertEqual(a.mastery_exp_with_bonus("axe", 10), 20)
        plain = Character("B")
        self.assertEqual(plain.character_exp_with_bonus(100), 100)

    def test_saved(self):
        a = Character("A", character_class="Bow Trainee")
        self.assertEqual(Character.from_dict(a.to_dict()).character_class, "Bow Trainee")

    def test_studious_on_run_exp(self):
        a = Character("A", character_class="Sword Trainee")
        b = Character("B")
        run = DungeonRun([a, b], Dungeon("Test", 1, []))
        run.add_exp(480)
        # 480 exp, +25% = 600: exactly one level for A (600 exp to level 2).
        self.assertEqual((a.level, a.exp), (2, 0))
        self.assertEqual((b.level, b.exp), (1, 480))


ATTRS = {"STR": 40, "INT": 40, "DEX": 0, "VIT": 40, "AGI": 0, "LUK": 0}


class AllRounderTest(unittest.TestCase):
    def test_ten_percent(self):
        plain = Character("P", attributes=dict(ATTRS)).stats()
        jack = Character("J", attributes=dict(ATTRS), character_class="All-Rounder").stats()
        for stat in ("physical_damage", "magical_damage", "physical_defense", "magical_defense"):
            self.assertEqual(jack[stat], plain[stat] * 110 // 100, stat)
        self.assertEqual(jack["hp"], plain["hp"])


class DuelistTest(unittest.TestCase):
    def duelist(self, main="sword", off="sword"):
        from rpg.equipment import Weapon
        c = Character("D", attributes=dict(ATTRS), character_class="Novice Duelist")
        c.equip(Weapon("Main", main, attack=40))
        c.equip(Weapon("Off", off, attack=30), slot="subweapon")
        return c

    def test_novice_penalties(self):
        plain = Character("P", attributes=dict(ATTRS)).stats()
        d = Character("D", attributes=dict(ATTRS), character_class="Novice Duelist").stats()
        self.assertEqual(d["physical_damage"], plain["physical_damage"] * 80 // 100)
        self.assertEqual(d["evasion_cap"], 20)            # 50 - 30 points
        self.assertEqual(d["movement"], plain["movement"] - 1)

    def test_dual_wield_rules(self):
        from rpg.equipment import Weapon
        d = self.duelist()
        self.assertTrue(d.dual_wielding())
        with self.assertRaises(ValueError):
            self.duelist("sword", "axe")            # two different types
        with self.assertRaises(ValueError):
            self.duelist("bow", "bow")              # not melee
        other = Character("O", character_class="Sword Trainee")
        other.equip(Weapon("Main", "sword", attack=40))
        with self.assertRaises(ValueError):
            other.equip(Weapon("Off", "sword", attack=30), slot="subweapon")
        with self.assertRaises(ValueError):
            d.equip(Weapon("Axe", "axe", attack=50))  # main must match the second weapon

    def test_second_weapon_adds_half_atk_and_follows_up_in_full(self):
        import random
        from rpg.battle import Battle
        from rpg.battlefield import ENEMY_ROW, FRONT_ROW
        from rpg.combat import Enemy

        class Dice(object):
            def random(self):
                return 0.99
        d = self.duelist()
        d.strategy = "aggressive"
        b = Battle([(d, (FRONT_ROW, 3), None, 0)], [(Enemy("Dummy", {"hp": 5000,
                    "physical_defense": 0}), (ENEMY_ROW, 3))], Dice())
        u, e = b.units
        main_hit = u.stats()["physical_damage"]          # holds 40 + half of 30
        off_hit = u.stats(u.subweapon)["physical_damage"]  # the Follow Up: its full 30
        b.take_turn(u)
        self.assertEqual(5000 - e.hp, main_hit + off_hit)


class RankPerkTest(unittest.TestCase):
    def trainee(self, rank, weapon_type="axe", cls="Axe Trainee"):
        from rpg.equipment import Weapon
        c = Character("T", attributes=dict(ATTRS), character_class=cls)
        for _ in range(rank - 1):
            c.rank_up()
        if weapon_type == "staff":
            c.equip(Weapon("W", "staff", attack=0, innate_spell="Gale", element="wind"))
        elif weapon_type:
            c.equip(Weapon("W", weapon_type, attack=0))
        return c

    def test_axe_experience_at_rank_3(self):
        base = self.trainee(2).stats()["physical_damage"]
        self.assertEqual(self.trainee(3).stats()["physical_damage"], base * 115 // 100)

    def test_needs_the_weapon(self):
        self.assertEqual(self.trainee(5, "sword").stats()["physical_damage"],
                         self.trainee(1, "sword").stats()["physical_damage"])

    def test_axe_graduate_at_rank_5(self):
        four, five = self.trainee(4).stats(), self.trainee(5).stats()
        self.assertEqual(five["initiative"], four["initiative"] + 1)
        self.assertEqual(five["extra_attack"], four["extra_attack"] + 1)

    def test_mage_experience_is_matk(self):
        two = self.trainee(2, "staff", "Mage Trainee").stats()["magical_damage"]
        three = self.trainee(3, "staff", "Mage Trainee").stats()["magical_damage"]
        self.assertEqual(three, two * 115 // 100)


class LaterRankTest(unittest.TestCase):
    def at(self, cls, rank):
        c = Character("C", attributes=dict(ATTRS), character_class=cls)
        for _ in range(rank - 1):
            c.rank_up()
        return c.stats()

    def test_duelist_loses_novice(self):
        plain = Character("P", attributes=dict(ATTRS)).stats()
        three, five = self.at("Novice Duelist", 3), self.at("Novice Duelist", 5)
        self.assertEqual((three["movement"], three["evasion_cap"]),
                         (plain["movement"], plain["evasion_cap"]))
        self.assertEqual(three["physical_damage"], plain["physical_damage"] * 80 // 100)
        self.assertEqual(five["physical_damage"], plain["physical_damage"])

    def test_all_rounder_ranks(self):
        two, three, five = (self.at("All-Rounder", r) for r in (2, 3, 5))
        self.assertEqual(three["evasion"], two["evasion"] + 10)
        self.assertEqual(five["initiative"], three["initiative"] + 2)


class AxeAdeptTest(unittest.TestCase):
    def adept(self, rank=1, level=35, **attrs):
        from rpg.equipment import Weapon
        base = {"STR": 40, "INT": 0, "DEX": 40, "VIT": 0, "AGI": 40, "LUK": 0}
        base.update(attrs)
        c = Character("A", level=level, attributes=base, character_class="Axe Trainee")
        for _ in range(4):
            c.rank_up()
        take_class(c, "Axe Adept")
        for _ in range(rank - 1):
            c.rank_up()
        c.equip(Weapon("Axe", "axe", attack=10))
        return c

    def test_unlock_needs_level_35_and_rank_5(self):
        c = Character("A", level=34, character_class="Axe Trainee")
        for _ in range(4):
            c.rank_up()
        with self.assertRaises(ValueError):
            take_class(c, "Axe Adept")             # level 34
        c.level = 35
        take_class(c, "Axe Adept")
        d = Character("B", level=50, character_class="Axe Trainee")
        with self.assertRaises(ValueError):
            take_class(d, "Axe Adept")             # Axe Trainee only rank 1

    def test_axe_user(self):
        from rpg.classes import get_class
        c = get_class("Axe Adept")
        self.assertEqual(c.mastery_exp_multiplier("axe"), 2)
        a = self.adept()
        trainee = Character("T", attributes=dict(a.attributes))
        from rpg.equipment import Weapon
        trainee.equip(Weapon("Axe", "axe", attack=10))
        self.assertEqual(a.stats()["crit_damage"], trainee.stats()["crit_damage"] + 40)

    def test_complex_hits(self):
        from rpg.attributes import heavy_hitter_damage
        for rank, pct in ((1, 25), (3, 50)):
            a = self.adept(rank)
            st = a.stats()
            self.assertEqual(st["heavy_hitter_damage"],
                             heavy_hitter_damage(st["extra_attack"], 40 + 40 * pct // 100))

    def test_see_weakpoint(self):
        self.assertEqual(self.adept(5).stats()["crit_rate"], self.adept(4).stats()["crit_rate"] + 10)


class SwordAdeptTest(unittest.TestCase):
    def adept(self, rank=1, cleave=0):
        from rpg.equipment import Weapon
        c = Character("S", level=35, attributes=dict(ATTRS), character_class="Sword Trainee",
                      strategy="aggressive")
        for _ in range(4):
            c.rank_up()
        take_class(c, "Sword Adept")
        for _ in range(rank - 1):
            c.rank_up()
        c.equip(Weapon("Sword", "sword", attack=20, cleave=cleave))
        return c

    def test_cleave_bonuses(self):
        self.assertEqual(self.adept(1, 0).cleave(), 1)     # Sword User: below 2
        self.assertEqual(self.adept(1, 1).cleave(), 2)
        self.assertEqual(self.adept(1, 2).cleave(), 2)     # not below 2
        self.assertEqual(self.adept(3, 2).cleave(), 3)     # Bigger Swings
        self.assertEqual(self.adept(3, 0).cleave(), 2)

    def fight(self, c, enemy_cols):
        from rpg.battle import Battle
        from rpg.battlefield import ENEMY_ROW, FRONT_ROW
        from rpg.combat import Enemy

        class Dice(object):
            def random(self):
                return 0.99
        enemies = [(Enemy("Dummy", {"hp": 5000, "physical_defense": 0}), (ENEMY_ROW, col))
                   for col in enemy_cols]
        b = Battle([(c, (FRONT_ROW, 3), None, None)], enemies, Dice())
        u = b.units[0]
        hit = b.hit_amount(u, b.units[1], None)
        b.take_turn(u)
        return hit, [5000 - e.hp for e in b.units[1:]]

    def test_focused_slash(self):
        # Cleave 2, nobody beside the target: 2 excess -> +100%.
        hit, dealt = self.fight(self.adept(1, 1), [3])
        self.assertEqual(dealt, [hit * 2])
        # Two targets: 1 excess -> both take +50%.
        hit, dealt = self.fight(self.adept(1, 1), [3, 4])
        self.assertEqual(dealt, [hit + hit // 2] * 2)

    def test_focused_slash_cap(self):
        # Rank 3, Cleave 4 alone: capped at 2 excess (+100%).
        hit, dealt = self.fight(self.adept(3, 3), [3])
        self.assertEqual(dealt, [hit * 2])
        # Rank 5: Pinpoint Slash caps at 4 (+200%).
        hit, dealt = self.fight(self.adept(5, 3), [3])
        self.assertEqual(dealt, [hit * 3])


class DualWieldSkillTest(unittest.TestCase):
    def duelist(self, wtype, strategy="aggressive", cls="Duelist", rank=1):
        from rpg.equipment import Weapon
        c = Character("D", level=35, attributes=dict(ATTRS),
                      character_class="Novice Duelist", strategy=strategy)
        if cls == "Duelist":
            for _ in range(4):
                c.rank_up()
            take_class(c, "Duelist")
            for _ in range(rank - 1):
                c.rank_up()
        c.equip(Weapon("Main", wtype, attack=40))
        off = Weapon("Off", wtype, attack=30)
        c.equip(off, slot="subweapon")
        return c

    def battle(self, c, enemies, dice=0.99):
        from rpg.battle import Battle
        from rpg.battlefield import FRONT_ROW
        from rpg.combat import Enemy

        class Dice(object):
            def random(self):
                return dice
        return Battle([(c, (FRONT_ROW, 3), None, None)],
                      [(Enemy("E{}".format(i), dict(stats)), tile)
                       for i, (stats, tile) in enumerate(enemies)], Dice())

    def test_skills_only_while_dual_wielding(self):
        from rpg.equipment import Weapon
        novice = self.duelist("sword", cls="Novice Duelist")
        self.assertIn("Double Strike", novice.skills())
        self.assertNotIn("Cross Combo", novice.skills())      # Duelist only
        d = self.duelist("sword")
        self.assertIn("Double Strike", d.skills())
        for weapon in ("sword", "axe", "spear"):
            self.assertIn("Cross Combo", self.duelist(weapon).skills())
        plain = Character("P", attributes=dict(ATTRS), character_class="Sword Trainee")
        plain.equip(Weapon("Main", "sword", attack=40))
        self.assertNotIn("Double Strike", plain.skills())
        single = Character("S", attributes=dict(ATTRS), character_class="Novice Duelist")
        single.equip(Weapon("Main", "sword", attack=40))
        self.assertNotIn("Double Strike", single.skills())
        self.assertNotIn("Cross Combo", single.skills())

    def test_dual_wield_costs_movement_and_initiative(self):
        from rpg.equipment import Weapon
        single = Character("S", attributes=dict(ATTRS), character_class="Novice Duelist")
        single.equip(Weapon("Main", "sword", attack=40))
        d = self.duelist("sword", cls="Novice Duelist")
        self.assertEqual(d.stats()["movement"], single.stats()["movement"] - 1)
        self.assertEqual(d.stats()["initiative"], single.stats()["initiative"] - 1)

    def strikes(self, b, u, e, skill):
        return [sum(b.strike_amount(u, e, skill, p)) for p in skill.strikes]

    def test_double_strike_is_two_hits(self):
        from rpg.battlefield import ENEMY_ROW
        from rpg.skills import get_skill
        b = self.battle(self.duelist("sword"), [({"hp": 10 ** 6, "physical_defense": 10},
                                                 (ENEMY_ROW, 3))])
        u, e = b.units
        s = get_skill("Double Strike")
        total = u.stats()["physical_damage"]          # holds 40 + 15 weapon ATK
        self.assertEqual(self.strikes(b, u, e, s),
                         [total * 120 // 100 - 10, total * 60 // 100 - 10])  # defense on each
        from rpg.battle import Plan
        b.execute(u, Plan(s, u.tile, [], e, hits=[(e, 0)]))
        follow_up = u.stats(u.subweapon)["physical_damage"] - 10   # off-hand Follow Up after it
        self.assertEqual(10 ** 6 - e.hp, sum(self.strikes(b, u, e, s)) + follow_up)
        self.assertEqual(u.mp, u.max_mp - 24)

    def test_double_strike_skill_gains(self):
        from rpg.battlefield import ENEMY_ROW
        from rpg.battle import Plan
        from rpg.skills import SKILLS
        # (level, main+, sub+): MP, % of each strike, Armor Break, Bleed
        for level, main, sub, mp, strikes, broken, bleeds in (
                (1, 20, 20, 24, (120, 60), 0, False), (5, 20, 20, 28, (132, 72), 30, False),
                (10, 20, 20, 33, (147, 87), 30, True), (15, 7, 20, 38, (162, 122), 30, True),
                (20, 20, 20, 43, (217, 137), 30, True), (20, 0, 50, 43, (177, 167), 30, True)):
            d = self.duelist("sword")
            d.equipment["weapon"].enhancement = main
            d.equipment["subweapon"].enhancement = sub
            d.skill_uses["Double Strike"] = SKILLS["Double Strike"].uses_needed(level)
            b = self.battle(d, [({"hp": 10 ** 6, "physical_defense": 30}, (ENEMY_ROW, 3))])
            u, e = b.units
            b.follow_up = lambda *a, **k: None
            s = u.character.leveled_skill("Double Strike")
            self.assertEqual((s.mp_cost, s.strikes), (mp, strikes))
            patk = u.stats()["physical_damage"]
            first, second = [patk * p // 100 for p in strikes]
            expected = first - 30 + second - 30 + broken // 2
            self.assertEqual(b.multi_strike_estimate(u, e, s), expected)
            b.multi_strike(u, [e], s, s.name)
            self.assertEqual(10 ** 6 - e.hp, expected)
            self.assertEqual((e.armor_broken, bool(e.bleed)), (broken, bleeds))

    def test_enhancement_levels_are_read_only_on_dungeon_enter(self):
        from rpg.dungeon import Dungeon, DungeonRun
        from rpg.enemies import EnemyTemplate
        from rpg.skills import SKILLS
        d = self.duelist("sword")
        main = d.equipment["weapon"]
        main.enhancement = 20
        d.skill_uses["Double Strike"] = SKILLS["Double Strike"].uses_needed(20)
        reads, real = [], d.weapon_enhancements
        d.weapon_enhancements = lambda: reads.append(1) or real()
        foe = EnemyTemplate("Slime", "physical", attack=1, hp=50)
        run = DungeonRun([d], Dungeon("Cave", 1, [foe], boss=foe))
        self.assertEqual(len(reads), 1)
        main.enhancement = 50                         # can't happen inside
        for _ in range(3):
            d.record_skill_use("Double Strike")
            d.mastery_level_up("sword")               # works every skill out again
            self.assertEqual(d.leveled_skill("Double Strike").strikes[0], 177 + 40)
        run.fight_next()
        self.assertEqual(len(reads), 1)
        run.finish()
        self.assertEqual(d.leveled_skill("Double Strike").strikes[0], 177 + 100)

    def test_each_strike_triggers_on_hit_effects(self):
        from rpg.battlefield import ENEMY_ROW
        from rpg.equipment import Weapon
        from rpg.battle import Plan
        from rpg.skills import get_skill
        d = self.duelist("sword")
        d.equipment["weapon"].effects = lambda name: [5] if name == "armor_break" else []
        d.equipment["subweapon"].effects = lambda name: [7] if name == "armor_break" else []
        b = self.battle(d, [({"hp": 10 ** 6, "physical_defense": 100}, (ENEMY_ROW, 3))])
        u, e = b.units
        b.execute(u, Plan(get_skill("Double Strike"), u.tile, [], e, hits=[(e, 0)]))
        # strike 1: main 5, strike 2: off-hand 7, then the off-hand Follow Up: 7
        self.assertEqual(e.stat_mods["physical_defense"], -19)

    def test_each_strike_can_be_evaded(self):
        from rpg.battlefield import ENEMY_ROW
        from rpg.battle import Plan
        from rpg.skills import get_skill
        b = self.battle(self.duelist("sword"), [({"hp": 1000, "evasion": 50,
                                                 "evasion_cap": 50}, (ENEMY_ROW, 3))], dice=0.0)
        u, e = b.units
        b.execute(u, Plan(get_skill("Double Strike"), u.tile, [], e, hits=[(e, 0)]))
        self.assertEqual(e.hp, 1000)

    def combo(self, weapon, level=1, main=0, sub=0, enemies=None, dice=0.99, cleave=0):
        """(battle, duelist, enemies, their Cross Combo)"""
        from rpg.battlefield import ENEMY_ROW
        from rpg.skills import SKILLS
        d = self.duelist(weapon)
        d.equipment["weapon"].cleave = cleave
        d.equipment["weapon"].enhancement = main
        d.equipment["subweapon"].enhancement = sub
        d.skill_uses["Cross Combo"] = SKILLS["Cross Combo"].uses_needed(level)
        b = self.battle(d, enemies or [({"hp": 10 ** 6, "physical_defense": 200},
                                        (ENEMY_ROW, 3))], dice=dice)
        return b, b.units[0], b.units[1:], d.leveled_skill("Cross Combo")

    def test_cross_combo_skill_gains(self):
        # level, main+, sub+: MP, % of both hits, pairs, % PDEF ignored, Bleed
        for level, main, sub, mp, strikes, pairs, ignored, bleeds in (
                (1, 20, 20, 35, (125, 100), 2, 0, False), (5, 20, 20, 47, (145, 120), 2, 0, True),
                (15, 20, 19, 77, (195, 170), 2, 9, True), (20, 20, 20, 92, (220, 195), 3, 10, True),
                (20, 200, 220, 92, (220, 195), 3, 100, True)):
            b, u, (e,), s = self.combo("sword", level, main, sub)
            self.assertEqual((s.mp_cost, s.strikes, s.strike_pairs, s.defense_ignore_percent),
                             (mp, strikes, pairs, ignored))
            self.assertEqual(s.damage_percent, sum(strikes) * pairs)
            patk, pdef = u.stats()["physical_damage"], 200 - 200 * ignored // 100
            want = sum(max(1, patk * p // 100 * 5 // 100, patk * p // 100 - pdef)
                       for p in strikes) * pairs      # at least 5% of the hit
            self.assertEqual(b.multi_strike_estimate(u, e, s), want)
            b.multi_strike(u, [e], s, s.name)
            self.assertEqual(10 ** 6 - e.hp, want)
            self.assertEqual(bool(e.bleed), bleeds)

    def test_cross_combo_sword_extra_targets(self):
        from rpg.battlefield import ENEMY_ROW
        row = [({"hp": 10 ** 6}, (ENEMY_ROW, c)) for c in (1, 2, 3, 4, 5)]
        for cleave, extra in ((0, []), (2, []), (3, 1), (5, 1), (6, [2, 4]), (12, [2, 4])):
            b, u, foes, s = self.combo("sword", enemies=row, cleave=cleave)
            hit = [x.tile[1] for x in b.cross_extra_targets(u, foes[2], s)]
            self.assertEqual(len(hit) if isinstance(extra, int) else hit, extra)
        b, u, foes, s = self.combo("axe", enemies=row, cleave=12)
        self.assertEqual(b.cross_extra_targets(u, foes[2], s), [])       # sword only

    def test_cross_combo_spear_skill_extra_attack(self):
        from rpg.battle import Plan
        b, u, (e,), s = self.combo("spear")
        self.assertEqual((s.skill_extra_attack, s.strike_break_before), (5, 0))
        plan = Plan(s, u.tile, [], e, hits=[(e, 0)])
        self.assertEqual(b.execute(u, plan), 0)
        self.assertEqual(u.meter.fill, 5)                 # once per use
        self.assertEqual(b.execute(u, plan), 1)
        self.assertEqual(self.combo("sword")[3].skill_extra_attack, 0)

    def test_cross_combo_axe_breaks_before_every_hit(self):
        b, u, (e,), s = self.combo("axe")
        b.follow_up = lambda *a, **k: None
        patk = u.stats()["physical_damage"]
        plain = [sum(b.strike_amount(u, e, s, p, broken=10 * (i + 1)))
                 for i, p in enumerate((125, 100, 125, 100))]
        self.assertGreater(patk, 0)
        self.assertEqual(b.multi_strike_estimate(u, e, s), sum(plain))
        b.multi_strike(u, [e], s, s.name)
        self.assertEqual((10 ** 6 - e.hp, e.armor_broken), (sum(plain), 40))

    def test_cross_combo_second_hit_cant_be_evaded_after_the_first(self):
        # evaded? per roll asked for, and which hits land
        for level, rolls, landed, asked in (
                (9, [False, True, False, True], [0, 2], 4),
                (10, [False, False], [0, 1, 2, 3], 2),
                (10, [True, True, False], [2, 3], 3),       # the next pair starts over
                (10, [True, False, True, True], [1], 4),
                (20, [False, True, False, False], [0, 1, 3, 4, 5], 4)):
            b, u, (e,), s = self.combo("axe", level)
            left, count = list(rolls), [0]

            def evades(target):
                count[0] += 1
                return left.pop(0)
            b.evades = evades
            b.multi_strike(u, [e], s, s.name)
            self.assertEqual(count[0], asked)
            self.assertEqual(e.armor_broken, 10 * len(landed))    # none when evaded

    def test_cross_combo_check_is_per_enemy(self):
        from rpg.battlefield import ENEMY_ROW
        row = [({"hp": 10 ** 6}, (ENEMY_ROW, c)) for c in (3, 4)]
        b, u, (one, two), s = self.combo("sword", 10, enemies=row, cleave=3)
        b.evades = lambda target: target is two
        b.multi_strike(u, [one, two], s, s.name)
        self.assertLess(one.hp, 10 ** 6)
        self.assertEqual(two.hp, 10 ** 6)

    def test_old_cross_skills_become_cross_combo(self):
        d = self.duelist("sword")
        d.skill_uses.update({"Cross Slash": 5, "Cross Swipe": 7, "Double Strike": 2})
        d.seen_skills.add("Cross Slash")
        c = Character.from_dict(d.to_dict())
        self.assertEqual(c.skill_uses, {"Cross Combo": 12, "Double Strike": 2})
        self.assertIn("Cross Combo", c.seen_skills)
        self.assertNotIn("Cross Slash", c.seen_skills)

    def test_aggressive_uses_it_in_a_battle(self):
        import random
        from rpg.battle import Battle
        from rpg.battlefield import ENEMY_ROW, FRONT_ROW
        from rpg.combat import Enemy
        d = self.duelist("spear")
        r = Battle([(d, (FRONT_ROW, 3), None, None)],
                   [(Enemy("G", {"hp": 400, "physical_damage": 5}), (ENEMY_ROW, c))
                    for c in (2, 4)], random.Random(3)).run()
        self.assertEqual(r.winner, "ally")


class DuelistClassTest(unittest.TestCase):
    def duelist(self, rank=1, strategy="turtle"):
        return DualWieldSkillTest.duelist(None, "sword", strategy=strategy, rank=rank)

    def test_unlock_and_perks(self):
        from rpg.equipment import Weapon
        c = Character("D", level=35, attributes=dict(ATTRS), character_class="Novice Duelist")
        with self.assertRaises(ValueError):
            take_class(c, "Duelist")                  # Novice Duelist not at rank 5
        plain = Character("P", attributes=dict(ATTRS))
        plain.equip(Weapon("Main", "sword", attack=40))
        d = self.duelist()
        d.unequip("subweapon")
        st = d.stats()
        self.assertEqual(st["physical_damage"], plain.stats()["physical_damage"] * 115 // 100)
        self.assertEqual(st["evasion_cap"], plain.stats()["evasion_cap"])   # no Novice
        self.assertEqual(st["movement"], plain.stats()["movement"])

    def test_parry_unlocks_at_rank_3_and_costs_half_at_5(self):
        from rpg.skills import get_skill
        self.assertNotIn("Parry", self.duelist(1).skills())
        self.assertIn("Parry", self.duelist(3).skills())
        parry = get_skill("Parry")
        self.assertEqual(self.duelist(3).skill_mp_cost(parry), 30)
        self.assertEqual(self.duelist(5).skill_mp_cost(parry), 15)

    def setup(self, enemy_evasion=0):
        from rpg.battle import Battle
        from rpg.battlefield import ENEMY_ROW, FRONT_ROW
        from rpg.combat import Enemy

        class Dice(object):
            def random(self):
                return 0.99                     # no crits, no evasion
        b = Battle([(self.duelist(3), (FRONT_ROW, 3), None, None)],
                   [(Enemy("Ogre", {"hp": 10 ** 6, "physical_damage": 100,
                                    "physical_defense": 0}), (ENEMY_ROW, 3))], Dice())
        return b, b.units[0], b.units[1]

    def test_parry_reduces_the_next_attack_and_counters(self):
        from rpg.damage import hit_damage
        b, u, e = self.setup()
        b.take_turn(u)                          # Turtle: Parry Stance first
        self.assertEqual((u.parry.parry, u.parry.parry_counter), (80, 250))
        self.assertEqual(u.mp, u.max_mp - 30)
        self.assertEqual(e.hp, 10 ** 6)          # Parry deals no damage itself
        full = b.hit_amount(e, u, None)
        hp = u.hp
        b.strike(e, u, None, "Basic Attack")
        self.assertEqual(hp - u.hp, full * 20 // 100)
        counter = hit_damage(u.stats(), e.stats(), "physical", u.weapon,
                             attack_bonus=15, stat_percent=250)
        self.assertEqual(10 ** 6 - e.hp, counter)
        self.assertIsNone(u.parry)               # only the next attack
        hp = u.hp
        b.strike(e, u, None, "Basic Attack")
        self.assertEqual(hp - u.hp, full)

    def parry_at(self, b, u, level):
        from rpg.battle import Plan
        from rpg.skills import SKILLS
        u.character.skill_uses["Parry"] = SKILLS["Parry"].uses_needed(level)
        u.character.open_sheet()
        skill = u.character.leveled_skill("Parry")
        b.execute(u, Plan(skill, u.tile, []))
        return skill

    def test_parry_skill_gains(self):
        # level: MP, melee %, counter %, ranged %, Armor Break, Sanctified
        for level, mp, melee, counter, ranged, broken, blessed in (
                (1, 30, 80, 250, 50, 0, False), (5, 38, 80, 290, 50, 30, False),
                (10, 48, 80, 340, 50, 30, True), (15, 58, 80, 390, 75, 30, True),
                (20, 68, 95, 440, 75, 30, True)):
            b, u, e = self.setup()
            e.stat_mods["physical_defense"] = 100
            s = self.parry_at(b, u, level)
            self.assertEqual((s.mp_cost, s.parry_ranged), (mp, ranged))
            self.assertEqual(u in b.sanctified, blessed)
            full, hp = b.hit_amount(e, u, None), u.hp
            floor = e.stats()["physical_damage"] * 5 // 100      # Parry can't go below 5%
            b.strike(e, u, None, "Basic Attack")
            self.assertEqual(hp - u.hp, max(1, floor, full * (100 - melee) // 100))
            self.assertEqual(e.armor_broken, broken)
            patk = u.stats()["physical_damage"]          # the counter gets the Armor Break
            self.assertEqual(10 ** 6 - e.hp, patk * counter // 100 - (100 - broken))

    def test_parry_sanctified_removes_the_next_debuff(self):
        b, u, e = self.setup()
        self.parry_at(b, u, 10)
        b.stun(u, 1)
        b.sanctify()
        self.assertEqual(b.debuffs(u), [])
        self.assertNotIn(u, b.sanctified)

    def test_no_armor_break_from_an_evaded_counterattack(self):
        b, u, e = self.setup()
        self.parry_at(b, u, 5)
        real = b.evades
        b.evades = lambda target: target is e or real(target)
        b.strike(e, u, None, "Basic Attack")
        self.assertEqual((e.hp, e.armor_broken, u.parry), (10 ** 6, 0, None))

    def test_parry_needs_dual_wielding(self):
        d = self.duelist(3)
        d.unequip("subweapon")
        self.assertNotIn("Parry", d.skills())

    def test_no_evading_in_parry_stance(self):
        b, u, e = self.setup()
        u.stat_mods["evasion"] = 95
        u.stat_mods["evasion_cap"] = 95
        u.parry = u.character.leveled_skill("Parry")
        b.rng = type("D", (), {"random": lambda self: 0.0})()   # would always evade
        hp = u.hp
        b.strike(e, u, None, "Basic Attack")
        self.assertLess(u.hp, hp)                # hit anyway
        self.assertIsNone(u.parry)

    def test_ranged_attacks_are_halved_and_keep_the_stance(self):
        from rpg.battle import Battle
        from rpg.battlefield import ENEMY_ROW, FRONT_ROW
        from rpg.combat import Enemy
        from rpg.enemies import RANGES

        class Dice(object):
            def random(self):
                return 0.99
        archer = Enemy("Archer", {"hp": 1000, "physical_damage": 100}, RANGES["ranged"])
        b = Battle([(self.duelist(3), (FRONT_ROW, 3), None, None)],
                   [(archer, (ENEMY_ROW, 3))], Dice())
        u, e = b.units
        u.parry = u.character.leveled_skill("Parry")
        full = b.hit_amount(e, u, None)
        hp = u.hp
        b.strike(e, u, None, "Basic Attack")
        self.assertEqual(hp - u.hp, full * 50 // 100)
        self.assertEqual(e.hp, 1000)             # no counter
        self.assertEqual(u.parry.name, "Parry")  # still up

    def test_guardian_parries_once_it_holds_aggro(self):
        from rpg.battle import Battle
        from rpg.battlefield import ENEMY_ROW, FRONT_ROW, PARTY_ROW
        from rpg.combat import Enemy
        g = self.duelist(3, strategy="guardian")
        friend = Character("F", attributes=dict(ATTRS))
        b = Battle([(g, (FRONT_ROW, 3), None, None), (friend, (PARTY_ROW, 3), None, None)],
                   [(Enemy("Ogre", {"hp": 10 ** 6, "physical_damage": 1}), (ENEMY_ROW, 3))],
                   type("D", (), {"random": lambda self: 0.99})())
        u, e = b.units[0], b.units[2]
        plan = b.decide(u)
        self.assertFalse(plan.skill is not None and plan.skill.parry)
        e.aggro_on, e.aggro_turns = u.uid, 1     # the Ogre is under its Aggro
        self.assertTrue(b.decide(u).skill.parry)

    def test_parry_stance_ends_at_turn_start(self):
        b, u, e = self.setup()
        u.parry = u.character.leveled_skill("Parry")
        u.mp = 0
        b.take_turn(u)
        self.assertIsNone(u.parry)


class SpearAdeptTest(unittest.TestCase):
    def adept(self, rank=1, agi=0):
        from rpg.equipment import Weapon
        attrs = dict(ATTRS)
        attrs["AGI"] = agi
        c = Character("S", level=35, attributes=attrs, character_class="Spear Trainee",
                      strategy="turtle")
        for _ in range(4):
            c.rank_up()
        take_class(c, "Spear Adept")
        for _ in range(rank - 1):
            c.rank_up()
        c.equip(Weapon("Spear", "spear", attack=20))
        return c

    def battle(self, c, hp=10 ** 6):
        from rpg.battle import Battle
        from rpg.battlefield import ENEMY_ROW, FRONT_ROW
        from rpg.combat import Enemy

        class Dice(object):
            def random(self):
                return 0.99
        return Battle([(c, (FRONT_ROW, 3), None, None)],
                      [(Enemy("Dummy", {"hp": hp, "physical_defense": 0}),
                        (ENEMY_ROW, 3))], Dice())

    def test_extra_attack(self):
        plain = Character("P", attributes=dict(ATTRS))
        from rpg.equipment import Weapon
        plain.equip(Weapon("Spear", "spear", attack=20))
        base = plain.stats()["extra_attack"]
        # + Spear Graduate's +1 from Spear Trainee (prerequisite perks carry over)
        self.assertEqual(self.adept(1).stats()["extra_attack"], base + 1 + 2)
        self.assertEqual(self.adept(3).stats()["extra_attack"], base + 1 + 5)

    def test_relentless_stabbing_on_a_full_meter(self):
        from rpg.damage import hit_damage
        b = self.battle(self.adept(1))
        u, e = b.units
        u.meter.fill = 9                      # the next attack fills it
        b.take_turn(u)
        stab = hit_damage(u.stats(), e.stats(), "physical", u.weapon, stat_percent=50)
        hit = b.hit_amount(u, e, None)
        # basic attack + Relentless Stabbing + the Extra Attack itself
        self.assertEqual(10 ** 6 - e.hp, hit + stab + hit)
        self.assertEqual(u.relentless_used, 1)

    def test_twice_per_turn_then_five_at_rank_5(self):
        for rank, cap in ((1, 2), (5, 5)):
            b = self.battle(self.adept(rank, agi=500))   # fills the meter every attack
            u = b.units[0]
            u.stat_mods["attacks_per_turn"] = 6          # e.g. from gear
            b.take_turn(u)
            self.assertEqual(u.relentless_used, cap)

    def test_one_stab_per_fill(self):
        for agi, rank, stabs in ((1000, 1, 2), (1000, 5, 2), (3000, 5, 5)):
            b = self.battle(self.adept(rank, agi=agi))   # 22 / 62 Extra Attack per attack
            u = b.units[0]
            b.take_turn(u)
            self.assertEqual(u.relentless_used, stabs, (agi, rank))

    def test_extra_attacks_only_add_the_spears_built_in_1(self):
        b = self.battle(self.adept(1, agi=500))          # 13 Extra Attack per attack
        u, e = b.units
        b.take_turn(u)
        hit = b.hit_amount(u, e, None)
        # one attack fills the meter (13 -> 3 left) -> one stab, one Extra
        # Attack, which adds only the spear's built-in 1 (3 -> 4): no
        # endless chain.
        self.assertEqual(u.meter.fill, 4)
        self.assertEqual(u.relentless_used, 1)
        self.assertLess(10 ** 6 - e.hp, hit * 3)

    def test_rank_5_deals_75(self):
        self.assertEqual(self.adept(5).relentless(), (75, 5))
        self.assertEqual(self.adept(4).relentless(), (50, 2))


class RankTest(unittest.TestCase):
    def test_rank_ups_need_the_main_attribute(self):
        from rpg.classes import CLASSES, MAIN_ATTRIBUTE
        from rpg.equipment import Equipment
        self.assertEqual(set(MAIN_ATTRIBUTE), set(CLASSES))
        for name, attribute, steps in (("Bow Trainee", "DEX", (100, 130, 150, 170)),
                                       ("Defender", "VIT", (220, 250, 270, 300)),
                                       ("Generalist", "LUK", (220, 250, 270, 300))):
            c = Character("A", level=60, character_class=name)
            purse = Purse(gold=10 ** 6)
            for rank, needed in enumerate(steps, 2):
                c.attributes[attribute] = needed - 1
                with self.assertRaises(ValueError):
                    c.buy_rank_up(purse)
                c.attributes[attribute] = needed
                before = purse.gold
                self.assertEqual(c.rank_up_attribute(), (attribute, needed, needed))
                self.assertEqual((c.buy_rank_up(purse), before - purse.gold > 0), (rank, True))
            self.assertIsNone(c.rank_up_attribute())
        c = Character("A", character_class="Mage Trainee", attributes={"INT": 95, "STR": 200})
        c.equipment["amulet"] = Equipment("X", "amulet", attribute_bonuses={"INT": 5})
        self.assertEqual(c.buy_rank_up(Purse(gold=2500)), 2)          # gear counts

    def test_an_intermediate_class_needs_200(self):
        from rpg.equipment import Equipment
        for name, before, attribute in (("Bow Adept", "Bow Trainee", "DEX"),
                                        ("Defender", "Blocker", "VIT"),
                                        ("Generalist", "All-Rounder", "AGI")):
            c = Character("A", level=35, character_class=before, attributes={attribute: 199})
            c.class_ranks[before] = 5
            with self.assertRaises(ValueError):
                c.change_class(name)
            self.assertEqual(c.character_class, before)
            c.equipment["amulet"] = Equipment("X", "amulet", attribute_bonuses={attribute: 1})
            c.change_class(name)                                      # gear counts
            self.assertEqual(c.character_class, name)

    def test_rank_ups_cost_gold(self):
        from rpg.classes import ADVANCED, BEGINNER, INTERMEDIATE, rank_up_gold
        self.assertEqual([[rank_up_gold(t, r) for r in (2, 3, 4, 5)]
                          for t in (BEGINNER, INTERMEDIATE, ADVANCED)],
                         [[2500, 5000, 7500, 10000], [5000, 10000, 15000, 20000],
                          [10000, 20000, 30000, 40000]])
        c = Character("A", level=35, character_class="Sword Trainee", attributes={"STR": 300})
        purse = Purse(gold=25000 + 4999)
        self.assertEqual([c.buy_rank_up(purse) for _ in range(4)], [2, 3, 4, 5])
        self.assertEqual(purse.gold, 4999)
        self.assertIsNone(c.rank_up_cost())
        with self.assertRaises(ValueError):                 # the top: nothing paid
            c.buy_rank_up(purse)
        c.change_class("Sword Adept")
        with self.assertRaises(ValueError):                 # 1 gold short
            c.buy_rank_up(purse)
        self.assertEqual((c.class_rank(), purse.gold), (1, 4999))
        c.in_dungeon, purse.gold = True, 5000
        with self.assertRaises(ValueError):
            c.buy_rank_up(purse)
        c.in_dungeon = False
        self.assertEqual((c.buy_rank_up(purse), purse.gold), (2, 0))

    def test_ranks_1_to_5(self):
        c = Character("A", character_class="Axe Trainee")
        self.assertEqual(c.class_rank(), 1)
        for n in range(2, 6):
            self.assertEqual(c.rank_up(), n)
        with self.assertRaises(ValueError):
            c.rank_up()
        self.assertEqual(Character.from_dict(c.to_dict()).class_rank(), 5)

    def test_intermediate_needs_rank_5(self):
        from rpg.classes import CLASSES, INTERMEDIATE, MAIN_ATTRIBUTE, CharacterClass
        MAIN_ATTRIBUTE["Axe Warrior"] = "STR"
        CLASSES["Axe Warrior"] = CharacterClass("Axe Warrior", INTERMEDIATE, [],
                                                prerequisite="Axe Trainee")
        try:
            c = Character("A", level=35, character_class="Axe Trainee")
            with self.assertRaises(ValueError):
                take_class(c, "Axe Warrior")
            for _ in range(4):
                c.rank_up()
            take_class(c, "Axe Warrior")
            self.assertEqual(c.character_class, "Axe Warrior")
            self.assertEqual(c.class_rank("Axe Trainee"), 5)
        finally:
            del CLASSES["Axe Warrior"], MAIN_ATTRIBUTE["Axe Warrior"]


class AggroTest(unittest.TestCase):
    def battle(self, enemy_tiles, tank_tile=(2, 3), strategy="turtle", skills=("Taunt",)):
        from rpg.battle import Battle
        from rpg.combat import Enemy
        from rpg.equipment import Weapon
        tank = Character("T", attributes=dict(ATTRS, INT=40), strategy=strategy)
        tank.equip(Weapon("Sword", "sword", attack=10))
        tank.skills = lambda: list(skills)
        weak = Character("W", attributes=dict(ATTRS))
        weak.equip(Weapon("Sword", "sword", attack=10))
        enemies = [(Enemy("G{}".format(i), {"hp": 1000, "physical_damage": 10 + i}), t)
                   for i, t in enumerate(enemy_tiles)]
        b = Battle([(tank, tank_tile, None, None), (weak, (4, 7), None, None)], enemies,
                   type("D", (), {"random": lambda self: 0.99})())
        return b, b.units[0], b.units[1], b.units[2:]

    def test_taunt_skill_gains(self):
        from rpg.battle import Plan
        from rpg.skills import SKILLS
        # level: MP, % less damage, EVA, % DEF, Disoriented
        for level, mp, less, eva, defense, dizzy in (
                (1, 18, 0, 0, 0, False), (5, 22, 20, 0, 0, False), (10, 27, 20, 10, 0, False),
                (15, 32, 20, 10, 10, False), (20, 37, 20, 10, 10, True)):
            b, tank, weak, (g,) = self.battle([(1, 4)])
            b.cycles = 1
            g.stat_mods["physical_damage"] = 1000
            tank.stat_mods["evasion_cap"] = 95
            tank.character.skill_uses["Taunt"] = SKILLS["Taunt"].uses_needed(level)
            tank.character.open_sheet()
            tank.stats_changed()
            before = dict(tank.stats())
            skill = tank.character.leveled_skill("Taunt")
            b.execute(tank, Plan(skill, tank.tile, [], target=g, aggro_targets=[g]))
            after = tank.stats()
            self.assertEqual(tank.max_mp - tank.mp, mp)
            self.assertEqual(after["evasion"] - before["evasion"], eva)
            for stat in ("physical_defense", "magical_defense"):
                if defense:
                    self.assertGreater(after[stat], before[stat])
                else:
                    self.assertEqual(after[stat], before[stat])
            self.assertEqual(g.disoriented, dizzy)
            hp = tank.hp = tank.max_hp = 10 ** 6
            full = b.hit_amount(g, tank, None)
            b.strike(g, tank, None, "Basic Attack")
            want = full * (100 - less) // 100
            self.assertEqual(hp - tank.hp, want * 50 // 100 if dizzy else want)
            b.cycle_end_debuffs()                          # over at its next Turn Start
            b.cycles = 2
            self.assertEqual(tank.stats()["evasion"] - before["evasion"], eva)
            self.assertEqual(g.disoriented, dizzy)         # its taunted turn is to come
            b.take_turn(g)
            b.cycle_end_debuffs()
            self.assertFalse(g.disoriented)
            tank.stunned = 1
            b.take_turn(tank)
            self.assertEqual(dict(tank.stats()), before)

    def cry(self, level, tiles, enemies_range=None):
        from rpg.battle import Plan
        from rpg.enemies import RANGES
        from rpg.skills import SKILLS
        b, tank, weak, gs = self.battle(tiles, skills=("Provoking Cry",))
        for g in gs:
            if enemies_range:
                g.enemy.attack_range = RANGES[enemies_range]
        b.cycles = 1
        tank.character.skill_uses["Provoking Cry"] = \
            SKILLS["Provoking Cry"].uses_needed(level)
        tank.character.open_sheet()
        skill = tank.character.leveled_skill("Provoking Cry")
        b.execute(tank, Plan(skill, tank.tile, [], aggro_targets=gs[:1]))
        return b, tank, gs, skill

    def test_provoking_cry_skill_gains(self):
        # level: MP, Disoriented, melee countered, ranged countered, Sluggish
        for level, mp, dizzy, melee, ranged, slow in (
                (1, 50, False, False, False, False), (5, 58, True, False, False, False),
                (10, 68, True, True, False, False), (15, 78, True, True, True, False),
                (20, 88, True, True, True, True)):
            for reach, counters in (("melee", melee), ("ranged", ranged)):
                b, tank, (g, far), skill = self.cry(level, [(1, 4), (2, 7)], reach)
                self.assertEqual(tank.max_mp - tank.mp, mp)
                self.assertEqual((g.disoriented, g.sluggish), (dizzy, slow))
                self.assertEqual((g.aggro_on, far.aggro_on), (tank.uid, None))
                self.assertFalse(far.disoriented)
                patk = tank.stats()["physical_damage"]
                counter = patk * 150 // 100 - g.stats().get("physical_defense", 0)
                for _ in range(2):                         # every attack, not just one
                    b.attack_serial += 1
                    before, hp = g.hp, tank.hp
                    b.strike(g, tank, None, "Basic Attack")
                    b.strike(g, tank, None, "Basic Attack")     # same attack: 1 counter
                    self.assertLess(tank.hp, hp)
                    self.assertEqual(before - g.hp, counter if counters else 0)

    def test_provoking_cry_lasts_like_taunt(self):
        b, tank, (g,), _ = self.cry(20, [(1, 4)])
        b.cycle_end_debuffs()                              # enemies act first
        self.assertTrue(g.disoriented and g.sluggish)
        self.assertIsNotNone(tank.provoking)
        b.take_turn(g)
        b.cycle_end_debuffs()
        self.assertFalse(g.disoriented or g.sluggish)
        tank.stunned = 1
        b.take_turn(tank)
        self.assertIsNone(tank.provoking)

    def test_provoking_cry_hits_the_ones_already_held(self):
        b, tank, (g, other), skill = self.cry(5, [(1, 4), (1, 2)])
        self.assertTrue(other.disoriented)                 # the plan only named the first
        self.assertEqual(other.aggro_turns, 1)

    def test_provoking_stance_counters_evaded_attacks_too(self):
        for level, reach, counters in ((10, "melee", True), (10, "ranged", False),
                                       (15, "ranged", True), (5, "melee", False)):
            b, tank, (g,), _ = self.cry(level, [(1, 3)], reach)
            tank.stat_mods["evasion"] = tank.stat_mods["evasion_cap"] = 95
            rolls = [0.0]                               # it evades, then no luck
            b.rng = type("D", (), {"random": lambda self: rolls.pop() if rolls else 0.99})()
            b.roll_crit = lambda *args: None
            counter = (tank.stats()["physical_damage"] * 150 // 100
                       - g.stats()["physical_defense"])
            hp = g.hp
            b.take_turn(g)
            self.assertEqual(tank.hp, tank.max_hp)
            self.assertEqual(hp - g.hp, counter if counters else 0)

    def test_taunt_reach_with_diagonals(self):
        from rpg.battle import in_aggro_reach
        from rpg.skills import get_skill
        t = get_skill("Taunt")
        self.assertTrue(in_aggro_reach(t, (2, 3), (0, 3)))
        self.assertTrue(in_aggro_reach(t, (2, 3), (2, 6)))     # 3 tiles
        self.assertTrue(in_aggro_reach(t, (3, 3), (0, 0)))     # diagonal
        self.assertFalse(in_aggro_reach(t, (2, 3), (2, 7)))
        self.assertFalse(in_aggro_reach(t, (2, 3), (2, 3)))
        cry = get_skill("Provoking Cry")
        self.assertTrue(in_aggro_reach(cry, (3, 3), (0, 0)))   # 7x7: corners too
        self.assertFalse(in_aggro_reach(cry, (2, 3), (2, 7)))

    def test_taunted_enemy_moves_and_attacks_the_taunter(self):
        b, tank, weak, (g,) = self.battle([(0, 3)])
        g.lock = weak                            # it was after the weak one
        plan = b.decide(tank)
        self.assertEqual(plan.skill.name, "Taunt")
        b.execute(tank, plan)
        self.assertEqual(tank.mp, tank.max_mp - 18)
        self.assertEqual((g.aggro_on, g.aggro_turns), (tank.uid, 1))
        weak_hp, tank_hp = weak.hp, tank.hp
        b.take_turn(g)
        self.assertLess(tank.hp, tank_hp)
        self.assertEqual(weak.hp, weak_hp)
        self.assertEqual(g.aggro_turns, 0)       # 1 turn only
        b.take_turn(g)
        self.assertIsNone(g.forced)

    def test_provoking_cry_catches_the_ring(self):
        b, tank, weak, gs = self.battle([(0, 1), (1, 4), (0, 7)],
                                        skills=("Taunt", "Provoking Cry"))
        plan = b.decide(tank)
        self.assertEqual(plan.skill.name, "Provoking Cry")
        b.execute(tank, plan)
        self.assertEqual([g.aggro_on for g in gs], [tank.uid, tank.uid, None])

    def test_no_aggro_skill_on_enemies_already_held(self):
        b, tank, weak, (g,) = self.battle([(0, 3)])
        g.aggro_on, g.aggro_turns = tank.uid, 1
        self.assertEqual(b.aggro_plans(tank, tank.tile), [])

    def test_guardian_taunts_the_threat(self):
        b, tank, weak, gs = self.battle([(0, 3), (2, 5)], strategy="guardian")
        plan = b.decide(tank)
        self.assertEqual(plan.skill.name, "Taunt")


class BlockTest(unittest.TestCase):
    def blocker(self, cls="Blocker", rank=1, choice=None):
        c = Character("B", level=35, attributes=dict(ATTRS), character_class="Blocker")
        if cls == "Defender":
            for _ in range(4):
                c.rank_up()
            take_class(c, "Defender")
        for _ in range(rank - 1):
            c.rank_up()
        if choice:
            c.choose(choice)
        return c

    def test_blocker_perks(self):
        plain = Character("P", attributes=dict(ATTRS)).stats()
        b = self.blocker()
        st = b.stats()
        self.assertEqual(st["physical_damage"], plain["physical_damage"] * 30 // 100)
        self.assertEqual(st["physical_defense"], plain["physical_defense"] * 150 // 100)
        self.assertIn("Taunt", b.skills())
        self.assertNotIn("Provoking Cry", b.skills())
        self.assertEqual(st.get("block_chance", 0), 0)              # Block at rank 3
        self.assertEqual(self.blocker(rank=3).stats()["block_chance"], 25)
        self.assertEqual(self.blocker(rank=3).stats()["block_reduction"], 90)
        self.assertEqual(self.blocker(rank=5).stats()["block_chance"], 40)

    def test_defender_perks_and_choice(self):
        from rpg.classes import BETTER_BLOCK, DOUBLE_BLOCK
        plain = Character("P", attributes=dict(ATTRS)).stats()
        d = self.blocker("Defender")
        st = d.stats()
        # Bulky Defense replaces Blocker's Defensive
        self.assertEqual(st["physical_damage"], plain["physical_damage"] * 50 // 100)
        self.assertEqual(st["magical_defense"], plain["magical_defense"] * 200 // 100)
        self.assertIn("Provoking Cry", d.skills())
        self.assertIn("Taunt", d.skills())                          # from Blocker
        self.assertEqual(st["block_chance"], 40)                    # Blocker's 25 + 15
        self.assertEqual(self.blocker("Defender", 3).stats()["block_chance"], 50)
        five = self.blocker("Defender", 5)
        self.assertEqual(five.stats()["block_chance"], 50)          # nothing picked yet
        five.choose(DOUBLE_BLOCK)
        self.assertEqual((five.stats()["block_chance"], five.stats()["block_reduction"]), (100, 60))
        with self.assertRaises(ValueError):                    # a swap isn't free
            five.choose(BETTER_BLOCK)
        poor = Purse(gold=4999, reforging_crystals=1)
        with self.assertRaises(ValueError):
            five.choose(BETTER_BLOCK, poor)
        self.assertEqual((five.class_choice(), poor.reforging_crystals), (DOUBLE_BLOCK, 1))
        purse = Purse(gold=5000, reforging_crystals=1)
        five.choose(DOUBLE_BLOCK, purse)                       # the same pick: free
        self.assertEqual(purse.gold, 5000)
        five.choose(BETTER_BLOCK, purse)
        self.assertEqual((purse.gold, purse.reforging_crystals), (0, 0))
        self.assertEqual((five.stats()["block_chance"], five.stats()["block_reduction"]), (50, 95))
        with self.assertRaises(ValueError):
            self.blocker("Defender", 3).choose(DOUBLE_BLOCK)       # not before rank 5
        self.assertEqual(Character.from_dict(five.to_dict()).class_choice(), BETTER_BLOCK)

    def test_replaced_and_inherited_perks(self):
        def perks(cls, pre, rank=5):
            c = Character("C", level=35, attributes=dict(ATTRS), character_class=pre)
            for _ in range(4):
                c.rank_up()
            take_class(c, cls)
            for _ in range(rank - 1):
                c.rank_up()
            return sorted(p.name for p in c.class_info().perks)
        self.assertEqual(perks("Axe Adept", "Axe Trainee"),
                         ["Axe Experience", "Axe Graduate", "Axe User", "Complex Hits",
                          "Complex Hits II", "See Weakpoint", "Studious"])
        self.assertNotIn("Sword Learner", perks("Sword Adept", "Sword Trainee"))
        self.assertNotIn("Spear Learner", perks("Spear Adept", "Spear Trainee"))
        self.assertEqual(perks("Duelist", "Novice Duelist"),
                         ["Dual-Wield", "Duelling", "Parry", "Parry Enthusiast",
                          "Second-Weapon"])
        self.assertEqual(perks("Defender", "Blocker"),
                         ["Adept Blocker", "Block", "Bulky Defense", "Choose",
                          "Master Blocker", "Provoker", "Taunter"])

    def test_mastery_multipliers_do_not_stack(self):
        c = Character("A", level=35, attributes=dict(ATTRS), character_class="Axe Trainee")
        for _ in range(4):
            c.rank_up()
        take_class(c, "Axe Adept")
        self.assertEqual(c.class_info().mastery_exp_multiplier("axe", c.class_rank()), 2)
        self.assertEqual(c.class_info().character_exp_bonus(c.class_rank()), 25)  # Studious kept

    def test_blocked_hit_deals_at_least_1(self):
        from rpg.battle import Battle
        from rpg.battlefield import ENEMY_ROW, FRONT_ROW
        from rpg.combat import Enemy
        b = Battle([(self.blocker(rank=3), (FRONT_ROW, 3), None, None)],
                   [(Enemy("Rat", {"hp": 10, "physical_damage": 1}), (ENEMY_ROW, 3))],
                   type("D", (), {"random": lambda self: 0.0})())
        u, e = b.units
        u.stat_mods["evasion"] = -1000
        hp = u.hp
        b.strike(e, u, None, "Basic Attack", dodgeable=False, amount=5)
        self.assertEqual(hp - u.hp, 1)

    def test_block_reduction_hard_cap(self):
        from rpg.classes import BETTER_BLOCK, CLASSES
        perk = [p for p in CLASSES["Defender"].perks if p.name == "Master Blocker"][0]
        saved = dict(perk.stat_flat)
        perk.stat_flat.update({"block_reduction": 50, "block_chance": 200})
        try:
            st = self.blocker("Defender", 5, BETTER_BLOCK).stats()
        finally:
            perk.stat_flat.clear()
            perk.stat_flat.update(saved)
        self.assertEqual(st["block_reduction"], 95)                 # hard cap
        self.assertEqual(st["block_chance"], 240)                   # no cap

    def test_block_in_battle(self):
        from rpg.battle import Battle
        from rpg.battlefield import ENEMY_ROW, FRONT_ROW
        from rpg.combat import Enemy

        class Dice(object):
            def __init__(self, v):
                self.v = v

            def random(self):
                return self.v
        for roll, blocked in ((0.10, True), (0.30, False)):
            b = Battle([(self.blocker(rank=3), (FRONT_ROW, 3), None, None)],
                       [(Enemy("Ogre", {"hp": 100, "physical_damage": 200}), (ENEMY_ROW, 3))],
                       Dice(roll))
            u, e = b.units
            e.stat_mods["evasion"] = 0
            full = b.hit_amount(e, u, None)
            hp = u.hp
            u.stat_mods["evasion_cap"] = -1000           # never evades
            b.strike(e, u, None, "Basic Attack")
            self.assertEqual(hp - u.hp, full * 10 // 100 if blocked else full)
            self.assertEqual(b.blocks.get(u.uid, 0), 1 if blocked else 0)


class ThiefTest(unittest.TestCase):
    def thief(self, cls="Thief", rank=1, dual=False, strategy="aggressive"):
        from rpg.equipment import Subweapon
        c = Character("T", level=35, attributes=dict(ATTRS, INT=60),
                      character_class="Thief", strategy=strategy)
        if cls == "Assassin":
            for _ in range(4):
                c.rank_up()
            take_class(c, "Assassin")
        for _ in range(rank - 1):
            c.rank_up()
        c.equip(Subweapon("Knife", "dagger", attack=20), slot="weapon")
        if dual:
            c.equip(Subweapon("Knife 2", "dagger", attack=10), slot="subweapon")
        return c

    def battle(self, c, enemy_tile=(1, 3), tile=(2, 3), dice=0.99, hp=10 ** 6):
        from rpg.battle import Battle
        from rpg.combat import Enemy
        b = Battle([(c, tile, None, None)],
                   [(Enemy("Dummy", {"hp": hp, "physical_damage": 1, "physical_defense": 0}),
                     enemy_tile)],
                   type("D", (), {"random": lambda self: dice})())
        return b, b.units[0], b.units[1]

    def test_dagger_main_only_for_dagger_specialists(self):
        from rpg.equipment import Subweapon
        t = self.thief()
        self.assertEqual(t.weapon_type(), "dagger")
        self.assertFalse(t.dual_wielding())
        other = Character("O", character_class="Sword Trainee")
        with self.assertRaises(ValueError):
            other.equip(Subweapon("Knife", "dagger", attack=20), slot="weapon")
        with self.assertRaises(ValueError):
            self.thief().equip(Subweapon("Q", "quiver"), slot="weapon")

    def test_dual_daggers(self):
        single, dual = self.thief(), self.thief(dual=True)
        self.assertTrue(dual.dual_wielding())
        self.assertEqual(dual.weapon_attack_bonus(), 5)          # half the off-hand's ATK
        self.assertEqual(dual.stats()["movement"], single.stats()["movement"] - 1)

    def test_backstab_from_behind(self):
        from rpg.damage import total_attack
        b, u, e = self.battle(self.thief(), tile=(2, 3))         # in front of the enemy
        front = b.hit_amount(u, e, None)
        self.assertFalse(b.is_backstab(u, e))
        u.tile = (0, 3)                                           # behind it
        self.assertTrue(b.is_backstab(u, e))
        bonus = total_attack(u.stats(), "physical", u.weapon) * 300 // 100
        self.assertEqual(b.hit_amount(u, e, None), front + bonus)
        u.tile = (1, 4)                                           # beside: not behind
        self.assertFalse(b.is_backstab(u, e))
        b2, u2, e2 = self.battle(self.thief(), enemy_tile=(2, 3), tile=(0, 3))
        self.assertFalse(b2.is_backstab(u2, e2))                  # 2 rows behind: no
        u2.tile = (1, 5)
        self.assertTrue(b2.is_backstab(u2, e2))                   # the row behind, any column

    def test_backstab_bonus_cannot_crit_and_skills_dont_get_it(self):
        from rpg.damage import hit_damage, total_attack
        from rpg.skills import get_skill
        b, u, e = self.battle(self.thief(), tile=(0, 3))
        st = u.stats()
        bonus = total_attack(st, "physical", u.weapon) * 300 // 100
        self.assertEqual(b.hit_amount(u, e, None, crit_pct=100),
                         hit_damage(st, e.stats(), "physical", u.weapon,
                                    crit_damage_percent=100) + bonus)
        self.assertEqual(b.backstab_bonus(u, e, st), bonus)
        self.assertEqual(b.hit_amount(u, e, get_skill("Assassinate")),     # its own bonus
                         hit_damage(st, e.stats(), "physical", u.weapon, stat_percent=250,
                                    bonus_damage=st["physical_damage"] * 10))

    def test_no_follow_up(self):
        from rpg.equipment import Weapon, Subweapon
        c = Character("T", attributes=dict(ATTRS), character_class="Thief")
        c.equip(Weapon("Sword", "sword", attack=20))
        c.equip(Subweapon("Knife", "dagger", attack=20))
        b, u, e = self.battle(c)
        b.take_turn(u)
        self.assertEqual(10 ** 6 - e.hp, b.hit_amount(u, e, None))   # no Follow Up hit

    def test_hidden_blade_crit(self):
        class Dice(object):
            def __init__(self):
                self.calls = 0

            def random(self):
                return 0.40                       # crits only with 50%+ CRIT
        t = self.thief(rank=5)
        b, u, e = self.battle(t, tile=(0, 3))
        b.rng = Dice()
        self.assertIsNotNone(b.roll_crit(u, e))
        u.tile = (2, 3)
        self.assertIsNone(b.roll_crit(u, e))                      # not a Backstab
        b3, u3, e3 = self.battle(self.thief(rank=3), tile=(0, 3))
        b3.rng = Dice()
        self.assertIsNone(b3.roll_crit(u3, e3))                   # Hidden Blade is rank 5

    def test_hidden_blade_on_assassinate(self):
        from rpg.skills import get_skill
        b, u, e = self.battle(self.thief("Assassin", rank=1), tile=(0, 3))
        for _ in range(4):
            u.character.rank_up()                 # Assassin rank 5 (Thief's Hidden Blade kept)
        b.rng = type("D", (), {"random": lambda self: 0.40})()
        self.assertIsNotNone(b.roll_crit(u, e, get_skill("Assassinate")))
        self.assertIsNone(b.roll_crit(u, e, get_skill("Stealth")))   # not a Backstab attack

    def test_gold_finder(self):
        self.assertEqual(self.thief(rank=3).gold_bonus(), 25)
        self.assertEqual(self.thief(rank=1).gold_bonus(), 0)

    def test_assassinate(self):
        from rpg.damage import hit_damage, hit_ticks
        from rpg.skills import get_skill
        a = self.thief("Assassin")
        self.assertIn("Assassinate", a.skills())
        self.assertIn("Stealth", a.skills())
        s = get_skill("Assassinate")
        b, u, e = self.battle(a, tile=(2, 3))
        st = u.stats()
        self.assertEqual(b.hit_amount(u, e, s),
                         hit_damage(st, e.stats(), "physical", u.weapon, stat_percent=250))
        u.tile = (0, 3)                         # Backstab position: +1000%, no +300%
        self.assertEqual(b.hit_ticks(u, e, s),
                         hit_ticks(st, e.stats(), "physical", u.weapon, stat_percent=250)
                         + [st["physical_damage"] * 10 - e.stats()["physical_defense"]])

    def test_assassinate_skill_gains(self):
        from rpg.battle import Plan
        from rpg.skills import SKILLS
        # level: MP, main %, Armor Break, % PDEF ignored, Slowness, sure CRIT
        for level, mp, main, broken, ignored, slow, crits in (
                (1, 35, 250, 0, 0, False, False), (5, 43, 290, 40, 0, False, False),
                (10, 53, 340, 40, 25, False, False), (15, 63, 390, 40, 25, True, False),
                (20, 73, 440, 40, 25, True, True)):
            for tile, backstab in (((2, 3), False), ((0, 3), True)):
                a = self.thief("Assassin", rank=1)
                a.skill_uses["Assassinate"] = SKILLS["Assassinate"].uses_needed(level)
                b, u, e = self.battle(a, tile=tile)       # dice: no luck
                e.stat_mods["physical_defense"] = 100
                s = u.character.leveled_skill("Assassinate")
                self.assertEqual((s.mp_cost, s.damage_percent), (mp, main))
                st, pdef = u.stats(), e.stats()["physical_defense"] - broken
                pdef -= pdef * ignored // 100
                hit = st["physical_damage"] * main // 100
                if crits and backstab:                    # the Bonus Damage doesn't crit
                    hit = hit * (100 + st["crit_damage"]) // 100
                want = hit - pdef + (st["physical_damage"] * 10 - pdef if backstab else 0)
                hp = e.hp
                b.execute(u, Plan(s, u.tile, [], e, hits=[(e, 0)]))
                self.assertEqual((hp - e.hp, e.armor_broken, e.slowed), (want, broken, slow))

    def test_assassinate_slowness_comes_before_the_evasion_roll(self):
        from rpg.battle import Plan
        from rpg.skills import SKILLS
        a = self.thief("Assassin")
        a.skill_uses["Assassinate"] = SKILLS["Assassinate"].uses_needed(15)
        b, u, e = self.battle(a, tile=(2, 3))
        e.stat_mods["evasion"] = 50
        b.rng = type("D", (), {"random": lambda self: 0.0})()     # evades with any EVA
        b.roll_crit = lambda *args: None
        b.execute(u, Plan(u.character.leveled_skill("Assassinate"), u.tile, [], e,
                          hits=[(e, 0)]))
        self.assertLess(e.hp, 10 ** 6)

    def test_deep_wounds(self):
        from rpg.battle import Plan
        from rpg.skills import get_skill
        s = get_skill("Assassinate")
        b, u, e = self.battle(self.thief("Assassin", rank=3), tile=(0, 3))
        hit = b.hit_amount(u, e, s)
        b.execute(u, Plan(s, u.tile, [], e, hits=[(e, hit)]))
        self.assertEqual(10 ** 6 - e.hp, hit + hit * 10 // 100)

    def test_stealth(self):
        from rpg.battle import Plan
        from rpg.skills import get_skill
        b, u, e = self.battle(self.thief("Assassin"), tile=(2, 3))
        eva = u.stats()["evasion"]
        b.execute(u, Plan(get_skill("Stealth"), u.tile, [], None))
        self.assertEqual(u.mp, u.max_mp - 40)
        self.assertEqual(u.stats()["evasion"], min(eva + 50, u.stats()["evasion_cap"]))
        self.assertTrue(b.is_backstab(u, e))                      # from the front
        b.execute(u, Plan(None, u.tile, [], e, hits=[(e, 0)]))   # the next attack
        self.assertFalse(u.stealthed)
        self.assertFalse(b.is_backstab(u, e))
        self.assertEqual(u.stats()["evasion"], eva)

    def stealth(self, level, bonus=False, rank=1, tile=(2, 3), cap=95):
        from rpg.battle import Plan
        from rpg.skills import SKILLS
        a = self.thief("Assassin", rank=rank)
        a.skill_uses["Stealth"] = SKILLS["Stealth"].uses_needed(level)
        b, u, e = self.battle(a, tile=tile)
        b.cycles = 1
        u.stat_mods["evasion_cap"] = cap - u.stats()["evasion_cap"]
        before = dict(u.stats())
        left = u.movement.left
        b.execute(u, Plan(u.character.leveled_skill("Stealth"), u.tile, [], bonus=bonus))
        return b, u, e, before, left

    def test_stealth_skill_gains(self):
        # level, bonus action: MP, EVA, MAX EVA, Movement, Sanctified, attacks, last Cycle
        for level, bonus, mp, eva, cap, move, clean, attacks, last in (
                (1, False, 40, 50, 0, 0, False, 1, 3), (1, True, 40, 0, 0, 0, False, 1, 1),
                (5, False, 52, 50, 0, 1, False, 1, 3), (5, True, 52, 0, 0, 1, False, 1, 1),
                (10, True, 67, 0, 0, 1, True, 1, 1), (15, False, 82, 75, 25, 1, True, 1, 3),
                (15, True, 82, 10, 0, 1, True, 1, 1), (20, False, 97, 75, 25, 1, True, 2, 3),
                (20, True, 97, 10, 0, 1, True, 1, 1)):
            b, u, e, before, left = self.stealth(level, bonus, cap=50)
            st = u.stats()
            self.assertEqual(u.max_mp - u.mp, mp)
            self.assertEqual(st["evasion_cap"] - before["evasion_cap"], cap)
            self.assertEqual(st["evasion"], min(before["evasion"] + eva, 50 + cap))
            self.assertEqual(u.movement.left - left, move)
            self.assertEqual((u in b.sanctified, u.stealth_attacks), (clean, attacks))
            for cycle in range(1, 5):
                b.cycles = cycle
                self.assertEqual((u.stealthed, b.is_backstab(u, e)), (cycle <= last,) * 2)
            self.assertEqual(u.stats(), before)              # over

    def test_the_attack_uses_stealth_up(self):
        from rpg.battle import Plan
        for level, bonus, rank, attacks in ((19, False, 1, 1), (20, False, 1, 2),
                                            (20, True, 1, 1), (1, True, 5, 2), (1, False, 5, 2),
                                            (20, True, 5, 2), (20, False, 5, 3)):
            b, u, e, before, _ = self.stealth(level, bonus, rank)
            for _ in range(attacks):
                self.assertTrue(u.stealthed)
                b.execute(u, Plan(None, u.tile, [], e, hits=[(e, 0)]))
            self.assertFalse(u.stealthed)
            self.assertEqual(u.stats()["evasion"], before["evasion"])

    def test_aggressive_stealth_is_a_bonus_action_before_the_attack(self):
        a = self.thief("Assassin")
        b, u, e = self.battle(a, tile=(2, 3))
        u.character.strategy, u.movement.left = "aggressive", 0
        b.cycles = 1
        plan = b.bonus_plan(u)
        self.assertTrue(plan.skill.stealth and plan.bonus)
        self.assertFalse(u.stealthed)                         # only thought about it
        u.tile = (0, 3)                                       # already behind it
        self.assertIsNone(b.bonus_plan(u))
        self.assertFalse(b.decide(u).skill is not None and b.decide(u).skill.stealth)
        u.tile = (4, 7)                                       # nobody in reach: the whole turn
        self.assertIsNone(b.bonus_plan(u))
        self.assertTrue(b.decide(u).skill.stealth)

    def test_extra_stealthy(self):
        from rpg.battle import Plan
        from rpg.skills import get_skill
        b, u, e = self.battle(self.thief("Assassin", rank=5), tile=(2, 3))
        b.execute(u, Plan(get_skill("Stealth"), u.tile, [], None))
        b.execute(u, Plan(None, u.tile, [], e, hits=[(e, 0)]))
        self.assertTrue(u.stealthed)                    # 2 attacks at rank 5
        b.execute(u, Plan(None, u.tile, [], e, hits=[(e, 0)]))
        self.assertFalse(u.stealthed)

    def test_aggressive_thief_goes_behind(self):
        from rpg.battle import Battle
        from rpg.combat import Enemy
        t = self.thief()
        b = Battle([(t, (2, 3), None, None)],
                   [(Enemy("Dummy", {"hp": 10 ** 6, "physical_damage": 1}), (1, 3))],
                   type("D", (), {"random": lambda self: 0.99})())
        u = b.units[0]
        u.movement.start_turn(u.stats()["movement"])
        plan = b.decide(u)
        self.assertLess(plan.tile[0], 1)                          # attacks from behind


def adept(trainee, cls, rank=1, weapon=None, strategy="aggressive", **attrs):
    c = Character("A", level=35, attributes=dict(ATTRS, INT=60, **attrs),
                  character_class=trainee, strategy=strategy)
    for _ in range(4):
        c.rank_up()
    take_class(c, cls)
    for _ in range(rank - 1):
        c.rank_up()
    if weapon is not None:
        c.equip(weapon)
    return c


def dummy_battle(c, enemies, tile=(3, 3), dice=0.99):
    from rpg.battle import Battle
    from rpg.combat import Enemy
    return Battle([(c, tile, None, None)],
                  [(Enemy("E{}".format(i), dict({"hp": 10 ** 6, "physical_damage": 1}, **st)), t)
                   for i, (st, t) in enumerate(enemies)],
                  type("D", (), {"random": lambda self: dice})())


def staff(element, spell="Gale"):
    from rpg.equipment import Weapon
    return Weapon("Staff", "staff", attack=10, innate_spell=spell, element=element)


class BowAdeptTest(unittest.TestCase):
    def bow(self):
        from rpg.equipment import Weapon
        return Weapon("Bow", "bow", attack=20)

    def test_barrage_cap_and_save(self):
        from rpg.equipment import Weapon
        base = Character("P", attributes=dict(ATTRS))
        base.equip(self.bow())
        gain, cap, save = base.barrage()
        self.assertEqual(adept("Bow Trainee", "Bow Adept", 1, self.bow()).barrage(),
                         (gain, cap + 1, save))
        self.assertEqual(adept("Bow Trainee", "Bow Adept", 3, self.bow()).barrage(),
                         (gain, cap + 1, save + 1))
        a = adept("Bow Trainee", "Bow Adept", 1)
        a.equip(Weapon("Sword", "sword", attack=20))
        self.assertIsNone(a.barrage())

    def test_proper_position(self):
        a = adept("Bow Trainee", "Bow Adept", 1, self.bow())
        b = dummy_battle(a, [({}, (1, 3))])
        u, e = b.units
        alone = u.stats()["physical_damage"]           # +20% joins the % pool
        self.assertEqual(alone, a.stats(extra_percent={"physical_damage": 20})["physical_damage"])
        e.tile = (3, 4)                                   # right beside
        self.assertEqual(u.stats()["physical_damage"], a.stats()["physical_damage"])
        e.tile = (2, 4)                                   # diagonal: still fine
        self.assertEqual(u.stats()["physical_damage"], alone)

    def test_rapid_fire(self):
        from rpg.battle import Plan
        a = adept("Bow Trainee", "Bow Adept", 5, self.bow())
        b = dummy_battle(a, [({}, (1, 3))])
        u, e = b.units
        u.barrage.last_target, u.barrage.stacks = e.uid, 2      # this attack: 3 shots
        one = b.hit_amount(u, e, None)
        second = b.hit_amount(u, e, None, damage_boost=5)     # % Damage pool
        third = b.hit_amount(u, e, None, damage_boost=10)
        b.execute(u, Plan(None, u.tile, [], e, hits=[(e, 0)]))
        self.assertEqual(10 ** 6 - e.hp, one + second + third)


class MageAdeptTest(unittest.TestCase):
    def test_magic_user_and_affinity(self):
        from rpg.skills import get_skill
        plain = Character("P", attributes=dict(ATTRS, INT=60), character_class="Mage Trainee")
        for _ in range(4):
            plain.rank_up()
        plain.equip(staff("water"))
        m = adept("Mage Trainee", "Mage Adept", 1, staff("water"))
        self.assertEqual(m.stats()["magical_damage"],
                         plain.stats(extra_percent={"magical_damage": 20})["magical_damage"])
        b = dummy_battle(m, [({}, (1, 3))])
        u, e = b.units
        from rpg.skills import skill_damage
        gale = get_skill("Gale")
        self.assertEqual(b.hit_amount(u, e, gale),
                         skill_damage(gale, u.stats(), e.stats(), u.weapon, 0,
                                      percent=gale.damage_percent * 130 // 100))

    def test_elemental_bonus_by_staff(self):
        plain = adept("Mage Trainee", "Mage Adept", 1, staff("fire"))
        fire = adept("Mage Trainee", "Mage Adept", 3, staff("fire"))
        wind = adept("Mage Trainee", "Mage Adept", 3, staff("wind"))
        wind1 = adept("Mage Trainee", "Mage Adept", 1, staff("wind"))
        self.assertEqual(wind.stats()["evasion"], wind1.stats()["evasion"] + 5)
        earth = adept("Mage Trainee", "Mage Adept", 3, staff("earth"))
        earth1 = adept("Mage Trainee", "Mage Adept", 1, staff("earth"))
        self.assertGreater(earth.stats()["physical_defense"], earth1.stats()["physical_defense"])
        self.assertEqual(earth.stats()["magical_damage"], earth1.stats()["magical_damage"])
        self.assertGreater(fire.stats()["magical_damage"], plain.stats()["magical_damage"])

    def test_fire_affinity_burn(self):
        from rpg.elements import BurnTracker
        burn = BurnTracker()
        burn.fire_hit("e", 100)
        burn.fire_hit("e", 100, 25)
        self.assertEqual(burn.start_turn("e"), 20 + 25)

    def test_wind_affinity(self):
        from rpg.skills import get_skill
        m = adept("Mage Trainee", "Mage Adept", 5, staff("wind"))
        b = dummy_battle(m, [({}, (2, 2)), ({}, (2, 3)), ({}, (2, 4))])
        u, e = b.units[0], b.units[1]
        gust = get_skill("Gust")
        one = b.hit_amount(u, e, gust, damage_boost=15)
        b.aoe_targets = 3
        self.assertEqual(b.hit_amount(u, e, gust), one)       # +5% x 3 in the % Damage pool
        b.aoe_targets = 1
        plans = [p for p in b.plans(u) if p.skill is gust and len(p.hits) == 3]
        self.assertTrue(plans)
        self.assertEqual(plans[0].hits[0][1], one)

    def test_water_affinity_staggers(self):
        from rpg.battle import Plan
        from rpg.skills import get_skill
        m = adept("Mage Trainee", "Mage Adept", 5, staff("water", "Gale"))
        m.skills = lambda: ["Push"]
        b = dummy_battle(m, [({}, (2, 3))])
        u, e = b.units
        b.execute(u, Plan(get_skill("Push"), u.tile, [], e, hits=[(e, 0)]))
        self.assertEqual(e.tile, (1, 3))
        self.assertEqual(e.movement.staggered, 1)

    def test_earth_affinity(self):
        from rpg.battle import Plan
        from rpg.skills import get_skill
        m = adept("Mage Trainee", "Mage Adept", 5, staff("earth"))
        b = dummy_battle(m, [({}, (2, 3))])
        u, e = b.units
        before = b.hit_amount(u, e, None)
        b.execute(u, Plan(get_skill("Shake"), u.tile, [], e, hits=[(e, 0)]))
        self.assertEqual(e.earth_marked, 10)
        # a debuff on the target: x 110% on hits against it, before defense
        patk, pdef = u.stats()["magical_damage"], e.stats()["magical_defense"]
        self.assertEqual(before, patk - pdef)
        self.assertEqual(b.hit_amount(u, e, None), patk * 110 // 100 - pdef)
        b.take_turn(e)                                    # its Staggered turn ends
        self.assertEqual(e.earth_marked, 0)


class ClericAdeptTest(unittest.TestCase):
    def test_healing_perks(self):
        from rpg.damage import total_attack
        from rpg.skills import get_skill
        heal = get_skill("Heal")
        c1 = adept("Cleric Trainee", "Cleric Adept", 1, staff("water"))
        st = c1.stats()
        matk = total_attack(st, "magical", c1.equipment["weapon"])
        self.assertEqual(c1.heal_amount(heal, st),
                         20 + matk * 8 // 100 + matk * 5 // 100)
        self.assertEqual(c1.skill_mp_cost(heal), 14)              # 20 x 70%
        c5 = adept("Cleric Trainee", "Cleric Adept", 5, staff("water"))
        st5 = c5.stats()
        self.assertEqual(c5.heal_amount(heal, st5), c1.heal_amount(heal, st5) * 150 // 100)

    def test_purify_unlocks_at_rank_3(self):
        self.assertNotIn("Purify", adept("Cleric Trainee", "Cleric Adept", 1, staff("water")).skills())
        self.assertIn("Purify", adept("Cleric Trainee", "Cleric Adept", 3, staff("water")).skills())
        m = Character("M", attributes=dict(ATTRS))
        m.equip(staff("water"))
        self.assertNotIn("Purify", m.skills())                  # not a normal healing spell

    def test_purify_removes_all_debuffs(self):
        from rpg.battle import Plan
        from rpg.skills import get_skill
        c = adept("Cleric Trainee", "Cleric Adept", 3, staff("water"))
        friend = Character("F", attributes=dict(ATTRS))
        from rpg.battle import Battle
        from rpg.combat import Enemy
        b = Battle([(c, (3, 3), None, None), (friend, (3, 4), None, None)],
                   [(Enemy("E", {"hp": 100}), (0, 0))],
                   type("D", (), {"random": lambda self: 0.99})())
        u, f = b.units[0], b.units[1]
        f.stunned, f.poison = 1, [(5, "E 1")]
        b.burn.fire_hit(f.uid, 100)
        f.movement.stagger(2)
        f.stat_mods["physical_defense"] = -7
        f.armor_broken = 7
        pdef = f.stats()["physical_defense"]
        self.assertEqual(set(b.debuffs(f)), {"stun", "poison", "burn", "stagger", "armor break"})
        u.character.strategy = "support"                       # healers purify
        plan = b.decide(u)
        self.assertTrue(plan.skill.cleanse)
        self.assertIs(plan.heal_target, f)
        b.execute(u, plan)
        self.assertEqual(b.debuffs(f), [])
        self.assertEqual(f.stats()["physical_defense"], pdef + 7)
        self.assertEqual(u.mp, u.max_mp - 50)
        u.mp = u.max_mp
        self.assertFalse(b.purify_plans(u))
        f.bleed = 1000                                         # Bleed alone is worth it
        self.assertIs(b.decide(u).heal_target, f)

    def test_affinities_need_the_spells_element(self):
        from rpg.battle import Plan
        from rpg.skills import get_skill
        m = adept("Mage Trainee", "Mage Adept", 5, staff("wind", "Volcano"))
        b = dummy_battle(m, [({}, (2, 2)), ({}, (2, 3))])
        u, e = b.units[0], b.units[1]
        volcano = get_skill("Volcano")
        one = b.hit_amount(u, e, volcano)
        b.aoe_targets = 2
        self.assertEqual(b.hit_amount(u, e, volcano), one)       # fire spell: no wind bonus


class GeneralistTest(unittest.TestCase):
    def gen(self, rank=1, levels=None, weapon=None):
        c = adept("All-Rounder", "Generalist", rank, weapon)
        c.arts_levels = dict(levels or {})
        return c

    def test_unlock_and_inherits_all_rounder(self):
        names = sorted(p.name for p in self.gen(5).class_info().perks)
        self.assertEqual(names, ["Great Initiator", "Jack of All Trades", "Lucky",
                                 "Multi-Talented", "Multi-Weapon Boost", "Nimble",
                                 "True Generalist"])

    def test_multi_talented_and_lucky(self):
        g = self.gen()
        c = g.class_info()
        self.assertEqual(g.mastery_exp_with_bonus("sword", 100), 150)
        self.assertEqual(g.mastery_exp_with_bonus("fire magic", 100), 150)
        self.assertEqual(g.character_exp_with_bonus(100), 150)
        self.assertEqual(g.loot_bonus(), 25)

    def test_highest_masteries(self):
        g = self.gen(levels={"sword": 3, "axe": 2, "spear": 2})
        self.assertEqual(g.top_masteries(), ["sword"])
        g.arts_levels["axe"] = 3
        self.assertEqual(g.top_masteries(), ["axe", "sword"])
        g.arts_levels["spear"] = 3
        self.assertEqual(len(g.top_masteries()), 3)
        g.arts_levels["axe"] = 4
        self.assertEqual(g.top_masteries(), ["axe"])
        self.assertEqual(self.gen(levels={"sword": 1, "axe": 1}).top_masteries(), [])
        from rpg.equipment import Weapon
        spread = self.gen(3, {"sword": 3, "fire magic": 3, "wind magic": 3,
                              "holy magic": 3}, Weapon("Sword", "sword", attack=20))
        self.assertEqual(len(spread.top_masteries()), 4)        # no staff needed
        self.assertEqual(spread.multi_weapon_boost(), 80)

    def test_multi_weapon_boost(self):
        from rpg.equipment import Weapon
        levels = {"sword": 3, "axe": 3, "spear": 2}
        g = self.gen(3, levels, Weapon("Sword", "sword", attack=20))
        self.assertEqual(g.multi_weapon_boost(), 40)            # 2 at the top, sword is one
        self.assertEqual(self.gen(1, levels, Weapon("Sword", "sword", attack=20))
                         .multi_weapon_boost(), 0)              # rank 3 perk
        spear = self.gen(3, levels, Weapon("Spear", "spear", attack=20))
        self.assertEqual(spear.multi_weapon_boost(), 0)         # spear isn't at the top
        st = self.gen(3, {"fire magic": 2}, staff("fire"))
        self.assertEqual(st.multi_weapon_boost(), 20)           # a staff: its element's magic
        b = dummy_battle(g, [({}, (2, 3))])
        u, e = b.units
        self.assertEqual(u.stats()["damage_bonus"], 40)      # in the % Damage pool
        hit = b.hit_amount(u, e, None)
        pdef = e.stats()["physical_defense"]
        self.assertEqual(hit, u.stats()["physical_damage"] * 140 // 100 - pdef)
        b.strike(u, e, None, "Basic Attack", dodgeable=False, amount=hit)
        self.assertEqual(10 ** 6 - e.hp, hit)

    def test_true_generalist(self):
        from rpg.equipment import Weapon
        levels = {"sword": 3, "axe": 3}
        four = self.gen(4, levels, Weapon("Sword", "sword", attack=20)).stats()
        five = self.gen(5, levels, Weapon("Sword", "sword", attack=20)).stats()
        self.assertEqual(five["initiative"], four["initiative"] + 2)   # 2 at the top
        self.assertEqual(five["evasion_cap"], four["evasion_cap"] + 2)
        self.assertEqual(five["evasion"], min(four["evasion"] + 8, five["evasion_cap"]))
        self.assertEqual(five["physical_damage"], four["physical_damage"] * 110 // 100)
        mage4 = self.gen(4, {"fire magic": 2}, staff("fire")).stats()
        mage5 = self.gen(5, {"fire magic": 2}, staff("fire")).stats()
        self.assertEqual(mage5["magical_damage"], mage4["magical_damage"] * 105 // 100)
        self.assertEqual(mage5["physical_damage"], mage4["physical_damage"])


if __name__ == "__main__":
    unittest.main()
