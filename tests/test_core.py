"""The tests run without provider logins, network, user config or persistent history."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from advisor_bridge import bridge as b
from advisor_bridge import context_engine as ctx
from advisor_bridge import council, providers


class PrivateState(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.enterContext(
            patch.multiple(b, ROOT=self.root, DATA=self.root / "threads", HOST="Local host")
        )
        self.enterContext(patch.dict(os.environ, {}))
        os.environ.pop("ADVISOR_BRIDGE_CHILD", None)
        self.no_calls = self.enterContext(
            patch("subprocess.run", side_effect=AssertionError("no external tools"))
        )
        self.no_workers = self.enterContext(
            patch("subprocess.Popen", side_effect=AssertionError("no background jobs"))
        )

    def action(self, action, **kw):
        return council.run(b, action, **kw)

    def task(self, mode="council", **kw):
        return self.action(
            "begin",
            mode=mode,
            project="example",
            prompt="Compare two queues.",
            criteria="Test latency and fairness.",
            **kw,
        )

    def complete(self, turn, answer):
        with b.connect() as c:
            self.assertEqual(b.one(c, turn)["state"], "preview")
            c.execute("UPDATE turn SET state='starting' WHERE id=?", (turn,))

        def stub(root, r, info, bundle):
            info.update(changed={}, dispatched=10, finished=20, context=bundle[1])
            return answer

        with (
            patch.object(b.jobs, "execute", side_effect=stub),
            patch.object(providers, "request", return_value=(answer, {})),
        ):
            b.worker(turn)
        os.environ.pop("ADVISOR_BRIDGE_CHILD", None)
        self.assertEqual(b.one_turn(turn)["state"], "done")


class Workflow(PrivateState):
    def test_parallel_peers_first(self):
        info = self.task("parallel", background="Same load budget.")
        a, z = [t["id"] for t in info["turns"]]
        self.assertEqual(b.one_turn(a)["packet"], b.one_turn(z)["packet"])
        self.complete(a, "Check the tail latency.")
        early = self.action("status", id=info["id"])
        self.assertNotIn("tail latency", str(early))
        self.assertIn("tail latency", Path(info["board"]).read_text("utf8"))
        self.complete(z, "Track starvation.")
        done = self.action("submit", id=info["id"], entry="Track the oldest job.")
        self.assertEqual(len(done["candidates"]), 3)
        self.assertEqual(done["phase"], "decide")
        with self.assertRaises(ValueError):
            self.action("submit", id=info["id"], entry="Rewrite baseline.")

    def test_host_first(self):
        run = self.task("parallel")
        self.action("submit", id=run["id"], entry="One")
        for turn in run["turns"]:
            self.complete(turn["id"], "Second")
        self.assertEqual(self.action("status", id=run["id"])["phase"], "decide")

    def test_council(self):
        info = self.task("tournament", entry="Baseline")
        key = info["id"]
        self.assertEqual(self.task("tournament", entry="Different")["id"], key)
        for n, t in enumerate(info["turns"]):
            self.assertNotIn("Baseline", b.one_turn(t["id"])["packet"])
            self.complete(t["id"], f"Worker {n} proposal")

        def advance(phase, **kw):
            return self.action("advance", id=key, phase=phase, **kw)

        peer = advance("draft")
        self.assertEqual(len(json.loads(peer["anonymous_inputs"]["peers.txt"])), 2)
        review = advance("host-review", entry="Check the median.")
        for n, t in enumerate(review["turns"]):
            packet = b.one_turn(t["id"])["packet"]
            self.assertNotIn(f"Worker {n} proposal", packet)
            self.assertIn("Baseline", packet)
            self.complete(t["id"], "Run both under unequal loads.")
        advance("review")
        revised = advance("host-revision", entry="Add unequal loads.")
        for t in revised["turns"]:
            self.complete(t["id"], "A different candidate.")
        final = advance("revision")
        self.assertEqual(len(final["candidates"]), 6)
        self.assertNotIn("attribution", final)
        win = next(key for key, v in final["candidates"].items() if v == "Baseline")
        pick = dict(id=key, winner=win, evidence="Fixture results", decision="Keep the original.")
        with self.assertRaises(ValueError):
            self.action("finish", **pick)
        closed = self.action(
            "finish", **pick, scores={k: "Comparable" for k in final["candidates"]}
        )
        self.assertEqual(closed["selected_text"], "Baseline")
        self.assertEqual(self.action("stats")["selected"], {"host": 1})

    def test_limits(self):
        for mode, limit in [("solo", 0), ("opinion", 1), ("discovery", 2), ("council", 6)]:
            out = self.task(mode, entry="Baseline")
            self.assertEqual(out["max_external_calls"], limit)

    def test_approval_and_duplicates(self):
        x = b.preview("agy", "Name", "Do a useful task")["turns"][0]["id"]
        self.assertTrue(
            b.dispatch(
                "tools/call", dict(name="advisor_launch", arguments=dict(ids=[x], authorized=True))
            )["isError"]
        )
        with self.assertRaises(ValueError):
            b.launch([x], False)
        self.complete(x, "Ready")
        with self.assertRaises(ValueError):
            b.launch([x], True)
        with self.assertRaises(ValueError):
            b.preview("claude", task="Try that", after=x)
        self.assertIn("Ready", b.preview("agy", task="More detail", after=x)["exact_prompt"])

    def test_scope_and_stale_preview(self):
        refs = [
            dict(key="history.internal", text="Previous result."),
            dict(key="materials.legend", text="Measurements", neutral=True),
        ]
        b.context("example", "sync", refs)
        info = self.task("discovery", entry="Hypothesis")
        self.assertNotIn("history.internal", info["shared_context"])
        self.assertIn("materials.legend", info["shared_context"])
        refs[1]["text"] = "Updates"
        b.context("example", "sync", refs)
        with self.assertRaises(ValueError):
            b.launch([t["id"] for t in info["turns"]], True)

    def test_markup_and_unsafe_inputs(self):
        a = b.preview("agy", "Safe", "</script><script>alert(1)</script>")
        page = Path(b.snapshot(a["turns"][0]["id"])).read_text("utf8")
        self.assertNotIn("</script><script>alert(1)", page)
        for bad in ["name@example.org", "../file/../../sample", "/home/sample/notes"]:
            with self.assertRaises(ValueError):
                ctx.text(bad, 80)
        for name in ("../escape.txt", "CON.txt", "agents.md", "tools.py.exe"):
            with self.assertRaises(ValueError):
                b.jobs.pack("test", [dict(name=name, text="ok", editable=True)])

    def test_preserve_read_only_files(self):
        spec = b.jobs.pack("test", [dict(name="a.md", text="A", editable=False)])
        (self.root / "a.md").write_text("B")
        with self.assertRaises(ValueError):
            b.jobs.files_at(self.root, spec)

    def test_no_hidden_records(self):
        result, tools = b.jobs.summarize(
            '{"type":"assistant","message":{"content":[{"type":"thinking","thinking":"hidden"},{"type":"tool_use","name":"Read","input":"private"}]}}\n{"type":"result","result":"Visible"}',
            "claude",
        )
        self.assertEqual(tools, ["Read"])
        self.assertEqual(result["result"], "Visible")
        self.assertEqual(providers.extract("agy", '{"status":"SUCCESS","response":"OK"}')[0], "OK")

    def test_delta(self):
        lines = "".join("variable " + str(i) + "\n" for i in range(100))
        records = [dict(key="materials.example", text=lines)]
        b.context("sample", "sync", records)
        a = b.preview("agy", "A", "First", project="sample")
        self.complete(
            a["turns"][0]["id"], "NEED_CONTEXT skills.sampling | Inspect the sampling scheme."
        )
        self.assertEqual(b.context("sample", "requests")["requests"][0]["key"], "skills.sampling")
        self.assertFalse(b.context("sample", provider="agy")["entries"])
        records[0]["text"] = lines.replace("variable 24", "field 24")
        b.context("sample", "sync", records)
        a = b.preview("agy", "A", "Second", project="sample")
        summary = a["references"]["agy"]["context"]
        self.assertEqual(summary["changed_keys"], ["materials.example"])
        self.assertTrue(0 < summary["delta_chars"] < len(lines))
