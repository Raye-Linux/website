"""Moderator probation: automatic onboarding task and graduation to full Moderator.

When a member becomes a Moderator (via application acceptance or staff panel):
  1. They receive the `moderator_probation` Discord role immediately.
  2. They receive a concrete probation task explaining what to do:
     - Answer member questions in the support / #help channels (>= 3 replies, or a verified
       help/solved mark in discord_good).
     - Handle at least 1 support ticket (exported from RivenBot's TicketHistory to tickets.json).
     - Keep clean standing (zero counted sanctions, not frozen).
  3. Once all criteria are satisfied, grants.py automatically ends probation
     (`team.set_flag(name, "probation", False, "auto:probation-passed")`), swapping
     `moderator_probation` -> full `moderator`, completing their probation task,
     queueing the promotion kit/email, and announcing the graduation in #team.
"""

import json
import logging
import sqlite3
import time
from contextlib import closing

from . import discord_activity, sanctions

log = logging.getLogger(__name__)

TICKETS_FILE = "/var/lib/raye-team-sanctions/tickets.json"
MIN_TICKETS = 1
MIN_HELP_REPLIES = 3
CHECK_EVERY = 900          # check Discord help replies at most every 15 minutes
TASK_TAG = "[probation-mod]"

TASK_TEXT = {
    "en": (
        "Probation Moderator: help members & handle 1 ticket",
        "Welcome to Moderator Probation! Complete these two steps to graduate automatically to "
        "full Moderator (no manual review needed):\n"
        "1. Answer member questions helpfully in the #help / support channels (at least 3 helpful "
        "replies, or 1 answer marked solved/approved).\n"
        "2. Claim and resolve at least 1 support ticket from start to finish.\n"
        "3. Keep clean standing with zero sanctions.\n"
        "Once completed, your Moderator Probation role will automatically swap to the full "
        "Moderator role and you will receive confirmation by email and Discord DM.",
    ),
    "fr": (
        "Modérateur Probation : aider les membres et traiter 1 ticket",
        "Bienvenue en probation Modérateur ! Complète ces deux étapes pour passer automatiquement "
        "Modérateur complet (sans attente manuelle) :\n"
        "1. Réponds aux questions des membres dans les salons d'aide (#help / support) "
        "(au moins 3 réponses utiles, ou 1 réponse marquée résolue/approuvée).\n"
        "2. Prends en charge et résous au moins 1 ticket de support du début à la fin.\n"
        "3. Garde un dossier propre sans sanction.\n"
        "Dès que c'est validé, ton rôle Modérateur Probation sera automatiquement remplacé par "
        "le rôle Modérateur complet avec confirmation par courriel et DM Discord.",
    ),
}


def read_tickets(path=TICKETS_FILE):
    """Return list of normalized ticket records exported by RivenBot."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    items = data.get("tickets") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    out = []
    for t in items:
        if not isinstance(t, dict) or not t.get("id"):
            continue
        at = t.get("closedAt") or t.get("at") or t.get("openedAt") or 0
        try:
            at = int(at)
        except (TypeError, ValueError):
            at = 0
        out.append({
            "id": str(t["id"]),
            "userId": str(t.get("userId") or ""),
            "claimedBy": str(t.get("claimedBy") or ""),
            "closedBy": str(t.get("closedBy") or ""),
            "resolved": bool(t.get("resolved", True)),
            "at": at,
        })
    return out


def probation_since(conn, discord, joined_at):
    """Best timestamp of when `discord` entered moderator probation."""
    row = conn.execute(
        "SELECT MAX(at) FROM member_events WHERE discord = ?"
        " AND (reason LIKE '%accepted as moderator%' OR reason LIKE '%moderator role given%'"
        " OR reason LIKE 'probation set to 1%')",
        (discord,),
    ).fetchone()
    ts = row[0] if row and row[0] else (joined_at or 0)
    # 24h grace before formal acceptance so immediate pre-acceptance help/tickets count too
    return max(0, float(ts) - 86400)


def count_tickets_handled(tickets, uid, since):
    """Count distinct RivenBot tickets claimed or closed by `uid` (not their own ticket) since `since`."""
    seen = set()
    uid = str(uid)
    for t in tickets:
        if t["at"] and t["at"] < since:
            continue
        if t["userId"] == uid:
            continue
        if t["claimedBy"] == uid or t["closedBy"] == uid:
            seen.add(t["id"])
    return len(seen)


def count_help_replies(conn, discord_client, conf, name, uid, since):
    """Count helpful answers in #help channels + verified discord_good help marks since `since`."""
    total = 0
    # 1. Verified helpful marks in discord_good (each counts as MIN_HELP_REPLIES)
    try:
        good = conn.execute(
            "SELECT COUNT(*) FROM discord_good WHERE discord = ? AND state = 'given'"
            " AND kind IN ('help', 'solved', 'newcomers', 'moderation') AND at >= ?",
            (name, since),
        ).fetchone()[0]
        total += int(good or 0) * MIN_HELP_REPLIES
    except sqlite3.OperationalError:
        pass
    if total >= MIN_HELP_REPLIES:
        return total
    # 2. Direct search in Discord #help channels
    help_channels = [
        str(cid) for cid, kind in (conf.get("good_channels") or {}).items()
        if kind in ("help", "newcomers")
    ]
    if discord_client and help_channels:
        min_id = discord_activity.snowflake(since) if since > 0 else "0"
        for cid in help_channels:
            st, found = discord_client.call(
                "GET",
                "/guilds/%s/messages/search?author_id=%s&channel_id=%s&min_id=%s"
                % (discord_client.guild, uid, cid, min_id),
            )
            if st == 200 and isinstance(found, dict):
                total += int(found.get("total_results") or 0)
            if total >= MIN_HELP_REPLIES:
                break
    return total


def ensure_probation_task(team, tasks, member):
    """Ensure a probation moderator has their clear onboarding task (questions + 1 ticket).
    Returns task_id if a new task was created, else None."""
    name = member["discord"]
    with closing(team._connect()) as conn:
        existing = conn.execute(
            "SELECT t.id FROM tasks t"
            " LEFT JOIN task_offers o ON o.task_id = t.id AND o.discord = ?"
            " WHERE t.created_by = 'probation' AND t.state IN ('open', 'taken', 'done')"
            " AND (t.assignee = ? OR o.discord = ?) LIMIT 1",
            (name, name, name),
        ).fetchone()
    if existing:
        return None
    lang = "fr" if member.get("lang") == "fr" else "en"
    title, details = TASK_TEXT[lang]
    tid = tasks.create(title, details, "moderator", 8, "probation", kind="other", due_days=14)
    tasks.offer(tid, "probation", only=[name])
    return tid


def _finish_probation_task(team, tasks, name):
    """Mark the member's open/taken probation task done when they automatically graduate."""
    with closing(team._connect()) as conn:
        row = conn.execute(
            "SELECT t.id, t.state, t.points, t.title FROM tasks t"
            " LEFT JOIN task_offers o ON o.task_id = t.id AND o.discord = ?"
            " WHERE t.created_by = 'probation' AND t.state IN ('open', 'taken')"
            " AND (t.assignee = ? OR o.discord = ?) ORDER BY t.id DESC LIMIT 1",
            (name, name, name),
        ).fetchone()
    if not row:
        return
    tid = row["id"]
    with closing(team._connect()) as conn, conn:
        conn.execute(
            "UPDATE tasks SET state = 'done', assignee = ?, taken_at = COALESCE(taken_at, ?),"
            " done_at = ? WHERE id = ? AND state IN ('open', 'taken')",
            (name, team.clock(), team.clock(), tid),
        )
        conn.execute(
            "UPDATE task_offers SET state = 'accepted', answered_at = COALESCE(answered_at, ?),"
            " secret = NULL WHERE task_id = ? AND discord = ?",
            (team.clock(), tid, name),
        )
    team.add_event(
        name, int(row["points"]),
        "Completed moderator probation: %s" % row["title"][:80],
        "probation", source="task:%d" % tid,
    )


def process(db_path, discord_client, conf, *, tickets_path=TICKETS_FILE,
            clock=time.time, force=False):
    """1) Ensure every probation moderator has `moderator_probation` Discord role + probation task.
    2) Auto-promote anyone who answered member questions + handled >= 1 ticket with clean standing.
    Returns {'roles_fixed', 'tasks_created', 'graduated'}."""
    from .applications import Store
    from .kits import Kits
    from .tasks import Tasks
    from .team import Team

    team = Team(Store(db_path), clock)
    tasks = Tasks(team)
    tasks.init()
    out = {"roles_fixed": 0, "tasks_created": 0, "graduated": []}

    # 1. Always ensure moderator_probation Discord role is queued for everyone in probation
    out["roles_fixed"] = team.give_probation_roles()

    with closing(team._connect()) as conn:
        rows = [dict(r) for r in conn.execute(
            "SELECT * FROM members WHERE status = 'active' AND probation = 1 ORDER BY joined_at ASC"
        ).fetchall()]
    mod_rows = [r for r in rows if "site:moderator" in set(json.loads(r["roles"] or "[]"))]
    if not mod_rows:
        return out

    # 2. Ensure each probation moderator has the probation task right away
    for m in mod_rows:
        if ensure_probation_task(team, tasks, m):
            out["tasks_created"] += 1

    # Rate-limit Discord search API calls unless forced
    now = clock()
    with closing(team._connect()) as conn, conn:
        conn.execute("CREATE TABLE IF NOT EXISTS team_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        last = conn.execute("SELECT value FROM team_settings WHERE key = 'probation_check_at'").fetchone()
        if not force and last and now - float(last[0]) < CHECK_EVERY:
            return out
        conn.execute("INSERT OR REPLACE INTO team_settings VALUES ('probation_check_at', ?)", (str(now),))

    tickets = read_tickets(tickets_path)
    kits = Kits(team)
    kits.init()

    for m in mod_rows:
        name, uid = m["discord"], m.get("discord_id")
        if m.get("frozen") or not uid:
            continue
        with closing(team._connect()) as conn:
            since = probation_since(conn, name, m.get("joined_at"))
            if sanctions.standing(conn, name, since):
                continue
            tickets_done = count_tickets_handled(tickets, uid, since)
            if tickets_done < MIN_TICKETS:
                continue
            help_count = count_help_replies(conn, discord_client, conf, name, uid, since)
        if help_count < MIN_HELP_REPLIES:
            continue
        # All criteria met -> promote to full Moderator automatically!
        if team.set_flag(name, "probation", False, "auto:probation-passed"):
            _finish_probation_task(team, tasks, name)
            kits.sync("promotion")
            out["graduated"].append(name)
            log.info("probation graduated %s (tickets=%d, help=%d)", name, tickets_done, help_count)
            if discord_client and conf.get("team_channel"):
                msg = (
                    f"**{name}** completed moderator probation ({tickets_done} ticket(s) handled, "
                    f"{help_count} help replies) and was automatically promoted to full **Moderator**!"
                )
                discord_client.call(
                    "POST", f"/channels/{conf['team_channel']}/messages",
                    {"content": msg, "allowed_mentions": {"parse": []}},
                )
    return out
