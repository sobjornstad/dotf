"""Exit code constants for dotf commands."""

from enum import IntEnum


class ExitCode(IntEnum):
    """Exit codes used by dotf commands.

    Organized by category:
    - 0-1: Success states
    - 2: Argument errors (Unix standard)
    - 10-13: Repository/config errors
    - 20-23: Path errors
    - 30-31: Permission/IO errors
    - 40: Validation errors
    - 50: Edge cases
    - 99: Internal errors
    """

    # Success states
    SUCCESS = 0
    SUCCESS_WITH_WARNINGS = 1

    # Argument errors
    INVALID_ARGS = 2

    # Repository/config errors
    REPO_NOT_FOUND = 10
    HOST_FILE_NOT_FOUND = 11
    HOST_FILE_EXISTS = 12
    CONFIG_PARSE_ERROR = 13

    # Path errors
    PATH_NOT_FOUND = 20
    PATH_EXISTS = 21
    ALREADY_CONFIGURED = 22
    INVALID_SOURCE_TYPE = 23

    # Permission/IO errors
    PERMISSION_DENIED = 30
    IO_ERROR = 31

    # Validation errors
    VALIDATION_FAILED = 40

    # Edge cases
    EDGE_CASE = 50

    # Internal errors
    UNHANDLED_EXCEPTION = 99
