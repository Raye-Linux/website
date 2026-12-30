"""Roles of the Raye Team and the onboarding kit of each role and level.

The catalog is what people read: Developer, Contributor, Moderator,
Translator, Tester, Other. It sits on top of the site roles (team.py) and
changes none of them: `site:other` without a specialty reads as Contributor,
with one (picked by the owner) as Other; the three beta roles read as Tester.

A kit is a Discord message (an embed with link buttons) and an email from
no-reply, with the handbook pages of THAT role and level. It goes out when
someone is accepted and each time they move up (probation, member, senior,
admin). Nothing goes out until `baseline` has run once: it records what
every current member already has, so existing members are not flooded.

    python3 -m raye_site.kits --db site.db announce          # dry run
    python3 -m raye_site.kits --db site.db announce --really-send
"""

import json
import logging
import re
from contextlib import closing
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from . import member_mail
from .team import STAFF_ROLES
from .team_mail import DISCORD, _address, _html

log = logging.getLogger(__name__)

SENDER = "Raye Linux Team <no-reply@rayelinux.com>"
REPLY_TO = "contact@rayelinux.com"
HANDBOOK = "https://github.com/Raye-Linux/handbook/blob/main/"
LEVELS = ("probation", "member", "senior", "admin")
SPECIALTIES = ("designer", "animator", "writer", "events", "support")
SPECIALTY_MAX, ABOUT_MAX = 60, 300
SITE_TO_CATALOG = {"developer": "developer", "translator": "translator", "moderator": "moderator",
                   "beta": "tester", "public-beta": "tester", "beta-dev": "tester",
                   "other": "contributor"}

CATALOG = {
    "developer": {
        "en": {"name": "Developer", "definition": (
            "Developers write code for Raye Linux: the desktop, the apps, the website and the "
            "tools. You work on the dev branch of the repositories, send pull requests, run the "
            "tests before you ask for a review, and take one task at a time. Everything is "
            "clean-room: you never copy code or settings from another distribution.")},
        "fr": {"name": "Développeur", "definition": (
            "Les développeurs écrivent du code pour Raye Linux : le bureau, les applications, le "
            "site et les outils. Vous travaillez sur la branche dev des dépôts, envoyez des pull "
            "requests, lancez les tests avant de demander une relecture et prenez une tâche à la "
            "fois. Tout est clean-room : on ne copie jamais le code ou les réglages d'une autre "
            "distribution.")}},
    "contributor": {
        "en": {"name": "Contributor", "definition": (
            "Contributors help without writing code: improving the docs, testing, sharing ideas "
            "and helping newcomers on Discord. It is the easiest way in and nothing technical is "
            "required. Your score grows with useful reports, good answers to newcomers and "
            "pages you fix. If you send a pull request on GitHub, open it against the dev branch.")},
        "fr": {"name": "Contributeur", "definition": (
            "Les contributeurs aident sans écrire de code : améliorer la documentation, tester, "
            "proposer des idées et aider les nouveaux sur Discord. C'est la porte d'entrée la "
            "plus simple et rien de technique n'est demandé. Votre score monte avec des "
            "rapports utiles, de bonnes réponses aux nouveaux et des pages corrigées. Si vous "
            "envoyez une pull request sur GitHub, ouvrez-la vers la branche dev.")}},
    "moderator": {
        "en": {"name": "Moderator", "definition": (
            "Moderators keep the Discord server safe and friendly. You answer reports, warn, "
            "time out, kick or ban with the RivenBot commands, and always give a reason. You "
            "start in probation with the Moderator (Probation) role: answer at least 3 member "
            "questions in #help/support and handle at least 1 support ticket, and you are promoted "
            "automatically to full Moderator. Every sanction is logged for staff review.")},
        "fr": {"name": "Modérateur", "definition": (
            "Les modérateurs gardent le serveur Discord sûr et agréable. Vous traitez les "
            "signalements, avertissez, mettez en sourdine, expulsez ou bannissez avec les "
            "commandes de RivenBot, toujours avec une raison. Vous commencez en probation avec "
            "le rôle Modérateur (Probation) : répondez à au moins 3 questions dans #help/support "
            "et traitez au moins 1 ticket pour passer automatiquement Modérateur complet. "
            "Chaque sanction est gardée dans un journal lu par le staff.")}},
    "translator": {
        "en": {"name": "Translator", "definition": (
            "Translators make Raye Linux, its apps and its site speak your language. Important: "
            "there is no single translation repo — each Raye-Linux repository (installer, settings, "
            "store, files, apps, theme) has its own `po/<lang>/` folder on the `dev` branch. If "
            "your language folder (e.g. `po/nl/`) does not exist yet, create it yourself from the "
            "`.pot` template or an existing `.po` file, keep every `msgid` intact, and open a PR "
            "against `dev`. A GitHub account is needed to send your work.")},
        "fr": {"name": "Traducteur", "definition": (
            "Les traducteurs font parler Raye Linux, ses applications et son site dans votre "
            "langue. Important : il n'y a pas de dépôt de traduction unique — chaque dépôt "
            "Raye-Linux (installer, settings, store, files, apps, theme) possède son propre "
            "dossier `po/<lang>/` sur la branche `dev`. Si le dossier de votre langue (ex. "
            "`po/nl/`) n'existe pas encore, créez-le vous-même à partir du fichier `.pot` ou "
            "d'un `.po` existant, gardez chaque `msgid` intact et ouvrez une PR vers `dev`. "
            "Un compte GitHub est nécessaire.")}},
    "tester": {
        "en": {"name": "Tester", "definition": (
            "Testers try Raye Linux before everyone else, on the private beta, the public beta "
            "or the Dev channel, and report what breaks with a clear description, the steps "
            "and the logs. A good report is worth as much as a fix: it says what you did, what "
            "you expected and what happened.")},
        "fr": {"name": "Testeur", "definition": (
            "Les testeurs essaient Raye Linux avant tout le monde, sur la bêta privée, la bêta "
            "publique ou le canal Dev, et signalent ce qui casse avec une description claire, "
            "les étapes et les journaux. Un bon rapport vaut un correctif : il dit ce que vous "
            "avez fait, ce que vous attendiez et ce qui s'est passé.")}},
    "other": {
        "en": {"name": "Other", "definition": (
            "Other is for the skills the team needs that are not code: design, animation and "
            "video, writing, events and community support. The owner picks your specialty, or "
            "writes it if it is something else, and the line on your card says what you do. "
            "You deliver your work through tasks, like everyone else.")},
        "fr": {"name": "Autre", "definition": (
            "Autre regroupe les compétences utiles à l'équipe qui ne sont pas du code : "
            "design, animation et vidéo, rédaction, événements et aide à la communauté. Le "
            "propriétaire choisit votre spécialité, ou l'écrit si c'est autre chose, et la "
            "ligne de votre fiche dit ce que vous faites. Vous rendez votre travail par des "
            "tâches, comme les autres.")}},
}

SPECIALTY_NAMES = {
    "designer": ("Designer", "Designer"), "animator": ("Animator / video", "Animation / vidéo"),
    "writer": ("Writer", "Rédacteur"), "events": ("Events", "Événements"),
    "support": ("Support", "Support")}

LEVEL_TEXT = {
    "probation": ("You are in probation with the Moderator (Probation) role: answer at least 3 "
                  "member questions in #help/support and handle at least 1 support ticket (with "
                  "no sanctions) to be promoted automatically to full Moderator.",
                  "Vous êtes en probation avec le rôle Modérateur (Probation) : répondez à au "
                  "moins 3 questions dans #help/support et traitez au moins 1 ticket (sans "
                  "sanction) pour passer automatiquement Modérateur complet."),
    "member": ("You are a member. Your Trust Score grows with your work; at 70 points and "
               "three days you become senior.",
               "Vous êtes membre. Votre Trust Score monte avec votre travail ; à 70 points et "
               "trois jours, vous devenez senior."),
    "senior": ("You are senior: the team trusts your work. Here is what changes and what "
               "is expected of you.",
               "Vous êtes senior : l'équipe fait confiance à votre travail. Voici ce qui change "
               "et ce qu'on attend de vous."),
    "admin": ("You are admin: you help run the team. Here is how we work at this level.",
              "Vous êtes admin : vous aidez à diriger l'équipe. Voici comment nous travaillons "
              "à ce niveau.")}

# role -> (english page, french page, button label en, fr)
_PAGES = {
    "developer": ("22-developer-guide.md", "22-guide-developpeur.md", "Developer guide",
                  "Guide développeur"),
    "contributor": ("24-tester-guide.md", "24-guide-testeur.md", "Testing and reporting",
                    "Tester et signaler"),
    "moderator": ("21-moderator-guide.md", "21-guide-moderateur.md", "Moderator guide",
                  "Guide modérateur"),
    "translator": ("23-translator-guide.md", "23-guide-traducteur.md", "Translator guide",
                   "Guide traducteur"),
    "tester": ("24-tester-guide.md", "24-guide-testeur.md", "Tester guide", "Guide testeur"),
    "other": ("25-designer-guide.md", "25-guide-designer.md", "Design, video, writing, events",
              "Design, vidéo, rédaction, événements"),
}
_SUPPORT = ("26-support-guide.md", "26-guide-support.md", "Support guide", "Guide support")
_RULES = ("20-team-rules.md", "20-regles-equipe.md", "Community rules", "Règles de la communauté")
_ROLES = ("28-team-roles.md", "28-roles-equipe.md", "Roles and levels", "Rôles et niveaux")
_SENIOR = ("27-senior-admin-guide.md", "27-guide-senior-admin.md", "Senior and admin guide",
           "Guide senior et admin")


def _link(page, lang):
    return (page[3] if lang == "fr" else page[2],
            HANDBOOK + ("fr/" + page[1] if lang == "fr" else "en/" + page[0]))


def kit_links(role, level, lang, specialty=None):
    """[(label, url)], at most five: the rules, the guide of the role, the
    senior guide from that level, the roles page, the Discord."""
    lang = "fr" if lang == "fr" else "en"
    page = _SUPPORT if role == "other" and specialty == "support" else _PAGES[role]
    out = [_link(_RULES, lang), _link(page, lang)]
    if level in ("senior", "admin"):
        out.append(_link(_SENIOR, lang))
    out.append(_link(_ROLES, lang))
    out.append(("Discord", DISCORD))
    return out[:5]


def catalog_roles(member):
    """The catalog roles of a member row, in a stable order."""
    held = set(member.get("roles") or [])
    found = []
    for site, key in SITE_TO_CATALOG.items():
        if "site:" + site not in held:
            continue
        if site == "other" and member.get("specialty"):
            key = "other"
        if key not in found:
            found.append(key)
    return sorted(found, key=list(CATALOG).index)


def role_name(role, lang, specialty=None):
    name = CATALOG[role]["fr" if lang == "fr" else "en"]["name"]
    if role == "other" and specialty:
        pair = SPECIALTY_NAMES.get(specialty)
        name += " (%s)" % (pair[1 if lang == "fr" else 0] if pair else specialty)
    return name


def _texts(role, level, name, lang, specialty=None):
    lang = "fr" if lang == "fr" else "en"
    info = CATALOG[role][lang]
    title = ("Votre kit Raye Team : %s" if lang == "fr" else "Your Raye Team kit: %s") % \
        role_name(role, lang, specialty)
    hello = ("Bonjour %s," if lang == "fr" else "Hello %s,") % name
    return lang, title, hello, info["definition"], LEVEL_TEXT[level][lang == "fr"]


def dm_message(role, level, name, lang, specialty=None):
    lang, title, _, definition, level_text = _texts(role, level, name, lang, specialty)
    embed = {"title": title[:256], "color": 0x7B3CFF,
             "description": (definition + "\n\n" + level_text)[:4000],
             "footer": {"text": "Raye Linux Team"}}
    buttons = [{"type": 2, "style": 5, "label": label[:80], "url": url}
               for label, url in kit_links(role, level, lang, specialty)]
    return {"embeds": [embed], "components": [{"type": 1, "components": buttons}]}


def email_message(role, level, member, sender=SENDER):
    lang, title, hello, definition, level_text = _texts(
        role, level, member["discord"], member.get("lang"), member.get("specialty"))
    links = kit_links(role, level, lang, member.get("specialty"))
    fr = lang == "fr"
    blocks = [("p", "Voici tout ce qu'il faut pour bien commencer." if fr
               else "Here is everything you need to get started."),
              ("p", definition), ("p", level_text),
              ("h", "Vos liens" if fr else "Your links"),
              ("li", ["%s : %s" % (label, url) for label, url in links]),
              ("p", "Pour toute question, écrivez sur Discord. Ce message est automatique." if fr
               else "Questions: write on Discord. This message is automatic.")]
    sign = "L'équipe Raye Linux" if fr else "The Raye Linux Team"
    msg = EmailMessage()
    msg["Subject"] = title
    msg["From"] = _address(sender)
    msg["To"] = _address(member["email"])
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
    text.append(sign)
    msg.set_content("\n".join(text) + "\n", cte="quoted-printable")
    msg.add_alternative(_html(lang, title, hello, blocks, sign), subtype="html",
                        cte="quoted-printable")
    msg["Content-Language"] = lang
    return msg


SCHEMA = """
CREATE TABLE IF NOT EXISTS kits_sent (
    discord TEXT NOT NULL, key TEXT NOT NULL, how TEXT NOT NULL, at REAL NOT NULL,
    PRIMARY KEY (discord, key)
);
CREATE TABLE IF NOT EXISTS kit_mail (
    id INTEGER PRIMARY KEY AUTOINCREMENT, discord TEXT NOT NULL, key TEXT NOT NULL,
    how TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'pending'
        CHECK (state IN ('pending', 'sent', 'dropped')),
    tries INTEGER NOT NULL DEFAULT 0, next_at REAL NOT NULL DEFAULT 0, error TEXT,
    at REAL NOT NULL, sent_at REAL, UNIQUE (discord, key)
);
CREATE TABLE IF NOT EXISTS team_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""
PROFILE_COLUMNS = (("specialty", "TEXT"), ("about", "TEXT"), ("specialty_by", "TEXT"),
                   ("specialty_reason", "TEXT"))
AI_MIN_CONFIDENCE = 0.75
SPECIALTY_PROMPT = (
    "Pick the specialty of a Raye Linux team member whose role is Other (not code). One of: "
    "designer, animator, writer, events, support. Use only the text below: their application "
    "and what they did. Reply with JSON only: {\"specialty\": ..., \"confidence\": 0 to 1, "
    "\"reason\": one short sentence naming the evidence}. If the text does not show it, give a "
    "low confidence.\n\n")
_SAFE = re.compile(r"^[^<>&\x00-\x1f]*$")


class Kits:
    def __init__(self, team):
        self.team = team
        self.clock = team.clock

    def _connect(self):
        return self.team._connect()

    def init(self):
        with closing(self._connect()) as conn:
            conn.executescript(SCHEMA)
            have = {r[1] for r in conn.execute("PRAGMA table_info(members)")}
            for name, kind in PROFILE_COLUMNS:
                if name not in have:
                    try:
                        conn.execute("ALTER TABLE members ADD COLUMN %s %s" % (name, kind))
                    except Exception as exc:     # the site and the worker started together
                        if "duplicate column" not in str(exc):
                            raise
            conn.commit()

    # the profile of the member card

    def set_profile(self, discord, specialty, about, by):
        """Specialty (only for 'other') and the 'what they do' line. Owner's call."""
        specialty, about = (specialty or "").strip(), (about or "").strip()
        if len(specialty) > SPECIALTY_MAX or len(about) > ABOUT_MAX or not (
                _SAFE.match(specialty) and _SAFE.match(about)):
            raise ValueError("profile")
        with closing(self._connect()) as conn, conn:
            row = conn.execute("SELECT roles FROM members WHERE discord = ? AND status = 'active'",
                               (discord,)).fetchone()
            if row is None:
                return False
            if specialty and "site:other" not in json.loads(row["roles"]):
                raise ValueError("specialty")
            conn.execute("UPDATE members SET specialty = ?, about = ?, specialty_by = ?,"
                         " specialty_reason = NULL WHERE discord = ?",
                         (specialty or None, about or None, "owner" if specialty else None,
                          discord))
            self.team._event(conn, discord, 0, "profile edited: %s / %s" % (
                specialty or "-", about[:60] or "-"), by)
        return True

    # the specialty, chosen by the AI from the application and the member's activity

    def needs_specialty(self):
        """Members with the Other role and no specialty yet: a human is needed."""
        with closing(self._connect()) as conn:
            rows = conn.execute("SELECT discord, roles FROM members WHERE status = 'active' AND"
                                " specialty IS NULL").fetchall()
        return [r["discord"] for r in rows if "site:other" in json.loads(r["roles"])]

    def suggest_specialty(self, discord, ai):
        """Ask the AI for the specialty of a member. It is set (with its reason, marked as
        the AI's) only when the AI is sure, the answer is one of the known specialties, and the
        owner has not chosen one. Otherwise nothing changes and the member stays in
        needs_specialty() for a human. Returns the specialty set, or None."""
        m = self.team.member(discord)
        if not m or m["status"] != "active" or "site:other" not in m["roles"] \
                or m.get("specialty_by") == "owner":
            return None
        app = self.team.store.get(self.team.last_application(discord)) or {}
        facts = ["Application: " + " ".join(str(app.get(k) or "") for k in ("skills", "why", "links"))[:1500]]
        facts += ["Activity: " + e["reason"] for e in m["events"][:15]]
        try:
            answer = json.loads(ai(SPECIALTY_PROMPT + "\n".join(facts)))
            specialty, conf = answer["specialty"], float(answer["confidence"])
            reason = str(answer.get("reason") or "")[:200]
        except (TypeError, ValueError, KeyError):
            return None
        if specialty not in SPECIALTIES or conf < AI_MIN_CONFIDENCE or not _SAFE.match(reason):
            return None
        with closing(self._connect()) as conn, conn:
            conn.execute("UPDATE members SET specialty = ?, specialty_by = 'ai', specialty_reason = ?"
                         " WHERE discord = ? AND specialty_by IS NOT 'owner'",
                         (specialty, reason, discord))
            self.team._event(conn, discord, 0, "specialty %s chosen by the AI: %s" % (specialty, reason),
                             "kits")
        return specialty

    # levels and kits

    def level_name(self, discord):
        m = self.team.member(discord)
        return self._level(m) if m else None

    def _level(self, m):
        if "site:admin" in m["roles"]:
            return "admin"
        if m["probation"]:
            return "probation"
        if self.team.level(dict(m, level3=0)) >= 2:
            return "senior"
        return "member"

    def role_level(self, m, role):
        """The level in one role: only a staff role has a probation, the others
        keep theirs when someone becomes a moderator."""
        return self._level(m if role in STAFF_ROLES else dict(m, probation=0))

    def _setting(self, conn, key):
        row = conn.execute("SELECT value FROM team_settings WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def _wanted(self):
        with closing(self._connect()) as conn:
            names = [r[0] for r in conn.execute(
                "SELECT discord FROM members WHERE status = 'active'")]
        for name in names:
            m = self.team.member(name)
            if m:
                yield m, ["%s:%s" % (r, self.role_level(m, r)) for r in catalog_roles(m)]

    def baseline(self):
        """Record what every active member already has: no kit goes out for it."""
        n = 0
        wanted = list(self._wanted())
        with closing(self._connect()) as conn, conn:
            for m, keys in wanted:
                for key in keys:
                    n += conn.execute("INSERT OR IGNORE INTO kits_sent VALUES (?,?,?,?)",
                                      (m["discord"], key, "baseline", self.clock())).rowcount
            conn.execute("INSERT OR REPLACE INTO team_settings VALUES ('kits_baseline', ?)",
                         (str(self.clock()),))
        return n

    def sync(self, how="promotion"):
        """Queue the kit of every (role, level) a member reached and was not sent
        yet, never one below what they had in that role: one kit per member and
        run (the first role), the rest are marked.
        Returns how many kits were queued; 0 before the baseline."""
        with closing(self._connect()) as conn:
            if self._setting(conn, "kits_baseline") is None:
                return 0
        wanted = list(self._wanted())
        queued = 0
        with closing(self._connect()) as conn, conn:
            for m, keys in wanted:
                had = {}                        # role: the highest level already sent
                for (key,) in conn.execute("SELECT key FROM kits_sent WHERE discord = ?", (m["discord"],)):
                    role, _, level = key.partition(":")
                    if level in LEVELS:
                        had[role] = max(had.get(role, -1), LEVELS.index(level))
                fresh = [k for k in keys if LEVELS.index(k.partition(":")[2]) > had.get(k.partition(":")[0], -1)]
                if not fresh:
                    continue
                for i, key in enumerate(fresh):
                    conn.execute("INSERT INTO kits_sent VALUES (?,?,?,?)",
                                 (m["discord"], key, how if i == 0 else "merged", self.clock()))
                key = fresh[0]
                self.team._queue(conn, m["discord"], "notice", "kit:" + key, "add")
                if m.get("email"):
                    conn.execute("INSERT OR IGNORE INTO kit_mail (discord, key, how, at)"
                                 " VALUES (?,?,?,?)", (m["discord"], key, how, self.clock()))
                self.team._event(conn, m["discord"], 0, "onboarding kit " + key, "kits")
                queued += 1
        return queued

    def notice(self, value, discord):
        """The Discord message of a 'kit:<role>:<level>' notice, or None."""
        parts = value.split(":")
        m = self.team.member(discord)
        if len(parts) != 3 or parts[1] not in CATALOG or parts[2] not in LEVELS or not m \
                or m["status"] != "active":
            return None
        return dm_message(parts[1], parts[2], discord, m["lang"], m.get("specialty"))

    # the one-time mail to the members already there

    def _announce_rows(self):
        with closing(self._connect()) as conn:
            names = [r[0] for r in conn.execute(
                "SELECT discord FROM members WHERE status = 'active' AND email IS NOT NULL"
                " AND email <> '' ORDER BY joined_at")]
            done = {r[0] for r in conn.execute(
                "SELECT discord FROM kit_mail WHERE key = 'announce'")}
        for name in names:
            m = None if name in done else self.team.member(name)
            roles = catalog_roles(m) if m else []
            if roles:
                yield m, roles[0], self.role_level(m, roles[0])

    def announce_existing(self, send=False):
        """[{discord, to, from, subject, text}] for every active member with an
        address not mailed yet. send=True queues the mails (once per member)."""
        out = []
        for m, role, level in list(self._announce_rows()):
            msg = email_message(role, level, m)
            out.append({"discord": m["discord"], "to": m["email"], "from": msg["From"],
                        "subject": msg["Subject"], "role": role, "level": level,
                        "text": msg.get_body(("plain",)).get_content()})
            if send:
                with closing(self._connect()) as conn, conn:
                    conn.execute("INSERT OR IGNORE INTO kit_mail (discord, key, how, at)"
                                 " VALUES (?,?,?,?)", (m["discord"], "announce", "announce",
                                                       self.clock()))
        return out

    # the sending worker (team_mail.Sender calls this)

    def mail_due(self, limit=20):
        with closing(self._connect()) as conn:
            return [dict(r) for r in conn.execute(
                "SELECT * FROM kit_mail WHERE state = 'pending' AND next_at <= ? ORDER BY id"
                " LIMIT ?", (self.clock(), limit))]

    def build(self, job, sender=SENDER):
        """The EmailMessage of a queued kit mail, or None when the member is gone."""
        if job["key"].startswith("challenge"):      # an applicant's ownership challenge (verify.py)
            from .verify import Verifier
            kind, _, ref = job["key"].partition(":")
            return Verifier(self.team.store, self.clock).challenge_email(
                ref, reminder=kind == "challenge-reminder")
        m = self.team.member(job["discord"])
        if not m or m["status"] != "active" or not m.get("email"):
            return None
        if member_mail.is_page_mail(job["key"]):     # a new task or a Trust Score change
            return member_mail.build(self.team, job["key"], m, sender)
        if job["key"].startswith("notify:"):         # panel staff: something needs a human
            from .notify import email_message as notify_message
            return notify_message(job["key"], m, sender)
        if job["key"] == "announce":
            roles = catalog_roles(m)
            return email_message(roles[0], self.role_level(m, roles[0]), m, sender) if roles else None
        role, _, level = job["key"].partition(":")
        if role not in CATALOG or level not in LEVELS:
            return None
        return email_message(role, level, m, sender)

    def mail_result(self, job_id, ok, error=None, final=False):
        with closing(self._connect()) as conn, conn:
            if ok or final:
                conn.execute("UPDATE kit_mail SET state = ?, sent_at = ?, error = ? WHERE id = ?",
                             ("sent" if ok else "dropped", self.clock(), (error or "")[:200],
                              job_id))
                return
            tries = (conn.execute("SELECT tries FROM kit_mail WHERE id = ?",
                                  (job_id,)).fetchone() or [0])[0] + 1
            conn.execute("UPDATE kit_mail SET tries = ?, next_at = ?, error = ?, state = ?"
                         " WHERE id = ?", (tries, self.clock() + min(3600, 60 * 2 ** tries),
                                           (error or "")[:200],
                                           "dropped" if tries >= 12 else "pending", job_id))


def main(argv=None):
    import argparse
    from .applications import Store
    from .team import Team
    p = argparse.ArgumentParser(description="Onboarding kits of the Raye Team.")
    p.add_argument("--db", default="/var/lib/raye-site/site.db")
    p.add_argument("command", choices=("baseline", "sync", "announce"))
    p.add_argument("--really-send", action="store_true",
                   help="announce: queue the mails for real (default is a dry run)")
    args = p.parse_args(argv)
    team = Team(Store(args.db))
    team.init()
    k = Kits(team)
    k.init()
    if args.command == "baseline":
        print("baseline: %d kits recorded, nothing sent" % k.baseline())
    elif args.command == "sync":
        print("sync: %d kits queued" % k.sync("promotion"))
    else:
        rows = k.announce_existing(send=args.really_send)
        for r in rows:
            print("=" * 72)
            print("To: %s <%s>\nFrom: %s\nSubject: %s\nRole: %s, level: %s\n" % (
                r["discord"], r["to"], r["from"], r["subject"], r["role"], r["level"]))
            print(r["text"])
        print("=" * 72)
        print("%s %d mails%s" % ("QUEUED" if args.really_send else "DRY RUN:", len(rows),
                                 "" if args.really_send else " (nothing queued; add --really-send)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
