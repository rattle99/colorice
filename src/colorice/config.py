"""TOML configuration: template mappings and hooks."""

import importlib.resources
import os
import tomllib
from dataclasses import dataclass, field
from importlib.resources.abc import Traversable

from colorice.paths import default_config_path, default_template_dir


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
    command is a hook that is switched off.
    """

    template_dir: str = ""
    templates: list[TemplateMapping] = field(default_factory=list)
    hooks: dict[str, str] = field(default_factory=dict)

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

    Returns default config (empty template list) if file doesn't exist.
    Raises ValueError on malformed TOML or a hook that is not a string.
    """
    config_path = path or default_config_path()
    config_path = os.path.expanduser(config_path)

    if not os.path.isfile(config_path):
        return ColoriceConfig()

    with open(config_path, "rb") as f:
        try:
            data = tomllib.load(f)
        except tomllib.TOMLDecodeError as e:
            raise ValueError(f"Invalid config file {config_path}: {e}") from e

    template_dir = data.get("general", {}).get("template_dir", "")

    templates = []
    for i, t in enumerate(data.get("templates", [])):
        name = t.get("name", f"template-{i}")
        if "input" not in t:
            raise ValueError(
                f"Template '{name}' in {config_path} is missing required 'input' field."
            )
        if "output" not in t:
            raise ValueError(
                f"Template '{name}' in {config_path} is missing required 'output' field."
            )
        hook = t.get("hook")
        if hook is not None:
            hook = _string(hook, f"The hook of template '{name}' in {config_path}")
        templates.append(
            TemplateMapping(
                name=name,
                input=os.path.expanduser(t["input"]),
                output=os.path.expanduser(t["output"]),
                hook=hook,
            )
        )

    return ColoriceConfig(
        template_dir=os.path.expanduser(template_dir) if template_dir else "",
        templates=templates,
        hooks=_hooks(data.get("hooks", {}), config_path),
    )


def _hooks(table: object, config_path: str) -> dict[str, str]:
    """The [hooks] table, in file order."""
    if isinstance(table, dict):
        return {
            name: _string(command, f"Hook '{name}' in {config_path}")
            for name, command in table.items()
        }
    raise ValueError(f"[hooks] in {config_path} must be a table.")


def _string(value: object, what: str) -> str:
    """value itself when it is a string; otherwise a ValueError naming what."""
    if isinstance(value, str):
        return value
    raise ValueError(f"{what} must be a string.")
