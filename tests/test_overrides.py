"""Pinned colours: in the palette, in the mode, as the cursor, and their warnings."""

import json
from itertools import product

import pytest
from golden_helpers import IMAGES, MIN_CONTRAST

from colorice.config import Overrides
from colorice.contrast import contrast_ratio
from colorice.moods import MoodRegistry
from colorice.palette import pin_warnings
from colorice.pipeline import Options, build_palette, generate
from colorice.scheme import ColorScheme


def _palette(extraction, mood="vibrant", pinned=None) -> list[str]:
    return build_palette(
        extraction,
        MoodRegistry.get(mood),
        min_contrast=MIN_CONTRAST,
        light=False,
        strength=0.0,
        pinned=pinned,
    )


@pytest.mark.parametrize("mood", MoodRegistry.list_names())
def test_palette_is_readable_on_a_pinned_background(extractions, mood):
    # The second is lighter than the usual backgrounds, so their colors do not fit it.
    for image, pin in product(IMAGES, ("#000000", "#2e3440")):
        palette = _palette(extractions[image], mood, {0: pin})
        assert palette[0] == pin, image
        ratios = [contrast_ratio(c, pin) for c in palette[1:]]
        assert ratios.pop(6) >= 6.9, (image, pin)
        assert min(ratios) >= 4.4, (image, pin)


def test_pinned_background_decides_the_mode(image):
    overrides = Overrides(colors={0: "#fdf6e3"})
    for scheme in generate(str(image), Options(mode="dark"), overrides).schemes:
        assert (scheme.mode, scheme.background) == ("light", "#fdf6e3")
        assert contrast_ratio(scheme.foreground, scheme.background) >= 6.9


def test_pinned_slot_moves_no_other_color(extractions):
    plain = _palette(extractions["blocks"])
    pinned = _palette(extractions["blocks"], pinned={1: "#333333"})
    assert pinned == [plain[0], "#333333", *plain[2:]]


def test_bright_text_is_placed_beyond_a_pinned_text(extractions):
    # The usual color15 as the text: a color15 that ignored the pin would equal it.
    pin = _palette(extractions["blocks"])[15]
    background, *_, bright_text = palette = _palette(
        extractions["blocks"], pinned={7: pin}
    )
    assert palette[7] == pin
    assert bright_text != pin
    assert contrast_ratio(bright_text, background) > contrast_ratio(pin, background)


@pytest.mark.parametrize(
    ("pinned", "named"),
    [
        ({1: "#333333"}, ["color1 (red)"]),
        ({1: "#777777"}, []),
        ({7: "#777777"}, ["color7 (white/fg)"]),
        ({0: "#808080"}, ["the text"]),
        ({0: "#808080", 7: "#ffffff"}, ["color7 (white/fg)"]),
    ],
    ids=[
        "too little",
        "enough for a slot",
        "too little for the text",
        "background",
        "background and text",
    ],
)
def test_pin_warnings(pinned, named):
    """On black, #777777 has 4.7:1: more than the target of a slot, not of the text."""
    usual = dict(enumerate(["#000000", *["#ffffff"] * 15]))
    colors = [*(usual | pinned).values()]
    warnings = pin_warnings(colors, pinned, min_contrast=7.0)
    assert len(warnings) == len(named)
    assert all(name in line for name, line in zip(named, warnings, strict=True))


def test_pinned_cursor_is_saved_and_loaded(image, tmp_path):
    overrides = Overrides(cursor="#ffcc00")
    scheme = generate(str(image), Options(), overrides).schemes[0]
    assert scheme.cursor == scheme.special["cursor"] == "#ffcc00"
    path = str(tmp_path / "colors.json")
    scheme.write(path)
    assert ColorScheme.load(path) == scheme


@pytest.mark.parametrize("special", [None, {}, {"cursor": "red"}, {"cursor": 5}])
def test_cursor_is_color4_when_none_is_given(sample_scheme, tmp_path, special):
    assert sample_scheme.cursor == sample_scheme.colors[4]
    path = tmp_path / "colors.json"
    path.write_text(json.dumps(sample_scheme.to_json() | {"special": special}))
    assert ColorScheme.load(str(path)) == sample_scheme
