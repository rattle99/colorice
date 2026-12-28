"""Tests for color extraction."""

from pathlib import Path

import numpy as np
import pytest
from golden_helpers import IMAGES, N_COLORS, _horizontal, extract_image
from PIL import Image

from colorice.extraction import (
    _cluster_candidates,
    _extract_array,
    _farthest_first,
    _load_image,
    fill_color_gaps,
)
from colorice.oklab import srgb_to_oklab

SEED = 42


def _pixels(path: Path) -> np.ndarray:
    """The (N, 3) Oklab pixels the extraction of the image at path works on."""
    return srgb_to_oklab(_load_image(str(path)).reshape(-1, 3))


def _distances(points: np.ndarray, colors: list[np.ndarray]) -> np.ndarray:
    """Oklab distance from every point (row) to every color (column)."""
    return np.linalg.norm(points[:, None] - np.array(colors), axis=2)


@pytest.mark.parametrize(
    ("name", "lightness"),
    [
        ("blocks", 0.611),
        ("gradient", 0.607),
        ("gray", 0.585),
        ("single_hue", 0.468),
        ("dark", 0.175),
        ("pastel", 0.890),
        ("sky", 0.722),
    ],
)
def test_extraction_describes_the_image(image_paths, extractions, name, lightness):
    extraction = extractions[name]
    assert np.shape(extraction.colors) == (8, 3)
    assert np.isfinite(extraction.colors).all()
    nearest = _distances(_pixels(image_paths[name]), extraction.colors).argmin(axis=1)
    shares = np.bincount(nearest, minlength=8) / len(nearest)
    np.testing.assert_allclose(extraction.shares, shares)
    assert extraction.mean_lightness == pytest.approx(lightness, abs=0.01)


@pytest.mark.parametrize("name", IMAGES)
def test_colors_fit_the_image_as_well_as_clusters_alone(image_paths, extractions, name):
    pixels = _pixels(image_paths[name])
    colors, shares = _cluster_candidates(pixels, N_COLORS, SEED)
    clusters_alone = _farthest_first(list(colors), N_COLORS, int(np.argmax(shares)))
    fit, reference = (
        _distances(pixels, picked).min(axis=1).mean()
        for picked in (extractions[name].colors, clusters_alone)
    )
    assert fit <= 1.10 * reference


def test_smooth_gradient_gives_distinct_colors(tmp_path):
    stops = [(30, 40, 90), (40, 140, 150), (90, 180, 90), (230, 200, 80), (220, 90, 70)]
    path = tmp_path / "gradient.png"
    Image.fromarray(np.round(_horizontal(stops)).astype(np.uint8)).save(path)
    colors = extract_image(path).colors
    assert len(colors) == 8
    pairs = _distances(np.array(colors), colors)[np.triu_indices(8, k=1)]
    assert pairs.min() >= 0.04


def test_small_patch_is_found(extractions):
    red = srgb_to_oklab(np.array([[200, 40, 40]]) / 255)
    assert _distances(red, extractions["sky"].colors).min() <= 0.05


@pytest.mark.parametrize(
    ("ramp_ends", "ramp_is_first"),
    [((0.4, 0.5), True), ((0.1, 0.9), False)],
    ids=["ramp close to one color", "ramp of many colors"],
)
def test_color_of_the_largest_area_comes_first(ramp_ends, ramp_is_first):
    """A gray ramp, which is one region, covers 60 percent and a flat red the rest.

    The ramp takes many clusters, so only its region can come before the red,
    and only when the ramp's mean stands for all of it.
    """
    img = np.empty((10, 100, 3))
    img[:, :60] = np.linspace(*ramp_ends, 60)[:, None]
    img[:, 60:] = red = (0.8, 0.3, 0.2)
    first = _extract_array(img, N_COLORS, SEED).colors[0]
    area = img[:, :60].reshape(-1, 3) if ramp_is_first else np.array([red])
    assert np.linalg.norm(first - srgb_to_oklab(area).mean(axis=0)) <= 0.01


def test_one_color_image():
    colors = _extract_array(np.full((20, 20, 3), 0.5), N_COLORS, SEED).colors
    assert len(colors) >= 1
    assert np.isfinite(colors).all()


def test_fill_color_gaps_adds_missing():
    """Should synthesize colors for missing hue sectors."""
    # Only provide red-ish colors
    red_colors = [
        srgb_to_oklab(np.array([[0.9, 0.1, 0.1]]))[0],
        srgb_to_oklab(np.array([[0.8, 0.2, 0.1]]))[0],
    ]
    filled = fill_color_gaps(red_colors)
    assert len(filled) > len(red_colors), "Should have added synthetic colors"


def test_fill_color_gaps_preserves_existing():
    """Should not remove existing colors."""
    colors = [
        srgb_to_oklab(np.array([[1.0, 0.0, 0.0]]))[0],
        srgb_to_oklab(np.array([[0.0, 1.0, 0.0]]))[0],
    ]
    filled = fill_color_gaps(colors)
    # Original colors should still be present
    for orig in colors:
        assert any(np.allclose(orig, f, atol=0.001) for f in filled)


@pytest.mark.parametrize(
    ("write", "message"),
    [
        (lambda path: path.write_text("not an image"), "Cannot open image"),
        (lambda path: Image.new("RGB", (300, 100)).save(path), "too small"),
    ],
    ids=["unreadable", "too-small"],
)
def test_load_rejects_unusable_image(tmp_path, write, message):
    path = tmp_path / "image.png"
    write(path)
    with pytest.raises(ValueError, match=message):
        _load_image(str(path))
