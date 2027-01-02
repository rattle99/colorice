"""The pipeline: the options resolver and the extraction cache."""

import json
import os
import re
import shutil
from pathlib import Path

import numpy as np
import pytest

from colorice import pipeline
from colorice.cache import load_cached, save_cache
from colorice.config import Defaults
from colorice.contrast import relative_luminance
from colorice.paths import cache_dir
from colorice.pipeline import (
    Options,
    auto_mode,
    extract_colors,
    generate,
    resolve_options,
)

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
    first, first_cached = extract_colors(str(image), n_colors=8)
    second, second_cached = extract_colors(str(image), n_colors=8)
    assert (first_cached, second_cached) == (False, True)
    np.testing.assert_equal(vars(second), vars(first))
    # A file that holds only a list of colours is a miss, not an error.
    [cache_file] = Path(cache_dir()).iterdir()
    cache_file.write_text(json.dumps([c.tolist() for c in first.colors]))
    _, third_cached = extract_colors(str(image), n_colors=8)
    assert not third_cached


def test_cache_path_that_is_a_folder_is_a_miss():
    (Path(cache_dir()) / "key.json").mkdir(parents=True)
    assert load_cached("key") is None


def test_unreadable_cache_file_is_a_miss(extractions):
    save_cache("key", extractions["blocks"])
    [cache_file] = Path(cache_dir()).iterdir()
    cache_file.chmod(0)
    if os.access(cache_file, os.R_OK):
        pytest.skip("this process can read a file without read permission")
    assert load_cached("key") is None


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


@pytest.mark.parametrize(("mean_lightness", "mode"), [(0.699, "dark"), (0.70, "light")])
def test_auto_mode_is_light_from_its_limit(mean_lightness, mode):
    assert auto_mode(mean_lightness) == mode


@pytest.mark.parametrize(("name", "mode"), [("blocks", "dark"), ("sky", "light")])
def test_auto_mode_follows_the_image(image_paths, extractions, monkeypatch, name, mode):
    monkeypatch.setattr(
        pipeline, "extract_colors", lambda image, n_colors: (extractions[name], True)
    )
    options = Options(moods=("vibrant",), mode="auto")
    [scheme] = generate(str(image_paths[name]), options).schemes
    background, foreground = map(
        relative_luminance, (scheme.background, scheme.foreground)
    )
    assert scheme.mode == mode
    assert (background > foreground) is (mode == "light")
