"""ColorScheme dataclass and JSON serialization."""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass

from colorice.output import WriteResult, write_text

_HEX_COLOR_RE = re.compile(r"#[0-9a-fA-F]{6}")

# Control characters, line and paragraph separators. The bundled templates put
# the wallpaper in a comment near their top, so one of these would let the
# rest of the path become a line of its own in a config a program runs.
_LINE_BREAKING_CATEGORIES = frozenset({"Cc", "Zl", "Zp"})


@dataclass
class ColorScheme:
    """Complete color scheme output.

    A wallpaper path that holds a control character or a line break is a
    ValueError.
    """

    wallpaper: str
    mood: str
    colors: list[str]  # 16 hex colors, color0-color15

    def __post_init__(self) -> None:
        check_wallpaper(self.wallpaper)

    @property
    def background(self) -> str:
        return self.colors[0]

    @property
    def foreground(self) -> str:
        return self.colors[7]

    @property
    def cursor(self) -> str:
        return self.colors[4]

    @property
    def special(self) -> dict[str, str]:
        return {
            "background": self.background,
            "foreground": self.foreground,
            "cursor": self.cursor,
        }

    def to_json(self) -> dict:
        """JSON output format (pywal-style)."""
        return {
            "wallpaper": self.wallpaper,
            "mood": self.mood,
            "alpha": "100",
            "special": self.special,
            "colors": {f"color{i}": c for i, c in enumerate(self.colors)},
        }

    def write(self, path: str) -> WriteResult | None:
        """Write JSON to path, or stdout if path is '-' (then the result is None)."""
        import sys

        data = self.to_json()

        if path == "-":
            json.dump(data, sys.stdout, indent=2)
            sys.stdout.write("\n")
            return None
        return write_text(path, json.dumps(data, indent=2) + "\n")

    @classmethod
    def load(cls, path: str) -> ColorScheme:
        """The scheme in a file that write() saved, or in a pywal colors.json.

        Raises ValueError naming the file when it cannot be read or is not a
        scheme. Only the wallpaper, the mood and the 16 colors are kept: the
        special colors always follow from the 16, whatever the file says.
        """
        data = _read_json(path)
        if isinstance(data, dict):
            wallpaper = data.get("wallpaper")
            mood = data.get("mood")
            colors = _sixteen_colors(data.get("colors"), path)
            try:
                return cls(
                    wallpaper=wallpaper if isinstance(wallpaper, str) else "",
                    mood=mood if isinstance(mood, str) else "unknown",
                    colors=colors,
                )
            except ValueError as e:
                raise ValueError(f"{path}: {e}") from e
        raise ValueError(f"{path} does not hold a JSON object.")


def check_wallpaper(wallpaper: str) -> None:
    """ValueError for a wallpaper path with a control character or a line break."""
    if any(unicodedata.category(c) in _LINE_BREAKING_CATEGORIES for c in wallpaper):
        raise ValueError(
            f"The wallpaper path {wallpaper!r} holds a control character"
            " or a line break."
        )


def _read_json(path: str) -> object:
    """The JSON value in the UTF-8 file at path; ValueError naming the file otherwise."""
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        raise ValueError(f"Cannot read {path}: {e.strerror}") from e
    except UnicodeDecodeError as e:
        raise ValueError(f"{path} is not UTF-8 text: {e}") from e
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"Malformed JSON in {path}: {e}") from e


def _sixteen_colors(colors: object, path: str) -> list[str]:
    """color0 to color15 of a scheme's colors object."""
    if isinstance(colors, dict):
        return [_color(colors, f"color{i}", path) for i in range(16)]
    raise ValueError(f"No 'colors' object in {path}.")


def _color(colors: dict, key: str, path: str) -> str:
    """colors[key] when it is a '#rrggbb' string; otherwise a ValueError naming key."""
    if key not in colors:
        raise ValueError(
            f"Missing '{key}' in {path}. Expected 16 colors (color0-color15)."
        )
    value = colors[key]
    if isinstance(value, str) and _HEX_COLOR_RE.fullmatch(value):
        return value
    raise ValueError(f"'{key}' in {path} is {json.dumps(value)}, not a #rrggbb color.")
