"""Auto-battle engine. No player input: outcome comes from stats and gear.

Each round every living combatant acts once, fastest first. What a
combatant does is set by its action name (see ACTIONS at the bottom).
"""

from . import config

HEROES = "heroes"
MONSTERS = "monsters"


class Combatant(object):
    def __init__(self, name, team, stats, hp, action, taunt=False, ref=None, boss=False):
        self.name = name
        self.team = team
        self.stats = stats
        self.max_hp = int(stats["max_hp"])
        self.hp = min(int(hp), self.max_hp)
        self.action = action
        self.taunt = taunt
        self.ref = ref      # the Hero object, for heroes
        self.boss = boss

    @property
    def alive(self):
        return self.hp > 0

    @property
    def hp_ratio(self):
        return self.hp / float(self.max_hp) if self.max_hp else 0.0

    @classmethod
    def from_hero(cls, hero, hp):
        return cls(hero.name, HEROES, hero.stats(), hp, hero.info["action"],
                   hero.info["taunt"], ref=hero)

    def __repr__(self):
        return "<{} {}/{}>".format(self.name, self.hp, self.max_hp)


class BattleResult(object):
    def __init__(self, won, rounds, log, kills, exhausted=False):
        self.won = won
        self.rounds = rounds
        self.log = log
        self.kills = kills          # list of Combatant (monsters killed)
        self.exhausted = exhausted  # hit the round cap


class Battle(object):
    def __init__(self, heroes, monsters, rng):
        self.heroes = heroes
        self.monsters = monsters
        self.rng = rng
        self.log = []
        self.kills = []

    def side(self, team):
        return self.heroes if team == HEROES else self.monsters

    def allies_of(self, c):
        return [x for x in self.side(c.team) if x.alive]

    def enemies_of(self, c):
        other = MONSTERS if c.team == HEROES else HEROES
        return [x for x in self.side(other) if x.alive]

    # --- core rules ------------------------------------------------
    def pick_target(self, enemies):
        taunters = [e for e in enemies if e.taunt]
        if taunters and self.rng.random() < 0.7:
            return self.rng.choice(taunters)
        return self.rng.choice(enemies)

    def hit(self, attacker, target, power, crit_bonus=0.0, verb="hits"):
        if self.rng.random() < target.stats["dodge"]:
            self.log.append("  {} dodges {}.".format(target.name, attacker.name))
            return 0
        dmg = power * self.rng.uniform(0.9, 1.1)
        crit = self.rng.random() < attacker.stats["crit_chance"] + crit_bonus
        if crit:
            dmg *= attacker.stats["crit_damage"]
        dmg *= 50.0 / (50.0 + max(0.0, target.stats["defense"]))
        dmg = max(1, int(round(dmg)))
        target.hp -= dmg
        self.log.append("  {} {} {} for {}{}.".format(
            attacker.name, verb, target.name, dmg, " (CRIT)" if crit else ""))
        if not target.alive:
            target.hp = 0
            self.log.append("  {} falls!".format(target.name))
            if target.team == MONSTERS:
                self.kills.append(target)
        return dmg

    def heal(self, healer, target, amount):
        amount = max(1, int(round(amount * self.rng.uniform(0.9, 1.1))))
        before = target.hp
        target.hp = min(target.max_hp, target.hp + amount)
        self.log.append("  {} heals {} for {}.".format(
            healer.name, target.name, target.hp - before))

    # --- loop ------------------------------------------------------
    def run(self, max_rounds=config.MAX_BATTLE_ROUNDS):
        for rnd in range(1, max_rounds + 1):
            self.log.append("Round {}".format(rnd))
            order = [x for x in self.heroes + self.monsters if x.alive]
            order.sort(key=lambda x: x.stats["speed"] + self.rng.random() * 2,
                       reverse=True)
            for actor in order:
                if not actor.alive:
                    continue
                if not self.enemies_of(actor):
                    break
                ACTIONS[actor.action](self, actor)
            if not any(m.alive for m in self.monsters):
                return BattleResult(True, rnd, self.log, self.kills)
            if not any(h.alive for h in self.heroes):
                return BattleResult(False, rnd, self.log, self.kills)
        self.log.append("The battle drags on... the party is overwhelmed.")
        return BattleResult(False, max_rounds, self.log, self.kills, exhausted=True)


# --- actions -----------------------------------------------------------
def act_strike(b, actor):
    b.hit(actor, b.pick_target(b.enemies_of(actor)), actor.stats["attack"])


def act_backstab(b, actor):
    target = min(b.enemies_of(actor), key=lambda e: e.hp)
    b.hit(actor, target, actor.stats["attack"] * 1.1, crit_bonus=0.15, verb="backstabs")


def act_fireball(b, actor):
    for target in b.enemies_of(actor):
        b.hit(actor, target, actor.stats["magic"] * 0.55, verb="scorches")


def act_heal(b, actor):
    allies = b.allies_of(actor)
    target = min(allies, key=lambda a: a.hp_ratio)
    if target.hp_ratio < 0.75:
        b.heal(actor, target, actor.stats["magic"] * 1.5)
    else:
        b.hit(actor, b.pick_target(b.enemies_of(actor)),
              actor.stats["magic"] * 0.8, verb="smites")


def act_volley(b, actor):
    for _ in range(2):
        enemies = b.enemies_of(actor)
        if not enemies:
            return
        b.hit(actor, b.rng.choice(enemies), actor.stats["attack"] * 0.65, verb="shoots")


ACTIONS = {
    "strike": act_strike,
    "backstab": act_backstab,
    "fireball": act_fireball,
    "heal": act_heal,
    "volley": act_volley,
}


def run_battle(heroes, monsters, rng, max_rounds=config.MAX_BATTLE_ROUNDS):
    return Battle(heroes, monsters, rng).run(max_rounds)
