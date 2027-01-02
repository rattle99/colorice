"""WCAG contrast ratio calculation and enforcement."""

import numpy as np

from colorice.oklab import (
    Lch,
    gamut_clamp,
    hex_to_srgb,
    oklab_chroma,
    oklab_from_lch,
    oklab_hue,
    oklab_to_hex,
    srgb_to_linear,
)


def relative_luminance(hex_color: str) -> float:
    """WCAG 2.1 relative luminance from sRGB hex.

    L = 0.2126*R + 0.7152*G + 0.0722*B (in linear sRGB).
    """
    linear = srgb_to_linear(hex_to_srgb(hex_color))
    return float(0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2])


def contrast_ratio(hex1: str, hex2: str) -> float:
    """WCAG contrast ratio between two hex colors.

    Returns value in range [1.0, 21.0].
    """
    l1 = relative_luminance(hex1)
    l2 = relative_luminance(hex2)
    lighter = max(l1, l2)
    darker = min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


def is_dark_background(background: str) -> bool:
    """Whether white has at least the contrast with this hex color that black has."""
    white, black = (contrast_ratio(c, background) for c in ("#ffffff", "#000000"))
    return white >= black


def enforce_contrast(
    fg_lab: np.ndarray,
    bg_lab: np.ndarray,
    min_ratio: float = 7.0,
) -> np.ndarray:
    """Adjust fg lightness in Oklab until contrast >= min_ratio against bg.

    Preserves hue and chroma, only adjusts L via binary search.
    """
    bg_hex = oklab_to_hex(bg_lab)
    C = oklab_chroma(fg_lab)
    h = oklab_hue(fg_lab)

    # Search towards the one of white and black that has more contrast with bg:
    # the other may never reach the target.
    dark = is_dark_background(bg_hex)
    if dark:
        # Dark bg: increase fg lightness
        lo, hi = float(fg_lab[0]), 1.0
    else:
        # Light bg: decrease fg lightness
        lo, hi = 0.0, float(fg_lab[0])

    # Check if current color already meets contrast
    current_hex = oklab_to_hex(fg_lab)
    if contrast_ratio(current_hex, bg_hex) >= min_ratio:
        return fg_lab

    # Binary search on L
    best = fg_lab.copy()
    best_found = False
    for _ in range(32):
        mid = (lo + hi) / 2
        candidate = oklab_from_lch(mid, C, h)
        candidate_hex = oklab_to_hex(candidate)

        ratio = contrast_ratio(candidate_hex, bg_hex)
        if ratio >= min_ratio:
            best = candidate
            best_found = True
            if dark:
                hi = mid  # try less lightness (closer to original)
            else:
                lo = mid
        else:
            if dark:
                lo = mid  # need more lightness
            else:
                hi = mid

    # If no color met the target, fall back to max contrast (white or black)
    if not best_found:
        if dark:
            best = oklab_from_lch(1.0, 0.0, 0.0)  # white
        else:
            best = oklab_from_lch(0.0, 0.0, 0.0)  # black

    return best


def enforce_in_gamut(
    fg_lab: np.ndarray, bg_lab: np.ndarray, min_ratio: float
) -> np.ndarray:
    """enforce_contrast for a color that is then put inside the sRGB gamut.

    Less chroma changes the contrast a little, so the two steps are repeated
    until the hex color has it.
    """
    for _ in range(8):
        fg_lab = gamut_clamp(enforce_contrast(fg_lab, bg_lab, min_ratio))
        if contrast_ratio(oklab_to_hex(fg_lab), oklab_to_hex(bg_lab)) >= min_ratio:
            break
    return fg_lab


def contrast_limit(color: Lch, background: np.ndarray, min_contrast: float) -> float:
    """The lightness nearest the background's at which the color has the contrast."""
    start = oklab_from_lch(float(background[0]), color.chroma, color.hue)
    return float(enforce_in_gamut(start, background, min_contrast)[0])
