"""What happens to a task over time.

A member holds a task for 7 days. After that the points are taken off, the
task goes back to the others (never to the same person: their offer stays
closed) and they get a Discord message saying why. Members who hold a task
when this rule starts are told once. A finished task is posted in the team
chat, once, only if it was finished after the first run."""

from contextlib import closing

from . import member_dm, task_proof
from . import tasks as tk
from . import team as tm

TASK_DAYS = 7
TRANSLATOR_TASK_DAYS = 14
IDEA_TASK_DAYS = 30
DAY = 86400
# the holder of a task is still in the team (the owner's own tasks have no member row)
ACTIVE = "EXISTS (SELECT 1 FROM members m WHERE m.discord = tasks.assignee AND m.status = 'active')"
SCHEMA = """
CREATE TABLE IF NOT EXISTS task_flow (
    task_id  INTEGER NOT NULL,
    discord  TEXT NOT NULL,
    kind     TEXT NOT NULL CHECK (kind IN ('late', 'rules', 'posted')),
    at       REAL NOT NULL,
    loss     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (task_id, discord, kind)
);
CREATE TABLE IF NOT EXISTS task_reminders (
    task_id  INTEGER NOT NULL,
    discord  TEXT NOT NULL,
    day      TEXT NOT NULL,
    PRIMARY KEY (task_id, discord, day)
);
CREATE TABLE IF NOT EXISTS team_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


class Rules:
    def __init__(self, tasks):
        self.tasks = tasks
        self.team = tasks.team
        self.clock = tasks.clock

    def _connect(self):
        return self.team._connect()

    def init(self):
        with closing(self._connect()) as conn:
            conn.executescript(SCHEMA + task_proof.SCHEMA)

    def release_removed(self):
        """Give the tasks of people who left the team back to the others: no points
        taken, no message to them. Returns the task ids."""
        with closing(self._connect()) as conn:
            held = [dict(r) for r in conn.execute(
                "SELECT id, assignee FROM tasks WHERE state = 'taken' AND assignee IS NOT NULL"
                " AND assignee <> 'owner' AND NOT " + ACTIVE)]
        released = []
        for task in held:
            with closing(self._connect()) as conn, conn:
                n = conn.execute("UPDATE tasks SET state = 'open', assignee = NULL, taken_at = NULL"
                                 " WHERE id = ? AND state = 'taken' AND assignee = ? AND NOT " + ACTIVE,
                                 (task["id"], task["assignee"])).rowcount
                if not n:
                    continue
                conn.execute("UPDATE task_offers SET state = 'closed', secret = NULL"
                             " WHERE task_id = ? AND discord = ?", (task["id"], task["assignee"]))
            self.tasks.offer(task["id"], "task rules")
            released.append(task["id"])
        return released

    def sweep(self):
        """Take back every task held past its deadline (explicit due_days, or 7 days for
        bug/regular tasks, 14 days for translation tasks, 30 days for monthly feature ideas),
        unless its proof waits for staff."""
        now = self.clock()
        with closing(self._connect()) as conn:
            pause = conn.execute("SELECT value FROM team_settings WHERE key = 'late_pause_until'").fetchone()
            if pause and now < float(pause[0]):      # holidays: nobody is late before that day
                return []
            cols = {r[1] for r in conn.execute("PRAGMA table_info(tasks)")}
            due_expr = ("COALESCE(due_days, CASE WHEN COALESCE(kind, 'other') = 'idea' THEN ?"
                        " WHEN skill = 'translator' THEN ? ELSE ? END)"
                        if "due_days" in cols else
                        "CASE WHEN COALESCE(kind, 'other') = 'idea' THEN ?"
                        " WHEN skill = 'translator' THEN ? ELSE ? END")
            late = [dict(r) for r in conn.execute(
                "SELECT id, title, points, assignee, COALESCE(kind, 'other') AS kind, skill,"
                " " + due_expr + " AS limit_days FROM tasks"
                " WHERE state = 'taken' AND taken_at IS NOT NULL"
                " AND taken_at + (" + due_expr + " * ?) < ?"
                " AND NOT EXISTS (SELECT 1 FROM task_proofs p"
                " WHERE p.task_id = tasks.id AND p.discord = tasks.assignee AND p.outcome IN ('review', 'accepting'))",
                (IDEA_TASK_DAYS, TRANSLATOR_TASK_DAYS, TASK_DAYS,
                 IDEA_TASK_DAYS, TRANSLATOR_TASK_DAYS, TASK_DAYS, DAY, now))]
        taken_back = []
        for task in late:
            loss = int(task["points"])          # all of what it was worth (owner)
            limit_days = int(task.get("limit_days") or TASK_DAYS)
            with closing(self._connect()) as conn, conn:
                n = conn.execute(
                    "UPDATE tasks SET state = 'open', assignee = NULL, taken_at = NULL"
                    " WHERE id = ? AND state = 'taken' AND assignee = ? AND NOT EXISTS (SELECT 1 FROM"
                    " task_proofs p WHERE p.task_id = tasks.id AND p.discord = tasks.assignee"
                    " AND p.outcome IN ('review', 'accepting'))",
                    (task["id"], task["assignee"])).rowcount
                if not n:
                    continue
                conn.execute("UPDATE task_offers SET state = 'closed', secret = NULL"
                             " WHERE task_id = ? AND discord = ?", (task["id"], task["assignee"]))
                conn.execute("INSERT OR IGNORE INTO task_flow (task_id, discord, kind, at, loss)"
                             " VALUES (?,?,'late',?,?)",
                             (task["id"], task["assignee"], self.clock(), loss))
                self.team._queue(conn, task["assignee"], "notice", "task-late:%d" % task["id"], "add")
            self.team.add_event(task["assignee"], -loss, "Task not done in %d days: %s"
                                % (limit_days, task["title"][:60]), "task rules",
                                source="task-late:%d:%s" % (task["id"], task["assignee"]),
                                cap=tm.OWNER_MAX)
            self.tasks.offer(task["id"], "task rules")
            taken_back.append(task["id"])
        return taken_back

    def tell_holders(self):
        """The rule, once, to everyone who holds a task now. Returns how many were told."""
        with closing(self._connect()) as conn:
            held = [dict(r) for r in conn.execute(
                "SELECT id, assignee FROM tasks WHERE state = 'taken' AND assignee IS NOT NULL AND " + ACTIVE)]
        told = 0
        for task in held:
            with closing(self._connect()) as conn, conn:
                n = conn.execute("INSERT OR IGNORE INTO task_flow (task_id, discord, kind, at)"
                                 " VALUES (?,?,'rules',?)",
                                 (task["id"], task["assignee"], self.clock())).rowcount
                if n:
                    self.team._queue(conn, task["assignee"], "notice",
                                     "task-rules:%d" % task["id"], "add")
                    told += n
        return told

    def remind_daily(self):
        """One reminder a day to each member who still holds a task, old ones included.
        Not on the day it was taken. Returns how many were queued."""
        import time
        now = self.clock()
        day = time.strftime("%Y-%m-%d", time.gmtime(now))
        with closing(self._connect()) as conn:
            held = [dict(r) for r in conn.execute(
                "SELECT id, assignee FROM tasks WHERE state = 'taken' AND assignee IS NOT NULL"
                " AND taken_at IS NOT NULL AND taken_at < ? AND " + ACTIVE, (now - 20 * 3600,))]
        queued = 0
        for task in held:
            with closing(self._connect()) as conn, conn:
                n = conn.execute("INSERT OR IGNORE INTO task_reminders VALUES (?,?,?)",
                                 (task["id"], task["assignee"], day)).rowcount
                if n:
                    self.team._queue(conn, task["assignee"], "notice",
                                     "task-reminder:%d" % task["id"], "add")
                    queued += 1
        return queued

    def announce(self, discord, channel):
        """Post each task finished since the first run in the team chat, once."""
        if not channel:
            return 0
        with closing(self._connect()) as conn, conn:
            since = conn.execute("SELECT value FROM team_settings WHERE key = 'tasks_posted_since'"
                                 ).fetchone()
            if since is None:
                conn.execute("INSERT INTO team_settings VALUES ('tasks_posted_since', ?)",
                             (repr(self.clock()),))
                return 0
            rows = [dict(r) for r in conn.execute(
                "SELECT t.id, t.title, t.points, t.assignee FROM tasks t WHERE t.state = 'done'"
                " AND t.done_at > ? AND t.assignee IS NOT NULL AND NOT EXISTS ("
                " SELECT 1 FROM task_flow f WHERE f.task_id = t.id AND f.kind = 'posted')"
                " ORDER BY t.done_at", (float(since[0]),))]
        posted = 0
        for t in rows:
            text = "Task done: **%s** by %s (+%d points). Thank you!" % (
                t["title"], t["assignee"], t["points"])
            status, _ = discord.call("POST", "/channels/%s/messages" % channel,
                                     {"content": text, "allowed_mentions": {"parse": []}})
            if status not in (200, 201):
                continue
            with closing(self._connect()) as conn, conn:
                conn.execute("INSERT OR IGNORE INTO task_flow (task_id, discord, kind, at)"
                             " VALUES (?,?,'posted',?)", (t["id"], t["assignee"], self.clock()))
            posted += 1
        return posted

    def task(self, task_id):
        return self.tasks.get(task_id)


def notice_text(value, rules, at=None):
    """The one short DM line for a 'task-late', 'task-rules' or 'task-reminder' notice, or
    None when there is nothing left to say (task gone, or a reminder for a task no longer held)."""
    kind, _, raw = value.partition(":")
    if not raw.isdigit() or kind not in ("task-late", "task-rules", "task-reminder"):
        return None
    task = rules.task(int(raw))
    if task is None:
        return None
    at = rules.clock() if at is None else at
    if kind == "task-reminder":
        if task.get("state") != "taken" or not task.get("taken_at"):
            return None
        holder = rules.team.member(task["assignee"])
        if holder is None or holder["status"] != "active":
            return None
        return member_dm.task_reminder(at)
    if kind == "task-rules":
        return member_dm.task_rules(at)
    return member_dm.task_late(at)
