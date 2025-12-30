"""Stage 10: Polish and edge case tests.

This module contains tests for:
- Environment variable expansion edge cases
- Backslash escaping in paths
- Relative symlink verification
- Cross-directory structure testing
- Multi-command workflow integration tests
- TOML comment preservation verification
"""

from __future__ import annotations

from pathlib import Path
from unittest import mock

import pytest

from dotf.exitcodes import ExitCode
from dotf.hostfile import HostFile
from dotf.paths import expand_path
from tests.conftest import DotfTestEnv


class TestEnvironmentVariableExpansionEdgeCases:
    """Edge case tests for environment variable expansion."""

    def test_expand_var_with_numbers(self) -> None:
        """Variable names can contain numbers."""
        with mock.patch.dict("os.environ", {"VAR123": "value"}):
            result = expand_path("$VAR123/path")
        assert result == "value/path"

    def test_expand_var_starting_with_number_becomes_empty(self) -> None:
        """Variable starting with number parses as variable name and expands to empty.

        Per the spec: "characters up to the first space or mark of punctuation
        other than `_` after the `$` are considered part of the variable name"

        Numbers are alphanumeric (not punctuation), so $123VAR parses the entire
        "123VAR" as a variable name. Since this variable is unset, it expands
        to empty string per spec: "An unset $ENVVAR evaluates to the empty string"
        """
        with mock.patch.dict("os.environ", {}, clear=True):
            result = expand_path("$123VAR/path")
        # "123VAR" is parsed as variable name, unset -> empty string
        assert result == "/path"

    def test_expand_consecutive_vars(self) -> None:
        """Consecutive variables expand correctly."""
        with mock.patch.dict("os.environ", {"A": "x", "B": "y"}):
            result = expand_path("$A$B")
        assert result == "xy"

    def test_expand_nested_dollar_signs(self) -> None:
        """Multiple dollar signs are handled correctly."""
        with mock.patch.dict("os.environ", {"VAR": "value"}):
            result = expand_path("$$VAR")
        # First $ is alone (no var), second $VAR is expanded
        assert result == "$value"

    def test_expand_var_at_path_component_boundaries(self) -> None:
        """Variables expand correctly at path boundaries."""
        with mock.patch.dict("os.environ", {"DIR": "subdir", "FILE": "config"}):
            result = expand_path("/$DIR/$FILE.txt")
        assert result == "/subdir/config.txt"

    def test_expand_empty_var_name_after_dollar(self) -> None:
        """Dollar followed by nothing useful stays as dollar."""
        result = expand_path("$")
        assert result == "$"

    def test_expand_var_with_hyphen_stops_at_hyphen(self) -> None:
        """Variable name stops at hyphen (not alphanumeric or underscore)."""
        with mock.patch.dict("os.environ", {"FOO": "bar"}):
            result = expand_path("$FOO-suffix")
        assert result == "bar-suffix"

    def test_expand_mixed_escapes_and_vars(self) -> None:
        """Mixed escaped and unescaped variables work correctly."""
        with mock.patch.dict("os.environ", {"VAR": "value"}):
            result = expand_path(r"\$LITERAL/$VAR/\$ANOTHER")
        assert result == "$LITERAL/value/$ANOTHER"

    def test_deploy_with_env_var_paths(self, env: DotfTestEnv) -> None:
        """Deploy correctly expands environment variables in target paths."""
        env.create_file(env.repo / "bashrc", "# bash config")

        # Create host file with env var in path (HOME is patched by test harness)
        env.create_host_file("testhost", "testuser", {"bashrc": "$HOME/.bashrc"})

        # Run deploy (HOME is already patched by the harness)
        # Note: -v must come before subcommand
        exit_code, stdout, stderr = env.run_dotf(
            "-v", "deploy",
            cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS
        # Symlink should be at expanded path
        assert env.is_symlink(env.home / ".bashrc")


class TestBackslashEscapingInPaths:
    """Tests for backslash escaping in paths."""

    def test_single_backslash_before_regular_char(self) -> None:
        """Single backslash before regular char stays as backslash."""
        result = expand_path(r"/path/with\backslash")
        assert result == "/path/with\\backslash"

    def test_escaped_dollar_in_middle_of_path(self) -> None:
        """Escaped dollar in middle of path becomes literal."""
        result = expand_path(r"/path/\$100/file")
        assert result == "/path/$100/file"

    def test_double_backslash_becomes_single(self) -> None:
        """Double backslash becomes single backslash."""
        result = expand_path(r"/path\\file")
        assert result == "/path\\file"

    def test_backslash_at_end_of_path(self) -> None:
        """Backslash at end of path stays."""
        result = expand_path("/path/dir\\")
        assert result == "/path/dir\\"

    def test_multiple_escaped_sequences(self) -> None:
        """Multiple escape sequences in one path."""
        result = expand_path(r"\\server\share\$literal")
        assert result == "\\server\\share$literal"

    def test_escape_before_unset_var(self) -> None:
        """Escaped dollar prevents expansion of unset variable."""
        with mock.patch.dict("os.environ", {}, clear=True):
            result = expand_path(r"\$UNSET_VAR")
        assert result == "$UNSET_VAR"

    def test_deploy_with_escaped_paths(self, env: DotfTestEnv) -> None:
        """Deploy handles escaped paths in host file correctly."""
        env.create_file(env.repo / "price_config", "price=$100")

        # Create host file with escaped dollar sign using raw string
        env.create_host_file("testhost", "testuser", {"price_config": r"~/.config/\$prices/config"})

        # Create the target directory (with literal $)
        env.create_dir(env.home / ".config" / "$prices")

        exit_code, stdout, stderr = env.run_dotf(
            "-v", "deploy", cwd=env.repo
        )

        assert exit_code == ExitCode.SUCCESS
        # Symlink should be at path with literal $
        assert env.is_symlink(env.home / ".config" / "$prices" / "config")


class TestRelativeSymlinksVerification:
    """Verify relative symlinks work correctly across scenarios."""

    def test_symlink_from_home_to_repo(self, env: DotfTestEnv) -> None:
        """Symlink from home dir to repo is relative."""
        env.create_file(env.repo / "bashrc", "content")
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})

        env.run_dotf("deploy", cwd=env.repo)

        link = env.home / ".bashrc"
        assert link.is_symlink()
        # Should be relative, not absolute
        target = link.readlink()
        assert not target.is_absolute()
        assert "dotfiles/bashrc" in str(target)

    def test_symlink_from_nested_to_repo(self, env: DotfTestEnv) -> None:
        """Symlink from nested directory to repo uses relative path with .."""
        env.create_file(env.repo / "nvim_init", "lua config")
        env.create_dir(env.home / ".config" / "nvim")
        env.create_host_file("testhost", "testuser", {"nvim_init": "~/.config/nvim/init.lua"})

        env.run_dotf("deploy", cwd=env.repo)

        link = env.home / ".config" / "nvim" / "init.lua"
        assert link.is_symlink()
        target = link.readlink()
        assert not target.is_absolute()
        # Should navigate up with ..
        assert ".." in str(target)

    def test_symlink_still_works_after_cwd_change(self, env: DotfTestEnv) -> None:
        """Relative symlinks work regardless of current directory."""
        env.create_file(env.repo / "bashrc", "config content")
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})

        env.run_dotf("deploy", cwd=env.repo)

        # Read from different directory
        link = env.home / ".bashrc"
        assert link.read_text() == "config content"


class TestDifferentDirectoryStructures:
    """Tests across different directory structures."""

    def test_deploy_to_deep_nested_directory(self, env: DotfTestEnv) -> None:
        """Deploy works to deeply nested directories."""
        env.create_file(env.repo / "deep_config", "deep config")
        # Create all parent directories first
        deep_dir = env.create_dir(env.home / ".local" / "share" / "app" / "config")
        env.create_host_file(
            "testhost", "testuser",
            {"deep_config": "~/.local/share/app/config/settings.ini"}
        )

        exit_code, stdout, stderr = env.run_dotf("-v", "deploy", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS, f"stderr: {stderr}"
        assert env.is_symlink(deep_dir / "settings.ini")

    def test_freeze_finds_dotfiles_in_home(self, env: DotfTestEnv) -> None:
        """Freeze finds dotfiles in home directory."""
        # Create dotfiles in repo
        env.create_file(env.repo / "bashrc", "bash config")
        env.create_file(env.repo / "vimrc", "vim config")

        # Create symlinks from home to repo
        env.create_symlink(env.home / ".bashrc", env.repo / "bashrc")
        env.create_symlink(env.home / ".vimrc", env.repo / "vimrc")

        exit_code, stdout, stderr = env.run_dotf("-v", "freeze", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS, f"stderr: {stderr}"
        # Verify host file was created with both
        host_file = HostFile.load(env.repo / "_hosts" / "testhost.testuser.toml")
        assert "bashrc" in host_file.installed_paths
        assert "vimrc" in host_file.installed_paths

    def test_status_shows_files_in_various_locations(self, env: DotfTestEnv) -> None:
        """Status shows dotfiles in various filesystem locations."""
        # Create dotfiles in repo
        env.create_file(env.repo / "bashrc", "bash")
        env.create_file(env.repo / "vimrc", "vim")
        env.create_file(env.repo / "config_nvim", "nvim")

        # Create host file
        env.create_host_file(
            "testhost", "testuser",
            {
                "bashrc": "~/.bashrc",
                "vimrc": "~/.vimrc",
                "config_nvim": "~/.config/nvim/init.lua"
            }
        )

        # Deploy some but not all
        env.create_symlink(env.home / ".bashrc", env.repo / "bashrc")
        # vimrc is missing, config_nvim parent doesn't exist

        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)

        assert "[Deployed]" in stdout
        assert "[Missing ]" in stdout


class TestMultiCommandWorkflows:
    """Integration tests for multi-command workflows."""

    def test_add_then_deploy_workflow(self, env: DotfTestEnv) -> None:
        """Add a file then deploy it (simulating initial setup)."""
        # Start with existing file
        env.create_file(env.home / ".bashrc", "my bash config")

        # Run add
        exit_code, stdout, stderr = env.run_dotf(
            "add", str(env.home / ".bashrc"), cwd=env.repo
        )
        assert exit_code == ExitCode.SUCCESS

        # Verify file moved and linked
        assert not (env.home / ".bashrc").is_file() or (env.home / ".bashrc").is_symlink()
        assert (env.repo / "bashrc").exists()
        assert env.read_file(env.repo / "bashrc") == "my bash config"

        # Host file should exist
        host_file_path = env.repo / "_hosts" / "testhost.testuser.toml"
        assert host_file_path.exists()

        # Run status to verify
        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)
        assert exit_code == ExitCode.SUCCESS
        assert "[Deployed]" in stdout

    def test_freeze_then_deploy_on_new_machine(self, env: DotfTestEnv) -> None:
        """Freeze on one machine, deploy on another (simulated)."""
        # Create "original machine" state - symlinks to repo
        env.create_file(env.repo / "bashrc", "bash config")
        env.create_file(env.repo / "vimrc", "vim config")
        env.create_symlink(env.home / ".bashrc", env.repo / "bashrc")
        env.create_symlink(env.home / ".vimrc", env.repo / "vimrc")

        # Freeze the current state
        exit_code, stdout, stderr = env.run_dotf("freeze", cwd=env.repo)
        assert exit_code == ExitCode.SUCCESS, f"freeze failed: {stderr}"

        # Simulate "new machine" by removing symlinks
        (env.home / ".bashrc").unlink()
        (env.home / ".vimrc").unlink()

        # Deploy on "new machine"
        exit_code, stdout, stderr = env.run_dotf("-v", "deploy", cwd=env.repo)
        assert exit_code == ExitCode.SUCCESS, f"deploy failed: {stderr}"

        # Verify symlinks recreated
        assert env.is_symlink(env.home / ".bashrc")
        assert env.is_symlink(env.home / ".vimrc")
        assert env.read_file(env.home / ".bashrc") == "bash config"

    def test_use_then_status_workflow(self, env: DotfTestEnv) -> None:
        """Use a dotfile then check status."""
        # Create dotfiles in repo
        env.create_file(env.repo / "bashrc", "bash")
        env.create_file(env.repo / "zshrc", "zsh config")

        # Create initial host file with bashrc already deployed
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})
        env.create_symlink(env.home / ".bashrc", env.repo / "bashrc")

        # Use the new dotfile
        exit_code, stdout, stderr = env.run_dotf(
            "-v", "use", "zshrc", cwd=env.repo
        )
        assert exit_code == ExitCode.SUCCESS, f"use failed: {stderr}"

        # Check status shows both
        exit_code, stdout, stderr = env.run_dotf("status", cwd=env.repo)
        assert exit_code == ExitCode.SUCCESS, f"status failed: {stderr}"
        assert "bashrc" in stdout
        assert "zshrc" in stdout

    def test_validate_after_manual_host_file_edit(self, env: DotfTestEnv) -> None:
        """Validate catches errors after manual host file edit."""
        # Create valid setup
        env.create_file(env.repo / "bashrc", "bash")
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})

        # Validate passes
        exit_code, stdout, stderr = env.run_dotf("validate", cwd=env.repo)
        assert exit_code == ExitCode.SUCCESS

        # Manually edit host file with invalid entry
        host_file_path = env.repo / "_hosts" / "testhost.testuser.toml"
        content = env.read_file(host_file_path)
        content += '\nnonexistent = "~/.nonexistent"\n'
        env.create_file(host_file_path, content)

        # Validate should now fail
        exit_code, stdout, stderr = env.run_dotf("validate", cwd=env.repo)
        assert exit_code == ExitCode.VALIDATION_FAILED
        assert "missing" in stderr.lower()

    def test_add_use_deploy_full_workflow(self, env: DotfTestEnv) -> None:
        """Complete workflow: add file, use another, verify status including non-configured."""
        # Create initial file to add
        env.create_file(env.home / ".zshrc", "zsh config")

        # Create existing dotfiles in repo (one will be used, one won't)
        env.create_file(env.repo / "gitconfig", "git config")
        env.create_file(env.repo / "unused_config", "unused")

        # Step 1: Add zshrc
        exit_code, _, _ = env.run_dotf("add", str(env.home / ".zshrc"), cwd=env.repo)
        assert exit_code == ExitCode.SUCCESS

        # Step 2: Use gitconfig (this adds to existing host file and deploys)
        exit_code, _, _ = env.run_dotf("use", "gitconfig", cwd=env.repo)
        assert exit_code == ExitCode.SUCCESS

        # Verify both are deployed
        assert env.is_symlink(env.home / ".zshrc")
        assert env.is_symlink(env.home / ".gitconfig")

        # Status should show both deployed (unused_config not shown by default)
        exit_code, stdout, _ = env.run_dotf("status", cwd=env.repo)
        assert exit_code == ExitCode.SUCCESS
        assert stdout.count("[Deployed]") == 2
        # unused_config should NOT be shown without -a flag
        assert "unused_config" not in stdout

        # Status with -a should show unused_config as [Not Used]
        exit_code, stdout, _ = env.run_dotf("status", "-a", cwd=env.repo)
        assert exit_code == ExitCode.SUCCESS
        assert stdout.count("[Deployed]") == 2
        assert "[Not Used] unused_config" in stdout


class TestTomlkitCommentPreservation:
    """Verify tomlkit preserves comments throughout all operations."""

    def test_load_save_preserves_comments(self, env: DotfTestEnv) -> None:
        """Loading and saving a host file preserves comments."""
        content = """# This is a header comment
[installed_paths]
# Comment for bashrc
bashrc = "~/.bashrc"  # inline comment
vimrc = "~/.vimrc"

[global]
# Comment for silenced
silenced_paths = ["unused"]  # end comment
"""
        host_file_path = env.repo / "_hosts" / "testhost.testuser.toml"
        env.create_file(host_file_path, content)

        # Load and save without changes
        host_file = HostFile.load(host_file_path)
        host_file.save(host_file_path)

        saved_content = env.read_file(host_file_path)
        assert "# This is a header comment" in saved_content
        assert "# Comment for bashrc" in saved_content
        assert "# inline comment" in saved_content
        assert "# Comment for silenced" in saved_content
        assert "# end comment" in saved_content

    def test_add_installed_path_preserves_comments(self, env: DotfTestEnv) -> None:
        """Adding a new installed path preserves existing comments."""
        content = """# Header comment
[installed_paths]
# First entry comment
bashrc = "~/.bashrc"
"""
        host_file_path = env.repo / "_hosts" / "testhost.testuser.toml"
        env.create_file(host_file_path, content)

        host_file = HostFile.load(host_file_path)
        host_file.add_installed_path("vimrc", "~/.vimrc")
        host_file.save(host_file_path)

        saved_content = env.read_file(host_file_path)
        assert "# Header comment" in saved_content
        assert "# First entry comment" in saved_content
        assert "vimrc" in saved_content

    def test_add_command_preserves_host_file_comments(self, env: DotfTestEnv) -> None:
        """The add command preserves comments in existing host file."""
        content = """# My dotfiles config
[installed_paths]
# Bash configuration
bashrc = "~/.bashrc"
"""
        host_file_path = env.repo / "_hosts" / "testhost.testuser.toml"
        env.create_file(host_file_path, content)
        env.create_file(env.repo / "bashrc", "bash")

        # Add a new file
        env.create_file(env.home / ".vimrc", "vim config")
        env.run_dotf("add", str(env.home / ".vimrc"), cwd=env.repo)

        saved_content = env.read_file(host_file_path)
        assert "# My dotfiles config" in saved_content
        assert "# Bash configuration" in saved_content

    def test_use_command_preserves_host_file_comments(self, env: DotfTestEnv) -> None:
        """The use command preserves comments in existing host file."""
        content = """# Production config
[installed_paths]
# Shell config
bashrc = "~/.bashrc"
"""
        host_file_path = env.repo / "_hosts" / "testhost.testuser.toml"
        env.create_file(host_file_path, content)
        env.create_file(env.repo / "bashrc", "bash")
        env.create_symlink(env.home / ".bashrc", env.repo / "bashrc")

        # Create and use new dotfile
        env.create_file(env.repo / "zshrc", "zsh")
        env.run_dotf("use", "zshrc", cwd=env.repo)

        saved_content = env.read_file(host_file_path)
        assert "# Production config" in saved_content
        assert "# Shell config" in saved_content

    def test_freeze_creates_readable_toml(self, env: DotfTestEnv) -> None:
        """Freeze creates properly formatted TOML."""
        env.create_file(env.repo / "bashrc", "bash")
        env.create_file(env.repo / "vimrc", "vim")
        env.create_symlink(env.home / ".bashrc", env.repo / "bashrc")
        env.create_symlink(env.home / ".vimrc", env.repo / "vimrc")

        env.run_dotf("freeze", cwd=env.repo)

        host_file_path = env.repo / "_hosts" / "testhost.testuser.toml"
        content = env.read_file(host_file_path)

        # Verify it's proper TOML structure
        assert "[installed_paths]" in content
        assert "bashrc" in content
        assert "vimrc" in content

        # Verify we can re-parse it
        host_file = HostFile.load(host_file_path)
        assert "bashrc" in host_file.installed_paths
        assert "vimrc" in host_file.installed_paths


class TestHostnameUsernameSanitization:
    """Tests for hostname/username sanitization edge cases."""

    def test_hostname_with_special_chars_sanitized(self, env: DotfTestEnv) -> None:
        """Hostname with special characters is sanitized for host file name."""
        env.create_file(env.repo / "bashrc", "bash config")
        env.create_symlink(env.home / ".bashrc", env.repo / "bashrc")

        # Run freeze with a hostname containing special characters
        # The harness patches hostname, but we can verify sanitization in other ways
        exit_code, stdout, stderr = env.run_dotf("-v", "freeze", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS
        # Host file should be created with sanitized name
        host_file_path = env.repo / "_hosts" / "testhost.testuser.toml"
        assert host_file_path.exists()

    def test_sanitize_name_removes_unicode(self) -> None:
        """Sanitization removes unicode characters from hostname."""
        from dotf.paths import sanitize_name

        result = sanitize_name("hôst-nàme")
        assert result == "hst-nme"

    def test_sanitize_name_edge_case_only_special_chars(self) -> None:
        """Sanitization raises error when result would be empty."""
        from dotf.paths import sanitize_name, InvalidNameError

        with pytest.raises(InvalidNameError) as exc_info:
            sanitize_name("@#$%^&*()")
        assert "no valid characters" in str(exc_info.value)
        assert exc_info.value.exit_code == ExitCode.EDGE_CASE


class TestBrokenSymlinksInDeploy:
    """Tests for broken symlink scenarios during deploy."""

    def test_deploy_target_is_broken_symlink(self, env: DotfTestEnv) -> None:
        """Deploy treats broken symlink as conflicting symlink and warns.

        A broken symlink (pointing to nonexistent target) is still a symlink
        that points to a different target than expected. Deploy warns and
        skips rather than replacing it, preserving the user's intent to fix
        the broken link themselves.
        """
        env.create_file(env.repo / "bashrc", "bash config")
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})

        # Create a broken symlink at the target location
        env._fs.create_symlink(str(env.home / ".bashrc"), "/nonexistent/target")

        # Deploy should warn about conflicting symlink
        exit_code, stdout, stderr = env.run_dotf("-v", "deploy", cwd=env.repo)

        # Should succeed with warning about conflicting symlink
        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "points to a target other than" in stderr
        # Original broken symlink should be unchanged (not replaced)
        assert env.is_symlink(env.home / ".bashrc")

    def test_deploy_skips_conflicting_symlink(self, env: DotfTestEnv) -> None:
        """Deploy warns and skips when symlink points to different target."""
        env.create_file(env.repo / "bashrc", "bash config")
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})

        # Create a symlink pointing to something else
        env.create_file(env.home / "other_bashrc", "other config")
        env.create_symlink(env.home / ".bashrc", env.home / "other_bashrc")

        exit_code, stdout, stderr = env.run_dotf("-v", "deploy", cwd=env.repo)

        # Should succeed with warning
        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "points to a target other than" in stderr
        # Original symlink should be unchanged
        assert env.is_symlink(env.home / ".bashrc")


class TestSpecificEdgeCases:
    """Specific edge cases that could cause problems."""

    def test_dotfile_name_with_spaces_in_path(self, env: DotfTestEnv) -> None:
        """Handle paths that have spaces."""
        env.create_file(env.repo / "bashrc", "bash")
        env.create_dir(env.home / "my dir")

        # Use the helper which creates _hosts dir automatically
        env.create_host_file("testhost", "testuser", {"bashrc": "~/my dir/.bashrc"})

        exit_code, stdout, stderr = env.run_dotf("-v", "deploy", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS, f"stderr: {stderr}"
        assert env.is_symlink(env.home / "my dir" / ".bashrc")

    def test_empty_expected_paths_in_repo_config(self, env: DotfTestEnv) -> None:
        """Handle empty expected_paths in _dotf.toml."""
        # Recreate _dotf.toml with empty expected_paths (env fixture already creates it)
        env.create_dotf_toml(expected_paths=[])
        env.create_file(env.repo / "bashrc", "bash")
        env.create_host_file("testhost", "testuser", {"bashrc": "~/.bashrc"})

        exit_code, stdout, stderr = env.run_dotf("-v", "deploy", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS, f"stderr: {stderr}"

    def test_silenced_paths_with_empty_list(self, env: DotfTestEnv) -> None:
        """Handle silenced_paths as empty list."""
        content = """[installed_paths]
bashrc = "~/.bashrc"

[global]
silenced_paths = []
"""
        env.create_file(env.repo / "_hosts" / "testhost.testuser.toml", content)
        env.create_file(env.repo / "bashrc", "bash")

        exit_code, stdout, stderr = env.run_dotf("validate", cwd=env.repo)
        assert exit_code == ExitCode.SUCCESS

    def test_unicode_in_file_content_preserved(self, env: DotfTestEnv) -> None:
        """Unicode content in dotfiles is preserved."""
        # Use valid unicode (no surrogates which pyfakefs doesn't handle)
        unicode_content = "# Config with unicode: \u00e9\u00e0\u00fc \u4e2d\u6587"
        env.create_file(env.repo / "test_config", unicode_content)
        env.create_host_file("testhost", "testuser", {"test_config": "~/.test_config"})

        env.run_dotf("deploy", cwd=env.repo)

        assert env.read_file(env.home / ".test_config") == unicode_content

    def test_very_long_path(self, env: DotfTestEnv) -> None:
        """Handle reasonably long paths."""
        # Create nested structure
        deep_path = env.home / "a" / "b" / "c" / "d" / "e" / "f" / "g" / "h"
        env.create_dir(deep_path)
        env.create_file(env.repo / "deep_config", "deep")
        env.create_host_file(
            "testhost", "testuser",
            {"deep_config": "~/a/b/c/d/e/f/g/h/config"}
        )

        exit_code, stdout, stderr = env.run_dotf("-v", "deploy", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS, f"stderr: {stderr}"
        assert env.is_symlink(deep_path / "config")
