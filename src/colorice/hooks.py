"""Hooks: shell commands run once --apply has written every file.

The hooks of the [[templates]] entries that were written run first, in entry
order, then the [hooks] table in file order. A hook's {name} placeholders get
the values templates get, [variables] included, each quoted for the shell.
${name}, doubled braces and names colorice does not know are left as written,
so hooks written before placeholders existed run unchanged.
"""

import re
import shlex
import subprocess
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from colorice.config import TemplateMapping
from colorice.scheme import ColorScheme
from colorice.templates.variables import build_variables

TIMEOUT = 10  # seconds a hook may run before it is stopped

# Earlier alternatives win at the same position, so a shell expansion and a
# doubled brace are matched whole and kept before a placeholder can match inside.
_TOKEN_RE = re.compile(r"\$\{[^}]*\}|\{\{|\{([^{}]*)\}")


@dataclass(frozen=True)
class Hook:
    """A named shell command."""

    name: str
    command: str


def collect(entries: Iterable[TemplateMapping], table: Mapping[str, str]) -> list[Hook]:
    """The hooks to run: the entries' hooks, then the table's, empty ones left out."""
    hooks = [Hook(entry.name, entry.hook) for entry in entries if entry.hook]
    hooks += [Hook(name, command) for name, command in table.items() if command]
    return hooks


def substitute(
    command: str, scheme: ColorScheme, user_variables: Mapping[str, str] | None = None
) -> str:
    """The command with each known {name} replaced by its value, quoted for the shell."""
    variables = build_variables(scheme, command, user_variables)

    def _replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name is None or name not in variables:
            return match.group(0)
        return shlex.quote(variables[name])

    return _TOKEN_RE.sub(_replace, command)


def execute(name: str, command: str, quiet: bool) -> None:
    """Run one command through the shell; a failure is reported, never raised.

    A non-zero exit is silent with quiet; a timeout or a command that cannot
    start always warns.
    """
    try:
        result = subprocess.run(
            command,
            check=False,
            shell=True,
            timeout=TIMEOUT,
            capture_output=True,
            text=True,
            # Undecodable output must not stop the run.
            errors="replace",
        )
    except subprocess.TimeoutExpired:
        _warn(f"hook {name} timed out after {TIMEOUT} seconds")
        return
    except OSError as e:
        _warn(f"hook {name} could not run: {e}")
        return
    if result.returncode != 0 and not quiet:
        _warn(f"hook {name} failed: {result.stderr.strip()}")


def run(
    scheme: ColorScheme,
    entries: Iterable[TemplateMapping],
    table: Mapping[str, str],
    *,
    dry_run: bool,
    quiet: bool,
    user_variables: Mapping[str, str] | None = None,
) -> None:
    """Run each hook in order, or in a dry run list it on stdout instead.

    A hook whose placeholders cannot be filled, such as from a hand-edited
    colour that is not #rrggbb, is skipped with a warning.
    """
    for hook in collect(entries, table):
        try:
            command = substitute(hook.command, scheme, user_variables)
        except ValueError as e:
            _warn(f"hook {hook.name} skipped: {e}")
            continue
        if not dry_run:
            execute(hook.name, command, quiet)
        elif not quiet:
            print(f"  [dry-run] hook {hook.name}: {command}")


def _warn(message: str) -> None:
    print(f"  Warning: {message}", file=sys.stderr)
