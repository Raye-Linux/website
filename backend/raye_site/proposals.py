"""Tasks the local AI proposes from the Discord bugs and ideas backlog.

The AI (the same Ollama as task_proof) reads the backlog and answers with
tasks: title, details, skill, points, size, the access needed (none, repo,
lab server) and how sure it is. The assignee is NOT the AI's choice: plain
rules pick it.

    * only active members with the right role, away members left out;
    * one task at a time: not someone who holds a task or already has a
      proposal waiting;
    * repo work needs the member's GitHub account;
    * lab server work goes to the owner, or to a level 3 member who fits;
    * the owner also gets a weekly minimum of maintenance, website and server
      tasks.

Staff accepts (the task is created and the offer goes out as a Discord
embed), edits or rejects. The default is approval required. Staff can turn on
auto-accept for small, or small and medium, tasks: only when the AI is sure,
the assignee is a member (never the owner), and no lab access is needed.
Every automatic decision is marked and can be undone.

Never proposed again: something already proposed (even rejected), already a
task, done, or in an open pull request; and the ideas the owner gave to
developers until RESERVED_UNTIL."""

import calendar
import json
import logging
import os
import re
import urllib.request
from contextlib import closing

from . import listing
from . import team as tm
from . import ai_client
from . import tasks as tk

log = logging.getLogger(__name__)

OWNER = "owner"
OWNER_WEEKLY_MIN = 3
OWNER_KINDS = ("maintenance", "website", "server")
ALL_KINDS = ("bug", "idea", "maintenance", "website", "server", "other")
RESERVED_UNTIL = calendar.timegm((2026, 12, 19, 0, 0, 0))
# the ideas given to developers as team tasks #2 to #4: every word must be in the title
RESERVED = (("volume", "slider"), ("equalizer",), ("file", "types", "new"),
            ("file", "types", "right-click"))
SIZES, ACCESS = ("S", "M", "L"), ("none", "repo", "lab")
AUTO_MODES = ("off", "small", "medium", "all")
AUTO_MIN_CONFIDENCE = 0.8
SIMILAR = 0.6
STOP = {"the", "a", "an", "to", "in", "of", "on", "for", "and", "or", "with", "is", "are", "add",
        "fix"}
FIELDS = ("title", "details", "skill", "points", "size", "access", "assignee")

SCHEMA = """
CREATE TABLE IF NOT EXISTS proposals (
    id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, details TEXT NOT NULL DEFAULT '',
    skill TEXT NOT NULL, points INTEGER NOT NULL, size TEXT NOT NULL, access TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'other', source TEXT NOT NULL, confidence REAL NOT NULL,
    assignee TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'proposed'
        CHECK (state IN ('proposed', 'accepted', 'rejected')),
    task_id INTEGER, decided_by TEXT, decided_at REAL, created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS team_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

PROMPT = (
    "You help the Raye Linux team turn its Discord #bugs, Discord #ideas, GitHub repository "
    "findings, Claude notes, and each member's application profile into concrete, personalized "
    "tasks so nobody gets lost and everyone knows exactly where to go and what to do. "
    "Reply with JSON only: {\"tasks\": [ ... ]}. Each task has: "
    "title (4 to 120 characters), details (clear step-by-step instructions naming the exact "
    "repository, path, channel, or page to go to and how to verify it), skill (one of %s), "
    "points (1 to %d: 3 small, 5 medium, 8 or more big), size (S under a day, M one session, "
    "L several), access (none for testing/moderation/team/admin/non-code, repo when a GitHub PR "
    "is needed, lab only when the lab server is needed), kind (bug, idea, maintenance, website, "
    "server or other), source (the backlog title/id or member role track it comes from), "
    "target (optional exact Discord username from AVAILABLE MEMBERS when tailored to that "
    "person's application), and confidence (0 to 1: how sure you are the task is clear and doable).\n"
    "ROLE-SPECIFIC & PERSONALIZATION RULES:\n"
    "1) Always read AVAILABLE MEMBERS and match tasks to their exact roles and application details "
    "(languages, skills, hardware, specialty, why they joined) so every active role gets clear, "
    "actionable work:\n"
    "   - developer: prioritize BUG FIXES (kind='bug', weekly cadence) first, then high-impact "
    "monthly ideas (kind='idea'), matching their stack and naming the exact Raye-Linux/<repo> "
    "and dev branch (access='repo').\n"
    "   - translator: match the EXACT language(s) in their application, naming the exact repo "
    "and translation files (po/, locales/, or website pages) to translate or proofread "
    "(access='repo' if GitHub linked, else 'none').\n"
    "   - beta / public-beta / beta-dev: concrete testing checklists tailored to the hardware "
    "or setup in their application (beta-dev tests Raye 4.0 Dev builds and new fixes; beta and "
    "public-beta test release/beta updates and bug reproductions), stating exact steps and where "
    "to report logs/screenshots (access='none').\n"
    "   - moderator: Discord community & #bugs/#ideas triage, checking reports, helping newcomers "
    "or keeping threads clean (access='none').\n"
    "   - team (Raye Team): cross-team coordination, reviewing open proofs/PRs, triaging bugs, "
    "unblocking contributors, or release checks (access='none').\n"
    "   - admin: team administration, reviewing pending applications/roles, checking permissions "
    "or release readiness, handling escalations (access='none').\n"
    "   - other: match their specialty (designer/animator/writer/events/support) and application "
    "skills (access='none').\n"
    "2) Put real BUG FIXES (kind='bug') FIRST — bug fixes are always top priority (weekly cadence).\n"
    "3) Only include genuinely high-impact, useful IDEAS (kind='idea') for the monthly release "
    "cycle; skip trivial, vague, low-value, or noisy suggestions.\n"
    "4) Spread tasks across different available roles and members (at most one targeted task per "
    "available member). Never invent a bug that is not supported by the text. Skip anything "
    "already listed under ALREADY. At most %d tasks.\n\n"
    "AVAILABLE MEMBERS (from applications & team profiles):\n%s\n\n"
    "ALREADY:\n%s\n\nBACKLOG:\n%s")
MAX_TASKS = 12


def parse_backlog(text):
    """[{'title', 'area', 'size', 'details'}] from the rows of the backlog tables."""
    items = []
    for line in (text or "").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not line.lstrip().startswith("|") or len(cells) < 3 or set(cells[0]) <= set("-: ") \
                or cells[0].lower() == "title":
            continue
        items.append({"title": cells[0], "area": cells[-2], "size": cells[-1],
                      "details": " | ".join(cells[1:-2])})
    return items


def words(text):
    return {w for w in re.findall(r"[a-z0-9_-]+", (text or "").lower()) if w not in STOP}


def similar(a, b):
    wa, wb = words(a), words(b)
    return bool(wa and wb) and len(wa & wb) / len(wa | wb) >= SIMILAR


def reserved(title):
    got = words(title)
    return any(set(keys) <= got for keys in RESERVED)


def ollama_ai(url, model, timeout=120, opener=None, claude_key=None, claude_model=None):
    """A callable(prompt) -> text for generate(): local Ollama first, Claude Haiku fallback."""
    if not url and not claude_key:
        return None

    def ask(prompt):
        if url:
            try:
                return ai_client.ask_ollama_raw(
                    url, model, [{"role": "user", "content": prompt}],
                    fmt="json", timeout=timeout, num_predict=1800, temperature=0.2,
                    opener=opener, max_bytes=1 << 20,
                )
            except Exception as exc:
                if not claude_key:
                    raise
                log.warning("proposals local Ollama failed (%s), falling back to Claude Haiku",
                            type(exc).__name__)
        return ai_client.ask_claude_text(
            claude_key, [{"role": "user", "content": prompt}],
            model=claude_model, max_tokens=4096, timeout=min(timeout, 60),
            opener=opener, max_bytes=1 << 20,
        )
    return ask


def _items(raw):
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        raw = raw or ""
        a, b = raw.find("["), raw.rfind("]")
        try:
            data = json.loads(raw[a:b + 1]) if 0 <= a < b else []
        except ValueError:
            return []
    if isinstance(data, dict):
        data = data.get("tasks")
    return [d for d in data if isinstance(d, dict)] if isinstance(data, list) else []


def _clean(d):
    """A proposal from the AI's item, or None when it is not valid."""
    try:
        title, details = str(d["title"]).strip(), str(d.get("details") or "").strip()
        points, skill = int(d["points"]), d["skill"]
        if not (tk.TITLE_MIN <= len(title) <= tk.TITLE_MAX) or skill not in tk.SKILLS \
                or not 1 <= points <= tm.EVENT_MAX or len(details) > tk.DETAILS_MAX:
            return None
        size = d.get("size") if d.get("size") in SIZES else "M"
        access = d.get("access") if d.get("access") in ACCESS else "repo"
        kind = d.get("kind") if d.get("kind") in ALL_KINDS else "other"
        conf = max(0.0, min(1.0, float(d.get("confidence", 0.5))))
    except (KeyError, TypeError, ValueError):
        return None
    target = str(d.get("target") or "").strip().lower()[:60]
    return {"title": title, "details": details, "skill": skill, "points": points, "size": size,
            "access": access, "kind": kind, "confidence": conf, "target": target,
            "source": str(d.get("source") or title)[:80]}


class Proposals:
    def __init__(self, team, tasks):
        self.team, self.tasks = team, tasks
        self.clock = team.clock

    def _connect(self):
        return self.team._connect()

    def init(self):
        with closing(self._connect()) as conn:
            conn.executescript(SCHEMA)

    # settings

    def auto_mode(self):
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT value FROM team_settings WHERE key = 'auto_accept'"
                               ).fetchone()
        return row[0] if row and row[0] in AUTO_MODES else "off"

    def set_auto(self, mode, by):
        if mode not in AUTO_MODES:
            raise ValueError("mode")
        with closing(self._connect()) as conn, conn:
            conn.execute("INSERT OR REPLACE INTO team_settings VALUES ('auto_accept', ?)", (mode,))
        log.info("auto-accept of proposed tasks set to %s by %s", mode, by)

    # reading

    def get(self, pid):
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT * FROM proposals WHERE id = ?", (pid,)).fetchone()
        return dict(row) if row else None

    def list(self, state=None):
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM proposals" + (" WHERE state = ?" if state else "")
                + " ORDER BY id DESC LIMIT 200", (state,) if state else ()).fetchall()
        return [dict(r) for r in rows]

    def page(self, query):
        """The panel's list: filtered, counted and cut in pages."""
        base = ("SELECT p.*, CASE WHEN p.state = 'accepted' AND EXISTS (SELECT 1 FROM tasks t"
                " WHERE t.id = p.task_id AND t.state = 'done') THEN 'done' ELSE p.state END AS stage"
                " FROM proposals p")
        filters = [
            listing.Filter("state", "State", [
                ("waiting", "Waiting", "stage = 'proposed'", ()),
                ("accepted", "Accepted", "stage = 'accepted'", ()),
                ("refused", "Refused", "stage = 'rejected'", ()),
                ("done", "Done", "stage = 'done'", ())], any_label="Any state"),
            listing.equals("role", "Role", "skill", [(k, k) for k in tk.SKILLS], "Any role"),
            listing.periods("date", "Date", "created_at", self.clock())]
        sorts = [("waiting", "Waiting first", "(stage = 'proposed') DESC, id DESC"),
                 ("newest", "Newest", "created_at DESC, id DESC"), ("oldest", "Oldest", "created_at, id"),
                 ("name", "Name", "fold(title), id")]
        with closing(self._connect()) as conn:
            return listing.run(conn, base, (), filters, sorts, query, ("title", "assignee", "details"))

    # making proposals

    def _known_titles(self):
        with closing(self._connect()) as conn:
            return ([r[0] for r in conn.execute("SELECT title FROM tasks")]
                    + [r[0] for r in conn.execute("SELECT title FROM proposals")])

    def _known_sources(self):
        with closing(self._connect()) as conn:
            return {r[0] for r in conn.execute("SELECT source FROM proposals")}

    def _member_app_profile(self, conn, discord):
        """Merged summary of a member's latest applications (languages, skills, why)."""
        rows = conn.execute(
            "SELECT role, languages, skills, why, lang FROM applications"
            " WHERE lower(discord) = lower(?) ORDER BY created_at DESC LIMIT 5",
            (discord,),
        ).fetchall()
        langs, skills, why = [], [], []
        for r in rows:
            if r["languages"] and r["languages"].strip() not in langs:
                langs.append(r["languages"].strip())
            if r["skills"] and r["skills"].strip() not in skills:
                skills.append(r["skills"].strip())
            if r["why"] and r["why"].strip() not in why:
                why.append(r["why"].strip())
        return {
            "languages": ", ".join(langs)[:140],
            "skills": " / ".join(skills)[:260],
            "why": " / ".join(why)[:260],
        }

    def member_profiles(self):
        """Available active members enriched with their roles and application profile."""
        with closing(self._connect()) as conn:
            busy, now = self._busy(conn), self.clock()
            cols = {r[1] for r in conn.execute("PRAGMA table_info(members)")}
            extra = ""
            if "specialty" in cols:
                extra += ", specialty"
            if "about" in cols:
                extra += ", about"
            rows = conn.execute(
                "SELECT discord, roles, github, level3, away_until, score" + extra
                + " FROM members WHERE status = 'active' ORDER BY score DESC, joined_at"
            ).fetchall()
            done_bug_week = {
                r[0] for r in conn.execute(
                    "SELECT DISTINCT assignee FROM tasks WHERE state = 'done'"
                    " AND COALESCE(kind, 'other') = 'bug' AND done_at > ? AND assignee IS NOT NULL",
                    (now - 7 * 86400,),
                )
            }
            out = []
            for r in rows:
                if r["discord"] in busy:
                    continue
                if r["away_until"] and r["away_until"] > now:
                    continue
                site_roles = [x[5:] for x in json.loads(r["roles"] or "[]")
                              if x.startswith("site:") and x[5:] in tk.SKILLS]
                if not site_roles:
                    continue
                app = self._member_app_profile(conn, r["discord"])
                out.append({
                    "discord": r["discord"],
                    "roles": site_roles,
                    "github": bool(r["github"]),
                    "level3": bool(r["level3"]),
                    "score": r["score"],
                    "specialty": (r["specialty"] if "specialty" in cols else None) or "",
                    "about": (r["about"] if "about" in cols else None) or "",
                    "languages": app["languages"],
                    "skills": app["skills"],
                    "why": app["why"],
                    "bug_done_week": r["discord"] in done_bug_week,
                })
        return out

    @staticmethod
    def format_profiles(profiles):
        if not profiles:
            return "(none available)"
        lines = []
        for p in profiles[:30]:
            bits = [
                f"- {p['discord']} | roles: {', '.join(p['roles'])}",
                f"github: {'yes' if p['github'] else 'no'}",
                f"bug_this_week: {'yes' if p['bug_done_week'] else 'no'}",
            ]
            if p["specialty"]:
                bits.append("specialty: " + p["specialty"])
            if p["about"]:
                bits.append("about: " + " ".join(p["about"].split())[:120])
            if p["languages"]:
                bits.append("languages: " + " ".join(p["languages"].split())[:100])
            if p["skills"]:
                bits.append("app_skills: " + " ".join(p["skills"].split())[:180])
            if p["why"]:
                bits.append("app_goal: " + " ".join(p["why"].split())[:160])
            lines.append(" | ".join(bits))
        return "\n".join(lines)[:8000]

    def generate(self, backlog, ai, open_prs=()):
        """Ask the AI, keep what is new and valid, assign it. Returns the ids."""
        self.last_error = None
        known = self._known_titles()
        already = "\n".join("- " + t for t in (known + list(open_prs))[-80:]) or "(nothing)"
        roster = self.format_profiles(self.member_profiles())
        prompt = PROMPT % (", ".join(tk.SKILLS), tm.EVENT_MAX, MAX_TASKS, roster, already, backlog[:26000])
        try:
            raw = ai(prompt)
        except Exception as exc:
            self.last_error = type(exc).__name__
            log.info("task AI not reached (%s)", self.last_error)
            return []
        cleaned = []
        for d in _items(raw)[:MAX_TASKS]:
            item = _clean(d)
            if item is not None:
                cleaned.append(item)
        # Always prioritize bug fixes first before feature ideas or other tasks
        cleaned.sort(key=lambda it: (0 if it["kind"] == "bug" else 1, -it["confidence"]))
        ids = []
        for item in cleaned:
            if self.clock() < RESERVED_UNTIL and reserved(item["title"]):
                continue
            titles = self._known_titles() + list(open_prs)
            if item["source"] in self._known_sources() \
                    or any(similar(item["title"], t) for t in titles):
                continue
            ids.append(self._insert(item))
        return ids

    def _insert(self, item):
        assignee = self.assign(item)
        with closing(self._connect()) as conn, conn:
            cur = conn.execute(
                "INSERT INTO proposals (title, details, skill, points, size, access, kind, source,"
                " confidence, assignee, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (item["title"], item["details"], item["skill"], item["points"], item["size"],
                 item["access"], item["kind"], item["source"], item["confidence"], assignee,
                 self.clock()))
        pid = cur.lastrowid
        if self._auto_ok(item, assignee):
            self.accept(pid, "auto")
        return pid

    def _auto_ok(self, item, assignee):
        sizes = {"small": ("S",), "medium": ("S", "M"), "all": SIZES}.get(self.auto_mode(), ())
        return (item["size"] in sizes and item["confidence"] >= AUTO_MIN_CONFIDENCE
                and assignee != OWNER and item["access"] != "lab")

    # the assignee

    def _busy(self, conn):
        """Members who hold a task, have a live task offer, or already have a proposal waiting."""
        busy = {r[0] for r in conn.execute(
            "SELECT assignee FROM tasks WHERE state = 'taken' AND assignee IS NOT NULL")}
        busy |= {r[0] for r in conn.execute(
            "SELECT assignee FROM proposals WHERE state = 'proposed'")}
        busy |= {r[0] for r in conn.execute(
            "SELECT DISTINCT o.discord FROM task_offers o"
            " JOIN tasks t ON t.id = o.task_id"
            " WHERE t.state = 'open' AND o.state = 'offered'")}
        return busy

    def _owner_load(self, conn):
        since = self.clock() - 7 * 86400
        return (conn.execute("SELECT COUNT(*) FROM tasks WHERE assignee = ? AND created_at > ?",
                             (OWNER, since)).fetchone()[0]
                + conn.execute("SELECT COUNT(*) FROM proposals WHERE assignee = ? AND state ="
                               " 'proposed' AND created_at > ?", (OWNER, since)).fetchone()[0])

    def assign(self, item):
        with closing(self._connect()) as conn:
            if item["kind"] in OWNER_KINDS and self._owner_load(conn) < OWNER_WEEKLY_MIN:
                return OWNER
            busy, now = self._busy(conn), self.clock()
            cols = {r[1] for r in conn.execute("PRAGMA table_info(members)")}
            extra = (", specialty" if "specialty" in cols else "") + (", about" if "about" in cols else "")
            rows = conn.execute(
                "SELECT discord, roles, github, level3, away_until" + extra
                + " FROM members WHERE status = 'active' ORDER BY score DESC, joined_at"
            ).fetchall()
            done_bug_week = set()
            if item["kind"] == "bug":
                done_bug_week = {
                    r[0] for r in conn.execute(
                        "SELECT DISTINCT assignee FROM tasks WHERE state = 'done'"
                        " AND COALESCE(kind, 'other') = 'bug' AND done_at > ? AND assignee IS NOT NULL",
                        (now - 7 * 86400,),
                    )
                }
            eligible = []
            for m in rows:
                if m["discord"] in busy or "site:" + item["skill"] not in json.loads(m["roles"]):
                    continue
                if m["away_until"] and m["away_until"] > now:
                    continue
                if item["access"] == "lab" and not m["level3"]:
                    continue        # lab work never goes to someone without server access
                if item["access"] in ("repo", "lab") and not m["github"]:
                    continue
                eligible.append(m)
            if not eligible:
                return OWNER
            # 1) Honor AI's personalized target if it is an eligible member for this skill/access
            target = (item.get("target") or "").strip().lower()
            if target:
                for m in eligible:
                    if m["discord"].lower() == target:
                        return m["discord"]
            # 2) Otherwise rank eligible members: bug-fix weekly priority, then application profile match
            task_words = words(item.get("title", "") + " " + item.get("details", ""))
            scored = []
            for idx, m in enumerate(eligible):
                app = self._member_app_profile(conn, m["discord"])
                profile_text = " ".join(filter(None, (
                    app["languages"], app["skills"], app["why"],
                    m["specialty"] if "specialty" in cols else "",
                    m["about"] if "about" in cols else "",
                )))
                overlap = len(task_words & words(profile_text)) if profile_text else 0
                bug_rank = 1 if (item["kind"] == "bug" and m["discord"] in done_bug_week) else 0
                scored.append((bug_rank, -overlap, idx, m["discord"]))
        scored.sort()
        return scored[0][3]

    # staff decisions

    def accept(self, pid, by):
        """Create the task and offer it to the assignee. Returns the task id, or
        None when the proposal is not waiting any more."""
        p = self.get(pid)
        if not p or p["state"] != "proposed":
            return None
        tid = self.tasks.create(p["title"], p["details"], p["skill"], p["points"], by,
                                kind=p.get("kind") or "other")
        with closing(self._connect()) as conn, conn:
            n = conn.execute("UPDATE proposals SET state = 'accepted', task_id = ?, decided_by = ?,"
                             " decided_at = ? WHERE id = ? AND state = 'proposed'",
                             (tid, by[:80], self.clock(), pid)).rowcount
            if n and p["assignee"] == OWNER:
                conn.execute("UPDATE tasks SET state = 'taken', assignee = ?, taken_at = ?"
                             " WHERE id = ?", (OWNER, self.clock(), tid))
        if not n:
            self.tasks.set_state(tid, "closed", by)
            return None
        if p["assignee"] != OWNER:
            self.tasks.offer(tid, by, only=[p["assignee"]])
        return tid

    def reject(self, pid, by):
        with closing(self._connect()) as conn, conn:
            return conn.execute(
                "UPDATE proposals SET state = 'rejected', decided_by = ?, decided_at = ?"
                " WHERE id = ? AND state = 'proposed'", (by[:80], self.clock(), pid)).rowcount > 0

    def edit(self, pid, fields, by):
        p = self.get(pid)
        if not p or p["state"] != "proposed":
            return False
        new = dict(p)
        new.update({k: fields[k] for k in FIELDS if k in fields})
        item = _clean(dict(new, source=p["source"], confidence=p["confidence"], kind=p["kind"]))
        if item is None or new["size"] not in SIZES or new["access"] not in ACCESS:
            raise ValueError("proposal")
        who = str(new["assignee"])
        if who != OWNER:
            with closing(self._connect()) as conn:
                if not conn.execute("SELECT 1 FROM members WHERE discord = ? AND status ="
                                    " 'active'", (who,)).fetchone():
                    raise ValueError("assignee")
        with closing(self._connect()) as conn, conn:
            conn.execute("UPDATE proposals SET title = ?, details = ?, skill = ?, points = ?,"
                         " size = ?, access = ?, assignee = ? WHERE id = ?",
                         (item["title"], item["details"], item["skill"], item["points"],
                          new["size"], new["access"], who, pid))
        return True

    def undo(self, pid, by):
        """Take back an accepted proposal (above all an automatic one): the task is
        closed, the open offer too, and the proposal is not proposed again."""
        p = self.get(pid)
        if not p or p["state"] != "accepted" or not p["task_id"]:
            return False
        task = self.tasks.get(p["task_id"])
        if task and (task["state"] == "done" or self.tasks.accepting(task["id"])):
            return False
        if task and task["state"] != "closed":
            if task["state"] == "taken" and task["assignee"] == OWNER:
                with closing(self._connect()) as conn, conn:
                    conn.execute("UPDATE tasks SET state = 'open', assignee = NULL WHERE id = ?",
                                 (task["id"],))
            self.tasks.set_state(task["id"], "closed", by)
        with closing(self._connect()) as conn, conn:
            conn.execute("UPDATE proposals SET state = 'rejected', decided_by = ?, decided_at = ?"
                         " WHERE id = ?", ("undone by " + by[:60], self.clock(), pid))
        return True


def main(argv=None):
    import argparse
    from .applications import Store
    from . import backlog_sync, grants
    p = argparse.ArgumentParser(description="Propose team tasks from live Discord, GitHub and Claude notes.")
    p.add_argument("--db", default="/var/lib/raye-site/site.db")
    p.add_argument("--backlog", default=os.environ.get("RAYE_PROPOSALS_BACKLOG",
                                                       "/var/lib/raye-site/backlog.md"))
    p.add_argument("--ollama", default=os.environ.get("RAYE_AI_OLLAMA_URL", "http://127.0.0.1:11434"))
    p.add_argument("--model", default=os.environ.get("RAYE_AI_OLLAMA_MODEL", "TechorayeAI:latest"))
    p.add_argument("--prs", default=os.environ.get("RAYE_PROPOSALS_PRS", "/var/lib/raye-site/open-prs.txt"),
                   help="a text file, one open pull request title per line")
    p.add_argument("--conf", default="/etc/raye-site/team-discord.json")
    p.add_argument("--sync", action="store_true",
                   default=os.environ.get("RAYE_PROPOSALS_SYNC", "1") not in ("0", "false", "no"),
                   help="refresh backlog from live Discord #bugs/#ideas + VM 114 GitHub/Claude notes")
    args = p.parse_args(argv)
    team = tm.Team(Store(args.db))
    team.init()
    tasks = tk.Tasks(team)
    tasks.init()
    prop = Proposals(team, tasks)
    prop.init()
    discord_client, conf = None, {}
    if args.sync and os.path.isfile(args.conf) and os.path.isfile(grants.TOKEN_FILE):
        try:
            with open(args.conf, encoding="utf-8") as f:
                conf = json.load(f)
            with open(grants.TOKEN_FILE, encoding="utf-8") as f:
                tok = f.read().strip()
            if tok and conf.get("guild"):
                discord_client = grants.Discord(tok, conf["guild"])
                info = backlog_sync.sync_live_backlog(conf, discord_client, args.backlog)
                log.info("backlog synced: %d bugs, %d ideas, github=%s, claude=%s",
                         info["bugs"], info["ideas"], info["has_github"], info["has_claude"])
        except Exception as exc:
            log.warning("live backlog sync failed (%s), using existing backlog file", type(exc).__name__)
    claude_key = ai_client.load_claude_key()
    ai = ollama_ai(args.ollama, args.model, claude_key=claude_key,
                   claude_model=ai_client.default_claude_model())
    if ai is None:
        raise SystemExit("no AI server configured")
    prs = open(args.prs, encoding="utf-8").read().splitlines() if args.prs and os.path.isfile(args.prs) else []
    with open(args.backlog, encoding="utf-8") as f:
        ids = prop.generate(f.read(), ai, prs)
    if ids and discord_client and conf.get("team_channel"):
        created = [prop.get(pid) for pid in ids]
        backlog_sync.post_digest(discord_client, conf["team_channel"], [c for c in created if c])
    elif getattr(prop, "last_error", None) and discord_client and conf.get("team_channel"):
        role_id = (conf.get("roles") or {}).get("team")
        backlog_sync.post_failure_alert(discord_client, conf["team_channel"], role_id, prop.last_error)
    print("%d tasks proposed" % len(ids))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
