"""Tests for ColorScheme and JSON serialization.

Purpose: Verify the JSON output has the correct structure and all expected
keys. Without these, a template consuming the JSON could break silently
because a key was renamed or missing.
"""

import dataclasses
import json

import pytest

from colorice.scheme import ColorScheme

_BLACK = {f"color{i}": "#000000" for i in range(16)}
_LINE_FEED = "/walls/a.png\nexec notify-send injected"
_LINE_SEPARATOR = "/walls/a.png\u2028exec notify-send injected"


def test_special_keys(sample_scheme):
    """Special dict should have background, foreground, cursor."""
    special = sample_scheme.special
    assert "background" in special
    assert "foreground" in special
    assert "cursor" in special
    assert special["background"] == "#191724"
    assert special["foreground"] == "#ecf0f1"


def test_json_structure(sample_scheme):
    """JSON output should have all expected keys."""
    data = sample_scheme.to_json()
    assert "wallpaper" in data
    assert "mood" in data
    assert "alpha" in data
    assert "special" in data
    assert "colors" in data
    assert "extended" not in data
    assert len(data["colors"]) == 16


def test_write_creates_file(sample_scheme, tmp_path):
    """Write should create a file that loads back as the same scheme.

    Spaces, quotes and non-ASCII letters, a joined emoji too, are fine in the
    wallpaper path. The mode is kept even when the colors show the other one.
    """
    scheme = dataclasses.replace(
        sample_scheme,
        wallpaper='/walls/caf\u00e9 "night" \U0001f469\u200d\U0001f4bb.png',
        mode="light",
    )
    path = str(tmp_path / "colors.json")
    scheme.write(path)
    assert ColorScheme.load(path) == scheme


@pytest.mark.parametrize(
    ("text", "named"),
    [
        ("{", None),
        ("[]", None),
        (json.dumps({"wallpaper": "/tmp/test.jpg"}), None),
        (json.dumps({"colors": dict(list(_BLACK.items())[:5])}), "color5"),
        (json.dumps({"colors": _BLACK | {"color3": "#12345"}}), None),
        (json.dumps({"colors": _BLACK | {"color3": 123}}), None),
        (json.dumps({"wallpaper": _LINE_FEED, "colors": _BLACK}), repr(_LINE_FEED)),
        (
            json.dumps({"wallpaper": _LINE_SEPARATOR, "colors": _BLACK}),
            repr(_LINE_SEPARATOR),
        ),
    ],
    ids=[
        "not JSON",
        "list",
        "no colors",
        "color5 missing",
        "short hex",
        "number",
        "line feed in wallpaper",
        "line separator in wallpaper",
    ],
)
def test_bad_file_is_a_value_error(tmp_path, text, named):
    path = tmp_path / "colors.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError) as error:
        ColorScheme.load(str(path))
    assert str(path) in str(error.value)
    assert named is None or named in str(error.value)


def test_pywal_file_keeps_only_its_cursor_of_the_special_colors(
    sample_scheme, tmp_path
):
    data = sample_scheme.to_json()
    del data["mood"]
    data["special"] = dict.fromkeys(("background", "foreground", "cursor"), "#ffcc00")
    data["colors"]["color7"] = "#ABCDEF"
    path = tmp_path / "colors.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    scheme = ColorScheme.load(str(path))
    assert scheme.mood == "unknown"
    assert scheme.special == {
        "background": "#191724",
        "foreground": "#ABCDEF",
        "cursor": "#ffcc00",
    }


@pytest.mark.parametrize(
    ("given", "cursor"), [(None, "#000000"), ("#ffcc00", "#ffcc00")]
)
def test_cursor_follows_the_colors_unless_given(sample_scheme, given, cursor):
    scheme = dataclasses.replace(sample_scheme, given_cursor=given)
    assert dataclasses.replace(scheme, colors=["#000000"] * 16).cursor == cursor


@pytest.mark.parametrize(
    "stored", [{}, {"mode": "auto"}, {"mode": ["light"]}], ids=["none", "auto", "list"]
)
@pytest.mark.parametrize(
    ("background", "foreground", "mode"),
    [("#191724", "#ecf0f1", "dark"), ("#ecf0f1", "#191724", "light")],
    ids=["dark", "light"],
)
def test_mode_follows_the_colors_when_not_stored(
    tmp_path, stored, background, foreground, mode
):
    colors = _BLACK | {"color0": background, "color7": foreground}
    path = tmp_path / "colors.json"
    path.write_text(json.dumps({"colors": colors, **stored}), encoding="utf-8")
    assert ColorScheme.load(str(path)).mode == mode
