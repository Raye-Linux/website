"""Task and Trust Score messages are one short dated line; the details live in the
/tasks and /trust commands of the Raye Linux bot (DMs and server, only the member's own data)."""

import sqlite3
import unittest
from contextlib import closing

from raye_site import applications as apps
from raye_site import grants, member_commands, member_dm, task_rules
from raye_site import tasks as tk
from raye_site import team as tm

from helpers import Clock, TempDir, make_config

DAY = "Jan 15"       # the test clock starts on 2027-01-15 (UTC)


class FakeDiscord:
    def __init__(self):
        self.sent = []

    def find(self, name):
        return None

    def dm(self, user, text):
        self.sent.append((user, text, None))
        return True

    def dm_rich(self, user, text, extra):
        self.sent.append((user, text, extra))
        return True


class Base(unittest.TestCase):
    def setUp(self):
        self.tmpctx = TempDir()
        self.tmp = self.tmpctx.__enter__()
        self.clock = Clock()
        self.config = make_config(self.tmp)
        self.store = apps.Store(self.config.db_path, self.clock)
        self.store.init()
        self.team = tm.Team(self.store, self.clock, ai=lambda a: None)
        self.team.init()
        self.tasks = tk.Tasks(self.team)
        self.tasks.init()
        task_rules.Rules(self.tasks).init()
        for name, uid in (("dev.one", "111"), ("dev.two", "222")):
            self.assertTrue(self.team.add_member(name, name.replace(".", "") + "@example.org",
                                                 "developer", "owner"))
            with self.store._connect() as conn, conn:
                conn.execute("UPDATE members SET discord_id = ? WHERE discord = ?", (uid, name))
        self.discord = FakeDiscord()

    def tearDown(self):
        self.tmpctx.__exit__(None, None, None)

    def run_notices(self):
        conn = sqlite3.connect(self.config.db_path)
        conn.row_factory = sqlite3.Row
        with closing(conn):
            rows = conn.execute("SELECT g.*, m.discord_id FROM grants g JOIN members m ON"
                                " m.discord = g.discord WHERE g.kind = 'notice' AND"
                                " g.state = 'pending' ORDER BY g.id").fetchall()
            for g in rows:
                grants._notice(conn, self.config.db_path, g, self.discord, self.clock)

    def task(self, **over):
        fields = {"title": "Translate the Store page", "details": "A long description " * 20,
                  "skill": "developer", "points": 5}
        fields.update(over)
        return self.tasks.create(by="owner", **fields)

    def texts(self):
        return [t for _, t, _ in self.discord.sent]


class TextTests(unittest.TestCase):
    def test_day_is_month_and_day(self):
        self.assertEqual(member_dm.day(1_800_000_000), DAY)
        self.assertEqual(member_dm.day(1_800_000_000 + 86400 * 20), "Feb 4")

    def test_task_added_line(self):
        self.assertEqual(member_dm.task_added(1_800_000_000),
                         "New task added to your task list (%s). Use /tasks to see it." % DAY)

    def test_points_lines(self):
        self.assertEqual(member_dm.points(2, "GitHub pull request", 1_800_000_000),
                         "Trust Score +2 (%s): GitHub pull request. Use /trust for your history." % DAY)
        self.assertEqual(member_dm.points(-3, "Task not done", 1_800_000_000),
                         "Trust Score -3 (%s): Task not done. Use /trust for your history." % DAY)

    def test_reminder_rules_late_lines_point_to_tasks(self):
        for line in (member_dm.task_reminder(1_800_000_000), member_dm.task_rules(1_800_000_000),
                     member_dm.task_late(1_800_000_000)):
            self.assertIn("(%s)" % DAY, line)
            self.assertIn("/tasks", line)
            self.assertLess(len(line), 160)
            self.assertNotIn("\n", line)


class NoticeTests(Base):
    def test_new_task_notice_is_one_plain_line_without_the_task_text(self):
        self.task()
        self.tasks.offer(1, "owner")
        self.run_notices()
        self.assertEqual(len(self.discord.sent), 2)
        for _, text, extra in self.discord.sent:
            self.assertEqual(text, "New task added to your task list (%s). Use /tasks to see it." % DAY)
            self.assertIsNone(extra)

    def test_offer_secret_is_forgotten_after_the_notice(self):
        self.task()
        self.tasks.offer(1, "owner")
        self.run_notices()
        with self.store._connect() as conn:
            self.assertEqual([r[0] for r in conn.execute("SELECT secret FROM task_offers")],
                             [None, None])

    def test_daily_reminder_and_rules_and_late_are_short(self):
        self.task()
        self.tasks.offer(1, "owner")
        with self.store._connect() as conn, conn:
            conn.execute("UPDATE tasks SET state='taken', assignee='dev.one', taken_at=?",
                         (self.clock() - 25 * 3600,))
            conn.execute("UPDATE grants SET state='done'")
        rules = task_rules.Rules(self.tasks)
        rules.remind_daily()
        rules.tell_holders()
        self.run_notices()
        self.clock.advance(8 * 86400)
        rules.sweep()
        with self.store._connect() as conn, conn:
            conn.execute("UPDATE grants SET state='done' WHERE value LIKE 'task:%'")
        self.run_notices()
        texts = self.texts()
        self.assertGreaterEqual(len(texts), 3)
        for text in texts:
            self.assertIn("/", text)
            self.assertLess(len(text), 160)
            self.assertNotIn("**", text)
        self.assertTrue(any("/tasks" in t for t in texts))

    def test_points_notice_for_a_github_pr_but_not_for_discord_activity(self):
        self.team.add_event("dev.one", 2, "Merged pull request", "github", source="gh-pr:apps#5")
        self.team.add_event("dev.one", 1, "Active in chat", "discord", source="discord:1/2/3")
        self.run_notices()
        self.assertEqual(self.texts(),
                         ["Trust Score +2 (%s): GitHub pull request. Use /trust for your history." % DAY])

    def test_points_notice_for_staff_points(self):
        self.team.add_event("dev.one", -4, "Rude in the channel", "staff.name")
        self.run_notices()
        self.assertEqual(self.texts(),
                         ["Trust Score -4 (%s): Staff. Use /trust for your history." % DAY])


class CommandTests(Base):
    def setUp(self):
        super().setUp()
        self.cmd = member_commands.Commands(self.tasks)

    def test_a_non_member_gets_the_short_answer(self):
        for view in (self.cmd.tasks_view("999"), self.cmd.trust("999", 0)):
            self.assertEqual(view["description"], "You are not in the Raye Team.")
            self.assertEqual(view["buttons"], [])

    def test_a_revoked_member_is_not_in_the_team(self):
        with self.store._connect() as conn, conn:
            conn.execute("UPDATE members SET status='revoked' WHERE discord='dev.one'")
        self.assertEqual(self.cmd.tasks_view("111")["description"], "You are not in the Raye Team.")

    def test_tasks_lists_offers_with_accept_and_decline(self):
        self.task(title="Offered thing")
        self.tasks.offer(1, "owner")
        view = self.cmd.tasks_view("111")
        self.assertIn("Offered thing", view["description"])
        self.assertEqual([b["custom_id"] for b in view["buttons"]],
                         ["mytasks:accept:1", "mytasks:decline:1"])
        self.assertEqual([b["label"] for b in view["buttons"]], ["Accept", "Decline"])

    def test_tasks_shows_only_the_members_own(self):
        self.task(title="Offered thing")
        self.tasks.offer(1, "owner", only=["dev.two"])
        view = self.cmd.tasks_view("111")
        self.assertNotIn("Offered thing", view["description"])
        self.assertEqual(view["buttons"], [])

    def test_accept_takes_the_task_with_its_deadline(self):
        self.task(title="Offered thing")
        self.tasks.offer(1, "owner")
        view = self.cmd.answer("111", 1, True)
        self.assertIn("Offered thing", view["description"])
        self.assertIn("7 days", view["description"])
        self.assertEqual(self.tasks.get(1)["assignee"], "dev.one")
        self.assertEqual(self.cmd.tasks_view("222")["buttons"], [])      # the other offer is closed
        self.assertIn("days left", self.cmd.tasks_view("111")["description"])

    def test_decline_closes_only_that_offer(self):
        self.task()
        self.tasks.offer(1, "owner")
        self.assertIn("declined", self.cmd.answer("111", 1, False)["description"].lower())
        self.assertEqual(self.tasks.get(1)["state"], "open")
        self.assertEqual(len(self.cmd.tasks_view("222")["buttons"]), 2)

    def test_nobody_answers_someone_elses_offer(self):
        self.task()
        self.tasks.offer(1, "owner", only=["dev.two"])
        view = self.cmd.answer("111", 1, True)
        self.assertEqual(self.tasks.get(1)["state"], "open")
        self.assertIn("no longer", view["description"])

    def test_done_task_is_listed_as_recent(self):
        self.task(title="Offered thing")
        self.tasks.offer(1, "owner")
        self.cmd.answer("111", 1, True)
        self.tasks.set_state(1, "done", "owner")
        self.assertIn("Done recently", self.cmd.tasks_view("111")["description"])

    def test_trust_shows_score_and_dated_history_with_paging(self):
        for i in range(25):
            self.team.add_event("dev.one", 1, "Reason %d" % i, "github",
                                source="gh-pr:apps#%d" % (i + 1))
        first = self.cmd.trust("111", 0)
        self.assertIn("Trust Score", first["title"])
        lines = [l for l in first["description"].split("\n") if l.startswith("`")]
        self.assertEqual(len(lines), member_commands.PAGE)
        self.assertIn(DAY, lines[0])
        self.assertIn("+1", lines[0])
        self.assertIn("GitHub pull request", lines[0])
        self.assertEqual([b["custom_id"] for b in first["buttons"]],
                         ["mytrust:p:-1", "mytrust:p:1"])
        self.assertTrue(first["buttons"][0]["disabled"])
        self.assertFalse(first["buttons"][1]["disabled"])
        last = self.cmd.trust("111", 2)
        self.assertTrue(last["buttons"][1]["disabled"])
        self.assertEqual(len([l for l in last["description"].split("\n") if l.startswith("`")]), 5)

    def test_trust_page_is_clamped(self):
        self.assertIn("1/1", self.cmd.trust("111", 99)["footer"])

    def test_trust_of_a_member_without_history(self):
        self.assertIn("No points yet", self.cmd.trust("111", 0)["description"])


class RouteTests(Base):
    def test_the_route_answers_by_action_and_refuses_the_rest(self):
        self.task()
        self.tasks.offer(1, "owner")
        cmd = member_commands.Commands(self.tasks)
        self.assertIn("Translate", cmd.handle({"action": "tasks", "discord_id": "111"})["description"])
        self.assertIn("Trust Score", cmd.handle({"action": "trust", "discord_id": "111"})["title"])
        self.assertIn("days", cmd.handle({"action": "accept", "discord_id": "111", "offer": 1})["description"])
        self.assertIsNone(cmd.handle({"action": "boom", "discord_id": "111"}))
        self.assertIsNone(cmd.handle({"action": "tasks", "discord_id": "x; drop"}))
