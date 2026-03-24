# Demo — 4 commands to see it working

## Prerequisites

1. Copy `.env.example` to `.env` in the project root and fill in your tokens:
   ```
   GITHUB_TOKEN=ghp_...
   ANTHROPIC_API_KEY=sk-ant-...
   ```
2. Edit `demo/demo_config.yaml` — set `github.owner` and `github.repo` to a test repo you own.
3. Install: `pip install -e .`

## Run

```bash
# 1. Create the empty log file
touch demo/app.log

# 2. Start the demo app (generates errors every 5-10s)
python demo/demo_app.py --log demo/app.log &

# 3. Start log-watcher (in a second terminal)
log-watcher watch --config demo/demo_config.yaml

# 4. Check created issues
log-watcher issues --config demo/demo_config.yaml
```

Errors will appear in your terminal as they are detected and triaged.
GitHub issues are created automatically with the `auto-detected` label.
Duplicate errors are deduplicated — the same signature only creates one issue.
