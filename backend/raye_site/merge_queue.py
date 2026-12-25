"""The merge job's side of the proofs table, run on the site host:
    python3 -m raye_site.merge_queue list
    echo '{"state": "merged", "note": "..."}' | python3 -m raye_site.merge_queue done <proof id>
    python3 -m raye_site.merge_queue head <proof id> <commit>
VM 114 reads the work from `list`, merges, and reports each result with `done`.
The note goes on the standard input: it holds text from GitHub and must never
be part of a command line. The site itself never holds a GitHub token."""

import json
import sys
import time

from . import applications, task_proof, tasks, team

DB = "/var/lib/raye-site/site.db"


def _proofs():
    crew = team.Team(applications.Store(DB, time.time), time.time, ai=lambda a: None)
    return task_proof.Proofs(tasks.Tasks(crew))


def main(argv, stdin=None):
    proofs = _proofs()
    if argv[:1] == ["list"]:
        proofs.init()
        print(json.dumps({"merge": proofs.pending_merges(), "watch": proofs.watch_merges()}))
        return 0
    if len(argv) == 2 and argv[0] == "done" and argv[1].isdigit():
        answer = json.load(stdin or sys.stdin)
        proofs.merge_done(int(argv[1]), answer["state"], str(answer.get("note", "")))
        return 0
    if len(argv) == 3 and argv[0] == "head" and argv[1].isdigit():
        print(proofs.set_head(int(argv[1]), argv[2]))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
