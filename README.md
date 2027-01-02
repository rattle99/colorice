# Colorice

[![PyPI](https://img.shields.io/pypi/v/colorice?style=for-the-badge&logo=pypi&logoColor=white&color=bd93f9)](https://pypi.org/project/colorice/)
[![Python](https://img.shields.io/pypi/pyversions/colorice?style=for-the-badge&logo=python&logoColor=white&color=bd93f9)](https://pypi.org/project/colorice/)
[![License](https://img.shields.io/badge/license-GPL--3.0-bd93f9?style=for-the-badge)](LICENSE)

**A modern alternative to pywal — wallpaper-driven Linux desktop themes, perceptually accurate.**

- Color extraction in **Oklab** (perceptually uniform), not RGB/HSL: equal numeric steps actually look equal, so palettes feel harmonious
- **WCAG contrast enforcement**: aims for 7:1 on text and 4.5:1 on colors against the background, adjustable with `--min-contrast`
- **Pywal-style templates**: the same `{color0}` placeholders, with a few differences listed under [Template system](#template-system)
- **Oklab manipulation filters**: derive shades inside templates with `{color4.lighten_20}`, `.darken_15`, `.saturate_10`
- **26 bundled templates** (kitty, alacritty, hyprland, sway, i3, polybar, waybar, dunst, mako, rofi, swaylock, zellij, neovim, vim, cava, ...), and [reload hooks](#hooks) in the starter config, so running apps that load their file pick up the new colours after `--apply`

### 📸 In Action
<p align="center">
  <img width="99%" alt="Wallpaper on the left and a desktop themed by colorice on the right — kitty, neovim, polybar all matching the wallpaper's palette" src="https://github.com/user-attachments/assets/39fe3af7-aea9-4107-b697-b3ec0b3cb5e2" />
</p>
<br><br>

<details>
  <summary>More Examples! ✨ </summary>

  <p align="center">
    <img width="49%" alt="Desktop themed by colorice — example 3" src="https://github.com/user-attachments/assets/d1a260b9-b547-4fe6-97c7-5c6243deb82b" />
    <img width="49%" alt="Desktop themed by colorice — example 1" src="https://github.com/user-attachments/assets/cc4babb2-9e72-4a1a-a45c-c539d9617de9" />
  </p>

  <p align="center">
    <img width="49%" alt="Desktop themed by colorice — example 4" src="https://github.com/user-attachments/assets/fdabeb25-ac64-483e-9bdd-8eebec100fb4" />
    <img width="49%" alt="Desktop themed by colorice — example 2" src="https://github.com/user-attachments/assets/9f8480f9-303e-422f-b470-34b2f4d26154" />
  </p>
  <p align="center"><em>From image → a complete desktop theme</em></p>
  <br><br>

  <p align="center">
    <img width="49%" alt="Theme generated from a mostly monochrome image, foreground still legible" src="https://github.com/user-attachments/assets/74c87089-565d-4318-9ae6-7eae472851b5" />
    <img width="49%" alt="Theme generated from a flat-tone image, foreground still legible" src="https://github.com/user-attachments/assets/a1483904-12a7-4f7c-b3ae-ca6aae8dce0f" />
  </p>
  <p align="center"><em>Respects contrast ratios even for palettes sourced from mostly monochrome or flat images.</em></p>
  <br><br>

  <p align="center">
    <img width="49%" alt="Vivid palette extracted from a richly colored wallpaper" src="https://github.com/user-attachments/assets/15af6d3e-0110-4ee5-ae5c-c51b739596e6" />
    <img width="49%" alt="Vivid palette extracted from another richly colored wallpaper" src="https://github.com/user-attachments/assets/d01bc890-d2d2-4f92-91b4-9dfc4e3e5733" />
  </p>
  <p align="center"><em>Picks a rich variety of colours for your palette given a rich and vibrant image.</em></p>
  <br><br>
</details>

## How it compares

| Feature | colorice | pywal16 | wallust | matugen | hellwal |
|---|---|---|---|---|---|
| Color space | Oklab | RGB / HSV, by backend | LCH (v3) | HCT (Material) | RGB median cut; optional OKLab mode |
| Contrast | On by default: aims for 7:1 text and 4.5:1 colors, adjustable | Opt-in `--contrast` | Opt-in, fixed 4.5:1 | Built into Material roles, adjustable level | Opt-in |
| Template style | pywal-style | pywal | Jinja2 or pywal | Own engine | Own syntax |
| Color changes in templates | Oklab filters | RGB / HLS functions | sRGB / HSV filters | HSL and Material filters | HSL / RGB operations |
| Variants | 4 moods, picked side by side | 16-color shading methods | Palette types | 9 scheme types | Mode flags |

`pip install pywal` now installs pywal16; the original pywal is archived.

## Install

Requires Python 3.11+. Developed and tested on Linux. The core (extract, template, write) also runs on macOS; Windows is untested. The bundled templates target Linux window managers, terminals and editors; you can write your own templates for anything else.

```bash
pipx install colorice
```

Or with pip:

```bash
pip install colorice
```

Upgrade later:

```bash
pipx upgrade colorice
```

Run `colorice --help` for the full flag list.

## Quick start

> **Coming from pywal?** As with pywal, you add a line to the config of each app one time. But colorice writes the file for each app into the config folder of that app, so this line is short and local. Templates use the same `{color0}` placeholders; a few modifiers differ, see [Template system](#template-system).

**1. Generate and apply**

```bash
colorice ~/wallpapers/example.jpg --apply
```

This command does these steps:

- colorice extracts the colors from the image.
- colorice shows 4 palettes, and you select one.
- colorice saves the scheme.
- For each app that has a config folder, colorice writes the colors into a file in that folder, for example `~/.config/kitty/colorice.conf`.
- colorice writes `colors.sh` and `colors.Xresources` into `~/.local/share/colorice/`.

colorice does not change the other files in a config folder, and it does not make a config folder for an app. If the folder has a file with the same name before colorice first writes there, colorice keeps a copy of it in `~/.local/share/colorice/backups/`.

The first time, it also writes a starter `~/.config/colorice/config.toml` that holds the [reload hooks](#hooks).

**2. Point each app at its file, once**

The first time colorice writes the file for an app, it shows the line to add to the config of that app. For example:

```
kitty  include colorice.conf
nvim   vim.cmd.colorscheme("colorice")
sway   include colorice-colors.conf
```

Add each line to the config of its app.

`colorice --apply --dry-run` lists every bundled template. For each template, it shows one of these:

- the path of the file, and the line to add, if there is one
- `skipped: no folder`, if the config folder of the app does not exist
- `skipped: rendered by your entry`, if one of your `[[templates]]` entries renders the template

**3. Run it again whenever the wallpaper changes**

Each run rewrites the rendered files at the same paths, so the lines you added keep working. The starter hooks then reload kitty, Hyprland, i3, sway, waybar, polybar, picom, dunst, mako and cava when they are running, so those apps pick up the new colours. `colorice --apply` re-applies the saved scheme without extracting again.

To keep a scheme you like, copy `~/.local/share/colorice/colors.json` somewhere else; `colorice --scheme <copy> --apply` makes it the saved scheme again and applies it. You can also use a pywal `colors.json`. For this file, the background and the foreground come from the 16 colors, and the cursor comes from the `special` colors. If the file gives no cursor, the cursor is `color4`. A scheme whose wallpaper path holds a control character or a line break is refused.

The colorice files stay separate from the files of each app. In most apps, the only change in the config is the short line that loads the colorice file. If you remove colorice, each app keeps its last colors, because the colorice file stays in the config folder.

Each file that colorice writes into a config folder by default has `colorice` in its name. To find these files, search for this name. If a config folder is in a dotfiles repository, add `*colorice*` to the ignore file of that repository. If that repository also contains your `~/.config/colorice` folder, add `!colorice/` on the next line.

### Customizing

`colorice --init` copies the bundled templates into `~/.config/colorice/templates/` and a starter `config.toml` into `~/.config/colorice/`, for editing. A copy in your template folder, `~/.config/colorice/templates/` unless you set another, is rendered instead of the bundled template; delete it to go back to the bundled one. `--init` always copies into `~/.config/colorice/templates/`, so if you set `template_dir` under `[general]` to another folder, move the copies there. `[[templates]]` entries in `config.toml` render a template to a path of your choice, see [Template system](#template-system).

A `[[templates]]` entry whose `input` is a bundled template replaces the default output path of that template. A file that an earlier run wrote to the default output path stays there until you delete it.

- These versions of dunst, cava and picom can load a file that sets only the colors:
  - dunst 1.8.0 or later: add nothing. dunst reads the file from its `dunstrc.d` folder.
  - cava 0.10.6 or later: add `theme = 'colorice'` under `[color]` in the config of cava.
  - picom 9 or later: add `@include "colorice-colors.conf"` to the config of picom. Then remove your own `shadow-color` line. If your picom config is `~/.config/picom.conf`, colorice shows `skipped: no folder`. In this case, use a `[[templates]]` entry for `picom-colors.conf`.

  For older versions, use the whole-config template `dunst.conf`, `cava.conf` or `picom.conf` in a `[[templates]]` entry. With this template, colorice replaces the full config of the app.

## One-keybind rice refresh

```bash
colorice ~/wallpapers --apply --no-preview -q
```

Given a folder, colorice picks a random PNG, JPG or WEBP image from it and its sub-folders, never the current wallpaper when there is another. Two lines in the `[hooks]` table of `config.toml` set the wallpaper and send the notification:

```toml
[hooks]
wallpaper = "swww img {wallpaper}"    # on X11: "feh --bg-fill {wallpaper}"
notify    = "notify-send 'Theme refreshed' {wallpaper}"
```

Bind the command to `Mod+W` in your WM config and one hotkey:
- Picks a random wallpaper from the folder
- Generates a fresh scheme
- Writes the new colors into the config folder of each app (kitty, hyprland, neovim, polybar, dunst, cava, ...)
- Runs the hooks in `config.toml`: they reload the running apps, set the wallpaper and notify

## Examples

```bash
# Generate and interactively select a scheme
colorice ~/wallpapers/sunset.jpg

# Generate, select, and write the file for each app
colorice ~/wallpapers/sunset.jpg --apply

# Pick a random image from a folder, then generate and select as above
colorice ~/wallpapers

# Quiet mode, pipe JSON to stdout
colorice ~/wallpapers/ocean.png -q -o -

# Light theme with specific moods
colorice wallpaper.jpg --mode light -m vibrant,cool

# Let colorice select the dark or the light theme for the wallpaper
colorice wallpaper.jpg --mode auto

# Make the red slot more red, the green slot more green, and so on
colorice wallpaper.jpg --strength 0.5

# Re-apply existing scheme to templates (no image needed)
colorice --apply

# Bring back a scheme you kept (a copy of colors.json, or a pywal one) and apply it
colorice --scheme ~/schemes/sunset.json --apply

# Preview template output without writing
colorice wallpaper.jpg --dry-run --apply
```

## Template system

Colorice includes a pywal-style template engine. Templates use the placeholders `{color0}` to `{color15}`, `{background}`, `{foreground}`, `{cursor}`, `{wallpaper}` and `{mode}` (`dark` or `light`), and your values from `[variables]` (see [Variables](#variables)).

Edit `~/.config/colorice/config.toml` to map templates to output paths:

```toml
[[templates]]
name = "kitty"
input = "kitty.conf"                              # file in ~/.config/colorice/templates/ or a bundled template name
output = "~/.config/kitty/current-theme.conf"     # absolute path where the rendered file goes
```

An entry may also have a `hook`, a shell command run once every file is written; see [Hooks](#hooks).

Paths in `config.toml` (`template_dir` under `[general]`, `input` and `output`) expand `~` and environment variables written `$VAR` or `${VAR}`, so one config can serve machines with different folders; a variable that is not set is an error.

The first time colorice is about to overwrite a file outside its own folders, it keeps the previous version in `~/.local/share/colorice/backups/`.

To see the file and the line for each bundled template, run `colorice --apply --dry-run`.

### Color manipulation

Templates support Oklab color manipulation filters for deriving colors beyond the base 16:

```
{color4.lighten_20}           Increase lightness by 0.20
{color0.darken_10}            Decrease lightness by 0.10
{color1.saturate_15}          Increase chroma by 0.15
{color5.desaturate_10}        Decrease chroma by 0.10
{background.away_8}           The same as lighten_8 in a dark scheme, and as darken_8 in a light scheme
{color8.toward_15}            The same as darken_15 in a dark scheme, and as lighten_15 in a light scheme
{color4.lighten_20.strip}     Manipulation + format modifier
```

Manipulations can be chained — they apply left to right:

```
{color4.lighten_20.saturate_10.strip}
{color0.darken_10.desaturate_5}
```

Format modifiers (always last in the chain):
- `.strip` — hex without `#` (`1a2b3c`)
- `.red`, `.green`, `.blue` — integer channel value (0-255)
- `.rgb` — `rgb(26,43,60)`
- `.rgba` — `rgba(26,43,60,1.0)`

Transparency: `.alpha_N` gives the colour as `#rrggbbaa` with N percent opacity, N from 0 to 100, so `{color0.alpha_80}` gives `#1a2b3ccc`. It comes straight after the colour name or after the manipulations, as in `{color4.lighten_10.alpha_50}`. Only `.strip` may follow it: `{color0.alpha_80.strip}` gives `1a2b3ccc`. A number above 100 is an error, and the template or hook that uses it is skipped with a warning.

### Differences from pywal

- `.rgb` gives `rgb(26,43,60)` here and `26,43,60` in pywal.
- `.red`, `.green` and `.blue` give 0-255 integers here and 0-1 decimals in pywal.
- `{alpha}` is always `100` and `.rgba` always ends in `1.0`, because colorice has no alpha setting. To write a transparent colour, use `.alpha_N`, as in `{color0.alpha_80}`.
- `.xrgba`, `.alpha`, `.alpha_dec`, `.decimal`, `.octal` and the call form `.lighten(20)` are not supported; use `.lighten_20`, `.darken_20`, `.saturate_20` or `.desaturate_20`.

### Hooks

Hooks are shell commands that `--apply` runs once every file is written. They live in the `[hooks]` table of `config.toml`, one `name = "command"` per line:

```toml
[hooks]
kitty = "pkill -USR1 -x kitty || true"
wallpaper = "swww img {wallpaper}"
```

- **Order**: first the `hook` of each `[[templates]]` entry whose file was written, in entry order, then the `[hooks]` table from top to bottom.
- **Warnings**: if a hook exits with an error, colorice prints a warning. If a hook runs for more than 10 seconds, colorice also prints a warning. The `-q` option does not hide these warnings. After a warning, colorice continues with the other hooks.
- **Programs that continue to run**: a hook must exit quickly. If a hook starts a program that continues to run, the hook must put it in the background with `&`. If the hook does not do this, colorice prints a warning after 10 seconds. colorice keeps the error output of a hook in a temporary file, and a program that continues to run continues to write there. To prevent this, also send the output of that program to `/dev/null`, as in `pkill -x swaybg; swaybg -i {wallpaper} >/dev/null 2>&1 &`.
- **Placeholders**: a hook can use every template placeholder: `{wallpaper}`, `{color4}`, `{background.strip}`, `{color1.lighten_20}` and so on. colorice quotes each value for the shell, so a path with spaces or quotes stays one word; do not put quotes around a placeholder yourself. `${name}` is left to the shell, and `{{`, `}}` and any `{name}` colorice does not know stay as written.
- **Switching off**: delete the line or set it to `""`. `--no-hooks` skips every hook for one run. `--dry-run` runs none and lists each hook with its placeholders filled in.

The first `--apply` on a new install writes the starter `config.toml`, which holds ten reload hooks. Each does nothing when its app is not installed or not running. An existing `config.toml` is never changed, so if you already have one, copy the block into it:

```toml
[hooks]
kitty    = "pkill -USR1 -x kitty || true"
hyprland = "pgrep -x Hyprland >/dev/null && hyprctl reload >/dev/null 2>&1 || true"
i3       = "pgrep -x i3 >/dev/null && i3-msg reload >/dev/null 2>&1 || true"
sway     = "pgrep -x sway >/dev/null && swaymsg reload >/dev/null 2>&1 || true"
waybar   = "pkill -USR2 -x waybar || true"
polybar  = "pkill -USR1 -x polybar || true"
picom    = "pkill -USR1 -x picom || true"
# dunst 1.12 or later reloads in place; an older dunst is stopped and starts again on the next notification.
dunst    = "pgrep -x dunst >/dev/null && { dunstctl reload 2>/dev/null || pkill -x dunst; } || true"
mako     = "pgrep -x mako >/dev/null && makoctl reload >/dev/null 2>&1 || true"
cava     = "pkill -USR2 -x cava || true"
```

### Variables

The `[variables]` table of `config.toml` holds your own text, such as a font name, so you write it once and use it in several templates and hooks:

```toml
[variables]
font = "JetBrains Mono 11"

[hooks]
gtk_font = "gsettings set org.gnome.desktop.interface monospace-font-name {font}"
```

A template uses it the same way: the line `font = {font}` under `[global]` in your copy of `dunst-colors.conf` renders as `font = JetBrains Mono 11`. Every template can use a variable, bundled or your own, and so can every hook, where the value is quoted for the shell like any other placeholder.

- **Names**: letters, digits and underscores, not starting with a digit. You cannot use the names that colorice fills in: `color0` to `color15`, `background`, `foreground`, `cursor`, `wallpaper`, `mode` and `alpha`. You also cannot use `accent`, `on_accent`, `surface`, `surface_alt`, `selection`, `border`, `muted`, `error`, `warning` and `success`, because a later version will use them.
- **Values**: text, in quotes. A variable takes no modifiers, so `{font.strip}` stays as written.

### Defaults

The `[defaults]` table of `config.toml` holds options you would otherwise pass on every run:

```toml
[defaults]
moods = ["muted", "cool"]   # the palettes offered, in order, as with -m muted,cool
min_contrast = 4.5          # as with --min-contrast 4.5
mode = "auto"               # as with --mode auto
strength = 0.5              # as with --strength 0.5
```

- `moods`: a list of mood names (`colorice --list-moods` shows them). With `--no-preview` or `-q` the first one is used.
- `min_contrast`: the contrast target, a number.
- `mode`: `dark` gives a dark theme, and `light` gives a light theme. With `auto`, colorice selects the light theme when the wallpaper is bright, and the dark theme when it is not.
- `strength`: a number from `0` to `1`. With `0`, each color slot keeps the hue of the wallpaper color, and with `1`, red is red and green is green.

A flag on the command line has priority over `[defaults]`, and `[defaults]` has priority over the built-in values (`vibrant,muted,warm,cool`, `7.0`, `dark` and `0`). Any other key is an error.

### Overrides

A pinned color has the same value for every wallpaper. You give this value in the `[overrides]` table of `config.toml`:

```toml
[overrides]
background = "#000000"
cursor = "#ffcc00"
```

- **Keys**: `background`, `foreground`, `cursor`, and `color0` to `color15`. `background` is the same color as `color0`, and `foreground` is the same color as `color7`. Use only one of the two names.
- **Values**: a color in quotes, in the form `#rrggbb`.
- **Color slots**: a pinned `color1` to `color6` changes only that color, and the bright color of that slot (`color9` to `color14`) stays as colorice made it.
- **Dark or light**: with a pinned background, colorice selects the light theme when that background is bright, and the dark theme when it is not. Then `--mode` and the `mode` key of `[defaults]` have no effect.
- **Warnings**: if a pinned color, other than the cursor, is difficult to read, colorice prints a warning. With `-q`, colorice does not print this warning.
- **Scheme files**: `[overrides]` has an effect only when colorice reads an image. It does not change a scheme file that you use with `--scheme`.

## How it works

1. **Extract** - colorice groups the pixels by color in the Oklab color space (KMeans). It also divides the image into regions (Felzenszwalb) and calculates the average color of each region. From these colors, colorice selects the colors that are the most different from each other. Thus a small region with a different color stays in the palette. colorice ignores a color that covers less than 0.2% of the image. colorice keeps the result for each image in a cache.
2. **Mood transform** — adjusts chroma/lightness/hue per the selected mood (vibrant/muted/warm/cool).
3. **Assign roles** - Each color slot (red, green, yellow, blue, magenta and cyan) takes the wallpaper color with the nearest hue. colorice then changes the lightness of these colors, and if necessary their hue, until they are different from each other. colorice also makes sure that the text and the colors have sufficient contrast with the background. A wallpaper with no color gives a gray palette. A higher `--strength` adds six quiet colors. A wallpaper that is mostly gray keeps its colors in the nearest color slots, and the other color slots are gray.
4. **Apply** — renders templates with the scheme and runs post-apply hooks.

## Troubleshooting

- **Apply runs, but the apps do not change** - make sure that the config of each app has its line from step 2 of Quick start. To see these lines again, run `colorice --apply --dry-run`. If it shows `skipped: no folder` for an app, make the folder that it names. Then run `colorice --apply` again. The [reload hooks](#hooks) cover ten apps and are only in a `config.toml` that colorice created. Reload any other app yourself, or add a hook for it.
- **Hook fails for systemd-managed apps** — use `systemctl --user restart <app>` instead of `pkill <app>` (systemd will respawn it without your custom flags otherwise).
- **Color8 / comments look dim in some apps** — colorice enforces 4.5:1 against the terminal palette. Some apps bypass the terminal palette and hardcode their own colors (e.g. micro's default monokai theme uses hex values directly). Switch those apps to a colorscheme that uses ANSI named colors (e.g. `set colorscheme simple` in micro).

## File locations (XDG-compliant)

```
~/.config/colorice/
  config.toml            Defaults, hooks and template entries
  templates/             Your copies of templates

~/.local/share/colorice/
  colors.json            Generated scheme
  colors.sh              Colors for scripts to source
  colors.Xresources      Colors for xrdb -merge
  backups/               Previous versions of files colorice replaced

~/.cache/colorice/
  <hash>.json            Extraction cache
```

The colorice files for each app are in the config folder of that app, for example `~/.config/kitty/colorice.conf`.

Respects `$XDG_CONFIG_HOME`, `$XDG_DATA_HOME`, and `$XDG_CACHE_HOME`.

## Development

```bash
git clone https://github.com/rattle99/colorice.git
cd colorice
pip install -e ".[dev]"
pytest
```

Issues, feedback, and PRs welcome at https://github.com/rattle99/colorice/issues.

## License

GPL-3.0 — see [LICENSE](LICENSE).
