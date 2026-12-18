"""The words of the task DMs, in English and French, and how a deadline is shown."""

import datetime

TORONTO = "America/Toronto"
TASK_DAYS = 7
PROPOSED_LOSS = 2
ASSIGNED_MIN_LOSS = 2
LINK = "https://www.rayelinux.com/api/team/task?t="
MESSAGE_LINK = "https://discord.com/channels/@me/%s/%s"


def french(lang):
    return lang == "fr"


def fmt_date(ts):
    """A deadline as 2026-12-20 23:59 (Toronto time)."""
    try:
        from zoneinfo import ZoneInfo
        when = datetime.datetime.fromtimestamp(ts, ZoneInfo(TORONTO))
        return when.strftime("%Y-%m-%d %H:%M") + " (Toronto)"
    except Exception:                      # no time zone data on this machine
        when = datetime.datetime.fromtimestamp(ts, datetime.timezone.utc)
        return when.strftime("%Y-%m-%d %H:%M") + " UTC"


def parse_deadline(text):
    """A deadline typed by staff: a number of seconds, or 2026-12-20 [23:59] in Toronto time."""
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        return float(text)
    if not isinstance(text, str) or not text.strip():
        return None
    text = text.strip()
    if text.replace(".", "", 1).isdigit():
        return float(text)
    from zoneinfo import ZoneInfo
    for pattern in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            when = datetime.datetime.strptime(text, pattern)
        except ValueError:
            continue
        if pattern == "%Y-%m-%d":
            when = when.replace(hour=23, minute=59)
        return when.replace(tzinfo=ZoneInfo(TORONTO)).timestamp()
    raise ValueError("deadline")


def due(task, lang):
    """What the member reads for the deadline of a task."""
    fr = french(lang)
    if task.get("deadline"):
        return fmt_date(task["deadline"])
    if task.get("deadline_note"):
        return task["deadline_note"]
    if task.get("kind") == "assigned":
        return "pas d'échéance" if fr else "no deadline"
    return "%d jours après l'acceptation" % TASK_DAYS if fr else "%d days after you accept" % TASK_DAYS


def loss_for(task):
    """Points lost when the deadline is missed: 2 for a proposed task, half for an assigned one."""
    if task.get("kind") == "assigned":
        return max(ASSIGNED_MIN_LOSS, int(task["points"]) // 2)
    return PROPOSED_LOSS


def points(n):
    return "%d point%s" % (n, "" if n == 1 else "s")


def cut(text, limit):
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0] + "…"
