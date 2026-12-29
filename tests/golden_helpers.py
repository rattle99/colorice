"""Generated test images, their palettes and the stored snapshot of both.

Shared by tests and review tools.

The images use only integer steps and correctly rounded arithmetic (+ - * / and
sqrt), so every platform writes the same pixels.
"""

import json
from collections.abc import Callable, Iterable, Mapping
from itertools import product
from pathlib import Path

import numpy as np
from PIL import Image

from colorice.extraction import Extraction, _load_image, extract
from colorice.moods import MoodRegistry
from colorice.oklab import srgb_to_oklab
from colorice.pipeline import Options, build_palette

WIDTH, HEIGHT = 640, 360
# The built-in run settings.
N_COLORS = Options().n_colors
MIN_CONTRAST = Options().min_contrast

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


def extract_image(path: Path) -> Extraction:
    """The Extraction of the image at path with the built-in settings."""
    return extract(str(path), n_colors=N_COLORS)


def image_pixels(path: Path) -> np.ndarray:
    """The (N, 3) Oklab pixels the extraction of the image at path works on."""
    return srgb_to_oklab(_load_image(str(path)).reshape(-1, 3))


# Modes and strengths by name, as build_palette's light and strength arguments.
LIGHT_BY_MODE: dict[str, bool] = {"dark": False, "light": True}
STRENGTHS: dict[str, float] = {
    "strength 0": 0.0,
    "strength 0.5": 0.5,
    "strength 1": 1.0,
}
# The names of every mood, mode and strength an image has a stored palette for.
VARIANTS = list(product(MoodRegistry.list_names(), LIGHT_BY_MODE, STRENGTHS))


def palette_of(
    extraction: Extraction,
    mood: str = "vibrant",
    mode: str = "dark",
    strength: float = 0.0,
    pinned: Mapping[int, str] | None = None,
) -> list[str]:
    """The palette of an extraction with the built-in settings, but for those given."""
    return build_palette(
        extraction,
        MoodRegistry.get(mood),
        min_contrast=MIN_CONTRAST,
        light=LIGHT_BY_MODE[mode],
        strength=strength,
        pinned=pinned,
    )


SNAPSHOT = Path(__file__).parent / "golden" / "palettes.json"


def read_snapshot() -> dict[str, dict]:
    """Each image's stored Extraction, and the palettes by image and variant names."""
    stored = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    return {
        "extracted": {k: _from_stored(v) for k, v in stored["extracted"].items()},
        # Only the last name of a key, the strength, has a space in it.
        "palettes": {tuple(k.split(" ", 3)): v for k, v in stored["palettes"].items()},
    }


def write_snapshot(extractions: dict[str, Extraction]) -> None:
    """Store every image's rounded extraction and the palettes built from it."""
    extracted, palettes = {}, {}
    for image, extraction in extractions.items():
        extracted[image] = _stored(extraction)
        rounded = _from_stored(extracted[image])
        for mood, mode, strength in VARIANTS:
            palettes[f"{image} {mood} {mode} {strength}"] = palette_of(
                rounded, mood, mode, STRENGTHS[strength]
            )
    SNAPSHOT.parent.mkdir(exist_ok=True)
    text = _format({"extracted": extracted, "palettes": palettes})
    SNAPSHOT.write_text(text, encoding="utf-8")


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


def _from_stored(stored: dict) -> Extraction:
    """The extraction from the JSON values of _stored."""
    return Extraction(**(stored | {"colors": [np.array(c) for c in stored["colors"]]}))


def _format(snapshot: dict[str, dict]) -> str:
    """JSON with one entry per line, so a changed palette is a one-line diff."""
    groups = []
    for group, entries in snapshot.items():
        rows = ",\n".join(
            f"    {json.dumps(k)}: {json.dumps(v)}" for k, v in entries.items()
        )
        groups.append(f"  {json.dumps(group)}: {{\n{rows}\n  }}")
    return "{\n" + ",\n".join(groups) + "\n}\n"
