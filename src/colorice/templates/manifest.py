"""The bundled templates that --apply renders, and where each one lands.

Every bundled template is either a row here or entry-only. A row's rendered
path is relative to the rendered folder, with forward slashes.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class BundledTemplate:
    """A bundled template and the path of its rendered file."""

    template: str
    rendered: str


BUNDLED_TEMPLATES: tuple[BundledTemplate, ...] = (
    BundledTemplate("airline-theme.vim", "vim/autoload/airline/themes/colorice.vim"),
    BundledTemplate("alacritty.toml", "alacritty.toml"),
    BundledTemplate("cava-theme", "cava-theme"),
    BundledTemplate("colors.sh", "colors.sh"),
    BundledTemplate("dunst-colors.conf", "dunst-colors.conf"),
    BundledTemplate("foot.ini", "foot.ini"),
    BundledTemplate("ghostty", "ghostty"),
    BundledTemplate("hyprland-colors.conf", "hyprland-colors.conf"),
    BundledTemplate("hyprland-colors.lua", "hyprland-colors.lua"),
    BundledTemplate("i3-colors.conf", "i3-colors.conf"),
    BundledTemplate("kitty.conf", "kitty.conf"),
    BundledTemplate("mako.conf", "mako.conf"),
    BundledTemplate("neovim-colors.lua", "nvim/colors/colorice.lua"),
    BundledTemplate("picom-colors.conf", "picom-colors.conf"),
    BundledTemplate("polybar-colors.ini", "polybar-colors.ini"),
    BundledTemplate("rofi-colors.rasi", "rofi-colors.rasi"),
    BundledTemplate("sway-colors.conf", "sway-colors.conf"),
    BundledTemplate("swaylock.conf", "swaylock.conf"),
    BundledTemplate("vim-colors.vim", "vim/colors/colorice.vim"),
    BundledTemplate("waybar-colors.css", "waybar-colors.css"),
    BundledTemplate("wezterm-colors.lua", "wezterm-colors.lua"),
    BundledTemplate("xresources", "xresources"),
    BundledTemplate("zellij-theme.kdl", "zellij/colorice.kdl"),
)

# These rewrite a program's whole config, so only a [[templates]] entry renders them.
ENTRY_ONLY: frozenset[str] = frozenset({"cava.conf", "dunst.conf", "picom.conf"})
