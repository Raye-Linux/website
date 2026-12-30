"""What a member's tasks and Trust Score are made of, read the same way by the Discord bot
(member_commands.py) and the private page (member_page.py)."""

from contextlib import closing

from . import task_rules as rules
from . import team as tm

HISTORY_MAX = 100
RECENT_DAYS = 30
DONE_SHOWN = 5


def items(team, name, now):
    """Offered, in progress and recently done tasks of a member, newest first inside each part."""
    with closing(team._connect()) as conn:
        offers = [dict(r) for r in conn.execute(
            "SELECT o.id, t.title, t.points, t.skill FROM task_offers o JOIN tasks t ON t.id = o.task_id"
            " WHERE o.discord = ? AND o.state = 'offered' AND t.state = 'open' ORDER BY o.id DESC", (name,))]
        taken = [dict(r) for r in conn.execute(
            "SELECT id, title, points, skill, taken_at FROM tasks WHERE state = 'taken' AND assignee = ?"
            " ORDER BY taken_at", (name,))]
        done = [dict(r) for r in conn.execute(
            "SELECT id, title, points, skill, done_at FROM tasks WHERE state = 'done' AND assignee = ?"
            " AND done_at > ? ORDER BY done_at DESC LIMIT ?", (name, now - RECENT_DAYS * rules.DAY, DONE_SHOWN))]
    out = [dict(o, section="offered", value="o%d" % o["id"]) for o in offers]
    out += [dict(t, section="progress", value="t%d" % t["id"],
                 until=t["taken_at"] and t["taken_at"] + rules.TASK_DAYS * rules.DAY) for t in taken]
    out += [dict(d, section="done", value=None) for d in done]
    return out


def task_detail(team, name, kind, ref):
    """The offered ('o', offer id) or taken ('t', task id) task of this member, or None."""
    if kind not in ("o", "t") or not str(ref).isdigit():
        return None
    with closing(team._connect()) as conn:
        if kind == "o":
            row = conn.execute(
                "SELECT o.id, t.title, t.details, t.points, t.skill, NULL AS taken_at FROM task_offers o"
                " JOIN tasks t ON t.id = o.task_id WHERE o.id = ? AND o.discord = ? AND o.state = 'offered'"
                " AND t.state = 'open'", (int(ref), name)).fetchone()
        else:
            row = conn.execute(
                "SELECT id, title, details, points, skill, taken_at FROM tasks WHERE id = ? AND"
                " assignee = ? AND state = 'taken'", (int(ref), name)).fetchone()
    return dict(row) if row else None


def trust_page(team, name, page, per_page):
    """{score, frozen, rows: [{at, points, label, reason}], page, pages} of one history page."""
    with closing(team._connect()) as conn:
        member = conn.execute("SELECT score, frozen FROM members WHERE discord = ?", (name,)).fetchone()
        events = [dict(r) for r in conn.execute(
            "SELECT at, points, reason, by, source FROM member_events WHERE discord = ?"
            " AND points <> 0 ORDER BY id DESC LIMIT ?", (name, HISTORY_MAX))]
    pages = max(1, -(-len(events) // per_page))
    page = min(max(0, page), pages - 1)
    rows = [{"at": e["at"], "points": e["points"], "reason": e["reason"],
             "label": tm.source_kind(e["source"], e["by"])[0]}
            for e in events[page * per_page:(page + 1) * per_page]]
    return {"score": member["score"], "frozen": bool(member["frozen"]), "rows": rows,
            "page": page, "pages": pages}
