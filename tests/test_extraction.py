"""Tests for color extraction."""

import numpy as np
import pytest
from golden_helpers import (
    IMAGES,
    N_COLORS,
    _horizontal,
    extract_image,
    image_pixels,
)
from PIL import Image

from colorice.extraction import (
    Extraction,
    _cluster_candidates,
    _extract_array,
    _farthest_first,
    _load_image,
)
from colorice.oklab import srgb_to_oklab

SEED = 42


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
def test_extraction_describes_the_image(extractions, name, lightness):
    extraction = extractions[name]
    assert np.shape(extraction.colors) == (8, 3)
    assert np.isfinite(extraction.colors).all()
    assert extraction.mean_lightness == pytest.approx(lightness, abs=0.01)


@pytest.mark.parametrize("name", IMAGES)
def test_colors_fit_the_image_as_well_as_clusters_alone(image_paths, extractions, name):
    pixels = image_pixels(image_paths[name])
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


@pytest.mark.parametrize(("name", "limit"), [("blocks", 0.03), ("sky", 0.02)])
def test_every_flat_area_is_found(extractions, name, limit):
    """Even the red patch of the sky, which covers 1 percent of the image."""
    areas = srgb_to_oklab(np.unique(IMAGES[name]().reshape(-1, 3), axis=0) / 255)
    assert _distances(areas, extractions[name].colors).min(axis=1).max() <= limit


def test_speckles_are_not_picked():
    """120 single pixels of a far color cover 0.1 percent of the image."""
    img = np.empty((300, 400, 3))
    img[:, :150] = (0.20, 0.30, 0.55)
    img[:, 150:280] = (0.75, 0.70, 0.55)
    img[:, 280:] = (0.35, 0.50, 0.35)
    k = np.arange(120)
    img[k * 37 % 300, k * 101 % 400] = speckle = (1.0, 0.0, 0.9)
    colors = _extract_array(img, N_COLORS, SEED).colors
    assert _distances(srgb_to_oklab(np.array([speckle])), colors).min() > 0.05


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
    img[:, 60:] = (0.8, 0.3, 0.2)
    extraction = _extract_array(img, N_COLORS, SEED)
    ramp, red = (srgb_to_oklab(a.reshape(-1, 3)) for a in (img[:, :60], img[:, 60:]))
    area = ramp if ramp_is_first else red
    assert np.linalg.norm(extraction.colors[0] - area.mean(axis=0)) <= 0.01
    of_red = _distances(red[:1], extraction.colors).argmin()
    assert extraction.shares[of_red] == pytest.approx(0.4)


def test_one_color_image():
    img = np.full((20, 20, 3), 0.5)
    colors = _extract_array(img, N_COLORS, SEED).colors
    assert len(colors) == N_COLORS
    assert _distances(srgb_to_oklab(img[0, :1]), colors).max() <= 1e-6


def test_extractions_compare_by_identity():
    """Comparing the arrays of two extractions with the same content would raise."""
    one, other = (Extraction([np.zeros(3)], [1.0], 0.0) for _ in range(2))
    assert one != other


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
