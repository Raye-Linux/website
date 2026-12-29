"""Builds a live, prioritized backlog for proposals.py from:
  1. Discord #bugs and #ideas forum channels (live via Bot API)
  2. Daily GitHub repo & issues scan + Claude Code notes synced from VM 114

Bugs are always placed first (weekly bug-fix priority); high-impact community
and Claude ideas follow (monthly release cadence)."""

import json
import logging
import os
import time
from pathlib import Path

log = logging.getLogger(__name__)

DEFAULT_BUGS_CHANNEL = "1570839289099452498"
DEFAULT_IDEAS_CHANNEL = "1570839290106089632"
SKIP_TITLES = ("how to report a bug", "how to suggest", "rules", "guide")


def _clean_line(text, limit=320):
    one = " ".join(str(text or "").replace("|", "/").split())
    return one[:limit] + ("..." if len(one) > limit else "")


def fetch_forum_threads(discord, guild_id, channel_id, *, max_threads=25):
    """Return list of dicts {'id', 'title', 'excerpt', 'archived'} for a Discord forum channel."""
    if not channel_id:
        return []
    threads = []
    seen = set()
    # Active guild threads
    st, data = discord.call("GET", f"/guilds/{guild_id}/threads/active")
    if st == 200 and isinstance(data, dict):
        for t in data.get("threads") or []:
            if str(t.get("parent_id")) == str(channel_id) and t.get("id") not in seen:
                seen.add(t["id"])
                threads.append(t)
    # Recent public archived threads (not locked)
    st, arch = discord.call("GET", f"/channels/{channel_id}/threads/archived/public?limit=20")
    if st == 200 and isinstance(arch, dict):
        for t in arch.get("threads") or []:
            meta = t.get("thread_metadata") or {}
            if not meta.get("locked") and t.get("id") not in seen:
                seen.add(t["id"])
                threads.append(t)
    out = []
    for t in threads[:max_threads]:
        title = _clean_line(t.get("name") or "", 120)
        if not title or any(s in title.lower() for s in SKIP_TITLES):
            continue
        excerpt = ""
        # Starter message id equals thread id for Discord forum posts
        mst, msg = discord.call("GET", f"/channels/{t['id']}/messages/{t['id']}")
        if mst == 200 and isinstance(msg, dict):
            excerpt = _clean_line(msg.get("content") or "", 300)
        out.append({
            "id": str(t["id"]),
            "owner_id": str(t.get("owner_id") or ""),
            "title": title,
            "excerpt": excerpt,
            "archived": bool((t.get("thread_metadata") or {}).get("archived")),
        })
    return out


def format_section(heading, items, kind_label):
    if not items:
        return ""
    lines = [
        f"## {heading}",
        "",
        "| Thread / ID | Title | Details | Priority / Kind |",
        "|---|---|---|---|",
    ]
    for it in items:
        owner = f" author:{it['owner_id']}" if it.get("owner_id") else ""
        lines.append(
            f"| thread:{it['id']}{owner} | {it['title']} | {it.get('excerpt') or '(no details)'} | {kind_label} |"
        )
    lines.append("")
    return "\n".join(lines)


def build_backlog(bugs=(), ideas=(), github_scan_md="", claude_notes_md=""):
    """Assemble the full Markdown backlog with bugs strictly prioritized first."""
    parts = [
        "# Raye Linux live backlog (bugs first, monthly ideas second)",
        "",
    ]
    if bugs:
        parts.append(format_section("Discord #bugs (TOP PRIORITY — weekly bug fixes)", bugs, "bug P1"))
    if github_scan_md and github_scan_md.strip():
        parts.append("## GitHub repositories & issues scan (daily)\n\n" + github_scan_md.strip() + "\n")
    if claude_notes_md and claude_notes_md.strip():
        parts.append("## Claude Code notes & ideas (VM 114)\n\n" + claude_notes_md.strip() + "\n")
    if ideas:
        parts.append(format_section("Discord #ideas (monthly release — high-impact only)", ideas, "idea"))
    return "\n".join(p for p in parts if p).strip() + "\n"


def sync_live_backlog(conf, discord, output_path, *,
                      github_scan_path="/var/lib/raye-site/github-scan.md",
                      claude_notes_path="/var/lib/raye-site/claude-notes.md",
                      include_ideas=True, include_claude=True):
    """Fetch live Discord #bugs (+ optionally #ideas) and merge with VM 114 scans."""
    guild_id = conf.get("guild")
    bugs_ch = conf.get("bugs_channel") or DEFAULT_BUGS_CHANNEL
    ideas_ch = conf.get("ideas_channel") or DEFAULT_IDEAS_CHANNEL
    bugs = fetch_forum_threads(discord, guild_id, bugs_ch) if guild_id and discord else []
    ideas = (fetch_forum_threads(discord, guild_id, ideas_ch)
             if include_ideas and guild_id and discord else [])
    github_md = ""
    if github_scan_path and os.path.isfile(github_scan_path):
        try:
            github_md = Path(github_scan_path).read_text(encoding="utf-8")
        except OSError:
            pass
    claude_md = ""
    if include_claude and claude_notes_path and os.path.isfile(claude_notes_path):
        try:
            claude_md = Path(claude_notes_path).read_text(encoding="utf-8")
        except OSError:
            pass
    text = build_backlog(bugs, ideas, github_md, claude_md)
    if output_path and (bugs or ideas or github_md or claude_md):
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        Path(output_path).write_text(text, encoding="utf-8")
        # Save thread index next to backlog so completed tasks can message original #bugs/#ideas threads
        idx_path = Path(output_path).parent / "thread-index.json"
        try:
            existing = json.loads(idx_path.read_text(encoding="utf-8")) if idx_path.is_file() else {}
        except (OSError, ValueError):
            existing = {}
        for kind_name, rows in (("bug", bugs), ("idea", ideas)):
            for it in rows:
                existing[it["id"]] = {
                    "id": it["id"],
                    "owner_id": it.get("owner_id") or "",
                    "title": it["title"],
                    "kind": kind_name,
                }
        try:
            idx_path.write_text(json.dumps(existing, indent=2), encoding="utf-8")
        except OSError:
            pass
    return {"bugs": len(bugs), "ideas": len(ideas), "has_github": bool(github_md),
            "has_claude": bool(claude_md), "text": text}


def post_digest(discord, channel_id, proposals):
    """Post a concise summary of newly generated bug tasks and high-impact ideas to staff."""
    if not discord or not channel_id or not proposals:
        return False
    proposals = [p for p in proposals if str(p.get("assignee") or "").lower() not in ("owner", "techoraye")]
    if not proposals:
        return False
    bugs = [p for p in proposals if p.get("kind") == "bug"]
    ideas = [p for p in proposals if p.get("kind") == "idea"]
    other = [p for p in proposals if p.get("kind") not in ("bug", "idea")]
    lines = ["**Daily AI task & idea scan:**"]
    if bugs:
        lines.append("Priority bug fixes (7-day cadence):")
        for p in bugs[:5]:
            status = "auto-assigned" if p.get("state") == "accepted" else "needs review"
            lines.append(f"- [{p['skill']}] **{p['title']}** -> {p['assignee']} ({status})")
    if ideas:
        lines.append("High-impact ideas (monthly cadence):")
        for p in ideas[:5]:
            status = "auto-assigned" if p.get("state") == "accepted" else "needs review"
            lines.append(f"- [{p['skill']}] **{p['title']}** -> {p['assignee']} ({status})")
    if other:
        for p in other[:3]:
            status = "auto-assigned" if p.get("state") == "accepted" else "needs review"
            lines.append(f"- [{p['skill']}] **{p['title']}** -> {p['assignee']} ({status})")
    content = "\n".join(lines)[:1900]
    st, _ = discord.call("POST", f"/channels/{channel_id}/messages",
                         {"content": content, "allowed_mentions": {"parse": []}})
    return st in (200, 201)


def post_failure_alert(discord, channel_id, role_id, reason):
    """Ping the team when the daily AI task generator fails so humans can review."""
    if not discord or not channel_id:
        return False
    ping = f"<@&{role_id}> " if role_id else ""
    content = (
        f"{ping}**Daily AI task scan failed** (`{str(reason)[:120]}`). "
        "Please check the backlog / AI service — it will retry automatically on the next run."
    )
    allowed = {"roles": [str(role_id)]} if role_id else {"parse": []}
    st, _ = discord.call("POST", f"/channels/{channel_id}/messages",
                         {"content": content[:1900], "allowed_mentions": allowed})
    return st in (200, 201)
