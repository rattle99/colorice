"""Template variable resolver.

Builds a flat dict[str, str] from a ColorScheme for template substitution.
Supports pywal-style base variables, format modifiers, Oklab color
manipulation filters, the alpha_N modifier, and the user's own [variables].
"""

import re
from collections.abc import Mapping

from colorice.oklab import (
    gamut_clamp,
    hex_to_oklab,
    hex_to_rgb255,
    oklab_chroma,
    oklab_from_lch,
    oklab_hue,
    oklab_lightness,
    oklab_to_hex,
)
from colorice.scheme import ColorScheme
from colorice.templates.names import COLOR_NAMES

_STEP = r"\.(?:lighten|darken|saturate|desaturate|away|toward)_\d+"

# Regex to find manipulation requests: a chain of steps, then alpha_N with an
# optional .strip, or one format modifier; alpha_N may also follow the name.
# {color0.lighten_20}, {color0.lighten_20.saturate_10.strip}, {color0.alpha_80}
# {color4.lighten_10.alpha_50.strip}
_MANIPULATION_RE = re.compile(
    r"\{("
    r"(?:color\d+|background|foreground|cursor)"
    rf"(?:(?:{_STEP})*\.alpha_\d+(?:\.strip)?"
    rf"|(?:{_STEP})+(?:\.(?:strip|rgb|rgba|red|green|blue))?)"
    r")\}"
)

_MANIPULATIONS = {"lighten", "darken", "saturate", "desaturate", "away", "toward"}


def _format_modifiers(name: str, hex_color: str) -> dict[str, str]:
    """Generate format modifier variants for a color variable."""
    r, g, b = hex_to_rgb255(hex_color)

    return {
        f"{name}.strip": hex_color.lstrip("#"),
        f"{name}.red": str(r),
        f"{name}.green": str(g),
        f"{name}.blue": str(b),
        f"{name}.rgb": f"rgb({r},{g},{b})",
        f"{name}.rgba": f"rgba({r},{g},{b},1.0)",
    }


def _alpha_modifiers(name: str, hex_color: str, percent: int) -> dict[str, str]:
    """hex_color at percent opacity, as name ('#rrggbbaa') and name.strip."""
    # Integer rounding, half up, so 50 gives 80 whatever the platform.
    value = f"{hex_color}{(percent * 255 + 50) // 100:02x}"
    return {name: value, f"{name}.strip": value.lstrip("#")}


def _compute_manipulation(hex_color: str, op: str, amount: int) -> str:
    """Apply a color manipulation in Oklab space.

    Args:
        hex_color: Source color as '#rrggbb'.
        op: One of 'lighten', 'darken', 'saturate', 'desaturate'.
        amount: Integer 0-100, treated as fraction of [0,1] range.

    Returns:
        Manipulated color as '#rrggbb', gamut clamped.
    """
    lab = hex_to_oklab(hex_color)
    L = oklab_lightness(lab)
    C = oklab_chroma(lab)
    h = oklab_hue(lab)
    frac = amount / 100.0

    if op == "lighten":
        L = min(1.0, L + frac)
    elif op == "darken":
        L = max(0.0, L - frac)
    elif op == "saturate":
        C = C + frac
    elif op == "desaturate":
        C = max(0.0, C - frac)

    return oklab_to_hex(gamut_clamp(oklab_from_lch(L, C, h)))


def _base_variables(scheme: ColorScheme) -> dict[str, str]:
    """Build base variables: color0-15, special names, wallpaper, mode, alpha."""
    variables: dict[str, str] = {}

    for i, color in enumerate(scheme.colors):
        variables[f"color{i}"] = color

    variables["background"] = scheme.background
    variables["foreground"] = scheme.foreground
    variables["cursor"] = scheme.cursor
    variables["wallpaper"] = scheme.wallpaper
    variables["mode"] = scheme.mode
    variables["alpha"] = "100"

    return variables


def build_variables(
    scheme: ColorScheme,
    template_content: str,
    user_variables: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Build the complete variable dictionary for template substitution.

    Args:
        scheme: The color scheme to resolve variables from.
        template_content: Raw template text, scanned for manipulation
            requests so only needed derivations are computed.
        user_variables: The [variables] values, which take no modifiers.

    Returns:
        Flat dict mapping variable names to string values.

    Raises:
        ValueError: A colour is not '#rrggbb', or an alpha_N asks for more
            than 100 percent.
    """
    variables = _base_variables(scheme)

    # Add format modifiers for all color names
    for name in COLOR_NAMES:
        if name in variables:
            variables.update(_format_modifiers(name, variables[name]))

    # away_N moves the lightness away from the background's, toward_N towards it.
    light = scheme.mode == "light"
    by_mode = {
        "away": "darken" if light else "lighten",
        "toward": "lighten" if light else "darken",
    }

    # Scan template for manipulation requests and compute them lazily
    for match in _MANIPULATION_RE.finditer(template_content):
        full_key = match.group(1)
        if full_key in variables:
            continue  # already computed

        base_name, *parts = full_key.split(".")
        base_hex = variables.get(base_name)
        if base_hex is None or not base_hex.startswith("#"):
            continue

        # The regex puts the manipulations first, then the modifiers.
        manip_parts = [p for p in parts if p.partition("_")[0] in _MANIPULATIONS]
        modifiers = parts[len(manip_parts) :]

        # Apply manipulations left to right
        current_hex = base_hex
        for manip in manip_parts:
            op, _, amount_str = manip.partition("_")
            op = by_mode.get(op, op)
            current_hex = _compute_manipulation(current_hex, op, int(amount_str))

        # Store the full manipulation chain result
        manip_key = ".".join([base_name, *manip_parts])
        if manip_key not in variables:
            variables[manip_key] = current_hex

        if modifiers and modifiers[0].startswith("alpha_"):
            percent = int(modifiers[0].removeprefix("alpha_"))
            if percent > 100:
                raise ValueError(
                    f"{{{full_key}}} asks for more than 100 percent opacity"
                )
            alpha_key = f"{manip_key}.{modifiers[0]}"
            variables.update(_alpha_modifiers(alpha_key, current_hex, percent))
        elif modifiers:
            variables.update(_format_modifiers(manip_key, current_hex))

    # Merged after the scan so a user variable never takes a modifier, and
    # with colorice's own values last so they win a clash.
    return {**(user_variables or {}), **variables}
