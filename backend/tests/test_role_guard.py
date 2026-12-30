"""The role guard: staff roles added by hand on Discord are taken back, the person who
added them is told once, and nothing else is touched."""

import json
import unittest

from raye_site import applications as apps
from raye_site import role_guard as rg
from raye_site import team as tm

from helpers import Clock, TempDir, make_config

GUILD, BOT, OWNER = "900", "1", "2"
ACTOR, BOB, EVE = "10", "20", "30"
DEV, ADMIN, STAR, OTHER = "501", "502", "503", "599"
ROLE_NAMES = {DEV: "Raye Developer", ADMIN: "Raye Admin", STAR: "*", OTHER: "Pings"}
NAMES = {BOT: "raye-bot", OWNER: "the.owner", ACTOR: "helper", BOB: "bob", EVE: "eve", "40": "other-bot"}


class FakeDiscord:
    guild = GUILD

    def __init__(self, clock):
        self.clock = clock
        self.retry_after = 0
        self.entries, self.wears, self.sent, self.removed, self.calls = [], {}, [], [], []
        self.fail = {}              # (method, path part) -> status, used once per item
        self.closed_dms = set()
        self.next_id = 0

    def add(self, actor, target, *role_ids):
        self.next_id += 1
        self.wears.setdefault(target, set()).update(role_ids)
        snowflake = (int(self.clock() * 1000) - rg.DISCORD_EPOCH_MS + 1 << 22) + self.next_id
        self.entries.append({"id": str(snowflake), "user_id": actor, "target_id": target,
                             "changes": [{"key": "$add", "new_value": [
                                 {"id": r, "name": ROLE_NAMES[r]} for r in role_ids]}]})

    def _failure(self, method, path):
        for (m, part), statuses in self.fail.items():
            if m == method and part in path and statuses:
                return statuses.pop(0)
        return None

    def call(self, method, path, body=None, reason=None):
        self.calls.append((method, path))
        status = self._failure(method, path)
        if status is not None:
            return status, None
        if path == "/users/@me":
            return 200, {"id": BOT}
        if "/audit-logs" in path:
            after = int(path.split("after=")[1].split("&")[0])
            found = [e for e in self.entries if int(e["id"]) > after][:100]
            return 200, {"audit_log_entries": found,
                         "users": [{"id": i, "username": n, "bot": i in (BOT, "40")}
                                   for i, n in NAMES.items()]}
        if method == "DELETE":
            target, role = path.split("/members/")[1].split("/roles/")
            self.wears[target].discard(role)
            self.removed.append((target, role))
            return 204, None
        if "/members/" in path:
            target = path.rsplit("/", 1)[1]
            if target not in self.wears:
                return 404, None
            return 200, {"roles": sorted(self.wears[target])}
        if path == "/users/@me/channels":
            return 200, {"id": "dm-" + body["recipient_id"]}
        channel = path.split("/")[2]
        if channel[3:] in self.closed_dms:
            return 403, None
        self.sent.append((channel, body["content"], body["allowed_mentions"]))
        return 200, {"id": "m"}

    def dm(self, user, text):
        self.sent.append(("dm-" + user, text, None))
        return True


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.tmpctx = TempDir()
        tmp = self.tmpctx.__enter__()
        self.addCleanup(self.tmpctx.__exit__, None, None, None)
        self.clock = Clock()
        self.db = make_config(tmp).db_path
        store = apps.Store(self.db, self.clock)
        store.init()
        self.team = tm.Team(store, self.clock)
        self.team.init()
        self.discord = FakeDiscord(self.clock)
        self.conf = {"guild": GUILD, "role_guard": "on", "owner_discord_id": OWNER,
                     "roles": {"raye_developer": DEV, "admin": ADMIN},
                     "guard_extra_roles": [STAR], "team_channel": "777"}
        self.guard = self.start()

    def start(self, **conf):
        """A service (re)start; the first pass only notes where the log is now."""
        guard = rg.Guard(self.db, dict(self.conf, **conf), self.discord, self.clock)
        guard.tick()
        return guard

    def member(self, name, discord_id, roles, status="active"):
        with self.team._connect() as conn:
            conn.execute("INSERT INTO members (discord, discord_id, roles, status, joined_at)"
                         " VALUES (?,?,?,?,?)", (name, discord_id, json.dumps(roles), status, 0))

    def messages(self, channel):
        return [text for c, text, _ in self.discord.sent if c == channel]

    def test_a_role_added_by_hand_is_taken_back_and_the_actor_told_once(self):
        self.discord.add(ACTOR, BOB, DEV)
        self.guard.tick()
        self.guard.tick()
        self.assertEqual(self.discord.removed, [(BOB, DEV)])
        [text] = self.messages("dm-" + ACTOR)
        for part in ("Raye Developer", "bob", "Team Panel", rg.PANEL):
            self.assertIn(part, text)
        self.assertEqual(len(self.discord.sent), 1)         # nothing to bob

    def test_the_first_start_ignores_the_past(self):
        self.discord.add(ACTOR, BOB, DEV)
        with self.team._connect() as conn:
            conn.execute("DELETE FROM role_guard_state")
        self.clock.advance(10 ** 9)
        self.start().tick()
        self.assertEqual((self.discord.removed, self.discord.sent), ([], []))

    def test_what_the_panel_gives_stays(self):
        self.member("bob", BOB, ["discord:raye_developer"])
        self.member("eve", None, ["discord:raye_developer"])        # matched by name
        self.discord.add(ACTOR, BOB, DEV)
        self.discord.add(ACTOR, EVE, DEV)
        self.discord.add(ACTOR, BOB, OTHER)                         # not guarded
        self.guard.tick()
        self.assertEqual((self.discord.removed, self.discord.sent), ([], []))

    def test_a_pending_panel_grant_counts(self):
        self.member("bob", BOB, [])
        with self.team._connect() as conn:
            self.team._queue(conn, "bob", "discord", "raye_developer", "add")
        self.discord.add(ACTOR, BOB, DEV)
        self.guard.tick()
        self.assertEqual(self.discord.removed, [])

    def test_a_revoked_member_and_a_suspended_role_are_not_entitled(self):
        self.member("bob", BOB, ["discord:raye_developer"], status="revoked")
        self.member("eve", EVE, ["site:developer"])
        self.discord.add(ACTOR, BOB, DEV)
        self.discord.add(ACTOR, EVE, DEV)
        self.guard.tick()
        self.assertEqual(sorted(self.discord.removed), [(BOB, DEV), (EVE, DEV)])

    def test_the_owner_as_target_keeps_it_but_as_actor_is_told(self):
        self.discord.add(ACTOR, OWNER, STAR)
        self.discord.add(OWNER, BOB, STAR)
        self.guard.tick()
        self.assertEqual(self.discord.removed, [(BOB, STAR)])
        self.assertEqual(len(self.messages("dm-" + OWNER)), 1)

    def test_our_own_bot_is_the_panel_worker(self):
        self.discord.add(BOT, BOB, ADMIN)
        self.guard.tick()
        self.assertEqual(self.discord.removed, [])

    def test_several_roles_in_one_try_are_one_message(self):
        self.discord.add(ACTOR, BOB, DEV, ADMIN)
        self.discord.add(ACTOR, BOB, STAR)
        self.guard.tick()
        self.assertEqual(len(self.discord.removed), 3)
        [text] = self.messages("dm-" + ACTOR)
        self.assertIn("Raye Developer, Raye Admin, *", text)

    def test_a_bot_actor_and_closed_dms_go_to_the_team_channel(self):
        self.discord.closed_dms.add(ACTOR)
        self.discord.add("40", BOB, DEV)
        self.discord.add(ACTOR, EVE, DEV)
        self.guard.tick()
        self.assertEqual([(c, m["users"]) for c, _, m in self.discord.sent],
                         [("777", ["40"]), ("777", [ACTOR])])
        self.assertTrue(self.discord.sent[0][1].startswith("<@40> "))
        self.assertNotIn(("POST", "/channels/dm-40/messages"), self.discord.calls)

    def test_history_is_written_for_a_member(self):
        self.member("bob", BOB, [])
        self.discord.add(ACTOR, BOB, ADMIN)
        self.guard.tick()
        with self.team._connect() as conn:
            [row] = conn.execute("SELECT points, by, reason FROM member_events").fetchall()
        self.assertEqual((row["points"], row["by"]), (0, "role-guard"))
        self.assertIn("Raye Admin", row["reason"])

    def test_a_restart_does_not_act_twice(self):
        self.discord.add(ACTOR, BOB, DEV)
        self.guard.tick()
        self.discord.wears[BOB].add(DEV)        # given again by the panel since
        self.start().tick()
        self.assertEqual((len(self.discord.removed), len(self.discord.sent)), (1, 1))

    def test_a_restart_in_the_middle_finishes_and_tells_once(self):
        self.discord.add(ACTOR, BOB, DEV, ADMIN)
        self.discord.fail[("DELETE", "/roles/" + ADMIN)] = [0]
        self.guard.tick()
        self.assertEqual(self.discord.sent, [])
        guard = self.start()
        guard.tick()
        self.assertEqual(self.discord.removed, [(BOB, DEV), (BOB, ADMIN)])
        [text] = self.messages("dm-" + ACTOR)
        self.assertIn("Raye Developer, Raye Admin", text)

    def test_a_stop_right_after_the_message_never_sends_a_second_one(self):
        send = self.guard._send

        def send_then_die(*args):
            send(*args)
            raise KeyboardInterrupt

        self.guard._send = send_then_die
        self.discord.add(ACTOR, BOB, DEV)
        with self.assertRaises(KeyboardInterrupt):
            self.guard.tick()
        self.start().tick()
        self.assertEqual(len(self.messages("dm-" + ACTOR)), 1)

    def test_the_panel_giving_it_meanwhile_stops_the_retry(self):
        self.discord.add(ACTOR, BOB, DEV)
        self.discord.fail[("DELETE", "/roles/")] = [500]
        self.guard.tick()
        self.member("bob", BOB, ["discord:raye_developer"])
        self.guard.tick()
        self.assertEqual((self.discord.removed, self.discord.sent), ([], []))

    def test_an_unreachable_discord_skips_nothing(self):
        self.discord.add(ACTOR, BOB, DEV)
        self.discord.add(ACTOR, EVE, DEV)
        self.discord.fail = {("GET", "/audit-logs"): [0], ("GET", "/members/" + BOB): [429]}
        with self.assertRaises(rg.Retry):
            self.guard.tick()
        self.guard.tick()
        self.assertEqual(self.discord.removed, [(EVE, DEV)])
        self.guard.tick()
        self.assertEqual(self.discord.removed, [(EVE, DEV), (BOB, DEV)])
        self.assertEqual(len(self.messages("dm-" + ACTOR)), 2)

    def test_a_rate_limited_message_is_sent_later_and_only_once(self):
        self.discord.add(ACTOR, BOB, DEV)
        self.discord.fail[("POST", "/channels/dm-")] = [429]
        self.guard.tick()
        self.guard.tick()
        self.guard.tick()
        self.assertEqual(len(self.messages("dm-" + ACTOR)), 1)
        self.assertEqual(len(self.discord.removed), 1)

    def test_a_role_the_bot_cannot_take_is_not_claimed(self):
        self.discord.add(ACTOR, BOB, STAR)
        self.discord.fail[("DELETE", "/roles/")] = [403]
        self.guard.tick()
        self.assertEqual(self.messages("dm-" + ACTOR), [])
        self.assertEqual(len(self.messages("dm-" + OWNER)), 1)

    def test_more_than_five_a_minute_pauses_and_tells_the_owner_once(self):
        targets = [str(100 + i) for i in range(8)]
        for t in targets:
            self.discord.add(ACTOR, t, DEV)
        self.guard.tick()
        self.assertEqual(len(self.discord.removed), 5)
        self.clock.advance(61)
        self.start().tick()                     # the pause survives a restart
        self.assertEqual(len(self.discord.removed), 5)
        self.assertEqual(len(self.messages("dm-" + OWNER)), 1)
        self.clock.advance(rg.PAUSE)
        self.guard.tick()
        self.assertEqual(len(self.discord.removed), 8)
        self.assertEqual(len(self.messages("dm-" + ACTOR)), 8)

    def test_watch_is_the_default_and_changes_nothing(self):
        del self.conf["role_guard"]
        guard = self.start()
        self.discord.add(ACTOR, BOB, DEV)
        with self.assertLogs("raye-role-guard", "INFO") as logs:
            guard.tick()
        self.assertIn("would take", logs.output[0])
        self.assertEqual((self.discord.removed, self.discord.sent), ([], []))
        self.start(role_guard="on").tick()      # nothing old is acted on later
        self.assertEqual(self.discord.removed, [])

    def test_off_asks_discord_nothing_and_on_starts_from_then(self):
        guard = self.start(role_guard="off")
        self.discord.calls.clear()
        self.discord.add(ACTOR, BOB, DEV)
        guard.tick()
        self.assertEqual(self.discord.calls, [])
        self.clock.advance(10 ** 9)
        self.start().tick()
        self.assertEqual(self.discord.removed, [])

    def test_the_loop_outlives_any_error(self):
        class Stop(BaseException):
            pass

        naps = []

        def sleep(seconds):
            naps.append(seconds)
            if len(naps) == 2:
                raise Stop()

        self.guard.tick = lambda: (_ for _ in ()).throw(RuntimeError("boom"))
        self.discord.retry_after = 42
        with self.assertRaises(Stop):
            rg.run(self.guard, sleep)
        self.assertEqual(naps, [42, rg.POLL])


if __name__ == "__main__":
    unittest.main()
