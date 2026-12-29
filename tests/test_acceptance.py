"""What the palettes of every generated image must meet, measured on the hex colours."""

import re
from collections.abc import Iterable
from itertools import combinations, product

import numpy as np
import pytest
from golden_helpers import IMAGES, MIN_CONTRAST, MODES, N_COLORS, STRENGTHS

from colorice.contrast import contrast_ratio
from colorice.extraction import Extraction, _extract_array
from colorice.moods import MoodRegistry
from colorice.oklab import hex_to_oklab, hex_to_rgb255, oklab_chroma, oklab_hue
from colorice.palette import snap_near_grays, validate_palette
from colorice.pipeline import build_palette

# Red, green, yellow, blue, magenta and cyan in Oklab degrees: color1 to color6.
ANSI_HUES = (25, 145, 85, 265, 315, 200)
VARIANTS = list(product(MoodRegistry.list_names(), MODES, STRENGTHS))


def _palette(
    extraction: Extraction, mood: str, mode: str, strength: float
) -> list[str]:
    return build_palette(
        extraction,
        MoodRegistry.get(mood),
        min_contrast=MIN_CONTRAST,
        light=MODES[mode],
        strength=strength,
    )


def _all_gray(colors: list[str]) -> bool:
    return all(len(set(hex_to_rgb255(c))) == 1 for c in colors)


def _is_neutral(palette: list[str]) -> bool:
    """Whether the background, both text colours and the quiet text are exactly gray."""
    return _all_gray([palette[slot] for slot in (0, 7, 8, 15)])


def _hue_gap(a: float, b: float) -> float:
    return abs((a - b + 180) % 360 - 180)


def _hues(colors: Iterable[np.ndarray]) -> list[float]:
    """The hue of every colour that has one."""
    return [oklab_hue(c) for c in colors if oklab_chroma(c) > 0]


def _ansi_gaps(palette: list[str]) -> list[float]:
    """Degrees between the hue of each of the six slots and its ANSI hue."""
    slots = _hues(hex_to_oklab(c) for c in palette[1:7])
    return [_hue_gap(a, b) for a, b in zip(slots, ANSI_HUES, strict=True)]


@pytest.fixture(scope="module")
def palettes(extractions) -> dict[tuple[str, str, str, str], list[str]]:
    """The palette of every generated image, mood, mode and strength."""
    return {
        (image, mood, mode, strength): _palette(
            extraction, mood, mode, STRENGTHS[strength]
        )
        for image, extraction in extractions.items()
        for mood, mode, strength in VARIANTS
    }


@pytest.mark.parametrize(
    ("mood", "strength"), list(product(MoodRegistry.list_names(), STRENGTHS))
)
def test_dark_backgrounds(extractions, palettes, mood, strength):
    previous = 0.0
    for image in sorted(extractions, key=lambda i: extractions[i].mean_lightness):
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
def test_colors_are_told_apart(extractions, palettes, variant):
    for image, extraction in extractions.items():
        colors = [hex_to_oklab(c) for c in palettes[(image, *variant)]]
        slots, brights = colors[1:7], colors[9:15]
        # With no colour in the image and little strength the slots are grays, and
        # six grays have no room for these two distances.
        colorless = not _hues(snap_near_grays(extraction.colors))
        if not (colorless and STRENGTHS[variant[2]] < 0.5):
            distances = [np.linalg.norm(a - b) for a, b in combinations(slots, 2)]
            assert np.linalg.norm(slots[0] - slots[1]) >= 0.10, image
            assert min(distances) >= 0.05, image
        for color, bright in [
            *zip(slots, brights, strict=True),
            (colors[7], colors[15]),
        ]:
            assert np.linalg.norm(color - bright) >= 0.035, image


def test_very_dark_slots_are_told_apart():
    """Rounding to 8 bits moves them most: the usual margin leaves two 0.0484 apart."""
    colors = [
        [0.146782, 0.002269, -0.00828],
        [0.319864, -0.049384, 0.017687],
        [0.288579, 0.07692, 0.01134],
        [0.278606, 0.013673, -0.077689],
        [0.175232, 0.004985, -0.023943],
        [0.168648, 0.01455, -0.005304],
        [0.165152, -0.003513, -0.00546],
        [0.303531, -0.044944, 0.015102],
    ]
    shares = [0.795174, 0.002779, 0.066428, 0.066318]
    shares += [0.001931, 0.001743, 0.001539, 0.064089]
    extraction = Extraction([np.array(c) for c in colors], shares, 0.175358)
    palette = _palette(extraction, "vibrant", "light", 0.5)
    slots = [hex_to_oklab(c) for c in palette[1:7]]
    assert np.linalg.norm(slots[0] - slots[1]) >= 0.10, palette
    distances = [np.linalg.norm(a - b) for a, b in combinations(slots, 2)]
    assert min(distances) >= 0.05, palette


def test_no_similar_colors(palettes):
    similar = {v: validate_palette(palettes[("blocks", *v)]) for v in VARIANTS}
    assert not any(similar.values()), similar


@pytest.mark.parametrize("variant", VARIANTS, ids=" ".join)
def test_slot_hues(extractions, palettes, variant):
    mood, _, strength = variant
    for image, extraction in extractions.items():
        given = MoodRegistry.get(mood).transform(snap_near_grays(extraction.colors))
        wallpaper = _hues(given)
        if STRENGTHS[strength] == 0 and not wallpaper:
            continue
        slots = _hues(hex_to_oklab(c) for c in palettes[(image, *variant)][1:7])
        assert len(slots) == 6, image
        if STRENGTHS[strength] == 1:
            assert max(_ansi_gaps(palettes[(image, *variant)])) <= 5, image
        elif STRENGTHS[strength] == 0:
            off = [min(_hue_gap(hue, w) for w in wallpaper) for hue in slots]
            assert max(off) <= 36, image


@pytest.mark.parametrize(
    ("mood", "mode"), list(product(MoodRegistry.list_names(), MODES))
)
def test_more_strength_is_never_further_from_the_ansi_hues(
    extractions, palettes, mood, mode
):
    for image, extraction in extractions.items():
        if not _hues(snap_near_grays(extraction.colors)):
            continue
        off = [np.mean(_ansi_gaps(palettes[image, mood, mode, s])) for s in STRENGTHS]
        # 2 degrees for the rounding to 8-bit colours.
        assert off[2] - 2 <= off[1] <= off[0] + 2, (image, off)


@pytest.mark.parametrize(
    ("mood", "mode"), list(product(MoodRegistry.list_names(), MODES))
)
def test_gray_image_gets_a_gray_palette_until_strength_adds_color(palettes, mood, mode):
    gray, *colored = [palettes["gray", mood, mode, s] for s in STRENGTHS]
    assert _all_gray(gray), gray
    for palette in colored:
        assert _is_neutral(palette), palette
        hues = _hues(hex_to_oklab(c) for c in palette[1:7])
        assert len(hues) == 6, palette
        assert min(_hue_gap(a, b) for a, b in combinations(hues, 2)) >= 25, palette
        assert not validate_palette(palette), palette


@pytest.mark.parametrize(
    ("mood", "mode"), list(product(MoodRegistry.list_names(), MODES))
)
def test_quiet_colors_fade_in_smoothly_on_a_gray_image(extractions, mood, mode):
    for strength in (0, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.75, 1):
        palette = _palette(extractions["gray"], mood, mode, strength)
        colors = [hex_to_oklab(c) for c in palette]
        # Blue, red, magenta, green, cyan, yellow.
        steps = np.diff([colors[slot][0] for slot in (4, 1, 5, 2, 6, 3)])
        # At strength 0 only the lightness tells them apart.
        assert min(steps) > (0.03 if strength == 0 else 0), (strength, palette)
        to_color8 = [np.linalg.norm(colors[8] - slot) for slot in colors[1:7]]
        assert min(to_color8) >= 0.035, (strength, palette)
        contrasts = [contrast_ratio(c, palette[0]) for c in palette[1:7]]
        assert min(contrasts) >= 4.4, (strength, palette)


@pytest.mark.parametrize(
    ("darkest", "lightest"),
    [(0, 0), (255, 255), (0, 8), (247, 255)],
    ids=["black", "white", "noisy near-black", "noisy near-white"],
)
def test_nearly_uniform_image(darkest, lightest):
    """Every channel of every pixel is a random value between the two, both included."""
    noise = np.random.default_rng(0).integers(darkest, lightest + 1, (20, 20, 3))
    extraction = _extract_array(noise / 255, N_COLORS, random_state=42)
    for variant in VARIANTS:
        mood, mode, strength = variant
        palette = _palette(extraction, mood, mode, STRENGTHS[strength])
        assert len(palette) == 16, variant
        assert all(re.fullmatch("#[0-9a-f]{6}", c) for c in palette), variant
        assert contrast_ratio(palette[7], palette[0]) >= 6.9, variant
        if darkest == lightest:
            assert _is_neutral(palette), (variant, palette)
            if STRENGTHS[strength] == 0:
                assert _all_gray(palette), (variant, palette)
                assert len(set(palette[1:7])) == 6, (variant, palette)
