"""Pywal-style template engine.

Substitutes {color0}..{color15}, {background}, etc. placeholders in template
text. Supports pywal format modifiers (.strip, .rgb, etc.) and colorice color
manipulation filters (.lighten_20, .darken_15, etc.).
"""

import re
from collections.abc import Mapping

from colorice.scheme import ColorScheme
from colorice.templates.variables import build_variables

# Matches {placeholder} but not escaped {{ or }}
_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_.]*)\}")


def render(
    scheme: ColorScheme,
    template_content: str,
    user_variables: Mapping[str, str] | None = None,
) -> str:
    """Render a template string by substituting color variables.

    Placeholders like {color0}, {background.strip}, {color4.lighten_20}
    and the names in user_variables are replaced with their resolved values.
    Unknown placeholders are left unchanged. Escaped braces {{ and }} become
    literal { and }.
    """
    variables = build_variables(scheme, template_content, user_variables)

    # Temporarily replace escaped braces so they're not matched
    content = template_content.replace("{{", "\x00LBRACE\x00")
    content = content.replace("}}", "\x00RBRACE\x00")

    def _replace(match: re.Match) -> str:
        key = match.group(1)
        if key in variables:
            return variables[key]
        return match.group(0)  # leave unknown placeholders unchanged

    content = _PLACEHOLDER_RE.sub(_replace, content)

    # Restore escaped braces as literals
    content = content.replace("\x00LBRACE\x00", "{")
    content = content.replace("\x00RBRACE\x00", "}")

    return content
