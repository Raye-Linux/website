"""Tests for mandatory Raye account on applications, email auto-detection,
anti-ban-evasion (keyed IP hash + account_id + verified email), zero-tracker
Raye Linux Trust Score, automatic same-email linking, self-service linking
with different email support, and the mandatory account migration campaign."""

import base64
import contextlib
import http.client
import io
import dataclasses
import json
import os
import sqlite3
import unittest
import urllib.parse
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from helpers import Clock, TempDir, make_config
from raye_site import admin, applications, grants, reviews, server, team, team_mail
from raye_site.store import Store

GOOD_WHY = "I use Raye Linux daily and want to test updates, report bugs clearly and help others."
GOOD_SKILLS = "ThinkPad T14 with Raye Linux, comfortable reading journalctl and testing betas."
HATE_WHY = "To burn the Jews and enslave the N. I want power in your server to do that."


def b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def make_site_ticket(key: Ed25519PrivateKey, state: str, *, sub="acc-0001-1111-2222-333333333333",
                     name="Alice", email="alice@example.org", raye_os=None, now=1_770_000_000):
    import secrets
    payload = {
        "aud": reviews.AUDIENCE,
        "sub": sub,
        "name": name,
        "email": email,
        "state": state,
        "iat": int(now),
        "exp": int(now) + 120,
        "nonce": secrets.token_hex(12),
    }
    if raye_os is not None:
        payload["raye_os"] = raye_os
    body = b64u(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = key.sign((reviews.PREFIX + body).encode("ascii"))
    return "rc1.%s.%s" % (body, b64u(sig))


class FakeDiscordOpener:
    def __init__(self, uid="554847371561926667", username="alice_dev"):
        self.uid, self.username = uid, username

    def open(self, req, timeout=10):
        from raye_site import join_oauth
        if req.full_url == join_oauth.DISCORD_TOKEN:
            return io.BytesIO(json.dumps({"access_token": "tok"}).encode())
        if req.full_url == join_oauth.DISCORD_ME:
            return io.BytesIO(json.dumps({"id": self.uid, "username": self.username}).encode())
        raise AssertionError(req.full_url)


class FakeInternalAccount:
    def __init__(self, accounts=None, statuses=None):
        self.accounts = accounts or {}   # email -> {"exists": bool, "suspended": bool}
        self.statuses = statuses or {}   # account_id -> {"exists": bool, "email_verified": bool, "suspended": bool}
        self.calls = []

    def ready(self):
        return True

    def check_email(self, email):
        self.calls.append(("check_email", email))
        return self.accounts.get(email.lower(), {"exists": False, "suspended": False})

    def check_status(self, account_id):
        self.calls.append(("check_status", account_id))
        return self.statuses.get(account_id, {"exists": True, "email_verified": True, "suspended": False})


class BaseHTTPTest(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(TempDir())
        self.clock = Clock(1_770_000_000)
        self.key = Ed25519PrivateKey.generate()
        pub_path = Path(self.tmp) / "site-ticket.pub"
        pub_path.write_text(b64u(self.key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)) + "\n")
        disc_env = Path(self.tmp) / "discord-oauth.env"
        disc_env.write_text("DISCORD_CLIENT_ID=disc-id\nDISCORD_CLIENT_SECRET=disc-secret\n")
        tok_path = Path(self.tmp) / "team-internal-token"
        tok_path.write_text("secret-internal-token-0123456789abcdef\n")
        hmac_path = Path(self.tmp) / "ip-hmac.key"
        hmac_path.write_text("hmac-key-for-tests-0123456789abcdef\n")

        self.cfg = make_config(
            self.tmp,
            site_ticket_key_paths=(str(pub_path),),
            discord_oauth_paths=(str(disc_env),),
            team_internal_token_paths=(str(tok_path),),
            ip_hmac_key_paths=(str(hmac_path),),
            oauth_base_url="https://www.rayelinux.com",
            site_url="https://www.rayelinux.com",
            latest_raye_version="1.0.26",
            trusted_proxies=("127.0.0.1",),
            team_internal_ips=("127.0.0.1", "192.168.8.219"),
        )
        self.app = server.App(self.cfg, Store(self.cfg.db_path, self.clock), None, self.clock)
        self.app.join.background = False
        self.app.team_mail.soon = lambda: None
        self.app.join_oauth.opener = FakeDiscordOpener()
        self.app.moderator.ai = lambda a: ("approve", "clean")
        self.internal_accounts = FakeInternalAccount()
        self.app.account_internal = self.internal_accounts

    def request(self, method, path, body=None, headers=None, form=None, ip="203.0.113.10"):
        hdrs = {"Host": "www.rayelinux.com", "Connection": "close", "X-Real-IP": ip}
        hdrs.update(headers or {})
        raw = b""
        if body is not None:
            raw = json.dumps(body).encode()
            hdrs["Content-Type"] = "application/json"
            hdrs["Content-Length"] = str(len(raw))
        elif form is not None:
            raw = urllib.parse.urlencode(form).encode()
            hdrs["Content-Type"] = "application/x-www-form-urlencoded"
            hdrs["Content-Length"] = str(len(raw))
        head = f"{method} {path} HTTP/1.1\r\n" + "".join(
            f"{k}: {v}\r\n" for k, v in hdrs.items()) + "\r\n"
        out = io.BytesIO()
        conn = Mock()
        conn.makefile.return_value = io.BytesIO(head.encode() + raw)
        conn.sendall.side_effect = out.write
        server.Handler(conn, ("127.0.0.1", 1), SimpleNamespace(app=self.app))
        out.seek(0)
        with closing(http.client.HTTPResponse(Mock(**{"makefile.return_value": out}))) as r:
            r.begin()
            return r.status, r.headers, r.read()

    def link_discord(self, uid="554847371561926667", username="alice_dev", ret="/en/join/beta/"):
        self.app.join_oauth.opener = FakeDiscordOpener(uid=uid, username=username)
        _, h, _ = self.request("GET", "/api/oauth/discord/start?return=" + ret)
        cookie = h.get("Set-Cookie").split(";", 1)[0]
        state = urllib.parse.parse_qs(urllib.parse.urlsplit(h.get("Location")).query)["state"][0]
        _, cb, _ = self.request("GET", f"/api/oauth/discord/callback?code=c&state={state}",
                                headers={"Cookie": cookie})
        self.assertIn("oauth=discord", cb.get("Location"))
        return cookie

    def sign_in_raye(self, *, sub="acc-0001-1111-2222-333333333333", name="Alice",
                     email="alice@example.org", raye_os=None, ret="/en/join/beta/",
                     screen=None, prefill=None):
        q = {"return": ret}
        if screen:
            q["screen"] = screen
        if prefill:
            q["email"] = prefill
        _, h, _ = self.request("GET", "/api/site/auth/start?" + urllib.parse.urlencode(q))
        loc = h.get("Location")
        state = urllib.parse.parse_qs(urllib.parse.urlsplit(loc).query)["state"][0]
        cookies = "; ".join(c.split(";", 1)[0] for c in h.get_all("Set-Cookie"))
        ticket = make_site_ticket(self.key, state, sub=sub, name=name, email=email,
                                  raye_os=raye_os, now=self.clock())
        st, sh, body = self.request("POST", "/api/site/auth/session", body={"ticket": ticket},
                                    headers={"Cookie": cookies})
        self.assertEqual(st, 200, body)
        sess = [c.split(";", 1)[0] for c in sh.get_all("Set-Cookie")
                if c.startswith(reviews.SESSION_COOKIE + "=")][0]
        return sess, loc, json.loads(body)

    def add_test_member(self, discord, role, *, discord_id=None, email=None, account_id=None, lang="en"):
        if email:
            self.app.team.add_member(discord, email, role, "owner", lang=lang)
            if discord_id:
                with closing(self.app.team._connect()) as conn, conn:
                    conn.execute("UPDATE members SET discord_id = ? WHERE discord = ?", (discord_id, discord))
        else:
            # Discord-only member (no email), matching production import_existing rows
            self.app.team.import_existing({"members": [{
                "discord": discord, "discord_id": discord_id, "role": role,
                "granted": [role], "start_score": 40,
            }]})
        if account_id:
            self.app.team.link_account(discord, account_id, email=email)
        return self.app.team.member(discord)

    def join_payload(self, **over):
        d = {
            "role": "beta",
            "lang": "en",
            "email": "spoofed@example.com",
            "discord": "spoofed_discord",
            "languages": "English, French",
            "skills": GOOD_SKILLS,
            "why": GOOD_WHY,
            "consent": True, "verify_consent": True,
        }
        d.update(over)
        return d


class MandatoryJoinAndCheckTests(BaseHTTPTest):
    def test_join_requires_raye_account_and_stores_verified_identity_and_raye_os(self):
        disc_cookie = self.link_discord()

        # Without Raye Account session -> refused with account_link
        st, _, body = self.request("POST", "/api/join", body=self.join_payload(),
                                   headers={"Cookie": disc_cookie})
        self.assertEqual(st, 400)
        self.assertEqual(json.loads(body)["error"], "account_link")
        self.assertEqual(self.app.join.store.list(), [])

        # Sign in with Raye Account carrying email + active up-to-date Raye Linux PC
        raye_os = {"devices": 1, "last_seen": int(self.clock()) - 3600, "version": "1.0.26"}
        site_cookie, loc, sess_reply = self.sign_in_raye(
            sub="11111111-2222-3333-4444-555555555555",
            name="Alice",
            email="real.alice@example.org",
            raye_os=raye_os,
            ret="/en/join/beta/",
            screen="signup",
            prefill="Real.Alice@Example.org",
        )
        self.assertIn("screen=signup", loc)
        self.assertIn("email=real.alice%40example.org", loc)
        self.assertEqual(sess_reply["return"], "/en/join/beta/")

        # /api/site/me exposes linked account + email + raye_os + require_account
        st, _, me_raw = self.request("GET", "/api/site/me", headers={"Cookie": site_cookie})
        self.assertEqual(st, 200)
        me = json.loads(me_raw)
        self.assertTrue(me["signed_in"])
        self.assertEqual(me["account_id"], "11111111-2222-3333-4444-555555555555")
        self.assertEqual(me["email"], "real.alice@example.org")
        self.assertEqual(me["raye_os"]["version"], "1.0.26")
        self.assertTrue(me["require_account"])

        # Submit with BOTH Discord + Raye Account -> accepted!
        both = f"{disc_cookie}; {site_cookie}"
        st, _, body = self.request("POST", "/api/join", body=self.join_payload(),
                                   headers={"Cookie": both}, ip="198.51.100.42")
        self.assertEqual(st, 200, body)
        ref = json.loads(body)["reference"]
        row = self.app.join.store.get(ref)
        # Authoritative values from signed ticket & OAuth, NEVER spoofed payload!
        self.assertEqual(row["account_id"], "11111111-2222-3333-4444-555555555555")
        self.assertEqual(row["email"], "real.alice@example.org")
        self.assertEqual(row["discord"], "alice_dev")
        self.assertEqual(row["discord_id"], "554847371561926667")
        # Keyed HMAC hash, NEVER raw IP
        self.assertEqual(len(row["ip_hash"]), 64)
        self.assertNotIn("198.51.100.42", row["ip_hash"])
        # raye_os persisted and counted in starting Trust Score
        self.assertEqual(json.loads(row["raye_os"])["version"], "1.0.26")
        score, breakdown = team.start_score(row, latest_version="1.0.26", clock=self.clock)
        joined = " | ".join(breakdown)
        self.assertIn("Raye account linked", joined)
        self.assertIn("Active Raye Linux PC", joined)
        self.assertIn("Raye Linux up to date", joined)
        self.assertGreaterEqual(score, 40)

    def test_suspended_raye_account_is_refused_on_join(self):
        disc_cookie = self.link_discord()
        sub = "99999999-2222-3333-4444-555555555555"
        self.internal_accounts.statuses[sub] = {
            "exists": True, "email_verified": True, "suspended": True
        }
        site_cookie, _, _ = self.sign_in_raye(sub=sub, email="banned@example.org")
        st, _, body = self.request("POST", "/api/join", body=self.join_payload(),
                                   headers={"Cookie": f"{disc_cookie}; {site_cookie}"})
        self.assertEqual(st, 400)
        self.assertEqual(json.loads(body)["error"], "not_accepted")
        self.assertEqual(self.app.join.store.list(), [])

    def test_account_check_needs_no_discord_never_tells_who_has_an_account_and_rate_limits(self):
        # Discord is optional: without it the check still answers
        st, _, body = self.request("POST", "/api/join/account-check",
                                   body={"email": "known@example.org", "return": "/en/join/beta/"})
        self.assertEqual(st, 200)
        # unless the owner turns "required" back on
        self.app.config = dataclasses.replace(self.app.config, join_require_discord="1")
        st, _, body = self.request("POST", "/api/join/account-check",
                                   body={"email": "known@example.org", "return": "/en/join/beta/"})
        self.assertEqual(st, 400)
        self.assertEqual(json.loads(body)["error"], "discord_link")
        self.app.config = dataclasses.replace(self.app.config, join_require_discord="0")

        disc_cookie = self.link_discord()
        self.internal_accounts.accounts["known@example.org"] = {"exists": True, "suspended": False}
        self.internal_accounts.accounts["bad@example.org"] = {"exists": True, "suspended": True}

        # Existing, missing or suspended: the same answer, so the check is no
        # oracle for who has a Raye account; the account server is not asked.
        for typed in ("Known@Example.org", "newcomer@example.org", "bad@example.org"):
            st, _, body = self.request("POST", "/api/join/account-check",
                                       body={"email": typed, "return": "/rejoindre/beta-privee/", "lang": "fr"},
                                       headers={"Cookie": disc_cookie})
            self.assertEqual(st, 200, body)
            d = json.loads(body)
            self.assertTrue(d["ok"])
            self.assertIsNone(d["exists"])
            self.assertIn("/api/site/auth/start?return=/rejoindre/beta-privee/&email=", d["signin_url"])
            self.assertIn("screen=signup", d["signup_url"])
        self.assertEqual([c for c in self.internal_accounts.calls if c[0] == "check_email"], [])

        # Rate limit fires after 10 checks in 10 minutes
        self.app.account_internal = self.internal_accounts
        statuses = []
        for i in range(12):
            s, _, _ = self.request("POST", "/api/join/account-check",
                                   body={"email": f"u{i}@example.org", "return": "/en/join/beta/"},
                                   headers={"Cookie": disc_cookie})
            statuses.append(s)
        self.assertIn(429, statuses)


class AntiBanEvasionTests(BaseHTTPTest):
    def test_blocked_application_blocks_by_ip_hash_ipv6_64_account_id_and_verified_email_only(self):
        # First attacker submits hateful app from IPv6 2001:db8:abcd:1234::1
        disc1 = self.link_discord(uid="100000000000000001", username="bad_actor")
        site1, _, _ = self.sign_in_raye(sub="aaaaaaaa-1111-1111-1111-111111111111",
                                        email="attacker@example.org")
        st, _, body = self.request("POST", "/api/join", body=self.join_payload(why=HATE_WHY),
                                   headers={"Cookie": f"{disc1}; {site1}"},
                                   ip="2001:db8:abcd:1234::1")
        self.assertEqual(st, 400)
        self.assertEqual(json.loads(body)["error"], "not_accepted")
        self.assertEqual(len(self.app.join.store.list()), 1)

        # 1. Evader creates new Discord + new Raye Account, but applies from SAME IPv6 /64 -> BLOCKED!
        disc2 = self.link_discord(uid="100000000000000002", username="evader_ip")
        site2, _, _ = self.sign_in_raye(sub="bbbbbbbb-2222-2222-2222-222222222222",
                                        email="evader1@example.org")
        st, _, body = self.request("POST", "/api/join", body=self.join_payload(),
                                   headers={"Cookie": f"{disc2}; {site2}"},
                                   ip="2001:db8:abcd:1234::9999")
        self.assertEqual(st, 400)
        self.assertEqual(json.loads(body)["error"], "not_accepted")
        self.assertEqual(len(self.app.join.store.list()), 1)

        # 2. Evader uses new IP + new Discord, but SAME account_id -> BLOCKED!
        disc3 = self.link_discord(uid="100000000000000003", username="evader_acc")
        st, _, body = self.request("POST", "/api/join", body=self.join_payload(),
                                   headers={"Cookie": f"{disc3}; {site1}"},
                                   ip="198.51.100.77")
        self.assertEqual(st, 400)
        self.assertEqual(json.loads(body)["error"], "not_accepted")

        # 3. Evader uses new IP + new Discord + recreated account_id with SAME verified email -> BLOCKED!
        disc4 = self.link_discord(uid="100000000000000004", username="evader_email")
        site4, _, _ = self.sign_in_raye(sub="cccccccc-3333-3333-3333-333333333333",
                                        email="ATTACKER@example.org")
        st, _, body = self.request("POST", "/api/join", body=self.join_payload(),
                                   headers={"Cookie": f"{disc4}; {site4}"},
                                   ip="198.51.100.88")
        self.assertEqual(st, 400)
        self.assertEqual(json.loads(body)["error"], "not_accepted")

        # 4. Unverified email_verified=False MUST NOT trigger email block, AND a legacy
        #    unverified blocked row (account_id IS NULL) MUST NOT lock out a real victim!
        self.assertFalse(self.app.join.store.blocked_person(
            discord_id="999", email="attacker@example.org", email_verified=False))
        self.assertTrue(self.app.join.store.blocked_person(
            discord_id="999", email="attacker@example.org", email_verified=True))
        legacy_ref, _ = self.app.join.store.add({
            "role": "beta", "lang": "en", "email": "innocent.victim@example.org",
            "discord": "legacy_troll", "languages": "en", "skills": GOOD_SKILLS, "why": HATE_WHY,
        })
        self.app.join.store.block(legacy_ref, "hate")
        self.assertFalse(self.app.join.store.blocked_person(
            discord_id="998", email="innocent.victim@example.org", email_verified=True))

        # 5. After 30 days, IP hash expires and purge() scrubs ip_hash on ALL old rows (even approved)
        disc_ok = self.link_discord(uid="100000000000000009", username="good_user")
        site_ok, _, _ = self.sign_in_raye(sub="dddddddd-4444-4444-4444-444444444444",
                                          email="good@example.org")
        st, _, body = self.request("POST", "/api/join", body=self.join_payload(),
                                   headers={"Cookie": f"{disc_ok}; {site_ok}"},
                                   ip="198.51.100.99")
        self.assertEqual(st, 200)
        ok_ref = json.loads(body)["reference"]
        self.app.staff.act(ok_ref, "accepted", "owner")
        self.assertIsNotNone(self.app.join.store.get(ok_ref)["ip_hash"])

        self.clock.advance(applications.KEEP_DECIDED + 10)
        # IP hash no longer blocks after 30 days
        h_bad = applications.hash_ip(self.app.ip_hmac_key, "2001:db8:abcd:1234::/64")
        self.assertFalse(self.app.join.store.blocked_person(ip_hash=h_bad))
        self.app.join.store.purge()
        # Approved row kept, but its ip_hash is scrubbed to NULL!
        self.assertIsNone(self.app.join.store.get(ok_ref)["ip_hash"])


class RayeOsTrustScoreTests(BaseHTTPTest):
    def test_version_parsing_order(self):
        ordered = ["1.0~rc1", "1.0~rc3", "1.0", "1.0.2", "1.0.14", "1.0.24.1", "1.0.25", "1.0.26", "2.0"]
        parsed = [team.parse_raye_version(v) for v in ordered]
        self.assertEqual(parsed, sorted(parsed))
        self.assertIsNone(team.parse_raye_version("not-a-version"))

    def test_raye_os_sync_awards_active_uptodate_and_capped_upgrades_without_double_counting(self):
        # Create member via application WITHOUT raye_os first
        bob_uuid = "00000000-0000-4000-8000-0000000000b0"
        self.add_test_member("bob_tester", "beta", discord_id="222",
                             email="bob@example.org", account_id=bob_uuid)
        base_score = self.app.team.member("bob_tester")["score"]

        hdrs = {"Authorization": "Bearer secret-internal-token-0123456789abcdef"}
        now = int(self.clock())

        # Unauthorized call is stealth-rejected with 404 (bad token OR untrusted IP)
        st, _, _ = self.request("POST", "/api/team/internal/raye-os",
                                body={"latest_version": "1.0.26", "items": []},
                                ip="192.168.8.219")
        self.assertEqual(st, 404)
        st, _, _ = self.request("POST", "/api/team/internal/raye-os", headers=hdrs,
                                body={"latest_version": "1.0.26", "items": []},
                                ip="203.0.113.10")
        self.assertEqual(st, 404)

        # First sync: active PC on 1.0.24 (not up to date vs 1.0.26) -> +5 active only
        st, _, body = self.request("POST", "/api/team/internal/raye-os", headers=hdrs,
                                   ip="192.168.8.219", body={
            "latest_version": "1.0.26",
            "items": [{"discord": "bob_tester", "devices": 1,
                       "last_seen": now - 600, "version": "1.0.24"}],
        })
        self.assertEqual(st, 200, body)
        self.assertEqual(self.app.team.member("bob_tester")["score"], base_score + 5)

        # Duplicate sync with same version -> 0 extra points
        st, _, _ = self.request("POST", "/api/team/internal/raye-os", headers=hdrs,
                                ip="192.168.8.219", body={
            "latest_version": "1.0.26",
            "items": [{"discord": "bob_tester", "devices": 1,
                       "last_seen": now - 300, "version": "1.0.24"}],
        })
        self.assertEqual(self.app.team.member("bob_tester")["score"], base_score + 5)

        # Upgrade 1 (1.0.24 -> 1.0.26, now up to date!) -> +5 up to date + +2 upgrade = +7
        st, _, _ = self.request("POST", "/api/team/internal/raye-os", headers=hdrs,
                                ip="192.168.8.219", body={
            "latest_version": "1.0.26",
            "items": [{"discord": "bob_tester", "devices": 1,
                       "last_seen": now - 60, "version": "1.0.26"}],
        })
        self.assertEqual(self.app.team.member("bob_tester")["score"], base_score + 12)

        # Downgrade (1.0.26 -> 1.0.25) -> 0 points
        self.request("POST", "/api/team/internal/raye-os", headers=hdrs,
                     ip="192.168.8.219", body={
            "latest_version": "1.0.26",
            "items": [{"discord": "bob_tester", "devices": 1,
                       "last_seen": now, "version": "1.0.25"}],
        })
        self.assertEqual(self.app.team.member("bob_tester")["score"], base_score + 12)

        # Upgrades 2, 3, and 4 -> +2, +2, then CAPPED at 3 upgrades (+0 on 4th!)
        for ver, expected_delta in [("1.0.27", 14), ("1.0.28", 16), ("1.0.29", 16)]:
            self.request("POST", "/api/team/internal/raye-os", headers=hdrs,
                         ip="192.168.8.219", body={
                "latest_version": ver,
                "items": [{"discord": "bob_tester", "devices": 1,
                           "last_seen": now, "version": ver}],
            })
            self.assertEqual(self.app.team.member("bob_tester")["score"], base_score + expected_delta)

        # Exposed in member() for Staff Panel
        info = self.app.team.member("bob_tester")
        self.assertEqual(info["raye_os"]["version"], "1.0.29")
        self.assertTrue(info["raye_os"]["active"])
        self.assertTrue(info["raye_os"]["uptodate"])

    def test_no_double_counting_between_start_score_and_continuous_sync(self):
        disc = self.link_discord(uid="777", username="carol_os")
        now = int(self.clock())
        carol_uuid = "00000000-0000-4000-8000-000000000c01"
        site, _, _ = self.sign_in_raye(
            sub=carol_uuid, name="Carol", email="carol@example.org",
            raye_os={"devices": 1, "last_seen": now - 600, "version": "1.0.26"},
        )
        st, _, body = self.request("POST", "/api/join", body=self.join_payload(),
                                   headers={"Cookie": f"{disc}; {site}"})
        self.assertEqual(st, 200, body)
        ref = json.loads(body)["reference"]
        self.app.staff.act(ref, "accepted", "owner")
        start = self.app.team.member("carol_os")["score"]
        # Continuous sync with the same active up-to-date 1.0.26 MUST add 0 points!
        self.app.team.record_raye_os("carol_os", 1, now - 60, "1.0.26", latest_version="1.0.26")
        self.assertEqual(self.app.team.member("carol_os")["score"], start)
        # Real upgrade to 1.0.27 adds +2!
        self.app.team.record_raye_os("carol_os", 1, now, "1.0.27", latest_version="1.0.27")
        self.assertEqual(self.app.team.member("carol_os")["score"], start + 2)


class AutoLinkSelfLinkAndCampaignTests(BaseHTTPTest):
    def test_auto_link_by_same_email_links_members_and_applications_and_resyncs_badges(self):
        # Member added with email, unlinked, with a failed badge (tries=20)
        self.add_test_member("4md7", "developer", discord_id="333",
                             email="xylarinc@proton.me")
        with closing(self.app.team._connect()) as conn, conn:
            conn.execute("UPDATE grants SET tries = 20 WHERE discord = '4md7' AND kind = 'badge'")
        # Also an unlinked application with the same email
        app_ref, _ = self.app.join.store.add({
            "role": "developer", "lang": "en", "email": "xylarinc@proton.me",
            "discord": "4md7", "languages": "English", "skills": GOOD_SKILLS,
            "why": GOOD_WHY, "github": "4md7", "links": "https://github.com/4md7/x",
        })

        hdrs = {"Authorization": "Bearer secret-internal-token-0123456789abcdef"}
        st, _, raw = self.request("GET", "/api/team/internal/unlinked", headers=hdrs,
                                  ip="192.168.8.219")
        self.assertEqual(st, 200)
        data = json.loads(raw)
        self.assertEqual([m["discord"] for m in data["members"]], ["4md7"])
        self.assertEqual(data["applications"], ["xylarinc@proton.me"])

        # Link member -> links member, links matching application, resets tries=0 on badges!
        acc_4md7 = "00000000-0000-4000-8000-000000004dd7"
        st, _, _ = self.request("POST", "/api/team/internal/link", headers=hdrs,
                                ip="192.168.8.219",
                                body={"discord": "4md7", "account_id": acc_4md7})
        self.assertEqual(st, 200)
        self.assertEqual(self.app.team.member("4md7")["account_id"], acc_4md7)
        self.assertEqual(self.app.join.store.get(app_ref)["account_id"], acc_4md7)
        with closing(self.app.team._connect()) as conn:
            tries = [r[0] for r in conn.execute(
                "SELECT tries FROM grants WHERE discord = '4md7' AND kind = 'badge' AND state = 'pending'")]
        self.assertTrue(tries and all(t == 0 for t in tries))

        # Standalone link-application for a non-member applicant
        app2, _ = self.app.join.store.add({
            "role": "beta", "lang": "fr", "email": "pending@example.org",
            "discord": "pending_user", "languages": "fr", "skills": GOOD_SKILLS, "why": GOOD_WHY,
        })
        acc_pend = "00000000-0000-4000-8000-00000000a002"
        st, _, raw = self.request("POST", "/api/team/internal/link-application", headers=hdrs,
                                  ip="192.168.8.219",
                                  body={"email": "pending@example.org", "account_id": acc_pend})
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(raw)["linked"], 1)
        self.assertEqual(self.app.join.store.get(app2)["account_id"], acc_pend)

    def test_self_service_link_supports_different_email_and_blocks_duplicate_account(self):
        taken_uuid = "00000000-0000-4000-8000-000000000002"
        one_uuid = "00000000-0000-4000-8000-000000000001"
        self.add_test_member("member_one", "developer", discord_id="444",
                             email="old@example.org")
        self.add_test_member("member_two", "beta", discord_id="555",
                             email="two@example.org", account_id=taken_uuid)

        tok = self.app.team.issue_link_token("member_one")

        # GET with ?t= does NOT consume token (safe against link scanners), sets HttpOnly cookie
        st, h, html = self.request("GET", f"/api/team/link-account?t={tok}")
        self.assertEqual(st, 200)
        self.assertIn(b"member_one", html)
        self.assertIn(b"old@example.org", html)
        self.assertIn(b"screen=signup", html)
        link_cookie = [c.split(";", 1)[0] for c in h.get_all("Set-Cookie")
                       if c.startswith("raye_link_token=")][0]
        # Second GET still valid!
        self.assertIsNotNone(self.app.team.check_link_token(tok))

        # Member signs in with an account already belonging to member_two -> 409 Conflict!
        taken_cookie, _, _ = self.sign_in_raye(sub=taken_uuid, name="Two",
                                               email="two@example.org", ret="/api/team/link-account")
        st, _, html = self.request("POST", "/api/team/link-account",
                                   form={"action": "confirm"},
                                   headers={"Cookie": f"{link_cookie}; {taken_cookie}"})
        self.assertEqual(st, 409)
        self.assertIsNone(self.app.team.member("member_one")["account_id"])
        # Token still valid so member_one can switch to their own account!
        self.assertIsNotNone(self.app.team.check_link_token(tok))

        # Member signs in with their own Raye Account under a DIFFERENT email -> confirm screen shows both emails
        diff_cookie, _, _ = self.sign_in_raye(sub=one_uuid, name="Member One",
                                              email="different.new@example.org",
                                              ret="/api/team/link-account")
        st, _, html = self.request("GET", "/api/team/link-account",
                                   headers={"Cookie": f"{link_cookie}; {diff_cookie}"})
        self.assertEqual(st, 200)
        self.assertIn(b"different.new@example.org", html)
        self.assertIn(b"old@example.org", html)

        # Confirm -> updates email + account_id, clears account_due_at, consumes token!
        st, _, html = self.request("POST", "/api/team/link-account",
                                   form={"action": "confirm"},
                                   headers={"Cookie": f"{link_cookie}; {diff_cookie}"})
        self.assertEqual(st, 200)
        updated = self.app.team.member("member_one")
        self.assertEqual(updated["account_id"], one_uuid)
        self.assertEqual(updated["email"], "different.new@example.org")
        self.assertEqual(updated["account_status"], "linked")

        # Token cannot be replayed (returns 404, indistinguishable from unknown token)
        st, _, _ = self.request("GET", f"/api/team/link-account?t={tok}")
        self.assertEqual(st, 404)

    def test_require_accounts_mail_goes_to_the_member_address_not_an_old_application(self):
        # the application keeps the address typed then; the member's is the current one
        self.add_test_member("moved_user", "beta", discord_id="611", email="old@example.org")
        with closing(self.app.team._connect()) as conn, conn:
            conn.execute("DELETE FROM app_mail")
            conn.execute("DELETE FROM grants")
            conn.execute("UPDATE members SET email = 'new@example.org' WHERE discord = 'moved_user'")
        self.app.team.require_accounts(days=7, send=True)
        smtp_env = Path(self.tmp) / "smtp.env"
        smtp_env.write_text("SMTP_HOST=127.0.0.1\nSMTP_PORT=25\nSMTP_USER=u\nSMTP_PASSWORD=p\n")
        cfg_mail = make_config(self.tmp, smtp_env_paths=(str(smtp_env),),
                               site_url="https://www.rayelinux.com")
        sent = []
        import unittest.mock
        with unittest.mock.patch.object(team_mail, "send", side_effect=lambda s, msg, to, *a: sent.append(to)):
            team_mail.Sender(self.app.team, self.app.join.store, cfg_mail).process_once()
        self.assertEqual(sent, ["new@example.org"])

    def test_require_accounts_dry_run_send_mail_dm_and_overdue_alert(self):
        # 1. Already linked
        self.add_test_member("linked_user", "beta", discord_id="601",
                             email="linked@example.org",
                             account_id="00000000-0000-4000-8000-000000000601")
        # 2. Unlinked with email
        self.add_test_member("email_user", "developer", discord_id="602",
                             email="need@example.org")
        # 3. Unlinked Discord-only (no email)
        self.add_test_member("discord_only", "moderator", discord_id="603")

        # Clear welcome mail/grants created by add_member before testing require-accounts
        with closing(self.app.team._connect()) as conn, conn:
            conn.execute("DELETE FROM app_mail")
            conn.execute("DELETE FROM grants")

        # Dry run via CLI writes NOTHING
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            admin.main(["--db", self.cfg.db_path, "team", "require-accounts", "--days", "7"])
        txt = out.getvalue()
        self.assertIn("would notify: 2", txt)
        self.assertIn("email_user\ten\tmail + invite", txt)
        self.assertIn("discord_only\ten\tDiscord DM (no email)", txt)
        self.assertNotIn("linked_user", txt)
        self.assertNotIn("by 7 days", txt)
        self.assertRegex(txt, r"by \d{4}-\d{2}-\d{2}")
        self.assertIsNone(self.app.team.member("email_user")["account_due_at"])
        with closing(self.app.team._connect()) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM app_mail").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM grants").fetchone()[0], 0)

        # Real send via CLI (using self.app.team so self.clock controls account_due_at)
        queued = self.app.team.require_accounts(days=7, send=True)
        self.assertEqual(len(queued), 2)
        # Idempotent: calling again queues 0!
        self.assertEqual(self.app.team.require_accounts(days=7, send=True), [])

        # email_user gets account_required mail + invite grant; discord_only gets notice DM grant
        self.assertEqual(self.app.team.member("email_user")["account_status"], "pending")
        self.assertEqual(self.app.team.member("discord_only")["account_status"], "pending")
        self.assertEqual(self.app.team.member("linked_user")["account_status"], "linked")

        # Send queued email via team_mail.Sender -> includes /api/team/link-account?t=... and scrubs secret!
        smtp_env = Path(self.tmp) / "smtp.env"
        smtp_env.write_text("SMTP_HOST=127.0.0.1\nSMTP_PORT=25\nSMTP_USER=u\nSMTP_PASSWORD=p\n")
        cfg_mail = make_config(self.tmp, smtp_env_paths=(str(smtp_env),),
                               site_url="https://www.rayelinux.com")
        sent_msgs = []
        import unittest.mock
        with unittest.mock.patch.object(team_mail, "send", side_effect=lambda s, msg, to, *a: sent_msgs.append((to, msg))):
            sender = team_mail.Sender(self.app.team, self.app.join.store, cfg_mail)
            res = sender.process_once()
        self.assertEqual(res["sent"], 1)
        self.assertEqual(len(sent_msgs), 1)
        to_addr, msg = sent_msgs[0]
        body_text = msg.get_body(preferencelist=("plain",)).get_content()
        self.assertEqual(to_addr, "need@example.org")
        self.assertIn("/api/team/link-account?t=", body_text)
        self.assertRegex(body_text, r"by \d{4}-\d{2}-\d{2}")
        with closing(self.app.team._connect()) as conn:
            row = conn.execute("SELECT sent_at, secret FROM app_mail WHERE kind = 'account_required'").fetchone()
            self.assertIsNotNone(row[0])
            self.assertIsNone(row[1])   # secret scrubbed after send!

        # Process Discord grants -> sends DM with link URL and scrubs secret from account_link_tokens!
        sent_dms = []
        class FakeDiscord:
            def dm(self, uid, text):
                sent_dms.append((uid, text))
                return True
            def role(self, uid, role_id, add):
                return 204
            def member(self, uid):
                return 404, None
            def find(self, name):
                return None

        res_g = grants.run_once(self.cfg.db_path, {"roles": {"developer": "1", "moderator": "2"}},
                                FakeDiscord(), clock=self.clock)
        self.assertGreaterEqual(res_g["done"], 1)
        dm_texts = [t for uid, t in sent_dms if uid == "603"]
        self.assertEqual(len(dm_texts), 1)
        self.assertIn("/api/team/link-account?t=", dm_texts[0])
        self.assertIsNone(self.app.team.link_token_secret("discord_only"))

        # Advance past 7 days -> overdue alert in Staff Panel, NO role revocation!
        self.clock.advance(8 * 86400)
        eu = self.app.team.member("email_user")
        self.assertEqual(eu["account_status"], "overdue")
        self.assertGreaterEqual(eu["account_overdue_days"], 1)
        self.assertIn("site:developer", eu["roles"])   # still active, never auto-revoked!


class JoinFrontendAssetsTests(unittest.TestCase):
    def test_built_join_pages_and_js_have_raye_account_flow(self):
        repo = Path(__file__).resolve().parents[2]
        for rel in ("rejoindre/beta-privee/index.html", "en/join/beta/index.html",
                    "rejoindre/developpement/index.html", "en/join/developer/index.html"):
            html = (repo / "site" / rel).read_text(encoding="utf-8")
            with self.subTest(page=rel):
                self.assertIn("data-account-link", html)
                self.assertIn('id="account-connect"', html)
                self.assertIn('id="account-create"', html)
                self.assertIn('id="account-change"', html)
                self.assertIn('id="account-check"', html)
                self.assertIn("/api/site/auth/start?return=", html)
                self.assertIn("screen=signup", html)
        js = (repo / "site" / "assets" / "v1.js").read_text(encoding="utf-8")
        for needle in ("localStorage", "/api/join/account-check", "/api/site/me",
                       "/api/site/auth/signout", "clearDraft", "account_link"):
            self.assertIn(needle, js)


if __name__ == "__main__":
    unittest.main()
