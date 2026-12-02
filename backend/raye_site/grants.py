"""Applies the access queued by team.py (table grants) on Discord. It runs as
root from a timer (raye-team-grants.timer), never inside the web server:
the bot token stays out of the site's process.

    /etc/raye-site/team-discord.json   {"guild": "...", "roles": {"beta_tester": "id", ...},
                                        "token_file": "/opt/rivenbot/bot/config.json",
                                        "dm": false}

A member not on the server yet stays pending and is tried again on the next
run. Badge grants wait for the account server's side and are left alone.
With "dm": true, a member who just got their first role gets a short
welcome message (the mail holds the details)."""

import json
import logging
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import closing

log = logging.getLogger("raye-team-grants")

API = "https://discord.com/api/v10"
AGENT = "DiscordBot (https://www.rayelinux.com, 1.0)"
MAX_TRIES = 2000          # about four days at one run every three minutes
WELCOME = ("Welcome to the Raye Team! Your role is set. Everything about how the team works, "
           "your Trust Score and how your access grows with your pull requests is in the mail "
           "we sent you. Questions: ask in the team channels.")


class Discord:
    def __init__(self, token, guild, opener=None):
        self.token, self.guild = token, guild
        self.opener = opener or urllib.request.build_opener()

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
            return exc.code, None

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
        status, chan = self.call("POST", "/users/@me/channels", {"recipient_id": user})
        if status != 200 or not chan:
            return False
        status, _ = self.call("POST", "/channels/%s/messages" % chan["id"],
                              {"content": text, "allowed_mentions": {"parse": []}})
        return status == 200


def run_once(db_path, conf, discord, clock=time.time):
    """Apply the pending Discord grants. Returns {"done", "waiting", "failed"}."""
    out = {"done": 0, "waiting": 0, "failed": 0}
    conn = sqlite3.connect(db_path, timeout=15)
    conn.row_factory = sqlite3.Row
    with closing(conn):
        follow_names(conn, discord)
        rows = conn.execute("SELECT g.*, m.discord_id FROM grants g LEFT JOIN members m"
                            " ON m.discord = g.discord WHERE g.state = 'pending' AND"
                            " g.kind IN ('discord', 'notice') ORDER BY g.id LIMIT 50").fetchall()
        for g in rows:
            if g["kind"] == "notice":
                out[_notice(conn, db_path, g, discord, clock)] += 1
                continue
            role_id = conf["roles"].get(g["value"])
            if not role_id:
                _mark(conn, g["id"], "failed", "no such role in team-discord.json", clock)
                out["failed"] += 1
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
                    " AND state = 'done'", (g["discord"],)).fetchone()
                _mark(conn, g["id"], "done", None, clock)
                out["done"] += 1
                if first and conf.get("dm") and not discord.dm(user, WELCOME):
                    log.info("welcome message not delivered (DMs closed?)")
            else:
                why = "left the server" if status == 404 else "Discord answered %s" % status
                _mark(conn, g["id"], "pending", why, clock)
                out["waiting"] += 1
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
    ok = discord.dm(user, dm_text(member))
    _mark(conn, g["id"], "done", None if ok else "messages closed", clock)
    return "done"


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
    with open(conf.get("token_file", "/opt/rivenbot/bot/config.json"), encoding="utf-8") as f:
        token = json.load(f)["token"]
    if args.discover:
        for name, keys in discover(args.db, conf, Discord(token, conf["guild"]), args.apply):
            print("%s\t%s" % (name, ",".join(keys)))
        return 0
    out = run_once(args.db, conf, Discord(token, conf["guild"]))
    if any(out.values()):
        log.info("grants: %s", out)
    return 0
