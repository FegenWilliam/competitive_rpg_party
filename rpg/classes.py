"""Classes.

Every character picks a beginner class at the start. A class has several
perks (upsides), so the choice matters.

Beginner classes so far - the Weapon Trainees, for a character who wants
to focus on one weapon:
  Class: Axe Trainee
  Perks:
    Axe Learner: 2x Axe Weapon Mastery EXP
    Studious: +25% Character EXP
(the same for Sword, Spear, Bow; Mage Trainee doubles every element's
Magic; Cleric Trainee doubles Holy Magic).

Also beginner: All-Rounder (+10% PATK, MATK, PDEF, MDEF) and Novice
Duelist (Dual-Wield: a second melee main weapon in the subweapon slot).

Ranks: every class goes from rank 1 to 5. A rank up costs gold
(rank_up_gold) and needs enough of the class's main
attribute (RANK_UP_ATTRIBUTE). Ranks 3 and 5 each unlock a new perk. An
intermediate class needs its prerequisite class at rank 5.

Weapon Mastery EXP is the exp bar of an arts type (see Character
arts_levels); earned by winning battles (Character.gain_mastery_exp).
"""

from .skills import HOLY_MAGIC

BEGINNER = "beginner"
INTERMEDIATE = "intermediate"
ADVANCED = "advanced"            # Level 70, none made yet: the game isn't there
MIN_RANK, MAX_RANK = 1, 5
ELEMENT_MAGIC = "element magic"  # every element's Magic (not Holy Magic)

# Dual-Wield: which main weapons can go in the subweapon slot.
DUAL_WIELD_TYPES = ("sword", "axe", "spear")
OFF_HAND_ATK_PERCENT = 50        # the second weapon adds half its ATK as a bonus
PERK_RANKS = (1, 3, 5)           # ranks that unlock perks
INTERMEDIATE_LEVEL = 35          # Character Level needed for an intermediate class
ADVANCED_LEVEL = 70

# Gold to reach ranks 2, 3, 4, 5 (designer, 2026-12-26), times the tier's.
RANK_UP_GOLD = {2: 2500, 3: 5000, 4: 7500, 5: 10000}
TIER_GOLD_TIMES = {BEGINNER: 1, INTERMEDIATE: 2, ADVANCED: 4}


# The main attribute each rank needs, gear included like equipment
# requirements (designer, 2026-12-26).
RANK_UP_ATTRIBUTE = {BEGINNER: {2: 100, 3: 130, 4: 150, 5: 170},
                     INTERMEDIATE: {2: 220, 3: 250, 4: 270, 5: 300}}
# Swapping a choice perk's pick (Defender rank 5; designer, 2026-12-26).
CHOICE_SWAP_COST = {"gold": 5000, "reforging_crystals": 1}
TAKE_CLASS_ATTRIBUTE = {INTERMEDIATE: 200}      # to change to a class of this tier
HIGHEST = "highest"              # any attribute, whichever is highest
MAIN_ATTRIBUTE = {
    "Sword Trainee": "STR", "Axe Trainee": "STR", "Spear Trainee": "STR", "Novice Duelist": "STR",
    "Sword Adept": "STR", "Axe Adept": "STR", "Spear Adept": "STR", "Duelist": "STR",
    "Bow Trainee": "DEX", "Thief": "DEX", "Bow Adept": "DEX", "Assassin": "DEX",
    "Mage Trainee": "INT", "Cleric Trainee": "INT", "Mage Adept": "INT", "Cleric Adept": "INT",
    "Blocker": "VIT", "Defender": "VIT", "All-Rounder": HIGHEST, "Generalist": HIGHEST}


def rank_up_gold(tier, rank):
    """Gold to go up to `rank` in a class of this tier."""
    return RANK_UP_GOLD[rank] * TIER_GOLD_TIMES[tier]


class Perk(object):
    def __init__(self, name, description, mastery_exp=None, character_exp=0,
                 stat_percent=None, stat_flat=None, flags=(), rank=1, weapon=None,
                 heavy_hitter_dex=0, cleave_bonus=0, cleave_below=None,
                 focused_slash_cap=0, relentless=None, skills=(), skill_mp_percent=None,
                 choices=None, replaces=(), gold_bonus=0, backstab_crit=0,
                 stealth_attacks=0, element=None, barrage_bonus=None, heal_bonus_percent=0,
                 heal_more_percent=0, innate_damage_percent=0, proper_position=0,
                 loot_bonus=0):
        """mastery_exp: {arts type (or ELEMENT_MAGIC): multiplier}.
        character_exp: % bonus to Character EXP.
        stat_percent: {stat: % change} (e.g. physical_damage +10).
        stat_flat: {stat: change} (e.g. movement -1).
        flags: special rules ("dual_wield", "second_weapon_follow_up").
        rank: the class rank that unlocks it (1, 3 or 5).
        weapon: only works while a weapon of this type is equipped.
        heavy_hitter_dex: % of DEX that Heavy Hitter counts on top of STR.
        cleave_bonus: + Cleave (only if the weapon's Cleave is below
        cleave_below, when given).
        focused_slash_cap: Focused Slash - each excess Cleave adds 50% of
        the attack's damage to the main target, up to this many."""
        self.heavy_hitter_dex = heavy_hitter_dex
        self.cleave_bonus = cleave_bonus
        self.cleave_below = cleave_below
        self.focused_slash_cap = focused_slash_cap
        # Relentless Stabbing: (% of PATK, times per turn)
        self.relentless = relentless
        if rank not in PERK_RANKS:
            raise ValueError("Perks unlock at rank 1, 3 or 5.")
        self.rank = rank
        self.weapon = weapon
        self.name = name
        self.description = description
        self.mastery_exp = dict(mastery_exp or {})
        self.character_exp = character_exp
        self.stat_percent = dict(stat_percent or {})
        self.stat_flat = dict(stat_flat or {})
        self.flags = set(flags)
        self.skills = tuple(skills)          # skills this perk unlocks
        # {skill name: % of its MP cost} (Parry Enthusiast: 50)
        self.skill_mp_percent = dict(skill_mp_percent or {})
        # A perk the player picks one option of: {option: description}
        # (Defender rank 5). Its effect is applied in Character.stats().
        self.choices = dict(choices or {})
        # Prerequisite-class perks this one replaces (an upgrade, or perks
        # the later class gets rid of): they aren't inherited.
        self.replaces = tuple(replaces)
        self.gold_bonus = gold_bonus          # % more gold (Gold Finder)
        self.backstab_crit = backstab_crit    # +CRIT on a Backstab (Hidden Blade)
        self.stealth_attacks = stealth_attacks  # attacks before Stealth is lost
        self.element = element                # only with a staff of this element
        self.barrage_bonus = dict(barrage_bonus or {})   # {"cap": +1, "save": +1}
        self.heal_bonus_percent = heal_bonus_percent     # + % of MATK healed
        self.heal_more_percent = heal_more_percent       # healing x (100 + %)
        self.innate_damage_percent = innate_damage_percent  # innate spells' % up
        self.proper_position = proper_position  # +% PATK/MATK with no enemy beside
        self.loot_bonus = loot_bonus          # % more loot (Lucky)


class CharacterClass(object):
    def __init__(self, name, tier, perks, prerequisite=None):
        """prerequisite: the class needed at rank 5 (intermediate classes)."""
        self.name = name
        self.tier = tier
        self.perks = list(perks)
        self.prerequisite = prerequisite

    def active_perks(self, rank=MAX_RANK, weapon_type=None, element=None):
        """Perks working at this rank with this weapon equipped (and, for
        element perks, this staff element)."""
        return [p for p in self.perks if p.rank <= rank
                and (p.weapon is None or p.weapon == weapon_type)
                and (p.element is None or p.element == element or element == "all")]

    def mastery_exp_multiplier(self, arts_type, rank=MAX_RANK):
        """Multiplier on Weapon Mastery EXP for an arts type."""
        # The best multiplier counts: they don't stack (Axe Learner 2x +
        # Axe User 2x is still 2x, not 4x).
        mult = 1
        is_element_magic = arts_type.endswith(" magic") and arts_type != HOLY_MAGIC
        for perk in [p for p in self.perks if p.rank <= rank]:
            for kind, m in perk.mastery_exp.items():
                if (kind == arts_type or kind == ALL_MASTERY
                        or (kind == ELEMENT_MAGIC and is_element_magic)):
                    mult = max(mult, m)
        return mult

    def character_exp_bonus(self, rank=MAX_RANK):
        """% bonus to Character EXP."""
        return sum(p.character_exp for p in self.perks if p.rank <= rank)

    def stat_percent(self, rank=MAX_RANK, weapon_type=None):
        total = {}
        for p in self.active_perks(rank, weapon_type):
            for stat, v in p.stat_percent.items():
                total[stat] = total.get(stat, 0) + v
        return total

    def stat_percent_by_class(self, rank=MAX_RANK, weapon_type=None, element=None):
        """stat_percent, one dict per class (own first, then each
        prerequisite). Character.stats adds every one into one % pool."""
        groups = {}
        order = []
        for p in self.active_perks(rank, weapon_type, element):
            src = getattr(p, "inherited_from", None) or self.name
            if src not in groups:
                groups[src] = {}
                order.append(src)
            for stat, v in p.stat_percent.items():
                groups[src][stat] = groups[src].get(stat, 0) + v
        return [groups[s] for s in order]

    def stat_flat(self, rank=MAX_RANK, weapon_type=None, element=None):
        total = {}
        for p in self.active_perks(rank, weapon_type, element):
            for stat, v in p.stat_flat.items():
                total[stat] = total.get(stat, 0) + v
        return total

    def heavy_hitter_dex(self, rank=MAX_RANK, weapon_type=None):
        return sum(p.heavy_hitter_dex for p in self.active_perks(rank, weapon_type))

    def cleave_bonus(self, base_cleave, rank=MAX_RANK, weapon_type=None):
        return sum(p.cleave_bonus for p in self.active_perks(rank, weapon_type)
                   if p.cleave_below is None or base_cleave < p.cleave_below)

    def focused_slash_cap(self, rank=MAX_RANK, weapon_type=None):
        return max([p.focused_slash_cap for p in self.active_perks(rank, weapon_type)] or [0])

    def relentless(self, rank=MAX_RANK, weapon_type=None):
        """(% of PATK, times per turn) of the best Relentless Stabbing, or None."""
        found = [p.relentless for p in self.active_perks(rank, weapon_type) if p.relentless]
        return max(found) if found else None

    def skills(self, rank=MAX_RANK, weapon_type=None):
        """Names of the skills the class's perks unlock."""
        names = []
        for p in self.active_perks(rank, weapon_type):
            names.extend(n for n in p.skills if n not in names)
        return names

    def skill_mp_percent(self, skill_name, rank=MAX_RANK, weapon_type=None):
        pct = 100
        for p in self.active_perks(rank, weapon_type):
            if skill_name in p.skill_mp_percent:
                pct = pct * p.skill_mp_percent[skill_name] // 100
        return pct

    def gold_bonus(self, rank=MAX_RANK):
        return sum(p.gold_bonus for p in self.active_perks(rank))

    def backstab_crit(self, rank=MAX_RANK):
        return sum(p.backstab_crit for p in self.active_perks(rank))

    def stealth_attacks(self, rank=MAX_RANK):
        return max([p.stealth_attacks for p in self.active_perks(rank)] or [0]) or 1

    def has(self, flag, rank=MAX_RANK):
        return any(flag in p.flags for p in self.perks if p.rank <= rank)

    def describe(self):
        lines = ["Class: {}".format(self.name), "Perks:"]
        for p in self.perks:
            at = "" if p.rank == 1 else " (Rank {})".format(p.rank)
            lines.append("  {}{}: {}".format(p.name, at, p.description))
        return "\n".join(lines)


def _studious():
    return Perk("Studious", "+25% Character EXP", character_exp=25)


def _trainee(name, arts, label, weapon, attack_stat="physical_damage"):
    """A Weapon Trainee. Rank 3: X Experience; rank 5: X Graduate (both
    only while X is equipped)."""
    item = weapon.capitalize()
    a_weapon = ("an " if weapon[0] in "aeiou" else "a ") + weapon
    short = "MATK" if attack_stat == "magical_damage" else "PATK"
    return CharacterClass(
        "{} Trainee".format(name), BEGINNER,
        [Perk("{} Learner".format(label), "2x {} Weapon Mastery EXP".format(label),
              mastery_exp={arts: 2}),
         _studious(),
         Perk("{} Experience".format(item), "+15% {} while {} is equipped".format(
             short, a_weapon), stat_percent={attack_stat: 15}, rank=3, weapon=weapon),
         Perk("{} Graduate".format(item), "+1 Initiative and +1 Extra Attack while {} "
              "is equipped".format(a_weapon),
              stat_flat={"initiative": 1, "extra_attack": 1}, rank=5, weapon=weapon)])


CLASSES = dict((c.name, c) for c in [
    _trainee("Sword", "sword", "Sword", "sword"),
    _trainee("Axe", "axe", "Axe", "axe"),
    _trainee("Spear", "spear", "Spear", "spear"),
    _trainee("Bow", "bow", "Bow", "bow"),
    _trainee("Mage", ELEMENT_MAGIC, "Magic", "staff", "magical_damage"),
    _trainee("Cleric", HOLY_MAGIC, "Holy Magic", "staff", "magical_damage"),
    CharacterClass("All-Rounder", BEGINNER, [
        Perk("Jack of All Trades", "+10% PATK and MATK, +10% PDEF and MDEF",
             stat_percent={"physical_damage": 10, "magical_damage": 10,
                           "physical_defense": 10, "magical_defense": 10}),
        Perk("Nimble", "+10% EVA", stat_flat={"evasion": 10}, rank=3),
        Perk("Great Initiator", "+2 Initiative", stat_flat={"initiative": 2}, rank=5),
    ]),
    CharacterClass("Novice Duelist", BEGINNER, [
        Perk("Dual-Wield", "A melee main weapon can go in the subweapon slot, at half "
             "ATK. Both weapons must be the same type. Unlocks Double Strike.",
             flags=("dual_wield",), skills=("Double Strike",)),
        Perk("Second-Weapon", "The second weapon Follows Up like a dagger.",
             flags=("second_weapon_follow_up",)),
        Perk("Novice", "-20% PATK, -30 MAX EVA (50% -> 20%), -1 Movement",
             stat_percent={"physical_damage": -20},
             stat_flat={"evasion_cap": -30, "movement": -1}),
        # It slowly loses Novice: rank 3 and 5 undo its penalties.
        Perk("Adept", "+1 Movement, +30 MAX EVA", stat_flat={"movement": 1, "evasion_cap": 30},
             rank=3),
        Perk("Not a Novice", "+20% PATK", stat_percent={"physical_damage": 20}, rank=5),
    ]),
])


CLASSES["Axe Adept"] = CharacterClass("Axe Adept", INTERMEDIATE, [
    Perk("Axe User", "2x Axe Weapon Mastery EXP, +40% CRIT DMG",
         mastery_exp={"axe": 2}, stat_flat={"crit_damage": 40}, replaces=("Axe Learner",)),
    Perk("Complex Hits", "Heavy Hitter also counts 25% of DEX", heavy_hitter_dex=25),
    Perk("Complex Hits II", "Complex Hits has double effect (50% of DEX)",
         heavy_hitter_dex=25, rank=3),
    Perk("See Weakpoint", "+10% CRIT", stat_flat={"crit_rate": 10}, rank=5),
], prerequisite="Axe Trainee")


FOCUSED_SLASH_PERCENT = 50     # per excess Cleave

CLASSES["Sword Adept"] = CharacterClass("Sword Adept", INTERMEDIATE, [
    Perk("Sword User", "2x Sword Weapon Mastery EXP. +1 Cleave if it is below 2",
         mastery_exp={"sword": 2}, cleave_bonus=1, cleave_below=2, weapon="sword",
         replaces=("Sword Learner",)),
    Perk("Focused Slash", "Excess Cleave deals 50% of the attack's damage as extra "
         "damage to the main target. Max 100% (2 Cleave)", focused_slash_cap=2,
         weapon="sword"),
    Perk("Bigger Swings", "+1 Cleave", cleave_bonus=1, rank=3, weapon="sword"),
    Perk("Pinpoint Slash", "Focused Slash is now capped at 200% (4 Cleave)",
         focused_slash_cap=4, rank=5, weapon="sword"),
], prerequisite="Sword Trainee")


CLASSES["Spear Adept"] = CharacterClass("Spear Adept", INTERMEDIATE, [
    Perk("Spear User", "2x Spear Weapon Mastery EXP. +2 Extra Attack",
         mastery_exp={"spear": 2}, stat_flat={"extra_attack": 2}, weapon="spear",
         replaces=("Spear Learner",)),
    Perk("Relentless Stabbing", "When an attack fills the Extra Attack Meter, first do a "
         "Basic Attack follow up on the target (not the Extra Attack): a Special Attack "
         "for 50% PATK, up to 2 times per turn", relentless=(50, 2), weapon="spear"),
    Perk("Quick Stabs", "+3 Extra Attack", stat_flat={"extra_attack": 3}, rank=3,
         weapon="spear"),
    Perk("Endless Stabbings", "Relentless Stabbing deals 75% and triggers up to 5 times "
         "per turn", relentless=(75, 5), rank=5, weapon="spear"),
], prerequisite="Spear Trainee")


CLASSES["Duelist"] = CharacterClass("Duelist", INTERMEDIATE, [
    # Novice is gone, and with it Adept and Not a Novice (they only undid it).
    Perk("Dual-Wield", "Same as Novice Duelist. Also unlocks Cross "
         "Combo.", flags=("dual_wield",),
         skills=("Double Strike", "Cross Combo"),
         replaces=("Dual-Wield", "Novice", "Adept", "Not a Novice")),
    Perk("Second-Weapon", "The second weapon Follows Up like a dagger.",
         flags=("second_weapon_follow_up",)),
    Perk("Duelling", "+15% PATK", stat_percent={"physical_damage": 15}),
    Perk("Parry", "Unlocks the skill Parry", skills=("Parry",), rank=3),
    Perk("Parry Enthusiast", "Halves the MP cost of Parry",
         skill_mp_percent={"Parry": 50}, rank=5),
], prerequisite="Novice Duelist")


BLOCK_CHANCE = 25               # base Block Chance (%), no hard cap
BLOCK_REDUCTION = 90            # damage a Block takes off (%) - everyone's base
BLOCK_REDUCTION_CAP = 95        # hard cap on Block Damage Reduction

CLASSES["Blocker"] = CharacterClass("Blocker", BEGINNER, [
    Perk("Defensive", "-70% PATK and MATK, +50% PDEF and MDEF",
         stat_percent={"physical_damage": -70, "magical_damage": -70,
                       "physical_defense": 50, "magical_defense": 50}),
    Perk("Taunter", "Gains the Taunt skill", skills=("Taunt",)),
    Perk("Block", "+25% Block Chance (everyone can Block; a Block reduces the "
         "damage by 90%)", rank=3, stat_flat={"block_chance": BLOCK_CHANCE}),
    Perk("Adept Blocker", "+15% Block Chance", stat_flat={"block_chance": 15}, rank=5),
])

BACKSTAB_PERCENT = 300          # Backstab: % of PATK as Bonus Damage
DEEP_WOUNDS_PERCENT = 10        # % of a Backstab Assassinate's damage as true damage

CLASSES["Thief"] = CharacterClass("Thief", BEGINNER, [
    Perk("Dagger Specialist", "A Dagger can go in the main weapon slot. Can Dual Wield "
         "Daggers. Follow Up is disabled.", flags=("dagger_main", "no_follow_up")),
    Perk("Backstab", "Any attack done from behind an enemy deals 300% PATK as Bonus "
         "Damage.", flags=("backstab",)),
    Perk("Gold Finder", "+25% Gold Bonus", gold_bonus=25, rank=3),
    Perk("Hidden Blade", "An attack that triggers Backstab has +50% CRIT",
         backstab_crit=50, rank=5),
])

CLASSES["Assassin"] = CharacterClass("Assassin", INTERMEDIATE, [
    Perk("Assassin", "Gain the skill Assassinate.", skills=("Assassinate",)),
    Perk("Stealth", "Gain the skill Stealth.", skills=("Stealth",)),
    Perk("Deep Wounds", "Assassinate that counts as a Backstab also deals 10% of its "
         "damage as Bonus True Damage", flags=("deep_wounds",), rank=3),
    Perk("Extra Stealthy", "Stealth is only lost after 2 attacks instead of 1",
         stealth_attacks=2, rank=5),
], prerequisite="Thief")

DOUBLE_BLOCK = "double block chance"
BETTER_BLOCK = "block damage reduction"
DOUBLE_BLOCK_REDUCTION = 60     # set, and hard capped, with Double Block Chance

CLASSES["Defender"] = CharacterClass("Defender", INTERMEDIATE, [
    Perk("Bulky Defense", "-50% PATK and MATK, +100% PDEF and MDEF",
         stat_percent={"physical_damage": -50, "magical_damage": -50,
                       "physical_defense": 100, "magical_defense": 100},
         replaces=("Defensive",)),
    Perk("Provoker", "Gains the Provoking Cry skill", skills=("Provoking Cry",)),
    Perk("Master Blocker", "+10% Block Chance", stat_flat={"block_chance": 10}, rank=3),
    Perk("Choose", "Double Block Chance with Block Damage Reduction set to 60%, or "
         "+5% Block Damage Reduction", rank=5,
         choices={DOUBLE_BLOCK: "Double Block Chance; Block Damage Reduction is 60% "
                                "(hard capped at 60%)",
                  BETTER_BLOCK: "+5% Block Damage Reduction"}),
], prerequisite="Blocker")


def same_perk(a, b):
    """The exact same perk (name and effect): it only counts once."""
    return a.name == b.name and a.description == b.description


def effective_class(name, class_ranks=None):
    """The class with its prerequisite classes' perks: a prerequisite's
    perks always apply to the later class (at the rank reached in it),
    unless the later class has the exact same perk."""
    import copy
    cls = get_class(name)
    ranks = class_ranks or {}
    perks = list(cls.perks)
    pre = cls.prerequisite
    seen = {name}
    while pre and pre not in seen:
        seen.add(pre)
        older = get_class(pre)
        reached = ranks.get(pre, 1)
        replaced = set(n for q in perks for n in q.replaces)
        for p in older.perks:
            if p.name in replaced:
                continue
            if p.rank <= reached and not any(same_perk(p, q) for q in perks):
                inherited = copy.copy(p)
                inherited.rank = 1          # already earned
                inherited.inherited_from = pre
                perks.append(inherited)
        pre = older.prerequisite
    return CharacterClass(cls.name, cls.tier, perks, cls.prerequisite)


# --- Bow, Mage and Cleric Adept --------------------------------------------
RAPID_FIRE_PERCENT = 5          # per barrage shot after the first
BURN_AFFINITY_PERCENT = 25      # Fire affinity: your pooled fire's Burn %
WIND_AFFINITY_PERCENT = 5       # Wind affinity: +% per target an AOE spell hits
EARTH_AFFINITY_PERCENT = 10     # Earth affinity: +% damage taken while Staggered

CLASSES["Bow Adept"] = CharacterClass("Bow Adept", INTERMEDIATE, [
    Perk("Bow User", "+1 Max Barrage", barrage_bonus={"cap": 1}, weapon="bow"),
    Perk("Proper Position", "+20% PATK and MATK while no enemy is Nearby (the tiles "
         "beside you, no diagonals)", proper_position=20, weapon="bow"),
    Perk("Deep Focus", "+1 Barrage Save", barrage_bonus={"save": 1}, rank=3, weapon="bow"),
    Perk("Rapid Fire", "Barrage shots deal +(5 x shot number)% more damage, every hit "
         "(2nd shot +5%, 3rd +10%, ...)", flags=("rapid_fire",), rank=5, weapon="bow"),
], prerequisite="Bow Trainee")

CLASSES["Mage Adept"] = CharacterClass("Mage Adept", INTERMEDIATE, [
    Perk("Magic User", "Innate Spells deal +30% more damage", innate_damage_percent=30,
         weapon="staff"),
    Perk("Magical Affinity", "+20% MATK and MDEF",
         stat_percent={"magical_damage": 20, "magical_defense": 20}, weapon="staff"),
    Perk("Elemental Bonus (Fire)", "+15% MATK with a Fire staff",
         stat_percent={"magical_damage": 15}, rank=3, weapon="staff", element="fire"),
    Perk("Elemental Bonus (Wind)", "+5% EVA with a Wind staff",
         stat_flat={"evasion": 5}, rank=3, weapon="staff", element="wind"),
    Perk("Elemental Bonus (Water)", "+15% MDEF with a Water staff",
         stat_percent={"magical_defense": 15}, rank=3, weapon="staff", element="water"),
    Perk("Elemental Bonus (Earth)", "+15% PDEF with an Earth staff",
         stat_percent={"physical_defense": 15}, rank=3, weapon="staff", element="earth"),
    Perk("Elemental Affinity (Fire)", "Burn from your pooled fire damage deals 25% "
         "instead of 20%", flags=("fire_affinity",), rank=5, weapon="staff",
         element="fire"),
    Perk("Elemental Affinity (Wind)", "Spells deal 5% more damage per target hit by "
         "the AOE", flags=("wind_affinity",), rank=5, weapon="staff", element="wind"),
    Perk("Elemental Affinity (Water)", "Knockback also applies Stagger 1",
         flags=("water_affinity",), rank=5, weapon="staff", element="water"),
    Perk("Elemental Affinity (Earth)", "Enemies Staggered by your spells take 10% more "
         "damage from all sources", flags=("earth_affinity",), rank=5, weapon="staff",
         element="earth"),
], prerequisite="Mage Trainee")

CLASSES["Cleric Adept"] = CharacterClass("Cleric Adept", INTERMEDIATE, [
    Perk("Holy Magic User", "Healing spells also heal 5% of MATK as Bonus Healing",
         heal_bonus_percent=5, weapon="staff"),
    Perk("Efficient Healing", "Healing spells cost 30% less MP (rounded down)",
         skill_mp_percent={HOLY_MAGIC: 70}, weapon="staff"),
    Perk("Cleansing Magic", "Gain the skill Purify", skills=("Purify",), rank=3),
    Perk("Powerful Heals", "Holy Magic heals +50% more", heal_more_percent=50, rank=5,
         weapon="staff"),
], prerequisite="Cleric Trainee")


# --- Generalist (from All-Rounder) -------------------------------------------
ALL_MASTERY = "all"             # mastery_exp key: every Weapon Mastery
MIN_TOP_MASTERY = 2             # level 1 masteries never count as "highest"
MULTI_WEAPON_BOOST = 20         # +% damage per highest-level mastery
TRUE_GENERALIST = {"initiative": 1, "evasion": 4, "evasion_cap": 1}
TRUE_GENERALIST_ATK = 5         # +% PATK (MATK with a staff) per highest mastery

CLASSES["Generalist"] = CharacterClass("Generalist", INTERMEDIATE, [
    Perk("Multi-Talented", "+50% all Weapon Mastery EXP, +50% Character EXP",
         mastery_exp={ALL_MASTERY: 1.5}, character_exp=50),
    Perk("Lucky", "+25% Loot Bonus", loot_bonus=25),
    Perk("Multi-Weapon Boost", "The weapon with the highest mastery level deals +20% "
         "damage for every weapon at the highest mastery level", rank=3,
         flags=("multi_weapon_boost",)),
    Perk("True Generalist", "For every weapon at the highest mastery level: +1 "
         "Initiative, +4% EVA, +1% MAX EVA, +5% PATK or MATK (by weapon type)", rank=5,
         flags=("true_generalist",)),
], prerequisite="All-Rounder")


def get_class(name):
    if name not in CLASSES:
        raise ValueError("Unknown class: {}".format(name))
    return CLASSES[name]


def beginner_classes():
    return sorted(n for n, c in CLASSES.items() if c.tier == BEGINNER)


class OffHand(object):
    """A Dual-Wield second weapon as used for its Follow Up: the full
    weapon, following up just like a dagger."""

    subweapon_type = "dagger"

    def __init__(self, weapon):
        self._weapon = weapon

    def __getattr__(self, name):
        return getattr(self._weapon, name)
