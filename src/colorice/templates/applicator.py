"""Template application orchestrator.

Renders every bundled colours template into the rendered folder, then each
configured [[templates]] entry to its own output, followed by its hook. A
template that cannot be found, read, rendered or written is reported and
skipped.
"""

import functools
import importlib.resources
import os
import subprocess
import sys
from dataclasses import dataclass
from importlib.resources.abc import Traversable
from pathlib import Path

from colorice.config import ColoriceConfig, TemplateMapping
from colorice.output import write_text
from colorice.paths import rendered_dir
from colorice.scheme import ColorScheme
from colorice.templates.manifest import BUNDLED_TEMPLATES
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
    packaged = _packaged_templates().get(name)
    return None if packaged is None else TemplateSource(packaged, user_copy=False)


@functools.cache
def _packaged_templates() -> dict[str, Traversable]:
    """The packaged templates by file name."""
    root = importlib.resources.files("colorice.data.templates")
    return {entry.name: entry for entry in root.iterdir() if entry.is_file()}


def apply_all_templates(
    scheme: ColorScheme,
    config: ColoriceConfig,
    dry_run: bool = False,
    no_hooks: bool = False,
    quiet: bool = False,
) -> list[str]:
    """Render the bundled templates, then each configured entry and its hook.

    Args:
        scheme: Color scheme to apply.
        config: Configuration with the template folder and entries.
        dry_run: If True, print what would be written instead of writing.
        no_hooks: If True, skip post-apply hooks.
        quiet: If True, suppress status output; warnings still print.

    Returns:
        List of output paths that were written (empty if dry_run).
    """
    written = _render_bundled(scheme, config.template_dir, dry_run, quiet)
    written += _apply_entries(scheme, config, dry_run, no_hooks, quiet)
    return written


def _bundled_mappings() -> list[TemplateMapping]:
    """Each manifest row as a mapping into the rendered folder."""
    folder = rendered_dir()
    return [
        TemplateMapping(
            name=row.template,
            input=row.template,
            output=os.path.join(folder, row.rendered),
        )
        for row in BUNDLED_TEMPLATES
    ]


def _render_bundled(
    scheme: ColorScheme, template_dir: str, dry_run: bool, quiet: bool
) -> list[str]:
    """Render every manifest row into the rendered folder."""
    written: list[str] = []
    for mapping in _bundled_mappings():
        rendered = _render(scheme, mapping, template_dir)
        if rendered is None:
            continue
        text, user_copy = rendered
        if dry_run:
            if not quiet:
                mark = " (your copy)" if user_copy else ""
                print(f"  [dry-run] {mapping.name} -> {mapping.output}{mark}")
        elif _write(mapping, text, quiet):
            written.append(mapping.output)
    if not dry_run:
        _status(f"Rendered {len(written)} templates to {rendered_dir()}", quiet)
    return written


def _apply_entries(
    scheme: ColorScheme,
    config: ColoriceConfig,
    dry_run: bool,
    no_hooks: bool,
    quiet: bool,
) -> list[str]:
    """Render each [[templates]] entry to its output, followed by its hook."""
    written: list[str] = []
    for mapping in config.templates:
        rendered = _render(scheme, mapping, config.template_dir)
        if rendered is None:
            continue
        text, _ = rendered
        if dry_run:
            if not quiet:
                print(f"  [dry-run] {mapping.name} -> {mapping.output}")
                print(text)
        elif _write(mapping, text, quiet):
            written.append(mapping.output)
            _status(f"Applied {mapping.name} -> {mapping.output}", quiet)
        else:
            continue  # a file that was not written gets no hook

        # Run hook
        if mapping.hook and not no_hooks and not dry_run:
            try:
                result = subprocess.run(
                    mapping.hook,
                    check=False,
                    shell=True,
                    timeout=10,
                    capture_output=True,
                    text=True,
                )
                if result.returncode != 0 and not quiet:
                    print(
                        f"  Warning: hook for {mapping.name} failed: "
                        f"{result.stderr.strip()}",
                        file=sys.stderr,
                    )
            except subprocess.TimeoutExpired:
                print(
                    f"  Warning: hook for {mapping.name} timed out",
                    file=sys.stderr,
                )
            except Exception as e:
                print(
                    f"  Warning: hook for {mapping.name} error: {e}",
                    file=sys.stderr,
                )

    return written


def _render(
    scheme: ColorScheme, mapping: TemplateMapping, template_dir: str
) -> tuple[str, bool] | None:
    """Render a mapping's template, with whether the user's copy was used.

    Returns None, after a warning, when the template cannot be found, read or
    rendered.
    """
    source = find_template(mapping.input, template_dir)
    if source is None:
        path = os.path.join(template_dir, mapping.input)
        _warn(f"template not found: {path} ({mapping.name})")
        return None
    try:
        text = render(scheme, source.file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        _warn(f"failed to render {mapping.name}: {e}")
        return None
    return text, source.user_copy


def _write(mapping: TemplateMapping, text: str, quiet: bool) -> bool:
    """Write a rendered template; False, after a warning, when that fails."""
    try:
        backup = write_text(mapping.output, text).backup
    except (OSError, ValueError) as e:
        _warn(f"failed to write {mapping.name}: {e}")
        return False
    if backup is not None:
        _status(f"Kept the previous {mapping.output} as {backup}", quiet)
    return True


def _status(message: str, quiet: bool) -> None:
    if not quiet:
        print(f"  {message}", file=sys.stderr)


def _warn(message: str) -> None:
    print(f"  Warning: {message}", file=sys.stderr)
