"""The weekly summary the owner gets as a Discord DM: what was automated this
week, and what needs a human. Nothing else is sent in between, except for the
items that need a decision (see notify). A week where nothing needs the owner sends
nothing when quiet_if_empty is set.

    python3 -m raye_site.weekly --db site.db --conf team-discord.json           # print it
    python3 -m raye_site.weekly --db site.db --conf team-discord.json --send    # DM the owner

The owner's Discord id is "owner_discord_id" in team-discord.json."""

import json
import logging
import sqlite3
import time
from contextlib import closing

log = logging.getLogger(__name__)

DAY = 86400
WEEK = 7 * DAY
KEY = "weekly_dm_at"


def _count(conn, sql, args=()):
    try:
        return conn.execute(sql, args).fetchone()[0] or 0
    except sqlite3.Error:
        return 0


def summary(db_path, now=None):
    now = now or time.time()
    since = now - WEEK
    conn = sqlite3.connect(db_path, timeout=15)
    with closing(conn):
        n = lambda sql, *a: _count(conn, sql, a)          # noqa: E731
        automated = {
            "new_members": n("SELECT COUNT(*) FROM members WHERE joined_at > ?", since),
            "kits": n("SELECT COUNT(*) FROM kits_sent WHERE at > ? AND how IN"
                      " ('accept', 'promotion')", since),
            "tasks_proposed": n("SELECT COUNT(*) FROM proposals WHERE created_at > ?", since),
            "auto_tasks": n("SELECT COUNT(*) FROM proposals WHERE decided_by = 'auto' AND"
                            " decided_at > ?", since),
            "tasks_done": n("SELECT COUNT(*) FROM tasks WHERE done_at > ?", since),
            "verifications": n("SELECT COUNT(DISTINCT app_id) FROM app_checks WHERE at > ?", since),
            "ownership_confirmed": n("SELECT COUNT(*) FROM app_challenges WHERE state = 'verified'"
                                     " AND checked_at > ?", since),
        }
        needs = {
            "proposals": n("SELECT COUNT(*) FROM proposals WHERE state = 'proposed'"),
            "applications": n("SELECT COUNT(*) FROM applications WHERE status = 'pending' AND"
                              " COALESCE(moderation, 'clear') NOT IN ('checking', 'blocked')"),
            "proofs": n("SELECT COUNT(*) FROM task_proofs WHERE outcome = 'review'"),
            "expired_challenges": n("SELECT COUNT(*) FROM app_challenges c JOIN applications a ON"
                                    " a.id = c.app_id WHERE c.state = 'expired' AND"
                                    " a.status = 'pending'"),
        }
    return {"at": now, "automated": automated, "needs_you": needs}


def text(s):
    a, need = s["automated"], s["needs_you"]
    lines = ["Raye Team: your weekly summary.", ""]
    lines.append("Automated this week: %d new member(s), %d onboarding kit(s) sent, %d task(s) "
                 "proposed (%d accepted automatically), %d task(s) done, %d application(s) "
                 "checked, %d ownership proof(s) confirmed." % (
                     a["new_members"], a["kits"], a["tasks_proposed"], a["auto_tasks"],
                     a["tasks_done"], a["verifications"], a["ownership_confirmed"]))
    asks = []
    if need["proposals"]:
        asks.append("%d proposed task(s) to accept, edit or reject" % need["proposals"])
    if need["applications"]:
        asks.append("%d application(s) waiting for a person" % need["applications"])
    if need["proofs"]:
        asks.append("%d task proof(s) to review" % need["proofs"])
    if need["expired_challenges"]:
        asks.append("%d application(s) whose ownership proof expired" % need["expired_challenges"])
    lines.append("")
    if asks:
        lines.append("What needs you: " + "; ".join(asks) + ". Everything is in the staff panel.")
    else:
        lines.append("Nothing needs you this week.")
    return "\n".join(lines)


def send(db_path, discord, owner_id, clock=time.time, quiet_if_empty=False):
    """DM the owner, at most once a week. True when a message went out."""
    now = clock()
    with closing(sqlite3.connect(db_path, timeout=15)) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS team_settings (key TEXT PRIMARY KEY,"
                     " value TEXT NOT NULL)")
        row = conn.execute("SELECT value FROM team_settings WHERE key = ?", (KEY,)).fetchone()
        if row and now - float(row[0]) < WEEK - 3600:
            return False
        s = summary(db_path, now)
        if quiet_if_empty and not any(s["needs_you"].values()):
            return False
        if not discord.dm(owner_id, text(s)):
            return False
        with conn:
            conn.execute("INSERT OR REPLACE INTO team_settings VALUES (?, ?)", (KEY, str(now)))
    return True


def main(argv=None):
    import argparse
    from .grants import TOKEN_FILE, Discord
    p = argparse.ArgumentParser(description="The owner's weekly summary.")
    p.add_argument("--db", default="/var/lib/raye-site/site.db")
    p.add_argument("--conf", default="/etc/raye-site/team-discord.json")
    p.add_argument("--send", action="store_true", help="DM the owner (default: print it)")
    p.add_argument("--quiet-if-empty", action="store_true")
    args = p.parse_args(argv)
    if not args.send:
        print(text(summary(args.db)))
        return 0
    with open(args.conf, encoding="utf-8") as f:
        conf = json.load(f)
    with open(TOKEN_FILE, encoding="utf-8") as f:
        token = f.read().strip()
    owner = conf.get("owner_discord_id")
    if not owner:
        raise SystemExit("owner_discord_id is not in %s" % args.conf)
    sent = send(args.db, Discord(token, conf["guild"]), str(owner), quiet_if_empty=args.quiet_if_empty)
    log.info("weekly summary %s", "sent" if sent else "not sent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
