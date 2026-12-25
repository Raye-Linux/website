"""Points taken by mistake: give the joke warnings of 18 December back, and
list every other automatic loss for the owner.

    python3 -m raye_site.score_review refund           shows what would be given back
    python3 -m raye_site.score_review refund --apply   gives it back
    python3 -m raye_site.score_review losses           every automatic loss since 1 December

Without --apply the database is opened read only. The amounts are what the
database says at that moment. A second run finds nothing left to give.

A warning is a joke here when the person warned themselves, when it is against
the owner, or when staff warned staff between FROM and TO. Anything else
(another kind of sanction, somebody outside the staff) is listed and left alone."""

import argparse
import calendar
import json
import sqlite3
import sys
import time
from contextlib import closing

from . import sanctions as sc

REASON = "Joke warnings of 18 December given back"
SOURCE = "sanction-refund:20261218:"
FROM, TO = "2026-12-18T23:00", "2026-12-20T00:00"
LOSSES_SINCE = "2026-12-01T00:00"


def stamp(text):
    return calendar.timegm(time.strptime(text, "%Y-%m-%dT%H:%M"))


def day(at):
    return time.strftime("%Y-%m-%d %H:%M", time.gmtime(at))


def connect(path, write=False):
    conn = sqlite3.connect("file:%s?mode=%s" % (path, "rw" if write else "ro"), uri=True, timeout=30,
                           isolation_level=None)
    conn.row_factory = sqlite3.Row
    return conn


def _states(conn):
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'sanction_state'").fetchone():
        return {}
    return dict(conn.execute("SELECT id, state FROM sanction_state").fetchall())


def is_joke(s, staff, start, end):
    if s["kind"] != "warn":
        return False
    return sc.never_counts(s) or (start <= s["at"] < end and s["user"] in staff and s["moderator"] in staff)


def plan(conn, items, start, end):
    """({member: {"give", "jokes", "score", "frozen"}}, [sanctions left alone that cost points])"""
    people = {r["discord_id"]: r for r in conn.execute("SELECT * FROM members WHERE discord_id IS NOT NULL")}
    staff = {i for i, r in people.items() if sc.is_staff(r["roles"])} | {sc.OWNER_DISCORD_ID}
    states, give, left = _states(conn), {}, []
    for s in items:
        who = people.get(s["user"])
        if who is None or states.get(s["id"]) in ("dismissed", "returned", "removed"):
            continue
        points = sc.taken(conn, s["id"])[1]
        if not is_joke(s, staff, start, end):
            if points:
                left.append(dict(s, discord=who["discord"], points=points))
            continue
        row = give.setdefault(who["discord"], {"give": 0, "jokes": [], "score": who["score"],
                                               "frozen": bool(who["frozen"])})
        row["give"] += points
        row["jokes"].append(dict(s, points=points))
    for name, row in give.items():
        row["hold"] = _why_hold(conn, name, row) if row["give"] else ""
    return give, left


def _why_hold(conn, name, row):
    """The events do not say what really left a frozen score, or one that reached 0."""
    if row["frozen"]:
        return "the score is frozen"
    ids, score = {s["id"] for s in row["jokes"] if s["points"]}, row["score"]
    for source, points in conn.execute("SELECT source, points FROM member_events WHERE discord = ?"
                                       " ORDER BY id DESC", (name,)):
        if (source or "").startswith("sanction:") and source[9:].rsplit("#", 1)[0] in ids and score <= 0:
            return "the score reached 0"
        score -= points
    return ""


def refund(conn, items, start, end, now, by="owner", include=()):
    """Give it back in one transaction, except to those on hold and not in include.
    Returns the same as plan()."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        for statement in sc.SCHEMA.split(";"):
            conn.execute(statement)
        give, left = plan(conn, items, start, end)
        for name, row in give.items():
            if row["hold"] and name not in include:
                continue
            row["hold"] = ""
            for s in row["jokes"]:
                state = "returned" if s["points"] else "dismissed"
                conn.execute("INSERT INTO sanction_state (id, discord, moderator, kind, reason, at, state,"
                             " decided_by, decided_at) VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT (id) DO UPDATE"
                             " SET state = excluded.state, decided_by = excluded.decided_by,"
                             " decided_at = excluded.decided_at",
                             (s["id"], name, s["moderator"], s["kind"], s["reason"], s["at"], state, by, now))
            if not row["give"]:
                continue
            n = conn.execute("SELECT COUNT(*) FROM member_events WHERE discord = ? AND substr(source, 1, ?) = ?",
                             (name, len(SOURCE), SOURCE)).fetchone()[0]
            conn.execute("INSERT INTO member_events (discord, at, points, reason, by, red, source)"
                         " VALUES (?,?,?,?,?,0,?)",
                         (name, now, row["give"], REASON, by, SOURCE + name + ("#%d" % (n + 1) if n else "")))
            conn.execute("UPDATE members SET score = score + ? WHERE discord = ?", (row["give"], name))
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return give, left


# ---- the other automatic losses ------------------------------------------------------

def _had_proof(conn, event):
    """A proof was sent for this task before the points went."""
    task = event["source"].split(":")[1]
    row = conn.execute("SELECT outcome FROM task_proofs WHERE task_id = ? AND discord = ? AND at < ?"
                       " AND outcome IN ('review', 'accepting', 'approved')", (task, event["discord"], event["at"])).fetchone()
    return "a proof was already sent (%s)" % row[0] if row else ""


def _bad_fake(conn, event):
    row = conn.execute("SELECT outcome, evidence FROM task_proofs WHERE id = ?",
                       (event["source"].split(":")[1],)).fetchone()
    if row is None:
        return "the proof is gone"
    if row["outcome"] == "undone":
        return "already given back"
    note = json.loads(row["evidence"] or "{}").get("note", "")
    return "only the GitHub name differs: " + note if "it is the work of" in note else ""


def _was_active(conn, event):
    """Something in the seven days before says the person was there."""
    m = conn.execute("SELECT * FROM members WHERE discord = ?", (event["discord"],)).fetchone()
    if m is None:
        return ""
    if m["discord_id"] == sc.OWNER_DISCORD_ID or {"site:admin", "site:team"} & set(json.loads(m["roles"])):
        return "the owner, an admin or the team never lose points this way"
    week = event["at"] - 7 * 86400
    if conn.execute("SELECT 1 FROM member_events WHERE discord = ? AND at > ? AND at < ? AND points > 0",
                    (m["discord"], week, event["at"])).fetchone():
        return "earned points in the week before"
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'discord_activity'").fetchone():
        row = conn.execute("SELECT MAX(messages) FROM discord_activity WHERE discord_id = ? AND day >= ? AND day < ?",
                           (m["discord_id"], day(week)[:10], day(event["at"])[:10])).fetchone()
        if (row[0] or 0) >= 10:
            return "%d Discord messages in one day of the week before" % row[0]
    return ""


def _revert_too_big(conn, event):
    ref = event["source"][len("gh-revert:"):].rsplit(":", 1)[0]
    pr, review = "gh-pr:" + ref, "gh-review:%s:" % ref
    given = conn.execute("SELECT COALESCE(SUM(points), 0) FROM member_events WHERE discord = ? AND (source = ?"
                         " OR substr(source, 1, ?) = ? OR substr(source, 1, ?) = ?)",
                         (event["discord"], pr, len(pr) + 1, pr + "~", len(review), review)).fetchone()[0]
    return "took %d, the pull request had given %d" % (-event["points"], given) if -event["points"] > given else ""


CHECKS = (("task-late:", "late task", _had_proof), ("task-fake:", "fake proof", _bad_fake),
          ("inactive:", "inactivity", _was_active), ("gh-revert:", "revert", _revert_too_big),
          ("sanction:", "sanction", None), ("red:", "red flag", None))


def losses(conn, since):
    """[{at, discord, points, what, reason, doubt}]: automatic losses, a doubt when it looks wrong."""
    states, out = _states(conn), []
    for e in conn.execute("SELECT * FROM member_events WHERE points < 0 AND source IS NOT NULL"
                          " AND at >= ? ORDER BY at, id", (since,)).fetchall():
        what, check = next(((w, c) for head, w, c in CHECKS if e["source"].startswith(head)), ("other", None))
        doubt = check(conn, e) if check else ""
        if what == "sanction":
            state = states.get(e["source"][len("sanction:"):].rsplit("#", 1)[0], "")
            doubt = "already given back" if state in ("returned", "removed") else ""
        out.append({"at": e["at"], "discord": e["discord"], "points": e["points"], "what": what,
                    "reason": e["reason"], "doubt": doubt})
    return out


def _print_refund(give, left, applied):
    for name, row in sorted(give.items()):
        paid = [s for s in row["jokes"] if s["points"]]
        print("%s: %+d points (%d warnings that cost points, %d stopped before), score %d -> %d%s" % (
            name, row["give"], len(paid), len(row["jokes"]) - len(paid), row["score"], row["score"] + row["give"],
            "  NOT GIVEN BACK, LOOK FIRST: %s (then --include %s)" % (row["hold"], name) if row["hold"] else ""))
        for s in row["jokes"]:
            print("    %s  -%d  %s" % (day(s["at"]), s["points"], s["reason"]))
    print("\nLeft alone (real, or not covered by the rule):")
    for s in left:
        print("    %s  %s  %s  -%d  %s" % (day(s["at"]), s["discord"], s["kind"], s["points"], s["reason"]))
    print("\n%s: %d points to %d people" % ("GIVEN BACK" if applied else "dry run, nothing changed",
                                            sum(r["give"] for r in give.values() if not r["hold"]),
                                            sum(1 for r in give.values() if r["give"] and not r["hold"])))


def main(argv=None):
    p = argparse.ArgumentParser(prog="raye_site.score_review", description=__doc__.split("\n")[0])
    p.add_argument("what", choices=("refund", "losses"))
    p.add_argument("--db", default="/var/lib/raye-site/site.db")
    p.add_argument("--file", default=sc.SANCTIONS_FILE)
    p.add_argument("--from", dest="start", default=FROM, help="UTC, like " + FROM)
    p.add_argument("--to", dest="end", default=TO)
    p.add_argument("--since", default=LOSSES_SINCE)
    p.add_argument("--apply", action="store_true", help="really give the points back")
    p.add_argument("--include", action="append", default=[], metavar="MEMBER",
                   help="give back to this member even though the line says to look first")
    args = p.parse_args(argv)
    if args.what == "losses":
        with closing(connect(args.db)) as conn:
            rows = losses(conn, stamp(args.since))
        for r in rows:
            print("%s  %-22s %+3d  %-10s %s%s" % (day(r["at"]), r["discord"], r["points"], r["what"], r["reason"],
                                                 "  <- LOOK: " + r["doubt"] if r["doubt"] else ""))
        print("%d automatic losses, %d to look at" % (len(rows), sum(1 for r in rows if r["doubt"])))
        return 0
    items = sc.read(args.file)
    if not items:
        print("no sanctions in " + args.file, file=sys.stderr)
        return 1
    with closing(connect(args.db, args.apply)) as conn:
        window = (stamp(args.start), stamp(args.end))
        give, left = refund(conn, items, *window, time.time(), include=args.include) if args.apply else plan(conn, items, *window)
    _print_refund(give, left, args.apply)
    return 0


if __name__ == "__main__":
    sys.exit(main())
