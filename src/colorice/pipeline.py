"""The run from an image to colour schemes.

Nothing here prints or exits: problems are raised as ValueError, so the caller
decides how to report them.
"""

import os
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from colorice.cache import get_cache_key, load_cached, save_cache
from colorice.config import Defaults
from colorice.extraction import (
    extract_dominant_colors,
    extract_dominant_colors_segmented,
    fill_color_gaps,
    load_and_resize,
)
from colorice.moods import BaseMood, MoodRegistry
from colorice.palette import assign_ansi_roles
from colorice.scheme import ColorScheme, check_wallpaper


@dataclass(frozen=True)
class Options:
    """The settings of one run; the field defaults are the built-in values."""

    moods: tuple[str, ...] = ("vibrant", "muted", "warm", "cool")
    n_colors: int = 8
    min_contrast: float = 7.0
    light: bool = False
    semantic: bool = False
    segment: bool = False


def resolve_options(given: Mapping[str, Any], defaults: Defaults) -> Options:
    """The run's Options from the settings given on the command line, by field name.

    A setting given there wins over the config's [defaults], which wins over
    the built-in value.
    """
    configured = {
        name: value for name, value in asdict(defaults).items() if value is not None
    }
    return Options(**(configured | dict(given)))


@dataclass(frozen=True)
class Generated:
    """One scheme per mood, in mood order, and whether extraction came from the cache."""

    schemes: list[ColorScheme]
    cached: bool


def extract_colors(
    image: str, *, n_colors: int, segment: bool
) -> tuple[list[np.ndarray], bool]:
    """The image's extracted Oklab colours, and True when they came from the cache."""
    try:
        key = get_cache_key(image, n_colors=n_colors, segment=segment)
    except OSError as e:
        raise ValueError(f"Cannot read image: {e}") from e
    colors = load_cached(key)
    if colors is not None:
        return colors, True
    if segment:
        colors = extract_dominant_colors_segmented(image, n_colors=n_colors)
    else:
        colors = extract_dominant_colors(load_and_resize(image), n_colors=n_colors)
    save_cache(key, colors)
    return colors, False


def build_palette(
    extracted: list[np.ndarray],
    mood: BaseMood,
    *,
    min_contrast: float,
    light: bool,
    semantic: bool,
) -> list[str]:
    """One mood's 16 hex colours from extracted Oklab colours."""
    colors = fill_color_gaps(extracted) if semantic else extracted
    return assign_ansi_roles(
        mood.transform(colors),
        min_contrast=min_contrast,
        light=light,
        semantic=semantic,
    )


def generate(image: str, options: Options) -> Generated:
    """Every requested mood's scheme for one image."""
    # Checked first, so an unknown mood or a wallpaper path no scheme may hold
    # fails before any extraction or caching.
    moods = [MoodRegistry.get(name) for name in options.moods]
    wallpaper = os.path.abspath(image)
    check_wallpaper(wallpaper)
    extracted, cached = extract_colors(
        image, n_colors=options.n_colors, segment=options.segment
    )
    schemes = [
        ColorScheme(
            wallpaper=wallpaper,
            mood=mood.name,
            colors=build_palette(
                extracted,
                mood,
                min_contrast=options.min_contrast,
                light=options.light,
                semantic=options.semantic,
            ),
        )
        for mood in moods
    ]
    return Generated(schemes, cached)
