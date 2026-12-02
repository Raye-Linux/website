"""Signing in to the Raye Team panel with the Raye account, like Raye Community.

    1. GET  /api/staff/auth/start     a state cookie, then off to the account site
    2. account.rayelinux.com/account/staff/ticket?state=...   (signs a ticket)
    3. GET  /api/staff/auth/callback#ticket=...   the panel page; its script posts
    4. POST /api/staff/auth/session   {"ticket"} -> a panel session for 12 hours

The ticket is checked here: ed25519 signature with the account server's
public key (/etc/raye-site/staff-ticket.pub, 32 bytes base64url), audience
"raye-staff", not expired, the state of this browser's cookie, a nonce never
seen before. Who may enter: an account with the role "staff" (the owner and
the Raye Team) or "moderator", or a team member linked to this account and
out of probation. Sessions live in memory: a restart signs everyone out."""

import base64
import hashlib
import json
import re
import secrets
import threading
import time

AUDIENCE = "raye-staff"
PREFIX = "raye-staff-ticket-v1."
ACCOUNT_SITE = "https://account.rayelinux.com/account/staff/ticket"
SESSION_TTL = 12 * 3600
STATE_COOKIE = "raye_staff_state"
STATE_RE = re.compile(r"^[A-Za-z0-9_-]{16,128}$")


def _b64(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def load_public_key(paths):
    for path in paths:
        try:
            with open(path, encoding="ascii") as f:
                raw = _b64(f.read().strip())
        except (OSError, ValueError, UnicodeDecodeError):
            continue
        if len(raw) == 32:
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
            return Ed25519PublicKey.from_public_bytes(raw)
    return None


class StaffAuth:
    def __init__(self, public_key, team=None, clock=time.time):
        self.key = public_key
        self.team = team
        self.clock = clock
        self.sessions = {}      # sha256(token) -> (who, expires)
        self.nonces = {}        # nonce -> expires
        self.lock = threading.Lock()

    def enabled(self):
        return self.key is not None

    @staticmethod
    def new_state():
        return secrets.token_urlsafe(24)

    def check(self, ticket, state):
        """The ticket's payload, or None for anything wrong."""
        if not self.key or not isinstance(ticket, str) or not state or not STATE_RE.match(state):
            return None
        parts = ticket.split(".")
        if len(parts) != 3 or parts[0] != "rc1" or len(ticket) > 4000:
            return None
        try:
            self.key.verify(_b64(parts[2]), (PREFIX + parts[1]).encode())
            p = json.loads(_b64(parts[1]))
        except Exception:   # bad signature, bad base64, bad JSON: all the same answer
            return None
        now = self.clock()
        if (not isinstance(p, dict) or p.get("aud") != AUDIENCE or p.get("state") != state
                or not isinstance(p.get("exp"), int) or p["exp"] < now
                or not isinstance(p.get("iat"), int) or p["iat"] > now + 60
                or not isinstance(p.get("nonce"), str) or not isinstance(p.get("sub"), str)):
            return None
        with self.lock:
            self.nonces = {n: e for n, e in self.nonces.items() if e > now}
            if p["nonce"] in self.nonces:
                return None
            self.nonces[p["nonce"]] = p["exp"]
        return p

    def who(self, payload):
        """The panel name of a checked ticket, or None when it may not enter.
        "staff" accounts are the owner's side (owner actions allowed)."""
        name = re.sub(r"[^A-Za-z0-9 ._-]", "", str(payload.get("name") or ""))[:40] or "account"
        role = payload.get("role")
        if role == "staff":
            return "staff:" + name
        if role == "moderator":
            return "account:" + name
        if self.team:
            m = self.team.by_account(payload["sub"])
            if m and not m["probation"] and "site:moderator" in m["roles"]:
                return "account:" + m["discord"]
        return None

    def open_session(self, who):
        token = "rss_" + secrets.token_urlsafe(32)
        with self.lock:
            now = self.clock()
            self.sessions = {h: v for h, v in self.sessions.items() if v[1] > now}
            self.sessions[hashlib.sha256(token.encode()).hexdigest()] = (who, now + SESSION_TTL)
        return token

    def session(self, token):
        if not isinstance(token, str) or not token.startswith("rss_") or len(token) > 100:
            return None
        with self.lock:
            v = self.sessions.get(hashlib.sha256(token.encode()).hexdigest())
        return v[0] if v and v[1] > self.clock() else None

    def close(self, token):
        with self.lock:
            self.sessions.pop(hashlib.sha256((token or "").encode()).hexdigest(), None)
