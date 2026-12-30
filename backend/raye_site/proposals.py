"""Tasks the local AI proposes from the Discord bugs and ideas backlog.

The AI (the same Ollama as task_proof) reads the backlog and answers with
tasks: title, details, skill, points, size, the access needed (none, repo,
lab server) and how sure it is. The assignee is NOT the AI's choice: plain
rules pick it.

    * only active members with the right role, away members left out;
    * one task at a time: not someone who holds a task or already has a
      proposal waiting;
    * repo work needs the member's GitHub account;
    * lab server work goes to the owner, or to a level 3 member who fits;
    * the owner also gets a weekly minimum of maintenance, website and server
      tasks.

Staff accepts (the task is created and the offer goes out as a Discord
embed), edits or rejects. The default is approval required. Staff can turn on
auto-accept for small, or small and medium, tasks: only when the AI is sure,
the assignee is a member (never the owner), and no lab access is needed.
Every automatic decision is marked and can be undone.

Never proposed again: something already proposed (even rejected), already a
task, done, or in an open pull request; and the ideas the owner gave to
developers until RESERVED_UNTIL."""

import calendar
import datetime
import json
import logging
import os
import re
import urllib.request
from contextlib import closing

from . import listing
from . import team as tm
from . import ai_client
from . import tasks as tk

log = logging.getLogger(__name__)

OWNER = "owner"
OWNER_DISCORDS = frozenset(
    {"owner", "techoraye"} | {x.strip().lower() for x in os.environ.get("RAYE_OWNER_DISCORD", "").split(",") if x.strip()}
)
OWNER_WEEKLY_MIN = 3
OWNER_KINDS = ("maintenance", "website", "server")
ALL_KINDS = ("bug", "idea", "maintenance", "website", "server", "other")
RESERVED_UNTIL = calendar.timegm((2026, 12, 19, 0, 0, 0))
# the ideas given to developers as team tasks #2 to #4: every word must be in the title
RESERVED = (("volume", "slider"), ("equalizer",), ("file", "types", "new"),
            ("file", "types", "right-click"))
SIZES, ACCESS = ("S", "M", "L"), ("none", "repo", "lab")
AUTO_MODES = ("off", "small", "medium", "all")
AUTO_MIN_CONFIDENCE = 0.8
SIMILAR = 0.6
STOP = {"the", "a", "an", "to", "in", "of", "on", "for", "and", "or", "with", "is", "are", "add",
        "fix"}
FIELDS = ("title", "details", "skill", "points", "size", "access", "assignee")

SCHEMA = """
CREATE TABLE IF NOT EXISTS proposals (
    id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, details TEXT NOT NULL DEFAULT '',
    skill TEXT NOT NULL, points INTEGER NOT NULL, size TEXT NOT NULL, access TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'other', source TEXT NOT NULL, confidence REAL NOT NULL,
    assignee TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'proposed'
        CHECK (state IN ('proposed', 'accepted', 'rejected')),
    task_id INTEGER, decided_by TEXT, decided_at REAL, created_at REAL NOT NULL,
    due_days INTEGER
);
CREATE TABLE IF NOT EXISTS team_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

MODE_NOTES = {
    "bugs": (
        "RUN MODE: HOURLY BUGS & FULL-TEAM COVERAGE SCAN. "
        "Focus strictly on BUG FIXES (kind='bug') and concrete role tasks (translator, beta/beta-dev, "
        "moderator, team, admin, other) so EVERY available member gets a clear task. "
        "Do NOT generate monthly feature ideas (kind='idea') in this hourly scan — ideas are scanned daily."
    ),
    "ideas": (
        "RUN MODE: DAILY IDEAS & RELEASE SCAN. "
        "Include urgent BUG FIXES (kind='bug') first, then high-impact monthly IDEAS (kind='idea', "
        "due_days=30) and full-team coverage for every available member."
    ),
    "full": (
        "RUN MODE: FULL DAILY SCAN (bugs first, high-impact monthly ideas second, full-team coverage)."
    ),
}

RAYE_GUILD_ID = "1570836408745074770"

RAYE_DISCORD_CHANNELS = {
    "bugs": "1570839289099452498",
    "ideas": "1570839290106089632",
    "help": "1570839286687727711",
    "support": "1570841908136120407",
    "development": "1570839295273730198",
    "translators": "1587318150268190871",
    "public-beta": "1573126548263936011",
    "beta-testers": "1573126549408845824",
    "beta-dev": "1573126551371780168",
    "team": "1570839269507866664",
    "wine-app-requests": "1587569693563031704",
    "store-app-requests": "1587569694356013180",
}

REAL_RAYE_REPOS = frozenset({
    "settings", "files", "store", "update", "apps", "archive", "account", "community",
    "theme", "desktop", "raye-desktop", "wine", "raye-proton", "kernel", "installer",
    "iso", "handbook", "website", "bot", "raye-shade", "raye-arch",
})

# (keywords, repo, paths) — ordered most-specific first
REPO_TOPIC_RULES = (
    (("nvidia", "dkms", "driver", "kernel", "gpu", "radeon", "amdgpu", "wifi", "wi-fi", "bluetooth", "suspend", "sleep", "shutdown", "restart", "acpi"),
     "kernel", "patches/, config/ (and Raye-Linux/iso packages/ for driver/meta packaging)"),
    (("microphone", "mic", "audio", "sound", "pipewire", "alsa", "printer", "cups", "usb"),
     "iso", "packages/ (and Raye-Linux/kernel config/ or patches/ if hardware quirk)"),
    (("bootloader", "grub", "vmd", "calamares", "installer", "first-run", "first start", "partition", "efi"),
     "installer", "etc/calamares/, usr/, qml/"),
    (("kek", "secure boot", "fwupd", "apt upgrade", "raye update", "updates need attention", "wont update", "won't update"),
     "update", "src/ (and Raye-Linux/iso packages/ for keyring/signing)"),
    (("start menu", "kickoff", "taskbar", "panel", "tray", "notification", "clipping", "icon", "breeze", "theme", "wallpaper", "sddm", "lockscreen", "plymouth", "bootscreen", "volume bar"),
     "theme", "shell/, style/, icons/, lookandfeel/"),
    (("alt+tab", "alt + tab", "kwin", "task switcher", "plasma", "wayland", "flicker", "flickering"),
     "desktop", "patches/ (and Raye-Linux/theme shell/ for shell UI)"),
    (("file explorer", "explorer", "dolphin", "recycle bin", "tab", "search bar", "folder"),
     "files", "src/raye/, po/"),
    (("settings", "keyboard layout", "display", "night light", "system settings"),
     "settings", "src/qml/, src/, po/"),
    (("store", "flatpak", "appimage", "extras.json", "windows-programs.json"),
     "store", "src/, data/"),
    (("wine", "winlayer", "dxvk", "asio", "windows program"),
     "wine", "patches/, audio/, capture/"),
    (("proton", "steam"),
     "raye-proton", "build-ge.sh, patches/"),
    (("website", "trust score", "staff panel", "application", "oauth", "discord bot", "rayelinux.com"),
     "website", "backend/raye_site/, site/"),
    (("task manager", "calendar", "clock", "control panel", "regedit", "scan", "portal"),
     "apps", "<app>/src/, <app>/po/"),
    (("archive", "zip", "rar", "7z", "tar"),
     "archive", "src/"),
    (("raye community", "matrix", "chat"),
     "community", "src/, app/, bots/"),
    (("raye account", "account server"),
     "account", "server/, client/"),
    (("raye-arch", "arch linux", "pkgbuild"),
     "raye-arch", "docs/"),
    (("raye-shade", "cybersecurity"),
     "raye-shade", "packages/, config/"),
    (("handbook", "documentation", "guide"),
     "handbook", "en/, fr/"),
)

RAYE_REPOS_FACT_SHEET = (
    "REAL RAYE-LINUX GITHUB REPOSITORIES & PATHS (NEVER invent a repo or write 'find the repo' — ALWAYS give the exact URL + folder!):\n"
    "All pull requests MUST target the `dev` branch (never `main`).\n"
    "- Raye-Linux/theme       -> shell/, style/, icons/, lookandfeel/ (Start menu, taskbar, tray, notifications, theme, icons, bootscreen)\n"
    "- Raye-Linux/desktop     -> patches/ (KDE Plasma/KWin patches, Alt+Tab switcher, Wayland/compositor)\n"
    "- Raye-Linux/files       -> src/raye/, po/ (Raye Explorer / Dolphin fork, tabs, search, Recycle Bin)\n"
    "- Raye-Linux/settings    -> src/qml/, src/, po/ (Raye Settings app, keyboard/display/audio UI)\n"
    "- Raye-Linux/store       -> src/, data/ (Raye Store, extras.json, windows-programs.json)\n"
    "- Raye-Linux/update      -> src/ (Raye Update, apt upgrade, Secure Boot KEK / fwupd notifications)\n"
    "- Raye-Linux/installer   -> etc/calamares/, usr/, qml/, po/ (Calamares installer, GRUB/bootloader, VMD, first-run)\n"
    "- Raye-Linux/kernel      -> patches/, config/ (Raye kernel, NVIDIA/GPU DKMS, Wi-Fi/audio/hardware drivers)\n"
    "- Raye-Linux/iso         -> packages/, boot/, config/ (Base packages, CUPS/printing, PipeWire/audio, driver metapackages)\n"
    "- Raye-Linux/wine        -> patches/, audio/, capture/ (Raye WinLayer / Wine)\n"
    "- Raye-Linux/raye-proton -> build-ge.sh (Raye Proton for Steam)\n"
    "- Raye-Linux/apps        -> <app>/ (taskmanager, calendar, clock, controlpanel, graphics, portal, regedit, scan)\n"
    "- Raye-Linux/archive     -> src/ (ZIP/RAR/7z archive engine)\n"
    "- Raye-Linux/account     -> server/, client/ (Raye Account)\n"
    "- Raye-Linux/community   -> src/, app/, bots/ (Raye Community chat)\n"
    "- Raye-Linux/website     -> backend/raye_site/, site/ (rayelinux.com, staff panel, Trust Score, Discord bot)\n"
    "- Raye-Linux/handbook    -> en/, fr/ (User & team guides)\n"
    "- Raye-Linux/raye-desktop, Raye-Linux/raye-shade, Raye-Linux/raye-arch, Raye-Linux/bot\n"
    "REAL DISCORD CHANNELS (NEVER invent or mix up thread IDs! Copy ONLY the exact Thread ID from the EXACT matching row in BACKLOG):\n"
    "  #bugs (1570839289099452498), #ideas (1570839290106089632), #help (1570839286687727711), "
    "#beta-testers (1573126549408845824), #beta-dev (1573126551371780168), #public-beta (1573126548263936011), "
    "#development (1570839295273730198), #translators (1587318150268190871), #team (1570839269507866664).\n"
    "TRANSLATIONS: There is NO single 'translation repository' and NO `translations/<lang>/` folder! "
    "Each repo has its OWN `po/<lang>/` folder on `dev`: installer, settings (`po/<lang>/raye-settings.po`), "
    "store, files (template `po/raye-files.pot`), apps (`<app>/po/<lang>/`), theme (`shell/po/<lang>/`, `style/po/<lang>/`). "
    "NEW LANGUAGE RULE: If `po/<lang>/` (e.g. `po/nl/`) does NOT exist yet, YES — create `po/<lang>/` yourself from `.pot` or an existing `.po` file (no CMakeLists.txt change needed).\n"
)

PROMPT = (
    "You help the Raye Linux team turn its Discord #bugs, Discord #ideas, GitHub repository "
    "findings, Claude notes, and each member's application profile into concrete, personalized "
    "tasks so nobody gets lost and everyone knows exactly where to go and what to do. "
    "Reply with JSON only: {\"tasks\": [ ... ]}. Each task has: "
    "title (4 to 120 characters), details (crystal-clear step-by-step instructions naming the EXACT "
    "GitHub repository URL(s) from REAL RAYE-LINUX GITHUB REPOSITORIES, exact folder/file paths, "
    "target branch `dev`, channel or page to go to, how to verify, milestone dates when relevant, "
    "and exactly what proof to submit on /api/team/me or /tasks), skill (one of %s), points (1 to %d: "
    "3 small, 5 medium, 8 or more big), "
    "size (S under a day, M one session, L several), access (none for testing/moderation/team/"
    "admin/non-code, repo when a GitHub PR is needed, lab only when the lab server is needed), "
    "kind (bug, idea, maintenance, website, server or other), source (a unique short id/title "
    "including part/member suffix when split), source_thread_id (exact numeric Discord thread ID "
    "from the Thread / ID column when derived from Discord #bugs or #ideas, else empty), "
    "target (exact Discord username from AVAILABLE "
    "MEMBERS when tailored to that person), due_days (optional integer 3..60: 7 for bugs, "
    "14 for solo full-language translation tasks, 10 for split translation tasks, 30 for monthly "
    "ideas), and confidence (0 to 1: how sure you are the task is clear and doable).\n"
    "%s\n"
    + RAYE_REPOS_FACT_SHEET + "\n"
    "ROLE-SPECIFIC, SPLITTING & FULL-COVERAGE RULES:\n"
    "1) FULL COVERAGE: Try to give EVERY member listed in AVAILABLE MEMBERS one concrete, useful "
    "task tailored to their role and application profile (at most 1 task per member) so nobody "
    "stays idle.\n"
    "2) SPLIT BIG DEVELOPER TASKS: When a bug fix or feature is large (size='L' or touches "
    "multiple components/repos), SPLIT it into 2 or 3 non-overlapping sub-tasks (e.g. Part 1: "
    "backend/service, Part 2: UI/settings, Part 3: tests/packaging) and assign each sub-task to "
    "a DIFFERENT available developer via target.\n"
    "3) TRANSLATORS & RELEASE SCHEDULE (Raye 4.0 is not released yet; goal is full translation "
    "before Raye 5.0, giving translators 1 to 2 weeks with smart milestone dates): follow the "
    "TRANSLATOR LANGUAGE PLAN below strictly — split across translators when 2+ share a language; "
    "give the full language scope with 2 smart milestone dates (Week 1 and Week 2) and due_days=14 "
    "when only 1 translator covers that language.\n"
    "4) OTHER ROLES (read each person's application):\n"
    "   - developer: BUG FIXES first (kind='bug', due_days=7), naming exact Raye-Linux/<repo> and dev branch (access='repo').\n"
    "   - beta / public-beta / beta-dev: concrete testing checklists matched to their hardware/setup "
    "(beta-dev tests Raye 4.0 Dev builds & fixes; beta/public-beta test beta updates & bug repros), "
    "stating exact steps and where to post logs/screenshots (access='none').\n"
    "   - moderator: Discord community & #bugs/#ideas triage, reviewing reports or helping newcomers (access='none').\n"
    "   - team (Raye Team): cross-team coordination, reviewing open proofs/PRs, triaging #bugs, unblocking members (access='none').\n"
    "   - admin: team administration, auditing pending applications/roles/permissions, release readiness (access='none').\n"
    "   - other: match their specialty (designer/animator/writer/events/support) and application skills (access='none').\n"
    "5) Put real BUG FIXES (kind='bug') FIRST. Never invent a bug that is not supported by the text. "
    "Skip anything already listed under ALREADY. Generate up to %d tasks.\n\n"
    "TRANSLATOR LANGUAGE PLAN (Today: %s | Week 1 milestone: %s | Week 2 milestone: %s):\n%s\n\n"
    "AVAILABLE MEMBERS (from applications & team profiles):\n%s\n\n"
    "ALREADY:\n%s\n\nBACKLOG:\n%s")
COVERAGE_PROMPT = (
    "You are assigning ONE clear, concrete, personalized task to EACH idle Raye Linux team member "
    "listed in IDLE MEMBERS below so nobody stays without a task and everyone knows exactly where "
    "to go and what to do. Reply with JSON only: {\"tasks\": [ ... ]}.\n"
    + RAYE_REPOS_FACT_SHEET + "\n"
    "STRICT RULES:\n"
    "1) Generate EXACTLY ONE task per member listed in IDLE MEMBERS (and NO tasks for roles or "
    "people NOT listed in IDLE MEMBERS).\n"
    "2) Every task MUST set: target (exact Discord username from IDLE MEMBERS), skill (one of THAT "
    "member's listed roles, valid choices: %s), title (4-120 chars, unique — do not repeat ALREADY), "
    "details (clear step-by-step instructions naming exact repo/path/channel/page + milestone dates), "
    "points (1 to %d), size (S, M, or L), access ('repo' ONLY if that member has github: yes AND "
    "the task needs a GitHub PR, otherwise 'none'), kind (bug, maintenance, website, server or other; "
    "do NOT use 'idea'), source (unique short id including the username, e.g. 'cov-<username>-<topic>'), "
    "due_days (7 for bugs/testing/team/admin/mod, 14 for solo translator, 10 for split translator), "
    "confidence (0.85 to 0.95).\n"
    "3) Follow the TRANSLATOR LANGUAGE PLAN strictly for any translator (Raye 4.0 is not out yet; "
    "goal is full translation before Raye 5.0 with 1-2 week smart milestone dates).\n"
    "4) For beta/public-beta/beta-dev testers, pick real open bugs from BACKLOG EXCERPT matched to "
    "their hardware/setup. For team/admin/moderator, assign concrete triage, proof/PR review, or "
    "team audit tasks.\n\n"
    "TRANSLATOR LANGUAGE PLAN (Today: %s | Week 1: %s | Week 2: %s):\n%s\n\n"
    "IDLE MEMBERS TO ASSIGN NOW:\n%s\n\n"
    "ALREADY (do not duplicate):\n%s\n\n"
    "BACKLOG EXCERPT:\n%s")
MAX_TASKS = 12
MAX_RUN_TASKS = 24

_LANG_ALIASES = {
    "français": "French", "francais": "French", "french": "French", "fr": "French",
    "english": "English", "anglais": "English", "en": "English",
    "deutsch": "German", "german": "German", "allemand": "German", "de": "German",
    "español": "Spanish", "espanol": "Spanish", "spanish": "Spanish", "espagnol": "Spanish", "es": "Spanish",
    "indonesian": "Indonesian", "bahasa indonesia": "Indonesian", "id": "Indonesian",
    "ukrainian": "Ukrainian", "ukrainien": "Ukrainian", "uk": "Ukrainian",
    "russian": "Russian", "russe": "Russian", "ru": "Russian",
    "arabic": "Arabic", "arabe": "Arabic", "ar": "Arabic",
    "portuguese": "Portuguese", "portugais": "Portuguese", "pt": "Portuguese",
    "italian": "Italian", "italien": "Italian", "it": "Italian",
    "polish": "Polish", "polonais": "Polish", "pl": "Polish",
    "turkish": "Turkish", "turc": "Turkish", "tr": "Turkish",
    "dutch": "Dutch", "néerlandais": "Dutch", "nl": "Dutch",
    "romanian": "Romanian", "roumain": "Romanian", "ro": "Romanian",
    "hungarian": "Hungarian", "hongrois": "Hungarian", "hu": "Hungarian",
    "japanese": "Japanese", "japonais": "Japanese", "ja": "Japanese",
    "korean": "Korean", "coréen": "Korean", "ko": "Korean",
    "chinese": "Chinese", "chinois": "Chinese", "zh": "Chinese",
    "thai": "Thai", "th": "Thai",
    "vietnamese": "Vietnamese", "vi": "Vietnamese",
    "czech": "Czech", "cs": "Czech",
    "swedish": "Swedish", "sv": "Swedish",
}


def _known_languages(raw, full_only=False):
    if not raw:
        return []
    found = []
    low = raw.lower()
    for alias, canon in _LANG_ALIASES.items():
        if full_only and len(alias) < 4:
            continue
        if re.search(r"(?<![a-z])" + re.escape(alias) + r"(?![a-z])", low):
            if canon not in found:
                found.append(canon)
    return found


def parse_target_languages(raw):
    """Extract normalized non-English target languages from an application's languages field."""
    if not raw:
        return []
    found = _known_languages(raw)
    if not found:
        for part in re.split(r"[,;/&\n]+", raw):
            tok = part.strip().title()
            if 2 <= len(tok) <= 24 and tok not in found:
                found.append(tok)
    non_en = [lang for lang in found if lang != "English"]
    return non_en or found


def translator_plan(profiles, now):
    """Build a release-aware split/solo plan for available translators before Raye 5.0."""
    today = datetime.datetime.fromtimestamp(now, tz=datetime.timezone.utc).strftime("%Y-%m-%d")
    week1 = datetime.datetime.fromtimestamp(now + 7 * 86400, tz=datetime.timezone.utc).strftime("%Y-%m-%d")
    week2 = datetime.datetime.fromtimestamp(now + 14 * 86400, tz=datetime.timezone.utc).strftime("%Y-%m-%d")
    groups = {}
    unspecified = []
    for p in profiles:
        if "translator" not in p.get("roles", ()):
            continue
        langs = parse_target_languages(p.get("languages", ""))
        if not langs:
            unspecified.append(p["discord"])
            continue
        primary = langs[0]
        groups.setdefault(primary, []).append(p["discord"])
    lines = []
    for lang, members in sorted(groups.items()):
        if len(members) >= 2:
            lines.append(
                f"- {lang} ({len(members)} available translators: {', '.join(members)}): "
                f"SPLIT the Raye 4.0->5.0 {lang} translation across all {len(members)} translators "
                f"into non-overlapping parts (e.g. installer/settings/store vs apps/desktop/handbook), "
                f"due_days=10, milestone {week1} and final PR by {week2}."
            )
        else:
            lines.append(
                f"- {lang} (SOLO translator: {members[0]}): give {members[0]} ONE complete "
                f"Raye 4.0->5.0 {lang} translation task before Raye 5.0 release (4.0 is not out yet), "
                f"due_days=14, with 2 milestone dates in details: Milestone 1 by {week1} "
                f"(settings, installer, store) and Milestone 2 by {week2} (apps, desktop, remaining strings)."
            )
    if unspecified:
        lines.append(
            f"- Unspecified language translators ({', '.join(unspecified)}): assign a translation "
            f"QA/proofreading task in their native language (due_days=14, milestones {week1} / {week2})."
        )
    text = "\n".join(lines) if lines else "(no available translators right now)"
    return today, week1, week2, text


def parse_backlog(text):
    """[{'title', 'area', 'size', 'details'}] from the rows of the backlog tables."""
    items = []
    for line in (text or "").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not line.lstrip().startswith("|") or len(cells) < 3 or set(cells[0]) <= set("-: ") \
                or cells[0].lower() == "title":
            continue
        items.append({"title": cells[0], "area": cells[-2], "size": cells[-1],
                      "details": " | ".join(cells[1:-2])})
    return items


def words(text):
    return {w for w in re.findall(r"[a-z0-9_-]+", (text or "").lower()) if w not in STOP}


_PART_RE = re.compile(r"\bpart\s*([0-9]+)\b", re.I)


def similar(a, b):
    la, lb = set(_known_languages(a, full_only=True)), set(_known_languages(b, full_only=True))
    if la and lb and la != lb:
        return False
    pa, pb = _PART_RE.findall(a or ""), _PART_RE.findall(b or "")
    if pa and pb and pa != pb:
        return False
    wa, wb = words(a), words(b)
    return bool(wa and wb) and len(wa & wb) / len(wa | wb) >= SIMILAR


def reserved(title):
    got = words(title)
    return any(set(keys) <= got for keys in RESERVED)


def ollama_ai(url, model, timeout=180, opener=None, claude_key=None, claude_model=None,
              prefer_claude=False):
    """A callable(prompt) -> text for generate(): local Ollama and Claude Haiku with fallback."""
    if not url and not claude_key:
        return None

    def ask(prompt):
        if prefer_claude and claude_key:
            try:
                return ai_client.ask_claude_text(
                    claude_key, [{"role": "user", "content": prompt}],
                    model=claude_model, max_tokens=4096, timeout=min(timeout, 90),
                    opener=opener, max_bytes=1 << 20,
                )
            except Exception as exc:
                if not url:
                    raise
                log.warning("proposals Claude Haiku failed (%s), falling back to local Ollama",
                            type(exc).__name__)
        if url:
            try:
                return ai_client.ask_ollama_raw(
                    url, model, [{"role": "user", "content": prompt}],
                    fmt="json", timeout=timeout, num_predict=3200, temperature=0.2,
                    opener=opener, max_bytes=1 << 20,
                )
            except Exception as exc:
                if not claude_key or prefer_claude:
                    raise
                log.warning("proposals local Ollama failed (%s), falling back to Claude Haiku",
                            type(exc).__name__)
        return ai_client.ask_claude_text(
            claude_key, [{"role": "user", "content": prompt}],
            model=claude_model, max_tokens=4096, timeout=min(timeout, 90),
            opener=opener, max_bytes=1 << 20,
        )
    return ask


def _items(raw):
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        raw = raw or ""
        a, b = raw.find("["), raw.rfind("]")
        try:
            data = json.loads(raw[a:b + 1]) if 0 <= a < b else []
        except ValueError:
            return []
    if isinstance(data, dict):
        data = data.get("tasks")
    return [d for d in data if isinstance(d, dict)] if isinstance(data, list) else []


_FAKE_TRANS_REPO = re.compile(
    r"(?:(?:the\s+)?raye\s+linux\s+translation\s+repository|translations/[a-zA-Z_-]+/?)", re.I
)
_GH_REPO_URL_RE = re.compile(r"https?://github\.com/Raye-Linux/([A-Za-z0-9._-]+)", re.I)
_THREAD_REF_RE = re.compile(
    r"(?:https?://discord\.com/channels/\d+/)?(?:<#)?#?(\d{17,20})>?"
)

_THREAD_ROW_RE = re.compile(
    r"^\|\s*(?:thread:)?(\d{17,20})(?:\s+author:(\d+))?\s*\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|", re.M
)


def extract_backlog_threads(backlog):
    """Parse Discord #bugs/#ideas thread IDs, author IDs, titles, and details from backlog Markdown."""
    out = {}
    for m in _THREAD_ROW_RE.finditer(backlog or ""):
        tid, author, title, details = m.group(1), m.group(2) or "", m.group(3).strip(), m.group(4).strip()
        out[tid] = {"id": tid, "owner_id": author, "title": title, "details": details}
    return out


def _thread_overlap_score(text, info):
    """Topical overlap between a task text and a Discord thread (title weighted 2x)."""
    tw = words(text)
    if not tw:
        return 0.0
    title_w = words(info.get("title", ""))
    detail_w = words(info.get("details", ""))
    all_w = title_w | detail_w
    if not all_w:
        return 0.0
    hits = len(tw & title_w) * 2 + len(tw & (detail_w - title_w))
    denom = max(1, min(len(tw), len(all_w)) + len(title_w))
    return hits / denom


def _best_matching_thread(text, thread_map, min_score=0.18):
    best_id, best_score = "", 0.0
    for tid, info in (thread_map or {}).items():
        sc = _thread_overlap_score(text, info)
        if sc >= min_score and sc > best_score:
            best_id, best_score = tid, sc
    return best_id, best_score


def match_backlog_thread(item, thread_map):
    """Return (thread_id, owner_id) for a proposal item, verifying topical relevance so
    adjacent-row LLM ID hallucinations (e.g. File Explorer Tab Bug on an NVIDIA task) are caught."""
    if not thread_map:
        return "", ""
    task_text = (item.get("title") or "") + " " + (item.get("details") or "")
    # 1. Check explicitly cited snowflakes ONLY if they actually match the task's topic!
    for raw in (item.get("source_thread_id"), item.get("source"), item.get("details")):
        for sid in _SNOWFLAKE_RE.findall(str(raw or "")):
            if sid in thread_map and _thread_overlap_score(task_text, thread_map[sid]) >= 0.20:
                return sid, thread_map[sid].get("owner_id", "")
    # 2. Fallback to strong topical match ONLY for bug/idea tasks (never generic translation/admin tasks)
    if item.get("kind") in ("bug", "idea") and item.get("skill") not in ("translator", "admin", "moderator"):
        best_id, _ = _best_matching_thread(task_text, thread_map, min_score=0.35)
        if best_id:
            return best_id, thread_map[best_id].get("owner_id", "")
    return "", ""


def infer_github_repo(title, details, skill=""):
    """Deterministically infer the real (repo, paths) on GitHub for a task."""
    blob = ((title or "") + " " + (details or "")).lower()
    if skill == "translator":
        return "installer", "po/<lang>/ (also settings, store, files, apps, theme)"
    for keywords, repo, paths in REPO_TOPIC_RULES:
        if any(k in blob for k in keywords):
            return repo, paths
    return "", ""


def verify_and_enrich_task(item, thread_map=None):
    """Deterministically fix bad/mismatched Discord thread IDs, non-clickable snowflakes,
    fake repo references, and missing GitHub repo/path links on any task."""
    title = item.get("title") or ""
    details = item.get("details") or ""
    skill = item.get("skill") or ""
    tmap = thread_map or {}
    known_channels = set(RAYE_DISCORD_CHANNELS.values())

    # Fix accidental "the the" or fake "shell repo" wording
    details = re.sub(r"\bthe\s+the\s+Raye-Linux", "the Raye-Linux", details, flags=re.I)
    details = re.sub(r"\bin\s+the\s+shell\s+repo\b", "in https://github.com/Raye-Linux/theme (`shell/`)", details, flags=re.I)
    details = re.sub(r"\bin\s+the\s+installer\s+repo\b", "in https://github.com/Raye-Linux/installer (`usr/`, `etc/calamares/`)", details, flags=re.I)

    # Validate EVERY 17-20 digit Discord snowflake in details!
    task_text = title + " " + details
    verified_tid = ""
    verified_author = ""

    def _fix_snowflake(match):
        nonlocal verified_tid, verified_author
        sid = match.group(1)
        if sid in known_channels:
            return f"https://discord.com/channels/{RAYE_GUILD_ID}/{sid}"
        if sid in tmap and _thread_overlap_score(task_text, tmap[sid]) >= 0.15:
            if not verified_tid:
                verified_tid = sid
                verified_author = tmap[sid].get("owner_id", "")
            th_title = tmap[sid].get("title") or ""
            return f"https://discord.com/channels/{RAYE_GUILD_ID}/{sid} ({th_title})" if th_title else f"https://discord.com/channels/{RAYE_GUILD_ID}/{sid}"
        # Wrong or hallucinated thread ID! Replace with the REAL topically matching thread if one exists.
        real_id, _ = _best_matching_thread(task_text, tmap, min_score=0.20)
        if real_id:
            if not verified_tid:
                verified_tid = real_id
                verified_author = tmap[real_id].get("owner_id", "")
            th_title = tmap[real_id].get("title") or ""
            return f"https://discord.com/channels/{RAYE_GUILD_ID}/{real_id} ({th_title})"
        # No matching thread exists at all: link #bugs instead of a broken/wrong thread
        return f"https://discord.com/channels/{RAYE_GUILD_ID}/{RAYE_DISCORD_CHANNELS['bugs']} (#bugs)"

    if tmap:
        details = _THREAD_REF_RE.sub(_fix_snowflake, details)

    # Check source_thread_id consistency
    if verified_tid:
        item["source_thread_id"] = verified_tid
        if verified_author:
            item["source_author_id"] = verified_author
    else:
        tid_m, auth_m = match_backlog_thread(dict(item, details=details), tmap)
        if tid_m:
            item["source_thread_id"] = tid_m
            if auth_m:
                item["source_author_id"] = auth_m
        elif item.get("source_thread_id") and item["source_thread_id"] not in tmap:
            item["source_thread_id"] = ""

    # Validate any github.com/Raye-Linux/<repo> URL and ensure code/bug/beta tasks have exact repo & path!
    existing_repos = [m.group(1) for m in _GH_REPO_URL_RE.finditer(details)]
    valid_repos = [r for r in existing_repos if r.lower() in REAL_RAYE_REPOS]
    inferred_repo, inferred_paths = infer_github_repo(title, details, skill)
    for bad in existing_repos:
        if bad.lower() not in REAL_RAYE_REPOS:
            repl_repo = inferred_repo or "iso"
            details = details.replace(f"github.com/Raye-Linux/{bad}", f"github.com/Raye-Linux/{repl_repo}")
            valid_repos.append(repl_repo)

    if not valid_repos and inferred_repo and skill in ("developer", "beta", "beta-dev", "public-beta"):
        if skill == "developer":
            details = (
                details.rstrip()
                + f"\n\nGitHub repository: https://github.com/Raye-Linux/{inferred_repo} "
                  f"(target branch: `dev`, start in: {inferred_paths})"
            )
        else:
            ch_key = "beta-dev" if skill == "beta-dev" else ("public-beta" if skill == "public-beta" else "beta-testers")
            ch_id = RAYE_DISCORD_CHANNELS[ch_key]
            if ch_id not in details:
                details = (
                    details.rstrip()
                    + f"\n\nWhere to report: https://discord.com/channels/{RAYE_GUILD_ID}/{ch_id} (#{ch_key}) "
                      f"or https://discord.com/channels/{RAYE_GUILD_ID}/{RAYE_DISCORD_CHANNELS['bugs']} (#bugs) "
                      f"(related repo: https://github.com/Raye-Linux/{inferred_repo})"
                )

    item["details"] = details.strip()[:tk.DETAILS_MAX]
    return item

TRANSLATOR_REPOS_GUIDE = (
    "Where to translate (each Raye-Linux repo has its own `po/<lang>/` folder, always target the `dev` branch):\n"
    "- Milestone 1 (Core UI): https://github.com/Raye-Linux/installer (`po/<lang>/`), "
    "https://github.com/Raye-Linux/settings (`po/<lang>/raye-settings.po`), "
    "https://github.com/Raye-Linux/store (`po/<lang>/`)\n"
    "- Milestone 2 (Desktop & Apps): https://github.com/Raye-Linux/files (`po/<lang>/`, template `po/raye-files.pot`), "
    "https://github.com/Raye-Linux/apps (`<app>/po/<lang>/`), "
    "https://github.com/Raye-Linux/theme (`shell/po/<lang>/` and `style/po/<lang>/`)\n"
    "Missing language folder? YES, you can create `po/<lang>/` yourself! Copy `po/raye-files.pot` (if present) "
    "or an existing `.po` file (e.g. `po/fr/*.po`), set `Language: <lang>\\n` in the header, keep every `msgid` "
    "unchanged, and translate each `msgstr`. No `CMakeLists.txt` edit is needed.\n"
    "Proof: open pull request(s) against the `dev` branch and submit the PR link(s) on https://www.rayelinux.com/api/team/me or via `/tasks`."
)


def _sanitize_details(skill, details):
    """Ensure translator tasks never point to a nonexistent single translation repo."""
    if skill != "translator":
        return details
    if _FAKE_TRANS_REPO.search(details or ""):
        # Strip hallucinated repo/folder references and append the verified repo map
        cleaned = _FAKE_TRANS_REPO.sub("the Raye-Linux repositories (`po/<lang>/`)", details)
        if "github.com/Raye-Linux/" not in cleaned:
            cleaned = (cleaned.rstrip() + "\n\n" + TRANSLATOR_REPOS_GUIDE).strip()
        return cleaned[:tk.DETAILS_MAX]
    if "po/" in (details or "") and "create" not in (details or "").lower() and "github.com/Raye-Linux/" not in (details or ""):
        return (details.rstrip() + "\n\n" + TRANSLATOR_REPOS_GUIDE)[:tk.DETAILS_MAX]
    return details


_SNOWFLAKE_RE = re.compile(r"\b(\d{17,20})\b")


def _clean(d):
    """A proposal from the AI's item, or None when it is not valid."""
    try:
        title, details = str(d["title"]).strip(), str(d.get("details") or "").strip()
        points, skill = int(d["points"]), d["skill"]
        details = _sanitize_details(skill, details)
        if not (tk.TITLE_MIN <= len(title) <= tk.TITLE_MAX) or skill not in tk.SKILLS \
                or not 1 <= points <= tm.EVENT_MAX or len(details) > tk.DETAILS_MAX:
            return None
        size = d.get("size") if d.get("size") in SIZES else "M"
        access = d.get("access") if d.get("access") in ACCESS else "repo"
        kind = d.get("kind") if d.get("kind") in ALL_KINDS else "other"
        conf = max(0.0, min(1.0, float(d.get("confidence", 0.5))))
    except (KeyError, TypeError, ValueError):
        return None
    due_days = d.get("due_days")
    if due_days is not None and due_days != "":
        try:
            due_days = max(tk.DUE_DAYS_MIN, min(tk.DUE_DAYS_MAX, int(due_days)))
        except (TypeError, ValueError):
            due_days = None
    else:
        due_days = None
    target = str(d.get("target") or "").strip().lower()[:60]
    stid = str(d.get("source_thread_id") or "").strip()
    stid = stid if _SNOWFLAKE_RE.fullmatch(stid) else ""
    sauth = str(d.get("source_author_id") or "").strip()
    sauth = sauth if _SNOWFLAKE_RE.fullmatch(sauth) else ""
    return {"title": title, "details": details, "skill": skill, "points": points, "size": size,
            "access": access, "kind": kind, "confidence": conf, "target": target,
            "due_days": due_days, "source_thread_id": stid, "source_author_id": sauth,
            "source": str(d.get("source") or title)[:80]}


def route_to_claude(item, inbox_path, now):
    """Append an owner/overflow task to Claude's inbox file (deduplicated by source/title)."""
    if not inbox_path:
        return False
    os.makedirs(os.path.dirname(inbox_path) or ".", exist_ok=True)
    existing = ""
    if os.path.isfile(inbox_path):
        try:
            existing = open(inbox_path, encoding="utf-8").read()
        except OSError:
            existing = ""
    marker = f"<!-- source:{item['source']} -->"
    if marker in existing or f"### [{item['skill']}/{item['kind']}] {item['title']}" in existing:
        return False
    ts = datetime.datetime.fromtimestamp(now, tz=datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    header = (
        "# Tasks routed to Claude Code (owner/server/overflow)\n\n"
        "Tasks excluded from the owner's personal queue or requiring server/kernel/owner-level work.\n\n"
    ) if not existing.strip() else ""
    entry = (
        f"{header}### [{item['skill']}/{item['kind']}] {item['title']}\n"
        f"{marker}\n"
        f"- **Date**: {ts} | **Size**: {item['size']} | **Access**: {item['access']} | **Source**: `{item['source']}`\n"
        f"- **Details**: {item['details'] or '(no extra details)'}\n\n"
    )
    with open(inbox_path, "a", encoding="utf-8") as f:
        f.write(entry)
    return True


class Proposals:
    def __init__(self, team, tasks):
        self.team, self.tasks = team, tasks
        self.clock = team.clock

    def _connect(self):
        return self.team._connect()

    def init(self):
        with closing(self._connect()) as conn:
            conn.executescript(SCHEMA)
            cols = {r[1] for r in conn.execute("PRAGMA table_info(proposals)")}
            if "due_days" not in cols:
                conn.execute("ALTER TABLE proposals ADD COLUMN due_days INTEGER")
            if "source_thread_id" not in cols:
                conn.execute("ALTER TABLE proposals ADD COLUMN source_thread_id TEXT NOT NULL DEFAULT ''")
            if "source_author_id" not in cols:
                conn.execute("ALTER TABLE proposals ADD COLUMN source_author_id TEXT NOT NULL DEFAULT ''")
            conn.commit()

    # settings

    def auto_mode(self):
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT value FROM team_settings WHERE key = 'auto_accept'"
                               ).fetchone()
        return row[0] if row and row[0] in AUTO_MODES else "off"

    def set_auto(self, mode, by):
        if mode not in AUTO_MODES:
            raise ValueError("mode")
        with closing(self._connect()) as conn, conn:
            conn.execute("INSERT OR REPLACE INTO team_settings VALUES ('auto_accept', ?)", (mode,))
        log.info("auto-accept of proposed tasks set to %s by %s", mode, by)

    # reading

    def get(self, pid):
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT * FROM proposals WHERE id = ?", (pid,)).fetchone()
        return dict(row) if row else None

    def list(self, state=None):
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM proposals" + (" WHERE state = ?" if state else "")
                + " ORDER BY id DESC LIMIT 200", (state,) if state else ()).fetchall()
        return [dict(r) for r in rows]

    def page(self, query):
        """The panel's list: filtered, counted and cut in pages."""
        base = ("SELECT p.*, CASE WHEN p.state = 'accepted' AND EXISTS (SELECT 1 FROM tasks t"
                " WHERE t.id = p.task_id AND t.state = 'done') THEN 'done' ELSE p.state END AS stage"
                " FROM proposals p")
        filters = [
            listing.Filter("state", "State", [
                ("waiting", "Waiting", "stage = 'proposed'", ()),
                ("accepted", "Accepted", "stage = 'accepted'", ()),
                ("refused", "Refused", "stage = 'rejected'", ()),
                ("done", "Done", "stage = 'done'", ())], any_label="Any state"),
            listing.equals("role", "Role", "skill", [(k, k) for k in tk.SKILLS], "Any role"),
            listing.periods("date", "Date", "created_at", self.clock())]
        sorts = [("waiting", "Waiting first", "(stage = 'proposed') DESC, id DESC"),
                 ("newest", "Newest", "created_at DESC, id DESC"), ("oldest", "Oldest", "created_at, id"),
                 ("name", "Name", "fold(title), id")]
        with closing(self._connect()) as conn:
            return listing.run(conn, base, (), filters, sorts, query, ("title", "assignee", "details"))

    # making proposals

    def _known_titles(self):
        with closing(self._connect()) as conn:
            return ([r[0] for r in conn.execute("SELECT title FROM tasks")]
                    + [r[0] for r in conn.execute("SELECT title FROM proposals")])

    def _known_sources(self):
        with closing(self._connect()) as conn:
            return {r[0] for r in conn.execute("SELECT source FROM proposals")}

    def _member_app_profile(self, conn, discord):
        """Merged summary of a member's latest applications (languages, skills, why)."""
        rows = conn.execute(
            "SELECT role, languages, skills, why, lang FROM applications"
            " WHERE lower(discord) = lower(?) ORDER BY created_at DESC LIMIT 5",
            (discord,),
        ).fetchall()
        langs, skills, why = [], [], []
        for r in rows:
            if r["languages"] and r["languages"].strip() not in langs:
                langs.append(r["languages"].strip())
            if r["skills"] and r["skills"].strip() not in skills:
                skills.append(r["skills"].strip())
            if r["why"] and r["why"].strip() not in why:
                why.append(r["why"].strip())
        return {
            "languages": ", ".join(langs)[:140],
            "skills": " / ".join(skills)[:260],
            "why": " / ".join(why)[:260],
        }

    def member_profiles(self):
        """Available active members enriched with their roles and application profile."""
        with closing(self._connect()) as conn:
            busy, now = self._busy(conn), self.clock()
            cols = {r[1] for r in conn.execute("PRAGMA table_info(members)")}
            extra = ""
            if "specialty" in cols:
                extra += ", specialty"
            if "about" in cols:
                extra += ", about"
            rows = conn.execute(
                "SELECT discord, roles, github, level3, away_until, score" + extra
                + " FROM members WHERE status = 'active' ORDER BY score DESC, joined_at"
            ).fetchall()
            done_bug_week = {
                r[0] for r in conn.execute(
                    "SELECT DISTINCT assignee FROM tasks WHERE state = 'done'"
                    " AND COALESCE(kind, 'other') = 'bug' AND done_at > ? AND assignee IS NOT NULL",
                    (now - 7 * 86400,),
                )
            }
            out = []
            for r in rows:
                if r["discord"].lower() in OWNER_DISCORDS:
                    continue
                if r["discord"] in busy:
                    continue
                if r["away_until"] and r["away_until"] > now:
                    continue
                site_roles = [x[5:] for x in json.loads(r["roles"] or "[]")
                              if x.startswith("site:") and x[5:] in tk.SKILLS]
                if not site_roles:
                    continue
                app = self._member_app_profile(conn, r["discord"])
                out.append({
                    "discord": r["discord"],
                    "roles": site_roles,
                    "github": bool(r["github"]),
                    "level3": bool(r["level3"]),
                    "score": r["score"],
                    "specialty": (r["specialty"] if "specialty" in cols else None) or "",
                    "about": (r["about"] if "about" in cols else None) or "",
                    "languages": app["languages"],
                    "skills": app["skills"],
                    "why": app["why"],
                    "bug_done_week": r["discord"] in done_bug_week,
                })
        return out

    @staticmethod
    def format_profiles(profiles):
        if not profiles:
            return "(none available)"
        lines = []
        for p in profiles[:30]:
            bits = [
                f"- {p['discord']} | roles: {', '.join(p['roles'])}",
                f"github: {'yes' if p['github'] else 'no'}",
                f"bug_this_week: {'yes' if p['bug_done_week'] else 'no'}",
            ]
            if p["specialty"]:
                bits.append("specialty: " + p["specialty"])
            if p["about"]:
                bits.append("about: " + " ".join(p["about"].split())[:120])
            if p["languages"]:
                bits.append("languages: " + " ".join(p["languages"].split())[:100])
            if p["skills"]:
                bits.append("app_skills: " + " ".join(p["skills"].split())[:180])
            if p["why"]:
                bits.append("app_goal: " + " ".join(p["why"].split())[:160])
            lines.append(" | ".join(bits))
        return "\n".join(lines)[:8000]

    def _generate_pass(self, backlog, ai, open_prs, profiles, mode, budget, *,
                       coverage=False, skip_owner=False, claude_inbox_path=None):
        known = self._known_titles()
        already = "\n".join("- " + t for t in (known + list(open_prs))[-80:]) or "(nothing)"
        roster = self.format_profiles(profiles)
        today, week1, week2, tplan = translator_plan(profiles, self.clock())
        if coverage:
            prompt = COVERAGE_PROMPT % (
                ", ".join(tk.SKILLS), tm.EVENT_MAX,
                today, week1, week2, tplan, roster, already, backlog[:10000],
            )
        else:
            mode_note = MODE_NOTES.get(mode, MODE_NOTES["full"])
            prompt = PROMPT % (
                ", ".join(tk.SKILLS), tm.EVENT_MAX, mode_note, budget,
                today, week1, week2, tplan, roster, already, backlog[:24000],
            )
        try:
            raw = ai(prompt)
        except Exception as exc:
            self.last_error = type(exc).__name__
            log.info("task AI not reached (%s)", self.last_error)
            return []
        thread_map = extract_backlog_threads(backlog)
        cleaned = []
        for d in _items(raw)[:budget]:
            item = _clean(d)
            if item is None:
                continue
            if (mode == "bugs" or coverage) and item["kind"] == "idea":
                continue
            verify_and_enrich_task(item, thread_map)
            cleaned.append(item)
        # Always prioritize bug fixes first before feature ideas or other tasks
        cleaned.sort(key=lambda it: (0 if it["kind"] == "bug" else 1, -it["confidence"]))
        ids = []
        for item in cleaned:
            if self.clock() < RESERVED_UNTIL and reserved(item["title"]):
                continue
            titles = self._known_titles() + list(open_prs)
            if item["source"] in self._known_sources() \
                    or any(similar(item["title"], t) for t in titles):
                continue
            assignee = self.assign(item)
            if skip_owner and assignee.lower() in OWNER_DISCORDS:
                if route_to_claude(item, claude_inbox_path, self.clock()):
                    self.routed_to_claude += 1
                continue
            ids.append(self._insert(item, assignee=assignee))
        return ids

    def generate(self, backlog, ai, open_prs=(), *, mode="full", fill_all=False,
                 skip_owner=False, claude_inbox_path=None):
        """Ask the AI, keep what is new and valid, assign it. Returns the ids."""
        self.last_error = None
        self.routed_to_claude = 0
        profiles = self.member_profiles()
        budget = min(MAX_RUN_TASKS, max(MAX_TASKS, len(profiles)))
        ids = self._generate_pass(
            backlog, ai, open_prs, profiles, mode, budget,
            skip_owner=skip_owner, claude_inbox_path=claude_inbox_path,
        )
        if fill_all and not self.last_error:
            for _ in range(3):
                remaining = self.member_profiles()
                if not remaining:
                    break
                extra_budget = min(MAX_RUN_TASKS, max(4, len(remaining)))
                more = self._generate_pass(
                    backlog, ai, open_prs, remaining, mode, extra_budget,
                    coverage=True, skip_owner=skip_owner, claude_inbox_path=claude_inbox_path,
                )
                if not more:
                    break
                ids += more
        return ids

    def _insert(self, item, assignee=None):
        assignee = assignee or self.assign(item)
        with closing(self._connect()) as conn, conn:
            cur = conn.execute(
                "INSERT INTO proposals (title, details, skill, points, size, access, kind, source,"
                " confidence, assignee, created_at, due_days, source_thread_id, source_author_id)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (item["title"], item["details"], item["skill"], item["points"], item["size"],
                 item["access"], item["kind"], item["source"], item["confidence"], assignee,
                 self.clock(), item.get("due_days"), item.get("source_thread_id") or "",
                 item.get("source_author_id") or ""))
        pid = cur.lastrowid
        if self._auto_ok(item, assignee):
            self.accept(pid, "auto")
        return pid

    def _auto_ok(self, item, assignee):
        sizes = {"small": ("S",), "medium": ("S", "M"), "all": SIZES}.get(self.auto_mode(), ())
        return (item["size"] in sizes and item["confidence"] >= AUTO_MIN_CONFIDENCE
                and assignee != OWNER and item["access"] != "lab")

    # the assignee

    def _busy(self, conn):
        """Members who hold a task, have a live task offer, or already have a proposal waiting."""
        busy = {r[0] for r in conn.execute(
            "SELECT assignee FROM tasks WHERE state = 'taken' AND assignee IS NOT NULL")}
        busy |= {r[0] for r in conn.execute(
            "SELECT assignee FROM proposals WHERE state = 'proposed'")}
        busy |= {r[0] for r in conn.execute(
            "SELECT DISTINCT o.discord FROM task_offers o"
            " JOIN tasks t ON t.id = o.task_id"
            " WHERE t.state = 'open' AND o.state = 'offered'")}
        return busy

    def _owner_load(self, conn):
        since = self.clock() - 7 * 86400
        return (conn.execute("SELECT COUNT(*) FROM tasks WHERE assignee = ? AND created_at > ?",
                             (OWNER, since)).fetchone()[0]
                + conn.execute("SELECT COUNT(*) FROM proposals WHERE assignee = ? AND state ="
                               " 'proposed' AND created_at > ?", (OWNER, since)).fetchone()[0])

    def assign(self, item):
        with closing(self._connect()) as conn:
            if item["kind"] in OWNER_KINDS and self._owner_load(conn) < OWNER_WEEKLY_MIN:
                return OWNER
            busy, now = self._busy(conn), self.clock()
            cols = {r[1] for r in conn.execute("PRAGMA table_info(members)")}
            extra = (", specialty" if "specialty" in cols else "") + (", about" if "about" in cols else "")
            rows = conn.execute(
                "SELECT discord, roles, github, level3, away_until" + extra
                + " FROM members WHERE status = 'active' ORDER BY score DESC, joined_at"
            ).fetchall()
            done_bug_week = set()
            if item["kind"] == "bug":
                done_bug_week = {
                    r[0] for r in conn.execute(
                        "SELECT DISTINCT assignee FROM tasks WHERE state = 'done'"
                        " AND COALESCE(kind, 'other') = 'bug' AND done_at > ? AND assignee IS NOT NULL",
                        (now - 7 * 86400,),
                    )
                }
            eligible = []
            for m in rows:
                if m["discord"].lower() in OWNER_DISCORDS:
                    continue
                if m["discord"] in busy or "site:" + item["skill"] not in json.loads(m["roles"]):
                    continue
                if m["away_until"] and m["away_until"] > now:
                    continue
                if item["access"] == "lab" and not m["level3"]:
                    continue        # lab work never goes to someone without server access
                if item["access"] in ("repo", "lab") and not m["github"]:
                    continue
                eligible.append(m)
            if not eligible:
                return OWNER
            # 1) Honor AI's personalized target if it is an eligible member for this skill/access
            target = (item.get("target") or "").strip().lower()
            if target:
                for m in eligible:
                    if m["discord"].lower() == target:
                        return m["discord"]
            # 2) Otherwise rank eligible members: bug-fix weekly priority, then application profile match
            task_words = words(item.get("title", "") + " " + item.get("details", ""))
            scored = []
            for idx, m in enumerate(eligible):
                app = self._member_app_profile(conn, m["discord"])
                profile_text = " ".join(filter(None, (
                    app["languages"], app["skills"], app["why"],
                    m["specialty"] if "specialty" in cols else "",
                    m["about"] if "about" in cols else "",
                )))
                overlap = len(task_words & words(profile_text)) if profile_text else 0
                bug_rank = 1 if (item["kind"] == "bug" and m["discord"] in done_bug_week) else 0
                scored.append((bug_rank, -overlap, idx, m["discord"]))
        scored.sort()
        return scored[0][3]

    # staff decisions

    def accept(self, pid, by):
        """Create the task and offer it to the assignee. Returns the task id, or
        None when the proposal is not waiting any more."""
        p = self.get(pid)
        if not p or p["state"] != "proposed":
            return None
        tid = self.tasks.create(
            p["title"], p["details"], p["skill"], p["points"], by,
            kind=p.get("kind") or "other", due_days=p.get("due_days"),
            source_thread_id=p.get("source_thread_id") or "",
            source_author_id=p.get("source_author_id") or "",
        )
        with closing(self._connect()) as conn, conn:
            n = conn.execute("UPDATE proposals SET state = 'accepted', task_id = ?, decided_by = ?,"
                             " decided_at = ? WHERE id = ? AND state = 'proposed'",
                             (tid, by[:80], self.clock(), pid)).rowcount
            if n and p["assignee"] == OWNER:
                conn.execute("UPDATE tasks SET state = 'taken', assignee = ?, taken_at = ?"
                             " WHERE id = ?", (OWNER, self.clock(), tid))
        if not n:
            self.tasks.set_state(tid, "closed", by)
            return None
        if p["assignee"] != OWNER:
            self.tasks.offer(tid, by, only=[p["assignee"]])
        return tid

    def reject(self, pid, by):
        with closing(self._connect()) as conn, conn:
            return conn.execute(
                "UPDATE proposals SET state = 'rejected', decided_by = ?, decided_at = ?"
                " WHERE id = ? AND state = 'proposed'", (by[:80], self.clock(), pid)).rowcount > 0

    def edit(self, pid, fields, by):
        p = self.get(pid)
        if not p or p["state"] != "proposed":
            return False
        new = dict(p)
        new.update({k: fields[k] for k in FIELDS if k in fields})
        item = _clean(dict(new, source=p["source"], confidence=p["confidence"], kind=p["kind"]))
        if item is None or new["size"] not in SIZES or new["access"] not in ACCESS:
            raise ValueError("proposal")
        who = str(new["assignee"])
        if who != OWNER:
            with closing(self._connect()) as conn:
                if not conn.execute("SELECT 1 FROM members WHERE discord = ? AND status ="
                                    " 'active'", (who,)).fetchone():
                    raise ValueError("assignee")
        with closing(self._connect()) as conn, conn:
            conn.execute("UPDATE proposals SET title = ?, details = ?, skill = ?, points = ?,"
                         " size = ?, access = ?, assignee = ? WHERE id = ?",
                         (item["title"], item["details"], item["skill"], item["points"],
                          new["size"], new["access"], who, pid))
        return True

    def undo(self, pid, by):
        """Take back an accepted proposal (above all an automatic one): the task is
        closed, the open offer too, and the proposal is not proposed again."""
        p = self.get(pid)
        if not p or p["state"] != "accepted" or not p["task_id"]:
            return False
        task = self.tasks.get(p["task_id"])
        if task and (task["state"] == "done" or self.tasks.accepting(task["id"])):
            return False
        if task and task["state"] != "closed":
            if task["state"] == "taken" and task["assignee"] == OWNER:
                with closing(self._connect()) as conn, conn:
                    conn.execute("UPDATE tasks SET state = 'open', assignee = NULL WHERE id = ?",
                                 (task["id"],))
            self.tasks.set_state(task["id"], "closed", by)
        with closing(self._connect()) as conn, conn:
            conn.execute("UPDATE proposals SET state = 'rejected', decided_by = ?, decided_at = ?"
                         " WHERE id = ?", ("undone by " + by[:60], self.clock(), pid))
        return True


def main(argv=None):
    import argparse
    from .applications import Store
    from . import backlog_sync, grants
    p = argparse.ArgumentParser(description="Propose team tasks from live Discord, GitHub and Claude notes.")
    p.add_argument("--db", default="/var/lib/raye-site/site.db")
    p.add_argument("--backlog", default=os.environ.get("RAYE_PROPOSALS_BACKLOG",
                                                       "/var/lib/raye-site/backlog.md"))
    p.add_argument("--ollama", default=os.environ.get("RAYE_AI_OLLAMA_URL", "http://127.0.0.1:11434"))
    p.add_argument("--model", default=os.environ.get("RAYE_AI_OLLAMA_MODEL", "TechorayeAI:latest"))
    p.add_argument("--prs", default=os.environ.get("RAYE_PROPOSALS_PRS", "/var/lib/raye-site/open-prs.txt"),
                   help="a text file, one open pull request title per line")
    p.add_argument("--conf", default="/etc/raye-site/team-discord.json")
    p.add_argument("--mode", choices=("bugs", "ideas", "full"),
                   default=os.environ.get("RAYE_PROPOSALS_MODE", "full"),
                   help="bugs (hourly #bugs + idle coverage), ideas or full (daily with #ideas)")
    p.add_argument("--claude-inbox", default=os.environ.get("RAYE_CLAUDE_INBOX",
                                                            "/var/lib/raye-site/claude-inbox.md"),
                   help="file where owner/overflow tasks are routed for Claude Code")
    p.add_argument("--include-owner", action="store_true", default=False,
                   help="allow assigning proposals to owner instead of routing to Claude inbox")
    p.add_argument("--sync", action="store_true",
                   default=os.environ.get("RAYE_PROPOSALS_SYNC", "1") not in ("0", "false", "no"),
                   help="refresh backlog from live Discord #bugs/#ideas + VM 114 GitHub/Claude notes")
    args = p.parse_args(argv)
    team = tm.Team(Store(args.db))
    team.init()
    tasks = tk.Tasks(team)
    tasks.init()
    prop = Proposals(team, tasks)
    prop.init()
    discord_client, conf = None, {}
    include_ideas = args.mode != "bugs"
    if args.sync and os.path.isfile(args.conf) and os.path.isfile(grants.TOKEN_FILE):
        try:
            with open(args.conf, encoding="utf-8") as f:
                conf = json.load(f)
            with open(grants.TOKEN_FILE, encoding="utf-8") as f:
                tok = f.read().strip()
            if tok and conf.get("guild"):
                discord_client = grants.Discord(tok, conf["guild"])
                info = backlog_sync.sync_live_backlog(
                    conf, discord_client, args.backlog,
                    include_ideas=include_ideas, include_claude=include_ideas,
                )
                log.info("backlog synced (%s): %d bugs, %d ideas, github=%s, claude=%s",
                         args.mode, info["bugs"], info["ideas"], info["has_github"], info["has_claude"])
        except Exception as exc:
            log.warning("live backlog sync failed (%s), using existing backlog file", type(exc).__name__)
    claude_key = ai_client.load_claude_key()
    ai = ollama_ai(args.ollama, args.model, claude_key=claude_key,
                   claude_model=ai_client.default_claude_model(),
                   prefer_claude=bool(claude_key))
    if ai is None:
        raise SystemExit("no AI server configured")
    prs = open(args.prs, encoding="utf-8").read().splitlines() if args.prs and os.path.isfile(args.prs) else []
    with open(args.backlog, encoding="utf-8") as f:
        ids = prop.generate(
            f.read(), ai, prs, mode=args.mode, fill_all=True,
            skip_owner=not args.include_owner, claude_inbox_path=args.claude_inbox,
        )
    if ids and discord_client and conf.get("team_channel"):
        created = [prop.get(pid) for pid in ids]
        backlog_sync.post_digest(discord_client, conf["team_channel"], [c for c in created if c])
    elif getattr(prop, "last_error", None) and discord_client and conf.get("team_channel"):
        role_id = (conf.get("roles") or {}).get("team")
        backlog_sync.post_failure_alert(discord_client, conf["team_channel"], role_id, prop.last_error)
    print("%d tasks proposed (%d routed to Claude)" % (len(ids), getattr(prop, "routed_to_claude", 0)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
