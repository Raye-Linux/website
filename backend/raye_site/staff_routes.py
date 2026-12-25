"""HTTP side of the staff panel (see staff.py for the rules).

    GET  /api/staff/panel | panel.js | panel.css | panel.svg   the page itself, no data
    GET  /api/staff/me                              who am I, how many of each
    Every list below also takes ?q=&sort=&page= and its filters (listing.py)
    GET  /api/staff/applications[?state=&role=]     the list (no email)
    GET  /api/staff/applications/<ref>              one application, logged
    POST /api/staff/applications/<ref>/state        {"action": in_review|new|accepted|declined|role_given, "note"}
    POST /api/staff/applications/<ref>/note         {"text"}
    GET  /api/staff/log                             what staff did
    GET  /api/staff/email/threads | threads/<id> | log | template?member=&lang=   the Email section
    POST /api/staff/email/send                      {"member", "subject", "text", "lang", "thread"}
    POST /api/staff/email/sync                      read new replies now
                                                    (Raye Team: all; admins: their own conversations; moderators: 403)
    GET  /api/staff/members                         the team, with level and score
    GET  /api/staff/members/<discord>               one member: score history, access
    POST /api/staff/members/<discord>/event         {"points", "reason", "red"}
    POST /api/staff/members/<discord>/flag          {"field": probation|frozen|level3, "value"}
    POST /api/staff/members/<discord>/revoke        {"note", "bug"}: every access removed at once
                                                    (bug: the note starts with BUG:, no return penalty)
    POST /api/staff/members/<discord>/away          {"days" 0-90, "reason"}: absence, no inactivity loss
    POST /api/staff/members/<discord>/github        {"login"}
    POST /api/staff/members/<discord>/role          {"role", "add": true|false, "note", "bug"}
    POST /api/staff/members/<discord>/email         {"email"} (links the Raye account by it)
    POST /api/staff/members                         {"discord", "email", "role", "lang"}: add by hand

Level 3 is for the owner only (the admin token or a "staff" Raye account).

The credential goes in `Authorization: Bearer ...`; with the admin token the
caller also gives `X-Staff-Name`."""

import base64
import logging
import re
from http import HTTPStatus

from . import applications as apps
from . import staff as st
from . import kits as _kits
from . import reviews as rv
from . import verify as verify_mod
from . import tasks as tasks_mod
from . import team as team_mod
from .config import OWNER_DISCORD_ID
from .tasks import is_self
from .staff_panel import CSS, HTML, ICON, JS, SW

log = logging.getLogger(__name__)

PANEL_CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
             "img-src 'self' data:; form-action 'none'; base-uri 'none'; frame-ancestors 'none'")
NOINDEX = {"X-Robots-Tag": "noindex, nofollow, noarchive"}
REVIEW_ACCOUNT_RE = re.compile(r"^[A-Za-z0-9-]{1,64}$")
SANCTION_RE = re.compile(r"[\w-]{1,80}\Z")


def handle(h, method, path, query):
    app = h.app
    tasks = getattr(app, "tasks", None)
    tail = path[len("/api/staff/"):]
    # the page and its two files hold no data: anyone may fetch them,
    # nothing in them works without the token
    if method == "GET" and tail == "auth/callback":
        tail = "panel"          # the panel page, whose script takes the ticket
    if method == "GET" and tail in ("panel", "panel.js", "panel.css", "panel.svg", "sw.js"):
        kind = {"panel": ("text/html; charset=utf-8", HTML),
                "panel.js": ("text/javascript; charset=utf-8", JS),
                "panel.css": ("text/css; charset=utf-8", CSS),
                "panel.svg": ("image/svg+xml", ICON),
                "sw.js": ("text/javascript; charset=utf-8", SW)}[tail]
        extra = dict(NOINDEX)
        if tail == "panel":
            extra["Content-Security-Policy"] = PANEL_CSP
        return h._send(200, kind[1].encode("utf-8"), kind[0], extra)

    def fail(status, code, extra=None, **more):
        h.close_connection = True
        h._json(status, {"ok": False, "error": code, **more}, {**NOINDEX, **(extra or {})})

    sf = app.staff
    if tail.startswith("auth/"):
        return _auth(h, method, tail[5:], sf, fail)
    if not sf.enabled():
        return fail(503, "staff_off")
    bearer = h.headers.get("Authorization", "")
    bearer = bearer[7:].strip() if bearer[:7].lower() == "bearer " else ""
    try:
        who = sf.authenticate(h._ip(), bearer, h.headers.get("X-Staff-Name"),
                              h.headers.get("X-Raye-Account"))
    except st.Forbidden as exc:
        code = str(exc)
        if code == "limited":
            return fail(429, "limited", {"Retry-After": "600"})
        if code == "name":
            return fail(400, "name")
        return fail(401, "denied")

    def ok(payload, status=200):
        if isinstance(payload.get("member"), dict):
            payload = dict(payload, member=_hide_address(payload["member"]))
        h._json(status, dict(payload, ok=True), NOINDEX)

    parts = tail.split("/")
    if method == "GET":
        if tail == "me":
            mail = app.staff_mail
            return ok({"staff": who, "owner": _owner(who), "counts": sf.counts(),
                       "roles": apps.ROLE_NAMES, "email": mail.level(who),
                       "replies": mail.replies_connected() if mail.level(who) else False})
        if parts[0] == "email":
            return _email(h, app, who, "GET", parts[1:], query, {}, ok, fail)
        if tail == "applications":
            if query.get("state") not in (None, "waiting", "any") + st.STATES:
                return fail(400, "bad_request")
            rows, bar = sf.page(query)
            return ok({"applications": rows, "list": bar})
        if len(parts) == 2 and parts[0] == "applications" and st.REF_RE.match(parts[1]):
            data = sf.detail(parts[1], who)
            return ok({"application": data}) if data else fail(404, "not_found")
        if tail == "log":
            rows, bar = sf.log_page(query)
            return ok({"log": rows, "list": bar})
        if len(parts) == 3 and parts[0] == "applications" and parts[2] == "verification" \
                and st.REF_RE.match(parts[1]) and getattr(app, "verifier", None):
            return ok({"verification": _verification(app.verifier, parts[1])})
        if tail == "push/key" and getattr(app, "notifier", None):
            return ok({"key": app.notifier.public_key()})
        if tail == "members" and sf.team:
            rows, bar = sf.team.page(query)
            return ok({"members": rows, "list": bar,
                       "admin_places": sf.team.free_places("admin")})
        if tail == "proposals" and getattr(app, "proposals", None):
            rows, bar = app.proposals.page(query)
            return ok({"proposals": rows, "list": bar, "auto": app.proposals.auto_mode()})
        if tail == "tasks" and tasks:
            proofs = getattr(app, "proofs", None)
            rows, bar = tasks.page(query)
            for t in rows:
                t["proofs"] = proofs.list(task_id=t["id"]) if proofs else []
            return ok({"tasks": rows, "list": bar, "skills": list(tasks_mod.SKILLS),
                       "releases": _the_owner(who, sf.team)})
        if len(parts) == 3 and parts[0] == "proofs" and parts[1].isdigit() and parts[2] == "shot" \
                and getattr(app, "proofs", None):
            shot = app.proofs.shot(int(parts[1]))
            if not shot:
                return fail(404, "not_found")
            return ok({"type": shot[1], "data": base64.b64encode(shot[0]).decode()})
        if tail == "sanctions" and getattr(app, "sanctions", None):
            rows, bar = app.sanctions.page(query)
            return ok({"sanctions": rows, "list": bar, "decides": _the_owner(who, sf.team)})
        if tail == "reviews" and getattr(app, "reviews", None):
            if query.get("state") not in (None, "", "any") + rv.STATES:
                return fail(400, "bad_request")
            rows, bar = app.reviews.page(query)
            return ok({"reviews": rows, "list": bar})
        if len(parts) == 2 and parts[0] == "members" and sf.team:
            m = apps.discord_name(parts[1]) and sf.team.member(apps.discord_name(parts[1]))
            if m:
                sf.record(who, "view member", None, m["discord"])
                return ok({"member": _view(m, sf)})
            return fail(404, "not_found")
        return fail(404, "not_found")

    # POST: only JSON, so no form on another site can send it
    if h.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
        return fail(415, "bad_request")
    try:
        kind, fields = h._read_body(4096)
    except Exception as exc:  # BadRequest, kept generic here
        status = getattr(exc, "status", HTTPStatus.BAD_REQUEST)
        return fail(status.value, "bad_request")
    if parts[0] == "email":
        return _email(h, app, who, "POST", parts[1:], query, fields, ok, fail)
    if len(parts) == 3 and parts[0] == "applications" and st.REF_RE.match(parts[1]):
        ref = parts[1]
        if parts[2] == "state":
            note = fields.get("note") if isinstance(fields.get("note"), str) else ""
            try:
                new = sf.act(ref, fields.get("action"), who, note)
            except ValueError:
                return fail(400, "bad_request")
            except st.NoContact:
                return fail(409, "no_contact")
            except team_mod.GithubTaken as exc:
                return fail(409, "github_taken", names=exc.names)
            if new is None:
                return fail(409, "cannot")
            return ok({"state": new})
        if parts[2] == "note":
            try:
                found = sf.add_note(ref, who, fields.get("text"))
            except ValueError:
                return fail(400, "note")
            return ok({"notes": sf.notes(ref)}) if found else fail(404, "not_found")
    if len(parts) == 3 and parts[0] == "applications" and st.REF_RE.match(parts[1]) \
            and parts[2] in ("verify", "challenge", "challenge-check") \
            and getattr(app, "verifier", None):
        v = app.verifier
        if not v.store.get(parts[1]):
            return fail(404, "not_found")
        if parts[2] == "verify":
            v.run(parts[1])
        elif parts[2] == "challenge":
            v.challenge(parts[1])
            v.queue_challenge_mail(parts[1])
            app.team_mail.soon()
        else:
            fetcher = verify_mod.Fetcher()
            v.check_challenge(parts[1], fetcher.get, verify_mod.github_api(fetcher), verify_mod.dns_txt)
        sf.record(who, "verification " + parts[2], parts[1])
        return ok({"verification": _verification(v, parts[1])})
    if (len(parts) == 3 and parts[0] == "reviews" and parts[2] in ("reply", "unreply")
            and REVIEW_ACCOUNT_RE.match(parts[1]) and getattr(app, "reviews", None)):
        return _review_reply(app, sf, who, parts[1], parts[2], fields, ok, fail)
    if (len(parts) == 3 and parts[0] == "reviews" and REVIEW_ACCOUNT_RE.match(parts[1])
            and getattr(app, "reviews", None)):
        try:
            done = app.reviews.moderate(parts[1], parts[2], who)
        except ValueError:
            return fail(400, "bad_request")
        if not done:
            return fail(404, "not_found")
        sf.record(who, "review " + parts[2], None, parts[1])
        return ok({})
    props = getattr(app, "proposals", None)
    if props and parts[0] == "proposals":
        if tail == "proposals/auto":
            if not _owner(who):
                return fail(403, "owner_only")
            try:
                props.set_auto(fields.get("mode"), who)
            except ValueError:
                return fail(400, "bad_request")
            sf.record(who, "auto-accept " + fields["mode"], None, "")
            return ok({"auto": props.auto_mode()})
        if len(parts) == 3 and parts[1].isdigit():
            pid, verb = int(parts[1]), parts[2]
            try:
                if verb == "accept":
                    done = props.accept(pid, who)
                elif verb == "reject":
                    done = props.reject(pid, who)
                elif verb == "undo":
                    done = props.undo(pid, who)
                elif verb == "edit":
                    done = props.edit(pid, fields, who)
                else:
                    return fail(404, "not_found")
            except (ValueError, TypeError):
                return fail(400, "bad_request")
            if not done:
                return fail(409, "cannot")
            sf.record(who, "proposal " + verb, None, str(pid))
            sf.on_change()
            return ok({"proposal": props.get(pid)})
        return fail(404, "not_found")
    if tail in ("push/subscribe", "push/unsubscribe") and getattr(app, "notifier", None):
        try:
            if tail == "push/subscribe":
                app.notifier.subscribe(who, fields.get("endpoint"))
            else:
                app.notifier.unsubscribe(fields.get("endpoint"))
        except ValueError:
            return fail(400, "bad_request")
        return ok({})
    if tail == "tasks" and tasks:
        try:
            tid = tasks.create(fields.get("title"), fields.get("details"), fields.get("skill"),
                                   fields.get("points", 5), who)
        except (ValueError, TypeError):
            return fail(400, "bad_request")
        sf.record(who, "task created", None, str(tid))
        return ok({"task": tasks.get(tid)})
    if len(parts) == 3 and parts[0] == "tasks" and parts[1].isdigit() and tasks:
        tid = int(parts[1])
        if parts[2] == "offer":
            names = tasks.offer(tid, who)
            sf.record(who, "task offered", None, "%d: %d people" % (tid, len(names)))
            sf.on_change()
            return ok({"offered": names, "task": tasks.get(tid)})
        if parts[2] == "state" and fields.get("state") in ("done", "closed"):
            if not tasks.set_state(tid, fields["state"], who):
                return fail(409, "cannot")
            sf.record(who, "task " + fields["state"], None, str(tid))
            sf.on_change()
            return ok({"task": tasks.get(tid)})
        return fail(404, "not_found")
    if len(parts) == 3 and parts[0] == "proofs" and parts[1].isdigit() and getattr(app, "proofs", None):
        pid, verb = int(parts[1]), parts[2]
        action = {"approve": app.proofs.approve, "reject": app.proofs.reject,
                  "undo": app.proofs.undo, "merge": app.proofs.retry_merge,
                  "release": app.proofs.release}.get(verb)
        if action is None:
            return fail(404, "not_found")
        if verb == "release" and not _the_owner(who, sf.team):
            return fail(403, "owner_only")
        if not action(pid, who):
            return fail(409, "cannot")
        sf.record(who, "task proof " + verb, None, str(pid))
        sf.on_change()
        return ok({"proof": app.proofs.get(pid)})
    if len(parts) == 3 and parts[0] == "sanctions" and SANCTION_RE.match(parts[1]) \
            and getattr(app, "sanctions", None):
        verb = parts[2]
        action = {"confirm": app.sanctions.confirm, "dismiss": app.sanctions.dismiss,
                  "return": app.sanctions.give_back}.get(verb)
        if action is None:
            return fail(404, "not_found")
        if not _the_owner(who, sf.team):
            return fail(403, "owner_only")
        if not action(parts[1], who):
            return fail(409, "cannot")
        sf.record(who, "sanction " + verb, None, parts[1])
        sf.on_change()
        return ok({})
    if tail == "members" and sf.team:
        role = fields.get("role")
        if role in st_staff_roles() and not _owner(who):
            return fail(403, "owner_only")
        name = apps.discord_name(fields.get("discord"))
        added = name and sf.team.add_member(name, fields.get("email"), role, who,
                                            fields.get("lang") or "en")
        if not added:
            return fail(409, "cannot")
        sf.record(who, "member added", None, added)
        sf.on_change()
        return ok({"member": _view(sf.team.member(added), sf)})
    if len(parts) == 3 and parts[0] == "members" and sf.team and apps.discord_name(parts[1]):
        return _member_action(sf, who, apps.discord_name(parts[1]), parts[2], fields, ok, fail)
    return fail(404, "not_found")


def st_staff_roles():
    from .team import OWNER_ROLES
    return OWNER_ROLES


def _review_reply(app, sf, who, account, action, fields, ok, fail):
    """Reply to a review (and email its author, through the account server), edit it, or delete it."""
    reviews = app.reviews
    if action == "unreply":
        if not reviews.delete_reply(account):
            return fail(404, "not_found")
        sf.record(who, "review reply delete", None, account)
        return ok({})
    try:
        done = reviews.reply(account, fields.get("text"), who)
    except ValueError:
        return fail(400, "bad_request")
    if done is None:
        return fail(404, "not_found")
    sf.record(who, "review reply" if done == "created" else "review reply edit", None, account)
    notify = done == "created" or fields.get("notify") is True
    sent = failed = False
    if notify:
        row = reviews.review(account)
        if reviews.reply_mails.hit(account):
            sent = bool(app.account_internal.notify_review_reply(
                account, row["name"], row["reply"], rv.REVIEWS_LINK_EN, rv.REVIEWS_LINK_FR,
                rv.guess_lang(row["text"])))
        failed = not sent
    return ok({"reply": done, "notified": sent, "mail_failed": failed})


def _owner(who):
    # the admin token and "staff" accounts are the owner's side
    return not who.startswith(("account:", "admin:"))


def _the_owner(who, team):
    """The owner in person. _owner() also lets every member of the Raye Team in, and they
    must not decide about their own sanctions."""
    if not _owner(who):
        return False
    member = team.member(who[len("staff:"):]) if team and who.startswith("staff:") else None
    return member is None or member["discord_id"] == OWNER_DISCORD_ID


def _hide_address(member):
    """A member's address stays on the server: the panel only learns there is one."""
    out = dict(member, has_email=bool(member.get("email")))
    out.pop("email", None)
    return out


def _email(h, app, who, method, parts, query, fields, ok, fail):
    """The Email section (staff_email.py): who may do what is decided there, not in the page."""
    from . import staff_email as se
    mail, sf = app.staff_mail, app.staff
    if mail.level(who) is None:
        return fail(403, "forbidden")
    name = (query.get("member") or fields.get("member") or "")
    try:
        if method == "GET" and parts == ["threads"]:
            rows, bar = mail.page(who, query)
            return ok({"threads": rows, "list": bar, "replies": mail.replies_connected(),
                       "error": mail.status()["error"]})
        if method == "GET" and len(parts) == 2 and parts[0] == "threads" and parts[1].isdigit():
            thread = mail.thread(who, int(parts[1]))
            return ok({"thread": thread}) if thread else fail(404, "not_found")
        if method == "GET" and parts == ["log"]:
            return ok({"log": mail.log(who)})
        if method == "GET" and parts == ["template"]:
            lang = query.get("lang")
            tpl = mail.template(who, name, lang if lang in ("en", "fr") else None)
            return ok({"template": tpl, "lang": tpl["lang"]})
        if method == "POST" and parts == ["sync"]:
            return ok({"kept": mail.sync(), "replies": mail.replies_connected()})
        if method == "POST" and parts == ["send"]:
            thread = fields.get("thread")
            if thread is not None and (isinstance(thread, bool) or not isinstance(thread, int)):
                return fail(400, "bad_request")
            row = mail.send(who, name, fields.get("subject"), fields.get("text"),
                            lang=fields.get("lang") if fields.get("lang") in ("en", "fr") else None,
                            thread_id=thread)
            sf.record(who, "email sent", None, row["member"])
            return ok({"message": row})
    except se.Denied:
        return fail(403, "forbidden")
    except LookupError:
        return fail(404, "not_found")
    except ValueError:
        return fail(400, "bad_request")
    except se.SendFailed:
        return fail(502, "send_failed")
    return fail(404, "not_found")


def _note(fields):
    note = fields.get("note")
    return note.strip()[:200] if isinstance(note, str) else ""


def _bug_note(note):
    from .inactivity import BUG_PREFIX, is_bug_note
    return note if is_bug_note(note) else BUG_PREFIX + " " + (note or "removed because of a bug")


# points, probation, roles, and whose pull requests count: not on oneself
OWN_RECORD = ("event", "flag", "role", "github")


def _member_action(sf, who, name, action, fields, ok, fail):
    team = sf.team
    if action in OWN_RECORD and is_self(who, name):
        return fail(403, "own_record")
    try:
        if action == "event":
            done = team.add_event(name, int(fields.get("points", 0)), fields.get("reason"), who,
                                  red=fields.get("red") is True)
        elif action == "flag":
            field = fields.get("field")
            if field == "level3" and not _owner(who):
                return fail(403, "owner_only")
            done = team.set_flag(name, field, fields.get("value") is True, who)
        elif action == "revoke":
            target = team.member(name) or {}
            if not _owner(who) and target.get("level3"):
                return fail(403, "owner_only")
            done = team.revoke(name, who, note=_note(fields), bug=fields.get("bug") is True)
        elif action == "role":
            role = fields.get("role")
            if role in st_staff_roles() and not _owner(who):
                return fail(403, "owner_only")
            if fields.get("add") is True and role in team_mod.CLOSED_ROLES:
                refused = _closed_refusal(sf, who, name, role)
                if refused:
                    return fail(*refused)
            note = _note(fields)
            if fields.get("bug") is True and fields.get("add") is not True:
                note = _bug_note(note)
            done = team.change_role(name, role, fields.get("add") is True, who, note=note)
        elif action == "away":
            days = fields.get("days")
            if isinstance(days, bool) or not isinstance(days, (int, str)) or not str(days).isdigit():
                return fail(400, "bad_request")
            done = team.set_away(name, int(days), str(fields.get("reason") or ""), who)
        elif action == "email":
            done = team.set_email(name, fields.get("email"), who)
        elif action == "profile":
            if not _owner(who):
                return fail(403, "owner_only")
            done = _kits.Kits(team).set_profile(name, fields.get("specialty"), fields.get("about"), who)
        elif action == "github":
            done = team.set_github(name, (fields.get("login") or "").strip(), who)
        else:
            return fail(404, "not_found")
    except team_mod.GithubTaken as exc:
        return fail(409, "github_taken", names=exc.names)
    except (ValueError, TypeError):
        return fail(400, "bad_request")
    if not done:
        return fail(409, "cannot")
    sf.record(who, "member " + action, None, name)
    sf.on_change()
    return ok({"member": _view(team.member(name), sf)})


def _closed_refusal(sf, who, name, role):
    """(status, error) when this closed role cannot be given, else None. The place
    itself is taken by change_role, so two requests cannot both get the last one."""
    if not _the_owner(who, sf.team):
        return 403, "owner_only"
    member = sf.team.member(name) or {}
    held = "site:" + role in member.get("roles", []) or role in member.get("suspended", [])
    if not held and not sf.team.free_places(role):
        return 409, "role_full"
    return None


def _verification(v, ref):
    checks = v.checks(ref)
    return {"checks": checks, "summary": verify_mod.summarize(checks),
            "challenge": v.challenge_row(ref)}


def _view(m, sf=None):
    """A member for the panel, with the names of the catalog roles."""
    from . import kits
    contact = sf.contact(m) if hasattr(sf, "contact") else {}
    return dict(m, **contact, catalog=[kits.role_name(r, "en", m.get("specialty")) for r in kits.catalog_roles(m)])


def _auth(h, method, step, sf, fail):
    """Sign in with the Raye account (staff_auth.py)."""
    from . import staff_auth as sa
    auth = sf.auth
    if not auth or not auth.enabled():
        return fail(503, "staff_off")
    if method == "GET" and step == "start":
        state = auth.new_state()
        cookie = ("%s=%s; Path=/api/staff/; Max-Age=600; HttpOnly; Secure; SameSite=Lax"
                  % (sa.STATE_COOKIE, state))
        return h._send(302, b"", "text/plain; charset=utf-8",
                       {**NOINDEX, "Location": sa.ACCOUNT_SITE + "?state=" + state,
                        "Set-Cookie": cookie, "Referrer-Policy": "no-referrer"})
    if method != "POST" or h.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
        return fail(404, "not_found")
    try:
        _, fields = h._read_body(8192)
    except Exception:
        return fail(400, "bad_request")
    if step == "signout":
        auth.close(fields.get("token"))
        return h._json(200, {"ok": True}, NOINDEX)
    if step != "session":
        return fail(404, "not_found")
    cookies = dict(c.strip().split("=", 1) for c in h.headers.get("Cookie", "").split(";")
                   if "=" in c)
    payload = auth.check(fields.get("ticket"), cookies.get(sa.STATE_COOKIE))
    if payload is None:
        return fail(401, "denied")
    who = auth.who(payload)
    if who is None:
        return fail(403, "not_staff")
    sf.record(who, "sign in")
    clear = "%s=; Path=/api/staff/; Max-Age=0; HttpOnly; Secure; SameSite=Lax" % sa.STATE_COOKIE
    return h._json(200, {"ok": True, "token": auth.open_session(who)},
                   {**NOINDEX, "Set-Cookie": clear})
