# Contributing

The most useful contribution is a small problem where independent attempts disagree, plus a check that can settle it.

1. Explain the decision and what would count as success.
2. Supply a synthetic example that can be shared publicly. Exclude provider credentials, real transcripts, local paths, account details and customer data.
3. Add a regression test using the Python standard library. Run `python -m unittest discover -s tests -v` and `python scripts/package.py`.
4. Describe the result and anything you could not verify.

Reports from real runs are welcome too, above all for the experimental Codex and Pi adapters: the CLI version, whether the lane streamed, and the receipt's `diagnostic` if it stopped. Leave out prompts and replies.

Use Python 3.12 or newer. Format Python with Ruff. The runtime uses only the standard library. The optional visual smoke check needs Playwright and a local browser.

For integrations, preserve explicit launch approval, idempotent job IDs, unchanged user settings and the ability to stop without a fallback charge. Keep fixtures offline. If you update the interactive demo, keep `docs/index.html` and `advisor_bridge/demo.html` identical.

See [Security](SECURITY.md) for sensitive reports.
