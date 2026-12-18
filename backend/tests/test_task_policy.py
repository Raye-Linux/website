"""Proposed and assigned tasks: deadlines, penalties, one daily reminder per member,
the DM message link, "accept all like this" and the translators' tasks."""

import json

from raye_site import task_rules as tr
from raye_site import tasks as tk

from test_team_org import Base

DAY = 86400
HOUR = 3600


class Chat:
    def __init__(self):
        self.posts = []

    def call(self, method, path, body=None):
        self.posts.append((path, body["content"]))
        return 200, {}


class Policy(Base):
    def setUp(self):
        super().setUp()
        for n in ("dev.one", "dev.two", "dev.three"):
            self.add(n, "developer")
        self.add("tr.fr", "translator", "fr")
        self.add("tr.de", "translator", "en")
        with self.store._connect() as conn, conn:
            conn.execute("UPDATE members SET score = 40")
        self.rules = tr.Rules(self.tasks)
        self.rules.init()

    def score(self, who):
        return self.team.member(who)["score"]

    def notices(self, kind):
        return self.rows("SELECT discord, value FROM grants WHERE value LIKE ? ORDER BY id", kind + ":%")

    def secret(self, tid, who):
        return self.rows("SELECT secret FROM task_offers WHERE task_id = ? AND discord = ?",
                         tid, who)[0]["secret"]

    def proposed(self, who, title="Fix the Store page", points=5, skill="developer", deadline=None):
        tid = self.tasks.create(title, "details", skill, points, "task AI", kind="proposed",
                                deadline=deadline)
        self.tasks.offer(tid, "owner", only=[who])
        self.assertEqual(self.tasks.answer(self.secret(tid, who), True)[0], "accepted")
        return tid

    def assigned(self, who, title="Translate the 3.0 strings", points=10, deadline=None, lang=None):
        tid = self.tasks.create(title, "strings", "translator", points, "techoraye", kind="assigned",
                                deadline=deadline, lang=lang)
        return tid, self.tasks.assign(tid, [who], "techoraye")


class KindsAndDeadlines(Policy):
    def test_a_new_task_is_proposed_by_default_with_no_deadline(self):
        tid = self.tasks.create("A small thing to do", "", "developer", 3, "x")
        t = self.tasks.get(tid)
        self.assertEqual((t["kind"], t["deadline"]), ("proposed", None))

    def test_bad_kind_or_deadline_is_refused(self):
        with self.assertRaises(ValueError):
            self.tasks.create("A small thing to do", "", "developer", 3, "x", kind="weird")
        with self.assertRaises(ValueError):
            self.tasks.create("A small thing to do", "", "developer", 3, "x", deadline="soon")

    def test_old_rows_get_a_kind_from_their_author(self):
        with self.store._connect() as conn, conn:
            conn.execute("ALTER TABLE tasks RENAME TO tasks_new")
            conn.execute("CREATE TABLE tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,"
                         " details TEXT NOT NULL DEFAULT '', skill TEXT NOT NULL, points INTEGER NOT NULL,"
                         " state TEXT NOT NULL DEFAULT 'open', assignee TEXT, created_by TEXT NOT NULL,"
                         " created_at REAL NOT NULL, taken_at REAL, done_at REAL)")
            conn.execute("DROP TABLE tasks_new")
            conn.execute("INSERT INTO tasks (title, skill, points, created_by, created_at)"
                         " VALUES ('From the AI', 'developer', 3, 'task AI', 1)")
            conn.execute("INSERT INTO tasks (title, skill, points, created_by, created_at)"
                         " VALUES ('From the owner', 'developer', 3, 'techoraye', 1)")
        self.tasks.init()
        self.tasks.init()                       # twice: nothing breaks
        kinds = {t["title"]: t["kind"] for t in self.tasks.list()}
        self.assertEqual(kinds, {"From the AI": "proposed", "From the owner": "assigned"})

    def test_staff_sets_kind_and_deadline_later(self):
        tid = self.tasks.create("A small thing to do", "", "translator", 6, "techoraye")
        self.assertTrue(self.tasks.set_policy(tid, "assigned", 1_800_100_000.0, "by Raye 5.0", "staff"))
        t = self.tasks.get(tid)
        self.assertEqual((t["kind"], t["deadline"], t["deadline_note"]),
                         ("assigned", 1_800_100_000.0, "by Raye 5.0"))


class ProposedTasks(Policy):
    def test_declining_or_ignoring_costs_nothing(self):
        tid = self.tasks.create("Fix the Store page", "", "developer", 5, "task AI")
        self.tasks.offer(tid, "owner")
        self.tasks.answer(self.secret(tid, "dev.one"), False)
        self.clock.now += 30 * DAY
        self.assertEqual(self.rules.sweep(), [])
        self.assertEqual([self.score(n) for n in ("dev.one", "dev.two")], [40, 40])

    def test_accepted_and_late_costs_two_points_once(self):
        tid = self.proposed("dev.one", points=9)
        self.clock.now += 8 * DAY
        self.assertEqual(self.rules.sweep(), [tid])
        self.assertEqual(self.score("dev.one"), 38)
        self.assertEqual(self.rules.sweep(), [])
        self.assertEqual(self.score("dev.one"), 38)

    def test_an_explicit_deadline_replaces_the_seven_days(self):
        tid = self.proposed("dev.one", deadline=self.clock() + 2 * DAY)
        self.clock.now += 1 * DAY
        self.assertEqual(self.rules.sweep(), [])
        self.clock.now += 2 * DAY
        self.assertEqual(self.rules.sweep(), [tid])
        self.assertEqual(self.score("dev.one"), 38)

    def test_the_offer_shows_the_deadline_and_the_free_choice(self):
        tid = self.tasks.create("Fix the Store page", "d", "developer", 5, "task AI",
                                deadline=1_800_000_000.0 + 3 * DAY)
        self.tasks.offer(tid, "owner", only=["dev.one"])
        offer = self.tasks.offer_for_notice("task:%d" % self.tasks.offers(tid)[0]["id"])
        text = tk.notice_text(offer)
        self.assertIn("2 points", text)
        self.assertIn("2027-", text)              # the deadline, in plain date form
        message = tk.notice_message(offer)
        self.assertEqual(len(message["components"][0]["components"]), 2)    # open + accept all
        self.assertIn("costs nothing", json.dumps(message))

    def test_the_offer_is_in_french_for_a_french_member(self):
        self.add("dev.fr", "developer", "fr")
        tid = self.tasks.create("Corriger la page", "d", "developer", 5, "task AI")
        self.tasks.offer(tid, "owner", only=["dev.fr"])
        offer = self.tasks.offer_for_notice("task:%d" % self.tasks.offers(tid)[0]["id"])
        self.assertIn("Facultatif", json.dumps(tk.notice_message(offer), ensure_ascii=False))


class AssignedTasks(Policy):
    def test_an_assigned_task_is_given_not_offered(self):
        tid, ids = self.assigned("tr.fr")
        copy = self.tasks.get(ids[0])
        self.assertEqual((copy["state"], copy["assignee"], copy["kind"]), ("taken", "tr.fr", "assigned"))
        self.assertEqual(self.tasks.get(tid)["state"], "closed")        # the template
        self.assertEqual(self.tasks.offer(tid, "owner"), [])
        self.assertEqual(len(self.notices("task-given")), 1)
        self.assertEqual(self.tasks.offers(ids[0])[0]["state"], "accepted")

    def test_no_decline_and_no_busy_block(self):
        _, ids = self.assigned("dev.one", title="Mandatory job for you")
        token = self.secret(ids[0], "dev.one")
        self.assertEqual(self.tasks.answer(token, False)[0], "accepted")     # shown as given
        self.assertEqual(self.tasks.get(ids[0])["state"], "taken")
        other = self.tasks.create("Another small job", "", "developer", 4, "task AI")
        self.tasks.offer(other, "owner", only=["dev.one"])
        self.assertEqual(self.tasks.answer(self.secret(other, "dev.one"), True)[0], "accepted")

    def test_missing_the_deadline_loses_half_the_points_once(self):
        _, ids = self.assigned("tr.fr", points=10, deadline=self.clock() + DAY)
        self.clock.now += 2 * DAY
        self.assertEqual(self.rules.sweep(), [ids[0]])
        self.assertEqual(self.score("tr.fr"), 35)
        self.assertEqual(self.rules.sweep(), [])
        self.assertEqual(self.score("tr.fr"), 35)
        self.assertEqual(self.tasks.get(ids[0])["assignee"], "tr.fr")        # still theirs
        self.assertEqual(self.tasks.get(ids[0])["state"], "taken")

    def test_the_loss_is_at_least_two(self):
        _, ids = self.assigned("tr.fr", points=2, deadline=self.clock() + DAY)
        self.clock.now += 2 * DAY
        self.rules.sweep()
        self.assertEqual(self.score("tr.fr"), 38)

    def test_no_deadline_no_penalty(self):
        self.assigned("tr.fr", title="Everything older, until Raye 5.0", deadline=None)
        self.clock.now += 400 * DAY
        self.assertEqual(self.rules.sweep(), [])
        self.assertEqual(self.score("tr.fr"), 40)

    def test_absence_protects_then_a_day_of_grace(self):
        _, ids = self.assigned("tr.fr", points=10, deadline=self.clock() + DAY)
        self.team.set_away("tr.fr", 10, "exams", "staff")
        self.clock.now += 5 * DAY
        self.assertEqual(self.rules.sweep(), [])
        self.clock.now += 5 * DAY + HOUR                 # absence just over
        self.assertEqual(self.rules.sweep(), [])
        self.clock.now += DAY
        self.assertEqual(self.rules.sweep(), [ids[0]])

    def test_staff_extends_or_excuses(self):
        _, ids = self.assigned("tr.fr", deadline=self.clock() + DAY)
        _, other = self.assigned("tr.de", deadline=self.clock() + DAY)
        self.assertTrue(self.tasks.extend(ids[0], self.clock() + 5 * DAY, "staff"))
        self.assertTrue(self.tasks.excuse(other[0], "staff"))
        self.clock.now += 3 * DAY
        self.assertEqual(self.rules.sweep(), [])
        self.assertEqual([self.score("tr.fr"), self.score("tr.de")], [40, 40])
        self.clock.now += 3 * DAY
        self.assertEqual(self.rules.sweep(), [ids[0]])       # the extension ended; the excuse stays

    def test_need_more_time_pings_the_staff_once(self):
        _, ids = self.assigned("tr.fr", deadline=self.clock() + DAY)
        token = self.secret(ids[0], "tr.fr")
        self.assertEqual(self.tasks.more_time(token), "asked")
        self.assertEqual(self.tasks.more_time(token), "asked")
        chat = Chat()
        self.assertEqual(self.rules.ping_staff(chat, "555"), 1)
        self.assertEqual(self.rules.ping_staff(chat, "555"), 0)
        self.assertIn("tr.fr", chat.posts[0][1])
        self.assertEqual(self.tasks.more_time("zz" * 20), "invalid")

    def test_the_miss_notice_names_the_loss_in_the_members_language(self):
        _, ids = self.assigned("tr.fr", points=10, deadline=self.clock() + DAY)
        self.clock.now += 2 * DAY
        self.rules.sweep()
        n = self.notices("task-late")[0]
        text = tr.notice_text(n["value"], self.rules, "tr.fr")
        self.assertIn("5 points", text)
        self.assertIn("obligatoire", text.lower())
        self.assertIn("mandatory", tr.notice_text(n["value"], self.rules, "tr.de").lower())


class Translators(Policy):
    def apply(self, who, languages):
        with self.store._connect() as conn, conn:
            conn.execute("INSERT INTO applications (id, role, lang, email, discord, languages, why,"
                         " consent_version, status, created_at) VALUES (?, 'translator', 'en', 'a@b.c',"
                         " ?, ?, 'x', '1', 'approved', 1)", (who.replace(".", "") * 4, who, languages))

    def test_each_translator_gets_the_task_for_their_languages(self):
        self.apply("tr.fr", "French, English")
        self.apply("tr.de", "Deutsch (German)")
        tid = self.tasks.create("Translate Raye 3.0 to French", "", "translator", 8, "techoraye",
                                kind="assigned", deadline=self.clock() + 2 * DAY, lang="fr")
        ids = self.tasks.assign_translators(tid, "techoraye")
        self.assertEqual([self.tasks.get(i)["assignee"] for i in ids], ["tr.fr"])
        tid = self.tasks.create("Translate Raye 3.0 to German", "", "translator", 8, "techoraye",
                                kind="assigned", lang="de")
        ids = self.tasks.assign_translators(tid, "techoraye")
        self.assertEqual([self.tasks.get(i)["assignee"] for i in ids], ["tr.de"])

    def test_without_an_application_the_profile_language_counts(self):
        tid = self.tasks.create("Translate Raye 3.0 to French", "", "translator", 8, "techoraye",
                                kind="assigned", lang="fr")
        ids = self.tasks.assign_translators(tid, "techoraye")
        self.assertEqual([self.tasks.get(i)["assignee"] for i in ids], ["tr.fr"])

    def test_assigning_twice_does_not_double_give(self):
        tid = self.tasks.create("Translate Raye 3.0 to French", "", "translator", 8, "techoraye",
                                kind="assigned", lang="fr")
        self.assertEqual(len(self.tasks.assign_translators(tid, "techoraye")), 1)
        self.assertEqual(self.tasks.assign_translators(tid, "techoraye"), [])


class DailyDigest(Policy):
    def test_one_dm_with_every_task_title_deadline_and_link(self):
        a = self.proposed("dev.one", title="Fix the Store page", deadline=self.clock() + 4 * DAY)
        _, ids = self.assigned("dev.one", title="Translate the 3.0 strings", deadline=self.clock() + 2 * DAY)
        self.clock.now += DAY
        self.assertEqual(self.rules.remind_daily(), 1)
        self.assertEqual(self.rules.remind_daily(), 0)                 # once a day
        n = self.notices("task-digest")
        self.assertEqual([x["discord"] for x in n], ["dev.one"])
        text = tr.notice_text(n[0]["value"], self.rules, "dev.one")
        for part in ("Fix the Store page", "Translate the 3.0 strings", "2027-", "https://www.rayelinux.com"):
            self.assertIn(part, text)

    def test_the_link_is_the_discord_message_of_the_offer_when_known(self):
        a = self.proposed("dev.one")
        offer = self.tasks.offers(a)[0]
        self.tasks.record_dm(offer["id"], "chan9", "msg9")
        self.clock.now += DAY
        self.rules.remind_daily()
        text = tr.notice_text(self.notices("task-digest")[0]["value"], self.rules, "dev.one")
        self.assertIn("https://discord.com/channels/@me/chan9/msg9", text)

    def test_an_old_offer_without_a_message_id_gets_a_working_page_link(self):
        a = self.proposed("dev.one")
        self.clock.now += DAY
        self.rules.remind_daily()
        text = tr.notice_text(self.notices("task-digest")[0]["value"], self.rules, "dev.one")
        link = [w for w in text.split() if "/api/team/task?t=" in w][0].strip("<>().,")
        token = link.split("t=")[1]
        self.assertEqual(self.tasks.check(token)[0], "accepted")

    def test_a_task_taken_today_waits_for_tomorrow(self):
        self.proposed("dev.one")
        self.assertEqual(self.rules.remind_daily(), 0)

    def test_finished_tasks_are_not_listed_and_nothing_is_sent_without_tasks(self):
        a = self.proposed("dev.one")
        self.tasks.set_state(a, "done", "owner")
        self.clock.now += DAY
        self.assertEqual(self.rules.remind_daily(), 0)

    def test_the_warning_is_part_of_the_digest(self):
        self.proposed("dev.one", deadline=self.clock() + 2 * DAY)
        self.assigned("dev.two", deadline=self.clock() + 3 * DAY)
        self.clock.now += DAY + HOUR
        self.rules.remind_daily()
        one = tr.notice_text(self.notices("task-digest")[0]["value"], self.rules, "dev.one")
        self.assertIn("tomorrow", one.lower())
        self.assertIn("2 points", one)

    def test_french_members_read_french(self):
        self.proposed("dev.one")
        _, ids = self.assigned("tr.fr", deadline=self.clock() + 2 * DAY)
        self.clock.now += DAY
        self.rules.remind_daily()
        n = [x for x in self.notices("task-digest") if x["discord"] == "tr.fr"][0]
        self.assertIn("échéance", tr.notice_text(n["value"], self.rules, "tr.fr").lower())

    def test_the_grant_worker_stores_the_message_id_of_an_offer(self):
        from raye_site import grants
        tid = self.tasks.create("Fix the Store page", "d", "developer", 5, "task AI")
        self.tasks.offer(tid, "owner", only=["dev.one"])
        sent = []

        class Fake:
            def find(self, name): return "42"
            def dm_open(self, user, text, extra=None):
                sent.append(extra)
                return ("chanX", "msgX")
        with self.store._connect() as conn:
            g = conn.execute("SELECT g.*, m.discord_id FROM grants g LEFT JOIN members m ON"
                             " m.discord = g.discord WHERE g.value LIKE 'task:%'").fetchone()
            self.assertEqual(grants._notice(conn, self.store.path, g, Fake(), self.clock), "done")
        self.assertEqual(sent and True, True)
        o = self.tasks.offers(tid)[0]
        self.assertEqual(self.tasks.dm_link(o["id"]), "https://discord.com/channels/@me/chanX/msgX")


class AutoAccept(Policy):
    def accept_all(self, tid, who):
        return self.tasks.answer(self.secret(tid, who), True, auto=True)[0]

    def test_accept_all_takes_this_one_and_remembers_the_skill(self):
        tid = self.tasks.create("Fix the Store page", "d", "developer", 5, "task AI")
        self.tasks.offer(tid, "owner", only=["dev.one"])
        self.assertEqual(self.accept_all(tid, "dev.one"), "accepted")
        self.assertEqual(self.tasks.auto_skills("dev.one"), ["developer"])

    def test_the_next_task_of_that_skill_is_taken_for_them(self):
        t1 = self.tasks.create("Fix the Store page", "d", "developer", 5, "task AI")
        self.tasks.offer(t1, "owner", only=["dev.one"])
        self.accept_all(t1, "dev.one")
        self.tasks.set_state(t1, "done", "owner")
        t2 = self.tasks.create("Fix the Files page", "d", "developer", 5, "task AI")
        self.tasks.offer(t2, "owner")
        t = self.tasks.get(t2)
        self.assertEqual((t["state"], t["assignee"]), ("taken", "dev.one"))
        self.assertEqual(len(self.notices("task-auto")), 1)
        self.assertEqual([o["state"] for o in self.tasks.offers(t2) if o["discord"] == "dev.two"], ["closed"])

    def test_a_busy_member_is_offered_normally(self):
        t1 = self.tasks.create("Fix the Store page", "d", "developer", 5, "task AI")
        self.tasks.offer(t1, "owner", only=["dev.one"])
        self.accept_all(t1, "dev.one")
        t2 = self.tasks.create("Fix the Files page", "d", "developer", 5, "task AI")
        self.tasks.offer(t2, "owner", only=["dev.one"])
        self.assertEqual(self.tasks.get(t2)["state"], "open")

    def test_other_skills_are_not_taken(self):
        self.add("both.one", "developer")
        with self.store._connect() as conn, conn:
            conn.execute("UPDATE members SET roles = ? WHERE discord = 'both.one'",
                         (json.dumps(["site:developer", "site:translator"]),))
        t1 = self.tasks.create("Fix the Store page", "d", "developer", 5, "task AI")
        self.tasks.offer(t1, "owner", only=["both.one"])
        self.accept_all(t1, "both.one")
        self.tasks.set_state(t1, "done", "owner")
        t2 = self.tasks.create("Translate one page", "d", "translator", 5, "task AI")
        self.tasks.offer(t2, "owner", only=["both.one"])
        self.assertEqual(self.tasks.get(t2)["state"], "open")

    def test_the_member_revokes_from_the_dm_link_and_staff_from_the_panel(self):
        t1 = self.tasks.create("Fix the Store page", "d", "developer", 5, "task AI")
        self.tasks.offer(t1, "owner", only=["dev.one", "dev.two"])
        self.accept_all(t1, "dev.one")
        self.tasks.answer(self.secret(t1, "dev.two"), True)      # too late: taken by dev.one, closed
        t2 = self.tasks.create("Fix the Files page", "d", "developer", 5, "task AI")
        self.tasks.offer(t2, "owner", only=["dev.two"])
        self.accept_all(t2, "dev.two")
        self.assertEqual(sorted(a["discord"] for a in self.tasks.auto_list()), ["dev.one", "dev.two"])
        self.assertEqual(self.tasks.auto_off(self.secret(t2, "dev.two")), "auto_off")
        self.assertEqual(self.tasks.auto_skills("dev.two"), [])
        self.assertTrue(self.tasks.auto_revoke("dev.one", "developer", "staff"))
        self.assertEqual(self.tasks.auto_list(), [])
        self.assertFalse(self.tasks.auto_revoke("dev.one", "developer", "staff"))


class InactivityLink(Policy):
    def test_a_missed_task_is_not_activity_and_never_a_second_penalty_the_same_day(self):
        from raye_site import inactivity as ia
        tid = self.proposed("dev.one", points=5)
        self.clock.now = ia.START + 20 * DAY
        with self.store._connect() as conn, conn:
            conn.execute("UPDATE members SET joined_at = ? WHERE discord = 'dev.one'", (ia.START - DAY,))
            conn.execute("UPDATE tasks SET taken_at = ? WHERE id = ?", (ia.START, tid))
        self.team.add_event("dev.one", 0, "x", "t", source="x")      # nothing earned
        self.rules.sweep()
        self.assertEqual(self.score("dev.one"), 38)
        ia.apply(self.store.path, self.clock, since=ia.START)
        first = self.score("dev.one")
        self.assertEqual(first, 38)                  # warning not sent yet: no loss, no double
        ia.apply(self.store.path, self.clock, since=ia.START)
        self.assertEqual(self.score("dev.one"), 38)


class Pages(Policy):
    def test_an_offered_task_page_has_accept_accept_all_and_decline(self):
        from raye_site import pages
        t = {"title": "Fix the Store page", "details": "d", "points": 5, "kind": "proposed",
             "deadline": None, "deadline_note": ""}
        page = pages.render_task("offered", t, "en", "t" * 43)
        for answer in ("accept", "accept_all", "decline"):
            self.assertIn('value="%s"' % answer, page)
        self.assertIn("costs nothing", page)

    def test_an_assigned_task_page_has_no_decline_but_more_time(self):
        from raye_site import pages
        t = {"title": "Translate", "details": "d", "points": 8, "kind": "assigned", "state": "taken",
             "deadline": 1_800_000_000.0, "deadline_note": ""}
        page = pages.render_task("accepted", t, "fr", None, "p" * 43)
        self.assertNotIn('value="decline"', page)
        self.assertIn('value="more_time"', page)
        self.assertIn("obligatoire", page)
        self.assertIn("2027-01-1", page)

    def test_the_stop_button_shows_with_the_auto_link(self):
        from raye_site import pages
        t = {"title": "Fix", "details": "", "points": 5, "kind": "proposed", "deadline": None,
             "deadline_note": ""}
        page = pages.render_task("accepted", t, "en", None, None, auto_token="a" * 43)
        self.assertIn('value="auto_off"', page)

    def test_a_deadline_note_is_shown_instead_of_a_date(self):
        from raye_site import task_texts as tx
        self.assertEqual(tx.due({"kind": "assigned", "deadline": None, "deadline_note": "by Raye 5.0"},
                                "en"), "by Raye 5.0")

    def test_staff_type_the_deadline_in_toronto_time(self):
        from raye_site import task_texts as tx
        ts = tx.parse_deadline("2026-12-20 23:59")
        self.assertEqual(tx.fmt_date(ts), "2026-12-20 23:59 (Toronto)")
        self.assertEqual(tx.parse_deadline("2026-12-20"), ts)
        with self.assertRaises(ValueError):
            tx.parse_deadline("next week")


class StaffRoutes(Policy):
    def call(self, verb, tid, fields):
        from raye_site import staff_routes as sr

        class Sf:
            def record(self, *a): pass
            def on_change(self): pass
        return sr._task_policy(self.tasks, tid, verb, fields, "staff", Sf(),
                               lambda d: ("ok", d), lambda code, why: ("fail", code))

    def test_assign_extend_excuse_and_policy(self):
        tid = self.tasks.create("Translate Raye 3.0", "", "translator", 8, "techoraye",
                                kind="assigned", lang="fr")
        status, out = self.call("assign", tid, {})
        self.assertEqual((status, len(out["assigned"])), ("ok", 1))
        copy = out["assigned"][0]
        self.assertEqual(self.call("extend", copy, {"deadline": "2026-12-20 23:59"})[0], "ok")
        self.assertEqual(self.tasks.get(copy)["deadline"], tk.tx.parse_deadline("2026-12-20 23:59"))
        self.assertEqual(self.call("excuse", copy, {})[0], "ok")
        self.assertEqual(self.tasks.get(copy)["excused"], 1)
        self.assertEqual(self.call("extend", copy, {"deadline": "soon"}), ("fail", 400))
        self.assertEqual(self.call("policy", tid, {"kind": "assigned", "deadline": "",
                                                    "deadline_note": "by Raye 5.0"})[0], "ok")
        self.assertEqual(self.tasks.get(tid)["deadline_note"], "by Raye 5.0")
        self.assertEqual(self.call("policy", tid, {"kind": "weird"}), ("fail", 400))
        self.assertEqual(self.call("assign", tid, {"members": ["dev.one", "nobody"]})[1]["assigned"][0] > 0, True)


class ReviewFixes(Policy):
    def test_a_proof_waiting_for_staff_stops_the_penalty(self):
        from raye_site import task_proof
        task_proof.Proofs(self.tasks, ai=lambda *a: None).init()
        tid = self.proposed("dev.one", deadline=self.clock() + DAY)
        with self.store._connect() as conn, conn:
            conn.execute("INSERT INTO task_proofs (task_id, discord, text, at, outcome)"
                         " VALUES (?, 'dev.one', 'did it all', 1, 'review')", (tid,))
        self.clock.now += 3 * DAY
        self.assertEqual(self.rules.sweep(), [])
        self.assertEqual(self.score("dev.one"), 40)

    def test_a_finished_task_is_never_penalised(self):
        _, ids = self.assigned("tr.fr", deadline=self.clock() + DAY)
        self.tasks.set_state(ids[0], "done", "staff")
        self.clock.now += 3 * DAY
        self.assertEqual(self.rules.sweep(), [])

    def test_a_task_past_its_deadline_cannot_be_accepted(self):
        tid = self.tasks.create("Fix the Store page", "d", "developer", 5, "task AI",
                                deadline=self.clock() + HOUR)
        self.tasks.offer(tid, "owner", only=["dev.one"])
        self.clock.now += DAY
        self.assertEqual(self.tasks.answer(self.secret(tid, "dev.one"), True)[0], "closed")

    def test_excusing_a_penalised_task_gives_the_points_back_once(self):
        _, ids = self.assigned("tr.fr", points=10, deadline=self.clock() + DAY)
        self.clock.now += 2 * DAY
        self.rules.sweep()
        self.assertEqual(self.score("tr.fr"), 35)
        self.tasks.excuse(ids[0], "staff")
        self.tasks.excuse(ids[0], "staff")
        self.assertEqual(self.score("tr.fr"), 40)

    def test_asking_again_after_an_extension_pings_again(self):
        _, ids = self.assigned("tr.fr", deadline=self.clock() + DAY)
        token = self.secret(ids[0], "tr.fr")
        self.tasks.more_time(token)
        chat = Chat()
        self.rules.ping_staff(chat, "5")
        self.tasks.extend(ids[0], self.clock() + 3 * DAY, "staff")
        self.tasks.more_time(token)
        self.assertEqual(self.rules.ping_staff(chat, "5"), 1)
