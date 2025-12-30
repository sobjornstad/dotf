"""Implementation of the deploy command."""

from __future__ import annotations

import errno
import getpass
import os
import shutil
import socket
from pathlib import Path
from typing import TYPE_CHECKING

from dotf.cmd_validate import validate_host_file
from dotf.exitcodes import ExitCode
from dotf.hostfile import HostFile, HostFileParseError, HostFileValidationError
from dotf.output import error, output_context, verbose, warning
from dotf.paths import expand_path, make_relative_symlink
from dotf.repo import (
    RepositoryError,
    find_repository,
    get_host_file_path,
    load_repo_config,
)

if TYPE_CHECKING:
    from argparse import Namespace


def _get_exit_code_for_oserror(e: OSError) -> ExitCode:
    """Determine the appropriate exit code for an OSError.

    Args:
        e: The OSError to analyze.

    Returns:
        PERMISSION_DENIED for permission errors, IO_ERROR otherwise.
    """
    if e.errno in (errno.EACCES, errno.EPERM):
        return ExitCode.PERMISSION_DENIED
    return ExitCode.IO_ERROR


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


def _is_correct_symlink(link_path: Path, target_path: Path) -> bool:
    """Check if a symlink points to the correct target.

    Args:
        link_path: Path to the symlink.
        target_path: Expected target path.

    Returns:
        True if symlink resolves to the expected target.
    """
    if not link_path.is_symlink():
        return False

    try:
        resolved = link_path.resolve()
        expected = target_path.resolve()
        return resolved == expected
    except OSError:
        return False


def _deploy_single_path(
    dotfile_name: str,
    target_str: str,
    repo: Path,
    home: Path,
    host_file_name: str,
    is_verbose: bool,
    dry_run: bool,
) -> tuple[bool, bool, ExitCode | None]:
    """Deploy a single dotfile mapping.

    Args:
        dotfile_name: Name of the dotfile in the repository.
        target_str: Target path string (may contain ~ or $VAR).
        repo: Path to the repository.
        home: Home directory path.
        host_file_name: Name of the host file (for error messages).
        is_verbose: Whether to print verbose output.
        dry_run: Whether to only show what would be done.

    Returns:
        Tuple of (success, had_warning, exit_code) where success is False if
        an error occurred that should stop processing, and exit_code is the
        appropriate exit code for the error (None if success is True).
    """
    # Check dotfile exists in repository (defensive - validation should catch this)
    dotfile_path = repo / dotfile_name
    if not dotfile_path.exists():
        error(
            f"{dotfile_name} configured in _hosts/{host_file_name} "
            "not found in repository"
        )
        return False, False, ExitCode.PATH_NOT_FOUND

    # Expand the target path
    expanded_target = expand_path(target_str)
    target_path = Path(expanded_target)
    display_target = _format_path_for_display(target_path, home)

    # Check parent directory exists
    parent_dir = target_path.parent
    if not parent_dir.exists():
        warning(
            f"parent directories of {display_target} not present; not deploying"
        )
        return True, True, None

    # Handle different cases based on destination state
    if target_path.is_symlink():
        # Case (c) or (e): symlink exists
        if _is_correct_symlink(target_path, dotfile_path):
            # Case (e): already linked correctly
            verbose(f"already linked: {display_target}", is_verbose)
            return True, False, None
        else:
            # Case (c): wrong symlink
            warning(
                f"{display_target} exists and points to a target other than "
                f"{dotfile_name}; not deploying"
            )
            return True, True, None

    elif target_path.exists():
        # Case (d): regular file or directory exists (not symlink)
        old_path = Path(str(target_path) + ".old")
        display_old = _format_path_for_display(old_path, home)

        if old_path.exists():
            # .old already exists, can't back up
            warning(
                f"failed to replace existing {display_target} with link to "
                f"{dotfile_name}: not overwriting existing backup {display_old}"
            )
            return True, True, None

        if dry_run:
            print(f"would back up: {display_target} -> {display_old}")
            print(f"would link: {display_target} -> {dotfile_name}")
            return True, False, None

        # Move existing to .old
        try:
            shutil.move(str(target_path), str(old_path))
        except OSError as e:
            exit_code = _get_exit_code_for_oserror(e)
            error(f"failed to move {display_target} to {display_old}: {e}")
            return False, False, exit_code

        # Create symlink
        try:
            make_relative_symlink(target_path, dotfile_path)
        except OSError as e:
            exit_code = _get_exit_code_for_oserror(e)
            # Try to roll back the move
            try:
                shutil.move(str(old_path), str(target_path))
            except OSError:
                pass  # Rollback failed, but continue with error message
            error(f"failed to create symlink {display_target}: {e}")
            return False, False, exit_code

        warning(
            f"moved existing {display_target} to {display_old} before "
            f"linking {display_target} -> {dotfile_name}"
        )
        return True, True, None

    else:
        # Case (b): nothing exists at destination
        if dry_run:
            print(f"would link: {display_target} -> {dotfile_name}")
            return True, False, None

        try:
            make_relative_symlink(target_path, dotfile_path)
        except OSError as e:
            exit_code = _get_exit_code_for_oserror(e)
            error(f"failed to create symlink {display_target}: {e}")
            return False, False, exit_code

        verbose(f"new link: {display_target} -> {dotfile_name}", is_verbose)
        return True, False, None


def cmd_deploy(args: Namespace) -> int:
    """Deploy symlinks from host file to filesystem.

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
        hostname = socket.gethostname()
        username = getpass.getuser()

        # Get host file path
        host_file_path = get_host_file_path(repo, hostname, username)
        if not host_file_path.exists():
            error(f"host file not found: {host_file_path.name}")
            return ExitCode.HOST_FILE_NOT_FOUND

        # Validate the host file first
        validation_result = validate_host_file(host_file_path, repo)
        if validation_result.has_errors:
            for err in validation_result.errors:
                error(err)
            return ExitCode.VALIDATION_FAILED

        # Output validation warnings (but continue processing)
        for warn in validation_result.warnings:
            warning(warn)

        # Load the host file
        try:
            host_file = HostFile.load(host_file_path)
        except (HostFileParseError, HostFileValidationError) as e:
            error(str(e))
            return e.exit_code

        # Get home directory
        home = Path(os.path.expanduser("~"))

        # Load repo config for expected_paths
        try:
            repo_config = load_repo_config(repo)
        except RepositoryError as e:
            error(str(e))
            return e.exit_code

        expected_paths = set(repo_config.get("expected_paths", []))
        installed_paths = host_file.installed_paths
        silenced_paths = set(host_file.silenced_paths)

        dry_run = args.dry_run
        is_verbose = args.verbose

        # Deploy each path
        for dotfile_name, target_str in installed_paths.items():
            success, had_warning, exit_code = _deploy_single_path(
                dotfile_name=dotfile_name,
                target_str=target_str,
                repo=repo,
                home=home,
                host_file_name=host_file_path.name,
                is_verbose=is_verbose,
                dry_run=dry_run,
            )
            if not success:
                # Return the specific exit code from the deployment failure
                assert exit_code is not None
                return exit_code

        # Check for missing expected_paths
        for expected in sorted(expected_paths):
            if expected not in installed_paths and expected not in silenced_paths:
                warning(
                    f"expected_path {expected} not listed as installed or "
                    f"silenced in _hosts/{host_file_path.name}"
                )

        if ctx.has_warnings:
            return ExitCode.SUCCESS_WITH_WARNINGS

        return ExitCode.SUCCESS
