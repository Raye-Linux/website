"""Roles, onboarding kits per role and level, the one-time mail to existing
members, and the tasks the local AI proposes."""

import json
import unittest
import unittest.mock

from raye_site import applications as apps
from raye_site import kits
from raye_site import proposals as pr
from raye_site import tasks as tk
from raye_site import team as tm

from helpers import Clock, TempDir, make_config

BACKLOG = """# Backlog
## P1
| Title | Threads (id) | Reporter | What is wrong / asked | In 2.1 todo? | Area | Size |
|---|---|---|---|---|---|---|
| Russian offered only as ru_UA | "languages bug" (1581303140001521807) | ezzyqq | Replace ru_UA with ru | yes | settings | S |
| Volume slider in taskbar window previews | "slider" (1) | x | add slider | yes | desktop | M |
| Reinstall the lab server cache | "lab" (2) | y | cache on the lab server | no | server | M |
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.tmpctx = TempDir()
        self.tmp = self.tmpctx.__enter__()
        self.clock = Clock()
        config = make_config(self.tmp)
        self.store = apps.Store(config.db_path, self.clock)
        self.store.init()
        self.team = tm.Team(self.store, self.clock, ai=lambda a: None)
        self.team.init()
        self.tasks = tk.Tasks(self.team)
        self.tasks.init()
        self.kits = kits.Kits(self.team)
        self.kits.init()

    def tearDown(self):
        self.tmpctx.__exit__(None, None, None)

    def add(self, name, role, lang="en"):
        self.assertTrue(self.team.add_member(name, name.replace(".", "") + "@example.org", role,
                                             "owner", lang))
        return name

    def rows(self, sql, *args):
        with self.store._connect() as conn:
            return [dict(r) for r in conn.execute(sql, args)]


class CatalogTests(Base):
    def test_six_roles_each_defined_in_both_languages(self):
        self.assertEqual(list(kits.CATALOG),
                         ["developer", "contributor", "moderator", "translator", "tester", "other"])
        for key, role in kits.CATALOG.items():
            for lang in ("en", "fr"):
                self.assertGreater(len(role[lang]["definition"]), 60, (key, lang))
                self.assertTrue(role[lang]["name"])

    def test_contributor_is_help_without_code(self):
        text = kits.CATALOG["contributor"]["en"]["definition"].lower()
        for word in ("docs", "testing", "ideas", "newcomers"):
            self.assertIn(word, text)

    def test_existing_site_roles_map_without_changes(self):
        for site, want in (("developer", "developer"), ("translator", "translator"),
                           ("moderator", "moderator"), ("beta", "tester"),
                           ("public-beta", "tester"), ("beta-dev", "tester"),
                           ("other", "contributor")):
            self.assertEqual(kits.catalog_roles({"roles": ["site:" + site], "specialty": None}),
                             [want], site)

    def test_other_with_a_specialty_is_other(self):
        m = {"roles": ["site:other"], "specialty": "designer"}
        self.assertEqual(kits.catalog_roles(m), ["other"])

    def test_specialty_validation(self):
        self.add("art.one", "other")
        for ok in ("designer", "animator", "writer", "events", "support", "Pixel art"):
            self.assertTrue(self.kits.set_profile("art.one", ok, "Draws icons", "owner"), ok)
        self.assertEqual(self.team.member("art.one")["specialty"], "Pixel art")
        self.assertEqual(self.team.member("art.one")["about"], "Draws icons")
        for bad in ("x" * 61, "<b>a</b>"):
            with self.assertRaises(ValueError):
                self.kits.set_profile("art.one", bad, "", "owner")
        with self.assertRaises(ValueError):
            self.kits.set_profile("art.one", "designer", "y" * 301, "owner")

    def test_specialty_only_for_other(self):
        self.add("dev.one", "developer")
        with self.assertRaises(ValueError):
            self.kits.set_profile("dev.one", "designer", "", "owner")
        self.assertTrue(self.kits.set_profile("dev.one", "", "Fixes the updater", "owner"))


class SpecialtyByAiTests(Base):
    def ai(self, **answer):
        return lambda prompt: json.dumps(answer)

    def setUp(self):
        super().setUp()
        self.add("art.one", "other")

    def test_a_sure_ai_sets_the_specialty_and_keeps_its_reason(self):
        out = self.kits.suggest_specialty("art.one", self.ai(
            specialty="designer", confidence=0.9, reason="Links to an icon portfolio."))
        self.assertEqual(out, "designer")
        m = self.team.member("art.one")
        self.assertEqual((m["specialty"], m["specialty_by"]), ("designer", "ai"))
        self.assertIn("icon portfolio", m["specialty_reason"])

    def test_an_unsure_ai_asks_a_human_and_changes_nothing(self):
        out = self.kits.suggest_specialty("art.one", self.ai(
            specialty="writer", confidence=0.4, reason="Maybe."))
        self.assertIsNone(out)
        self.assertIsNone(self.team.member("art.one")["specialty"])
        self.assertEqual(self.kits.needs_specialty(), ["art.one"])

    def test_nonsense_and_unknown_values_are_ignored(self):
        for answer in ({"specialty": "<b>x</b>", "confidence": 0.99, "reason": "r"},
                       {"specialty": "designer", "confidence": "high", "reason": "r"}, {}):
            self.assertIsNone(self.kits.suggest_specialty("art.one", self.ai(**answer)))
        self.assertIsNone(self.kits.suggest_specialty("art.one", lambda p: "not json"))

    def test_the_owner_can_change_it_and_the_ai_does_not_override_him(self):
        self.kits.suggest_specialty("art.one", self.ai(specialty="designer", confidence=0.9,
                                                      reason="icons"))
        self.kits.set_profile("art.one", "animator", "Makes clips", "owner")
        self.assertEqual(self.team.member("art.one")["specialty_by"], "owner")
        self.assertIsNone(self.kits.suggest_specialty("art.one", self.ai(
            specialty="writer", confidence=0.99, reason="x")))
        self.assertEqual(self.team.member("art.one")["specialty"], "animator")

    def test_only_members_with_the_other_role_are_asked(self):
        self.add("dev.one", "developer")
        self.assertIsNone(self.kits.suggest_specialty("dev.one", self.ai(
            specialty="designer", confidence=0.99, reason="x")))
        self.assertNotIn("dev.one", self.kits.needs_specialty())


class LevelAndKitTests(Base):
    def test_levels_follow_probation_senior_admin(self):
        self.add("mod.one", "moderator")
        self.assertEqual(self.kits.level_name("mod.one"), "probation")
        self.team.set_flag("mod.one", "probation", False, "owner")
        self.assertEqual(self.kits.level_name("mod.one"), "member")
        self.add("dev.one", "developer")
        for _ in range(3):
            self.team.add_event("dev.one", 25, "work", "owner")
        self.clock.advance(4 * 86400)
        self.assertEqual(self.kits.level_name("dev.one"), "senior")
        with unittest.mock.patch.object(tm, "CLOSED_ROLES", ()):     # admin is full today
            self.team.change_role("dev.one", "admin", True, "owner")
        self.assertEqual(self.kits.level_name("dev.one"), "admin")

    def test_links_depend_on_the_role_and_the_level(self):
        dev = [u for _, u in kits.kit_links("developer", "member", "en")]
        mod = [u for _, u in kits.kit_links("moderator", "probation", "en")]
        self.assertNotEqual(dev, mod)
        self.assertTrue(any("developer" in u for u in dev))
        self.assertTrue(any("moderator" in u for u in mod))
        self.assertTrue(any("rules" in u for u in dev + mod))
        senior = [u for _, u in kits.kit_links("developer", "senior", "en")]
        self.assertTrue(any("senior" in u for u in senior))
        self.assertFalse(any("senior" in u for u in dev))
        fr = [u for _, u in kits.kit_links("developer", "member", "fr")]
        self.assertTrue(all("/fr/" in u for u in fr if u.startswith(kits.HANDBOOK)))

    def test_every_linked_page_exists_in_the_handbook(self):
        import os
        root = os.environ.get("RAYE_HANDBOOK", os.path.join(
            os.path.dirname(__file__), "..", "..", "..", "handbook"))
        if not os.path.isdir(os.path.join(root, "en")):
            self.skipTest("no handbook next to the website")
        for role in kits.CATALOG:
            for level in kits.LEVELS:
                for lang in ("en", "fr"):
                    for _, url in kits.kit_links(role, level, lang):
                        if url.startswith(kits.HANDBOOK):
                            page = url[len(kits.HANDBOOK):]
                            self.assertTrue(os.path.exists(os.path.join(root, page)), page)

    def test_dm_is_an_embed_with_link_buttons(self):
        msg = kits.dm_message("moderator", "probation", "Ana", "en")
        self.assertEqual(len(msg["embeds"]), 1)
        buttons = msg["components"][0]["components"]
        self.assertTrue(1 <= len(buttons) <= 5)
        for b in buttons:
            self.assertEqual((b["type"], b["style"]), (2, 5))
            self.assertTrue(b["url"].startswith("https://"))

    def test_email_is_from_no_reply_in_the_language_of_the_member(self):
        m = {"discord": "Ana", "email": "ana@example.org", "lang": "fr"}
        msg = kits.email_message("developer", "member", m)
        self.assertIn("no-reply@rayelinux.com", msg["From"])
        self.assertEqual(msg["To"], "ana@example.org")
        self.assertEqual(msg["Content-Language"], "fr")
        body = msg.get_body(("plain",)).get_content()
        self.assertIn("/fr/", body)


class PromotionTests(Base):
    def test_acceptance_sends_one_kit_for_the_role(self):
        self.kits.baseline()
        self.add("dev.one", "developer")
        self.kits.sync("accept")
        notices = self.rows("SELECT value FROM grants WHERE kind='notice' AND value LIKE 'kit:%'")
        self.assertEqual([n["value"] for n in notices], ["kit:developer:member"])
        self.assertEqual(len(self.rows("SELECT * FROM kit_mail")), 1)
        self.kits.sync("accept")
        self.assertEqual(len(self.rows("SELECT * FROM kit_mail")), 1)

    def test_nothing_is_sent_before_the_baseline(self):
        self.add("dev.one", "developer")
        self.assertEqual(self.kits.sync("promotion"), 0)
        self.assertEqual(self.rows("SELECT * FROM kit_mail"), [])

    def test_baseline_keeps_existing_members_quiet_then_a_promotion_sends(self):
        self.add("mod.one", "moderator")
        self.kits.baseline()
        self.assertEqual(self.kits.sync("promotion"), 0)
        self.team.set_flag("mod.one", "probation", False, "owner")
        self.assertEqual(self.kits.sync("promotion"), 1)
        notices = self.rows("SELECT value FROM grants WHERE kind='notice' AND value LIKE 'kit:%'")
        self.assertEqual([n["value"] for n in notices], ["kit:moderator:member"])
        self.assertEqual(self.kits.sync("promotion"), 0)

    def test_a_developer_who_becomes_a_moderator_gets_the_moderator_kit_only(self):
        self.add("dev.one", "developer")
        self.kits.baseline()
        self.team.change_role("dev.one", "moderator", True, "owner")
        self.assertEqual(self.kits.sync("promotion"), 1)
        self.assertEqual([r["value"] for r in self.rows(
            "SELECT value FROM grants WHERE kind='notice' AND value LIKE 'kit:%'")], ["kit:moderator:probation"])
        self.assertEqual([r["key"] for r in self.rows("SELECT key FROM kit_mail")], ["moderator:probation"])
        self.team.set_flag("dev.one", "probation", False, "owner")
        self.assertEqual(self.kits.sync("promotion"), 1)
        self.assertEqual(self.rows("SELECT key FROM kit_mail ORDER BY id")[-1]["key"], "moderator:member")

    def test_probation_is_for_the_moderator_role_only(self):
        self.add("dev.one", "developer")
        self.team.change_role("dev.one", "moderator", True, "owner")
        m = self.team.member("dev.one")
        self.assertEqual(self.kits.role_level(m, "developer"), "member")
        self.assertEqual(self.kits.role_level(m, "moderator"), "probation")

    def test_going_down_a_level_sends_nothing(self):
        self.add("dev.one", "developer")
        with self.store._connect() as conn, conn:
            conn.execute("UPDATE members SET score = 90, joined_at = 0")
        self.kits.baseline()
        self.assertEqual(self.rows("SELECT key FROM kits_sent")[0]["key"], "developer:senior")
        with self.store._connect() as conn, conn:
            conn.execute("UPDATE members SET score = 50")
        self.assertEqual(self.kits.sync("promotion"), 0)

    def test_a_new_role_sends_that_roles_kit(self):
        self.add("dev.one", "developer")
        self.kits.baseline()
        self.team.change_role("dev.one", "translator", True, "owner")
        self.assertEqual(self.kits.sync("promotion"), 1)
        self.assertEqual(self.rows("SELECT key FROM kit_mail")[0]["key"], "translator:member")

    def test_notice_body_for_the_grant_worker(self):
        self.add("dev.one", "developer")
        body = self.kits.notice("kit:developer:member", "dev.one")
        self.assertIn("embeds", body)
        self.assertIsNone(self.kits.notice("kit:developer:member", "nobody"))


class ExistingMembersTests(Base):
    def setUp(self):
        super().setUp()
        self.add("dev.one", "developer")
        self.add("fr.one", "translator", "fr")
        self.add("old.one", "developer")
        self.team.revoke("old.one", "owner", penalty=False)

    def test_dry_run_lists_recipients_and_texts_and_changes_nothing(self):
        out = self.kits.announce_existing(send=False)
        self.assertEqual(sorted(o["discord"] for o in out), ["dev.one", "fr.one"])
        fr = [o for o in out if o["discord"] == "fr.one"][0]
        self.assertIn("no-reply@rayelinux.com", fr["from"])
        self.assertIn("/fr/", fr["text"])
        self.assertEqual(self.rows("SELECT * FROM kit_mail"), [])

    def test_real_send_queues_once_and_only_once(self):
        self.assertEqual(len(self.kits.announce_existing(send=True)), 2)
        self.assertEqual(len(self.rows("SELECT * FROM kit_mail WHERE how = 'announce'")), 2)
        self.assertEqual(self.kits.announce_existing(send=True), [])
        self.assertEqual(self.kits.announce_existing(send=False), [])

    def test_a_member_without_an_address_is_left_out(self):
        with self.store._connect() as conn, conn:
            conn.execute("UPDATE members SET email = NULL WHERE discord = 'dev.one'")
        out = self.kits.announce_existing(send=False)
        self.assertEqual([o["discord"] for o in out], ["fr.one"])


class ProposalTests(Base):
    def setUp(self):
        super().setUp()
        self.add("dev.one", "developer")
        self.add("dev.two", "developer")
        self.add("tr.one", "translator")
        for n in ("dev.one", "dev.two", "tr.one"):
            self.team.set_github(n, "gh" + n.replace(".", ""), "owner")
        self.prop = pr.Proposals(self.team, self.tasks)
        self.prop.init()

    def ai(self, items):
        return lambda prompt: json.dumps(items)

    def item(self, **over):
        base = {"title": "Plain Russian in the language lists", "details": "Use ru, not ru_UA.",
                "skill": "developer", "points": 5, "size": "S", "access": "repo",
                "source": "ru-ua", "confidence": 0.9}
        base.update(over)
        return base

    def test_backlog_is_parsed_into_items(self):
        items = pr.parse_backlog(BACKLOG)
        self.assertEqual([i["title"] for i in items],
                         ["Russian offered only as ru_UA", "Volume slider in taskbar window previews",
                          "Reinstall the lab server cache"])

    def test_the_ai_answer_becomes_pending_proposals(self):
        ids = self.prop.generate(BACKLOG, self.ai([self.item()]))
        self.assertEqual(len(ids), 1)
        p = self.prop.get(ids[0])
        self.assertEqual((p["state"], p["skill"], p["access"]), ("proposed", "developer", "repo"))
        self.assertIn(p["assignee"], ("dev.one", "dev.two"))

    def test_bad_ai_answers_are_ignored(self):
        for raw in ("not json", "[]", json.dumps([{"title": "x"}]),
                    json.dumps([self.item(skill="pilot")]), json.dumps([self.item(points=999)])):
            self.assertEqual(self.prop.generate(BACKLOG, lambda p, r=raw: r), [], raw)

    def test_reserved_ideas_are_never_proposed_before_the_deadline(self):
        self.clock.now = pr.RESERVED_UNTIL - 1000
        for title in ("Volume slider in taskbar window previews", "Equalizer and volume boost",
                      "More file types in New on right-click"):
            ids = self.prop.generate(BACKLOG, self.ai([self.item(title=title, source="r")]))
            self.assertEqual(ids, [], title)

    def test_reserved_ideas_open_again_after_the_deadline(self):
        self.clock.now = pr.RESERVED_UNTIL + 10
        ids = self.prop.generate(BACKLOG, self.ai([self.item(
            title="Volume slider in taskbar window previews")]))
        self.assertEqual(len(ids), 1)

    def test_never_proposed_twice_or_when_already_a_task_or_in_a_pr(self):
        self.assertEqual(len(self.prop.generate(BACKLOG, self.ai([self.item()]))), 1)
        self.assertEqual(self.prop.generate(BACKLOG, self.ai([self.item()])), [])
        self.tasks.create("Fix the update screen", "d", "developer", 5, "owner")
        self.assertEqual(self.prop.generate(BACKLOG, self.ai([self.item(
            title="Fix the update screen!", source="u")])), [])
        self.assertEqual(self.prop.generate(BACKLOG, self.ai([self.item(
            title="Add dark mode to Store", source="d")]),
            open_prs=["Add dark mode to the Store"]), [])

    def test_rejected_proposals_are_not_proposed_again(self):
        pid = self.prop.generate(BACKLOG, self.ai([self.item()]))[0]
        self.prop.reject(pid, "owner")
        self.assertEqual(self.prop.generate(BACKLOG, self.ai([self.item()])), [])

    def test_lab_server_work_goes_to_the_owner(self):
        pid = self.prop.generate(BACKLOG, self.ai([self.item(
            access="lab", title="Rebuild the lab apt cache", source="lab")]))[0]
        self.assertEqual(self.prop.get(pid)["assignee"], "owner")

    def test_lab_work_never_goes_to_a_member_without_level3(self):
        self.team.set_flag("dev.two", "level3", True, "owner")
        pid = self.prop.generate(BACKLOG, self.ai([self.item(
            access="lab", title="Rebuild the lab apt cache", source="lab")]))[0]
        self.assertIn(self.prop.get(pid)["assignee"], ("owner", "dev.two"))

    def test_repo_work_needs_a_github_account_and_the_right_role(self):
        with self.store._connect() as conn, conn:
            conn.execute("UPDATE members SET github = NULL WHERE discord IN ('dev.one','dev.two')")
        pid = self.prop.generate(BACKLOG, self.ai([self.item()]))[0]
        self.assertEqual(self.prop.get(pid)["assignee"], "owner")
        pid = self.prop.generate(BACKLOG, self.ai([self.item(
            title="Translate Settings to French", skill="translator", source="t")]))[0]
        self.assertEqual(self.prop.get(pid)["assignee"], "tr.one")

    def test_one_task_at_a_time_per_member(self):
        tid = self.tasks.create("Busy work", "d", "developer", 5, "owner")
        self.tasks.offer(tid, "owner")
        with self.store._connect() as conn:
            raw = conn.execute("SELECT secret FROM task_offers WHERE discord = 'dev.one'"
                               ).fetchone()[0]
        self.assertEqual(self.tasks.answer(raw, True)[0], "accepted")
        pid = self.prop.generate(BACKLOG, self.ai([self.item()]))[0]
        self.assertEqual(self.prop.get(pid)["assignee"], "dev.two")
        pid2 = self.prop.generate(BACKLOG, self.ai([self.item(
            title="Another developer job", source="b")]))[0]
        self.assertNotEqual(self.prop.get(pid2)["assignee"], "dev.one")
        self.assertNotEqual(self.prop.get(pid2)["assignee"], self.prop.get(pid)["assignee"])

    def test_the_owner_gets_a_weekly_minimum(self):
        titles = ["Cache headers for the site", "Back up the database nightly",
                  "Monitor the TLS certificates"]
        ids = [self.prop.generate(BACKLOG, self.ai([self.item(
            title=t, source="w%d" % i, access="repo", kind="website")]))[0]
            for i, t in enumerate(titles[:pr.OWNER_WEEKLY_MIN])]
        self.assertIn("owner", [self.prop.get(i)["assignee"] for i in ids])

    def test_accept_creates_the_task_and_offers_only_the_assignee(self):
        pid = self.prop.generate(BACKLOG, self.ai([self.item()]))[0]
        who = self.prop.get(pid)["assignee"]
        tid = self.prop.accept(pid, "owner")
        self.assertEqual(self.tasks.get(tid)["title"], "Plain Russian in the language lists")
        self.assertEqual([o["discord"] for o in self.tasks.offers(tid)], [who])
        self.assertEqual(self.prop.get(pid)["state"], "accepted")
        self.assertIsNone(self.prop.accept(pid, "owner"))

    def test_accept_for_the_owner_takes_the_task_without_an_offer(self):
        pid = self.prop.generate(BACKLOG, self.ai([self.item(access="lab", source="l")]))[0]
        tid = self.prop.accept(pid, "owner")
        self.assertEqual((self.tasks.get(tid)["state"], self.tasks.get(tid)["assignee"]),
                         ("taken", "owner"))
        self.assertEqual(self.tasks.offers(tid), [])

    def test_edit_before_accepting(self):
        pid = self.prop.generate(BACKLOG, self.ai([self.item()]))[0]
        self.prop.edit(pid, {"title": "Russian: use ru everywhere", "points": 7}, "owner")
        tid = self.prop.accept(pid, "owner")
        self.assertEqual((self.tasks.get(tid)["title"], self.tasks.get(tid)["points"]),
                         ("Russian: use ru everywhere", 7))

    def test_default_is_approval_required_and_auto_accept_is_opt_in(self):
        pid = self.prop.generate(BACKLOG, self.ai([self.item()]))[0]
        self.assertEqual(self.prop.get(pid)["state"], "proposed")
        self.prop.set_auto("small", "owner")
        pid = self.prop.generate(BACKLOG, self.ai([self.item(
            title="Another small job", source="s2", confidence=0.95)]))[0]
        p = self.prop.get(pid)
        self.assertEqual(p["state"], "accepted")
        self.assertEqual(p["decided_by"], "auto")
        self.assertTrue(p["task_id"])

    def test_auto_accept_skips_big_unsure_or_owner_tasks(self):
        self.prop.set_auto("small", "owner")
        big = self.prop.generate(BACKLOG, self.ai([self.item(size="L", source="b1")]))[0]
        unsure = self.prop.generate(BACKLOG, self.ai([self.item(
            title="Unsure job here", source="b2", confidence=0.4)]))[0]
        lab = self.prop.generate(BACKLOG, self.ai([self.item(
            title="Lab job here", source="b3", access="lab")]))[0]
        for pid in (big, unsure, lab):
            self.assertEqual(self.prop.get(pid)["state"], "proposed", pid)

    def test_auto_decisions_can_be_undone(self):
        self.prop.set_auto("medium", "owner")
        pid = self.prop.generate(BACKLOG, self.ai([self.item()]))[0]
        tid = self.prop.get(pid)["task_id"]
        self.assertTrue(self.prop.undo(pid, "owner"))
        self.assertEqual(self.tasks.get(tid)["state"], "closed")
        self.assertEqual(self.prop.get(pid)["state"], "rejected")


class PanelRouteTests(unittest.TestCase):
    """The panel routes: role card, proposals, auto-accept."""

    def setUp(self):
        import os
        import threading
        from raye_site import server as srv
        from raye_site.store import Store
        from test_staff import TOKEN
        self.tmpctx = TempDir()
        tmp = self.tmpctx.__enter__()
        tok = os.path.join(tmp, "staff-token")
        open(tok, "w").write(TOKEN + "\n")
        self.clock = Clock()
        config = make_config(tmp, staff_token_paths=(tok,))
        store = Store(config.db_path, clock=self.clock)
        store.init()

        class W:
            def wake(self):
                pass
        self.httpd = srv.make_server(config, store, W(), clock=self.clock)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.app = self.httpd.app
        self.app.team.add_member("art.one", "art@example.org", "other", "owner")
        self.app.team.add_member("dev.one", "dev@example.org", "developer", "owner")
        self.app.team.set_github("dev.one", "devone", "owner")

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmpctx.__exit__(None, None, None)

    def call(self, method, path, body=None):
        from test_staff import NAME, TOKEN
        import http.client
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Authorization": "Bearer " + TOKEN, "X-Staff-Name": NAME,
                   "X-Real-IP": "198.51.100.9"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        conn.request(method, "/api/staff/" + path, body=json.dumps(body) if body is not None
                     else None, headers=headers)
        r = conn.getresponse()
        data = json.loads(r.read())
        conn.close()
        return r.status, data

    def test_role_card_shows_in_the_member_and_is_editable(self):
        status, j = self.call("POST", "members/art.one/profile",
                              {"specialty": "designer", "about": "Draws icons"})
        self.assertEqual(status, 200)
        self.assertEqual(j["member"]["catalog"], ["Other (Designer)"])
        status, j = self.call("GET", "members/art.one")
        self.assertEqual((j["member"]["specialty"], j["member"]["about"]),
                         ("designer", "Draws icons"))
        status, j = self.call("POST", "members/dev.one/profile", {"specialty": "designer"})
        self.assertEqual(status, 400)

    def test_proposals_list_accept_reject_and_auto(self):
        prop = self.app.proposals
        ids = prop.generate("x", lambda p: json.dumps({"tasks": [
            {"title": "Fix the clock widget", "details": "d", "skill": "developer", "points": 5,
             "size": "M", "access": "repo", "source": "s", "confidence": 0.9}]}))
        status, j = self.call("GET", "proposals")
        self.assertEqual([p["id"] for p in j["proposals"]], ids)
        self.assertEqual(j["auto"], "off")
        status, j = self.call("POST", "proposals/%d/accept" % ids[0], {})
        self.assertEqual(status, 200)
        self.assertEqual(self.call("POST", "proposals/%d/accept" % ids[0], {})[0], 409)
        self.assertEqual(self.call("POST", "proposals/auto", {"mode": "medium"})[1]["auto"],
                         "medium")
        self.assertEqual(self.call("POST", "proposals/auto", {"mode": "huge"})[0], 400)


class VerificationRouteTests(PanelRouteTests):
    def test_the_verification_section_runs_and_never_declines(self):
        from raye_site import applications as apps
        store = self.app.verifier.store
        ref, _ = store.add({"role": "developer", "lang": "en", "email": "z@mailinator.com",
                            "discord": "zed.dev", "languages": "", "skills": "",
                            "why": "I like code and want to help out here.", "github": "zed",
                            "links": "", "verify_consent": True})
        status, j = self.call("GET", "applications/%s/verification" % ref)
        self.assertEqual((status, j["verification"]["checks"]), (200, []))
        self.app.verifier.run(ref, fetch=lambda u: (404, ""), api=lambda p: None)
        status, j = self.call("GET", "applications/%s/verification" % ref)
        self.assertEqual(j["verification"]["summary"]["verdict"], "review")
        self.assertEqual(store.get(ref)["status"], "pending")
        status, j = self.call("POST", "applications/%s/challenge" % ref, {})
        self.assertEqual(status, 200)
        self.assertEqual(j["verification"]["challenge"]["state"], "pending")
        self.assertEqual(self.call("POST", "applications/%s/verify" % ("0" * 16), {})[0], 404)


class PushRouteTests(PanelRouteTests):
    def test_staff_can_turn_notifications_on_and_off(self):
        status, j = self.call("GET", "push/key")
        self.assertEqual(status, 200)
        self.assertGreater(len(j["key"]), 80)
        ep = "https://fcm.googleapis.com/fcm/send/xyz"
        self.assertEqual(self.call("POST", "push/subscribe", {"endpoint": ep})[0], 200)
        self.assertEqual(self.app.notifier.subscriptions(), [ep])
        self.assertEqual(self.call("POST", "push/subscribe", {"endpoint": "https://evil.example/x"})[0], 400)
        self.assertEqual(self.call("POST", "push/unsubscribe", {"endpoint": ep})[0], 200)
        self.assertEqual(self.app.notifier.subscriptions(), [])


if __name__ == "__main__":
    unittest.main()


class TaskReadingTests(unittest.TestCase):
    LONG = "Step one of the job. " * 80

    def offer(self):
        return {"title": "A long task", "details": self.LONG, "points": 5, "skill": "developer",
                "link": "https://www.rayelinux.com/api/team/task?t=x"}

    def test_the_page_shows_everything_and_locks_accept_until_read(self):
        from raye_site import pages
        html = pages.render_task("offered", {"title": "A long task", "details": self.LONG + "\nLast line.",
                                             "points": 5}, "en", "tok")
        self.assertIn("Last line.", html)
        self.assertIn('id="task-end"', html)
        self.assertEqual(html.count("task-read.js"), 1)
        self.assertIn('data-read-seconds="30"', html)
