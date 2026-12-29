"""Pinned colours: in the palette, in the mode, as the cursor, and their warnings."""

import json

import pytest
from golden_helpers import IMAGES, MIN_CONTRAST

from colorice import pipeline
from colorice.config import Overrides
from colorice.contrast import contrast_ratio
from colorice.moods import MoodRegistry
from colorice.palette import pin_warnings
from colorice.pipeline import Options, build_palette, generate
from colorice.scheme import ColorScheme


def _palette(extraction, pinned=None) -> list[str]:
    return build_palette(
        extraction,
        MoodRegistry.get("vibrant"),
        min_contrast=MIN_CONTRAST,
        light=False,
        strength=0.0,
        pinned=pinned,
    )


def test_palette_is_readable_on_a_pinned_background(extractions):
    # Lighter than the usual dark backgrounds, so the colors made for those do not fit.
    pin = "#2e3440"
    for image in IMAGES:
        palette = _palette(extractions[image], {0: pin})
        assert palette[0] == pin, image
        ratios = [contrast_ratio(c, pin) for c in palette[1:]]
        assert ratios.pop(6) >= 6.9, image
        assert min(ratios) >= 4.4, image


@pytest.mark.parametrize(
    ("background", "asked", "mode"),
    [("#fdf6e3", "dark", "light"), ("#666666", "light", "dark")],
)
def test_pinned_background_decides_the_mode(
    image, extractions, monkeypatch, background, asked, mode
):
    """#666666 has a lightness over 0.5, but white stands out more on it than black."""
    monkeypatch.setattr(
        pipeline,
        "extract_colors",
        lambda image, n_colors: (extractions["gradient"], True),
    )
    options = Options(moods=("vibrant",), mode=asked)
    [scheme] = generate(str(image), options, Overrides({0: background})).schemes
    assert (scheme.mode, scheme.background) == (mode, background)
    assert contrast_ratio(scheme.foreground, background) >= 5


def test_pinned_slot_moves_no_other_color(extractions):
    plain = _palette(extractions["blocks"])
    pinned = _palette(extractions["blocks"], {1: "#333333"})
    assert pinned == [plain[0], "#333333", *plain[2:]]


def test_bright_text_is_placed_beyond_a_pinned_text(extractions):
    # The usual color15 as the text: a color15 that ignored the pin would equal it.
    pin = _palette(extractions["blocks"])[15]
    background, *_, bright_text = palette = _palette(extractions["blocks"], {7: pin})
    assert palette[7] == pin
    assert bright_text != pin
    assert contrast_ratio(bright_text, background) > contrast_ratio(pin, background)


@pytest.mark.parametrize(
    ("slot", "text", "named"),
    [
        ("#747374", "#959495", []),
        ("#6f6f6f", "#919191", ["color1 (red)", "color7 (white/fg)"]),
    ],
    ids=["0.05 under", "0.3 under"],
)
def test_pin_warnings(slot, text, named):
    """On black, where the target of color1 is 4.5:1 and that of the text 7:1."""
    pinned = {0: "#000000", 1: slot, 7: text}
    colors = [pinned.get(i, "#ffffff") for i in range(16)]
    warnings = pin_warnings(colors, pinned, min_contrast=7.0)
    assert len(warnings) == len(named)
    assert all(name in line for name, line in zip(named, warnings, strict=True))


@pytest.mark.parametrize("special", [None, {}, {"cursor": "red"}, {"cursor": 5}])
def test_cursor_is_color4_when_none_is_given(sample_scheme, tmp_path, special):
    assert sample_scheme.cursor == sample_scheme.colors[4]
    path = tmp_path / "colors.json"
    path.write_text(json.dumps(sample_scheme.to_json() | {"special": special}))
    assert ColorScheme.load(str(path)) == sample_scheme
