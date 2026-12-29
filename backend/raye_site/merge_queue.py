"""The merge job's side of the proofs, voluntary PRs, and AI-approved PR queue, run on the site host:
    python3 -m raye_site.merge_queue list
    echo '{"state": "merged", "note": "..."}' | python3 -m raye_site.merge_queue done <id>
    python3 -m raye_site.merge_queue head <id> <commit>
IDs:
    <digits>      task_proofs row
    vol:<digits>  voluntary_prs row
    auto:<digits> ai_pr_merges row (clean open PRs approved by Lio)
VM 114 reads the work from `list`, merges with OWNER_PATHS/CI guards, and reports each result."""

import json
import re
import sqlite3
import sys
import time
from contextlib import closing

from . import applications, task_proof, tasks, team, voluntary_prs

DB = "/var/lib/raye-site/site.db"

AUTO_SCHEMA = """
CREATE TABLE IF NOT EXISTS ai_pr_merges (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    repo      TEXT NOT NULL,
    number    INTEGER NOT NULL,
    head_sha  TEXT NOT NULL,
    author    TEXT NOT NULL DEFAULT '',
    title     TEXT NOT NULL DEFAULT '',
    summary   TEXT NOT NULL DEFAULT '',
    state     TEXT NOT NULL DEFAULT 'pending'
        CHECK (state IN ('pending', 'owner', 'merged', 'failed')),
    note      TEXT NOT NULL DEFAULT '',
    since     REAL NOT NULL,
    done_at   REAL,
    UNIQUE (repo, number, head_sha)
);
"""


def _connect(db_path=DB):
    conn = sqlite3.connect(db_path, timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


def init_auto_merges(db_path=DB):
    with closing(_connect(db_path)) as conn:
        conn.executescript(AUTO_SCHEMA)
        conn.commit()


def queue_auto_merge(db_path, repo, number, head_sha, author="", title="", summary="", now=None):
    init_auto_merges(db_path)
    ts = float(now if now is not None else time.time())
    with closing(_connect(db_path)) as conn, conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO ai_pr_merges (repo, number, head_sha, author, title, summary, since)"
            " VALUES (?,?,?,?,?,?,?)",
            (repo[:64], int(number), head_sha[:64], (author or "")[:80], (title or "")[:200],
             (summary or "")[:500], ts),
        )
        return cur.rowcount > 0


def _pending_auto(db_path=DB):
    init_auto_merges(db_path)
    with closing(_connect(db_path)) as conn:
        rows = conn.execute(
            "SELECT id, repo, number, head_sha, since, note FROM ai_pr_merges"
            " WHERE state = 'pending' ORDER BY id"
        ).fetchall()
    return [
        {
            "id": f"auto:{r['id']}",
            "owner": "Raye-Linux",
            "repo": r["repo"],
            "number": int(r["number"]),
            "head": r["head_sha"],
            "released": "",
            "since": float(r["since"]),
            "note": r["note"] or "",
        }
        for r in rows
    ]


def _auto_done(aid, state, note="", db_path=DB):
    init_auto_merges(db_path)
    if state == "seen":
        return True
    mapped = "pending" if state == "waiting" else state
    if mapped not in ("pending", "owner", "merged", "failed"):
        return False
    done_at = time.time() if mapped in ("merged", "failed") else None
    with closing(_connect(db_path)) as conn, conn:
        conn.execute(
            "UPDATE ai_pr_merges SET state = ?, note = ?, done_at = COALESCE(?, done_at) WHERE id = ?",
            (mapped, (note or "")[:400], done_at, int(aid)),
        )
    return True


def _auto_set_head(aid, sha, db_path=DB):
    if not re.fullmatch(r"[0-9a-f]{40}", sha or ""):
        raise ValueError("sha")
    init_auto_merges(db_path)
    with closing(_connect(db_path)) as conn, conn:
        conn.execute("UPDATE ai_pr_merges SET head_sha = ? WHERE id = ? AND head_sha = ''", (sha, int(aid)))
        row = conn.execute("SELECT head_sha FROM ai_pr_merges WHERE id = ?", (int(aid),)).fetchone()
    return row[0] if row else ""


def _bundle():
    crew = team.Team(applications.Store(DB, time.time), time.time, ai=lambda a: None)
    proofs = task_proof.Proofs(tasks.Tasks(crew))
    vol = voluntary_prs.VoluntaryPRs(crew)
    return proofs, vol


def main(argv, stdin=None):
    proofs, vol = _bundle()
    if argv[:1] == ["list"]:
        proofs.init()
        vol.init()
        merges = proofs.pending_merges() + vol.pending_merges() + _pending_auto(DB)
        print(json.dumps({"merge": merges, "watch": proofs.watch_merges()}))
        return 0
    if len(argv) == 2 and argv[0] == "done":
        answer = json.load(stdin or sys.stdin)
        rid = argv[1]
        st, note = answer["state"], str(answer.get("note", ""))
        if rid.isdigit():
            proofs.merge_done(int(rid), st, note)
            return 0
        if rid.startswith("vol:") and rid[4:].isdigit():
            vol.init()
            vol.merge_done(int(rid[4:]), st, note)
            return 0
        if rid.startswith("auto:") and rid[5:].isdigit():
            _auto_done(int(rid[5:]), st, note, DB)
            return 0
    if len(argv) == 3 and argv[0] == "head":
        rid, sha = argv[1], argv[2]
        if rid.isdigit():
            print(proofs.set_head(int(rid), sha))
            return 0
        if rid.startswith("vol:") and rid[4:].isdigit():
            vol.init()
            print(vol.set_head(int(rid[4:]), sha))
            return 0
        if rid.startswith("auto:") and rid[5:].isdigit():
            print(_auto_set_head(int(rid[5:]), sha, DB))
            return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
