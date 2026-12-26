"""Battle summary: the highlights shown after a battle (no full log - it
would be far too long).

Highlights:
- the biggest hit,
- kills per party member,
- who died to what,
- who took the most damage in total.
"""


class BattleSummary(object):
    def __init__(self):
        self.biggest_hit = None   # (damage, attacker, target, source)
        self.kills = {}           # unit -> kills
        self.deaths = []          # (victim, killer, source)
        self.damage_taken = {}    # unit -> total damage taken
        # For the playtest log:
        self.dealt = {}           # (unit, source) -> [hits, total damage]
        self.healed = {}          # healer -> HP given back by its spells
        # For the report of a run:
        self.attacks = {}         # unit -> times it attacked (Basic Attacks, damage skills)
        self.missed = {}          # unit -> hits of those that were evaded

    def hit(self, attacker, target, damage, source):
        """Record one hit. source: what dealt it ("Basic Attack", "Gust",
        "Burn"...)."""
        self.damage_taken[target] = self.damage_taken.get(target, 0) + damage
        was = self.dealt.setdefault((attacker, source), [0, 0])
        was[0] += 1
        was[1] += damage
        if self.biggest_hit is None or damage > self.biggest_hit[0]:
            self.biggest_hit = (damage, attacker, target, source)

    def attack(self, unit):
        self.attacks[unit] = self.attacks.get(unit, 0) + 1

    def miss(self, unit):
        self.missed[unit] = self.missed.get(unit, 0) + 1

    def heal(self, healer, amount):
        self.healed[healer] = self.healed.get(healer, 0) + amount

    def death(self, victim, killer, source):
        self.deaths.append((victim, killer, source))
        self.kills[killer] = self.kills.get(killer, 0) + 1

    def most_damage_taken(self, units=None):
        """(unit, total) among units (e.g. the party), or None."""
        taken = [(total, unit) for unit, total in self.damage_taken.items()
                 if units is None or unit in units]
        if not taken:
            return None
        total, unit = max(taken, key=lambda t: t[0])
        return unit, total

    def lines(self, party):
        """The summary as text lines. party: names of the party members."""
        out = []
        if self.biggest_hit:
            damage, attacker, target, source = self.biggest_hit
            out.append("Biggest hit: {} -> {}, {} damage ({})".format(
                attacker, target, damage, source))
        out.append("Kills: " + ", ".join(
            "{} {}".format(name, self.kills.get(name, 0)) for name in party))
        for victim, killer, source in self.deaths:
            if victim in party:
                out.append("{} died to {} ({})".format(victim, killer, source))
        most = self.most_damage_taken(party)
        if most:
            out.append("Took the most damage: {} ({})".format(most[0], most[1]))
        return out
