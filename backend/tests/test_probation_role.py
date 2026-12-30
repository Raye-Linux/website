"""Members in probation carry their own Discord role: a new moderator gets
"moderator_probation", and ending the probation swaps it for "moderator"."""

import json
import unittest

from raye_site import applications as apps
from raye_site import team as tm

from helpers import Clock, TempDir, make_config


class ProbationRoleTests(unittest.TestCase):
    def setUp(self):
        self.tmpctx = TempDir()
        tmp = self.tmpctx.__enter__()
        self.clock = Clock()
        self.store = apps.Store(make_config(tmp).db_path, self.clock)
        self.store.init()
        self.team = tm.Team(self.store, self.clock, ai=lambda a: None)
        self.team.init()

    def tearDown(self):
        self.tmpctx.__exit__(None, None, None)

    def discord_grants(self, name):
        with self.store._connect() as conn:
            return [(r[0], r[1]) for r in conn.execute(
                "SELECT value, op FROM grants WHERE discord = ? AND kind = 'discord' ORDER BY id",
                (name,))]

    def test_a_new_moderator_gets_the_probation_role_only(self):
        self.assertTrue(self.team.add_member("mod.one", "mod@example.org", "beta", "owner"))
        self.assertTrue(self.team.change_role("mod.one", "moderator", True, "owner"))
        m = self.team.member("mod.one")
        self.assertTrue(m["probation"])
        self.assertIn("discord:moderator_probation", m["roles"])
        self.assertNotIn("discord:moderator", m["roles"])
        self.assertIn(("moderator_probation", "add"), self.discord_grants("mod.one"))

    def test_probation_again_takes_the_moderator_powers_back(self):
        self.team.add_member("mod.one", "mod@example.org", "beta", "owner")
        self.team.change_role("mod.one", "moderator", True, "owner")
        self.team.set_flag("mod.one", "probation", False, "owner")
        self.assertTrue(self.team.set_flag("mod.one", "probation", True, "owner"))
        m = self.team.member("mod.one")
        self.assertNotIn("discord:moderator", m["roles"])
        self.assertIn("discord:moderator_probation", m["roles"])
        self.assertEqual(self.discord_grants("mod.one")[-2:],
                         [("moderator", "remove"), ("moderator_probation", "add")])

    def test_ending_probation_swaps_the_roles(self):
        self.team.add_member("mod.one", "mod@example.org", "beta", "owner")
        self.team.change_role("mod.one", "moderator", True, "owner")
        self.assertTrue(self.team.set_flag("mod.one", "probation", False, "owner"))
        m = self.team.member("mod.one")
        self.assertIn("discord:moderator", m["roles"])
        self.assertNotIn("discord:moderator_probation", m["roles"])
        grants = self.discord_grants("mod.one")
        self.assertIn(("moderator_probation", "remove"), grants)
        self.assertIn(("moderator", "add"), grants)

    def test_taking_the_role_in_probation_removes_the_probation_role(self):
        self.team.add_member("mod.one", "mod@example.org", "beta", "owner")
        self.team.change_role("mod.one", "moderator", True, "owner")
        self.team.change_role("mod.one", "moderator", False, "owner")
        m = self.team.member("mod.one")
        self.assertNotIn("discord:moderator_probation", m["roles"])
        self.assertIn(("moderator_probation", "remove"), self.discord_grants("mod.one"))

    def test_members_already_in_probation_get_the_role_once(self):
        self.team.add_member("mod.old", "old@example.org", "beta", "owner")
        with self.store._connect() as conn:   # as before this change: probation, no role
            conn.execute("UPDATE members SET probation = 1, roles = ? WHERE discord = 'mod.old'",
                         (json.dumps(["site:beta", "site:moderator"]),))
            conn.commit()
        self.assertEqual(self.team.give_probation_roles(), 1)
        self.assertEqual(self.team.give_probation_roles(), 0)
        self.assertIn("discord:moderator_probation", self.team.member("mod.old")["roles"])

    def test_accepting_moderator_application_gives_probation_role_immediately(self):
        ref, _ = self.store.add({
            "role": "moderator", "lang": "fr", "email": "newmod@example.org", "discord": "new.mod",
            "languages": "French, English", "skills": "Community moderation",
            "why": "I want to help moderate and answer member questions cleanly.",
            "consent_version": "2026-12-16",
        })
        self.store.decide(ref, "approved", "staff:owner", None)
        self.team.accept(self.store.get(ref), "staff:owner")
        m = self.team.member("new.mod")
        self.assertTrue(m["probation"])
        self.assertIn("discord:moderator_probation", m["roles"])
        self.assertNotIn("discord:moderator", m["roles"])
        self.assertIn(("moderator_probation", "add"), self.discord_grants("new.mod"))

    def test_probation_task_and_auto_graduation_after_help_and_ticket(self):
        import os
        from raye_site import kits, probation
        kits.Kits(self.team).init()
        kits.Kits(self.team).baseline()
        ref, _ = self.store.add({
            "role": "moderator", "lang": "fr", "email": "prob@example.org", "discord": "prob.mod",
            "languages": "French, English", "skills": "Moderation",
            "why": "I want to help answer questions and resolve support tickets.",
            "consent_version": "2026-12-16",
        })
        self.store.decide(ref, "approved", "staff:owner", None)
        self.team.accept(self.store.get(ref), "staff:owner")
        with self.store._connect() as conn, conn:
            conn.execute("UPDATE members SET discord_id = '555111' WHERE discord = 'prob.mod'")

        tickets_path = os.path.join(self.tmpctx.path, "tickets.json")
        with open(tickets_path, "w", encoding="utf-8") as f:
            json.dump({"tickets": []}, f)
        conf = {"good_channels": {"1001": "help"}, "team_channel": "2002"}
        posted = []

        class FakeDiscord:
            guild = "999"

            def __init__(self, replies):
                self.replies = replies

            def call(self, method, path, body=None):
                if method == "POST":
                    posted.append((path, body["content"]))
                    return 200, {"id": "1"}
                if "messages/search" in path:
                    return 200, {"total_results": self.replies}
                return 404, None

        # Step 1: Creates probation task, does NOT graduate yet (0 tickets, 0 replies)
        r1 = probation.process(self.store.path, FakeDiscord(0), conf,
                               tickets_path=tickets_path, clock=self.clock, force=True)
        self.assertEqual(r1["tasks_created"], 1)
        self.assertEqual(r1["graduated"], [])
        self.assertTrue(self.team.member("prob.mod")["probation"])

        # Step 2: 1 ticket handled, but only 2 help replies -> still in probation
        with open(tickets_path, "w", encoding="utf-8") as f:
            json.dump({"tickets": [
                {"id": "tk1", "userId": "999999", "claimedBy": "555111",
                 "closedBy": "555111", "resolved": True, "closedAt": int(self.clock())},
            ]}, f)
        r2 = probation.process(self.store.path, FakeDiscord(2), conf,
                               tickets_path=tickets_path, clock=self.clock, force=True)
        self.assertEqual(r2["graduated"], [])
        self.assertTrue(self.team.member("prob.mod")["probation"])

        # Step 3: 3+ help replies AND 1 ticket -> automatically graduates to full Moderator!
        r3 = probation.process(self.store.path, FakeDiscord(4), conf,
                               tickets_path=tickets_path, clock=self.clock, force=True)
        self.assertEqual(r3["graduated"], ["prob.mod"])
        m = self.team.member("prob.mod")
        self.assertFalse(m["probation"])
        self.assertIn("discord:moderator", m["roles"])
        self.assertNotIn("discord:moderator_probation", m["roles"])
        self.assertEqual(len(posted), 1)
        self.assertIn("prob.mod", posted[0][1])


if __name__ == "__main__":
    unittest.main()


class ScoreGrowsPastAHundred(unittest.TestCase):
    """A trusted member keeps gaining score: there is no ceiling at 100."""

    def test_a_score_keeps_growing_past_100(self):
        tmpctx = TempDir(); tmp = tmpctx.__enter__()
        try:
            store = apps.Store(make_config(tmp).db_path, Clock()); store.init()
            team = tm.Team(store, Clock(), ai=lambda a: None); team.init()
            team.add_member("dev.one", "dev@example.org", "developer", "owner")
            for i in range(8):
                team.add_event("dev.one", 25, "merged pull request %d" % i, "github")
            self.assertGreater(team.member("dev.one")["score"], 100)
        finally:
            tmpctx.__exit__(None, None, None)
