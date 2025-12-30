"""Tests for the use command."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from dotf.exitcodes import ExitCode

if TYPE_CHECKING:
    from tests.conftest import DotfTestEnv


class TestUseBasic:
    """Tests for basic use functionality."""

    def test_use_new_dotfile(self, env: DotfTestEnv) -> None:
        """Using a new dotfile adds to host file and deploys."""
        # Create dotfile in repo
        env.create_file(env.repo / "bashrc", "# bash config\n")

        # Create host file (required)
        env.create_host_file("testhost", "testuser", {"vimrc": "~/.vimrc"})
        env.create_file(env.repo / "vimrc", "vim config")

        # Run use command
        exit_code, stdout, stderr = env.run_dotf(
            "-v", "use", "bashrc", cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS
        assert "configured: bashrc -> ~/.bashrc" in stdout
        assert "linked:" in stdout
        assert stderr == ""

        # Host file should have both entries
        host_file = env.repo / "_hosts" / "testhost.testuser.toml"
        content = env.read_file(host_file)
        assert 'bashrc = "~/.bashrc"' in content
        assert 'vimrc = "~/.vimrc"' in content

        # Symlink should be created
        assert env.is_symlink("~/.bashrc")
        resolved = (env.home / ".bashrc").resolve()
        assert resolved == (env.repo / "bashrc").resolve()

    def test_use_with_custom_target(self, env: DotfTestEnv) -> None:
        """Using a dotfile with custom target uses that path."""
        env.create_file(env.repo / "bashrc", "# bash config\n")
        env.create_host_file("testhost", "testuser", {"vimrc": "~/.vimrc"})
        env.create_file(env.repo / "vimrc", "vim config")

        # Create parent directory for custom target
        env.create_dir("~/.config")

        exit_code, stdout, stderr = env.run_dotf(
            "-v", "use", "bashrc", "-s", "~/.config/bash_config", cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS
        assert "configured: bashrc -> ~/.config/bash_config" in stdout

        # Host file should have custom target
        host_file = env.repo / "_hosts" / "testhost.testuser.toml"
        content = env.read_file(host_file)
        assert 'bashrc = "~/.config/bash_config"' in content

        # Symlink should be at custom location
        assert env.is_symlink("~/.config/bash_config")

    def test_use_with_no_deploy(self, env: DotfTestEnv) -> None:
        """Using --no-deploy adds to host file without deploying."""
        env.create_file(env.repo / "bashrc", "# bash config\n")
        env.create_host_file("testhost", "testuser", {"vimrc": "~/.vimrc"})
        env.create_file(env.repo / "vimrc", "vim config")

        exit_code, stdout, stderr = env.run_dotf(
            "-v", "use", "bashrc", "--no-deploy", cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS
        assert "configured: bashrc -> ~/.bashrc" in stdout
        # Should NOT have "linked" message
        assert "linked:" not in stdout

        # Host file should be updated
        host_file = env.repo / "_hosts" / "testhost.testuser.toml"
        content = env.read_file(host_file)
        assert 'bashrc = "~/.bashrc"' in content

        # Symlink should NOT exist
        assert not env.exists("~/.bashrc")


class TestUseErrors:
    """Tests for use command error handling."""

    def test_use_dotfile_not_in_repo(self, env: DotfTestEnv) -> None:
        """Using a dotfile not in repository returns PATH_NOT_FOUND."""
        env.create_host_file("testhost", "testuser", {"vimrc": "~/.vimrc"})
        env.create_file(env.repo / "vimrc", "vim config")

        exit_code, stdout, stderr = env.run_dotf(
            "use", "nonexistent", cwd=env.repo
        )

        assert exit_code == ExitCode.PATH_NOT_FOUND
        assert "nonexistent not found in repository" in stderr

    def test_use_host_file_not_found(self, env: DotfTestEnv) -> None:
        """Using when no host file exists returns HOST_FILE_NOT_FOUND."""
        env.create_file(env.repo / "bashrc", "# bash config\n")
        # No host file created

        exit_code, stdout, stderr = env.run_dotf(
            "use", "bashrc", cwd=env.repo
        )

        assert exit_code == ExitCode.HOST_FILE_NOT_FOUND
        assert "no host file for testhost and testuser" in stderr
        assert "create one in '_hosts'" in stderr

    def test_use_hosts_dir_not_found(self, env: DotfTestEnv) -> None:
        """Using when _hosts directory doesn't exist returns HOST_FILE_NOT_FOUND."""
        env.create_file(env.repo / "bashrc", "# bash config\n")
        # Remove _hosts directory
        hosts_dir = env.repo / "_hosts"
        if hosts_dir.exists():
            hosts_dir.rmdir()

        exit_code, stdout, stderr = env.run_dotf(
            "use", "bashrc", cwd=env.repo
        )

        assert exit_code == ExitCode.HOST_FILE_NOT_FOUND
        assert "no host file for testhost and testuser" in stderr

    def test_use_requires_both_h_and_u(self, env: DotfTestEnv) -> None:
        """Specifying -h without -u returns INVALID_ARGS."""
        env.create_file(env.repo / "bashrc", "# bash config\n")

        exit_code, stdout, stderr = env.run_dotf(
            "use", "bashrc", "-h", "otherhost", cwd=env.repo
        )

        assert exit_code == ExitCode.INVALID_ARGS
        assert "both -h and -u must be specified together" in stderr

    def test_use_repo_not_found(self, env: DotfTestEnv) -> None:
        """Using when not in a repository returns REPO_NOT_FOUND."""
        # Remove the _dotf.toml file
        (env.repo / "_dotf.toml").unlink()

        exit_code, stdout, stderr = env.run_dotf(
            "use", "bashrc", cwd=env.home
        )

        assert exit_code == ExitCode.REPO_NOT_FOUND


class TestUseAlreadyConfigured:
    """Tests for use command when dotfile is already configured."""

    def test_use_already_configured_and_deployed(self, env: DotfTestEnv) -> None:
        """Using a dotfile that's already configured and deployed shows warning."""
        env.create_file(env.repo / "bashrc", "# bash config\n")
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})

        # Create the symlink to simulate deployed state
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        exit_code, stdout, stderr = env.run_dotf(
            "use", "bashrc", cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "bashrc already deployed to ~/.bashrc" in stderr

    def test_use_already_configured_not_deployed(self, env: DotfTestEnv) -> None:
        """Using a dotfile that's configured but not deployed shows warning."""
        env.create_file(env.repo / "bashrc", "# bash config\n")
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})
        # Don't create the symlink - not deployed

        exit_code, stdout, stderr = env.run_dotf(
            "use", "bashrc", cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "bashrc already configured for host but not deployed" in stderr
        assert "run 'dotf deploy'" in stderr

    def test_use_already_configured_different_target_deployed(
        self, env: DotfTestEnv
    ) -> None:
        """Using a dotfile configured to different target (deployed) shows warning."""
        env.create_file(env.repo / "bashrc", "# bash config\n")
        env.create_host_file(
            "testhost", "testuser", {"bashrc": "~/.config/bashrc"}
        )

        # Create the symlink at the existing target
        env.create_dir("~/.config")
        env.create_symlink("~/.config/bashrc", env.repo / "bashrc")

        exit_code, stdout, stderr = env.run_dotf(
            "use", "bashrc", cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "already configured for host and deployed to different location" in stderr
        assert "~/.config/bashrc" in stderr

    def test_use_already_configured_different_target_not_deployed(
        self, env: DotfTestEnv
    ) -> None:
        """Using a dotfile configured to different target (not deployed) shows warning."""
        env.create_file(env.repo / "bashrc", "# bash config\n")
        env.create_host_file(
            "testhost", "testuser", {"bashrc": "~/.config/bashrc"}
        )
        # Don't create symlink

        exit_code, stdout, stderr = env.run_dotf(
            "use", "bashrc", cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "already configured for host, pointing to different location" in stderr
        assert "~/.config/bashrc" in stderr
        assert "but not deployed" in stderr


class TestUseDryRun:
    """Tests for use command dry-run mode."""

    def test_use_dry_run_new_dotfile(self, env: DotfTestEnv) -> None:
        """Dry-run shows what would be done for new dotfile."""
        env.create_file(env.repo / "bashrc", "# bash config\n")
        env.create_host_file("testhost", "testuser", {"vimrc": "~/.vimrc"})
        env.create_file(env.repo / "vimrc", "vim config")

        exit_code, stdout, stderr = env.run_dotf(
            "use", "bashrc", "-n", cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS
        assert "add mapping to _hosts/testhost.testuser.toml" in stdout
        assert "deploy" in stdout
        assert "~/.bashrc -> bashrc" in stdout

        # Nothing should have changed
        host_file = env.repo / "_hosts" / "testhost.testuser.toml"
        content = env.read_file(host_file)
        assert "bashrc" not in content
        assert not env.exists("~/.bashrc")

    def test_use_dry_run_already_configured(self, env: DotfTestEnv) -> None:
        """Dry-run shows no change for already configured dotfile."""
        env.create_file(env.repo / "bashrc", "# bash config\n")
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})

        exit_code, stdout, stderr = env.run_dotf(
            "use", "bashrc", "-n", cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS
        # Format: no change: TARGET already exists in _hosts/HOST.USER.toml (pointing to DOTFILE)
        assert "no change: ~/.bashrc already exists in _hosts/testhost.testuser.toml" in stdout
        assert "(pointing to bashrc)" in stdout

    def test_use_dry_run_already_configured_different_target(
        self, env: DotfTestEnv
    ) -> None:
        """Dry-run with different target shows existing configured target."""
        env.create_file(env.repo / "bashrc", "# bash config\n")
        # bashrc is configured to ~/.config/bashrc in host file
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.config/bashrc"})

        # User requests different target ~/.bashrc
        exit_code, stdout, stderr = env.run_dotf(
            "use", "bashrc", "-s", "~/.bashrc", "-n", cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS
        # Should show the EXISTING target (~/.config/bashrc), not the requested one
        # Format: no change: TARGET already exists in _hosts/HOST.USER.toml (pointing to DOTFILE)
        assert "no change: ~/.config/bashrc already exists in _hosts/testhost.testuser.toml" in stdout
        assert "(pointing to bashrc)" in stdout

    def test_use_dry_run_with_no_deploy_flag(self, env: DotfTestEnv) -> None:
        """Dry-run takes precedence over --no-deploy (both show what would happen)."""
        env.create_file(env.repo / "bashrc", "# bash config\n")
        env.create_host_file("testhost", "testuser", {"vimrc": "~/.vimrc"})
        env.create_file(env.repo / "vimrc", "vim config")

        # Pass both --dry-run and --no-deploy
        exit_code, stdout, stderr = env.run_dotf(
            "use", "bashrc", "-n", "--no-deploy", cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS
        # Dry-run should still show what would happen
        assert "add mapping to _hosts/testhost.testuser.toml" in stdout

        # Nothing should have changed
        host_file = env.repo / "_hosts" / "testhost.testuser.toml"
        content = env.read_file(host_file)
        assert "bashrc" not in content


class TestUseCustomHostUser:
    """Tests for use command with custom hostname/username."""

    def test_use_with_custom_host_user(self, env: DotfTestEnv) -> None:
        """Using with -h and -u uses specified host file."""
        env.create_file(env.repo / "bashrc", "# bash config\n")
        # Create host file for custom host/user
        env.create_host_file("otherhost", "otheruser", {"vimrc": "~/.vimrc"})
        env.create_file(env.repo / "vimrc", "vim config")

        exit_code, stdout, stderr = env.run_dotf(
            "-v", "use", "bashrc", "-h", "otherhost", "-u", "otheruser",
            cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS
        assert "configured: bashrc -> ~/.bashrc" in stdout

        # Host file for otherhost.otheruser should be updated
        host_file = env.repo / "_hosts" / "otherhost.otheruser.toml"
        content = env.read_file(host_file)
        assert 'bashrc = "~/.bashrc"' in content

        # Default host file should NOT exist
        assert not env.exists(env.repo / "_hosts" / "testhost.testuser.toml")


class TestUseDeployPhase:
    """Tests for use command deploy phase behavior."""

    def test_use_deploy_creates_symlink(self, env: DotfTestEnv) -> None:
        """Use command creates symlink during deploy phase."""
        env.create_file(env.repo / "bashrc", "# bash config\n")
        env.create_host_file("testhost", "testuser", {"vimrc": "~/.vimrc"})
        env.create_file(env.repo / "vimrc", "vim config")

        exit_code, stdout, stderr = env.run_dotf(
            "-v", "use", "bashrc", cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS

        # Symlink should be created
        assert env.is_symlink("~/.bashrc")
        resolved = (env.home / ".bashrc").resolve()
        assert resolved == (env.repo / "bashrc").resolve()

    def test_use_deploy_existing_file_backup(self, env: DotfTestEnv) -> None:
        """Use command backs up existing file during deploy."""
        env.create_file(env.repo / "bashrc", "# repo config\n")
        env.create_host_file("testhost", "testuser", {"vimrc": "~/.vimrc"})
        env.create_file(env.repo / "vimrc", "vim config")

        # Create existing file at target
        env.create_file("~/.bashrc", "# old config\n")

        exit_code, stdout, stderr = env.run_dotf(
            "-v", "use", "bashrc", cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "moved existing" in stderr
        assert "~/.bashrc.old" in stderr

        # Old file should be backed up
        assert env.exists("~/.bashrc.old")
        assert env.read_file("~/.bashrc.old") == "# old config\n"

        # Symlink should be created
        assert env.is_symlink("~/.bashrc")

    def test_use_deploy_missing_parent_directory(self, env: DotfTestEnv) -> None:
        """Use command warns when parent directory doesn't exist."""
        env.create_file(env.repo / "bashrc", "# bash config\n")
        env.create_host_file("testhost", "testuser", {"vimrc": "~/.vimrc"})
        env.create_file(env.repo / "vimrc", "vim config")

        # Use a target with non-existent parent
        exit_code, stdout, stderr = env.run_dotf(
            "-v", "use", "bashrc", "-s", "~/.nonexistent/bashrc", cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "parent directories of" in stderr
        assert "not present; not deploying" in stderr

        # Host file should still be updated
        host_file = env.repo / "_hosts" / "testhost.testuser.toml"
        content = env.read_file(host_file)
        assert 'bashrc = "~/.nonexistent/bashrc"' in content

    def test_use_deploy_symlink_conflict(self, env: DotfTestEnv) -> None:
        """Use command warns when existing symlink points elsewhere."""
        env.create_file(env.repo / "bashrc", "# bash config\n")
        env.create_file(env.repo / "other", "other content")
        env.create_host_file("testhost", "testuser", {"vimrc": "~/.vimrc"})
        env.create_file(env.repo / "vimrc", "vim config")

        # Create symlink pointing to different target
        env.create_symlink("~/.bashrc", env.repo / "other")

        exit_code, stdout, stderr = env.run_dotf(
            "-v", "use", "bashrc", cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "exists and points to a target other than" in stderr
        assert "not deploying" in stderr

        # Host file should still be updated
        host_file = env.repo / "_hosts" / "testhost.testuser.toml"
        content = env.read_file(host_file)
        assert 'bashrc = "~/.bashrc"' in content

        # Symlink should still point to old target (not changed)
        resolved = (env.home / ".bashrc").resolve()
        assert resolved == (env.repo / "other").resolve()


class TestUseSilencedPaths:
    """Tests for use command behavior with silenced paths.

    Silenced paths are dotfiles that are listed in silenced_paths (to suppress
    expected_paths warnings) but not in installed_paths. The use command should
    treat these as "not configured" and allow adding them to installed_paths.
    """

    def test_use_silenced_dotfile_can_be_used(self, env: DotfTestEnv) -> None:
        """Using a dotfile that's in silenced_paths adds it to installed_paths."""
        env.create_file(env.repo / "bashrc", "# bash config\n")
        # Create host file with bashrc in silenced_paths, not installed_paths
        env.create_host_file(
            "testhost", "testuser",
            installed_paths={"vimrc": "~/.vimrc"},
            silenced_paths=["bashrc"],
        )
        env.create_file(env.repo / "vimrc", "vim config")

        exit_code, stdout, stderr = env.run_dotf(
            "-v", "use", "bashrc", cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS
        assert "configured: bashrc -> ~/.bashrc" in stdout

        # Host file should now have bashrc in installed_paths
        host_file = env.repo / "_hosts" / "testhost.testuser.toml"
        content = env.read_file(host_file)
        assert 'bashrc = "~/.bashrc"' in content

        # Symlink should be created
        assert env.is_symlink("~/.bashrc")
