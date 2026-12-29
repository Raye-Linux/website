"""The team after acceptance: start score, level 0 access, one-click revoke,
staff keys, the mails to applicants and the import of earlier members."""

import os
import threading
import unittest
from contextlib import closing

from raye_site import applications as apps
from raye_site import staff as st
from raye_site import staff_routes as routes
from raye_site import team as tm
from raye_site.team_mail import Sender

from helpers import Clock, FakeSMTP, TempDir, make_certs, make_config, write_smtp_env


def application(**over):
    a = {"role": "developer", "lang": "en", "email": "dev@example.org", "discord": "dev.one",
         "languages": "", "skills": "C, Rust, packaging Debian software for five years, and more.",
         "why": "I want to help. " * 20, "links": "https://github.com/someone/project",
         "github": "dev-one", "consent": True, "verify_consent": True}
    a.update(over)
    return a


class FakeDiscord:
    def __init__(self, members, names=None):
        self.members, self.calls, self.dms = members, [], []
        self.names = names or {v: k for k, v in members.items()}

    def find(self, name):
        return self.members.get(name)

    def member(self, user):
        return (200, self.names[user]) if user in self.names else (404, None)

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

    def grants(self, name=None):
        with self.store._connect() as conn:
            if name:
                return [tuple(r) for r in conn.execute(
                    "SELECT kind, value, op FROM grants WHERE discord = ? ORDER BY id", (name,))]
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
        self.assertEqual(self.grants(), [("discord", "moderator_probation", "add")])
        self.team.set_flag("mod.one", "probation", False, "owner")
        self.assertEqual(self.grants(), [
            ("discord", "moderator_probation", "add"),
            ("discord", "moderator", "add"),
            ("discord", "moderator_probation", "remove"),
        ])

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

    def senior_member(self, name="dev.one", role="developer", score=70):
        self.team.import_existing({"members": [
            {"discord": name, "role": role, "start_score": score},
        ]})
        self.clock.advance(3 * 86400)

    def senior_turn(self, discord=None, roles=None):
        from raye_site import grants
        if discord is None:
            discord = FakeDiscord({"dev.one": "900"})
        if roles is None:
            roles = {"senior_developer": "31"}
        return grants.run_once(self.config.db_path, {"roles": roles}, discord, self.clock)

    def test_senior_developer_is_queued_at_70(self):
        self.senior_member(score=69)
        self.senior_turn()
        self.assertEqual(self.grants(), [])
        self.team.add_event("dev.one", 1, "PR merged", "ci")
        self.senior_turn()
        self.assertEqual([g for g in self.grants() if g[0] == "discord"],
                         [("discord", "senior_developer", "add")])

    def test_every_track_reaches_its_senior_role_at_70(self):
        from raye_site import team as tm
        expected = {"developer": "senior_developer", "translator": "senior_translator",
                    "beta": "senior_tester", "public-beta": "senior_tester",
                    "beta-dev": "senior_tester", "other": "senior_contributor",
                    "moderator": "senior_moderator"}
        for role, key in expected.items():
            self.assertEqual(tm.SENIOR_ROLES.get(role), [key], role)
        name = "t." + "x"
        self.senior_member(name=name, role="beta")
        roles = {k: str(30 + i) for i, k in enumerate(sorted(set(expected.values())))}
        self.senior_turn(FakeDiscord({name: "901"}), roles)
        self.assertIn(("discord", "senior_tester", "add"), self.grants(name))

    def test_a_moderator_in_probation_is_not_senior_yet(self):
        self.senior_member(name="mod.x", role="moderator")
        with self.store._connect() as conn:
            conn.execute("UPDATE members SET probation = 1 WHERE discord = 'mod.x'")
        roles = {"senior_moderator": "41"}
        d = FakeDiscord({"mod.x": "902"})
        self.senior_turn(d, roles)
        self.assertNotIn(("discord", "senior_moderator", "add"), self.grants("mod.x"))
        self.team.set_flag("mod.x", "probation", False, "owner")
        self.senior_turn(d, roles)
        self.assertIn(("discord", "senior_moderator", "add"), self.grants("mod.x"))

    def test_a_second_accepted_role_is_added_and_the_first_kept(self):
        self.staff.act(self.submit(), "accepted", "owner")
        ref = self.submit(role="translator", languages="French, Spanish")
        self.staff.act(ref, "accepted", "owner")
        m = self.team.member("dev.one")
        self.assertTrue({"site:developer", "site:translator"} <= set(m["roles"]))
        keys = [g[1] for g in self.grants() if g[2] == "add"]
        self.assertIn("raye_developer", keys)
        self.assertIn("translator", keys)

    def test_senior_developer_is_removed_below_70(self):
        self.senior_member()
        d = FakeDiscord({"dev.one": "900"})
        self.senior_turn(d)
        self.team.add_event("dev.one", -1, "score correction", "owner")
        self.senior_turn(d)
        self.assertEqual(self.grants()[-1:], [("discord", "senior_developer", "remove")])
        self.assertEqual(d.calls, [("900", "31", True), ("900", "31", False)])

    def test_frozen_senior_developer_loses_the_role_at_80(self):
        self.senior_member(score=80)
        self.senior_turn()
        self.team.set_flag("dev.one", "frozen", True, "owner")
        self.senior_turn()
        self.assertEqual(self.grants()[-1:], [("discord", "senior_developer", "remove")])

    def test_senior_role_requires_the_site_role(self):
        self.senior_member("no.track", role="", score=80)
        self.senior_member(score=80)
        d = FakeDiscord({"no.track": "901", "dev.one": "900"})
        self.senior_turn(d)
        self.assertEqual(self.grants(), [("discord", "senior_developer", "add")])
        self.assertEqual(d.calls, [("900", "31", True)])

    def test_lab_access_does_not_qualify_for_a_senior_role(self):
        self.senior_member("lab.one", score=40)
        self.team.set_flag("lab.one", "level3", True, "owner")
        self.senior_member(score=70)
        d = FakeDiscord({"lab.one": "901", "dev.one": "900"})
        self.senior_turn(d)
        self.assertEqual(self.grants(), [("discord", "senior_developer", "add")])
        self.assertEqual(d.calls, [("900", "31", True)])

    def test_missing_senior_role_is_logged_once_and_other_grants_continue(self):
        self.senior_member()
        self.senior_member("dev.two")
        self.senior_member("translator.one", role="translator")
        d = FakeDiscord({"dev.one": "900", "dev.two": "901", "translator.one": "902"})
        with self.assertLogs("raye-team-grants", level="WARNING") as logs:
            out = self.senior_turn(d, {"senior_translator": "32"})
        self.assertEqual(len(logs.output), 1)
        self.assertIn("senior_developer", logs.output[0])
        self.assertEqual(out["failed"], 0)
        self.assertEqual(d.calls, [("902", "32", True)])
        self.assertEqual(self.grants(), [("discord", "senior_translator", "add")])

    def test_two_turns_do_not_duplicate_a_pending_senior_grant(self):
        self.senior_member()
        d = FakeDiscord({})
        self.assertEqual(self.senior_turn(d)["waiting"], 1)
        self.assertEqual(self.senior_turn(d)["waiting"], 1)
        self.assertEqual(self.grants(), [("discord", "senior_developer", "add")])

    def test_mails_go_out_in_the_applicant_language(self):
        self.staff.act(self.submit(lang="fr"), "accepted", "owner")
        out, msgs = self.send_all()
        self.assertEqual(out["sent"], 2)
        self.assertEqual(msgs[1]["Subject"], "Bienvenue dans la Raye Team")
        for msg in msgs:
            self.assertIn("no-reply@rayelinux.com", msg["From"])
            self.assertEqual(msg["Reply-To"], "contact@rayelinux.com")
        self.assertIn("contact@rayelinux.com", msgs[1].get_body(("plain",)).get_content())
        self.assertIn("pull request", msgs[1].get_body(("plain",)).get_content())
        self.assertEqual(self.team.mail_due(), [])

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

    def test_a_renamed_member_is_followed_by_id_and_a_stranger_gets_nothing(self):
        from raye_site import grants
        self.staff.act(self.submit(), "accepted", "owner")
        conf = {"roles": {"raye_developer": "11"}}
        grants.run_once(self.config.db_path, conf, FakeDiscord({"dev.one": "900"}), self.clock)
        # dev.one becomes new.name; a stranger takes "dev.one"
        d = FakeDiscord({"dev.one": "666", "new.name": "900"}, names={"900": "new.name"})
        grants.run_once(self.config.db_path, conf, d, self.clock)
        self.assertIsNone(self.team.member("dev.one"))
        self.assertEqual(self.team.member("new.name")["discord_id"], "900")
        self.team.revoke("new.name", "owner")
        grants.run_once(self.config.db_path, conf, d, self.clock)
        self.assertEqual(d.calls, [("900", "11", False)])          # never the stranger 666

    def test_staff_adds_someone_by_hand_and_changes_their_roles(self):
        self.assertEqual(self.team.add_member("new.one", "new@example.org", "beta", "owner"), "new.one")
        self.assertIsNone(self.team.add_member("new.one", "new@example.org", "beta", "owner"))
        self.assertIn("accepted", [j["kind"] for j in self.team.mail_due()])
        self.team.change_role("new.one", "translator", True, "owner")
        self.team.change_role("new.one", "beta", False, "owner")
        m = self.team.member("new.one")
        self.assertEqual(sorted(m["roles"]), ["discord:translator", "site:translator"])
        self.assertIn(("discord", "beta_tester", "remove"), self.grants())
        self.team.change_role("new.one", "moderator", True, "owner")
        self.assertEqual(self.team.member("new.one")["probation"], 1)
        self.assertNotIn(("discord", "moderator", "add"), self.grants())

    def test_one_more_admin_and_then_it_is_full_again(self):
        for name in ("new.one", "other.one"):
            self.team.add_member(name, name + "@example.org", "moderator", "owner")
        self.assertEqual(self.team.free_places("admin"), 1)
        self.assertTrue(self.team.change_role("new.one", "admin", True, "owner"))
        self.assertIn(("discord", "admin", "add"), self.grants("new.one"))
        self.assertEqual(self.team.free_places("admin"), 0)
        self.assertFalse(self.team.change_role("other.one", "admin", True, "owner"))
        self.assertNotIn("site:admin", self.team.member("other.one")["roles"])
        self.assertNotIn(("discord", "admin", "add"), self.grants("other.one"))
        # who holds it loses and costs nothing
        self.assertTrue(self.team.change_role("new.one", "admin", True, "owner"))
        self.team.init()                      # a restart does not open the place again
        self.assertEqual(self.team.free_places("admin"), 0)

    def test_admin_never_comes_with_a_new_member(self):
        self.assertIsNone(self.team.add_member("other.one", "o@example.org", "admin", "owner"))
        self.assertEqual(self.team.free_places("admin"), 1)

    def test_an_unknown_member_does_not_use_the_place(self):
        self.assertFalse(self.team.change_role("nobody", "admin", True, "owner"))
        self.assertEqual(self.team.free_places("admin"), 1)

    def test_two_at_the_same_time_cannot_both_get_admin(self):
        names = ["m%d.one" % i for i in range(6)]
        for name in names:
            self.team.add_member(name, name + "@example.org", "beta", "owner")
        start, got = threading.Barrier(len(names)), []

        def give(name):
            start.wait()
            got.append(self.team.change_role(name, "admin", True, "owner"))

        threads = [threading.Thread(target=give, args=(n,)) for n in names]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(got), [False] * 5 + [True])
        holders = [n for n in names if "site:admin" in self.team.member(n)["roles"]]
        self.assertEqual(len(holders), 1)

    def route(self, who, name, role="admin", add=True):
        out = []
        self.staff.team = self.team
        routes._member_action(self.staff, who, name, "role", {"role": role, "add": add},
                              lambda payload, status=200: out.append((status, None)),
                              lambda status, error, *a, **k: out.append((status, error)))
        return out[0]

    def test_only_the_owner_gives_admin_from_the_panel(self):
        self.team.add_member("helper", "h@example.org", "team", "owner")
        self.team.add_member("new.one", "new@example.org", "beta", "owner")
        for who in ("staff:helper", "admin:helper", "account:helper"):
            self.assertEqual(self.route(who, "new.one"), (403, "owner_only"), who)
        self.assertEqual(self.team.free_places("admin"), 1)
        self.assertEqual(self.route("Ana Owner", "new.one"), (200, None))
        self.assertEqual(self.route("Ana Owner", "helper"), (409, "role_full"))

    def test_a_member_is_linked_to_their_account_by_email(self):
        self.team.add_member("new.one", "new@example.org", "beta", "owner")
        self.assertEqual(self.team.unlinked(), [{"discord": "new.one", "email": "new@example.org"}])
        uid = "0f0e0d0c-0b0a-0908-0706-050403020100"
        self.assertTrue(self.team.link_account("new.one", uid))
        self.assertEqual(self.team.unlinked(), [])
        self.team.set_email("new.one", "other@example.org", "owner")
        self.assertIsNone(self.team.member("new.one")["account_id"])

    def test_badges_owed_come_back_once_the_account_exists(self):
        self.team.add_member("new.one", "new@example.org", "beta", "owner")
        for b in [b for b in self.team.badges_due() if b["kind"] == "badge"] * 20:
            self.team.badge_result(b["id"], False, "no account yet")
        self.assertEqual([b for b in self.team.badges_due() if b["kind"] == "badge"], [])
        self.team.link_account("new.one", "0f0e0d0c-0b0a-0908-0706-050403020100")
        self.assertEqual([b["badge"] for b in self.team.badges_due() if b["kind"] == "badge"],
                         ["beta-tester"])
        self.assertEqual(self.team.resync_badges(send=True), [])

    def test_an_address_without_account_gets_one_invitation_naming_the_inviter(self):
        self.team.add_member("new.one", "new@example.org", "beta", "staff:techoraye")
        due = [b for b in self.team.badges_due() if b["kind"] == "invite"]
        self.assertEqual([(b["badge"], b["email"]) for b in due], [("techoraye", "new@example.org")])
        self.assertTrue(self.team.badge_result(due[0]["id"], True))
        self.assertEqual([b for b in self.team.badges_due() if b["kind"] == "invite"], [])
        self.team.link_account("new.one", "0f0e0d0c-0b0a-0908-0706-050403020100")
        self.team.set_email("new.one", "new@example.org", "account:mod.one")   # same address: still linked
        self.assertEqual([b for b in self.team.badges_due() if b["kind"] == "invite"], [])

    def test_the_github_account_goes_from_the_form_to_the_member(self):
        self.assertEqual(apps.github_login("https://github.com/Octo-Cat/"), "Octo-Cat")
        self.assertEqual(apps.github_login("@octocat"), "octocat")
        with self.assertRaises(ValueError):   # requis de tout le monde depuis le 2026-12-05
            apps.github_login("")
        for bad in ("two words", "-x", "a" * 40, "https://gitlab.com/x"):
            with self.assertRaises(ValueError):
                apps.github_login(bad)
        ref = self.submit(role="developer", github="octocat")
        self.store.decide(ref, "approved", "Techoraye")
        self.team.accept(self.store.get(ref), "owner")
        name = self.store.get(ref)["discord"]
        self.assertEqual(self.team.member(name)["github"], "octocat")
        self.assertEqual([d["github"] for d in self.team.developers()], ["octocat"])
        self.assertTrue(self.team.github_event("OCTOCAT", 5, "PR merged", "gh-pr:files#3"))
        self.assertFalse(self.team.github_event("octocat", 5, "PR merged", "gh-pr:files#3"))
        with self.assertRaises(ValueError):
            self.team.github_event("octocat", 5, "x", "manual:1")
        self.assertFalse(self.team.github_event("nobody", 5, "x", "gh-pr:files#4"))
        # slow: a point value is capped, and so is a day; the rest counts later
        start = self.team.member(name)["score"]
        self.assertFalse(self.team.github_event("octocat", 2, "PR merged", "gh-pr:files#5"))
        self.clock.advance(86400 + 1)
        self.assertTrue(self.team.github_event("octocat", 2, "PR merged", "gh-pr:files#5"))
        self.assertEqual(self.team.member(name)["score"], start + 2)

    def test_developers_and_translators_are_asked_once_with_the_page(self):
        from raye_site import grants
        for name, role in (("dev.one", "developer"), ("tr.one", "translator"), ("tester.one", "beta"),
                           ("boss", "developer"), ("linked.one", "developer")):
            self.team.add_member(name, name + "@example.org", role, "owner")
        self.team.change_role("boss", "team", True, "owner")
        self.team.set_github("dev.one", "typed-name", "owner")
        with closing(self.team._connect()) as conn, conn:
            conn.execute("UPDATE members SET discord_id = discord")
        self.team.link_github("linked.one", "octocat", "9")
        self.assertEqual(sorted(self.team.ask_github()), ["dev.one", "tr.one"])
        sent = []

        class FakeDiscord:
            def find(self, name): return name
            def member(self, user): return 200, user
            def dm_open(self, user, text): sent.append((user, text)); return ("c" + user, "100")
            def dm(self, user, text): sent.append((user, text)); return True
            def call(self, method, path, body=None): return 200, []
        conf = {"roles": {}, "guild": "1"}
        grants.run_once(self.config.db_path, conf, FakeDiscord(), self.clock)
        self.assertEqual([t for t in sent if "GitHub" in t[1]], [])        # a dry run queues nothing
        self.team.ask_github(send=True)
        self.assertEqual(self.team.ask_github(send=True), [])
        grants.run_once(self.config.db_path, conf, FakeDiscord(), self.clock)
        asked = {u: t for u, t in sent if "GitHub" in t}
        self.assertEqual(set(asked), {"dev.one", "tr.one"})
        for text in asked.values():
            self.assertEqual(text.count("https://rayelinux.com/api/team/github"), 2)    # English, French
            self.assertIn("Bonjour", text)
            self.assertNotRegex(text, r"48|remove|retir")

    def test_no_answer_never_takes_a_role_and_an_answer_gets_the_page_once(self):
        from raye_site import grants
        self.team.add_member("dev.one", "dev@example.org", "developer", "owner")
        with closing(self.team._connect()) as conn, conn:
            conn.execute("UPDATE members SET discord_id = '1'")
        self.team.ask_github(send=True)
        sent, replies = [], []

        class FakeDiscord:
            def find(self, name): return "1"
            def member(self, user): return 200, "dev.one"
            def dm_open(self, user, text): return ("c1", "100")
            def dm(self, user, text): sent.append(text); return True
            def call(self, method, path, body=None): return 200, list(replies)
        conf = {"roles": {}, "guild": "1"}
        grants.run_once(self.config.db_path, conf, FakeDiscord(), self.clock)
        before = (self.team.member("dev.one")["roles"], self.team.member("dev.one")["score"])
        for hours in (49, 24 * 5):
            self.clock.advance(hours * 3600)
            grants.run_once(self.config.db_path, conf, FakeDiscord(), self.clock)
        sent.clear()
        replies.append({"id": "101", "author": {"id": "1"}, "content": "octocat"})
        for _ in range(3):
            grants.run_once(self.config.db_path, conf, FakeDiscord(), self.clock)
        self.assertEqual(len(sent), 1)
        self.assertIn("https://rayelinux.com/api/team/github", sent[0])
        m = self.team.member("dev.one")
        self.assertEqual((m["github"], m["status"]), (None, "active"))
        self.assertEqual((m["roles"], m["score"]), before)
        # somebody who already got the older answer hears nothing new
        with closing(self.team._connect()) as conn, conn:
            conn.execute("UPDATE github_asks SET done_at = NULL, nudged = 1, asked_at = ?", (self.clock(),))
        grants.run_once(self.config.db_path, conf, FakeDiscord(), self.clock)
        self.assertEqual(len(sent), 1)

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

    def unrevoke_route(self, who, name, body):
        out = []
        self.staff.team = self.team
        routes._member_action(self.staff, who, name, "unrevoke", body,
                              lambda payload, status=200: out.append((status, None, payload)),
                              lambda status, error, *a, **k: out.append((status, error, None)))
        return out[0]

    def test_unrevoke_without_role_lets_member_reapply(self):
        self.team.add_member("rev.one", "rev@example.org", "moderator", "owner")
        self.team.revoke("rev.one", "owner", note="took a break")
        self.assertEqual(self.team.member("rev.one")["status"], "revoked")
        self.assertEqual(self.team.member("rev.one")["previous_role"], "moderator")
        status, err, payload = self.unrevoke_route("Ana Owner", "rev.one", {"note": "welcome back"})
        self.assertEqual((status, err), (200, None))
        m = payload["member"]
        self.assertEqual((m["status"], m["roles"], m["revoked_at"]), ("active", [], None))
        # Cannot unrevoke an already active member
        self.assertEqual(self.unrevoke_route("Ana Owner", "rev.one", {})[:2], (409, "cannot"))
        # Can re-apply and be accepted cleanly
        ref = self.submit(role="moderator", discord="rev.one", email="rev@example.org")
        self.assertEqual(self.staff.act(ref, "accepted", "owner"), "accepted")
        self.assertIn("site:moderator", self.team.member("rev.one")["roles"])

    def test_unrevoke_with_role_probation_penalty_and_permissions(self):
        self.team.add_member("mod.back", "mod@example.org", "moderator", "owner")
        with self.store._connect() as conn, conn:
            conn.execute("UPDATE members SET score = 100 WHERE discord = 'mod.back'")
        self.team.revoke("mod.back", "owner", note="quitting")
        # Non-owner cannot assign moderator, skip probation, or clear return penalty
        self.assertEqual(self.unrevoke_route("account:mod.two", "mod.back", {"role": "moderator"})[:2],
                         (403, "owner_only"))
        self.assertEqual(self.unrevoke_route("account:mod.two", "mod.back", {"role": "beta", "end_probation": True})[:2],
                         (403, "owner_only"))
        self.assertEqual(self.unrevoke_route("account:mod.two", "mod.back", {"role": "beta", "clear_penalty": True})[:2],
                         (403, "owner_only"))
        # Cannot unrevoke oneself
        self.assertEqual(self.unrevoke_route("account:mod.back", "mod.back", {})[:2],
                         (403, "own_record"))
        # Bad role values are rejected
        self.assertEqual(self.unrevoke_route("Ana Owner", "mod.back", {"role": 123})[:2],
                         (400, "bad_request"))
        self.assertEqual(self.unrevoke_route("Ana Owner", "mod.back", {"role": "bogus"})[:2],
                         (400, "bad_request"))
        # Owner unrevokes directly as moderator without probation and with cleared penalty
        status, err, payload = self.unrevoke_route("Ana Owner", "mod.back", {
            "role": "moderator", "note": "back on team", "end_probation": True, "clear_penalty": True,
        })
        self.assertEqual((status, err), (200, None))
        m = payload["member"]
        self.assertEqual((m["status"], m["probation"], m["score"], m["removals"]), ("active", 0, 100, 0))
        self.assertIn("site:moderator", m["roles"])
        self.assertIn("discord:moderator", m["roles"])
        self.assertIn(("discord", "moderator", "add"), self.grants("mod.back"))

    def test_unrevoke_with_role_keeps_return_penalty_by_default(self):
        self.team.add_member("dev.back", "devb@example.org", "developer", "owner")
        with self.store._connect() as conn, conn:
            conn.execute("UPDATE members SET score = 80 WHERE discord = 'dev.back'")
        self.team.revoke("dev.back", "owner", note="left")
        self.assertTrue(self.team.unrevoke("dev.back", "owner", role="developer"))
        m = self.team.member("dev.back")
        self.assertEqual((m["status"], m["score"], m["removals"]), ("active", 40, 1))
        self.assertGreater(m["slow_until"], self.clock())
        self.assertIn("site:developer", m["roles"])
        self.assertIn(("discord", "raye_developer", "add"), self.grants("dev.back"))

    def test_revoked_member_reapplying_under_new_discord_name_keeps_record(self):
        self.team.add_member("old.handle", "re@example.org", "beta", "owner")
        with self.store._connect() as conn, conn:
            conn.execute("UPDATE members SET discord_id = '777777' WHERE discord = 'old.handle'")
        self.team.revoke("old.handle", "owner", note="left")
        app_data = dict(apps.validate(application(role="beta", discord="new.handle", email="re@example.org",
                                                  links="", github="")), discord_id="777777")
        ref, _ = self.store.add(app_data)
        self.team.score_application(ref)
        self.assertEqual(self.staff.act(ref, "accepted", "owner"), "accepted")
        self.assertIsNone(self.team.member("old.handle"))
        m = self.team.member("new.handle")
        self.assertIsNotNone(m)
        self.assertEqual((m["status"], m["discord_id"]), ("active", "777777"))

if __name__ == "__main__":
    unittest.main()
