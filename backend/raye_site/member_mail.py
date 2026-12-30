"""The short emails that tell a member about a new task, a Trust Score change, a role granted
outside an application, or a promotion, with a link to their private page. They ride on the kit
mail queue (kits.py): one row per member and event, so an event is mailed once; a member with no
address is never queued; the page itself is the place to read the details. English, or French for
a member whose language is fr."""

from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from . import member_dm
from .applications import ROLE_NAMES
from .team_mail import DISCORD, GITHUB, ROLE_FR, _address, _html

PAGE_PATH = "/api/team/me"
KEYS = ("task:", "points:", "role:", "promoted:", "voluntary:")

PROMO_LABELS = {
    "en": {
        "senior_developer": "Senior Developer",
        "senior_translator": "Senior Translator",
        "senior_tester": "Senior Tester",
        "senior_moderator": "Senior Moderator",
        "senior_contributor": "Senior Contributor",
        "moderator_full": "Full Discord Moderator (probation completed)",
        "level3": "Level 3 (server access)",
    },
    "fr": {
        "senior_developer": "Développeur Senior",
        "senior_translator": "Traducteur Senior",
        "senior_tester": "Testeur Senior",
        "senior_moderator": "Modérateur Senior",
        "senior_contributor": "Contributeur Senior",
        "moderator_full": "Modérateur Discord complet (probation terminée)",
        "level3": "Niveau 3 (accès aux serveurs)",
    },
}

ROLE_GUIDE = {
    "developer": ("Developer guide", "Guide développeur", "22-developer-guide.md", "22-guide-developpeur.md"),
    "translator": ("Translator guide", "Guide traducteur", "23-translator-guide.md", "23-guide-traducteur.md"),
    "moderator": ("Moderator guide", "Guide modérateur", "21-moderator-guide.md", "21-guide-moderateur.md"),
    "beta": ("Tester guide", "Guide testeur", "24-tester-guide.md", "24-guide-testeur.md"),
    "public-beta": ("Tester guide", "Guide testeur", "24-tester-guide.md", "24-guide-testeur.md"),
    "beta-dev": ("Tester guide", "Guide testeur", "24-tester-guide.md", "24-guide-testeur.md"),
    "other": ("Contributor guide", "Guide contributeur", "25-designer-guide.md", "25-guide-designer.md"),
    "team": ("Senior and admin guide", "Guide senior et admin", "27-senior-admin-guide.md", "27-guide-senior-admin.md"),
    "admin": ("Senior and admin guide", "Guide senior et admin", "27-senior-admin-guide.md", "27-guide-senior-admin.md"),
}
HANDBOOK_BASE = "https://github.com/Raye-Linux/handbook/blob/main/"

TEXT = {
    "en": {
        "hello": "Hello {name},", "sign": "The Raye Linux Team",
        "task_subject": "New task for you: {title}",
        "task": "A new task is waiting for you: {title} ({points} points). The first person who "
                "accepts takes it.",
        "task_steps": [
            "1. Open your private team page below (or run /tasks on Discord) to read the full instructions and exact links.",
            "2. Click Accept if you can take it (or Decline so another teammate can pick it up).",
            "3. Complete the work — for code/translations, fork the exact Raye-Linux repository listed in the task, work on the `dev` branch, and open a pull request against `dev`. Translators: each repo has its own `po/<lang>/` folder, and if your language folder does not exist yet (e.g. `po/nl/`), create it by copying an existing `.po` or `.pot` file.",
            "4. When done, submit your proof (PR/commit/message link or screenshot + a clear summary) on your team page or via /tasks. Lio (AI) checks your proof and awards your Trust Score points.",
        ],
        "points_subject": "Your Trust Score: {points:+d}",
        "points": "Your Trust Score changed by {points:+d} ({label}, {day}). It is now {score}.",
        "role_subject": "You received the {role} role in the Raye Team",
        "role": "Good news: you have been given the {role} role in the Raye Team!{extra} "
                "Your current Trust Score is {score} (level {level}).",
        "role_probation": " You start in probation with the Moderator (Probation) role on Discord: "
                          "answer member questions in #help/support (at least 3 helpful replies) and "
                          "handle at least 1 support ticket, and you will be promoted automatically to "
                          "full Moderator.",
        "role_next": "How to get started: open your team page below to see your tasks, Trust Score, "
                     "and proof submission form; join Discord ({discord}); and read your role guide "
                     "({guide}). Questions? Ask anytime in the team channels on Discord.",
        "promoted_subject": "Congratulations! You were promoted to {role}",
        "promoted": "Congratulations: you have been promoted to {role} in the Raye Team!{extra} "
                    "Your Trust Score is {score} (level {level}).",
        "promoted_auto": " This promotion was granted automatically based on your Trust Score, "
                         "completed work, and activity.",
        "promoted_staff": " This promotion was granted by the Raye Team staff.",
        "promoted_next": "Open your team page below to see your updated roles, permissions, and "
                         "tasks, and read the guide for your new level: {guide}.",
        "voluntary_subject": "Your voluntary GitHub PR ({repo}#{number}): fill the short proof form",
        "voluntary": "We detected your voluntary GitHub pull request ({repo}#{number} — {title}) "
                     "which is not linked to an assigned task. Thank you for contributing on your own initiative!",
        "voluntary_steps": [
            "1. Open the dedicated contribution proof form using the button below.",
            "2. Explain briefly WHY you built this (problem fixed or improvement) and WHAT you did / how you tested it (plus an optional screenshot).",
            "3. Lio (AI) will review your real GitHub PR diff together with your explanation and award your Trust Score points cleanly.",
        ],
        "voluntary_open": "Fill contribution proof form",
        "open": "Open my page", "why": "You get this because you are in the Raye Team. Only you can see your page."},
    "fr": {
        "hello": "Bonjour {name},", "sign": "L'équipe Raye Linux",
        "task_subject": "Nouvelle tâche pour toi : {title}",
        "task": "Une nouvelle tâche t'attend : {title} ({points} points). La première personne "
                "qui accepte la prend.",
        "task_steps": [
            "1. Ouvre ta page membre ci-dessous (ou fais /tasks sur Discord) pour lire les consignes complètes et les liens exacts.",
            "2. Clique sur Accepter si tu peux la faire (ou Refuser pour qu'un autre membre la prenne).",
            "3. Réalise le travail — pour le code ou les traductions, fork le dépôt Raye-Linux indiqué dans la tâche, travaille sur la branche `dev` et ouvre une pull request vers `dev`. Traducteurs : chaque dépôt a son propre dossier `po/<lang>/`, et si ta langue n'existe pas encore (ex. `po/nl/`), crée le dossier toi-même en copiant un fichier `.po` ou `.pot` existant.",
            "4. Une fois terminé, envoie ta preuve (lien PR/commit/message ou capture + résumé clair) sur ta page membre ou via /tasks. Lio (l'IA) vérifie la preuve et ajoute tes points de Trust Score.",
        ],
        "points_subject": "Ton Trust Score : {points:+d}",
        "points": "Ton Trust Score a changé de {points:+d} ({label}, {day}). Il est maintenant à {score}.",
        "role_subject": "Tu as reçu le rôle {role} dans la Raye Team",
        "role": "Bonne nouvelle : le rôle {role} t'a été attribué dans la Raye Team !{extra} "
                "Ton Trust Score actuel est de {score} (niveau {level}).",
        "role_probation": " Tu commences en probation avec le rôle Modérateur (Probation) sur Discord : "
                          "réponds aux questions des membres dans #help/support (au moins 3 réponses "
                          "utiles) et traite au moins 1 ticket, puis tu passeras automatiquement "
                          "Modérateur complet.",
        "role_next": "Pour bien démarrer : ouvre ta page membre ci-dessous pour voir tes tâches, "
                     "ton Trust Score et envoyer tes preuves ; rejoins Discord ({discord}) et "
                     "consulte ton guide de rôle ({guide}). Une question ? Demande dans les salons "
                     "de l'équipe sur Discord.",
        "promoted_subject": "Félicitations ! Tu as été promu {role}",
        "promoted": "Félicitations : tu as été promu {role} dans la Raye Team !{extra} "
                    "Ton Trust Score actuel est de {score} (niveau {level}).",
        "promoted_auto": " Cette promotion a été accordée automatiquement grâce à ton Trust Score, "
                         "ton travail et ton activité.",
        "promoted_staff": " Cette promotion a été accordée par le staff de la Raye Team.",
        "promoted_next": "Ouvre ta page membre ci-dessous pour voir tes nouveaux rôles, accès et "
                         "tâches, et consulte le guide de ton nouveau niveau : {guide}.",
        "voluntary_subject": "Ta PR GitHub volontaire ({repo}#{number}) : remplis le formulaire de preuve",
        "voluntary": "Nous avons détecté ta pull request GitHub volontaire ({repo}#{number} — {title}) "
                     "qui n'était liée à aucune tâche assignée. Merci d'avoir contribué de ton propre gré !",
        "voluntary_steps": [
            "1. Ouvre le formulaire dédié de contribution volontaire avec le bouton ci-dessous.",
            "2. Explique brièvement POURQUOI tu as fait cette contribution (bug corrigé ou amélioration) et CE QUE tu as fait / comment tu l'as testée (avec capture facultative).",
            "3. Lio (l'IA) vérifiera ton vrai diff GitHub avec tes explications et t'attribuera tes points de Trust Score proprement.",
        ],
        "voluntary_open": "Remplir le formulaire de preuve",
        "open": "Ouvrir ma page", "why": "Tu reçois ce message car tu es dans la Raye Team. Toi seul vois ta page."},
}


def is_page_mail(key):
    return key.startswith(KEYS)


def _short(text, n):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0].rstrip(" ,;:.") + "…"


def _role_label(code, lang):
    if code in PROMO_LABELS[lang]:
        return PROMO_LABELS[lang][code]
    table = ROLE_FR if lang == "fr" else ROLE_NAMES
    return table.get(code, code.replace("_", " ").replace("-", " ").title())


def _guide_url(code, lang):
    base_role = code
    if code.startswith("senior_") or code in ("level3", "moderator_full"):
        base_role = "team"
    info = ROLE_GUIDE.get(base_role) or ROLE_GUIDE["other"]
    return HANDBOOK_BASE + ("fr/" + info[3] if lang == "fr" else "en/" + info[2])


def _facts(team, key, member):
    """(subject key, values) of the event behind a mail key, or None when it no longer matters."""
    from contextlib import closing

    from .team import source_kind
    kind, _, rest = key.partition(":")
    lang = "fr" if member.get("lang") == "fr" else "en"
    if kind in ("role", "promoted"):
        code = rest.split(":", 1)[0].strip()
        if not code:
            return None
        t = TEXT[lang]
        extra = ""
        if kind == "role" and code == "moderator" and member.get("probation"):
            extra = t["role_probation"]
        elif kind == "promoted":
            extra = t["promoted_auto"] if code.startswith("senior_") else t["promoted_staff"]
        return kind, {
            "role": _role_label(code, lang),
            "extra": extra,
            "score": member.get("score", 0),
            "level": member.get("level", 0),
            "discord": DISCORD,
            "github": GITHUB,
            "guide": _guide_url(code, lang),
        }
    if not rest.isdigit():
        return None
    with closing(team._connect()) as conn:
        if kind == "voluntary":
            row = conn.execute(
                "SELECT id, repo, pr_number, pr_url, pr_title, secret, status"
                " FROM voluntary_prs WHERE id = ? AND discord = ?",
                (int(rest), member["discord"]),
            ).fetchone()
            if not row or row["status"] != "pending_form" or not row["secret"]:
                return None
            return "voluntary", {
                "repo": row["repo"],
                "number": row["pr_number"],
                "title": _short(row["pr_title"] or f"{row['repo']}#{row['pr_number']}", 70),
                "pr_url": row["pr_url"],
                "form_url": "/api/team/voluntary?t=" + row["secret"],
            }
        if kind == "task":
            row = conn.execute(
                "SELECT t.title, t.details, t.points, t.skill, o.state, t.state AS task_state"
                " FROM task_offers o JOIN tasks t"
                " ON t.id = o.task_id WHERE o.id = ? AND o.discord = ?", (int(rest), member["discord"])).fetchone()
            if not row or row["state"] != "offered" or row["task_state"] != "open":
                return None             # answered, taken by someone else or withdrawn meanwhile
            return "task", {
                "title": _short(row["title"], 70),
                "points": row["points"],
                "summary": _short(row["details"] or "", 280),
                "skill": row["skill"] or "",
            }
        row = conn.execute("SELECT at, points, by, source FROM member_events WHERE id = ? AND discord = ?",
                           (int(rest), member["discord"])).fetchone()
    if not row or not row["points"]:
        return None
    return "points", {"points": row["points"], "label": source_kind(row["source"], row["by"])[0],
                      "day": member_dm.day(row["at"]), "score": member["score"]}


def build(team, key, member, sender, site_url="https://www.rayelinux.com"):
    """The EmailMessage of a task/points/role/promoted mail job, or None."""
    facts = _facts(team, key, member)
    if facts is None or not member.get("email"):
        return None
    kind, values = facts
    lang = "fr" if member.get("lang") == "fr" else "en"
    t = TEXT[lang]
    values = dict(values, name=member["discord"])
    subject, body = t[kind + "_subject"].format(**values), t[kind].format(**values)
    extra_para = t[kind + "_next"].format(**values) if (kind + "_next") in t else None
    url = site_url.rstrip("/") + (values.get("form_url") if kind == "voluntary" and values.get("form_url") else PAGE_PATH)
    btn_label = t["voluntary_open"] if kind == "voluntary" else t["open"]
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, sender, _address(member["email"])
    msg["Date"] = formatdate(localtime=False)
    msg["Message-ID"] = make_msgid(domain="rayelinux.com")
    msg["Auto-Submitted"] = "auto-generated"
    hello = t["hello"].format(**values)
    plain = [hello, "", body]
    blocks = [("p", body)]
    if kind == "task":
        if values.get("summary"):
            preview = ("Aperçu : " if lang == "fr" else "Overview: ") + values["summary"]
            plain += ["", preview]
            blocks.append(("p", preview))
        steps_title = "Comment ça fonctionne" if lang == "fr" else "How it works"
        steps = t.get("task_steps") or []
        if steps:
            plain += ["", steps_title, "-" * len(steps_title)] + ["- " + s for s in steps]
            blocks += [("h", steps_title), ("li", steps)]
    elif kind == "voluntary":
        if values.get("pr_url"):
            pr_line = ("Pull request : " if lang == "fr" else "Pull request: ") + values["pr_url"]
            plain += ["", pr_line]
            blocks.append(("p", pr_line))
        steps_title = "Comment valider ta contribution" if lang == "fr" else "How to validate your contribution"
        steps = t.get("voluntary_steps") or []
        if steps:
            plain += ["", steps_title, "-" * len(steps_title)] + ["- " + s for s in steps]
            blocks += [("h", steps_title), ("li", steps)]
    if extra_para:
        plain += ["", extra_para]
        blocks.append(("p", extra_para))
    plain += ["", "%s: %s" % (btn_label, url), "", t["why"], "", t["sign"]]
    blocks += [("a", (btn_label, url)), ("small", t["why"])]
    msg.set_content("\n".join(plain) + "\n", cte="quoted-printable")
    msg.add_alternative(_html(lang, subject, hello, blocks, t["sign"]), subtype="html",
                        cte="quoted-printable")
    msg["Content-Language"] = lang
    return msg
