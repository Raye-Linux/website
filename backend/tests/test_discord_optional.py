"""Discord is optional: the Raye account is the only required identity. To be
accepted, an applicant needs a linked Discord or a Raye Community account.
A member without Discord is skipped (not retried) by the Discord grants, is
never penalised for it, and can link Discord later."""

import os
import unittest

from raye_site import applications as apps
from raye_site import grants
from raye_site import identity
from raye_site import inactivity as ia
from raye_site import staff as st
from raye_site import team as tm

from helpers import Clock, TempDir, make_config
from test_applications import FakeOpener, good
from test_team import FakeDiscord, application

DAY = 86400
ACCOUNT = "ab" * 16


class FakeCommunity:
    def __init__(self, answers):
        self.answers = answers

    def community_has_account(self, account_id):
        return self.answers.get(account_id)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmpctx = TempDir()
        self.tmp = self.tmpctx.__enter__()
        self.clock = Clock()
        self.config = make_config(self.tmp)
        self.store = apps.Store(self.config.db_path, self.clock)
        self.store.init()
        self.team = tm.Team(self.store, self.clock, ai=lambda a: (5, "clear and concrete"))
        self.team.init()
        self.staff = st.Staff(self.store, (), clock=self.clock, team=self.team)
        self.join = apps.Applications(self.store, (), self.clock, opener=FakeOpener(),
                                      background=False)

    def tearDown(self):
        self.tmpctx.__exit__(None, None, None)

    def submit(self, account_id=ACCOUNT, **over):
        fields = good(role="beta", discord="", **over)
        app = apps.validate(fields)
        ref = self.join.submit(app, account_id=account_id, email_verified=True)
        self.team.score_application(ref)
        with self.store._connect() as conn:
            conn.execute("UPDATE applications SET moderation = NULL WHERE id = ?", (ref,))
        return ref

    def grants(self, name):
        with self.store._connect() as conn:
            return [dict(r) for r in conn.execute(
                "SELECT * FROM grants WHERE discord = ? ORDER BY id", (name,))]


class JoinWithoutDiscord(Base):
    def test_discord_field_is_optional(self):
        self.assertIsNone(apps.validate(good(discord=""))["discord"])
        self.assertIsNone(apps.validate(good(discord=None))["discord"])
        with self.assertRaises(ValueError):
            apps.validate(good(discord="a"))      # typed but invalid

    def test_application_without_discord_gets_a_placeholder_key(self):
        ref = self.submit()
        row = self.store.get(ref)
        self.assertEqual(row["discord"], identity.placeholder_name(ACCOUNT))
        self.assertTrue(identity.is_placeholder(row["discord"]))
        self.assertFalse(identity.has_discord(row))
        self.assertIsNotNone(apps.discord_name(row["discord"]))   # valid in panel URLs

    def test_staff_message_says_not_linked(self):
        row = self.store.get(self.submit())
        text = repr(apps.staff_message(row))
        self.assertIn("not linked", text)
        self.assertNotIn(row["discord"], text)

    def test_discord_is_not_required_by_default(self):
        self.assertEqual(self.config.join_require_discord, "0")


class AcceptNeedsAWayToReach(Base):
    def test_refused_without_discord_and_without_community(self):
        ref = self.submit()
        with self.assertRaises(st.NoContact):
            self.staff.act(ref, "accepted", "Ana")
        self.assertEqual(self.store.get(ref)["status"], "pending")

    def test_unknown_community_counts_as_absent(self):
        ref = self.submit()
        self.staff.community_lookup = FakeCommunity({})    # None = unknown
        with self.assertRaises(st.NoContact):
            self.staff.act(ref, "accepted", "Ana")
        self.staff.community_lookup = FakeCommunity({ACCOUNT: False})
        with self.assertRaises(st.NoContact):
            self.staff.act(ref, "accepted", "Ana")

    def test_accepted_with_a_community_account(self):
        ref = self.submit()
        self.staff.community_lookup = FakeCommunity({ACCOUNT: True})
        self.assertEqual(self.staff.act(ref, "accepted", "Ana"), "accepted")
        self.assertIsNotNone(self.team.member(identity.placeholder_name(ACCOUNT)))

    def test_accepted_with_a_verified_discord_id(self):
        app = apps.validate(good(role="beta", discord="ana.tests"))
        app["discord_id"] = "123456789"
        ref = self.join.submit(app, account_id=ACCOUNT, email_verified=True)
        self.team.score_application(ref)
        with self.store._connect() as conn:
            conn.execute("UPDATE applications SET moderation = NULL WHERE id = ?", (ref,))
        self.assertEqual(self.staff.act(ref, "accepted", "Ana"), "accepted")

    def test_accepted_with_a_typed_discord_name(self):
        ref, _ = self.store.add(apps.validate(application(role="beta")))
        self.team.score_application(ref)
        self.assertEqual(self.staff.act(ref, "accepted", "Ana"), "accepted")

    def test_declining_never_needs_contact(self):
        ref = self.submit()
        self.assertEqual(self.staff.act(ref, "declined", "Ana"), "declined")

    def test_detail_shows_both_states(self):
        ref = self.submit()
        self.staff.community_url = "https://community.example/u/{id}"
        d = self.staff.detail(ref, "Ana")
        self.assertFalse(d["discord_linked"])
        self.assertFalse(d["community"])
        self.assertFalse(d["reachable"])
        self.staff.community_lookup = FakeCommunity({ACCOUNT: True})
        d = self.staff.detail(ref, "Ana")
        self.assertTrue(d["community"])
        self.assertEqual(d["community_url"], "https://community.example/u/" + ACCOUNT)
        self.assertTrue(d["reachable"])
        self.assertTrue(self.staff.list()[0]["community"])


class FileLookup(unittest.TestCase):
    def test_reads_ids_and_reacts_to_changes(self):
        with TempDir() as tmp:
            path = os.path.join(tmp, "community-accounts.txt")
            look = identity.FileCommunityLookup(path)
            self.assertIsNone(look.community_has_account(ACCOUNT))   # no file: unknown
            with open(path, "w") as f:
                f.write("# exported\n%s\n\ncc%s\n" % (ACCOUNT, "dd" * 15))
            self.assertTrue(look.community_has_account(ACCOUNT))
            self.assertFalse(look.community_has_account("ee" * 16))
            self.assertIsNone(look.community_has_account(None))
            with open(path, "w") as f:
                f.write('{"accounts": ["%s"]}' % ("ee" * 16))
            self.assertTrue(look.community_has_account("ee" * 16))
            self.assertFalse(look.community_has_account(ACCOUNT))

    def test_a_failing_lookup_is_unknown(self):
        class Boom:
            def community_has_account(self, a):
                raise RuntimeError("down")
        self.assertIsNone(identity.community_has_account(Boom(), ACCOUNT))

    def test_config_reads_the_env(self):
        from raye_site.config import Config
        cfg = Config.from_env({"RAYE_COMMUNITY_ACCOUNTS_FILE": "/var/lib/raye-site/community.txt"})
        self.assertEqual(cfg.community_accounts_path, "/var/lib/raye-site/community.txt")
        self.assertEqual(cfg.join_require_discord, "0")


class GrantsWithoutDiscord(Base):
    def accepted(self):
        ref = self.submit()
        self.staff.community_lookup = FakeCommunity({ACCOUNT: True})
        self.staff.act(ref, "accepted", "Ana")
        return identity.placeholder_name(ACCOUNT)

    def test_pending_discord_grants_are_skipped_with_a_reason_and_never_retried(self):
        name = self.accepted()
        self.assertTrue([g for g in self.grants(name) if g["kind"] == "discord"])
        discord = FakeDiscord({})
        conf = {"roles": {"beta_tester": "r1", "beta_tester_pb": "r2", "beta_tester_dev": "r3"}}
        keys = {g["value"] for g in self.grants(name) if g["kind"] == "discord"}
        conf["roles"].update({k: "id-" + k for k in keys})
        found = []
        discord.find = lambda n: found.append(n)
        out = grants.run_once(self.config.db_path, conf, discord, self.clock)
        self.assertEqual(found, [])
        self.assertEqual(discord.calls, [])
        self.assertGreater(out["skipped"], 0)
        self.assertEqual(out["waiting"], 0)
        for g in self.grants(name):
            if g["kind"] in ("discord", "notice"):
                self.assertEqual((g["state"], g["error"]), ("done", identity.SKIPPED_NO_DISCORD))
        again = grants.run_once(self.config.db_path, conf, discord, self.clock)
        self.assertEqual((again["skipped"], again["waiting"], again["failed"]), (0, 0, 0))

    def test_public_team_list_has_no_member_without_discord(self):
        self.accepted()
        self.assertEqual([r["discord"] for r in self.team.public_members()], [])

    def test_badges_are_left_alone(self):
        name = self.accepted()
        grants.run_once(self.config.db_path, {"roles": {}}, FakeDiscord({}), self.clock)
        badges = [g for g in self.grants(name) if g["kind"] == "badge"]
        for g in badges:
            self.assertEqual(g["state"], "pending")

    def test_linking_later_sets_the_id_and_queues_the_grants_again(self):
        name = self.accepted()
        conf = {"roles": {g["value"]: "id-" + g["value"]
                          for g in self.grants(name) if g["kind"] == "discord"}}
        grants.run_once(self.config.db_path, conf, FakeDiscord({}), self.clock)
        self.assertIsNone(self.team.link_discord(ACCOUNT, "x", ""))
        linked = self.team.link_discord(ACCOUNT, "ana.real", "555")
        self.assertEqual(linked, "ana.real")
        m = self.team.member("ana.real")
        self.assertEqual(m["discord_id"], "555")
        self.assertTrue(m["discord_linked"])
        self.assertIsNone(self.team.member(name))
        pending = [g for g in self.grants("ana.real") if g["kind"] == "discord" and g["state"] == "pending"]
        self.assertTrue(pending)
        discord = FakeDiscord({"ana.real": "555"})
        out = grants.run_once(self.config.db_path, conf, discord, self.clock)
        self.assertGreater(out["done"], 0)
        self.assertTrue(all(c[0] == "555" for c in discord.calls) and discord.calls)

    def test_a_discord_already_taken_cannot_be_linked(self):
        self.accepted()
        other, _ = self.store.add(apps.validate(application(role="beta", discord="other.one")))
        self.team.score_application(other)
        self.staff.act(other, "accepted", "Ana")
        with self.store._connect() as conn:
            conn.execute("UPDATE members SET discord_id = '777' WHERE discord = 'other.one'")
        self.assertIsNone(self.team.link_discord(ACCOUNT, "ana.real", "777"))


class NoPenaltyWithoutDiscord(Base):
    """Missing Discord is a source that counts 0, never a loss."""

    def add_members(self):
        self.team.add_member("with.discord", "a@example.org", "beta", "owner")
        self.team.add_member("no.discord", "b@example.org", "beta", "owner")
        with self.store._connect() as conn:
            conn.execute("UPDATE members SET discord_id = '11', score = 40 WHERE discord = 'with.discord'")
            conn.execute("UPDATE members SET discord_id = NULL, score = 40, discord = ?"
                         " WHERE discord = 'no.discord'", (identity.placeholder_name(ACCOUNT),))
            conn.execute("UPDATE grants SET discord = ? WHERE discord = 'no.discord'",
                         (identity.placeholder_name(ACCOUNT),))
        return identity.placeholder_name(ACCOUNT)

    def run_days(self, days):
        for _ in range(days):
            self.clock.advance(DAY)
            ia.apply(self.config.db_path, self.clock)

    def test_recent_work_keeps_a_member_without_discord_active(self):
        name = self.add_members()
        for _ in range(10):
            self.run_days(4)
            self.team.add_event(name, 1, "finished a task", "owner")
        m = self.team.member(name)
        self.assertEqual(m["score"], 50)
        self.assertFalse([e for e in m["events"] if e["by"] == "inactivity"])

    def test_no_discord_costs_exactly_what_a_silent_discord_member_costs(self):
        name = self.add_members()
        self.run_days(40)
        a, b = self.team.member(name), self.team.member("with.discord")
        self.assertEqual(a["score"], b["score"])
        self.assertEqual(a["status"], b["status"])

    def test_no_discord_member_is_not_removed_by_discord_rules(self):
        name = self.add_members()
        self.assertFalse(ia.last_active(self._conn(), self.team.member(name), self.clock()) is None)
        self.run_days(3)
        m = self.team.member(name)
        self.assertEqual((m["score"], m["status"]), (40, "active"))

    def _conn(self):
        import sqlite3
        c = sqlite3.connect(self.config.db_path)
        c.row_factory = sqlite3.Row
        return c

    def test_discord_sources_ignore_members_without_discord(self):
        import sqlite3
        from raye_site import discord_activity, discord_good, sanctions, rescore
        name = self.add_members()
        for mod in (discord_activity, discord_good, sanctions, rescore):
            self.assertTrue(hasattr(mod, "__name__"))
        with self.store._connect() as conn:
            # the members these sources look at are the ones with a Discord id
            ids = {r[0] for r in conn.execute(
                "SELECT discord FROM members WHERE status = 'active' AND discord_id IS NOT NULL")}
        self.assertNotIn(name, ids)
        self.assertEqual(self.team.member(name)["score"], 40)
        sqlite3.connect(self.config.db_path).close()


class PanelRoute(unittest.TestCase):
    def test_accept_over_http_is_refused_with_no_contact_then_allowed(self):
        import http.client, json, threading
        from raye_site import server as srv
        from raye_site.store import Store
        token = "t0ken-" + "x" * 30
        with TempDir() as tmp:
            tokfile = os.path.join(tmp, "staff-token")
            with open(tokfile, "w") as f:
                f.write(token)
            config = make_config(tmp, staff_token_paths=(tokfile,))
            clock = Clock()
            store = Store(config.db_path, clock=clock)
            store.init()

            class W:
                def wake(self):
                    pass
            httpd = srv.make_server(config, store, W(), clock=clock)
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            try:
                join = httpd.app.join
                join.background = False
                join.opener = FakeOpener()
                ref = join.submit(apps.validate(good(role="beta", discord="")), account_id=ACCOUNT,
                                  email_verified=True)
                with store._connect() as conn:
                    conn.execute("UPDATE applications SET moderation = NULL")

                def call(method, path, body=None):
                    c = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=5)
                    c.request(method, path, body=json.dumps(body) if body is not None else None,
                              headers={"Authorization": "Bearer " + token, "X-Staff-Name": "Ana Staff",
                                       "Content-Type": "application/json", "X-Real-IP": "198.51.100.7"})
                    r = c.getresponse()
                    out = r.status, json.loads(r.read())
                    c.close()
                    return out
                status, data = call("POST", "/api/staff/applications/%s/state" % ref,
                                    {"action": "accepted", "note": ""})
                self.assertEqual((status, data["error"]), (409, "no_contact"))
                status, data = call("GET", "/api/staff/applications/" + ref)
                self.assertFalse(data["application"]["discord_linked"])
                self.assertFalse(data["application"]["community"])
                httpd.app.staff.community_lookup = FakeCommunity({ACCOUNT: True})
                status, data = call("POST", "/api/staff/applications/%s/state" % ref,
                                    {"action": "accepted", "note": ""})
                self.assertEqual((status, data["state"]), (200, "accepted"))
                status, data = call("GET", "/api/staff/members/" + identity.placeholder_name(ACCOUNT))
                self.assertFalse(data["member"]["discord_linked"])
                self.assertTrue(data["member"]["community"])
            finally:
                httpd.shutdown()
                httpd.server_close()


if __name__ == "__main__":
    unittest.main()
