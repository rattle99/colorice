"""The placeholder names colorice owns, and the slots with a name of their own.

Kept free of the colour maths, so config.py and scheme.py can use them without
importing numpy.
"""

# The slots, from 0 to 15, of the background and of the text (the foreground).
BACKGROUND_SLOT, TEXT_SLOT = 0, 7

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
