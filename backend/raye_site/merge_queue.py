"""The merge job's side of the proofs table, run on the site host:
    python3 -m raye_site.merge_queue list
    python3 -m raye_site.merge_queue done <proof id> merged|failed [note]
VM 114 reads the approved pull requests from `list`, merges them, and reports
each result with `done`. The site itself never holds a GitHub token."""

import json
import sys

from . import task_proof

DB = "/var/lib/raye-site/site.db"


def _proofs():
    import sqlite3
    from contextlib import contextmanager

    class Team:
        clock = staticmethod(__import__("time").time)

        @contextmanager
        def _conn(self):
            yield

        def _connect(self):
            conn = sqlite3.connect(DB, timeout=30)
            conn.row_factory = sqlite3.Row
            return conn

    class Tasks:
        team = Team()
        clock = Team.clock

    return task_proof.Proofs(Tasks())


def main(argv):
    proofs = _proofs()
    if argv[:1] == ["list"]:
        proofs.init()
        print(json.dumps(proofs.pending_merges()))
        return 0
    if argv[:1] == ["done"] and len(argv) >= 3 and argv[1].isdigit():
        proofs.merge_done(int(argv[1]), argv[2], " ".join(argv[3:]))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
