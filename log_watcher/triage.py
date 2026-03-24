"""LLM triage via Anthropic SDK — classifies log blocks into actionable issues."""

import json

import anthropic
from pydantic import BaseModel
from rich.console import Console

console = Console(stderr=True)

SYSTEM_PROMPT = """You are a software error triage assistant.
Analyze the following log block and identify genuine application errors worth creating a GitHub issue for.
Respond ONLY with valid JSON. No preamble, no markdown fences."""

USER_PROMPT_TEMPLATE = """Analyze this log block:

<log>
{block_text}
</log>

Respond with this exact JSON structure:
{{
  "issues": [
    {{
      "should_create": true,
      "title": "concise issue title, max 80 chars",
      "severity": "low|medium|high|critical",
      "summary": "2-3 sentence description of what happened and likely cause",
      "error_signature": "ErrorType:ClassName:method_or_line",
      "labels": ["suggested", "labels"]
    }}
  ]
}}

Rules:
- Return empty array [] if no real errors worth an issue
- DO create issues for: unhandled exceptions, crashes, FATAL errors
- DO NOT create issues for: HTTP 404s, expected errors, warnings, health checks, log noise that happens to contain the word "error"
- A single block can contain multiple distinct errors — return multiple items
- Only include items where should_create is true"""


class TriageIssue(BaseModel):
    should_create: bool
    title: str
    severity: str
    summary: str
    error_signature: str
    labels: list[str]


class TriageResult(BaseModel):
    issues: list[TriageIssue]


def triage_block(block_text: str, api_key: str, model: str) -> list[TriageIssue]:
    """Send a log block to the LLM for triage. Returns list of actionable issues."""
    client = anthropic.Anthropic(api_key=api_key)

    try:
        response = client.messages.create(
            model=model,
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": USER_PROMPT_TEMPLATE.format(block_text=block_text),
                }
            ],
        )
    except anthropic.APIError as e:
        console.print(f"[yellow]Warning:[/] Anthropic API error: {e}. Skipping triage.")
        return []

    raw_text = response.content[0].text.strip()

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError:
        console.print(
            f"[yellow]Warning:[/] Invalid JSON from LLM. Skipping block.\n"
            f"  Raw response: {raw_text[:200]}"
        )
        return []

    # Handle both {"issues": [...]} and bare [...]
    if isinstance(data, list):
        issues_raw = data
    elif isinstance(data, dict) and "issues" in data:
        issues_raw = data["issues"]
    else:
        console.print("[yellow]Warning:[/] Unexpected JSON structure from LLM. Skipping.")
        return []

    results = []
    for item in issues_raw:
        try:
            issue = TriageIssue(**item)
            if issue.should_create:
                results.append(issue)
        except Exception:
            continue

    return results
