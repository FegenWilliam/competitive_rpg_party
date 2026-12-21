import unittest

from rpg.attributes import ExtraAttackMeter
from rpg.battlefield import ENEMY_ROW, FRONT_ROW, PARTY_ROW
from rpg.character import Character
from rpg.dungeon import Dungeon, DungeonRun, EntryBlocked
from rpg.equipment import Equipment, Subweapon, Weapon
from rpg.weapon_mechanics import FollowUpTracker, MarkTracker, follow_up_triggers, is_near


class SubweaponTest(unittest.TestCase):
    def test_types(self):
        for t in ("dagger", "quiver", "orb"):
            Subweapon(t.title(), t)
        Subweapon("Mark", "mark", mark_type="nimble")
        with self.assertRaises(ValueError):
            Subweapon("Shield", "shield")

    def test_goes_in_subweapon_slot_only(self):
        c = Character("A")
        c.equip(Subweapon("Dirk", "dagger"))
        self.assertEqual(c.subweapon_type(), "dagger")
        with self.assertRaises(ValueError):
            c.equip(Subweapon("Dirk", "dagger"), slot="weapon")

    def test_tome_subweapon(self):
        tome = Subweapon("Pocket Grimoire", "dagger", {"INT": 40}, tome=True,
                         unique_skills=["Hex"])
        c = Character("A")
        c.equip(Weapon("Sword", "sword"))
        c.equip(tome)
        self.assertEqual(c.equipment["subweapon"].name, "Pocket Grimoire")
        self.assertEqual(c.weapon_type(), "sword")
        self.assertEqual(c.subweapon_type(), "dagger")   # mimics a dagger
        self.assertEqual(tome.mimics, "dagger")
        self.assertEqual(c.skills(), ["Spin Slash", "Hex"])   # sword arts + the tome's
        self.assertEqual(tome.rarity, "unique")
        from rpg.equipment import can_be_starting_gear
        self.assertFalse(can_be_starting_gear(tome))
        with self.assertRaises(ValueError):
            Subweapon("Dirk", "dagger", unique_skills=["Hex"])   # not a tome

    def test_tome_subweapon_gets_mimicked_things(self):
        quiver_tome = Subweapon("Gale Folio", "quiver", {"DEX": 50, "INT": 10}, tome=True,
                                barrage_bonus={"cap": 3}, element="wind")
        c = Character("Archer")
        c.equip(Weapon("Bow", "bow"))
        c.equip(quiver_tome)
        self.assertEqual(c.barrage(), (1, 5, 0))
        self.assertEqual(c.quiver_element(), "wind")
        sword_user = Character("B")
        sword_user.equip(Weapon("Sword", "sword"))
        with self.assertRaises(ValueError):
            sword_user.equip(quiver_tome)     # still needs a bow
        with self.assertRaises(ValueError):
            Subweapon("Rage Codex", "mark", tome=True, mark_type="aggression")   # no mark tomes
        orb_tome = Subweapon("Mind Codex", "orb", {"INT": 80}, tome=True,
                             stat_bonuses={"mp": 500},
                             mods=[{"stat": "hp", "value": 100}])
        self.assertEqual(orb_tome.total_stat_bonuses(), {"mp": 500, "hp": 100})
        with self.assertRaises(ValueError):
            Subweapon("Mind Codex", "orb", tome=True, stat_bonuses={"hp": 100})

    def test_orb_mods_can_be_anything(self):
        orb = Subweapon("Orb", "orb", {"INT": 50}, stat_bonuses={"mp": 300},
                        mods=[{"stat": "physical_damage", "value": 10},
                              {"stat": "STR", "value": 5}])
        self.assertEqual(orb.total_stat_bonuses(), {"mp": 300, "physical_damage": 10})
        self.assertEqual(orb.total_attribute_bonuses(), {"STR": 5})

    def test_dagger_requirement_uses_higher_of_str_dex(self):
        dirk = Subweapon("Dirk", "dagger", {"STR/DEX": 20})
        self.assertEqual(dirk.unmet_requirements({"STR": 20, "DEX": 5}), {})
        self.assertEqual(dirk.unmet_requirements({"STR": 5, "DEX": 20}), {})
        self.assertEqual(dirk.unmet_requirements({"STR": 15, "DEX": 18}), {"STR/DEX": (20, 18)})
        with self.assertRaises(ValueError):
            Subweapon("Dirk", "dagger", {"INT": 5})
        Subweapon("Dirk", "dagger", {"DEX": 5})   # some daggers ask for one (2026-12-20)

    def test_saved(self):
        c = Character("A")
        c.equip(Subweapon("Dirk", "dagger", {"STR/DEX": 10}))
        again = Character.from_dict(c.to_dict())
        self.assertEqual(again.subweapon_type(), "dagger")
        c.equip(Subweapon("Pocket Grimoire", "dagger", tome=True, unique_skills=["Hex"]))
        again = Character.from_dict(c.to_dict())
        sub = again.equipment["subweapon"]
        self.assertEqual((sub.kind, sub.tome, sub.mimics, sub.unique_skills),
                         ("subweapon", True, "dagger", ["Hex"]))


class QuiverTest(unittest.TestCase):
    def archer(self):
        c = Character("A")
        c.equip(Weapon("Longbow", "bow"))
        return c

    def test_needs_a_bow_to_equip(self):
        c = Character("A")
        with self.assertRaises(ValueError):
            c.equip(Subweapon("Quiver", "quiver"))
        c.equip(Weapon("Sword", "sword"))
        with self.assertRaises(ValueError):
            c.equip(Subweapon("Quiver", "quiver"))
        self.archer().equip(Subweapon("Quiver", "quiver"))

    def test_swapping_bow_out_blocks_the_door(self):
        c = self.archer()
        c.equip(Subweapon("Quiver", "quiver"))
        c.equip(Weapon("Sword", "sword"))
        with self.assertRaises(EntryBlocked):
            DungeonRun([c], Dungeon("Test", 1, []))

    def test_barrage_bonuses_add_to_bow(self):
        c = self.archer()
        self.assertEqual(c.barrage(), (1, 2, 0))
        c.equip(Subweapon("Hunter's Quiver", "quiver", barrage_bonus={"cap": 2, "save": 1}))
        self.assertEqual(c.barrage(), (1, 4, 1))

    def test_arrow_effects(self):
        c = self.archer()
        self.assertEqual(c.arrow_effects(), [])
        c.equip(Subweapon("Ember Quiver", "quiver", arrow_effects=["fire damage"]))
        self.assertEqual(c.arrow_effects(), ["fire damage"])

    def test_only_quivers_have_arrows(self):
        with self.assertRaises(ValueError):
            Subweapon("Dirk", "dagger", arrow_effects=["fire damage"])
        with self.assertRaises(ValueError):
            Subweapon("Q", "quiver", barrage_bonus={"speed": 1})

    def test_saved(self):
        c = self.archer()
        c.equip(Subweapon("Q", "quiver", arrow_effects=["fire damage"], barrage_bonus={"gain": 1}))
        again = Character.from_dict(c.to_dict())
        self.assertEqual(again.barrage(), (2, 2, 0))
        self.assertEqual(again.arrow_effects(), ["fire damage"])


class MarkTest(unittest.TestCase):
    def aggression(self):
        return Subweapon("Mark of Aggression", "mark", mark_type="aggression",
                         mark_bonus={"physical_damage": 5, "physical_defense": 3}, mark_cap=4)

    def test_mark_needs_type(self):
        with self.assertRaises(ValueError):
            Subweapon("Mark", "mark")
        with self.assertRaises(ValueError):
            Subweapon("Dirk", "dagger", mark_type="turtle")

    def test_base_cap_5(self):
        self.assertEqual(Subweapon("M", "mark", mark_type="turtle").mark_cap, 5)
        self.assertEqual(Subweapon("M", "mark", mark_type="aggression").mark_cap, 5)

    def test_no_requirements(self):
        with self.assertRaises(ValueError):
            Subweapon("M", "mark", {"STR": 10}, mark_type="turtle")

    def test_near(self):
        self.assertTrue(is_near((1, 4), (0, 4)))
        self.assertTrue(is_near((1, 4), (0, 5)))
        self.assertFalse(is_near((2, 4), (0, 4)))

    def test_aggression_builds_and_caps(self):
        t = MarkTracker("aggression", cap=3)
        self.assertEqual([t.end_turn(near_enemy=True) for _ in range(5)], [1, 2, 3, 3, 3])

    def test_aggression_kill_keeps(self):
        t = MarkTracker("aggression", cap=5, stacks=3)
        self.assertEqual(t.end_turn(killed=True), 3)

    def test_aggression_flee_resets(self):
        t = MarkTracker("aggression", cap=5, stacks=3)
        self.assertEqual(t.end_turn(), 0)

    def test_turtle(self):
        t = MarkTracker("turtle", cap=10)
        self.assertEqual([t.end_turn() for _ in range(3)], [1, 2, 3])
        self.assertEqual(t.end_turn(moved_by_choice=True), 0)   # knockback: just don't pass it

    def test_stack_bonus_grows(self):
        turtle = Subweapon("Mark of the Turtle", "mark", mark_type="turtle",
                           mark_bonus={"physical_defense": 5, "magical_defense": 5})
        c = Character("A")
        c.equip(turtle)
        base = c.stats()
        gains = [c.stats(mark_stacks=n)["physical_defense"] - base["physical_defense"]
                 for n in range(7)]
        self.assertEqual(gains, [0, 5, 15, 30, 50, 75, 75])   # capped at 5 stacks

    def test_higher_cap_keeps_growing(self):
        turtle = Subweapon("Ancient Shell", "mark", mark_type="turtle",
                           mark_bonus={"physical_defense": 5}, mark_cap=6)
        c = Character("A")
        c.equip(turtle)
        self.assertEqual(c.stats(mark_stacks=6)["physical_defense"] - c.stats()["physical_defense"], 105)

    def test_aggression_stats(self):
        c = Character("A")
        c.equip(self.aggression())
        base = c.stats()
        boosted = c.stats(mark_stacks=2)
        self.assertEqual(boosted["physical_damage"] - base["physical_damage"], 15)
        self.assertEqual(boosted["physical_defense"] - base["physical_defense"], 9)

    def test_nimble_is_flat(self):
        c = Character("A")
        c.equip(Subweapon("Mark of the Nimble", "mark", mark_type="nimble",
                          mark_bonus={"movement": 2, "physical_defense": -10,
                                      "magical_defense": -10}))
        stats = c.stats()
        self.assertEqual(stats["movement"], 6)
        self.assertEqual(stats["physical_defense"], 0)   # never below 0
        self.assertEqual(stats["magical_defense"], 0)

    def test_saved(self):
        c = Character("A")
        c.equip(self.aggression())
        sub = Character.from_dict(c.to_dict()).equipment["subweapon"]
        self.assertEqual((sub.mark_type, sub.mark_cap), ("aggression", 4))
        self.assertEqual(sub.mark_bonus["physical_damage"], 5)


class OrbTest(unittest.TestCase):
    def orb(self):
        return Subweapon("Sapphire Orb", "orb", {"INT": 60},
                         stat_bonuses={"mp": 300, "magical_defense": 15})

    def test_gives_mp_and_magical_defense(self):
        c = Character("A")
        base = c.stats()
        c.equip(self.orb())
        self.assertEqual(c.stats()["mp"] - base["mp"], 300)
        self.assertEqual(c.stats()["magical_defense"] - base["magical_defense"], 15)

    def test_nothing_else(self):
        with self.assertRaises(ValueError):
            Subweapon("Orb", "orb", stat_bonuses={"physical_damage": 5})

    def test_int_requirement_only(self):
        self.assertEqual(self.orb().unmet_requirements({"INT": 40}), {"INT": (60, 40)})
        with self.assertRaises(ValueError):
            Subweapon("Orb", "orb", {"STR": 10})

    def test_saved(self):
        c = Character("A")
        c.equip(self.orb())
        again = Character.from_dict(c.to_dict())
        self.assertEqual(again.stats()["mp"], c.stats()["mp"])


class GearStatTest(unittest.TestCase):
    def test_any_gear_can_give_stats(self):
        c = Character("A")
        c.equip(Equipment("Boots of Speed", "boots", stat_bonuses={"movement": 1}))
        self.assertEqual(c.stats()["movement"], 5)

    def test_evasion_hard_cap_still_holds(self):
        c = Character("A")
        c.equip(Equipment("Cloak", "body_armor", stat_bonuses={"evasion": 200, "evasion_cap": 200}))
        self.assertEqual(c.stats()["evasion"], 95)

    def test_unknown_stat(self):
        with self.assertRaises(ValueError):
            Equipment("Hat", "helmet", stat_bonuses={"charisma": 5})


class FollowUpTest(unittest.TestCase):
    me = (FRONT_ROW, 4)
    ahead = (ENEMY_ROW, 4)

    def test_melee_weapons(self):
        self.assertTrue(follow_up_triggers("dagger", "sword", self.me, self.ahead))
        self.assertTrue(follow_up_triggers("dagger", "axe", self.me, self.ahead))

    def test_unarmed_counts(self):
        self.assertTrue(follow_up_triggers("dagger", None, self.me, self.ahead))

    def test_once_per_turn(self):
        t = FollowUpTracker()
        self.assertTrue(t.try_follow_up("dagger", "sword", self.me, self.ahead))
        self.assertFalse(t.try_follow_up("dagger", "sword", self.me, self.ahead))
        t.new_turn()
        self.assertTrue(t.try_follow_up("dagger", "sword", self.me, self.ahead))

    def test_more_per_turn_if_something_says_so(self):
        t = FollowUpTracker(per_turn=2)
        hits = [t.try_follow_up("dagger", "sword", self.me, self.ahead) for _ in range(3)]
        self.assertEqual(hits, [True, True, False])

    def test_any_weapon_but_staff_or_tome(self):
        self.assertTrue(follow_up_triggers("dagger", "spear", self.me, self.ahead))
        self.assertTrue(follow_up_triggers("dagger", "bow", self.me, self.ahead))
        self.assertFalse(follow_up_triggers("dagger", "staff", self.me, self.ahead))
        self.assertFalse(follow_up_triggers("dagger", "tome", self.me, self.ahead))

    def test_any_side(self):
        for target in [(FRONT_ROW, 3), (FRONT_ROW, 5), (PARTY_ROW, 4), (ENEMY_ROW, 4)]:
            self.assertTrue(follow_up_triggers("dagger", "sword", self.me, target))

    def test_must_be_beside(self):
        self.assertFalse(follow_up_triggers("dagger", "sword", self.me, (ENEMY_ROW, 5)))  # diagonal
        self.assertFalse(follow_up_triggers("dagger", "bow", (PARTY_ROW, 4), self.ahead))

    def test_needs_a_dagger(self):
        self.assertFalse(follow_up_triggers("orb", "sword", self.me, self.ahead))
        self.assertFalse(follow_up_triggers(None, "sword", self.me, self.ahead))

    def test_bow_beside_the_enemy(self):
        self.assertTrue(follow_up_triggers("dagger", "bow", self.me, (FRONT_ROW, 5)))
        self.assertFalse(follow_up_triggers("dagger", "bow", (PARTY_ROW, 4), self.ahead))

    def test_fills_bar_at_half_rate(self):
        bar = ExtraAttackMeter()
        bar.attack(4)
        bar.follow_up(4)
        self.assertEqual(bar.fill, 6)


if __name__ == "__main__":
    unittest.main()
