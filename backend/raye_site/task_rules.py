"""What happens to a task over time.

A PROPOSED task (found by the local AI) is optional: declining or ignoring it
costs nothing. Once accepted it is due at its deadline (7 days after accepting
when it has none): late, the member loses 2 points, once, the task goes back to
the others (never to the same person) and they are told why.

An ASSIGNED task (written by the staff, given to named members) is mandatory:
late, the member loses half its points (at least 2), once, and keeps the task.
A member away is not late until a day after the absence; staff extend a
deadline or excuse a member in the panel. One reminder a day lists everything
a member holds. A finished task is posted in the team chat, once, only if it
was finished after the first run."""

from contextlib import closing

from . import task_texts as tx
from . import tasks as tk

TASK_DAYS = tx.TASK_DAYS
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
CREATE TABLE IF NOT EXISTS task_digests (
    discord  TEXT NOT NULL,
    day      TEXT NOT NULL,
    PRIMARY KEY (discord, day)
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
        self.tasks.init()
        with closing(self._connect()) as conn:
            conn.executescript(SCHEMA)

    def due(self, task):
        """When a held task is due: its own deadline, else 7 days after it was taken
        (proposed tasks only; an assigned task with no deadline is never late). A member
        away is not late: one more day after the absence ends."""
        deadline = task["deadline"]
        if deadline is None and task["kind"] == "proposed" and task["taken_at"]:
            deadline = task["taken_at"] + TASK_DAYS * DAY
        if deadline is None:
            return None
        with closing(self._connect()) as conn:
            away = conn.execute("SELECT away_until FROM members WHERE discord = ?",
                                (task["assignee"],)).fetchone()
        if away and away[0]:
            deadline = max(deadline, away[0] + DAY)
        return deadline

    def sweep(self):
        """The penalty of every held task past its deadline, once. A proposed task goes back to
        the others; an assigned one stays with the member (it is mandatory). Returns the ids."""
        with closing(self._connect()) as conn:
            held = [dict(r) for r in conn.execute(
                "SELECT * FROM tasks WHERE state = 'taken' AND assignee IS NOT NULL"
                " AND excused = 0")]
        missed = []
        for task in held:
            limit = self.due(task)
            if limit is None or self.clock() <= limit or self._proof_waiting(task) \
                    or not self._miss(task):
                continue
            if task["kind"] == "proposed":
                self.tasks.offer(task["id"], "task rules")
            missed.append(task["id"])
        return missed

    def _proof_waiting(self, task):
        """A proof sent and waiting for staff stops the penalty: the member did their part."""
        with closing(self._connect()) as conn:
            try:
                return conn.execute("SELECT 1 FROM task_proofs WHERE task_id = ? AND discord = ?"
                                    " AND outcome = 'review'", (task["id"], task["assignee"])
                                    ).fetchone() is not None
            except Exception:                  # no proof table yet: nothing is waiting
                return False

    def _miss(self, task):
        """Take the points of a late task, once. False when it was already done."""
        loss = tx.loss_for(task)
        who = task["assignee"]
        with closing(self._connect()) as conn, conn:
            if not conn.execute("SELECT 1 FROM tasks WHERE id = ? AND state = 'taken' AND assignee = ?",
                                (task["id"], who)).fetchone():
                return False                   # finished or withdrawn meanwhile
            fresh = conn.execute("INSERT OR IGNORE INTO task_flow (task_id, discord, kind, at, loss)"
                                 " VALUES (?,?,'late',?,?)",
                                 (task["id"], who, self.clock(), loss)).rowcount
            if not fresh:
                return False
            if task["kind"] == "proposed":
                conn.execute("UPDATE tasks SET state = 'open', assignee = NULL, taken_at = NULL"
                             " WHERE id = ?", (task["id"],))
                conn.execute("UPDATE task_offers SET state = 'closed', secret = NULL"
                             " WHERE task_id = ? AND discord = ?", (task["id"], who))
            self.team._queue(conn, who, "notice", "task-late:%d" % task["id"], "add")
        self.team.add_event(who, -loss, "Task not done by its deadline: %s" % task["title"][:60],
                            "task rules", source="task-late:%d:%s" % (task["id"], who))
        return True

    def tell_holders(self):
        """The rule, once, to everyone who holds a proposed task now. Returns how many were told."""
        with closing(self._connect()) as conn:
            held = [dict(r) for r in conn.execute(
                "SELECT id, assignee FROM tasks WHERE state = 'taken' AND assignee IS NOT NULL"
                " AND kind = 'proposed'")]
        told = 0
        for task in held:
            with closing(self._connect()) as conn, conn:
                n = conn.execute("INSERT OR IGNORE INTO task_flow (task_id, discord, kind, at)"
                                 " VALUES (?,?,'rules',?)", (task["id"], task["assignee"],
                                                             self.clock())).rowcount
                if n:
                    self.team._queue(conn, task["assignee"], "notice",
                                     "task-rules:%d" % task["id"], "add")
                    told += n
        return told

    def held_by(self, discord, older_than=0):
        """The unfinished tasks a member accepted or was given, oldest first."""
        with closing(self._connect()) as conn:
            return [dict(r) for r in conn.execute(
                "SELECT * FROM tasks WHERE state = 'taken' AND assignee = ? AND taken_at IS NOT NULL"
                " AND taken_at < ? ORDER BY COALESCE(deadline, 9e15), id", (discord, older_than))]

    def remind_daily(self):
        """One message a day to each member holding tasks: all of them in it, with their title and
        deadline. Not for a task taken less than 20 hours ago. Returns how many were queued."""
        import time
        now = self.clock()
        day = time.strftime("%Y-%m-%d", time.gmtime(now))
        with closing(self._connect()) as conn:
            who = [r[0] for r in conn.execute(
                "SELECT DISTINCT assignee FROM tasks WHERE state = 'taken' AND assignee IS NOT NULL"
                " AND taken_at IS NOT NULL AND taken_at < ?", (now - 20 * 3600,))]
        queued = 0
        for name in who:
            with closing(self._connect()) as conn, conn:
                n = conn.execute("INSERT OR IGNORE INTO task_digests VALUES (?,?)",
                                 (name, day)).rowcount
                if n:
                    self.team._queue(conn, name, "notice", "task-digest:" + day, "add")
                    queued += 1
        return queued

    def ping_staff(self, discord, channel):
        """Tell the staff, once each, who asked for more time. Returns how many were posted."""
        if not channel:
            return 0
        posted = 0
        for r in self.tasks.time_requests():
            if r["posted"]:
                continue
            text = ("%s asks for more time on the task **%s** (assigned, deadline %s). Staff can "
                    "extend it or excuse it in the panel." % (
                        r["discord"], r["title"], tx.due(self.tasks.get(r["task_id"]) or {}, "en")))
            status, _ = discord.call("POST", "/channels/%s/messages" % channel,
                                     {"content": text, "allowed_mentions": {"parse": []}})
            if status not in (200, 201):
                continue
            with closing(self._connect()) as conn, conn:
                conn.execute("UPDATE task_time_requests SET posted = 1 WHERE task_id = ? AND"
                             " discord = ?", (r["task_id"], r["discord"]))
            posted += 1
        return posted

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


def _member_lang(rules, discord):
    m = rules.team.member(discord) if discord else None
    return m["lang"] if m and m.get("lang") in ("fr", "en") else "en"


def _when_left(task, now, fr):
    """'tomorrow' / 'in 2 days' / 'late': what a member reads next to a deadline."""
    limit = task.get("deadline") or (task["taken_at"] + TASK_DAYS * DAY
                                     if task["kind"] == "proposed" and task.get("taken_at") else None)
    if limit is None:
        return ""
    left = int((limit - now) // DAY) + (1 if (limit - now) % DAY else 0)
    if limit < now:
        return " ⚠ en retard" if fr else " ⚠ late"
    if left <= 1:
        return " ⚠ demain ou avant" if fr else " ⚠ due tomorrow or sooner"
    if left == 2 and task["kind"] == "assigned":
        return " ⚠ dans 2 jours" if fr else " ⚠ in 2 days"
    return ""


def digest_text(rules, discord):
    """The one daily message: every task the member holds, with its deadline, its link, and
    what a missed deadline costs."""
    lang = _member_lang(rules, discord)
    fr = lang == "fr"
    now = rules.clock()
    tasks = rules.held_by(discord, now - 20 * 3600)
    if not tasks:
        return None
    lines = []
    for t in tasks:
        link = rules.tasks.where(t)
        kind = ("obligatoire" if fr else "mandatory") if t["kind"] == "assigned" else (
            "proposée" if fr else "proposed")
        loss = tx.points(tx.loss_for(t))
        lines.append("• **%s** (%s, %s) — %s : %s%s — %s %s%s" % (
            t["title"], kind, tx.points(t["points"]), "échéance" if fr else "deadline",
            tx.due(t, lang), _when_left(t, now, fr),
            "si en retard" if fr else "if late", loss,
            (" — " + link) if link else ""))
    head = ("Rappel du jour : vos tâches en cours dans la Raye Team." if fr else
            "Your daily reminder: the tasks you hold in the Raye Team.")
    foot = ("Une tâche obligatoire en retard coûte la moitié de ses points (2 au minimum) ; une "
            "tâche proposée acceptée, 2 points. Absent ? Dites-le au staff. Besoin de temps ? "
            "Demandez-le depuis la page de la tâche." if fr else
            "A mandatory task that is late costs half its points (2 at least); an accepted "
            "proposed task, 2 points. Away? Tell the staff. Need time? Ask from the task page.")
    return "\n".join([head, ""] + lines + ["", foot])


def notice_text(value, rules, discord=None):
    """The Discord message for a 'task-late:', 'task-rules:', 'task-digest:' or old
    'task-reminder:' notice, or None."""
    kind, _, raw = value.partition(":")
    if kind == "task-digest":
        return digest_text(rules, discord)
    if not raw.isdigit() or kind not in ("task-late", "task-rules", "task-reminder"):
        return None
    task = rules.task(int(raw))
    if task is None:
        return None
    fr = _member_lang(rules, discord or task.get("assignee")) == "fr"
    if kind == "task-reminder":
        return None                     # replaced by the one daily message
    if kind == "task-rules":
        return (("Un changement dans la Raye Team pour votre tâche **%s** : elle est à rendre "
                 "avant l'échéance (%s). En retard : %s en moins, une seule fois, et elle passe à "
                 "quelqu'un d'autre. Quand c'est fini, envoyez votre preuve depuis le lien de la "
                 "tâche." if fr else
                 "A change in the Raye Team about your task **%s**: it is due by its deadline (%s). "
                 "If it is late you lose %s, once, and it goes to someone else. When you are "
                 "done, send your proof from the link of the task.")
                % (task["title"], tx.due(task, "fr" if fr else "en"),
                   tx.points(tx.PROPOSED_LOSS)))
    with closing(rules._connect()) as conn:
        row = conn.execute("SELECT loss FROM task_flow WHERE task_id = ? AND kind = 'late'"
                           " ORDER BY at DESC LIMIT 1", (task["id"],)).fetchone()
    loss = tx.points(row[0] if row else 0)
    if task["kind"] == "assigned":
        return (("La tâche obligatoire **%s** n'a pas été rendue à l'échéance : %s retiré(s), une "
                 "seule fois. Elle reste à vous et il faut la finir. Si c'est une erreur ou si vous "
                 "étiez absent, dites-le au staff : il peut annuler." if fr else
                 "Your mandatory task **%s** was not done by its deadline, so %s were taken off "
                 "(once). It is still yours and must be finished. If this is a mistake or you "
                 "were away, tell the staff: they can undo it.") % (task["title"], loss))
    return (("Votre tâche **%s** n'a pas été rendue à l'échéance : %s retiré(s) et la tâche a été "
             "donnée à quelqu'un d'autre. Vous ne pouvez pas la reprendre. Si c'est une erreur, "
             "dites-le au staff dans les salons de l'équipe." if fr else
             "Your task **%s** was not done by its deadline, so %s were taken off and the task "
             "was given to someone else. You cannot take this task again. If you think this is a "
             "mistake, tell the staff in the team channels.") % (task["title"], loss))
