"""Host file parsing and writing with tomlkit, preserving formatting and comments."""

from __future__ import annotations

from pathlib import Path

import tomlkit
from tomlkit import TOMLDocument
from tomlkit.exceptions import KeyAlreadyPresent, TOMLKitError
from tomlkit.items import Table

from dotf.exitcodes import ExitCode


class HostFileError(Exception):
    """Base exception for host file errors."""

    def __init__(self, message: str, exit_code: ExitCode) -> None:
        super().__init__(message)
        self.exit_code = exit_code


class HostFileParseError(HostFileError):
    """Raised when a host file cannot be parsed."""

    def __init__(self, message: str) -> None:
        super().__init__(message, ExitCode.CONFIG_PARSE_ERROR)


class HostFileValidationError(HostFileError):
    """Raised when a host file fails validation."""

    def __init__(self, message: str) -> None:
        super().__init__(message, ExitCode.VALIDATION_FAILED)


class HostFile:
    """Represents a parsed host file with installed and silenced paths.

    Uses tomlkit to preserve formatting, ordering, and comments during
    round-trip editing.
    """

    def __init__(self, doc: TOMLDocument) -> None:
        """Initialize from a parsed TOML document.

        Use HostFile.load() or HostFile.create() instead of calling directly.

        Args:
            doc: The parsed tomlkit document.
        """
        self._doc = doc

    @classmethod
    def load(cls, path: Path) -> HostFile:
        """Load and validate a host file from disk.

        Args:
            path: Path to the host file.

        Returns:
            A HostFile instance.

        Raises:
            HostFileParseError: If the file cannot be read or parsed.
            HostFileValidationError: If the file structure is invalid.
        """
        try:
            content = path.read_text()
        except OSError as e:
            raise HostFileParseError(f"failed to read {path}: {e}") from e

        try:
            doc = tomlkit.parse(content)
        except TOMLKitError as e:
            raise HostFileParseError(f"failed to parse {path.name}: {e}") from e

        host_file = cls(doc)
        host_file._validate()
        return host_file

    def save(self, path: Path) -> None:
        """Write the host file to disk, preserving formatting and comments.

        Args:
            path: Path to write the file to.

        Raises:
            OSError: If the file cannot be written.
        """
        content = tomlkit.dumps(self._doc)
        path.write_text(content)

    @classmethod
    def create(
        cls,
        installed_paths: dict[str, str],
        silenced_paths: list[str] | None = None,
    ) -> HostFile:
        """Create a new host file with the given paths.

        Args:
            installed_paths: Mapping of dotfile names to target paths.
            silenced_paths: List of silenced dotfile names.

        Returns:
            A new HostFile instance.

        Raises:
            HostFileValidationError: If the paths are invalid.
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
            global_table.add("silenced_paths", list(silenced_paths))
            doc.add("global", global_table)

        host_file = cls(doc)
        host_file._validate()
        return host_file

    @property
    def installed_paths(self) -> dict[str, str]:
        """Get the installed paths mapping.

        Returns:
            Dictionary mapping dotfile names to target paths.
        """
        section = self._doc.get("installed_paths", {})
        return {str(k): str(v) for k, v in section.items()}

    @property
    def silenced_paths(self) -> list[str]:
        """Get the list of silenced paths.

        Returns:
            List of silenced dotfile names.
        """
        global_section = self._doc.get("global", {})
        silenced = global_section.get("silenced_paths", [])
        if isinstance(silenced, list):
            return [str(p) for p in silenced]
        return []

    def add_installed_path(self, dotfile_name: str, target: str) -> None:
        """Add an installed path entry at the end of the section.

        Args:
            dotfile_name: Name of the dotfile in the repository.
            target: Target path where the symlink should be created.

        Raises:
            HostFileValidationError: If the dotfile name is invalid or already exists.
        """
        # Validate the dotfile name
        if dotfile_name.startswith("_") or dotfile_name.startswith("."):
            raise HostFileValidationError(
                f"dotfile names may not begin with . or _: {dotfile_name}"
            )

        installed_section = self._doc.get("installed_paths")
        if installed_section is None:
            installed_section = tomlkit.table()
            self._doc.add("installed_paths", installed_section)

        # Cast to Table for type safety
        if isinstance(installed_section, Table):
            try:
                installed_section.add(dotfile_name, target)
            except KeyAlreadyPresent:
                raise HostFileValidationError(
                    f"dotfile {dotfile_name} already exists in installed_paths"
                ) from None
        else:
            # Fallback for other container types
            installed_section[dotfile_name] = target  # type: ignore[index]

    def add_silenced_path(self, dotfile_name: str) -> None:
        """Add a dotfile name to the silenced paths list.

        Args:
            dotfile_name: Name of the dotfile to silence.

        Raises:
            HostFileValidationError: If the dotfile name is invalid.
        """
        # Validate the dotfile name (same rules as installed_paths)
        if dotfile_name.startswith("_") or dotfile_name.startswith("."):
            raise HostFileValidationError(
                f"dotfile names may not begin with . or _: {dotfile_name}"
            )

        global_section = self._doc.get("global")

        if global_section is None:
            global_section = tomlkit.table()
            self._doc.add("global", global_section)

        if isinstance(global_section, Table):
            silenced = global_section.get("silenced_paths")
            if silenced is None:
                global_section.add("silenced_paths", [dotfile_name])
            elif isinstance(silenced, list):
                silenced.append(dotfile_name)
            else:
                # Replace with a list containing the new item
                global_section["silenced_paths"] = [dotfile_name]
        else:
            # Fallback for other container types
            silenced = global_section.get("silenced_paths", [])  # type: ignore[union-attr]
            if isinstance(silenced, list):
                silenced.append(dotfile_name)
            else:
                global_section["silenced_paths"] = [dotfile_name]  # type: ignore[index]

    def has_dotfile(self, dotfile_name: str) -> bool:
        """Check if a dotfile is configured in this host file.

        Args:
            dotfile_name: Name of the dotfile to check.

        Returns:
            True if the dotfile is in installed_paths or silenced_paths.
        """
        return (
            dotfile_name in self.installed_paths
            or dotfile_name in self.silenced_paths
        )

    def get_target(self, dotfile_name: str) -> str | None:
        """Get the target path for a dotfile if it's in installed_paths.

        Args:
            dotfile_name: Name of the dotfile.

        Returns:
            The target path, or None if not found.
        """
        return self.installed_paths.get(dotfile_name)

    def _validate(self) -> None:
        """Validate the host file structure.

        Raises:
            HostFileValidationError: If validation fails.
        """
        # Check for installed_paths section
        if "installed_paths" not in self._doc:
            raise HostFileValidationError(
                "host file missing required [installed_paths] section"
            )

        installed_section = self._doc.get("installed_paths")
        if not isinstance(installed_section, dict) or len(installed_section) == 0:
            raise HostFileValidationError(
                "[installed_paths] section must contain at least one mapping"
            )

        # Validate each key in installed_paths
        for key in installed_section:
            key_str = str(key)
            if key_str.startswith("_") or key_str.startswith("."):
                raise HostFileValidationError(
                    f"dotfile names may not begin with . or _: {key_str}"
                )

        # Validate silenced_paths type if present
        global_section = self._doc.get("global")
        if global_section is not None:
            silenced = global_section.get("silenced_paths")
            if silenced is not None and not isinstance(silenced, list):
                raise HostFileValidationError(
                    "[global] silenced_paths must be an array"
                )
