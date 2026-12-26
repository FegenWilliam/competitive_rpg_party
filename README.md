# Competitive RPG Party

A race between **4 parties of 4 characters**, played in text on one computer.
1 to 4 players each run a party, and AI rivals fill the empty seats. Battles
play themselves: **preparation is the game**.

Python 3.6+, standard library only.

## Playing

- **PyCharm:** open the folder, right-click `play.py` → Run.
- **Terminal:** `python play.py`

Each screen replaces the last one. Type a number and press Enter; `0` goes
back. In long lists, `n` and `p` turn the page. Points are typed in one line,
like `STR 40 VIT 60`. Set `NO_COLOR=1` to turn off colours.

The race saves itself at every turn screen and after every run, one file per
race in `saves/`. Pick "Continue" at the start to go on. Quit during a run and
you're back at the start of that turn. A race that's won is removed.

**Claude as a player:** in a new race with 2 or more players, pick "Claude, through the
claude_player folder" for player 2-4. Give Claude only the `claude_player` folder and
tell it: "Read GUIDE.md and make your party." After that, say "your turn" whenever the
game waits for it. Its battle log is `log.txt` in the same folder. Ctrl+C while waiting
lets someone take over its party.

**Playtest log:** everything that happens in a race is written to
`logs/<race>.jsonl`: every choice, run, fight and error. Type `!` and anything at
any question (`!this boss is too hard`) to add a comment. Send that one file along
with feedback.

## How it works

1. **Make a party.** Each character gets a name, a beginner class, a weapon and
   100 points to spend. The party also gets 2 Bundles with gear it can wear.
2. **Prep.** Spend points, open Bundles, change gear, craft, rank up classes,
   pick strategies, and set the item filter and Floor Trials.
3. **Enter the dungeon.** 100 floors, each with 4 battles and a boss. The run
   ends when the party wipes or clears floor 100. What it earned is kept
   either way.
4. **Everyone gets one run per round.** Then it starts over, a bit stronger.

**Winning:** clearing floor 100 gives a Demon Lord's Token, or more with
enough Floor Trials. First to **10 tokens** wins, checked when a round ends. The
most tokens wins, and a tie plays another round.

**Floor Trials** make the rest of the run harder for better rewards. They are
picked by the settings made before the run, and are on from the start.

## The code

| Where | What |
|---|---|
| `play.py` | Starts the game |
| `rpg/` | The game: rules, battles, items, menus, AI rivals |
| `tests/` | Tests: `python -m unittest discover tests` |
| `DESIGN_NOTES.md` | Every rule and number, and what each file in `rpg/` does |
