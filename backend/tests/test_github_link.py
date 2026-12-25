"""Developers and translators connect their GitHub account: a typed name is not
enough, and one GitHub account is on one member only."""

import io
import json
import re
import sqlite3
import subprocess
import tempfile
import threading
import unittest
import urllib.parse
from contextlib import closing
from pathlib import Path

from helpers import Clock, TempDir, make_config
from raye_site import applications, grants, join_oauth, server
from raye_site.store import Store
from raye_site.team import Team
import test_join_oauth

WEBSITE = Path(__file__).resolve().parents[2]
WHY = "I have been writing C++ and QML desktop code for years and want to help."
TOKEN = "t0ken-" + "x" * 30


class Provider:
    """Discord and GitHub answering for one person at a time."""

    def __init__(self):
        self.discord = ("554847371561926667", "alice_dev")
        self.github = (424242, "alice-octocat")

    def open(self, req, timeout=10):
        answer = {join_oauth.DISCORD_TOKEN: {"access_token": "d"}, join_oauth.GITHUB_TOKEN: {"access_token": "g"},
                  join_oauth.DISCORD_ME: {"id": self.discord[0], "username": self.discord[1]},
                  join_oauth.GITHUB_ME: {"id": self.github[0], "login": self.github[1]}}[req.full_url]
        return io.BytesIO(json.dumps(answer).encode())


class Base(unittest.TestCase):
    request = test_join_oauth.JoinOAuthTests.request
    PROVIDERS = ("discord", "github")
    CONFIG = {}

    def setUp(self):
        self.tmp = self.enterContext(TempDir())
        paths = {}
        for name in self.PROVIDERS:
            env = Path(self.tmp) / (name + "-oauth.env")
            env.write_text("%s_CLIENT_ID=id\n%s_CLIENT_SECRET=secret\n" % ((name.upper(),) * 2))
            paths[name + "_oauth_paths"] = (str(env),)
        tokfile = Path(self.tmp) / "staff-token"
        tokfile.write_text(TOKEN + "\n")
        self.config = make_config(self.tmp, oauth_base_url="https://rayelinux.com",
                                  staff_token_paths=(str(tokfile),), **paths, **self.CONFIG)
        self.clock = Clock()
        self.app = server.App(self.config, Store(self.config.db_path), None, self.clock)
        self.app.join_oauth.opener = self.provider = Provider()
        self.app.join.background = False
        self.app.moderator.ai = lambda a: ("approve", "ok")
        self.app.team.ai = None
        self.app.staff.on_change = lambda: None     # no mail thread
        self.store, self.team, self.staff = self.app.join.store, self.app.team, self.app.staff

    def connect(self, provider, cookie=None):
        headers = {"Cookie": cookie} if cookie else {}
        _, h, _ = self.request("GET", "/api/oauth/%s/start?return=/en/join/developer/" % provider,
                               headers=headers)
        cookie = h["Set-Cookie"].split(";", 1)[0]
        state = urllib.parse.parse_qs(urllib.parse.urlsplit(h["Location"]).query)["state"][0]
        _, h, _ = self.request("GET", "/api/oauth/%s/callback?code=c&state=%s" % (provider, state),
                               headers={"Cookie": cookie})
        self.assertIn("?oauth=" + provider, h["Location"])
        return cookie

    def session(self, discord=None, github=None):
        cookie = None
        if discord:
            self.provider.discord = discord
            cookie = self.connect("discord")
        if github:
            self.provider.github = github
            cookie = self.connect("github", cookie)
        return cookie

    def apply(self, cookie=None, **over):
        body = dict({"role": "developer", "lang": "en", "email": "alice@example.com", "discord": "",
                     "languages": "English", "skills": "Ten years of C++ and QML.", "why": WHY,
                     "links": "https://github.com/alice-octocat/plasma-widget",
                     "consent": True, "verify_consent": True}, **over)
        status, _, raw = self.request("POST", "/api/join", body=body,
                                      headers={"Cookie": cookie} if cookie else {})
        return status, json.loads(raw)

    def apply_ok(self, cookie=None, **over):
        status, answer = self.apply(cookie, **over)
        self.assertEqual(status, 200, answer)
        return answer["reference"]

    def staff_call(self, method, path, body=None):
        status, _, raw = self.request(method, "/api/staff/" + path, body=body, headers={
            "Authorization": "Bearer " + TOKEN, "X-Staff-Name": "Ana Staff"})
        return status, json.loads(raw)

    def accept(self, ref):
        return self.staff_call("POST", "applications/%s/state" % ref, {"action": "accepted"})

    def member(self, name, github=None, github_id=None, **over):
        cols = dict({"discord": name, "github": github, "github_id": github_id, "joined_at": self.clock(),
                     "roles": '["site:developer"]', "score": 40}, **over)
        with closing(sqlite3.connect(self.config.db_path)) as conn, conn:
            conn.execute("INSERT INTO members (%s) VALUES (%s)" % (
                ", ".join(cols), ", ".join("?" * len(cols))), tuple(cols.values()))

    def record(self, name):
        m = self.team.member(name)
        return m and (m["github"], m["github_id"], m["github_state"])


class RequiredTests(Base):
    def test_the_two_roles_must_connect_github_and_a_typed_name_is_not_enough(self):
        cookie = self.session(discord=("1", "alice_dev"))
        for role in ("developer", "translator"):
            for lang, words in (("en", "Connect GitHub"), ("fr", "Connecter GitHub")):
                with self.subTest(role=role, lang=lang):
                    status, answer = self.apply(cookie, role=role, lang=lang, github="alice-octocat",
                                                github_id="424242")
                    self.assertEqual((status, answer["error"]), (400, "github_link"))
                    self.assertIn(words, answer["message"])
        self.assertEqual(self.store.list(), [])

    def test_the_other_roles_do_not_change(self):
        for n, role in enumerate(r for r in applications.DISCORD_ROLES
                                 if r not in applications.GITHUB_REQUIRED):
            with self.subTest(role=role):
                ref = self.apply_ok(role=role, discord="user%d" % n, email="u%d@example.com" % n)
                self.assertIsNone(self.store.get(ref)["github"])

    def test_the_connected_account_is_kept_and_what_is_sent_is_ignored(self):
        ref = self.apply_ok(self.session(github=(424242, "alice-octocat")), discord="alice_dev",
                            github="somebody-else", github_id="1")
        app = self.store.get(ref)
        self.assertEqual((app["github"], app["github_id"]), ("alice-octocat", "424242"))
        message = json.dumps(applications.staff_message(app))
        self.assertIn("alice-octocat (verified)", message)

    def test_a_wrong_state_cookie_or_code_connects_nothing(self):
        _, h, _ = self.request("GET", "/api/oauth/github/start?return=/en/join/developer/")
        cookie = h["Set-Cookie"].split(";", 1)[0]
        state = urllib.parse.parse_qs(urllib.parse.urlsplit(h["Location"]).query)["state"][0]
        other = "raye_join_oauth=" + "a" * 43
        for query, sent in (("code=c&state=wrong", cookie), ("code=c&state=" + state, other),
                            ("error=access_denied&state=" + state, cookie)):
            with self.subTest(query=query[:12]):
                _, h, _ = self.request("GET", "/api/oauth/github/callback?" + query, headers={"Cookie": sent})
                self.assertIn("oauth_error=github", h["Location"])
                self.assertEqual(self.apply(cookie, discord="alice_dev")[1]["error"], "github_link")

    def test_the_form_without_javascript_says_it_in_both_languages(self):
        for lang, words in (("en", "Connect your GitHub account"), ("fr", "Connectez votre compte GitHub")):
            body = urllib.parse.urlencode({"role": "translator", "lang": lang, "github": "typed"})
            status, headers, raw = self.form(body)
            with self.subTest(lang=lang):
                self.assertEqual(status, 400)
                self.assertIn("text/html", headers["Content-Type"])
                self.assertIn(words, raw.decode())

    def form(self, body, cookie=None):
        import http.client
        from types import SimpleNamespace
        from unittest.mock import Mock
        head = ("POST /api/join HTTP/1.1\r\nHost: rayelinux.com\r\nConnection: close\r\n"
                "Content-Type: application/x-www-form-urlencoded\r\nContent-Length: %d\r\n%s\r\n"
                % (len(body), "Cookie: %s\r\n" % cookie if cookie else ""))
        out, conn = io.BytesIO(), Mock()
        conn.makefile.return_value = io.BytesIO((head + body).encode())
        conn.sendall.side_effect = out.write
        server.Handler(conn, ("127.0.0.1", 1), SimpleNamespace(app=self.app))
        out.seek(0)
        with closing(http.client.HTTPResponse(Mock(**{"makefile.return_value": out}))) as r:
            r.begin()
            return r.status, dict(r.getheaders()), r.read()

    def test_the_status_tells_the_form(self):
        self.assertEqual(json.loads(self.request("GET", "/api/oauth/status")[2])["require"], {"github": True})


class NotConfiguredTests(Base):
    """A missing setting must never close the form: the typed name comes back."""
    PROVIDERS = ("discord",)

    def test_the_typed_name_is_taken_and_marked_typed(self):
        ref = self.apply_ok(discord="alice_dev", github="https://github.com/alice-octocat")
        app = self.store.get(ref)
        self.assertEqual((app["github"], app["github_id"]), ("alice-octocat", None))
        self.assertIn("alice-octocat (typed)", json.dumps(applications.staff_message(app)))
        self.assertEqual(self.apply(discord="other", email="o@example.com")[1]["error"], "github")
        self.assertEqual(self.accept(ref)[0], 200)
        self.assertEqual(self.record("alice_dev"), ("alice-octocat", None, "typed"))
        self.assertFalse(json.loads(self.request("GET", "/api/oauth/status")[2])["require"]["github"])


class ForcedWithoutSettingTests(NotConfiguredTests):
    CONFIG = {"join_require_github": "1"}


class SwitchedOffTests(Base):
    CONFIG = {"join_require_github": "0"}

    def test_off_means_the_typed_name_is_enough(self):
        ref = self.apply_ok(discord="alice_dev", github="alice-octocat")
        self.assertIsNone(self.store.get(ref)["github_id"])


class OneMemberTests(Base):
    def test_acceptance_links_the_member(self):
        ref = self.apply_ok(self.session(("1", "alice_dev"), (424242, "alice-octocat")))
        shown = self.staff_call("GET", "applications/" + ref)[1]["application"]
        self.assertEqual((shown["github"], shown["github_state"], shown["github_conflict"]),
                         ("alice-octocat", "verified", []))
        self.assertEqual(self.accept(ref)[0], 200)
        self.assertEqual(self.record("alice_dev"), ("alice-octocat", "424242", "verified"))

    def test_the_account_of_another_active_member_is_refused_without_a_name(self):
        self.member("bob.dev", "alice-octocat", "424242", discord_id="2")
        status, answer = self.apply(self.session(("1", "alice_dev"), (424242, "New-Name")))
        self.assertEqual((status, answer["error"]), (409, "github_taken"))
        self.assertNotIn("bob", json.dumps(answer))
        self.assertEqual(self.store.list(), [])

    def test_the_same_person_can_ask_for_a_second_role(self):
        who = (("1", "alice_dev"), (424242, "alice-octocat"))
        self.accept(self.apply_ok(self.session(*who)))
        ref = self.apply_ok(self.session(*who), role="translator")
        self.assertEqual(self.accept(ref)[0], 200)
        self.assertIn("site:translator", self.team.member("alice_dev")["roles"])
        # known by the Discord id, even under a new Discord name
        self.apply_ok(self.session(("1", "alice_new"), who[1]), email="new@example.com")

    def test_a_name_somebody_else_typed_does_not_stop_its_owner(self):
        self.member("bob.dev", "Alice-Octocat")
        ref = self.apply_ok(self.session(("1", "alice_dev"), (424242, "alice-octocat")))
        self.assertEqual(self.staff_call("GET", "applications/" + ref)[1]["application"]["github_conflict"],
                         ["bob.dev"])
        self.assertEqual(self.staff_call("GET", "members/bob.dev")[1]["member"]["github_conflict"], [])
        # nothing moves by itself: staff is told, and the application waits
        status, answer = self.accept(ref)
        self.assertEqual((status, answer["error"], answer["names"]), (409, "github_taken", ["bob.dev"]))
        self.assertEqual(self.store.get(ref)["status"], "pending")
        self.assertIsNone(self.store.get(ref)["decided_by"])
        self.assertIsNone(self.team.member("alice_dev"))
        self.assertEqual(self.record("bob.dev"), ("Alice-Octocat", None, "typed"))
        self.assertIn("accept refused", [r["action"] for r in self.staff.log_rows()])
        self.assertEqual(self.mails(ref), ["received"])
        # staff corrects bob, then the same application goes through
        self.assertEqual(self.staff_call("POST", "members/bob.dev/github", {"login": ""})[0], 200)
        self.assertEqual(self.accept(ref)[0], 200)
        self.assertEqual(self.record("alice_dev"), ("alice-octocat", "424242", "verified"))

    def mails(self, ref):
        with closing(sqlite3.connect(self.config.db_path)) as conn:
            return [r[0] for r in conn.execute("SELECT kind FROM app_mail WHERE app_id = ?", (ref,))]

    def test_two_applications_with_one_github_accepted_together(self):
        for n in range(8):
            gh = (7000 + n, "racer-%d" % n)
            refs = [self.apply_ok(self.session((str(n) + d, "racer%d%s" % (n, d)), gh),
                                  email="%s%d@example.com" % (d, n)) for d in "12"]
            self.clock.advance(3600)            # the hourly limit of the form
            start, done = threading.Barrier(2), []

            def run(ref):
                start.wait()
                try:
                    done.append(self.staff.act(ref, "accepted", "ana"))
                except Exception as exc:
                    done.append(type(exc).__name__)
            threads = [threading.Thread(target=run, args=(r,)) for r in refs]
            [t.start() for t in threads]
            [t.join() for t in threads]
            self.assertEqual(sorted(done), ["GithubTaken", "accepted"])
            self.assertEqual(sorted(self.store.get(r)["status"] for r in refs), ["approved", "pending"])
            self.assertEqual(len([m for m in self.team.members() if m["github"] == gh[1]]), 1)

    def test_the_other_roles_are_accepted_without_the_shared_name(self):
        self.member("bob.dev", "shared")
        ref = self.apply_ok(role="beta", discord="eve.beta", github="Shared")
        self.assertEqual(self.accept(ref)[0], 200)
        self.assertEqual(self.record("eve.beta"), (None, None, None))
        self.assertIn("bob.dev", " ".join(e["reason"] for e in self.team.member("eve.beta")["events"]))

    def test_the_database_itself_refuses_a_second_member(self):
        self.member("one", "x", "9")
        with self.assertRaises(sqlite3.IntegrityError):
            self.member("two", "y", "9")
        self.member("three", "typed")
        self.member("four", "typed")            # typed names are not unique: old data stays valid

    def test_the_account_of_a_revoked_member_waits_for_staff(self):
        self.member("old.name", "alice-octocat", "424242", status="revoked", roles="[]")
        ref = self.apply_ok(self.session(("1", "alice_dev"), (424242, "alice-octocat")))
        self.assertEqual(self.accept(ref)[1]["names"], ["old.name"])
        self.assertEqual(self.staff_call("POST", "members/old.name/github", {"login": ""})[0], 200)
        self.assertEqual(self.accept(ref)[0], 200)

    def test_a_connected_account_replaces_a_typed_name(self):
        self.member("alice_dev", "wrong-name", discord_id="1")
        self.accept(self.apply_ok(self.session(("1", "alice_dev"), (424242, "alice-octocat")), role="translator"))
        self.assertEqual(self.record("alice_dev"), ("alice-octocat", "424242", "verified"))
        self.assertIn("wrong-name", self.team.member("alice_dev")["events"][1]["reason"])

    def test_a_typed_discord_name_does_not_change_the_record_of_that_member(self):
        for gid, (name, had) in enumerate((("carol.dev", "carol-gh"), ("dave.dev", None)), 50):
            with self.subTest(name=name):
                self.member(name, had, discord_id="id-" + name, account_id="0" * 32)
                ref = self.apply_ok(self.session(github=(gid, "mallory-" + name[0])),
                                    discord=name, email=name + "@example.com")
                self.accept(ref)
                self.assertNotEqual(self.record(name)[2], "verified")
                if had:
                    self.assertEqual(self.record(name)[0], had)

    def test_an_open_application_takes_the_account_connected_later(self):
        first = self.store.add(dict(applications.validate({
            "role": "developer", "email": "a@example.com", "discord": "alice_dev", "why": WHY, "github": "typo",
            "links": "https://example.org/x", "consent": "1", "verify_consent": "1"}), discord_id="1"))[0]
        again = self.apply_ok(self.session(("1", "alice_dev"), (424242, "alice-octocat")))
        self.assertEqual(again, first)
        self.assertEqual(self.store.get(first)["github_id"], "424242")
        # a stranger who types the same Discord name changes nothing
        self.apply_ok(self.session(github=(5, "mallory")), discord="alice_dev", email="m@example.com")
        self.assertEqual(self.store.get(first)["github"], "alice-octocat")


class StaffCorrectionTests(Base):
    def set(self, name, login):
        return self.staff_call("POST", "members/%s/github" % name, {"login": login})

    def test_a_hand_correction_is_marked_and_drops_the_connected_account(self):
        self.member("alice_dev", "alice-octocat", "424242")
        self.assertEqual(self.set("alice_dev", "alice-octocat")[0], 200)      # saved unchanged
        self.assertEqual(self.record("alice_dev")[2], "verified")
        status, answer = self.set("alice_dev", "alice-work")
        self.assertEqual((status, answer["member"]["github_state"]), (200, "staff"))
        self.assertEqual(self.record("alice_dev"), ("alice-work", None, "staff"))
        self.set("alice_dev", "")
        self.assertEqual(self.record("alice_dev"), (None, None, None))

    def test_it_follows_the_one_member_rule(self):
        self.member("alice_dev", "alice-octocat", "424242")
        self.member("bob.dev", "bob-gh")
        status, answer = self.set("bob.dev", "ALICE-octocat")
        self.assertEqual((status, answer["error"], answer["names"]), (409, "github_taken", ["alice_dev"]))
        self.assertEqual(self.record("bob.dev"), ("bob-gh", None, "typed"))

    def test_clearing_a_name_never_takes_the_role_for_an_old_question(self):
        self.member("bob.dev", "bob-gh", discord_id="77")
        with closing(sqlite3.connect(self.config.db_path)) as conn, conn:
            conn.execute("INSERT INTO github_asks (discord, channel, after, asked_at) VALUES"
                         " ('bob.dev', 'c', '1', ?)", (self.clock() - 5 * 86400,))
        self.set("bob.dev", "")
        grants.run_once(self.config.db_path, {"roles": {}, "guild": "1"}, FakeDiscord(), self.clock)
        self.assertEqual(self.team.member("bob.dev")["status"], "active")


class MemberPageTests(Base):
    """/api/team/github: a present member proves Discord, then GitHub, then confirms."""
    PATH = "/api/team/github"

    def page(self, cookie=None, lang="en-US,en"):
        status, _, raw = self.request("GET", self.PATH, headers=dict(
            {"Accept-Language": lang}, **({"Cookie": cookie} if cookie else {})))
        return status, raw.decode()

    def token(self, cookie):
        return re.search(r'name="t" value="([0-9a-f]+)"', self.page(cookie)[1]).group(1)

    def confirm(self, cookie, token=None, **headers):
        status, _, raw = self.request("POST", self.PATH, body={"t": token or self.token(cookie)},
                                      headers=dict({"Cookie": cookie}, **headers))
        return status, raw.decode()

    def test_the_way_through_without_a_raye_account(self):
        self.member("alice_dev", "wrong-name", discord_id="1")
        self.assertIn("/api/oauth/discord/start?return=/api/team/github", self.page()[1])
        cookie = self.session(("1", "alice_new_name"))
        text = self.page(cookie)[1]
        self.assertIn("wrong-name (typed, not connected)", text)
        self.assertIn("/api/oauth/github/start?return=/api/team/github", text)
        self.provider.github = (424242, "alice-octocat")
        self.connect("github", cookie)
        self.assertIn("alice-octocat", self.page(cookie)[1])
        self.assertEqual(self.record("alice_dev")[0], "wrong-name")       # looking changes nothing
        status, text = self.confirm(cookie)
        self.assertEqual(status, 200)
        self.assertIn("alice-octocat (connected)", text)
        self.assertEqual(self.record("alice_dev"), ("alice-octocat", "424242", "verified"))
        m = self.team.member("alice_dev")
        self.assertEqual((m["score"], m["roles"], m["status"]), (40, ["site:developer"], "active"))
        self.assertEqual(self.app.join_oauth.connected(cookie.split("=", 1)[1])["github"], None)

    def test_it_speaks_french(self):
        self.assertIn("Connecter Discord", self.page(lang="fr-CA,fr;q=0.9")[1])

    def test_only_an_active_member_known_by_the_discord_id(self):
        self.member("old.member", discord_id="5", status="revoked")
        self.member("alice_dev", discord_id="1")
        for who in (("5", "old.member"), ("6", "alice_dev")):       # the name alone proves nothing
            with self.subTest(who=who):
                cookie = self.session(who, (424242, "alice-octocat"))
                self.assertEqual(self.page(cookie)[0], 403)
                self.assertEqual(self.confirm(cookie, "0" * 64)[0], 403)
                self.assertIsNone(self.team.link_github(who[0], "alice-octocat", "424242"))
        self.assertEqual(self.record("alice_dev"), (None, None, None))

    def test_the_last_step_refuses_what_did_not_come_from_the_page(self):
        self.member("alice_dev", discord_id="1")
        cookie = self.session(("1", "alice_dev"), (424242, "alice-octocat"))
        token = self.token(cookie)
        self.assertEqual(self.confirm(cookie, "0" * 64)[0], 403)
        self.assertEqual(self.confirm(cookie, token, Origin="https://evil.example")[0], 403)
        self.assertEqual(self.confirm("raye_join_oauth=" + "a" * 43, token)[0], 200)     # asks for Discord
        # another account connected in a second window: the first page cannot confirm it
        self.provider.github = (5, "second")
        self.connect("github", cookie)
        self.assertEqual(self.confirm(cookie, token)[0], 403)
        self.assertEqual(self.record("alice_dev"), (None, None, None))

    def test_the_account_of_another_member_is_refused_without_a_name(self):
        self.member("bob.dev", "alice-octocat", "424242", discord_id="2")
        self.member("alice_dev", discord_id="1")
        cookie = self.session(("1", "alice_dev"), (424242, "alice-octocat"))
        status, text = self.confirm(cookie)
        self.assertEqual(status, 409)
        self.assertNotIn("bob", text)
        self.assertEqual(self.record("alice_dev"), (None, None, None))

    def test_a_name_typed_by_somebody_else_does_not_stop_the_owner_and_moves_no_point(self):
        self.member("bob.dev", "Alice-Octocat", discord_id="2")
        self.member("alice_dev", discord_id="1")
        cookie = self.session(("1", "alice_dev"), (424242, "alice-octocat"))
        self.assertEqual(self.confirm(cookie)[0], 200)
        for name, other in (("alice_dev", "bob.dev"), ("bob.dev", "alice_dev")):
            m = self.team.member(name)
            self.assertEqual(m["github_conflict"], [other])
            self.assertIn(other, m["events"][0]["reason"])
        self.assertFalse(self.team.github_event("alice-octocat", 5, "PR", "gh-pr:files#3"))
        self.assertEqual([self.team.member(n)["score"] for n in ("alice_dev", "bob.dev")], [40, 40])
        self.team.set_github("bob.dev", "", "ana")
        self.assertTrue(self.team.github_event("alice-octocat", 5, "PR", "gh-pr:files#3"))
        self.assertEqual([self.team.member(n)["score"] for n in ("alice_dev", "bob.dev")], [45, 40])

    def test_the_same_typed_name_twice_is_paid_as_before(self):
        self.member("one", "same")
        self.member("two", "same")
        self.assertTrue(self.team.github_event("same", 5, "PR", "gh-pr:files#3"))

    def test_two_members_with_one_account_at_the_same_time(self):
        self.member("a.one", discord_id="1")
        self.member("b.two", discord_id="2")
        start, done = threading.Barrier(2), []

        def run(discord_id):
            start.wait()
            try:
                done.append(self.team.link_github(discord_id, "gh", "9"))
            except Exception as exc:
                done.append(type(exc).__name__)
        threads = [threading.Thread(target=run, args=(d,)) for d in "12"]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertIn("GithubTaken", done)
        self.assertEqual(len([m for m in self.team.members() if m["github_id"]]), 1)

    def test_only_this_new_return_address_is_allowed(self):
        self.assertEqual(join_oauth.safe_return_path(self.PATH), self.PATH)
        for bad in ("/api/team/github/", "/api/team/github/x", "/api/team/githubx", "/api/team/link-account",
                    "/api/team/github?x", "//api/team/github", "/api/team/github\n", "/api/staff/panel"):
            self.assertEqual(join_oauth.safe_return_path(bad), "/en/join/", bad)


class MemberPageOffTests(Base):
    PROVIDERS = ("discord",)

    def test_without_the_github_sign_in_the_page_says_so(self):
        self.assertEqual(self.request("GET", "/api/team/github")[0], 503)


class FakeDiscord:
    def __init__(self, replies=()):
        self.replies, self.sent = list(replies), []

    def find(self, name):
        return None

    def member(self, user):
        return 0, None

    def role(self, user, role_id, add):
        return 204

    def dm(self, user, text):
        self.sent.append(text)
        return True

    def dm_open(self, user, text, extra=None):
        self.sent.append(text)
        return "c", "1"

    def call(self, method, path, body=None):
        after = int(path.split("after=")[1].split("&")[0])
        return 200, [r for r in self.replies if int(r["id"]) > after]


class OldDatabaseTests(unittest.TestCase):
    """The database of today, with typed names, even the same one twice."""

    def test_it_is_upgraded_twice_and_nothing_is_sent_or_taken(self):
        tmp = self.enterContext(TempDir())
        config, clock = make_config(tmp), Clock()
        server.App(config, Store(config.db_path), None, clock)
        with closing(sqlite3.connect(config.db_path)) as conn, conn:
            conn.execute("DROP INDEX IF EXISTS members_github_id")
            for table, col in (("members", "github_id"), ("members", "github_source"),
                               ("applications", "github_id")):
                if col in {r[1] for r in conn.execute("PRAGMA table_info(%s)" % table)}:
                    conn.execute("ALTER TABLE %s DROP COLUMN %s" % (table, col))
            for name, github in (("one", "Same"), ("two", "same"), ("three", None)):
                conn.execute("INSERT INTO members (discord, discord_id, github, roles, score, joined_at)"
                             " VALUES (?,?,?,?,?,?)", (name, "id" + name, github, '["site:developer"]', 50, clock()))
            conn.execute("INSERT INTO applications (id, role, lang, email, discord, why, consent_version,"
                         " created_at, github) VALUES ('0123456789abcdef','developer','en','a@b.ca','x','y','z',1,'g')")
        before = self.rows(config)
        for _ in range(2):
            app = server.App(config, Store(config.db_path), None, clock)
            fake = FakeDiscord()
            grants.run_once(config.db_path, {"roles": {}, "guild": "1"}, fake, clock)
            self.assertEqual(fake.sent, [])
            self.assertEqual(self.rows(config), before)
        self.assertIn("github_id", self.columns(config, "members"))
        self.assertEqual(app.join.store.get("0123456789abcdef")["github_id"], None)
        self.assertEqual(app.team.member("one")["github_conflict"], ["two"])
        with closing(sqlite3.connect(config.db_path)) as conn:
            for table in ("grants", "app_mail", "github_asks", "member_events"):
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM " + table).fetchone()[0], 0, table)

    def test_the_worker_can_run_before_the_site(self):
        tmp = self.enterContext(TempDir())
        config, clock = make_config(tmp), Clock()
        store = applications.Store(config.db_path, clock)
        store.init()
        Team(store, clock).init()
        with closing(sqlite3.connect(config.db_path)) as conn, conn:
            conn.execute("DROP INDEX members_github_id")
            conn.execute("ALTER TABLE members DROP COLUMN github_id")
        grants.run_once(config.db_path, {"roles": {}, "guild": "1"}, FakeDiscord(), clock)
        self.assertIn("github_id", self.columns(config, "members"))

    @staticmethod
    def columns(config, table):
        with closing(sqlite3.connect(config.db_path)) as conn:
            return {r[1] for r in conn.execute("PRAGMA table_info(%s)" % table)}

    @staticmethod
    def rows(config):
        with closing(sqlite3.connect(config.db_path)) as conn:
            return conn.execute("SELECT discord, github, roles, score, status FROM members"
                                " ORDER BY discord").fetchall()


class FormTests(unittest.TestCase):
    PAGES = {"en/join/developer": True, "en/join/translator": True, "rejoindre/developpement": True,
             "rejoindre/traduction": True, "en/join/beta": False, "rejoindre/moderation": False}

    def test_the_forms_offer_the_button_on_both_copies_of_the_site(self):
        for root in ("site", "site-v2/public/legacy"):
            for page, wanted in self.PAGES.items():
                with self.subTest(root=root, page=page):
                    text = (WEBSITE / root / page / "index.html").read_text(encoding="utf-8")
                    self.assertEqual("data-github-link" in text, wanted)
                    if wanted:
                        back = re.search(r'href="/api/oauth/github/start\?return=([^"]+)"', text).group(1)
                        self.assertEqual(back, "/%s/" % page)
                        self.assertEqual(join_oauth.safe_return_path(back), back)
                        self.assertNotRegex(text, r'name="github" required')

    def test_the_script_is_the_same_everywhere(self):
        source = (WEBSITE / "tools/site_v1.js").read_text(encoding="utf-8")
        for copy in ("site/assets/v1.js", "site-v2/public/assets/v1.js"):
            self.assertIn(source, (WEBSITE / copy).read_text(encoding="utf-8"))

    def test_every_error_has_its_words_in_both_languages(self):
        for key in ("github_link", "github_taken"):
            self.assertEqual(set(server.JOIN_ANSWERS[key]), {"en", "fr"})
            self.assertIn(server.JOIN_PAGES[key], server.pages.MESSAGES)

    def test_the_panel_script_is_valid(self):
        from raye_site.staff_panel import JS
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8") as f:
            f.write(JS)
            f.flush()
            try:
                self.assertEqual(subprocess.run(["node", "--check", f.name]).returncode, 0)
            except FileNotFoundError:
                self.skipTest("node is not here")


if __name__ == "__main__":
    unittest.main()
