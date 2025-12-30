"""Implementation of the use command."""

from __future__ import annotations

import getpass
import os
import socket
from pathlib import Path
from typing import TYPE_CHECKING

from dotf.cmd_deploy import _deploy_single_path
from dotf.exitcodes import ExitCode
from dotf.hostfile import HostFile, HostFileParseError, HostFileValidationError
from dotf.output import error, output_context, verbose, warning
from dotf.paths import InvalidNameError, expand_path
from dotf.repo import (
    RepositoryError,
    find_repository,
    get_host_file_path,
)

if TYPE_CHECKING:
    from argparse import Namespace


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


def _is_deployed(target_str: str, dotfile_name: str, repo: Path) -> bool:
    """Check if a dotfile is deployed (symlink points to correct target).

    Args:
        target_str: Target path string (may contain ~ or $VAR).
        dotfile_name: Name of the dotfile in the repository.
        repo: Path to the repository.

    Returns:
        True if the target is a symlink pointing to the dotfile in repo.
    """
    expanded_target = expand_path(target_str)
    target_path = Path(expanded_target)
    dotfile_path = repo / dotfile_name

    if not target_path.is_symlink():
        return False

    try:
        resolved = target_path.resolve()
        expected = dotfile_path.resolve()
        return resolved == expected
    except OSError:
        return False


def cmd_use(args: Namespace) -> int:
    """Add a dotfile to the host file and deploy it.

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

        dotfile_name = args.dotfile_name
        home = Path(os.path.expanduser("~"))

        # Check if dotfile exists in repository
        dotfile_path = repo / dotfile_name
        if not dotfile_path.exists():
            error(f"{dotfile_name} not found in repository")
            return ExitCode.PATH_NOT_FOUND

        # Get host file path
        try:
            host_file_path = get_host_file_path(repo, hostname, username)
        except InvalidNameError as e:
            error(str(e))
            return e.exit_code

        host_file_name = host_file_path.name

        # Check if host file exists (required for use command)
        hosts_dir = repo / "_hosts"
        if not hosts_dir.exists() or not host_file_path.exists():
            error(f"no host file for {hostname} and {username}; create one in '_hosts'")
            return ExitCode.HOST_FILE_NOT_FOUND

        # Determine target path
        if args.target:
            target_str = args.target
        else:
            target_str = f"~/.{dotfile_name}"

        dry_run = args.dry_run
        no_deploy = args.no_deploy
        is_verbose = args.verbose

        # Load the host file
        try:
            host_file = HostFile.load(host_file_path)
        except (HostFileParseError, HostFileValidationError) as e:
            error(str(e))
            return e.exit_code

        # Check if dotfile is already in host file
        existing_target = host_file.get_target(dotfile_name)
        if existing_target is not None:
            # Already configured - show appropriate warning
            is_deployed = _is_deployed(existing_target, dotfile_name, repo)

            if dry_run:
                # Dry-run output for already configured
                print(
                    f"no change: {target_str} already exists in "
                    f"_hosts/{host_file_name} (pointing to {dotfile_name})"
                )
                return ExitCode.SUCCESS

            if existing_target == target_str:
                # Same target
                if is_deployed:
                    warning(f"{dotfile_name} already deployed to {existing_target}")
                else:
                    warning(
                        f"{dotfile_name} already configured for host but not deployed; "
                        "run 'dotf deploy'"
                    )
            else:
                # Different target
                if is_deployed:
                    warning(
                        f"{dotfile_name} already configured for host and deployed to "
                        f"different location {existing_target}"
                    )
                else:
                    warning(
                        f"{dotfile_name} already configured for host, pointing to "
                        f"different location {existing_target}, but not deployed"
                    )

            return ExitCode.SUCCESS_WITH_WARNINGS

        # Not in host file - add it
        if dry_run:
            print(
                f"add mapping to _hosts/{host_file_name} and deploy: "
                f"{target_str} -> {dotfile_name}"
            )
            return ExitCode.SUCCESS

        # Add to host file
        try:
            host_file.add_installed_path(dotfile_name, target_str)
            host_file.save(host_file_path)
        except (HostFileValidationError, OSError) as e:
            error(f"failed to update host file: {e}")
            if isinstance(e, OSError):
                return ExitCode.IO_ERROR
            return e.exit_code

        verbose(f"configured: {dotfile_name} -> {target_str}", is_verbose)

        # Deploy unless --no-deploy is specified
        if no_deploy:
            if ctx.has_warnings:
                return ExitCode.SUCCESS_WITH_WARNINGS
            return ExitCode.SUCCESS

        # Deploy the single path
        success, had_warning, exit_code = _deploy_single_path(
            dotfile_name=dotfile_name,
            target_str=target_str,
            repo=repo,
            home=home,
            host_file_name=host_file_name,
            is_verbose=False,  # We'll handle verbose output ourselves
            dry_run=False,
        )

        if not success:
            # Deployment failed with an error
            assert exit_code is not None
            return exit_code

        # Show verbose output for successful link
        expanded_target = expand_path(target_str)
        target_path = Path(expanded_target)
        display_target = _format_path_for_display(target_path, home)
        if target_path.is_symlink():
            verbose(f"linked: {display_target} -> {dotfile_name}", is_verbose)

        if ctx.has_warnings or had_warning:
            return ExitCode.SUCCESS_WITH_WARNINGS

        return ExitCode.SUCCESS
