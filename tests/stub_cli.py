"""Stand-in for an agent CLI. Prints the event lines of one harness family. Tests only."""

import json
import os
import sys
import time
from pathlib import Path

family = sys.argv[1]
asked = next((sys.argv[i + 1] for i, a in enumerate(sys.argv[:-1]) if a == "--model"), None)
if "--print" not in sys.argv or family == "pi":
    sys.stdin.read()
delay = float(os.environ.get("STUB_DELAY", "0"))
fail = family in os.environ.get("STUB_FAIL", "").split(",")
odd = family in os.environ.get("STUB_ODD", "").split(",")
target = Path("notes.md") if Path("notes.md").is_file() else None
opening = "I read the brief and the notes. The token budget is fine."
closing = "Added one line to notes.md.\n\n## Check\n- No other file changed.\n" + (
    "See https://example.org/guide and write to team@example.org." if odd else "Nothing is open."
)


def out(obj):
    print(json.dumps(obj), flush=True)
    time.sleep(delay)


def edit():
    if target:
        target.write_text(target.read_text("utf8") + f"- checked by {family}\n", "utf8")


def delta(text):
    return {"type": "content_block_delta", "delta": {"type": "text_delta", "text": text}}


if os.environ.get("STUB_HANG"):
    out({"type": "system"})
    time.sleep(60)
elif family == "claude":
    block = {"type": "content_block_start", "content_block": {"type": "text"}}
    out({"type": "stream_event", "event": block})
    out({"type": "stream_event", "event": delta(opening)})
    hidden = {"type": "thinking", "thinking": "hidden reasoning"}
    read = {"type": "tool_use", "name": "Read", "input": {"file_path": "notes.md"}}
    out({"type": "assistant", "message": {"content": [hidden, read]}})
    if fail:
        sys.stderr.write("Error: usage limit reached for this plan\n")
        sys.exit(1)
    edit()
    change = {"type": "tool_use", "name": "Edit", "input": {"file_path": "notes.md"}}
    out({"type": "assistant", "message": {"content": [change]}})
    out({"type": "stream_event", "event": block})
    out({"type": "stream_event", "event": delta(closing)})
    used = {asked or "claude-default": {}, **({"some-other-model": {}} if odd else {})}
    usage = {"input_tokens": 4, "output_tokens": 380}
    out(
        {
            "type": "result",
            "subtype": "success",
            "result": closing,
            "usage": usage,
            "modelUsage": used,
        }
    )
elif family == "agy":
    if "stream-json" not in sys.argv:
        # A text-only question prints one indented JSON document.
        print(json.dumps({"status": "SUCCESS", "response": closing}, indent=2))
        sys.exit(0)
    for i, name in enumerate(["read_file", "edit_file"]):
        if fail and i == 1:
            sys.stderr.write("quota exhausted\n")
            sys.exit(2)
        if name == "edit_file":
            edit()
        tool = {"name": name, "parameters": {"path": "notes.md"}}
        out({"step_update": {"step_index": i, "tool_info": tool}})
        out({"step_update": {"step_index": i, "tool_info": tool}})
    usage = {"input_tokens": 3500, "output_tokens": 90, "total_tokens": 3590}
    out({"event": "result", "result": {"status": "SUCCESS", "response": closing, "usage": usage}})
elif family == "codex":
    out({"type": "thread.started", "thread_id": "t1"})
    out({"type": "item.completed", "item": {"type": "agent_message", "text": opening}})
    out({"type": "item.started", "item": {"type": "command_execution", "command": "cat notes.md"}})
    edit()
    changes = [{"path": "notes.md", "kind": "update"}]
    out({"type": "item.completed", "item": {"type": "file_change", "changes": changes}})
    out({"type": "item.completed", "item": {"type": "agent_message", "text": closing}})
    out({"type": "turn.completed", "usage": {"input_tokens": 900, "output_tokens": 70}})
else:
    out({"type": "message_update", "assistantMessageEvent": {"type": "text_start"}})
    out(
        {
            "type": "message_update",
            "assistantMessageEvent": {"type": "text_delta", "delta": opening},
        }
    )
    out({"type": "tool_execution_start", "toolName": "read", "args": {"path": "notes.md"}})
    edit()
    out({"type": "tool_execution_start", "toolName": "edit", "args": {"path": "notes.md"}})
    out({"type": "message_update", "assistantMessageEvent": {"type": "text_start"}})
    out(
        {
            "type": "message_update",
            "assistantMessageEvent": {"type": "text_delta", "delta": closing},
        }
    )
    message = {
        "role": "assistant",
        "model": asked or "pi-default",
        "content": [{"type": "text", "text": closing}],
        "usage": {"input": 300, "output": 50, "totalTokens": 350},
    }
    out({"type": "message_end", "message": message})
    out({"type": "agent_end"})
