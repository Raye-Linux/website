"""Mails to people who apply to the Raye Team: received, accepted (the
whole onboarding, so nobody writes it by hand), declined, and the one-time
note to people already in the team.
English, or French when the application was sent from a French page.
Sent from no-reply@rayelinux.com through the same SMTP account as the site;
an answer still reaches contact@ (Reply-To)."""

import html
import logging
import smtplib
import threading
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from .applications import ROLE_NAMES
from .emails import _address
from .mailer import load_smtp_settings, send

log = logging.getLogger(__name__)

TEAM_SENDER = "Raye Linux Team <no-reply@rayelinux.com>"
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
            "Nothing to do in the meantime. To withdraw it or have it deleted, write to "
            "contact@rayelinux.com with the reference.",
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
            "useful bug reports and tests, being there regularly. Always open your pull requests "
            "against the `dev` branch, never `main`. Each one is checked automatically for bugs "
            "and security. A clean one can be merged automatically, only into `dev`; a human "
            "looks at the others.",
            "Level 0, now: your role on Discord{role_note}.",
            "Level 1: a safe copy of the repositories to try things. What you push there "
            "never reaches Raye Linux itself.",
            "Level 2, from a score of 70 and at least 3 days in the team: write access to the "
            "Raye Linux repositories on branches, through pull requests against `dev`. Nothing "
            "goes straight to `main`: everything goes through review and green tests.",
            "Level 3: access to the project's servers. It is always opened by hand, by the "
            "project's owner, never automatically.",
            "A pull request that hides a secret, a backdoor, a download-and-run script or a "
            "mass deletion freezes the score and alerts the team.",
        ],
        "moderator": "You start in probation with the Moderator (Probation) role on Discord: "
                     "you can read the staff channels and learn with confirmed moderators. Answer "
                     "at least 3 member questions in #help/support and handle at least 1 support "
                     "ticket (with a clean record), and you will automatically graduate to the "
                     "full Moderator role and staff panel.",
        "translator": "Important for translators: there is NO single 'translation repository'. "
                      "Each Raye Linux repository has its own `po/<lang>/` folder (for example "
                      "Raye-Linux/installer, settings, store, files, apps, and theme). Always "
                      "work on the `dev` branch and open your pull request against `dev`. If your "
                      "language folder (e.g. `po/nl/`) does not exist yet in a repo, YES — create "
                      "it yourself by copying an existing `.po` or `.pot` file and updating the "
                      "`Language:` header.",
        "developer": "Important for developers: always fork or branch from the `dev` branch of "
                     "the exact repository listed in your task (https://github.com/Raye-Linux), "
                     "run tests locally, and open your pull request against `dev` (never `main`).",
        "other": "Important if you send something to GitHub (a page, an image, a fix): start from "
                 "the `dev` branch of the right repository and open your pull request against "
                 "`dev`, never `main`. The guide: https://github.com/Raye-Linux/.github/blob/main/CONTRIBUTING.md",
        "next_title": "What to do now (step by step)",
        "next": [
            "1. Join the Discord server if you're not there yet: {discord}",
            "2. Open your private Raye Team page (https://www.rayelinux.com/api/team/me) or run /tasks on Discord to view and accept your tasks, track your Trust Score, and submit your proofs.",
            "3. Developers & translators: connect your GitHub account (https://rayelinux.com/api/team/github) and check our repositories at {github}.",
            "4. Questions? Ask anytime in the team channels on Discord or write to contact@rayelinux.com.",
        ],
        "system_subject": "The Raye Team has a new way to grow access",
        "system": [
            "You're already part of the Raye Team, thank you! We've set up a system so access "
            "grows fairly and safely, and nothing you have today is taken away.",
            "Your access today: {access}. Your Trust Score: {score} (level {level}).",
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
            "Rien à faire d'ici là. Pour la retirer ou la faire effacer, écrivez à "
            "contact@rayelinux.com avec la référence.",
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
            "va toujours vers la branche `dev`, jamais vers `main`, et est vérifiée automatiquement "
            "(bugs et sécurité). Si tout est bon, elle peut être fusionnée automatiquement, "
            "seulement dans `dev` ; un humain regarde les autres.",
            "Niveau 0, maintenant : votre rôle sur Discord{role_note}.",
            "Niveau 1 : une copie sans danger des dépôts pour essayer. Ce que vous y poussez "
            "n'arrive jamais dans Raye Linux.",
            "Niveau 2, à partir d'un score de 70 et d'au moins 3 jours dans l'équipe : l'accès "
            "en écriture aux dépôts de Raye Linux sur des branches, par pull requests vers `dev`. "
            "Rien ne va directement dans `main` : tout passe par une revue et des tests verts.",
            "Niveau 3 : l'accès aux serveurs du projet. Il est toujours ouvert à la main, par "
            "le propriétaire du projet, jamais automatiquement.",
            "Une pull request qui cache un secret, une porte dérobée, un script qui télécharge "
            "et exécute ou une suppression massive gèle le score et alerte l'équipe.",
        ],
        "moderator": "Vous commencez en probation avec le rôle Modérateur (Probation) sur Discord : "
                     "vous pouvez lire les salons du staff et apprendre avec les modérateurs confirmés. "
                     "Répondez à au moins 3 questions de membres dans #help/support et traitez au moins "
                     "1 ticket (sans sanction), et vous passerez automatiquement Modérateur complet avec "
                     "accès au panneau staff.",
        "translator": "Important pour les traducteurs : il n'existe PAS de « dépôt de traduction » unique. "
                      "Chaque dépôt Raye Linux a son propre dossier `po/<lang>/` (par exemple "
                      "Raye-Linux/installer, settings, store, files, apps et theme). Travaillez toujours "
                      "sur la branche `dev` et ouvrez votre pull request vers `dev`. Si le dossier de "
                      "votre langue (ex. `po/nl/`) n'existe pas encore dans un dépôt, OUI — créez-le "
                      "vous-même en copiant un fichier `.po` ou `.pot` existant et en mettant à jour "
                      "l'en-tête `Language:`.",
        "developer": "Important pour les développeurs : créez toujours votre branche à partir de `dev` "
                     "dans le dépôt exact indiqué dans votre tâche (https://github.com/Raye-Linux), "
                     "lancez les tests en local et ouvrez votre pull request vers `dev` (jamais `main`).",
        "other": "Important si vous envoyez quelque chose sur GitHub (une page, une image, une correction) : "
                 "partez de la branche `dev` du bon dépôt et ouvrez votre pull request vers `dev`, "
                 "jamais `main`. Le guide : https://github.com/Raye-Linux/.github/blob/main/CONTRIBUTING.md",
        "next_title": "Et maintenant (étape par étape)",
        "next": [
            "1. Rejoignez le serveur Discord si ce n'est pas déjà fait : {discord}",
            "2. Ouvrez votre page membre (https://www.rayelinux.com/api/team/me) ou faites /tasks sur Discord pour voir et accepter vos tâches, suivre votre Trust Score et envoyer vos preuves.",
            "3. Développeurs et traducteurs : liez votre compte GitHub (https://rayelinux.com/api/team/github) et parcourez les dépôts sur {github}.",
            "4. Une question ? Demandez dans les salons de l'équipe sur Discord ou écrivez à contact@rayelinux.com.",
        ],
        "system_subject": "La Raye Team a une nouvelle façon d'ouvrir les accès",
        "system": [
            "Vous faites déjà partie de la Raye Team, merci ! Nous avons mis en place un système "
            "pour que les accès s'ouvrent de façon juste et sûre, et rien de ce que vous avez "
            "aujourd'hui ne vous est retiré.",
            "Vos accès aujourd'hui : {access}. Votre score de confiance : {score} (niveau {level}).",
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
        if values["role_id"] in ("moderator", "translator", "developer", "other") and kind == "accepted":
            out.append(("p", t[values["role_id"]]))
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


def build(kind, app, sender=TEAM_SENDER, score=None, member=None, site_url="https://www.rayelinux.com"):
    """The EmailMessage for one application (a row of applications)."""
    lang = "fr" if app.get("lang") == "fr" else "en"
    t = T[lang]
    role = (ROLE_FR if lang == "fr" else ROLE_NAMES).get(app.get("role", ""), app.get("role", ""))
    if app.get("role") == "moderator":
        note = {"en": " (in probation, see below)", "fr": " (en probation, voir plus bas)"}
    else:
        note = {"en": " is being given", "fr": " est en cours d'attribution"}
    values = {"name": app["discord"], "role": role, "ref": app.get("id", ""), "role_id": app.get("role", ""),
              "score": "—" if score is None else score, "discord": DISCORD, "github": GITHUB,
              "panel": PANEL, "role_note": note[lang],
              "access": access_text((member or {}).get("roles", []), lang),
              "level": (member or {}).get("level", 0)}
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


GITHUB_PAGE = "https://rayelinux.com/api/team/github"
GITHUB_ASK = ("Hi {name}! Please connect your GitHub account to your Raye Team record, so your work is "
              "counted as yours: {page}\nYou sign in with Discord, then with GitHub. No GitHub account "
              "yet? You can create one on the same page.\n\n"
              "Bonjour {name} ! Connectez votre compte GitHub à votre fiche de la Raye Team, pour que "
              "votre travail soit compté à votre nom : {page}\nVous vous connectez avec Discord, puis "
              "avec GitHub. Pas encore de compte GitHub ? Vous pouvez en créer un sur la même page.")
GITHUB_REPLY = ("I cannot read a GitHub name here. Please use this page: {page}\n"
                "Je ne peux pas lire un nom GitHub ici. Utilisez cette page : {page}").format(page=GITHUB_PAGE)


def needs_github(member):
    """Developers and translators connect their GitHub account; the Raye Team sets its own."""
    roles = set(member["roles"])
    return bool({"site:developer", "site:translator"} & roles) and "site:team" not in roles


def github_ask_text(member):
    return GITHUB_ASK.format(name=member["discord"], page=GITHUB_PAGE)


def dm_text(member):
    """The short Discord message of the announcement, in English."""
    return ("Hi {name}! The Raye Team now has a Trust Score system. Your access today: {access}. "
            "Your score: {score} (level {level}). Nothing you have is taken away. Your score "
            "grows with merged pull requests, green builds and useful tests and reports; at 70 "
            "and after 3 days you get write access to the repositories through pull requests. "
            "Always open them against `dev`. Each one is checked automatically. The details are in the email we sent "
            "you. Questions: ask in the team channels.").format(
        name=member["discord"], access=access_text(member["roles"], "en"),
        score=member["score"], level=member["level"])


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
                if job["kind"] == "account_required":   # the mandatory account is gone
                    self.team.mail_result(job["id"], False, "no longer required", final=True)
                    out["dropped"] += 1
                    continue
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
                                site_url=getattr(self.config, "site_url", "https://www.rayelinux.com"))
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
