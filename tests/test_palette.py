"""Tests for ANSI palette assignment."""

import numpy as np

from colorice.contrast import contrast_ratio
from colorice.extraction import fill_color_gaps
from colorice.oklab import srgb_to_oklab
from colorice.palette import assign_ansi_roles


def _make_diverse_colors() -> list[np.ndarray]:
    """Create a diverse set of test colors."""
    srgb = np.array(
        [
            [0.9, 0.1, 0.1],  # red
            [0.1, 0.8, 0.1],  # green
            [0.9, 0.9, 0.1],  # yellow
            [0.1, 0.2, 0.9],  # blue
            [0.8, 0.1, 0.8],  # magenta
            [0.1, 0.8, 0.8],  # cyan
            [0.05, 0.05, 0.05],  # dark
            [0.95, 0.95, 0.95],  # light
        ]
    )
    return fill_color_gaps(list(srgb_to_oklab(srgb)))


def test_assigns_16_colors():
    """Should return exactly 16 hex colors."""
    colors = _make_diverse_colors()
    palette = assign_ansi_roles(colors)
    assert len(palette) == 16
    assert all(c.startswith("#") and len(c) == 7 for c in palette)


def test_foreground_contrast():
    """Foreground (color7) should have good contrast against background (color0)."""
    colors = _make_diverse_colors()
    palette = assign_ansi_roles(colors, min_contrast=7.0)
    ratio = contrast_ratio(palette[7], palette[0])
    assert ratio >= 6.5, f"fg/bg contrast was {ratio}"


def test_colors_are_distinguishable():
    """Colors 1-6 should be visually distinct from each other."""
    colors = _make_diverse_colors()
    palette = assign_ansi_roles(colors)
    # Just check they're not all the same
    unique = set(palette[1:7])
    assert len(unique) >= 4, f"Only {len(unique)} unique colors in slots 1-6"


def test_light_theme():
    """Light theme should have light background and dark foreground."""
    colors = _make_diverse_colors()
    palette = assign_ansi_roles(colors, light=True)
    # Background should be lighter than foreground
    from colorice.contrast import relative_luminance

    bg_lum = relative_luminance(palette[0])
    fg_lum = relative_luminance(palette[7])
    assert bg_lum > fg_lum, "Light theme bg should be lighter than fg"


def test_monotone_image():
    """Should handle an image with very little color variety."""
    # All similar dark blue
    srgb = np.array(
        [
            [0.02, 0.03, 0.22],
            [0.04, 0.12, 0.26],
            [0.08, 0.08, 0.28],
            [0.12, 0.03, 0.30],
            [0.13, 0.13, 0.34],
        ]
    )
    filled = fill_color_gaps(list(srgb_to_oklab(srgb)))
    palette = assign_ansi_roles(filled)
    assert len(palette) == 16
