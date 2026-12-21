"""The joke warnings of 18 December are given back exactly, once, and nothing else is."""

import contextlib
import io
import json
import unittest
from contextlib import closing

from raye_site import sanctions as sc
from raye_site import score_review as sr
from raye_site import tasks as tk
from raye_site import task_proof as tp

from test_sanctions import OWNER, SanctionCase

NIGHT = sr.stamp("2026-12-18T23:25")


class ReviewCase(SanctionCase):
    def setUp(self):
        super().setUp()
        self.clock.now = float(NIGHT + 2 * 86400)
        self.since = sc.START

    def count(self, id, user, moderator, points, at=NIGHT, kind="warn", n=1):
        """What the old code did: the sanction is in the file and its points are gone."""
        if n == 1:
            self.give(id, kind, user, moderator, at)
        if points:
            name = next(m["discord"] for m in self.team.members() if m["discord_id"] == user)
            self.team.add_event(name, -points, "Rule broken (%s): spam" % kind, "moderation",
                                source="sanction:%s#%d" % (id, n))

    def night(self):
        for i in range(17):
            self.count("o%d" % i, OWNER, "21", 2, NIGHT + i)
        for i in range(5):                                      # still queued
            self.count("q%d" % i, OWNER, "22", 0, NIGHT + 100 + i)
        for i in range(3):
            self.count("m%d" % i, "21", OWNER, 2, NIGHT + i)
        self.count("oops", "22", "22", 2, sr.stamp("2026-12-12T10:00"))
        self.count("real1", "11", "21", 2, sr.stamp("2026-12-12T10:00"))
        self.count("real2", "11", "21", 10, sr.stamp("2026-12-15T10:00"), "ban")
        self.count("real2", "11", "21", 5, kind="ban", n=2)
        self.count("real3", "23", "21", 4, NIGHT + 5, "timeout")
        self.count("real4", "23", "21", 2, sr.stamp("2026-12-14T10:00"))
        with open(self.file, "w") as f:
            json.dump({"sanctions": self.items}, f)

    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(sr.main([*args, "--db", self.db, "--file", self.file]), 0)
        return out.getvalue()

    def scores(self):
        return [self.score(n) for n in ("chief", "mod", "boss", "bad", "crew")]


class RefundTests(ReviewCase):
    def test_a_dry_run_shows_the_amounts_and_changes_nothing(self):
        self.night()
        before = open(self.db, "rb").read()
        out = self.run_cli("refund")
        self.assertIn("chief: +34 points (17 warnings that cost points, 5 stopped before)", out)
        self.assertIn("mod: +6 points", out)
        self.assertIn("boss: +2 points", out)
        self.assertIn("dry run, nothing changed: 42 points to 3 people", out)
        self.assertEqual(open(self.db, "rb").read(), before)

    def test_the_exact_points_come_back_in_one_event_each_and_only_once(self):
        self.night()
        self.assertEqual(self.scores(), [16, 44, 48, 33, 44])
        self.run_cli("refund", "--apply")
        self.assertEqual(self.scores(), [50, 50, 50, 33, 44])
        self.assertIn("GIVEN BACK: 0 points to 0 people", self.run_cli("refund", "--apply"))
        self.assertEqual(self.scores(), [50, 50, 50, 33, 44])
        back = [e for e in self.team.member("chief")["events"] if e["points"] > 0]
        self.assertEqual([(e["points"], e["reason"], e["kind"]) for e in back], [(34, sr.REASON, "Sanction")])

    def test_nothing_is_taken_or_waits_afterwards(self):
        self.night()
        self.run_cli("refund", "--apply")
        after = self.scores()
        for _ in range(4):
            self.run_once()
            self.clock.advance(86401)
        self.assertEqual(self.scores(), after)
        waiting = [r["id"] for r in sc.Sanctions(self.team).list("waiting")]
        self.assertEqual(waiting, [])

    def test_points_taken_after_a_first_refund_are_given_back_by_the_next(self):
        self.night()
        self.run_cli("refund", "--apply")
        self.count("late", OWNER, "21", 2, NIGHT + 300)
        with open(self.file, "w") as f:
            json.dump({"sanctions": self.items}, f)
        self.assertIn("chief: +2 points", self.run_cli("refund", "--apply"))
        self.assertEqual(self.score("chief"), 50)

    def test_a_frozen_score_or_one_that_reached_zero_waits_for_a_look(self):
        with self.store._connect() as conn:
            conn.execute("UPDATE members SET score = 3 WHERE discord = 'mod'")
        self.night()
        with self.store._connect() as conn:
            conn.execute("UPDATE members SET frozen = 1 WHERE discord = 'boss'")
        out = self.run_cli("refund", "--apply")
        self.assertIn("LOOK FIRST: the score reached 0 (then --include mod)", out)
        self.assertIn("LOOK FIRST: the score is frozen (then --include boss)", out)
        self.assertEqual(self.scores()[:3], [50, 0, 48])
        self.run_cli("refund", "--apply", "--include", "mod")
        self.assertEqual(self.scores()[:3], [50, 6, 48])

    def test_the_real_ones_are_listed_as_left_alone(self):
        self.night()
        left = self.run_cli("refund").split("Left alone")[1]
        for text in ("bad  warn  -2", "bad  ban  -15", "crew  timeout  -4", "crew  warn  -2"):
            self.assertIn(text, left)
        self.assertNotIn("chief", left)


class LossTests(ReviewCase):
    def setUp(self):
        super().setUp()
        self.tasks = tk.Tasks(self.team)
        self.tasks.init()
        tp.Proofs(self.tasks).init()

    def doubts(self):
        with closing(sr.connect(self.db)) as conn:
            return {(r["discord"], r["what"]): r["doubt"] for r in sr.losses(conn, 0)}

    def proof(self, task, name, outcome, note="", at=0):
        with closing(self.team._connect()) as conn, conn:
            return conn.execute("INSERT INTO task_proofs (task_id, discord, text, at, outcome, evidence)"
                                " VALUES (?,?,'x',?,?,?)", (task, name, at or self.clock() - 60, outcome,
                                                          json.dumps({"note": note}))).lastrowid

    def test_only_the_losses_that_look_wrong_are_marked(self):
        self.proof(1, "bad", "review")
        self.team.add_event("bad", -5, "late", "task rules", source="task-late:1:bad")
        self.team.add_event("mod", -5, "late", "task rules", source="task-late:2:mod")
        wrong = self.proof(3, "bad", "penalized", "it is the work of A, the member's GitHub account on file is B")
        right = self.proof(4, "mod", "penalized", "this does not exist in the Raye-Linux organization")
        self.team.add_event("bad", -5, "fake", "task proof check", source="task-fake:%d" % wrong)
        self.team.add_event("mod", -5, "fake", "task proof check", source="task-fake:%d" % right)
        self.team.add_event("bad", 3, "pr", "github", source="gh-pr:apps#5")
        self.team.add_event("bad", -9, "revert", "github", source="gh-revert:apps#5:bad")
        self.clock.advance(60)
        self.team.add_event("bad", -1, "idle", "inactivity", source="inactive:2026-12-20:11")
        self.team.add_event("mod", -1, "idle", "inactivity", source="inactive:2026-12-20:21")
        doubts = self.doubts()
        marked = {k for k, v in doubts.items() if v}
        self.assertEqual(marked, {("bad", "late task"), ("bad", "fake proof"), ("bad", "revert"),
                                  ("bad", "inactivity")})
        self.assertEqual(len(doubts), 7)


if __name__ == "__main__":
    unittest.main()
