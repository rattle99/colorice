"""The command line run in process, and the pipeline's extraction cache."""

import json
import os
from pathlib import Path

import numpy as np
import pytest
from golden_helpers import write_images

from colorice.cli import main
from colorice.paths import cache_dir
from colorice.pipeline import extract_colors


@pytest.fixture(scope="module")
def image(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return write_images(tmp_path_factory.mktemp("images"))["gradient"]


def test_image_run_writes_scheme(image, tmp_path):
    output = tmp_path / "colors.json"
    main([str(image), "-q", "-o", str(output)])
    scheme = json.loads(output.read_text(encoding="utf-8"))
    assert scheme["wallpaper"] == os.path.abspath(image)
    assert list(scheme["colors"]) == [f"color{i}" for i in range(16)]


@pytest.mark.parametrize(
    ("exists", "moods"),
    [(False, "vibrant"), (True, "vibrant,nope")],
    ids=["missing image", "unknown mood"],
)
def test_bad_input_exits_cleanly(image, tmp_path, capsys, exists, moods):
    path = image if exists else tmp_path / "missing.png"
    output = tmp_path / "colors.json"
    with pytest.raises(SystemExit) as exit_info:
        main([str(path), "-m", moods, "-o", str(output)])
    assert exit_info.value.code == 1
    assert capsys.readouterr().err.startswith("Error:")
    assert not output.exists()
    # The mood is checked before extraction, so nothing was cached either.
    assert not os.path.exists(cache_dir())


def test_second_extraction_uses_cache(image):
    first, first_cached = extract_colors(str(image), n_colors=8, segment=False)
    second, second_cached = extract_colors(str(image), n_colors=8, segment=False)
    assert (first_cached, second_cached) == (False, True)
    np.testing.assert_array_equal(first, second)
