"""Pick a random wallpaper from a folder.

Standard library only, so the command line can pick before the heavy imports.
"""

import os
import random

_IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp")


def find_images(folder: str) -> list[str]:
    """Every image under folder as an absolute path, skipping hidden names.

    Sorted, so a seeded pick does not depend on the file system's listing order.
    """
    found = []
    for parent, folders, files in os.walk(os.path.abspath(folder)):
        # Pruned in place, so os.walk never descends into a hidden folder.
        folders[:] = [name for name in folders if not name.startswith(".")]
        found.extend(
            os.path.join(parent, name)
            for name in files
            if not name.startswith(".") and name.lower().endswith(_IMAGE_SUFFIXES)
        )
    return sorted(found)


def pick_image(
    folder: str, *, avoid: str | None = None, rng: random.Random | None = None
) -> str:
    """A random image under folder, never avoid unless it is the only one.

    Raises ValueError when folder holds no image.
    """
    candidates = find_images(folder)
    if not candidates:
        raise ValueError(f"No PNG, JPG or WEBP image in {folder}")
    if avoid is not None:
        avoid = os.path.abspath(avoid)
        candidates = [path for path in candidates if path != avoid] or candidates
    return (rng or random.Random()).choice(candidates)
