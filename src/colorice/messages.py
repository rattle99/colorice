"""The status, warning and error lines colorice prints on stderr.

Standard library only, so the command line can report before the heavy imports.
"""

import sys
from typing import NoReturn


def status(message: str, quiet: bool, *, blank_before: bool = False) -> None:
    """Print an indented status line unless quiet, after an empty line if asked."""
    if not quiet:
        gap = "\n" if blank_before else ""
        print(f"{gap}  {message}", file=sys.stderr)


def warn(message: str) -> None:
    """Print an indented warning, whatever quiet says."""
    print(f"  Warning: {message}", file=sys.stderr)


def fail(message: str) -> NoReturn:
    """Print an error line and exit with status 1."""
    print(f"Error: {message}", file=sys.stderr)
    sys.exit(1)


def kept_backup(path: str, backup: str, quiet: bool) -> None:
    """Say that the file replaced at path was first copied to backup."""
    status(f"Kept the previous {path} as {backup}", quiet)
