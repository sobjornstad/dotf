"""Command-line interface for dotf."""

from __future__ import annotations

import argparse
import sys
from typing import TYPE_CHECKING

from dotf import __version__
from dotf.exitcodes import ExitCode
from dotf.output import error

if TYPE_CHECKING:
    from argparse import Namespace


def create_parser() -> argparse.ArgumentParser:
    """Create the argument parser for dotf."""
    parser = argparse.ArgumentParser(
        prog="dotf",
        description="Manage dotfiles across machines",
        add_help=True,
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Print confirmation messages to stdout on success",
    )
    parser.add_argument(
        "-V", "--version",
        action="version",
        version=f"dotf {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", metavar="command")

    # freeze subcommand
    freeze_parser = subparsers.add_parser(
        "freeze",
        help="Capture existing symlinks into a new host file",
        description="Capture existing dotfile symlinks into a new host file",
        add_help=False,
    )
    freeze_parser.add_argument(
        "--help",
        action="help",
        help="Show this help message and exit",
    )
    freeze_parser.add_argument(
        "-V", "--version",
        action="version",
        version=f"dotf {__version__}",
    )
    freeze_parser.add_argument(
        "-h",
        dest="hostname",
        metavar="HOSTNAME",
        help="Hostname to use (default: current hostname)",
    )
    freeze_parser.add_argument(
        "-u",
        dest="username",
        metavar="USERNAME",
        help="Username to use (default: current username)",
    )

    # deploy subcommand
    deploy_parser = subparsers.add_parser(
        "deploy",
        help="Deploy symlinks from host file to filesystem",
        description="Deploy symlinks from host file to filesystem",
    )
    deploy_parser.add_argument(
        "-V", "--version",
        action="version",
        version=f"dotf {__version__}",
    )
    deploy_parser.add_argument(
        "-n", "--dry-run",
        action="store_true",
        dest="dry_run",
        help="Show what would be done without making changes",
    )

    # add subcommand
    add_parser = subparsers.add_parser(
        "add",
        help="Add a file to the dotfiles repository",
        description="Add a file or directory to the dotfiles repository",
        add_help=False,
    )
    add_parser.add_argument(
        "--help",
        action="help",
        help="Show this help message and exit",
    )
    add_parser.add_argument(
        "-V", "--version",
        action="version",
        version=f"dotf {__version__}",
    )
    add_parser.add_argument(
        "filename",
        metavar="FILENAME",
        help="File or directory to add",
    )
    add_parser.add_argument(
        "-d", "--dotfile-name",
        dest="dotfile_name",
        metavar="DOTFILE_NAME",
        help="Name to use in the repository (default: inferred from filename)",
    )
    add_parser.add_argument(
        "-h",
        dest="hostname",
        metavar="HOSTNAME",
        help="Hostname to use (default: current hostname)",
    )
    add_parser.add_argument(
        "-u",
        dest="username",
        metavar="USERNAME",
        help="Username to use (default: current username)",
    )
    add_parser.add_argument(
        "-n", "--dry-run",
        action="store_true",
        dest="dry_run",
        help="Show what would be done without making changes",
    )

    # use subcommand
    use_parser = subparsers.add_parser(
        "use",
        help="Add a dotfile to the host file and deploy it",
        description="Add a dotfile to the host file and deploy it",
        add_help=False,
    )
    use_parser.add_argument(
        "--help",
        action="help",
        help="Show this help message and exit",
    )
    use_parser.add_argument(
        "-V", "--version",
        action="version",
        version=f"dotf {__version__}",
    )
    use_parser.add_argument(
        "dotfile_name",
        metavar="DOTFILE_NAME",
        help="Name of the dotfile in the repository",
    )
    use_parser.add_argument(
        "-s", "--target",
        dest="target",
        metavar="TARGET",
        help="Target path for the symlink (default: ~/.DOTFILE_NAME)",
    )
    use_parser.add_argument(
        "-h",
        dest="hostname",
        metavar="HOSTNAME",
        help="Hostname to use (default: current hostname)",
    )
    use_parser.add_argument(
        "-u",
        dest="username",
        metavar="USERNAME",
        help="Username to use (default: current username)",
    )
    use_parser.add_argument(
        "--no-deploy",
        action="store_true",
        dest="no_deploy",
        help="Add to host file without deploying",
    )
    use_parser.add_argument(
        "-n", "--dry-run",
        action="store_true",
        dest="dry_run",
        help="Show what would be done without making changes",
    )

    # validate subcommand
    validate_parser = subparsers.add_parser(
        "validate",
        help="Validate host files",
        description="Validate host files for correctness",
        add_help=False,
    )
    validate_parser.add_argument(
        "--help",
        action="help",
        help="Show this help message and exit",
    )
    validate_parser.add_argument(
        "-V", "--version",
        action="version",
        version=f"dotf {__version__}",
    )
    validate_parser.add_argument(
        "-h",
        dest="hostname",
        metavar="HOSTNAME",
        help="Hostname to validate (default: all hosts)",
    )
    validate_parser.add_argument(
        "-u",
        dest="username",
        metavar="USERNAME",
        help="Username to validate (default: all users)",
    )

    # status subcommand
    status_parser = subparsers.add_parser(
        "status",
        help="Show status of dotfiles",
        description="Show status of dotfiles",
    )
    status_parser.add_argument(
        "-V", "--version",
        action="version",
        version=f"dotf {__version__}",
    )
    status_parser.add_argument(
        "-a", "--all",
        action="store_true",
        dest="show_all",
        help="Show all dotfiles including unused ones",
    )
    status_parser.add_argument(
        "dotfile_names",
        nargs="*",
        metavar="DOTFILE_NAME",
        help="Specific dotfile names to check (default: all)",
    )

    return parser


def validate_host_user_args(args: Namespace) -> bool:
    """Validate that -h and -u are specified together.

    Returns True if valid, False otherwise.
    """
    hostname = getattr(args, "hostname", None)
    username = getattr(args, "username", None)

    if (hostname is None) != (username is None):
        error("both -h and -u must be specified together, or neither")
        return False
    return True


def cmd_freeze(args: Namespace) -> int:
    """Handle the freeze subcommand."""
    if not validate_host_user_args(args):
        return ExitCode.INVALID_ARGS

    from dotf.cmd_freeze import cmd_freeze as freeze_impl

    return freeze_impl(args)


def cmd_deploy(args: Namespace) -> int:
    """Handle the deploy subcommand."""
    from dotf.cmd_deploy import cmd_deploy as deploy_impl

    return deploy_impl(args)


def cmd_add(args: Namespace) -> int:
    """Handle the add subcommand."""
    if not validate_host_user_args(args):
        return ExitCode.INVALID_ARGS

    from dotf.cmd_add import cmd_add as add_impl

    return add_impl(args)


def cmd_use(args: Namespace) -> int:
    """Handle the use subcommand."""
    if not validate_host_user_args(args):
        return ExitCode.INVALID_ARGS

    from dotf.cmd_use import cmd_use as use_impl

    return use_impl(args)


def cmd_validate(args: Namespace) -> int:
    """Handle the validate subcommand."""
    if not validate_host_user_args(args):
        return ExitCode.INVALID_ARGS

    from dotf.cmd_validate import cmd_validate as validate_impl

    return validate_impl(args)


def cmd_status(args: Namespace) -> int:
    """Handle the status subcommand."""
    from dotf.cmd_status import cmd_status as status_impl

    return status_impl(args)


def main(argv: list[str] | None = None) -> int:
    """Main entry point for dotf CLI.

    Args:
        argv: Command-line arguments (defaults to sys.argv[1:]).

    Returns:
        Exit code.
    """
    try:
        parser = create_parser()
        args = parser.parse_args(argv)

        if args.command is None:
            parser.print_help()
            return ExitCode.SUCCESS

        handlers = {
            "freeze": cmd_freeze,
            "deploy": cmd_deploy,
            "add": cmd_add,
            "use": cmd_use,
            "validate": cmd_validate,
            "status": cmd_status,
        }

        handler = handlers.get(args.command)
        if handler is None:
            parser.print_help()
            return ExitCode.INVALID_ARGS

        return handler(args)

    except SystemExit as e:
        # argparse raises SystemExit for --help, --version, and errors
        if isinstance(e.code, int):
            return e.code
        return ExitCode.SUCCESS if e.code is None else ExitCode.INVALID_ARGS

    except Exception as e:
        error(f"unhandled exception: {e}")
        return ExitCode.UNHANDLED_EXCEPTION


if __name__ == "__main__":
    sys.exit(main())
