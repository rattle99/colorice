"""CLI interface for colorice.

Heavy modules (numpy, PIL, scikit-image, scikit-learn via pipeline/palette/
moods/scheme/display) are imported lazily inside the functions that need
them. Cheap top-level imports keep `--version`, `--list-moods`, and
`--init` near-instant. This is a recognised CLI pattern (pip, click, jupyter
all do the same) and Python's sys.modules cache means the per-call cost is
negligible after the first import.
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import TYPE_CHECKING

from colorice import __version__
from colorice.paths import default_config_path, default_output_path
from colorice.picker import pick_image

if TYPE_CHECKING:
    from colorice.config import ColoriceConfig
    from colorice.scheme import ColorScheme


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="colorice",
        description="Generate terminal color schemes from wallpaper images.",
    )
    parser.add_argument(
        "image",
        nargs="?",
        default=None,
        help="Path to wallpaper image (PNG, JPG, WEBP), or a folder to pick a random "
        "image from",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=default_output_path(),
        help=f"Output JSON path (default: {default_output_path()})",
    )
    parser.add_argument(
        "--scheme",
        metavar="FILE",
        help="Use the scheme in FILE, such as a copy of colors.json or a pywal "
        "colors.json, instead of an image",
    )
    # Run settings default to None, "not given": config.toml [defaults] and then
    # pipeline.Options supply the rest.
    parser.add_argument(
        "-m",
        "--moods",
        help="Comma-separated mood names (default: vibrant,muted,warm,cool, or "
        "moods under [defaults] in config.toml)",
    )
    parser.add_argument(
        "-c",
        "--colors",
        type=int,
        help="Number of dominant colors to extract (3-16, default: 8)",
    )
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
        "--semantic",
        action="store_true",
        help="Semantic mode — enforce ANSI color name conventions (red looks red, etc.)",
    )
    parser.add_argument(
        "--no-preview",
        action="store_true",
        help="Skip preview, output first palette",
    )
    parser.add_argument(
        "--light",
        action="store_true",
        help="Generate light theme",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Suppress preview output",
    )
    parser.add_argument(
        "--segment",
        action="store_true",
        help="Use Felzenszwalb segmentation for region-aware extraction",
    )
    parser.add_argument(
        "-a",
        "--apply",
        action="store_true",
        help="Render the bundled templates and any [[templates]] entries, then run hooks",
    )
    parser.add_argument(
        "--config",
        default=None,
        help=f"Path to config.toml (default: {default_config_path()})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview template output without writing files",
    )
    parser.add_argument(
        "--no-hooks",
        action="store_true",
        help="Skip post-apply hooks",
    )
    parser.add_argument(
        "--list-moods",
        action="store_true",
        help="List available mood names and exit",
    )
    parser.add_argument(
        "--init",
        action="store_true",
        help="Install default templates to the template directory and exit",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="With --init: overwrite existing config and templates with bundled defaults",
    )
    parser.add_argument(
        "-v",
        "--version",
        action="version",
        version=f"colorice {__version__}",
    )
    return parser


def _load_scheme(path: str) -> ColorScheme:
    """The scheme in the file at path; exits with an error line when it does not load."""
    from colorice.scheme import ColorScheme

    try:
        return ColorScheme.load(path)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


def _save_and_apply(
    scheme: ColorScheme, config: ColoriceConfig, args: argparse.Namespace
) -> None:
    """Save scheme at the -o path unless --dry-run; render it with --apply or --dry-run."""
    if not args.dry_run:
        result = scheme.write(args.output)

        if not args.quiet:
            print(f"\n  Scheme written to {args.output}", file=sys.stderr)
            if result is not None and result.backup is not None:
                print(
                    f"  Kept the previous {args.output} as {result.backup}",
                    file=sys.stderr,
                )

    if args.apply or args.dry_run:
        _apply_templates(scheme, config, args)


def _apply_templates(
    scheme: ColorScheme, config: ColoriceConfig, args: argparse.Namespace
) -> None:
    """Render the bundled templates and the configured entries with scheme.

    With no config file, a real apply first writes the starter config to the
    default path. An existing config file is never changed.
    """
    from colorice.templates.applicator import apply_all_templates

    if not args.dry_run and _no_config_file(args):
        _create_starter_config(default_config_path(), args.quiet)
    apply_all_templates(
        scheme,
        config,
        dry_run=args.dry_run,
        no_hooks=args.no_hooks,
        quiet=args.quiet,
    )


def _load_config(args: argparse.Namespace) -> ColoriceConfig:
    """The run's config: --config, else the default file, else the starter config.

    Exits with an error line when the config cannot be used.
    """
    from colorice.config import load_config, load_starter_config

    try:
        if _no_config_file(args):
            return load_starter_config()
        return load_config(args.config)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


def _no_config_file(args: argparse.Namespace) -> bool:
    """True when no --config was given and nothing exists at the default path."""
    return args.config is None and not os.path.exists(default_config_path())


def _given_options(args: argparse.Namespace) -> dict[str, object]:
    """The run settings from the command line, by pipeline.Options field name.

    A value flag that was not given is left out; the switches are always
    included, since [defaults] has none of them.
    """
    moods = (
        None if args.moods is None else tuple(m.strip() for m in args.moods.split(","))
    )
    settings = {
        "moods": moods,
        "n_colors": args.colors,
        "min_contrast": args.min_contrast,
        "light": args.light,
        "semantic": args.semantic,
        "segment": args.segment,
    }
    return {name: value for name, value in settings.items() if value is not None}


def _create_starter_config(path: str, quiet: bool) -> None:
    """Write the starter config to path and say so; warn when it cannot be written."""
    from colorice.init_templates import install_default_config

    try:
        created = install_default_config(quiet=True)
    except OSError as e:
        print(f"  Warning: could not create {path}: {e}", file=sys.stderr)
        return
    if created and not quiet:
        print(f"  Created {path}", file=sys.stderr)


def _pick_from_folder(folder: str, scheme_path: str, quiet: bool) -> str:
    """A random image from folder other than the saved scheme's; exit when there is none."""
    try:
        image = pick_image(folder, avoid=_saved_wallpaper(scheme_path))
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    if not quiet:
        print(f"  Picked {image}", file=sys.stderr)
    return image


def _saved_wallpaper(path: str) -> str | None:
    """The wallpaper of the scheme saved at path, or None when it does not load."""
    from colorice.scheme import ColorScheme

    try:
        return ColorScheme.load(path).wallpaper or None
    except ValueError:
        return None


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    # List moods and exit
    if args.list_moods:
        from colorice.moods import MoodRegistry

        for name in MoodRegistry.list_names():
            print(name)
        return

    # Install default config and templates, then exit
    if args.init:
        from colorice.init_templates import (
            install_default_config,
            install_default_templates,
        )
        from colorice.paths import default_template_dir

        force = args.force
        if force:
            print(
                "This will overwrite your config.toml and all templates in "
                f"{default_template_dir()} with the bundled defaults."
            )
            answer = input("Continue? [y/N] ").strip().lower()
            if answer != "y":
                print("Aborted.")
                return

        install_default_config(quiet=args.quiet, force=force)
        install_default_templates(default_template_dir(), quiet=args.quiet, force=force)
        return

    if args.image is not None and args.scheme is not None:
        parser.error("use either an image or --scheme, not both")
    if args.image is None and args.scheme is None and not (args.apply or args.dry_run):
        parser.error("image is required unless --scheme, --apply or --dry-run is used")

    # Read before any work, so a broken config stops the run before extraction.
    config = _load_config(args)

    # The scheme in the file stands in for a generated one: no preview, no selection.
    if args.scheme is not None:
        _save_and_apply(_load_scheme(args.scheme), config, args)
        return

    # Apply-only mode: no image, load existing scheme
    if args.image is None:
        output_path = os.path.expanduser(args.output)
        if not os.path.isfile(output_path):
            print(
                f"Error: No scheme found at {output_path}. Generate one first.",
                file=sys.stderr,
            )
            sys.exit(1)

        selected = _load_scheme(output_path)
        if not args.quiet:
            print(f"  Loaded scheme from {output_path}", file=sys.stderr)
        _apply_templates(selected, config, args)
        return

    # Validate color count
    if args.colors is not None and (args.colors < 3 or args.colors > 16):
        parser.error("--colors must be between 3 and 16")

    # Validate image path; a folder stands for a random image in it
    image = args.image
    if os.path.isdir(image):
        image = _pick_from_folder(image, args.output, args.quiet)
    if not os.path.isfile(image):
        print(f"Error: Image not found: {image}", file=sys.stderr)
        sys.exit(1)

    # Heavy work begins here — bring in the modules that pull numpy/PIL/sklearn.
    from colorice.pipeline import generate, resolve_options

    options = resolve_options(_given_options(args), config.defaults)
    try:
        generated = generate(image, options)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    if not args.quiet:
        if generated.cached:
            print(f"  Using cached extraction for {image}", file=sys.stderr)
        else:
            print(f"  Extracted colors from {image}", file=sys.stderr)
    schemes = generated.schemes

    # Select palette
    if args.no_preview or args.quiet:
        selected = schemes[0]
    else:
        from colorice.display import interactive_select

        selected = interactive_select(schemes)

    # Validate palette
    if not args.quiet:
        from colorice.palette import validate_palette

        warnings = validate_palette(selected.colors)
        for w in warnings:
            print(w, file=sys.stderr)

    _save_and_apply(selected, config, args)
