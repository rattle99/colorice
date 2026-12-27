"""The pipeline: the options resolver and the extraction cache."""

import os
import re
import shutil

import numpy as np
import pytest

from colorice.config import Defaults
from colorice.paths import cache_dir
from colorice.pipeline import Options, extract_colors, generate, resolve_options

_CONFIGURED = Defaults(moods=("cool",), min_contrast=4.5)


@pytest.mark.parametrize(
    ("given", "defaults", "expected"),
    [
        ({}, Defaults(), Options()),
        ({}, _CONFIGURED, Options(moods=("cool",), min_contrast=4.5)),
        ({"moods": ("warm",)}, _CONFIGURED, Options(moods=("warm",), min_contrast=4.5)),
        (
            {"min_contrast": 3.0},
            _CONFIGURED,
            Options(moods=("cool",), min_contrast=3.0),
        ),
    ],
    ids=[
        "built-in",
        "config",
        "moods flag over config",
        "min_contrast flag over config",
    ],
)
def test_resolve_options(given, defaults, expected):
    assert resolve_options(given, defaults) == expected


def test_second_extraction_uses_cache(image):
    first, first_cached = extract_colors(str(image), n_colors=8, segment=False)
    second, second_cached = extract_colors(str(image), n_colors=8, segment=False)
    assert (first_cached, second_cached) == (False, True)
    np.testing.assert_array_equal(first, second)


@pytest.mark.parametrize(
    ("name", "exists"),
    [("missing.png", False), ("line\nbreak.png", True)],
    ids=["missing", "line feed in name"],
)
def test_bad_image_is_a_value_error(image, tmp_path, name, exists):
    path = tmp_path / name
    if exists:
        shutil.copy(image, path)
    with pytest.raises(ValueError, match=re.escape(repr(str(path)))):
        generate(str(path), Options())
    assert not os.path.exists(cache_dir())
