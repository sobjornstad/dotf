"""Tests for the validate command."""

from __future__ import annotations

from typing import TYPE_CHECKING

from dotf.exitcodes import ExitCode

if TYPE_CHECKING:
    from tests.conftest import DotfTestEnv


class TestValidateSingleHostFile:
    """Tests for validating a single host file."""

    def test_valid_single_host_file(self, env: DotfTestEnv) -> None:
        """Valid single host file passes validation."""
        # Create dotfiles in the repository
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_file(env.repo / "vimrc", "\" vim config")

        # Create a valid host file
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc", "vimrc": "~/.vimrc"},
        )

        exit_code, stdout, stderr = env.run_dotf(
            "-v", "validate", "-h", "testhost", "-u", "testuser"
        )

        assert exit_code == ExitCode.SUCCESS
        assert "valid: testhost.testuser.toml" in stdout
        assert stderr == ""

    def test_host_file_not_found(self, env: DotfTestEnv) -> None:
        """Error when specified host file doesn't exist."""
        exit_code, stdout, stderr = env.run_dotf(
            "validate", "-h", "missing", "-u", "user"
        )

        assert exit_code == ExitCode.HOST_FILE_NOT_FOUND
        assert "host file not found" in stderr


class TestValidateAllHostFiles:
    """Tests for validating all host files."""

    def test_valid_all_host_files(self, env: DotfTestEnv) -> None:
        """Multiple valid host files pass validation."""
        # Create dotfiles in the repository
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_file(env.repo / "vimrc", "\" vim config")

        # Create multiple valid host files
        env.create_host_file(
            "host1",
            "user1",
            {"bashrc": "~/.bashrc"},
        )
        env.create_host_file(
            "host2",
            "user2",
            {"vimrc": "~/.vimrc"},
        )

        exit_code, stdout, stderr = env.run_dotf("-v", "validate")

        assert exit_code == ExitCode.SUCCESS
        assert "valid: 2 host file(s)" in stdout
        assert stderr == ""

    def test_no_hosts_directory(self, env: DotfTestEnv) -> None:
        """Error when _hosts directory doesn't exist."""
        import shutil

        # Remove the _hosts directory
        hosts_dir = env.repo / "_hosts"
        if hosts_dir.exists():
            shutil.rmtree(hosts_dir)

        exit_code, stdout, stderr = env.run_dotf("validate")

        assert exit_code == ExitCode.VALIDATION_FAILED
        assert "no _hosts directory" in stderr

    def test_no_host_files(self, env: DotfTestEnv) -> None:
        """Error when no host files exist in _hosts directory."""
        # _hosts directory exists but is empty (created by env fixture)
        exit_code, stdout, stderr = env.run_dotf("validate")

        assert exit_code == ExitCode.VALIDATION_FAILED
        assert "no host files in dotfiles repository" in stderr

    def test_multiple_host_files_one_fails(self, env: DotfTestEnv) -> None:
        """When validating all files, one failure still checks and reports all errors."""
        # Create dotfiles in the repository
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_file(env.repo / "vimrc", "\" vim config")

        # Create one valid host file
        env.create_host_file(
            "host1",
            "user1",
            {"bashrc": "~/.bashrc"},
        )

        # Create one invalid host file (references missing dotfile)
        env.create_host_file(
            "host2",
            "user2",
            {"nonexistent": "~/.nonexistent"},
        )

        # Create another invalid host file (different error)
        env.create_file(env.repo / "real_config", "# real")
        env.create_symlink(env.repo / "link_config", env.repo / "real_config")
        env.create_host_file(
            "host3",
            "user3",
            {"link_config": "~/.link_config"},
        )

        exit_code, stdout, stderr = env.run_dotf("validate")

        assert exit_code == ExitCode.VALIDATION_FAILED
        # Should report errors from both invalid files
        assert "host2.user2.toml" in stderr
        assert "nonexistent" in stderr
        assert "host3.user3.toml" in stderr or "link_config" in stderr
        assert "may not be symlinks" in stderr


class TestValidateMissingPaths:
    """Tests for missing path validation."""

    def test_missing_dotfile_in_repo(self, env: DotfTestEnv) -> None:
        """Error when host file references non-existent dotfile."""
        # Create host file referencing non-existent dotfile
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc"},  # bashrc doesn't exist in repo
        )

        exit_code, stdout, stderr = env.run_dotf("validate")

        assert exit_code == ExitCode.VALIDATION_FAILED
        assert "references missing bashrc" in stderr

    def test_missing_silenced_path(self, env: DotfTestEnv) -> None:
        """Error when silenced path doesn't exist in repository."""
        # Create a dotfile for installed_paths
        env.create_file(env.repo / "bashrc", "# bash config")

        # Create host file with non-existent silenced path
        env.create_host_file(
            "testhost",
            "testuser",
            {"bashrc": "~/.bashrc"},
            silenced_paths=["nonexistent"],
        )

        exit_code, stdout, stderr = env.run_dotf("validate")

        assert exit_code == ExitCode.VALIDATION_FAILED
        assert "nonexistent" in stderr
        assert "silenced path" in stderr
        assert "does not exist in the repository" in stderr


class TestValidateDotfileNamePrefix:
    """Tests for dotfile name prefix validation."""

    def test_underscore_prefix_error(self, env: DotfTestEnv) -> None:
        """Error when dotfile name starts with underscore."""
        # Create a file that starts with _ (shouldn't be referenced)
        env.create_file(env.repo / "_private", "# private")

        # Create host file referencing underscore-prefixed file
        # Note: We need to create the file manually since HostFile.create validates
        content = """[installed_paths]
_private = "~/.private"
"""
        env.create_file(env.repo / "_hosts/testhost.testuser.toml", content)

        exit_code, stdout, stderr = env.run_dotf("validate")

        assert exit_code == ExitCode.VALIDATION_FAILED
        assert "_private" in stderr
        assert "may not begin with . or _" in stderr

    def test_dot_prefix_error(self, env: DotfTestEnv) -> None:
        """Error when dotfile name starts with dot."""
        # Create a file that starts with .
        env.create_file(env.repo / ".hidden", "# hidden")

        # Create host file referencing dot-prefixed file
        content = """[installed_paths]
".hidden" = "~/.hidden_config"
"""
        env.create_file(env.repo / "_hosts/testhost.testuser.toml", content)

        exit_code, stdout, stderr = env.run_dotf("validate")

        assert exit_code == ExitCode.VALIDATION_FAILED
        assert ".hidden" in stderr
        assert "may not begin with . or _" in stderr

    def test_silenced_path_underscore_prefix_error(self, env: DotfTestEnv) -> None:
        """Error when silenced path starts with underscore."""
        # Create files
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_file(env.repo / "_private", "# private")

        # Create host file with underscore-prefixed silenced path
        content = """[installed_paths]
bashrc = "~/.bashrc"

[global]
silenced_paths = ["_private"]
"""
        env.create_file(env.repo / "_hosts/testhost.testuser.toml", content)

        exit_code, stdout, stderr = env.run_dotf("validate")

        assert exit_code == ExitCode.VALIDATION_FAILED
        assert "_private" in stderr
        assert "may not begin with . or _" in stderr

    def test_silenced_path_dot_prefix_error(self, env: DotfTestEnv) -> None:
        """Error when silenced path starts with dot."""
        # Create files
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_file(env.repo / ".hidden", "# hidden")

        # Create host file with dot-prefixed silenced path
        content = """[installed_paths]
bashrc = "~/.bashrc"

[global]
silenced_paths = [".hidden"]
"""
        env.create_file(env.repo / "_hosts/testhost.testuser.toml", content)

        exit_code, stdout, stderr = env.run_dotf("validate")

        assert exit_code == ExitCode.VALIDATION_FAILED
        assert ".hidden" in stderr
        assert "may not begin with . or _" in stderr


class TestValidateSymlinks:
    """Tests for symlink validation."""

    def test_symlink_in_repository_error(self, env: DotfTestEnv) -> None:
        """Error when dotfile in repository is a symlink."""
        # Create a real file and a symlink to it
        env.create_file(env.repo / "real_config", "# real config")
        env.create_symlink(env.repo / "link_config", env.repo / "real_config")

        # Create host file referencing the symlink
        env.create_host_file(
            "testhost",
            "testuser",
            {"link_config": "~/.link_config"},
        )

        exit_code, stdout, stderr = env.run_dotf("validate")

        assert exit_code == ExitCode.VALIDATION_FAILED
        assert "link_config" in stderr
        assert "may not be symlinks" in stderr

    def test_silenced_path_symlink_in_repository_error(self, env: DotfTestEnv) -> None:
        """Error when silenced path in repository is a symlink."""
        # Create a real file and a symlink to it
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_file(env.repo / "real_config", "# real config")
        env.create_symlink(env.repo / "link_config", env.repo / "real_config")

        # Create host file with symlink in silenced_paths
        content = """[installed_paths]
bashrc = "~/.bashrc"

[global]
silenced_paths = ["link_config"]
"""
        env.create_file(env.repo / "_hosts/testhost.testuser.toml", content)

        exit_code, stdout, stderr = env.run_dotf("validate")

        assert exit_code == ExitCode.VALIDATION_FAILED
        assert "link_config" in stderr
        assert "may not be symlinks" in stderr


class TestValidateDuplicateTargets:
    """Tests for duplicate target path validation."""

    def test_duplicate_targets_error(self, env: DotfTestEnv) -> None:
        """Error when multiple dotfiles map to the same target."""
        # Create two dotfiles
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_file(env.repo / "bash_profile", "# bash profile")

        # Create host file with both pointing to same target
        env.create_host_file(
            "testhost",
            "testuser",
            {
                "bashrc": "~/.bashrc",
                "bash_profile": "~/.bashrc",  # Same target!
            },
        )

        exit_code, stdout, stderr = env.run_dotf("validate")

        assert exit_code == ExitCode.VALIDATION_FAILED
        assert "deploys both" in stderr
        assert "to the same path" in stderr


class TestValidateOverlappingDirectories:
    """Tests for overlapping directory path validation."""

    def test_overlapping_directory_error(self, env: DotfTestEnv) -> None:
        """Error when one target is a subdirectory of another."""
        # Create two dotfiles (one directory-like, one nested)
        env.create_dir(env.repo / "nvim")
        env.create_file(env.repo / "nvim" / "init.lua", "-- nvim config")
        env.create_file(env.repo / "nvim_plugins", "-- plugins")

        # Create host file with overlapping paths
        env.create_host_file(
            "testhost",
            "testuser",
            {
                "nvim": "~/.config/nvim",
                "nvim_plugins": "~/.config/nvim/plugins",  # Subdirectory!
            },
        )

        exit_code, stdout, stderr = env.run_dotf("validate")

        assert exit_code == ExitCode.VALIDATION_FAILED
        assert "subdirectory" in stderr
        assert "illegal" in stderr


class TestValidateCaseSensitivity:
    """Tests for case sensitivity warnings."""

    def test_case_only_difference_warning(self, env: DotfTestEnv) -> None:
        """Warning when dotfile names differ only in case."""
        # Create two dotfiles that differ only in case
        env.create_file(env.repo / "Bashrc", "# Bashrc")
        env.create_file(env.repo / "bashrc", "# bashrc")

        # Create host file referencing both
        env.create_host_file(
            "testhost",
            "testuser",
            {
                "Bashrc": "~/.Bashrc",
                "bashrc": "~/.bashrc",
            },
        )

        exit_code, stdout, stderr = env.run_dotf("validate")

        assert exit_code == ExitCode.SUCCESS_WITH_WARNINGS
        assert "differs only in case" in stderr
        assert "cross-platform incompatibilities" in stderr


class TestValidateParseError:
    """Tests for host file parse errors."""

    def test_invalid_toml_syntax(self, env: DotfTestEnv) -> None:
        """Error when host file has invalid TOML syntax."""
        # Create a host file with invalid TOML
        content = """[installed_paths
bashrc = "~/.bashrc"
"""
        env.create_file(env.repo / "_hosts/testhost.testuser.toml", content)

        exit_code, stdout, stderr = env.run_dotf("validate")

        assert exit_code == ExitCode.VALIDATION_FAILED
        assert "failed to parse" in stderr

    def test_missing_installed_paths_section(self, env: DotfTestEnv) -> None:
        """Error when host file missing required section."""
        # Create a host file without installed_paths
        content = """[global]
silenced_paths = ["vimrc"]
"""
        env.create_file(env.repo / "_hosts/testhost.testuser.toml", content)

        exit_code, stdout, stderr = env.run_dotf("validate")

        assert exit_code == ExitCode.VALIDATION_FAILED
        assert "installed_paths" in stderr

    def test_empty_installed_paths_section(self, env: DotfTestEnv) -> None:
        """Error when installed_paths section is empty."""
        # Create a host file with empty installed_paths
        content = """[installed_paths]
"""
        env.create_file(env.repo / "_hosts/testhost.testuser.toml", content)

        exit_code, stdout, stderr = env.run_dotf("validate")

        assert exit_code == ExitCode.VALIDATION_FAILED
        # Should mention at least one mapping required
        assert "at least one" in stderr.lower()


class TestValidateArgValidation:
    """Tests for argument validation."""

    def test_hostname_without_username(self, env: DotfTestEnv) -> None:
        """Error when -h provided without -u."""
        exit_code, stdout, stderr = env.run_dotf("validate", "-h", "testhost")

        assert exit_code == ExitCode.INVALID_ARGS
        assert "both -h and -u must be specified together" in stderr

    def test_username_without_hostname(self, env: DotfTestEnv) -> None:
        """Error when -u provided without -h."""
        exit_code, stdout, stderr = env.run_dotf("validate", "-u", "testuser")

        assert exit_code == ExitCode.INVALID_ARGS
        assert "both -h and -u must be specified together" in stderr


class TestValidateRepoNotFound:
    """Tests for repository not found errors."""

    def test_repo_not_found(self, env: DotfTestEnv) -> None:
        """Error when repository cannot be found."""
        import shutil

        # Remove the _dotf.toml file
        dotf_toml = env.repo / "_dotf.toml"
        if dotf_toml.exists():
            dotf_toml.unlink()

        exit_code, stdout, stderr = env.run_dotf("validate")

        assert exit_code == ExitCode.REPO_NOT_FOUND


class TestValidateMultipleErrors:
    """Tests for validation with multiple issues."""

    def test_multiple_errors_all_reported(self, env: DotfTestEnv) -> None:
        """Multiple validation errors are all reported."""
        # Create some dotfiles
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_file(env.repo / "vimrc", "\" vim config")

        # Create host file with multiple issues
        env.create_host_file(
            "testhost",
            "testuser",
            {
                "bashrc": "~/.bashrc",
                "nonexistent": "~/.nonexistent",  # Missing
                "vimrc": "~/.bashrc",  # Duplicate target
            },
        )

        exit_code, stdout, stderr = env.run_dotf("validate")

        assert exit_code == ExitCode.VALIDATION_FAILED
        # Should report both errors
        assert "missing" in stderr
        assert "same path" in stderr

    def test_errors_and_warnings_mixed(self, env: DotfTestEnv) -> None:
        """Both errors and warnings are reported."""
        # Create dotfiles with case difference
        env.create_file(env.repo / "Bashrc", "# Bashrc")
        env.create_file(env.repo / "bashrc", "# bashrc")

        # Create host file with case issue AND missing file
        content = """[installed_paths]
Bashrc = "~/.Bashrc"
bashrc = "~/.bashrc"
missing = "~/.missing"
"""
        env.create_file(env.repo / "_hosts/testhost.testuser.toml", content)

        exit_code, stdout, stderr = env.run_dotf("validate")

        # Should be VALIDATION_FAILED due to missing file error
        assert exit_code == ExitCode.VALIDATION_FAILED
        # Should have both error (missing) and warning (case)
        assert "missing" in stderr.lower()
        # Warning about case should also appear
        assert "case" in stderr.lower()


class TestValidateWithEnvironmentVariables:
    """Tests for path expansion with environment variables."""

    def test_paths_with_env_vars_validated(self, env: DotfTestEnv) -> None:
        """Paths with environment variables are properly expanded."""
        # Create a dotfile
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_file(env.repo / "vimrc", "\" vim config")

        # Create host file with env var in paths
        env.create_host_file(
            "testhost",
            "testuser",
            {
                "bashrc": "$HOME/.bashrc",
                "vimrc": "$HOME/.vimrc",
            },
        )

        # Run with HOME set
        exit_code, stdout, stderr = env.run_dotf("-v", "validate")

        # Should succeed as paths are different after expansion
        assert exit_code == ExitCode.SUCCESS
        assert "valid:" in stdout

    def test_env_var_paths_duplicate_check(self, env: DotfTestEnv) -> None:
        """Paths that expand to same location are detected as duplicates."""
        # Create dotfiles
        env.create_file(env.repo / "bashrc", "# bash config")
        env.create_file(env.repo / "bash_profile", "# bash profile")

        # Create host file where ~ and $HOME expand to same path
        env.create_host_file(
            "testhost",
            "testuser",
            {
                "bashrc": "~/.config",
                "bash_profile": "$HOME/.config",  # Same after expansion
            },
        )

        exit_code, stdout, stderr = env.run_dotf("validate")

        assert exit_code == ExitCode.VALIDATION_FAILED
        assert "same path" in stderr
