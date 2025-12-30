"""Tests for the CLI skeleton."""

from __future__ import annotations

import os
from pathlib import Path

from pyfakefs.fake_filesystem import FakeFilesystem

from dotf import __version__
from dotf.exitcodes import ExitCode
from tests.conftest import DotfTestEnv


def test_version_flag(env: DotfTestEnv) -> None:
    """Test that dotf --version prints version and exits 0."""
    exit_code, stdout, stderr = env.run_dotf("--version")

    assert exit_code == ExitCode.SUCCESS
    assert f"dotf {__version__}" in stdout
    assert stderr == ""


def test_version_flag_short(env: DotfTestEnv) -> None:
    """Test that dotf -V also prints version."""
    exit_code, stdout, stderr = env.run_dotf("-V")

    assert exit_code == ExitCode.SUCCESS
    assert f"dotf {__version__}" in stdout
    assert stderr == ""


def test_help_flag(env: DotfTestEnv) -> None:
    """Test that dotf --help shows help and exits 0."""
    exit_code, stdout, stderr = env.run_dotf("--help")

    assert exit_code == ExitCode.SUCCESS
    assert "usage:" in stdout.lower() or "dotf" in stdout
    assert "freeze" in stdout
    assert "deploy" in stdout
    assert "add" in stdout
    assert "use" in stdout
    assert "validate" in stdout
    assert "status" in stdout
    assert stderr == ""


def test_help_flag_short(env: DotfTestEnv) -> None:
    """Test that dotf -h also shows help."""
    exit_code, stdout, stderr = env.run_dotf("-h")

    assert exit_code == ExitCode.SUCCESS
    assert "usage:" in stdout.lower() or "dotf" in stdout


def test_no_command_shows_help(env: DotfTestEnv) -> None:
    """Test that running dotf with no command shows help."""
    exit_code, stdout, stderr = env.run_dotf()

    assert exit_code == ExitCode.SUCCESS
    assert "usage:" in stdout.lower() or "dotf" in stdout


def test_subcommand_help_freeze(env: DotfTestEnv) -> None:
    """Test that dotf freeze --help shows freeze help."""
    exit_code, stdout, stderr = env.run_dotf("freeze", "--help")

    assert exit_code == ExitCode.SUCCESS
    assert "freeze" in stdout.lower()
    # freeze uses -h for hostname, so help is --help only
    assert "-h" in stdout or "HOSTNAME" in stdout
    assert "-u" in stdout or "USERNAME" in stdout
    assert stderr == ""


def test_subcommand_help_deploy(env: DotfTestEnv) -> None:
    """Test that dotf deploy --help shows deploy help."""
    exit_code, stdout, stderr = env.run_dotf("deploy", "--help")

    assert exit_code == ExitCode.SUCCESS
    assert "deploy" in stdout.lower()
    assert "--dry-run" in stdout or "-n" in stdout
    assert stderr == ""


def test_subcommand_help_add(env: DotfTestEnv) -> None:
    """Test that dotf add --help shows add help."""
    exit_code, stdout, stderr = env.run_dotf("add", "--help")

    assert exit_code == ExitCode.SUCCESS
    assert "add" in stdout.lower()
    assert "FILENAME" in stdout
    assert "--dotfile-name" in stdout or "-d" in stdout


def test_subcommand_help_use(env: DotfTestEnv) -> None:
    """Test that dotf use --help shows use help."""
    exit_code, stdout, stderr = env.run_dotf("use", "--help")

    assert exit_code == ExitCode.SUCCESS
    assert "use" in stdout.lower()
    assert "DOTFILE_NAME" in stdout
    assert "--target" in stdout or "-s" in stdout
    assert "--no-deploy" in stdout


def test_subcommand_help_validate(env: DotfTestEnv) -> None:
    """Test that dotf validate --help shows validate help."""
    exit_code, stdout, stderr = env.run_dotf("validate", "--help")

    assert exit_code == ExitCode.SUCCESS
    assert "validate" in stdout.lower()


def test_subcommand_help_status(env: DotfTestEnv) -> None:
    """Test that dotf status --help shows status help."""
    exit_code, stdout, stderr = env.run_dotf("status", "--help")

    assert exit_code == ExitCode.SUCCESS
    assert "status" in stdout.lower()
    assert "--all" in stdout or "-a" in stdout


def test_harness_creates_files(env: DotfTestEnv) -> None:
    """Test that the harness can create and read files correctly."""
    # Create a file in the fake filesystem
    test_path = env.home / "test_file.txt"
    env.create_file(test_path, "test content")

    # Verify it exists
    assert env.exists(test_path)

    # Verify we can read it back
    content = env.read_file(test_path)
    assert content == "test content"


def test_harness_creates_symlinks(env: DotfTestEnv) -> None:
    """Test that the harness can create and read symlinks correctly."""
    # Create a file and a symlink to it
    target_path = env.repo / "myconfig"
    env.create_file(target_path, "config content")

    link_path = env.home / ".myconfig"
    env.create_symlink(link_path, target_path)

    # Verify the symlink exists and points to the right place
    assert env.exists(link_path)
    assert env.is_symlink(link_path)


def test_harness_home_directory(env: DotfTestEnv) -> None:
    """Test that the harness sets up the expected home directory."""
    assert env.home == Path("/home/testuser")
    assert env.repo == Path("/home/testuser/dotfiles")
    assert env.exists(env.home)
    assert env.exists(env.repo)


def test_harness_dotf_toml_exists(env: DotfTestEnv) -> None:
    """Test that the harness creates _dotf.toml in the repo."""
    assert env.exists(env.repo / "_dotf.toml")


def test_verbose_flag_propagates(env: DotfTestEnv) -> None:
    """Test that -v/--verbose flag is recognized."""
    # Run with verbose flag - stub commands should still work
    exit_code, stdout, stderr = env.run_dotf("-v", "deploy")

    assert exit_code == ExitCode.SUCCESS
    assert "not implemented" in stdout


def test_invalid_host_user_args_freeze(env: DotfTestEnv) -> None:
    """Test that -h without -u returns INVALID_ARGS for freeze."""
    exit_code, stdout, stderr = env.run_dotf("freeze", "-h", "myhost")

    assert exit_code == ExitCode.INVALID_ARGS
    assert "both -h and -u must be specified" in stderr


def test_invalid_host_user_args_add(env: DotfTestEnv) -> None:
    """Test that -u without -h returns INVALID_ARGS for add."""
    exit_code, stdout, stderr = env.run_dotf("add", "somefile", "-u", "myuser")

    assert exit_code == ExitCode.INVALID_ARGS
    assert "both -h and -u must be specified" in stderr


def test_valid_host_user_args_freeze(env: DotfTestEnv) -> None:
    """Test that -h with -u works for freeze."""
    # Create a dotfile and symlink for freeze to find
    env.create_file(env.repo / "bashrc", "# bash config")
    env.create_symlink("~/.bashrc", env.repo / "bashrc")

    exit_code, stdout, stderr = env.run_dotf(
        "freeze", "-h", "myhost", "-u", "myuser"
    )

    # Should succeed with a valid symlink to freeze
    assert exit_code == ExitCode.SUCCESS


def test_stub_commands_return_success(env: DotfTestEnv) -> None:
    """Test that stub commands print 'not implemented' and return SUCCESS."""
    # Commands without required positional args
    # Note: validate is fully implemented in Stage 4, freeze in Stage 5
    commands = [
        ["deploy"],
        ["status"],
    ]

    for cmd in commands:
        exit_code, stdout, stderr = env.run_dotf(*cmd)
        assert exit_code == ExitCode.SUCCESS, f"Command {cmd} failed"
        assert "not implemented" in stdout, f"Command {cmd} missing stub message"

    # Commands with required positional args
    env.create_file(env.home / ".testfile", "content")
    exit_code, stdout, stderr = env.run_dotf("add", str(env.home / ".testfile"))
    assert exit_code == ExitCode.SUCCESS
    assert "not implemented" in stdout

    exit_code, stdout, stderr = env.run_dotf("use", "testfile")
    assert exit_code == ExitCode.SUCCESS
    assert "not implemented" in stdout


def test_harness_isolation(fake_fs: FakeFilesystem) -> None:
    """Test that files created in fake_fs don't exist on real filesystem."""
    # Create a unique test path
    test_path = "/tmp/dotf_isolation_test_12345"

    # Create the file in fake filesystem
    fake_fs.create_file(test_path, contents="fake content")

    # Verify it exists in fake filesystem
    assert Path(test_path).exists()

    # Use pyfakefs pause() to temporarily access real filesystem
    fake_fs.pause()
    try:
        real_exists = os.path.exists(test_path)
    finally:
        fake_fs.resume()

    assert not real_exists, "File should not exist on real filesystem"


def test_add_requires_filename(env: DotfTestEnv) -> None:
    """Test that dotf add without FILENAME produces an error."""
    exit_code, stdout, stderr = env.run_dotf("add")

    assert exit_code == ExitCode.INVALID_ARGS
    assert "FILENAME" in stderr or "required" in stderr.lower()


def test_use_requires_dotfile_name(env: DotfTestEnv) -> None:
    """Test that dotf use without DOTFILE_NAME produces an error."""
    exit_code, stdout, stderr = env.run_dotf("use")

    assert exit_code == ExitCode.INVALID_ARGS
    assert "DOTFILE_NAME" in stderr or "required" in stderr.lower()


def test_invalid_subcommand(env: DotfTestEnv) -> None:
    """Test that an invalid subcommand produces an error."""
    exit_code, stdout, stderr = env.run_dotf("invalid_command")

    assert exit_code == ExitCode.INVALID_ARGS
    assert "invalid_command" in stderr or "invalid choice" in stderr.lower()


def test_version_on_subcommand(env: DotfTestEnv) -> None:
    """Test that --version on subcommands shows version."""
    subcommands = ["freeze", "deploy", "add", "use", "validate", "status"]

    for cmd in subcommands:
        exit_code, stdout, stderr = env.run_dotf(cmd, "--version")
        assert exit_code == ExitCode.SUCCESS, f"{cmd} --version failed"
        assert f"dotf {__version__}" in stdout, f"{cmd} --version missing version"


def test_harness_resolves_bare_tilde(env: DotfTestEnv) -> None:
    """Test that the harness resolves bare ~ correctly."""
    resolved = env._resolve_path("~")
    assert resolved == env.home

    resolved_with_slash = env._resolve_path("~/subdir")
    assert resolved_with_slash == env.home / "subdir"


def test_harness_cwd_parameter(env: DotfTestEnv) -> None:
    """Test that run_dotf respects the cwd parameter."""
    # This test verifies the cwd parameter is available
    # Actual CWD-based repo detection will be tested in Stage 2
    exit_code, stdout, stderr = env.run_dotf("--help", cwd=env.repo)
    assert exit_code == ExitCode.SUCCESS
