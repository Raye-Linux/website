"""The DMs about tasks and points: one short dated line, the details are in /tasks and /trust."""

import time


def day(ts):
    t = time.gmtime(ts)
    return "%s %d" % (time.strftime("%b", t), t.tm_mday)


def task_added(ts):
    return "New task added to your task list (%s). Use /tasks to see it." % day(ts)


def task_reminder(ts):
    return "Task reminder (%s): you still have a task to finish. Use /tasks to see it." % day(ts)


def task_rules(ts):
    return ("Task rule (%s): a task must be done within 7 days. Use /tasks to see yours."
            % day(ts))


def task_late(ts):
    return ("A task was taken off your list (%s) and its points removed. Use /tasks and /trust "
            "for details." % day(ts))


def points(amount, label, ts):
    label = " ".join(str(label).split())[:80].rstrip(" .")
    return "Trust Score %+d (%s): %s. Use /trust for your history." % (amount, day(ts), label)
