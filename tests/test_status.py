"""Tests for the status command."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import pytest

from dotf.exitcodes import ExitCode

if TYPE_CHECKING:
    from tests.conftest import DotfTestEnv


def strip_ansi(text: str) -> str:
    """Strip ANSI escape codes from text."""
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


class TestStatusDeployed:
    """Tests for deployed status."""

    def test_status_deployed_symlink(self, env: DotfTestEnv) -> None:
        """Correct symlink shows as Deployed."""
        # Create dotfile in repo
        env.create_file(env.repo / "bashrc", "# bash config\n")

        # Create host file with mapping
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})

        # Create correct symlink
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS
        assert "[Deployed] bashrc == ~/.bashrc" in strip_ansi(stdout)
        assert stderr == ""

    def test_status_deployed_in_config_dir(self, env: DotfTestEnv) -> None:
        """Correct symlink in ~/.config shows as Deployed."""
        env.create_file(env.repo / "nvim", "nvim config\n")
        env.create_dir("~/.config")

        env.create_host_file(
            "testhost", "testuser", {"nvim": "~/.config/nvim"}
        )
        env.create_symlink("~/.config/nvim", env.repo / "nvim")

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS
        assert "[Deployed] nvim == ~/.config/nvim" in strip_ansi(stdout)

    def test_status_multiple_deployed(self, env: DotfTestEnv) -> None:
        """Multiple deployed dotfiles all show as Deployed."""
        env.create_file(env.repo / "bashrc", "# bash\n")
        env.create_file(env.repo / "vimrc", "# vim\n")
        env.create_file(env.repo / "zshrc", "# zsh\n")

        env.create_host_file(
            "testhost", "testuser",
            {
                "bashrc": "~/.bashrc",
                "vimrc": "~/.vimrc",
                "zshrc": "~/.zshrc",
            },
        )

        env.create_symlink("~/.bashrc", env.repo / "bashrc")
        env.create_symlink("~/.vimrc", env.repo / "vimrc")
        env.create_symlink("~/.zshrc", env.repo / "zshrc")

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS
        assert "[Deployed] bashrc == ~/.bashrc" in strip_ansi(stdout)
        assert "[Deployed] vimrc == ~/.vimrc" in strip_ansi(stdout)
        assert "[Deployed] zshrc == ~/.zshrc" in strip_ansi(stdout)

    def test_status_directory_dotfile_deployed(self, env: DotfTestEnv) -> None:
        """Directory dotfile shows as Deployed when correctly linked."""
        # Create directory in repo with a file inside
        env.create_dir(env.repo / "nvim")
        env.create_file(env.repo / "nvim" / "init.lua", "-- nvim config")

        env.create_host_file("testhost", "testuser", {"nvim": "~/.config/nvim"})
        env.create_dir("~/.config")
        env.create_symlink("~/.config/nvim", env.repo / "nvim")

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS
        assert "[Deployed] nvim == ~/.config/nvim" in strip_ansi(stdout)


class TestStatusConflict:
    """Tests for conflict status."""

    def test_status_conflict_regular_file_installed(self, env: DotfTestEnv) -> None:
        """Regular file exists instead of symlink (install requested)."""
        env.create_file(env.repo / "bashrc", "# repo config\n")

        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})

        # Create regular file (not symlink)
        env.create_file("~/.bashrc", "# local config\n")

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "[Conflict] bashrc != ~/.bashrc (conflicting file, install requested)" in strip_ansi(stdout)

    def test_status_conflict_regular_file_not_installed(self, env: DotfTestEnv) -> None:
        """Regular file exists at standard location but not in host file."""
        env.create_file(env.repo / "bashrc", "# repo config\n")
        env.create_file(env.repo / "vimrc", "# vim\n")

        # Only vimrc in host file, not bashrc
        env.create_host_file("testhost", "testuser", {"vimrc": "~/.vimrc"})
        env.create_symlink("~/.vimrc", env.repo / "vimrc")

        # Create regular file at ~/.bashrc (not a symlink, not in host file)
        env.create_file("~/.bashrc", "# local config\n")

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "[Conflict] bashrc != ~/.bashrc (conflicting file, install not requested)" in strip_ansi(stdout)
        assert "[Deployed] vimrc == ~/.vimrc" in strip_ansi(stdout)

    def test_status_conflict_wrong_symlink(self, env: DotfTestEnv) -> None:
        """Symlink exists but points to wrong target."""
        env.create_file(env.repo / "bashrc", "# repo config\n")
        env.create_file(env.repo / "other", "# other\n")

        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})

        # Create symlink pointing to wrong file
        env.create_symlink("~/.bashrc", env.repo / "other")

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "[Conflict] bashrc != ~/.bashrc (conflicting file, install requested)" in strip_ansi(stdout)

    def test_status_broken_symlink_in_host_file(self, env: DotfTestEnv) -> None:
        """Broken symlink (points to nothing) shows as Conflict."""
        env.create_file(env.repo / "bashrc", "# bash\n")
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})

        # Create symlink pointing to non-existent file
        env.create_symlink("~/.bashrc", "/nonexistent/path")

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "[Conflict]" in stdout

    def test_status_symlink_to_external_file(self, env: DotfTestEnv) -> None:
        """Symlink pointing outside repo shows as Conflict."""
        env.create_file(env.repo / "bashrc", "# repo bashrc\n")
        env.create_file(env.home / "other_bashrc", "# other\n")

        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})
        env.create_symlink("~/.bashrc", env.home / "other_bashrc")  # Points outside repo

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "[Conflict] bashrc != ~/.bashrc" in strip_ansi(stdout)

    def test_status_conflict_in_config_search(self, env: DotfTestEnv) -> None:
        """Conflict found via .config/* search (not in host file)."""
        env.create_file(env.repo / "nvim", "nvim config\n")
        env.create_file(env.repo / "bashrc", "# bash\n")

        # Only bashrc in host file
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        # Create a regular file at ~/.config/something/nvim (not symlink)
        env.create_dir("~/.config/something")
        env.create_file("~/.config/something/nvim", "local nvim config")

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "[Conflict] nvim != ~/.config/something/nvim (conflicting file, install not requested)" in strip_ansi(stdout)


class TestStatusMissing:
    """Tests for missing status."""

    def test_status_missing_not_in_filesystem(self, env: DotfTestEnv) -> None:
        """Dotfile in host file but symlink doesn't exist."""
        env.create_file(env.repo / "bashrc", "# bash config\n")

        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})
        # Don't create the symlink

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "[Missing ] bashrc ?? (not in filesystem, install requested)" in strip_ansi(stdout)

    def test_status_missing_parent_dir_exists(self, env: DotfTestEnv) -> None:
        """Missing even when parent directory exists."""
        env.create_file(env.repo / "nvim", "nvim config\n")

        env.create_dir("~/.config")
        env.create_host_file(
            "testhost", "testuser", {"nvim": "~/.config/nvim"}
        )
        # Don't create the symlink

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "[Missing ] nvim ?? (not in filesystem, install requested)" in strip_ansi(stdout)


class TestStatusNotUsed:
    """Tests for not used status."""

    def test_status_not_used_hidden_without_flag(self, env: DotfTestEnv) -> None:
        """Not used dotfiles are hidden without -a flag."""
        env.create_file(env.repo / "bashrc", "# bash\n")
        env.create_file(env.repo / "vimrc", "# vim\n")

        # Only bashrc in host file
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})
        env.create_symlink("~/.bashrc", env.repo / "bashrc")
        # vimrc not in host file and doesn't exist in filesystem

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS
        assert "bashrc" in stdout
        assert "vimrc" not in stdout  # Hidden without -a

    def test_status_not_used_shown_with_flag(self, env: DotfTestEnv) -> None:
        """Not used dotfiles shown with -a flag."""
        env.create_file(env.repo / "bashrc", "# bash\n")
        env.create_file(env.repo / "vimrc", "# vim\n")

        # Only bashrc in host file
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})
        env.create_symlink("~/.bashrc", env.repo / "bashrc")
        # vimrc not in host file and doesn't exist in filesystem

        exit_code, stdout, stderr = env.run_dotf("status", "-a", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS
        assert "[Deployed] bashrc == ~/.bashrc" in strip_ansi(stdout)
        assert "[Not Used] vimrc" in strip_ansi(stdout)

    def test_status_all_not_used(self, env: DotfTestEnv) -> None:
        """Multiple not used dotfiles all shown with -a."""
        env.create_file(env.repo / "bashrc", "# bash\n")
        env.create_file(env.repo / "vimrc", "# vim\n")
        env.create_file(env.repo / "zshrc", "# zsh\n")

        # Only one dotfile configured and deployed
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        exit_code, stdout, stderr = env.run_dotf("status", "-a", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS
        assert "[Deployed] bashrc == ~/.bashrc" in strip_ansi(stdout)
        assert "[Not Used] vimrc" in strip_ansi(stdout)
        assert "[Not Used] zshrc" in strip_ansi(stdout)

    def test_status_all_flag_long_form(self, env: DotfTestEnv) -> None:
        """--all flag works the same as -a."""
        env.create_file(env.repo / "bashrc", "# bash\n")
        env.create_file(env.repo / "vimrc", "# vim\n")

        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        exit_code, stdout, stderr = env.run_dotf("status", "--all", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS
        assert "[Not Used] vimrc" in strip_ansi(stdout)


class TestStatusFiltering:
    """Tests for filtering by dotfile names."""

    def test_status_specific_dotfile(self, env: DotfTestEnv) -> None:
        """Status for specific dotfile only shows that dotfile."""
        env.create_file(env.repo / "bashrc", "# bash\n")
        env.create_file(env.repo / "vimrc", "# vim\n")

        env.create_host_file(
            "testhost", "testuser",
            {"bashrc": "~/.bashrc", "vimrc": "~/.vimrc"},
        )
        env.create_symlink("~/.bashrc", env.repo / "bashrc")
        env.create_symlink("~/.vimrc", env.repo / "vimrc")

        exit_code, stdout, stderr = env.run_dotf("status", "bashrc", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS
        assert "bashrc" in stdout
        assert "vimrc" not in stdout

    def test_status_multiple_specific_dotfiles(self, env: DotfTestEnv) -> None:
        """Status for multiple specific dotfiles."""
        env.create_file(env.repo / "bashrc", "# bash\n")
        env.create_file(env.repo / "vimrc", "# vim\n")
        env.create_file(env.repo / "zshrc", "# zsh\n")

        env.create_host_file(
            "testhost", "testuser",
            {"bashrc": "~/.bashrc", "vimrc": "~/.vimrc", "zshrc": "~/.zshrc"},
        )
        env.create_symlink("~/.bashrc", env.repo / "bashrc")
        env.create_symlink("~/.vimrc", env.repo / "vimrc")
        env.create_symlink("~/.zshrc", env.repo / "zshrc")

        exit_code, stdout, stderr = env.run_dotf(
            "status", "bashrc", "vimrc", cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS
        assert "bashrc" in stdout
        assert "vimrc" in stdout
        assert "zshrc" not in stdout

    def test_status_specific_dotfile_not_in_repo(self, env: DotfTestEnv) -> None:
        """Specifying a dotfile not in repo returns PATH_NOT_FOUND."""
        env.create_file(env.repo / "bashrc", "# bash\n")
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})

        exit_code, stdout, stderr = env.run_dotf(
            "status", "nonexistent", cwd=env.repo
        )

        assert exit_code == ExitCode.PATH_NOT_FOUND
        assert "nonexistent not found in repository" in stderr

    def test_status_specific_not_used_dotfile(self, env: DotfTestEnv) -> None:
        """Specific not-used dotfile shown even without -a."""
        env.create_file(env.repo / "bashrc", "# bash\n")
        env.create_file(env.repo / "vimrc", "# vim\n")

        # Only bashrc configured
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        # Request status for vimrc specifically (not used)
        exit_code, stdout, stderr = env.run_dotf(
            "status", "vimrc", cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS
        assert "[Not Used] vimrc" in strip_ansi(stdout)


class TestStatusErrors:
    """Tests for status command error handling."""

    def test_status_no_host_file(self, env: DotfTestEnv) -> None:
        """No host file returns HOST_FILE_NOT_FOUND."""
        env.create_file(env.repo / "bashrc", "# bash\n")
        # Don't create host file

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert exit_code == ExitCode.HOST_FILE_NOT_FOUND
        assert "no host file for testhost and testuser" in stderr
        assert "in '_hosts'" in stderr

    def test_status_repo_not_found(self, env: DotfTestEnv) -> None:
        """No repository returns REPO_NOT_FOUND."""
        # Remove the _dotf.toml file
        (env.repo / "_dotf.toml").unlink()

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.home)

        assert exit_code == ExitCode.REPO_NOT_FOUND

    def test_status_invalid_host_file(self, env: DotfTestEnv) -> None:
        """Invalid host file returns CONFIG_PARSE_ERROR."""
        env.create_file(env.repo / "bashrc", "# bash\n")

        # Create invalid TOML
        env.create_file(
            env.repo / "_hosts" / "testhost.testuser.toml",
            "this is not valid [[ toml",
        )

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert exit_code == ExitCode.CONFIG_PARSE_ERROR
        assert "failed to parse" in stderr


class TestStatusMixedStatuses:
    """Tests for status with mixed deployed/conflict/missing."""

    def test_status_mixed_all_types(self, env: DotfTestEnv) -> None:
        """Multiple dotfiles with different statuses."""
        env.create_file(env.repo / "bashrc", "# bash\n")  # deployed
        env.create_file(env.repo / "vimrc", "# vim\n")    # conflict
        env.create_file(env.repo / "zshrc", "# zsh\n")    # missing
        env.create_file(env.repo / "tmux", "# tmux\n")    # not used

        env.create_host_file(
            "testhost", "testuser",
            {
                "bashrc": "~/.bashrc",
                "vimrc": "~/.vimrc",
                "zshrc": "~/.zshrc",
            },
        )

        # Deployed: correct symlink
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        # Conflict: regular file
        env.create_file("~/.vimrc", "local vim config")

        # Missing: nothing created for zshrc

        # Not used: tmux not in host file, doesn't exist

        exit_code, stdout, stderr = env.run_dotf("status", "-a", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "[Deployed] bashrc == ~/.bashrc" in strip_ansi(stdout)
        assert "[Conflict] vimrc != ~/.vimrc (conflicting file, install requested)" in strip_ansi(stdout)
        assert "[Missing ] zshrc ?? (not in filesystem, install requested)" in strip_ansi(stdout)
        assert "[Not Used] tmux" in strip_ansi(stdout)

    def test_status_with_warnings_no_success(self, env: DotfTestEnv) -> None:
        """Status with only conflicts returns SUCCESS_WITH_WARNINGS."""
        env.create_file(env.repo / "bashrc", "# bash\n")

        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})

        # Create conflict
        env.create_file("~/.bashrc", "local config")

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "[Conflict]" in stdout


class TestStatusSearchAlgorithm:
    """Tests for the filesystem search algorithm (freeze's algorithm)."""

    def test_status_finds_dot_prefixed_in_home(self, env: DotfTestEnv) -> None:
        """Finds dotfile at ~/.DOTFILE_NAME (not in host file)."""
        env.create_file(env.repo / "bashrc", "# bash\n")
        env.create_file(env.repo / "vimrc", "# vim\n")

        # Only vimrc in host file
        env.create_host_file("testhost", "testuser", {"vimrc": "~/.vimrc"})
        env.create_symlink("~/.vimrc", env.repo / "vimrc")

        # bashrc exists as correct symlink at ~/.bashrc but not in host file
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        # Both should be shown as deployed
        assert exit_code == ExitCode.SUCCESS
        assert "[Deployed] bashrc == ~/.bashrc" in strip_ansi(stdout)
        assert "[Deployed] vimrc == ~/.vimrc" in strip_ansi(stdout)

    def test_status_finds_in_config_subdir(self, env: DotfTestEnv) -> None:
        """Finds dotfile at ~/.config/*/DOTFILE_NAME (not in host file)."""
        env.create_file(env.repo / "nvim", "nvim config\n")
        env.create_file(env.repo / "bashrc", "# bash\n")

        # Only bashrc in host file
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        # nvim exists at ~/.config/nvim/ but not in host file
        env.create_dir("~/.config/nvim_dir")
        env.create_symlink("~/.config/nvim_dir/nvim", env.repo / "nvim")

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS
        assert "[Deployed] bashrc == ~/.bashrc" in strip_ansi(stdout)
        assert "[Deployed] nvim == ~/.config/nvim_dir/nvim" in strip_ansi(stdout)

    def test_status_finds_directly_in_config(self, env: DotfTestEnv) -> None:
        """Finds dotfile at ~/.config/DOTFILE_NAME (not in host file)."""
        env.create_file(env.repo / "starship", "starship config\n")
        env.create_file(env.repo / "bashrc", "# bash\n")

        # Only bashrc in host file
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        # starship exists at ~/.config/starship but not in host file
        env.create_dir("~/.config")
        env.create_symlink("~/.config/starship", env.repo / "starship")

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS
        assert "[Deployed] bashrc == ~/.bashrc" in strip_ansi(stdout)
        assert "[Deployed] starship == ~/.config/starship" in strip_ansi(stdout)


class TestStatusExpected:
    """Tests for expected status (expected_paths not in host file)."""

    def test_status_expected_not_in_host_file(self, env: DotfTestEnv) -> None:
        """Expected path not in host file shows [Expected]."""
        env.create_file(env.repo / "bashrc", "# bash\n")
        env.create_file(env.repo / "vimrc", "# vim\n")

        # Set vimrc as expected in _dotf.toml
        env.create_dotf_toml(expected_paths=["vimrc"])

        # Only bashrc in host file
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "[Deployed] bashrc == ~/.bashrc" in strip_ansi(stdout)
        assert "[Expected] vimrc (not in host file)" in strip_ansi(stdout)

    def test_status_expected_in_installed_paths(self, env: DotfTestEnv) -> None:
        """Expected path in installed_paths shows normal status, not [Expected]."""
        env.create_file(env.repo / "bashrc", "# bash\n")
        env.create_file(env.repo / "vimrc", "# vim\n")

        # Set both as expected
        env.create_dotf_toml(expected_paths=["bashrc", "vimrc"])

        # Both in host file
        env.create_host_file(
            "testhost", "testuser",
            {"bashrc": "~/.bashrc", "vimrc": "~/.vimrc"},
        )
        env.create_symlink("~/.bashrc", env.repo / "bashrc")
        env.create_symlink("~/.vimrc", env.repo / "vimrc")

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS
        assert "[Deployed] bashrc == ~/.bashrc" in strip_ansi(stdout)
        assert "[Deployed] vimrc == ~/.vimrc" in strip_ansi(stdout)
        assert "[Expected]" not in strip_ansi(stdout)

    def test_status_expected_in_silenced_paths(self, env: DotfTestEnv) -> None:
        """Expected path in silenced_paths doesn't show [Expected]."""
        env.create_file(env.repo / "bashrc", "# bash\n")
        env.create_file(env.repo / "vimrc", "# vim\n")

        # Set vimrc as expected
        env.create_dotf_toml(expected_paths=["vimrc"])

        # bashrc installed, vimrc silenced
        env.create_host_file(
            "testhost", "testuser",
            {"bashrc": "~/.bashrc"},
            silenced_paths=["vimrc"],
        )
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS
        assert "[Deployed] bashrc == ~/.bashrc" in strip_ansi(stdout)
        assert "[Expected]" not in strip_ansi(stdout)
        assert "vimrc" not in strip_ansi(stdout)  # silenced, not expected

    def test_status_expected_multiple(self, env: DotfTestEnv) -> None:
        """Multiple expected paths with various combinations."""
        env.create_file(env.repo / "bashrc", "# bash\n")
        env.create_file(env.repo / "vimrc", "# vim\n")
        env.create_file(env.repo / "zshrc", "# zsh\n")
        env.create_file(env.repo / "tmux", "# tmux\n")

        # Set bashrc, vimrc, zshrc as expected
        env.create_dotf_toml(expected_paths=["bashrc", "vimrc", "zshrc"])

        # bashrc installed, vimrc silenced, zshrc not mentioned
        env.create_host_file(
            "testhost", "testuser",
            {"bashrc": "~/.bashrc"},
            silenced_paths=["vimrc"],
        )
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "[Deployed] bashrc == ~/.bashrc" in strip_ansi(stdout)
        assert "[Expected] zshrc (not in host file)" in strip_ansi(stdout)
        # vimrc is silenced, so no [Expected]
        assert "[Expected] vimrc" not in strip_ansi(stdout)
        # tmux not expected, so no [Expected]
        assert "[Expected] tmux" not in strip_ansi(stdout)

    def test_status_expected_not_in_repo(self, env: DotfTestEnv) -> None:
        """Expected path that doesn't exist in repo is ignored."""
        env.create_file(env.repo / "bashrc", "# bash\n")

        # Set nonexistent as expected
        env.create_dotf_toml(expected_paths=["nonexistent"])

        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        # Should succeed without showing [Expected] for nonexistent path
        assert exit_code == ExitCode.SUCCESS
        assert "[Deployed] bashrc == ~/.bashrc" in strip_ansi(stdout)
        assert "[Expected]" not in strip_ansi(stdout)

    def test_status_expected_returns_warning(self, env: DotfTestEnv) -> None:
        """Status with [Expected] entries returns SUCCESS_WITH_WARNINGS."""
        env.create_file(env.repo / "bashrc", "# bash\n")
        env.create_file(env.repo / "vimrc", "# vim\n")

        env.create_dotf_toml(expected_paths=["vimrc"])
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS


class TestStatusOutput:
    """Tests for status output formatting."""

    def test_status_output_sorted(self, env: DotfTestEnv) -> None:
        """Output is sorted alphabetically by dotfile name."""
        env.create_file(env.repo / "zshrc", "# zsh\n")
        env.create_file(env.repo / "bashrc", "# bash\n")
        env.create_file(env.repo / "vimrc", "# vim\n")

        env.create_host_file(
            "testhost", "testuser",
            {"zshrc": "~/.zshrc", "bashrc": "~/.bashrc", "vimrc": "~/.vimrc"},
        )

        env.create_symlink("~/.bashrc", env.repo / "bashrc")
        env.create_symlink("~/.vimrc", env.repo / "vimrc")
        env.create_symlink("~/.zshrc", env.repo / "zshrc")

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        lines = [l for l in stdout.strip().split("\n") if l]
        assert len(lines) == 3
        # Should be alphabetically sorted
        assert "bashrc" in lines[0]
        assert "vimrc" in lines[1]
        assert "zshrc" in lines[2]

    def test_status_always_produces_output(self, env: DotfTestEnv) -> None:
        """Status command always produces output (unlike other commands)."""
        env.create_file(env.repo / "bashrc", "# bash\n")
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        # Run without -v flag
        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS
        # Should still produce output even without -v
        assert "[Deployed]" in stdout
        assert stdout.strip() != ""

    def test_status_empty_repo_with_host_file(self, env: DotfTestEnv) -> None:
        """No dotfiles in repo produces no output."""
        # Don't create any dotfiles in repo
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})

        # Note: This will actually fail validation in a real scenario
        # because installed_paths references non-existent dotfile
        # But since we're checking list_dotfiles, which returns empty,
        # we'll get no output for status
        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        # Should be success with no output since no dotfiles to check
        assert exit_code == ExitCode.SUCCESS
        assert stdout.strip() == ""
