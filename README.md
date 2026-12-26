# Competitive RPG Party

A terminal dungeon crawler where up to **4 rival parties** (up to 2 human,
the rest AI) each control **4 heroes** and compete for the top of the
leaderboard. Combat is automatic — **preparation is the game**: stats,
gear, party composition, and which dungeon to dive into.

Python 3.6+, standard library only.

## The rebuild (play this one)

Run `play.py`: right-click it in PyCharm and pick Run, or `python play.py`.
1 to 4 players each make a party of 4, and AI rivals fill the empty seats.
Everyone preps and takes turns in the dungeon. The
first to 10 Demon Lord's Tokens wins. The rules live in `rpg/` and are written
down in `DESIGN_NOTES.md`. Not in yet: saving.

Each screen replaces the last one. In long lists, `n` and `p` turn the page.
Points are typed in one line, like `STR 40 VIT 60`.

Everything below describes the **old prototype** (`main.py`, `game/`).

## Running

- **PyCharm:** open the folder, right-click `main.py` → Run.
- **Terminal:** `python main.py`
- **Tests:** `python -m unittest discover tests`

Set `NO_COLOR=1` to turn off coloured output.

## Core loop

1. Each round, every party takes one turn in order.
2. On its turn a party preps in town: equip gear, spend stat points, buy
   and sell in the **shared shop**, where stock bought by one party is gone
   for everyone.
3. It picks a dungeon from the **shared map** and crawls floor after floor in
   auto-battle **until it wipes**, then respawns in town. Loot, gold and XP
   from the crawl are kept.
4. Every dungeon has a shared depth record. Beating it gives bonus renown.
5. After the last round, the party with the most **renown** wins.

## Project layout

| File | Purpose |
|---|---|
| `main.py` | Entry point: main menu, new game setup, load |
| `game/config.py` | **All tunable numbers** (balance starts here) |
| `game/stats.py` | Primary → derived stat formulas, modifiers, caps |
| `game/items.py` | Slots, rarities, base items, affixes, item generation |
| `game/hero.py` | Hero classes, levelling, equipment |
| `game/party.py` | Party of 4 heroes, gold, stash, renown |
| `game/monsters.py` | Monster templates and difficulty scaling |
| `game/combat.py` | Auto-battle engine and class actions |
| `game/dungeon.py` | Shared dungeon list, records, crawl loop |
| `game/shop.py` | Shared town shop |
| `game/ai.py` | AI party logic (also powers the auto-equip / auto-spend buttons) |
| `game/town.py` | Human prep menus |
| `game/leaderboard.py` | Ranking and record display |
| `game/save.py` | JSON save/load (`saves/<name>.json`) |
| `game/game.py` | `GameState` and the turn loop |

## Saving

The whole game state, RNG included, is one JSON file in `saves/`. The game
autosaves at the start of every turn, and you can also save from the town
menu. Loading a save continues exactly where you left off.
