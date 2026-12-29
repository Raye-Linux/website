"""Filters, counts and pages of the staff panel: all done on the server, and none of
them may show or count a row the person could not see before."""

import json
import urllib.parse
from contextlib import closing

from raye_site import listing

import test_staff

import unittest

DAY = 86400


class ListCase(unittest.TestCase):
    """The panel's HTTP server, without running PanelTests' own tests again."""
    setUp, tearDown, call = (test_staff.PanelTests.setUp, test_staff.PanelTests.tearDown,
                             test_staff.PanelTests.call)

    @property
    def app(self):
        return self.httpd.app

    def get(self, path, **params):
        query = "?" + urllib.parse.urlencode(params) if params else ""
        r, data = self.call("GET", "/api/staff/" + path + query)
        self.assertEqual(r.status, 200, data)
        return data

    def as_staff(self, who):
        self.app.staff.authenticate = lambda *a: who

    @staticmethod
    def counts(data, name):
        found = next(f for f in data["list"]["filters"] if f["name"] == name)
        return {value: count for value, label, count in found["choices"]}


class SanctionListTests(ListCase):
    def keep(self, sid, member="ann", kind="warn", state="waiting", age=0, moderator="5"):
        with closing(self.app.team._connect()) as conn, conn:
            self.app.sanctions._keep(conn, {"id": sid, "discord": member, "moderator": moderator,
                                            "kind": kind, "reason": "spam",
                                            "at": int(self.clock() - age)}, state)

    def ids(self, **params):
        return [s["id"] for s in self.get("sanctions", **params)["sanctions"]]

    def test_pages_of_25_counted_on_the_server(self):
        for n in range(230):
            self.keep("s%03d" % n, age=n)
        first = self.get("sanctions")
        self.assertEqual(len(first["sanctions"]), 25)
        self.assertEqual([first["list"][k] for k in ("first", "last", "total", "page", "pages")],
                         [1, 25, 230, 1, 10])
        last = self.get("sanctions", page=10)
        self.assertEqual([s["id"] for s in last["sanctions"]], ["s%03d" % n for n in range(225, 230)])
        self.assertEqual(self.get("sanctions", page=99)["list"]["page"], 10)
        for bad in ("0", "-3", "x", "9" * 40):
            self.assertIn(self.get("sanctions", page=bad)["list"]["page"], (1, 10))

    def test_filters_combine_and_count_each_choice(self):
        self.keep("a", "ann", "warn", "counted")
        self.keep("b", "ann", "kick", "dismissed", age=10 * DAY)
        self.keep("c", "bob", "warn", "waiting", age=40 * DAY, moderator="6")
        self.assertEqual(self.ids(member="ann", kind="warn"), ["a"])
        data = self.get("sanctions", member="ann")
        self.assertEqual(self.counts(data, "kind"), {"any": 2, "warn": 1, "timeout": 0, "kick": 1,
                                                     "tempban": 0, "ban": 0})
        self.assertEqual(self.counts(data, "member"), {"any": 3, "ann": 2, "bob": 1})
        self.assertEqual(self.ids(date="7d"), ["a"])
        self.assertEqual(self.ids(date="older"), ["c"])
        self.assertEqual(self.ids(state="active"), ["c", "a"])          # waiting first
        self.assertEqual(self.ids(state="over"), ["b"])
        self.assertEqual(self.ids(by="6"), ["c"])
        self.assertEqual(self.ids(q="BOB"), ["c"])
        self.assertEqual(self.ids(sort="oldest"), ["c", "b", "a"])
        self.assertEqual(self.ids(sort="name"), ["a", "b", "c"])

    def test_what_comes_from_the_address_is_never_sql(self):
        self.keep("a")
        for value in ("' OR 1=1 --", "1; DROP TABLE sanction_state", "<script>"):
            data = self.get("sanctions", kind=value, sort=value, member=value, date=value)
            self.assertEqual([s["id"] for s in data["sanctions"]], ["a"])
            self.assertNotIn(value, json.dumps(data))
            self.assertEqual(self.ids(q=value), [])
        self.assertEqual(self.ids(), ["a"])

    def test_a_repeat_is_never_listed_counted_or_offered_as_a_choice(self):
        self.keep("a")
        self.keep("hidden", "secret.name", "ban", "duplicate", moderator="77")
        for params in ({}, {"member": "secret.name"}, {"kind": "ban"}, {"by": "77"},
                       {"q": "secret"}, {"state": "active"}):
            data = self.get("sanctions", **params)
            self.assertNotIn("hidden", [s["id"] for s in data["sanctions"]])
        data = self.get("sanctions")
        self.assertEqual(self.counts(data, "kind")["ban"], 0)
        self.assertNotIn("secret.name", json.dumps(data))
        self.assertNotIn("77", self.counts(data, "by"))

    def test_nothing_without_signing_in(self):
        self.keep("a")
        r, data = self.call("GET", "/api/staff/sanctions?kind=warn&page=1", token=None)
        self.assertEqual(r.status, 401)
        self.assertNotIn("list", data)

class TaskListTests(ListCase):
    def task(self, title, state="open", assignee=None, taken=None, skill="developer", proof=None,
             merge=""):
        tid = self.app.tasks.create(title, "", skill, 5, "owner")
        with closing(self.app.team._connect()) as conn, conn:
            conn.execute("UPDATE tasks SET state = ?, assignee = ?, taken_at = ? WHERE id = ?",
                         (state, assignee, None if taken is None else self.clock() - taken * DAY, tid))
            if proof:
                conn.execute("INSERT INTO task_proofs (task_id, discord, text, at, outcome, merge_state)"
                             " VALUES (?,?,'done it',?,?,?)", (tid, assignee, self.clock(), proof, merge))
        return tid

    def setUp(self):
        super().setUp()
        self.open = self.task("Alpha open", skill="translator")
        self.taken = self.task("Bravo taken", "taken", "ann", taken=1)
        self.late = self.task("Charlie late", "taken", "bob", taken=9)
        self.proof = self.task("Delta proof", "taken", "ann", taken=2, proof="review")
        self.done = self.task("Echo done", "done", "bob", taken=20, proof="approved")
        self.merge = self.task("Foxtrot merge", "done", "cyd", taken=20, proof="approved",
                               merge="failed")
        self.gone = self.task("Golf withdrawn", "closed", "secret.name", taken=3)

    def ids(self, **params):
        return [t["id"] for t in self.get("tasks", **params)["tasks"]]

    def test_the_default_is_what_is_still_to_do_with_what_waits_first(self):
        self.assertEqual(self.ids(),
                         [self.proof, self.merge, self.late, self.taken, self.open])

    def test_states_roles_members_and_due_dates(self):
        self.assertEqual(self.ids(state="open"), [self.open])
        self.assertEqual(self.ids(state="taken"), [self.proof, self.late, self.taken])
        self.assertEqual(self.ids(state="proof"), [self.proof])
        self.assertEqual(self.ids(state="late"), [self.late])
        self.assertEqual(self.ids(state="done"), [self.merge, self.done])
        self.assertEqual(self.ids(role="translator"), [self.open])
        self.assertEqual(self.ids(member="ann"), [self.proof, self.taken])
        self.assertEqual(self.ids(due="late"), [self.late])
        self.assertEqual(self.ids(due="later"), [self.proof, self.taken])
        self.assertEqual(self.ids(sort="due"), [self.late, self.proof, self.taken, self.merge,
                                                self.open])
        data = self.get("tasks", member="ann")
        self.assertEqual(self.counts(data, "state"),
                         {"current": 2, "open": 0, "taken": 2, "proof": 1, "late": 0, "done": 0,
                          "any": 2})
        self.assertEqual(data["tasks"][0]["proofs"][0]["outcome"], "review")
        self.assertIn("offers", data["tasks"][0])

    def test_a_withdrawn_task_is_never_listed_counted_or_offered_as_a_choice(self):
        for params in ({}, {"state": "any"}, {"state": "done"}, {"member": "secret.name"},
                       {"q": "golf"}, {"due": "late"}, {"state": "closed"}):
            self.assertNotIn(self.gone, self.ids(**params))
        data = self.get("tasks", state="any")
        self.assertEqual(data["list"]["total"], 6)
        self.assertEqual(self.counts(data, "state")["any"], 6)
        self.assertNotIn("secret.name", json.dumps(data))


class ProposalListTests(ListCase):
    def propose(self, title, state="proposed", skill="developer", age=0, task_state=None):
        with closing(self.app.team._connect()) as conn, conn:
            tid = None
            if task_state:
                tid = conn.execute("INSERT INTO tasks (title, skill, points, state, created_by, created_at)"
                                   " VALUES (?,?,5,?,'x',0)", (title, skill, task_state)).lastrowid
            return conn.execute(
                "INSERT INTO proposals (title, skill, points, size, access, source, confidence,"
                " assignee, state, task_id, created_at) VALUES (?,?,5,'M','repo',?,0.9,'owner',?,?,?)",
                (title, skill, title, state, tid, self.clock() - age * DAY)).lastrowid

    def ids(self, **params):
        return [p["id"] for p in self.get("proposals", **params)["proposals"]]

    def test_states_roles_dates_and_waiting_first(self):
        old = self.propose("Alpha", age=40)
        yes = self.propose("Bravo", "accepted", task_state="open")
        done = self.propose("Charlie", "accepted", "translator", task_state="done")
        no = self.propose("Delta", "rejected", age=3)
        self.assertEqual(self.ids(), [old, no, done, yes])
        self.assertEqual(self.ids(state="waiting"), [old])
        self.assertEqual(self.ids(state="accepted"), [yes])
        self.assertEqual(self.ids(state="refused"), [no])
        self.assertEqual(self.ids(state="done"), [done])
        self.assertEqual(self.ids(role="translator"), [done])
        self.assertEqual(self.ids(date="older"), [old])
        self.assertEqual(self.ids(sort="name"), [old, yes, done, no])
        data = self.get("proposals", role="developer")
        self.assertEqual(self.counts(data, "state"),
                         {"any": 3, "waiting": 1, "accepted": 1, "refused": 1, "done": 0})
        self.assertEqual(data["auto"], "off")


class ApplicationListTests(ListCase):
    def apply(self, discord, status="pending", role="developer", age=0, score=None, moderation=None,
              in_review=False):
        ref, _ = self.app.verifier.store.add(
            {"role": role, "lang": "en", "email": discord + "@hidden.example.org", "discord": discord, "languages": "",
             "skills": "", "why": "I want to help the team out.", "links": ""})
        with closing(self.app.team._connect()) as conn, conn:
            conn.execute("UPDATE applications SET status = ?, created_at = ?, start_score = ?,"
                         " moderation = ?, in_review_at = ? WHERE id = ?",
                         (status, self.clock() - age * DAY, score, moderation,
                          1 if in_review else None, ref))
        return ref

    def names(self, **params):
        return [a["discord"] for a in self.get("applications", **params)["applications"]]

    def setUp(self):
        super().setUp()
        with closing(self.app.team._connect()) as conn, conn:
            conn.execute("DELETE FROM applications")
        self.apply("newone", score=10)
        self.apply("reading", score=30, in_review=True, role="moderator", age=40)
        self.apply("yes", "approved", age=2)
        self.apply("no", "declined", age=3)
        self.apply("spam", "declined", moderation="blocked")
        self.apply("being.checked", moderation="checking", role="admin")
        self.apply("gone.away", "withdrawn", role="translator")

    def test_states_roles_age_and_score(self):
        self.assertEqual(self.names(), ["newone", "reading"])
        self.assertEqual(self.names(state="new"), ["newone"])
        self.assertEqual(self.names(state="in_review"), ["reading"])
        self.assertEqual(self.names(state="blocked"), ["spam"])
        self.assertEqual(self.names(state="declined"), ["no"])
        self.assertEqual(self.names(role="moderator"), ["reading"])
        self.assertEqual(self.names(date="older"), ["reading"])
        self.assertEqual(self.names(sort="score"), ["reading", "newone"])
        data = self.get("applications", role="developer")
        self.assertEqual(self.counts(data, "state")["waiting"], 1)
        self.assertEqual(self.counts(data, "state")["any"], 4)

    def test_what_the_panel_never_showed_stays_out_and_no_address_leaks(self):
        for params in ({}, {"state": "any"}, {"state": "checking"}, {"state": "withdrawn"},
                       {"q": "gone"}, {"q": "being"}, {"role": "admin"}):
            found = self.names(**params)
            self.assertNotIn("gone.away", found)
            self.assertNotIn("being.checked", found)
        data = self.get("applications", state="any")
        self.assertEqual(data["list"]["total"], 5)
        self.assertNotIn("being.checked", json.dumps(data))
        self.assertNotIn("hidden.example", json.dumps(data))
        self.assertEqual(self.names(q="hidden.example", state="any"), [])


class TeamListTests(ListCase):
    def member(self, name, score, roles=("developer",), probation=0, status="active", suspended="[]",
               specialty=None):
        self.app.team.add_member(name, name + "@example.org", "beta", "owner")
        with closing(self.app.team._connect()) as conn, conn:
            conn.execute("UPDATE members SET score = ?, roles = ?, probation = ?, status = ?,"
                         " suspended = ?, specialty = ? WHERE discord = ?",
                         (score, json.dumps(["site:" + r for r in roles]), probation, status,
                          suspended, specialty, name))

    def names(self, **params):
        return [m["discord"] for m in self.get("members", **params)["members"]]

    def test_role_level_probation_and_inactivity(self):
        self.member("dev", 50)
        self.member("new.mod", 10, ("moderator",), probation=1)
        self.member("draws", 20, ("other",), specialty="designer")
        self.member("asleep", 5, suspended='["developer"]')
        self.member("left", 90, status="revoked")
        # Team tab shows active members only; revoked members live in /api/staff/revoked
        self.assertEqual(self.names(), ["new.mod", "dev", "draws", "asleep"])
        self.assertEqual(self.names(sort="score"), ["dev", "draws", "new.mod", "asleep"])
        self.assertEqual(self.names(role="moderator"), ["new.mod"])
        self.assertEqual(self.names(role="other:designer"), ["draws"])
        self.assertEqual(self.names(level="1"), ["dev", "asleep"])
        self.assertEqual(self.names(probation="yes"), ["new.mod"])
        self.assertEqual(self.names(activity="suspended"), ["asleep"])
        data = self.get("members")
        self.assertEqual(self.counts(data, "level")["1"], 2)
        self.assertNotIn("left", json.dumps(data))
        self.assertNotIn("@example.org", json.dumps(data))
        self.assertEqual(self.names(q="dev@example"), [])


class RevokedListTests(ListCase):
    def add_revoked(self, name, role, score, age_days=0, note="", bug=False, removals=1,
                    account_id=None, discord_id=None):
        self.app.team.add_member(name, name + "@hidden.example.org", role, "owner")
        with closing(self.app.team._connect()) as conn, conn:
            conn.execute("UPDATE members SET score = ?, account_id = ?, discord_id = ? WHERE discord = ?",
                         (score, account_id, discord_id, name))
        self.app.team.revoke(name, "owner", note=note, bug=bug)
        with closing(self.app.team._connect()) as conn, conn:
            conn.execute("UPDATE members SET revoked_at = ?, removals = ? WHERE discord = ?",
                         (self.clock() - age_days * DAY, removals, name))

    def names(self, **params):
        return [m["discord"] for m in self.get("revoked", **params)["members"]]

    def test_revoked_list_is_separate_filterable_sortable_and_private(self):
        self.app.team.add_member("active.dev", "active@hidden.example.org", "developer", "owner")
        self.add_revoked("atomic", "moderator", 102, age_days=2, note="Fully quitting", removals=1,
                         account_id="11111111-1111-1111-1111-111111111111", discord_id="1001")
        self.add_revoked("buggy", "developer", 45, age_days=10, note="sync error", bug=True, removals=0,
                         discord_id="1002")
        self.add_revoked("repeat.mod", "moderator", 60, age_days=40, note="left twice", removals=3)
        # Active members never appear in revoked
        self.assertEqual(self.names(), ["atomic", "buggy", "repeat.mod"])
        self.assertEqual(self.names(sort="oldest_revoked"), ["repeat.mod", "buggy", "atomic"])
        self.assertEqual(self.names(sort="name"), ["atomic", "buggy", "repeat.mod"])
        self.assertEqual(self.names(sort="score"), ["atomic", "repeat.mod", "buggy"])
        self.assertEqual(self.names(sort="removals"), ["repeat.mod", "atomic", "buggy"])
        # Filter by person, previous role, removal type, date, account, search
        self.assertEqual(self.names(member="atomic"), ["atomic"])
        self.assertEqual(self.names(role="moderator"), ["atomic", "repeat.mod"])
        self.assertEqual(self.names(reason="bug"), ["buggy"])
        self.assertEqual(self.names(reason="staff"), ["atomic", "repeat.mod"])
        self.assertEqual(self.names(date="7d"), ["atomic"])
        self.assertEqual(self.names(date="older"), ["repeat.mod"])
        self.assertEqual(self.names(account="linked"), ["atomic"])
        self.assertEqual(self.names(q="quitting"), ["atomic"])
        data = self.get("revoked")
        self.assertNotIn("active.dev", json.dumps(data))
        self.assertNotIn("hidden.example", json.dumps(data))
        self.assertEqual(self.names(q="hidden.example"), [])
        self.assertEqual(data["members"][0]["previous_role"], "moderator")


class ReviewListTests(ListCase):
    def test_state_and_stars(self):
        with closing(self.app.team._connect()) as conn, conn:
            for account, stars, state, age in (("a", 5, "pending", 1), ("b", 2, "pending", 0),
                                               ("c", 5, "published", 0)):
                conn.execute("INSERT INTO reviews (account, name, stars, text, state, created, updated)"
                             " VALUES (?,?,?,'Works well for me',?,0,?)",
                             (account, account.upper(), stars, state, self.clock() - age * DAY))
        ids = lambda **p: [r["account"] for r in self.get("reviews", **p)["reviews"]]
        self.assertEqual(ids(), ["b", "a"])
        self.assertEqual(ids(state="any", stars="5"), ["c", "a"])
        self.assertEqual(ids(sort="oldest"), ["a", "b"])
        self.assertEqual(self.counts(self.get("reviews"), "stars")["2"], 1)


class LogListTests(ListCase):
    def test_who_what_and_pages(self):
        for n in range(30):
            self.app.staff.record("ann" if n % 3 else "bob", "note" if n % 2 else "view")
        data = self.get("log", who="bob")
        self.assertEqual(data["list"]["total"], 10)
        self.assertEqual({r["staff"] for r in data["log"]}, {"bob"})
        self.assertEqual(self.get("log", who="bob", what="note")["list"]["total"], 5)
        self.assertEqual(len(self.get("log")["log"]), 25)
        self.assertEqual(len(self.get("log", page=2)["log"]), 5)


class StaffRoleTests(ListCase):
    """Moderators and admins get the same lists as before, never an address; only the Email
    section depends on who asks (EmailListTests)."""

    def test_no_filter_gives_a_moderator_or_an_admin_more_than_the_owner(self):
        self.app.team.add_member("dev.one", "dev.one@hidden.example.org", "beta", "owner")
        paths = ("applications", "applications?state=any&sort=name", "members", "members?q=dev",
                 "revoked", "revoked?sort=name", "reviews?state=any", "log?sort=oldest")
        for who in ("account:mod.one", "admin:boss"):
            for path in paths:
                self.as_staff("staff:chief")
                owner = self.call("GET", "/api/staff/" + path)[1]
                self.as_staff(who)
                r, data = self.call("GET", "/api/staff/" + path)
                self.assertEqual((r.status, data), (200, owner), (who, path))
                self.assertNotIn("hidden.example", json.dumps(data))


if __name__ == "__main__":
    unittest.main()
