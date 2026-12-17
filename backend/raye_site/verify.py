"""Verification of applications, in the four ways the applicant agreed to.

Only these are looked at, and only when the applicant ticked the consent box
of the form (applications.verify_consent):

    1. what the applicant gave: their links, their GitHub account;
    2. their history INSIDE Raye's spaces: Discord account age (from the id),
       earlier applications, Trust Score history;
    3. abuse signals: a throwaway email domain, a very new GitHub account,
       the same email, GitHub or text in another application;
    4. the public work of the profiles they linked.

Never: a search of the person's name on the web or social networks, a
people-search site, a data broker, anything about private life.

The result is a list of signals, each with its source, shown to staff in the
panel. There is no hidden score and nothing is ever declined on it: a doubt
goes to a human. When a link does not show the applicant's name, a one-time
code (the ownership challenge) can be put on the site, in a DNS TXT record or
in a GitHub profile README or gist; the code is checked here, it expires in
seven days with a reminder on the fifth, then a human decides.

Every outside address is fetched through Fetcher: https only, no credentials
in the address, the standard port, every resolved address must be public (also
after each redirect, and again right before connecting), at most MAX_BYTES
read."""

import ipaddress
import json
import logging
import re
import secrets
import socket
import ssl
import subprocess
import urllib.parse
from contextlib import closing
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

log = logging.getLogger(__name__)

DAY = 86400
MAX_BYTES = 200_000
MAX_HOPS = 3
TIMEOUT = 10
SITE = "https://www.rayelinux.com"
REF = re.compile(r"[0-9a-f]{16}")
DISCORD_EPOCH_MS = 1420070400000
NEW_ACCOUNT_DAYS = 30
CHALLENGE_DAYS, REMIND_DAYS = 7, 5
AGENT = "RayeLinuxSite-Verify/1.0 (+https://www.rayelinux.com)"
DISPOSABLE = {"mailinator.com", "guerrillamail.com", "10minutemail.com", "tempmail.com",
              "temp-mail.org", "yopmail.com", "trashmail.com", "throwawaymail.com",
              "sharklasers.com", "getnada.com", "maildrop.cc", "dispostable.com",
              "fakeinbox.com", "mintemail.com"}
BOILERPLATE = ("passionate about", "excited to", "leverage", "amazing project", "i am writing to",
               "dynamic team", "synergy", "cutting-edge", "fast-paced", "i believe i would be")

SCHEMA = """
CREATE TABLE IF NOT EXISTS app_checks (
    id INTEGER PRIMARY KEY AUTOINCREMENT, app_id TEXT NOT NULL, at REAL NOT NULL,
    check_name TEXT NOT NULL, level TEXT NOT NULL CHECK (level IN ('ok', 'info', 'warn')),
    text TEXT NOT NULL, source TEXT NOT NULL, needs_proof INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS app_checks_app ON app_checks(app_id);
CREATE TABLE IF NOT EXISTS app_challenges (
    app_id TEXT PRIMARY KEY, code TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'pending' CHECK (state IN ('pending', 'verified', 'expired')),
    created_at REAL NOT NULL, expires_at REAL NOT NULL, reminded_at REAL, checked_at REAL
);
"""


class Unsafe(Exception):
    """An address the server must not fetch."""


# ---- fetching ---------------------------------------------------------------------------

def public_ip(raw):
    try:
        ip = ipaddress.ip_address(raw)
    except ValueError:
        return False
    if getattr(ip, "ipv4_mapped", None):
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def _check_url(url, resolver):
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise Unsafe("only plain https addresses are fetched")
    try:
        port = parts.port or 443
    except ValueError:
        raise Unsafe("bad port") from None
    if port != 443:
        raise Unsafe("only the standard port is used")
    try:
        found = {a[4][0] for a in resolver(parts.hostname, port, type=socket.SOCK_STREAM)}
    except OSError:
        raise Unsafe("the name does not resolve") from None
    if not found or not all(public_ip(ip) for ip in found):
        raise Unsafe("private or reserved address refused")
    return parts, sorted(found)[0]


def _https_once(resolver):
    def opener(url, timeout):
        parts, ip = _check_url(url, resolver)       # again, right before connecting
        raw = socket.create_connection((ip, 443), timeout=timeout)
        sock = ssl.create_default_context().wrap_socket(raw, server_hostname=parts.hostname)
        try:
            path = (parts.path or "/") + ("?" + parts.query if parts.query else "")
            sock.sendall(("GET %s HTTP/1.1\r\nHost: %s\r\nUser-Agent: %s\r\nAccept: */*\r\n"
                          "Accept-Encoding: identity\r\nConnection: close\r\n\r\n"
                          % (path, parts.hostname, AGENT)).encode("ascii", "ignore"))
            data = b""
            while len(data) < MAX_BYTES + 8192:
                chunk = sock.recv(16384)
                if not chunk:
                    break
                data += chunk
        finally:
            sock.close()
        head, _, body = data.partition(b"\r\n\r\n")
        lines = head.decode("latin-1").split("\r\n")
        status = int(lines[0].split()[1])
        headers = {k.strip().lower(): v.strip()
                   for k, _, v in (line.partition(":") for line in lines[1:])}
        return status, headers, body[:MAX_BYTES]
    return opener


class Fetcher:
    def __init__(self, resolver=socket.getaddrinfo, opener=None, timeout=TIMEOUT):
        self.resolver, self.timeout = resolver, timeout
        self.opener = opener or _https_once(resolver)

    def get(self, url):
        """(status, text). Raises Unsafe for anything that is not a plain public https page."""
        for _ in range(MAX_HOPS + 1):
            _check_url(url, self.resolver)
            status, headers, body = self.opener(url, self.timeout)
            if status in (301, 302, 303, 307, 308) and headers.get("location"):
                url = urllib.parse.urljoin(url, headers["location"])
                continue
            return status, body[:MAX_BYTES].decode("utf-8", "replace")
        raise Unsafe("too many redirects")


def github_api(fetcher=None):
    fetcher = fetcher or Fetcher()

    def get(path):
        try:
            status, text = fetcher.get("https://api.github.com" + path)
            return json.loads(text) if status == 200 else None
        except (Unsafe, OSError, ValueError):
            return None
    return get


def dns_txt(name):
    """TXT records of a name, through dig (empty when it is not installed)."""
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,253}", name):
        return []
    try:
        out = subprocess.run(["dig", "+short", "+time=3", "+tries=1", "TXT", name],
                             capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [line.strip().strip('"') for line in out.splitlines() if line.strip()]


# ---- the checks: each returns signals {check, level, text, source} -------------------------

def _sig(check, level, text, source, needs_proof=False):
    return {"check": check, "level": level, "text": text, "source": source,
            "needs_proof": bool(needs_proof)}


def links_of(app):
    return re.findall(r"https://[^\s<>\"',]+", app.get("links") or "")[:3]


def _names(app):
    return [n.lower() for n in (app.get("discord"), app.get("github")) if n]


def check_links(app, fetch):
    out = []
    for url in links_of(app):
        try:
            status, text = fetch(url)
        except Unsafe as exc:
            out.append(_sig("links", "warn", "address refused (%s)" % exc, url))
            continue
        except OSError:
            out.append(_sig("links", "warn", "the address could not be reached", url))
            continue
        if status >= 400 or status == 0:
            out.append(_sig("links", "warn", "the page does not exist (HTTP %d)" % status, url))
        elif any(n in (text + " " + url).lower() for n in _names(app)):
            out.append(_sig("links", "ok", "the page names the applicant", url))
        else:
            out.append(_sig("links", "info", "the page does not name the applicant: ownership "
                            "is not confirmed", url, needs_proof=True))
    return out


def _when(iso):
    return datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()


def check_github(app, api, now):
    login = app.get("github")
    if not login:
        return []
    src = "https://github.com/" + login
    user = api("/users/" + login)
    if not user:
        return [_sig("github", "warn", "the GitHub account %s was not found" % login, src)]
    out, bad = [], False
    try:
        age = int((now - _when(user["created_at"])) / DAY)
    except (KeyError, ValueError):
        age = None
    if age is not None and age < NEW_ACCOUNT_DAYS:
        out.append(_sig("github", "warn", "the GitHub account is only %d days old" % age, src))
        bad = True
    repos = api("/users/%s/repos?per_page=100&type=owner&sort=pushed" % login) or []
    own = [r for r in repos if not r.get("fork")]
    if not repos:
        out.append(_sig("github", "warn", "no public repository", src))
        bad = True
    elif not own:
        out.append(_sig("github", "warn", "only forks: no repository of their own", src))
        bad = True
    if not bad:
        latest = max((r.get("pushed_at") or "" for r in own), default="")[:10]
        out.append(_sig("github", "ok", "%d own repositories, last push %s%s" % (
            len(own), latest or "?", ", account %d days old" % age if age is not None else ""), src))
    return out


def normal(text):
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


def check_abuse(app, others):
    out = []
    domain = (app.get("email") or "@").rsplit("@", 1)[-1].lower()
    if domain in DISPOSABLE:
        out.append(_sig("abuse", "warn", "throwaway email domain (%s)" % domain, "the form"))
    mine = normal(app.get("why"))
    for o in others:
        ref = "application " + str(o.get("id", ""))[:8]
        if app.get("email") and (o.get("email") or "").lower() == app["email"].lower():
            out.append(_sig("abuse", "info", "same email in another application", ref))
        if app.get("github") and (o.get("github") or "").lower() == app["github"].lower():
            out.append(_sig("abuse", "info", "same GitHub account in another application", ref))
        if len(mine) >= 20 and normal(o.get("why")) == mine:
            same_person = ((app.get("email") and (o.get("email") or "").lower() == app["email"].lower())
                           or (app.get("github") and (o.get("github") or "").lower() == app["github"].lower()))
            if same_person:
                out.append(_sig("abuse", "info", "same text sent again by the same person", ref))
            else:
                out.append(_sig("abuse", "warn", "same text as another application", ref))
    return out


def snowflake_ms(raw):
    try:
        return (int(raw) >> 22) + DISCORD_EPOCH_MS
    except (TypeError, ValueError):
        return None


def check_internal(app, member, others, now):
    out = []
    ms = snowflake_ms(app.get("discord_id"))
    if ms is not None:
        age = int((now - ms / 1000) / DAY)
        out.append(_sig("raye", "warn" if age < NEW_ACCOUNT_DAYS else "ok",
                        "the Discord account is %d days old" % age, "Discord id"))
    declined = sum(1 for o in others if o.get("status") == "declined")
    if declined:
        out.append(_sig("raye", "info", "%d earlier application(s) declined" % declined,
                        "Raye applications"))
    if member:
        text = "Trust Score history: score %s" % member.get("score")
        if member.get("frozen"):
            text += ", frozen"
        if member.get("status") == "revoked":
            text += ", was revoked from the team"
        bad = member.get("frozen") or member.get("status") == "revoked"
        out.append(_sig("raye", "warn" if bad else "info", text, "Raye Team record"))
    return out


def check_text(app):
    hits = [p for p in BOILERPLATE if p in (app.get("why") or "").lower()]
    if len(hits) >= 2:
        return [_sig("text", "info", "the text uses stock phrases (%s): a hint to read it with "
                     "care, nothing more" % ", ".join(hits[:3]), "the form")]
    return []


def summarize(signals):
    """clear = every signal is good and the work is confirmed; anything else is a
    human. There is no 'decline': a guess never declines anyone."""
    warns = [s["text"] for s in signals if s["level"] == "warn"]
    proof = any(s.get("needs_proof") for s in signals)
    clear = any(s["level"] == "ok" for s in signals) and not warns and not proof
    return {"verdict": "clear" if clear else "review", "reasons": warns, "needs_proof": proof}


# ---- storing, the challenge --------------------------------------------------------------

class Verifier:
    def __init__(self, store, clock):
        self.store, self.clock = store, clock

    def _connect(self):
        return self.store._connect()

    def init(self):
        from .kits import SCHEMA as KITS_SCHEMA
        with closing(self._connect()) as conn:
            conn.executescript(SCHEMA + KITS_SCHEMA)

    def checks(self, ref):
        with closing(self._connect()) as conn:
            return [dict(r) for r in conn.execute(
                "SELECT check_name AS \"check\", level, text, source, needs_proof, at"
                " FROM app_checks WHERE app_id = ? ORDER BY id", (ref,))]

    def _save(self, conn, ref, signals, keep=False):
        if not keep:
            conn.execute("DELETE FROM app_checks WHERE app_id = ? AND check_name <> 'challenge'",
                         (ref,))
        for s in signals:
            conn.execute("INSERT INTO app_checks (app_id, at, check_name, level, text, source,"
                         " needs_proof) VALUES (?,?,?,?,?,?,?)",
                         (ref, self.clock(), s["check"], s["level"], s["text"], s["source"],
                          int(s.get("needs_proof", False))))

    def _others(self, conn, ref, app):
        rows = conn.execute(
            "SELECT id, email, github, why, status FROM applications WHERE id <> ? AND"
            " (lower(email) = lower(?) OR lower(github) = lower(?) OR discord = ? OR why = ?)",
            (ref, app.get("email") or "", app.get("github") or "", app["discord"], app["why"]))
        return [dict(r) for r in rows]

    def _member(self, conn, app):
        try:
            row = conn.execute("SELECT score, frozen, status FROM members WHERE discord = ?",
                               (app["discord"],)).fetchone()
        except Exception:
            return None
        return dict(row) if row else None

    def run(self, ref, fetch=None, api=None):
        """Run the checks of an application and keep what they found."""
        app = self.store.get(ref)
        if app is None:
            return None
        if not app.get("verify_consent"):
            signals = [_sig("consent", "info", "the applicant did not give the consent to "
                            "verification: nothing was checked outside the form", "the form")]
        else:
            fetcher = Fetcher() if fetch is None or api is None else None
            fetch = fetch or fetcher.get
            api = api or github_api(fetcher)
            with closing(self._connect()) as conn:
                others, member = self._others(conn, ref, app), self._member(conn, app)
            now = self.clock()
            signals = (check_links(app, fetch) + check_github(app, api, now)
                       + check_abuse(app, others) + check_internal(app, member, others, now)
                       + check_text(app))
        with closing(self._connect()) as conn, conn:
            self._save(conn, ref, signals)
        found = self.checks(ref)
        return {"checks": found, "summary": summarize(found)}

    # the ownership challenge

    def challenge_row(self, ref):
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT * FROM app_challenges WHERE app_id = ?", (ref,)).fetchone()
        return dict(row) if row else None

    def challenge(self, ref):
        row = self.challenge_row(ref)
        if row:
            return row
        now = self.clock()
        with closing(self._connect()) as conn, conn:
            conn.execute("INSERT INTO app_challenges (app_id, code, created_at, expires_at)"
                         " VALUES (?,?,?,?)", (ref, "raye-verify-" + secrets.token_hex(6), now,
                                               now + CHALLENGE_DAYS * DAY))
        return self.challenge_row(ref)

    def pending_challenges(self, older_than=0):
        """Pending challenges not looked at in the last older_than seconds."""
        with closing(self._connect()) as conn:
            return [dict(r) for r in conn.execute(
                "SELECT * FROM app_challenges WHERE state = 'pending' AND"
                " COALESCE(checked_at, 0) <= ?", (self.clock() - older_than,))]

    def _places(self, app, api):
        places = []
        for url in links_of(app):
            p = urllib.parse.urlsplit(url)
            origin = "%s://%s" % (p.scheme, p.netloc)
            places += [url, origin + "/.well-known/raye-verify.txt", origin + "/raye-verify.txt"]
        login = app.get("github")
        if login:
            places.append("https://raw.githubusercontent.com/%s/%s/HEAD/README.md" % (login, login))
            for gist in (api("/users/%s/gists" % login) or [])[:10]:
                for f in (gist.get("files") or {}).values():
                    if f.get("raw_url"):
                        places.append(f["raw_url"])
        return places

    def follow_up(self, ref, code):
        """The challenge behind the follow-up form, when the code is the right one."""
        row = self.challenge_row(ref) if isinstance(ref, str) and REF.fullmatch(ref) else None
        if row is None or not isinstance(code, str) or not secrets.compare_digest(
                row["code"].encode(), code.encode()):
            return None
        app = self.store.get(ref)
        return dict(row, lang=(app or {}).get("lang", "en")) if app else None

    def check_challenge(self, ref, fetch, api, txt=None, extra=()):
        """Look for the code in the usual places and in the pages the applicant names
        (extra: https only; a code in a meta tag or anywhere in the page counts)."""
        row, app = self.challenge_row(ref), self.store.get(ref)
        if row is None or app is None:
            return None
        if row["state"] != "pending":
            return row
        found = None
        named = [u for u in list(extra)[:3] if isinstance(u, str) and u.startswith("https://")]
        for url in named + self._places(app, api):
            try:
                status, text = fetch(url)
            except (Unsafe, OSError):
                continue
            if status == 200 and row["code"] in text:
                found = url
                break
        if not found and txt:
            for url in links_of(app):
                host = urllib.parse.urlsplit(url).hostname
                if host and any(row["code"] in r for r in txt("_raye-verify." + host)):
                    found = "DNS TXT _raye-verify." + host
                    break
        with closing(self._connect()) as conn, conn:
            conn.execute("UPDATE app_challenges SET checked_at = ?, state = ? WHERE app_id = ?",
                         (self.clock(), "verified" if found else "pending", ref))
            if found:
                self._save(conn, ref, [_sig("challenge", "ok", "ownership confirmed: the code "
                                            "was found", found)], keep=True)
        return self.challenge_row(ref)

    def tick(self):
        """Remind on the fifth day, expire on the seventh: then a human decides."""
        out = {"reminded": [], "expired": []}
        now = self.clock()
        with closing(self._connect()) as conn, conn:
            for r in conn.execute("SELECT * FROM app_challenges WHERE state = 'pending'").fetchall():
                if now >= r["expires_at"]:
                    conn.execute("UPDATE app_challenges SET state = 'expired' WHERE app_id = ?",
                                 (r["app_id"],))
                    self._save(conn, r["app_id"], [_sig(
                        "challenge", "warn", "ownership proof expired without the code: a human "
                        "reviews this application", "the challenge")], keep=True)
                    out["expired"].append(r["app_id"])
                elif now - r["created_at"] >= REMIND_DAYS * DAY and not r["reminded_at"]:
                    conn.execute("UPDATE app_challenges SET reminded_at = ? WHERE app_id = ?",
                                 (now, r["app_id"]))
                    out["reminded"].append(r["app_id"])
        return out

    # the email of the challenge (from no-reply, with the follow-up questions of this case)

    def questions(self, ref, fr):
        qs = []
        for s in self.checks(ref):
            if s.get("needs_proof"):
                qs.append(("Quelle partie de %s avez-vous réalisée, et comment pouvons-nous le "
                           "vérifier ?" if fr else "Which part of %s did you make, and how can "
                           "we check it?") % s["source"])
            elif s["check"] == "github" and s["level"] == "warn" and "fork" in s["text"]:
                qs.append("Quels commits de vos forks sont les vôtres ?" if fr else
                          "Which commits in your forks are yours?")
        qs.append("Décrivez un travail précis que vous avez fait et que nous pouvons regarder."
                  if fr else "Describe one specific piece of work you did that we can look at.")
        return qs

    def challenge_email(self, ref, reminder=False):
        from .kits import REPLY_TO, SENDER
        from .team_mail import _address, _html
        app, row = self.store.get(ref), self.challenge_row(ref)
        if not app or not row or not app.get("email"):
            return None
        fr = app["lang"] == "fr"
        host = urllib.parse.urlsplit((links_of(app) or ["https://example.org"])[0]).hostname
        until = datetime.fromtimestamp(row["expires_at"], timezone.utc).strftime("%Y-%m-%d")
        ways = ([
            "Un fichier https://%s/.well-known/raye-verify.txt contenant le code" % host,
            "Un enregistrement DNS TXT sur _raye-verify.%s contenant le code" % host,
            "Le code dans le README de votre profil GitHub (dépôt portant votre nom) ou dans "
            "un gist public"] if fr else [
            "A file https://%s/.well-known/raye-verify.txt containing the code" % host,
            "A DNS TXT record on _raye-verify.%s containing the code" % host,
            "The code in your GitHub profile README (the repository named like you) or a "
            "public gist"])
        title = (("Rappel : " if reminder else "") + "Confirmez que votre candidature à la Raye "
                 "Team est bien la vôtre") if fr else (
            ("Reminder: " if reminder else "") + "Please confirm your Raye Team application is yours")
        hello = ("Bonjour %s," if fr else "Hello %s,") % app["discord"]
        blocks = [
            ("p", ("Pour étudier votre candidature, nous voudrions être sûrs que le travail que "
                   "vous avez indiqué est bien le vôtre. Rien d'autre n'est cherché sur vous.")
             if fr else ("To review your application we would like to be sure the work you listed "
                         "is yours. Nothing else is looked up about you.")),
            ("h", "Votre code à usage unique" if fr else "Your one-time code"),
            ("p", row["code"]),
            ("p", ("Mettez-le à l'un de ces endroits, puis attendez : nous le vérifions nous-mêmes. "
                   "Valable jusqu'au %s." if fr else "Put it in one of these places, then wait: we "
                   "check it ourselves. Valid until %s.") % until),
            ("li", ways),
            ("h", "Quelques questions" if fr else "A few questions"),
            ("li", self.questions(ref, fr)),
            ("p", ("Répondez à ce message avec vos réponses. Sans réponse ni code, une personne "
                   "de l'équipe lira votre candidature et décidera. Aucune décision n'est prise "
                   "automatiquement contre vous." if fr else "Reply to this message with your "
                   "answers. With no answer and no code, a person from the team reads your "
                   "application and decides. Nothing is decided against you automatically.")),
        ]
        form = "%s/api/team/verify?ref=%s&code=%s" % (SITE, ref, row["code"])
        blocks.insert(5, ("p", ("Vous pouvez aussi nous indiquer la page où vous l'avez mis et "
                                "lancer la vérification tout de suite : " if fr else
                                "You can also tell us the page where you put it and run the check "
                                "right away: ") + form))
        sign = "L'équipe Raye Linux" if fr else "The Raye Linux Team"
        msg = EmailMessage()
        msg["Subject"], msg["From"], msg["To"] = title, _address(SENDER), _address(app["email"])
        msg["Reply-To"] = REPLY_TO
        msg["Date"] = formatdate(localtime=False)
        msg["Message-ID"] = make_msgid(domain="rayelinux.com")
        msg["Auto-Submitted"] = "auto-generated"
        text = [hello, ""]
        for tag, body in blocks:
            if tag == "li":
                text += ["- " + x for x in body] + [""]
            elif tag == "h":
                text += [body, "-" * len(body)]
            else:
                text += [body, ""]
        msg.set_content("\n".join(text + [sign]) + "\n", cte="quoted-printable")
        msg.add_alternative(_html("fr" if fr else "en", title, hello, blocks, sign),
                            subtype="html", cte="quoted-printable")
        msg["Content-Language"] = "fr" if fr else "en"
        return msg

    def queue_challenge_mail(self, ref, reminder=False):
        """Queue the mail for the sender (kits.py's kit_mail); once per kind."""
        app = self.store.get(ref)
        if not app or not app.get("email"):
            return False
        key = ("challenge-reminder:" if reminder else "challenge:") + ref
        with closing(self._connect()) as conn, conn:
            return conn.execute("INSERT OR IGNORE INTO kit_mail (discord, key, how, at)"
                                " VALUES (?,?,?,?)", (app["discord"], key, "challenge",
                                                      self.clock())).rowcount > 0


# ---- measuring it on past applications (a COPY of site.db) -----------------------------------

def evaluate(db_path, now=None, clock=None):
    """How the offline checks (abuse signals, Raye history, text) line up with what humans
    decided, on decided applications of a copy of the database. Nothing is fetched and the
    copy is opened read-only. Returns counts and the two numbers that matter:

        flag_precision   of the applications the checks flag, the share a human declined;
        false_alarm      of the applications a human approved, the share the checks flag.

    Flagging only sends an application to a human, so false alarms cost time, not people;
    this is what to look at before any signal is allowed to matter more."""
    import sqlite3
    import time
    now = now or time.time()
    conn = sqlite3.connect("file:%s?mode=ro" % db_path, uri=True)
    conn.row_factory = sqlite3.Row
    apps = [dict(r) for r in conn.execute(
        "SELECT * FROM applications WHERE status IN ('approved', 'declined')")]
    everyone = [dict(r) for r in conn.execute("SELECT * FROM applications")]
    table = {"approved": [0, 0], "declined": [0, 0]}     # status -> [flagged, total]
    for a in apps:
        others = [o for o in everyone if o["id"] != a["id"]
                  and ((o.get("email") or "").lower() == (a.get("email") or "").lower()
                       or (o.get("github") and (o["github"] or "").lower() == (a.get("github") or "").lower())
                       or normal(o.get("why")) == normal(a.get("why")))]
        signals = (check_abuse(a, others) + check_internal(a, None, [], now) + check_text(a))
        row = table[a["status"]]
        row[1] += 1
        row[0] += any(s["level"] == "warn" for s in signals)
    flagged = table["approved"][0] + table["declined"][0]
    return {"applications": len(apps), "approved": table["approved"], "declined": table["declined"],
            "flag_precision": table["declined"][0] / flagged if flagged else None,
            "false_alarm": table["approved"][0] / table["approved"][1] if table["approved"][1] else None}


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(description="Measure the offline checks on a copy of site.db.")
    p.add_argument("db", help="a COPY of site.db (opened read-only)")
    out = evaluate(p.parse_args(argv).db)
    for k, v in out.items():
        print("%-16s %s" % (k, v))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
