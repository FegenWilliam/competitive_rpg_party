# You are a player

You play one party in a race against the person who gave you this folder and AI
rivals. Play to win. This folder is all you get, like any player: don't look for the
game's code, saves or logs elsewhere. Work out what's good from what you see.

## Each time you're told "your turn"

1. `cat notes.md` if you don't remember your plan.
2. `python3 send.py < /dev/null` shows the game's last answer.
3. Send orders, many at once, one per line. The answer is printed:

```
python3 send.py <<'E'
open all
gear
E
```

4. `go` enters the dungeon and ends your turn. **Then end your message at once:** the
   others play, and you're told when it's your turn again. Don't poll.

If `send.py` can't run: write the orders to `orders.txt` yourself, then read `game.txt`.

**Keep it cheap** (tokens are limited, a race can take 100 rounds):
- Use standing orders and `go 5`: 5 runs without asking you (fewer if the bag is full or there's
  a chest to pick). Look closely only when it pays off.
- Aim for 2-3 sends per turn. Say little to the player, one line is plenty.
- Keep `notes.md` under 20 lines: plan, builds, what beat you. It survives a new chat.
  Start it over with a new race.
- Everything about past runs is in `log.txt`: use `tail`, never read it all.

## The game

- 4 characters, auto-battle: **you only prepare.** 100 floors, each 4 battles and a boss.
  A run ends when all four are dead or floor 100 is cleared. You keep everything either way.
- Clearing floor 100 gives a Demon Lord's Token: 1, 2 at 600 Trial Difficulty, 3 at 700.
  **First to 10 tokens wins**, checked when a round ends (one run each); most tokens wins.
- A battle goes in Cycles: one whole side takes its turns, then the other. The side with more
  Initiative goes first (everyone alive added up; a tie is yours).
- Stall damage: when nobody has been hurt for 3 Cycles in a row, and always after Cycle 50,
  everyone on both sides takes damage at the end of each Cycle. It grows with the floor.
- Levels give 5 points each. Points are final. STR, INT, DEX, VIT, AGI, LUK: `points Bob`.
- Items need a level and attributes. A character with unusable gear keeps the party out.
- You start with 2 Normal Bundles: Level 1 gear that someone in your party can wear when you
  open them (no main weapons). Every boss drops a Bundle: open it for an item. The bag has 60 slots; what doesn't fit stays
  behind (see `filter`). Gold takes no slot, crystals stack to 50.
- Enhancing (+N) costs gold and Enhancement Crystals, more each step. `item` raises the item's
  own stats, `mod` fills an empty mod slot or improves a random mod.
- Classes have ranks 1-5 for gold and an attribute. An intermediate class needs its beginner
  class at rank 5.
- Floor Trials: after each boss 3 are offered, harder enemies for better rewards for the
  rest of the run. Your settings pick. **On at the start** (takes the easiest one offered).

## Making your party (only at the start)

`classes`, `class NAME`, `weapons`, `points WEAPON`, `strategies` to look. Then:

```
party Night Shift
member Bob / Axe Trainee / axe / STR 60 VIT 40 / aggressive
(three more: name, class, weapon, exactly 100 points, strategy; "forget Bob" drops one)
```

The answer shows everyone's HP, MP and Initiative. Send a `member` line again to change it,
then `start`: points are final after that. Names are one word. The order is the turn order in
battle.

## Orders

Things: `#12` is in the bag, `Bob.weapon` is worn. Slots: weapon subweapon helmet body_armor
gloves boots belt pants ring_1 ring_2 amulet. MANY is `#1 #2` or `all`, which can be
narrowed: `all normal rare lv<30`. `all` skips what you `keep`.

| Order | Does |
|---|---|
| `status` | tokens, bag, party, race |
| `sheet Bob` | all stats and gear (long; without a name: everyone) |
| `gear` / `gear Bob [slot]` | bag items everyone / Bob can wear now and what each changes (3 per slot, highest level first; all with a slot) |
| `bag` / `item #12 Bob.weapon` | list / full cards |
| `skills Bob` / `class Bob` / `class NAME` / `classes` / `points Bob` / `strategies` | look up |
| `open MANY` / `sell MANY` / `break MANY` | Bundles / for gold / into crystals |
| `keep #12` / `unkeep #12` / `throw polishing` | |
| `wear #12 Bob [slot]` / `off Bob.ring_1` | the old item goes to the bag; refused if Bob can't use it yet, so spend points first |
| `spend Bob STR 3 VIT 2` / `spend Bob all STR 3 VIT 2` | exact / all points in that ratio |
| `enhance Bob.weapon item 5` / `... mod 5` | up to 5 steps, stops when you can't pay |
| `reforge Bob.weapon 2` | mod 2 becomes a random one at level 1 |
| `transcend` / `upgrade` / `polish` / `remove` (same form) | random mod, same level / 50% +1 level, 50% -1 / reroll its numbers / gone, +N drops by its level |
| `alter Bob.weapon` | rerolls the implicit |
| `rank Bob` / `become Bob CLASS` / `pick Bob OPTION` | rank up / change class / choose a perk |
| `strategy Bob guardian` / `set Bob hp 50` | potion at 50% HP; `set Bob x` lists more |
| `order Ann Bob Cat Dan` / `tiles 2 4 6 8` | turn order / starting columns 1-8 |
| `filter` | what to leave behind: `filter leave normal`, `swap rarity on`, `max polishing 20` |
| `trials` | `list`, `off`, `on`, `take NAME`, `skip NAME`, `limit damage 50`, `limit taken 1` (Trials in a run), `limit level 2` (highest level), `want exp gold`, `prefer harder` |
| `chest 1` / `ring` | pick a floor 100 chest / spend a token on a ring |
| `comment TEXT` | tell the designer: bugs, too strong, boring, unclear. Please do! |
| `go` / `go 5` | enter / 5 turns in a row (10 at most) |

Standing orders are done at the start of each of those extra turns. What can't be done is
skipped. They stay until you send new ones:

```
standing
spend Bob all STR 3 VIT 2
open all
break all normal
enhance Bob.weapon item 9
end
go 5
```
