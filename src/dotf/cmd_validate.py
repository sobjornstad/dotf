"""Validate command implementation for dotf."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from dotf.exitcodes import ExitCode
from dotf.hostfile import HostFile, HostFileParseError, HostFileValidationError
from dotf.output import error, output_context, verbose, warning
from dotf.paths import expand_path
from dotf.repo import find_repository, RepositoryError

if TYPE_CHECKING:
    from argparse import Namespace


class ValidationResult:
    """Tracks validation errors and warnings for a host file."""

    def __init__(self, host_file_name: str) -> None:
        self.host_file_name = host_file_name
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def add_error(self, msg: str) -> None:
        """Add a validation error."""
        self.errors.append(msg)

    def add_warning(self, msg: str) -> None:
        """Add a validation warning."""
        self.warnings.append(msg)

    @property
    def has_errors(self) -> bool:
        return len(self.errors) > 0

    @property
    def has_warnings(self) -> bool:
        return len(self.warnings) > 0


def _check_dotfile_exists_in_repo(
    dotfile_name: str,
    repo: Path,
    result: ValidationResult,
) -> bool:
    """Check if a dotfile exists in the repository.

    Returns True if it exists, False otherwise.
    """
    dotfile_path = repo / dotfile_name
    if not dotfile_path.exists():
        result.add_error(
            f"{result.host_file_name} references missing {dotfile_name}"
        )
        return False
    return True


def _check_dotfile_not_symlink(
    dotfile_name: str,
    repo: Path,
    result: ValidationResult,
) -> bool:
    """Check if a dotfile in the repository is not a symlink.

    Returns True if it's not a symlink, False if it is.
    """
    dotfile_path = repo / dotfile_name
    if dotfile_path.is_symlink():
        result.add_error(
            f"{dotfile_name}: dotfiles in the repository may not be symlinks"
        )
        return False
    return True


def _check_dotfile_name_prefix(
    dotfile_name: str,
    result: ValidationResult,
) -> bool:
    """Check if a dotfile name has a valid prefix (not _ or .).

    Returns True if valid, False otherwise.
    """
    if dotfile_name.startswith("_") or dotfile_name.startswith("."):
        result.add_error(
            f"{result.host_file_name} references {dotfile_name}: "
            "dotfile names may not begin with . or _"
        )
        return False
    return True


def _check_duplicate_targets(
    installed_paths: dict[str, str],
    result: ValidationResult,
) -> bool:
    """Check for duplicate target paths.

    Returns True if no duplicates, False if duplicates found.
    """
    # Expand all paths and map them to their dotfile names
    expanded_targets: dict[str, list[str]] = {}
    for dotfile_name, target in installed_paths.items():
        expanded = expand_path(target)
        if expanded not in expanded_targets:
            expanded_targets[expanded] = []
        expanded_targets[expanded].append(dotfile_name)

    has_duplicates = False
    for target, dotfile_names in expanded_targets.items():
        if len(dotfile_names) > 1:
            # Report error for the first pair found
            result.add_error(
                f"{result.host_file_name} deploys both {dotfile_names[0]} and "
                f"{dotfile_names[1]} to the same path; please check and update "
                "your mappings"
            )
            has_duplicates = True

    return not has_duplicates


def _check_overlapping_directories(
    installed_paths: dict[str, str],
    result: ValidationResult,
) -> bool:
    """Check for overlapping directory paths.

    A mapping is invalid if one dotfile deploys to a parent directory
    of another dotfile's target.

    Returns True if no overlaps, False if overlaps found.
    """
    # Expand all paths
    expanded: list[tuple[str, str]] = []
    for dotfile_name, target in installed_paths.items():
        expanded_target = expand_path(target)
        expanded.append((dotfile_name, expanded_target))

    has_overlaps = False

    # Check each pair
    for i, (name1, path1) in enumerate(expanded):
        for name2, path2 in expanded[i + 1 :]:
            # Skip if same path (handled by duplicate check)
            if path1 == path2:
                continue

            # Check if one is a subdirectory of the other
            # Using string comparison with trailing slash for safety
            # Note: expand_path() already handles ~ expansion
            path1_str = path1.rstrip("/") + "/"
            path2_str = path2.rstrip("/") + "/"

            if path2_str.startswith(path1_str):
                # path2 is under path1
                result.add_error(
                    f"{result.host_file_name} deploys {name2} to a subdirectory "
                    f"of the deploy target of {name1}, which is illegal; "
                    "please check and update your mappings"
                )
                has_overlaps = True
            elif path1_str.startswith(path2_str):
                # path1 is under path2
                result.add_error(
                    f"{result.host_file_name} deploys {name1} to a subdirectory "
                    f"of the deploy target of {name2}, which is illegal; "
                    "please check and update your mappings"
                )
                has_overlaps = True

    return not has_overlaps


def _check_case_sensitivity(
    dotfile_names: list[str],
    result: ValidationResult,
) -> bool:
    """Check for dotfile names that differ only in case.

    Returns True if no case conflicts, False if conflicts found.
    """
    # Build a map of lowercase names to original names
    lowercase_map: dict[str, list[str]] = {}
    for name in dotfile_names:
        lower = name.lower()
        if lower not in lowercase_map:
            lowercase_map[lower] = []
        lowercase_map[lower].append(name)

    has_conflicts = False
    for lower, names in lowercase_map.items():
        if len(names) > 1:
            # Found names that differ only in case
            # Report warning with all conflicting names
            other_names = ", ".join(names[1:])
            result.add_warning(
                f"{result.host_file_name} references {names[0]}: "
                f"dotfile name differs only in case from {other_names}; "
                "cross-platform incompatibilities may result"
            )
            has_conflicts = True

    return not has_conflicts


def validate_host_file(
    host_file_path: Path,
    repo: Path,
) -> ValidationResult:
    """Validate a single host file.

    Args:
        host_file_path: Path to the host file.
        repo: Path to the repository.

    Returns:
        ValidationResult with any errors and warnings found.
    """
    result = ValidationResult(host_file_path.name)

    # Try to load the host file
    try:
        host_file = HostFile.load(host_file_path)
    except HostFileParseError as e:
        result.add_error(f"failed to parse {host_file_path.name}: {e}")
        return result
    except HostFileValidationError as e:
        result.add_error(str(e))
        return result

    installed_paths = host_file.installed_paths
    silenced_paths = host_file.silenced_paths

    # Collect all dotfile names for case sensitivity check
    all_dotfile_names = list(installed_paths.keys()) + silenced_paths

    # Check each installed path
    for dotfile_name in installed_paths:
        # Check dotfile name prefix
        _check_dotfile_name_prefix(dotfile_name, result)

        # Check dotfile exists in repo
        if _check_dotfile_exists_in_repo(dotfile_name, repo, result):
            # Only check symlink if file exists
            _check_dotfile_not_symlink(dotfile_name, repo, result)

    # Check each silenced path
    for dotfile_name in silenced_paths:
        # Check dotfile name prefix (silenced paths have same rules)
        _check_dotfile_name_prefix(dotfile_name, result)

        # Check silenced path exists in repo
        dotfile_path = repo / dotfile_name
        if not dotfile_path.exists():
            result.add_error(
                f"{result.host_file_name} lists {dotfile_name} as a silenced "
                "path, but it does not exist in the repository"
            )
        else:
            # Check silenced path is not a symlink (same rule as installed_paths)
            _check_dotfile_not_symlink(dotfile_name, repo, result)

    # Check for duplicate targets
    _check_duplicate_targets(installed_paths, result)

    # Check for overlapping directories
    _check_overlapping_directories(installed_paths, result)

    # Check for case sensitivity issues
    _check_case_sensitivity(all_dotfile_names, result)

    return result


def list_host_files(repo: Path) -> list[Path]:
    """List all host files in the repository.

    Args:
        repo: Path to the repository.

    Returns:
        List of paths to host files.
    """
    hosts_dir = repo / "_hosts"
    if not hosts_dir.is_dir():
        return []

    return sorted(
        p for p in hosts_dir.iterdir()
        if p.is_file() and p.suffix == ".toml"
    )


def run_validate(
    repo: Path,
    hostname: str | None,
    username: str | None,
    is_verbose: bool,
) -> int:
    """Run the validate command.

    Args:
        repo: Path to the repository.
        hostname: Hostname to validate (None for all hosts).
        username: Username to validate (None for all users).
        is_verbose: Whether to print verbose output.

    Returns:
        Exit code.
    """
    hosts_dir = repo / "_hosts"

    # Check if _hosts directory exists
    if not hosts_dir.is_dir():
        error("no _hosts directory in dotfiles repository (try 'dotf add')")
        return ExitCode.VALIDATION_FAILED

    with output_context() as ctx:
        # Determine which files to validate
        if hostname is not None and username is not None:
            # Validate single host file
            from dotf.repo import get_host_file_path

            host_file_path = get_host_file_path(repo, hostname, username)
            if not host_file_path.exists():
                error(f"host file not found: {host_file_path.name}")
                return ExitCode.HOST_FILE_NOT_FOUND

            host_files = [host_file_path]
        else:
            # Validate all host files
            host_files = list_host_files(repo)

            if not host_files:
                error("no host files in dotfiles repository (try 'dotf add')")
                return ExitCode.VALIDATION_FAILED

        # Validate each file
        has_errors = False
        has_warnings = False

        for host_file_path in host_files:
            result = validate_host_file(host_file_path, repo)

            # Output errors
            for err in result.errors:
                error(err)
                has_errors = True

            # Output warnings
            for warn in result.warnings:
                warning(warn)
                has_warnings = True

        if has_errors:
            return ExitCode.VALIDATION_FAILED

        # Print success message
        if len(host_files) == 1:
            verbose(f"valid: {host_files[0].name}", is_verbose)
        else:
            verbose(f"valid: {len(host_files)} host file(s)", is_verbose)

        if has_warnings or ctx.has_warnings:
            return ExitCode.SUCCESS_WITH_WARNINGS

        return ExitCode.SUCCESS


def cmd_validate(args: Namespace) -> int:
    """Handle the validate subcommand.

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

    return run_validate(
        repo=repo,
        hostname=args.hostname,
        username=args.username,
        is_verbose=args.verbose,
    )
