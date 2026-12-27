"""Terminal palette preview using ANSI 24-bit escape codes."""

import sys
from collections.abc import Iterable
from typing import TextIO

from colorice.contrast import contrast_ratio
from colorice.oklab import hex_to_rgb255
from colorice.scheme import ColorScheme

# Each color block is 6 chars wide, 8 blocks = 48 chars
BLOCK_WIDTH = 6

LABELS = ("BLK", "RED", "GRN", "YEL", "BLU", "MAG", "CYN", "WHT")

RED, GREEN, YELLOW, BLUE, MAGENTA, CYAN = range(1, 7)
BRIGHT_BLACK = 8

# A sample line is a sequence of (slot, text) spans; slot None is the foreground.
Span = tuple[int | None, str]

PROMPT = (
    (BLUE, "demo"),
    (None, " on "),
    (MAGENTA, "main"),
    (GREEN, " $ "),
    (None, "git diff"),
)
HUNK_HEADER = ((CYAN, "@@ -1,2 +1,2 @@"),)
REMOVED_LINE = ((RED, '-const accent = "gray";'),)
ADDED_LINE = ((GREEN, '+const accent = "teal";'),)
CODE_LINE = (
    (MAGENTA, "const"),
    (None, " "),
    (BLUE, "label"),
    (None, " = "),
    (YELLOW, '"Accent"'),
    (None, ";"),
    (BRIGHT_BLACK, "  // shown in the bar"),
)
SAMPLE_LINES = (PROMPT, HUNK_HEADER, REMOVED_LINE, ADDED_LINE, CODE_LINE)


def _escape(code: int, hex_color: str) -> str:
    """ANSI 24-bit escape for a hex color; code 38 is foreground, 48 background."""
    r, g, b = hex_to_rgb255(hex_color)
    return f"\033[{code};2;{r};{g};{b}m"


def _fg_escape(hex_color: str) -> str:
    """ANSI 24-bit foreground escape for a hex color."""
    return _escape(38, hex_color)


def _bg_escape(hex_color: str) -> str:
    """ANSI 24-bit background escape for a hex color."""
    return _escape(48, hex_color)


RESET = "\033[0m"
TOTAL_WIDTH = BLOCK_WIDTH * 8
INDENT = "  "


def _header(scheme: ColorScheme, index: int, total: int) -> str:
    """The palette's number, the total and the mood name."""
    return f"{INDENT}Palette {index}/{total}: {scheme.mood}"


def _block_row(colors: list[str]) -> str:
    """One color block per slot."""
    block = " " * BLOCK_WIDTH
    return INDENT + "".join(f"{_bg_escape(c)}{block}{RESET}" for c in colors)


def _cells(texts: Iterable[str]) -> str:
    """Texts centered one per block column."""
    return INDENT + "".join(text.center(BLOCK_WIDTH) for text in texts)


def _ratio_row(scheme: ColorScheme) -> str:
    """Contrast of slots 1 to 7 against the background, under their blocks."""
    bg = scheme.background
    ratios = [f"{contrast_ratio(c, bg):.1f}" for c in scheme.colors[1:8]]
    # The first column is the background itself.
    return _cells(["", *ratios])


def _sample_line(scheme: ColorScheme, spans: Iterable[Span]) -> str:
    """One sample line on the background, padded to the full width."""
    text = ""
    width = 0
    for slot, chunk in spans:
        color = scheme.foreground if slot is None else scheme.colors[slot]
        text += _fg_escape(color) + chunk
        width += len(chunk)
    padding = " " * (TOTAL_WIDTH - width)
    return f"{INDENT}{_bg_escape(scheme.background)}{text}{padding}{RESET}"


def preview_palette(scheme: ColorScheme, index: int, total: int) -> str:
    """Render a visual palette preview."""
    lines = [
        "",
        _header(scheme, index, total),
        _block_row(scheme.colors[:8]),
        _block_row(scheme.colors[8:]),
        _cells(LABELS),
        _ratio_row(scheme),
        *(_sample_line(scheme, spans) for spans in SAMPLE_LINES),
        "",
    ]
    return "\n".join(lines)


def _is_terminal(stream: TextIO | None) -> bool:
    """True for an open stream on a terminal; Python sets a closed one to None."""
    return stream is not None and stream.isatty()


def interactive_select(schemes: list[ColorScheme]) -> ColorScheme:
    """Show every palette on stderr and ask there which one to use.

    stdout stays free for data such as the JSON of `-o -`. Asks only when
    stdin and stderr are both terminals, so the person can see the question;
    otherwise returns the first scheme and prints nothing.
    """
    if not (_is_terminal(sys.stdin) and _is_terminal(sys.stderr)):
        return schemes[0]

    for i, scheme in enumerate(schemes, 1):
        print(preview_palette(scheme, i, len(schemes)), file=sys.stderr)

    while True:
        # input() writes its prompt to stdout, so the question is written here.
        # stderr is line-buffered and the question ends without a line break.
        sys.stderr.write(f"  Select palette (1-{len(schemes)}): ")
        sys.stderr.flush()
        try:
            choice = input().strip()
            idx = int(choice) - 1
            if 0 <= idx < len(schemes):
                return schemes[idx]
        except EOFError:
            return schemes[0]
        except ValueError:
            pass
        print(f"  Please enter a number between 1 and {len(schemes)}", file=sys.stderr)
