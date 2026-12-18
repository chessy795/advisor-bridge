"""Command-line control plane. All interactive prompts stay off MCP stdout."""

import argparse
import json
import os
import sys
import webbrowser

from . import __version__, bridge, council, installer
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
    p.add_argument("--provider", choices=["both", *bridge.PROVIDERS], default="both")
    p.add_argument("--title", default="Independent answers")
    p = sub.add_parser("launch", help="Inspect, approve and dispatch one or two exact preview IDs")
    p.add_argument("ids", nargs="+")
    p = sub.add_parser("status", help="Collect one or two results, or list recent turns")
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
    if a.cmd == "config":
        if not RUNTIME.exists():
            pack(RUNTIME)
        return dump({"mcpServers": {installer.KEY: installer.config()}})
    if a.cmd == "doctor":
        print("Advisor Bridge", __version__, "| Python", sys.version.split()[0])
        print("Local storage:", ROOT)
        for k in bridge.PROVIDERS:
            try:
                path = bridge.cli.executable(k)
            except ValueError:
                path = "not detected"
            print(k, bridge.cli.MODELS[k], path)
        print("No provider calls or sign-in checks were made.")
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
        dump(bridge.preview(a.provider, a.title, a.text))
    if a.cmd == "status":
        dump(bridge.wait(a.ids, a.wait) if a.ids else bridge.view())
    if a.cmd == "council":
        dump(council.run(bridge, **json.load(sys.stdin)))
    if a.cmd == "launch":
        if not sys.stdin.isatty():
            raise ValueError("Interactive terminal confirmation required.")
        if not 1 <= len(a.ids) <= 2:
            raise ValueError("Choose one or two IDs.")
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
