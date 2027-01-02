"""Tests for the before and after pairs of tools/contact_sheet.py."""

import json
import sys
from pathlib import Path

import pytest

sys.path.append(str(Path(__file__).parent.parent / "tools"))
# The sdist ships the tests without the tools.
contact_sheet = pytest.importorskip("contact_sheet")


def _palette(kind, mood, mode, color):
    swatches = contact_sheet._palette_swatches([color] * 16)
    return contact_sheet.Palette(kind, mood, mode, swatches)


def test_saved_palettes_pair_with_a_run_by_key():
    gone = _palette("semantic", "warm", "dark", "#111111")
    old_dark = _palette("aesthetic", "warm", "dark", "#222222")
    old_cool = _palette("aesthetic", "cool", "dark", "#333333")
    new_dark = _palette("aesthetic", "warm", "dark", "#444444")
    new_cool = _palette("aesthetic", "cool", "dark", "#555555")
    extra = _palette("aesthetic", "warm", "light", "#666666")

    entry = contact_sheet.Entry("a.jpg", "", [], [gone, old_dark, old_cool])
    run = contact_sheet.Run({"a.jpg": entry})
    # A file from an earlier version also has a "method" key.
    old_file = {"method": "cluster"} | contact_sheet.to_saved(run)
    saved = json.loads(json.dumps(old_file))
    stored = contact_sheet.from_saved(saved, "old.json").entries["a.jpg"].palettes

    assert contact_sheet.pair_palettes(stored, [new_cool, extra, new_dark]) == [
        {"before": old_cool, "after": new_cool},
        {"after": extra},
        {"before": old_dark, "after": new_dark},
        {"before": gone},
    ]


def test_the_stored_palette_is_drawn_above_the_run():
    old = _palette("aesthetic", "warm", "dark", "#111111")
    new = _palette("aesthetic", "warm", "dark", "#222222")
    [cell] = contact_sheet.pair_palettes([old], [new])
    drawn = contact_sheet.render_cell(cell)
    assert drawn.rindex("#111111") < drawn.index("#222222")
