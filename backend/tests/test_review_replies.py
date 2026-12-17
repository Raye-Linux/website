"""Staff replies to reviews: one reply per review, shown publicly, emailed to the
author through the account server (the site never learns the address)."""

import json
import threading
import unittest
import http.client

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from raye_site import applications as apps
from raye_site import reviews as rv
from raye_site import server as srv
from raye_site.store import Store

from helpers import Clock, TempDir, make_config
from test_reviews import b64, make_ticket

TEXT = "Gaming runs great on my laptop, very smooth install."
REPLY = "Thank you Ana, glad it runs well!"


class FakeAccount:
    def __init__(self, ok=True):
        self.calls = []
        self.ok = ok

    def ready(self):
        return True

    def notify_review_reply(self, account_id, reviewer_name, reply_text, link, link_fr=None, lang=None):
        self.calls.append(dict(account_id=account_id, name=reviewer_name, text=reply_text,
                               link=link, link_fr=link_fr, lang=lang))
        return self.ok


class ReplyStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmpctx = TempDir()
        tmp = self.tmpctx.__enter__()
        self.clock = Clock()
        self.store = apps.Store(make_config(tmp).db_path, self.clock)
        self.store.init()
        self.reviews = rv.Reviews(self.store, self.clock, ai=lambda text: ("approve", "fine"))
        self.reviews.background = False
        self.reviews.init()
        self.reviews.submit("a1", "Ana", 5, TEXT)

    def tearDown(self):
        self.tmpctx.__exit__(None, None, None)

    def test_a_reply_shows_publicly_with_its_date_and_no_staff_name(self):
        self.assertEqual(self.reviews.reply("a1", REPLY, "owner"), "created")
        item = self.reviews.public()["reviews"][0]
        self.assertEqual(item["reply"]["text"], REPLY)
        self.assertRegex(item["reply"]["date"], r"^\d{4}-\d\d-\d\d$")
        self.assertNotIn("owner", json.dumps(item))
        self.assertNotIn("account", item)

    def test_a_review_without_reply_has_none(self):
        self.assertIsNone(self.reviews.public()["reviews"][0]["reply"])

    def test_one_reply_per_review_and_it_can_be_edited_then_deleted(self):
        self.reviews.reply("a1", REPLY, "owner")
        self.clock.advance(86400)
        self.assertEqual(self.reviews.reply("a1", "Updated answer here.", "owner"), "edited")
        item = self.reviews.public()["reviews"][0]
        self.assertEqual(item["reply"]["text"], "Updated answer here.")
        self.assertTrue(self.reviews.delete_reply("a1"))
        self.assertIsNone(self.reviews.public()["reviews"][0]["reply"])
        self.assertFalse(self.reviews.delete_reply("a1"))

    def test_no_review_no_reply(self):
        self.assertIsNone(self.reviews.reply("nobody", REPLY, "owner"))

    def test_bad_reply_text_is_refused(self):
        for bad in ("", "  ", "x" * 1001, None, 5):
            with self.assertRaises(ValueError):
                self.reviews.reply("a1", bad, "owner")

    def test_the_reply_survives_an_edit_of_the_review(self):
        self.reviews.reply("a1", REPLY, "owner")
        self.reviews.submit("a1", "Ana", 4, TEXT + " Still good.")
        self.assertEqual(self.reviews.public()["reviews"][0]["reply"]["text"], REPLY)

    def test_a_hidden_review_shows_no_reply(self):
        self.reviews.reply("a1", REPLY, "owner")
        self.reviews.moderate("a1", "reject", "owner")
        self.assertEqual(self.reviews.public()["reviews"], [])

    def test_staff_list_carries_the_reply(self):
        self.reviews.reply("a1", REPLY, "owner")
        row = self.reviews.list()[0]
        self.assertEqual(row["reply"], REPLY)
        self.assertEqual(row["reply_by"], "owner")


class ReplyHttpTests(unittest.TestCase):
    def setUp(self):
        self.tmpctx = TempDir()
        self.tmp = self.tmpctx.__enter__()
        self.clock = Clock()
        self.priv = Ed25519PrivateKey.generate()
        key = self.tmp + "/site-ticket.pub"
        raw = self.priv.public_key().public_bytes(serialization.Encoding.Raw,
                                                  serialization.PublicFormat.Raw)
        open(key, "w").write(b64(raw))
        self.config = make_config(self.tmp, site_ticket_key_paths=(key,), staff_ticket_key_paths=(key,))
        store = Store(self.config.db_path, clock=self.clock)
        store.init()

        class W:
            def wake(inner):
                pass

        self.httpd = srv.make_server(self.config, store, W(), clock=self.clock)
        self.app = self.httpd.app
        self.app.reviews.ai = lambda text: ("approve", "ok")
        self.app.reviews.background = False
        self.account = FakeAccount()
        self.app.account_internal = self.account
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.head = {"Authorization": "Bearer " + self.app.staff.auth.open_session("staff:owner"),
                     "Content-Type": "application/json"}
        self.review_account = "acct-9"
        self.app.reviews.submit(self.review_account, "Ana", 5, TEXT)

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmpctx.__exit__(None, None, None)

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request(method, path, body=body, headers=headers or {})
        r = conn.getresponse()
        data = r.read()
        conn.close()
        return r, data

    def reply(self, text=REPLY, head=None, **extra):
        r, data = self.request("POST", "/api/staff/reviews/%s/reply" % self.review_account,
                               json.dumps(dict(text=text, **extra)), head or self.head)
        return r, json.loads(data)

    def log(self):
        return [row["action"] for row in self.app.staff.log_rows()]

    def test_staff_replies_it_shows_publicly_and_the_author_is_emailed_through_the_account_server(self):
        r, out = self.reply()
        self.assertEqual(r.status, 200, out)
        self.assertTrue(out["notified"])
        r, data = self.request("GET", "/api/reviews")
        self.assertEqual(json.loads(data)["reviews"][0]["reply"]["text"], REPLY)
        self.assertEqual(len(self.account.calls), 1)
        call = self.account.calls[0]
        self.assertEqual((call["account_id"], call["name"], call["text"]),
                         (self.review_account, "Ana", REPLY))
        self.assertTrue(call["link"].startswith("https://rayelinux.com/"))
        self.assertIn("reviews", call["link"])
        self.assertIn("review reply", self.log())

    def test_the_site_never_asks_for_or_sends_an_address(self):
        self.reply()
        self.assertNotIn("@", json.dumps(self.account.calls))

    def test_the_language_follows_the_review_text(self):
        self.app.reviews.submit(self.review_account, "Ana", 5,
                                "Je suis très content de ce système, il est rapide et très simple.")
        self.reply()
        self.assertEqual(self.account.calls[0]["lang"], "fr")

    def test_an_edit_does_not_email_again_by_default(self):
        self.reply()
        r, out = self.reply("A better answer for you.")
        self.assertEqual(r.status, 200, out)
        self.assertFalse(out["notified"])
        self.assertEqual(len(self.account.calls), 1)
        self.assertIn("review reply edit", self.log())

    def test_an_edit_emails_again_when_asked(self):
        self.reply()
        r, out = self.reply("A better answer for you.", notify=True)
        self.assertTrue(out["notified"])
        self.assertEqual(len(self.account.calls), 2)
        self.assertEqual(self.account.calls[1]["text"], "A better answer for you.")

    def test_a_failed_mail_is_reported_but_the_reply_stays(self):
        self.account.ok = False
        r, out = self.reply()
        self.assertEqual(r.status, 200)
        self.assertFalse(out["notified"])
        self.assertTrue(out["mail_failed"])
        r, data = self.request("GET", "/api/reviews")
        self.assertEqual(json.loads(data)["reviews"][0]["reply"]["text"], REPLY)

    def test_delete_reply_is_logged_and_sends_nothing(self):
        self.reply()
        r, data = self.request("POST", "/api/staff/reviews/%s/unreply" % self.review_account, "{}", self.head)
        self.assertEqual(r.status, 200, data)
        self.assertEqual(len(self.account.calls), 1)
        r, data = self.request("GET", "/api/reviews")
        self.assertIsNone(json.loads(data)["reviews"][0]["reply"])
        self.assertIn("review reply delete", self.log())

    def test_reply_to_a_missing_review_is_404_and_bad_text_is_400(self):
        r, data = self.request("POST", "/api/staff/reviews/nobody/reply", json.dumps({"text": REPLY}), self.head)
        self.assertEqual(r.status, 404)
        r, out = self.reply("")
        self.assertEqual(r.status, 400)
        self.assertEqual(self.account.calls, [])

    def test_nobody_but_staff_can_reply(self):
        for head in ({"Content-Type": "application/json"},
                     {"Authorization": "Bearer nope", "Content-Type": "application/json"},
                     {"Authorization": "Bearer rsite_" + "a" * 40, "Content-Type": "application/json"}):
            r, out = self.reply(head=head)
            self.assertIn(r.status, (401, 403))
        r, data = self.request("POST", "/api/reviews/%s/reply" % self.review_account,
                               json.dumps({"text": REPLY}), {"Content-Type": "application/json"})
        self.assertIn(r.status, (401, 404))
        self.assertEqual(self.account.calls, [])
        r, data = self.request("GET", "/api/reviews")
        self.assertIsNone(json.loads(data)["reviews"][0]["reply"])

    def test_the_reply_email_is_rate_limited_per_review(self):
        for n in range(20):
            self.reply("Answer number %d for you." % n, notify=True)
        self.assertLess(len(self.account.calls), 20)


if __name__ == "__main__":
    unittest.main()
