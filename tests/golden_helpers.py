"""Generated test images and the palette pipeline, shared by tests and review tools.

The images use only integer steps and correctly rounded arithmetic (+ - * / and
sqrt), so every platform writes the same pixels.
"""

from collections.abc import Callable
from pathlib import Path

import numpy as np
from PIL import Image

from colorice.extraction import (
    extract_dominant_colors,
    extract_dominant_colors_segmented,
    fill_color_gaps,
    load_and_resize,
)
from colorice.moods import MoodRegistry
from colorice.palette import assign_ansi_roles

WIDTH, HEIGHT = 640, 360
# The command-line defaults.
N_COLORS = 8
MIN_CONTRAST = 7.0

RGB = tuple[int, int, int]


def _pixel_grid() -> tuple[np.ndarray, np.ndarray]:
    """Integer x and y of every pixel, as (HEIGHT, WIDTH) arrays."""
    y, x = np.mgrid[0:HEIGHT, 0:WIDTH]
    return x, y


def _fill(color: RGB) -> np.ndarray:
    return np.tile(np.array(color, dtype=float), (HEIGHT, WIDTH, 1))


def _horizontal(stops: list[RGB]) -> np.ndarray:
    """Piecewise-linear blend of evenly spaced RGB stops, left to right."""
    x, _ = _pixel_grid()
    pos = (x + 0.5) / WIDTH * (len(stops) - 1)
    index = pos.astype(int)
    frac = (pos - index)[..., None]
    rgb = np.array(stops, dtype=float)
    return rgb[index] * (1 - frac) + rgb[index + 1] * frac


def blocks() -> np.ndarray:
    """Eight flat colour blocks in a 4 by 2 grid."""
    colors = [
        (24, 26, 38),
        (196, 58, 64),
        (82, 160, 90),
        (226, 186, 72),
        (58, 102, 188),
        (150, 80, 170),
        (64, 170, 180),
        (232, 226, 210),
    ]
    x, y = _pixel_grid()
    index = x * 4 // WIDTH + 4 * (y * 2 // HEIGHT)
    return np.array(colors, dtype=float)[index]


def gradient() -> np.ndarray:
    """Indigo to magenta to orange to pale yellow, left to right."""
    return _horizontal([(46, 26, 92), (176, 48, 128), (236, 124, 56), (248, 226, 150)])


def gray() -> np.ndarray:
    """Near-black to near-white, left to right."""
    return _horizontal([(12, 12, 12), (242, 242, 242)])


def single_hue() -> np.ndarray:
    """One blue, brightest at an off-centre point and darker away from it."""
    x, y = _pixel_grid()
    # Off-centre, so no two regions of the image are mirror images with equal colours.
    dx, dy = x - 224, y - 140
    distance = np.sqrt(dx * dx + dy * dy) / 480
    # Scaling all three channels by one factor keeps the hue.
    return np.array([56.0, 140.0, 220.0]) * (1 - 0.75 * distance)[..., None]


def dark() -> np.ndarray:
    """Near-black with three dim discs."""
    discs = [
        (150, 120, (70, 22, 34)),
        (330, 240, (22, 56, 40)),
        (500, 130, (34, 34, 78)),
    ]
    x, y = _pixel_grid()
    img = _fill((10, 10, 14))
    for cx, cy, color in discs:
        img[(x - cx) ** 2 + (y - cy) ** 2 < 70**2] = color
    return img


def pastel() -> np.ndarray:
    """Five pastel stripes, left to right."""
    colors = [
        (248, 200, 210),
        (200, 235, 210),
        (215, 205, 240),
        (250, 220, 190),
        (195, 220, 245),
    ]
    x, _ = _pixel_grid()
    return np.array(colors, dtype=float)[x * len(colors) // WIDTH]


def sky() -> np.ndarray:
    """Flat sky blue with a red square covering 1 percent of the image."""
    img = _fill((120, 170, 225))
    img[220:268, 420:468] = (200, 40, 40)
    return img


IMAGES: dict[str, Callable[[], np.ndarray]] = {
    "blocks": blocks,
    "gradient": gradient,
    "gray": gray,
    "single_hue": single_hue,
    "dark": dark,
    "pastel": pastel,
    "sky": sky,
}


def write_images(folder: Path) -> dict[str, Path]:
    """Write every generated image to folder as PNG; return the paths by image name."""
    paths = {}
    for name, make in IMAGES.items():
        path = folder / f"{name}.png"
        Image.fromarray(np.round(make()).astype(np.uint8)).save(path)
        paths[name] = path
    return paths


def _cluster(path: str) -> list[np.ndarray]:
    return extract_dominant_colors(load_and_resize(path), n_colors=N_COLORS)


def _segment(path: str) -> list[np.ndarray]:
    return extract_dominant_colors_segmented(path, n_colors=N_COLORS)


# Extraction methods by name: the default clustering, and region-aware with --segment.
METHODS: dict[str, Callable[[str], list[np.ndarray]]] = {
    "cluster": _cluster,
    "segment": _segment,
}
# Modes and slot assignments by name, as make_palette's light and semantic flags.
MODES: dict[str, bool] = {"dark": False, "light": True}
ASSIGNMENTS: dict[str, bool] = {"aesthetic": False, "semantic": True}


def make_palette(
    extracted: list[np.ndarray], mood: str, light: bool, semantic: bool
) -> list[str]:
    """Turn extracted Oklab colours into 16 hex colours, as the command line does."""
    colors = fill_color_gaps(extracted) if semantic else extracted
    transformed = MoodRegistry.get(mood).transform(colors)
    return assign_ansi_roles(
        transformed, min_contrast=MIN_CONTRAST, light=light, semantic=semantic
    )
