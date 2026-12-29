"""Golden palette snapshots on generated images.

The snapshot holds each image's Extraction, with rounded numbers, and the 16
colours built from it for every mood, mode and strength. Rewrite it with:
pytest --update-golden
"""

import numpy as np
import pytest
from golden_helpers import IMAGES, STRENGTHS, VARIANTS, image_pixels, palette_of

# A last-digit floating-point difference between platforms can move a channel
# across a rounding edge: one step. For one stored palette (dark, vibrant, light,
# strength 0.5) one step more in color6 would change the margin the slots are
# spread with, and so move other colours by up to 5 steps. That value is 0.81 of a
# step from its rounding edge, so a last digit does not reach it. Checked for every
# palette by moving the results of cbrt, arctan2, cos, sin, sqrt and the sRGB power,
# except exact zeros, one unit in the last place.
MAX_CHANNEL_STEP = 1
# Oklab distance a stable extraction may move.
STABLE_DISTANCE = 0.02
# For unstable extractions: Oklab distance to the nearest pixel (worst measured
# over 60 seeds 0.003) and the share of the image's lightness range the colours
# cover (worst measured 0.86).
PIXEL_DISTANCE = 0.01
SPAN_FRACTION = 0.75

# Stable means the extracted colours moved less than STABLE_DISTANCE across five
# clustering seeds after nearest matching; each comment gives that spread. The
# stable images also stayed within it over 60 seeds and under 1e-6 relative pixel
# noise.
_UNSTABLE_EXTRACTIONS = [
    # 0.000 over 60 seeds and under the noise too, but the eighth pick hangs on a
    # gap of 4.4e-05 to a colour 0.23 away, so it is treated as unstable.
    "blocks",
    "gradient",  # 0.060
    "gray",  # 0.081
    "single_hue",  # 0.033
    "dark",  # 0.046
]
_STABLE_EXTRACTIONS = [
    "pastel",  # 0.009
    "sky",  # 0.000
]


def _channel_step(a: str, b: str) -> int:
    """Largest difference between two '#rrggbb' colours in one 8-bit channel."""
    return max(abs(int(a[i : i + 2], 16) - int(b[i : i + 2], 16)) for i in (1, 3, 5))


def _nearest(colors: np.ndarray, targets: np.ndarray) -> np.ndarray:
    """Oklab distance from each colour to its nearest target."""
    return np.linalg.norm(colors[:, None] - targets[None], axis=2).min(axis=1)


@pytest.mark.parametrize(
    ("image", "mood", "mode", "strength"),
    [(image, *variant) for image in IMAGES for variant in VARIANTS],
)
def test_palette_matches_snapshot(golden, image, mood, mode, strength):
    stored = golden["palettes"][image, mood, mode, strength]
    got = palette_of(golden["extracted"][image], mood, mode, STRENGTHS[strength])
    off = [
        f"slot {slot}: stored {s}, got {g}"
        for slot, (s, g) in enumerate(zip(stored, got, strict=True))
        if _channel_step(s, g) > MAX_CHANNEL_STEP
    ]
    assert not off, (
        f"image {image}, mood {mood}, mode {mode}, {strength}: " + "; ".join(off)
    )


@pytest.mark.parametrize("image", _STABLE_EXTRACTIONS)
def test_stable_extraction_matches_snapshot(golden, extractions, image):
    got = np.array(extractions[image].colors)
    stored = np.array(golden["extracted"][image].colors)
    assert len(got) == len(stored)
    moved = max(_nearest(got, stored).max(), _nearest(stored, got).max())
    assert moved <= STABLE_DISTANCE, f"{image}: moved {moved:.3f}"


@pytest.mark.parametrize("image", _UNSTABLE_EXTRACTIONS)
def test_unstable_extraction_stays_on_image(golden, image_paths, extractions, image):
    got = np.array(extractions[image].colors)
    assert len(got) == len(golden["extracted"][image].colors)
    # Every unstable image spreads over lightness, so that is the range checked.
    pixels = image_pixels(image_paths[image])
    assert _nearest(got, pixels).max() <= PIXEL_DISTANCE
    assert np.ptp(got[:, 0]) >= SPAN_FRACTION * np.ptp(pixels[:, 0])
