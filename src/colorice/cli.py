"""CLI interface for colorice: parse the arguments, then run one mode.

pipeline, palette, moods, display and templates.applicator load numpy, and
pipeline also Pillow and scikit-learn (scikit-image follows when the
image's extraction is not in the cache). They are imported inside the
functions that need them, so --help, --version, --init and the checks on
arguments, config and paths run without them. --list-moods does load numpy,
which moods.py imports. The modules imported at the top are the standard
library and colorice modules that load none of these packages.
"""

import argparse
import os
import sys
from collections.abc import Mapping
from typing import TYPE_CHECKING

from colorice import __version__
from colorice.config import (
    MODE_CHOICES,
    STRENGTH_RANGE,
    ColoriceConfig,
    Overrides,
    load_config,
    load_starter_config,
    read_strength,
)
from colorice.init_templates import install_default_config, install_default_templates
from colorice.messages import fail, kept_backup, status, warn
from colorice.paths import (
    default_config_path,
    default_output_path,
    default_template_dir,
)
from colorice.picker import pick_image
from colorice.scheme import ColorScheme

if TYPE_CHECKING:
    from colorice.pipeline import Options

# A shell gives a command ended by a fatal signal the status 128 + its number;
# SIGINT, sent by Ctrl-C, is 2.
_INTERRUPTED_STATUS = 130


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="colorice",
        description="Generate terminal color schemes from wallpaper images.",
    )
    _add_scheme_arguments(parser)
    _add_settings(parser)
    _add_switches(parser)
    _add_apply_arguments(parser)
    _add_exit_arguments(parser)
    return parser


def _add_scheme_arguments(parser: argparse.ArgumentParser) -> None:
    """The image or scheme file to read, and where the scheme is saved."""
    parser.add_argument(
        "image",
        nargs="?",
        default=None,
        help="Path to wallpaper image (PNG, JPG, WEBP), or a folder to pick a random "
        "image from",
    )
    # The shell leaves ~ alone in --output=~/x.json, so these two paths are
    # expanded here, once; "-" stays "-".
    parser.add_argument(
        "-o",
        "--output",
        default=default_output_path(),
        type=os.path.expanduser,
        help=f"Output JSON path (default: {default_output_path()})",
    )
    parser.add_argument(
        "--scheme",
        metavar="FILE",
        type=os.path.expanduser,
        help="Use the scheme in FILE, such as a copy of colors.json or a pywal "
        "colors.json, instead of an image",
    )


def _strength(text: str) -> float:
    """The --strength value; anything outside STRENGTH_RANGE is a usage error."""
    try:
        strength = read_strength(float(text))
    except ValueError:
        strength = None
    if strength is None:
        raise argparse.ArgumentTypeError(f"must be {STRENGTH_RANGE}, not {text!r}")
    return strength


def _add_settings(parser: argparse.ArgumentParser) -> None:
    """The run settings that take a value."""
    # Run settings default to None, "not given": config.toml [defaults] and then
    # pipeline.Options supply the rest.
    parser.add_argument(
        "-m",
        "--moods",
        help="Comma-separated mood names (default: vibrant,muted,warm,cool, or "
        "moods under [defaults] in config.toml)",
    )
    # An internal detail, so --help does not show it.
    parser.add_argument("-c", "--colors", type=int, help=argparse.SUPPRESS)
    parser.add_argument(
        "--min-contrast",
        type=float,
        help="Foreground/background contrast ratio target (default: 7.0, "
        "WCAG AAA, or min_contrast under [defaults] in config.toml). "
        "Applied at full value to the foreground (color7/15). "
        "Colored slots (color1-6, brights) use min(this, 4.5) — values "
        "above 4.5 don't push colored slots higher because that washes out "
        "chroma; values below 4.5 are honoured.",
    )
    parser.add_argument(
        "--mode",
        choices=MODE_CHOICES,
        help="Theme to generate; auto picks light for a bright wallpaper and "
        "dark for any other (default: dark, or mode under [defaults] in "
        "config.toml)",
    )
    parser.add_argument(
        "--strength",
        metavar="N",
        type=_strength,
        help="How far color1-6 go toward their ANSI hues, from 0, where each keeps "
        "the hue of its wallpaper color, to 1, where red is red and green is green "
        "(default: 0, or strength under [defaults] in config.toml)",
    )


def _add_switches(parser: argparse.ArgumentParser) -> None:
    """The switches that shape the run and its output."""
    parser.add_argument(
        "--no-preview", action="store_true", help="Skip preview, output first palette"
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Print no status lines, per-app lines or dry-run listing, and use the "
        "first palette without asking",
    )
    # Still accepted, so an older command that has one keeps working. --light
    # means --mode light and --semantic --strength 1; --segment does nothing, as
    # every run uses the image's regions.
    parser.add_argument("--light", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--semantic", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--segment", action="store_true", help=argparse.SUPPRESS)


def _add_apply_arguments(parser: argparse.ArgumentParser) -> None:
    """Rendering the templates and running the hooks."""
    parser.add_argument(
        "-a",
        "--apply",
        action="store_true",
        help="Write color files into existing app config folders, render "
        "[[templates]] entries, run hooks",
    )
    parser.add_argument(
        "--config",
        default=None,
        help=f"Path to config.toml (default: {default_config_path()})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Save and apply nothing; list each file and its line, or why a "
        "template is skipped, and the hooks",
    )
    parser.add_argument("--no-hooks", action="store_true", help="Skip post-apply hooks")


def _add_exit_arguments(parser: argparse.ArgumentParser) -> None:
    """The options that do one thing and exit."""
    parser.add_argument(
        "--list-moods", action="store_true", help="List available mood names and exit"
    )
    parser.add_argument(
        "--init",
        action="store_true",
        help="Install the starter config.toml and copies of the bundled templates "
        "in their default folders, then exit",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="With --init: overwrite existing config and templates with bundled defaults",
    )
    parser.add_argument(
        "-v", "--version", action="version", version=f"colorice {__version__}"
    )


def main(argv: list[str] | None = None) -> None:
    """Run the command line; Ctrl-C exits with status 130 and no traceback."""
    try:
        _run(argv)
    except KeyboardInterrupt:
        # Only a line break, so the shell prompt starts on a new line.
        print(file=sys.stderr)
        sys.exit(_INTERRUPTED_STATUS)


def _run(argv: list[str] | None) -> None:
    """Parse argv and run the mode it asks for."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.list_moods:
        _list_moods()
        return
    if args.init:
        _init(force=args.force, quiet=args.quiet)
        return
    if args.image is not None and args.scheme is not None:
        parser.error("use either an image or --scheme, not both")
    if args.image is None and args.scheme is None and not (args.apply or args.dry_run):
        parser.error("image is required unless --scheme, --apply or --dry-run is used")

    no_config_file = _no_config_file(args)
    # Read before any work, so a broken config stops the run before extraction.
    config = _load_config(args, no_config_file)
    if args.scheme is not None:
        scheme = _use_scheme_file(args)
    elif args.image is None:
        scheme = _saved_scheme(args)
    else:
        scheme = _run_image(parser, config, args)
    if args.apply or args.dry_run:
        _apply_templates(scheme, config, args, no_config_file)


def _list_moods() -> None:
    """Print the mood names, one per line."""
    from colorice.moods import MoodRegistry

    for name in MoodRegistry.list_names():
        print(name)


def _init(force: bool, quiet: bool) -> None:
    """Install the starter config and the bundled templates; with force, ask first."""
    template_dir = default_template_dir()
    if force:
        print(
            "This will overwrite your config.toml and all templates in "
            f"{template_dir} with the bundled defaults."
        )
        try:
            answer = input("Continue? [y/N] ")
        except EOFError:
            # No answer counts as no; end the question's line before "Aborted.".
            print()
            answer = ""
        if answer.strip().lower() != "y":
            print("Aborted.")
            return
    install_default_config(default_config_path(), quiet=quiet, force=force)
    install_default_templates(template_dir, quiet=quiet, force=force)


def _no_config_file(args: argparse.Namespace) -> bool:
    """True when no --config was given and nothing exists at the default path."""
    return args.config is None and not os.path.exists(default_config_path())


def _load_config(args: argparse.Namespace, no_config_file: bool) -> ColoriceConfig:
    """The run's config: --config, else the default file, else the starter config.

    Exits with an error line when the config cannot be used.
    """
    try:
        return load_starter_config() if no_config_file else load_config(args.config)
    except ValueError as e:
        fail(str(e))


def _use_scheme_file(args: argparse.Namespace) -> ColorScheme:
    """The scheme in the --scheme file, saved: no preview, no selection."""
    scheme = _load_scheme(args.scheme)
    _save(scheme, args)
    return scheme


def _saved_scheme(args: argparse.Namespace) -> ColorScheme:
    """The scheme saved at the -o path; exits when there is none."""
    if not os.path.isfile(args.output):
        fail(f"No scheme found at {args.output}. Generate one first.")
    scheme = _load_scheme(args.output)
    status(f"Loaded scheme from {args.output}", args.quiet)
    return scheme


def _run_image(
    parser: argparse.ArgumentParser, config: ColoriceConfig, args: argparse.Namespace
) -> ColorScheme:
    """The scheme chosen from the image's moods, saved."""
    if args.colors is not None and (args.colors < 3 or args.colors > 16):
        parser.error("--colors must be between 3 and 16")
    image = _image_path(args)
    # The heavy work begins here: pipeline loads numpy, Pillow and scikit-learn.
    from colorice.pipeline import resolve_options

    options = resolve_options(_given_options(args), config.defaults)
    schemes = _generate(image, options, config.overrides, args.quiet)
    if args.no_preview or args.quiet:
        selected = schemes[0]
    else:
        from colorice.display import interactive_select

        selected = interactive_select(schemes)
    if not args.quiet:
        _report_palette(selected.colors, config.overrides.colors, options.min_contrast)
    # Lines about the extraction came first, so an empty line sets this one apart.
    _save(selected, args, blank_before=True)
    return selected


def _report_palette(
    colors: list[str], pinned: Mapping[int, str], min_contrast: float
) -> None:
    """Name the colors that are hard to tell apart, or give the one reason for all.

    The reason is a pinned background with no room for readable colors, or a
    wallpaper with little or no color. Then name the pinned colors that are hard to read.
    """
    from colorice.palette import (
        background_warning,
        is_gray_palette,
        is_mostly_gray_palette,
        pin_warnings,
        validate_palette,
    )

    warnings = []
    no_room = background_warning(pinned, min_contrast=min_contrast)
    if no_room is not None:
        warnings.append(no_room)
    elif is_gray_palette(colors, pinned):
        # 16 grays have little room between them, so many are always similar.
        status(
            "Note: this wallpaper has no color, so the palette is gray. "
            "Use --strength to add color.",
            quiet=False,
        )
    elif is_mostly_gray_palette(colors, pinned):
        status(
            "Note: this wallpaper has little color, so most of the palette is gray. "
            "Use --strength to add color.",
            quiet=False,
        )
    else:
        warnings += validate_palette(colors, pinned=pinned)
    warnings += pin_warnings(colors, pinned, min_contrast=min_contrast)
    for warning in warnings:
        print(warning, file=sys.stderr)


def _image_path(args: argparse.Namespace) -> str:
    """The image to read, or a random one when a folder was given.

    The pick avoids the saved scheme's wallpaper. Exits when there is no image.
    """
    image = args.image
    if os.path.isdir(image):
        try:
            image = pick_image(image, avoid=_saved_wallpaper(args.output))
        except ValueError as e:
            fail(str(e))
        status(f"Picked {image}", args.quiet)
    if not os.path.isfile(image):
        fail(f"Image not found: {image}")
    return image


def _saved_wallpaper(path: str) -> str | None:
    """The wallpaper of the scheme saved at path, or None when it does not load."""
    try:
        return ColorScheme.load(path).wallpaper or None
    except ValueError:
        return None


def _generate(
    image: str, options: "Options", overrides: Overrides, quiet: bool
) -> list[ColorScheme]:
    """One scheme per mood for image; exits with an error line when that fails."""
    from colorice.pipeline import generate

    try:
        generated = generate(image, options, overrides)
    except ValueError as e:
        fail(str(e))
    if generated.cached:
        status(f"Using cached extraction for {image}", quiet)
    else:
        status(f"Extracted colors from {image}", quiet)
    # With a pinned background there was nothing to pick.
    if options.mode == "auto" and overrides.background is None:
        status(f"Picked {generated.schemes[0].mode} mode", quiet)
    return generated.schemes


def _given_options(args: argparse.Namespace) -> dict[str, object]:
    """The run settings from the command line, by pipeline.Options field name.

    One that was not given is left out. --mode wins over --light, and --strength
    over --semantic.
    """
    moods = (
        None if args.moods is None else tuple(m.strip() for m in args.moods.split(","))
    )
    strength = args.strength
    if strength is None and args.semantic:
        strength = 1.0
    settings = {
        "moods": moods,
        "n_colors": args.colors,
        "min_contrast": args.min_contrast,
        "mode": args.mode or ("light" if args.light else None),
        "strength": strength,
    }
    return {name: value for name, value in settings.items() if value is not None}


def _load_scheme(path: str) -> ColorScheme:
    """The scheme in the file at path; exits with an error line when it does not load."""
    try:
        return ColorScheme.load(path)
    except ValueError as e:
        fail(str(e))


def _save(
    scheme: ColorScheme, args: argparse.Namespace, *, blank_before: bool = False
) -> None:
    """Save scheme at the -o path, unless --dry-run; exits when it cannot be written."""
    if args.dry_run:
        return
    try:
        result = scheme.write(args.output)
    except OSError as e:
        fail(f"Cannot write {args.output}: {e.strerror}")
    if result is None:
        # The JSON went to stdout: there is no file to name.
        return
    status(f"Scheme written to {args.output}", args.quiet, blank_before=blank_before)
    if result.backup is not None:
        kept_backup(args.output, result.backup, args.quiet)


def _apply_templates(
    scheme: ColorScheme,
    config: ColoriceConfig,
    args: argparse.Namespace,
    no_config_file: bool,
) -> None:
    """Render the bundled templates and the configured entries with scheme.

    With no config file, a real apply first writes the starter config to the
    default path. An existing config file is never changed.
    """
    from colorice.templates.applicator import apply_all_templates

    if no_config_file and not args.dry_run:
        _create_starter_config(args.quiet)
    apply_all_templates(
        scheme,
        config,
        dry_run=args.dry_run,
        no_hooks=args.no_hooks,
        quiet=args.quiet,
    )


def _create_starter_config(quiet: bool) -> None:
    """Write the starter config to the default path and say so; warn when that fails."""
    path = default_config_path()
    try:
        created = install_default_config(path, quiet=True)
    except OSError as e:
        warn(f"could not create {path}: {e}")
        return
    if created:
        status(f"Created {path}", quiet)
