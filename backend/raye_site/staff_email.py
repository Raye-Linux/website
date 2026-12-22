"""The staff panel's Email section: staff write to team members from
bonjour@rayelinux.com and read their replies, with the rules below.

    Raye Team (panel names "staff:<name>", and the admin token's names)
        write to any member, read every conversation, read the full log
    Admins ("admin:<discord>", a member with the site:admin role)
        write to any member, read only the conversations they started
        (and the replies to those), read the log of their own sends
    Moderators ("account:<name>") and everyone else: nothing at all

The member's address never leaves the server: the panel only gets the
member's name, and this module looks the address up when it sends.
Replies come from an IMAP reader that is off until /etc/raye-site/imap.env
exists. Only mail from a member's address is stored, as plain text."""

import html
import imaplib
import logging
import re
import smtplib
import socket
import ssl
import threading
from contextlib import closing
from dataclasses import dataclass, field, replace
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import getaddresses, make_msgid
from html.parser import HTMLParser

from . import listing
from .emails import _address
from .mailer import _parse_env, load_smtp_settings, send as smtp_send_message

log = logging.getLogger(__name__)

STAFF_SENDER = "Raye Linux <bonjour@rayelinux.com>"
SUBJECT_MAX = 150
TEXT_MAX = 5000
BODY_MAX = 8000
RAW_MAX = 1_000_000
PER_SYNC = 100
LIST_MAX = 200
IMAP_TIMEOUT = 30

SCHEMA = """
CREATE TABLE IF NOT EXISTS staff_mail_threads (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    member     TEXT NOT NULL,
    subject    TEXT NOT NULL,
    started_by TEXT,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS staff_mail (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    thread      INTEGER NOT NULL REFERENCES staff_mail_threads(id) ON DELETE CASCADE,
    at          REAL NOT NULL,
    direction   TEXT NOT NULL CHECK (direction IN ('out', 'in')),
    staff       TEXT,
    member      TEXT NOT NULL,
    subject     TEXT NOT NULL,
    body        TEXT NOT NULL,
    lang        TEXT,
    message_id  TEXT NOT NULL UNIQUE
);
CREATE INDEX IF NOT EXISTS staff_mail_thread ON staff_mail (thread, at);
CREATE TABLE IF NOT EXISTS staff_mail_state (k TEXT PRIMARY KEY, v TEXT);
"""

T = {
    "en": {"subject": "A message from the Raye Team", "hello": "Hello {name},",
           "sign": "{who}, Raye Linux Team",
           "foot": "You can reply to this email: it reaches the Raye Team."},
    "fr": {"subject": "Un message de la Raye Team", "hello": "Bonjour {name},",
           "sign": "{who}, Raye Linux Team",
           "foot": "Vous pouvez répondre à ce courriel : il arrive à la Raye Team."},
}


class Denied(Exception):
    pass


class SendFailed(Exception):
    pass


def level_of(who, team=None):
    """"team", "admin" or None. With a team, an admin must still be one."""
    if not isinstance(who, str) or not who or who.startswith("account:"):
        return None
    if who.startswith("admin:"):
        if team is None:
            return "admin"
        m = team.member(who[6:])
        ok = m and m["status"] == "active" and not m["probation"] and "site:admin" in m["roles"]
        return "admin" if ok else None
    return "team"


def can_email(who, team=None):
    return level_of(who, team) is not None


def can_read_thread(who, thread, team=None):
    lv = level_of(who, team)
    if lv == "team":
        return True
    return lv == "admin" and bool(thread) and thread.get("started_by") == who


# ---- reading the mailbox

@dataclass(frozen=True)
class ImapSettings:
    host: str
    port: int
    user: str
    password: str = field(repr=False)
    tls_name: str = ""
    folder: str = "INBOX"


def load_imap_settings(paths):
    """The first complete imap.env among paths, or None (the reader is off)."""
    for path in paths:
        try:
            with open(path, encoding="utf-8") as f:
                v = _parse_env(f.read())
        except (OSError, UnicodeDecodeError):
            continue
        try:
            port = int(v.get("IMAP_PORT") or 993)
        except ValueError:
            continue
        host, user, pw = v.get("IMAP_HOST"), v.get("IMAP_USER"), v.get("IMAP_PASSWORD")
        if host and user and pw and 0 < port < 65536:
            return ImapSettings(host, port, user, pw, v.get("IMAP_TLS_NAME") or host,
                                v.get("IMAP_FOLDER") or "INBOX")
    return None


class _IMAP(imaplib.IMAP4_SSL):
    """Connects to an address, checks the certificate against a name."""

    def __init__(self, host, port, tls_name, context, timeout):
        self._tls_name = tls_name
        super().__init__(host, port, ssl_context=context, timeout=timeout)

    def _create_socket(self, timeout):
        sock = socket.create_connection((self.host, self.port), timeout)
        return self.ssl_context.wrap_socket(sock, server_hostname=self._tls_name)


class ImapClient:
    """fetch_after(last_uid) -> (uidvalidity, [(uid, raw bytes)]), read only."""

    def __init__(self, settings, cafile=None, connect=None):
        self.s = settings
        self.cafile = cafile
        self.connect = connect

    def _open(self):
        if self.connect:
            return self.connect(self.s)
        ctx = ssl.create_default_context(cafile=self.cafile)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        return _IMAP(self.s.host, self.s.port, self.s.tls_name, ctx, IMAP_TIMEOUT)

    def fetch_after(self, last_uid):
        conn = self._open()
        try:
            conn.login(self.s.user, self.s.password)
            typ, _ = conn.select('"%s"' % self.s.folder.replace('"', ""), readonly=True)
            if typ != "OK":
                raise imaplib.IMAP4.error("cannot open the folder")
            validity = 0
            typ, data = conn.response("UIDVALIDITY")
            if data and data[0]:
                validity = int(data[0])
            typ, data = conn.uid("SEARCH", None, "UID %d:*" % (last_uid + 1))
            uids = sorted(int(u) for u in (data[0] or b"").split() if int(u) > last_uid)[:PER_SYNC]
            out = []
            for uid in uids:
                typ, d = conn.uid("FETCH", str(uid), "(RFC822.SIZE)")
                m = re.search(rb"RFC822.SIZE (\d+)", d[0] if isinstance(d[0], bytes) else (d[0] or b""))
                if m and int(m.group(1)) > RAW_MAX:
                    out.append((uid, b""))
                    continue
                typ, d = conn.uid("FETCH", str(uid), "(BODY.PEEK[])")
                raw = next((x[1] for x in d if isinstance(x, tuple)), b"")
                out.append((uid, raw))
            return validity, out
        finally:
            try:
                conn.logout()
            except Exception:
                pass


class _Text(HTMLParser):
    SKIP = {"script", "style", "head", "title"}
    BREAK = {"p", "br", "div", "li", "tr", "h1", "h2", "h3", "h4", "blockquote"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.BREAK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        elif tag in self.BREAK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def html_to_text(src):
    p = _Text()
    try:
        p.feed(src)
        p.close()
    except Exception:
        pass
    return "".join(p.out)


_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_text(text):
    text = _CTRL.sub("", (text or "").replace("\r\n", "\n").replace("\r", "\n"))
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text[:BODY_MAX]


def plain_body(msg):
    """text/plain if there is one, else the HTML as text. Never HTML."""
    part = msg.get_body(preferencelist=("plain",))
    if part is not None:
        return clean_text(part.get_content())
    part = msg.get_body(preferencelist=("html",))
    if part is not None:
        return clean_text(html_to_text(part.get_content()))
    return ""


def _ids(value):
    return re.findall(r"<[^<>\s]{1,300}>", value or "")[:20]


# ---- the service

class StaffMail:
    def __init__(self, store, team, config, clock, smtp_send=None, reader=None, reader_factory=None):
        self.store, self.team, self.config, self.clock = store, team, config, clock
        self.smtp_send = smtp_send or self._smtp
        self.reader = reader
        self.reader_factory = reader_factory
        self.lock = threading.Lock()

    def init(self):
        with closing(self.store._connect()) as conn, conn:
            conn.executescript(SCHEMA)

    # who

    def level(self, who):
        return level_of(who, self.team)

    def _need(self, who):
        lv = self.level(who)
        if lv is None:
            raise Denied("email")
        return lv

    # sending

    def _smtp(self, msg, to):
        settings = load_smtp_settings(self.config.smtp_env_paths)
        if settings is None:
            raise SendFailed("no credentials")
        smtp_send_message(replace(settings, sender=STAFF_SENDER), msg, to,
                          self.config.smtp_tls_name, self.config.smtp_cafile)

    @staticmethod
    def _shown(who):
        return re.sub(r"^[a-z]+:", "", who or "")[:40] or "Raye Team"

    def template(self, who, member_name, lang=None):
        self._need(who)
        m = self._member(member_name)
        lang = lang if lang in T else ("fr" if m.get("lang") == "fr" else "en")
        t = T[lang]
        return {"lang": lang, "subject": t["subject"], "hello": t["hello"].format(name=m["discord"]),
                "sign": t["sign"].format(who=self._shown(who)), "foot": t["foot"]}

    def _member(self, name):
        m = self.team.member(name) if isinstance(name, str) else None
        if not m or m["status"] != "active" or not m.get("email"):
            raise LookupError("member")
        return m

    def send(self, who, member_name, subject, text, lang=None, thread_id=None):
        self._need(who)
        if not (isinstance(subject, str) and isinstance(text, str)):
            raise ValueError("fields")
        subject, text = subject.strip(), text.replace("\r\n", "\n").strip()
        if not subject or "\n" in subject or "\r" in subject or len(subject) > SUBJECT_MAX:
            raise ValueError("subject")
        if not text or len(text) > TEXT_MAX:
            raise ValueError("text")
        m = self._member(member_name)
        thread = None
        if thread_id is not None:
            thread = self._thread_row(thread_id)
            if thread is None or thread["member"] != m["discord"]:
                raise LookupError("thread")
            if not can_read_thread(who, thread, self.team):
                raise Denied("thread")
        tpl = self.template(who, m["discord"], lang)
        prior = self._chain(thread["id"]) if thread else []
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Reply-To"] = STAFF_SENDER, m["email"], "bonjour@rayelinux.com"
        msg["Subject"] = ("Re: " + subject) if prior and not subject.lower().startswith("re:") else subject
        msg["Message-ID"] = mid = make_msgid(domain="rayelinux.com")
        if prior:
            msg["In-Reply-To"] = prior[-1]
            msg["References"] = " ".join(prior[-10:])
        msg.set_content("\n\n".join((tpl["hello"], text, tpl["sign"], "-- \n" + tpl["foot"])))
        try:
            self.smtp_send(msg, m["email"])
        except SendFailed:
            raise
        except (smtplib.SMTPException, OSError, ValueError) as exc:
            log.warning("staff email not sent: %s", type(exc).__name__)
            raise SendFailed(type(exc).__name__) from exc
        now = self.clock()
        with closing(self.store._connect()) as conn, conn:
            if thread is None:
                tid = conn.execute("INSERT INTO staff_mail_threads (member, subject, started_by,"
                                   " created_at) VALUES (?,?,?,?)",
                                   (m["discord"], subject, who[:80], now)).lastrowid
            else:
                tid = thread["id"]
            conn.execute("INSERT INTO staff_mail (thread, at, direction, staff, member, subject, body,"
                         " lang, message_id) VALUES (?,?,?,?,?,?,?,?,?)",
                         (tid, now, "out", who[:80], m["discord"], msg["Subject"], text, tpl["lang"], mid))
        return {"thread": tid, "at": now, "direction": "out", "staff": who, "member": m["discord"],
                "subject": msg["Subject"], "body": text, "lang": tpl["lang"], "message_id": mid}

    # reading what is kept

    def _thread_row(self, tid):
        if isinstance(tid, bool) or not isinstance(tid, int):
            return None
        with closing(self.store._connect()) as conn:
            r = conn.execute("SELECT * FROM staff_mail_threads WHERE id = ?", (tid,)).fetchone()
        return dict(r) if r else None

    def _chain(self, tid):
        with closing(self.store._connect()) as conn:
            return [r[0] for r in conn.execute(
                "SELECT message_id FROM staff_mail WHERE thread = ? ORDER BY at, id", (tid,))]

    def threads(self, who):
        lv = self.level(who)
        if lv is None:
            return []
        sql = ("SELECT t.id, t.member, t.subject, t.started_by, MAX(m.at) AS last_at, COUNT(m.id) AS n,"
               " (SELECT direction FROM staff_mail WHERE thread = t.id ORDER BY at DESC, id DESC LIMIT 1)"
               " AS last_direction FROM staff_mail_threads t JOIN staff_mail m ON m.thread = t.id")
        args = ()
        if lv == "admin":
            sql += " WHERE t.started_by = ?"
            args = (who,)
        sql += " GROUP BY t.id ORDER BY last_at DESC LIMIT %d" % LIST_MAX
        with closing(self.store._connect()) as conn:
            rows = [dict(r) for r in conn.execute(sql, args)]
        for r in rows:
            if lv != "team":
                r.pop("started_by")
        return rows

    def page(self, who, query):
        """threads(), filtered, counted and cut in pages. An admin's list starts from
        their own conversations only, so does every count."""
        lv = self.level(who)
        base = ("SELECT t.id, t.member, t.subject, t.started_by, MAX(m.at) AS last_at, COUNT(m.id) AS n,"
                " (SELECT direction FROM staff_mail WHERE thread = t.id ORDER BY at DESC, id DESC LIMIT 1)"
                " AS last_direction FROM staff_mail_threads t JOIN staff_mail m ON m.thread = t.id")
        args = ()
        if lv != "team":
            base += " WHERE t.started_by = ?"      # a person with no level started none
            args = (who if lv == "admin" else None,)
        base += " GROUP BY t.id"
        with closing(self.store._connect()) as conn:
            filters = [
                listing.Filter("state", "State", [
                    ("reply", "Waiting for an answer", "last_direction = 'in'", ()),
                    ("sent", "Answered or sent", "last_direction = 'out'", ())], any_label="Any state"),
                listing.equals("member", "Member", "member",
                               listing.values(conn, base, args, "member"), "Any member"),
                listing.periods("date", "Date", "last_at", self.clock())]
            sorts = [("waiting", "Waiting first", "(last_direction = 'in') DESC, last_at DESC, id"),
                     ("newest", "Newest", "last_at DESC, id"), ("oldest", "Oldest", "last_at, id"),
                     ("name", "Name", "fold(member), last_at DESC, id")]
            rows, bar = listing.run(conn, base, args, filters, sorts, query, ("member", "subject"))
        if lv != "team":
            for r in rows:
                r.pop("started_by")
        return rows, bar

    def thread(self, who, tid):
        t = self._thread_row(tid)
        if t is None or not can_read_thread(who, t, self.team):
            return None
        with closing(self.store._connect()) as conn:
            msgs = [dict(r) for r in conn.execute(
                "SELECT at, direction, staff, subject, body FROM staff_mail WHERE thread = ?"
                " ORDER BY at, id", (tid,))]
        m = self.team.member(t["member"]) or {}
        return {"id": t["id"], "member": t["member"], "subject": t["subject"],
                "lang": m.get("lang") or "en", "messages": msgs}

    def log(self, who):
        lv = self.level(who)
        if lv is None:
            return []
        sql = ("SELECT at, staff, member, subject, thread FROM staff_mail WHERE direction = 'out'")
        args = ()
        if lv == "admin":
            sql += " AND staff = ?"
            args = (who,)
        sql += " ORDER BY at DESC, id DESC LIMIT %d" % LIST_MAX
        with closing(self.store._connect()) as conn:
            return [dict(r) for r in conn.execute(sql, args)]

    # replies

    def _reader(self):
        if self.reader is not None:
            return self.reader
        return self.reader_factory() if self.reader_factory else None

    def replies_connected(self):
        return self._reader() is not None

    def state(self, key):
        with closing(self.store._connect()) as conn:
            r = conn.execute("SELECT v FROM staff_mail_state WHERE k = ?", (key,)).fetchone()
        return r[0] if r else None

    def _set_state(self, conn, key, value):
        conn.execute("INSERT INTO staff_mail_state (k, v) VALUES (?,?)"
                     " ON CONFLICT(k) DO UPDATE SET v = excluded.v", (key, value))

    def status(self):
        return {"replies": self.replies_connected(), "error": self.state("error") or "",
                "last_sync": float(self.state("last_sync") or 0)}

    def _addresses(self):
        with closing(self.team._connect()) as conn:
            return {r[1].strip().lower(): r[0] for r in conn.execute(
                "SELECT discord, email FROM members WHERE status = 'active' AND email IS NOT NULL")}

    def sync(self):
        """Read new mail, keep what comes from a member. Returns how many were kept."""
        reader = self._reader()
        if reader is None:
            return 0
        if not self.lock.acquire(blocking=False):
            return 0
        try:
            last = int(self.state("last_uid") or 0)
            try:
                validity, mails = reader.fetch_after(last)
                if self.state("uidvalidity") not in (None, str(validity)):
                    last = 0
                    validity, mails = reader.fetch_after(0)
            except (OSError, imaplib.IMAP4.error, ssl.SSLError) as exc:
                with closing(self.store._connect()) as conn, conn:
                    self._set_state(conn, "error", type(exc).__name__)
                log.warning("staff mail: cannot read the mailbox (%s)", type(exc).__name__)
                return 0
            members = self._addresses()
            kept = 0
            top = last
            for uid, raw in mails:
                top = max(top, uid)
                kept += self._keep(raw, members) if raw else 0
            with closing(self.store._connect()) as conn, conn:
                self._set_state(conn, "last_uid", str(top))
                self._set_state(conn, "uidvalidity", str(validity))
                self._set_state(conn, "error", "")
                self._set_state(conn, "last_sync", str(self.clock()))
            return kept
        finally:
            self.lock.release()

    def _keep(self, raw, members):
        try:
            msg = BytesParser(policy=policy.default).parsebytes(raw)
            senders = [a.strip().lower() for _, a in getaddresses([str(msg.get("From") or "")])]
            name = next((members[a] for a in senders if a in members), None)
            if name is None:
                return 0            # not a member: nothing of it is kept
            body = plain_body(msg)
            subject = re.sub(r"\s+", " ", str(msg.get("Subject") or "")).strip()[:SUBJECT_MAX] or "(no subject)"
            ids = _ids(str(msg.get("In-Reply-To") or "")) + _ids(str(msg.get("References") or ""))
            mid = (_ids(str(msg.get("Message-ID") or "")) or ["<none>"])[0]
        except Exception:
            log.warning("staff mail: one mail could not be read")
            return 0
        if mid == "<none>":
            import hashlib
            mid = "<sha-%s@local>" % hashlib.sha256(raw).hexdigest()[:40]
        now = self.clock()
        with closing(self.store._connect()) as conn, conn:
            if conn.execute("SELECT 1 FROM staff_mail WHERE message_id = ?", (mid,)).fetchone():
                return 0
            tid = None
            for ref in reversed(ids):
                r = conn.execute("SELECT thread FROM staff_mail WHERE message_id = ? AND member = ?",
                                 (ref, name)).fetchone()
                if r:
                    tid = r[0]
                    break
            if tid is None:
                r = conn.execute("SELECT id FROM staff_mail_threads WHERE member = ?"
                                 " ORDER BY id DESC LIMIT 1", (name,)).fetchone()
                tid = r[0] if r else conn.execute(
                    "INSERT INTO staff_mail_threads (member, subject, started_by, created_at)"
                    " VALUES (?,?,NULL,?)", (name, subject, now)).lastrowid
            conn.execute("INSERT INTO staff_mail (thread, at, direction, staff, member, subject, body,"
                         " lang, message_id) VALUES (?,?,?,?,?,?,?,?,?)",
                         (tid, now, "in", None, name, subject, body, None, mid))
        return 1
