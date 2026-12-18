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

The offline demo needs no login. Live work needs the appropriate signed-in `agy` and/or `claude` CLI available to your host. Use `python3` if that is your interpreter's name.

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

## Why keep the originals?

A reviewer might catch a real bug. It might also talk everyone out of the best idea. Council keeps the originals eligible to win. Freeze the acceptance criteria first, examine the evidence, and reveal the authors after the decision. You can pick an original, a revision, a synthesis or no winner.

- **Different approaches, same inputs.** Each worker gets its own directory with the approved text snapshots. Review the returned diffs before applying anything.
- **Context on demand.** Store project decisions, small reference files and skill excerpts once. Workers can pull relevant items and request missing ones. Blind tasks exclude earlier answers and private notes.
- **A local paper trail.** Inspect conversations, receipts and outcomes across clients. The bridge tracks reported model IDs and usage when available. Local HTML views work without a web server.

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
