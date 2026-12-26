"""Floor Trials: modifiers for the enemies, with reward bonuses for the party.

- After beating a floor's boss the party is offered 3 Trials at random
  from the pool for the next floor. Its Trial Preference picks one, or
  passes (passing misses the bonus; taking one risks a wipe - the run is a
  race).
- A taken Trial applies from the next floor on, to every enemy it names
  ("all" unless it's boss-only or non-boss only), for the current run only.
- The same Trial can be taken again, up to grade V. Each grade has its
  own numbers (Sharpened Blade I-V: enemies +5/15/25/35/50% damage, party
  +10/25/50/75/100% exp); grades replace each other, they don't multiply. A
  Trial at V leaves the pool.
- Different Trials add up.
- The pool depends on the dungeon's difficulty and the floor: one pool per
  20 floors (1-20, 21-40, ...).
- Party bonuses are rewards only: exp, gold, loot (and guarantees, like a
  rare item from the next boss). Exp and gold % apply to each battle's
  rewards; loot % raises drop chances; a guarantee is Bundles from the next boss.

The designer's balance pass on difficulty 1 is done (2026-12-16).
"""

MAX_GRADE = 5
OFFERED = 3                      # Trials offered after each boss
GRADE_NAMES = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V"}
TIER_FLOORS = 20                 # one pool per 20 floors

ALL, BOSS, NON_BOSS = "all", "boss", "non_boss"

# Enemy effects (summed over Trials):
#   damage       % more damage dealt (every hit, after defense)
#   skill_damage % more damage from enemy skills (on top of damage)
#   hp           % more max HP
#   pdef / mdef  % more PDEF / MDEF
#   evasion      + EVA (MAX EVA rises to match)
#   movement     + Movement
#   initiative   + Initiative
#   skill_every  - turns between enemy skills (3 -> 2, never below 1)
#   element      enemies without an element get this one
#   min_enemies / max_enemies   + to the 2-4 count (hard cap 8)
#   skill_stagger  enemy skills Stagger this much on hit
#   armor_break    every enemy hit takes this much PDEF off the target (stacks)
#   glass          PDEF and MDEF become 0 and are added to PATK / MATK
# Party rewards:
#   exp / gold / loot   % more
#   guarantee           text, e.g. "rare item from the next boss"
ENEMY_EFFECTS = ("damage", "skill_damage", "hp", "pdef", "mdef", "evasion", "movement",
                 "initiative", "skill_every", "element", "min_enemies", "max_enemies",
                 "skill_stagger", "armor_break", "glass")
REWARDS = ("exp", "gold", "loot", "guarantee")


class Trial(object):
    def __init__(self, name, description, grades, target=ALL):
        """grades: [grade I .. V], each {"enemy": {...}, "reward": {...}}."""
        if len(grades) != MAX_GRADE:
            raise ValueError("A Trial has grades I to V.")
        if target not in (ALL, BOSS, NON_BOSS):
            raise ValueError("Unknown Trial target: {}".format(target))
        for g in grades:
            for key in g.get("enemy", {}):
                if key not in ENEMY_EFFECTS:
                    raise ValueError("Unknown enemy effect: {}".format(key))
            for key in g.get("reward", {}):
                if key not in REWARDS:
                    raise ValueError("Unknown reward: {}".format(key))
        self.name = name
        self.description = description
        self.grades = grades
        self.target = target

    def grade(self, n):
        return self.grades[n - 1]

    def hits(self, boss):
        return self.target == ALL or (self.target == BOSS) == bool(boss)

    def title(self, n):
        return "{} {}".format(self.name, GRADE_NAMES[n])


def _g(enemy, reward):
    return {"enemy": enemy, "reward": reward}


def _five(enemy, reward, guarantee=None):
    """Five grades. enemy / reward: {key: (I, II, III, IV, V)} (a plain
    value is the same at every grade). guarantee: {grade: text}."""
    grades = []
    for i in range(MAX_GRADE):
        e = dict((k, v[i] if isinstance(v, tuple) else v) for k, v in enemy.items())
        r = dict((k, v[i]) for k, v in reward.items())
        if guarantee and i + 1 in guarantee:
            r["guarantee"] = guarantee[i + 1]
        grades.append(_g(e, r))
    return grades


RARE, EPIC, LEGENDARY = ("rare item from the next boss", "epic item from the next boss",
                         "legendary item from the next boss")
LEGENDARY_2, LEGENDARY_3 = ("2 legendary items from the next boss",
                            "3 legendary items from the next boss")
# What the next boss drops for each: (Bundle rarity, how many).
GUARANTEED_BUNDLES = {RARE: ("rare", 1), EPIC: ("epic", 1), LEGENDARY: ("legendary", 1),
                      LEGENDARY_2: ("legendary", 2), LEGENDARY_3: ("legendary", 3)}

TRIALS = dict((t.name, t) for t in [
    # --- staples (every tier) ---
    Trial("Sharpened Blade", "Enemies deal more damage.",
          _five({"damage": (5, 15, 25, 35, 50)}, {"exp": (10, 25, 50, 75, 100)})),
    Trial("Thick Hide", "Enemies have more HP.",
          _five({"hp": (5, 15, 25, 35, 50)}, {"gold": (10, 25, 50, 75, 100)})),
    Trial("Iron Skin", "Enemies have more PDEF.",
          _five({"pdef": (10, 25, 50, 75, 100)}, {"exp": (10, 20, 40, 60, 85)})),
    Trial("Warded", "Enemies have more MDEF.",
          _five({"mdef": (10, 25, 50, 75, 100)}, {"exp": (10, 20, 40, 60, 85)})),
    # --- floors 1-20 ---
    Trial("Swarm", "Battles have more enemies.",
          _five({"min_enemies": (0, 0, 1, 1, 1), "max_enemies": (1, 2, 2, 3, 4)},
                {"exp": (10, 20, 35, 50, 70), "gold": (10, 20, 35, 50, 70)}),
          target=NON_BOSS),
    Trial("Big Game", "Bosses have more HP.",
          _five({"hp": (10, 25, 50, 75, 100)}, {"loot": (10, 25, 50, 75, 100)}),
          target=BOSS),
    Trial("Scouts", "Enemies act sooner and, later on, dodge a little.",
          _five({"initiative": (1, 2, 2, 2, 3), "evasion": (0, 0, 2, 4, 4)},
                {"exp": (5, 10, 20, 30, 50)})),
    Trial("Tough Crowd", "Normal enemies are sturdier all round.",
          _five({"hp": (5, 10, 15, 25, 35), "pdef": (5, 10, 15, 25, 35),
                 "mdef": (5, 10, 15, 25, 35)},
                {"gold": (15, 30, 50, 75, 100)}), target=NON_BOSS),
    # --- floors 21-40 ---
    Trial("Quick Feet", "Enemies move further and act sooner.",
          _five({"movement": (1, 1, 2, 2, 3), "initiative": (0, 1, 1, 2, 2)},
                {"exp": (15, 30, 50, 75, 100)})),
    Trial("Practiced Arts", "Enemy skills hit harder.",
          _five({"skill_damage": (10, 25, 50, 75, 100)}, {"gold": (15, 30, 60, 90, 120)})),
    Trial("Slippery", "Enemies are harder to hit.",
          _five({"evasion": (2, 4, 6, 8, 10)}, {"loot": (10, 25, 50, 75, 100)}),
          target=NON_BOSS),
    Trial("Champion's Guard", "Bosses deal more damage.",
          _five({"damage": (10, 20, 35, 50, 70)}, {"loot": (15, 30, 50, 75, 100)},
                {3: RARE, 5: EPIC}), target=BOSS),
    Trial("Hardened", "Enemies have more PDEF and MDEF.",
          _five({"pdef": (10, 20, 35, 50, 70), "mdef": (10, 20, 35, 50, 70)},
                {"loot": (15, 30, 50, 75, 100)})),
    Trial("Boss Fury", "Bosses use their skill more often, and it hits harder.",
          _five({"skill_every": 1, "skill_damage": (0, 10, 25, 40, 60)},
                {"gold": (20, 40, 60, 90, 120)}), target=BOSS),
    # --- floors 41-60 ---
    Trial("Horde", "Battles have many more enemies.",
          _five({"min_enemies": (1, 1, 2, 2, 3), "max_enemies": (2, 3, 4, 4, 4)},
                {"exp": (25, 40, 60, 80, 100), "gold": (25, 40, 60, 80, 100)}),
          target=NON_BOSS),
    Trial("Berserk", "Enemies hit much harder but guard less.",
          _five({"damage": (15, 30, 45, 60, 80), "pdef": (-10, -15, -20, -25, -30),
                 "mdef": (-10, -15, -20, -25, -30)}, {"exp": (20, 40, 70, 100, 140)})),
    Trial("Ember Coating", "Enemies without an element attack with fire (Burn).",
          _five({"element": "fire", "damage": (0, 5, 15, 25, 35)},
                {"gold": (20, 40, 70, 100, 140)})),
    Trial("War Drums", "Enemies hit harder and close in faster.",
          _five({"damage": (10, 15, 25, 35, 45), "movement": (1, 1, 1, 2, 2)},
                {"exp": (15, 30, 45, 65, 90), "gold": (15, 30, 45, 65, 90)})),
    Trial("Ambush", "Normal enemies act sooner and dodge more.",
          _five({"initiative": (1, 2, 2, 3, 4), "evasion": (5, 5, 5, 5, 10)},
                {"loot": (20, 40, 60, 85, 110)}), target=NON_BOSS),
    Trial("Earthen", "Enemies without an element gain Earth: their skills Stagger 1 "
          "on hit and hit harder.",
          _five({"element": "earth", "skill_stagger": 1, "skill_damage": (10, 20, 30, 40, 50)},
                {"loot": (20, 40, 60, 80, 100)})),
    # --- floors 61-80 ---
    Trial("Armor Breaker", "Enemy hits break armor: Armor Break 1-5 per hit.",
          _five({"armor_break": (1, 2, 3, 4, 5)},
                {"exp": (10, 20, 30, 40, 50), "gold": (10, 20, 30, 40, 50)})),
    Trial("Relentless", "Enemies use their skill more often.",
          _five({"skill_every": 1, "skill_damage": (0, 15, 30, 45, 60)},
                {"loot": (20, 40, 60, 85, 110)}, {3: RARE, 5: EPIC})),
    Trial("Juggernaut", "Bosses are much tougher.",
          _five({"hp": (25, 50, 100, 150, 200), "damage": (10, 20, 30, 40, 50)},
                {"exp": (25, 50, 80, 110, 150), "loot": (20, 40, 60, 85, 110)},
                {3: EPIC, 5: EPIC}), target=BOSS),
    Trial("Phantom Step", "Normal enemies dodge much more.",
          _five({"evasion": (5, 8, 10, 15, 20)},
                {"exp": (20, 40, 60, 80, 100), "gold": (20, 40, 60, 80, 100)}),
          target=NON_BOSS),
    Trial("Elite Guard", "Normal enemies are tougher and hit harder.",
          _five({"hp": (15, 30, 45, 60, 80), "damage": (10, 20, 30, 40, 55)},
                {"exp": (25, 45, 70, 95, 125), "loot": (15, 30, 45, 60, 80)}),
          target=NON_BOSS),
    Trial("Infernal", "Enemies burn, and their skills hit much harder.",
          _five({"element": "fire", "skill_damage": (15, 30, 50, 70, 100)},
                {"gold": (30, 55, 85, 120, 160), "loot": (10, 20, 35, 50, 70)})),
    # --- floors 81-100 ---
    Trial("Legion", "Battles are full of enemies.",
          _five({"min_enemies": (2, 3, 4, 5, 6), "max_enemies": (3, 4, 4, 4, 4)},
                {"exp": (40, 70, 100, 130, 170), "gold": (40, 70, 100, 130, 170)}),
          target=NON_BOSS),
    Trial("Overlord", "Bosses are far stronger.",
          _five({"hp": (50, 100, 150, 200, 300), "damage": (20, 35, 50, 65, 80),
                 "pdef": (20, 35, 50, 65, 80), "mdef": (20, 35, 50, 65, 80)},
                {"exp": (50, 100, 150, 200, 200), "gold": (50, 100, 150, 200, 200),
                 "loot": (50, 100, 150, 200, 200)},
                {3: LEGENDARY, 5: LEGENDARY_3}),
          target=BOSS),
    Trial("Bloodlust", "Enemies deal far more damage.",
          _five({"damage": (20, 35, 50, 70, 100)}, {"exp": (40, 70, 100, 140, 200)})),
    Trial("Titan", "Bosses are walls of HP and armour.",
          _five({"hp": (75, 150, 225, 300, 400), "pdef": (25, 50, 75, 100, 150),
                 "mdef": (25, 50, 75, 100, 150)},
                {"exp": (20, 40, 60, 80, 100), "gold": (20, 40, 60, 80, 100),
                 "loot": (20, 40, 60, 80, 100)},
                {5: LEGENDARY_2}), target=BOSS),
    Trial("Glass Body", "Enemies drop all defense: PDEF and MDEF become PATK or MATK "
          "(by enemy type), and they deal much more damage.",
          _five({"glass": 1, "damage": (30, 60, 90, 120, 150)},
                {"loot": (60, 120, 180, 240, 300)}, {5: EPIC})),
    Trial("Doom March", "Enemies come fast and hit hard.",
          _five({"movement": (1, 1, 2, 2, 3), "initiative": (1, 2, 2, 3, 3),
                 "damage": (15, 25, 35, 50, 65)},
                {"exp": (35, 60, 90, 120, 160), "gold": (20, 40, 60, 80, 110)})),
])

# Rarity: {difficulty: [{Trial: weight} for floors 1-20, 21-40, 41-60,
# 61-80, 81-100]}. A Trial's weight is its chance to be one of the 3
# offered, against the rest of its bucket. Weights are rated only inside
# a bucket: the bigger a Trial's total reward (all grades, guarantees
# counted), the rarer it is there. Each bucket keeps the previous one's
# Trials (staples always), so grades can still climb after it moves on.
WEIGHTS = {
    1: [
        {  # floors 1-20
            "Scouts":            10,
            "Iron Skin":         5,
            "Warded":            5,
            "Big Game":          4,
            "Sharpened Blade":   4,
            "Thick Hide":        4,
            "Tough Crowd":       4,
            "Swarm":             3,
        },
        {  # floors 21-40
            "Scouts":            10,
            "Iron Skin":         5,
            "Warded":            5,
            "Big Game":          4,
            "Sharpened Blade":   4,
            "Slippery":          4,
            "Thick Hide":        4,
            "Hardened":          4,
            "Quick Feet":        4,
            "Tough Crowd":       4,
            "Practiced Arts":    4,
            "Boss Fury":         3,
            "Swarm":             3,
            "Champion's Guard":  3,
        },
        {  # floors 41-60
            "Iron Skin":         10,
            "Warded":            10,
            "Sharpened Blade":   8,
            "Slippery":          8,
            "Thick Hide":        8,
            "Hardened":          8,
            "Quick Feet":        8,
            "Earthen":           7,
            "Ambush":            7,
            "Practiced Arts":    7,
            "Boss Fury":         7,
            "Berserk":           6,
            "Ember Coating":     6,
            "Champion's Guard":  5,
            "War Drums":         4,
            "Horde":             4,
        },
        {  # floors 61-80
            "Iron Skin":         10,
            "Warded":            10,
            "Sharpened Blade":   8,
            "Thick Hide":        8,
            "Armor Breaker":     7,
            "Earthen":           7,
            "Ambush":            7,
            "Berserk":           6,
            "Ember Coating":     6,
            "Relentless":        5,
            "War Drums":         4,
            "Elite Guard":       4,
            "Phantom Step":      4,
            "Horde":             4,
            "Infernal":          3,
            "Juggernaut":        2,
        },
        {  # floors 81-100
            "Iron Skin":         10,
            "Warded":            10,
            "Sharpened Blade":   8,
            "Thick Hide":        8,
            "Armor Breaker":     7,
            "Relentless":        5,
            "Bloodlust":         4,
            "Elite Guard":       4,
            "Phantom Step":      4,
            "Infernal":          3,
            "Doom March":        3,
            "Juggernaut":        2,
            "Glass Body":        2,
            "Legion":            2,
            "Titan":             2,
            "Overlord":          1,
        },
    ],
}

POOLS = dict((d, [list(bucket) for bucket in buckets]) for d, buckets in WEIGHTS.items())


# Secret rewards: clear the dungeon's floor-100 boss with these Trials
# active (grade at least) for a guaranteed extra reward.
# {difficulty: [(name, {Trial: grade}, reward)]}
FOURTH_CHEST = "a 4th Dungeon Reward Chest"     # an item or currency, like the 3rd
SECRETS = {
    1: [("Hell Crowned", {"Overlord": 5, "Titan": 5}, FOURTH_CHEST)],
}


def secret_rewards(difficulty, grades):
    """[(name, reward)] for every secret met by these Trial grades."""
    return [(name, reward) for name, needs, reward in SECRETS.get(difficulty, [])
            if all(grades.get(t, 0) >= g for t, g in needs.items())]


MAX_WEIGHT = 10


def trial_difficulty(weight):
    """Trial Difficulty of taking one Trial: its weight inverted (weight
    10 -> 1, weight 1 -> 10). PLACEHOLDER rule."""
    return MAX_WEIGHT + 1 - weight


def tier_of(floor):
    return (floor - 1) // TIER_FLOORS


def weights_for(difficulty, floor):
    """{Trial: weight} for this floor's bucket."""
    buckets = WEIGHTS[difficulty]
    return dict(buckets[min(tier_of(floor), len(buckets) - 1)])


def challenger_weights(weights, challenger):
    """Weights with Challenger: + challenger on every Trial below the top
    weight, never above it."""
    if challenger <= 0:
        return dict(weights)
    return dict((n, w if w >= MAX_WEIGHT else min(MAX_WEIGHT, w + challenger))
                for n, w in weights.items())


def pool_for(difficulty, floor):
    """Trial names that can be offered for this floor."""
    pools = POOLS.get(difficulty)
    if pools is None:
        raise ValueError("No Trial pool for difficulty {} yet.".format(difficulty))
    return list(pools[min(tier_of(floor), len(pools) - 1)])


class TrialSet(object):
    """The Trials taken in one run: {name: grade}."""

    def __init__(self):
        self.grades = {}
        self.history = []          # (floor, offered titles, title taken or None)
        self.difficulty = 0        # Trial Difficulty: rarer Trials taken count more

    def offer(self, difficulty, floor, rng, count=OFFERED, challenger=0):
        """Up to `count` different Trial names at random from the pool,
        leaving out any at V. [] if nothing is left.
        challenger: the party's Challenger total - every Trial rarer than
        the most common (weight below 10) gets + that weight (up to 10), so
        rare Trials show up more. Trial Difficulty still counts the real
        weight."""
        if difficulty not in POOLS:
            return []              # no pool designed for this difficulty yet
        weights = challenger_weights(weights_for(difficulty, floor), challenger)
        open_ = [n for n in pool_for(difficulty, floor)
                 if self.grades.get(n, 0) < MAX_GRADE]
        offered = []
        while open_ and len(offered) < count:       # weighted, no repeats
            roll = rng.random() * sum(weights[n] for n in open_)
            for n in open_:
                roll -= weights[n]
                if roll < 0:
                    break
            offered.append(n)
            open_.remove(n)
        return offered

    def next_grade(self, name):
        return self.grades.get(name, 0) + 1

    def take(self, name, weight=None):
        """Take one more grade of `name`. weight: its weight where it was
        offered; adds 11 - weight to the Trial Difficulty."""
        if weight is not None:
            self.difficulty += trial_difficulty(weight)
        self.grades[name] = self.grades.get(name, 0) + 1
        if self.grades[name] > MAX_GRADE:
            raise ValueError("{} is already at V.".format(name))
        return self.grades[name]

    def _active(self):
        for name, n in self.grades.items():
            yield TRIALS[name], TRIALS[name].grade(n)

    def enemy_effects(self, boss, extra=None):
        """Summed enemy effects for a boss or a non-boss enemy. extra: a
        Trial name to count one grade higher (what taking it would do)."""
        grades = dict(self.grades)
        if extra is not None:
            grades[extra] = grades.get(extra, 0) + 1
        total = {}
        for name, n in grades.items():
            trial, grade = TRIALS[name], TRIALS[name].grade(n)
            if not trial.hits(boss):
                continue
            for key, value in grade.get("enemy", {}).items():
                if key == "element":
                    total.setdefault("element", value)
                else:
                    total[key] = total.get(key, 0) + value
        return total

    def reward_bonus(self):
        """{"exp": %, "gold": %, "loot": %, "guarantee": [...]}"""
        total = {"exp": 0, "gold": 0, "loot": 0, "guarantee": []}
        for trial, grade in self._active():
            for key, value in grade.get("reward", {}).items():
                if key == "guarantee":
                    total["guarantee"].append(value)
                else:
                    total[key] += value
        return total


def apply_to_enemy(enemy, effects):
    """Change an Enemy's numbers in place by summed Trial effects."""
    s = enemy.stats

    def pct(stat, p):
        if p and stat in s:
            s[stat] = max(0, s[stat] * (100 + p) // 100)
    pct("hp", effects.get("hp", 0))
    pct("physical_defense", effects.get("pdef", 0))
    pct("magical_defense", effects.get("mdef", 0))
    if effects.get("glass"):
        # Glass Body: all defense becomes attack of the enemy's type (1:1).
        attack = "magical_damage" if enemy.damage_type == "magical" else "physical_damage"
        s[attack] = s.get(attack, 0) + s.get("physical_defense", 0) + s.get("magical_defense", 0)
        s["physical_defense"] = s["magical_defense"] = 0
    if effects.get("evasion"):
        s["evasion"] = s.get("evasion", 0) + effects["evasion"]
        s["evasion_cap"] = max(s.get("evasion_cap", 50), s["evasion"])
    for stat in ("movement", "initiative"):
        if effects.get(stat):
            s[stat] = s.get(stat, 0) + effects[stat]
    enemy.damage_bonus = effects.get("damage", 0)
    enemy.skill_damage_bonus = effects.get("skill_damage", 0)
    enemy.skill_every_cut = effects.get("skill_every", 0)
    enemy.skill_stagger = effects.get("skill_stagger", 0)
    enemy.armor_break = effects.get("armor_break", 0)
    if effects.get("element") and enemy.element is None:
        enemy.element = effects["element"]
    return enemy


# Limits on the Trials themselves (designer, 2026-12-26): how many are taken in
# a run (a higher level of the same one counts again), and the highest level.
TRIAL_LIMITS = ("taken", "level")
LIMIT_KEYS = TRIAL_LIMITS + tuple(k for k in ENEMY_EFFECTS if k not in ("element", "glass"))


# How hard a Trial grade is, for the harder/easier tiebreak. PLACEHOLDER
# weights: % effects count as they are; flat ones are scaled to compare.
THREAT_WEIGHTS = {"damage": 1, "skill_damage": 0.5, "hp": 1, "pdef": 0.5, "mdef": 0.5,
                  "evasion": 2, "movement": 10, "initiative": 5, "skill_every": 20,
                  "min_enemies": 20, "max_enemies": 10, "skill_stagger": 15,
                  "armor_break": 5, "glass": 20}
ELEMENT_THREAT = 10


def threat(name, grade):
    """A rough number for how much harder a Trial grade makes enemies."""
    effects = TRIALS[name].grade(grade).get("enemy", {})
    score = sum(THREAT_WEIGHTS[k] * v for k, v in effects.items() if k in THREAT_WEIGHTS)
    if effects.get("element"):
        score += ELEMENT_THREAT
    return score


class TrialPreference(object):
    """Set before entering; picks one of the 3 Trials offered, or passes.

    - take (whitelist): always taken, ignoring every limit. If several
      whitelisted Trials are offered, the rules below pick between them.
    - skip (blacklist): never taken - another offered Trial is picked.
    - limits: {enemy effect: highest total allowed}, e.g. {"damage": 50}:
      any other Trial is taken only if taking it keeps every limited effect
      at or under its limit (for bosses and normal enemies alike). "taken"
      and "level" limit the Trials instead: how many in a run, how high.
    - rewards: ranked preferred rewards, e.g. ["gold", "exp"]: take the
      Trial giving the most of the first, then the second... (["gold"]
      alone = a full gold farm).
    - tiebreak: "harder" or "easier" - if rewards don't decide it, take
      the Trial that makes enemies harder or easier. Then the first offered.
    Passes when nothing offered is allowed (e.g. all 3 blacklisted)."""

    def __init__(self, take=(), skip=(), limits=None, rewards=(), tiebreak="easier"):
        take, skip = set(take), set(skip)
        for name in take | skip:
            if name not in TRIALS:
                raise ValueError("Unknown Trial: {}".format(name))
        both = take & skip
        if both:
            raise ValueError("A Trial can't be on both lists: {}".format(", ".join(sorted(both))))
        limits = dict(limits or {})
        for key in limits:
            if key not in LIMIT_KEYS:
                raise ValueError("Can't limit: {}".format(key))
        rewards = list(rewards)
        if any(r not in ("exp", "gold", "loot") for r in rewards) or len(set(rewards)) < len(rewards):
            raise ValueError("rewards is a ranking of exp, gold and loot.")
        if tiebreak not in ("harder", "easier"):
            raise ValueError("tiebreak is 'harder' or 'easier'.")
        self.take = take
        self.skip = skip
        self.limits = limits
        self.rewards = rewards
        self.tiebreak = tiebreak

    def within_limits(self, name, trials):
        if (sum(trials.grades.values()) >= self.limits.get("taken", float("inf"))
                or trials.next_grade(name) > self.limits.get("level", float("inf"))):
            return False
        for boss in (False, True):
            after = trials.enemy_effects(boss, extra=name)
            for key, cap in self.limits.items():
                if after.get(key, 0) > cap:
                    return False
        return True

    def rank(self, candidates, trials):
        """The best of several candidates: ranked rewards, then the
        harder/easier tiebreak, then the first offered."""
        def key(item):
            index, name = item
            grade = trials.next_grade(name)
            reward = TRIALS[name].grade(grade).get("reward", {})
            gains = tuple(-reward.get(r, 0) for r in self.rewards)
            t = threat(name, grade)
            return gains + ((-t if self.tiebreak == "harder" else t), index)
        return min(enumerate(candidates), key=key)[1]

    def choose(self, offered, trials):
        """The name to take from `offered`, or None to pass."""
        white = [n for n in offered if n in self.take]
        if white:
            return self.rank(white, trials)
        allowed = [n for n in offered if n not in self.skip and self.within_limits(n, trials)]
        if not allowed:
            return None
        return self.rank(allowed, trials)

    def __call__(self, offered, run):
        return self.choose(offered, run.trials)
