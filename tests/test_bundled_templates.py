"""Tests for the bundled templates and the bundled config.

Every template renders all of its placeholders. The Hyprland and Waybar colour
files bind each scheme name to its own colour, in a form the program reads. The
colours-only dunst, cava and picom files set nothing but colours, quoted the way
each program needs. A wallpaper path that holds */ cannot end a comment early in
the rofi and waybar files. The editor themes follow the scheme's mode. The bundled
config names only templates that exist, none of its entries is active, its hooks
are the ten reload hooks, in order, and README.md shows each of their lines as
written.
"""

import importlib.resources
import itertools
import operator
import re
import tomllib
from dataclasses import replace
from pathlib import Path

import pytest

from colorice.contrast import contrast_ratio
from colorice.oklab import hex_to_oklab, oklab_lightness
from colorice.scheme import MODES, ColorScheme
from colorice.templates.manifest import packaged_templates
from colorice.templates.pywal_compat import render

_TEMPLATE_NAMES = sorted(packaged_templates())
_CONFIG = importlib.resources.files("colorice.data").joinpath("config.toml")
# The repository's README, which the sdist also ships beside tests/.
_README = Path(__file__).resolve().parent.parent / "README.md"

# Only names the engine knows count: rendered Lua, CSS and KDL keep plain braces.
# Anything may follow the name, so a mistyped modifier is caught as well.
_KNOWN_PLACEHOLDER_RE = re.compile(
    r"\{(?:color\d+|background|foreground|cursor|wallpaper|mode|alpha)[\w.]*\}"
)

# Matches commented entries too, since every bundled [[templates]] block is commented out.
_CONFIG_INPUT_RE = re.compile(
    r'^[ \t]*#?[ \t]*input[ \t]*=[ \t]*"([^"]+)"', re.MULTILINE
)


def _render_bundled(scheme: ColorScheme, name: str) -> str:
    """Render the bundled template called name with scheme."""
    return render(scheme, packaged_templates()[name].read_text(encoding="utf-8"))


def _leftover_placeholders(text: str) -> list[str]:
    """Return the placeholders on a known base name that rendering left in text."""
    return _KNOWN_PLACEHOLDER_RE.findall(text)


@pytest.mark.parametrize("name", _TEMPLATE_NAMES)
def test_bundled_template_renders_every_placeholder(sample_scheme, name):
    leftovers = _leftover_placeholders(_render_bundled(sample_scheme, name))
    assert not leftovers, f"{name} leaves placeholders unrendered: {leftovers}"


# value_format wraps the rrggbb digits. Hyprland files use rgba because hyprlang
# starts a comment at any #, so a #rrggbb value reads as empty. The waybar
# pattern also matches a malformed @define-color line, as an empty pair.
@pytest.mark.parametrize(
    ("name", "entry_re", "value_format"),
    [
        ("hyprland-colors.conf", r"^\$(\w+) *= *(.*)$", "rgba({}ff)"),
        ("hyprland-colors.lua", r"^ *(\w+) *= *(.*?),?$", '"rgba({}ff)"'),
        ("waybar-colors.css", r"^@define-color(?: (\w+) (.*);$)?", "#{}"),
    ],
    ids=["hyprland-colors.conf", "hyprland-colors.lua", "waybar-colors.css"],
)
def test_color_file_binds_each_name_to_its_color(
    sample_scheme, name, entry_re, value_format
):
    colors = sample_scheme.special | sample_scheme.to_json()["colors"]
    expected = sorted(
        (key, value_format.format(color.removeprefix("#")))
        for key, color in colors.items()
    )
    text = _render_bundled(sample_scheme, name)
    assert sorted(re.findall(entry_re, text, re.MULTILINE)) == expected


_DOUBLE_QUOTED_COLOR = r'"#[0-9a-f]{6}"'
_SINGLE_QUOTED_COLOR = r"'#[0-9a-f]{6}'"
_CAVA_COLOR_KEYS = ("background", "foreground") + tuple(
    f"gradient_color_{i}" for i in range(1, 9)
)


# allowed maps each key the file may set to a pattern for its value. A colour is
# quoted because # starts a comment in dunst and picom; cava wants single quotes.
@pytest.mark.parametrize(
    ("name", "allowed"),
    [
        (
            "dunst-colors.conf",
            dict.fromkeys(
                ("frame_color", "background", "foreground"), _DOUBLE_QUOTED_COLOR
            ),
        ),
        (
            "cava-theme",
            dict.fromkeys(_CAVA_COLOR_KEYS, _SINGLE_QUOTED_COLOR) | {"gradient": "1"},
        ),
        ("picom-colors.conf", {"shadow-color": _DOUBLE_QUOTED_COLOR + ";"}),
    ],
    ids=["dunst-colors.conf", "cava-theme", "picom-colors.conf"],
)
def test_colors_only_file_sets_only_colors(sample_scheme, name, allowed):
    lines = _render_bundled(sample_scheme, name).splitlines()
    settings = [
        line.partition("=")
        for line in map(str.strip, lines)
        if line and not line.startswith(("#", "["))
    ]
    assert settings
    for key, _, value in settings:
        key, value = key.strip(), value.strip()
        assert key in allowed, f"{name} sets {key!r}"
        assert re.fullmatch(allowed[key], value), f"{name}: {key} = {value}"


def test_hyprland_lua_returns_one_table(sample_scheme):
    text = _render_bundled(sample_scheme, "hyprland-colors.lua")
    assert len(re.findall(r"^return \{", text, re.MULTILINE)) == 1
    assert text.count("{") == text.count("}")


# A folder name may hold */, which ends a block comment early. comment_re finds
# comments the way the format's parser does: the first opener wins, and a block
# comment ends at the first */. CSS has no line comment, so only the rofi file
# can name the wallpaper.
@pytest.mark.parametrize(
    ("name", "comment_re", "names_wallpaper"),
    [
        ("rofi-colors.rasi", r"//[^\n]*|/\*.*?\*/", True),
        ("waybar-colors.css", r"/\*.*?\*/", False),
    ],
    ids=["rofi-colors.rasi", "waybar-colors.css"],
)
def test_wallpaper_path_cannot_end_a_comment(
    sample_scheme, name, comment_re, names_wallpaper
):
    starred = replace(sample_scheme, wallpaper="/walls/pics*/a.png")
    renders = [_render_bundled(scheme, name) for scheme in (sample_scheme, starred)]
    plain, tricky = (re.sub(comment_re, "", text, flags=re.DOTALL) for text in renders)
    assert plain == tricky
    assert (starred.wallpaper in renders[1]) is names_wallpaper


# Waybar is GTK 3, whose CSS has @define-color but no custom properties or :root.
def test_waybar_colors_have_no_custom_properties(sample_scheme):
    text = _render_bundled(sample_scheme, "waybar-colors.css")
    assert not re.search(r"^\s*--", text, re.MULTILINE)
    assert ":root" not in text


@pytest.fixture(params=MODES)
def mode_scheme(request, sample_scheme) -> ColorScheme:
    """sample_scheme, then a light scheme: its colours reversed, so on white."""
    if request.param == "dark":
        return sample_scheme
    return replace(sample_scheme, mode="light", colors=sample_scheme.colors[::-1])


# Vim resets its groups for the current 'background' at "highlight clear", so the
# option comes first.
@pytest.mark.parametrize(
    ("name", "lines"),
    [
        ("neovim-colors.lua", '\nvim.opt.background = "{}"\n'),
        ("vim-colors.vim", "\nset background={}\nhighlight clear\n"),
    ],
    ids=["neovim-colors.lua", "vim-colors.vim"],
)
def test_editor_theme_names_the_mode(mode_scheme, name, lines):
    assert lines.format(mode_scheme.mode) in _render_bundled(mode_scheme, name)


def _shade(text: str, name: str) -> str:
    """The colour that a rendered editor theme gives to name, as in "let s:sel"."""
    [color] = re.findall(rf'^{name} *= "(.*)"$', text, re.MULTILINE)
    return color


# The selection, and the middle of the airline bar.
@pytest.mark.parametrize(
    ("name", "shade"),
    [
        ("neovim-colors.lua", "local sel"),
        ("vim-colors.vim", "let s:sel"),
        ("airline-theme.vim", "let s:line_bg"),
    ],
    ids=["neovim-colors.lua", "vim-colors.vim", "airline-theme.vim"],
)
def test_editor_shade_stands_out_from_the_background(mode_scheme, name, shade):
    color = _shade(_render_bundled(mode_scheme, name), shade)
    shade_l, background_l = (
        oklab_lightness(hex_to_oklab(c)) for c in (color, mode_scheme.background)
    )
    assert abs(shade_l - background_l) >= 0.07


# Faint text and the airline's middle sections have less contrast with the
# background than color8, the brighter magenta has more than color5.
@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize(
    ("name", "shade", "compare", "slot"),
    [
        ("neovim-colors.lua", "local comment", operator.lt, 8),
        ("neovim-colors.lua", "local delim", operator.lt, 8),
        ("neovim-colors.lua", "local linenr", operator.lt, 8),
        ("neovim-colors.lua", "local br_mag2", operator.gt, 5),
        ("vim-colors.vim", "let s:comment", operator.lt, 8),
        ("vim-colors.vim", "let s:delim", operator.lt, 8),
        ("vim-colors.vim", "let s:linenr", operator.lt, 8),
        ("vim-colors.vim", "let s:br_mag2", operator.gt, 5),
        ("airline-theme.vim", "let s:mid_bg", operator.lt, 8),
        ("airline-theme.vim", "let s:mid_fg", operator.lt, 8),
    ],
)
def test_editor_shade_contrast_in_both_modes(
    golden, sample_scheme, mode, name, shade, compare, slot
):
    palette = golden["palettes"]["blocks", "vibrant", mode, "strength 0"]
    scheme = replace(sample_scheme, colors=palette, mode=mode)
    color = _shade(_render_bundled(scheme, name), shade)
    got, base = (contrast_ratio(c, scheme.background) for c in (color, palette[slot]))
    assert compare(got, base), f"{shade} is {color}: {got:.2f} against {base:.2f}"


def _starter_config() -> dict:
    """The bundled config.toml, parsed."""
    return tomllib.loads(_CONFIG.read_text(encoding="utf-8"))


def _hooks_table_lines(text: str) -> list[str]:
    """The active lines of the [hooks] table in TOML text, as written."""
    lines = text.splitlines()
    table = itertools.takewhile(
        lambda line: not line.lstrip().startswith("["),
        lines[lines.index("[hooks]") + 1 :],
    )
    return [
        line for line in table if line.strip() and not line.lstrip().startswith("#")
    ]


def test_config_inputs_exist_in_templates():
    inputs = _CONFIG_INPUT_RE.findall(_CONFIG.read_text(encoding="utf-8"))
    assert inputs
    missing = sorted(set(inputs) - set(_TEMPLATE_NAMES))
    assert not missing, f"config.toml names missing templates: {missing}"


# --apply needs no entry, so the starter config only shows commented examples.
def test_config_has_no_active_entry():
    assert "templates" not in _starter_config(), "config.toml has an active entry"


def test_config_hooks_are_the_ten_reload_hooks():
    assert list(_starter_config()["hooks"]) == [
        "kitty",
        "hyprland",
        "i3",
        "sway",
        "waybar",
        "polybar",
        "picom",
        "dunst",
        "mako",
        "cava",
    ]
    # pkill -q reads the next word as a value to send, so it stops nothing.
    assert "pkill -q" not in _CONFIG.read_text(encoding="utf-8")


# The README shows the starter hooks for people whose config.toml predates them.
def test_readme_shows_every_starter_hook():
    if not _README.is_file():
        pytest.skip(f"no README.md at {_README} in this layout")
    lines = _hooks_table_lines(_CONFIG.read_text(encoding="utf-8"))
    # One line per hook, so every hook takes part in the comparison.
    assert len(lines) == len(_starter_config()["hooks"])
    readme = set(_README.read_text(encoding="utf-8").splitlines())
    missing = [line for line in lines if line not in readme]
    assert not missing, f"README.md lacks these starter hook lines: {missing}"


def test_leftover_detector():
    found = _leftover_placeholders("x {color16} {background.nope} {color0.} y")
    assert found == ["{color16}", "{background.nope}", "{color0.}"]
    assert _leftover_placeholders("a { b } {unknown_name}") == []
