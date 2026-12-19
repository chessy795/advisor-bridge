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

To hand a task to another agent with a brief and files:

```sh
advisor-bridge handoff "Fix the race in cache.py" --to claude:opus,agy --brief notes.md --edit cache.py --read README.md
advisor-bridge launch ID_ONE ID_TWO
advisor-bridge harnesses
```

The named files are copied. The originals are never changed. `harnesses` lists each harness, its models and the clearance policy.

Use the actual IDs from the preview. The terminal shows the material before requiring `SEND`. File tasks send approved text snapshots to the worker workspace. The inbox contains local history, including results from other registered hosts.

To let a **trusted** host initiate requests, opt in:

```sh
advisor-bridge install --host codex --allow-launch
```

In this mode the server relies on the client for permission. The `authorized` field is an assertion by the caller. A client capable of making tool calls could set it itself. Keep host confirmation enabled. Reinstall without the flag to restore preview-only mode.

Each external worker needs its own signed-in CLI. Run `claude auth status --json` or `agy usage --json` locally and inspect the result privately. The bridge checks recognized account output, rejects known API-key overrides, and never substitutes providers. It uses CLI defaults unless you set `ADVISOR_CLAUDE_MODEL` or `ADVISOR_AGY_MODEL` in the host environment, or name a model for one turn. Defaults can change across sessions. Pin model IDs for reproducible comparisons. Unknown CLI versions, restricted accounts, different output formats and missing tools can stop a job. A provider may omit its reported model. Verify your plan and usage independently.

## The comparison loop

Ask the host to use the **advisor-comparison** MCP prompt or give it the [short operating guide](../advisor_bridge/guide.md). The host is the third solver. It controls when to collect results and advance. No always-on scheduler runs.

| Tool | Purpose |
| --- | --- |
| `advisor_council` | Begin, resume and decide a comparison |
| `advisor_prepare` | Preview a question, study task or follow-up |
| `advisor_delegate` | Preview isolated edits on named text snapshots |
| `advisor_handoff` | Preview or start a hand-off: task, brief and files, to one or more targets |
| `advisor_harnesses` | List harnesses, models, limits and the clearance policy |
| `advisor_launch` | Dispatch up to six approved turns. `retry` relaunches a stopped turn |
| `advisor_wait` | Collect replies and receipts, waiting up to 50 seconds per call, with progress counts |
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

## Hand-off

`advisor_handoff` takes `to`, `task` and optionally `brief`, `files`, `title`, `model` and `authorized`.

- `to` is one target or several separated by commas: a harness (`claude`, `agy`, `codex`, `pi`), `harness:model`, `both`, `all`, or a model from your own list in the settings.
- `brief` is the handover in plain text. A short brief joins the task. A long one travels as a read-only `brief.md` that the worker reads first.
- `files` are text snapshots, each `{"name","text","editable"}`.
- Without `authorized`, or on a preview-only host, the call returns preview IDs and sends nothing. An identical hand-off is never sent twice.

The host assistant writes the brief. The bridge cannot read the host's conversation, so "everything it knows" means what the host puts into the brief and the files. Ask for a complete brief.

A follow-up stays on the model that answered. A turn keeps the model it was previewed with, even if the default changes before launch.

## Commands

`advisor-bridge commands --host claude` writes four command files. Repeat `--host` for `opencode` and `codex`. `--dry-run` lists the paths. `--remove` deletes them again. A file the bridge did not write is never overwritten or removed.

| Command | Arguments | What the host does |
|:--|:--|:--|
| `/handoff` | target, then what to hand off | Writes the brief, picks the files and calls `advisor_handoff` |
| `/parallel` | the task, if not the current one | Starts a `parallel` case, solves it too, then compares |
| `/opinion` | who to ask, then what to look at | Freezes its answer and starts an `opinion` case with that reviewer |
| `/inbox` | a run title or ID | Calls `advisor_view` and reports what is running and what came back |

Where the files go and what a command approves:

| Host | Files | Approval |
|:--|:--|:--|
| Claude Code | `~/.claude/skills/NAME/SKILL.md`, marked `disable-model-invocation` | A typed command with a named target approves that one launch |
| OpenCode | `~/.config/opencode/commands/NAME.md` | Preview first, then your yes |
| Codex | `~/.codex/skills/NAME/SKILL.md`, invoked as `$NAME` | Preview first, unless your own message names the target |
| MCP prompts, any host | none, the server offers them | Preview first, then your yes |

The approval never extends to another target, a retry or a review round. On a preview-only server a command returns preview IDs and the terminal `launch` line. These commands are host instructions: how well a host follows them depends on the host's model.

## Settings

Optional. Create `settings.json` in the state directory (`~/.advisor-bridge` by default). Only you edit it. No tool can change it.

```json
{
  "clearance": "open",
  "harnesses": {"codex": true, "pi": true},
  "models": {"claude": ["opus", "sonnet", "haiku"], "agy": ["your-model-id"]},
  "pi_provider": "your-signed-in-pi-provider"
}
```

- `harnesses` turns the experimental Codex and Pi adapters on. Codex must be signed in with ChatGPT. Pi must have an OAuth sign-in for `pi_provider` (or `ADVISOR_PI_PROVIDER`). API-key routes are refused.
- `models` lists names you want to write loosely, such as "opus" for `claude:opus`. Any other well-formed model ID after `harness:` is passed to that CLI as written. `ADVISOR_CODEX_MODEL` and `ADVISOR_PI_MODEL` set defaults like the other two.
- `clearance` is explained next.

## Clearance

Outgoing text is checked on your machine before a preview is stored.

- Something shaped like a credential is always refused: a key prefix, a private key block, or `password: value`. The word "token" alone is fine.
- Under `strict` (the default), an email address, a local path, a link or a long number in a task or file is refused. In a hand-off brief those spans are masked instead, and the result says so.
- Under `open`, those softer shapes are sent as written and listed as notes in the preview, and size limits are three times larger.
- A returned reply is never discarded. It is stored with flags such as `link` or `unexpected-model`. Before a reply is passed to another provider for review, credential shapes are masked, and under `strict` the softer shapes are masked too.

These checks are pattern matches. They miss things. Read the preview.

## Live view

`advisor-bridge inbox` opens a local page. Each run shows one lane per agent with its state, steps, streamed text, time, tokens, changed files and receipt. While a job runs, the worker rewrites a small `live.js` beside the page and the page reloads it. Tool arguments and hidden reasoning are not recorded. A stopped run shows the reason and its partial text.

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
