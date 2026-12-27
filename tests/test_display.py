"""Tests for the terminal palette preview and for when the question is asked."""

import re
import sys

import pytest

from colorice.contrast import contrast_ratio
from colorice.display import interactive_select, preview_palette
from colorice.scheme import ColorScheme

_ESCAPE = re.compile(r"\033\[[0-9;]*m")


def _visible(line: str) -> str:
    return _ESCAPE.sub("", line)


def _fg(hex_color: str) -> str:
    r, g, b = bytes.fromhex(hex_color[1:])
    return f"\033[38;2;{r};{g};{b}m"


@pytest.fixture
def preview(sample_scheme: ColorScheme) -> list[str]:
    return preview_palette(sample_scheme, 1, 4).split("\n")


def test_preview_fits_twelve_lines_of_printable_ascii(preview: list[str]) -> None:
    assert len(preview) <= 12
    for line in preview:
        assert re.fullmatch(r"[ -~]{0,50}", _visible(line)), line


@pytest.mark.parametrize(("marker", "slot"), [("-", 1), ("+", 2)])
def test_diff_lines_use_their_slot(
    preview: list[str], sample_scheme: ColorScheme, marker: str, slot: int
) -> None:
    (line,) = [line for line in preview if _visible(line)[2:3] == marker]
    assert _fg(sample_scheme.colors[slot]) in line


def test_ratio_row_matches_contrast_against_background(
    preview: list[str], sample_scheme: ColorScheme
) -> None:
    (row,) = [
        line.split()
        for line in map(_visible, preview)
        if re.fullmatch(r"( +\d+\.\d)+ *", line)
    ]
    bg = sample_scheme.background
    assert row == [f"{contrast_ratio(c, bg):.1f}" for c in sample_scheme.colors[1:8]]


def test_closed_stderr_is_not_asked(sample_scheme, monkeypatch) -> None:
    # With stderr closed, as after 2>&-, Python leaves sys.stderr as None.
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys, "stderr", None)
    assert interactive_select([sample_scheme]) is sample_scheme
