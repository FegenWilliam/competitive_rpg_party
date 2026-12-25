"""Elements.

Four base elements, each with its own specialty (no elemental damage
bonus or resistance):
- fire:  Burn - pooled damage over time (BurnTracker below).
- wind:  AOE. Other elements get AOE too; wind's is usually bigger.
- water: knockback - most water spells move the target (system later).
- earth: stagger - lowers the target's movement like a crit, but an earth
         spell can take more than 1 (combat.Movement.stagger(amount)).

Unique elements exist too (expect more). Elven (Elf Queen's Bow) does
nothing by itself: it's only a check that the item's own effects look for
(see damage.elven_bonus_damage).
"""

from .damage import after_defense

BASE_ELEMENTS = ("fire", "wind", "water", "earth")
UNIQUE_ELEMENTS = ("elven",)
ELEMENTS = BASE_ELEMENTS + UNIQUE_ELEMENTS

# --- Fire: burn ----------------------------------------------------------
# All fire damage an enemy takes is pooled (from every attacker). At the
# start of that enemy's own turn it takes BURN_PERCENT% of the pool as ONE
# tick, then the pool empties. Unlike Poison (Mythril Dagger)
# (one tick per hit), burn is pooled: two 150 fire hits -> 1 tick of 60.
# The tick is MAGICAL damage (it "deals MATK"): the burning unit's MDEF
# reduces it normally (at least 5% of the tick). Rounded down.
BURN_PERCENT = 20

# Scorch (debuff, 2026-12-22): the target takes this % more from fire hits
# and Burn ticks (before MDEF). Doesn't stack. It ends at the
# END of the target's own turn, so its next Burn tick is boosted.
SCORCH_PERCENT = 25


class BurnTracker(object):
    """Fire damage taken since each unit's last turn."""

    def __init__(self):
        self.pooled = {}   # unit id -> fire damage taken
        self.boosted = {}  # unit id -> {burn %: part of the pool} (Fire affinity)

    def fire_hit(self, unit, damage, percent=BURN_PERCENT):
        """Record fire damage dealt to unit; returns its pool so far.
        percent: the Burn % for this damage (Mage Adept's Fire affinity: 25)."""
        self.pooled[unit] = self.pooled.get(unit, 0) + damage
        if percent != BURN_PERCENT:
            parts = self.boosted.setdefault(unit, {})
            parts[percent] = parts.get(percent, 0) + damage
        return self.pooled[unit]

    def tick(self, unit, magical_defense=0, boost=0, more=0, percent=BURN_PERCENT):
        """The Burn tick the unit would take now (nothing changes). boost: %
        more (Scorch); more: fire damage on top, at `percent`."""
        pooled = self.pooled.get(unit, 0)
        parts = self.boosted.get(unit, {})
        if pooled + more <= 0:
            return 0
        burn = (pooled - sum(parts.values())) * BURN_PERCENT // 100
        burn += sum(amount * pct // 100 for pct, amount in parts.items())
        burn += more * percent // 100
        return after_defense(burn * (100 + boost) // 100, max(0, magical_defense))

    def start_turn(self, unit, magical_defense=0, boost=0):
        """The unit's own turn starts: returns the Burn damage it takes now
        (20% of the pool, minus its MDEF, at least 5% of it) and empties the pool.
        0 if it took no fire damage."""
        burn = self.tick(unit, magical_defense, boost)
        self.pooled.pop(unit, None)
        self.boosted.pop(unit, None)
        return burn
