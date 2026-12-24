"""Picking a random image from a folder."""

import random
from pathlib import Path

import pytest

from colorice.picker import find_images, pick_image


def _touch(root: Path, names: list[str]) -> None:
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        (
            ["b.JPG", "a.png", "c.jpeg", "d.WebP", "notes.txt"],
            ["a.png", "b.JPG", "c.jpeg", "d.WebP"],
        ),
        (["top.png", "sub/deeper/low.webp"], ["sub/deeper/low.webp", "top.png"]),
        (
            [".hidden.png", ".cache/inside.png", "sub/.cache/inside.png", "shown.png"],
            ["shown.png"],
        ),
    ],
    ids=["suffixes", "sub-folders", "hidden"],
)
def test_finds_images(tmp_path, names, expected):
    _touch(tmp_path, names)
    assert find_images(str(tmp_path)) == [str(tmp_path / name) for name in expected]


@pytest.mark.parametrize(
    ("names", "expected"),
    [(["a.png", "b.png"], "b.png"), (["a.png"], "a.png")],
    ids=["another candidate", "only candidate"],
)
def test_avoid_is_picked_only_when_alone(tmp_path, names, expected):
    _touch(tmp_path, names)
    picks = {
        pick_image(
            str(tmp_path), avoid=str(tmp_path / "a.png"), rng=random.Random(seed)
        )
        for seed in range(20)
    }
    assert picks == {str(tmp_path / expected)}


def test_same_seed_same_pick(tmp_path):
    _touch(tmp_path, [f"{i}.png" for i in range(10)])
    candidates = find_images(str(tmp_path))
    for seed in range(5):
        pick = pick_image(str(tmp_path), rng=random.Random(seed))
        assert pick == random.Random(seed).choice(candidates)


def test_empty_folder_is_an_error(tmp_path):
    with pytest.raises(ValueError) as error:
        pick_image(str(tmp_path))
    assert str(tmp_path) in str(error.value)
