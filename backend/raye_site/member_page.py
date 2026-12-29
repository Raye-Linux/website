"""The private page "My tasks & Trust Score" (/api/team/me), for a Raye Team member who signed in
with their Raye account (the site sign-in of reviews.py, audience raye-site). The account is matched
to the member by team.by_account, so nobody sees anything but their own data, and Discord is not
needed. The page reads the same data as the bot's /tasks and /trust (member_data.py) and answers
offers and proofs through the same functions (Tasks.answer_offer, Proofs.submit), so a task taken
here or on Discord is taken once. Texts: English, or French for a member whose language is fr."""

import html
import json
from urllib.parse import quote

from . import member_commands as mc
from . import member_data as md
from . import member_dm
from . import reviews
from . import task_rules as rules

PATH = "/api/team/me"
CSS_PATH = "/api/team/me.css"
ANSWER_PATH = PATH + "/answer"
PROOF_PATH = PATH + "/proof"
SIGNIN = "/api/site/auth/start?return=" + PATH
HISTORY_PAGE = 10
CODES = ("accepted", "declined", "taken", "busy", "already", "gone", "approved", "review", "rejected", "penalized")
PROOF_ERRORS = ("no_proof", "text", "link", "shot", "offer", "state", "wait", "attempts")
NOCACHE = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}

TEXT = {
    "en": {
        "title": "My tasks & Trust Score", "score": "Trust Score", "lead": "Only you can see this page.",
        "frozen": "frozen", "not_member": "This Raye account is not linked to a Raye Team member.",
        "not_member_help": "Sign in with the account you linked to the Raye Team, or ask the team on Discord or by email.",
        "signin": "Sign in", "history": "Score history", "pts": "pts", "until": "until", "left": "%d days left",
        "read": "Task details", "proof_link": "Link to your work (https://…)", "proof_shot": "or a screenshot (PNG or JPEG, 2 MB)",
        "proof_text": "What did you do? (10 to 1000 characters)", "send": "Send proof", "no_text": "No details.",
        "accepted": "You took the task. You have 7 days to finish it.",
        "declined": "Declined. The task stays open for the others.",
        "taken": "Someone else already took this task. Another one will come.",
        "busy": "Finish your current task first, then you can take this one.",
        "already": "You already took this task.", "gone": "This offer is no longer available.",
        "approved": "Proof accepted, the points are added. Thank you!",
        "review": "Thanks! The staff will check your proof soon.",
        "rejected": "Lio (AI) found that this proof does not complete the task yet. Fix what is missing and submit again (no points removed).",
        "penalized": "This proof was not accepted. Points were taken off; the staff can reverse it.",
        "no_proof": "Add a link or a screenshot of your work.", "text": "Tell us in 10 to 1000 characters what you did.",
        "link": "That link is not valid. Use a full https:// address.", "shot": "That image cannot be used.",
        "offer": "You have not taken this task.", "state": "This task is not in progress for you any more.",
        "wait": "Your last proof is still being checked.", "attempts": "You used all 3 tries for this task.",
        "nothing": "Nothing yet."},
    "fr": {
        "title": "Mes tâches et mon Trust Score", "score": "Trust Score", "lead": "Toi seul vois cette page.",
        "frozen": "gelé", "not_member": "Ce compte Raye n'est pas lié à un membre de la Raye Team.",
        "not_member_help": "Connecte-toi avec le compte lié à la Raye Team, ou écris à l'équipe sur Discord ou par courriel.",
        "signin": "Se connecter", "history": "Historique du score", "pts": "pts", "until": "jusqu'au", "left": "%d jours restants",
        "read": "Détails de la tâche", "proof_link": "Lien vers ton travail (https://…)", "proof_shot": "ou une capture (PNG ou JPEG, 2 Mo)",
        "proof_text": "Qu'as-tu fait ? (10 à 1000 caractères)", "send": "Envoyer la preuve", "no_text": "Pas de détails.",
        "accepted": "Tâche prise. Tu as 7 jours pour la finir.",
        "declined": "Refusée. La tâche reste ouverte pour les autres.",
        "taken": "Quelqu'un d'autre a déjà pris cette tâche. Une autre arrivera.",
        "busy": "Termine d'abord ta tâche en cours, puis tu pourras prendre celle-ci.",
        "already": "Tu as déjà pris cette tâche.", "gone": "Cette proposition n'est plus disponible.",
        "approved": "Preuve acceptée, les points sont ajoutés. Merci !",
        "review": "Merci ! L'équipe va vérifier ta preuve bientôt.",
        "rejected": "Lio (l'IA) a détecté que cette preuve ne termine pas encore la tâche. Corrige ce qui manque et renvoie ta preuve (aucun point retiré).",
        "penalized": "Cette preuve n'a pas été acceptée. Des points ont été retirés ; l'équipe peut annuler.",
        "no_proof": "Ajoute un lien ou une capture de ton travail.", "text": "Explique en 10 à 1000 caractères ce que tu as fait.",
        "link": "Ce lien n'est pas valide. Utilise une adresse https:// complète.", "shot": "Cette image ne peut pas être utilisée.",
        "offer": "Tu n'as pas pris cette tâche.", "state": "Cette tâche n'est plus en cours pour toi.",
        "wait": "Ta dernière preuve est en cours de vérification.", "attempts": "Tu as utilisé tes 3 essais pour cette tâche.",
        "nothing": "Rien pour l'instant."},
}


def _e(x):
    return html.escape(str(x), quote=True)


def _lang(member):
    return member.get("lang") if member and member.get("lang") in TEXT else "en"


def render(member, tasks_data, trust, note=None, bad=False, voluntary=()):
    """The whole page: a score card, the tasks in three parts, voluntary PRs, and score history."""
    lang = _lang(member)
    t, c = TEXT[lang], mc.TEXT[lang]
    parts = ['<h1>%s</h1><p class="mp-lead">%s</p>' % (_e(t["title"]), _e(t["lead"]))]
    parts.append('<div class="mp-score"><span class="mp-num">%d</span><span>%s%s</span></div>' % (
        trust["score"], _e(t["score"]), " · " + _e(t["frozen"]) if trust["frozen"] else ""))
    if note:
        parts.append('<p class="mp-note%s" role="status">%s</p>' % (" mp-bad" if bad else "", _e(t[note])))
    parts.append(_tasks_html(tasks_data, lang, t, c))
    if voluntary:
        parts.append(_voluntary_html(voluntary, lang))
    parts.append(_history_html(trust, t, lang))
    return _shell(lang, t["title"], "".join(parts))


def _voluntary_html(rows, lang):
    heading = "Contributions GitHub volontaires" if lang == "fr" else "Voluntary GitHub contributions"
    btn = "Remplir le formulaire" if lang == "fr" else "Fill proof form"
    items = []
    for v in rows:
        link_btn = ""
        if v.get("form_url") and v["status"] in ("pending_form", "rejected"):
            link_btn = ' · <a class="btn btn-accent" href="%s">%s</a>' % (_e(v["form_url"]), _e(btn))
        pts = (" · +%d pts" % v["points"]) if v.get("points") else ""
        items.append(
            '<div class="mp-row"><span><a href="%s" target="_blank" rel="noopener">%s#%d</a> — %s'
            '<br><small>%s%s%s</small></span></div>' % (
                _e(v["pr_url"]), _e(v["repo"]), v["pr_number"], _e(v["pr_title"]),
                _e(v["status"]), _e(pts), link_btn,
            )
        )
    return '<section class="mp-card"><h2>%s <small>%d</small></h2>%s</section>' % (
        _e(heading), len(rows), "".join(items)
    )


def _tasks_html(items, lang, t, c):
    out = []
    for section in ("offered", "progress", "done"):
        rows = [i for i in items if i["section"] == section]
        if not rows:
            continue
        out.append('<section class="mp-card"><h2>%s <small>%d</small></h2>' % (_e(c[section]), len(rows)))
        for i in rows:
            out.append(_task_html(i, section, lang, t))
        out.append("</section>")
    if not out:
        out.append('<section class="mp-card"><p>%s</p></section>' % _e(mc.TEXT[lang]["none"]))
    return "".join(out)


def _task_html(i, section, lang, t):
    meta = "%d %s · %s" % (i["points"], t["pts"], mc._skill(i["skill"]))
    if section == "done":
        return '<div class="mp-row"><span>%s</span><span class="mp-meta">+%d %s · %s</span></div>' % (
            _e(i["title"]), i["points"], t["pts"], _e(member_dm.day(i["done_at"])))
    if section == "progress":
        meta += " · " + mc.until_text(t, i["until"], mc.TEXT[lang]["no_limit"])
    return '<details class="mp-task"><summary><span>%s</span><span class="mp-meta">%s</span></summary>%s</details>' % (
        _e(i["title"]), _e(meta), _task_body(i, section, lang, t))


def _task_body(i, section, lang, t):
    paras = "".join("<p>%s</p>" % _e(x) for x in (i.get("details") or "").split("\n") if x.strip()) \
        or "<p>%s</p>" % _e(t["no_text"])
    if section == "offered":
        buttons = "".join(
            '<form method="post" action="%s"><input type="hidden" name="offer" value="%d">'
            '<button class="btn %s" name="answer" value="%s" type="submit">%s</button></form>' % (
                ANSWER_PATH, i["id"], cls, ans, _e(mc.TEXT[lang][ans]))
            for ans, cls in (("accept", "btn-accent"), ("decline", "")))
        return '<div class="mp-body">%s<p class="mp-hint">%s</p><div class="mp-actions">%s</div></div>' % (
            paras, _e(mc.TEXT[lang]["first"]), buttons)
    return ('<div class="mp-body">%s<form method="post" action="%s" enctype="multipart/form-data" class="mp-proof">'
            '<input type="hidden" name="task" value="%d">'
            '<label>%s<input type="url" name="link" maxlength="300"></label>'
            '<label>%s<input type="file" name="shot" accept="image/png,image/jpeg"></label>'
            '<label>%s<textarea name="text" required minlength="10" maxlength="1000" rows="4"></textarea></label>'
            '<button class="btn btn-accent" type="submit">%s</button></form></div>') % (
        paras, PROOF_PATH, i["id"], _e(t["proof_link"]), _e(t["proof_shot"]), _e(t["proof_text"]), _e(t["send"]))


def _history_html(trust, t, lang):
    rows = "".join('<div class="mp-row"><span>%s <b class="%s">%+d</b> · %s<br><small>%s</small></span></div>' % (
        _e(member_dm.day(e["at"])), "mp-up" if e["points"] > 0 else "mp-down", e["points"],
        _e(e["label"]), _e(mc._short(e["reason"], 220 if e["label"] == "Sanction" else 90))) for e in trust["rows"])
    page, pages = trust["page"], trust["pages"]
    pager = ""
    if pages > 1:
        c = mc.TEXT[lang]
        newer = '<a class="btn" href="%s?p=%d">%s</a>' % (PATH, page - 1, _e(c["newer"])) if page else ""
        older = '<a class="btn" href="%s?p=%d">%s</a>' % (PATH, page + 1, _e(c["older"])) if page < pages - 1 else ""
        pager = '<nav class="mp-pager">%s<span>%s</span>%s</nav>' % (newer, _e(c["page"] % (page + 1, pages)), older)
    return '<section class="mp-card" id="history"><h2>%s</h2>%s%s</section>' % (
        _e(t["history"]), rows or "<p>%s</p>" % _e(mc.TEXT[lang]["no_points"]), pager)


def render_plain(lang, key, signin=False):
    t = TEXT[lang]
    body = '<h1>%s</h1><p>%s</p>' % (_e(t["title"]), _e(t[key]))
    if key == "not_member":
        body += "<p>%s</p>" % _e(t["not_member_help"])
        body += '<p><a class="btn btn-accent" href="%s">%s</a></p>' % (SIGNIN, _e(t["signin"]))
    return _shell(lang, t["title"], body)


def _shell(lang, title, body):
    home = "/" if lang == "fr" else "/en/"
    return """<!DOCTYPE html>
<html lang="%s"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><meta name="color-scheme" content="dark"><meta name="theme-color" content="#141318">
<title>%s · Raye Linux</title><link rel="icon" href="/assets/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/assets/site.css"><link rel="stylesheet" href="/api/team/me.css"></head>
<body class="page-result"><header class="topbar"><a class="brand" href="%s"><img src="/assets/raye-mark.svg" alt="" width="28" height="28"><span>Raye Linux</span></a></header>
<main id="main" class="member-page">%s</main></body></html>
""" % (lang, _e(title), home, body)


# the routes

def handle(h, method, path, query):
    """GET /api/team/me, POST /api/team/me/answer and /api/team/me/proof."""
    app = h.app
    acct = reviews.site_account(h)
    if acct is None:
        if method == "GET" and path == PATH:
            return _redirect(h, SIGNIN)
        return _json(h, 401, "signin")
    found = app.team.by_account(acct["id"])
    member = app.team.member(found["discord"]) if found else None
    if member is None or member.get("status") != "active":
        return _html(h, 403, render_plain(_guess(h), "not_member"))
    name = member["discord"]
    if method == "GET":
        if path != PATH:
            return _json(h, 404, "not_found")
        return _page(h, member, name, query)
    origin = h.headers.get("Origin")
    if origin and origin not in reviews.ORIGINS:
        return _json(h, 403, "origin")
    if h._limited():
        return None
    if path == ANSWER_PATH:
        return _answer(h, name)
    if path == PROOF_PATH:
        return _proof(h, name)
    return _json(h, 404, "not_found")


def _guess(h):
    return "fr" if "fr" in (h.headers.get("Accept-Language") or "")[:2].lower() else "en"


def _page(h, member, name, query, note=None, bad=False, status=200):
    app = h.app
    try:
        page = int(query.get("p") or 0)
    except ValueError:
        page = 0
    note = note or (query.get("n") if query.get("n") in CODES + PROOF_ERRORS else None)
    bad = bad or note in PROOF_ERRORS or note in ("taken", "busy", "gone", "rejected", "penalized")
    items = md.items(app.team, name, app.team.clock())
    for i in items:
        if i["section"] != "done":
            full = md.task_detail(app.team, name, i["value"][:1], i["value"][1:])
            i["details"] = (full or {}).get("details", "")
    trust = md.trust_page(app.team, name, page, HISTORY_PAGE)
    vol = []
    if hasattr(app, "voluntary_prs"):
        for v in app.voluntary_prs.for_member(name):
            if v["status"] in ("pending_form", "rejected"):
                v["form_url"] = app.voluntary_prs.fresh_link(v["id"], name)
            vol.append(v)
    return _html(h, status, render(member, items, trust, note, bad, voluntary=vol))


def _answer(h, name):
    _, fields = h._read_body(4096)
    try:
        offer, accept = int(fields.get("offer")), fields.get("answer") == "accept"
    except (TypeError, ValueError):
        return _redirect(h, PATH + "?n=gone")
    if fields.get("answer") not in ("accept", "decline"):
        return _redirect(h, PATH + "?n=gone")
    state, _task = h.app.tasks.answer_offer(offer, name, accept)
    code = state if state in CODES else "gone"
    return _redirect(h, PATH + "?n=" + code)


def _proof(h, name):
    from .server import BadRequest
    try:
        fields, shot = h._read_proof_form()
    except BadRequest as exc:
        return h._reject(exc)
    try:
        task_id = int(fields.get("task"))
    except (TypeError, ValueError):
        return _redirect(h, PATH + "?n=offer")
    if not h.app.proof_limit.hit(h._ip()):
        return _redirect(h, PATH + "?n=wait")
    raw = h.app.tasks.fresh_token(task_id, name)
    if raw is None:
        return _redirect(h, PATH + "?n=offer")
    try:
        out = h.app.proofs.submit(raw, fields.get("link"), fields.get("text"), shot)
    except ValueError as exc:
        return _redirect(h, PATH + "?n=" + (str(exc) if str(exc) in PROOF_ERRORS else "state"))
    h.app.team_mail.soon()
    return _redirect(h, PATH + "?n=" + (out["outcome"] if out["outcome"] in ("approved", "penalized") else "review"))


def _redirect(h, where):
    return h._send(303 if "?n=" in where else 302, b"", "text/plain; charset=utf-8", {"Location": where, **NOCACHE})


def _html(h, status, body):
    return h._send(status, body.encode("utf-8"), "text/html; charset=utf-8", NOCACHE)


def _json(h, status, code):
    h.close_connection = True
    return h._json(status, {"ok": False, "error": code}, NOCACHE)
