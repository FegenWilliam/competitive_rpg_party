"""Terminal helpers: colours, menus, prompts. Plain input()/print() so it
works in the PyCharm run console."""

import os
import re
import sys
import time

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


PAGE = 15          # lines of a long list shown at once
WIDTH = 100        # short options share lines up to this wide
listener = None    # playlog.PlayLog: hears every key, note and !comment
_notes = []        # what happened since the last screen, shown again on the next


def can_clear():
    """A real terminal. PyCharm's Run window isn't one: there the old screen
    is pushed out of view with empty lines instead."""
    return sys.stdout.isatty() or "PYCHARM_HOSTED" in os.environ


def clear():
    """A new screen: the old one goes, what just happened stays on top. Where
    the screen can't be cleared, everything simply stays above."""
    if can_clear():
        if sys.stdout.isatty():
            os.system("cls" if os.name == "nt" else "clear")
        else:
            print("\n" * 50)
        for text in _notes:
            print(text)
    del _notes[:]


def note(text):
    """Say what happened. Survives the next clear()."""
    print(text)
    _notes.append(text)
    if listener is not None:
        listener.note(text)


def width(text):
    """Characters shown, colours not counted."""
    return len(re.sub("\033\\[[0-9;]*m", "", str(text)))


def _fit(rows):
    """(width of a column, how many fit side by side)"""
    wide = max([width(r) for r in rows] or [0]) + 3
    return wide, max(1, WIDTH // wide)


def columns(rows):
    """Short rows side by side, reading down. Long rows: one per line."""
    if not rows:
        return []
    wide, across = _fit(rows)
    down = -(-len(rows) // across)
    lines = []
    for i in range(down):
        parts = rows[i::down]
        lines.append("".join(p + " " * (wide - width(p)) for p in parts[:-1]) + parts[-1])
    return lines


def header(title):
    line = "=" * max(40, len(title) + 4)
    print()
    print(c(line, "cyan"))
    print(c("  " + title, "bold"))
    print(c(line, "cyan"))


def subheader(title):
    print()
    print(c("-- {} --".format(title), "yellow"))


def _input(prompt):
    try:
        return input(prompt)
    except EOFError:
        print()
        sys.exit(0)


def _read(prompt):
    """What's typed. "!too hard" at any question is a comment for the
    playtest log, not an answer."""
    while True:
        asked = time.time()
        answer = _input(prompt)
        if listener is None:
            return answer
        if not answer.strip().startswith("!"):
            listener.key(prompt, answer, time.time() - asked)
            return answer
        listener.comment(answer.strip()[1:].strip())
        print(c("  Noted in the playtest log.", "green"))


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


def _pages(options):
    """The options, numbered, as pages of lines."""
    rows = ["  {:>2}. {}".format(i, opt) for i, opt in enumerate(options, 1)]
    per = PAGE * _fit(rows)[1]
    return [columns(rows[at:at + per]) for at in range(0, len(rows), per)] or [[]]


def _ask(options, prompt, understand, extra=()):
    """Show numbered options, a page at a time when there are many, until
    understand(what was typed) gives an answer (None: not understood)."""
    lists = _pages(options)
    page, pages = 0, len(lists)
    show = True
    while True:
        if show:
            for line in lists[page] + list(extra):
                print(line)
        show = False
        hint = " [page {} of {}: n = next, p = back]".format(page + 1, pages) if pages > 1 else ""
        raw = _read("{}{}: ".format(prompt, hint)).strip().lower()
        if pages > 1 and raw in ("n", "p"):
            page = (page + (1 if raw == "n" else -1)) % pages
            show = True
            continue
        answer = understand(raw)
        if answer is not None:
            return answer


def pick_many(prompt, options):
    """Several at once: "1 3 5-8" or "all". Returns 0-based indexes in order;
    [] for nothing."""
    def understand(raw):
        if not raw:
            return []
        if raw == "all":
            return list(range(len(options)))
        try:
            chosen = set()
            for part in raw.replace(",", " ").split():
                low, _, high = part.partition("-")
                chosen.update(range(int(low), int(high or low) + 1))
        except ValueError:
            print(c("Enter numbers.", "red"))
            return None
        if chosen and min(chosen) >= 1 and max(chosen) <= len(options):
            return [n - 1 for n in sorted(chosen)]
        print(c("Out of range.", "red"))
        return None
    return _ask(options, "{} (e.g. 1 3 5-8, or all; Enter = none)".format(prompt), understand)


def show_list(rows):
    """Rows to read, a page at a time."""
    for at in range(0, len(rows), PAGE):
        for line in rows[at:at + PAGE]:
            print(line)
        pause("Press Enter for more..." if at + PAGE < len(rows) else "Press Enter to continue...")


def menu(title, options, back_label="Back"):
    """Show a numbered menu. Returns the 0-based index chosen, or None for
    back/cancel (option 0). Pass back_label=None to hide the back option."""
    if title:
        subheader(title)
    lo = 0 if back_label else 1
    if not options and not back_label:
        return None

    def understand(raw):
        try:
            value = int(raw)
        except ValueError:
            print(c("Enter a number.", "red"))
            return None
        if lo <= value <= len(options):
            return value
        print(c("Out of range.", "red"))
        return None
    choice = _ask(options, "Choose ({}-{})".format(lo, len(options)), understand,
                  ["   0. {}".format(back_label)] if back_label else [])
    return None if choice == 0 else choice - 1
