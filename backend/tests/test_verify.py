"""Verification of applications: safe fetching, one check per module, the
ownership challenge, and the rule that nothing is ever declined on a guess."""

import socket
import unittest

from raye_site import applications as apps
from raye_site import verify as vf

from helpers import Clock, TempDir, make_config

DAY = 86400


def app(**over):
    base = {"id": "a" * 16, "role": "developer", "lang": "en", "email": "ana@example.org",
            "discord": "ana.dev", "discord_id": None, "github": "anadev",
            "links": "https://ana.example.org/me", "why": "I fix bugs in my free time.",
            "skills": "", "languages": "", "verify_consent": 1}
    base.update(over)
    return base


def levels(signals):
    return {s["level"] for s in signals}


class FetcherTests(unittest.TestCase):
    def resolver(self, ip):
        return lambda host, port, *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]

    def test_private_and_loopback_and_linklocal_addresses_are_refused(self):
        for ip in ("127.0.0.1", "10.0.0.5", "192.168.8.201", "169.254.169.254", "172.16.0.1",
                   "::1", "0.0.0.0"):
            f = vf.Fetcher(resolver=self.resolver(ip), opener=lambda *a, **k: self.fail("opened"))
            with self.assertRaises(vf.Unsafe, msg=ip):
                f.get("https://example.org/")

    def test_only_https_and_no_credentials_or_odd_ports(self):
        f = vf.Fetcher(resolver=self.resolver("93.184.216.34"),
                       opener=lambda *a, **k: self.fail("opened"))
        for url in ("http://example.org/", "file:///etc/passwd", "ftp://example.org/",
                    "https://user:pw@example.org/", "https://example.org:8080/", "https:///x"):
            with self.assertRaises(vf.Unsafe, msg=url):
                f.get(url)

    def test_a_redirect_to_a_private_address_is_not_followed(self):
        calls = []

        def resolver(host, port, *a, **k):
            ip = "10.0.0.9" if host == "internal.example.org" else "93.184.216.34"
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]

        def opener(url, timeout):
            calls.append(url)
            return 302, {"location": "https://internal.example.org/x"}, b""

        with self.assertRaises(vf.Unsafe):
            vf.Fetcher(resolver=resolver, opener=opener).get("https://example.org/")
        self.assertEqual(calls, ["https://example.org/"])

    def test_the_body_is_cut_and_the_status_returned(self):
        f = vf.Fetcher(resolver=self.resolver("93.184.216.34"),
                       opener=lambda url, timeout: (200, {}, b"x" * (vf.MAX_BYTES * 2)))
        status, text = f.get("https://example.org/")
        self.assertEqual(status, 200)
        self.assertLessEqual(len(text), vf.MAX_BYTES)


class LinkTests(unittest.TestCase):
    def test_a_page_that_names_the_applicant_is_confirmed(self):
        s = vf.check_links(app(), lambda url: (200, "Hi, I am ana.dev, github.com/anadev"))
        self.assertEqual(levels(s), {"ok"})

    def test_a_page_that_does_not_name_them_needs_proof(self):
        s = vf.check_links(app(), lambda url: (200, "John's portfolio"))
        self.assertIn("info", levels(s))
        self.assertTrue(any(x.get("needs_proof") for x in s))

    def test_a_missing_page_and_an_unsafe_address_warn(self):
        self.assertIn("warn", levels(vf.check_links(app(), lambda url: (404, ""))))

        def boom(url):
            raise vf.Unsafe("private address")
        s = vf.check_links(app(), boom)
        self.assertIn("warn", levels(s))
        self.assertIn("refused", s[0]["text"])

    def test_no_link_no_signal(self):
        self.assertEqual(vf.check_links(app(links=""), lambda u: self.fail("fetched")), [])


class GithubTests(unittest.TestCase):
    now = 1_800_000_000

    def api(self, user, repos):
        def get(path):
            if path.startswith("/users/anadev/repos"):
                return repos
            return user
        return get

    def test_an_old_account_with_own_work_is_ok(self):
        user = {"login": "anadev", "created_at": "2024-01-01T00:00:00Z", "public_repos": 5}
        repos = [{"fork": False, "pushed_at": "2026-12-01T00:00:00Z", "name": "tool"}] * 3
        s = vf.check_github(app(), self.api(user, repos), self.now)
        self.assertEqual(levels(s), {"ok"})

    def test_a_new_account_with_forks_only_warns(self):
        user = {"login": "anadev", "created_at": "2027-01-10T00:00:00Z", "public_repos": 2}
        repos = [{"fork": True, "pushed_at": "2027-01-11T00:00:00Z", "name": "linux"}] * 2
        s = vf.check_github(app(), self.api(user, repos), self.now)
        texts = " ".join(x["text"] for x in s)
        self.assertIn("warn", levels(s))
        self.assertIn("forks", texts)
        self.assertIn("days old", texts)

    def test_an_unknown_account_warns_and_no_github_is_skipped(self):
        self.assertIn("warn", levels(vf.check_github(app(), lambda p: None, self.now)))
        self.assertEqual(vf.check_github(app(github=None), lambda p: self.fail("asked"), self.now),
                         [])


class AbuseAndHistoryTests(unittest.TestCase):
    def test_disposable_email_domains_warn(self):
        s = vf.check_abuse(app(email="x@mailinator.com"), [])
        self.assertIn("warn", levels(s))
        self.assertEqual(levels(vf.check_abuse(app(), [])), set())

    def test_the_same_email_github_or_text_in_another_application(self):
        other = app(id="b" * 16, discord="someone.else")
        s = vf.check_abuse(app(), [other])
        texts = " ".join(x["text"] for x in s)
        self.assertIn("same email", texts)
        self.assertIn("same GitHub", texts)
        self.assertIn("same text", texts)
        self.assertEqual(vf.check_abuse(app(), [app(id="c" * 16, email="z@z.org", github="z",
                                                    why="Totally different words here.")]), [])

    def test_the_same_person_sending_their_text_again_is_not_a_warning(self):
        again = app(id="b" * 16)
        self.assertNotIn("warn", levels(vf.check_abuse(app(), [again])))

    def test_text_is_compared_without_case_or_punctuation(self):
        other = app(id="b" * 16, email="q@q.org", github="q", why="I FIX bugs, in my free time!!")
        self.assertIn("same text", " ".join(x["text"] for x in vf.check_abuse(app(), [other])))

    def test_discord_account_age_comes_from_the_id(self):
        now = 1_800_000_000
        new_id = str(((now - 3 * DAY) * 1000 - vf.DISCORD_EPOCH_MS) << 22)
        old_id = str(((now - 900 * DAY) * 1000 - vf.DISCORD_EPOCH_MS) << 22)
        self.assertIn("warn", levels(vf.check_internal(app(discord_id=new_id), None, [], now)))
        self.assertEqual(levels(vf.check_internal(app(discord_id=old_id), None, [], now)), {"ok"})

    def test_earlier_declines_and_the_trust_history_are_shown(self):
        s = vf.check_internal(app(), {"score": 12, "frozen": 1, "status": "revoked"},
                              [{"status": "declined"}], 1_800_000_000)
        texts = " ".join(x["text"] for x in s)
        self.assertIn("declined", texts)
        self.assertIn("revoked", texts)
        self.assertIn("frozen", texts)

    def test_boilerplate_text_is_only_a_hint(self):
        s = vf.check_text(app(why="I am passionate about open source and I am excited to leverage "
                                  "my skills to contribute to your amazing project."))
        self.assertEqual(levels(s), {"info"})
        self.assertEqual(vf.check_text(app()), [])


class SummaryTests(unittest.TestCase):
    def test_a_warning_means_a_human_and_nothing_is_ever_declined(self):
        self.assertEqual(vf.summarize([{"level": "ok"}])["verdict"], "clear")
        self.assertEqual(vf.summarize([{"level": "ok"}, {"level": "warn", "text": "x"}])["verdict"],
                         "review")
        self.assertEqual(vf.summarize([{"level": "warn", "text": "x"}] * 9)["verdict"], "review")
        self.assertEqual(vf.summarize([])["verdict"], "review")      # nothing checked: a human


class Base(unittest.TestCase):
    def setUp(self):
        self.tmpctx = TempDir()
        self.tmp = self.tmpctx.__enter__()
        self.clock = Clock()
        config = make_config(self.tmp)
        self.store = apps.Store(config.db_path, self.clock)
        self.store.init()
        self.v = vf.Verifier(self.store, self.clock)
        self.v.init()

    def tearDown(self):
        self.tmpctx.__exit__(None, None, None)

    def make(self, **over):
        fields = {"role": "developer", "lang": "en", "email": "ana@example.org",
                  "discord": "ana.dev", "languages": "", "skills": "",
                  "why": "I fix bugs in my free time and I read the code.", "github": "anadev",
                  "links": "https://ana.example.org/me", "verify_consent": True}
        fields.update(over)
        ref, _ = self.store.add(fields)
        return ref

    def rows(self, sql, *args):
        with self.store._connect() as conn:
            return [dict(r) for r in conn.execute(sql, args)]


class VerifierTests(Base):
    def test_without_consent_nothing_leaves_the_server(self):
        ref = self.make(verify_consent=False)
        out = self.v.run(ref, fetch=lambda u: self.fail("fetched"), api=lambda p: self.fail("api"))
        self.assertEqual(out["summary"]["verdict"], "review")
        self.assertTrue(any("consent" in s["text"] for s in out["checks"]))

    def test_checks_are_stored_with_the_application_and_replaced_on_rerun(self):
        ref = self.make()
        fetch = lambda u: (200, "ana.dev")
        api = lambda p: ([{"fork": False, "pushed_at": "2026-12-01T00:00:00Z", "name": "t"}]
                         if "repos" in p else {"created_at": "2020-01-01T00:00:00Z"})
        out = self.v.run(ref, fetch=fetch, api=api)
        self.assertTrue(out["checks"])
        n = len(self.v.checks(ref))
        self.v.run(ref, fetch=fetch, api=api)
        self.assertEqual(len(self.v.checks(ref)), n)

    def test_every_signal_names_its_source(self):
        ref = self.make()
        out = self.v.run(ref, fetch=lambda u: (404, ""), api=lambda p: None)
        for s in out["checks"]:
            self.assertTrue(s["source"], s)


class ChallengeTests(Base):
    def test_a_code_is_made_once_and_expires_in_seven_days(self):
        ref = self.make()
        c = self.v.challenge(ref)
        self.assertTrue(c["code"].startswith("raye-verify-"))
        self.assertEqual(self.v.challenge(ref)["code"], c["code"])
        self.assertEqual(c["expires_at"], self.clock() + 7 * DAY)

    def test_the_code_found_on_the_site_confirms_ownership(self):
        ref = self.make()
        code = self.v.challenge(ref)["code"]
        pages = {"https://ana.example.org/me": (200, "hello"),
                 "https://ana.example.org/.well-known/raye-verify.txt": (200, code)}
        out = self.v.check_challenge(ref, fetch=lambda u: pages.get(u, (404, "")),
                                     api=lambda p: None)
        self.assertEqual(out["state"], "verified")
        self.assertTrue(any(s["level"] == "ok" and "ownership" in s["text"]
                            for s in self.v.checks(ref)))

    def test_the_code_in_the_github_profile_readme_counts(self):
        ref = self.make()
        code = self.v.challenge(ref)["code"]
        pages = {"https://raw.githubusercontent.com/anadev/anadev/HEAD/README.md": (200, code)}
        out = self.v.check_challenge(ref, fetch=lambda u: pages.get(u, (404, "")),
                                     api=lambda p: None)
        self.assertEqual(out["state"], "verified")

    def test_a_meta_tag_on_a_page_the_applicant_names_counts(self):
        ref = self.make()
        code = self.v.challenge(ref)["code"]
        page = '<html><head><meta name="raye-verify" content="%s"></head></html>' % code
        out = self.v.check_challenge(
            ref, fetch=lambda u: (200, page) if u == "https://ana.example.org/about" else (404, ""),
            api=lambda p: None, extra=["https://ana.example.org/about"])
        self.assertEqual(out["state"], "verified")

    def test_a_named_page_must_be_https(self):
        ref = self.make()
        code = self.v.challenge(ref)["code"]
        seen = []
        out = self.v.check_challenge(ref, fetch=lambda u: seen.append(u) or (200, code),
                                     api=lambda p: None, extra=["http://x.example.org/a", "ftp://y/z"])
        self.assertNotIn("http://x.example.org/a", seen)
        self.assertEqual([u for u in seen if u.startswith("ftp")], [])

    def test_the_follow_up_page_needs_the_right_code(self):
        ref = self.make()
        code = self.v.challenge(ref)["code"]
        self.assertEqual(self.v.follow_up(ref, code)["code"], code)
        self.assertIsNone(self.v.follow_up(ref, "raye-verify-000000000000"))
        self.assertIsNone(self.v.follow_up("0" * 16, code))
        self.assertIsNone(self.v.follow_up(ref, None))

    def test_the_email_links_to_the_follow_up_form(self):
        ref = self.make()
        self.v.challenge(ref)
        msg = self.v.challenge_email(ref)
        body = msg.get_body(("html", "plain")).get_content()
        self.assertIn("/api/team/verify?ref=" + ref, body)

    def test_a_code_in_a_dns_txt_record_counts(self):
        ref = self.make()
        code = self.v.challenge(ref)["code"]
        out = self.v.check_challenge(
            ref, fetch=lambda u: (404, ""), api=lambda p: None,
            txt=lambda name: [code] if name == "_raye-verify.ana.example.org" else [])
        self.assertEqual(out["state"], "verified")

    def test_a_wrong_code_does_not_verify(self):
        ref = self.make()
        self.v.challenge(ref)
        out = self.v.check_challenge(ref, fetch=lambda u: (200, "raye-verify-000000000000"),
                                     api=lambda p: None)
        self.assertEqual(out["state"], "pending")

    def test_reminder_then_expiry_then_a_human(self):
        ref = self.make()
        self.v.challenge(ref)
        self.clock.advance(5 * DAY + 1)
        self.assertEqual(self.v.tick(), {"reminded": [ref], "expired": []})
        self.assertEqual(self.v.tick(), {"reminded": [], "expired": []})
        self.clock.advance(3 * DAY)
        self.assertEqual(self.v.tick(), {"reminded": [], "expired": [ref]})
        self.assertEqual(self.v.challenge_row(ref)["state"], "expired")
        self.assertTrue(any("human" in s["text"] for s in self.v.checks(ref)))

    def test_pending_challenges_are_looked_at_once_an_hour(self):
        ref = self.make()
        self.v.challenge(ref)
        self.assertEqual([r["app_id"] for r in self.v.pending_challenges(3600)], [ref])
        self.v.check_challenge(ref, fetch=lambda u: (404, ""), api=lambda p: None)
        self.assertEqual(self.v.pending_challenges(3600), [])
        self.clock.advance(3601)
        self.assertEqual(len(self.v.pending_challenges(3600)), 1)

    def test_the_email_has_the_code_the_questions_and_comes_from_no_reply(self):
        ref = self.make(lang="fr")
        c = self.v.challenge(ref)
        msg = self.v.challenge_email(ref)
        self.assertIn("no-reply@rayelinux.com", msg["From"])
        body = msg.get_body(("plain",)).get_content()
        self.assertIn(c["code"], body)
        self.assertIn("_raye-verify", body)
        self.assertEqual(msg["Content-Language"], "fr")

    def test_the_mail_is_queued_once_for_the_sender(self):
        ref = self.make()
        self.v.challenge(ref)
        self.assertTrue(self.v.queue_challenge_mail(ref))
        self.assertFalse(self.v.queue_challenge_mail(ref))
        self.assertEqual(len(self.rows("SELECT * FROM kit_mail WHERE key = ?",
                                       "challenge:" + ref)), 1)


class EvaluateTests(Base):
    def test_the_evaluation_counts_flags_against_human_decisions(self):
        a = self.make(discord="good.one", email="g@example.org", github="gone",
                      why="I have read the kernel and I fix small bugs for fun.")
        b = self.make(discord="bad.one", email="b@mailinator.com", github="bone",
                      why="Please accept me, I am very motivated to join.")
        with self.store._connect() as conn, conn:
            conn.execute("UPDATE applications SET status = 'approved' WHERE id = ?", (a,))
            conn.execute("UPDATE applications SET status = 'declined' WHERE id = ?", (b,))
        out = vf.evaluate(self.store.path, now=self.clock())
        self.assertEqual((out["approved"], out["declined"]), ([0, 1], [1, 1]))
        self.assertEqual((out["flag_precision"], out["false_alarm"]), (1.0, 0.0))


class ConsentTests(unittest.TestCase):
    def test_the_form_needs_the_verification_consent(self):
        from test_applications import good
        with self.assertRaises(ValueError) as cm:
            apps.validate(good(verify_consent=False))
        self.assertEqual(str(cm.exception), "verify_consent")
        self.assertTrue(apps.validate(good(verify_consent=True))["verify_consent"])
        self.assertTrue(apps.validate(good(verify_consent="on"))["verify_consent"])

    def test_the_consent_is_stored_with_the_application(self):
        with TempDir() as tmp:
            store = apps.Store(make_config(tmp).db_path)
            store.init()
            from test_applications import good
            ref, _ = store.add(apps.validate(good(verify_consent=True)))
            self.assertEqual(store.get(ref)["verify_consent"], 1)


if __name__ == "__main__":
    unittest.main()


class FollowUpPageTests(unittest.TestCase):
    def test_the_page_shows_the_code_and_a_form_while_pending(self):
        from raye_site import pages
        view = {"state": "pending", "code": "raye-verify-abc123abc123", "lang": "fr"}
        html = pages.render_verify(view, "a" * 16)
        for part in ("raye-verify-abc123abc123", 'action="/api/team/verify"', "Vérifier maintenant"):
            self.assertIn(part, html)

    def test_a_confirmed_or_bad_link_has_no_form(self):
        from raye_site import pages
        done = pages.render_verify({"state": "verified", "code": "c", "lang": "en"}, "a" * 16)
        self.assertIn("confirmed", done)
        self.assertNotIn("<form", done)
        self.assertIn("Invalid link", pages.render_verify(None))
