"""Tests for TOML configuration loading."""

import os
import re

import pytest

from colorice.config import ColoriceConfig, Defaults, Overrides, load_config


def test_missing_config_returns_defaults():
    """No config file at the default path should return default config."""
    config = load_config()
    assert isinstance(config, ColoriceConfig)
    assert config.templates == []


@pytest.mark.parametrize(
    ("text", "hint"),
    [
        (None, ""),
        ("this is not valid toml [[[", ""),
        ('[templates]\nname = "kitty"\ninput = "a"\noutput = "b"\n', "double brackets"),
        ("templates = [1]\n", ""),
        ("general = 1\n", ""),
    ],
    ids=[
        "missing",
        "invalid TOML",
        "single-bracket templates",
        "templates item",
        "general",
    ],
)
def test_unusable_explicit_config_raises(tmp_path, text, hint):
    path = tmp_path / "config.toml"
    if text is not None:
        path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match=re.escape(str(path))) as error:
        load_config(str(path))
    assert hint in str(error.value)


def test_load_minimal_config(tmp_path):
    """Config with just one template should load correctly."""
    path = tmp_path / "config.toml"
    path.write_text(
        """
[[templates]]
name = "kitty"
input = "kitty.conf"
output = "~/.config/kitty/colors.conf"
""",
        encoding="utf-8",
    )
    config = load_config(str(path))
    assert len(config.templates) == 1
    assert config.templates[0].name == "kitty"
    assert config.templates[0].input == "kitty.conf"
    assert config.templates[0].hook is None
    assert config.defaults == Defaults()
    assert config.overrides == Overrides()


def test_load_full_config(tmp_path):
    """Config with all fields should load correctly."""
    path = tmp_path / "config.toml"
    path.write_text(
        """
[general]
template_dir = "~/my-templates"

[[templates]]
name = "kitty"
input = "kitty.conf"
output = "~/.config/kitty/colors.conf"
hook = "killall -USR1 kitty"

[[templates]]
name = "rofi"
input = "rofi.rasi"
output = "~/.config/rofi/colors.rasi"

[hooks]
zeta = "echo z"
alpha = ""
mid = "swww img {wallpaper}"

[defaults]
moods = ["warm", "cool"]
min_contrast = 4.5
mode = "auto"
strength = 1

[variables]
font = "Monospace 10"

[overrides]
background = "#000000"
color7 = "#ABCDEF"
cursor = "#ffcc00"
""",
        encoding="utf-8",
    )
    config = load_config(str(path))
    assert len(config.templates) == 2
    assert config.templates[0].hook == "killall -USR1 kitty"
    assert config.templates[1].hook is None
    assert config.template_dir == os.path.expanduser("~/my-templates")
    assert list(config.hooks.items()) == [
        ("zeta", "echo z"),
        ("alpha", ""),
        ("mid", "swww img {wallpaper}"),
    ]
    assert config.defaults == Defaults(
        moods=("warm", "cool"), min_contrast=4.5, mode="auto", strength=1.0
    )
    assert config.variables == {"font": "Monospace 10"}
    assert config.overrides == Overrides(
        colors={0: "#000000", 7: "#abcdef"}, cursor="#ffcc00"
    )


@pytest.mark.parametrize(
    ("line", "named"),
    [
        ("colors = 6", "'colors'"),
        ('moods = "warm"', "'moods'"),
        ('moods = ["warm", 1]', "'moods'"),
        ("moods = []", "'moods'"),
        ('min_contrast = "7"', "'min_contrast'"),
        ("min_contrast = true", "'min_contrast'"),
        ('mode = "dim"', "'mode'.*dark, light, auto"),
        ("strength = 1.5", "'strength'.*from 0 to 1"),
        ('strength = "1"', "'strength'.*from 0 to 1"),
    ],
    ids=[
        "unknown key",
        "moods string",
        "moods non-string item",
        "moods empty",
        "min_contrast string",
        "min_contrast boolean",
        "unknown mode",
        "strength over 1",
        "strength string",
    ],
)
def test_bad_defaults_raise(tmp_path, line, named):
    path = tmp_path / "config.toml"
    path.write_text(f"[defaults]\n{line}\n", encoding="utf-8")
    with pytest.raises(ValueError, match=named):
        load_config(str(path))


_OVERRIDE_KEYS = r"valid keys: background, foreground, cursor, color0 to color15\)"


@pytest.mark.parametrize(
    ("text", "named"),
    [
        ('[overrides]\ncolor16 = "#000000"', f"'color16'.*{_OVERRIDE_KEYS}"),
        ("[overrides]\ncolor1 = 0", f"'color1'.*{_OVERRIDE_KEYS}"),
        ('[overrides]\ncolor1 = "#12345"', f"'color1'.*{_OVERRIDE_KEYS}"),
        ('[overrides]\ncursor = "red"', f"'cursor'.*{_OVERRIDE_KEYS}"),
        (
            '[overrides]\nbackground = "#000000"\ncolor0 = "#000000"',
            "'background' and 'color0'",
        ),
        ('overrides = "#000000"', _OVERRIDE_KEYS),
    ],
    ids=[
        "unknown key",
        "number",
        "short hex",
        "color name",
        "both names of one color",
        "not a table",
    ],
)
def test_bad_overrides_raise(tmp_path, text, named):
    path = tmp_path / "config.toml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match=named) as error:
        load_config(str(path))
    assert f"[overrides] in {path}" in str(error.value)


@pytest.mark.parametrize(
    "text",
    [
        "[hooks]\nkitty = 1\n",
        '[[templates]]\nname = "kitty"\ninput = "a"\noutput = "b"\nhook = ["x"]\n',
    ],
    ids=["hooks table", "entry hook"],
)
def test_non_string_hook_raises(tmp_path, text):
    path = tmp_path / "config.toml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="kitty"):
        load_config(str(path))


@pytest.mark.parametrize(
    ("line", "name"),
    [
        ('color12 = "x"', "color12"),
        ('wallpaper = "x"', "wallpaper"),
        ('accent = "x"', "accent"),
        ('"font.size" = "x"', "font.size"),
        ('2x = "x"', "2x"),
        ("font = 10", "font"),
    ],
    ids=["colour name", "wallpaper", "reserved role", "dot", "leading digit", "number"],
)
def test_bad_variables_raise(tmp_path, line, name):
    path = tmp_path / "config.toml"
    path.write_text(f"[variables]\n{line}\n", encoding="utf-8")
    with pytest.raises(ValueError, match=re.escape(f"'{name}'")):
        load_config(str(path))


def test_path_expansion(tmp_path, monkeypatch):
    """~, $VAR and ${VAR} expand in paths; a lone $ and hooks stay as written."""
    monkeypatch.setenv("COLORICE_DIR", "themes")
    path = tmp_path / "config.toml"
    path.write_text(
        """
[general]
template_dir = "~/$COLORICE_DIR"

[[templates]]
name = "test"
input = "${COLORICE_DIR}/test.conf"
output = "~/output/$COLORICE_DIR-$.conf"
hook = "echo $COLORICE_DIR"
""",
        encoding="utf-8",
    )
    config = load_config(str(path))
    home = os.path.expanduser("~")
    entry = config.templates[0]
    assert config.template_dir == os.path.join(home, "themes")
    assert entry.input == "themes/test.conf"
    assert entry.output == os.path.join(home, "output", "themes-$.conf")
    assert entry.hook == "echo $COLORICE_DIR"


def test_unset_variable_raises(tmp_path, monkeypatch):
    monkeypatch.delenv("COLORICE_UNSET", raising=False)
    path = tmp_path / "config.toml"
    path.write_text('[general]\ntemplate_dir = "$COLORICE_UNSET/x"\n', encoding="utf-8")
    with pytest.raises(ValueError) as error:
        load_config(str(path))
    assert "COLORICE_UNSET" in str(error.value)
    assert "template_dir" in str(error.value)
