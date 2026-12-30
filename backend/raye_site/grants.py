"""Applies the access queued by team.py (table grants) on Discord. It runs as
root from a timer (raye-team-grants.timer), never inside the web server:
the bot token stays out of the site's process.

    /etc/raye-site/team-discord.json   {"guild": "...", "roles": {"beta_tester": "id", ...},
                                        "dm": false}
    /etc/raye-site/discord-bot-token   raw Discord bot token

A member not on the server yet stays pending and is tried again on the next
run. Badge grants wait for the account server's side and are left alone.
With "dm": true, a member who just got their first role gets a short
welcome message (the mail holds the details)."""

import json
import os
import logging
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import closing

from . import discord_activity, discord_good, identity, inactivity, member_dm, reviews, sanctions, team_avatars

log = logging.getLogger("raye-team-grants")

API = "https://discord.com/api/v10"
TOKEN_FILE = "/etc/raye-site/discord-bot-token"
AGENT = "DiscordBot (https://www.rayelinux.com, 1.0)"
MAX_TRIES = 2000          # about four days at one run every three minutes
WELCOME = ("Welcome to the Raye Team! Your role is set. Everything about how the team works, "
           "your Trust Score and how your access grows with your pull requests is in the mail "
           "we sent you. Questions: ask in the team channels.")


class Discord:
    def __init__(self, token, guild, opener=None):
        self.token, self.guild = token, guild
        self.opener = opener or urllib.request.build_opener()
        self.retry_after = 0                   # seconds asked by the last 429

    def call(self, method, path, body=None, reason=None):
        headers = {"Authorization": "Bot " + self.token, "User-Agent": AGENT}
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode()
        if reason:
            headers["X-Audit-Log-Reason"] = urllib.parse.quote(reason)
        req = urllib.request.Request(API + path, data=data, method=method, headers=headers)
        try:
            with self.opener.open(req, timeout=15) as r:
                raw = r.read()
                return r.status, json.loads(raw) if raw else None
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                self.retry_after = _retry_after(exc)
            return exc.code, None
        except (OSError, ValueError) as exc:     # timeout, network down, bad JSON
            log.info("Discord not reached (%s)", type(exc).__name__)
            return 0, None

    def find(self, name):
        """The user id of a server member by username, or None."""
        q = urllib.parse.urlencode({"query": name, "limit": 10})
        _, found = self.call("GET", "/guilds/%s/members/search?%s" % (self.guild, q))
        for m in found or []:
            if m.get("user", {}).get("username", "").lower() == name.lower():
                return m["user"]["id"]
        return None

    def member(self, user):
        """(status, username) of a server member by id; username None when gone."""
        status, m = self.call("GET", "/guilds/%s/members/%s" % (self.guild, user))
        return status, (m or {}).get("user", {}).get("username")

    def role(self, user, role_id, add):
        status, _ = self.call("PUT" if add else "DELETE",
                              "/guilds/%s/members/%s/roles/%s" % (self.guild, user, role_id),
                              reason="Raye Team access (rayelinux.com staff panel)")
        return status

    def dm(self, user, text):
        return self.dm_open(user, text) is not None

    def dm_rich(self, user, text, extra):
        """A DM with embeds/components (extra), the text as its content. True when sent."""
        return self.dm_open(user, text, extra) is not None

    def dm_open(self, user, text, extra=None):
        """(channel id, message id) of the message sent, or None."""
        status, chan = self.call("POST", "/users/@me/channels", {"recipient_id": user})
        if status != 200 or not chan:
            return None
        body = {"content": text, "allowed_mentions": {"parse": []}}
        body.update(extra or {})
        status, msg = self.call("POST", "/channels/%s/messages" % chan["id"], body)
        return (chan["id"], msg["id"]) if status == 200 and msg else None


def _retry_after(exc):
    try:
        return min(float(json.loads(exc.read())["retry_after"]), 600)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return 60


def run_once(db_path, conf, discord, clock=time.time):
    """Apply the pending Discord grants. Returns {"done", "waiting", "failed"}."""
    from .applications import Store
    from .team import Team, ensure_github_columns

    out = {"done": 0, "waiting": 0, "failed": 0, "skipped": 0}
    role_ids = conf["roles"]
    conn = sqlite3.connect(db_path, timeout=15)
    conn.row_factory = sqlite3.Row
    with closing(conn):
        inactivity.ensure_columns(conn)     # before anything writes points (older database)
        ensure_github_columns(conn)
        conn.commit()
        follow_names(conn, discord)
        github_replies(conn, discord, clock)
        missing = Team(Store(db_path), clock).reconcile_senior_roles(conn, role_ids)
        rows = conn.execute("SELECT g.*, m.discord_id FROM grants g LEFT JOIN members m"
                            " ON m.discord = g.discord WHERE g.state = 'pending' AND"
                            " g.kind IN ('discord', 'notice') ORDER BY g.id").fetchall()
        processed = 0
        for g in rows:
            role_id = role_ids.get(g["value"])
            if g["kind"] == "discord" and not role_id:
                missing.add(g["value"])
                continue
            if processed >= 50:
                continue
            processed += 1
            if not g["discord_id"] and identity.is_placeholder(g["discord"]):
                _mark(conn, g["id"], "done", identity.SKIPPED_NO_DISCORD, clock)
                out["skipped"] += 1
                continue
            if g["kind"] == "notice":
                out[_notice(conn, db_path, g, discord, clock)] += 1
                continue
            user = g["discord_id"] or discord.find(g["discord"])
            if user is None:
                _mark(conn, g["id"], "pending", "not on the Discord server yet", clock)
                out["waiting"] += 1
                continue
            if not g["discord_id"]:
                with conn:
                    conn.execute("UPDATE members SET discord_id = ? WHERE discord = ?",
                                 (user, g["discord"]))
            status = discord.role(user, role_id, g["op"] == "add")
            if status in (200, 204) or (status == 404 and g["op"] == "remove"):
                first = g["op"] == "add" and not conn.execute(
                    "SELECT 1 FROM grants WHERE discord = ? AND kind = 'discord' AND op = 'add'"
                    " AND state = 'done' AND COALESCE(error, '') NOT LIKE 'skipped:%'",
                    (g["discord"],)).fetchone()
                _mark(conn, g["id"], "done", None, clock)
                out["done"] += 1
                if first and conf.get("dm") and not discord.dm(user, WELCOME):
                    log.info("welcome message not delivered (DMs closed?)")
            else:
                why = "left the server" if status == 404 else "Discord answered %s" % status
                _mark(conn, g["id"], "pending", why, clock)
                out["waiting"] += 1
        for key in sorted(missing):
            log.warning("Discord role %s missing from team-discord.json; grants deferred", key)
    return out


# every table that names a member by their Discord username
NAMED = ("members", "member_events", "grants", "applications")


def follow_names(conn, discord):
    """A member is known by the Discord id, which never changes. Members
    without one get it from an exact username match; members with one
    follow a change of username (renamed everywhere), so a stranger who takes
    an old name never receives anyone's access."""
    rows = conn.execute("SELECT discord, discord_id FROM members WHERE status = 'active'").fetchall()
    for r in rows:
        if identity.is_placeholder(r["discord"]) and not r["discord_id"]:
            continue    # no Discord: nothing to look for
        if not r["discord_id"]:
            user = discord.find(r["discord"])
            if user and not conn.execute("SELECT 1 FROM members WHERE discord_id = ?",
                                         (user,)).fetchone():
                with conn:
                    conn.execute("UPDATE members SET discord_id = ? WHERE discord = ?",
                                 (user, r["discord"]))
            continue
        status, name = discord.member(r["discord_id"])
        if status != 200 or not name or name.lower() == r["discord"].lower():
            continue
        name = name.lower()
        if conn.execute("SELECT 1 FROM members WHERE discord = ?", (name,)).fetchone():
            log.warning("a member's new Discord name is already another member's: left as is")
            continue
        with conn:
            for table in NAMED:
                conn.execute("UPDATE %s SET discord = ? WHERE discord = ?" % table,
                             (name, r["discord"]))
            conn.execute("INSERT INTO member_events (discord, at, points, reason, by)"
                         " VALUES (?, strftime('%s','now'), 0, ?, 'discord')",
                         (name, "Discord name changed from " + r["discord"]))


def _points_text(conn, value):
    """The one-line DM of a 'points:<event id>' notice, or None."""
    from .team import source_kind
    try:
        event = int(value.split(":", 1)[1])
    except (IndexError, ValueError):
        return None
    row = conn.execute("SELECT at, points, by, source FROM member_events WHERE id = ?",
                       (event,)).fetchone()
    if row is None or not row["points"]:
        return None
    return member_dm.points(row["points"], source_kind(row["source"], row["by"])[0], row["at"])


def _notify_thread_done(conn, db_path, value, discord):
    """Post a completion update directly inside the original Discord #bugs/#ideas thread."""
    try:
        tid = int(value.split(":", 1)[1])
    except (IndexError, ValueError):
        return False, "bad task id"
    task = conn.execute(
        "SELECT id, title, kind, assignee, source_thread_id, source_author_id FROM tasks WHERE id = ?",
        (tid,),
    ).fetchone()
    if not task:
        return False, "task not found"
    thread_id = (task["source_thread_id"] or "").strip()
    author_id = (task["source_author_id"] or "").strip()
    # Fallback lookup in thread-index.json for tasks created before source_thread_id was recorded
    if not thread_id:
        import os
        idx_path = os.path.join(os.path.dirname(os.path.abspath(db_path)), "thread-index.json")
        if os.path.isfile(idx_path):
            try:
                from .proposals import match_backlog_thread
                tmap = json.loads(open(idx_path, encoding="utf-8").read())
                thread_id, author_id = match_backlog_thread(dict(task), tmap)
            except Exception:
                pass
    if not thread_id:
        return False, "no linked Discord thread"
    # Look up merged/approved PR link if one exists for this task
    pr_row = None
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'task_proofs'").fetchone():
        pr_row = conn.execute(
            "SELECT link FROM task_proofs WHERE task_id = ? AND outcome = 'approved' AND link <> ''"
            " ORDER BY id DESC LIMIT 1", (tid,),
        ).fetchone()
    pr_link = pr_row["link"] if pr_row else ""
    if not author_id:
        st_th, th_info = discord.call("GET", "/channels/" + thread_id)
        if st_th == 200 and isinstance(th_info, dict) and th_info.get("owner_id"):
            author_id = str(th_info["owner_id"])
    ping = f"<@{author_id}> " if author_id else ""
    is_idea = (task["kind"] == "idea")
    en_what = "Your idea has been completed!" if is_idea else "This bug / task has been fixed!"
    fr_what = "Ton idée a été réalisée !" if is_idea else "Ce bug / cette tâche a été corrigé !"
    pr_line = f"\n🔗 **PR / Link:** {pr_link}" if pr_link else ""
    by_line = f" (by `{task['assignee']}`)" if task["assignee"] else ""
    body = {
        "content": (
            f"{ping}✅ **{en_what}** / **{fr_what}**\n"
            f"**Task:** {task['title']}{by_line}{pr_line}\n"
            "🇬🇧 Thank you for reporting this — it will ship in the next Raye Linux update.\n"
            "🇫🇷 Merci pour ton retour — ce sera inclus dans la prochaine mise à jour de Raye Linux."
        )[:1900],
        "allowed_mentions": {"users": [author_id]} if author_id else {"parse": []},
    }
    st, _ = discord.call("POST", f"/channels/{thread_id}/messages", body)
    if st in (400, 403):
        # Thread may be archived: try unarchiving and reposting once
        discord.call("PATCH", f"/channels/{thread_id}", {"archived": False})
        st, _ = discord.call("POST", f"/channels/{thread_id}/messages", body)
    return (st in (200, 201)), (None if st in (200, 201) else f"Discord HTTP {st}")


def _notice(conn, db_path, g, discord, clock):
    """The one Discord message telling a member about the new system. Someone
    not on the server, or with closed messages, is simply skipped."""
    from .applications import Store
    from .team import Team
    from .team_mail import dm_text
    member = Team(Store(db_path)).member(g["discord"])
    user = g["discord_id"] or discord.find(g["discord"])
    if member is None or user is None:
        _mark(conn, g["id"], "done", "not on the Discord server", clock)
        return "done"
    if g["value"].startswith("thread-done:"):
        ok, err = _notify_thread_done(conn, db_path, g["value"], discord)
        _mark(conn, g["id"], "done", None if ok else err, clock)
        return "done"
    if g["value"].startswith("inactive:"):
        text = inactivity.notice_text(g["value"], member)
        ok = bool(text) and discord.dm(user, text)
        _mark(conn, g["id"], "done", None if ok else "messages closed or unknown notice", clock)
        return "done"
    if g["value"].startswith("task:"):
        from .tasks import Tasks
        tasks = Tasks(Team(Store(db_path)))
        offer = tasks.offer_for_notice(g["value"])
        if offer is None:               # answered, withdrawn or taken meanwhile
            _mark(conn, g["id"], "done", "offer no longer open", clock)
            return "done"
        ok = discord.dm(user, member_dm.task_added(g["at"]))
        tasks.forget_secret(offer["id"])
        _mark(conn, g["id"], "done", None if ok else "messages closed", clock)
        return "done"
    if g["value"].startswith(("task-late:", "task-rules:", "task-reminder:")):
        from . import task_rules
        from .tasks import Tasks
        rules = task_rules.Rules(Tasks(Team(Store(db_path))))
        text = task_rules.notice_text(g["value"], rules, g["at"])
        ok = bool(text) and discord.dm(user, text)
        _mark(conn, g["id"], "done", None if ok else "messages closed or unknown task", clock)
        return "done"
    if g["value"].startswith("points:"):
        text = _points_text(conn, g["value"])
        ok = bool(text) and discord.dm(user, text)
        _mark(conn, g["id"], "done", None if ok else "messages closed or unknown event", clock)
        return "done"
    if g["value"].startswith("kit:"):
        from .kits import Kits
        body = Kits(Team(Store(db_path))).notice(g["value"], g["discord"])
        rich = getattr(discord, "dm_rich", None)
        ok = bool(body) and bool(rich) and rich(user, "", body)
        _mark(conn, g["id"], "done", None if ok else "messages closed or no kit", clock)
        return "done"
    if g["value"] == "account_required":   # queued before the mandatory account was removed
        Team(Store(db_path), clock).forget_link_secret(g["discord"])
        _mark(conn, g["id"], "done", "no longer required", clock)
        return "done"
    if g["value"] == "github":
        from .team_mail import github_ask_text
        sent = discord.dm_open(user, github_ask_text(member))
        if sent:
            with conn:
                conn.execute("INSERT OR REPLACE INTO github_asks (discord, channel, after, asked_at)"
                             " VALUES (?,?,?,?)", (g["discord"], sent[0], sent[1], clock()))
        _mark(conn, g["id"], "done", None if sent else "messages closed", clock)
        return "done"
    ok = discord.dm(user, dm_text(member))
    _mark(conn, g["id"], "done", None if ok else "messages closed", clock)
    return "done"


ASK_DAYS = 14


def github_replies(conn, discord, clock):
    """Someone who answers the GitHub question gets the address of the page once. A name
    typed here is not a link: only the page (/api/team/github) connects an account. No
    answer costs nothing: no role is taken for it."""
    from .team_mail import GITHUB_REPLY
    asks = conn.execute("SELECT a.*, m.discord_id FROM github_asks a JOIN members m"
                        " ON m.discord = a.discord WHERE a.done_at IS NULL AND a.asked_at > ?",
                        (clock() - ASK_DAYS * 86400,)).fetchall()
    for a in asks:
        _, msgs = discord.call("GET", "/channels/%s/messages?after=%s&limit=20" % (a["channel"], a["after"]))
        if not any(m.get("author", {}).get("id") == a["discord_id"] for m in msgs or []):
            continue
        with conn:          # first: a message that cannot leave is not tried for ever
            conn.execute("UPDATE github_asks SET nudged = 1, done_at = ? WHERE discord = ?",
                         (clock(), a["discord"]))
        if not a["nudged"]:
            discord.dm(a["discord_id"], GITHUB_REPLY)


def discover(db_path, conf, discord, apply=False, clock=time.time):
    """Server members holding a team role but unknown to the site (accepted
    on Discord before the site). Returns [(name, [role keys])]; with apply
    they become members, their roles recorded as already given."""
    by_id = {v: k for k, v in conf["roles"].items()}
    found, after = [], "0"
    while True:
        _, page = discord.call("GET", "/guilds/%s/members?limit=1000&after=%s"
                               % (discord.guild, after))
        if not page:
            break
        for m in page:
            keys = [by_id[r] for r in m.get("roles", []) if r in by_id]
            if keys and not m["user"].get("bot"):
                found.append((m["user"]["username"], m["user"]["id"], keys))
        if len(page) < 1000:
            break
        after = page[-1]["user"]["id"]
    conn = sqlite3.connect(db_path, timeout=15)
    out = []
    with closing(conn), conn:
        for name, uid, keys in found:
            if conn.execute("SELECT 1 FROM members WHERE discord = ? OR discord_id = ?",
                            (name, uid)).fetchone():
                continue
            out.append((name, keys))
            if apply:
                conn.execute("INSERT INTO members (discord, discord_id, roles, score,"
                             " start_reasons, joined_at) VALUES (?,?,?,?,?,?)",
                             (name, uid, json.dumps(["discord:" + k for k in keys]), 40,
                              json.dumps(["found by their Discord role: start 40 until staff "
                                          "reviews it"]), clock()))
    return out


def after_grants(db_path, conf, make_discord):
    """The other jobs of each run, each on its own: one failing (a locked
    database, Discord down) never stops the next. The board goes last, so it
    shows what this run changed."""
    def roster():
        team_avatars.sync_roster(db_path, make_discord(), conf["roles"])

    def activity():
        given = discord_activity.score_yesterday(db_path, make_discord())
        if given:
            log.info("Discord activity: %d points given", given)

    def good():
        discord = make_discord()
        discord_good.scan(db_path, discord, conf)
        discord_good.award(db_path, discord)

    def kits_job():
        from .applications import Store
        from .kits import Kits
        from .team import Team
        team = Team(Store(db_path))
        k = Kits(team)
        k.init()
        queued = k.sync("promotion")
        if queued:
            log.info("onboarding kits queued: %d", queued)

    def challenges():
        from .applications import Store
        from . import verify
        store = Store(db_path)
        v = verify.Verifier(store, time.time)
        v.init()
        fetcher = verify.Fetcher()
        api = verify.github_api(fetcher)
        for row in v.pending_challenges(older_than=3600):       # each looked at once an hour
            v.check_challenge(row["app_id"], fetcher.get, api, verify.dns_txt)
        done = v.tick()
        for ref in done["reminded"]:
            v.queue_challenge_mail(ref, reminder=True)

    def task_rules_job():
        from .applications import Store
        from . import task_rules
        from .tasks import Tasks
        from .team import Team
        rules = task_rules.Rules(Tasks(Team(Store(db_path))))
        rules.init()
        if rules.release_removed():
            log.info("tasks of people who left the team given back")
        if rules.sweep():
            log.info("tasks taken back after %d days", task_rules.TASK_DAYS)
        rules.tell_holders()
        if rules.remind_daily():
            log.info("daily task reminders queued")
        rules.announce(make_discord(), conf.get("team_channel"))

    def review_retries():
        from . import ai_client
        from .applications import Store
        url = os.environ.get("RAYE_AI_OLLAMA_URL", "http://127.0.0.1:11434")
        model = os.environ.get("RAYE_AI_OLLAMA_MODEL", "TechorayeAI:latest")
        claude_key = ai_client.load_claude_key()
        claude_model = ai_client.default_claude_model()
        r = reviews.Reviews(Store(db_path), time.time,
                            ai=lambda text: reviews.ai_verdict(
                                url, model, text, timeout=180,
                                claude_key=claude_key, claude_model=claude_model))
        r.init()
        if r.retry_unanswered():
            log.info("reviews sent to the AI again")

    def humans_job():
        from .applications import Store
        from . import notify
        from .tasks import Tasks
        from .team import Team
        n = notify.Notifier(Tasks(Team(Store(db_path))))
        n.init()
        n.scan()

    def mod_actions():
        from . import ai_client
        url = os.environ.get("RAYE_AI_OLLAMA_URL", "http://127.0.0.1:11434")
        model = os.environ.get("RAYE_AI_OLLAMA_MODEL", "TechorayeAI:latest")
        claude_key = ai_client.load_claude_key()
        claude_model = ai_client.default_claude_model()
        sanctions.review_mod_actions(
            db_path,
            ai=lambda act: sanctions.review_mod_action_ai(
                url, model, act, claude_key=claude_key, claude_model=claude_model,
            ),
            discord=make_discord(),
            team_channel=conf.get("team_channel"),
        )

    def presence():
        inactivity.check_server_presence(db_path, make_discord())

    def probation_job():
        from . import probation
        res = probation.process(db_path, make_discord(), conf)
        if res["roles_fixed"] or res["tasks_created"] or res["graduated"]:
            log.info("probation: %s", res)

    def board():
        if conf.get("leaderboard_channel"):
            discord_activity.post_leaderboard(db_path, make_discord(), conf["leaderboard_channel"])

    for name, job in (("the Discord roster", roster), ("the Discord activity", activity),
                      ("the sanctions", lambda: sanctions.apply(db_path)),
                      ("the moderation actions AI review", mod_actions),
                      ("the moderator probation checks", probation_job),
                      ("the good things on Discord", good),
                      ("the 72h server presence check", presence),
                      ("the inactivity rules", lambda: inactivity.apply(db_path)),
                      ("the onboarding kits", kits_job),
                      ("the ownership challenges", challenges),
                      ("the task rules", task_rules_job),
                      ("the review retries", review_retries),
                      ("the human-needed notifications", humans_job),
                      ("the Trust Score board", board)):
        try:
            job()
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
            log.warning("Could not run %s", name)


def _mark(conn, grant_id, state, error, clock):
    with conn:
        if state == "pending":
            conn.execute("UPDATE grants SET tries = tries + 1, error = ?, state = CASE WHEN"
                         " tries + 1 >= ? THEN 'failed' ELSE 'pending' END WHERE id = ?",
                         (error, MAX_TRIES, grant_id))
        else:
            conn.execute("UPDATE grants SET state = ?, error = ?, done_at = ? WHERE id = ?",
                         (state, error, clock(), grant_id))


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(description="Apply the queued Raye Team access on Discord.")
    p.add_argument("--db", default="/var/lib/raye-site/site.db")
    p.add_argument("--conf", default="/etc/raye-site/team-discord.json")
    p.add_argument("--discover", action="store_true",
                   help="list team members known only on Discord (add them with --apply)")
    p.add_argument("--apply", action="store_true")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    with open(args.conf, encoding="utf-8") as f:
        conf = json.load(f)
    if "token_file" in conf:
        del conf["token_file"]
        log.warning("Ignoring obsolete token_file in team-discord.json")
    with open(TOKEN_FILE, encoding="utf-8") as f:
        token = f.read().strip()
    if not token:
        p.exit(1, "Discord bot token file is empty\n")
    if args.discover:
        for name, keys in discover(args.db, conf, Discord(token, conf["guild"]), args.apply):
            print("%s\t%s" % (name, ",".join(keys)))
        return 0
    out = run_once(args.db, conf, Discord(token, conf["guild"]))
    after_grants(args.db, conf, lambda: Discord(token, conf["guild"]))
    if any(out.values()):
        log.info("grants: %s", out)
    return 0
