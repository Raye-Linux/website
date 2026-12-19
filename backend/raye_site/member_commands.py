"""/tasks and /trust of the Raye Linux bot: the member's own tasks and Trust Score history.

Answers are views (title, description, footer, buttons) the gateway turns into one
ephemeral embed. Everything is looked up by the Discord id the interaction carries,
so a member only ever sees their own data."""

import re
from contextlib import closing

from . import member_dm
from . import task_rules as rules
from . import team as tm

PAGE = 10
HISTORY_MAX = 100
OFFERS_SHOWN = 4
RECENT_DAYS = 30
DETAILS_SHOWN = 280
NOT_MEMBER = "You are not in the Raye Team."
ID = re.compile(r"[0-9]{1,25}")


def _view(title, description, footer="Only you see this", buttons=()):
    return {"title": title, "description": description, "footer": footer, "buttons": list(buttons)}


def _short(text, n):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0] + "…"


class Commands:
    def __init__(self, tasks):
        self.tasks = tasks
        self.team = tasks.team
        self.clock = tasks.clock

    def _name(self, discord_id):
        with closing(self.team._connect()) as conn:
            row = conn.execute("SELECT discord FROM members WHERE discord_id = ? AND"
                               " status = 'active'", (discord_id,)).fetchone()
        return row[0] if row else None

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
                return self.tasks_view(who)
            if action == "trust":
                return self.trust(who, int(body.get("page") or 0))
            if action in ("accept", "decline"):
                return self.answer(who, int(body.get("offer")), action == "accept")
        except (TypeError, ValueError):
            return None
        return None

    # /tasks

    def tasks_view(self, discord_id):
        name = self._name(discord_id)
        if name is None:
            return _view("Your tasks", NOT_MEMBER)
        now = self.clock()
        with closing(self.team._connect()) as conn:
            offers = [dict(r) for r in conn.execute(
                "SELECT o.id, t.title, t.details, t.points FROM task_offers o"
                " JOIN tasks t ON t.id = o.task_id WHERE o.discord = ? AND o.state = 'offered'"
                " AND t.state = 'open' ORDER BY o.id DESC LIMIT ?", (name, OFFERS_SHOWN))]
            taken = [dict(r) for r in conn.execute(
                "SELECT id, title, points, taken_at FROM tasks WHERE state = 'taken' AND"
                " assignee = ? ORDER BY taken_at", (name,))]
            done = [dict(r) for r in conn.execute(
                "SELECT title, points, done_at FROM tasks WHERE state = 'done' AND assignee = ?"
                " AND done_at > ? ORDER BY done_at DESC LIMIT 5",
                (name, now - RECENT_DAYS * rules.DAY))]
        parts, buttons = [], []
        if offers:
            lines = []
            for i, o in enumerate(offers, 1):
                lines.append("**%d. %s** (%d points)\n%s" % (
                    i, o["title"], o["points"], _short(o["details"], DETAILS_SHOWN) or "No details."))
                tag = "" if len(offers) == 1 else " %d" % i
                buttons.append({"custom_id": "mytasks:accept:%d" % o["id"], "label": "Accept" + tag,
                                "style": "success", "disabled": False})
                buttons.append({"custom_id": "mytasks:decline:%d" % o["id"],
                                "label": "Decline" + tag, "style": "secondary", "disabled": False})
            parts.append("**Offered to you**\nThe first person who accepts takes it.\n\n"
                         + "\n\n".join(lines))
        if taken:
            lines = []
            for t in taken:
                left = max(0, rules.TASK_DAYS - int((now - t["taken_at"]) // rules.DAY))
                lines.append("**%s** (%d points): %d days left, until %s" % (
                    t["title"], t["points"], left,
                    member_dm.day(t["taken_at"] + rules.TASK_DAYS * rules.DAY)))
                url = self.tasks.refresh_link(t["id"], name)
                if url:
                    buttons.append({"url": url, "label": "Task page", "style": "link",
                                    "disabled": False})
            parts.append("**Taken**\n" + "\n".join(lines))
        if done:
            parts.append("**Done recently**\n" + "\n".join(
                "%s (+%d points, %s)" % (d["title"], d["points"], member_dm.day(d["done_at"]))
                for d in done))
        return _view("Your tasks", "\n\n".join(parts) or "No tasks right now. New ones show up here.",
                     buttons=buttons[:5])

    def answer(self, discord_id, offer_id, accept):
        name = self._name(discord_id)
        if name is None:
            return _view("Your tasks", NOT_MEMBER)
        state, task = self.tasks.answer_offer(offer_id, name, accept)
        title = task["title"] if task else "this task"
        if state == "accepted":
            until = member_dm.day(self.clock() + rules.TASK_DAYS * rules.DAY)
            text = ("You took **%s** (%d points). You have 7 days, until %s. Open it again with "
                    "/tasks." % (title, task["points"], until))
        elif state == "declined":
            text = "Declined **%s**. It stays open for the others." % title
        elif state == "taken":
            text = "**%s** was already taken by someone else. Another one will come." % title
        elif state == "busy":
            text = "Finish your current task first, then you can take **%s**." % title
        else:
            text = "This offer is no longer available."
        return _view("Your tasks", text)

    # /trust

    def trust(self, discord_id, page):
        name = self._name(discord_id)
        if name is None:
            return _view("Trust Score", NOT_MEMBER)
        with closing(self.team._connect()) as conn:
            member = conn.execute("SELECT score, frozen FROM members WHERE discord = ?",
                                  (name,)).fetchone()
            events = [dict(r) for r in conn.execute(
                "SELECT at, points, reason, by, source FROM member_events WHERE discord = ?"
                " AND points <> 0 ORDER BY id DESC LIMIT ?", (name, HISTORY_MAX))]
        pages = max(1, -(-len(events) // PAGE))
        page = min(max(0, page), pages - 1)
        lines = []
        for e in events[page * PAGE:(page + 1) * PAGE]:
            label = tm.source_kind(e["source"], e["by"])[0]
            lines.append("`%s` **%+d** %s: %s" % (member_dm.day(e["at"]), e["points"], label,
                                                    _short(e["reason"], 70)))
        head = "Your Trust Score: **%d**%s" % (member["score"], " (frozen)" if member["frozen"] else "")
        body = head + "\n\n" + ("\n".join(lines) if lines else "No points yet.")
        buttons = [{"custom_id": "mytrust:p:%d" % (page - 1), "label": "Newer",
                    "style": "secondary", "disabled": page == 0},
                   {"custom_id": "mytrust:p:%d" % (page + 1), "label": "Older",
                    "style": "secondary", "disabled": page >= pages - 1}] if pages > 1 else []
        return _view("Trust Score", body, "Page %d/%d · only you see this" % (page + 1, pages), buttons)
