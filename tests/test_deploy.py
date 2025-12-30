"""Tests for the deploy command."""

from __future__ import annotations

from typing import TYPE_CHECKING

from dotf.exitcodes import ExitCode

if TYPE_CHECKING:
    from tests.conftest import DotfTestEnv


class TestDeployBasicSymlinks:
    """Tests for basic symlink deployment functionality."""

    def test_deploy_to_empty_locations(self, env: DotfTestEnv) -> None:
        """Deploy creates symlinks to empty locations."""
        # Create dotfiles in the repository
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_file(env.repo / "vimrc", '" vim config')

        # Create host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc", "vimrc": "~/.vimrc"},
        )

        exit_code, stdout, stderr = env.run_dotf("-v", "deploy")

        assert exit_code == ExitCode.SUCCESS
        assert "new link: ~/.bashrc -> bashrc" in stdout
        assert "new link: ~/.vimrc -> vimrc" in stdout
        assert stderr == ""

        # Verify symlinks were created
        assert env.is_symlink("~/.bashrc")
        assert env.is_symlink("~/.vimrc")

        # Verify symlinks point to correct targets (relative paths)
        bashrc_target = env.readlink("~/.bashrc")
        vimrc_target = env.readlink("~/.vimrc")
        # Relative path should include the dotfiles directory
        assert "bashrc" in str(bashrc_target)
        assert "vimrc" in str(vimrc_target)

    def test_deploy_directory_symlink(self, env: DotfTestEnv) -> None:
        """Deploy creates symlinks to directories."""
        # Create directory dotfile in the repository
        env.create_dir(env.repo / "nvim")
        env.create_file(env.repo / "nvim" / "init.lua", "-- nvim config")

        # Create .config directory
        env.create_dir("~/.config")

        # Create host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"nvim": "~/.config/nvim"},
        )

        exit_code, stdout, stderr = env.run_dotf("-v", "deploy")

        assert exit_code == ExitCode.SUCCESS
        assert "new link: ~/.config/nvim -> nvim" in stdout

        # Verify symlink was created
        assert env.is_symlink("~/.config/nvim")


class TestDeployAlreadyLinked:
    """Tests for when symlinks already exist correctly."""

    def test_already_linked_no_op(self, env: DotfTestEnv) -> None:
        """No action when symlink already points to correct target."""
        # Create dotfile in repository
        env.create_file(env.repo / "bashrc", "# bash config")

        # Create correct symlink
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        # Create host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc"},
        )

        exit_code, stdout, stderr = env.run_dotf("-v", "deploy")

        assert exit_code == ExitCode.SUCCESS
        assert "already linked: ~/.bashrc" in stdout
        assert stderr == ""

        # Verify symlink still exists and points to correct target
        assert env.is_symlink("~/.bashrc")

    def test_mixed_already_linked_and_new(self, env: DotfTestEnv) -> None:
        """Handle mix of already linked and new deployments."""
        # Create dotfiles in repository
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_file(env.repo / "vimrc", '" vim config')

        # Create correct symlink for one
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        # Create host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc", "vimrc": "~/.vimrc"},
        )

        exit_code, stdout, stderr = env.run_dotf("-v", "deploy")

        assert exit_code == ExitCode.SUCCESS
        assert "already linked: ~/.bashrc" in stdout
        assert "new link: ~/.vimrc -> vimrc" in stdout


class TestDeployExistingFile:
    """Tests for when a regular file exists at target."""

    def test_move_to_old_and_link(self, env: DotfTestEnv) -> None:
        """Move existing file to .old and create link."""
        # Create dotfile in repository
        env.create_file(env.repo / "bashrc", "# bash config in repo")

        # Create existing file at target
        env.create_file("~/.bashrc", "# local bash config")

        # Create host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc"},
        )

        exit_code, stdout, stderr = env.run_dotf("-v", "deploy")

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "moved existing ~/.bashrc to ~/.bashrc.old before linking ~/.bashrc -> bashrc" in stderr

        # Verify .old file was created
        assert env.exists("~/.bashrc.old")
        assert env.read_file("~/.bashrc.old") == "# local bash config"

        # Verify symlink was created
        assert env.is_symlink("~/.bashrc")

    def test_old_already_exists_warning(self, env: DotfTestEnv) -> None:
        """Warning when .old file already exists, no action taken."""
        # Create dotfile in repository
        env.create_file(env.repo / "bashrc", "# bash config in repo")

        # Create existing file at target and .old
        env.create_file("~/.bashrc", "# local bash config")
        env.create_file("~/.bashrc.old", "# old backup")

        # Create host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc"},
        )

        exit_code, stdout, stderr = env.run_dotf("-v", "deploy")

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "failed to replace existing ~/.bashrc with link to bashrc: not overwriting existing backup ~/.bashrc.old" in stderr

        # Verify files are unchanged
        assert not env.is_symlink("~/.bashrc")
        assert env.read_file("~/.bashrc") == "# local bash config"
        assert env.read_file("~/.bashrc.old") == "# old backup"

    def test_move_directory_to_old(self, env: DotfTestEnv) -> None:
        """Move existing directory to .old and create link."""
        # Create directory dotfile in repository
        env.create_dir(env.repo / "nvim")
        env.create_file(env.repo / "nvim" / "init.lua", "-- nvim config in repo")

        # Create existing directory at target
        env.create_dir("~/.config")
        env.create_dir("~/.config/nvim")
        env.create_file("~/.config/nvim/init.lua", "-- local nvim config")

        # Create host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"nvim": "~/.config/nvim"},
        )

        exit_code, stdout, stderr = env.run_dotf("-v", "deploy")

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "moved existing ~/.config/nvim to ~/.config/nvim.old" in stderr

        # Verify .old directory was created
        assert env.is_dir("~/.config/nvim.old")
        assert env.read_file("~/.config/nvim.old/init.lua") == "-- local nvim config"

        # Verify symlink was created
        assert env.is_symlink("~/.config/nvim")


class TestDeployWrongSymlink:
    """Tests for when a symlink exists but points to wrong target."""

    def test_wrong_symlink_warning(self, env: DotfTestEnv) -> None:
        """Warning when symlink points to wrong target."""
        # Create dotfile in repository
        env.create_file(env.repo / "bashrc", "# bash config in repo")

        # Create another file to point to
        env.create_file("/tmp/other_bashrc", "# other bash config")

        # Create symlink pointing to wrong location
        env.create_symlink("~/.bashrc", "/tmp/other_bashrc")

        # Create host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc"},
        )

        exit_code, stdout, stderr = env.run_dotf("-v", "deploy")

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "~/.bashrc exists and points to a target other than bashrc; not deploying" in stderr

        # Verify symlink is unchanged
        assert env.is_symlink("~/.bashrc")

    def test_broken_symlink_warning(self, env: DotfTestEnv) -> None:
        """Warning when symlink is broken (target doesn't exist)."""
        # Create dotfile in repository
        env.create_file(env.repo / "bashrc", "# bash config in repo")

        # Create broken symlink
        env.create_symlink("~/.bashrc", "/nonexistent/path")

        # Create host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc"},
        )

        exit_code, stdout, stderr = env.run_dotf("-v", "deploy")

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "~/.bashrc exists and points to a target other than bashrc; not deploying" in stderr


class TestDeployMissingParent:
    """Tests for when parent directory doesn't exist."""

    def test_missing_parent_warning(self, env: DotfTestEnv) -> None:
        """Warning when parent directory doesn't exist."""
        # Create dotfile in repository
        env.create_file(env.repo / "init.lua", "-- nvim config")

        # Don't create ~/.config directory

        # Create host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"init.lua": "~/.config/nvim/init.lua"},
        )

        exit_code, stdout, stderr = env.run_dotf("-v", "deploy")

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "parent directories of ~/.config/nvim/init.lua not present; not deploying" in stderr

        # Verify symlink was not created
        assert not env.exists("~/.config/nvim/init.lua")

    def test_partial_parent_exists(self, env: DotfTestEnv) -> None:
        """Warning when only partial parent path exists."""
        # Create dotfile in repository
        env.create_file(env.repo / "init.lua", "-- nvim config")

        # Create .config but not nvim subdirectory
        env.create_dir("~/.config")
        # Note: ~/.config/nvim doesn't exist

        # Create host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"init.lua": "~/.config/nvim/init.lua"},
        )

        exit_code, stdout, stderr = env.run_dotf("-v", "deploy")

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "parent directories of ~/.config/nvim/init.lua not present; not deploying" in stderr


class TestDeployPathNotInRepo:
    """Tests for when dotfile doesn't exist in repository."""

    def test_path_not_in_repo_error(self, env: DotfTestEnv) -> None:
        """Error when dotfile doesn't exist in repository (caught by validation)."""
        # Create host file with non-existent dotfile
        env.create_host_file(
            "testhost",
            "testuser",
            {"nonexistent": "~/.nonexistent"},
        )

        exit_code, stdout, stderr = env.run_dotf("deploy")

        # Validation catches this before deployment
        assert exit_code == ExitCode.VALIDATION_FAILED
        assert "references missing nonexistent" in stderr


class TestDeployExpectedPaths:
    """Tests for expected_paths handling."""

    def test_missing_expected_path_warning(self, env: DotfTestEnv) -> None:
        """Warning when expected_path not in installed or silenced."""
        # Create dotf.toml with expected_paths
        env.create_dotf_toml(expected_paths=["bashrc", "vimrc"])

        # Create dotfiles in the repository
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_file(env.repo / "vimrc", '" vim config')

        # Create host file with only bashrc
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc"},
        )

        exit_code, stdout, stderr = env.run_dotf("-v", "deploy")

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "expected_path vimrc not listed as installed or silenced in _hosts/testhost.testuser.toml" in stderr

    def test_silenced_expected_path_no_warning(self, env: DotfTestEnv) -> None:
        """No warning when expected_path is in silenced_paths."""
        # Create dotf.toml with expected_paths
        env.create_dotf_toml(expected_paths=["bashrc", "vimrc"])

        # Create dotfiles in the repository
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_file(env.repo / "vimrc", '" vim config')

        # Create host file with bashrc and silenced vimrc
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc"},
            silenced_paths=["vimrc"],
        )

        exit_code, stdout, stderr = env.run_dotf("-v", "deploy")

        assert exit_code == ExitCode.SUCCESS
        assert "expected_path vimrc" not in stderr

    def test_all_expected_paths_installed(self, env: DotfTestEnv) -> None:
        """No warning when all expected_paths are installed."""
        # Create dotf.toml with expected_paths
        env.create_dotf_toml(expected_paths=["bashrc", "vimrc"])

        # Create dotfiles in the repository
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_file(env.repo / "vimrc", '" vim config')

        # Create host file with all expected paths
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc", "vimrc": "~/.vimrc"},
        )

        exit_code, stdout, stderr = env.run_dotf("-v", "deploy")

        assert exit_code == ExitCode.SUCCESS
        assert stderr == ""


class TestDeployDryRun:
    """Tests for --dry-run functionality."""

    def test_dry_run_shows_would_link(self, env: DotfTestEnv) -> None:
        """Dry-run shows what would be linked."""
        # Create dotfiles in the repository
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_file(env.repo / "vimrc", '" vim config')

        # Create host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc", "vimrc": "~/.vimrc"},
        )

        exit_code, stdout, stderr = env.run_dotf("deploy", "--dry-run")

        assert exit_code == ExitCode.SUCCESS
        assert "would link: ~/.bashrc -> bashrc" in stdout
        assert "would link: ~/.vimrc -> vimrc" in stdout

        # Verify no symlinks were created
        assert not env.exists("~/.bashrc")
        assert not env.exists("~/.vimrc")

    def test_dry_run_shows_would_backup(self, env: DotfTestEnv) -> None:
        """Dry-run shows what would be backed up."""
        # Create dotfile in repository
        env.create_file(env.repo / "bashrc", "# bash config in repo")

        # Create existing file at target
        env.create_file("~/.bashrc", "# local bash config")

        # Create host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc"},
        )

        exit_code, stdout, stderr = env.run_dotf("deploy", "-n")

        assert exit_code == ExitCode.SUCCESS
        assert "would back up: ~/.bashrc -> ~/.bashrc.old" in stdout
        assert "would link: ~/.bashrc -> bashrc" in stdout

        # Verify no changes were made
        assert not env.exists("~/.bashrc.old")
        assert not env.is_symlink("~/.bashrc")
        assert env.read_file("~/.bashrc") == "# local bash config"

    def test_dry_run_short_flag(self, env: DotfTestEnv) -> None:
        """Dry-run works with -n flag."""
        # Create dotfile in repository
        env.create_file(env.repo / "bashrc", "# bash config")

        # Create host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc"},
        )

        exit_code, stdout, stderr = env.run_dotf("deploy", "-n")

        assert exit_code == ExitCode.SUCCESS
        assert "would link: ~/.bashrc -> bashrc" in stdout


class TestDeployHostFileNotFound:
    """Tests for when host file doesn't exist."""

    def test_host_file_not_found_error(self, env: DotfTestEnv) -> None:
        """Error when host file doesn't exist."""
        # Don't create a host file

        exit_code, stdout, stderr = env.run_dotf("deploy")

        assert exit_code == ExitCode.HOST_FILE_NOT_FOUND
        assert "host file not found" in stderr


class TestDeployRepoDetection:
    """Tests for repository detection during deploy."""

    def test_repo_not_found_error(self, env: DotfTestEnv) -> None:
        """Error when repository cannot be found."""
        # Remove the _dotf.toml file
        dotf_toml = env.repo / "_dotf.toml"
        if dotf_toml.exists():
            dotf_toml.unlink()

        exit_code, stdout, stderr = env.run_dotf("deploy")

        assert exit_code == ExitCode.REPO_NOT_FOUND

    def test_deploy_from_cwd_repo(self, env: DotfTestEnv) -> None:
        """Deploy works when run from repository directory."""
        # Create dotfile in repository
        env.create_file(env.repo / "bashrc", "# bash config")

        # Create host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc"},
        )

        # Run from within the repo directory
        exit_code, stdout, stderr = env.run_dotf("-v", "deploy", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS
        assert "new link: ~/.bashrc -> bashrc" in stdout


class TestDeployValidation:
    """Tests for validation during deploy."""

    def test_invalid_host_file_error(self, env: DotfTestEnv) -> None:
        """Error when host file has validation errors."""
        # Create dotfile in repository
        env.create_file(env.repo / "bashrc", "# bash config")

        # Create host file referencing non-existent dotfile
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc", "missing": "~/.missing"},
        )

        exit_code, stdout, stderr = env.run_dotf("deploy")

        assert exit_code == ExitCode.VALIDATION_FAILED
        assert "references missing missing" in stderr

    def test_symlink_in_repo_error(self, env: DotfTestEnv) -> None:
        """Error when dotfile in repository is a symlink."""
        # Create a symlink in the repository (not allowed)
        env.create_file("/tmp/actual_bashrc", "# actual config")
        env.create_symlink(env.repo / "bashrc", "/tmp/actual_bashrc")

        # Create host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc"},
        )

        exit_code, stdout, stderr = env.run_dotf("deploy")

        assert exit_code == ExitCode.VALIDATION_FAILED
        assert "dotfiles in the repository may not be symlinks" in stderr


class TestDeployPathExpansion:
    """Tests for path expansion in targets."""

    def test_expand_tilde(self, env: DotfTestEnv) -> None:
        """Expand ~ in target paths."""
        # Create dotfile in repository
        env.create_file(env.repo / "bashrc", "# bash config")

        # Create host file with ~ path
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc"},
        )

        exit_code, stdout, stderr = env.run_dotf("-v", "deploy")

        assert exit_code == ExitCode.SUCCESS
        assert env.is_symlink("~/.bashrc")

    def test_expand_env_var(self, env: DotfTestEnv) -> None:
        """Expand environment variables in target paths."""
        # Create dotfile in repository
        env.create_file(env.repo / "bashrc", "# bash config")

        # Create directory structure
        env.create_dir("~/.local/config")

        # Create host file with env var
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "$HOME/.local/config/bashrc"},
        )

        exit_code, stdout, stderr = env.run_dotf(
            "-v", "deploy", env_vars={"HOME": str(env.home)}
        )

        assert exit_code == ExitCode.SUCCESS
        assert env.is_symlink("~/.local/config/bashrc")


class TestDeployVerboseOutput:
    """Tests for verbose output."""

    def test_verbose_shows_new_links(self, env: DotfTestEnv) -> None:
        """Verbose mode shows new links."""
        # Create dotfile in repository
        env.create_file(env.repo / "bashrc", "# bash config")

        # Create host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc"},
        )

        exit_code, stdout, stderr = env.run_dotf("-v", "deploy")

        assert exit_code == ExitCode.SUCCESS
        assert "new link: ~/.bashrc -> bashrc" in stdout

    def test_non_verbose_silent_on_success(self, env: DotfTestEnv) -> None:
        """Non-verbose mode produces no stdout on success."""
        # Create dotfile in repository
        env.create_file(env.repo / "bashrc", "# bash config")

        # Create host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc"},
        )

        exit_code, stdout, stderr = env.run_dotf("deploy")

        assert exit_code == ExitCode.SUCCESS
        assert stdout == ""
        assert stderr == ""


class TestDeployRelativeSymlinks:
    """Tests for relative symlink creation."""

    def test_creates_relative_symlinks(self, env: DotfTestEnv) -> None:
        """Deploy creates relative (not absolute) symlinks."""
        # Create dotfile in repository
        env.create_file(env.repo / "bashrc", "# bash config")

        # Create host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc"},
        )

        exit_code, stdout, stderr = env.run_dotf("-v", "deploy")

        assert exit_code == ExitCode.SUCCESS

        # Check that symlink is relative
        target = env.readlink("~/.bashrc")
        # Should be relative path like "../dotfiles/bashrc" or "dotfiles/bashrc"
        assert not str(target).startswith("/")


class TestDeployMultipleExpectedPaths:
    """Tests for multiple expected paths warnings."""

    def test_multiple_missing_expected_paths(self, env: DotfTestEnv) -> None:
        """Warning for each missing expected path, sorted alphabetically."""
        # Create dotf.toml with multiple expected_paths
        env.create_dotf_toml(expected_paths=["zshrc", "bashrc", "vimrc", "tmux.conf"])

        # Create all dotfiles in the repository
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_file(env.repo / "vimrc", '" vim config')
        env.create_file(env.repo / "zshrc", "# zsh config")
        env.create_file(env.repo / "tmux.conf", "# tmux config")

        # Create host file with only bashrc installed
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc"},
        )

        exit_code, stdout, stderr = env.run_dotf("-v", "deploy")

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS

        # All missing expected paths should be warned about
        assert "expected_path tmux.conf not listed" in stderr
        assert "expected_path vimrc not listed" in stderr
        assert "expected_path zshrc not listed" in stderr

        # Warnings should appear in sorted alphabetical order
        tmux_pos = stderr.find("tmux.conf")
        vimrc_pos = stderr.find("vimrc")
        zshrc_pos = stderr.find("zshrc")
        assert tmux_pos < vimrc_pos < zshrc_pos


class TestDeployIOErrors:
    """Tests for I/O error handling."""

    def test_permission_denied_on_symlink_creation(self, env: DotfTestEnv) -> None:
        """Error with PERMISSION_DENIED exit code when symlink creation fails due to permissions."""
        import errno
        from unittest import mock

        # Create dotfile in repository
        env.create_file(env.repo / "bashrc", "# bash config")

        # Create host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc"},
        )

        # Mock symlink_to to raise permission denied
        original_symlink_to = type(env.home / "dummy").symlink_to

        def mock_symlink_to(self: type, target: str) -> None:
            raise OSError(errno.EACCES, "Permission denied")

        with mock.patch.object(type(env.home / "dummy"), "symlink_to", mock_symlink_to):
            exit_code, stdout, stderr = env.run_dotf("deploy")

        assert exit_code == ExitCode.PERMISSION_DENIED
        assert "failed to create symlink" in stderr

    def test_io_error_on_symlink_creation(self, env: DotfTestEnv) -> None:
        """Error with IO_ERROR exit code when symlink creation fails due to I/O error."""
        import errno
        from unittest import mock

        # Create dotfile in repository
        env.create_file(env.repo / "bashrc", "# bash config")

        # Create host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc"},
        )

        # Mock symlink_to to raise I/O error
        original_symlink_to = type(env.home / "dummy").symlink_to

        def mock_symlink_to(self: type, target: str) -> None:
            raise OSError(errno.EIO, "I/O error")

        with mock.patch.object(type(env.home / "dummy"), "symlink_to", mock_symlink_to):
            exit_code, stdout, stderr = env.run_dotf("deploy")

        assert exit_code == ExitCode.IO_ERROR
        assert "failed to create symlink" in stderr

    def test_io_error_during_move(self, env: DotfTestEnv) -> None:
        """Error when moving file to .old fails."""
        import errno
        from unittest import mock

        # Create dotfile in repository
        env.create_file(env.repo / "bashrc", "# bash config in repo")

        # Create existing file at target
        env.create_file("~/.bashrc", "# local bash config")

        # Create host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc"},
        )

        # Mock shutil.move to raise I/O error
        def mock_move(src: str, dst: str) -> None:
            raise OSError(errno.EIO, "I/O error")

        with mock.patch("dotf.cmd_deploy.shutil.move", mock_move):
            exit_code, stdout, stderr = env.run_dotf("deploy")

        assert exit_code == ExitCode.IO_ERROR
        assert "failed to move" in stderr


class TestDeployRollback:
    """Tests for rollback behavior on failure."""

    def test_rollback_on_symlink_failure(self, env: DotfTestEnv) -> None:
        """Rollback the move when symlink creation fails after successful move."""
        import errno
        from unittest import mock

        # Create dotfile in repository
        env.create_file(env.repo / "bashrc", "# bash config in repo")

        # Create existing file at target
        env.create_file("~/.bashrc", "# local bash config")

        # Create host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc"},
        )

        # Track calls to understand what happened
        move_calls: list[tuple[str, str]] = []
        original_move = __import__("shutil").move

        def tracking_move(src: str, dst: str) -> None:
            move_calls.append((src, dst))
            original_move(src, dst)

        # First move (to .old) should succeed, symlink fails, then rollback move
        symlink_called = [False]

        def mock_symlink_to(self: type, target: str) -> None:
            symlink_called[0] = True
            raise OSError(errno.EIO, "I/O error during symlink")

        with (
            mock.patch("dotf.cmd_deploy.shutil.move", tracking_move),
            mock.patch.object(type(env.home / "dummy"), "symlink_to", mock_symlink_to),
        ):
            exit_code, stdout, stderr = env.run_dotf("deploy")

        assert exit_code == ExitCode.IO_ERROR
        assert "failed to create symlink" in stderr

        # Should have attempted: (1) move to .old, (2) rollback move back
        assert len(move_calls) == 2
        # First call: move ~/.bashrc to ~/.bashrc.old
        assert ".bashrc" in move_calls[0][0]
        assert ".bashrc.old" in move_calls[0][1]
        # Second call: rollback ~/.bashrc.old back to ~/.bashrc
        assert ".bashrc.old" in move_calls[1][0]
        assert move_calls[1][1].endswith(".bashrc")
        assert not move_calls[1][1].endswith(".bashrc.old")

        # After rollback, original file should be restored
        assert env.exists("~/.bashrc")
        assert not env.is_symlink("~/.bashrc")
        assert env.read_file("~/.bashrc") == "# local bash config"
