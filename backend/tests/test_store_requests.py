"""Tests for Wine & Linux Store Discord request verification, strict AI review,
promotion emails, and translator task instruction sanitization."""

import json
import unittest
from contextlib import closing

from helpers import Clock, TempDir, make_config
from raye_site import app_moderation, applications, backlog_sync, grants, member_mail, proposals, store_requests, task_proof, tasks, team, voluntary_prs


class StoreRequestsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(TempDir())
        self.clock = Clock()
        self.cfg = make_config(self.tmp)
        self.ai_answer = None
        self.sr = store_requests.StoreRequests(
            self.cfg.db_path, self.clock, ai=lambda prompt: self.ai_answer
        )
        self.sr.init()

    def test_store_parser_accepts_structured_format(self):
        body = (
            "name: immer\n"
            "url: https://github.com/arximboldi/immer/archive/refs/tags/v0.9.1.tar.gz\n"
            "version: 0.9.1\n"
            "license: BSD-2-Clause\n"
            "source: tarball\n"
        )
        fields, missing, err = store_requests.parse_store_fields("immer", body)
        self.assertIsNone(err)
        self.assertEqual(missing, [])
        self.assertEqual(fields["name"], "immer")
        self.assertEqual(fields["version"], "0.9.1")
        self.assertEqual(fields["license"], "BSD-2-Clause")
        self.assertEqual(fields["source"], "tarball")

    def test_store_parser_requires_all_fields_and_blocks_exe(self):
        _, missing, err = store_requests.parse_store_fields("MyApp", "name: MyApp\nversion: 1.0")
        self.assertEqual(err, "missing_fields")
        self.assertEqual(missing, ["url", "license", "source"])

        body = (
            "name: WinTool\n"
            "url: https://example.com/wintool-1.0.exe\n"
            "version: 1.0\n"
            "license: MIT\n"
            "source: binary\n"
        )
        _, _, err = store_requests.parse_store_fields("WinTool", body)
        self.assertEqual(err, "windows_binary")

    def test_wine_rejects_native_linux_app_with_existing_repo(self):
        self.ai_answer = {
            "verdict": "has_linux_native",
            "app_name": "VLC",
            "version": "3.0.21",
            "existing_url": "https://flathub.org/apps/org.videolan.VLC",
            "reason_en": "VLC already has a native Linux version on Flathub and APT.",
            "reason_fr": "VLC existe déjà nativement sur Linux sur Flathub et APT.",
        }
        orig_cat = store_requests.load_store_catalogs
        orig_fh = store_requests.search_flathub
        orig_url = store_requests._url_reachable
        store_requests.load_store_catalogs = lambda *a, **k: {"windows": [], "extras": [], "alternatives": []}
        store_requests.search_flathub = lambda *a, **k: []
        store_requests._url_reachable = lambda *a, **k: (True, "HTTP 200")
        try:
            res = self.sr.evaluate({
                "kind": "wine", "channel_id": "1", "thread_id": "101", "message_id": "201",
                "author_id": "301", "author_name": "alice", "title": "VLC Media Player",
                "content": "name: VLC\nversion: 3.0.21\nurl: https://www.videolan.org/vlc/",
            })
        finally:
            store_requests.load_store_catalogs = orig_cat
            store_requests.search_flathub = orig_fh
            store_requests._url_reachable = orig_url
        self.assertEqual(res["status"], "rejected")
        self.assertEqual(res["tag"], "Rejected")
        self.assertIn("flathub.org/apps/org.videolan.VLC", res["embed"]["description"])

    def test_wine_accepts_windows_only_and_worker_updates_to_added(self):
        self.ai_answer = {
            "verdict": "accepted",
            "app_name": "Rufus-TestApp",
            "version": "4.5",
            "installer_url": "https://example.com/testapp-4.5.exe",
            "homepage": "https://example.com",
            "developer": "Example",
            "license": "GPL-3.0-only",
            "reason_en": "Windows-only utility verified and queued for automated Wine packaging.",
            "reason_fr": "Utilitaire Windows uniquement vérifié et mis en file pour test et ajout auto.",
        }
        orig_cat = store_requests.load_store_catalogs
        orig_fh = store_requests.search_flathub
        orig_url = store_requests._url_reachable
        store_requests.load_store_catalogs = lambda *a, **k: {"windows": [], "extras": [], "alternatives": []}
        store_requests.search_flathub = lambda *a, **k: []
        store_requests._url_reachable = lambda *a, **k: (True, "HTTP 200")
        try:
            res = self.sr.evaluate({
                "kind": "wine", "channel_id": "1", "thread_id": "102", "message_id": "202",
                "author_id": "302", "author_name": "bob", "title": "Rufus-TestApp 4.5",
                "content": "https://example.com/testapp-4.5.exe",
            })
        finally:
            store_requests.load_store_catalogs = orig_cat
            store_requests.search_flathub = orig_fh
            store_requests._url_reachable = orig_url

        self.assertEqual(res["status"], "queued")
        self.assertEqual(res["tag"], "In Progress")
        pending = self.sr.pending_for_worker()
        self.assertEqual(len(pending), 1)
        rid = pending[0]["id"]

        self.sr.worker_update(rid, "added", note_en="Tested and added to Raye Store!",
                              note_fr="Testé et ajouté au Raye Store !", version="4.5")
        notifs = self.sr.pending_notifications()
        self.assertEqual(len(notifs), 1)
        emb = store_requests.notification_embed(notifs[0])
        self.assertEqual(emb["tag"], "Added to Store")
        self.assertIn("Added to Raye Store", emb["embed"]["title"])
        self.sr.ack_notification(rid)
        self.assertEqual(self.sr.pending_notifications(), [])

    def test_os_distro_and_ai_outage_and_missing_url_never_queue(self):
        orig_cat = store_requests.load_store_catalogs
        orig_fh = store_requests.search_flathub
        store_requests.load_store_catalogs = lambda *a, **k: {"windows": [], "extras": [], "alternatives": []}
        store_requests.search_flathub = lambda *a, **k: []
        try:
            # 1. Kali Linux (an OS, not an app) is immediately rejected even if AI is offline
            self.ai_answer = None
            r1 = self.sr.evaluate({
                "kind": "wine", "channel_id": "1", "thread_id": "110", "message_id": "210",
                "author_id": "310", "author_name": "nave", "title": "kali linux",
                "content": "add kali linux",
            })
            self.assertEqual(r1["status"], "rejected")
            self.assertEqual(self.sr.pending_for_worker(), [])

            # 2. Wine post missing version/url asks for template before calling AI
            r2 = self.sr.evaluate({
                "kind": "wine", "channel_id": "1", "thread_id": "111", "message_id": "211",
                "author_id": "311", "author_name": "bob", "title": "SomeRealTool",
                "content": "please add SomeRealTool",
            })
            self.assertEqual(r2["status"], "needs_info")
            self.assertIn("version:", r2["embed"]["description"])
            self.assertEqual(self.sr.pending_for_worker(), [])

            # 3. Troll/meme & untrusted file host (mediafire) are immediately rejected
            r3 = self.sr.evaluate({
                "kind": "wine", "channel_id": "1", "thread_id": "112", "message_id": "212",
                "author_id": "312", "author_name": "bob2", "title": "SomeTool 1.0",
                "content": "https://www.mediafire.com/file/abc/tool.exe",
            })
            self.assertEqual(r3["status"], "rejected")
            r3b = self.sr.evaluate({
                "kind": "wine", "channel_id": "1", "thread_id": "112b", "message_id": "212b",
                "author_id": "312b", "author_name": "troll", "title": "skibidi bonzibuddy",
                "content": "name: bonzibuddy\nversion: 1.0\nurl: https://example.com/b.exe",
            })
            self.assertEqual(r3b["status"], "rejected")

            # 4. If AI is unreachable even with version+url, NEVER fail-open to queued!
            orig_url = store_requests._url_reachable
            store_requests._url_reachable = lambda *a, **k: (True, "HTTP 200")
            try:
                self.ai_answer = None
                r4 = self.sr.evaluate({
                    "kind": "wine", "channel_id": "1", "thread_id": "113", "message_id": "213",
                    "author_id": "313", "author_name": "carol", "title": "SomeRealTool",
                    "content": "name: SomeRealTool\nversion: 1.0\nurl: https://example.com/tool-1.0.exe",
                })
                self.assertEqual(r4["status"], "needs_info")
                self.assertEqual(self.sr.pending_for_worker(), [])
            finally:
                store_requests._url_reachable = orig_url
        finally:
            store_requests.load_store_catalogs = orig_cat
            store_requests.search_flathub = orig_fh


class StrictReviewAndMailTests(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(TempDir())
        self.clock = Clock()
        self.cfg = make_config(self.tmp)
        self.store = applications.Store(self.cfg.db_path, self.clock)
        self.store.init()
        self.team = team.Team(self.store, self.clock, ai=lambda a: None)
        self.team.init()
        self.tasks = tasks.Tasks(self.team)
        self.tasks.init()

    def test_gibberish_application_is_blocked_strictly(self):
        verdict, why = app_moderation.precheck({
            "discord": "user1", "github": "", "languages": "en",
            "skills": "aaaaaaaaaa", "why": "idk lol test", "links": "",
        })
        self.assertEqual(verdict, "block")
        self.assertTrue(why)

    def test_translator_sanitizer_fixes_fake_repo_hallucination(self):
        bad = "1) Fork the Raye Linux translation repository on GitHub.\n2) Open translations/nl/."
        cleaned = proposals._sanitize_details("translator", bad)
        self.assertNotIn("Raye Linux translation repository", cleaned)
        self.assertNotIn("translations/nl/", cleaned)
        self.assertIn("https://github.com/Raye-Linux/installer", cleaned)
        self.assertIn("create `po/<lang>/`", cleaned)

    def test_senior_and_probation_graduation_queue_promotion_emails(self):
        self.team.add_member("mod_one", "mod1@example.org", "moderator", "owner")
        self.team.set_flag("mod_one", "probation", False, "auto:probation-passed")
        with closing(self.team._connect()) as conn:
            keys = [r[0] for r in conn.execute("SELECT key FROM kit_mail WHERE discord = 'mod_one'")]
        self.assertTrue(any(k.startswith("promoted:moderator_full:") for k in keys), keys)

        # Promote to senior_moderator when score >= 70 and 3+ days
        self.clock.advance(4 * 86400)
        with closing(self.team._connect()) as conn:
            with conn:
                conn.execute("UPDATE members SET score = 75 WHERE discord = 'mod_one'")
            self.team.reconcile_senior_roles(conn, {"senior_moderator": "999"})
            keys = [r[0] for r in conn.execute("SELECT key FROM kit_mail WHERE discord = 'mod_one'")]
        self.assertTrue(any(k.startswith("promoted:senior_moderator:") for k in keys), keys)

    def test_verified_not_done_pr_proof_auto_rejects(self):
        ev = {"kind": "github-pull", "checked": True, "fake": False, "match": False,
              "doubt": False, "pr_open": True, "author_match": True, "org_match": True}
        self.assertEqual(task_proof.decide(("not_done", 0.92, "PR is empty"), ev), "reject")

    def test_task_email_includes_clear_steps(self):
        self.team.add_member("trans_one", "t1@example.org", "translator", "owner", lang="fr")
        tid = self.tasks.create("Traduction FR", "Traduire po/fr/ dans Raye-Linux/settings", "translator", 10, "owner")
        self.tasks.offer(tid, "owner", only=["trans_one"])
        with closing(self.team._connect()) as conn:
            key = conn.execute("SELECT key FROM kit_mail WHERE discord = 'trans_one' AND key LIKE 'task:%'").fetchone()[0]
        msg = member_mail.build(self.team, key, self.team.member("trans_one"), "no-reply@rayelinux.com")
        body = msg.get_body(("plain",)).get_content()
        self.assertIn("Comment ça fonctionne", body)
        self.assertIn("po/<lang>/", body)
        self.assertIn("Lio", body)


class ThreadCompletionAndVoluntaryPRTests(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(TempDir())
        self.clock = Clock()
        self.cfg = make_config(self.tmp)
        self.store = applications.Store(self.cfg.db_path, self.clock)
        self.store.init()
        self.team = team.Team(self.store, self.clock, ai=lambda a: None)
        self.team.init()
        self.tasks = tasks.Tasks(self.team)
        self.tasks.init()
        self.props = proposals.Proposals(self.team, self.tasks)
        self.props.init()
        self.proofs = task_proof.Proofs(self.tasks, ai=lambda *a: None)
        self.proofs.init()
        self.team.add_member("dev_alex", "alex@example.org", "developer", "owner", lang="fr")
        with closing(self.team._connect()) as conn, conn:
            conn.execute("UPDATE members SET github = 'alex-gh', score = 40 WHERE discord = 'dev_alex'")

    def test_completed_bug_task_messages_member_in_original_discord_thread(self):
        backlog = backlog_sync.build_backlog(
            bugs=[{"id": "1587000000000000001", "owner_id": "1404000000000000099",
                   "title": "Wi-Fi icon disappears after sleep", "excerpt": "Happens after resume"}]
        )
        tmap = proposals.extract_backlog_threads(backlog)
        tid, author = proposals.match_backlog_thread(
            {"title": "Fix Wi-Fi icon disappears after sleep", "kind": "bug", "source": "bug-wifi"}, tmap
        )
        self.assertEqual(tid, "1587000000000000001")
        self.assertEqual(author, "1404000000000000099")

        task_id = self.tasks.create(
            "Fix Wi-Fi icon disappears after sleep", "Fix panel icon", "developer", 5, "owner",
            kind="bug", source_thread_id=tid, source_author_id=author,
        )
        self.tasks.offer(task_id, "owner", only=["dev_alex"])
        with closing(self.team._connect()) as conn:
            offer_id = conn.execute("SELECT id FROM task_offers WHERE task_id = ?", (task_id,)).fetchone()[0]
        self.tasks.answer_offer(offer_id, "dev_alex", True)
        self.assertTrue(self.tasks.set_state(task_id, "done", "ai"))

        posted = []
        class FakeDiscord:
            def call(self, method, path, body=None):
                posted.append((method, path, body))
                return 200, {"id": "999"}

        with closing(self.team._connect()) as conn:
            ok, err = grants._notify_thread_done(conn, self.cfg.db_path, f"thread-done:{task_id}", FakeDiscord())
        self.assertTrue(ok, err)
        self.assertEqual(posted[0][0], "POST")
        self.assertEqual(posted[0][1], "/channels/1587000000000000001/messages")
        self.assertIn("<@1404000000000000099>", posted[0][2]["content"])
        self.assertIn("Fix Wi-Fi icon disappears after sleep", posted[0][2]["content"])

    def test_voluntary_pr_sends_email_and_awards_points_after_form_and_merge(self):
        ai_out = {"verdict": "done", "confidence": 0.94, "points": 6, "reason": "Clean bugfix matching diff"}
        ev_open = {"kind": "github-pull", "checked": True, "fake": False, "match": False,
                   "doubt": False, "pr_open": True, "author_match": True, "org_match": True,
                   "note": "open PR by alex-gh"}
        vol = voluntary_prs.VoluntaryPRs(
            self.team, ai=lambda prompt: ai_out, fetch=lambda link, m: ev_open,
        )
        vol.init()

        # 1. Register untasked open PR -> queues email
        reg = vol.register_pr("alex-gh", "settings", 42, "Fix dark mode flicker", "open")
        self.assertTrue(reg["registered"])
        vid = reg["id"]
        row = vol.get(vid)
        raw_token = row["secret"]
        self.assertTrue(raw_token)

        with closing(self.team._connect()) as conn:
            key = conn.execute("SELECT key FROM kit_mail WHERE discord = 'dev_alex' AND key LIKE 'voluntary:%'").fetchone()[0]
        msg = member_mail.build(self.team, key, self.team.member("dev_alex"), "no-reply@rayelinux.com")
        body = msg.get_body(("plain",)).get_content()
        self.assertIn("settings#42", body)
        self.assertIn("/api/team/voluntary?t=", body)

        # 2. Submit voluntary proof form -> Lio verifies open PR -> status 'accepting'
        sub = vol.submit(
            raw_token,
            "The settings panel flickered when toggling dark mode on Wayland.",
            "Updated QML theme transition and verified on KDE Plasma 6 with zero flicker.",
        )
        self.assertEqual(sub["status"], "accepting")
        self.assertEqual(sub["points"], 6)
        self.assertEqual(self.team.member("dev_alex")["score"], 40)

        # 3. Once merged on GitHub, VM 114 reports merged -> points awarded automatically!
        done = vol.register_pr("alex-gh", "settings", 42, "Fix dark mode flicker", "merged")
        self.assertEqual(done["status"], "approved")
        self.assertEqual(self.team.member("dev_alex")["score"], 46)

        # 4. A PR that already belongs to a task in task_proofs is NEVER emailed as voluntary
        with closing(self.team._connect()) as conn, conn:
            conn.execute(
                "INSERT INTO task_proofs (task_id, discord, link, text, at) VALUES (1, 'dev_alex',"
                " 'https://github.com/Raye-Linux/store/pull/99', 'Done task work', ?)", (self.clock(),)
            )
        skip = vol.register_pr("alex-gh", "store", 99, "Task PR", "open")
        self.assertFalse(skip["registered"])
        self.assertEqual(skip["reason"], "has_task")

    def test_verify_and_enrich_fixes_wrong_discord_thread_and_adds_exact_github_repo(self):
        backlog = backlog_sync.build_backlog(
            bugs=[
                {"id": "1583573467452674099", "owner_id": "111", "title": "NVIDIA DRIVERS BUG",
                 "excerpt": "620.73.04 drivers for RTX mobile error"},
                {"id": "1583397658389774367", "owner_id": "222", "title": "File Explorer Tab Bug",
                 "excerpt": "closing a new tab on explorer won't disappear"},
            ]
        )
        tmap = proposals.extract_backlog_threads(backlog)
        # Reproduce exact Speedypatt bug: NVIDIA RTX 3050 task mistakenly citing File Explorer Tab Bug thread!
        item = {
            "title": "Test GPU/Driver Stability (RTX 3050)",
            "details": "On your RTX 3050 setup, test for NVIDIA driver crashes similar to thread #1583397658389774367.",
            "skill": "beta",
            "kind": "bug",
            "source_thread_id": "1583397658389774367",
        }
        proposals.verify_and_enrich_task(item, tmap)
        self.assertNotIn("1583397658389774367", item["details"])
        self.assertIn("1583573467452674099", item["details"])
        self.assertIn("NVIDIA DRIVERS BUG", item["details"])
        self.assertEqual(item["source_thread_id"], "1583573467452674099")
        self.assertIn("https://github.com/Raye-Linux/kernel", item["details"])
        self.assertIn("1573126549408845824", item["details"])  # #beta-testers

        # Developer task mentioning vague "shell repo" gets exact Raye-Linux/theme URL
        dev_item = {
            "title": "Fix notification menu clipping in the tray",
            "details": "Locate the notification panel code in the shell repo and fix clipping.",
            "skill": "developer",
            "kind": "bug",
            "source_thread_id": "",
        }
        proposals.verify_and_enrich_task(dev_item, tmap)
        self.assertIn("https://github.com/Raye-Linux/theme", dev_item["details"])
        self.assertNotIn("in the shell repo", dev_item["details"])

