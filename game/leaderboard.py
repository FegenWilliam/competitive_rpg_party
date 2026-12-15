"""Leaderboard: parties ranked by renown."""

from .ui import c, subheader


def ranked(parties):
    return sorted(parties, key=lambda p: (p.renown, p.record["deepest"]), reverse=True)


def show_leaderboard(parties):
    subheader("Leaderboard")
    print("  {:<4}{:<22}{:>8}{:>9}{:>7}{:>8}{:>8}{:>7}".format(
        "#", "Party", "Renown", "Deepest", "Kills", "Bosses", "Gold", "Gear"))
    for i, p in enumerate(ranked(parties), 1):
        r = p.record
        name = p.name + ("" if p.is_human else " (AI)")
        row = "  {:<4}{:<22}{:>8}{:>9}{:>7}{:>8}{:>8}{:>7}".format(
            i, name[:21], p.renown, r["deepest"], r["kills"], r["bosses"],
            p.gold, p.gear_score())
        print(c(row, p.color))


def show_dungeon_records(dungeons):
    subheader("Dungeon Records (shared map)")
    for d in dungeons:
        holder = d.record_holder or "-"
        print("  T{} {:<16} start diff {:>2}  record: floor {:>2} by {}".format(
            d.tier, d.name, d.start_difficulty, d.record_depth, holder))
