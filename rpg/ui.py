"""Terminal helpers: colours, menus, prompts. Plain input()/print() so it
works in the PyCharm run console."""

import os
import sys

COLORS = {
    "reset": "\033[0m",
    "bold": "\033[1m",
    "dim": "\033[2m",
    "red": "\033[31m",
    "green": "\033[32m",
    "yellow": "\033[33m",
    "blue": "\033[34m",
    "magenta": "\033[35m",
    "cyan": "\033[36m",
    "white": "\033[37m",
    "orange": "\033[38;5;208m",
}

USE_COLOR = os.environ.get("NO_COLOR") is None


def c(text, color):
    """Wrap text in an ANSI colour (no-op when NO_COLOR is set)."""
    if not USE_COLOR or not color:
        return str(text)
    return "{}{}{}".format(COLORS.get(color, ""), text, COLORS["reset"])


def header(title):
    line = "=" * max(40, len(title) + 4)
    print()
    print(c(line, "cyan"))
    print(c("  " + title, "bold"))
    print(c(line, "cyan"))


def subheader(title):
    print()
    print(c("-- {} --".format(title), "yellow"))


def _read(prompt):
    try:
        return input(prompt)
    except EOFError:
        print()
        sys.exit(0)


def pause(msg="Press Enter to continue..."):
    _read(c(msg, "dim"))


def prompt_text(prompt, default=""):
    suffix = " [{}]".format(default) if default else ""
    value = _read("{}{}: ".format(prompt, suffix)).strip()
    return value or default


def prompt_int(prompt, lo, hi, default=None):
    while True:
        suffix = " [{}]".format(default) if default is not None else ""
        raw = _read("{} ({}-{}){}: ".format(prompt, lo, hi, suffix)).strip()
        if not raw and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print(c("Enter a number.", "red"))
            continue
        if lo <= value <= hi:
            return value
        print(c("Out of range.", "red"))


def confirm(prompt, default=True):
    hint = "Y/n" if default else "y/N"
    raw = _read("{} [{}]: ".format(prompt, hint)).strip().lower()
    if not raw:
        return default
    return raw.startswith("y")


def pick_many(prompt, count):
    """Several numbers at once: "1 3 5-8" or "all". Returns 0-based indexes
    in order; [] for nothing."""
    while True:
        raw = _read("{} (e.g. 1 3 5-8, or all; Enter = none): ".format(prompt)).strip().lower()
        if not raw:
            return []
        if raw == "all":
            return list(range(count))
        try:
            chosen = set()
            for part in raw.replace(",", " ").split():
                low, _, high = part.partition("-")
                chosen.update(range(int(low), int(high or low) + 1))
        except ValueError:
            print(c("Enter numbers.", "red"))
            continue
        if chosen and min(chosen) >= 1 and max(chosen) <= count:
            return [n - 1 for n in sorted(chosen)]
        print(c("Out of range.", "red"))


def menu(title, options, back_label="Back"):
    """Show a numbered menu. Returns the 0-based index chosen, or None for
    back/cancel (option 0). Pass back_label=None to hide the back option."""
    if title:
        subheader(title)
    for i, opt in enumerate(options, 1):
        print("  {:>2}. {}".format(i, opt))
    lo = 1
    if back_label:
        print("   0. {}".format(back_label))
        lo = 0
    if not options and not back_label:
        return None
    choice = prompt_int("Choose", lo, len(options))
    return None if choice == 0 else choice - 1
