"""Tests that every bundled template renders and that every input in the bundled config exists."""

import importlib.resources
import re

import pytest

from colorice.scheme import ColorScheme
from colorice.templates.pywal_compat import render

_TEMPLATES = importlib.resources.files("colorice.data.templates")
_TEMPLATE_NAMES = sorted(
    entry.name for entry in _TEMPLATES.iterdir() if entry.is_file()
)

# Only names the engine knows count: rendered Lua, CSS and KDL keep plain braces.
# Anything may follow the name, so a mistyped modifier is caught as well.
_KNOWN_PLACEHOLDER_RE = re.compile(
    r"\{(?:color\d+|background|foreground|cursor|wallpaper|alpha)[\w.]*\}"
)

# Matches commented entries too, since every bundled [[templates]] block is commented out.
_CONFIG_INPUT_RE = re.compile(
    r'^[ \t]*#?[ \t]*input[ \t]*=[ \t]*"([^"]+)"', re.MULTILINE
)

_SCHEME_KEYS = {"background", "foreground", "cursor"} | {f"color{i}" for i in range(16)}
_HYPRLAND_RGBA = r"rgba\([0-9a-fA-F]{8}\)"


def _render_bundled(scheme: ColorScheme, name: str) -> str:
    """Render the bundled template called name with scheme."""
    return render(scheme, _TEMPLATES.joinpath(name).read_text(encoding="utf-8"))


def _leftover_placeholders(text: str) -> list[str]:
    """Return the placeholders on a known base name that rendering left in text."""
    return _KNOWN_PLACEHOLDER_RE.findall(text)


@pytest.mark.parametrize("name", _TEMPLATE_NAMES)
def test_bundled_template_renders_every_placeholder(sample_scheme, name):
    leftovers = _leftover_placeholders(_render_bundled(sample_scheme, name))
    assert not leftovers, f"{name} leaves placeholders unrendered: {leftovers}"


# hyprlang starts a comment at any #, so a #rrggbb value reads as empty; a full
# match on rgba(...) also rules out a # anywhere in the value.
@pytest.mark.parametrize(
    ("name", "entry_re", "value_re", "table_returns"),
    [
        ("hyprland-colors.conf", r"^\$(\w+) *= *(.*)$", _HYPRLAND_RGBA, 0),
        ("hyprland-colors.lua", r"^ *(\w+) *= *(.*?),?$", f'"{_HYPRLAND_RGBA}"', 1),
    ],
)
def test_hyprland_templates_write_rgba_colors(
    sample_scheme, name, entry_re, value_re, table_returns
):
    text = _render_bundled(sample_scheme, name)
    entries = dict(re.findall(entry_re, text, re.MULTILINE))
    assert set(entries) == _SCHEME_KEYS
    bad = {
        key: value
        for key, value in entries.items()
        if not re.fullmatch(value_re, value)
    }
    assert not bad, f"{name} has colors Hyprland cannot read: {bad}"
    assert len(re.findall(r"^return \{", text, re.MULTILINE)) == table_returns
    assert text.count("{") == text.count("}")


# Waybar is GTK 3, whose CSS has @define-color but no custom properties or :root.
def test_waybar_colors_use_gtk_define_color(sample_scheme):
    text = _render_bundled(sample_scheme, "waybar-colors.css")
    names = re.findall(r"^@define-color (\w+) #[0-9a-fA-F]{6};$", text, re.MULTILINE)
    assert sorted(names) == sorted(_SCHEME_KEYS)
    assert len(re.findall(r"^@define-color", text, re.MULTILINE)) == len(names)
    assert not re.search(r"^\s*--", text, re.MULTILINE)
    assert ":root" not in text


def test_config_inputs_exist_in_templates():
    config = importlib.resources.files("colorice.data").joinpath("config.toml")
    inputs = _CONFIG_INPUT_RE.findall(config.read_text(encoding="utf-8"))
    assert inputs
    missing = sorted(set(inputs) - set(_TEMPLATE_NAMES))
    assert not missing, f"config.toml names missing templates: {missing}"


def test_leftover_detector():
    found = _leftover_placeholders("x {color16} {background.nope} {color0.} y")
    assert found == ["{color16}", "{background.nope}", "{color0.}"]
    assert _leftover_placeholders("a { b } {unknown_name}") == []
