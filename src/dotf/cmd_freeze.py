"""Implementation of the freeze command."""

from __future__ import annotations

import getpass
import os
import socket
from pathlib import Path
from typing import TYPE_CHECKING

from dotf.exitcodes import ExitCode
from dotf.hostfile import HostFile
from dotf.output import error, output_context, verbose, warning
from dotf.paths import InvalidNameError, find_dotfile_locations
from dotf.repo import (
    RepositoryError,
    find_repository,
    get_host_file_path,
    list_dotfiles,
    load_repo_config,
)

if TYPE_CHECKING:
    from argparse import Namespace


def _is_symlink_to_repo_dotfile(
    path: Path, dotfile_name: str, repo: Path
) -> bool:
    """Check if a path is a symlink pointing to the dotfile in the repository.

    Args:
        path: The path to check.
        dotfile_name: The name of the dotfile in the repository.
        repo: The repository path.

    Returns:
        True if path is a symlink pointing to repo/dotfile_name.
    """
    if not path.is_symlink():
        return False

    try:
        # Resolve the symlink to get the absolute target
        resolved = path.resolve()
        expected = (repo / dotfile_name).resolve()
        return resolved == expected
    except OSError:
        return False


def _format_path_for_display(path: Path, home: Path) -> str:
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


def cmd_freeze(args: Namespace) -> int:
    """Capture existing symlinks into a new host file.

    Args:
        args: Parsed command-line arguments.

    Returns:
        Exit code.
    """
    with output_context() as ctx:
        # Find repository
        try:
            repo = find_repository()
        except RepositoryError as e:
            error(str(e))
            return e.exit_code

        # Get hostname and username
        hostname = args.hostname if args.hostname else socket.gethostname()
        username = args.username if args.username else getpass.getuser()

        # Check if host file already exists
        try:
            host_file_path = get_host_file_path(repo, hostname, username)
        except InvalidNameError as e:
            error(str(e))
            return e.exit_code

        if host_file_path.exists():
            error(
                f"cannot freeze environment to already existing host file: "
                f"{host_file_path.name}"
            )
            return ExitCode.HOST_FILE_EXISTS

        # Load repository config to get expected_paths
        try:
            repo_config = load_repo_config(repo)
        except RepositoryError as e:
            error(str(e))
            return e.exit_code

        expected_paths = set(repo_config.get("expected_paths", []))

        # Get list of dotfiles in repository
        dotfiles = list_dotfiles(repo)

        # Track found mappings and silenced paths
        installed_paths: dict[str, str] = {}
        frozen_dotfiles: set[str] = set()
        # Track dotfiles that exist but aren't correct symlinks (for silenced warning)
        exists_but_not_symlink: set[str] = set()

        # Use expanduser to get home directory (works with test harness patching)
        home = Path(os.path.expanduser("~"))

        # Process each dotfile
        for dotfile_name in dotfiles:
            locations = find_dotfile_locations(dotfile_name, home)

            if not locations:
                # No match found anywhere
                continue

            # Check for multiple matches in .config/*
            if len(locations) > 1:
                # Multiple matches found in .config/*
                paths_str = "\n".join(
                    _format_path_for_display(p, home) for p in locations
                )
                warning(
                    f"{dotfile_name} found multiple times in '~/.config/*', "
                    f"not frozen:\n{paths_str}"
                )
                continue

            # Single match found
            location = locations[0]

            # Check if it's a symlink to the repository
            if _is_symlink_to_repo_dotfile(location, dotfile_name, repo):
                # Valid symlink to repo
                display_path = _format_path_for_display(location, home)
                installed_paths[dotfile_name] = display_path
                frozen_dotfiles.add(dotfile_name)
                verbose(f"frozen: {display_path} -> {dotfile_name}", args.verbose)
            else:
                # File exists but is not a symlink to the repo
                display_path = _format_path_for_display(location, home)
                warning(
                    f"{display_path} looks like a match for {dotfile_name} "
                    f"but is not a symlink to it; not frozen"
                )
                exists_but_not_symlink.add(dotfile_name)

        # Determine silenced paths (expected_paths not frozen)
        # Per spec: if expected path wasn't frozen, it should be silenced
        # The warning message differs based on whether file existed but wasn't symlink
        silenced_paths: list[str] = []
        for expected in sorted(expected_paths):
            if expected not in frozen_dotfiles:
                # Check if the expected path exists in the repository
                if (repo / expected).exists():
                    silenced_paths.append(expected)
                    warning(
                        f"expected file {expected} was not found in filesystem "
                        f"and was automatically silenced; check 'silenced_paths' "
                        f"in {host_file_path.name} for details"
                    )

        # If no paths were found at all, still create a host file?
        # According to the spec, we need at least one installed_path
        if not installed_paths:
            # No symlinks found - cannot create a valid host file
            error("no symlinks found to freeze")
            return ExitCode.VALIDATION_FAILED

        # Create the _hosts directory if needed
        hosts_dir = repo / "_hosts"
        try:
            hosts_dir.mkdir(exist_ok=True)
        except OSError as e:
            error(f"failed to create _hosts directory: {e}")
            return ExitCode.PERMISSION_DENIED

        # Create and save the host file
        try:
            host_file = HostFile.create(
                installed_paths=installed_paths,
                silenced_paths=silenced_paths if silenced_paths else None,
            )
            host_file.save(host_file_path)
        except OSError as e:
            error(f"failed to write host file: {e}")
            return ExitCode.PERMISSION_DENIED

        if ctx.has_warnings:
            return ExitCode.SUCCESS_WITH_WARNINGS

        return ExitCode.SUCCESS
