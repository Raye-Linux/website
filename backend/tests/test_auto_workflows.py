"""Tests for automated GitHub PR diff proof review, pending proof backfill,
weekly bug-fix vs monthly idea cadence, auto-accept 'all', and live backlog sync."""

import json
import os
import tempfile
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
from raye_site.applications import Store
from raye_site.proposals import Proposals
from raye_site.tasks import Tasks
from raye_site.team import Team
from test_ai_automation import DualOpener

tasks_mod = tk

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


class RoleAndPromotionEmailTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now = 1_800_000_000.0
        self.store = Store(os.path.join(self.tmp.name, "site.db"))
        self.store.init()
        self.team = Team(self.store, clock=lambda: self.now)
        self.team.init()

    def _make_member(self, name, role="beta", lang="fr", email=None, score=40):
        email = email if email is not None else f"{name}@example.org"
        ref, _ = self.store.add({
            "role": role, "lang": lang, "email": email, "discord": name,
            "languages": "French, English", "skills": "Testing",
            "why": "I want to help test Raye Linux releases thoroughly.",
            "consent_version": "2026-12-16",
        })
        self.store.decide(ref, "approved", "staff:owner", None)
        self.team.accept(self.store.get(ref), "staff:owner")
        with closing(self.team._connect()) as conn, conn:
            conn.execute("UPDATE members SET score = ?, joined_at = ? WHERE discord = ?",
                         (score, self.now - 10 * 86400, name))
            conn.execute("DELETE FROM kit_mail")

    def _queued_keys(self, discord):
        with closing(self.team._connect()) as conn:
            return [r[0] for r in conn.execute(
                "SELECT key FROM kit_mail WHERE discord = ? ORDER BY id", (discord,))]

    def test_change_role_queues_role_and_promotion_emails(self):
        from raye_site import kits as kits_mod, member_mail
        k = kits_mod.Kits(self.team)
        k.init()
        self._make_member("alice", role="beta", lang="fr")
        k.baseline()
        # Adding translator to a beta tester -> kits.sync sends the full translator kit email
        self.assertTrue(self.team.change_role("alice", "translator", True, "staff:owner"))
        self.assertEqual(k.sync("promotion"), 1)
        keys = self._queued_keys("alice")
        self.assertEqual(keys, ["translator:member"])

        # Upgrading beta -> beta-dev (same tester catalog) -> dedicated promotion email
        self.assertTrue(self.team.change_role("alice", "beta-dev", True, "staff:owner"))
        keys = self._queued_keys("alice")
        self.assertTrue(keys[-1].startswith("promoted:beta-dev:"))
        msg2 = member_mail.build(self.team, keys[-1], self.team.member("alice"), "Team <no-reply@rayelinux.com>")
        self.assertIn("promu", msg2["Subject"])
        self.assertIn("Testeur bêta Dev", msg2.get_body(("plain",)).get_content())

        # Promoting to Raye Team (not in kits catalog) -> dedicated promotion email
        self.assertTrue(self.team.change_role("alice", "team", True, "staff:owner"))
        keys = self._queued_keys("alice")
        self.assertTrue(keys[-1].startswith("promoted:team:"))
        msg3 = member_mail.build(self.team, keys[-1], self.team.member("alice"), "Team <no-reply@rayelinux.com>")
        self.assertIn("Raye Team", msg3["Subject"])

        # Promoting to Admin -> kits.sync sends admin-level kit email (no duplicate!)
        self.assertTrue(self.team.change_role("alice", "admin", True, "staff:owner"))
        self.assertEqual(k.sync("promotion"), 1)
        self.assertTrue(self._queued_keys("alice")[-1].endswith(":admin"))

        # Removing a role queues NO email
        before = len(self._queued_keys("alice"))
        self.assertTrue(self.team.change_role("alice", "translator", False, "staff:owner"))
        self.assertEqual(len(self._queued_keys("alice")), before)

    def test_probation_end_level3_unrevoke_and_auto_senior_promotion_emails(self):
        from raye_site import kits as kits_mod, member_mail
        k = kits_mod.Kits(self.team)
        k.init()
        self._make_member("bob", role="moderator", lang="en", score=80)
        k.baseline()
        # Ending probation promotes to full moderator via kits.sync (and auto-senior at score 80!)
        self.assertTrue(self.team.set_flag("bob", "probation", False, "staff:owner"))
        self.assertEqual(k.sync("promotion"), 1)
        keys = self._queued_keys("bob")
        self.assertEqual(keys[-1], "moderator:senior")

        # Level 3 promotion -> dedicated promotion email
        self.assertTrue(self.team.set_flag("bob", "level3", True, "staff:owner"))
        keys = self._queued_keys("bob")
        self.assertTrue(any(key.startswith("promoted:level3:") for key in keys))
        msg_l3 = member_mail.build(self.team, keys[-1], self.team.member("bob"), "Team <no-reply@rayelinux.com>")
        self.assertIn("Level 3", msg_l3["Subject"])

        # Unrevoke with role queues role email even if member previously received kits
        self.assertTrue(self.team.revoke("bob", "staff:owner", note="break"))
        with closing(self.team._connect()) as conn, conn:
            conn.execute("DELETE FROM kit_mail")
        self.assertTrue(self.team.unrevoke("bob", "staff:owner", role="developer"))
        keys = self._queued_keys("bob")
        self.assertEqual(len(keys), 1)
        self.assertTrue(keys[0].startswith("role:developer:"))
        msg_u = member_mail.build(self.team, keys[0], self.team.member("bob"), "Team <no-reply@rayelinux.com>")
        self.assertIn("Developer", msg_u["Subject"])


class PersonalizedRoleTasksTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now = 1_800_000_000.0
        self.store = Store(os.path.join(self.tmp.name, "site.db"))
        self.store.init()
        self.team = Team(self.store, clock=lambda: self.now)
        self.team.init()
        self.tasks = Tasks(self.team)
        self.tasks.init()
        self.props = Proposals(self.team, self.tasks)
        self.props.init()
        self.props.set_auto("all", "owner")

    def _add_applicant_member(self, name, role, languages, skills, why, github=None, extra_roles=()):
        ref, _ = self.store.add({
            "role": role, "lang": "en", "email": f"{name}@example.org", "discord": name,
            "languages": languages, "skills": skills, "why": why,
            "consent_version": "2026-12-16",
        })
        self.store.decide(ref, "approved", "staff:owner", None)
        self.team.accept(self.store.get(ref), "staff:owner")
        for er in extra_roles:
            self.team.change_role(name, er, True, "staff:owner")
        if github:
            with closing(self.team._connect()) as conn, conn:
                conn.execute("UPDATE members SET github = ? WHERE discord = ?", (github, name))

    def test_team_and_admin_skills_and_personalized_application_assignment(self):
        for role in ("developer", "translator", "beta", "public-beta", "beta-dev", "moderator", "team", "admin", "other"):
            self.assertIn(role, tasks_mod.SKILLS)

        self._add_applicant_member(
            "hans_de", "translator", "German, English",
            "KDE and Qt PO localization", "I want to translate Raye Linux apps into German.",
            github="hansde",
        )
        self._add_applicant_member(
            "maria_es", "translator", "Spanish, English",
            "Spanish website and docs translation", "I want to translate Raye Linux into Spanish.",
            github="mariaes",
        )
        self._add_applicant_member(
            "gpu_tester", "beta-dev", "English",
            "NVIDIA RTX 4070 laptop, Steam Deck OLED, journalctl",
            "I want to test Raye 4.0 Dev builds on NVIDIA and Steam Deck.",
        )
        self._add_applicant_member(
            "lead_team", "developer", "French, English",
            "Project coordination and PR reviews", "Helping organize Raye Team releases.",
            github="leadteam", extra_roles=("team", "admin"),
        )

        # Prompt receives full application profiles
        seen_prompt = {}

        def fake_ai(prompt):
            seen_prompt["text"] = prompt
            return json.dumps({"tasks": [
                # Targeted explicitly to gpu_tester
                {"title": "Test Raye 4.0 Dev NVIDIA suspend/resume",
                 "details": "Boot Raye 4.0 Dev on your RTX 4070 laptop and post journalctl logs in #bugs.",
                 "skill": "beta-dev", "points": 5, "size": "S", "access": "none",
                 "kind": "bug", "source": "nvidia-test", "target": "gpu_tester", "confidence": 0.9},
                # No target -> must match German translator from application languages!
                {"title": "Proofread German translations in settings",
                 "details": "Open Raye-Linux/settings po/de/raye-settings.po on branch dev and fix typos.",
                 "skill": "translator", "points": 5, "size": "S", "access": "repo",
                 "kind": "other", "source": "de-l10n", "confidence": 0.9},
                # Admin-specific task
                {"title": "Audit pending team applications and role permissions",
                 "details": "Open /api/staff/panel -> Applications and Team tabs to review pending items.",
                 "skill": "admin", "points": 5, "size": "S", "access": "none",
                 "kind": "other", "source": "admin-audit", "target": "lead_team", "confidence": 0.9},
                # Invalid target (wrong role) -> falls back to eligible Spanish translator
                {"title": "Translate Spanish handbook intro page",
                 "details": "Translate Raye-Linux/handbook es/intro.md on dev branch.",
                 "skill": "translator", "points": 5, "size": "S", "access": "repo",
                 "kind": "other", "source": "es-l10n", "target": "gpu_tester", "confidence": 0.9},
            ]})

        ids = self.props.generate("# Backlog\n- NVIDIA bug\n- L10n updates", fake_ai)
        self.assertEqual(len(ids), 4)
        self.assertIn("AVAILABLE MEMBERS", seen_prompt["text"])
        self.assertIn("German", seen_prompt["text"])
        self.assertIn("RTX 4070", seen_prompt["text"])

        by_src = {self.props.get(pid)["source"]: self.props.get(pid) for pid in ids}
        self.assertEqual(by_src["nvidia-test"]["assignee"], "gpu_tester")
        self.assertEqual(by_src["de-l10n"]["assignee"], "hans_de")
        self.assertEqual(by_src["admin-audit"]["assignee"], "lead_team")
        self.assertEqual(by_src["es-l10n"]["assignee"], "maria_es")

    def test_hourly_bugs_mode_translator_plan_due_days_and_fill_all(self):
        self._add_applicant_member(
            "fr_one", "translator", "French, English",
            "French localization", "Translating Raye Linux to French.", github="frone",
        )
        self._add_applicant_member(
            "fr_two", "translator", "Français, English",
            "French proofreading", "Helping translate Raye apps into French.", github="frtwo",
        )
        self._add_applicant_member(
            "id_solo", "translator", "Indonesian",
            "Indonesian PO files", "Translating Raye Linux to Indonesian.", github="idsolo",
        )
        self._add_applicant_member(
            "dev_a", "developer", "English",
            "Python backend", "Fixing Raye Linux bugs.", github="deva",
        )

        profiles = self.props.member_profiles()
        _, w1, w2, plan = proposals.translator_plan(profiles, self.now)
        self.assertIn("French (2 available translators", plan)
        self.assertIn("SPLIT", plan)
        self.assertIn("Indonesian (SOLO translator: id_solo)", plan)
        self.assertIn(w1, plan)
        self.assertIn(w2, plan)
        # Distinct languages and distinct split parts must NOT be flagged as duplicates
        self.assertFalse(proposals.similar("Dutch Translation: Raye 4.0->5.0",
                                           "Indonesian Translation: Raye 4.0->5.0"))
        self.assertFalse(proposals.similar("Fix Volume Bug Part 1: Backend",
                                           "Fix Volume Bug Part 2: Frontend"))

        calls = []

        def two_pass_ai(prompt):
            calls.append(prompt)
            if len(calls) == 1:
                # Pass 1 returns a stray idea (must be filtered in bugs mode) + 2 tasks
                return json.dumps({"tasks": [
                    {"title": "Monthly splash screen redesign", "details": "Idea only",
                     "skill": "developer", "points": 5, "size": "M", "access": "repo",
                     "kind": "idea", "source": "idea-1", "target": "dev_a", "confidence": 0.9},
                    {"title": "Fix settings crash on launch", "details": "Fix in Raye-Linux/settings dev.",
                     "skill": "developer", "points": 5, "size": "S", "access": "repo",
                     "kind": "bug", "source": "bug-1", "target": "dev_a", "due_days": 7, "confidence": 0.9},
                    {"title": "Translate Raye 4.0 to Indonesian before 5.0",
                     "details": f"Milestone 1 ({w1}): settings/installer. Milestone 2 ({w2}): apps/desktop.",
                     "skill": "translator", "points": 8, "size": "L", "access": "repo",
                     "kind": "other", "source": "id-50", "target": "id_solo", "due_days": 14, "confidence": 0.9},
                ]})
            # Pass 2 covers the 2 remaining French translators with split tasks
            return json.dumps({"tasks": [
                {"title": "French translation Part 1: installer and settings",
                 "details": "Translate Raye-Linux/installer and settings po/fr.",
                 "skill": "translator", "points": 5, "size": "M", "access": "repo",
                 "kind": "other", "source": "fr-p1", "target": "fr_one", "due_days": 10, "confidence": 0.9},
                {"title": "French translation Part 2: apps and desktop",
                 "details": "Translate Raye-Linux/apps and desktop po/fr.",
                 "skill": "translator", "points": 5, "size": "M", "access": "repo",
                 "kind": "other", "source": "fr-p2", "target": "fr_two", "due_days": 10, "confidence": 0.9},
            ]})

        ids = self.props.generate("# Bugs\n- Settings crash", two_pass_ai, mode="bugs", fill_all=True)
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(ids), 4)
        # Idea was filtered out in hourly bugs mode, and every idle member is now covered!
        self.assertEqual(self.props.member_profiles(), [])
        by_src = {self.props.get(pid)["source"]: self.props.get(pid) for pid in ids}
        self.assertNotIn("idea-1", by_src)
        id_task = self.tasks.get(by_src["id-50"]["task_id"])
        self.assertEqual(id_task["due_days"], 14)
        # Verify Rules.sweep honors due_days=14 (not late at 10 days, late at 15 days)
        with closing(self.team._connect()) as conn, conn:
            conn.execute("UPDATE tasks SET state='taken', assignee='id_solo', taken_at=? WHERE id=?",
                         (self.now, id_task["id"]))
        rules = tr.Rules(self.tasks)
        rules.init()
        self.now += 10 * DAY
        self.assertEqual(rules.sweep(), [])
        self.now += 5 * DAY
        self.assertEqual(rules.sweep(), [id_task["id"]])

    def test_owner_excluded_and_overflow_routed_to_claude_inbox(self):
        self._add_applicant_member(
            "techoraye", "developer", "French, English",
            "Owner and maintainer", "Project owner.", github="techoraye",
        )
        # techoraye must never appear in available member_profiles
        self.assertEqual([p["discord"] for p in self.props.member_profiles()], [])
        inbox = os.path.join(self.tmp.name, "claude-inbox.md")
        ai_json = json.dumps({"tasks": [
            {"title": "Fix NVIDIA dkms build failure on 620.73.04",
             "details": "Check kernel headers and DKMS hook.",
             "skill": "developer", "points": 8, "size": "M", "access": "repo",
             "kind": "bug", "source": "nvidia-dkms-620", "confidence": 0.9},
        ]})
        ids = self.props.generate(
            "# Bugs\n- NVIDIA dkms", lambda _: ai_json,
            mode="bugs", skip_owner=True, claude_inbox_path=inbox,
        )
        self.assertEqual(ids, [])
        self.assertEqual(self.props.routed_to_claude, 1)
        self.assertEqual(self.props.list(), [])
        text = open(inbox, encoding="utf-8").read()
        self.assertIn("Fix NVIDIA dkms build failure on 620.73.04", text)
        # Running again does not duplicate the entry in Claude's inbox
        self.props.generate(
            "# Bugs\n- NVIDIA dkms", lambda _: ai_json,
            mode="bugs", skip_owner=True, claude_inbox_path=inbox,
        )
        self.assertEqual(self.props.routed_to_claude, 0)
        self.assertEqual(open(inbox, encoding="utf-8").read().count("nvidia-dkms-620"), 2)


class ModerationActivityAndPresenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now = 1_800_000_000.0
        self.db = os.path.join(self.tmp.name, "site.db")
        self.store = Store(self.db)
        self.store.init()
        self.team = Team(self.store, clock=lambda: self.now)
        self.team.init()

    def _add_member(self, name, uid, role="developer", lang="fr"):
        ref, _ = self.store.add({
            "role": role, "lang": lang, "email": f"{name}@example.org", "discord": name,
            "languages": "French, English", "skills": "Moderation and testing",
            "why": "I want to help moderate and support Raye Linux users.",
            "consent_version": "2026-12-16",
        })
        self.store.decide(ref, "approved", "staff:owner", None)
        self.team.accept(self.store.get(ref), "staff:owner")
        with closing(self.team._connect()) as conn, conn:
            conn.execute("UPDATE members SET discord_id = ?, score = 40 WHERE discord = ?", (uid, name))

    def test_moderator_weighted_daily_discord_activity_scoring(self):
        from raye_site import discord_activity as da
        self._add_member("mod_one", "111", role="moderator")
        self._add_member("dev_one", "222", role="developer")
        da.PAUSE = 0

        class FakeDiscord:
            guild = "999"

            def call(self, method, path, body=None):
                if "author_id=111" in path:
                    return 200, {"total_results": 210}
                if "author_id=222" in path:
                    return 200, {"total_results": 210}
                return 404, None

        given = da.score_yesterday(self.db, FakeDiscord(), clock=lambda: self.now)
        # Moderator gets 3 pts (210 msgs), standard dev gets 1 pt (DAY_MAX=1)
        self.assertEqual(given, 4)
        self.assertEqual(self.team.member("mod_one")["score"], 43)
        self.assertEqual(self.team.member("dev_one")["score"], 41)

    def test_rivenbot_mod_action_ai_review_awards_and_flags(self):
        from raye_site import sanctions
        self._add_member("mod_one", "111", role="moderator")
        sfile = os.path.join(self.tmp.name, "sanctions.json")
        with open(sfile, "w", encoding="utf-8") as f:
            json.dump({"sanctions": [
                {"id": "act-1", "type": "ban", "user": "888", "moderator": "111",
                 "reason": "Scam phishing links across 4 channels", "at": int(self.now - 100)},
                {"id": "act-2", "type": "warn", "user": "889", "moderator": "111",
                 "reason": "No reason provided", "at": int(self.now - 80)},
                {"id": "act-3", "type": "timeout", "user": "890", "moderator": "111",
                 "reason": "lol just testing mute on you", "at": int(self.now - 60)},
            ]}, f)

        posted = []

        class FakeDiscord:
            def call(self, method, path, body=None):
                posted.append((method, path, body))
                return 200, {"id": "1"}

        def fake_ai(act):
            if act["id"] == "act-1":
                return "good", "Justified anti-scam ban"
            if act["id"] == "act-2":
                return "neutral", "No reason given"
            return "flag", "Joke/abusive timeout"

        res = sanctions.review_mod_actions(
            self.db, path=sfile, ai=fake_ai, discord=FakeDiscord(),
            team_channel="555", clock=lambda: self.now,
        )
        self.assertEqual(res, {"reviewed": 3, "points": 2, "flagged": 1})
        self.assertEqual(self.team.member("mod_one")["score"], 42)
        self.assertEqual(len(posted), 1)
        self.assertIn("AI flagged moderation action", posted[0][2]["content"])
        # Running again is idempotent
        res2 = sanctions.review_mod_actions(
            self.db, path=sfile, ai=fake_ai, discord=FakeDiscord(),
            team_channel="555", clock=lambda: self.now,
        )
        self.assertEqual(res2, {"reviewed": 0, "points": 0, "flagged": 0})

    def test_72h_discord_leave_warn_rejoin_and_revoke(self):
        from raye_site import inactivity as ia
        self._add_member("leaver", "301", role="beta", lang="fr")
        self._add_member("returner", "302", role="beta", lang="en")
        self._add_member("stayer", "303", role="beta", lang="en")

        dms = []
        guild_ids = ["303", "901", "902", "903", "904"]

        class FakeDiscord:
            guild = "999"

            def call(self, method, path, body=None):
                if "/members?" in path:
                    return 200, [{"user": {"id": u}} for u in guild_ids]
                return 404, None

            def dm(self, uid, text):
                dms.append((uid, text))
                return True

        # 1. Both leaver & returner are absent -> DM warning with 72h notice
        r1 = ia.check_server_presence(self.db, FakeDiscord(), clock=lambda: self.now, force=True)
        self.assertEqual(r1, {"warned": 2, "rejoined": 0, "revoked": 0})
        self.assertEqual(len(dms), 2)
        self.assertIn("72 heures", dms[0][1])

        # 2. Returner rejoins after 24h; leaver still gone -> returner cleared, leaver not revoked yet
        self.now += 24 * 3600
        guild_ids.append("302")
        r2 = ia.check_server_presence(self.db, FakeDiscord(), clock=lambda: self.now, force=True)
        self.assertEqual(r2, {"warned": 0, "rejoined": 1, "revoked": 0})
        self.assertEqual(self.team.member("returner")["status"], "active")
        self.assertEqual(self.team.member("leaver")["status"], "active")

        # 3. After 73h total away -> leaver automatically revoked + DM sent
        self.now += 50 * 3600
        r3 = ia.check_server_presence(self.db, FakeDiscord(), clock=lambda: self.now, force=True)
        self.assertEqual(r3, {"warned": 0, "rejoined": 0, "revoked": 1})
        self.assertEqual(self.team.member("leaver")["status"], "revoked")
        self.assertEqual(self.team.member("returner")["status"], "active")
        self.assertIn("retirés", dms[-1][1])


if __name__ == "__main__":
    unittest.main()
