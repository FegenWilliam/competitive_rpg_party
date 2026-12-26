# Design Notes

The game lives in `rpg/`; `play.py` starts it. (The old prototype, `game/` and `main.py`,
was removed on 2026-12-26; it's still in git history.)

**How we work:** the designer describes each system; Claude builds only
what's described, step by step, asks about gaps instead of guessing, and
records confirmed rules here. Python 3.6, standard library only, runs in
PyCharm. Run tests: `python -m unittest discover tests`.

---

## Handover: where we are (read this first in a new chat)

**Starting a new chat:** read this whole file first, then run the tests.
**Before building any new mechanic:** check the "Locked on dungeon enter" table.
Work on the branch the session gives you (last: `claude/elegant-mayer-w0vcin`). Only commit when all tests
pass. Keep logging every confirmed rule below.

**Stat rechecks (designer, 2026-12-22):** a character's stat sheet (gear,
attributes, class) is worked out **on dungeon enter** and never again in the
run. A **buff or debuff that changes stats** redoes only the battle part on
top of it. **Nothing else rechecks:** Stagger, Stun, Disoriented, Bleed and HP
are tracked on their own. A feature that changes a build mid-run (e.g. Mastery
EXP feeding a perk) must call `Character.open_sheet()`. (Code:
`Character.sheet`, `Unit.stats`; `tests/test_rpg_stat_cache.py` compares every
read with a fresh one.)
**Skill lists:** which skills a character has is worked out **on dungeon enter
and on a Mastery level up** (`Character.mastery_level_up`, not called by
anything yet); **Skill Levels are applied on dungeon enter and on a Skill Level
up**. Only what changes in battle (MP, HPS, Favour, Holy Sword State, once per
floor) is checked at each decision. (Code: `Character.ready_skills`.)
**Class perks and gear facts:** also worked out once: see "Locked on dungeon enter".
**Decision memo (2026-12-24, optimization round 2):** while one unit decides its
next action, every damage estimate, usable skill and attack list is worked out
once and kept, then forgotten (`Battle.memo`, `Battle.remember`). A hit's key
holds: both units' stats, the skill, crit, Backstab, being beside the target, the
AOE's center, AOE targets (wind) and Divine Barrage. **CHECK FOR EVERY NEW
MECHANIC:** if a hit's damage newly depends on **where the caster stands** or
on something a decision **tries out** (not a unit's stats), add it to that key.
Walking routes and area shapes are kept for good (the board never changes): if
the board's size or movement rules ever change in battle, look at `_routes`,
`_steps` and `centered_area_tiles`. (`DecisionMemoTest` compares battles.)
**Round 3 (2026-12-24):** holy, innate and class skills checked: only Waterlogged's push
damage was worked out again and again (89% the same); it's in the memo now. Fixed: the
kept attack list didn't notice Stealth's "what if" (Stealth, MP), so Assassins below
Stealth level 5 skipped the bonus action. **The attack list and usable skills have keys
too** (`Battle.plans`, `Unit.usable_skills`): anything a decision tries out goes in them.
**Balance is judged as a race (designer, 2026-12-22):** the game is competitive,
so time spent grinding one build (every skill leveled, perfect gear, lots of
MP) is time lost to the other players. A maxed-out combo being huge is **not**
a balance problem by itself. Don't warn about it or test only maxed builds:
compare what a player would realistically have at that point of the race.
**Same seed = same battle:** never pick from an unordered set; full ties go by
battle order (`Battle.in_order`).
**Status (2026-12-26):** 1385 tests, all
passing; base items done (see "Base items chat" below). **A whole dungeon run plays out:** battle after battle, floor
after floor, until the party wipes or clears floor 100 (`rpg/battle.py`,
`rpg/dungeon.py`), with Floor Trials. The main game loop (`rpg/game.py`) and the menus (`rpg/menus.py`) are in: **run `play.py` to play**. AI rivals fill the empty seats (`rpg/rivals.py`). A race saves itself
(`rpg/save.py`): **a new field on Party, Game, Inventory, LootFilter, TrialPreference or Rival has to be added there**
(`tests/test_rpg_save.py` compares everything they hold).

| File | What's in it |
|---|---|
| `rpg/constants.py` | level cap, party size, slots, weapon and subweapon types |
| `rpg/attributes.py` | attributes -> stats, Extra Attack Meter, Heavy Hitter |
| `rpg/character.py` | character: points, gear, stats, barrage, skills, save/load |
| `rpg/equipment.py` | items, requirements, rarity, mods (stat, skill, effect), enhancement, Unique registry, slot roles |
| `rpg/catalog.py` | the reference items (see Items) |
| `rpg/battlefield.py` | 5x8 grid, weapon range |
| `rpg/weapon_mechanics.py` | Cleave, Barrage, Follow Up, marks, Armor Break |
| `rpg/damage.py` | hit damage, Elven bonus, true damage |
| `rpg/combat.py` | initiative, turn sides, movement, evasion, crits, stagger, knockback, floors, setup, enemies, strategies |
| `rpg/skills.py` | Spells (by element, healing, innate) and Weapon Arts, arts levels, MP cost, damage, heals, areas, targeting; every skill so far |
| `rpg/elements.py` | elements, fire burn |
| `rpg/strategies.py` | strategy decisions (Aggressive: kills, then most damage; cleave target, AOE center) |
| `rpg/battle_summary.py` | battle highlights |
| `rpg/battle.py` | the battle loop: units, Cycles and turns, every strategy, attacks, skills, effects, result |
| `rpg/enemies.py` | enemy templates (speed, evasion, range classes), spawn tables by floor range, lineup size; the Goblin |
| `rpg/trials.py` | Floor Trials: grades I-V, Trial Preference, enemy effects, reward bonuses, pools per 20 floors (difficulty 1 drafted) |
| `rpg/classes.py` | classes, perks, ranks 1-5, inheritance (`effective_class`, `replaces`), class skills, perk choices; every beginner and intermediate class |
| `rpg/enhancement.py` | enhancement: item level, cost (gold + Enhancement Crystals), buff and mod steps, mod pool, Reforging, Purse |
| `rpg/game.py` | the main game loop: parties, turns and rounds, dungeon list, leaderboard, token race, buying the token ring |
| `rpg/rivals.py` | AI rivals: party line-ups, how each role spends points, gear, crafting, Trials |
| `rpg/claude_player.py` | a party played by Claude through text files in `claude_player/` |
| `rpg/playlog.py` | the playtest log, `logs/<race>.jsonl` (what each event is: top of the file) |
| `rpg/save.py` | saving and loading a race, the files in `saves/` |
| `rpg/menus.py`, `rpg/ui.py`, `play.py` | the menus: making a party, prep, crafting, item filter, Trials, watching a run, the race; text helpers; the file to run |
| `rpg/loot.py` | Bundles (equipment drops: rarity + item level until opened), Bundle rolls |
| `rpg/dungeon.py` | dungeon door check, dungeon run: floors, boss rooms, HP/MP carry-over, floor heal, Reward Counting, exp handed out right away |

**Done:** base rules, attributes, requirements, battlefield, all six
weapon types, all four subweapon types plus tomes, items (rarity, mods,
Uniques), armor slot roles, damage, combat rules, skills, elements, battle
loop, dungeon runs (100 floors, clear reward, secret reward), enemies and
spawns, Floor Trials (grades I-V, 3 offered, Trial Preference, rarity
weights, Trial Difficulty), Demon Lord's Tokens (temporary playtest),
classes (all beginner classes with rank perks, Blocker and Thief included;
intermediate: Axe, Sword, Spear, Bow, Mage, Cleric Adept, Duelist,
Defender, Assassin, Generalist - **every intermediate class**), Dual
Wield skills, Parry, Aggro (Taunt, Provoking Cry), Block, Backstab,
Stealth, Assassinate. **Skills are done (2026-12-24): all 64**. The 55 mods,
enhancement and the 282 base items too.

**Scope for now: the game is one difficulty 1 dungeon of 100 floors.**
First playtest goal: the first party to collect 10 Demon Lord's Tokens
wins (temporary).

**NEXT (designer, 2026-12-24): ENEMIES. Then the economy** - enemies come first
because they also dictate EXP, gold and loot.
- **Now:** the **Goblin**, **Goblin Mage**, **Skeleton**, **Skeleton Shielder** and the
  bosses **Goblin General** (floors 1-20) and **Skeleton Horseman** (6-20) are locked in, and
  so are **Goblin Scout**, **Skeleton Archer**, **Orc** and the boss **Orc Shaman** (10-20). **Next: floors 21-40.** More enemies for 1-20 are coming. The Goblin: **100 HP, 35 ATK, 15 PDEF, 15 MDEF at Area
  Level 1, +5% per Area Level** (confirmed 2026-12-25; `rpg/enemies.py`). **It's the
  benchmark for every other enemy.** Its rules are done: see "Enemies and spawns" and "Area
  Level" (monster numbers will scale with it).
- **Needed from the designer:** more enemies per floor range (name, PATK or MATK,
  speed, evasion, range, element, a skill), a boss pool, the unique floor-100
  boss (immune to Rana's Aquatic Primordial Launcher), HP / ATK / PDEF / MDEF per
  floor, then what each gives (EXP, gold, loot).
- Suggested, not confirmed: start with 5-8 enemies and 2-3 bosses for floors 1-20.
- **Simulations: use real values.** Item Level is only 1-5 on difficulty 1 (it is
  **not** the Level needed to equip); 395 Attribute Points at level 60. The MP
  test and the 2 squishy + 2 Guardian party test (2026-12-24) used wrong ones
  and the old Extra Attack: redo them before balancing from them.

The designer makes the PR; don't open one yourself.
**Playtest plan:** once every system is in, Claude runs a few full runs
(simulated). Expect a big balance patch after it (mod numbers, % Damage
half rolls, Extra Attack Extra Attack may be deleted...).
Class pattern: `rpg/classes.py` (`CLASSES["Axe Adept"] = ...`), tests in
`tests/test_rpg_classes.py`.

**Pointers - the mod system (things that are easy to forget):**
- **Where mods live:** `Modifier` in `rpg/equipment.py` - stat/attribute
  (`stat`), skill mod (`applies_to="innate_spell"`), effect mod (`effect`,
  names in `EFFECTS`). Each has a **mod level** (new = 1) and a **Mod
  Rarity** (N/R/E/L, U on Uniques; at most item rarity + 1). **+N = sum of
  mod levels + buff steps.** No duplicate mod on one item.
- **The pool:** `MOD_POOL` in `rpg/enhancement.py`. `PoolMod(mod, ranges,
  kinds, ...)`: ranges = {Mod Rarity: {item level: (low, high)}} (a missing
  rarity / level = can't roll there); kinds like `"weapon:staff"`,
  `"subweapon:orb"`, `"ring"`. Options: `roll_step` (HP/MP in 10s),
  `requires_stat` (+% PDEF needs a PDEF Inherent), `requires_element`
  (element spell mods), and the **Exceptional** improve rules: `improve`
  (fixed amounts at levels: `every_n_improve`, `growing_gap_improve`,
  `at_levels`), `improve_roll` + `improve_every` (half rolls), `fixed`
  (never improved; mod steps skip it). Helpers: `shifted_ranges`,
  `max_shifted_ranges`, `table`.
- **Rolling:** `roll_mod` = Mod Rarity first (`MOD_RARITY_WEIGHTS` by item
  rarity, DRAFT), then a mod that can have it, then the value (even odds).
  A normal mod's improvement = a new roll at its own rarity and item level.
- **Pool check:** every item kind can fill 6 different mods at every
  rarity and item level (fewest: orb 8, dagger 9, body armor 9).
- **Changed with mods (2026-12-17/18):** everyone can Block (90% base);
  gold bonuses are the party's, EXP bonuses personal (except Trials);
  Lucky Roll = drop rarity cascade; Armor Break / Shatter stacks come off
  at Cycle End (applying hit doesn't benefit; per hit); MP cost: flat then
  %, the cost left rounds up; heals: Healing Efficiency on the spell's %;
  Extra Attacks in a row capped at 25; Challenger raises rare Trial
  weights.
- **Mods vs damage pools** (see Damage): flat stat -> flat sum; +% stat ->
  stat % pool; "+% damage" -> % Damage pool; "+% skill / spell damage" ->
  skill damage boost; "Deals Double Damage" -> its own multiplier; new
  damage numbers -> a Bonus Damage tick; "% reduction" -> after defense,
  multiplicative. **Wording matters.** True damage is never buffed.
- **Still open in mods:** helmet / accessory special mods beyond what's in
  (designer: "for now" the list is done); keyword wording ("Armor Break
  20"); multiple implicits per item; items that guarantee or skew Mod
  Rarity. (The "keep the mod, reroll its value" idea is the Polishing Crystal.)
- **Unique items are fixed** (no enhancement, no reforge); their mods are
  special cases set aside ("base game first").
- **All enhancement numbers are placeholders** (buff ranges, costs, boots
  steps per Movement, mark/implicit buffs, reforge gold).
- **Bundles and Enhancement Crystals drop** (2026-12-26), gold too; the Mimics' and Daemian's special loot is in. Bundles and the party's
  60-slot Inventory exist (`rpg/loot.py`, economy chat 2026-12-18).
- **Stat order:** flats first (weapon ATK included), then one additive %
  pool per stat. Old notes saying "class perks before gear" are outdated.

**Base items chat (2026-12-18 to 12-21) - DONE. Read this first.**
- **282 base items** in `rpg/base_items.py` (`BASE_ITEMS`, grouped by
  slot): rings 51, amulets 30, marks 24, body armor 20, belts 18, gloves
  17, boots 16, helmets 15, pants 15, quivers 10, daggers 8, orbs 8, and
  **10 of each main weapon** (sword, spear, axe, staff, bow). Every slot
  covers Bundle levels 1-50 (playtest 1 = floors 1-100). 23 are
  Dungeon Reward Chest only (Level 70+; `DUNGEON_REWARD_CHEST_POOL`).
  The Items list (Decisions log) has a table
  per slot.
- **Rules built along the way** (details in the Decisions log): Inherent
  vs Implicit; inherent growth (20% of a roll per item level, rarity
  boost); **buff step = 12-15% of a re-roll of the base inherent range**
  (2026-12-20, replaced the flat numbers that broke by +10); negative
  inherents fixed; belts = 2 implicits, never buffed; boots Movement by
  item level; marks: tiers, Legendary +1 stack / Nimble +1 Movement, +1
  stack every 12 buffs, one stack's worth per buff, Nimble -5% downside
  per buff; Bundle slot weights; Area Level and Bundle level; the
  playtest 1 rule (61-69 drop as 60, 70+ in the Chest); staffs: Random
  element = no innate, own element = 1 innate, Element: All; Sama's Bow
  PATK/MATK deals both (2 full ticks).
- **New mechanics in battle:** Thorns, Finisher (+ threshold), Lord's
  Presence, Vengeance Parry, Immortality, Bloodthirst, Unmovable,
  Suppression, All-Equipping, Over-Limit, The World's Time, quiver
  elements (Wind splash 25%, Water crit knockback, Earth crit Stagger 2),
  Conduit and Conduit-Booster (per-character settings), Hero's Power
  (Fake), Explosive Attacks, Blood Sacrifice (setting), Black Flame,
  Tidal Wave, Boulder Crush.
- **Per-character settings picked before a run** (new; menus will need
  them): `Character.conduit_settings`, `blood_sacrifice`,
  `conduit_booster`, `save_launcher_mp` (keep MP for Rana's Aquatic Primordial
  Launcher).
- **Economy list (after enemies):** character / weapon / element mastery
  EXP and curves (rename Weapon / Element Mastery in code), gold, crystal
  drops and stack size, selling, the loot bonus (all done 2026-12-26), Crafting (the implicit
  crystal, done), Dungeon Reward Chest (done). Rank-ups (done).
- Fukuta's Holy Light Burst: no reminder needed, the designer looks at it with the playtest results (2026-12-26).

**Economy chat (2026-12-18) built:** Bundles and slot weights
(`rpg/loot.py`), the party's 60-slot Inventory and loot filter, the
Inherent / Implicit rework, Area Level and Bundle level, Soar in battle,
token thresholds 600 / 700. **Still open in the economy:** see the
Economy list above.

**Designer's priority list (updated 2026-12-24):**
1. **Enemies and bosses**
2. Economy (EXP, gold and loot rewards, rank-up cost and test, Block choice swap
   cost, EXP curve, using the loot bonus)
3. Later: the main game loop, menus, Advanced classes, Titles, Crafting,
   Consumables, Floor Trials for difficulty 3+
**Save/load for a whole game comes LAST**, once every system is in place -
don't keep bringing it up.

**Working with the designer:**
- **Keep reminding them of the glossary** - it's a big project; when a new
  term comes up or an old word is used, point to the agreed term (e.g.
  Weapon Mastery = arts level; Cycle vs Turn; Extra Attack Meter).
- Build what's described, confirm guesses in a short numbered list, record
  answers here. Numbers they give replace drafts; drafts are marked.
- They answer numbered questions by number; "yes"/"yep" confirms the
  guess as written.
- Commit and push after every confirmed change (branch above), messages
  end with the Co-Authored-By / Claude-Session lines.

**Temporary changes to undo later - the playtest 1 rule** (2026-12-20,
`base_items._apply_playtest_1_rule`, applied to every base automatically):
bases of **Level 61-69 drop as if Level 60** (only for Bundles; equipping
still needs the real Level); bases of **Level 70+ never come from
Bundles and go into the Dungeon Reward Chest** pool. Exception: Demon
Lord's Ring(Replica) is bought with a token. Remove once Area Levels go
higher.

**Open questions waiting on the designer** (see the sections below too):

the "how hard" `THREAT_WEIGHTS` for the Trial tiebreak; gear that lowers
Trial weights; dungeon clear reward; enemy numbers per template; more
enemies, bosses and the unique floor-100 boss.

**Testing aid (not in the repo):** a random-battle fuzzer was used to check
the battle loop (no shared tiles, HP/MP in bounds, no crash). Rebuild one
if big battle changes land: random parties of mixed weapons/strategies vs
2-8 random Enemies (no crit stats - enemies can't crit), run `Battle.run()`
a few hundred times and assert the invariants.

**Gotchas found while building:**
- Extra Attacks don't fill the Extra Attack Meter (else 10+ Extra Attack
  chained forever). One attack can fill it several times (20 = 2).
- Unit tests that need a staff must give it an `element` (an
  `innate_spell` is optional since 2026-12-21).
- Heavy Hitter is recounted after class perks in `Character.stats`.
- PATK / MATK in `Character.stats` already hold the weapon's ATK. Tests
  that pass raw stat dicts to `hit_damage` must put the weapon ATK in
  them; `weapon` there only brings its effects. A Follow Up hit uses
  `Unit.stats(dagger)` (the dagger's ATK instead of the main weapon's).
- A hit is ticks: `hit_ticks` -> [main, Bonus Damage...]; `hit_damage` /
  `hit_amount` give the total.
- Class % perks: every +% of a stat adds up into one pool (all classes,
  gear, battle effects), then multiplies once; flat perks are points.
- When editing files with scripted replacements, assert each target text
  occurs exactly once (an empty match once mangled a test file).

**Other topics:**
- **Modifiers** - 55 mods done; still open: keyword wording ("Armor
  Break 20"), more helmet / accessory specials later.
- Later: the main game loop (4 parties, turns, dungeon list, leaderboard,
  the token race), then JSON save/load for a whole game.

---

## Locked on dungeon enter (CHECK THIS FOR EVERY NEW MECHANIC)

Designer, 2026-12-22: these are worked out **once, on dungeon enter**, and only
read after that, because nothing can change them during a run **today**. That
could change. **Before building any new skill, perk, item, trial or event, ask:
can it change something in this table while in a dungeon?**

| Locked | Comes from | Would be broken by, for example | Code |
|---|---|---|---|
| Stat sheet (before buffs) | attributes, gear, class, rank | spending Attribute Points or swapping gear mid-run (Stormwinds' Movement, EVA and MAX EVA and Summon Ocean's Movement and Earth Wall's PDEF / MDEF go on top: `Unit.stats`) | `sheet` |
| Cleave (gear + class) | sword, mods, amulet, Sword perks | a skill or trial that gives Cleave | `cleave` |
| Barrage gain / cap / save | bow, quiver, mods, Bow perks | a skill that raises the Barrage cap (bow buffs, what Extra Attack gives and Optika's Divine Barrage go on top: `Unit.barrage_stats`) | `barrage` |
| Gear effects (implicits) | every equipped item | an item broken, disabled or upgraded mid-run | `implicit_total` |
| Focused Slash cap | Sword perks | a buff that raises it | `focused_slash_cap` |
| Has the Backstab perk | class, rank | a skill that lends Backstab | `class_flag` |
| Class and active perks | class, rank, weapon, staff element | ranking up, or changing weapon or element mid-run | `class_info`, `active_perks` |
| Usable skill list | Weapon Mastery, class, gear | anything that grants or blocks a skill | `ready_skills` |
| Bow type (P / M / both) and Barrage Gain inside bow skills | the bow, Barrage gear | a skill that changes the bow's damage type or Barrage Gain mid-run | `leveled_skill` (`Skill.for_bow`) |
| Enhancement Levels inside Double Strike and Cross Combo | both weapons' +N, read **once, on dungeon enter** | **no enhancing inside a dungeon** (confirmed 2026-12-24): the town / shop screens must refuse it when they're built | `weapon_enhancements` (`Character._enhanced`) |
| Skill Levels | uses | nothing: a level up already refreshes that skill | `leveled_skill` |
| Skill MP costs | skill, level, MP cost stats | a buff that lowers MP costs | `skill_mp_cost` |

**If the answer is yes, pick one:**
1. **A temporary buff or debuff** (a few Cycles): add it on top in battle and
   leave the locked value alone. Holy Sword's +3 Cleave does this
   (`Battle.unit_cleave`); stat buffs do it in `Unit.stats`.
2. **A real change to the character** for the rest of the run: call
   `Character.open_sheet()` right after it, which works everything out again.
   A Mastery level up does this (`mastery_level_up`).

Then update this table. A new locked value (`@dungeon_fact` in
`rpg/character.py`) must be listed here, or a test fails
(`tests/test_rpg_stat_cache.py`).

## Glossary (agreed terms - use these words)

Confirmed 2026-12-16. Code names follow these where it matters
(`ExtraAttackMeter`, `attack_range`, `BASIC_ATTACK`, `innate_spell`,
`poison`, `initiative`, `CRIT_STAGGER`, `DAMAGE_ON_EVASION`,
`Skill.is_self`, `ROW_NAMES`). Stats keep their long code names
(`physical_damage` = PATK...).

- **Weapon Mastery** - the level and exp bar of an **arts type** (Axe
  Arts, Sword Arts...). **Weapon Mastery EXP** fills it.
  (Code still says `arts_levels` / `arts_level`.)
- **Element Mastery** (2026-12-20) - the same for magic: each element has
  its own, named for it (**Fire Mastery**, Wind Mastery...); "Element
  Mastery" means all of them. Holy Magic (healing): Holy Mastery.
  The full rules come with the character & weapon exp talk, after the
  base items. (Code still treats them as arts levels.)
- **Character Level / Character EXP** - the character's own level and exp.
- **Class** - picked at the start (a **beginner class**); has **Perks**
  (named upsides, sometimes downsides). **Rank** - a class's rank, 1 to 5.
  **Intermediate class** - needs its prerequisite class at rank 5.
- **Dual-Wield** - a second main weapon in the subweapon slot (Novice
  Duelist). **Dual Wield skills** - skills only usable while dual
  wielding; each counts as **2 different attacks** (strikes).
- **Backstab** - a **Basic Attack** done from the **row right behind** an
  enemy (or in Stealth): +300% PATK as Bonus Damage (Thief). Assassinate
  checks for Backstab position too. **Stealth** - a status: +50 EVA,
  and the next attack always counts as a Backstab (Assassin).
- **Class skill** - a skill unlocked by a class perk (Double Strike,
  Cross Combo, Parry). **Parry Stance** - Parry's stance until your next
  Turn Start.
- **Party** - a player's team of 4 characters. Each of the (up to) 4
  competitors has one party.
- **Cycle** - the whole party takes its turns, then the whole enemy side
  (or the other way round, by initiative).
- **Turn** - one character's (or enemy's) own turn inside a Cycle.
- **Turn Start / Turn End** - keywords for "at the start / end of this
  unit's turn" (Burn and Poison tick at Turn Start; marks update at Turn
  End). **Cycle Start / Cycle End** may become keywords too (noted only).
- **Low HP** - **40% of max HP or less.** A keyword: strategies and many
  modifiers check it.
- **Aggro** - a forced taunt: the enemy must **move toward and attack the
  user** on its next turn. Lasts **1 turn** unless something adds to it.
  **Aggro skill** - a skill that applies Aggro (Taunt, Provoking Cry).
- **Block** - a hit that lands can be **Blocked** on a **Block Chance**
  roll (no hard cap); a Block takes **Block Damage Reduction** % off the
  damage (base 90%, hard cap 95%). **Everyone can Block** (2026-12-17):
  everyone has the 90% base, Block Chance starts at 0; Blocker / Defender
  get a massive chance. Block mods add to both.
- **Attack** - the action of attacking something. Three kinds:
  - **Basic Attack** - costs nothing, deals 100% PATK to the target,
    range from the weapon. **Bolt is a Basic Attack** (the staff's;
    110% MATK, works like a spell).
  - **Skills** - **Weapon Arts** and **Spells**. Cost MP.
  - **Special Attacks** - **Follow Up** and **Barrage**, and anything
    that sounds similar later.
- **Extra Attack** - the stat (points into the meter). **Extra Attack
  Meter** - the meter it fills; **only Basic Attacks fill it.** Special
  Attacks only count if they say so (case by case: Follow Up fills it at
  half rate). **Skill Extra Attack** (stat, 2026-12-21) - the exception:
  every skill use, an Extra Attack's skill too, adds this to the meter
  (the plain Extra Attack stat still never fills it on a skill). Expect
  it on spears only. Puncture has its own (2 at level 20), added to the
  stat. (`skill_extra_attack`) An Extra Attack (the action) is **a bonus action to attack
  once more** - not a turn.
- **Levels:** **Character Level**; **Skill Level** (each skill's own
  level, 2026-12-21; not the Mastery level that unlocks it);
  marks have a **Grade** (I, II, III); items have an **Enhancement
  Level** (+N).
- **Stacks** - every status has its own stacking rules; to be settled
  in the modifiers discussion.
- **Stagger** - reduces a target's movement on its next turn (crits,
  earth spells). **Stagger N** = N less movement.
- **Stun** - a status effect that **skips the target's turn entirely
  for X turns** (usually 1; set by the skill or effect).
  **Stun immunity (2026-12-21):** after a unit's stunned turn, it **can't
  be stunned during the next Cycle** - no perma stuns. A Stun on a unit
  that's already stunned does nothing (**no stacking**, confirmed). **Some bosses (not
  all) are stun immune** (`Enemy(stun_immune=True)`). Lord's Presence
  only picks enemies that can be stunned. Code: `Battle.can_stun` /
  `Battle.stun`, `Unit.stun_free_from`.
- **Range** - how far an attack hits. Always "range", never "reach".
- **Attributes** - STR, INT, DEX, VIT, AGI, LUK. **Attribute Points**:
  100 to start, 5 per level up (maybe other sources later). Attributes
  produce **stats**.
- **PATK** = Physical Damage, **MATK** = Magical Damage. **PDEF / MDEF**
  reduce them. Every Basic Attack deals PATK - **except Bolt** (MATK).
- **True Damage** - exact damage, can't be reduced.
- **Bonus Damage** - added damage, **after everything, before defense**.
  Elf Queen's Bow: 100% PATK added as MATK (150 PATK -> N + 150 MATK).
  Heavy Hitter works the same way.
- **Damage over Time (DoT):** **Poison** - true damage, not pooled, one
  tick per hit (Mythril Dagger; formerly "delayed damage"). **Burn** -
  20% of the pooled fire damage, fire only, magical (MDEF reduces it).
  **Bleed** (2026-12-21) - Burn's physical twin: its own pool, PDEF
  reduces it (Spear Throw).
- **CRIT** (Critical Rate) - crit chance. **CRIT DMG** (Critical Damage)
  - a **direct multiplier** on the hit's damage. A crit has **Stagger 1** (base; mods may
  raise it later).
- **EVA** (Evasion Chance) - chance to avoid a hit. **MAX EVA** (Evasion
  Cap) - 50% base, **hard cap 95%**. No accuracy stat. An evaded hit
  deals **0 damage** (a variable - mods may change it later).
- **Knockback** - moves the target in a direction from an attack (the
  origin isn't always the caster). Units and the edge block it.
- **AOE** (Area of Effect). **Self** - anything tied to the caster's
  position (Push, Gust). Without "Self" it's chosen within the caster's
  range, or the range the attack names.
- **Debuffs** - Stun, Poison, Burn, **Stagger** and other harmful status
  effects.
  **Buffs** are separate. Both **last the whole battle unless they say
  otherwise.** The ones that do: **until Cycle End** - Armor Break, Shatter,
  Unarmored, Barrierless, Disoriented, Slowness; **until the target's next
  turn** - Stun, Stagger, Poison, Burn, Bleed; Holy Sword State counts
  Cycles.
- **CC** (crowd control) - **Stun, Knockback, Stagger.** Nothing else
  planned.
- **Weapon Speciality** - a weapon type's own mechanic (Cleave, Long
  Range, Heavy Hitter, Barrage, Innate Spell).
- **Mod = Modifier** (same thing). **Keyword** - a named mod: "Attack
  reduces the target's PDEF by x" = **Armor Break x**. (Details:
  modifiers session.)
- **Enhancement** - improving an item one step at a time; the **+N** in
  its name is its enhancement level (max +50). ("Enchantment" = the same
  thing.) A step is a **Buff** (the item's own base stat) or a **Mod**
  step (a random mod).
- **Item Level** - hidden item stat: floor section (1-20 = 1 ... 81-100 =
  5) x dungeon difficulty. Sets buff ranges and the mod pool.
- **Base Damage** - PATK or MATK after flats and the % pool (weapon ATK
  included); what a Basic Attack deals before boosts and defense.
- **% Damage pool** - every "+% damage" adds up into one multiplier
  (separate from % PATK). **Skill damage boost** - "+% skill/spell damage",
  adds up, skills only. **Bonus Damage tick** - Heavy Hitter, Backstab,
  Elven: a separate number in the same hit.
- **Inherent** (2026-12-18) - the stat **a slot type** has (weapon
  PATK/MATK, armor PDEF/MDEF, boots Movement, amulet attribute...). **Buff
  steps raise the Inherent.** (Replaces "weapon ATK" / "the item's own
  defense".)
- **Implicit** (redefined 2026-12-18) - the stat **the base item type
  adds**, separate from the Inherent (an armor with EVA, boots with Extra
  Attack). One per item; not raised by enhancement (a planned crystal).
- **Global** (2026-12-19) - marks a +% stat that applies to the
  **character's** total (Plate Armor: +3-4% PDEF (Global)). Without
  "Global", +% PDEF / +% MDEF **mods** buff only that item's inherent.
- **Mod Rarity** - a mod's own rarity (N, R, E, L), at most one step above
  the item's rarity. Sets the mod's roll range. Unique items' mods are U.
- **Exceptional Mod** - a mod that improves its own way when upgraded
  (every other mod adds a new roll of its range).
- **Mod Pool** - the mods that can roll on an item, set by its Item Level,
  rarity and kind.
- **Mod Level** - internal level of one mod (new = 1, +1 per improvement).
- **Enhancement Crystal** - loot; paid with gold for every step.
  **Reforging Crystal** - rare; swaps one mod for another random one.
  **Removal / Transcendence / Upgrade / Polishing Crystal** - see Reforge under Enhancement.
- **Rarity** - Normal, Rare, Epic, Legendary, Unique. **Unique** - no
  duplicates, **only rare loot, never starting gear** ("Rare Special" is
  merged into Unique).
- **Dungeon Reward Chest** (2026-12-20) - the final reward for clearing
  floor 100 (the dungeon's special clear reward). **Three chests, the
  party picks one, and each shows what's inside** (designer, 2026-12-26;
  in the game: `loot.roll_chests`, `DungeonRun.pick_chest`): 1. always one of the 23 items; 2. always a currency
  reward: gold or one of the crystals; 3. random, one of those two types.
  **Currency amounts:** 50,000 gold, or 50 Enhancement, 20 Upgrade, 15
  Removal, 8 Reforging, 5 Polishing, 5 Altering or 1 Transcendence Crystal(s)
  (`loot.CHEST_CURRENCY`). *Assumed:* the 8 at even odds, the third chest
  50/50, gold bonuses don't raise its gold, the exact item is shown.
  **The item's rarity follows floor 100's drop chances** (20 / 40 / 30 /
  10%), Lucky Roll included. Playtest 1 pool (`base_items.DUNGEON_REWARD_CHEST_POOL`,
  built by the playtest 1 rule): **every base of Level 70+** except the
  Demon Lord's Ring(Replica) - 23 items.
- **Innate Spell** - the spell a staff or tome comes with (Gale,
  Volcano). Always a spell; can be outside the normal spell pool.
- **Arts** - all weapon skills (Axe Arts...). **Spells = Magic**
  (interchangeable): Wind Spells / Wind Magic, Healing Spells.
- **Unit** - anything on the battlefield. **Character** - a specific
  unit. **Enemy** - the other side. **Ally** - the party's side.
- **Movement** - the stat (not "movement speed").
- **Initiative** - pooled per side. "Party Initiative" is the old word:
  just **Initiative** now.
- **Rows** (1-5, top to bottom): **Top, Top Middle, Middle, Bottom
  Middle, Bottom.** Enemies start on Top Middle, allies on Bottom Middle.
- **Dungeon** (the place) -> **Run** (one trip in, until a **Wipe**) ->
  **Floor** (4 battles + a **Boss Room**) -> **Battle**.
- **Reward Counting** - whether a battle counts for exp, gold and loot.
  Party wins: yes. Party wipe: no. Both sides wiped at once: yes, but the
  party is wiped, so the run ends.
- **Strategy** - the behaviour picked per character. **Heat-seeking** -
  the default enemy strategy (enemies' Aggressive).

## Decisions log (confirmed rules)

### The game
- 4 rival **parties**: **1-4 players, AI rivals fill the other seats** (designer, 2026-12-26; was up to 2 human), each with its own
  party of 4 characters. Leaderboard. Shared map.
- Main loop: the party whose turn it is picks a dungeon from the list,
  crawls until wiped, then respawns.
- **The loop is built (2026-12-26, `rpg/game.py`, no menus yet):** a **round** is one turn per party, always in the same
  order. A **turn** is prep, then one run until wipe or clear; then the party respawns and the next one goes. **Every
  party gets the same number of runs (designer, 2026-12-26):** the race is checked when a round ends. With 10+ tokens the
  most tokens wins; a tie for the most plays another round until one party is ahead (more Trials = more tokens per
  clear). *Assumed:* every party plays the extra rounds, not only the tied ones. The dungeon list has one entry for now ("Dungeon 1", a placeholder name).
  *Assumed:* the turn order is the order the parties were created in (it barely matters); leaderboard ties go to the deepest floor, then to who got there in fewer runs; floor 100's
  chest has to be picked before that party's next run; the token ring is Normal, +0, Item Level 5. A party that can't
  enter (gear it can't use) keeps its turn. Menus, AI and tests all use `Game.start_run` / `end_turn` / `take_turn`.
- **Stuck on floor 1 (designer, 2026-12-26):** a party whose runs end on floor 1 more than 5 times in a row gets 1 Rare
  Bundle, 1 Normal Bundle and 1,000 gold (`Party.help_if_stuck`): a way out of a too fragile first build, whose dead
  characters earn no EXP. **Only once a race** (designer). *Assumed:* AI rivals too; after the 6th such run.
- **The menus (2026-12-26, `rpg/menus.py`, run `play.py`):** text menus for 1-4 players on one computer. They hold no
  rules: they ask, call the rules and print any refusal. A run prints one line per floor (boss, HP, loot, level ups,
  Trial taken), then the last battle's highlights. *Assumed:* the **first 100 points can be redone** until the player
  confirms, and the starting weapon has to be usable (points are final after that, and there's nothing else to wear yet).
- **AI rivals (2026-12-26, `rpg/rivals.py`):** they fill every seat without a player, with the same bag, prices, drops and
  rolls (no cheating: they weigh options on copies with their own dice). 4 line-ups, 3 at most in one race: Tank /
  Axeman / Swordsman / Cleric, Tank / Axeman / Mage / Cleric, Axeman / All-Rounder / Archer / Cleric, and 2 Axemen / Mage /
  Cleric. Every step (gear, mods, enhancing, crystals) goes where one score of damage and staying alive says it adds most.
  - **Always full strength, no difficulty setting** (designer, 2026-12-26).
  - **Trials: none.** Climbing without them reached floor 60 in 30-34 runs, one in three 44-61, one every floor not within
    49-63 runs. **0 of 7 tries at 2 tokens** cleared at level ~70. They only gamble on 2+ tokens when a safe clear would
    lose the race anyway.
  - **Whole race (one race per line-up, so rough):** 10 tokens in 99 runs (Axeman + Mage) and 76 (2 Axemen + Mage); first
    clear at run 77 / 64. The earlier test script took 136 at best. Left out for being slow: 2 Mages, 2 Archers.
- **Menus (designer, 2026-12-26): no scrolling.** Each screen replaces the last, long lists come in pages, short options
  share lines, the bag opens as a summary. Fine as they are: no sorted bag, no upgrade hints, no stats in item lists,
  fights aren't shown. **Trials stay on for a new party** (easiest one offered).
  - **Locking items (designer, 2026-12-26):** a locked item can't be sold or broken down and isn't in those lists, so
    "all" is safe. Lock or unlock from the bag or the item's own screen; it stays locked when worn, and in the save.
  - **Sorting the bag (designer, 2026-12-26; replaces "no sorted bag" above):** by rarity, by equip level, or by type
    (the slot; for main and sub weapons the type of weapon). A setting per party (`Party.bag_sort`), kept in the save and
    used by every list of the bag. Each goes both ways, e.g. lowest level first,
    and a second one can be picked for what's equal (lowest level first, then main weapons first). *Assumed:* off at first; items, then Bundles, then crystals.
  - **Planned, not built (designer, 2026-12-26, playtest 1): better bulk selling and breaking down.** First choose by gear
    requirement (e.g. only INT gear), then pick from that list. Now both show the whole bag
    (`menus.choose_many`). Claude's `sell` / `break` can only
    narrow by rarity and level, so they need the same filter. *Still to decide:* where gear that needs two attributes
    (Ianium Plate: STR and INT, daggers: STR/DEX) or none (amulets, rings) is listed.
- **Prep before entering is the whole game.** Combat is auto-battle.
  Stats and gearing are the core.
- Everything is saved in a JSON file; save and load are required.
- A Claude handover system (like the designer's previous project) is
  planned; design later.

### Base rules (`rpg/constants.py`)
- Level cap **100** for now. **The true final character level is probably
  250** (designer, 2026-12-26; to be fully decided later).
- **Exp counts right away** (changed 2026-12-21; it used to be held
  until the run ended): each counting battle's exp goes to every member
  **still alive** at once, levels included. **The dead get no exp,
  ever** (surviving is the point). A level up only gives 5 Attribute Points, and
  **they can't be spent inside a dungeon** (`Character.in_dungeon`). The
  idea may change. Extra exp at the cap is discarded. **Everything counts
  right away** now (skill uses too).
- Each battle has at most **8 enemies** (2x party size).
- Attributes: **STR, INT, DEX, VIT, AGI, LUK**.
- Weapon types: **sword, spear, axe, staff, bow, tome**.
- Equipment slots: weapon, subweapon, helmet, body armor, gloves, boots,
  belt, pants, **2 rings**, amulet.
- Attribute Points: **100 at character creation, 5 per level up.**
  Most power comes from gear, not points.

### Attributes -> stats (`rpg/attributes.py`)
"Attributes" are what you put points into; "stats" are what they produce.
**Threshold system:** an effect gives its amount for every *full* block of
points. "5 HP per 5 STR" means 4 STR = 0 HP, 5 STR = 5 HP.

| Attribute | Gives |
|---|---|
| STR | 1 phys damage per 1 · 1 phys defense per 2 · 5 HP per 5 |
| INT | 1 mag damage per 1 · 1 mag defense per 2 · 4 MP per 1 |
| DEX | bows: 2 phys & 2 mag damage per 1 · other weapons: 1 & 1 per 5 · **1 extra attack per 50** · 2% crit damage per 5 |
| VIT | 2 HP per 1 · 1 phys defense per 1 · 1 mag defense per 4 |
| AGI | 1% evasion per 10 · **1 extra attack per 50** · 1 Initiative per 20 · 1% evasion cap per 50 |
| LUK | 1% crit rate per 20 · 1% exp & gold gain per 10 (one combined stat) · 1% lucky roll (equipment) per 100 |

- **Extra Attack from attributes was cut to about a tenth** (designer, 2026-12-24, **locked
  in: 1 per 50 for both AGI and DEX**; it was 1 per 5 AGI and 1 per 10 DEX). Skills are built for about **30 Extra Attack max late
  game, maybe 40 on spears** - gear and mods give most of it.
- **Main attribute for requirements:** STR = equipment weight,
  INT = equipment complexity, DEX = weapon handling.
- Healing is based on magical damage (MATK; e.g. Heal: 5% of the target's Max HP + 20 + 8% MATK).
- **Base stats:** 100 HP, **20 MP** (designer, 2026-12-26, was 0: enough for one early skill without INT; characters only), 5 phys defense, 5 mag defense,
  1 attack per turn, movement 4, evasion cap 50%, **1 Initiative** (2026-12-25, was
  0; characters only, an enemy's comes from its speed). Everything else 0.
- **Evasion cap:** base 50%, going higher is a premium. **Hard cap 95%,
  can never be bypassed by any means.** Battle EVA (Stealth, Quickening) is
  capped by MAX EVA too (a bug let Stealth pass it; fixed 2026-12-22).
- **Crit damage base is 0.** That's fine: weapon-related stats have crit
  synergies that don't deal extra damage.
- Percent stats are whole numbers (crit_rate 3 = 3%).
- **Extra Attack Meter:** attacks per turn and extra attack are separate.
  **An Extra Attack doesn't fill the Extra Attack Meter** by itself (2026-12-16), so
  a full meter can't chain into endless Extra Attacks. **One attack can
  fill it several times:** 20 Extra Attack = 2 Extra Attacks per attack,
  200 = 20.
  Every **Basic Attack** (Bolt included) adds your Extra Attack stat to a
  bar of size 10; each time it fills you get **an Extra Attack right away**
  (a bonus action). 100 AGI = 2 per attack -> the 5th attack fills it.
  **Exceptions:** Skill Extra Attack (skills), Extra Attack Extra Attack
  (spears), Follow Up (half rate). Gear gives
  Extra Attack points, not whole attacks per turn - **one exception:** the
  Number 1 Belt's +1 Attacks per turn.
- **Initiative:** a simple number check deciding whether the party
  or the enemy acts first: each side adds up its members' Initiative (see
  Combat).
- **Defense never goes below 0.** 0 defense = full damage taken.

**Stat order (confirmed 2026-12-17, replaced the same day):** every flat
source first (attributes, gear attributes -> stats, class flat perks,
gear implicits and mods, marks, weapon ATK), then every +% of a stat
added up and applied once (see Damage). Axe rules (attacks over the cap
-> Extra Attack, Heavy Hitter) are counted last, so gear Extra Attack
feeds Heavy Hitter.

### Requirements (`rpg/equipment.py`)
- Each item can require **STR, INT and/or DEX** as **raw values**, checked
  **per item** (requirement 40 = you need 40).
- **Checked at the dungeon door, not when equipping.** A mage can wear full
  plate; they just can't enter. One member failing blocks the **whole
  party**. The player can leave that member home.
- **Attribute bonuses from gear count** toward requirements.
- **Which attributes an item asks for is set per base item** (any of STR /
  INT / DEX; the early per-weapon split was dropped 2026-12-18).
- Most daggers ask for one value, "20 STR or DEX" - the character's higher
  one counts. (Writing "45 STR, 45 DEX" means the same thing: 45 STR or
  DEX.) Some ask for STR or DEX alone.
- Base items also need a **Character Level** (see Base items).
- Marks: **never** have attribute requirements (their drawback is the cost),
  only a Level.
- Orbs: INT (decently high), DEX allowed too.

### Battlefield (`rpg/battlefield.py`)
```
1 2 3 4 5 6 7 8   enemy back row
1 2 3 4 5 6 7 8   enemy starting tiles
1 2 3 4 5 6 7 8   empty middle row
1 2 3 4 5 6 7 8   party starting tiles
1 2 3 4 5 6 7 8   party back row
```
- **5 rows of 8** (changed 2026-12-16 from 3: a back row was added behind
  each side). **Both sides still start on their starting rows**; the
  middle row and the back rows start empty. **The back rows are just
  room to move** (useful for kiting).
- Base movement 4 (changed by gear, classes and marks).
- **Range is relative to the attacker.** You usually move up to attack,
  unless an enemy got initiative and moved to you first.
- Enemies move like characters (Movement by speed, see Enemies).

**In every direction since 2026-12-24** (units turn around): read "ahead" as
any of the 4 directions.

| Weapon | Columns to each side | Rows ahead |
|---|---|---|
| Sword, axe, unarmed (melee) | 0 | 1 |
| Spear (Long Range) | 1 | 1 |
| Staff | 1 | 2 |
| Bow | 2 | 2 (from the start row at col 5: hits enemies 3-7, no move needed) |
| Tome | its own | its own |

### Weapons (`rpg/weapon_mechanics.py`, `rpg/attributes.py`)
- **Sword - Cleave.** Ring AOE on the **basic attack only** (not skills).
  Hitting 5: cleave 1 = lower-HP of 4/6; cleave 2 = 4 and 6;
  cleave 3 = 4, 6 + lower-HP of 3/7; cleave 4 = 3, 4, 6, 7. No hard cap. Dead/empty tiles aren't hit and cleave doesn't skip
  past them; at the edge the missing side is lost; HP ties pick the left.
  **Cleave is an AOE** (a ring-shaped one): **each target gets its own
  damage calculation** like AOE spells (own crit roll, defense, debuffs) -
  changed 2026-12-17, it used to copy the main target's damage. Side
  targets still can't evade it.
- **Spear - Long Range.** Also hits diagonally. "Not that good on paper,
  but very funny once built" - the weapon with the most planned extra
  attack. Diagonal-block spear spam is expected to be fun.
  **Built in: 1 Extra Attack Extra Attack** (2026-12-20): every spear's
  Extra Attacks add 1 to the Extra Attack Meter, so it can spam more. The
  Extra Attack Extra Attack mod still exists and adds on top.
- **Axe - Heavy Hitter.** The "unga bunga" big-hit weapon. Attacks per turn
  hard-capped at 1; **no Extra Attack Meter**. Every extra attack point
  becomes bonus damage: **extra attack x STR** (rounded down; it was x 0.5 until
  2026-12-24, when attributes stopped giving much Extra Attack). **The 1x is a
  balance lever** the designer will keep changing: `HEAVY_HITTER_STR_RATIO`
  (`rpg/attributes.py`; the tests follow it). Applies to skills too, each skill
  with its own multiplier. Always physical, added before defense.
- **Bow - Barrage.** "The true bossing weapon." Single target basic attack.
  - Stacks = hits per basic attack. First attack on a target = 1.
  - **Gain** (base 1): stacks added per further attack on the same target.
  - **Cap** (base 2): max stacks. e.g. gain 2, cap 10: 1, 3, 5, 7, 9, 10...
  - **Save** (base 0): stacks kept when switching targets (first attack on
    the new target then adds 1). Save 1 + cap 2 = always 2 once built.
    Higher caps need more save.
  - Only switching targets breaks it. A skill on the same target keeps
    stacks but never adds (except Skill Barrage).
  - ~~The Extra Attack Meter multiplies~~ **Bows have no Extra Attack Meter**
    (designer, 2026-12-24), like axes: one action per turn, never an Extra
    Attack; +1 Attacks per turn (Number 1 Belt) counts as 10 Extra Attack, as
    for axes. Extra Attack raises the Barrage instead: **+1 Cap per 5, +1 Gain
    per 10, +1 Save per 15**. Buffed Extra Attack counts. "Max Barrage Gain"
    still limits it. Optika's Divine Barrage triples the bow's own Cap only;
    this is added after. (`weapon_mechanics.extra_attack_barrage`,
    `Unit.barrage_stats`.) **Why:** bows cleared a solo 10-floor test 2.6x
    faster than the next weapon, as every Extra Attack fired the whole Barrage
    again. Now 431 / 430 Cycles at Mastery 10 / 15 (sword 403 / 320, staffs
    about 480 / 450, spear 669 / 415, axe 501 / 558; before: 157 / 122).
    *Watch:* Aimed Shot, which multiplies stacks, Save and Gain.
- **Staff - Innate Spell.** ~~Every staff has~~ **A staff may have**
  (2026-12-21: "not all staffs have an innate", to avoid making too many
  spells) a skill you get by equipping it.
  Every staff's basic attack is the skill **Bolt**.
- **Tome - Unique.** **Tomes mimic another weapon type, and are always
  Unique.** Its own special category: usually a unique skill or two and
  stats unique to it; it can override its mimicked range or damage type.
  Like every Unique: can't start with one, only found as rare loot. **Subweapon tomes mimic a subweapon type** - dagger, quiver or orb
  (**no mark tomes**) - and get its things: a dagger-tome has Follow Up, a
  quiver-tome needs a bow and gives arrows/barrage bonuses/an element, an
  orb-tome gives MP.

### Subweapons
- **Dagger - Follow Up.** The pick for an extra attack on a melee weapon.
  After an attack - **a basic attack or a skill** (not a ranged skill like
  Spear Throw) - on an enemy **right
  beside you (any side: up, down, left, right)**, the dagger attacks once
  more. **Any main weapon except a staff or a tome** (unarmed counts; bows
  and - since 2026-12-16 - spears too). **Once per turn** unless
  something says otherwise.
  Fills the Extra Attack Meter at **half rate** (it says so - Special
  Attacks only count when they say they do), never doubled by it. Axes
  (no meter) just get the extra damage - though axes usually want marks.
- **Quiver - Arrows.** Bow only (can't equip without a bow; if the bow is
  swapped out, the door blocks). Arrows buff all attacks including skills
  with whatever the quiver gives (e.g. fire damage). The best quivers give
  barrage bonuses. "Simplest one."
- **Mark** - physical enhancement; the alternative to daggers for melee.
  Powerful but specific. Base stack cap 5.
  - **Aggression:** physical damage + defense. +1 stack per turn you end
    next to an enemy (8 surrounding tiles). Not next to an enemy = reset,
    unless the enemy was killed and is gone. Axes want this most.
  - **Turtle:** physical + magical defense. +1 stack per turn you don't move
    by choice; any chosen move fully resets. Knockback doesn't count.
  - **Nimble:** extra movement, costs a lot of defense.
  - **Stacking bonus grows:** a mark giving 5 at 5 stacks =
    5x1 + 5x2 + 5x3 + 5x4 + 5x5 = 75. Higher caps continue (5x6...).
- **Orb** - tons of MP and some magical defense as its base stats. The main
  MP source in the game; the cost is the subweapon slot. INT requirement.
  **Its modifiers can be anything** - only the base stats are limited.

### Items (`rpg/equipment.py`, `rpg/catalog.py`)
- **Base items: Inherent + Implicit (economy chat 2026-12-18; BUILT in
  `rpg/equipment.py`: `inherent=`, `implicits=`, `total_inherent()`,
  `INHERENT_STATS`; `Weapon.inherent_stat`).** Every item has **two lines at the top**:
  - **Inherent stat** - what the item is; **the one enhancement buffs**:
    - sword / axe / spear: **PATK**; staff: **MATK**; **bow: PATK or
      MATK** (some bows are magical - a class for magically attuned
      archers is planned; **a magical bow shoots normally but deals
      magical damage**, `damage_type="magical"`). Replaces "weapon ATK"
      and settles where it lands. **A quiver adds to whichever its bow
      uses.**
      **Bow Arts deal the equipped bow's damage type** (magical bow ->
      magical; `skills.skill_damage_type`). Physical-only and magical-only
      Bow Arts are planned; **unstated = both**.
      **"Bow Attack"** (term, 2026-12-22) - how bow skills are written:
      "Deal 110% Bow Attack" = 110% PATK or MATK, whichever the equipped bow
      gives. Bows are tagged **P** (Wooden, Junassi, Disanium, Vantanium,
      Fortima Alloy Shooter), **M** (Silverbark, Black Hail, Bardainn's,
      Star Shooter) or **P/M** (Sama's Bow). (Code: `Weapon.attack_tag`.)
      **On Sama's Bow, Bow Attack deals both** (confirmed): the full % as a
      PATK hit vs PDEF and again as a MATK hit vs MDEF, like its Basic
      Attacks (one evasion and crit roll).
      **"DEF"** in a bow skill (confirmed with Aimed Shot) = the defense that
      bow hits: Armor Break / PDEF on P, Shatter / MDEF on M, both on P/M;
      "PDEF" = PDEF only. "Bleed/Burn" works the same way.
    - armor: **PDEF, MDEF or both** (3 types; hybrid is weaker on each but
      has both - specialize or go hybrid; a hybrid can roll both % mods,
      but that's 2 mods to invest in).
    - boots: **Movement**. Amulet: **one of the 6 attributes** (or ALL
      Attributes). **Belt: no fixed inherent** (changed 2026-12-20 - "it's
      fun"): **a belt effectively has 2 implicits** (2026-12-20: "easier to
      think about"). Its first line can be any stats, attributes or effects,
      **several allowed** (e.g. Witch Doctor's "+10-15 INT/DEX" gives both).
      **A belt's inherent can't be enhanced**
      (2026-12-20): belts take **mod steps only**, like rings - otherwise
      every belt would need its own buff rule. The +% PDEF / MDEF mods roll
      only on a PDEF / MDEF belt. **Rings: no inherent** - pure mod carriers (2 ring
      slots).
    - marks: max stacks (Aggression / Turtle), or Nimble's Movement and
      defense reduction.
    - subweapons as before: dagger ATK, quiver ATK to the bow, orb MP and
      MDEF.
  - **Implicit** - **separate**, set by the base item type (e.g. an armor
    with EVA, boots with Extra Attack). **One per item** (subweapons too).
    Improved only by a planned crystal, not by enhancement. Can be **any
    stat, an attribute, or EXP % / Gold % / Loot % / HP % / MP % /
    Damage %** (the old accessory list). The designer lists base item
    names and implicits later.
  - **Mods:** **flat PDEF / MDEF roll on anything** and add to the
    character. **+% PDEF / +% MDEF buff the inherent** and only roll on an
    item with that inherent (never boots).
  - **Future plans** (after the game is finished, don't touch before):
    2+ implicits per item.
- **The early reference items were DELETED (2026-12-18)** - outdated;
  new examples come after equipment. `catalog.ITEMS` is empty; the old
  ones live on as test fixtures only (`tests/example_items.py`). Notes
  below that mention them are history.
- **Rarity:** Normal (3 mod slots), Rare (4), Epic (5), Legendary (6),
  **Unique** (6). Any item can be Unique; **all tomes are Unique.**
  **Unique items have no duplicates** (an Iron Sword can exist many times).
  **A Unique item is built on one of the base items** (2026-12-20): it
  takes that base's inherent and implicit; **its uniqueness is in its
  mods** (fixed, named, very specific). **Tomes are the exception:** no
  base item; each tome is its own thing.
- **Modifier slots** hold mods (a bonus to an attribute or stat, e.g.
  +2 Extra Attack). Attribute mods count toward requirements.
- Gear can give attribute bonuses and flat stat bonuses.
- Reference items: **Iron Sword** (15 STR / 10 DEX, ATK 16, cleave 0,
  Normal) and **Bone Spear+2** (45 STR / 15 INT, ATK 34, Normal,
  +2 Extra Attack mod) - "decently good early-mid spear", and
  **Butcher's Axe+3** (120 STR, ATK 75+15, Rare, +1 Extra Attack and
  +20 STR mods) - "a really good midgame axe". Its +20 STR mod counts
  toward its own 120 STR requirement.
  **Swirling Staff+2** (150 INT, ATK 60, Wind, innate spell Gale, Normal,
  mods: "Innate Spell reduces Magical Defense of the target by 10" and
  +50 MP).
  **Elf Queen's Bow** - the first Unique, "hyper late game, very
  powerful": 300 DEX, ATK 45, Barrage 1/20/20 (gain/cap/save), mods:
  Max Barrage Gain is 1 · Set Quiver Element to [Elven] · Elven damage
  deals bonus damage = 100% of Physical Damage as Magical Damage ·
  +25 Physical Damage · attacks from this weapon bypass 20 Physical and
  Magical Defense · Magical Damage boosts this weapon's ATK at half its
  value. Super rare loot from one of the hardest dungeons.
- **Elven bonus:** every Elven hit (barrage hits included) adds magical
  **Bonus Damage = 100% of PATK as MATK** (weapon ATK included; changed
  2026-12-16, it used to exclude it), reduced by the enemy's MDEF; the 20
  bypass applies to both sides. 150 PATK -> the hit deals N + 150 MATK.
- **Elven** is an element unique to this bow (for now).
- **Bonus Damage has the 5% minimum too** (2026-12-25; it used to go down to 0).
- **Tome of Volcano** - the first tome: 100 STR / 200 INT, ATK 60, innate
  skill Volcano, Fire, main weapon slot, Unique. Mods: Innate Spell costs
  half the MP · deals double damage · ignores enemy defense · gain +100
  INT after using it · gain +250 Magical Defense after using it · Non-Fire
  spells are disabled. (All working.)
- **"Tomes mimic another weapon type, and are always Unique."** A tome
  gets everything of the type it mimics: range, damage type, basic attack
  and mechanics. Tome of Volcano mimics a staff, so it has an innate spell,
  an element, staff range, magical ATK and Bolt. A sword-tome can cleave, a
  bow-tome has barrage and takes quivers, an axe-tome gets Heavy Hitter.
  A tome may still override its range or damage type.
  **A tome copies the mimicked type's things but does not fully count as
  that type** - it's still a tome. (In code: `weapon.weapon_type` stays
  "tome"; `acts_as` / `Character.weapon_type()` give the mimicked type for
  combat rules.)
- **Effect mods:** a mod can be a rule, not just a bonus (see
  `EFFECTS` in `rpg/equipment.py`). Working now: max barrage gain (caps
  quiver gain bonuses), set quiver element, defense bypass (defense can't
  go below 0), Magical Damage -> weapon ATK (rounded down). Elven bonus damage
  works too (`damage.elven_bonus_damage`).
- **Mythril Dagger+3** (45 STR or DEX, ATK 35, Normal; mods: attacks
  from this weapon reduce enemy defense by 20 · deal 20 Poison at
  the start of the enemy's turn). +3 = the defense mod twice (improved),
  then the Poison. Daggers have their own ATK, used by the
  Follow Up hit. Mod keywords (e.g. "Armor Break 20") come with modifiers.
- **Armor Break** (Mythril Dagger's "reduce enemy defense by 20"):
  applies on **every hit** and stacks on that enemy. "Going for the same
  enemy over and over is a commitment with a dagger." It lowers
  **physical defense** only. **Changed 2026-12-18: every stack comes
  off at Cycle End** (see Mods - debuff mods).
- **Mark of The Nimble III** (+3 Movement, -50 PDEF, -50 MDEF, Normal, no
  requirements). **Marks come in Grades:** "III" is a Grade; I and II are weaker
  versions.
- **Glowing Orb+1** (150 INT, 250 MP, 25 Magical Defense, Normal; mod:
  +5 MATK = Magical Damage).
- **Leather Quiver+1** (25 DEX, +12 ATK to Bow, no element, Legendary;
  mod: +1 Max Barrage Stack). Quivers can add ATK to the bow.
- **Skill mods:** a mod can change a skill instead of the character
  ("Innate Spell reduces target's Magical Defense by 10"). Working.
- **Elements: staffs (and staff-tomes) and quivers only** (Swirling Staff = Wind). **No
  elemental damage or resistance:** each element has its own specialty
  (see Elements).

### Mods (`rpg/enhancement.py`, `Modifier` in `rpg/equipment.py`) - started 2026-12-17
- **Pools:** what can roll comes from a pool set by the item's **Item
  Level** (hidden) and **rarity** (and kind: some mods are slot
  exclusive). Playtest 1 has **5 item levels** (difficulty 1 only), so each
  mod has 5 ranges per Mod Rarity. The final game has 25 item levels.
- **Mod Rarity:** mods have rarity, same names as items. **A mod can be
  at most one rarity above its item:** Normal items -> up to Rare mods,
  Rare -> Epic, Epic -> Legendary, Legendary -> still Legendary. Lower is
  fine (a Legendary item can roll Normal mods).
- **Rarity odds:** higher rarity items skew to higher rarity mods.
  Legendary items roll mostly Rare-Epic; Normal mods are rare on them;
  Legendary mods are about 10%. **LUK doesn't change the odds** (no LUK
  cheese builds) - tentative; an item will guarantee or skew Mod Rarity
  later. Weights in `MOD_RARITY_WEIGHTS` are DRAFT (Legendary item:
  N 10 / R 40 / E 40 / L 10).
- **Roll order** (confirmed): Mod Rarity first (rarity dictates what you
  can get), then a random mod that can have that rarity on this item, then
  its value (each mod has its own ranges).
- **Values:** a range per Mod Rarity per item level; every number in the
  range is equally likely (both ends included). Higher item level = better
  range; higher Mod Rarity = a bit better ("marginal, but 6 high mods add
  up"). An item that skews rolls higher will exist (lower: maybe).
- **+PATK** (Normal minimum, basic). Rolls on **swords, spears, axes and
  bows** (main), **daggers, quivers and marks** (sub), and **accessories**.
  Never armor:

  | Item level | N | R | E | L |
  |---|---|---|---|---|
  | 1 | 5-10 | 6-11 | 7-12 | 8-13 |
  | 2 | 7-12 | 8-13 | 9-14 | 10-15 |
  | 3 | 10-15 | 11-16 | 12-17 | 13-18 |
  | 4 | 14-18 | 15-19 | 16-20 | 17-21 |
  | 5 | 20-25 | 21-26 | 22-27 | 23-28 |

  In code: `shifted_ranges(normal row, step)` writes a table like this
  (each rarity + step); any mod can also have a hand-written table
  (dicts: {rarity: {item level: (low, high)}}).
- **Minimum rarity:** some mods only roll from a Mod Rarity up (each mod's
  entry says so). Movement barely grows (final game: a level-25 max-roll Legendary
  Movement mod = +5; maxed by mod levels about +10, a massive investment).
- **Mod steps on a mod the item has** just improve it; **no new rarity
  roll**, the mod keeps its rarity.
- **Improving a mod** (confirmed, may change later): adds **a new roll in
  its own range** (its Mod Rarity, the item's level). **Exceptional Mods**
  are the only exceptions: they improve their own way (e.g. Movement +1 every 10 improvements). In code: `PoolMod(..., improve=rule)`.
- **Example items' mods** (Bone Spear, Butcher's Axe...) count as Normal
  for now - they're examples from before the mod system. Only the Uniques
  are final-ish.
- **Reforging and other crafting currency** roll from the same pool and
  rarity rules unless stated otherwise.
- **Display:** one letter after the mod: "+12 physical_damage (R)".
  **Unique items' mods are all Unique (U)** (they're fixed, never rolled).
- **Attribute mods** (+STR, +INT, +DEX, +VIT, +AGI, +LUK): **all six roll
  the same ranges** (Normal minimum; **every item except main weapons and
  subweapons**):

  | Item level | N | R | E | L |
  |---|---|---|---|---|
  | 1 | 3-5 | 4-6 | 5-7 | 6-8 |
  | 2 | 4-8 | 5-9 | 6-10 | 7-11 |
  | 3 | 6-10 | 7-11 | 8-12 | 9-13 |
  | 4 | 9-15 | 10-16 | 11-17 | 12-18 |
  | 5 | 12-18 | 13-19 | 14-20 | 15-21 |

- **+MATK** rolls **the same table as +PATK**. Rolls on **staffs and bows**
  (main), **every subweapon but daggers** (quiver, mark, orb), and
  **accessories**. **Bows, quivers, marks and accessories roll both.** Tomes never
  roll mods (always Unique). In code: kinds like `"weapon:staff"`.
- **+HP** (Normal minimum; **armor and accessories**, not weapons or
  subweapons - same as attributes). Each rarity **+20**
  both ends; rolls in **blocks of 10** (Normal level 1: 10, 20, 30, 40 or
  50; improvements too). In code: `PoolMod(roll_step=10)`.

  | Item level | N | R | E | L |
  |---|---|---|---|---|
  | 1 | 10-50 | 30-70 | 50-90 | 70-110 |
  | 2 | 40-90 | 60-110 | 80-130 | 100-150 |
  | 3 | 80-150 | 100-170 | 120-190 | 140-210 |
  | 4 | 120-200 | 140-220 | 160-240 | 180-260 |
  | 5 | 180-300 | 200-320 | 220-340 | 240-360 |

- **+Initiative** - an **Exceptional Mod**, **accessories only**, Normal
  minimum. Ranges (given 2026-12-17, replacing the first fixed values):

  | Item level | N | R | E | L |
  |---|---|---|---|---|
  | 1 | 1 | 1-2 | 1-2 | 1-2 |
  | 2 | 1 | 1-2 | 2 | 1-3 |
  | 3 | 1-2 | 2 | 2-3 | 2-3 |
  | 4 | 2 | 2-3 | 2-4 | 3 |
  | 5 | 2-3 | 2-3 | 3-4 | 3-4 |

  Legendary level 4 = a flat 3 and level 2 = 1-3 are on purpose:
  "guarantee rather than needing to roll".

  **Improving:** +1 Initiative after **4** improvements, then **8** more,
  then **12** more (mod levels 5, 13, 25); the other improvements add
  nothing. Same for every rarity. Confirmed: the gaps add up (counted in
  improvements; a new mod is level 1), and the gap keeps growing by 4 (16
  more for a 4th, at mod level 41 - reachable under the +50 cap on an item
  that puts 41 steps into it; **allowed**, just a bad use of an item).
  Designer: "think if one of your members
  needs one or 2" - mod slots are limited.
- **+Movement** - an **Exceptional Mod**, **boots and belts only**,
  Normal minimum (was "Rare minimum" earlier - replaced by this table).
  Ranges (given 2026-12-17, replacing the first fixed values):

  | Item level | N | R | E | L |
  |---|---|---|---|---|
  | 1 | 1 | 1 | 1 | 1-2 |
  | 2 | 1 | 1 | 1 | 2 |
  | 3 | 1 | 1 | 1-2 | 2 |
  | 4 | 1 | 1-2 | 2 | 2-3 |
  | 5 | 1-2 | 2 | 2-3 | 2-4 |

  **Improving: +1 every 10 improvements** (not growing gaps): mod levels
  11, 21, 31, 41. Separate from boots' own Movement from buff steps.
- **+PDEF / +MDEF** - the same table, each rarity +1 both ends (Normal
  minimum; **armor (boots included) and marks only** - not accessories,
  weapons or other subweapons):

  | Item level | N | R | E | L |
  |---|---|---|---|---|
  | 1 | 2-4 | 3-5 | 4-6 | 5-7 |
  | 2 | 3-6 | 4-7 | 5-8 | 6-9 |
  | 3 | 5-10 | 6-11 | 7-12 | 8-13 |
  | 4 | 9-14 | 10-15 | 11-16 | 12-17 |
  | 5 | 12-16 | 13-17 | 14-18 | 15-19 |

- **+EVA** - an **Exceptional Mod**, **helmet, boots and pants only**,
  Normal minimum. Rare: **min +1**; Epic: **min +1 again**; Legendary:
  **max +1**. **Improving: +1 EVA a level** (no new roll).

  | Item level | N | R | E | L |
  |---|---|---|---|---|
  | 1 | 2-3 | 3-3 | 3-3 | 4-4 |
  | 2 | 3-6 | 4-6 | 5-6 | 5-7 |
  | 3 | 5-8 | 6-8 | 7-8 | 7-9 |
  | 4 | 7-9 | 8-9 | 9-9 | 9-10 |
  | 5 | 8-10 | 9-10 | 10-10 | 10-11 |

  Epic item level 1 would be 4-3 (min above max): **held at 3-3**
  (confirmed).
- **+MAX EVA** (Evasion Cap) - an **Exceptional Mod**, **Epic minimum**
  (the first mod with one: Normal items can't roll it, Rare items can, as
  an Epic mod), same slots as EVA (helmet, boots, pants). **Improving like
  Initiative:** +1 after 5 improvements, then 10 more, then 15 more (mod
  levels 6, 16, 31). In code: `growing_gap_improve(5)`.

  | Item level | E | L |
  |---|---|---|
  | 1 | 1-2 | 2-3 |
  | 2 | 1-2 | 2-4 |
  | 3 | 2-3 | 3-4 |
  | 4 | 2-4 | 3-5 |
  | 5 | 3-4 | 4-6 |

- **+CRIT** - an **Exceptional Mod**, Normal minimum; **all weapons,
  subweapons, gloves and amulets**. Each rarity raises **only the max, by
  1**. **Improving: +1 every 2 improvements** (mod levels 3, 5, 7...).

  | Item level | N | R | E | L |
  |---|---|---|---|---|
  | 1 | 2-4 | 2-5 | 2-6 | 2-7 |
  | 2 | 3-5 | 3-6 | 3-7 | 3-8 |
  | 3 | 4-8 | 4-9 | 4-10 | 4-11 |
  | 4 | 6-10 | 6-11 | 6-12 | 6-13 |
  | 5 | 8-12 | 8-13 | 8-14 | 8-15 |

- **+CRIT DMG** - a normal mod (improvements roll again), **Rare
  minimum**; **weapons, subweapons and rings only**. Each rarity raises
  **only the max, by 5** ("good luck rolling this"):

  | Item level | R | E | L |
  |---|---|---|---|
  | 1 | 5-15 | 5-20 | 5-25 |
  | 2 | 10-20 | 10-25 | 10-30 |
  | 3 | 15-30 | 15-35 | 15-40 |
  | 4 | 20-35 | 20-40 | 20-45 |
  | 5 | 20-40 | 20-45 | 20-50 |

- **+MP** - Normal minimum; **accessories, staffs and orbs**. Each rarity
  **+10** both ends; rolls in **blocks of 10** (like HP).

  | Item level | N | R | E | L |
  |---|---|---|---|---|
  | 1 | 10-30 | 20-40 | 30-50 | 40-60 |
  | 2 | 20-40 | 30-50 | 40-60 | 50-70 |
  | 3 | 30-50 | 40-60 | 50-70 | 60-80 |
  | 4 | 50-80 | 60-90 | 70-100 | 80-110 |
  | 5 | 70-100 | 80-110 | 90-120 | 100-130 |

- **+Extra Attack** - an **Exceptional Mod**, **Rare minimum**; **gloves,
  rings, spears and quivers**. **Improving: +1 every 5 improvements**
  (same gap each time, like Movement: mod levels 6, 11, 16... - confirmed).

  | Item level | R | E | L |
  |---|---|---|---|
  | 1 | 1-2 | 2 | 2 |
  | 2 | 2 | 2-3 | 3 |
  | 3 | 2-3 | 2-4 | 3-4 |
  | 4 | 3 | 3-4 | 3-5 |
  | 5 | 3-4 | 3-4 | 4-5 |

- **+Block Chance** - an **Exceptional Mod**, **Legendary only** (Epic
  and Legendary items), **gloves only**. **Improving: +1 every 3
  improvements** (mod levels 4, 7, 10...).

  | Item level | L |
  |---|---|
  | 1 | 2-5 |
  | 2 | 4-8 |
  | 3 | 6-10 |
  | 4 | 9-15 |
  | 5 | 10-18 |

- **+Block Damage Reduction** - an **Exceptional Mod**, **Legendary
  only**, **helmet only**. Item levels 1-4: 1; level 5: 1-2. **Improving:
  +1 every 15 improvements** (mod levels 16, 31, 46). The way to the 95%
  cap today: a level-46 mod that rolled 2 on an item level 5 helmet
  (2 + 3 = 5; 90 -> 95) - "46 out of 50".
- **+EXP % / +Gold %** - two separate **Exceptional Mods**, the same
  table; **Epic minimum**, **amulet only**. Legendary +10 both ends.
  **Improving: +2 a level** (no new roll). Stats `exp_gain` / `gold_gain`
  (LUK's `exp_gold_gain` gives both). **Gold: the whole party. EXP: the
  wearer only** (see Rewards & economy). Rewards are 0 until the economy.

  | Item level | E | L |
  |---|---|---|
  | 1 | 10-20 | 20-30 |
  | 2 | 20-30 | 30-40 |
  | 3 | 30-40 | 40-50 |
  | 4 | 40-50 | 50-60 |
  | 5 | 50-60 | 60-70 |

- **+Lucky Roll** - an **Exceptional Mod**, **Legendary only**, **amulet
  only**. **Improving: +1 at mod level 25 and at mod level 50**, nothing
  else (mod level, not improvements). **Counts for the whole party** (like
  gold; LUK's Lucky Roll too - assumed). "The rare item grinder mod": some
  parties will aim for 4 maxed copies.

  | Item level | L |
  |---|---|
  | 1 | 1-2 |
  | 2 | 1-2 |
  | 3 | 2-3 |
  | 4 | 2-4 |
  | 5 | 3-5 |

  **What it does (2026-12-17): a flat increase to equipment drop rarity**
  - see "Lucky Roll" under Rewards & economy.
- **New stats (2026-12-18): MP cost reduction, flat and %.** Flat takes
  exactly that much MP off a skill's cost; % takes off that % of the cost
  and **the cost left always rounds up** (10 MP, 25% -> 7.5 -> 8), so **%
  can never take a skill to 0 - a 1 MP cost needs flat.** **% is hard
  capped at 80%.** Order (confirmed): class perks and innate spell rules
  first, then flat, then % (the other way, 0 would be easy). A cost **can
  hit 0** (through flat), never below. Every skill, Innate Spells
  included; Bolt is a Basic Attack and costs nothing. Stats
  `mp_cost_reduction` / `mp_cost_percent`.
- **-MP Cost** (flat) - an **Exceptional Mod**, **Epic minimum**, **ring
  only**. **Improving: +1 every 10 improvements** (mod levels 11, 21, 31).

  | Item level | E | L |
  |---|---|---|
  | 1 | 1 | 1-2 |
  | 2 | 1-2 | 1-3 |
  | 3 | 1-3 | 2-3 |
  | 4 | 2-3 | 2-4 |
  | 5 | 2-3 | 3-4 |

- **-% MP Cost** - a normal mod (improvements roll again), **Rare
  minimum**; **orbs, rings, helmets and staffs**.

  | Item level | R | E | L |
  |---|---|---|---|
  | 1 | 1 | 1-2 | 1-2 |
  | 2 | 1-2 | 1-2 | 1-2 |
  | 3 | 1-2 | 2-3 | 2-3 |
  | 4 | 2-3 | 2-3 | 2-4 |
  | 5 | 2-3 | 3 | 3-4 |

- **+% PATK / +% MATK** - the same table, normal mods (improvements roll
  again), Normal minimum; **the same items as the flat versions** (PATK:
  swords, spears, axes, bows, daggers, quivers, marks, accessories; MATK:
  staffs, bows, quivers, marks, orbs, accessories). Rare: max +1; Epic: max
  +1 again; Legendary: **min +1** on top of Epic (confirmed: up to Epic
  only the potential goes higher; Legendary raises the minimum itself). They join the
  stat's **% pool** (one additive pool with class perks, then x once).
  Stats `physical_damage_percent` / `magical_damage_percent`.

  | Item level | N | R | E | L |
  |---|---|---|---|---|
  | 1 | 1-3 | 1-4 | 1-5 | 2-5 |
  | 2 | 2-4 | 2-5 | 2-6 | 3-6 |
  | 3 | 3-7 | 3-8 | 3-9 | 4-9 |
  | 4 | 5-10 | 5-11 | 5-12 | 6-12 |
  | 5 | 8-12 | 8-13 | 8-14 | 9-14 |

- **+% Damage** - an **Exceptional Mod**, Normal minimum; **main weapons
  (all), daggers, quivers, belts and gloves**. Adds to **the % Damage
  pool** (the same number as the accessory implicit, Multi-Weapon Boost
  ...; `damage_bonus`). Each rarity: **max +1**. **Improving: a roll of its
  range, halved, rounded down** (item level 5 Normal: 8-10 -> +4 or +5;
  level 1: 1-2 -> +0 or +1). In code: `PoolMod(improve_roll=...)`.
  Confirmed. A precaution: full-range improvements could be too strong; it
  may be weak instead and get buffed - **review after playtest 1** (planned
  for Sunday 2026-12-20).

  | Item level | N | R | E | L |
  |---|---|---|---|---|
  | 1 | 1-2 | 1-3 | 1-4 | 1-5 |
  | 2 | 2-5 | 2-6 | 2-7 | 2-8 |
  | 3 | 4-7 | 4-8 | 4-9 | 4-10 |
  | 4 | 6-9 | 6-10 | 6-11 | 6-12 |
  | 5 | 8-10 | 8-11 | 8-12 | 8-13 |

- **+% HP / +% MP** - **Exceptional Mods**, the same table, **Rare
  minimum**; +% HP: **accessories**; +% MP: **accessories and orbs**. Join
  the stat's % pool. Epic: **min +1** (no range left); Legendary: **max
  +1**. **Improving: every 2 improvements, a roll of the range halved**
  (rounded down; mod levels 3, 5, 7...; the others add nothing).
  `PoolMod(improve_roll=..., improve_every=2)`.

  | Item level | R | E | L |
  |---|---|---|---|
  | 1 | 1-2 | 2 | 2-3 |
  | 2 | 2-3 | 3 | 3-4 |
  | 3 | 3-4 | 4 | 4-5 |
  | 4 | 4-5 | 5 | 5-6 |
  | 5 | 5-6 | 6 | 6-7 |

- **+% PDEF / +% MDEF** - normal mods, the same table, Normal minimum, each
  rarity +1 both ends; **armor and belts, never boots** (changed
  2026-12-18). **They raise that item's Inherent**, not the character's
  stat: (base + buff steps) x (100 + %), rounded down; flat mods and the
  Implicit aren't boosted. **Only rolls on an item whose Inherent has that
  defense** (`requires_stat`). Multiple implicits per item: not decided yet. Stats
  `item_physical_defense_percent` / `item_magical_defense_percent`.

  | Item level | N | R | E | L |
  |---|---|---|---|---|
  | 1 | 2-3 | 3-4 | 4-5 | 5-6 |
  | 2 | 3-5 | 4-6 | 5-7 | 6-8 |
  | 3 | 4-6 | 5-7 | 6-8 | 7-9 |
  | 4 | 5-7 | 6-8 | 7-9 | 8-10 |
  | 5 | 6-8 | 7-9 | 8-10 | 9-11 |

- **Skill damage mods** (skill damage boosts - add up with Magic User etc.,
  skills only, after the skill %; `skills.gear_skill_boost`). All
  **Exceptional** only because **improving adds a roll halved, rounded
  down**.
  - **+% Weapon Arts damage** - Normal minimum, each rarity +1 both ends;
    **main weapons except staffs** (they can't use Weapon Arts) **and
    daggers**. Daggers: only Assassinate deals damage
    so far (Stealth is a dagger Weapon Art too, no damage).
  - **+% Spell damage** - the same table; **every spell** (innate spells
    included); **staffs and orbs**.

    | Item level | N | R | E | L |
    |---|---|---|---|---|
    | 1 | 1-3 | 2-4 | 3-5 | 4-6 |
    | 2 | 2-5 | 3-6 | 4-7 | 5-8 |
    | 3 | 4-7 | 5-8 | 6-9 | 7-10 |
    | 4 | 6-8 | 7-9 | 8-10 | 9-11 |
    | 5 | 7-10 | 8-11 | 9-12 | 10-13 |

  - **+% Fire / Wind / Water / Earth Spell damage** - 4 mods, **Rare
    minimum**, each rarity +1 both ends; **staffs only**, and only the
    mod of **the staff's own element** can roll (`requires_element`).

    | Item level | R | E | L |
    |---|---|---|---|
    | 1 | 4-8 | 5-9 | 6-10 |
    | 2 | 6-12 | 7-13 | 8-14 |
    | 3 | 8-16 | 9-17 | 10-18 |
    | 4 | 10-20 | 11-21 | 12-22 |
    | 5 | 15-30 | 16-31 | 17-32 |

- **Healing mods** (normal mods, improvements roll again; **staffs and
  amulets only**):
  - **+% Healing** - Rare minimum, each rarity max +1. Heals x (100 + %),
    adding up with Powerful Heals.

    | Item level | R | E | L |
    |---|---|---|---|
    | 1 | 1-2 | 1-3 | 1-4 |
    | 2 | 2-4 | 2-5 | 2-6 |
    | 3 | 3-5 | 3-6 | 3-7 |
    | 4 | 4-5 | 4-6 | 4-7 |
    | 5 | 5-6 | 5-7 | 5-8 |

  - **+% Healing Efficiency** - **a new stat**: added **straight to the "% of
    MATK"** of **a healing spell itself** (Heal's 8% MATK with +15 = 23%;
    designer, 2026-12-24: always meant to be direct. It was built as a % of
    that %, by mistake). Only the spell's own % - not Bonus Healing, not the
    flat part, not the Max HP part. Epic minimum.

    | Item level | E | L |
    |---|---|---|
    | 1 | 1 | 1-2 |
    | 2 | 1-2 | 2 |
    | 3 | 2-3 | 2-3 |
    | 4 | 3 | 3-4 |
    | 5 | 3-4 | 3-5 |

  - **Heal formula now:** flat + target's Max HP x spell % + MATK x
    (spell % + Efficiency)% (+ the spell's own Bonus Healing, a % of all that) +
    MATK x Bonus Healing %, then x (100 + Powerful Heals + % Healing)%, then
    Mass Heal's middle tile
    (% Healing and Powerful Heals: the same effect, additive - confirmed).
- **Debuff mods (2026-12-18):** **Armor Break** (PDEF), **Shatter** (new:
  Armor Break for MDEF) and **Poison** - the same table, Normal minimum,
  each rarity +1 both ends. Armor Break and Shatter are normal mods;
  **Poison is Exceptional: +1 a level** (no new roll). **Rolls on main
  weapons, daggers, quivers, marks and gloves.**

  | Item level | N | R | E | L |
  |---|---|---|---|---|
  | 1 | 1-2 | 2-3 | 3-4 | 4-5 |
  | 2 | 3-4 | 4-5 | 5-6 | 6-7 |
  | 3 | 4-5 | 5-6 | 6-7 | 7-8 |
  | 4 | 5-7 | 6-8 | 7-9 | 8-10 |
  | 5 | 6-8 | 7-9 | 8-10 | 9-11 |

  - **Armor Break and Shatter last until the end of the Cycle** they're
    applied in (confirmed): every hit adds a stack (they still stack);
    **at Cycle End every stack comes off.** In a 4v4, if the 2nd member
    applies it, the 3rd and 4th benefit, then it's gone - so they're best
    on whoever attacks first. Purify removes them too. **Every kind of
    Armor Break works the same** (balance) - the Floor Trial Armor Breaker
    (enemies) included. **The hit that applies it doesn't benefit - it's
    for the next hits** (confirmed **per hit**: a Barrage's later hits, a
    Dual Wield skill's 2nd strike and a Follow Up after the main hit do).
  - **Where they apply:** a main weapon's hits (Basic Attacks, **Bolt and
    every spell** for staffs, skills) also use the **quiver's or mark's
    and the gloves'** debuff mods - **main weapon hits only** (confirmed).
    A **dagger's** mods apply on its own Follow Up hits (like Mythril
    Dagger), without the gloves'. `Battle.on_hit_items`.
  - Poison works as before: true damage at the target's Turn Start, one
    tick per hit.
- **% Ignore PDEF / % Ignore MDEF** - **Exceptional Mods**, **Legendary
  only**, **item level 4+ only** (doesn't roll below 4): item level 4 = 5%,
  5 = 10%. **Improving: +1 every 5 improvements** (mod levels 6, 11,
  16...). **Main weapons only:** PDEF one on swords, spears, axes and bows;
  MDEF one on staffs and bows. Your hits ignore that % of the target's
  defense (what's left after Armor Break / Shatter and defense bypass;
  rounded down - confirmed: after Armor Break / Shatter), on every tick. Stats `physical_defense_ignore`
  / `magical_defense_ignore`.
- **HP Regen** - **% of max HP healed at Turn Start** (confirmed; after Poison
  and Burn tick; rounded down). **Exceptional**, **Rare
  minimum**, each rarity max +1; **body armor and pants only**.
  **Improving: +1 every 4 improvements** (mod levels 5, 9, 13).

  | Item level | R | E | L |
  |---|---|---|---|
  | 1 | 1-2 | 1-3 | 1-4 |
  | 2 | 2-3 | 2-4 | 2-5 |
  | 3 | 4-5 | 4-6 | 4-7 |
  | 4 | 4-6 | 4-7 | 4-8 |
  | 5 | 5-6 | 5-7 | 5-8 |

- **MP Regen** - **flat MP regained at Turn Start** (confirmed; both trigger when the
  character's turn starts); a
  normal mod (improvements roll again), **Epic minimum**, Legendary max +1;
  **all armor, staffs, orbs and quivers**. E: 1, 1-2, 2-3, 2-4, 3-4; L: 1-2,
  1-3, 2-4, 2-5, 3-5 (item levels 1-5).
- **Pool check (2026-12-18):** every item kind can fill all 6 slots with
  different mods at every rarity and item level (fewest: orb 8, dagger 9,
  body armor 9). 50 mods is a goal, not the finish line.
- **Weapon-specific mods (2026-12-18), all Exceptional:**

  | Mod | Rolls on | Ranges (item level: value) | Improving |
  |---|---|---|---|
  | **Barrage Gain** | bows | E: 4: 1, 5: 2 · L: 4: 2, 5: 2 | +1 at mod level 20 only (60 if +100 ever exists) |
  | **Barrage Cap** | bows, quivers | E: 1, 1-2, 1-2, 2-3, 2-3 · L: 1, 1-2, 1-2, 2-3, 2-4 | +1 at mod levels 10, 25, 30 |
  | **Barrage Save** | bows | L: 5: 1 | +1 at mod level 20 |
  | **Cleave** | swords | E: 3: 1, 4: 1-2, 5: 2-3 · L: 3: 1-2, 4: 1-3, 5: 2-3 | +1 at mod levels 15, 30 |
  | **Heavy Hitter Bonus** | axes | E: 2: 10-15, 3: 20-25, 4: 30-35, 5: 40-45 · L: max +5 (10-20 ... 40-50) | +5 every 10 improvements (11, 21...) |
  | **Extra Attack Extra Attack** | spears | L: 4: 1, 5: 2 | **never** (can't be improved: mod steps skip it) |

  - Ranges start at the item level shown (none below). Barrage Gain is
    capped by "Max Barrage Gain" effects like any gain.
  - **Heavy Hitter Bonus** is a %: added to the skill's own Heavy Hitter %
    (Basic Attack 100% + 20% = 120%; a 150% skill + 20% = 170%).
  - **Extra Attack Extra Attack** (spears; may be deleted after playtest
    1): an **Extra Attack** (the bonus action) adds this much to the Extra
    Attack Meter - normally they add nothing; still 10 per Extra Attack.
    **Only an Extra Attack's Basic Attack** (not a skill used as one). The
    normal Extra Attack stat still only fills the meter on Basic Attacks
    (Bolt counts as one), never on Extra Attacks.
    Could be overtly broken, so only this mod or Unique weapons. **Extra
    Attacks in a row are capped at 25** (`MAX_EXTRA_ATTACKS_IN_A_ROW`).
- **Challenger** - **helmets only**, **can't be improved** (`fixed`):
  E: 3: 1, 4: 1-2, 5: 2 · L: 3: 1-2, 4: 1-2, 5: 2. **The party's total
  Challenger** (alive members) is added to the weight of **every Floor
  Trial rarer than the most common** (weight below 10, never above 10), so
  hard Trials show up more. Trial Difficulty still counts the real weight.
  Risk vs reward: 4 helmets of it = mostly the hardest Trials.
  (`trials.challenger_weights`; confirmed 2026-12-18.)
- **The pool so far (55):** Challenger, Barrage Gain, Barrage Cap, Barrage Save,
  Cleave, Heavy Hitter Bonus, Extra Attack Extra Attack, HP Regen, MP Regen, % Ignore PDEF, % Ignore MDEF, Armor Break,
  Shatter, Poison, +PATK, +MATK, +% PATK, +% MATK, +% Damage,
  +% Weapon Arts, +% Spell, +% Fire/Wind/Water/Earth Spell, +% Healing,
  +% Healing Efficiency, +% HP, +% MP,
  +% PDEF, +% MDEF, +HP, +MP,
  +PDEF, +MDEF, +EVA, +MAX EVA, +Initiative, +Movement, +CRIT, +CRIT DMG,
  +Extra Attack, +Block Chance, +Block Damage Reduction, +EXP %, +Gold %,
  +Lucky Roll, -MP Cost, -% MP Cost and the 6 attributes. **Goal: at least 50 mods for
  playtest 1.** More mods come with the
  list per slot.

### Armor slots (`SLOT_ROLES` in `rpg/equipment.py`)
Armor is mostly a defense stat stick and a mod container. What each slot
specializes in:

| Slot | Specializes in |
|---|---|
| Body armor | most of your defenses |
| Pants | 2nd best source of defense |
| Gloves | extra attack bonuses as a base on most gloves |
| Boots | main source of movement |
| Helmet | some special mods (later) |
| Belt, rings, amulet | **accessories:** less defense, more utility; special mods only accessories can get |

### Combat (`rpg/combat.py`) - auto-battle
- **Initiative:** add up the Initiative of every party member and of
  every enemy; **the higher total goes first. A tie goes to the party.**
  **The whole side acts, then the whole other side.** Expect "initiative
  stick" members - a strategy that sacrifices one party slot.
- **Turn order** inside the party is **set before going in**.
- **Strategies** are picked per character during prep and drive what they
  do (targeting, movement, skill use). Example: **Aggressive** - go close,
  hit as many enemies as possible, ignore own HP, never run, spam skills
  while MP lasts. Great with Mark of Aggression. (More strategies later.)
- **Movement:** no diagonal moves. **Any row can be entered.** **Two units
  can never end on the same tile:** allies can pass through each other as
  long as they don't stop there. **Enemies block movement.** Move and attack in the same turn;
  leftover movement can be used after attacking until it's spent.
- **Evasion:** a straight % roll per hit. **No accuracy stat** - a hit lands
  or is evaded.
- **Crits stagger:** the target gets -1 movement on its next turn. That's
  the base effect; crit damage % adds on top.
- **Death:** characters stay down. Some revival skills exist, but high MP
  cost and rarity hamper them.
- **Floors:** 5 battles per floor (4 normal, then a boss room). Normal
  battles have 2-4 enemies (Trials raise it, hard cap 8); a boss room
  holds only the boss.
- **HP and MP carry over** between battles; **between floors everyone heals
  10% of max HP and max MP.**
- **Setup:** enemies are placed at random in their row (8 enemies fill
  it). **The party's tiles are picked before entering.**
- **No turn limit:** a battle ends when one side is wiped; then the next
  battle. A party wipe ends the run and the party gets its results.
- **Each dungeon has 100 floors** (2026-12-16). A run ends when the
  party wipes **or clears floor 100**; clearing it grants that dungeon's
  **special clear reward**.
- **Far future (nothing to design yet):** **Caera** is the **3rd
  dungeon's floor 100 boss** (her gear: Caera's Grip, Caera's Earth,
  Caera's Ring, Caera's Bloody Trinket).
- **A run only ends in a wipe** (or a full clear) - no early exit ("no downside and it's all
  calculated in seconds - what's the point").
- **Rewards:** exp, gold and loot (equipment).
- **When per-turn effects tick:** Poison, Burn and Bleed at the unit's Turn
  Start, marks at its Turn End, Follow Up once per its turn.
- **Enemies are simpler stat blocks** (a goblin vs a lesser demon), not
  attribute-and-gear characters. **Most are "heat-seeking missiles":** pick
  a target, move and attack until it dies (like Aggressive, for everyone).
  Some enemies have their own strategies. **Usually 1 skill per enemy
  type**, otherwise the basic attack. They can **evade**, but **never crit** (changed
  2026-12-16) and get **no extra attacks**.
- **Strategies** (character list in `combat.STRATEGIES`): Aggressive
  (designer), plus these, confirmed: **Kiting** (bows,
  staffs: attack from max range, back off - "some strategies purposefully
  move away from enemies"), **Turtle** (never move), **Guardian** (block
  for the back line), **Support** (heal/buff first), **Focus** (stay on one
  target - Barrage, Armor Break).

### Elements (`rpg/elements.py`)
- **Base elements: fire, wind, water, earth.** **Unique elements** exist
  too (Elven) - expect more.
- **Fire = Burn (damage over time).** All fire damage an enemy takes is
  **pooled** - from every attacker - and on **that enemy's own turn** it
  takes **20% of the pool as one tick**, then the pool empties. Enemies
  1, 2, 3 took 100, 200, 300 -> on their turns they take 20, 40, 60. Two
  characters dealing 150 each to one enemy -> one tick of 60. Unlike
  Poison (Mythril Dagger: one tick per hit). Rounded down. **The tick is
  magical damage (MATK): the burning unit's MDEF reduces it normally**
  (at least 5%, like any hit). It used to be true damage. **Fire damage = fire spells, every
  bow attack with a fire quiver** (a fire quiver makes all bow attacks
  fire, skills too) **and True Meteor** (Meteor Strike at 20). **Bolt never has an element**, even from a fire
  staff. Burn hits the party too: **enemy skills can have an element.**
- **Quiver elements on bow hits** (2026-12-20; basic attacks and Bow
  Arts, not spells or a dagger's Follow Up):
  - **Fire:** every bow hit is fire damage (Burn), as before.
  - **Wind:** each bow hit **also hits 1 enemy right beside the target**
    (up, down, left, right; the first found) for **25%** ("for now") of
    its own calculation, like Cleave, can't be evaded. Every barrage hit does it.
  - **Water:** a **crit knocks the target back 1** (Unmovable ignores it).
  - **Earth:** a **crit Staggers 2** instead of 1.
- **Wind = debuffs** (2026-12-23: it ended up that way, with Windswept,
  Disoriented, Slowness and Sluggish; the first idea was "wind = AOE"). It still
  has AOE, like the other elements.
  **Each spell sets its own shape**, **placed from where the caster
  stands and pointed toward the target - exactly like knockback's
  direction.** (`skills.area_tiles`)
- **Water = knockback** (kept, 2026-12-23)**:** most water spells move the target. **The spell
  sets the distance (tiles) and direction.** The target **stops at the
  furthest tile it can reach: other units (allies or enemies) and the
  edge block it.** Push 1 when the next tile is taken = no push.
  **No diagonal pushes** (except Water Ball): Push can target anyone in range
  (2026-12-23), but still pushes in a straight line. **An evaded spell doesn't push** (all water
  spells, 2026-12-23).
  Knockback isn't a chosen move (Turtle keeps stacks).
  (`combat.knockback`)
- **Earth = stagger:** lowers movement like a crit, but **an earth spell
  can stagger by more than 1** (a crit is 1; 2 with an Earth quiver). Staggers add up.
- **Elven does nothing by itself** - it's only a check that the item's
  own effects look for (Elf Queen's Bow's bonus damage).

### Skills (`rpg/skills.py`) - done 2026-12-24
- **Two categories: Spells and Weapon Arts.** Every skill has an **MP
  cost**.
- **A unit either basic attacks or uses a skill** - a skill replaces the
  attack.
- **Weapon Arts** belong to a weapon type and need that weapon. A tome
  that mimics an axe gets Axe Arts.
- **Arts levels:** every character has a level in **every arts type**
  (axe arts, sword arts, fire magic, wind magic...), **all starting at
  1**, each with **its own exp bar** separate from character exp
  (details: progression). **Fire magic and wind magic are separate.**
  The level decides which skills are known; they're **only usable with
  the matching weapon or element.** (In code: `Character.arts_levels`,
  `Skill.arts_type`.)
- **Spells:** anyone with a **staff, or a tome that counts as a staff**,
  can cast them, and only spells of **the staff's element** (Wind spells
  need a Wind staff).
- **Skills in general: a stronger attack with effects, costing MP.**
- **Skill damage = X% of PATK or MATK (weapon ATK included) - defense**,
  rounded down, at least 5% (see Damage).
- **A skill's range is the weapon's range** unless it says otherwise (Spear
  Throw).
- **"100% PATK"** = basic attack damage (weapon ATK + PATK).
  A skill dealing it is **not a basic attack**: it doesn't fill the
  Extra Attack Meter (**only basic attacks do**; exceptions in the
  glossary) and doesn't cleave. A dagger's **Follow Up triggers on any
  melee-range attack**, skill or basic attack (ranged skills never).
- **Heavy Strike** - Axe Weapon Art, Mastery 1, **MP 10** (reworked
  2026-12-21): "Deal **122% PATK** with **+40% Heavy Hitter Bonus**"
  (Heavy Hitter at 140% of its own; it used to be Double, 200%).
  **Skill Gains:** +5% Heavy Hitter Bonus per level, +4% PATK damage
  scaling per level, **+1 Stagger every 5 levels**, and at **level 20 it
  stuns the target for 1 Cycle instead** - **Stun only, no Stagger at
  20** (confirmed). **+1 MP cost per level.** Level 20: 198% PATK, +135%
  Heavy Hitter, Stun 1, 29 MP.
- **Spinning Strike** - Axe Weapon Art, **Mastery 3, MP 18** (2026-12-21):
  "Deal **240% PATK** with **+10% Heavy Hitter Bonus**." **Single target**
  - the user spins on its own tile to hit harder (kinetic energy).
  **Skill Gains:** +2 MP cost and +10% PATK per level (no Heavy Hitter
  growth). **Consecutive Spins:** at **level 10** the **2nd use in a row
  spins twice: +60%** damage scaling; at **level 20** the **3rd use in a
  row spins 3 times: another +100%**. It stays while the chain lasts
  (4th, 5th... keep it). **More damage on the one hit - no extra hits.**
  The chain: the same unit using it again; **only another skill or a
  Basic Attack breaks it** (moving doesn't); it starts over each battle.
  Level 1: 240%; level 20: 430%, 3rd in a row 590%; MP 18 -> 56.
  (Code: `Skill(consecutive=((level, in a row, +%), ...))`,
  `Unit.skill_chain`.) Axes have no Extra Attack Meter, so no Extra
  Attacks in the chain.
  **Strategies (confirmed 2026-12-21):** every strategy's damage estimate
  includes the next use's spin bonus. **Aggressive:** against a **boss**,
  ranks Spinning Strike at its **full spin** (if it has the MP for every
  use to get there; kills still go by this use's real damage), so it
  starts the chain even when another skill hits harder now; and **it
  never breaks a chain** unless another option kills and the chain skill
  wouldn't, or a Basic Attack gets the kill (`keep_chain`, `aggressive_damage`). **Focus:** unchanged (the
  biggest hit on its target). **Turtle, Guardian: never** (Guardian would
  rather Heavy Strike once it Staggers). **Kiting, Support:** unchanged
  (skills only to kill).
- **Sunder** - Axe Weapon Art, **Mastery 5, MP 25** (2026-12-21): "Deal
  **200% PATK** that applies **Armor Break 20 before the hit**" - the
  exception to "the hit that applies it doesn't benefit": **Sunder's own
  hit benefits.** It's a normal Armor Break stack otherwise (lasts until
  Cycle End, helps everyone after). **Only if the hit lands** (evaded =
  no Armor Break - confirmed). **Skill Gains:** +2 MP, +15% PATK, +3
  Armor Break per level; **ignores 10% PDEF at 5**, **+20% CRIT at 10**,
  **25% at 15, 50% at 20** (instead). The ignore is on the PDEF left
  after Armor Break; a gear % Ignore PDEF applies on top (of what's
  left; confirmed - they don't simply add). Level 20: 485% PATK, Armor Break 77, ignores 50%, +20% CRIT, 63
  MP. (Code: `Skill(armor_break=, crit_rate_bonus=)`; single-target
  skills now use `defense_ignore_percent` too.)
  **Strategies (confirmed):** no extra value for the party's later hits
  (Aggressive doesn't plan around the Armor Break), but every estimate
  counts Sunder's own Armor Break and defense ignore, so **Aggressive
  and Focus use it when it really deals more** (Focus keeps its identity:
  Sunder once the target's defense is high enough). **Guardian, Turtle:
  never. Kiting, Support:** only to kill.
- **Slam** - Axe Weapon Art, **Mastery 10, MP 30** (2026-12-21): "Deal
  **300% PATK** to enemies in a **straight line in front**" - **3 tiles
  straight ahead** of the user (1 column of 3), aimed at the target like
  Gust (a Self skill: no diagonal). **Skill Gains:** +2 MP and +10% PATK
  per level; **level 10: +100% PATK** (damage scaling) on the enemy on
  **the tile directly in front** (melee range: next to the user);
  **level 20: the 2 tiles beside each line tile too** - a **3x3 block in
  front** (3 rows ahead x 3 columns). Level 20: 490% (590% in front), 68
  MP. (Code: `SLAM_LINE` / `SLAM_BLOCK`, `Skill(front_bonus_percent=)`.)
  **Strategies (confirmed):** no new wiring - Aggressive adds up every
  enemy hit and picks the tile where the line / block catches the most
  (kills first); Focus counts its target only; Guardian, Turtle never;
  Kiting, Support only to kill.
- **Meteor Strike** - Axe Weapon Art, **Mastery 15, MP 40** (2026-12-21):
  "Deal **1200% PATK** that **cannot be Evaded**." **Skill Gains:** +3 MP
  and +40% PATK per level; **level 5: CRIT (chance) is doubled** for this
  skill only (every source - 50% CRIT = 100%; capped at 100% like any
  CRIT); **level 10: a crit applies Unarmored**; **level 15: a crit
  stuns** (Stun immunity applies); **level 20 - True Meteor:** the hit is
  **fire damage** - it goes into the target's Burn pool (20% ticks on its
  turn) and still deals its full damage. Crits still Stagger 1. Level 20:
  1960% PATK, 97 MP.
  **Strategies (confirmed):** like Sunder (Aggressive / Focus when it's
  the biggest average hit; Turtle never; Kiting / Support only to kill).
  **Guardian counts it as a Stun skill only when the crit Stun is
  unlocked and its CRIT on that target is 100%.**
- **Varusa's Divine Arts** - Axe Weapon Art, **Mastery 20 - Divine, MP
  80** (2026-12-21): **4 hits - 250%, 500%, 750%, 1000% PATK** - on **the
  enemy in melee range** (next to the user, no diagonal), **each its own
  attack** (own evasion, crit, on-hit effects; Heavy Hitter tick on each),
  then **the Final Hit: a slam of 1000% PATK** on every enemy in a **cone
  in front** - 4 tiles ahead, 1 / 3 / 5 / 7 wide (the melee target's tile
  is the cone's first). **The moment the melee target dies the remaining
  hits are lost and the Final Hit comes at once.** **Skill Gains:** +5 MP
  per level; **Final Hit +50% PATK per level** (hits 1-4 never change);
  Final Hit **can't be evaded at 5**, **inflicts Unarmored at 10** (every
  enemy it lands on, crit or not, after the hit), **ignores 50% PDEF at
  15**; **level 20: Varusa's Divine Form** after use. Level 20: 175 MP,
  Final Hit 1950%. (Code: `Skill(combo_hits=, final_*=, melee_only=)`,
  `DIVINE_CONE`, `Battle.divine_combo`.)
- **Spin Slash** - Sword Weapon Art, **Mastery 1, MP 12** (2026-12-21):
  "Deal **90% PATK** to enemies **around the user**" - **the 8 tiles
  around** (diagonals too). Needs 1+ enemy there; the user can move
  first. **Skill Gains:** +1 MP and +2% PATK per level; **level 5: 1 tile
  further per 4 Cleave (max 1)** - 4+ Cleave = a 5x5 square; **level 15:
  max 2** (8+ Cleave = 7x7); **level 10: 25% of the total damage it dealt**
  (every enemy, pooled) as **Bonus Damage to 3 random enemies it hit**;
  **level 20: 50% to 5**. Bonus Damage rules: **each enemy at most once**
  (fewer enemies = fewer get it); **not true damage** - only the target's
  defense applies (the pool is already final damage, so no boosts again);
  no crit; **evaded only if that enemy evaded the spin.** Cleave = the
  character's own Cleave. Level 20: 128% PATK, 31 MP. (Code:
  `Skill(ring=, cleave_ring_step=, cleave_ring_max=, pool_bonus_*=)`,
  `Battle.spin_slash`.)
  **Strategies (confirmed):** **Aggressive** counts the pooled Bonus
  Damage **for damage only, on average** (each enemy hit has targets /
  enemies-hit odds), **never for kills** (random) - it walks to where the
  ring catches the most (`pool_bonus_estimate`). Focus: when it's the
  biggest hit on its target. Guardian, Turtle never; Kiting, Support only
  to kill.
- **Sword Combo** - Sword Weapon Art, **Mastery 3, MP 20** (2026-12-21):
  "Deal **60-80% PATK 3 times**." Each hit **rolls its own %** in the
  range (even odds) and is **its own attack** (evasion, crit, on-hit) on
  the one target; a dead target loses the rest (all confirmed).
  **Skill Gains:** +1 MP per level; **+1% min / +2% max per level**
  (designer's dev note: "add min and max to min and max roll");
  **level 5: Armor Break 5-10 per hit** (rolled per hit, on each hit
  that lands, **after it** - so the next hits benefit); **level 10: 4
  hits**; **level 15: the Armor Break lands before each hit** (that hit
  benefits too, like Sunder); **level 20: 5 hits.** Level 20: 79-118%
  x5, 39 MP. Estimates use the average roll and the average Armor Break
  stacking up. Armor Break never grows with level; an evaded hit applies
  none. (Code: `Skill(hit_count=, damage_min=, damage_max=,
  hit_break_*=)`, `Battle.rolled_hits`.)
  **Strategies (confirmed):** like Sunder, ranked by **all hits added
  up** (average rolls): Aggressive / Focus when it's the biggest;
  Guardian, Turtle never; Kiting, Support only to kill.
- **Cyclone** - Sword Weapon Art, **Mastery 5, MP 35** (2026-12-21):
  "Deal **100% PATK** to enemies **around the user** (Spin Slash's 8
  tiles; Cleave doesn't grow it). **Repeat this ((Extra Attack + Cleave)
  / 4) times (max 5)**" - rounded down; the max counts **repeats only**
  (max 5 = 6 spins with the first). Extra Attack = the stat, Cleave = the
  character's. One action; hits worked out one by one, each its own
  evasion and crit (**kept per hit**, confirmed - copying the first hit's
  rolls was only to save time, which isn't needed); **who's in the area
  is decided once, at the first spin**; the dead drop out. Doesn't fill the Extra Attack Meter. **Skill Gains:** +2 MP
  and +5% PATK per level; **level 5: Armor Break 5 per hit** (after each
  hit that lands); **level 10: a lone target takes 2 hits per hit** -
  checked **once, at the start** (2 enemies at the start = 1 hit each
  even if one dies); **level 15: max 7 repeats**; **level 20: (Extra
  Attack + Cleave) / 3.** Level 20: 195% per hit, 73 MP. **Late-game option (designer, 2026-12-24, not built):** level 10 doubles
  only the first 5 spins, level 15 is max 6 repeats - fine as it is since
  attributes give little Extra Attack; look again in playtest. (Code:
  `Skill(repeat_divisor=, repeat_max=, single_double=)`, `Battle.cyclone`,
  `one_hit` - shared with Sword Combo.)
  **Strategies (confirmed):** ranked by all hits added up (Armor Break
  stacking between hits); Aggressive walks to where it catches the most;
  **Focus uses it only on its target alone, once level 10 is up** (2 hits
  per hit); Guardian, Turtle never; Kiting, Support only to kill.
- **Slash Aura** - Sword Weapon Art, **Mastery 10, MP 30** (2026-12-21):
  "Deal **150% PATK** to targets **2 rows ahead and beyond**" - a wave from
  **2 tiles ahead to the field's edge** (**the tile right in front isn't
  hit**), **aimed** (no diagonal), weapon range doesn't matter, needs 1+
  enemy in it, the user can move first. **Width = half the Cleave**,
  worked like Cleave: 4 Cleave = 2 = **1 column each side**; an odd one
  goes to the side Cleave would pick (the lower-HP enemy; ties to the
  left / upper side, like Cleave - confirmed). **Skill Gains:** +3 MP and +10%
  PATK per level; on every enemy it lands on (after the hit): **level 5
  Stagger 1**, **level 10 Disoriented**, **level 15 Armor Break and
  Shatter 30** (normal rules), **level 20 Slowness**. Level 20: 340%, 87
  MP. (Code: `Skill(wave_from=, disorient=, slow=, hit_shatter=)`,
  `Battle.slash_aura`, `wave_tiles`.)
  **Strategies (confirmed):** ranked by total damage like other area
  skills; **Guardian** spams it for the debuffs: a **Stagger skill from
  level 5**, and **right after Stun from level 10** (Disoriented).
- **Disoriented** (debuff, 2026-12-21): **deals 50% damage** (every hit,
  skills too; a % reduction like Block). **Slowness** (debuff): **-50 EVA**
  (points; the hard cap is 95). Both **end at Cycle End** (designer:
  "everything ends at cycle end"), don't stack, Purify removes them.
  (`Unit.disoriented`, `Unit.slowed`.)
- **Summon Holy Sword** - Sword Weapon Art, **Mastery 15, MP 50**
  (2026-12-21): "Imbues the sword with the Holy Powers of **Fukuta, the
  Sword God**" - a **buff action like Parry** (the whole action) giving
  **Holy Sword State for 3 full Cycles after this one** (cast in Cycle 1
  -> up through Cycle 4's end). **Base: every hit +20% PATK as Bonus
  Damage** (its own tick). Recasting refreshes it; **it ends with the
  battle** (designer may change "ends after a battle" to "after a floor"
  for everything later - review first; keep per battle for now).
  **Skill Gains:** +5 MP per level (**+10 from 19 to 20**: 150 MP at 20);
  **+1 Cycle at 5, 10, 15, 20** (7 at 20); **level 5: Slowness on the
  target before the evasion roll** (every attack); **level 10: other
  skills ignore 50% PDEF** (not Basic Attacks; on what's left after
  Armor Break, like the mod); **level 15: +3 Cleave, +5 Extra Attack**
  (pure stat buffs - Cyclone, Spin Slash, Slash Aura use them); **level
  20: every hit 5% PATK as True Damage** (each hit of a multi-hit, each
  Cleave target, Follow Up...; "kinda broken but it's a level 20 Mastery
  15 skill"). (Code: `Skill(holy_*=)`, `Unit.holy_state`,
  `Battle.unit_cleave`, `holy_bonus_tick`, `holy_plan`.)
  **Strategies (confirmed):** **Aggressive and Focus cast it first when
  the state isn't up** - in the boss room whenever they can, elsewhere
  only if the MP left pays for another skill. **Guardian: an edge case**
  (confirmed idea) - "lots of Low HP allies, and still a lot of enemies
  Slash Aura can hit if I use this": **2+ allies at Low HP** and **Slash
  Aura, with the state's Cleave, would catch 3+ enemies** from where it
  stands, with MP for both (DRAFT numbers: `GUARDIAN_HOLY_LOW_ALLIES`,
  `GUARDIAN_HOLY_ENEMIES`). Turtle, Kiting, Support never. It's
  **Divine-sourced but not a Divine skill** (no once per floor).
- **Fukuta's Holy Light Burst** - Sword Weapon Art, **Mastery 20, Holy
  Sword State - Divine, MP 100** (2026-12-21): "Unleashes Fukuta's
  signature Holy Light: **2500% PATK to ALL enemies** on the battlefield"
  (like Volcano: anywhere, never allies). **Only usable in Holy Sword
  State** (using it doesn't end the state). Each enemy rolls its own
  evasion and crit. **Skill Gains:** +20 MP and +80% PATK per level; on
  **every enemy it hits** (landed) that survives: **level 5 Stun 1 Cycle**
  (immunity applies), **level 10 Unarmored and Barrierless**, **level 15
  Disoriented**; **level 20: fully True Damage** - worked out as usual
  (boosts, crit, Holy Sword's Bonus Damage...), then **no defense and
  nothing reduces it** (Block, Parry, Disoriented...); **only evasion**
  stops it. Level 20: 4020%, 480 MP. ("I'd be surprised if anything that
  isn't a boss survives this one.")
  **Strategies (confirmed):** the Divine rules (boss room; Aggressive at 5+
  enemies; never way overkill; everyone but Turtle to save an ally).
  Aggressive / Focus cast Holy Sword first, then the Burst; **in the boss
  room they keep MP for both** when the Burst is ready (else Holy Sword
  only if the MP left pays for another skill).
  **Balance watch (designer, 2026-12-21; they'll look at it after playtest 1):**
  if the Burst is too broken, the **first lever is losing Holy Sword State
  after use**. Not built - the state stays for now.
- **Puncture** - Spear Weapon Art, **Mastery 1, MP 10** (2026-12-21):
  110% PATK to a target in range, **ignores 10% PDEF**. **Skill Gains:**
  +1 MP and +2% PATK per level; **level 5: Armor Break 30 after the hit**;
  **level 10: Armor Break 20 before the hit** (stacks with the 30: 50
  total, both expire together at Cycle End); **level 15: ignores 20%
  PDEF** (replaces the 10%); **level 20: Skill Extra Attack 2** (see
  glossary). No Armor Break when evaded. Level 20: 148%, 29 MP. (Code:
  `Skill(after_break=, skill_extra_attack=)`.)
  **Strategies (confirmed):** like Sunder (Aggressive / Focus by biggest
  hit, counting the before-hit Armor Break and PDEF ignore; Guardian /
  Turtle never; Kiting / Support only to kill). **Skill Extra Attack's
  meter points aren't counted when ranking** (kept simple).
- **Spear Throw** - Spear Weapon Art, **Mastery 3, MP 12** (2026-12-21):
  160% PATK to a target **with the bow's range** (2 deep, 2 to each side,
  plus the tiles beside; this skill only - the spear's own range is
  unchanged). **Ranged:** Parry Stance takes 50% off it with no counter,
  and **no dagger Follow Up**. **Skill Gains:** +1 MP and +4% PATK per
  level; **level 5: Bleed 20%**; **level 10: ignores 10% PDEF**; **level
  15: repeats 1 time**, **level 20: 2 times** - each repeat a full throw at
  the same target (own evasion and crit, own Bleed); a dead target loses
  the rest; one action; doesn't fill the Extra Attack Meter, and gear's
  Skill Extra Attack adds once per use. Level 20: 236% x 3, 31 MP.
  **Strategies (confirmed):** as usual (Aggressive / Focus by biggest hit,
  all throws counted, Bleed not; Kiting also to save movement; Guardian /
  Turtle never; Support only to kill). (Code: `Skill(attack_range=,
  ranged=, bleed_percent=)`, built on `hit_count`.)
- **Quickening (Spear)** - Spear Weapon Art, **Mastery 5, MP 20**
  (2026-12-22): **+2 Extra Attack for 3 Cycles** - 3 full Cycles after the
  one it's cast in. **Takes the whole action** (like Parry; designer chose
  this over a free action and raised it from 2 Cycles). Recasting refreshes
  it, no stacking, ends with the battle. **Skill Gains:** +2 MP per level;
  **+1 Extra Attack at 5, 10, 15, 20** (+6 at 20); while active: **level 5
  +1 Movement** (counts right away on the cast turn), **level 10 +15 EVA**
  (points, limited by MAX EVA), **level 15 +1 Skill Extra Attack** (every
  skill used while active; casting Quickening never adds any), **level 20
  +1 Extra Attack Extra Attack** (2 with the spear's built-in 1). Level 20:
  58 MP. **Other weapons get their own Quickening later**, as separate
  skills. (Code: `Skill(buff_cycles=, buff_stats=)`, `Unit.buffs` -
  reusable.)
  **Strategies (confirmed):** Aggressive, Focus and Kiting cast it when it
  isn't up and the MP left pays for a damage skill, **unless they can kill
  now** (assumed, like Stealth). Turtle, Guardian, Support: never.
- **Rapid Thrust** - Spear Weapon Art, **Mastery 10, MP 30**
  (2026-12-22): **70% PATK X times** on one target in range; **X = the
  user's Extra Attack** (the full stat, Quickening included; at least 1),
  **capped at 10**. Each hit is its own attack (evasion, crit, on-hit); a
  dead target loses the rest. Uses none of the meter and doesn't fill it;
  Skill Extra Attack adds once per use. **Skill Gains:** +2 MP per level;
  **cap +1 at 4, 8, 12, 16, 20** (15 at 20); **level 5: Armor Break 5 per
  hit** (after it - the next hits benefit); **level 10: +10% of the user's
  DEX on every hit** - part of the hit, before boosts, crit and defense
  (not a Bonus Damage tick: PDEF would eat it); **level 15: +5% CRIT per
  Extra Attack** - **all of it, not the capped X**; **level 20: Bleed 20%
  on every hit, and +50% CRIT DMG on a Bleeding target** (any Bleed counts,
  but only this skill benefits; a fresh target Bleeds after the 1st hit).
  Level 20: 70% x 15, 68 MP. **Crit Staggers add up per hit: the lockdown
  is intended.** (Code: `Skill(extra_attack_hits=, crit_per_extra_attack=,
  dex_damage_percent=, bleeding_crit_damage=)`, `Skill.for_user`.)
  **Balance watch:** if it's too broken, the level 15 CRIT counts **the
  capped X** instead of all the Extra Attack.
  **Strategies (confirmed):** the usual, all hits added up (Aggressive /
  Focus when it's the biggest; Kiting to kill or save movement; Support to
  kill; Guardian / Turtle never).
- **Pierce the Heavens** - Spear Weapon Art, **Mastery 15, MP 45**
  (2026-12-22): **1000% PATK per Heaven-Pierce-Stance (HPS)** on the user,
  as **one hit** (one crit roll, PDEF once) on one target in spear range.
  **Using it takes all the HPS** (evaded too); can't be used at 0. **HPS:
  +1 every time the Extra Attack Meter fills**, whatever filled it, **max
  5** (more are lost) - only while this skill is unlocked and a spear is
  equipped. Kept until used or the battle ends; battles start at 0; not a
  debuff or Purify matter. A fill from its own Skill Extra Attack counts
  for the next use. **Skill Gains:** +3 MP and +30% PATK (per HPS) per
  level; **level 5: Bleed** 20%; **level 10: ignores 50% PDEF**; **level
  15: can't be evaded**; **level 20: ignores 100% PDEF** instead (not True
  Damage: Block and Parry still work). Level 20 at 5 HPS: 7850% for 102 MP
  - intended, as it's single target (Holy Light Burst hits everyone).
  (Code: `Skill(stance_max=)`, `Unit.hps`, `Unit.fill_meter`.)
  **Strategies (confirmed):** Aggressive / Focus save it for 5 HPS unless
  it kills sooner; Kiting / Support only to kill; Guardian / Turtle never.
  **MP reserve (confirmed 2026-12-22):** from **the start of
  battle**, Aggressive / Focus keep the MP for 1 cast (Quickening leaves it too). **Overridden**
  when the other skill kills, when the other skills kill the target before
  the HPS would be full, or when Pierce at 5 HPS would be **majorly
  overkill** (over 3x the target's HP - DRAFT, `STANCE_OVERKILL`). Pierce
  itself is never used when it's majorly overkill and something else kills
  the target.
  It first started at 1 HPS, but skills don't fill the meter, so the MP was
  gone before the 1st HPS: 0 casts in boss simulations (160 MP). From the
  start: 1 cast, and a 24-54% faster kill. (Code: `RESERVE_FROM_HPS`.)
- **Irene's Divine Spear Dance** - Spear Weapon Art, **Mastery 20,
  Divine, MP 70** (2026-12-22): **45 hits on one target** in spear range,
  each its own attack (evasion, crit, on-hit); a dead target loses the
  rest. % PATK: hits **1-5: 120, 6-10: 180, 11-15: 240, 16-20: 300**
  (ignores 50% PDEF), **21-25: 300** (can't be evaded), **26-30: 350**
  (can't be evaded, ignores 100% PDEF), **31-45: 200 as True Damage**
  (can't be evaded; can crit). 10,450% in all.
  **Irene's Favour:** gained on **every Extra Attack Meter fill** once this
  skill is unlocked, at full HPS too. **Needs 10 to cast, capped at 20; at
  20 the skill costs 0 MP.** Casting uses it all. **Never lost otherwise**
  (only overflow past 20): it lasts the **whole run**, until a party wipe
  or clearing floor 100.
  **Skill Gains:** +10 MP per level, +70 from 19 to 20 (250 at 19, 320 at
  20); no PATK per level. Ignores 100% PDEF: **hits 16-20 at level 5,
  21-25 at 10, 1-15 at 15**. **Favour x2 at 10, x3 at 20**. **Level 20:
  no hit can be evaded and all crit** (so Stagger 45 - intended).
  (Code: `Skill(dance=, favour_min=, favour_max=, favour_rate=)`,
  `Character.irene_favour`.)
  **Strategies (confirmed):** **everyone uses it, at 20 Favour**, never
  when it's majorly overkill (over 3x the target's HP); in any room, not
  just the boss room. Timing: Aggressive / Focus by damage as usual;
  **Guardian to save an ally** at Low HP, from a boss or from an enemy that
  could kill them in one hit. *Assumed:* Kiting and Support (after heals)
  as soon as they can, on the highest-HP enemy; Turtle the same from its
  own tile, after Aggro and Parry; a lone Guardian as soon as it can.
  **Early save (confirmed):** at **10-19 Favour** everyone but Turtle casts
  it for its MP when it kills an enemy that could kill a Low HP ally in one
  hit and nothing else would kill it (the Divine save rule).
- **Skill review (2026-12-22)**, axe / sword / spear. Fixed: (1) crit
  averages of Rapid Thrust, Sword Combo and Cyclone ignored the Armor Break
  between hits, so they were ranked far too high against high PDEF; (2) a
  user who dies to its own attack (Thorns, Explosive Attacks) kept hitting -
  now the rest of the skill, the Final Hit and Follow Up are lost;
  (3) estimates left out Holy Sword's level 20 True Damage.
- **Basic Attack first (designer, 2026-12-24), every strategy:** with **10 or
  more Extra Attack**, a character that wants to use a skill makes a **Basic
  Attack first** and uses the skill on the Extra Attack it earns (a skill doesn't
  fill the meter, so going first threw those Extra Attacks away). Golem, Earth
  Wall, Ocean, Launcher, Stormwinds and Wind Barrier may now be cast on an Extra
  Attack too. The skill goes first if no enemy can be Basic Attacked from where
  it stands or where the skill is used (Aggressive and Focus also walk up to
  one). Not for axes and bows (no meter) or bonus actions. **Assumed exceptions:** in
  Stealth (the guaranteed Backstab is kept for the skill), and the last Basic Attack of Optika's Divine
  Barrage. (`Battle.opener`)
- **No idling (designer, 2026-12-24):**
  1. **Guardian:** of the tiles that block equally well, it takes one it can
     **attack from**.
  2. **Units turn around:** weapon range reaches **ahead, behind and to both
     sides**, for the party, enemies, skills and heals (`battlefield.tiles_around`).
     Walls still block. Assumed: turning doesn't change Backstab, which still
     goes by the side the target faces.
  3. **A target that can't be reached:** if every tile it could attack its
     target from is taken or cut off (or it can't move), it attacks **someone
     else in reach** instead: Focus the highest HP, enemies the lowest HP. The
     old target stays its target and it goes back once there's a way. If it can
     still walk toward the target, it walks. **An enemy under Aggro never
     switches** (designer): cut off from the taunter, it attacks nobody that turn. (`Battle.stuck`, `cut_off`, `approach`)
  4. **Kills go to Basic Attacks:** a skill is only used for a kill if no Basic
     Attack gets the same kill (Aggressive: as many kills), and its MP rules
     allow it. Also breaks a Spinning Strike chain. A Guardian's Stun / Stagger
     skill that also hits enemies who survive stays a skill. (`Battle.basic_kill`)
- **Skill audit (2026-12-24)**, every skill built so far: numbers and effects
  checked against the designer's own messages at levels 1, 5, 10, 15 and 20, then
  cast live. Fixed: (1) **Heavy Strike and Boulder Crush Staggered / Stunned a
  target that evaded**; now only on a hit, like every other skill; (2) **a unit
  walking to a target it can't reach stopped beside whoever stood in the way** (a
  boss could do nothing all battle): a tile someone stands on no longer counts as
  a place to attack from; (3) **Guardians didn't count the tile they stand on as
  blocked** when picking where to block.
- **Skill Extra Attack counts attack skills, and Parry on its
  counterattack** (designer, 2026-12-22). Taunt, heals, Stealth and buffs
  add nothing, nor does casting Parry. The counterattack isn't on the
  user's turn, so if it fills the meter, the Extra Attack (and HPS /
  Favour) comes at the meter's next gain, like Follow Up. *Assumed:*
  Vengeance Parry (a gear effect, not a skill) adds nothing.
- **Aimed Shot** - Bow Weapon Art, **Mastery 1, MP 14** (reworked 2026-12-22):
  "Deal X Bow Attack to the target", **X = 150% x (1 + (Barrage stacks / 4) x
  (Barrage Save / 2) x (Barrage Gain / 4))** (Save / 2 since 2026-12-24, when
  Extra Attack began to raise all three; only the total is rounded). (The 1 + was added because base bows
  have 0 Save: it would deal 0%.) Stacks as they are when it's used, Save and
  Gain with buffs. **Skill Gains:** +1 MP and +4% per level (on the 150%,
  before the multiplier); **level 5: Armor Break 30 (P bow) / Shatter 30 (M)**
  after the hit; **10: Disoriented** after the hit; **15: Bleed (P) / Burn
  (M)** 20%; **20: ignores 20% of DEF.** Level 20: 226%, 33 MP. The bow's
  type is checked once, on dungeon enter. Sama's Bow does both sides, each
  from its own half. A fire quiver Burns already: the M bow's Burn doesn't
  stack with it; a P bow gets Burn and Bleed. (Code: `Skill.for_bow`,
  `Skill.with_barrage_power`, `tests/test_rpg_bow_skills.py`.)
  **It uses none of Optika's Divine Barrage's 3 Basic Attacks: abusable on
  purpose** (designer: it takes a lot of MP). Level 20 with every buff, before
  Extra Attack: Cap 2 about 11,400%, Cap 8 about 24,000% per shot.
  **Strategies:** Aggressive, Focus when it beats the Barrage attack it
  delays; in Divine Barrage they build stacks first, then only shoot, never
  spending the last Basic Attack while shooting does more
  (`Battle.blessed_shots`), and keep MP for 2 shots (`BLESSED_SHOTS`, DRAFT).
  Kiting by its own skill rule; Support only to finish an enemy; Guardian
  from level 10 (Disoriented, right after Stun, like Slash Aura); Turtle
  never.
- **Focus (Bow)** - Bow Weapon Art, **Mastery 3, MP 15** (2026-12-22): **+1
  Barrage Gain for 3 Cycles** (3 full Cycles after the one it's cast in;
  refreshes, no stacking, ends with the battle). **Can be a bonus action for
  2x MP.** **Skill Gains:** +2 MP per level; while active: **level 5 +10
  CRIT; 10 +25 CRIT DMG; 15 +2 Extra Attack; 20 +2 Barrage Gain in total and
  +20 CRIT instead** (CRIT DMG and Extra Attack stay). Level 20: 53 MP, 106 as
  a bonus action. Its Gain counts for Aimed Shot; a "Max Barrage
  Gain" weapon still limits it. Not the Focus strategy: the skill is always
  written "Focus (Bow)". (Code: `Unit.barrage_stats`, `Battle.bonus_plan`,
  `turns_to_kill`.)
  **Strategies (confirmed):** Aggressive, Focus, Kiting, when it isn't up: as
  a bonus action if the MP left pays for a damage skill, else as the turn's
  action only if the target dies sooner with it. Not when they can kill now
  (assumed, like Quickening). Turtle, Guardian, Support: never.
  *Watch:* Gain does nothing at Cap 2, so levels 1-4 give base bows nothing.
- **Sharpshooter** - Bow Weapon Art, **Mastery 5, MP 20** (2026-12-22): **+25
  CRIT and +30 CRIT DMG for 3 Cycles** (timed like Focus (Bow)). **Can be a
  bonus action for 2x MP.** **Skill Gains:** +2 MP per level; **+5 CRIT DMG at
  5, 10, 15, 20** (50 at 20); while active: **level 5 +1 Barrage Cap; 10 +10%
  PATK (P bow) / MATK (M) / both (P/M)**, added to the other % PATK / MATK;
  **15 +2 Barrage Cap instead; 20 +10 CRIT** (35 in total). Level 20: 58 MP,
  116 as a bonus action. When it ends, stacks above the normal Cap are lost.
  (Code: buff stats `barrage_cap`, `bow_attack_percent`.)
  **Strategies (assumed the same as Focus (Bow)):** Aggressive, Focus,
  Kiting. With MP for only some of the bow buffs, the one that saves the most
  turns per MP goes first (`Battle.turns_to_kill`).
  *Watch:* at level 20 with lots of MP, both buffs together make a Cap 2 bow
  about 3x as fast on a boss (222 MP for both as bonus actions).
- **Arrow Rain** - Bow Weapon Art, **Mastery 10, MP 40** (2026-12-22): "Deal
  200% Bow Attack to a 3x3 area in range **X times**; X = **current Barrage
  stacks / 2**" (rounded down; whoever the stacks are on; X = 0 can't be
  used). The center is any tile in range, empty ones too. Every hit rolls its
  own evasion and CRIT on every enemy; a dead enemy loses the rest.
  **Skill Gains:** +3 MP per level; **level 5: Armor Break 40 (P) / Shatter
  40 (M)** after each hit, stacking; **10: X +1, and +1 Skill Barrage; 15:
  Bleed (P) / Burn (M)** per hit; **20: X +1 more, +50% Bow Attack.** Level
  20: 250%, 97 MP. **Barrage:** kept only if the Barrage target was in the
  area; else reset to Save, now on the middle tile's enemy (no one there: the
  lowest-HP enemy hit, assumed).
  (Code: `Skill(rain_per_stacks=, rain_extra=)`, `Battle.arrow_rain`.)
  **Strategies (confirmed):** Aggressive by total damage; Focus when it's the
  best on its target; Kiting, Support only to kill; Turtle, Guardian never.
  **Added after simulating:** Aggressive / Focus use it on a single enemy
  only with enough MP left for Focus (Bow) and Sharpshooter for the rest of
  the fight; Kiting / Support not for a kill a Basic Attack gets too.
- **Kiting and Support** prefer the skill with more kills at equal movement
  (2026-12-22, every weapon).
- **Skill Barrage** (stat exception, 2026-12-22, like Skill Extra Attack):
  Barrage stacks a skill adds **after** it's used, up to the Cap. Only skills
  that say so (Arrow Rain), and only by using that skill.
- **Arrow of Optika** - Bow Weapon Art, **Mastery 15, MP 25** (2026-12-22):
  "Channel the powers of Optika, The Bow Goddess": **+1 Barrage Save for 3
  Cycles** (timed like Focus (Bow)). **Can be a bonus action for 2x MP.** Not
  Divine. **Skill Gains:** +5 MP per level; while active: **level 5 +2
  Barrage Cap; 10 +1 Barrage Gain; 15 +3 Barrage Cap instead; 20 +2 Barrage
  Save in total.** **Level 20 also gives +1 Minimum Barrage, always on** while
  the skill is owned. Level 20: 120 MP, 240 as a bonus action.
  **Strategies (assumed the same as Focus (Bow)):** Aggressive, Focus,
  Kiting; not on a lone enemy while it only gives Save (levels 1-4). With MP
  for only some of the buffs, the most turns saved per MP goes first.
- **Optika's Divine Barrage** - Bow Weapon Art, **Mastery 20 - Divine, MP
  70** (2026-12-22): needs **Arrow of Optika State** when cast (it can run out
  after). **3x Barrage Cap, +5 Barrage Gain, +5 Barrage Save for the next 3
  Basic Attacks**; what's left is lost at the end of the floor. (Designer cut
  it down from "until the end of the floor": massively broken.) Uses the
  turn, no bonus action. **3x is only the bow's own Cap (gear included)**;
  Sharpshooter, Arrow of Optika and its own +5 are added after. "Max Barrage
  Gain" still limits Gain. **Skill Gains:** +10 MP per level; **level 5:
  attacks ignore 100% of DEF; 10: attacks can't be evaded, Gain and Save +6;
  15: +5 Barrage Cap; 20: Gain and Save +7, and every Basic Attack hit deals
  its damage again as Bonus Damage** (P/M by the bow; not skills). "Attacks" =
  Basic, Extra Attacks and skills. Level 20: 260 MP.
  **An Extra Attack uses 1 of the 3** (confirmed 2026-12-22). **Assumed:**
  skills use none, but get the Cap, DEF and evasion parts meanwhile.
  (Code: `Skill(blessing=, blessing_attacks=)`, `Unit.blessing`,
  `Character.divine_barrage`.)
  **Strategies:** Aggressive, Focus, Kiting keep MP for it and Arrow of
  Optika on the whole floor and use it in the boss room; elsewhere only when
  an enemy could kill a Low HP ally in one hit. Never way overkill
  (`DIVINE_OVERKILL`). Turtle, Guardian, Support never. **Added after
  simulating:** they wait until the Barrage on the boss is full (else the 1st
  of the 3 is weak), skip it if the target dies in about 2 turns, and without
  MP for everything (or for an Aimed Shot after it) use it only if it saves
  more turns per MP than the best buff. If it's too strong: lower the level 20 bonus first.
- **Minimum Barrage** (term, 2026-12-22): stacks a bow user **always has at
  least**, even before its first action. +1 = 2 stacks on turn 1: the first
  Basic Attack on any target hits twice (assumed: 2, not 3) and Arrow Rain can
  be used at once. A switch or reset never goes below it. (Code:
  `Unit.barrage_floor`, `BarrageTracker.next_hits`.)
- **Bonus action** (term, 2026-12-22): **doesn't use the turn.** Before the
  normal action; it counts right away. Only skills that say so. **Several
  different ones can be used in the same turn** (designer), each for its MP.
  (Code: `Skill(bonus_action=)`, `Plan(bonus=)`.)
- **Bow skills and Barrage, Aggressive / Focus (confirmed 2026-12-22):** they
  use a bow skill only if it **kills**, or **beats the Barrage attack it
  delays** (the last Basic Attack that target would take: full stacks on a
  boss, fewer on a weak enemy). Divine skills keep their own rules. (Code:
  `Battle.keep_barrage`.) *Watch:* Aimed Shot is then rarely used with a high
  Barrage Cap, so it levels slowly; scaling with Cap would fix that.
- **Staff skills unlock at Element Mastery 1, 5, 10, 15, 20** (designer,
  2026-12-22): no Mastery 3 skill, so 5 per element, 1 less than the other
  weapons. Order: fire first.
- **Fireball** - Fire Spell, **Fire Mastery 1, MP 15** (2026-12-22): "Deal
  130% of MATK to a target in range." **Skill Gains:** +2 MP and +4% MATK per
  level; **level 5: 25% of its damage Burns instead of 20%; 10: Scorch (1
  turn); 15: +20% damage against Scorched enemies; 20: its Scorch lasts 1 more
  Cycle.** Level 20: 206%, 53 MP. **Burn %: the highest wins, always** (skill or
  Mage Adept's Fire affinity; never added). The +20% is only Fireball's own and
  multiplies with Scorch (1.5x). **Intended:** a lone mage's Scorch ends
  before its next cast, so level 15 is for a 2nd fire mage or Extra Attacks
  until level 20. (Code: `Skill(burn_rate=, scorch=, scorched_damage=)`,
  `tests/test_rpg_fire_skills.py`.)
  **Strategies (confirmed):** Aggressive, Focus when it beats Bolt; Kiting by
  its own skill rule; Support only to finish an enemy; Turtle, Guardian never.
- **Burning Ground** - Fire Spell, **Fire Mastery 5, MP 25** (2026-12-22):
  "Deal 120% of MATK to a target in range, then leave a burning ground on its
  tile" for **5 Cycles** (gone at battle end). **At each Cycle Start** after
  the cast it hits the enemy standing on it for the same damage, then ticks
  down: 6 hits at most. Nothing for walking over it; no friendly fire.
  **Ground hits can't be evaded** (the cast can). They have their own CRIT,
  Burn, Shatter and Scorch bonus, cost no MP, aren't a skill use or an attack
  (no Parry, no Thorns). Caster stats and Skill Level are as at the cast, and
  it goes on if the caster dies. One fire per tile: a new one replaces it; no
  limit on tiles. **Skill Gains:** +3 MP and +5% MATK per level; **level 5:
  +30% against Scorched enemies; 10: Shatter 20 after each hit; 15: 1 tile
  more, next to the target (no diagonal; can be empty), hit and set on fire
  too; 20: 50% of its damage Burns.** Level 20: 215%, 82 MP. (Code:
  `Battle.ground_ticks`, `Ground`, `Plan.extra_tile`.)
  **Enemies try to get off burning tiles** (attack from another tile, or step
  off after): each notices it with a **50% chance per turn** (confirmed
  2026-12-22, `GROUND_AVOID_CHANCE`; every enemy has 3+ Movement, so at 100% the ground
  almost never hits).
  **Strategies (confirmed):** Aggressive, Focus count the cast plus the ground
  hits they expect (trapped enemies, or ones already in reach of someone);
  no recast on a tile burning 2+ more Cycles unless it kills. The 2nd tile:
  another enemy's, else the target's way out toward the party (a trap).
  Kiting, Support to kill; Turtle, Guardian never.
- **Meteor** - Fire Spell, **Fire Mastery 10, MP 50**
  (2026-12-22): "Deals 250% of MATK to a 3x3 area selected in range." Not the axe's
  Meteor Strike (or its True Meteor). The center can be
  any tile in range, empty ones too; every enemy has its own evasion and CRIT.
  **Skill Gains:** +5 MP and +10% MATK per level; **level 5: +50% against
  Scorched enemies; 10: Stagger 2 on every enemy hit; 15: 40% of its damage
  Burns; 20: 100% MATK more as Bonus Damage** (its own tick: MDEF again, no
  CRIT, not raised by the +50%, but Scorch's +25% and Burn count it). Level
  20: 440% + 100%, 145 MP. (Code: `Skill(landed_stagger=, bonus_percent=)`.)
  **Strategies (assumed, like Arrow Rain and Slash Aura):** Aggressive by
  total damage; Focus when it's the best on its target; Kiting, Support to
  kill; Guardian from level 10 (Stagger); Turtle never.
- **Husna's Primordial Flame** - Fire Spell, **Fire Mastery 20 - Primordial,
  MP 150** (2026-12-22). **Primordial = Divine** (once per floor), only the
  name differs. "Deals 500% of MATK to a target in range, then drops a burning
  ground on its tile" that **spreads at each Cycle End to the 8 tiles around
  each burning tile** (4-7 Cycle Ends for the whole field) and hits for **half
  of the skill's damage at each Cycle Start**. It never runs out: it ends with
  the battle or at full coverage. **The whole battlefield on fire: 5000% of
  MATK to all enemies, once, and the fire goes out** for that battle. The
  5000% doesn't grow with Skill Level; it's fire damage, can CRIT, can't be
  evaded. Otherwise Burning Ground's rules (enemies only, no evasion, stats as
  at the cast, burns on if the caster dies, 50% notice chance). It replaces
  normal Burning Ground; a normal one can't replace it.
  **Skill Gains:** +15 MP and +25% MATK per level (+30 and +50% from 19 to
  20); **level 5: Scorch; 10: Barrierless (after the hit); 15: ignores 100% of
  MDEF; 20: after the cast, every later battle on that floor starts with 1
  random tile on this fire** (caster dead or alive; it can reach the 5000%
  again). 5, 10 and 15 count for the ground hits and the 5000% too. Level 20:
  1000%, 450 MP. (Code: `Battle.spread_fire`, `primordial_plan`,
  `Character.primordial_fire`, `Skill(primordial=, flood_percent=,
  ground_returns=)`.)
  **Strategies (confirmed):** Aggressive, Focus in the boss room; from level 20
  in the floor's first battle, so the later ones get the fire; never way
  overkill (`DIVINE_OVERKILL`). Everyone but Turtle to save an ally.
  Assumed: the target nearest the middle columns first (Focus: its own
  target), and below level 20 not when one action can end the battle.
- **Aggressive and Focus count expected Burn as damage** (any fire attack, not
  as a kill; 2026-12-22). (Code: `Battle.burn_estimate`.)
- **Scorch** (debuff, 2026-12-22) - **+25% damage taken from fire hits (anyone's)
  and from Burn ticks**, before MDEF. Applied after the hit.
  Doesn't stack. Unlike other debuffs it ends at **the end of the target's own
  turn** (not Cycle End), so its next Burn tick is boosted. A stunned turn
  counts; the one that lasts longer stays; Purify removes it. Adds to Earth's
  mark: +10% and +25% = +35% (assumed). (Code: `Unit.scorched`.)
- **Bleed is 20%** unless a skill says otherwise (designer, 2026-12-22).
- **Bleed** (debuff, 2026-12-21) - **like Burn, its own pool:** this % of
  the damage dealt pools on the target (from every source); at **its next
  Turn Start** it takes the pool as one tick, then it empties. **Physical:
  PDEF reduces it** (at least 5%). Purify removes it. (`Unit.bleed`)
- **Barrierless** (debuff, 2026-12-21): **MDEF 0** - Unarmored's MDEF
  twin; after the hit, until Cycle End, Purify removes it.
  (`Unit.barrierless`)
- **Divine** (2026-12-21) - an **ultimate skill: usable once per floor**
  (`Skill.divine`, `Character.divine_used`; reset when a run starts).
  **Strategies (confirmed 2026-12-21):** **Aggressive and Focus save it
  for the boss room.** **Aggressive also uses it in a normal battle when
  the Final Hit catches at least 5 enemies.** **Never when it's way
  overkill** - "aggressive, not insane": no ultimate on floor 1 - DRAFT:
  damage over **3x the HP of the enemies it hits** (`DIVINE_OVERKILL`;
  boss room too). (`Battle.divine_ok`.)
  **Saving an ally (confirmed): every strategy but Turtle** (Aggressive,
  Focus, Guardian, Kiting, Support) spends it when it **kills an enemy
  that could kill an ally at Low HP with one hit, and nothing else the
  unit can do kills that enemy** - before its normal choice, after
  Support's heals (`Battle.save_plan`). Turtle: never. Otherwise Guardian,
  Kiting and Support never use it (axes on them are a niche build).
- **Varusa's Divine Form** - **STR doubled** (all of it: allocated + gear)
  and **Heavy Hitter triggers twice** (2 Heavy Hitter ticks per hit);
  **lasts the whole floor** (`Character.divine_form_floor`).
- **Mastery levels (2026-12-21):** **20 is the last Weapon Arts skill
  level** (main line). **Max mastery is probably 50**; past 20 it only
  gives stat bonuses - **to be talked about later**.
- **Unarmored** (debuff, 2026-12-21): **the target's PDEF is 0.** Applied
  **after the hit** (that hit doesn't benefit). Lasts **until Cycle End**,
  like Armor Break. Purify removes it. (`Unit.unarmored`)
- **Crits in strategy estimates (confirmed 2026-12-21): the average.**
  When a strategy ranks plans by damage (Aggressive, Focus), every hit
  counts as **no-crit damage + CRIT chance x what a crit adds** (CRIT =
  the stat + the skill's own bonus + Hidden Blade on a Backstab, capped
  at 100%). Only with **positive CRIT DMG**; enemies never crit. **Kills
  only count no-crit damage** - never a lucky crit. Every attack, not
  just Sunder. (`Battle.crit_rate`, `crit_ratio`, `ranking_damage`.)
- **Skill strategy wiring is done skill by skill** (designer, 2026-12-21):
  each new skill gets talked through for how every strategy uses it.
- **Push** - Water Spell, **Water Mastery 1, MP 15** (redone 2026-12-23; was
  80%, straight lines only): "Deals 120% of MATK as damage to the target in
  range and deal 1 knockback based on the user's position." **Any target in
  range**; the push goes away from the caster, never diagonally: a diagonal
  target is pushed along the longer distance, a tie goes up / down (confirmed;
  `combat.push_side`). **Skill Gains:** +2 MP and +4% MATK per level;
  **level 5: Waterlogged, after the push; 10: +50% damage to Waterlogged
  enemies; 15: Knockback +1; 20: Waterlogged goes on before the hit**, so the
  same cast gets the +50% and the wall damage. Level 20: 196%, Knockback 2,
  53 MP. **Strategies (confirmed):** Aggressive and Focus count the wall
  damage, Kiting and Support use it to kill, Guardian as knockback CC, Turtle
  never.
  (Examples from the 3-row field: top = enemy start row, middle = middle
  row, bottom = party start row.) Caster bottom col 5, enemy middle
  col 5 -> enemy to top col 5. Caster middle col 6 -> enemy to middle
  col 4; a unit on middle col 4 blocks it (no push), one on col 3
  doesn't.
- **Gust** - Wind Spell, **Wind Mastery 1, MP 15** (redone 2026-12-23; was
  12 MP, 60%): "Deals 90% of MATK as damage to 3 tiles in front of the caster":
  **the tile in front and the two beside it**, pointed at the target like
  knockback (target to the caster's left -> the 3 tiles of the column on its
  left), never diagonal. Each enemy its own evasion and CRIT. **Skill Gains:**
  +2 MP and +3% MATK per level; **level 5: Shatter 5 after the hit; 10:
  Windswept; 15: -5 MP; 20: its Windswept lasts 1 more Cycle.** The -5 MP is a
  flat reduction for this skill only, with the gear's flat reduction (before
  any %). Level 20: 147%, 48 MP. (Code: `Skill(windswept=, mp_cost_flat=)`.)
  **Strategies (confirmed):** Aggressive by total damage; Focus when it's the
  best on its target; Kiting, Support to kill; Guardian from level 10, only on
  enemies that have a skill (and, assumed, not when it's already delayed; after
  Stun, Stagger and Knockback); Turtle never.
- **Wind Blades** - Wind Spell, **Wind Mastery 5, MP 30** (2026-12-23):
  "Deals 100% of MATK as damage to a target 3 times" (was 140% for 20 MP, changed the same
  day: too strong for its MP; still strong, as **the only planned single target
  wind skill**). Each hit is its own
  attack (evasion, CRIT, MDEF); a dead target loses the rest. **Skill Gains:**
  +2 MP and +4% MATK (every hit) per level; **level 5: Windswept at the skill's
  end; 10: +30% against Windswept enemies; 15: Shatter 25 before every hit
  that lands; 20: 5 hits.** Level 20: 5 x 176%, 68 MP. The first hit sets off
  an old Windswept; its own new one goes on after the last hit (if any
  landed). **Assumed:** the +30% is checked when the skill starts and counts
  for every hit. (Code: `Skill(windswept_damage=, hit_shatter=)`,
  `Battle.rolled_hits`.)
  **Strategies (assumed, like Gust):** Aggressive by total damage; Focus when
  it's the best on its target; Kiting, Support to kill; Guardian from level 5
  (Windswept); Turtle never.
- **Wind Barrier** - Wind Spell, **Wind Mastery 10, MP 35** (2026-12-23): a
  barrier of wind around **the caster or an ally in the staff's range** for
  **3 full Cycles after this one** (ends at Cycle End, or with the battle).
  "Like a Parry that lasts 3 Cycles": **every melee enemy attack that lands on
  them (Basic Attack or skill) deals 110% of the caster's MATK back; ranged
  ones don't trigger it**, nor evaded ones or damage over time. It's wind
  damage: MDEF reduces it, it sets off Windswept, **can't CRIT**, and can be
  evaded below level 20. Not an attack (no meter, no on-hit effects); the
  caster gets the credit. MATK and Skill Level are as at the cast; **it's gone
  if the caster dies**. One per person, a recast refreshes it; several allies
  can have one. It uses the turn. **Skill Gains:** +3 MP and +4% MATK per
  level; **level 5: the ally takes 20% less damage** (multiplies with Block and
  Parry; assumed: every attack, ranged too)**; 10: Shatter 15 and Armor Break
  10 on the attacker, after the damage; 15: +1 Movement; 20: its damage can't
  be evaded.** Level 20: 186%, 92 MP. (Code: `Barrier`, `Battle.barrier_hit`,
  `barrier_plan`, `likely_target`.)
  **Strategies (confirmed):** Support after healing, never at 25% MP or less,
  on the ally most likely to be attacked: the one holding Aggro, else the one
  most enemies are after (they keep a target until it dies, then take the
  lowest HP; "the closest to the enemies" was tried first and missed).
  Guardian after CC, on the same one (confirmed 2026-12-23; the ally it
  protects often isn't the one attacked).
  Turtle on itself. Aggressive, Focus, Kiting never. Not cast (assumed) while
  one is up, or below level 5 when no enemy is melee.
- **Typhoon** - Wind Spell, **Wind Mastery 15, MP 50** (2026-12-23): "Creates
  a Typhoon on the battlefield, dealing 100% of MATK to all enemies" (never
  allies). **3 hits in total (confirmed): 100% at the cast, 200% at the next
  Cycle Start, 300% at the one after**; it's up until the end of that 3rd
  Cycle. Every enemy rolls its own evasion on every hit (nobody can walk out
  of it), and each hit can CRIT. MATK and Skill Level are as at the cast; it
  goes on if the caster dies and ends with the battle. The later hits cost no
  MP and aren't an attack or a skill use (no Thorns). **One per caster**: a
  recast starts over; two wind mages can each have one. **Skill Gains:** +5 MP
  and +5% MATK (the base, so every hit) per level; **level 5: Windswept, which
  doesn't end at Cycle End while the typhoon is up** (set off by something
  else, the next hit puts it back; its own hits set it off, then put it back);
  **10: Stagger 1 if the enemy was already Windswept before the hit; 15:
  Disoriented; 20: Slowness** (after each hit, until Cycle End). Level 20:
  195 / 390 / 585%, 145 MP. (Code: `Typhoon`, `Battle.typhoon_ticks`,
  `Skill(typhoon_hits=, windswept_stagger=, landed_slow=)`.)
  **Strategies (confirmed):** Aggressive, Focus count the later hits as damage
  (never kills); no recast while it's up (**assumed: once its 3rd hit is done,
  a recast is fine**); Kiting, Support to kill; Guardian from level 5; Turtle
  never.
- **Acva's Primordial Stormwinds** - Wind Spell, **Wind Mastery 20 -
  Primordial, MP 200** (2026-12-23; was 100, raised "for now" the same day: by
  far the strongest defensive skill). Once per floor (Primordial = Divine). A
  stormcloud over the battlefield **for the rest of the floor**, later battles
  too, **even if the caster dies**; MATK and Skill Level are as at the cast. It
  can be up together with a Typhoon. **While it's up, every enemy is always
  Windswept, Disoriented, Sluggish and Slowed** (new enemies from the start of
  the battle), and **Windswept's once-until-used limit is gone: every wind hit
  delays the enemy's skill by 1 more turn**, so enough wind locks it for good
  (intended). **The strike: the highest-HP enemy takes 300% of MATK, ignoring
  50% of MDEF, at the cast and at every Cycle Start.** It can CRIT and be
  evaded, stays 300% at every level, and is a wind hit too: a lone boss never
  gets to use its skill (confirmed).
  **Skill Gains:** +10 MP and +2.5% MDEF ignored per level (+20 and +5% from 19
  to 20); **level 5: Stagger 2 on every enemy at every Cycle Start; 10: the
  strike Stuns** (normal rules: not in the Cycle right after one, immune
  bosses never)**; 15: allies +3 Movement; 20: allies +45 MAX EVA and +95 EVA**
  (95%, the hard cap). Level 20: 100% of MDEF ignored, 400 MP. (Code: `Storm`,
  `Battle.storm_ticks`, `storm_plan`, `Character.primordial_storm`.)
  **Strategies (confirmed):** everyone but Turtle casts it as early on the
  floor as possible (Support heals first), not when one action can end that
  battle. Assumed: nor when its strike alone is way overkill
  (`DIVINE_OVERKILL`).
- **Sluggish** (debuff, 2026-12-23) - **halves Movement**, after Stagger,
  rounded down (rounding assumed: 4 with Stagger 2 -> 1). From Stormwinds and
  Summon Ocean; ends at Cycle End otherwise. (`Unit.sluggish`)
- **Water Ball** - Water Spell, **Water Mastery 5, MP 30** (2026-12-23):
  "Deals 140% of MATK as damage to a 3x3 area in range. All enemies hit will be
  pushed outside of the damage range." The center can be any tile in range,
  empty ones too; enemies only, each its own evasion and CRIT; an evaded hit
  does nothing else to that enemy. **The push goes away from the center tile**
  (not the caster, so it can push enemies towards the party): **the outer 8 go
  1 tile straight out, corners diagonally** (the only diagonal push so far);
  **the enemy on the center goes 2 tiles in a random one of the 8 directions**,
  walls included. The outer ones move first. A blocked push stops as usual; a
  diagonal step counts as 1 tile for Waterlogged.
  **Skill Gains:** +3 MP and +4% MATK per level; **level 5: Stagger 1 on every
  enemy hit; 10: Waterlogged, after the push; 15: double damage to the enemy on
  the center tile** (the hit, not the wall damage)**; 20: that enemy is Stunned
  1 Cycle** (normal rules). Level 20: 216% (432% in the center), 87 MP. (Code:
  `Skill(scatter=, center_percent=, center_stun=)`, `Battle.scatter_push`.)
  **Strategies (confirmed):** Aggressive by total damage, Focus when it's the
  best on its target, Kiting and Support to kill, Guardian as CC (its Stun
  first at 20), Turtle never. The center's wall damage counts as the average of
  the 8 directions, never as a sure kill. Guardian never picks a center that
  pushes an enemy closer to the party, Kiting and Support avoid it.
- **Water Jet** - Water Spell, **Water Mastery 10, MP 45** (2026-12-23):
  "Deals 200% of MATK as damage 2 times. Each hit will knockback the target
  once." One target in range; every hit has its own evasion, CRIT and MDEF, and
  pushes 1 tile away from the caster if it lands (direction like Push).
  **Skill Gains:** +3 MP and +8% MATK per level; **level 5: Waterlogged on
  every hit, after its push**, so the second hit's push counts it; **10: if the
  FIRST hit lands, the others can't be evaded** (if the first is evaded, the
  rest roll as normal, even once a later one lands)**; 15: 3 hits; 20: its own
  pushes deal 120% of MATK per tile through Waterlogged instead of 80%.** Level
  20: 352% x 3, 102 MP. (Code: `Skill(later_undodgeable=,
  waterlogged_percent=)`, `Battle.rolled_hits`, `count_jet_walls`.)
  **Mage Adept's water perk Staggers 1 per push** (confirmed), so 3 from level
  15. Strategies assumed like Push: Aggressive and Focus count the wall
  damage, Kiting and Support to kill, Guardian as knockback CC, Turtle never.
- **Summon Ocean** - Water Spell, **Water Mastery 15, MP 70** (2026-12-23):
  "Summon a massive amount of water that fills the whole battlefield" for **3
  Cycles, the cast's included** (ends at that last Cycle End). **Allies +1
  Movement** (the caster too); **every enemy is always Waterlogged, Sluggish
  and Drowning** while it's up (can't be removed; real immunity counts). It
  goes on if the caster dies and ends with the battle. **Two Oceans don't add
  up**: the better one counts; a recast starts the 3 Cycles over.
  **Skill Gains:** +4 MP per level; while it's up: **level 5: enemies
  Disoriented; 10: every water spell's knockback +1** (Push 2/3, Water Ball 2
  and 3 in the center, each Water Jet hit 2, Tidal Wave 3-4 / 4-5; not the water
  quiver)**; 15: Waterlogged deals 100% of MATK per tile instead of 80%** (any
  push by anyone, the pusher's MATK; Water Jet's 120% stays, **the highest
  counts**)**; 20: allies' water spells +50% damage** (adds to other skill
  boosts; not the wall damage or Drowning). Level 20: 146 MP. (Code: `Ocean`,
  `Battle.start_ocean`, `ocean_value`, `push_tiles`, `ocean_plan`.)
  **Strategies (confirmed):** Aggressive, Focus, Kiting when the battle will
  last (DRAFT: enemy HP over 3x the caster's best action, `OCEAN_MIN_ACTIONS`)
  and there's MP for a water spell after it; Guardian for Sluggish and
  Disoriented; Support when nobody needs healing; Turtle never. No recast
  while one is up.
- **Rana's Aquatic Primordial Launcher** - Water Spell, **Water Mastery 20 -
  Primordial, MP 400** (2026-12-23). "The true primordial final knockback": a
  one shot. Once per floor (Primordial = Divine). **Charges for 3 Cycles, the
  cast's included, and fires at that last Cycle End**, before anything else
  there. **While charging the user can't move or act, passive actions included:
  no Block, no evading** (nor Vengeance Parry), and **takes 300% more damage (x4)
  from everything**, Burn, Poison and stall damage too, multiplied with other
  reductions. **Only killing the user stops it** (Stun, Aggro and pushes land,
  the charge goes on); allies can heal and protect them. The MP and the floor's
  use are spent at the cast, whatever happens.
  **At the end the enemy with the most HP, anywhere, is knocked out of the
  battle**: no evasion, MDEF, immunity or Unmovable, and it counts as a normal
  kill (its HP left = the damage in the summary). **Every boss, floor 100's
  too. The only one immune will be the game's true final boss, who isn't in
  the game yet: give it `Enemy.launch_immune`.**
  **Skill Gains:** +20 MP per level; damage taken while charging: **level 5:
  +200%; 10: +50%; 15: -50% (half damage); level 20: 2 Cycles to charge
  instead of 3** (780 MP). (Code: `Skill(charge_cycles=, charge_taken=)`,
  `Unit.charge`, `Battle.launch`, `launch_plan`.)
  **Strategies (confirmed):** the boss room only, if the party can't win before
  it fires; Aggressive, Focus, Kiting at once if they likely survive the charge
  (not at Low HP before level 15); Guardian and Support from level 15 with
  nobody at Low HP; Turtle never ("could use it too, but probably not"). The
  party protects the caster: a Guardian guards them first. **Saving MP for
  it is the player's choice** (designer: "rather than the code deciding it"): a
  setting per character, picked before going in (`Character.save_launcher_mp`,
  on by default - assumed). On: Aggressive, Focus and Kiting keep the MP for
  one cast until the boss room, on every floor. Off: they spend freely.
- **Concussion** (earth's debuff, 2026-12-23) - **until Cycle End: whenever
  Stagger leaves the target no Movement for its next turn, it's Stunned.**
  "When applied, it checks the movement of the target. If the movement is 0 and
  is caused by at least 1 Stagger, Stun the target"; **every later Stagger that
  Cycle checks again** (any source, CRITs too): 1 Movement, Concussion, then
  Stagger 1 = Stunned. The usual Stun rules: 1 turn, not in the Cycle right
  after a Stun, immune bosses never. **Assumed:** a skill's own Stagger goes on
  first; the Stagger isn't used up; Sluggish helps (4 with Stagger 3 -> 1 -> 0)
  but isn't enough alone; an enemy that never moves isn't affected. (Code:
  `Battle.concuss`, `check_concussion`, `Movement.on_stagger`,
  `Skill(concussion=True)`.)
- **Drowning** (debuff, 2026-12-23) - **1% of the target's max HP as magical
  damage at the cast and at every Cycle Start** (3 times per Ocean); MDEF
  reduces it (at least 5%), no CRIT, can't be evaded. Only from Summon Ocean.
- **Waterlogged** (debuff, 2026-12-23) - **when a push can't move the target
  the full distance, it takes 80% of the pusher's MATK per missing tile** (a
  unit or the edge in the way). **No limit** ("that's the fantasy"). Water magical damage, MDEF once per push; no
  CRIT, can't be evaded; the unit it bumps into takes nothing. **Any push sets
  it off** (Tidal Wave, a water quiver's CRIT) and it isn't used up. Ends at
  Cycle End. **Unmovable** targets don't move but take the damage for every
  tile. (Was 5% of max HP per tile in the first draft. Code:
  `Unit.waterlogged`, `Battle.push`, `WATERLOGGED_PERCENT`.)
- **Windswept** (debuff, 2026-12-23) - does nothing by itself. **The next wind
  damage that hits the enemy removes it and makes its enemy skill come 1 turn
  later.** **No permanent lock (confirmed):** a delayed skill can't be delayed
  again until the enemy uses it (every 3rd turn becomes every 4th at most) -
  **except under Acva's Primordial Stormwinds**.
  **Any wind damage counts** (confirmed): wind spells (another Gust, Gale) and
  a bow with a wind quiver, its extra arrow too, physical bows as well
  ("as long as it is of wind element, it triggers"). An evaded hit does nothing. Gust on a Windswept enemy sets it off,
  then puts a new one on. Ends at Cycle End (Gust 20: the next one); no
  stacking, the longer one stays; Purify removes it. No effect on an enemy
  without a skill (**all enemies are planned to have one**). (Code:
  `Unit.windswept`, `EnemySkillTimer.delay`.)
- **Shake** - Earth Spell, **Earth Mastery 1, MP 15** (redone 2026-12-23; was
  20 MP, 120%): "Deal 110% of MATK as damage to the target and inflict Stagger
  1." **Skill Gains:** +2 MP and +4% MATK per level; **level 5: Stagger 2; 10:
  Concussion; 15: +20% damage against enemies with 0 Movement; 20: +40% against
  Stunned enemies.** Level 20: 186%, 53 MP. **Assumed:** "0 Movement" = none for
  its next turn (after Stagger and Sluggish, or an enemy that never moves); both
  are checked before the hit and add up (+60%). An evaded hit doesn't Stagger
  (like water's push). **Strategies assumed:** Aggressive and Focus by damage,
  Kiting and Support to kill, Guardian first of all when its Concussion would
  Stun, else as Stagger CC; Turtle never.
- **Rock Barrage** - Earth Spell, **Earth Mastery 5, MP 30** (2026-12-23):
  "Deal 60% of MATK as damage to the target X times. X is 1 + (enemy's base
  Movement - enemy's current Movement)": 4 base, 0 left = 5 shots. X is set at
  the cast; every shot has its own evasion, CRIT and MDEF. **Skill Gains:** +2
  MP and +3% MATK per level; **level 5: Stagger 1 for every 2 X (after the
  shots); 10: Concussion if X is 2 or more; 15: every shot +20% of MATK on the
  one before** (0/20/40/60/80)**; 20: +30% damage.** Level 20 with X = 5: 1020%,
  68 MP. (Code: `Battle.with_hits`, `Skill(movement_hits=, hit_step=,
  stagger_every_hits=, damage_boost=)`.) **Assumed:** Stagger and Concussion need
  at least one shot to land; strategies like Shake. **"Current Movement" also
  counts its last turn** (confirmed): X uses what it's missing for its next turn
  (Stagger, Sluggish) or what it was missing on its last one, whichever is more
  (assumed: they don't add up), so a lone mage can do Shake, then Rock Barrage.
  Only this skill looks back, not Shake's "0 Movement" or Concussion.
  (`Movement.last_lost`)
- **Earth Wall** - Earth Spell, **Earth Mastery 10, MP 25** (2026-12-23): a wall
  on 3 free tiles in a row (sideways or front to back; the middle one in range),
  for **3 Cycles including this one**, gone at Cycle End. **Skill Gains:** +2 MP
  per level; **level 5: allies near it +5% PDEF (Global); 10: +5% MDEF (Global);
  15: enemies near it get Concussion, then Stagger 1; 20: allies' ranged attacks
  pass through.** Level 20: 63 MP. Confirmed rules:
  - **One per caster:** a recast moves it and starts the 3 Cycles over. It can't
    be destroyed and stays if the caster dies.
  - **Nobody walks through,** allies included, at every level. Soar passes over.
  - **Ranged attacks aimed at a target** are blocked, both sides', if the straight
    line crosses a wall tile (only touching a corner doesn't count).
  - **Goes over it:** any AOE not centered on the wall (Meteor, Water Ball, Arrow
    Rain), whole-battlefield skills, healing. **Waves stop at it:** Slash Aura,
    Gust. (Tidal Wave hits the whole battlefield since 2026-12-24.)
  - **Pushes stop at it** like at the edge (Waterlogged hurts). Fire can't burn or
    spread on it (assumed: fire already there goes out).
  - **Near** = the usual Near, diagonals included. Two walls don't add up.
  - **Level 15** happens at the cast and every Cycle Start: 3 times per wall.
    Assumed: it can't be evaded, and Mage Adept's earth perk counts.
  - **Strategies:** only if the party has none up. **Guardian:** where the most
    enemies need more turns to attack its ward (assumed: right after a skill that
    Stuns, before its other CC). **Turtle:** from level 5, beside itself, never
    making melee enemies take longer to reach it (assumed: after Aggro and Parry).
    **Support and Kiting:** only when it stops a melee enemy that could reach an
    ally at Low HP next turn, unless they can kill something (assumed: before
    healing, as Support always has Heal and would never cast it). Aggressive
    and Focus never. Before level 20, never one that leaves an ally's ranged
    attacks without a target, unless it saves someone at Low HP.
  (Code: `Wall`, `Battle.walls`, `walled`, `raise_wall`, `guardian_wall`,
  `turtle_wall`, `saving_wall`, `Unit.wall_cover`, `Skill(wave=True)`.)
- **Earthquake** - Earth Spell, **Earth Mastery 15, MP 50** (2026-12-24): "Deal
  200% of MATK to all enemies on the battlefield. Inflict Stagger 2 and
  Concussion on hit." **Skill Gains:** +4 MP per level (no damage per level);
  **level 5: Disoriented; 10: Stagger +1 and 1 aftershock (50% of the damage, half
  the Stagger, Concussion) 1 Cycle after the cast; 15: a 2nd aftershock, 2 Cycles
  after; 20: Stagger +1, aftershocks at full damage and Stagger.** Level 20: 3 x
  200%, Stagger 4 each, 126 MP. **Assumed:** aftershocks come at Cycle Start,
  like Typhoon's hits (own evasion and CRIT, stats as at the cast, go on if the
  caster dies, end with the battle); half of Stagger 3 is 1 (rounded down); they
  don't Disorient; **every cast has its own**, so recasts add up. **Strategies
  assumed:** Aggressive and Focus count aftershocks as damage (never kills),
  Kiting and Support to kill, Guardian first when it Stuns (the most enemies
  wins), else as CC, Turtle never. (Code: `Aftershocks`, `Battle.quake_ticks`,
  `Skill(aftershocks=, aftershock_percent=)`.)
  **Fixed with it:** a Guardian that moves to its blocking tile can now cast
  whole-battlefield skills there (Typhoon and Volcano too); it never could.
- **Keo's Primordial Golem Summoning** - Earth Spell, **Earth Mastery 20 -
  Primordial, MP 200** (2026-12-24), the game's first summon: "Summon the Golem of
  Keo, the Goddess of the earth. It inherits 70% of the caster's stats and
  attributes and uses earth magic. It lasts until it is killed. There can only be
  one golem." **Skill Gains:** +25 MP per level, +50 from 19 to 20; **level 5: +1
  Stagger on its earth spells; 10: 85%; 15: 95%; 20: 110%.** Level 20: 700 MP.
  Confirmed rules:
  - **It lasts the whole run,** later battles and floors too; its HP and MP carry
    over. **It can never be healed:** no spells, HP Regen or 10% between floors
    (assumed: it does get the 10% MP). **It dies if its caster dies.**
  - **Stats:** % of the caster's final numbers, fixed at the cast; Movement and
    actions per turn in full (assumed: so are the EVA cap and Block's base
    reduction; battle buffs and debuffs aren't copied). Numbers only: no gear
    effects, no class perks.
  - **Spells:** the caster's earth spells but this one, at its Skill Levels
    (assumed: as at the cast), and Bolt; the staff's range. It pays from its own
    MP, which starts full. Its casts aren't uses for the caster's Skill Levels.
  - **Appears on the free tile nearest to the caster** (the front one first) and
    acts from the next Cycle; next to the caster at the start of later battles.
  - **Once per floor.** One golem per caster; no recast while it lives.
  - **An ally in every way:** it can be targeted and buffed, but Guardians
    don't guard it. No exp.
  - **+1 Stagger** only on earth spells that already Stagger, its own only
    (Rock Barrage: once it Staggers; aftershocks halve the total).
  - **It fights as a Guardian and guards its caster first.** The mage summons it
    as soon as it can, unless one action ends the battle; Turtle never.
  (Code: `character.Golem`, `Character.golem`, `Battle.place_golem`, `golem_plan`.)
  **Tested (50 floors, level 20, 12 runs each; battles won of 250):** Aggressive
  mage 70 -> 226 at 800 MP, 111 -> 250 at 2000. **Guardian mage: worse with it**
  (213 -> 75 at 800 MP, 232 -> 171 at 2000), and **not because of MP** (a free
  Golem: 76 and 144). Cause: a Guardian guards the lowest-HP ally, and a Golem
  that can't be healed ends up being that one, instead of someone who needs it.
  With Guardians ignoring the Golem: 229 and 250. **So Guardians don't guard it**
  (confirmed 2026-12-24), nor spend a Spear Dance to save it (assumed). The
  Golem still guards its caster.
- **Bolt** - **the staff's Basic Attack, not a Spell** (changed
  2026-12-16), though it works like one. **No MP cost, magical damage:
  110% MATK** (MATK before the staff + the staff's ATK), **exactly the
  staff's range**, fills the Extra Attack Meter like any Basic Attack.
  Every staff has it (no element).
- **No diagonal Self spells** (spells tied to the caster's position)
  (Push, Gust). Spells not tied to it (Shake, Gale, Bolt) can go
  diagonal. (`skills.can_target`)
- **Innate skills** come with their staff/tome only - not learned through
  arts levels.
- **Gale** - **DROPPED for now (designer, 2026-12-24):** no item gives it, so nobody
  can get it, and it gets no Skill Gains. Its code stays only because the tests use
  it as their example innate spell. Was: Swirling Staff's innate spell, Wind, **MP 35**: an AOE of **9
  tiles (3x3)** centered on **a tile the caster chooses within the
  staff's range** - not tied to the caster. **90% of MATK.** Swirling
  Staff's MDEF -10 mod hits **every enemy** in the area and **stacks with
  each cast**.
- **Volcano** - Fire Spell, **Fire Mastery 15, MP 100** (rebalanced
  2026-12-22 for the new system; was 500 MP, 300%, only from the tome):
  "Deals **350% of MATK to all enemies in the battle**", never allies; each its
  own evasion and CRIT. **Skill Gains:** +10 MP and +15% MATK per level;
  **level 5: Scorch; 10: 60% of its damage Burns; 15: ignores 25% of MDEF;
  20: +50% against Scorched enemies, and its Scorch lasts 3 Cycles.** Level
  20: 635%, 290 MP. **The same skill as the Tome of Volcano's innate spell:**
  the tome gives it without the Mastery, and its mods work on the new numbers
  (half MP, double damage, ignores defense). Innate bonuses (Magic User +30%)
  only when it comes from the weapon. (Code: `skills.is_innate`.)
  Its "gain after using" buff (+100 INT, +250 MDEF) is **one stack
  max and lasts the whole battle.**
- **Holy = the healing element** (designer, 2026-12-24; was "Healing Magic"):
  **a name only. Every staff can cast it,** whatever its own element. Its own arts
  level is **Holy Mastery** ("holy magic", unlocked separately; saved healing
  levels carry over). **Purify is Holy too,** still the Cleric line's class skill
  and not a heal. Not one of the four base elements: "every element" perks and
  gear don't count it, and Fukuta's sword skills aren't Holy Magic.
  - **Heal** (2026-12-24; replaces Mini-Heal, whose uses carry over) - **Holy
    Mastery 1, MP 20**: heals **an ally in range or the caster for 5% of the
    target's Max HP + 20 + 8% of MATK.** Capped at max HP; can't revive.
    **Skill Gains:** +1 MP and +4 flat healing per level; **5:** the caster gets
    +10% Healing for the next Cycle, doesn't stack; **10:** +10% of its healing
    as Bonus Healing; **15:** removes up to 2 Staggers from the target; **20:**
    all of them. Level 20: 96 flat, 39 MP. **Assumed:** the +10% starts after
    the heal that gives it, lasts to the end of the next Cycle (a recast
    refreshes it) and adds up with Powerful Heals and % Healing; the 10% Bonus
    Healing is of the spell's own healing, before those; removing Staggers doesn't
    remove a Stun; who gets healed is unchanged (Low HP only, a Stagger alone
    isn't worth a cast). (`Character.heal_amount`, `tests/test_rpg_holy_skills.py`.)
  - **Mass Heal** (2026-12-24) - **Holy Mastery 5, MP 30**: heals **every ally
    in a 3x3 area in range for 3% of their Max HP + 15 + 5% of MATK** (the
    caster too, if it's in the area). **Skill Gains:** +1 MP and +5 flat
    healing per level; **5:** +50% more for the ally on the middle tile; **10:**
    removes 1 random debuff from each ally healed; **15:** +20% Healing for this
    spell; **20:** the caster's **Healing Efficiency counts double** for it (designer:
    only that, not % Healing or Powerful Heals). Level
    20: 110 flat, 49 MP. **Assumed:** the middle tile's x 1.5 comes last; each ally rolls its own debuff, evenly
    among what Purify could remove, and all of that debuff goes (every Poison);
    the area may be centered on an empty tile, not on an Earth Wall; golems get
    nothing. **Strategies (assumed):** Support and Guardian, when someone is at
    Low HP: Mass Heal if it restores more HP in total than Heal and helps 2+ hurt
    allies, else Heal. (`Battle.heal_plans`, `heal_unit`, `cure`.)
  - **Healing Pool** (2026-12-24) - **Holy Mastery 10, MP 50**: covers **a tile
    in range** for **5 Cycles**: an ally on it or walking over it is healed for
    **5% of their Max HP + 40 + 5% of MATK, once per Cycle each**
    (designer: counted per caster. One caster's tiles heal an ally once per Cycle
    between them; a second healer's pool can heal the same ally too). Never
    enemies. **Skill Gains:** +2 MP and +10 flat healing per level; **5:**
    removes 1 random debuff per heal; **10:** gives **Blessed**; **15:** +30%
    Healing for this spell; **20:** 1 random tile beside the chosen one (no
    diagonal) becomes a pool too. Level 20: 230 flat, 88 MP. **Assumed:** it
    heals an ally already on it at the cast, then whoever stands on it at each
    Cycle Start; like Burning Ground it's gone after the 5th Cycle Start (6
    heals at most per ally), keeps the caster's stats as at the cast
    and goes on if they die; a new pool replaces one on the same tile, an
    Earth Wall removes it, fire can share its tile; golems get nothing.
    **Allies use it (assumed):** a hurt ally (missing all it heals, or Low HP)
    takes a path over it if that's no longer, and after acting walks over it
    and back with leftover movement; at Low HP it stays on it if it can't get
    back (not a Guardian). **Strategies (assumed, DRAFT numbers):** Support and
    Guardian put it under the Low HP ally if it should heal more per MP than
    another heal, the battle will last and no pool of theirs has 2+ Cycles left.
    (`Battle.pool_plan`, `pool_detour`, `pool_heal`, `Pool`.)
  - **Blessed** (2026-12-24, a buff): heals 5% of Max HP at the next Cycle Start,
    then it's gone. Assumed: doesn't stack; no healing bonus applies to it.
  - **Revival** (2026-12-24) - **Holy Mastery 15, MP 80**: a dead ally comes
    back **on a chosen free tile in range** with **5% of their Max HP + 10% of
    MATK** as HP. **Skill Gains:** +3 MP and +1% Max HP per level; **5:**
    Blessed; **10:** Sanctified; **15:** 20% of MATK instead; **20:** the revived
    ally deals +100% Damage for 3 Cycles. Level 20: 24% Max HP + 20% MATK, 137
    MP. **Assumed:** it's a healing spell (Healing Efficiency, % Healing and the
    Cleric perks count); the ally keeps their MP, loses the buffs and debuffs they
    died with, and acts from the next Cycle; the 3 Cycles are full ones after
    this one; the +100% adds up with % Damage from gear; not for golems, nor who
    died to The World's Time.
    **Allies who died in an earlier battle of the run can be revived too**
    (designer): the dead go into every battle marked as dead (0 HP, no tile).
    **Strategies (assumed):** Support and Guardian, before anything else (no Basic
    Attack first: a kill could end the battle): the first dead ally in party
    order, on the tile farthest from the enemies. (`Battle.revive`, `revive_plan`.)
  - **Clementis's Sanctuary** (2026-12-24) - **Holy Mastery 20 - Divine, MP
    200**, whole battlefield, **5 Cycles**: at each **Cycle Start** every ally
    heals **50% of Max HP**; an ally that **would die heals 80% of Max HP
    instead**, once per ally. **Needs the Title "Clementis's Children"**: Titles
    don't exist yet, so **it isn't checked** (`Skill.title`; TODO with Titles).
    **Skill Gains:** +40 MP per level; **every 4 levels** +10% to the Cycle Start
    heal; **5:** it also removes all debuffs from allies at Cycle Start; **10:**
    a save gives 100% HP and all MP; **15:** 2 saves per ally; **20:** 3. Level
    20: 100% per Cycle Start, 960 MP. **Assumed:** once per floor (Divine), but it
    ends with the battle; 5 Cycle Starts after the cast, saves in the cast's
    Cycle too; goes on if the caster dies; its %s are fixed (no healing bonus),
    but Efficient Healing lowers its cost; it saves before Immortality does; it
    doesn't stop The World's Time; golems get nothing.
    **Dead allies come back on the cast by using one of their saves** (designer),
    with the same HP (and MP) as a save: at level 1 that was their only one.
    Assumed: from earlier battles too, as Revival; where they fell (earlier
    battle: their formation tile) or the nearest free tile; they act from the
    next Cycle. **Strategies (assumed, DRAFT):** Support and Guardian, before
    Revival and heals, if allies are in danger (dead, Low HP, or an enemy can kill them
    in one hit: 1 in the boss room, 2 elsewhere) and the battle will last. They
    don't save MP for it. (`Battle.sanctuary_plan`, `sanctuary_ticks`,
    `sanctuary_save`.)
  - **Sanctified** (2026-12-24, a buff): the next debuff the ally takes is removed
    at once, and Sanctified with it. Assumed: lasts until then or the battle's
    end; if one hit gives several, only one goes (the Stun first). (`Battle.sanctify`.)
- **Buffs and debuffs last the whole battle unless they say otherwise** (see
  the glossary's Debuffs).
- **Elven bonus is separate from skill damage** - always 100% of PATK,
  not scaled by a skill's %.
- **Unlocking and Skill Levels (confirmed 2026-12-21):**
  - Every skill says **"Unlocked at Mastery N"** (its Weapon / Element /
    Holy Mastery). N = 1 means always unlocked. (Code: `Skill.level`.)
  - **Two lines per mastery:** the **main line** (unlocked by Mastery
    level) and **extras**, which unlock some other way (not designed yet).
  - **Skills have their own Skill Level, 1 to 20** (separate from the
    mastery level that unlocks them): each level gives a **bonus defined
    per skill**, and **certain level thresholds unlock bigger bonuses**.
    The designer writes these per skill, existing skills included.
    Code: `Skill(per_level={attr: amount}, at_levels={level: {attr:
    amount}}, every_levels={n: {attr: amount}})`; `Skill.at_level(n)` is
    the leveled copy (numbers add,
    anything else replaces; MP never below 0). Battle uses the leveled
    copy (`Character.leveled_skill`).
  - **Skill Level comes from uses:** every use counts
    (`Character.skill_uses`, saved), and a **use threshold** raises the
    level: **10 uses for level 2, each level 15% more than the last** (designer,
    2026-12-25): 50 uses in total for level 5, 168 for 10, 406 for 15, **884 for 20**
    (`SKILL_LEVEL_USES`; a skill can have its own `level_uses`). **Revival keeps this table.
    Divine and Primordial skills need a fifth** (`DIVINE_LEVEL_USES`, designer 2026-12-25): 2 uses
    for level 2, 10 in total for 5, 34 for 10, 81 for 15, **177 for 20**. All of these will change
    in future versions. Counted when the
    skill's MP is paid (Extra Attacks too), **right away** (not held).
  - **The designer's skill format** (2026-12-21):
    ```
    Heavy Strike - MP 10
    Requires: Axe, Mastery 1
    Deal 122% PATK with +40% Heavy Hitter Bonus
    Skill Gains:
    +5% Heavy Hitter Bonus Per Level
    +4% PATK Damage Scaling Per Level
    +1 Stagger Every 5 Levels
    Stuns Target for 1 Cycle Instead at Level 20
    ```
    "+X% PATK Damage Scaling" = the skill's % of PATK; "+X% Heavy Hitter
    Bonus" = + on Heavy Hitter's own 100% (like the mod).
  - **Bolt has no Skill Level** (confirmed): it is a Basic Attack, the
    staff's - 110% MATK at a target in range. It just doesn't look like
    the other Basic Attacks.
  - **Innate and class skills level up too.** A skill **stays on the
    character's skill list once they've had it** (an innate whose item
    was unequipped), but it's **only usable while it's equipped**
    (`Character.skill_list()` vs `skills()`; `seen_skills`, saved).
  - An upgraded skill, if one ever exists, is **a separate skill**.
  - **Max mastery is probably 50; 20 is the last one with skills** (see
    Mastery levels). No fixed number of skills per mastery.
  - **No loadout limit** (a 10 limit was dropped the same day): every
    known, usable skill can be used.
  - Mastery EXP: from battles won (see the EXP curve section).

### Battle loop (answered 2026-12-15, built 2026-12-16 in `rpg/battle.py`)
- **Cycle** = the whole party acts, then the whole enemy side (or the
  other way round). **Turn** = one character's (or enemy's) own turn. Inside the party the order is set in prep; **enemies
  act left to right** by column.
- A unit with several attacks per turn can **pick a different target for
  each attack and move between attacks.**
- **Poison** (e.g. Mythril Dagger; formerly "delayed damage") lands **once**, at the start of
  the **affected enemy's own next turn** (party acts first, hits it; the
  enemy takes it when its own turn comes - no waiting a full round).
  **Each hit adds a separate tick.** Lasts longer only if the mod says
  "for X turns".
- **Marks** are checked at the end of that character's own turn.
  **Follow Up**: once per that character's own turn.
- **Between battles everything resets** (barrage, marks, Extra Attack Meter,
  stagger, Armor Break, Holy Sword State, Spinning Strike's chain) **except
  HP and MP**, and what says it lasts longer: Divine Form and used Divine
  skills (the floor), Immortality's cooldown (the floor), Bloodthirst (the
  run). The party goes back to its
  prep formation; dead members stay dead and aren't placed, until
  someone uses Revival on them.
- **Evasion and crits roll per hit** (each barrage hit, the Follow Up...).
  **Exception: enemies hit by cleave (the side targets) can't evade it.**
  **That's unique to cleave** (so it isn't underwhelming): AOE spells
  can be evaded like any hit.
- **Each attack is its own action:** an **Extra Attack is a bonus action**
  to attack once more - again Basic Attack or skill - but **movement
  isn't refilled**. 2 attacks = 2 choices. Not a turn. **Anything that ticks at turn start or has a
  per-turn limit is unchanged** (Follow Up once per turn, burn, marks):
  an extra attack is only another skill-or-attack chance.
- **Barrage only applies to the bow's basic attack** (reconfirmed 2026-12-22:
  **no skill adds stacks**, except through **Skill Barrage**). Skills only use the Barrage **stats** (Gain,
  Cap, Save) in their own effects, like other weapons' skills use Cleave or
  Extra Attack. A skill on the same target keeps the stacks; on another
  target it still resets them.
- **Strategy decisions** (when each strategy uses which skill, where it
  moves) are a lot of automatic decision-making (`rpg/strategies.py`,
  `rpg/battle.py`). Support conserves MP for healing; Turtle and Guardian focus on
  their job and use skills that fit. Each strategy needs its "when is
  this optimal" situations defined.
- **CRIT DMG multiplies the hit before Bonus Damage is added** (so not
  the bonus, e.g. Elven), then defense.
- **Melee range (1 tile) also counts the sides and behind**, so a unit
  can hit an adjacent enemy in its own row or behind it. **Only up,
  down, left, right: only spears have diagonal melee range.**
- **Enemies hit with a pure attack value** - no weapon, no equipment.
- If a target dies partway through several hits, **the remaining hits are
  lost.** A dead unit's tile frees up at once.
- **Pathing:** depends on strategy, but mainly the shortest path to the
  goal. Ties go right.
- **Target can't be reached:** try the next best target; if none can be
  reached, move closer instead.
- **General fallback:** target the **lowest-HP enemy**. Strategies other
  than Aggressive, Turtle and Guardian **run away when low on HP**:
  **at Low HP (40% or less), get behind an ally or close to one**, so
  the ally can engage the enemy when it follows.
- **Every turn, for every strategy** (`rpg/strategies.py`):
  1. **Turn Start:** Poison, Burn and Bleed tick; a Stunned unit skips its turn;
     movement = Movement - Stagger.
  2. **Low HP check:** at Low HP, Kiting, Support and Focus retreat
     (behind or next to an ally) instead of pushing forward.
  3. **Pick an action** (Basic Attack or an affordable skill) and a
     target by the strategy's rule. **"Can reach" = in range now, or
     after moving this turn.**
  4. **Move** to a tile where it's in range (shortest path, ties right).
  5. **Act.** Each Extra Attack: pick again, with the movement left.
  6. **Leftover movement**, the strategy's way.
  7. **Turn End:** marks update.
- **Several Low HP allies** (healing, protecting): the **lowest current
  HP** of them.
- **Strategy behaviour:**
  - **Aggressive** - the reckless DPS. **Priority: finish off enemies
    first** (a dead enemy can't attack), **then the most total calculated
    damage.** Gust on 3 enemies = 270% beats Shake's 110%; Gust on 1 = 90%
    loses to it. A sword user looks for the target that **cleaves the
    most enemies**; with Gale it centers the area where it **hits the
    most enemies**. Ties (assumed): lowest-HP main target, then the
    right. Uses skills whenever they're best; never saves MP
    (exceptions: Divine skills are kept for the boss room or big groups, and
    in a boss room MP for the Holy Light Burst); never retreats. **Leftover movement depends on gear:** with a **Mark of
    Aggression it stays put** unless it can get next to the nearest
    enemy; **otherwise it moves on.**
  - **Kiting** - target: the lowest-HP enemy it can reach. Moves to the
    tile **furthest from enemies that still has the target in range**,
    attacks, then uses leftover movement to get **as far from the nearest
    enemy as possible** (tries even when cornered). **Skills only if they
    kill or save movement**; otherwise Basic Attack. Retreats at Low HP.
  - **Turtle** - never moves by choice; attacks the **lowest-HP enemy in
    range**, waits if none. **Skills: Aggro skills, then Parry / other
    defensive ones, first; no damage skills.** Never retreats.
  - **Guardian** - protects the ally with the **lowest current HP**: moves
    to **block enemies so they have to move further to reach the nearest
    ally.** **Skills: Stun -> Stagger -> Knockback -> Aggro**, then attacks
    the lowest-HP enemy in range. Never retreats.
  - **Support** - **heals anyone at Low HP** (several: the lowest current
    HP). Unless someone specifically prefers being at Low HP (a class
    thing, later). Otherwise plays like Kiting. **MP only for healing, or
    to finish off an enemy; never MP on non-healing at 25% MP or less.**
    Retreats at Low HP.
  - **Focus** - the **highest-HP enemy it can reach** (usually the boss),
    kept until it dies: if it can't reach it, it **moves closer**; it
    **switches only when the target dies** (cut off from it: it attacks someone
    else meanwhile, see No idling). Best damage skill on it.
    Retreats at Low HP.
  - **Heat-seeking (enemies)** - **lowest HP** target, the enemies'
    Aggressive, kept until it dies. **Enemies have no MP: they use their
    skill every 3 turns** (assumed: their 3rd, 6th, 9th turn...),
    otherwise Basic Attack.
- **Bolt** (staff basic attack) **costs no MP** and deals **magical
  damage** (MDMG).
- **MP comes back in battle through MP Regen** (gear) and later consumables
  (not designed yet), plus the 10% between floors.
- **Enemy lineups** come from the dungeon and **get harder each floor.**
  **A boss room holds only the boss.**
- **Output:** a **summary** per battle, not the full log. **Highlights:
  the biggest hit, kills per party member, who died to what, and who
  took the most damage in total.** (`rpg/battle_summary.py`) After a run also one line per character for the **whole
  run**: damage, attacks, misses, where it died and to what (playtest 1, `menus.member_lines`).

- **Built** (`rpg/battle.py`): `Battle(allies, enemies, rng).run()`.
  `allies` = (character, tile, hp, mp) with hp/mp `None` for full, so a
  dungeon run can carry them over. Returns the winner ("ally" or
  "enemy"), the number of Cycles, the summary, and each ally's HP/MP.
- **Confirmed while building (2026-12-16):**
  - Heal range = the staff's range, in any direction, allies only.
  - **Support and Guardian heal** (Guardian only if it has a healing
    spell). Both heal the Low HP ally with the lowest current HP, **themselves
    included**, before anything else. Guardian's goal is keeping the whole
    party alive. No other strategy heals.
  - Turtle with no defensive/Aggro skill basic-attacks in range.
  - Guardian blocks for the lowest-HP ally other than itself.
  - Cleave side targets are hit even when the main target evades.
  - A character with no strategy plays Aggressive.
  - Enemy skills ignore weapon and MP requirements (they're unique to the enemy).
  - Initiative is rolled once, when the party enters the battle.
- **Stall damage (tiebreaker):** from Cycle 3 on, once 3 Cycles in a row
  pass with nobody taking damage, **every unit** (both sides) takes
  **10 x floor x difficulty** true damage at the end of each Cycle, until
  someone takes damage again. Stall damage itself doesn't count as
  "taking damage".
  - **It also hits at the end of every Cycle from 51 on**, even if someone is taking damage
    (designer, 2026-12-25): the 5% minimum let a last Tank and one enemy chip at each other
    for hundreds of Cycles. It still can't kill the final boss.
  - **Balance tests stop a battle at 50 Cycles** (designer: past that is unrealistic) and
    count it as not won.
  - **Both sides wiped at once:** the party is wiped, so the run ends,
    but the battle still has **Reward Counting** (see Glossary).

### Enemies and spawns (`rpg/enemies.py`, 2026-12-16)
- **An enemy is a template:** a **Name** (e.g. "Goblin"), **PATK or MATK**
  (its type: a Goblin is a PATK enemy, a Lich an MATK one), **PDEF and
  MDEF** (all enemies), a speed, an evasion class, a range class, an
  **element** (none unless stated) and usually **one skill**.
- **Speed:** **Slow** (Movement 3), **Normal** (4), **Fast** (6).
  **Initiative follows speed: 1, 2, 3.**
- **Evasion:** **Normal** 0%, **Nimble** 15%, **Quick** 40%, **Ghastly**
  75% (its MAX EVA rises to match).
- **Range:** **Melee** (sword/axe range), **Mage** (staff range),
  **Ranged** (bow range).
- **Enemies never crit** (no CRIT or CRIT DMG). They never get Extra Attacks.
- An enemy's element applies to all its attacks (a fire enemy burns).
- **Enemy skills** are their own kind (no weapon, MP or element rules).
  **Hard Stab** (Goblin, Goblin General): deal **130% ATK** (2026-12-25, was 120%).
- **The Goblin is the benchmark enemy** (designer, 2026-12-24): **100 HP, 35 ATK,
  15 PDEF, 15 MDEF at Area Level 1** (was 60 / 10 / 2 / 2, placeholders). Goal: not too
  much of a challenge to a starting party, but challenging in numbers.
  - **Grows +5% of its Area Level 1 HP, ATK, PDEF and MDEF per Area Level**
    (2026-12-25; not compounding, rounded down): 145 / 50 / 21 / 21 at Area Level 10.
    Speed doesn't grow. 10% was rejected: Goblins aren't meant to be much of a threat,
    it adds up over 50 Area Levels, and Floor Trials stack on top. Each template
    has its own growth (`EnemyTemplate(growth=)`).
  - **Floors 1-20 with a Trial taken every floor** (4 battles of 4 Goblins, no boss,
    level 1 characters in full Level 1 Normal gear with 1-2 random mods, 50 runs):
    Front line and No tank always clear, Back line 82%, Classic 78% (wipes on floors
    17-20); without Trials all 4 always clear.
  - **Tested with 4 starting parties** (level 1, rank 1, 100 points, a Normal main
    weapon with average rolls, nothing else): Classic (Tank, Swordsman, Mage, Cleric),
    Front line (Tank, Axeman, Spearman, Cleric), Back line (Tank, Archer, Mage,
    Cleric), No tank (Axeman, All-Rounder, Archer, Cleric).
  - 20 battles of 3 Goblins in a row, no healing between: all 4 always clear, with
    0-1 deaths. At 40 ATK Back line never clears; at 30 nobody ever dies.
  - **Minimum damage: 5%** (designer, 2026-12-25; it was 1, and a 20% minimum was rejected
    at first), **for everything defense reduces, no exceptions**, both sides: hits, Bonus
    Damage (Heavy Hitter, Backstab, Elven, Holy Sword, Spin Slash), Burn, Bleed, Drowning,
    Explosive Attacks. At least 5% of its own damage before defense, rounded down, never
    below 1. Block, Parry, Taunt and every other % reduction can't take a hit below its 5%
    either. Still 0: evades and Suppression (immune). True damage has no defense, so the
    rule doesn't touch it. One rule in code: `damage.after_defense`.
  - **Seen, not decided:** a rank 1 Blocker does 1 damage to it (12 PATK). STR / DEX builds
    start with 0 MP.
- **Goblin Mage** (designer, **locked in** 2026-12-25): floors 1-20, **4x rarer than a
  Goblin** (weights 4 : 1). **80 HP, 70 MATK, 5 PDEF, 30 MDEF** at Area Level 1, Slow, no
  evasion, Mage range, no element. **Skill: Green Hex** - 180% MATK, single target.
  +5% per Area Level like the Goblin.
  - **Every mage enemy (Mage range + MATK) has Bolt as its Basic Attack** (110% MATK).
    Trial effects on enemy skills don't touch Bolt.
  - Fixed battles of 3 Goblins + 1 Goblin Mage, floors 1-20 with the General (40 runs):
    clears without Trials Classic 65%, Front line 92%, Back line 60%, No tank 100%; with
    a random Trial every floor 17 / 40 / 15 / 35%.
  - **Same test with every item at +5** (random buff and mod steps; still level 1
    characters): all 4 always clear without Trials; with a random Trial every floor 82 /
    90 / 75 / 90%. The designer: +1-2 gear is too weak for floor 10+, so **test later
    floors with enhanced gear.**
- **Skeleton** and **Skeleton Shielder** (designer, **locked in** 2026-12-25): floors 1-20,
  Normal speed, no evasion, not bosses, PATK, melee, no element, +5% per Area Level. The
  Skeleton is as common as a Goblin, the Shielder half as common.
  - **Skeleton: 80 HP, 60 ATK, 5 PDEF, 5 MDEF. Hard Strike:** 140% ATK.
  - **Skeleton Shielder: 150 HP, 30 ATK, 70 PDEF, 10 MDEF** (was 90 HP, 45 then 60 PDEF).
    **Shield Up:** +50 PDEF for 1 Cycle (until its next Turn Start); it takes the turn's
    action, and it still walks closer. The +50 doesn't grow. (Taunt was considered and
    dropped.)
  - Fixed 2 Skeletons + 2 Shielders, floors 1-20, +5 gear (40 runs): all 4 parties always
    clear without Trials; with a random Trial every floor Classic 72%, Front line 97%,
    Back line 92%, No tank 100%. Shield Up is used in 0-21% of battles (26-54% with
    Trials): many still end before the 3rd turn.
- **Skeleton Horseman** (designer, **locked in** 2026-12-25): **boss, floors 6-20. 900 HP,
  75 ATK, 35 PDEF, 35 MDEF** at Area Level 1 (so 990 / 82 / 38 on floor 6; was 800-1000 HP,
  90 ATK, 30 / 30),
  Normal speed, no evasion. **Swipe:** 200% ATK (was 120%) to everyone within 1 tile, diagonals
  included (the first enemy AoE). PATK, melee, no element, +5% per Area Level,
  as likely as the Goblin General from floor 6; it Swipes from the tile that catches the
  most characters, its target among them.
  - Swipe on floor 20 against average +5 gear: Tank 1, melee 28-45, Archer 131, Cleric 153,
    Mage 163. At 120% it did 1 to melee. (Ignoring 50% PDEF: rejected, way too strong.)
  - Full runs, both bosses, real spawns, +5 gear (40 runs): clears without Trials Classic
    87%, the others 100%; with a random Trial every floor 20 / 62 / 27 / 77%.
- **All the normal enemies with real spawns**, floors 1-20, +5 gear, level 1 characters (40
  runs): all 4 parties always clear without Trials; with a random Trial every floor
  Classic 57%, Front line 75%, Back line 57%, No tank 90%.
- **Goblin Scout, Skeleton Archer, Orc** (designer, **locked in** 2026-12-25), numbers at
  Area Level 1. Floors 1-20, PATK, no element, +5% per Area Level.
  - **Goblin Scout: 70 HP, 35 ATK, 10 PDEF, 10 MDEF, Fast, Nimble (15% EVA)**, melee, 2x
    rarer than a Goblin. **Run:** +2 Movement this turn, +15 EVA until its next Turn
    Start. Run is the turn's action (like Shield Up): it moves, doesn't attack.
  - **Skeleton Archer: 60 HP, 55 ATK, 5 PDEF, 5 MDEF**, Normal, no evasion, bow range, as
    common as a Goblin. **Aimed Shot (Enemy):** 150% ATK, then Armor Break 20 (after the
    hit, until Cycle End, as every Armor Break).
  - **Orc: 250 HP, 50 ATK, 20 PDEF, 20 MDEF**, Slow, no evasion, melee, as rare as a
    Goblin Mage. **Club Hit:** 200% ATK.
  - **Spawn weights now:** Goblin 4, Skeleton 4, Skeleton Archer 4, Shielder 2, Scout 2,
    Goblin Mage 1, Orc 1.
- **Orc Shaman** (designer, **locked in** 2026-12-25): **boss, floors 10-20. 500 HP, 100
  MATK, 30 PDEF, 60 MDEF**, Slow, no evasion, Mage range (so Bolt). **Dark Hex:** 150%
  MATK to a 3x3 area in range, aimed where it catches the most with its target among
  them. No element, +5% per Area Level, as likely as the other bosses.
  - Full runs with everything, floors 1-20, +5 gear (40 runs): clears without Trials
    Classic 82%, Front line 97%, Back line and No tank 100%; with a random Trial every
    floor 10 / 30 / 22 / 75%. With Trials, 53 of 105 wipes were to the Shaman.
- **Skeleton Knight** (designer, 2026-12-25, **locked in**): the common floor 21-40 enemy, an
  upgraded Skeleton. **150 HP, 75 ATK, 10 PDEF, 10 MDEF** at Area Level 1 (225 / 112 / 15 /
  15 on floor 21; was 200 HP, 80 ATK), **Hard Strike** (140%). The Giant Spider is 4x rarer
  (chance 16 to 4). *Assumed:* Normal speed, no evasion, PATK, melee range, no element, +5%
  per Area Level.
  - Goal (designer): **Set 2 barely beats 4 of them per battle up to floor 40**; more
    enhancements fix it.
  - Clears of floors 21-40, 4 per battle, 40 runs (Classic / Front line / Back line / No tank):
    Set 2 with one battle a floor 42 / 100 / 0 / 100%, with 4 battles a floor 0% (wipes around
    24 / 27 / 25 / 35). 4 battles a floor, Set 2's gear with +5 weapon and +3 the rest 15 / 80 /
    45 / 100%; +10 and +5 27 / 97 / 80 / 100%.
- **Giant Spider** (designer, 2026-12-25, **locked in**): floors 21-40. **350 HP, 70 ATK, 35
  PDEF, 35 MDEF** at Area Level 1 (525 / 105 / 52 / 52 on floor 21, Area Level 11; before:
  500 / 120 / 50 / 50, then 400 / 80 / 35 / 35, both Fast), **Normal speed**, no evasion.
  **Shoot Web:** 120% ATK and Stun. *Assumed:* PATK, melee range, no element, +5% per Area
  Level, chance 4.
  - Goal (designer): **Set 2 should reach about floor 30 comfortably with 3 of them per floor.**
  - Set 2, no boss, no Trials, 40 runs, past floor 30 (Classic / Front line / Back line / No
    tank): one battle of 3 per floor 80 / 100 / 87 / 100%; the full 4 battles per floor
    0 / 0 / 60 / 100%. Only-Spider floors are a worst case: real floors will mix
    enemies (designer).
- **Lost Soul** (designer, 2026-12-25, **locked in**): floors 21-40, a glass cannon that barely
  gets hit. **50 HP, 200 MATK, 0 PDEF, 0 MDEF** at Area Level 1 (75 / 300 / 0 / 0 on floor
  21), Slow, **Ghastly evasion (75%)**, 2x rarer than the Giant Spider (chance 2).
  **Possess:** 150% MATK. *Assumed:* Bolt as its Basic Attack and mage range (like every
  mage enemy), single target, no element, +5% per Area Level.
  - Set 2, one battle per floor of 2 Giant Spiders + 1 Lost Soul, past floor 30 (Classic /
    Front line / Back line / No tank): 0 / 7 / 0 / 32% (3 Spiders: 80 / 100 / 87 / 100%).
    One alone on floor 21 dies in under 2 Cycles and rarely kills anyone.
  - **The Giant Spider and the Lost Soul are both on the rare side** (designer): the common
    floor 21-40 enemies (the Skeleton Knight first) get a higher chance than the Spider's 4.
  - **Seen, not decided:** with the Knight in the pool (Soul 9% of spawns, about one a floor),
    Souls still cause most wipes: +10 weapon / +5 rest clears real mixed floors 21-40 in 0 / 5 /
    2 / 27%, and 45 / 97 / 87 / 100% without Souls. Retest as the pool grows.
- **Lesser Cracked Golem** (designer, 2026-12-25, **locked in**): floors 21-40. **600 HP, 40
  ATK, 35 PDEF, 35 MDEF** at Area Level 1 (900 / 60 / 52 / 52 on floor 21), Slow, no evasion.
  **Body Slam:** 100% ATK and Stagger 2. **2x rarer than the Skeleton Knight** (chance
  8). *Assumed:* PATK, melee range, no element, +5% per Area Level. 35 ATK was the fallback if 40 hit
  too hard: it doesn't.
  - Set 2 clears of floors 21-40, 4 battles a floor, no boss (Classic / Front line / Back line /
    No tank): 4 of them 0 / 100 / 100 / 100%, 2 with 2 Skeleton Knights 0 / 8 / 8 / 100%.
- **Rock Golem** (designer, 2026-12-25, **locked in**): **boss, floors 21-40. 3500 HP, 180 ATK, 60
  PDEF, 60 MDEF** at Area Level 1 (5250 / 270 / 90 / 90 on floor 21; was 1500 / 60 / 40 / 40,
  far too weak), Slow, no evasion, Body Slam. *Assumed:* PATK, melee range, no element, +5%
  per Area Level.
  - Alone against a full-HP Set 2 party on floors 21-40: always beaten, 4-15 Cycles, 2-16% HP.
  - Clears of floors 21-40 with it as every floor's boss after 4 battles of 2 Lesser Cracked
    Golems + 2 Skeleton Knights (Classic / Front line / Back line / No tank): Set 2 0 / 0 / 0 /
    30%, with +5 weapon and +3 the rest 40 / 100 / 35 / 95%, +10 and +5 40 / 100 / 55 / 100%.
  - **Seen, not decided:** a last-alive Tank's HP Regen can outheal weak 5% hits, so such a
    fight can rarely last hundreds of Cycles.
- **Skeleton Mage** (designer, 2026-12-25, **locked in**): floors 21-40, 2x rarer than the
  Skeleton Knight (chance 8). **100 HP, 80 MATK, 15 PDEF, 35 MDEF** at Area Level 1 (150 / 120
  / 22 / 52 on floor 21), Normal speed, no evasion. **Energy Blast:** 180% MATK. *Assumed:*
  Bolt as its Basic Attack and mage range, no element, +5% per Area Level.
  - 2 of them with 2 Skeleton Knights, 4 battles a floor, no boss (Classic / Front line / Back
    line / No tank): Set 2 wipes around floor 21-22; with +5 weapon and +3 the rest it clears
    floors 21-40 in 25 / 66 / 25 / 79%.
- **Skeleton Archmage** (designer, 2026-12-25, **locked in**): **boss, floors 28-40. 1100 HP, 250
  MATK, 40 PDEF, 90 MDEF** at Area Level 1 (1815 / 412 / 66 / 148 on floor 28), Normal speed,
  no evasion. **Energy Blast Cascade:** 180% MATK to a 3x3 area. From floor 28 the boss is
  the Rock Golem or the Archmage, equally likely. *Assumed:* as the Skeleton Mage.
  - Alone against a full-HP Set 2 party, floor 28 / 40: Classic wins 90 / 56%, Front line 90 /
    36%, Back line 100 / 100%, No tank 100 / 96%. With +5 weapon and +3 the rest 96-100%.
- **Skeleton Sharpshooter** (designer, 2026-12-25, **locked in**): floors 21-40, 30%
  rarer than the Skeleton Knight (chance 11.2). **150 HP, 80 ATK, 10 PDEF, 10 MDEF** at Area
  Level 1 (225 / 120 / 15 / 15 on floor 21); the rest is the Skeleton Archer's: Normal speed,
  no evasion, bow range, Aimed Shot (150%, Armor Break 20). 80 ATK stays (70 was offered).
  - 2 of them with 2 Skeleton Knights, 4 battles a floor, no boss, gear at +5 weapon and +3 the
    rest, clears of floors 21-40 (Classic / Front line / Back line / No tank): 80 ATK 0 / 62 /
    41 / 95%, 70 ATK 8 / 79 / 45 / 95%; 4 Knights 25 / 79 / 45 / 100%.
- **Mimic** (designer, 2026-12-25, **locked in**): **1000 HP, 80 ATK, 50 PDEF, 50 MDEF** at Area
  Level 1 (1500 / 120 / 75 / 75 on floor 21), Fast, Nimble evasion (15%). **Exactly 1% of
  spawns** (`Spawn(percent=1)`: the others share the rest). **Runs away at the end of Cycle
  3**: no kill, no rewards; if it was the last enemy, the party wins.
  *Assumed:* floors 21-40, PATK, melee range, no skill, +5% per Area Level.
  - **LOOT NOTE (designer): the Mimic's mechanics are about loot.** **Always drops a Rare
    Bundle** (designer, 2026-12-26; `enemies.DROPS`). A battle's rewards already leave out enemies that ran away
    (`BattleResult.fled`).
- **Lesser Demon** (designer, 2026-12-25, **locked in**): **boss, floors 35-40, meant to be way
  stronger than the others. 3000 HP, 350 ATK, 60 PDEF, 60 MDEF** at Area Level 1 (5550 / 647 /
  111 / 111 on floor 35), **Fast**, no evasion. **Claw Swipe:** 200% ATK to one target. **The
  rarest of the 3 bosses, on floors 35+ too** (designer): half as common as the others (chance
  1 vs 2 vs 2 = 20%; the exact number is *assumed*). PATK, melee range, no element, +5% per Area Level.
  - Alone against a full-HP party on floor 40, wins (Classic / Front line / Back line / No
    tank): Set 2 10 / 0 / 100 / 6%, +5 weapon and +3 the rest 33 / 23 / 90 / 33%, +10 and +5
    60 / 86 / 100 / 80%.
  - Floors 35-40 with random bosses, +10 and +5 gear: 3 / 3 / 8 / 13% clears (level 21
    parties, all 3 bosses equally likely; the level 35 parties below do far better).
- **Imp** (designer, 2026-12-25, **locked in**): the first enemy of floors 41-60. **300 HP, 140 ATK,
  50 PDEF, 50 MDEF** at Area Level 1 (600 / 280 / 100 / 100 on floor 41), **Fast**, no
  evasion. **Skill: Claw Swipe** (200%), like the Lesser Demon. **As rare
  as the Demon Cultist Mage** (chance 4). *Assumed:* melee range, +5% per Area Level.
  - 4 of them, 4 battles a floor, no boss, clears of floors 41-60 (Classic / Front line / Back
    line / No tank), 24 runs: Set 1 4 / 4 / 4 / 12%, Set 2 0 / 12 / 0 / 20%, Set 3 16 / 45 / 8 /
    50%. Set 2 wipes around 42 / 46 / 45 / 48. The Cleric goes first, on floor 41-42.
  - Its speed makes it deadly: at Normal speed Set 2 clears 0 / 23 / 6 / 63%; 110 ATK or 200 HP
    change little. Only-Imp floors are a worst case.
- **Demon Cultist** (designer, 2026-12-25, **locked in**): **the baseline of floors 41-60** (chance
  16). **400 HP, 80 ATK, 40 PDEF, 40 MDEF** at Area Level 1 (800 / 160 / 80 / 80 on floor 41),
  Normal speed, Nimble evasion (15%). **Skill: Leader's Power Slash!** 200% ATK, then Armor
  Break 30. *Assumed:* melee range, one target, +5% per Area Level.
  - 4 of them, 4 battles a floor, no boss, clears of floors 41-60 (Classic / Front line / Back
    line / No tank), 16 runs: Set 1 12 / 12 / 18 / 75%, Set 2 6 / 31 / 12 / 81%, Set 3 75 /
    100 / 87 / 100%.
- **Demon Cultist Mage** (designer, 2026-12-25, **locked in**): floors 41-60, **4x rarer than the
  Demon Cultist** (chance 4). **250 HP, 170 MATK, 30 PDEF, 70 MDEF** at Area Level 1 (500 / 340 /
  60 / 140 on floor 41), Normal speed, no evasion. **Skill: Leader's Great Magic!** 200% MATK,
  then Shatter 30. *Assumed:* casts Bolt from mage range, one target, +5% per Area Level.
  - Real spawns (Cultist 67%, Cultist Mage 17%, Imp 17%), no boss, 30 runs: Set 1 3 / 13 / 26 /
    63%, Set 2 3 / 23 / 56 / 76%, Set 3 43 / 90 / 93 / 100%. Without the Mage Set 2 10 / 33 /
    56 / 70%, without the Imp 23 / 63 / 60 / 93%.
- **Demon Cultist Devout** (designer, 2026-12-25, **locked in**): **boss, floors 41-60. 3500 HP, 240
  ATK, 70 PDEF, 70 MDEF** at Area Level 1 (7000 / 480 / 140 / 140 on floor 41), Normal speed,
  no evasion. **Skill: Leader's Power Slash!** like the Demon Cultist.
- **Demon Cultist Archmage** (designer, 2026-12-25, **locked in**): **boss, floors 45-60, slightly
  rarer than the Devout** (*assumed* chance 3 vs 4 = 43%). **2500 HP, 300 MATK, 40 PDEF, 100
  MDEF** at Area Level 1 (5500 / 660 / 88 / 220 on floor 45), Normal speed, no evasion. **Skill:
  Leader's Great Magic!** like the Demon Cultist Mage; Bolt from mage range (*assumed*).
  - Goal for both (designer): **harder than the Rock Golem, slightly easier than the Lesser
    Demon.** Floors 45-60, Set 2, real spawns, the same boss every floor, 40 runs, clears
    (Classic / Front line / Back line / No tank): no boss 10 / 32 / 47 / 77%, Rock Golem 2 /
    27 / 37 / 65%, **Devout 0 / 10 / 20 / 27%, Archmage 0 / 0 / 0 / 12%**, Lesser Demon 0 / 0 /
    2 / 2%.
  - Alone against a full-HP party none is a threat to Set 2 (98-100% wins on floor 60), and
    there the Archmage takes more HP (16%) than the Lesser Demon (8%) and the Devout (4%).
- **Demon Cultist Dagger Thrower** (designer, 2026-12-25, **locked in**): floors 41-60. **300 HP, 120
  ATK, 20 PDEF, 20 MDEF** at Area Level 1 (600 / 240 / 40 / 40 on floor 41), Normal speed,
  Nimble evasion (15%). **Skill: Leader's Fast Dagger Combo!** 130% ATK to one target, **twice**:
  PDEF, the 5% minimum and evasion count on each dagger. **Half as common as
  the Demon Cultist** (chance 8). *Assumed:* bow range, +5% per Area Level.
- **Flesh Golem** (designer, 2026-12-25, **locked in**): floors 41-60. **1500 HP, 70 ATK, 100 PDEF, 100
  MDEF** at Area Level 1 (3000 / 140 / 200 / 200 on floor 41), Slow, no evasion. **Skill: Body
  Slam** (100%, Stagger 2). *Assumed:* melee range, +5% per Area Level, as rare as the Cultist
  Mage (chance 4).
  - All of floors 41-60, real spawns and bosses, no Trials, 40 runs, clears: Set 1 0 / 0 / 0 / 0%,
    Set 2 0 / 0 / 5 / 5% (wipes around 44 / 47 / 49 / 49), Set 3 2 / 12 / 17 / 57%. The parties
    stay level 35 with the same gear for all 20 floors.
  - Before the last change (Golem 1200 HP, Thrower chance 4), with both, real spawns, no boss, floors 41-60, 24 runs, clears (Classic / Front line / Back
    line / No tank): Set 1 0 / 4 / 29 / 83%, Set 2 4 / 16 / 66 / 87%, Set 3 58 / 79 / 95 / 100%.
    Set 2 against 2 Demon Cultists + 2 Throwers 8 / 33 / 20 / 62%, + 2 Flesh Golems 20 / 70 /
    87 / 100%.
- **Demon-Controlled Cultist** (designer, 2026-12-25, **locked in**): **the baseline and benchmark of
  floors 61-80** (chance 16). **1000 HP, 90 ATK, 60 PDEF, 60 MDEF** at Area Level 1 (2500 / 225 /
  150 / 150 on floor 61); the rest is the Demon Cultist's: Normal speed, Nimble evasion (15%),
  melee range, Leader's Power Slash! (200%, Armor Break 30).
  - 4 of them, 4 battles a floor, no boss, 24 runs, clears of floors 61-80 (Classic / Front line /
    Back line / No tank): Set 2 16 / 37 / 0 / 37% (wipes around 71 / 71 / 72 / 75), Set 3 87 /
    100 / 95 / 100%.
- **Lesser Demon as a normal enemy** (designer, 2026-12-25, **locked in**): floors 61-80, **4x rarer
  than the Demon-Controlled Cultist** (chance 4). **200 ATK** (the boss has 350); everything else
  is the boss's: 3000 HP, 60 PDEF, 60 MDEF, Fast, no evasion, Claw Swipe (7500 / 500 / 150 / 150
  on floor 61). No boss flag (`EnemyTemplate.as_normal(attack=200)`). The boss is unchanged.
  - Real spawns (only these two, he is 20%), no boss, 30 runs, clears of floors 61-80 (Classic /
    Front line / Back line / No tank): Set 2 0 / 16 / 0 / 0% (wipes around 65 / 66 / 65 / 65; at
    350 ATK 62-64), Set 3 53 / 53 / 36 / 43% (at 350 ATK 16 / 16 / 8 / 4%). At 5% of spawns
    Set 2 wipes around 71. Retest when the pool is bigger.
- **Demonic Mage** (designer, 2026-12-25, **locked in**): floors 61-80, **2x rarer than the
  Demon-Controlled Cultist** (chance 8). **600 HP, 150 MATK, 30 PDEF, 100 MDEF** at Area Level 1
  (1500 / 375 / 75 / 250 on floor 61), Normal speed, Normal evasion, mage range (casts Bolt).
  - Skill every 3rd turn: **Demon Magic #33!** - 180% of its MATK to everyone in a **straight
    line of 3 tiles in front of it**, up, down, left or right (it turns around freely; no diagonal), only those 3 tiles.
    Like the other enemy area skills, it lines up as many as it can with its target among them;
    it can aim at someone 3 tiles away, past its Bolt range. (`Skill.straight_line`.)
  - Spawns with the 3 enemies: Cultist 57%, Demonic Mage 29%, Lesser Demon 14%. No boss, no
    Trials, 30 runs, clears of floors 61-80 (Classic / Front line / Back line / No tank): Set 2
    0 / 16 / 0 / 3% (wipes around 66 / 66 / 68 / 66), Set 3 46 / 63 / 50 / 43%. 3 Cultists + 1
    Mage: Set 2 0 / 30 / 0 / 26% (wipes around 73-75).
- **Demon** (designer, 2026-12-25, **locked in**): boss of floors 61-80.
  **5000 HP, 500 ATK, 150 PDEF, 150 MDEF** at Area Level 1 (12500 / 1250 / 375 / 375 on floor
  61), Fast, Nimble evasion (15%), melee.
  - Skill every 3rd turn: **Demonic Hit** - 200% of its ATK to a target **in a staff's range**
    (its Basic Attack is still melee), any direction.
  - Alone against a full HP party, floor 61 -> 80 wins (Classic / Front line / Back line / No
    tank): Set 1 93 / 80 / 100 / 95% -> 76 / 43 / 100 / 88%, Set 2 100% -> 88 / 78 / 100 / 95%,
    Set 3 100%. After the 4 battles of floor 61: Set 2 81 / 83 / 93 / 86%.
- **Armored and Reinforced Flesh Golem** (designer, 2026-12-25, **locked in**): floors 61-80, **2x
  rarer than the Demon-Controlled Cultist** (chance 8). **3000 HP, 70 ATK, 100 PDEF, 100 MDEF** at
  Area Level 1 (7500 / 175 / 250 / 250 on floor 61); the rest is the Flesh Golem's: Slow, no
  evasion, melee, Body Slam (100%, Stagger 2).
  - Spawns with the 4 enemies: Cultist 44%, Demonic Mage 22%, this golem 22%, Lesser Demon 11%.
    No boss, no Trials, 30 runs, clears of floors 61-80 (Classic / Front line / Back line / No
    tank): Set 2 0 / 13 / 0 / 0% (wipes around 66 / 68 / 67 / 66), Set 3 70 / 73 / 60 / 70%.
- **Bird of Hell** (designer, 2026-12-25, **locked in**): boss of floors 61-80, **as common as the
  Demon**, a party wiper; Set 2
  isn't expected to beat it. **7500 HP, 350 MATK, 120 PDEF, 120 MDEF** at Area Level 1 (18750 /
  875 / 300 / 300 on floor 61), Fast, Nimble evasion (15%). Mage range (casts Bolt).
  - Skill every 3rd turn: **Agonizing Scream** - 150% of its MATK to **all enemies**, at any
    distance.
  - Alone against a full HP party, floor 61 -> 80 wins (Classic / Front line / Back line / No
    tank): Set 1 37 / 17 / 92 / 45% -> 12 / 2 / 72 / 27%, Set 2 40 / 25 / 97 / 67% -> 32 / 5 / 87
    / 50%, Set 3 100% -> 100 / 95 / 100 / 97%, Set 4 100%.
  - Floors 61-80 with real spawns and both bosses, 24 runs: Set 3 0%, Set 4 50 / 41 / 58 / 62%.
- **Demonic Bow Cultist** (designer, 2026-12-25, **locked in**): floors 61-80, **2x rarer than the
  Demon-Controlled Cultist** (chance 8). **800 HP, 110 MATK, 40 PDEF, 40 MDEF** at Area Level 1
  (2000 / 275 / 100 / 100 on floor 61), Normal speed, Normal evasion, bow range. A bow that deals
  **MATK**: a plain Basic Attack at 100% MATK, not a Bolt.
  - Skill every 3rd turn: **Demonic Barrage!** - 120% of its MATK to one target **3 times** (own
    evasion and MDEF on each).
- **Epic Mimic** (designer, 2026-12-25, **locked in**): **2500 HP, 150 ATK, 100 PDEF, 100 MDEF** at
  Area Level 1 (6250 / 375 / 250 / 250 on floor 61), Normal speed, Normal evasion; the rest is
  the Mimic's: exactly 1% of spawns, no skill, runs away at the end of Cycle 3. *Assumed:* floors
  61-80.
  - **LOOT NOTE (designer): always drops an Epic Bundle.** For the loot chat.
  - 1 with 2 Demon-Controlled Cultists: killed in time 90-100% of the time by Set 2, 100% by
    Sets 3 and 4.
- **Crandro, Leader's Right Hand Man** (designer, 2026-12-25, **locked in**): the hard boss of floors
  61-80, a one-shotter; not many are expected to beat him without grinding. **Exactly 5% of boss
  rooms.** **10000 HP, 600 MATK, 130 PDEF, 130 MDEF** at Area Level 1 (25000 / 1500 / 325 / 325
  on floor 61), Slow, Nimble evasion (15%). *Assumed:* mage range (casts Bolt).
  - Skill every 3rd turn: **This is our great POWER!** - 400% of his MATK to one target.
  - Alone against a full HP party, floor 61 -> 80 wins (Classic / Front line / Back line / No
    tank): Set 1 6 / 0 / 93 / 80% -> 0 / 0 / 86 / 70%, Set 2 20 / 6 / 90 / 93% -> 6 / 6 / 86 /
    93%, Set 3 90 / 100 / 100 / 100% -> 80 / 83 / 100 / 100%, Set 4 100%.
  - With all three added, Set 4's real run of floors 1-80 without Trials: 52 / 35 / 47 / 70%.
- **Ascended Cultist** (designer, 2026-12-25, **locked in**): **the baseline and benchmark of floors
  81-100** (chance 16). **5000 HP, 200 ATK, 120 PDEF, 120 MDEF** at Area Level 1 (15000 / 600 /
  360 / 360 on floor 81), Fast, Nimble evasion (15%). *Assumed:* PATK, melee range.
  - Skill every 3rd turn: **Ida** - 250% of its ATK to one target. **If it kills, its cooldown is
    1 turn shorter** (it comes on the 2nd turn after instead of the 3rd). (Tried -2 first: no
    real difference in clears.)
  - **New mechanic: cooldown reduction on kill** (`Skill.kill_cooldown`,
    `EnemySkillTimer.reduce`). Only a kill by the skill itself counts, not a Basic Attack's; the
    skill comes on the enemy's next turn at the earliest.
  - Only this enemy (2-4 a battle), no boss, 24 runs, floors 81-100: Set 2 0 / 4 / 0 / 0% (wipes
    around 85 / 83 / 86 / 82), Set 4 33 / 16 / 16 / 16% (93 / 89 / 92 / 86), Set 5 100%.
- **Ascended Cultist Mage** (designer, 2026-12-25, **locked in**): floors 81-100. **4000 HP, 400
  MATK, 110 PDEF, 250 MDEF** at Area Level 1 (12000 / 1200 / 330 / 750 on floor 81), Normal
  speed, Nimble evasion (15%), mage range (casts Bolt). **4x rarer** than the Ascended
  Cultist (chance 4).
  - Skill every 3rd turn: **Mys** - 300% of its MATK to one target, then **Armor Break 50 and
    Shatter 50 on every other enemy** (everyone it did not target; `Skill.others_break`), **until
    the end of the next Cycle** (the exception: every other Armor Break and Shatter ends at this
    Cycle's end). *Assumed:* only if the hit lands.
  - 160 fresh fights (2 Cultists + 1 Mage, floor 81, Set 2): 45 Bolts and 1 Mys at 60 PDEF, 102
    and 5 at 150, 115 and 9 at 250. (First try, 2500 HP / 60 MDEF / Slow: 3 Bolts, no Mys.)
- **Demon-Possessed Golem** (designer, 2026-12-25, **locked in**): floors 81-100. **10000 HP, 150
  ATK, 250 PDEF, 250 MDEF** at Area Level 1 (30000 / 450 / 750 / 750 on floor 81), Slow, Normal
  evasion, melee. *Assumed:* "2x of Ascended Cultist" = **2x rarer** (chance 8).
  - Skill every 3rd turn: **Tar** - 300% of its ATK to one target, then **Stagger 3**.
- **Ascended Cultist Shaman** (designer, 2026-12-25, **locked in**): floors 81-100. **3000 HP, 150
  MATK, 250 PDEF, 400 MDEF** at Area Level 1 (9000 / 450 / 750 / 1200 on floor 81), Normal speed
  and evasion. **2x rarer than the Mage** (chance 2). *Assumed:* mage range (casts Bolt).
  - Skill every 3rd turn: **Ten** - **Disoriented** (deal 50% damage) on **all enemies until the
    end of the next Cycle** (like Mys). No damage, any range, *assumed:* can't be evaded
    (`Skill.disorient_all`).
  - Passive: **Save Me!** - **Immortality**: fatal damage leaves it at 1 HP and it can't die for
    the rest of the Cycle; at the next **Cycle Start it heals 50% of its max HP**. *Assumed:*
    **once per battle** (the players' is once per floor). (`Enemy.save_me`)
  - **Ten stays rare on purpose** (designer: it's annoying). Save Me! worked in every test fight; Ten is rare (it dies before its
    3rd turn): 5 casts in 192 fresh fights with Set 2, 8 at 300 PDEF, 11 at 400; none at the
    first 100 PDEF.
  - All four floors 81-100 enemies, no boss, 16 runs: Set 2 0% (wipes around 84 / 82 / 85 / 82),
    Set 4 6 / 6 / 6 / 12%, Set 5 100%.
- **Legendary Mimic** (designer, 2026-12-25, **locked in**): **100000 HP, 500 ATK, 500 PDEF, 500
  MDEF** at Area Level 1 (300000 / 1500 / 1500 / 1500 on floor 81), Normal speed, Normal
  evasion. **Runs away at the end of Cycle 3** like the other Mimics (confirmed).
  *Assumed:* melee, floors 81-100.
  - Its skill is **The Legendary Mimic**: **it always comes alone** - no other enemy in that
    battle, even when Trials add enemies (`EnemyTemplate.alone`, `pick_alone`). It has no attack skill.
  - **0.5% chance.** *Assumed:* of **normal battles** (not of each enemy, as the other Mimics'
    1% is), so about 1 run in 3 meets one on floors 81-100.
  - **LOOT NOTE (designer): always drops a Legendary Bundle.** That's why it's hard: it's a
    **DPS check**. For the loot chat.
  - Next (designer): **2 normal bosses for floors 81-99**; floor 100 is the Leader's.
  - Killed before it runs, full-HP party, floor 81: Sets 2 and 4 never; Set 5 0 / 100 / 18 / 75%.
    If it never ran: Set 2 62 / 75 / 93 / 62% in 21-33 Cycles, Sets 4 and 5 always.
- **Bosses of floors 81-99** (designer, 2026-12-25, **locked in**). **The goal: Set 2 can beat 1-2,
  Set 5 a bunch.**
  - **Higher Demon**: **60000 HP, 500 ATK, 333 PDEF, 333 MDEF** at Area Level 1 (180000 / 1500 /
    999 / 999 on floor 81), Normal speed and evasion, *assumed* melee. Skill every 3rd turn:
    **Demonic Devastation** - 120% of its ATK to **all enemies**. (First 600 ATK and 200%:
    "too much".)
  - **Braka, Son of Idatenmystar**: **100000 HP, 600 MATK, 400 PDEF, 600 MDEF** at Area Level 1
    (300000 / 1800 / 1200 / 1800 on floor 81), Normal speed, Nimble evasion (15%), *assumed* mage
    range (casts Bolt). Skill every 3rd turn: **You will Submit!** - 500% of its MATK to one
    target. **4x rarer** than the Higher Demon (chance 1 to 4; "could change").
  - Alone, full-HP Set 2 on floor 81: Higher Demon 78 / 96 / 93 / 15% wins, Braka 43 / 81 / 87 /
    56%. Sets 4 and 5 (almost) always win.
  - Floors 81-99 with every enemy and boss, 16 runs: Set 2 wipes around 82 / 81 / 82 / 81, Set 4
    83 / 83 / 84 / 82, Set 5 clears 31 / 68 / 62 / 68% (wipes around 95 / 94 / 96 / 92).
  - Set 5 with only one of the two: Higher Demon 65% clears on average, Braka 57% (65% at the
    first 75000 HP), so Braka is slightly harder.
- **Idatenmystar, Leader of the Demonic Cult** (designer, 2026-12-25, **locked in**): **the floor
  100 boss** (`DIFFICULTY_1_FINAL_BOSS`; stall damage can't kill him). **200000 HP, 800 MATK, 500
  PDEF, 500 MDEF** at Area Level 1 (690000 / 2760 / 1725 / 1725 on floor 100), Fast, Nimble
  evasion (15%), *assumed* mage range (casts Bolt).
  - **Two skills at set Cycles, not every 3rd turn** (new: `skill_clock`, `SkillClock`):
    - **Cycle 5: Demonic Advent** - a buff: **+400 MATK, +200 PDEF, +200 MDEF**. *Assumed:* for
      the rest of the battle, Area Level 1 numbers like his own (+1380 / +690 / +690 on floor 100).
    - **Cycle 15, then every 5 Cycles: Hyper Demonic Devastation** - 500% of his MATK to **all
      enemies** (20700 on floor 100).
    - *Assumed:* Stunned on that Cycle = it comes on his next turn; Windswept = 1 Cycle later;
      Trials that make skills more often take 1 Cycle off each number.
  - Aggro doesn't cancel them (see Aggro).
  - **The goal (designer): Set 5 beats him cleanly, Set 4 at most 10% of the time.** After floor
    100's 4 battles, 32 runs: Set 4 3 / 9 / 3 / 0%, Set 5 81 / 100 / 100 / 93%. (At the first
    150000 HP Set 4 won 9 / 28 / 31 / 0%.)
- **Full-run gear test, floors 1-100** (designer's sets, 2026-12-25): one gear range by Character Level needed,
  everything +5 / +15 / +25, real battles, bosses and heals, no Trials, gear never changes, 6 runs per party
  (24 a set). Median floor a run ends on: 1-11 24 / 30 / 41; 12-21 27 / 36 / 48; 22-34 44 / 61 / 63;
  35-45 61 / 65 / 81; 46-57 71 / 82 / 95 (0 / 0 / 2 clears); Any 82 / 100 / 100 (0 / 12 / 18 clears).
  - *Assumed:* the character is at the top Level of the range (Any: 100), Item Level 1 / 1 / 2 / 3 / 4 / 5,
    Mastery 3 / 5 / 8 / 10 / 15 / 15, Intermediate class from 35-45 up (rank 3, then 5). A slot with nothing usable
    in the range takes the best lower gear. Battles stop at 50 Cycles and count as a loss (45 of 432 runs).
  - The designer: 46-57 at +25 barely clearing floor 100 (2 of 24) "seems fine".
- **2-token test (600 Trial Difficulty), all +25 sets** (2026-12-25; same setup plus Floor Trials, none taken
  after 600): 1 clear in 144 runs. Any gear, 32 runs each way: always the rarest Trial 0 clears (median floor 81);
  the least dangerous Trials that still reach 600: 1 clear (median floor 84). Without Trials it was 18 of 24.
  46-57 gear, 8 runs each way: 0 clears (median 66 / 81). *Assumed:* how dangerous each Trial is = my own scores.
- **+35 for 2 tokens, +50 for 3 tokens** (2026-12-25, same setup):
  - The designer expected Any +35 to do 600 cleanly. It cleared 5 of 23 picking careful Trials (all Front line, 5 of 6;
    the other parties 0), 0 of 16 always taking the rarest.
  - **700 needs Challenger:** without it the rarest picks stop at 699 (300 simulated runs); total Challenger 4
    reaches 700 in 47%, 8 in 91%. The 700 tests use 4 Rare helmets with Challenger 2.
  - Any +50 at 700, Mastery 19 / 20: 0 of 61 (median floor 84-88). Level 75 +50 with 1-2 Dungeon Reward Chest items
    each (Mage and Cleric 1): 1 of 45 (Front line, Mastery 20, 3 tokens).
  - The Any set is level 100 and already had some chest items, so level 75 is not a step up from it.
- **Minmaxed mods at 700** (2026-12-25). **Intended (designer): 700 is for high-end gear, Legendary +40 or more with
  minmaxed mods;** 600 is a challenge that late-game gear barely edges out. Mods will be swappable. Test: Any set
  (level 100, some chest items), Mastery 20, Challenger 2 on every helmet, always the rarest Trial:
  - Legendary +50 minmaxed: 23 of 24. Legendary +40 minmaxed: 15 of 20 (Front line 0 of 5, the others 15 of 15;
    13 runs got 3 tokens, 2 got 2). Normal +50 minmaxed (Rare helmets): 19 of 20. Legendary +50 random mods: 3 of 20.
  - Without evasion mods 16 of 16, without % Damage mods 13 of 16 (Legendary +50).
  - Idatenmystar (4.1-6.4 million HP with those Trials) died in 1 Cycle in the 3 fights checked: Fireball hit for 5.3 million. No bug:
    ~24,700 MATK x % Damage (+152%) x spell % x CRIT DMG (~+1500%, ~330% each from weapon, orb and 2 rings: every
    improvement rolls 20-40% again).
  - Normal keeps up because its 3 mods share the +50; Legendary spreads it over 6.
  - *Assumed:* best mod types per role by my own score, highest Mod Rarity the item allows, values and improvements
    rolled normally, improvements spread evenly.
  - **CRIT DMG mods stay as they are** (designer, 2026-12-25): the 1-Cycle boss kill is fine. Full Legendary +50 with
    minmaxed mods is so far off that the party would have ~50 tokens by then: it already won, or it ground too long
    and lost. **It's a race: judge balance by the gear parties have while racing to 10 tokens, not by maxed gear.**
- **Daemian, the Cultist's Spy and Looter** (designer, 2026-12-25, **locked in**): **the hard, rare
  boss of floors 41-60: exactly 1% of boss rooms** (`Spawn(percent=1)`; about 18% of runs
  through all 20 floors meet him). **5000 HP, 450 ATK, 150 PDEF, 150 MDEF** at Area Level 1
  (10000 / 900 / 300 / 300 on floor 41). **Skill: See ya!** 250% ATK to one target.
  Normal speed, no evasion, melee range, +5% per Area Level; he doesn't run away.
  - **Loot (designer, 2026-12-26, in the game): 5,000 gold, a guaranteed Bundle (floor's rarity chances), 10-20
    Enhancement Crystals and 3-5 Reforging Crystals** (`enemies.GOLD`, `DROPS`).
  - Alone against a full-HP party on floor 41 / 60, 30 runs, wins: Set 1 Classic 40 / 10%, Front
    line 63 / 20%, Back line 100 / 93%, No tank 96 / 100%; Set 2 86 / 60%, 56 / 30%, 100 / 100%,
    100 / 96%; Set 3 100 / 80%, 100 / 96%, 100 / 100%, 100 / 100%. The Lesser Demon and the
    Cultist Archmage lose to Set 2 every time.
- **The Leader** the Demon Cultists shout about in their skill names **is the floor 100 boss**
  (designer, 2026-12-25). Numbers and skills not designed yet.
- **All enemy numbers are Area Level 1 numbers** (confirmed), floors 21+ included.
- **Test gear sets** (designer, 2026-12-25; the designer names one per test, **Set 1 first**).
  All Normal items of Item Level 1, on the 4 test parties. A "+N" item starts with 1-2
  random mods, then random inherent / mod steps up to +N.
  - **Set 1:** level 1 gear, **every item +5** (Character Level 1, 100 Attribute Points).
  - **Set 2:** level 10-21 gear, **no enhancements** (all +0, no mods).
  - **Set 3:** level 10-21 gear, **only the weapon +5**, the rest +0.
  - Sets 2 and 3, *assumed:* Character Level 21 (200 Attribute Points, each build's split
    kept), class rank 3, Weapon / Element Mastery 5, Skill Level 1.
  - Level 10-21 gear. Melee and Tank: Steel Helmet, Plate Armor, Plate Gloves, Iron
    Greaves, Plated Pants, 2 Health Rings, Vigor Amulet, Mark of Aggression (Faint) I (Tank:
    Turtle), Ianium Sword / Disanium Axe / Disanium Spear. Archer: Thick Hood, Thief's Garb,
    Hide Boots, Thief's Shorts, Attacker's Ring, Nimble Ring, Junassi Quiver, Junassi Bow.
    Mage and Cleric: the Apprentice set and Staff (Fire), Magical Amulet, Non-Cracked Orb,
    Health Ring + Mana Ring (Cleric: Healer Ring). Lower ones, as nothing at 10-21 fits:
    Leather / Rope / Chain Belt, the Archer's Beast Hide Gloves (9) and Finger Amulet (1).
  - Tried and dropped (designer): the same gear at +5, weapon +10; against the floor 1-20
    enemies grown to Area Levels 11-20 it cleared 97-100% without Trials.
- **Test gear sets for floors 41-60** (designer, 2026-12-25), numbered from 1 again: Character
  Level 35, level 31-40 area. **Set 1:** the level 10-21
  gear of floors 21-40 (its Set 2) with **everything +10** (+5 was too weak): a party that
  just passed floor 40 and enters 41 (goal: clearly passes 40, with about 20% HP left). **Set 2: level 35 gear, all +5 - the real benchmark.**
  **Set 3:** weapon +15, the rest +10 (parties that grind; the unrealistic check).
  - *Assumed:* 270 Attribute Points (each build's split about kept), Normal items of Item
    Level 2 (Set 1: Item Level 1) that a level 35 character can wear, class rank 5 (no Intermediate class yet),
    Mastery 8, Skill Level 1. +5 / +10 / +15 items start with 1-2 random mods.
  - Sets 2 and 3. Melee: Junassi Helmet, Plate Armor, Spiky Gloves, Steel Greaves, Steel Belt, Layered Pants,
    2 Vigor Rings, Sword / Axe Amulet (Spearman: 7 Colored), Mark of Aggression (Beating) I;
    Disanium Sword / Vantanium Axe / Bone Spear. Tank: Mythril-Ianium Alloy Plate, 7 Colored
    Amulet, Turtle (Beating) I. Archer: Thick Hood, Enchanted Nimble Garb and Shorts, Fast Hide
    Gloves, Harusian's Threads, Belt of Evasion, Attacker's + Vigor Ring, Bow Amulet, Nikalium
    Quiver, Disanium Bow. Mage and Cleric: Student Hat, Robes, Gloves, Shoes and Staff (Fire),
    Top Student Pants, Belt of Mana, Staff Amulet, Cyan Orb, Vigor + Wizard's Ring (Cleric:
    Healer Ring). Lower ones, as nothing nearer fits: Plate Armor (10), Thick Hood (19).
  - Floors 31-40, real spawns and bosses, no Trials, 24 runs, clears (Classic / Front line /
    Back line / No tank): Set 1 10 / 37 / 25 / 65% (40 runs; at +5 0 / 15 / 5 /
    42%), Set 2 20 / 62 / 66 / 91%, Set 3 95 / 100 / 83 /
    95%.
  - **20% HP left hardly happens:** a party either wipes or snowballs. Set 1's clears end floor
    40 with 35 / 76 / 73 / 85% HP on average (10% heal per floor, quick wins heal back up).
- **Test gear sets for floors 61-80** (designer, 2026-12-25), numbered from 1 again: Character
  Level 44, gear up to level 46. **Set 1:** the level 35 gear, all +10. **Set 2: new gear, all +5 -
  the benchmark.** **Set 3:** new gear, weapon +15, the rest +10, **the only one with
  Intermediate classes**.
  - *Assumed:* 315 Attribute Points, Normal items of Item Level 3 (Set 1: Item Level 2), class rank
    5, Mastery 10, Skill Level 1; Set 3: the Adept classes, Defender and Generalist at rank 3.
    Items start with 1-2 random mods. A level 44 character can't wear level 45-46 items, so the
    gear stops at 44.
  - Melee puts 45 DEX (Spearman 65) in for the Disanium Greaves and the Belt of Strength. Melee:
    Junassi Helmet, Plate Armor, Heavy Gloves, Layered Steel Pants, 2 Vigor Rings, Sword / Axe
    Amulet (Spearman: 7 Colored), Mark of Aggression (Beating) II; Vantanium Sword and Spear,
    Fortima Alloy Axe. Tank: Mythril-Ianium Alloy Plate, Grounded Boots, Steel Belt, Unmovable
    Amulet, Turtle (Beating) II. Archer: Watcher's Hood, Enchanted Nimble Garb and Shorts, Fast
    Hide Gloves, Junassi Boots, Belt of Evasion, Attacker's + Vigor Ring, Bow Amulet, Vantanium
    Quiver and Bow. Mage and Cleric: Instructor Hat, Gloves, Shoes and Staff (Fire), Top Student
    Robes and Pants, Belt of Mana, Staff Amulet, Blue Orb, Vigor + Nikalium Ring (Cleric:
    Cleric's Ring).
  - Floors 51-60, real spawns and bosses, no Trials, 40 runs, clears (Classic / Front line / Back
    line / No tank): Set 1 60 / 67 / 100 / 97%, Set 2 70 / 85 / 95 / 95%, Set 3 100% (with or
    without Intermediate classes).
  - **Set 4** (designer, 2026-12-25): the "party that probably got to floor 100 already": weapon
    +25, the rest +20, everyone a **rank 5 Intermediate** class. *Assumed:* the same Level 44
    characters, gear and Mastery 10 as Sets 2 and 3; the Defender picks Double Block Chance.
    One real run (`DungeonRun`) from floor 1 to 80, no level ups or new gear on the way: without
    Trials it clears 55 / 37 / 47 / 57% (Classic / Front line / Back line / No tank, 40 runs each;
    no wipe before floor 65); with a random Trial every floor 0% (30 runs each; most wipe on
    floors 50-61).
- **Test gear sets for floors 81-100** (designer, 2026-12-25), numbered from 1 again. Everyone
  Mastery 15. **Set 1:** the floors 61-80 Set 3 (level 44, weapon +15, rest +10, Intermediate rank
  3). **Set 2, the benchmark: transition gear** - half the slots still Set 1's gear at its +15 /
  +10, half the new gear at +3. **Sets 3, 4, 5:** all new gear at **+0, +10, +25**. New gear =
  level 58 or lower. (+50 sets were dropped: +25 is already very strong.)
  - *Assumed:* Sets 2-5 are Character Level 58 with 385 Attribute Points; new gear is Normal, Item
    Level 4, with 1-2 random mods; Intermediate rank 4 in Set 2 and rank 5 in Sets 3-5 (Defender:
    Double Block Chance); Skill Level 1. Set 2: 5 or 6 of the 11 slots are new, random per
    character and run.
  - New gear. Melee: Junassi Helmet, Plate Armor, Caera's Grip, Disanium Greaves, Caera's Brutal
    Belt, Disanium Leggings, 2 Rings of Prowess, Mark of Aggression (Power), Sword / Axe / 7
    Colored Amulet; Rieva's Ring Sword, Crushing Axe, Shining Spear. Tank: Disanium-Reinforced
    Plate, Dragon's Blood Amulet, Turtle (Unmoving), Vantanium Sword, the rest as at level 44.
    Archer: Sama's Gloves and Quiver, Disanium Leggings, 2 Rings of Prowess. Mage and Cleric:
    Black Flame Staff, Rainbow Kaleidoscope, Ring(s) of Magic.
  - **The goal for floors 81-100 (designer): Set 2 gets 2-5 floors in**, farms gear there and
    grows toward Set 5; **Set 5 should beat them.**
  - The floors 61-80 enemies and bosses scaled to floors 81-100, clears Classic / Front line / Back
    line / No tank (24-30 runs): Set 1 0 / 0 / 0 / 4%, **Set 2 0%** (without bosses 80 / 56 / 66 /
    76%), Set 3 0%, Set 4 37 / 58 / 54 / 58%, Set 5 100%.
  - Damage per Cycle (first 4 Cycles, one boss with 450 PDEF and MDEF), in thousands: Set 1 12 /
    22 / 19 / 21, **Set 2 16 / 35 / 24 / 29**, Set 3 16 / 39 / 22 / 28, Set 4 31 / 86 / 45 / 65,
    Set 5 71 / 214 / 110 / 168.
- **Goblin General** (designer, **locked in** 2026-12-25): the **boss of floors 1-20**. **600 HP, 80
  ATK, 25 PDEF, 25 MDEF** at Area Level 1 (500 HP / 50 ATK was too weak; 750 / 80 was
  cut to 600: its ATK makes most of the difficulty), Normal
  speed, no evasion. **Skill: Hard Stab.** Full runs of floors 1-20 (same geared
  level 1 parties, 50 runs each): 100% clears without Trials; taking a random Trial
  every floor: Back line 62%, Classic 80%, Front line 96%, No tank 100%. PATK,
  Melee, no element, +5% per Area Level like the Goblin. The spawn
  lists are `DIFFICULTY_1_ENEMIES` / `DIFFICULTY_1_BOSSES` (`rpg/enemies.py`).
- **Spawning:** each template has a **chance to spawn in a dungeon inside a
  floor range** (e.g. the easiest dungeon: Goblins on floors 1-20; from
  21 something else). The chance is a weight against the other spawns open
  on that floor.
- **Normal battles: 2-4 enemies without Floor Trials; boss rooms: always
  1.** Trials can raise the minimum or the maximum, **hard cap 8**.
- **Bosses** come from a boss pool the same way (by floor range). **Only
  the floor-100 boss is truly unique**, and **stall damage can't kill it**
  (it stops at 1 HP), so nobody can stall it to death.
- **Difficulty** is a number per dungeon (the first is 1; later ones 3, 5,
  7...). It feeds stall damage and Floor Trials: the same floor at
  difficulty 3 is much harder than at 1.
- Stall damage stays 10 x floor x difficulty: if nobody takes damage for
  3 Cycles on floor 100, everyone dying is fine.

### Floor Trials (`rpg/trials.py`, 2026-12-16)
- A Trial **makes enemies stronger and gives the party a reward bonus**
  (exp, gold or loot; some guarantee things, e.g. a rare item).
- **After beating a floor's boss, 3 different Trials are offered at
  random** from the pool, and the Trial Preference picks one (or passes). It applies from the next floor on, for the current run only.
  Floor 1 has none; clearing floor 100 ends the run, so no Trial there.
- **The party can pass.** It misses the bonus, but avoids the risk: it's a
  race, and a bad Trial can cost floors through a wipe.
- **Balance watch (designer, 2026-12-26, playtest 1):** early Trials feel a bit too much for what they give, so **not
  taking any seems to be the meta** early on. Not changed yet. (AI rivals take none either: tested, that gets them deep
  the fastest.)
  - **Planned, not built (designer, 2026-12-26):** Trials unlock for a party once it **reaches floor 10 for the first
    time**; before that none are offered (now: from floor 1's boss on). When they unlock, **tell the player that Trials are
    fully on by default**, so they set them properly from then on. Claude's party has to be told too (its answers and
    `GUIDE.md`). **They start in the next run** (designer), so the player can set them first.
- **Grades I-V** (cap raised from III, 2026-12-16): the same Trial can
  come up again, up to V. Each grade has its own numbers; they **replace**
  each other, they don't multiply. **Sharpened Blade: enemies +5 / 15 / 25%
  damage, party +10 / 25 / 50% exp** at I-III (IV-V drafted: 35 / 50%,
  75 / 100%). **A Trial at V leaves the pool.** Different Trials add up.
- **Trial Preference** (`TrialPreference`, set before entering) picks one
  of the 3 offered:
  - **Whitelist:** always taken first, **ignoring every limit**.
  - **Blacklist:** never taken - **another offered Trial is picked
    instead.** If all 3 are blacklisted (or otherwise not allowed), pass.
  - **Limits:** take any other Trial only while a stat buff stays under an
    amount, e.g. "enemy damage at most +50%" (counts the total after taking
    it, for bosses and normal enemies alike). Otherwise it's skipped. Also on the Trials themselves (designer,
    2026-12-26): **how many are taken in a run** (take 1, then pass; a higher level of the same one counts again) and
    **the highest level** of one.
  - **Ranked preferred rewards:** with several Trials to pick from (two
    whitelisted, or several allowed), take the one giving the most of the
    top-ranked reward (exp, gold or loot), then the next. One reward alone
    = a full gold or exp farm.
  - **Tiebreak, picked by the party:** "harder" or "easier" - if rewards
    don't decide, take the Trial that makes enemies harder (or easier).
    Then the first offered. *Placeholder:* "how hard" is a rough score
    (`THREAT_WEIGHTS`: % effects as they are, flat ones scaled, e.g. +1
    Movement counts like +10%). Default tiebreak: easier.
- **Who it hits:** some are boss-only, some non-boss only; unstated = all.
- **The pool depends on difficulty and floor:** one pool per 20 floors
  (1-20, 21-40, 41-60, 61-80, 81-100).
- **Enemy count:** 2-4 without Trials; Trials raise the minimum or maximum,
  hard cap 8.
- **How effects work (built):** % more damage applies to every enemy hit
  after defense; skill damage % adds on top for enemy skills; HP, PDEF and
  MDEF are % of the enemy's numbers; EVA, Movement and Initiative are flat
  (MAX EVA rises with EVA); "skill more often" takes the skill from every
  3rd turn to every 2nd; an element Trial gives an element only to enemies
  without one. Exp and gold % multiply each battle's rewards; loot %
  raises drop chances; a guaranteed item is a Bundle of that rarity from
  the next boss, once, on top of its own drop (`GUARANTEED_BUNDLES`).
- **Difficulty 1 pool** (numbers in `rpg/trials.py`; designer's
  balance pass done 2026-12-16):
  - All floors: Sharpened Blade (damage / exp), Thick Hide (HP / gold),
    Iron Skin (PDEF / exp), Warded (MDEF / exp).
  - 1-20: Swarm (more enemies, non-boss), Big Game (boss HP / loot),
    Scouts (Initiative 1/2/2/2/3, EVA 0/0/2/4/4 / exp, 50% at V), Tough
    Crowd (non-boss HP, PDEF, MDEF / gold).
  - 21-40: Quick Feet (Movement, Initiative), Practiced Arts (skill
    damage), Slippery (EVA 2/4/6/8/10, non-boss / loot), Champion's Guard
    (boss damage; III rare item, V epic), Hardened (PDEF and MDEF / loot),
    Boss Fury (boss skills every 2nd turn and harder / gold).
  - 41-60: Horde (many more enemies), Berserk (more damage, less defense),
    Ember Coating (fire attacks), War Drums (damage, Movement / exp, gold),
    Ambush (non-boss Initiative, EVA 5/5/5/5/10 / loot), **Earthen**
    (designer's: Earth element, enemy skills Stagger 1 on hit, skill damage
    +10..50% / loot 20..100%).
  - 61-80: Relentless (skills every 2nd turn; III rare, V epic), Juggernaut
    (boss HP and damage; III and V epic), Phantom Step (non-boss EVA
    5/8/10/15/20 / exp and gold 20..100%), Elite Guard (non-boss HP and
    damage), Infernal (fire, much harder skills), **Armor Breaker**
    (designer's: every enemy hit is Armor Break 1..5 / exp and gold 10..50%).
  - 81-100: Legion (full battles), **Overlord** (boss everything / exp,
    gold, loot 50/100/150/200/200%; III a legendary, **V 3 legendary
    items**), Bloodlust (far more damage), **Titan** (boss HP and defenses /
    exp, gold, loot 20..100%; **V 2 legendary items**), Doom March
    (Movement, Initiative, damage), **Glass Body** (designer's: PDEF and
    MDEF become 0 and are added to PATK or MATK by enemy type, +30..150%
    damage / loot 60..300%; V epic).
  - Each pool keeps the previous tier's Trials (staples always), so grades
    can still climb after the pool moves on.
- **Trial rarity (weights):** every Trial has a weight in each 20-floor
  bucket - its chance to be one of the 3 offered. Rated **only inside its
  bucket**: the bigger the total reward (all grades, guarantees counted:
  rare 50, epic 100, legendary 200 each), the rarer. Draft: weight 10 for
  the bucket's smallest reward, down to 1 (`WEIGHTS` in `rpg/trials.py`).
  Collecting 5 copies of a rare Trial is meant to be hard: on floors
  81-100 Overlord shows up in about 4% of offers (Iron Skin about 39%),
  and a party grabbing Overlord every time reaches Overlord V in about 3%
  of runs.
- **EVA is very strong** (designer): an enemy at 50% EVA is close to
  broken, and most enemies have base EVA by floor 60, so EVA Trials stay
  small.
- **Demon Lord's Token (TEMPORARY, first playtest only):** clearing floor
  100 gives 1 token, or 2 / 3 with enough **Trial Difficulty**. **The first
  party to collect 10 tokens wins the playtest** (checked at the end of a round; ties play on, see "The game"). Trial Difficulty adds up
  over the run: each Trial taken adds its weight inverted (11 - weight, so
  a weight-1 Trial adds 10). (`rpg/dungeon.py`: `TOKEN_THRESHOLDS`,
  `TOKENS_TO_WIN`; `rpg/trials.py`: `trial_difficulty`.)
- **Secret reward:** clear a **difficulty 1** dungeon's floor-100 boss with
  **Overlord V and Titan V** active -> a **4th Dungeon Reward
  Chest**, an item or currency like the 3rd (designer, 2026-12-26: for
  now, instead of a guaranteed unique item)
  (`SECRETS` in `rpg/trials.py`; named "Hell Crowned" as a placeholder).
- *Guesses:* Glass Body converts defense to attack 1:1, after the other
  PDEF/MDEF Trials; an enemy keeps one element (the first element Trial
  taken wins, its own element always wins); Earthen's Stagger needs the
  skill to land (not evaded).
- Test run: four basic sword users that cleared all 100 floors without
  Trials wipe on floor 20 taking every Trial.

### Classes (`rpg/classes.py`, started 2026-12-16)
- Every character has a **Character Level**. **At the start you pick a
  beginner class.** Classes have **several perks (upsides)**, so choose
  wisely. A class **doesn't limit weapons** (but why pick Axe Trainee to
  use a sword).
- **Weapon Trainee classes** (beginner) - for hyperfocusing one weapon:
  ```
  Class: Axe Trainee
  Perks:
    Axe Learner: 2x Axe Weapon Mastery EXP
    Studious: +25% Character EXP
  ```
  **Sword, Axe, Spear, Bow Trainee; Mage Trainee** (2x **Element Mastery**
  EXP - every element's, each still levels on its own); **Cleric
  Trainee** (2x Holy Magic - designer's "maybe"). **No Tome Trainee:**
  tomes are legendary artifacts of the world; nobody trains with one.
- **All-Rounder** (beginner, "I want to try it all"):
  Jack of All Trades: +10% PATK and MATK, +10% PDEF and MDEF.
  Rank 3 - **Nimble:** +10% EVA. Rank 5 - **Great Initiator:** +2 Initiative.
- **Novice Duelist** (beginner):
  - **Dual-Wield:** a **melee main weapon** (sword, axe or spear) can go
    in the **subweapon slot**. It adds **half its ATK as an ATK bonus** to
    the main weapon's attacks. **Both weapons must be the same type.**
    Enables the **Dual Wield skills** (below).
  - **Dual Wielding innately costs -1 Movement and -1 Initiative** (any
    class, on top of Novice; built in `Character.stats()`).
  - **Second-Weapon:** the second weapon **Follows Up like a dagger**, at
    its **full** ATK.
  - **Novice:** -20% PATK, **-30 MAX EVA (flat: 50% -> 20%** unless
    raised; the 95% hard cap stays), -1 Movement.
  - **Design intent:** Novice Duelist is **the best beginner class**, but
    you have to live with its nerfs early on.
  - **It slowly loses Novice:** rank 3 - **Adept:** +1 Movement, +30 MAX
    EVA; rank 5 - **Not a Novice:** +20% PATK (Novice fully undone).
- **Ranks 1-5:** each rank up costs **gold** and has an **attribute /
  stat requirement**: **enough of the class's main attribute** (designer,
  2026-12-26), ranks 2 / 3 / 4 / 5: **beginner 100 / 130 / 150 / 170,
  intermediate 220 / 250 / 270 / 300**. STR: Sword, Axe, Spear classes and
  both Duelists; DEX: Bow, Thief, Assassin; INT: Mage, Cleric; VIT:
  Blocker, Defender; All-Rounder and Generalist: whichever is highest.
  *Assumed:* gear counts, like for equipment requirements. **Taking an
  intermediate class needs 200** of the same attribute (designer), on top
  of Level 35 and rank 5 (`Character.change_class`). **Gold (designer,
  2026-12-26), ranks 2 / 3 / 4 / 5: beginner 2,500 / 5,000 / 7,500 /
  10,000** (25,000 in all); **intermediate 2x** (50,000); **advanced 4x**
  (100,000). From the party's gold, outside a dungeon.
  (`classes.rank_up_gold`, `Character.buy_rank_up`) **Advanced classes
  come at Level 70**; none made yet, the game hasn't reached that. **Ranks 3 and 5 each unlock a new perk** - that's all a
  rank does. **An intermediate class needs its prerequisite class at rank
  5.**
- **Weapon Trainee rank perks** (only while X is equipped):
  - Rank 3 - **X Experience:** +15% PATK (MATK for the staff Trainees).
  - Rank 5 - **X Graduate:** +1 Initiative and +1 Extra Attack.
  (Mage and Cleric Trainee: X = staff.)
- Studious applies whenever the run hands out exp (right away, per battle).
- **Intermediate classes** unlock at **Character Level 35+** with the
  **prerequisite class at rank 5**. The **X Adept** classes are the upgrade
  from X Trainee, with **unique perks**.
- **Axe Adept** (from Axe Trainee):
  - **Axe User:** 2x Axe Weapon Mastery EXP, +40% CRIT DMG.
  - **Complex Hits:** Heavy Hitter also counts **25% of DEX** (extra attack
    x (STR + 25% DEX)).
  - Rank 3: **Complex Hits has double effect** (50% of DEX).
  - Rank 5: **See Weakpoint:** +10% CRIT.
  - Heavy Hitter is recounted after class perks, so Axe Graduate's +1
    Extra Attack also feeds it.
- **Sword Adept** (from Sword Trainee; perks need a sword equipped):
  - **Sword User:** 2x Sword Weapon Mastery EXP; **+1 Cleave if the sword's
    Cleave is below 2.**
  - **Focused Slash:** **excess Cleave** (Cleave that finds nobody to hit)
    deals **50% of the attack's damage as extra damage to every target
    hit** (main and side), **max 100% (2 Cleave)**.
  - Rank 3: **Bigger Swings:** +1 Cleave.
  - Rank 5: **Pinpoint Slash:** Focused Slash capped at **200% (4 Cleave)**.
  - Example: Cleave 2 against a lone enemy = the hit x2; with only 2
    targets (1 side enemy) = **both take +50%**.
  - Confirmed: excess = Cleave - side enemies actually hit; an evaded main
    target loses its hit (side targets still take theirs, bonus included);
    Sword User only checks the sword's own Cleave, and only whether it's
    below 2.
- **Spear Adept** (from Spear Trainee; perks need a spear equipped):
  - **Spear User:** 2x Spear Weapon Mastery EXP, +2 Extra Attack.
  - **Relentless Stabbing:** when an attack fills the Extra Attack Meter,
    first do a **Basic Attack follow up on the target** (before the Extra
    Attack; it isn't the Extra Attack). A **Special Attack** for **50%
    PATK**, **2 times per turn**.
  - Rank 3: **Quick Stabs:** +3 Extra Attack.
  - Rank 5: **Endless Stabbings:** Relentless Stabbing deals **75%**, **5
    times per turn**.
  - Confirmed: 50% PATK includes the weapon's ATK; the stab **can crit
    and can be evaded**; it doesn't fill the meter (Special Attack); lost
    if the target already died.
  - **One stab per time the meter fills:** an attack with 20 Extra Attack
    fills it twice -> 2 stabs (up to the per-turn limit).
- Class % perks apply after every flat source, gear's included, in the
  stat's one % pool.
- **A prerequisite class's perks always apply to the later class** (the
  ranks reached in it), **unless it's the exact same perk** (same name
  and effect: it counts once). Chains go all the way down (an advanced
  class gets its intermediate's and beginner's perks too). Built in
  `classes.effective_class`; `Character.class_info()` returns it.
  - **Weapon Mastery multipliers don't stack:** the best one counts (Axe
    Learner 2x + Axe User 2x = 2x, not 4x). The designer may drop the
    repeated "2x" lines from the Adepts.
  - **A perk can replace prerequisite perks** (`Perk(replaces=...)`): an
    upgrade, or perks the later class gets rid of. Replaced perks aren't
    inherited. Confirmed per class:
    - **Axe / Sword / Spear Adept:** X User is a direct upgrade of X
      Learner (replaces it). Studious, X Experience and X Graduate are
      inherited.
    - **Duelist:** Dual-Wield and Second-Weapon are the same (Duelist's
      Dual-Wield replaces Novice Duelist's; it adds Cross Combo).
      **Novice is gone, and so are Adept (R3) and Not a Novice (R5)** -
      they were only there to undo Novice. Duelist's own +15% PATK perk is
      **Duelling**.
    - **Defender:** Bulky Defense is a direct upgrade of Defensive
      (replaces it). Taunter, Block and Adept Blocker are inherited.
  - % perks of every class in the chain join **one additive pool** with
    gear (changed 2026-12-17, see Damage).
- Confirmed: a character keeps its ranks in old classes when it changes;
  "X is equipped" counts a tome copying X. % perks from one class add up
  before they're applied (Novice -20% PATK + Not a Novice +20% = 0).
- *Guess:* Nimble's "+10% EVA" is +10 EVA points.

### Duelist (intermediate, from Novice Duelist)
- Needs Character Level 35 and **Novice Duelist at rank 5**. **Novice is
  gone** (Novice Duelist's Novice, Adept and Not a Novice aren't
  inherited).
- **Dual-Wield:** same as Novice Duelist (also unlocks Cross Combo).
- **Second-Weapon:** same as Novice Duelist.
- **Duelling:** +15% PATK.
- Rank 3 - **Parry:** unlocks the skill Parry.
- Rank 5 - **Parry Enthusiast:** halves Parry's MP cost (30 -> 15, level 20: 68 -> 34).

### Class skills (`rpg/skills.py`, `rpg/classes.py`)
- Skills a class perk unlocks (`Perk(skills=...)`); a perk can also cut a
  skill's MP (`skill_mp_percent`, `Character.skill_mp_cost`).
- **Weapon Mastery:** a skill with no fixed weapon (Double Strike, Parry)
  counts toward **whatever weapon is equipped** (`skills.mastery_type`).
- **Dual Wield skills:** only usable **while dual wielding**. Unlike other
  skills, each one **counts as 2 different attacks**: every strike rolls
  its own evasion and crit (Stagger 1) and **triggers on-hit effects** on
  its own. Both strikes use the character's PATK (main ATK + half the
  off-hand's); **strike 1 triggers the main weapon's on-hit effects,
  strike 2 the off-hand's**. They don't fill the meter by their own hits,
  and Follow Up can still trigger after. No Weapon Mastery level needed.
- **Double Strike** (redone 2026-12-24; was 15 MP, 110% + 40%) - MP 24.
  **Novice Duelist** (and Duelist): deal **120% and 60% of PATK as 2 separate
  hits**. **Skill Gains:** +1 MP and +3% PATK on both hits per level; **5: Armor
  Break 15; 10: Bleed; 15: the second hit +1% PATK per Enhancement Level of the
  subweapon; 20: the first hit +2% per Enhancement Level of the main weapon.**
  Level 20: 177% + 117%, 43 MP; with two +20 weapons 217% + 137%. **Assumed:**
  Armor Break and Bleed (the usual 20%) on each hit that lands, after it, so the
  second hit has the first one's Armor Break; the 1% / 2% have no cap.
  (`Skill.for_weapons`, `strike_percent`.)
- **Cross Combo** (2026-12-24; replaces Cross Slash / Swipe / Strike, whose
  uses are added together in old saves) - MP 35, **Duelist only**, one skill and
  one Skill Level for every weapon: deal **125% and 100% of PATK as 2 separate
  hits, 2 times** (2 "pairs"). By the weapon equipped:
  - **Sword:** targets **an extra enemy for every 3 Cleave, up to 2** (Cleave
    3-5: 1, 6+: 2), picked like Cleave's (same row, nearest first).
  - **Spear:** **Skill Extra Attack 5** (once per use, like the others).
  - **Axe:** **Armor Break 10 before every hit.**
  - **Skill Gains:** +3 MP (was +2; "for now", may be too much) and +5% PATK on
    both hits per level; **5: Bleed; 10:
    in each pair, the second hit can't be evaded if the first wasn't** (each pair
    checks again)**; 15: ignores (main + sub Enhancement Level) / 4 % PDEF, rounded
    down** (a percent, confirmed; two +20 weapons: 10%; at most 100%)**; 20: 3 pairs.** Level 20: (220% + 195%) x 3, 92 MP.
  - **Assumed:** the level 10 check is per enemy; extra enemies take every hit in full and can
    evade; no Armor Break from an evaded hit. (`Skill.for_weapon_type`,
    `strike_pairs`, `Battle.multi_strike`.)
- **Parry** - MP 30 (Duelist rank 3), **Dual Wield only** (sword, axe,
  spear): enter **Parry Stance until your next Turn Start**. The **next melee
  attack you take** has its damage **reduced by 80%**, and you **counterattack
  with 250% of your PATK** (200% before 2026-12-24).
  - **Skill Gains** (2026-12-24): +2 MP and +10% PATK on the counterattack per
    level; **5: Armor Break 30 before the counterattack; 10: Sanctified; 15:
    ranged attacks -75%; 20: melee -95%.** Level 20: 440%, 68 MP. **Assumed:**
    no Armor Break if the counterattack is evaded; Sanctified comes when the
    stance starts and stays after it ends (doesn't stack); **Vengeance Parry
    keeps its own 80% / 50% / 200%.**
  - The stance lasts until your **next Turn Start**; the first melee
    attack that lands uses it up.
  - **No evading while the stance is up:** you want to get hit (more so
    once the advanced class comes in).
  - **Melee only:** while it's up, **ranged attacks are reduced by 50%** (75% at 15)
    but **don't trigger it** (the stance stays). "Ranged" = anything not
    melee: enemies with mage or ranged range, bow/staff characters.
    Melee = an enemy with melee range, a sword/axe/spear character.
  - The counter hits the attacker; it's a **Special Attack** (can crit and
    be evaded, doesn't fill the meter).
  - There are **no dual wielding enemies**, so no multi-strike attack
    ever hits a Parry.
  - Burn, Poison and stall damage aren't attacks: they don't touch it.
  - Using Parry is the turn's action. **Turtle is the main user** (a
    defensive skill, used first when no stance is up). **Guardian** uses
    it **once it holds Aggro** (an enemy is under its Aggro).

### Aggro (`rpg/battle.py`, skills in `rpg/skills.py`)
- **Aggro** = a forced taunt: on its next turn the enemy **must move
  toward and attack** the user (skill on its skill turns, else a Basic
  Attack). If it can't reach, it moves as close as it can (**the bare
  minimum**, designer 2026-12-24; it only stays put if nothing brings it closer).
  **Always 1 turn**, unless anything else adds to it.
  - **Aggro doesn't cancel an enemy's buffs or skills that reach the whole map** (designer,
    2026-12-25): Run, Shield Up, Ten, Demonic Advent, Agonizing Scream and both Demonic
    Devastations happen even on a taunted turn (they used to be lost). Buffs are cast on the way
    to the taunter. Smaller areas (Swipe, Dark Hex...) are aimed at the taunter.
    (`Battle.skill_despite_aggro`) Set 5's clears of floors 81-99, 24 runs: 37 / 66 / 58 / 58%
    before, 37 / 66 / 33 / 58% after; no real change on floors 1-20 and 61-80.
- **Taunt** (redone 2026-12-24; was 20 MP, 2 tiles, no diagonals) - MP 18:
  target an enemy **within 3 tiles** of you, **diagonals included** (the 7x7
  square, as Provoking Cry's ring), and apply Aggro.
  - **Skill Gains:** +1 MP per level; **5: the user takes 20% less damage;
    10: +10 EVA; 15: +10% PDEF and MDEF (Global) - all until the user's next Turn
    Start; 20: Disoriented on the target.** Level 20: 37 MP. (Level 20 on purpose: earlier it
    would make Guardians far too strong.) **Changed the same day** from "until Cycle
    End", which did nothing when the enemies act first; Taunt's Disoriented lasts to
    the Cycle End **after the enemy's taunted turn**. **Assumed:** MAX EVA still
    limits the EVA; the 20% is every attack from anyone, multiplied
    with Block and Parry like Wind Barrier's; another Taunt doesn't stack.
    (`Skill(aggro_buff=, aggro_disorient=)`.)
- **Provoking Cry** (redone 2026-12-24; was a 5x5 area) - MP 50: apply Aggro to
  **all enemies in a 7x7 area** around you.
  - **Skill Gains:** +2 MP per level; **5: Disoriented on every enemy it puts
    under Aggro; 10: Provoking Stance; 15: the stance answers ranged attacks too;
    20: Sluggish on them.** Level 20: 88 MP.
  - **Provoking Stance:** the user **counterattacks every melee attack with 150% of
    PATK** - like a Parry with no damage reduction, without moving, until its next
    Turn Start. The debuffs come after the Aggro and last like Taunt's (to the
    Cycle End after the taunted turn).
  - Confirmed: the user can still evade, and **an evaded attack is answered too**
    (evade tanks).
  - **Assumed:** once per attack; the counterattack works like Parry's (can crit and be
    evaded, adds Skill Extra Attack). Enemies already held are hit too.
    (`Skill(aggro_sluggish=, provoke_counter=, provoke_ranged=)`, `Unit.provoking`.)
- **Turtle** uses Aggro skills first (on enemies not already under its
  Aggro, from where it stands), then Parry Stance, then attacks.
  **Guardian**: Stun -> Stagger -> Knockback -> Aggro skills (from its
  blocking tile, Taunt aimed at the enemy closest to its ward); once it
  holds Aggro it uses Parry first.
- Confirmed: the ring is the square around you, **diagonals
  included**. A stunned turn uses the Aggro up. A new Aggro
  replaces an old one; it ends early if the taunter dies. Strategies use
  Provoking Cry when it catches 2+ enemies not already under their Aggro,
  else Taunt (Turtle: on the hardest hitter).
- **Taunt and Provoking Cry are class skills, no weapon limits** (Weapon
  Mastery of the equipped weapon): **Blocker** gets Taunt, **Defender**
  Provoking Cry.
- **No enemy Aggro:** no plans either way - it would be a frustrating
  mechanic.

### Blocker (beginner) -> Defender (intermediate)
- **Blocker:**
  - **Defensive:** -70% PATK and MATK, +50% PDEF and MDEF.
  - **Taunter:** gains the Taunt skill.
  - Rank 3 - **Block:** gain the ability to Block: **25% base Block
    Chance**; a Block **reduces the damage by 90%**. **Block Damage
    Reduction is hard capped at 95%; Block Chance has no hard cap.**
  - Rank 5 - **Adept Blocker:** +15% Block Chance.
- **Defender** (Character Level 35, Blocker at rank 5):
  - **Bulky Defense:** -50% PATK and MATK, +100% PDEF and MDEF.
  - **Provoker:** gains the Provoking Cry skill.
  - Inherits Blocker's Taunter, Block and Adept Blocker (Bulky Defense
    replaces Defensive): 40% Block Chance, 50% at rank 3.
  - Rank 3 - **Master Blocker:** +10% Block Chance.
  - Rank 5 - **Choose** one (`Character.choose`, saved per class):
    **Double Block Chance, but Block Damage Reduction is set to 60%**, or
    **+5% Block Damage Reduction**. Nothing until one is picked.
- Stats `block_chance` and `block_reduction` (only characters Block).
  **Changed 2026-12-17: everyone can Block** - 90% Block Damage Reduction
  is everyone's base (`BASE_STATS`), Block Chance starts at 0. Blocker's
  Block perk now gives the 25% chance only. Gear: Block mods (see Mods).
  Designer's intent: **Blockers block super greatly - their identity.**
  Everyone else can, but needs heavy investment before it's worth anything.
- Confirmed: Blocker is a beginner class. "Double Block Chance" doubles the
  whole Block Chance (gear included later). With everything (Blocker 25
  + 15, Defender + 10 = 50) and that pick, it's **100%**; its **Block
  Damage Reduction is hard capped at 60%**. **Swapping the pick costs
  5,000 gold and 1 Reforging Crystal** (designer, 2026-12-26;
  `CHOICE_SWAP_COST`); the first pick is free (assumed).
- Confirmed: Block is rolled on any hit that lands (Basic Attacks, skills,
  Special Attacks), not on Burn, Poison or stall damage; after Parry's
  reduction (no class has both so far, but kept possible).
- **A Block isn't an evade: a Blocked hit still deals at least 5%** of its damage before
  defense (2026-12-25; was 1). (Same for Parry's -80% and the ranged -50%.)

### Thief (beginner) -> Assassin (intermediate)
- **Thief:**
  - **Dagger Specialist:** a **Dagger can go in the main weapon slot**.
    **Can Dual Wield Daggers.** **Follow Up is disabled.**
  - **Backstab:** a **Basic Attack** done **from behind an enemy** deals **300%
    PATK as Bonus Damage**.
  - Rank 3 - **Gold Finder:** +25% Gold Bonus.
  - Rank 5 - **Hidden Blade:** an attack that triggers Backstab has
    **+50% CRIT**.
- **Assassin** (Character Level 35, Thief at rank 5; **inherits everything
  from Thief**):
  - **Assassin:** gain the skill **Assassinate**.
  - **Stealth:** gain the skill **Stealth**.
  - Rank 3 - **Deep Wounds:** an Assassinate that counts as a Backstab
    also deals **10% of its damage as Bonus True Damage**.
  - Rank 5 - **Extra Stealthy:** Stealth is only lost after **2 attacks**
    instead of 1.
- **Assassinate** (redone 2026-12-24; was 30 MP, 1000% *instead*) - MP 35, a dagger
  as the main weapon: deal **250% of PATK**; if it counts as a Backstab, **1000%
  of PATK as Bonus Damage too** (its own tick).
  - **Skill Gains:** +2 MP and +10% PATK per level; **5: Armor Break 40 before the
    attack; 10: ignores 25% PDEF; 15: Slowness before the attack; 20: a Backstab
    always CRITs.** Level 20: 440% (+1000%), 73 MP. **Assumed:** the +10% is the
    main hit's; the 1000% can't CRIT, like all Bonus Damage; Slowness goes on
    before the evasion roll, so even if it's evaded, Armor Break only if it lands;
    **Deep Wounds counts the 1000% too.** (`Skill(backstab_crits=, before_slow=)`.)
- **Stealth** (redone 2026-12-24) - MP 40, a dagger as the main weapon: Stealth
  for **3 Cycles**: **+50 EVA**, and the **next attack always counts as a
  Backstab**, whatever the position, and loses Stealth. **Can be a bonus action**
  (doesn't use the turn): then **only until Cycle End, without the EVA**.
  - **Skill Gains:** +3 MP per level; **5: +1 Movement; 10: Sanctified; 15: +75 EVA
    and +25 MAX EVA instead, the bonus action gives +10 EVA; 20: lost after 2
    attacks instead of 1 (not the bonus action).** Level 20: 97 MP.
  - **Assumed:** the 3 Cycles include this one (like Soar; it was 3 turns after the
    cast); the bonus action costs the **same MP** (bow buffs' cost 2x) and keeps the
    Movement and Sanctified; the Movement counts at once; Extra Stealthy
    works on the bonus action too (2 attacks).
  - Confirmed: **Extra Stealthy (rank 5) and level 20 add up: 3 attacks.** The 3
    Cycles leave 2 turns after the cast, so the 3rd needs an Extra Attack.
  - **Strategies (assumed):** Aggressive, Focus and Kiting use the bonus action
    when it makes this turn's attack stronger (so not when already behind the
    enemy); the whole turn if nobody is in reach, or if that gives 2 attacks and
    the MP won't last for a bonus action every turn. (`Battle.attack_stealth`,
    `start_stealth`, `Unit.stealthed`.)
- Built: a main-hand dagger is the dagger item itself (`Subweapon` acts as
  a weapon: type "dagger"); `Battle.is_backstab`, `backstab_bonus`,
  `roll_crit`, `start_stealth`; `damage.hit_damage(bonus_damage=...)`.
  Aggressive already looks for tiles behind enemies (plans are worked out
  from each tile it can reach).
- Confirmed:
  1. On a Thief / Assassin, **a main-hand dagger is basically a sword
     without Cleave**: melee, sword's reach, its own ATK, fills the Extra
     Attack Meter.
  2. Two daggers **count as Dual Wielding**: the off-hand adds half its
     ATK, and -1 Movement / -1 Initiative. No Dual Wield skills.
  3. **A Thief can't Follow Up** with a dagger off-hand (with any weapon)
     - not their style.
  4. **"Behind" = the row right behind the targeted unit** (the side its
     back faces; enemies face the party), any column. A "side the unit
     looks at right now" system would be too many checks for one class.
     It takes a lot of movement, which is the point.
  5. **Backstab is Basic Attack only.** The main attack can crit as usual;
     the **300% Bonus Damage is flat and can't crit** (a Special Attack
     in that sense), added before defense. **Assassinate doesn't get the
     300%**: it only checks for Backstab position (its own 1000%
     Bonus Damage on top of the 250%).
  6. Gold Finder: each Thief / Assassin alive adds +25% to the party's
     gold (added to the Trial gold bonus).
  7. Deep Wounds: 10% of the damage dealt (after defense) is added to the
     same hit as true damage.
  8. Stealth: +50 EVA points, capped by MAX EVA (how long: see the skill); any
     attack uses it up (every target of
     it); other non-attack skills don't; the EVA goes with it.
  9. Strategies: Aggressive, Kiting and Focus use Stealth first when not
     in it, unless they can kill now (how: see the skill); Turtle as a defensive skill; Support
     and Guardian don't.
  10. Assassinate and Stealth count toward dagger Weapon Mastery. **Dagger
      skills only exist on this class line** (and its advanced classes),
      for now.
- Confirmed: Hidden Blade's +50% CRIT applies to Basic Attack Backstabs
  **and** to an Assassinate in Backstab position (or in Stealth).

### Bow Adept, Mage Adept, Cleric Adept (intermediate)
- **Bow Adept** (from Bow Trainee):
  - **Bow User:** +1 Max Barrage.
  - **Proper Position:** +20% PATK and MATK while **no enemy is Nearby**
    (the tiles beside you - no diagonals).
  - Rank 3 - **Deep Focus:** +1 Barrage Save.
  - Rank 5 - **Rapid Fire:** Barrage shots deal **+(5 x shot number)%**
    more damage, worked out every hit. Barrage 3 = the main shot + 2 extra
    shots (confirmed by how Barrage works: stacks = hits); the extra
    shots get +5%, +10%, then +15%, +20%, +25%...
- **Mage Adept** (from Mage Trainee):
  - **Magic User:** Innate Spells deal +30% more damage.
  - **Magical Affinity:** +20% MATK and MDEF.
  - Rank 3 - **Elemental Bonus**, by the staff's element: Fire +15% MATK;
    Wind +5% EVA; Water +15% MDEF; Earth +15% PDEF.
  - Rank 5 - **Elemental Affinity**, by the staff's element:
    - Fire: Burn from the fire damage you pooled deals **25%** of it
      instead of 20%.
    - Wind: spells deal **5% more damage per target hit** by the AOE.
    - Water: Knockback also applies **Stagger 1**.
    - Earth: enemies Staggered by your spells take **10% more damage from
      all sources**.
- **Cleric Adept** (from Cleric Trainee):
  - **Holy Magic User:** healing spells also heal **5% of MATK** as
    Bonus Healing (Heal: 5% Max HP + 20 + 13% MATK).
  - **Efficient Healing:** healing spells cost **30% less MP** (rounded
    down: Heal 20 -> 14).
  - Rank 3 - **Cleansing Magic:** gain the skill **Purify** - MP 50:
    **removes all debuffs from the target.**
  - Rank 5 - **Powerful Heals:** Holy Magic heals **+50% more**.
- Built: element perks (`Perk(element=...)`, checked against the staff's
  element), `Character.heal_amount`, Burn pools per % (`BurnTracker`),
  `Battle.aoe_targets`, `Unit.earth_marked`.
- Confirmed:
  1. **Inheriting is core:** Bow User, Magic User and Holy Magic User
     don't replace X Learner (the Trainee's 2x stays).
  2. Bow Adept perks need a bow; Mage and Cleric Adept perks a staff.
  3. Proper Position is a live check (in effect: where the unit stops).
  4. Rapid Fire's % is on each shot's damage after defense; the first
     shot gets nothing.
  5. Magic User: the innate spell's % x1.3, before defense.
  6. Fire: only your part of the pool burns at 25%; others' stays 20%.
  7. Wind: +5% per target hit (main included), **wind AOE spells only**
     (Gust, Gale - not Volcano, it's from a fire tome).
  8. Water: **Knockback from Water Spells** only (not abusable by other
     knockback).
  9. Earth: +10% until the end of the Staggered enemy's next turn; Burn
     and Poison count, stall damage doesn't.
  10. **Bonus Healing** works like Bonus Damage, for healing. Powerful
      Heals x1.5 comes after it; Efficient Healing covers every healing
      spell.
- **Purify** (built): a class skill spell (needs a staff, Holy Magic
  Weapon Mastery). Debuffs it removes: **Stun, Poison, Burn (the pooled
  fire), Bleed, Stagger, Armor Break and Shatter** (the defense comes back),
  **Unarmored, Barrierless, Disoriented, Slowness**, Earth affinity's mark.
  `Battle.debuffs`, `Battle.purify`.
  - **Skill Gains** (2026-12-24): +3 MP per level; **5: Blessed; 10: +5% of the
    target's Max HP and MP; 15: the whole effect again at the next Cycle's end, for
    no MP or action; 20: at the next 2 Cycles' ends.** Level 20: 107 MP.
    Confirmed: the first repeat is at the **end of the Cycle after the cast's**
    (cast in Cycle 1: end of 2, and of 3 at level 20). **Assumed:** the 5% is flat (no healing bonus, like Blessed); it follows the target anywhere,
    goes on if the caster dies, ends if the target dies; a recast by the same
    caster on the same ally starts over; a golem only loses debuffs.
    (`Battle.cast_purify`, `purify_repeats`.)
  - Confirmed: target one ally (or itself) within healing reach. It
    isn't a healing spell (Efficient Healing and Powerful Heals don't
    touch it). **Support and Guardian** use it after healing Low HP
    allies: a **stunned** ally first, else one with **Poison, Burn or
    Bleed**;
    Stagger or Armor Break alone isn't worth 50 MP ("about right").

### Generalist (intermediate, from All-Rounder)
- **Multi-Talented:** +50% all Weapon Mastery EXP, +50% Character EXP.
- **Lucky:** +25% Loot Bonus.
- Rank 3 - **Multi-Weapon Boost:** the weapon(s) with the **highest
  mastery level** deal **+20% damage for every weapon at the highest
  mastery level**.
- Rank 5 - **True Generalist:** for every weapon at the highest mastery
  level: **+1 Initiative, +4% EVA, +1% MAX EVA, +5% PATK or MATK** (by
  weapon type).
- **Highest mastery level** (`Character.top_masteries`): the masteries tied
  at the top level. Sword 3, axe 2, spear 2, the rest 1 -> **1**. Axe to
  3 -> **2**. Spear to 3 -> **3**. One of the three to 4 -> back to **1**.
  **Level 1 never counts; the minimum is level 2.**
- Inherits All-Rounder (Jack of All Trades, Nimble, Great Initiator).
- Confirmed:
  1. "Weapons" = **every Weapon Mastery**: each weapon type, **each
     element's Magic** and Holy Magic - **they count whatever is
     equipped** (no staff needed). The idea: a spread-out build instead of
     a focused one. A staff's own mastery is its element's Magic.
  2. Multi-Weapon Boost: only while the equipped weapon's mastery is one
     of the highest; then every hit it deals (Basic Attacks, skills,
     Special Attacks) does +20% x the count, after defense. Not Burn /
     Poison.
  3. True Generalist counts whatever is equipped. +4% EVA = +4 points,
     +1% MAX EVA = +1 point. PATK unless a staff is equipped (MATK).
  4. Multi-Talented's +50% is 1.5x; mastery multipliers don't stack.
  5. Lucky: each Generalist alive adds +25% to the party's loot bonus.

### Damage (`rpg/damage.py`) - rebuilt 2026-12-17 (base game; Uniques set aside)
- **Names: PATK = Physical Damage, MATK = Magical Damage, PDEF / MDEF.**
- **1. Stats (flat, then %):** every flat source adds up first - attributes,
  class flat perks, gear implicits and mods, marks, **the weapon's ATK**
  (+ quiver ATK, the second weapon's half ATK). Then every +% of that stat
  adds up (+20% and +15% = +35%) and multiplies the total once. Same for
  PDEF / MDEF / HP / MP. **PATK / MATK on the character sheet is that real
  number** (weapon included). That number is the **Base Damage**.
- **2. Skill:** a Basic Attack uses Base Damage; a skill x its %.
- **3. Skill damage boosts** (skills only) add up and multiply after the
  skill %: Magic User +30% (innate spells), "+20% Fire Spell damage",
  "+20% Skill damage"... 100 x 150% = 150, +30% = 195.
- **4. % Damage pool** - adds up, one multiplier: accessory % Damage,
  Multi-Weapon Boost, Wind affinity, Rapid Fire, Floor Trial damage %
  (enemies). **Multiplicative with % PATK:** 50 PATK + 50 flat = 100,
  +50% PATK = 150, +50% Damage = 225, another +50% Damage = 300 (adds to
  the first). Applies to **every damage type except true damage** (Bonus
  Damage ticks too). **Doesn't improve healing** (healers want % MATK and
  % healing bonuses).
- **5. "Deals Double Damage" mods:** x2 on the hit (multiplicative with
  everything; wording matters - a +100 PATK mod isn't the same).
- **6. Crit:** Stagger, then x (100 + CRIT DMG)% on the whole number.
- **7. Debuffs on the target:** Earth affinity's mark: x (100 + 10)%.
  Multiplicative: the step-4 example (300) on a marked enemy = 330.
- **Bonus Damage** (Heavy Hitter, Backstab, Elven) is **its own tick of
  the same hit**: its own number and mods, % Damage and debuffs apply, its
  own defense, at least 5%. **Doesn't crit** unless its rule says so
  (`heavy_hitter_crits` keeps the option). Backstab: the main hit crits,
  the bonus doesn't.
- **8. Evasion** is rolled before defense: an evaded hit deals nothing
  (bonus ticks included - they're part of the hit).
- **9. Defense:** flat, on every tick. **Every tick deals at least 5% of what it was
  before defense** (2026-12-25), rounded down, never below 1.
- **10. % reductions** after defense, **multiplicative, always**: Parry,
  Disoriented (the attacker's), then Block, on every tick (bonus ticks too).
- **11. Deep Wounds:** its own tick of true damage, 10% of the main tick
  after defense and reductions.
- **True Damage** deals exact damage; nothing buffs it. (Holy Light Burst at
  20 is worked out with boosts first, then converted.)
- **Confirmed 2026-12-17:** Earth's mark doesn't touch Burn (the fire
  hit making the Burn was already boosted) or Poison. **Armor Break**
  lowers the target's final PDEF (100 PDEF - Armor Break 20 = 80); every
  stack comes off at Cycle End (2026-12-18). **Rapid Fire** is in the % Damage
  pool; **Proper Position** is a +% PATK/MATK stat bonus.
- **Damage over Time:** **Poison** (true damage), **Burn** (20% of pooled
  fire damage, magical - MDEF reduces it) and **Bleed** (its own pool,
  physical - PDEF reduces it).
- **Gone with the rebuild:** class % perks of each class applying one
  after another (now all one pool); gear flats coming after class %;
  Bonus Damage being added to the main hit before defense; Earth applying
  after defense (and to Burn / Poison).

---

## Open rabbit holes (not designed yet)

### Enhancement (deep system - needs its own full session)
- Gear can be enhanced. The name shows how many times: `Bone Spear+2` has
  been enhanced twice.
- It's the way to improve gear **and** to add mods (fill modifier slots).
- **Each enhancement step is either a mod or an ATK buff.** Getting the
  **same mod again improves the existing one** instead of taking a slot:
  `Bone Spear+2` = +1 Extra Attack, then +1 again -> one +2 Extra Attack mod.
  `Butcher's Axe+3` = 2 mods + 1 ATK buff, shown as "ATK: 75+15"
  (75 base, +15 from enhancement).
- In code: `enhance_with_mod()` / `enhance_attack()` do one step each;
  every item has an `enhancement` level (`display_name` adds the
  "+N"); weapons have `base_attack` + `enhancement_attack` = `attack`.
- **Confirmed 2026-12-17, built in `rpg/enhancement.py`:**
  - **Cost:** gold **and Enhancement Crystals** (part of loot). **Going to +N costs N x 1,000 gold
    and N crystals** (designer, 2026-12-25: +1 = 1,000 and 1, +2 = 2,000 and 2, +3 = 3,000 and 3). In total +10
    55,000 / 55, +25 325,000 / 325, +50 1,275,000 / 1,275. **No rarity multiplier:** every rarity costs
    the same. No failure
    ("not a Korean MMO"): the cost just goes up. **+1 is at half price, rising evenly to full price at +25 (designer,
    2026-12-26):** +1 500 gold / 1 crystal, +5 2,900 / 3, +10 6,900 / 7, +15 11,900 / 12, +20 17,900 / 18, +25 25,000 / 25; from
    there N x 1,000 and N. Totals now: +10 34,400 / 39, +25 271,000 / 281, +50 1,221,000 / 1,231 (the ones above are the old ones).
    *Assumed:* gold rounds to the nearest 100, crystals round up. **Only +N sets the cost;
    rarity and item level don't.**
  - **Item level** (hidden): floor section 1-20 = 1, 21-40 = 2, 41-60 = 3,
    61-80 = 4, 81-100 = 5, **times the dungeon's difficulty**. "Going to
    change a lot." Items keep it (`item_level`, default 1).
  - **The player picks the step:** **buff** the item, or **add a mod**.
    Both add 1 to +N.
  - **Buff:** ~~a range from the item's level and rarity~~ **Changed
    2026-12-20 (with base items real): a buff step re-rolls the item's own
    inherent range (its base item's, e.g. Greatsword 60-70) and adds 12% of
    the roll, +1% per rarity** (Normal 12, Rare 13, Epic 14, Legendary 15%),
    rounded down, **at least 1**. Item level doesn't change it. Better bases
    stay better: +50 all buffs is about 7x a base roll on top. The old flat
    numbers (4-6 ATK/DEF, 15-25 MP x item level x rarity %) ignored the base
    and made it meaningless by +10. Marks keep their own small range;
    boots, belts, rings as before. Weapons: ATK. Armor: **its
    PDEF and/or MDEF Inherent**. Boots: Movement. Amulets: their attribute.
    Belts and rings: no buff steps.
  - **Mod step is random:** 1 random mod from a pool for the item's level
    and rarity. It fills an empty slot, or improves the same mod if the
    item has it. **All slots full: a random existing mod is improved.**
  - **Mod level** (internal): new mod = 1, +1 per improvement. So +N = mod
    levels + buff steps (Bone Spear+2: one level-2 mod).
  - **Reforging Crystal** (rare, planned): swaps a mod for another random
    one, back to level 1, and **+N drops by** the old mod's level - 1.
  - **Max +50** (may be lowered). **Unique items can't be enhanced** -
    fixed as they are.
- **Confirmed 2026-12-17 (round 2):**
  - Armor with two defenses buffs **both** in one step.
  - **Boots:** +1 Movement **every 10 buff steps** (2026-12-19), any rarity
    and item level: up to +5 at +50 with every step a buff. On top of the
    base Movement fixed by item level. Massive Movement is fine if it's
    invested in. (Mod steps don't count toward it.)
  - **Reforge:** **1 Reforging Crystal and nothing else** (designer, 2026-12-25: no
    gold, the crystal is just rare). The player
    picks the slot; the new mod isn't one the item already has.
  - **Other mod crystals (designer, 2026-12-26, in the game):** the player picks the mod; one crystal, no gold.
    - **Removal Crystal:** removes the mod; +N drops by the mod's whole level, as if it was never there.
    - **Transcendence Crystal:** swaps the mod for another **random** one, **keeping its level** (+N stays). If it
      lands on a mod that can't be improved (Challenger, Extra Attack Extra Attack), that one is level 1 and +N
      drops by the lost levels: it's a gamble.
    - **Upgrade Crystal:** 50% +1 level to the mod and +1 to the item, 50% -1 level (and -1 to the item). A level 1
      mod that drops is removed.
    - **Polishing Crystal:** rerolls the mod's range; above level 1 every level's roll is rerolled too. Same mod, Mod
      Rarity and level, +N stays. (`polish_mod`)
    - **Altering Crystal (designer, 2026-12-26): a Polishing Crystal for the implicit.** Rerolls every stat of the line in the
      base's range; can end up lower. Same drop rate as Polishing. (`alter_implicit`) **A belt only rolls its implicit**: its
      first line is an Inherent (designer). *Assumed:* implicits that are always the same are refused, no crystal wasted; 5 of them in the
      Dungeon Reward Chest's currency reward, like Polishing.
    - *Assumed:* Transcendence's new mod rolls its own rarity, isn't one the item has, and its value is rolled anew for
      every level; an Upgrade that drops takes away exactly what the last level gave (`Modifier.gains`); Upgrade can't
      be used at +50 or on mods that can't be improved; Polishing keeps the new values even if they're lower, and can't be used
      on a mod that always rolls the same value (no crystal wasted).
    - **Drop rates (designer, 2026-12-26, in the game), enemy / boss:** Upgrade 0.4% / 2%, Removal 0.24% / 1.2%, Reforging
      0.16% / 0.8%, Polishing and Altering 0.125% / 0.625% each, **Transcendence 0.025% / 0.125%**. Loot bonus counts. Set so that a full
      clear without Trials gives about 25 / 15 / 10 / 8 / 8 / 1.6 of them (Enhancement Crystals: 63).
      (`dungeon.CRYSTAL_DROP_PERCENT`; `transcend`, `remove_mod`, `upgrade_mod`)
  - **How much an improvement adds:** see Mods (a new roll, or the mod's own
    rule if Exceptional).
  - **Gold has no limit.** Inventory and its limits come later.
  - **Enhancement Crystal drops (designer, 2026-12-26, in the game):** the most common crystal. **Every enemy beaten has its
    own chance: 1%, a boss 5%** (one that fled doesn't). (`dungeon.CRYSTAL_DROP_PERCENT`)
    - **Loot bonus raises the chance** of crystals and of Bundles (once Bundles drop): 1% at +700% = 8%. Mostly from
      Trials (0% without; random Trial every floor +700% by floor 100, only loot Trials +1,020%, all maxed +1,580%),
      Lucky, Ring of a Certain Goddess.
    - **1 crystal per drop, no 2x on higher floors** (designer, 2026-12-26). With the 11% loot bonus per Area Level (see
      Bundles) a full clear gives 63 without Trials, 88 with one on 1 in 3 floors, 137 with only loot Trials, 169 with a
      random one every floor. A party at +10 needs 2,420, at +25 14,300.
- **Subweapon buffs (confirmed 2026-12-17):** dagger: its ATK. Quiver:
  its ATK to the bow. Orb: its MP. **Aggression / Turtle marks:** their
  stack bonus as a small **passive** (Aggression +PATK and +PDEF, Turtle
  +PDEF and +MDEF), on top of the stacks. **Nimble:** slowly loses its
  downside, and **can go positive** (designer may cap it later). Amounts
  (2026-12-20): one stack's worth / 5% of the downside per buff - see Marks
  in the base item list.
- **Accessory implicits (confirmed 2026-12-17):** an accessory has
  **exactly one** implicit, one of: **+% EXP, +% Gold, +% Loot** (Gold and
  Loot like Floor Trial rewards: **the whole party**, alive members only,
  like Gold Finder; **EXP is personal** - changed 2026-12-17, see below), **+Attribute** (one of the 6; counts toward requirements),
  **+% HP, +% MP, +% Damage**. Which one to wear is the party leader's
  choice. ~~Buffing an accessory buffs its implicit.~~ **Outdated
  (2026-12-18):** see Inherent + Implicit under Items - amulets buff their
  attribute Inherent, belts nothing (their first line is never buffed), rings nothing; implicits are
  never buffed.
  - **% Damage** = a multiplier in the damage calculation, basically an
    ATK buff: (weapon ATK + PATK/MATK) x skill % x (100 + % Damage), before
    crit and defense (`damage_bonus` stat). Heals don't get it.
- **Buff and implicit numbers: discussed later, per stat.**
- `Purse` holds gold and crystals for now.

### Rewards & economy (deep system - needs its own full session, like enhancement)
- How much exp, gold and loot per enemy and boss; loot tables and rarity
  rolls; the exp curve.
- **Answered 2026-12-17: gold is the party's** (there's no personal gold),
  so every gold bonus counts for the whole party (alive members' gear,
  LUK's exp & gold gain, Gold mods, Gold Finder, Trials). **Every EXP bonus
  that isn't a Floor Trial's is personal** (class perks like Studious, the
  EXP implicit, EXP mods, LUK): they add up into one % for that character
  only (`Character.personal_exp_bonus`), applied to each battle's exp as it's handed out. Trial EXP % still goes to the whole party.
- **Equipment drops come as Bundles** (2026-12-18): a Normal / Rare /
  Epic / Legendary Bundle. Until it's opened only its rarity is known;
  what's inside (e.g. a body armor, an amulet) is decided when it's
  opened. **Non-equipment loot** (gold, crystals, ...) **comes directly**,
  no Bundle.
  Confirmed and built in `rpg/loot.py` (`Bundle`, `roll_bundle`):
  - **One item per Bundle.** A drop only rolls the Bundle's **rarity**
    (the floor table + Lucky Roll, `drop_rarity_weights`) and **item
    level** (floor, difficulty). The item inside gets exactly those.
  - **What's inside:** a slot by the slot chances below (ring counted once).
  - **Special Bundles** (planned): "Armor Bundle" only rolls armor,
    "Accessory Bundle" only accessories (`category`).
  - **Opened only outside a dungeon.** Unopened Bundles can be sold or
    traded; a Bundle stays in the inventory until removed by any means.
  - **Unique items come directly** (named items with very specific mods),
    never in a Bundle.
  - **Main weapons and subweapons are separate slots** (changed
    2026-12-18), with Weapon and Subweapon Bundles too.
  - **Slot chances (confirmed 2026-12-18, `loot.KIND_WEIGHTS`):** amulet,
    ring, subweapon, belt **6.25% each** (25% together), **a large gap**,
    main weapon **8%**, boots **10%**, body armor **12%**, gloves, helmet,
    pants **15% each**. Special Bundles use the same weights inside their
    group; a skipped slot's chance is shared by the rest.
  - **Opening:** a slot, then a base item of that slot at even odds among
    those within +-10 of the Bundle level (`Bundle.open`; see Bundle level). A slot with no
    base item yet is skipped.
  - **Everything that drops is +0.**
  - **Gold (designer, 2026-12-26, in the game): 10 per enemy beaten, 100 per boss**, on every floor, times the gold bonus.
    Per full clear: 22,000 without Trials, 48,000 with one on 1 in 3 floors, 139,000 with a random one every floor, 238,000
    with only gold Trials. The Enhancement Crystals of the same clear can use 63,000 / 89,000 / 169,000 / 117,000. The rest
    comes from **selling or breaking down equipment**. (`dungeon.ENEMY_GOLD`, `BOSS_GOLD`)
    - **Daemian drops 5,000 gold** (designer, 2026-12-26; `enemies.GOLD`). *Assumed:* gold bonuses count on it, and it
      replaces the usual 100.
  - **Selling and breaking down (designer, 2026-12-26, in the game):** **200 gold** or **1 Enhancement Crystal** per item level
    for a Normal item; **Rare 1.5x, Epic 2x, Legendary 4x** (Item Level 5 Legendary: 4,000 gold or 20 crystals). The
    player picks one of the two per item. (`loot.sell_price`, `break_down_crystals`, `Inventory.sell` / `break_down`)
    - *Assumed:* half crystals round down (Rare at Item Level 1: 1); an unopened Bundle sells like its item and has to be
      opened to be broken down; Unique items have no price.
    - **Enhanced items (designer, 2026-12-26): +1,000 gold or +1 crystal per enhancement level**, on top of the base, with
      no rarity multiplier on that part. A +50 Item Level 5 Legendary: 54,000 gold or 70 crystals (it cost 1,275,000 gold and
      1,275 crystals). No bigger refund on purpose: it punishes overcommitting.
    - **TEMPORARY, playtest 1 only (designer, 2026-12-26): the 23 Dungeon Reward Chest items break down into other
      crystals**, at any rarity: Level 70-75 10 Reforging; 76-80 10 Polishing; 85 2 Transcendence; 90 3; 95 5; 100 10
      Transcendence. Selling them is unchanged. (`loot.CHEST_ITEM_BREAK_DOWN`) **Goes back to normal once level 75+ isn't an
      exp desert and dungeon 2 exists.** *Assumed:* this replaces the base Enhancement Crystals, and +1 crystal per
      enhancement level still comes on top.
  - **Drop chance (designer, 2026-12-26, in the game): 0.5% per enemy beaten, 3% per boss**, times the loot bonus.
    (`dungeon.BUNDLE_DROP_PERCENT`, `roll_bundles`) **+11% loot bonus per Area Level** above 1, added to the party's
    (floor 100: +539%; `LOOT_PER_AREA_LEVEL`), for crystals and Bundles.
    - **Every boss always drops one** (designer, 2026-12-26, was every 10th floor: fixes the Bundle drought;
      `SURE_BUNDLE_FLOORS`). It's the boss's own drop at 100%, not an extra one. *Assumed:* floor 100's too.
    - Bundles per full clear without Trials: about 122 (100 from bosses), 45 of them from floors 1-40. **More than the 60
      Inventory slots on purpose** (designer, 2026-12-26): **a limited bag against lots of drops is always the idea.** The
      item filter decides what stays; the rest is left behind. Never make the bag bigger or stack Bundles.
    - Someone in the party can wear 65-85% of the Bundles from floor 60; a usable weapon is in 3-5%.
    - **Guaranteed drops** (`enemies.DROPS`, on top of the rolls): Mimic a Rare, Epic Mimic an Epic, Legendary Mimic a
      Legendary Bundle; Daemian a Bundle and crystals; some Trials: Bundles from the next boss.
- **Base items** (2026-12-18, `rpg/base_items.py`: `BaseItem`,
  `BASE_ITEMS` - the designer's list; no limit now, probably 200+):
  - **Inherent: a range, rolled once; each item level above 1 adds 20% of
    another roll** (changed 2026-12-18 from full rolls, to keep numbers
    sane: Greatsword 60-70 at item level 5 = 108-126), **then a rarity
    boost: Rare +5%, Epic +10%, Legendary +20%** (DRAFT, rounded down).
  - **Implicit: a range per dungeon difficulty** (like mods by item level).
    Each slot has a set of implicits; for now only difficulty 1.
  - **Requirements: fixed inside a difficulty**, higher at higher ones.
  - **"Level" = the character level needed** to use the item ("Requires:
    150 STR, Level 30"; default 1). Checked at the dungeon door with the
    other requirements. (It also decides where the base drops: see Bundle level.)
  - **Weapon requirement split dropped** (2026-12-18): the early "axe STR
    only, staff INT only, spear STR/INT..." rule is gone; any weapon can
    require any of STR / INT / DEX, per base item.
  - **One implicit = one line, which can hold an upside and a downside**
    (Greatsword: +Cleave, -Extra Attack). Implicits can also be effects
    (Armor Break 25-30) or Cleave.
  - **Hybrid armor** rolls both its ranges, each smaller: e.g. PDEF armor
    20-30 and MDEF armor 20-30 -> a hybrid about 16-20 PDEF and 16-20 MDEF
    (example only; each base item sets its own ranges).
  - A difficulty with no numbers of its own uses the highest one below.
  - **The designer's format** (`BaseItem.card()`, `item_card(item)`):
    name, then the Inherent line(s), then the Implicit (no labels),
    "Requires: 25 STR, Level: 1"
    (Level = character level), then on a real item Rarity and the mod
    slots (Empty). A downside range is written -3-5 (= -3 to -5).
  - **The list so far (difficulty 1):**
    - Body armor - **the basic armors**, one per attribute, Level 1:
      **Iron Plate** - 15-25 PDEF, 1-2% PDEF (Global), 25 STR (implicit
      changed from 4-6 flat PDEF, 2026-12-19, to match Plate Armor);
      **Light Vest** - 5-8 PDEF, +5-10% EVA, 25 DEX;
      **Worn-Out Robe** - 10-20 MDEF, +10-15 MATK, 25 INT.
      DEX armors: **Thief's Shirt** 7-12 PDEF, +8-13% EVA, 50 DEX, Lv 14;
      **Scout's Garb** 6-10 PDEF, +2-3 Initiative, 45 DEX, Lv 18;
      **Thief's Garb** 10-15 PDEF, +10-15% EVA, 65 DEX, Lv 21;
      **Enchanted Nimble Garb** 10-15 MDEF, +5-10% EVA and +1 Movement,
      75 DEX, Lv 34.
      INT robes: **Cloth Robe** 12-21 MDEF, +30-50 MP, 35 INT, Lv 9;
      **Apprentice Robes** 15-28 MDEF, +20-28 MATK, 60 INT, Lv 16;
      **Silk Robe** 15-26 MDEF, +40-80 MP, 60 INT, Lv 23;
      **Student Robes** 20-34 MDEF, +3-5% MATK and +8-10 MATK, 120 INT,
      Lv 28; **Top Student Robes** 25-40 MDEF, +6-8% MATK and +35-60 MP,
      150 INT, Lv 37.
      Hybrids (PDEF and MDEF, one range, each rolled on its own; the card
      shows "PDEF/MDEF"): **Ianium Plate** 10-15, +1-2 LUK, 20 STR 20 INT,
      Lv 1; **Reinforced Ianium Plate** 18-27, +9-14 LUK, 50 STR 40 INT,
      Lv 15; **Mythril-Ianium Alloy Plate** 30-42, +6-10 LUK and +2-4 VIT,
      80 STR 70 INT, Lv 29; **Disanium-Reinforced Mythril-Ianium Alloy
      Plate** 50-72, +10-15 LUK, +15-20 VIT and +5-8 AGI, 130 STR 160 INT,
      Lv 45.
      That's all body armor for now (20).
    - **Boots' Movement is fixed by item level** (2026-12-19, balance):
      1 at item level 1-4, 2 at 5-9, 3 at 10-14, +1 every 5 item levels.
      Not rolled, rarity doesn't change it, and boot bases don't list it
      (cards show "Movement (by item level)").
    - Boots (16, 2026-12-19) - no rolled inherent (Movement by item
      level), so every line is the implicit, added to the character:
      STR: **Plated Boots** +5-10 PDEF, 15 STR, Lv 1; **Iron Greaves**
      15-20 PDEF, 40 STR, Lv 12; **Steel Greaves** 30-40 PDEF, 70 STR,
      Lv 29; **Disanium Greaves** 25-35 PDEF/MDEF and +20-30 AGI, 90 STR
      45 DEX, Lv 39; **Grounded Boots** +15% PDEF (Global) and -1
      Movement, 120 STR, Lv 41.
      DEX: **Leather Boots** +2-4% EVA, 15 DEX, Lv 1; **Hide Boots** +3-6%
      EVA, 35 DEX, Lv 13; **Harusian's Threads** +10-15% EVA and -20 PDEF,
      60 DEX, Lv 29; **Curia's Shoes** +2 Movement and -20-25% PDEF/MDEF
      (Global - boots have no defense of their own; PDEF and MDEF roll
      separately), 70 DEX 70 INT, Lv 35; **Junassi Boots** +10-15% EVA and
      +20-25 VIT, 80 DEX 30 STR, Lv 38.
      INT (MP): **Old Woven Boots** +10-15, 15 INT, Lv 1; **Apprentice's
      Shoes** +35-50, 40 INT, Lv 18; **Student's Shoes** +40-70, 80 INT,
      Lv 28; **Instructor's Shoes** +50-90, 110 INT, Lv 39.
      Endgame: **Caera's Earth** -3 Movement, +50% Skill Damage and +50%
      PATK, 180 STR 30 INT, Lv 55; **Fortima Alloy Plated Junassi
      Greaves** +60-90 VIT, -2 Movement and +20% PDEF (Global), 200 STR
      60 INT, Lv 70 (playtest 1: Dungeon Reward Chest).

      STR (Extra Attack): **Iron Gloves** 10-12 PDEF, +0-1, 15 STR, Lv 1;
      **Steel Gloves** 20-25 PDEF, +0-1, 30 STR, Lv 9; **Plate Gloves**
      30-35 PDEF, +1-2, 50 STR, Lv 21; **Spiky Gloves** 30-40 PDEF, +4-10%
      PATK, 80 STR, Lv 34; **Heavy Gloves** 40-50 PDEF, +1-2, 100 STR, Lv 36.
      DEX (Extra Attack): **Leather Gloves** 4-6 PDEF, +1-2, 20 DEX, Lv 1;
      **Beast Hide Gloves** 8-10 PDEF, +1-2, 35 DEX, Lv 9; **Monster Skin
      Gloves** 12-14 PDEF, +1-3, 60 DEX, Lv 24; **Fast Hide Gloves** 16-18
      PDEF, +1-3 and +10-15 AGI, 90 DEX, Lv 35.
      INT (% Skill Damage): **Old Gloves** 2-4 MDEF, +10-30%, 25 INT, Lv 1;
      **Apprentice Gloves** 5-8 MDEF, +20-45%, 50 INT, Lv 15; **Student
      Gloves** 10-15 MDEF, +40-70%, 80 INT, Lv 29; **Instructor Gloves**
      15-23 MDEF, +50-100%, 120 INT, Lv 38.
      Mixed / hybrid: **Shatterer's Gloves** 25-30 PDEF, Shatter 10-30,
      50 STR 20 INT, Lv 28; **Disanium Gloves** 25-35 PDEF/MDEF, +2-3
      Extra Attack and +20-30 AGI, 60 STR 60 DEX, Lv 37; **Caera's Grip**
      40-50 PDEF/MDEF, Finisher, 80 STR 20 INT 50 DEX, Lv 50;
      **Sama's Gloves** 5-10 PDEF, +0-6 Extra Attack, +0-4 Extra Attack,
      150 DEX, Lv 48. **Split rolls** (new): the two lines roll separately
      and are added together (0-10, most often near 5), not one 0-10 roll.
      **% Skill Damage** (new): a skill damage boost for every damaging
      skill (Weapon Arts and spells), added to the other skill boosts.
      **Finisher** (new): after a hit from a character with it, an enemy
      (bosses included) at or below 5% of its max HP dies. Confirmed: checked
      after every hit, any hit (attacks, every Barrage hit, skills, spells,
      counters) - if that proves too much, fall back to the last hit of a
      Barrage / long repeating attack. A fixed 5% threshold check: it
      never stacks or goes up.

      Starters, +1-2 LUK, Lv 1: **Iron Bucket** 5-10 PDEF, 5 STR; **Hat**
      1-3 PDEF, 5 DEX; **Pointy Hat** 1-4 MDEF, 5 INT.
      STR (VIT): **Iron Helmet** 10-20 PDEF, +3-5 VIT, 30 STR, Lv 12;
      **Steel Helmet** 20-35 PDEF, +9-15 VIT, 50 STR, Lv 20; **Junassi
      Helmet** 30-50 PDEF, +20-35 VIT, 80 STR, Lv 34.
      DEX: **Bear Hood** 5-8 PDEF, +2-4 AGI, 30 DEX, Lv 11; **Thick Hood**
      9-14 PDEF, +9-12 AGI, 50 DEX, Lv 19; **Watcher's Hood** 5-10 PDEF,
      +10-12% EVA, 120 DEX, Lv 37.
      INT: **Apprentice's Hat** 10-15 MDEF, +12-20 MATK, 30 INT, Lv 15;
      **Student's Hat** 20-25 MDEF, +24-30 MATK, 60 INT, Lv 28; **Silk
      Hat** 10-15 MDEF, +50-100 MP, 80 INT, Lv 31; **Instructor's Hat**
      30-40 MDEF, +40-50 MATK, 120 INT, Lv 40.
      Hybrid: **Disanium Hood** 20-30 PDEF/MDEF, +5-10% EVA and +30-40 AGI,
      80 DEX 60 STR, Lv 39; **Fortima Alloy Helmet** 50-60 PDEF/MDEF,
      +60-80 VIT, -1 Movement and +10% PDEF (Global), 160 STR 80 INT,
      Lv 60 (drops only from Bundle level 50: floors 99-100 - on purpose:
      the strongest helmet in playtest 1, meant to be rare).
    - Pants (15, 2026-12-19):
      STR: **Leather Pants** 5-10 PDEF, +1-2 AGI, 11 STR, Lv 1;
      **Plated Pants** 15-20 PDEF, +1-2% PDEF (Global), 48 STR, Lv 14;
      **Layered Pants** 25-40 PDEF, +2-3% PDEF (Global) and -3-5 AGI,
      80 STR, Lv 29; **Layered Steel Pants** 35-45 PDEF, -1 Movement and
      +4-5% PDEF (Global), 120 STR, Lv 38. (A non-Global +% PDEF / MDEF
      implicit, buffing only the item's own inherent, is supported but no
      base uses one.)
      DEX: **Cloth Pants** 3-6 PDEF, +3-6% EVA, 11 DEX, Lv 1; **Scout's
      Shorts** 5-10 PDEF, +1-2 Initiative, 30 DEX, Lv 16; **Thief's
      Shorts** 5-10 PDEF, +5-10% EVA, 35 DEX, Lv 18; **Enchanted Nimble
      Shorts** 15-20 MDEF, +1 Movement and +3-6% EVA, 60 DEX, Lv 30.
      INT: **Barely-Enchanted Pants** 5-10 MDEF, +10-14 MATK, 11 INT, Lv 1;
      **Apprentice Pants** 6-12 MDEF, +15-20 MATK, 35 INT, Lv 14;
      **Student Pants** 8-15 MDEF, +20-25 MATK, 50 INT, Lv 23; **Silk
      Pants** 10-20 MDEF, +30-50 MP, 40 INT, Lv 23; **Top Student Pants**
      10-18 MDEF, +25-30 MATK, 70 INT, Lv 31.
      Hybrid: **Junassi Leggings** 20-30 PDEF/MDEF, +10-20 VIT, 50 STR 50
      DEX, Lv 27; **Disanium Leggings** 50-70 PDEF/MDEF, +30-40 AGI,
      100 DEX 50 STR, Lv 49.
      A very early game item: fine early, "crystal fodder" later
      (implicits only scale by difficulty, so they fade late - fine).
      **Plate Armor** - 45-55 PDEF Inherent, +3-4% PDEF (Global)
      Implicit, 45 STR, Level 10.
      **Spiky Plate** - 25-35 PDEF, +4-8% PATK, 60 STR 20 DEX, Level 15.
      **Thorny Vest** - 15-25 PDEF, Thorns 5, 50 STR 40 INT, Level 22.
      **Bramble Vest** - 30-45 PDEF, Thorns 8, 75 STR 50 INT, Level 32.
      **Thorns N** (new, 2026-12-19): N% of the damage taken after
      defense (and Block / Parry) is dealt back to the attacker. Confirmed:
      **true damage** (defense would make it too weak; may change if the
      playtest shows stacking Thorns is too strong), **melee attacks only**
      for now (no ranged, no spells), **rounded down**, an evade takes no
      damage so nothing comes back, Thorns damage doesn't trigger Thorns,
      and no enemies are planned to have Thorns.
    - Amulets - **the starter series**, no requirements, Level 1: +7-10 of
      one attribute (Inherent), -1-2 of another (Implicit): **Glass**
      (AGI / -VIT), **Meaty** (VIT / -AGI), **Red** (STR / -INT), **Dot**
      (INT / -STR), **Clover** (LUK / -DEX), **Finger** (DEX / -LUK).
    - **Amulets can roll ALL Attributes** as the inherent (2026-12-20): one
      roll for all 6; a buff step raises all 6. **7 Colored Amulet** -
      +10-16 ALL Attributes, +5-10% Damage, no requirements, Level 28.
    - 17 more amulets (2026-12-20): Vigor / Magical Amulet (+6-12 VIT /
      INT, +30-50 HP / +20-40 MP; 30 STR / 30 INT; Lv 11); weapon amulets,
      Lv 25: Sword (+10-15 STR, +0-1 Cleave, 50 STR), Spear (+10-15 DEX,
      +1-2 Extra Attack, 50 DEX), Axe (+5-20 STR, +20-50% Heavy Hitter
      Bonus, 60 STR), Staff (+10-15 INT, +20-40% Spell Damage, 50 INT), Bow
      (+10-15 DEX, +0-1 Barrage Cap, 50 DEX); Kratina's Gilded Amulet
      (+10-20 LUK, +50-60% Gold Gain, 80 DEX, Lv 32); Gem amulets, Lv 38:
      Blue INT, White AGI, Red STR, Green DEX, Rainbow LUK, Yellow VIT -
      +20-26 and +2-4% of it, with a 20-point requirement in another
      attribute; Unmovable Amulet (+20-25 VIT, Unmovable, 80 STR, Lv 38);
      Dragon's Blood Amulet (+30-35 VIT, +100-150 HP and +5-10% HP, 100
      STR, Lv 45); Transcendant Mage Amulet (+40-50 INT, +50-100 MP,
      +40-60% Spell Damage, +10-15% MATK, 200 INT, Lv 75 - **Dungeon Reward
      Chest pool**, never from Bundles).
      **Cleave and Barrage Cap on non-weapons** count too (Sword Amulet's
      Cleave adds to the sword's; Bow Amulet's Barrage Cap to the bow's).
      **Unmovable** (new): immune to knockback. That's all.
    - 5 odd amulets (2026-12-20): **Reckless Strike Amulet** (+10-15 STR;
      +50-100% CRIT DMG, -20-25% CRIT; 100 STR 50 DEX; Lv 45); **Ghastly
      Amulet** (+15-20 AGI; +25% MAX EVA, +75% EVA, -100% PDEF/MDEF
      (Global); 100 DEX 20 INT; Lv 67); **Left-Side of the World** (+10-15
      ALL Attributes; Magical Suppression; Lv 80); **Right-Side of the
      World** (+10-15 ALL Attributes; Physical Suppression; Lv 80); **Empty
      Headed** (+10-15 LUK; All-Equipping; Lv 80). Playtest 1 rule: Ghastly
      drops as if Lv 60; the three Lv 80s are in the Dungeon Reward Chest.
      **Suppression** (new): immune to the named damage type, takes **200%
      more** (x3) from the other. Built as: true damage (Poison, Burn,
      Thorns...) is untouched.
      **All-Equipping** (new): while it's equipped, the STR / DEX / INT
      requirements of all gear are ignored, including at the dungeon door.
      The Level requirement still counts.
    - **Caera's Bloody Trinket** - +20-26 STR, Bloodthirst, 120 STR 120 DEX,
      Level 66 (playtest 1: drops as if Lv 60).
      **Bloodthirst** (new): the wearer is **locked to the Aggressive
      strategy** while it's equipped. Every kill **this run** adds a stack:
      **+1% Damage and -2 max HP** each, up to **250** (+250%, -500 max HP).
      The max HP loss can kill (max HP 0). Confirmed: stacks last the
      whole dungeon run (between battles and floors) and reset when a run
      starts; any kill by the wearer counts (attacks, skills, counters,
      Finisher) **except Thorns**.
    - Belts:
      - **Belt of Strength** - +10-15 VIT (was 30-35 PDEF; changed
        2026-12-20); +40-50 STR, +4-5% STR (one
        implicit line, two upsides); 110 STR, 40 DEX, Level 39 (updated
        2026-12-20, was 80 STR / Level 35).
      - 13 more (2026-12-20), inherent first: **Leather Belt** (+10-15 HP;
        +5-10 PDEF; 10 STR; Lv 1), **Rope Belt** (+2-5 AGI; +2-5% EVA; 10
        DEX; Lv 1), **Chain Belt** (+2-5 INT; +10-15 MP; 10 INT; Lv 1),
        **Belt of Magic Power** (+20-24 MATK; +2-4% INT; 30 DEX 50 INT; Lv
        15), **Steel Belt** (+30-40 PDEF; +3-5% PDEF (Global); 60 STR; Lv
        26), **Belt of Evasion** (+15-20 AGI; +10-15% EVA; 65 DEX; Lv 28),
        **Belt of Mana** (+20-25 INT; +50-100 MP; 80 INT; Lv 29), **Cleric's
        Belt** (+1-4 Healing Efficiency; +20-25% Healing; 80 INT 30 DEX; Lv
        32), **Belt of Dexterity** (+10-15 AGI; +40-50 DEX, +4-5% DEX; 110
        DEX 40 INT; Lv 35), **Belt of Intelligence** (+10-15 LUK; +40-50
        INT, +4-5% INT; 110 INT 40 STR; Lv 35), **Piercer Belt** (Armor
        Break 20-25; Shatter 20-25; 80 DEX 80 INT; Lv 44 - **an effect can
        be a belt's inherent**), **Caera's Brutal Belt** (-1 Movement; +100%
        PATK, -100% MATK; 120 STR; Lv 55), **Fortima Alloy Belt** (-2
        Movement; +60-80 PDEF/MDEF, +1-2% PDEF/MDEF (Global), +100 VIT; 160
        STR; Lv 69, drops as if 60), **The World's Center** (-1 Movement;
        Dual Suppression, The World's Time; Lv 100, Dungeon Reward Chest).
        **Witch Doctor's Belt** (+10-15 INT/DEX - both; Poison 10-20; 50 STR
        80 DEX; Lv 38).
      - **Dual Suppression** (new): immune to physical **and** magical
        damage (only true damage hurts).
      - **The World's Time** (new): the wearer **dies once 3 Cycles have
        passed**, checked at its Turn End (a stunned turn too); the timer
        starts over every battle. Dying this way **can't be revived**
        (`Unit.no_revive`).
        Immortality doesn't save it.
      - **Over-Capacity Belt** - -2 Movement; **Over-Limit**; no
        requirements, Level 95 (playtest 1: Dungeon Reward Chest).
        **Over-Limit** (new): the item can be enhanced to **+200** (normally
        +50). On a belt that's 200 mod steps.
      - **Number 1 Belt** - 1 MDEF; **+1 Attacks per turn** ("that
        forbidden stat"); 111 STR / DEX / INT, **Level 65** (drops as if
        Lv 60 for now: highest Bundle level 50, +-10 window).
    - Rings (no Inherent; the line is the Implicit):
      (Requirements and Levels updated 2026-12-20.)
      - **Nimble Ring** - +1 Movement; 60 DEX, Level 19.
      - **Ring of Strength / Dexterity / Intelligence** - +8-10% STR / DEX /
        INT; Level 21; 60 STR + 40 INT / 40 STR + 60 DEX / 40 DEX + 60
        INT. **+% attribute**
        = the character's total of it (points + every flat gear bonus) x
        (100 + %), rounded down; counts toward requirements (assumed).
      - **Ring of Swiftness** - +13-15% EVA; 90 DEX, Level 25. **Flat
        EVA** (EVA and CRIT are chances, so "%" on them = flat points).
      - 27 more (2026-12-20), all in `rpg/base_items.py`: Metal Ring
        (+5-10 PDEF, Lv 1), Ornament Ring (+5-10 MDEF, Lv 1), Offensive Ring
        (+12-20 PATK, Lv 9), Slightly-Magical Ring (+12-20 MATK, Lv 9),
        Gilded Ring (+10-20% Gold Gain, Lv 12), Study Ring (+10-20%
        Character EXP, Lv 12), Rings of Vitality / Agility (+8-10%, Lv 21)
        and Luck (Lv 29), Weakpoint Strike Ring (+20-40 CRIT DMG, Lv 22),
        Ring of Thorns (Thorns 3-5, Lv 23), Armor Breaker Ring and
        Shattering Ring (15-30, Lv 27), Weakpoint Ring (+10-15% CRIT,
        Lv 27), Ring of Weakpoint Detection (+15-20% CRIT and +30-50 CRIT
        DMG, Lv 52), Ring of Magic / Prowess (+30-40 MATK / PATK and +5-10%,
        Lv 56), Gold Ring / Research Ring (+30-40%, Lv 29), Ring of the
        Golden King / Academic Ring (+50-70%, Lv 38), Ring of Weapon
        Mastery / Ring of Elemental Mastery (+20-40% Weapon / Element
        Mastery EXP, Lv 45), Old Ivan's Ring (+50-60% Character EXP and
        +50-60% Gold Gain, rolled separately - confirmed), Caera's Ring
        (Vengeance Parry, Lv 70, playtest 1: Dungeon Reward Chest), Transcendant
        Flash Ring (+25-35% EVA, +5-10% MAX EVA, +50-100 AGI, Lv 74;
        **playtest 1: only from the Dungeon Reward Chest** (floor 100's
        final reward) - never from a Bundle; outside playtest 1 it drops
        normally), Demon Lord's Ring(Replica) (Lord's Presence, -50% VIT,
        -25% HP, -25% MP, Lv 85; **playtest 1: bought with one Demon Lord's
        Token in the shop, later** - never from a Bundle).
      - **+% Weapon Mastery EXP / +% Element Mastery EXP** (new): applied
        after the class multiplier. Holy Magic gets neither (confirmed;
        more stats like healing coming for new rings).
      - 19 more (2026-12-20): Health Ring (+10-15 HP) and Mana Ring
        (+20-25 MP), Lv 12; Healer Ring (+10-15% Healing, Lv 21);
        Reinvigorating Ring (+4-5 HP Regen, Lv 22); Wizard's Ring (+5-10
        MP Regen, Lv 28); Vigor / Surging Ring (+5-10% HP / MP, Lv 32);
        Cleric's Ring (+15-20% Healing, +1-3 Healing Efficiency, Lv 38);
        Nikalium Ring (-1-2 MP Cost, -5-10% MP Cost, Lv 40); Ring of the
        Source (+20-30 MP Regen, +100-150 MP, Lv 59); Scout's Ring (+1-2
        Initiative, Lv 18); Attacker's Ring (+1-2 Extra Attack, Lv 21);
        Spy's Ring (+2-3 Initiative, Lv 43); Weaponmaster's Ring (+40%
        Damage, +20% Skill Damage, Lv 43); Ignorant's Ring (5-10% Ignore
        PDEF/MDEF, -10-20 PDEF/MDEF, Lv 48); Ring of the Relentless (+3-5
        Extra Attack, Lv 55); Ring of a Certain Goddess (+0-100 LUK, +0-100%
        Loot, Lv 58); Ring of Immortality (Immortality, Lv 72); the
        7-Way-Alloy Masterpiece Ring (+50-80 to ALL Attributes - **one roll
        for all six**, confirmed; Lv 90). Immortality and Masterpiece:
        **playtest 1, Dungeon Reward Chest pool only** (never from Bundles).
        HP Regen = % of max HP per turn (confirmed). PDEF/MDEF pairs roll
        separately.
      - **Immortality** (passive): fatal damage leaves the wearer at 1 HP,
        and it can't die for the rest of that Cycle; the effect ends at
        Cycle End. **Cooldown 1 floor** (confirmed): once used, it's ready
        again after the party beats the floor's boss and goes to the next
        floor; ready at the start of every run.
      - **Lord's Presence** (passive): at **Cycle Start**, 1 random enemy
        anywhere on the map is **Stunned for the Cycle** (skips its turn).
        Not with only 1 enemy left (so in practice never a lone boss);
        never the same enemy twice in a row.
      - **Vengeance Parry** (passive): a Parry Stance that's always up, for
        no MP: every attack is reduced (melee -80%, ranged -50%) and
        countered (200% PATK), and the wearer **can never evade**. A melee
        wearer first moves into range of the attacker, ignoring Movement,
        and stays there. **Once per attack** (a Barrage triggers it once;
        every hit is still reduced). Each trigger costs **10% of max HP**
        from current HP (can't go below 1), then **-50 max HP** for the
        battle (back after; max HP 0 kills).
    - Daggers (2026-12-20; Inherent **PATK**, like main weapons; most need
      one **STR/DEX** value, met by the higher - **some ask for STR or DEX
      alone**). Same-range attributes print as one line ("14-20 VIT/AGI")
      but each rolls on its own, like PDEF/MDEF:
      - **Iron Dagger** - 10-12 PATK; +1-2% PATK; 25 STR/DEX; Lv 1
      - **Ianium Dagger** - 15-21 PATK; +10-15 LUK; 40 STR/DEX; Lv 13
      - **Mythril Dagger** - 28-36 PATK; +16-24 AGI; 60 STR/DEX; Lv 24
      - **Disanium Dagger** - 34-48 PATK; +14-20 VIT/AGI; 75 STR/DEX; Lv 31
      - **Nikalium-Junassi Alloy Dagger** - 40-54 PATK; +30-50 MP, +10-15
        VIT; 90 STR/DEX; Lv 39
      - **Fortima Alloy Dagger** - 38-46 PATK; -1 Movement, +30-40
        PDEF/MDEF, +30-40 VIT; **130 STR**; Lv 44
      - **Disanium-Vantanium Ghastly Alloy Dagger** - 45-60 PATK; +25% CRIT,
        -20% CRIT DMG; **130 DEX**; Lv 45
      - **Vantanium Dagger** - 50-65 PATK; +24-30 VIT/AGI/LUK; 110 STR/DEX;
        Lv 46
    - Orbs (2026-12-20; Inherent **MP and MDEF**; **buff steps
      raise only the MP**, confirmed 2026-12-21; INT
      requirement, **DEX allowed too** for The White Flash). A **negative
      inherent** (Rainbow Kaleidoscope's MDEF) **stays fixed** (2026-12-20):
      one roll, no item level or rarity growth, and enhancement never
      buffs it:
      - **Cracked Orb** - 10-25 MP, 2-5 MDEF; -1 LUK; 25 INT; Lv 1
      - **Non-Cracked Orb** - 40-50 MP, 5-10 MDEF; +1 VIT; 45 INT; Lv 11
      - **Cyan Orb** - 70-90 MP, 10-12 MDEF; +10-12 INT; 80 INT; Lv 24
      - **Blue Orb** - 120-150 MP, 15-20 MDEF; +20-30 INT; 120 INT; Lv 36
      - **The Red Coral** - 150-200 MP, 15-30 MDEF; +10-15% HP, +30-50 VIT;
        180 INT; Lv 45
      - **Of the Sea Blue** - 200-250 MP, 30-50 MDEF; +7-10% MATK; 200 INT;
        Lv 47
      - **The White Flash** - 100-120 MP, 14-20 MDEF; +1 Movement, +40-70
        AGI, +10-15% EVA; 160 INT 60 DEX; Lv 48
      - **Rainbow Kaleidoscope** - 160-200 MP, **-10-15 MDEF**; +30-50 ALL
        Attributes; 190 INT; Lv 58
    - Marks (2026-12-20; **come in tiers**). **Inherent = stacks + effect
      per stack** on one line ("5 Stacks, +1 PATK, +1 PDEF"). **They grow, but not
      the normal way** (2026-12-20): **Legendary = +1 max stack** (Nimble:
      **+1 Movement** instead); no % rarity boost. **Enhancement: +1 max stack every 12 buff
      steps** (2026-12-20, "for now"; Aggression / Turtle), and **each buff
      step adds one stack's worth of the effect as a flat passive** (Trace I:
      +1 PATK, +1 PDEF per step - +3 = +3 PATK, +3 PDEF; doesn't stack up
      like the mark). Replaces the old 1-2 x item level passive. **Nimble:
      each buff step takes 5% of the downside away** (2026-12-20), so **20
      buffs clear it**; after that each step adds the same 5% as a positive
      (-50 PDEF: 0 at +20, +75 at +50). Counted from the total, so 20 lands
      exactly on 0. Item level growth: none for now. No requirements, only Level:
      - Aggression (2026-12-20), all **5 Stacks**; per stack PATK / PDEF;
        implicit; Level:
        | Mark | Per stack | Implicit | Lv |
        |---|---|---|---|
        | (Trace) I | +1 PATK, +1 PDEF | +1-5 VIT | 1 |
        | (Trace) II | +2 PATK, +1 PDEF | +2-7 VIT | 8 |
        | (Faint) I | +3 PATK, +1 PDEF | +3-9 VIT | 18 |
        | (Faint) II | +3 PATK, +2 PDEF | +5-10 VIT | 26 |
        | (Beating) I | +4 PATK, +3 PDEF | +8-15 VIT | 34 |
        | (Beating) II | +5 PATK, +3 PDEF | +10-18 VIT | 40 |
        | (Power) | +8 PATK, +1 PDEF | +15-20 STR, +3-5% PATK | 50 |
        | (Durability) | +2 PATK, +7 PDEF | +15-20 VIT, +3-5% PDEF (Global) | 50 |
      - Turtle (2026-12-20); per stack PDEF / MDEF:
        | Mark | Stacks | Per stack | Implicit | Lv |
        |---|---|---|---|---|
        | (Trace) I | 5 | +1 PDEF, +1 MDEF | +2-5 VIT | 1 |
        | (Trace) II | 5 | +2 PDEF, +1 MDEF | +3-8 VIT | 8 |
        | (Faint) I | 5 | +2 PDEF, +2 MDEF | +5-10 VIT | 18 |
        | (Faint) II | 5 | +3 PDEF, +2 MDEF | +8-15 VIT | 27 |
        | (Beating) I | 5 | +3 PDEF, +3 MDEF | +12-18 VIT | 35 |
        | (Beating) II | 5 | +4 PDEF, +4 MDEF | +15-20 VIT | 41 |
        | (Unmoving) | **10** | +2 PDEF, +2 MDEF | +30-40 VIT | 50 |
        | (Quick) | **3** | +10 PDEF, +10 MDEF | +10-15 AGI | 55 |
      - Nimble (2026-12-20); no stacks; Movement and the PDEF / MDEF cut:
        | Mark | Inherent | Implicit | Lv |
        |---|---|---|---|
        | (Trace) I | +1 Movement, -10 PDEF, -10 MDEF | +5-10 AGI | 1 |
        | (Trace) II | +1 Movement, -15 PDEF, -15 MDEF | +10-15 AGI | 8 |
        | (Faint) I | +2 Movement, -25 PDEF, -25 MDEF | +20-25 AGI | 16 |
        | (Faint) II | +2 Movement, -30 PDEF, -30 MDEF | +30-40 AGI | 24 |
        | (Beating) I | +3 Movement, -50 PDEF, -50 MDEF | +50-60 AGI | 38 |
        | (Beating) II | +3 Movement, -60 PDEF, -60 MDEF | +70-85 AGI | 47 |
        | (Agility) | +2 Movement, -75 PDEF, -75 MDEF | +100-130 AGI | 56 |
        | (Movement) | +4 Movement, -90 PDEF, -90 MDEF | +40-60 AGI | 58 |
    - Quivers (2026-12-20; Inherent **ATK to Bow**; DEX requirement, the
      elemental ones DEX + INT). **Barrage Gain / Save / Cap implicits count
      from any gear** (before: Gain and Save only from the bow itself):
      | Quiver | ATK to Bow | Implicit | Element | Requires | Lv |
      |---|---|---|---|---|---|
      | Leather | 5-10 | +4-8 VIT | - | 20 DEX | 1 |
      | Junassi | 10-14 | +1 Barrage Cap | - | 45 DEX | 12 |
      | Nikalium | 20-32 | +1 Barrage Cap, +20-30 MP | - | 70 DEX | 28 |
      | Blazing / Windy / Splashing / Stony | 15-20 | +1 Barrage Cap | Fire / Wind / Water / Earth | 60 DEX, 40 INT | 32 |
      | Vantanium | 30-45 | +2 Barrage Cap | - | 100 DEX | 40 |
      | Sama's | 10-15 | +1 Barrage Gain, +4 Barrage Cap, +1 Barrage Save | - | 120 DEX | 56 |
      | Fortima-Mythril-Vantanium Mix Alloy | 50-70 | +2 Barrage Cap, +1 Barrage Save, -1 Movement | - | 150 DEX | 60 |
    - Weapons (all revamped 2026-12-20/21):
      - Swords (2026-12-20; Cleave is part of the implicit line):
        | Sword | PATK | Implicit | Requires | Lv |
        |---|---|---|---|---|
        | Iron Sword | 15-20 | 0-1 Cleave | 25 STR | 1 |
        | Ianium Sword | 24-32 | 0-1 Cleave, +5-10 VIT | 40 STR | 12 |
        | Disanium Sword | 28-40 | 1-2 Cleave, +10-15 AGI | 65 STR | 24 |
        | Vantanium Sword | 45-60 | 1-2 Cleave, +15-25 AGI | 90 STR | 36 |
        | Greatsword (revamped) | 70-90 | 2-4 Cleave, -5-10 Extra Attack | 150 STR | 45 |
        | Rieva's Ring Sword | 50-60 | 1-3 Cleave, +50% CRIT DMG | 90 STR, 40 DEX | 47 |
        | Nikalium-Vantanium Conduit Sword | 10 | 1-2 Cleave, **Conduit 20** | 60 STR, 100 INT | 55 |
        | Rieva's Cursed Sword | 20-25 | 2-3 Cleave, Poison 20-30, Armor Break 20-30, Shatter 20-30 | 60 STR/DEX/INT | 66 (drops as 60) |
        | Fortima Alloy Greatsword | 140-180 | 1-2 Cleave, -4 Movement, -5-10 Extra Attack | 250 STR | 72 (Chest) |
        | Sword of the Hero(Replica) | 100-110 | 2-4 Cleave, **Hero's Power (Fake)** | 140 STR, 60 INT | 85 (Chest) |
        - **Conduit N** (2026-12-20): a **new setting picked before going
          in** (if the character has Conduit): the **% of max MP spent at
          each Cycle Start**, one for normal battles and one for **boss
          battles** (e.g. 10% / 90%), and **exact** (short of MP: skip that
          Cycle) or **up to** (spend what's left). Gain **N% of the MP spent
          as PATK** (Conduit 20: 100 MP -> +20 PATK) **for 3 Cycles**.
          Stacks; each stack lasts its own 3 Cycles, no refresh.
          (`Character.conduit_settings`, `Battle.conduit`)
        - **Hero's Power (Fake)** (2026-12-20): at each Cycle Start, roll
          **+10-20 to all 6 attributes for the whole party** (wearer
          included), **replacing** last Cycle's. **Doesn't stack:** two
          wearers (Chest items can exist twice) give the same buff; the
          latest roll is kept. Gone while no wearer is alive.
      - Bows (2026-12-21; physical = PATK, magical = MATK; **"PATK/MATK"**
        (Sama's Bow) = deals both: its ATK goes to PATK and MATK, and every
        Basic Attack hit is 2 full ticks, physical vs PDEF then magical vs
        MDEF; Bow Arts too, see "Bow Attack"):
        | Bow | ATK | Implicit | Requires | Lv |
        |---|---|---|---|---|
        | Wooden Bow | 10-15 PATK | +1-2% PATK | 40 DEX | 1 |
        | Junassi Bow | 18-27 PATK | +10-15 VIT | 60 DEX | 18 |
        | Silverbark Bow | 15-20 MATK | +50-80 MP | 60 INT, 40 DEX | 21 |
        | Disanium Bow | 26-35 PATK | +20-25 AGI | 80 DEX | 29 |
        | Vantanium Bow | 40-48 PATK | +30-35 AGI, +1 Barrage Cap | 100 DEX | 36 |
        | Black Hail Bow | 30-40 MATK | +2 Barrage Cap | 80 INT, 45 DEX | 37 |
        | Bardainn's Bow (revamped) | 50-60 MATK | +80-120 MP | 100 INT, 50 DEX | 48 |
        | Star Shooter | 80-90 MATK | +3 Barrage Cap, +1 Barrage Gain | 110 INT, 70 DEX | 66 (drops as 60) |
        | Fortima Alloy Shooter | 100-110 PATK | -1 Movement, -2-4 Extra Attack, -1 Barrage Cap, +1 Barrage Save | 100 STR, 100 DEX | 72 (Chest) |
        | Sama's Bow | 75-80 PATK/MATK | +4 Barrage Cap, +1 Barrage Save, +1 Barrage Gain | 200 DEX, 100 INT | 85 (Chest) |
      - Spears (2026-12-20):
        | Spear | PATK | Implicit | Requires | Lv |
        |---|---|---|---|---|
        | Iron Spear | 7-10 | +0-1 Extra Attack | 20 DEX, 10 STR | 1 |
        | Disanium Spear | 14-18 | +0-1 Extra Attack, +5-10 AGI | 30 DEX, 15 STR | 14 |
        | Bone Spear | 16-22 | +1-2 Extra Attack, Armor Break 5-10 | 40 DEX, 30 STR | 25 |
        | Vantanium Spear | 25-34 | +1-2 Extra Attack, +20-30 AGI | 60 DEX, 30 STR | 36 |
        | Spear of Vitality | 10-15 | +50-60 VIT, +40-60 HP, +1-2 Extra Attack | 60 STR, 40 DEX | 38 |
        | Rieva's Puncturing Spear | 24-38 | +2-3 Extra Attack, Ignores 10% PDEF | 80 DEX, 60 STR | 54 |
        | Shining Spear (revamped twice) | 45-55 | +15-20% CRIT, +2-3 Extra Attack | 70 DEX, 70 STR | 56 |
        | Ianium-Vantanium Explosive Spear | 70-80 | **Explosive Attacks**, +2-3 Extra Attack | 100 DEX, 50 STR, 1 INT | 67 (drops as 60) |
        | Heaven-Piercing Spear | 50-75 | Ignores 25% PDEF, +3-5 Extra Attack | 120 DEX, 60 STR | 80 (Chest) |
        | Bloody Self | 20-25 | **Blood Sacrifice**, +2-3 Extra Attack | 150 DEX, 100 INT | 85 (Chest) |
        - **Explosive Attacks** (2026-12-20): each hit with the weapon also
          deals **25% of the damage dealt as physical damage to the target and
          to the attacker**; each side's PDEF reduces its part (at least 5%).
          Not on its own blasts (no chain).
        - **Blood Sacrifice** (2026-12-20): a setting picked before going in:
          give up **a % of max HP for the run**; the weapon gets **+5% of its
          own PATK per 1%** (10% HP -> +50% weapon PATK). **Cap 99%**
          (confirmed). Only the weapon's own PATK. Explosive: confirmed -
          PDEF reduces each share, the self-damage can kill, every hit with
          the weapon (skills too; not a dagger's Follow Up).
      - Staffs (2026-12-21; **"Element: Random"** = the staff rolls one of
        the 4 base elements when it's made, so it exists for all 4. **Rule:
        a Random-element staff has no innate spell; a staff with its own
        element (Soaring Staff: Wind) has 1.** **"Element: All"** (Rainbow
        Staff) counts as every base element (confirmed): casts every
        element's spells; the character's own class element perks work (a
        fire class's fire perks, etc.); a +% Fire / Wind / Water / Earth
        Spell Damage mod still only boosts that element's spells (it can
        roll any of them); no innate):
        | Staff | MATK | Implicit | Element | Innate | Requires | Lv |
        |---|---|---|---|---|---|---|
        | Wooden Staff | 10-15 | +10-15 MP | Random | - | 30 INT | 1 |
        | Apprentice Staff | 20-26 | +20-40 MP | Random | - | 50 INT | 15 |
        | Student Staff | 30-38 | +50-60 MP | Random | - | 70 INT | 28 |
        | Instructor Staff | 40-55 | +80-100 MP | Random | - | 100 INT | 39 |
        | Tidal Wave Staff | 40-50 | +50-100 HP | Water | Tidal Wave | 70 INT, 40 STR | 44 |
        | Soaring Staff (revamped) | 40-55 | +1 Movement, +20-35 AGI | Wind | Soar | 90 INT, 50 DEX | 45 |
        | Black Flame Staff | 50-70 | +30-50% Fire Spell Damage | Fire | Black Flame | 110 INT, 40 DEX | 48 |
        | Boulder Crush Staff | 60-80 | +20-50 VIT | Earth | Boulder Crush | 100 INT, 70 STR | 51 |
        | Mana Conduit | 120-130 | +300-400 MP, -10% HP | Random | - | 200 INT | 78 (Chest) |
        | Rainbow Staff | 100-110 | +30-40 ALL Attributes | **All** | - | 250 INT | 85 (Chest) |
        - **Black Flame** (Fire, 50 MP; redone 2026-12-24, was 140% and its own
          20% burn every turn, now gone): **Burning Ground that lasts until the
          battle ends**: **230% MATK** and the tile burns for the same damage at
          every Cycle Start. **Skill Gains:** +4 MP and +5% per level, the rest
          is Burning Ground's: **5: +30% against Scorched; 10: Shatter 20 after
          each hit; 15: 1 tile more; 20: 50% of its damage Burns.** Level 20:
          325%, 126 MP. Everything else as Burning Ground, strategies too (no
          recast on a tile that already burns unless it kills). **Assumed:** a
          Burning Ground doesn't replace it on its tile (a new Black Flame or
          primordial fire does); its hits feed the normal Burn; Magic User's +30%
          counts on the ground hits too. (`ALL_BATTLE`.)
        - **Tidal Wave** (Water, 40 MP; redone 2026-12-24, was the 3 rows in
          front and a push of 10): **250% MATK to every enemy, then Waterlogged,
          then each is pushed 2-3 tiles in a random direction.** **Skill
          Gains:** +3 MP and +8% per level; after the skill: **5: Disoriented;
          10: Shatter 30; 15: Sluggish; 20: +1 knockback** (3-4). Level 20:
          402%, 97 MP. **Assumed:** one of the 8 directions (as Water Ball's
          center), distance and direction rolled per enemy; everyone is
          Waterlogged first, then pushed one after another; an evaded hit does
          nothing else; "after the skill" = after the pushes, so Shatter doesn't
          help the wall damage; Earth Walls don't stop it (whole battlefield),
          but pushes stop at them; Summon Ocean's +1 knockback counts, and so
          does Magic User's +30% (not on the wall damage). Strategies count the
          average wall damage, never as a sure kill; Guardian uses it as
          knockback CC, from 5 as Disoriented. (`Battle.tidal_wave`,
          `count_random_walls`.)
        - **Boulder Crush** (Earth, 35 MP; redone 2026-12-24, was 60 MP, 300%,
          Stagger 3): **350% MATK to one target, then Concussion, then Stagger
          2.** **Skill Gains:** +2 MP per level; **5: Slowness; 10: Stagger 3 and
          Armor Break 50 after the hit; 15: Shatter 30 before the hit and 30
          more after it; 20: Stagger 4 and +150% MATK** (500%). Level 20: 73 MP.
          So it Stuns what has 2 Movement or less, 3 from level 10, 4 at 20
          (a CRIT adds 1). **Assumed:** an evaded hit does nothing else, the
          first Shatter included; Slowness comes after the hit; strategies as
          Shake: Guardian first when it would Stun. **Balance check (one boss,
          3 Movement, same mage):** at level 1 the damage of Water Jet (Mastery
          10, 45 MP) and a Stun every 2-3 Cycles; at 20 under half of Water
          Jet's. **Stays at 35 MP (confirmed): being tied to the staff already
          balances it.** (`Skill(before_shatter=)`.)
      - Axes (2026-12-21):
        | Axe | PATK | Implicit | Requires | Lv |
        |---|---|---|---|---|
        | Iron Axe | 30-35 | +1-2% PATK | 40 STR | 1 |
        | Disanium Axe | 40-50 | +15-25 AGI | 60 STR | 14 |
        | Vantanium Axe | 65-75 | +20-30 AGI | 85 STR | 28 |
        | Fortima Alloy Axe | 80-100 | +30-50 VIT, +2-5% PDEF (Global) | 150 STR | 39 |
        | The Big Hitter | 70-90 | +2-5 Extra Attack | 160 STR, 30 DEX | 48 |
        | Crushing Axe (revamped) | 110-130 | Armor Break 40-60 | 200 STR | 54 |
        | Nikalium-Vantanium Ianium-Tipped Boosted Axe | 50-60 | **Conduit-Booster** | 120 STR, 80 INT | 75 (Chest) |
        | Caera's Butchering Axe | 130-150 | Finisher, **+5% Finisher Threshold** | 240 STR | 77 (Chest) |
        | Earth Splitter | 160-180 | -1 Movement, +30-50% Heavy Hitter Bonus | 300 STR | 80 (Chest) |
        | Rieva's Mythical Axe | 120-150 | +2-5 Extra Attack, +20-40% Heavy Hitter Bonus, Ignores 10% PDEF, +10-15% STR | 280 STR | 85 (Chest) |
        - **+% Finisher Threshold** (new): adds to the Finisher % (5 + 5 =
          10%), only with Finisher.
        - **Conduit-Booster** (2026-12-21): a setting picked before going in:
          **a flat MP range per attack** (e.g. 30-50; **at least 2**). Every
          attack with the weapon spends a **random roll in that range**
          (confirmed; strategy doesn't change it) for **+1% Heavy Hitter Bonus per 2 MP**
          on that hit. Only when the hit has Heavy Hitter damage. Short of
          MP: spends what's left; at 0 MP it's skipped. Damage estimates
          (strategy picks) spend nothing. (`Character.conduit_booster`,
          `Battle.conduit_booster`)
      - **Soar** (Soaring Staff's innate): an exception to the movement rule.
        "Expect exceptions." See Soar below.
- **Crafting** ("Crystals and Mod Modification", own section later):
  Enhancement Crystals **drop normally**, and **unused gear can be
  converted into them** (extra source). **Done (2026-12-26):** the mod
  crystals and the Altering Crystal (implicits); see Reforge under
  Enhancement. That's all of Crafting for now.
- **Area Level** (2026-12-18, `dungeon.area_level`): tied to floors;
  **the character level equivalent for monsters**. **Playtest 1: half the
  floor** (floor 100 = 50; `(floor + 1) // 2`). Later the level cap may
  rise (or the formula change). **Monster numbers will scale with it**
  (monsters session). Exp vs Area Level: the exp session.
- **Bundle level** = the Area Level of the floor it dropped on (a
  character level). **A Bundle only gives a base item whose Level is
  within +-10 of it** (no Iron Plate from a floor-80 boss, no Level 30
  Greatsword on floor 1). **Item level stays** and still sets mods and
  the Inherent roll. **A slot with nothing in the window -> another slot.
  Genuinely nothing in any slot -> the base with the nearest Level,
  outside the window** (designer: "my bad" case).
- **Balance watch (designer, 2026-12-26, playtest 1):** the first gear of Level 9-11 is a huge power jump. (Checked: there's
  no gear of Level 2-7, and 21% of level 1 Bundles hold Level 8-11 gear, the rest Level 1. So it's luck who gets it early.)
  - **Built:** every party (AI rivals too) starts a new race with **2 Normal Bundles that always give Level 1 gear** someone
    in it can wear when they're opened, attributes included (`Party.get_starting_bundles`, `base_items.wearable_bases`).
    *Assumed:* never a main weapon, as everyone starts with one.
- **Balance watch (designer, 2026-12-26, playtest 1): floors 1-20 are purely gearing.** Once the slots are filled, those
  floors are easy.
- **Soar** (redone 2026-12-24; was 15 MP, the caster only, for the turn) -
  Soaring Staff's innate, **MP 25**: "choose a target, including yourself, to
  soar to the skies." **For 3 Cycles, the cast's included** (ends at that Cycle
  End), **no tile blocks the target's movement**: it passes over enemies and
  Earth Walls. **Skill Gains:** +2 MP per level; **5: +1 Movement; 10: +2 Extra
  Attack; 15: +2 Movement instead; 20: +3 Movement instead.** Level 20: 63 MP.
  **Assumed:** allies within the staff's range; it takes the whole action; it
  still can't stop on an enemy, ally or wall; attacks are still blocked by walls;
  on yourself the Movement counts right away; recasting refreshes it, no
  stacking; a buff, so Purify doesn't matter; ends with the battle.
  **Strategies:** Kiting on itself when **boxed in**, at **Low HP**, or **on an
  Extra Attack while an enemy is next to it**; Support on itself **at Low HP**
  (both as before, only if walking doesn't do as well). New, **assumed:** Kiting
  and Support on a Kiting / Support / Focus ally boxed in at Low HP; anyone but
  Guardian and Turtle on an Aggressive / Focus / Kiting ally (or itself) that
  can't walk to any enemy but could attack one within 2 turns of Soaring. Nobody
  casts it just for the Extra Attack. (`Unit.soaring`, `Battle.soar_plan`.)
- **Inventory** (2026-12-18, `loot.Inventory`): **a fixed 60 slots the
  party shares** (simplicity). An item or a Bundle takes a whole slot.
  **Crystals stack to 50 per slot**, every kind (designer, 2026-12-26). **Gold takes no slot: just a number, no
  limit** (confirmed). Drops that don't fit are left behind. The Inventory
  pays for enhancement / reforging like the `Purse`.
- **Loot filter** (2026-12-18, `loot.LootFilter`): the party sets what to
  ignore, e.g. a mid-late game party ignores Normal Bundles. Only Bundle
  rarities for now; more rules later.
  - **Full Inventory: the player's choice, part of the filter** (designer,
    2026-12-26): two switches, **swap out lower-rarity Bundles** and **swap
    out lower-level Bundles**. A new Bundle takes the place of the worst one
    that is lower; both off: it's left behind. (`LootFilter.swap_out`)
    *Assumed:* level = the Bundle level; a higher level alone never throws
    away a better rarity; only Bundles are swapped, never items or crystals;
    a swapped-out Bundle is lost.
  - **Crystals, also the player's choice in the filter** (designer,
    2026-12-26): **how many of each kind to carry** before the rest is left
    behind (`crystal_limits`), and a **black or white list** of the kinds
    (`crystal_list`, `crystal_list_mode`), to skip a kind entirely. Crystals
    never push out a Bundle: with no room they're left behind. *Assumed:* the
    limit counts what the party already carries; the filter is only for
    drops (a picked chest or broken-down gear ignores it); crystals already
    carried stay.
  - **Loot goes straight into the party's Inventory during a run**
    (`DungeonRun(inventory=, loot_filter=)`), crystals of a battle first.
- **Full race test (2026-12-26), every boss dropping a Bundle.** 4 starting weapons to 10 tokens with only what the party
  finds (a random Trial 1 floor in 3; **one race per party**, so rough; stopped by test time):

  | Party | first run at floor 20 / 40 / 60 / 80 / 100 | Tokens |
  |---|---|---|
  | Tank, Axeman, Mage, Cleric | 14 / 62 / 98 / 132 / 179 | **10, at run 190** |
  | Tank, Axeman, Swordsman, Cleric | 6 / 74 / 121 / 183 / 254 | **10, at run 266** |
  | Tank, 2 Mages, Cleric | 28 / 112 / 141 / 218 / - | 0 after 219 |
  | Tank, 2 Archers, Spearman | 32 / 172 / 186 / 240 / - | 0 after 252 |

  - Floors 21-40 are still the slowest part (48-140 runs); gear there averages Level 9-13.
  - **Why (tested 2026-12-26: 4 stuck parties, one thing changed at a time, 12-16 runs each; average floor reached, Classic /
    Front line / 2 Mages / Archers):** as is 27.5 / 30.9 / 29.2 / 27.1; full HP and MP heal between floors 34.6 / 40.6 / 44.7 / 32.4;
    all gear +3 31.2 / 35.8 / 34.2 / 31.2; 5 levels 29.2 / 31.8 / 29.8 / 25.7; 60 Bundles from floor 40 27.8 / 34.0 / 29.8 / 29.0.
    So it's wearing down and early deaths, then slow enhancing, **not gear Level**. Most wipes: Lost Soul fights and
    the Skeleton Archmage (floor 28+). EXP: a level 30 character gets 5% on floors 1-15 and 30% on floor 25. Nothing changed yet.
  - Once a party clears floor 100 it repeats: 10 clears in 12-13 runs. Level 70 at run 179 / 243.
  - The player script uses every crystal and picks each step (own stats or a mod) by what it adds. The earlier race the
    same day (No tank won at run 229; Bundles only from every 10th boss) used mods badly, so don't compare exact runs.
- **Enhancing with the rising cost (3-minute check, 105-132 runs):** floor 40 / 60 at run 68 / 101, 36 / 90, 113 / 130, 77 / 96.
- **Same race with a flat half cost up to +25 (tried first, replaced the same day; one race per party, so rough):** first run at floor 40 / 60 / 80 /
  100, before -> after: Axeman + Mage 62 / 98 / 132 / 179 -> 65 / 87 / 118 / not after 196; Axeman + Swordsman 74 / 121 / 183 / 254 ->
  43 / 59 / 74 / 119 (10 tokens at run 266 -> **136**); 2 Mages 112 / 141 / 218 / - -> 123 / 135 / 172 / - (floor 90 at 201); 2 Archers
  172 / 186 / 240 / - -> 85 / 104 / 140 / - (floor 90 at 177). Runs spent on floors 21-40: 48 / 68 / 85 / 140 -> 52 / 46 / 89 / 51.
- **Speed (2026-12-26):** a full 100-floor run (500 battles, no Trials) takes 1.8-3.4 seconds, about 4 ms a battle; it was 2.0-4.1.
  Rewards and healing read the dungeon sheet (`Character.sheet()`) instead of working out `stats()` again: use `sheet()` for
  anything read during a run. Checked: 24 sets of runs gave the same results before and after.
- **A new party starts with 4 Level 1 weapons and nothing else** (designer, 2026-12-26): the player picks a weapon type for
  each character (`base_items.starting_weapon`: Iron Sword, Wooden Bow, Iron Spear, Iron Axe, Wooden Staff; Normal, +0). No
  gold; 100 Attribute Points each. *First run, no Trials, 40 runs per party:* dies around floor 4 (Back line 2), 26% find a
  Bundle (Classic 15, Front line 27, Back line 10, No tank 50%), 260-840 gold. Playing on without any gear, everyone has a Bundle by
  about run 8, but 40% of Back line parties still don't.
- **Buying the Demon Lord's Ring(Replica) with a token does set the party back in the race** (designer, 2026-12-26). It's
  mainly a way to turn a token into Transcendence Crystals: it breaks down into 2 (*assumed*, like the Level 85 chest items;
  `loot.TOKEN_RING`). Bought with `Party.buy_token_ring`; its menu isn't built yet.
- **Demon Lord's Tokens are not inventory items:** just the playtest's
  score tally (alpha/beta only; may be repurposed later).
- **Equipment drop rarity by floor** (given 2026-12-17, "about something
  like this"; `dungeon.DROP_RARITY_WEIGHTS`, not used until loot exists):

  | Floors | N | R | E | L |
  |---|---|---|---|---|
  | 1-40 | 60% | 35% | 5% | - |
  | 41-80 | 40% | 40% | 15% | 5% |
  | 81-100 | 20% | 40% | 30% | 10% |

  Unique items are separate (rare loot only).
- **Lucky Roll = a flat rarity increase for equipment drops** (the
  party's total: gear, LUK). Designer: take from Normal and scale it
  slowly into Rare and Epic, fairly, not straight to Legendary. Built as a
  **cascade** (confirmed): Lucky Roll X% moves X% from Normal to
  Rare, half of that on from Rare to Epic, half again from Epic to
  Legendary (where the floor drops it). Net: Rare +X/2, Epic +X/4,
  Legendary +X/4 (floors 1-40: Epic +X/2). **Past Normal it keeps moving
  up:** once Normal is empty, the rest takes from the lowest rarity left
  (Rare, then Epic) the same way (floors 81+, 28%: N 0, R 42, E 39, L 19).
  `drop_rarity_weights(floor, lucky_roll)`.

  | Floors, Lucky Roll | N | R | E | L |
  |---|---|---|---|---|
  | 1-40, 10% | 50 | 40 | 10 | - |
  | 41-80, 10% | 30 | 45 | 17.5 | 7.5 |
  | 81+, 20% | 0 | 50 | 35 | 15 |

### Others
- **Floor Trials - numbers:** difficulty 1 is done (the designer's balance
  pass, 2026-12-16). Difficulty 3+ has no pool
  yet (no Trials are offered there).
- **Trial Preference - placeholder:** the "how hard" weights for the
  harder/easier tiebreak.
- **Trial supply:** cap 5 plus 10 new Trials (29 in all) means every floor
  gets one even when a party takes everything, with spare choice: each
  20-floor pool has 40-75 grade slots for 20 picks. Designer's aim: real
  choice, not "just take everything".
- **Enemy numbers:** HP, ATK/MATK, PDEF, MDEF per template, and how they grow
  per Area Level (the Goblin is done: see "Enemies and spawns").
- **Dungeon run placeholders** (built in `rpg/dungeon.py`): rewards are 0
  until the rewards session. Default formation: columns 1, 3, 5, 7.
- **Progression** (rabbit hole): character exp curve, and the arts exp
  bars (one per arts type: how exp is gained, what levels 21-50 give).
- **Skills**: the extras line (how it unlocks), tome unique skills.
- **Claude as player 2 (designer, 2026-12-26):** plays through the `claude_player/` folder, which is all it gets: a
  guide, the game's answers and its own battle log. Nothing internal goes in there (no code, notes, dice, other
  parties' gear, test results or strategy tips). It must stay cheap in tokens: short orders in batches, standing
  orders for up to 10 rounds, stopping when the bag is full or a chest waits. Same rules and refusals as the menus.
- **Playtest 1 log (2026-12-26):** the designer sends `logs/<race>.jsonl` after the playtest or a major bug. To replay a
  moment: `playlog.unpack` a "turn" event, `save.game_from_dict`, then feed the "key" answers after it to `ui._input`
  (`tests/test_rpg_playlog.py` does exactly that). Use the same code version (the "session" event's `code`).
- **Save/load for a whole race: done (2026-12-26).** Saved by itself at every turn screen and after every run (not during
  one: back to the turn's start). The dice are saved too, so loading can't be used to reroll the same step. One JSON
  file per race in `saves/`, about 95 KB mid-race, ~3 ms to save. Removed when the race is won (assumed).
- **Gear that changes Trial odds:** done as the **Challenger** mod
  (2026-12-18, helmets) - see Mods.
- **Demon Lord's Token thresholds (confirmed 2026-12-18):** clearing
  floor 100 gives 1 either way; **2 at 600 Trial Difficulty, 3 at 700.**
  Simulated (difficulty 1, 99 picks, 2000 runs): most common pick ~540,
  random ~575 (Challenger 8: ~603), rarest ~672 (Challenger 3-4: ~695-700,
  Challenger 8: ~713, best ~737). Only non-boss Trials: ~230 (max 280,
  only 8 of them); only boss Trials: ~150 (max ~255, only 6). So 3 tokens
  = rarest picks and some Challenger.
- **Consumables - EXPERIMENTAL** (designer, 2026-12-26: only to see how strong consumables are): **HP Potion
  (experimental)** and **MP Potion (experimental)**, each heals **10% of max HP / MP**. **Drop chance, each: 0.1% per
  enemy, 1% per boss**, loot bonus counts (about 6 of each per full clear without Trials). Not sold for gold.
  (`loot.POTION_KINDS`, `dungeon.POTION_DROP_PERCENT`, `Battle.drink_potions`)
  - *Assumed (how they're used wasn't given):* drunk by a character on itself at the start of its turn, for free, up to
    one of each per turn, when at or below its threshold (`Character.potion_at`, a setting: 50% HP, 30% MP); from
    the party's Inventory; stacks of 50; the loot filter's limits and lists work on them.
  - *Test (no Trials, 16-20 runs each, so rough):* floors 41-60, level 35 Set 2, average floors passed: none 7.0, found 7.3, 20 of
    each 8.2, 50 of each 7.7. Floors 61-80, level 44 Set 4: 17.4 / 17.6 / 18.3 / 19.5, cleared 68 / 50 / 75 / 81%. Every MP
    Potion gets used, only 9-14 HP Potions. **Not strong at these numbers.** Floors 81-100 not tested.
- **Subweapon tomes** use tome requirements (any of STR/INT/DEX) -
  assumed. An orb-tome's base stats are MP / magical defense like any orb;
  its mods can be anything.
- **Quiver requirements**: example uses DEX; not limited yet.
- **Exp curve targets (designer, 2026-12-25):** floors 1-20 -> about level 16; 21-40 -> about 30 (36 with some
  grinding); 41-60 -> 46-48; 61-80 -> about 55; 81-100 -> up to 70, falling off a cliff around 75. **76+ is an EXP
  desert:** players shouldn't reach it yet, it's for later.
  - **The curve (approved 2026-12-25, in the game):** 600 EXP for level 1 -> 2, each level 8% more, **x10 from level
    75 on** (the desert; floors 95-100 have no penalty, so the penalty alone doesn't make one). (`exp_to_next`)
  - **Enemy EXP (in the game, my numbers, the curve was tested with them):** a normal enemy 10 / 20 / 35 / 55 / 80 by
    floor section, a boss 5x that, +5% of base per Area Level like stats. (`rpg/dungeon.py`: `enemy_exp`,
    `default_rewards`)
  - **EXP per enemy (designer, 2026-12-25, in the game):** a % of the above, 100% unless listed. (`enemies.EXP_PERCENT`)
    - 1-20: Skeleton Archer 105, Skeleton Shielder 110, Goblin Scout 80, Goblin Mage 120, Orc 150; bosses Skeleton
      Horseman 120, Orc Shaman 140.
    - 21-40: Lesser Cracked Golem 130, Skeleton Mage 120, Giant Spider 130, Lost Soul 120, Mimic 500; bosses
      Skeleton Archmage 150, Lesser Demon 200.
    - 41-60: Demon Cultist Mage 110, Imp 120, Flesh Golem 130; bosses Demon Cultist Archmage 110, Daemian 300 (**he
      has a lot of gold, not EXP**).
    - 61-80: Armored and Reinforced Flesh Golem 150, Demonic Bow Cultist 120, Lesser Demon 200, Epic Mimic 300;
      bosses Bird of Hell 130, Crandro 300.
    - 81-100: Demon-Possessed Golem 150, Ascended Cultist Mage 120, Ascended Cultist Shaman 120, Legendary Mimic 1000;
      bosses Braka 200, Idatenmystar 500.
    - Leveling gets slightly faster; the designer is fine with that.
  - **EXP penalty (approved 2026-12-25, in the game):** within 10 levels of the floor's Area Level, both ways, full EXP;
    beyond that -10% per level, **minimum 5%**. **Floors 95-100: no penalty (TEMPORARY).** Per member. (`exp_percent`)
    A party that is stuck gets out with better gear and mods, not levels (designer).
  - **Mastery EXP (designer, 2026-12-25, in the game): from battles won**, not attacks or skills used. Every living member
    gets the battle's EXP (after the Area Level penalty and Trial bonus) for the **weapon type or element equipped**; a
    staff also trains **Holy Mastery**. Class perks (2x, Generalist 1.5x) and rings go on top, Character EXP bonuses
    don't. **5,200 for Mastery 2, each level 15% more** (458,700 for 20). Goal: Divine skills are for level ~45+;
    Mastery 20 at about level 46 with 2x, 50 with 1.5x, 55 with no bonus. Levels up right away. Cap 50.
    (`Character.gain_mastery_exp`, `mastery_exp_to_next`)
    *Assumed:* dual wielding trains only the main weapon's type; a Rainbow Staff trains all elements in full.
    **Retested floors 61-100 with it (2026-12-25)**, real spawns and bosses, no Trials, starting at full HP on floor 61 / 81;
    clears before -> after (96 runs a set on 61-80, 56 on 81-100): 61-80 Set 2 0 -> 0%, Set 3 0 -> 1%, Set 4 52 -> 65%;
    81-100 (Idatenmystar on 100) Sets 2-4 0 -> 0%, Set 5 23 -> 39%. Mean end floor +0.4 to +5. Small change: gear matters
    much more than Mastery.
    **MP costs growing with Skill Level is intended (designer, 2026-12-25):** skills get their bonuses for it, and players move
    to gear that pays for it (the test's gear doesn't change). The numbers, for reference: MP grows faster than damage
    (Volcano, level 10: 100 -> 190 MP, 350 -> 485% MATK). Set 5, floors 81-100, 72 runs each: Skill Level 1 40% clears,
    all normal skills at 10 27%, the same at the level 1 MP cost 54%.
  - *Earlier drafts, kept for their test results (450 EXP / 13%, no penalty):*
  - Simulated with a random Trial every floor, 6 runs per 20 floors and 10 floor-100 clears: level 15 / 32 / 45 / 55 /
    70; half again as many: 18 / 36 / 49 / 59 / 73; 40 clears: 75. Without Trials: 13 / 26 / 36 / 43 / 54.
    *Assumed:* the run counts, nobody dies, no personal EXP bonuses.
  - Trials' EXP bonuses add up to about +1000% by floor 100 (random picks), so the curve has to count on them.
  - Level 70 party, no Trials, no chest items, 16 runs each: +15 0, +25 10, +35 15 floor-100 clears. (The "Any" tests used level 100.)
  - 16 of the 24 Dungeon Reward Chest bases need level 77+.
  - **EXP penalty by Area Level (designer, 2026-12-25; now approved, see above):** within 10 levels of the floor's Area
    Level = normal EXP (Area Level 20: levels 10-30), beyond that -10% per level, 20% if that isn't harsh enough.
    - Tested, both ways (too high and too low). 10% with a cheaper **curve, 600 EXP and +8% per level**: level 16 / 33 / 45 / 55 / 69 after each 20 floors, 50% more runs 20 / 35 / 46
      / 56 / 69, no Trials 13 / 28 / 39 / 49 / 63. A level 40 gets nothing from floors 1-40.
    - It is also the cap: 0 EXP at Area Level + 20, so floor 100 stops at level 70 and 71-75 can't be reached.
    - 20% stops floor 100 at level 65 (best curve found: 17 / 32 / 43 / 54 / 65): too harsh for the targets.
    - **Floors 95-100 have no EXP penalty (designer, TEMPORARY).** The rest is approved.
    - **Level 1 -> 75 with real runs** (one career per party, the game's own EXP handout): best gear wearable at
      the current level, a new gear range starts at +5, +15 after 4 runs, +25 after 8.
      Level = 3 of the 4 members have it. **Without Trials, runs to reach** 16 / 30 / 47 / 55 / 70 / 75:
      Classic 3 / 11 / 22 / 30 / 60 / 79; Front line 3 / 9 / 22 / 28 / 60 / 83; Back line 3 / 11 / 20 / 28 / 63 / not
      yet 75 after 69; No tank 3 / 6 / 18 / 25 / 54 / 75. 10th floor-100 clear on run 68 / 53 / 45 (Front line / Back
      line / No tank); Classic only had 3 clears in 79 runs.
    - **With a random Trial every floor they get stuck:** three parties at level 52-54 after 45-58 runs, wiping around
      floors 60-70, where the penalty leaves them almost no EXP; No tank at 60 (floors 80-83). No clears.
    - *Assumed:* Attribute Points can be re-spent when the gear range changes; class rank and Mastery follow the
      gear range.
- **Loot**: Unique items only drop as rare loot and have no duplicates (`UniqueRegistry`).
- **Example items**: armor examples optional (slot roles are set).
- **Helmet and accessory special mods**: what they are (modifiers session).
