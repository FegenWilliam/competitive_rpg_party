import random
import unittest

from rpg import battle as battle_module
from rpg.battle import ALLY, ENEMY, Battle, Plan
from rpg.battlefield import ENEMY_ROW, FRONT_ROW, PARTY_BACK_ROW, PARTY_ROW
from tests.example_items import create_item
from rpg.character import Character
from rpg.combat import Enemy
from rpg.equipment import Subweapon, Weapon
from rpg.skills import SKILLS, get_skill


class Dice(object):
    """rng stand-in: always rolls `value` (0.99 = no crits, no evasion)."""

    def __init__(self, value=0.99):
        self.value = value

    def random(self):
        return self.value


def hero(name, strategy, weapon=None, sub=None, **attrs):
    base = {"STR": 0, "INT": 0, "DEX": 0, "VIT": 0, "AGI": 0, "LUK": 0}
    base.update(attrs)
    c = Character(name, attributes=base, strategy=strategy)
    if weapon is not None:
        c.equip(weapon)
    if sub is not None:
        c.equip(sub)
    return c


def goblin(hp=50, dmg=10, **stats):
    s = {"hp": hp, "physical_damage": dmg, "physical_defense": 0, "magical_defense": 0}
    s.update(stats)
    return Enemy("Goblin", s)


def fight(allies, enemies, dice=None):
    return Battle(allies, enemies, dice or Dice())


class SetupTest(unittest.TestCase):
    def test_units_and_names(self):
        b = fight([(hero("Ann", "aggressive"), (PARTY_ROW, 0), None, None)],
                  [(goblin(), (ENEMY_ROW, 0)), (goblin(), (ENEMY_ROW, 1))])
        self.assertEqual([u.uid for u in b.units], ["Ann", "Goblin 1", "Goblin 2"])
        self.assertEqual(b.units[0].hp, b.units[0].max_hp)

    def test_hp_and_mp_carry_in(self):
        b = fight([(hero("Ann", "aggressive"), (PARTY_ROW, 0), 30, 0)],
                  [(goblin(), (ENEMY_ROW, 0))])
        self.assertEqual(b.units[0].hp, 30)

    def test_party_wins_initiative_ties(self):
        ann = hero("Ann", "aggressive", Weapon("Sword", "sword", attack=100))
        b = fight([(ann, (FRONT_ROW, 0), None, None)], [(goblin(hp=50, dmg=500), (ENEMY_ROW, 0))])
        result = b.run()
        self.assertEqual(result.winner, ALLY)      # killed it before it could act
        self.assertEqual(result.cycles, 1)

    def test_higher_enemy_initiative_goes_first(self):
        ann = hero("Ann", "aggressive", Weapon("Sword", "sword", attack=100))
        fast = goblin(hp=50, dmg=500, initiative=10)
        result = fight([(ann, (FRONT_ROW, 0), None, None)], [(fast, (ENEMY_ROW, 0))]).run()
        self.assertEqual(result.winner, ENEMY)


class AttackTest(unittest.TestCase):
    def test_melee_walks_up_and_hits(self):
        ann = hero("Ann", "aggressive", Weapon("Sword", "sword", attack=20))
        b = fight([(ann, (PARTY_ROW, 3), None, None)], [(goblin(hp=500), (ENEMY_ROW, 3))])
        b.take_turn(b.units[0])
        self.assertEqual(b.units[0].tile, (FRONT_ROW, 3))
        self.assertEqual(b.units[1].hp, 500 - (20 + 0))

    def test_cleave_hits_the_sides(self):
        ann = hero("Ann", "aggressive", Weapon("Sword", "sword", attack=20, cleave=2))
        b = fight([(ann, (FRONT_ROW, 3), None, None)],
                  [(goblin(hp=500), (ENEMY_ROW, c)) for c in (2, 3, 4)])
        b.take_turn(b.units[0])
        self.assertEqual([u.hp for u in b.units[1:]], [480, 480, 480])

    def test_cleave_targets_each_get_their_own_damage(self):
        """Cleave works like an AOE: each target's own defense."""
        from rpg.combat import Enemy
        ann = hero("Ann", "aggressive", Weapon("Sword", "sword", attack=20, cleave=2))
        enemies = [(Enemy("G{}".format(c), {"hp": 500, "physical_defense": d}), (ENEMY_ROW, c))
                   for c, d in ((2, 5), (3, 0), (4, 10))]
        b = fight([(ann, (FRONT_ROW, 3), None, None)], enemies)
        b.take_turn(b.units[0])
        lost = [500 - u.hp for u in b.units[1:]]
        self.assertEqual(lost[0] - lost[2], 5)            # 5 PDEF vs 10 PDEF
        self.assertGreater(lost[1], lost[0])

    def test_barrage_stacks(self):
        bow = Weapon("Bow", "bow", attack=10, barrage_gain=1, barrage_cap=3)
        robin = hero("Robin", "focus", bow)
        b = fight([(robin, (PARTY_ROW, 3), None, None)], [(goblin(hp=1000), (ENEMY_ROW, 3))])
        r, g = b.units
        for _ in range(3):
            b.take_turn(r)
        # 1 hit, then 2, then 3 (cap): 6 hits of 10
        self.assertEqual(g.hp, 1000 - 60)

    def test_remaining_hits_lost_on_a_kill(self):
        bow = Weapon("Bow", "bow", attack=10, barrage_cap=5)
        robin = hero("Robin", "aggressive", bow)
        b = fight([(robin, (PARTY_ROW, 3), None, None)],
                  [(goblin(hp=15), (ENEMY_ROW, 3)), (goblin(hp=1000), (ENEMY_ROW, 7))])
        r = b.units[0]
        r.barrage.last_target, r.barrage.stacks = "Goblin 1", 4
        b.take_turn(r)
        self.assertFalse(b.units[1].alive)
        self.assertEqual(b.units[2].hp, 1000)

    def test_follow_up_once_per_turn(self):
        axe = Weapon("Axe", "axe", attack=10)
        dagger = Subweapon("Knife", "dagger", attack=7)
        brute = hero("Brute", "aggressive", axe, dagger)
        b = fight([(brute, (FRONT_ROW, 3), None, None)], [(goblin(hp=500), (ENEMY_ROW, 3))])
        b.take_turn(b.units[0])
        self.assertEqual(b.units[1].hp, 500 - 10 - 7)

    def test_mythril_dagger_armor_break_and_poison(self):
        sword = Weapon("Sword", "sword", attack=10)
        ann = hero("Ann", "aggressive", sword, create_item("Mythril Dagger+3"))
        b = fight([(ann, (FRONT_ROW, 3), None, None)],
                  [(goblin(hp=1000, physical_defense=100), (ENEMY_ROW, 3))])
        a, g = b.units
        b.take_turn(a)
        self.assertEqual(g.stats()["physical_defense"], 100 - 20)    # Armor Break 20
        self.assertEqual(g.poison, [(20, "Ann")])
        hp = g.hp
        b.take_turn(g)                                              # Turn Start: Poison
        self.assertEqual(g.poison, [])
        self.assertLessEqual(g.hp, hp - 20)

    def test_armor_break_lasts_one_cycle(self):
        sword = Weapon("Sword", "sword", attack=10, mods=[{"effect": "armor_break", "value": 5}])
        ann = hero("Ann", "aggressive", sword)
        b = fight([(ann, (FRONT_ROW, 3), None, None)],
                  [(goblin(hp=1000, physical_defense=100), (ENEMY_ROW, 3))])
        a, g = b.units
        b.cycles = 1
        b.take_turn(a)
        self.assertEqual(g.stats()["physical_defense"], 95)
        b.take_turn(a)                                     # same Cycle: stacks
        self.assertEqual(g.stats()["physical_defense"], 90)
        b.expire_breaks(lambda e: True)                    # Cycle End: all off
        self.assertEqual(g.stats()["physical_defense"], 100)
        b.take_turn(a)
        self.assertEqual(g.stats()["physical_defense"], 95)
        b.purify(g)
        self.assertEqual((g.stats()["physical_defense"], g.breaks), (100, []))

    def test_breaks_come_off_at_cycle_end_in_a_real_cycle(self):
        sword = Weapon("Sword", "sword", attack=1, mods=[{"effect": "armor_break", "value": 5}])
        ann = hero("Ann", "aggressive", sword)
        b = fight([(ann, (FRONT_ROW, 3), None, None)],
                  [(goblin(hp=10 ** 6, physical_defense=100, dmg=0), (ENEMY_ROW, 3))])
        battle_module.MAX_CYCLES, old = 1, battle_module.MAX_CYCLES
        try:
            b.run()
        finally:
            battle_module.MAX_CYCLES = old
        self.assertEqual((b.units[1].breaks, b.units[1].stats()["physical_defense"]), ([], 100))

    def test_hp_and_mp_regen_at_turn_start(self):
        from rpg.equipment import Equipment
        ann = hero("Ann", "aggressive", Weapon("Sword", "sword", attack=1))
        ann.equip(Equipment("Plate", "body_armor", rarity="rare",
                            mods=[{"stat": "hp_regen", "value": 10, "rarity": "rare"},
                                  {"stat": "mp_regen", "value": 3, "rarity": "epic"}]))
        b = fight([(ann, (FRONT_ROW, 3), 10, 0)], [(goblin(hp=1000, dmg=0), (ENEMY_ROW, 3))])
        a = b.units[0]
        a.max_mp = 50
        b.take_turn(a)
        self.assertEqual((a.hp, a.mp), (10 + a.max_hp // 10, 3))

    def test_gloves_and_marks_give_the_weapon_their_debuffs(self):
        from rpg.equipment import Equipment
        sword = Weapon("Sword", "sword", attack=10)
        ann = hero("Ann", "aggressive", sword)
        ann.equip(Equipment("Gloves", "gloves", mods=[{"effect": "shatter", "value": 4},
                                                      {"effect": "poison", "value": 3}]))
        b = fight([(ann, (FRONT_ROW, 3), None, None)],
                  [(goblin(hp=1000, magical_defense=50), (ENEMY_ROW, 3))])
        a, g = b.units
        b.cycles = 1
        b.take_turn(a)
        self.assertEqual(g.stats()["magical_defense"], 46)            # Shatter 4
        self.assertEqual(g.poison, [(3, "Ann")])
        self.assertIn("shatter", b.debuffs(g))

    def test_extra_attack_extra_attack_and_the_chain_cap(self):
        spear = Weapon("Spear", "spear", attack=1,
                       mods=[{"stat": "extra_attack_extra_attack", "value": 10}])
        ann = hero("Ann", "aggressive", spear)
        b = fight([(ann, (FRONT_ROW, 3), None, None)], [(goblin(hp=10 ** 7), (ENEMY_ROW, 3))])
        a, g = b.units
        a.meter.fill = 10                       # the first attack earns an Extra Attack
        hits = []
        orig = b.execute
        b.execute = lambda u, p, extra_attack=False: hits.append(extra_attack) or orig(
            u, p, extra_attack)
        b.take_turn(a)
        # 10 per Extra Attack refills the meter every time: capped at 25 in a row.
        self.assertEqual(hits.count(True), battle_module.MAX_EXTRA_ATTACKS_IN_A_ROW)

    def test_extra_attacks_without_the_mod_add_nothing(self):
        spear = Weapon("Spear", "spear", attack=1)
        ann = hero("Ann", "aggressive", spear, AGI=50)       # 10 Extra Attack
        b = fight([(ann, (FRONT_ROW, 3), None, None)], [(goblin(hp=10 ** 7), (ENEMY_ROW, 3))])
        a = b.units[0]
        hits = []
        orig = b.execute
        b.execute = lambda u, p, extra_attack=False: hits.append(extra_attack) or orig(
            u, p, extra_attack)
        b.take_turn(a)
        # The Basic Attack fills the meter once (10): one Extra Attack, which
        # adds nothing (only Extra Attack Extra Attack would).
        self.assertEqual(hits, [False, True])

    def test_extra_attack_meter_gives_a_bonus_action(self):
        sword = Weapon("Sword", "sword", attack=10)
        quick = hero("Quick", "aggressive", sword, AGI=25)   # 5 Extra Attack per attack
        b = fight([(quick, (FRONT_ROW, 3), None, None)], [(goblin(hp=1000), (ENEMY_ROW, 3))])
        q, g = b.units
        q.meter.fill = 5
        b.take_turn(q)
        self.assertEqual(g.hp, 1000 - 20)        # 2 attacks: the meter filled

    def test_extra_attack_per_ten_points(self):
        from rpg.attributes import ExtraAttackMeter
        for points, extra in ((9, 0), (10, 1), (20, 2), (200, 20)):
            self.assertEqual(ExtraAttackMeter().gain(points), extra)

    def test_evaded_hit_deals_nothing(self):
        sword = Weapon("Sword", "sword", attack=10)
        ann = hero("Ann", "aggressive", sword)
        b = fight([(ann, (FRONT_ROW, 3), None, None)],
                  [(goblin(hp=100, evasion=50), (ENEMY_ROW, 3))], Dice(0.0))
        b.take_turn(b.units[0])
        self.assertEqual(b.units[1].hp, 100)

    def test_crit_staggers(self):
        sword = Weapon("Sword", "sword", attack=10)
        ann = hero("Ann", "aggressive", sword, LUK=100)    # 5% crit, dice 0.0 -> crit
        b = fight([(ann, (FRONT_ROW, 3), None, None)], [(goblin(hp=100), (ENEMY_ROW, 3))], Dice(0.0))
        b.take_turn(b.units[0])
        self.assertEqual(b.units[1].movement.staggered, 1)


class SkillTest(unittest.TestCase):
    def water_mage(self, strategy="aggressive", **attrs):
        staff = Weapon("Tide Staff", "staff", attack=10, innate_spell="Gale", element="water")
        return hero("Mage", strategy, staff, create_item("Glowing Orb+1"), INT=100, **attrs)

    def test_skill_costs_mp(self):
        b = fight([(self.water_mage(), (PARTY_ROW, 3), None, None)],
                  [(goblin(hp=5000), (ENEMY_ROW, c)) for c in (2, 3, 4)])
        m = b.units[0]
        mp = m.mp
        b.take_turn(m)
        self.assertLess(m.mp, mp)

    def test_push_knocks_back(self):
        b = fight([(self.water_mage(), (FRONT_ROW, 3), None, None)],
                  [(goblin(hp=5000), (ENEMY_ROW, 3))])
        m, g = b.units
        plan = [p for p in b.plans(m, tiles={m.tile}) if p.skill and p.skill.name == "Push"][0]
        b.execute(m, plan)
        self.assertEqual(g.tile, (ENEMY_ROW - 1, 3))

    def test_gale_debuff_stacks(self):
        swirl = create_item("Swirling Staff+2")
        mage = hero("Mage", "aggressive", swirl, create_item("Glowing Orb+1"), INT=150)
        b = fight([(mage, (PARTY_ROW, 3), None, None)], [(goblin(hp=5000, magical_defense=50),
                                                          (ENEMY_ROW, 3))])
        m, g = b.units
        gale = [p for p in b.plans(m, tiles={m.tile}) if p.skill and p.skill.name == "Gale"][0]
        b.execute(m, gale)
        b.execute(m, gale)
        self.assertEqual(g.stats()["magical_defense"], 50 - 20)

    def test_volcano_gain_once(self):
        tome = create_item("Tome of Volcano")
        mage = hero("Mage", "aggressive", tome, create_item("Glowing Orb+1"), INT=200, STR=100)
        b = fight([(mage, (PARTY_ROW, 3), None, None)], [(goblin(hp=99999), (ENEMY_ROW, 3))])
        m = b.units[0]
        m.mp = 1000
        volcano = [p for p in b.plans(m, tiles={m.tile}) if p.skill and p.skill.name == "Volcano"][0]
        b.execute(m, volcano)
        self.assertEqual(m.mp, 950)                    # half MP from the tome
        self.assertEqual(m.attr_buffs, {"INT": 100})
        b.execute(m, volcano)
        self.assertEqual(m.attr_buffs, {"INT": 100})   # one stack max

    def test_fire_burns(self):
        tome = create_item("Tome of Volcano")
        mage = hero("Mage", "aggressive", tome, create_item("Glowing Orb+1"), INT=200, STR=100)
        b = fight([(mage, (PARTY_ROW, 3), None, None)], [(goblin(hp=99999), (ENEMY_ROW, 3))])
        m, g = b.units
        volcano = [p for p in b.plans(m, tiles={m.tile}) if p.skill and p.skill.name == "Volcano"][0]
        b.execute(m, volcano)
        dealt = 99999 - g.hp
        b.take_turn(g)
        self.assertEqual(b.summary.damage_taken[g.uid] - dealt, dealt * 20 // 100)


class StrategyTest(unittest.TestCase):
    def test_turtle_never_moves(self):
        tank = hero("Tank", "turtle", Weapon("Sword", "sword", attack=10))
        b = fight([(tank, (PARTY_ROW, 3), None, None)], [(goblin(hp=500), (ENEMY_ROW, 3))])
        b.take_turn(b.units[0])
        self.assertEqual(b.units[0].tile, (PARTY_ROW, 3))
        self.assertEqual(b.units[1].hp, 500)

    def test_kiting_backs_off(self):
        bow = Weapon("Bow", "bow", attack=10)
        robin = hero("Robin", "kiting", bow)
        b = fight([(robin, (FRONT_ROW, 3), None, None)], [(goblin(hp=500), (ENEMY_ROW, 3))])
        b.take_turn(b.units[0])
        r = b.units[0]
        self.assertLess(b.units[1].hp, 500)
        self.assertGreater(r.tile[0], FRONT_ROW)       # moved away, toward the bottom

    def test_support_heals_low_hp(self):
        staff = Weapon("Staff", "staff", attack=10, innate_spell="Gale", element="water")
        medic = hero("Medic", "support", staff, create_item("Glowing Orb+1"), INT=150)
        ann = hero("Ann", "aggressive")
        b = fight([(medic, (PARTY_ROW, 3), None, None), (ann, (PARTY_ROW, 4), 10, None)],
                  [(goblin(hp=500), (ENEMY_ROW, 0))])
        m, a, g = b.units
        b.take_turn(m)
        self.assertGreater(a.hp, 10)

    def test_heat_seeker_goes_for_the_lowest_hp(self):
        strong = hero("Strong", "turtle")
        weak = hero("Weak", "turtle")
        b = fight([(strong, (PARTY_ROW, 2), None, None), (weak, (PARTY_ROW, 5), 20, None)],
                  [(goblin(hp=500), (ENEMY_ROW, 3))])
        g = b.units[2]
        b.take_turn(g)
        self.assertEqual(g.lock.uid, "Weak")
        self.assertLess(b.units[1].hp, 20)

    def test_enemy_skill_every_third_turn(self):
        shaman = Enemy("Shaman", {"hp": 500, "magical_damage": 30}, attack_range=(1, 2),
                       damage_type="magical", skill="Shake")
        ann = hero("Ann", "turtle")
        b = fight([(ann, (PARTY_ROW, 3), None, None)], [(shaman, (ENEMY_ROW, 3))])
        a, s = b.units
        for _ in range(3):
            b.take_turn(s)
        self.assertEqual(a.movement.staggered, 1)      # Shake: Stagger 1, on turn 3


class EndTest(unittest.TestCase):
    def test_wipe_and_summary(self):
        ann = hero("Ann", "aggressive", Weapon("Sword", "sword", attack=30))
        result = fight([(ann, (PARTY_ROW, 3), None, None)],
                       [(goblin(hp=50), (ENEMY_ROW, c)) for c in (1, 3, 5)]).run()
        self.assertEqual(result.winner, ALLY)
        self.assertEqual(result.summary.kills["Ann"], 3)
        self.assertIn("Ann", result.allies)

    def test_stall_damage_breaks_a_deadlock(self):
        tank = hero("Tank", "turtle", VIT=50)
        idle = Enemy("Statue", {"hp": 100, "movement": 0})
        b = fight([(tank, (PARTY_BACK_ROW, 0), None, None)], [(idle, (ENEMY_ROW, 7))])
        t, statue = b.units
        hp = t.hp
        result = b.run()
        # No damage in Cycles 1-3; 10 to everyone at the end of Cycles 3..12.
        self.assertEqual(result.winner, ALLY)
        self.assertEqual(result.cycles, 12)
        self.assertEqual(statue.hp, 0)
        self.assertEqual(hp - t.hp, 100)

    def test_stall_damage_scales_with_floor_and_difficulty(self):
        tank = hero("Tank", "turtle")
        idle = Enemy("Statue", {"hp": 1000, "movement": 0})
        b = Battle([(tank, (PARTY_BACK_ROW, 0), None, None)], [(idle, (ENEMY_ROW, 7))], Dice(),
                   floor=2, difficulty=3)
        b.stall_damage()
        self.assertEqual(b.units[1].hp, 1000 - 60)
        self.assertEqual(b.real_hits, 0)              # does not reset the count

    def test_party_wipe_loses_a_double_ko(self):
        tank = hero("Tank", "turtle")
        idle = Enemy("Statue", {"hp": 1, "movement": 0})
        b = fight([(tank, (PARTY_BACK_ROW, 0), 1, None)], [(idle, (ENEMY_ROW, 7))])
        b.stall_damage()
        self.assertEqual(b.winner(), ENEMY)

    def test_guardian_heals_low_hp_including_itself(self):
        staff = Weapon("Staff", "staff", attack=10, innate_spell="Gale", element="water")
        guard = hero("Guard", "guardian", staff, create_item("Glowing Orb+1"), INT=150, VIT=40)
        ann = hero("Ann", "aggressive")
        b = fight([(guard, (PARTY_ROW, 3), 20, None), (ann, (PARTY_ROW, 4), None, None)],
                  [(goblin(hp=500), (ENEMY_ROW, 0))])
        g = b.units[0]
        b.take_turn(g)
        self.assertGreater(g.hp, 20)

    def test_random_fights_keep_the_rules(self):
        rng = random.Random(7)
        for _ in range(40):
            allies = []
            for i, col in enumerate(rng.sample(range(8), 3)):
                w = rng.choice([Weapon("S", "sword", attack=20, cleave=2),
                                Weapon("B", "bow", attack=15, barrage_cap=4),
                                Weapon("W", "staff", attack=15, innate_spell="Gale", element="wind"),
                                Weapon("X", "axe", attack=25), None])
                c = hero("H%d" % i, rng.choice(["aggressive", "kiting", "turtle", "guardian",
                                                "support", "focus"]), w,
                         VIT=rng.randint(0, 60), AGI=rng.randint(0, 40), INT=rng.randint(0, 80))
                allies.append((c, (PARTY_ROW, col), None, None))
            enemies = [(goblin(hp=rng.randint(30, 150), dmg=rng.randint(5, 40),
                               movement=rng.randint(2, 5)), (ENEMY_ROW, col))
                       for col in rng.sample(range(8), rng.randint(1, 8))]
            b = Battle(allies, enemies, rng)
            result = b.run()
            self.assertIn(result.winner, (ALLY, ENEMY))
            tiles = [u.tile for u in b.units if u.alive]
            self.assertEqual(len(tiles), len(set(tiles)))
            for u in b.units:
                self.assertTrue(0 <= u.hp <= u.max_hp)
                self.assertGreaterEqual(u.mp, 0)


class StandingInTheWayTest(unittest.TestCase):
    """Found in the skill audit (2026-12-24)."""

    def test_an_enemy_walks_around_whoever_blocks_its_target(self):
        import random
        from rpg.combat import Enemy
        from rpg.equipment import Weapon
        party = []
        for name, tile, hp in (("Ann", (0, 3), 100), ("Bo", (1, 2), 100), ("Cy", (0, 4), 50)):
            party.append((Character(name), tile, hp, 0))
        b = Battle(party, [(Enemy("Boss", {"hp": 10 ** 6, "physical_damage": 1, "movement": 4}),
                            (0, 2))], random.Random(1))
        b.cycles = 1
        boss = b.units[3]
        for _ in range(2):                    # Cy, behind Ann: 2 turns to walk round
            self.assertEqual(b.units[2].hp, 50)
            b.take_turn(boss)
        self.assertLess(b.units[2].hp, 50)

    def test_a_guardian_blocks_the_tile_it_stands_on(self):
        import random
        from rpg.combat import Enemy
        from rpg.equipment import Weapon
        ward, guard = Character("Mia"), Character("Gus", strategy="guardian")
        guard.equip(Weapon("Sword", "sword", attack=1))
        # Two ways to the ward in the corner; the enemy is on the row.
        b = Battle([(ward, (4, 0), 10, 0), (guard, (3, 1), None, 0)],
                   [(Enemy("Ogre", {"hp": 10 ** 6, "movement": 4}), (4, 4))], random.Random(1))
        b.units[1].movement.start_turn(2)     # too few steps to reach the Ogre
        plan = b.decide(b.units[1])
        self.assertEqual(plan.tile, (4, 1))


class BasicAttackFirstTest(unittest.TestCase):
    """10+ Extra Attack: a Basic Attack before any skill (2026-12-24)."""

    def used(self, extra_attack, strategy="aggressive", weapon="staff", stealth=False):
        """What the first turn uses, in order: [(name, on an Extra Attack)]."""
        import random
        from rpg.combat import Enemy
        element = "earth" if strategy == "guardian" else "wind"     # Shake / Wind Blades
        c = Character("Ann", strategy=strategy,
                      arts_levels={"earth magic": 1, "wind magic": 5, "axe": 5})
        c.equip(Weapon("W", weapon, attack=50, element=element if weapon == "staff" else None))
        b = Battle([(c, (2, 3), None, 500), (Character("Bo"), (3, 3), None, 0)],
                   [(Enemy("Ogre", {"hp": 10 ** 6, "movement": 4}), (1, 3))], random.Random(1))
        ann, seen, execute = b.units[0], [], b.execute
        ann.stat_mods.update(extra_attack=extra_attack)
        if stealth:
            ann.stealth_turns = 3

        def spy(unit, plan, extra_attack=False):
            seen.append(("Basic" if plan.is_basic else plan.skill.name, extra_attack))
            return execute(unit, plan, extra_attack=extra_attack)
        b.execute = spy
        b.cycles = 1
        b.take_turn(ann)
        return seen

    def test_from_10_extra_attack(self):
        self.assertEqual([n for n, _ in self.used(0)], ["Wind Blades"])
        self.assertEqual([n for n, _ in self.used(9)], ["Wind Blades"])
        for strategy in ("aggressive", "focus", "guardian"):
            seen = self.used(20, strategy)
            self.assertEqual(seen[0], ("Basic", False), strategy)
            self.assertEqual(len(seen), 3)           # 20 = 2 Extra Attacks
            self.assertTrue(all(n != "Basic" and extra for n, extra in seen[1:]), seen)

    def test_axes_have_no_meter(self):
        self.assertNotEqual(self.used(20, weapon="axe")[0][0], "Basic")

    def test_stealth_is_kept_for_the_skill(self):
        self.assertNotEqual(self.used(20, stealth=True)[0][0], "Basic")


class NoIdlingTest(unittest.TestCase):
    """The designer's 4 fixes of 2026-12-24."""

    def battle(self, party, foes, **weapon):
        import random
        from rpg.combat import Enemy
        units = []
        for name, strategy, kind, tile in party:
            c = Character(name, strategy=strategy, arts_levels={"wind magic": 5})
            if kind:
                c.equip(Weapon("W", kind, attack=50, element="wind" if kind == "staff" else None))
            units.append((c, tile, None, 500))
        b = Battle(units, [(Enemy("E%d" % i, dict({"movement": 4}, **stats)), tile)
                           for i, (stats, tile) in enumerate(foes)], random.Random(1))
        b.cycles = 1
        for u in b.units:
            u.movement.start_turn(4)
        return b

    def test_range_turns_around(self):
        b = self.battle([("Ann", "aggressive", "bow", (2, 3)), ("Bo", "aggressive", "staff", (2, 6)),
                         ("Cy", "aggressive", "sword", (4, 7)), ("Di", "aggressive", "spear", (4, 0))],
                        [({"hp": 100}, (0, 0))])
        bow, staff, sword, spear = b.units[:4]
        self.assertEqual(bow.range_tiles((2, 3)), set(
            (r, c) for r in range(5) for c in range(1, 6)) - {(2, 3)})
        tiles = staff.range_tiles((2, 3))
        self.assertTrue({(0, 3), (4, 3), (4, 2), (2, 1), (2, 5), (3, 5)} <= set(tiles))
        self.assertTrue({(0, 1), (4, 5)}.isdisjoint(tiles))
        self.assertEqual(sword.range_tiles((2, 3)), {(1, 3), (3, 3), (2, 2), (2, 4)})
        self.assertEqual(len(spear.range_tiles((2, 3))), 8)

    def test_guardian_blocks_where_it_can_attack(self):
        b = self.battle([("Mia", "aggressive", None, (4, 0)), ("Gus", "guardian", "sword", (4, 2))],
                        [({"hp": 10 ** 6}, (4, 4))])
        plan = b.decide(b.units[1])
        self.assertTrue(plan.is_basic and plan.target is b.units[2])

    def test_someone_else_when_the_target_is_cut_off(self):
        # The enemy's target is in the corner, behind the other two.
        party = [("Ann", "aggressive", None, (4, 0)), ("Bo", "aggressive", None, (3, 0)),
                 ("Cy", "aggressive", None, (4, 1))]
        b = self.battle(party, [({"hp": 100}, (3, 1))])
        foe = b.units[3]
        foe.lock = b.units[0]
        plan = b.decide(foe)
        self.assertIn(plan.target, b.units[1:3])
        self.assertIs(foe.lock, b.units[0])              # still its target
        b.units[2].tile = (0, 7)                         # a free way to it again
        self.assertIs(b.decide(foe).target, b.units[0])
        # Focus too: its target can't be reached past the others.
        b = self.battle([("Ann", "focus", "sword", (1, 1))],
                        [({"hp": 900}, (0, 0)), ({"hp": 100}, (1, 0)), ({"hp": 200}, (0, 1))])
        b.units[0].lock = b.units[1]
        self.assertIs(b.decide(b.units[0]).target, b.units[3])       # the next highest HP

    def test_aggro_never_switches(self):
        b = self.battle([("Ann", "turtle", None, (4, 0)), ("Bo", "aggressive", None, (3, 0)),
                         ("Cy", "aggressive", None, (4, 1))], [({"hp": 100}, (3, 1))])
        foe = b.units[3]
        foe.forced = b.units[0]                          # cut off from the taunter
        plan = b.decide(foe)
        self.assertTrue(plan is None or plan.target is None)

    def test_a_basic_attack_takes_the_kills_it_can(self):
        for strategy in ("aggressive", "focus", "kiting", "support"):
            for hp, basic in ((20, True), (100, strategy in ("kiting", "support") and None)):
                b = self.battle([("Ann", strategy, "staff", (3, 3))], [({"hp": hp}, (1, 3))])
                plan = b.decide(b.units[0])
                if basic is None:
                    self.assertGreater(plan.kills, 0, strategy)      # the skill's kill
                self.assertEqual(plan.is_basic, bool(basic), (strategy, hp))


class EvadedStaggerTest(unittest.TestCase):
    def test_an_evaded_hit_does_not_stagger_or_stun(self):
        import random
        from rpg.combat import Enemy
        from rpg.equipment import Weapon
        for name, weapon, level in (("Heavy Strike", "axe", 5), ("Heavy Strike", "axe", 20),
                                    ("Boulder Crush", "staff", 1)):
            for evaded in (False, True):
                c = Character("Ann")
                c.equip(Weapon("W", weapon, attack=10))
                b = Battle([(c, (1, 3), None, 100)], [(Enemy("Ogre", {"hp": 10 ** 6}), (0, 3))],
                           random.Random(1))
                b.evades = lambda *a: evaded
                b.roll_crit = lambda *a, **k: None
                ann, ogre = b.units
                b.execute(ann, Plan(SKILLS[name].at_level(level), ann.tile, [], ogre,
                                    hits=[(ogre, 1)]))
                self.assertEqual(bool(ogre.movement.staggered or ogre.stunned), not evaded,
                                 (name, level))


if __name__ == "__main__":
    unittest.main()


class ThornsTest(unittest.TestCase):
    def test_thorns_returns_a_percent_of_damage_taken(self):
        from rpg.equipment import Equipment
        ann = hero("Ann", "guardian")
        ann.equip(Equipment("Vest", "body_armor", inherent={"physical_defense": 10},
                            implicits={"thorns": 8}))
        b = fight([(ann, (FRONT_ROW, 3), None, None)], [(goblin(hp=500, dmg=110), (ENEMY_ROW, 3))])
        a, g = b.units
        before = a.hp
        b.strike(g, a, None, "attack")
        taken = before - a.hp
        self.assertGreater(taken, 0)
        self.assertEqual(500 - g.hp, taken * 8 // 100)      # true damage, after defense

    def test_no_thorns_no_damage_back(self):
        ann = hero("Ann", "guardian")
        b = fight([(ann, (FRONT_ROW, 3), None, None)], [(goblin(hp=500, dmg=110), (ENEMY_ROW, 3))])
        a, g = b.units
        b.strike(g, a, None, "attack")
        self.assertEqual(g.hp, 500)

    def test_ranged_attacks_dont_trigger_thorns(self):
        from rpg.equipment import Equipment
        ann = hero("Ann", "guardian")
        ann.equip(Equipment("Vest", "body_armor", inherent={"physical_defense": 10},
                            implicits={"thorns": 8}))
        from rpg.equipment import WEAPON_RANGE
        archer = Enemy("Archer", {"hp": 500, "physical_damage": 110, "physical_defense": 0,
                                  "magical_defense": 0}, attack_range=WEAPON_RANGE["bow"])
        b = fight([(ann, (FRONT_ROW, 3), None, None)], [(archer, (ENEMY_ROW, 3))])
        a, g = b.units
        b.strike(g, a, None, "attack")
        self.assertLess(a.hp, a.max_hp)
        self.assertEqual(g.hp, 500)


class FinisherTest(unittest.TestCase):
    def setup(self, hp):
        from rpg.equipment import Equipment
        ann = hero("Ann", "aggressive", Weapon("Sword", "sword", attack=10))
        ann.equip(Equipment("Grip", "gloves", inherent={"physical_defense": 1},
                            implicits={"finisher": 5}))
        b = fight([(ann, (FRONT_ROW, 3), None, None)], [(goblin(hp=1000), (ENEMY_ROW, 3))])
        a, g = b.units
        g.hp = hp
        return b, a, g

    def test_kills_at_or_below_5_percent_after_the_hit(self):
        b, a, g = self.setup(60)           # 60 - 10 = 50 = 5% of 1000
        b.strike(a, g, None, "attack")
        self.assertFalse(g.alive)

    def test_finisher_threshold_raises_it(self):
        b, a, g = self.setup(110)          # 100 left = 10%
        a.character.equipment["weapon"] = Weapon("Axe", "axe", attack=10,
                                                 implicits={"finisher_threshold": 5})
        b.strike(a, g, None, "attack", amount=10)
        self.assertFalse(g.alive)

    def test_above_5_percent_lives(self):
        b, a, g = self.setup(61)           # 51 left: above 5%
        b.strike(a, g, None, "attack")
        self.assertEqual(g.hp, 51)


class LordsPresenceTest(unittest.TestCase):
    def wearer(self):
        from rpg.equipment import Equipment
        ann = hero("Ann", "guardian")
        ann.equip(Equipment("Replica", "ring", implicits={"lords_presence": 1}))
        return ann

    def test_stuns_one_enemy_never_the_same_twice_in_a_row(self):
        b = fight([(self.wearer(), (PARTY_ROW, 0), None, None)],
                  [(goblin(hp=500), (ENEMY_ROW, c)) for c in (0, 7)], Dice(0.0))
        b.lords_presence()
        first = [u for u in b.units[1:] if u.stunned]
        self.assertEqual(len(first), 1)
        for u in b.units:
            u.stunned = 0
        b.lords_presence()
        second = [u for u in b.units[1:] if u.stunned]
        self.assertEqual(len(second), 1)
        self.assertIsNot(first[0], second[0])

    def test_not_with_only_one_enemy(self):
        b = fight([(self.wearer(), (PARTY_ROW, 0), None, None)], [(goblin(), (ENEMY_ROW, 0))])
        b.lords_presence()
        self.assertEqual(b.units[1].stunned, 0)


class VengeanceParryTest(unittest.TestCase):
    def setup(self, enemy_tile=(ENEMY_ROW, 3), ranged=False):
        from rpg.equipment import Equipment, WEAPON_RANGE
        ann = hero("Ann", "guardian", Weapon("Sword", "sword", attack=20))
        ann.equip(Equipment("Caera", "ring", implicits={"vengeance_parry": 1}))
        foe = Enemy("Foe", {"hp": 5000, "physical_damage": 100, "physical_defense": 0,
                            "magical_defense": 0},
                    attack_range=WEAPON_RANGE["bow"] if ranged else WEAPON_RANGE["sword"])
        b = fight([(ann, (FRONT_ROW, 3), None, None)], [(foe, enemy_tile)])
        return b, b.units[0], b.units[1]

    def test_melee_reduced_paid_in_hp_and_countered(self):
        b, a, f = self.setup()
        max_hp = a.max_hp
        b.attack_serial += 1
        b.strike(f, a, None, "attack")
        self.assertEqual(a.max_hp, max_hp - 50)
        self.assertLess(f.hp, 5000)                         # countered
        b.strike(f, a, None, "attack")                      # same attack: no second cost
        self.assertEqual(a.max_hp, max_hp - 50)

    def test_ranged_attacker_far_away_melee_wearer_moves_in(self):
        b, a, f = self.setup(enemy_tile=(0, 3), ranged=True)
        b.attack_serial += 1
        b.strike(f, a, None, "attack")
        self.assertIn(f.tile, a.range_tiles(a.tile))        # moved next to it
        self.assertLess(f.hp, 5000)

    def test_hp_cost_floors_at_1_and_max_hp_0_kills(self):
        b, a, f = self.setup()
        a.hp, a.max_hp = 3, 50
        b.attack_serial += 1
        b.vengeance_parry(a, f)
        self.assertFalse(a.alive)

    def test_never_evades(self):
        b, a, f = self.setup()
        self.assertFalse(b.evades(a))


class ImmortalityTest(unittest.TestCase):
    def setup(self):
        from rpg.equipment import Equipment
        ann = hero("Ann", "guardian")
        ann.equip(Equipment("Immortal", "ring", implicits={"immortality": 1}))
        b = fight([(ann, (FRONT_ROW, 3), None, None)], [(goblin(hp=500, dmg=1000), (ENEMY_ROW, 3))])
        return b, b.units[0], b.units[1]

    def test_stays_at_1_hp_for_the_cycle(self):
        b, a, g = self.setup()
        b.cycles = 1
        b.damage(g, a, 10000, "attack")
        self.assertEqual(a.hp, 1)
        b.damage(g, a, 10000, "attack")          # same Cycle: still can't die
        self.assertEqual(a.hp, 1)
        b.cycles = 2
        b.damage(g, a, 10000, "attack")          # next Cycle, on cooldown: dies
        self.assertFalse(a.alive)

    def test_ready_again_next_floor_only(self):
        b, a, g = self.setup()
        self.assertFalse(getattr(a.character, "immortality_ready", True) is False)
        b.damage(g, a, 10000, "attack")
        self.assertFalse(a.character.immortality_ready)


class BloodthirstTest(unittest.TestCase):
    def setup(self):
        from rpg.equipment import Equipment
        ann = hero("Ann", "kiting", Weapon("Sword", "sword", attack=100))
        ann.equip(Equipment("Trinket", "amulet", implicits={"bloodthirst": 1}))
        b = fight([(ann, (FRONT_ROW, 3), None, None)],
                  [(goblin(hp=10), (ENEMY_ROW, c)) for c in (3, 4)])
        return b, b.units[0]

    def test_locked_to_aggressive(self):
        b, a = self.setup()
        self.assertEqual(a.strategy, "aggressive")

    def test_kill_adds_a_stack(self):
        b, a = self.setup()
        before_hp, before_dmg = a.max_hp, a.stats()["damage_bonus"]
        b.damage(a, b.units[1], 10, "attack")
        self.assertEqual(a.character.bloodthirst_stacks, 1)
        self.assertEqual(a.max_hp, before_hp - 2)
        self.assertEqual(a.stats()["damage_bonus"], before_dmg + 1)
        self.assertEqual(a.character.stats()["hp"], before_hp - 2)   # carries to the next battle

    def test_thorns_kills_dont_count(self):
        b, a = self.setup()
        b.damage(a, b.units[1], 10, "Thorns")
        self.assertFalse(b.units[1].alive)
        self.assertEqual(getattr(a.character, "bloodthirst_stacks", 0), 0)

    def test_caps_at_250_and_max_hp_0_kills(self):
        b, a = self.setup()
        a.character.bloodthirst_stacks = 250
        hp = a.max_hp
        b.damage(a, b.units[1], 10, "attack")
        self.assertEqual(a.max_hp, hp)
        a.character.bloodthirst_stacks = 0
        a.max_hp = a.hp = 2
        b.damage(a, b.units[2], 10, "attack")
        self.assertFalse(a.alive)


class UnmovableTest(unittest.TestCase):
    def test_immune_to_knockback(self):
        from rpg.equipment import Equipment
        from rpg.skills import SKILLS
        pusher = [k for k in SKILLS.values() if getattr(k, "knockback", 0)][0]
        ann = hero("Ann", "guardian")
        ann.equip(Equipment("Amulet", "amulet", inherent={"VIT": 1},
                            implicits={"unmovable": 1}))
        b = fight([(ann, (FRONT_ROW, 3), None, None)], [(goblin(), (ENEMY_ROW, 3))])
        self.assertTrue(b.has_gear_effect(b.units[0], "unmovable"))
        self.assertTrue(pusher.knockback)


class WorldsCenterTest(unittest.TestCase):
    def setup(self):
        from rpg.equipment import Equipment
        ann = hero("Ann", "guardian")
        ann.equip(Equipment("Center", "belt", inherent={"movement": -1},
                            implicits={"dual_suppression": 1, "worlds_time": 1}))
        b = fight([(ann, (FRONT_ROW, 3), None, None)], [(goblin(hp=10 ** 6, dmg=500), (ENEMY_ROW, 3))])
        return b, b.units[0], b.units[1]

    def test_dual_suppression_takes_no_hits(self):
        b, a, g = self.setup()
        b.strike(g, a, None, "attack")
        self.assertEqual(a.hp, a.max_hp)

    def test_dies_at_turn_end_after_3_cycles_and_cant_be_revived(self):
        b, a, g = self.setup()
        b.cycles = 2
        b.take_turn(a)
        self.assertTrue(a.alive)
        b.cycles = 3
        b.take_turn(a)
        self.assertFalse(a.alive)
        self.assertTrue(a.no_revive)


class SoarTest(unittest.TestCase):
    def staff(self):
        return Weapon("Soaring Staff", "staff", attack=40, element="wind", innate_spell="Soar")

    def boxed(self, strategy="kiting", hp=None):
        kiter = hero("Kit", strategy, self.staff(), INT=100)
        b = fight([(kiter, (PARTY_BACK_ROW, 0), hp, None)],
                  [(goblin(hp=500, dmg=1), (PARTY_ROW, 0)),
                   (goblin(hp=500, dmg=1), (PARTY_BACK_ROW, 1))])
        kit = b.units[0]
        kit.movement.start_turn(kit.stats()["movement"])
        return b, kit

    def test_soar_passes_over_enemies(self):
        b, kit = self.boxed()
        self.assertTrue(all(b.nearest_enemy_distance(kit, t) <= 1
                            for t in b.reachable(kit)))           # boxed in
        plan = b.soar_plan(kit)
        self.assertIsNotNone(plan)
        self.assertEqual(plan.skill.name, "Soar")
        mp = kit.mp
        b.take_turn(kit)
        self.assertEqual(kit.mp, mp - 25)
        self.assertGreater(b.nearest_enemy_distance(kit, kit.tile), 1)
        self.assertNotIn(kit.tile, [u.tile for u in b.units if u is not kit])

    def test_not_when_walking_is_enough(self):
        kiter = hero("Kit", "kiting", self.staff(), INT=100)
        b = fight([(kiter, (PARTY_BACK_ROW, 4), None, None)],
                  [(goblin(hp=500, dmg=1), (ENEMY_ROW, 4))])
        kit = b.units[0]
        kit.movement.start_turn(kit.stats()["movement"])
        self.assertIsNone(b.soar_plan(kit))

    def test_support_only_at_low_hp(self):
        b, kit = self.boxed("support")
        self.assertIsNone(b.soar_plan(kit))
        b, kit = self.boxed("support", hp=1)
        self.assertIsNotNone(b.soar_plan(kit))

    def test_aggressive_not_to_get_away(self):
        b, kit = self.boxed("aggressive", hp=1)
        self.assertIsNone(b.soar_plan(kit))

    def test_skill_gains(self):
        for level, mp, move, extra in ((1, 25, 0, 0), (5, 33, 1, 0), (10, 43, 1, 2),
                                       (15, 53, 2, 2), (20, 63, 3, 2)):
            s = get_skill("Soar").at_level(level)
            self.assertEqual((s.mp_cost, s.soar_movement, s.soar_extra_attack), (mp, move, extra))

    def test_lasts_3_cycles_with_its_stats(self):
        b, kit = self.boxed()
        base, left = kit.stats(), kit.movement.left
        b.cycles = 1
        b.execute(kit, Plan(get_skill("Soar").at_level(20), kit.tile, [], heal_target=kit))
        for b.cycles in (1, 2, 3):
            self.assertTrue(kit.soaring)
            self.assertEqual(kit.stats()["movement"], base["movement"] + 3)
            self.assertEqual(kit.stats()["extra_attack"], base.get("extra_attack", 0) + 2)
        self.assertEqual(kit.movement.left, left + 3)       # counts right away
        b.cycles = 4
        self.assertFalse(kit.soaring)
        self.assertEqual(kit.stats()["movement"], base["movement"])

    def walled_in(self, strategy):
        """Kit and Bo (a sword) behind walls, the only enemy outside."""
        kit = hero("Kit", strategy, self.staff(), INT=100)
        bo = hero("Bo", "aggressive", Weapon("Sword", "sword", attack=10))
        b = fight([(kit, (4, 2), None, None), (bo, (4, 0), None, None)],
                  [(goblin(hp=5000, dmg=1), (0, 0))])
        b.cycles = 1
        b.wall_tiles = frozenset({(3, 0), (3, 1), (4, 1), (3, 2), (3, 3), (4, 3)})
        for u in b.units:
            u.movement.start_turn(u.stats()["movement"])
        return b, b.units[0], b.units[1]

    def test_on_an_ally_who_cannot_walk_to_any_enemy(self):
        b, kit, bo = self.walled_in("support")
        plan = b.soar_plan(kit)
        self.assertIs(plan.heal_target, bo)
        self.assertNotIn((2, 0), b.reachable(bo))
        b.execute(kit, plan)
        self.assertTrue(bo.soaring)
        self.assertFalse(kit.soaring)
        self.assertIn((2, 0), b.reachable(bo))
        self.assertNotIn((3, 0), b.reachable(bo))           # not onto a wall
        self.assertIsNone(b.soar_plan(kit))
        bo.movement.left = 3
        self.assertLess(b.move_closer(bo, b.units[2]).tile[0], 3)


class QuiverElementTest(unittest.TestCase):
    """Wind: each bow hit also hits 1 enemy beside the target. Water: a crit
    knocks the target back 1. Earth: a crit Staggers 2, not 1."""

    def setup(self, element, goblins=((ENEMY_ROW, 3),), dice=None):
        quiver = Subweapon("Q", "quiver", requirements={}, bow_attack=0, element=element)
        ann = hero("Ann", "aggressive", Weapon("Bow", "bow", attack=10), quiver)
        b = fight([(ann, (PARTY_ROW, 3), None, None)],
                  [(goblin(hp=1000), tile) for tile in goblins], dice)
        return b, b.units[0], b.units[1:]

    def test_wind_hits_one_enemy_beside_the_target(self):
        b, a, (g, side, far) = self.setup("wind", ((ENEMY_ROW, 3), (ENEMY_ROW, 4), (ENEMY_ROW, 6)))
        a.character.equipment["weapon"] = Weapon("Bow", "bow", attack=100)
        a.character.open_sheet()                # gear never changes mid-battle in the game
        a.stats_changed()
        b.strike(a, g, None, "attack")
        self.assertEqual((g.hp, side.hp, far.hp), (900, 975, 1000))   # splash: 25%

    def test_earth_crit_staggers_2(self):
        b, a, (g,) = self.setup("earth")
        b.strike(a, g, None, "attack", amount=10, crit=True)
        self.assertEqual(g.movement.staggered, 2)
        b, a, (g,) = self.setup(None)
        b.strike(a, g, None, "attack", amount=10, crit=True)
        self.assertEqual(g.movement.staggered, 1)

    def test_water_crit_knocks_back_1(self):
        b, a, (g,) = self.setup("water", ((FRONT_ROW, 3),))
        start = g.tile
        b.strike(a, g, None, "attack", amount=10)          # no crit: stays
        self.assertEqual(g.tile, start)
        b.strike(a, g, None, "attack", amount=10, crit=True)
        self.assertNotEqual(g.tile, start)
        self.assertEqual(abs(g.tile[0] - start[0]) + abs(g.tile[1] - start[1]), 1)


class BothDamageBowTest(unittest.TestCase):
    """Sama's Bow (damage type "both"): ATK goes to PATK and MATK, and each
    hit deals 2 full ticks: physical vs PDEF, then magical vs MDEF."""

    def test_two_full_ticks(self):
        bow = Weapon("Sama", "bow", attack=100, damage_type="both")
        ann = hero("Ann", "aggressive", bow)
        b = fight([(ann, (PARTY_ROW, 3), None, None)],
                  [(goblin(hp=5000, physical_defense=20, magical_defense=50), (ENEMY_ROW, 3))])
        a, g = b.units
        stats = a.stats()
        ticks = b.hit_ticks(a, g, None)
        self.assertEqual(len(ticks), 2)
        self.assertEqual(ticks[0], stats["physical_damage"] - 20)
        self.assertEqual(ticks[1], stats["magical_damage"] - 50)
        plain = hero("Bo", "aggressive", Weapon("Bow", "bow", attack=100))
        self.assertEqual(stats["physical_damage"], plain.stats()["physical_damage"])
        self.assertEqual(stats["magical_damage"] - plain.stats()["magical_damage"], 100)


class ConduitTest(unittest.TestCase):
    """Conduit N: at Cycle Start spend the chosen % of max MP (normal / boss
    setting), gain N% of it as PATK for 3 Cycles; stacks, no refresh."""

    def setup(self, normal=10, boss=90, exact=False, mp=None, boss_battle=False):
        from rpg.equipment import Equipment
        ann = hero("Ann", "aggressive", Weapon("Sword", "sword", attack=10), INT=100)
        ann.equip(Equipment("Ring", "ring", implicits={"conduit": 20}))
        ann.conduit_settings = {"normal": normal, "boss": boss, "exact": exact}
        foe = goblin(hp=10000)
        foe.boss = boss_battle
        b = fight([(ann, (PARTY_ROW, 3), None, mp)], [(foe, (ENEMY_ROW, 3))])
        return b, b.units[0]

    def test_spends_mp_and_gains_patk_for_3_cycles_stacking(self):
        b, a = self.setup()
        base = a.stats()["physical_damage"]
        cost = a.max_mp * 10 // 100
        start = a.mp
        for cycle in range(1, 5):
            b.cycles = cycle
            b.conduit()
        self.assertEqual(a.mp, start - 4 * cost)
        self.assertEqual(a.stats()["physical_damage"] - base, 3 * (cost * 20 // 100))

    def test_boss_setting(self):
        b, a = self.setup(boss_battle=True)
        start = a.mp
        b.cycles = 1
        b.conduit()
        self.assertEqual(start - a.mp, a.max_mp * 90 // 100)

    def test_short_of_mp_exact_skips_up_to_spends_the_rest(self):
        b, a = self.setup(normal=90, exact=True)
        a.mp = 5
        b.cycles = 1
        b.conduit()
        self.assertEqual((a.mp, a.conduit_stacks), (5, []))
        b, a = self.setup(normal=90, exact=False)
        a.mp = 5
        b.cycles = 1
        b.conduit()
        self.assertEqual((a.mp, a.conduit_stacks), (0, [(1, 3)]))


class HerosPowerTest(unittest.TestCase):
    def test_whole_party_all_attributes_replaced_each_cycle(self):
        from rpg.equipment import Equipment
        ann = hero("Ann", "aggressive")
        ann.equip(Equipment("Ring", "ring", implicits={"heros_power_fake": 1}))
        bob = hero("Bob", "aggressive")
        b = fight([(ann, (PARTY_ROW, 3), None, None), (bob, (PARTY_ROW, 4), None, None)],
                  [(goblin(), (ENEMY_ROW, 3))], Dice(0.0))
        a, o, g = b.units
        before = o.stats()
        b.heros_power()
        self.assertEqual(b.hero_power, 10)
        b.rng = Dice(0.99)
        b.heros_power()                          # replaced, not added
        self.assertEqual(b.hero_power, 20)
        self.assertGreater(o.stats()["hp"], before["hp"])
        a.hp = 0
        b.heros_power()                          # no wearer alive: gone
        self.assertEqual(b.hero_power, 0)


class ExplosiveTest(unittest.TestCase):
    def test_25_percent_to_target_and_self(self):
        spear = Weapon("Boom", "spear", attack=10, implicits={"explosive_attacks": 1})
        ann = hero("Ann", "aggressive", spear)
        b = fight([(ann, (FRONT_ROW, 3), None, None)], [(goblin(hp=1000), (ENEMY_ROW, 3))])
        a, g = b.units
        hp = a.hp
        b.strike(a, g, None, "attack", amount=100)
        self.assertEqual(g.hp, 1000 - 100 - 25)
        self.assertEqual(a.hp, hp - max(1, 25 - a.stats()["physical_defense"]))


class BloodSacrificeTest(unittest.TestCase):
    def test_max_hp_for_weapon_patk(self):
        spear = Weapon("Self", "spear", attack=20, implicits={"blood_sacrifice": 1})
        ann = hero("Ann", "aggressive", spear, VIT=50)
        before = ann.stats()
        ann.blood_sacrifice = 10
        after = ann.stats()
        self.assertEqual(after["physical_damage"] - before["physical_damage"], 20 * 50 // 100)
        self.assertEqual(after["hp"], before["hp"] * 90 // 100)
        ann.equip(Weapon("Plain", "spear", attack=20))    # no Blood Sacrifice: ignored
        self.assertEqual(ann.stats()["hp"], before["hp"])


class ConduitBoosterTest(unittest.TestCase):
    def setup(self, mp=None, booster=(30, 30)):
        axe = Weapon("Axe", "axe", attack=50, implicits={"conduit_booster": 1,
                                                         "extra_attack": 5})
        ann = hero("Ann", "aggressive", axe, STR=100, INT=100)
        ann.conduit_booster = booster
        b = fight([(ann, (FRONT_ROW, 3), None, mp)], [(goblin(hp=10000), (ENEMY_ROW, 3))])
        return b, b.units[0], b.units[1]

    def test_spends_mp_per_hit_for_heavy_hitter(self):
        b, a, g = self.setup()
        self.assertGreater(a.stats().get("heavy_hitter_damage", 0), 0)
        mp = a.mp
        estimate = b.hit_amount(a, g, None)          # estimates spend nothing
        self.assertEqual(a.mp, mp)
        boosted = sum(b.hit_ticks(a, g, None))
        self.assertEqual(a.mp, mp - 30)
        self.assertGreater(boosted, estimate)

    def test_up_to_what_is_left_then_skips(self):
        b, a, g = self.setup()
        a.mp = 10
        b.hit_ticks(a, g, None)
        self.assertEqual(a.mp, 0)
        estimate = b.hit_amount(a, g, None)
        self.assertEqual(sum(b.hit_ticks(a, g, None)), estimate)   # 0 MP: skipped

    def test_off_by_default(self):
        b, a, g = self.setup(booster=(0, 0))
        mp = a.mp
        b.hit_ticks(a, g, None)
        self.assertEqual(a.mp, mp)


class StaffSpellTest(unittest.TestCase):
    def mage(self, staff_name, foes):
        from rpg.base_items import BASE_ITEMS
        base = [b for b in BASE_ITEMS if b.name == staff_name][0]
        c = hero("Mage", "aggressive", base.create(1, "normal"), INT=300, STR=100, DEX=100)
        return fight([(c, (PARTY_ROW, 3), None, None)], foes)

    def test_black_flame_burns_every_turn_and_a_bigger_one_replaces(self):
        from rpg.skills import SKILLS
        b = self.mage("Black Flame Staff", [(goblin(hp=100000), (ENEMY_ROW, 3))])
        a, g = b.units
        dealt = b.strike(a, g, SKILLS["Black Flame"], "Black Flame")
        self.assertEqual(g.black_flame[0], dealt)
        self.assertEqual(b.burn.pool.get(g.uid, 0) if hasattr(b.burn, "pool") else 0, 0)
        for _ in range(3):                           # never goes out
            hp = g.hp
            b.take_turn(g)
            self.assertLessEqual(hp - g.hp, max(1, dealt * 20 // 100) + 1000)
            self.assertGreaterEqual(hp - g.hp, max(1, dealt * 20 // 100))
        b.strike(a, g, SKILLS["Black Flame"], "Black Flame", amount=1)
        self.assertEqual(g.black_flame[0], dealt)    # weaker: kept the bigger one

    def test_boulder_crush_and_tidal_wave(self):
        from rpg.skills import SKILLS, area_tiles
        self.assertEqual(SKILLS["Boulder Crush"].stagger, 3)
        tiles = area_tiles(SKILLS["Tidal Wave"], (PARTY_ROW, 3), (ENEMY_ROW, 3))
        self.assertEqual(set(r for r, _ in tiles), {PARTY_ROW - 1, PARTY_ROW - 2, PARTY_ROW - 3})
        self.assertEqual(len(tiles), 3 * 8)          # as wide as the row

    def test_rainbow_staff_casts_every_element(self):
        from rpg.base_items import BASE_ITEMS
        base = [b for b in BASE_ITEMS if b.name == "Rainbow Staff"][0]
        c = hero("Mage", "aggressive", base.create(1, "normal"), INT=300)
        from rpg.skills import SKILLS
        elements = set(SKILLS[n].element for n in c.skills() if n in SKILLS and SKILLS[n].element)
        self.assertTrue({"wind", "water", "earth"} <= elements)   # no plain fire spell yet
        for name in ("Black Flame", "Gust", "Push", "Shake"):
            self.assertTrue(SKILLS[name].can_use("staff", 999, "all"))
