# log-watcher

CLI tool that watches log files in real-time, triages errors via LLM (Claude Haiku), and creates deduplicated GitHub issues automatically.

## How it works

1. **Watch** — Tails one or more log files using `watchdog`. New lines are assembled into blocks delimited by timestamp patterns.
2. **Filter** — Blocks containing error patterns (`Exception`, `ERROR`, `FATAL`, `Traceback`, `panic:`) are forwarded to the LLM.
3. **Triage** — Claude Haiku classifies each block: is it a real issue? What severity? What's the error signature?
4. **Deduplicate** — Two layers prevent spam:
   - In-memory: same signature is never sent twice in one session
   - GitHub: on startup, existing `auto-detected` issues are loaded; their signatures are skipped
5. **Create** — New issues are opened on GitHub with full log context. Duplicates get a "occurred again" comment instead.

## Quick Start

```bash
# Install
pip install -e .

# Set up secrets
cp .env.example .env
# Edit .env with your GITHUB_TOKEN and ANTHROPIC_API_KEY

# Configure
cp config.example.yaml config.yaml
# Edit config.yaml — set log file paths, GitHub owner/repo

# Run
log-watcher watch --config config.yaml
```

## CLI

```
log-watcher watch  --config config.yaml   # start watching
log-watcher issues --config config.yaml   # list open auto-detected issues
```

## Config

See `config.example.yaml` for the full schema. Key sections:

- `log_files` — list of files to watch, each with `entry_start` regex patterns and `error_patterns`
- `github` — owner, repo, token (via `${GITHUB_TOKEN}`)
- `anthropic` — api_key (via `${ANTHROPIC_API_KEY}`), model

Environment variables are resolved from `.env` using `${VAR_NAME}` syntax.

## Demo

See [`demo/README_DEMO.md`](demo/README_DEMO.md) — 4 commands to see it working end-to-end.

## Architecture

- **No async** — synchronous, simple threading for file watch + debounce
- **No database** — dedup via in-memory set + open GitHub issues
- **Seek to EOF on startup** — existing log content is ignored
- **5s debounce** — flushes the last block when no new lines arrive
- **Haiku for triage** — fast, cheap, no reasoning needed for JSON classification
