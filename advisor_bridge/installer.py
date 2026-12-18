"""Transactional, user-level MCP registration. Never overwrite another server."""

import json
import os
import sys
import tempfile
import tomllib
from pathlib import Path

from . import json_config
from .paths import ROOT, RUNTIME, pack

KEY = "advisor_bridge"
HOSTS = ("codex", "claude", "desktop", "agy", "opencode")


def paths(home):
    app = Path(os.environ.get("APPDATA", home / "AppData/Roaming"))
    if sys.platform == "darwin":
        app = home / "Library/Application Support"
    if sys.platform.startswith("linux"):
        app = home / ".config"
    desktop = app / "Claude/claude_desktop_config.json"
    if os.name == "nt":
        # Prefer the user's existing config for the packaged Desktop app.
        local = Path(os.environ.get("LOCALAPPDATA", home / "AppData/Local"))
        if not desktop.exists():
            matches = list((local / "Claude-Data").glob("*/claude_desktop_config.json"))
            if len(matches) == 1:
                desktop = matches[0]
    agy = home / ".gemini/config/mcp_config.json"
    oc = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config")) / "opencode"
    return dict(
        codex=Path(os.environ.get("CODEX_HOME", home / ".codex")) / "config.toml",
        claude=home / ".claude.json",
        desktop=desktop,
        agy=agy,
        opencode=oc / ("opencode.jsonc" if (oc / "opencode.jsonc").exists() else "opencode.json"),
    )


def interpreter():
    return str(Path(getattr(sys, "_base_executable", sys.executable)).absolute())


def config(allow=False):
    args = ["-I", "-X", "utf8", str(RUNTIME), "serve"]
    if allow:
        args.append("--allow-launch")
    return dict(command=interpreter(), args=args)


def has_our_path(node):
    if not isinstance(node, dict):
        return False
    command = node.get("command")
    args = command if isinstance(command, list) else node.get("args", [])
    return isinstance(args, list) and str(RUNTIME) in args


def changed(host, original, remove=False, allow=False):
    entry = config(allow)
    if host == "codex":
        parsed = tomllib.loads(original)
        existing = parsed.get("mcp_servers", {}).get(KEY)
        marker = "# advisor-bridge:begin"
        end = "# advisor-bridge:end"
        if existing is not None:
            if (
                not has_our_path(existing)
                or original.count(marker) != 1
                or original.count(end) != 1
            ):
                raise ValueError("existing Codex registration belongs to another install")
            a = original.index(marker)
            b = original.index(end) + len(end)
            section = original[a:b]
            block = tomllib.loads(section)
            if block != {"mcp_servers": {KEY: existing}} or set(existing) != {"command", "args"}:
                raise ValueError("customized Codex entry, leaving it untouched")
            original = original[:a] + original[b:].removeprefix("\n")
        elif remove:
            return original
        if not remove:
            if original and not original.endswith("\n"):
                original += "\n"
            original += (
                marker
                + "\n[mcp_servers."
                + KEY
                + "]\ncommand = "
                + json.dumps(entry["command"])
                + "\nargs = "
                + json.dumps(entry["args"])
                + "\n"
                + end
                + "\n"
            )
        check = tomllib.loads(original)
        if not remove and check["mcp_servers"][KEY] != entry:
            raise ValueError("Codex validation failed")
        return original

    doc = json_config.parse(original or "{}")
    path = ["mcp" if host == "opencode" else "mcpServers"]
    if not isinstance(doc, dict):
        raise ValueError("expected a JSON object")
    if host == "opencode":
        node = doc.setdefault("mcp", {})
        if isinstance(node, dict) and "servers" in node:
            node = node["servers"]
            path.append("servers")
        entry = {"type": "local", "command": [entry["command"], *entry["args"]]}
    else:
        node = doc.setdefault("mcpServers", {})
        if host == "claude":
            entry.update(type="stdio")
    if not isinstance(node, dict):
        raise ValueError("unexpected MCP settings")
    if KEY in node and (not has_our_path(node[KEY]) or set(node[KEY]) != set(entry)):
        raise ValueError("existing server entry is not managed by this installer")
    if remove and KEY not in node:
        return original
    return json_config.update(original, path + [KEY], entry, remove)


def replace(path, before, after):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("wb", dir=path.parent, delete=False) as f:
        f.write(after)
    tmp = Path(f.name)
    try:
        if path.is_symlink() or (path.read_bytes() if path.exists() else None) != before:
            raise ValueError("file changed during setup")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def install(hosts, allow=False, remove=False, dry=False):
    known = paths(Path.home())
    if not hosts:
        hosts = [k for k, p in known.items() if p.is_file()]
        if not hosts and not remove:
            hosts = ["codex"]
    pending = []
    for host in dict.fromkeys(hosts):
        path = known[host]
        if path.is_symlink():
            raise ValueError(f'{host}: symlinked settings. Use "config" for manual setup.')
        before = path.read_bytes() if path.exists() else None
        try:
            updated = changed(host, (before or b"").decode("utf-8-sig"), remove, allow).encode(
                "utf8"
            )
        except (ValueError, TypeError, AttributeError) as err:
            raise ValueError(
                f'{host}: cannot safely update {path} ({err}). Choose --host explicitly or use "config".'
            ) from None
        if (before or b"") != updated:
            pending.append((path, before, updated))
        print(f"{host}: {path}")
    if dry:
        return
    if not remove:
        ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
        pack(RUNTIME)
    done = []
    try:
        for item in pending:
            replace(*item)
            done.append(item)
    except Exception:
        for path, old, new in reversed(done):
            if path.read_bytes() == new:
                if old is None:
                    path.unlink()
                else:
                    replace(path, new, old)
        raise
    print(f"Updated {len(done)} host configuration(s).")
    if remove:
        print("Local history and the standalone executable were retained.")
    else:
        print(
            "Host launches enabled."
            if allow
            else "Preview only. Approve launches in your terminal."
        )
        print(
            'Restart the selected client(s). Try asking: "Use Advisor Bridge to preview two independent solutions."'
        )
        print(f'Standalone CLI: "{interpreter()}" "{RUNTIME}"')
