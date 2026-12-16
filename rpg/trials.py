"""Floor Trials: modifiers for the enemies, with reward bonuses for the party.

- After beating a floor's boss the party is offered one Trial, at random
  from the pool for the next floor. It can take it or pass (passing misses
  the bonus; taking it risks a wipe - the run is a race).
- A taken Trial applies from the next floor on, to every enemy it names
  ("all" unless it's boss-only or non-boss only), for the current run only.
- The same Trial can be taken again, up to grade III. Each grade has its
  own numbers (Sharpened Blade I/II/III: enemies +5/15/25% damage, party
  +10/25/50% exp); grades replace each other, they don't multiply. A
  Trial at III leaves the pool.
- Different Trials add up.
- The pool depends on the dungeon's difficulty and the floor: one pool per
  20 floors (1-20, 21-40, ...).
- Party bonuses are rewards only: exp, gold, loot (and guarantees, like a
  rare item from the next boss). Exp and gold % apply to each battle's
  rewards; loot % and guarantees wait for the rewards session.

Every number below is a FIRST DRAFT for the designer's balance pass.
"""

MAX_GRADE = 3
GRADE_NAMES = {1: "I", 2: "II", 3: "III"}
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
# Party rewards:
#   exp / gold / loot   % more
#   guarantee           text, e.g. "rare item from the next boss"
ENEMY_EFFECTS = ("damage", "skill_damage", "hp", "pdef", "mdef", "evasion", "movement",
                 "initiative", "skill_every", "element", "min_enemies", "max_enemies")
REWARDS = ("exp", "gold", "loot", "guarantee")


class Trial(object):
    def __init__(self, name, description, grades, target=ALL):
        """grades: [grade I, II, III], each {"enemy": {...}, "reward": {...}}."""
        if len(grades) != MAX_GRADE:
            raise ValueError("A Trial has grades I, II and III.")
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


def _three(enemy_key, enemy_values, reward_key, reward_values, extra=None):
    """Three grades with one enemy effect and one reward."""
    grades = []
    for i in range(MAX_GRADE):
        enemy = {enemy_key: enemy_values[i]}
        if extra:
            enemy.update(extra[i])
        grades.append(_g(enemy, {reward_key: reward_values[i]}))
    return grades


TRIALS = dict((t.name, t) for t in [
    # --- staples (every tier) ---
    Trial("Sharpened Blade", "Enemies deal more damage.",
          _three("damage", (5, 15, 25), "exp", (10, 25, 50))),
    Trial("Thick Hide", "Enemies have more HP.",
          _three("hp", (5, 15, 25), "gold", (10, 25, 50))),
    Trial("Iron Skin", "Enemies have more PDEF.",
          _three("pdef", (10, 25, 50), "exp", (10, 20, 40))),
    Trial("Warded", "Enemies have more MDEF.",
          _three("mdef", (10, 25, 50), "exp", (10, 20, 40))),
    # --- floors 1-20 ---
    Trial("Swarm", "Battles have more enemies.",
          [_g({"max_enemies": 1}, {"exp": 10, "gold": 10}),
           _g({"max_enemies": 2}, {"exp": 20, "gold": 20}),
           _g({"min_enemies": 1, "max_enemies": 2}, {"exp": 35, "gold": 35})],
          target=NON_BOSS),
    Trial("Big Game", "Bosses have more HP.",
          _three("hp", (10, 25, 50), "loot", (10, 25, 50)), target=BOSS),
    # --- floors 21-40 ---
    Trial("Quick Feet", "Enemies move further and act sooner.",
          [_g({"movement": 1}, {"exp": 15}),
           _g({"movement": 1, "initiative": 1}, {"exp": 30}),
           _g({"movement": 2, "initiative": 1}, {"exp": 50})]),
    Trial("Practiced Arts", "Enemy skills hit harder.",
          _three("skill_damage", (10, 25, 50), "gold", (15, 30, 60))),
    Trial("Slippery", "Enemies are harder to hit.",
          _three("evasion", (5, 10, 15), "loot", (10, 25, 50)), target=NON_BOSS),
    Trial("Champion's Guard", "Bosses deal more damage.",
          [_g({"damage": 10}, {"loot": 15}),
           _g({"damage": 20}, {"loot": 30}),
           _g({"damage": 35}, {"loot": 50, "guarantee": "rare item from the next boss"})],
          target=BOSS),
    # --- floors 41-60 ---
    Trial("Horde", "Battles have many more enemies.",
          [_g({"min_enemies": 1, "max_enemies": 2}, {"exp": 25, "gold": 25}),
           _g({"min_enemies": 1, "max_enemies": 3}, {"exp": 40, "gold": 40}),
           _g({"min_enemies": 2, "max_enemies": 4}, {"exp": 60, "gold": 60})],
          target=NON_BOSS),
    Trial("Berserk", "Enemies hit much harder but guard less.",
          [_g({"damage": 15, "pdef": -10, "mdef": -10}, {"exp": 20}),
           _g({"damage": 30, "pdef": -15, "mdef": -15}, {"exp": 40}),
           _g({"damage": 45, "pdef": -20, "mdef": -20}, {"exp": 70})]),
    Trial("Ember Coating", "Enemies without an element attack with fire (Burn).",
          [_g({"element": "fire"}, {"gold": 20}),
           _g({"element": "fire", "damage": 5}, {"gold": 40}),
           _g({"element": "fire", "damage": 15}, {"gold": 70})]),
    # --- floors 61-80 ---
    Trial("Relentless", "Enemies use their skill more often.",
          [_g({"skill_every": 1}, {"loot": 20}),
           _g({"skill_every": 1, "skill_damage": 15}, {"loot": 40}),
           _g({"skill_every": 1, "skill_damage": 30},
              {"loot": 60, "guarantee": "rare item from the next boss"})]),
    Trial("Juggernaut", "Bosses are much tougher.",
          [_g({"hp": 25, "damage": 10}, {"exp": 25, "loot": 20}),
           _g({"hp": 50, "damage": 20}, {"exp": 50, "loot": 40}),
           _g({"hp": 100, "damage": 30},
              {"exp": 80, "loot": 60, "guarantee": "epic item from the next boss"})],
          target=BOSS),
    Trial("Phantom Step", "Enemies dodge much more.",
          _three("evasion", (10, 20, 30), "exp", (20, 40, 70)), target=NON_BOSS),
    # --- floors 81-100 ---
    Trial("Legion", "Battles are full of enemies.",
          [_g({"min_enemies": 2, "max_enemies": 3}, {"exp": 40, "gold": 40}),
           _g({"min_enemies": 3, "max_enemies": 4}, {"exp": 70, "gold": 70}),
           _g({"min_enemies": 4, "max_enemies": 4}, {"exp": 100, "gold": 100})],
          target=NON_BOSS),
    Trial("Overlord", "Bosses are far stronger.",
          [_g({"hp": 50, "damage": 20, "pdef": 20, "mdef": 20}, {"loot": 40}),
           _g({"hp": 100, "damage": 35, "pdef": 35, "mdef": 35}, {"loot": 70}),
           _g({"hp": 150, "damage": 50, "pdef": 50, "mdef": 50},
              {"loot": 100, "guarantee": "legendary item from the next boss"})],
          target=BOSS),
    Trial("Bloodlust", "Enemies deal far more damage.",
          _three("damage", (20, 35, 50), "exp", (40, 70, 100))),
])

_STAPLES = ["Sharpened Blade", "Thick Hide", "Iron Skin", "Warded"]

# {difficulty: [pool for floors 1-20, 21-40, 41-60, 61-80, 81-100]}
POOLS = {
    1: [
        _STAPLES + ["Swarm", "Big Game"],
        _STAPLES + ["Swarm", "Big Game", "Quick Feet", "Practiced Arts", "Slippery",
                    "Champion's Guard"],
        _STAPLES + ["Quick Feet", "Practiced Arts", "Slippery", "Champion's Guard",
                    "Horde", "Berserk", "Ember Coating"],
        _STAPLES + ["Horde", "Berserk", "Ember Coating", "Relentless", "Juggernaut",
                    "Phantom Step"],
        _STAPLES + ["Relentless", "Juggernaut", "Phantom Step", "Legion", "Overlord",
                    "Bloodlust"],
    ],
}


def tier_of(floor):
    return (floor - 1) // TIER_FLOORS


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
        self.history = []          # (floor, title or None, taken?)

    def offer(self, difficulty, floor, rng):
        """One Trial name at random from the pool, leaving out any at III;
        None if nothing is left."""
        if difficulty not in POOLS:
            return None            # no pool designed for this difficulty yet
        open_ = [n for n in pool_for(difficulty, floor)
                 if self.grades.get(n, 0) < MAX_GRADE]
        return rng.choice(open_) if open_ else None

    def take(self, name):
        self.grades[name] = self.grades.get(name, 0) + 1
        if self.grades[name] > MAX_GRADE:
            raise ValueError("{} is already at III.".format(name))
        return self.grades[name]

    def _active(self):
        for name, n in self.grades.items():
            yield TRIALS[name], TRIALS[name].grade(n)

    def enemy_effects(self, boss):
        """Summed enemy effects for a boss or a non-boss enemy."""
        total = {}
        for trial, grade in self._active():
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
    if effects.get("evasion"):
        s["evasion"] = s.get("evasion", 0) + effects["evasion"]
        s["evasion_cap"] = max(s.get("evasion_cap", 50), s["evasion"])
    for stat in ("movement", "initiative"):
        if effects.get(stat):
            s[stat] = s.get(stat, 0) + effects[stat]
    enemy.damage_bonus = effects.get("damage", 0)
    enemy.skill_damage_bonus = effects.get("skill_damage", 0)
    enemy.skill_every_cut = effects.get("skill_every", 0)
    if effects.get("element") and enemy.element is None:
        enemy.element = effects["element"]
    return enemy


class TrialPreference(object):
    """Set before entering: a whitelist (always take) and a blacklist
    (always skip) of Trials. Use it as a run's trial_choice.
    unlisted: what to do with a Trial on neither list ("take" or "skip")."""

    def __init__(self, take=(), skip=(), unlisted="take"):
        take, skip = set(take), set(skip)
        for name in take | skip:
            if name not in TRIALS:
                raise ValueError("Unknown Trial: {}".format(name))
        if take & skip:
            raise ValueError("A Trial can't be on both lists: {}".format(
                ", ".join(sorted(take & skip))))
        if unlisted not in ("take", "skip"):
            raise ValueError("unlisted is 'take' or 'skip'.")
        self.take = take
        self.skip = skip
        self.unlisted = unlisted

    def __call__(self, name, grade, run=None):
        if name in self.take:
            return True
        if name in self.skip:
            return False
        return self.unlisted == "take"
