"""Tests for automated GitHub PR diff proof review, pending proof backfill,
weekly bug-fix vs monthly idea cadence, auto-accept 'all', and live backlog sync."""

import json
import unittest
from contextlib import closing

from helpers import Clock, TempDir, make_config
from raye_site import (
    applications as apps,
    backlog_sync,
    proposals,
    task_proof as tp,
    task_rules as tr,
    tasks as tk,
    team as tm,
)
from test_ai_automation import DualOpener

DAY = 86400
HEAD = "b" * 40


class AutoProofReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(TempDir())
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

    def take(self, title="Fix taskbar menu clipping", kind="bug", points=8):
        tid = self.tasks.create(title, "Keep popup inside screen edges", "developer", points, "owner", kind=kind)
        self.tasks.offer(tid, "owner", only=["dev.one"])
        with self.store._connect() as conn:
            tok = conn.execute("SELECT secret FROM task_offers WHERE task_id = ?", (tid,)).fetchone()[0]
        self.assertEqual(self.tasks.answer(tok, True)[0], "accepted")
        return tid, tok

    def test_github_evidence_reads_open_pr_files_and_diff(self):
        def opener(url):
            if url.endswith("/pulls/11"):
                return 200, {
                    "user": {"login": "dev-one"}, "merged": False, "state": "open",
                    "title": "Fix taskbar menu clipping", "body": "Clamps popup to monitor bounds",
                    "head": {"sha": HEAD}, "base": {"ref": "dev"},
                    "changed_files": 1, "additions": 12, "deletions": 2,
                }
            if url.endswith("/pulls/11/files?per_page=30"):
                return 200, [{
                    "filename": "shell/panel/Menu.qml", "status": "modified",
                    "additions": 12, "deletions": 2, "patch": "@@ -1,2 +1,12 @@\n+clampX()",
                }]
            return 404, None

        ev = tp.github_evidence("https://github.com/Raye-Linux/theme/pull/11",
                                {"discord": "dev.one", "github": "dev-one"}, opener)
        self.assertTrue(ev["checked"])
        self.assertTrue(ev["pr_open"])
        self.assertTrue(ev["author_match"])
        self.assertTrue(ev["org_match"])
        self.assertFalse(ev["match"])  # not merged yet -> backward-compatible
        self.assertEqual(ev["head_sha"], HEAD)
        self.assertIn("shell/panel/Menu.qml", ev["files"][0])
        self.assertIn("clampX()", ev["diff"])
        self.assertEqual(tp.decide(("done", 0.95, "clean fix"), ev), "accept_pr")

    def test_open_pr_auto_queues_for_merge_and_awards_points_once_merged(self):
        tid, tok = self.take()
        ev = {
            "kind": "github-pull", "checked": True, "fake": False, "match": False,
            "pr_open": True, "author_match": True, "org_match": True,
            "head_sha": HEAD, "title": "Fix taskbar menu clipping",
            "files": ["shell/Menu.qml (modified +10/-2)"], "diff": "+clamp()",
            "note": "open pull request by the member (ready for AI review and auto-merge)",
        }
        proofs = tp.Proofs(
            self.tasks,
            ai=lambda t, txt, e: {"verdict": "done", "confidence": 0.95, "reason": "diff fixes clipping"},
            fetch=lambda link, m: ev,
        )
        proofs.init()
        res = proofs.submit(tok, "https://github.com/Raye-Linux/theme/pull/11", "Fixed the popup bounds in QML")
        self.assertEqual(res["outcome"], "accepting")
        row = proofs.get(res["id"])
        self.assertEqual((row["merge_state"], row["merge_head"], row["decided_by"], row["auto"]),
                         ("pending", HEAD, "ai", 1))
        self.assertEqual(len(proofs.pending_merges()), 1)
        # VM 114 merge job reports merged -> task completed and points awarded automatically
        self.assertTrue(proofs.merge_done(res["id"], "merged", "merge commit abc into dev"))
        self.assertEqual(self.tasks.get(tid)["state"], "done")
        self.assertEqual(self.team.member("dev.one")["score"], 48)

    def test_recheck_pending_backfills_previously_unapproved_proofs(self):
        tid, tok = self.take("Translate settings to German", kind="other", points=10)
        # Initially AI was down -> proof sits in 'review'
        proofs = tp.Proofs(self.tasks, ai=lambda t, txt, e: None, fetch=lambda l, m: {
            "kind": "github-pull", "checked": True, "fake": False, "match": False,
            "note": "the pull request is not merged yet",
        })
        proofs.init()
        pid = proofs.submit(tok, "https://github.com/Raye-Linux/settings/pull/11",
                            "Added all German translations")["id"]
        self.assertEqual(proofs.get(pid)["outcome"], "review")

        # Now Claude AI inspects the real PR diff -> queues for auto-merge!
        proofs.fetch = lambda l, m: {
            "kind": "github-pull", "checked": True, "fake": False, "match": False,
            "pr_open": True, "author_match": True, "org_match": True, "head_sha": HEAD,
            "files": ["locales/de.po (added +200/-0)"], "note": "open PR by member",
        }
        proofs.ai = lambda t, txt, e: {"verdict": "done", "confidence": 0.92, "reason": "complete German translation"}
        out = proofs.recheck_pending(force=True)
        self.assertEqual(out, {"checked": 1, "approved": 0, "queued_merge": 1})
        self.assertEqual(proofs.get(pid)["outcome"], "accepting")

    def test_prefer_claude_calls_claude_first_then_ollama_fallback(self):
        op = DualOpener(
            ollama='{"verdict": "unsure", "confidence": 0.1, "reason": "ollama"}',
            claude='{"verdict": "done", "confidence": 0.95, "reason": "claude verified diff"}',
        )
        out = tp.ai_verdict("http://127.0.0.1:11434", "m", {"task": "t"},
                            opener=op, tries=1, pause=lambda _: None,
                            claude_key="sk-test", prefer_claude=True)
        self.assertEqual(out["verdict"], "done")
        self.assertEqual(len(op.calls), 1)
        self.assertIn("anthropic.com", op.calls[0][0])

        # If Claude fails, falls back cleanly to local Ollama
        op2 = DualOpener(
            ollama='{"verdict": "done", "confidence": 0.9, "reason": "ollama fallback"}',
            claude=OSError("claude timeout"),
        )
        out2 = tp.ai_verdict("http://127.0.0.1:11434", "m", {"task": "t"},
                             opener=op2, tries=1, pause=lambda _: None,
                             claude_key="sk-test", prefer_claude=True)
        self.assertEqual(out2["reason"], "ollama fallback")


class CadenceAndProposalsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(TempDir())
        self.clock = Clock()
        self.store = apps.Store(make_config(self.tmp).db_path, self.clock)
        self.store.init()
        self.team = tm.Team(self.store, self.clock, ai=lambda a: None)
        self.team.init()
        self.tasks = tk.Tasks(self.team)
        self.tasks.init()
        self.rules = tr.Rules(self.tasks)
        self.rules.init()
        self.props = proposals.Proposals(self.team, self.tasks)
        self.props.init()
        for name, score in (("dev.one", 60), ("dev.two", 50)):
            self.team.add_member(name, name + "@example.org", "developer", "owner")
            with self.store._connect() as conn, conn:
                conn.execute("UPDATE members SET github = ?, score = ? WHERE discord = ?",
                             (name.replace(".", "-"), score, name))

    def _take(self, who, title, kind, points=5):
        tid = self.tasks.create(title, "", "developer", points, "owner", kind=kind)
        self.tasks.offer(tid, "owner", only=[who])
        with self.store._connect() as conn:
            tok = conn.execute("SELECT secret FROM task_offers WHERE task_id = ? AND discord = ?",
                               (tid, who)).fetchone()[0]
        self.assertEqual(self.tasks.answer(tok, True)[0], "accepted")
        return tid

    def test_bugs_have_7_day_deadline_and_ideas_have_30_day_monthly_deadline(self):
        bug_id = self._take("dev.one", "Fix audio crash", kind="bug", points=5)
        idea_id = self._take("dev.two", "Add custom theme presets", kind="idea", points=8)
        self.clock.advance(8 * DAY)
        swept = self.rules.sweep()
        # Bug task is swept after 7 days; monthly idea task is NOT swept after 8 days
        self.assertEqual(swept, [bug_id])
        self.assertEqual(self.tasks.get(idea_id)["state"], "taken")
        self.assertEqual(self.team.member("dev.two")["score"], 50)
        # After 31 days total, monthly idea task IS swept
        self.clock.advance(23 * DAY)
        self.assertEqual(self.rules.sweep(), [idea_id])

    def test_bugs_prioritized_first_and_weekly_bug_rotation_and_auto_all(self):
        self.props.set_auto("all", "owner")
        # dev.one already completed a bug fix this week -> dev.two should get the next bug fix first!
        done_bug = self._take("dev.one", "Old bug fix", kind="bug", points=5)
        self.tasks.set_state(done_bug, "done", "owner")

        ai_out = json.dumps({"tasks": [
            {"title": "Add workspace overview animations", "details": "Monthly release feature",
             "skill": "developer", "points": 8, "size": "L", "access": "repo", "kind": "idea",
             "source": "idea-1", "confidence": 0.9},
            {"title": "Fix bluetooth reconnect crash", "details": "P1 bug from Discord #bugs",
             "skill": "developer", "points": 8, "size": "L", "access": "repo", "kind": "bug",
             "source": "bug-1", "confidence": 0.92},
        ]})
        ids = self.props.generate("# backlog", lambda prompt: ai_out)
        self.assertEqual(len(ids), 2)
        first = self.props.get(ids[0])
        second = self.props.get(ids[1])
        # Bug prioritized first, assigned to dev.two (who hasn't done a bug fix this week), auto-accepted even as size L!
        self.assertEqual((first["kind"], first["assignee"], first["state"]), ("bug", "dev.two", "accepted"))
        self.assertEqual((second["kind"], second["assignee"], second["state"]), ("idea", "dev.one", "accepted"))
        self.assertEqual(self.tasks.get(first["task_id"])["kind"], "bug")
        self.assertEqual(self.tasks.get(second["task_id"])["kind"], "idea")
        # Auto-accepted offers mark the first assignee busy so the next task spreads to another member
        self.assertNotEqual(first["assignee"], second["assignee"])


class BacklogSyncTests(unittest.TestCase):
    def test_fetch_and_build_backlog_and_digest(self):
        class FakeDiscord:
            def __init__(self):
                self.posted = []

            def call(self, method, path, body=None):
                if method == "POST":
                    self.posted.append((path, body["content"]))
                    return 200, {"id": "1"}
                if path.endswith("/threads/active"):
                    return 200, {"threads": [
                        {"id": "100", "parent_id": "1", "name": "Taskbar crashes on unplug", "thread_metadata": {}},
                        {"id": "101", "parent_id": "1", "name": "How to report a bug", "thread_metadata": {}},
                        {"id": "200", "parent_id": "2", "name": "Per-app volume mixer", "thread_metadata": {}},
                    ]}
                if "/threads/archived/" in path:
                    return 200, {"threads": []}
                if path.endswith("/messages/100"):
                    return 200, {"content": "Shell exits when HDMI monitor unplugged"}
                if path.endswith("/messages/200"):
                    return 200, {"content": "Quick volume slider per app in tray"}
                return 404, None

        d = FakeDiscord()
        bugs = backlog_sync.fetch_forum_threads(d, "99", "1")
        ideas = backlog_sync.fetch_forum_threads(d, "99", "2")
        self.assertEqual([b["title"] for b in bugs], ["Taskbar crashes on unplug"])
        self.assertEqual([i["title"] for i in ideas], ["Per-app volume mixer"])
        md = backlog_sync.build_backlog(bugs, ideas, "- theme#15: crash on resume", "- Idea: faster boot")
        self.assertLess(md.index("Discord #bugs"), md.index("Discord #ideas"))
        self.assertIn("theme#15: crash on resume", md)
        self.assertIn("Idea: faster boot", md)
        self.assertTrue(backlog_sync.post_digest(d, "555", [
            {"kind": "bug", "skill": "developer", "title": "Fix HDMI crash", "assignee": "dev.one", "state": "accepted"},
            {"kind": "idea", "skill": "developer", "title": "Per-app mixer", "assignee": "dev.two", "state": "proposed"},
        ]))
        self.assertIn("Priority bug fixes", d.posted[0][1])
        self.assertIn("High-impact ideas", d.posted[0][1])


if __name__ == "__main__":
    unittest.main()
