"""The six color slots, color1 to color6, built in three steps.

match_slots gives each slot the wallpaper color nearest its hue, turn_hues moves
the slots' hues toward the ANSI ones, and finish_slots makes the six readable on
the background and keeps them apart.
"""

import math
from collections.abc import Callable
from functools import cache, lru_cache
from itertools import combinations
from typing import NamedTuple

import numpy as np

from colorice.contrast import enforce_in_gamut
from colorice.moods import _shortest_hue_shift
from colorice.oklab import (
    gamut_clamp,
    hex_to_oklab,
    oklab_chroma,
    oklab_from_lch,
    oklab_hue,
    oklab_to_hex,
)

# Oklab hue in degrees of each slot: red, green, yellow, blue, magenta, cyan.
ANSI_HUES = (25.0, 145.0, 85.0, 265.0, 315.0, 200.0)
_RED, _GREEN = 0, 1
_SLOTS = range(len(ANSI_HUES))

# A color this close to the background or the text would be hard to tell from it.
_TOO_CLOSE = 0.05
# How far colorice.palette keeps each color it places from those before it.
FREE_DISTANCE = 0.045
# The slots of an image with no color at all are six grays, in the lightness order
# that the six colors have by nature: blue, red, magenta, green, cyan, yellow.
_DARKEST_FIRST = (3, 0, 4, 1, 5, 2)
# The darkest and the lightest of these grays, by light theme or not.
_GRAY_LIGHTNESS = {False: (0.70, 0.87), True: (0.20, 0.50)}
# The chroma they have at full strength.
_QUIET_CHROMA = 0.08
# With less chroma a slot that has a color of the image looks nearly gray.
_MIN_CHROMA = 0.05

# The far end of the slots' lightness band, by light theme or not. The end near
# the background is each slot's own contrast limit.
_BAND_END = {False: 0.87, True: 0.20}
# The Oklab distance to keep between two slots, and between red and green.
_DISTANCE_TO_KEEP = np.full((len(ANSI_HUES), len(ANSI_HUES)), 0.05)
_DISTANCE_TO_KEEP[_RED, _GREEN] = _DISTANCE_TO_KEEP[_GREEN, _RED] = 0.10
np.fill_diagonal(_DISTANCE_TO_KEEP, 0.0)
# The margin covers the rounding to 8-bit colors. One step of a channel moves a very
# dark color the furthest, so there the rounding can take more than the usual margin.
# The larger ones are then tried in turn.
_MARGIN = 0.006
_LARGER_MARGINS = (0.009, 0.012, 0.015)
# When the lightness band has no room for the gaps, every two slots get at least this
# one before all of them are made smaller.
_LEAST_GAP = 0.02
# This much of the margin may stay open: the gamut's edge moves with each spread.
_TOLERANCE = 0.002
# A hue is turned by this many degrees at a time, up to the limit.
_HUE_STEP, _MAX_HUE_TURN = 6.0, 36.0
# When this many turns, or passes over the gaps, are not enough, the last is used.
_MAX_TURNS, _MAX_PASSES = 30, 6
# Values this close are equal, so that the last digits of a number decide nothing.
_DIGITS = 6
# How many colors inside the gamut are remembered. The search for one is slow, and when
# the slots have little room the same few are asked for thousands of times.
_REMEMBERED_COLORS = 1024


class Lch(NamedTuple):
    """Oklab lightness, chroma and hue in degrees; not always inside the sRGB gamut."""

    lightness: float
    chroma: float
    hue: float

    @classmethod
    def of(cls, color: np.ndarray) -> "Lch":
        return cls(float(color[0]), oklab_chroma(color), oklab_hue(color))

    def in_gamut(self) -> np.ndarray:
        return _clamped(*self)


@lru_cache(maxsize=_REMEMBERED_COLORS)
def _clamped(lightness: float, chroma: float, hue: float) -> np.ndarray:
    color = gamut_clamp(oklab_from_lch(lightness, chroma, hue))
    # Every caller gets this same array: a write would change it for all of them.
    color.setflags(write=False)
    return color


class Slots(NamedTuple):
    """The six slots, and whether the image has no color to give them."""

    colors: list[Lch]
    colorless: bool = False


def contrast_limit(color: Lch, background: np.ndarray, min_contrast: float) -> float:
    """The lightness nearest the background's at which the color has the contrast."""
    start = oklab_from_lch(float(background[0]), color.chroma, color.hue)
    return float(enforce_in_gamut(start, background, min_contrast)[0])


def match_slots(
    colors: list[np.ndarray], *, avoid: list[np.ndarray], light: bool
) -> Slots:
    """For each slot, the color nearest its hue that no other slot has taken.

    An exactly gray color has no hue and is never taken; one close to a color of
    avoid is taken only when there is no other. When the colors run out, a slot
    takes the nearest one again. With no color to take, the slots are grays.
    """
    chromatic = [c for c in colors if oklab_chroma(c) > 0]
    candidates = [
        c
        for c in chromatic
        if all(np.linalg.norm(c - other) > _TOO_CLOSE for other in avoid)
    ] or chromatic
    if not candidates:
        return Slots(_gray_slots(light), colorless=True)

    choices = [Lch.of(c) for c in candidates]
    nearest_first = sorted(
        (round(abs(_shortest_hue_shift(choice.hue, ansi_hue)), _DIGITS), slot, index)
        for slot, ansi_hue in enumerate(ANSI_HUES)
        for index, choice in enumerate(choices)
    )
    taken: dict[int, int] = {}
    for _, slot, index in nearest_first:
        if slot not in taken and index not in taken.values():
            taken[slot] = index
    for _, slot, index in nearest_first:
        taken.setdefault(slot, index)
    return Slots([choices[taken[slot]] for slot in _SLOTS])


def _gray_slots(light: bool) -> list[Lch]:
    """Six grays, each with the hue that strength brings out."""
    lightness = np.linspace(*_GRAY_LIGHTNESS[light], len(_DARKEST_FIRST))
    return [
        Lch(float(lightness[_DARKEST_FIRST.index(slot)]), 0.0, ANSI_HUES[slot])
        for slot in _SLOTS
    ]


def turn_hues(slots: Slots, strength: float) -> Slots:
    """The slots with their hues moved to the ANSI ones: not at all at 0, fully at 1.

    Colorless slots have no color of the image to keep, so strength also sets their
    chroma.
    """
    turned = [
        Lch(
            slot.lightness,
            strength * _QUIET_CHROMA
            if slots.colorless
            else max(slot.chroma, _MIN_CHROMA),
            slot.hue + strength * _shortest_hue_shift(slot.hue, ansi_hue),
        )
        for slot, ansi_hue in zip(slots.colors, ANSI_HUES, strict=True)
    ]
    return slots._replace(colors=turned)


def finish_slots(
    slots: Slots, background: np.ndarray, *, min_contrast: float, light: bool
) -> list[np.ndarray]:
    """The six slot colors: in gamut, readable on the background and kept apart.

    Lightness keeps them apart, because on a wallpaper of one hue they are six
    shades of it, and with turned hues they would no longer follow it. Hues are
    turned only when the lightness band has no room.

    Colorless slots keep their hues and their order at every strength, so that
    their colors fade in smoothly.

    The distances hold for the 8-bit colors. When no margin gives them, as with six
    grays, the colors are those of the usual margin.
    """
    away = -1.0 if light else 1.0
    colorless = slots.colorless

    @cache
    def limit_of(slot: Lch) -> float:
        limit = contrast_limit(slot, background, min_contrast)
        if not colorless:
            return limit
        # color8 is the gray at this limit. Lightness gives the part of the free
        # distance to it that the chroma does not give.
        return limit + away * math.sqrt(max(FREE_DISTANCE**2 - slot.chroma**2, 0.0))

    def attempt(margin: float) -> list[np.ndarray]:
        spread = _spread_and_turn(slots, limit_of, light, _needed(margin))
        return [
            enforce_in_gamut(s.in_gamut(), background, min_contrast) for s in spread
        ]

    usual = attempt(_MARGIN)
    if _are_apart(usual):
        return usual
    larger = (attempt(margin) for margin in _LARGER_MARGINS)
    return next((colors for colors in larger if _are_apart(colors)), usual)


def _needed(margin: float) -> np.ndarray:
    """The distance every two slots need before rounding, with the margin for it."""
    needed = _DISTANCE_TO_KEEP + margin
    np.fill_diagonal(needed, 0.0)
    return needed


def _are_apart(colors: list[np.ndarray]) -> bool:
    """Whether every two slots keep their distance as 8-bit colors."""
    rounded = np.array([hex_to_oklab(oklab_to_hex(c)) for c in colors])
    return bool((_distances(rounded) >= _DISTANCE_TO_KEEP).all())


def _spread_and_turn(
    slots: Slots, limit_of: Callable[[Lch], float], light: bool, needed: np.ndarray
) -> list[Lch]:
    """The slots spread along lightness, with hues turned as far as that needs."""
    given, colorless = slots
    turned = given
    spread, shortfall = _spread(turned, limit_of, light, needed, keep_order=colorless)
    for _ in range(_MAX_TURNS):
        if colorless or shortfall.max() <= _TOLERANCE:
            break
        further = _turn_closest_apart(turned, given, shortfall)
        if further == turned:
            break
        turned = further
        spread, shortfall = _spread(
            turned, limit_of, light, needed, keep_order=colorless
        )
    return spread


def _spread(
    slots: list[Lch],
    limit_of: Callable[[Lch], float],
    light: bool,
    needed: np.ndarray,
    *,
    keep_order: bool,
) -> tuple[list[Lch], np.ndarray]:
    """The slots spread along lightness, and what every two still lack in distance."""
    # A height is a lightness that grows away from the background in both modes.
    away = -1.0 if light else 1.0
    highest = away * _BAND_END[light]
    lowest = np.array([away * limit_of(s) for s in slots])
    given = np.array([away * s.lightness for s in slots])
    start = np.clip(given, lowest, highest)
    orders = [np.argsort(given).tolist()] if keep_order else _orders(given, start)
    spread = _at_lightness(slots, away * start)
    gaps = np.zeros_like(needed)
    for _ in range(_MAX_PASSES):
        # The gamut gives a slot another chroma at another lightness, and so other
        # gaps. They only grow, or two passes could undo each other forever.
        gaps = np.maximum(gaps, _height_gaps(spread, needed))
        heights, has_room = _spread_heights(start, orders, gaps, lowest, highest)
        spread = _at_lightness(slots, away * heights)
        shortfall = needed - _distances(_in_gamut(spread))
        if shortfall.max() <= _TOLERANCE or not has_room:
            break
    return spread, shortfall


def _at_lightness(slots: list[Lch], lightness: np.ndarray) -> list[Lch]:
    return [
        slot._replace(lightness=float(value))
        for slot, value in zip(slots, lightness, strict=True)
    ]


def _in_gamut(slots: list[Lch]) -> np.ndarray:
    return np.array([s.in_gamut() for s in slots])


def _distances(colors: np.ndarray) -> np.ndarray:
    """The Oklab distance between every two colors, one color in each row."""
    return np.linalg.norm(colors[:, None] - colors[None], axis=2)


def _height_gaps(slots: list[Lch], needed: np.ndarray) -> np.ndarray:
    """The height difference every two slots need, given their hues and chromas."""
    flat = _distances(_in_gamut(slots)[:, 1:])
    return np.sqrt(np.maximum(needed**2 - flat**2, 0.0))


def _orders(given: np.ndarray, start: np.ndarray) -> list[list[int]]:
    """The orders the slots can have, bottom to top, the one to try first in front."""
    # Slots clipped to the same height keep the order they came with.
    order = np.lexsort((given.round(_DIGITS), start.round(_DIGITS))).tolist()
    # Green needs the widest gap, to red: at another place in the order it can
    # make room without a turned hue.
    others = [slot for slot in order if slot != _GREEN]
    return [order, *([*others[:i], _GREEN, *others[i:]] for i in _SLOTS)]


def _spread_heights(
    start: np.ndarray,
    orders: list[list[int]],
    gaps: np.ndarray,
    lowest: np.ndarray,
    highest: float,
) -> tuple[np.ndarray, bool]:
    """Heights near start with the gaps between them, and whether there was room.

    The other orders are for when the first has no room. With no room in any,
    every gap is made smaller by the same factor.
    """

    def attempt(order: list[int], gaps: np.ndarray) -> tuple[float, float, np.ndarray]:
        factor = _fitting_factor(order, gaps, highest - lowest)
        heights = _stack(start, order, factor * gaps, highest)
        moved = np.abs(heights - start).sum()
        return round(factor, _DIGITS), -round(float(moved), _DIGITS), heights

    def best_attempt(gaps: np.ndarray) -> tuple[float, float, np.ndarray]:
        return max((attempt(o, gaps) for o in orders), key=lambda a: a[:2])

    factor, _, heights = attempt(orders[0], gaps)
    if factor < 1:
        factor, _, heights = best_attempt(gaps)
    if factor < 1:
        # Two slots whose hues are far apart need no gap, but without one both
        # could be pushed to the same end of the band.
        _, _, heights = best_attempt(np.maximum(gaps, _LEAST_GAP))
    return np.maximum(heights, lowest), factor == 1


def _fitting_factor(order: list[int], gaps: np.ndarray, room: np.ndarray) -> float:
    """The largest factor, up to 1, with which the gaps fit in each slot's room.

    A slot whose limit is at the end of the band or beyond has no room at any
    factor. It ends at its limit, above the others, so it does not count.
    """
    needed = -_stack(np.zeros(len(order)), order, gaps, 0.0)
    tight = (room > 0) & (needed > room)
    return float((room[tight] / needed[tight]).min(initial=1.0))


def _stack(
    start: np.ndarray, order: list[int], gaps: np.ndarray, highest: float
) -> np.ndarray:
    """Heights in the given order, bottom to top: pushed up from start until every
    gap is there, then down until all are at highest or below."""
    heights = start.copy()
    for i, slot in enumerate(order):
        below = order[:i]
        heights[slot] = max([heights[slot], *(heights[below] + gaps[slot, below])])
    for i, slot in reversed(list(enumerate(order))):
        above = order[i + 1 :]
        heights[slot] = min(
            [heights[slot], highest, *(heights[above] - gaps[slot, above])]
        )
    return heights


def _turn_closest_apart(
    slots: list[Lch], given: list[Lch], shortfall: np.ndarray
) -> list[Lch]:
    """The slots with the hues of the closest two that can turn one step further apart.

    They stay as they are when no two can.
    """
    closest_first = sorted(
        combinations(_SLOTS, 2), key=lambda pair: -round(shortfall[pair], _DIGITS)
    )
    for i, j in closest_first:
        shift = round(_shortest_hue_shift(slots[i].hue, slots[j].hue), _DIGITS)
        step = _HUE_STEP if shift >= 0 else -_HUE_STEP
        wanted = {i: slots[i].hue - step, j: slots[j].hue + step}
        allowed = {
            slot: hue
            for slot, hue in wanted.items()
            if round(abs(hue - given[slot].hue), _DIGITS) <= _MAX_HUE_TURN
        }
        if allowed:
            return [
                s._replace(hue=allowed.get(slot, s.hue)) for slot, s in enumerate(slots)
            ]
    return slots
