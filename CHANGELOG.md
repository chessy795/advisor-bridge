# Releases

## 0.2.0 (on main, not yet tagged)

- **Hand-off.** `advisor_handoff` and `advisor-bridge handoff` give another agent the task, a brief and file copies in one call.
- **Commands.** `/handoff`, `/parallel`, `/opinion` and `/inbox` as MCP prompts, and as short command files written by `advisor-bridge commands --host claude` (also `opencode`, `codex`). Only the Claude Code files, which that host lets nobody but the person start, carry an approval. Everything else previews first.
- **Model choice.** Name a model per turn as `harness:model` or with `model`. A turn keeps the model it was previewed with.
- **Live view.** New side-by-side page with one lane per agent: steps, streamed text, time, tokens, diffs and receipts. Light and dark.
- **More harnesses.** Experimental Codex and Pi adapters, off until enabled in `settings.json`.
- **Replies are kept.** A reply with a link, an address or another model's name is stored and flagged instead of discarded. A stopped run records why and keeps its partial text. `retry` relaunches it after a fresh approval.
- **Clearance.** Fewer false alarms: the word "token" or an `@decorator` no longer blocks a prompt. `strict` stays the default. `open` is a setting only the person can change.
- CI runs one job per system instead of six.
- Up to six turns per launch. `advisor_wait` waits up to 50 seconds and reports progress.
- Not yet checked against live providers in this version: streamed text from Claude Code, and the Codex and Pi adapters. They were tested with stand-in CLIs.

## 0.1.0

First public release.

- Parallel independent work, blind review, revisions and benchmark comparisons.
- A local MCP server, conversation panel, standalone CLI and offline demo.
- Isolated text snapshots, project context, incremental references and receipts.
- Config installers for Codex, Claude Code, Claude Desktop, Antigravity and OpenCode.
- External launches disabled by default for MCP clients.
