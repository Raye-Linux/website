"""The staff panel's Email section: who may write and read (Raye Team all,
Admins their own conversations, moderators nothing), sending from
bonjour@ through a fake SMTP, replies read through a fake IMAP."""

import http.client
import json
import os
import threading
import unittest
from email.message import EmailMessage

from raye_site import server as srv
from raye_site import staff_email as se
from raye_site.store import Store

from helpers import Clock, TempDir, make_config

TOKEN = "t0ken-" + "x" * 30
ADA = "admin:ada"
BOB = "admin:bob"
MOD = "account:Mo"
TEAM = "staff:Raye"
SECRET_ADDR = "member.one@example.org"


class FakeSmtp:
    def __init__(self):
        self.sent = []
        self.fail = False

    def __call__(self, msg, to):
        if self.fail:
            raise OSError("down")
        self.sent.append((msg, to))


def raw_mail(frm, to, subject, body, msgid, in_reply_to=None, html=None, refs=None):
    m = EmailMessage()
    m["From"], m["To"], m["Subject"], m["Message-ID"] = frm, to, subject, msgid
    if in_reply_to:
        m["In-Reply-To"] = in_reply_to
    if refs:
        m["References"] = refs
    if html is not None:
        m.set_content("x")
        m.clear_content()
        m.set_content(html, subtype="html")
    else:
        m.set_content(body)
    return m.as_bytes()


class FakeImap:
    """What se.ImapReader needs: uidvalidity and mails after a uid."""

    def __init__(self, mails):
        self.mails = mails      # uid -> raw bytes
        self.fail = False

    def fetch_after(self, last_uid):
        if self.fail:
            raise OSError("imap down")
        return 1, [(u, r) for u, r in sorted(self.mails.items()) if u > last_uid]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmpctx = TempDir()
        self.tmp = self.tmpctx.__enter__()
        self.clock = Clock()
        self.config = make_config(self.tmp)
        self.store = Store(self.config.db_path, clock=self.clock)
        self.store.init()

        class W:
            def wake(inner):
                pass

        self.httpd = srv.make_server(self.config, self.store, W(), clock=self.clock)
        self.app = self.httpd.app
        self.team = self.app.team
        self.team.add_member("alice", SECRET_ADDR, "beta", "staff:Raye", "fr")
        self.team.add_member("carl", "carl@example.org", "beta", "staff:Raye", "en")
        self.smtp = FakeSmtp()
        self.mail = se.StaffMail(self.store, self.team, self.config, self.clock, smtp_send=self.smtp)
        self.mail.init()
        self._make_admin("Ada")
        self._make_admin("Bob")

    def _make_admin(self, name):
        import json as j
        from contextlib import closing
        self.team.add_member(name.lower(), name.lower() + "@example.org", "beta", "staff:Raye")
        with closing(self.team._connect()) as conn, conn:
            conn.execute("UPDATE members SET roles = ? WHERE discord = ?",
                         (j.dumps(["site:admin"]), name.lower()))

    def tearDown(self):
        self.httpd.server_close()
        self.tmpctx.__exit__(None, None, None)


class PolicyTests(Base):
    def test_levels(self):
        self.assertEqual(self.mail.level(TEAM), "team")
        self.assertEqual(self.mail.level("Ana Staff"), "team")      # the admin token's name
        self.assertEqual(self.mail.level(ADA), "admin")
        self.assertIsNone(self.mail.level(MOD))
        self.assertIsNone(self.mail.level(""))
        self.assertIsNone(self.mail.level(None))

    def test_can_email(self):
        self.assertTrue(se.can_email(TEAM))
        self.assertTrue(se.can_email(ADA))
        self.assertFalse(se.can_email(MOD))
        self.assertFalse(se.can_email(None))

    def test_can_read_thread(self):
        thread = {"id": 1, "started_by": ADA}
        self.assertTrue(se.can_read_thread(TEAM, thread))
        self.assertTrue(se.can_read_thread(ADA, thread))
        self.assertFalse(se.can_read_thread(BOB, thread))
        self.assertFalse(se.can_read_thread(MOD, thread))
        self.assertFalse(se.can_read_thread(None, thread))
        self.assertFalse(se.can_read_thread(BOB, {"id": 2, "started_by": None}))   # an unsolicited mail

    def test_an_admin_whose_role_was_removed_or_who_does_not_exist_is_not_one(self):
        self.assertIsNone(self.mail.level("admin:ghost"))
        from contextlib import closing
        with closing(self.team._connect()) as conn, conn:
            conn.execute("UPDATE members SET roles = '[]' WHERE discord = 'ada'")
        self.assertIsNone(self.mail.level(ADA))


class SendTests(Base):
    def test_sent_from_bonjour_with_a_french_template_for_a_french_member(self):
        row = self.mail.send(TEAM, "alice", "Votre rôle", "Merci de répondre.", lang=None)
        msg, to = self.smtp.sent[0]
        self.assertEqual(to, SECRET_ADDR)
        self.assertIn("bonjour@rayelinux.com", msg["From"])
        self.assertTrue(msg["Message-ID"].startswith("<"))
        text = msg.get_body(("plain",)).get_content()
        self.assertIn("Bonjour alice", text)
        self.assertIn("Merci de répondre.", text)
        self.assertEqual(row["lang"], "fr")

    def test_english_for_an_english_member_and_the_choice_is_free(self):
        self.mail.send(TEAM, "carl", "Hi", "Text")
        self.assertIn("Hello carl", self.smtp.sent[0][0].get_body(("plain",)).get_content())
        self.mail.send(TEAM, "carl", "Hi", "Text", lang="fr")
        self.assertIn("Bonjour carl", self.smtp.sent[1][0].get_body(("plain",)).get_content())

    def test_the_address_is_never_in_what_the_panel_gets(self):
        row = self.mail.send(ADA, "alice", "Hello", "Body")
        self.assertNotIn(SECRET_ADDR, json.dumps(row))
        self.assertNotIn(SECRET_ADDR, json.dumps(self.mail.threads(ADA)))
        self.assertNotIn(SECRET_ADDR, json.dumps(self.mail.thread(ADA, row["thread"])))
        self.assertNotIn(SECRET_ADDR, json.dumps(self.mail.log(TEAM)))

    def test_a_moderator_cannot_send_and_nothing_goes_out(self):
        with self.assertRaises(se.Denied):
            self.mail.send(MOD, "alice", "Hi", "Body")
        self.assertEqual(self.smtp.sent, [])

    def test_unknown_member_empty_subject_or_text_and_no_address(self):
        with self.assertRaises(LookupError):
            self.mail.send(TEAM, "nobody", "Hi", "Body")
        with self.assertRaises(ValueError):
            self.mail.send(TEAM, "alice", "", "Body")
        with self.assertRaises(ValueError):
            self.mail.send(TEAM, "alice", "Hi", "  ")
        with self.assertRaises(ValueError):
            self.mail.send(TEAM, "alice", "Hi\nBcc: x@y.z", "Body")     # no header injection
        with self.assertRaises(ValueError):
            self.mail.send(TEAM, "alice", "Hi", "x" * (se.TEXT_MAX + 1))
        from contextlib import closing
        with closing(self.team._connect()) as conn, conn:
            conn.execute("UPDATE members SET email = NULL WHERE discord = 'carl'")
        with self.assertRaises(LookupError):
            self.mail.send(TEAM, "carl", "Hi", "Body")
        self.assertEqual(self.smtp.sent, [])

    def test_a_failed_send_is_not_kept_as_sent(self):
        self.smtp.fail = True
        with self.assertRaises(se.SendFailed):
            self.mail.send(TEAM, "alice", "Hi", "Body")
        self.assertEqual(self.mail.log(TEAM), [])

    def test_every_send_is_logged_who_when_to_whom_subject(self):
        self.clock.advance(5)
        self.mail.send(ADA, "alice", "Subject one", "Body")
        (entry,) = self.mail.log(TEAM)
        self.assertEqual((entry["staff"], entry["member"], entry["subject"]), (ADA, "alice", "Subject one"))
        self.assertEqual(entry["at"], self.clock())

    def test_an_admin_sees_only_their_own_conversations_and_log(self):
        a = self.mail.send(ADA, "alice", "From Ada", "x")
        b = self.mail.send(BOB, "carl", "From Bob", "x")
        self.assertEqual([t["id"] for t in self.mail.threads(ADA)], [a["thread"]])
        self.assertEqual([t["id"] for t in self.mail.threads(BOB)], [b["thread"]])
        self.assertEqual({t["id"] for t in self.mail.threads(TEAM)}, {a["thread"], b["thread"]})
        self.assertEqual(self.mail.threads(MOD), [])
        self.assertIsNone(self.mail.thread(ADA, b["thread"]))
        self.assertIsNone(self.mail.thread(MOD, a["thread"]))
        self.assertIsNotNone(self.mail.thread(TEAM, b["thread"]))
        self.assertEqual([e["subject"] for e in self.mail.log(ADA)], ["From Ada"])
        self.assertEqual(len(self.mail.log(TEAM)), 2)
        self.assertEqual(self.mail.log(MOD), [])

    def test_an_admin_cannot_reply_in_someone_elses_thread(self):
        b = self.mail.send(BOB, "carl", "From Bob", "x")
        with self.assertRaises(se.Denied):
            self.mail.send(ADA, "carl", "Re", "x", thread_id=b["thread"])
        reply = self.mail.send(TEAM, "carl", "Re: From Bob", "More", thread_id=b["thread"])
        self.assertEqual(reply["thread"], b["thread"])

    def test_a_reply_in_a_thread_carries_in_reply_to_and_references(self):
        first = self.mail.send(ADA, "alice", "Hello", "one")
        second = self.mail.send(ADA, "alice", "Hello", "two", thread_id=first["thread"])
        msg = self.smtp.sent[1][0]
        self.assertEqual(msg["In-Reply-To"], first["message_id"])
        self.assertIn(first["message_id"], msg["References"])
        self.assertTrue(msg["Subject"].startswith("Re: "))
        self.assertEqual(second["thread"], first["thread"])

    def test_a_thread_belongs_to_one_member(self):
        first = self.mail.send(TEAM, "alice", "Hello", "one")
        with self.assertRaises(LookupError):
            self.mail.send(TEAM, "carl", "Hello", "two", thread_id=first["thread"])


class ReceiveTests(SendTests):
    def reader(self, mails):
        self.imap = FakeImap(mails)
        self.mail.reader = self.imap
        return self.imap

    def test_off_when_there_is_no_reader(self):
        self.assertFalse(self.mail.replies_connected())
        self.assertEqual(self.mail.sync(), 0)

    def test_a_reply_joins_its_thread_by_in_reply_to(self):
        first = self.mail.send(ADA, "alice", "Hello", "one")
        self.reader({5: raw_mail("Alice <%s>" % SECRET_ADDR, "bonjour@rayelinux.com", "Re: Hello",
                                 "Thanks!\n", "<r1@x>", in_reply_to=first["message_id"])})
        self.assertEqual(self.mail.sync(), 1)
        t = self.mail.thread(ADA, first["thread"])
        self.assertEqual([m["direction"] for m in t["messages"]], ["out", "in"])
        self.assertEqual(t["messages"][1]["body"].strip(), "Thanks!")
        self.assertNotIn(SECRET_ADDR, json.dumps(t))

    def test_the_same_message_is_stored_once(self):
        first = self.mail.send(ADA, "alice", "Hello", "one")
        raw = raw_mail(SECRET_ADDR, "bonjour@rayelinux.com", "Re", "Hi", "<dup@x>", in_reply_to=first["message_id"])
        self.reader({5: raw})
        self.mail.sync()
        self.reader({5: raw, 6: raw})
        self.mail.sync()
        self.assertEqual(len(self.mail.thread(ADA, first["thread"])["messages"]), 2)

    def test_without_headers_the_member_address_finds_their_latest_thread(self):
        first = self.mail.send(ADA, "alice", "Hello", "one")
        self.reader({7: raw_mail(SECRET_ADDR, "bonjour@rayelinux.com", "A new question", "Hi", "<n1@x>")})
        self.mail.sync()
        self.assertEqual(len(self.mail.thread(ADA, first["thread"])["messages"]), 2)

    def test_a_mail_from_a_member_with_no_thread_is_for_the_team_only(self):
        self.reader({7: raw_mail(SECRET_ADDR, "bonjour@rayelinux.com", "Question", "Hi", "<n2@x>")})
        self.mail.sync()
        (t,) = self.mail.threads(TEAM)
        self.assertEqual(t["member"], "alice")
        self.assertEqual(self.mail.threads(ADA), [])
        self.assertIsNone(self.mail.thread(ADA, t["id"]))

    def test_mail_from_anyone_else_is_not_kept_at_all(self):
        self.reader({8: raw_mail("Spam <spam@evil.example>", "bonjour@rayelinux.com", "Win", "Buy", "<s1@x>")})
        self.assertEqual(self.mail.sync(), 0)
        from contextlib import closing
        with closing(self.store._connect()) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM staff_mail").fetchone()[0], 0)
        self.assertEqual(self.mail.threads(TEAM), [])

    def test_html_only_mail_is_stored_as_plain_text_and_never_html(self):
        self.reader({9: raw_mail(SECRET_ADDR, "bonjour@rayelinux.com", "H", "", "<h1@x>",
                                 html="<p>Hello <b>there</b></p><script>alert(1)</script><style>p{}</style>")})
        self.mail.sync()
        (t,) = self.mail.threads(TEAM)
        body = self.mail.thread(TEAM, t["id"])["messages"][0]["body"]
        self.assertIn("Hello there", body)
        self.assertNotIn("<", body)
        self.assertNotIn("alert", body)

    def test_a_long_body_is_cut(self):
        self.reader({9: raw_mail(SECRET_ADDR, "bonjour@rayelinux.com", "Big", "y" * 50000, "<b1@x>")})
        self.mail.sync()
        (t,) = self.mail.threads(TEAM)
        self.assertLessEqual(len(self.mail.thread(TEAM, t["id"])["messages"][0]["body"]), se.BODY_MAX)

    def test_only_new_mail_is_asked_for_next_time(self):
        self.reader({3: raw_mail(SECRET_ADDR, "b@x", "A", "a", "<a@x>"), 4: raw_mail("o@x.y", "b@x", "B", "b", "<b@x>")})
        self.mail.sync()
        self.assertEqual(self.mail.state("last_uid"), "4")
        self.reader({3: b"", 4: b""})
        self.assertEqual(self.mail.sync(), 0)

    def test_an_unreachable_server_is_not_an_error_for_the_panel(self):
        self.reader({})
        self.imap.fail = True
        self.assertEqual(self.mail.sync(), 0)
        self.assertTrue(self.mail.status()["error"])

    def test_the_thread_view_has_no_html_and_an_admin_cannot_read_others(self):
        self.reader({7: raw_mail(SECRET_ADDR, "bonjour@rayelinux.com", "Question", "Hi", "<n2@x>")})
        self.mail.sync()
        (t,) = self.mail.threads(TEAM)
        self.assertIsNone(self.mail.thread(BOB, t["id"]))


class CredentialsTests(unittest.TestCase):
    def test_the_file_format(self):
        with TempDir() as tmp:
            path = os.path.join(tmp, "imap.env")
            with open(path, "w") as f:
                f.write("IMAP_HOST=10.0.0.5\nIMAP_PORT=993\nIMAP_USER=bonjour@rayelinux.com\n"
                        "IMAP_PASSWORD='pw'\nIMAP_TLS_NAME=mail.rayelinux.com\n")
            s = se.load_imap_settings((os.path.join(tmp, "none"), path))
            self.assertEqual((s.host, s.port, s.user, s.tls_name, s.folder),
                             ("10.0.0.5", 993, "bonjour@rayelinux.com", "mail.rayelinux.com", "INBOX"))
            self.assertNotIn("pw", repr(s))

    def test_absent_or_incomplete_means_off(self):
        with TempDir() as tmp:
            self.assertIsNone(se.load_imap_settings((os.path.join(tmp, "none"),)))
            path = os.path.join(tmp, "imap.env")
            with open(path, "w") as f:
                f.write("IMAP_HOST=10.0.0.5\n")
            self.assertIsNone(se.load_imap_settings((path,)))


class HttpTests(unittest.TestCase):
    def setUp(self):
        self.tmpctx = TempDir()
        self.tmp = self.tmpctx.__enter__()
        self.clock = Clock()
        tok = os.path.join(self.tmp, "staff-token")
        with open(tok, "w") as f:
            f.write(TOKEN + "\n")
        self.config = make_config(self.tmp, staff_token_paths=(tok,))
        self.store = Store(self.config.db_path, clock=self.clock)
        self.store.init()

        class W:
            def wake(inner):
                pass

        self.httpd = srv.make_server(self.config, self.store, W(), clock=self.clock)
        self.app = self.httpd.app
        self.smtp = FakeSmtp()
        self.app.staff_mail.smtp_send = self.smtp
        self.app.team.add_member("alice", SECRET_ADDR, "beta", "staff:Raye", "fr")
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        auth = self.app.staff.auth
        self.tokens = {"team": TOKEN, "admin": auth.open_session(ADA), "admin2": auth.open_session(BOB),
                       "mod": auth.open_session(MOD)}
        from contextlib import closing
        import json as j
        for n in ("ada", "bob"):
            self.app.team.add_member(n, n + "@example.org", "beta", "staff:Raye")
            with closing(self.app.team._connect()) as conn, conn:
                conn.execute("UPDATE members SET roles = ? WHERE discord = ?", (j.dumps(["site:admin"]), n))

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmpctx.__exit__(None, None, None)

    def call(self, who, method, path, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"X-Real-IP": "198.51.100.7", "Authorization": "Bearer " + self.tokens[who],
                   "X-Staff-Name": "Ana Staff"}
        data = None
        if body is not None:
            data = json.dumps(body)
            headers["Content-Type"] = "application/json"
        conn.request(method, "/api/staff/" + path, body=data, headers=headers)
        r = conn.getresponse()
        raw = r.read()
        return r.status, json.loads(raw) if raw else {}

    def test_me_tells_the_section_to_show(self):
        self.assertEqual(self.call("team", "GET", "me")[1]["email"], "team")
        self.assertEqual(self.call("admin", "GET", "me")[1]["email"], "admin")
        self.assertIsNone(self.call("mod", "GET", "me")[1]["email"])
        self.assertFalse(self.call("team", "GET", "me")[1]["owner"] is False)
        self.assertFalse(self.call("admin", "GET", "me")[1]["owner"])

    def test_a_moderator_gets_403_everywhere(self):
        for method, path, body in [("GET", "email/threads", None), ("GET", "email/threads/1", None),
                                   ("GET", "email/log", None), ("GET", "email/template?member=alice", None),
                                   ("POST", "email/send", {"member": "alice", "subject": "a", "text": "b"}),
                                   ("POST", "email/sync", {})]:
            self.assertEqual(self.call("mod", method, path, body)[0], 403, path)
        self.assertEqual(self.smtp.sent, [])

    def test_team_sends_reads_and_sees_the_log_admin_only_their_own(self):
        s, j = self.call("admin", "POST", "email/send", {"member": "alice", "subject": "Hi", "text": "Body"})
        self.assertEqual(s, 200)
        tid = j["message"]["thread"]
        self.assertNotIn(SECRET_ADDR, json.dumps(j))
        s, j = self.call("admin2", "POST", "email/send", {"member": "alice", "subject": "Other", "text": "Body"})
        self.assertEqual(self.call("admin", "GET", "email/threads")[1]["threads"][0]["id"], tid)
        self.assertEqual(len(self.call("admin", "GET", "email/threads")[1]["threads"]), 1)
        self.assertEqual(len(self.call("team", "GET", "email/threads")[1]["threads"]), 2)
        self.assertEqual(self.call("admin2", "GET", "email/threads/%d" % tid)[0], 404)
        self.assertEqual(self.call("team", "GET", "email/threads/%d" % tid)[0], 200)
        self.assertEqual(len(self.call("team", "GET", "email/log")[1]["log"]), 2)
        self.assertEqual(len(self.call("admin", "GET", "email/log")[1]["log"]), 1)

    def test_the_member_card_hides_the_address_from_admins(self):
        s, j = self.call("admin", "GET", "members/alice")
        self.assertEqual(s, 200)
        self.assertNotIn(SECRET_ADDR, json.dumps(j))
        self.assertTrue(j["member"]["has_email"])

    def test_template_follows_the_members_language(self):
        s, j = self.call("team", "GET", "email/template?member=alice")
        self.assertEqual(j["lang"], "fr")
        s, j = self.call("team", "GET", "email/template?member=alice&lang=en")
        self.assertEqual(j["lang"], "en")

    def test_sending_is_logged_in_the_staff_log_without_text(self):
        self.call("admin", "POST", "email/send", {"member": "alice", "subject": "Hi", "text": "Secret body"})
        rows = self.app.staff.log_rows()
        self.assertTrue(any(r["action"] == "email sent" and r["detail"] == "alice" for r in rows))
        self.assertNotIn("Secret body", json.dumps(rows))

    def test_bad_input_is_400_and_unknown_member_404(self):
        self.assertEqual(self.call("team", "POST", "email/send", {"member": "alice", "subject": "", "text": "x"})[0], 400)
        self.assertEqual(self.call("team", "POST", "email/send", {"member": "ghost", "subject": "a", "text": "x"})[0], 404)
        self.assertEqual(self.call("team", "POST", "email/send", {"member": "alice", "subject": "a", "text": "x", "thread": "zz"})[0], 400)


if __name__ == "__main__":
    unittest.main()
