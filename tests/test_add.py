"""Tests for the add command."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING
from unittest import mock

import pytest

from dotf.exitcodes import ExitCode

if TYPE_CHECKING:
    from tests.conftest import DotfTestEnv


class TestAddBasic:
    """Tests for basic add functionality."""

    def test_add_regular_file(self, env: DotfTestEnv) -> None:
        """Adding a regular file moves it, creates symlink, updates host file."""
        # Create a file to add
        source = env.create_file("~/.bashrc", "# my bashrc config\n")

        # Run add command
        exit_code, stdout, stderr = env.run_dotf(
            "-v", "add", str(source), cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS
        assert "added: ~/.bashrc as bashrc" in stdout
        assert stderr == ""

        # File should be moved to repository
        assert env.exists(env.repo / "bashrc")
        assert env.read_file(env.repo / "bashrc") == "# my bashrc config\n"

        # Original location should be a symlink
        assert env.is_symlink(source)
        # Symlink should point to the repo file (relative)
        resolved = source.resolve()
        assert resolved == (env.repo / "bashrc").resolve()

        # Host file should be created
        host_file = env.repo / "_hosts" / "testhost.testuser.toml"
        assert env.exists(host_file)
        content = env.read_file(host_file)
        assert 'bashrc = "~/.bashrc"' in content

    def test_add_directory(self, env: DotfTestEnv) -> None:
        """Adding a directory moves it, creates symlink, updates host file."""
        # Create a directory with files
        config_dir = env.create_dir("~/.myconfig")
        env.create_file("~/.myconfig/settings.json", '{"key": "value"}')
        env.create_file("~/.myconfig/theme.json", '{"color": "blue"}')

        # Run add command
        exit_code, stdout, stderr = env.run_dotf(
            "-v", "add", str(config_dir), cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS
        assert "added: ~/.myconfig as myconfig" in stdout
        assert stderr == ""

        # Directory should be moved to repository
        assert env.is_dir(env.repo / "myconfig")
        assert env.exists(env.repo / "myconfig" / "settings.json")
        assert env.exists(env.repo / "myconfig" / "theme.json")

        # Original location should be a symlink
        assert env.is_symlink(config_dir)

        # Host file should be created
        host_file = env.repo / "_hosts" / "testhost.testuser.toml"
        assert env.exists(host_file)
        content = env.read_file(host_file)
        assert 'myconfig = "~/.myconfig"' in content

    def test_add_with_custom_dotfile_name(self, env: DotfTestEnv) -> None:
        """Adding a file with -d uses the custom dotfile name."""
        source = env.create_file("~/.zshrc", "# zsh config\n")

        exit_code, stdout, stderr = env.run_dotf(
            "-v", "add", str(source), "-d", "zsh_config", cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS
        assert "added: ~/.zshrc as zsh_config" in stdout

        # File should be in repo with custom name
        assert env.exists(env.repo / "zsh_config")
        assert not env.exists(env.repo / "zshrc")

        # Host file should have custom name
        host_file = env.repo / "_hosts" / "testhost.testuser.toml"
        content = env.read_file(host_file)
        assert 'zsh_config = "~/.zshrc"' in content

    def test_add_strips_leading_dots(self, env: DotfTestEnv) -> None:
        """Dotfile name inferred from filename has leading dots stripped."""
        source = env.create_file("~/.bashrc", "# config\n")

        exit_code, _, _ = env.run_dotf("-v", "add", str(source), cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS
        assert env.exists(env.repo / "bashrc")  # Not .bashrc

    def test_add_to_existing_host_file(self, env: DotfTestEnv) -> None:
        """Adding a file appends to existing host file."""
        # Create existing host file
        env.create_host_file(
            "testhost", "testuser", {"vimrc": "~/.vimrc"}
        )
        env.create_file(env.repo / "vimrc", "vim config")

        # Create file to add
        source = env.create_file("~/.bashrc", "bash config")

        exit_code, stdout, stderr = env.run_dotf(
            "-v", "add", str(source), cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS
        assert "added: ~/.bashrc as bashrc" in stdout

        # Host file should have both entries
        host_file = env.repo / "_hosts" / "testhost.testuser.toml"
        content = env.read_file(host_file)
        assert 'vimrc = "~/.vimrc"' in content
        assert 'bashrc = "~/.bashrc"' in content


class TestAddErrors:
    """Tests for add command error handling."""

    def test_add_file_not_found(self, env: DotfTestEnv) -> None:
        """Adding a non-existent file returns PATH_NOT_FOUND."""
        exit_code, stdout, stderr = env.run_dotf(
            "add", "/home/testuser/nonexistent", cwd=env.repo
        )

        assert exit_code == ExitCode.PATH_NOT_FOUND
        assert "does not exist" in stderr

    def test_add_dotfile_already_exists(self, env: DotfTestEnv) -> None:
        """Adding a file when dotfile name exists returns PATH_EXISTS."""
        # Create existing dotfile in repo
        env.create_file(env.repo / "bashrc", "existing config")

        # Try to add a file that would have the same name
        source = env.create_file("~/.bashrc", "new config")

        exit_code, stdout, stderr = env.run_dotf(
            "add", str(source), cwd=env.repo
        )

        assert exit_code == ExitCode.PATH_EXISTS
        assert "bashrc already exists in repository" in stderr

        # Original file should be unchanged
        assert env.exists(source)
        assert not env.is_symlink(source)
        assert env.read_file(source) == "new config"

    def test_add_symlink_target_exists(self, env: DotfTestEnv) -> None:
        """Adding a symlink when target exists shows appropriate error."""
        # Create dotfile in repo
        env.create_file(env.repo / "bashrc", "repo config")

        # Create symlink that points somewhere
        env.create_file("~/actual_bashrc", "actual config")
        env.create_symlink("~/.bashrc", "~/actual_bashrc")

        exit_code, stdout, stderr = env.run_dotf(
            "add", "/home/testuser/.bashrc", cwd=env.repo
        )

        assert exit_code == ExitCode.INVALID_SOURCE_TYPE
        assert "is a symlink" in stderr
        assert "bashrc already exists in repository" in stderr

    def test_add_symlink_target_missing(self, env: DotfTestEnv) -> None:
        """Adding a symlink when target doesn't exist shows appropriate error."""
        # Create symlink that points somewhere
        env.create_file("~/actual_bashrc", "actual config")
        env.create_symlink("~/.bashrc", "~/actual_bashrc")

        exit_code, stdout, stderr = env.run_dotf(
            "add", "/home/testuser/.bashrc", cwd=env.repo
        )

        assert exit_code == ExitCode.INVALID_SOURCE_TYPE
        assert "is a symlink" in stderr
        assert "bashrc does not exist in repository" in stderr

    def test_add_empty_dotfile_name(self, env: DotfTestEnv) -> None:
        """Adding a file that results in empty dotfile name returns EDGE_CASE."""
        # Create a file with only dots
        source = env.create_file("~/...", "content")

        exit_code, stdout, stderr = env.run_dotf(
            "add", str(source), cwd=env.repo
        )

        assert exit_code == ExitCode.EDGE_CASE
        assert "invalid dotfile name" in stderr
        assert "please pick a valid dotfile name with -d" in stderr

    def test_add_requires_both_h_and_u(self, env: DotfTestEnv) -> None:
        """Specifying -h without -u returns INVALID_ARGS."""
        source = env.create_file("~/.bashrc", "config")

        exit_code, stdout, stderr = env.run_dotf(
            "add", str(source), "-h", "otherhost", cwd=env.repo
        )

        assert exit_code == ExitCode.INVALID_ARGS
        assert "both -h and -u must be specified together" in stderr

    def test_add_repo_not_found(self, env: DotfTestEnv) -> None:
        """Adding when not in a repository returns REPO_NOT_FOUND."""
        # Remove the _dotf.toml file
        (env.repo / "_dotf.toml").unlink()

        source = env.create_file("~/.bashrc", "config")

        exit_code, stdout, stderr = env.run_dotf(
            "add", str(source), cwd=env.home
        )

        assert exit_code == ExitCode.REPO_NOT_FOUND

    def test_add_broken_symlink_error(self, env: DotfTestEnv) -> None:
        """Adding a broken/dangling symlink returns INVALID_SOURCE_TYPE."""
        # Create a symlink pointing to a non-existent target
        env.create_symlink("~/.bashrc", "~/nonexistent_target")

        exit_code, stdout, stderr = env.run_dotf(
            "add", "/home/testuser/.bashrc", cwd=env.repo
        )

        assert exit_code == ExitCode.INVALID_SOURCE_TYPE
        assert "is a symlink" in stderr
        # Should mention that bashrc doesn't exist in repo
        assert "bashrc does not exist in repository" in stderr

    def test_add_dotfile_already_in_host_file(self, env: DotfTestEnv) -> None:
        """Adding a file when dotfile name is already in host file returns ALREADY_CONFIGURED.

        This prevents duplicate key errors when editing the host file, and gives
        a clear error message distinguishing "in host file" from "in repository".
        """
        # Create host file with bashrc already mapped (but bashrc not in repo)
        env.create_host_file(
            "testhost", "testuser", {"bashrc": "~/.bashrc"}
        )

        # Try to add a different file with the same dotfile name
        source = env.create_file("~/other_bashrc", "new config")

        exit_code, stdout, stderr = env.run_dotf(
            "add", str(source), "-d", "bashrc", cwd=env.repo
        )

        # Should fail with ALREADY_CONFIGURED (not PATH_EXISTS)
        assert exit_code == ExitCode.ALREADY_CONFIGURED
        assert "bashrc already configured in host file" in stderr

        # Original file should be unchanged
        assert env.exists(source)
        assert not env.is_symlink(source)

    def test_add_dotfile_in_repo_not_in_host_file(self, env: DotfTestEnv) -> None:
        """Adding when dotfile exists in repo but not in host file returns PATH_EXISTS."""
        # Create a host file with a DIFFERENT dotfile
        env.create_host_file(
            "testhost", "testuser", {"vimrc": "~/.vimrc"}
        )
        env.create_file(env.repo / "vimrc", "vim config")

        # Create bashrc in repo (but NOT in host file)
        env.create_file(env.repo / "bashrc", "existing repo config")

        # Try to add a file that would have the same name
        source = env.create_file("~/.bashrc", "new config to add")

        exit_code, stdout, stderr = env.run_dotf(
            "add", str(source), cwd=env.repo
        )

        assert exit_code == ExitCode.PATH_EXISTS
        assert "bashrc already exists in repository" in stderr

        # Original file should be unchanged
        assert env.exists(source)
        assert not env.is_symlink(source)
        assert env.read_file(source) == "new config to add"

        # Repo file should NOT have been overwritten
        assert env.read_file(env.repo / "bashrc") == "existing repo config"

    def test_add_multiple_leading_dots(self, env: DotfTestEnv) -> None:
        """Adding a file with multiple leading dots strips all of them."""
        source = env.create_file("~/...foo", "content")

        exit_code, stdout, stderr = env.run_dotf(
            "-v", "add", str(source), cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS
        # Should strip all leading dots to get "foo"
        assert env.exists(env.repo / "foo")
        assert "added: ~/...foo as foo" in stdout

    def test_add_from_config_location(self, env: DotfTestEnv) -> None:
        """Adding a file from ~/.config/app/ location works correctly."""
        # Create a config file in ~/.config/myapp/
        env.create_dir("~/.config")
        env.create_dir("~/.config/myapp")
        source = env.create_file("~/.config/myapp/settings.conf", "config content")

        exit_code, stdout, stderr = env.run_dotf(
            "-v", "add", str(source), cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS
        # Dotfile name should be inferred from basename
        assert env.exists(env.repo / "settings.conf")
        assert "added:" in stdout
        assert "settings.conf" in stdout


class TestAddWarnings:
    """Tests for add command warnings."""

    def test_add_case_collision_warning(self, env: DotfTestEnv) -> None:
        """Adding a file with case-only collision produces warning."""
        # Create existing dotfile
        env.create_file(env.repo / "BashRC", "existing")

        # Add file with different case
        source = env.create_file("~/.bashrc", "new config")

        exit_code, stdout, stderr = env.run_dotf(
            "-v", "add", str(source), cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "differs from existing BashRC only in case" in stderr
        assert "cross-platform incompatibilities may result" in stderr

        # File should still be added
        assert env.exists(env.repo / "bashrc")

    def test_add_directory_with_relative_symlinks_warning(
        self, env: DotfTestEnv
    ) -> None:
        """Adding a directory with relative symlinks pointing outside warns."""
        # Create directory with a relative symlink pointing outside
        config_dir = env.create_dir("~/.myconfig")
        env.create_file("~/.myconfig/settings.json", "settings")
        # Create a file outside the directory
        env.create_file("~/outside.txt", "outside content")
        # Create relative symlink pointing to it
        link_path = env.home / ".myconfig" / "link_to_outside"
        # Note: We need to create a relative symlink manually
        os.symlink("../../outside.txt", str(link_path))

        exit_code, stdout, stderr = env.run_dotf(
            "-v", "add", str(config_dir), cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "contains relative symlinks that may have been broken" in stderr
        assert "link_to_outside" in stderr


class TestAddDryRun:
    """Tests for add command dry-run mode."""

    def test_add_dry_run_shows_actions(self, env: DotfTestEnv) -> None:
        """Dry-run shows what would be done without making changes."""
        source = env.create_file("~/.bashrc", "# config\n")

        exit_code, stdout, stderr = env.run_dotf(
            "add", str(source), "-n", cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS
        assert "would move: ~/.bashrc -> bashrc" in stdout
        assert "would link: ~/.bashrc -> bashrc" in stdout
        assert "would update: _hosts/testhost.testuser.toml" in stdout

        # Nothing should have changed
        assert env.exists(source)
        assert not env.is_symlink(source)
        assert not env.exists(env.repo / "bashrc")
        assert not env.exists(env.repo / "_hosts" / "testhost.testuser.toml")

    def test_add_dry_run_with_case_collision(self, env: DotfTestEnv) -> None:
        """Dry-run with case collision shows warning."""
        env.create_file(env.repo / "BashRC", "existing")
        source = env.create_file("~/.bashrc", "new config")

        exit_code, stdout, stderr = env.run_dotf(
            "add", str(source), "-n", cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "differs from existing BashRC only in case" in stderr
        assert "would move:" in stdout


class TestAddCustomHostUser:
    """Tests for add command with custom hostname/username."""

    def test_add_with_custom_host_user(self, env: DotfTestEnv) -> None:
        """Adding with -h and -u creates host file for specified host/user."""
        source = env.create_file("~/.bashrc", "config")

        exit_code, stdout, stderr = env.run_dotf(
            "-v", "add", str(source), "-h", "otherhost", "-u", "otheruser",
            cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS
        assert "added: ~/.bashrc as bashrc" in stdout

        # Host file should be created for specified host/user
        host_file = env.repo / "_hosts" / "otherhost.otheruser.toml"
        assert env.exists(host_file)
        content = env.read_file(host_file)
        assert 'bashrc = "~/.bashrc"' in content

        # Default host file should not exist
        assert not env.exists(env.repo / "_hosts" / "testhost.testuser.toml")


class TestAddRollback:
    """Tests for add command rollback on failure."""

    def test_add_rollback_on_symlink_failure(self, env: DotfTestEnv) -> None:
        """If symlink creation fails, file is moved back."""
        source = env.create_file("~/.bashrc", "# config\n")
        original_content = env.read_file(source)

        # Make symlink creation fail by making the parent directory read-only
        # Note: This is tricky in fake filesystem. We'll use a mock instead.
        with mock.patch(
            "dotf.cmd_add.make_relative_symlink",
            side_effect=OSError("Permission denied"),
        ):
            exit_code, stdout, stderr = env.run_dotf(
                "add", str(source), cwd=env.repo
            )

        assert exit_code == ExitCode.IO_ERROR
        assert "failed to create symlink" in stderr
        assert "(rolling back)" in stderr

        # File should be back in original location
        assert env.exists(source)
        assert not env.is_symlink(source)
        assert env.read_file(source) == original_content

        # File should NOT be in repository
        assert not env.exists(env.repo / "bashrc")

    def test_add_rollback_on_host_file_failure(self, env: DotfTestEnv) -> None:
        """If host file edit fails, file is moved back and symlink removed."""
        source = env.create_file("~/.bashrc", "# config\n")
        original_content = env.read_file(source)

        # Mock HostFile.save to fail
        with mock.patch(
            "dotf.cmd_add.HostFile.create",
            side_effect=OSError("Disk full"),
        ):
            exit_code, stdout, stderr = env.run_dotf(
                "add", str(source), cwd=env.repo
            )

        assert exit_code == ExitCode.IO_ERROR
        assert "failed to edit hosts file" in stderr
        assert "(rolling back)" in stderr

        # File should be back in original location
        assert env.exists(source)
        assert not env.is_symlink(source)
        assert env.read_file(source) == original_content


class TestAddCreatesHostsDir:
    """Tests for add command creating _hosts directory."""

    def test_add_creates_hosts_dir_if_missing(self, env: DotfTestEnv) -> None:
        """Adding creates _hosts directory if it doesn't exist."""
        # Remove _hosts directory
        hosts_dir = env.repo / "_hosts"
        if hosts_dir.exists():
            hosts_dir.rmdir()

        source = env.create_file("~/.bashrc", "config")

        exit_code, stdout, stderr = env.run_dotf(
            "-v", "add", str(source), cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS
        assert env.is_dir(env.repo / "_hosts")
        assert env.exists(env.repo / "_hosts" / "testhost.testuser.toml")


class TestAddPathResolution:
    """Tests for add command path resolution."""

    def test_add_with_relative_path(self, env: DotfTestEnv) -> None:
        """Adding with relative path resolves correctly."""
        source = env.create_file("~/.bashrc", "config")

        # Run from home directory with relative path
        exit_code, stdout, stderr = env.run_dotf(
            "-v", "add", ".bashrc", cwd=env.home
        )

        assert exit_code == ExitCode.SUCCESS
        assert env.exists(env.repo / "bashrc")

    def test_add_from_different_directory(self, env: DotfTestEnv) -> None:
        """Adding works when run from repo directory."""
        source = env.create_file("~/.bashrc", "config")

        # Run from repo directory
        exit_code, stdout, stderr = env.run_dotf(
            "-v", "add", str(source), cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS
        assert env.exists(env.repo / "bashrc")
