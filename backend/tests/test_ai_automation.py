"""Tests for unified Local AI -> Claude Haiku fallback, automatic application
review (no human needed), Raye Assistant fallback, and staff notification
anti-spam cooldown."""

import io
import json
import unittest
from contextlib import closing
from pathlib import Path

from helpers import Clock, TempDir, make_config
from raye_site import (
    ai_client,
    app_moderation,
    applications as apps,
    link_scan,
    moderation,
    notify as nt,
    proposals,
    reviews,
    server,
    support,
    task_proof,
    team,
)
from raye_site.store import Store
from test_app_moderation import GOOD_SKILLS, GOOD_WHY, good_app
from test_applications import good
from test_support import FakeOllama, kb
from test_team_org import Base


class DualOpener:
    """Fake urllib opener distinguishing Ollama (/api/chat) from Anthropic (/v1/messages)."""

    def __init__(self, ollama=None, claude=None):
        self.ollama = ollama
        self.claude = claude
        self.calls = []

    def open(self, req, timeout=10):
        body = json.loads(req.data.decode("utf-8")) if req.data else None
        self.calls.append((req.full_url, body, dict(req.header_items())))
        if req.full_url == ai_client.CLAUDE_URL:
            if isinstance(self.claude, Exception):
                raise self.claude
            payload = self.claude if isinstance(self.claude, dict) else {
                "content": [{"type": "text", "text": self.claude}],
                "stop_reason": "end_turn",
            }
            return io.BytesIO(json.dumps(payload).encode("utf-8"))
        if isinstance(self.ollama, Exception):
            raise self.ollama
        payload = self.ollama if isinstance(self.ollama, dict) else {
            "message": {"content": self.ollama},
            "done": True,
        }
        return io.BytesIO(json.dumps(payload).encode("utf-8"))


class AIClientFallbackTests(unittest.TestCase):
    def test_local_ollama_runs_first_with_think_false_and_keep_alive(self):
        opener = DualOpener(
            ollama='{"verdict": "approve", "reason": "local ok"}',
            claude='{"verdict": "reject", "reason": "should not be called"}',
        )
        out = ai_client.chat_json(
            "http://192.168.8.232:11434", "TechorayeAI:latest", "Check this",
            claude_key="sk-ant-test", opener=opener,
        )
        self.assertEqual(out, {"verdict": "approve", "reason": "local ok"})
        self.assertEqual(len(opener.calls), 1)
        url, body, _ = opener.calls[0]
        self.assertEqual(url, "http://192.168.8.232:11434/api/chat")
        self.assertIs(body["think"], False)
        self.assertEqual(body["keep_alive"], -1)
        self.assertEqual(body["format"], "json")

    def test_falls_back_to_claude_haiku_when_ollama_fails(self):
        opener = DualOpener(
            ollama=TimeoutError("ollama timed out"),
            claude='```json\n{"verdict": "approve", "reason": "haiku ok"}\n```',
        )
        out = ai_client.chat_json(
            "http://192.168.8.232:11434", "TechorayeAI:latest", "Check this",
            claude_key="sk-ant-test", opener=opener,
        )
        self.assertEqual(out, {"verdict": "approve", "reason": "haiku ok"})
        self.assertEqual(len(opener.calls), 2)
        url, body, headers = opener.calls[1]
        self.assertEqual(url, ai_client.CLAUDE_URL)
        self.assertEqual(body["model"], "claude-haiku-5-5")
        self.assertEqual(headers.get("X-api-key"), "sk-ant-test")

    def test_all_reviewers_fallback_to_claude_haiku(self):
        err = OSError("ollama down")

        # 1. app_moderation
        op = DualOpener(ollama=err, claude='{"verdict": "approve", "reason": "sincere"}')
        self.assertEqual(
            app_moderation.ai_verdict("http://127.0.0.1:11434", "m", good_app(),
                                      opener=op, claude_key="k"),
            ("approve", "sincere"),
        )

        # 2. team.ai_review
        op = DualOpener(ollama=err, claude='{"adjust": 8, "decision": "accept", "reason": "solid PC and report"}')
        self.assertEqual(
            team.ai_review("http://127.0.0.1:11434", "m", good_app(),
                           opener=op, claude_key="k"),
            (8, "solid PC and report", "accept"),
        )

        # 3. reviews.ai_verdict
        op = DualOpener(ollama=err, claude='{"verdict": "approve", "reason": "real review"}')
        self.assertEqual(
            reviews.ai_verdict("http://127.0.0.1:11434", "m", "Great distro!",
                               opener=op, claude_key="k"),
            ("approve", "real review"),
        )

        # 4. task_proof.ai_verdict
        op = DualOpener(ollama=err, claude='{"verdict": "done", "confidence": 0.95, "reason": "merged"}')
        self.assertEqual(
            task_proof.ai_verdict("http://127.0.0.1:11434", "m", {"task": "t"},
                                  opener=op, tries=1, pause=lambda _: None, claude_key="k"),
            {"verdict": "done", "confidence": 0.95, "reason": "merged"},
        )

        # 5. moderation.Classifier (bug reports)
        op = DualOpener(ollama=err, claude='{"fault": "crash on boot", "label": "bug"}')
        clf = moderation.Classifier("http://127.0.0.1:11434", "m", opener=op, claude_key="k")
        self.assertEqual(clf.label({"what": "crash on boot", "steps": "start pc"}), "bug")

        # 6. proposals.ollama_ai
        op = DualOpener(ollama=err, claude='{"tasks": []}')
        ask = proposals.ollama_ai("http://127.0.0.1:11434", "m", opener=op, claude_key="k")
        self.assertEqual(ask("prompt"), '{"tasks": []}')

        # 7. link_scan.ai_verdict
        op = DualOpener(ollama=err, claude='{"verdict": "clean", "reason": "normal docs"}')
        self.assertEqual(
            link_scan.ai_verdict("http://127.0.0.1:11434", "m", {"url": "https://example.org"},
                                 opener=op, claude_key="k"),
            ("clean", "normal docs"),
        )


class SupportAssistantFallbackTests(unittest.TestCase):
    def test_help_bubble_uses_local_ollama_first_and_falls_back_to_claude_haiku(self):
        # Local Ollama succeeds -> Claude never called
        with FakeOllama(pieces=("Local ", "answer.")) as ok_ollama:
            claude_op = DualOpener(claude="Claude answer should not be used.")
            sup = support.Support(ok_ollama.url, "TechorayeAI:latest", kb=kb(),
                                  claude_key="sk-ant-test", claude_opener=claude_op)
            body, _ = sup.prepare("en", [("user", "how to install")])
            self.assertIs(body["think"], False)
            self.assertEqual(body["keep_alive"], -1)
            out = "".join(sup.stream(body, lambda: None))
            self.assertEqual(out, "Local answer.")
            self.assertEqual(claude_op.calls, [])

        # Local Ollama fails (500) -> seamlessly falls back to Claude Haiku
        with FakeOllama(status=500) as bad_ollama:
            claude_op = DualOpener(claude="Fallback from Claude Haiku.")
            sup = support.Support(bad_ollama.url, "TechorayeAI:latest", kb=kb(),
                                  claude_key="sk-ant-test", claude_opener=claude_op)
            body, _ = sup.prepare("en", [("user", "how to install")])
            out = "".join(sup.stream(body, lambda: None))
            self.assertEqual(out, "Fallback from Claude Haiku.")
            self.assertEqual(len(claude_op.calls), 1)
            self.assertEqual(claude_op.calls[0][1]["model"], "claude-haiku-5-5")


class AutoApplicationReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(TempDir())
        self.clock = Clock()
        cfg = make_config(self.tmp)
        self.app = server.App(cfg, Store(cfg.db_path), None, self.clock)
        self.app.join.background = False
        self.app.moderator.ai = lambda a: ("approve", "sincere")
        self.app.notifier.scan()  # baseline

    def submit(self, **over):
        data = dict(good_app(role="beta", discord_id="554847371561926667"), account_token=None)
        data.update(over)
        return self.app.join.submit(data)

    def mails(self, ref):
        with closing(self.app.join.store._connect()) as conn:
            return [r[0] for r in conn.execute("SELECT kind FROM app_mail WHERE app_id = ?", (ref,))]

    def test_good_application_is_auto_accepted_with_no_human_needed(self):
        self.app.team.ai = lambda a: (6, "Clear hardware details and testing plan.", "accept")
        self.clock.advance(60)
        ref = self.submit()
        row = self.app.join.store.get(ref)
        self.assertEqual(row["status"], "approved")
        self.assertEqual(row["decided_by"], "ai")
        self.assertIn("Clear hardware details", row["decision_note"])
        self.assertIn("accepted", self.mails(ref))
        self.assertNotIn("received", self.mails(ref))
        self.assertIsNotNone(self.app.team.member("alice_dev"))
        # Zero human notifications!
        self.assertEqual(self.app.notifier.scan(), 0)

    def test_weak_application_is_auto_declined_with_no_human_needed(self):
        self.app.team.ai = lambda a: (-10, "Vague application with no concrete details.", "decline")
        self.clock.advance(60)
        ref = self.submit()
        row = self.app.join.store.get(ref)
        self.assertEqual(row["status"], "declined")
        self.assertEqual(row["decided_by"], "ai")
        self.assertIn("declined", self.mails(ref))
        self.assertNotIn("received", self.mails(ref))
        self.assertIsNone(self.app.team.member("alice_dev"))
        self.assertEqual(self.app.notifier.scan(), 0)

    def test_ambiguous_application_still_goes_to_human_with_note(self):
        self.app.team.ai = lambda a: (0, "Unusual case, needs staff check.", "review")
        self.clock.advance(60)
        ref = self.submit()
        row = self.app.join.store.get(ref)
        self.assertEqual(row["status"], "pending")
        self.assertIn("received", self.mails(ref))
        notes = self.app.staff.notes(ref)
        self.assertTrue(any("Unusual case" in n["text"] for n in notes))

    def test_retry_unreviewed_applications_decides_timed_out_apps(self):
        self.app.team.ai = lambda a: None
        self.clock.advance(60)
        ref = self.submit()
        self.assertEqual(self.app.join.store.get(ref)["status"], "pending")
        self.app.team.ai = lambda a: (5, "Good tester setup.", "accept")
        self.assertEqual(self.app.retry_unreviewed_applications(), 1)
        self.assertEqual(self.app.join.store.get(ref)["status"], "approved")
        self.assertEqual(self.app.join.store.get(ref)["decided_by"], "ai")

    def test_unchecked_moderation_rescan_triggers_auto_accept(self):
        self.app.moderator.ai = lambda a: None
        self.app.team.ai = lambda a: (5, "Solid PR history.", "accept")
        self.clock.advance(60)
        ref = self.submit(discord="navefox_test", email="nave@example.org", discord_id="554847371561926668")
        # Initial moderation failed -> left unchecked and pending even though start_score was set
        row = self.app.join.store.get(ref)
        self.assertEqual(row["moderation"], "unchecked")
        self.assertEqual(row["status"], "pending")
        # Later moderation scan succeeds -> clears moderation AND auto-accepts without manual intervention
        self.app.moderator.ai = lambda a: ("approve", "Genuine developer application.")
        self.app.moderator.scan(apply=True)
        row = self.app.join.store.get(ref)
        self.assertEqual(row["moderation"], "clear")
        self.assertEqual(row["status"], "approved")
        self.assertEqual(row["decided_by"], "ai")

    def test_restored_application_is_not_auto_declined_by_ai(self):
        self.app.moderator.ai = lambda a: ("reject", "false positive")
        self.app.team.ai = lambda a: (-10, "Looks weak", "decline")
        ref = self.submit()
        self.assertEqual(self.app.staff.act(ref, "restore", "owner"), "new")
        self.assertEqual(self.app.join.store.get(ref)["status"], "pending")

    def test_moderator_application_always_waits_for_human_review(self):
        for decision, reason in (("accept", "Very calm and experienced."), ("decline", "Short answer.")):
            with self.subTest(decision=decision):
                self.app.team.ai = lambda a, d=decision, r=reason: (5, r, d)
                self.clock.advance(60)
                ref = self.submit(role="moderator", discord=f"mod_{decision}",
                                  email=f"mod_{decision}@example.org", discord_id="554847371561926667")
                row = self.app.join.store.get(ref)
                self.assertEqual(row["status"], "pending")
                self.assertIn("received", self.mails(ref))
                notes = self.app.staff.notes(ref)
                self.assertTrue(any(reason in n["text"] for n in notes))


class NotifyCooldownTests(Base):
    def setUp(self):
        super().setUp()
        self.add("boss.one", "developer")
        self.add("owner.one", "developer")
        with self.store._connect() as conn, conn:
            conn.execute("UPDATE members SET roles = ? WHERE discord = 'boss.one'", ('["site:admin"]',))
            conn.execute("UPDATE members SET discord_id = ? WHERE discord = 'owner.one'",
                         (nt.OWNER_DISCORD_ID,))
        self.push_calls = []
        self.n = nt.Notifier(self.tasks, lambda ep: self.push_calls.append(ep) or 201,
                             keyfile=Path(self.tmp) / "vapid.pem")
        self.n.init()
        self.n.scan()

    def _new_app(self, idx, moderation="clear"):
        self.clock.now += 60
        ref, _ = self.store.add(apps.validate(good(email=f"u{idx}@example.org", discord=f"user_{idx}")),
                                moderation=moderation)
        return ref

    def test_checking_applications_do_not_trigger_human_notification(self):
        self._new_app(1, moderation="checking")
        self.assertEqual(self.n.scan(), 0)

    def test_admins_are_not_spammed_every_five_minutes(self):
        self._new_app(1)
        self.assertEqual(self.n.scan(), 1)
        # 3 more items arrive 5 minutes later -> recorded, but NO extra spam emails!
        for idx in (2, 3, 4):
            self.clock.now += 300
            self._new_app(idx)
            self.n.scan()
        mails = self.rows("SELECT discord, key FROM kit_mail WHERE key LIKE 'notify:%'")
        self.assertEqual(len(mails), 1)
        # After 6 hours cooldown expires -> 1 new email allowed
        self.clock.now += nt.EMAIL_COOLDOWN + 10
        self._new_app(5)
        self.n.scan()
        mails = self.rows("SELECT discord, key FROM kit_mail WHERE key LIKE 'notify:%'")
        self.assertEqual(len(mails), 2)

    def test_owner_sanction_alert_bypasses_cooldown(self):
        from raye_site import sanctions as sc
        # Even if owner is also an admin who was just notified, sanctions still mail immediately
        with self.store._connect() as conn, conn:
            conn.execute("UPDATE members SET roles = ? WHERE discord = 'owner.one'", ('["site:admin"]',))
        self._new_app(1)
        self.n.scan()
        s = sc.Sanctions(self.team)
        with self.store._connect() as conn, conn:
            s._keep(conn, {"id": "w9", "discord": "boss.one", "moderator": "5", "kind": "warn",
                           "reason": "x", "at": int(self.clock()) + 5}, "waiting")
        self.n.scan()
        keys = [r["key"] for r in self.rows("SELECT key FROM kit_mail WHERE discord = 'owner.one' AND key LIKE 'notify:%'")]
        self.assertIn("notify:sanction:w9", keys)


if __name__ == "__main__":
    unittest.main()
