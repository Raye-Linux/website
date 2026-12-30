"""Tell panel staff when something needs a human: an application waiting for
a decision, a task proof the AI could not accept, a proposed task. Each item
notifies once (by email from no-reply and by a desktop notification) and
never when the system decided alone. What waited before the first run is not
news. The desktop notification is an empty Web Push (no content leaves for
the push service): the browser's service worker shows a fixed text and a
click opens the panel."""

import base64
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from contextlib import closing
from pathlib import Path

from .config import OWNER_DISCORD_ID

PANEL = "https://www.rayelinux.com/api/staff/panel"
SUBJECT = "mailto:no-reply@rayelinux.com"
# the services browsers use; nothing else may be called with a staff member's address
SERVICES = re.compile(r"(fcm\.googleapis\.com|updates\.push\.services\.mozilla\.com"
                      r"|[a-z0-9-]+\.notify\.windows\.com|web\.push\.apple\.com"
                      r"|[a-z0-9-]+\.push\.apple\.com)\Z")
SCHEMA = """
CREATE TABLE IF NOT EXISTS push_subs (
    endpoint TEXT PRIMARY KEY, staff TEXT NOT NULL, at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS notified (
    kind TEXT NOT NULL, ref TEXT NOT NULL, at REAL NOT NULL, PRIMARY KEY (kind, ref)
);
CREATE TABLE IF NOT EXISTS team_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""
LABELS = {"application": "A new application is waiting for a decision.",
          "proof": "A task proof needs a human check.",
          "proposal": "An AI-proposed task is waiting for approval.",
          "sanction": "A sanction of a staff member waits for the owner."}
# At most one "something needs a human" email per staff member every 6 hours
# (urgent owner sanctions bypass this cooldown) so admins are never spammed.
EMAIL_COOLDOWN = 6 * 3600


def b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


class Notifier:
    def __init__(self, tasks, send=None, keyfile="/var/lib/private/raye-site/vapid.pem"):
        self.tasks = tasks
        self.team = tasks.team
        self.clock = tasks.clock
        self.keyfile = Path(keyfile)
        self.send = send or self._post
        self._key = None

    def _connect(self):
        return self.team._connect()

    def init(self):
        with closing(self._connect()) as conn:
            conn.executescript(SCHEMA)

    # the keys

    def _private(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        if self._key is None:
            if self.keyfile.exists():
                self._key = serialization.load_pem_private_key(self.keyfile.read_bytes(), None)
            else:
                self._key = ec.generate_private_key(ec.SECP256R1())
                self.keyfile.parent.mkdir(parents=True, exist_ok=True)
                pem = self._key.private_bytes(
                    serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption())
                fd = os.open(self.keyfile, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "wb") as f:
                    f.write(pem)
        return self._key

    def public_key(self):
        from cryptography.hazmat.primitives import serialization
        raw = self._private().public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        return b64(raw)

    def authorization(self, endpoint):
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
        parts = urllib.parse.urlsplit(endpoint)
        claims = {"aud": "%s://%s" % (parts.scheme, parts.netloc),
                  "exp": int(self.clock()) + 12 * 3600, "sub": SUBJECT}
        head = b64(json.dumps({"typ": "JWT", "alg": "ES256"}).encode())
        body = b64(json.dumps(claims).encode())
        r, s = decode_dss_signature(self._private().sign(
            ("%s.%s" % (head, body)).encode(), ec.ECDSA(hashes.SHA256())))
        sig = b64(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
        return "vapid t=%s.%s.%s, k=%s" % (head, body, sig, self.public_key())

    # the subscriptions

    @staticmethod
    def _valid(endpoint):
        if not isinstance(endpoint, str) or len(endpoint) > 600:
            return False
        parts = urllib.parse.urlsplit(endpoint)
        return (parts.scheme == "https" and parts.port in (None, 443) and not parts.username
                and bool(SERVICES.match(parts.hostname or "")))

    def subscribe(self, staff, endpoint):
        if not self._valid(endpoint):
            raise ValueError("endpoint")
        with closing(self._connect()) as conn, conn:
            conn.execute("INSERT OR REPLACE INTO push_subs VALUES (?,?,?)",
                         (endpoint, staff[:80], self.clock()))

    def unsubscribe(self, endpoint):
        with closing(self._connect()) as conn, conn:
            conn.execute("DELETE FROM push_subs WHERE endpoint = ?", (endpoint,))

    def subscriptions(self):
        with closing(self._connect()) as conn:
            return [r[0] for r in conn.execute("SELECT endpoint FROM push_subs")]

    def _post(self, endpoint):
        req = urllib.request.Request(endpoint, data=b"", method="POST", headers={
            "Authorization": self.authorization(endpoint), "TTL": "3600", "Urgency": "normal",
            "Content-Length": "0"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status
        except urllib.error.HTTPError as exc:
            return exc.code
        except OSError:
            return 0

    # what needs a human

    def _waiting(self, conn, since):
        for r in conn.execute("SELECT id FROM applications WHERE status = 'pending'"
                              " AND COALESCE(moderation, '') != 'checking'"
                              " AND created_at > ?", (since,)):
            yield "application", r[0]
        if conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'task_proofs'").fetchone():
            for r in conn.execute("SELECT id FROM task_proofs WHERE outcome = 'review'"
                                  " AND at > ?", (since,)):
                yield "proof", str(r[0])
        if conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'proposals'").fetchone():
            for r in conn.execute("SELECT id FROM proposals WHERE state = 'proposed'"
                                  " AND created_at > ?", (since,)):
                yield "proposal", str(r[0])
        if conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'sanction_state'").fetchone():
            for r in conn.execute("SELECT id FROM sanction_state WHERE state = 'waiting'"
                                  " AND at > ?", (since,)):
                yield "sanction", r[0]

    def scan(self):
        """Notify every new item once. Returns how many items were announced."""
        with closing(self._connect()) as conn, conn:
            row = conn.execute("SELECT value FROM team_settings WHERE key = 'notify_since'").fetchone()
            if row is None:
                conn.execute("INSERT INTO team_settings VALUES ('notify_since', ?)",
                             (repr(self.clock()),))
                return 0
            since = float(row[0])
            fresh = [(k, ref) for k, ref in list(self._waiting(conn, since))
                     if not conn.execute("SELECT 1 FROM notified WHERE kind = ? AND ref = ?",
                                         (k, ref)).fetchone()]
            for kind, ref in fresh:
                conn.execute("INSERT INTO notified VALUES (?,?,?)", (kind, ref, self.clock()))
            staff = {r[0] for r in conn.execute(
                "SELECT discord FROM members WHERE status = 'active' AND roles LIKE '%\"site:admin\"%'"
                " AND email IS NOT NULL AND email <> ''")}
            owner = conn.execute("SELECT discord FROM members WHERE status = 'active' AND discord_id = ?"
                                 " AND email IS NOT NULL AND email <> ''", (OWNER_DISCORD_ID,)).fetchone()
            owner = owner[0] if owner else None
            now = self.clock()
            for kind, ref in fresh:
                for name in ({owner} - {None} if kind == "sanction" else staff):
                    if kind != "sanction" and conn.execute(
                        "SELECT 1 FROM kit_mail WHERE discord = ? AND key LIKE 'notify:%'"
                        " AND at > ?", (name, now - EMAIL_COOLDOWN)
                    ).fetchone():
                        continue
                    conn.execute("INSERT OR IGNORE INTO kit_mail (discord, key, how, at)"
                                 " VALUES (?,?,?,?)", (name, "notify:%s:%s" % (kind, ref),
                                                       "notify", now))
        if fresh:
            self._push_all()
        return len(fresh)

    def _push_all(self):
        for endpoint in self.subscriptions():
            if self.send(endpoint) in (404, 410):
                self.unsubscribe(endpoint)


def email_message(key, member, sender):
    """The EmailMessage for a 'notify:<kind>:<ref>' mail job."""
    from email.message import EmailMessage
    kind = key.split(":")[1] if key.count(":") >= 2 else ""
    if kind not in LABELS or not member or not member.get("email"):
        return None
    msg = EmailMessage()
    msg["From"], msg["To"] = sender, member["email"]
    msg["Subject"] = "Raye Team: something needs a human"
    msg.set_content("%s\n\nOpen the panel: %s\n\nYou get one message per item. This message is "
                    "from a no-reply address." % (LABELS[kind], PANEL))
    return msg
