"""HTTP API behind nginx: signup, confirmation and unsubscribe.

Listens on loopback only. nginx is the only client; it passes the real
visitor address in X-Real-IP, which is trusted from loopback and nowhere
else."""

import base64
import email.parser
import email.policy
import hashlib
import hmac
import ipaddress
import json
import logging
import os
import re
import signal
import sys
import threading
import time
import urllib.parse
from contextlib import closing
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import (ai_client, app_moderation, applications, bugs, community, internal_routes, join_oauth, member_commands, moderation, pages,
               sanctions, staff, staff_auth, staff_routes, support, member_css, member_page, task_proof, task_rules, tasks, team, team_avatars, team_mail)
from . import identity, kits, notify, proposals, reviews, store_requests, verify, voluntary_prs
from .config import Config
from .mailer import Worker
from .ratelimit import RateLimiter
from .store import Store
from .validate import normalise_email, parse_lang, truthy

log = logging.getLogger(__name__)

MAX_BODY = 4096
SIGNUPS_PER_IP_HOUR = 15
LINK_HITS_PER_IP = 30          # per 10 minutes, confirm and unsubscribe together
GLOBAL_SIGNUPS_HOUR = 300      # all visitors together, protects the mail server

TEAM_GROUPS = (
    ("team", {"team", "admin", "discord:team", "discord:admin"}),
    ("moderators", {"moderator", "discord:moderator", "discord:senior_moderator"}),
    ("developers", {"developer", "beta-dev", "discord:raye_developer",
                    "discord:beta_tester_dev", "discord:senior_developer"}),
    ("translators", {"translator", "discord:translator", "discord:senior_translator"}),
    ("contributors", {"other", "discord:contributor"}),
    ("testers", {"beta", "public-beta", "discord:beta_tester",
                 "discord:public_beta_tester", "discord:senior_tester"}),
)
AVATAR_ROUTE = "/api/team/avatar/"
AVATARS_BUNDLE_ROUTE = "/api/team/avatars"

PAGE_CSP = ("default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; "
            "base-uri 'none'; frame-ancestors 'none'")

ANSWERS = {
    "ok": {
        "fr": "Merci ! Si l'adresse est valide, un courriel de confirmation est en route. "
              "Cliquez sur son lien pour finaliser l'inscription.",
        "en": "Thank you! If the address is valid, a confirmation email is on its way. "
              "Click its link to finish signing up. Check your inbox.",
    },
    "email": {"fr": "Cette adresse courriel ne semble pas valide.",
              "en": "That email address doesn't look right."},
    "consent": {"fr": "Cochez la case pour accepter de recevoir le courriel de lancement.",
                "en": "Tick the box to agree to get the launch email."},
    "rate": {"fr": "Trop de demandes en peu de temps. Réessayez un peu plus tard.",
             "en": "Too many requests in a short time. Please try again later."},
    "bad_request": {"fr": "Demande invalide.", "en": "Invalid request."},
}

# "Join the team": what the visitor reads for each answer of /api/join
JOIN_ANSWERS = {
    "ok": {"fr": "Merci ! Votre candidature est arrivée. La Raye Team la lit et vous répond sur "
                 "Discord ou par courriel.",
           "en": "Thank you! Your application arrived. The Raye Team reads it and answers you on "
                 "Discord or by email."},
    "bad_role": {"fr": "Ce rôle n'existe pas.", "en": "That role does not exist."},
    "email": ANSWERS["email"],
    "discord": {"fr": "Ce nom d'utilisateur Discord ne semble pas valide (2 à 32 caractères : "
                      "lettres, chiffres, _ et .).",
                "en": "That Discord username doesn't look right (2 to 32 characters: letters, "
                      "digits, _ and .)."},
    "why_short": {"fr": "Dites-nous en quelques phrases pourquoi vous voulez aider (30 caractères "
                        "au moins).",
                  "en": "Tell us in a few sentences why you want to help (30 characters at "
                        "least)."},
    "languages": {"fr": "Indiquez les langues que vous pouvez traduire.",
                  "en": "Say which languages you can translate."},
    "work_links": {"fr": "Liens : jusqu'à trois adresses https, une par ligne.",
                   "en": "Links: up to three https addresses, one per line."},
    "github": {"fr": "Compte GitHub : seulement votre nom d'utilisateur (ou l'adresse de votre profil).",
               "en": "GitHub account: just your username (or your profile address)."},
    "github_link": {"fr": "Connectez d'abord votre compte GitHub avec le bouton « Connecter GitHub ». "
                          "Si vous ne voyez pas ce bouton, rechargez la page.",
                    "en": "Connect your GitHub account first, with the \u201cConnect GitHub\u201d "
                          "button. If you do not see this button, reload the page."},
    "github_taken": {"fr": "Ce compte GitHub est déjà lié à un autre membre de l'équipe. Connectez "
                           "le vôtre. Si c'est une erreur, écrivez à bonjour@rayelinux.com.",
                     "en": "This GitHub account is already linked to another member of the team. "
                           "Connect your own. If this is a mistake, write to "
                           "bonjour@rayelinux.com."},
    "links": {"fr": "Trop de liens dans le texte : trois au plus.",
              "en": "Too many links in the text: three at most."},
    "too_long": {"fr": "Un des champs est trop long.", "en": "One of the fields is too long."},
    "missing": {"fr": "Un champ obligatoire est vide.", "en": "A required field is empty."},
    "consent": {"fr": "Cochez la case pour accepter que nous gardions votre candidature.",
                "en": "Tick the box to agree that we keep your application."},
    "verify_consent": {
        "fr": "Cochez la case pour accepter que nous vérifiions ce que vous avez indiqué.",
        "en": "Tick the box to agree that we check what you gave us."},
    "account": {"fr": "La connexion au compte Raye a échoué. Réessayez, ou utilisez une adresse "
                      "courriel.",
                "en": "Signing in with the Raye account failed. Try again, or use an email "
                      "address."},
    "account_unavailable": {"fr": "Les comptes Raye ne sont pas encore ouverts : utilisez une "
                                  "adresse courriel.",
                            "en": "Raye accounts are not open yet: use an email address."},
    "discord_link": {"fr": "Connectez d'abord votre compte Discord avec le bouton « Connecter "
                           "Discord ».",
                     "en": "Connect your Discord account first, with the \u201cConnect Discord\u201d "
                           "button."},
    "account_link": {"fr": "Un compte Raye est obligatoire pour postuler. Connectez votre compte "
                           "Raye existant ou créez-en un avant d'envoyer votre candidature.",
                     "en": "A Raye Account is required to apply. Connect your existing Raye "
                           "Account or create one before sending your application."},
    "not_accepted": {"fr": "Votre candidature n'a pas pu être acceptée.",
                     "en": "Your application could not be accepted."},
    "rate": ANSWERS["rate"],
    "bad_request": ANSWERS["bad_request"],
}


# the pages of a form sent without JavaScript; any other error is "join_error"
JOIN_PAGES = {"ok": "join_ok", "rate": "join_rate", "github_link": "join_github_link",
              "github_taken": "join_github_taken"}


def _limit_key(address: str) -> str:
    """What the rate limits count. One IPv6 /64 is one home or one server:
    counting single addresses would hand a visitor 2^64 fresh quotas."""
    try:
        ip = ipaddress.ip_address(address.strip())
    except ValueError:
        return address
    if ip.version == 6:
        if ip.ipv4_mapped is not None:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network(f"{ip}/64", strict=False))
    return str(ip)


def client_ip(peer: str, header: str | None, trusted) -> str:
    """The rate-limit key of the visitor. X-Real-IP only counts when it
    comes from the local nginx."""
    if peer in trusted and header:
        try:
            return _limit_key(str(ipaddress.ip_address(header.strip())))
        except ValueError:
            pass
    return _limit_key(peer)


class App:
    """What the handler needs, shared by all request threads."""

    def __init__(self, config: Config, store: Store, worker, clock=time.time):
        self.config = config
        self.store = store
        self.worker = worker
        self.signups = RateLimiter(SIGNUPS_PER_IP_HOUR, 3600, clock)
        self.links = RateLimiter(LINK_HITS_PER_IP, 600, clock)
        self.global_cap = GLOBAL_SIGNUPS_HOUR
        claude_key = ai_client.load_claude_key(config.claude_key_paths)
        claude_model = config.claude_model
        # Automated backend reviewers use Claude ONLY when configured (never Ollama,
        # which is reserved for the owner's own AI).
        review_ollama = None if claude_key else config.support_ollama_url
        self.support = support.Support(
            config.support_ollama_url, config.support_model, clock,
            claude_key=claude_key, claude_model=claude_model)
        self.bugs = bugs.Bugs(
            bugs.load_webhook(config.bug_webhook_paths), clock,
            review_url=bugs.load_webhook(config.bug_review_paths),
            classifier=moderation.Classifier(
                review_ollama, config.support_model,
                claude_key=claude_key, claude_model=claude_model))
        self.feed = bugs.Feed(config.bugs_api_url, config.bugs_guild, clock)
        join_store = applications.Store(config.db_path, clock)
        join_store.init()
        self.join = applications.Applications(
            join_store, config.join_webhook_paths, clock,
            accounts=applications.Accounts(config.account_api_url))
        self.team = team.Team(join_store, clock, ai=lambda a: team.ai_review(
            review_ollama, config.support_model, a,
            claude_key=claude_key, claude_model=claude_model,
            prefer_claude=bool(claude_key)),
            latest_raye_version=config.latest_raye_version)
        self.team.init()
        self.team.give_probation_roles()
        # every application is moderated before staff sees it (app_moderation.py)
        self.moderator = app_moderation.Moderator(join_store, clock, ai=lambda a: app_moderation.ai_verdict(
            review_ollama, config.support_model, a,
            claude_key=claude_key, claude_model=claude_model,
            prefer_claude=bool(claude_key)))
        self.moderator.on_cleared = self._cleared
        self.moderator.on_rechecked = self._rechecked
        self.tasks = tasks.Tasks(self.team)
        self.tasks.init()
        self.kits = kits.Kits(self.team)
        self.kits.init()
        self.proposals = proposals.Proposals(self.team, self.tasks)
        self.proposals.init()
        self.verifier = verify.Verifier(join_store, clock)
        self.verifier.init()
        self.proofs = task_proof.Proofs(self.tasks, ai=_proof_ai(config, claude_key, claude_model))
        self.proofs.init()
        self.store_requests = store_requests.StoreRequests(
            config.db_path, clock,
            ai=lambda prompt: ai_client.chat_json(
                review_ollama, config.support_model, prompt,
                timeout=45, num_predict=700, temperature=0.1,
                claude_key=claude_key, claude_model=claude_model,
                label="store request verifier", prefer_claude=bool(claude_key),
            ),
        )
        self.store_requests.init()
        self.voluntary_prs = voluntary_prs.VoluntaryPRs(
            self.team,
            ai=lambda prompt: ai_client.chat_json(
                review_ollama, config.support_model, prompt,
                timeout=60, num_predict=360, temperature=0.1,
                claude_key=claude_key, claude_model=claude_model,
                label="voluntary PR review", prefer_claude=bool(claude_key),
            ),
        )
        self.voluntary_prs.init()
        self.sanctions = sanctions.Sanctions(self.team)
        self.task_rules = task_rules.Rules(self.tasks)
        self.task_rules.init()
        self.notifier = notify.Notifier(self.tasks, keyfile=config.vapid_key_path)
        self.notifier.init()
        try:
            self.notifier.public_key()      # made here, by the service user; the worker only reads it
        except OSError:
            log.warning("Could not make the desktop notification key")
        self.proof_limit = RateLimiter(10, 3600, clock)
        self.team_mail = team_mail.Sender(self.team, join_store, config)
        self.internal_token = internal_routes.load_token(config.team_internal_token_paths)
        self.ip_hmac_key = applications.load_ip_hmac_key(config.ip_hmac_key_paths, config.db_path)
        self.account_internal = applications.InternalAccountClient(
            config.account_internal_url, self.internal_token)
        self.account_check_ip = RateLimiter(40, 3600, clock)
        self.account_check_discord = RateLimiter(30, 3600, clock)
        self.join.on_created = self._applied
        self.staff = staff.Staff(join_store, config.staff_token_paths, self.join.accounts, clock,
                                 team=self.team, on_change=self.team_mail.soon)
        self.staff.on_restore = self._cleared
        self.staff.community_lookup = (identity.FileCommunityLookup(config.community_accounts_path)
                                       if config.community_accounts_path else None)
        self.staff.community_url = config.community_profile_url
        self.member_commands = member_commands.Commands(
            self.tasks, self.proofs, lambda who, action, ref, detail: self.staff.record(who, action, ref, detail))
        self.staff.auth = staff_auth.StaffAuth(
            staff_auth.load_public_key(config.staff_ticket_key_paths), self.team, clock, join_store)
        self.reviews = reviews.Reviews(join_store, clock, ai=lambda text: reviews.ai_verdict(
            review_ollama, config.support_model, text,
            claude_key=claude_key, claude_model=claude_model))
        self.reviews.init()
        self.site_auth = reviews.SiteAuth(
            staff_auth.load_public_key(config.site_ticket_key_paths), None, clock, join_store)
        self.community = community.Community(config.discord_invite, clock, stats_url=config.community_stats_url)
        oauth_base = config.oauth_base_url or config.site_url.replace(
            "https://www.rayelinux.com", "https://rayelinux.com")
        self.join_oauth = join_oauth.JoinOAuth(
            oauth_base,
            discord_paths=config.discord_oauth_paths,
            github_paths=config.github_oauth_paths,
            clock=clock,
        )
        self.avatar_dir = Path(config.db_path).parent / "team-avatars"
        self._clock = clock
        self._team_cache = None
        self._avatars_cache = None
        self._team_lock = threading.Lock()

    def public_team(self):
        with self._team_lock:
            checked = {}
            try:
                with (self.avatar_dir / team_avatars.ROSTER_FILE).open() as roster:
                    snapshot = json.load(roster)
                    # the grants worker replaces this file only after reading every member
                    checked = {"checked_at": int(os.fstat(roster.fileno()).st_mtime)}
            except (OSError, ValueError):
                snapshot = None
            rows = self.team.public_members() if snapshot is None else snapshot
            now = self._clock()
            if self._team_cache:
                expires, previous_rows, payload = self._team_cache
                if now < expires and rows == previous_rows:
                    return {**payload, **checked}
            groups = {key: [] for key, _ in TEAM_GROUPS}
            if snapshot is None:
                members = []
                for row in rows:
                    roles = {role.removeprefix("site:") for role in json.loads(row["roles"])}
                    settings = [key for key, group_roles in TEAM_GROUPS
                                if roles & group_roles and (key != "moderators" or not row["probation"])]
                    members.append((row["discord"], row["discord_id"], settings, []))
            else:
                members = snapshot
            for name, discord_id, roles, role_names in members:
                public_roles = [key for key in groups if key in roles]
                if not public_roles:
                    continue
                filename = (discord_id or "") + ".png"
                avatar = None
                if (re.fullmatch(team_avatars.FILENAME, filename)
                        and (self.avatar_dir / filename).is_file()):
                    avatar = AVATAR_ROUTE + filename
                entry = {"name": name, "avatar": avatar, "roles": public_roles}
                if role_names:
                    entry["role_names"] = role_names
                if re.fullmatch(r"[0-9]{1,20}", discord_id or ""):
                    entry["id"] = discord_id
                for key in public_roles if snapshot is not None else public_roles[:1]:
                    groups[key].append(entry)
            payload = {"groups": [{"key": key, "members": members}
                                  for key, members in groups.items() if members]}
            self._team_cache = (now + 60, rows, payload)
            self._avatars_cache = None
            return {**payload, **checked}

    def public_team_avatars(self):
        payload = self.public_team()
        with self._team_lock:
            now = self._clock()
            paths = sorted({
                member["avatar"]
                for group in payload["groups"]
                for member in group["members"]
                if member["avatar"]
            })
            if self._avatars_cache:
                expires, cached_paths, bundle = self._avatars_cache
                if now < expires and paths == cached_paths:
                    return bundle
            avatars = {}
            for route in paths:
                filename = route.removeprefix(AVATAR_ROUTE)
                if not re.fullmatch(team_avatars.FILENAME, filename):
                    continue
                try:
                    with (self.avatar_dir / filename).open("rb") as image:
                        body = image.read(team_avatars.MAX_BYTES + 1)
                    if len(body) <= team_avatars.MAX_BYTES and body.startswith(team_avatars.PNG):
                        avatars[route] = "data:image/png;base64," + base64.b64encode(body).decode("ascii")
                except OSError:
                    continue
            bundle = {"avatars": avatars}
            self._avatars_cache = (now + 60, paths, bundle)
            return bundle


    def require_discord(self):
        """Discord is optional; only an explicit config.join_require_discord = "1" requires it."""
        switch = getattr(self.config, "join_require_discord", "0")
        return switch in ("1", "true", "yes", "on")

    def require_github(self, role=None):
        """These roles connect GitHub (config.join_require_github). Never without the
        GitHub sign-in: a missing setting must not close the form."""
        if role is not None and role not in applications.GITHUB_REQUIRED:
            return False
        switch = getattr(self.config, "join_require_github", "auto")
        return "github" in self.join_oauth.providers and switch not in ("0", "false", "no", "off")

    def require_account(self):
        """A linked Raye Account is needed to apply (config.join_require_account)."""
        switch = getattr(self.config, "join_require_account", "auto")
        if switch == "auto":
            return self.site_auth.enabled()
        return switch in ("1", "true", "yes", "on")

    def _applied(self, ref):
        """A new application: moderated first. The word list answers in the
        request (a blocked one is never seen by staff); the local AI can take
        a while, so it runs in the background, and only a cleared application
        gets the "received" mail, its start score and the staff channel."""
        if self.moderator.precheck_now(ref) == "blocked":
            return

        def work():
            try:
                result = self.moderator.check(ref)
            except Exception:   # left "checking": the ten-minute loop tries again
                log.exception("application moderation failed")
                return
            if result is None:
                log.warning("application moderation found nothing to check")

        if self.join.background:
            threading.Thread(target=work, daemon=True).start()
        else:
            work()

    def _auto_decide_application(self, ref, decision, reason):
        """Apply an AI application decision ('accept' or 'decline') automatically.
        Returns True when the application was decided automatically (no human needed).
        Owner-managed roles (such as moderator) always wait for human review."""
        row = self.join.store.get(ref)
        if not row or row["status"] != "pending" or row.get("moderation") == "restored":
            return False
        note = ("AI review: " + reason) if reason else "AI review"
        if row["role"] in team.OWNER_ROLES:
            if reason:
                self.staff.add_note(ref, "ai", "AI review (%s): %s" % (decision, reason))
            return False
        if decision == "accept" and row.get("moderation") == "clear":
            try:
                if self.staff.act(ref, "accepted", "ai", note) == "accepted":
                    log.info("application %s auto-accepted by AI", ref)
                    return True
            except staff.NoContact:
                self.staff.add_note(ref, "ai", "AI recommended accept, waiting for Discord or Raye Community link")
                return False
            except team.GithubTaken as exc:
                self.staff.add_note(ref, "ai", "AI recommended accept, GitHub conflict (%s)" % exc)
                return False
        elif decision == "decline":
            if self.staff.act(ref, "declined", "ai", note) == "declined":
                log.info("application %s auto-declined by AI", ref)
                return True
        elif decision == "review" and reason:
            self.staff.add_note(ref, "ai", note)
        return False

    def _cleared(self, ref):
        """Moderation let it through (or staff restored it): run AI review &
        score. If AI clearly accepts or declines, handle automatically (no human
        needed); otherwise send the 'received' mail and notify staff."""
        decision, reason = None, ""
        try:
            _, decision, reason = self.team.review_application(ref)
        except Exception:   # the score is worked out again at acceptance
            log.exception("start score failed")
        if decision and self._auto_decide_application(ref, decision, reason):
            self.team_mail.process_once()
            return
        self.team.queue_mail(ref, "received")
        self.join.notify_soon()
        self.team_mail.process_once()

    def _rechecked(self, ref):
        """Previously unchecked application just cleared moderation: run AI
        review and auto-decide without duplicating the 'received' mail."""
        decision, reason = None, ""
        try:
            _, decision, reason = self.team.review_application(ref)
        except Exception:
            log.exception("recheck start score failed")
        if decision and self._auto_decide_application(ref, decision, reason):
            self.team_mail.process_once()

    def retry_unreviewed_applications(self):
        """Retry AI review for pending applications whose previous AI review
        timed out or ran before moderation cleared."""
        with closing(self.join.store._connect()) as conn:
            refs = [r[0] for r in conn.execute(
                "SELECT a.id FROM applications a WHERE a.status = 'pending'"
                " AND COALESCE(a.moderation, '') IN ('clear', 'flagged')"
                " AND (a.start_score IS NULL"
                "  OR a.start_reasons LIKE '%AI review not reached%'"
                "  OR (a.moderation = 'clear' AND NOT EXISTS ("
                "      SELECT 1 FROM staff_notes n WHERE n.app_id = a.id AND n.staff = 'ai')))"
                " ORDER BY a.created_at LIMIT 20")]
        done = 0
        for ref in refs:
            try:
                _, decision, reason = self.team.review_application(ref)
                if decision and self._auto_decide_application(ref, decision, reason):
                    done += 1
            except Exception:
                log.exception("retry AI review of %s failed", ref)
        if done:
            self.team_mail.process_once()
        return done


def _proof_ai(config, claude_key=None, claude_model=None):
    """Claude AI ONLY when configured (never Ollama) for GitHub PR diff & proof
    review; optionally cross-checked by Groq."""
    review_ollama = None if claude_key else config.support_ollama_url
    def ask(task, text, ev):
        shown = {"task": {"title": task["title"], "details": task["details"]},
                 "checked_link_data": ev, "member_text": text}
        local = task_proof.ai_verdict(
            review_ollama, config.support_model, shown,
            claude_key=claude_key, claude_model=claude_model,
            prefer_claude=bool(claude_key))
        if not config.groq_api_key:
            return local
        second = task_proof.second_verdict(config.groq_api_key, config.groq_model, shown)
        return task_proof.combine(local, second, True)
    return ask


class BadRequest(Exception):
    def __init__(self, status: HTTPStatus = HTTPStatus.BAD_REQUEST):
        super().__init__(status.phrase)
        self.status = status


class Handler(BaseHTTPRequestHandler):
    server_version = "raye-site"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 15

    @property
    def app(self) -> App:
        return self.server.app

    # logging: path only, never the query string (it carries tokens)

    def log_message(self, fmt, *args):
        pass

    def log_request(self, code="-", size="-"):
        path = urllib.parse.urlsplit(getattr(self, "path", "")).path
        code = getattr(code, "value", code)
        log.info("%s %s %s", getattr(self, "command", "-"), path[:100], code)

    # responses

    def _send(self, status: int, body: bytes, ctype: str, extra=None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        extra = extra or {}
        if "Cache-Control" not in extra:
            self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if ctype.startswith("text/html") and "Content-Security-Policy" not in (extra or {}):
            self.send_header("Content-Security-Policy", PAGE_CSP)
            self.send_header("X-Frame-Options", "DENY")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, payload: dict, extra=None) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8", extra)

    def _page(self, status: int, kind: str, lang, form_action=None, token=None,
              extra=None) -> None:
        body = pages.render(kind, lang, form_action, token).encode("utf-8")
        self._send(status, body, "text/html; charset=utf-8", extra)

    def _text(self, status: int, text: str) -> None:
        self._send(status, text.encode(), "text/plain; charset=utf-8")

    # request parsing

    def _ip(self) -> str:
        return client_ip(self.client_address[0], self.headers.get("X-Real-IP"),
                         self.app.config.trusted_proxies)

    def _route(self) -> tuple[str, dict]:
        parts = urllib.parse.urlsplit(self.path)
        try:
            query = urllib.parse.parse_qs(parts.query, max_num_fields=10)
        except ValueError:
            raise BadRequest()
        return parts.path, {k: v[0] for k, v in query.items()}

    def _read_body(self, max_body: int = MAX_BODY) -> tuple[str, dict]:
        """('json'|'form', fields). Raises BadRequest."""
        if "chunked" in self.headers.get("Transfer-Encoding", "").lower():
            raise BadRequest(HTTPStatus.LENGTH_REQUIRED)
        length = self.headers.get("Content-Length")
        if length is None:
            raise BadRequest(HTTPStatus.LENGTH_REQUIRED)
        try:
            size = int(length)
        except ValueError:
            raise BadRequest(HTTPStatus.BAD_REQUEST)
        if size < 0:
            raise BadRequest(HTTPStatus.BAD_REQUEST)
        if size > max_body:
            raise BadRequest(HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        raw = self.rfile.read(size)
        ctype = self.headers.get("Content-Type", "").split(";")[0].strip().lower()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise BadRequest(HTTPStatus.BAD_REQUEST)
        if ctype == "application/json":
            try:
                data = json.loads(text)
            except (ValueError, RecursionError):
                raise BadRequest(HTTPStatus.BAD_REQUEST)
            if not isinstance(data, dict):
                raise BadRequest(HTTPStatus.BAD_REQUEST)
            return "json", data
        if ctype == "application/x-www-form-urlencoded":
            try:
                fields = urllib.parse.parse_qs(text, keep_blank_values=True,
                                               max_num_fields=20, strict_parsing=False)
            except ValueError:
                raise BadRequest(HTTPStatus.BAD_REQUEST)
            return "form", {k: v[0] for k, v in fields.items()}
        raise BadRequest(HTTPStatus.UNSUPPORTED_MEDIA_TYPE)

    # verbs

    def _reject(self, exc: BadRequest) -> None:
        # whatever is left of this request must not be read as the next one
        self.close_connection = True
        self._json(exc.status.value, {"ok": False, "error": "bad_request"})

    def do_GET(self):
        if self.headers.get("Content-Length") or self.headers.get("Transfer-Encoding"):
            # a body we will not read must not be taken for the next request
            self.close_connection = True
        try:
            path, query = self._route()
        except BadRequest as exc:
            return self._reject(exc)
        if path == "/api/health":
            return self._text(200, "ok\n")
        if path == member_page.CSS_PATH:
            return self._send(200, member_css.CSS.encode(), "text/css; charset=utf-8",
                              {"Cache-Control": "public, max-age=3600"})
        if path == member_page.PATH:
            return member_page.handle(self, "GET", path, query)
        if path.startswith("/api/staff/"):
            return staff_routes.handle(self, "GET", path, query)
        if path.startswith("/api/site/") or path == "/api/reviews":
            return reviews.handle(self, "GET", path, query)
        if path.startswith("/api/team/internal/"):
            return internal_routes.handle(self, "GET", path)
        if path == "/api/confirm":
            return self._link_page("confirm", query.get("t"))
        if path == "/api/unsubscribe":
            return self._link_page("unsubscribe", query.get("t"))
        if path == "/api/community":
            return self._json(*self.app.community.status(),
                              extra={"Cache-Control": "public, max-age=300"})
        if path == "/api/oauth/status":
            return self._oauth_status()
        if path in ("/api/oauth/discord/start", "/api/oauth/github/start"):
            return self._oauth_start(path.split("/")[3], query.get("return"))
        if path in ("/api/oauth/discord/callback", "/api/oauth/github/callback"):
            return self._oauth_callback(path.split("/")[3], query)
        if path == "/api/team/verify":
            return self._verify_page(query.get("ref"), query.get("code"))
        if path == "/api/team/task":
            return self._task_page(query.get("t"))
        if path == voluntary_prs.PATH:
            return self._voluntary_page(query.get("t"))
        if path == "/api/team/link-account":
            return self._link_account_page(query.get("t"))
        if path == "/api/team/github":
            return self._link_github(failed="oauth_error" in query)
        if path == "/api/team/public":
            return self._json(200, self.app.public_team(),
                              extra={"Cache-Control": "public, max-age=300"})
        if path == AVATARS_BUNDLE_ROUTE:
            return self._json(200, self.app.public_team_avatars(),
                              extra={"Cache-Control": "public, max-age=300"})
        if path.startswith(AVATAR_ROUTE):
            return self._team_avatar(path[len(AVATAR_ROUTE):])
        if path == "/api/bugs":
            return self._json(*self.app.feed.topics())
        if path.startswith("/api/bugs/"):
            return self._json(*self.app.feed.topic(path[len("/api/bugs/"):]))
        if path in ("/api/subscribe", "/api/support/chat", "/api/support/bug", "/api/join"):
            return self._text(405, "method not allowed\n")
        return self._page(404, "not_found", None)

    def _team_avatar(self, filename):
        if re.fullmatch(team_avatars.FILENAME, filename) and any(
            member["avatar"] == AVATAR_ROUTE + filename
            for group in self.app.public_team()["groups"] for member in group["members"]
        ):
            try:
                with (self.app.avatar_dir / filename).open("rb") as image:
                    body = image.read(team_avatars.MAX_BYTES + 1)
                if len(body) <= team_avatars.MAX_BYTES and body.startswith(team_avatars.PNG):
                    return self._send(200, body, "image/png",
                                      extra={"Cache-Control": "public, max-age=3600"})
            except OSError:
                pass
        return self._page(404, "not_found", None)

    def do_HEAD(self):
        self.do_GET()

    def do_POST(self):
        try:
            path, query = self._route()
            if path == "/api/support/chat":
                return self._support()
            if path == "/api/support/bug":
                return self._bug()
            if path == "/api/join":
                return self._join()
            if path == "/api/join/account-check":
                return self._join_account_check()
            if path == "/api/oauth/disconnect":
                return self._oauth_disconnect()
            if path == "/api/team/link-account":
                kind, fields = self._read_body()
                return self._link_account_post(fields)
            if path == "/api/team/github":
                kind, fields = self._read_body()
                return self._link_github(fields)
            if path in (member_page.ANSWER_PATH, member_page.PROOF_PATH):
                return member_page.handle(self, "POST", path, query)
            if path == "/api/team/link-discord":
                return self._link_discord()
            if path.startswith("/api/staff/"):
                return staff_routes.handle(self, "POST", path, query)
            if path.startswith("/api/site/") or path in ("/api/reviews", "/api/reviews/delete"):
                return reviews.handle(self, "POST", path, query)
            if path.startswith("/api/team/internal/"):
                return internal_routes.handle(self, "POST", path)
            if path == "/api/team/verify":
                kind, fields = self._read_body()
                return self._verify_page(fields.get("ref"), fields.get("code"), fields.get("url"), True)
            if path == "/api/team/task/proof":
                return self._task_proof()
            if path == voluntary_prs.PATH:
                return self._voluntary_submit()
            if path == "/api/team/task":
                kind, fields = self._read_body()
                return self._task_answer(fields.get("t"), fields.get("answer"))
            if path not in ("/api/subscribe", "/api/confirm", "/api/unsubscribe"):
                self.close_connection = True
                return self._page(404, "not_found", None)
            kind, fields = self._read_body()
        except BadRequest as exc:
            return self._reject(exc)
        if path == "/api/subscribe":
            return self._subscribe(kind, fields)
        token = fields.get("t") or query.get("t")
        if path == "/api/confirm":
            return self._link_post("confirm", token, truthy(fields.get("news")))
        return self._link_post("unsubscribe", token)

    def _not_allowed(self):
        self._text(405, "method not allowed\n")

    do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _not_allowed

    # signup

    def _subscribe(self, kind: str, fields: dict):
        lang = parse_lang(fields.get("lang"))
        as_json = kind == "json" or "application/json" in self.headers.get("Accept", "")

        def answer(status, key, extra=None):
            if as_json:
                return self._json(status, {"ok": key == "ok", "error": None if key == "ok" else key,
                                           "message": ANSWERS[key][lang]}, extra)
            page = {"ok": "subscribed", "email": "bad_email", "consent": "no_consent",
                    "rate": "rate"}[key]
            return self._page(status, page, lang, extra=extra)

        ip = self._ip()
        if not self.app.signups.hit(ip):
            return answer(429, "rate", {"Retry-After": str(self.app.signups.retry_after(ip))})
        if fields.get("website"):
            return answer(200, "ok")  # a robot filled the hidden field
        email = normalise_email(fields.get("email"))
        if email is None:
            return answer(400, "email")
        if not truthy(fields.get("consent")):
            return answer(400, "consent")
        if self.app.store.queued_last_hour() >= self.app.global_cap:
            log.warning("global signup cap reached")
            return answer(429, "rate", {"Retry-After": "600"})
        # a "news" field is ignored here: that choice is made on the
        # confirmation page, by whoever owns the address
        if self.app.store.subscribe(email, lang):
            self.app.worker.wake()
        return answer(200, "ok")

    # bug reports

    def _bug(self):
        b = self.app.bugs

        def answer(status, code=None, extra=None):
            if code:
                self.close_connection = True
            self._json(status, {"ok": code is None, "error": code}, extra)

        if not b.ready():
            return answer(503, "not_configured")
        try:
            kind, fields = self._read_body(bugs.MAX_BODY)
        except BadRequest as exc:
            code = "too_large" if exc.status == HTTPStatus.REQUEST_ENTITY_TOO_LARGE else "bad_request"
            return answer(exc.status.value, code)
        if kind != "json":
            return answer(415, "bad_request")
        if fields.get("website"):
            return answer(200)  # a robot filled the hidden field
        try:
            report = bugs.validate(fields)
        except ValueError as exc:
            return answer(400, str(exc))
        ip = self._ip()
        if not b.limiter.hit(ip):
            return answer(429, "rate_limited", {"Retry-After": str(b.limiter.retry_after(ip))})
        if not b.everyone.hit("all"):
            return answer(429, "rate_limited", {"Retry-After": "600"})
        if not b.handle(report):
            return answer(502, "not_sent")
        return answer(200)

    # join the team

    def _join(self):
        j = self.app.join
        lang = "fr"
        as_json = True

        def answer(status, key, extra=None, ref=None):
            if key != "ok":
                self.close_connection = True
            if as_json:
                payload = {"ok": key == "ok", "error": None if key == "ok" else key,
                           "message": JOIN_ANSWERS[key][lang]}
                if ref:
                    payload["reference"] = ref
                return self._json(status, payload, extra)
            return self._page(status, JOIN_PAGES.get(key, "join_error"), lang, extra=extra)

        try:
            kind, fields = self._read_body(applications.MAX_BODY)
        except BadRequest as exc:
            return answer(exc.status.value, "too_long" if exc.status ==
                          HTTPStatus.REQUEST_ENTITY_TOO_LARGE else "bad_request")
        lang = "en" if fields.get("lang") == "en" else "fr"
        as_json = kind == "json" or "application/json" in self.headers.get("Accept", "")
        if fields.get("website"):
            return answer(200, "ok")  # a robot filled the hidden field
        sid = join_oauth.parse_cookie(self.headers.get("Cookie"))
        connected = self.app.join_oauth.connected(sid)
        if self.app.require_discord() and not connected["discord"]:
            return answer(400, "discord_link")
        if connected["discord"]:
            fields = dict(fields)
            fields["discord"] = connected["discord"]["username"]
        if connected["github"]:
            fields = dict(fields)
            fields["github"] = connected["github"]["username"]
        site_acct = reviews.site_account(self)
        if self.app.require_account() and not site_acct and not fields.get("account_token"):
            return answer(400, "account_link")
        need_github = self.app.require_github(str(fields.get("role")))
        if need_github and not connected["github"]:
            return answer(400, "github_link")
        account_id = None
        raye_os = None
        email_verified = False
        if site_acct:
            if self.app.account_internal and self.app.account_internal.ready():
                st = self.app.account_internal.check_status(site_acct["id"])
                if st is not None and (not st["exists"] or not st["email_verified"] or st["suspended"]):
                    return answer(400, "not_accepted")
            account_id = site_acct["id"]
            raye_os = site_acct.get("raye_os")
            if site_acct.get("email"):
                fields = dict(fields)
                fields["email"] = site_acct["email"]
                email_verified = True
        try:
            app = applications.validate(fields)
        except ValueError as exc:
            return answer(400, str(exc))
        if connected["discord"]:
            app["discord_verified"] = True
            app["discord_id"] = connected["discord"]["id"]
        if connected["github"]:
            app["github_id"] = connected["github"]["id"]
            if need_github and self.app.team.github_is_other(
                    app["github_id"], app["discord"], app.get("discord_id"), account_id):
                return answer(409, "github_taken")
        # only well-formed applications count: a typo must not lock anyone out
        ip = self._ip()
        ip_hash = applications.hash_ip(self.app.ip_hmac_key, ip)
        if not j.limiter.hit(ip):
            return answer(429, "rate", {"Retry-After": str(j.limiter.retry_after(ip))})
        if not j.everyone.hit("all"):
            log.warning("global application cap reached")
            return answer(429, "rate", {"Retry-After": "600"})
        try:
            ref = j.submit(app, account_id=account_id, ip_hash=ip_hash,
                           raye_os=raye_os, email_verified=email_verified)
        except ValueError as exc:
            if str(exc) == "not_accepted":
                self.app.join_oauth.clear(sid)
            return answer(400, str(exc))
        self.app.join_oauth.clear(sid)
        if (j.store.get(ref) or {}).get("moderation") == "blocked":
            return answer(400, "not_accepted")
        return answer(200, "ok", ref=ref)

    def _join_account_check(self):
        """POST /api/join/account-check: after Discord OAuth + strict rate limit,
        returns the sign-in and sign-up links back to this application form for
        the typed address, without saying whether it has a Raye account."""
        try:
            kind, fields = self._read_body(1024)
        except BadRequest as exc:
            return self._reject(exc)
        if kind != "json":
            return self._json(415, {"ok": False, "error": "bad_request"})
        lang = "en" if fields.get("lang") == "en" else "fr"
        sid = join_oauth.parse_cookie(self.headers.get("Cookie"))
        connected = self.app.join_oauth.connected(sid)
        if self.app.require_discord() and not connected["discord"]:
            return self._json(400, {"ok": False, "error": "discord_link",
                                    "message": JOIN_ANSWERS["discord_link"][lang]})
        ip = self._ip()
        if not self.app.account_check_ip.hit(ip):
            return self._json(429, {"ok": False, "error": "rate", "message": JOIN_ANSWERS["rate"][lang]},
                              {"Retry-After": str(self.app.account_check_ip.retry_after(ip))})
        if connected["discord"] and not self.app.account_check_discord.hit(connected["discord"]["id"]):
            return self._json(429, {"ok": False, "error": "rate", "message": JOIN_ANSWERS["rate"][lang]},
                              {"Retry-After": str(self.app.account_check_discord.retry_after(connected["discord"]["id"]))})
        email = normalise_email(fields.get("email"))
        if email is None:
            return self._json(400, {"ok": False, "error": "email", "message": JOIN_ANSWERS["email"][lang]})
        ret = join_oauth.safe_return_path(fields.get("return"))
        enc_ret = urllib.parse.quote(ret, safe="/")
        enc_email = urllib.parse.quote(email, safe="")
        signin_url = f"/api/site/auth/start?return={enc_ret}&email={enc_email}"
        signup_url = f"/api/site/auth/start?return={enc_ret}&screen=signup&email={enc_email}"
        site_acct = reviews.site_account(self)
        if site_acct and site_acct.get("email") == email:
            return self._json(200, {
                "ok": True, "linked": True, "matches": True, "exists": True,
                "name": site_acct["name"], "email": site_acct["email"],
                "signin_url": signin_url, "signup_url": signup_url,
            })
        # Never says whether another address has a Raye account (or a suspended
        # one): the form offers both buttons and the join itself checks the account.
        return self._json(200, {
            "ok": True,
            "linked": bool(site_acct),
            "matches": False,
            "exists": None,
            "name": site_acct["name"] if site_acct else None,
            "email": site_acct["email"] if site_acct else None,
            "signin_url": signin_url,
            "signup_url": signup_url,
        })

    # self-service Raye Account linking for already-accepted team members

    LINK_COOKIE = "raye_link_token"

    def _link_cookie_get(self):
        return reviews._cookies(self).get(self.LINK_COOKIE)

    def _link_account_page(self, query_token):
        if self._limited():
            return
        token = query_token or self._link_cookie_get()
        member = self.app.team.check_link_token(token)
        if member is None:
            body = pages.render_link_account("invalid", None, None, None, None)
            return self._send(404, body.encode("utf-8"), "text/html; charset=utf-8")
        extra = {}
        if query_token:
            extra["Set-Cookie"] = (f"{self.LINK_COOKIE}={query_token}; Path=/api/team/link-account; "
                                   f"Max-Age=1800; HttpOnly; Secure; SameSite=Lax")
        acct = reviews.site_account(self)
        state = "confirm" if (acct and acct.get("email")) else "ask"
        body = pages.render_link_account(state, member, acct, member.get("lang"), token)
        return self._send(200, body.encode("utf-8"), "text/html; charset=utf-8", extra)

    def _link_discord(self):
        """A member without Discord links it later: signed in with the Raye
        account, and "Connect Discord" (OAuth) done in this browser."""
        acct = reviews.site_account(self)
        connected = self.app.join_oauth.connected(join_oauth.parse_cookie(self.headers.get("Cookie")))
        if not acct:
            return self._json(401, {"ok": False, "error": "account_link"})
        if not connected["discord"]:
            return self._json(400, {"ok": False, "error": "discord_link"})
        d = connected["discord"]
        name = self.app.team.link_discord(acct["id"], d["username"], d["id"])
        if name is None:
            return self._json(409, {"ok": False, "error": "cannot"})
        self.app.team_mail.soon()
        return self._json(200, {"ok": True})

    def _link_github(self, fields=None, failed=False):
        """A present member connects GitHub: Discord (OAuth) says who they are, no Raye
        account needed. GET shows the next step; only the POST of the last one, with the
        token of this session and this GitHub account, changes the record."""
        if self._limited():
            return
        lang = "fr" if self.headers.get("Accept-Language", "").lower().startswith("fr") else "en"
        oauth, team_ = self.app.join_oauth, self.app.team

        def show(status, state, **more):
            body = pages.render_link_github(state, lang, failed=failed, **more)
            self._send(status, body.encode("utf-8"), "text/html; charset=utf-8")

        if not all(oauth.available().values()):
            return show(503, "off")
        sid = join_oauth.parse_cookie(self.headers.get("Cookie"))
        connected = oauth.connected(sid)
        discord, github = connected["discord"], connected["github"]
        if not discord:
            return show(200, "discord")
        name = team_.by_discord_id(discord["id"])
        if name is None:
            return show(403, "unknown")
        member = team_.member(name)
        if not github:
            return show(200, "github", member=member)
        token = hashlib.sha256(f"link-github:{sid}:{discord['id']}:{github['id']}".encode()).hexdigest()
        if fields is None:
            return show(200, "confirm", member=member, github=github["username"], token=token)
        origin = self.headers.get("Origin")
        if (origin not in (None, "null") + reviews.ORIGINS
                or not hmac.compare_digest(str(fields.get("t")).encode(), token.encode())):
            return show(403, "retry", member=member)
        try:
            name = team_.link_github(discord["id"], github["username"], github["id"])
        except team.GithubTaken:
            oauth.disconnect(sid, "github")
            return show(409, "taken", member=member)
        if name is None:
            return show(403, "unknown")
        oauth.clear(sid)
        return show(200, "done", member=team_.member(name))

    def _link_account_post(self, fields):
        if self._limited():
            return
        token = fields.get("t") or self._link_cookie_get()
        action = fields.get("action") or "confirm"
        member = self.app.team.check_link_token(token)
        if member is None:
            body = pages.render_link_account("invalid", None, None, None, None)
            return self._send(404, body.encode("utf-8"), "text/html; charset=utf-8")
        if action == "switch":
            self.app.site_auth.close(reviews._cookies(self).get(reviews.SESSION_COOKIE))
            return self._send(302, b"", "text/plain; charset=utf-8", {
                "Location": "/api/site/auth/start?return=/api/team/link-account",
                "Set-Cookie": reviews._cookie(reviews.SESSION_COOKIE, "", "/api/", 0),
            })
        acct = reviews.site_account(self)
        if not acct or not acct.get("email"):
            body = pages.render_link_account("ask", member, None, member.get("lang"), token)
            return self._send(400, body.encode("utf-8"), "text/html; charset=utf-8")
        try:
            _, changed = self.app.team.complete_self_link(
                token, acct["id"], acct["email"], raye_os=acct.get("raye_os"))
        except ValueError as exc:
            body = pages.render_link_account("error", member, acct, member.get("lang"), token,
                                             error=str(exc))
            return self._send(409, body.encode("utf-8"), "text/html; charset=utf-8")
        updated = self.app.team.member(member["discord"]) or member
        body = pages.render_link_account("done", updated, acct, updated.get("lang"), None,
                                         email_changed=changed)
        return self._send(200, body.encode("utf-8"), "text/html; charset=utf-8", {
            "Set-Cookie": f"{self.LINK_COOKIE}=; Path=/api/team/link-account; Max-Age=0; HttpOnly; Secure; SameSite=Lax",
        })

    # OAuth connect for "Join the team" (Discord / GitHub)

    def _oauth_cookie(self, sid: str) -> str:
        # the form lives on www, the provider returns to the bare domain (its registered
        # callback): the cookie must be valid on both, or the callback never finds it
        host = urllib.parse.urlparse(self.app.join_oauth.base_url).hostname or ""
        domain = "; Domain=rayelinux.com" if host == "rayelinux.com" or host.endswith(".rayelinux.com") else ""
        return (f"{join_oauth.COOKIE_NAME}={sid}; HttpOnly; Secure; SameSite=Lax; "
                f"Path=/api/; Max-Age={join_oauth.SESSION_TTL}{domain}")

    def _oauth_status(self):
        sid = join_oauth.parse_cookie(self.headers.get("Cookie"))
        return self._json(200, dict(self.app.join_oauth.status(sid),
                                    require={"github": self.app.require_github()}))

    def _oauth_start(self, provider: str, return_to: str | None):
        sid = join_oauth.parse_cookie(self.headers.get("Cookie"))
        started = self.app.join_oauth.start(provider, sid, return_to)
        if started is None:
            return self._json(503, {"ok": False, "error": "not_configured"})
        new_sid, url = started
        return self._send(302, b"", "text/plain; charset=utf-8", extra={
            "Location": url,
            "Set-Cookie": self._oauth_cookie(new_sid),
        })

    def _oauth_callback(self, provider: str, query: dict):
        sid = join_oauth.parse_cookie(self.headers.get("Cookie"))
        ret, ok = self.app.join_oauth.finish(provider, sid, query.get("code"), query.get("state"))
        flag = f"oauth={provider}" if ok else f"oauth_error={provider}"
        return self._send(302, b"", "text/plain; charset=utf-8", extra={
            "Location": f"{ret}?{flag}#apply",
        })

    def _oauth_disconnect(self):
        try:
            kind, fields = self._read_body(1024)
        except BadRequest as exc:
            return self._reject(exc)
        if kind != "json":
            return self._json(415, {"ok": False, "error": "bad_request"})
        provider = fields.get("provider")
        if provider not in join_oauth.PROVIDERS:
            return self._json(400, {"ok": False, "error": "bad_request"})
        sid = join_oauth.parse_cookie(self.headers.get("Cookie"))
        self.app.join_oauth.disconnect(sid, provider)
        payload = self.app.join_oauth.status(sid)
        payload["ok"] = True
        return self._json(200, payload)

    # help bubble

    def _support(self):
        s = self.app.support

        def refuse(status, code, extra=None):
            self.close_connection = True
            self._json(status, {"ok": False, "error": code}, extra)

        if not s.enabled() or not s.kb:
            return refuse(503, "not_configured")
        try:
            kind, fields = self._read_body(support.MAX_BODY)
        except BadRequest as exc:
            code = "too_large" if exc.status == HTTPStatus.REQUEST_ENTITY_TOO_LARGE else "bad_request"
            return refuse(exc.status.value, code)
        if kind != "json":
            return refuse(415, "bad_request")
        ip = self._ip()
        if not s.limiter.hit(ip):
            return refuse(429, "rate_limited", {"Retry-After": str(s.limiter.retry_after(ip))})
        try:
            lang, messages = support.validate(fields)
        except ValueError as exc:
            return refuse(400, str(exc))
        if not s.enter():
            return refuse(503, "busy", {"Retry-After": "20"})
        try:
            self._support_stream(s, *s.prepare(lang, messages))
        finally:
            s.leave()

    def _support_stream(self, s, body, sources):
        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store, no-transform")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Connection", "close")
        self.end_headers()

        def send(raw: bytes):
            self.wfile.write(raw)
            self.wfile.flush()

        def event(name, data):
            head = f"event: {name}\n" if name else ""
            send((head + "data: " + json.dumps(data, ensure_ascii=False) + "\n\n").encode())

        try:
            event("meta", {"sources": sources})
            for piece in s.stream(body, lambda: send(b": wait\n\n")):
                event(None, {"t": piece})
        except (BrokenPipeError, ConnectionResetError):
            s.count(True)   # the visitor left; model errors come as RuntimeError
            return
        except Exception:   # model down, timeout, bad stream
            s.count(False)
            try:
                event("error", {"code": "model_unavailable"})
            except OSError:
                pass
            return
        s.count(True)
        try:
            event("done", {})
        except OSError:
            pass

    # links

    def _limited(self) -> bool:
        ip = self._ip()
        if self.app.links.hit(ip):
            return False
        self._page(429, "rate", None, extra={"Retry-After": str(self.app.links.retry_after(ip))})
        return True

    def _verify_page(self, ref, code, url=None, check=False):
        """The follow-up page of an application's ownership code (verify.py): the code, where
        it can go, and a button that looks for it now in the page the applicant names."""
        v = self.app.verifier
        view = v.follow_up(ref, code)
        state = None
        if view is not None and check and view["state"] == "pending" and self.app.proof_limit.hit(self._ip()):
            fetcher = verify.Fetcher()
            row = v.check_challenge(ref, fetcher.get, verify.github_api(fetcher), verify.dns_txt,
                                    extra=[url] if url else [])
            state = row["state"] if row else None
            view = v.follow_up(ref, code)
        body = pages.render_verify(view, ref, state)
        self._send(200 if view else 404, body.encode("utf-8"), "text/html; charset=utf-8",
                   {"X-Robots-Tag": "noindex"})

    def _task_page(self, token):
        """The page behind a task link: what the task is, Accept and Decline.
        Opening it changes nothing."""
        if self._limited():
            return
        state, task, lang = self.app.tasks.check(token)
        body = pages.render_task(state, task, lang, token if state == "offered" else None,
                                 token if state == "accepted" and task["state"] == "taken" else None)
        self._send(404 if state == "invalid" else 200, body.encode("utf-8"),
                   "text/html; charset=utf-8")

    def _task_proof(self):
        """A member's proof that a task is done (task_proof.py), as a form with an optional image."""
        if self._limited():
            return
        try:
            fields, shot = self._read_proof_form()
        except BadRequest as exc:
            return self._reject(exc)
        token = fields.get("t")
        if not self.app.proof_limit.hit(self._ip()):
            return self._task_page(token)
        try:
            out = self.app.proofs.submit(token, fields.get("link"), fields.get("text"), shot)
        except ValueError as exc:
            state, task, lang = self.app.tasks.check(token)
            key = str(exc) if str(exc) in pages.PROOF_RESULT else "state"
            body = pages.render_task("proof_error" if state != "invalid" else "invalid", task, lang,
                                     None, token if state == "accepted" and key not in ("state", "offer", "wait", "attempts") else None, key)
            return self._send(404 if state == "invalid" else 400, body.encode("utf-8"),
                              "text/html; charset=utf-8")
        state, task, lang = self.app.tasks.check(token)
        self.app.team_mail.soon()
        body = pages.render_task("proof_" + {"approved": "approved", "penalized": "penalized"}.get(
            out["outcome"], "review"), task, lang, None, None, out["outcome"] if out["outcome"] in (
            "approved", "penalized") else "review")
        self._send(200, body.encode("utf-8"), "text/html; charset=utf-8")

    def _read_proof_form(self):
        """(fields, (bytes, type) | None) from a multipart form, at most PROOF_BODY bytes."""
        ctype = self.headers.get("Content-Type", "")
        try:
            size = int(self.headers.get("Content-Length", ""))
        except ValueError:
            raise BadRequest(HTTPStatus.LENGTH_REQUIRED)
        if size < 0 or size > task_proof.SHOT_MAX + 8192:
            raise BadRequest(HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        if not ctype.lower().startswith("multipart/form-data"):
            raise BadRequest(HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
        raw = self.rfile.read(size)
        msg = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(
            b"Content-Type: " + ctype.encode("latin-1", "replace") + b"\r\n\r\n" + raw)
        fields, shot = {}, None
        if not msg.is_multipart():
            raise BadRequest(HTTPStatus.BAD_REQUEST)
        for part in msg.iter_parts():
            name = part.get_param("name", header="content-disposition")
            data = part.get_payload(decode=True) or b""
            if name == "shot":
                shot = (data, part.get_content_type()) if data else None
            elif name in ("t", "task", "link", "text", "why", "what_done"):
                fields[name] = data.decode("utf-8", "replace")
        return fields, shot

    def _voluntary_page(self, raw_token):
        if self._limited():
            return
        row = self.app.voluntary_prs.by_token(raw_token)
        lang = "en"
        if row:
            m = self.app.team.member(row["discord"])
            lang = "fr" if (m and m.get("lang") == "fr") else "en"
        body = voluntary_prs.render_page(row, raw_token, lang=lang)
        self._send(200 if row else 404, body.encode(), "text/html; charset=utf-8",
                   extra={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})

    def _voluntary_submit(self):
        if self._limited():
            return
        fields, shot = self._read_proof_form()
        raw_token = fields.get("t") or ""
        row = self.app.voluntary_prs.by_token(raw_token)
        lang = "en"
        if row:
            m = self.app.team.member(row["discord"])
            lang = "fr" if (m and m.get("lang") == "fr") else "en"
        note = None
        if not self.app.proof_limit.hit(self._ip()):
            return self._text(429, "too many submissions\n")
        try:
            res = self.app.voluntary_prs.submit(raw_token, fields.get("why"), fields.get("what_done"), shot)
            row = self.app.voluntary_prs.get(res["id"])
            note = res["status"]
        except ValueError as exc:
            note = str(exc)
        body = voluntary_prs.render_page(row, raw_token, lang=lang, note=note)
        self._send(200, body.encode(), "text/html; charset=utf-8",
                   extra={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})

    def _task_answer(self, token, answer):
        if self._limited():
            return
        if answer not in ("accept", "decline"):
            return self._task_page(token)
        state, task, lang = self.app.tasks.answer(token, answer == "accept")
        body = pages.render_task(state, task, lang, None)
        self._send(404 if state == "invalid" else 200, body.encode("utf-8"),
                   "text/html; charset=utf-8")

    def _link_page(self, what: str, token):
        if self._limited():
            return
        store = self.app.store
        if what == "confirm":
            state, lang = store.check_confirm(token)
            if state == "pending":
                return self._page(200, "confirm_ask", lang, "/api/confirm", token)
            return self._confirm_result(state, lang)
        state, lang = store.check_unsubscribe(token)
        if state == "active":
            return self._page(200, "unsub_ask", lang, "/api/unsubscribe", token)
        return self._unsub_result(state, lang)

    def _link_post(self, what: str, token, news: bool = False):
        if self._limited():
            return
        if what == "confirm":
            state, lang = self.app.store.confirm(token, news=news)
            return self._confirm_result(state, lang)
        state, lang = self.app.store.unsubscribe(token)
        return self._unsub_result(state, lang)

    def _confirm_result(self, state, lang):
        status, kind = {"confirmed": (200, "confirmed"), "already": (200, "confirm_already"),
                        "expired": (410, "confirm_expired")}.get(state, (404, "invalid"))
        self._page(status, kind, lang)

    def _unsub_result(self, state, lang):
        status, kind = {"done": (200, "unsub_done"),
                        "already": (200, "unsub_already")}.get(state, (404, "invalid"))
        self._page(status, kind, lang)


MAX_CONNECTIONS = 40
BUSY = (b"HTTP/1.1 503 Service Unavailable\r\nContent-Type: text/plain\r\n"
        b"Content-Length: 5\r\nRetry-After: 5\r\nConnection: close\r\n\r\nbusy\n")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.set_max_connections(MAX_CONNECTIONS)

    def set_max_connections(self, n: int) -> None:
        """At most n requests handled at once, one thread each; the rest
        get a 503 straight away instead of piling up threads."""
        self._slots = threading.BoundedSemaphore(n)

    def process_request(self, request, client_address):
        slots = self._slots
        if not slots.acquire(blocking=False):
            try:
                request.sendall(BUSY)
            except OSError:
                pass
            self.shutdown_request(request)
            return
        try:
            threading.Thread(target=self._serve_one, args=(request, client_address, slots),
                             daemon=True).start()
        except RuntimeError:
            slots.release()
            self.shutdown_request(request)

    def _serve_one(self, request, client_address, slots) -> None:
        try:
            self.process_request_thread(request, client_address)
        finally:
            slots.release()


def make_server(config: Config, store: Store, worker, clock=time.time) -> Server:
    httpd = Server((config.listen_host, config.listen_port), Handler)
    httpd.app = App(config, store, worker, clock)
    return httpd


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s",
                        stream=sys.stderr)
    config = Config.from_env()
    store = Store(config.db_path)
    store.init()
    worker = Worker(store, config)
    httpd = make_server(config, store, worker)

    def stop(*_):
        # shutdown() waits for serve_forever, so run it outside the signal frame
        threading.Thread(target=httpd.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    worker.start()

    def retry_staff_channel():
        # applications the AI or staff channel has not finished yet (initial pass after 15s, then every 3m)
        delay = 15
        while True:
            time.sleep(delay)
            delay = 180
            try:
                httpd.app.moderator.scan(apply=True)   # what the AI could not read yet
                httpd.app.retry_unreviewed_applications()
                httpd.app.proofs.recheck_pending()
                httpd.app.join.deliver_pending()
                httpd.app.team_mail.process_once()
            except Exception:   # never let this thread die
                log.exception("staff channel retry failed")

    threading.Thread(target=retry_staff_channel, daemon=True).start()

    def retry_proofs():
        # proofs the AI never answered are asked again, every two minutes
        while True:
            time.sleep(120)
            try:
                httpd.app.proofs.retry_unanswered()
            except Exception:
                log.exception("proof AI retry failed")

    threading.Thread(target=retry_proofs, daemon=True).start()

    log.info("listening on %s:%d", config.listen_host, config.listen_port)
    try:
        httpd.serve_forever()
    finally:
        worker.stop()
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
