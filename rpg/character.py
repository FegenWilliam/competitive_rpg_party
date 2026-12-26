"""A character: level, exp, attributes, ability points, equipment slots."""

import copy
import functools
from .attributes import (EVASION_HARD_CAP, cap_attacks_per_turn,
                         derive_stats, heavy_hitter_damage)
from .constants import (ABILITY_POINTS_PER_LEVEL, ATTRIBUTES, EQUIPMENT_SLOTS,
                        LEVEL_CAP, STARTING_ABILITY_POINTS)
from .skills import (HOLY_MAGIC, SPELL_WEAPONS, healing_spells, is_innate, magic_type, spells,
                     weapon_arts, SKILLS)
from .equipment import mark_stack_bonus, BASIC_ATTACKS, DEFAULT_BASIC_ATTACK, SLOTS_FOR_KIND, item_from_dict


DUAL_WIELD_PENALTY = {"movement": 1, "initiative": 1}


# The exp curve (designer, 2026-12-25): each level costs 8% more. 76+ is an
# exp desert in playtest 1: from level 75 on a level costs 10x as much.
EXP_FIRST_LEVEL = 600
EXP_GROWTH = 1.08
EXP_DESERT_LEVEL, EXP_DESERT_TIMES = 75, 10


def exp_to_next(level):
    """Exp needed to go from `level` to `level + 1`."""
    need = int(round(EXP_FIRST_LEVEL * EXP_GROWTH ** (level - 1)))
    return need * EXP_DESERT_TIMES if level >= EXP_DESERT_LEVEL else need


# Weapon / Element / Holy Mastery (designer, 2026-12-25): each level costs 15%
# more. Mastery 20 is at about level 46 with a 2x class, 55 with no bonus.
MASTERY_FIRST_LEVEL = 5200
MASTERY_GROWTH = 1.15
MAX_MASTERY = 50              # "probably 50"; 20 is the last one with skills


def mastery_exp_to_next(level):
    """Mastery EXP needed to go from Mastery `level` to `level + 1`."""
    return int(round(MASTERY_FIRST_LEVEL * MASTERY_GROWTH ** (level - 1)))


EQUIPPED = object()   # Character.stats: use the equipped weapon


# Conduit settings: % of max MP spent at Cycle Start (normal / boss
# battles), and exact (skip when short) or up to (spend what's left).
CONDUIT_DEFAULTS = {"normal": 0, "boss": 0, "exact": False}
# Blood Sacrifice: +5% of the weapon's own PATK per 1% of max HP given up.
BLOOD_SACRIFICE_ATK_PER_PERCENT = 5
BLOOD_SACRIFICE_MAX = 99          # DRAFT: at least 1% of max HP stays

DUNGEON_FACTS = []      # names of the methods below marked @dungeon_fact


def dungeon_fact(method):
    """A fact from gear or class that can't change inside a dungeon: worked
    out once per run, then only read. DESIGN_NOTES.md ("Locked on dungeon
    enter") lists them all: a new mechanic that changes gear, class or
    attributes mid-run must call open_sheet()."""
    name = method.__name__
    DUNGEON_FACTS.append(name)

    @functools.wraps(method)
    def read(self, *args):
        if self._sheets is None:
            return method(self, *args)
        key = (name,) + args
        if key not in self._facts:
            self._facts[key] = method(self, *args)
        return self._facts[key]
    return read


class Character(object):
    def __init__(self, name, level=1, exp=0, attributes=None,
                 ability_points=STARTING_ABILITY_POINTS, equipment=None, strategy=None,
                 arts_levels=None, character_class=None):
        self.name = name
        # The class picked at the start (a classes.CLASSES name).
        if character_class is not None:
            from .classes import get_class
            get_class(character_class)
        self.character_class = character_class
        self.class_ranks = {}      # {class name: rank 1-5}; rank 1 if not listed
        self.class_choices = {}    # {class name: option picked} (Defender rank 5)
        self.level = level
        self.exp = exp
        self.attributes = attributes or dict((a, 0) for a in ATTRIBUTES)
        self.ability_points = ability_points
        self.equipment = equipment or dict((slot, None) for slot in EQUIPMENT_SLOTS)
        self.strategy = strategy   # combat.STRATEGIES key, picked during prep
        # Conduit (picked before going in, if the character has it): the % of
        # max MP spent at each Cycle Start, in normal and boss battles; exact:
        # skip when short of MP (else spend what's left, "up to").
        self.conduit_settings = dict(CONDUIT_DEFAULTS)
        # Blood Sacrifice (picked before going in): % of max HP given up for
        # the run; the weapon gets +5% of its own PATK per 1%.
        self.blood_sacrifice = 0
        # Drink a potion at or below this % of max HP / MP (0 = never). DRAFT.
        self.potion_at = {"hp_potions": 50, "mp_potions": 30}
        # Conduit-Booster (picked before going in): (min, max) MP spent per
        # attack; (0, 0) = off. The least is 2.
        self.conduit_booster = (0, 0)
        # Primordial Launcher (picked before going in, if the character has
        # it): keep the MP for one cast until the boss room.
        self.save_launcher_mp = True
        # Level per arts type ("axe", "wind magic"...). Every type starts at
        # level 1, so only raised ones are stored. Each has its own exp bar
        # (arts_exp, filled by battles won: gain_mastery_exp).
        self.arts_levels = dict(arts_levels or {})
        self.arts_exp = {}
        # Skill uses ({skill name: times used}); the Skill Level comes from
        # them (skills.Skill.level_for_uses).
        self.skill_uses = {}
        # Skills it has ever had ({name}): innate and class skills stay on the
        # list after the item is unequipped, but are only usable with it.
        self.seen_skills = set()
        self.in_dungeon = False    # set by DungeonRun: no Attribute Points spent
        # Divine skills: {skill name: floor it was used on} (once per floor);
        # Varusa's Divine Form: the floor it lasts. Reset when a run starts.
        self.divine_used = {}
        self._sheets = None            # stat sheets kept for a run (open_sheet)
        self._enhanced = None          # weapons' Enhancement Levels, on dungeon enter
        self._leveled = {}             # and its skills at their Skill Levels,
        self._ready = None             # the ones it can use, their MP costs
        self._costs = {}
        self._facts = {}               # Cleave, Barrage, gear effects... (dungeon_fact)
        self._class = self._perks = None    # and its class with the perks that work
        self.divine_form_floor = None
        # Optika's Divine Barrage: (skill, Basic Attacks left, floor) or None.
        self.divine_barrage = None
        # Husna's Primordial Flame, level 20: (skill, stats at the cast, floor).
        self.primordial_fire = None
        # Acva's Primordial Stormwinds: (skill, stats at the cast, floor).
        self.primordial_storm = None
        self.golem = None              # its Golem while that lives (Keo's Golem Summoning)
        self.irene_favour = 0          # kept for the whole run (Spear Dance)

    def skill_level(self, name):
        from .skills import SKILLS
        skill = SKILLS.get(name)
        return skill.level_for_uses(self.skill_uses.get(name, 0)) if skill else 1

    def leveled_skill(self, name):
        """The skill at this character's Skill Level for it. In a dungeon
        it's made once, and again when it levels up. Shared: copy it before
        changing it."""
        from .skills import get_skill
        if self._sheets is None:
            return self._apply_skill_level(name)
        found = self._leveled.get(name)
        if found is None:
            found = self._leveled[name] = self._apply_skill_level(name)
        return found

    def _apply_skill_level(self, name):
        from .skills import get_skill
        skill = get_skill(name).at_level(self.skill_level(name))
        weapon = self.equipment.get("weapon")
        if skill.weapon_type == "bow" and getattr(weapon, "acts_as", None) == "bow":
            skill = skill.for_bow(weapon.attack_tag)   # P or M
        if skill.strikes and self.dual_wielding():
            # In a dungeon: the levels it entered with (no enhancing inside).
            skill = skill.for_weapons(*(self._enhanced or self.weapon_enhancements()))
        if skill.weapon_effects:
            skill = skill.for_weapon_type(self.weapon_type())
        return skill

    def record_skill_use(self, name):
        self.skill_uses[name] = self.skill_uses.get(name, 0) + 1
        self.seen_skills.add(name)
        kept = self._leveled.get(name)
        if kept is not None and kept.skill_level != self.skill_level(name):
            del self._leveled[name]            # Skill Level up: apply it
            self._ready = None

    def mastery_level_up(self, arts_type):
        """A Weapon / Element Mastery level: may unlock skills, so the kept
        skill list and stats are worked out again (from the next battle on
        for stats)."""
        self.arts_levels[arts_type] = self.arts_level(arts_type) + 1
        if self._sheets is not None:
            self.open_sheet()

    def masteries_in_use(self):
        """The arts types the equipped main weapon trains: its weapon type,
        or with a staff its element and Holy Magic."""
        weapon_type = self.weapon_type()
        if weapon_type is None:
            return []
        if weapon_type not in SPELL_WEAPONS:
            return [weapon_type]
        from .skills import ALL_ELEMENTS
        from .elements import BASE_ELEMENTS
        element = getattr(self.equipment["weapon"], "element", None)
        elements = (BASE_ELEMENTS if element == ALL_ELEMENTS
                    else [element] if element else [])
        return [magic_type(e) for e in elements] + [HOLY_MAGIC]

    def gain_mastery_exp(self, amount):
        """Mastery EXP from a battle won (before class perks and rings), for
        every Mastery in use. Levels up right away. Returns {arts type:
        levels gained}."""
        gained = {}
        for arts_type in self.masteries_in_use():
            if self.arts_level(arts_type) >= MAX_MASTERY:
                continue
            exp = self.arts_exp.get(arts_type, 0) + self.mastery_exp_with_bonus(arts_type, amount)
            while (self.arts_level(arts_type) < MAX_MASTERY
                   and exp >= mastery_exp_to_next(self.arts_level(arts_type))):
                exp -= mastery_exp_to_next(self.arts_level(arts_type))
                self.mastery_level_up(arts_type)
                gained[arts_type] = gained.get(arts_type, 0) + 1
            self.arts_exp[arts_type] = 0 if self.arts_level(arts_type) >= MAX_MASTERY else exp
        return gained

    def ready_skills(self):
        """The skills this character's level, class, weapon and element
        allow, at their Skill Levels - before MP, HPS, Favour and the like.
        In a dungeon it's only worked out on entering, on a Mastery level up
        and on a Skill Level up (designer, 2026-12-22)."""
        if self._sheets is not None and self._ready is not None:
            return self._ready
        from .skills import BASIC_ATTACK, SPELL
        weapon, weapon_type = self.equipment.get("weapon"), self.weapon_type()
        element = getattr(weapon, "element", None)
        only = weapon.effects("only_element_spells") if weapon is not None else []
        ready = []
        for name in self.skills():
            if name not in SKILLS:
                continue                      # not designed yet
            skill = self.leveled_skill(name)
            if skill.category == BASIC_ATTACK:
                continue
            if only and skill.category == SPELL and skill.element not in only:
                continue                      # "Non-Fire spells are disabled"
            if skill.innate or is_innate(skill, weapon):
                ok = is_innate(skill, weapon)
            else:
                ok = skill.can_use(weapon_type, 10 ** 9, element)
            if ok:
                ready.append(skill)
        self._ready = ready
        return ready

    def skill_list(self):
        """Every skill on this character's list: the ones it has now plus
        any it ever had (an innate from an item since unequipped). Being on
        the list doesn't make a skill usable - skills() says that."""
        return sorted(self.seen_skills | set(self.skills()))

    def arts_level(self, arts_type):
        return self.arts_levels.get(arts_type, 1)

    # --- class ----------------------------------------------------------
    def class_info(self):
        if self.character_class is None:
            return None
        from .classes import effective_class
        if self._sheets is None:
            return effective_class(self.character_class, self.class_ranks)
        if self._class is None:          # in a dungeon: once, on entering
            self._class = effective_class(self.character_class, self.class_ranks)
        return self._class

    def class_rank(self, name=None):
        name = name or self.character_class
        return self.class_ranks.get(name, 1) if name else 0

    def choose(self, option, purse=None):
        """Pick an option of the current class's choice perk (e.g. Defender
        rank 5). The perk does nothing until one is picked. The first pick is
        free; swapping costs classes.CHOICE_SWAP_COST from the purse."""
        from .classes import CHOICE_SWAP_COST
        c = self.class_info()
        options = [o for p in (c.active_perks(self.class_rank()) if c else [])
                   for o in p.choices]
        if option not in options:
            raise ValueError("Not an option here: {}".format(option))
        picked = self.class_choice()
        if picked == option:
            return
        if picked is not None:
            if purse is None:
                raise ValueError("Swapping the pick has to be paid.")
            purse.pay(**CHOICE_SWAP_COST)
        self.class_choices[self.character_class] = option
        self.close_sheet()

    def class_choice(self):
        return self.class_choices.get(self.character_class) if self.character_class else None

    def rank_up(self):
        """Raise the current class one rank (max 5), free: players pay with
        buy_rank_up. Returns the new rank."""
        from .classes import MAX_RANK
        if self.character_class is None:
            raise ValueError("No class to rank up.")
        rank = self.class_rank()
        if rank >= MAX_RANK:
            raise ValueError("{} is already rank {}.".format(self.character_class, MAX_RANK))
        self.class_ranks[self.character_class] = rank + 1
        self.close_sheet()
        return rank + 1

    def rank_up_cost(self):
        """Gold for the current class's next rank, or None at the top."""
        from .classes import MAX_RANK, get_class, rank_up_gold
        if self.character_class is None or self.class_rank() >= MAX_RANK:
            return None
        return rank_up_gold(get_class(self.character_class).tier, self.class_rank() + 1)

    def rank_up_attribute(self):
        """(attribute, needed, have) for the current class's next rank, gear
        included; None at the top."""
        from .classes import RANK_UP_ATTRIBUTE, get_class
        if self.rank_up_cost() is None:
            return None
        attribute, have = self.main_attribute(self.character_class)
        tier = get_class(self.character_class).tier
        return attribute, RANK_UP_ATTRIBUTE[tier][self.class_rank() + 1], have

    def main_attribute(self, class_name):
        """(attribute, how much this character has, gear included)"""
        from .classes import HIGHEST, MAIN_ATTRIBUTE
        total = self.total_attributes()
        attribute = MAIN_ATTRIBUTE[class_name]
        if attribute == HIGHEST:
            attribute = max(ATTRIBUTES, key=lambda a: total.get(a, 0))
        return attribute, total.get(attribute, 0)

    def buy_rank_up(self, purse):
        """Rank up for gold from the party's Purse or Inventory (only outside
        a dungeon) and with enough of the class's main attribute. Returns
        the new rank."""
        if self.in_dungeon:
            raise ValueError("Classes can't rank up inside a dungeon.")
        cost = self.rank_up_cost()
        if cost is not None:
            attribute, needed, have = self.rank_up_attribute()
            if have < needed:
                raise ValueError("{} rank {} needs {} {} (has {}).".format(
                    self.character_class, self.class_rank() + 1, needed, attribute, have))
            purse.pay(gold=cost)
        return self.rank_up()            # raises without a class or at the top

    def change_class(self, name):
        """Move to another class. An intermediate class needs Character
        Level 35+, its prerequisite class at rank 5 and 200 of its main
        attribute (gear included). The prerequisite's perks keep working
        (classes.effective_class)."""
        from .classes import (INTERMEDIATE, INTERMEDIATE_LEVEL, MAX_RANK, TAKE_CLASS_ATTRIBUTE,
                              get_class)
        new = get_class(name)
        if new.tier == INTERMEDIATE and self.level < INTERMEDIATE_LEVEL:
            raise ValueError("{} needs Character Level {}.".format(name, INTERMEDIATE_LEVEL))
        if new.prerequisite and self.class_rank(new.prerequisite) < MAX_RANK:
            raise ValueError("{} needs {} at rank {}.".format(name, new.prerequisite, MAX_RANK))
        needed = TAKE_CLASS_ATTRIBUTE.get(new.tier, 0)
        if needed:
            attribute, have = self.main_attribute(name)
            if have < needed:
                raise ValueError("{} needs {} {} (has {}).".format(name, needed, attribute, have))
        self.character_class = name
        self.close_sheet()

    @dungeon_fact
    def cleave(self):
        """The sword's Cleave with class perks (0 without a sword)."""
        weapon = self.equipment.get("weapon")
        if weapon is None or self.weapon_type() != "sword":
            return 0
        base = weapon.cleave
        c = self.class_info()
        if c is not None:
            base += c.cleave_bonus(weapon.cleave, self.class_rank(), "sword")
        others = sum(item.total_implicits().get("cleave", 0)       # Sword Amulet...
                     for slot, item in self.equipment.items()
                     if item is not None and item is not weapon)
        return base + sum(weapon.effects("cleave_bonus")) + others       # Cleave mods

    @dungeon_fact
    def class_flag(self, flag):
        """Does the class have this perk flag at its rank (any weapon)?"""
        c = self.class_info()
        return c is not None and c.has(flag, self.class_rank())

    def relentless(self):
        """Relentless Stabbing (% of PATK, times per turn), or None."""
        c = self.class_info()
        if c is None:
            return None
        return c.relentless(self.class_rank(), self.weapon_type())

    @dungeon_fact
    def focused_slash_cap(self):
        c = self.class_info()
        if c is None or self.weapon_type() != "sword":
            return 0
        return c.focused_slash_cap(self.class_rank(), "sword")

    def dual_wielding(self):
        """True if a second main weapon is in the subweapon slot."""
        from .equipment import Weapon
        sub = self.equipment.get("subweapon")
        if isinstance(sub, Weapon):
            return True
        main = self.equipment.get("weapon")    # Thief: dagger + dagger
        return (main is not None and main.kind == "subweapon"
                and getattr(sub, "subweapon_type", None) == "dagger")

    def staff_element(self):
        """The staff's element (element perks), or None."""
        weapon = self.equipment.get("weapon")
        if weapon is None or self.weapon_type() != "staff":
            return None
        return getattr(weapon, "element", None)

    def active_perks(self):
        """The class perks working right now (rank, weapon, staff element)."""
        c = self.class_info()
        if c is None:
            return []
        if self._sheets is None:
            return c.active_perks(self.class_rank(), self.weapon_type(), self.staff_element())
        if self._perks is None:
            self._perks = c.active_perks(self.class_rank(), self.weapon_type(),
                                         self.staff_element())
        return self._perks

    def perk_flag(self, flag):
        return any(flag in p.flags for p in self.active_perks())

    def perk_total(self, attr):
        return sum(getattr(p, attr, 0) for p in self.active_perks())

    def heal_amount(self, skill, stats, target_max_hp=0, middle=False):
        """HP a healing spell restores: the flat heal + its % of the target's
        max HP + its % of MATK (staff ATK included), Healing Efficiency
        added straight to that % (8% with +15 = 23%) + Bonus Healing (the spell's own %
        of all that, and a perk's % of MATK: not boosted), then x (100 +
        Powerful Heals + % Healing). Mass Heal: Healing Efficiency counts
        double at level 20; the middle tile x 1.5 comes last."""
        if not skill.heal and not skill.revives:
            raise ValueError("{} doesn't heal.".format(skill.name))
        from .damage import total_attack
        weapon = self.equipment.get("weapon")
        matk = total_attack(stats, "magical", weapon)
        efficiency = stats.get("healing_efficiency", 0) * skill.heal_efficiency_times
        own = (skill.heal + target_max_hp * skill.heal_max_hp // 100
               + matk * (skill.heal_percent + efficiency) // 100)
        healed = (own + own * skill.heal_bonus // 100
                  + matk * self.perk_total("heal_bonus_percent") // 100)
        more = self.perk_total("heal_more_percent") + stats.get("healing_percent", 0)
        more += skill.heal_more
        return healed * (100 + more) * (100 + (skill.heal_center if middle else 0)) // 10000

    def top_masteries(self):
        """The Weapon Masteries tied at the highest level (level 2+), as a
        list of arts types. Sword 3, axe 2, spear 2 -> [sword]; axe to 3 ->
        [sword, axe]; any of them to 4 -> just that one."""
        from .classes import MIN_TOP_MASTERY
        levels = dict((k, v) for k, v in self.arts_levels.items() if v >= MIN_TOP_MASTERY)
        if not levels:
            return []
        top = max(levels.values())
        return sorted(k for k, v in levels.items() if v == top)

    def equipped_mastery(self):
        """The Weapon Mastery of the equipped weapon (a staff: its element's
        magic)."""
        from .skills import magic_type
        wtype = self.weapon_type()
        if wtype == "staff":
            element = self.staff_element()
            return magic_type(element) if element else None
        return wtype

    def multi_weapon_boost(self):
        """Multi-Weapon Boost: +20% damage per highest mastery, if the
        equipped weapon is one of them."""
        from .classes import MULTI_WEAPON_BOOST
        if not self.perk_flag("multi_weapon_boost"):
            return 0
        top = self.top_masteries()
        return MULTI_WEAPON_BOOST * len(top) if self.equipped_mastery() in top else 0

    def loot_bonus(self):
        """% more loot from class perks (Lucky)."""
        return self.perk_total("loot_bonus")

    @dungeon_fact
    def implicit_total(self, key):
        """An accessory implicit summed over this character's gear."""
        return sum(item.total_implicits().get(key, 0)
                   for item in self.equipment.values() if item is not None)

    def party_bonus(self):
        """{"gold", "loot"}: % more for the whole party from this character's
        accessories and gear (gold is the party's: there is no personal
        gold). Gold mods and LUK's exp & gold gain count here."""
        from .equipment import PARTY_IMPLICITS
        bonus = dict((k, self.implicit_total(k)) for k in PARTY_IMPLICITS)
        stats = self.sheet()
        bonus["gold"] += stats.get("gold_gain", 0) + stats.get("exp_gold_gain", 0)
        bonus["lucky_roll"] = stats.get("lucky_roll", 0)
        return bonus

    def personal_exp_bonus(self):
        """% more Character EXP for this character only: every exp bonus but
        Floor Trials' (class perks, the EXP implicit, EXP mods, LUK)."""
        c = self.class_info()
        stats = self.sheet()
        return ((c.character_exp_bonus(self.class_rank()) if c else 0)
                + self.implicit_total("exp") + stats.get("exp_gain", 0)
                + stats.get("exp_gold_gain", 0))

    def gold_bonus(self):
        """% more gold from class perks (Gold Finder)."""
        c = self.class_info()
        return c.gold_bonus(self.class_rank()) if c is not None else 0

    def skill_mp_cost(self, skill):
        """MP a skill costs this character: the weapon's rules (innate
        spells) and class perks (Parry Enthusiast)."""
        if self._sheets is not None:
            key = (skill.name, skill.mp_cost)
            if key not in self._costs:
                self._costs[key] = self._skill_mp_cost(skill)
            return self._costs[key]
        return self._skill_mp_cost(skill)

    def _skill_mp_cost(self, skill):
        from .skills import skill_mp_cost
        from .skills import HOLY_MAGIC
        cost = skill_mp_cost(skill, self.equipment.get("weapon"))
        c = self.class_info()
        if c is not None:
            cost = cost * c.skill_mp_percent(skill.name, self.class_rank(),
                                             self.weapon_type()) // 100
            if skill.heal or skill.revives or skill.sanctuary_cycles:   # Efficient Healing: all healing spells
                cost = cost * c.skill_mp_percent(HOLY_MAGIC, self.class_rank(),
                                                 self.weapon_type()) // 100
        # Gear: flat -MP Cost first, then -% MP Cost (the cost left rounds
        # up, so % can't take a skill to 0 - only flat can; hard cap 80%).
        stats = self.sheet()
        cost = max(0, cost - stats.get("mp_cost_reduction", 0) - skill.mp_cost_flat)
        pct = stats.get("mp_cost_percent", 0)
        if pct > 0:
            cost = -(-cost * (100 - pct) // 100)
        return cost

    def character_exp_with_bonus(self, amount):
        """Character EXP after the personal bonuses (class perks like Studious
        +25%, the EXP implicit, EXP mods, LUK), all added up."""
        return amount * (100 + self.personal_exp_bonus()) // 100

    def mastery_exp_with_bonus(self, arts_type, amount):
        """Weapon / Element Mastery EXP for an arts type after class perks
        (e.g. Axe Learner 2x), then the +% Weapon Mastery EXP / +% Element
        Mastery EXP implicits (rings)."""
        from .classes import HOLY_MAGIC
        c = self.class_info()
        if c:
            amount = amount * c.mastery_exp_multiplier(arts_type, self.class_rank())
        if arts_type.endswith(" magic"):
            pct = 0 if arts_type == HOLY_MAGIC else self.implicit_total("element_mastery_exp")
        else:
            pct = self.implicit_total("weapon_mastery_exp")
        return int(amount * (100 + pct) // 100)

    @property
    def at_cap(self):
        return self.level >= LEVEL_CAP

    # --- attributes / stats ------------------------------------------
    def allocate(self, attribute, points=1):
        """Spend ability points on an attribute (not inside a dungeon)."""
        if self.in_dungeon:
            raise ValueError("Attribute Points can't be spent inside a dungeon.")
        if attribute not in ATTRIBUTES:
            raise ValueError("Unknown attribute: {}".format(attribute))
        if points < 1 or points > self.ability_points:
            raise ValueError("Can't spend {} points (have {}).".format(
                points, self.ability_points))
        self.attributes[attribute] += points
        self.ability_points -= points

    def total_attributes(self):
        """Allocated attributes plus attribute bonuses from all gear.
        Used for stats and for requirement checks."""
        from .equipment import ATTRIBUTE_PERCENT_IMPLICITS
        total = dict(self.attributes)
        percent = {}
        for item in self.equipment.values():
            if item is not None:
                for attr, n in item.total_attribute_bonuses().items():
                    total[attr] = total.get(attr, 0) + n
                for key, n in item.total_implicits().items():
                    if key in ATTRIBUTE_PERCENT_IMPLICITS:
                        attr = ATTRIBUTE_PERCENT_IMPLICITS[key]
                        percent[attr] = percent.get(attr, 0) + n
        for attr, pct in percent.items():      # +% STR...: after every flat
            total[attr] = total.get(attr, 0) * (100 + pct) // 100
        return total

    def weapon_type(self):
        weapon = self.equipment.get("weapon")
        return weapon.acts_as if weapon is not None else None

    def subweapon_type(self):
        """dagger/quiver/mark/orb (a tome: the type it mimics), or None."""
        sub = self.equipment.get("subweapon")
        return sub.subweapon_type if sub is not None else None

    def basic_attack(self):
        return BASIC_ATTACKS.get(self.weapon_type(), DEFAULT_BASIC_ATTACK)

    def skills(self):
        """Skills this character can use right now: the Weapon Arts of the
        weapon type and, with a staff, the Spells of its element - up to
        the character's level in that arts type,
        plus skills granted by the weapon and subweapon (staff innate
        skill, tome unique skills). Class skills come later. The basic
        attack (e.g. Bolt) isn't listed - see basic_attack()."""
        weapon_type = self.weapon_type()
        skills = weapon_arts(weapon_type, self.arts_level(weapon_type)) if weapon_type else []
        c = self.class_info()
        if c is not None:                  # class skills (Double Strike, Parry...)
            for name in c.skills(self.class_rank(), weapon_type):
                sk = SKILLS.get(name)
                if sk is None or name in skills:
                    continue
                if sk.dual_wield and not self.dual_wielding():
                    continue               # Dual Wield skills: only while dual wielding
                if sk.weapon_type not in (None, weapon_type):
                    continue
                skills.append(name)
        weapon = self.equipment.get("weapon")
        if weapon_type in SPELL_WEAPONS:
            from .skills import ALL_ELEMENTS
            from .elements import BASE_ELEMENTS
            elements = (BASE_ELEMENTS if weapon.element == ALL_ELEMENTS
                        else [weapon.element] if weapon.element else [])
            for element in elements:       # Rainbow Staff: every element's spells
                skills.extend(spells(element, self.arts_level(magic_type(element))))
            skills.extend(healing_spells(self.arts_level(HOLY_MAGIC)))
        for slot in ("weapon", "subweapon"):
            item = self.equipment.get(slot)
            if item is not None:
                skills.extend(s for s in item.granted_skills() if s not in skills)
        return skills

    # --- equipment ----------------------------------------------------
    # --- stat sheet -------------------------------------------------------
    # Gear, attributes and class can't change inside a dungeon, so their
    # stats are worked out once when it's entered and then only read (the
    # designer's rule, 2026-12-22). Buffs and debuffs go on top in
    # battle.Unit.stats. Anything that changes a character's build during a
    # run has to call open_sheet() again.
    def open_sheet(self):
        """Dungeon enter: forget old stat sheets and keep new ones."""
        self._sheets, self._leveled, self._ready, self._costs = {}, {}, None, {}
        self._class, self._perks, self._facts = None, None, {}
        if not (self.in_dungeon and self._enhanced):     # read once per run
            self._enhanced = self.weapon_enhancements()

    def weapon_enhancements(self):
        """The Enhancement Levels (+N) of the main weapon and the subweapon."""
        return tuple(getattr(self.equipment.get(slot), "enhancement", 0)
                     for slot in ("weapon", "subweapon"))

    def close_sheet(self):
        """Out of the dungeon: every stats() is worked out fresh."""
        self._sheets, self._leveled, self._ready, self._costs = None, {}, None, {}
        self._enhanced = None
        self._class, self._perks, self._facts = None, None, {}

    def sheet(self, mark_stacks=0, extra_attributes=None, attack_weapon=EQUIPPED,
              extra_percent=None):
        """stats() from the kept sheets, worked out the first time. Shared:
        copy it before changing it."""
        if self._sheets is None:
            return self.stats(mark_stacks, extra_attributes, attack_weapon, extra_percent)
        key = (mark_stacks,
               tuple(sorted(extra_attributes.items())) if extra_attributes else None,
               id(attack_weapon),
               tuple(sorted(extra_percent.items())) if extra_percent else None,
               getattr(self, "bloodthirst_stacks", 0))
        found = self._sheets.get(key)
        if found is None:
            found = self._sheets[key] = self.stats(mark_stacks, extra_attributes,
                                                   attack_weapon, extra_percent)
        return found

    def equip(self, item, slot=None):
        """Put item in a slot and return what was there (or None).
        Allowed even if requirements aren't met: that only blocks dungeon
        entry. slot is only needed to pick a ring slot (defaults to an
        empty one, else ring_1)."""
        self.close_sheet()
        allowed = SLOTS_FOR_KIND[item.kind]
        if item.kind == "subweapon" and slot == "weapon":
            c = self.class_info()            # Thief: a dagger as the main weapon
            if c is None or not c.has("dagger_main", self.class_rank()):
                raise ValueError("Only a Dagger Specialist can use a dagger as the main weapon.")
            if item.subweapon_type != "dagger":
                raise ValueError("Only a dagger can go in the main weapon slot.")
            off = self.equipment.get("subweapon")
            if off is not None and getattr(off, "weapon_type", None) not in (None, "dagger") \
                    and off.kind == "weapon":
                raise ValueError("Both weapons must be the same type.")
            allowed = ("weapon",)
        elif item.kind == "weapon" and slot == "subweapon":
            self._check_dual_wield(item)
            allowed = ("subweapon",)
        elif item.kind == "weapon" and self.dual_wielding():
            off = self.equipment["subweapon"]
            if item.weapon_type != off.weapon_type:
                raise ValueError("Both weapons must be the same type ({}).".format(
                    off.weapon_type))
        if slot is None:
            empty = [s for s in allowed if self.equipment[s] is None]
            slot = empty[0] if empty else allowed[0]
        if slot not in allowed:
            raise ValueError("A {} can't go in {}.".format(item.kind, slot))
        needs = getattr(item, "needs_weapon", lambda: None)()
        if needs and self.weapon_type() not in needs:
            raise ValueError("A {} needs a {} in the main weapon slot.".format(
                item.subweapon_type, " or ".join(needs)))
        old = self.equipment[slot]
        self.equipment[slot] = item
        self.seen_skills.update(self.skills())   # stays on the skill list
        return old

    def _check_dual_wield(self, weapon):
        from .classes import DUAL_WIELD_TYPES
        c = self.class_info()
        if c is None or not c.has("dual_wield"):
            raise ValueError("Only a class with Dual-Wield can put a weapon in the subweapon slot.")
        if weapon.weapon_type not in DUAL_WIELD_TYPES:
            raise ValueError("Only a melee weapon can be dual-wielded.")
        main = self.equipment.get("weapon")
        if main is None or main.weapon_type != weapon.weapon_type:
            raise ValueError("Both weapons must be the same type.")

    def unequip(self, slot):
        old = self.equipment[slot]
        self.equipment[slot] = None
        self.close_sheet()
        return old

    def unmet_requirements(self):
        """{slot: {attribute: (needed, have)}} for gear this character
        can't use yet. Empty means they can enter a dungeon."""
        attributes = self.total_attributes()
        problems = {}
        from .equipment import EITHER_REQUIREMENTS
        ignore = ("STR", "DEX", "INT") if self.implicit_total("all_equipping") else ()
        for slot, item in self.equipment.items():
            if item is not None:
                unmet = item.unmet_requirements(attributes, self.level)
                for key in list(unmet):           # All-Equipping (Empty Headed)
                    if key in ignore or set(EITHER_REQUIREMENTS.get(key, ())) & set(ignore):
                        del unmet[key]
                needs = getattr(item, "needs_weapon", lambda: None)()
                if needs and self.weapon_type() not in needs:
                    # e.g. the bow was swapped out while a quiver stayed on
                    unmet["main weapon"] = (" or ".join(needs), self.weapon_type() or "none")
                if unmet:
                    problems[slot] = unmet
        return problems

    @dungeon_fact
    def barrage(self):
        """(gain, cap, save) from the bow plus quiver bonuses, or None
        without a bow."""
        weapon = self.equipment.get("weapon")
        if weapon is None or weapon.acts_as != "bow":
            return None
        bonus = getattr(self.equipment.get("subweapon"), "barrage_bonus", {}) or {}
        gear = [item for item in self.equipment.values() if item is not None]
        # Gain / Save / Cap bonuses count from any gear (bow mods, quiver implicits...).
        gain = (weapon.barrage_gain + bonus.get("gain", 0)
                + sum(sum(item.effects("barrage_gain_bonus")) for item in gear))
        for limit in weapon.effects("max_barrage_gain"):
            gain = min(gain, limit)
        perks = {}
        for p in self.active_perks():      # Bow Adept: Bow User, Deep Focus
            for k, v in p.barrage_bonus.items():
                perks[k] = perks.get(k, 0) + v
        gain += perks.get("gain", 0)
        cap = weapon.barrage_cap + bonus.get("cap", 0) + perks.get("cap", 0)
        for item in self.equipment.values():       # bow, quiver, Bow Amulet...
            if item is not None:
                cap += sum(item.effects("barrage_cap_bonus"))
        return (gain, cap, weapon.barrage_save + bonus.get("save", 0) + perks.get("save", 0)
                + sum(sum(item.effects("barrage_save_bonus")) for item in gear))

    def weapon_attack_bonus(self):
        """ATK the subweapon adds to the main weapon ("+12 ATK to Bow")."""
        weapon = self.equipment.get("weapon")
        sub = self.equipment.get("subweapon")
        if weapon is not None and self.dual_wielding():
            from .classes import OFF_HAND_ATK_PERCENT
            return sub.attack * OFF_HAND_ATK_PERCENT // 100   # Dual-Wield: half ATK
        if weapon is None or weapon.acts_as != "bow":
            return 0
        return getattr(sub, "bow_attack", 0) or 0

    def quiver_element(self):
        """The equipped quiver's element. A weapon can override it
        ("Set Quiver Element to [Elven]"). None without a quiver."""
        sub = self.equipment.get("subweapon")
        if getattr(sub, "subweapon_type", None) != "quiver":
            return None
        weapon = self.equipment.get("weapon")
        overrides = weapon.effects("set_quiver_element") if weapon else []
        return overrides[-1].lower() if overrides else sub.element

    def attack_element(self, skill=None):
        """The element of an attack: a spell's own element; any bow attack
        (skills too) takes the quiver's element; Bolt and everything else
        have none."""
        if skill is not None and skill.category == "spell":
            return skill.element
        if self.weapon_type() == "bow":
            return self.quiver_element()
        return None

    def arrow_effects(self):
        """Effects every attack and skill gets from the quiver."""
        return list(getattr(self.equipment.get("subweapon"), "arrow_effects", []) or [])

    def blood_sacrifice_percent(self):
        """The chosen Blood Sacrifice %, if the gear has it (0 otherwise)."""
        if not self.implicit_total("blood_sacrifice"):
            return 0
        return max(0, min(BLOOD_SACRIFICE_MAX, self.blood_sacrifice))

    def stats(self, mark_stacks=0, extra_attributes=None, attack_weapon=EQUIPPED,
              extra_percent=None):
        """Stats with gear. mark_stacks: current Aggression/Turtle stacks in
        battle (from a MarkTracker). extra_attributes: battle-only attribute
        gains (e.g. +100 INT after Volcano). attack_weapon: the weapon whose
        ATK counts (default: the equipped one; a dagger for its Follow Up).
        extra_percent: battle-only +% stat bonuses (Proper Position).

        Order (designer, 2026-12-17):
        1. Every flat source adds up: attributes, class flat perks, gear
           implicits and mods, marks, and the weapon's ATK (+ quiver ATK /
           the second weapon's half ATK) into PATK or MATK.
        2. Every +% of the same stat adds up (class perks, True Generalist,
           % HP / % MP implicits, ...) and multiplies that total once:
           +20% PATK and +15% PATK = +35% PATK.
        PATK / MATK shown here is the real number: weapon included.
        % Damage (damage_bonus) is not a stat %: it multiplies damage."""
        attributes = self.total_attributes()
        for attr, n in (extra_attributes or {}).items():
            attributes[attr] = attributes.get(attr, 0) + n
        wtype = self.weapon_type()
        stats = derive_stats(attributes, wtype)
        percent = dict(extra_percent or {})

        def add_percent(stat, value):
            percent[stat] = percent.get(stat, 0) + value

        c = self.class_info()
        if c is not None:
            rank = self.class_rank()
            element = self.staff_element()
            for group in c.stat_percent_by_class(rank, wtype, element):
                for stat, pct in group.items():
                    add_percent(stat, pct)
            for stat, value in c.stat_flat(rank, wtype, element).items():
                stats[stat] = stats.get(stat, 0) + value
        if c is not None and self.perk_flag("true_generalist"):
            from .classes import TRUE_GENERALIST, TRUE_GENERALIST_ATK
            n = len(self.top_masteries())
            for stat, per in TRUE_GENERALIST.items():
                stats[stat] = stats.get(stat, 0) + per * n
            atk = "magical_damage" if self.weapon_type() == "staff" else "physical_damage"
            add_percent(atk, TRUE_GENERALIST_ATK * n)
        for item in self.equipment.values():     # gear implicits and mods
            if item is not None:
                for stat, value in item.total_stat_bonuses().items():
                    stats[stat] = stats.get(stat, 0) + value
        sub = self.equipment.get("subweapon")
        mark = getattr(sub, "mark_type", None)
        if mark == "nimble":
            for stat, value in sub.mark_bonus.items():
                stats[stat] += value
        elif mark is not None:
            stacks = min(mark_stacks, sub.mark_cap)
            for stat, per_stack in sub.mark_bonus.items():
                stats[stat] += mark_stack_bonus(per_stack, stacks)
        weapon = self.equipment.get("weapon") if attack_weapon is EQUIPPED else attack_weapon
        if weapon is not None:                   # weapon ATK is a flat source
            dtype = getattr(weapon, "damage_type", None) or "physical"
            atk = weapon.attack
            if weapon is self.equipment.get("weapon"):
                atk += self.weapon_attack_bonus()
            for pct in weapon.effects("magical_damage_to_attack"):
                atk += stats["magical_damage"] * pct // 100
            sacrifice = self.blood_sacrifice_percent()
            if sacrifice:                        # Blood Sacrifice: +5% weapon PATK per 1%
                atk += weapon.attack * sacrifice * BLOOD_SACRIFICE_ATK_PER_PERCENT // 100
            if dtype == "both":                  # Sama's Bow: ATK to PATK and MATK
                stats["physical_damage"] += atk
                stats["magical_damage"] += atk
            else:
                stats[dtype + "_damage"] += atk
        for key, stat in (("hp_percent", "hp"), ("mp_percent", "mp"),
                          ("physical_defense_percent", "physical_defense"),
                          ("magical_defense_percent", "magical_defense")):
            pct = self.implicit_total(key)
            if pct:
                add_percent(stat, pct)
        from .attributes import PERCENT_STATS
        for key, stat in PERCENT_STATS.items():   # +% PATK / MATK mods
            if stats.get(key):
                add_percent(stat, stats[key])
        for stat, pct in percent.items():
            if pct and stat in stats:
                stats[stat] = max(0, stats[stat] * (100 + pct) // 100)
        # % Damage: the accessory implicit and Multi-Weapon Boost.
        stats["damage_bonus"] = (stats.get("damage_bonus", 0) + self.implicit_total("damage_percent")
                                 + self.multi_weapon_boost())
        if self.implicit_total("dual_suppression"):          # The World's Center
            stats["suppressed"] = "both"
        elif self.implicit_total("magical_suppression"):     # Left-Side of the World
            stats["suppressed"] = "magical"
        elif self.implicit_total("physical_suppression"):    # Right-Side of the World
            stats["suppressed"] = "physical"
        if self.implicit_total("bloodthirst"):     # this run's kills (Caera's Bloody Trinket)
            from .battle import BLOODTHIRST_DAMAGE, BLOODTHIRST_MAX_HP
            stacks = getattr(self, "bloodthirst_stacks", 0)
            stats["damage_bonus"] += stacks * BLOODTHIRST_DAMAGE
            stats["hp"] = max(0, stats["hp"] - stacks * BLOODTHIRST_MAX_HP)
        sacrifice = self.blood_sacrifice_percent()
        if sacrifice:                            # Blood Sacrifice: max HP for the run
            stats["hp"] = stats["hp"] * (100 - sacrifice) // 100
        if wtype == "spear":     # built in: Extra Attacks feed the meter (spam more)
            from .attributes import SPEAR_EXTRA_ATTACK_EXTRA_ATTACK
            stats["extra_attack_extra_attack"] = (stats.get("extra_attack_extra_attack", 0)
                                                  + SPEAR_EXTRA_ATTACK_EXTRA_ATTACK)
        # Last: attacks over the cap become Extra Attack (axes and bows).
        cap_attacks_per_turn(stats, wtype)
        if wtype == "axe":
            # Heavy Hitter from the final Extra Attack (Complex Hits: a % of
            # DEX on top of STR).
            strength = int(attributes.get("STR", 0))
            if c is not None:
                strength += int(attributes.get("DEX", 0)) * c.heavy_hitter_dex(
                    self.class_rank(), wtype) // 100
            stats["heavy_hitter_damage"] = heavy_hitter_damage(stats["extra_attack"], strength)
        # Block: everyone can (base 90% reduction); Blocker / Defender give
        # the chance and the rank 5 choice. Hard cap 95% (60% with Double).
        from .classes import (BLOCK_REDUCTION_CAP, DOUBLE_BLOCK, BETTER_BLOCK,
                              DOUBLE_BLOCK_REDUCTION)
        choice = self.class_choice() if c is not None and self.class_rank() >= 5 else None
        cap = BLOCK_REDUCTION_CAP
        if choice == DOUBLE_BLOCK:
            stats["block_chance"] *= 2
            stats["block_reduction"] = cap = DOUBLE_BLOCK_REDUCTION
        elif choice == BETTER_BLOCK:
            stats["block_reduction"] = stats.get("block_reduction", 0) + 5
        stats["block_reduction"] = min(stats.get("block_reduction", 0), cap)
        if self.dual_wielding():           # Dual Wielding: -1 Movement, -1 Initiative
            for stat in DUAL_WIELD_PENALTY:
                stats[stat] = stats.get(stat, 0) - DUAL_WIELD_PENALTY[stat]
        stats["movement"] = max(0, stats["movement"])   # -Movement gear can't go below 0
        from .attributes import MP_COST_PERCENT_CAP
        stats["mp_cost_percent"] = min(stats.get("mp_cost_percent", 0), MP_COST_PERCENT_CAP)
        # Defense never goes below 0 (0 = no damage reduction at all).
        for stat in ("physical_defense", "magical_defense"):
            stats[stat] = max(0, stats[stat])
        stats["evasion_cap"] = min(stats["evasion_cap"], EVASION_HARD_CAP)
        stats["evasion"] = min(stats["evasion"], stats["evasion_cap"])
        return stats

    # --- exp ----------------------------------------------------------
    def gain_exp(self, amount):
        """Add exp and level up (right away, also mid-dungeon; the points
        can only be spent outside). Returns the number of levels gained."""
        if self.at_cap:
            return 0
        self.exp += amount
        gained = 0
        while not self.at_cap and self.exp >= exp_to_next(self.level):
            self.exp -= exp_to_next(self.level)
            self.level += 1
            self.ability_points += ABILITY_POINTS_PER_LEVEL
            gained += 1
        if self.at_cap:
            self.exp = 0   # extra exp at the cap is discarded
        return gained

    # --- save/load ----------------------------------------------------
    def to_dict(self):
        return {
            "name": self.name,
            "level": self.level,
            "exp": self.exp,
            "attributes": dict(self.attributes),
            "ability_points": self.ability_points,
            "equipment": dict((slot, item.to_dict() if item else None)
                              for slot, item in self.equipment.items()),
            "strategy": self.strategy,
            "conduit_settings": dict(self.conduit_settings),
            "save_launcher_mp": self.save_launcher_mp,
            "blood_sacrifice": self.blood_sacrifice,
            "potion_at": dict(self.potion_at),
            "conduit_booster": list(self.conduit_booster),
            "arts_levels": dict(self.arts_levels),
            "arts_exp": dict(self.arts_exp),
            "skill_uses": dict(self.skill_uses),
            "seen_skills": sorted(self.seen_skills),
            "character_class": self.character_class,
            "class_ranks": dict(self.class_ranks),
            "class_choices": dict(self.class_choices),
        }

    @classmethod
    def from_dict(cls, d):
        equipment = dict((slot, item_from_dict(item))
                         for slot, item in d["equipment"].items())
        c = cls(d["name"], d["level"], d["exp"], dict(d["attributes"]),
                   d["ability_points"], equipment, d.get("strategy"),
                   d.get("arts_levels"), d.get("character_class"))
        old = c.arts_levels.pop("healing magic", None)    # its name before 2026-12-24
        if old is not None:
            c.arts_levels.setdefault(HOLY_MAGIC, old)
        c.class_ranks = dict(d.get("class_ranks", {}))
        c.class_choices = dict(d.get("class_choices", {}))
        c.arts_exp = dict(d.get("arts_exp", {}))
        c.skill_uses = dict(d.get("skill_uses", {}))
        c.seen_skills = set(d.get("seen_skills", []))
        if "Mini-Heal" in c.skill_uses:                   # Heal's name before 2026-12-24
            c.skill_uses.setdefault("Heal", c.skill_uses.pop("Mini-Heal"))
        if "Mini-Heal" in c.seen_skills:
            c.seen_skills.remove("Mini-Heal")
            c.seen_skills.add("Heal")
        for old in ("Cross Slash", "Cross Swipe", "Cross Strike"):   # one skill since 2026-12-24
            uses = c.skill_uses.pop(old, 0)
            if uses:
                c.skill_uses["Cross Combo"] = c.skill_uses.get("Cross Combo", 0) + uses
            if old in c.seen_skills:
                c.seen_skills.remove(old)
                c.seen_skills.add("Cross Combo")
        c.conduit_settings.update(d.get("conduit_settings", {}))
        c.save_launcher_mp = d.get("save_launcher_mp", True)
        c.blood_sacrifice = d.get("blood_sacrifice", 0)
        c.potion_at.update(d.get("potion_at", {}))
        c.conduit_booster = tuple(d.get("conduit_booster", (0, 0)))
        return c


class Golem(Character):
    """Keo's Golem: skill.golem_percent of the caster's stats (gear, class and
    attributes; no battle buffs) and attributes, fixed at the cast, and the
    caster's earth spells at the Skill Levels it had then. No gear effects or
    class perks. hp and mp are kept between battles; it can't be healed."""

    FULL = ("movement", "attacks_per_turn", "evasion_cap", "block_reduction")
    NEVER = ("hp_regen", "challenger", "lucky_roll", "exp_gain", "gold_gain", "exp_gold_gain",
             "suppressed")

    def __init__(self, caster, skill):
        from .equipment import Weapon
        percent = skill.golem_percent
        attributes = dict((a, n * percent // 100) for a, n in caster.total_attributes().items())
        Character.__init__(self, caster.name + "'s Golem", level=caster.level,
                           attributes=attributes, strategy="guardian",
                           arts_levels={"earth magic": caster.arts_level("earth magic")})
        self.equipment["weapon"] = Weapon("Keo's Golem", "staff", element="earth")
        self.skill_uses = dict(caster.skill_uses)
        self.caster = caster
        self.stagger = skill.golem_stagger
        self.fixed = {}
        for stat, value in caster.sheet().items():
            if stat not in self.NEVER:
                self.fixed[stat] = value if stat in self.FULL else value * percent // 100
        self.fixed["evasion"] = min(self.fixed["evasion"], self.fixed["evasion_cap"])
        self.hp, self.mp = self.fixed["hp"], self.fixed["mp"]
        self.immortality_ready = False
        self.in_dungeon = True               # its sheet is made once, here
        self.open_sheet()

    def stats(self, mark_stacks=0, extra_attributes=None, attack_weapon=EQUIPPED,
              extra_percent=None):
        stats = dict(self.fixed)
        if extra_attributes:                 # a battle buff to attributes
            plain = self.total_attributes()
            more = dict((a, plain.get(a, 0) + extra_attributes.get(a, 0))
                        for a in set(plain) | set(extra_attributes))
            before, after = derive_stats(plain, "staff"), derive_stats(more, "staff")
            for stat in after:
                if stat not in self.FULL and after[stat] != before[stat]:
                    stats[stat] = stats.get(stat, 0) + after[stat] - before[stat]
        for stat, pct in (extra_percent or {}).items():
            stats[stat] = max(0, stats.get(stat, 0) * (100 + pct) // 100)
        return stats

    def skills(self):
        return [n for n in spells("earth", self.arts_level("earth magic"))
                if not SKILLS[n].golem_percent]

    def _apply_skill_level(self, name):
        skill = Character._apply_skill_level(self, name)
        if self.stagger and skill.element == "earth":
            skill = copy.copy(skill)
            for field in ("stagger", "landed_stagger", "wall_stagger"):
                if getattr(skill, field):
                    setattr(skill, field, getattr(skill, field) + self.stagger)
            skill.extra_stagger = self.stagger       # Rock Barrage, once it Staggers
        return skill

    def record_skill_use(self, name):
        """Its casts aren't uses: Skill Levels are the caster's."""
