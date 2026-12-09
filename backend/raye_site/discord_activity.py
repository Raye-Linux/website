"""Trust Score from Discord activity, and the scores shown on Discord.

Each day the grants worker counts what every member wrote on the Raye server the
day before (UTC), with Discord's message search, and adds a point per PER_POINT
messages, DAY_MAX at most. A day counts once: the count is kept per member.
It also keeps one message in the team channel with every score, highest first."""

import logging
import sqlite3
import time
from contextlib import closing

log = logging.getLogger(__name__)

DAY = 86400
PER_POINT = 20
DAY_MAX = 3
DISCORD_EPOCH_MS = 1420070400000
BOARD_EVERY = 3600
PAUSE = 1                 # seconds between two searches (Discord rate limit)

SCHEMA = """
CREATE TABLE IF NOT EXISTS discord_activity (
    discord_id TEXT NOT NULL, day TEXT NOT NULL, messages INTEGER NOT NULL,
    PRIMARY KEY (discord_id, day));
CREATE TABLE IF NOT EXISTS discord_board (
    channel TEXT PRIMARY KEY, message TEXT NOT NULL, at REAL NOT NULL);
"""


def snowflake(ts):
    return str((int(ts * 1000) - DISCORD_EPOCH_MS) << 22)


def _connect(db_path):
    conn = sqlite3.connect(db_path, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def score_yesterday(db_path, discord, clock=time.time):
    """Count the day before for each member not counted yet. Returns points given."""
    from .applications import Store
    from .team import Team

    end = int(clock() // DAY * DAY)
    day = time.strftime("%Y-%m-%d", time.gmtime(end - DAY))
    with closing(_connect(db_path)) as conn:
        todo = conn.execute(
            "SELECT discord, discord_id FROM members WHERE status = 'active'"
            " AND discord_id IS NOT NULL AND discord_id NOT IN"
            " (SELECT discord_id FROM discord_activity WHERE day = ?)", (day,)).fetchall()
    team = Team(Store(db_path), clock)
    given = 0
    for row in todo:
        status, found = discord.call(
            "GET", "/guilds/%s/messages/search?author_id=%s&min_id=%s&max_id=%s"
            % (discord.guild, row["discord_id"], snowflake(end - DAY), snowflake(end)))
        if status == 429:
            break                      # rate limited: the next run goes on
        if status != 200 or not isinstance(found, dict):
            continue                   # 202: Discord is still indexing; retried later
        count = int(found.get("total_results") or 0)
        with closing(_connect(db_path)) as conn, conn:
            conn.execute("INSERT OR IGNORE INTO discord_activity VALUES (?, ?, ?)",
                         (row["discord_id"], day, count))
        points = min(DAY_MAX, count // PER_POINT)
        if points and team.add_event(row["discord"], points,
                                     "Discord: %d messages on %s" % (count, day), "discord",
                                     source="discord:%s:%s" % (day, row["discord_id"])):
            given += points
        time.sleep(PAUSE)
    return given


def leaderboard_text(members):
    rows = sorted((m for m in members if m.get("status") == "active"),
                  key=lambda m: (-m["score"], m["discord"]))
    lines = ["**Raye Team Trust Score** (highest first)"]
    for rank, m in enumerate(rows, 1):
        mark = " (frozen)" if m.get("frozen") else ""
        lines.append("`%2d.` **%s** %d, level %d%s" % (rank, m["discord"], m["score"],
                                                       m.get("level", 0), mark))
    lines.append("Scores grow with merged pull requests, reviews and Discord activity.")
    return "\n".join(lines)[:1990]


def post_leaderboard(db_path, discord, channel, clock=time.time, force=False):
    """Keep one message in the channel with the scores, edited at most once an hour."""
    from .applications import Store
    from .team import Team

    with closing(_connect(db_path)) as conn:
        row = conn.execute("SELECT message, at FROM discord_board WHERE channel = ?",
                           (channel,)).fetchone()
    if row and not force and clock() - row["at"] < BOARD_EVERY and row["at"] > 0:
        return False
    body = {"content": leaderboard_text(Team(Store(db_path), clock).members()),
            "allowed_mentions": {"parse": []}}
    message = None
    if row:
        status, _ = discord.call("PATCH", "/channels/%s/messages/%s" % (channel, row["message"]),
                                 body)
        message = row["message"] if status == 200 else None
    if message is None:
        status, sent = discord.call("POST", "/channels/%s/messages" % channel, body)
        if status != 200 or not sent:
            log.warning("Trust Score board not posted (Discord answered %s)", status)
            return False
        message = sent["id"]
    with closing(_connect(db_path)) as conn, conn:
        conn.execute("INSERT OR REPLACE INTO discord_board VALUES (?, ?, ?)",
                     (channel, message, clock()))
    return True
