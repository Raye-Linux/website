"""Routes for other machines of the lab, never for visitors.

    GET  /api/team/internal/badges          pending Raye account badge changes
    POST /api/team/internal/badges/<id>     {"ok": true} or {"ok": false, "error": "..."}
    GET  /api/team/internal/unlinked        members with an address and no Raye account yet
    POST /api/team/internal/link            {"discord", "account_id"}

Two locks: a bearer token (file team-internal-token, compared in constant
time) and the caller's address, which must be one of Config.team_internal_ips
(the local nginx gives it in X-Real-IP; nginx itself also refuses everyone
else on this path)."""

import hmac
import re

ID = re.compile(r"^[0-9]{1,12}$")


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
    if (not token or h._ip() not in app.config.team_internal_ips
            or not hmac.compare_digest(bearer.encode(), token.encode())):
        h.close_connection = True
        return h._json(404, {"ok": False, "error": "not_found"})
    tail = path[len("/api/team/internal/"):]
    if method == "GET" and tail == "badges":
        return h._json(200, {"ok": True, "badges": app.team.badges_due()})
    if method == "GET" and tail == "unlinked":
        return h._json(200, {"ok": True, "members": app.team.unlinked()})
    if method == "POST" and tail == "link":
        try:
            _, fields = h._read_body(2048)
            done = app.team.link_account(str(fields.get("discord") or ""), fields.get("account_id"))
        except Exception:
            return h._json(400, {"ok": False, "error": "bad_request"})
        return h._json(200 if done else 404, {"ok": done})
    parts = tail.split("/")
    if method == "POST" and len(parts) == 2 and parts[0] == "badges" and ID.match(parts[1]):
        try:
            _, fields = h._read_body(2048)
        except Exception:
            return h._json(400, {"ok": False, "error": "bad_request"})
        done = app.team.badge_result(int(parts[1]), fields.get("ok") is True,
                                     str(fields.get("error") or "")[:200])
        return h._json(200 if done else 404, {"ok": done})
    return h._json(404, {"ok": False, "error": "not_found"})
