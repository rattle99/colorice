"""The manifest names every packaged template once and keeps rendered files inside.

Each app's line takes the real paths, and no row names a home folder.
"""

import dataclasses
import importlib.resources
import posixpath
import re

import pytest

from colorice.templates.manifest import BUNDLED_TEMPLATES, ENTRY_ONLY


def test_rows_and_entry_only_names_are_the_packaged_templates():
    names = [row.template for row in BUNDLED_TEMPLATES]
    root = importlib.resources.files("colorice.data.templates")
    packaged = {entry.name for entry in root.iterdir() if entry.is_file()}
    assert len(names) == len(set(names))
    assert not ENTRY_ONLY & set(names)
    assert ENTRY_ONLY | set(names) == packaged


def test_rendered_paths_are_unique_and_inside_the_folder():
    paths = [row.rendered for row in BUNDLED_TEMPLATES]
    assert len(paths) == len(set(paths))
    for path in paths:
        assert not posixpath.isabs(path)
        assert posixpath.normpath(path) == path
        assert ".." not in path.split("/")


@pytest.mark.parametrize("row", BUNDLED_TEMPLATES, ids=lambda row: row.template)
def test_line_formats_with_real_paths(row, tmp_path):
    assert (row.program is None) == (row.line is None)
    line = row.load_line(str(tmp_path))
    if line is not None:
        assert str(tmp_path) in line
        assert not re.search(r"[{}]", line), line


def test_rows_hold_no_home_folder_path():
    for row in BUNDLED_TEMPLATES:
        for text in filter(None, dataclasses.astuple(row)):
            assert not re.search(r"/(?:home|Users|root)/", text), row.template
