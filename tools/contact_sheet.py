"""Write an HTML contact sheet of colorice palettes, to judge them by eye.

For the generated test images, then every image directly inside each FOLDER,
the sheet shows a thumbnail, the extracted colours, and every mood's 16 colours
in dark and light mode with their contrast against color0.

    .venv/bin/python tools/contact_sheet.py ~/wallpapers --method segment
"""

import argparse
import base64
import html
import io
import math
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from colorice.contrast import contrast_ratio
from colorice.moods import MoodRegistry
from colorice.oklab import oklab_to_hex
from colorice.pipeline import build_palette

REPO = Path(__file__).resolve().parent.parent
# The image generator and extraction methods live with the tests, shared rather
# than copied.
sys.path.insert(0, str(REPO / "tests"))
from golden_helpers import (
    ASSIGNMENTS,
    METHODS,
    MIN_CONTRAST,
    MODES,
    write_images,
)

DEFAULT_OUTPUT = REPO / "ideas" / "review" / "contact-sheet.html"
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
THUMBNAIL_SIZE = 320
# The page names the slot assignment that the --semantic flag selects.
ASSIGNMENT_NAMES = {semantic: name for name, semantic in ASSIGNMENTS.items()}
# The foregrounds are held to the command-line minimum, every other slot to WCAG AA.
FOREGROUND_SLOTS = {7, 15}
SLOT_TARGET = 4.5
BLACK, WHITE = "#000000", "#ffffff"

STYLE = """
body { margin: 16px; background: #808080; color: #111; font: 13px/1.4 sans-serif; }
h1 { margin: 0 0 4px; }
h2 { margin: 0 0 8px; }
section { margin-top: 24px; padding-top: 12px; border-top: 1px solid #444; }
.head { display: flex; gap: 16px; align-items: flex-start; }
.strip, .slots { display: grid; grid-template-columns: repeat(8, 76px); gap: 4px; }
.palettes { display: grid; grid-template-columns: repeat(2, max-content); gap: 8px;
  margin-top: 12px; }
.palette { margin: 0; padding: 8px; }
.palette figcaption { margin-bottom: 6px; font-weight: bold; }
.swatch { box-sizing: border-box; height: 44px; padding: 3px; display: flex;
  flex-direction: column; justify-content: space-between; font: 11px/1.3 monospace;
  box-shadow: inset 0 0 0 1px rgba(128, 128, 128, 0.6); }
.ratio { align-self: flex-start; padding: 0 3px; }
.low { background: #fff; color: #b00000; outline: 2px solid #b00000; font-weight: bold; }
"""


@dataclass(frozen=True)
class Swatch:
    """One colour; ratio is its contrast against color0, None where none is shown."""

    color: str
    ratio: float | None = None
    low: bool = False


@dataclass(frozen=True)
class Palette:
    """The 16 colours of one mood in one mode."""

    mood: str
    mode: str
    swatches: list[Swatch]


@dataclass(frozen=True)
class Entry:
    """Everything the sheet shows for one image."""

    name: str
    thumbnail: str
    extracted: list[Swatch]
    palettes: list[Palette]


def collect_images(scratch: Path, folders: list[Path]) -> list[tuple[str, Path]]:
    """The generated images, written to scratch, then each folder's images by name."""
    images = list(write_images(scratch).items())
    for folder in folders:
        files = sorted(
            p
            for p in folder.iterdir()
            if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES
        )
        images.extend((p.name, p) for p in files)
    return images


def _target(slot: int) -> float:
    return MIN_CONTRAST if slot in FOREGROUND_SLOTS else SLOT_TARGET


def _palette_swatches(colors: list[str]) -> list[Swatch]:
    """Each slot with its contrast against color0, which itself carries none."""
    background = colors[0]
    swatches = [Swatch(background)]
    for slot, color in enumerate(colors[1:], start=1):
        ratio = contrast_ratio(color, background)
        swatches.append(Swatch(color, ratio, ratio < _target(slot)))
    return swatches


def _thumbnail(path: Path) -> str:
    """The image shrunk to fit THUMBNAIL_SIZE, as a JPEG data URI."""
    with Image.open(path) as source:
        image = source.convert("RGB")
    image.thumbnail((THUMBNAIL_SIZE, THUMBNAIL_SIZE))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()


def build_entry(name: str, path: Path, method: str, semantic: bool) -> Entry:
    """Extract one image and build its palettes; ValueError or OSError if unusable."""
    extracted = METHODS[method](str(path))
    palettes = [
        Palette(
            mood,
            mode,
            _palette_swatches(
                build_palette(
                    extracted,
                    MoodRegistry.get(mood),
                    min_contrast=MIN_CONTRAST,
                    light=light,
                    semantic=semantic,
                )
            ),
        )
        for mood in MoodRegistry.list_names()
        for mode, light in MODES.items()
    ]
    return Entry(
        name=name,
        thumbnail=_thumbnail(path),
        extracted=[Swatch(oklab_to_hex(c)) for c in extracted],
        palettes=palettes,
    )


def _ink(color: str) -> str:
    """Black or white, whichever reads better on color."""
    if contrast_ratio(color, BLACK) >= contrast_ratio(color, WHITE):
        return BLACK
    return WHITE


def _ratio_text(ratio: float) -> str:
    # Rounded down, so a ratio marked low never reads as its target.
    return f"{math.floor(ratio * 10) / 10:.1f}"


def _render_swatch(swatch: Swatch) -> str:
    ratio = ""
    if swatch.ratio is not None:
        css_class = "ratio low" if swatch.low else "ratio"
        ratio = f'<span class="{css_class}">{_ratio_text(swatch.ratio)}</span>'
    return (
        f'<div class="swatch" style="background:{swatch.color};'
        f'color:{_ink(swatch.color)}">{swatch.color}{ratio}</div>'
    )


def _render_palette(palette: Palette) -> str:
    background = palette.swatches[0].color
    swatches = "".join(_render_swatch(s) for s in palette.swatches)
    return (
        f'<figure class="palette" style="background:{background};'
        f'color:{_ink(background)}">'
        f"<figcaption>{palette.mood}, {palette.mode}</figcaption>"
        f'<div class="slots">{swatches}</div></figure>'
    )


def _render_entry(entry: Entry) -> str:
    name = html.escape(entry.name)
    extracted = "".join(_render_swatch(s) for s in entry.extracted)
    palettes = "\n".join(_render_palette(p) for p in entry.palettes)
    return (
        f"<section>\n<h2>{name}</h2>\n"
        f'<div class="head"><img src="{entry.thumbnail}" alt="{name}">'
        f'<div class="strip">{extracted}</div></div>\n'
        f'<div class="palettes">\n{palettes}\n</div>\n</section>'
    )


def render_page(entries: list[Entry], method: str, semantic: bool) -> str:
    """The whole sheet as one self-contained HTML document."""
    assignment = ASSIGNMENT_NAMES[semantic]
    sections = "\n".join(_render_entry(e) for e in entries)
    return (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        f"<title>colorice contact sheet: {method}, {assignment}</title>\n"
        f"<style>{STYLE}</style>\n</head>\n<body>\n"
        "<h1>colorice contact sheet</h1>\n"
        f"<p>Extraction method: <b>{method}</b>. Slot assignment: <b>{assignment}</b>."
        " Each palette is drawn on its own color0. Ratios are contrast against color0,"
        f' rounded down; <span class="ratio low">marked</span> when below'
        f" {MIN_CONTRAST:g} for color7 and color15, or {SLOT_TARGET:g} for the"
        " other slots.</p>\n"
        f"{sections}\n</body>\n</html>\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Write an HTML contact sheet of palettes for the generated "
        "test images and the images in each FOLDER."
    )
    parser.add_argument(
        "folders",
        nargs="*",
        type=Path,
        metavar="FOLDER",
        help="folder whose .png, .jpg, .jpeg and .webp files are added",
    )
    parser.add_argument(
        "--method",
        choices=list(METHODS),
        default="cluster",
        help="extraction method (default: cluster)",
    )
    parser.add_argument(
        "--semantic",
        action="store_true",
        help="show the semantic slot assignment instead of the default one",
    )
    parser.add_argument(
        "-o",
        dest="output",
        type=Path,
        default=DEFAULT_OUTPUT,
        metavar="OUTPUT",
        help="HTML file to write (default: ideas/review/contact-sheet.html)",
    )
    args = parser.parse_args()
    for folder in args.folders:
        if not folder.is_dir():
            parser.error(f"not a folder: {folder}")

    entries = []
    with tempfile.TemporaryDirectory() as scratch:
        for name, path in collect_images(Path(scratch), args.folders):
            try:
                entries.append(build_entry(name, path, args.method, args.semantic))
            # A truncated file passes the extraction's ValueError checks and
            # fails later with OSError.
            except (ValueError, OSError) as error:
                print(f"skipped {path}: {error}", file=sys.stderr)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(render_page(entries, args.method, args.semantic), "utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
