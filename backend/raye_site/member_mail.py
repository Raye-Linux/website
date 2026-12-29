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
KEYS = ("task:", "points:", "role:", "promoted:")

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
        "points_subject": "Your Trust Score: {points:+d}",
        "points": "Your Trust Score changed by {points:+d} ({label}, {day}). It is now {score}.",
        "role_subject": "You received the {role} role in the Raye Team",
        "role": "Good news: you have been given the {role} role in the Raye Team!{extra} "
                "Your current Trust Score is {score} (level {level}).",
        "role_probation": " You start in probation so you can read the staff channels and learn "
                          "with confirmed moderators.",
        "role_next": "Check your team page for your tasks and access, join Discord ({discord}), "
                     "and read your role guide: {guide}.",
        "promoted_subject": "Congratulations! You were promoted to {role}",
        "promoted": "Congratulations: you have been promoted to {role} in the Raye Team!{extra} "
                    "Your Trust Score is {score} (level {level}).",
        "promoted_auto": " This promotion was granted automatically based on your Trust Score "
                         "and activity.",
        "promoted_staff": " This promotion was granted by the Raye Team staff.",
        "promoted_next": "Open your team page to see your updated access and tasks, or check "
                         "the guide: {guide}.",
        "open": "Open my page", "why": "You get this because you are in the Raye Team. Only you can see your page."},
    "fr": {
        "hello": "Bonjour {name},", "sign": "L'équipe Raye Linux",
        "task_subject": "Nouvelle tâche pour toi : {title}",
        "task": "Une nouvelle tâche t'attend : {title} ({points} points). La première personne "
                "qui accepte la prend.",
        "points_subject": "Ton Trust Score : {points:+d}",
        "points": "Ton Trust Score a changé de {points:+d} ({label}, {day}). Il est maintenant à {score}.",
        "role_subject": "Tu as reçu le rôle {role} dans la Raye Team",
        "role": "Bonne nouvelle : le rôle {role} t'a été attribué dans la Raye Team !{extra} "
                "Ton Trust Score actuel est de {score} (niveau {level}).",
        "role_probation": " Tu commences en probation pour lire les salons du staff et apprendre "
                          "avec les modérateurs confirmés.",
        "role_next": "Ouvre ta page membre pour voir tes tâches et tes accès, rejoins Discord "
                     "({discord}) et consulte ton guide de rôle : {guide}.",
        "promoted_subject": "Félicitations ! Tu as été promu {role}",
        "promoted": "Félicitations : tu as été promu {role} dans la Raye Team !{extra} "
                    "Ton Trust Score actuel est de {score} (niveau {level}).",
        "promoted_auto": " Cette promotion a été accordée automatiquement grâce à ton Trust Score "
                         "et ton activité.",
        "promoted_staff": " Cette promotion a été accordée par le staff de la Raye Team.",
        "promoted_next": "Ouvre ta page membre pour voir tes nouveaux accès et tes tâches, ou "
                         "consulte le guide : {guide}.",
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
        if kind == "task":
            row = conn.execute(
                "SELECT t.title, t.points, o.state, t.state AS task_state FROM task_offers o JOIN tasks t"
                " ON t.id = o.task_id WHERE o.id = ? AND o.discord = ?", (int(rest), member["discord"])).fetchone()
            if not row or row["state"] != "offered" or row["task_state"] != "open":
                return None             # answered, taken by someone else or withdrawn meanwhile
            return "task", {"title": _short(row["title"], 70), "points": row["points"]}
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
    url = site_url.rstrip("/") + PAGE_PATH
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, sender, _address(member["email"])
    msg["Date"] = formatdate(localtime=False)
    msg["Message-ID"] = make_msgid(domain="rayelinux.com")
    msg["Auto-Submitted"] = "auto-generated"
    hello = t["hello"].format(**values)
    plain = [hello, "", body]
    blocks = [("p", body)]
    if extra_para:
        plain += ["", extra_para]
        blocks.append(("p", extra_para))
    plain += ["", "%s: %s" % (t["open"], url), "", t["why"], "", t["sign"]]
    blocks += [("a", (t["open"], url)), ("small", t["why"])]
    msg.set_content("\n".join(plain) + "\n", cte="quoted-printable")
    msg.add_alternative(_html(lang, subject, hello, blocks, t["sign"]), subtype="html",
                        cte="quoted-printable")
    msg["Content-Language"] = lang
    return msg
