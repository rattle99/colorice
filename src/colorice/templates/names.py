"""The placeholder names colorice owns.

Kept free of the colour maths, so config.py can check [variables] against them
without importing numpy.
"""

# The names that take colour modifiers.
COLOR_NAMES = (
    *(f"color{i}" for i in range(16)),
    "background",
    "foreground",
    "cursor",
)

# The names a [variables] entry may not use: colorice's own values, then names
# kept free for values a later version computes.
RESERVED_NAMES = frozenset(
    {
        *COLOR_NAMES,
        "wallpaper",
        "alpha",
        "mode",
        "accent",
        "on_accent",
        "surface",
        "surface_alt",
        "selection",
        "border",
        "muted",
        "error",
        "warning",
        "success",
    }
)
