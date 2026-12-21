"""A member claims a task done with a proof. A local AI and the real data of
the link check it: done adds the points, unsure waits for staff, a verified
fake costs points, staff can undo it. The AI being down never approves."""

import json
import unittest

from raye_site import applications as apps
from raye_site import task_proof as tp
from raye_site import tasks as tk
from raye_site import team as tm

from helpers import Clock, TempDir, make_config

PR = "https://github.com/Raye-Linux/apps/pull/12"
GOOD = {"kind": "github-pr", "checked": True, "fake": False, "match": True,
        "title": "Translate the Store page", "note": "merged PR by dev.one"}
FAKE = {"kind": "github-pr", "checked": True, "fake": True, "match": False,
        "title": "", "note": "the pull request is by someone else"}
UNCHECKED = {"kind": "github-pr", "checked": False, "fake": False, "match": False,
             "title": "", "note": "GitHub did not answer"}
DONE = {"verdict": "done", "confidence": 0.95, "reason": "matches"}


class Env:
    def __init__(self, ai=None, evidence=None):
        self.calls = []
        self.ai_out, self.evidence = ai, evidence

    def ai(self, task, text, evidence):
        self.calls.append(("ai", evidence))
        return self.ai_out

    def fetch(self, link, member):
        self.calls.append(("fetch", link))
        return self.evidence


class VerdictTests(unittest.TestCase):
    def test_maps_the_ai_answer(self):
        self.assertEqual(tp.parse_verdict({"verdict": "DONE", "confidence": 0.9, "reason": "ok"}),
                         ("done", 0.9, "ok"))
        self.assertEqual(tp.parse_verdict({"verdict": "not_done", "confidence": "0.7"})[0], "not_done")

    def test_anything_odd_is_unsure(self):
        for raw in (None, {}, {"verdict": "maybe"}, {"verdict": "done", "confidence": "x"},
                    {"verdict": "done", "confidence": 5}, "done", []):
            with self.subTest(raw):
                self.assertEqual(tp.parse_verdict(raw)[0], "unsure" if raw is not None else "unsure")

    def test_decide(self):
        d = tp.decide
        self.assertEqual(d(("done", 0.95, ""), GOOD), "approve")
        self.assertEqual(d(("done", 0.5, ""), GOOD), "review")                 # not sure enough
        self.assertEqual(d(("done", 0.99, ""), UNCHECKED), "review")           # nothing verified
        self.assertEqual(d(("done", 0.99, ""), None), "review")                # a text alone is not enough
        self.assertEqual(d(("unsure", 0.0, ""), GOOD), "review")
        self.assertEqual(d(("not_done", 0.9, ""), UNCHECKED), "review")        # AI alone never penalizes
        self.assertEqual(d(("not_done", 0.9, ""), None), "review")
        self.assertEqual(d(("not_done", 0.9, ""), FAKE), "penalize")
        self.assertEqual(d(None, FAKE), "penalize")                            # data is proof, AI or not
        self.assertEqual(d(("done", 0.99, ""), FAKE), "review")                # they disagree


class ProofTests(unittest.TestCase):
    def setUp(self):
        self.tmpctx = TempDir()
        self.tmp = self.tmpctx.__enter__()
        self.clock = Clock()
        self.store = apps.Store(make_config(self.tmp).db_path, self.clock)
        self.store.init()
        self.team = tm.Team(self.store, self.clock, ai=lambda a: None)
        self.team.init()
        self.tasks = tk.Tasks(self.team)
        self.tasks.init()
        self.team.add_member("dev.one", "d1@example.org", "developer", "owner")
        with self.store._connect() as conn, conn:
            conn.execute("UPDATE members SET github = 'dev-one', score = 40 WHERE discord = 'dev.one'")
        self.tid = self.tasks.create("Translate the Store page", "40 strings", "developer", 5, "owner")
        self.tasks.offer(self.tid, "owner")
        with self.store._connect() as conn:
            self.token = conn.execute("SELECT secret FROM task_offers").fetchone()[0]
        self.tasks.answer(self.token, True)

    def tearDown(self):
        self.tmpctx.__exit__(None, None, None)

    def proofs(self, env):
        p = tp.Proofs(self.tasks, ai=env.ai, fetch=env.fetch)
        p.init()
        return p

    def score(self):
        return self.team.member("dev.one")["score"]

    def submit(self, p, link=PR, text="I translated the whole page", shot=None):
        return p.submit(self.token, link, text, shot)

    def test_nobody_decides_on_their_own_proof(self):
        p = self.proofs(Env())
        pid = self.submit(p)["id"]
        self.assertEqual(p.get(pid)["outcome"], "review")
        for me in ("account:dev.one", "account:Dev.One", "admin:dev.one"):
            with self.subTest(me):
                self.assertFalse(p.approve(pid, me))
                self.assertFalse(self.tasks.set_state(self.tid, "done", me))
        self.assertEqual(self.tasks.get(self.tid)["state"], "taken")
        self.assertEqual(self.score(), 40)
        self.assertEqual(p.pending_merges(), [])                 # nothing goes to the merge job
        self.assertTrue(p.approve(pid, "account:someone.else"))
        self.assertEqual(self.score(), 45)
        self.assertEqual(len(p.pending_merges()), 1)

    def test_a_moderator_is_known_by_the_member_not_the_account_name(self):
        from types import SimpleNamespace
        from raye_site import staff_auth as sa
        with self.store._connect() as conn, conn:
            conn.execute("UPDATE members SET account_id = 'uuid-9' WHERE discord = 'dev.one'")
        who = sa.StaffAuth.who(SimpleNamespace(team=self.team),
                               {"role": "moderator", "name": "Jane Doe", "sub": "uuid-9"})
        self.assertEqual(who, "account:dev.one")

    def test_nobody_changes_their_own_record(self):
        from types import SimpleNamespace
        from raye_site import staff_routes as sr
        sf = SimpleNamespace(team=self.team, record=lambda *a: None, on_change=lambda: None)
        ok, fail = (lambda d: (200, d)), (lambda code, why: (code, why))
        own = [("event", {"points": 30, "reason": "well done"}),
               ("flag", {"field": "frozen", "value": False}),
               ("role", {"role": "tester", "add": True}),
               ("github", {"login": "someone-else"})]
        for who in ("account:dev.one", "admin:dev.one"):
            for action, fields in own:
                with self.subTest(who=who, action=action):
                    r = sr._member_action(sf, who, "dev.one", action, fields, ok, fail)
                    self.assertEqual(r, (403, "own_record"))
        self.assertEqual(self.score(), 40)
        self.assertEqual(self.team.member("dev.one")["github"], "dev-one")

    def test_nobody_undoes_their_own_penalty(self):
        p = self.proofs(Env(None, FAKE))
        pid = self.submit(p)["id"]
        self.assertEqual(p.get(pid)["outcome"], "penalized")
        left = self.score()
        self.assertFalse(p.undo(pid, "account:dev.one"))
        self.assertEqual(self.score(), left)
        self.assertTrue(p.undo(pid, "account:someone.else"))
        self.assertEqual(self.score(), 40)

    def test_no_proof_is_refused(self):
        p = self.proofs(Env())
        for kw in ({"link": "", "shot": None}, {"link": "not a link", "shot": None},
                   {"text": ""}, {"text": "ok"}):
            with self.subTest(kw), self.assertRaises(ValueError):
                self.submit(p, **kw)
        self.assertEqual(self.tasks.get(self.tid)["state"], "taken")
        self.assertEqual(self.score(), 40)

    def test_a_screenshot_alone_with_text_is_a_proof(self):
        p = self.proofs(Env())
        png = b"\x89PNG\r\n\x1a\n" + b"0" * 50
        out = self.submit(p, link="", shot=(png, "image/png"))
        self.assertEqual(out["outcome"], "review")      # no vision model: staff look
        self.assertEqual(p.shot(out["id"])[0][:4], b"\x89PNG")

    def test_a_fake_image_is_refused(self):
        p = self.proofs(Env())
        with self.assertRaises(ValueError):
            self.submit(p, link="", shot=(b"MZ not an image", "image/png"))

    def test_only_the_task_owner_can_claim(self):
        p = self.proofs(Env())
        with self.assertRaises(ValueError):
            p.submit("x" * 43, PR, "I translated the page", None)

    def test_done_with_verified_evidence_adds_the_points_once(self):
        env = Env(DONE, GOOD)
        p = self.proofs(env)
        out = self.submit(p)
        self.assertEqual(out["outcome"], "approved")
        self.assertEqual(self.tasks.get(self.tid)["state"], "done")
        self.assertEqual(self.score(), 45)
        with self.assertRaises(ValueError):
            self.submit(p)                               # done: no second claim
        self.assertEqual(self.score(), 45)

    def test_ai_down_waits_for_staff_and_never_approves(self):
        p = self.proofs(Env(None, GOOD))
        out = self.submit(p)
        self.assertEqual(out["outcome"], "review")
        self.assertIn("did not answer", out["reason"])
        self.assertEqual(self.tasks.get(self.tid)["state"], "taken")
        self.assertEqual(self.score(), 40)

    def test_unsure_goes_to_staff_who_approve(self):
        p = self.proofs(Env({"verdict": "unsure", "confidence": 0.4, "reason": "?"}, UNCHECKED))
        pid = self.submit(p)["id"]
        self.assertEqual([r["id"] for r in p.list("review")], [pid])
        self.assertTrue(p.approve(pid, "staff"))
        self.assertEqual(self.tasks.get(self.tid)["state"], "done")
        self.assertEqual(self.score(), 45)
        self.assertFalse(p.approve(pid, "staff"))

    def test_staff_reject_costs_nothing_and_lets_them_try_again(self):
        p = self.proofs(Env({"verdict": "unsure", "confidence": 0.4, "reason": "?"}, UNCHECKED))
        pid = self.submit(p)["id"]
        self.assertTrue(p.reject(pid, "staff"))
        self.assertEqual(self.score(), 40)
        self.assertEqual(self.submit(p)["outcome"], "review")

    def test_penalty_only_on_a_verified_fake(self):
        p = self.proofs(Env({"verdict": "not_done", "confidence": 0.95, "reason": "x"}, FAKE))
        out = self.submit(p)
        self.assertEqual(out["outcome"], "penalized")
        self.assertEqual(self.score(), 35)               # minus the task value
        with self.store._connect() as conn:
            row = conn.execute("SELECT points, source, reason FROM member_events"
                               " WHERE source LIKE 'task-fake:%'").fetchone()
        self.assertEqual((row["points"], row["source"]), (-5, "task-fake:%d" % out["id"]))
        self.assertIn("someone else", row["reason"])

    def test_the_ai_answers_even_when_the_link_looks_fake(self):
        env = Env(DONE, FAKE)
        out = self.submit(self.proofs(env))
        self.assertIn(("ai", FAKE), env.calls)
        self.assertEqual(out["outcome"], "review")

    def test_an_authorship_doubt_goes_to_staff_without_a_penalty(self):
        doubt = dict(GOOD, match=False, doubt=True, note="it is the work of other")
        out = self.submit(self.proofs(Env({"verdict": "done", "confidence": 0.95, "reason": "ok"}, doubt)))
        self.assertEqual(out["outcome"], "review")
        self.assertEqual(self.score(), 40)

    def test_an_unanswered_proof_is_asked_again_and_approved_when_sure(self):
        env = Env(None, GOOD)
        p = self.proofs(env)
        out = self.submit(p)
        self.assertEqual(out["outcome"], "review")
        self.assertEqual(p.retry_unanswered(), 0)        # still down: stays queued
        self.assertEqual(p.get(out["id"])["verdict"], None)
        env.ai_out = DONE
        self.assertEqual(p.retry_unanswered(), 1)
        row = p.get(out["id"])
        self.assertEqual((row["verdict"], row["outcome"]), ("done", "approved"))
        self.assertNotIn("did not answer", row["reason"])
        self.assertEqual(self.score(), 45)
        self.assertEqual(p.retry_unanswered(), 0)

    def test_the_retry_gives_up_after_three_days(self):
        env = Env(None, GOOD)
        p = self.proofs(env)
        self.submit(p)
        env.ai_out = DONE
        self.clock.now += tp.AI_RETRY_AGE + 10
        self.assertEqual(p.retry_unanswered(), 0)

    def test_the_ai_is_asked_again_before_giving_up(self):
        calls, pauses = [], []

        class Opener:
            def open(self, req, timeout):
                calls.append(timeout)
                if len(calls) == 1:
                    raise TimeoutError()
                import io
                return io.BytesIO(json.dumps({"message": {"content": json.dumps(DONE)}}).encode())

        out = tp.ai_verdict("http://ai", "m", {}, opener=Opener(), pause=pauses.append)
        self.assertEqual(out, DONE)
        self.assertEqual(len(calls), 2)
        self.assertGreaterEqual(calls[0], 60)

    def test_staff_approval_of_a_pull_request_queues_the_merge(self):
        p = self.proofs(Env({"verdict": "unsure", "confidence": 0.4, "reason": "?"}, UNCHECKED))
        pid = self.submit(p)["id"]
        self.assertTrue(p.approve(pid, "staff"))
        self.assertEqual(p.pending_merges(), [{"id": pid, "owner": "Raye-Linux", "repo": "apps", "number": 12}])
        p.merge_done(pid, "failed", "merge conflict")
        self.assertEqual(p.pending_merges(), [])
        self.assertEqual(p.get(pid)["merge_state"], "failed")
        self.assertTrue(p.retry_merge(pid, "staff"))
        self.assertEqual(len(p.pending_merges()), 1)
        p.merge_done(pid, "merged", "abc123")
        self.assertFalse(p.retry_merge(pid, "staff"))

    def test_a_proof_without_a_pull_request_queues_no_merge(self):
        p = self.proofs(Env({"verdict": "unsure", "confidence": 0.4, "reason": "?"}, None))
        pid = self.submit(p, link="https://example.org/proof")["id"]
        p.approve(pid, "staff")
        self.assertEqual(p.pending_merges(), [])

    def test_ai_saying_fake_without_checkable_data_goes_to_staff(self):
        p = self.proofs(Env({"verdict": "not_done", "confidence": 0.99, "reason": "x"}, UNCHECKED))
        self.assertEqual(self.submit(p)["outcome"], "review")
        self.assertEqual(self.score(), 40)

    def test_the_penalty_is_capped(self):
        big = self.tasks.create("A big job for you", "", "developer", 25, "owner")
        with self.store._connect() as conn, conn:
            conn.execute("UPDATE tasks SET state='taken', assignee='dev.one' WHERE id=?", (big,))
            conn.execute("INSERT INTO task_offers (task_id, discord, token_hash, secret, state, at)"
                         " VALUES (?, 'dev.one', 'h', 'tokenbig', 'accepted', 0)", (big,))
        self.assertEqual(tp.penalty_for(25), 10)
        self.assertEqual(tp.penalty_for(3), 3)

    def test_staff_undo_gives_the_points_back_once(self):
        p = self.proofs(Env(None, FAKE))
        pid = self.submit(p)["id"]
        self.assertEqual(self.score(), 35)
        self.assertTrue(p.undo(pid, "staff"))
        self.assertEqual(self.score(), 40)
        self.assertFalse(p.undo(pid, "staff"))
        self.assertEqual(self.score(), 40)
        self.assertEqual(p.get(pid)["outcome"], "undone")

    def test_undo_only_applies_to_a_penalty(self):
        p = self.proofs(Env(DONE, GOOD))
        pid = self.submit(p)["id"]
        self.assertFalse(p.undo(pid, "staff"))

    def test_after_a_penalty_the_next_claim_goes_to_staff(self):
        env = Env(None, FAKE)
        p = self.proofs(env)
        self.submit(p)
        env.ai_out, env.evidence = DONE, GOOD
        self.assertEqual(self.submit(p, text="Here is the real one")["outcome"], "review")

    def test_claims_per_task_are_limited(self):
        p = self.proofs(Env({"verdict": "unsure"}, UNCHECKED))
        for _ in range(tp.ATTEMPTS):
            pid = self.submit(p)["id"]
            p.reject(pid, "staff")
        with self.assertRaises(ValueError):
            self.submit(p)

    def test_a_proof_waiting_blocks_a_second_one(self):
        p = self.proofs(Env({"verdict": "unsure"}, UNCHECKED))
        self.submit(p)
        with self.assertRaises(ValueError):
            self.submit(p)


class EvidenceTests(unittest.TestCase):
    def fetch(self, url, member, payload, status=200):
        def opener(u):
            self.asked = u
            return status, payload
        return tp.github_evidence(url, member, opener)

    MEMBER = {"discord": "dev.one", "github": "Dev-One"}

    def test_merged_pr_by_the_member_matches(self):
        ev = self.fetch(PR, self.MEMBER, {"user": {"login": "dev-one"}, "merged": True, "title": "t"})
        self.assertTrue(ev["checked"] and ev["match"] and not ev["fake"])
        self.assertEqual(self.asked, "https://api.github.com/repos/Raye-Linux/apps/pulls/12")

    def test_someone_elses_pr_is_a_doubt_for_staff_never_a_fake(self):
        ev = self.fetch(PR, self.MEMBER, {"user": {"login": "other"}, "merged": True, "title": "t"})
        self.assertTrue(ev["doubt"])
        self.assertFalse(ev["fake"] or ev["match"])
        self.assertEqual(tp.decide(("not_done", 0.99, ""), ev), "review")

    def test_github_logins_compare_without_case(self):
        ev = self.fetch(PR, {"discord": "x", "github": " DEV-one "},
                        {"user": {"login": "Dev-One"}, "merged": True, "title": "t"})
        self.assertTrue(ev["match"])

    def test_open_pr_is_neither_match_nor_fake(self):
        ev = self.fetch(PR, self.MEMBER, {"user": {"login": "dev-one"}, "merged": False, "title": "t"})
        self.assertFalse(ev["match"] or ev["fake"])

    def test_missing_pr_in_the_raye_org_is_fake_elsewhere_unknown(self):
        self.assertTrue(self.fetch(PR, self.MEMBER, None, 404)["fake"])
        self.assertFalse(self.fetch("https://github.com/someone/private/pull/1", self.MEMBER,
                                    None, 404)["fake"])

    def test_no_github_account_or_network_error_is_not_checked(self):
        self.assertFalse(self.fetch(PR, {"discord": "x", "github": None}, {"user": {"login": "a"}})["checked"])
        self.assertFalse(self.fetch(PR, self.MEMBER, None, 500)["checked"])
        self.assertFalse(self.fetch(PR, self.MEMBER, None, None)["checked"])

    def test_other_links_are_not_verifiable(self):
        self.assertIsNone(tp.github_evidence("https://discord.com/channels/1/2/3", self.MEMBER, None))


if __name__ == "__main__":
    unittest.main()


class PageTests(unittest.TestCase):
    TASK = {"title": "Translate", "details": "", "points": 5, "state": "taken"}

    def test_the_accepted_page_asks_for_a_proof_and_says_the_rules_in_both_languages(self):
        from raye_site import pages
        page = pages.render_task("accepted", self.TASK, None, None, "a" * 43)
        for text in ("name=\"link\"", "name=\"shot\"", "name=\"text\"", "multipart/form-data",
                     "local AI", "IA locale", "undo the penalty", "annule la pénalité"):
            self.assertIn(text, page)

    def test_every_result_and_error_has_both_languages(self):
        from raye_site import pages
        for key, texts in pages.PROOF_RESULT.items():
            self.assertTrue(texts["fr"] and texts["en"], key)
        for key in ("proof_approved", "proof_review", "proof_penalized", "proof_error", "done"):
            self.assertIn(key, pages.TASK)
            self.assertIn(key, pages.TASK_TEXT)

    def test_the_form_is_closed_for_a_finished_task(self):
        from raye_site import pages
        page = pages.render_task("done", dict(self.TASK, state="done"), "en", None)
        self.assertNotIn("name=\"link\"", page)


class EndpointTests(unittest.TestCase):
    """The member form over HTTP, with an image, and the staff buttons."""

    def setUp(self):
        import http.client
        import threading
        from raye_site import server as srv
        from raye_site.store import Store
        self.http = http.client
        self.tmpctx = TempDir()
        self.tmp = self.tmpctx.__enter__()
        clock = Clock()
        config = make_config(self.tmp)
        store = Store(config.db_path, clock=clock)
        store.init()

        class W:
            def wake(self):
                pass

        self.httpd = srv.make_server(config, store, W(), clock=clock)
        app = self.httpd.app
        app.team.add_member("dev.one", "d1@example.org", "developer", "owner")
        self.tid = app.tasks.create("Translate the Store page", "", "developer", 5, "owner")
        app.tasks.offer(self.tid, "owner")
        with app.team._connect() as conn:
            self.token = conn.execute("SELECT secret FROM task_offers").fetchone()[0]
        app.tasks.answer(self.token, True)
        app.proofs.ai = lambda task, text, ev: None          # the AI is down
        self.app = app
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmpctx.__exit__(None, None, None)

    def send(self, method, path, body=None, headers=None):
        conn = self.http.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request(method, path, body=body, headers=headers or {})
        r = conn.getresponse()
        return r.status, r.read().decode()

    def form(self, link="", text="I translated the page", shot=None):
        b = "XBOUNDARYX"
        parts = []
        for k, v in (("t", self.token), ("link", link), ("text", text)):
            parts.append('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (b, k, v))
        raw = "".join(parts).encode()
        if shot:
            raw += ('--%s\r\nContent-Disposition: form-data; name="shot"; filename="a.png"\r\n'
                    'Content-Type: image/png\r\n\r\n' % b).encode() + shot + b"\r\n"
        raw += ("--%s--\r\n" % b).encode()
        return self.send("POST", "/api/team/task/proof", raw,
                         {"Content-Type": "multipart/form-data; boundary=" + b})

    def test_the_page_shows_the_form_once_the_task_is_taken(self):
        status, body = self.send("GET", "/api/team/task?t=" + self.token)
        self.assertEqual(status, 200)
        self.assertIn('name="shot"', body)

    def test_no_proof_is_a_400_and_nothing_changes(self):
        status, _ = self.form(link="", shot=None)
        self.assertEqual(status, 400)
        self.assertEqual(self.app.tasks.get(self.tid)["state"], "taken")

    def test_a_screenshot_with_the_ai_down_waits_for_staff(self):
        status, body = self.form(shot=b"\x89PNG\r\n\x1a\n" + b"0" * 40)
        self.assertEqual(status, 200)
        self.assertIn("staff will look", body)
        self.assertEqual(self.app.tasks.get(self.tid)["state"], "taken")
        self.assertEqual([p["outcome"] for p in self.app.proofs.list()], ["review"])

    def test_staff_routes_approve(self):
        self.form(shot=b"\x89PNG\r\n\x1a\n" + b"0" * 40)
        pid = self.app.proofs.list()[0]["id"]
        self.assertTrue(self.app.proofs.approve(pid, "staff"))
        self.assertEqual(self.app.tasks.get(self.tid)["state"], "done")
        status, body = self.send("GET", "/api/team/task?t=" + self.token)
        self.assertNotIn('name="shot"', body)
