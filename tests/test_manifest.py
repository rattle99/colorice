"""The manifest names every packaged template once and keeps rendered files inside."""

import importlib.resources
import posixpath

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
