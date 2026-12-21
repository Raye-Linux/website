"""A rule a person really broke (a sanction given by a human moderator, read
from RivenBot's log) costs Trust Score points once. Jokes, the owner's own
account and staff warning each other never do by themselves."""

import json
import unittest

from raye_site import applications as apps
from raye_site import member_data as md
from raye_site import sanctions as sc
from raye_site import team as tm

from helpers import Clock, TempDir, make_config

OWNER = "1404671427960897609"


class SanctionCase(unittest.TestCase):
    def setUp(self):
        self.tmpctx = TempDir()
        self.addCleanup(self.tmpctx.__exit__, None, None, None)
        self.tmp = self.tmpctx.__enter__()
        self.clock = Clock()
        self.db = make_config(self.tmp).db_path
        self.store = apps.Store(self.db, self.clock)
        self.store.init()
        self.team = tm.Team(self.store, self.clock, ai=lambda a: None)
        self.team.init()
        self.person("bad", "11")
        self.person("mod", "21", "moderator")
        self.person("boss", "22", "admin")
        self.person("crew", "23", "team")
        self.person("chief", OWNER, "team")
        self.file = self.tmp + "/sanctions.json"
        self.since = self.clock() - 10
        self.items = []

    def person(self, name, discord_id, role="beta", score=50):
        self.team.add_member(name, name + "@example.org", "beta", "owner")
        with self.store._connect() as conn:
            conn.execute("UPDATE members SET discord_id = ?, score = ?, roles = ? WHERE discord = ?",
                         (discord_id, score, json.dumps(["site:" + role]), name))

    def give(self, id, type="warn", user="11", moderator="99", at=None, **more):
        self.items.append({"id": id, "type": type, "user": user, "moderator": moderator,
                           "reason": "spam", "at": int(at or self.clock()), **more})
        return self.items[-1]

    def run_once(self):
        with open(self.file, "w") as f:
            json.dump({"updated": int(self.clock()), "sanctions": self.items}, f)
        return sc.apply(self.db, self.file, self.clock, since=self.since)

    def score(self, name="bad"):
        return self.team.member(name)["score"]

    def rows(self, state=None):
        return [(r["id"], r["state"]) for r in sc.Sanctions(self.team).list(state)]


class CountingTests(SanctionCase):
    def test_a_warn_costs_points_once(self):
        self.give("w1")
        self.run_once()
        self.run_once()
        self.assertEqual(self.score(), 48)

    def test_every_kind_is_written_once_and_whole_never_on_later_days(self):
        for kind, points in sc.PENALTY.items():
            with self.subTest(kind=kind):
                name = "p" + kind
                self.person(name, str(500 + points) + str(len(kind)))
                user = self.team.member(name)["discord_id"]
                self.give("x" + kind, kind, user=user)
                self.run_once()
                self.assertEqual(self.score(name), 50 - points)
                for _ in range(3):
                    self.clock.advance(86401)
                    self.run_once()
                self.assertEqual(self.score(name), 50 - points)
                losses = [e for e in self.team.member(name)["events"] if e["points"] < 0]
                self.assertEqual(len(losses), 1)

    def test_two_sanctions_of_one_day_are_both_written_that_day(self):
        self.give("b1", "ban")
        self.give("t1", "timeout")
        self.run_once()
        self.assertEqual(self.score(), 50 - 15 - 4)
        self.clock.advance(86401)
        self.assertEqual(self.run_once(), 0)

    def test_the_loss_has_the_date_and_the_reason_of_the_sanction(self):
        at = int(self.clock())
        long = "posting the same invite link in five channels after being told to stop twice"
        self.give("t9", "timeout", at=at)["reason"] = long
        self.clock.advance(5 * 3600)
        self.run_once()
        row = md.trust_page(self.team, "bad", 0, 10)["rows"][0]
        self.assertEqual((row["at"], row["points"], row["label"]), (at, -4, "Sanction"))
        self.assertIn(long, row["reason"])
        self.assertIn("timeout", row["reason"])

    def test_before_the_start_unknown_types_and_strangers_do_nothing(self):
        self.give("old", at=self.since - 100)
        self.give("x", "note")
        self.give("w2", user="77")
        self.assertEqual(self.run_once(), 0)
        self.assertEqual(self.score(), 50)

    def test_a_missing_or_broken_file_changes_nothing(self):
        self.assertEqual(sc.apply(self.db, self.file, self.clock, since=self.since), 0)
        for text in ("{", "[]", '{"sanctions": [null, 4, {"id": "a"}]}'):
            with open(self.file, "w") as f:
                f.write(text)
            self.assertEqual(sc.apply(self.db, self.file, self.clock, since=self.since), 0)
        self.assertEqual(self.score(), 50)


class RuleTests(SanctionCase):
    def test_a_self_sanction_never_counts(self):
        for kind in sc.PENALTY:
            self.give("s" + kind, kind, user="11", moderator="11")
            self.give("m" + kind, kind, user="21", moderator="21")
        self.run_once()
        self.assertEqual((self.score(), self.score("mod")), (50, 50))
        self.assertEqual(self.rows(), [])

    def test_a_sanction_of_the_owner_never_counts(self):
        for kind in sc.PENALTY:
            self.give("o" + kind, kind, user=OWNER, moderator="21")
        self.run_once()
        self.assertEqual(self.score("chief"), 50)
        self.assertEqual(self.rows(), [])

    def test_staff_sanctions_wait_for_the_owner(self):
        for i, (name, user) in enumerate((("mod", "21"), ("boss", "22"), ("crew", "23"))):
            for kind in sc.PENALTY:
                self.give("%s-%s" % (name, kind), kind, user=user, moderator="24")
            self.run_once()
            self.clock.advance(3 * 86400)
            self.run_once()
            self.assertEqual(self.score(name), 50)
            self.assertEqual(len(self.rows("waiting")), (i + 1) * len(sc.PENALTY))

    def test_the_owner_confirms_and_it_is_taken_once(self):
        at = int(self.clock())
        self.give("w1", user="21", moderator="22")
        self.run_once()
        s = sc.Sanctions(self.team)
        self.assertTrue(s.confirm("w1", "owner"))
        self.assertFalse(s.confirm("w1", "owner"))
        self.run_once()
        self.assertEqual(self.score("mod"), 48)
        self.assertEqual(self.team.member("mod")["events"][0]["at"], at)
        self.assertEqual(self.rows("counted"), [("w1", "counted")])

    def test_the_owner_dismisses_and_it_never_comes_back(self):
        self.give("w1", user="21", moderator="22")
        self.run_once()
        self.assertTrue(sc.Sanctions(self.team).dismiss("w1", "owner"))
        self.run_once()
        self.assertEqual((self.score("mod"), self.rows("waiting")), (50, []))

    def test_warns_within_ten_minutes_count_once(self):
        start = self.clock()
        for i in range(5):
            self.give("w%d" % i, at=start + i * 60)
        self.give("later", at=start + sc.BURST + 1)
        self.run_once()
        self.run_once()
        self.assertEqual(self.score(), 50 - 2 * 2)

    def test_a_burst_against_staff_is_one_line_in_the_panel(self):
        for i in range(9):
            self.give("w%d" % i, user="21", moderator="22", at=self.clock() + i)
        self.run_once()
        self.assertEqual(self.rows("waiting"), [("w0", "waiting")])

    def test_the_burst_of_one_person_does_not_hide_another_person_or_kind(self):
        self.person("two", "12")
        self.give("a")
        self.give("b", user="12")
        self.give("c", "timeout")
        self.run_once()
        self.assertEqual((self.score(), self.score("two")), (50 - 2 - 4, 48))


class RemovedTests(SanctionCase):
    def test_a_removed_sanction_gives_its_points_back_once(self):
        for kind in sc.PENALTY:
            with self.subTest(kind=kind):
                item = self.give("r" + kind, kind, at=self.clock())
                self.run_once()
                self.assertEqual(self.score(), 50 - sc.PENALTY[kind])
                item["removed"] = True
                self.run_once()
                self.run_once()
                self.assertEqual(self.score(), 50)

    def test_the_points_come_back_whole_even_when_points_count_half(self):
        item = self.give("w1", "ban")
        self.run_once()
        with self.store._connect() as conn:
            conn.execute("UPDATE members SET slow_until = ? WHERE discord = 'bad'", (self.clock() + 9e6,))
        item["removed"] = True
        self.run_once()
        self.assertEqual(self.score(), 50)

    def test_removed_before_it_was_read_costs_nothing(self):
        self.give("w1", removed=True)
        self.assertEqual(self.run_once(), 0)
        self.assertEqual(self.score(), 50)

    def test_removed_while_it_waits_leaves_the_panel(self):
        item = self.give("w1", user="21", moderator="22")
        self.run_once()
        item["removed"] = True
        self.run_once()
        self.assertEqual(self.rows("waiting"), [])
        self.assertFalse(sc.Sanctions(self.team).confirm("w1", "owner"))

    def test_the_next_warn_of_a_burst_counts_when_the_first_is_removed(self):
        first = self.give("w1")
        self.give("w2", at=self.clock() + 60)
        self.run_once()
        first["removed"] = True
        self.run_once()
        self.assertEqual(self.score(), 48)

    def test_a_sanction_missing_from_the_file_is_not_a_removal(self):
        self.give("w1")
        self.run_once()
        self.items = []
        self.run_once()
        self.assertEqual(self.score(), 48)

    def test_the_owner_gives_a_counted_one_back(self):
        self.give("w1")
        self.run_once()
        s = sc.Sanctions(self.team)
        self.assertTrue(s.give_back("w1", "owner"))
        self.assertFalse(s.give_back("w1", "owner"))
        self.run_once()
        self.assertEqual(self.score(), 50)


class ExactTests(SanctionCase):
    def set(self, name, **columns):
        with self.store._connect() as conn:
            for k, v in columns.items():
                conn.execute("UPDATE members SET %s = ? WHERE discord = ?" % k, (v, name))

    def test_a_frozen_score_is_left_alone_and_read_again_later(self):
        item = self.give("w1")
        self.set("bad", frozen=1)
        self.run_once()
        self.assertEqual((self.score(), self.rows()), (50, []))
        self.set("bad", frozen=0)
        self.run_once()
        self.assertEqual(self.score(), 48)
        item["removed"] = True
        self.run_once()
        self.assertEqual(self.score(), 50)

    def test_only_what_really_left_the_score_comes_back(self):
        self.set("bad", score=3)
        item = self.give("b1", "ban")
        self.run_once()
        self.assertEqual(self.score(), 0)
        item["removed"] = True
        self.run_once()
        self.assertEqual(self.score(), 3)

    def test_confirming_a_member_who_left_or_is_frozen_changes_nothing(self):
        self.give("w1", user="21", moderator="22")
        self.run_once()
        for column in ({"frozen": 1}, {"frozen": 0, "status": "revoked"}):
            self.set("mod", **column)
            self.assertFalse(sc.Sanctions(self.team).confirm("w1", "owner"))
            self.assertEqual(self.rows("waiting"), [("w1", "waiting")])

    def test_a_failure_in_the_middle_leaves_nothing_half_done(self):
        self.give("w1", user="21", moderator="22")
        self.run_once()
        s = sc.Sanctions(self.team)
        s._tell = lambda *a: 1 / 0
        with self.assertRaises(ZeroDivisionError):
            s.confirm("w1", "owner")
        self.assertEqual((self.score("mod"), self.rows("waiting")), (50, [("w1", "waiting")]))
        self.assertTrue(sc.Sanctions(self.team).confirm("w1", "owner"))
        self.assertEqual(self.score("mod"), 48)

    def test_a_repeat_stays_free_when_the_first_leaves_the_file(self):
        self.give("w1")
        self.give("w2", at=self.clock() + 60)
        self.run_once()
        del self.items[0]
        self.run_once()
        self.assertEqual(self.score(), 48)

    def test_removing_a_repeat_does_not_open_another_one(self):
        self.give("w1")
        w2 = self.give("w2", at=self.clock() + 60)
        self.give("w3", at=self.clock() + 90)
        self.run_once()
        w2["removed"] = True
        self.run_once()
        self.assertEqual(self.score(), 48)

    def test_removed_after_the_member_left_still_gives_back(self):
        item = self.give("w1")
        self.run_once()
        self.set("bad", status="revoked")
        item["removed"] = True
        self.run_once()
        self.assertEqual(self.score(), 50)


class OldQueueTests(SanctionCase):
    """What the old code left behind: a sanction taken in parts, #1 #2 ..."""

    def part(self, id, points, name="bad", n=1):
        self.team.add_event(name, -points, "Rule broken (ban): spam", "moderation",
                            source="sanction:%s#%d" % (id, n))

    def test_the_rest_of_a_real_one_is_written_once(self):
        self.give("b1", "ban")
        self.part("b1", 10)
        self.run_once()
        self.run_once()
        self.assertEqual(self.score(), 35)

    def test_one_given_back_by_the_owner_is_not_finished_by_the_worker(self):
        self.give("b1", "ban")
        self.part("b1", 10)
        s = sc.Sanctions(self.team)
        with self.store._connect() as conn:
            s._keep(conn, dict(sc.read_item(self.items[0]), discord="bad"), "counted")
        self.assertTrue(s.give_back("b1", "owner"))
        self.run_once()
        self.assertEqual(self.score(), 50)

    def test_nothing_more_is_taken_from_staff_the_owner_or_a_self_sanction(self):
        self.give("b1", "ban", user="21", moderator="22")
        self.give("b2", "ban", user=OWNER, moderator="22")
        self.give("b3", "ban", user="11", moderator="11")
        for id, name in (("b1", "mod"), ("b2", "chief"), ("b3", "bad")):
            self.part(id, 10, name)
        self.run_once()
        self.assertEqual([self.score(n) for n in ("mod", "chief", "bad")], [40, 40, 40])
        self.assertEqual(self.rows("waiting"), [])

    def test_what_was_counted_stays_when_a_burst_was_counted_twice(self):
        self.give("w1")
        self.give("w2", at=self.clock() + 5)
        self.part("w1", 2)
        self.part("w2", 2)
        self.run_once()
        self.assertEqual(self.score(), 46)


if __name__ == "__main__":
    unittest.main()
