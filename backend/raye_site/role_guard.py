"""Staff roles on Discord are given in the Team Panel only. This loop reads the
audit log for roles added by hand, takes back those the panel does not give to
that person, and tells whoever added them. It only looks at new entries.

It runs as root like the grant worker (raye-team-role-guard.service). Mode, in
team-discord.json: "role_guard": "off" | "watch" (default: log only) | "on"."""

import json
import logging
import sqlite3
import time
from contextlib import closing

from . import grants

log = logging.getLogger("raye-role-guard")

PANEL = "https://www.rayelinux.com/api/staff/panel"
REASON = "Staff roles are given in the Team Panel only"
ROLE_UPDATE = 25                      # audit log action: member role update
DISCORD_EPOCH_MS = 1420070400000
POLL = 10
BURST, BURST_WINDOW, PAUSE = 5, 60, 600

SCHEMA = """
CREATE TABLE IF NOT EXISTS role_guard_state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS role_guard_log (
    entry   TEXT PRIMARY KEY,          -- audit log entry id
    at      REAL NOT NULL,
    actor   TEXT NOT NULL,
    target  TEXT NOT NULL,
    roles   TEXT NOT NULL,             -- [[id, name]] the guard takes back
    removed TEXT NOT NULL DEFAULT '[]',
    told    INTEGER NOT NULL DEFAULT 0,
    done    INTEGER NOT NULL DEFAULT 0
);
"""


class Retry(Exception):
    """Discord did not answer as it should: the same entry is tried again."""


def _transient(status):
    return status == 0 or status == 429 or status >= 500


class Guard:
    def __init__(self, db_path, conf, discord, clock=time.time):
        self.db_path, self.conf, self.discord, self.clock = db_path, conf, discord, clock
        mode = conf.get("role_guard", "watch")
        self.mode = mode if mode in ("off", "watch", "on") else "watch"
        self.me = None
        self._db(lambda c: c.executescript(SCHEMA))

    # state

    def _db(self, fn):
        conn = sqlite3.connect(self.db_path, timeout=15)
        conn.row_factory = sqlite3.Row
        with closing(conn), conn:
            return fn(conn)

    def _get(self, key, default=None):
        row = self._db(lambda c: c.execute(
            "SELECT value FROM role_guard_state WHERE key = ?", (key,)).fetchone())
        return json.loads(row["value"]) if row else default

    def _set(self, key, value):
        self._db(lambda c: c.execute("INSERT OR REPLACE INTO role_guard_state VALUES (?, ?)",
                                     (key, json.dumps(value))))

    def _row(self, entry):
        return self._db(lambda c: c.execute(
            "SELECT * FROM role_guard_log WHERE entry = ?", (entry,)).fetchone())

    def _update(self, entry, **values):
        sets = ", ".join(k + " = ?" for k in values)
        self._db(lambda c: c.execute("UPDATE role_guard_log SET %s WHERE entry = ?" % sets,
                                     (*values.values(), entry)))

    # one pass

    def tick(self):
        if self.mode == "off":      # switching it on again starts from then
            self._db(lambda c: c.execute("DELETE FROM role_guard_state WHERE key = 'last'"))
            return
        last = self._get("last")
        if last is None:
            self._set("last", str(int(self.clock() * 1000 - DISCORD_EPOCH_MS) << 22))
            return
        if self.me is None:
            self.me = self._ask("GET", "/users/@me")["id"]
        page = self._ask("GET", "/guilds/%s/audit-logs?action_type=%d&after=%s&limit=100"
                         % (self.discord.guild, ROLE_UPDATE, last))
        entries = sorted(page.get("audit_log_entries", []), key=lambda e: int(e["id"]))
        users = {u["id"]: u for u in page.get("users", [])}
        groups = {}
        for e in entries:
            groups.setdefault((e.get("user_id"), e.get("target_id")), []).append(e)
        unfinished = []
        for (actor, target), group in groups.items():
            try:
                self._handle(actor, target, group, users)
            except Retry:
                unfinished += [int(e["id"]) for e in group]
        handled = [int(e["id"]) for e in entries
                   if not unfinished or int(e["id"]) < min(unfinished)]
        if handled:
            self._set("last", str(max(handled)))

    def _ask(self, method, path, body=None):
        status, answer = self.discord.call(method, path, body)
        if status != 200 or not isinstance(answer, dict):
            log.warning("Discord answered %s to %s %s", status, method, path.split("?")[0])
            raise Retry()
        return answer

    def _handle(self, actor, target, group, users):
        if actor == self.me or not actor or not target:
            return                  # our own bot is the panel's worker
        rows = []
        for e in group:
            row = self._row(e["id"]) or self._plan(e, actor, target, users)
            if row is not None and not row["done"]:
                rows.append(row)
        if not rows:
            return
        if self.mode != "on":
            for r in rows:
                log.info("watch: would take %s from %s, added by %s",
                         _names(json.loads(r["roles"])), target, actor)
                self._update(r["entry"], done=1)
            return
        for r in rows:
            self._take_back(r, users)
        self._tell(actor, target, [r["entry"] for r in rows], users)

    def _plan(self, entry, actor, target, users):
        """The row for an entry that added roles the panel does not give to this
        person and that they still wear, else None."""
        added = [(r["id"], r.get("name", "")) for c in entry.get("changes", [])
                 if c.get("key") == "$add" for r in c.get("new_value") or []]
        guarded = self._guarded()
        wrong = [r for r in added if r[0] in guarded
                 and not self._entitled(target, users, guarded[r[0]])]
        if not wrong:
            return None
        worn = self._worn(target)
        wrong = [r for r in wrong if r[0] in worn]
        if not wrong:
            return None
        self._db(lambda c: c.execute(
            "INSERT INTO role_guard_log (entry, at, actor, target, roles) VALUES (?,?,?,?,?)",
            (entry["id"], self.clock(), actor, target, json.dumps(wrong))))
        return self._row(entry["id"])

    def _guarded(self):
        """role id -> the keys of team-discord.json that name it (none for an extra role)."""
        out = {role_id: set() for role_id in self.conf.get("guard_extra_roles", [])}
        for key, role_id in self.conf["roles"].items():
            out.setdefault(role_id, set()).add(key)
        return out

    def _worn(self, target):
        status, member = self.discord.call("GET", "/guilds/%s/members/%s"
                                           % (self.discord.guild, target))
        if status == 404:
            return set()
        if status != 200 or not member:
            raise Retry()
        return set(member.get("roles", []))

    def _entitled(self, target, users, keys):
        """True when the panel gives this person one of these role keys."""
        name = (users.get(target, {}).get("username") or "").lower()
        owners = {str(o).lower() for o in self.conf.get("owner_accounts", [])}
        owners.add(str(self.conf.get("owner_discord_id")))
        if target in owners or (name and name in owners):
            return True

        def look(c):
            m = c.execute("SELECT * FROM members WHERE status = 'active' AND discord_id = ?",
                          (target,)).fetchone()
            if m is None and name:
                m = c.execute("SELECT * FROM members WHERE status = 'active' AND discord = ?"
                              " AND COALESCE(discord_id, '') = ''", (name,)).fetchone()
            if m is None:
                return False
            roles = set(json.loads(m["roles"]))
            pending = {r["value"] for r in c.execute(
                "SELECT value FROM grants WHERE discord = ? AND kind = 'discord'"
                " AND op = 'add' AND state = 'pending'", (m["discord"],))}
            return any("discord:" + k in roles or k in pending for k in keys)

        return self._db(look)

    def _take_back(self, row, users):
        """Takes the roles of one row. What was not taken (the panel gives it by now,
        the person left, Discord refused) leaves the row, so no message claims it."""
        roles, removed = json.loads(row["roles"]), json.loads(row["removed"])
        guarded = self._guarded()
        for role_id, name in list(roles):
            if role_id in removed:
                continue
            status = None
            if not self._entitled(row["target"], users, guarded.get(role_id, set())):
                status = self._remove(row["target"], role_id)
            if status in (200, 204):
                removed.append(role_id)
                self._update(row["entry"], removed=json.dumps(removed))
                self._history(row["target"], name, row["actor"])
                log.info("took %s from %s, added by %s", name, row["target"], row["actor"])
                continue
            roles.remove([role_id, name])
            self._update(row["entry"], roles=json.dumps(roles))
            if status not in (None, 404):
                log.error("could not take %s from %s: Discord answered %s",
                          name, row["target"], status)
                self._tell_owner("I could not take back the role %s from <@%s> (Discord answered"
                                 " %s). Check that my role is above it." % (name, row["target"], status))

    def _remove(self, target, role_id):
        self._hold_if_burst()
        status, _ = self.discord.call("DELETE", "/guilds/%s/members/%s/roles/%s"
                                      % (self.discord.guild, target, role_id), reason=REASON)
        if _transient(status):
            raise Retry()
        if status in (200, 204):
            self._set("removals", self._recent() + [self.clock()])
        return status

    def _recent(self):
        return [t for t in self._get("removals", []) if t > self.clock() - BURST_WINDOW]

    def _hold_if_burst(self):
        if self.clock() < self._get("paused_until", 0):
            raise Retry()
        if len(self._recent()) < BURST:
            return
        self._set("paused_until", self.clock() + PAUSE)
        self._set("removals", [])
        log.error("too many role changes: removals stopped for %d minutes", PAUSE // 60)
        self._tell_owner("Many staff roles were added by hand in a short time. I stopped taking"
                         " them back for %d minutes. Please look at the server." % (PAUSE // 60))
        raise Retry()

    def _history(self, target, role_name, actor):
        self._db(lambda c: c.execute(
            "INSERT INTO member_events (discord, at, points, reason, by)"
            " SELECT discord, ?, 0, ?, 'role-guard' FROM members WHERE discord_id = ?",
            (self.clock(), "Discord role %s added by hand (by %s), taken back"
             % (role_name, actor), target)))

    # telling

    def _tell(self, actor, target, entries, users):
        """One message for one try. Marked before sending: never twice."""
        rows = [r for r in map(self._row, entries) if not r["told"] and json.loads(r["roles"])]
        if rows:
            names = _names([role for r in rows for role in json.loads(r["roles"])])
            who = users.get(target, {}).get("username") or "a member"
            text = ("You gave the role %s to %s. I took it back, because staff roles are given in"
                    " the Team Panel only. Please use the Team Panel to change staff roles: %s"
                    % (names, who, PANEL))
            for r in rows:
                self._update(r["entry"], told=1)
            try:
                self._send(actor, text, bool(users.get(actor, {}).get("bot")))
            except Retry:
                for r in rows:
                    self._update(r["entry"], told=0)
                raise
        for entry in entries:
            self._update(entry, done=1)

    def _send(self, actor, text, is_bot):
        """A direct message; in the team channel for a bot or closed messages.
        Retry only when Discord surely did not take it (429)."""
        if not is_bot:
            status, chan = self.discord.call("POST", "/users/@me/channels", {"recipient_id": actor})
            if _transient(status):
                raise Retry()
            if status == 200 and chan:
                status = self._post(chan["id"], text, [])
                if status != 403:
                    return
        if self.conf.get("team_channel"):
            self._post(self.conf["team_channel"], "<@%s> %s" % (actor, text), [actor])
        else:
            log.warning("no team_channel: %s was not told", actor)

    def _post(self, channel, text, mention):
        status, _ = self.discord.call("POST", "/channels/%s/messages" % channel, {
            "content": text, "allowed_mentions": {"parse": [], "users": mention}})
        if status == 429:
            raise Retry()
        if status != 200:
            log.warning("a role guard message was not sent (Discord answered %s)", status)
        return status

    def _tell_owner(self, text):
        owner = self.conf.get("owner_discord_id")
        if not (owner and self.discord.dm(owner, text)):
            log.warning("the owner could not be told")


def _names(roles):
    return ", ".join(dict.fromkeys(name or role_id for role_id, name in roles))


def run(guard, sleep=time.sleep):
    while True:
        try:
            guard.tick()
        except Retry:
            pass
        except Exception as exc:      # the loop never ends on an error
            log.warning("role guard pass failed (%s)", type(exc).__name__)
        sleep(max(POLL, getattr(guard.discord, "retry_after", 0)))
        guard.discord.retry_after = 0


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(description="Keep Discord staff roles as the Team Panel gives them.")
    p.add_argument("--db", default="/var/lib/raye-site/site.db")
    p.add_argument("--conf", default="/etc/raye-site/team-discord.json")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    with open(args.conf, encoding="utf-8") as f:
        conf = json.load(f)
    with open(grants.TOKEN_FILE, encoding="utf-8") as f:
        token = f.read().strip()
    if not token:
        p.exit(1, "Discord bot token file is empty\n")
    guard = Guard(args.db, conf, grants.Discord(token, conf["guild"]))
    log.info("role guard: mode %s", guard.mode)
    run(guard)
