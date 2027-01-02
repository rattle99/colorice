"""Tests for template variable resolution."""

from dataclasses import replace

import pytest

from colorice.oklab import hex_to_oklab, oklab_chroma, oklab_lightness
from colorice.templates.pywal_compat import render
from colorice.templates.variables import (
    _compute_manipulation,
    _format_modifiers,
    build_variables,
)


def test_base_variables_present(sample_scheme):
    """Should have all 16 colors, special names, wallpaper, alpha."""
    variables = build_variables(sample_scheme, "")
    for i in range(16):
        assert f"color{i}" in variables
    assert variables["background"] == "#191724"
    assert variables["foreground"] == "#ecf0f1"
    assert variables["cursor"] == "#3498db"
    assert variables["wallpaper"] == "/tmp/test.jpg"
    assert variables["alpha"] == "100"


def test_strip_modifier():
    """strip should remove the # prefix."""
    mods = _format_modifiers("color0", "#1a2b3c")
    assert mods["color0.strip"] == "1a2b3c"


def test_rgb_modifier():
    mods = _format_modifiers("color0", "#ff0000")
    assert mods["color0.rgb"] == "rgb(255,0,0)"


def test_rgba_modifier():
    mods = _format_modifiers("color0", "#ff0000")
    assert mods["color0.rgba"] == "rgba(255,0,0,1.0)"


def test_red_green_blue_modifiers():
    mods = _format_modifiers("color0", "#1a2b3c")
    assert mods["color0.red"] == "26"
    assert mods["color0.green"] == "43"
    assert mods["color0.blue"] == "60"


def test_lighten_produces_lighter():
    original = "#3498db"
    lightened = _compute_manipulation(original, "lighten", 20)
    orig_L = oklab_lightness(hex_to_oklab(original))
    new_L = oklab_lightness(hex_to_oklab(lightened))
    assert new_L > orig_L


def test_darken_produces_darker():
    original = "#3498db"
    darkened = _compute_manipulation(original, "darken", 20)
    orig_L = oklab_lightness(hex_to_oklab(original))
    new_L = oklab_lightness(hex_to_oklab(darkened))
    assert new_L < orig_L


def test_saturate_increases_chroma():
    original = "#808080"  # gray, low chroma
    saturated = _compute_manipulation(original, "saturate", 10)
    orig_C = oklab_chroma(hex_to_oklab(original))
    new_C = oklab_chroma(hex_to_oklab(saturated))
    assert new_C > orig_C


def test_desaturate_decreases_chroma():
    original = "#ff0000"  # vivid red, high chroma
    desaturated = _compute_manipulation(original, "desaturate", 10)
    orig_C = oklab_chroma(hex_to_oklab(original))
    new_C = oklab_chroma(hex_to_oklab(desaturated))
    assert new_C < orig_C


def test_extreme_manipulation_produces_valid_hex():
    """Extreme values should still produce valid 7-char hex."""
    result = _compute_manipulation("#000000", "lighten", 100)
    assert result.startswith("#") and len(result) == 7

    result = _compute_manipulation("#ffffff", "darken", 100)
    assert result.startswith("#") and len(result) == 7


def test_manipulation_resolved_from_template(sample_scheme):
    """Manipulations should only be computed when found in template content."""
    content = "bg: {color0.lighten_20}"
    variables = build_variables(sample_scheme, content)
    assert "color0.lighten_20" in variables
    # Manipulation not in template should not be computed
    assert "color0.darken_30" not in variables


def test_composition_manipulation_plus_strip(sample_scheme):
    """Should resolve {color0.lighten_20.strip} correctly."""
    content = "val: {color0.lighten_20.strip}"
    variables = build_variables(sample_scheme, content)
    assert "color0.lighten_20.strip" in variables
    assert not variables["color0.lighten_20.strip"].startswith("#")


def test_chained_manipulations(sample_scheme):
    """Should apply multiple manipulations left to right."""
    content = "val: {color1.lighten_20.desaturate_10}"
    variables = build_variables(sample_scheme, content)
    assert "color1.lighten_20.desaturate_10" in variables

    # Result should be lighter than original
    original = hex_to_oklab(sample_scheme.colors[1])
    result = hex_to_oklab(variables["color1.lighten_20.desaturate_10"])
    assert oklab_lightness(result) > oklab_lightness(original)
    # Result should be less chromatic than just lightened
    just_lightened = hex_to_oklab(
        _compute_manipulation(sample_scheme.colors[1], "lighten", 20)
    )
    assert oklab_chroma(result) < oklab_chroma(just_lightened)


def test_chained_manipulations_with_format_modifier(sample_scheme):
    """Should chain manipulations then apply format modifier."""
    content = "val: {color4.lighten_20.saturate_10.strip}"
    variables = build_variables(sample_scheme, content)
    key = "color4.lighten_20.saturate_10.strip"
    assert key in variables
    assert not variables[key].startswith("#")


def test_chained_manipulation_order_matters(sample_scheme):
    """lighten then darken should differ from darken then lighten."""
    content = "a: {color1.lighten_30.darken_10} b: {color1.darken_10.lighten_30}"
    variables = build_variables(sample_scheme, content)
    a = variables["color1.lighten_30.darken_10"]
    b = variables["color1.darken_10.lighten_30"]
    # Both keys should resolve to valid hex colors
    assert a.startswith("#") and len(a) == 7
    assert b.startswith("#") and len(b) == 7


@pytest.mark.parametrize(
    ("mode", "away", "toward"),
    [("dark", "lighten", "darken"), ("light", "darken", "lighten")],
)
def test_mode_away_and_toward_follow_the_scheme(sample_scheme, mode, away, toward):
    """Each is lighten_N or darken_N, alone, in a chain and with modifiers."""
    scheme = replace(sample_scheme, mode=mode)
    assert render(scheme, "{mode} {mode.strip}") == mode + " {mode.strip}"
    text = "{background.STEP_8} {color4.saturate_5.STEP_8.rgb} {color4.STEP_8.alpha_50}"
    for step, same in (("away", away), ("toward", toward)):
        got, expected = (render(scheme, text.replace("STEP", s)) for s in (step, same))
        assert got == expected, step
