"""The most different colors of an image, picked in Oklab space.

There are two kinds of candidates: the centroids of a KMeans clustering with
more clusters than colors asked for, and the mean color of each Felzenszwalb
region that is close to one color. A farthest-first pick over all of them keeps
the color of a small region, and the clusters keep a smooth image, which can be
a single region, from giving too few colors.
"""

from dataclasses import dataclass

import numpy as np
from PIL import Image
from sklearn.cluster import KMeans

from colorice.oklab import oklab_chroma, oklab_from_lch, oklab_hue, srgb_to_oklab

# Raise this whenever the same image can give a different Extraction: it is part
# of the cache key, so results stored by an older version are not used.
EXTRACTION_VERSION = 1

# Largest mean Oklab distance from a region's pixels to their mean. The mean of
# a region that spreads further is a blend the image may not contain.
_MAX_REGION_SPREAD = 0.05


@dataclass(frozen=True)
class Extraction:
    """An image's colors, and what later steps need to know about the image."""

    # Oklab, in pick order: the candidate that covers most of the image is first.
    colors: list[np.ndarray]
    # For each color, the fraction of the pixels that are nearest to it.
    shares: list[float]
    # Mean Oklab lightness of the pixels.
    mean_lightness: float


def extract(path: str, n_colors: int = 8, random_state: int = 42) -> Extraction:
    """The n_colors most different colors of the image at path."""
    return _extract_array(_load_image(path), n_colors, random_state)


def _load_image(path: str, max_pixels: int = 64_000) -> np.ndarray:
    """Load image, resize to ~max_pixels, return (H, W, 3) sRGB [0,1] array."""
    try:
        img = Image.open(path)
    except Exception as e:
        raise ValueError(f"Cannot open image '{path}': {e}") from e

    img = img.convert("RGB")
    w, h = img.size
    total = w * h

    if w < 256 or h < 256:
        raise ValueError(
            f"Image '{path}' is too small ({w}x{h} pixels). "
            "Minimum size is 256x256. Wallpaper-sized images work best."
        )

    if total > max_pixels:
        scale = (max_pixels / total) ** 0.5
        new_w = max(1, int(w * scale))
        new_h = max(1, int(h * scale))
        img = img.resize((new_w, new_h), Image.LANCZOS)

    return np.array(img) / 255.0


def _farthest_first(
    candidates: list[np.ndarray],
    n: int,
    seed_idx: int = 0,
) -> list[np.ndarray]:
    """Greedily pick n most spread-out colors from candidates.

    Starts with the seed, then repeatedly picks the candidate
    whose minimum distance to all already-picked colors is largest.
    """
    picked = [candidates[seed_idx]]
    remaining = [c for i, c in enumerate(candidates) if i != seed_idx]

    while len(picked) < n and remaining:
        best_idx = 0
        best_min_dist = -1.0

        for i, c in enumerate(remaining):
            min_dist = min(float(np.linalg.norm(c - p)) for p in picked)
            if min_dist > best_min_dist:
                best_min_dist = min_dist
                best_idx = i

        picked.append(remaining.pop(best_idx))

    return picked


def _extract_array(img: np.ndarray, n_colors: int, random_state: int) -> Extraction:
    """The Extraction of an (H, W, 3) sRGB [0,1] array."""
    pixels = srgb_to_oklab(img.reshape(-1, 3))
    cluster_colors, cluster_shares = _cluster_candidates(pixels, n_colors, random_state)
    region_colors, region_shares = _region_candidates(img, pixels)
    candidates = [*cluster_colors, *region_colors]
    seed_idx = int(np.argmax([*cluster_shares, *region_shares]))
    colors = _farthest_first(candidates, n_colors, seed_idx)
    return Extraction(
        colors=colors,
        shares=_nearest_shares(pixels, colors),
        mean_lightness=float(pixels[:, 0].mean()),
    )


def _cluster_candidates(
    pixels: np.ndarray, n_colors: int, random_state: int
) -> tuple[np.ndarray, np.ndarray]:
    """The KMeans centroids of (N, 3) Oklab pixels, and each cluster's pixel share.

    Four clusters per color asked for, so that a large uniform area such as a
    sky does not use them all up and accent colors get their own.
    """
    n_clusters = min(n_colors * 4, len(pixels))
    kmeans = KMeans(n_clusters=n_clusters, random_state=random_state, n_init=10)
    kmeans.fit(pixels)
    counts = np.bincount(kmeans.labels_, minlength=n_clusters)
    return kmeans.cluster_centers_, counts / len(pixels)


def _region_candidates(
    img: np.ndarray, pixels: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """The mean color of each region that is close to one color, and its pixel share.

    img is the (H, W, 3) sRGB array the regions are found in, and pixels the
    same pixels as (N, 3) Oklab.
    """
    # Imported here, so a run that reads the cache does not load it.
    from skimage.segmentation import felzenszwalb

    # A higher scale gives fewer, larger regions; one smaller than min_size
    # pixels joins a neighbor. Both suit an image of about 64,000 pixels.
    labels = felzenszwalb(img, scale=100, min_size=50)
    _, region, counts = np.unique(
        labels.ravel(), return_inverse=True, return_counts=True
    )
    totals = [np.bincount(region, weights=channel) for channel in pixels.T]
    means = np.stack(totals, axis=1) / counts[:, None]
    distances = np.linalg.norm(pixels - means[region], axis=1)
    spreads = np.bincount(region, weights=distances) / counts
    kept = spreads <= _MAX_REGION_SPREAD
    return means[kept], counts[kept] / len(pixels)


def _nearest_shares(pixels: np.ndarray, colors: list[np.ndarray]) -> list[float]:
    """For each color, the fraction of the pixels whose nearest color it is."""
    distances = np.linalg.norm(pixels[:, None] - np.array(colors), axis=2)
    counts = np.bincount(distances.argmin(axis=1), minlength=len(colors))
    return (counts / len(pixels)).tolist()


# Hue sectors for ANSI color roles
HUE_SECTORS = {
    "red": [(330, 360), (0, 50)],
    "yellow": [(50, 120)],
    "green": [(120, 175)],
    "cyan": [(175, 240)],
    "blue": [(240, 300)],
    "magenta": [(300, 330)],
}

# Center hue for synthesis when a sector has no extracted color
HUE_CENTERS = {
    "red": 25,
    "yellow": 85,
    "green": 145,
    "cyan": 200,
    "blue": 265,
    "magenta": 315,
}


def _hue_in_sector(hue: float, ranges: list[tuple[float, float]]) -> bool:
    """Check if a hue angle falls within any of the given ranges."""
    return any(lo <= hue < hi for lo, hi in ranges)


def fill_color_gaps(
    colors: list[np.ndarray],
    min_colors: int = 8,
) -> list[np.ndarray]:
    """Ensure all hue sectors have at least one color.

    If a sector is missing, synthesize a color at the sector's center hue
    using the median lightness and chroma from existing colors.
    """
    result = list(colors)

    # Compute median L and C from extracted colors
    lightnesses = [float(c[0]) for c in colors]
    chromas = [oklab_chroma(c) for c in colors]
    median_L = float(np.median(lightnesses))
    median_C = float(np.median(chromas))

    for sector_name, ranges in HUE_SECTORS.items():
        has_color = any(_hue_in_sector(oklab_hue(c), ranges) for c in result)
        if not has_color:
            center_hue = HUE_CENTERS[sector_name]
            synthesized = oklab_from_lch(median_L, median_C, center_hue)
            result.append(synthesized)

    return result
