"""Tests that every bundled template renders and that every input in the bundled config exists."""

import importlib.resources
import re

import pytest

from colorice.templates.pywal_compat import render

_TEMPLATES = importlib.resources.files("colorice.data.templates")
_TEMPLATE_NAMES = sorted(entry.name for entry in _TEMPLATES.iterdir() if entry.is_file())

# Only names the engine knows count: rendered Lua, CSS and KDL keep plain braces.
# Anything may follow the name, so a mistyped modifier is caught as well.
_KNOWN_PLACEHOLDER_RE = re.compile(
    r"\{(?:color\d+|background|foreground|cursor|wallpaper|alpha)[\w.]*\}"
)

# Matches commented entries too, since every bundled [[templates]] block is commented out.
_CONFIG_INPUT_RE = re.compile(r'^[ \t]*#?[ \t]*input[ \t]*=[ \t]*"([^"]+)"', re.MULTILINE)


def _leftover_placeholders(text: str) -> list[str]:
    """Return the placeholders on a known base name that rendering left in text."""
    return _KNOWN_PLACEHOLDER_RE.findall(text)


@pytest.mark.parametrize("name", _TEMPLATE_NAMES)
def test_bundled_template_renders_every_placeholder(sample_scheme, name):
    text = _TEMPLATES.joinpath(name).read_text(encoding="utf-8")
    leftovers = _leftover_placeholders(render(sample_scheme, text))
    assert not leftovers, f"{name} leaves placeholders unrendered: {leftovers}"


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
