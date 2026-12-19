<p align="center">
  <img src="assets/hero.svg" width="100%" alt="Advisor Bridge. One prompt. Three answers. Compare before you commit.">
</p>

<p align="center">
  <a href="https://chessy795.github.io/advisor-bridge/"><strong>Play the 30-second demo</strong></a> ·
  <a href="#quick-start">Install</a> ·
  <a href="docs/guide.md">How it works</a> ·
  <a href="https://github.com/chessy795/advisor-bridge/releases/latest">Downloads</a>
</p>

# Advisor Bridge

**What would the other model have done with the exact same prompt?**

Ask once in your coding assistant. Your assistant works on the problem while Claude Code and Google Antigravity work on separate copies. Compare the answers as they arrive, or hide the names and judge them against a test you chose up front.

Or hand the job over. One call gives another agent the same task, a brief of what your assistant knows so far, and copies of the files. You watch each one work in its own lane.

Advisor Bridge is an open-source [MCP](https://modelcontextprotocol.io/) server. It uses the CLIs on your machine. No extra account with us, no hosted relay, no Python runtime dependencies.

> **Try a blind comparison.** Two people book the last seat at the same time. The winner loses their confirmation and tries again. [Pick one of three fixes, then replay the race.](https://chessy795.github.io/advisor-bridge/) The demo uses handwritten examples, runs in your browser and makes zero model calls.

## Quick start

With [uv](https://docs.astral.sh/uv/) and Git installed, run this once:

```sh
uvx --from git+https://github.com/chessy795/advisor-bridge@v0.1.0 advisor-bridge install
```

Restart your MCP client. Try this:

> Use Advisor Bridge in parallel. Find the smallest fix for a cache where an older request sometimes overwrites a newer result. Give each solver the same problem. Show me each fix and one test that would break it.

**The default install is preview-only.** You can inspect the prompts before spending anything. For dispatch from a trusted client, add `--allow-launch` to the install command. Use `--host codex` to select just one client. [See the exact approval options](docs/guide.md#approval).

The installer detects existing configs for **Codex, Claude Code, Claude Desktop, Antigravity and OpenCode**. With no configs it targets Codex. It prints the paths it changes and stores a standalone copy outside your repo.

<details>
<summary>Prefer a single download, no Git or uv?</summary>

Download [advisor-bridge.pyz](https://github.com/chessy795/advisor-bridge/releases/latest/download/advisor-bridge.pyz). Use Python 3.12 or newer.

```sh
python advisor-bridge.pyz demo
python advisor-bridge.pyz install
python advisor-bridge.pyz doctor
```

The offline demo needs no login. Live work needs the appropriate signed-in `agy` and/or `claude` CLI available to your host. `codex` and `pi` are experimental and off until you [enable them](docs/guide.md#settings). Use `python3` if that is your interpreter's name.

</details>

## Choose how much help you want

| Ask for | What happens | External assignments |
| --- | --- | ---: |
| **Parallel** | Start two workers immediately. Keep solving. See each answer as it lands. | 2 |
| **Second opinion** | Challenge one assumption in an existing solution. | 1 |
| **Discovery** | Give each solver the same measurements and let them find different questions. | 2 |
| **Council** | Independent drafts, anonymous peer review, then one revision each. | 6 |
| **Tournament** | Compare all six original and revised attempts against the same benchmark. | 6 |
| **Solo** | Keep a local baseline. | 0 |

The host assistant provides the third answer. Three attempts can involve fewer than three distinct model families. The counts above are upper bounds on external assignments, not token budgets or provider charges.

## Hand it off

> Hand this to Claude Code on a smaller model and to Antigravity. Give them everything you know. Show me what each one does.

Your assistant calls `advisor_handoff` with three things: the task, a brief (the goal, the state of the work, decisions, constraints, what was tried) and text copies of the files that matter. Each target works on its own copy. Nothing touches your project until you review the returned changes.

- **Pick the harness and the model.** `claude`, `agy`, `claude:opus` or a name from your own model list. Two models on the same harness can run side by side.
- **Watch it happen.** The local page shows one lane per agent: the steps it takes, the text as it is written, the time, the tokens and the diff. It updates by itself without a web server.
- **Nothing is thrown away.** A reply that holds a link or an address is kept and marked. A run that stops shows why, with what it had written so far.
- **From a terminal too.** `advisor-bridge handoff "Fix the race in cache.py" --to claude:opus --brief notes.md --edit cache.py`, then `advisor-bridge launch ID`.

## Four commands

| Command | What it does |
|:--|:--|
| `/handoff claude:opus` | Hand the current task, a brief and the files that matter to that agent or model. |
| `/parallel` | Give the same prompt to the other agents while yours keeps solving, then compare. |
| `/opinion agy` | Ask one other model to challenge the current plan or answer. |
| `/inbox` | Show what is running and what came back. |

```sh
advisor-bridge commands --host claude     # also: opencode, codex
```

That writes the short names. Who may start a command decides what it approves:

- **Claude Code.** The files are marked so that only you can start them. Typing one with a named target is your approval for that one launch to that target.
- **OpenCode and Codex.** A model, a plugin or an agent can start these too, so they prepare a preview and ask first. In Codex, invoke them as `$handoff`.
- **Any host that shows MCP prompts.** The server offers the same four as prompts. They always preview first, because the server cannot tell who started one.

On the default preview-only install no command launches anything. It returns the IDs and you run `advisor-bridge launch ID`.

Hand-off and the commands are new in 0.2.0. That version is on `main` and has no tagged release yet. To try it now, drop `@v0.1.0` from the install command. Live streaming and the Codex and Pi adapters were tested against stand-in CLIs. [Tell us what a real run does.](CONTRIBUTING.md)

## Why keep the originals?

A reviewer might catch a real bug. It might also talk everyone out of the best idea. Council keeps the originals eligible to win. Freeze the acceptance criteria first, examine the evidence, and reveal the authors after the decision. You can pick an original, a revision, a synthesis or no winner.

- **Different approaches, same inputs.** Each worker gets its own directory with the approved text snapshots. Review the returned diffs before applying anything.
- **Context on demand.** Store project decisions, small reference files and skill excerpts once. Workers can pull relevant items and request missing ones. Blind tasks exclude earlier answers and private notes.
- **A local paper trail.** Inspect conversations, receipts and outcomes across clients. The bridge tracks reported model IDs and usage when available. Local HTML views work without a web server and follow running jobs live.

## Before you launch

The bridge stores previews and history locally under `~/.advisor-bridge`. Your host may process inputs in the cloud. Approved work goes to your chosen provider through its CLI and can consume quota or incur charges. A host can also read the local history through MCP. Use trusted clients, share only cleared material and read the [privacy and execution boundaries](SECURITY.md). The bridge does not provide an OS security sandbox.

## Development

```sh
git clone https://github.com/chessy795/advisor-bridge.git
cd advisor-bridge
python -m unittest discover -s tests -v
python -m advisor_bridge demo
```

[Contribute a failure case](CONTRIBUTING.md) · [Protocol and examples](docs/guide.md) · [MIT license](LICENSE)
