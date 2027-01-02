"""The 16 terminal colors of a palette, from colors in Oklab.

The background comes first, then the six color slots (colorice.slots), then every
other color, each at a lightness where it can be told from those before it. A
pinned color takes the place of the one that would be made.
"""

from collections.abc import Collection, Mapping

import numpy as np

from colorice.contrast import (
    contrast_limit,
    contrast_ratio,
    enforce_contrast,
    enforce_in_gamut,
)
from colorice.oklab import (
    Lch,
    gamut_clamp,
    hex_to_oklab,
    hex_to_rgb255,
    oklab_chroma,
    oklab_from_lch,
    oklab_hue,
    oklab_to_hex,
)
from colorice.slots import FREE_DISTANCE, finish_slots, match_slots, turn_hues
from colorice.templates.names import BACKGROUND_SLOT, TEXT_SLOT

# A brighter image gets a lighter dark background: as the image's mean lightness
# goes over the first range, the background's goes over the second in a straight
# line, and stays at the nearer end outside it.
_IMAGE_LIGHTNESS = (0.20, 0.80)
_DARK_BG_LIGHTNESS = (0.15, 0.28)
# With more chroma a dark background reads as maroon or navy, not as a tint.
_DARK_BG_MAX_CHROMA = 0.03
# A color with less chroma looks gray, and its hue is an accident.
_NEAR_GRAY_CHROMA = 0.02

# WCAG AA for normal text. The color slots are not held to more, because the extra
# lightness would wash their color out.
_AA_CONTRAST = 4.5
# How far a contrast may be under its target before a warning names the color. A
# warning shows one decimal, so a smaller lack could print as the target itself.
_CONTRAST_TOLERANCE = 0.1
# How much more contrast than their target the color slots need to have on offer. With
# less, there is no room to give the six different lightnesses, and they come out alike.
_SLOT_CONTRAST_ROOM = 0.5

# The slots of the six colors and of the bright text.
_COLORS, _BRIGHT_TEXT = range(1, 7), 15
# With this many of the six gray, most of the palette is.
_MOSTLY_GRAY_SLOTS = 4

# A lightness is free when it puts the color FREE_DISTANCE from every color placed
# before it. The free one nearest the usual place is searched for in small steps.
_SEARCH_STEP = 0.01
# Keeps the last digit from deciding when a distance or a step fits exactly.
_EPSILON = 1e-6

# Lightness steps are away from the background. An end is the lightness farthest
# from the background that a color can have, by light theme or not.
_TEXT_END = {False: 0.90, True: 0.12}  # leaves room for color15
# When the text has no free place it is tried with less of its chroma.
_TEXT_CHROMA_SHARES = (1.0, 0.5, 0.0)
_BRIGHT_TEXT_STEP = 0.07
_BRIGHT_TEXT_END = {False: 0.98, True: 0.03}
_BRIGHT_STEP = 0.10
_BRIGHT_END = {False: 0.94, True: 0.10}
_BRIGHT_CHROMA = 1.1
# color15 and the bright colors are at least this far beyond the color they brighten.
_MIN_STEP = 0.04
_COLOR8_RANGE = 0.10


def snap_near_grays(colors: list[np.ndarray]) -> list[np.ndarray]:
    """The colors, each nearly gray one replaced by the exact gray of its lightness.

    Without this a mood gives a black-and-white image a tint, because it
    multiplies the chroma and turns the hue.
    """
    return [
        np.array([c[0], 0.0, 0.0]) if oklab_chroma(c) < _NEAR_GRAY_CHROMA else c
        for c in colors
    ]


def _pick_background(
    colors: list[np.ndarray], light: bool, *, mean_lightness: float
) -> np.ndarray:
    """Pick background color: hue of the darkest (or lightest for light themes).

    An exactly gray one gives an exactly gray background.
    """
    if light:
        # Floor at 0.93 (the wallpaper's lightest is at least this bright);
        # cap at 0.97 so bg isn't pure white — leaves room for bright_fg above it.
        bg = max(colors, key=lambda c: float(c[0]))
        L = min(max(float(bg[0]), 0.93), 0.97)
    else:
        bg = min(colors, key=lambda c: float(c[0]))
        L = float(np.interp(mean_lightness, _IMAGE_LIGHTNESS, _DARK_BG_LIGHTNESS))

    C = oklab_chroma(bg)
    if C > 0:
        C = max(C * 0.7, 0.015)  # gentle reduction with chroma floor for visible tint
    if not light:
        C = min(C, _DARK_BG_MAX_CHROMA)
    h = oklab_hue(bg)
    return gamut_clamp(oklab_from_lch(L, C, h))


class _Placer:
    """Adds colors to a palette, each where it can be told from those before it."""

    def __init__(self, background: np.ndarray, slots: list[np.ndarray]) -> None:
        self._background = background
        self._placed = [background, *slots]

    def place(
        self, *choices: Lch, between: tuple[float, float], min_contrast: float
    ) -> np.ndarray:
        """Add the first choice that has a free lightness between the two given.

        Of the free ones it gets the nearest to its own. When no choice has one,
        the first is added at its own lightness, or the nearest with the contrast.
        """
        places = (self._free_color(c, between, min_contrast) for c in choices)
        color = next((place for place in places if place is not None), None)
        if color is None:
            usual = _clipped(choices[0], between).in_gamut()
            color = enforce_in_gamut(usual, self._background, min_contrast)
        return self.add(color)

    def add(self, color: np.ndarray) -> np.ndarray:
        """Add the color as it is."""
        self._placed.append(color)
        return color

    def _free_color(
        self, wanted: Lch, between: tuple[float, float], min_contrast: float
    ) -> np.ndarray | None:
        background = oklab_to_hex(self._background)
        start = _clipped(wanted, between).lightness
        down, up = (
            int(abs(end - start) / _SEARCH_STEP + _EPSILON) for end in sorted(between)
        )
        for step in sorted(range(-down, up + 1), key=abs):
            color = wanted._replace(lightness=start + step * _SEARCH_STEP).in_gamut()
            if contrast_ratio(oklab_to_hex(color), background) >= min_contrast and all(
                np.linalg.norm(color - other) >= FREE_DISTANCE - _EPSILON
                for other in self._placed
            ):
                return color
        return None


def _clipped(color: Lch, between: tuple[float, float]) -> Lch:
    """The color with its lightness moved to the nearer end when outside the two."""
    return color._replace(
        lightness=min(max(color.lightness, min(between)), max(between))
    )


def _place_others(
    text_source: Lch,
    slots: list[np.ndarray],
    background: np.ndarray,
    *,
    pinned_text: np.ndarray | None,
    min_contrast: float,
    slot_contrast: float,
    light: bool,
) -> tuple[np.ndarray, np.ndarray, list[np.ndarray], np.ndarray]:
    """The text color, color8, the six bright colors and color15."""
    away = -1.0 if light else 1.0
    placer = _Placer(background, slots)

    if pinned_text is not None:
        text = placer.add(pinned_text)
    else:
        text = placer.place(
            *(
                text_source._replace(chroma=text_source.chroma * share)
                for share in _TEXT_CHROMA_SHARES
            ),
            between=(
                contrast_limit(text_source, background, min_contrast),
                _TEXT_END[light],
            ),
            min_contrast=min_contrast,
        )

    def place_beyond(
        color: Lch, usual_step: float, end: float, chroma_factor: float = 1.0
    ) -> np.ndarray:
        """Place a variant of the color that is further from the background."""
        return placer.place(
            Lch(
                color.lightness + away * usual_step,
                color.chroma * chroma_factor,
                color.hue,
            ),
            between=(color.lightness + away * _MIN_STEP, end),
            min_contrast=slot_contrast,
        )

    bright_text = place_beyond(Lch.of(text), _BRIGHT_TEXT_STEP, _BRIGHT_TEXT_END[light])
    brights = {}
    # The slot farthest from the background has the least room beyond it.
    for i in sorted(range(len(slots)), key=lambda i: -away * float(slots[i][0])):
        brights[i] = place_beyond(
            Lch.of(slots[i]), _BRIGHT_STEP, _BRIGHT_END[light], _BRIGHT_CHROMA
        )

    tint = Lch.of(background)
    limit = contrast_limit(tint, background, _AA_CONTRAST)
    color8 = placer.place(
        tint,
        between=(limit, limit + away * _COLOR8_RANGE),
        min_contrast=_AA_CONTRAST,
    )
    return text, color8, [brights[i] for i in range(len(slots))], bright_text


ANSI_SLOT_NAMES = [
    "color0 (black/bg)",
    "color1 (red)",
    "color2 (green)",
    "color3 (yellow)",
    "color4 (blue)",
    "color5 (magenta)",
    "color6 (cyan)",
    "color7 (white/fg)",
    "color8 (bright black)",
    "color9 (bright red)",
    "color10 (bright green)",
    "color11 (bright yellow)",
    "color12 (bright blue)",
    "color13 (bright magenta)",
    "color14 (bright cyan)",
    "color15 (bright white)",
]


def _gray_flags(hex_colors: list[str], pinned: Collection[int]) -> list[bool]:
    """For each of color1 to color6, whether it has equal red, green and blue.

    A pinned one says nothing about the wallpaper, so it is left out.
    """
    return [
        len(set(hex_to_rgb255(hex_colors[slot]))) == 1
        for slot in _COLORS
        if slot not in pinned
    ]


def is_gray_palette(hex_colors: list[str], pinned: Collection[int] = ()) -> bool:
    """Whether every unpinned one of color1 to color6 is gray.

    With all six pinned the answer is no.
    """
    flags = _gray_flags(hex_colors, pinned)
    return bool(flags) and all(flags)


def is_mostly_gray_palette(hex_colors: list[str], pinned: Collection[int] = ()) -> bool:
    """Whether most, but not all, of the unpinned ones of color1 to color6 are gray."""
    flags = _gray_flags(hex_colors, pinned)
    return _MOSTLY_GRAY_SLOTS <= sum(flags) < len(flags)


def validate_palette(
    hex_colors: list[str], min_distance: float = 0.04, *, pinned: Collection[int] = ()
) -> list[str]:
    """Check pairwise Oklab distance between all 16 colors.

    Returns a list of warning strings for pairs that are too similar. A pinned text
    may leave no room beyond it for color15, so that pair is then left out.
    """
    labs = [hex_to_oklab(c) for c in hex_colors]
    warnings = []

    for i in range(len(labs)):
        for j in range(i + 1, len(labs)):
            if (i, j) == (TEXT_SLOT, _BRIGHT_TEXT) and TEXT_SLOT in pinned:
                continue
            dist = float(np.linalg.norm(labs[i] - labs[j]))
            if dist < min_distance:
                warnings.append(
                    f"  Warning: {ANSI_SLOT_NAMES[i]} and {ANSI_SLOT_NAMES[j]} "
                    f"are very similar (distance {dist:.3f})"
                )

    return warnings


def background_warning(pinned: Mapping[int, str], *, min_contrast: float) -> str | None:
    """A warning when a pinned background leaves too little contrast for a palette.

    pinned are the colors the user chose, by slot. A text among them needs nothing
    from the background; one that colorice makes needs min_contrast.
    """
    background = pinned.get(BACKGROUND_SLOT)
    if background is None:
        return None
    best = max(contrast_ratio(c, background) for c in ("#ffffff", "#000000"))
    needed = min(min_contrast, _AA_CONTRAST) + _SLOT_CONTRAST_ROOM
    if TEXT_SLOT not in pinned:
        needed = max(needed, min_contrast - _CONTRAST_TOLERANCE)
    if best >= needed:
        return None
    return (
        f"  Warning: the pinned background {background} is neither dark nor light: "
        f"no color has more than {best:.1f}:1 contrast with it. A darker or a "
        "lighter background gives colors that are easier to tell apart."
    )


def pin_warnings(
    hex_colors: list[str], pinned: Collection[int], *, min_contrast: float
) -> list[str]:
    """A warning for each pinned color that is hard to read on the background.

    hex_colors are the final 16 and pinned the slots of those the user chose. The
    background itself is the subject of background_warning.
    """
    warnings = []
    for slot in sorted(set(pinned) - {BACKGROUND_SLOT}):
        target = min_contrast if slot == TEXT_SLOT else min(min_contrast, _AA_CONTRAST)
        contrast = contrast_ratio(hex_colors[slot], hex_colors[BACKGROUND_SLOT])
        if contrast < target - _CONTRAST_TOLERANCE:
            warnings.append(
                f"  Warning: {ANSI_SLOT_NAMES[slot]} is pinned to {hex_colors[slot]}: "
                f"contrast {contrast:.1f}:1 with the background "
                f"(target {target:.1f}:1)"
            )
    return warnings


def assign_ansi_roles(
    colors: list[np.ndarray],
    *,
    mean_lightness: float,
    gray_share: float = 0.0,
    min_contrast: float = 7.0,
    light: bool = False,
    strength: float = 0.0,
    pinned: Mapping[int, str] | None = None,
) -> list[str]:
    """Assign 16 ANSI colors from extracted Oklab colors.

    Args:
        mean_lightness: The image's mean Oklab lightness, which sets how dark a
                        dark background is.
        gray_share: The part of the image that gray covers, which decides whether
                    two color slots can take the same color.
        min_contrast: The contrast of the text with the background. The color
                      slots, the bright colors and color15 need it only up to 4.5.
        strength: How far the hue of each color slot goes from the wallpaper's (0)
                  to the ANSI one (1), where red looks red.
        pinned: Slot numbers and the '#rrggbb' colors they must have. The other
                colors are made for a pinned background or text; any other pinned
                color only takes the place of the one made for its slot.

    Returns list of 16 hex strings (color0 through color15).
    """
    pinned = pinned or {}
    if BACKGROUND_SLOT in pinned:
        background = hex_to_oklab(pinned[BACKGROUND_SLOT])
    else:
        background = _pick_background(colors, light, mean_lightness=mean_lightness)
    slot_contrast = min(min_contrast, _AA_CONTRAST)
    text_source = (min if light else max)(colors, key=lambda c: float(c[0]))
    if TEXT_SLOT in pinned:
        first_text = pinned_text = hex_to_oklab(pinned[TEXT_SLOT])
    else:
        first_text = enforce_contrast(text_source, background, min_contrast)
        pinned_text = None

    matched = match_slots(
        colors, avoid=[background, first_text], light=light, gray_share=gray_share
    )
    slots = finish_slots(
        turn_hues(matched, strength),
        background,
        min_contrast=slot_contrast,
        light=light,
    )
    text, color8, brights, color15 = _place_others(
        Lch.of(text_source),
        slots,
        background,
        pinned_text=pinned_text,
        min_contrast=min_contrast,
        slot_contrast=slot_contrast,
        light=light,
    )
    palette = [background, *slots, text, color8, *brights, color15]
    return [pinned.get(slot, oklab_to_hex(c)) for slot, c in enumerate(palette)]
