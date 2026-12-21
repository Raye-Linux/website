"""Something needs a human: panel staff get one email and one desktop
notification per item, never twice, never for what the system decided alone."""

import unittest
from pathlib import Path

from raye_site import applications as apps
from raye_site import notify as nt

from test_team_org import Base
from test_applications import good

ENDPOINT = "https://fcm.googleapis.com/fcm/send/abc"


class Pusher:
    def __init__(self):
        self.sent, self.gone = [], set()

    def __call__(self, endpoint):
        self.sent.append(endpoint)
        return 410 if endpoint in self.gone else 201


class NotifyTests(Base):
    def setUp(self):
        super().setUp()
        self.add("boss.one", "developer")
        self.add("dev.one", "developer")
        with self.store._connect() as conn, conn:
            conn.execute("UPDATE members SET roles = ? WHERE discord = 'boss.one'", ('["site:admin"]',))
        self.push = Pusher()
        self.n = nt.Notifier(self.tasks, self.push, keyfile=Path(self.tmp) / "vapid.pem")
        self.n.init()
        self.n.subscribe("boss.one", ENDPOINT)
        self.n.scan()                                   # the baseline: what waits already is not news

    def mails(self):
        return self.rows("SELECT discord, key FROM kit_mail WHERE key LIKE 'notify:%'")

    def new_application(self):
        self.clock.now += 60
        return self.store.add(apps.validate(good()))[0]

    def test_a_new_application_notifies_once_by_email_and_push(self):
        self.new_application()
        self.assertEqual(self.n.scan(), 1)
        self.assertEqual(self.push.sent, [ENDPOINT])
        self.assertEqual([m["discord"] for m in self.mails()], ["boss.one"])
        self.assertEqual(self.n.scan(), 0)
        self.assertEqual(self.push.sent, [ENDPOINT])

    def test_what_waited_before_the_first_run_is_not_news(self):
        self.assertEqual(self.mails(), [])
        self.assertEqual(self.push.sent, [])

    def test_a_staff_sanction_is_mailed_to_the_owner_only(self):
        from raye_site import sanctions as sc
        with self.store._connect() as conn, conn:
            conn.execute("UPDATE members SET discord_id = ? WHERE discord = 'dev.one'", (sc.OWNER_DISCORD_ID,))
        s = sc.Sanctions(self.team)
        with self.store._connect() as conn, conn:
            s._keep(conn, {"id": "w1", "discord": "boss.one", "moderator": "5", "kind": "warn", "reason": "x",
                           "at": int(self.clock()) + 5}, "waiting")
        self.assertEqual((self.n.scan(), self.n.scan()), (1, 0))
        self.assertEqual([tuple(m.values()) for m in map(dict, self.mails())], [("dev.one", "notify:sanction:w1")])

    def test_a_proof_for_a_human_notifies_but_an_automatic_approval_does_not(self):
        tid = self.tasks.create("A task to prove", "details", "developer", 5, "owner")
        with self.store._connect() as conn, conn:
            conn.execute("CREATE TABLE IF NOT EXISTS task_proofs (id INTEGER PRIMARY KEY, task_id INT,"
                         " discord TEXT, outcome TEXT NOT NULL, at REAL)")
            self.clock.now += 60
            conn.execute("INSERT INTO task_proofs (task_id, discord, outcome, at) VALUES (?,?,?,?)",
                         (tid, "dev.one", "approved", self.clock()))
            conn.execute("INSERT INTO task_proofs (task_id, discord, outcome, at) VALUES (?,?,?,?)",
                         (tid, "dev.one", "review", self.clock()))
        self.assertEqual(self.n.scan(), 1)

    def test_a_dead_subscription_is_dropped(self):
        self.push.gone.add(ENDPOINT)
        self.new_application()
        self.n.scan()
        self.assertEqual(self.n.subscriptions(), [])

    def test_only_known_push_services_are_accepted(self):
        for bad in ("http://fcm.googleapis.com/x", "https://evil.example.org/x",
                    "https://127.0.0.1/x", "https://fcm.googleapis.com.evil.org/x"):
            with self.subTest(bad), self.assertRaises(ValueError):
                self.n.subscribe("boss.one", bad)
        self.n.subscribe("boss.one", "https://updates.push.services.mozilla.com/wpush/v2/abc")

    def test_the_vapid_key_is_made_once_and_signs_the_request(self):
        key1 = self.n.public_key()
        again = nt.Notifier(self.tasks, self.push, keyfile=Path(self.tmp) / "vapid.pem")
        self.assertEqual(again.public_key(), key1)
        header = self.n.authorization(ENDPOINT)
        self.assertTrue(header.startswith("vapid t="))
        self.assertIn(", k=" + key1, header)
        self.assertEqual(oct((Path(self.tmp) / "vapid.pem").stat().st_mode & 0o777), "0o600")


if __name__ == "__main__":
    unittest.main()
