"""Implementation of the status command."""

from __future__ import annotations

import getpass
import os
import socket
from pathlib import Path
from typing import TYPE_CHECKING

from dotf.exitcodes import ExitCode
from dotf.hostfile import HostFile, HostFileParseError
from dotf.output import error
from dotf.paths import InvalidNameError, expand_path, find_dotfile_locations, format_path_for_display
from dotf.repo import (
    RepositoryError,
    find_repository,
    get_host_file_path,
    get_missing_expected_paths,
    list_dotfiles,
    load_repo_config,
)

if TYPE_CHECKING:
    from argparse import Namespace


class DotfileStatus:
    """Represents the status of a single dotfile."""

    DEPLOYED = "Deployed"
    CONFLICT = "Conflict"
    MISSING = "Missing "  # Extra space for alignment
    NOT_USED = "Not Used"
    EXPECTED = "Expected"

    # ANSI color codes
    GREEN = "\033[32m"
    RED = "\033[31m"
    RESET = "\033[0m"

    def __init__(
        self,
        dotfile_name: str,
        status: str,
        target_path: str | None = None,
        in_host_file: bool = False,
        extra_info: str | None = None,
    ) -> None:
        """Initialize a dotfile status.

        Args:
            dotfile_name: Name of the dotfile in the repository.
            status: One of DEPLOYED, CONFLICT, MISSING, NOT_USED.
            target_path: The target path where the dotfile should be installed.
            in_host_file: Whether the dotfile is in the host file's installed_paths.
            extra_info: Additional context information.
        """
        self.dotfile_name = dotfile_name
        self.status = status
        self.target_path = target_path
        self.in_host_file = in_host_file
        self.extra_info = extra_info

    def format(self) -> str:
        """Format the status for display.

        Returns:
            Formatted status string.
        """
        if self.status == self.DEPLOYED:
            # [Deployed] bashrc == ~/.bashrc
            return f"{self.GREEN}[{self.status}]{self.RESET} {self.dotfile_name} == {self.target_path}"
        elif self.status == self.CONFLICT:
            # [Conflict] vimrc != ~/.vimrc (conflicting file, install requested)
            # [Conflict] vimrc != ~/.vimrc (conflicting file, install not requested)
            install_status = (
                "install requested" if self.in_host_file else "install not requested"
            )
            return f"{self.RED}[{self.status}]{self.RESET} {self.dotfile_name} != {self.target_path} (conflicting file, {install_status})"
        elif self.status == self.MISSING:
            # [Missing ] vimrc ?? (not in filesystem, install requested)
            return f"{self.RED}[{self.status}]{self.RESET} {self.dotfile_name} ?? (not in filesystem, install requested)"
        elif self.status == self.EXPECTED:
            # [Expected] vimrc (not in host file)
            return f"{self.RED}[{self.status}]{self.RESET} {self.dotfile_name} (not in host file)"
        else:  # NOT_USED
            # [Not Used] vimrc
            return f"{self.RED}[{self.status}]{self.RESET} {self.dotfile_name}"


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


def _get_dotfile_status(
    dotfile_name: str,
    repo: Path,
    home: Path,
    installed_paths: dict[str, str],
) -> DotfileStatus:
    """Determine the status of a single dotfile.

    Args:
        dotfile_name: Name of the dotfile in the repository.
        repo: Path to the repository.
        home: Path to the home directory.
        installed_paths: The installed_paths from the host file.

    Returns:
        A DotfileStatus object.
    """
    in_host_file = dotfile_name in installed_paths

    if in_host_file:
        # Get the configured target path from host file
        target_str = installed_paths[dotfile_name]
        expanded_target = expand_path(target_str)
        target_path = Path(expanded_target)
        display_path = target_str  # Use the original unexpanded for display

        # Check if the symlink exists and is correct
        if target_path.is_symlink():
            if _is_symlink_to_repo_dotfile(target_path, dotfile_name, repo):
                return DotfileStatus(
                    dotfile_name,
                    DotfileStatus.DEPLOYED,
                    target_path=display_path,
                    in_host_file=True,
                )
            else:
                # Symlink exists but points elsewhere
                return DotfileStatus(
                    dotfile_name,
                    DotfileStatus.CONFLICT,
                    target_path=display_path,
                    in_host_file=True,
                )
        elif target_path.exists():
            # File/directory exists but is not a symlink
            return DotfileStatus(
                dotfile_name,
                DotfileStatus.CONFLICT,
                target_path=display_path,
                in_host_file=True,
            )
        else:
            # Doesn't exist at all
            return DotfileStatus(
                dotfile_name,
                DotfileStatus.MISSING,
                target_path=display_path,
                in_host_file=True,
            )
    else:
        # Not in host file - search using freeze's algorithm
        locations = find_dotfile_locations(dotfile_name, home)

        if not locations:
            # Not found anywhere
            return DotfileStatus(
                dotfile_name,
                DotfileStatus.NOT_USED,
                in_host_file=False,
            )

        # Found at least one location - check if it's a correct symlink
        # For multiple matches, we'll use the first one for status
        location = locations[0]
        display_path = format_path_for_display(location, home)

        if _is_symlink_to_repo_dotfile(location, dotfile_name, repo):
            # It's deployed but not in host file - treat as deployed
            return DotfileStatus(
                dotfile_name,
                DotfileStatus.DEPLOYED,
                target_path=display_path,
                in_host_file=False,
            )
        else:
            # File exists but is not a symlink to the repo
            return DotfileStatus(
                dotfile_name,
                DotfileStatus.CONFLICT,
                target_path=display_path,
                in_host_file=False,
            )


def cmd_status(args: Namespace) -> int:
    """Show status of dotfiles.

    Displays the status of each dotfile in the repository, comparing against
    the host file configuration and filesystem state. The status command always
    produces output (unlike other commands that are silent on success).

    Args:
        args: Parsed command-line arguments.

    Returns:
        Exit code.
    """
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
    try:
        host_file_path = get_host_file_path(repo, hostname, username)
    except InvalidNameError as e:
        error(str(e))
        return e.exit_code

    # Check if host file exists
    if not host_file_path.exists():
        error(
            f"no host file for {hostname} and {username}; "
            f"create '{host_file_path.name}' in '_hosts' or run 'dotf freeze'"
        )
        return ExitCode.HOST_FILE_NOT_FOUND

    # Load host file
    try:
        host_file = HostFile.load(host_file_path)
    except HostFileParseError as e:
        error(str(e))
        return ExitCode.CONFIG_PARSE_ERROR

    installed_paths = host_file.installed_paths
    silenced_paths = set(host_file.silenced_paths)

    # Load repo config for expected_paths
    try:
        repo_config = load_repo_config(repo)
    except RepositoryError as e:
        error(str(e))
        return e.exit_code

    expected_paths = set(repo_config.get("expected_paths", []))

    # Use expanduser to get home directory
    home = Path(os.path.expanduser("~"))

    # Determine which dotfiles to check
    all_dotfiles = list_dotfiles(repo)

    if args.dotfile_names:
        # Check only specific dotfiles
        dotfiles_to_check = args.dotfile_names
        # Verify they exist in the repository
        for df_name in dotfiles_to_check:
            if df_name not in all_dotfiles:
                error(f"{df_name} not found in repository")
                return ExitCode.PATH_NOT_FOUND
    else:
        # Check all dotfiles
        dotfiles_to_check = all_dotfiles

    # Collect statuses
    statuses: list[DotfileStatus] = []
    has_issues = False

    for dotfile_name in sorted(dotfiles_to_check):
        status = _get_dotfile_status(
            dotfile_name, repo, home, installed_paths
        )

        # Skip NOT_USED unless -a is specified or specific dotfiles were requested
        if (
            status.status == DotfileStatus.NOT_USED
            and not args.show_all
            and not args.dotfile_names
        ):
            continue

        statuses.append(status)

        # Track if there are any issues
        if status.status in (DotfileStatus.CONFLICT, DotfileStatus.MISSING):
            has_issues = True

    # Add [Expected] entries for expected_paths not in host file
    # Only show [Expected] for paths that exist in the repo
    all_dotfiles_set = set(all_dotfiles)
    for expected in get_missing_expected_paths(
        expected_paths, installed_paths, silenced_paths
    ):
        if expected in all_dotfiles_set:
            statuses.append(
                DotfileStatus(expected, DotfileStatus.EXPECTED, in_host_file=False)
            )
            has_issues = True

    # Sort statuses by dotfile name for consistent output
    statuses.sort(key=lambda s: s.dotfile_name)

    # Output statuses (status always produces output)
    for status in statuses:
        print(status.format())

    if has_issues:
        return ExitCode.SUCCESS_WITH_WARNINGS

    return ExitCode.SUCCESS
