"""Send orders to the game and print its answer.

    python3 send.py <<'E'
    open all
    gear Bob
    E

Without orders (python3 send.py < /dev/null) it prints the last answer.
"""
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
GAME, ORDERS = os.path.join(HERE, "game.txt"), os.path.join(HERE, "orders.txt")
WAIT = 30              # seconds


def read():
    try:
        with open(GAME, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return "[0] The game hasn't started a race with you yet."


def number(text):
    found = re.match(r"\[(\d+)\]", text)
    return int(found.group(1)) if found else 0


orders = sys.stdin.read().strip()
before = read()
if not orders:
    print(before)
elif " WAIT" in before.split("\n")[0]:
    print("Not sent: it isn't your turn. End your message; you'll be told.")
else:
    with open(ORDERS + ".tmp", "w", encoding="utf-8") as f:
        f.write(orders + "\n")
    try:
        os.replace(ORDERS + ".tmp", ORDERS)
    except OSError:                  # some shared folders can't rename
        with open(ORDERS, "w", encoding="utf-8") as f:
            f.write(orders + "\n")
    for _ in range(WAIT * 5):
        time.sleep(0.2)
        now = read()
        if number(now) > number(before):
            print(now)
            break
    else:
        print("No answer yet: is the game open on the player's screen? "
              "The orders are waiting; look again with: python3 send.py < /dev/null")
