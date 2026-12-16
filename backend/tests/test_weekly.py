"""The weekly summary DM to the owner, and the weekly proposals run."""

import json
import unittest

from raye_site import applications as apps
from raye_site import kits, proposals as pr, tasks as tk, team as tm, verify as vf
from raye_site import weekly

from helpers import Clock, TempDir, make_config

DAY = 86400


class WeeklyTests(unittest.TestCase):
    def setUp(self):
        self.tmpctx = TempDir()
        tmp = self.tmpctx.__enter__()
        self.clock = Clock()
        self.db = make_config(tmp).db_path
        self.store = apps.Store(self.db, self.clock)
        self.store.init()
        self.team = tm.Team(self.store, self.clock, ai=lambda a: None)
        self.team.init()
        self.tasks = tk.Tasks(self.team)
        self.tasks.init()
        self.kits = kits.Kits(self.team)
        self.kits.init()
        self.prop = pr.Proposals(self.team, self.tasks)
        self.prop.init()
        vf.Verifier(self.store, self.clock).init()
        self.team.add_member("dev.one", "d@example.org", "developer", "owner")

    def tearDown(self):
        self.tmpctx.__exit__(None, None, None)

    def test_the_summary_says_what_was_automated_and_what_needs_the_owner(self):
        ids = self.prop.generate("x", lambda p: json.dumps({"tasks": [
            {"title": "Fix the clock widget", "details": "d", "skill": "developer", "points": 5,
             "size": "M", "access": "repo", "source": "s", "confidence": 0.9}]}))
        self.assertEqual(len(ids), 1)
        s = weekly.summary(self.db, self.clock())
        self.assertEqual(s["needs_you"]["proposals"], 1)
        text = weekly.text(s)
        self.assertIn("needs you", text.lower())
        self.assertIn("1 proposed task", text)

    def test_nothing_to_do_means_a_short_message_or_none(self):
        s = weekly.summary(self.db, self.clock())
        self.assertEqual(sum(s["needs_you"].values()), 0)
        self.assertIn("nothing needs you", weekly.text(s).lower())

    def test_automatic_decisions_are_counted(self):
        self.prop.set_auto("medium", "owner")
        self.team.set_github("dev.one", "devone", "owner")
        self.prop.generate("x", lambda p: json.dumps({"tasks": [
            {"title": "Fix the clock widget", "details": "d", "skill": "developer", "points": 5,
             "size": "S", "access": "repo", "source": "s", "confidence": 0.95}]}))
        s = weekly.summary(self.db, self.clock())
        self.assertEqual(s["automated"]["auto_tasks"], 1)
        self.assertEqual(s["needs_you"]["proposals"], 0)

    def test_applications_to_read_and_expired_challenges_need_the_owner(self):
        ref, _ = self.store.add({"role": "developer", "lang": "en", "email": "z@z.org",
                                 "discord": "zed.dev", "languages": "", "skills": "",
                                 "why": "I like code and want to help out.", "github": "zed",
                                 "links": "", "verify_consent": True})
        s = weekly.summary(self.db, self.clock())
        self.assertEqual(s["needs_you"]["applications"], 1)
        v = vf.Verifier(self.store, self.clock)
        v.challenge(ref)
        self.clock.advance(8 * DAY)
        v.tick()
        s = weekly.summary(self.db, self.clock())
        self.assertEqual(s["needs_you"]["expired_challenges"], 1)

    def test_the_dm_goes_to_the_owner_only_when_asked_and_only_once_a_week(self):
        sent = []

        class D:
            def dm(self, user, text):
                sent.append((user, text))
                return True
        self.assertTrue(weekly.send(self.db, D(), "42", self.clock))
        self.assertFalse(weekly.send(self.db, D(), "42", self.clock))
        self.clock.advance(7 * DAY + 1)
        self.assertTrue(weekly.send(self.db, D(), "42", self.clock))
        self.assertEqual([u for u, _ in sent], ["42", "42"])

    def test_a_week_with_nothing_to_report_sends_nothing_unless_forced(self):
        sent = []

        class D:
            def dm(self, user, text):
                sent.append(text)
                return True
        self.assertFalse(weekly.send(self.db, D(), "42", self.clock, quiet_if_empty=True))
        self.assertEqual(sent, [])


if __name__ == "__main__":
    unittest.main()
