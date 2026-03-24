"""CLI entry point — typer commands for watch and issues."""

import time

import typer
from dotenv import load_dotenv
from rich.console import Console
from rich.table import Table

from log_watcher.config import load_config
from log_watcher.github_client import GitHubClient
from log_watcher.triage import triage_block
from log_watcher.watcher import watch_file

# Load .env before anything reads os.environ
load_dotenv()

app = typer.Typer(
    name="log-watcher",
    help="Watch log files, triage errors via LLM, create GitHub issues.",
    add_completion=False,
)
console = Console()


@app.command()
def watch(
    config: str = typer.Option("config.yaml", "--config", "-c", help="Path to config file"),
) -> None:
    """Start watching log files for errors."""
    cfg = load_config(config)

    console.print("[bold]log-watcher[/] starting up…")

    # Init GitHub client (also loads existing signatures for dedup)
    gh = GitHubClient(
        owner=cfg.github.owner,
        repo=cfg.github.repo,
        token=cfg.github.token,
    )

    def handle_error_block(block_text: str, log_path: str) -> None:
        """Triage a block and create/update GitHub issues."""
        console.print(f"\n[yellow]Error block detected[/] in {log_path}")
        console.print(f"[dim]{block_text[:200]}{'…' if len(block_text) > 200 else ''}[/]")

        issues = triage_block(block_text, cfg.anthropic.api_key, cfg.anthropic.model)

        if not issues:
            console.print("[dim]  → LLM: no actionable issues.[/]")
            return

        for issue in issues:
            # Layer 1 dedup — in-memory
            if issue.error_signature in gh.seen_signatures:
                # Still call process_issue so it can add "occurred again" comment
                gh.process_issue(issue, block_text, log_path)
            else:
                gh.process_issue(issue, block_text, log_path)

    observers = []
    for lf in cfg.log_files:
        callback = lambda block, path=lf.path: handle_error_block(block, path)
        observer, _assembler = watch_file(
            log_path=lf.path,
            entry_start=lf.entry_start,
            error_patterns=lf.error_patterns,
            on_error_block=callback,
        )
        observer.start()
        observers.append(observer)
        console.print(f"  [green]✓[/] Watching {lf.path}")

    console.print(
        f"\n[bold green]Watching {len(observers)} file(s).[/] Press Ctrl+C to stop.\n"
    )

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        console.print("\n[bold]Shutting down…[/]")
        for obs in observers:
            obs.stop()
        for obs in observers:
            obs.join()


@app.command()
def issues(
    config: str = typer.Option("config.yaml", "--config", "-c", help="Path to config file"),
) -> None:
    """List open auto-detected GitHub issues."""
    cfg = load_config(config)

    gh = GitHubClient(
        owner=cfg.github.owner,
        repo=cfg.github.repo,
        token=cfg.github.token,
    )

    open_issues = gh.list_open_issues()

    if not open_issues:
        console.print("[dim]No open auto-detected issues found.[/]")
        return

    table = Table(title="Open Auto-Detected Issues")
    table.add_column("#", style="bold")
    table.add_column("Title")
    table.add_column("Signature", style="dim")
    table.add_column("URL", style="cyan")

    for i in open_issues:
        table.add_row(str(i["number"]), i["title"], i["signature"], i["url"])

    console.print(table)


if __name__ == "__main__":
    app()
