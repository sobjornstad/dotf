"""Tests for path utilities."""

from __future__ import annotations

from pathlib import Path
from unittest import mock

import pytest

from dotf.exitcodes import ExitCode
from dotf.paths import (
    InvalidNameError,
    expand_path,
    find_dotfile_locations,
    make_relative_symlink,
    sanitize_name,
)
from tests.conftest import DotfTestEnv


class TestSanitizeName:
    """Tests for sanitize_name()."""

    def test_keeps_alphanumeric(self) -> None:
        """Keeps alphanumeric characters."""
        assert sanitize_name("hostname123") == "hostname123"

    def test_keeps_allowed_special_chars(self) -> None:
        """Keeps spaces, underscores, hyphens, and dots."""
        assert sanitize_name("my-host_1.local name") == "my-host_1.local name"

    def test_removes_special_chars(self) -> None:
        """Removes special characters."""
        assert sanitize_name("host@name!#$%^&*()") == "hostname"

    def test_removes_unicode(self) -> None:
        """Removes unicode characters."""
        assert sanitize_name("hôst_nàmé") == "hst_nm"

    def test_preserves_case(self) -> None:
        """Preserves character case."""
        assert sanitize_name("MyHost") == "MyHost"

    def test_empty_after_sanitization_raises(self) -> None:
        """Raises error when all characters are removed."""
        with pytest.raises(InvalidNameError) as exc_info:
            sanitize_name("@#$%")
        assert exc_info.value.exit_code == ExitCode.EDGE_CASE
        assert "no valid characters" in str(exc_info.value)

    def test_empty_input_raises(self) -> None:
        """Raises error for empty input."""
        with pytest.raises(InvalidNameError) as exc_info:
            sanitize_name("")
        assert exc_info.value.exit_code == ExitCode.EDGE_CASE


class TestExpandPath:
    """Tests for expand_path()."""

    def test_expands_tilde_alone(self) -> None:
        """Expands ~ to home directory."""
        with mock.patch("os.path.expanduser", return_value="/home/user"):
            result = expand_path("~")
        assert result == "/home/user"

    def test_expands_tilde_with_path(self) -> None:
        """Expands ~/path to home/path."""
        with mock.patch("os.path.expanduser", return_value="/home/user"):
            result = expand_path("~/dotfiles")
        assert result == "/home/user/dotfiles"

    def test_expands_home_var(self) -> None:
        """Expands $HOME variable."""
        with mock.patch.dict("os.environ", {"HOME": "/home/testuser"}):
            result = expand_path("/test/$HOME/file")
        assert result == "/test//home/testuser/file"

    def test_expands_custom_var(self) -> None:
        """Expands custom environment variable."""
        with mock.patch.dict("os.environ", {"CUSTOM_VAR": "value"}):
            result = expand_path("/path/$CUSTOM_VAR/file")
        assert result == "/path/value/file"

    def test_expands_var_with_underscore(self) -> None:
        """Variable names can contain underscores."""
        with mock.patch.dict("os.environ", {"MY_VAR_NAME": "value"}):
            result = expand_path("$MY_VAR_NAME")
        assert result == "value"

    def test_unset_var_becomes_empty(self) -> None:
        """Unset variables expand to empty string."""
        with mock.patch.dict("os.environ", {}, clear=True):
            result = expand_path("/path/$UNSET_VAR/file")
        assert result == "/path//file"

    def test_escaped_dollar_literal(self) -> None:
        r"""Escaped \$ becomes literal $."""
        result = expand_path(r"/path/\$VAR/file")
        assert result == "/path/$VAR/file"

    def test_escaped_backslash(self) -> None:
        r"""Escaped \\ becomes literal \."""
        result = expand_path(r"/path/\\backup/file")
        assert result == "/path/\\backup/file"

    def test_var_ends_at_punctuation(self) -> None:
        """Variable name ends at punctuation."""
        with mock.patch.dict("os.environ", {"VAR": "value"}):
            result = expand_path("$VAR.txt")
        assert result == "value.txt"

    def test_var_ends_at_slash(self) -> None:
        """Variable name ends at slash."""
        with mock.patch.dict("os.environ", {"VAR": "value"}):
            result = expand_path("$VAR/path")
        assert result == "value/path"

    def test_var_ends_at_space(self) -> None:
        """Variable name ends at space."""
        with mock.patch.dict("os.environ", {"VAR": "value"}):
            result = expand_path("$VAR file")
        assert result == "value file"

    def test_dollar_at_end(self) -> None:
        """Lone $ at end of string stays as $."""
        result = expand_path("/path/$")
        assert result == "/path/$"

    def test_dollar_before_non_alphanum(self) -> None:
        """$ followed by non-alphanumeric stays as $."""
        result = expand_path("/path/$/file")
        assert result == "/path/$/file"

    def test_multiple_vars(self) -> None:
        """Expands multiple variables in one path."""
        with mock.patch.dict("os.environ", {"VAR1": "a", "VAR2": "b"}):
            result = expand_path("$VAR1/$VAR2")
        assert result == "a/b"

    def test_no_expansion_needed(self) -> None:
        """Returns path unchanged when no expansion needed."""
        result = expand_path("/absolute/path/file.txt")
        assert result == "/absolute/path/file.txt"

    def test_backslash_not_before_special(self) -> None:
        """Backslash not before $ or \\ stays as backslash."""
        result = expand_path("/path\\name")
        assert result == "/path\\name"


class TestMakeRelativeSymlink:
    """Tests for make_relative_symlink()."""

    def test_creates_relative_symlink_same_dir(self, env: DotfTestEnv) -> None:
        """Creates relative symlink in same directory."""
        target = env.create_file(env.home / "target.txt", "content")
        link_path = env.home / "link.txt"

        make_relative_symlink(link_path, target)

        assert link_path.is_symlink()
        assert link_path.readlink() == Path("target.txt")
        assert link_path.read_text() == "content"

    def test_creates_relative_symlink_different_dir(self, env: DotfTestEnv) -> None:
        """Creates relative symlink to file in different directory."""
        target = env.create_file(env.repo / "bashrc", "config")
        link_path = env.home / ".bashrc"

        make_relative_symlink(link_path, target)

        assert link_path.is_symlink()
        # Should be relative path from home to repo
        assert str(link_path.readlink()) == "dotfiles/bashrc"
        assert link_path.read_text() == "config"

    def test_creates_relative_symlink_nested(self, env: DotfTestEnv) -> None:
        """Creates relative symlink across nested directories."""
        deep_dir = env.create_dir(env.home / "deep" / "nested" / "dir")
        target = env.create_file(env.repo / "vimrc", "vim config")
        link_path = deep_dir / ".vimrc"

        make_relative_symlink(link_path, target)

        assert link_path.is_symlink()
        # Should use .. to navigate up
        assert "../../../dotfiles/vimrc" in str(link_path.readlink())
        assert link_path.read_text() == "vim config"

    def test_creates_symlink_to_directory(self, env: DotfTestEnv) -> None:
        """Creates relative symlink to a directory."""
        target_dir = env.create_dir(env.repo / "vim")
        env.create_file(target_dir / "vimrc", "content")
        link_path = env.home / ".vim"

        make_relative_symlink(link_path, target_dir)

        assert link_path.is_symlink()
        assert link_path.is_dir()
        assert (link_path / "vimrc").read_text() == "content"


class TestFindDotfileLocations:
    """Tests for find_dotfile_locations()."""

    def test_finds_in_home_with_dot(self, env: DotfTestEnv) -> None:
        """Finds dotfile in home directory with leading dot."""
        bashrc = env.create_file(env.home / ".bashrc", "content")

        locations = find_dotfile_locations("bashrc", env.home)

        assert locations == [bashrc]

    def test_finds_symlink_in_home(self, env: DotfTestEnv) -> None:
        """Finds symlink in home directory."""
        env.create_file(env.repo / "bashrc", "content")
        bashrc = env.create_symlink(env.home / ".bashrc", env.repo / "bashrc")

        locations = find_dotfile_locations("bashrc", env.home)

        assert locations == [bashrc]

    def test_finds_in_config_subdir(self, env: DotfTestEnv) -> None:
        """Finds dotfile in ~/.config/app/ subdirectory."""
        config_dir = env.create_dir(env.home / ".config" / "nvim")
        init_lua = env.create_file(config_dir / "init.lua", "content")

        locations = find_dotfile_locations("init.lua", env.home)

        assert locations == [init_lua]

    def test_finds_multiple_in_config_subdirs(self, env: DotfTestEnv) -> None:
        """Returns all matches when dotfile exists in multiple .config subdirs."""
        nvim_dir = env.create_dir(env.home / ".config" / "nvim")
        vim_dir = env.create_dir(env.home / ".config" / "vim")
        nvim_config = env.create_file(nvim_dir / "init.lua", "nvim")
        vim_config = env.create_file(vim_dir / "init.lua", "vim")

        locations = find_dotfile_locations("init.lua", env.home)

        # Should return both matches (order may vary)
        assert len(locations) == 2
        assert nvim_config in locations
        assert vim_config in locations

    def test_finds_in_config_directly(self, env: DotfTestEnv) -> None:
        """Finds dotfile directly in ~/.config/ (not subdirectory)."""
        config_dir = env.create_dir(env.home / ".config")
        starship = env.create_file(config_dir / "starship.toml", "content")

        locations = find_dotfile_locations("starship.toml", env.home)

        assert locations == [starship]

    def test_home_takes_priority_over_config(self, env: DotfTestEnv) -> None:
        """Home directory match takes priority, doesn't check .config."""
        home_bashrc = env.create_file(env.home / ".bashrc", "home")
        config_dir = env.create_dir(env.home / ".config" / "bash")
        env.create_file(config_dir / "bashrc", "config")

        locations = find_dotfile_locations("bashrc", env.home)

        assert locations == [home_bashrc]

    def test_config_subdir_priority_over_direct(self, env: DotfTestEnv) -> None:
        """~/.config/app/name takes priority over ~/.config/name."""
        config_dir = env.create_dir(env.home / ".config")
        app_dir = env.create_dir(config_dir / "myapp")
        app_config = env.create_file(app_dir / "settings.ini", "app config")
        env.create_file(config_dir / "settings.ini", "direct config")

        locations = find_dotfile_locations("settings.ini", env.home)

        # Should find only in subdir, not directly in .config
        assert locations == [app_config]

    def test_not_found_returns_empty(self, env: DotfTestEnv) -> None:
        """Returns empty list when dotfile is not found."""
        locations = find_dotfile_locations("nonexistent", env.home)

        assert locations == []

    def test_config_dir_not_exists(self, env: DotfTestEnv) -> None:
        """Returns empty list when .config doesn't exist and not in home."""
        locations = find_dotfile_locations("config", env.home)

        assert locations == []

    def test_finds_directory_in_home(self, env: DotfTestEnv) -> None:
        """Finds directory in home with leading dot."""
        vim_dir = env.create_dir(env.home / ".vim")
        env.create_file(vim_dir / "vimrc", "content")

        locations = find_dotfile_locations("vim", env.home)

        assert locations == [vim_dir]

    def test_finds_broken_symlink_in_home(self, env: DotfTestEnv) -> None:
        """Finds broken symlink in home directory (target doesn't exist)."""
        # Create a symlink pointing to a non-existent target
        broken_link = env.home / ".bashrc"
        env._fs.create_symlink(str(broken_link), "/nonexistent/target")

        locations = find_dotfile_locations("bashrc", env.home)

        # Should find the broken symlink (exists() is False but is_symlink() is True)
        assert locations == [broken_link]

    def test_finds_broken_symlink_in_config_subdir(self, env: DotfTestEnv) -> None:
        """Finds broken symlink in ~/.config/app/ subdirectory."""
        config_dir = env.create_dir(env.home / ".config" / "nvim")
        broken_link = config_dir / "init.lua"
        env._fs.create_symlink(str(broken_link), "/nonexistent/target")

        locations = find_dotfile_locations("init.lua", env.home)

        assert locations == [broken_link]
