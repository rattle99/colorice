"""The bundled templates that --apply renders, and the line that loads each one.

Every packaged template file is either a row here or entry-only. A row's
rendered path is relative to the rendered folder, with forward slashes.
"""

import functools
import importlib.resources
import os
from dataclasses import dataclass
from importlib.resources.abc import Traversable


@dataclass(frozen=True)
class BundledTemplate:
    """A bundled template, the path of its rendered file, and the line that loads it.

    program is the executable whose presence on PATH shows the app is
    installed. line is what the user adds to that app's config, once, with
    {path} standing for the rendered file and {root} for the rendered folder.
    Its code can be pasted as it is: anything else sits in parentheses after it.
    A file no app loads by itself has neither.
    """

    template: str
    rendered: str
    program: str | None = None
    line: str | None = None

    def path(self, root: str) -> str:
        """The rendered file's path inside the folder root."""
        return os.path.join(root, self.rendered)

    def load_line(self, root: str) -> str | None:
        """The line with the real paths under root filled in, if there is one."""
        if self.line is None:
            return None
        return self.line.format(path=self.path(root), root=root)


BUNDLED_TEMPLATES: tuple[BundledTemplate, ...] = (
    # Rendered into the folder the vim line adds, so it needs no line of its own.
    BundledTemplate("airline-theme.vim", "vim/autoload/airline/themes/colorice.vim"),
    BundledTemplate(
        "alacritty.toml",
        "alacritty.toml",
        "alacritty",
        'import = ["{path}"] (under [general])',
    ),
    BundledTemplate(
        "cava-theme",
        "cava-theme",
        "cava",
        "ln -s {path} ~/.config/cava/themes/colorice"
        " (then set theme = 'colorice' under [color])",
    ),
    # For the user's own scripts to source.
    BundledTemplate("colors.sh", "colors.sh"),
    BundledTemplate(
        "dunst-colors.conf",
        "dunst-colors.conf",
        "dunst",
        "ln -s {path} ~/.config/dunst/dunstrc.d/99-colorice.conf",
    ),
    BundledTemplate(
        "foot.ini", "foot.ini", "foot", "include={path} (in the main section)"
    ),
    BundledTemplate("ghostty", "ghostty", "ghostty", "config-file = {path}"),
    BundledTemplate(
        "hyprland-colors.conf",
        "hyprland-colors.conf",
        "Hyprland",
        "source = {path} (Hyprland 0.56 or older)",
    ),
    BundledTemplate(
        "hyprland-colors.lua",
        "hyprland-colors.lua",
        "Hyprland",
        'local colors = require("{path}") (Hyprland 0.57 or later)',
    ),
    BundledTemplate(
        "i3-colors.conf", "i3-colors.conf", "i3", "include {path} (i3 4.20 or later)"
    ),
    BundledTemplate("kitty.conf", "kitty.conf", "kitty", "include {path}"),
    BundledTemplate("mako.conf", "mako.conf", "mako", "include={path}"),
    BundledTemplate(
        "neovim-colors.lua",
        "nvim/colors/colorice.lua",
        "nvim",
        'vim.opt.rtp:append("{root}/nvim"); vim.cmd.colorscheme("colorice")',
    ),
    BundledTemplate(
        "picom-colors.conf",
        "picom-colors.conf",
        "picom",
        '@include "{path}" (and remove your own shadow-color line)',
    ),
    BundledTemplate(
        "polybar-colors.ini", "polybar-colors.ini", "polybar", "include-file = {path}"
    ),
    BundledTemplate(
        "rofi-colors.rasi",
        "rofi-colors.rasi",
        "rofi",
        '@import "{path}" (in your rofi theme)',
    ),
    BundledTemplate("sway-colors.conf", "sway-colors.conf", "sway", "include {path}"),
    BundledTemplate("swaylock.conf", "swaylock.conf", "swaylock", "swaylock -C {path}"),
    BundledTemplate(
        "vim-colors.vim",
        "vim/colors/colorice.vim",
        "vim",
        "set rtp+={root}/vim | colorscheme colorice"
        " (with airline: let g:airline_theme = 'colorice')",
    ),
    BundledTemplate(
        "waybar-colors.css",
        "waybar-colors.css",
        "waybar",
        '@import "{path}"; (at the top of style.css)',
    ),
    BundledTemplate(
        "wezterm-colors.lua",
        "wezterm-colors.lua",
        "wezterm",
        'package.path = package.path .. ";{root}/?.lua";'
        ' config.colors = require("wezterm-colors").colors',
    ),
    BundledTemplate("xresources", "xresources", "xrdb", "xrdb -merge {path}"),
    BundledTemplate(
        "zellij-theme.kdl",
        "zellij/colorice.kdl",
        "zellij",
        'theme_dir "{root}/zellij"; theme "colorice"',
    ),
)

# These rewrite a program's whole config, so only a [[templates]] entry renders them.
ENTRY_ONLY: frozenset[str] = frozenset({"cava.conf", "dunst.conf", "picom.conf"})


@functools.cache
def packaged_templates() -> dict[str, Traversable]:
    """The packaged template files by file name."""
    root = importlib.resources.files("colorice.data.templates")
    return {entry.name: entry for entry in root.iterdir() if entry.is_file()}
