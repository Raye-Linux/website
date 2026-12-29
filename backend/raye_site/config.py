"""Settings, read once from the environment the systemd unit gives us."""

import ipaddress
import os
from dataclasses import dataclass, field

DEFAULT_SMTP_ENV = "/etc/raye-site/smtp.env"
DEFAULT_TLS_NAME = "mail.example.org"
DEFAULT_SENDER = "Raye Linux <bonjour@rayelinux.com>"
DEFAULT_BUG_WEBHOOK = "/etc/raye-site/bug-webhook"
DEFAULT_BUG_REVIEW_WEBHOOK = "/etc/raye-site/bug-review-webhook"
# the Discord webhook of the private staff channel told about each application
DEFAULT_JOIN_WEBHOOK = "/etc/raye-site/join-webhook"
# the staff panel's admin token (a secret), used until staff accounts exist
DEFAULT_STAFF_TOKEN = "/etc/raye-site/staff-token"
DEFAULT_DISCORD_OAUTH_ENV = "/etc/raye-site/discord-oauth.env"
DEFAULT_GITHUB_OAUTH_ENV = "/etc/raye-site/github-oauth.env"
DEFAULT_IP_HMAC_KEY = "/etc/raye-site/ip-hmac-key"
DEFAULT_DISCORD_INVITE = "rayelinux"
OWNER_DISCORD_ID = "1404671427960897609"


@dataclass(frozen=True)
class SmtpSettings:
    host: str
    port: int
    user: str
    password: str = field(repr=False)
    sender: str = DEFAULT_SENDER


@dataclass(frozen=True)
class Config:
    db_path: str
    site_url: str = "https://www.rayelinux.com"
    listen_host: str = "127.0.0.1"
    listen_port: int = 8081
    smtp_env_paths: tuple = (DEFAULT_SMTP_ENV,)
    smtp_tls_name: str = DEFAULT_TLS_NAME
    smtp_cafile: str | None = None
    trusted_proxies: tuple = ("127.0.0.1", "::1")
    # the help bubble: an Ollama server; unset, the bubble answers 503
    support_ollama_url: str | None = None
    support_model: str = "TechorayeAI:latest"
    # optional Claude Haiku fallback (loaded from /etc/raye-site/anthropic-api-key)
    claude_key_paths: tuple = ()
    claude_model: str = "claude-haiku-5-5"
    # the key behind desktop notifications for panel staff (made on first start)
    vapid_key_path: str = "/var/lib/private/raye-site/vapid.pem"
    # optional second AI for task proofs (free Groq API); a secret, never logged, unset = off
    groq_api_key: str | None = field(default=None, repr=False)
    groq_model: str | None = None
    # the Discord webhook of the #bugs forum (a secret, never logged)
    bug_webhook_paths: tuple = ()
    bug_review_paths: tuple = ()
    # the #bugs topics, read from the Discord bot's API
    bugs_api_url: str | None = None
    bugs_guild: str | None = None
    # "Join the team": the staff channel webhook (a secret, never logged)
    join_webhook_paths: tuple = ()
    staff_token_paths: tuple = ()
    # other lab machines (the account server applies Raye account badges)
    team_internal_token_paths: tuple = ()
    team_internal_ips: tuple = ("192.168.8.219",)
    team_discord_ips: tuple = ("127.0.0.1",)           # the Raye Linux bot on this server (/tasks, /trust)
    team_github_ips: tuple = ("192.168.8.213",)       # the GitHub tool on VM 114
    # public half of the account server's key for Raye Team panel sign-in tickets
    staff_ticket_key_paths: tuple = ("/etc/raye-site/staff-ticket.pub",)
    site_ticket_key_paths: tuple = ("/etc/raye-site/site-ticket.pub",)
    # the Raye account server, to sign an application with an account;
    # unset while accounts are not online, and the form asks for an email
    account_api_url: str | None = None
    # internal lab-only address of raye-account-server (e.g. http://192.168.8.219:8787)
    # used for /internal/account-check (behind Discord OAuth + strict rate limit)
    account_internal_url: str | None = None
    # local secret key for HMAC-SHA256 hashing of visitor IPs on applications (30-day ban check)
    ip_hmac_key_paths: tuple = ()
    # optional override for the latest Raye Linux OS version (for Trust Score up-to-date check)
    latest_raye_version: str | None = None
    # the invite code whose public numbers the Community page shows
    discord_invite: str | None = None
    # Raye Community (Matrix) stats URL; replaces Discord invite counts once live
    community_stats_url: str | None = None
    # optional OAuth credentials for "Connect with Discord" / "Connect with GitHub" on Join forms
    discord_oauth_paths: tuple = ()
    github_oauth_paths: tuple = ()
    oauth_base_url: str | None = None
    # Discord is optional on "Join the team": "1" makes it required again; anything
    # else (default "0") leaves it optional
    join_require_discord: str = "0"
    # Raye Community accounts (matrix_users of raye_community on prod-01): a file
    # with one Raye account id per line, written by a job on prod-01. Optional:
    # without it "has a Raye Community account" is unknown, so counts as no.
    community_accounts_path: str = ""
    # Raye Community profile link; {id} is the Raye account id
    community_profile_url: str = "https://community.rayelinux.com/#/user/{id}"
    # "Join the team" needs a linked Raye account: "auto" = when SiteAuth is
    # configured (site-ticket.pub present), "1" = always, "0" = never
    join_require_account: str = "auto"
    # developers and translators connect GitHub: "auto" or "1" = when the GitHub
    # sign-in is configured (without it the typed name comes back), "0" = never
    join_require_github: str = "auto"

    @classmethod
    def from_env(cls, env=None) -> "Config":
        env = os.environ if env is None else env
        state = env.get("STATE_DIRECTORY", "/var/lib/raye-site").split(":")[0]
        db = env.get("RAYE_SITE_DB") or os.path.join(state, "site.db")

        url = env.get("RAYE_SITE_URL", "https://www.rayelinux.com").rstrip("/")
        if not url.startswith("https://"):
            raise ValueError("RAYE_SITE_URL must be https")

        host = env.get("RAYE_SITE_HOST", "127.0.0.1")
        if not ipaddress.ip_address(host).is_loopback:
            raise ValueError("the backend only listens on loopback")
        port = int(env.get("RAYE_SITE_PORT", "8081"))

        # systemd copies /etc/raye-site/ into the credentials directory;
        # a directory credential "smtp" gives one file per entry, smtp_<name>
        paths = []
        creds = env.get("CREDENTIALS_DIRECTORY")
        if creds:
            paths += [os.path.join(creds, "smtp_smtp.env"), os.path.join(creds, "smtp")]
        paths.append(env.get("RAYE_SITE_SMTP_ENV", DEFAULT_SMTP_ENV))
        bug_paths = [os.path.join(creds, "smtp_bug-webhook")] if creds else []
        bug_paths.append(env.get("RAYE_SITE_BUG_WEBHOOK", DEFAULT_BUG_WEBHOOK))
        review_paths = [os.path.join(creds, "smtp_bug-review-webhook")] if creds else []
        review_paths.append(env.get("RAYE_SITE_BUG_REVIEW_WEBHOOK", DEFAULT_BUG_REVIEW_WEBHOOK))
        join_paths = [os.path.join(creds, "smtp_join-webhook")] if creds else []
        join_paths.append(env.get("RAYE_SITE_JOIN_WEBHOOK", DEFAULT_JOIN_WEBHOOK))
        staff_paths = [os.path.join(creds, "smtp_staff-token")] if creds else []
        staff_paths.append(env.get("RAYE_SITE_STAFF_TOKEN", DEFAULT_STAFF_TOKEN))
        discord_oauth_paths = [os.path.join(creds, "smtp_discord-oauth.env")] if creds else []
        discord_oauth_paths.append(env.get("RAYE_DISCORD_OAUTH_ENV", DEFAULT_DISCORD_OAUTH_ENV))
        github_oauth_paths = [os.path.join(creds, "smtp_github-oauth.env")] if creds else []
        github_oauth_paths.append(env.get("RAYE_GITHUB_OAUTH_ENV", DEFAULT_GITHUB_OAUTH_ENV))
        ip_hmac_paths = [os.path.join(creds, "smtp_ip-hmac-key")] if creds else []
        ip_hmac_paths.append(env.get("RAYE_SITE_IP_HMAC_KEY", DEFAULT_IP_HMAC_KEY))
        claude_key_paths = ([os.path.join(creds, "anthropic-api-key"),
                             os.path.join(creds, "smtp_anthropic-api-key")] if creds else [])
        claude_key_paths.append(env.get("RAYE_ANTHROPIC_KEY_FILE", "/etc/raye-site/anthropic-api-key"))
        oauth_base = (env.get("RAYE_OAUTH_BASE_URL") or "").strip().rstrip("/") or None
        if oauth_base and not oauth_base.startswith("https://"):
            raise ValueError("RAYE_OAUTH_BASE_URL must be https")

        return cls(
            db_path=db,
            site_url=url,
            listen_host=host,
            listen_port=port,
            smtp_env_paths=tuple(paths),
            smtp_tls_name=env.get("SMTP_TLS_NAME", DEFAULT_TLS_NAME),
            smtp_cafile=env.get("RAYE_SITE_SMTP_CAFILE") or None,
            support_ollama_url=support_url(env.get("RAYE_SUPPORT_OLLAMA_URL")),
            support_model=env.get("RAYE_SUPPORT_MODEL") or "TechorayeAI:latest",
            claude_key_paths=tuple(claude_key_paths),
            claude_model=(env.get("RAYE_AI_CLAUDE_MODEL") or "claude-haiku-5-5").strip(),
            vapid_key_path=env.get("RAYE_VAPID_KEY") or "/var/lib/private/raye-site/vapid.pem",
            groq_api_key=(env.get("RAYE_GROQ_API_KEY") or "").strip() or None,
            groq_model=(env.get("RAYE_GROQ_MODEL") or "").strip() or None,
            bug_webhook_paths=tuple(bug_paths),
            bug_review_paths=tuple(review_paths),
            bugs_api_url=support_url(env.get("RAYE_BUGS_API_URL")),
            bugs_guild=env.get("RAYE_BUGS_GUILD") if (env.get("RAYE_BUGS_GUILD") or "").isdigit() else None,
            join_webhook_paths=tuple(join_paths),
            staff_token_paths=tuple(staff_paths),
            staff_ticket_key_paths=tuple(
                ([os.path.join(creds, "smtp_staff-ticket.pub")] if creds else [])
                + [env.get("RAYE_SITE_STAFF_TICKET_KEY", "/etc/raye-site/staff-ticket.pub")]),
            site_ticket_key_paths=tuple(
                ([os.path.join(creds, "smtp_site-ticket.pub")] if creds else [])
                + [env.get("RAYE_SITE_SITE_TICKET_KEY", "/etc/raye-site/site-ticket.pub")]),
            team_internal_token_paths=tuple(
                ([os.path.join(creds, "smtp_team-internal-token")] if creds else [])
                + [env.get("RAYE_SITE_TEAM_INTERNAL_TOKEN", "/etc/raye-site/team-internal-token")]),
            account_api_url=account_url(env.get("RAYE_ACCOUNT_API_URL")),
            account_internal_url=support_url(env.get("RAYE_ACCOUNT_INTERNAL_URL")),
            ip_hmac_key_paths=tuple(ip_hmac_paths),
            latest_raye_version=(env.get("RAYE_LATEST_OS_VERSION") or "").strip() or None,
            discord_invite=env.get("RAYE_DISCORD_INVITE", DEFAULT_DISCORD_INVITE) or None,
            community_stats_url=env.get("RAYE_COMMUNITY_STATS_URL", "https://community.rayelinux.com/api/stats") or None,
            discord_oauth_paths=tuple(discord_oauth_paths),
            github_oauth_paths=tuple(github_oauth_paths),
            oauth_base_url=oauth_base,
            join_require_discord=(env.get("RAYE_JOIN_REQUIRE_DISCORD") or "0").strip().lower(),
            community_accounts_path=(env.get("RAYE_COMMUNITY_ACCOUNTS_FILE") or "").strip(),
            community_profile_url=(env.get("RAYE_COMMUNITY_PROFILE_URL")
                                   or "https://community.rayelinux.com/#/user/{id}").strip(),
            join_require_account=(env.get("RAYE_JOIN_REQUIRE_ACCOUNT") or "auto").strip().lower(),
            join_require_github=(env.get("RAYE_JOIN_REQUIRE_GITHUB") or "auto").strip().lower(),
        )


def support_url(value):
    """The Ollama address, plain http on the local network only: the
    questions must never leave our own servers."""
    if not value:
        return None
    from urllib.parse import urlsplit
    parts = urlsplit(value)
    if parts.scheme != "http" or not parts.hostname:
        raise ValueError("RAYE_SUPPORT_OLLAMA_URL must be http://<local address>:<port>")
    ip = ipaddress.ip_address(parts.hostname)
    if not (ip.is_private or ip.is_loopback):
        raise ValueError("RAYE_SUPPORT_OLLAMA_URL must be on the local network")
    return value.rstrip("/")


def account_url(value):
    """The account server: https, or plain http on loopback (same machine)."""
    if not value:
        return None
    from urllib.parse import urlsplit
    parts = urlsplit(value)
    if not parts.hostname:
        raise ValueError("RAYE_ACCOUNT_API_URL must be https://<host>")
    if parts.scheme != "https":
        try:
            loopback = ipaddress.ip_address(parts.hostname).is_loopback
        except ValueError:
            loopback = False
        if parts.scheme != "http" or not loopback:
            raise ValueError("RAYE_ACCOUNT_API_URL must be https (or http on loopback)")
    return value.rstrip("/")


@dataclass(frozen=True)
class DiscordAIConfig:
    ollama_url: str
    model: str
    help_channels: frozenset[int]
    owner_id: int
    team_channels: frozenset[int] = frozenset()
    helper_role: int = 0        # pinged when the assistant gives up, 0 = nobody

    @classmethod
    def from_env(cls, env=None):
        from .support import DEFAULT_MODEL

        env = os.environ if env is None else env
        url = support_url(env.get("RAYE_AI_OLLAMA_URL", "http://127.0.0.1:11434"))
        model = env.get("RAYE_AI_OLLAMA_MODEL", DEFAULT_MODEL).strip()
        channels = frozenset(int(value) for value in env.get(
            "RAYE_AI_HELP_CHANNELS", "1570839286687727711,1570841908136120407,1570839287728050206"
        ).split(","))
        owner = int(env.get("RAYE_AI_OWNER_ID", OWNER_DISCORD_ID))

        if not url or not model or min(channels) <= 0 or owner <= 0:
            raise ValueError("Invalid Discord AI settings")
        team = frozenset(int(v) for v in env.get("RAYE_AI_TEAM_CHANNELS", "1570839269507866664").split(",") if v.strip())
        if team and min(team) <= 0:
            raise ValueError("Invalid Discord AI settings")
        helper = int(env.get("RAYE_AI_HELPER_ROLE", "").strip() or 0)
        if helper < 0:
            raise ValueError("Invalid Discord AI settings")
        return cls(url, model, channels, owner, team, helper)
