"""Tasks offered to team members by skill.

The staff writes a task and offers it: every active member whose role fits
gets a Discord message with a link of their own. The link opens a page with
Accept and Decline (opening it changes nothing: Discord fetches links to
preview them). The first member who accepts takes the task and the other
offers close. A task marked done adds its points to the member's score, once.

Only the SHA-256 of each link token is kept for good; the raw token waits
in `secret` until the message is sent, then it is dropped."""

from contextlib import closing

from . import listing
from . import team as tm
from . import tokens

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    details     TEXT NOT NULL DEFAULT '',
    skill       TEXT NOT NULL,
    points      INTEGER NOT NULL,
    state       TEXT NOT NULL DEFAULT 'open' CHECK (state IN ('open', 'taken', 'done', 'closed')),
    assignee    TEXT,
    created_by  TEXT NOT NULL,
    created_at  REAL NOT NULL,
    taken_at    REAL,
    done_at     REAL
);
CREATE TABLE IF NOT EXISTS task_offers (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id     INTEGER NOT NULL,
    discord     TEXT NOT NULL,
    token_hash  TEXT NOT NULL UNIQUE,
    secret      TEXT,
    state       TEXT NOT NULL DEFAULT 'offered'
                CHECK (state IN ('offered', 'accepted', 'declined', 'closed')),
    at          REAL NOT NULL,
    answered_at REAL,
    UNIQUE (task_id, discord)
);
"""

# the skills a task can ask for: the roles of the join form + Raye Team / Admin
SKILLS = ("developer", "translator", "other", "moderator", "beta", "public-beta", "beta-dev",
          "team", "admin")
KINDS = ("bug", "idea", "maintenance", "website", "server", "other")
TITLE_MIN, TITLE_MAX, DETAILS_MAX = 4, 120, 4000
HELD_DAYS = 7              # how long a member holds a bug/regular task (task_rules.py takes it back after)
TRANSLATOR_HELD_DAYS = 14  # 1-2 weeks for full solo-language translation tasks ahead of the next release
IDEA_HELD_DAYS = 30        # monthly release cadence for feature/update ideas
DUE_DAYS_MIN, DUE_DAYS_MAX = 3, 60
LINK = "https://www.rayelinux.com/api/team/task?t="


def is_self(by, member):
    """A moderator or an admin acting on their own work: someone else decides."""
    side, _, name = (by or "").lower().partition(":")
    return side in ("account", "admin") and name == (member or "").lower()


class Tasks:
    def __init__(self, team):
        self.team = team
        self.clock = team.clock

    def _connect(self):
        return self.team._connect()

    def init(self):
        with closing(self._connect()) as conn:
            conn.executescript(SCHEMA)
            cols = {r[1] for r in conn.execute("PRAGMA table_info(tasks)")}
            if "kind" not in cols:
                conn.execute("ALTER TABLE tasks ADD COLUMN kind TEXT NOT NULL DEFAULT 'other'")
            if "due_days" not in cols:
                conn.execute("ALTER TABLE tasks ADD COLUMN due_days INTEGER")
            if "source_thread_id" not in cols:
                conn.execute("ALTER TABLE tasks ADD COLUMN source_thread_id TEXT NOT NULL DEFAULT ''")
            if "source_author_id" not in cols:
                conn.execute("ALTER TABLE tasks ADD COLUMN source_author_id TEXT NOT NULL DEFAULT ''")
            conn.commit()

    # the staff side

    def create(self, title, details, skill, points, by, cap=tm.EVENT_MAX, kind="other", due_days=None,
               source_thread_id="", source_author_id=""):
        title = (title or "").strip() if isinstance(title, str) else ""
        details = (details or "").strip() if isinstance(details, str) else ""
        if not TITLE_MIN <= len(title) <= TITLE_MAX or len(details) > DETAILS_MAX:
            raise ValueError("text")
        if skill not in SKILLS:
            raise ValueError("skill")
        points = int(points)
        if not 1 <= points <= cap:
            raise ValueError("points")
        kind = kind if kind in KINDS else "other"
        if due_days is not None:
            due_days = max(DUE_DAYS_MIN, min(DUE_DAYS_MAX, int(due_days)))
        stid = str(source_thread_id or "").strip()[:32]
        sauth = str(source_author_id or "").strip()[:32]
        with closing(self._connect()) as conn, conn:
            cur = conn.execute(
                "INSERT INTO tasks (title, details, skill, points, created_by, created_at, kind,"
                " due_days, source_thread_id, source_author_id) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (title, details, skill, points, by[:80], self.clock(), kind, due_days, stid, sauth))
        return cur.lastrowid

    def set_points(self, task_id, points):
        """The owner changes what a task gives, as long as it is not finished."""
        points = int(points)
        if not 1 <= points <= tm.OWNER_MAX:
            raise ValueError("points")
        if self.accepting(task_id):
            return False
        with closing(self._connect()) as conn, conn:
            return conn.execute("UPDATE tasks SET points = ? WHERE id = ? AND state IN ('open', 'taken')",
                                (points, task_id)).rowcount > 0

    def get(self, task_id):
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return dict(row) if row else None

    def offers(self, task_id):
        with closing(self._connect()) as conn:
            return [dict(r) for r in conn.execute(
                "SELECT id, discord, state, at, answered_at FROM task_offers"
                " WHERE task_id = ? ORDER BY id", (task_id,))]

    def list(self, active_only=False):
        """active_only: the staff panel shows only open and taken tasks (owner, 2026-12-19)."""
        where = " WHERE state IN ('open', 'taken')" if active_only else ""
        with closing(self._connect()) as conn:
            rows = [dict(r) for r in conn.execute("SELECT * FROM tasks" + where + " ORDER BY id DESC LIMIT 200")]
        for t in rows:
            t["offers"] = self.offers(t["id"])
        return rows

    def page(self, query):
        """The panel's list: filtered, counted and cut in pages. Withdrawn tasks are never in it."""
        day, now = listing.DAY, self.clock()
        proof = "EXISTS (SELECT 1 FROM task_proofs p WHERE p.task_id = t.id AND %s)"
        span = ("(COALESCE(t.due_days, CASE WHEN COALESCE(t.kind, 'other') = 'idea' THEN ?"
                " WHEN t.skill = 'translator' THEN ? ELSE ? END) * ?)")
        base = ("SELECT t.*, " + proof % "(p.outcome = 'review' OR p.merge_state = 'owner')" + " AS proof_waiting, "
                + proof % "p.merge_state = 'failed'" + " AS merge_failed,"
                " CASE WHEN t.state = 'taken' THEN t.taken_at + " + span + " END AS due,"
                " COALESCE(t.state = 'taken' AND t.taken_at + " + span + " < ?, 0) AS late"
                " FROM tasks t WHERE t.state <> 'closed'")
        span_args = (IDEA_HELD_DAYS, TRANSLATOR_HELD_DAYS, HELD_DAYS, day)
        args = span_args + span_args + (now,)
        with closing(self._connect()) as conn:
            filters = [
                listing.Filter("state", "State", [
                    ("current", "Open or taken", "state IN ('open', 'taken') OR merge_failed", ()),
                    ("open", "Open", "state = 'open'", ()),
                    ("taken", "Taken", "state = 'taken'", ()),
                    ("proof", "Proof waiting", "proof_waiting", ()),
                    ("late", "Late", "late", ()),
                    ("done", "Done", "state = 'done'", ()),
                    ("any", "Any state", "1", ())], default="current"),
                listing.equals("role", "Role", "skill", [(k, k) for k in SKILLS], "Any role"),
                listing.equals("member", "Member", "assignee",
                               listing.values(conn, base, args, "assignee"), "Any member"),
                listing.Filter("due", "Due date", [
                    ("late", "Past due", "late", ()),
                    ("2d", "Due within 2 days", "due >= ? AND due < ?", (now, now + 2 * listing.DAY)),
                    ("later", "Due later", "due >= ?", (now + 2 * listing.DAY,))],
                    any_label="Any due date")]
            sorts = [("waiting", "Waiting first",
                      "proof_waiting DESC, merge_failed DESC, late DESC, id DESC"),
                     ("newest", "Newest", "created_at DESC, id DESC"),
                     ("oldest", "Oldest", "created_at, id"),
                     ("due", "Due date", "due IS NULL, due, id DESC"),
                     ("name", "Name", "fold(title), id")]
            rows, bar = listing.run(conn, base, args, filters, sorts, query,
                                    ("title", "assignee", "details"))
        for t in rows:
            t["offers"] = self.offers(t["id"])
        return rows, bar

    def offer(self, task_id, by, only=None):
        """Offer an open task to every fitting member not asked yet (only: just
        these members). Returns the names it was offered to."""
        task = self.get(task_id)
        if not task or task["state"] != "open":
            return []
        role = "site:" + task["skill"]
        names = []
        with closing(self._connect()) as conn, conn:
            asked = {r[0] for r in conn.execute(
                "SELECT discord FROM task_offers WHERE task_id = ?", (task_id,))}
            for m in conn.execute("SELECT discord, roles FROM members WHERE status = 'active'"
                                  " ORDER BY score DESC, joined_at"):
                if m["discord"] in asked or role not in tm.json.loads(m["roles"]) \
                        or (only is not None and m["discord"] not in only):
                    continue
                raw = tokens.new_token()
                cur = conn.execute(
                    "INSERT INTO task_offers (task_id, discord, token_hash, secret, at)"
                    " VALUES (?,?,?,?,?)",
                    (task_id, m["discord"], tokens.hash_token(raw), raw, self.clock()))
                self.team._queue(conn, m["discord"], "notice", "task:%d" % cur.lastrowid, "add")
                self.team._queue_page_mail(conn, m["discord"], "task:%d" % cur.lastrowid)
                names.append(m["discord"])
        return names

    def accepting(self, task_id):
        """A proof of this task is being merged on GitHub: nothing else moves the task."""
        with closing(self._connect()) as conn:
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'task_proofs'").fetchone():
                return False
            return conn.execute("SELECT 1 FROM task_proofs WHERE task_id = ? AND outcome = 'accepting'",
                                (task_id,)).fetchone() is not None

    def set_state(self, task_id, state, by, merged=False):
        """done (gives the points once) or closed (withdrawn). merged: the merge job's accept."""
        task = self.get(task_id)
        if not task or state not in ("done", "closed") or task["state"] in ("done", "closed"):
            return False
        if not merged and self.accepting(task_id):
            return False
        if state == "done" and (not task["assignee"] or is_self(by, task["assignee"])):
            return False
        with closing(self._connect()) as conn, conn:
            n = conn.execute("UPDATE tasks SET state = ?, done_at = ? WHERE id = ? AND state = ?",
                             (state, self.clock(), task_id, task["state"])).rowcount
            conn.execute("UPDATE task_offers SET state = 'closed', secret = NULL"
                         " WHERE task_id = ? AND state = 'offered'", (task_id,))
            if n and state == "done" and (task.get("source_thread_id") or task.get("kind") in ("bug", "idea")):
                self.team._queue(conn, task["assignee"], "notice", "thread-done:%d" % task_id, "add")
        if n and state == "done":
            self.team.add_event(task["assignee"], task["points"], "Task done: " + task["title"],
                                by, source="task:%d" % task_id, cap=tm.OWNER_MAX)
        return n > 0

    # the member side, through the link

    def _offer(self, conn, raw):
        if not tokens.well_formed(raw):
            return None
        return conn.execute("SELECT * FROM task_offers WHERE token_hash = ?",
                            (tokens.hash_token(raw),)).fetchone()

    def check(self, raw):
        """(state, task, lang) for the page; reading changes nothing."""
        with closing(self._connect()) as conn:
            offer = self._offer(conn, raw)
            if offer is None:
                return "invalid", None, None
            task = dict(conn.execute("SELECT * FROM tasks WHERE id = ?",
                                     (offer["task_id"],)).fetchone())
            lang = conn.execute("SELECT lang FROM members WHERE discord = ?",
                                (offer["discord"],)).fetchone()
        state = offer["state"]
        if state == "accepted" and task["state"] == "done":
            return "done", task, lang[0] if lang else None
        if state == "offered" and task["state"] != "open":
            state = "closed"
        return _shown(state, task), task, lang[0] if lang else None

    def answer(self, raw, accept):
        """accepted, declined, taken (someone else was first), or invalid."""
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            offer = self._offer(conn, raw)
            if offer is None:
                return "invalid", None, None
            task = dict(conn.execute("SELECT * FROM tasks WHERE id = ?",
                                     (offer["task_id"],)).fetchone())
            row = conn.execute("SELECT lang FROM members WHERE discord = ?",
                               (offer["discord"],)).fetchone()
            lang = row[0] if row else None
            if offer["state"] != "offered":
                return _shown(offer["state"], task), task, lang
            # removed from the team after the offer went out: the link no longer works
            if not conn.execute("SELECT 1 FROM members WHERE discord = ? AND status = 'active'",
                                (offer["discord"],)).fetchone():
                return "closed", task, lang
            now = self.clock()
            if not accept:
                conn.execute("UPDATE task_offers SET state = 'declined', answered_at = ?"
                             " WHERE id = ?", (now, offer["id"]))
                return "declined", task, lang
            if task["state"] != "open":
                return "taken", task, lang
            # one task at a time: finish the one you have before taking another (the offer stays open)
            if conn.execute("SELECT 1 FROM tasks WHERE state = 'taken' AND assignee = ? AND id <> ?",
                            (offer["discord"], task["id"])).fetchone():
                return "busy", task, lang
            conn.execute("UPDATE tasks SET state = 'taken', assignee = ?, taken_at = ?"
                         " WHERE id = ?", (offer["discord"], now, task["id"]))
            conn.execute("UPDATE task_offers SET state = 'accepted', answered_at = ? WHERE id = ?",
                         (now, offer["id"]))
            conn.execute("UPDATE task_offers SET state = 'closed', secret = NULL"
                         " WHERE task_id = ? AND state = 'offered'", (task["id"],))
            task.update(state="taken", assignee=offer["discord"])
            return "accepted", task, lang

    def answer_offer(self, offer_id, discord, accept):
        """The same answer as the page, for the member's own offer by id (the bot's
        buttons). (state, task): accepted, declined, taken, busy, closed or invalid."""
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT state, task_id FROM task_offers WHERE id = ? AND discord = ?",
                               (offer_id, discord)).fetchone()
        if not row:
            return "invalid", None
        if row["state"] == "accepted":          # a second tap, or the page was first: nothing changes
            return "already", self.get(row["task_id"])
        raw = tokens.new_token()
        with closing(self._connect()) as conn, conn:
            conn.execute("UPDATE task_offers SET token_hash = ? WHERE id = ?",
                         (tokens.hash_token(raw), offer_id))
        state, task, _ = self.answer(raw, accept)
        return state, task

    def fresh_token(self, task_id, discord):
        """A new secret for the offer this member accepted for this task (the old link is
        gone once the offer was sent), or None."""
        raw = tokens.new_token()
        with closing(self._connect()) as conn, conn:
            n = conn.execute(
                "UPDATE task_offers SET token_hash = ? WHERE task_id = ? AND discord = ?"
                " AND state = 'accepted'", (tokens.hash_token(raw), task_id, discord)).rowcount
        return raw if n else None

    def refresh_link(self, task_id, discord):
        raw = self.fresh_token(task_id, discord)
        return LINK + raw if raw else None

    def offer_link(self, offer_id, discord):
        """The page link of a task still offered to this member (a new secret), or None."""
        raw = tokens.new_token()
        with closing(self._connect()) as conn, conn:
            n = conn.execute("UPDATE task_offers SET token_hash = ? WHERE id = ? AND discord = ?"
                             " AND state = 'offered'", (tokens.hash_token(raw), offer_id, discord)).rowcount
        return LINK + raw if n else None

    # the Discord message (grants.py)

    def offer_for_notice(self, value):
        """The offer behind a notice grant 'task:<id>', with its link, or None
        when there is nothing left to send (answered, closed, already sent)."""
        try:
            offer_id = int(value.split(":", 1)[1])
        except (IndexError, ValueError):
            return None
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT o.id, o.discord, o.secret, o.state, t.title, t.details, t.skill, t.points,"
                " t.state AS task_state FROM task_offers o JOIN tasks t ON t.id = o.task_id"
                " WHERE o.id = ?", (offer_id,)).fetchone()
        if not row or not row["secret"] or row["state"] != "offered" or row["task_state"] != "open":
            return None
        out = dict(row)
        out["link"] = LINK + out.pop("secret")
        return out

    def forget_secret(self, offer_id):
        with closing(self._connect()) as conn, conn:
            conn.execute("UPDATE task_offers SET secret = NULL WHERE id = ?", (offer_id,))


def _shown(state, task):
    """What the member reads: an offer closed because someone else took the
    task says so; one closed because the staff withdrew the task says closed."""
    if state == "closed" and task["state"] in ("taken", "done"):
        return "taken"
    return state
