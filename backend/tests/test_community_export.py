"""The list of Raye Community accounts the staff panel reads (deploy/prod-01)."""
import os
import subprocess
import sys
from pathlib import Path

from raye_site import identity

SCRIPT = Path(__file__).resolve().parents[2] / "deploy" / "prod-01" / "raye-community-accounts"
ACCOUNT = "00000000-0000-4000-8000-000000000001"


def run(tmp_path, psql_body):
    fake = tmp_path / "bin"
    fake.mkdir(exist_ok=True)
    (fake / "psql").write_text("#!/bin/sh\n" + psql_body)
    (fake / "psql").chmod(0o755)
    out = tmp_path / "accounts.txt"
    env = {"PATH": "%s:%s" % (fake, os.environ["PATH"]), "RAYE_COMMUNITY_ACCOUNTS_FILE": str(out),
           "RAYE_COMMUNITY_DATABASE_URL": "postgres:///raye_community"}
    done = subprocess.run([sys.executable, "-I", str(SCRIPT)], env=env, capture_output=True, text=True)
    return done, out


def test_the_panel_can_read_what_the_export_writes(tmp_path):
    done, out = run(tmp_path, "cat >/dev/null; printf '%s\\n' " + ACCOUNT)

    assert done.returncode == 0, done.stderr
    lookup = identity.FileCommunityLookup(str(out))
    assert lookup.community_has_account(ACCOUNT) is True
    assert lookup.community_has_account("00000000-0000-4000-8000-000000000002") is False
    assert out.stat().st_mode & 0o777 == 0o640
    assert ACCOUNT not in done.stdout + done.stderr


def test_a_failed_query_keeps_the_previous_list(tmp_path):
    (tmp_path / "accounts.txt").write_text(ACCOUNT + "\n")

    done, out = run(tmp_path, "cat >/dev/null; exit 2")

    assert done.returncode != 0
    assert out.read_text() == ACCOUNT + "\n"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["accounts.txt", "bin"]
