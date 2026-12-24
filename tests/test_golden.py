"""Golden palette snapshots on generated images.

The snapshot holds each image's extracted colours and the 16 colours for every
mood, mode and slot assignment. Rewrite it with: pytest --update-golden
"""

import json
from itertools import product
from pathlib import Path

import numpy as np
import pytest
from golden_helpers import (
    ASSIGNMENTS,
    IMAGES,
    METHODS,
    MIN_CONTRAST,
    MODES,
    write_images,
)

from colorice.extraction import load_and_resize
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
# over ten seeds 0.004) and the share of the image's lightness range the colours
# cover (worst measured 0.86).
PIXEL_DISTANCE = 0.01
SPAN_FRACTION = 0.75

# (image, method). Stable means the extracted colours moved less than
# STABLE_DISTANCE across five clustering seeds after nearest matching; each
# comment gives that spread. Region extraction does not use the seed, and its
# colours did not move under 1e-6 relative pixel noise either.
_UNSTABLE_EXTRACTIONS = [
    # 0.000 over five seeds, but 0.16 on 7 of 60: the eighth pick hangs on a
    # gap of 4.5e-05, so it is treated as unstable.
    ("blocks", "cluster"),
    ("gradient", "cluster"),  # 0.064
    ("gray", "cluster"),  # 0.083
    ("single_hue", "cluster"),  # 0.034
    ("dark", "cluster"),  # 0.046
]
_STABLE_EXTRACTIONS = [
    ("pastel", "cluster"),  # 0.009
    ("sky", "cluster"),  # 0.000
    ("blocks", "segment"),  # 0.000
    ("gradient", "segment"),  # 0.000
    ("gray", "segment"),  # 0.000
    ("single_hue", "segment"),  # 0.000
    ("dark", "segment"),  # 0.000
    ("pastel", "segment"),  # 0.000
    ("sky", "segment"),  # 0.000
]

# (image, mood, assignment) whose palettes floating-point noise decides, so a
# last-digit difference between platforms can change whole slots. On an image
# with no green, cool moves the synthesized green to hue 175.0, the boundary
# between green and cyan; on one with neither red nor magenta, warm gives the
# synthesized red and magenta the same chroma in the red sector. Found by moving
# library results one unit in the last place; no other entry moved.
_NOISE_DECIDED = {
    ("gradient", "cool", "semantic"),
    ("single_hue", "cool", "semantic"),
    ("sky", "cool", "semantic"),
    ("single_hue", "warm", "semantic"),
}


def _key(*parts: str) -> str:
    return " ".join(parts)


def _rounded(color: np.ndarray) -> list[float]:
    # Adding 0.0 turns -0.0 into 0.0, whose sign would still flip the hue of a gray.
    return [round(float(v), 6) + 0.0 for v in color]


def _palette(
    stored: list[list[float]], mood: str, mode: str, assignment: str
) -> list[str]:
    extracted = [np.array(c) for c in stored]
    return build_palette(
        extracted,
        MoodRegistry.get(mood),
        min_contrast=MIN_CONTRAST,
        light=MODES[mode],
        semantic=ASSIGNMENTS[assignment],
    )


def _build_snapshot(image_paths: dict[str, Path]) -> dict[str, dict[str, list]]:
    """Extract every image both ways and build every palette from the rounded colours."""
    extracted, palettes = {}, {}
    for image, method in product(IMAGES, METHODS):
        stored = [_rounded(c) for c in METHODS[method](str(image_paths[image]))]
        extracted[_key(image, method)] = stored
        for variant in product(MOODS, MODES, ASSIGNMENTS):
            palettes[_key(image, method, *variant)] = _palette(stored, *variant)
    return {"extracted": extracted, "palettes": palettes}


def _format(snapshot: dict[str, dict[str, list]]) -> str:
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
def image_paths(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    return write_images(tmp_path_factory.mktemp("golden"))


@pytest.fixture(scope="session")
def golden(request: pytest.FixtureRequest, image_paths: dict[str, Path]) -> dict:
    """The stored snapshot, rewritten first when --update-golden is given."""
    if request.config.getoption("--update-golden"):
        SNAPSHOT.parent.mkdir(exist_ok=True)
        SNAPSHOT.write_text(_format(_build_snapshot(image_paths)), encoding="utf-8")
    if not SNAPSHOT.exists():
        pytest.fail(
            f"{SNAPSHOT} is missing; run pytest with --update-golden", pytrace=False
        )
    return json.loads(SNAPSHOT.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("image", "method", "mood", "mode", "assignment"),
    list(product(IMAGES, METHODS, MOODS, MODES, ASSIGNMENTS)),
)
def test_palette_matches_snapshot(golden, image, method, mood, mode, assignment):
    if (image, mood, assignment) in _NOISE_DECIDED:
        pytest.skip("floating-point noise decides this palette")
    stored = golden["palettes"][_key(image, method, mood, mode, assignment)]
    got = _palette(golden["extracted"][_key(image, method)], mood, mode, assignment)
    off = [
        f"slot {slot}: stored {s}, got {g}"
        for slot, (s, g) in enumerate(zip(stored, got, strict=True))
        if _channel_step(s, g) > MAX_CHANNEL_STEP
    ]
    assert not off, (
        f"image {image}, method {method}, mood {mood}, mode {mode}, "
        f"assignment {assignment}: " + "; ".join(off)
    )


@pytest.mark.parametrize(("image", "method"), _STABLE_EXTRACTIONS)
def test_stable_extraction_matches_snapshot(golden, image_paths, image, method):
    got = np.array(METHODS[method](str(image_paths[image])))
    stored = np.array(golden["extracted"][_key(image, method)])
    assert len(got) == len(stored)
    moved = max(_nearest(got, stored).max(), _nearest(stored, got).max())
    assert moved <= STABLE_DISTANCE, f"{image} {method}: moved {moved:.3f}"


@pytest.mark.parametrize(("image", "method"), _UNSTABLE_EXTRACTIONS)
def test_unstable_extraction_stays_on_image(golden, image_paths, image, method):
    path = str(image_paths[image])
    got = np.array(METHODS[method](path))
    assert len(got) == len(golden["extracted"][_key(image, method)])
    # Every unstable image spreads over lightness, so that is the range checked.
    pixels = srgb_to_oklab(load_and_resize(path))
    assert _nearest(got, pixels).max() <= PIXEL_DISTANCE
    assert np.ptp(got[:, 0]) >= SPAN_FRACTION * np.ptp(pixels[:, 0])
