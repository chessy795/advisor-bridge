"""Command-line control plane. All interactive prompts stay off MCP stdout."""

import argparse
import json
import os
import sys
import webbrowser
from pathlib import Path

from . import __version__, bridge, commands, council, installer
from .paths import ASSETS, ROOT, RUNTIME, pack


def dump(x):
    print(json.dumps(x, indent=2, ensure_ascii=False))


def parser():
    a = argparse.ArgumentParser(
        prog="advisor-bridge", description="Independent answers to the same prompt."
    )
    a.add_argument("--version", action="version", version=__version__)
    sub = a.add_subparsers(dest="cmd", required=True)
    for cmd in ("install", "uninstall"):
        p = sub.add_parser(cmd, help="Update only the selected MCP registrations")
        p.add_argument(
            "--host",
            choices=installer.HOSTS,
            action="append",
            help="Repeat to choose hosts. Default: detect existing configs.",
        )
        p.add_argument("--dry-run", action="store_true")
        if cmd == "install":
            p.add_argument(
                "--allow-launch",
                action="store_true",
                help="Trust selected MCP hosts to initiate billable calls.",
            )
    sub.add_parser("config", help="Print a manual stdio configuration for the installed runtime")
    sub.add_parser("doctor", help="Check CLI availability locally without signing in")
    p = sub.add_parser("serve", help="Serve MCP on standard input/output")
    p.add_argument("--allow-launch", action="store_true")
    for cmd in ("demo", "inbox"):
        p = sub.add_parser(
            cmd, help="Open the offline comparison" if cmd == "demo" else "View local conversations"
        )
        p.add_argument("--no-open", action="store_true")
    p = sub.add_parser("preview", help="Prepare a task locally")
    p.add_argument("text")
    p.add_argument("--provider", default="both", help="A harness, both, all or harness:model")
    p.add_argument("--model", help="A model of that harness")
    p.add_argument("--title", default="Independent answers")
    p = sub.add_parser("handoff", help="Prepare the same task and brief for another agent or model")
    p.add_argument("task")
    p.add_argument(
        "--to", default="both", help="Targets, comma separated: claude, agy:MODEL, codex"
    )
    p.add_argument("--brief", help="A text file with what you know so far")
    p.add_argument("--read", action="append", default=[], help="A text file it may read. Repeat.")
    p.add_argument("--edit", action="append", default=[], help="A text file it may change. Repeat.")
    p.add_argument("--title")
    sub.add_parser("harnesses", help="List harnesses, models and the clearance policy")
    p = sub.add_parser(
        "commands", help="Write /handoff, /parallel, /opinion and /inbox into a host"
    )
    p.add_argument(
        "--host", choices=("claude", "opencode", "codex"), action="append", required=True
    )
    p.add_argument("--remove", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p = sub.add_parser("launch", help="Inspect, approve and dispatch exact preview IDs")
    p.add_argument("ids", nargs="+")
    p = sub.add_parser("status", help="Collect results by ID, or list recent turns")
    p.add_argument("ids", nargs="*")
    p.add_argument("--wait", type=int, default=0)
    sub.add_parser("council", help="Read one local Council JSON action on stdin")
    p = sub.add_parser("worker", help=argparse.SUPPRESS)
    p.add_argument("key")
    return a


def control(a):
    if a.cmd == "serve":
        bridge.HOST_LAUNCH = a.allow_launch
        return bridge.main()
    bridge.HOST = "Terminal"
    if a.cmd == "worker":
        return bridge.worker(a.key)
    if a.cmd in ("install", "uninstall"):
        return installer.install(
            a.host, getattr(a, "allow_launch", False), a.cmd == "uninstall", a.dry_run
        )
    if a.cmd == "commands":
        word = "Would touch" if a.dry_run else "Removed" if a.remove else "Wrote"
        for host in dict.fromkeys(a.host):
            for path in commands.write(host, remove=a.remove, dry=a.dry_run):
                print(word, path)
        return None
    if a.cmd == "config":
        if not RUNTIME.exists():
            pack(RUNTIME)
        return dump({"mcpServers": {installer.KEY: installer.config()}})
    if a.cmd == "doctor":
        print("Advisor Bridge", __version__, "| Python", sys.version.split()[0])
        print("Local storage:", ROOT)
        for row in bridge.hx.describe():
            try:
                path = " ".join(bridge.hx.prefix(row["provider"]))
            except ValueError:
                path = "not detected"
            state = "on" if row["enabled"] else "off (experimental, enable in settings.json)"
            print(row["provider"], row["model"], state, path)
        print("Clearance:", bridge.cl.policy(), "| Settings:", bridge.cl.file())
        print("No provider calls or sign-in checks were made.")
    if a.cmd == "harnesses":
        dump(bridge.harnesses())
    if a.cmd in ("demo", "inbox"):
        ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
        if a.cmd == "demo":
            path = ROOT / "demo.html"
            path.write_bytes((ASSETS / "demo.html").read_bytes())
        else:
            bridge.inbox()
            path = ROOT / "Conversations.html"
        print(path)
        if not a.no_open:
            webbrowser.open(path.as_uri())
    if a.cmd == "preview":
        dump(bridge.preview(a.provider, a.title, a.text, model=a.model))
    if a.cmd == "handoff":
        # Copies of the named files are sent. The originals are never changed.
        files = [
            dict(name=Path(name).name, text=Path(name).read_text("utf8"), editable=name in a.edit)
            for name in dict.fromkeys(a.read + a.edit)
        ]
        brief = Path(a.brief).read_text("utf8") if a.brief else None
        out = bridge.handoff(a.to, a.task, brief=brief, files=files or None, title=a.title)
        dump(dict(targets=out["targets"], files=out["files"], notes=list(bridge.cl.NOTES)))
        print("Nothing was sent. To send: advisor-bridge launch", *(t["id"] for t in out["turns"]))
    if a.cmd == "status":
        dump(bridge.wait(a.ids, a.wait) if a.ids else bridge.view())
    if a.cmd == "council":
        dump(council.run(bridge, **json.load(sys.stdin)))
    if a.cmd == "launch":
        if not sys.stdin.isatty():
            raise ValueError("Interactive terminal confirmation required.")
        if not 1 <= len(a.ids) <= bridge.BATCH:
            raise ValueError(f"Choose one to {bridge.BATCH} IDs.")
        for key in a.ids:
            r = bridge.one_turn(key)
            if r["state"] != "preview":
                raise ValueError("Not a pending preview")
            with bridge.connect() as c:
                refs = bridge.validate_refs(c, r)
            dump(
                {
                    "id": key,
                    "model": r["model"],
                    "prompt": r["packet"],
                    "available_references": refs[0] if refs else {},
                }
            )
        if (
            input(
                "Sharing the displayed material may use your subscription. Type SEND to continue: "
            )
            != "SEND"
        ):
            print("No dispatch.")
            return
        dump(bridge.launch(a.ids, True))


def main():
    if os.name != "nt":
        os.umask(0o077)
    try:
        control(parser().parse_args())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Advisor Bridge: {exc}", file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
