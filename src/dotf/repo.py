"""Repository detection and configuration utilities."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import tomlkit
from tomlkit.exceptions import TOMLKitError

from dotf.exitcodes import ExitCode
from dotf.paths import sanitize_name


class RepositoryError(Exception):
    """Base exception for repository errors."""

    def __init__(self, message: str, exit_code: ExitCode) -> None:
        super().__init__(message)
        self.exit_code = exit_code


class RepositoryNotFoundError(RepositoryError):
    """Raised when the repository cannot be found."""

    def __init__(self, message: str) -> None:
        super().__init__(message, ExitCode.REPO_NOT_FOUND)


class ConfigParseError(RepositoryError):
    """Raised when a configuration file cannot be parsed."""

    def __init__(self, message: str) -> None:
        super().__init__(message, ExitCode.CONFIG_PARSE_ERROR)


def find_repository() -> Path:
    """Find the dotfiles repository.

    Search order:
    1. Current working directory (if it contains _dotf.toml)
    2. $DOTFILES_REPOSITORY environment variable
    3. ~/dotfiles

    Returns:
        Path to the dotfiles repository.

    Raises:
        RepositoryNotFoundError: If no valid repository is found.
    """
    dotf_toml = "_dotf.toml"

    # Check current working directory
    cwd = Path.cwd()
    if (cwd / dotf_toml).is_file():
        return cwd

    # Check DOTFILES_REPOSITORY environment variable
    env_repo = os.environ.get("DOTFILES_REPOSITORY")
    if env_repo:
        env_path = Path(env_repo)
        if not env_path.exists():
            raise RepositoryNotFoundError(
                f"DOTFILES_REPOSITORY points to non-existent directory: {env_repo}"
            )
        if not (env_path / dotf_toml).is_file():
            raise RepositoryNotFoundError(
                f"DOTFILES_REPOSITORY directory lacks {dotf_toml}: {env_repo}"
            )
        return env_path

    # Check ~/dotfiles
    home = Path.home()
    default_repo = home / "dotfiles"
    if not default_repo.exists():
        raise RepositoryNotFoundError(
            f"no dotfiles repository found (checked cwd and {default_repo})"
        )
    if not (default_repo / dotf_toml).is_file():
        raise RepositoryNotFoundError(
            f"dotfiles repository lacks {dotf_toml}: {default_repo}"
        )
    return default_repo


def load_repo_config(repo_path: Path) -> dict[str, Any]:
    """Load the repository configuration from _dotf.toml.

    Args:
        repo_path: Path to the repository.

    Returns:
        Dictionary with configuration, including 'expected_paths' list.

    Raises:
        ConfigParseError: If the file cannot be parsed.
    """
    config_path = repo_path / "_dotf.toml"

    try:
        content = config_path.read_text()
    except OSError as e:
        raise ConfigParseError(f"failed to read {config_path}: {e}") from e

    try:
        doc = tomlkit.parse(content)
    except TOMLKitError as e:
        raise ConfigParseError(f"failed to parse {config_path}: {e}") from e

    expected_paths = doc.get("expected_paths", [])
    if not isinstance(expected_paths, list):
        expected_paths = []

    return {
        "expected_paths": list(expected_paths),
    }


def get_host_file_path(repo: Path, hostname: str, username: str) -> Path:
    """Get the path to the host file for a given hostname and username.

    Args:
        repo: Path to the repository.
        hostname: The hostname.
        username: The username.

    Returns:
        Path to the host file (may not exist yet).
    """
    safe_hostname = sanitize_name(hostname)
    safe_username = sanitize_name(username)
    filename = f"{safe_hostname}.{safe_username}.toml"
    return repo / "_hosts" / filename


def list_dotfiles(repo: Path) -> list[str]:
    """List all dotfile names in the repository.

    Excludes entries that begin with '_' or '.' (reserved for dotf
    configuration and hidden files).

    Args:
        repo: Path to the repository.

    Returns:
        List of dotfile names (sorted alphabetically).
    """
    dotfiles: list[str] = []

    if not repo.is_dir():
        return dotfiles

    for entry in repo.iterdir():
        name = entry.name
        # Skip reserved prefixes
        if name.startswith("_") or name.startswith("."):
            continue
        dotfiles.append(name)

    return sorted(dotfiles)


def get_missing_expected_paths(
    expected_paths: set[str],
    installed_paths: dict[str, str],
    silenced_paths: set[str],
) -> list[str]:
    """Get expected_paths that are not installed or silenced.

    Args:
        expected_paths: Set of expected dotfile names from _dotf.toml.
        installed_paths: Dict of installed dotfile mappings from host file.
        silenced_paths: Set of silenced dotfile names from host file.

    Returns:
        Sorted list of missing expected path names.
    """
    missing = []
    for expected in sorted(expected_paths):
        if expected not in installed_paths and expected not in silenced_paths:
            missing.append(expected)
    return missing
