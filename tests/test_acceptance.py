"""What the palettes of every generated image must meet, measured on the hex colours.

The palettes are the stored ones, which are the same on every platform; that the code
builds them is what test_golden.py checks. A test that needs others builds its own.
"""

import re
from collections.abc import Iterable
from itertools import combinations, product

import numpy as np
import pytest
from golden_helpers import (
    IMAGES,
    LIGHT_BY_MODE,
    N_COLORS,
    STRENGTHS,
    VARIANTS,
    palette_of,
)

from colorice.contrast import contrast_ratio
from colorice.extraction import Extraction, _extract_array
from colorice.moods import MoodRegistry
from colorice.oklab import (
    hex_to_oklab,
    hex_to_rgb255,
    oklab_chroma,
    oklab_hue,
    shortest_hue_shift,
    srgb_to_oklab,
)
from colorice.palette import snap_near_grays, validate_palette
from colorice.slots import ANSI_HUES


def _all_gray(colors: list[str]) -> bool:
    return all(len(set(hex_to_rgb255(c))) == 1 for c in colors)


def _is_neutral(palette: list[str]) -> bool:
    """Whether the background, both text colours and the quiet text are exactly gray."""
    return _all_gray([palette[slot] for slot in (0, 7, 8, 15)])


def _hues(colors: Iterable[np.ndarray]) -> list[float]:
    """The hue of every colour that has one."""
    return [oklab_hue(c) for c in colors if oklab_chroma(c) > 0]


def _ansi_gaps(palette: list[str]) -> list[float]:
    """Degrees between the hue of each of the six slots and its ANSI hue."""
    slots = _hues(hex_to_oklab(c) for c in palette[1:7])
    return [
        abs(shortest_hue_shift(a, b)) for a, b in zip(slots, ANSI_HUES, strict=True)
    ]


def _assert_slots_apart(palette: list[str], label: str) -> None:
    """Every two of the six slots keep their distance, red and green the larger one."""
    slots = [hex_to_oklab(c) for c in palette[1:7]]
    assert np.linalg.norm(slots[0] - slots[1]) >= 0.10, label
    distances = [np.linalg.norm(a - b) for a, b in combinations(slots, 2)]
    assert min(distances) >= 0.05, label


@pytest.fixture(scope="module")
def stored(golden) -> dict[str, Extraction]:
    """The stored Extraction of every generated image."""
    return golden["extracted"]


@pytest.fixture(scope="module")
def palettes(golden) -> dict[tuple[str, str, str, str], list[str]]:
    """The stored palette of every generated image, mood, mode and strength."""
    return golden["palettes"]


@pytest.mark.parametrize(
    ("mood", "strength"), list(product(MoodRegistry.list_names(), STRENGTHS))
)
def test_dark_backgrounds(stored, palettes, mood, strength):
    previous = 0.0
    for image in sorted(stored, key=lambda i: stored[i].mean_lightness):
        background = hex_to_oklab(palettes[image, mood, "dark", strength][0])
        lightness = background[0]
        assert 0.145 <= lightness <= 0.285, image
        assert oklab_chroma(background) <= 0.035, image
        # A brighter image never gets a clearly darker background.
        assert lightness >= previous - 0.005, image
        previous = lightness


@pytest.mark.parametrize("variant", VARIANTS, ids=" ".join)
def test_contrast(palettes, variant):
    for image in IMAGES:
        background, *others = palettes[(image, *variant)]
        ratios = [contrast_ratio(c, background) for c in others]
        text = ratios.pop(6)
        assert text >= 6.9, image
        assert min(ratios) >= 4.4, image


@pytest.mark.parametrize("variant", VARIANTS, ids=" ".join)
def test_colors_are_told_apart(stored, palettes, variant):
    for image, extraction in stored.items():
        palette = palettes[(image, *variant)]
        # With no colour in the image and little strength the slots are grays, and
        # six grays have no room for these two distances.
        colorless = not _hues(snap_near_grays(extraction.colors))
        if not (colorless and STRENGTHS[variant[2]] < 0.5):
            _assert_slots_apart(palette, image)
        # The six slots and the text, each with its bright colour.
        colors = [hex_to_oklab(c) for c in palette]
        for color, bright in zip(colors[1:8], colors[9:], strict=True):
            assert np.linalg.norm(color - bright) >= 0.035, image


def test_no_similar_colors(palettes):
    similar = {v: validate_palette(palettes[("blocks", *v)]) for v in VARIANTS}
    assert not any(similar.values()), similar


@pytest.mark.parametrize("variant", VARIANTS, ids=" ".join)
def test_slot_hues(stored, palettes, variant):
    mood, _, strength = variant
    for image, extraction in stored.items():
        snapped = snap_near_grays(extraction.colors)
        wallpaper = _hues(MoodRegistry.get(mood).transform(snapped))
        if STRENGTHS[strength] == 0 and not wallpaper:
            continue
        colored = [c for c in palettes[(image, *variant)][1:7] if not _all_gray([c])]
        slots = _hues(hex_to_oklab(c) for c in colored)
        # When gray covers at least half of the image, the slots that its few colours do
        # not fill are exactly gray at strength 0.
        shares = zip(snapped, extraction.shares, strict=True)
        gray_share = sum(share for c, share in shares if oklab_chroma(c) == 0)
        few_colors = gray_share >= 0.5 and len(wallpaper) < 6
        has_gray_slots = few_colors and STRENGTHS[strength] == 0
        assert 0 < len(slots) < 6 if has_gray_slots else len(slots) == 6, image
        if STRENGTHS[strength] == 1:
            assert max(_ansi_gaps(palettes[(image, *variant)])) <= 5, image
        elif STRENGTHS[strength] == 0:
            off = [
                min(abs(shortest_hue_shift(hue, w)) for w in wallpaper) for hue in slots
            ]
            assert max(off) <= 36, image


@pytest.mark.parametrize(
    ("mood", "mode"), list(product(MoodRegistry.list_names(), LIGHT_BY_MODE))
)
def test_more_strength_is_never_further_from_the_ansi_hues(
    stored, palettes, mood, mode
):
    for image, extraction in stored.items():
        if not _hues(snap_near_grays(extraction.colors)):
            continue
        off = [np.mean(_ansi_gaps(palettes[image, mood, mode, s])) for s in STRENGTHS]
        # 2 degrees for the rounding to 8-bit colours.
        assert off[2] - 2 <= off[1] <= off[0] + 2, (image, off)


@pytest.mark.parametrize(
    ("mood", "mode"), list(product(MoodRegistry.list_names(), LIGHT_BY_MODE))
)
def test_gray_image_gets_a_gray_palette_until_strength_adds_color(palettes, mood, mode):
    gray, *colored = [palettes["gray", mood, mode, s] for s in STRENGTHS]
    assert _all_gray(gray), gray
    for palette in colored:
        assert _is_neutral(palette), palette
        hues = _hues(hex_to_oklab(c) for c in palette[1:7])
        assert len(hues) == 6, palette
        gaps = [abs(shortest_hue_shift(a, b)) for a, b in combinations(hues, 2)]
        assert min(gaps) >= 25, palette
        assert not validate_palette(palette), palette


@pytest.mark.parametrize(
    ("mood", "mode"), list(product(MoodRegistry.list_names(), LIGHT_BY_MODE))
)
def test_quiet_colors_fade_in_smoothly_on_a_gray_image(stored, mood, mode):
    # Built here, because most of these strengths have no stored palette.
    for strength in (0, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.75, 1):
        palette = palette_of(stored["gray"], mood, mode, strength)
        colors = [hex_to_oklab(c) for c in palette]
        # Blue, red, magenta, green, cyan, yellow.
        steps = np.diff([colors[slot][0] for slot in (4, 1, 5, 2, 6, 3)])
        # At strength 0 only the lightness tells them apart.
        assert min(steps) > (0.03 if strength == 0 else 0), (strength, palette)
        # A gray slot is never turned. The rest of the gap is the rounding to 8-bit
        # colours, which is large for the little chroma of a low strength.
        assert strength == 0 or max(_ansi_gaps(palette)) <= 12, (strength, palette)
        to_color8 = [np.linalg.norm(colors[8] - slot) for slot in colors[1:7]]
        assert min(to_color8) >= 0.035, (strength, palette)
        contrasts = [contrast_ratio(c, palette[0]) for c in palette[1:7]]
        assert min(contrasts) >= 4.4, (strength, palette)


def test_one_small_color_on_a_gray_image_stays_one_accent():
    """A flat blue on 5 percent of the gray image, extracted here."""
    img = IMAGES["gray"]()[::4, ::4] / 255
    img[30:60, 70:94] = blue = (0.16, 0.35, 0.78)
    extraction = _extract_array(img, N_COLORS, random_state=42)
    palette = palette_of(extraction)
    assert [s for s in range(1, 7) if not _all_gray([palette[s]])] == [4], palette
    _assert_slots_apart(palette, "strength 0")
    # Another hue would not take the blue further from the grays.
    given = srgb_to_oklab(np.array([blue]))[0]
    [hue] = _hues([hex_to_oklab(palette[4])])
    assert abs(shortest_hue_shift(hue, oklab_hue(given))) <= 5, palette
    assert max(_ansi_gaps(palette_of(extraction, strength=1.0))) <= 5


@pytest.mark.parametrize(
    ("darkest", "lightest"),
    [(0, 0), (255, 255), (0, 8), (247, 255)],
    ids=["black", "white", "noisy near-black", "noisy near-white"],
)
def test_nearly_uniform_image(darkest, lightest):
    """Every channel of every pixel is a random value between the two, both included.

    Extracted here: no generated image is like these, and a stored extraction is
    rounded, so it has none of the tiny chroma that a real gray comes with.
    """
    noise = np.random.default_rng(0).integers(darkest, lightest + 1, (20, 20, 3))
    extraction = _extract_array(noise / 255, N_COLORS, random_state=42)
    for variant in VARIANTS:
        mood, mode, strength = variant
        palette = palette_of(extraction, mood, mode, STRENGTHS[strength])
        assert len(palette) == 16, variant
        assert all(re.fullmatch("#[0-9a-f]{6}", c) for c in palette), variant
        assert contrast_ratio(palette[7], palette[0]) >= 6.9, variant
        if darkest == lightest:
            assert _is_neutral(palette), (variant, palette)
