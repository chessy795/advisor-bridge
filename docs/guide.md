# Using Advisor Bridge

## Setup

Use Python 3.12+ and the [standalone download](https://github.com/chessy795/advisor-bridge/releases/latest/download/advisor-bridge.pyz), or run `uv tool install git+https://github.com/chessy795/advisor-bridge@v0.1.0` for a persistent `advisor-bridge` command. For the download, replace `advisor-bridge` in these examples with `python advisor-bridge.pyz`. From a checkout use `python -m advisor_bridge`.

```sh
advisor-bridge demo
advisor-bridge doctor
advisor-bridge install --dry-run
advisor-bridge install --host codex --host claude
```

The installer writes a copy of the application to `~/.advisor-bridge/bin/` and registers its absolute interpreter and archive paths. Keep that Python installation available. Run install again if you move it. Restart the host after changes. To use a different state directory, set `ADVISOR_BRIDGE_HOME` to the same absolute directory in the installer, host and terminal environments.

| Host flag | Registration target |
| --- | --- |
| `codex` | `~/.codex/config.toml` or `$CODEX_HOME/config.toml` |
| `claude` | Claude Code user scope in `~/.claude.json` |
| `desktop` | Claude Desktop user config in the platform app data folder |
| `agy` | `~/.gemini/config/mcp_config.json` |
| `opencode` | `~/.config/opencode/opencode.json[c]` (supports nested servers) |

For another MCP client, run `advisor-bridge config` and insert the printed stdio entry. The client must support local processes. If registration finds a collision, use another host or merge manually. If a host is open while installing it may overwrite edits to its own settings. Close that host and repeat.

## Approval

The default server lets hosts prepare, view and compare. It blocks dispatch from the host. From a terminal:

```sh
advisor-bridge preview "Compare a FIFO queue and a priority queue for a print server."
advisor-bridge launch ID_ONE ID_TWO
advisor-bridge status ID_ONE ID_TWO --wait 15
advisor-bridge inbox
```

Use the actual IDs from the preview. The terminal shows the material before requiring `SEND`. File tasks send approved text snapshots to the worker workspace. The inbox contains local history, including results from other registered hosts.

To let a **trusted** host initiate requests, opt in:

```sh
advisor-bridge install --host codex --allow-launch
```

In this mode the server relies on the client for permission. The `authorized` field is an assertion by the caller. A client capable of making tool calls could set it itself. Keep host confirmation enabled. Reinstall without the flag to restore preview-only mode.

Each external worker needs its own signed-in CLI. Run `claude auth status --json` or `agy usage --json` locally and inspect the result privately. The bridge checks recognized account output, rejects known API-key overrides, and never substitutes providers. It uses CLI defaults unless you set `ADVISOR_CLAUDE_MODEL` or `ADVISOR_AGY_MODEL` in the host environment. Defaults can change across sessions. Pin model IDs for reproducible comparisons. Unknown CLI versions, restricted accounts, different output formats and missing tools can stop a job. A provider may omit its reported model. Verify your plan and usage independently.

## The comparison loop

Ask the host to use the **advisor-comparison** MCP prompt or give it the [short operating guide](../advisor_bridge/guide.md). The host is the third solver. It controls when to collect results and advance. No always-on scheduler runs.

| Tool | Purpose |
| --- | --- |
| `advisor_council` | Begin, resume and decide a comparison |
| `advisor_prepare` | Preview a question, study task or follow-up |
| `advisor_delegate` | Preview isolated edits on named text snapshots |
| `advisor_launch` | Dispatch one approved turn per provider |
| `advisor_wait` | Collect replies and receipts, waiting up to 20 seconds per call |
| `advisor_artifacts` | Check file hashes and show proposed edits |
| `advisor_view` | Browse recent messages and offline snapshots |
| `advisor_context` | Manage small project-scoped reference records |

For a local parallel preview, pass the following to `advisor_council` or pipe it into `advisor-bridge council`:

```json
{
  "action": "begin",
  "mode": "parallel",
  "project": "ticket-demo",
  "prompt": "How should the final seat be reserved?",
  "background": "Two servers may receive concurrent requests. A client can retry after losing the response.",
  "criteria": "Never oversell. Give the winner the original confirmation on retry."
}
```

Pass the returned turn IDs to the authorized launcher. The host keeps solving and calls `submit` with the case ID and its own `entry`. The board can show each result to the user immediately. The host's comparison response withholds answers until submission. A host with local history access can still read them. This is workflow discipline, not cryptographic blinding.

For `opinion`, `solo`, `discovery`, `council` and `tournament`, supply `entry` and `criteria` at the start. Use `status` by case ID. Use `advance` with the current phase when all participants in the pass are done. At host-review and host-revision, include the host's independent entry. Each review or revision is a new, separately approved external assignment. One approval to share a prompt does not grant permission to relay replies. Author labels may be recognizable from content. Keep the original proposals eligible to win.

Record the decision with `finish`, `winner`, `evidence` and `decision`. A tournament requires `scores` covering each candidate. The host supplies measurements. Use `hold` if the evidence is insufficient. Use `list` to resume and `stats` for recorded outcomes. Starting an identical case resumes it. Use a fresh `edition` only for an intentional new trial.

## Context and files

A project is a short lowercase key. Use `advisor_context` with `action: sync` to save concise records such as:

```json
{"action":"sync","project":"ticket-demo","records":[
  {"key":"project.goal","text":"Test concurrent requests across two servers.","neutral":true},
  {"key":"materials.schema","text":"An order has a request ID and seat ID.","neutral":true}
]}
```

Keys start with `preferences.`, `project.`, `skills.`, `materials.` or `history.`. Only mark genuinely answer-free, shared inputs as neutral. Use `blind: true` to exclude private notes, history and non-neutral records. Parallel defaults to common shared context. Other Council modes use blind context. Check `requests` for missing entries and only add permitted material. Context is staged as reference files. Changes are tracked with hashes. Fresh workers can consult unchanged records if needed.

For a worker task supply `files` as an array of `{"name":"sample.json","text":"{}","editable":true}`. Each worker gets a separate directory. The bridge checks the declared file set and rejects changes to read-only inputs. Review diffs and independently test the proposed changes. Never execute model-produced code just because a worker recommends it.

## Removal

```sh
advisor-bridge uninstall
```

This removes registrations created by this installer in detected configs. Use the same host and home options you used at installation. It retains your private history and runtime. After confirming no workers are running, remove the dedicated application directory yourself if you no longer need the files.
