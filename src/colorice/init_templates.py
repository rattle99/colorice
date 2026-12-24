"""Copy bundled default templates and config to the user's directories.

Files are never overwritten — user edits are always preserved.
"""

import importlib.resources
import os
import shutil
from importlib.resources.abc import Traversable

from colorice.paths import default_config_path


def install_default_config(quiet: bool = False, force: bool = False) -> bool:
    """Copy bundled config.toml if one doesn't exist (or force-overwrite).

    Returns True if installed, False if skipped.
    """
    dest = default_config_path()
    if os.path.isfile(dest) and not force:
        if not quiet:
            print(f"  Config already exists: {dest}")
        return False

    os.makedirs(os.path.dirname(dest), exist_ok=True)
    data_pkg = importlib.resources.files("colorice.data")
    config_resource = data_pkg.joinpath("config.toml")
    with importlib.resources.as_file(config_resource) as src_path:
        shutil.copy2(src_path, dest)

    if not quiet:
        action = "Reset" if force else "Installed"
        print(f"  {action} default config: {dest}")
        if not force:
            print(
                "  --apply needs nothing from it; add [[templates]] entries"
                " to render a template to a path of your choice."
            )

    return True


def install_default_templates(
    template_dir: str, quiet: bool = False, force: bool = False
) -> list[str]:
    """Copy bundled templates to template_dir, skipping existing files unless force.

    Returns list of newly installed/overwritten template names.
    """
    os.makedirs(template_dir, exist_ok=True)

    installed = []
    changed = []
    unchanged = []
    data_pkg = importlib.resources.files("colorice.data.templates")

    for resource in data_pkg.iterdir():
        name = resource.name
        dest = os.path.join(template_dir, name)

        if os.path.isfile(dest) and not force:
            (unchanged if _same_bytes(resource, dest) else changed).append(name)
            continue

        with importlib.resources.as_file(resource) as src_path:
            shutil.copy2(src_path, dest)
        installed.append(name)

    if not quiet:
        _report(template_dir, installed, changed, unchanged, force)

    return installed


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
