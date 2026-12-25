"""Skills (and the basic attacks that are defined like them).

Attacks come in 3 kinds: Basic Attack, Skills and Special Attacks (Follow
Up, Barrage - see weapon_mechanics). Skills are:
- Spells: need a staff (or a tome that mimics a staff) of the spell's
  element: Wind spells need a Wind staff. Healing spells need any staff.
- Weapon Arts: belong to a weapon type and need that weapon.
Bolt is defined here too, but it's a BASIC ATTACK (the staff's), not a
skill: free, and it works like a spell.

Every character has a level in EVERY arts type - axe arts, sword arts,
fire magic, wind magic... - starting at 1, each with its own exp bar
(designed with progression). Fire and wind magic are separate. The
level decides which skills of that type are known; the weapon or element
decides whether they can be used right now.

Skill damage = X% of ATK or MATK - defense, where the weapon's ATK is
added to the character's ATK/MATK (see damage.py). A skill's range is the
weapon's range unless it says otherwise. An AOE skill has an area: tiles
relative to where the caster stands, pointed toward the target - the
same way knockback picks its direction (see area_tiles).

Each skill costs MP. A unit either basic attacks or uses a skill on its
turn, and again on each Extra Attack (a bonus action).

"100% ATK" = basic attack damage (weapon ATK + Physical Damage). A skill
dealing it is still NOT a basic attack: it doesn't fill the Extra Attack
Meter (only Basic Attacks do, Bolt included) and doesn't cleave.
A dagger's Follow Up triggers on any melee-range attack, skill or basic
attack.
"""

from .battlefield import COLUMNS, ROWS
from .damage import hit_ticks, total_attack

# Spells need one of these (Character.weapon_type(): a tome gives the type
# it mimics).
SPELL_WEAPONS = ("staff",)

SPELL = "spell"
WEAPON_ART = "weapon_art"
BASIC_ATTACK = "basic_attack"    # Bolt: defined like a skill, but it isn't one
ENEMY_SKILL = "enemy_skill"      # unique to an enemy; no weapon, MP or element rules
REST_OF_BATTLE = 10 ** 6           # buff_cycles that never run out
SKILL_CATEGORIES = (SPELL, WEAPON_ART, BASIC_ATTACK, ENEMY_SKILL)


ALL_ELEMENTS = "all"     # Rainbow Staff's element: counts as every base element

# Skill Levels (2026-12-21): every skill has its own level, 1 to 20, raised
# by using it. SKILL_LEVEL_USES[i] = total uses to reach level i + 2.
MAX_SKILL_LEVEL = 20
# 10 uses for level 2, each level 15% more than the last: 10, 22, 35, ...
# 884 uses for level 20 (designer, 2026-12-25).
SKILL_LEVEL_USES = tuple(sum(int(round(10 * 1.15 ** i)) for i in range(n))
                         for n in range(1, MAX_SKILL_LEVEL))
# Divine and Primordial skills (once per floor): a fifth of it - 2, 4, 7, ...
# 177 uses for level 20 (designer, 2026-12-25).
DIVINE_LEVEL_USES = tuple(int(round(uses / 5.0)) for uses in SKILL_LEVEL_USES)

class Skill(object):
    def __init__(self, name, category, mp_cost, description, weapon_type=None,
                 element=None, level=1, damage_type=None, damage_percent=0,
                 heavy_hitter_multiplier=1.0, fills_extra_attack_meter=False,
                 knockback=0, stagger=0, area=None, centered_area=None,
                 all_enemies=False, innate=False, heal=0, heal_percent=0,
                 heal_max_hp=0, heal_bonus=0, heal_buff=0, stagger_cure=0,
                 stagger_cure_all=False, heal_more=0, heal_center=0, heal_cures=0,
                 heal_efficiency_times=1, pool_cycles=0, pool_extra=False,
                 cleanse_restore=0, cleanse_repeats=0,
                 heal_blesses=False, revives=False, heal_sanctifies=False, revive_damage=0,
                 title=None, sanctuary_cycles=0, sanctuary_saves=0, sanctuary_life=0,
                 sanctuary_heal=0, sanctuary_cleanse=False, sanctuary_mp=False,
                 stun=0, kill_cooldown=0, others_break=0, disorient_all=False,
                 buff_grows=False,
                 aggro=False, defensive=False, dual_wield=False,
                 strike_percent=0, main_enhancement_percent=0, sub_enhancement_percent=0,
                 strikes=None, extra_target_per_cleave=0, max_extra_targets=0,
                 defense_ignore_percent=0, strike_pairs=1, strike_break_before=0,
                 pair_undodgeable=False, enhancement_ignore_divisor=0,
                 weapon_effects=None, class_skill=False, parry=0, parry_counter=0,
                 parry_ranged=0, parry_break=0, parry_sanctifies=False,
                 aggro_reach=0, aggro_ring=False,
                 aggro_buff=None, aggro_disorient=False,
                 aggro_sluggish=False, provoke_counter=0, provoke_ranged=False, backstab_percent=0,
                 backstab_crits=False, before_slow=False, stealth=0, stealth_eva=0,
                 stealth_max_eva=0, stealth_bonus_eva=0, stealth_movement=0,
                 stealth_attacks=0, stealth_sanctifies=False,
                 cleanse=False, pass_over_enemies=False,
                 soar_movement=0, soar_extra_attack=0,
                 per_level=None, at_levels=None, level_uses=None, every_levels=None,
                 consecutive=None, armor_break=0, crit_rate_bonus=0, front_bonus_percent=0,
                 undodgeable=False, crit_rate_multiplier=1, crit_unarmored=False,
                 crit_stun=0, fire_damage=False, divine=False, melee_only=False,
                 combo_hits=None, final_percent=0, final_undodgeable=False,
                 final_unarmored=False, final_defense_ignore=0, divine_form=False,
                 ring=0, cleave_ring_step=0, cleave_ring_max=0,
                 pool_bonus_percent=0, pool_bonus_targets=0,
                 hit_count=0, damage_min=0, damage_max=0, hit_break_min=0,
                 hit_break_max=0, hit_break_before=False,
                 repeat_divisor=0, repeat_max=0, single_double=False,
                 wave_from=0, straight_line=False, disorient=False, slow=False, hit_shatter=0,
                 after_break=0, skill_extra_attack=0, attack_range=None, ranged=False,
                 bleed_percent=0, buff_cycles=0, buff_stats=None, buff_until_turn=False,
                 extra_attack_hits=0, crit_per_extra_attack=0, dex_damage_percent=0,
                 bleeding_crit_damage=0, stance_max=0,
                 dance=None, favour_min=0, favour_max=0, favour_rate=1, always_crit=False,
                 holy_cycles=0, holy_bonus_percent=0, holy_slowness=False,
                 holy_ignore_pdef=0, holy_cleave=0, holy_extra_attack=0,
                 holy_true_percent=0, requires_holy=False, landed_stun=0,
                 landed_unarmored=False, landed_barrierless=False,
                 landed_disorient=False, true_conversion=False,
                 bow_break=0, bow_bleed=0, bow_defense_ignore=0, barrage_power=False,
                 after_shatter=0, burn_percent=0, magic_defense_ignore_percent=0,
                 bonus_action=False, rain_per_stacks=0, rain_extra=0, skill_barrage=0,
                 min_barrage=0, requires_buff=None, blessing=None, blessing_attacks=0,
                 burn_rate=0, scorch=0, scorched_damage=0, ground_cycles=0,
                 ground_extra=False, landed_stagger=0, bonus_percent=0,
                 primordial=False, flood_percent=0, ground_returns=False,
                 windswept=0, mp_cost_flat=0, windswept_damage=0,
                 barrier_cycles=0, barrier_percent=0, barrier_reduction=0,
                 barrier_breaks=(0, 0), barrier_movement=0,
                 typhoon_hits=0, windswept_stagger=0, landed_slow=False,
                 landed_sluggish=False, random_push=False, before_shatter=0,
                 storm_percent=0, storm_stagger=0, storm_buff=None,
                 waterlogged=False, waterlogged_before=False, waterlogged_damage=0,
                 scatter=False, center_percent=0, center_stun=0,
                 later_undodgeable=False, waterlogged_percent=0,
                 ocean_cycles=0, ocean_movement=0, drowning_percent=0,
                 ocean_disorient=False, ocean_knockback=0,
                 ocean_waterlogged_percent=0, ocean_spell_damage=0,
                 charge_cycles=0, charge_taken=0, concussion=False,
                 no_movement_damage=0, stunned_damage=0,
                 movement_hits=False, hit_step=0, stagger_every_hits=0, damage_boost=0,
                 wall_cycles=0, wall_pdef=0, wall_mdef=0, wall_stagger=0, wall_pass=False,
                 aftershocks=0, aftershock_percent=0,
                 golem_percent=0, golem_stagger=0):
        if category not in SKILL_CATEGORIES:
            raise ValueError("Unknown skill category: {}".format(category))
        if (category in (WEAPON_ART, BASIC_ATTACK) and weapon_type is None
                and not (dual_wield or class_skill)):
            raise ValueError("A Weapon Art or basic attack belongs to a weapon type.")
        if category == SPELL and weapon_type is not None:
            raise ValueError("Spells don't belong to a weapon type.")
        if category in (WEAPON_ART, BASIC_ATTACK) and element is not None:
            raise ValueError("Weapon Arts and basic attacks have no element.")
        if damage_type not in (None, "physical", "magical"):
            raise ValueError("Unknown damage type: {}".format(damage_type))
        if area and centered_area:
            raise ValueError("An area is either from the caster or centered on a tile.")
        if level < 1:
            raise ValueError("Skill levels start at 1.")
        if mp_cost < 0:
            raise ValueError("MP cost can't be negative.")
        self.name = name
        self.category = category
        self.mp_cost = mp_cost
        self.description = description
        self.weapon_type = weapon_type        # Weapon Arts only
        self.element = element                # Spells: None = any staff (Bolt)
        self.level = level                    # weapon experience needed
        self.damage_type = damage_type        # None = deals no damage
        # Soar: enemies and walls don't block the target's movement (an
        # exception to the movement rule).
        self.pass_over_enemies = pass_over_enemies
        self.soar_movement = soar_movement           # while Soaring
        self.soar_extra_attack = soar_extra_attack
        self.damage_percent = damage_percent  # % of PATK / MATK added to weapon ATK
        self.heavy_hitter_multiplier = heavy_hitter_multiplier
        self.fills_extra_attack_meter = fills_extra_attack_meter     # only Bolt so far
        self.knockback = knockback            # tiles pushed (combat.knockback)
        self.stagger = stagger                # movement taken next turn (earth)
        # AOE: (tiles ahead, tiles to the side) offsets from the caster,
        # "ahead" being toward the target.
        # None = a single target in the weapon's range.
        self.area = tuple(area) if area else None
        # AOE centered on a tile the caster picks inside its weapon's range
        # (not tied to the caster): (row, column) offsets from that tile.
        self.centered_area = tuple(centered_area) if centered_area else None
        self.all_enemies = all_enemies        # hits every enemy, no ally
        self.innate = innate                  # only from its staff/tome, not learned
        self.heal = heal                      # flat HP healed (healing spells)
        self.heal_percent = heal_percent      # + this % of MATK (staff ATK included)
        self.heal_max_hp = heal_max_hp        # + this % of the target's max HP
        self.heal_bonus = heal_bonus          # + this % of all that as Bonus Healing
        self.heal_buff = heal_buff            # then the caster: +% Healing until the
        # end of the next Cycle (a recast refreshes it)
        self.stagger_cure = stagger_cure      # Staggers taken off the target
        self.stagger_cure_all = stagger_cure_all
        # Mass Heal: heals every ally in centered_area
        self.heal_more = heal_more            # +% Healing for this spell
        self.heal_center = heal_center        # +% more for the ally on the middle tile
        self.heal_cures = heal_cures          # random debuffs taken off each ally
        self.heal_efficiency_times = heal_efficiency_times   # x the caster's Healing Efficiency
        # Healing Pool: a tile that heals allies who stand on it or walk over
        # it, once per Cycle each, this many Cycles / 1 random tile more
        # beside it / whoever it heals gets Blessed.
        self.pool_cycles = pool_cycles
        self.pool_extra = pool_extra
        self.heal_blesses = heal_blesses
        # Revival: brings a dead ally back with this healing as its HP / it
        # gets Sanctified / and +% Damage for 3 Cycles.
        self.revives = revives
        self.heal_sanctifies = heal_sanctifies
        self.revive_damage = revive_damage
        self.title = title                    # the Title it needs (NOT CHECKED YET: no Titles)
        # Clementis's Sanctuary, whole battlefield, this many Cycles: at Cycle
        # Start every ally heals sanctuary_heal% of Max HP (and is cleansed);
        # an ally that would die gets sanctuary_life% of Max HP instead (and
        # all its MP), sanctuary_saves times each.
        self.sanctuary_cycles = sanctuary_cycles
        self.sanctuary_saves = sanctuary_saves
        self.sanctuary_life = sanctuary_life
        self.sanctuary_heal = sanctuary_heal
        self.sanctuary_cleanse = sanctuary_cleanse
        self.sanctuary_mp = sanctuary_mp
        self.stun = stun                      # turns the target's turn is skipped
        # Enemies (Ida): if the skill kills, it comes back this many turns sooner.
        self.kill_cooldown = kill_cooldown
        # Mys: once it lands, this much Armor Break and Shatter on every
        # opponent it did not target, until the next Cycle End.
        self.others_break = others_break
        # Ten: no damage; every opponent is Disoriented until the next Cycle End.
        self.disorient_all = disorient_all
        # Demonic Advent: buff_stats are Area Level 1 numbers, like the enemy's own.
        self.buff_grows = buff_grows
        self.aggro = aggro                    # makes enemies focus on the user
        self.defensive = defensive            # a defensive skill (none exist yet)
        # Dual Wield skills: only while dual wielding. weapon_type None = any
        # Dual-Wield weapon type (Double Strike).
        self.dual_wield = dual_wield
        # Each strike is its own attack (own evasion, crit, on-hit effects):
        # % of PATK per strike. Strike 1 is the main weapon, strike 2 the
        # off-hand (whose on-hit effects it triggers).
        self.strikes = tuple(strikes) if strikes else None
        if self.strikes:
            self.damage_percent = sum(self.strikes) * strike_pairs
        # Added to every strike (Skill Gains); to the first / second one for
        # each Enhancement Level of the main weapon / subweapon (for_weapons).
        self.strike_percent = strike_percent
        self.main_enhancement_percent = main_enhancement_percent
        self.sub_enhancement_percent = sub_enhancement_percent
        self.extra_target_per_cleave = extra_target_per_cleave   # Cross Combo, sword
        self.max_extra_targets = max_extra_targets
        self.defense_ignore_percent = defense_ignore_percent
        # Cross Combo: the strikes come this many times; Armor Break before
        # every hit that lands; a pair's second hit can't be evaded if its
        # first wasn't; ignores (both Enhancement Levels) / divisor % PDEF.
        self.strike_pairs = strike_pairs
        self.strike_break_before = strike_break_before
        self.pair_undodgeable = pair_undodgeable
        self.enhancement_ignore_divisor = enhancement_ignore_divisor
        # {weapon type: {attr: value}}, set for the equipped weapon (for_weapon_type)
        self.weapon_effects = dict(weapon_effects or {})
        # Class skills: only from a class perk (Double Strike, Cross Combo,
        # Parry); weapon_type None = any weapon.
        self.class_skill = class_skill or dual_wield
        # Parry: % off the next melee attack (0 = no Parry Stance), the
        # counterattack's % of PATK and Armor Break before it, % off ranged
        # attacks, and Sanctified when the stance starts.
        self.parry = parry
        self.parry_counter = parry_counter
        self.parry_ranged = parry_ranged
        self.parry_break = parry_break
        self.parry_sanctifies = parry_sanctifies
        # Aggro skills: how far it reaches (tiles, diagonals included).
        # aggro_ring False = one enemy (Taunt); True = every enemy in the ring
        # around the user (Provoking Cry). aggro_buff: buff stats for the user
        # until its next Turn Start; aggro_disorient, aggro_sluggish: on the
        # enemies, at least until their taunted turn is over. provoke_counter:
        # Provoking Stance, % of PATK (provoke_ranged: ranged attacks too).
        self.aggro_reach = aggro_reach
        self.aggro_ring = aggro_ring
        self.aggro_buff = dict(aggro_buff or {})
        self.aggro_disorient = aggro_disorient
        self.aggro_sluggish = aggro_sluggish
        self.provoke_counter = provoke_counter
        self.provoke_ranged = provoke_ranged
        # Assassinate, on a Backstab: % of PATK as Bonus Damage, and it always
        # crits. before_slow: Slowness on the target before it can evade.
        self.backstab_crits = backstab_crits
        self.before_slow = before_slow
        self.backstab_percent = backstab_percent
        # Stealth: Cycles (this one included; its bonus action: only this one),
        # what it gives meanwhile, and the attacks before it's lost.
        self.stealth = stealth
        self.stealth_eva = stealth_eva
        self.stealth_max_eva = stealth_max_eva
        self.stealth_bonus_eva = stealth_bonus_eva
        self.stealth_movement = stealth_movement
        self.stealth_attacks = stealth_attacks
        self.stealth_sanctifies = stealth_sanctifies
        # Purify: removes all debuffs; % of Max HP and MP it gives back; at
        # how many later Cycle Ends it all happens again.
        self.cleanse = cleanse
        self.cleanse_restore = cleanse_restore
        self.cleanse_repeats = cleanse_repeats
        # Sunder: Armor Break applied to the target BEFORE the hit (so this
        # hit benefits, unlike gear Armor Break). Lasts until Cycle End.
        self.armor_break = armor_break
        # Puncture: Armor Break applied AFTER the hit, if it lands (adds to
        # armor_break's; both expire together at Cycle End).
        self.after_break = after_break
        # Skill Extra Attack (Puncture): this much goes into the Extra Attack
        # Meter on every use, an Extra Attack's too (an exception to "only
        # Basic Attacks fill it"). Adds to the Skill Extra Attack stat.
        self.skill_extra_attack = skill_extra_attack
        # Spear Throw: the skill's own range (sides, depth) instead of the
        # weapon's (plus the tiles beside, like any range); ranged = a ranged
        # attack (Parry Stance: -50%, no counter; no dagger Follow Up).
        self.attack_range = tuple(attack_range) if attack_range else None
        self.ranged = ranged
        # Bleed: this % of the damage dealt pools on the target (like Burn,
        # its own pool); at its next Turn Start it takes it, PDEF reduces it.
        self.bleed_percent = bleed_percent
        # Bow skills (Aimed Shot): what they do depends on the bow - for_bow()
        # turns these into the P side (PATK bow), the M side or both.
        # Bonus action (Focus): may be cast without using the turn, for 2x MP.
        self.bonus_action = bonus_action
        # Arrow Rain: the whole area is hit X times, X = current Barrage
        # stacks // rain_per_stacks + rain_extra (0 = can't be used);
        # with_rain() sets rain_hits. skill_barrage (Skill Barrage): stacks
        # this skill adds after it's used - the only skills that add any.
        self.rain_per_stacks = rain_per_stacks
        self.rain_extra = rain_extra
        self.rain_hits = 0
        # Minimum Barrage: passive while the skill is owned at this level.
        self.min_barrage = min_barrage
        # requires_buff: only while this buff skill is up. Optika's Divine
        # Barrage: `blessing` lasts for the next blessing_attacks bow Basic
        # Attacks on this floor (keys: Battle / Unit.blessing).
        self.requires_buff = requires_buff
        self.blessing = blessing
        self.blessing_attacks = blessing_attacks
        # Fire: this % of its damage Burns (the highest of this, the 20% and
        # Fire affinity's 25% counts); Scorch for this many of the target's turns, after the hit; +% damage against
        # a Scorched target.
        self.burn_rate = burn_rate
        self.scorch = scorch
        self.scorched_damage = scorched_damage
        # Burning Ground: the target's tile burns for this many Cycles
        # (Black Flame: ALL_BATTLE)
        # (Battle.ground_ticks); ground_extra: and 1 tile next to it.
        self.ground_cycles = ground_cycles
        self.ground_extra = ground_extra
        # Meteor: Stagger on every enemy hit; Bonus Damage of
        # this % of the skill's attack stat (its own tick, no crit).
        self.landed_stagger = landed_stagger
        self.bonus_percent = bonus_percent
        # Husna's Primordial Flame: its burning tile never runs out, deals
        # half the skill's damage and spreads (Battle.spread_fire); the whole
        # battlefield on fire: flood_percent once. ground_returns: later
        # battles on the floor start with one.
        self.primordial = primordial
        self.flood_percent = flood_percent
        self.ground_returns = ground_returns
        # Gust: Windswept on every enemy hit, for this many Cycle Ends; flat
        # MP off this skill's cost (with the gear's flat reduction).
        self.windswept = windswept
        self.mp_cost_flat = mp_cost_flat
        # Wind Blades: +% damage on every hit if the target was Windswept
        # when the skill started (on_windswept, set for that cast: its first
        # hit already takes the Windswept off).
        self.windswept_damage = windswept_damage
        # Wind Barrier, on an ally: every melee attack that lands on them
        # deals barrier_percent of the caster's MATK back; barrier_reduction:
        # % less damage from attacks; barrier_breaks: (Armor Break, Shatter)
        # on the attacker; barrier_movement: + Movement.
        self.barrier_cycles = barrier_cycles
        # Typhoon: hits in all, the cast then 1 per Cycle Start, the nth at n x
        # its %; windswept_stagger: Stagger if the enemy was Windswept before
        # the hit; landed_slow: Slowness on every enemy hit.
        self.typhoon_hits = typhoon_hits
        # Acva's Primordial Stormwinds: a storm for the rest of the floor.
        # storm_percent of MATK on the highest-HP enemy at the cast and at
        # every Cycle Start; storm_stagger on every enemy at Cycle Start;
        # storm_buff: stats every ally gets while it's up.
        self.storm_percent = storm_percent
        # Push: Waterlogged on the enemy hit, after the push (or before the
        # hit); % more damage on Waterlogged enemies.
        self.waterlogged = waterlogged
        self.waterlogged_before = waterlogged_before
        self.waterlogged_damage = waterlogged_damage
        # Water Ball: scatter pushes everyone out of the area, away from its
        # center tile. On the enemy there: center_percent % more, center_stun.
        self.scatter = scatter
        self.center_percent = center_percent
        self.center_stun = center_stun
        # Water Jet: if the first hit lands, the others can't be evaded;
        # waterlogged_percent: what Waterlogged deals per tile when this
        # skill pushes (0 = WATERLOGGED_PERCENT).
        self.later_undodgeable = later_undodgeable
        self.waterlogged_percent = waterlogged_percent
        # Summon Ocean: over the battlefield for ocean_cycles Cycles (the cast's
        # included). Allies +ocean_movement; every enemy Waterlogged, Sluggish
        # and Drowning (drowning_percent of its max HP), Disoriented too with
        # ocean_disorient. Allies' water spells: +ocean_knockback tiles and
        # +ocean_spell_damage % damage; Waterlogged deals at least
        # ocean_waterlogged_percent of MATK per tile.
        self.ocean_cycles = ocean_cycles
        self.ocean_movement = ocean_movement
        self.drowning_percent = drowning_percent
        self.ocean_disorient = ocean_disorient
        self.ocean_knockback = ocean_knockback
        self.ocean_waterlogged_percent = ocean_waterlogged_percent
        self.ocean_spell_damage = ocean_spell_damage
        # Rana's Aquatic Primordial Launcher: charges for charge_cycles Cycles
        # (the cast's included), taking charge_taken % more damage, then
        # knocks an enemy out of the battle at Cycle End.
        self.charge_cycles = charge_cycles
        self.charge_taken = charge_taken
        self.no_movement_damage = no_movement_damage  # % more on enemies with 0 Movement
        self.stunned_damage = stunned_damage          # % more on Stunned enemies
        # Rock Barrage: movement_hits: 1 hit more per Movement the target has
        # lost; hit_step: every hit +X% on the last; stagger_every_hits:
        # Stagger 1 per this many hits; damage_boost: +X% damage.
        self.movement_hits = movement_hits
        self.hit_step = hit_step
        self.stagger_every_hits = stagger_every_hits
        self.damage_boost = damage_boost
        # Earth Wall: 3 tiles nobody can enter or shoot through for wall_cycles
        # Cycles. Allies near it: +wall_pdef% / +wall_mdef% (Global). Enemies
        # near it: Concussion, then Stagger wall_stagger, at the cast and every
        # Cycle Start. wall_pass: allies' ranged attacks go through.
        # Keo's Primordial Golem Summoning: the golem gets golem_percent of the
        # caster's stats and attributes; its earth spells that Stagger do
        # golem_stagger more (extra_stagger, on the golem's own spells).
        self.golem_percent = golem_percent
        self.golem_stagger = golem_stagger
        self.extra_stagger = 0
        self.wall_cycles = wall_cycles
        # Earthquake: 1 aftershock per Cycle Start after the cast, with
        # aftershock_percent of its damage and Stagger, and its Concussion.
        self.aftershocks = aftershocks
        self.aftershock_percent = aftershock_percent
        self.wall_pdef = wall_pdef
        self.wall_mdef = wall_mdef
        self.wall_stagger = wall_stagger
        self.wall_pass = wall_pass
        self.concussion = concussion          # on enemies hit, after its Stagger
        self.storm_stagger = storm_stagger
        self.storm_buff = storm_buff or {}
        self.windswept_stagger = windswept_stagger
        self.landed_slow = landed_slow
        # Tidal Wave: Sluggish on every enemy hit / Waterlogged on them, then
        # each is pushed `knockback` tiles or 1 more in a random direction.
        self.landed_sluggish = landed_sluggish
        self.random_push = random_push
        self.barrier_percent = barrier_percent
        self.barrier_reduction = barrier_reduction
        self.barrier_breaks = barrier_breaks
        self.barrier_movement = barrier_movement
        self.on_windswept = False
        self.skill_barrage = skill_barrage
        self.bow_break = bow_break                    # Armor Break / Shatter after the hit
        self.bow_bleed = bow_bleed                    # Bleed / Burn %
        self.bow_defense_ignore = bow_defense_ignore  # % of PDEF / MDEF ignored
        self.barrage_power = barrage_power   # Aimed Shot: with_barrage_power()
        self.after_shatter = after_shatter            # Shatter after the hit
        self.before_shatter = before_shatter          # and before it, if it lands
        self.burn_percent = burn_percent              # its magical damage Burns
        self.magic_defense_ignore_percent = magic_defense_ignore_percent
        # Rapid Thrust: one hit per Extra Attack the user has (at least 1, up
        # to extra_attack_hits); +crit_per_extra_attack% CRIT for each Extra
        # Attack (all of it, not capped); dex_damage_percent% of the user's
        # DEX added to every hit; bleeding_crit_damage more CRIT DMG on a
        # Bleeding target. for_user() fills in the user's numbers.
        self.extra_attack_hits = extra_attack_hits
        self.crit_per_extra_attack = crit_per_extra_attack
        self.dex_damage_percent = dex_damage_percent
        self.bleeding_crit_damage = bleeding_crit_damage
        self.flat_damage = 0
        # Pierce the Heavens: damage_percent is per Heaven-Pierce-Stance
        # (HPS) on the user, who holds up to stance_max. Using it takes all.
        self.stance_max = stance_max
        # Irene's Divine Spear Dance: `dance` is a list of (hits, % PATK,
        # % PDEF ignored, can't be evaded, True Damage). Needs favour_min of
        # Irene's Favour, free at favour_max; a meter fill gives favour_rate.
        # always_crit: every hit crits.
        self.dance = dance
        self.favour_min = favour_min
        self.favour_max = favour_max
        self.favour_rate = favour_rate
        self.always_crit = always_crit
        # Quickening: a buff action (like Parry) - the user gets buff_stats
        # for buff_cycles full Cycles after this one. Recasting refreshes it
        # (no stacking); it ends with the battle. at_levels gives the whole
        # new dict (it replaces the old one).
        self.buff_cycles = buff_cycles
        self.buff_stats = dict(buff_stats or {})
        # Shield Up: 1 Cycle, until the user's next Turn Start (buff_cycles 1).
        self.buff_until_turn = buff_until_turn
        self.crit_rate_bonus = crit_rate_bonus    # +% CRIT for this skill's hits
        # Slam: +% damage scaling on the enemy on the tile directly in front
        # (melee range: next to the user, in the aim's direction).
        self.front_bonus_percent = front_bonus_percent
        # Meteor Strike: can't be evaded; its CRIT (every source) x this;
        # a crit applies Unarmored (PDEF 0 until Cycle End, after the hit)
        # and stuns for crit_stun turns; fire_damage: the hit is fire damage
        # (it goes into the target's Burn pool).
        self.undodgeable = undodgeable
        self.crit_rate_multiplier = crit_rate_multiplier
        self.crit_unarmored = crit_unarmored
        self.crit_stun = crit_stun
        self.fire_damage = fire_damage
        # Divine (ultimate) skills: usable once per floor.
        self.divine = divine
        self.melee_only = melee_only          # the target must be next to the user
        # Varusa's Divine Arts: combo_hits = % of PATK of each hit on the
        # melee target (each its own attack); then the Final Hit: final_percent
        # on every enemy in `area` (the cone), at once - also the moment the
        # melee target dies. Its own options: can't be evaded, Unarmored
        # after it, % PDEF ignored. divine_form: Varusa's Divine Form after.
        self.combo_hits = tuple(combo_hits) if combo_hits else None
        self.final_percent = final_percent
        self.final_undodgeable = final_undodgeable
        self.final_unarmored = final_unarmored
        self.final_defense_ignore = final_defense_ignore
        self.divine_form = divine_form
        # Spin Slash: hits every enemy within `ring` tiles around the user
        # (all 8 directions, a square), +1 ring per cleave_ring_step Cleave
        # (at most cleave_ring_max). Then pool_bonus_percent% of all the
        # damage it dealt, as Bonus Damage (defense applies, no crit), to
        # pool_bonus_targets random enemies it hit (each once; lost on one
        # that evaded the spin).
        self.ring = ring
        self.cleave_ring_step = cleave_ring_step
        self.cleave_ring_max = cleave_ring_max
        self.pool_bonus_percent = pool_bonus_percent
        self.pool_bonus_targets = pool_bonus_targets
        # Sword Combo: hit_count hits on the target, each its own attack
        # rolling damage_min-damage_max % of PATK (even odds); each that
        # lands applies Armor Break hit_break_min-max (rolled), after the hit
        # - or before it with hit_break_before. A dead target loses the rest.
        self.hit_count = hit_count
        self.damage_min = damage_min
        self.damage_max = damage_max
        self.hit_break_min = hit_break_min
        self.hit_break_max = hit_break_max
        self.hit_break_before = hit_break_before
        # Cyclone: a ring skill that spins again (Extra Attack + Cleave) /
        # repeat_divisor times, rounded down, at most repeat_max repeats (on
        # top of the first spin). single_double: when only 1 enemy is in the
        # area at the start, every hit on it is 2 hits.
        self.repeat_divisor = repeat_divisor
        self.repeat_max = repeat_max
        self.single_double = single_double
        # Slash Aura: a wave from wave_from tiles ahead to the field's edge,
        # aimed (no diagonal), widened by half the user's Cleave (like Cleave:
        # 2 = 1 each side; an odd one goes to the side Cleave would pick).
        # On each enemy it lands on: Stagger (stagger), Disoriented, Slowness,
        # Armor Break (hit_break_*) and Shatter (hit_shatter) - after the hit.
        self.wave_from = wave_from
        # Demon Magic #33!: its `area` is aimed up, down, left or right at
        # whoever stands in it, whatever the user's own range is.
        self.straight_line = straight_line
        self.disorient = disorient
        self.slow = slow
        self.hit_shatter = hit_shatter
        # Summon Holy Sword: a buff action (like Parry) - Holy Sword State
        # for holy_cycles full Cycles after this one. While it's up: every
        # hit +holy_bonus_percent% PATK as Bonus Damage; Slowness on the
        # target before the evasion roll; skills ignore holy_ignore_pdef% PDEF;
        # +Cleave, +Extra Attack; every hit holy_true_percent% PATK as True
        # Damage. Recasting refreshes it; it ends with the battle.
        self.holy_cycles = holy_cycles
        self.holy_bonus_percent = holy_bonus_percent
        self.holy_slowness = holy_slowness
        self.holy_ignore_pdef = holy_ignore_pdef
        self.holy_cleave = holy_cleave
        self.holy_extra_attack = holy_extra_attack
        self.holy_true_percent = holy_true_percent
        # Fukuta's Holy Light Burst: only while in Holy Sword State. On every
        # enemy the hit lands on (and that survives): Stun, Unarmored,
        # Barrierless, Disoriented. true_conversion: the whole hit is True
        # Damage - worked out as usual, then no defense and nothing reduces it
        # (Block, Parry, Disoriented...); only evasion stops it.
        self.requires_holy = requires_holy
        self.landed_stun = landed_stun
        self.landed_unarmored = landed_unarmored
        self.landed_barrierless = landed_barrierless
        self.landed_disorient = landed_disorient
        self.true_conversion = true_conversion
        if hit_count:
            self.damage_percent = (damage_min + damage_max) // 2
        # Skill Level bonuses (defined per skill): per_level = {attribute:
        # amount} added for every level above 1; at_levels = {level:
        # {attribute: amount}} added once that level is reached (the bigger
        # threshold bonuses). Numbers add up; anything else (a tuple, a flag)
        # is replaced. every_levels = {n: {attribute: amount}} added once per
        # n levels reached ("+1 Stagger every 5 levels": at 5, 10, 15, 20).
        # level_uses: this skill's own use thresholds, if any (else
        # SKILL_LEVEL_USES, or DIVINE_LEVEL_USES for a divine one).
        self.per_level = dict(per_level or {})
        self.every_levels = dict((n, dict(b)) for n, b in (every_levels or {}).items())
        if any(n < 1 for n in self.every_levels):
            raise ValueError("every_levels needs a step of 1 or more.")
        self.at_levels = dict((lv, dict(b)) for lv, b in (at_levels or {}).items())
        for lv in self.at_levels:
            if not 2 <= lv <= MAX_SKILL_LEVEL:
                raise ValueError("A Skill Level bonus needs a level from 2 to {}.".format(MAX_SKILL_LEVEL))
        for bonus in ([self.per_level] + list(self.at_levels.values())
                      + list(self.every_levels.values())):
            for attr in bonus:
                if not hasattr(self, attr):
                    raise ValueError("{} has no {} to raise.".format(name, attr))
        self.level_uses = tuple(level_uses) if level_uses else None
        # Consecutive uses (Spinning Strike's spins): ((Skill Level needed,
        # uses in a row needed, +% damage scaling), ...). Each one reached
        # adds its % to this use. The chain: the same skill used again and
        # again by one unit; another skill or a Basic Attack breaks it
        # (moving doesn't); a new battle starts it over.
        self.consecutive = tuple(tuple(c) for c in (consecutive or ()))
        self.skill_level = 1

    def at_level(self, skill_level):
        """This skill at a Skill Level: a copy with the per-level and
        threshold bonuses added. Level 1 (or a skill with no bonuses) is
        the skill itself."""
        skill_level = max(1, min(MAX_SKILL_LEVEL, skill_level))
        if skill_level == 1 or not (self.per_level or self.at_levels or self.every_levels):
            return self
        import copy
        leveled = copy.copy(self)
        leveled.skill_level = skill_level
        bonuses = [dict((a, v * (skill_level - 1)) for a, v in self.per_level.items())]
        for n, b in sorted(self.every_levels.items()):
            bonuses.append(dict((a, v * (skill_level // n)) for a, v in b.items()))
        bonuses += [b for lv, b in sorted(self.at_levels.items()) if lv <= skill_level]
        for bonus in bonuses:
            for attr, value in bonus.items():
                now = getattr(leveled, attr)
                if (isinstance(value, (int, float)) and not isinstance(value, bool)
                        and isinstance(now, (int, float)) and not isinstance(now, bool)):
                    setattr(leveled, attr, now + value)
                else:
                    setattr(leveled, attr, value)
        leveled.mp_cost = max(0, leveled.mp_cost)
        if leveled.hit_count:
            leveled.damage_percent = (leveled.damage_min + leveled.damage_max) // 2
        if leveled.strikes:
            leveled = leveled.with_strikes([leveled.strike_percent] * len(leveled.strikes))
        return leveled

    def with_strikes(self, more):
        """A copy with this much % added to each strike."""
        import copy
        mine = copy.copy(self)
        mine.strikes = tuple(p + m for p, m in zip(self.strikes, more))
        mine.damage_percent = sum(mine.strikes) * mine.strike_pairs
        return mine

    def for_weapons(self, main, sub):
        """With what a dual wielder's two weapons add (Double Strike, Cross
        Combo). main, sub: their Enhancement Levels."""
        more = [self.main_enhancement_percent * main, self.sub_enhancement_percent * sub]
        mine = self.with_strikes(more) if any(more) else self
        if self.enhancement_ignore_divisor:
            import copy
            mine = copy.copy(mine)
            mine.defense_ignore_percent = min(100, self.defense_ignore_percent
                                              + (main + sub) // self.enhancement_ignore_divisor)
        return mine

    def for_weapon_type(self, weapon_type):
        """With its effect for the equipped weapon (Cross Combo)."""
        effects = self.weapon_effects.get(weapon_type)
        if not effects:
            return self
        import copy
        mine = copy.copy(self)
        for attr, value in effects.items():
            setattr(mine, attr, value)
        return mine

    def for_user(self, extra_attack, dex):
        """Rapid Thrust with this user's hits, CRIT and DEX damage worked
        out (a copy)."""
        import copy
        extra_attack = max(0, int(extra_attack))
        mine = copy.copy(self)
        mine.hit_count = max(1, min(self.extra_attack_hits, extra_attack))
        mine.crit_rate_bonus = self.crit_rate_bonus + self.crit_per_extra_attack * extra_attack
        mine.flat_damage = max(0, dex) * self.dex_damage_percent // 100
        return mine

    def with_stance(self, stacks):
        """Pierce the Heavens at this many HPS (a copy): one hit of
        damage_percent for each."""
        import copy
        mine = copy.copy(self)
        mine.damage_percent = self.damage_percent * stacks
        return mine

    def dance_parts(self):
        """[(hits, one of them as its own skill copy)] of the dance."""
        import copy
        parts = []
        for hits, percent, ignore, undodgeable, true in self.dance:
            part = copy.copy(self)
            part.dance = None
            part.damage_percent = percent
            part.defense_ignore_percent = ignore
            part.undodgeable = undodgeable or self.undodgeable
            part.true_conversion = true
            parts.append((hits, part))
        return parts

    def for_free(self):
        """The Spear Dance at full Favour: 0 MP (a copy)."""
        import copy
        mine = copy.copy(self)
        mine.mp_cost = 0
        return mine

    def for_bow(self, tag):
        """A bow skill with this bow: tag "P", "M" or "P/M"
        (Weapon.attack_tag) picks Armor Break or Shatter, Bleed or Burn and
        the defense it ignores."""
        if not (self.bow_break or self.bow_bleed or self.bow_defense_ignore):
            return self
        import copy
        mine = copy.copy(self)
        if "P" in tag:
            mine.after_break += self.bow_break
            mine.bleed_percent += self.bow_bleed
            mine.defense_ignore_percent += self.bow_defense_ignore
        if "M" in tag:
            mine.after_shatter += self.bow_break
            mine.burn_percent += self.bow_bleed
            mine.magic_defense_ignore_percent += self.bow_defense_ignore
        return mine

    def at_percent(self, percent):
        """The same skill dealing this % of the attack stat."""
        import copy
        mine = copy.copy(self)
        mine.damage_percent = percent
        return mine

    def with_barrage_power(self, stacks, save, gain):
        """Aimed Shot: scaling x (1 + (stacks / 4) x (Save / 2) x (Gain / 4)).
        Only the total is rounded (down)."""
        import copy
        mine = copy.copy(self)
        mine.damage_percent = (self.damage_percent
                               * (32 + max(0, stacks) * max(0, save) * max(0, gain)) // 32)
        return mine

    def with_rain(self, stacks):
        """Arrow Rain with this many Barrage stacks."""
        import copy
        mine = copy.copy(self)
        mine.rain_hits = stacks // self.rain_per_stacks + self.rain_extra
        return mine

    def chain_bonus(self, in_a_row):
        """+% damage scaling for this use, the in_a_row-th in a row."""
        return sum(pct for level, uses, pct in self.consecutive
                   if self.skill_level >= level and in_a_row >= uses)

    def with_chain(self, in_a_row):
        """This skill as its in_a_row-th use in a row: a copy with the
        Consecutive bonus added (itself if none)."""
        extra = self.chain_bonus(in_a_row)
        if not extra or self.damage_percent is None:
            return self
        import copy
        chained = copy.copy(self)
        chained.damage_percent += extra
        return chained

    def uses_needed(self, skill_level):
        """Total uses needed to reach this Skill Level."""
        table = self.level_uses or (DIVINE_LEVEL_USES if self.divine else SKILL_LEVEL_USES)
        return table[skill_level - 2] if skill_level >= 2 else 0

    def level_for_uses(self, uses):
        """The Skill Level a number of uses gives (1-20)."""
        level = 1
        while level < MAX_SKILL_LEVEL and uses >= self.uses_needed(level + 1):
            level += 1
        return level

    @property
    def arts_type(self):
        """Which arts level this skill counts toward: "axe" for Axe Arts,
        "wind magic" for Wind spells, "holy magic" for healing. None for
        Bolt and innate spells (they come with the staff)."""
        if self.category == WEAPON_ART:
            return self.weapon_type
        if self.innate:
            return None
        if self.heal or self.cleanse or self.revives or self.sanctuary_cycles:
            return HOLY_MAGIC
        return magic_type(self.element) if self.element else None

    @property
    def is_self(self):
        """"Self": the effect is placed from where the caster stands
        (Gust's area in front of the caster). Self skills can't be aimed
        diagonally. Without Self, the area or target is chosen within the
        caster's range (or the range the skill names); Push too (2026-12-23),
        only its direction comes from where the caster stands."""
        return bool(self.area)

    def unusable_reason(self, weapon_type, mp, element=None):
        """None if the skill can be used, else why not.
        weapon_type: Character.weapon_type() (a tome gives its mimicked type).
        element: the staff's element (spells)."""
        if self.dual_wield and self.weapon_type is None:
            from .classes import DUAL_WIELD_TYPES
            if weapon_type not in DUAL_WIELD_TYPES:
                return "{} needs a sword, axe or spear.".format(self.name)
        elif self.class_skill and self.weapon_type is None:
            if weapon_type is None:
                return "{} needs a weapon.".format(self.name)
        elif self.category in (WEAPON_ART, BASIC_ATTACK) and weapon_type != self.weapon_type:
            return "{} needs a {}.".format(self.name, self.weapon_type)
        if self.category == SPELL and weapon_type not in SPELL_WEAPONS:
            return "Spells need a staff."
        if (self.category == SPELL and self.element and element != self.element
                and element != ALL_ELEMENTS):     # Rainbow Staff: every element
            return "{} needs a {} staff.".format(self.name, self.element)
        if mp < self.mp_cost:
            return "Not enough MP for {} ({} needed).".format(self.name, self.mp_cost)
        return None

    def can_use(self, weapon_type, mp, element=None):
        return self.unusable_reason(weapon_type, mp, element) is None


HOLY_MAGIC = "holy magic"         # healing (was "healing magic"): any staff, its own level


def can_target(skill, caster, target):
    """False if the target tile is diagonal to the caster and the skill is
    tied to the caster's position (no diagonal Gust). Range is
    checked separately (weapon range)."""
    if skill.is_self:
        return caster[0] == target[0] or caster[1] == target[1]
    return True


ALL_BATTLE = float("inf")     # Cycles: until the battle ends (Black Flame)
WATERLOGGED_PERCENT = 80      # of the pusher's MATK, per tile the push is short
# What Waterlogged deals (.at_percent), as a hit of its own.
WATERLOGGED_HIT = Skill("Waterlogged", SPELL, 0, "", element="water",
                        damage_type="magical", damage_percent=WATERLOGGED_PERCENT)


def magic_type(element):
    """The arts type of an element's spells: "wind" -> "wind magic"."""
    return "{} magic".format(element)


# Slam's area: 3 tiles straight ahead; at level 20 a 3x3 block in front.
SLAM_LINE = ((1, 0), (2, 0), (3, 0))
SLAM_BLOCK = tuple((ahead, side) for ahead in (1, 2, 3) for side in (-1, 0, 1))

# Varusa's Divine Arts' Final Hit: a cone 4 tiles ahead (1, 3, 5, 7 wide).
DIVINE_CONE = tuple((ahead, side) for ahead in (1, 2, 3, 4)
                    for side in range(-(ahead - 1), ahead))

WEAPON_RANGE_BOW = (2, 2)   # battlefield.WEAPON_RANGE['bow'] (Spear Throw)
WEAPON_RANGE_STAFF = (1, 2)   # battlefield.WEAPON_RANGE["staff"] (Demonic Hit)

def spear_dance(first=0, fourth=50, fifth=0):
    """Irene's Divine Spear Dance's hits; the % PDEF ignored by hits 1-15,
    16-20 and 21-25 grows with the Skill Level."""
    return ((5, 120, first, False, False), (5, 180, first, False, False),
            (5, 240, first, False, False), (5, 300, fourth, False, False),
            (5, 300, fifth, True, False), (5, 350, 100, True, False),
            (15, 200, 0, True, True))


SKILLS = {
    "Heavy Strike": Skill(
        "Heavy Strike", WEAPON_ART, mp_cost=10, weapon_type="axe",
        description="Deal 122% PATK with +40% Heavy Hitter Bonus.",
        level=1, damage_type="physical", damage_percent=122,
        heavy_hitter_multiplier=1.4,          # +40% on Heavy Hitter's own 100%
        # Skill Gains (2026-12-21): +5% Heavy Hitter Bonus and +4% PATK per
        # level, +1 Stagger every 5 levels; level 20 stuns for 1 Cycle
        # instead of any Stagger (no Stagger at 20).
        # +1 MP cost per level (level 20: 29 MP).
        per_level={"heavy_hitter_multiplier": 0.05, "damage_percent": 4, "mp_cost": 1},
        every_levels={5: {"stagger": 1}},
        at_levels={20: {"stagger": -4, "stun": 1}}),
    # --- Dual Wield skills: two strikes, each its own attack ----------
    "Double Strike": Skill(
        "Double Strike", WEAPON_ART, mp_cost=24, dual_wield=True,
        description="Dual Wield only. Deal 120% and 60% of PATK as 2 separate hits.",
        damage_type="physical", strikes=(120, 60),
        # Skill Gains (2026-12-24): +1 MP and +3% on both hits per level; 5:
        # Armor Break 15 after each hit; 10: Bleed; 15: the second hit +1% per
        # Enhancement Level of the subweapon; 20: the first +2% per the main
        # weapon's.
        per_level={"mp_cost": 1, "strike_percent": 3},
        at_levels={5: {"after_break": 15}, 10: {"bleed_percent": 20},
                   15: {"sub_enhancement_percent": 1}, 20: {"main_enhancement_percent": 2}}),
    "Cross Combo": Skill(
        "Cross Combo", WEAPON_ART, mp_cost=35, dual_wield=True,
        description="Dual Wield only. Deal 125% and 100% of PATK as 2 separate hits, 2 "
                    "times. Sword: targets an extra enemy for every 3 Cleave, up to 2. "
                    "Spear: Skill Extra Attack 5. Axe: Armor Break 10 before every hit.",
        damage_type="physical", strikes=(125, 100), strike_pairs=2,
        weapon_effects={"sword": {"extra_target_per_cleave": 3, "max_extra_targets": 2},
                        "spear": {"skill_extra_attack": 5},
                        "axe": {"strike_break_before": 10}},
        # Skill Gains (2026-12-24): +3 MP and +5% on both hits per level; 5:
        # Bleed; 10: in each pair, the second hit can't be evaded if the first
        # wasn't; 15: ignores (both weapons' Enhancement Levels) / 4 % PDEF,
        # rounded down; 20: 3 pairs.
        per_level={"mp_cost": 3, "strike_percent": 5},
        at_levels={5: {"bleed_percent": 20}, 10: {"pair_undodgeable": True},
                   15: {"enhancement_ignore_divisor": 4}, 20: {"strike_pairs": 1}}),
    "Puncture": Skill(
        "Puncture", WEAPON_ART, mp_cost=10, weapon_type="spear",
        description="Deal 110% PATK to a target in range. Ignores 10% PDEF.",
        level=1, damage_type="physical", damage_percent=110,
        defense_ignore_percent=10,
        # Skill Gains (2026-12-21): +1 MP and +2% PATK per level; Armor Break
        # 30 after the hit at 5; Armor Break 20 before the hit at 10 (both
        # stack, 50 total); ignores 20% PDEF instead at 15; Skill Extra
        # Attack 2 at 20.
        per_level={"mp_cost": 1, "damage_percent": 2},
        at_levels={5: {"after_break": 30},
                   10: {"armor_break": 20},
                   15: {"defense_ignore_percent": 10},
                   20: {"skill_extra_attack": 2}}),
    "Aimed Shot": Skill(
        "Aimed Shot", WEAPON_ART, mp_cost=14, weapon_type="bow",
        description="Deal 150% Bow Attack to the target, multiplied by 1 + (Barrage stacks "
                    "/ 4) x (Barrage Save / 2) x (Barrage Gain / 4).",
        level=1, damage_type="physical", damage_percent=150,   # the bow's type
        barrage_power=True,
        # Skill Gains (2026-12-22): +1 MP and +4% per level; 5: Armor Break
        # 30 (P bow) / Shatter 30 (M); 10: Disoriented, after the hit;
        # 15: Bleed / Burn; 20: ignores 20% of the DEF it hits.
        per_level={"mp_cost": 1, "damage_percent": 4},
        at_levels={5: {"bow_break": 30},
                   10: {"landed_disorient": True},
                   15: {"bow_bleed": 20},
                   20: {"bow_defense_ignore": 20}}),
    "Focus (Bow)": Skill(
        "Focus (Bow)", WEAPON_ART, mp_cost=15, weapon_type="bow",
        description="Gain +1 Barrage Gain for 3 Cycles. Can be a bonus action (doesn't "
                    "use the turn) for 2x MP.",
        level=3, buff_cycles=3, buff_stats={"barrage_gain": 1}, bonus_action=True,
        # Skill Gains (2026-12-22): +2 MP per level; while active: +10 CRIT at
        # 5, +25 CRIT DMG at 10, +2 Extra Attack at 15; at 20 +2 Barrage Gain
        # and +20 CRIT instead.
        per_level={"mp_cost": 2},
        at_levels={5: {"buff_stats": {"barrage_gain": 1, "crit_rate": 10}},
                   10: {"buff_stats": {"barrage_gain": 1, "crit_rate": 10, "crit_damage": 25}},
                   15: {"buff_stats": {"barrage_gain": 1, "crit_rate": 10, "crit_damage": 25,
                                       "extra_attack": 2}},
                   20: {"buff_stats": {"barrage_gain": 2, "crit_rate": 20, "crit_damage": 25,
                                       "extra_attack": 2}}}),
    "Sharpshooter": Skill(
        "Sharpshooter", WEAPON_ART, mp_cost=20, weapon_type="bow",
        description="Gain +25 CRIT and +30 CRIT DMG for 3 Cycles. Can be a bonus action "
                    "(doesn't use the turn) for 2x MP.",
        level=5, buff_cycles=3, buff_stats={"crit_rate": 25, "crit_damage": 30},
        bonus_action=True,
        # Skill Gains (2026-12-22): +2 MP per level; while active: +5 CRIT DMG
        # every 5 levels; +1 Barrage Cap at 5 (+2 instead at 15); +10% PATK /
        # MATK (the bow's) at 10; +10 CRIT at 20 (35).
        per_level={"mp_cost": 2},
        at_levels={5: {"buff_stats": {"crit_rate": 25, "crit_damage": 35, "barrage_cap": 1}},
                   10: {"buff_stats": {"crit_rate": 25, "crit_damage": 40, "barrage_cap": 1,
                                       "bow_attack_percent": 10}},
                   15: {"buff_stats": {"crit_rate": 25, "crit_damage": 45, "barrage_cap": 2,
                                       "bow_attack_percent": 10}},
                   20: {"buff_stats": {"crit_rate": 35, "crit_damage": 50, "barrage_cap": 2,
                                       "bow_attack_percent": 10}}}),
    "Arrow Rain": Skill(
        "Arrow Rain", WEAPON_ART, mp_cost=40, weapon_type="bow",
        description="Deal 200% Bow Attack to a 3x3 area in range X times. X is half of "
                    "your current Barrage stacks.",
        level=10, damage_type="physical", damage_percent=200,   # the bow's type
        centered_area=[(r, c) for r in (-1, 0, 1) for c in (-1, 0, 1)], rain_per_stacks=2,
        # Skill Gains (2026-12-22): +3 MP per level; 5: Armor Break / Shatter
        # 40 per hit; 10: X +1 and +1 Skill Barrage; 15: Bleed / Burn per
        # hit; 20: X +1 more and +50%.
        per_level={"mp_cost": 3},
        at_levels={5: {"bow_break": 40},
                   10: {"rain_extra": 1, "skill_barrage": 1},
                   15: {"bow_bleed": 20},
                   20: {"rain_extra": 1, "damage_percent": 50}}),
    "Arrow of Optika": Skill(
        "Arrow of Optika", WEAPON_ART, mp_cost=25, weapon_type="bow",
        description="Channel the powers of Optika, the Bow Goddess: +1 Barrage Save for 3 "
                    "Cycles. Can be a bonus action (doesn't use the turn) for 2x MP.",
        level=15, buff_cycles=3, buff_stats={"barrage_save": 1}, bonus_action=True,
        # Skill Gains (2026-12-22): +5 MP per level; while active: +2 Barrage
        # Cap at 5 (+3 instead at 15), +1 Barrage Gain at 10, +2 Save in
        # total at 20. At 20 also a passive: +1 Minimum Barrage.
        per_level={"mp_cost": 5},
        at_levels={5: {"buff_stats": {"barrage_save": 1, "barrage_cap": 2}},
                   10: {"buff_stats": {"barrage_save": 1, "barrage_cap": 2, "barrage_gain": 1}},
                   15: {"buff_stats": {"barrage_save": 1, "barrage_cap": 3, "barrage_gain": 1}},
                   20: {"buff_stats": {"barrage_save": 2, "barrage_cap": 3, "barrage_gain": 1},
                        "min_barrage": 1}}),
    "Optika's Divine Barrage": Skill(
        "Optika's Divine Barrage", WEAPON_ART, mp_cost=70, weapon_type="bow",
        description="Divine. Needs Arrow of Optika. Unleashes the powers of Optika, the Bow "
                    "Goddess: 3x Barrage Cap, +5 Barrage Gain and +5 Barrage Save for your "
                    "next 3 Basic Attacks on this floor.",
        level=20, divine=True, requires_buff="Arrow of Optika", blessing_attacks=3,
        blessing={"cap_multiplier": 3, "barrage_gain": 5, "barrage_save": 5},
        # Skill Gains (2026-12-22): +10 MP per level; Gain and Save +1 at 10
        # and 20; 5: attacks ignore DEF; 10: can't be evaded; 15: +5 Cap;
        # 20: Basic Attack hits deal their damage again as Bonus Damage.
        per_level={"mp_cost": 10},
        at_levels={5: {"blessing": {"cap_multiplier": 3, "barrage_gain": 5, "barrage_save": 5,
                                    "ignore_def": True}},
                   10: {"blessing": {"cap_multiplier": 3, "barrage_gain": 6, "barrage_save": 6,
                                     "ignore_def": True, "undodgeable": True}},
                   15: {"blessing": {"cap_multiplier": 3, "barrage_gain": 6, "barrage_save": 6,
                                     "ignore_def": True, "undodgeable": True,
                                     "barrage_cap": 5}},
                   20: {"blessing": {"cap_multiplier": 3, "barrage_gain": 7, "barrage_save": 7,
                                     "ignore_def": True, "undodgeable": True,
                                     "barrage_cap": 5, "echo": True}}}),
    "Spear Throw": Skill(
        "Spear Throw", WEAPON_ART, mp_cost=12, weapon_type="spear",
        description="Deal 160% PATK to a target with the same range as a bow.",
        level=3, damage_type="physical", damage_percent=160,
        hit_count=1, damage_min=160, damage_max=160,
        attack_range=WEAPON_RANGE_BOW, ranged=True,
        # Skill Gains (2026-12-21): +1 MP and +4% PATK per level; Bleed 20%
        # at 5; ignores 10% PDEF at 10; 1 repeat at 15, 2 at 20 (each its
        # own throw at the same target).
        per_level={"mp_cost": 1, "damage_min": 4, "damage_max": 4},
        at_levels={5: {"bleed_percent": 20},
                   10: {"defense_ignore_percent": 10},
                   15: {"hit_count": 1},
                   20: {"hit_count": 1}}),
    "Quickening (Spear)": Skill(
        "Quickening (Spear)", WEAPON_ART, mp_cost=20, weapon_type="spear",
        description="Gain +2 Extra Attack for 3 Cycles.",
        level=5, buff_cycles=3, buff_stats={"extra_attack": 2},
        # Skill Gains (2026-12-22): +2 MP per level; +1 Extra Attack every 5
        # levels; while active: +1 Movement at 5, +15 EVA at 10, +1 Skill
        # Extra Attack at 15, +1 Extra Attack Extra Attack at 20.
        per_level={"mp_cost": 2},
        at_levels={5: {"buff_stats": {"extra_attack": 3, "movement": 1}},
                   10: {"buff_stats": {"extra_attack": 4, "movement": 1, "evasion": 15}},
                   15: {"buff_stats": {"extra_attack": 5, "movement": 1, "evasion": 15,
                                       "skill_extra_attack": 1}},
                   20: {"buff_stats": {"extra_attack": 6, "movement": 1, "evasion": 15,
                                       "skill_extra_attack": 1,
                                       "extra_attack_extra_attack": 1}}}),
    "Rapid Thrust": Skill(
        "Rapid Thrust", WEAPON_ART, mp_cost=30, weapon_type="spear",
        description="Deal 70% PATK X times. X is the user's Extra Attack (at most 10).",
        level=10, damage_type="physical", hit_count=1, damage_min=70, damage_max=70,
        extra_attack_hits=10,
        # Skill Gains (2026-12-22): +2 MP per level; +1 cap every 4 levels;
        # Armor Break 5 per hit at 5; +10% of the user's DEX on every hit at
        # 10; +5% CRIT per Extra Attack at 15; Bleed on every hit, and +50%
        # CRIT DMG on a Bleeding target at 20.
        per_level={"mp_cost": 2},
        every_levels={4: {"extra_attack_hits": 1}},
        at_levels={5: {"hit_break_min": 5, "hit_break_max": 5},
                   10: {"dex_damage_percent": 10},
                   15: {"crit_per_extra_attack": 5},
                   20: {"bleed_percent": 20, "bleeding_crit_damage": 50}}),
    "Pierce the Heavens": Skill(
        "Pierce the Heavens", WEAPON_ART, mp_cost=45, weapon_type="spear",
        description="Deal 1000% PATK for every Heaven-Pierce-Stance on the user, using them "
                    "all up. Gain 1 each time the Extra Attack Meter fills (at most 5).",
        level=15, damage_type="physical", damage_percent=1000, stance_max=5,
        # Skill Gains (2026-12-22): +3 MP and +30% PATK (per HPS) per level;
        # Bleed at 5; ignores 50% PDEF at 10; can't be evaded at 15;
        # ignores 100% PDEF instead at 20.
        per_level={"mp_cost": 3, "damage_percent": 30},
        at_levels={5: {"bleed_percent": 20},
                   10: {"defense_ignore_percent": 50},
                   15: {"undodgeable": True},
                   20: {"defense_ignore_percent": 50}}),
    "Irene's Divine Spear Dance": Skill(
        "Irene's Divine Spear Dance", WEAPON_ART, mp_cost=70, weapon_type="spear",
        description="Divine. 45 hits: 5 each of 120%, 180%, 240%, 300% (ignores 50% PDEF), "
                    "300% (can't be evaded), 350% PATK (can't be evaded, ignores PDEF), then "
                    "15 of 200% PATK as True Damage (can't be evaded). Needs 10 Irene's "
                    "Favour, and costs 0 MP at 20.",
        level=20, damage_type="physical", damage_percent=120, divine=True,
        dance=spear_dance(), favour_min=10, favour_max=20,
        # Skill Gains (2026-12-22): +10 MP per level (+70 from 19 to 20).
        # Ignores 100% PDEF: hits 16-20 at 5, 21-25 at 10, 1-15 at 15.
        # Favour x2 at 10, x3 at 20. At 20 nothing can be evaded, all crit.
        per_level={"mp_cost": 10},
        at_levels={5: {"dance": spear_dance(fourth=100)},
                   10: {"dance": spear_dance(fourth=100, fifth=100), "favour_rate": 1},
                   15: {"dance": spear_dance(100, 100, 100)},
                   20: {"mp_cost": 60, "favour_rate": 1, "undodgeable": True,
                        "always_crit": True}}),
    "Sunder": Skill(
        "Sunder", WEAPON_ART, mp_cost=25, weapon_type="axe",
        description="Deal 200% PATK that applies Armor Break 20 before the hit.",
        level=5, damage_type="physical", damage_percent=200, armor_break=20,
        # Skill Gains (2026-12-21): +2 MP, +15% PATK, +3 Armor Break per
        # level; ignores 10% PDEF at 5, +20% CRIT at 10, ignores 25% PDEF at
        # 15 and 50% at 20 (each "instead": 10 -> 25 -> 50).
        per_level={"mp_cost": 2, "damage_percent": 15, "armor_break": 3},
        at_levels={5: {"defense_ignore_percent": 10},
                   10: {"crit_rate_bonus": 20},
                   15: {"defense_ignore_percent": 15},
                   20: {"defense_ignore_percent": 25}}),
    "Slam": Skill(
        "Slam", WEAPON_ART, mp_cost=30, weapon_type="axe",
        description="Deal 300% PATK to enemies in a straight line in front.",
        level=10, damage_type="physical", damage_percent=300,
        area=SLAM_LINE,
        # Skill Gains (2026-12-21): +2 MP and +10% PATK per level; level 10:
        # +100% PATK on the enemy directly in front; level 20: also the 2
        # tiles beside each line tile (3 columns x 3 rows in front).
        per_level={"mp_cost": 2, "damage_percent": 10},
        at_levels={10: {"front_bonus_percent": 100},
                   20: {"area": SLAM_BLOCK}}),
    "Meteor Strike": Skill(
        "Meteor Strike", WEAPON_ART, mp_cost=40, weapon_type="axe",
        description="Deal 1200% PATK that cannot be Evaded.",
        level=15, damage_type="physical", damage_percent=1200, undodgeable=True,
        # Skill Gains (2026-12-21): +3 MP and +40% PATK per level; level 5:
        # double CRIT (chance) for this skill; 10: a crit applies Unarmored;
        # 15: a crit stuns; 20 - True Meteor: fire damage (pooled into Burn).
        per_level={"mp_cost": 3, "damage_percent": 40},
        at_levels={5: {"crit_rate_multiplier": 1},
                   10: {"crit_unarmored": True},
                   15: {"crit_stun": 1},
                   20: {"fire_damage": True}}),
    "Varusa's Divine Arts": Skill(
        "Varusa's Divine Arts", WEAPON_ART, mp_cost=80, weapon_type="axe",
        description="Divine. Deal 4 hits: 250%, 500%, 750%, 1000% PATK to the enemy in "
                    "melee range, then a final slam of 1000% PATK to a cone in front.",
        level=20, damage_type="physical", damage_percent=1000, divine=True,
        melee_only=True, combo_hits=(250, 500, 750, 1000), final_percent=1000,
        area=DIVINE_CONE,
        # Skill Gains (2026-12-21): +5 MP and Final Hit +50% PATK per level;
        # Final Hit: can't be evaded at 5, Unarmored at 10, ignores 50% PDEF
        # at 15; Varusa's Divine Form after use at 20.
        per_level={"mp_cost": 5, "final_percent": 50},
        at_levels={5: {"final_undodgeable": True},
                   10: {"final_unarmored": True},
                   15: {"final_defense_ignore": 50},
                   20: {"divine_form": True}}),
    "Spin Slash": Skill(
        "Spin Slash", WEAPON_ART, mp_cost=12, weapon_type="sword",
        description="Deal 90% of PATK to enemies around the user.",
        level=1, damage_type="physical", damage_percent=90, ring=1,
        # Skill Gains (2026-12-21): +1 MP and +2% PATK per level; level 5:
        # 1 tile further per 4 Cleave (max 1); 10: 25% of the damage dealt
        # as Bonus Damage to 3 random enemies hit; 15: max 2; 20: 50% to 5.
        per_level={"mp_cost": 1, "damage_percent": 2},
        at_levels={5: {"cleave_ring_step": 4, "cleave_ring_max": 1},
                   10: {"pool_bonus_percent": 25, "pool_bonus_targets": 3},
                   15: {"cleave_ring_max": 1},
                   20: {"pool_bonus_percent": 25, "pool_bonus_targets": 2}}),
    "Sword Combo": Skill(
        "Sword Combo", WEAPON_ART, mp_cost=20, weapon_type="sword",
        description="Deal 60-80% PATK 3 times.",
        level=3, damage_type="physical", hit_count=3, damage_min=60, damage_max=80,
        # Skill Gains (2026-12-21): +1 MP, +1 min / +2 max % per level;
        # level 5: Armor Break 5-10 per hit; 10: 4 hits; 15: the Armor Break
        # lands before each hit; 20: 5 hits.
        per_level={"mp_cost": 1, "damage_min": 1, "damage_max": 2},
        at_levels={5: {"hit_break_min": 5, "hit_break_max": 10},
                   10: {"hit_count": 1},
                   15: {"hit_break_before": True},
                   20: {"hit_count": 1}}),
    "Cyclone": Skill(
        "Cyclone", WEAPON_ART, mp_cost=35, weapon_type="sword",
        description="Deal 100% PATK to enemies around the user. Repeat this "
                    "((Extra Attack + Cleave) / 4) times (max 5).",
        level=5, damage_type="physical", damage_percent=100, ring=1,
        repeat_divisor=4, repeat_max=5,
        # Skill Gains (2026-12-21): +2 MP and +5% PATK per level; level 5:
        # Armor Break 5 per hit; 10: 2 hits per hit on a lone target; 15:
        # max 7 repeats; 20: (Extra Attack + Cleave) / 3.
        per_level={"mp_cost": 2, "damage_percent": 5},
        at_levels={5: {"hit_break_min": 5, "hit_break_max": 5},
                   10: {"single_double": True},
                   15: {"repeat_max": 2},
                   20: {"repeat_divisor": -1}}),
    "Slash Aura": Skill(
        "Slash Aura", WEAPON_ART, mp_cost=30, weapon_type="sword",
        description="Deal 150% PATK to targets 2 rows ahead and beyond. Its "
                    "width is half of Cleave.",
        level=10, damage_type="physical", damage_percent=150, wave_from=2,
        # Skill Gains (2026-12-21): +3 MP and +10% PATK per level; level 5:
        # Stagger 1; 10: Disoriented; 15: Armor Break and Shatter 30; 20:
        # Slowness - on every enemy hit.
        per_level={"mp_cost": 3, "damage_percent": 10},
        at_levels={5: {"stagger": 1},
                   10: {"disorient": True},
                   15: {"hit_break_min": 30, "hit_break_max": 30, "hit_shatter": 30},
                   20: {"slow": True}}),
    "Summon Holy Sword": Skill(
        "Summon Holy Sword", WEAPON_ART, mp_cost=50, weapon_type="sword",
        description="Imbues the sword with the Holy Powers of Fukuta, the Sword God, "
                    "for 3 Cycles: every hit deals +20% PATK as Bonus Damage.",
        level=15, holy_cycles=3, holy_bonus_percent=20,
        # Skill Gains (2026-12-21): +5 MP per level (+10 from 19 to 20); +1
        # Cycle at 5, 10, 15, 20; level 5: Slowness before each hit; 10:
        # other skills ignore 50% PDEF; 15: +3 Cleave, +5 Extra Attack; 20:
        # every hit 5% PATK as True Damage.
        per_level={"mp_cost": 5},
        every_levels={5: {"holy_cycles": 1}},
        at_levels={5: {"holy_slowness": True},
                   10: {"holy_ignore_pdef": 50},
                   15: {"holy_cleave": 3, "holy_extra_attack": 5},
                   20: {"mp_cost": 5, "holy_true_percent": 5}}),
    "Fukuta's Holy Light Burst": Skill(
        "Fukuta's Holy Light Burst", WEAPON_ART, mp_cost=100, weapon_type="sword",
        description="Divine. Needs Holy Sword State. Unleashes Fukuta's signature Holy "
                    "Light: 2500% PATK to ALL enemies on the battlefield.",
        level=20, damage_type="physical", damage_percent=2500, all_enemies=True,
        divine=True, requires_holy=True,
        # Skill Gains (2026-12-21): +20 MP and +80% PATK per level; on every
        # enemy it hits that survives: level 5 Stun 1 Cycle; 10 Unarmored and
        # Barrierless; 15 Disoriented; level 20: all of it True Damage.
        per_level={"mp_cost": 20, "damage_percent": 80},
        at_levels={5: {"landed_stun": 1},
                   10: {"landed_unarmored": True, "landed_barrierless": True},
                   15: {"landed_disorient": True},
                   20: {"true_conversion": True}}),
    "Spinning Strike": Skill(
        "Spinning Strike", WEAPON_ART, mp_cost=18, weapon_type="axe",
        description="Deal 240% PATK with +10% Heavy Hitter Bonus. The user spins on "
                    "its own tile to hit harder (single target).",
        level=3, damage_type="physical", damage_percent=240,
        heavy_hitter_multiplier=1.1,
        # Skill Gains (2026-12-21): +2 MP and +10% PATK per level.
        # Consecutive Spins: level 10, the 2nd use in a row spins twice
        # (+60%); level 20, the 3rd in a row spins 3 times (another +100%).
        # More damage on the one hit, no extra hits.
        per_level={"mp_cost": 2, "damage_percent": 10},
        consecutive=((10, 2, 60), (20, 3, 100))),
    "Taunt": Skill(
        "Taunt", WEAPON_ART, mp_cost=18, class_skill=True, aggro=True, aggro_reach=3,
        description="Target an enemy within 3 tiles of you (diagonals included) and "
                    "force them to move and attack you (Aggro).",
        # Skill Gains (2026-12-24): +1 MP per level; for the user until its next
        # Turn Start: 5: 20% less damage from attacks, 10: +10 EVA, 15: +10% PDEF
        # and MDEF (Global); 20: Disoriented on the target,
        # through its taunted turn.
        per_level={"mp_cost": 1},
        at_levels={5: {"aggro_buff": {"damage_reduction": 20}},
                   10: {"aggro_buff": {"damage_reduction": 20, "evasion": 10}},
                   15: {"aggro_buff": {"damage_reduction": 20, "evasion": 10,
                                       "global_defense_percent": 10}},
                   20: {"aggro_disorient": True}}),
    "Provoking Cry": Skill(
        "Provoking Cry", WEAPON_ART, mp_cost=50, class_skill=True, aggro=True,
        aggro_reach=3, aggro_ring=True,
        description="Applies Aggro to all enemies in a 7x7 area around you.",
        # Skill Gains (2026-12-24): +2 MP per level; 5: Disoriented on them;
        # 10: Provoking Stance: until its next Turn Start the user
        # counterattacks every melee attack with 150% of PATK (15: ranged
        # too); 20: Sluggish on them.
        per_level={"mp_cost": 2},
        at_levels={5: {"aggro_disorient": True}, 10: {"provoke_counter": 150},
                   15: {"provoke_ranged": True}, 20: {"aggro_sluggish": True}}),
    "Assassinate": Skill(
        "Assassinate", WEAPON_ART, mp_cost=35, weapon_type="dagger", class_skill=True,
        description="Dagger only. Deal 250% of PATK as damage to the target. If it "
                    "counts as a Backstab, deal 1000% of PATK as Bonus Damage too.",
        damage_type="physical", damage_percent=250, backstab_percent=1000,
        # Skill Gains (2026-12-24): +2 MP and +10% (the main hit) per level;
        # 5: Armor Break 40 before the hit; 10: ignores 25% PDEF; 15: Slowness
        # before the attack (before its evasion roll); 20: a Backstab always
        # crits.
        per_level={"mp_cost": 2, "damage_percent": 10},
        at_levels={5: {"armor_break": 40}, 10: {"defense_ignore_percent": 25},
                   15: {"before_slow": True}, 20: {"backstab_crits": True}}),
    "Stealth": Skill(
        "Stealth", WEAPON_ART, mp_cost=40, weapon_type="dagger", class_skill=True,
        defensive=True,
        description="Dagger only. Stealth for 3 Cycles: +50 EVA, and your next attack "
                    "always counts as a Backstab, regardless of position, and loses "
                    "Stealth. Can be a bonus action (doesn't use the turn): then only "
                    "until Cycle End and without the EVA.",
        stealth=3, stealth_eva=50, stealth_attacks=1,
        # Skill Gains (2026-12-24): +3 MP per level; 5: +1 Movement; 10:
        # Sanctified; 15: +75 EVA and +25 MAX EVA instead, bonus action +10
        # EVA; 20: lost after 2 attacks (not the bonus action's).
        per_level={"mp_cost": 3},
        at_levels={5: {"stealth_movement": 1}, 10: {"stealth_sanctifies": True},
                   15: {"stealth_eva": 25, "stealth_max_eva": 25, "stealth_bonus_eva": 10},
                   20: {"stealth_attacks": 1}}),
    "Parry": Skill(
        "Parry", WEAPON_ART, mp_cost=30, dual_wield=True, defensive=True,
        description="Dual Wield only. Enter Parry Stance until your next Turn Start: the "
                    "next melee attack you take has its damage reduced by 80%, and you "
                    "counterattack with 250% of your PATK as damage. While it's up "
                    "you can't evade, and ranged attacks are reduced by 50% (they "
                    "don't trigger it).",
        parry=80, parry_counter=250, parry_ranged=50,
        # Skill Gains (2026-12-24): +2 MP and +10% on the counterattack per
        # level; 5: Armor Break 30 before the counterattack; 10: Sanctified;
        # 15: ranged -75%; 20: melee -95%.
        per_level={"mp_cost": 2, "parry_counter": 10},
        at_levels={5: {"parry_break": 30}, 10: {"parry_sanctifies": True},
                   15: {"parry_ranged": 25}, 20: {"parry": 15}}),
    "Gust": Skill(
        "Gust", SPELL, mp_cost=15, element="wind",
        description="Deal 90% of MATK as damage to 3 tiles in front of the caster.",
        damage_type="magical", damage_percent=90,
        area=[(1, -1), (1, 0), (1, 1)],
        # Skill Gains (2026-12-23): +2 MP and +3% per level; 5: Shatter 5
        # after the hit; 10: Windswept; 15: -5 MP (flat); 20: its Windswept
        # lasts 1 more Cycle.
        per_level={"mp_cost": 2, "damage_percent": 3},
        at_levels={5: {"after_shatter": 5}, 10: {"windswept": 1},
                   15: {"mp_cost_flat": 5}, 20: {"windswept": 1}}),
    "Shake": Skill(
        "Shake", SPELL, mp_cost=15, element="earth",
        description="Deal 110% of MATK as damage to the target and Stagger 1.",
        level=1, damage_type="magical", damage_percent=110, landed_stagger=1,
        # Skill Gains (2026-12-23): +2 MP and +4% per level; 5: Stagger +1; 10:
        # Concussion; 15: +20% against enemies with 0 Movement; 20: +40%
        # against Stunned enemies.
        per_level={"mp_cost": 2, "damage_percent": 4},
        at_levels={5: {"landed_stagger": 1}, 10: {"concussion": True},
                   15: {"no_movement_damage": 20}, 20: {"stunned_damage": 40}}),
    "Rock Barrage": Skill(
        "Rock Barrage", SPELL, mp_cost=30, element="earth",
        description="Deal 60% of MATK to a target in range 1 time, and 1 more for every "
                    "Movement it has lost.",
        level=5, damage_type="magical", hit_count=1, damage_min=60, damage_max=60,
        movement_hits=True,
        # Skill Gains (2026-12-23): +2 MP and +3% per level; 5: Stagger 1 per 2
        # hits; 10: Concussion with 2+ hits; 15: every hit +20% on the last;
        # 20: +30% damage.
        per_level={"mp_cost": 2, "damage_min": 3, "damage_max": 3},
        at_levels={5: {"stagger_every_hits": 2}, 10: {"concussion": True},
                   15: {"hit_step": 20}, 20: {"damage_boost": 30}}),
    "Keo's Primordial Golem Summoning": Skill(
        "Keo's Primordial Golem Summoning", SPELL, mp_cost=200, element="earth",
        description="Primordial. Summon a golem with 70% of the caster's stats and attributes "
                    "that casts its earth spells. It stays until it or the caster dies and "
                    "can never be healed. One golem at a time.",
        level=20, divine=True, golem_percent=70,
        # Skill Gains (2026-12-24): +25 MP per level (+50 from 19 to 20); 5:
        # its earth spells Stagger 1 more; 10: 85%; 15: 95%; 20: 110%.
        per_level={"mp_cost": 25},
        at_levels={5: {"golem_stagger": 1}, 10: {"golem_percent": 15},
                   15: {"golem_percent": 10}, 20: {"golem_percent": 15, "mp_cost": 25}}),
    "Earthquake": Skill(
        "Earthquake", SPELL, mp_cost=50, element="earth",
        description="Deal 200% of MATK to every enemy, Stagger 2 and Concussion.",
        level=15, damage_type="magical", damage_percent=200, all_enemies=True,
        landed_stagger=2, concussion=True, aftershock_percent=50,
        # Skill Gains (2026-12-24): +4 MP per level; 5: Disoriented; 10:
        # Stagger +1 and 1 aftershock (half the damage and Stagger); 15: 2
        # aftershocks; 20: Stagger +1, aftershocks at full damage and Stagger.
        per_level={"mp_cost": 4},
        at_levels={5: {"landed_disorient": True}, 10: {"landed_stagger": 1, "aftershocks": 1},
                   15: {"aftershocks": 1},
                   20: {"landed_stagger": 1, "aftershock_percent": 50}}),
    "Earth Wall": Skill(
        "Earth Wall", SPELL, mp_cost=25, element="earth",
        description="Raise a wall on 3 free tiles in a row for 3 Cycles (this one included). "
                    "Nobody can walk or shoot through it.",
        level=10, wall_cycles=3,
        # Skill Gains (2026-12-23): +2 MP per level; 5 / 10: allies near it
        # +5% PDEF / MDEF (Global); 15: Concussion, then Stagger 1 on enemies
        # near it; 20: allies' ranged attacks pass.
        per_level={"mp_cost": 2},
        at_levels={5: {"wall_pdef": 5}, 10: {"wall_mdef": 5}, 15: {"wall_stagger": 1},
                   20: {"wall_pass": True}}),
    "Wind Blades": Skill(
        "Wind Blades", SPELL, mp_cost=30, element="wind",
        description="Deal 100% of MATK to a target in range 3 times.",
        level=5, damage_type="magical", hit_count=3, damage_min=100, damage_max=100,
        # Skill Gains (2026-12-23): +2 MP and +4% per level; 5: Windswept at
        # the end; 10: +30% against Windswept enemies; 15: Shatter 25 before
        # every hit; 20: 5 hits.
        per_level={"mp_cost": 2, "damage_min": 4, "damage_max": 4},
        at_levels={5: {"windswept": 1}, 10: {"windswept_damage": 30},
                   15: {"hit_shatter": 25, "hit_break_before": True},
                   20: {"hit_count": 2}}),
    "Wind Barrier": Skill(
        "Wind Barrier", SPELL, mp_cost=35, element="wind",
        description="Put a barrier of wind around an ally for 3 Cycles: every melee "
                    "enemy that attacks them takes 110% of MATK.",
        level=10, barrier_cycles=3, barrier_percent=110,
        # Skill Gains (2026-12-23): +3 MP and +4% per level; 5: the ally takes
        # 20% less damage; 10: Shatter 15 and Armor Break 10 on the attacker;
        # 15: +1 Movement; 20: its damage can't be evaded.
        per_level={"mp_cost": 3, "barrier_percent": 4},
        at_levels={5: {"barrier_reduction": 20}, 10: {"barrier_breaks": (10, 15)},
                   15: {"barrier_movement": 1}, 20: {"undodgeable": True}}),
    "Typhoon": Skill(
        "Typhoon", SPELL, mp_cost=50, element="wind",
        description="Deal 100% of MATK to every enemy, 200% at the next Cycle Start "
                    "and 300% at the one after.",
        level=15, damage_type="magical", damage_percent=100, all_enemies=True, typhoon_hits=3,
        # Skill Gains (2026-12-23): +5 MP and +5% per level; 5: Windswept,
        # which stays while the typhoon is up; 10: Stagger 1 if the enemy was
        # Windswept; 15: Disoriented; 20: Slowness.
        per_level={"mp_cost": 5, "damage_percent": 5},
        at_levels={5: {"windswept": 1}, 10: {"windswept_stagger": 1},
                   15: {"landed_disorient": True}, 20: {"landed_slow": True}}),
    "Acva's Primordial Stormwinds": Skill(
        "Acva's Primordial Stormwinds", SPELL, mp_cost=200, element="wind",
        description="Primordial. A stormcloud over the battlefield for the rest of the floor: "
                    "every enemy is always Windswept, Disoriented, Sluggish and Slowed, and "
                    "Windswept can delay a skill again and again. The highest-HP enemy takes "
                    "300% of MATK, ignoring 50% of MDEF, now and at every Cycle Start.",
        level=20, divine=True, storm_percent=300, magic_defense_ignore_percent=50,
        # Skill Gains (2026-12-23): +10 MP and +2.5% MDEF ignored per level
        # (+20 and +5% from 19 to 20); 5: Stagger 2 on every enemy at Cycle
        # Start; 10: the strike Stuns; 15: allies +3 Movement; 20: allies +45
        # MAX EVA and +95 EVA.
        per_level={"mp_cost": 10, "magic_defense_ignore_percent": 2.5},
        at_levels={5: {"storm_stagger": 2}, 10: {"landed_stun": 1},
                   15: {"storm_buff": {"movement": 3}},
                   20: {"mp_cost": 10, "magic_defense_ignore_percent": 2.5,
                        "storm_buff": {"movement": 3, "evasion_cap": 45, "evasion": 95}}}),
    # DROPPED for now (2026-12-24): no item gives it. The tests' example innate spell.
    "Gale": Skill(
        "Gale", SPELL, mp_cost=35, element="wind", innate=True,
        description="Deal 90% of MATK to a 9-tile AOE centered on a tile the "
                    "caster picks within the staff's range.",
        damage_type="magical", damage_percent=90,
        centered_area=[(r, c) for r in (-1, 0, 1) for c in (-1, 0, 1)]),
    # Soaring Staff's innate spell (redone 2026-12-24).
    "Soar": Skill(
        "Soar", SPELL, mp_cost=25, element="wind", innate=True,
        description="An ally in range or yourself soars for 3 Cycles, this one included: "
                    "enemies and walls don't block their movement.",
        pass_over_enemies=True,
        # Skill Gains: +2 MP per level; 5: +1 Movement; 10: +2 Extra Attack;
        # 15: +2 Movement instead; 20: +3 Movement instead.
        per_level={"mp_cost": 2},
        at_levels={5: {"soar_movement": 1}, 10: {"soar_extra_attack": 2},
                   15: {"soar_movement": 1}, 20: {"soar_movement": 1}}),
    # Black Flame Staff's innate spell (redone 2026-12-24): a Burning Ground
    # that lasts until the battle ends.
    "Black Flame": Skill(
        "Black Flame", SPELL, mp_cost=50, element="fire", innate=True,
        description="Deal 230% of MATK as damage to a target in range and set its tile on "
                    "fire until the battle ends: at each Cycle Start it deals the same damage "
                    "to an enemy standing on it.",
        damage_type="magical", damage_percent=230, ground_cycles=ALL_BATTLE,
        # Skill Gains: +4 MP and +5% per level; the rest as Burning Ground's.
        per_level={"mp_cost": 4, "damage_percent": 5},
        at_levels={5: {"scorched_damage": 30}, 10: {"after_shatter": 20},
                   15: {"ground_extra": True}, 20: {"burn_rate": 50}}),
    # Tidal Wave Staff's innate spell (redone 2026-12-24).
    "Tidal Wave": Skill(
        "Tidal Wave", SPELL, mp_cost=40, element="water", innate=True,
        description="Deal 250% of MATK to every enemy and leave them Waterlogged, then push "
                    "each one 2-3 tiles in a random direction.",
        damage_type="magical", damage_percent=250, all_enemies=True, knockback=2,
        random_push=True,
        # Skill Gains: +3 MP and +8% per level; after the pushes, on every enemy
        # hit: 5: Disoriented; 10: Shatter 30; 15: Sluggish. 20: pushes 3-4.
        per_level={"mp_cost": 3, "damage_percent": 8},
        at_levels={5: {"landed_disorient": True}, 10: {"after_shatter": 30},
                   15: {"landed_sluggish": True}, 20: {"knockback": 1}}),
    # Boulder Crush Staff's innate spell (redone 2026-12-24).
    "Boulder Crush": Skill(
        "Boulder Crush", SPELL, mp_cost=35, element="earth", innate=True,
        description="Deal 350% of MATK as damage to a target in range, then inflict "
                    "Concussion and Stagger 2.",
        damage_type="magical", damage_percent=350, landed_stagger=2, concussion=True,
        # Skill Gains: +2 MP per level; 5: Slowness; 10: Stagger +1 and Armor
        # Break 50 after the hit; 15: Shatter 30 before the hit and again after
        # it; 20: Stagger +1 and +150% of MATK.
        per_level={"mp_cost": 2},
        at_levels={5: {"landed_slow": True}, 10: {"landed_stagger": 1, "after_break": 50},
                   15: {"before_shatter": 30, "after_shatter": 30},
                   20: {"landed_stagger": 1, "damage_percent": 150}}),
    # The Fire Mastery 15 spell, and the Tome of Volcano's innate spell (the
    # same skill: the tome gives it without the Mastery).
    "Volcano": Skill(
        "Volcano", SPELL, mp_cost=100, element="fire",
        description="Deal 350% of MATK to every enemy on the battlefield; "
                    "never allies.",
        level=15, damage_type="magical", damage_percent=350, all_enemies=True,
        # Skill Gains (2026-12-22): +10 MP and +15% per level; 5: Scorch; 10:
        # 60% of its damage Burns; 15: ignores 25% of MDEF; 20: +50% against
        # Scorched enemies and its Scorch lasts 3 Cycles.
        per_level={"mp_cost": 10, "damage_percent": 15},
        at_levels={5: {"scorch": 1}, 10: {"burn_rate": 60},
                   15: {"magic_defense_ignore_percent": 25},
                   20: {"scorched_damage": 50, "scorch": 2}}),
    "Purify": Skill(
        "Purify", SPELL, mp_cost=50, class_skill=True, cleanse=True,
        description="Removes all debuffs from an ally in range or the caster.",
        # Skill Gains (2026-12-24): +3 MP per level; 5: Blessed; 10: +5% of
        # Max HP and MP; 15: all of it again at the next Cycle's end; 20: at
        # the next 2 Cycles' ends.
        per_level={"mp_cost": 3},
        at_levels={5: {"heal_blesses": True}, 10: {"cleanse_restore": 5},
                   15: {"cleanse_repeats": 1}, 20: {"cleanse_repeats": 1}}),
    "Heal": Skill(
        "Heal", SPELL, mp_cost=20, level=1, heal=20, heal_percent=8, heal_max_hp=5,
        description="Heal an ally in range or the caster for 5% of the target's Max HP "
                    "+ 20 + 8% of MATK.",
        # Skill Gains (2026-12-24): +1 MP and +4 flat healing per level; 5: +10%
        # Healing for the caster until the end of the next Cycle; 10: +10% of
        # its healing as Bonus Healing; 15: takes 2 Staggers off; 20: all.
        per_level={"mp_cost": 1, "heal": 4},
        at_levels={5: {"heal_buff": 10}, 10: {"heal_bonus": 10},
                   15: {"stagger_cure": 2}, 20: {"stagger_cure_all": True}}),
    "Mass Heal": Skill(
        "Mass Heal", SPELL, mp_cost=30, level=5, heal=15, heal_percent=5, heal_max_hp=3,
        description="Heal every ally in a 3x3 area in range for 3% of their Max HP + 15 + 5% "
                    "of MATK.",
        centered_area=[(r, c) for r in (-1, 0, 1) for c in (-1, 0, 1)],
        # Skill Gains (2026-12-24): +1 MP and +5 flat healing per level; 5: +50%
        # on the middle tile; 10: takes 1 random debuff off each ally; 15: +20%
        # Healing; 20: the caster's Healing Efficiency counts double.
        per_level={"mp_cost": 1, "heal": 5},
        at_levels={5: {"heal_center": 50}, 10: {"heal_cures": 1}, 15: {"heal_more": 20},
                   20: {"heal_efficiency_times": 1}}),
    "Healing Pool": Skill(
        "Healing Pool", SPELL, mp_cost=50, level=10, heal=40, heal_percent=5, heal_max_hp=5,
        description="Cover a tile in range in healing magic for 5 Cycles: an ally on it or "
                    "walking over it is healed for 5% of their Max HP + 40 + 5% of MATK, once "
                    "per Cycle.",
        pool_cycles=5,
        # Skill Gains (2026-12-24): +2 MP and +10 flat healing per level; 5:
        # takes 1 random debuff off; 10: Blessed; 15: +30% Healing; 20: 1
        # random tile beside it too (no diagonal).
        per_level={"mp_cost": 2, "heal": 10},
        at_levels={5: {"heal_cures": 1}, 10: {"heal_blesses": True}, 15: {"heal_more": 30},
                   20: {"pool_extra": True}}),
    "Revival": Skill(
        "Revival", SPELL, mp_cost=80, level=15, heal_percent=10, heal_max_hp=5, revives=True,
        description="Revive a dead ally on a free tile in range with 5% of their Max HP + 10% "
                    "of MATK as HP.",
        # Skill Gains (2026-12-24): +3 MP and +1% Max HP per level; 5: Blessed;
        # 10: Sanctified; 15: 20% of MATK; 20: +100% Damage for 3 Cycles.
        per_level={"mp_cost": 3, "heal_max_hp": 1},
        at_levels={5: {"heal_blesses": True}, 10: {"heal_sanctifies": True},
                   15: {"heal_percent": 10}, 20: {"revive_damage": 100}}),
    "Clementis's Sanctuary": Skill(
        "Clementis's Sanctuary", SPELL, mp_cost=200, level=20, divine=True,
        title="Clementis's Children",
        description="Divine. For 5 Cycles, all allies heal 50% of their Max HP at each Cycle "
                    "Start, and an ally that would die heals 80% of its Max HP instead (once "
                    "per ally). Dead allies use theirs to come back.",
        sanctuary_cycles=5, sanctuary_saves=1, sanctuary_life=80, sanctuary_heal=50,
        # Skill Gains (2026-12-24): +40 MP per level; every 4 levels: +10% Max HP
        # per Cycle Start; 5: removes all debuffs then; 10: a save gives 100%
        # HP and all MP; 15 and 20: 1 more save per ally.
        per_level={"mp_cost": 40}, every_levels={4: {"sanctuary_heal": 10}},
        at_levels={5: {"sanctuary_cleanse": True},
                   10: {"sanctuary_life": 20, "sanctuary_mp": True},
                   15: {"sanctuary_saves": 1}, 20: {"sanctuary_saves": 1}}),
    "Push": Skill(
        "Push", SPELL, mp_cost=15, element="water",
        description="Deal 120% of MATK to a target in range and push it 1 tile away.",
        damage_type="magical", damage_percent=120, knockback=1,
        # Skill Gains (2026-12-23): +2 MP and +4% per level; 5: Waterlogged;
        # 10: +50% against Waterlogged enemies; 15: Knockback +1; 20: the
        # Waterlogged goes on before the hit.
        per_level={"mp_cost": 2, "damage_percent": 4},
        at_levels={5: {"waterlogged": True}, 10: {"waterlogged_damage": 50},
                   15: {"knockback": 1}, 20: {"waterlogged_before": True}}),
    "Water Ball": Skill(
        "Water Ball", SPELL, mp_cost=30, element="water",
        description="Deal 140% of MATK to a 3x3 area in range and push every enemy hit out of "
                    "it, away from the center tile (the one on it: a random direction).",
        level=5, damage_type="magical", damage_percent=140, knockback=1, scatter=True,
        centered_area=[(r, c) for r in (-1, 0, 1) for c in (-1, 0, 1)],
        # Skill Gains (2026-12-23): +3 MP and +4% per level; 5: Stagger 1; 10:
        # Waterlogged, after the push; 15: double damage on the center tile;
        # 20: the enemy there is Stunned.
        per_level={"mp_cost": 3, "damage_percent": 4},
        at_levels={5: {"landed_stagger": 1}, 10: {"waterlogged": True},
                   15: {"center_percent": 100}, 20: {"center_stun": 1}}),
    "Water Jet": Skill(
        "Water Jet", SPELL, mp_cost=45, element="water",
        description="Deal 200% of MATK to a target in range 2 times. Every hit pushes it 1 tile "
                    "away.",
        level=10, damage_type="magical", hit_count=2, damage_min=200, damage_max=200,
        knockback=1,
        # Skill Gains (2026-12-23): +3 MP and +8% per level; 5: Waterlogged on
        # every hit; 10: if the first hit lands, the others can't be evaded;
        # 15: 3 hits; 20: its Waterlogged damage is 120% of MATK.
        per_level={"mp_cost": 3, "damage_min": 8, "damage_max": 8},
        at_levels={5: {"waterlogged": True}, 10: {"later_undodgeable": True},
                   15: {"hit_count": 1}, 20: {"waterlogged_percent": 120}}),
    "Summon Ocean": Skill(
        "Summon Ocean", SPELL, mp_cost=70, element="water",
        description="Fill the battlefield with water for 3 Cycles: allies get +1 Movement; "
                    "enemies are always Waterlogged, Sluggish and Drowning (1% of their max HP "
                    "as magical damage now and at every Cycle Start).",
        level=15, ocean_cycles=3, ocean_movement=1, drowning_percent=1,
        # Skill Gains (2026-12-23): +4 MP per level; while it's up: 5: enemies
        # Disoriented; 10: water spells Knockback +1; 15: Waterlogged deals
        # 100% of MATK; 20: water spells +50% damage.
        per_level={"mp_cost": 4},
        at_levels={5: {"ocean_disorient": True}, 10: {"ocean_knockback": 1},
                   15: {"ocean_waterlogged_percent": 100}, 20: {"ocean_spell_damage": 50}}),
    "Rana's Aquatic Primordial Launcher": Skill(
        "Rana's Aquatic Primordial Launcher", SPELL, mp_cost=400, element="water",
        description="Primordial. Charge for 3 Cycles (this one included): no moving, acting, "
                    "Blocking or evading, and 300% more damage taken. Then knock any enemy out "
                    "of the battle. Only killing the caster stops it.",
        level=20, divine=True, charge_cycles=3, charge_taken=300,
        # Skill Gains (2026-12-23): +20 MP per level; damage taken while
        # charging: 5: +200%; 10: +50%; 15: -50%; 20: 1 Cycle less to charge.
        per_level={"mp_cost": 20},
        at_levels={5: {"charge_taken": -100}, 10: {"charge_taken": -150},
                   15: {"charge_taken": -100}, 20: {"charge_cycles": -1}}),
    "Fireball": Skill(
        "Fireball", SPELL, mp_cost=15, element="fire",
        description="Deal 130% of MATK as damage to a target in range.",
        level=1, damage_type="magical", damage_percent=130,
        # Skill Gains (2026-12-22): +2 MP and +4% per level; 5: 25% of its
        # damage Burns instead of 20%; 10: Scorch; 15: +20% damage against
        # Scorched enemies; 20: its Scorch lasts 1 more Cycle.
        per_level={"mp_cost": 2, "damage_percent": 4},
        at_levels={5: {"burn_rate": 25}, 10: {"scorch": 1},
                   15: {"scorched_damage": 20}, 20: {"scorch": 1}}),
    "Burning Ground": Skill(
        "Burning Ground", SPELL, mp_cost=25, element="fire",
        description="Deal 120% of MATK as damage to a target in range and set its tile on "
                    "fire for 5 Cycles: at each Cycle Start it deals the same damage to an "
                    "enemy standing on it.",
        level=5, damage_type="magical", damage_percent=120, ground_cycles=5,
        # Skill Gains (2026-12-22): +3 MP and +5% per level; 5: +30% against
        # Scorched enemies; 10: Shatter 20 after each hit; 15: also 1 tile
        # next to the target (no diagonal); 20: 50% of its damage Burns.
        per_level={"mp_cost": 3, "damage_percent": 5},
        at_levels={5: {"scorched_damage": 30}, 10: {"after_shatter": 20},
                   15: {"ground_extra": True}, 20: {"burn_rate": 50}}),
    # Not the axe's Meteor Strike (or its True Meteor).
    "Meteor": Skill(
        "Meteor", SPELL, mp_cost=50, element="fire",
        description="Deal 250% of MATK as damage to a 3x3 area in range.",
        level=10, damage_type="magical", damage_percent=250,
        centered_area=[(r, c) for r in (-1, 0, 1) for c in (-1, 0, 1)],
        # Skill Gains (2026-12-22): +5 MP and +10% per level; 5: +50% against
        # Scorched enemies; 10: Stagger 2 on hit; 15: 40% of its damage
        # Burns; 20: 100% MATK more as Bonus Damage.
        per_level={"mp_cost": 5, "damage_percent": 10},
        at_levels={5: {"scorched_damage": 50}, 10: {"landed_stagger": 2},
                   15: {"burn_rate": 40}, 20: {"bonus_percent": 100}}),
    "Husna's Primordial Flame": Skill(
        "Husna's Primordial Flame", SPELL, mp_cost=150, element="fire",
        description="Primordial. Deal 500% of MATK to a target in range and set its tile on "
                    "primordial fire: half that damage at each Cycle Start, spreading to every "
                    "tile around it at each Cycle End. Once the whole battlefield burns: 5000% "
                    "of MATK to all enemies.",
        level=20, damage_type="magical", damage_percent=500, divine=True,
        primordial=True, flood_percent=5000,
        # Skill Gains (2026-12-22): +15 MP and +25% per level (+30 and +50%
        # from 19 to 20); 5: Scorch; 10: Barrierless; 15: ignores 100% of
        # MDEF; 20: later battles on the floor start with 1 burning tile.
        per_level={"mp_cost": 15, "damage_percent": 25},
        at_levels={5: {"scorch": 1}, 10: {"landed_barrierless": True},
                   15: {"magic_defense_ignore_percent": 100},
                   20: {"mp_cost": 15, "damage_percent": 25, "ground_returns": True}}),
    # The staff basic attack, for every staff. Never has an element, even
    # from a fire staff. Staff range.
    "Bolt": Skill(
        "Bolt", BASIC_ATTACK, mp_cost=0, weapon_type="staff",
        description="Deal 110% MATK. The staff's Basic Attack: free, works "
                    "like a spell, fills the Extra Attack Meter.",
        damage_type="magical", damage_percent=110, fills_extra_attack_meter=True),
    # --- enemy skills (used every 3rd turn, no MP) ---
    "Hard Stab": Skill(
        "Hard Stab", ENEMY_SKILL, mp_cost=0,
        description="Goblin, Goblin General. Deal 130% ATK: a stronger basic attack.",
        damage_type="physical", damage_percent=130),
    "Green Hex": Skill(
        "Green Hex", ENEMY_SKILL, mp_cost=0,
        description="Goblin Mage. Deal 180% MATK to a target in range.",
        damage_type="magical", damage_percent=180),
    "Hard Strike": Skill(
        "Hard Strike", ENEMY_SKILL, mp_cost=0,
        description="Skeleton, Skeleton Knight. Deal 140% ATK to a target in range.",
        damage_type="physical", damage_percent=140),
    "Shield Up": Skill(
        "Shield Up", ENEMY_SKILL, mp_cost=0,
        description="Skeleton Shielder. +50 PDEF for 1 Cycle (until its next Turn Start).",
        buff_cycles=1, buff_until_turn=True, buff_stats={"physical_defense": 50}),
    "Swipe": Skill(
        "Swipe", ENEMY_SKILL, mp_cost=0,
        description="Skeleton Horseman. Deal 200% ATK to everyone within 1 tile, "
                    "diagonals included.",
        damage_type="physical", damage_percent=200, ring=1),
    "Run": Skill(
        "Run", ENEMY_SKILL, mp_cost=0,
        description="Goblin Scout. +2 Movement this turn and +15 EVA until its next Turn Start.",
        buff_cycles=1, buff_until_turn=True, buff_stats={"movement": 2, "evasion": 15}),
    "Aimed Shot (Enemy)": Skill(
        "Aimed Shot (Enemy)", ENEMY_SKILL, mp_cost=0,
        description="Skeleton Archer, Skeleton Sharpshooter. Deal 150% ATK to a target in range and apply "
                    "Armor Break 20.",
        damage_type="physical", damage_percent=150, after_break=20),
    "Club Hit": Skill(
        "Club Hit", ENEMY_SKILL, mp_cost=0,
        description="Orc. Deal 200% ATK to a target in range.",
        damage_type="physical", damage_percent=200),
    "Shoot Web": Skill(
        "Shoot Web", ENEMY_SKILL, mp_cost=0,
        description="Giant Spider. Deal 120% ATK to a target in range and Stun it.",
        damage_type="physical", damage_percent=120, stun=1),
    "Possess": Skill(
        "Possess", ENEMY_SKILL, mp_cost=0,
        description="Lost Soul. Deal 150% MATK to a target in range.",
        damage_type="magical", damage_percent=150),
    "Body Slam": Skill(
        "Body Slam", ENEMY_SKILL, mp_cost=0,
        description="Lesser Cracked Golem, Rock Golem, both Flesh Golems. Deal 100% ATK to a "
                    "target in range and Stagger it 2.",
        damage_type="physical", damage_percent=100, stagger=2),
    "Claw Swipe": Skill(
        "Claw Swipe", ENEMY_SKILL, mp_cost=0,
        description="Lesser Demon, Imp. Deal 200% ATK to a target in range.",
        damage_type="physical", damage_percent=200),
    "Leader's Power Slash!": Skill(
        "Leader's Power Slash!", ENEMY_SKILL, mp_cost=0,
        description="Demon Cultist, Demon Cultist Devout, Demon-Controlled Cultist. Deal 200% "
                    "ATK to a target in range and apply "
                    "Armor Break 30.",
        damage_type="physical", damage_percent=200, after_break=30),
    "Leader's Fast Dagger Combo!": Skill(
        "Leader's Fast Dagger Combo!", ENEMY_SKILL, mp_cost=0,
        description="Demon Cultist Dagger Thrower. Deal 130% ATK to a target in range twice.",
        damage_type="physical", strikes=(130, 130)),
    "See ya!": Skill(
        "See ya!", ENEMY_SKILL, mp_cost=0,
        description="Daemian. Deal 250% ATK to a target in range.",
        damage_type="physical", damage_percent=250),
    "Leader's Great Magic!": Skill(
        "Leader's Great Magic!", ENEMY_SKILL, mp_cost=0,
        description="Demon Cultist Mage, Demon Cultist Archmage. Deal 200% MATK to a "
                    "target in range and apply Shatter 30.",
        damage_type="magical", damage_percent=200, after_shatter=30),
    "Ida": Skill(
        "Ida", ENEMY_SKILL, mp_cost=0,
        description="Ascended Cultist. Deal 250% ATK to a target in range. If it kills, its "
                    "cooldown is 1 turn shorter.",
        damage_type="physical", damage_percent=250, kill_cooldown=1),
    "Tar": Skill(
        "Tar", ENEMY_SKILL, mp_cost=0,
        description="Demon-Possessed Golem. Deal 300% ATK to a target in range and Stagger it 3.",
        damage_type="physical", damage_percent=300, stagger=3),
    "Ten": Skill(
        "Ten", ENEMY_SKILL, mp_cost=0,
        description="Ascended Cultist Shaman. Apply Disoriented to all enemies until the next "
                    "Cycle End.",
        disorient_all=True),
    "Demonic Devastation": Skill(
        "Demonic Devastation", ENEMY_SKILL, mp_cost=0,
        description="Higher Demon. Deal 120% ATK to all enemies.",
        damage_type="physical", damage_percent=120, all_enemies=True),
    "You will Submit!": Skill(
        "You will Submit!", ENEMY_SKILL, mp_cost=0,
        description="Braka, Son of Idatenmystar. Deal 500% MATK to a target in range.",
        damage_type="magical", damage_percent=500),
    "Demonic Advent": Skill(
        "Demonic Advent", ENEMY_SKILL, mp_cost=0,
        description="Idatenmystar. +400 MATK, +200 PDEF and +200 MDEF (at Area Level 1) for the "
                    "rest of the battle.",
        buff_cycles=REST_OF_BATTLE, buff_grows=True,
        buff_stats={"magical_damage": 400, "physical_defense": 200, "magical_defense": 200}),
    "Hyper Demonic Devastation": Skill(
        "Hyper Demonic Devastation", ENEMY_SKILL, mp_cost=0,
        description="Idatenmystar. Deal 500% MATK to all enemies.",
        damage_type="magical", damage_percent=500, all_enemies=True),
    "Mys": Skill(
        "Mys", ENEMY_SKILL, mp_cost=0,
        description="Ascended Cultist Mage. Deal 300% MATK to a target in range, then apply Armor "
                    "Break 50 and Shatter 50 to every other enemy until the next Cycle End.",
        damage_type="magical", damage_percent=300, others_break=50),
    "Demonic Barrage!": Skill(
        "Demonic Barrage!", ENEMY_SKILL, mp_cost=0,
        description="Demonic Bow Cultist. Deal 120% MATK to a target in range 3 times.",
        damage_type="magical", strikes=(120, 120, 120)),
    "This is our great POWER!": Skill(
        "This is our great POWER!", ENEMY_SKILL, mp_cost=0,
        description="Crandro. Deal 400% MATK to a target in range.",
        damage_type="magical", damage_percent=400),
    "Agonizing Scream": Skill(
        "Agonizing Scream", ENEMY_SKILL, mp_cost=0,
        description="Bird of Hell. Deal 150% MATK to all enemies.",
        damage_type="magical", damage_percent=150, all_enemies=True),
    "Demonic Hit": Skill(
        "Demonic Hit", ENEMY_SKILL, mp_cost=0,
        description="Demon. Deal 200% ATK to a target with the same range as a staff.",
        damage_type="physical", damage_percent=200, attack_range=WEAPON_RANGE_STAFF,
        ranged=True),
    "Demon Magic #33!": Skill(
        "Demon Magic #33!", ENEMY_SKILL, mp_cost=0,
        description="Demonic Mage. Deal 180% MATK to everyone in a straight line of 3 tiles in "
                    "front of it.",
        damage_type="magical", damage_percent=180, area=SLAM_LINE,
        straight_line=True),
    "Energy Blast": Skill(
        "Energy Blast", ENEMY_SKILL, mp_cost=0,
        description="Skeleton Mage. Deal 180% MATK to a target in range.",
        damage_type="magical", damage_percent=180),
    "Energy Blast Cascade": Skill(
        "Energy Blast Cascade", ENEMY_SKILL, mp_cost=0,
        description="Skeleton Archmage. Deal 180% MATK to a 3x3 area in range.",
        damage_type="magical", damage_percent=180,
        centered_area=[(r, c) for r in (-1, 0, 1) for c in (-1, 0, 1)]),
    "Dark Hex": Skill(
        "Dark Hex", ENEMY_SKILL, mp_cost=0,
        description="Orc Shaman. Deal 150% MATK to a 3x3 area in range.",
        damage_type="magical", damage_percent=150,
        centered_area=[(r, c) for r in (-1, 0, 1) for c in (-1, 0, 1)]),
}

BASIC_ATTACK_SKILLS = ("Bolt",)   # basic attacks, not listed as skills


def get_skill(name):
    if name not in SKILLS:
        raise KeyError("Unknown skill: {}".format(name))
    return SKILLS[name]


def weapon_arts(weapon_type, weapon_level=1):
    """Names of the Weapon Arts known with this weapon type at this level
    of weapon experience (1 = just equipped)."""
    return sorted(sk.name for sk in SKILLS.values()
                  if sk.category == WEAPON_ART and sk.weapon_type == weapon_type
                  and not sk.class_skill and sk.level <= weapon_level)


def mastery_type(skill, weapon_type):
    """The Weapon Mastery a use of this skill counts toward: its own arts
    type, or for a class skill with no fixed weapon (Double Strike, Parry)
    whatever weapon is equipped."""
    return skill.arts_type or weapon_type


def spells(element, weapon_level=1):
    """Names of the Spells a staff of this element gives at this level of
    that magic (1 = start). Bolt and innate spells aren't listed."""
    return sorted(sk.name for sk in SKILLS.values()
                  if sk.arts_type is not None and sk.arts_type == magic_type(element)
                  and sk.level <= weapon_level)


def healing_spells(healing_level=1):
    """Names of the healing spells known at this holy magic level. Any
    staff can cast them, whatever its element."""
    return sorted(sk.name for sk in SKILLS.values()
                  if sk.arts_type == HOLY_MAGIC and not sk.class_skill
                  and sk.level <= healing_level)


_CENTERED = {}


def centered_area_tiles(skill, center):
    """Tiles a centered AOE (Gale) hits around the chosen center tile.
    Off-board tiles are dropped."""
    if skill.centered_area is None:
        raise ValueError("{} isn't centered on a chosen tile.".format(skill.name))
    key = (tuple(skill.centered_area), center)
    if key not in _CENTERED:                  # the board never changes
        tiles = [(center[0] + r, center[1] + c) for r, c in key[0]]
        _CENTERED[key] = tuple(t for t in tiles if 0 <= t[0] < ROWS and 0 <= t[1] < COLUMNS)
    return _CENTERED[key]


def is_innate(skill, weapon):
    """Is it this weapon's innate spell? (Volcano can also be learned.)"""
    return weapon is not None and getattr(weapon, "innate_spell", None) == skill.name


def _innate_effects(skill, weapon, name):
    """Values of an innate-skill effect mod on the weapon that grants this
    skill (e.g. Tome of Volcano's mods on Volcano)."""
    if not is_innate(skill, weapon):
        return []
    return weapon.effects(name)


def gear_skill_boost(skill, stats):
    """Skill damage boost from gear mods: +% Weapon Arts damage on Weapon
    Arts; +% Spell damage and +% <element> Spell damage on spells (innate
    spells included); +% Skill Damage on both. Adds to the other skill
    damage boosts."""
    every = stats.get("skill_damage_percent", 0)
    if skill.category == WEAPON_ART:
        return every + stats.get("arts_damage_percent", 0)
    if skill.category == SPELL:
        boost = every + stats.get("spell_damage_percent", 0)
        if skill.element:
            boost += stats.get("{}_spell_damage_percent".format(skill.element), 0)
        return boost
    return 0


def skill_mp_cost(skill, weapon=None):
    """MP the skill costs with this weapon ("Innate Spell costs half the
    MP"). Rounded down."""
    cost = skill.mp_cost
    for percent in _innate_effects(skill, weapon, "innate_spell_mp_cost"):
        cost = cost * percent // 100
    return cost


# Weapon types whose Weapon Arts deal the equipped weapon's damage type
# (2026-12-18): a magical bow's Bow Arts are magical. Physical-only and
# magical-only Bow Arts are planned; unstated = both.
ARTS_FOLLOW_WEAPON_DAMAGE = ("bow",)


def skill_damage_type(skill, weapon=None):
    """The damage type this skill deals with this weapon ("both": Sama's
    Bow - a Bow Art deals a full physical and a full magical hit)."""
    if (skill.damage_type is not None and skill.category == WEAPON_ART
            and skill.weapon_type in ARTS_FOLLOW_WEAPON_DAMAGE
            and getattr(weapon, "acts_as", None) == skill.weapon_type):
        return getattr(weapon, "damage_type", None) or skill.damage_type
    return skill.damage_type


def skill_ticks(skill, attacker_stats, defender_stats, weapon=None,
                attack_bonus=0, crit_damage_percent=None, percent=None, bonus_damage=0,
                skill_boost=0, damage_boost=0):
    """One hit of a damaging skill, as ticks (damage.hit_ticks): Base Damage
    x the skill's % x (100 + skill boosts)% ... - defense. Innate-skill mods
    on the granting weapon apply too: "deals double damage" multiplies the
    whole hit, "ignores enemy defense" drops defense to 0."""
    if skill.damage_type is None:
        raise ValueError("{} deals no damage.".format(skill.name))
    if skill.damage_percent is None:
        raise ValueError("{}'s damage isn't decided yet.".format(skill.name))
    percent = skill.damage_percent if percent is None else percent
    multiplier = 100
    for extra in _innate_effects(skill, weapon, "innate_spell_damage"):
        multiplier = multiplier * extra // 100
    dtype = skill_damage_type(skill, weapon)
    if dtype == "both":                       # Sama's Bow: PATK vs PDEF, then MATK vs MDEF
        import copy
        ticks = []
        for kind in ("physical", "magical"):
            as_bow = copy.copy(weapon)
            as_bow._damage_type = kind
            ticks += skill_ticks(skill, attacker_stats, defender_stats, as_bow, attack_bonus,
                                 crit_damage_percent, percent, bonus_damage, skill_boost,
                                 damage_boost)
        return ticks
    if any(_innate_effects(skill, weapon, "innate_spell_ignores_defense")):
        defender_stats = dict(defender_stats)
        defender_stats[dtype + "_defense"] = 0
    return hit_ticks(attacker_stats, defender_stats, dtype, weapon,
                     heavy_hitter_multiplier=skill.heavy_hitter_multiplier,
                     stat_percent=percent, crit_damage_percent=crit_damage_percent,
                     bonus_damage=bonus_damage if dtype == "physical" else 0,
                     skill_boost=skill_boost, damage_boost=damage_boost,
                     damage_multiplier=multiplier, flat_damage=skill.flat_damage)


def skill_damage(*args, **kwargs):
    """Total damage of one skill hit (every tick)."""
    return sum(skill_ticks(*args, **kwargs))



def area_tiles(skill, position, toward):
    """The tiles an AOE skill hits from the caster's position, pointed at
    the tile `toward` (the target) like knockback: up, down, left or right.
    Off-board tiles are dropped. No diagonal aim."""
    from .combat import push_direction
    if skill.area is None:
        raise ValueError("{} has no area.".format(skill.name))
    dr, dc = push_direction(position, toward)
    side_r, side_c = abs(dc), abs(dr)     # sideways, across the aim
    row, col = position
    tiles = [(row + dr * ahead + side_r * side, col + dc * ahead + side_c * side)
             for ahead, side in skill.area]
    return [t for t in tiles if 0 <= t[0] < ROWS and 0 <= t[1] < COLUMNS]
