"""Copy bundled default templates and config to the user's directories.

An existing file is kept, so user edits are preserved, unless force replaces it
with the bundled version.
"""

import importlib.resources
import os
import shutil
from importlib.resources.abc import Traversable

from colorice.config import starter_config
from colorice.templates.manifest import packaged_templates


def install_default_config(dest: str, quiet: bool = False, force: bool = False) -> bool:
    """Copy bundled config.toml to dest if no file is there (or force-overwrite).

    Returns True if installed, False if skipped.
    """
    if os.path.isfile(dest) and not force:
        if not quiet:
            print(f"  Config already exists: {dest}")
        return False

    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with importlib.resources.as_file(starter_config()) as src_path:
        shutil.copy2(src_path, dest)

    if not quiet:
        action = "Reset" if force else "Installed"
        print(f"  {action} default config: {dest}")
        if not force:
            print(
                "  It holds the hooks --apply runs; add [[templates]] entries"
                " to render a template to a path of your choice."
            )

    return True


def install_default_templates(
    template_dir: str, quiet: bool = False, force: bool = False
) -> None:
    """Copy bundled templates to template_dir, skipping existing files unless force.

    Unless quiet, reports which templates were copied and which were kept.
    """
    os.makedirs(template_dir, exist_ok=True)

    installed = []
    changed = []
    unchanged = []

    for name, resource in packaged_templates().items():
        dest = os.path.join(template_dir, name)

        if os.path.isfile(dest) and not force:
            (unchanged if _same_bytes(resource, dest) else changed).append(name)
            continue

        with importlib.resources.as_file(resource) as src_path:
            shutil.copy2(src_path, dest)
        installed.append(name)

    if not quiet:
        _report(template_dir, installed, changed, unchanged, force)


def _same_bytes(resource: Traversable, path: str) -> bool:
    """True when the file at path holds exactly the packaged resource's bytes."""
    try:
        with open(path, "rb") as f:
            return f.read() == resource.read_bytes()
    except OSError:
        # A copy colorice cannot read still hides the bundled template.
        return False


def _report(
    template_dir: str,
    installed: list[str],
    changed: list[str],
    unchanged: list[str],
    force: bool,
) -> None:
    """Print what --init did with each template, then what the copies mean."""
    if installed:
        action = "Reset" if force else "Installed"
        print(f"  {action} templates to {template_dir}:")
        for name in installed:
            print(f"    + {name}")
    if unchanged:
        print("  Already there, same as the bundled version (skipped):")
        for name in unchanged:
            print(f"    = {name}")
    if changed:
        print("  Already there, different from the bundled version (kept):")
        for name in changed:
            print(f"    * {name}")
    if not installed and not changed and not unchanged:
        print("  No templates found in package.")
        return
    print(
        f"  Templates in {template_dir} are your copies:"
        " colorice renders them instead of the bundled ones."
    )
    print("  Delete a copy to go back to the bundled version.")
