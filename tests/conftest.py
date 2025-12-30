"""Test harness fixtures for dotf tests using pyfakefs."""

from __future__ import annotations

import io
import sys
from pathlib import Path
from typing import TYPE_CHECKING
from unittest import mock

import pytest
import tomlkit
from pyfakefs.fake_filesystem import FakeFilesystem

if TYPE_CHECKING:
    from collections.abc import Generator


class DotfTestEnv:
    """Test environment wrapper for pyfakefs.

    Provides helpers for setting up test scenarios and running dotf commands
    in an isolated fake filesystem.
    """

    def __init__(self, fs: FakeFilesystem) -> None:
        """Initialize the test environment.

        Args:
            fs: The pyfakefs FakeFilesystem instance.
        """
        self._fs = fs
        self.home = Path("/home/testuser")
        self.repo = self.home / "dotfiles"

        # Set up basic environment
        self._fs.create_dir(str(self.home))
        self._fs.create_dir(str(self.repo))
        self._fs.create_dir(str(self.repo / "_hosts"))

    def create_file(self, path: str | Path, content: str = "") -> Path:
        """Create or overwrite a file in the fake filesystem.

        Args:
            path: Path to the file (can be relative to home or absolute).
            content: File content.

        Returns:
            The absolute path to the created file.
        """
        abs_path = self._resolve_path(path)
        # Remove existing file if present
        if abs_path.exists() and not abs_path.is_dir():
            abs_path.unlink()
        if not abs_path.exists():
            self._fs.create_file(str(abs_path), contents=content)
        else:
            abs_path.write_text(content)
        return abs_path

    def create_dir(self, path: str | Path) -> Path:
        """Create a directory in the fake filesystem.

        If the directory already exists, return it without error.

        Args:
            path: Path to the directory (can be relative to home or absolute).

        Returns:
            The absolute path to the created directory.
        """
        abs_path = self._resolve_path(path)
        if not abs_path.exists():
            self._fs.create_dir(str(abs_path))
        return abs_path

    def create_symlink(self, link: str | Path, target: str | Path) -> Path:
        """Create a symlink in the fake filesystem.

        Args:
            link: Path for the symlink.
            target: Path the symlink points to.

        Returns:
            The absolute path to the created symlink.
        """
        link_path = self._resolve_path(link)
        target_path = self._resolve_path(target)
        self._fs.create_symlink(str(link_path), str(target_path))
        return link_path

    def create_dotf_toml(self, expected_paths: list[str] | None = None) -> Path:
        """Create a _dotf.toml file in the repository.

        Args:
            expected_paths: List of expected dotfile names.

        Returns:
            The path to the created file.
        """
        if expected_paths is None:
            expected_paths = []

        content = ""
        if expected_paths:
            paths_str = ", ".join(f'"{p}"' for p in expected_paths)
            content = f"expected_paths = [{paths_str}]\n"

        return self.create_file(self.repo / "_dotf.toml", content)

    def create_host_file(
        self,
        hostname: str,
        username: str,
        installed_paths: dict[str, str],
        silenced_paths: list[str] | None = None,
    ) -> Path:
        """Create a host file in the repository.

        Args:
            hostname: The hostname.
            username: The username.
            installed_paths: Mapping of dotfile names to target paths.
            silenced_paths: List of silenced dotfile names.

        Returns:
            The path to the created file.
        """
        doc = tomlkit.document()

        # Create installed_paths table
        installed_table = tomlkit.table()
        for name, target in installed_paths.items():
            installed_table.add(name, target)
        doc.add("installed_paths", installed_table)

        # Create global table with silenced_paths if provided
        if silenced_paths:
            global_table = tomlkit.table()
            global_table.add("silenced_paths", silenced_paths)
            doc.add("global", global_table)

        content = tomlkit.dumps(doc)
        filename = f"{hostname}.{username}.toml"
        return self.create_file(self.repo / "_hosts" / filename, content)

    def run_dotf(
        self,
        *args: str,
        env_vars: dict[str, str] | None = None,
        cwd: Path | None = None,
    ) -> tuple[int, str, str]:
        """Run the dotf CLI with the given arguments.

        Args:
            *args: Command-line arguments.
            env_vars: Environment variables to set.
            cwd: Working directory to use (defaults to home).

        Returns:
            Tuple of (exit_code, stdout, stderr).
        """
        from dotf.cli import main

        # Capture stdout and stderr
        stdout_capture = io.StringIO()
        stderr_capture = io.StringIO()

        # Set up environment patches
        env_patches: dict[str, str] = {"HOME": str(self.home)}
        if env_vars:
            env_patches.update(env_vars)

        # Default cwd to home directory
        working_dir = str(cwd) if cwd else str(self.home)

        with (
            mock.patch.dict("os.environ", env_patches, clear=False),
            mock.patch("sys.stdout", stdout_capture),
            mock.patch("sys.stderr", stderr_capture),
            mock.patch("os.path.expanduser", self._fake_expanduser),
            mock.patch("os.getcwd", return_value=working_dir),
            # Patch hostname/username at module level for cmd_freeze
            mock.patch("dotf.cmd_freeze.socket.gethostname", return_value="testhost"),
            mock.patch("dotf.cmd_freeze.getpass.getuser", return_value="testuser"),
            # Patch hostname/username at module level for cmd_deploy
            mock.patch("dotf.cmd_deploy.socket.gethostname", return_value="testhost"),
            mock.patch("dotf.cmd_deploy.getpass.getuser", return_value="testuser"),
            # Patch hostname/username at module level for cmd_add
            mock.patch("dotf.cmd_add.socket.gethostname", return_value="testhost"),
            mock.patch("dotf.cmd_add.getpass.getuser", return_value="testuser"),
            # Patch hostname/username at module level for cmd_use
            mock.patch("dotf.cmd_use.socket.gethostname", return_value="testhost"),
            mock.patch("dotf.cmd_use.getpass.getuser", return_value="testuser"),
            # Patch hostname/username at module level for cmd_status
            mock.patch("dotf.cmd_status.socket.gethostname", return_value="testhost"),
            mock.patch("dotf.cmd_status.getpass.getuser", return_value="testuser"),
        ):
            exit_code = main(list(args))

        return exit_code, stdout_capture.getvalue(), stderr_capture.getvalue()

    def read_file(self, path: str | Path) -> str:
        """Read the contents of a file.

        Args:
            path: Path to the file.

        Returns:
            The file contents.
        """
        abs_path = self._resolve_path(path)
        return abs_path.read_text()

    def exists(self, path: str | Path) -> bool:
        """Check if a path exists.

        Args:
            path: Path to check.

        Returns:
            True if the path exists.
        """
        abs_path = self._resolve_path(path)
        return abs_path.exists()

    def is_symlink(self, path: str | Path) -> bool:
        """Check if a path is a symlink.

        Args:
            path: Path to check.

        Returns:
            True if the path is a symlink.
        """
        abs_path = self._resolve_path(path)
        return abs_path.is_symlink()

    def is_dir(self, path: str | Path) -> bool:
        """Check if a path is a directory.

        Args:
            path: Path to check.

        Returns:
            True if the path is a directory.
        """
        abs_path = self._resolve_path(path)
        return abs_path.is_dir()

    def readlink(self, path: str | Path) -> Path:
        """Read the target of a symlink.

        Args:
            path: Path to the symlink.

        Returns:
            The symlink target.
        """
        abs_path = self._resolve_path(path)
        return Path(abs_path.readlink())

    def _resolve_path(self, path: str | Path) -> Path:
        """Resolve a path, expanding ~ to the test home directory.

        Args:
            path: Path to resolve.

        Returns:
            Absolute path.
        """
        path = Path(path)
        path_str = str(path)

        if path_str == "~":
            path = self.home
        elif path_str.startswith("~/"):
            path = self.home / path_str[2:]

        if not path.is_absolute():
            path = self.home / path

        return path

    def _fake_expanduser(self, path: str) -> str:
        """Fake implementation of os.path.expanduser.

        Args:
            path: Path to expand.

        Returns:
            Expanded path.
        """
        if path.startswith("~"):
            return str(self.home) + path[1:]
        return path


@pytest.fixture
def fake_fs(fs: FakeFilesystem) -> FakeFilesystem:
    """Provide the pyfakefs filesystem fixture."""
    return fs


@pytest.fixture
def env(fake_fs: FakeFilesystem) -> Generator[DotfTestEnv, None, None]:
    """Provide a DotfTestEnv with home directory and empty repo with _dotf.toml.

    Patches socket.gethostname() and getpass.getuser() for consistent testing.
    """
    test_env = DotfTestEnv(fake_fs)
    test_env.create_dotf_toml()

    with (
        mock.patch("socket.gethostname", return_value="testhost"),
        mock.patch("getpass.getuser", return_value="testuser"),
    ):
        yield test_env
