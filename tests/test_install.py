import json
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from advisor_bridge import installer as i
from advisor_bridge import json_config, paths


class Setup(unittest.TestCase):
    def test_registration(self):
        for host in i.HOSTS:
            with self.subTest(host=host):
                s = "answer = 42\n" if host == "codex" else '{"other":"http://example.org"}'
                first = i.changed(host, s)
                self.assertEqual(i.changed(host, first), first)
                live = i.changed(host, first, allow=True)
                self.assertIn("--allow-launch", live)
                removed = i.changed(host, live, remove=True)
                self.assertNotIn(i.KEY, removed)
                if host == "codex":
                    self.assertEqual(tomllib.loads(removed), tomllib.loads(s))
                else:
                    self.assertEqual(json.loads(removed)["other"], "http://example.org")

    def test_comments_preserved(self):
        raw = '{\n // model shortlist\n "mcp": {"servers": {"other":{"a":1},},}, /* tail */\n}'
        updated = i.changed("opencode", raw)
        self.assertIn("// model shortlist", updated)
        self.assertIn("/* tail */", updated)
        self.assertIn(i.KEY, json_config.parse(updated)["mcp"]["servers"])
        self.assertEqual(
            json_config.parse(i.changed("opencode", updated, remove=True)), json_config.parse(raw)
        )

    def test_conflicts(self):
        with self.assertRaises(ValueError):
            i.changed("claude", '{"mcpServers":{"advisor_bridge":{"command":"external"}}}')
        with self.assertRaises(ValueError):
            i.changed("codex", '[mcp_servers.advisor_bridge]\ncommand="external"\n')
        with self.assertRaises(ValueError):
            i.changed("desktop", '{"a":1,"a":2}')

    def test_install_and_uninstall(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            targets = {k: home / (k + ".config") for k in i.HOSTS}
            with (
                patch.object(i, "paths", return_value=targets),
                patch.object(i, "ROOT", home),
                patch.object(i, "RUNTIME", home / "test.pyz"),
                patch("builtins.print"),
            ):
                i.install(i.HOSTS, dry=True)
                self.assertFalse(list(home.iterdir()))
                i.install(i.HOSTS)
                for p in targets.values():
                    self.assertIn(i.KEY, p.read_text("utf8"))
                i.install(i.HOSTS, remove=True)
                for p in targets.values():
                    self.assertNotIn(i.KEY, p.read_text("utf8"))

    def test_standalone_mcp(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            file = root / "test app.pyz"
            paths.pack(file)
            req = [
                ("initialize", {}),
                ("tools/list", {}),
                (
                    "tools/call",
                    {
                        "name": "advisor_prepare",
                        "arguments": {
                            "provider": "both",
                            "title": "Dry run",
                            "task": "Propose tests",
                            "project": "demo",
                        },
                    },
                ),
                (
                    "tools/call",
                    {"name": "advisor_launch", "arguments": {"ids": ["any"], "authorized": True}},
                ),
            ]
            stream = "".join(
                json.dumps(dict(id=k, jsonrpc="2.0", method=m, params=p)) + "\n"
                for k, (m, p) in enumerate(req)
            )
            env = dict(os.environ, ADVISOR_BRIDGE_HOME=str(root / "data"))
            env.pop("ADVISOR_BRIDGE_CHILD", None)
            result = subprocess.run(
                [sys.executable, "-I", str(file), "serve"],
                cwd=root,
                env=env,
                input=stream,
                capture_output=True,
                encoding="utf8",
                check=True,
            )
            init, tools, preview, blocked = [
                json.loads(row)["result"] for row in result.stdout.splitlines()
            ]
            self.assertEqual(init["serverInfo"]["name"], "advisor-bridge")
            self.assertIn("advisor_council", [v["name"] for v in tools["tools"]])
            self.assertEqual(len(preview["structuredContent"]["turns"]), 2)
            self.assertTrue(blocked["isError"])
            self.assertIn("disabled", blocked["content"][0]["text"])
