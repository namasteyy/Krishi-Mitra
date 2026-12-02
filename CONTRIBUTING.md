# Contributing

Thanks for helping farmers get better information.

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
make install
pre-commit install   # optional: lint and format on every commit
make check           # lint + tests: must pass before opening a PR
```

## Guidelines

- **Keep layers clean.** Routes in `krishi/api` stay thin. Domain data in `krishi/knowledge` makes no network calls.
  See [docs/architecture.md](docs/architecture.md).
- **Never return guessed facts from a tool.** Return `{"ok": False, "error": ...}` and let the agent say so.
- **Test with mocks, not live APIs.** Every tool and provider has a test with the network mocked.
- **Cite sources for data changes.** MSP, schemes and helpline numbers need an official link in the PR.
- **Translations** in `krishi/speech/phrases.py` should be reviewed by a native speaker.
- **Never log full phone numbers or keys.** Use `telephony.call.mask()`.

## Commit messages

Use the imperative mood and explain why: `Fall back to state mandis when the district has no data`.
