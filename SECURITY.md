# Security and privacy

Use a private GitHub security report if available. Otherwise open a minimal issue asking for a private reporting channel. Do not post credentials, private prompts, participant records, raw provider logs or the contents of your local data directory.

## Trust boundaries

- The server uses local stdio. It has no account system or per-host access control. A connected host can read shared history and modify context. Use a separate OS user or distinct `ADVISOR_BRIDGE_HOME` per trust boundary.
- External model requests can consume subscriptions or incur charges. The bridge uses provider CLIs and checks recognized account metadata. It cannot guarantee billing, quotas, server-side routing or retention. Provider configuration, extensions and account history are outside its control.
- By default, host-initiated launches are disabled. With `--allow-launch` the host is trusted to enforce user permission. Keep tool approvals on. A preview ID detects changed inputs. It is not a password or proof of consent.
- Anyone who can execute local commands as your user already has access to local files and CLI sessions. Protect your local account. Keep private state out of shared folders and source control.
- Text checks run locally and catch common patterns only. Credential shapes are always refused. Under the default `strict` clearance, addresses, local paths, links and long numbers are refused in tasks and files and masked in hand-off briefs. Setting `"clearance": "open"` in your own `settings.json` sends them as written and lists them in the preview. No tool can change that file. The checks cannot recognize all sensitive data. Review prompts, briefs, file snapshots and available context before sending. AGY receives its prompt as a command-line argument, which can be visible in process listings. Claude, Codex and Pi receive stdin.
- A command file for Claude Code tells the host that a command you typed with a named target approves that one launch. That holds only while Claude Code keeps `disable-model-invocation` skills user-only. It never opens a preview-only server. MCP prompts, OpenCode commands and Codex skills carry no approval: a model, a plugin or an agent can start those.
- A hand-off brief is written by the host assistant and can carry more than you expect. Read it in the preview.
- Replies are stored even when they contain links, addresses or credential-like text. They are flagged, not removed. Treat a flagged reply with extra care.
- Codex and Pi support is experimental and off by default. The Codex worker edits through its own sandboxed shell, limited to the job directory by Codex, not by the bridge. The event parsers for both were tested against stand-ins, not every CLI release.
- While a job runs, its visible text and tool names are written to the local database and to `live.js` in the state directory.
- File workers use temporary or job-specific working directories, restricted tool options and post-run validation. These controls depend on the vendor CLI. They do not create a hardened sandbox. Never delegate sensitive or hostile material. Review returned changes in a separate environment before integration.
- Treat all model outputs, tool responses, documents and anonymous peer answers as untrusted. The bridge does not automatically merge or run proposed changes. Peer-review stages can pass one provider's output to another. Check rights and content before approving these steps.
- The local inbox, SQLite database, context, file copies and HTML snapshots may contain sensitive information. They are not encrypted by the bridge. Uninstalling does not erase them or provider-side records.
- Jobs that stop unexpectedly should be investigated before reissuing them. An interrupted client does not prove a provider call was never made.

Use a reviewed release or pinned commit. Do not install or run an untrusted fork against a signed-in account.
