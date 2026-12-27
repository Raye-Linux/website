"""The private page "My tasks & Trust Score" and the emails that point to it: only the signed-in
member sees their own data, the same functions as the Discord bot answer offers and proofs (so a
task is taken once), and a new task or a Trust Score change is mailed once, with the page link."""

import base64
import http.client
import json
import threading
import unittest
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from raye_site import kits, member_commands, member_mail
from raye_site import reviews as rv
from raye_site import server as srv
from raye_site.store import Store

from helpers import Clock, TempDir, make_config

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
ORIGIN = {"Origin": "https://rayelinux.com"}


def b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmpctx = TempDir()
        self.tmp = self.tmpctx.__enter__()
        self.clock = Clock()
        self.priv = Ed25519PrivateKey.generate()
        key = self.tmp + "/site-ticket.pub"
        raw = self.priv.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        open(key, "w").write(b64(raw))
        self.config = make_config(self.tmp, site_ticket_key_paths=(key,), staff_ticket_key_paths=(key,))
        store = Store(self.config.db_path, clock=self.clock)
        store.init()

        class W:
            def wake(inner):
                pass

        self.httpd = srv.make_server(self.config, store, W(), clock=self.clock)
        self.app = self.httpd.app
        self.app.proofs.ai = None
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.nonce = 0
        self.team, self.tasks = self.app.team, self.app.tasks
        for n, (name, lang) in enumerate((("dev.one", "en"), ("dev.two", "fr")), start=1):
            self.assertTrue(self.team.add_member(name, "%s@example.org" % name.replace(".", ""), "developer",
                                                 "owner", lang=lang))
            with self.team._connect() as conn, conn:
                conn.execute("UPDATE members SET account_id = ?, discord_id = ? WHERE discord = ?",
                             ("acct-%d" % n, str(100 + n), name))
        self.cmd = member_commands.Commands(self.tasks, self.app.proofs)

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmpctx.__exit__(None, None, None)

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request(method, path, body=body, headers=headers or {})
        r = conn.getresponse()
        data = r.read()
        conn.close()
        return r, data.decode("utf-8", "replace")

    def sign_in(self, n):
        r, _ = self.request("GET", "/api/site/auth/start?return=/api/team/me")
        state = r.getheader("Location").split("state=")[1]
        cookies = "; ".join(c.split(";")[0] for c in r.headers.get_all("Set-Cookie"))
        self.nonce += 1
        now = int(self.clock())
        p = {"aud": rv.AUDIENCE, "sub": "acct-%d" % n, "name": "Ana", "state": state, "iat": now,
             "exp": now + 120, "nonce": "n%d" % self.nonce, "role": "member", "badges": []}
        body = b64(json.dumps(p).encode())
        ticket = "rc1.%s.%s" % (body, b64(self.priv.sign((rv.PREFIX + body).encode())))
        r, data = self.request("POST", "/api/site/auth/session", json.dumps({"ticket": ticket}),
                               {"Content-Type": "application/json", "Cookie": cookies})
        self.assertEqual(r.status, 200, data)
        return r.getheader("Set-Cookie").split(";")[0]

    def page(self, cookie, query=""):
        return self.request("GET", "/api/team/me" + query, headers={"Cookie": cookie})

    def post(self, cookie, path, fields):
        body = "&".join("%s=%s" % kv for kv in fields.items())
        return self.request("POST", path, body, {"Cookie": cookie, "Origin": ORIGIN["Origin"],
                                                 "Content-Type": "application/x-www-form-urlencoded"})

    def answer(self, cookie, offer, answer="accept"):
        return self.post(cookie, "/api/team/me/answer", {"offer": offer, "answer": answer})

    def make_task(self, title="Translate the Store page", only=None, points=5):
        tid = self.tasks.create(title, "Translate it.\nCheck the plurals.", "developer", points, "owner")
        self.tasks.offer(tid, "owner", only=only)
        return tid

    def offer_id(self, tid, name):
        return next(o["id"] for o in self.tasks.offers(tid) if o["discord"] == name)

    def score(self, name):
        return self.team.member(name)["score"]

    def mail_keys(self):
        with self.team._connect() as conn:
            return [(r["discord"], r["key"]) for r in conn.execute("SELECT discord, key FROM kit_mail ORDER BY id")]

    def multipart(self, fields, shot=None):
        b = "XBOUNDARYX"
        parts = []
        for k, v in fields.items():
            parts.append('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (b, k, v))
        raw = "".join(parts).encode()
        if shot:
            raw += ('--%s\r\nContent-Disposition: form-data; name="shot"; filename="s.png"\r\n'
                    'Content-Type: image/png\r\n\r\n' % b).encode() + shot + b"\r\n"
        raw += ("--%s--\r\n" % b).encode()
        return raw, {"Content-Type": "multipart/form-data; boundary=" + b, "Origin": ORIGIN["Origin"]}


class AccessTests(Base):
    def test_not_signed_in_is_sent_to_sign_in_or_refused(self):
        r, _ = self.request("GET", "/api/team/me")
        self.assertEqual(r.status, 302)
        self.assertEqual(r.getheader("Location"), "/api/site/auth/start?return=/api/team/me")
        r, _ = self.request("POST", "/api/team/me/answer", "offer=1&answer=accept",
                            {"Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(r.status, 401)
        body, headers = self.multipart({"task": "1", "text": "x" * 20, "link": "https://example.org/a"})
        r, _ = self.request("POST", "/api/team/me/proof", body, headers)
        self.assertEqual(r.status, 401)

    def test_the_page_style_comes_from_the_backend(self):
        r, body = self.request("GET", "/api/team/me.css")
        self.assertEqual((r.status, r.getheader("Content-Type").split(";")[0]), (200, "text/css"))
        self.assertIn(".member-page", body)

    def test_an_account_that_is_not_a_member_sees_nothing(self):
        self.make_task()
        cookie = self.sign_in(77)
        r, data = self.page(cookie)
        self.assertEqual(r.status, 403)
        self.assertNotIn("Translate the Store page", data)

    def test_each_member_sees_only_their_own_tasks_and_score(self):
        self.make_task("Only for one", only={"dev.one"})
        self.make_task("Only for two", only={"dev.two"})
        self.team.add_event("dev.one", 5, "Task done: A", "owner", source="task:900")
        self.team.add_event("dev.two", 7, "Task done: B", "owner", source="task:901")
        r, one = self.page(self.sign_in(1))
        self.assertEqual(r.status, 200)
        self.assertIn("Only for one", one)
        self.assertNotIn("Only for two", one)
        self.assertIn("+5", one)
        self.assertNotIn("+7", one)
        r, two = self.page(self.sign_in(2))
        self.assertIn("Only for two", two)
        self.assertNotIn("Only for one", two)
        self.assertIn('lang="fr"', two)

    def test_a_post_from_another_site_is_refused(self):
        cookie = self.sign_in(1)
        r, _ = self.request("POST", "/api/team/me/answer", "offer=1&answer=accept",
                            {"Cookie": cookie, "Origin": "https://evil.example",
                             "Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(r.status, 403)

    def test_the_offer_of_someone_else_cannot_be_answered(self):
        tid = self.make_task(only={"dev.two"})
        r, _ = self.answer(self.sign_in(1), self.offer_id(tid, "dev.two"))
        self.assertEqual(r.status, 303)
        self.assertIn("n=gone", r.getheader("Location"))
        self.assertEqual(self.tasks.get(tid)["state"], "open")


class AnswerTests(Base):
    def test_accept_on_the_site_then_discord_says_already(self):
        tid = self.make_task(only={"dev.one"})
        offer = self.offer_id(tid, "dev.one")
        r, _ = self.answer(self.sign_in(1), offer)
        self.assertIn("n=accepted", r.getheader("Location"))
        before = self.score("dev.one")
        view = self.cmd.answer("101", offer, True)
        self.assertIn("You already took", view["description"])
        self.assertEqual(self.tasks.get(tid)["assignee"], "dev.one")
        self.tasks.set_state(tid, "done", "owner")
        self.assertEqual(self.score("dev.one"), before + 5)

    def test_accept_on_discord_then_the_site_says_already(self):
        tid = self.make_task(only={"dev.one"})
        offer = self.offer_id(tid, "dev.one")
        self.assertIn("You took", self.cmd.answer("101", offer, True)["description"])
        r, _ = self.answer(self.sign_in(1), offer)
        self.assertIn("n=already", r.getheader("Location"))
        r, data = self.page(self.sign_in(1), "?n=already")
        self.assertIn("already took", data)
        with self.team._connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM tasks WHERE state = 'taken'").fetchone()[0], 1)

    def test_a_double_accept_on_the_site_gives_the_points_once(self):
        tid = self.make_task(only={"dev.one"})
        offer = self.offer_id(tid, "dev.one")
        cookie = self.sign_in(1)
        before = self.score("dev.one")
        self.answer(cookie, offer)
        r, _ = self.answer(cookie, offer)
        self.assertIn("n=already", r.getheader("Location"))
        self.tasks.set_state(tid, "done", "owner")
        self.tasks.set_state(tid, "done", "owner")
        self.assertEqual(self.score("dev.one"), before + 5)

    def test_two_members_accepting_together_exactly_one_wins(self):
        for _ in range(5):
            tid = self.make_task("Race %d" % _)
            offers = [self.offer_id(tid, "dev.one"), self.offer_id(tid, "dev.two")]
            cookies = [self.sign_in(1), self.sign_in(2)]
            out = [None, None]
            gate = threading.Barrier(2)

            def go(i):
                gate.wait()
                out[i] = self.answer(cookies[i], offers[i])[0].getheader("Location")

            threads = [threading.Thread(target=go, args=(i,)) for i in (0, 1)]
            [t.start() for t in threads]
            [t.join() for t in threads]
            codes = sorted(loc.split("n=")[1] for loc in out)
            self.assertEqual(codes, ["accepted", "taken"], out)
            task = self.tasks.get(tid)
            self.assertEqual(task["state"], "taken")
            with self.team._connect() as conn:
                n = conn.execute("SELECT COUNT(*) FROM task_offers WHERE task_id = ? AND state = 'accepted'",
                                 (tid,)).fetchone()[0]
            self.assertEqual(n, 1)
            self.tasks.set_state(tid, "closed", "owner")
            with self.team._connect() as conn, conn:
                conn.execute("UPDATE tasks SET state = 'closed', assignee = NULL WHERE id = ?", (tid,))

    def test_decline_keeps_the_task_open_for_the_others(self):
        tid = self.make_task()
        r, _ = self.answer(self.sign_in(1), self.offer_id(tid, "dev.one"), "decline")
        self.assertIn("n=declined", r.getheader("Location"))
        self.assertEqual(self.tasks.get(tid)["state"], "open")

    def test_the_page_lists_the_three_parts_and_offers_buttons(self):
        t1 = self.make_task("Offered one", only={"dev.one"})
        t2 = self.make_task("Taken one", only={"dev.one"})
        self.answer(self.sign_in(1), self.offer_id(t2, "dev.one"))
        r, data = self.page(self.sign_in(1))
        self.assertIn("Offered one", data)
        self.assertIn("Taken one", data)
        self.assertIn('name="answer" value="accept"', data)
        self.assertIn('action="/api/team/me/proof"', data)
        self.assertIn("Translate it.", data)
        self.assertEqual(self.tasks.get(t1)["state"], "open")

    def test_a_task_without_a_deadline_is_never_late(self):
        from raye_site.task_rules import DAY, TASK_DAYS, Rules
        tid = self.make_task("No hurry", only={"dev.one"})
        self.answer(self.sign_in(1), self.offer_id(tid, "dev.one"))
        with self.team._connect() as conn, conn:
            conn.execute("UPDATE tasks SET taken_at = NULL WHERE id = ?", (tid,))
        self.clock.advance((TASK_DAYS + 30) * DAY)
        rules, before = Rules(self.tasks), self.score("dev.one")
        self.assertEqual(rules.sweep(), [])
        self.assertEqual(rules.remind_daily(), 0)
        self.assertEqual(self.score("dev.one"), before)
        self.assertIn("no deadline", self.page(self.sign_in(1))[1])
        self.assertIn("no deadline", self.cmd.tasks_view("101")["description"])
        self.assertIn("**no deadline**", self.cmd.detail("101", "t%d" % tid)["description"])


class ProofTests(Base):
    def taken(self):
        tid = self.make_task(only={"dev.one"})
        cookie = self.sign_in(1)
        self.answer(cookie, self.offer_id(tid, "dev.one"))
        return tid, cookie

    def test_a_proof_with_a_link_and_a_screenshot_goes_to_review(self):
        tid, cookie = self.taken()
        body, headers = self.multipart({"task": tid, "link": "https://example.org/work", "text": "I translated it all."}, PNG)
        headers["Cookie"] = cookie
        r, _ = self.request("POST", "/api/team/me/proof", body, headers)
        self.assertEqual(r.status, 303)
        self.assertIn("n=review", r.getheader("Location"))
        proofs = self.app.proofs.list(task_id=tid)
        self.assertEqual(len(proofs), 1)
        self.assertEqual(proofs[0]["discord"], "dev.one")
        self.assertTrue(self.app.proofs.get(proofs[0]["id"])["has_shot"])

    def test_a_bad_proof_says_why_and_stores_nothing(self):
        tid, cookie = self.taken()
        body, headers = self.multipart({"task": tid, "link": "", "text": "no proof here at all"})
        headers["Cookie"] = cookie
        r, _ = self.request("POST", "/api/team/me/proof", body, headers)
        self.assertIn("n=no_proof", r.getheader("Location"))
        self.assertEqual(self.app.proofs.list(task_id=tid), [])

    def test_nobody_sends_a_proof_for_a_task_they_did_not_take(self):
        tid, _ = self.taken()
        cookie = self.sign_in(2)
        body, headers = self.multipart({"task": tid, "link": "https://example.org/w", "text": "I did it all myself."})
        headers["Cookie"] = cookie
        r, _ = self.request("POST", "/api/team/me/proof", body, headers)
        self.assertIn("n=offer", r.getheader("Location"))
        self.assertEqual(self.app.proofs.list(task_id=tid), [])


class TrustTests(Base):
    def test_history_pages_and_only_my_own_lines(self):
        for i in range(13):
            self.team.add_event("dev.one", 1, "Reason number %02d" % i, "owner", source="staff:%d" % i)
        self.team.add_event("dev.two", 9, "Secret of the other", "owner", source="staff:other")
        cookie = self.sign_in(1)
        r, first = self.page(cookie)
        self.assertIn("Reason number 12", first)
        self.assertNotIn("Reason number 02", first)
        self.assertIn("?p=1", first)
        r, second = self.page(cookie, "?p=1")
        self.assertIn("Reason number 02", second)
        self.assertNotIn("Reason number 12", second)
        self.assertNotIn("Secret of the other", first + second)

    def test_the_site_and_the_bot_read_the_same_history(self):
        self.team.add_event("dev.one", 4, "A merged thing", "owner", source="staff:x")
        view = self.cmd.trust("101", 0)
        self.assertIn("+4", view["description"])
        r, data = self.page(self.sign_in(1))
        self.assertIn("+4", data)


class MailTests(Base):
    def test_a_new_task_is_mailed_once_per_member_with_an_address(self):
        with self.team._connect() as conn, conn:
            conn.execute("UPDATE members SET email = NULL WHERE discord = 'dev.two'")
        tid = self.make_task()
        self.tasks.offer(tid, "owner")      # offering again must not queue again
        keys = self.mail_keys()
        task_keys = [k for k in keys if k[1].startswith("task:")]
        self.assertEqual(task_keys, [("dev.one", "task:%d" % self.offer_id(tid, "dev.one"))])

    def test_the_task_mail_in_english_and_french(self):
        tid = self.make_task()
        for name, subject, hello, word in (("dev.one", "New task for you: Translate the Store page", "Hello dev.one,", "Open my page"),
                                           ("dev.two", "Nouvelle tâche pour toi : Translate the Store page", "Bonjour dev.two,", "Ouvrir ma page")):
            offer = self.offer_id(tid, name)
            msg = member_mail.build(self.team, "task:%d" % offer, self.team.member(name), kits.SENDER)
            self.assertEqual(msg["Subject"], subject)
            text = msg.get_body(("plain",)).get_content()
            self.assertIn(hello, text)
            self.assertIn(word + ": https://www.rayelinux.com/api/team/me", text)
            self.assertIn("5 points", text)
            self.assertEqual(msg["To"], "%s@example.org" % name.replace(".", ""))
            self.assertIn('href="https://www.rayelinux.com/api/team/me"', msg.get_body(("html",)).get_content())

    def test_no_mail_once_the_offer_is_taken(self):
        tid = self.make_task()
        offer = self.offer_id(tid, "dev.two")
        self.answer(self.sign_in(1), self.offer_id(tid, "dev.one"))
        self.assertIsNone(member_mail.build(self.team, "task:%d" % offer, self.team.member("dev.two"), kits.SENDER))

    def test_a_score_change_worth_telling_is_mailed_once(self):
        self.team.add_event("dev.one", 5, "Thanks", "owner", source="staff:t1")
        self.team.add_event("dev.one", 5, "Thanks", "owner", source="staff:t1")      # same source: nothing new
        self.team.add_event("dev.one", 3, "Chatting", "discord", source="discord:1/2/3x")  # silent kind
        keys = [k for k in self.mail_keys() if k[1].startswith("points:")]
        self.assertEqual(len(keys), 1)
        msg = member_mail.build(self.team, keys[0][1], self.team.member("dev.one"), kits.SENDER)
        self.assertEqual(msg["Subject"], "Your Trust Score: +5")
        self.assertIn("It is now", msg.get_body(("plain",)).get_content())

    def test_a_score_mail_in_french_and_none_without_an_address(self):
        with self.team._connect() as conn, conn:
            conn.execute("UPDATE members SET email = NULL WHERE discord = 'dev.one'")
        self.team.add_event("dev.one", 5, "Thanks", "owner", source="staff:a")
        self.team.add_event("dev.two", -4, "Late", "owner", source="staff:b")
        keys = [k for k in self.mail_keys() if k[1].startswith("points:")]
        self.assertEqual([k[0] for k in keys], ["dev.two"])
        msg = member_mail.build(self.team, keys[0][1], self.team.member("dev.two"), kits.SENDER)
        self.assertEqual(msg["Subject"], "Ton Trust Score : -4")

    def test_the_worker_sends_them_through_the_kit_queue(self):
        self.make_task(only={"dev.one"})
        job = kits.Kits(self.team).mail_due()[0]
        msg = kits.Kits(self.team).build(job)
        self.assertIn("api/team/me", msg.get_body(("plain",)).get_content())


if __name__ == "__main__":
    unittest.main()
