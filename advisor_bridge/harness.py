"""Harness registry and live runner. One entry per outside agent CLI.

Every harness runs through its own signed-in CLI in a throwaway folder, with no MCP
servers, no browser and no API-key route. Codex and Pi are experimental: their event
formats were checked against stand-ins, not every release, so they stay off until
settings.json enables them.
"""

import hashlib
import json
import os
import re
import shutil
import signal
import sqlite3
import subprocess
import tempfile
import threading
import time
from contextlib import closing, suppress
from pathlib import Path

from . import clearance

HOME = Path.home()
ID = r"[A-Za-z0-9][A-Za-z0-9._/-]{0,99}"

# family picks the event parser. stable means the harness is on without a setting.
REG = {
    "agy": dict(name="Antigravity", short="Antigravity", cli="agy", family="agy", stable=True),
    "claude": dict(name="Claude Code", short="Claude", cli="claude", family="claude", stable=True),
    "codex": dict(name="Codex", short="Codex", cli="codex", family="codex", stable=False),
    "pi": dict(name="Pi", short="Pi", cli="pi", family="pi", stable=False),
}
# The default model is the CLI's own unless ADVISOR_<HARNESS>_MODEL names one.
MODELS = {k: os.environ.get("ADVISOR_" + k.upper() + "_MODEL") or k + "-default" for k in REG}
LEGACY = ("agy", "claude")  # what "both" has always meant
ALIAS = {
    "antigravity": "agy",
    "gemini": "agy",
    "claude-code": "claude",
    "claudecode": "claude",
    "openai": "codex",
    **{k: k for k in REG},
}


def model_args(key, model=None):
    model = model or MODELS[key]
    if model == key + "-default":
        return []
    if not re.fullmatch(ID, model):
        raise ValueError("Invalid model ID")
    return ["--model", model]


def models(key):
    """Models a person may name loosely: the default, and the list in settings.json."""
    extra = clearance.settings().get("models", {})
    extra = extra.get(key, []) if isinstance(extra, dict) else []
    found = [MODELS[key], *[m for m in extra if isinstance(m, str)]]
    return [m for m in dict.fromkeys(found) if re.fullmatch(ID, m)]


def allowed(key, model):
    return key in REG and isinstance(model, str) and bool(re.fullmatch(ID, model))


def _loose(name):
    return re.sub(r"[\s._]+", "-", str(name).strip().lower())


def _match(key, want):
    """Models in this harness's list that fit a loosely written name."""
    norm = _loose(want)
    pool = models(key)
    exact = [m for m in pool if _loose(m) == norm]
    return exact or [m for m in pool if norm in _loose(m)]


def pick(key, want):
    """The model for a loosely written name such as "opus 5.5".

    A name from the harness's list wins. Any other well-formed model ID is passed to
    the CLI as written, and the CLI decides whether it exists.
    """
    if not want:
        return MODELS[key]
    hits = _match(key, want)
    if len(hits) == 1:
        return hits[0]
    if hits:
        raise ValueError(
            f'"{want}" fits several {REG[key]["name"]} models: ' + ", ".join(hits) + ". Name one."
        )
    plain = re.sub(r"\s+", "-", str(want).strip())
    if not re.fullmatch(ID, plain):
        raise ValueError(f'"{want}" is not a model ID.')
    return plain


def enabled(key):
    choice = clearance.settings().get("harnesses", {})
    value = choice.get(key) if isinstance(choice, dict) else None
    return REG[key]["stable"] if value is None else value is True


def active():
    return [k for k in REG if enabled(k)]


def expand(provider):
    """A provider argument as a list of harness keys."""
    if provider == "both":
        keys = list(LEGACY)
    elif provider == "all":
        keys = active()
    else:
        keys = provider if isinstance(provider, list) else [provider]
    if (
        not keys
        or len(set(keys)) != len(keys)
        or any(not isinstance(k, str) or k not in REG for k in keys)
    ):
        raise ValueError("Unknown provider. Use " + ", ".join(REG) + ", both or all.")
    for k in keys:
        if not enabled(k):
            raise ValueError(REG[k]["name"] + " is not enabled. Check advisor_harnesses.")
        if k == "pi":
            route()  # Say so at the preview, not after launch.
    return keys


def targets(provider, model=None):
    """A provider argument as (harness, model) pairs.

    Accepts a harness, both, all, harness:model, a model from a harness's list, or a
    list of those.
    """
    plain = isinstance(provider, list) and all(k in REG for k in provider)
    if provider in ("both", "all") or (plain and model is None):
        if model:
            raise ValueError("Name one harness when you choose a model.")
        return [(k, MODELS[k]) for k in expand(provider)]
    out = []
    for item in provider if isinstance(provider, list) else [provider]:
        if not isinstance(item, str) or not item.strip():
            raise ValueError("Unknown provider. Use " + ", ".join(REG) + ", both or all.")
        head, _, tail = item.strip().partition(":")
        key = ALIAS.get(re.sub(r"[\s_]+", "-", head.strip().lower()))
        if key:
            expand(key)
            out.append((key, pick(key, tail or model)))
            continue
        if tail or model:
            raise ValueError('Unknown harness "' + head + '". Use ' + ", ".join(REG) + ".")
        found = [(k, m) for k in active() for m in _match(k, head)]
        if len(found) != 1:
            raise ValueError(
                f'No single listed model fits "{head}". Name the harness too, as harness:model.'
            )
        out.append(found[0])
    if len(set(out)) != len(out):
        raise ValueError("The same harness and model is named twice.")
    return out


def _shim(path):
    """An npm launcher on Windows is a script. Run its JavaScript entry with node, never a shell."""
    node = shutil.which("node")
    try:
        text = Path(path).with_suffix(".cmd").read_text("utf8", errors="replace")
    except OSError:
        text = ""
    hit = re.search(r'node_modules[\\/][^"\r\n%]+?\.[cm]?js', text)
    script = Path(path).parent / hit.group() if hit else None
    if node and node.lower().endswith(".exe") and script and script.is_file():
        return [str(Path(node).resolve()), str(script.resolve())]
    raise ValueError("Native subscription CLI unavailable")


def prefix(key):
    """The command that starts this harness, without arguments."""
    name = REG[key]["cli"]
    if os.name == "nt":
        known = {
            "agy": HOME / "AppData/Local/agy/bin/agy.exe",
            "claude": HOME
            / "AppData/Roaming/npm/node_modules/@anthropic-ai/claude-code/bin/claude.exe",
        }
        if name in known and known[name].is_file():
            return [str(known[name])]
    path = shutil.which(name)
    if not path:
        raise ValueError("Native subscription CLI unavailable")
    if os.name == "nt" and not path.lower().endswith(".exe"):
        return _shim(path)
    return [str(Path(path).resolve())]


def route():
    """Pi serves many providers. The person names the signed-in one to use."""
    value = os.environ.get("ADVISOR_PI_PROVIDER") or clearance.settings().get("pi_provider")
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,60}", value):
        raise ValueError("Pi needs a signed-in provider. Set pi_provider in settings.json.")
    return value


def describe():
    rows = []
    for key, e in REG.items():
        try:
            prefix(key)
            found = True
        except ValueError:
            found = False
        rows.append(
            dict(
                provider=key,
                harness=e["name"],
                model=MODELS[key],
                models=models(key),
                installed=found,
                enabled=enabled(key),
                experimental=not e["stable"],
            )
        )
    return rows


BILLING = {
    "agy": (
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "GOOGLE_GENAI_USE_VERTEXAI",
        "GOOGLE_APPLICATION_CREDENTIALS",
    ),
    "claude": (
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "ANTHROPIC_BASE_URL",
        "CLAUDE_CODE_USE_BEDROCK",
        "CLAUDE_CODE_USE_VERTEX",
        "CLAUDE_CODE_USE_FOUNDRY",
    ),
    "codex": ("OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL", "AZURE_OPENAI_API_KEY"),
    "pi": (),
}
STATUS = {
    "agy": ["usage", "--json"],
    "claude": ["auth", "status", "--json"],
    "codex": ["login", "status"],
}


def check_plan(key, start, cwd):
    """Refuse any route that is not the person's own signed-in subscription."""
    if any(os.environ.get(k) for k in BILLING[key]):
        raise ValueError("Alternative billing route configured")
    args = ["auth", "check", "--provider", route(), "--json"] if key == "pi" else STATUS[key]
    r = subprocess.run(
        [*start, *args],
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        encoding="utf8",
        errors="replace",
        timeout=45,
    )
    if r.returncode:
        raise ValueError("Subscription status unavailable")
    if key == "codex":
        if "chatgpt" not in (r.stdout + r.stderr).lower():
            raise ValueError("Cannot verify ChatGPT sign-in")
        return
    try:
        obj = json.loads(r.stdout)
    except ValueError:
        obj = {}
    if key == "agy":
        if obj.get("status") != "SUCCESS" or "Gemini Models" not in str(obj.get("response", "")):
            raise ValueError("Cannot verify Gemini quota")
    elif key == "claude":
        if not (
            obj.get("loggedIn")
            and obj.get("authMethod") == "claude.ai"
            and obj.get("apiProvider") == "firstParty"
            and obj.get("subscriptionType")
        ):
            raise ValueError("Cannot verify Claude subscription")
    elif obj.get("status") != "ready" or obj.get("authType") != "oauth":
        raise ValueError("Cannot verify Pi sign-in")


PI_QUIET = [
    "--no-extensions",
    "--no-mcp",
    "--no-skills",
    "--no-prompt-templates",
    "--no-context-files",
    "--no-approve",
]
CODEX_QUIET = ["--json", "--ephemeral", "--ignore-user-config", "--ignore-rules"]
CLAUDE_LIVE = ["--output-format", "stream-json", "--verbose", "--include-partial-messages"]


def text_cmd(key, start, instruction, text, model=None):
    """A no-tools question. Returns the command and what to write to stdin."""
    chosen = model_args(key, model)
    if key == "agy":
        return [
            *start,
            "--no-server",
            "--disable-slash-commands",
            "--sandbox",
            "--mode",
            "plan",
            *chosen,
            "--output-format",
            "json",
            "--print",
            text,
        ], None
    if key == "claude":
        return [
            *start,
            "-p",
            *chosen,
            "--no-session-persistence",
            "--tools",
            "",
            "--strict-mcp-config",
            "--setting-sources",
            "project",
            "--system-prompt",
            instruction,
            *CLAUDE_LIVE,
        ], text
    if key == "codex":
        return [
            *start,
            "exec",
            *CODEX_QUIET,
            "--skip-git-repo-check",
            "--sandbox",
            "read-only",
            *chosen,
            "-",
        ], text
    return [
        *start,
        "--print",
        "--mode",
        "json",
        "--no-session",
        "--no-tools",
        *PI_QUIET,
        "--provider",
        route(),
        *chosen,
        "--system-prompt",
        instruction,
    ], text


def work_cmd(key, start, path, instruction, task, model=None):
    """A file worker confined to one folder."""
    chosen = model_args(key, model)
    if key == "claude":
        return [
            *start,
            "-p",
            *chosen,
            "--restricted",
            "--strict-mcp-config",
            "--no-session-persistence",
            "--disable-slash-commands",
            "--tools",
            "Read,Edit,Write,Glob,Grep",
            "--permission-mode",
            "acceptEdits",
            "--system-prompt",
            instruction,
            *CLAUDE_LIVE,
        ], task
    if key == "agy":
        folder = path.as_posix()
        rules = {
            "permissions": {
                "deny": [
                    "command(*)",
                    "mcp(*)",
                    "read_url(*)",
                    "execute_url(*)",
                    "download_url(*)",
                ],
                "allow": ["read_file(" + folder + ")", "write_file(" + folder + ")"],
            }
        }
        return [
            *start,
            "--no-server",
            "--sandbox",
            "--disable-slash-commands",
            "--mode",
            "accept-edits",
            "--settings",
            json.dumps(rules, separators=(",", ":")),
            *chosen,
            "--output-format",
            "stream-json",
            "--print",
            task,
        ], None
    if key == "codex":
        # Codex reads and edits through a sandboxed shell. The sandbox keeps it in this folder.
        return [
            *start,
            "exec",
            *CODEX_QUIET,
            "--skip-git-repo-check",
            "--sandbox",
            "workspace-write",
            "--cd",
            str(path),
            *chosen,
            "-",
        ], task
    return [
        *start,
        "--print",
        "--mode",
        "json",
        "--no-session",
        "--tools",
        "read,edit,write,grep,find,ls",
        *PI_QUIET,
        "--provider",
        route(),
        *chosen,
        "--system-prompt",
        instruction,
    ], task


ARGV_LIMIT = 28000  # Windows refuses a longer command line.


def uses_argv(key):
    return key == "agy"


class Stream:
    """Reads one harness's event lines. Keeps tool names, visible text and the final result.

    Tool arguments are never stored. A file name is kept only when it is one of the
    declared files of this job. Hidden reasoning is never read.
    """

    def __init__(self, key, names=(), model=None):
        self.key, self.family, self.model = key, REG[key]["family"], model or MODELS[key]
        self.names = set(names)
        self.tools, self.files, self.text = [], set(), ""
        self.final = self.last = None
        self.usage, self.models, self.error = {}, [], None
        self.partial, self.seen, self.lines = False, set(), 0

    def tool(self, name, params=None):
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_0-9.-]{1,75}", name):
            return
        blob = json.dumps(params, ensure_ascii=False) if params is not None else ""
        hits = [n for n in self.names if n in blob]
        self.files.update(hits)
        self.tools.append(name + (" " + hits[0] if len(hits) == 1 else ""))

    def gap(self):
        if self.text and not self.text.endswith("\n"):
            self.text += "\n\n"

    def say(self, piece, new=False):
        if not isinstance(piece, str) or not piece:
            return
        if new:
            self.gap()
        self.text += piece

    def feed(self, line):
        try:
            x = json.loads(line)
        except ValueError:
            return
        if isinstance(x, dict):
            self.lines += 1
            getattr(self, "_" + self.family)(x)

    def whole(self, out):
        """Some harnesses print one JSON document, not one event per line."""
        if self.final is None:
            try:
                x = json.loads(out)
            except ValueError:
                return
            if isinstance(x, dict):
                getattr(self, "_" + self.family)(x)

    def _claude(self, x):
        kind = x.get("type")
        if kind == "stream_event":
            ev = x.get("event") or {}
            delta = ev.get("delta") or {}
            block = ev.get("content_block") or {}
            if ev.get("type") == "content_block_start" and block.get("type") == "text":
                self.partial = True
                self.gap()
            elif ev.get("type") == "content_block_delta" and delta.get("type") == "text_delta":
                self.partial = True
                self.say(delta.get("text"))
        elif kind == "assistant":
            for item in (x.get("message") or {}).get("content", []):
                if not isinstance(item, dict):
                    continue
                if item.get("type") == "tool_use":
                    self.tool(item.get("name"), item.get("input"))
                elif item.get("type") == "text" and not self.partial:
                    self.say(item.get("text"), True)
        elif kind == "result":
            self.final = x

    def _agy(self, x):
        up = x.get("step_update") or {}
        info = up.get("tool_info") or {}
        name, mark = info.get("name"), (up.get("step_index"), info.get("name"))
        if name and mark not in self.seen:
            self.seen.add(mark)
            self.tool(name, info.get("parameters"))
        for field in ("text", "message", "content"):
            if isinstance(up.get(field), str):
                self.say(up[field], True)
                break
        if x.get("event") == "result":
            self.final = x.get("result")
        elif x.get("status") and any(k in x for k in ("response", "result", "text")):
            self.final = x

    def _codex(self, x):
        kind, item = x.get("type"), x.get("item") or {}
        sort = item.get("type")
        if kind == "item.completed" and sort == "agent_message":
            self.last = item.get("text")
            self.say(self.last, True)
        elif kind == "item.started" and sort == "command_execution":
            self.tool("shell", item.get("command"))
        elif kind == "item.completed" and sort == "file_change":
            for change in item.get("changes") or [{}]:
                self.tool("edit", change if isinstance(change, dict) else None)
        elif kind == "item.started" and sort in ("mcp_tool_call", "web_search"):
            self.tool(sort)
        elif kind == "turn.completed":
            self.final = dict(result=self.last, usage=x.get("usage"))
        elif kind in ("turn.failed", "error"):
            self.error = "turn failed"

    def _pi(self, x):
        kind = x.get("type")
        if kind == "message_update":
            ev = x.get("assistantMessageEvent") or {}
            if ev.get("type") == "text_start":
                self.gap()
            elif ev.get("type") == "text_delta":
                self.partial = True
                self.say(ev.get("delta"))
        elif kind == "tool_execution_start":
            self.tool(x.get("toolName"), x.get("args"))
        elif kind == "message_end":
            m = x.get("message") or {}
            if m.get("role") != "assistant":
                return
            parts = [
                p.get("text", "")
                for p in m.get("content", [])
                if isinstance(p, dict) and p.get("type") == "text"
            ]
            if "".join(parts).strip():
                self.last = "\n".join(parts)
                if not self.partial:
                    self.say(self.last, True)
            if m.get("model"):
                self.models.append(m["model"])
            if isinstance(m.get("usage"), dict):
                self.usage = m["usage"]
            if m.get("stopReason") == "error":
                self.error = "turn failed"
        elif kind == "agent_end":
            self.final = dict(result=self.last)

    def finish(self):
        """The answer, the models the harness reported, and flags.

        Raises only when there is no answer. A reply from another model than the one
        asked for is kept and flagged.
        """
        obj, flags = self.final, []
        if not isinstance(obj, dict) or obj.get("is_error") or obj.get("error") or self.error:
            raise ValueError("Provider error")
        if self.family == "agy":
            if str(obj.get("status", "")).upper() != "SUCCESS":
                raise ValueError("AGY error")
            answer = obj.get("response") or obj.get("result") or obj.get("text")
        elif self.family == "claude":
            if obj.get("subtype") != "success":
                raise ValueError("Claude error")
            answer = obj.get("result")
        else:
            answer = obj.get("result")
        ids = list((obj.get("modelUsage") or {}).keys()) + self.models
        ids.extend(obj[k] for k in ("model", "modelId", "model_id") if obj.get(k))
        ids = list(dict.fromkeys(k for k in ids if isinstance(k, str)))
        wanted = self.model
        if wanted != self.key + "-default" and any(
            wanted not in k and k not in wanted for k in ids
        ):
            flags.append("unexpected-model")
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("Empty reply")
        usage = obj.get("usage") if isinstance(obj.get("usage"), dict) else self.usage
        fields = (
            "input_tokens",
            "output_tokens",
            "cache_creation_input_tokens",
            "cache_read_input_tokens",
            "cache_read_tokens",
            "cached_input_tokens",
            "total_tokens",
            "input",
            "output",
            "cacheRead",
            "totalTokens",
        )
        self.usage = {
            k: usage[k] for k in fields if type((usage or {}).get(k)) is int and usage[k] >= 0
        }
        return answer.strip(), ids, flags

    def trail(self):
        return self.tools[:70]


LIVE_SQL = (
    "CREATE TABLE IF NOT EXISTS ab_live"
    "(turn TEXT PRIMARY KEY,data TEXT NOT NULL,updated REAL NOT NULL)"
)


def _store(root):
    return sqlite3.connect(Path(root) / "threads" / "threads.sqlite", timeout=3)


class Live:
    """Best-effort progress for the viewer. A failure here never changes a job's result."""

    def __init__(self, root, key):
        self.root, self.key = Path(root), key
        self.started, self.last, self.pid = time.time(), 0.0, None

    def write(self, stream, force=False):
        now = time.time()
        if not force and now - self.last < 0.7:
            return
        self.last = now
        data = dict(
            started=int(self.started),
            tools=stream.tools[-40:],
            text=stream.text[-6000:],
            chars=len(stream.text),
            events=stream.lines,
        )
        try:
            with closing(_store(self.root)) as c, c:
                c.execute(LIVE_SQL)
                c.execute(
                    "INSERT OR REPLACE INTO ab_live VALUES(?,?,?)",
                    (self.key, json.dumps(data, ensure_ascii=False), now),
                )
            publish(self.root)
        except (sqlite3.Error, OSError):
            pass

    def close(self):
        try:
            with closing(_store(self.root)) as c, c:
                c.execute(LIVE_SQL)
                c.execute("DELETE FROM ab_live WHERE turn=?", (self.key,))
        except (sqlite3.Error, OSError):
            pass


def snapshot(c):
    """Progress of turns that are running now, and a stamp that changes with any turn's state."""
    c.execute(LIVE_SQL)
    live = {}
    running = (
        "SELECT l.turn,l.data FROM ab_live l JOIN turn t ON t.id=l.turn "
        "WHERE t.state IN ('running','starting')"
    )
    for key, raw in c.execute(running):
        live[key] = json.loads(raw)
    row = c.execute(
        "SELECT coalesce(max(updated),0),count(*),coalesce(sum(state='done'),0),"
        "coalesce(sum(state IN ('running','starting')),0) FROM turn"
    ).fetchone()
    return live, ":".join(str(v) for v in row)


def states(c):
    """State of the most recent turns, so a saved page knows when to reload itself."""
    recent = "SELECT id,state FROM turn ORDER BY updated DESC,rowid DESC LIMIT 300"
    return {key: state for key, state in c.execute(recent)}


def publish(root):
    """Write live.js beside the saved pages. They load it as a script, so no server is needed."""
    root = Path(root)
    try:
        with closing(_store(root)) as c, c:
            live, stamp = snapshot(c)
            recent = states(c)
        body = json.dumps(dict(stamp=stamp, live=live, states=recent), ensure_ascii=False)
        for mark in "<>&\u2028\u2029":
            body = body.replace(mark, "\\u%04x" % ord(mark))
        temp = root / ("live-" + str(os.getpid()) + ".tmp")
        temp.write_text("window.__advisorLive&&window.__advisorLive(" + body + ");", "utf8")
        temp.replace(root / "live.js")
    except (sqlite3.Error, OSError):
        pass


def _stop(p):
    """End the harness and everything it started."""
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(p.pid)],
                capture_output=True,
                timeout=20,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        else:
            os.killpg(p.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        with suppress(OSError):
            p.kill()


def run(cmd, body, cwd, timeout, stream, live):
    """Run one harness and read its events as they arrive. Returns exit code, stdout, stderr."""
    quiet = (
        {"creationflags": subprocess.CREATE_NO_WINDOW}
        if os.name == "nt"
        else {"start_new_session": True}
    )
    p = subprocess.Popen(
        cmd,
        cwd=cwd,
        stdin=subprocess.PIPE if body is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf8",
        errors="replace",
        **quiet,
    )
    live.pid = p.pid
    errors, late = [], []

    def drain():
        errors.append(p.stderr.read())

    def send():
        try:
            p.stdin.write(body)
            p.stdin.close()
        except OSError:
            pass

    def expire():
        late.append(True)
        _stop(p)

    reader = threading.Thread(target=drain, daemon=True)
    reader.start()
    if body is not None:
        threading.Thread(target=send, daemon=True).start()
    timer = threading.Timer(timeout, expire)
    timer.daemon = True
    timer.start()
    out = []
    live.write(stream, True)
    try:
        for line in p.stdout:
            out.append(line)
            stream.feed(line)
            live.write(stream)
        p.wait()
    finally:
        timer.cancel()
    reader.join(10)
    for pipe in (p.stdout, p.stderr):
        pipe.close()
    stream.whole("".join(out))
    live.write(stream, True)
    if late:
        raise subprocess.TimeoutExpired(cmd[:1], timeout, output="".join(out))
    return p.returncode, "".join(out), "".join(errors)


WORDS = (
    "permission",
    "usage limit",
    "quota",
    "rate limit",
    "authentication",
    "unknown flag",
    "unknown option",
    "unexpected argument",
    "unsupported",
    "sandbox",
    "not available",
    "not found",
    "invalid model",
    "invalid setting",
    "timeout",
    "login",
)


def diagnose(info, stream, err, result_error=""):
    """Record why a run stopped, and keep whatever it had written so far."""
    blob = (err + " " + str(result_error)).lower()
    for word in WORDS:
        if word in blob:
            info["diagnostic"] = word
            break
    tail = " ".join(err.split())[-400:]
    tail = tail.replace(str(HOME), "~").replace(HOME.as_posix(), "~")
    if tail:
        info["stderr"] = tail
    if stream.text.strip():
        info["partial"] = stream.text[-6000:]


def request(root, r, info):
    """A text-only turn, streamed live where the harness allows it."""
    key = r["provider"]
    start = prefix(key)
    if uses_argv(key) and len(r["packet"]) > ARGV_LIMIT:
        raise ValueError("Too long for this harness as a text question. Send it as a file task.")
    with tempfile.TemporaryDirectory(prefix="advisor-") as tmp:
        check_plan(key, start, tmp)
        cmd, body = text_cmd(key, start, r["instruction"], r["packet"], r["model"])
        stream, live = Stream(key, model=r["model"]), Live(root, r["id"])
        info.update(
            provider=key,
            cli=REG[key]["cli"],
            requested=r["model"],
            packet_sha256=hashlib.sha256(r["packet"].encode()).hexdigest(),
            started=int(time.time()),
            dispatched=int(time.time()),
        )
        try:
            code, _, err = run(cmd, body, tmp, 1200, stream, live)
        except subprocess.TimeoutExpired:
            diagnose(info, stream, "timeout")
            raise
        info.update(exit_code=code, finished=int(time.time()), tools=stream.trail())
        failure = stream.final.get("error", "") if isinstance(stream.final, dict) else ""
        if code or not stream.final:
            diagnose(info, stream, err, failure)
            raise ValueError("Provider unavailable")
        try:
            answer, reported, flags = stream.finish()
        except ValueError:
            diagnose(info, stream, err)
            raise
        info["reported"] = reported or None
        if stream.usage:
            info["usage"] = stream.usage
        if flags:
            info["flags"] = flags
        return answer
