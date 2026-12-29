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


def _palette(extraction: Extraction, mood: str, mode: str, strength: str) -> list[str]:
    return build_palette(
        extraction,
        MoodRegistry.get(mood),
        min_contrast=MIN_CONTRAST,
        light=MODES[mode],
        strength=STRENGTHS[strength],
    )


def _is_neutral(palette: list[str]) -> bool:
    """Whether the background, both text colours and the quiet text are exactly gray."""
    return all(len(set(hex_to_rgb255(palette[slot]))) == 1 for slot in (0, 7, 8, 15))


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
        (image, *variant): _palette(extraction, *variant)
        for image, extraction in extractions.items()
        for variant in VARIANTS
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
def test_colors_are_told_apart(palettes, variant):
    for image in IMAGES:
        colors = [hex_to_oklab(c) for c in palettes[(image, *variant)]]
        slots, brights = colors[1:7], colors[9:15]
        assert np.linalg.norm(colors[1] - colors[2]) >= 0.10, image
        assert min(np.linalg.norm(a - b) for a, b in combinations(slots, 2)) >= 0.05, (
            image
        )
        for color, bright in [
            *zip(slots, brights, strict=True),
            (colors[7], colors[15]),
        ]:
            assert np.linalg.norm(color - bright) >= 0.035, image


@pytest.mark.parametrize("image", ["blocks", "gray"])
def test_no_similar_colors(palettes, image):
    similar = {v: validate_palette(palettes[(image, *v)]) for v in VARIANTS}
    assert not any(similar.values()), similar


@pytest.mark.parametrize("variant", VARIANTS, ids=" ".join)
def test_slot_hues(extractions, palettes, variant):
    mood, _, strength = variant
    for image, extraction in extractions.items():
        slots = _hues(hex_to_oklab(c) for c in palettes[(image, *variant)][1:7])
        assert len(slots) == 6, image
        given = MoodRegistry.get(mood).transform(snap_near_grays(extraction.colors))
        if STRENGTHS[strength] == 1:
            assert max(_ansi_gaps(palettes[(image, *variant)])) <= 5, image
        elif STRENGTHS[strength] == 0 and (wallpaper := _hues(given)):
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


@pytest.mark.parametrize("variant", VARIANTS, ids=" ".join)
def test_gray_image_gets_quiet_slots_and_stays_neutral(palettes, variant):
    palette = palettes[("gray", *variant)]
    assert _is_neutral(palette), palette
    slots = _hues(hex_to_oklab(c) for c in palette[1:7])
    assert min(_hue_gap(a, b) for a, b in combinations(slots, 2)) >= 25, palette
    assert palette[14] != palette[15]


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
        palette = _palette(extraction, *variant)
        assert len(palette) == 16, variant
        assert all(re.fullmatch("#[0-9a-f]{6}", c) for c in palette), variant
        assert contrast_ratio(palette[7], palette[0]) >= 6.9, variant
        if darkest == lightest:
            assert _is_neutral(palette), (variant, palette)
