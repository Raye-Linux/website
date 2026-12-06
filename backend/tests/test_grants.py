import io
import json
import os
import unittest
from unittest.mock import patch

from raye_site import grants


class GrantsCredentialTests(unittest.TestCase):
    def test_worker_uses_only_raw_raye_token_with_or_without_legacy_setting(self):
        conf_path = "/test/team-discord.json"
        for legacy in ({}, {"token_file": "/opt/rivenbot/bot/config.json"}):
            conf = {"guild": "123", "roles": {}, **legacy}

            def open_file(path, *args, **kwargs):
                path = os.path.normpath(path)
                if path == conf_path:
                    return io.StringIO(json.dumps(conf))
                if path == "/etc/raye-site/discord-bot-token":
                    return io.StringIO("fake-bot-token\n")
                self.fail(f"unexpected file access: {path}")

            with (self.subTest(legacy=bool(legacy)),
                  patch.object(grants, "open", side_effect=open_file, create=True),
                  patch.object(grants, "run_once", return_value={}) as run):
                self.assertEqual(grants.main(["--conf", conf_path]), 0)
                self.assertEqual(run.call_args.args[2].token, "fake-bot-token")
