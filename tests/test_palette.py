"""Tests for ANSI palette assignment."""

import numpy as np
import pytest

from colorice.contrast import contrast_ratio
from colorice.extraction import fill_color_gaps
from colorice.oklab import hex_to_oklab, oklab_chroma, oklab_from_lch, srgb_to_oklab
from colorice.palette import assign_ansi_roles, snap_near_grays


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
    palette = assign_ansi_roles(colors, mean_lightness=0.5)
    assert len(palette) == 16
    assert all(c.startswith("#") and len(c) == 7 for c in palette)


def test_foreground_contrast():
    """Foreground (color7) should have good contrast against background (color0)."""
    colors = _make_diverse_colors()
    palette = assign_ansi_roles(colors, mean_lightness=0.5, min_contrast=7.0)
    ratio = contrast_ratio(palette[7], palette[0])
    assert ratio >= 6.5, f"fg/bg contrast was {ratio}"


def test_colors_are_distinguishable():
    """Colors 1-6 should be visually distinct from each other."""
    colors = _make_diverse_colors()
    palette = assign_ansi_roles(colors, mean_lightness=0.5)
    # Just check they're not all the same
    unique = set(palette[1:7])
    assert len(unique) >= 4, f"Only {len(unique)} unique colors in slots 1-6"


def test_light_theme():
    """Light theme should have light background and dark foreground."""
    colors = _make_diverse_colors()
    palette = assign_ansi_roles(colors, mean_lightness=0.5, light=True)
    # Background should be lighter than foreground
    from colorice.contrast import relative_luminance

    bg_lum = relative_luminance(palette[0])
    fg_lum = relative_luminance(palette[7])
    assert bg_lum > fg_lum, "Light theme bg should be lighter than fg"


@pytest.mark.parametrize(
    ("mean_lightness", "expected"),
    [(0.05, 0.15), (0.20, 0.15), (0.50, 0.215), (0.80, 0.28), (0.95, 0.28)],
)
def test_dark_background_follows_the_image(mean_lightness, expected):
    """The darkest color is a strong red, which the background only hints at."""
    srgb = np.array([[0.35, 0.0, 0.0], [0.2, 0.5, 0.8], [0.9, 0.85, 0.7]])
    palette = assign_ansi_roles(
        list(srgb_to_oklab(srgb)), mean_lightness=mean_lightness
    )
    background = hex_to_oklab(palette[0])
    assert background[0] == pytest.approx(expected, abs=0.005)
    assert oklab_chroma(background) <= 0.035


def test_near_grays_become_gray():
    near_gray, tinted = (oklab_from_lch(0.4, chroma, 250) for chroma in (0.019, 0.021))
    snapped, kept = snap_near_grays([near_gray, tinted])
    np.testing.assert_array_equal(snapped, [0.4, 0.0, 0.0])
    np.testing.assert_array_equal(kept, tinted)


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
    palette = assign_ansi_roles(filled, mean_lightness=0.2)
    assert len(palette) == 16
