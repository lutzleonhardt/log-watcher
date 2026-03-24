"""GitHub integration — issue creation with two-layer deduplication."""

import re
import time
from datetime import datetime, timezone

from github import Github, GithubException
from rich.console import Console

from log_watcher.triage import TriageIssue

console = Console(stderr=True)

ISSUE_BODY_TEMPLATE = """## Auto-detected Error

**Detected at:** {timestamp}
**Log file:** {log_file_path}
**Error signature:** `{error_signature}`
**Severity:** {severity}

## Log Block

```
{block_text}
```

## Triage Summary
{summary}

---
*Created automatically by log-watcher*"""

# Maps error_signature -> issue number for "occurred again" comments
_signature_to_issue: dict[str, int] = {}


class GitHubClient:
    """Handles issue creation and deduplication against a GitHub repo."""

    def __init__(self, owner: str, repo: str, token: str) -> None:
        self._gh = Github(token)
        self._repo = self._gh.get_repo(f"{owner}/{repo}")
        self.seen_signatures: set[str] = set()
        self._load_existing_issues()

    def _load_existing_issues(self) -> None:
        """Layer 2 dedup: populate seen_signatures from open 'auto-detected' issues."""
        try:
            issues = self._repo.get_issues(state="open", labels=["auto-detected"])
            for issue in issues:
                sig = self._extract_signature(issue.body or "")
                if sig:
                    self.seen_signatures.add(sig)
                    _signature_to_issue[sig] = issue.number
            if self.seen_signatures:
                console.print(
                    f"[dim]Loaded {len(self.seen_signatures)} existing error signature(s) from GitHub.[/]"
                )
        except GithubException as e:
            console.print(
                f"[yellow]Warning:[/] Could not fetch existing issues: {e}. "
                f"Dedup across sessions may not work."
            )

    @staticmethod
    def _extract_signature(body: str) -> str | None:
        """Extract error_signature from an issue body."""
        match = re.search(r"\*\*Error signature:\*\*\s*`([^`]+)`", body)
        return match.group(1) if match else None

    def _ensure_label_exists(self, label_name: str) -> None:
        """Create the label if it doesn't exist yet."""
        try:
            self._repo.get_label(label_name)
        except GithubException:
            try:
                self._repo.create_label(name=label_name, color="d4c5f9")
            except GithubException:
                pass  # label might have been created concurrently

    def process_issue(
        self,
        triage_issue: TriageIssue,
        block_text: str,
        log_file_path: str,
    ) -> None:
        """Create or update a GitHub issue based on triage results."""
        sig = triage_issue.error_signature
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

        if sig in self.seen_signatures:
            # Add "occurred again" comment to existing issue
            issue_number = _signature_to_issue.get(sig)
            if issue_number:
                self._add_recurrence_comment(issue_number, timestamp)
            return

        # New signature — create issue
        self.seen_signatures.add(sig)

        body = ISSUE_BODY_TEMPLATE.format(
            timestamp=timestamp,
            log_file_path=log_file_path,
            error_signature=sig,
            severity=triage_issue.severity,
            block_text=block_text,
            summary=triage_issue.summary,
        )

        all_labels = ["auto-detected"] + triage_issue.labels
        for label in all_labels:
            self._ensure_label_exists(label)

        self._create_issue_with_retry(
            title=triage_issue.title,
            body=body,
            labels=all_labels,
            signature=sig,
        )

    def _create_issue_with_retry(
        self,
        title: str,
        body: str,
        labels: list[str],
        signature: str,
        max_retries: int = 3,
    ) -> None:
        """Create a GitHub issue with exponential backoff on rate limits."""
        for attempt in range(max_retries):
            try:
                issue = self._repo.create_issue(title=title, body=body, labels=labels)
                _signature_to_issue[signature] = issue.number
                console.print(
                    f"[green]Created issue #{issue.number}:[/] {title}"
                )
                return
            except GithubException as e:
                if e.status == 403 and "rate limit" in str(e).lower():
                    wait = 2**attempt * 10
                    console.print(
                        f"[yellow]Rate limited.[/] Retrying in {wait}s "
                        f"(attempt {attempt + 1}/{max_retries})…"
                    )
                    time.sleep(wait)
                else:
                    console.print(f"[red]Error creating issue:[/] {e}")
                    return

        console.print("[red]Failed to create issue after retries.[/]")

    def _add_recurrence_comment(self, issue_number: int, timestamp: str) -> None:
        """Add a comment noting the error occurred again."""
        try:
            issue = self._repo.get_issue(issue_number)
            issue.create_comment(f"⚠️ Occurred again at {timestamp}")
            console.print(
                f"[dim]Duplicate — added recurrence comment to issue #{issue_number}.[/]"
            )
        except GithubException as e:
            console.print(f"[yellow]Warning:[/] Could not comment on #{issue_number}: {e}")

    def list_open_issues(self) -> list[dict]:
        """List all open auto-detected issues."""
        results = []
        try:
            issues = self._repo.get_issues(state="open", labels=["auto-detected"])
            for issue in issues:
                sig = self._extract_signature(issue.body or "")
                results.append(
                    {
                        "number": issue.number,
                        "title": issue.title,
                        "signature": sig or "—",
                        "url": issue.html_url,
                    }
                )
        except GithubException as e:
            console.print(f"[red]Error listing issues:[/] {e}")
        return results
