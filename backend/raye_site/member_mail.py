"""The short emails that tell a member about a new task or a Trust Score change, with a link to
their private page. They ride on the kit mail queue (kits.py): one row per member and event, so
an event is mailed once; a member with no address is never queued; the page itself is the place
to read the details. English, or French for a member whose language is fr."""

from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from . import member_dm
from .team_mail import _address, _html

PAGE_PATH = "/api/team/me"
KEYS = ("task:", "points:")
TEXT = {
    "en": {
        "hello": "Hello {name},", "sign": "The Raye Linux Team",
        "task_subject": "New task for you: {title}",
        "task": "A new task is waiting for you: {title} ({points} points). The first person who "
                "accepts takes it.",
        "points_subject": "Your Trust Score: {points:+d}",
        "points": "Your Trust Score changed by {points:+d} ({label}, {day}). It is now {score}.",
        "open": "Open my page", "why": "You get this because you are in the Raye Team. Only you can see your page."},
    "fr": {
        "hello": "Bonjour {name},", "sign": "L'équipe Raye Linux",
        "task_subject": "Nouvelle tâche pour toi : {title}",
        "task": "Une nouvelle tâche t'attend : {title} ({points} points). La première personne "
                "qui accepte la prend.",
        "points_subject": "Ton Trust Score : {points:+d}",
        "points": "Ton Trust Score a changé de {points:+d} ({label}, {day}). Il est maintenant à {score}.",
        "open": "Ouvrir ma page", "why": "Tu reçois ce message car tu es dans la Raye Team. Toi seul vois ta page."},
}


def is_page_mail(key):
    return key.startswith(KEYS)


def _short(text, n):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0].rstrip(" ,;:.") + "…"


def _facts(team, key, member):
    """(subject key, values) of the event behind a mail key, or None when it no longer matters."""
    from contextlib import closing

    from .team import source_kind
    kind, _, ref = key.partition(":")
    if not ref.isdigit():
        return None
    with closing(team._connect()) as conn:
        if kind == "task":
            row = conn.execute(
                "SELECT t.title, t.points, o.state, t.state AS task_state FROM task_offers o JOIN tasks t"
                " ON t.id = o.task_id WHERE o.id = ? AND o.discord = ?", (int(ref), member["discord"])).fetchone()
            if not row or row["state"] != "offered" or row["task_state"] != "open":
                return None             # answered, taken by someone else or withdrawn meanwhile
            return "task", {"title": _short(row["title"], 70), "points": row["points"]}
        row = conn.execute("SELECT at, points, by, source FROM member_events WHERE id = ? AND discord = ?",
                           (int(ref), member["discord"])).fetchone()
    if not row or not row["points"]:
        return None
    return "points", {"points": row["points"], "label": source_kind(row["source"], row["by"])[0],
                      "day": member_dm.day(row["at"]), "score": member["score"]}


def build(team, key, member, sender, site_url="https://www.rayelinux.com"):
    """The EmailMessage of a 'task:<offer>' or 'points:<event>' mail job, or None."""
    facts = _facts(team, key, member)
    if facts is None or not member.get("email"):
        return None
    kind, values = facts
    lang = "fr" if member.get("lang") == "fr" else "en"
    t = TEXT[lang]
    values = dict(values, name=member["discord"])
    subject, body = t[kind + "_subject"].format(**values), t[kind].format(**values)
    url = site_url.rstrip("/") + PAGE_PATH
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, sender, _address(member["email"])
    msg["Date"] = formatdate(localtime=False)
    msg["Message-ID"] = make_msgid(domain="rayelinux.com")
    msg["Auto-Submitted"] = "auto-generated"
    hello = t["hello"].format(**values)
    msg.set_content("\n".join((hello, "", body, "", "%s: %s" % (t["open"], url), "", t["why"], "",
                               t["sign"])) + "\n", cte="quoted-printable")
    msg.add_alternative(_html(lang, subject, hello, [("p", body), ("a", (t["open"], url)), ("small", t["why"])],
                              t["sign"]), subtype="html", cte="quoted-printable")
    msg["Content-Language"] = lang
    return msg
