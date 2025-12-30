# dotf spec

`dotf` is a Python script to manage a shared Unix-like dotfiles configuration repository across different computers.

Support at least Python 3.12 and up.
Create a project with `uv`.
Call the package `dotf`.
Give it an exported script endpoint `dotf` that connects to the CLI defined here.
Use `tomlkit` for reading and updating TOML files, and preserve ordering, formatting, and comments as you update. Place any newly created entries at the end of the section.
Select an argument parsing library that fits the project’s needs.
Otherwise, avoid additional dependencies in production (dev-only dependencies are fine, use whatever tools make sense).
Use typed function signatures and check types and linting issues with pyright as you go.


## DEFINITIONS

Throughout this spec:

- A “host file” is a file that describes what dotfiles should be installed on a given hostname and username.
- A FILENAME is the path to an installed dotfile, where programs on the system will look for it, typically in ~, ~/.config/, ~/.local/share, or something similar.
- A DOTFILE_NAME is where a dotfile is stored within the repository – inside the root of the dotfiles repository.
- The "dotfiles repository" is defined in the MISCELLANEOUS section, later.


## EXIT CODES

All commands use a consistent set of exit codes organized by category:

| Code | Name | Description |
|------|------|-------------|
| **0** | SUCCESS | Operation completed successfully, no issues |
| **1** | SUCCESS_WITH_WARNINGS | Operation completed but with warnings |
| **2** | INVALID_ARGS | Invalid command-line arguments (Unix standard) |
| **10** | REPO_NOT_FOUND | Repository not found or `_dotf.toml` missing/invalid |
| **11** | HOST_FILE_NOT_FOUND | Required host file does not exist |
| **12** | HOST_FILE_EXISTS | Host file already exists (cannot overwrite) |
| **13** | CONFIG_PARSE_ERROR | TOML parse error in configuration file |
| **20** | PATH_NOT_FOUND | Required source path does not exist |
| **21** | PATH_EXISTS | Target path already exists (would conflict) |
| **22** | ALREADY_CONFIGURED | Item is already configured/in host file |
| **23** | INVALID_SOURCE_TYPE | Source is wrong type (e.g., unexpected symlink) |
| **30** | PERMISSION_DENIED | File operation failed due to permissions |
| **31** | IO_ERROR | General I/O error during file operation |
| **40** | VALIDATION_FAILED | Validation check(s) failed |
| **50** | EDGE_CASE | Unspecified insane situation |
| **99** | UNHANDLED_EXCEPTION | Unexpected internal error |


## OUTPUT CONVENTIONS

This tool follows standard Unix conventions for output:

- **Success**: Commands produce no output on success unless `-v` is specified.
- **Errors**: Error messages are printed to stderr with prefix `error: ` and the command exits with a non-zero code.
- **Warnings**: Warning messages are printed to stderr with prefix `warning: `. The command continues but exits with code 1 (SUCCESS_WITH_WARNINGS).
- **Verbose mode**: When `-v` or `--verbose` is specified, confirmation messages are printed to stdout.
- **Dry-run mode**: When `-n` or `--dry-run` is specified, descriptions of what would be done are printed to stdout.

The `status` command is an exception: its purpose is to display information, so it always produces stdout output regardless of `-v`.


## HOST FILE FORMAT

In the `_hosts` directory, each combination of hostname and username gets a file `HOSTNAME.USERNAME.toml`. HOSTNAME and USERNAME are sanitized to contain only numbers, letters, spaces, underscores, hyphens, and dots (other characters are omitted; if this causes either HOSTNAME or USERNAME to be blank, print an appropriate error to stderr and exit with EDGE_CASE).

These files look like:

```toml
[installed_paths]
bashrc = "~/.bashrc"
bash = "~/.bash"
"tmux.conf" = "~/.tmux.conf"
# ...etc.

[global]
silenced_paths = ["vimrc"]
```

`installed_paths` is required and must contain at least one mapping. A given `installed_path` can be a file or directory, but must always be the name of an existing filesystem entry immediately under the `dotfiles` repository. Path keys beginning with `_` are prohibited, to avoid conflicts with dotf reserved files. Path keys beginning with `.` are also prohibited – the `.` should be omitted inside the dotfiles repository.

`silenced_paths` is optional. If present, it contains a list of paths that would normally throw a warning due to being in expected_paths, but will not even if they’re not in installed_paths for this host.

The values of installed_paths are expanded with `os.expanduser`, and $ENVVARS are evaluated (characters up to the first space or mark of punctuation other than `_` after the `$` are considered part of the variable name), unless $ is escaped with \ (use \\ for a literal backslash). An unset $ENVVAR evaluates to the empty string, Bash-style.


## REPOSITORY CONFIGURATION FILE FORMAT

In the root of the dotfiles repository is a `_dotf.toml` file containing global configuration settings.

```toml
expected_paths = ["bashrc", "vimrc"]
```

If present, `expected_paths` contains a list of files that are expected to be installed on all systems. These may be either placed in installed_paths or silenced_paths. If they’re not in either for a given host, a warning will be printed on `dotf deploy` and `dotf status`.

expected_paths may be empty or unset.


## MISCELLANEOUS

On startup, before doing anything else, determine the dotfiles repository:
    If there is a `_dotf.toml` file in the current directory, this directory is the dotfiles repository.
    If there is no such file but the DOTFILES_REPOSITORY environment variable is set and the referenced directory exists and contains a `_dotf.toml` file, this directory is used (if the envvar is set but the target doesn't exist or doesn't contain such a file, print an error and terminate with REPO_NOT_FOUND).
    Otherwise, $HOME/dotfiles is assumed to be the dotfiles repository; if it lacks a `_dotf.toml` file, print an error and terminate with REPO_NOT_FOUND.

For all subcommands where -h and -u options are optional, both -h and -u must be specified if either is specified. Failure to do so should return INVALID_ARGS.

When creating symlinks, always use relative paths.


## GLOBAL OPTIONS

These options apply to all commands:

```
-v, --verbose    Print confirmation messages to stdout on success
```

Note: For `dotf status`, which always produces output, `-v` has no additional effect.


## COMMAND-LINE INTERFACE

$ dotf [version|--version|-V]
Print the current version number of the script to stdout and exit with code 0.
If --version is passed as an argument to any other subcommand, show the version instead of running the subcommand.

$ dotf [help|--help]
Show CLI help. --help can also be passed to any subcommand. Note that the short version -h cannot be used on many commands because it conflicts with HOSTNAME; but if -h is provided to a bare `dotf`, or to any command where -h does not mean HOSTNAME, show the main command help.

$ dotf freeze [-h HOSTNAME] [-u USERNAME]
This command captures dotfiles that are already installed prior to implementation of `dotf` on a dotfiles repository, migrating to the host file format.

For each DOTFILE_NAME (dotfile and directory in the dotfiles repository, excluding those beginning with `_` or `.`), check the filesystem for a corresponding symlink in standard locations and write a new host file into the `_hosts` subdirectory of the dotfiles repository mapping the DOTFILE_NAMES to their current linked FILE_PATHs. If the `_hosts` directory does not exist, create it first.

The locations searched, in this order, taking the first one that matches, are:

- `~/.{DOTFILE_NAME}` 
- `~/.config/*/DOTFILE_NAME` (look in all directories, but non-recursively; if the file is found in multiple directories, print a warning and skip this file)
- `~/.config/DOTFILE_NAME`

(Note that there is a . before the path that is directly in ~, but not before paths that are inside .config, to match typical conventions.)

If -h is not specified, the result of $(hostname) is used for HOSTNAME, likewise $(whoami) for -u USERNAME.

If a host file already exists for the given HOSTNAME and USERNAME, calling `dotf freeze` is a terminating error.

If the result of freezing the current config leaves out items which are part of `expected_paths`, create an appropriate `silenced_paths` section that silences these warnings, but also print a warning for each path that has been silenced.

If a file or directory exists under the given name but is not a symlink pointing at the DOTFILE_NAME, print a warning to stderr. If this occurs and a silenced path warning would need to be given if the file had been entirely missing, print the silenced path warning as well.

Output:
- Verbose: `frozen: FILE_PATH -> DOTFILE_NAME` (stdout)
- Exists but is not a symlink warning: `warning: FILENAME looks like a match for DOTFILE_NAME but is not a symlink to it; not frozen` (stderr)
- Silenced path warning: `warning: expected file DOTFILE_NAME was not found in filesystem and was automatically silenced; check 'silenced_paths' in _hosts/HOSTNAME.USERNAME.toml for details` (stderr)
- Multiple files in .config found warning: `warning: DOTFILE_NAME found multiple times in '~/.config/*', not frozen: PATHS_SEPARATED_BY_NEWLINES` (stderr)
- Host file exists error: `error: cannot freeze environment to already existing host file: HOSTNAME.USERNAME.toml` (stderr)

Return codes: SUCCESS, SUCCESS_WITH_WARNINGS (silenced some expected_paths), INVALID_ARGS, REPO_NOT_FOUND, HOST_FILE_EXISTS, PERMISSION_DENIED, UNHANDLED_EXCEPTION.


$ dotf deploy [-n|--dry-run]
First, validate the host file and exit as in `dotf validate HOST_FILE` if the file fails to validate.

Then, for each file in the host file for the current hostname and user:

1. Determine whether the path is a file or directory within the dotfiles repository.
2. Determine whether something exists at the destination, whether it is a symlink, whether it is/points to a file or a directory, and whether it points to the target file/directory in the dotfiles repository specifically.
   (a) If a parent directory of the symlink does not exist, print a warning and continue to the next path.
   (b) If no file (or directory) and no symlink exists at the destination, create an appropriate symlink pointing to the file (or directory) in the dotfiles repository.
   (c) If a symlink exists but there is a file/directory mismatch, or it points to some other file, or it is broken, take no action, print a warning, and continue to the next path.
   (d) If a file or directory exists at the destination and it is NOT a symlink, move the file/directory to `PATH.old`, create an appropriate symlink as in substep (b), and print a warning indicating that an existing file/directory was moved to .old and replaced. (If `PATH.old` already exists, instead print a warning without moving or overwriting anything.)
   (e) If a symlink exists and it already points to the target file/directory, do nothing.

If `-n` is specified, do not move or create anything, but instead print what would be done.

Once deployment is complete, if a dotfile is entered in expected_paths but not in the installed_paths or silenced_paths section of the host file used, print a warning for each missing expected_path.

In the following messages, FILENAME should be the full path to the file (using ~ where appropriate) unless otherwise noted.

Output:
- Verbose, link created: `new link: FILENAME -> DOTFILE_NAME` (stdout)
- Verbose, already linked: `already linked: FILENAME` (stdout)
- Dry-run, would create link: `would link: FILENAME -> DOTFILE_NAME` (stdout)
- Dry-run, would move existing: `would back up: FILENAME -> FILENAME.old` (stdout)
- Moved to .old warning: `warning: moved existing FILENAME to FILENAME.old before linking FILENAME -> DOTFILE_NAME` (stderr)
- Moved to .old warning: `warning: failed to replace existing FILENAME with link to DOTFILE_NAME: not overwriting existing backup FILENAME.old` (stderr)
- Symlink conflict warning: `warning: FILENAME exists and points to a target other than DOTFILE_NAME; not deploying` (stderr)
- Missing expected_path warning: `warning: expected_path DOTFILE_NAME not listed as installed or silenced in _hosts/HOSTNAME.USERNAME.toml` (stderr)
- Missing parent directories warning: `warning: parent directories of FILENAME not present; not deploying` (stderr)
- Path not in repo error: `error: DOTFILE_NAME configured in _hosts/HOSTNAME.USERNAME.toml not found in repository` (stderr)

Return codes: SUCCESS (nothing needed or clean links made), SUCCESS_WITH_WARNINGS (moved to `.old`, symlink conflicts, or missing expected_paths), INVALID_ARGS, REPO_NOT_FOUND, HOST_FILE_NOT_FOUND, PATH_NOT_FOUND (path in host file doesn't exist in repository), PERMISSION_DENIED, IO_ERROR, UNHANDLED_EXCEPTION.


$ dotf add FILENAME [-d|--dotfile-name DOTFILE_NAME] [-h HOSTNAME] [-u USERNAME] [-n|--dry-run]
Add the given FILENAME (or directory) on the filesystem to the dotfiles repository:

1. If DOTFILE_NAME is not specified, take the FILENAME and strip any directory names and leading `.`s from it to form the DOTFILE_NAME.
   (a) If the DOTFILE_NAME is now empty, print an error to stderr and return EDGE_CASE.
2. Check whether a path with the DOTFILE_NAME already exists in the dotfiles repository. If it does, terminate with PATH_EXISTS.
3. Move the FILENAME to the DOTFILE_NAME in the dotfiles repository.
4. Create a symlink from FILENAME to DOTFILE_NAME.
5. For the given HOSTNAME and USERNAME (defaulting to the current host and user if not provided), edit the appropriate host file to include this filename.

If --dry-run is specified, instead of moving and symlinking, describe what would be moved/linked where.

If the FILENAME is already a symlink, it is unclear what the intent is; print an error and terminate with INVALID_SOURCE_TYPE. In the error message, tell the user whether the DOTFILE_NAME already exists in the dotfiles repository, to help them identify what mistake they made.

If the FILENAME is a directory that is not a symlink but (recursively) contains symlinks, check if any of the symlinks are relative and point to a location outside of that directory. If they are, print a warning so indicating, since they will likely break during the move, but then continue to add the directory to the dotfiles repository.

If an appropriate host file does not exist, create one. If the `_hosts` directory doesn’t exist, create that as well.

If step (4) or step (5) fails, roll back the move. If the rollback fails, print an appropriate error message and return IO_ERROR.

If the DOTFILE_NAME differs from an existing DOTFILE_NAME only in case, print a warning but continue.

Don’t change permissions or ownership when moving files into the dotfiles repository; exit with PERMISSION_DENIED if this operation fails for permissions reasons.

Output:
- Verbose: `added: FILENAME as DOTFILE_NAME` (stdout)
- Dry-run: `would move: FILENAME -> DOTFILE_NAME` (stdout)
- Dry-run: `would link: FILENAME -> DOTFILE_NAME` (stdout)
- Dry-run: `would update: _hosts/HOSTNAME.USERNAME.toml` (stdout)
- FILENAME not found error: `error: FILENAME does not exist` (stderr)
- DOTFILE_NAME exists error: `error: DOTFILE_NAME already exists in repository` (stderr)
- Symlink error (target exists): `error: FILENAME is a symlink; DOTFILE_NAME already exists in repository` (stderr)
- Symlink error (target missing): `error: FILENAME is a symlink; DOTFILE_NAME does not exist in repository` (stderr)
- Symlink failed error: `error: failed to create symlink: FILENAME -> DOTFILE_NAME (rolling back)`
- Host file edit failed error: `error: failed to edit hosts file _hosts/HOSTNAME.USERNAME.toml (rolling back)`
- Rollback failed error: `error: rollback failed! please check dotfiles repository for your config file`
- Edge case error: `error: invalid dotfile name DOTFILE_NAME inferred from filename; please pick a valid dotfile name with -d`
- Relative symlinks in directory warning: `warning: FILENAME contains relative symlinks that may have been broken by this operation: PATHS_TO_SYMLINKS_SEPARATED_BY_NEWLINES`
- Case sensitivity warning: `warning: DOTFILE_NAME differs from existing OTHER_DOTFILE_NAME only in case; cross-platform incompatibilities may result` (stderr)

Return codes: SUCCESS, INVALID_ARGS, REPO_NOT_FOUND, HOST_FILE_NOT_FOUND, PATH_NOT_FOUND (FILENAME does not exist), PATH_EXISTS (DOTFILE_NAME already in repository), INVALID_SOURCE_TYPE (FILENAME is a symlink), PERMISSION_DENIED, IO_ERROR, UNHANDLED_EXCEPTION.


$ dotf use DOTFILE_NAME [-s|--target TARGET] [-h HOSTNAME] [-u USERNAME] [--no-deploy] [-n|--dry-run]
Add the DOTFILE_NAME to the hosts file for the current host and deploy it.

First, find DOTFILE_NAME in the dotfiles repository and check if it is in the host file.

If a host file does not exist for the given HOSTNAME and USERNAME, or the `_hosts` subdirectory of the dotfiles repository does not exist, print an error and return HOST_FILE_NOT_FOUND.

If it is already in the host file, do nothing and print a warning. Check whether the file is present in the filesystem and where the mapping points to show an appropriate warning (see cases in the list of outputs below).

If it is not already in the host file, edit the TOML to include the DOTFILE_NAME, pointing at TARGET. If TARGET is not specified, use `~/.{DOTFILE_NAME}`. Then (unless --no-deploy is used) deploy this DOTFILE_NAME as `dotf deploy` would do (including giving warnings/errors if the file already exists, etc.).

If --dry-run is specified, instead of editing the host file, describe what edit would be made.

Output:
- Verbose: `configured: DOTFILE_NAME -> TARGET` (stdout)
- Verbose, link created: `linked: TARGET -> DOTFILE_NAME` (stdout)
- Dry run: `add mapping to _hosts/HOSTNAME.USERNAME.toml and deployed: TARGET -> DOTFILE_NAME`
- Dry run: `no change: TARGET already exists in _hosts/HOSTNAME.USERNAME.toml (pointing to DOTFILE_NAME)`
- Already configured error (deployed): `warning: DOTFILE_NAME already deployed to TARGET` (stderr)
- Already configured error (deployed but to a different target): `warning: DOTFILE_NAME already configured for host and deployed to different location EXISTING_TARGET_MAPPING` (stderr)
- Already configured error (not deployed): `warning: DOTFILE_NAME already configured for host but not deployed; run 'dotf deploy'` (stderr)
- Already configured error (not deployed, points to different target): `warning: DOTFILE_NAME already configured for host, pointing to different location EXISTING_TARGET_MAPPING, but not deployed` (stderr)
- Not in repo error: `error: DOTFILE_NAME not found in repository` (stderr)
- Host file not found error: `error: no host file for HOSTNAME and USERNAME; create one in '_hosts'` (stderr)
- Deploy phase warnings: (same as `dotf deploy` warnings, to stderr)

Return codes: SUCCESS, SUCCESS_WITH_WARNINGS (deploy phase had warnings or already existed), INVALID_ARGS, REPO_NOT_FOUND, HOST_FILE_NOT_FOUND, PATH_NOT_FOUND (DOTFILE_NAME doesn't exist in repository), PERMISSION_DENIED, IO_ERROR, UNHANDLED_EXCEPTION.


$ dotf validate [-h HOSTNAME] [-u USERNAME]
Check this host file, or if not specified, all host files (across all hostnames and users) and verify:

- All paths they reference actually exist in the dotfiles repository. If any are missing, print a message indicating which are missing, and from which file.
- Host files do not reference any DOTFILE_NAMES of files/directories that begin with a `_` or `.`, or that are distinguished from other DOTFILE_NAMES only by their letter case (this latter situation is only a warning).
- Host files do not reference any DOTFILE_NAMES which are symlinks (within the dotfiles repository), which would create double redirects.
- A given host file does not have mappings where multiple keys point to the same value, which would have undefined deploy behavior.
- A given host file does not have mappings where one key points to a directory and another key points to a subdirectory or file within that directory or subdirectory, which would also have undefined deploy behavior.

If there are no host files at all, or the `_hosts` directory doesn’t exist, print an error and exist.

Output:
- Verbose: `valid: HOST_FILE` (stdout, if single file)
- Verbose: `valid: N host file(s)` (stdout, if all files)
- Missing host file error: `error: no _hosts directory in dotfiles repository (try 'dotf add')` (stderr)
- Missing host file error: `error: no host files in dotfiles repository (try 'dotf add')` (stderr)
- Missing repository error: `error: no _hosts directory in dotfiles repository` (stderr)
- Missing path error: `error: HOSTNAME.USERNAME.toml references missing DOTFILE_NAME` (stderr)
- Multiple deploy mappings error: `error: HOSTNAME.USERNAME.toml deploys both DOTFILE_NAME and OTHER_DOTFILE_NAME to the same path; please check and update your mappings` (stderr)
- Overlapping directory error: `error: HOSTNAME.USERNAME.toml deploys DOTFILE_NAME to a subdirectory of the deploy target of OTHER_DOTFILE_NAME, which is illegal; please check and update your mappings` (stderr)
- Missing path error: `error: HOSTNAME.USERNAME.toml references DOTFILE_NAME: dotfile names may not begin with . or _` (stderr)
- Symlink error: `error: DOTFILE_NAME: dotfiles in the repository may not be symlinks` (stderr)
- Silenced path missing error: `error: HOSTNAME.USERNAME.toml lists DOTFILE_NAME as a silenced path, but it does not exist in the repository` (stderr)
- Case sensitivity warning: `error: HOSTNAME.USERNAME.toml references DOTFILE_NAME: dotfile name differs only in case from OTHER_DOTFILE_NAME(S); cross-platform incompatibilities may result` (stderr)
- Parse error: `error: failed to parse HOSTNAME.USERNAME.toml: REASON` (stderr)

Return codes: SUCCESS, SUCCESS_WITH_WARNINGS, INVALID_ARGS, REPO_NOT_FOUND, CONFIG_PARSE_ERROR (invalid host file TOML), VALIDATION_FAILED, UNHANDLED_EXCEPTION.


$ dotf status [-a|--all] [DOTFILE_NAMES...]
For each dotfile (or directory) in the dotfiles repository (or the specific DOTFILE_NAMES), show its name and one of these statuses. Always compare only against the host file for the current host and username.

If ~/.bashrc points to bashrc and a matching entry is in the host file:
    [Deployed] bashrc == ~/.bashrc

If ~/.vimrc exists and does not point to vimrc, but vimrc is an installed_file in the host file:
    [Conflict] vimrc != ~/.vimrc (conflicting file, install requested)

If ~/.vimrc exists and does not point to vimrc, but vimrc is not an installed_file in the host file:

    [Conflict] vimrc != ~/.vimrc (conflicting file, install not requested)

If ~/.vimrc does not exist, and vimrc is an installed_file in the host file:
    [Missing ] vimrc ?? (not in filesystem, install requested)

If ~/.vimrc does not exist and vimrc is not an installed_file in the host file:
    If -a is not supplied, ignore this path and don't print anything.
    If it is, show:
        [Not Used] vimrc

If vimrc is in expected_paths but is not in the host file:
    [Expected] vimrc (not in host file)

For cases where the dotfile is not in installed_files, follow the same search algorithm as used in `dotf freeze` to look for matching files in the .config directories as well as directly in ~.

Output: All status output goes to stdout (this command always produces output).

Return codes: SUCCESS (all deployed correctly), SUCCESS_WITH_WARNINGS (conflicts or missing deployments detected), INVALID_ARGS, REPO_NOT_FOUND, HOST_FILE_NOT_FOUND, PATH_NOT_FOUND (specified DOTFILE_NAME doesn't exist in repository), UNHANDLED_EXCEPTION.
