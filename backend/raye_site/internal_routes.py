"""Routes for other machines of the lab, never for visitors.

    GET  /api/team/internal/badges          pending Raye account badge changes
    POST /api/team/internal/badges/<id>     {"ok": true} or {"ok": false, "error": "..."}
    GET  /api/team/internal/unlinked        members with an address and no Raye account yet
    POST /api/team/internal/link            {"discord", "account_id"}
    GET  /api/team/internal/developers      members with their GitHub account (VM 114 only)
    POST /api/team/internal/event           {"github", "points", "reason", "source", "red"}
    POST /api/team/internal/discord         {"action": tasks|trust|accept|decline, "discord_id", ...}
                                            the view of /tasks and /trust (local bot only)

Two locks: a bearer token (file team-internal-token, compared in constant
time) and the caller's address, which must be one of Config.team_internal_ips
(the local nginx gives it in X-Real-IP; nginx itself also refuses everyone
else on this path)."""

import hmac
import re

ID = re.compile(r"^[0-9]{1,12}$")
GITHUB_ROUTES = ("developers", "event", "store-requests", "voluntary-pr")   # VM 114 GitHub & Store workers
DISCORD_ROUTES = ("discord", "store-request", "store-requests-notify", "store-requests-ack")  # local bot on prod-01


def load_token(paths):
    for path in paths:
        try:
            with open(path, encoding="utf-8") as f:
                value = f.read().strip()
        except (OSError, UnicodeDecodeError):
            continue
        if len(value) >= 32:
            return value
    return None


def handle(h, method, path):
    app = h.app
    token = app.internal_token
    bearer = h.headers.get("Authorization", "")
    bearer = bearer[7:].strip() if bearer[:7].lower() == "bearer " else ""
    tail = path[len("/api/team/internal/"):]
    head = tail.split("/", 1)[0]
    ips = (app.config.team_github_ips if head in GITHUB_ROUTES else
           app.config.team_discord_ips if head in DISCORD_ROUTES else app.config.team_internal_ips)
    if (not token or h._ip() not in ips
            or not hmac.compare_digest(bearer.encode(), token.encode())):
        h.close_connection = True
        return h._json(404, {"ok": False, "error": "not_found"})
    if method == "GET" and tail == "developers":
        return h._json(200, {"ok": True, "developers": app.team.developers()})
    if method == "POST" and tail == "discord":
        try:
            _, fields = h._read_body(2048)
            view = app.member_commands.handle(fields)
        except Exception:
            return h._json(400, {"ok": False, "error": "bad_request"})
        if view is None:
            return h._json(400, {"ok": False, "error": "bad_request"})
        return h._json(200, {"ok": True, "view": view})
    if method == "POST" and tail == "store-request":
        try:
            _, fields = h._read_body(16384)
            res = app.store_requests.evaluate(fields)
        except Exception:
            return h._json(400, {"ok": False, "error": "bad_request"})
        return h._json(200, res)
    if method == "GET" and tail == "store-requests-notify":
        from . import store_requests as sr
        items = [sr.notification_embed(r) for r in app.store_requests.pending_notifications()]
        return h._json(200, {"ok": True, "items": items})
    if method == "POST" and tail == "store-requests-ack":
        try:
            _, fields = h._read_body(1024)
            app.store_requests.ack_notification(int(fields.get("id")))
        except Exception:
            return h._json(400, {"ok": False, "error": "bad_request"})
        return h._json(200, {"ok": True})
    if method == "POST" and tail == "voluntary-pr":
        try:
            _, fields = h._read_body(4096)
            res = app.voluntary_prs.register_pr(
                str(fields.get("github") or ""),
                str(fields.get("repo") or ""),
                int(fields.get("number") or 0),
                pr_title=str(fields.get("title") or ""),
                pr_state=str(fields.get("state") or "open"),
            )
            if res.get("registered"):
                app.team_mail.soon()
        except Exception:
            return h._json(400, {"ok": False, "error": "bad_request"})
        return h._json(200, {"ok": True, **res})
    if method == "GET" and tail == "store-requests":
        return h._json(200, {"ok": True, "requests": app.store_requests.pending_for_worker()})
    if method == "POST" and tail == "event":
        try:
            _, fields = h._read_body(4096)
            done = app.team.github_event(str(fields.get("github") or ""), fields.get("points"),
                                         str(fields.get("reason") or ""),
                                         str(fields.get("source") or ""), fields.get("red") is True)
        except Exception:
            return h._json(400, {"ok": False, "error": "bad_request"})
        return h._json(200, {"ok": done})
    if method == "GET" and tail == "badges":
        return h._json(200, {"ok": True, "badges": app.team.badges_due()})
    if method == "GET" and tail == "unlinked":
        return h._json(200, {"ok": True, "members": app.team.unlinked(),
                             "applications": app.team.unlinked_applications()})
    if method == "GET" and tail == "linked":
        return h._json(200, {"ok": True, "members": app.team.linked_accounts()})
    if method == "POST" and tail == "link":
        try:
            _, fields = h._read_body(2048)
            done = app.team.link_account(str(fields.get("discord") or ""), fields.get("account_id"))
        except Exception:
            return h._json(400, {"ok": False, "error": "bad_request"})
        return h._json(200 if done else 404, {"ok": done})
    if method == "POST" and tail == "link-application":
        try:
            _, fields = h._read_body(2048)
            acct = str(fields.get("account_id") or "")
            if not re.fullmatch(r"[0-9a-fA-F-]{32,40}", acct):
                raise ValueError("account")
            n = app.join.store.link_applications_by_email(str(fields.get("email") or ""), acct)
        except Exception:
            return h._json(400, {"ok": False, "error": "bad_request"})
        return h._json(200, {"ok": True, "linked": n})
    if method == "POST" and tail == "raye-os":
        try:
            _, fields = h._read_body(65536)
            items = fields.get("items")
            latest = fields.get("latest_version")
            if not isinstance(items, list):
                raise ValueError("items")
            updated = 0
            for item in items[:500]:
                if not isinstance(item, dict):
                    continue
                if app.team.record_raye_os(
                    str(item.get("discord") or ""),
                    item.get("devices", 0),
                    item.get("last_seen"),
                    item.get("version"),
                    latest_version=latest if isinstance(latest, str) and latest.strip() else None,
                ):
                    updated += 1
        except Exception:
            return h._json(400, {"ok": False, "error": "bad_request"})
        return h._json(200, {"ok": True, "updated": updated})
    parts = tail.split("/")
    if method == "POST" and len(parts) == 2 and parts[0] == "store-requests" and ID.match(parts[1]):
        try:
            _, fields = h._read_body(16384)
            updated = app.store_requests.worker_update(
                int(parts[1]),
                str(fields.get("status") or ""),
                note_en=str(fields.get("note_en") or ""),
                note_fr=str(fields.get("note_fr") or ""),
                build_log=str(fields.get("build_log") or ""),
                version=str(fields.get("version") or ""),
                existing_url=str(fields.get("existing_url") or ""),
            )
        except Exception:
            return h._json(400, {"ok": False, "error": "bad_request"})
        return h._json(200 if updated else 404, {"ok": bool(updated)})
    if method == "POST" and len(parts) == 2 and parts[0] == "badges" and ID.match(parts[1]):
        try:
            _, fields = h._read_body(2048)
        except Exception:
            return h._json(400, {"ok": False, "error": "bad_request"})
        done = app.team.badge_result(int(parts[1]), fields.get("ok") is True,
                                     str(fields.get("error") or "")[:200])
        return h._json(200 if done else 404, {"ok": done})
    return h._json(404, {"ok": False, "error": "not_found"})
