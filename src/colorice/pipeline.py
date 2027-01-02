"""The run from an image to colour schemes.

Nothing here prints or exits: problems are raised as ValueError, so the caller
decides how to report them.
"""

import os
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any

from colorice.cache import get_cache_key, load_cached, save_cache
from colorice.config import Defaults, Overrides
from colorice.contrast import is_dark_background
from colorice.extraction import Extraction, extract
from colorice.moods import BaseMood, MoodRegistry
from colorice.oklab import oklab_chroma
from colorice.palette import assign_ansi_roles, snap_near_grays
from colorice.scheme import ColorScheme, check_wallpaper

# With mode auto, an image at least this light (mean Oklab lightness) gets a
# light theme.
_AUTO_LIGHT_LIGHTNESS = 0.70


@dataclass(frozen=True)
class Options:
    """The settings of one run; the field defaults are the built-in values."""

    moods: tuple[str, ...] = ("vibrant", "muted", "warm", "cool")
    n_colors: int = 8
    min_contrast: float = 7.0
    mode: str = "dark"  # or "light" or "auto"
    strength: float = 0.0  # up to 1.0, see palette.assign_ansi_roles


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


def extract_colors(image: str, *, n_colors: int) -> tuple[Extraction, bool]:
    """The image's Extraction, and True when it came from the cache."""
    try:
        key = get_cache_key(image, n_colors=n_colors)
    except OSError as e:
        raise ValueError(f"Cannot read image: {e}") from e
    extraction = load_cached(key)
    if extraction is not None:
        return extraction, True
    extraction = extract(image, n_colors=n_colors)
    save_cache(key, extraction)
    return extraction, False


def build_palette(
    extraction: Extraction,
    mood: BaseMood,
    *,
    min_contrast: float,
    light: bool,
    strength: float,
    pinned: Mapping[int, str] | None = None,
) -> list[str]:
    """One mood's 16 hex colours from an image's Extraction."""
    colors = snap_near_grays(extraction.colors)
    return assign_ansi_roles(
        mood.transform(colors),
        mean_lightness=extraction.mean_lightness,
        gray_share=sum(
            share
            for color, share in zip(colors, extraction.shares, strict=True)
            if oklab_chroma(color) == 0
        ),
        min_contrast=min_contrast,
        light=light,
        strength=strength,
        pinned=pinned,
    )


def auto_mode(mean_lightness: float) -> str:
    """The mode auto picks for an image with this mean Oklab lightness."""
    return "light" if mean_lightness >= _AUTO_LIGHT_LIGHTNESS else "dark"


def _mode_on(background: str) -> str:
    """The mode of a theme on this background: light when black stands out more."""
    return "dark" if is_dark_background(background) else "light"


def generate(
    image: str, options: Options, overrides: Overrides | None = None
) -> Generated:
    """Every requested mood's scheme for one image, with the pinned colours in it.

    A pinned background decides the mode, whatever the options ask for.
    """
    overrides = overrides or Overrides()
    # Checked first, so an unknown mood or a wallpaper path no scheme may hold
    # fails before any extraction or caching.
    moods = [MoodRegistry.get(name) for name in options.moods]
    wallpaper = os.path.abspath(image)
    check_wallpaper(wallpaper)
    extraction, cached = extract_colors(image, n_colors=options.n_colors)
    mode = options.mode
    if overrides.background is not None:
        mode = _mode_on(overrides.background)
    elif mode == "auto":
        mode = auto_mode(extraction.mean_lightness)
    schemes = [
        ColorScheme(
            wallpaper=wallpaper,
            mood=mood.name,
            colors=build_palette(
                extraction,
                mood,
                min_contrast=options.min_contrast,
                light=mode == "light",
                strength=options.strength,
                pinned=overrides.colors,
            ),
            mode=mode,
            given_cursor=overrides.cursor,
        )
        for mood in moods
    ]
    return Generated(schemes, cached)
