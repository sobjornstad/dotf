# Implementation Plan: dotf - Dotfiles Manager

## Overview

Build `dotf`, a Python CLI tool to manage dotfiles across machines. Uses `uv` for project management, `tomlkit` for TOML handling, `argparse` for CLI, and pytest with `pyfakefs` for safe end-to-end testing in an isolated fake filesystem.

## Project Structure

```
dotf/
├── pyproject.toml
├── src/
│   └── dotf/
│       ├── __init__.py
│       ├── cli.py              # Argument parsing and main entry point
│       ├── exitcodes.py        # Exit code constants
│       ├── output.py           # Verbose/warning/error output helpers
│       ├── repo.py             # Repository detection and config
│       ├── hostfile.py         # Host file parsing/writing with tomlkit
│       ├── paths.py            # Path expansion, sanitization, symlink utils
│       ├── cmd_freeze.py       # freeze subcommand
│       ├── cmd_deploy.py       # deploy subcommand
│       ├── cmd_add.py          # add subcommand
│       ├── cmd_use.py          # use subcommand
│       ├── cmd_validate.py     # validate subcommand
│       └── cmd_status.py       # status subcommand
└── tests/
    ├── conftest.py             # pyfakefs test harness fixtures
    ├── test_repo.py            # Repository detection tests
    ├── test_hostfile.py        # Host file parsing tests
    ├── test_paths.py           # Path utility tests
    ├── test_freeze.py
    ├── test_deploy.py
    ├── test_add.py
    ├── test_use.py
    ├── test_validate.py
    └── test_status.py
```

---

## Stage 1: Project Foundation, CLI Skeleton & Test Harness

**Goal**: Establish project structure, basic CLI, and test infrastructure so all subsequent stages can be tested.

### Part A: Project Setup

**Files to create**:
- `pyproject.toml` - uv project config:
  - Dependencies: `tomlkit`
  - Dev dependencies: `pytest`, `pyfakefs`
  - Entry point: `dotf = "dotf.cli:main"`
- `src/dotf/__init__.py` - Package init with `__version__ = "0.1.0"`
- `src/dotf/exitcodes.py` - Exit code enum/constants matching spec table
- `src/dotf/output.py` - Functions: `error(msg)`, `warning(msg)`, `verbose(msg, is_verbose)`, context manager for tracking warnings

### Part B: CLI Skeleton

**Files to create**:
- `src/dotf/cli.py`:
  - Main parser with `-v`/`--verbose`, `--version`
  - Subparsers for: freeze, deploy, add, use, validate, status
  - Each subcommand has appropriate flags per spec
  - Stub handlers that print "not implemented" and return SUCCESS
  - Global exception handler that returns UNHANDLED_EXCEPTION

### Part C: Test Harness

**Dependencies** (dev only): `pytest`, `pyfakefs`

**Files to create**:
- `tests/conftest.py`:
  - `DotfTestEnv` class wrapping pyfakefs:
    - `home: Path` - Fake home (`/home/testuser`)
    - `repo: Path` - Fake dotfiles repo (`/home/testuser/dotfiles`)
    - `create_file(path, content="")` - Create file
    - `create_dir(path)` - Create directory
    - `create_symlink(link, target)` - Create symlink
    - `create_dotf_toml(expected_paths=[])` - Create `_dotf.toml`
    - `create_host_file(hostname, username, installed_paths, silenced_paths=[])` - Create host file
    - `run_dotf(*args, env_vars={})` - Run CLI, return `(exit_code, stdout, stderr)`
    - `read_file(path)` - Read file contents
    - `exists(path)`, `is_symlink(path)`, `is_dir(path)`, `readlink(path)`
  - Fixtures:
    - `@pytest.fixture` `fake_fs(fs)` - pyfakefs `fs` fixture
    - `@pytest.fixture` `env(fake_fs)` - DotfTestEnv with home dir and empty repo with `_dotf.toml`
  - Patches: `socket.gethostname()` -> `"testhost"`, `getpass.getuser()` -> `"testuser"`

**Tests to write** (`tests/test_cli.py`):
- `test_version_flag()` - `dotf --version` prints version, exits 0
- `test_help_flag()` - `dotf --help` shows help, exits 0
- `test_subcommand_help()` - `dotf freeze --help` shows freeze help
- `test_harness_isolation()` - Files created in fake_fs don't exist on real filesystem

---

## Stage 2: Repository Detection & Path Utilities

**Goal**: Implement core utilities for finding the repository and handling paths.

**Files to create**:
- `src/dotf/repo.py`:
  - `find_repository() -> Path` - Check: CWD for `_dotf.toml`, then `$DOTFILES_REPOSITORY`, then `~/dotfiles`; raise appropriate error if not found
  - `load_repo_config(repo_path) -> dict` - Parse `_dotf.toml`, return `{"expected_paths": [...]}`
  - `get_host_file_path(repo, hostname, username) -> Path` - Return `repo/_hosts/HOSTNAME.USERNAME.toml`
  - `list_dotfiles(repo) -> list[str]` - List dotfile names (exclude `_` and `.` prefixed)

- `src/dotf/paths.py`:
  - `sanitize_name(name) -> str` - Remove invalid chars; raise if result is empty
  - `expand_path(path_str) -> str` - Expand `~` and `$ENVVAR` with `\$` escape handling
  - `make_relative_symlink(link_path, target_path)` - Create relative symlink
  - `find_dotfile_locations(dotfile_name, home) -> list[Path]` - Search `~/.NAME`, `~/.config/*/NAME`, `~/.config/NAME`

**Tests** (`tests/test_repo.py`, `tests/test_paths.py`):
- Repository found in CWD
- Repository found via `$DOTFILES_REPOSITORY`
- Repository found at `~/dotfiles`
- Repository not found -> exit code REPO_NOT_FOUND
- `$DOTFILES_REPOSITORY` set but invalid -> exit code REPO_NOT_FOUND
- Sanitize hostname with special chars
- Sanitize empty result -> EDGE_CASE error
- Expand `~`, `$HOME`, `$CUSTOM_VAR`
- Expand escaped `\$VAR` -> literal `$VAR`
- Expand unset var -> empty string
- Relative symlink creation

---

## Stage 3: Host File Parsing

**Goal**: Implement host file read/write with tomlkit, preserving formatting and comments.

**Files to create**:
- `src/dotf/hostfile.py`:
  - `HostFile` class:
    - `load(path) -> HostFile` - Parse TOML, validate structure
    - `save(path)` - Write back preserving formatting/comments
    - `create(path, installed_paths, silenced_paths=[])` - Create new host file
    - `installed_paths: dict[str, str]` - Dotfile name -> target path
    - `silenced_paths: list[str]` - List of silenced dotfile names
    - `add_installed_path(dotfile_name, target)` - Add entry at end of section
    - `add_silenced_path(dotfile_name)` - Add to silenced list
    - `has_dotfile(dotfile_name) -> bool` - Check if dotfile is configured
  - Error classes: `HostFileParseError`, `HostFileValidationError`

**Tests** (`tests/test_hostfile.py`):
- Parse valid host file with installed_paths
- Parse host file with silenced_paths
- Parse host file with comments -> verify preserved on round-trip
- Add new installed_path -> appears at end of section
- Error: invalid TOML syntax -> CONFIG_PARSE_ERROR
- Error: missing `[installed_paths]` section
- Error: empty `installed_paths` section
- Error: key starts with `_` or `.`

---

## Stage 4: validate Command

**Goal**: First complete subcommand - validates host files without modifying anything.

**Files to create**:
- `src/dotf/cmd_validate.py`:
  - Check all paths exist in repository
  - Check no `_` or `.` prefixed dotfile names
  - Check no symlinks in repository
  - Check no duplicate target paths
  - Check no overlapping directory paths
  - Case-sensitivity warnings

**Tests**:
- Valid single host file
- Valid all host files
- Missing path in repository -> error
- Invalid dotfile name prefix -> error
- Symlink in repository -> error
- Duplicate targets -> error
- Overlapping directories -> error
- Case-only difference -> warning
- No host files -> error
- Parse error in host file -> error

---

## Stage 5: freeze Command

**Goal**: Capture existing symlinks into a new host file.

**Files to create**:
- `src/dotf/cmd_freeze.py`:
  - Scan repository for dotfiles (excluding `_` and `.` prefixed)
  - For each, search filesystem using the search algorithm
  - Build host file with found symlinks
  - Handle expected_paths -> silenced_paths
  - Error if host file already exists

**Tests**:
- Freeze with symlinks in `~/.name` locations
- Freeze with symlinks in `~/.config/app/name` locations
- Freeze with symlinks in `~/.config/name` locations
- Skip files that exist but aren't symlinks (warning)
- Multiple matches in `.config/*` (warning, skip)
- Auto-silence expected_paths not found (warning)
- Host file already exists -> error
- Custom hostname/username via flags

---

## Stage 6: deploy Command

**Goal**: Deploy symlinks from host file to filesystem.

**Files to create**:
- `src/dotf/cmd_deploy.py`:
  - Validate host file first
  - For each mapping, determine current filesystem state
  - Handle all cases: missing, correct symlink, wrong symlink, regular file, missing parent
  - Move existing files to `.old` when needed
  - Check expected_paths warnings
  - Support `--dry-run`

**Tests**:
- Deploy to empty locations -> creates symlinks
- Deploy where symlink already correct -> no-op
- Deploy where regular file exists -> move to .old, create link
- Deploy where .old already exists -> warning, no action
- Deploy where wrong symlink exists -> warning, no action
- Deploy with missing parent directory -> warning, skip
- Path not in repository -> error
- Missing expected_path -> warning
- Dry-run shows what would happen

---

## Stage 7: add Command

**Goal**: Add new file to repository and host file.

**Files to create**:
- `src/dotf/cmd_add.py`:
  - Infer dotfile name from filename (strip leading `.`)
  - Check dotfile doesn't already exist
  - Move file to repository
  - Create symlink
  - Edit host file
  - Rollback on failure
  - Handle symlinks and directories specially

**Tests**:
- Add regular file -> moves, links, updates host file
- Add directory -> moves, links, updates host file
- Add with custom dotfile name
- File doesn't exist -> error
- Dotfile name already exists -> error
- Source is symlink -> error (with helpful message)
- Case-only collision -> warning
- Directory with relative symlinks -> warning
- Symlink creation fails -> rollback
- Host file edit fails -> rollback
- Dry-run shows what would happen
- Creates host file if doesn't exist

---

## Stage 8: use Command

**Goal**: Add dotfile to host file and deploy it.

**Files to create**:
- `src/dotf/cmd_use.py`:
  - Check dotfile exists in repository
  - Check host file exists
  - If already in host file, show appropriate warning
  - Otherwise add to host file and deploy
  - Support `--no-deploy` and `--dry-run`

**Tests**:
- Use new dotfile -> adds to host file, deploys
- Use with custom target path
- Dotfile not in repository -> error
- Host file doesn't exist -> error
- Already configured and deployed -> warning
- Already configured but not deployed -> warning
- Already configured to different target -> warning
- Dry-run shows what would happen

---

## Stage 9: status Command

**Goal**: Show status of dotfiles.

**Files to create**:
- `src/dotf/cmd_status.py`:
  - For each dotfile, determine status
  - Match against host file entries
  - Search filesystem using freeze's algorithm for untracked files
  - Format output with alignment

**Tests**:
- Deployed status (correct symlink)
- Conflict status (file exists, not symlink)
- Missing status (in host file, not on filesystem)
- Not used status (with `-a` flag)
- Specific dotfile names filter
- No host file -> error

---

## Stage 10: Polish & Edge Cases

**Goal**: Handle remaining edge cases and polish.

**Tasks**:
- Review all error messages match spec exactly
- Test environment variable expansion edge cases
- Test backslash escaping in paths
- Verify relative symlinks work correctly
- Test across different directory structures
- Add integration tests for multi-command workflows
- Verify tomlkit preserves comments throughout all operations

---

## Implementation Order (for autonomous agents)

Each stage should be passed to an agent with:
1. The relevant portion of this plan
2. The SPEC.md file
3. Instructions to implement the stage and write comprehensive tests
4. Previous stages' code for reference

Stages should be implemented sequentially, with tests passing before moving to the next stage.
