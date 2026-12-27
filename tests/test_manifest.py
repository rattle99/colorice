"""The manifest names every packaged template once and gives each file its own path.

Each app's line takes the file's path, and no row names an absolute or home path.
"""

import posixpath
import re
from pathlib import Path

import pytest

from colorice.templates.manifest import (
    BUNDLED_TEMPLATES,
    ENTRY_ONLY,
    Base,
    packaged_templates,
)


def test_rows_and_entry_only_names_are_the_packaged_templates():
    names = [row.template for row in BUNDLED_TEMPLATES]
    packaged = set(packaged_templates())
    assert len(names) == len(set(names))
    assert not ENTRY_ONLY & set(names)
    assert ENTRY_ONLY | set(names) == packaged


def test_files_are_unique_and_named_for_colorice():
    destinations = [
        row.path(folder.path()) for row in BUNDLED_TEMPLATES for folder in row.folders
    ]
    assert len(destinations) == len(set(destinations))
    data_files = set()
    for row in BUNDLED_TEMPLATES:
        assert posixpath.normpath(row.file) == row.file
        assert ".." not in row.file.split("/")
        if any(folder.base is Base.DATA for folder in row.folders):
            data_files.add(row.file)
        else:
            assert "colorice" in row.file, row.template
    assert data_files == {"colors.sh", "colors.Xresources"}


@pytest.mark.parametrize("in_home", [True, False], ids=["in home", "outside home"])
@pytest.mark.parametrize("row", BUNDLED_TEMPLATES, ids=lambda row: row.template)
def test_line_formats_with_the_path(row, tmp_path, in_home):
    folder = Path.home() / "app" if in_home else tmp_path / "app"
    line = row.load_line(str(folder))
    if line is None:
        return
    assert not re.search(r"[{}]", line), line
    if "{path}" in row.line:
        shown = "~/app" if in_home else str(folder)
        assert f"{shown}/{row.file}" in line


def test_rows_hold_no_absolute_or_home_path():
    for row in BUNDLED_TEMPLATES:
        texts = [row.template, row.app, row.file, row.line]
        texts += [folder.name for folder in row.folders]
        for text in filter(None, texts):
            # A path starts at a slash or a tilde that follows no part of a name.
            assert not re.search(r"(?<![\w.-])[/~]", text), row.template
