"""Tests for the freeze command."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

import tomlkit

from dotf.exitcodes import ExitCode

if TYPE_CHECKING:
    from tests.conftest import DotfTestEnv


class TestFreezeBasicSymlinks:
    """Tests for basic symlink freezing functionality."""

    def test_freeze_symlinks_in_home_location(self, env: DotfTestEnv) -> None:
        """Freeze symlinks from ~/.name locations."""
        # Create dotfiles in the repository
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_file(env.repo / "vimrc", '" vim config')

        # Create symlinks in the home directory
        env.create_symlink("~/.bashrc", env.repo / "bashrc")
        env.create_symlink("~/.vimrc", env.repo / "vimrc")

        exit_code, stdout, stderr = env.run_dotf("-v", "freeze")

        assert exit_code == ExitCode.SUCCESS
        assert "frozen: ~/.bashrc -> bashrc" in stdout
        assert "frozen: ~/.vimrc -> vimrc" in stdout
        assert stderr == ""

        # Verify host file was created
        host_file_path = env.repo / "_hosts" / "testhost.testuser.toml"
        assert env.exists(host_file_path)

        # Verify host file contents
        content = env.read_file(host_file_path)
        doc = tomlkit.parse(content)
        installed_paths = cast(dict[str, Any], doc["installed_paths"])
        assert "bashrc" in installed_paths
        assert "vimrc" in installed_paths
        assert installed_paths["bashrc"] == "~/.bashrc"
        assert installed_paths["vimrc"] == "~/.vimrc"

    def test_freeze_symlinks_in_config_subdir(self, env: DotfTestEnv) -> None:
        """Freeze symlinks from ~/.config/app/name locations."""
        # Create dotfile in the repository
        env.create_file(env.repo / "init.lua", "-- nvim config")

        # Create .config structure and symlink
        env.create_dir("~/.config/nvim")
        env.create_symlink("~/.config/nvim/init.lua", env.repo / "init.lua")

        exit_code, stdout, stderr = env.run_dotf("-v", "freeze")

        assert exit_code == ExitCode.SUCCESS
        assert "frozen: ~/.config/nvim/init.lua -> init.lua" in stdout
        assert stderr == ""

        # Verify host file contents
        host_file_path = env.repo / "_hosts" / "testhost.testuser.toml"
        content = env.read_file(host_file_path)
        doc = tomlkit.parse(content)
        installed_paths = cast(dict[str, Any], doc["installed_paths"])
        assert installed_paths["init.lua"] == "~/.config/nvim/init.lua"

    def test_freeze_symlinks_in_config_direct(self, env: DotfTestEnv) -> None:
        """Freeze symlinks from ~/.config/name locations."""
        # Create dotfile in the repository
        env.create_file(env.repo / "starship.toml", "# starship config")

        # Create .config structure and symlink directly in .config
        env.create_dir("~/.config")
        env.create_symlink("~/.config/starship.toml", env.repo / "starship.toml")

        exit_code, stdout, stderr = env.run_dotf("-v", "freeze")

        assert exit_code == ExitCode.SUCCESS
        assert "frozen: ~/.config/starship.toml -> starship.toml" in stdout
        assert stderr == ""

        # Verify host file contents
        host_file_path = env.repo / "_hosts" / "testhost.testuser.toml"
        content = env.read_file(host_file_path)
        doc = tomlkit.parse(content)
        installed_paths = cast(dict[str, Any], doc["installed_paths"])
        assert installed_paths["starship.toml"] == "~/.config/starship.toml"

    def test_freeze_directory_symlink(self, env: DotfTestEnv) -> None:
        """Freeze symlinks pointing to directories in the repository."""
        # Create directory dotfile in the repository
        env.create_dir(env.repo / "nvim")
        env.create_file(env.repo / "nvim" / "init.lua", "-- nvim config")

        # Create symlink to directory
        env.create_dir("~/.config")
        env.create_symlink("~/.config/nvim", env.repo / "nvim")

        exit_code, stdout, stderr = env.run_dotf("-v", "freeze")

        assert exit_code == ExitCode.SUCCESS
        assert "frozen: ~/.config/nvim -> nvim" in stdout
        assert stderr == ""


class TestFreezeNonSymlinks:
    """Tests for files that exist but aren't symlinks."""

    def test_skip_regular_file_with_warning(self, env: DotfTestEnv) -> None:
        """Skip files that exist but aren't symlinks, with warning."""
        # Create dotfile in the repository
        env.create_file(env.repo / "bashrc", "# bash config in repo")

        # Create a regular file (not symlink) in home
        env.create_file("~/.bashrc", "# local bash config")

        exit_code, stdout, stderr = env.run_dotf("freeze")

        # Should fail because no symlinks were found
        assert exit_code == ExitCode.VALIDATION_FAILED
        assert "~/.bashrc looks like a match for bashrc but is not a symlink to it" in stderr
        assert "no symlinks found to freeze" in stderr

    def test_skip_regular_file_freeze_others(self, env: DotfTestEnv) -> None:
        """Skip non-symlink files but freeze valid symlinks."""
        # Create dotfiles in the repository
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_file(env.repo / "vimrc", '" vim config')

        # Create one regular file and one symlink
        env.create_file("~/.bashrc", "# local bash config")
        env.create_symlink("~/.vimrc", env.repo / "vimrc")

        exit_code, stdout, stderr = env.run_dotf("-v", "freeze")

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "~/.bashrc looks like a match for bashrc but is not a symlink to it" in stderr
        assert "frozen: ~/.vimrc -> vimrc" in stdout

        # Verify only vimrc was added to host file
        host_file_path = env.repo / "_hosts" / "testhost.testuser.toml"
        content = env.read_file(host_file_path)
        doc = tomlkit.parse(content)
        installed_paths = cast(dict[str, Any], doc["installed_paths"])
        assert "vimrc" in installed_paths
        assert "bashrc" not in installed_paths


class TestFreezeMultipleConfigMatches:
    """Tests for multiple matches in .config/*."""

    def test_multiple_config_matches_warning(self, env: DotfTestEnv) -> None:
        """Warning when dotfile found multiple times in ~/.config/*."""
        # Create dotfile in the repository
        env.create_file(env.repo / "init.lua", "-- config")
        env.create_file(env.repo / "bashrc", "# bash")

        # Create matches in multiple .config subdirectories
        env.create_dir("~/.config/nvim")
        env.create_dir("~/.config/wezterm")
        env.create_symlink("~/.config/nvim/init.lua", env.repo / "init.lua")
        env.create_symlink("~/.config/wezterm/init.lua", env.repo / "init.lua")

        # Also create a valid symlink for bashrc
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        exit_code, stdout, stderr = env.run_dotf("-v", "freeze")

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "init.lua found multiple times in '~/.config/*', not frozen:" in stderr
        assert "~/.config/nvim/init.lua" in stderr
        assert "~/.config/wezterm/init.lua" in stderr
        assert "frozen: ~/.bashrc -> bashrc" in stdout

        # Verify init.lua was NOT added to host file
        host_file_path = env.repo / "_hosts" / "testhost.testuser.toml"
        content = env.read_file(host_file_path)
        doc = tomlkit.parse(content)
        installed_paths = cast(dict[str, Any], doc["installed_paths"])
        assert "init.lua" not in installed_paths
        assert "bashrc" in installed_paths


class TestFreezeExpectedPaths:
    """Tests for expected_paths handling."""

    def test_auto_silence_missing_expected_paths(self, env: DotfTestEnv) -> None:
        """Auto-silence expected_paths not found in filesystem."""
        # Create dotf.toml with expected_paths
        env.create_dotf_toml(expected_paths=["bashrc", "vimrc", "zshrc"])

        # Create dotfiles in the repository
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_file(env.repo / "vimrc", '" vim config')
        env.create_file(env.repo / "zshrc", "# zsh config")

        # Only create symlink for bashrc
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        exit_code, stdout, stderr = env.run_dotf("-v", "freeze")

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "frozen: ~/.bashrc -> bashrc" in stdout
        assert "expected file vimrc was not found in filesystem and was automatically silenced" in stderr
        assert "expected file zshrc was not found in filesystem and was automatically silenced" in stderr

        # Verify silenced_paths in host file
        host_file_path = env.repo / "_hosts" / "testhost.testuser.toml"
        content = env.read_file(host_file_path)
        doc = tomlkit.parse(content)
        assert "global" in doc
        global_section = cast(dict[str, Any], doc["global"])
        assert "silenced_paths" in global_section
        silenced = cast(list[str], global_section["silenced_paths"])
        assert "vimrc" in silenced
        assert "zshrc" in silenced

    def test_expected_paths_found_not_silenced(self, env: DotfTestEnv) -> None:
        """Expected paths that are found are not silenced."""
        # Create dotf.toml with expected_paths
        env.create_dotf_toml(expected_paths=["bashrc", "vimrc"])

        # Create dotfiles in the repository
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_file(env.repo / "vimrc", '" vim config')

        # Create symlinks for both
        env.create_symlink("~/.bashrc", env.repo / "bashrc")
        env.create_symlink("~/.vimrc", env.repo / "vimrc")

        exit_code, stdout, stderr = env.run_dotf("-v", "freeze")

        assert exit_code == ExitCode.SUCCESS
        assert stderr == ""

        # Verify no silenced_paths in host file
        host_file_path = env.repo / "_hosts" / "testhost.testuser.toml"
        content = env.read_file(host_file_path)
        doc = tomlkit.parse(content)
        # global section should not exist or silenced_paths should be empty/missing
        global_section = cast(dict[str, Any], doc.get("global", {}))
        if "silenced_paths" in global_section:
            silenced = cast(list[str], global_section["silenced_paths"])
            assert len(silenced) == 0

    def test_expected_path_not_in_repo_not_silenced(self, env: DotfTestEnv) -> None:
        """Expected paths that don't exist in repo are not silenced."""
        # Create dotf.toml with expected_path that doesn't exist in repo
        env.create_dotf_toml(expected_paths=["nonexistent"])

        # Create a valid dotfile
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        exit_code, stdout, stderr = env.run_dotf("-v", "freeze")

        assert exit_code == ExitCode.SUCCESS
        # No warning about nonexistent because it's not in the repo
        assert "nonexistent" not in stderr

        # Verify no silenced_paths in host file
        host_file_path = env.repo / "_hosts" / "testhost.testuser.toml"
        content = env.read_file(host_file_path)
        doc = tomlkit.parse(content)
        global_section = cast(dict[str, Any], doc.get("global", {}))
        if "silenced_paths" in global_section:
            silenced = cast(list[str], global_section["silenced_paths"])
            assert len(silenced) == 0

    def test_not_symlink_expected_path_both_warnings(self, env: DotfTestEnv) -> None:
        """Both warnings printed when expected path exists but isn't symlink.

        Per spec: if a file exists but isn't a symlink, AND it's in expected_paths,
        both the 'not a symlink' warning AND the 'silenced' warning should print.
        """
        # Create expected_paths with bashrc
        env.create_dotf_toml(expected_paths=["bashrc"])

        # Create dotfile in repo
        env.create_file(env.repo / "bashrc", "# bash config in repo")

        # Create a regular file (NOT a symlink) at ~/.bashrc
        env.create_file("~/.bashrc", "# local bash config")

        # Create another dotfile with valid symlink so freeze can succeed
        env.create_file(env.repo / "vimrc", '" vim config')
        env.create_symlink("~/.vimrc", env.repo / "vimrc")

        exit_code, stdout, stderr = env.run_dotf("-v", "freeze")

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        # Should have BOTH warnings for bashrc
        assert "~/.bashrc looks like a match for bashrc but is not a symlink to it" in stderr
        assert "expected file bashrc was not found in filesystem and was automatically silenced" in stderr
        # vimrc should be frozen
        assert "frozen: ~/.vimrc -> vimrc" in stdout

        # Verify bashrc is in silenced_paths
        host_file_path = env.repo / "_hosts" / "testhost.testuser.toml"
        content = env.read_file(host_file_path)
        doc = tomlkit.parse(content)
        global_section = cast(dict[str, Any], doc["global"])
        silenced = cast(list[str], global_section["silenced_paths"])
        installed_paths = cast(dict[str, Any], doc["installed_paths"])
        assert "bashrc" in silenced
        assert "vimrc" in installed_paths


class TestFreezeHostFileExists:
    """Tests for host file already exists error."""

    def test_host_file_exists_error(self, env: DotfTestEnv) -> None:
        """Error when host file already exists."""
        # Create dotfile and symlink
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        # Create existing host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"vimrc": "~/.vimrc"},
        )

        exit_code, stdout, stderr = env.run_dotf("freeze")

        assert exit_code == ExitCode.HOST_FILE_EXISTS
        assert "cannot freeze environment to already existing host file" in stderr
        assert "testhost.testuser.toml" in stderr


class TestFreezeCustomHostUser:
    """Tests for custom hostname/username flags."""

    def test_custom_hostname_username(self, env: DotfTestEnv) -> None:
        """Freeze with custom hostname and username."""
        # Create dotfile and symlink
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        exit_code, stdout, stderr = env.run_dotf(
            "-v", "freeze", "-h", "customhost", "-u", "customuser"
        )

        assert exit_code == ExitCode.SUCCESS
        assert "frozen: ~/.bashrc -> bashrc" in stdout

        # Verify host file was created with custom names
        host_file_path = env.repo / "_hosts" / "customhost.customuser.toml"
        assert env.exists(host_file_path)

    def test_hostname_without_username_error(self, env: DotfTestEnv) -> None:
        """Error when -h provided without -u."""
        exit_code, stdout, stderr = env.run_dotf("freeze", "-h", "testhost")

        assert exit_code == ExitCode.INVALID_ARGS
        assert "both -h and -u must be specified together" in stderr

    def test_username_without_hostname_error(self, env: DotfTestEnv) -> None:
        """Error when -u provided without -h."""
        exit_code, stdout, stderr = env.run_dotf("freeze", "-u", "testuser")

        assert exit_code == ExitCode.INVALID_ARGS
        assert "both -h and -u must be specified together" in stderr


class TestFreezeRepoDetection:
    """Tests for repository detection during freeze."""

    def test_repo_not_found_error(self, env: DotfTestEnv) -> None:
        """Error when repository cannot be found."""
        # Remove the _dotf.toml file
        dotf_toml = env.repo / "_dotf.toml"
        if dotf_toml.exists():
            dotf_toml.unlink()

        exit_code, stdout, stderr = env.run_dotf("freeze")

        assert exit_code == ExitCode.REPO_NOT_FOUND

    def test_freeze_from_cwd_repo(self, env: DotfTestEnv) -> None:
        """Freeze works when run from repository directory."""
        # Create dotfile and symlink
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        # Run from within the repo directory
        exit_code, stdout, stderr = env.run_dotf("-v", "freeze", cwd=env.repo)

        assert exit_code == ExitCode.SUCCESS
        assert "frozen: ~/.bashrc -> bashrc" in stdout


class TestFreezeNoSymlinks:
    """Tests for when no symlinks are found."""

    def test_no_symlinks_found_error(self, env: DotfTestEnv) -> None:
        """Error when no symlinks are found to freeze."""
        # Create dotfile but no symlink
        env.create_file(env.repo / "bashrc", "# bash config")

        exit_code, stdout, stderr = env.run_dotf("freeze")

        assert exit_code == ExitCode.VALIDATION_FAILED
        assert "no symlinks found to freeze" in stderr

    def test_no_dotfiles_in_repo(self, env: DotfTestEnv) -> None:
        """Handles empty repository (only _ and . prefixed files)."""
        # Only create _dotf.toml (already created by fixture)
        # Add a hidden file
        env.create_file(env.repo / ".gitignore", "# git ignore")

        exit_code, stdout, stderr = env.run_dotf("freeze")

        assert exit_code == ExitCode.VALIDATION_FAILED
        assert "no symlinks found to freeze" in stderr


class TestFreezeCreateHostsDir:
    """Tests for _hosts directory creation."""

    def test_creates_hosts_directory(self, env: DotfTestEnv) -> None:
        """Creates _hosts directory if it doesn't exist."""
        import shutil

        # Remove _hosts directory
        hosts_dir = env.repo / "_hosts"
        if hosts_dir.exists():
            shutil.rmtree(hosts_dir)

        # Create dotfile and symlink
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        exit_code, stdout, stderr = env.run_dotf("-v", "freeze")

        assert exit_code == ExitCode.SUCCESS
        assert env.is_dir(env.repo / "_hosts")
        assert env.exists(env.repo / "_hosts" / "testhost.testuser.toml")


class TestFreezeSymlinkTargetValidation:
    """Tests for validating symlink targets."""

    def test_symlink_to_wrong_target_warning(self, env: DotfTestEnv) -> None:
        """Warning when symlink points to wrong location."""
        # Create dotfile in repo
        env.create_file(env.repo / "bashrc", "# bash config")

        # Create another file outside repo
        env.create_file("/tmp/other_bashrc", "# other bash config")

        # Create symlink pointing to wrong location
        env.create_symlink("~/.bashrc", "/tmp/other_bashrc")

        exit_code, stdout, stderr = env.run_dotf("freeze")

        assert exit_code == ExitCode.VALIDATION_FAILED
        assert "~/.bashrc looks like a match for bashrc but is not a symlink to it" in stderr

    def test_symlink_to_correct_target(self, env: DotfTestEnv) -> None:
        """Symlink pointing to correct repo location is frozen."""
        # Create dotfile in repo
        env.create_file(env.repo / "bashrc", "# bash config")

        # Create symlink pointing to correct location
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        exit_code, stdout, stderr = env.run_dotf("-v", "freeze")

        assert exit_code == ExitCode.SUCCESS
        assert "frozen: ~/.bashrc -> bashrc" in stdout


class TestFreezeExcludesPrefixedFiles:
    """Tests for excluding _ and . prefixed files."""

    def test_excludes_underscore_prefixed(self, env: DotfTestEnv) -> None:
        """Files starting with _ are excluded from freeze."""
        # Create prefixed file in repo
        env.create_file(env.repo / "_private", "# private config")
        env.create_file(env.repo / "bashrc", "# bash config")

        # Create symlinks for both
        env.create_symlink("~/._private", env.repo / "_private")
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        exit_code, stdout, stderr = env.run_dotf("-v", "freeze")

        assert exit_code == ExitCode.SUCCESS
        assert "bashrc" in stdout
        assert "_private" not in stdout

        # Verify _private was NOT added to host file
        host_file_path = env.repo / "_hosts" / "testhost.testuser.toml"
        content = env.read_file(host_file_path)
        doc = tomlkit.parse(content)
        installed_paths = cast(dict[str, Any], doc["installed_paths"])
        assert "_private" not in installed_paths

    def test_excludes_dot_prefixed(self, env: DotfTestEnv) -> None:
        """Files starting with . in repo are excluded from freeze."""
        # Create prefixed file in repo
        env.create_file(env.repo / ".hidden", "# hidden config")
        env.create_file(env.repo / "bashrc", "# bash config")

        # Create symlink
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        exit_code, stdout, stderr = env.run_dotf("-v", "freeze")

        assert exit_code == ExitCode.SUCCESS
        assert "bashrc" in stdout
        assert ".hidden" not in stdout


class TestFreezeVerboseOutput:
    """Tests for verbose output."""

    def test_verbose_shows_frozen_paths(self, env: DotfTestEnv) -> None:
        """Verbose mode shows frozen paths."""
        # Create dotfiles and symlinks
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_file(env.repo / "vimrc", '" vim config')
        env.create_symlink("~/.bashrc", env.repo / "bashrc")
        env.create_symlink("~/.vimrc", env.repo / "vimrc")

        exit_code, stdout, stderr = env.run_dotf("-v", "freeze")

        assert exit_code == ExitCode.SUCCESS
        assert "frozen: ~/.bashrc -> bashrc" in stdout
        assert "frozen: ~/.vimrc -> vimrc" in stdout

    def test_non_verbose_silent_on_success(self, env: DotfTestEnv) -> None:
        """Non-verbose mode produces no stdout on success."""
        # Create dotfile and symlink
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        exit_code, stdout, stderr = env.run_dotf("freeze")

        assert exit_code == ExitCode.SUCCESS
        assert stdout == ""
        assert stderr == ""


class TestFreezeHostnameSanitization:
    """Tests for hostname/username sanitization."""

    def test_sanitizes_hostname_special_chars(self, env: DotfTestEnv) -> None:
        """Sanitizes special characters in hostname."""
        # Create dotfile and symlink
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        exit_code, stdout, stderr = env.run_dotf(
            "-v", "freeze", "-h", "host@name!", "-u", "user"
        )

        assert exit_code == ExitCode.SUCCESS
        # File should be created with sanitized name
        host_file_path = env.repo / "_hosts" / "hostname.user.toml"
        assert env.exists(host_file_path)

    def test_sanitizes_to_empty_hostname_error(self, env: DotfTestEnv) -> None:
        """Error when hostname sanitizes to empty string."""
        # Create dotfile and symlink
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        exit_code, stdout, stderr = env.run_dotf(
            "freeze", "-h", "@@@@", "-u", "user"
        )

        assert exit_code == ExitCode.EDGE_CASE
        assert "no valid characters" in stderr

    def test_sanitizes_to_empty_username_error(self, env: DotfTestEnv) -> None:
        """Error when username sanitizes to empty string."""
        # Create dotfile and symlink
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_symlink("~/.bashrc", env.repo / "bashrc")

        exit_code, stdout, stderr = env.run_dotf(
            "freeze", "-h", "host", "-u", "###"
        )

        assert exit_code == ExitCode.EDGE_CASE
        assert "no valid characters" in stderr


class TestFreezeSearchPriority:
    """Tests for search location priority."""

    def test_home_location_takes_priority(self, env: DotfTestEnv) -> None:
        """~/.name takes priority over ~/.config/* locations."""
        # Create dotfile in repo
        env.create_file(env.repo / "bashrc", "# bash config")

        # Create symlinks in both locations
        env.create_symlink("~/.bashrc", env.repo / "bashrc")
        env.create_dir("~/.config/bash")
        env.create_symlink("~/.config/bash/bashrc", env.repo / "bashrc")

        exit_code, stdout, stderr = env.run_dotf("-v", "freeze")

        assert exit_code == ExitCode.SUCCESS
        # Should freeze the home location, not .config
        assert "frozen: ~/.bashrc -> bashrc" in stdout
        assert "~/.config/bash/bashrc" not in stdout

    def test_config_subdir_before_config_direct(self, env: DotfTestEnv) -> None:
        """~/.config/app/name is checked before ~/.config/name."""
        # Create dotfile in repo
        env.create_file(env.repo / "config.toml", "# config")

        # Create .config structure - only in subdirectory
        env.create_dir("~/.config")
        env.create_dir("~/.config/myapp")
        env.create_symlink("~/.config/myapp/config.toml", env.repo / "config.toml")

        exit_code, stdout, stderr = env.run_dotf("-v", "freeze")

        assert exit_code == ExitCode.SUCCESS
        assert "frozen: ~/.config/myapp/config.toml -> config.toml" in stdout
