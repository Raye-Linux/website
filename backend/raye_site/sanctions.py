"""Trust Score points lost for rules really broken.

RivenBot writes the sanctions of the Raye Linux server that a person gave
(warn, timeout, kick, tempban, ban by a human moderator; never the bot's own auto-mod
or AI) to SANCTIONS_FILE. The grants worker reads it here:

    the owner, or a person sanctioning themselves    never counts
    a member of the staff                            waits for the owner in the panel
    the same kind for the same person within BURST   counts once
    everybody else in the team                       PENALTY points, once

A loss is written once and whole, with the date and the reason of the
sanction: nothing is kept for the following days. A frozen score does not
move: the sanction is read again once it is unfrozen. One taken back on Discord
(removed in the file) gives its points back. One that is only missing from
the file changes nothing: the file keeps 60 days. Only sanctions given after
START count."""

import json
import logging
import time
from contextlib import closing

from . import listing
from .config import OWNER_DISCORD_ID

log = logging.getLogger(__name__)

SANCTIONS_FILE = "/var/lib/raye-team-sanctions/sanctions.json"
PENALTY = {"warn": 2, "timeout": 4, "kick": 8, "tempban": 8, "ban": 15}
BURST = 600             # seconds
START = 1796860800      # 2026-12-10 00:00 UTC: nothing before is taken back
STAFF_ROLES = {"site:moderator", "site:admin", "site:team"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS sanction_state (
    id         TEXT PRIMARY KEY,
    discord    TEXT NOT NULL,
    moderator  TEXT NOT NULL,
    kind       TEXT NOT NULL,
    reason     TEXT NOT NULL,
    at         INTEGER NOT NULL,
    state      TEXT NOT NULL CHECK (state IN
        ('waiting', 'counted', 'duplicate', 'dismissed', 'returned', 'removed')),
    moved      INTEGER,     -- what really left the score (it stops at 0), NULL when the old code counted it
    decided_by TEXT,
    decided_at REAL
);
"""


def read(path=SANCTIONS_FILE):
    """The usable sanctions of the file, oldest first."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    items = data.get("sanctions") if isinstance(data, dict) else None
    good = [read_item(s) for s in (items if isinstance(items, list) else [])
            if isinstance(s, dict) and s.get("type") in PENALTY and s.get("id") and s.get("user")
            and isinstance(s.get("at"), int)]
    return sorted(good, key=lambda s: s["at"])


def read_item(s):
    return {"id": str(s["id"])[:80], "kind": s["type"], "user": str(s["user"]),
            "moderator": str(s.get("moderator") or ""), "at": s["at"],
            "reason": str(s.get("reason") or "no reason given")[:200], "removed": s.get("removed") is True}


def taken(conn, sid):
    """(number of losses written for a sanction, their points)"""
    head = "sanction:%s#" % sid
    return tuple(conn.execute("SELECT COUNT(*), COALESCE(-SUM(points), 0) FROM member_events"
                              " WHERE substr(source, 1, ?) = ?", (len(head), head)).fetchone())


def never_counts(s):
    return s["user"] == OWNER_DISCORD_ID or s["user"] == s["moderator"]


def is_staff(roles):
    return bool(STAFF_ROLES & set(json.loads(roles or "[]")))


def standing(conn, discord, since):
    """True when the member has a counted sanction newer than since that was not given back."""
    conn.executescript(SCHEMA)
    back = {r[0] for r in conn.execute("SELECT id FROM sanction_state WHERE discord = ?"
                                       " AND state IN ('returned', 'removed')", (discord,))}
    rows = conn.execute("SELECT source FROM member_events WHERE discord = ? AND at > ?"
                        " AND source LIKE 'sanction:%'", (discord, since))
    return any(r[0][len("sanction:"):].rsplit("#", 1)[0] not in back for r in rows)


class Sanctions:
    def __init__(self, team):
        self.team = team
        self.clock = team.clock
        with closing(self._connect()) as conn:
            conn.executescript(SCHEMA)

    def _connect(self):
        return self.team._connect()

    # what the panel shows

    def list(self, state=None):
        with closing(self._connect()) as conn:
            names = {r[0]: r[1] for r in conn.execute(
                "SELECT discord_id, discord FROM members WHERE discord_id IS NOT NULL")}
            rows = [dict(r) for r in conn.execute(
                "SELECT * FROM sanction_state WHERE state <> 'duplicate' AND (? IS NULL OR state = ?)"
                " ORDER BY at DESC, id LIMIT 200",
                (state, state))]
            for r in rows:
                paid = taken(conn, r["id"])[1] if r["moved"] is None else r["moved"]
                r["points"] = PENALTY[r["kind"]] if r["state"] == "waiting" else paid
                r["given_by"] = names.get(r["moderator"], r["moderator"])
        return rows

    def page(self, query):
        """The same rows as list(), filtered, counted and cut in pages for the panel."""
        kinds = " ".join("WHEN ? THEN ?" for _ in PENALTY)
        # what the panel shows as points: the price while it waits, else what it really took
        base = ("SELECT s.*, COALESCE((SELECT m.discord FROM members m WHERE m.discord_id = s.moderator"
                " LIMIT 1), s.moderator) AS given_by,"
                " CASE WHEN s.state = 'waiting' THEN CASE s.kind " + kinds + " END"
                " WHEN s.moved IS NOT NULL THEN s.moved ELSE (SELECT COALESCE(-SUM(e.points), 0)"
                " FROM member_events e WHERE substr(e.source, 1, length('sanction:' || s.id || '#'))"
                " = 'sanction:' || s.id || '#') END AS points"
                " FROM sanction_state s WHERE s.state <> 'duplicate'")
        args = tuple(x for pair in PENALTY.items() for x in pair)
        with closing(self._connect()) as conn:
            filters = [
                listing.equals("member", "Member", "discord",
                               listing.values(conn, base, args, "discord"), "Any member"),
                listing.equals("kind", "Kind", "kind", [(k, k.capitalize()) for k in PENALTY],
                               "Any kind"),
                listing.equals("by", "Given by", "moderator",
                               listing.values(conn, base, args, "moderator", "given_by"), "Anyone"),
                listing.Filter("state", "State", [
                    ("active", "Still active", "state IN ('waiting', 'counted')", ()),
                    ("over", "Over", "state IN ('dismissed', 'returned', 'removed')", ()),
                    ("waiting", "Waiting for the owner", "state = 'waiting'", ()),
                    ("counted", "Counted", "state = 'counted'", ()),
                    ("dismissed", "Dismissed", "state = 'dismissed'", ()),
                    ("returned", "Points given back", "state = 'returned'", ()),
                    ("removed", "Removed on Discord", "state = 'removed'", ())], any_label="Any state"),
                listing.periods("date", "Date", "at", self.clock()),
                listing.Filter("points", "Points", [
                    ("taken", "Points taken", "state = 'counted' AND points > 0", ()),
                    ("none", "No points taken", "state <> 'counted' OR points = 0", ())],
                    any_label="Any points")]
            sorts = [("waiting", "Waiting first", "(state = 'waiting') DESC, at DESC, id"),
                     ("newest", "Newest", "at DESC, id"), ("oldest", "Oldest", "at, id"),
                     ("name", "Name", "fold(discord), at DESC, id")]
            return listing.run(conn, base, args, filters, sorts, query,
                               ("discord", "given_by", "reason"))

    # what the owner decides

    def _move(self, sid, old, new, by):
        with closing(self._connect()) as conn, conn:
            return conn.execute("UPDATE sanction_state SET state = ?, decided_by = ?, decided_at = ?"
                                " WHERE id = ? AND state = ?", (new, by, self.clock(), sid, old)).rowcount > 0

    def confirm(self, sid, by):
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM sanction_state WHERE id = ? AND state = 'waiting'",
                               (sid,)).fetchone()
            if row is None or not self._take(conn, dict(row)):
                return False
            conn.execute("UPDATE sanction_state SET decided_by = ?, decided_at = ? WHERE id = ?",
                         (by, self.clock(), sid))
        return True

    def dismiss(self, sid, by):
        return self._move(sid, "waiting", "dismissed", by)

    def give_back(self, sid, by, state="returned", why="given back by staff"):
        """What a counted sanction took, once."""
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM sanction_state WHERE id = ? AND state = 'counted'",
                               (sid,)).fetchone()
            if row is None:
                return False
            points = taken(conn, sid)[1] if row["moved"] is None else row["moved"]
            conn.execute("UPDATE sanction_state SET state = ?, decided_by = ?, decided_at = ? WHERE id = ?",
                         (state, by, self.clock(), sid))
            if points > 0:
                conn.execute("UPDATE members SET score = score + ? WHERE discord = ?", (points, row["discord"]))
                event = self.team._event(conn, row["discord"], points, "Sanction %s (%s): %s" % (
                    why, row["kind"], row["reason"]), "moderation", source="sanction-back:" + sid)
                self._tell(conn, row["discord"], event)
        return True

    def _tell(self, conn, discord, event):
        self.team._queue(conn, discord, "notice", "points:%d" % event, "add")
        self.team._queue_page_mail(conn, discord, "points:%d" % event)

    def _take(self, conn, s):
        """Inside a transaction: the whole loss (or what the old code had left of it), the
        event and the state together. 0 when the member is gone or the score is frozen."""
        member = conn.execute("SELECT score, frozen FROM members WHERE discord = ? AND status = 'active'",
                              (s["discord"],)).fetchone()
        parts, points = taken(conn, s["id"])
        loss = PENALTY[s["kind"]] - points
        if member is None or member["frozen"] or loss <= 0:
            return 0
        moved = min(loss, member["score"])
        conn.execute("UPDATE members SET score = score - ? WHERE discord = ?", (moved, s["discord"]))
        event = self.team._event(conn, s["discord"], -loss, "Rule broken (%s): %s" % (s["kind"], s["reason"]),
                                 "moderation", source="sanction:%s#%d" % (s["id"], parts + 1), at=s["at"])
        conn.execute("UPDATE sanction_state SET state = 'counted', moved = ? WHERE id = ?",
                     (moved + points, s["id"]))
        self._tell(conn, s["discord"], event)
        return loss

    # one pass over the file

    def pass_over(self, items, since):
        with closing(self._connect()) as conn:
            members = {r["discord_id"]: (r["discord"], is_staff(r["roles"])) for r in conn.execute(
                "SELECT discord, discord_id, roles FROM members WHERE status = 'active'"
                " AND discord_id IS NOT NULL")}
        total, last, gone = 0, {}, {}
        for s in items:
            name, staff = members.get(s["user"], (None, False))
            key = (s["user"], s["kind"])
            if s["removed"]:
                if not self._removed(s, name):
                    gone[key] = s["at"]
                continue
            if name is None or s["at"] < since or never_counts(s):
                continue
            burst = key in last and s["at"] - last[key] < BURST
            if not burst:
                last[key] = s["at"]
            reopen = key in gone and s["at"] - gone[key] < BURST
            total += self._read(dict(s, discord=name), staff, burst, reopen)
        return total

    def _read(self, s, staff, burst, reopen):
        """One sanction of the file, decided on what the database says inside the transaction."""
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            state = self._state(conn, s)
            if state == "duplicate" and not burst and reopen:   # the one it repeated was removed
                conn.execute("DELETE FROM sanction_state WHERE id = ?", (s["id"],))
                state = None
            if state is None and burst:
                self._keep(conn, s, "duplicate")
            elif state is None and staff:
                self._keep(conn, s, "waiting")
            elif not staff and (state is None or state == "counted"):
                if state is None:
                    self._keep(conn, s, "counted")
                points = self._take(conn, s)
                if state is None and not points:        # frozen: read again later
                    conn.execute("DELETE FROM sanction_state WHERE id = ?", (s["id"],))
                return points
        return 0

    @staticmethod
    def _state(conn, s):
        row = conn.execute("SELECT state FROM sanction_state WHERE id = ?", (s["id"],)).fetchone()
        if row:
            return row[0]
        if taken(conn, s["id"])[0]:                     # counted before this table existed
            Sanctions._keep(conn, s, "counted")
            return "counted"
        return None

    @staticmethod
    def _keep(conn, s, state):
        conn.execute("INSERT OR IGNORE INTO sanction_state (id, discord, moderator, kind, reason, at, state)"
                     " VALUES (?,?,?,?,?,?,?)",
                     (s["id"], s["discord"], s["moderator"], s["kind"], s["reason"], s["at"], state))

    def _removed(self, s, name):
        """Taken back on Discord. True when it was only a repeat of another one."""
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT discord FROM member_events WHERE source LIKE ? || '#%'",
                               ("sanction:" + s["id"],)).fetchone()
            who = name or (row[0] if row else None)
            state = self._state(conn, dict(s, discord=who)) if who else None
            conn.execute("UPDATE sanction_state SET state = 'removed', decided_by = 'RivenBot', decided_at = ?"
                         " WHERE id = ? AND state IN ('waiting', 'duplicate')", (self.clock(), s["id"]))
        if state == "counted":
            self.give_back(s["id"], "RivenBot", "removed", "removed on Discord")
        return state == "duplicate"


def apply(db_path, path=SANCTIONS_FILE, clock=time.time, since=START):
    """Take the points of the sanctions not counted yet, give back the removed ones.
    Returns points taken."""
    from .applications import Store
    from .team import Team

    points = Sanctions(Team(Store(db_path), clock)).pass_over(read(path), since)
    if points:
        log.info("sanctions: %d points taken", points)
    return points
