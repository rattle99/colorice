"""Template application orchestrator.

Renders every bundled colours template into its app's own config folder when
that folder exists, then each configured [[templates]] entry to its own output,
and once everything is written hands the hooks to colorice.hooks. A bundled
template that an entry renders is left to the entry. A template that cannot be
found, read, rendered or written is reported and skipped. For each app whose
file this run created, it prints the line that loads the file; a dry run lists
every bundled template, where it would go and its line.
"""

import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from importlib.resources.abc import Traversable
from pathlib import Path

from colorice import hooks
from colorice.config import ColoriceConfig, TemplateMapping
from colorice.messages import kept_backup, status, warn
from colorice.output import WriteResult, write_text
from colorice.paths import tilde
from colorice.scheme import ColorScheme
from colorice.templates.manifest import (
    BUNDLED_TEMPLATES,
    Base,
    BundledTemplate,
    packaged_templates,
)
from colorice.templates.pywal_compat import render


@dataclass(frozen=True)
class TemplateSource:
    """A template file, and whether it is the user's copy or the packaged one."""

    file: Traversable
    user_copy: bool


def find_template(name: str, template_dir: str) -> TemplateSource | None:
    """Find the user's copy of a template in template_dir, else the packaged one.

    Returns None when neither exists. Packaged templates are known by plain
    file name, so a name with a folder part is looked up on disk only.
    """
    path = os.path.join(template_dir, name)
    if os.path.isfile(path):
        return TemplateSource(Path(path), user_copy=True)
    packaged = packaged_templates().get(name)
    return None if packaged is None else TemplateSource(packaged, user_copy=False)


def apply_all_templates(
    scheme: ColorScheme,
    config: ColoriceConfig,
    *,
    dry_run: bool = False,
    no_hooks: bool = False,
    quiet: bool = False,
) -> list[str]:
    """Render the bundled templates and each configured entry, then run the hooks.

    Args:
        scheme: Color scheme to apply.
        config: Configuration with the template folder, entries and hooks.
        dry_run: If True, print what would be written and run instead.
        no_hooks: If True, skip post-apply hooks.
        quiet: If True, suppress status output; warnings still print.

    Returns:
        List of output paths that were written (empty if dry_run).
    """
    written = _render_bundled(scheme, config, dry_run, quiet)
    entries = _apply_entries(scheme, config, dry_run, quiet)
    if not dry_run:
        written += [entry.output for entry in entries]
    if not no_hooks:
        hooks.run(
            scheme,
            entries,
            config.hooks,
            dry_run=dry_run,
            quiet=quiet,
            user_variables=config.variables,
        )
    return written


def _render_bundled(
    scheme: ColorScheme, config: ColoriceConfig, dry_run: bool, quiet: bool
) -> list[str]:
    """Render each manifest row into the first of its folders that exists.

    A row is left out when none of its folders exists, or when an entry
    renders its template. A dry run lists every row and writes nothing.
    """
    entries = _entry_names(config.templates)
    written: list[str] = []
    created: list[tuple[BundledTemplate, str]] = []
    for row in BUNDLED_TEMPLATES:
        entry = entries.get(row.template)
        folder = None if entry is not None else _existing_folder(row)
        if folder is None:
            if dry_run and not quiet:
                print(_skipped_line(row, entry))
            continue
        mapping = TemplateMapping(
            name=row.template, input=row.template, output=row.path(folder)
        )
        rendered = _render(scheme, mapping, config)
        if rendered is None:
            continue
        text, user_copy = rendered
        if dry_run:
            if not quiet:
                _print_dry_run(row, folder, user_copy)
            continue
        result = _write(mapping, text, quiet)
        if result is not None:
            written.append(mapping.output)
            if result.created:
                created.append((row, folder))
    if not dry_run:
        status(f"Rendered {len(written)} templates", quiet)
        if not quiet:
            _print_load_lines(_load_lines(_with_lines(created)))
    return written


def _entry_names(entries: Sequence[TemplateMapping]) -> dict[str, str]:
    """Each entry's input, with the name of the first entry that renders it."""
    # Reversed, so an earlier entry with the same input overwrites a later one.
    return {entry.input: entry.name for entry in reversed(entries)}


def _existing_folder(row: BundledTemplate) -> str | None:
    """The first of the row's folders that exists, or None when none does."""
    for folder in row.folders:
        path = folder.path()
        # Writing creates colorice's own data folder; an app's folder never is.
        if folder.base is Base.DATA or os.path.isdir(path):
            return path
    return None


def _skipped_line(row: BundledTemplate, entry: str | None) -> str:
    """The dry-run line for a row that is not rendered, saying why."""
    if entry is not None:
        return f'  [dry-run] {row.template} skipped: rendered by your entry "{entry}"'
    first = tilde(row.folders[0].path())
    return f"  [dry-run] {row.template} skipped: no folder {first}"


def _print_dry_run(row: BundledTemplate, folder: str, user_copy: bool) -> None:
    """Print where the row's file would go and, beneath it, the line that loads it."""
    mark = " (your copy)" if user_copy else ""
    print(f"  [dry-run] {row.template} -> {tilde(row.path(folder))}{mark}")
    line = row.load_line(folder)
    if line is not None:
        print(f"    {line}")


def _with_lines(
    created: Sequence[tuple[BundledTemplate, str]],
) -> list[tuple[BundledTemplate, str]]:
    """The created rows, with their folders, that name an app and a line to add."""
    return [(row, folder) for row, folder in created if row.app and row.line]


def _load_lines(rows: Sequence[tuple[BundledTemplate, str]]) -> list[str]:
    """Each row's app and line, the apps padded to one column."""
    width = max((len(row.app) for row, _ in rows), default=0)
    return [f"{row.app:<{width}}  {row.load_line(folder)}" for row, folder in rows]


def _print_load_lines(lines: Sequence[str]) -> None:
    """Print the lines under one heading, on stderr; nothing when there are none."""
    if not lines:
        return
    print("  To use them, add one line per app:", file=sys.stderr)
    for line in lines:
        print(f"    {line}", file=sys.stderr)
    print(
        '  Run "colorice --apply --dry-run" to see these lines again.', file=sys.stderr
    )


def _apply_entries(
    scheme: ColorScheme, config: ColoriceConfig, dry_run: bool, quiet: bool
) -> list[TemplateMapping]:
    """Render each [[templates]] entry to its output.

    Returns the entries that were written; in a dry run, those that would be.
    """
    done: list[TemplateMapping] = []
    for mapping in config.templates:
        rendered = _render(scheme, mapping, config)
        if rendered is None:
            continue
        text, _ = rendered
        if dry_run:
            if not quiet:
                print(f"  [dry-run] {mapping.name} -> {mapping.output}")
                print(text)
        elif _write(mapping, text, quiet) is None:
            continue
        else:
            status(f"Applied {mapping.name} -> {mapping.output}", quiet)
        done.append(mapping)
    return done


def _render(
    scheme: ColorScheme, mapping: TemplateMapping, config: ColoriceConfig
) -> tuple[str, bool] | None:
    """Render a mapping's template, with whether the user's copy was used.

    The template is looked up in the config's template folder and gets its
    [variables]. Returns None, after a warning, when the template cannot be
    found, read or rendered.
    """
    source = find_template(mapping.input, config.template_dir)
    if source is None:
        path = os.path.join(config.template_dir, mapping.input)
        warn(f"template not found: {path} ({mapping.name})")
        return None
    try:
        text = render(scheme, source.file.read_text(encoding="utf-8"), config.variables)
    except (OSError, ValueError) as e:
        warn(f"failed to render {mapping.name}: {e}")
        return None
    return text, source.user_copy


def _write(mapping: TemplateMapping, text: str, quiet: bool) -> WriteResult | None:
    """Write a rendered template; None, after a warning, when that fails."""
    try:
        result = write_text(mapping.output, text)
    except (OSError, ValueError) as e:
        warn(f"failed to write {mapping.name}: {e}")
        return None
    if result.backup is not None:
        kept_backup(mapping.output, result.backup, quiet)
    return result
