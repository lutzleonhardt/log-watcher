"""Config loading and validation with env var resolution."""

import os
import re
import sys

import yaml
from pydantic import BaseModel


class LogFileConfig(BaseModel):
    path: str
    entry_start: list[str]
    error_patterns: list[str]


class GitHubConfig(BaseModel):
    owner: str
    repo: str
    token: str


class AnthropicConfig(BaseModel):
    api_key: str
    model: str = "claude-haiku-4-5"


class AppConfig(BaseModel):
    log_files: list[LogFileConfig]
    github: GitHubConfig
    anthropic: AnthropicConfig


_ENV_VAR_PATTERN = re.compile(r"\$\{(\w+)\}")


def _resolve_env_vars(value: str) -> str:
    """Replace ${VAR_NAME} placeholders with environment variable values."""

    def replacer(match: re.Match) -> str:
        var_name = match.group(1)
        env_value = os.environ.get(var_name)
        if env_value is None:
            from rich.console import Console

            Console(stderr=True).print(
                f"[bold red]Error:[/] Environment variable '{var_name}' is not set.\n"
                f"Check your .env file or export it in your shell."
            )
            sys.exit(1)
        return env_value

    return _ENV_VAR_PATTERN.sub(replacer, value)


def _resolve_dict(data: dict | list | str) -> dict | list | str:
    """Recursively resolve env vars in a nested dict/list structure."""
    if isinstance(data, dict):
        return {k: _resolve_dict(v) for k, v in data.items()}
    if isinstance(data, list):
        return [_resolve_dict(item) for item in data]
    if isinstance(data, str):
        return _resolve_env_vars(data)
    return data


def load_config(config_path: str) -> AppConfig:
    """Load and validate config from a YAML file."""
    if not os.path.isfile(config_path):
        from rich.console import Console

        Console(stderr=True).print(
            f"[bold red]Error:[/] Config file not found: {config_path}"
        )
        sys.exit(1)

    with open(config_path) as f:
        raw = yaml.safe_load(f)

    resolved = _resolve_dict(raw)
    return AppConfig(**resolved)
