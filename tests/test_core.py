"""The tests run without provider logins, network, user config or persistent history."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from advisor_bridge import bridge as b
from advisor_bridge import clearance, commands, council
from advisor_bridge import context_engine as ctx
from advisor_bridge import harness as hx

STUB = Path(__file__).with_name("stub_cli.py")


class PrivateState(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        # The real state folder is always resolved. A temp folder can sit behind a link.
        self.root = Path(scratch.name).resolve()
        self.enterContext(
            patch.multiple(b, ROOT=self.root, DATA=self.root / "threads", HOST="Local host")
        )
        self.enterContext(patch.object(clearance, "ROOT", self.root))
        self.enterContext(patch.dict(os.environ, {}))
        for name in ("ADVISOR_BRIDGE_CHILD", "ADVISOR_PI_PROVIDER", "STUB_FAIL", "STUB_ODD"):
            os.environ.pop(name, None)
        self.no_calls = self.enterContext(
            patch("subprocess.run", side_effect=AssertionError("no external tools"))
        )
        self.no_workers = self.enterContext(
            patch("subprocess.Popen", side_effect=AssertionError("no background jobs"))
        )

    def action(self, action, **kw):
        return council.run(b, action, **kw)

    def settings(self, **kw):
        (self.root / "settings.json").write_text(json.dumps(kw), "utf8")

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
            patch.object(hx, "request", return_value=answer),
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
        s = hx.Stream("claude")
        for line in (
            '{"type":"assistant","message":{"content":[{"type":"thinking","thinking":"hidden"},{"type":"tool_use","name":"Read","input":"private"}]}}',
            '{"type":"result","subtype":"success","result":"Visible"}',
        ):
            s.feed(line)
        self.assertEqual(s.trail(), ["Read"])
        self.assertEqual(s.finish()[0], "Visible")
        self.assertNotIn("hidden", s.text + str(s.tools))
        self.assertNotIn("private", s.text + str(s.tools))
        for field in ("response", "result", "text"):
            whole = hx.Stream("agy")
            whole.whole('{\n "status": "SUCCESS",\n "' + field + '": "OK"\n}')
            self.assertEqual(whole.finish()[0], "OK")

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


class Clearance(PrivateState):
    def test_ordinary_text_passes(self):
        for fine in (
            "Keep the token budget small.",
            "The secret to speed is caching.",
            "A task-oriented approach.",
            "Use @property and @media rules.",
            "See doi 10.1234/abcd.5678901234.",
        ):
            self.assertEqual(clearance.outbound(fine, 200), fine)

    def test_credentials_always_refused(self):
        self.settings(clearance="open")
        for bad in ("api_key = abcdef123456", "password: hunter2hunter2", "sk-" + "a" * 24):
            with self.assertRaises(ValueError):
                clearance.outbound(bad, 200)
            with self.assertRaises(ValueError):
                clearance.soften(bad, 200)

    def test_strict_refuses_and_open_notes(self):
        text = "Mail sam@example.org or read https://example.org/a"
        with self.assertRaises(ValueError):
            clearance.outbound(text, 200)
        self.settings(clearance="open")
        clearance.NOTES.clear()
        self.assertEqual(clearance.outbound(text, 200), text)
        self.assertEqual(clearance.NOTES, ["text: address", "text: link"])

    def test_brief_is_masked_not_refused(self):
        clearance.NOTES.clear()
        sent = clearance.soften("Repo at /home/sam/shop. Docs https://example.org/x. Keep it.", 500)
        self.assertNotIn("sam", sent)
        self.assertNotIn("example.org", sent)
        self.assertIn("[path]", sent)
        self.assertIn("[link]", sent)
        self.assertIn("Keep it.", sent)
        self.assertIn("masked", clearance.NOTES[0])

    def test_reply_is_kept_and_flagged(self):
        text, flags = clearance.inbound("Write to sam@example.org about token budgets.")
        self.assertIn("sam@example.org", text)
        self.assertEqual(flags, ["address"])
        with self.assertRaises(ValueError):
            clearance.inbound("  ")


class Targets(PrivateState):
    def test_defaults(self):
        self.assertEqual(hx.targets("both"), [("agy", "agy-default"), ("claude", "claude-default")])
        self.assertEqual(hx.targets("all"), hx.targets("both"))
        self.assertEqual(hx.targets("Claude Code"), [("claude", "claude-default")])
        self.assertEqual(hx.model_args("agy"), [])

    def test_experimental_harnesses_are_off(self):
        with self.assertRaises(ValueError):
            hx.targets("codex")
        self.settings(harnesses={"codex": True, "pi": True})
        self.assertEqual(hx.targets("codex"), [("codex", "codex-default")])
        with self.assertRaises(ValueError):
            hx.targets("pi")
        self.settings(harnesses={"codex": True, "pi": True}, pi_provider="test")
        self.assertEqual(len(hx.targets("all")), 4)

    def test_model_names(self):
        self.settings(models={"agy": ["small-fast-high", "small-fast-low"], "claude": ["opus-5-5"]})
        self.assertEqual(hx.targets("agy", "fast high"), [("agy", "small-fast-high")])
        self.assertEqual(hx.targets("claude:opus 5.5"), [("claude", "opus-5-5")])
        self.assertEqual(hx.targets("opus"), [("claude", "opus-5-5")])
        self.assertEqual(hx.targets("claude:some-new-model"), [("claude", "some-new-model")])
        self.assertEqual(hx.model_args("claude", "opus-5-5"), ["--model", "opus-5-5"])
        for bad in (("agy", "fast"), ("nobody", None), ("both", "x"), ("claude", "a b;c")):
            with self.assertRaises(ValueError):
                hx.targets(*bad)

    def test_turn_keeps_its_model(self):
        a = b.preview("claude", "Name", "Do a useful task", model="some-new-model")["turns"][0]
        self.assertEqual(a["model"], "some-new-model")
        self.complete(a["id"], "Ready")
        again = b.preview("claude", task="More detail", after=a["id"])["turns"][0]
        self.assertEqual(again["model"], "some-new-model")


class Handoff(PrivateState):
    files = [dict(name="notes.md", text="# Stock\n", editable=True)]

    def test_preview_only_host_never_launches(self):
        out = b.handoff(
            "claude", "Add a line.", brief="Goal: tidy.", files=self.files, authorized=True
        )
        self.assertFalse(out["launched"])
        self.assertIn("Preview only", out["notice"])
        self.assertEqual(out["turns"][0]["state"], "preview")
        self.assertIn("Goal: tidy.", b.one_turn(out["turns"][0]["id"])["packet"])

    def test_launch_when_the_host_is_trusted(self):
        with patch.object(b, "HOST_LAUNCH", True), patch("subprocess.Popen") as started:
            out = b.handoff("agy, claude", "Add a line.", files=self.files, authorized=True)
            self.assertTrue(out["launched"])
            self.assertEqual(started.call_count, 2)
            self.assertEqual({t["state"] for t in out["turns"]}, {"starting"})
            again = b.handoff("agy, claude", "Add a line.", files=self.files, authorized=True)
            self.assertFalse(again["launched"])
            self.assertEqual(started.call_count, 2)

    def test_long_brief_travels_as_a_file(self):
        brief = "\n".join(f"- finding {i} is settled" for i in range(400))
        out = b.handoff("claude", "Add a line.", brief=brief, files=self.files)
        names = {f["name"]: f["editable"] for f in out["files"]}
        self.assertEqual(names, {"notes.md": True, "brief.md": False})
        with self.assertRaises(ValueError):
            b.handoff("claude", "Go.", files=[dict(name="brief.md", text="x", editable=False)])

    def test_brief_under_strict_clearance(self):
        out = b.dispatch(
            "tools/call",
            dict(
                name="advisor_handoff",
                arguments=dict(to="claude", task="Fix it.", brief="Repo at /home/sam/shop."),
            ),
        )
        self.assertFalse(out.get("isError"))
        info = out["structuredContent"]
        self.assertIn("masked", info["clearance_notes"][0])
        self.assertNotIn("/home/sam", b.one_turn(info["turns"][0]["id"])["packet"])


class Commands(PrivateState):
    def prompt(self, name, **args):
        out = b.dispatch("prompts/get", {"name": name, "arguments": args})
        return out["messages"][0]["content"]["text"]

    def test_the_server_lists_the_commands(self):
        names = [p["name"] for p in b.dispatch("prompts/list", {})["prompts"]]
        self.assertEqual(names, ["handoff", "parallel", "opinion", "inbox", "advisor-comparison"])

    def test_a_served_prompt_is_never_an_approval(self):
        for name in ("handoff", "parallel", "opinion"):
            text = self.prompt(name)
            self.assertNotIn("authorized=true", text)
            self.assertIn("Prepare the preview first", text)
            # The approval rule stands above the steps.
            self.assertLess(text.index("Prepare the preview first"), text.index("\n1. "))
        self.assertIn("Target: claude:opus.", self.prompt("handoff", to="claude:opus"))
        self.assertIn("Launch nothing", self.prompt("inbox"))
        self.assertIn(
            "Pick a cache key.", self.prompt("advisor-comparison", task="Pick a cache key.")
        )
        with self.assertRaises(commands.Unknown):
            self.prompt("nope")

    def test_arguments_are_cut_and_cleaned(self):
        text = commands.text("handoff", {"to": "codex\x00", "note": "x" * 9000})
        self.assertIn("Target: codex.", text)
        self.assertLess(len(text), 7000)

    def test_only_a_file_the_person_starts_carries_the_yes(self):
        home = self.root / "home"
        for name in ("XDG_CONFIG_HOME", "CODEX_HOME"):
            os.environ.pop(name, None)
        for host in ("claude", "opencode", "codex"):
            made = commands.write(host, home)
            self.assertEqual(len(made), 4)
            self.assertEqual(commands.write(host, home), made)
        skill = (home / ".claude/skills/handoff/SKILL.md").read_text("utf8")
        self.assertIn("disable-model-invocation: true", skill)
        self.assertIn("authorized=true", skill)
        self.assertIn("$ARGUMENTS", skill)
        for other in (".config/opencode/commands/handoff.md", ".codex/skills/handoff/SKILL.md"):
            text = (home / other).read_text("utf8")
            self.assertNotIn("authorized=true", text)
            self.assertLess(text.index("Prepare the preview first"), text.index("\n1. "))
        self.assertNotIn(
            "authorized=true", (home / ".claude/skills/inbox/SKILL.md").read_text("utf8")
        )

    def test_a_file_from_someone_else_is_left_alone(self):
        home = self.root / "home"
        other = home / ".claude/skills/inbox/SKILL.md"
        other.parent.mkdir(parents=True)
        other.write_text("mine", "utf8")
        for remove in (False, True):
            with self.assertRaisesRegex(ValueError, "not written by Advisor Bridge"):
                commands.write("claude", home, remove=remove)
        self.assertEqual(other.read_text("utf8"), "mine")
        self.assertFalse((home / ".claude/skills/handoff").exists())

    def test_removal_takes_only_our_files(self):
        home = self.root / "home"
        commands.write("claude", home)
        (home / ".claude/skills/parallel/notes.txt").write_text("keep", "utf8")
        self.assertEqual(len(commands.write("claude", home, remove=True, dry=True)), 4)
        self.assertTrue((home / ".claude/skills/handoff/SKILL.md").exists())
        commands.write("claude", home, remove=True)
        self.assertFalse((home / ".claude/skills/handoff").exists())
        self.assertTrue((home / ".claude/skills/parallel/notes.txt").exists())
        self.assertEqual(commands.write("claude", home, remove=True), [])


class Terminal(PrivateState):
    def cli(self, *args):
        from advisor_bridge import __main__ as entry

        with patch("builtins.print") as shown:
            entry.control(entry.parser().parse_args(list(args)))
        return " ".join(str(a) for call in shown.call_args_list for a in call.args)

    def test_handoff_previews_and_sends_nothing(self):
        note = self.root / "notes.md"
        note.write_text("# Stock\n", "utf8")
        brief = self.root / "brief.txt"
        brief.write_text("Goal: tidy.", "utf8")
        text = self.cli(
            "handoff",
            "Add a line.",
            "--to",
            "claude:opus,agy",
            "--brief",
            str(brief),
            "--edit",
            str(note),
        )
        self.assertIn("Nothing was sent", text)
        turns = b.view()["threads"]
        self.assertEqual([t["state"] for t in turns], ["preview", "preview"])
        self.assertEqual({t["model"] for t in turns}, {"opus", "agy-default"})
        self.assertEqual(note.read_text("utf8"), "# Stock\n")

    def test_doctor_and_harnesses(self):
        text = self.cli("doctor")
        self.assertIn("codex", text)
        self.assertIn("No provider calls", text)
        self.assertIn("strict", self.cli("harnesses"))


class Parsers(unittest.TestCase):
    def read(self, family, lines, model=None):
        s = hx.Stream(family, ["notes.md"], model)
        for line in lines:
            s.feed(json.dumps(line))
        return s

    def test_codex(self):
        s = self.read(
            "codex",
            [
                {"type": "item.started", "item": {"type": "command_execution", "command": "ls"}},
                {"type": "item.completed", "item": {"type": "agent_message", "text": "Done."}},
                {"type": "turn.completed", "usage": {"input_tokens": 9, "output_tokens": 2}},
            ],
        )
        self.assertEqual(s.finish(), ("Done.", [], []))
        self.assertEqual(s.trail(), ["shell"])
        self.assertEqual(s.usage, {"input_tokens": 9, "output_tokens": 2})

    def test_pi(self):
        message = {
            "role": "assistant",
            "model": "m-1",
            "content": [{"type": "text", "text": "Done."}],
        }
        s = self.read(
            "pi",
            [
                {"type": "tool_execution_start", "toolName": "read", "args": {"path": "notes.md"}},
                {"type": "message_end", "message": message},
                {"type": "agent_end"},
            ],
            "m-1",
        )
        self.assertEqual(s.finish(), ("Done.", ["m-1"], []))
        self.assertEqual(s.trail(), ["read notes.md"])

    def test_other_model_is_flagged_not_dropped(self):
        result = {
            "type": "result",
            "subtype": "success",
            "result": "Kept.",
            "modelUsage": {"x": {}},
        }
        self.assertEqual(self.read("claude", [result], "opus").finish()[2], ["unexpected-model"])
        self.assertEqual(self.read("claude", [result]).finish()[2], [])

    def test_failure_has_no_answer(self):
        with self.assertRaises(ValueError):
            self.read("codex", [{"type": "turn.failed"}]).finish()
        with self.assertRaises(ValueError):
            self.read("agy", [{"event": "result", "result": {"status": "ERROR"}}]).finish()


class LiveRun(unittest.TestCase):
    """Real child processes, with a stand-in for each agent CLI. No logins, no network."""

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        # The real state folder is always resolved. A temp folder can sit behind a link.
        self.root = Path(scratch.name).resolve()
        self.enterContext(
            patch.multiple(b, ROOT=self.root, DATA=self.root / "threads", HOST="Local host")
        )
        self.enterContext(patch.object(clearance, "ROOT", self.root))
        self.enterContext(patch.dict(os.environ, {"ADVISOR_PI_PROVIDER": "test"}))
        for name in ("ADVISOR_BRIDGE_CHILD", "STUB_FAIL", "STUB_ODD", "STUB_HANG", "STUB_DELAY"):
            os.environ.pop(name, None)
        self.enterContext(
            patch.object(
                hx, "prefix", lambda key: [sys.executable, "-I", str(STUB), hx.REG[key]["family"]]
            )
        )
        self.enterContext(patch.object(hx, "check_plan", lambda *a: None))
        (self.root / "settings.json").write_text('{"harnesses":{"codex":true,"pi":true}}', "utf8")

    def run_turns(self, ids):
        with b.connect() as c:
            for key in ids:
                c.execute("UPDATE turn SET state='starting' WHERE id=?", (key,))
        for key in ids:
            b.worker(key)
            os.environ.pop("ADVISOR_BRIDGE_CHILD", None)
        return [b.one_turn(key) for key in ids]

    def test_every_harness_edits_its_own_copy(self):
        files = [dict(name="notes.md", text="# Stock\n", editable=True)]
        out = b.handoff("all", "Add one line to notes.md.", brief="Goal: tidy.", files=files)
        turns = self.run_turns([t["id"] for t in out["turns"]])
        self.assertEqual([t["provider"] for t in turns], ["agy", "claude", "codex", "pi"])
        for t in turns:
            receipt = json.loads(t["receipt"])
            self.assertEqual(t["state"], "done", receipt)
            self.assertIn("Added one line", t["answer"])
            self.assertEqual(list(receipt["changed"]), ["notes.md"])
            self.assertTrue(receipt["tools"])
            self.assertNotIn("hidden reasoning", t["answer"] + t["receipt"])
        live = (self.root / "live.js").read_text("utf8")
        self.assertTrue(live.startswith("window.__advisorLive"))
        view = b.view(turns[0]["thread"])
        self.assertEqual(len({m["thread"] for m in view["messages"]}), 4)

    def test_odd_reply_is_kept_and_failure_is_explained(self):
        os.environ.update(STUB_ODD="claude", STUB_FAIL="agy")
        files = [dict(name="notes.md", text="# Stock\n", editable=True)]
        out = b.delegate("both", "Stock", "Add one line to notes.md.", files, model=None)
        agy, claude = self.run_turns([t["id"] for t in out["turns"]])
        self.assertEqual(claude["state"], "done")
        self.assertEqual(json.loads(claude["receipt"])["flags"], ["address", "link"])
        self.assertEqual(agy["state"], "inspect")
        self.assertEqual(json.loads(agy["receipt"])["diagnostic"], "quota")
        with self.assertRaises(ValueError):
            b.launch([agy["id"]], True)

    def test_chosen_model_reaches_the_cli(self):
        out = b.preview("claude", "Name", "Say hello.", model="some-new-model")
        turn = self.run_turns([out["turns"][0]["id"]])[0]
        self.assertEqual(turn["state"], "done")
        self.assertEqual(json.loads(turn["receipt"])["reported"], ["some-new-model"])
        text = b.preview("agy", "Name", "Say hello.")
        self.assertEqual(self.run_turns([text["turns"][0]["id"]])[0]["state"], "done")

    def test_timeout_stops_the_child(self):
        os.environ["STUB_HANG"] = "1"
        stream = hx.Stream("claude")
        with self.assertRaises(subprocess.TimeoutExpired):
            hx.run(hx.prefix("claude"), "", self.root, 5, stream, hx.Live(self.root, "none"))
        self.assertEqual(stream.lines, 1)
