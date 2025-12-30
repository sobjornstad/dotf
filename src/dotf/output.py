"""Output helpers for dotf commands."""

from __future__ import annotations

import sys
from contextlib import contextmanager
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Generator


class OutputContext:
    """Context for tracking warnings during command execution."""

    def __init__(self) -> None:
        self._warning_count = 0

    @property
    def has_warnings(self) -> bool:
        """Return True if any warnings have been emitted."""
        return self._warning_count > 0

    def increment_warnings(self) -> None:
        """Increment the warning count."""
        self._warning_count += 1


# Global output context for the current command
_current_context: OutputContext | None = None


@contextmanager
def output_context() -> Generator[OutputContext, None, None]:
    """Context manager for tracking warnings during command execution.

    Usage:
        with output_context() as ctx:
            # ... run command ...
            if ctx.has_warnings:
                return ExitCode.SUCCESS_WITH_WARNINGS
    """
    global _current_context
    ctx = OutputContext()
    _current_context = ctx
    try:
        yield ctx
    finally:
        _current_context = None


def error(msg: str) -> None:
    """Print an error message to stderr.

    Args:
        msg: The error message (without 'error: ' prefix).
    """
    print(f"error: {msg}", file=sys.stderr)


def warning(msg: str) -> None:
    """Print a warning message to stderr.

    Also increments the warning count in the current output context.

    Args:
        msg: The warning message (without 'warning: ' prefix).
    """
    if _current_context is not None:
        _current_context.increment_warnings()
    print(f"warning: {msg}", file=sys.stderr)


def verbose(msg: str, is_verbose: bool) -> None:
    """Print a verbose message to stdout if verbose mode is enabled.

    Args:
        msg: The message to print.
        is_verbose: Whether verbose mode is enabled.
    """
    if is_verbose:
        print(msg)
