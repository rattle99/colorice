"""The bundled templates that --apply renders, where each file goes, and its line.

Every packaged template file is either a row here or entry-only. A row's file
goes into an app's own config folder, so the app keeps working without
colorice, or, for the two files no app owns, into colorice's data folder.
Folders are named inside a base that is looked up at run time, so no row
holds an absolute path. A row's file path is relative, with forward slashes.
"""

import enum
import functools
import importlib.resources
import os
from dataclasses import dataclass
from importlib.resources.abc import Traversable

from colorice.paths import config_home, data_dir, tilde


class Base(enum.Enum):
    """The folder a row's folder is named inside."""

    CONFIG_HOME = "config home"
    HOME = "home"
    DATA = "colorice data"

    def path(self) -> str:
        """The base folder, as the environment names it now."""
        if self is Base.CONFIG_HOME:
            return config_home()
        if self is Base.HOME:
            return os.path.expanduser("~")
        return data_dir()


@dataclass(frozen=True)
class Folder:
    """A folder named inside a base; an empty name is the base itself."""

    base: Base
    name: str = ""

    def path(self) -> str:
        """The folder's path, as the environment names it now."""
        base = self.base.path()
        return os.path.join(base, self.name) if self.name else base


@dataclass(frozen=True)
class BundledTemplate:
    """A bundled template, where its file goes, and the line that loads it.

    app is the name shown for the app that owns the file; a file no app owns
    has none. The file goes to the path file inside the first of folders that
    exists. line is what the user adds to the app's config, once, with {path}
    standing for the file's path. Its code can be pasted as it is: anything
    else sits in parentheses after it.
    """

    template: str
    app: str | None
    folders: tuple[Folder, ...]
    file: str
    line: str | None = None

    def path(self, folder: str) -> str:
        """The file's path inside folder."""
        return os.path.join(folder, self.file)

    def load_line(self, folder: str) -> str | None:
        """The line with the file's path inside folder filled in, if there is one."""
        if self.line is None:
            return None
        return self.line.format(path=tilde(self.path(folder)))


def _config(name: str) -> tuple[Folder, ...]:
    """The app's folder under the config home, as its only candidate."""
    return (Folder(Base.CONFIG_HOME, name),)


_VIM = (Folder(Base.HOME, ".vim"), Folder(Base.CONFIG_HOME, "vim"))
_DATA = (Folder(Base.DATA),)

BUNDLED_TEMPLATES: tuple[BundledTemplate, ...] = (
    # Lands where the vim line already looks, so it needs no line of its own.
    BundledTemplate(
        "airline-theme.vim", "vim", _VIM, "autoload/airline/themes/colorice.vim"
    ),
    BundledTemplate(
        "alacritty.toml",
        "alacritty",
        _config("alacritty"),
        "colorice.toml",
        'import = ["colorice.toml"] (under [general])',
    ),
    BundledTemplate(
        "cava-theme",
        "cava",
        _config("cava"),
        "themes/colorice",
        "theme = 'colorice' (under [color]; cava 0.10.6 or later)",
    ),
    # For the user's own scripts to source.
    BundledTemplate("colors.sh", None, _DATA, "colors.sh"),
    BundledTemplate(
        "dunst-colors.conf",
        "dunst",
        _config("dunst"),
        "dunstrc.d/99-colorice.conf",
        "(nothing to add: dunst 1.8.0 or later reads this folder by itself)",
    ),
    BundledTemplate(
        "foot.ini",
        "foot",
        _config("foot"),
        "colorice.ini",
        "include={path} (in the main section)",
    ),
    BundledTemplate(
        "ghostty", "ghostty", _config("ghostty"), "colorice", "config-file = colorice"
    ),
    BundledTemplate(
        "hyprland-colors.conf",
        "hyprland",
        _config("hypr"),
        "colorice-colors.conf",
        "source = {path} (Hyprland 0.56 or older)",
    ),
    BundledTemplate(
        "hyprland-colors.lua",
        "hyprland",
        _config("hypr"),
        "colorice-colors.lua",
        'local colors = require("colorice-colors") (Hyprland 0.57 or later)',
    ),
    BundledTemplate(
        "i3-colors.conf",
        "i3",
        _config("i3"),
        "colorice-colors.conf",
        "include colorice-colors.conf (i3 4.20 or later)",
    ),
    BundledTemplate(
        "kitty.conf",
        "kitty",
        _config("kitty"),
        "colorice.conf",
        "include colorice.conf",
    ),
    BundledTemplate(
        "mako.conf",
        "mako",
        _config("mako"),
        "colorice-colors.conf",
        "include={path}",
    ),
    BundledTemplate(
        "neovim-colors.lua",
        "nvim",
        _config("nvim"),
        "colors/colorice.lua",
        'vim.cmd.colorscheme("colorice")',
    ),
    BundledTemplate(
        "picom-colors.conf",
        "picom",
        _config("picom"),
        "colorice-colors.conf",
        '@include "colorice-colors.conf" (and remove your own shadow-color line)',
    ),
    BundledTemplate(
        "polybar-colors.ini",
        "polybar",
        _config("polybar"),
        "colorice-colors.ini",
        "include-file = {path}",
    ),
    BundledTemplate(
        "rofi-colors.rasi",
        "rofi",
        _config("rofi"),
        "colorice-colors.rasi",
        '@import "colorice-colors.rasi" (in your rofi theme)',
    ),
    BundledTemplate(
        "sway-colors.conf",
        "sway",
        _config("sway"),
        "colorice-colors.conf",
        "include colorice-colors.conf",
    ),
    BundledTemplate(
        "swaylock.conf",
        "swaylock",
        _config("swaylock"),
        "colorice-colors.conf",
        "swaylock -C {path}",
    ),
    BundledTemplate(
        "vim-colors.vim",
        "vim",
        _VIM,
        "colors/colorice.vim",
        "colorscheme colorice (with airline: let g:airline_theme = 'colorice')",
    ),
    BundledTemplate(
        "waybar-colors.css",
        "waybar",
        _config("waybar"),
        "colorice-colors.css",
        '@import "colorice-colors.css"; (at the top of style.css)',
    ),
    BundledTemplate(
        "wezterm-colors.lua",
        "wezterm",
        _config("wezterm"),
        "colorice-colors.lua",
        'config.colors = require("colorice-colors").colors',
    ),
    BundledTemplate(
        "xresources", None, _DATA, "colors.Xresources", "xrdb -merge {path}"
    ),
    BundledTemplate(
        "zellij-theme.kdl",
        "zellij",
        _config("zellij"),
        "themes/colorice.kdl",
        'theme "colorice"',
    ),
)

# These rewrite a program's whole config, so only a [[templates]] entry renders them.
ENTRY_ONLY: frozenset[str] = frozenset({"cava.conf", "dunst.conf", "picom.conf"})


@functools.cache
def packaged_templates() -> dict[str, Traversable]:
    """The packaged template files by file name."""
    root = importlib.resources.files("colorice.data.templates")
    return {entry.name: entry for entry in root.iterdir() if entry.is_file()}
