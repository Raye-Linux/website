"""/tasks, /trust and /proofs of the Raye Linux bot.

Answers are views (title, description, footer, buttons, select) the gateway turns into one
ephemeral embed. Everything is looked up by the Discord id the interaction carries, so a member
only sees their own data; /proofs is for the people who can decide proofs in the staff panel.
Texts are English, or French for a member whose language is fr."""

import json
import re
from contextlib import closing

from . import member_dm
from . import task_rules as rules
from . import team as tm

PAGE = 10             # history lines per page of /trust
LIST_PAGE = 5         # tasks per page of /tasks
HISTORY_MAX = 100
RECENT_DAYS = 30
DETAIL_SHOWN = 600
ID = re.compile(r"[0-9]{1,25}")
FOOTER = {"en": "Raye Team · only you see this", "fr": "Raye Team · visible par vous seul"}
TEXT = {
    "en": {
        "not_member": "You are not in the Raye Team.", "tasks": "Your tasks", "trust": "Your Trust Score",
        "offered": "Offered to you", "progress": "In progress", "done": "Done recently",
        "none": "No tasks right now. New ones show up here.", "pts": "pts", "until": "until",
        "pick": "Choose a task…", "accept": "Accept task", "decline": "Decline", "back": "Back to my tasks",
        "proof": "Send proof", "details": "Full details", "newer": "Newer", "older": "Older",
        "first": "The first person who accepts takes it. You then have 7 days to finish.",
        "left": "%d days left, until %s", "frozen": "frozen", "no_points": "No points yet.",
        "took": "You took **%s** (%d points). You have 7 days, until %s. Send your proof from /tasks.",
        "declined": "Declined **%s**. It stays open for the others.",
        "taken": "**%s** was already taken by someone else. Another one will come.",
        "busy": "Finish your current task first, then you can take **%s**.",
        "gone": "This offer is no longer available.",
        "already": "You already took **%s**. Find it in /tasks.",
        "offered_n": "%d offered", "progress_n": "%d in progress", "page": "Page %d/%d",
        "level": "Level %d", "week": "%+d in 7 days",
        "proof_title": "Send your proof", "proof_link": "Link (pull request, page…)", "proof_text": "What did you do?",
        "approved": "Proof accepted: +%d points. Thank you!", "review": "Thanks! The staff will check your proof soon.",
        "penalized": "This proof was not accepted. Points were taken off; the staff can reverse it.",
        "e_link": "That link is not valid. Use a full https:// address.",
        "e_no_proof": "Add a link to your work.", "e_text": "Tell us in 10 to 1000 characters what you did.",
        "e_shot": "That image cannot be used.", "e_offer": "You have not taken this task.",
        "e_state": "This task is not in progress for you any more.",
        "e_wait": "Your last proof is still being checked.", "e_attempts": "You used all 3 tries for this task.",
        "proofs": "Proofs to check", "no_proofs": "Nothing to check right now.", "by": "by",
        "approve": "Approve", "reject": "Reject", "p_ok": "Approved: the points are given.",
        "p_no": "Rejected.", "p_gone": "This proof was already decided.", "not_staff": "This is for the staff only.",
        "ai": "Check", "no_text": "No details."},
    "fr": {
        "not_member": "Tu n'es pas dans la Raye Team.", "tasks": "Tes tâches", "trust": "Ton Trust Score",
        "offered": "Proposées", "progress": "En cours", "done": "Terminées récemment",
        "none": "Aucune tâche pour l'instant. Les nouvelles apparaîtront ici.", "pts": "pts", "until": "jusqu'au",
        "pick": "Choisis une tâche…", "accept": "Accepter la tâche", "decline": "Refuser", "back": "Retour à mes tâches",
        "proof": "Envoyer la preuve", "details": "Détails complets", "newer": "Plus récent", "older": "Plus ancien",
        "first": "La première personne qui accepte la prend. Tu as ensuite 7 jours pour la finir.",
        "left": "%d jours restants, jusqu'au %s", "frozen": "gelé", "no_points": "Pas encore de points.",
        "took": "Tu as pris **%s** (%d points). Tu as 7 jours, jusqu'au %s. Envoie ta preuve depuis /tasks.",
        "declined": "**%s** refusée. Elle reste ouverte pour les autres.",
        "taken": "**%s** a déjà été prise par quelqu'un d'autre. Une autre arrivera.",
        "busy": "Termine d'abord ta tâche en cours, puis tu pourras prendre **%s**.",
        "gone": "Cette proposition n'est plus disponible.",
        "already": "Tu as déjà pris **%s**. Retrouve-la dans /tasks.",
        "offered_n": "%d proposée(s)", "progress_n": "%d en cours", "page": "Page %d/%d",
        "level": "Niveau %d", "week": "%+d en 7 jours",
        "proof_title": "Envoyer ta preuve", "proof_link": "Lien (pull request, page…)", "proof_text": "Qu'as-tu fait ?",
        "approved": "Preuve acceptée : +%d points. Merci !", "review": "Merci ! L'équipe va vérifier ta preuve bientôt.",
        "penalized": "Cette preuve n'a pas été acceptée. Des points ont été retirés ; l'équipe peut annuler.",
        "e_link": "Ce lien n'est pas valide. Utilise une adresse https:// complète.",
        "e_no_proof": "Ajoute un lien vers ton travail.", "e_text": "Explique en 10 à 1000 caractères ce que tu as fait.",
        "e_shot": "Cette image ne peut pas être utilisée.", "e_offer": "Tu n'as pas pris cette tâche.",
        "e_state": "Cette tâche n'est plus en cours pour toi.",
        "e_wait": "Ta dernière preuve est en cours de vérification.", "e_attempts": "Tu as utilisé tes 3 essais pour cette tâche.",
        "proofs": "Preuves à vérifier", "no_proofs": "Rien à vérifier pour l'instant.", "by": "par",
        "approve": "Approuver", "reject": "Refuser", "p_ok": "Approuvée : les points sont donnés.",
        "p_no": "Refusée.", "p_gone": "Cette preuve a déjà été traitée.", "not_staff": "Réservé à l'équipe.",
        "ai": "Vérification", "no_text": "Pas de détails."},
}


def _view(title, description, lang="en", buttons=(), select=None, footer=None):
    return {"title": title, "description": description, "footer": footer or FOOTER[lang],
            "buttons": list(buttons), "select": select}


def _short(text, n):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0].rstrip(" ,;:.") + "…"


def _skill(skill):
    return str(skill or "").replace("-", " ").capitalize()


def _btn(custom_id, label, style="secondary", disabled=False):
    return {"custom_id": custom_id, "label": label, "style": style, "disabled": disabled}


class Commands:
    def __init__(self, tasks, proofs=None, record=None):
        self.tasks = tasks
        self.team = tasks.team
        self.clock = tasks.clock
        self.proofs = proofs
        self.record = record or (lambda who, action, ref, detail: None)

    def _member(self, discord_id):
        with closing(self.team._connect()) as conn:
            row = conn.execute("SELECT discord, lang, roles, probation FROM members WHERE"
                               " discord_id = ? AND status = 'active'", (discord_id,)).fetchone()
        return dict(row) if row else None

    def _staff(self, m):
        roles = set(json.loads(m["roles"] or "[]"))
        if "site:team" in roles:
            return "staff:" + m["discord"]
        if not m["probation"] and {"site:moderator", "site:admin"} & roles:
            return "account:" + m["discord"]
        return None

    def handle(self, body):
        """The route: a dict in, a view out, None for anything not understood."""
        if not isinstance(body, dict):
            return None
        who = str(body.get("discord_id") or "")
        if not ID.fullmatch(who):
            return None
        action = body.get("action")
        try:
            if action == "tasks":
                return self.tasks_view(who, int(body.get("page") or 0))
            if action == "pick":
                return self.detail(who, str(body.get("value") or ""))
            if action == "trust":
                return self.trust(who, int(body.get("page") or 0))
            if action in ("accept", "decline"):
                return self.answer(who, int(body.get("offer")), action == "accept")
            if action == "proof":
                return self.submit_proof(who, int(body.get("task")), body.get("link"), body.get("text"))
            if action == "proofs":
                return self.proofs_view(who, int(body.get("page") or 0))
            if action == "proof_pick":
                return self.proof_detail(who, int(body.get("value")))
            if action in ("approve", "reject"):
                return self.decide(who, int(body.get("proof")), action == "approve")
        except (TypeError, ValueError):
            return None
        return None

    # /tasks

    def _items(self, name):
        now = self.clock()
        with closing(self.team._connect()) as conn:
            offers = [dict(r) for r in conn.execute(
                "SELECT o.id, t.title, t.points, t.skill FROM task_offers o JOIN tasks t ON t.id = o.task_id"
                " WHERE o.discord = ? AND o.state = 'offered' AND t.state = 'open' ORDER BY o.id DESC", (name,))]
            taken = [dict(r) for r in conn.execute(
                "SELECT id, title, points, skill, taken_at FROM tasks WHERE state = 'taken' AND assignee = ?"
                " ORDER BY taken_at", (name,))]
            done = [dict(r) for r in conn.execute(
                "SELECT id, title, points, skill, done_at FROM tasks WHERE state = 'done' AND assignee = ?"
                " AND done_at > ? ORDER BY done_at DESC LIMIT 5", (name, now - RECENT_DAYS * rules.DAY))]
        items = [dict(o, section="offered", value="o%d" % o["id"]) for o in offers]
        items += [dict(t, section="progress", value="t%d" % t["id"],
                       until=t["taken_at"] + rules.TASK_DAYS * rules.DAY) for t in taken]
        items += [dict(d, section="done", value=None) for d in done]
        return items

    def tasks_view(self, discord_id, page=0):
        m = self._member(discord_id)
        if m is None:
            return _view(TEXT["en"]["tasks"], TEXT["en"]["not_member"])
        lang = m["lang"] if m["lang"] in TEXT else "en"
        t = TEXT[lang]
        items = self._items(m["discord"])
        if not items:
            return _view(t["tasks"], t["none"], lang)
        pages = -(-len(items) // LIST_PAGE)
        page = min(max(0, page), pages - 1)
        shown = items[page * LIST_PAGE:(page + 1) * LIST_PAGE]
        lines, last, options = [], None, []
        for it in shown:
            if it["section"] != last:
                lines.append(("\n" if lines else "") + "**%s**" % t[it["section"]])
                last = it["section"]
            meta = "%d %s · %s" % (it["points"], t["pts"], _skill(it["skill"]))
            if it["section"] == "progress":
                meta += " · %s %s" % (t["until"], member_dm.day(it["until"]))
            elif it["section"] == "done":
                meta = "+%d %s · %s" % (it["points"], t["pts"], member_dm.day(it["done_at"]))
            lines.append("%s\n`%s`" % (_short(it["title"], 90), meta))
            if it["value"]:
                options.append({"label": _short(it["title"], 90), "value": it["value"],
                                "description": "%d %s · %s" % (it["points"], t["pts"], _skill(it["skill"]))})
        n_off = sum(1 for i in items if i["section"] == "offered")
        n_prog = sum(1 for i in items if i["section"] == "progress")
        sub = " · ".join(x for x in ((t["offered_n"] % n_off) if n_off else "",
                                     (t["progress_n"] % n_prog) if n_prog else "") if x)
        buttons = []
        if pages > 1:
            buttons = [_btn("mytasks:page:%d" % (page - 1), "◀", disabled=page == 0),
                       _btn("mytasks:page:%d" % (page + 1), "▶", disabled=page >= pages - 1)]
        select = ({"custom_id": "mytasks:pick", "placeholder": t["pick"], "options": options}
                  if options else None)
        footer = FOOTER[lang] + (" · " + t["page"] % (page + 1, pages) if pages > 1 else "")
        return _view(t["tasks"], (sub + "\n\n" if sub else "") + "\n".join(lines), lang, buttons, select, footer)

    def detail(self, discord_id, value):
        m = self._member(discord_id)
        if m is None:
            return _view(TEXT["en"]["tasks"], TEXT["en"]["not_member"])
        lang = m["lang"] if m["lang"] in TEXT else "en"
        t = TEXT[lang]
        name, kind, ref = m["discord"], value[:1], value[1:]
        if kind not in ("o", "t") or not ref.isdigit():
            return self.tasks_view(discord_id)
        with closing(self.team._connect()) as conn:
            if kind == "o":
                row = conn.execute(
                    "SELECT o.id, t.title, t.details, t.points, t.skill, NULL AS taken_at FROM task_offers o"
                    " JOIN tasks t ON t.id = o.task_id WHERE o.id = ? AND o.discord = ? AND o.state = 'offered'"
                    " AND t.state = 'open'", (int(ref), name)).fetchone()
            else:
                row = conn.execute(
                    "SELECT id, title, details, points, skill, taken_at FROM tasks WHERE id = ? AND"
                    " assignee = ? AND state = 'taken'", (int(ref), name)).fetchone()
        if row is None:
            return self.tasks_view(discord_id)
        task = dict(row)
        meta = "`%d %s · %s`" % (task["points"], t["pts"], _skill(task["skill"]))
        back = _btn("mytasks:page:0", t["back"])
        if kind == "o":
            text = "%s\n\n%s\n\n*%s*" % (meta, _short(task["details"], DETAIL_SHOWN) or t["no_text"], t["first"])
            url = self.tasks.offer_link(task["id"], name)
            buttons = [_btn("mytasks:accept:%d" % task["id"], t["accept"], "success"),
                       _btn("mytasks:decline:%d" % task["id"], t["decline"]), back]
        else:
            left = max(0, rules.TASK_DAYS - int((self.clock() - task["taken_at"]) // rules.DAY))
            until = member_dm.day(task["taken_at"] + rules.TASK_DAYS * rules.DAY)
            text = "%s\n\n%s\n\n**%s**" % (meta, _short(task["details"], DETAIL_SHOWN) or t["no_text"],
                                          t["left"] % (left, until))
            url = self.tasks.refresh_link(task["id"], name)
            buttons = [_btn("mytasks:proof:%d" % task["id"], t["proof"], "primary"), back]
        if url:
            buttons.append({"url": url, "label": t["details"], "style": "link", "disabled": False})
        return _view(task["title"], text, lang, buttons)

    def answer(self, discord_id, offer_id, accept):
        m = self._member(discord_id)
        if m is None:
            return _view(TEXT["en"]["tasks"], TEXT["en"]["not_member"])
        lang = m["lang"] if m["lang"] in TEXT else "en"
        t = TEXT[lang]
        state, task = self.tasks.answer_offer(offer_id, m["discord"], accept)
        title = task["title"] if task else "-"
        back = [_btn("mytasks:page:0", t["back"])]
        if state == "accepted":
            until = member_dm.day(self.clock() + rules.TASK_DAYS * rules.DAY)
            return _view(t["tasks"], t["took"] % (title, task["points"], until), lang, back)
        text = {"declined": t["declined"], "taken": t["taken"], "busy": t["busy"],
                                   "already": t["already"]}.get(state, t["gone"])
        return _view(t["tasks"], text % title if "%s" in text else text, lang, back)

    def submit_proof(self, discord_id, task_id, link, text):
        m = self._member(discord_id)
        if m is None or self.proofs is None:
            return _view(TEXT["en"]["tasks"], TEXT["en"]["not_member"])
        lang = m["lang"] if m["lang"] in TEXT else "en"
        t = TEXT[lang]
        back = [_btn("mytasks:page:0", t["back"])]
        raw = self.tasks.fresh_token(task_id, m["discord"])
        if raw is None:
            return _view(t["tasks"], t["e_offer"], lang, back)
        try:
            out = self.proofs.submit(raw, link, text)
        except ValueError as exc:
            return _view(t["tasks"], t.get("e_" + str(exc), t["e_state"]), lang, back)
        if out["outcome"] == "approved":
            task = self.tasks.get(task_id) or {"points": 0}
            return _view(t["tasks"], t["approved"] % task["points"], lang, back)
        return _view(t["tasks"], t["penalized" if out["outcome"] == "penalized" else "review"], lang, back)

    # /proofs (staff)

    def proofs_view(self, discord_id, page=0):
        m = self._member(discord_id)
        who = self._staff(m) if m else None
        if who is None or self.proofs is None:
            return _view("Raye Team", TEXT["en"]["not_staff"])
        lang = m["lang"] if m["lang"] in TEXT else "en"
        t = TEXT[lang]
        rows = self.proofs.list(outcome="review")
        if not rows:
            return _view(t["proofs"], t["no_proofs"], lang)
        pages = -(-len(rows) // LIST_PAGE)
        page = min(max(0, page), pages - 1)
        shown = rows[page * LIST_PAGE:(page + 1) * LIST_PAGE]
        lines, options = [], []
        for p in shown:
            task = self.tasks.get(p["task_id"]) or {"title": "?"}
            lines.append("**%s**\n`%s %s · %s`" % (_short(task["title"], 90), t["by"], p["discord"],
                                                  member_dm.day(p["at"])))
            options.append({"label": _short(task["title"], 90), "value": str(p["id"]),
                            "description": "%s %s" % (t["by"], p["discord"])})
        buttons = [_btn("mystaff:page:%d" % (page - 1), "◀", disabled=page == 0),
                   _btn("mystaff:page:%d" % (page + 1), "▶", disabled=page >= pages - 1)] if pages > 1 else []
        select = {"custom_id": "mystaff:pick", "placeholder": t["pick"], "options": options}
        return _view(t["proofs"], "\n".join(lines), lang, buttons, select)

    def proof_detail(self, discord_id, pid):
        m = self._member(discord_id)
        who = self._staff(m) if m else None
        if who is None or self.proofs is None:
            return _view("Raye Team", TEXT["en"]["not_staff"])
        lang = m["lang"] if m["lang"] in TEXT else "en"
        t = TEXT[lang]
        p = self.proofs.get(pid)
        if p is None or p["outcome"] != "review":
            return self.proofs_view(discord_id)
        task = self.tasks.get(p["task_id"]) or {"title": "?", "points": 0}
        parts = ["`%s %s · %d %s`" % (t["by"], p["discord"], task["points"], t["pts"])]
        if p["link"]:
            parts.append(p["link"])
        parts.append(_short(p["text"], 500))
        if p["reason"]:
            parts.append("*%s: %s*" % (t["ai"], _short(p["reason"], 200)))
        buttons = [_btn("mystaff:approve:%d" % pid, t["approve"], "success"),
                   _btn("mystaff:reject:%d" % pid, t["reject"], "danger"), _btn("mystaff:page:0", "◀")]
        return _view(task["title"], "\n\n".join(parts), lang, buttons)

    def decide(self, discord_id, pid, approve):
        m = self._member(discord_id)
        who = self._staff(m) if m else None
        if who is None or self.proofs is None:
            return _view("Raye Team", TEXT["en"]["not_staff"])
        lang = m["lang"] if m["lang"] in TEXT else "en"
        t = TEXT[lang]
        ok = (self.proofs.approve if approve else self.proofs.reject)(pid, who)
        if ok:
            self.record(who, "task proof " + ("approve" if approve else "reject"), None, str(pid))
        text = (t["p_ok"] if approve else t["p_no"]) if ok else t["p_gone"]
        return _view(t["proofs"], text, lang, [_btn("mystaff:page:0", "◀")])

    # /trust

    def trust(self, discord_id, page):
        m = self._member(discord_id)
        if m is None:
            return _view(TEXT["en"]["trust"], TEXT["en"]["not_member"])
        lang = m["lang"] if m["lang"] in TEXT else "en"
        t = TEXT[lang]
        name = m["discord"]
        with closing(self.team._connect()) as conn:
            member = conn.execute("SELECT score, frozen FROM members WHERE discord = ?", (name,)).fetchone()
            events = [dict(r) for r in conn.execute(
                "SELECT at, points, reason, by, source FROM member_events WHERE discord = ?"
                " AND points <> 0 ORDER BY id DESC LIMIT ?", (name, HISTORY_MAX))]
        pages = max(1, -(-len(events) // PAGE))
        page = min(max(0, page), pages - 1)
        lines = []
        for e in events[page * PAGE:(page + 1) * PAGE]:
            label = tm.source_kind(e["source"], e["by"])[0]
            lines.append("`%s` **%+d** · %s\n%s" % (member_dm.day(e["at"]), e["points"], label,
                                                    _short(e["reason"], 60)))
        head = "# %d%s" % (member["score"], " (%s)" % t["frozen"] if member["frozen"] else "")
        body = head + "\n\n" + ("\n".join(lines) if lines else t["no_points"])
        buttons = [_btn("mytrust:p:%d" % (page - 1), t["newer"], disabled=page == 0),
                   _btn("mytrust:p:%d" % (page + 1), t["older"], disabled=page >= pages - 1)] if pages > 1 else []
        footer = FOOTER[lang] + (" · " + t["page"] % (page + 1, pages) if pages > 1 else "")
        return _view(t["trust"], body, lang, buttons, None, footer)
