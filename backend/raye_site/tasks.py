"""Tasks offered to team members by skill.

The staff writes a task and offers it: every active member whose role fits
gets a Discord message with a link of their own. The link opens a page with
Accept and Decline (opening it changes nothing: Discord fetches links to
preview them). The first member who accepts takes the task and the other
offers close. A task marked done adds its points to the member's score, once.

Only the SHA-256 of each link token is kept for good; the raw token waits
in `secret` until the message is sent, then it is dropped."""

import re
import sqlite3
from contextlib import closing

from . import task_texts as tx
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
    done_at     REAL,
    kind        TEXT NOT NULL DEFAULT 'proposed',
    deadline    REAL,
    deadline_note TEXT NOT NULL DEFAULT '',
    lang        TEXT,
    parent_id   INTEGER,
    excused     INTEGER NOT NULL DEFAULT 0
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
    dm_channel  TEXT,
    dm_message  TEXT,
    UNIQUE (task_id, discord)
);
CREATE TABLE IF NOT EXISTS task_links (
    token_hash  TEXT PRIMARY KEY,
    offer_id    INTEGER NOT NULL,
    at          REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS task_auto (
    discord     TEXT NOT NULL,
    skill       TEXT NOT NULL,
    at          REAL NOT NULL,
    PRIMARY KEY (discord, skill)
);
CREATE TABLE IF NOT EXISTS task_time_requests (
    task_id     INTEGER NOT NULL,
    discord     TEXT NOT NULL,
    at          REAL NOT NULL,
    posted      INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (task_id, discord)
);
"""
NEW_COLUMNS = (("tasks", "kind", "TEXT NOT NULL DEFAULT 'proposed'"), ("tasks", "deadline", "REAL"),
               ("tasks", "deadline_note", "TEXT NOT NULL DEFAULT ''"), ("tasks", "lang", "TEXT"),
               ("tasks", "parent_id", "INTEGER"), ("tasks", "excused", "INTEGER NOT NULL DEFAULT 0"),
               ("task_offers", "dm_channel", "TEXT"), ("task_offers", "dm_message", "TEXT"))
KINDS = ("proposed", "assigned")

# the skills a task can ask for: the roles of the join form
SKILLS = ("developer", "translator", "other", "moderator", "beta", "public-beta", "beta-dev")
TITLE_MIN, TITLE_MAX, DETAILS_MAX = 4, 120, 4000
LINK = tx.LINK
FLAG_ALL = "&all=1"
FLAG_OFF = "&auto=off"


class Tasks:
    def __init__(self, team):
        self.team = team
        self.clock = team.clock

    def _connect(self):
        return self.team._connect()

    def init(self):
        with closing(self._connect()) as conn:
            conn.executescript(SCHEMA)
            self._migrate(conn)

    def _migrate(self, conn):
        """Columns added to an older database; the tasks of the owner become assigned."""
        have = {t: {r[1] for r in conn.execute("PRAGMA table_info(%s)" % t)}
                for t in ("tasks", "task_offers")}
        fresh_kind = "kind" not in have["tasks"]
        for table, name, kind in NEW_COLUMNS:
            if name not in have[table]:
                try:
                    conn.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, name, kind))
                except sqlite3.OperationalError as exc:      # the site and the worker started together
                    if "duplicate column" not in str(exc):
                        raise
        if fresh_kind:
            conn.execute("UPDATE tasks SET kind = 'assigned' WHERE lower(created_by) = 'techoraye'")
        conn.commit()

    # the staff side

    def create(self, title, details, skill, points, by, kind="proposed", deadline=None,
               deadline_note="", lang=None):
        title = (title or "").strip() if isinstance(title, str) else ""
        details = (details or "").strip() if isinstance(details, str) else ""
        if not TITLE_MIN <= len(title) <= TITLE_MAX or len(details) > DETAILS_MAX:
            raise ValueError("text")
        if skill not in SKILLS:
            raise ValueError("skill")
        points = int(points)
        if not 1 <= points <= tm.EVENT_MAX:
            raise ValueError("points")
        kind, deadline, note, lang = _policy(kind, deadline, deadline_note, lang)
        with closing(self._connect()) as conn, conn:
            cur = conn.execute(
                "INSERT INTO tasks (title, details, skill, points, created_by, created_at, kind,"
                " deadline, deadline_note, lang) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (title, details, skill, points, by[:80], self.clock(), kind, deadline, note, lang))
        return cur.lastrowid

    def set_policy(self, task_id, kind, deadline, note, by):
        """Staff: the kind, the deadline and its note (task 18: 'by Raye 5.0')."""
        task = self.get(task_id)
        if not task:
            return False
        kind, deadline, note, _ = _policy(kind or task["kind"], deadline, note or "", None)
        with closing(self._connect()) as conn, conn:
            conn.execute("UPDATE tasks SET kind = ?, deadline = ?, deadline_note = ? WHERE id = ?",
                         (kind, deadline, note, task_id))
        return True

    def extend(self, task_id, deadline, by):
        """Staff: a later deadline (a task already penalised stays penalised)."""
        deadline = _number(deadline)
        if deadline is None:
            raise ValueError("deadline")
        with closing(self._connect()) as conn, conn:
            n = conn.execute("UPDATE tasks SET deadline = ?, excused = 0 WHERE id = ? AND"
                             " state = 'taken'", (deadline, task_id)).rowcount
            conn.execute("DELETE FROM task_time_requests WHERE task_id = ?", (task_id,))
        return n > 0

    def excuse(self, task_id, by):
        """Staff: no penalty for this task."""
        with closing(self._connect()) as conn, conn:
            n = conn.execute("UPDATE tasks SET excused = 1 WHERE id = ? AND state = 'taken'",
                             (task_id,)).rowcount
            conn.execute("DELETE FROM task_time_requests WHERE task_id = ?", (task_id,))
            late = conn.execute("SELECT discord, loss FROM task_flow WHERE task_id = ? AND"
                                " kind = 'late'", (task_id,)).fetchone() if n else None
        if late and late[1]:                    # already penalised: the points come back, once
            self.team.add_event(late[0], late[1], "Task excused: points given back", by,
                                source="task-excused:%d:%s" % (task_id, late[0]))
        return n > 0

    def get(self, task_id):
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return dict(row) if row else None

    def offers(self, task_id):
        with closing(self._connect()) as conn:
            return [dict(r) for r in conn.execute(
                "SELECT id, discord, state, at, answered_at FROM task_offers"
                " WHERE task_id = ? ORDER BY id", (task_id,))]

    def list(self):
        with closing(self._connect()) as conn:
            rows = [dict(r) for r in conn.execute("SELECT * FROM tasks ORDER BY id DESC LIMIT 200")]
        for t in rows:
            t["offers"] = self.offers(t["id"])
        return rows

    def offer(self, task_id, by, only=None):
        """Offer an open task to every fitting member not asked yet (only: just
        these members). Returns the names it was offered to. An assigned task is
        given (assign), never offered. A member who chose "accept all tasks like
        this" for the skill, and holds no task, gets it at once."""
        task = self.get(task_id)
        if not task or task["state"] != "open" or task["kind"] == "assigned":
            return []
        role = "site:" + task["skill"]
        names = []
        with closing(self._connect()) as conn, conn:
            asked = {r[0] for r in conn.execute(
                "SELECT discord FROM task_offers WHERE task_id = ?", (task_id,))}
            auto = {r[0] for r in conn.execute("SELECT discord FROM task_auto WHERE skill = ?",
                                               (task["skill"],))}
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
                names.append(m["discord"])
                if m["discord"] in auto and not self._busy(conn, m["discord"], task_id) \
                        and self._auto_take(conn, task_id, m["discord"], cur.lastrowid):
                    auto = set()                 # the first one takes it
            if conn.execute("SELECT state FROM tasks WHERE id = ?", (task_id,)).fetchone()[0] != "open":
                conn.execute("UPDATE task_offers SET state = 'closed', secret = NULL"
                             " WHERE task_id = ? AND state = 'offered'", (task_id,))
        return names

    def _auto_take(self, conn, task_id, who, offer_id):
        offer = conn.execute("SELECT * FROM task_offers WHERE id = ?", (offer_id,)).fetchone()
        task = dict(conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone())
        if task["state"] != "open" or (task["deadline"] and task["deadline"] < self.clock()):
            return False
        self._take(conn, offer, task, self.clock())
        conn.execute("UPDATE grants SET value = ? WHERE value = ? AND state = 'pending'",
                     ("task-auto:%d" % offer_id, "task:%d" % offer_id))
        return True

    def _busy(self, conn, discord, except_id):
        """One proposed task at a time: finish the one you have before taking another."""
        return conn.execute("SELECT 1 FROM tasks WHERE state = 'taken' AND assignee = ? AND id <> ?"
                            " AND kind = 'proposed'", (discord, except_id)).fetchone() is not None

    def _take(self, conn, offer, task, now):
        conn.execute("UPDATE tasks SET state = 'taken', assignee = ?, taken_at = ? WHERE id = ?",
                     (offer["discord"], now, task["id"]))
        conn.execute("UPDATE task_offers SET state = 'accepted', answered_at = ? WHERE id = ?",
                     (now, offer["id"]))
        conn.execute("UPDATE task_offers SET state = 'closed', secret = NULL"
                     " WHERE task_id = ? AND state = 'offered'", (task["id"],))
        task.update(state="taken", assignee=offer["discord"])

    # the staff gives a task (assigned: mandatory, never offered)

    def assign(self, task_id, members, by):
        """Give a task to each of these active members: one copy each, held at once, with a
        page link in a Discord message. Members who already have it are skipped.
        Returns the ids of the new copies."""
        task = self.get(task_id)
        if not task or task["kind"] != "assigned" or task["assignee"] or task["parent_id"] \
                or task["state"] == "done":
            return []
        now, made = self.clock(), []
        with closing(self._connect()) as conn, conn:
            for who in members:
                if not conn.execute("SELECT 1 FROM members WHERE discord = ? AND status = 'active'",
                                    (who,)).fetchone() or conn.execute(
                        "SELECT 1 FROM tasks WHERE parent_id = ? AND assignee = ?",
                        (task_id, who)).fetchone():
                    continue
                cur = conn.execute(
                    "INSERT INTO tasks (title, details, skill, points, state, assignee, created_by,"
                    " created_at, taken_at, kind, deadline, deadline_note, lang, parent_id)"
                    " VALUES (?,?,?,?,'taken',?,?,?,?,'assigned',?,?,?,?)",
                    (task["title"], task["details"], task["skill"], task["points"], who, by[:80],
                     now, now, task["deadline"], task["deadline_note"], task["lang"], task_id))
                raw = tokens.new_token()
                offer = conn.execute(
                    "INSERT INTO task_offers (task_id, discord, token_hash, secret, state, at,"
                    " answered_at) VALUES (?,?,?,?,'accepted',?,?)",
                    (cur.lastrowid, who, tokens.hash_token(raw), raw, now, now))
                self.team._queue(conn, who, "notice", "task-given:%d" % offer.lastrowid, "add")
                made.append(cur.lastrowid)
            if made and task["state"] == "open":
                conn.execute("UPDATE tasks SET state = 'closed' WHERE id = ?", (task_id,))
        return made

    def assign_translators(self, task_id, by):
        """Give a task to each active translator who speaks the language of the task."""
        task = self.get(task_id)
        if not task or not task["lang"]:
            return []
        want = lang_code(task["lang"])
        with closing(self._connect()) as conn:
            names = [m["discord"] for m in conn.execute(
                "SELECT discord, roles FROM members WHERE status = 'active' ORDER BY joined_at")
                if "site:translator" in tm.json.loads(m["roles"])]
            spoken = {n: member_languages(conn, n) for n in names}
        return self.assign(task_id, [n for n in names if want in spoken[n]], by)

    def set_state(self, task_id, state, by):
        """done (gives the points once) or closed (withdrawn)."""
        task = self.get(task_id)
        if not task or state not in ("done", "closed") or task["state"] in ("done", "closed"):
            return False
        if state == "done" and not task["assignee"]:
            return False
        with closing(self._connect()) as conn, conn:
            n = conn.execute("UPDATE tasks SET state = ?, done_at = ? WHERE id = ? AND state = ?",
                             (state, self.clock(), task_id, task["state"])).rowcount
            conn.execute("UPDATE task_offers SET state = 'closed', secret = NULL"
                         " WHERE task_id = ? AND state = 'offered'", (task_id,))
        if n and state == "done":
            self.team.add_event(task["assignee"], task["points"], "Task done: " + task["title"],
                                by, source="task:%d" % task_id)
        return n > 0

    # the member side, through the link

    def _offer(self, conn, raw):
        if not tokens.well_formed(raw):
            return None
        hashed = tokens.hash_token(raw)
        return conn.execute(
            "SELECT * FROM task_offers WHERE token_hash = ? OR id = (SELECT offer_id FROM"
            " task_links WHERE token_hash = ?)", (hashed, hashed)).fetchone()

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

    def answer(self, raw, accept, auto=False):
        """accepted, declined, taken (someone else was first), or invalid. auto: accept
        this one and every later task of the same skill (until the member stops it)."""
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
            if task["deadline"] and task["deadline"] < now:
                return "closed", task, lang     # too late to start: nothing is lost
            if self._busy(conn, offer["discord"], task["id"]):
                return "busy", task, lang       # the offer stays open
            self._take(conn, offer, task, now)
            if auto:
                self._auto_set(conn, offer["discord"], task["skill"], True)
            return "accepted", task, lang

    # the Discord message (grants.py)

    def offer_for_notice(self, value, states=("offered",), task_states=("open",)):
        """The offer behind a notice grant 'task:<id>' (or task-auto / task-given), with its
        link, or None when there is nothing left to send (answered, closed, already sent)."""
        try:
            offer_id = int(value.split(":", 1)[1])
        except (IndexError, ValueError):
            return None
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT o.id, o.discord, o.secret, o.state, t.title, t.details, t.skill, t.points,"
                " t.state AS task_state, t.kind, t.deadline, t.deadline_note, m.lang AS lang"
                " FROM task_offers o JOIN tasks t ON t.id = o.task_id LEFT JOIN members m"
                " ON m.discord = o.discord WHERE o.id = ?", (offer_id,)).fetchone()
        if not row or not row["secret"] or row["state"] not in states \
                or row["task_state"] not in task_states:
            return None
        out = dict(row)
        out["link"] = LINK + out.pop("secret")
        return out

    def offer_for_auto(self, value):
        return self.offer_for_notice(value, ("accepted",), ("taken",))

    # where the member finds a task again

    def record_dm(self, offer_id, channel, message):
        with closing(self._connect()) as conn, conn:
            conn.execute("UPDATE task_offers SET dm_channel = ?, dm_message = ? WHERE id = ?",
                         (str(channel), str(message), offer_id))

    def dm_link(self, offer_id):
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT dm_channel, dm_message FROM task_offers WHERE id = ?",
                               (offer_id,)).fetchone()
        return tx.MESSAGE_LINK % (row[0], row[1]) if row and row[0] and row[1] else None

    def page_link(self, offer_id):
        """A new link to the task page (an old offer has no stored link: only its hash)."""
        raw = tokens.new_token()
        with closing(self._connect()) as conn, conn:
            conn.execute("INSERT INTO task_links (token_hash, offer_id, at) VALUES (?,?,?)",
                         (tokens.hash_token(raw), offer_id, self.clock()))
        return LINK + raw

    def where(self, task):
        """The best link to a task a member holds: its Discord message, else a page link."""
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT id FROM task_offers WHERE task_id = ? AND discord = ?",
                               (task["id"], task["assignee"])).fetchone()
        if not row:
            return None
        return self.dm_link(row["id"]) or self.page_link(row["id"])

    # a member who needs more time on an assigned task

    def more_time(self, raw):
        with closing(self._connect()) as conn, conn:
            offer = self._offer(conn, raw)
            if offer is None:
                return "invalid"
            task = conn.execute("SELECT * FROM tasks WHERE id = ?", (offer["task_id"],)).fetchone()
            if task["kind"] != "assigned" or task["state"] != "taken" \
                    or task["assignee"] != offer["discord"]:
                return "invalid"
            conn.execute("INSERT OR IGNORE INTO task_time_requests (task_id, discord, at)"
                         " VALUES (?,?,?)", (task["id"], offer["discord"], self.clock()))
        return "asked"

    def time_requests(self):
        with closing(self._connect()) as conn:
            return [dict(r) for r in conn.execute(
                "SELECT r.*, t.title FROM task_time_requests r JOIN tasks t ON t.id = r.task_id"
                " ORDER BY r.at")]

    # "accept all tasks like this", per skill

    def _auto_set(self, conn, discord, skill, on):
        if on:
            conn.execute("INSERT OR IGNORE INTO task_auto (discord, skill, at) VALUES (?,?,?)",
                         (discord, skill, self.clock()))
            return True
        return conn.execute("DELETE FROM task_auto WHERE discord = ? AND skill = ?",
                            (discord, skill)).rowcount > 0

    def auto_skills(self, discord):
        with closing(self._connect()) as conn:
            return sorted(r[0] for r in conn.execute(
                "SELECT skill FROM task_auto WHERE discord = ?", (discord,)))

    def auto_list(self):
        with closing(self._connect()) as conn:
            return [dict(r) for r in conn.execute(
                "SELECT discord, skill, at FROM task_auto ORDER BY discord, skill")]

    def auto_revoke(self, discord, skill, by):
        with closing(self._connect()) as conn, conn:
            return self._auto_set(conn, discord, skill, False)

    def auto_off(self, raw):
        """The member stops it from the link of their DM: "auto_off", or "invalid"."""
        with closing(self._connect()) as conn, conn:
            offer = self._offer(conn, raw)
            if offer is None:
                return "invalid"
            skill = conn.execute("SELECT skill FROM tasks WHERE id = ?",
                                 (offer["task_id"],)).fetchone()[0]
            self._auto_set(conn, offer["discord"], skill, False)
        return "auto_off"

    def forget_secret(self, offer_id):
        with closing(self._connect()) as conn, conn:
            conn.execute("UPDATE task_offers SET secret = NULL WHERE id = ?", (offer_id,))


EMBED_MAX = 4000          # a Discord embed holds 4096 characters
TEXT_MAX = 1700          # a plain message holds 2000
ALL_LABEL = {"en": "Accept all tasks like this", "fr": "Accepter toutes les tâches de ce type"}
OPEN_LABEL = {"en": "Open the task", "fr": "Ouvrir la tâche"}


def _policy(kind, deadline, note, lang):
    if kind not in KINDS:
        raise ValueError("kind")
    deadline = _number(deadline)
    note = (note or "").strip()[:80] if isinstance(note, str) else ""
    lang = str(lang).strip().lower()[:30] if lang else None
    return kind, deadline, note, lang


def _number(value):
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise ValueError("deadline")
    return float(value)


LANGUAGES = {
    "en": ("english", "anglais"), "fr": ("french", "français", "francais"),
    "de": ("german", "deutsch", "allemand"), "es": ("spanish", "español", "espanol", "espagnol"),
    "it": ("italian", "italiano", "italien"), "pt": ("portuguese", "português", "portugues",
                                                       "portugais"),
    "ru": ("russian", "русский", "russe"), "ja": ("japanese", "日本語", "japonais"),
    "zh": ("chinese", "中文", "chinois"), "ko": ("korean", "한국어", "coréen", "coreen"),
    "nl": ("dutch", "nederlands", "néerlandais"), "pl": ("polish", "polski", "polonais"),
    "tr": ("turkish", "türkçe", "turc"), "ar": ("arabic", "العربية", "arabe"),
    "uk": ("ukrainian", "українська", "ukrainien"), "sv": ("swedish", "svenska", "suédois"),
}


def _words(text):
    return {w for w in re.split(r"[^\w]+", (text or "").lower()) if w}


def lang_code(text):
    """'French', 'français' or 'fr' -> 'fr'; anything unknown stays as typed."""
    words = _words(text)
    for code, names in LANGUAGES.items():
        if code in words or words & set(names):
            return code
    return str(text or "").strip().lower()


def member_languages(conn, discord):
    """The language codes of a translator: those they wrote in their application, else the
    language of their profile."""
    found = set()
    for row in conn.execute("SELECT languages FROM applications WHERE lower(discord) = lower(?)"
                            " AND status IN ('approved', 'pending')", (discord,)):
        words = _words(row[0])
        for code, names in LANGUAGES.items():
            if code in words or words & set(names):
                found.add(code)
    if not found:
        row = conn.execute("SELECT lang FROM members WHERE discord = ?", (discord,)).fetchone()
        if row and row[0]:
            found.add(row[0])
    return found


def _cut(text, limit):
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0] + "… (the whole description is on the task page)"


def _rules_line(offer, lang):
    fr = tx.french(lang)
    loss = tx.points(tx.PROPOSED_LOSS)
    if fr:
        return ("Facultatif : refuser ou ignorer ne coûte rien. Une fois acceptée, à rendre avant "
                "l'échéance (%s), sinon %s en moins (une seule fois)." % (tx.due(offer, lang), loss))
    return ("Optional: declining or ignoring it costs nothing. Once accepted, finish it by the "
            "deadline (%s) or lose %s (once)." % (tx.due(offer, lang), loss))


def notice_text(offer):
    """The Discord message of an offer (plain text, for a client without embeds)."""
    lang = offer.get("lang")
    fr = tx.french(lang)
    details = _cut(offer["details"].strip(), TEXT_MAX)
    head = ("Nouvelle tâche pour vous dans la Raye Team : **%s** (%s)." if fr else
            "New task for you in the Raye Team: **%s** (%s).") % (offer["title"],
                                                                   tx.points(offer["points"]))
    lines = [head]
    if details:
        lines.append(details)
    lines.append(_rules_line(offer, lang) + (" Lisez la page, puis acceptez ou refusez : " if fr
                                              else " Read the page, then accept or decline: ")
                 + offer["link"])
    return "\n\n".join(lines)


def notice_message(offer):
    """The offer as a Discord embed with two link buttons (the DM the members get)."""
    lang = offer.get("lang") if offer.get("lang") in ("fr", "en") else "en"
    fr = tx.french(lang)
    details = _cut(offer["details"].strip(), EMBED_MAX - 600)
    intro = "Nouvelle tâche proposée dans la Raye Team." if fr else "New task offered in the Raye Team."
    footer = _rules_line(offer, lang)
    embed = {"title": offer["title"][:256], "color": 0x7B3CFF,
             "description": (intro + "\n\n" + details).strip(),
             "fields": [{"name": "Points", "value": str(offer["points"]), "inline": True},
                        {"name": "Compétence" if fr else "Skill",
                         "value": str(offer.get("skill") or "-"), "inline": True},
                        {"name": "Échéance" if fr else "Deadline", "value": tx.due(offer, lang),
                         "inline": True}],
             "footer": {"text": footer[:2000]}}
    buttons = [{"type": 2, "style": 5, "label": OPEN_LABEL[lang], "url": offer["link"]},
               {"type": 2, "style": 5, "label": ALL_LABEL[lang], "url": offer["link"] + FLAG_ALL}]
    return {"embeds": [embed], "components": [{"type": 1, "components": buttons}]}


def given_message(offer):
    """An assigned task, given (no decline): the embed with the page link."""
    lang = offer.get("lang") if offer.get("lang") in ("fr", "en") else "en"
    fr = tx.french(lang)
    details = _cut(offer["details"].strip(), EMBED_MAX - 600)
    loss = tx.points(tx.loss_for(offer))
    intro = ("L'équipe vous confie une tâche obligatoire." if fr else
             "The team gave you a mandatory task.")
    rule = ("Pas rendue à l'échéance : %s en moins (une seule fois). Besoin de plus de temps ? "
            "Dites-le depuis la page : l'équipe est prévenue." % loss if fr else
            "Not done by the deadline: you lose %s (once). Need more time? Say so on the page: "
            "the staff are told." % loss)
    embed = {"title": offer["title"][:256], "color": 0xE0A100,
             "description": (intro + "\n\n" + details).strip(),
             "fields": [{"name": "Points", "value": str(offer["points"]), "inline": True},
                        {"name": "Échéance" if fr else "Deadline", "value": tx.due(offer, lang),
                         "inline": True}],
             "footer": {"text": rule[:2000]}}
    button = {"type": 2, "style": 5, "label": OPEN_LABEL[lang], "url": offer["link"]}
    return {"embeds": [embed], "components": [{"type": 1, "components": [button]}]}


def auto_message(offer):
    """"Accepted for you": the task was taken because of the member's choice; one button stops it."""
    lang = offer.get("lang") if offer.get("lang") in ("fr", "en") else "en"
    fr = tx.french(lang)
    text = ("Tâche prise pour vous (vous avez choisi d'accepter toutes les tâches « %s ») : %s "
            "(%s). %s" if fr else
            "Task taken for you (you chose to accept every \"%s\" task): %s (%s). %s") % (
        offer.get("skill"), offer["title"], tx.points(offer["points"]), _rules_line(offer, lang))
    embed = {"title": offer["title"][:256], "color": 0x7B3CFF, "description": text[:EMBED_MAX],
             "fields": [{"name": "Échéance" if fr else "Deadline", "value": tx.due(offer, lang),
                         "inline": True}]}
    stop = {"fr": "Ne plus accepter automatiquement", "en": "Stop accepting automatically"}[lang]
    buttons = [{"type": 2, "style": 5, "label": OPEN_LABEL[lang], "url": offer["link"]},
               {"type": 2, "style": 5, "label": stop, "url": offer["link"] + FLAG_OFF}]
    return {"embeds": [embed], "components": [{"type": 1, "components": buttons}]}


def _shown(state, task):
    """What the member reads: an offer closed because someone else took the
    task says so; one closed because the staff withdrew the task says closed."""
    if state == "closed" and task["state"] in ("taken", "done"):
        return "taken"
    return state
