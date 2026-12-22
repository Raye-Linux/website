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


if __name__ == "__main__":
    unittest.main()
