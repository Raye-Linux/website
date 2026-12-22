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



if __name__ == "__main__":
    unittest.main()
