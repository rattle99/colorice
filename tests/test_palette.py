"""Tests for ANSI palette assignment."""

from itertools import combinations

import numpy as np
import pytest

from colorice.contrast import contrast_ratio
from colorice.oklab import (
    hex_to_oklab,
    oklab_chroma,
    oklab_from_lch,
    oklab_hue,
    srgb_to_oklab,
)
from colorice.palette import assign_ansi_roles, snap_near_grays
from colorice.slots import Lch, Slots, finish_slots, match_slots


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
    return list(srgb_to_oklab(srgb))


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


def _hue_gap(a: float, b: float) -> float:
    return abs((a - b + 180) % 360 - 180)


def test_a_color_in_gamut_is_shared_and_cannot_be_written():
    color = Lch(0.6, 0.3, 25.0).in_gamut()
    with pytest.raises(ValueError):
        color[0] = 0.0
    np.testing.assert_array_equal(color, Lch(0.6, 0.3, 25.0).in_gamut())


def test_slots_take_the_colors_nearest_their_hues():
    dark, light = oklab_from_lch(0.15, 0, 0), oklab_from_lch(0.95, 0, 0)
    red, green, blue = (oklab_from_lch(0.65, 0.12, hue) for hue in (28, 150, 258))
    palette = assign_ansi_roles([dark, blue, light, green, red], mean_lightness=0.5)
    for slot, given in ((1, red), (2, green), (4, blue)):
        hue = oklab_hue(hex_to_oklab(palette[slot]))
        assert _hue_gap(hue, oklab_hue(given)) <= 5, slot


def test_equal_hues_are_taken_in_the_order_given():
    """The second hue is nearer to red only in its last digits, which are noise."""
    first, second = oklab_from_lch(0.4, 0.1, 30 + 1e-9), oklab_from_lch(0.7, 0.1, 30)
    red = match_slots([first, second], avoid=[], light=False).colors[0]
    assert red.lightness == pytest.approx(0.4)


@pytest.mark.parametrize(
    "mean_lightness", [0.2, 0.9], ids=["room in lightness", "hues have to turn"]
)
def test_copies_of_one_color_are_kept_apart(mean_lightness):
    colors = [oklab_from_lch(0.6, 0.1, 250)] * 6
    palette = assign_ansi_roles(colors, mean_lightness=mean_lightness)
    slots = [hex_to_oklab(c) for c in palette[1:7]]
    assert np.linalg.norm(slots[0] - slots[1]) >= 0.10
    assert min(np.linalg.norm(a - b) for a, b in combinations(slots, 2)) >= 0.05
    assert max(_hue_gap(oklab_hue(c), 250) for c in slots) <= 36


def test_copies_of_one_color_share_a_band_with_no_room():
    """The contrast leaves about a third of the lightness that six copies need."""
    background = oklab_from_lch(0.28, 0, 0)
    copies = Slots([Lch(0.6, 0.1, 250)] * 6)
    slots = finish_slots(copies, background, min_contrast=7.0, light=False)
    assert np.diff(sorted(c[0] for c in slots)).min() >= 0.005


def test_a_slot_with_its_limit_beyond_the_band_leaves_the_others_apart():
    """So strong a red has the contrast only above the lightest end of the band."""
    given = [
        Lch(0.70, 0.322, 25.0),
        Lch(0.6, 0.15, 145.0),
        Lch(0.8, 0.15, 85.0),
        Lch(0.5, 0.2, 265.0),
        Lch(0.7, 0.3, 315.0),
        Lch(0.7, 0.12, 200.0),
    ]
    background = oklab_from_lch(0.28, 0, 0)
    with np.errstate(all="raise"):
        slots = finish_slots(Slots(given), background, min_contrast=4.5, light=False)
    assert np.isfinite(slots).all()
    assert min(np.linalg.norm(a - b) for a, b in combinations(slots, 2)) >= 0.05


def test_slots_clipped_to_one_end_keep_their_order():
    given = Slots([Lch(0.99 - 0.01 * slot, 0.1, 250) for slot in range(6)])
    background = oklab_from_lch(0.15, 0, 0)
    slots = finish_slots(given, background, min_contrast=3.0, light=False)
    assert max(np.diff([c[0] for c in slots])) < 0


def test_slots_use_a_lower_min_contrast():
    colors = [oklab_from_lch(0.3, 0.1, hue) for hue in range(0, 360, 60)]
    palette = assign_ansi_roles(colors, mean_lightness=0.5, min_contrast=3.0)
    assert 2.9 <= min(contrast_ratio(c, palette[0]) for c in palette[1:7]) < 4.5
