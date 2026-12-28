"""Golden palette snapshots on generated images.

The snapshot holds each image's Extraction, with rounded numbers, and the 16
colours built from it for every mood, mode and slot assignment. Rewrite it with:
pytest --update-golden
"""

import json
from collections.abc import Iterable
from itertools import product
from pathlib import Path

import numpy as np
import pytest
from golden_helpers import ASSIGNMENTS, IMAGES, MIN_CONTRAST, MODES

from colorice.extraction import Extraction, _load_image
from colorice.moods import MoodRegistry
from colorice.oklab import srgb_to_oklab
from colorice.pipeline import build_palette

SNAPSHOT = Path(__file__).parent / "golden" / "palettes.json"
MOODS = MoodRegistry.list_names()

# A last-digit floating-point difference between platforms can move a channel
# across a rounding edge.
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

# (image, mood, assignment) whose palettes floating-point noise decides, so a
# last-digit difference between platforms can change whole slots. On an image
# with no green, cool moves the synthesized green to hue 175.0, the boundary
# between green and cyan; on one with neither red nor magenta, warm gives the
# synthesized red and magenta the same chroma in the red sector. Found by moving
# library results other than exact zeros one unit in the last place; no other
# entry moved.
_NOISE_DECIDED = {
    ("gradient", "cool", "semantic"),
    ("single_hue", "cool", "semantic"),
    ("sky", "cool", "semantic"),
    ("single_hue", "warm", "semantic"),
}


def _key(*parts: str) -> str:
    return " ".join(parts)


def _rounded(values: Iterable[float]) -> list[float]:
    # Adding 0.0 turns -0.0 into 0.0, whose sign would still flip the hue of a gray.
    return [round(float(v), 6) + 0.0 for v in values]


def _stored(extraction: Extraction) -> dict:
    """The extraction as JSON values with rounded numbers."""
    [mean_lightness] = _rounded([extraction.mean_lightness])
    return {
        "colors": [_rounded(c) for c in extraction.colors],
        "shares": _rounded(extraction.shares),
        "mean_lightness": mean_lightness,
    }


def _palette(stored: dict, mood: str, mode: str, assignment: str) -> list[str]:
    """The palette built from an extraction in the form of _stored."""
    colors = [np.array(c) for c in stored["colors"]]
    return build_palette(
        Extraction(**(stored | {"colors": colors})),
        MoodRegistry.get(mood),
        min_contrast=MIN_CONTRAST,
        light=MODES[mode],
        semantic=ASSIGNMENTS[assignment],
    )


def _build_snapshot(extractions: dict[str, Extraction]) -> dict[str, dict]:
    """Every image's rounded extraction and the palettes built from it."""
    extracted, palettes = {}, {}
    for image, extraction in extractions.items():
        extracted[image] = stored = _stored(extraction)
        for variant in product(MOODS, MODES, ASSIGNMENTS):
            palettes[_key(image, *variant)] = _palette(stored, *variant)
    return {"extracted": extracted, "palettes": palettes}


def _format(snapshot: dict[str, dict]) -> str:
    """JSON with one entry per line, so a changed palette is a one-line diff."""
    groups = []
    for group, entries in snapshot.items():
        rows = ",\n".join(
            f"    {json.dumps(k)}: {json.dumps(v)}" for k, v in entries.items()
        )
        groups.append(f"  {json.dumps(group)}: {{\n{rows}\n  }}")
    return "{\n" + ",\n".join(groups) + "\n}\n"


def _channel_step(a: str, b: str) -> int:
    """Largest difference between two '#rrggbb' colours in one 8-bit channel."""
    return max(abs(int(a[i : i + 2], 16) - int(b[i : i + 2], 16)) for i in (1, 3, 5))


def _nearest(colors: np.ndarray, targets: np.ndarray) -> np.ndarray:
    """Oklab distance from each colour to its nearest target."""
    return np.linalg.norm(colors[:, None] - targets[None], axis=2).min(axis=1)


@pytest.fixture(scope="session")
def golden(request: pytest.FixtureRequest, extractions: dict[str, Extraction]) -> dict:
    """The stored snapshot, rewritten first when --update-golden is given."""
    if request.config.getoption("--update-golden"):
        SNAPSHOT.parent.mkdir(exist_ok=True)
        SNAPSHOT.write_text(_format(_build_snapshot(extractions)), encoding="utf-8")
    if not SNAPSHOT.exists():
        pytest.fail(
            f"{SNAPSHOT} is missing; run pytest with --update-golden", pytrace=False
        )
    return json.loads(SNAPSHOT.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("image", "mood", "mode", "assignment"),
    list(product(IMAGES, MOODS, MODES, ASSIGNMENTS)),
)
def test_palette_matches_snapshot(golden, image, mood, mode, assignment):
    if (image, mood, assignment) in _NOISE_DECIDED:
        pytest.skip("floating-point noise decides this palette")
    stored = golden["palettes"][_key(image, mood, mode, assignment)]
    got = _palette(golden["extracted"][image], mood, mode, assignment)
    off = [
        f"slot {slot}: stored {s}, got {g}"
        for slot, (s, g) in enumerate(zip(stored, got, strict=True))
        if _channel_step(s, g) > MAX_CHANNEL_STEP
    ]
    assert not off, (
        f"image {image}, mood {mood}, mode {mode}, assignment {assignment}: "
        + "; ".join(off)
    )


@pytest.mark.parametrize("image", _STABLE_EXTRACTIONS)
def test_stable_extraction_matches_snapshot(golden, extractions, image):
    got = np.array(extractions[image].colors)
    stored = np.array(golden["extracted"][image]["colors"])
    assert len(got) == len(stored)
    moved = max(_nearest(got, stored).max(), _nearest(stored, got).max())
    assert moved <= STABLE_DISTANCE, f"{image}: moved {moved:.3f}"


@pytest.mark.parametrize("image", _UNSTABLE_EXTRACTIONS)
def test_unstable_extraction_stays_on_image(golden, image_paths, extractions, image):
    got = np.array(extractions[image].colors)
    assert len(got) == len(golden["extracted"][image]["colors"])
    # Every unstable image spreads over lightness, so that is the range checked.
    pixels = srgb_to_oklab(_load_image(str(image_paths[image]))).reshape(-1, 3)
    assert _nearest(got, pixels).max() <= PIXEL_DISTANCE
    assert np.ptp(got[:, 0]) >= SPAN_FRACTION * np.ptp(pixels[:, 0])
