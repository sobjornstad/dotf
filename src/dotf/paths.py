"""Path utilities for dotf."""

from __future__ import annotations

import os
import re
from pathlib import Path

from dotf.exitcodes import ExitCode
from dotf.output import warning

# Track paths we've warned about permission errors to avoid duplicate warnings
_permission_warned_paths: set[Path] = set()


class PathError(Exception):
    """Base exception for path-related errors."""

    def __init__(self, message: str, exit_code: ExitCode) -> None:
        super().__init__(message)
        self.exit_code = exit_code


class InvalidNameError(PathError):
    """Raised when a name cannot be sanitized to a valid value."""

    def __init__(self, message: str) -> None:
        super().__init__(message, ExitCode.EDGE_CASE)


# Characters allowed in sanitized names: numbers, letters, spaces, underscores, hyphens, dots
_VALID_CHARS_PATTERN = re.compile(r"[^a-zA-Z0-9 _.\-]")


def sanitize_name(name: str) -> str:
    """Sanitize a hostname or username by removing invalid characters.

    Only keeps: numbers, letters, spaces, underscores, hyphens, and dots.

    Args:
        name: The name to sanitize.

    Returns:
        The sanitized name.

    Raises:
        InvalidNameError: If the sanitized name would be empty.
    """
    sanitized = _VALID_CHARS_PATTERN.sub("", name)
    if not sanitized:
        raise InvalidNameError(
            f"name '{name}' contains no valid characters after sanitization"
        )
    return sanitized


def expand_path(path_str: str) -> str:
    """Expand ~ and environment variables in a path string.

    Tilde expansion:
    - ~ expands to the current user's home directory
    - Note: ~username syntax is not supported (only current user)

    Environment variable expansion:
    - $VAR expands to the value of $VAR (or empty string if unset)
    - Variable names consist of characters up to the first space or
      punctuation (except _)
    - \\$ escapes to a literal $ character
    - \\\\ escapes to a literal \\ character

    Args:
        path_str: The path string to expand.

    Returns:
        The expanded path string.
    """
    # First, expand ~
    if path_str.startswith("~"):
        home = os.path.expanduser("~")
        if path_str == "~":
            path_str = home
        elif path_str.startswith("~/"):
            path_str = home + path_str[1:]

    # Now handle escape sequences and environment variables
    result: list[str] = []
    i = 0
    while i < len(path_str):
        char = path_str[i]

        if char == "\\" and i + 1 < len(path_str):
            next_char = path_str[i + 1]
            if next_char == "$":
                # Escaped $, produce literal $
                result.append("$")
                i += 2
                continue
            elif next_char == "\\":
                # Escaped backslash, produce literal backslash
                result.append("\\")
                i += 2
                continue
            else:
                # Not a recognized escape, keep the backslash
                result.append(char)
                i += 1
                continue

        if char == "$" and i + 1 < len(path_str):
            # Extract variable name: alphanumeric and underscores
            # Variable name ends at first space or punctuation (other than _)
            var_start = i + 1
            var_end = var_start

            while var_end < len(path_str):
                c = path_str[var_end]
                if c.isalnum() or c == "_":
                    var_end += 1
                else:
                    break

            if var_end > var_start:
                var_name = path_str[var_start:var_end]
                var_value = os.environ.get(var_name, "")
                result.append(var_value)
                i = var_end
                continue
            else:
                # $ followed by non-variable character, keep literal $
                result.append("$")
                i += 1
                continue

        result.append(char)
        i += 1

    return "".join(result)


def make_relative_symlink(link_path: Path, target_path: Path) -> None:
    """Create a relative symlink from link_path to target_path.

    Args:
        link_path: Where to create the symlink.
        target_path: What the symlink should point to.
    """
    # Calculate relative path from link's parent directory to target
    link_parent = link_path.parent
    relative_target = os.path.relpath(target_path, link_parent)
    link_path.symlink_to(relative_target)


def find_dotfile_locations(dotfile_name: str, home: Path) -> list[Path]:
    """Find potential locations for a dotfile on the filesystem.

    Searches in order:
    1. ~/.{DOTFILE_NAME} (with leading dot)
    2. ~/.config/*/DOTFILE_NAME (without leading dot, in subdirectories)
    3. ~/.config/DOTFILE_NAME (without leading dot, directly in .config)

    Args:
        dotfile_name: The name of the dotfile (without leading dot).
        home: The home directory to search in.

    Returns:
        List of paths where the dotfile was found. For ~/.{name}, returns
        at most one. For ~/.config/*, returns all matches (caller should
        handle multiple matches).
    """
    found: list[Path] = []

    # Check ~/.{DOTFILE_NAME}
    home_location = home / f".{dotfile_name}"
    if home_location.exists() or home_location.is_symlink():
        found.append(home_location)
        return found  # Return early if found in home

    # Check ~/.config/*/DOTFILE_NAME
    config_dir = home / ".config"
    if config_dir.is_dir():
        config_matches: list[Path] = []
        for subdir in config_dir.iterdir():
            try:
                if subdir.is_dir():
                    potential = subdir / dotfile_name
                    if potential.exists() or potential.is_symlink():
                        config_matches.append(potential)
            except PermissionError:
                if subdir not in _permission_warned_paths:
                    _permission_warned_paths.add(subdir)
                    warning(f"not searching {subdir} for linked dotfiles: permission denied")
                continue

        if config_matches:
            # Return all matches from .config/*
            return config_matches

        # Check ~/.config/DOTFILE_NAME (directly in .config)
        direct_config = config_dir / dotfile_name
        if direct_config.exists() or direct_config.is_symlink():
            found.append(direct_config)
            return found

    return found


def format_path_for_display(path: Path, home: Path) -> str:
    """Format a path for display, using ~ for home directory.

    Args:
        path: The path to format.
        home: The home directory.

    Returns:
        Path string with ~ substituted for home directory if applicable.
    """
    try:
        relative = path.relative_to(home)
        return f"~/{relative}"
    except ValueError:
        return str(path)
