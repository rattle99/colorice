"""Extraction cache: skip re-extraction for the same image and settings."""

import contextlib
import hashlib
import json
import os

import numpy as np

from colorice.extraction import EXTRACTION_VERSION, Extraction
from colorice.output import write_text
from colorice.paths import cache_dir


def _cache_path(key: str) -> str:
    return os.path.join(cache_dir(), f"{key}.json")


def _encode(extraction: Extraction) -> str:
    """The extraction as JSON text."""
    return json.dumps(
        {
            "colors": [c.tolist() for c in extraction.colors],
            "shares": extraction.shares,
            "mean_lightness": extraction.mean_lightness,
        }
    )


def _decode(text: str) -> Extraction:
    """The Extraction that _encode wrote.

    Any other text raises ValueError, KeyError or TypeError.
    """
    data = json.loads(text)
    colors, shares = np.array(data["colors"]), np.array(data["shares"])
    if colors.shape != (len(colors), 3) or shares.shape != (len(colors),):
        raise ValueError("the shares do not match the colors")
    # isfinite also raises TypeError for values that are not numbers.
    for numbers in (colors, shares, data["mean_lightness"]):
        if not np.all(np.isfinite(numbers)):
            raise ValueError("a number is not finite")
    return Extraction(
        colors=list(colors.astype(float)),
        shares=shares.astype(float).tolist(),
        mean_lightness=float(data["mean_lightness"]),
    )


def load_cached(key: str) -> Extraction | None:
    """The cached extraction, or None on a miss or when the file holds no such thing."""
    path = _cache_path(key)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return _decode(f.read())
    except (ValueError, KeyError, TypeError):
        return None


def save_cache(key: str, extraction: Extraction) -> None:
    """Save extraction result to cache; a write that fails is ignored."""
    # The cache only saves time on the next run, so a cache folder that cannot
    # be written must not stop this run after its extraction.
    with contextlib.suppress(OSError):
        write_text(_cache_path(key), _encode(extraction))


def get_cache_key(image_path: str, n_colors: int) -> str:
    """The key for an image file's contents, n_colors and the extraction version."""
    with open(image_path, "rb") as f:
        h = hashlib.sha256(f.read())
    h.update(f"n_colors={n_colors},version={EXTRACTION_VERSION}".encode())
    return h.hexdigest()
