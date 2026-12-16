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

from .damage import MIN_DAMAGE

BASE_ELEMENTS = ("fire", "wind", "water", "earth")
UNIQUE_ELEMENTS = ("elven",)
ELEMENTS = BASE_ELEMENTS + UNIQUE_ELEMENTS

# --- Fire: burn ----------------------------------------------------------
# All fire damage an enemy takes is pooled (from every attacker). At the
# start of that enemy's own turn it takes BURN_PERCENT% of the pool as ONE
# tick, then the pool empties. Unlike Poison (Mythril Dagger)
# (one tick per hit), burn is pooled: two 150 fire hits -> 1 tick of 60.
# The tick is MAGICAL damage (it "deals MATK"): the burning unit's MDEF
# reduces it normally (at least 1). Rounded down.
BURN_PERCENT = 20


class BurnTracker(object):
    """Fire damage taken since each unit's last turn."""

    def __init__(self):
        self.pooled = {}   # unit id -> fire damage taken

    def fire_hit(self, unit, damage):
        """Record fire damage dealt to unit; returns its pool so far."""
        self.pooled[unit] = self.pooled.get(unit, 0) + damage
        return self.pooled[unit]

    def start_turn(self, unit, magical_defense=0):
        """The unit's own turn starts: returns the Burn damage it takes now
        (20% of the pool, minus its MDEF, at least 1) and empties the pool.
        0 if it took no fire damage."""
        pooled = self.pooled.pop(unit, 0)
        if pooled <= 0:
            return 0
        return max(MIN_DAMAGE, pooled * BURN_PERCENT // 100 - max(0, magical_defense))
