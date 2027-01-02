"""Tests for ANSI palette assignment."""

from itertools import combinations

import numpy as np
import pytest

from colorice.contrast import contrast_ratio
from colorice.oklab import (
    Lch,
    hex_to_oklab,
    oklab_chroma,
    oklab_from_lch,
    oklab_hue,
    shortest_hue_shift,
    srgb_to_oklab,
)
from colorice.palette import assign_ansi_roles, snap_near_grays
from colorice.slots import Slots, finish_slots, match_slots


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


def test_a_color_in_gamut_is_shared_and_cannot_be_written():
    color = Lch(0.6, 0.3, 25.0).in_gamut()
    assert Lch(0.6, 0.3, 25.0).in_gamut() is color
    with pytest.raises(ValueError):
        color[0] = 0.0


def test_slots_take_the_colors_nearest_their_hues():
    dark, light = oklab_from_lch(0.15, 0, 0), oklab_from_lch(0.95, 0, 0)
    red, green, blue = (oklab_from_lch(0.65, 0.12, hue) for hue in (28, 150, 258))
    palette = assign_ansi_roles([dark, blue, light, green, red], mean_lightness=0.5)
    for slot, given in ((1, red), (2, green), (4, blue)):
        hue = oklab_hue(hex_to_oklab(palette[slot]))
        assert abs(shortest_hue_shift(hue, oklab_hue(given))) <= 5, slot


def test_equal_hues_are_taken_in_the_order_given():
    """The second hue is nearer to red only in its last digits, which are noise."""
    first, second = oklab_from_lch(0.4, 0.1, 30 + 1e-9), oklab_from_lch(0.7, 0.1, 30)
    red = match_slots([first, second], avoid=[], light=False).colors[0]
    assert red.lightness == pytest.approx(0.4)


@pytest.mark.parametrize(
    ("gray_share", "colored"), [(0.49, {1, 2, 3, 4, 5, 6}), (0.5, {4})]
)
def test_one_color_is_used_again_unless_gray_covers_half(gray_share, colored):
    colors = [oklab_from_lch(0.2, 0, 0), oklab_from_lch(0.5, 0.15, 262)]
    palette = assign_ansi_roles(colors, mean_lightness=0.3, gray_share=gray_share)
    chromas = [oklab_chroma(hex_to_oklab(c)) for c in palette]
    assert {slot for slot in range(1, 7) if chromas[slot] > 0.01} == colored


@pytest.mark.parametrize(
    "by_slot",
    [{2: Lch(0.7, 0.06, 130)}, {1: Lch(0.9, 0.05, 0), 3: Lch(0.7, 0.05, 60)}],
    ids=["one color", "two colors"],
)
def test_gray_slots_do_not_turn_the_weak_colors_of_a_bright_image(by_slot):
    """The gray slots and the colors have too little room in lightness to be apart."""
    grays = [oklab_from_lch(0.3, 0, 0), oklab_from_lch(0.95, 0, 0)]
    colors = [oklab_from_lch(*color) for color in by_slot.values()]
    palette = assign_ansi_roles([*grays, *colors], mean_lightness=0.9, gray_share=0.9)
    for slot, given in by_slot.items():
        hue = oklab_hue(hex_to_oklab(palette[slot]))
        assert abs(shortest_hue_shift(hue, given.hue)) <= 1, slot


@pytest.mark.parametrize(
    "mean_lightness", [0.2, 0.9], ids=["room in lightness", "hues have to turn"]
)
def test_copies_of_one_color_are_kept_apart(mean_lightness):
    colors = [oklab_from_lch(0.6, 0.1, 250)] * 6
    palette = assign_ansi_roles(colors, mean_lightness=mean_lightness)
    slots = [hex_to_oklab(c) for c in palette[1:7]]
    assert np.linalg.norm(slots[0] - slots[1]) >= 0.10
    assert min(np.linalg.norm(a - b) for a, b in combinations(slots, 2)) >= 0.05
    assert max(abs(shortest_hue_shift(oklab_hue(c), 250)) for c in slots) <= 36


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
