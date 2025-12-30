"""Tests for repository detection and configuration."""

from __future__ import annotations

from pathlib import Path
from unittest import mock

import pytest

from dotf.exitcodes import ExitCode
from dotf.repo import (
    ConfigParseError,
    RepositoryNotFoundError,
    find_repository,
    get_host_file_path,
    list_dotfiles,
    load_repo_config,
)
from tests.conftest import DotfTestEnv


class TestFindRepository:
    """Tests for find_repository()."""

    def test_finds_repo_in_cwd(self, env: DotfTestEnv) -> None:
        """Repository is found when cwd contains _dotf.toml."""
        with mock.patch("pathlib.Path.cwd", return_value=env.repo):
            repo = find_repository()
        assert repo == env.repo

    def test_finds_repo_via_env_var(self, env: DotfTestEnv) -> None:
        """Repository is found via DOTFILES_REPOSITORY env var."""
        other_repo = env.create_dir("/other/dotfiles")
        env.create_file(other_repo / "_dotf.toml", "")

        # Set cwd to somewhere else without _dotf.toml
        with (
            mock.patch("pathlib.Path.cwd", return_value=env.home),
            mock.patch.dict("os.environ", {"DOTFILES_REPOSITORY": str(other_repo)}),
        ):
            repo = find_repository()
        assert repo == other_repo

    def test_cwd_takes_priority_over_env_var(self, env: DotfTestEnv) -> None:
        """CWD with _dotf.toml takes priority over DOTFILES_REPOSITORY."""
        # Create another valid repo that env var points to
        other_repo = env.create_dir("/other/dotfiles")
        env.create_file(other_repo / "_dotf.toml", "")

        # CWD is env.repo which has _dotf.toml, env var points elsewhere
        with (
            mock.patch("pathlib.Path.cwd", return_value=env.repo),
            mock.patch.dict("os.environ", {"DOTFILES_REPOSITORY": str(other_repo)}),
        ):
            repo = find_repository()
        # Should use CWD, not the env var
        assert repo == env.repo

    def test_finds_repo_at_home_dotfiles(self, env: DotfTestEnv) -> None:
        """Repository is found at ~/dotfiles when no other options."""
        # cwd is not the repo, no env var set
        other_dir = env.create_dir("/tmp/other")

        with (
            mock.patch("pathlib.Path.cwd", return_value=other_dir),
            mock.patch.dict("os.environ", {}, clear=True),
            mock.patch("pathlib.Path.home", return_value=env.home),
        ):
            repo = find_repository()
        assert repo == env.repo

    def test_not_found_no_dotf_toml_anywhere(self, env: DotfTestEnv) -> None:
        """Error when no _dotf.toml exists anywhere."""
        other_dir = env.create_dir("/tmp/other")

        # Remove the _dotf.toml from the default repo
        dotf_toml = env.repo / "_dotf.toml"
        dotf_toml.unlink()

        with (
            mock.patch("pathlib.Path.cwd", return_value=other_dir),
            mock.patch.dict("os.environ", {}, clear=True),
            mock.patch("pathlib.Path.home", return_value=env.home),
        ):
            with pytest.raises(RepositoryNotFoundError) as exc_info:
                find_repository()
            assert exc_info.value.exit_code == ExitCode.REPO_NOT_FOUND
            assert "_dotf.toml" in str(exc_info.value)

    def test_env_var_dir_not_exists(self, env: DotfTestEnv) -> None:
        """Error when DOTFILES_REPOSITORY points to non-existent directory."""
        with (
            mock.patch("pathlib.Path.cwd", return_value=env.home),
            mock.patch.dict("os.environ", {"DOTFILES_REPOSITORY": "/nonexistent/path"}),
        ):
            with pytest.raises(RepositoryNotFoundError) as exc_info:
                find_repository()
            assert exc_info.value.exit_code == ExitCode.REPO_NOT_FOUND
            assert "non-existent" in str(exc_info.value)

    def test_env_var_dir_lacks_dotf_toml(self, env: DotfTestEnv) -> None:
        """Error when DOTFILES_REPOSITORY exists but lacks _dotf.toml."""
        empty_dir = env.create_dir("/other/empty")

        with (
            mock.patch("pathlib.Path.cwd", return_value=env.home),
            mock.patch.dict("os.environ", {"DOTFILES_REPOSITORY": str(empty_dir)}),
        ):
            with pytest.raises(RepositoryNotFoundError) as exc_info:
                find_repository()
            assert exc_info.value.exit_code == ExitCode.REPO_NOT_FOUND
            assert "_dotf.toml" in str(exc_info.value)

    def test_home_dotfiles_not_exists(self, env: DotfTestEnv) -> None:
        """Error when ~/dotfiles doesn't exist."""
        other_dir = env.create_dir("/tmp/other")

        # Remove the default repo directory
        import shutil

        shutil.rmtree(str(env.repo))

        with (
            mock.patch("pathlib.Path.cwd", return_value=other_dir),
            mock.patch.dict("os.environ", {}, clear=True),
            mock.patch("pathlib.Path.home", return_value=env.home),
        ):
            with pytest.raises(RepositoryNotFoundError) as exc_info:
                find_repository()
            assert exc_info.value.exit_code == ExitCode.REPO_NOT_FOUND


class TestLoadRepoConfig:
    """Tests for load_repo_config()."""

    def test_loads_expected_paths(self, env: DotfTestEnv) -> None:
        """Loads expected_paths from _dotf.toml."""
        env.create_file(
            env.repo / "_dotf.toml",
            'expected_paths = ["bashrc", "vimrc"]\n',
        )

        config = load_repo_config(env.repo)
        assert config["expected_paths"] == ["bashrc", "vimrc"]

    def test_empty_expected_paths(self, env: DotfTestEnv) -> None:
        """Handles empty expected_paths list."""
        env.create_file(env.repo / "_dotf.toml", "expected_paths = []\n")

        config = load_repo_config(env.repo)
        assert config["expected_paths"] == []

    def test_missing_expected_paths(self, env: DotfTestEnv) -> None:
        """Returns empty list when expected_paths is not present."""
        env.create_file(env.repo / "_dotf.toml", "")

        config = load_repo_config(env.repo)
        assert config["expected_paths"] == []

    def test_invalid_toml(self, env: DotfTestEnv) -> None:
        """Error when _dotf.toml is invalid TOML."""
        env.create_file(env.repo / "_dotf.toml", "this is not valid [ toml")

        with pytest.raises(ConfigParseError) as exc_info:
            load_repo_config(env.repo)
        assert exc_info.value.exit_code == ExitCode.CONFIG_PARSE_ERROR


class TestGetHostFilePath:
    """Tests for get_host_file_path()."""

    def test_basic_path(self, env: DotfTestEnv) -> None:
        """Returns correct path for basic hostname and username."""
        path = get_host_file_path(env.repo, "myhost", "myuser")
        assert path == env.repo / "_hosts" / "myhost.myuser.toml"

    def test_sanitizes_hostname(self, env: DotfTestEnv) -> None:
        """Sanitizes special characters in hostname."""
        path = get_host_file_path(env.repo, "my@host!", "user")
        assert path == env.repo / "_hosts" / "myhost.user.toml"

    def test_sanitizes_username(self, env: DotfTestEnv) -> None:
        """Sanitizes special characters in username."""
        path = get_host_file_path(env.repo, "host", "user$name%")
        assert path == env.repo / "_hosts" / "host.username.toml"

    def test_preserves_valid_chars(self, env: DotfTestEnv) -> None:
        """Preserves allowed special characters."""
        path = get_host_file_path(env.repo, "my-host_1.local", "user_name-1")
        assert path == env.repo / "_hosts" / "my-host_1.local.user_name-1.toml"


class TestListDotfiles:
    """Tests for list_dotfiles()."""

    def test_lists_regular_files(self, env: DotfTestEnv) -> None:
        """Lists regular files in repository."""
        env.create_file(env.repo / "bashrc", "")
        env.create_file(env.repo / "vimrc", "")

        dotfiles = list_dotfiles(env.repo)
        assert dotfiles == ["bashrc", "vimrc"]

    def test_lists_directories(self, env: DotfTestEnv) -> None:
        """Lists directories in repository."""
        env.create_dir(env.repo / "vim")
        env.create_dir(env.repo / "bash")

        dotfiles = list_dotfiles(env.repo)
        assert dotfiles == ["bash", "vim"]

    def test_excludes_underscore_prefix(self, env: DotfTestEnv) -> None:
        """Excludes entries starting with underscore."""
        env.create_file(env.repo / "bashrc", "")
        env.create_file(env.repo / "_private", "")
        env.create_dir(env.repo / "_hosts")

        dotfiles = list_dotfiles(env.repo)
        assert dotfiles == ["bashrc"]

    def test_excludes_dot_prefix(self, env: DotfTestEnv) -> None:
        """Excludes entries starting with dot."""
        env.create_file(env.repo / "bashrc", "")
        env.create_file(env.repo / ".git", "")
        env.create_dir(env.repo / ".hidden")

        dotfiles = list_dotfiles(env.repo)
        assert dotfiles == ["bashrc"]

    def test_returns_sorted(self, env: DotfTestEnv) -> None:
        """Returns dotfiles in sorted order."""
        env.create_file(env.repo / "zshrc", "")
        env.create_file(env.repo / "bashrc", "")
        env.create_file(env.repo / "vimrc", "")

        dotfiles = list_dotfiles(env.repo)
        assert dotfiles == ["bashrc", "vimrc", "zshrc"]

    def test_empty_repo(self, env: DotfTestEnv) -> None:
        """Returns empty list for repo with no dotfiles."""
        # Remove the _hosts directory and create only system files
        dotfiles = list_dotfiles(env.repo)
        assert dotfiles == []

    def test_nonexistent_repo(self, env: DotfTestEnv) -> None:
        """Returns empty list for non-existent repo path."""
        dotfiles = list_dotfiles(Path("/nonexistent"))
        assert dotfiles == []
