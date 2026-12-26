"""The battle loop: one auto-battle from setup until one side is wiped.

A battle is a series of Cycles. In a Cycle the side with the higher total
Initiative takes all its turns (allies in the order set in prep, enemies
left to right by column), then the other side does. Each unit's turn:

1. Turn Start: Poison and Burn tick; a Stunned unit skips its turn;
   movement = Movement - Stagger.
2. The unit's strategy (rpg/strategies.py) picks an action - Basic Attack
   or skill - a target and a tile; the unit moves there and acts.
   Each attack per turn and each Extra Attack is another pick, with the
   movement that's left.
3. Leftover movement is spent the strategy's way.
4. Turn End: marks update.

Estimates used for decisions ignore crits and evasion; the real hits roll
them. A summary (rpg/battle_summary.py) collects the highlights.
"""

import copy
from collections import deque
from functools import lru_cache

from .attributes import (EVASION_HARD_CAP, EXTRA_ATTACK_METER_SIZE, ExtraAttackMeter,
                         uses_extra_attack_meter)
from .battle_summary import BattleSummary
from .battlefield import (COLUMNS, ENEMY_FACING, PARTY_FACING, ROWS, UNARMED_RANGE,
                          WEAPON_RANGE, tiles_around)
from .combat import (CRIT_STAGGER, Movement, evaded_damage, evades, first_side,
                     is_crit, knockback, push_direction, push_side)
from .character import Golem
from .classes import (BACKSTAB_PERCENT, BURN_AFFINITY_PERCENT, DEEP_WOUNDS_PERCENT,
                      EARTH_AFFINITY_PERCENT, FOCUSED_SLASH_PERCENT, RAPID_FIRE_PERCENT,
                      WIND_AFFINITY_PERCENT, OffHand)
from .constants import ATTRIBUTES
from .damage import (Tick, after_defense, bonus_tick, defense_of, elven_bonus_damage, hit_ticks,
                     reduce_tick, scale_tick, suppress, total_attack, true_damage)
from .elements import BURN_PERCENT, SCORCH_PERCENT, BurnTracker
from .skills import (ALL_BATTLE, BASIC_ATTACK, SKILLS, SPELL, WATERLOGGED_HIT, WATERLOGGED_PERCENT,
                     area_tiles, can_target, gear_skill_boost,
                     centered_area_tiles, get_skill, is_innate, skill_ticks,
                     skill_mp_cost)
from .strategies import (ENEMY_SKILL_EVERY, SUPPORT_MP_FLOOR_PERCENT, EnemySkillTimer, Option, SkillClock, aggressive_choice,
                         aggressive_moves_after, guardian_skill_priority, is_low_hp,
                         kiting_uses_skill, low_hp_target, support_may_spend_mp,
                         turtle_skill_priority)
from .weapon_mechanics import (BarrageTracker, FollowUpTracker, MarkTracker, extra_attack_barrage,
                               cleave_targets, follow_up_triggers, is_beside, is_near)

ALLY, ENEMY = "ally", "enemy"
DEFAULT_STRATEGY = "aggressive"   # a character with no strategy picked
# Tiebreaker: from Cycle 3 on, once STALL_CYCLES Cycles in a row pass
# with nobody taking damage, every unit takes STALL_DAMAGE x floor x
# difficulty true damage at the end of each Cycle, until someone takes
# damage again. Floor and difficulty values are set later.
STALL_CYCLES = 3
# Also at the end of every Cycle past this one, whoever takes damage.
STALL_AFTER_CYCLE = 50
STALL_DAMAGE = 10
STALL_SOURCE = "Stall damage"
MAX_CYCLES = 100000      # absolute backstop only
# Debuffs a unit can be rid of (not what a skill keeps up):
# the simple ones as {name: (attribute, its value without it)}.
FLAG_DEBUFFS = {
    "stun": ("stunned", 0), "bleed": ("bleed", 0), "unarmored": ("unarmored", False),
    "disoriented": ("disoriented", False), "slowness": ("slowed", False),
    "barrierless": ("barrierless", False), "earth mark": ("earth_marked", 0),
    "scorch": ("scorched", 0), "windswept": ("windswept", 0), "sluggish": ("sluggish", False),
    "waterlogged": ("waterlogged", False), "concussion": ("concussed", False)}
CURABLE = tuple(sorted(FLAG_DEBUFFS)) + ("poison", "burn", "stagger", "armor break", "shatter")
HEALERS = ("support", "guardian")   # strategies that cast healing spells
RETREATING = ("kiting", "support", "focus")   # retreat at Low HP
SOAR_STRATEGIES = ("kiting", "support")       # Soar to get away, or for a hurt ally
SOAR_CYCLES = 3           # the cast's included
BUFFING = ("aggressive", "focus", "kiting")   # cast Quickening
RESERVE_FROM_HPS = 0      # HPS from which Aggressive / Focus save MP for Pierce the Heavens
STANCE_OVERKILL = 3       # DRAFT: over this x the target's HP = majorly overkill


AGGRO_TURNS = 1                  # Aggro lasts the enemy's next turn


TURN_BUFF = float("inf")    # a buff's last Cycle: it ends at the unit's Turn Start


def in_aggro_reach(skill, user_tile, tile):
    """In the square around the user, diagonals included."""
    dr, dc = abs(user_tile[0] - tile[0]), abs(user_tile[1] - tile[1])
    return 0 < max(dr, dc) <= skill.aggro_reach


# Vengeance Parry (Caera's Ring): Parry Stance that's always up, for no MP.
# Its own numbers: Parry's Skill Gains and changes don't touch it.
VENGEANCE_REDUCTION = 80         # % off melee attacks
VENGEANCE_RANGED_REDUCTION = 50  # % off ranged attacks
VENGEANCE_COUNTER_PERCENT = 200  # the counterattack's % of PATK
# Each trigger (once per attack) costs this % of max HP from current HP
# (HP can't go below 1 this way), then this much max HP for the battle
# (max HP can reach 0, which kills).
# Bloodthirst (Caera's Bloody Trinket): locked to Aggressive; each kill this
# run adds a stack: +1% Damage and -2 max HP each, up to 250 (max HP 0
# kills). Stacks live on the character for the run (DungeonRun resets them).
BLOODTHIRST_DAMAGE = 1
BLOODTHIRST_MAX_HP = 2
BLOODTHIRST_MAX_STACKS = 250
# The World's Time (The World's Center): dies in this many Cycles.
WORLDS_TIME_CYCLES = 3
VENGEANCE_HP_COST_PERCENT = 10
VENGEANCE_MAX_HP_COST = 50
MELEE_RANGES = (WEAPON_RANGE["sword"], WEAPON_RANGE["axe"], WEAPON_RANGE["spear"])
MELEE_WEAPONS = ("sword", "axe", "spear", "dagger")


def is_melee(unit):
    """A melee attacker: an enemy with melee range, or a character with a
    sword, axe or spear (or nothing)."""
    if unit.enemy is not None:
        return tuple(unit.enemy.attack_range) in MELEE_RANGES
    return unit.weapon_type in MELEE_WEAPONS or unit.weapon_type is None


def _on_board(tile):
    return 0 <= tile[0] < ROWS and 0 <= tile[1] < COLUMNS


ROUTES_KEPT = 20000      # walking routes remembered (memory only)

# {tile: the tiles beside it}: the board never changes, so made once.
_BESIDE = dict(((r, c), tuple(t for t in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1))
                              if _on_board(t)))
               for r in range(ROWS) for c in range(COLUMNS))


def _neighbours(tile):
    return _BESIDE[tile]


@lru_cache(maxsize=ROUTES_KEPT)
def _routes(start, blocked, limit):
    """{tile: path} for every tile within `limit` steps (shared: don't
    change it). The board never changes, so the same spot with the same
    tiles blocked always has the same routes."""
    seen = _bfs(start, blocked, limit)
    return dict((t, _path(seen, t)) for t in seen)


def _steps_to(goals, blocked):
    return _steps(frozenset(goals), frozenset(blocked))


@lru_cache(maxsize=ROUTES_KEPT)
def _steps(goals, blocked):
    """{tile: steps to the nearest goal}, walking around `blocked`. One
    search from the goals outwards instead of one per starting tile."""
    steps = dict((g, 0) for g in goals if _on_board(g))
    queue = deque(steps)
    while queue:
        tile = queue.popleft()
        for nxt in _BESIDE[tile]:
            if nxt not in steps and nxt not in blocked:
                steps[nxt] = steps[tile] + 1
                queue.append(nxt)
    return steps


def _bfs(start, blocked, limit=None):
    """Steps from start to every tile it can walk to (up/down/left/right),
    never through `blocked`. Returns {tile: (distance, previous tile)}."""
    seen = {start: (0, None)}
    queue = deque([start])
    while queue:
        tile = queue.popleft()
        dist = seen[tile][0]
        if limit is not None and dist >= limit:
            continue
        for nxt in _neighbours(tile):
            if nxt in seen or nxt in blocked:
                continue
            seen[nxt] = (dist + 1, tile)
            queue.append(nxt)
    return seen


def _path(seen, tile):
    path = []
    while seen[tile][1] is not None:
        path.append(tile)
        tile = seen[tile][1]
    return list(reversed(path))


# Extra Attacks in a row are capped (in case Extra Attack Extra Attack
# ever chains forever).
MAX_EXTRA_ATTACKS_IN_A_ROW = 25

# Quiver elements on bow hits (designer, 2026-12-20). Fire: every bow hit is
# fire damage (Burn). Wind: each hit also hits 1 enemy beside the target.
# Water: a crit knocks the target back 1. Earth: a crit Staggers 2, not 1.
EXPLOSION = "Explosion"
EXPLOSIVE_PERCENT = 25            # Explosive Attacks: of the damage dealt
CONDUIT_CYCLES = 3
CONDUIT_BOOSTER_MIN_MP = 2        # the least a Conduit-Booster hit spends
CONDUIT_BOOSTER_MP_PER_PERCENT = 2   # +1% Heavy Hitter Bonus per 2 MP                # each Conduit stack lasts 3 Cycles, no refresh
HEROS_POWER_RANGE = (10, 20)      # Hero's Power (Fake), rolled each Cycle
WIND_ARROW = "Wind Arrow"
WIND_ARROW_PERCENT = 25        # "for now" (2026-12-20)
WATER_QUIVER_KNOCKBACK = 1
EARTH_QUIVER_STAGGER = 2



class StatDict(dict):
    """A unit's stat_mods, attr_buffs or buffs: any change makes its battle
    stats be worked out again."""

    def __init__(self, unit, values=()):
        dict.__init__(self, values)
        self.unit = unit

    def __setitem__(self, key, value):
        if key not in self or self[key] != value:
            dict.__setitem__(self, key, value)
            self.unit.stats_changed()

    def __delitem__(self, key):
        dict.__delitem__(self, key)
        self.unit.stats_changed()

    def _no(self, *args, **kw):
        raise TypeError("Change a unit's stat buffs one key at a time.")

    pop = popitem = setdefault = _no

    def update(self, *args, **kw):
        for key, value in dict(*args, **kw).items():
            self[key] = value

    def clear(self):
        dict.clear(self)
        self.unit.stats_changed()


def _stat_field(name, wrap=False):
    """An attribute that feeds a unit's stats: setting it to something new
    makes its battle stats be worked out again."""
    slot = "_" + name

    def get(self):
        try:
            return self.__dict__[slot]
        except KeyError:
            raise AttributeError(name)

    def put(self, value):
        if wrap:
            value = StatDict(self, value)
        elif slot in self.__dict__ and self.__dict__[slot] is value:
            return
        self.__dict__[slot] = value
        self.stats_changed()
    return property(get, put)


NO_COVER = (0, 0)            # Unit.wall_cover() with no Earth Wall up


class Unit(object):
    """A character or an enemy on the battlefield.

    Stats are only worked out when something changes them (designer,
    2026-12-22): the character's sheet (gear, attributes, class) is made
    once, on dungeon enter; a buff or debuff redoes just the battle part on
    top of it. Things that aren't stats (Stagger, Stun, Disoriented, Bleed)
    never cause a recheck."""

    stat_mods = _stat_field("stat_mods", wrap=True)
    attr_buffs = _stat_field("attr_buffs", wrap=True)
    buffs = _stat_field("buffs", wrap=True)
    unarmored = _stat_field("unarmored")
    slowed = _stat_field("slowed")
    barrierless = _stat_field("barrierless")
    earth_marked = _stat_field("earth_marked")
    wind_barrier = _stat_field("wind_barrier")
    holy = _stat_field("holy")
    holy_until = _stat_field("holy_until")
    conduit_stacks = _stat_field("conduit_stacks")
    battle = _stat_field("battle")

    # Before __init__ sets them (they're read a lot: no getattr each time).
    _battle = _holy = _wind_barrier = mark = None

    def stats_changed(self):
        self.__dict__["_stats"] = {}

    def __init__(self, uid, side, tile, character=None, enemy=None, hp=None, mp=None):
        self.stats_changed()
        self.uid = uid
        if character is not None and not character.in_dungeon:
            character.open_sheet()       # a battle outside a run
        self.proper_position = (character.perk_total("proper_position")
                                if character is not None else 0)
        self.side = side
        self.tile = tile
        self.character = character
        self.enemy = enemy
        self.attr_buffs = {}        # battle-only attribute gains (Volcano: INT)
        self.stat_mods = {}         # battle-long stat changes (Armor Break, Gale...)
        self.used_gains = set()     # one-stack buffs already gained
        base = self.stats()
        self.max_hp = base["hp"]
        self.max_mp = base["mp"]
        self.hp = self.max_hp if hp is None else hp
        self.mp = self.max_mp if mp is None else mp
        self.movement = Movement()
        self.meter = ExtraAttackMeter()
        self.barrage = BarrageTracker()
        self.follow_up = FollowUpTracker()
        sub = self.subweapon
        mark_type = getattr(sub, "mark_type", None)
        self.mark = (MarkTracker(mark_type, sub.mark_cap)
                     if mark_type in ("aggression", "turtle") else None)
        self.lock = None            # target kept until it dies (focus, heat-seeking)
        self.immortal_cycle = None  # Immortality: can't die during this Cycle
        self.save_me_ready = True   # Save Me! (enemies): once a battle
        # The World's Time: can't be revived, for the rest of the run.
        self.no_revive = getattr(character, "no_revive", False)
        cut = getattr(enemy, "skill_every_cut", 0) if enemy is not None else 0
        self.skill_timer = (SkillClock(enemy.skill_clock, sooner=cut)
                            if getattr(enemy, "skill_clock", None)
                            else EnemySkillTimer(every=ENEMY_SKILL_EVERY - cut))
        self.skill_turn = False     # enemies: this turn uses the skill
        self.poison = []            # [(amount, source uid)] - one tick each
        self.stunned = 0
        self.skill_chain = (None, 0)   # (skill name, uses in a row) - Spinning Strike
        self.unarmored = False         # Unarmored: PDEF 0 until Cycle End
        self.disoriented = False       # Disoriented: deals 50% damage until Cycle End
        self.disoriented_until = 0     # Ten: until this Cycle's end instead
        # By an Aggro skill: at least until its taunted turn is over.
        self.taunt_disoriented = self.taunt_sluggish = False
        self.slowed = False            # Slowness: -50 EVA until Cycle End
        self.barrierless = False       # Barrierless: MDEF 0 until Cycle End
        self.bleed = 0                 # Bleed pool (damage x %), ticks at Turn Start
        self.bleeder = None            # who last made it bleed
        self.holy = None               # Holy Sword State: the (leveled) skill
        self.holy_until = 0            # its last Cycle
        self.hps = 0                   # Heaven-Pierce-Stance (Pierce the Heavens)
        self.buffs = {}                # Quickening...: skill name -> (stats, last Cycle)
        # Stun immunity: after a stunned turn, it can't be stunned again for
        # the next Cycle (no perma stuns). The first Cycle it can be again.
        self.stun_free_from = 0
        self.aggro_on = None        # uid of the unit whose Aggro it's under
        self.aggro_turns = 0
        self.forced = None          # this turn's Aggro target
        self.parry = None           # Parry Stance: the Parry skill used
        self.provoking = None       # Provoking Stance: the Provoking Cry used
        self.stealth_until = 0      # Stealth: its last Cycle
        self.stealth_attacks = 0    # attacks left before it's lost (0 = no Stealth)
        self.on_extra_attack = False
        self.wary = True            # notices burning ground this turn
        self.blessed = False        # healed at the next Cycle Start
        self.sanctified = None      # the debuffs it had when Sanctified (a set), or None
        self.wind_barrier = None    # Barrier: Wind Barrier around this unit
        self.charge = None          # Primordial Launcher: (skill, last Cycle)
        self.concussed = False      # Concussion: until Cycle End (Battle.concuss)
        self.waterlogged = False    # Waterlogged: a blocked push hurts, until Cycle End
        self.sluggish = False       # Sluggish: half Movement (only from a stormcloud)
        self.windswept = 0          # Windswept: Cycle Ends left (wind damage: skill +1 turn)
        self.scorched = 0           # Scorch: of its own turns left (fire damage +25%)
        self.earth_marked = 0       # Earth affinity: +% damage taken while Staggered
        self.armor_broken = 0       # PDEF lost to Armor Break (a debuff)
        self.shattered = 0          # MDEF lost to Shatter (a debuff)
        self.breaks = []            # [(stat, amount, source uid, last cycle)] - off at its Cycle End
        self.moved_by_choice = False
        self.conduit_stacks = []     # Conduit: [(PATK, last Cycle)] - stack, no refresh
        self.killed_next_to = False
        self.fled = False                 # ran away (Mimic): out, but not killed

    # --- who is this --------------------------------------------------
    @property
    def alive(self):
        return self.hp > 0

    @property
    def is_golem(self):
        return isinstance(self.character, Golem)

    @property
    def is_character(self):
        return self.character is not None

    @property
    def strategy(self):
        if self.enemy is not None:
            return self.enemy.strategy
        if self.character.implicit_total("bloodthirst"):
            return "aggressive"                 # Bloodthirst locks it
        return self.character.strategy or DEFAULT_STRATEGY

    @property
    def weapon(self):
        return self.character.equipment.get("weapon") if self.character else None

    @property
    def subweapon(self):
        return self.character.equipment.get("subweapon") if self.character else None

    @property
    def weapon_type(self):
        """The type it fights as (a tome: the mimicked type)."""
        return self.character.weapon_type() if self.character else None

    @property
    def own_weapon_type(self):
        """The weapon's own type ("tome" stays "tome")."""
        return self.weapon.weapon_type if self.weapon is not None else None

    @property
    def facing(self):
        return PARTY_FACING if self.side == ALLY else ENEMY_FACING

    def stats(self, weapon=None):
        """Battle stats. weapon: attack with another weapon's ATK (a dagger's
        Follow Up). Earth affinity's mark shows as damage_taken (%).
        Shared until something changes them: copy before changing."""
        c = self.character                    # (called hundreds of thousands of times a run)
        if c is None:
            key = None
        else:
            mark, battle = self.mark, self._battle
            key = (id(weapon) if weapon is not None and weapon is not self.weapon else None,
                   mark.stacks if mark else 0,
                   self.in_proper_position() if self.proper_position else 0,
                   self.wall_cover() if battle is not None and battle.wall_tiles else NO_COVER,
                   getattr(c, "bloodthirst_stacks", 0), c.divine_form_floor)
        found = self._stats.get(key)
        if found is None:
            found = self._stats[key] = self.work_out_stats(weapon)
        return found

    def in_proper_position(self):
        """Proper Position's % while no enemy is beside it, else 0."""
        if not self.proper_position:
            return 0
        battle = self._battle
        if battle is None or any(is_beside(self.tile, o.tile) for o in battle.opponents(self)):
            return 0
        return self.proper_position

    def wall_cover(self):
        """(+% PDEF, +% MDEF), Global, from its side's Earth Walls it stands
        near; two walls don't add up."""
        battle = self._battle
        if battle is None or not battle.wall_tiles:
            return 0, 0
        walls = [w.skill for w in battle.walls.values() if w.caster.side == self.side
                 and any(is_near(self.tile, t) for t in w.tiles)]
        return (max([w.wall_pdef for w in walls] or [0]),
                max([w.wall_mdef for w in walls] or [0]))

    def work_out_stats(self, weapon=None):
        if self.character is not None:
            stacks = self.mark.stacks if self.mark else 0
            extra = {}
            battle = self._battle
            pct = self.in_proper_position()
            if pct:
                extra = {"physical_damage": pct, "magical_damage": pct}
            for stat, value in zip(("physical_defense", "magical_defense"), self.wall_cover()):
                if value:                     # Earth Wall: Global
                    extra[stat] = value
            pct = sum(b.get("global_defense_percent", 0) for b in self.active_buffs())
            if pct:                           # Taunt: Global
                for stat in ("physical_defense", "magical_defense"):
                    extra[stat] = extra.get(stat, 0) + pct
            pct = sum(b.get("bow_attack_percent", 0) for b in self.active_buffs())
            if pct:                           # Sharpshooter: the bow's own attack
                tag = getattr(self.weapon, "attack_tag", None) or ""
                for letter, stat in (("P", "physical_damage"), ("M", "magical_damage")):
                    if letter in tag:
                        extra[stat] = extra.get(stat, 0) + pct
            attrs = self.attr_buffs
            form = (battle is not None and self.character.divine_form_floor is not None
                    and self.character.divine_form_floor == battle.floor)
            if form:                       # Varusa's Divine Form: STR doubled
                attrs = dict(attrs)
                attrs["STR"] = attrs.get("STR", 0) + self.character.total_attributes().get("STR", 0)
            hero = battle.hero_power if battle is not None and self.side == ALLY else 0
            if hero:                       # Hero's Power (Fake): +N to all 6
                attrs = dict(attrs)
                for a in ATTRIBUTES:
                    attrs[a] = attrs.get(a, 0) + hero
            if weapon is not None and weapon is not self.weapon:
                stats = dict(self.character.sheet(stacks, attrs, attack_weapon=weapon,
                                                  extra_percent=extra))
            else:
                stats = dict(self.character.sheet(stacks, attrs, extra_percent=extra))
            if battle is not None and self.conduit_stacks:
                stats["physical_damage"] = stats.get("physical_damage", 0) + sum(
                    patk for patk, last in self.conduit_stacks if last >= battle.cycles)
        else:
            stats = dict(self.enemy.stats)
        for stat, value in self.stat_mods.items():
            stats[stat] = stats.get(stat, 0) + value
        for buff in self.active_buffs():
            for stat, value in buff.items():
                stats[stat] = stats.get(stat, 0) + value
        barrier = self.barrier()
        if barrier is not None and barrier.skill.barrier_movement:
            stats["movement"] = stats.get("movement", 0) + barrier.skill.barrier_movement
        field = self._battle
        if field is not None and field.storms:
            for stat, value in field.storm_buff(self.side).items():
                stats[stat] = stats.get(stat, 0) + value
        if field is not None and field.oceans:
            stats["movement"] = (stats.get("movement", 0)
                                 + field.ocean_value(self.side, "ocean_movement"))
        if self.character is not None:        # battle EVA (Stealth, Quickening) is capped too
            stats["evasion"] = min(stats.get("evasion", 0), stats["evasion_cap"],
                                   EVASION_HARD_CAP)
        for stat in ("physical_defense", "magical_defense"):
            stats[stat] = max(0, stats.get(stat, 0))
        if getattr(self, "unarmored", False):
            stats["physical_defense"] = 0
        if getattr(self, "slowed", False):
            stats["evasion"] = max(0, stats.get("evasion", 0) - SLOWNESS_EVA)
        if getattr(self, "barrierless", False):
            stats["magical_defense"] = 0
        holy = self.holy_state()
        if holy is not None and holy.holy_extra_attack:
            stats["extra_attack"] = stats.get("extra_attack", 0) + holy.holy_extra_attack
        if (self.character is not None and self._battle is not None
                and self.character.divine_form_floor == self.battle.floor):
            stats["heavy_hitter_times"] = 2   # Divine Form: Heavy Hitter twice
        if getattr(self, "earth_marked", 0):
            stats["damage_taken"] = stats.get("damage_taken", 0) + self.earth_marked
        return stats

    def fill_meter(self, points):
        """Add to the Extra Attack Meter; returns how many times it filled.
        Each fill is +1 Heaven-Pierce-Stance if Pierce the Heavens is
        unlocked (and its spear equipped), up to its max."""
        filled = self.meter.gain(points)
        if filled and self.character is not None:
            for skill in self.character.ready_skills():
                most = skill.stance_max
                if most:
                    self.hps = min(most, self.hps + filled)
                most = skill.favour_max
                if most:                      # Irene's Favour, at full HPS too
                    self.character.irene_favour = min(
                        most, self.character.irene_favour + filled * skill.favour_rate)
        return filled

    def total_attribute(self, attr):
        """The character's total of an attribute right now: points, gear and
        battle bonuses (Hero's Power, Divine Form's STR)."""
        battle = self._battle
        base = self.character.total_attributes().get(attr, 0)
        total = base + self.attr_buffs.get(attr, 0)
        if battle is not None:
            total += battle.hero_power if self.side == ALLY else 0
            if attr == "STR" and self.character.divine_form_floor == battle.floor:
                total += base
        return total

    def barrier(self):
        """The Wind Barrier around it, or None."""
        battle = self._battle
        mine = self._wind_barrier
        return mine if mine is not None and battle is not None and battle.cycles <= mine.until \
            else None

    def active_buffs(self):
        """The stats of every buff skill that's up (Quickening)."""
        battle = self._battle
        if battle is None:
            return []
        return [stats for stats, until in self.buffs.values() if battle.cycles <= until]

    @property
    def stealthed(self):
        return self.stealth_attacks > 0 and (self._battle is None
                                             or self._battle.cycles <= self.stealth_until)

    def barrage_floor(self):
        """Minimum Barrage: stacks it always has at least (0 = none). Every
        bow attack hits once anyway, so +1 makes it 2."""
        more = sum(s.min_barrage for s in self.character.ready_skills())
        return 1 + more if more else 0

    def barrage_stats(self):
        """The character's (gain, cap, save), plus Barrage Gain, Cap and Save
        buffs, plus what its Extra Attack gives (buffed Extra Attack counts).
        A "Max Barrage Gain" weapon still limits the total."""
        gain, cap, save = self.character.barrage()
        buffs = self.active_buffs()
        blessing = self.blessing()            # Optika's Divine Barrage
        if blessing:                          # triples only the bow's own Cap
            cap *= blessing.get("cap_multiplier", 1)
            buffs = list(buffs) + [blessing]
        cap += sum(stats.get("barrage_cap", 0) for stats in buffs)      # Sharpshooter
        save += sum(stats.get("barrage_save", 0) for stats in buffs)    # Arrow of Optika
        more = sum(stats.get("barrage_gain", 0) for stats in buffs)
        extra = extra_attack_barrage(self.stats().get("extra_attack", 0))
        more, cap, save = more + extra[0], cap + extra[1], save + extra[2]
        if more:
            gain = min([gain + more] + list(self.weapon.effects("max_barrage_gain")))
        return gain, cap, save

    def blessing(self):
        """Optika's Divine Barrage's effects while it has Basic Attacks left
        on this floor, else {}."""
        up = self.character.divine_barrage if self.character is not None else None
        battle = self._battle
        if up is None or battle is None or up[1] <= 0 or up[2] != battle.floor:
            return {}
        return up[0].blessing

    @property
    def soaring(self):
        """Soar: enemies and walls don't block its movement."""
        return bool(self.buffs) and self.has_buff("Soar")

    def has_buff(self, name):
        return (name in self.buffs and self._battle is not None
                and self.battle.cycles <= self.buffs[name][1])

    def holy_state(self):
        """The Holy Sword State's skill if it's up, else None."""
        if self._holy is None:
            return None
        battle = self._battle
        if battle is None:
            return None
        return self.holy if battle.cycles <= self.holy_until else None

    # --- range ----------------------------------------------------------
    def range_tiles(self, tile):
        """Tiles it can attack from `tile`: the weapon's range in every
        direction (it turns around)."""
        if self.character is None:
            reach = self.enemy.attack_range
        else:
            reach = UNARMED_RANGE if self.weapon is None else self.weapon.attack_range
        return tiles_around(reach or UNARMED_RANGE, tile)

    def heal_tiles(self, tile):
        """Healing reaches allies within the weapon's range in any
        direction, plus itself."""
        return self.range_tiles(tile) | {tile}

    # --- actions --------------------------------------------------------
    def basic_skill(self):
        """Bolt for a staff or a mage enemy, else None (the plain Basic Attack)."""
        if self.enemy is not None and self.enemy.casts_bolt:
            return SKILLS["Bolt"]
        if self.character is not None and self.character.basic_attack() == "Bolt":
            return self.character.leveled_skill("Bolt")
        return None

    def usable_skills(self):
        """Skills it can use right now (MP, weapon, element)."""
        memo = self._battle.memo if self._battle is not None else None
        if memo is None or self.character is None:
            return self.work_out_usable_skills()
        key = ("usable", self.uid, self.character.divine_barrage, self.holy_state(), self.mp)
        if key not in memo:
            memo[key] = self.work_out_usable_skills()
        return memo[key]

    def work_out_usable_skills(self):
        if self.enemy is not None:
            name = self.skill_timer.skill or self.enemy.skill
            if self.skill_turn and name in SKILLS:
                return [SKILLS[name]]     # enemies have no MP
            return []
        skills = []
        for skill in self.character.ready_skills():
            name = skill.name
            last, count = self.skill_chain                # as the next use in a row
            skill = skill.with_chain(count + 1 if last == name else 1)
            if skill.requires_holy and self.holy_state() is None:
                continue                  # only in Holy Sword State
            if skill.golem_percent and self.character.golem is not None:
                continue                  # one golem at a time
            if skill.requires_buff and not self.has_buff(skill.requires_buff):
                continue                  # only in Arrow of Optika State
            battle = getattr(self, "battle", None)
            if (skill.divine and battle is not None
                    and self.character.divine_used.get(name) == battle.floor):
                continue                  # Divine: once per floor
            if skill.favour_max:              # Spear Dance: 10+ Favour, free at 20
                if self.character.irene_favour < skill.favour_min:
                    continue
                if self.character.irene_favour >= skill.favour_max:
                    skill = skill.for_free()
            if self.mp >= self.character.skill_mp_cost(skill):
                if skill.barrage_power:       # Aimed Shot: stacks, Save and Gain
                    gain, cap, save = self.barrage_stats()
                    skill = skill.with_barrage_power(
                        min(self.barrage.now(self.barrage_floor()), cap), save, gain)
                if skill.rain_per_stacks:     # Arrow Rain: by Barrage stacks
                    skill = skill.with_rain(min(self.barrage.now(self.barrage_floor()),
                                                self.barrage_stats()[1]))
                    if skill.rain_hits < 1:
                        continue
                if skill.stance_max:          # Pierce the Heavens: by HPS, none = no use
                    if not self.hps:
                        continue
                    skill = skill.with_stance(self.hps)
                if skill.extra_attack_hits:   # Rapid Thrust: hits by Extra Attack
                    skill = skill.for_user(self.stats().get("extra_attack", 0),
                                           self.total_attribute("DEX"))
                skills.append(skill)
        return skills


# Slash Aura's debuffs (until Cycle End).
DISORIENTED_REDUCTION = 50   # Disoriented: deals 50% damage
SLOWNESS_EVA = 50            # Slowness: -50 EVA (points; the cap is 95)

# Guardian's Summon Holy Sword (an edge case): DRAFT numbers.
GUARDIAN_HOLY_LOW_ALLIES = 2   # at least this many allies at Low HP
GUARDIAN_HOLY_ENEMIES = 3      # and Slash Aura (with the state) catches this many

# Divine skills (Varusa's Divine Arts): when Aggressive / Focus spend them.
DIVINE_MIN_TARGETS = 5   # Aggressive outside the boss room: the Final Hit catches 5+
BLESSED_SHOTS = 2        # DRAFT: Aimed Shots to keep MP for after Optika's Divine Barrage
DIVINE_OVERKILL = 3      # DRAFT: "way overkill" = damage over 3x the HP it hits


GROUND_AVOID_CHANCE = 50    # % per turn that an enemy tries to get off burning tiles


class Ground(object):
    """A burning tile. The caster's stats and the skill are as they were at
    the cast, and it goes on if the caster dies."""

    def __init__(self, caster, skill, left, stats=None):
        self.caster = caster
        self.primordial = skill.primordial      # spreads, never runs out
        self.cast = skill
        self.skill = (skill.at_percent(skill.damage_percent // 2) if skill.primordial
                      else skill)
        self.left = left              # Cycles
        self.stats = dict(caster.stats()) if stats is None else stats

    def lasts(self):
        """Not worth a new Burning Ground on its tile yet."""
        return self.primordial or self.left >= 2


OCEAN_MIN_ACTIONS = 3         # DRAFT: Summon Ocean when the enemies' HP is over this
                              # many of the caster's best actions
# Water Ball: where the enemy on the center tile can be pushed.
SCATTER_STEPS = tuple((r, c) for r in (-1, 0, 1) for c in (-1, 0, 1) if r or c)


class Pool(object):
    """A Healing Pool's tile. The caster's stats and the skill are as they were
    at the cast, and it goes on if the caster dies."""

    def __init__(self, caster, skill):
        self.caster = caster
        self.skill = skill
        self.left = skill.pool_cycles         # Cycles
        self.stats = dict(caster.stats())


REVIVE_DAMAGE_CYCLES = 3
SANCTUARY_IN_DANGER = 2       # DRAFT: allies in danger to cast Clementis's Sanctuary
BLESSED_PERCENT = 5           # % of Max HP a Blessed ally heals at the next Cycle Start
# DRAFT, when to cast a Healing Pool: heals to expect from it for the ally on
# it, and for a hurt ally up to POOL_NEAR steps away.
POOL_HEALS = 3
POOL_HEALS_NEAR = 2
POOL_NEAR = 2


class Sanctuary(object):
    """Clementis's Sanctuary, with the Skill Level as at the cast."""

    def __init__(self, skill, until):
        self.skill = skill
        self.until = until            # its last Cycle
        self.saved = {}               # {uid: times it kept that ally alive}


class Storm(object):
    """Acva's Primordial Stormwinds: stats and Skill Level as at the cast."""

    def __init__(self, caster, skill, stats):
        self.caster = caster
        self.cast = skill
        self.stats = stats
        self.skill = skill.at_percent(skill.storm_percent)    # its strike
        self.skill.damage_type = "magical"


class Typhoon(object):
    """A wind mage's Typhoon after the cast: hits at Cycle Start, stats and
    Skill Level as at the cast. Up until the end of its last Cycle."""

    def __init__(self, caster, skill, cycle):
        self.caster = caster
        self.cast = self.skill = skill
        self.hits = 1                 # hits so far
        self.until = cycle + skill.typhoon_hits - 1      # last Cycle
        self.stats = dict(caster.stats())


class Aftershocks(object):
    """What's left of an Earthquake: stats and Skill Level as at the cast."""

    def __init__(self, caster, skill):
        self.caster = caster
        self.left = skill.aftershocks
        self.stats = dict(caster.stats())
        self.skill = skill.at_percent(skill.damage_percent * skill.aftershock_percent // 100)
        self.skill.landed_stagger = skill.landed_stagger * skill.aftershock_percent // 100
        self.skill.landed_disorient = False


class Ocean(object):
    """Summon Ocean: Skill Level as at the cast."""

    def __init__(self, caster, skill, cycle):
        self.caster = caster
        self.skill = skill
        self.until = cycle + skill.ocean_cycles - 1      # last Cycle


class Barrier(object):
    """Wind Barrier: the caster's stats and Skill Level are as at the cast."""

    def __init__(self, caster, skill, until):
        self.caster = caster
        self.skill = skill
        self.until = until            # last Cycle
        self.stats = dict(caster.stats())
        self.hit = copy.copy(skill)   # what it deals back
        self.hit.damage_type = "magical"
        self.hit.damage_percent = skill.barrier_percent


class Wall(object):
    """An Earth Wall. It stays if the caster dies."""

    def __init__(self, caster, skill, tiles, cycle):
        self.caster = caster
        self.skill = skill
        self.tiles = tuple(tiles)
        self.until = cycle + skill.wall_cycles - 1       # last Cycle


def _wall_spots():
    """Every 3 tiles in a row on the board, by their middle tile."""
    spots = {}
    for r in range(ROWS):
        for c in range(COLUMNS):
            for dr, dc in ((0, 1), (1, 0)):
                tiles = ((r - dr, c - dc), (r, c), (r + dr, c + dc))
                if _on_board(tiles[0]) and _on_board(tiles[2]):
                    spots.setdefault((r, c), []).append(tiles)
    return spots


_WALL_SPOTS = _wall_spots()
_CROSSED = {}                                 # kept: {(from, to): tiles between}


def _crossed(a, b):
    """The tiles a straight shot from a to b goes through, without a and b.
    Only touching a corner doesn't count."""
    found = _CROSSED.get((a, b))
    if found is None:
        found = set()
        dr, dc = b[0] - a[0], b[1] - a[1]
        for r in range(min(a[0], b[0]), max(a[0], b[0]) + 1):
            for c in range(min(a[1], b[1]), max(a[1], b[1]) + 1):
                sides = [dr * (2 * (c - a[1]) + j) - dc * (2 * (r - a[0]) + i)
                         for i in (-1, 1) for j in (-1, 1)]
                if min(sides) < 0 < max(sides) and (r, c) not in (a, b):
                    found.add((r, c))
        _CROSSED[(a, b)] = found
    return found


class Plan(object):
    """One possible action: what, from which tile, at whom."""

    def __init__(self, skill, tile, path, target=None, center=None, hits=(),
                 heal_target=None, aggro_targets=(), bonus=False, extra_tile=None,
                 wall=None):
        self.wall = wall              # Earth Wall's 3 tiles
        self.extra_tile = extra_tile  # Burning Ground from level 15: the 2nd tile
        self.bonus = bonus            # a bonus action: 2x MP, doesn't use the turn
        self.aggro_targets = list(aggro_targets)   # Taunt / Provoking Cry
        self.skill = skill            # None = plain Basic Attack
        self.tile = tile
        self.path = path
        self.target = target          # main target Unit
        self.center = center          # centered AOE (Gale)
        self.hits = list(hits)        # [(Unit, estimated damage)]
        self.walls = {}               # uid: Waterlogged's part of it (no CRIT)
        self.heal_target = heal_target

    @property
    def moves(self):
        return len(self.path)

    @property
    def is_basic(self):
        return self.skill is None or self.skill.category == BASIC_ATTACK

    def option(self):
        main = self.target if self.target is not None else (self.hits[0][0] if self.hits else None)
        hits = [(u.uid, u.hp, dmg) for u, dmg in self.hits]
        if main is not None:
            hits.sort(key=lambda h: h[0] != main.uid)
        return Option(self.skill.name if self.skill else "Basic Attack", hits,
                      column=main.tile[1] if main is not None else 0)

    @property
    def total_damage(self):
        return sum(d for _, d in self.hits)

    @property
    def kills(self):
        return sum(1 for u, d in self.hits if d >= u.hp)


class BattleResult(object):
    def __init__(self, winner, cycles, summary, allies, enemies_wiped=None, fled=()):
        self.winner = winner          # "ally", "enemy" or "stalemate"
        # Reward Counting: the battle counts for exp, gold and loot when the
        # enemies are wiped - a win, or both sides wiped at once.
        self.enemies_wiped = (winner == ALLY) if enemies_wiped is None else enemies_wiped
        self.reward_counting = self.enemies_wiped
        self.cycles = cycles
        self.summary = summary
        self.allies = allies          # {uid: (hp, mp)} after the battle
        self.fled = list(fled)        # Enemy objects that ran away: they give nothing


class Battle(object):
    memo = None       # while a unit decides: what's been worked out (remember())

    def __init__(self, allies, enemies, rng, floor=1, difficulty=1, fires=(), storms=(),
                 potions=None):
        """allies: [(Character, tile, hp, mp)] in turn order (hp/mp None =
        full; hp 0 = already dead: only Revival brings them in).
        enemies: [(Enemy, tile)]. rng: random.Random. floor and
        difficulty scale the stall damage. potions: the party's Inventory
        (its potions get used up), or None."""
        self.rng = rng
        self.potions = potions
        self.potions_used = {}                # {kind: how many}
        self.blocks = {}                      # uid: times it Blocked
        self.floor = floor
        self.difficulty = difficulty
        self.real_hits = 0            # damage events, stall damage excluded
        self.storms = []              # Acva's Primordial Stormwinds
        self.oceans = {}              # caster uid -> Ocean (Summon Ocean)
        self.quakes = []              # Aftershocks still to come (Earthquake)
        self.walls = {}               # caster uid -> Wall (Earth Wall)
        self.wall_tiles = frozenset() # every wall's tiles
        self.area_center = None       # center tile of the area being cast or planned
        self.units = []
        for character, tile, hp, mp in allies:
            self.units.append(Unit(character.name, ALLY, tile, character=character, hp=hp, mp=mp))
        names = {}
        for enemy, tile in enemies:
            names[enemy.name] = names.get(enemy.name, 0) + 1
            uid = "{} {}".format(enemy.name, names[enemy.name])
            self.units.append(Unit(uid, ENEMY, tile, enemy=enemy))
        for u in self.units:
            u.battle = self
        self.aoe_targets = 1          # targets of the AOE spell being worked out
        self.burn = BurnTracker()
        self.typhoons = {}            # caster uid -> Typhoon
        # Purify's repeats: (caster uid, target uid) -> [target, skill, first
        # Cycle, last Cycle] at whose ends it happens again
        self.purifies = {}
        self.evaded_by = []           # Provoking Stance users who evaded this attack
        self.provoked = None          # the last attack Provoking Stance answered
        self.grounds = {}             # Burning Ground: tile -> Ground
        self.sanctified = []          # units with Sanctified
        self.sanctuaries = {}         # caster uid -> Sanctuary (Clementis's Sanctuary)
        self.pools = {}               # Healing Pool: tile -> Pool
        self.pool_used = {}           # {(caster, ally): the Cycle its pools last healed them}
        for c in fires:               # Husna's Primordial Flame, level 20
            skill, stats, _ = c.primordial_fire
            caster = self.floor_caster(c)
            tile = (int(rng.random() * ROWS), int(rng.random() * COLUMNS))
            self.grounds[tile] = Ground(caster, skill, 0, stats)
        self.burner = {}              # unit uid -> who last dealt fire to it
        self.summary = BattleSummary()
        self.cycles = 0
        self.attack_serial = 0      # one per action: Vengeance Parry is once per attack
        self.hero_power = 0         # Hero's Power (Fake): this Cycle's roll, whole party
        self.boss_battle = any(getattr(e, "boss", False) for e, _ in enemies)
        self.vengeance_seen = set()
        self.presence_last = {}     # Lord's Presence: wearer uid -> last enemy stunned
        for c in storms:              # still up from an earlier battle of the floor
            self.start_storm(Storm(self.floor_caster(c), *c.primordial_storm[:2]))
        for u in list(self.units):    # golems summoned in earlier battles
            if u.alive and u.character is not None and u.character.golem is not None:
                self.place_golem(u)

    def place_golem(self, caster):
        """Put the caster's golem on the free tile nearest to it (the front one
        first). It acts after everyone already there, from the next Cycle."""
        taken = self.occupied()
        tile = min((t for t in _BESIDE if t not in taken),
                   key=lambda t: (abs(t[0] - caster.tile[0]) + abs(t[1] - caster.tile[1]), t))
        golem = caster.character.golem
        unit = Unit(golem.name, ALLY, tile, character=golem, hp=golem.hp, mp=golem.mp)
        unit.battle = self
        self.units.append(unit)
        return unit

    def golem_plan(self, unit):
        """Keo's Primordial Golem Summoning as soon as it can, unless one
        action can end this battle. Turtle never."""
        if unit.character is None or unit.strategy == "turtle":
            return None
        skill = next((s for s in unit.usable_skills() if s.golem_percent), None)
        if skill is None or any(p.kills >= len(self.opponents(unit)) for p in self.plans(unit)):
            return None
        return Plan(skill, unit.tile, [])

    def floor_caster(self, character):
        """The caster of something that lasts the floor, dead or alive."""
        caster = next((u for u in self.units if u.character is character), None)
        if caster is None:            # it died: the skill is still its own
            caster = Unit(character.name, ALLY, (-9, -9), character=character, hp=0, mp=0)
            caster.battle = self
        return caster

    # A new Cycle can end timed buffs, and Hero's Power is on everyone: both
    # make every unit's battle stats be worked out again.
    def _everyone(name):
        slot = "_" + name

        def put(self, value):
            if self.__dict__.get(slot) != value:
                self.__dict__[slot] = value
                for u in self.units:
                    u.stats_changed()
        return property(lambda self: self.__dict__[slot], put)

    cycles = _everyone("cycles")
    hero_power = _everyone("hero_power")
    del _everyone

    # --- queries --------------------------------------------------------
    def side(self, side):
        return [u for u in self.units if u.side == side and u.alive]

    def opponents(self, unit):
        return self.side(ENEMY if unit.side == ALLY else ALLY)

    def in_order(self, units):
        """Each of `units` once, in battle order: a full tie then always
        goes to the same one (the same seed gives the same battle)."""
        wanted = set(u.uid for u in units)
        return [u for u in self.units if u.uid in wanted]

    def friends(self, unit):
        return self.side(unit.side)

    def stall_damage(self):
        """The tiebreaker: every living unit takes the same true damage at
        once."""
        amount = STALL_DAMAGE * self.floor * self.difficulty
        for u in [u for u in self.units if u.alive]:
            hit = amount
            if u.enemy is not None and u.enemy.final_boss:
                hit = min(amount, u.hp - 1)     # no stalling the last boss to death
            if hit > 0:
                self.damage(None, u, hit, STALL_SOURCE)

    def winner(self):
        # A party wipe is a loss even if the enemies fell at the same time.
        if not self.side(ALLY):
            return ENEMY
        if not self.side(ENEMY):
            return ALLY
        return None

    def unit_at(self, tile):
        for u in self.units:
            if u.alive and u.tile == tile:
                return u
        return None

    def occupied(self, exclude=None):
        """Tiles nobody else can be moved to: units and Earth Walls."""
        return set(u.tile for u in self.units if u.alive and u is not exclude) | self.wall_tiles

    def reachable(self, unit, soaring=None):
        """{stop tile: path} within the movement left. Allies can be
        passed through but not stopped on; opponents block - unless the
        unit is Soaring (passes over them, still can't stop on them)."""
        soaring = unit.soaring if soaring is None else soaring
        opponents = set(u.tile for u in self.opponents(unit))
        routes = _routes(unit.tile, frozenset() if soaring
                         else frozenset(opponents | self.wall_tiles), unit.movement.left)
        friends = set(u.tile for u in self.friends(unit) if u is not unit)
        shut = friends | opponents | self.wall_tiles
        return dict((t, path) for t, path in routes.items() if t not in shut)

    def walk_distances(self, goals, mover_side, soaring=False):
        """{tile: steps to the nearest goal tile} for units of mover_side
        (the other side's units block, unless Soaring). A tile that can't get there is
        missing."""
        goals = [g for g in goals if g not in self.wall_tiles]
        if soaring:
            return _steps_to(goals, ())
        return _steps_to(goals, self.wall_tiles | set(
            u.tile for u in self.units if u.alive and u.side != mover_side
            and u.tile not in goals))

    def nearest_enemy_distance(self, unit, tile):
        opp = self.opponents(unit)
        if not opp:
            return 0
        return min(abs(tile[0] - o.tile[0]) + abs(tile[1] - o.tile[1]) for o in opp)

    # --- damage estimates and hits -----------------------------------
    def remember(self, name, attacker, defender, skill, more, work_out):
        """work_out(), once per decision for everything a hit's damage depends
        on (`more`: what else it does). A character weighs every attack from
        every tile it can get to, and where it stands rarely changes the
        damage. New things a hit depends on during a decision (not on a
        Unit's stats) go in this key: see DESIGN_NOTES, "Decision memo"."""
        memo = self.memo
        if memo is None:
            return work_out()
        stats, dstats = attacker.stats(), defender.stats()
        backstab = beside = center = aoe = percent = None
        if skill is None:
            backstab = self.is_backstab(attacker, defender)
        else:
            percent = skill.damage_percent
            if skill.backstab_percent:
                backstab = self.is_backstab(attacker, defender)
            if skill.front_bonus_percent:
                beside = is_beside(attacker.tile, defender.tile)
            if skill.center_percent:
                center = defender.tile == self.area_center
            if skill.element == "wind":
                aoe = self.aoe_targets
        c = attacker.character
        key = (name, attacker.uid, defender.uid, id(stats), id(dstats), id(skill), percent,
               backstab, beside, center, aoe, c.divine_barrage if c is not None else None, more)
        found = memo.get(key)
        if found is None:                     # (kept with it: ids stay unique)
            found = memo[key] = (work_out(), stats, dstats, skill)
        return found[0]

    def hit_amount(self, attacker, defender, skill, crit_pct=None, weapon=None,
                   damage_boost=0):
        """Total damage of one hit (every tick, before evasion). An estimate:
        spends no MP (Conduit-Booster)."""
        if self.memo is None or weapon is not None:
            return self.work_out_hit(attacker, defender, skill, crit_pct, weapon, damage_boost)
        return self.remember("hit", attacker, defender, skill, (crit_pct, damage_boost),
                             lambda: self.work_out_hit(attacker, defender, skill, crit_pct,
                                                       None, damage_boost))

    def work_out_hit(self, attacker, defender, skill, crit_pct, weapon, damage_boost):
        self.estimating = True
        try:
            return (sum(self.hit_ticks(attacker, defender, skill, crit_pct, weapon,
                                       damage_boost)) + self.holy_true_damage(attacker))
        finally:
            self.estimating = False

    def holy_true_damage(self, attacker):
        """Holy Sword State at level 20: the X% PATK True Damage strike()
        adds to every hit (0 if none)."""
        holy = attacker.holy_state() if attacker is not None and attacker.character else None
        if holy is None or not holy.holy_true_percent:
            return 0
        return true_damage(attacker.stats().get("physical_damage", 0)
                           * holy.holy_true_percent // 100)

    def is_fire(self, attacker, skill):
        """Is this attack fire damage?"""
        if skill is not None and skill.fire_damage:
            return True                       # True Meteor
        if attacker.enemy is not None:
            return (getattr(skill, "element", None) or attacker.enemy.element) == "fire"
        return attacker.character.attack_element(skill) == "fire"

    def burn_percent(self, attacker, skill):
        """% of this fire damage that Burns: the highest of the usual 20, 25
        with Fire affinity, and the skill's own (Fireball from level 5: 25)."""
        pct = (BURN_AFFINITY_PERCENT if attacker.character is not None
               and attacker.character.perk_flag("fire_affinity") else BURN_PERCENT)
        return max(pct, skill.burn_rate if skill is not None else 0)

    def burn_estimate(self, unit, victim, skill, dealt):
        """Burn this hit would add to the victim's next tick, for ranking
        plans (never for kills). 0 if the hit kills or isn't fire."""
        if (unit.character is None or dealt <= 0 or dealt >= victim.hp
                or not self.is_fire(unit, skill)):
            return 0
        mdef = victim.stats().get("magical_defense", 0)
        now = SCORCH_PERCENT if victim.scorched else 0
        then = SCORCH_PERCENT if now or (skill is not None and skill.scorch) else 0
        return (self.burn.tick(victim.uid, mdef, then, dealt, self.burn_percent(unit, skill))
                - self.burn.tick(victim.uid, mdef, now))

    def hit_ticks(self, attacker, defender, skill, crit_pct=None, weapon=None,
                  damage_boost=0, echo=True):
        """The ticks of one hit after defense: [main, Bonus Damage...].
        skill None = plain Basic Attack; weapon overrides the weapon (the
        dagger's Follow Up)."""
        dstats = defender.stats()
        if defender.scorched and self.is_fire(attacker, skill):
            dstats = dict(dstats, damage_taken=dstats.get("damage_taken", 0) + SCORCH_PERCENT)
        if attacker.enemy is not None:
            enemy = attacker.enemy
            stats = attacker.stats()
            damage_boost += getattr(enemy, "damage_bonus", 0)   # Floor Trials
            if skill is not None and skill.damage_type is not None:
                boost = 0 if skill.category == BASIC_ATTACK else getattr(
                    enemy, "skill_damage_bonus", 0)           # Trials: not a mage's Bolt
                return skill_ticks(skill, stats, dstats, None, crit_damage_percent=crit_pct,
                                   skill_boost=boost,
                                   damage_boost=damage_boost)
            return hit_ticks(stats, dstats, enemy.damage_type, crit_damage_percent=crit_pct,
                             damage_boost=damage_boost)
        weapon = weapon or attacker.weapon
        stats = attacker.stats(weapon)
        if weapon is attacker.weapon and not getattr(self, "estimating", False):
            boost = self.conduit_booster(attacker, stats)
            if boost:                      # this hit only
                stats = dict(stats, heavy_hitter_bonus=stats.get("heavy_hitter_bonus", 0) + boost)
        blessing = attacker.blessing()
        if blessing.get("ignore_def"):        # Optika's Divine Barrage, level 5
            dstats = dict(dstats, physical_defense=min(0, dstats.get("physical_defense", 0)),
                          magical_defense=min(0, dstats.get("magical_defense", 0)))
        # Backstab: Basic Attacks only (Assassinate has its own Bonus Damage).
        backstab = self.backstab_bonus(attacker, defender, stats) if skill is None else 0
        if (skill is not None and skill.backstab_percent
                and self.is_backstab(attacker, defender)):
            backstab = stats.get("physical_damage", 0) * skill.backstab_percent // 100
        if skill is not None and skill.true_conversion:
            dstats = dict(dstats, physical_defense=0, magical_defense=0)   # True Damage
        if skill is not None:
            if skill.armor_break and getattr(self, "estimating", False):
                # Sunder's own Armor Break lands before the hit: count it.
                dstats = dict(dstats, physical_defense=max(
                    0, dstats.get("physical_defense", 0) - skill.armor_break))
            if skill.before_shatter and getattr(self, "estimating", False):
                dstats = dict(dstats, magical_defense=
                              dstats.get("magical_defense", 0) - skill.before_shatter)
            if skill.defense_ignore_percent and not skill.strikes:
                d = dstats.get("physical_defense", 0)       # after Armor Break
                dstats = dict(dstats, physical_defense=d - d * skill.defense_ignore_percent // 100)
            if skill.magic_defense_ignore_percent:
                d = dstats.get("magical_defense", 0)        # Aimed Shot, M bow
                dstats = dict(dstats, magical_defense=d - d
                              * int(skill.magic_defense_ignore_percent * 10) // 1000)
            holy = attacker.holy_state()
            if holy is not None and holy.holy_ignore_pdef and skill.category != BASIC_ATTACK:
                d = dstats.get("physical_defense", 0)       # Holy Sword: skills ignore 50%
                dstats = dict(dstats, physical_defense=d - d * holy.holy_ignore_pdef // 100)
            percent = None
            if (skill.front_bonus_percent and skill.damage_percent is not None
                    and abs(attacker.tile[0] - defender.tile[0])
                    + abs(attacker.tile[1] - defender.tile[1]) == 1):
                # Slam: the enemy directly in front (an AOE's only tile next
                # to the user) takes more.
                percent = (percent or skill.damage_percent) + skill.front_bonus_percent
            if skill.center_percent and defender.tile == self.area_center:
                percent = (percent or skill.damage_percent) * (100 + skill.center_percent) // 100
            skill_boost = attacker.character.perk_total("innate_damage_percent") \
                if is_innate(skill, attacker.weapon) else 0      # Magic User: innate spells +30%
            if defender.scorched:
                skill_boost += skill.scorched_damage     # Fireball
            if defender.waterlogged or skill.waterlogged_before:
                skill_boost += skill.waterlogged_damage  # Push
            skill_boost += skill.damage_boost            # Rock Barrage
            if skill.no_movement_damage and self.movement_left(defender) <= 0:
                skill_boost += skill.no_movement_damage  # Shake
            if defender.stunned:
                skill_boost += skill.stunned_damage
            if defender.windswept or skill.on_windswept:
                skill_boost += skill.windswept_damage    # Wind Blades
            if (self.oceans and skill.category == SPELL and skill.element == "water"
                   and skill.name != WATERLOGGED_HIT.name):
                skill_boost += self.ocean_value(attacker.side, "ocean_spell_damage")
            skill_boost += gear_skill_boost(skill, stats)    # +% Arts / Spell damage mods
            if (skill.category == SPELL and skill.element == "wind" and self.aoe_targets > 1
                    and attacker.character.perk_flag("wind_affinity")):
                damage_boost += WIND_AFFINITY_PERCENT * self.aoe_targets
            ticks = skill_ticks(skill, stats, dstats, weapon, crit_damage_percent=crit_pct,
                                percent=percent, bonus_damage=backstab,
                                skill_boost=skill_boost, damage_boost=damage_boost)
            if skill.bonus_percent and ticks[0] > 0:     # Meteor, level 20
                ticks.append(bonus_tick(total_attack(stats, skill.damage_type)
                                        * skill.bonus_percent // 100, stats, dstats,
                                        skill.damage_type, weapon, damage_boost))
        else:
            dtype = getattr(weapon, "damage_type", None) or "physical"
            kinds = ("physical", "magical") if dtype == "both" else (dtype,)
            ticks = []                     # "both" (Sama's Bow): 2 full ticks
            for kind in kinds:
                ticks += hit_ticks(stats, dstats, kind, weapon, crit_damage_percent=crit_pct,
                                   bonus_damage=backstab if kind == "physical" else 0,
                                   damage_boost=damage_boost)
        element = attacker.character.attack_element(skill)
        if weapon is attacker.weapon:
            elven = elven_bonus_damage(stats, dstats, weapon, element)
            if elven:
                ticks.append(elven)
        holy = self.holy_bonus_tick(attacker, stats, dstats, weapon, damage_boost)
        if holy:
            ticks.append(holy)
        if echo and skill is None and blessing.get("echo"):
            ticks = ticks + ticks             # level 20: again as Bonus Damage
        return ticks

    # --- Backstab and Stealth ---------------------------------------------
    def is_backstab(self, attacker, target):
        """Is the attacker (with the Backstab perk) in Backstab position:
        the row right behind the target (the side its back faces), or in
        Stealth. Backstab itself only adds to Basic Attacks; Assassinate
        checks this too."""
        if attacker.character is None or not attacker.character.class_flag("backstab"):
            return False
        if attacker.stealthed:
            return True
        return attacker.tile[0] == target.tile[0] - target.facing

    def backstab_bonus(self, attacker, target, stats):
        """Backstab's Bonus Damage: 300% PATK (weapon ATK included). Its own
        tick; it doesn't crit (the main hit does)."""
        if not self.is_backstab(attacker, target):
            return 0
        return stats.get("physical_damage", 0) * BACKSTAB_PERCENT // 100

    def crit_rate(self, attacker, target, skill=None):
        """% CRIT of this hit: the stat, the skill's own bonus (Sunder), and
        Hidden Blade's +50% on an attack that triggers Backstab (a Basic
        Attack, or Assassinate)."""
        if skill is not None and getattr(skill, "always_crit", False):
            return 100
        rate = attacker.stats().get("crit_rate", 0) + (getattr(skill, "crit_rate_bonus", 0)
                                                       if skill else 0)
        backstab_attack = skill is None or bool(skill.backstab_percent)
        if (attacker.character is not None and backstab_attack
                and self.is_backstab(attacker, target)):
            if skill is not None and skill.backstab_crits:
                return 100
            c = attacker.character.class_info()
            rate += c.backstab_crit(attacker.character.class_rank())
        return rate * (getattr(skill, "crit_rate_multiplier", 1) if skill else 1)

    def roll_crit(self, attacker, target, skill=None):
        """CRIT DMG if the hit crits, else None."""
        rate = self.crit_rate(attacker, target, skill)
        return self.crit_damage_on(attacker, target, skill) if is_crit(rate, self.rng) else None

    def crit_damage_on(self, attacker, target, skill=None, average=False):
        """CRIT DMG of this hit: the stat, + Rapid Thrust's on a Bleeding
        target. average (estimates): a target that isn't Bleeding yet starts
        to after the skill's 1st hit, so the later hits count."""
        damage = attacker.stats().get("crit_damage", 0)
        more = skill.bleeding_crit_damage if skill is not None else 0
        if more and target.bleed:
            damage += more
        elif more and average and skill.bleed_percent and skill.hit_count > 1:
            damage += more * (skill.hit_count - 1) // skill.hit_count
        return damage

    def crit_ratio(self, unit, victim, skill, tile=None):
        """Average damage / no-crit damage of this hit, for ranking plans:
        no crit + CRIT chance x what a crit adds (2026-12-21). 1 without
        positive CRIT DMG (enemies never crit). Kills never count on it."""
        if unit.character is None or victim is None:
            return 1.0
        if skill is not None and skill.always_crit:
            return 1.0                        # its estimate has the crits already
        cd = self.crit_damage_on(unit, victim, skill, average=True)
        if cd <= 0:
            return 1.0
        home = unit.tile
        if tile is not None:
            unit.tile = tile                  # Backstab depends on where it stands
        try:
            rate = min(100, max(0, self.crit_rate(unit, victim, skill)))
            if rate <= 0:
                return 1.0
            if skill is not None and skill.dance:
                base = self.dance_estimate(unit, victim, skill)
                crit = self.dance_estimate(unit, victim, skill, cd)
            elif skill is not None and skill.rain_hits:
                base = self.rain_estimate(unit, victim, skill)
                crit = self.rain_estimate(unit, victim, skill, cd)
            elif skill is not None and skill.hit_count:
                base = self.rolled_hits_estimate(unit, victim, skill)
                crit = self.rolled_hits_estimate(unit, victim, skill, cd)
            elif skill is not None and skill.repeat_divisor:
                base = self.cyclone_estimate(unit, victim, skill, 2)
                crit = self.cyclone_estimate(unit, victim, skill, 2, cd)
            elif skill is not None and skill.strikes:
                base = self.multi_strike_estimate(unit, victim, skill)
                crit = self._multi_strike_estimate(unit, victim, skill, cd)
            else:
                base = self.hit_amount(unit, victim, skill)
                crit = self.hit_amount(unit, victim, skill, crit_pct=cd)
        finally:
            unit.tile = home
        if base <= 0:
            return 1.0
        return (base + (crit - base) * rate / 100.0) / base

    def ranking_damage(self, unit, plan):
        """A plan's damage for ranking: every hit at its average with crits."""
        total = 0
        for v, d in plan.hits:
            wall = plan.walls.get(v.uid, 0)
            average = (d - wall) * self.crit_ratio(unit, v, plan.skill, plan.tile) + wall
            total += (average + self.burn_estimate(unit, v, plan.skill, int(average))
                      + self.typhoon_estimate(v, plan.skill, average))
        return total + self.ground_estimate(unit, plan)

    # --- Clementis's Sanctuary (party only) -------------------------------
    def sanctuary_ticks(self):
        """Cycle Start: removes debuffs, then heals every ally (no golems)."""
        self.sanctuaries = dict((uid, s) for uid, s in self.sanctuaries.items()
                                if self.cycles <= s.until)
        for sanctuary in self.sanctuaries.values():
            for u in self.side(ALLY):
                if u.is_golem:
                    continue
                if sanctuary.skill.sanctuary_cleanse:
                    self.purify(u)
                u.hp = min(u.max_hp, u.hp + u.max_hp * sanctuary.skill.sanctuary_heal // 100)

    def sanctuary_save(self, unit):
        """An ally at 0 HP heals instead of dying. True if it did."""
        if unit.side != ALLY or unit.is_golem or unit.max_hp <= 0:
            return False
        for sanctuary in self.sanctuaries.values():
            skill = sanctuary.skill
            used = sanctuary.saved.get(unit.uid, 0)
            if self.cycles <= sanctuary.until and used < skill.sanctuary_saves:
                sanctuary.saved[unit.uid] = used + 1
                unit.hp = max(1, unit.max_hp * skill.sanctuary_life // 100)
                if skill.sanctuary_mp:
                    unit.mp = unit.max_mp
                return True
        return False

    def sanctuary_revive(self, caster):
        """On the cast, each dead ally uses one of its saves to come back:
        where it fell (from an earlier battle: its formation tile), or on the
        nearest free tile."""
        for u in self.can_revive(caster):
            taken = self.occupied()
            free = [(r, c) for r in range(ROWS) for c in range(COLUMNS) if (r, c) not in taken]
            if not free:
                return
            tile = min(free, key=lambda t: (abs(t[0] - u.tile[0]) + abs(t[1] - u.tile[1]),
                                            -t[0], t[1]))
            self.bring_back(u, tile)
            self.sanctuary_save(u)

    def sanctuary_plan(self, unit):
        """Support and Guardian, once per floor: when allies are in danger (at
        Low HP, dead, or an enemy can kill them in one hit) - 1 in the boss room,
        SANCTUARY_IN_DANGER elsewhere - and the battle will last."""
        skill = next((s for s in unit.usable_skills() if s.sanctuary_cycles), None)
        if skill is None or self.sanctuaries:
            return None
        opponents = self.opponents(unit)
        danger = [u for u in self.friends(unit) if not u.is_golem and (
            is_low_hp(u.hp, u.max_hp)
            or any(self.hit_amount(o, u, None) >= u.hp for o in opponents))]
        if len(danger) + len(self.can_revive(unit)) < (1 if self.boss_battle else SANCTUARY_IN_DANGER):
            return None
        best = max([sum(min(d, v.hp) for v, d in p.hits) for p in self.plans(unit)] or [0])
        if sum(o.hp for o in opponents) <= OCEAN_MIN_ACTIONS * best:
            return None
        return Plan(skill, unit.tile, [])

    # --- Revival ----------------------------------------------------------
    def give_sanctified(self, unit):
        unit.sanctified = set(self.debuffs(unit))
        if unit not in self.sanctified:
            self.sanctified.append(unit)

    def sanctify(self):
        """Sanctified: the first debuff a unit takes goes away at once, and
        Sanctified with it (of several at once: the Stun, else one of them)."""
        for unit in list(self.sanctified):
            now = [name for name in self.debuffs(unit) if name in CURABLE]
            unit.sanctified &= set(now)       # an old one ended
            new = [name for name in now if name not in unit.sanctified]
            if new and unit.alive:
                self.cure(unit, new[0])       # (debuffs() lists Stun first)
            if new or not unit.alive:
                unit.sanctified = None
                self.sanctified.remove(unit)

    def can_revive(self, unit):
        """Dead allies that can come back: no golems, nor The World's Time."""
        return [u for u in self.units if u.side == unit.side and not u.alive
                and not u.is_golem and not u.no_revive and u.max_hp > 0]

    def bring_back(self, unit, tile):
        """A dead unit on `tile` again, without the buffs and debuffs it died
        with; the caller sets its HP. It acts from the next Cycle on."""
        for name in CURABLE:
            self.cure(unit, name)
        unit.buffs, unit.holy, unit.parry, unit.charge = {}, None, None, None
        unit.provoking = None
        unit.wind_barrier, unit.lock, unit.blessed = None, None, False
        unit.stealth_attacks = 0
        for o in self.units:                  # Aggro on it is over
            if o.aggro_on == unit.uid:
                o.aggro_on, o.aggro_turns = None, 0
        unit.tile = tile
        unit.movement.left = 0
        unit.stats_changed()

    def revive(self, caster, unit, skill, tile):
        """Revival: the dead ally comes back on `tile`."""
        self.bring_back(unit, tile)
        unit.hp = max(1, min(unit.max_hp, caster.character.heal_amount(
            skill, caster.stats(), unit.max_hp)))
        unit.stats_changed()
        if skill.heal_blesses:
            unit.blessed = True
        if skill.heal_sanctifies:
            self.give_sanctified(unit)
        if skill.revive_damage:
            unit.buffs[skill.name] = ({"damage_bonus": skill.revive_damage},
                                      self.cycles + REVIVE_DAMAGE_CYCLES)

    def revive_plan(self, unit):
        """Revival on the first dead ally in party order, on the free tile the
        farthest from the enemies, with the fewest steps."""
        skill = next((s for s in unit.usable_skills() if s.revives), None)
        dead = self.can_revive(unit) if skill is not None else []
        if not dead:
            return None
        burning = self.burning_for(unit) if self.grounds else ()
        taken = self.occupied(exclude=unit)
        plans = [Plan(skill, tile, path, heal_target=dead[0], center=spot)
                 for tile, path in self.reachable(unit).items()
                 for spot in unit.heal_tiles(tile)
                 if spot != tile and spot not in taken and spot not in burning]
        if not plans:
            return None
        return min(plans, key=lambda p: (-self.nearest_enemy_distance(unit, p.center), p.moves,
                                         -p.tile[1], p.tile, p.center))

    # --- Healing Pool -----------------------------------------------------
    def set_pool(self, unit, skill, tile):
        tiles = [tile]
        if skill.pool_extra:
            beside = [t for t in _neighbours(tile) if t not in self.wall_tiles]
            if beside:
                tiles.append(self.rng.choice(beside))
        for t in tiles:
            self.pools[t] = Pool(unit, skill)
        for t in tiles:
            standing = self.unit_at(t)
            if standing is not None:
                self.pool_heal(standing)

    def pool_waits(self, unit, tile):
        """Would the pool on this tile heal the unit now?"""
        pool = self.pools.get(tile)
        return (pool is not None and unit.alive and unit.side == pool.caster.side
                and not unit.is_golem
                and self.pool_used.get((pool.caster.uid, unit.uid)) != self.cycles)

    def pool_heal(self, unit):
        """The unit stands on a pool or walks over it: once per Cycle for all
        of one caster's pools (another caster's can heal it too)."""
        if self.pool_waits(unit, unit.tile):
            pool = self.pools[unit.tile]
            self.pool_used[pool.caster.uid, unit.uid] = self.cycles
            self.heal_unit(pool.caster, unit, pool.skill, stats=pool.stats)

    def pool_ticks(self):
        """Cycle Start: Blessed allies heal, then every pool heals the ally
        standing on it and its time ticks down."""
        for u in self.units:
            if u.blessed and u.alive:
                u.blessed = False
                u.hp = min(u.max_hp, u.hp + u.max_hp * BLESSED_PERCENT // 100)
        for tile in sorted(self.pools):
            standing = self.unit_at(tile)
            if standing is not None:
                self.pool_heal(standing)
            self.pools[tile].left -= 1
            if self.pools[tile].left <= 0:
                del self.pools[tile]

    def pools_wanted(self, unit):
        """Pools a hurt unit would use: it's missing all they heal, or at Low HP."""
        found = []
        for tile, pool in sorted(self.pools.items()):
            if self.pool_waits(unit, tile) and unit.hp < unit.max_hp and (
                    tile not in self.burning_for(unit)):
                heals = pool.caster.character.heal_amount(pool.skill, pool.stats, unit.max_hp)
                if unit.max_hp - unit.hp >= heals or is_low_hp(unit.hp, unit.max_hp):
                    found.append(tile)
        return found

    def pool_way(self, unit, end, steps):
        """The shortest path to `end` over a pool it wants, at most this many
        steps, or None."""
        blocked = frozenset() if unit.soaring else frozenset(
            set(o.tile for o in self.opponents(unit)) | self.wall_tiles)
        ways = []
        here = _routes(unit.tile, blocked, steps)
        for tile in self.pools_wanted(unit):
            if tile in here and end in _routes(tile, blocked, steps):
                way = list(here[tile]) + list(_routes(tile, blocked, steps)[end])
                if way and len(way) <= steps:
                    ways.append(way)
        return min(ways, key=len) if ways else None

    def pool_detour(self, unit):
        """After acting, a hurt unit walks over a pool and back to its tile. At
        Low HP it stays on the pool if it can't get back (not a Guardian)."""
        if not self.pools or unit.movement.left <= 0 or (
                unit.mark is not None and not unit.moved_by_choice):
            return
        way = self.pool_way(unit, unit.tile, unit.movement.left)
        if way is None and is_low_hp(unit.hp, unit.max_hp) and unit.strategy != "guardian":
            reach = self.reachable(unit)
            ways = [reach[t] for t in self.pools_wanted(unit) if reach.get(t)]
            way = min(ways, key=len) if ways else None
        if way:
            self.move(unit, way)

    def pool_plan(self, unit, patient, heals):
        """Healing Pool under the Low HP patient, instead of another heal: if
        its side has none with 2+ Cycles left, the battle will last, and it's
        expected to heal more per MP."""
        skill = next((s for s in unit.usable_skills() if s.pool_cycles), None)
        if skill is None or any(p.left >= 2 and p.caster.side == unit.side
                                for p in self.pools.values()):
            return None
        plans = [Plan(skill, tile, path, heal_target=patient,
                      center=tile if patient is unit else patient.tile)
                 for tile, path in self.reachable(unit).items()
                 if patient is unit or patient.tile in unit.heal_tiles(tile)]
        if not plans:
            return None
        plan = min(plans, key=lambda p: (p.moves, -p.tile[1], p.tile))
        c, stats = unit.character, unit.stats()
        if heals:
            total = 0
            for u in self.friends(unit):
                if u.alive and not u.is_golem:
                    far = (abs(u.tile[0] - plan.center[0]) + abs(u.tile[1] - plan.center[1])
                           if u is not patient else 0)
                    times = POOL_HEALS if u is patient else (
                        POOL_HEALS_NEAR if far <= POOL_NEAR else 0)
                    total += min(u.max_hp - u.hp, times * c.heal_amount(skill, stats, u.max_hp))
            other = heals[0].skill
            area = ([patient] if not other.centered_area
                    else self.heal_area(unit, other, heals[0].center))
            now = sum(min(u.max_hp - u.hp, c.heal_amount(other, stats, u.max_hp)) for u in area)
            if total * c.skill_mp_cost(other) <= now * c.skill_mp_cost(skill):
                return None
        best = max([sum(min(d, v.hp) for v, d in p.hits) for p in self.plans(unit)] or [0])
        if sum(o.hp for o in self.opponents(unit)) <= OCEAN_MIN_ACTIONS * best:
            return None
        return plan

    # --- Burning Ground ---------------------------------------------------
    def set_ground(self, unit, skill, tiles):
        """Set tiles on fire; a new fire replaces the old one on its
        tile (a Black Flame only by another one, or primordial fire)."""
        for tile in tiles:
            if tile in self.wall_tiles:
                continue
            old = self.grounds.get(tile)
            if (old is None or skill.primordial or not old.primordial
                    and (old.left != ALL_BATTLE or skill.ground_cycles == ALL_BATTLE)):
                self.grounds[tile] = Ground(unit, skill, skill.ground_cycles)

    def cycle_end_debuffs(self):
        """Armor Break, Shatter and these debuffs end at Cycle End."""
        self.expire_breaks(lambda e: e[3] <= self.cycles)      # (Mys: a Cycle longer)
        for u in self.units:
            u.unarmored = False
            # An Aggro skill's stays while the enemy's taunted turn is still to come.
            u.taunt_disoriented = u.taunt_disoriented and u.aggro_turns > 0
            u.disoriented = u.disoriented and (u.taunt_disoriented
                                               or self.cycles < u.disoriented_until)
            u.slowed = False
            u.barrierless = False
            u.taunt_sluggish = u.taunt_sluggish and u.aggro_turns > 0
            u.sluggish = u.sluggish and u.taunt_sluggish
            u.waterlogged = u.concussed = False
            u.movement.on_stagger = None
            if not any(s.cast.windswept and s.caster.side != u.side and self.cycles < s.until
                       for s in self.typhoons.values()):
                u.windswept = max(0, u.windswept - 1)    # a Typhoon keeps it on
        if self.walls:
            self.walls = dict((uid, w) for uid, w in self.walls.items() if self.cycles < w.until)
            self.count_wall_tiles()
        if self.oceans:
            self.oceans = dict((uid, o) for uid, o in self.oceans.items() if self.cycles < o.until)
            for u in self.units:
                u.stats_changed()
        self.storm_debuffs()

    def flee(self):
        """Cycle End: enemies whose time is up run away (Mimic). No kill, no
        death, so no rewards for them. True if any did."""
        gone = [u for u in self.units if u.alive and u.enemy is not None
                and u.enemy.flees_after and self.cycles >= u.enemy.flees_after]
        for u in gone:
            u.hp, u.fled = 0, True
        return bool(gone)

    def spread_fire(self):
        """Cycle End: primordial fire spreads to the 8 tiles around each of
        its tiles. Once it's everywhere it hits every enemy
        (flood_percent) once and goes out."""
        old = [(t, g) for t, g in sorted(self.grounds.items()) if g.primordial]
        if not old:
            return
        for (r, c), ground in old:
            for tile in [(r + i, c + j) for i in (-1, 0, 1) for j in (-1, 0, 1)]:
                if (0 <= tile[0] < ROWS and 0 <= tile[1] < COLUMNS
                        and tile not in self.wall_tiles and not (tile in self.grounds and self.grounds[tile].primordial)):
                    self.grounds[tile] = ground
        if len(self.grounds) < ROWS * COLUMNS - len(self.wall_tiles) or not all(
                g.primordial for g in self.grounds.values()):
            return
        ground = old[0][1]
        self.grounds = {}
        flood = Ground(ground.caster, ground.cast, 0, ground.stats)
        flood.skill = ground.cast.at_percent(ground.cast.flood_percent)
        for victim in [u for u in self.units if u.alive and u.side != ground.caster.side]:
            self.ground_hit(flood, victim)

    def ground_ticks(self):
        """Cycle Start: every burning tile hits the opponent standing on it
        (own crit; can't be evaded, not an attack), then its time ticks
        down."""
        for tile in sorted(self.grounds):
            ground = self.grounds[tile]
            victim = self.unit_at(tile)
            if victim is not None and victim.side != ground.caster.side:
                self.ground_hit(ground, victim)
            if ground.primordial:
                continue
            ground.left -= 1
            if ground.left <= 0:
                del self.grounds[tile]

    def start_storm(self, storm):
        self.storms.append(storm)
        for u in self.units:
            u.stats_changed()
        self.storm_debuffs()

    def in_storm(self, unit):
        """Is an opponent's stormcloud over it?"""
        return any(s.caster.side != unit.side for s in self.storms)

    def storm_buff(self, side):
        """The stats this side gets from its storms (two don't add up)."""
        best = {}
        for storm in self.storms:
            if storm.caster.side == side:
                for stat, value in storm.cast.storm_buff.items():
                    best[stat] = max(best.get(stat, 0), value)
        return best

    def storm_debuffs(self):
        """Under a stormcloud or in an Ocean these are always on."""
        for u in self.units:
            if self.ocean_value(self.foe_side(u), "ocean_cycles"):
                u.waterlogged = u.sluggish = True
                if self.ocean_value(self.foe_side(u), "ocean_disorient"):
                    u.disoriented = True
            if self.in_storm(u):
                u.windswept = max(1, u.windswept)
                u.disoriented = u.slowed = u.sluggish = True

    def foe_side(self, unit):
        return ENEMY if unit.side == ALLY else ALLY

    def ocean_value(self, side, name):
        """What this side's Oceans give (the best one; two don't add up)."""
        return max([getattr(o.skill, name) for o in self.oceans.values()
                    if o.caster.side == side] or [0])

    def start_ocean(self, unit, skill):
        self.oceans[unit.uid] = Ocean(unit, skill, self.cycles)
        for u in self.units:
            u.stats_changed()
        self.storm_debuffs()
        self.drown(unit.side)

    # --- Earth Wall -------------------------------------------------------
    def raise_wall(self, unit, skill, tiles):
        """One wall per caster: a new one replaces it. Fire under it goes out."""
        wall = self.walls[unit.uid] = Wall(unit, skill, tiles, self.cycles)
        self.count_wall_tiles()
        for tile in wall.tiles:
            self.grounds.pop(tile, None)
            self.pools.pop(tile, None)
        self.wall_stagger(wall)

    def count_wall_tiles(self):
        self.wall_tiles = frozenset(t for w in self.walls.values() for t in w.tiles)

    def wall_stagger(self, wall):
        """Level 15, at the cast and every Cycle Start: enemies near it get
        Concussion, then Stagger."""
        if not wall.skill.wall_stagger:
            return
        for u in self.units:
            if (u.alive and u.side != wall.caster.side
                    and any(is_near(u.tile, t) for t in wall.tiles)):
                self.concuss(u)
                u.movement.stagger(wall.skill.wall_stagger)
                self.earth_affinity(wall.caster, u, wall.skill)

    def walls_against(self, unit):
        """The wall tiles that stop this unit's ranged attacks."""
        if not self.wall_tiles:
            return self.wall_tiles
        return set(t for w in self.walls.values() for t in w.tiles
                   if not (w.skill.wall_pass and w.caster.side == unit.side))

    def walled(self, unit, tile, target_tile):
        """True if a wall is in the way of an attack from tile to target_tile."""
        return bool(self.wall_tiles) and not _crossed(tile, target_tile).isdisjoint(
            self.walls_against(unit))

    def wall_skill(self, unit):
        """Earth Wall, if this unit can cast it now and its side has none up."""
        if (unit.character is None
                or any(w.caster.side == unit.side for w in self.walls.values())):
            return None
        skill = next((s for s in unit.usable_skills() if s.wall_cycles), None)
        if skill is None or (unit.mp - unit.character.skill_mp_cost(skill)
                             < self.launch_reserve(unit)):
            return None
        return skill

    def wall_options(self, unit, tiles):
        """[(wall tiles, caster tile, path)]: every free spot whose middle
        tile is in range, from the nearest of `tiles` ({tile: path})."""
        taken, found = self.occupied(exclude=unit), {}
        for tile, path in sorted(tiles.items(), key=lambda tp: (len(tp[1]), tp[0])):
            for middle in unit.range_tiles(tile):
                for spot in _WALL_SPOTS.get(middle, ()):
                    if spot not in found and tile not in spot and taken.isdisjoint(spot):
                        found[spot] = (tile, path)
        return [(spot,) + found[spot] for spot in sorted(found)]

    def turns_to_attack(self, foe, prey, foes):
        """How many turns until foe (walking past `foes`' tiles) can attack
        prey with its basic range; 9 at most."""
        goals = [t for t in _BESIDE if t not in foes and t not in self.wall_tiles
                 and prey.tile in foe.range_tiles(t) and not self.walled(foe, t, prey.tile)]
        steps = _steps_to(goals, foes | self.wall_tiles).get(foe.tile)
        if steps is None:
            return 9
        steps -= self.movement_left(foe)
        base = foe.stats().get("movement", 0)
        if steps <= 0:
            return 1
        return min(9, 1 - (-steps // base)) if base > 0 else 9

    def threat_turns(self, unit, preys, foes):
        """{(foe uid, prey uid): turns_to_attack}."""
        own = set(u.tile for u in self.friends(unit))
        return dict(((o.uid, p.uid), self.turns_to_attack(o, p, own))
                    for o in foes for p in preys)

    def try_wall(self, unit, skill, option, look):
        """What look() returns with that wall up and the caster on its tile."""
        spot, tile, _ = option
        home, walls = unit.tile, self.walls
        self.walls = dict(walls)
        self.walls[unit.uid] = Wall(unit, skill, spot, self.cycles)
        self.count_wall_tiles()
        unit.tile = tile
        try:
            return look()
        finally:
            unit.tile, self.walls = home, walls
            self.count_wall_tiles()

    def shooters(self, unit):
        """The allies with ranged attacks that can hit an enemy next turn."""
        found = set()
        for u in self.friends(unit):
            if is_melee(u):
                continue
            left = 0 if u.strategy == "turtle" else self.movement_left(u)
            opponents = self.opponents(u)
            stops = _bfs(u.tile, () if u.soaring else set(o.tile for o in opponents)
                         | self.wall_tiles, left)
            if any(o.tile in reach and not self.walled(u, t, o.tile)
                   for t in stops for reach in (u.range_tiles(t),) for o in opponents):
                found.add(u.uid)
        return found

    def best_wall(self, unit, skill, ranked, saves=lambda option: False):
        """The best-ranked option that doesn't take the last target from an
        ally's ranged attacks, or that saves someone. ranked: [(key, option)]."""
        before = None
        for _, option in sorted(ranked, key=lambda ko: ko[0], reverse=True):
            if not skill.wall_pass and not saves(option):
                if before is None:
                    before = self.shooters(unit)
                if before - self.try_wall(unit, skill, option, lambda: self.shooters(unit)):
                    continue
            spot, tile, path = option
            return Plan(skill, tile, path, wall=spot)
        return None

    def guardian_wall(self, unit, ward, block):
        """Where the most enemies need more turns to attack the ward."""
        skill = self.wall_skill(unit)
        if skill is None:
            return None
        foes = self.opponents(unit)
        look = lambda: self.threat_turns(unit, [ward], foes)
        home, unit.tile = unit.tile, block
        before = look()
        unit.tile = home
        ranked, saving = [], set()
        for option in self.wall_options(unit, {block: self.reachable(unit).get(block, [])}):
            after = self.try_wall(unit, skill, option, look)
            later = [after[k] - before[k] for k in before if after[k] > before[k]]
            if later:
                ranked.append(((len(later), sum(later)), option))
                if is_low_hp(ward.hp, ward.max_hp) and any(
                        before[k] == 1 < after[k] for k in before):
                    saving.add(option[0])
        return self.best_wall(unit, skill, ranked, lambda option: option[0] in saving)

    def saving_wall(self, unit):
        """Support and Kiting: only if a melee enemy could reach an ally at
        Low HP next turn, and the wall stops it."""
        low = [u for u in self.friends(unit) if is_low_hp(u.hp, u.max_hp)]
        skill = self.wall_skill(unit) if low else None
        if skill is None or (unit.strategy == "support" and not support_may_spend_mp(
                skill, unit.mp, unit.max_mp, would_kill=True)):
            return None
        foes = [o for o in self.opponents(unit) if is_melee(o)]
        look = lambda: sum(1 for n in self.threat_turns(unit, low, foes).values() if n == 1)
        before = look()
        if not before:
            return None
        ranked = []
        for option in self.wall_options(unit, self.reachable(unit)):
            after = self.try_wall(unit, skill, option, look)
            if after < before:
                ranked.append(((-after, -len(option[2])), option))
        return self.best_wall(unit, skill, ranked, lambda option: True)

    def turtle_wall(self, unit):
        """From level 5, right beside itself: no melee enemy may need longer
        to reach it. Then the most enemies near it (level 15), then the most
        ranged ones kept away."""
        skill = self.wall_skill(unit)
        if skill is None or not skill.wall_pdef:
            return None
        foes = self.opponents(unit)
        look = lambda: self.threat_turns(unit, [unit], foes)
        before, ranked = look(), []
        for option in self.wall_options(unit, {unit.tile: []}):
            if not any(is_near(unit.tile, t) for t in option[0]):
                continue
            after = self.try_wall(unit, skill, option, look)
            if any(after[(o.uid, unit.uid)] > before[(o.uid, unit.uid)]
                   for o in foes if is_melee(o)):
                continue
            caught = sum(1 for o in foes if any(is_near(o.tile, t) for t in option[0]))
            ranked.append(((caught if skill.wall_stagger else 0,
                            sum(1 for k in before if after[k] > before[k])), option))
        return self.best_wall(unit, skill, ranked)

    def drown(self, side):
        """Drowning: X% of max HP as magical damage, MDEF counts; no CRIT,
        can't be evaded. Once per enemy, however many Oceans."""
        oceans = [o for o in self.oceans.values() if o.caster.side == side]
        if not oceans:
            return
        best = max(oceans, key=lambda o: o.skill.drowning_percent)
        for u in self.units:
            if u.alive and u.side != side:
                dstats = u.stats()
                tick = suppress([after_defense(u.max_hp * best.skill.drowning_percent // 100,
                                               dstats.get("magical_defense", 0))],
                                dstats, "magical")[0]
                if tick > 0:
                    self.damage(best.caster, u, tick, "Drowning")

    def ocean_plan(self, unit, tile=None, path=()):
        """Summon Ocean, if its side has none up and the battle will last:
        the enemies' HP is over OCEAN_MIN_ACTIONS times its best action.
        Attackers also need the MP for a water spell after it. Turtle never."""
        if unit.character is None or unit.strategy == "turtle":
            return None
        usable = unit.usable_skills()
        skill = next((s for s in usable if s.ocean_cycles), None)
        if skill is None or self.ocean_value(unit.side, "ocean_cycles"):
            return None
        cost = unit.character.skill_mp_cost
        if unit.strategy == "support":
            if not support_may_spend_mp(skill, unit.mp, unit.max_mp, would_kill=True):
                return None
        elif unit.strategy != "guardian":
            spells = [cost(s) for s in usable if s.element == "water" and s.damage_type]
            if not spells or unit.mp < cost(skill) + min(spells) + self.launch_reserve(unit):
                return None
        best = max([sum(min(d, v.hp) for v, d in p.hits) for p in self.plans(unit)] or [0])
        if sum(o.hp for o in self.opponents(unit)) <= OCEAN_MIN_ACTIONS * best:
            return None
        return Plan(skill, unit.tile if tile is None else tile, path)

    def launch(self):
        """Cycle End: finished Primordial Launchers knock out the enemy with
        the most HP, a normal kill for the caster. Nothing resists it but
        Enemy.launch_immune (the game's true final boss, later). True if any."""
        fired = False
        for unit in self.units:
            if unit.charge is None or not unit.alive or self.cycles < unit.charge[1]:
                continue
            skill, unit.charge = unit.charge[0], None
            targets = [o for o in self.opponents(unit)
                       if not getattr(o.enemy, "launch_immune", False)]
            if targets:
                target = max(targets, key=lambda o: (o.hp, -o.tile[1]))
                self.damage(unit, target, target.hp, skill.name)
                fired = True
        return fired

    def launch_plan(self, unit):
        """Primordial Launcher, in the boss room: if the party can't win before
        it fires and the caster likely survives the charge. Guardian and
        Support only once it lowers damage (level 15) and with nobody at Low
        HP; Turtle never."""
        c = unit.character
        if (c is None or not self.boss_battle
                or unit.strategy == "turtle"):
            return None
        known = next((s for s in c.ready_skills() if s.charge_cycles), None)
        if known is None or not any(s.charge_cycles for s in unit.usable_skills()):
            return None                       # not learned, used on this floor or no MP
        left = sum(o.hp for o in self.opponents(unit))
        for u in self.friends(unit):          # what the party deals until then
            if u.charge is not None:
                continue
            best, casts = 0, known.charge_cycles
            for p in self.plans(u):
                n = known.charge_cycles
                if u is unit and not p.is_basic and p.skill is not None:
                    n = min(n, u.mp // max(1, c.skill_mp_cost(p.skill)))
                best = max(best, n * sum(min(d, v.hp) for v, d in p.hits))
            if not best:                      # nobody in reach yet
                best = casts * max(self.hit_amount(u, o, None) for o in self.opponents(unit))
            left -= best
        if left <= 0:
            return None
        if any(u.charge is not None for u in self.friends(unit)) and len(self.opponents(unit)) == 1:
            return None                       # already on its way out
        if unit.strategy in HEALERS:
            if known.charge_taken >= 0 or any(is_low_hp(u.hp, u.max_hp)
                                              for u in self.friends(unit)):
                return None
        elif known.charge_taken > 0 and is_low_hp(unit.hp, unit.max_hp):
            return None
        prey = self.likely_target(unit)
        incoming = sum(self.hit_amount(o, unit, None) for o in self.opponents(unit)
                       if o.lock is unit or (o.lock is None and prey is unit))
        if incoming * known.charge_cycles * (100 + known.charge_taken) // 100 >= unit.hp:
            return None
        return Plan(known, unit.tile, [])

    def launch_reserve(self, unit):
        """MP Aggressive, Focus and Kiting keep for the Primordial Launcher
        until the boss room, if the player picked that
        (Character.save_launcher_mp)."""
        c = unit.character
        if c is None or self.boss_battle or not c.save_launcher_mp \
                or unit.strategy not in BUFFING:
            return 0
        skill = next((s for s in c.ready_skills() if s.charge_cycles), None)
        if skill is None or c.divine_used.get(skill.name) == self.floor:
            return 0
        cost = c.skill_mp_cost(skill)
        return cost if unit.mp >= cost else 0

    def push_tiles(self, unit, skill, tiles=None):
        """How far this skill pushes (Summon Ocean, level 10: water spells +1)."""
        tiles = skill.knockback if tiles is None else tiles
        if self.oceans and skill.category == SPELL and skill.element == "water":
            tiles += self.ocean_value(unit.side, "ocean_knockback")
        return tiles

    def storm_ticks(self):
        """Cycle Start: Stagger on every enemy (level 5), then the strike."""
        for storm in self.storms:
            for u in self.units:
                if u.alive and u.side != storm.caster.side and storm.cast.storm_stagger:
                    u.movement.stagger(storm.cast.storm_stagger)
            self.storm_strike(storm)

    def storm_strike(self, storm):
        victims = [u for u in self.units if u.alive and u.side != storm.caster.side]
        if victims:
            self.ground_hit(storm, max(victims, key=lambda u: (u.hp, u.tile[1])), dodgeable=True)

    def storm_plan(self, unit):
        """Acva's Primordial Stormwinds as early on the floor as it can,
        unless one action can end this battle or its strike alone is way
        overkill (DIVINE_OVERKILL). Turtle never."""
        if unit.character is None or unit.strategy == "turtle":
            return None
        skill = next((s for s in unit.usable_skills() if s.storm_percent), None)
        if skill is None:
            return None
        opponents = self.opponents(unit)
        strike = unit.stats()["magical_damage"] * skill.storm_percent // 100
        if strike > DIVINE_OVERKILL * max(o.hp for o in opponents):
            return None
        if any(p.kills >= len(opponents) for p in self.plans(unit)):
            return None
        return Plan(skill, unit.tile, [])

    def quake_ticks(self):
        """Cycle Start: 1 aftershock of every Earthquake hits every enemy (own
        evasion and crit)."""
        for quake in self.quakes:
            quake.left -= 1
            victims = [u for u in self.units if u.alive and u.side != quake.caster.side]
            self.aoe_targets = len(victims)
            try:
                for victim in victims:
                    self.ground_hit(quake, victim, dodgeable=True)
            finally:
                self.aoe_targets = 1
        self.quakes = [q for q in self.quakes if q.left > 0]

    def typhoon_ticks(self):
        """Cycle Start: every typhoon hits every enemy (own evasion and crit),
        each hit its first one's % stronger than the last."""
        for storm in list(self.typhoons.values()):
            if storm.hits >= storm.cast.typhoon_hits:
                continue
            storm.hits += 1
            storm.skill = storm.cast.at_percent(storm.cast.damage_percent * storm.hits)
            victims = [u for u in self.units if u.alive and u.side != storm.caster.side]
            self.aoe_targets = len(victims)
            try:
                for victim in victims:
                    self.ground_hit(storm, victim, dodgeable=True)
            finally:
                self.aoe_targets = 1

    def ground_hit(self, ground, victim, dodgeable=False):
        """One later hit of a Burning Ground or a Typhoon."""
        if not victim.alive:
            return
        caster, skill = ground.caster, ground.skill
        caster.stats = lambda weapon=None: ground.stats      # as at the cast
        self.estimating = True                # spends no MP (Conduit-Booster)
        try:
            crit_pct = self.roll_crit(caster, victim, skill)
            ticks = self.hit_ticks(caster, victim, skill, crit_pct)
        finally:
            self.estimating = False
            del caster.stats
        if dodgeable and not skill.undodgeable and self.evades(victim):
            lost = evaded_damage(sum(ticks))
            if lost:
                self.damage(caster, victim, lost, skill.name)
            return
        for tick in ticks:
            if tick > 0:
                self.damage(caster, victim, tick, skill.name)
        if not victim.alive or sum(ticks) <= 0:
            return
        if crit_pct is not None:
            victim.movement.stagger(CRIT_STAGGER)
        if skill.after_shatter:
            self.apply_break(victim, "magical_defense", skill.after_shatter, caster)
        if skill.scorch:
            victim.scorched = max(victim.scorched, skill.scorch)
        if skill.landed_barrierless:
            victim.barrierless = True
        if skill.element == "fire":
            self.burn.fire_hit(victim.uid, sum(ticks), self.burn_percent(caster, skill))
            self.burner[victim.uid] = caster.uid
        elif skill.element == "wind":
            was = victim.windswept > 0
            if was:
                self.set_off_windswept(victim)
            self.typhoon_debuffs(victim, skill, was)
        if skill.landed_stun:
            self.stun(victim, skill.landed_stun)
        if skill.landed_stagger:              # an aftershock
            victim.movement.stagger(skill.landed_stagger)
            self.earth_affinity(caster, victim, skill)
        if skill.concussion:
            self.concuss(victim)

    def typhoon_debuffs(self, victim, skill, was_windswept):
        """What each Typhoon hit that lands puts on."""
        if was_windswept and skill.windswept_stagger:
            victim.movement.stagger(skill.windswept_stagger)
        if skill.windswept:
            victim.windswept = max(victim.windswept, skill.windswept)
        if skill.landed_disorient:
            victim.disoriented = True
        if skill.landed_slow:
            victim.slowed = True

    def burning_for(self, unit):
        """The tiles that burn this unit - none if it doesn't notice them this
        turn (GROUND_AVOID_CHANCE)."""
        if not unit.wary:
            return set()
        return set(t for t, g in self.grounds.items() if g.caster.side != unit.side)

    def exits(self, unit, victim, more=()):
        """The free tiles next to victim that don't burn (or will: `more`)."""
        burning = [t for t, g in self.grounds.items() if g.caster.side == unit.side]
        return [t for t in _neighbours(victim.tile)
                if t not in more and t not in burning and t not in self.wall_tiles
                and self.unit_at(t) is None]

    def ground_hits_expected(self, unit, victim, more=()):
        """How many times burning ground would hit it: only if it can't walk
        off (no movement, Staggered or Stunned next turn, or boxed in)."""
        movement = victim.stats().get("movement", 0)
        if movement <= 0:
            return 5
        if (victim.stunned or movement - victim.movement.staggered
                < (2 if victim.sluggish else 1)):
            return 1
        if not self.exits(unit, victim, more):
            return 2
        stays = (100 - GROUND_AVOID_CHANCE) / 100.0
        reach = victim.range_tiles(victim.tile)
        if stays <= 0 or not any(u.tile in reach for u in self.friends(unit)):
            return 0                          # it walks off, or on to someone
        return sum(stays ** i for i in range(1, 6))

    def typhoon_estimate(self, victim, skill, first):
        """Damage a Typhoon's later hits or an Earthquake's aftershocks are
        expected to do to this enemy, for ranking (never for kills)."""
        if skill is None or not (skill.typhoon_hits or skill.aftershocks):
            return 0
        if skill.aftershocks:
            later = first * skill.aftershocks * skill.aftershock_percent // 100
            return max(0, min(later, victim.hp - first))
        later = sum(range(2, skill.typhoon_hits + 1)) * first
        return max(0, min(later, victim.hp - first))

    def ground_estimate(self, unit, plan):
        """Damage the ground is expected to do later, for ranking (never for
        kills)."""
        if plan.skill is None or not plan.skill.ground_cycles:
            return 0
        tiles = [plan.extra_tile, plan.target.tile]
        return sum(min(d * min(self.ground_hits_expected(unit, v, tiles),
                               plan.skill.ground_cycles), v.hp - d)
                   for v, d in plan.hits if 0 < d < v.hp)

    def ground_extra_tile(self, unit, target, opponents):
        """The 2nd tile, next to the target: the highest-HP enemy's, else a
        way out for the target - the one nearest to an ally of the caster,
        where it wants to go."""
        beside = _neighbours(target.tile)
        others = [o for o in opponents if o is not target and o.tile in beside]
        if others:
            return max(others, key=lambda o: o.hp).tile
        free = self.exits(unit, target)
        if not free:
            return None
        return min(free, key=lambda t: (min(abs(t[0] - u.tile[0]) + abs(t[1] - u.tile[1])
                                            for u in self.friends(unit)), t))

    def start_stealth(self, unit, skill, bonus=False):
        """bonus: as a bonus action - only this Cycle, and its own EVA."""
        self.end_stealth(unit)
        unit.stealth_until = self.cycles + (0 if bonus else skill.stealth - 1)
        unit.stealth_attacks = self.stealth_attacks(unit, skill, bonus)
        gains = {"evasion": skill.stealth_bonus_eva if bonus else skill.stealth_eva,
                 "evasion_cap": 0 if bonus else skill.stealth_max_eva,
                 "movement": skill.stealth_movement}
        before = unit.stats().get("movement", 0)
        unit.buffs["Stealth"] = (dict((k, v) for k, v in gains.items() if v),
                                 unit.stealth_until)
        # Its Movement counts right away.
        unit.movement.left += max(0, unit.stats().get("movement", 0) - before)
        if skill.stealth_sanctifies:
            self.give_sanctified(unit)

    def stealth_attacks(self, unit, skill, bonus=False):
        """Attacks before this Stealth is lost: 1, +1 from Extra Stealthy, +1
        at level 20 (not as a bonus action)."""
        c = unit.character.class_info()
        perk = c.stealth_attacks(unit.character.class_rank()) if c else 1
        return perk + (0 if bonus else skill.stealth_attacks - 1)

    def end_stealth(self, unit):
        unit.stealth_attacks = 0
        if "Stealth" in unit.buffs:
            del unit.buffs["Stealth"]

    def stealth_plan(self, unit):
        """Stealth, if it can be used and the unit isn't in Stealth."""
        if unit.stealthed:
            return None
        for s in unit.usable_skills():
            if s.stealth:
                return Plan(s, unit.tile, [])
        return None

    def attack_stealth(self, unit):
        """Stealth for a damage strategy: (plan or None). As a bonus action if
        it makes this turn's attack stronger. As the whole turn if there's
        nothing to attack, or if that version is good for more attacks and
        the MP won't last for a bonus action every turn."""
        plan = self.stealth_plan(unit)
        if plan is None:
            return None
        skill, now = plan.skill, self.plans(unit)
        if any(p.kills for p in now):
            return None
        best = max([p.total_damage for p in now] or [0])
        cost = unit.character.skill_mp_cost(skill)
        mp, left, until = unit.mp, unit.movement.left, unit.stealth_until
        unit.mp, unit.movement.left = mp - cost, left + skill.stealth_movement
        unit.stealth_until, unit.stealth_attacks = self.cycles, 1
        try:                                  # what if
            hidden = max(self.plans(unit) or [None],
                         key=lambda p: p.total_damage if p is not None else 0)
        finally:
            unit.mp, unit.movement.left = mp, left
            unit.stealth_until, unit.stealth_attacks = until, 0
        if hidden is None:
            return plan                       # nobody in reach
        if hidden.total_damage <= best:
            return None                       # already behind them
        each = cost + (unit.character.skill_mp_cost(hidden.skill)
                       if not hidden.is_basic else 0)
        if (self.stealth_attacks(unit, skill) > 1 and hidden.target is not None
                and mp < each * -(-hidden.target.hp // max(1, hidden.total_damage))):
            return plan
        plan.bonus = True
        return plan

    def barrage_hits(self, unit, target):
        """Predicted stacks for a bow Basic Attack on target."""
        gain, cap, save = unit.barrage_stats()
        return unit.barrage.next_hits(target.uid, gain, cap, save, unit.barrage_floor())

    def cleave_victims(self, unit, target):
        """Side targets of a sword Basic Attack (same row as the target)."""
        cleave = self.unit_cleave(unit)
        if not cleave:
            return []
        row = target.tile[0]
        hp = [None] * COLUMNS
        for u in self.opponents(unit):
            if u.tile[0] == row:
                hp[u.tile[1]] = u.hp
        cols = cleave_targets(hp, target.tile[1], cleave)
        return [self.unit_at((row, c)) for c in cols]

    def relentless_stab(self, unit, target):
        """Spear Adept's Relentless Stabbing: the meter just filled, so
        follow up on the target first (a Special Attack, X% PATK with the
        weapon's ATK; it doesn't fill the meter)."""
        if (unit.character is None or not unit.alive
                or target is None or not target.alive):
            return
        stab = unit.character.relentless()
        if stab is None:
            return
        percent, per_turn = stab
        if getattr(unit, "relentless_used", 0) >= per_turn:
            return
        unit.relentless_used = getattr(unit, "relentless_used", 0) + 1
        stats = unit.stats()
        crit = is_crit(stats.get("crit_rate", 0), self.rng)
        amount = hit_ticks(stats, target.stats(), "physical", unit.weapon,
                           stat_percent=percent,
                           crit_damage_percent=stats.get("crit_damage", 0) if crit else None)
        self.strike(unit, target, None, "Relentless Stabbing", amount=amount, crit=crit)

    # --- Dual Wield skills ----------------------------------------------
    def strike_amount(self, unit, target, skill, percent, crit_pct=None, broken=0):
        """One strike of a multi-strike skill: percent% of PATK (weapon ATK
        included), the skill's Heavy Hitter multiplier and its defense ignore. broken: Armor Break counted on top."""
        stats = unit.stats()
        dstats = dict(target.stats())
        if broken:
            dstats["physical_defense"] = dstats.get("physical_defense", 0) - broken
        d = dstats.get("physical_defense", 0)
        if skill.defense_ignore_percent and d > 0:      # below 0 there's nothing to ignore
            dstats["physical_defense"] = d - d * skill.defense_ignore_percent // 100
        holy = unit.holy_state()
        if holy is not None and holy.holy_ignore_pdef:
            d = dstats.get("physical_defense", 0)
            dstats["physical_defense"] = d - d * holy.holy_ignore_pdef // 100
        ticks = hit_ticks(stats, dstats, "physical", unit.weapon,
                          heavy_hitter_multiplier=skill.heavy_hitter_multiplier,
                          stat_percent=percent, crit_damage_percent=crit_pct)
        elven = elven_bonus_damage(stats, dstats, unit.weapon,
                                   unit.character.attack_element(skill))
        ticks = ticks + [elven] if elven else ticks
        holy = self.holy_bonus_tick(unit, stats, dstats, unit.weapon)
        return ticks + [holy] if holy else ticks

    # --- Varusa's Divine Arts -------------------------------------------
    def combo_part(self, skill, percent, final=False):
        """One hit of a combo skill as its own skill copy."""
        part = copy.copy(skill)
        part.combo_hits = None
        part.damage_percent = percent
        part.area = None
        if final:
            part.undodgeable = skill.final_undodgeable
            part.defense_ignore_percent = skill.final_defense_ignore
        return part

    # --- Sword Combo ----------------------------------------------------
    def roll_between(self, low, high):
        return low + min(high - low, int(self.rng.random() * (high - low + 1)))

    def rolled_hits_estimate(self, unit, target, skill, crit_pct=None):
        return self.remember("rolled_hits", unit, target, skill, crit_pct,
                             lambda: self._rolled_hits_estimate(unit, target, skill, crit_pct))

    def _rolled_hits_estimate(self, unit, target, skill, crit_pct):
        """Every hit at the average roll, each later hit with the average
        Armor Break so far (one more when it lands before the hit)."""
        skill = self.with_hits(skill, target)
        part = copy.copy(skill)
        part.hit_count = 0
        part.damage_percent = (skill.damage_min + skill.damage_max) // 2
        avg_break = (skill.hit_break_min + skill.hit_break_max) // 2
        saved = target.stat_mods.get("physical_defense", 0)
        saved_mdef = target.stat_mods.get("magical_defense", 0)
        total, own = 0, target.__dict__["_stats"]
        try:
            for i in range(skill.hit_count):
                stacks = i + (1 if skill.hit_break_before else 0)
                target.stat_mods["physical_defense"] = saved - avg_break * stacks
                if skill.hit_shatter:
                    target.stat_mods["magical_defense"] = saved_mdef - skill.hit_shatter * stacks
                total += self.hit_amount(unit, target, part, crit_pct=crit_pct)
                part.damage_percent += skill.hit_step
        finally:
            target.stat_mods["physical_defense"] = saved
            if skill.hit_shatter:
                target.stat_mods["magical_defense"] = saved_mdef
            target.__dict__["_stats"] = own   # nothing changed after all
        return total

    def rain_estimate(self, unit, target, skill, crit_pct=None):
        return self.remember("rain", unit, target, skill, crit_pct,
                             lambda: self._rain_estimate(unit, target, skill, crit_pct))

    def _rain_estimate(self, unit, target, skill, crit_pct):
        """Every hit of Arrow Rain on one enemy, each later one with the
        Armor Break / Shatter so far."""
        breaks = [(stat, value, target.stat_mods.get(stat, 0)) for stat, value in (
            ("physical_defense", skill.after_break), ("magical_defense", skill.after_shatter))
            if value]
        if not breaks:
            return skill.rain_hits * self.hit_amount(unit, target, skill, crit_pct=crit_pct)
        total, own = 0, target.__dict__["_stats"]
        try:
            for i in range(skill.rain_hits):
                for stat, value, saved in breaks:
                    target.stat_mods[stat] = saved - value * i
                total += self.hit_amount(unit, target, skill, crit_pct=crit_pct)
        finally:
            for stat, _, saved in breaks:
                target.stat_mods[stat] = saved
            target.__dict__["_stats"] = own
        return total

    def arrow_rain(self, unit, plan, skill, name):
        """Volley after volley on the area's enemies, each hit its own
        evasion and crit, then its Armor Break / Shatter. Keeps the Barrage
        only if its target was in the area (else it goes to the middle
        tile's enemy, as after any skill on another target), then adds the
        Skill Barrage."""
        victims = [v for v, _ in plan.hits if v.alive]
        self.aoe_targets = len(victims)
        try:
            for _ in range(skill.rain_hits):
                for v in victims:
                    if not (v.alive and unit.alive):
                        continue
                    if self.strike(unit, v, skill, name) > 0 and v.alive:
                        if skill.after_break:
                            self.apply_break(v, "physical_defense", skill.after_break, unit)
                        if skill.after_shatter:
                            self.apply_break(v, "magical_defense", skill.after_shatter, unit)
        finally:
            self.aoe_targets = 1
        _, cap, save = unit.barrage_stats()
        kept = unit.barrage.last_target
        if kept not in [v.uid for v in victims]:
            kept = plan.target.uid
        unit.barrage.skill(kept, save, adds=skill.skill_barrage, cap=cap,
                           floor=unit.barrage_floor())

    def dance_estimate(self, unit, target, skill, crit_pct=None):
        return self.remember("dance", unit, target, skill, crit_pct,
                             lambda: self._dance_estimate(unit, target, skill, crit_pct))

    def _dance_estimate(self, unit, target, skill, crit_pct):
        """All the Spear Dance's hits (the hits of a part are all alike)."""
        if skill.always_crit:
            crit_pct = self.crit_damage_on(unit, target, skill)
        return sum(hits * self.hit_amount(unit, target, part, crit_pct=crit_pct)
                   for hits, part in skill.dance_parts())

    def spear_dance(self, unit, target, skill, name):
        """Irene's Divine Spear Dance: 45 hits, each its own attack; a dead
        target loses the rest."""
        for hits, part in skill.dance_parts():
            for _ in range(hits):
                if not (target.alive and unit.alive):
                    return
                self.one_hit(unit, target, part, skill, name)

    def with_hits(self, skill, target):
        """Rock Barrage with its number of hits on this target: 1 + the
        Movement it has lost: for its next turn or on its last one, whichever
        is more. Concussion only from 2 hits. Others: as is."""
        if not skill.movement_hits:
            return skill
        skill = copy.copy(skill)
        skill.movement_hits = False
        base = max(0, target.stats().get("movement", 0))
        skill.hit_count = 1 + max(base - self.movement_left(target),
                                  min(base, target.movement.last_lost))
        skill.concussion = skill.concussion and skill.hit_count >= 2
        return skill

    def rolled_hits(self, unit, target, skill, name):
        """Sword Combo: hit after hit on the target, each its own attack
        with its own roll; Armor Break on each that lands. Wind Blades:
        Windswept once at the end. Water Jet: every hit that lands pushes."""
        skill = self.with_hits(skill, target)
        on_windswept, landed, sure = target.windswept > 0, False, False
        for i in range(skill.hit_count):
            if not (target.alive and unit.alive):
                break                         # the rest are lost
            part = copy.copy(skill)
            part.hit_count = 0
            part.on_windswept = on_windswept
            part.undodgeable = skill.undodgeable or sure
            part.damage_percent = (self.roll_between(skill.damage_min, skill.damage_max)
                                   + skill.hit_step * i)
            hit = self.one_hit(unit, target, part, skill, name)
            landed = hit or landed
            if i == 0 and hit and skill.later_undodgeable:
                sure = True
            if hit and skill.knockback and target.alive and unit.alive:
                self.push(unit, target, unit.tile, self.push_tiles(unit, skill),
                          percent=skill.waterlogged_percent)
                self.water_affinity(unit, target, skill)
                if skill.waterlogged:         # from the next hit on
                    target.waterlogged = True
        if skill.stagger_every_hits and landed and target.alive:   # Rock Barrage
            more = skill.hit_count // skill.stagger_every_hits
            if more:
                target.movement.stagger(more + skill.extra_stagger)
                self.earth_affinity(unit, target, skill)
        if skill.concussion and landed and target.alive:
            self.concuss(target)
        if skill.windswept and landed and target.alive:
            target.windswept = max(target.windswept, skill.windswept)

    def one_hit(self, unit, target, part, skill, name):
        """One hit of a multi-hit skill: its own evasion and crit; the
        skill's per-hit Armor Break (hit_break_*) and Shatter (hit_shatter)
        on landing - before or after the hit. True if it landed."""
        crit_pct = self.roll_crit(unit, target, part)
        if not part.undodgeable and self.evades(target):
            lost = evaded_damage(sum(self.hit_ticks(unit, target, part, crit_pct)))
            if lost:
                self.damage(unit, target, lost, name)
            return False
        armor_break = (self.roll_between(skill.hit_break_min, skill.hit_break_max)
                       if skill.hit_break_max else 0)
        if armor_break and skill.hit_break_before:
            self.apply_break(target, "physical_defense", armor_break, unit)
        if skill.hit_shatter and skill.hit_break_before:
            self.apply_break(target, "magical_defense", skill.hit_shatter, unit)
        ticks = self.hit_ticks(unit, target, part, crit_pct)
        self.strike(unit, target, part, name, dodgeable=False, amount=ticks,
                    crit=crit_pct is not None)
        if armor_break and not skill.hit_break_before and target.alive:
            self.apply_break(target, "physical_defense", armor_break, unit)
        if skill.hit_shatter and not skill.hit_break_before and target.alive:
            self.apply_break(target, "magical_defense", skill.hit_shatter, unit)
        return True

    def unit_cleave(self, unit):
        """The character's Cleave, + the Holy Sword State's."""
        if unit.character is None:
            return 0
        holy = unit.holy_state()
        return unit.character.cleave() + (holy.holy_cleave if holy is not None else 0)

    def holy_bonus_tick(self, attacker, stats, dstats, weapon, damage_boost=0):
        """Holy Sword State: +X% PATK as a Bonus Damage tick (0 if none)."""
        holy = attacker.holy_state() if attacker.character is not None else None
        if holy is None or not holy.holy_bonus_percent:
            return 0
        return bonus_tick(stats.get("physical_damage", 0) * holy.holy_bonus_percent // 100,
                          stats, dstats, "physical", weapon, damage_boost)

    # --- Slash Aura -------------------------------------------------------
    def wave_tiles(self, unit, tile, toward, skill):
        """From wave_from tiles ahead to the edge, plus half the Cleave in
        width: an even split, an odd one to the side Cleave would pick
        (the lower-HP enemy; ties to the left / upper side, like Cleave)."""
        dr, dc = push_direction(tile, toward)
        sr, sc = abs(dc), abs(dr)             # sideways
        cleave = self.unit_cleave(unit)
        width = cleave // 2
        lines = [0] + [d for k in range(1, width // 2 + 1) for d in (-k, k)]
        walls = self.walls_against(unit)

        def line(side):
            out, ahead = [], skill.wave_from
            while True:
                t = (tile[0] + dr * ahead + sr * side, tile[1] + dc * ahead + sc * side)
                if not (0 <= tile[0] + dr * ahead < ROWS and 0 <= tile[1] + dc * ahead < COLUMNS):
                    return out
                if t in walls:
                    return out                # an Earth Wall stops it
                if 0 <= t[0] < ROWS and 0 <= t[1] < COLUMNS:
                    out.append(t)
                ahead += 1
        if width % 2:
            k = width // 2 + 1
            def low(side):
                hp = [self.unit_at(t).hp for t in line(side)
                      if self.unit_at(t) is not None and self.unit_at(t).side != unit.side]
                return min(hp) if hp else None
            a, b = low(-k), low(k)
            if b is None or (a is not None and a <= b):
                lines.append(-k)
            else:
                lines.append(k)
        return [t for side in lines for t in line(side)]

    def wave_victims(self, unit, tile, toward, skill, opponents):
        area = set(self.wave_tiles(unit, tile, toward, skill))
        return [o for o in opponents if o.alive and o.tile in area]

    def slash_aura(self, unit, toward, skill, name):
        """Hit every enemy in the wave (own evasion and crit each), then its
        debuffs on each it landed on."""
        victims = self.wave_victims(unit, unit.tile, toward, skill, self.opponents(unit))
        self.aoe_targets = len(victims)
        try:
            for v in victims:
                if not v.alive:
                    continue
                crit_pct = self.roll_crit(unit, v, skill)
                ticks = self.hit_ticks(unit, v, skill, crit_pct)
                if self.evades(v):
                    lost = evaded_damage(sum(ticks))
                    if lost:
                        self.damage(unit, v, lost, name)
                    continue
                self.strike(unit, v, skill, name, dodgeable=False, amount=ticks,
                            crit=crit_pct is not None)
                if not v.alive:
                    continue
                if skill.stagger:
                    v.movement.stagger(skill.stagger)
                if skill.disorient:
                    v.disoriented = True
                if skill.slow:
                    v.slowed = True
                if skill.hit_break_max:
                    self.apply_break(v, "physical_defense", skill.hit_break_max, unit)
                if skill.hit_shatter:
                    self.apply_break(v, "magical_defense", skill.hit_shatter, unit)
        finally:
            self.aoe_targets = 1

    # --- Cyclone ----------------------------------------------------------
    def cyclone_repeats(self, unit, skill):
        """Repeats after the first spin: (Extra Attack + Cleave) / divisor,
        rounded down, at most repeat_max."""
        if unit.character is None:
            return 0
        total = unit.stats().get("extra_attack", 0) + self.unit_cleave(unit)
        return min(skill.repeat_max, max(0, int(total)) // skill.repeat_divisor)

    def cyclone_hits_each(self, skill, enemies):
        return 2 if skill.single_double and enemies == 1 else 1

    def cyclone_estimate(self, unit, target, skill, enemies, crit_pct=None):
        return self.remember("cyclone", unit, target, skill, (enemies, crit_pct),
                             lambda: self._cyclone_estimate(unit, target, skill, enemies, crit_pct))

    def _cyclone_estimate(self, unit, target, skill, enemies, crit_pct):
        """Every hit on this target, each later one with the Armor Break
        so far."""
        hits = (1 + self.cyclone_repeats(unit, skill)) * self.cyclone_hits_each(skill, enemies)
        saved = target.stat_mods.get("physical_defense", 0)
        total, own = 0, target.__dict__["_stats"]
        try:
            for i in range(hits):
                target.stat_mods["physical_defense"] = saved - skill.hit_break_max * i
                total += self.hit_amount(unit, target, skill, crit_pct=crit_pct)
        finally:
            target.stat_mods["physical_defense"] = saved
            target.__dict__["_stats"] = own
        return total

    def cyclone(self, unit, skill, name):
        """Spin after spin on the enemies around the user (decided once, at
        the first spin); a lone enemy at the start takes 2 hits per hit."""
        victims = self.ring_victims(unit, unit.tile, skill, self.opponents(unit))
        each = self.cyclone_hits_each(skill, len(victims))
        self.aoe_targets = len(victims)
        try:
            for _ in range(1 + self.cyclone_repeats(unit, skill)):
                for v in victims:
                    for _ in range(each):
                        if v.alive and unit.alive:
                            self.one_hit(unit, v, skill, skill, name)
        finally:
            self.aoe_targets = 1

    def ring_radius(self, unit, skill):
        """Spin Slash's reach: its ring, +1 per cleave_ring_step Cleave (max
        cleave_ring_max)."""
        extra = 0
        if skill.cleave_ring_step and unit.character is not None:
            extra = min(skill.cleave_ring_max, self.unit_cleave(unit) // skill.cleave_ring_step)
        return skill.ring + extra

    def ring_victims(self, unit, tile, skill, opponents):
        r = self.ring_radius(unit, skill)
        return [o for o in opponents if o.alive and o.tile != tile
                and max(abs(o.tile[0] - tile[0]), abs(o.tile[1] - tile[1])) <= r]

    def spin_slash(self, unit, skill, name):
        """Hit every enemy in the ring (each its own evasion and crit), then
        the pooled Bonus Damage to random enemies it hit."""
        victims = self.ring_victims(unit, unit.tile, skill, self.opponents(unit))
        dealt, evaded = 0, set()
        self.aoe_targets = len(victims)
        try:
            for v in victims:
                if not v.alive:
                    continue
                crit_pct = self.roll_crit(unit, v, skill)
                ticks = self.hit_ticks(unit, v, skill, crit_pct)
                if self.evades(v):
                    evaded.add(v.uid)
                    lost = evaded_damage(sum(ticks))
                    if lost:
                        self.damage(unit, v, lost, name)
                        dealt += lost
                    continue
                dealt += self.strike(unit, v, skill, name, dodgeable=False, amount=ticks,
                                     crit=crit_pct is not None)
        finally:
            self.aoe_targets = 1
        if not (skill.pool_bonus_percent and skill.pool_bonus_targets and dealt > 0):
            return
        pool = dealt * skill.pool_bonus_percent // 100
        alive = [v for v in victims if v.alive]
        picks = []
        while alive and len(picks) < skill.pool_bonus_targets:
            v = alive.pop(min(len(alive) - 1, int(self.rng.random() * len(alive))))
            picks.append(v)
        stats = unit.stats()
        for v in picks:
            if v.uid in evaded:               # evaded the spin: evades this too
                lost = evaded_damage(pool)
                if lost:
                    self.damage(unit, v, lost, name)
                continue
            # Bonus Damage: already-final damage, so only defense applies.
            if pool > 0:
                self.damage(unit, v, after_defense(pool, defense_of(
                    v.stats(), "physical", unit.weapon, stats)), name)

    def combo_cone(self, skill, tile, target_tile, opponents):
        area = set(area_tiles(skill, tile, target_tile))
        return [o for o in opponents if o.tile in area and o.alive]

    def combo_estimate(self, unit, tile, target, skill, opponents):
        """[(unit, damage)]: the melee target takes every hit and the
        Final Hit; the rest of the cone the Final Hit only."""
        final = self.combo_part(skill, skill.final_percent, final=True)
        hits = []
        for o in self.combo_cone(skill, tile, target.tile, opponents) or [target]:
            dmg = self.hit_amount(unit, o, final)
            if o is target:
                dmg += sum(self.hit_amount(unit, o, self.combo_part(skill, p))
                           for p in skill.combo_hits)
            hits.append((o, dmg))
        if target not in [o for o, _ in hits]:
            hits.append((target, sum(self.hit_amount(unit, target, self.combo_part(skill, p))
                                     for p in skill.combo_hits)))
        return hits

    def divine_combo(self, unit, target, skill, name):
        """The hits on the melee target, each its own attack (evasion,
        crit, on-hit effects); the moment it dies the rest are lost and the
        Final Hit comes at once: every enemy in the cone, then Unarmored
        (after the hit) and Varusa's Divine Form."""
        aim = target.tile
        for percent in skill.combo_hits:
            if not (target.alive and unit.alive):
                break
            self.strike(unit, target, self.combo_part(skill, percent), name)
        if not unit.alive:
            return                            # died mid-combo: no Final Hit
        final = self.combo_part(skill, skill.final_percent, final=True)
        cone = self.combo_cone(skill, unit.tile, aim, self.opponents(unit))
        self.aoe_targets = len(cone)
        try:
            for victim in cone:
                if victim.alive and self.strike(unit, victim, final, name) > 0:
                    if skill.final_unarmored and victim.alive:
                        victim.unarmored = True
        finally:
            self.aoe_targets = 1
        if skill.divine_form and unit.character is not None:
            unit.character.divine_form_floor = self.floor

    def enemy_strike_parts(self, skill):
        """An enemy's multi-hit skill as one plain skill per hit."""
        parts = []
        for percent in skill.strikes * skill.strike_pairs:
            part = self.combo_part(skill, percent)
            part.strikes = None
            parts.append(part)
        return parts

    def enemy_strikes(self, unit, target, skill, name):
        """Each hit on its own: evasion and defense. Earthen (Trial): Staggers
        once if any hit landed."""
        landed = False
        for part in self.enemy_strike_parts(skill):
            if target.alive and unit.alive and self.strike(unit, target, part, name) > 0:
                landed = True
        if landed and target.alive and getattr(unit.enemy, "skill_stagger", 0):
            target.movement.stagger(unit.enemy.skill_stagger)

    def multi_strike_estimate(self, unit, target, skill):
        return self.remember("multi_strike", unit, target, skill, None,
                             lambda: self._multi_strike_estimate(unit, target, skill))

    def _multi_strike_estimate(self, unit, target, skill, crit_pct=None):
        if unit.character is None:
            return sum(self.hit_amount(unit, target, p) for p in self.enemy_strike_parts(skill))
        return sum(sum(self.strike_amount(unit, target, skill, p, crit_pct,
                                          broken=(skill.after_break * i
                                                  + skill.strike_break_before * (i + 1))))
                   + self.holy_true_damage(unit)
                   for i, p in enumerate(skill.strikes * skill.strike_pairs))

    def cross_extra_targets(self, unit, target, skill):
        """Cross Combo (sword): an extra enemy for every 3 Cleave (up to 2), picked
        like Cleave's side targets (same row, nearest first)."""
        if not skill.extra_target_per_cleave or unit.character is None:
            return []
        n = min(skill.max_extra_targets,
                self.unit_cleave(unit) // skill.extra_target_per_cleave)
        if n <= 0:
            return []
        row = target.tile[0]
        hp = [None] * COLUMNS
        for u in self.opponents(unit):
            if u.tile[0] == row:
                hp[u.tile[1]] = u.hp
        return [self.unit_at((row, c)) for c in cleave_targets(hp, target.tile[1], n)]

    def multi_strike(self, unit, victims, skill, name):
        """Each strike is its own attack: evasion, crit (Stagger 1) and
        on-hit effects per strike. Strike 2 triggers the off-hand's on-hit
        effects. Cross Combo: the pair comes strike_pairs times."""
        off = unit.subweapon if unit.character.dual_wielding() else None
        sure = set()                          # took this pair's first hit: can't evade
        for i, percent in enumerate(skill.strikes * skill.strike_pairs):
            second = i % len(skill.strikes) == 1
            if not second:
                sure = set()
            for victim in victims:
                if not (victim.alive and unit.alive):
                    continue
                crit_pct = self.roll_crit(unit, victim, skill)
                if victim.uid not in sure and self.evades(victim):
                    lost = evaded_damage(sum(self.strike_amount(unit, victim, skill, percent,
                                                                crit_pct)))
                    if lost:
                        self.damage(unit, victim, lost, name)
                    continue
                if skill.pair_undodgeable and not second:
                    sure.add(victim.uid)
                if skill.strike_break_before:
                    self.apply_break(victim, "physical_defense", skill.strike_break_before,
                                     unit)
                amount = self.strike_amount(unit, victim, skill, percent, crit_pct)
                if self.strike(unit, victim, skill, name, weapon=off if second else None,
                               dodgeable=False, amount=amount,
                               crit=crit_pct is not None) > 0 and skill.after_break \
                        and victim.alive:
                    self.apply_break(victim, "physical_defense", skill.after_break, unit)

    # --- Debuffs ----------------------------------------------------------
    def on_hit_items(self, attacker, weapon=None):
        """Items whose on-hit mods (Armor Break, Shatter, Poison) a hit uses:
        the weapon it's made with; a main weapon hit (Basic Attacks, Bolt,
        skills, spells) also brings the quiver or mark and the gloves. A
        dagger's Follow Up uses the dagger's own."""
        main = attacker.weapon
        item = weapon or main
        if item is None:
            return []
        items = [item]
        if item is main and attacker.character is not None:
            sub = attacker.character.equipment.get("subweapon")
            if getattr(sub, "subweapon_type", None) in ("quiver", "mark"):
                items.append(sub)
            gloves = attacker.character.equipment.get("gloves")
            if gloves is not None:
                items.append(gloves)
        return items

    def apply_break(self, target, stat, amount, source, more_cycles=0):
        """One Armor Break (PDEF) or Shatter (MDEF) stack: it lasts until
        the end of this Cycle (more_cycles: of a later one, Mys)."""
        target.stat_mods[stat] = target.stat_mods.get(stat, 0) - amount
        if stat == "physical_defense":
            target.armor_broken += amount
        else:
            target.shattered += amount
        target.breaks.append((stat, amount, source.uid, self.cycles + more_cycles))

    def expire_breaks(self, done):
        """Take off the break stacks `done(entry)` says are over."""
        for unit in self.units:
            keep = []
            for entry in unit.breaks:
                if not done(entry):
                    keep.append(entry)
                    continue
                stat, amount = entry[0], entry[1]
                unit.stat_mods[stat] = unit.stat_mods.get(stat, 0) + amount
                if stat == "physical_defense":
                    unit.armor_broken -= amount
                else:
                    unit.shattered -= amount
            unit.breaks = keep


    def debuffs(self, unit):
        """The debuffs on a unit: Stun, Poison, Burn (pooled fire), Stagger,
        Armor Break, Earth affinity's mark."""
        found = []
        if unit.stunned:
            found.append("stun")
        if unit.poison:
            found.append("poison")
        if self.burn.pooled.get(unit.uid, 0) > 0:
            found.append("burn")
        if unit.bleed:
            found.append("bleed")
        if unit.movement.staggered:
            found.append("stagger")
        if unit.armor_broken:
            found.append("armor break")
        if unit.unarmored:
            found.append("unarmored")
        if unit.disoriented:
            found.append("disoriented")
        if unit.slowed:
            found.append("slowness")
        if unit.barrierless:
            found.append("barrierless")
        if unit.shattered:
            found.append("shatter")
        if unit.earth_marked:
            found.append("earth mark")
        if unit.scorched:
            found.append("scorch")
        if unit.windswept:
            found.append("windswept")
        if unit.sluggish:
            found.append("sluggish")
        if unit.waterlogged:
            found.append("waterlogged")
        if unit.concussed:
            found.append("concussion")
        if self.ocean_value(self.foe_side(unit), "drowning_percent"):
            found.append("drowning")
        return found

    def purify(self, unit):
        """Remove every debuff from the unit."""
        for name in CURABLE:
            self.cure(unit, name)

    def cure(self, unit, name):
        """Remove one debuff (a name from CURABLE), all of it."""
        if name in FLAG_DEBUFFS:
            attr, off = FLAG_DEBUFFS[name]
            setattr(unit, attr, off)
            if name == "disoriented":
                unit.disoriented_until = 0
        elif name == "poison":
            unit.poison = []
        elif name == "burn":
            self.burn.pooled.pop(unit.uid, None)
            self.burn.boosted.pop(unit.uid, None)
        elif name == "stagger":
            unit.movement.staggered = 0
        else:                                 # Armor Break / Shatter: the defense is back
            attr, stat = (("armor_broken", "physical_defense") if name == "armor break"
                          else ("shattered", "magical_defense"))
            if getattr(unit, attr):
                unit.stat_mods[stat] = unit.stat_mods.get(stat, 0) + getattr(unit, attr)
                setattr(unit, attr, 0)
            unit.breaks = [b for b in unit.breaks if b[0] != stat]
        if name == "concussion":
            unit.movement.on_stagger = None

    def heal_unit(self, unit, patient, skill, middle=False, stats=None):
        """`unit`'s healing spell lands on an ally."""
        healed = unit.character.heal_amount(
            skill, unit.stats() if stats is None else stats, patient.max_hp, middle)
        self.summary.heal(unit.uid, min(healed, patient.max_hp - patient.hp))
        patient.hp = min(patient.max_hp, patient.hp + healed)
        if skill.stagger_cure_all:
            patient.movement.staggered = 0
        elif skill.stagger_cure:
            patient.movement.staggered = max(0, patient.movement.staggered - skill.stagger_cure)
        for _ in range(skill.heal_cures):
            found = [name for name in self.debuffs(patient) if name in CURABLE]
            if found:
                self.cure(patient, self.rng.choice(found))
        if skill.heal_blesses:
            patient.blessed = True

    def heal_area(self, unit, skill, center):
        """The allies a Mass Heal on this center heals (no golems)."""
        area = centered_area_tiles(skill, center)
        return [u for u in self.friends(unit) if u.alive and u.tile in area and not u.is_golem]

    def cast_purify(self, caster, target, skill):
        """The spell: now, and again at the ends of the next cleanse_repeats
        Cycles (a new cast on the same ally starts over)."""
        self.apply_purify(target, skill)
        if skill.cleanse_repeats:
            self.purifies[caster.uid, target.uid] = [
                target, skill, self.cycles + 1, self.cycles + skill.cleanse_repeats]

    def apply_purify(self, target, skill):
        """Debuffs off, then HP and MP back and Blessed (a golem can't be
        healed: debuffs only)."""
        self.purify(target)
        if target.is_golem:
            return
        percent = skill.cleanse_restore
        target.hp = min(target.max_hp, target.hp + target.max_hp * percent // 100)
        target.mp = min(target.max_mp, target.mp + target.max_mp * percent // 100)
        if skill.heal_blesses:
            target.blessed = True

    def purify_repeats(self):
        """Cycle End: Purify's later times."""
        for target, skill, start, last in self.purifies.values():
            if target.alive and start <= self.cycles <= last:
                self.apply_purify(target, skill)
        self.purifies = dict((k, p) for k, p in self.purifies.items()
                             if p[0].alive and self.cycles < p[3])

    def purify_plans(self, unit):
        """Purify on the ally who needs it most: stunned first, then
        Poison, Burn or Bleed (Stagger / Armor Break alone aren't worth 50 MP)."""
        skills = [s for s in unit.usable_skills() if s.cleanse]
        if not skills:
            return []
        worth = [u for u in self.friends(unit)
                 if set(self.debuffs(u)) & {"stun", "poison", "burn", "bleed"}]
        if not worth:
            return []
        patient = min(worth, key=lambda u: ("stun" not in self.debuffs(u), u.hp))
        plans = []
        for tile, path in self.reachable(unit).items():
            if patient.tile in unit.heal_tiles(tile) or patient is unit:
                plans.extend(Plan(s, tile, path, heal_target=patient) for s in skills)
        return plans

    # --- Aggro ------------------------------------------------------------
    def holds_aggro(self, unit):
        """True if an enemy is under this unit's Aggro."""
        return any(getattr(o, "aggro_on", None) == unit.uid and o.aggro_turns > 0
                   for o in self.opponents(unit))

    def aggro_plans(self, unit, tile, path=()):
        """Taunt / Provoking Cry plans from `tile`, on enemies not already
        under this unit's Aggro."""
        plans = []
        fresh = [o for o in self.opponents(unit)
                 if not (getattr(o, "aggro_on", None) == unit.uid and o.aggro_turns > 0)]
        for s in unit.usable_skills():
            if not s.aggro or not s.aggro_reach:
                continue
            caught = [o for o in fresh if in_aggro_reach(s, tile, o.tile)]
            if not caught:
                continue
            if s.aggro_ring:
                plans.append(Plan(s, tile, list(path), aggro_targets=caught))
            else:
                plans.extend(Plan(s, tile, list(path), target=o, aggro_targets=[o])
                             for o in caught)
        return plans

    def pick_aggro(self, unit, plans, prefer=None):
        """Provoking Cry if it catches 2+ enemies, else Taunt on `prefer`
        (Guardian: the threat to its ward) or the hardest hitter."""
        if not plans:
            return None
        cries = [p for p in plans if p.skill.aggro_ring and len(p.aggro_targets) >= 2]
        if cries:
            return max(cries, key=lambda p: len(p.aggro_targets))
        taunts = [p for p in plans if not p.skill.aggro_ring]
        if not taunts:
            return None
        for p in taunts:
            if p.target is prefer:
                return p
        return max(taunts, key=lambda p: (p.target.stats().get("physical_damage", 0) +
                                          p.target.stats().get("magical_damage", 0),
                                          -p.target.hp))

    def block(self, target):
        """Block: a hit that lands is Blocked on a Block Chance roll and
        loses Block Damage Reduction % of its damage (every tick). Returns
        that %, or 0."""
        if target.character is None or target.charge is not None:
            return 0
        stats = target.stats()
        chance = stats.get("block_chance", 0)
        if chance <= 0:
            return 0
        if chance >= 100 or self.rng.random() * 100 < chance:
            self.blocks[target.uid] = self.blocks.get(target.uid, 0) + 1
            return stats.get("block_reduction", 0)
        return 0

    def evades(self, target):
        """Evasion roll. No evading while in Parry Stance (Vengeance Parry
        is a Parry Stance that's always up)."""
        if target.charge is not None:
            return False                      # charging: no passive actions either
        if getattr(target, "parry", None) or self.has_gear_effect(target, "vengeance_parry"):
            return False
        acting = getattr(self, "acting", None)
        if acting is not None and target.side != acting.side:
            holy = acting.holy_state()
            if holy is not None and holy.holy_slowness:
                target.slowed = True          # Holy Sword: Slowness before the roll
        evaded = evades(target.stats().get("evasion", 0), self.rng)
        if evaded and acting is not None and target.side != acting.side:
            self.summary.miss(acting.uid)
        if evaded and target.provoking is not None:
            self.evaded_by.append(target)     # Provoking Stance answers it too
        return evaded

    def has_gear_effect(self, unit, name):
        return unit.character is not None and any(
            item.effects(name) for item in unit.character.equipment.values() if item is not None)

    def lords_presence(self):
        """Cycle Start: each living wearer of Lord's Presence stuns 1 random
        enemy for the Cycle, anywhere on the map. Not with only 1 enemy
        left, and never the enemy it stunned last."""
        for unit in [u for u in self.units if u.alive]:
            if not self.has_gear_effect(unit, "lords_presence"):
                continue
            foes = [u for u in self.opponents(unit) if u.alive]
            if len(foes) < 2:
                continue
            pool = [u for u in foes if u.uid != self.presence_last.get(unit.uid)
                    and self.can_stun(u)]
            if not pool:
                continue
            victim = pool[min(len(pool) - 1, int(self.rng.random() * len(pool)))]
            self.stun(victim, 1)                          # skips its turn this Cycle
            self.presence_last[unit.uid] = victim.uid

    def can_stun(self, unit):
        """False if the unit is stun immune (some bosses), already stunned,
        or in the Cycle right after a stunned turn."""
        if unit.enemy is not None and getattr(unit.enemy, "stun_immune", False):
            return False
        return not unit.stunned and self.cycles >= unit.stun_free_from

    def concuss(self, unit):
        """Concussion, until Cycle End: checked now and at every Stagger."""
        unit.concussed = True
        unit.movement.on_stagger = lambda: self.check_concussion(unit)
        return self.check_concussion(unit)

    def check_concussion(self, unit):
        """If Stagger leaves the unit no Movement for its next turn, it's
        Stunned (usual Stun rules). Returns True if it was."""
        if not unit.movement.staggered or unit.stats().get("movement", 0) <= 0:
            return False                      # not the Stagger's doing
        return self.movement_left(unit) == 0 and self.stun(unit, 1)

    def movement_left(self, unit, more=0):
        """Its Movement next turn, after Stagger (`more` on top) and Sluggish."""
        left = max(0, unit.stats().get("movement", 0) - unit.movement.staggered - more)
        return left // 2 if unit.sluggish else left

    def would_concuss(self, plan):
        """How many enemies this plan's Concussion would Stun (CRITs not
        counted)."""
        if not plan.skill.concussion or plan.target is None:
            return 0
        if plan.skill.all_enemies:            # Earthquake
            return sum(1 for v, _ in plan.hits if self.would_concuss_one(plan.skill, v))
        return int(self.would_concuss_one(plan.skill, plan.target))

    def would_concuss_one(self, skill, target):
        skill = self.with_hits(skill, target)
        lost = skill.stagger + skill.landed_stagger
        if skill.stagger_every_hits:
            more = skill.hit_count // skill.stagger_every_hits
            lost += more + skill.extra_stagger if more else 0
        return (skill.concussion and self.can_stun(target)
                and (lost or target.movement.staggered) > 0
                and target.stats().get("movement", 0) > 0
                and self.movement_left(target, lost) == 0)

    def stun(self, unit, turns):
        """Stun for this many of its turns, if it can be stunned. Returns
        True if it was."""
        if turns <= 0 or not self.can_stun(unit):
            return False
        unit.stunned = turns
        return True

    def vengeance_parry(self, target, attacker):
        """Once per attack on a Vengeance Parry wearer: pay the HP cost, then
        counterattack like Parry (moving into range first with a melee
        weapon, ignoring Movement; it stays there)."""
        key = (self.attack_serial, attacker.uid, target.uid)
        if key in self.vengeance_seen or not target.alive or not attacker.alive:
            return
        self.vengeance_seen.add(key)
        target.hp = max(1, target.hp - target.max_hp * VENGEANCE_HP_COST_PERCENT // 100)
        target.max_hp = max(0, target.max_hp - VENGEANCE_MAX_HP_COST)
        target.hp = min(target.hp, target.max_hp)
        if target.max_hp == 0:
            self.damage(None, target, target.hp, "Vengeance Parry")
            return
        if is_melee(target) and attacker.tile not in target.range_tiles(target.tile):
            taken = self.occupied(exclude=target)
            spots = [(r, c) for r in range(ROWS) for c in range(COLUMNS)
                     if (r, c) not in taken and attacker.tile in target.range_tiles((r, c))]
            if spots:
                here = target.tile
                target.tile = min(spots, key=lambda t: (abs(t[0] - here[0]) + abs(t[1] - here[1]), t))
        self.counterattack(target, attacker, VENGEANCE_COUNTER_PERCENT)

    def bloodthirst(self, unit):
        """A kill by a Bloodthirst wearer: +1 stack (to 250), -2 max HP now."""
        c = unit.character
        if c is None or not unit.alive or not c.implicit_total("bloodthirst"):
            return
        stacks = getattr(c, "bloodthirst_stacks", 0)
        if stacks >= BLOODTHIRST_MAX_STACKS:
            return
        c.bloodthirst_stacks = stacks + 1
        unit.max_hp = max(0, unit.max_hp - BLOODTHIRST_MAX_HP)
        unit.hp = min(unit.hp, unit.max_hp)
        if unit.max_hp == 0:
            self.damage(None, unit, unit.hp, "Bloodthirst")

    def worlds_time(self, unit):
        """The World's Time: the wearer dies once 3 Cycles have passed,
        checked at its Turn End; the timer starts over every battle. A unit
        that dies this way can't be revived (no_revive)."""
        if (unit.alive and self.cycles >= WORLDS_TIME_CYCLES
                and self.has_gear_effect(unit, "worlds_time")):
            unit.no_revive = unit.character.no_revive = True
            unit.immortal_cycle = None        # nothing saves it
            unit.hp = 0
            self.summary.death(unit.uid, "The World's Time", "The World's Time")

    def immortality(self, unit):
        """Immortality: fatal damage leaves the wearer at 1 HP, and it can't
        die for the rest of the Cycle. Cooldown 1 floor: the character's
        immortality_ready is spent here and refreshed by the dungeon run
        when the next floor starts. Enemies: the passive Save Me!, once a
        battle."""
        if unit.immortal_cycle == self.cycles:
            unit.hp = 1
        elif unit.character is None:
            if unit.enemy is not None and unit.enemy.save_me and unit.save_me_ready:
                unit.save_me_ready = False
                unit.immortal_cycle = self.cycles
                unit.hp = 1
        elif (getattr(unit.character, "immortality_ready", True)
              and self.has_gear_effect(unit, "immortality")):
            unit.character.immortality_ready = False
            unit.immortal_cycle = self.cycles
            unit.hp = 1

    def save_me(self):
        """Cycle Start: Save Me! heals whoever it kept alive last Cycle."""
        for unit in self.units:
            if (unit.alive and unit.enemy is not None and unit.enemy.save_me
                    and unit.immortal_cycle is not None
                    and unit.immortal_cycle == self.cycles - 1):
                unit.hp = min(unit.max_hp, unit.hp + unit.max_hp * unit.enemy.save_me // 100)

    def finisher(self, attacker, target):
        """Finisher: after a hit from a character with it, an enemy (bosses
        included) at or below that % of its max HP dies."""
        if attacker is None or attacker.character is None or not target.alive \
                or target.enemy is None:
            return
        gear = [item for item in attacker.character.equipment.values() if item is not None]
        pct = max([v for item in gear for v in item.effects("finisher")] or [0])
        if pct:                    # +% Finisher Threshold (Caera's Butchering Axe)
            pct += sum(v for item in gear for v in item.effects("finisher_threshold"))
        if pct and target.hp * 100 <= target.max_hp * pct:
            self.damage(attacker, target, target.hp, "Finisher")

    def thorns(self, unit, attacker, taken, skill=None):
        """Thorns: unit's gear deals this % of the damage it took (after
        defense, Block and Parry) back to the attacker, as true damage
        (rounded down). Melee attacks only (no ranged, no spells); an evade
        takes nothing, so it returns nothing. Thorns damage doesn't trigger
        Thorns; enemies don't have Thorns."""
        if (attacker is None or attacker is unit or unit.character is None
                or not attacker.alive or taken <= 0 or not is_melee(attacker)
                or (skill is not None and skill.category == SPELL)):
            return
        pct = sum(v for item in unit.character.equipment.values() if item is not None
                  for v in item.effects("thorns"))
        back = true_damage(taken * pct // 100)
        if back:
            self.damage(unit, attacker, back, "Thorns")

    def earth_affinity(self, unit, victim, skill):
        """Elemental Affinity (Earth): enemies its spells Stagger take more."""
        if (skill.category == SPELL and unit.character is not None
                and unit.character.perk_flag("earth_affinity")):
            victim.earth_marked = EARTH_AFFINITY_PERCENT

    def water_affinity(self, unit, victim, skill):
        """Elemental Affinity (Water): each push of a water spell Staggers 1."""
        if (skill.category == SPELL and skill.element == "water"
                and not self.has_gear_effect(victim, "unmovable")
                and unit.character is not None
                and unit.character.perk_flag("water_affinity")):
            victim.movement.stagger(1)

    def push(self, attacker, victim, origin, distance, step=None, percent=0):
        """Knockback away from `origin`. On a Waterlogged victim every tile it
        couldn't move (a unit, the edge, or it's Unmovable) hurts."""
        end, short = self.push_result(victim, origin, distance, step)
        victim.tile = end
        if victim.waterlogged and short:
            for tick in self.waterlogged_ticks(attacker, victim, short, percent):
                if tick > 0:
                    self.damage(attacker, victim, tick, "Waterlogged")

    def push_result(self, victim, origin, distance, step=None, occupied=None):
        """(where it ends up, how many tiles short). A diagonal step is 1."""
        if self.has_gear_effect(victim, "unmovable"):
            return victim.tile, distance
        if occupied is None:
            occupied = self.occupied(exclude=victim)
        end = knockback(origin, victim.tile, distance, occupied, step)
        return end, distance - max(abs(end[0] - victim.tile[0]), abs(end[1] - victim.tile[1]))

    def scatter_push(self, unit, victim, center, middle, skill):
        """Water Ball: 1 tile straight away from the center (corners go
        diagonally); the enemy on it (middle) 2 tiles in a random direction."""
        if middle:
            step = SCATTER_STEPS[int(self.rng.random() * len(SCATTER_STEPS))]
            self.push(unit, victim, None, self.push_tiles(unit, skill, 2), step)
        else:
            self.push(unit, victim, None, self.push_tiles(unit, skill, 1),
                      (victim.tile[0] - center[0], victim.tile[1] - center[1]))

    def tidal_wave(self, unit, victims, skill):
        """Tidal Wave: everyone hit is Waterlogged, then pushed one after
        another, each its own distance and one of the 8 directions."""
        for v in victims:
            v.waterlogged = v.waterlogged or v.alive
        for v in victims:
            if v.alive:
                step = SCATTER_STEPS[int(self.rng.random() * len(SCATTER_STEPS))]
                more = int(self.rng.random() * 2)
                self.push(unit, v, None, self.push_tiles(unit, skill) + more, step)
                self.water_affinity(unit, v, skill)

    def count_random_walls(self, unit, plan):
        """count_walls for Tidal Wave: the average of every direction and
        distance, with everyone where they are now."""
        tiles = self.push_tiles(unit, plan.skill)
        hits = []
        for v, d in plan.hits:
            if d < v.hp:
                shorts = [self.push_result(v, None, n, step)[1]
                          for n in (tiles, tiles + 1) for step in SCATTER_STEPS]
                plan.walls[v.uid] = self.average_wall(unit, v, d, shorts)
                d += plan.walls[v.uid]
            hits.append((v, d))
        plan.hits = hits

    def average_wall(self, unit, v, damage, shorts):
        """The average Waterlogged damage of equally likely pushes; never
        enough to count as a sure kill by luck."""
        worth = dict((n, sum(self.waterlogged_ticks(unit, v, n)) if n else 0) for n in set(shorts))
        wall = sum(worth[n] for n in shorts) // len(shorts)
        if damage + min(worth.values()) < v.hp:
            wall = min(wall, v.hp - 1 - damage)
        return wall

    def count_scatter_walls(self, unit, plan):
        """count_walls for Water Ball: the center's is the average of the 8
        directions (never enough to count as a sure kill by luck)."""
        if not any(v.waterlogged and d < v.hp for v, d in plan.hits):
            return
        hits = []
        others = set(self.occupied()) - set(v.tile for v, _ in plan.hits)
        others.discard(unit.tile)
        others.add(plan.tile)
        ends = set()
        for v, d in plan.hits:                # the outer ones go first
            if d < v.hp and v.tile != plan.center:
                step = (v.tile[0] - plan.center[0], v.tile[1] - plan.center[1])
                end, short = self.push_result(v, None, self.push_tiles(unit, plan.skill, 1),
                                              step, others)
                ends.add(end)
                if v.waterlogged and short:
                    plan.walls[v.uid] = sum(self.waterlogged_ticks(unit, v, short))
                    d += plan.walls[v.uid]
            hits.append((v, d))
        for i, (v, d) in enumerate(hits):
            if v.waterlogged and d < v.hp and v.tile == plan.center:
                shorts = [self.push_result(v, None, self.push_tiles(unit, plan.skill, 2), step,
                                           others | ends)[1]
                          for step in SCATTER_STEPS]
                wall = plan.walls[v.uid] = self.average_wall(unit, v, d, shorts)
                hits[i] = (v, d + wall)
        plan.hits = hits

    def pushes_closer(self, unit, plan):
        """Would Water Ball bring a surviving enemy closer to its party?"""
        if plan.skill is None or not plan.skill.scatter:
            return False
        party = [plan.tile if u is unit else u.tile for u in self.friends(unit)]
        near = lambda t: min(abs(t[0] - a[0]) + abs(t[1] - a[1]) for a in party)
        for v, d in plan.hits:
            if d < v.hp and v.tile != plan.center:
                end = self.push_result(v, None, self.push_tiles(unit, plan.skill, 1),
                                       (v.tile[0] - plan.center[0],
                                        v.tile[1] - plan.center[1]))[0]
                if near(end) < near(v.tile):
                    return True
        return False

    def waterlogged_ticks(self, attacker, victim, short, percent=0):
        """WATERLOGGED_PERCENT (or the skill's own) of the pusher's MATK per tile, no limit: water
        damage, one hit; no CRIT, can't be evaded."""
        percent = max(percent, WATERLOGGED_PERCENT, self.ocean_value(
            self.foe_side(victim), "ocean_waterlogged_percent"))      # the highest
        return self.remember("waterlogged", attacker, victim, WATERLOGGED_HIT, percent * short,
                             lambda: self.waterlogged_hit(attacker, victim, percent * short))

    def waterlogged_hit(self, attacker, victim, percent):
        estimating, self.estimating = getattr(self, "estimating", False), True
        try:                                  # spends no MP (Conduit-Booster)
            return self.hit_ticks(attacker, victim, WATERLOGGED_HIT.at_percent(percent), None)
        finally:
            self.estimating = estimating

    def count_jet_walls(self, unit, plan):
        """count_walls for Water Jet: push after push, every hit landing."""
        skill, (victim, damage) = plan.skill, plan.hits[0]
        if damage >= victim.hp or not (victim.waterlogged or skill.waterlogged):
            return
        home, here, wall = unit.tile, victim.tile, 0
        unit.tile = plan.tile
        try:
            for i in range(skill.hit_count):
                victim.tile, short = self.push_result(victim, plan.tile,
                                                      self.push_tiles(unit, skill))
                if short and (victim.waterlogged or i):
                    wall += sum(self.waterlogged_ticks(unit, victim, short,
                                                       skill.waterlogged_percent))
        finally:
            unit.tile, victim.tile = home, here
        if wall:
            plan.walls[victim.uid] = wall
            plan.hits = [(victim, damage + wall)]

    def count_walls(self, unit, plan):
        """Add what Waterlogged would deal to a push plan's hits (sure if the
        hit lands; plan.walls: apart, as it can't CRIT)."""
        skill, home = plan.skill, unit.tile
        if skill.scatter:
            self.count_scatter_walls(unit, plan)
            return
        if skill.random_push:
            self.count_random_walls(unit, plan)
            return
        if skill.hit_count:
            self.count_jet_walls(unit, plan)
            return
        hits = []
        unit.tile = plan.tile
        try:
            for v, d in plan.hits:
                if (v.waterlogged or skill.waterlogged_before) and d < v.hp:
                    short = self.push_result(v, plan.tile, self.push_tiles(unit, skill))[1]
                    if short:
                        plan.walls[v.uid] = sum(self.waterlogged_ticks(unit, v, short))
                        d += plan.walls[v.uid]
                hits.append((v, d))
        finally:
            unit.tile = home
        plan.hits = hits

    def set_off_windswept(self, unit):
        """Any wind damage on a Windswept enemy: its skill comes later."""
        storm = self.in_storm(unit)           # always on, and no limit on delays
        unit.windswept = 1 if storm else 0
        if unit.enemy is not None:
            unit.skill_timer.delay(again=storm)

    def barrier_hit(self, barrier, attacker):
        """Wind Barrier's damage back: wind MATK damage from its caster; no
        CRIT; evadable below level 20. Not an attack (no meter, no on-hit
        effects)."""
        caster, skill = barrier.caster, barrier.hit
        caster.stats = lambda weapon=None: barrier.stats     # as at the cast
        self.estimating = True                # spends no MP (Conduit-Booster)
        try:
            ticks = self.hit_ticks(caster, attacker, skill, None)
        finally:
            self.estimating = False
            del caster.stats
        if not skill.undodgeable and self.evades(attacker):
            lost = evaded_damage(sum(ticks))
            if lost:
                self.damage(caster, attacker, lost, skill.name)
            return
        for tick in ticks:
            if tick > 0:
                self.damage(caster, attacker, tick, skill.name)
        if not attacker.alive:
            return
        if attacker.windswept and sum(ticks) > 0:
            self.set_off_windswept(attacker)
        for stat, amount in zip(("physical_defense", "magical_defense"), skill.barrier_breaks):
            if amount:
                self.apply_break(attacker, stat, amount, caster)

    def barrier_plan(self, unit, ally, tiles=None):
        """Wind Barrier on `ally` (from `tiles`), or None: it's up past this
        Cycle, or nothing about it would help against these enemies."""
        if unit.character is None:
            return None
        skill = next((s for s in unit.usable_skills() if s.barrier_cycles), None)
        if skill is None or (ally.barrier() is not None and ally.wind_barrier.until > self.cycles):
            return None
        if not skill.barrier_reduction and not any(is_melee(o) for o in self.opponents(unit)):
            return None
        spots = [(len(path), -tile[1], tile, path) for tile, path in self.reachable(unit).items()
                 if (tiles is None or tile in tiles)
                 and (ally is unit or ally.tile in unit.heal_tiles(tile))]
        if not spots:
            return None
        _, _, tile, path = min(spots, key=lambda s: s[:3])
        return Plan(skill, tile, path, heal_target=ally)

    def likely_target(self, unit):
        """The ally (itself too) most likely to be attacked: the one holding
        Aggro, else the one most enemies are after - melee ones first. An
        enemy keeps its target until it dies, then takes the lowest HP."""
        friends = [u for u in self.friends(unit) if u.alive]
        weakest = min(friends, key=lambda u: (u.hp, -u.tile[1]))
        after = dict((u.uid, [0, 0]) for u in friends)
        for o in self.opponents(unit):
            prey = o.lock if o.lock is not None and o.lock.uid in after else weakest
            after[prey.uid][0 if is_melee(o) else 1] += 1
        return min(friends, key=lambda u: (not self.holds_aggro(u), -after[u.uid][0],
                                           -after[u.uid][1], u.hp))

    def counterattack(self, unit, attacker, percent, armor_break=0):
        """Parry's counterattack: percent% of PATK (weapon ATK included) on
        the attacker, whatever its range. A Special Attack: it can crit and
        be evaded, and doesn't add the Extra Attack stat to the meter (Parry
        adds Skill Extra Attack: parry_extra_attack). armor_break: goes on
        first, if the counterattack isn't evaded."""
        if not unit.alive or not attacker.alive:
            return
        stats = unit.stats()
        crit = is_crit(stats.get("crit_rate", 0), self.rng)

        def ticks():
            return hit_ticks(stats, attacker.stats(), "physical", unit.weapon,
                             stat_percent=percent,
                             crit_damage_percent=stats.get("crit_damage", 0) if crit else None)
        if armor_break:
            if self.evades(attacker):
                lost = evaded_damage(sum(ticks()))
                if lost:
                    self.damage(unit, attacker, lost, "Parry")
                return
            self.apply_break(attacker, "physical_defense", armor_break, unit)
        self.strike(unit, attacker, None, "Parry", dodgeable=not armor_break,
                    amount=ticks(), crit=crit)

    def provoking_counter(self, target, attacker, melee):
        """Provoking Stance answers an attack, evaded or not: once per attack."""
        stance = target.provoking
        if (attacker is None or not target.alive or not attacker.alive
                or not (melee or stance.provoke_ranged)):
            return
        key = (self.attack_serial, attacker.uid, target.uid)
        if key != self.provoked:
            self.provoked = key
            self.counterattack(target, attacker, stance.provoke_counter)
            self.parry_extra_attack(target)

    def parry_extra_attack(self, unit):
        """Parry's counterattack adds the Skill Extra Attack stat to the
        meter (no other non-attack skill does). It's not its turn, so a full
        meter pays out at its next gain, like a dagger's Follow Up."""
        if unit.character is not None and uses_extra_attack_meter(unit.weapon_type):
            unit.meter.fill += max(0, unit.stats().get("skill_extra_attack", 0))

    def focused_slash(self, unit, victims, amount):
        """Focused Slash: extra damage on every target hit (main and side)
        for each Cleave that found nobody to hit (50% of the attack's damage
        each, capped)."""
        if unit.character is None:
            return 0
        cap = unit.character.focused_slash_cap()
        excess = max(0, self.unit_cleave(unit) - len(victims))
        return amount * FOCUSED_SLASH_PERCENT * min(cap, excess) // 100

    def with_focused_slash(self, unit, victims, tick):
        """The tick with Focused Slash's extra; its 5% floor grows with it."""
        floor = getattr(tick, "floor", 0)
        return Tick(tick + self.focused_slash(unit, victims, tick),
                    floor + self.focused_slash(unit, victims, floor))

    # --- plans -----------------------------------------------------------
    def plans(self, unit, tiles=None, divine_only=False):
        """Every attack plan from the tiles it can get to (or `tiles`).
        Divine skills only where divine_ok allows; divine_only: just the
        Divine skills' plans, unfiltered (save_plan)."""
        if self.memo is None:
            return self.work_out_plans(unit, tiles, divine_only)
        key = ("plans", unit.uid, unit.tile, None if tiles is None else frozenset(tiles),
               divine_only, unit.movement.left, unit.soaring, unit.holy_state(),
               unit.mp, unit.stealthed,           # (Stealth's "what if" changes both)
               unit.character.divine_barrage if unit.character is not None else None,
               frozenset(self.wall_tiles))
        if key not in self.memo:
            self.memo[key] = self.work_out_plans(unit, tiles, divine_only)
        return list(self.memo[key])

    def work_out_plans(self, unit, tiles, divine_only):
        reach = self.reachable(unit)
        if tiles is not None:
            reach = dict((t, p) for t, p in reach.items() if t in tiles)
        opponents = self.opponents(unit)
        basic = unit.basic_skill()
        skills = [s for s in unit.usable_skills() if s.damage_type is not None
                  and (divine_only or not s.favour_max
                       or unit.character.irene_favour >= s.favour_max)]
        # (A Spear Dance waits for full Favour, except to save an ally.)
        if divine_only:
            basic, skills = False, [s for s in skills if s.divine]   # False: no Basic Attacks
            if not skills:
                return []
        plans = []
        home = unit.tile
        # Whole-battlefield skills: once, from where it stands (or the tile
        # it has to act from: a Guardian's blocking tile).
        cast_from = home if home in reach or not reach else min(reach)
        for tile, path in reach.items():
            unit.tile = tile                  # damage depends on where it stands (Backstab)
            try:
                plans.extend(self._plans_from(unit, tile, path, opponents, basic, skills,
                                              cast_from))
            finally:
                unit.tile = home
        for p in plans:
            if p.skill is not None and p.skill.knockback and p.hits:
                self.count_walls(unit, p)
        if divine_only:
            return [p for p in plans if p.skill is not None and p.skill.divine]
        plans = [p for p in plans if p.skill is None or not p.skill.divine
                 or self.divine_ok(unit, p)]
        others = set(u.uid for p in plans if p.skill is None or not p.skill.stance_max
                     for u, d in p.hits if d >= u.hp)
        plans = [p for p in plans if p.skill is None or not p.skill.stance_max
                 or self.stance_ok(unit, p, others)]
        plans = self.keep_reserve(unit, self.keep_barrage(unit, plans))
        if self.grounds:
            # Off burning tiles if it can attack from another; no recast on a
            # tile that still burns for 2+ Cycles, unless it kills.
            burning = self.burning_for(unit)
            safe = [p for p in plans if p.tile not in burning] if burning else plans
            plans = [p for p in safe or plans
                     if p.skill is None or not p.skill.ground_cycles or p.kills
                     or p.target.tile not in self.grounds
                     or not self.grounds[p.target.tile].lasts()]
        storm = self.typhoons.get(unit.uid)
        if storm is not None and storm.hits < storm.cast.typhoon_hits:
            plans = [p for p in plans if p.skill is None or not p.skill.typhoon_hits]
        saving = self.blessing_reserve(unit) or self.launch_reserve(unit)    # MP kept for an ultimate
        if saving:
            plans = [p for p in plans if p.is_basic or p.skill is None
                     or unit.mp - unit.character.skill_mp_cost(p.skill) >= saving]
        return plans

    def keep_barrage(self, unit, plans):
        """Aggressive and Focus with a bow: skills never add Barrage, so one
        delays the stacks. Drop a skill unless it kills or beats the Barrage
        attack it delays: the last Basic Attack this target would take."""
        if (unit.character is None or unit.weapon_type != "bow"
                or unit.strategy not in ("aggressive", "focus")):
            return plans
        gain, cap, _ = unit.barrage_stats()
        if unit.blessing():
            shots = self.blessed_shots(unit, plans, gain, cap)
            if shots is not None:
                return shots
        delayed = {}

        # Arrow Rain on one enemy: only with the MP left for the buffs (Focus,
        # Sharpshooter) for the rest of the fight, which do more there.
        c = unit.character
        buffs = 0
        if any(p.skill is not None and p.skill.rain_hits and len(p.hits) == 1 for p in plans):
            buffs = self.buffs_mp(unit)

        def worth(p):
            if (p.is_basic or p.skill is None or p.kills or p.target is None
                    or p.skill.divine or p.skill.damage_type is None):
                return True
            target = p.target
            if (p.skill.rain_hits and len(p.hits) == 1
                    and unit.mp - c.skill_mp_cost(p.skill) < buffs):
                return False
            if (p.skill.skill_barrage >= gain
                    and unit.barrage.last_target in [u.uid for u, _ in p.hits]):
                # Skill Barrage builds the stacks as fast: nothing is delayed.
                return p.total_damage > (self.barrage_hits(unit, target)
                                         * self.hit_amount(unit, target, None))
            if target.uid not in delayed:
                hit = max(1, self.hit_amount(unit, target, None))
                hits, hp = self.barrage_hits(unit, target), target.hp
                while hp > hits * hit and hits < cap and gain > 0:
                    hp -= hits * hit
                    hits = min(hits + gain, cap)
                delayed[target.uid] = hits * hit
            return p.total_damage > delayed[target.uid]
        return [p for p in plans if worth(p)]

    def stance_reserve(self, unit):
        """(Pierce the Heavens, its MP cost) while Aggressive or Focus is
        saving MP for a cast: from the start of battle, if it can pay for one."""
        if (unit.character is None or unit.strategy not in ("aggressive", "focus")
                or unit.hps < RESERVE_FROM_HPS):
            return None, 0
        for skill in unit.character.ready_skills():
            if skill.stance_max:
                cost = unit.character.skill_mp_cost(skill)
                return (skill, cost) if unit.mp >= cost else (None, 0)
        return None, 0

    def keep_reserve(self, unit, plans):
        """Drop skills that would leave too little MP for Pierce the Heavens.
        Not when the skill kills, when a full Pierce would be majorly
        overkill on its target, or when using the skill kills the target
        before the HPS would be full."""
        pierce, cost = self.stance_reserve(unit)
        if pierce is None:
            return plans
        full = pierce.with_stance(pierce.stance_max)
        gain = unit.stats().get("extra_attack", 0)
        missing = 10 * (pierce.stance_max - unit.hps) - unit.meter.fill
        build = 0 if missing <= 0 else (-(-missing // gain) if gain > 0 else 10 ** 6)
        overkill = {}

        def allowed(p):
            if p.is_basic or p.skill is None or p.skill.stance_max or p.kills:
                return True
            mp_cost = unit.character.skill_mp_cost(p.skill)
            if unit.mp - mp_cost >= cost:
                return True
            victim = p.target or (p.hits[0][0] if p.hits else None)
            if victim is None:
                return True
            if victim.uid not in overkill:
                overkill[victim.uid] = (self.hit_amount(unit, victim, full)
                                        > STANCE_OVERKILL * victim.hp)
            if overkill[victim.uid]:
                return True
            damage = dict((u.uid, d) for u, d in p.hits).get(victim.uid, 0)
            if damage <= 0:
                return False
            uses = -(-victim.hp // damage)        # to kill it with this alone
            return uses <= build and (not mp_cost or uses * mp_cost <= unit.mp)
        return [p for p in plans if allowed(p)]

    def stance_ok(self, unit, plan, others):
        """Pierce the Heavens: any strategy to kill; otherwise only
        Aggressive and Focus (and a lone Guardian, who plays Aggressive),
        saved until the HPS are full. Never when it's majorly overkill
        and something else can kill the target (`others`: uids) too."""
        victim, damage = plan.hits[0]
        if damage > STANCE_OVERKILL * victim.hp and victim.uid in others:
            return False
        if plan.kills:
            return True
        return unit.strategy not in ("kiting", "support") and unit.hps >= plan.skill.stance_max

    def save_plan(self, unit):
        """Every strategy but Turtle spends its Divine skill to save an ally:
        when it kills an enemy that could kill an ally at Low HP with one
        hit, and nothing else this unit can do kills that enemy."""
        if unit.character is None or unit.strategy == "turtle":
            return None
        if not any(s.divine for s in unit.usable_skills()):
            return None
        low = [u for u in self.friends(unit) if u.alive and is_low_hp(u.hp, u.max_hp)]
        if not low:
            return None
        threats = set(o.uid for o in self.opponents(unit) if o.alive
                      and any(self.hit_amount(o, ally, None) >= ally.hp for ally in low))
        if not threats:
            return None
        saves = [p for p in self.plans(unit, divine_only=True)
                 if any(u.uid in threats and d >= u.hp for u, d in p.hits)]
        if not saves:
            return None                       # before working out everything else
        killable = set(u.uid for p in self.plans(unit) for u, d in p.hits if d >= u.hp)
        saves = [p for p in saves
                 if any(u.uid in threats and u.uid not in killable and d >= u.hp
                        for u, d in p.hits)]
        if not saves:
            return None
        return min(saves, key=lambda p: (-p.kills, p.moves, -p.tile[1]))

    def dance_plan(self, unit, tiles=None, targets=None):
        """Spear Dance at full Favour for the strategies that don't rank by
        damage: on the highest-HP enemy (of `targets`) it isn't majorly
        overkill on, or None."""
        if (unit.character is None
                or not any(s.favour_max and unit.character.irene_favour >= s.favour_max
                           for s in unit.usable_skills())):
            return None
        plans = [p for p in self.plans(unit, tiles, divine_only=True) if p.skill.favour_max
                 and p.total_damage <= DIVINE_OVERKILL * p.target.hp
                 and (targets is None or p.target in targets)]
        if not plans:
            return None
        return max(plans, key=lambda p: (p.target.hp, -p.moves, p.tile[1]))

    def lethal_to_allies(self, unit):
        """Enemies a Guardian saves allies from with a Spear Dance: a boss
        while an ally is at Low HP, or any that kills one in one hit."""
        low = [u for u in self.friends(unit) if u is not unit and u.alive and not u.is_golem
               and is_low_hp(u.hp, u.max_hp)]
        return [o for o in self.opponents(unit) if low
                and ((o.enemy is not None and o.enemy.boss)
                     or any(self.hit_amount(o, ally, None) >= ally.hp for ally in low))]

    def divine_ok(self, unit, plan):
        """May this strategy spend its once-per-floor Divine skill here?
        Aggressive and Focus: in the boss room; Aggressive also when the
        Final Hit catches at least DIVINE_MIN_TARGETS enemies. Never when it's
        way overkill (more than DIVINE_OVERKILL x the HP it hits - no
        ultimates on floor 1). Every other strategy: never."""
        if unit.strategy not in ("aggressive", "focus"):
            return False
        if plan.skill.favour_max:             # Spear Dance: any room, not overkill
            return plan.total_damage <= DIVINE_OVERKILL * plan.target.hp
        hp = sum(u.hp for u, _ in plan.hits)
        if plan.total_damage > DIVINE_OVERKILL * hp:
            return False
        if self.boss_battle or plan.skill.ground_returns:   # (then: the floor's first battle)
            return True
        return unit.strategy == "aggressive" and len(plan.hits) >= DIVINE_MIN_TARGETS

    def _plans_from(self, unit, tile, path, opponents, basic, skills, home):
        plans = []
        in_range = unit.range_tiles(tile)
        targets = [o for o in opponents if o.tile in in_range
                   and not self.walled(unit, tile, o.tile)]
        for s in skills:
            if not s.attack_range:
                continue                      # Spear Throw, Demonic Hit: its own range
            reach = tiles_around(s.attack_range, tile)
            for t in [o for o in opponents if o.tile in reach
                      and not self.walled(unit, tile, o.tile)]:
                amount = (self.rolled_hits_estimate if s.hit_count else self.hit_amount)(unit, t, s)
                plans.append(Plan(s, tile, path, t, hits=[(t, amount)]))
        for s in skills:
            if not s.wave_from:
                continue
            for step in ((-1, 0), (1, 0), (0, -1), (0, 1)):       # aimed, no diagonal
                toward = (tile[0] + step[0], tile[1] + step[1])
                hit = self.wave_victims(unit, tile, toward, s, opponents)
                if hit:
                    self.aoe_targets = len(hit)
                    try:
                        plans.append(Plan(s, tile, path, min(hit, key=lambda o: (o.hp, -o.tile[1])),
                                          center=toward,
                                          hits=[(o, self.hit_amount(unit, o, s)) for o in hit]))
                    finally:
                        self.aoe_targets = 1
        for s in skills:
            if not s.straight_line:
                continue
            for step in ((-1, 0), (1, 0), (0, -1), (0, 1)):       # aimed, no diagonal
                area = set(area_tiles(s, tile, (tile[0] + step[0], tile[1] + step[1])))
                hit = [o for o in opponents if o.tile in area
                       and not self.walled(unit, tile, o.tile)]
                if hit:
                    self.aoe_targets = len(hit)
                    try:
                        plans.append(Plan(s, tile, path, min(hit, key=lambda o: (o.hp, -o.tile[1])),
                                          hits=[(o, self.hit_amount(unit, o, s)) for o in hit]))
                    finally:
                        self.aoe_targets = 1
        for s in skills:
            if not s.ring:
                continue
            hit = self.ring_victims(unit, tile, s, opponents)
            if hit:                           # around the user, no aim needed
                self.aoe_targets = len(hit)
                try:
                    if s.repeat_divisor:      # Cyclone: every spin, Armor Break between
                        hits = [(o, self.cyclone_estimate(unit, o, s, len(hit))) for o in hit]
                    else:
                        hits = [(o, self.hit_amount(unit, o, s)) for o in hit]
                    plans.append(Plan(s, tile, path, min(hit, key=lambda o: (o.hp, -o.tile[1])),
                                      hits=hits))
                finally:
                    self.aoe_targets = 1
        for t in targets:
            # Basic Attack (Bolt for a staff)
            if basic is False:
                hits = None
            elif basic is not None:
                hits = [(t, self.hit_amount(unit, t, basic))]
            else:
                dmg = self.hit_amount(unit, t, None)
                n = self.barrage_hits(unit, t) if unit.weapon_type == "bow" and unit.character else 1
                victims = self.cleave_victims(unit, t)
                slash = self.focused_slash(unit, victims, dmg)
                hits = [(t, dmg * n + slash)]
                for v in victims:                 # each its own calculation
                    own = self.hit_amount(unit, v, None)
                    hits.append((v, own + self.focused_slash(unit, victims, own)))
            if hits is not None:
                plans.append(Plan(basic, tile, path, t, hits=hits))
            for s in skills:
                if (s.all_enemies or s.centered_area or s.ring or s.wave_from or s.attack_range
                        or s.straight_line):
                    continue
                if s.is_self and not can_target(s, tile, t.tile):
                    continue
                if s.melee_only and abs(tile[0] - t.tile[0]) + abs(tile[1] - t.tile[1]) != 1:
                    continue                  # the enemy in melee range only
                if s.combo_hits:
                    plans.append(Plan(s, tile, path, t, hits=self.combo_estimate(
                        unit, tile, t, s, opponents)))
                    continue
                if s.dance:
                    plans.append(Plan(s, tile, path, t,
                                      hits=[(t, self.dance_estimate(unit, t, s))]))
                    continue
                if s.hit_count:
                    plans.append(Plan(s, tile, path, t,
                                      hits=[(t, self.rolled_hits_estimate(unit, t, s))]))
                    continue
                if s.area:
                    area = set(area_tiles(s, tile, t.tile))
                    hit = [o for o in opponents if o.tile in area]
                    if t not in hit:
                        hit.append(t)
                elif s.strikes:
                    hit = [t] + self.cross_extra_targets(unit, t, s)
                    plans.append(Plan(s, tile, path, t,
                                      hits=[(o, self.multi_strike_estimate(unit, o, s))
                                            for o in hit]))
                    continue
                elif s.ground_extra:          # Burning Ground: 1 tile more
                    extra = self.ground_extra_tile(unit, t, opponents)
                    plans.append(Plan(s, tile, path, t, extra_tile=extra,
                                      hits=[(o, self.hit_amount(unit, o, s))
                                            for o in opponents if o is t or o.tile == extra]))
                    continue
                else:
                    hit = [t]
                self.aoe_targets = len(hit) if s.area else 1
                try:
                    plans.append(Plan(s, tile, path, t,
                                      hits=[(o, self.hit_amount(unit, o, s)) for o in hit]))
                finally:
                    self.aoe_targets = 1
        for s in skills:
            if s.centered_area:
                rain = {}                     # Arrow Rain: the same from any center
                if s.rain_hits:
                    rain = dict((o.uid, self.rain_estimate(unit, o, s)) for o in opponents)
                for center in in_range:
                    if center in self.wall_tiles:
                        continue
                    area = centered_area_tiles(s, center)
                    hit = [o for o in opponents if o.tile in area]
                    if hit:
                        main = self.unit_at(center) if self.unit_at(center) in hit else \
                            min(hit, key=lambda o: o.hp)
                        self.aoe_targets = len(hit)
                        self.area_center = center
                        try:
                            plans.append(Plan(s, tile, path, main, center=center,
                                              hits=[(o, rain[o.uid] if rain else
                                                     self.hit_amount(unit, o, s))
                                                    for o in hit]))
                        finally:
                            self.aoe_targets = 1
                            self.area_center = None
            elif s.all_enemies and tile == home:
                self.aoe_targets = len(opponents)
                try:
                    plans.append(Plan(s, tile, path, min(opponents, key=lambda o: o.hp),
                                      hits=[(o, self.hit_amount(unit, o, s))
                                            for o in opponents]))
                finally:
                    self.aoe_targets = 1
        return plans

    def heal_plans(self, unit, patient):
        """Single-target heals on the patient, plus Mass Heals that reach it
        when they do more: 2+ hurt allies and more HP restored in total (or
        no other heal can reach the patient)."""
        skills = [s for s in unit.usable_skills() if s.heal and not s.pool_cycles]
        plans, areas = [], []
        restored = {}                         # {(skill, ally, on the middle tile): HP}

        def restores(s, ally, middle=False):
            key = (s.name, ally.uid, middle)
            if key not in restored:
                restored[key] = min(ally.max_hp - ally.hp, unit.character.heal_amount(
                    s, unit.stats(), ally.max_hp, middle))
            return restored[key]

        home = unit.tile
        for tile, path in self.reachable(unit).items():
            reach = unit.heal_tiles(tile)
            for s in skills:
                if not s.centered_area:
                    if patient.tile in reach or patient is unit:
                        plans.append(Plan(s, tile, path, heal_target=patient))
                    continue
                unit.tile = tile              # the caster moves first
                try:
                    for center in reach:
                        if center in self.wall_tiles:
                            continue
                        allies = self.heal_area(unit, s, center)
                        if patient not in allies:
                            continue
                        gains = [restores(s, u, u.tile == center) for u in allies]
                        areas.append((sum(gains), sum(1 for g in gains if g > 0),
                                      Plan(s, tile, path, heal_target=patient, center=center)))
                finally:
                    unit.tile = home
        single = max([restores(p.skill, patient) for p in plans] or [0])
        if plans:
            areas = [a for a in areas if a[1] >= 2 and a[0] > single]
        if not areas:
            return plans
        most = max(a[0] for a in areas)
        return [p for total, _, p in areas if total == most]

    def move_closer(self, unit, target):
        """A move-only plan toward target (when it can't be reached)."""
        reach = self.reachable(unit)
        goals = set(_neighbours(target.tile)) | set(
            t for t in unit.range_tiles(target.tile) if not self.walled(unit, t, target.tile))
        # A tile someone stands on can't be attacked from: counting it would
        # leave the unit waiting beside whoever blocks the way. (Friends may
        # step aside: theirs count when no other is free.)
        goals -= set(u.tile for u in self.opponents(unit))
        goals = goals - self.occupied(unit) or goals
        steps = self.walk_distances(goals, unit.side, unit.soaring)
        burning = self.burning_for(unit) if self.grounds else ()
        if burning and any(t not in burning for t in reach):
            reach = dict((t, p) for t, p in reach.items() if t not in burning)
        best = None
        for tile, path in reach.items():
            d = steps.get(tile)
            if d is None:
                d = abs(tile[0] - target.tile[0]) + abs(tile[1] - target.tile[1]) + 100
            key = (d, -tile[1], len(path))
            if best is None or key < best[0]:
                best = (key, tile, path)
        if best is None or not best[2]:
            return None
        return Plan(None, best[1], best[2])

    def cut_off(self, unit, target):
        """True if no free tile it could attack target from can be walked to."""
        goals = [t for t in unit.range_tiles(target.tile)       # (range works both ways)
                 if not self.walled(unit, t, target.tile)]
        free = set(goals) - self.occupied(exclude=unit)
        return unit.tile not in self.walk_distances(free, unit.side, unit.soaring)

    def approach(self, unit, targets):
        """Move closer to the first of `targets` (best first) it can get to;
        if it can't get to any, to the first."""
        for target in targets:
            if not self.cut_off(unit, target):
                plan = self.move_closer(unit, target)
                if plan is not None:
                    return plan
        return self.move_closer(unit, targets[0])

    def stuck(self, unit, target):
        """True if it can't attack its target and can't walk toward it
        either: then it attacks someone else this turn instead of idling
        (designer, 2026-12-24). The target stays its target."""
        return self.cut_off(unit, target) or self.move_closer(unit, target) is None

    def basic_kill(self, unit, plan):
        """A skill's kill that a Basic Attack gets too is a Basic Attack's
        (designer, 2026-12-24): the skill's MP is only for kills it doesn't."""
        if (plan is None or plan.skill is None or plan.is_basic or unit.character is None
                or plan.skill.damage_type is None or not plan.kills):
            return plan
        dead = lambda p: set(u.uid for u, d in p.hits if d >= u.hp)
        killed, strategy = dead(plan), unit.strategy
        if strategy == "guardian" and len(killed) < len(plan.hits):
            return plan                       # it Stuns / Staggers the others
        tiles = {plan.tile} if strategy in ("guardian", "turtle") else None
        basics = [p for p in self.plans(unit, tiles=tiles) if p.is_basic
                  and (p.kills >= plan.kills if strategy == "aggressive" else killed <= dead(p))]
        if unit.forced is not None and unit.forced.alive:
            basics = [p for p in basics if p.target is unit.forced]
        if not basics:
            return plan
        if strategy in ("kiting", "support"):
            return max(basics, key=lambda p: (self.nearest_enemy_distance(unit, p.tile),
                                              -p.moves, p.tile[1]))
        return max(basics, key=lambda p: (p.kills, p.total_damage, -p.moves, p.tile[1]))

    # --- strategies ------------------------------------------------------
    def decide(self, unit):
        """The next Plan for unit, or None (nothing to do)."""
        if self.memo is not None:
            return self.basic_kill(unit, self.strategy_plan(unit))
        self.memo = {}
        try:
            return self.basic_kill(unit, self.strategy_plan(unit))
        finally:
            self.memo = None

    def next_plan(self, unit, is_extra):
        """What a turn does next: the decision, and the Basic Attack first."""
        self.memo = {}
        try:
            plan = self.decide(unit)
            if plan is None or is_extra:
                return plan
            return self.opener(unit, plan) or plan
        finally:
            self.memo = None

    def skill_despite_aggro(self, unit):
        """Aggro doesn't cancel an enemy's buffs (cast on the way to the
        taunter) or skills that reach the whole map (the taunter too)."""
        return unit.enemy is not None and any(
            s.buff_cycles or s.disorient_all or s.all_enemies for s in unit.usable_skills())

    def strategy_plan(self, unit):
        strategy = unit.strategy
        opponents = self.opponents(unit)
        if not opponents:
            return None
        forced = getattr(unit, "forced", None)
        if forced is not None and forced.alive and self.skill_despite_aggro(unit):
            lock, unit.lock = unit.lock, forced
            try:
                return self._heat_seeking(unit, opponents)
            finally:
                unit.lock = lock
        if forced is not None and forced.alive:   # under Aggro: move and attack it
            plans = [p for p in self.plans(unit) if p.target is forced]
            if not plans:
                return self.move_closer(unit, forced)
            pick = [p for p in plans if not p.is_basic] or plans
            return min(pick, key=lambda p: (p.moves, -p.tile[1]))
        if strategy in HEALERS:             # Revival first: the dead miss the next battles
            sanctuary = self.sanctuary_plan(unit)     # (keeps the others alive)
            if sanctuary is not None:
                return sanctuary
            revival = self.revive_plan(unit)
            if revival is not None:
                return revival
        if strategy in ("support", "kiting"):   # Earth Wall, before healing: 1 per 3 Cycles
            wall = self.saving_wall(unit)
            if wall is not None and not any(p.kills for p in self.plans(unit)):
                return wall
        if strategy in HEALERS:
            patient_id = low_hp_target([(u.uid, u.hp, u.max_hp) for u in self.friends(unit)
                                        if not u.is_golem])      # it can't be healed
            if patient_id is not None:
                patient = [u for u in self.friends(unit) if u.uid == patient_id][0]
                heals = self.heal_plans(unit, patient)
                pool = self.pool_plan(unit, patient, heals)
                if pool is not None:
                    return pool
                if heals:
                    return min(heals, key=lambda p: (p.moves, -p.tile[1], p.tile, p.center or p.tile))
            cleanses = self.purify_plans(unit)      # then Purify
            if cleanses:
                return min(cleanses, key=lambda p: (p.moves, -p.tile[1]))
        save = self.save_plan(unit)         # Divine skill to save an ally
        if save is not None:
            return save
        soar = self.soar_plan(unit)
        if soar is not None:
            return soar
        if strategy in RETREATING and is_low_hp(unit.hp, unit.max_hp):
            return self.retreat(unit)
        golem = self.golem_plan(unit)       # Keo's Primordial Golem Summoning
        if golem is not None:
            return golem
        launcher = self.launch_plan(unit)   # Rana's Aquatic Primordial Launcher
        if launcher is not None:
            return launcher
        storm = self.storm_plan(unit)       # Acva's Primordial Stormwinds
        if storm is not None:
            return storm
        if strategy != "guardian" or all(u is unit or u.is_golem for u in self.friends(unit)):
            ocean = self.ocean_plan(unit)     # Guardian: from its blocking tile
            if ocean is not None:
                return ocean
        if strategy not in HEALERS and strategy != "turtle":
            stealth = self.attack_stealth(unit)   # Stealth first, unless it can kill now
            if stealth is not None and not stealth.bonus:
                return stealth                    # (a bonus action: bonus_plan)
        if strategy in BUFFING:
            # Optika's Divine Barrage, Quickening...: unless it can kill now
            buff = self.blessing_plan(unit) or self.buff_plan(unit)
            if buff is not None and not any(p.kills for p in self.plans(unit)):
                return buff
        return getattr(self, "_" + strategy)(unit, opponents)

    def _aggressive(self, unit, opponents):
        holy = self.holy_plan(unit)            # Holy Sword State first
        if holy is not None:
            return holy
        fire = self.primordial_plan(unit)      # Husna's Primordial Flame
        if fire is not None:
            return fire
        plans = self.plans(unit)
        if not plans:
            return self.approach(unit, sorted(opponents, key=lambda o: (o.hp, -o.tile[1])))
        plans = self.keep_chain(unit, plans)
        # Most kills, then most damage (a chain skill on a boss: at its full
        # spin), then the lowest-HP main target, then the rightmost.
        def main(p):
            return p.target if p.target is not None else (p.hits[0][0] if p.hits else None)
        key = lambda p: (p.kills, self.aggressive_damage(unit, p),
                         -(main(p).hp if main(p) is not None else 0),
                         main(p).tile[1] if main(p) is not None else 0)
        keys = [key(p) for p in plans]
        best = max(keys)
        matching = [p for p, k in zip(plans, keys) if k == best]
        return min(matching, key=lambda p: (p.moves, -p.tile[1]))

    def keep_chain(self, unit, plans):
        """Aggressive doesn't break a Consecutive chain (Spinning Strike):
        while one is going, another skill or a Basic Attack is only an
        option if it kills and the chain skill wouldn't."""
        last, count = unit.skill_chain
        if last is None or not getattr(SKILLS.get(last), "consecutive", None):
            return plans
        chain = [p for p in plans if p.skill is not None and p.skill.name == last]
        if not chain:
            return plans                      # can't continue it (MP, range)
        if any(p.kills for p in chain):
            return chain
        return chain + [p for p in plans if p not in chain and p.kills]

    def aggressive_damage(self, unit, plan):
        """Damage Aggressive ranks a plan by. Against a boss, a chain skill
        counts at its full spin if there's MP for the uses to get there
        (kills still go by this use's real damage)."""
        damage = self.ranking_damage(unit, plan)        # with crits (average)
        damage += self.pool_bonus_estimate(unit, plan)  # Spin Slash (damage only)
        target = plan.target
        if (plan.skill is None or not plan.skill.consecutive or target is None
                or target.enemy is None or not target.enemy.boss):
            return damage
        full = self.full_chain_skill(unit, plan.skill)
        if full is None:
            return damage
        ratio = self.crit_ratio(unit, target, plan.skill, plan.tile)
        now = dict((u.uid, d) for u, d in plan.hits).get(target.uid, 0)
        return max(damage, damage + (self.hit_amount(unit, target, full) - now) * ratio)

    def pool_bonus_estimate(self, unit, plan):
        """Spin Slash's pooled Bonus Damage, on average: each enemy hit has
        targets / enemies-hit odds of being picked. For ranking only -
        random, so it never counts toward kills."""
        skill = plan.skill
        if skill is None or not skill.pool_bonus_percent or not plan.hits:
            return 0
        pool = plan.total_damage * skill.pool_bonus_percent // 100
        odds = min(1.0, float(skill.pool_bonus_targets) / len(plan.hits))
        stats = unit.stats()
        if pool <= 0:
            return 0
        return sum(after_defense(pool, defense_of(v.stats(), "physical", unit.weapon, stats))
                   for v, _ in plan.hits) * odds

    def full_chain_skill(self, unit, skill):
        """The chain skill at its biggest Consecutive bonus, if that's still
        ahead and there's MP for every use to get there; else None."""
        if unit.character is None:
            return None
        base = unit.character.leveled_skill(skill.name)
        reached = [uses for level, uses, pct in base.consecutive if base.skill_level >= level]
        if not reached:
            return None
        need = max(reached)
        last, count = unit.skill_chain
        remaining = need - (count if last == skill.name else 0)
        if remaining <= 1:
            return None                       # this use is already the full spin
        if unit.mp < unit.character.skill_mp_cost(base) * remaining:
            return None
        return base.with_chain(need)

    def _kiting(self, unit, opponents, allow=None):
        dance = self.dance_plan(unit)          # free, at full Favour
        if dance is not None:
            return dance
        plans = [p for p in self.plans(unit) if (allow is None or allow(p))
                 and (p.skill is None or p.kills
                      or not (p.skill.typhoon_hits or p.skill.aftershock_percent))]
        if not plans:
            return self.approach(unit, sorted(opponents, key=lambda o: (o.hp, -o.tile[1])))
        target = min(self.in_order(p.target for p in plans), key=lambda o: (o.hp, -o.tile[1]))
        on_target = [p for p in plans if p.target is target]
        basics = [p for p in on_target if p.is_basic]
        far = lambda p: (self.nearest_enemy_distance(unit, p.tile), -p.moves, p.tile[1])
        best_basic = max(basics, key=far) if basics else None
        min_basic_moves = min(p.moves for p in basics) if basics else None
        for p in sorted([p for p in on_target if not p.is_basic],
                        key=lambda p: (p.moves, self.pushes_closer(unit, p), -p.kills)):
            kills = any(u is target and d >= u.hp for u, d in p.hits)
            if p.skill.rain_hits and basics and p.kills <= max(b.kills for b in basics):
                continue                      # Arrow Rain: not for a kill a Basic Attack gets
            saves = min_basic_moves is not None and p.moves < min_basic_moves
            if kiting_uses_skill(kills, saves) or best_basic is None:
                return p
        return best_basic

    def _support(self, unit, opponents):
        def allow(p):
            if p.is_basic:
                return True
            return support_may_spend_mp(p.skill, unit.mp, unit.max_mp,
                                        would_kill=p.kills > 0)
        if unit.mp > unit.max_mp * SUPPORT_MP_FLOOR_PERCENT // 100:
            barrier = self.barrier_plan(unit, self.likely_target(unit))
            if barrier is not None:
                return barrier
        return self._kiting(unit, opponents, allow)

    def holy_plan(self, unit, guardian=False):
        """Summon Holy Sword, if the state isn't up: Aggressive / Focus cast
        it in the boss room whenever they can, elsewhere only if the MP left
        pays for another skill. Guardian (guardian=True) only to make Slash
        Aura better (the state's Cleave, from level 15), with MP for both."""
        if unit.character is None or unit.holy_state() is not None:
            return None
        usable = unit.usable_skills()
        holy = [s for s in usable if s.holy_cycles]
        if not holy:
            return None
        skill = holy[0]
        cost = unit.character.skill_mp_cost(skill)
        others = [unit.character.skill_mp_cost(s) for s in usable
                  if not s.holy_cycles and s.damage_type is not None and not s.divine]
        if guardian:
            # An edge case: lots of Low HP allies, and Slash Aura (with the
            # state's Cleave) would still catch lots of enemies.
            auras = [s for s in usable if s.wave_from]
            if not auras:
                return None
            aura = min(auras, key=lambda s: unit.character.skill_mp_cost(s))
            if unit.mp < cost + unit.character.skill_mp_cost(aura):
                return None
            low = [u for u in self.friends(unit) if u.alive and is_low_hp(u.hp, u.max_hp)]
            if len(low) < GUARDIAN_HOLY_LOW_ALLIES:
                return None
            saved = (unit.holy, unit.holy_until)
            unit.holy, unit.holy_until = skill, self.cycles + skill.holy_cycles
            try:
                caught = max(len(self.wave_victims(unit, unit.tile, (unit.tile[0] + dr, unit.tile[1] + dc),
                                                   aura, self.opponents(unit)))
                             for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
                             if 0 <= unit.tile[0] + dr < ROWS and 0 <= unit.tile[1] + dc < COLUMNS)
            finally:
                unit.holy, unit.holy_until = saved
            if caught < GUARDIAN_HOLY_ENEMIES:
                return None
        elif self.boss_battle:
            burst = [s for s in unit.character.skills() if SKILLS.get(s) is not None
                     and SKILLS[s].requires_holy and SKILLS[s].divine
                     and unit.character.divine_used.get(s) != self.floor]
            if burst:                         # keep MP for the Holy Light Burst
                need = unit.character.skill_mp_cost(unit.character.leveled_skill(burst[0]))
                if unit.mp < cost + need and others and unit.mp < cost + min(others):
                    return None
        elif others and unit.mp < cost + min(others):
            return None
        return Plan(skill, unit.tile, [])

    def buff_plan(self, unit, bonus=False):
        """A buff skill (Quickening, Focus) that isn't up, if the MP left still
        pays for a damage skill. bonus: as a bonus action (2x MP). A turn is
        only spent on Focus if 2x MP is too much and it pays off."""
        if unit.character is None:
            return None
        usable = unit.usable_skills()
        others = [unit.character.skill_mp_cost(s) for s in usable
                  if s.damage_type is not None and not s.divine]
        keep = max(min(others), self.stance_reserve(unit)[1],
                   self.blessing_reserve(unit)) if others else 0
        buffs = [s for s in usable if s.buff_cycles and not unit.has_buff(s.name) and others]
        if len(self.opponents(unit)) == 1:    # Barrage Save does nothing on a lone enemy
            buffs = [s for s in buffs if "barrage_save" not in s.buff_stats
                     or self.turns_to_kill(unit, s.buff_stats, s.buff_cycles + 1)
                     < self.turns_to_kill(unit) - 0.01]
        if len(buffs) > 1 and all(s.bonus_action for s in buffs):   # most turns saved per MP first
            now = self.turns_to_kill(unit)
            buffs.sort(key=lambda s: (
                self.turns_to_kill(unit, s.buff_stats, s.buff_cycles + 1) - now)
                / float(max(1, unit.character.skill_mp_cost(s))))
        for s in buffs:
            cost = unit.character.skill_mp_cost(s)
            if bonus:
                if s.bonus_action and unit.mp >= 2 * cost + keep:
                    return Plan(s, unit.tile, [], bonus=True)
            elif unit.mp >= cost + keep and not (s.bonus_action and (
                    unit.mp >= 2 * cost + keep or 1 + self.turns_to_kill(unit, s.buff_stats, s.buff_cycles)
                    >= self.turns_to_kill(unit))):
                return Plan(s, unit.tile, [])
        return None

    def bonus_plan(self, unit):
        """The next bonus action (Focus, Sharpshooter) for Aggressive, Focus and Kiting,
        unless they can kill now - or None."""
        if (unit.character is None or unit.strategy not in BUFFING
                or unit.forced is not None or not self.opponents(unit)):
            return None
        if any(s.stealth for s in unit.character.ready_skills()):
            stealth = self.attack_stealth(unit)
            return stealth if stealth is not None and stealth.bonus else None
        if not any(s.bonus_action for s in unit.character.ready_skills()):
            return None
        cast = self.blessing_plan(unit, bonus=True) or self.buff_plan(unit, bonus=True)
        if cast is None or any(p.kills for p in self.plans(unit)):
            return None
        return cast

    def blessed_shots(self, unit, plans, gain, cap):
        """Optika's Divine Barrage with Aimed Shot: the shot grows with the
        stacks and uses none of the Basic Attacks. Build stacks while a
        Basic Attack and then a shot beat 2 shots, then only shoot; never
        spend the last Basic Attack while shooting does more. None: no
        better than usual."""
        aimed = [p for p in plans if p.skill is not None and p.skill.barrage_power]
        if not aimed or any(p.kills for p in plans):
            return None
        shot = max(aimed, key=lambda p: (p.total_damage, -p.moves))
        basics = [p for p in plans if p.is_basic and p.target is shot.target]
        now = shot.total_damage
        basic = max([p.total_damage for p in basics] or [0])
        if now <= basic:
            return None
        stacks = min(unit.barrage.now(unit.barrage_floor()), cap)
        if basics and unit.character.divine_barrage[1] > 1:
            power = unit.character.leveled_skill(shot.skill.name)
            _, _, save = unit.barrage_stats()
            grown = (power.with_barrage_power(self.barrage_hits(unit, shot.target), save, gain)
                     .damage_percent)
            later = now * grown // max(1, shot.skill.damage_percent)
            if (self.barrage_hits(unit, shot.target) > stacks and basic + later > 2 * now):
                return basics
        return [p for p in plans if not p.is_basic]

    def buffs_mp(self, unit):
        """MP to keep every bonus-action buff up for the rest of the fight."""
        c = unit.character
        known = [s for s in c.ready_skills() if s.bonus_action]
        if not known:
            return 0
        each = 1 + min(s.buff_cycles for s in known)     # turns a cast lasts
        casts = max(1, -(-self.turns_to_kill(unit) // each))
        return casts * sum(2 * c.skill_mp_cost(s) for s in known)

    def blessing_skills(self, unit):
        """(Optika's Divine Barrage, the skill it needs up) if this unit can
        still use it on this floor, else None."""
        c = unit.character
        if c is None or unit.weapon_type != "bow" or unit.strategy not in BUFFING:
            return None
        ready = c.ready_skills()
        for skill in ready:
            if skill.blessing_attacks and c.divine_used.get(skill.name) != self.floor:
                needs = [s for s in ready if s.name == skill.requires_buff]
                return (skill, needs[0]) if needs else None
        return None

    def blessing_time(self, unit, skill):
        """Is it worth its once-per-floor use now? In the boss room, or when an
        enemy could kill an ally at Low HP with one hit. Never when it's way
        overkill or the target is dead in about 2 turns anyway."""
        opponents = self.opponents(unit)
        if not opponents:
            return False
        if not self.boss_battle:
            low = [u for u in self.friends(unit) if u.alive and is_low_hp(u.hp, u.max_hp)]
            if not any(self.hit_amount(o, ally, None) >= ally.hp
                       for ally in low for o in opponents):
                return False
        if self.turns_to_kill(unit) <= 2:
            return False
        target = next((o for o in opponents if o.uid == unit.barrage.last_target), None) \
            or max(opponents, key=lambda o: o.hp)
        c, before = unit.character, unit.character.divine_barrage
        plain_cap = unit.barrage_stats()[1]
        c.divine_barrage = (skill, skill.blessing_attacks, self.floor)
        try:
            gain, cap, _ = unit.barrage_stats()
            start = unit.barrage.stacks, unit.barrage.last_target
            if self.boss_battle:              # cast once the Barrage is full
                unit.barrage.stacks, unit.barrage.last_target = plain_cap, target.uid
            hits = self.barrage_hits(unit, target)
            unit.barrage.stacks, unit.barrage.last_target = start
            total = sum(min(hits + gain * i, cap) for i in range(skill.blessing_attacks)) \
                * self.hit_amount(unit, target, None)
            aimed = [s for s in c.ready_skills() if s.barrage_power]
            shot = 0
            if aimed and unit.strategy != "kiting":     # it's spammed at full stacks
                power = aimed[0].with_barrage_power(cap, unit.barrage_stats()[2], gain)
                shot = self.hit_amount(unit, target, power)
        finally:
            c.divine_barrage = before
        if total > DIVINE_OVERKILL * target.hp:
            return False
        # In a boss fight without MP for everything: only if it saves more
        # turns per MP than the best buff (Focus, Sharpshooter...).
        cost = c.skill_mp_cost(skill) + 2 * sum(
            c.skill_mp_cost(s) for s in c.ready_skills()
            if s.name == skill.requires_buff and not unit.has_buff(s.name))
        if not self.boss_battle or unit.mp - cost >= self.buffs_mp(unit):
            return True
        if shot:                              # Aimed Shot after it: far more than any buff
            needs = [s for s in c.ready_skills() if s.name == skill.requires_buff
                     and not unit.has_buff(s.name)]
            if unit.mp >= sum(c.skill_mp_cost(s) for s in [skill, aimed[0]] + needs):
                return self.turns_to_kill(unit) > 3 + target.hp / float(shot)
        full = max(1, unit.barrage_stats()[1] * self.hit_amount(unit, target, None))
        saved = total / float(full) - skill.blessing_attacks - 1    # - the turn to cast it
        now = self.turns_to_kill(unit)
        best = max([0] + [(now - self.turns_to_kill(unit, s.buff_stats, s.buff_cycles + 1))
                          / float(2 * max(1, c.skill_mp_cost(s)))
                          for s in c.ready_skills() if s.bonus_action])
        return saved / float(max(1, cost)) > best

    def blessing_ready(self, unit):
        """Boss room: wait until the Barrage on the target is full, so none of
        the 3 Basic Attacks is a weak one. Elsewhere (to save an ally): now."""
        if not self.boss_battle:
            return True
        target = next((o for o in self.opponents(unit) if o.uid == unit.barrage.last_target),
                      None)
        gain, cap, _ = unit.barrage_stats()
        return target is not None and (gain <= 0 or self.barrage_hits(unit, target) >= cap)

    def blessed_shots_mp(self, unit):
        """MP for the Aimed Shots to follow Optika's Divine Barrage."""
        if unit.strategy == "kiting":
            return 0
        return sum(BLESSED_SHOTS * unit.character.skill_mp_cost(s)
                   for s in unit.character.ready_skills() if s.barrage_power)

    def blessing_reserve(self, unit):
        """MP Aggressive, Focus and Kiting keep for Optika's Divine Barrage
        and Arrow of Optika until it's used, if they can pay for both."""
        found = self.blessing_skills(unit)
        if found is None:
            return 0
        skill, state = found
        cost = unit.character.skill_mp_cost(skill)
        if not unit.has_buff(state.name):
            cost += unit.character.skill_mp_cost(state)
        if unit.mp < cost or (self.boss_battle and not self.blessing_time(unit, skill)):
            return 0
        return min(unit.mp, cost + self.blessed_shots_mp(unit))

    def blessing_plan(self, unit, bonus=False):
        """Arrow of Optika (a bonus action if there's MP for it), then
        Optika's Divine Barrage, when it's time - or None."""
        found = self.blessing_skills(unit)
        if found is None:
            return None
        skill, state = found
        cost, more = (unit.character.skill_mp_cost(s) for s in found)
        if unit.has_buff(state.name):
            cast, enough = (None if bonus else skill), unit.mp >= cost
        else:
            cast, enough = state, unit.mp >= cost + (
                2 * more + self.blessed_shots_mp(unit) if bonus else more)
        if (cast is None or not enough
                or not (cast is skill or self.blessing_ready(unit))
                or not self.blessing_time(unit, skill)):
            return None
        return Plan(cast, unit.tile, [], bonus=bonus)

    def primordial_plan(self, unit):
        """Husna's Primordial Flame where divine_ok allows it, unless one
        action can end the battle: from the tile that covers the battlefield
        soonest, then on the highest-HP enemy. Focus: on its target."""
        if unit.character is None or not any(s.primordial for s in unit.usable_skills()):
            return None
        plans = self.plans(unit)
        casts = [p for p in plans if p.skill is not None and p.skill.primordial]
        if unit.strategy == "focus" and unit.lock is not None and unit.lock.alive:
            casts = [p for p in casts if p.target is unit.lock]
        if not casts or (not casts[0].skill.ground_returns      # (that one: for later battles)
                         and any(p.kills >= len(self.opponents(unit)) for p in plans)):
            return None
        return min(casts, key=lambda p: (max(p.target.tile[1], COLUMNS - 1 - p.target.tile[1]),
                                         -p.target.hp, p.moves, p.tile))

    def turns_to_kill(self, unit, buff=None, cycles=0):
        """About how many turns a bow's Basic Attacks need to kill its target
        (the one the Barrage is on, else the highest-HP enemy), on average,
        with `buff` (a skill's buff_stats) on top for `cycles` turns."""
        opponents = self.opponents(unit)
        target = next((o for o in opponents if o.uid == unit.barrage.last_target), None) \
            or max(opponents, key=lambda o: o.hp)
        hit = max(1, self.hit_amount(unit, target, None))
        stats = unit.stats()
        gain, cap, _ = unit.barrage_stats()
        limits = list(unit.weapon.effects("max_barrage_gain"))
        extra = stats.get("extra_attack", 0)              # a buff's adds Barrage
        now, then = (extra_attack_barrage(n) for n in (
            extra, extra + (buff or {}).get("extra_attack", 0)))
        hits, hp, spent = self.barrage_hits(unit, target), target.hp, 0
        while True:
            more = buff if buff and spent < cycles else {}
            now_cap = cap + more.get("barrage_cap", 0) + (then[1] - now[1] if more else 0)
            now_gain = min([gain + more.get("barrage_gain", 0)
                            + (then[0] - now[0] if more else 0)] + limits)
            hits = min(hits, now_cap)
            rate = min(100, max(0, stats.get("crit_rate", 0) + more.get("crit_rate", 0)))
            crit = max(0, stats.get("crit_damage", 0) + more.get("crit_damage", 0))
            damage = (hits * hit * (1 + rate * crit / 10000.0)
                      * (1 + more.get("bow_attack_percent", 0) / 100.0))
            if damage >= hp or (not more and (hits >= cap or gain <= 0)):
                return spent + hp / damage
            hp -= damage
            spent += 1
            hits += now_gain

    def stance_plan(self, unit):
        """Parry, if it can be used and no stance is up."""
        if getattr(unit, "parry", None):
            return None
        for s in unit.usable_skills():
            if s.parry:
                return Plan(s, unit.tile, [])
        return None

    def _turtle(self, unit, opponents):
        aggro = self.pick_aggro(unit, self.aggro_plans(unit, unit.tile))
        if aggro is not None:                # Aggro first, then Parry Stance
            return aggro
        stance = (self.stance_plan(unit) or self.stealth_plan(unit)      # defensive skills
                  or self.barrier_plan(unit, unit, {unit.tile}))
        if stance is not None:
            return stance
        wall = self.turtle_wall(unit)
        if wall is not None:
            return wall
        dance = self.dance_plan(unit, tiles={unit.tile})   # after Aggro and Parry
        if dance is not None:
            return dance
        plans = self.plans(unit, tiles={unit.tile})
        if not plans:
            return None
        special = [p for p in plans if p.skill is not None and not p.is_basic
                   and turtle_skill_priority(p.skill) == 0]
        if special:
            return min(special, key=lambda p: p.target.hp)
        basics = [p for p in plans if p.is_basic]
        return min(basics, key=lambda p: (p.target.hp, -p.target.tile[1])) if basics else None

    def _focus(self, unit, opponents):
        holy = self.holy_plan(unit)            # Holy Sword State first
        if holy is not None:
            return holy
        fire = self.primordial_plan(unit)      # Husna's Primordial Flame
        if fire is not None:
            return fire
        if unit.lock is None or not unit.lock.alive:
            plans = self.plans(unit)
            pool = self.in_order(p.target for p in plans) or opponents
            unit.lock = max(pool, key=lambda o: (o.hp, o.tile[1]))
        # Cyclone: only on its target alone, once each hit is 2 (level 10).
        every = [p for p in self.plans(unit)
                 if not (p.skill is not None and p.skill.repeat_divisor
                         and not (p.skill.single_double and len(p.hits) == 1))]
        target = unit.lock
        plans = [p for p in every if p.target is target]
        if not plans and every and self.stuck(unit, target):
            target = max(self.in_order(p.target for p in every),
                         key=lambda o: (o.hp, o.tile[1]))
            plans = [p for p in every if p.target is target]
        if not plans:
            return self.move_closer(unit, unit.lock)
        def on_lock(p):                       # average with crits
            d = dict((u.uid, d) for u, d in p.hits).get(target.uid, 0)
            wall = p.walls.get(target.uid, 0)
            d = (d - wall) * self.crit_ratio(unit, target, p.skill, p.tile) + wall
            return (d + self.burn_estimate(unit, target, p.skill, int(d))
                    + self.ground_estimate(unit, p)
                    + self.typhoon_estimate(target, p.skill, d))
        return max(plans, key=lambda p: (on_lock(p), -p.moves, p.tile[1]))

    def _heat_seeking(self, unit, opponents):
        if unit.lock is None or not unit.lock.alive:
            unit.lock = min(opponents, key=lambda o: (o.hp, -o.tile[1]))
        buffs = [s for s in unit.usable_skills() if s.buff_cycles or s.disorient_all]
        if buffs and buffs[0].buff_stats.get("movement"):
            return Plan(buffs[0], unit.tile, [])     # Run: it moves once it has the Movement
        if buffs:                             # Shield Up, Ten: this turn's action, on the move
            closer = self.move_closer(unit, unit.lock)
            return Plan(buffs[0], unit.tile if closer is None else closer.tile,
                        [] if closer is None else closer.path)
        every = self.plans(unit)
        # Swipe, Dark Hex, Demon Magic, Agonizing Scream: where they catch the most, its target among them.
        rings = [p for p in every if p.skill is not None
                 and (p.skill.ring or p.skill.centered_area or p.skill.straight_line
                      or p.skill.all_enemies)
                 and any(u is unit.lock for u, _ in p.hits)]
        if rings:
            return min(rings, key=lambda p: (-len(p.hits), p.moves, -p.tile[1]))
        plans = [p for p in every if p.target is unit.lock]
        if not plans and every and self.stuck(unit, unit.lock):
            target = min(self.in_order(p.target for p in every),
                         key=lambda o: (o.hp, -o.tile[1]))
            plans = [p for p in every if p.target is target]
        if not plans:
            return self.move_closer(unit, unit.lock)
        skills = [p for p in plans if not p.is_basic]
        pick = skills or plans
        return min(pick, key=lambda p: (p.moves, -p.tile[1]))

    def _guardian(self, unit, opponents):
        # Nobody guards a golem: it can't be healed, so it would stay the
        # lowest HP for good (designer, 2026-12-24).
        friends = [u for u in self.friends(unit) if u is not unit and not u.is_golem]
        if not friends:
            return self.dance_plan(unit) or self._aggressive(unit, opponents)
        dance = self.dance_plan(unit, targets=self.lethal_to_allies(unit))
        if dance is not None:
            return dance
        # Whoever charges a Primordial Launcher first, else the lowest HP.
        # A golem protects its caster first.
        master = unit.character.caster if unit.is_golem else None
        ward = min(friends, key=lambda u: (u.charge is None, u.character is not master,
                                           u.hp, -u.tile[1]))
        goals = set(_neighbours(ward.tile))
        best = None
        for tile, path in self.reachable(unit).items():
            saved, unit.tile = unit.tile, tile
            taken = set(u.tile for u in self.side(unit.side))    # they can't stop there
            steps = self.walk_distances(goals - taken, opponents[0].side)
            unit.tile = saved
            worst = min(steps.get(o.tile, 999) for o in opponents)
            closeness = abs(tile[0] - ward.tile[0]) + abs(tile[1] - ward.tile[1])
            # Of the tiles that block as well, one it can attack from.
            hits = any(o.tile in unit.range_tiles(tile) and not self.walled(unit, tile, o.tile)
                       for o in opponents)
            key = (worst, hits, -closeness, -len(path), tile[1])
            if best is None or key > best[0]:
                best = (key, tile)
        block = best[1] if best else unit.tile
        if self.holds_aggro(unit):
            stance = self.stance_plan(unit)     # Parry once it holds aggro
            if stance is not None:
                return stance
        holy = self.holy_plan(unit, guardian=True)   # only for a wider Slash Aura
        if holy is not None:
            return holy
        ocean = self.ocean_plan(unit, block, self.reachable(unit).get(block, []))
        if ocean is not None:
            return ocean
        plans = self.plans(unit, tiles={block})
        threat = min(opponents, key=lambda o: abs(o.tile[0] - ward.tile[0]) +
                     abs(o.tile[1] - ward.tile[1]))
        def priority(p):
            # Meteor Strike: a Stun skill only once its crit Stun is
            # unlocked and its CRIT on this target is 100%.
            if (p.skill.crit_stun and p.target is not None
                    and self.crit_rate(unit, p.target, p.skill) >= 100):
                return 0
            stuns = self.would_concuss(p)
            if stuns:                         # Shake from 10, Earthquake: the most Stuns
                return -stuns
            if (p.skill.stagger_every_hits and self.with_hits(p.skill, p.target).hit_count
                    >= p.skill.stagger_every_hits):
                return 1                      # Rock Barrage: a Stagger skill then
            if p.skill.center_stun and p.target.tile == p.center and self.can_stun(p.target):
                return 0                      # Water Ball at 20, right on it
            if p.skill.disorient or p.skill.landed_disorient:
                return 0.5                    # Slash Aura, Aimed Shot from 10: right after Stun
            rank = guardian_skill_priority(p.skill)
            if rank > 2.5 and p.skill.windswept and any(
                    v.enemy is not None and v.enemy.skill
                    and (not v.skill_timer.delayed or self.in_storm(v))
                    for v, _ in p.hits):
                return 2.5                    # Gust from 10: delays a skill, after Knockback
            return rank
        cc = [p for p in plans if not p.is_basic and priority(p) < 4
              and not self.pushes_closer(unit, p)]
        if not any(priority(p) <= 0 for p in cc):       # Earth Wall: right after Stun
            wall = self.guardian_wall(unit, ward, block)
            if wall is not None:
                return wall
        if cc:
            return min(cc, key=lambda p: (priority(p), p.target is not threat, p.target.hp,
                                          -len(p.hits)))
        barrier = self.barrier_plan(unit, self.likely_target(unit), {block})
        if barrier is not None:
            return barrier
        path = self.reachable(unit).get(block, [])
        aggro = self.pick_aggro(unit, self.aggro_plans(unit, block, path), prefer=threat)
        if aggro is not None:                # Aggro skills after CC
            return aggro
        basics = [p for p in plans if p.is_basic]
        if basics:
            return min(basics, key=lambda p: (p.target.hp, -p.target.tile[1]))
        path = self.reachable(unit).get(block, [])
        return Plan(None, block, path) if path else None

    def soar_escape(self, unit, left):
        """(walking, Soaring): how far from the enemies it can get with this
        much movement."""
        was, unit.movement.left = unit.movement.left, left
        try:
            return tuple(max([self.nearest_enemy_distance(unit, t)
                              for t in list(self.reachable(unit, soaring=fly)) + [unit.tile]])
                         for fly in (False, True))
        finally:
            unit.movement.left = was

    def soar_strands(self, unit, more):
        """True if no enemy can be walked to, but one could be attacked within
        2 turns of Soaring (`more`: the skill's Movement)."""
        if unit.strategy not in BUFFING:
            return False
        opponents = self.opponents(unit)
        if any(unit.tile in unit.range_tiles(o.tile) and not self.walled(unit, unit.tile, o.tile)
               for o in opponents) or not all(self.cut_off(unit, o) for o in opponents):
            return False
        goals = set(t for o in opponents for t in unit.range_tiles(o.tile)
                    if not self.walled(unit, t, o.tile)) - self.occupied(exclude=unit)
        steps = self.walk_distances(goals, unit.side, soaring=True).get(unit.tile)
        return steps is not None and steps <= 2 * (self.movement_left(unit) + more)

    def soar_plan(self, unit):
        """Soar, or None. On itself to get away (Kiting: boxed in, at Low HP,
        or with an Extra Attack to spend while an enemy is next to it;
        Support: at Low HP), only if walking doesn't do as well. Then on an
        ally that's boxed in at Low HP, and on whoever (itself too) can't walk
        to any enemy."""
        if unit.character is None or unit.is_golem or unit.strategy not in SOAR_STRATEGIES + BUFFING:
            return None
        skill = next((s for s in unit.usable_skills() if s.pass_over_enemies), None)
        if skill is None:
            return None
        if (unit.strategy in SOAR_STRATEGIES and not unit.soaring
                and unit.movement.left + skill.soar_movement > 0):
            low = is_low_hp(unit.hp, unit.max_hp)
            walk = self.soar_escape(unit, unit.movement.left)[0]
            fly = self.soar_escape(unit, unit.movement.left + skill.soar_movement)[1]
            extra = unit.on_extra_attack and self.nearest_enemy_distance(unit, unit.tile) <= 1
            if fly > walk and (low or unit.strategy == "kiting" and (walk <= 1 or extra)):
                return Plan(skill, unit.tile, [], heal_target=unit)
        needy = []
        for u in self.friends(unit):
            if u.is_golem or u.soaring:
                continue
            boxed = False
            if u is not unit and unit.strategy in SOAR_STRATEGIES and u.strategy in RETREATING \
                    and is_low_hp(u.hp, u.max_hp):
                left = self.movement_left(u)
                walk = self.soar_escape(u, left)[0]
                boxed = walk <= 1 < self.soar_escape(u, left + skill.soar_movement)[1]
            if boxed or self.soar_strands(u, skill.soar_movement):
                needy.append((not boxed, u is not unit, u))
        if not needy or any(p.kills for p in self.plans(unit)):
            return None
        for _, _, ally in sorted(needy, key=lambda n: n[:2]):
            if ally is unit:
                return Plan(skill, unit.tile, [], heal_target=unit)
            spots = [(len(path), -tile[1], tile, path) for tile, path in self.reachable(unit).items()
                     if ally.tile in unit.heal_tiles(tile)]
            if spots:
                _, _, tile, path = min(spots, key=lambda s: s[:3])
                return Plan(skill, tile, path, heal_target=ally)
        return None

    def retreat(self, unit):
        """Low HP: get behind or next to an ally, as far from enemies as
        possible; attack only from there."""
        friends = [u for u in self.friends(unit) if u is not unit]
        reach = self.reachable(unit)
        spots = [t for t in reach if any(is_near(t, f.tile) for f in friends)] or list(reach)
        tile = max(spots, key=lambda t: (self.nearest_enemy_distance(unit, t),
                                         -len(reach[t]), t[1]))
        plans = [p for p in self.plans(unit, tiles={tile}) if p.is_basic]
        if plans:
            return min(plans, key=lambda p: (p.target.hp, -p.target.tile[1]))
        return Plan(None, tile, reach[tile]) if reach[tile] else None

    # --- doing things --------------------------------------------------
    def move(self, unit, path):
        enemies = set() if unit.soaring else set(o.tile for o in self.opponents(unit))
        if self.pools and path:               # as short a way over a Healing Pool, if hurt
            path = self.pool_way(unit, path[-1], len(path)) or path
        for step in path:
            if unit.movement.left <= 0:
                break
            unit.tile = unit.movement.step(unit.tile, step, enemies)
            unit.moved_by_choice = True
            if self.pools:
                self.pool_heal(unit)

    def damage(self, attacker, target, amount, source):
        if not target.alive:
            return
        if target.charge is not None and amount > 0:     # Primordial Launcher
            taken = target.charge[0].charge_taken
            amount = (reduce_tick(amount, -taken) if taken < 0
                      else amount * (100 + taken) // 100)
        target.hp = max(0, target.hp - amount)
        if target.hp == 0 and target.immortal_cycle != self.cycles and self.sanctuaries:
            self.sanctuary_save(target)       # before Immortality spends its own save
        if target.hp == 0:
            self.immortality(target)
        if source != STALL_SOURCE:
            self.real_hits += 1
        self.summary.hit(attacker.uid if attacker else source, target.uid, amount, source)
        if not target.alive:
            killer = attacker.uid if attacker else source
            self.summary.death(target.uid, killer, source)
            if attacker is not None and attacker is not target and source != "Thorns":
                self.bloodthirst(attacker)        # Thorns kills don't count
            if attacker is not None and is_near(attacker.tile, target.tile):
                attacker.killed_next_to = True
            if target.is_golem:
                target.character.caster.golem = None
            elif target.character is not None and target.character.golem is not None:
                for u in self.units:          # a golem dies with its caster
                    if u.character is target.character.golem and u.alive:
                        u.hp = 0
                        self.summary.death(u.uid, killer, "Caster died")
                target.character.golem = None
            for u in self.units:              # its Wind Barriers go with it
                if u.wind_barrier is not None and u.wind_barrier.caster is target:
                    u.wind_barrier = None

    def strike(self, attacker, target, skill, source, weapon=None, dodgeable=True,
               amount=None, crit=False):
        """One real hit: evasion, crit (Stagger 1), damage, on-hit effects.
        amount: the hit's ticks ([main, Bonus Damage...]) or one number.
        Evasion takes the whole hit. % reductions (Parry, then Block)
        multiply every tick, each down to its 5% floor. Deep Wounds
        adds its own tick of true damage. Returns the damage dealt."""
        if not target.alive:
            return 0
        crit_pct = None
        if skill is not None and skill.before_slow:
            target.slowed = True              # Assassinate: before the evasion roll
        if skill is not None and skill.undodgeable:
            dodgeable = False                 # Meteor Strike
        if attacker is not None and attacker.blessing().get("undodgeable"):
            dodgeable = False                 # Optika's Divine Barrage, level 10
        if amount is None:
            crit_pct = self.roll_crit(attacker, target, skill)
            if (skill is not None and (skill.armor_break or skill.before_shatter
                                          or skill.waterlogged_before)
                    and attacker is not None):
                # Sunder: the Armor Break goes on first (if the hit lands),
                # so this hit benefits from it.
                if dodgeable and self.evades(target):
                    lost = evaded_damage(sum(self.hit_ticks(attacker, target, skill,
                                                            crit_pct, weapon)))
                    if lost:
                        self.damage(attacker, target, lost, source)
                    return lost
                dodgeable = False
                if skill.armor_break:
                    self.apply_break(target, "physical_defense", skill.armor_break, attacker)
                if skill.before_shatter:      # Boulder Crush
                    self.apply_break(target, "magical_defense", skill.before_shatter, attacker)
                if skill.waterlogged_before:
                    target.waterlogged = True     # Push at 20
            amount = self.hit_ticks(attacker, target, skill, crit_pct, weapon)
        ticks = list(amount) if isinstance(amount, (list, tuple)) else [amount]
        if dodgeable and self.evades(target):
            lost = evaded_damage(sum(ticks))
            if lost:
                self.damage(attacker, target, lost, source)
            return lost
        reductions = []
        parry = getattr(target, "parry", None)
        melee = attacker is not None and is_melee(attacker) and not (
            skill is not None and skill.ranged)       # Spear Throw is ranged
        if parry and attacker is not None and target.character is not None:
            if melee:
                target.parry = None           # only the next melee attack taken
                reductions.append(parry.parry)
            else:                             # ranged: less, and the stance stays
                reductions.append(parry.parry_ranged)
                parry = None
        vengeance = (attacker is not None and target.character is not None
                     and not parry and target.charge is None
                     and self.has_gear_effect(target, "vengeance_parry"))
        if vengeance:                         # always-up Parry Stance, every attack
            reductions.append(VENGEANCE_REDUCTION if melee else VENGEANCE_RANGED_REDUCTION)
        barrier = target.barrier() if attacker is not None else None
        if barrier is not None and barrier.skill.barrier_reduction:
            reductions.append(barrier.skill.barrier_reduction)
        if attacker is not None and target.buffs and target.stats().get("damage_reduction"):
            reductions.append(target.stats()["damage_reduction"])     # Taunt
        if attacker is not None and getattr(attacker, "disoriented", False):
            reductions.append(DISORIENTED_REDUCTION)    # deals 50% damage
        blocked = self.block(target)
        if blocked:
            reductions.append(blocked)
        immune = ticks[0] == 0                # Suppression: immune to this type
        if skill is not None and skill.true_conversion:
            reductions, immune = [], False    # True Damage: nothing reduces it
        for pct in reductions:                # multiplicative, always
            ticks = [reduce_tick(t, pct) for t in ticks]
        if (skill is not None and skill.backstab_percent and attacker.character is not None
                and attacker.character.class_info().has(
                    "deep_wounds", attacker.character.class_rank())
                and self.is_backstab(attacker, target)):
            ticks.append(true_damage(sum(ticks) * DEEP_WOUNDS_PERCENT // 100))
        holy_true = self.holy_true_damage(attacker)
        if holy_true and not immune:
            ticks.append(holy_true)           # Holy Sword (level 20)
        amount = sum(ticks)
        quiver = self.quiver_element(attacker, skill, weapon)
        is_crit = crit_pct is not None or crit
        if is_crit:                           # Earth quiver: crits Stagger 2
            target.movement.stagger(EARTH_QUIVER_STAGGER if quiver == "earth" else CRIT_STAGGER)
        for tick in ticks:
            if tick > 0:
                self.damage(attacker, target, tick, source)
        if is_crit and skill is not None and target.alive:
            if skill.crit_unarmored:          # after the hit: it doesn't benefit
                target.unarmored = True
            if skill.crit_stun:
                self.stun(target, skill.crit_stun)
        if quiver == "water" and is_crit and target.alive:
            self.push(attacker, target, attacker.tile, WATER_QUIVER_KNOCKBACK)
        if quiver == "wind" and source != WIND_ARROW:
            self.wind_arrow(attacker, target)
        if amount > 0 and source != EXPLOSION:
            self.explode(attacker, target, amount, weapon)
        self.thorns(target, attacker, amount, skill)
        self.finisher(attacker, target)
        if parry and attacker is not None and target.character is not None:
            if target.alive and attacker.alive:
                self.counterattack(target, attacker, parry.parry_counter, parry.parry_break)
                self.parry_extra_attack(target)
        elif vengeance and source not in ("Parry", "Vengeance Parry"):
            self.vengeance_parry(target, attacker)
        if target.provoking is not None:
            self.provoking_counter(target, attacker, melee)
        if melee and target.alive and attacker.alive and target.barrier() is not None:
            self.barrier_hit(target.barrier(), attacker)
        if attacker.enemy is not None and getattr(attacker.enemy, "armor_break", 0):
            # Trial: Armor Breaker - the same Armor Break as gear (1 Cycle).
            self.apply_break(target, "physical_defense", attacker.enemy.armor_break, attacker)
        for item in self.on_hit_items(attacker, weapon):
            for value in item.effects("armor_break"):
                self.apply_break(target, "physical_defense", value, attacker)
            for value in item.effects("shatter"):
                self.apply_break(target, "magical_defense", value, attacker)
            for value in item.effects("poison"):
                target.poison.append((value, attacker.uid))
        if attacker.enemy is not None:
            element = getattr(skill, "element", None) or attacker.enemy.element
        elif weapon is None:
            element = attacker.character.attack_element(skill)
        else:
            element = getattr(skill, "element", None)
        if skill is not None and skill.fire_damage:
            element = "fire"                  # True Meteor
        if element == "wind" and amount > 0 and target.windswept:
            self.set_off_windswept(target)
        if skill is not None and skill.bleed_percent and amount > 0:
            bled = amount
            if skill.burn_percent:            # Sama's Bow: its physical hit only
                bled = ticks[0]
            target.bleed += bled * skill.bleed_percent   # Bleed: /100 at the tick
            target.bleeder = attacker.uid
        if (skill is not None and skill.burn_percent and amount > 0
                and element != "fire"):       # a fire quiver Burns already
            self.burn.fire_hit(target.uid, amount - (ticks[0] if skill.bleed_percent else 0))
            self.burner[target.uid] = attacker.uid
        if element == "fire" and amount > 0:
            self.burn.fire_hit(target.uid, amount, self.burn_percent(attacker, skill))
            self.burner[target.uid] = attacker.uid
        if self.sanctified:
            self.sanctify()
        return amount

    def explode(self, attacker, target, amount, weapon=None):
        """Explosive Attacks (the main weapon): 25% of the damage dealt, as
        physical damage, to the target and to the attacker. Each side's PDEF
        reduces its part (at least 5%)."""
        if attacker.character is None or weapon is not None:
            return
        main = attacker.character.equipment.get("weapon")
        if main is None or not main.effects("explosive_attacks"):
            return
        blast = amount * EXPLOSIVE_PERCENT // 100
        if blast <= 0:
            return
        for unit in (target, attacker):
            if unit.alive:
                hit = after_defense(blast, unit.stats().get("physical_defense", 0))
                self.damage(attacker, unit, hit, EXPLOSION)

    def conduit_booster(self, attacker, stats):
        """Conduit-Booster: each attack spends MP from the character's chosen
        range (min 2), up to what's left (0 MP: skipped), for +1% Heavy
        Hitter Bonus per 2 MP on that hit. Only when the hit has Heavy Hitter
        damage. Returns the % added."""
        c = attacker.character
        if c is None or not c.implicit_total("conduit_booster"):
            return 0
        low, high = c.conduit_booster
        if high <= 0 or attacker.mp <= 0 or stats.get("heavy_hitter_damage", 0) <= 0:
            return 0
        low = max(CONDUIT_BOOSTER_MIN_MP, low)
        high = max(low, high)
        spend = min(attacker.mp, low + int(self.rng.random() * (high - low + 1)))
        attacker.mp -= spend
        return spend // CONDUIT_BOOSTER_MP_PER_PERCENT

    def conduit(self):
        """Cycle Start: each character with Conduit N spends its chosen % of
        max MP (normal or boss setting) and gains N% of the MP spent as PATK
        for 3 Cycles. Stacks; each stack lasts its own 3 Cycles."""
        for u in self.units:
            if not u.alive or u.character is None:
                continue
            n = sum(sum(item.effects("conduit")) for item in u.character.equipment.values()
                    if item is not None)
            if not n:
                continue
            settings = u.character.conduit_settings
            cost = u.max_mp * settings["boss" if self.boss_battle else "normal"] // 100
            if cost <= 0:
                continue
            if u.mp < cost:
                if settings["exact"]:
                    continue                  # exact: not enough, skip this Cycle
                cost = u.mp                   # up to: what's left
            if cost <= 0:
                continue
            u.mp -= cost
            u.conduit_stacks = u.conduit_stacks + [
                (cost * n // 100, self.cycles + CONDUIT_CYCLES - 1)]

    def heros_power(self):
        """Cycle Start: Hero's Power (Fake) rolls +10-20 to all attributes for
        the whole party, replacing last Cycle's. Two wearers don't stack:
        the latest roll is kept. Gone while no wearer is alive."""
        self.hero_power = 0
        low, high = HEROS_POWER_RANGE
        for u in self.units:
            if (u.alive and u.side == ALLY and u.character is not None
                    and self.has_gear_effect(u, "heros_power_fake")):
                self.hero_power = low + int(self.rng.random() * (high - low + 1))

    def quiver_element(self, attacker, skill, weapon=None):
        """The quiver's element on a bow hit (basic attacks and Bow Arts, not
        spells or a dagger's Follow Up), or None."""
        if (attacker.character is None or weapon is not None
                or attacker.character.weapon_type() != "bow"
                or (skill is not None and skill.category == SPELL)):
            return None
        return attacker.character.quiver_element()

    def wind_arrow(self, attacker, target):
        """Wind quiver: each bow hit also hits 1 enemy right beside the target
        (up, down, left, right; the first found) for 25% of its own
        calculation (like Cleave, then 25%); can't be evaded."""
        r, c = target.tile
        for tile in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
            other = self.unit_at(tile)
            if other is not None and other.side == target.side and other is not target:
                crit_pct = self.roll_crit(attacker, other)
                ticks = self.hit_ticks(attacker, other, None, crit_pct, echo=False)
                ticks = [scale_tick(t, WIND_ARROW_PERCENT) for t in ticks]
                self.strike(attacker, other, None, WIND_ARROW, dodgeable=False,
                            amount=ticks, crit=crit_pct is not None)
                return

    def execute(self, unit, plan, extra_attack=False):
        """Do the plan's action. Returns how many Extra Attacks it earned."""
        self.acting = unit
        self.evaded_by = []
        if plan.skill is None or plan.is_basic or plan.skill.damage_type is not None:
            self.summary.attack(unit.uid)
        try:
            bonus = self._execute(unit, plan, extra_attack)
            for target in self.evaded_by:     # after the attack
                self.provoking_counter(target, unit, is_melee(unit) and not (
                    plan.skill is not None and plan.skill.ranged))
            return bonus
        finally:
            self.acting = None
            if self.sanctified:
                self.sanctify()

    def _execute(self, unit, plan, extra_attack=False):
        skill, target = plan.skill, plan.target
        bonus = 0
        self.attack_serial += 1
        if skill is not None and not plan.is_basic:
            if unit.character is not None:
                unit.mp -= unit.character.skill_mp_cost(skill) * (
                    2 if plan.bonus and not skill.stealth else 1)    # Stealth: the same MP
                unit.character.record_skill_use(skill.name)   # Skill Level uses
                if skill.divine:
                    unit.character.divine_used[skill.name] = self.floor
                if skill.favour_max:
                    unit.character.irene_favour = 0
                if skill.stance_max:
                    unit.hps = 0              # Pierce the Heavens uses every HPS
            # Consecutive uses (Spinning Strike): usable_skills already added
            # this use's bonus; count it.
            name, count = unit.skill_chain
            unit.skill_chain = (skill.name, count + 1 if name == skill.name else 1)
        elif plan.is_basic:
            unit.skill_chain = (None, 0)              # a Basic Attack breaks the chain
        if skill is not None and skill.aggro and plan.aggro_targets:
            victims = plan.aggro_targets
            if skill.aggro_ring:              # everyone in it, already held or not
                victims = [o for o in self.opponents(unit)
                           if in_aggro_reach(skill, unit.tile, o.tile)]
            for victim in victims:
                if victim.alive:
                    victim.aggro_on = unit.uid     # a new Taunt replaces an old one
                    victim.aggro_turns = AGGRO_TURNS
                    if skill.aggro_disorient:
                        victim.disoriented = victim.taunt_disoriented = True
                    if skill.aggro_sluggish:
                        victim.sluggish = victim.taunt_sluggish = True
            if skill.provoke_counter:
                unit.provoking = skill        # until its next Turn Start
            if skill.aggro_buff:              # Taunt: until its next Turn Start
                unit.buffs[skill.name] = (dict(skill.aggro_buff), TURN_BUFF)
            return 0
        if skill is not None and skill.pass_over_enemies:
            soarer = plan.heal_target if plan.heal_target is not None else unit
            before = soarer.stats().get("movement", 0)
            gains = {"movement": skill.soar_movement, "extra_attack": skill.soar_extra_attack}
            soarer.buffs[skill.name] = (dict((k, v) for k, v in gains.items() if v),
                                        self.cycles + SOAR_CYCLES - 1)
            if soarer is unit:                 # its Movement counts right away
                unit.movement.left += max(0, unit.stats().get("movement", 0) - before)
            return 0
        if skill is not None and skill.stealth:
            self.start_stealth(unit, skill, plan.bonus)
            return 0
        if skill is not None and skill.parry:
            unit.parry = skill                # Parry Stance until its next Turn Start
            if skill.parry_sanctifies:
                self.give_sanctified(unit)
            return 0
        if skill is not None and skill.storm_percent:
            storm = Storm(unit, skill, dict(unit.stats()))
            unit.character.primordial_storm = (skill, storm.stats, self.floor)
            self.start_storm(storm)
            self.storm_strike(storm)
            return 0
        if skill is not None and skill.charge_cycles:
            unit.charge = (skill, self.cycles + skill.charge_cycles - 1)
            return 0
        if skill is not None and skill.ocean_cycles:
            self.start_ocean(unit, skill)
            return 0
        if skill is not None and skill.golem_percent:
            unit.character.golem = Golem(unit.character, skill)
            self.place_golem(unit)
            return 0
        if skill is not None and skill.wall_cycles:
            self.raise_wall(unit, skill, plan.wall)
            return 0
        if skill is not None and skill.holy_cycles:
            unit.holy = skill                 # Holy Sword State: 3+ full Cycles after this
            unit.holy_until = self.cycles + skill.holy_cycles
            return 0
        if skill is not None and skill.blessing_attacks:
            unit.character.divine_barrage = (skill, skill.blessing_attacks, self.floor)
            return 0
        if skill is not None and skill.disorient_all:
            for foe in self.opponents(unit):
                if foe.alive:
                    foe.disoriented = True
                    foe.disoriented_until = self.cycles + 1
            return 0
        if skill is not None and skill.buff_cycles:
            before = unit.stats().get("movement", 0)
            gains = dict(skill.buff_stats)
            if skill.buff_grows:              # Demonic Advent: with the Area Level
                gains = dict((k, v * unit.enemy.power // 100) for k, v in gains.items())
            unit.buffs[skill.name] = (gains, TURN_BUFF if skill.buff_until_turn
                                       else self.cycles + skill.buff_cycles)
            # Its Movement counts right away (a refresh gives nothing extra).
            unit.movement.left += max(0, unit.stats().get("movement", 0) - before)
            if unit.enemy is not None and skill.buff_stats.get("movement"):     # Run
                goal = (unit.forced if unit.forced is not None and unit.forced.alive
                        else unit.lock)       # under Aggro: to the taunter
                closer = self.move_closer(unit, goal)
                if closer is not None:
                    self.move(unit, closer.path)
            return 0
        if plan.heal_target is not None and skill.cleanse:
            self.cast_purify(unit, plan.heal_target, skill)
            return 0
        if skill is not None and skill.sanctuary_cycles:
            self.sanctuaries[unit.uid] = Sanctuary(skill, self.cycles + skill.sanctuary_cycles)
            self.sanctuary_revive(unit)
            return 0
        if skill is not None and skill.revives:
            self.revive(unit, plan.heal_target, skill, plan.center)
            return 0
        if skill is not None and skill.pool_cycles:
            self.set_pool(unit, skill, plan.center)
            return 0
        if plan.heal_target is not None and skill.barrier_cycles:
            plan.heal_target.wind_barrier = Barrier(unit, skill, self.cycles + skill.barrier_cycles)
            return 0
        if plan.heal_target is not None:
            patient = plan.heal_target
            if patient.is_golem and not skill.centered_area:
                return 0
            if skill.centered_area:           # Mass Heal
                for ally in self.heal_area(unit, skill, plan.center):
                    self.heal_unit(unit, ally, skill, ally.tile == plan.center)
            else:
                self.heal_unit(unit, patient, skill)
            if skill.heal_buff:               # after its own healing
                unit.buffs[skill.name] = ({"healing_percent": skill.heal_buff}, self.cycles + 1)
            return 0
        name = skill.name if skill is not None else "Basic Attack"
        if plan.is_basic:
            if skill is None and unit.character is not None and unit.weapon_type == "bow":
                gain, cap, save = unit.barrage_stats()
                hits = unit.barrage.attack(target.uid, gain, cap, save,
                                           floor=unit.barrage_floor())
                rapid = unit.character.perk_flag("rapid_fire")
                for shot in range(hits):
                    if not (target.alive and unit.alive):
                        break                     # remaining hits are lost
                    if rapid and shot:            # Rapid Fire: 2nd +5%, 3rd +10%...
                        crit_pct = self.roll_crit(unit, target)
                        amount = self.hit_ticks(unit, target, None, crit_pct,
                                                damage_boost=RAPID_FIRE_PERCENT * shot)
                        if not unit.blessing().get("undodgeable") and self.evades(target):
                            lost = evaded_damage(sum(amount))
                            if lost:
                                self.damage(unit, target, lost, name)
                            continue
                        self.strike(unit, target, None, name, dodgeable=False,
                                    amount=amount, crit=crit_pct is not None)
                    else:
                        self.strike(unit, target, None, name)
                if unit.blessing():               # one Basic Attack of it used
                    blessed, left, floor = unit.character.divine_barrage
                    unit.character.divine_barrage = (blessed, left - 1, floor)
            else:
                crit_pct = self.roll_crit(unit, target, skill)
                ticks = self.hit_ticks(unit, target, skill, crit_pct)
                victims = self.cleave_victims(unit, target) if skill is None else []
                if skill is None:
                    ticks[0] = self.with_focused_slash(unit, victims, ticks[0])
                evaded = self.evades(target)
                if evaded:
                    if evaded_damage(sum(ticks)):
                        self.damage(unit, target, evaded_damage(sum(ticks)), name)
                elif crit_pct is not None:
                    target.movement.stagger(CRIT_STAGGER)
                if not evaded:
                    self.strike(unit, target, skill, name, dodgeable=False, amount=ticks)
                for v in victims:
                    # Cleave is an AOE: each target gets its own calculation
                    # (its own crit roll, defense, debuffs). It can't be evaded.
                    if not v.alive:
                        continue
                    v_crit = self.roll_crit(unit, v)
                    v_ticks = self.hit_ticks(unit, v, None, v_crit)
                    v_ticks[0] = self.with_focused_slash(unit, victims, v_ticks[0])
                    self.strike(unit, v, None, "Cleave", dodgeable=False, amount=v_ticks,
                                crit=v_crit is not None)
            if (unit.character is not None and uses_extra_attack_meter(unit.weapon_type)
                    and not extra_attack):
                if skill is None or skill.fills_extra_attack_meter:
                    filled = unit.fill_meter(unit.stats().get("extra_attack", 0))
                    for _ in range(filled):       # one stab per time it fills
                        self.relentless_stab(unit, target)
                    bonus += filled
            elif (unit.character is not None and extra_attack and skill is None
                    and uses_extra_attack_meter(unit.weapon_type)):
                # Extra Attack Extra Attack (spear mod): an Extra Attack adds
                # this much to the meter (still 10 per Extra Attack).
                bonus += unit.fill_meter(unit.stats().get("extra_attack_extra_attack", 0))
        elif skill.combo_hits:
            self.divine_combo(unit, target, skill, name)
        elif skill.dance:
            self.spear_dance(unit, target, skill, name)
        elif skill.wave_from:
            self.slash_aura(unit, plan.center, skill, name)
        elif skill.repeat_divisor:
            self.cyclone(unit, skill, name)
        elif skill.ring:
            self.spin_slash(unit, skill, name)
        elif skill.rain_hits:
            self.arrow_rain(unit, plan, skill, name)
        elif skill.hit_count:
            self.rolled_hits(unit, target, skill, name)
        elif skill.strikes and unit.character is not None:
            self.multi_strike(unit, [v for v, _ in plan.hits], skill, name)
        elif skill.strikes:
            self.enemy_strikes(unit, target, skill, name)
        else:
            if unit.character is not None and unit.weapon_type == "bow":
                gain, cap, save = unit.barrage_stats()
                unit.barrage.skill(target.uid, save, cap=cap, floor=unit.barrage_floor())
            if skill.ground_cycles or skill.primordial:    # its tiles, wherever the target ends up
                burning = [t for t in (target.tile, plan.extra_tile) if t is not None]
            landed = set()
            swept = set(v.uid for v, _ in plan.hits if v.windswept)
            aoe = skill.area or skill.centered_area or skill.all_enemies
            self.aoe_targets = len(plan.hits) if aoe else 1
            hits, middle = plan.hits, None
            if skill.centered_area:
                self.area_center = plan.center
                middle = self.unit_at(plan.center)
            if skill.scatter:                 # the outer ones are pushed first
                hits = sorted(hits, key=lambda h: h[0] is middle)
            try:
                for victim, _ in plan.hits:
                    if victim.alive and self.strike(unit, victim, skill, name) > 0:
                        landed.add(victim.uid)
            finally:
                self.aoe_targets = 1
                self.area_center = None
            if skill.ground_cycles or skill.primordial:
                self.set_ground(unit, skill, burning)
            if skill.aftershocks:
                self.quakes.append(Aftershocks(unit, skill))
            if skill.typhoon_hits:            # a new one replaces its caster's old one
                self.typhoons[unit.uid] = Typhoon(unit, skill, self.cycles)
            if skill.ground_returns:          # the floor's next battles start with it
                unit.character.primordial_fire = (skill, self.grounds[burning[0]].stats,
                                                  self.floor)
            if skill.random_push:             # before what comes after the skill
                self.tidal_wave(unit, [v for v, _ in hits if v.uid in landed], skill)
            if skill.others_break and landed:             # Mys: everyone else
                struck = set(v.uid for v, _ in hits)
                for other in self.opponents(unit):
                    if other.alive and other.uid not in struck:
                        for stat in ("physical_defense", "magical_defense"):
                            self.apply_break(other, stat, skill.others_break, unit, more_cycles=1)
            for victim, _ in hits:
                if not victim.alive:
                    continue
                if skill.stagger and victim.uid in landed:    # only if it hit
                    victim.movement.stagger(skill.stagger)
                    self.earth_affinity(unit, victim, skill)
                if (unit.enemy is not None and getattr(unit.enemy, "skill_stagger", 0)
                        and skill.category != BASIC_ATTACK      # not a mage's Bolt
                        and victim.uid in landed):
                    victim.movement.stagger(unit.enemy.skill_stagger)   # Trial: Earthen
                if skill.stun and victim.uid in landed:
                    self.stun(victim, skill.stun)
                if skill.after_break and victim.uid in landed:   # Puncture
                    self.apply_break(victim, "physical_defense", skill.after_break, unit)
                if skill.after_shatter and victim.uid in landed:   # Aimed Shot, M bow
                    self.apply_break(victim, "magical_defense", skill.after_shatter, unit)
                if skill.landed_stagger and victim.uid in landed:
                    victim.movement.stagger(skill.landed_stagger)
                    self.earth_affinity(unit, victim, skill)
                if skill.concussion and victim.uid in landed:
                    self.concuss(victim)
                if skill.typhoon_hits and victim.uid in landed:
                    self.typhoon_debuffs(victim, skill, victim.uid in swept)
                if skill.windswept and victim.uid in landed:
                    victim.windswept = max(victim.windswept, skill.windswept)
                if skill.scorch and victim.uid in landed:    # the longer one stays
                    victim.scorched = max(victim.scorched, skill.scorch)
                if victim.uid in landed:      # Holy Light Burst: everything it hit
                    if skill.landed_stun:
                        self.stun(victim, skill.landed_stun)
                    if skill.center_stun and victim is middle:   # Water Ball
                        self.stun(victim, skill.center_stun)
                    if skill.landed_unarmored:
                        victim.unarmored = True
                    if skill.landed_barrierless:
                        victim.barrierless = True
                    if skill.landed_disorient:
                        victim.disoriented = True
                    if skill.landed_slow:
                        victim.slowed = True
                    if skill.landed_sluggish:
                        victim.sluggish = True
                for mod in (unit.weapon.skill_mods("innate_spell")
                            if is_innate(skill, unit.weapon) else []):
                    if mod.stat:
                        victim.stat_mods[mod.stat] = victim.stat_mods.get(mod.stat, 0) + mod.value
                if skill.knockback and victim.uid in landed \
                        and not skill.random_push:               # only a hit pushes
                    if skill.scatter:
                        self.scatter_push(unit, victim, plan.center, victim is middle, skill)
                    else:
                        self.push(unit, victim, unit.tile, self.push_tiles(unit, skill))
                    if skill.waterlogged:     # after its own push
                        victim.waterlogged = True
                    self.water_affinity(unit, victim, skill)
            if is_innate(skill, unit.weapon):
                for gain in unit.weapon.effects("after_innate_spell_gain"):
                    key = repr(sorted(gain.items()))
                    if key in unit.used_gains:
                        continue              # one stack max, whole battle
                    unit.used_gains.add(key)
                    for stat, value in gain.items():
                        bucket = unit.attr_buffs if stat in ATTRIBUTES else unit.stat_mods
                        bucket[stat] = bucket.get(stat, 0) + value
        if (skill is not None and skill.kill_cooldown and unit.enemy is not None
                and any(not v.alive for v, _ in plan.hits)):
            unit.skill_timer.reduce(skill.kill_cooldown)      # Ida
        if (skill is not None and unit.character is not None
                and uses_extra_attack_meter(unit.weapon_type)):
            # Skill Extra Attack: skills fill the meter by this much, an Extra
            # Attack's skill too (the exception to "only Basic Attacks").
            points = unit.stats().get("skill_extra_attack", 0) + skill.skill_extra_attack
            if points > 0:
                filled = unit.fill_meter(points)
                for _ in range(filled):
                    self.relentless_stab(unit, target)
                bonus += filled
        if not unit.alive:                    # died to its own attack (Thorns...)
            return 0
        # Follow Up: any attack on an enemy right beside, once per turn.
        sub = unit.subweapon
        c = unit.character.class_info() if unit.character is not None else None
        if unit.character is not None and unit.character.dual_wielding():
            sub = OffHand(sub) if c is not None and c.has("second_weapon_follow_up") else None
        if c is not None and c.has("no_follow_up", unit.character.class_rank()):
            sub = None                        # Dagger Specialist: Follow Up is disabled
        if skill is not None and skill.ranged:
            sub = None                        # a ranged skill: no dagger Follow Up
        if (target is not None and target.alive and sub is not None and
                unit.follow_up.try_follow_up(sub.subweapon_type, unit.own_weapon_type,
                                             unit.tile, target.tile)):
            self.strike(unit, target, None, "Follow Up", weapon=sub)
            if uses_extra_attack_meter(unit.weapon_type):
                unit.meter.follow_up(unit.stats().get("extra_attack", 0))
        if unit.stealthed:                    # the attack uses Stealth up
            unit.stealth_attacks -= 1
            if unit.stealth_attacks <= 0:
                self.end_stealth(unit)
        return bonus

    def leftover(self, unit):
        """Spend leftover movement the strategy's way."""
        if unit.movement.left <= 0 or not self.opponents(unit):
            return
        strategy = unit.strategy
        reach = self.reachable(unit)
        if self.grounds:                      # step off a burning tile
            burning = self.burning_for(unit)
            safe = dict((t, p) for t, p in reach.items() if t not in burning)
            if unit.tile in burning and safe:
                tile = min(safe, key=lambda t: (len(safe[t]),
                                                self.nearest_enemy_distance(unit, t), t))
                self.move(unit, safe[tile])
                return
            reach = safe or reach
        if strategy == "aggressive":
            mark = getattr(unit.subweapon, "mark_type", None)
            near = [t for t in reach if any(is_beside(t, o.tile) for o in self.opponents(unit))]
            if not aggressive_moves_after(mark, bool(near)):
                return
            if any(is_beside(unit.tile, o.tile) for o in self.opponents(unit)):
                return
            if near:
                tile = min(near, key=lambda t: (len(reach[t]), -t[1]))
                self.move(unit, reach[tile])
            else:
                plan = self.move_closer(unit, min(self.opponents(unit),
                                                  key=lambda o: (o.hp, -o.tile[1])))
                if plan:
                    self.move(unit, plan.path)
        elif strategy in ("kiting", "support"):
            tile = max(reach, key=lambda t: (self.nearest_enemy_distance(unit, t),
                                             -len(reach[t]), t[1]))
            self.move(unit, reach[tile])

    def opener(self, unit, plan):
        """The Basic Attack to make before the skill in `plan`, or None.
        Every strategy (designer, 2026-12-24): with 10+ Extra Attack a Basic
        Attack earns Extra Attacks and a skill doesn't, so the skill waits
        for one of those."""
        skill = plan.skill
        if (skill is None or plan.is_basic or unit.character is None
                or skill.revives or skill.sanctuary_cycles    # a kill could end the battle first
                or not uses_extra_attack_meter(unit.weapon_type)
                or unit.stats().get("extra_attack", 0) < EXTRA_ATTACK_METER_SIZE):
            return None
        if unit.stealthed:
            return None                       # its Backstab is for the skill
        if unit.blessing() and unit.character.divine_barrage[1] <= 1:
            return None                       # would end Optika's Divine Barrage
        basics = [p for p in self.plans(unit) if p.is_basic]
        if unit.forced is not None and unit.forced.alive:
            basics = [p for p in basics if p.target is unit.forced]
        elif unit.strategy == "focus" and unit.lock is not None and unit.lock.alive:
            basics = [p for p in basics if p.target is unit.lock]
        # From where it stands or where the skill is used, so that the skill
        # can still follow. Aggressive and Focus also walk up to an enemy.
        here = [p for p in basics if p.tile in (unit.tile, plan.tile)]
        if not here and unit.strategy in ("aggressive", "focus"):
            here = basics
        if not here:
            return None
        return max(here, key=lambda p: (p.target is plan.target, p.kills, p.total_damage,
                                        -p.moves, p.tile[1]))

    def drink_potions(self, unit):
        """EXPERIMENTAL (how it's used is assumed): at the start of its turn a
        character drinks up to one HP and one MP Potion of the party's, for
        free, when at or below its own thresholds (Character.potion_at)."""
        if self.potions is None or unit.character is None or unit.is_golem:
            return
        from .loot import POTION_PERCENT
        for kind, have, full in (("hp_potions", unit.hp, unit.max_hp),
                                 ("mp_potions", unit.mp, unit.max_mp)):
            if (have < full and have * 100 <= full * unit.character.potion_at[kind]
                    and self.potions.crystals(kind) > 0):
                self.potions.remove_crystals(kind, 1)
                self.potions_used[kind] = self.potions_used.get(kind, 0) + 1
                back = min(full, have + max(1, full * POTION_PERCENT // 100))
                if kind == "hp_potions":
                    unit.hp = back
                else:
                    unit.mp = back

    def take_turn(self, unit):  # noqa: C901 - one turn, in order
        # Turn Start
        unit.parry = unit.provoking = None    # the stances last until now
        for name in [n for n, (_, until) in unit.buffs.items() if until == TURN_BUFF]:
            del unit.buffs[name]              # Taunt's too
        if unit.poison:
            ticks, unit.poison = unit.poison, []
            for amount, source in ticks:
                attacker = self._unit(source)
                self.damage(attacker, unit, true_damage(amount), "Poison")
        scorch = SCORCH_PERCENT if unit.scorched else 0
        burned = self.burn.start_turn(unit.uid, unit.stats().get("magical_defense", 0), scorch)
        if burned:
            self.damage(self._unit(self.burner.get(unit.uid)), unit, burned, "Burn")
        if unit.bleed and unit.alive:         # Bleed: like Burn, PDEF reduces it
            pooled, unit.bleed = unit.bleed // 100, 0
            tick = after_defense(pooled, max(0, unit.stats().get("physical_defense", 0)))
            self.damage(self._unit(unit.bleeder), unit, tick, "Bleed")
        if not unit.alive:
            return
        stats = unit.stats()                  # HP / MP Regen (after Poison and Burn)
        if stats.get("hp_regen", 0) > 0 and unit.hp < unit.max_hp:
            unit.hp = min(unit.max_hp, unit.hp + unit.max_hp * stats["hp_regen"] // 100)
        if stats.get("mp_regen", 0) > 0:
            unit.mp = min(unit.max_mp, unit.mp + stats["mp_regen"])
        unit.movement.start_turn(unit.stats().get("movement", 0))
        if unit.sluggish:                     # after Stagger, rounded down
            unit.movement.left //= 2
        unit.movement.last_lost = max(0, unit.stats().get("movement", 0)) - unit.movement.left
        unit.wary = (not self.grounds or GROUND_AVOID_CHANCE >= 100
                     or self.rng.random() * 100 < GROUND_AVOID_CHANCE)
        unit.forced = None
        if unit.aggro_turns > 0:              # Aggro: this turn is forced
            unit.aggro_turns -= 1             # (a stunned turn uses it up too)
            unit.forced = self._unit(unit.aggro_on)
        if unit.stunned:
            unit.stunned -= 1
            if not unit.stunned:              # the Stun is over: 1 Cycle immune
                unit.stun_free_from = self.cycles + 2
            unit.earth_marked = 0             # its Staggered turn is over
            unit.scorched = max(0, unit.scorched - 1)
            self.worlds_time(unit)            # Turn End check
            return
        if unit.charge is not None:           # Primordial Launcher: no turn
            unit.earth_marked = 0
            unit.scorched = max(0, unit.scorched - 1)
            self.worlds_time(unit)
            return
        unit.follow_up.new_turn()
        unit.relentless_used = 0
        unit.moved_by_choice = False
        unit.killed_next_to = False
        if unit.enemy is not None:
            unit.skill_turn = unit.skill_timer.next_turn_uses_skill(self.cycles)
        actions = unit.stats().get("attacks_per_turn", 1)
        extra = 0                             # Extra Attacks earned this turn
        chained = 0                           # Extra Attacks in a row (cap)
        self.drink_potions(unit)              # free, like a bonus action
        cast = self.bonus_plan(unit)          # bonus actions, before the attack
        while cast is not None:               # (each is a buff that isn't up yet)
            self.execute(unit, cast)
            cast = self.bonus_plan(unit)
        while actions + extra > 0 and self.winner() is None:
            is_extra = actions == 0
            if is_extra:
                if chained >= MAX_EXTRA_ATTACKS_IN_A_ROW:
                    break
                chained += 1
                extra -= 1
            else:
                actions -= 1
            unit.on_extra_attack = is_extra
            plan = self.next_plan(unit, is_extra)
            if plan is None:
                break
            self.move(unit, plan.path)
            if plan.skill is None and plan.target is None and plan.heal_target is None:
                break                         # only moved closer
            # An Extra Attack doesn't fill the Extra Attack Meter.
            extra += self.execute(unit, plan, extra_attack=is_extra)
            if not unit.alive:
                return
            if unit.charge is not None:
                break
        if self.winner() is None and unit.charge is None:
            self.pool_detour(unit)
            self.leftover(unit)
            if self.pools:                    # (it may have got there without walking)
                self.pool_heal(unit)
        # Turn End
        self.worlds_time(unit)
        unit.earth_marked = 0                 # the Staggered turn is over
        unit.scorched = max(0, unit.scorched - 1)
        if unit.mark is not None:
            near = any(is_near(unit.tile, o.tile) for o in self.opponents(unit))
            unit.mark.end_turn(near_enemy=near, killed=unit.killed_next_to,
                               moved_by_choice=unit.moved_by_choice)

    def _unit(self, uid):
        for u in self.units:
            if u.uid == uid:
                return u
        return None

    def run(self):
        """Fight until one side is wiped. Returns a BattleResult."""
        allies = [u for u in self.units if u.side == ALLY]
        enemies = [u for u in self.units if u.side == ENEMY]
        first = first_side([u.stats() for u in allies if u.alive], [u.stats() for u in enemies])
        order = (ALLY, ENEMY) if first == "party" else (ENEMY, ALLY)
        winner = self.winner()
        quiet = 0
        while winner is None and self.cycles < MAX_CYCLES:
            self.cycles += 1
            self.save_me()                        # Cycle Start
            self.lords_presence()
            self.conduit()
            self.heros_power()
            hits_before = self.real_hits
            if self.sanctuaries:
                self.sanctuary_ticks()        # Clementis's Sanctuary
            self.pool_ticks()                 # Blessed, Healing Pool
            if self.grounds:
                self.ground_ticks()               # Burning Ground
                winner = self.winner()
                if winner:
                    break
            if self.storms:
                self.storm_ticks()
                winner = self.winner()
                if winner:
                    break
            if self.quakes:
                self.quake_ticks()
                winner = self.winner()
                if winner:
                    break
            if self.typhoons:
                self.typhoon_ticks()
                winner = self.winner()
                if winner:
                    break
            if self.oceans:
                self.drown(ALLY)
                winner = self.winner()
                if winner:
                    break
            for wall in list(self.walls.values()):
                self.wall_stagger(wall)
            if self.sanctified:               # what the Cycle Start brought
                self.sanctify()
            for side in order:
                if side == ALLY:
                    queue = [u for u in self.units if u.side == ALLY and u.alive]
                else:
                    queue = sorted((u for u in enemies if u.alive), key=lambda u: u.tile[1])
                for unit in queue:
                    if unit.alive:
                        self.take_turn(unit)
                    winner = self.winner()
                    if winner:
                        break
                if winner:
                    break
            if winner:
                break
            if self.launch():                     # Primordial Launcher, first at Cycle End
                winner = self.winner()
                if winner:
                    break
            if self.grounds:
                self.spread_fire()                # Husna's Primordial Flame
                winner = self.winner()
                if winner:
                    break
            # Cycle End: every Armor Break / Shatter stack comes off (so they
            # help whoever attacks after them in the same Cycle).
            self.cycle_end_debuffs()
            if self.purifies:
                self.purify_repeats()
            if self.flee():
                winner = self.winner()
                if winner:
                    break
            quiet = quiet + 1 if self.real_hits == hits_before else 0
            if quiet >= STALL_CYCLES or self.cycles > STALL_AFTER_CYCLE:
                self.stall_damage()
                winner = self.winner()
        for u in self.units:
            if u.is_golem and u.alive:        # goes on in the run's next battle
                u.character.hp, u.character.mp = u.hp, u.mp
        allies = [u for u in allies if not u.is_golem]
        for u in allies:
            if not u.character.in_dungeon:
                u.character.golem = None
                u.character.close_sheet()     # a battle outside a run
        return BattleResult(winner or "stalemate", self.cycles, self.summary,
                            dict((u.uid, (u.hp, u.mp)) for u in allies),
                            enemies_wiped=not self.side(ENEMY),
                            fled=[u.enemy for u in self.units if u.fled])
