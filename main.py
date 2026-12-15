"""Competitive RPG Party - entry point. Run this file (e.g. in PyCharm).

Requires Python 3.6+, standard library only.
"""

import random

from game import config
from game.ai import AI_STYLES
from game.game import new_game, play
from game.hero import CLASS_NAMES, DEFAULT_COMP, HERO_CLASSES
from game.party import AI, HUMAN, PARTY_COLORS, create_party
from game.save import list_saves, load_game
from game.ui import c, header, menu, prompt_int, prompt_text, subheader, confirm

AI_NAMES = ["Iron Wolves", "Crimson Pact", "Gilded Ravens", "Ashen Order"]


def pick_classes():
    print("Pick {} classes (duplicates allowed).".format(config.PARTY_SIZE))
    for name in CLASS_NAMES:
        print("  {:<8} {}".format(name, c(HERO_CLASSES[name]["desc"], "dim")))
    if confirm("Use the default party ({})?".format(", ".join(DEFAULT_COMP))):
        return list(DEFAULT_COMP)
    classes = []
    for i in range(config.PARTY_SIZE):
        idx = menu("Hero {}".format(i + 1), CLASS_NAMES, back_label=None)
        classes.append(CLASS_NAMES[idx])
    return classes


def setup_new_game():
    header("New Game")
    total = prompt_int("Number of parties", config.MIN_PARTIES, config.MAX_PARTIES, 4)
    humans = prompt_int("Human-controlled parties", 0, min(config.MAX_HUMAN_PARTIES, total), 1)
    rounds = prompt_int("Rounds", 1, 100, config.DEFAULT_ROUNDS)
    seed_text = prompt_text("Random seed (blank = random)")
    seed = int(seed_text) if seed_text.isdigit() else None
    rng = random.Random(seed)

    parties = []
    for i in range(humans):
        subheader("Player {}".format(i + 1))
        name = prompt_text("Party name", "Player {}".format(i + 1))
        parties.append(create_party(rng, name, HUMAN, pick_classes(), PARTY_COLORS[i]))
    styles = list(AI_STYLES.keys())
    for i in range(total - humans):
        classes = [rng.choice(CLASS_NAMES) for _ in range(config.PARTY_SIZE)]
        parties.append(create_party(rng, AI_NAMES[i], AI, classes,
                                    PARTY_COLORS[humans + i], ai_style=rng.choice(styles)))

    save_name = prompt_text("Save name", "game")
    # new_game reseeds its own RNG from this one so a fixed seed replays exactly.
    return new_game(parties, rounds, save_name, seed=rng.getrandbits(64))


def load_menu():
    saves = list_saves()
    if not saves:
        print("No saves found.")
        return None
    idx = menu("Load which save?", saves)
    if idx is None:
        return None
    try:
        return load_game(saves[idx])
    except (ValueError, KeyError, IOError) as e:
        print(c("Could not load save: {}".format(e), "red"))
        return None


def main():
    while True:
        header("COMPETITIVE RPG PARTY")
        choice = menu(None, ["New game", "Load game"], back_label="Quit")
        if choice is None:
            return
        state = setup_new_game() if choice == 0 else load_menu()
        if state is not None:
            play(state)


if __name__ == "__main__":
    main()
