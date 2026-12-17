"""What happens to a task over time.

A member holds a task for 7 days. After that the points are taken off, the
task goes back to the others (never to the same person: their offer stays
closed) and they get a Discord message saying why. Members who hold a task
when this rule starts are told once. A finished task is posted in the team
chat, once, only if it was finished after the first run."""

from contextlib import closing

from . import task_proof
from . import tasks as tk

TASK_DAYS = 7
DAY = 86400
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
            conn.executescript(SCHEMA)

    def sweep(self):
        """Take back every task held for more than TASK_DAYS. Returns the task ids."""
        limit = self.clock() - TASK_DAYS * DAY
        with closing(self._connect()) as conn:
            late = [dict(r) for r in conn.execute(
                "SELECT id, title, points, assignee FROM tasks WHERE state = 'taken'"
                " AND taken_at IS NOT NULL AND taken_at < ?", (limit,))]
        taken_back = []
        for task in late:
            loss = task_proof.penalty_for(task["points"])
            with closing(self._connect()) as conn, conn:
                n = conn.execute(
                    "UPDATE tasks SET state = 'open', assignee = NULL, taken_at = NULL"
                    " WHERE id = ? AND state = 'taken' AND assignee = ?",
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
                                % (TASK_DAYS, task["title"][:60]), "task rules",
                                source="task-late:%d:%s" % (task["id"], task["assignee"]))
            self.tasks.offer(task["id"], "task rules")
            taken_back.append(task["id"])
        return taken_back

    def tell_holders(self):
        """The rule, once, to everyone who holds a task now. Returns how many were told."""
        with closing(self._connect()) as conn:
            held = [dict(r) for r in conn.execute(
                "SELECT id, assignee FROM tasks WHERE state = 'taken' AND assignee IS NOT NULL")]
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
                " AND taken_at IS NOT NULL AND taken_at < ?", (now - 20 * 3600,))]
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


def notice_text(value, rules):
    """The Discord message for a 'task-late:<id>' or 'task-rules:<id>' notice, or None."""
    kind, _, raw = value.partition(":")
    if not raw.isdigit() or kind not in ("task-late", "task-rules", "task-reminder"):
        return None
    task = rules.task(int(raw))
    if task is None:
        return None
    if kind == "task-reminder":
        if task.get("state") != "taken" or not task.get("taken_at"):
            return None
        left = max(0, TASK_DAYS - int((rules.clock() - task["taken_at"]) // DAY))
        return ("Reminder: your task **%s** is not done yet. You have %s left to finish it; after "
                "that the points are taken off and the task goes to someone else. When you are "
                "done, send your proof from the link of the task." % (
                    task["title"], "less than a day" if left == 0 else
                    ("1 day" if left == 1 else "%d days" % left)))
    if kind == "task-rules":
        return ("A change in the Raye Team about your task **%s**: a task must be done within "
                "%d days. After that the points of the task are taken off, the task goes to "
                "someone else and you cannot take it again. When you are done, send your proof "
                "from the link of the task." % (task["title"], TASK_DAYS))
    with closing(rules._connect()) as conn:
        row = conn.execute("SELECT loss FROM task_flow WHERE task_id = ? AND kind = 'late'"
                           " ORDER BY at DESC LIMIT 1", (task["id"],)).fetchone()
    loss = row[0] if row else 0
    return ("Your task **%s** was not done within %d days, so %d points were taken off and the "
            "task was given to someone else. You cannot take this task again. If you think this "
            "is a mistake, tell the staff in the team channels." % (task["title"], TASK_DAYS, loss)
            ).replace("1 points", "1 point")
