"""What the palettes of every generated image must meet, measured on the hex colours."""

import re
from itertools import product

import numpy as np
import pytest
from golden_helpers import ASSIGNMENTS, MIN_CONTRAST, MODES, N_COLORS

from colorice.contrast import contrast_ratio
from colorice.extraction import Extraction, _extract_array
from colorice.moods import MoodRegistry
from colorice.oklab import hex_to_oklab, hex_to_rgb255, oklab_chroma
from colorice.pipeline import build_palette

VARIANTS = list(product(MoodRegistry.list_names(), MODES, ASSIGNMENTS))


def _palette(
    extraction: Extraction, mood: str, mode: str, assignment: str
) -> list[str]:
    return build_palette(
        extraction,
        MoodRegistry.get(mood),
        min_contrast=MIN_CONTRAST,
        light=MODES[mode],
        semantic=ASSIGNMENTS[assignment],
    )


def _is_neutral(palette: list[str]) -> bool:
    """Whether the background, both text colours and the quiet text are exactly gray."""
    return all(len(set(hex_to_rgb255(palette[slot]))) == 1 for slot in (0, 7, 8, 15))


@pytest.mark.parametrize(
    ("mood", "assignment"), list(product(MoodRegistry.list_names(), ASSIGNMENTS))
)
def test_dark_palettes(extractions, mood, assignment):
    previous = 0.0
    for image, extraction in sorted(
        extractions.items(), key=lambda item: item[1].mean_lightness
    ):
        palette = build_palette(
            extraction,
            MoodRegistry.get(mood),
            min_contrast=MIN_CONTRAST,
            light=False,
            semantic=ASSIGNMENTS[assignment],
        )
        background = hex_to_oklab(palette[0])
        lightness = background[0]
        assert 0.145 <= lightness <= 0.285, image
        assert oklab_chroma(background) <= 0.035, image
        assert contrast_ratio(palette[7], palette[0]) >= 6.9, image
        assert contrast_ratio(palette[8], palette[0]) >= 4.4, image
        # A brighter image never gets a clearly darker background.
        assert lightness >= previous - 0.005, image
        previous = lightness


@pytest.mark.parametrize(("mood", "mode", "assignment"), VARIANTS)
def test_gray_image_stays_neutral(extractions, mood, mode, assignment):
    palette = _palette(extractions["gray"], mood, mode, assignment)
    assert _is_neutral(palette), palette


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
