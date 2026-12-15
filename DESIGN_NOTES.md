# Design Notes

The rebuild lives in `rpg/`. The old prototype in `game/` and `main.py` is
kept only as reference.

## Open rabbit holes (not designed yet)

### Enhancement
- Gear can be enhanced. The name shows how many times: `Bone Spear+2` has
  been enhanced twice.
- It's the way to improve gear **and** to add mods (fill modifier slots).
- Example: `Bone Spear+2` in `rpg/catalog.py` (its +2 Extra Attack mod).
- To decide: cost, what each enhancement step changes (ATK? stats?), how
  mods are chosen, max level, failure chance (if any).
- Right now "+2" is just part of the item name; there's no enhancement
  level field yet.

### Others
- **Modifiers**: which mods exist, value ranges, how they roll.
- **Skills**: Bolt, staff innate skills, tome unique skills, Heavy Hitter
  multiplier per skill, MP costs.
- **Classes**: planned, built on top of the base.
- **Combat**: turn order, party initiative check, movement rules, enemy
  movement, crits (crit damage base is 0; crits mostly matter through
  weapon synergies), damage types (e.g. fire from quiver arrows).
- **Tomes**: first example tome still to come.
- **Exp curve**: placeholder `100 x level`.
- **Loot**: Rare Special gear only drops as rare loot; Unique items have
  no duplicates (`UniqueRegistry`).
