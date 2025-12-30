"""Tests for host file parsing and writing."""

from __future__ import annotations

import pytest

from dotf.exitcodes import ExitCode
from dotf.hostfile import (
    HostFile,
    HostFileParseError,
    HostFileValidationError,
)
from tests.conftest import DotfTestEnv


class TestHostFileLoad:
    """Tests for HostFile.load()."""

    def test_load_valid_host_file(self, env: DotfTestEnv) -> None:
        """Parse a valid host file with installed_paths."""
        content = """\
[installed_paths]
bashrc = "~/.bashrc"
vimrc = "~/.vimrc"
"""
        host_file_path = env.create_file(
            env.repo / "_hosts" / "testhost.testuser.toml",
            content,
        )

        host_file = HostFile.load(host_file_path)

        assert host_file.installed_paths == {
            "bashrc": "~/.bashrc",
            "vimrc": "~/.vimrc",
        }

    def test_load_host_file_with_silenced_paths(self, env: DotfTestEnv) -> None:
        """Parse a host file with silenced_paths in global section."""
        content = """\
[installed_paths]
bashrc = "~/.bashrc"

[global]
silenced_paths = ["vimrc", "tmux.conf"]
"""
        host_file_path = env.create_file(
            env.repo / "_hosts" / "testhost.testuser.toml",
            content,
        )

        host_file = HostFile.load(host_file_path)

        assert host_file.installed_paths == {"bashrc": "~/.bashrc"}
        assert host_file.silenced_paths == ["vimrc", "tmux.conf"]

    def test_load_preserves_comments_on_roundtrip(self, env: DotfTestEnv) -> None:
        """Comments should be preserved when loading and saving."""
        content = """\
# This is a header comment
[installed_paths]
# Comment for bashrc
bashrc = "~/.bashrc"
vimrc = "~/.vimrc"  # inline comment

[global]
# Silenced paths comment
silenced_paths = ["tmux.conf"]
"""
        host_file_path = env.create_file(
            env.repo / "_hosts" / "testhost.testuser.toml",
            content,
        )

        host_file = HostFile.load(host_file_path)
        host_file.save(host_file_path)

        saved_content = env.read_file(host_file_path)

        # All comments should be preserved
        assert "# This is a header comment" in saved_content
        assert "# Comment for bashrc" in saved_content
        assert "# inline comment" in saved_content
        assert "# Silenced paths comment" in saved_content

    def test_load_invalid_toml_syntax(self, env: DotfTestEnv) -> None:
        """Invalid TOML syntax should raise HostFileParseError."""
        content = """\
[installed_paths]
bashrc = "~/.bashrc
"""  # Missing closing quote
        host_file_path = env.create_file(
            env.repo / "_hosts" / "testhost.testuser.toml",
            content,
        )

        with pytest.raises(HostFileParseError) as exc_info:
            HostFile.load(host_file_path)

        assert exc_info.value.exit_code == ExitCode.CONFIG_PARSE_ERROR
        assert "failed to parse" in str(exc_info.value)

    def test_load_missing_installed_paths_section(self, env: DotfTestEnv) -> None:
        """Missing [installed_paths] section should raise HostFileValidationError."""
        content = """\
[global]
silenced_paths = ["vimrc"]
"""
        host_file_path = env.create_file(
            env.repo / "_hosts" / "testhost.testuser.toml",
            content,
        )

        with pytest.raises(HostFileValidationError) as exc_info:
            HostFile.load(host_file_path)

        assert exc_info.value.exit_code == ExitCode.VALIDATION_FAILED
        assert "missing required [installed_paths] section" in str(exc_info.value)

    def test_load_empty_installed_paths_section(self, env: DotfTestEnv) -> None:
        """Empty [installed_paths] section should raise HostFileValidationError."""
        content = """\
[installed_paths]
"""
        host_file_path = env.create_file(
            env.repo / "_hosts" / "testhost.testuser.toml",
            content,
        )

        with pytest.raises(HostFileValidationError) as exc_info:
            HostFile.load(host_file_path)

        assert exc_info.value.exit_code == ExitCode.VALIDATION_FAILED
        assert "must contain at least one mapping" in str(exc_info.value)

    def test_load_key_starts_with_underscore(self, env: DotfTestEnv) -> None:
        """Key starting with _ should raise HostFileValidationError."""
        content = """\
[installed_paths]
_private = "~/.private"
"""
        host_file_path = env.create_file(
            env.repo / "_hosts" / "testhost.testuser.toml",
            content,
        )

        with pytest.raises(HostFileValidationError) as exc_info:
            HostFile.load(host_file_path)

        assert exc_info.value.exit_code == ExitCode.VALIDATION_FAILED
        assert "may not begin with . or _" in str(exc_info.value)

    def test_load_key_starts_with_dot(self, env: DotfTestEnv) -> None:
        """Key starting with . should raise HostFileValidationError."""
        content = """\
[installed_paths]
".hidden" = "~/.hidden"
"""
        host_file_path = env.create_file(
            env.repo / "_hosts" / "testhost.testuser.toml",
            content,
        )

        with pytest.raises(HostFileValidationError) as exc_info:
            HostFile.load(host_file_path)

        assert exc_info.value.exit_code == ExitCode.VALIDATION_FAILED
        assert "may not begin with . or _" in str(exc_info.value)

    def test_load_nonexistent_file(self, env: DotfTestEnv) -> None:
        """Loading a nonexistent file should raise HostFileParseError."""
        nonexistent = env.repo / "_hosts" / "nonexistent.toml"

        with pytest.raises(HostFileParseError) as exc_info:
            HostFile.load(nonexistent)

        assert exc_info.value.exit_code == ExitCode.CONFIG_PARSE_ERROR
        assert "failed to read" in str(exc_info.value)


class TestHostFileCreate:
    """Tests for HostFile.create()."""

    def test_create_with_installed_paths(self, env: DotfTestEnv) -> None:
        """Create a host file with installed_paths."""
        host_file = HostFile.create(
            installed_paths={"bashrc": "~/.bashrc", "vimrc": "~/.vimrc"}
        )

        assert host_file.installed_paths == {
            "bashrc": "~/.bashrc",
            "vimrc": "~/.vimrc",
        }
        assert host_file.silenced_paths == []

    def test_create_with_silenced_paths(self, env: DotfTestEnv) -> None:
        """Create a host file with both installed and silenced paths."""
        host_file = HostFile.create(
            installed_paths={"bashrc": "~/.bashrc"},
            silenced_paths=["vimrc", "tmux.conf"],
        )

        assert host_file.installed_paths == {"bashrc": "~/.bashrc"}
        assert host_file.silenced_paths == ["vimrc", "tmux.conf"]

    def test_create_empty_installed_paths_raises(self, env: DotfTestEnv) -> None:
        """Creating with empty installed_paths should raise."""
        with pytest.raises(HostFileValidationError) as exc_info:
            HostFile.create(installed_paths={})

        assert "must contain at least one mapping" in str(exc_info.value)

    def test_create_invalid_key_raises(self, env: DotfTestEnv) -> None:
        """Creating with invalid key should raise."""
        with pytest.raises(HostFileValidationError) as exc_info:
            HostFile.create(installed_paths={"_private": "~/.private"})

        assert "may not begin with . or _" in str(exc_info.value)

    def test_create_and_save(self, env: DotfTestEnv) -> None:
        """Create a host file and save it to disk."""
        host_file = HostFile.create(
            installed_paths={"bashrc": "~/.bashrc"},
            silenced_paths=["vimrc"],
        )

        save_path = env.repo / "_hosts" / "test.toml"
        host_file.save(save_path)

        # Load it back and verify
        loaded = HostFile.load(save_path)
        assert loaded.installed_paths == {"bashrc": "~/.bashrc"}
        assert loaded.silenced_paths == ["vimrc"]


class TestHostFileAddInstalledPath:
    """Tests for HostFile.add_installed_path()."""

    def test_add_installed_path(self, env: DotfTestEnv) -> None:
        """Adding a new installed path should appear at end of section."""
        content = """\
[installed_paths]
bashrc = "~/.bashrc"
"""
        host_file_path = env.create_file(
            env.repo / "_hosts" / "testhost.testuser.toml",
            content,
        )

        host_file = HostFile.load(host_file_path)
        host_file.add_installed_path("vimrc", "~/.vimrc")
        host_file.save(host_file_path)

        saved_content = env.read_file(host_file_path)

        # Verify the new entry is present
        assert 'vimrc = "~/.vimrc"' in saved_content

        # Verify bashrc comes before vimrc (order preserved)
        assert saved_content.index("bashrc") < saved_content.index("vimrc")

    def test_add_installed_path_preserves_comments(self, env: DotfTestEnv) -> None:
        """Adding a path should preserve existing comments."""
        content = """\
# Header comment
[installed_paths]
# bashrc comment
bashrc = "~/.bashrc"
"""
        host_file_path = env.create_file(
            env.repo / "_hosts" / "testhost.testuser.toml",
            content,
        )

        host_file = HostFile.load(host_file_path)
        host_file.add_installed_path("vimrc", "~/.vimrc")
        host_file.save(host_file_path)

        saved_content = env.read_file(host_file_path)
        assert "# Header comment" in saved_content
        assert "# bashrc comment" in saved_content

    def test_add_installed_path_invalid_name_raises(self, env: DotfTestEnv) -> None:
        """Adding a path with invalid name should raise."""
        host_file = HostFile.create(installed_paths={"bashrc": "~/.bashrc"})

        with pytest.raises(HostFileValidationError) as exc_info:
            host_file.add_installed_path("_private", "~/.private")

        assert "may not begin with . or _" in str(exc_info.value)

    def test_add_installed_path_dot_name_raises(self, env: DotfTestEnv) -> None:
        """Adding a path starting with . should raise."""
        host_file = HostFile.create(installed_paths={"bashrc": "~/.bashrc"})

        with pytest.raises(HostFileValidationError) as exc_info:
            host_file.add_installed_path(".hidden", "~/.hidden")

        assert "may not begin with . or _" in str(exc_info.value)


class TestHostFileAddSilencedPath:
    """Tests for HostFile.add_silenced_path()."""

    def test_add_silenced_path_new_section(self, env: DotfTestEnv) -> None:
        """Adding a silenced path should create global section if needed."""
        host_file = HostFile.create(installed_paths={"bashrc": "~/.bashrc"})

        host_file.add_silenced_path("vimrc")

        assert host_file.silenced_paths == ["vimrc"]

    def test_add_silenced_path_existing_section(self, env: DotfTestEnv) -> None:
        """Adding a silenced path should append to existing list."""
        host_file = HostFile.create(
            installed_paths={"bashrc": "~/.bashrc"},
            silenced_paths=["vimrc"],
        )

        host_file.add_silenced_path("tmux.conf")

        assert host_file.silenced_paths == ["vimrc", "tmux.conf"]

    def test_add_silenced_path_roundtrip(self, env: DotfTestEnv) -> None:
        """Adding a silenced path should persist through save/load."""
        host_file = HostFile.create(installed_paths={"bashrc": "~/.bashrc"})
        host_file.add_silenced_path("vimrc")

        save_path = env.repo / "_hosts" / "test.toml"
        host_file.save(save_path)

        loaded = HostFile.load(save_path)
        assert loaded.silenced_paths == ["vimrc"]


class TestHostFileHasDotfile:
    """Tests for HostFile.has_dotfile()."""

    def test_has_dotfile_in_installed_paths(self, env: DotfTestEnv) -> None:
        """has_dotfile returns True for entries in installed_paths."""
        host_file = HostFile.create(
            installed_paths={"bashrc": "~/.bashrc", "vimrc": "~/.vimrc"}
        )

        assert host_file.has_dotfile("bashrc") is True
        assert host_file.has_dotfile("vimrc") is True
        assert host_file.has_dotfile("unknown") is False

    def test_has_dotfile_in_silenced_paths(self, env: DotfTestEnv) -> None:
        """has_dotfile returns True for entries in silenced_paths."""
        host_file = HostFile.create(
            installed_paths={"bashrc": "~/.bashrc"},
            silenced_paths=["vimrc"],
        )

        assert host_file.has_dotfile("bashrc") is True
        assert host_file.has_dotfile("vimrc") is True
        assert host_file.has_dotfile("unknown") is False


class TestHostFileGetTarget:
    """Tests for HostFile.get_target()."""

    def test_get_target_exists(self, env: DotfTestEnv) -> None:
        """get_target returns the target path for installed dotfiles."""
        host_file = HostFile.create(
            installed_paths={"bashrc": "~/.bashrc", "vimrc": "~/.vimrc"}
        )

        assert host_file.get_target("bashrc") == "~/.bashrc"
        assert host_file.get_target("vimrc") == "~/.vimrc"

    def test_get_target_not_found(self, env: DotfTestEnv) -> None:
        """get_target returns None for unknown dotfiles."""
        host_file = HostFile.create(installed_paths={"bashrc": "~/.bashrc"})

        assert host_file.get_target("unknown") is None

    def test_get_target_silenced_returns_none(self, env: DotfTestEnv) -> None:
        """get_target returns None for silenced dotfiles (no target)."""
        host_file = HostFile.create(
            installed_paths={"bashrc": "~/.bashrc"},
            silenced_paths=["vimrc"],
        )

        assert host_file.get_target("vimrc") is None


class TestHostFileQuotedKeys:
    """Tests for TOML keys that need quoting."""

    def test_load_quoted_key(self, env: DotfTestEnv) -> None:
        """Keys with dots need to be quoted in TOML."""
        content = """\
[installed_paths]
"tmux.conf" = "~/.tmux.conf"
"""
        host_file_path = env.create_file(
            env.repo / "_hosts" / "testhost.testuser.toml",
            content,
        )

        host_file = HostFile.load(host_file_path)

        assert host_file.installed_paths == {"tmux.conf": "~/.tmux.conf"}

    def test_add_key_with_dot(self, env: DotfTestEnv) -> None:
        """Adding a key with a dot should work correctly."""
        host_file = HostFile.create(installed_paths={"bashrc": "~/.bashrc"})
        host_file.add_installed_path("tmux.conf", "~/.tmux.conf")

        assert host_file.installed_paths["tmux.conf"] == "~/.tmux.conf"


class TestHostFileEmptySilencedPaths:
    """Tests for edge cases with silenced_paths."""

    def test_load_no_global_section(self, env: DotfTestEnv) -> None:
        """silenced_paths should be empty if no global section."""
        content = """\
[installed_paths]
bashrc = "~/.bashrc"
"""
        host_file_path = env.create_file(
            env.repo / "_hosts" / "testhost.testuser.toml",
            content,
        )

        host_file = HostFile.load(host_file_path)

        assert host_file.silenced_paths == []

    def test_load_empty_silenced_paths(self, env: DotfTestEnv) -> None:
        """Empty silenced_paths array should work."""
        content = """\
[installed_paths]
bashrc = "~/.bashrc"

[global]
silenced_paths = []
"""
        host_file_path = env.create_file(
            env.repo / "_hosts" / "testhost.testuser.toml",
            content,
        )

        host_file = HostFile.load(host_file_path)

        assert host_file.silenced_paths == []
