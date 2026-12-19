"""Mails to people who apply to the Raye Team: received, accepted (the
whole onboarding, so nobody writes it by hand), declined, and the one-time
note to people already in the team.
English, or French when the application was sent from a French page.
Sent from contact@rayelinux.com through the same SMTP account as the site;
mailcow lets that account send as contact@ (sender ACL)."""

import html
import logging
import smtplib
import threading
import time
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from .applications import ROLE_NAMES
from .emails import _address
from .mailer import load_smtp_settings, send

log = logging.getLogger(__name__)

TEAM_SENDER = "Raye Linux Team <contact@rayelinux.com>"
REPLY_TO = "contact@rayelinux.com"
DISCORD = "https://discord.gg/rayelinux"
GITHUB = "https://github.com/Raye-Linux"
PANEL = "https://www.rayelinux.com/api/staff/panel"

ROLE_FR = {"beta": "Testeur bêta (bêta privée)", "public-beta": "Testeur de la bêta publique",
           "beta-dev": "Testeur bêta Dev", "moderator": "Modérateur Discord",
           "translator": "Traducteur", "developer": "Développeur",
           "other": "Design ou autre", "team": "Raye Team", "admin": "Admin"}

T = {
    "en": {
        "hello": "Hello {name},",
        "sign": "The Raye Linux Team",
        "received_subject": "We got your application to the Raye Team",
        "received": [
            "Thanks for applying as {role}. Your application is in, reference {ref}.",
            "Someone from the Raye Team reads every application. You'll get an email when it "
            "is decided, usually within a few days.",
            "Nothing to do in the meantime. To withdraw it or have it deleted, just reply to "
            "this email with the reference.",
        ],
        "declined_subject": "Your application to the Raye Team",
        "declined": [
            "Thanks for applying as {role} (reference {ref}). We read it carefully, and we're "
            "not taking it further this time.",
            "It isn't a judgment of you: we often have more people than places for a role. You "
            "can apply again later, and you're always welcome on the Discord server.",
            "Your application will be deleted in 30 days, as the privacy policy says.",
        ],
        "accepted_subject": "Welcome to the Raye Team",
        "accepted": [
            "Good news: your application as {role} is accepted. Welcome to the Raye Team!",
            "Here is how it works, so you know what to expect.",
        ],
        "how_title": "Your access opens step by step",
        "how": [
            "Every member has a Trust Score from 0 to 100. Yours starts at {score}, from your "
            "application (what you've done before, the links you gave, how clear it was).",
            "It goes up as you help: pull requests that get merged, builds and tests that pass, "
            "useful bug reports and tests, being there regularly. Each pull request is checked "
            "automatically (build, tests and a security review) before a human looks at it.",
            "Level 0, now: your role on Discord{role_note}.",
            "Level 1: a safe copy of the repositories to try things. What you push there "
            "never reaches Raye Linux itself.",
            "Level 2, from a score of 70 and at least 3 days in the team: write access to the "
            "Raye Linux repositories on branches, through pull requests. The main branch is "
            "protected: everything goes through review and green tests.",
            "Level 3: access to the project's servers. It is always opened by hand, by the "
            "project's owner, never automatically.",
            "A pull request that hides a secret, a backdoor, a download-and-run script or a "
            "mass deletion freezes the score and alerts the team.",
        ],
        "moderator": "You start in probation: you can read the staff channels and your "
                     "moderation actions are seen by a confirmed moderator. When your score "
                     "is high enough, you get the full Moderator role and the staff panel, "
                     "where you sign in with your Raye account.",
        "next_title": "What to do now",
        "next": [
            "Join the Discord server if you're not there yet: {discord}",
            "Read the code and open your first pull request: {github}",
            "Questions? Reply to this email or ask in the team channels.",
        ],
        "system_subject": "The Raye Team has a new way to grow access",
        "system": [
            "You're already part of the Raye Team, thank you! We've set up a system so access "
            "grows fairly and safely, and nothing you have today is taken away.",
            "Your access today: {access}. Your Trust Score: {score} (level {level}).",
        ],
        "account_required_subject": "Action required: link or create your Raye Account",
        "account_required": [
            "A Raye Account is now required for all Raye Team members. This protects the team "
            "against ban evasion, keeps your badges synced automatically, and lets your Trust "
            "Score reflect your real Raye Linux usage (no trackers, only standard account sync).",
            "Please complete this within {days} days (by {deadline}).",
            "Use your personal link below to either connect an existing Raye Account (even if "
            "it uses a different email address — your team email will be updated automatically) "
            "or create a new Raye Account:",
            "{link_url}",
            "If you don't have a Raye Account yet, you will also receive a direct invitation "
            "email from bonjour@rayelinux.com. Questions? Reply to this email or ask on Discord.",
        ],
    },
    "fr": {
        "hello": "Bonjour {name},",
        "sign": "La Raye Team",
        "received_subject": "Nous avons reçu votre candidature à la Raye Team",
        "received": [
            "Merci d'avoir postulé comme {role}. Votre candidature est bien arrivée, "
            "référence {ref}.",
            "Quelqu'un de la Raye Team lit chaque candidature. Vous recevrez un courriel une "
            "fois la décision prise, en général en quelques jours.",
            "Rien à faire d'ici là. Pour la retirer ou la faire effacer, répondez simplement à "
            "ce courriel avec la référence.",
        ],
        "declined_subject": "Votre candidature à la Raye Team",
        "declined": [
            "Merci d'avoir postulé comme {role} (référence {ref}). Nous l'avons lue avec "
            "attention, et nous ne la retenons pas cette fois.",
            "Ce n'est pas un jugement sur vous : il y a souvent plus de monde que de places "
            "pour un rôle. Vous pouvez postuler de nouveau plus tard, et vous êtes toujours "
            "le bienvenu sur le serveur Discord.",
            "Votre candidature sera effacée dans 30 jours, comme le dit la politique de "
            "confidentialité.",
        ],
        "accepted_subject": "Bienvenue dans la Raye Team",
        "accepted": [
            "Bonne nouvelle : votre candidature comme {role} est acceptée. Bienvenue dans la "
            "Raye Team !",
            "Voici comment ça fonctionne, pour savoir à quoi vous attendre.",
        ],
        "how_title": "Vos accès s'ouvrent petit à petit",
        "how": [
            "Chaque membre a un score de confiance de 0 à 100. Le vôtre commence à {score}, "
            "selon votre candidature (ce que vous avez déjà fait, les liens donnés, la clarté "
            "de vos réponses).",
            "Il monte quand vous aidez : pull requests acceptées, compilations et tests qui "
            "passent, rapports de bugs et tests utiles, présence régulière. Chaque pull request "
            "est vérifiée automatiquement (compilation, tests et revue de sécurité) avant qu'un "
            "humain la regarde.",
            "Niveau 0, maintenant : votre rôle sur Discord{role_note}.",
            "Niveau 1 : une copie sans danger des dépôts pour essayer. Ce que vous y poussez "
            "n'arrive jamais dans Raye Linux.",
            "Niveau 2, à partir d'un score de 70 et d'au moins 3 jours dans l'équipe : l'accès "
            "en écriture aux dépôts de Raye Linux sur des branches, par pull requests. La "
            "branche principale est protégée : tout passe par une revue et des tests verts.",
            "Niveau 3 : l'accès aux serveurs du projet. Il est toujours ouvert à la main, par "
            "le propriétaire du projet, jamais automatiquement.",
            "Une pull request qui cache un secret, une porte dérobée, un script qui télécharge "
            "et exécute ou une suppression massive gèle le score et alerte l'équipe.",
        ],
        "moderator": "Vous commencez en probation : vous lisez les salons du staff et vos "
                     "actions de modération sont vues par un modérateur confirmé. Quand votre "
                     "score est assez haut, vous recevez le rôle Moderator complet et le panneau du "
                     "staff, où vous entrez avec votre compte Raye.",
        "next_title": "Et maintenant",
        "next": [
            "Rejoignez le serveur Discord si ce n'est pas déjà fait : {discord}",
            "Lisez le code et ouvrez votre première pull request : {github}",
            "Une question ? Répondez à ce courriel ou demandez dans les salons de l'équipe.",
        ],
        "system_subject": "La Raye Team a une nouvelle façon d'ouvrir les accès",
        "system": [
            "Vous faites déjà partie de la Raye Team, merci ! Nous avons mis en place un système "
            "pour que les accès s'ouvrent de façon juste et sûre, et rien de ce que vous avez "
            "aujourd'hui ne vous est retiré.",
            "Vos accès aujourd'hui : {access}. Votre score de confiance : {score} (niveau {level}).",
        ],
        "account_required_subject": "Action requise : liez ou créez votre compte Raye",
        "account_required": [
            "Un compte Raye est désormais obligatoire pour tous les membres de la Raye Team. "
            "Cela protège l'équipe contre le contournement des bannissements, synchronise "
            "automatiquement vos badges et permet à votre Trust Score de prendre en compte "
            "votre utilisation réelle de Raye Linux (sans aucun traceur, uniquement via les "
            "requêtes normales du serveur).",
            "Merci de compléter cette étape dans un délai de {days} jours (avant le {deadline}).",
            "Utilisez votre lien personnel ci-dessous pour connecter un compte Raye existant "
            "(même s'il utilise une autre adresse courriel — votre courriel d'équipe sera mis à "
            "jour automatiquement) ou pour créer un nouveau compte Raye :",
            "{link_url}",
            "Si vous n'avez pas encore de compte Raye, vous recevrez aussi un courriel "
            "d'invitation direct de bonjour@rayelinux.com. Une question ? Répondez à ce courriel "
            "ou demandez sur Discord.",
        ],
    },
}


def _blocks(t, kind, values):
    """[(tag, body)]: 'p' a paragraph, 'h' a title, 'li' a list."""
    out = [("p", s.format(**values)) for s in t[kind]]
    if kind in ("accepted", "system"):
        how = t["how"] if kind == "accepted" else t["how"][1:]
        out.append(("h", t["how_title"]))
        out.append(("li", [s.format(**values) for s in how]))
        if values["role_id"] == "moderator" and kind == "accepted":
            out.append(("p", t["moderator"]))
        out.append(("h", t["next_title"]))
        out.append(("li", [s.format(**values) for s in t["next"]]))
    return out


ACCESS = {"en": {"discord": "Discord role", "badge": "Raye account badge", "site": "team role"},
          "fr": {"discord": "rôle Discord", "badge": "badge du compte Raye", "site": "rôle"}}


def access_text(roles, lang):
    """['discord:beta_tester', ...] in words, for a mail or a message."""
    words = []
    for r in roles:
        kind, _, value = r.partition(":")
        if kind in ("discord", "badge"):
            words.append("%s %s" % (ACCESS[lang][kind], value.replace("_", " ").title()))
    return ", ".join(words) or {"en": "none yet", "fr": "aucun pour l'instant"}[lang]


def build(kind, app, sender=TEAM_SENDER, score=None, member=None, site_url="https://www.rayelinux.com",
          secret=None, days=None):
    """The EmailMessage for one application (a row of applications)."""
    lang = "fr" if app.get("lang") == "fr" else "en"
    t = T[lang]
    role = (ROLE_FR if lang == "fr" else ROLE_NAMES).get(app.get("role", ""), app.get("role", ""))
    if app.get("role") == "moderator":
        note = {"en": " (in probation, see below)", "fr": " (en probation, voir plus bas)"}
    else:
        note = {"en": " is being given", "fr": " est en cours d'attribution"}
    due_at = (member or {}).get("account_due_at")
    days_num = int(days) if days is not None else 7
    deadline_ts = due_at if due_at else (time.time() + days_num * 86400)
    deadline = time.strftime("%Y-%m-%d", time.gmtime(deadline_ts))
    link_url = (site_url.rstrip("/") + "/api/team/link-account?t=" + secret) if secret else (
        site_url.rstrip("/") + "/en/join/")
    values = {"name": app["discord"], "role": role, "ref": app.get("id", ""), "role_id": app.get("role", ""),
              "score": "—" if score is None else score, "discord": DISCORD, "github": GITHUB,
              "panel": PANEL, "role_note": note[lang],
              "access": access_text((member or {}).get("roles", []), lang),
              "level": (member or {}).get("level", 0),
              "days": days_num, "deadline": deadline, "link_url": link_url}
    blocks = _blocks(t, kind, values)
    subject, hello = t[kind + "_subject"], t["hello"].format(**values)
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = _address(sender)
    msg["To"] = _address(app["email"])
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
    text.append(t["sign"])
    msg.set_content("\n".join(text) + "\n", cte="quoted-printable")
    msg.add_alternative(_html(lang, subject, hello, blocks, t["sign"]), subtype="html",
                        cte="quoted-printable")
    msg["Content-Language"] = lang      # after the body: set_content drops Content-* headers
    return msg


def _html(lang, subject, hello, blocks, sign):
    font = "font-family:'Segoe UI',system-ui,-apple-system,Roboto,Helvetica,Arial,sans-serif;"
    parts = []
    for tag, body in blocks:
        if tag == "h":
            parts.append(f'<h2 style="margin:24px 0 8px;font-size:17px;">{html.escape(body)}</h2>')
        elif tag == "li":
            items = "".join(f'<li style="margin:0 0 8px;">{html.escape(x)}</li>' for x in body)
            parts.append(f'<ul style="margin:0 0 12px;padding-left:20px;">{items}</ul>')
        elif tag == "a":
            label, url = body
            parts.append(f'<p style="margin:0 0 16px;"><a href="{html.escape(url, quote=True)}" style="display:inline-block;'
                         f'background:#6A2FE6;color:#FFFFFF;text-decoration:none;padding:10px 18px;border-radius:8px;'
                         f'font-weight:600;">{html.escape(label)}</a></p>')
        elif tag == "small":
            parts.append(f'<p style="margin:0 0 12px;font-size:13px;color:#6B6874;">{html.escape(body)}</p>')
        else:
            parts.append(f'<p style="margin:0 0 12px;">{html.escape(body)}</p>')
    return f"""<!DOCTYPE html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<meta name="color-scheme" content="light only"><title>{html.escape(subject)}</title></head>
<body style="margin:0;padding:24px 12px;background:#F5F4F7;">
<div style="max-width:560px;margin:0 auto;background:#FFFFFF;border:1px solid #E2E1E6;border-radius:12px;padding:28px 32px;{font}color:#17151C;font-size:16px;line-height:1.55;">
<div style="font-size:13px;letter-spacing:2px;font-weight:700;color:#6A2FE6;margin-bottom:16px;">RAYE LINUX</div>
<p style="margin:0 0 12px;">{html.escape(hello)}</p>
{''.join(parts)}
<p style="margin:20px 0 0;">{html.escape(sign)}</p>
</div></body></html>
"""


GITHUB_ASK = ("Hi {name}! Raye developers now work on GitHub first. Please reply to this message "
              "with your GitHub username (for example: octocat) so we can give you access. "
              "No account yet? Create one at https://github.com/signup and reply when it's done.")
GITHUB_DEADLINE = (" Developers and translators: if we don't have your GitHub username within 48 hours, "
                   "your role is removed and you will need to apply again.")
GITHUB_UNRANKED = ("We didn't get your GitHub username within 48 hours, so your Raye Team role was "
                   "removed. You can apply again any time: https://rayelinux.com/en/join/")


def needs_github(member):
    """Developers and translators must give their GitHub account in 48 hours."""
    roles = set(member["roles"])
    return bool({"site:developer", "site:translator"} & roles) and "site:team" not in roles


def github_ask_text(member):
    return GITHUB_ASK.format(name=member["discord"]) + (GITHUB_DEADLINE if needs_github(member) else "")


GITHUB_THANKS = "Thanks! Your GitHub account {login} is saved in your Raye Team record."
GITHUB_AGAIN = ("I couldn't read a GitHub username in that. Please reply with just your username, "
                "for example: octocat")


def dm_text(member):
    """The short Discord message of the announcement, in English."""
    return ("Hi {name}! The Raye Team now has a Trust Score system. Your access today: {access}. "
            "Your score: {score} (level {level}). Nothing you have is taken away. Your score "
            "grows with merged pull requests, green builds and useful tests and reports; at 70 "
            "and after 3 days you get write access to the repositories through pull requests. "
            "Every pull request is checked automatically. The details are in the email we sent "
            "you. Questions: ask in the team channels.").format(
        name=member["discord"], access=access_text(member["roles"], "en"),
        score=member["score"], level=member["level"])


def account_required_dm(member, link_url, days=7):
    """Short Discord DM for existing members without a linked Raye Account or email."""
    lang = "fr" if (member or {}).get("lang") == "fr" else "en"
    days_num = int(days)
    if lang == "fr":
        return (
            "Bonjour {name} ! Un compte Raye est désormais obligatoire pour tous les membres de la "
            "Raye Team (délai de {days} jours). Utilisez votre lien personnel pour lier un compte Raye "
            "existant (même avec une autre adresse courriel) ou en créer un nouveau : {url}"
        ).format(name=member["discord"], days=days_num, url=link_url)
    return (
        "Hi {name}! A Raye Account is now required for all Raye Team members ({days}-day deadline). "
        "Use your personal link to connect an existing Raye Account (even with a different email) "
        "or create a new one: {url}"
    ).format(name=member["discord"], days=days_num, url=link_url)


class Sender:
    """Works through app_mail; a mail that cannot leave is retried."""

    def __init__(self, team, store, config):
        self.team, self.store, self.config = team, store, config
        self.sender = getattr(config, "team_sender", None) or TEAM_SENDER
        self._lock = threading.Lock()
        from .kits import Kits          # late: kits.py reads this module
        self.kits = Kits(team)
        self.kits.init()

    def process_once(self):
        out = {"sent": 0, "retry": 0, "dropped": 0}
        if not self._lock.acquire(blocking=False):
            return out
        try:
            jobs = self.team.mail_due()
            settings = load_smtp_settings(self.config.smtp_env_paths) if jobs else None
            for job in jobs:
                app = self.store.get(job["app_id"])
                if app is None and str(job["app_id"]).startswith("member:"):
                    discord_name = str(job["app_id"])[len("member:"):]
                    m = self.team.member(discord_name)
                    if m and m.get("email"):
                        app = {"id": job["app_id"], "discord": m["discord"], "email": m["email"],
                               "lang": m.get("lang") or "en", "role": "other"}
                if app is None or not app.get("email"):
                    self.team.mail_result(job["id"], False, "no address", final=True)
                    out["dropped"] += 1
                    continue
                if settings is None:
                    self.team.mail_result(job["id"], False, "no credentials")
                    out["retry"] += 1
                    continue
                member = self.team.member(app["discord"]) or {}
                try:
                    msg = build(job["kind"], app, self.sender, member.get("score"), member,
                                site_url=getattr(self.config, "site_url", "https://www.rayelinux.com"),
                                secret=job.get("secret"))
                    send(settings, msg, app["email"], self.config.smtp_tls_name,
                         self.config.smtp_cafile)
                except smtplib.SMTPRecipientsRefused as exc:
                    hard = all(c >= 500 for c, _ in exc.recipients.values())
                    self.team.mail_result(job["id"], False, "refused", final=hard)
                    out["dropped" if hard else "retry"] += 1
                except (smtplib.SMTPException, OSError, ValueError) as exc:
                    self.team.mail_result(job["id"], False, type(exc).__name__)
                    out["retry"] += 1
                else:
                    self.team.mail_result(job["id"], True)
                    log.info("team mail #%d sent (%s)", job["id"], job["kind"])
                    out["sent"] += 1
            self._process_kits(out)
        finally:
            self._lock.release()
        return out

    def _process_kits(self, out):
        """The onboarding kit mails (kits.py), from no-reply."""
        jobs = self.kits.mail_due()
        settings = load_smtp_settings(self.config.smtp_env_paths) if jobs else None
        from .kits import SENDER
        sender = getattr(self.config, "kit_sender", None) or SENDER
        for job in jobs:
            msg = self.kits.build(job, sender)
            if msg is None:
                self.kits.mail_result(job["id"], False, "no address or member gone", final=True)
                out["dropped"] += 1
            elif settings is None:
                self.kits.mail_result(job["id"], False, "no credentials")
                out["retry"] += 1
            else:
                try:
                    send(settings, msg, msg["To"], self.config.smtp_tls_name,
                         self.config.smtp_cafile)
                except smtplib.SMTPRecipientsRefused as exc:
                    hard = all(c >= 500 for c, _ in exc.recipients.values())
                    self.kits.mail_result(job["id"], False, "refused", final=hard)
                    out["dropped" if hard else "retry"] += 1
                except (smtplib.SMTPException, OSError, ValueError) as exc:
                    self.kits.mail_result(job["id"], False, type(exc).__name__)
                    out["retry"] += 1
                else:
                    self.kits.mail_result(job["id"], True)
                    out["sent"] += 1

    def soon(self):
        threading.Thread(target=self.process_once, daemon=True).start()
