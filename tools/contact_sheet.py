"""Write an HTML contact sheet of colorice palettes, to judge them by eye.

For the generated test images, then every image directly inside each FOLDER,
the sheet shows a thumbnail, the extracted colours, and for every slot
assignment each mood's 16 colours in dark and light mode with their contrast
against color0.

    .venv/bin/python tools/contact_sheet.py ~/wallpapers --method segment

To compare two versions of the code, save the colours of a run with the old one,
then draw them above the colours of a run with the new one:

    .venv/bin/python tools/contact_sheet.py ~/wallpapers --save old.json
    .venv/bin/python tools/contact_sheet.py ~/wallpapers --before old.json
"""

import argparse
import base64
import html
import io
import json
import math
import sys
import tempfile
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import groupby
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
# The foregrounds are held to the command-line minimum, every other slot to WCAG AA.
FOREGROUND_SLOTS = {7, 15}
SLOT_TARGET = 4.5
BLACK, WHITE = "#000000", "#ffffff"

STYLE = """
body { margin: 16px; background: #808080; color: #111; font: 13px/1.4 sans-serif; }
h1 { margin: 0 0 4px; }
h2 { margin: 0 0 8px; }
h3 { margin: 12px 0 8px; }
figure { margin: 0; }
figcaption { margin-bottom: 6px; font-weight: bold; }
section { margin-top: 24px; padding-top: 12px; border-top: 1px solid #444; }
.head { display: flex; gap: 16px; align-items: flex-start; }
.strip, .slots { display: grid; grid-template-columns: repeat(8, 76px); gap: 4px; }
.palettes { display: grid; grid-template-columns: repeat(2, max-content); gap: 8px; }
.palette { padding: 8px; }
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
    """The 16 colours of one mood in one mode; kind names the slot assignment."""

    kind: str
    mood: str
    mode: str
    swatches: list[Swatch]

    @property
    def key(self) -> tuple[str, str, str]:
        """What tells this palette from the others of its image."""
        return self.kind, self.mood, self.mode


# The palettes of one cell of the grid, top to bottom, by label: "before" and
# "after", or "" on a page that compares nothing.
Cell = dict[str, Palette]


@dataclass(frozen=True)
class Entry:
    """Everything the sheet shows for one image; a saved one has no thumbnail."""

    name: str
    thumbnail: str
    extracted: list[Swatch]
    palettes: list[Palette]


@dataclass(frozen=True)
class Run:
    """The entries of one run by image name; file is the one it was saved in, if any."""

    method: str
    entries: dict[str, Entry]
    file: str = ""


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


def build_entry(name: str, path: Path, method: str) -> Entry:
    """Extract one image and build its palettes; ValueError or OSError if unusable."""
    extracted = METHODS[method](str(path))
    palettes = [
        Palette(
            kind,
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
        for kind, semantic in ASSIGNMENTS.items()
        for mood in MoodRegistry.list_names()
        for mode, light in MODES.items()
    ]
    return Entry(
        name=name,
        thumbnail=_thumbnail(path),
        extracted=[Swatch(oklab_to_hex(c)) for c in extracted],
        palettes=palettes,
    )


def to_saved(run: Run) -> dict:
    """The run's colours and names as the JSON structure of --save."""
    entries = run.entries.values()
    return {
        "method": run.method,
        "extracted": {e.name: [s.color for s in e.extracted] for e in entries},
        "palettes": [
            {
                "image": entry.name,
                "kind": palette.kind,
                "mood": palette.mood,
                "mode": palette.mode,
                "colors": [s.color for s in palette.swatches],
            }
            for entry in entries
            for palette in entry.palettes
        ],
    }


def from_saved(saved: dict, file: str) -> Run:
    """The run that to_saved stored, with its contrast numbers computed again."""
    entries = {
        name: Entry(
            name=name,
            thumbnail="",
            extracted=[Swatch(c) for c in colors],
            palettes=[
                Palette(p["kind"], p["mood"], p["mode"], _palette_swatches(p["colors"]))
                for p in saved["palettes"]
                if p["image"] == name
            ],
        )
        for name, colors in saved["extracted"].items()
    }
    return Run(saved["method"], entries, file)


def pair_palettes(before: list[Palette], after: list[Palette]) -> list[Cell]:
    """One image's palettes, each with its stored partner, then the stored rest."""
    stored = {p.key: p for p in before}
    cells = []
    for palette in after:
        partner = stored.pop(palette.key, None)
        cells.append(({"before": partner} if partner else {}) | {"after": palette})
    return cells + [{"before": p} for p in stored.values()]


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


def _render_strip(swatches: list[Swatch], label: str) -> str:
    caption = f"<figcaption>extracted: {label}</figcaption>" if label else ""
    colors = "".join(_render_swatch(s) for s in swatches)
    return f'<figure>{caption}<div class="strip">{colors}</div></figure>'


def _render_palette(palette: Palette, label: str) -> str:
    background = palette.swatches[0].color
    swatches = "".join(_render_swatch(s) for s in palette.swatches)
    caption = f"{palette.mood}, {palette.mode}" + (f": {label}" if label else "")
    return (
        f'<figure class="palette" style="background:{background};'
        f'color:{_ink(background)}">'
        f"<figcaption>{caption}</figcaption>"
        f'<div class="slots">{swatches}</div></figure>'
    )


def render_cell(cell: Cell) -> str:
    """The cell's palettes, one directly above the other."""
    figures = "".join(_render_palette(p, label) for label, p in cell.items())
    return f"<div>{figures}</div>"


def _cell_kind(cell: Cell) -> str:
    """The slot assignment of the cell, which its palettes share."""
    return next(iter(cell.values())).kind


def _render_kind(kind: str, cells: Iterable[Cell]) -> str:
    grid = "\n".join(render_cell(c) for c in cells)
    return f'<h3>Slot assignment: {kind}</h3>\n<div class="palettes">\n{grid}\n</div>'


def _render_entry(entry: Entry, before: Run | None) -> str:
    if before is None:
        strips = {"": entry.extracted}
        cells = [{"": p} for p in entry.palettes]
    elif stored := before.entries.get(entry.name):
        strips = {"before": stored.extracted, "after": entry.extracted}
        cells = pair_palettes(stored.palettes, entry.palettes)
    else:
        strips = {"after": entry.extracted}
        cells = pair_palettes([], entry.palettes)
    name = html.escape(entry.name)
    extracted = "".join(_render_strip(s, label) for label, s in strips.items())
    # Consecutive cells only, so the stored rest stays last, under its own heading.
    kinds = "\n".join(_render_kind(k, c) for k, c in groupby(cells, key=_cell_kind))
    return (
        f"<section>\n<h2>{name}</h2>\n"
        f'<div class="head"><img src="{entry.thumbnail}" alt="{name}">'
        f"<div>{extracted}</div></div>\n"
        f"{kinds}\n</section>"
    )


def _render_methods(run: Run, before: Run | None) -> str:
    """The extraction method of the run, and of the saved one it is compared with."""
    if before is None:
        return f"Extraction method: <b>{run.method}</b>."
    return (
        f"Before: <b>{html.escape(before.file)}</b>, extraction method"
        f" <b>{before.method}</b>. After: this run, extraction method"
        f" <b>{run.method}</b>."
    )


def render_page(run: Run, before: Run | None) -> str:
    """The whole sheet as one self-contained HTML document."""
    sections = "\n".join(_render_entry(e, before) for e in run.entries.values())
    return (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        f"<title>colorice contact sheet: {run.method}</title>\n"
        f"<style>{STYLE}</style>\n</head>\n<body>\n"
        "<h1>colorice contact sheet</h1>\n"
        f"<p>{_render_methods(run, before)}"
        " Each palette is drawn on its own color0. Ratios are contrast against color0,"
        f' rounded down; <span class="ratio low">marked</span> when below'
        f" {MIN_CONTRAST:g} for color7 and color15, or {SLOT_TARGET:g} for the"
        " other slots.</p>\n"
        f"{sections}\n</body>\n</html>\n"
    )


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, "utf-8")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Write an HTML contact sheet of palettes for the generated "
        "test images and the images in each FOLDER, with every slot assignment."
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
        "--save",
        type=Path,
        metavar="FILE",
        help="also write the colours of this run to FILE as JSON, for --before",
    )
    parser.add_argument(
        "--before",
        type=Path,
        metavar="FILE",
        help="draw the palettes that --save wrote to FILE above those of this run",
    )
    parser.add_argument(
        "-o",
        dest="output",
        type=Path,
        default=DEFAULT_OUTPUT,
        metavar="OUTPUT",
        help="HTML file to write (default: ideas/review/contact-sheet.html)",
    )
    return parser


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()
    for folder in args.folders:
        if not folder.is_dir():
            parser.error(f"not a folder: {folder}")
    before = None
    if args.before is not None:
        try:
            saved = json.loads(args.before.read_text("utf-8"))
        except (OSError, ValueError) as error:
            parser.error(f"cannot read {args.before}: {error}")
        before = from_saved(saved, args.before.name)

    entries = {}
    with tempfile.TemporaryDirectory() as scratch:
        images = collect_images(Path(scratch), args.folders)
        # Palettes are paired by image name.
        counts = Counter(name for name, _ in images)
        if repeated := [name for name, count in counts.items() if count > 1]:
            parser.error(f"more than one image is named {', '.join(repeated)}")
        for name, path in images:
            try:
                entries[name] = build_entry(name, path, args.method)
            # A truncated file passes the extraction's ValueError checks and
            # fails later with OSError.
            except (ValueError, OSError) as error:
                print(f"skipped {path}: {error}", file=sys.stderr)
    run = Run(args.method, entries)

    if before is not None:
        for name in before.entries:
            if name not in entries:
                print(f"not drawn, only in {args.before}: {name}", file=sys.stderr)
    _write(args.output, render_page(run, before))
    if args.save is not None:
        _write(args.save, json.dumps(to_saved(run), indent=2) + "\n")
    print(args.output)


if __name__ == "__main__":
    main()
