"""Implementation of the add command."""

from __future__ import annotations

import errno
import getpass
import os
import shutil
import socket
from pathlib import Path
from typing import TYPE_CHECKING

from dotf.exitcodes import ExitCode
from dotf.hostfile import HostFile, HostFileParseError, HostFileValidationError
from dotf.output import error, output_context, verbose, warning
from dotf.paths import InvalidNameError, make_relative_symlink
from dotf.repo import (
    RepositoryError,
    find_repository,
    get_host_file_path,
    list_dotfiles,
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


def _infer_dotfile_name(filename: str) -> str:
    """Infer a dotfile name from a filename.

    Takes the basename and strips leading dots.

    Args:
        filename: The filename to process.

    Returns:
        The inferred dotfile name.
    """
    # Get the basename (strip directory parts)
    basename = os.path.basename(filename)
    # Strip leading dots
    return basename.lstrip(".")


def _find_relative_symlinks_outside_dir(directory: Path) -> list[Path]:
    """Find relative symlinks within a directory that point outside of it.

    Args:
        directory: The directory to scan.

    Returns:
        List of symlink paths that point outside the directory.
    """
    problematic: list[Path] = []
    dir_resolved = directory.resolve()

    for root, dirs, files in os.walk(directory):
        root_path = Path(root)
        # Check all entries (both files and directories can be symlinks)
        for name in dirs + files:
            entry = root_path / name
            if entry.is_symlink():
                link_target = entry.readlink()
                # Only check relative symlinks
                if not link_target.is_absolute():
                    # Resolve the symlink target relative to the symlink location
                    resolved_target = (entry.parent / link_target).resolve()
                    # Check if target is outside the directory
                    try:
                        resolved_target.relative_to(dir_resolved)
                    except ValueError:
                        # Target is outside the directory
                        problematic.append(entry)

    return problematic


def _check_case_collision(
    dotfile_name: str, existing_dotfiles: list[str]
) -> str | None:
    """Check if dotfile_name differs from any existing dotfile only in case.

    Args:
        dotfile_name: The new dotfile name to check.
        existing_dotfiles: List of existing dotfile names.

    Returns:
        The existing dotfile name that differs only in case, or None.
    """
    lower_name = dotfile_name.lower()
    for existing in existing_dotfiles:
        if existing.lower() == lower_name and existing != dotfile_name:
            return existing
    return None


def cmd_add(args: Namespace) -> int:
    """Add a file or directory to the dotfiles repository.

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

        # Convert to absolute path without following symlinks
        source_path = Path(args.filename)
        if not source_path.is_absolute():
            cwd = os.getcwd()
            source_path = Path(cwd) / source_path
        # Normalize the path but don't follow symlinks
        source_path = Path(os.path.normpath(str(source_path)))

        home = Path(os.path.expanduser("~"))
        display_source = _format_path_for_display(source_path, home)

        # Determine the dotfile name
        if args.dotfile_name:
            dotfile_name = args.dotfile_name
        else:
            dotfile_name = _infer_dotfile_name(args.filename)

        # Check for empty dotfile name (edge case)
        if not dotfile_name:
            error(
                f"invalid dotfile name {dotfile_name!r} inferred from filename; "
                "please pick a valid dotfile name with -d"
            )
            return ExitCode.EDGE_CASE

        # Get host file path
        try:
            host_file_path = get_host_file_path(repo, hostname, username)
        except InvalidNameError as e:
            error(str(e))
            return e.exit_code

        host_file_name = host_file_path.name

        # Check if source file exists (or is a symlink)
        if not source_path.exists() and not source_path.is_symlink():
            error(f"{display_source} does not exist")
            return ExitCode.PATH_NOT_FOUND

        # Check if source is a symlink (must check BEFORE dotfile exists check)
        if source_path.is_symlink():
            dotfile_in_repo = (repo / dotfile_name).exists()
            if dotfile_in_repo:
                error(
                    f"{display_source} is a symlink; "
                    f"{dotfile_name} already exists in repository"
                )
            else:
                error(
                    f"{display_source} is a symlink; "
                    f"{dotfile_name} does not exist in repository"
                )
            return ExitCode.INVALID_SOURCE_TYPE

        # Check if dotfile already exists in repository
        dest_path = repo / dotfile_name
        if dest_path.exists():
            error(f"{dotfile_name} already exists in the dotfiles repository; not adding")
            return ExitCode.ALREADY_CONFIGURED

        # Check if dotfile is already configured in host file
        if host_file_path.exists():
            try:
                existing_host_file = HostFile.load(host_file_path)
                if dotfile_name in existing_host_file.installed_paths:
                    error(f"{dotfile_name} already exists in the dotfiles repository; not adding")
                    return ExitCode.ALREADY_CONFIGURED
            except (HostFileParseError, HostFileValidationError):
                # If we can't parse the host file, we'll catch this later when editing
                pass

        # Check for case-only collisions
        existing_dotfiles = list_dotfiles(repo)
        case_collision = _check_case_collision(dotfile_name, existing_dotfiles)
        if case_collision:
            warning(
                f"{dotfile_name} differs from existing {case_collision} only in case; "
                "cross-platform incompatibilities may result"
            )

        # Check for relative symlinks in directories that may break
        relative_symlinks: list[Path] = []
        if source_path.is_dir():
            relative_symlinks = _find_relative_symlinks_outside_dir(source_path)

        dry_run = args.dry_run
        is_verbose = args.verbose

        if dry_run:
            print(f"would move: {display_source} -> {dotfile_name}")
            print(f"would link: {display_source} -> {dotfile_name}")
            print(f"would update: _hosts/{host_file_name}")
            if ctx.has_warnings:
                return ExitCode.SUCCESS_WITH_WARNINGS
            return ExitCode.SUCCESS

        # Step 3: Move the file to the repository
        try:
            shutil.move(str(source_path), str(dest_path))
        except OSError as e:
            exit_code = _get_exit_code_for_oserror(e)
            error(f"failed to move {display_source} to {dotfile_name}: {e}")
            return exit_code

        # Step 4: Create symlink from original location to repository
        symlink_created = False
        try:
            make_relative_symlink(source_path, dest_path)
            symlink_created = True
        except OSError as e:
            error(f"failed to create symlink: {display_source} -> {dotfile_name} (rolling back)")
            # Rollback: move file back
            try:
                shutil.move(str(dest_path), str(source_path))
            except OSError:
                error("rollback failed! please check dotfiles repository for your config file")
                return ExitCode.IO_ERROR
            return _get_exit_code_for_oserror(e)

        # Step 5: Edit the host file
        try:
            # Create _hosts directory if needed
            hosts_dir = repo / "_hosts"
            hosts_dir.mkdir(exist_ok=True)

            # Load or create host file
            if host_file_path.exists():
                host_file = HostFile.load(host_file_path)
            else:
                # Create new host file with this entry
                host_file = HostFile.create(
                    installed_paths={dotfile_name: display_source}
                )
                host_file.save(host_file_path)
                # Print warning about relative symlinks after success
                if relative_symlinks:
                    rel_paths = "\n".join(str(p) for p in relative_symlinks)
                    warning(
                        f"{display_source} contains relative symlinks that may "
                        f"have been broken by this operation:\n{rel_paths}"
                    )
                verbose(f"added: {display_source} as {dotfile_name}", is_verbose)
                if ctx.has_warnings:
                    return ExitCode.SUCCESS_WITH_WARNINGS
                return ExitCode.SUCCESS

            # Add to existing host file
            host_file.add_installed_path(dotfile_name, display_source)
            host_file.save(host_file_path)

        except (HostFileParseError, HostFileValidationError, OSError) as e:
            error(f"failed to edit hosts file _hosts/{host_file_name} (rolling back)")
            # Rollback: remove symlink and move file back
            try:
                if symlink_created:
                    source_path.unlink()
                shutil.move(str(dest_path), str(source_path))
            except OSError:
                error("rollback failed! please check dotfiles repository for your config file")
                return ExitCode.IO_ERROR
            if isinstance(e, OSError):
                return _get_exit_code_for_oserror(e)
            return e.exit_code

        # Print warning about relative symlinks after success
        if relative_symlinks:
            rel_paths = "\n".join(str(p) for p in relative_symlinks)
            warning(
                f"{display_source} contains relative symlinks that may "
                f"have been broken by this operation:\n{rel_paths}"
            )

        verbose(f"added: {display_source} as {dotfile_name}", is_verbose)

        if ctx.has_warnings:
            return ExitCode.SUCCESS_WITH_WARNINGS

        return ExitCode.SUCCESS
