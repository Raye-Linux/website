"""How a member without Discord is known, and how staff can reach anyone.

The Raye account is the only required identity. Discord is optional. To be
accepted, an applicant needs at least one way for staff to reach them in
chat: a linked Discord, or a Raye Community account (they signed in to
community.rayelinux.com with their Raye account).

A member without Discord is keyed by a placeholder name (see placeholder_name)
that looks like a Discord username, so every table keyed by `discord` keeps
working. Linking Discord later renames it (team.link_discord)."""

import hashlib
import json
import logging
import os
import threading

log = logging.getLogger(__name__)

PLACEHOLDER_PREFIX = "nodiscord."
SKIPPED = "skipped: "
SKIPPED_NO_DISCORD = SKIPPED + "no Discord linked"


def placeholder_name(account_id=None, email=None):
    """A stable key for a person without a Discord username. Stays a valid
    new-style username (a-z 0-9 _ ., 2 to 32)."""
    seed = ("account:%s" % account_id) if account_id else ("email:%s" % (email or "").lower())
    return PLACEHOLDER_PREFIX + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:12]


def is_placeholder(name):
    return isinstance(name, str) and name.startswith(PLACEHOLDER_PREFIX)


def has_discord(row):
    """A member or application row with a Discord the person really has: a
    verified id, or a typed username that is not a placeholder."""
    if not row:
        return False
    if row.get("discord_id"):
        return True
    return bool(row.get("discord")) and not is_placeholder(row["discord"])


class FileCommunityLookup:
    """Raye Community accounts from a local file, one Raye account id per
    line (blank lines and # comments ignored), or a JSON list of ids.
    prod-01 writes it from the matrix_users table of raye_community.
    Missing or unreadable file: answers None (unknown)."""

    def __init__(self, path):
        self.path = path
        self._lock = threading.Lock()
        self._stamp = None
        self._ids = None

    def _load(self):
        try:
            stat = os.stat(self.path)
            stamp = (stat.st_mtime_ns, stat.st_size)
            with self._lock:
                if stamp == self._stamp:
                    return self._ids
            with open(self.path, encoding="utf-8") as f:
                raw = f.read()
        except (OSError, UnicodeDecodeError):
            return None
        ids = None
        try:
            data = json.loads(raw)
            if isinstance(data, dict):
                data = data.get("accounts")
            if isinstance(data, list):
                ids = {str(x).strip() for x in data if str(x).strip()}
        except ValueError:
            pass
        if ids is None:
            ids = {line.strip() for line in raw.splitlines()
                   if line.strip() and not line.lstrip().startswith("#")}
        with self._lock:
            self._stamp, self._ids = stamp, ids
        return ids

    def community_has_account(self, account_id):
        if not account_id:
            return None
        ids = self._load()
        if ids is None:
            return None
        return str(account_id) in ids


def community_has_account(lookup, account_id):
    """True / False, or None when it cannot be known. None counts as
    "not present" wherever a decision is made."""
    if lookup is None or not account_id:
        return None
    try:
        found = lookup.community_has_account(account_id)
    except Exception:   # a lookup must never break a page or a decision
        log.exception("community lookup failed")
        return None
    return None if found is None else bool(found)


def community_profile_url(template, account_id):
    if not template or not account_id:
        return None
    return template.replace("{id}", str(account_id))


def contact_state(lookup, row, template=""):
    """What staff sees about how to reach someone."""
    discord = has_discord(row)
    account_id = (row or {}).get("account_id")
    found = community_has_account(lookup, account_id)
    return {
        "discord_linked": discord,
        "community": bool(found),
        "community_known": found is not None,
        "community_url": community_profile_url(template, account_id) if found else None,
        "reachable": discord or bool(found),
    }
