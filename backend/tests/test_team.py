"""The team after acceptance: start score, level 0 access, one-click revoke,
staff keys, the mails to applicants and the import of earlier members."""

import os
import unittest

from raye_site import applications as apps
from raye_site import staff as st
from raye_site import team as tm
from raye_site.team_mail import Sender, build

from helpers import Clock, FakeSMTP, TempDir, make_certs, make_config, write_smtp_env


def application(**over):
    a = {"role": "developer", "lang": "en", "email": "dev@example.org", "discord": "dev.one",
         "languages": "", "skills": "C, Rust, packaging Debian software for five years, and more.",
         "why": "I want to help. " * 20, "links": "https://github.com/someone/project",
         "consent": True}
    a.update(over)
    return a


class FakeDiscord:
    def __init__(self, members):
        self.members, self.calls, self.dms = members, [], []

    def find(self, name):
        return self.members.get(name)

    def role(self, user, role_id, add):
        self.calls.append((user, role_id, add))
        return 204

    def dm(self, user, text):
        self.dms.append(user)
        return True



class TeamTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.certdir = TempDir()
        cls.ca, cls.cert, cls.key = make_certs(cls.certdir.__enter__())

    @classmethod
    def tearDownClass(cls):
        cls.certdir.__exit__(None, None, None)

    def setUp(self):
        self.tmpctx = TempDir()
        self.tmp = self.tmpctx.__enter__()
        self.clock = Clock()
        self.config = make_config(self.tmp, smtp_cafile=self.ca)
        self.store = apps.Store(self.config.db_path, self.clock)
        self.store.init()
        self.team = tm.Team(self.store, self.clock, ai=lambda a: (5, "clear and concrete"))
        self.team.init()
        self.staff = st.Staff(self.store, (), clock=self.clock, team=self.team)

    def tearDown(self):
        self.tmpctx.__exit__(None, None, None)

    def submit(self, **over):
        ref, _ = self.store.add(apps.validate(application(**over)))
        self.team.queue_mail(ref, "received")
        self.team.score_application(ref)
        return ref

    def grants(self):
        with self.store._connect() as conn:
            return [tuple(r) for r in conn.execute("SELECT kind, value, op FROM grants ORDER BY id")]

    def send_all(self):
        with FakeSMTP(self.cert, self.key) as smtp:
            write_smtp_env(os.path.join(self.tmp, "smtp.env"), port=smtp.port)
            out = Sender(self.team, self.store, self.config).process_once()
        return out, [m["msg"] for m in smtp.messages]

    def test_start_score_counts_verifiable_work_and_stays_under_level_2(self):
        score, reasons = tm.start_score(application(), (15, "great"))
        self.assertEqual(score, 50)       # 20 + 10 work + 5 motivation + 15 AI
        self.assertTrue(any("verifiable work" in r for r in reasons))
        self.assertLess(tm.start_score(application(links="", why="short", skills=""))[0], 30)

    def test_work_links_take_https_only_and_three_at_most(self):
        self.assertEqual(apps.work_links("https://a.org/x  https://b.org"),
                         "https://a.org/x\nhttps://b.org")
        for bad in ("http://a.org", "https://a.org https://b.org https://c.org https://d.org",
                    "javascript:x"):
            with self.assertRaises(ValueError):
                apps.work_links(bad)

    def test_accepting_gives_level_0_and_queues_the_onboarding_mail(self):
        ref = self.submit()
        self.assertEqual(self.staff.act(ref, "accepted", "owner"), "accepted")
        m = self.team.member("dev.one")
        self.assertEqual(m["score"], self.store.get(ref)["start_score"])
        self.assertIn("discord:raye_developer", m["roles"])
        self.assertEqual(m["level"], 1)
        self.assertEqual(self.grants(), [("discord", "raye_developer", "add"),
                                         ("badge", "developer", "add")])
        self.assertEqual([j["kind"] for j in self.team.mail_due()], ["received", "accepted"])

    def test_declining_only_mails(self):
        self.staff.act(self.submit(), "declined", "owner")
        self.assertIsNone(self.team.member("dev.one"))
        self.assertEqual(self.grants(), [])
        self.assertIn("declined", [j["kind"] for j in self.team.mail_due()])

    def test_moderators_start_in_probation_without_the_role(self):
        self.staff.act(self.submit(role="moderator", discord="mod.one"), "accepted", "owner")
        self.assertEqual(self.grants(), [])
        self.assertIsNone(self.team.issue_key("mod.one", "owner"))
        self.team.set_flag("mod.one", "probation", False, "owner")
        self.assertEqual(self.grants(), [("discord", "moderator", "add")])
        self.assertIsNotNone(self.team.issue_key("mod.one", "owner"))

    def test_level_2_needs_70_and_three_days_and_no_red_flag(self):
        self.staff.act(self.submit(), "accepted", "owner")
        self.team.add_event("dev.one", 25, "PR merged", "ci", source="pr:1")
        self.assertFalse(self.team.add_event("dev.one", 25, "PR merged", "ci", source="pr:1"))
        self.team.add_event("dev.one", 25, "PR merged", "ci", source="pr:2")
        self.assertEqual(self.team.member("dev.one")["level"], 1)
        self.clock.advance(3 * 86400)
        self.assertEqual(self.team.member("dev.one")["level"], 2)
        self.team.add_event("dev.one", 0, "curl | sh in a PR", "ci", red=True)
        self.team.add_event("dev.one", 25, "PR merged", "ci", source="pr:3")
        m = self.team.member("dev.one")
        self.assertEqual((m["level"], m["frozen"]), (1, 1))

    def test_revoke_removes_everything_at_once(self):
        self.staff.act(self.submit(), "accepted", "owner")
        self.assertTrue(self.team.revoke("dev.one", "owner"))
        self.assertEqual(self.grants()[-2:], [("discord", "raye_developer", "remove"),
                                              ("badge", "developer", "remove")])
        self.assertEqual(self.team.member("dev.one")["level"], -1)

    def test_a_staff_key_signs_in_and_dies_when_replaced_or_revoked(self):
        self.staff.act(self.submit(role="moderator", discord="mod.one"), "accepted", "owner")
        self.team.set_flag("mod.one", "probation", False, "owner")
        key = self.team.issue_key("mod.one", "owner")
        self.assertTrue(self.staff.enabled())
        self.assertEqual(self.staff.authenticate("1.2.3.4", key, None), "key:mod.one")
        newer = self.team.issue_key("mod.one", "owner")
        with self.assertRaises(st.Forbidden):
            self.staff.authenticate("1.2.3.4", key, None)
        self.team.revoke("mod.one", "owner")
        with self.assertRaises(st.Forbidden):
            self.staff.authenticate("1.2.3.4", newer, None)

    def test_a_key_of_a_linked_member_also_needs_the_account(self):
        class Accounts:
            def ready(self):
                return True

            def check(self, token):
                return ("acc-1234", "x@y.z") if token == "good-account-token" else None

        self.staff.accounts = Accounts()
        self.staff.act(self.submit(role="moderator", discord="mod.one"), "accepted", "owner")
        self.team.set_flag("mod.one", "probation", False, "owner")
        with self.store._connect() as conn:
            conn.execute("UPDATE members SET account_id = 'acc-1234'")
        key = self.team.issue_key("mod.one", "owner")
        with self.assertRaises(st.Forbidden):
            self.staff.authenticate("1.2.3.4", key, None)
        self.assertEqual(self.staff.authenticate("1.2.3.5", key, None, "good-account-token"),
                         "key:mod.one")

    def test_mails_go_out_in_the_applicant_language(self):
        self.staff.act(self.submit(lang="fr"), "accepted", "owner")
        out, msgs = self.send_all()
        self.assertEqual(out["sent"], 2)
        self.assertEqual(msgs[1]["Subject"], "Bienvenue dans la Raye Team")
        self.assertIn("contact@rayelinux.com", msgs[1]["From"])
        self.assertIn("pull request", msgs[1].get_body(("plain",)).get_content())
        self.assertEqual(self.team.mail_due(), [])

    def test_the_key_mail_holds_the_key_and_it_is_not_kept(self):
        ref = self.submit(role="moderator", discord="mod.one")
        self.staff.act(ref, "accepted", "owner")
        self.team.set_flag("mod.one", "probation", False, "owner")
        key = self.team.issue_key("mod.one", "owner")
        self.team.queue_mail(ref, "key", secret=key)
        self.assertIn(key, build("key", self.store.get(ref), key=key)
                      .get_body(("plain",)).get_content())
        self.send_all()
        with self.store._connect() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM app_mail WHERE secret IS NOT NULL")
                             .fetchone()[0], 0)

    def test_existing_members_are_told_once(self):
        from raye_site import grants
        self.staff.act(self.submit(), "accepted", "owner")
        self.assertEqual(self.team.announce(), [("dev.one", True, True)])
        self.team.announce(send=True)
        self.assertEqual(self.team.announce(send=True), [])
        self.assertIn("system", [j["kind"] for j in self.team.mail_due()])
        d = FakeDiscord({"dev.one": "900"})
        grants.run_once(self.config.db_path, {"roles": {"raye_developer": "11"}}, d, self.clock)
        self.assertEqual(d.dms, ["900"])
        out, msgs = self.send_all()
        self.assertIn("Trust Score", msgs[-1].get_body(("plain",)).get_content())

    def test_import_keeps_what_people_already_have(self):
        ref = self.submit(role="beta", discord="_meexy.")
        self.store.decide(ref, "approved", "Techoraye")
        self.store.role_given(ref)
        seed = {"members": [
            {"discord": "_meexy.", "role": "moderator+beta", "start_score": None,
             "granted": ["discord:Moderator", "discord:Beta Tester", "badge beta-tester"]},
            {"discord": "svznify", "discord_id": "1", "role": "developer", "start_score": 78,
             "granted": ["discord:Raye Developer"]}]}
        self.assertEqual(self.team.import_existing(seed), ["_meexy.", "svznify"])
        m = self.team.member("_meexy.")
        for r in ("discord:moderator", "discord:beta_tester", "badge:beta-tester"):
            self.assertIn(r, m["roles"])
        self.assertEqual(self.team.member("svznify")["score"], 78)
        self.assertEqual(self.grants(), [])
        self.assertEqual(self.team.import_existing(seed), [])


    def test_roles_are_applied_and_people_off_the_server_wait(self):
        from raye_site import grants
        self.staff.act(self.submit(), "accepted", "owner")
        self.staff.act(self.submit(role="beta", discord="ghost.one"), "accepted", "owner")
        conf = {"roles": {"raye_developer": "11", "beta_tester": "22"}, "dm": True}
        d = FakeDiscord({"dev.one": "900"})
        out = grants.run_once(self.config.db_path, conf, d, self.clock)
        self.assertEqual((out["done"], out["waiting"]), (1, 1))
        self.assertEqual((d.calls, d.dms), ([("900", "11", True)], ["900"]))
        self.assertEqual(self.team.member("dev.one")["discord_id"], "900")
        self.team.revoke("dev.one", "owner")
        grants.run_once(self.config.db_path, conf, d, self.clock)
        self.assertEqual(d.calls[-1], ("900", "11", False))
        self.assertEqual(d.dms, ["900"])

if __name__ == "__main__":
    unittest.main()
