"""File watching + block assembly with debounce."""

import os
import re
import sys
import threading
from typing import Callable

from rich.console import Console
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

console = Console(stderr=True)

DEBOUNCE_SECONDS = 5.0


class BlockAssembler:
    """Accumulates log lines into blocks delimited by entry_start patterns."""

    def __init__(
        self,
        entry_start: list[str],
        error_patterns: list[str],
        on_error_block: Callable[[str], None],
    ) -> None:
        self._entry_start = [re.compile(p) for p in entry_start]
        self._error_patterns = [re.compile(p, re.IGNORECASE) for p in error_patterns]
        self._on_error_block = on_error_block
        self._current_block: list[str] = []
        self._lock = threading.Lock()
        self._debounce_timer: threading.Timer | None = None

    def feed_line(self, line: str) -> None:
        """Process a single new log line."""
        with self._lock:
            is_entry_start = any(p.match(line) for p in self._entry_start)

            if is_entry_start:
                self._flush_unlocked()
                self._current_block = [line]
            else:
                self._current_block.append(line)

            self._reset_debounce()

    def _flush_unlocked(self) -> None:
        """Flush the current block (caller must hold self._lock)."""
        if not self._current_block:
            return

        block_text = "\n".join(self._current_block)
        self._current_block = []

        # Check for error patterns
        if any(p.search(block_text) for p in self._error_patterns):
            self._on_error_block(block_text)

    def flush(self) -> None:
        """Public flush — acquires lock."""
        with self._lock:
            self._flush_unlocked()

    def _reset_debounce(self) -> None:
        """Reset the debounce timer. Caller must hold self._lock."""
        if self._debounce_timer is not None:
            self._debounce_timer.cancel()
        self._debounce_timer = threading.Timer(DEBOUNCE_SECONDS, self.flush)
        self._debounce_timer.daemon = True
        self._debounce_timer.start()


class _LogFileHandler(FileSystemEventHandler):
    """Watchdog handler that tails a single log file for new lines."""

    def __init__(self, log_path: str, assembler: BlockAssembler) -> None:
        super().__init__()
        self._log_path = os.path.abspath(log_path)
        self._assembler = assembler
        # Seek to end on startup
        try:
            self._position = os.path.getsize(self._log_path)
        except OSError:
            self._position = 0

    def on_modified(self, event) -> None:
        if os.path.abspath(event.src_path) != self._log_path:
            return
        self._read_new_lines()

    def _read_new_lines(self) -> None:
        try:
            with open(self._log_path) as f:
                f.seek(self._position)
                new_data = f.read()
                self._position = f.tell()
        except OSError:
            return

        if not new_data:
            return

        for line in new_data.splitlines():
            stripped = line.rstrip()
            if stripped:
                self._assembler.feed_line(stripped)


def watch_file(
    log_path: str,
    entry_start: list[str],
    error_patterns: list[str],
    on_error_block: Callable[[str], None],
) -> tuple[Observer, BlockAssembler]:
    """Start watching a log file. Returns (observer, assembler) — caller starts/stops."""
    abs_path = os.path.abspath(log_path)

    if not os.path.isfile(abs_path):
        console.print(f"[bold red]Error:[/] Log file not found: {abs_path}")
        sys.exit(1)

    assembler = BlockAssembler(entry_start, error_patterns, on_error_block)
    handler = _LogFileHandler(abs_path, assembler)
    observer = Observer()
    observer.schedule(handler, path=os.path.dirname(abs_path), recursive=False)

    return observer, assembler
