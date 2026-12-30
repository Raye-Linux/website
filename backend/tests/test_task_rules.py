"""Tasks that go quiet: after a week the points go, the task goes to someone
else (never the same person) and the member is told why. Finished tasks are
posted in the team chat. A second AI can only make approvals stricter."""

import unittest

from raye_site import task_proof as tp
from raye_site import task_rules as tr

from test_team_org import Base

DAY = 86400


class Chat:
    def __init__(self):
        self.posts = []

    def call(self, method, path, body=None):
        self.posts.append((path, body["content"]))
        return 200, {}


class RulesTests(Base):
    def setUp(self):
        super().setUp()
        for n in ("dev.one", "dev.two", "dev.three"):
            self.add(n, "developer")
        with self.store._connect() as conn, conn:
            conn.execute("UPDATE members SET score = 40")
        self.rules = tr.Rules(self.tasks)
        self.rules.init()

    def take(self, who, title="Translate the Store page", points=5):
        tid = self.tasks.create(title, "40 strings", "developer", points, "owner")
        self.tasks.offer(tid, "owner", only=[who])
        token = self.rows("SELECT secret FROM task_offers WHERE task_id = ? AND discord = ?",
                          tid, who)[0]["secret"]
        self.assertEqual(self.tasks.answer(token, True)[0], "accepted")
        return tid

    def score(self, who):
        return self.team.member(who)["score"]

    def notices(self, kind):
        return self.rows("SELECT discord, value FROM grants WHERE value LIKE ?", kind + ":%")

    def test_a_task_untouched_for_a_week_is_taken_back(self):
        tid = self.take("dev.one", points=5)
        self.clock.now += 8 * DAY
        out = self.rules.sweep()
        self.assertEqual(out, [tid])
        task = self.tasks.get(tid)
        self.assertEqual((task["state"], task["assignee"]), ("open", None))
        self.assertEqual(self.score("dev.one"), 35)

    def test_nobody_is_late_before_the_end_of_a_pause(self):
        tid = self.take("dev.one", points=5)
        with self.store._connect() as conn, conn:
            conn.execute("INSERT INTO team_settings VALUES ('late_pause_until', ?)", (str(self.clock.now + 10 * DAY),))
        self.clock.now += 9 * DAY
        self.assertEqual(self.rules.sweep(), [])
        self.assertEqual(self.score("dev.one"), 40)
        self.clock.now += 2 * DAY
        self.assertEqual(self.rules.sweep(), [tid])

    def test_a_task_whose_proof_waits_for_staff_is_left_alone(self):
        self.take("dev.one", points=5)
        with self.store._connect() as conn, conn:
            conn.execute("INSERT INTO task_proofs (task_id, discord, text, at) SELECT id, assignee, 'done', 1 FROM tasks")
        self.clock.now += 8 * DAY
        self.assertEqual(self.rules.sweep(), [])
        self.assertEqual(self.score("dev.one"), 40)
        with self.store._connect() as conn, conn:
            conn.execute("UPDATE task_proofs SET outcome = 'rejected'")
        self.assertEqual(len(self.rules.sweep()), 1)

    def test_one_reminder_a_day_while_the_task_is_held(self):
        tid = self.take("dev.one")
        self.assertEqual(self.rules.remind_daily(), 0)          # not on the day it was taken
        self.clock.now += DAY
        self.assertEqual(self.rules.remind_daily(), 1)
        self.assertEqual(self.rules.remind_daily(), 0)          # once a day
        self.clock.now += DAY
        self.assertEqual(self.rules.remind_daily(), 1)
        values = [n["value"] for n in self.notices("task-reminder")]
        self.assertEqual(values, ["task-reminder:%d" % tid] * 2)
        text = tr.notice_text(values[0], self.rules)
        self.assertIn("reminder", text.lower())
        self.assertIn("/tasks", text)

    def test_somebody_removed_from_the_team_loses_the_task_and_hears_nothing(self):
        tid = self.take("dev.one")
        self.clock.now += DAY
        self.assertTrue(self.team.revoke("dev.one", "owner", "left"))
        score = self.score("dev.one")
        self.assertEqual(self.rules.remind_daily(), 0)
        self.assertEqual(self.rules.tell_holders(), 0)
        self.assertEqual(self.rules.release_removed(), [tid])
        self.assertEqual(self.rules.release_removed(), [])
        task = self.tasks.get(tid)
        self.assertEqual((task["state"], task["assignee"]), ("open", None))
        self.assertEqual(self.score("dev.one"), score)          # no points taken for it
        asked = [r["discord"] for r in self.rows("SELECT discord FROM task_offers WHERE task_id = ?"
                                                 " AND state = 'offered'", tid)]
        self.assertEqual(sorted(asked), ["dev.three", "dev.two"])

    def test_a_reminder_already_waiting_is_not_sent_after_the_removal(self):
        tid = self.take("dev.one")
        self.team.revoke("dev.one", "owner", "left")
        self.assertIsNone(tr.notice_text("task-reminder:%d" % tid, self.rules))

    def test_the_task_of_an_active_member_or_the_owner_is_not_released(self):
        self.take("dev.one")
        with self.store._connect() as conn, conn:
            conn.execute("INSERT INTO tasks (title, details, skill, points, state, assignee, created_by,"
                         " created_at, taken_at) SELECT 'Mine', details, skill, points, state, 'owner',"
                         " created_by, created_at, taken_at FROM tasks")
        self.assertEqual(self.rules.release_removed(), [])

    def test_a_task_inside_the_week_is_left_alone(self):
        tid = self.take("dev.one")
        self.clock.now += 6 * DAY
        self.assertEqual(self.rules.sweep(), [])
        self.assertEqual(self.tasks.get(tid)["assignee"], "dev.one")
        self.assertEqual(self.score("dev.one"), 40)

    def test_it_goes_to_others_never_back_to_the_same_person(self):
        tid = self.take("dev.one")
        self.clock.now += 8 * DAY
        self.rules.sweep()
        offered = {o["discord"]: o["state"] for o in self.tasks.offers(tid)}
        self.assertEqual(offered["dev.one"], "closed")
        self.assertEqual(offered["dev.two"], "offered")
        self.assertEqual(offered["dev.three"], "offered")
        self.assertEqual(self.tasks.offer(tid, "owner"), [])        # nobody new, and not dev.one
        token = self.rows("SELECT token_hash FROM task_offers WHERE discord = 'dev.one'")
        self.assertTrue(token)

    def test_the_old_assignee_cannot_send_a_proof_or_take_it_again(self):
        tid = self.take("dev.one")
        raw = self.rows("SELECT secret FROM task_offers WHERE discord = 'dev.one'")[0]["secret"] \
            or None
        self.clock.now += 8 * DAY
        self.rules.sweep()
        self.assertEqual(self.tasks.check(raw)[0] if raw else "closed", "closed")

    def test_the_member_is_warned_with_the_reason(self):
        tid = self.take("dev.one", title="Translate the Store page", points=5)
        self.clock.now += 8 * DAY
        self.rules.sweep()
        notice = self.notices("task-late")
        self.assertEqual([n["discord"] for n in notice], ["dev.one"])
        text = tr.notice_text(notice[0]["value"], self.rules)
        for part in ("taken off your list", "/tasks", "/trust"):
            self.assertIn(part, text)

    def test_a_late_task_costs_all_of_its_points(self):
        for points in (15, 25, 40):
            with self.team._connect() as conn, conn:
                conn.execute("UPDATE members SET score = 90 WHERE discord = 'dev.one'")
            tid = self.take("dev.one", title="Test it %d" % points, points=min(points, 25))
            self.tasks.set_points(tid, points)
            self.clock.advance(8 * DAY)
            self.assertEqual(self.rules.sweep(), [tid])
            self.assertEqual(self.team.member("dev.one")["score"], 90 - points)

    def test_the_sweep_runs_once_per_task(self):
        self.take("dev.one")
        self.clock.now += 8 * DAY
        self.rules.sweep()
        self.rules.sweep()
        self.assertEqual(self.score("dev.one"), 35)
        self.assertEqual(len(self.notices("task-late")), 1)

    def test_those_who_hold_a_task_hear_about_the_rule_once(self):
        a, b = self.take("dev.one"), self.take("dev.two", title="Another job for the team")
        self.assertEqual(self.rules.tell_holders(), 2)
        self.assertEqual(self.rules.tell_holders(), 0)
        self.assertEqual(sorted(n["discord"] for n in self.notices("task-rules")),
                         ["dev.one", "dev.two"])
        text = tr.notice_text(self.notices("task-rules")[0]["value"], self.rules)
        for part in ("7 days", "/tasks"):
            self.assertIn(part, text)

    def test_a_finished_task_is_posted_in_the_team_chat_once(self):
        old = self.take("dev.two", title="Old finished job")
        self.tasks.set_state(old, "done", "owner")
        chat = Chat()
        self.assertEqual(self.rules.announce(chat, "555"), 0)           # before the first run: not posted
        self.clock.now += 60
        tid = self.take("dev.one", points=5)
        self.tasks.set_state(tid, "done", "owner")
        self.assertEqual(self.rules.announce(chat, "555"), 1)
        self.assertEqual(self.rules.announce(chat, "555"), 0)
        path, text = chat.posts[0]
        self.assertEqual(path, "/channels/555/messages")
        self.assertIn("Translate the Store page", text)
        self.assertIn("dev.one", text)

    def test_no_channel_no_post(self):
        chat = Chat()
        self.assertEqual(self.rules.announce(chat, None), 0)
        self.assertEqual(chat.posts, [])


class SecondOpinionTests(unittest.TestCase):
    DONE = {"verdict": "done", "confidence": 0.95, "reason": "ok"}
    NOT = {"verdict": "not_done", "confidence": 0.9, "reason": "no"}

    def test_both_must_say_done(self):
        out = tp.combine(self.DONE, {"verdict": "done", "confidence": 0.9, "reason": "yes"}, True)
        self.assertEqual((out["verdict"], out["confidence"]), ("done", 0.9))

    def test_a_disagreement_goes_to_a_human(self):
        for other in (self.NOT, {"verdict": "unsure", "confidence": 0.5, "reason": ""}):
            self.assertEqual(tp.combine(self.DONE, other, True)["verdict"], "unsure")

    def test_a_second_ai_that_does_not_answer_means_a_human_looks(self):
        self.assertEqual(tp.combine(self.DONE, None, True)["verdict"], "unsure")

    def test_without_a_second_ai_the_local_one_decides(self):
        self.assertEqual(tp.combine(self.DONE, None, False), self.DONE)

    def test_the_second_ai_never_turns_a_no_into_a_yes(self):
        out = tp.combine(self.NOT, self.DONE, True)
        self.assertNotEqual(out["verdict"], "done")

    def test_only_task_text_leaves_for_the_second_ai(self):
        sent = {}

        def opener(req, timeout=0):
            sent["body"] = req.data
            sent["auth"] = req.get_header("Authorization")

            class R:
                def read(self, n=0):
                    return b'{"choices":[{"message":{"content":"{\\"verdict\\":\\"done\\",\\"confidence\\":0.9}"}}]}'

                def __enter__(self): return self

                def __exit__(self, *a): return False
            return R()

        class O:
            def open(self, req, timeout=0):
                return opener(req, timeout)
        shown = {"task": {"title": "T", "details": "D"}, "checked_link_data": None, "member_text": "m"}
        out = tp.second_verdict("KEY", "model-x", shown, opener=O())
        self.assertEqual(out["verdict"], "done")
        self.assertEqual(sent["auth"], "Bearer KEY")
        self.assertNotIn(b"dev.one", sent["body"])


if __name__ == "__main__":
    unittest.main()
