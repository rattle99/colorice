"""TOML configuration: run defaults, pinned colors, templates, hooks, variables."""

import importlib.resources
import os
import re
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field
from importlib.resources.abc import Traversable
from typing import Any

from colorice.paths import default_config_path, default_template_dir
from colorice.scheme import MODES, is_hex_color
from colorice.templates.names import (
    BACKGROUND_SLOT,
    COLOR_NAMES,
    RESERVED_NAMES,
    TEXT_SLOT,
)

# The modes a run can ask for; with auto the image decides.
MODE_CHOICES = (*MODES, "auto")
# The strengths a run can ask for, in words; read_strength checks one.
STRENGTH_RANGE = "a number from 0 to 1"

# $NAME or ${NAME}; a $ before anything else is not a variable.
_VARIABLE_RE = re.compile(r"\$(?:([A-Za-z_]\w*)|\{([A-Za-z_]\w*)\})", re.ASCII)

# A [variables] name: no dot, so it never reads as a name with modifiers.
_USER_VARIABLE_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


@dataclass(frozen=True)
class Defaults:
    """The [defaults] table: run settings a command-line flag overrides.

    Each field is named after its pipeline.Options field; None is not set.
    """

    moods: tuple[str, ...] | None = None
    min_contrast: float | None = None
    mode: str | None = None
    strength: float | None = None


@dataclass
class Overrides:
    """The [overrides] table: colors pinned to one value for every image.

    colors maps a slot number, 0 to 15, to its '#rrggbb' color in lowercase.
    """

    colors: dict[int, str] = field(default_factory=dict)
    cursor: str | None = None

    @property
    def background(self) -> str | None:
        return self.colors.get(BACKGROUND_SLOT)


def _mood_names(value: object) -> tuple[str, ...] | None:
    """value as mood names when it is a non-empty list of non-empty strings."""
    if (
        isinstance(value, list)
        and value
        and all(isinstance(v, str) and v for v in value)
    ):
        return tuple(value)
    return None


def _number(value: object) -> float | None:
    """value as a float when it is an integer or a float (a boolean is not)."""
    if isinstance(value, int | float) and not isinstance(value, bool):
        return float(value)
    return None


def _mode(value: object) -> str | None:
    """value itself when it is one of MODE_CHOICES."""
    return value if value in MODE_CHOICES else None


def read_strength(value: object) -> float | None:
    """value as a float when it is in STRENGTH_RANGE."""
    number = _number(value)
    return number if number is not None and 0 <= number <= 1 else None


def _hex_color(value: object) -> str | None:
    """value in lowercase when it is a '#rrggbb' string."""
    return value.lower() if is_hex_color(value) else None


# Each key of a table: what its value must be, and the reader that returns the
# value, or None when it is anything else.
_Keys = dict[str, tuple[str, Callable[[object], object]]]

_DEFAULT_KEYS: _Keys = {
    "moods": ("a non-empty list of mood names", _mood_names),
    "min_contrast": ("a number", _number),
    "mode": (f"one of {', '.join(MODE_CHOICES)}", _mode),
    "strength": (STRENGTH_RANGE, read_strength),
}
_DEFAULTS_HINT = f" (valid keys: {', '.join(_DEFAULT_KEYS)})"

_OVERRIDE_KEYS: _Keys = {
    name: ("a '#rrggbb' color", _hex_color) for name in COLOR_NAMES
}
_OVERRIDES_HINT = " (valid keys: background, foreground, cursor, color0 to color15)"
# The [overrides] keys that are another name for a slot.
_SLOT_OF = {
    "background": f"color{BACKGROUND_SLOT}",
    "foreground": f"color{TEXT_SLOT}",
}


@dataclass
class TemplateMapping:
    """A single template: input file, output path, optional hook."""

    name: str
    input: str
    output: str
    hook: str | None = None


@dataclass
class ColoriceConfig:
    """Top-level configuration.

    hooks maps each [hooks] name to its command, in file order; an empty
    command is a hook that is switched off. variables maps each [variables]
    name to its text.
    """

    template_dir: str = ""
    templates: list[TemplateMapping] = field(default_factory=list)
    hooks: dict[str, str] = field(default_factory=dict)
    defaults: Defaults = field(default_factory=Defaults)
    variables: dict[str, str] = field(default_factory=dict)
    overrides: Overrides = field(default_factory=Overrides)

    def __post_init__(self) -> None:
        if not self.template_dir:
            self.template_dir = default_template_dir()


def starter_config() -> Traversable:
    """The packaged starter config.toml."""
    return importlib.resources.files("colorice.data").joinpath("config.toml")


def load_starter_config() -> ColoriceConfig:
    """Load the packaged starter config."""
    with importlib.resources.as_file(starter_config()) as path:
        return load_config(str(path))


def load_config(path: str | None = None) -> ColoriceConfig:
    """Load configuration from TOML file.

    Returns default config (empty template list) if no path is given and the
    default file doesn't exist. Raises ValueError when a given path is not a
    file, and on malformed TOML, a [general] or [[templates]] of the wrong
    shape, a bad [defaults], [overrides] or [variables] table, a hook that is
    not a string, or a path that uses an environment variable that is not set.
    """
    config_path = os.path.expanduser(path or default_config_path())

    if not os.path.isfile(config_path):
        if path:
            raise ValueError(f"Config file not found: {config_path}")
        return ColoriceConfig()

    with open(config_path, "rb") as f:
        try:
            data = tomllib.load(f)
        except tomllib.TOMLDecodeError as e:
            raise ValueError(f"Invalid config file {config_path}: {e}") from e

    general = _table(data.get("general", {}), "general", config_path)
    template_dir = general.get("template_dir", "")
    blocks = _template_blocks(data.get("templates", []), config_path)
    templates = [_template(i, block, config_path) for i, block in enumerate(blocks)]
    return ColoriceConfig(
        template_dir=(
            _expand_path(template_dir, f"'template_dir' in {config_path}")
            if template_dir
            else ""
        ),
        templates=templates,
        hooks=_hooks(data.get("hooks", {}), config_path),
        defaults=_defaults(data.get("defaults", {}), config_path),
        variables=_variables(data.get("variables", {}), config_path),
        overrides=_overrides(data.get("overrides", {}), config_path),
    )


def _template_blocks(value: object, config_path: str) -> list[dict]:
    """The [[templates]] blocks; anything but a list of tables is a ValueError."""
    if isinstance(value, list):
        return [_table(block, "[templates]", config_path) for block in value]
    # Most likely [templates] with single brackets, which TOML reads as one table.
    raise ValueError(
        f"'templates' in {config_path} must be written [[templates]], with"
        " double brackets, one block per template."
    )


def _template(index: int, block: dict, config_path: str) -> TemplateMapping:
    """One [[templates]] block; a missing field, a bad path or hook is a ValueError."""
    name = block.get("name", f"template-{index}")
    for key in ("input", "output"):
        if key not in block:
            raise ValueError(
                f"Template '{name}' in {config_path} is missing required '{key}' field."
            )
    hook = block.get("hook")
    if hook is not None:
        hook = _string(hook, f"The hook of template '{name}' in {config_path}")
    return TemplateMapping(
        name=name,
        input=_expand_path(
            block["input"], f"'input' of template '{name}' in {config_path}"
        ),
        output=_expand_path(
            block["output"], f"'output' of template '{name}' in {config_path}"
        ),
        hook=hook,
    )


def _defaults(table: object, config_path: str) -> Defaults:
    """The [defaults] table."""
    return Defaults(
        **_read_table(table, "defaults", _DEFAULT_KEYS, config_path, _DEFAULTS_HINT)
    )


def _overrides(table: object, config_path: str) -> Overrides:
    """The [overrides] table; both names of one color together are a ValueError."""
    colors = _read_table(
        table, "overrides", _OVERRIDE_KEYS, config_path, _OVERRIDES_HINT
    )
    cursor = colors.pop("cursor", None)
    for name, slot in _SLOT_OF.items():
        if name in colors and slot in colors:
            raise ValueError(
                f"'{name}' and '{slot}' in [overrides] in {config_path} are the"
                " same color; use only one of them."
            )
    return Overrides(
        colors={
            int(_SLOT_OF.get(name, name).removeprefix("color")): color
            for name, color in colors.items()
        },
        cursor=cursor,
    )


def _read_table(
    table: object, name: str, keys: _Keys, config_path: str, hint: str
) -> dict[str, Any]:
    """The table [name], each value read by its key's reader.

    An unknown key or a wrong value is a ValueError that ends with hint.
    """
    values = {}
    for key, value in _table(table, name, config_path, hint).items():
        if key not in keys:
            raise ValueError(f"Unknown key '{key}' in [{name}] in {config_path}{hint}.")
        kind, read = keys[key]
        values[key] = read(value)
        if values[key] is None:
            raise ValueError(
                f"'{key}' in [{name}] in {config_path} must be {kind}{hint}."
            )
    return values


def _expand_path(value: object, what: str) -> str:
    """A config path with $VAR and ${VAR} filled in from the environment, then ~.

    A path that is not a string, or a variable that is not set, is a ValueError
    naming what.
    """

    def variable(match: re.Match[str]) -> str:
        name = match.group(1) or match.group(2)
        if name not in os.environ:
            raise ValueError(f"{what} uses ${name}, which is not set.")
        return os.environ[name]

    expanded = _VARIABLE_RE.sub(variable, _string(value, what))
    return os.path.expanduser(expanded)


def _hooks(table: object, config_path: str) -> dict[str, str]:
    """The [hooks] table, in file order."""
    return {
        name: _string(command, f"Hook '{name}' in {config_path}")
        for name, command in _table(table, "hooks", config_path).items()
    }


def _variables(table: object, config_path: str) -> dict[str, str]:
    """The [variables] table."""
    return {
        name: _variable(name, value, config_path)
        for name, value in _table(table, "variables", config_path).items()
    }


def _variable(name: str, value: object, config_path: str) -> str:
    """One [variables] value; a bad or reserved name, or a non-string, is a ValueError."""
    what = f"Variable '{name}' in {config_path}"
    if not _USER_VARIABLE_NAME_RE.fullmatch(name):
        raise ValueError(
            f"{what} must be named with letters, digits and underscores,"
            " not starting with a digit."
        )
    if name in RESERVED_NAMES:
        raise ValueError(f"{what} uses a name colorice keeps for its own values.")
    return _string(value, what)


def _string(value: object, what: str) -> str:
    """value itself when it is a string; otherwise a ValueError naming what."""
    if isinstance(value, str):
        return value
    raise ValueError(f"{what} must be a string.")


def _table(value: object, name: str, config_path: str, hint: str = "") -> dict:
    """value itself when it is a table; otherwise a ValueError naming [name] and hint."""
    if isinstance(value, dict):
        return value
    raise ValueError(f"[{name}] in {config_path} must be a table{hint}.")
