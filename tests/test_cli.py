"""The command line run in process."""

import dataclasses
import json
import os
import random
import shlex
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from colorice.cli import main
from colorice.config import load_starter_config, starter_config
from colorice.paths import (
    cache_dir,
    config_dir,
    data_dir,
    default_config_path,
    default_output_path,
    default_template_dir,
    rendered_dir,
)
from colorice.scheme import ColorScheme
from colorice.templates.manifest import BUNDLED_TEMPLATES, packaged_templates


@pytest.fixture
def saved_scheme(sample_scheme):
    """The sample scheme, saved where --apply without an image reads it."""
    sample_scheme.write(default_output_path())
    return sample_scheme


def _contents(folder: str) -> list[str]:
    return sorted(os.listdir(folder)) if os.path.isdir(folder) else []


def _write_user_template(name: str, text: str) -> None:
    path = Path(default_template_dir(), name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _write_config(text: str) -> None:
    path = Path(default_config_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.mark.parametrize("pass_folder", [False, True], ids=["image", "folder"])
def test_image_run_writes_scheme(image, tmp_path, pass_folder):
    folder = tmp_path / "wallpapers"
    folder.mkdir()
    wallpaper = shutil.copy(image, folder)
    output = tmp_path / "colors.json"
    main([str(folder) if pass_folder else wallpaper, "-q", "-o", str(output)])
    scheme = json.loads(output.read_text(encoding="utf-8"))
    assert scheme["wallpaper"] == os.path.abspath(wallpaper)
    assert list(scheme["colors"]) == [f"color{i}" for i in range(16)]
    assert not os.path.exists(rendered_dir())


def test_folder_run_avoids_saved_wallpaper(
    image, sample_scheme, tmp_path, monkeypatch, capsys
):
    folder = tmp_path / "wallpapers"
    folder.mkdir()
    first, second = folder / "a.png", folder / "b.png"
    for path in (first, second):
        shutil.copy(image, path)
    output = tmp_path / "colors.json"
    dataclasses.replace(sample_scheme, wallpaper=str(first)).write(str(output))
    # Always the first candidate, so a run that ignored the saved scheme picks a.png.
    monkeypatch.setattr(random.Random, "choice", lambda self, seq: seq[0])
    main([str(folder), "--no-preview", "-o", str(output)])
    assert ColorScheme.load(str(output)).wallpaper == str(second)
    assert f"Picked {second}" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("name", "flags", "config"),
    [
        ("missing.png", [], None),
        ("empty", [], None),
        (None, ["-m", "vibrant,nope"], None),
        (None, [], "[defaults]\ncolors = 6\n"),
        (None, ["--config", "missing.toml"], None),
    ],
    ids=[
        "missing image",
        "empty folder",
        "unknown mood",
        "unknown defaults key",
        "missing --config",
    ],
)
def test_bad_input_exits_cleanly(
    image, tmp_path, monkeypatch, capsys, name, flags, config
):
    (tmp_path / "empty").mkdir()
    if config is not None:
        _write_config(config)
    # A relative --config is looked up in tmp_path.
    monkeypatch.chdir(tmp_path)
    path = image if name is None else tmp_path / name
    output = tmp_path / "colors.json"
    with pytest.raises(SystemExit) as exit_info:
        main([str(path), *flags, "-o", str(output)])
    assert exit_info.value.code == 1
    assert capsys.readouterr().err.startswith("Error:")
    assert not output.exists()
    # Moods and config are checked before extraction, so nothing was cached either.
    assert not os.path.exists(cache_dir())


@pytest.mark.parametrize(
    "spoil",
    [
        lambda data: data["colors"].update(color3=123),
        lambda data: data.update(wallpaper="/walls/a.png\nexec notify-send injected"),
    ],
    ids=["number colour", "line break in wallpaper"],
)
@pytest.mark.parametrize("option", ["-o", "--scheme"], ids=["saved", "scheme file"])
def test_bad_scheme_file_exits_cleanly(sample_scheme, tmp_path, capsys, option, spoil):
    data = sample_scheme.to_json()
    spoil(data)
    path = tmp_path / "colors.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(SystemExit) as exit_info:
        main([option, str(path), "--apply", "--no-hooks"])
    assert exit_info.value.code == 1
    assert capsys.readouterr().err.startswith("Error:")
    assert _contents(data_dir()) == []


@pytest.mark.parametrize(
    "flags",
    [["--scheme", "liked.json"], ["--colors", "2"], ["--colors", "17"]],
    ids=["image and scheme file", "2 colors", "17 colors"],
)
def test_usage_error_exits_with_2(image, flags):
    with pytest.raises(SystemExit) as exit_info:
        main([str(image), *flags])
    assert exit_info.value.code == 2


@pytest.mark.parametrize(
    ("flags", "data_contents"),
    [
        ([], ["colors.json"]),
        (["--apply", "--no-hooks"], ["colors.json", "rendered"]),
        (["--dry-run"], []),
    ],
    ids=["alone", "apply", "dry run"],
)
def test_scheme_file_is_saved_then_applied(
    sample_scheme, tmp_path, flags, data_contents
):
    liked = tmp_path / "liked.json"
    liked.write_text(json.dumps(sample_scheme.to_json()), encoding="utf-8")
    main(["--scheme", str(liked), *flags])
    assert _contents(data_dir()) == data_contents
    if data_contents:
        assert ColorScheme.load(default_output_path()) == sample_scheme


def test_scheme_file_to_stdout_saves_nothing(
    sample_scheme, tmp_path, monkeypatch, capsys
):
    liked = tmp_path / "liked.json"
    liked.write_text(json.dumps(sample_scheme.to_json()), encoding="utf-8")
    # The home folder is in tmp_path too, so a file written anywhere would show here.
    monkeypatch.chdir(tmp_path)
    main(["--scheme", str(liked), "-o", "-"])
    assert json.loads(capsys.readouterr().out) == sample_scheme.to_json()
    assert os.listdir(tmp_path) == ["liked.json"]


@pytest.mark.parametrize(
    ("flags", "mood"),
    [([], "cool"), (["-m", "warm,vibrant"], "warm")],
    ids=["config", "flag"],
)
def test_defaults_moods_unless_flag_given(image, tmp_path, flags, mood):
    _write_config('[defaults]\nmoods = ["cool", "muted"]\n')
    output = tmp_path / "colors.json"
    main([str(image), "-q", "-o", str(output), *flags])
    assert json.loads(output.read_text(encoding="utf-8"))["mood"] == mood


@pytest.mark.parametrize(
    ("flags", "config_contents", "data_contents"),
    [
        (["-q"], [], []),
        (["--no-preview", "--apply", "--no-hooks"], ["config.toml"], ["rendered"]),
    ],
    ids=["quiet", "apply"],
)
def test_json_is_all_of_stdout(image, capsys, flags, config_contents, data_contents):
    main([str(image), "-o", "-", *flags])
    json.loads(capsys.readouterr().out)
    assert _contents(config_dir()) == config_contents
    assert _contents(data_dir()) == data_contents


def test_apply_renders_saved_scheme_and_user_copy(saved_scheme, capsys):
    _write_user_template("kitty.conf", "mine {background}\n")
    main(["--apply", "--no-hooks"])
    out, err = capsys.readouterr()
    root = Path(rendered_dir())
    assert out == ""
    assert f"  Rendered {len(BUNDLED_TEMPLATES)} templates to {root}" in err
    files = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    assert files == {row.rendered for row in BUNDLED_TEMPLATES}
    kitty = (root / "kitty.conf").read_text(encoding="utf-8")
    assert kitty == f"mine {saved_scheme.background}\n"
    assert saved_scheme.background in (root / "colors.sh").read_text(encoding="utf-8")


def test_apply_fills_variables(saved_scheme, tmp_path):
    """A [variables] value reaches the bundled row and the entry that use it."""
    _write_user_template("kitty.conf", "font {font}\n")
    output = tmp_path / "kitty.conf"
    _write_config(
        '[variables]\nfont = "Monospace 10"\n'
        '[[templates]]\nname = "kitty"\ninput = "kitty.conf"\n'
        f"output = {json.dumps(str(output))}\n"
    )
    main(["--apply", "--no-hooks"])
    for path in (output, Path(rendered_dir(), "kitty.conf")):
        assert path.read_text(encoding="utf-8") == "font Monospace 10\n"


def test_dry_run_writes_nothing_and_marks_user_copy(image, capsys):
    _write_user_template("kitty.conf", "mine\n")
    main([str(image), "--no-preview", "--dry-run", "--no-hooks"])
    folder = rendered_dir()
    expected = []
    for row in BUNDLED_TEMPLATES:
        mark = " (your copy)" if row.template == "kitty.conf" else ""
        expected.append(f"  [dry-run] {row.template} -> {row.path(folder)}{mark}")
        if row.line is not None:
            expected.append(f"    {row.load_line(folder)}")
    assert capsys.readouterr().out.splitlines() == expected
    assert _contents(data_dir()) == []


def test_first_apply_prints_lines_for_installed_apps(
    saved_scheme, tmp_path, monkeypatch, capsys
):
    programs = tmp_path / "bin"
    programs.mkdir()
    (programs / "kitty").touch()
    (programs / "kitty").chmod(0o755)
    monkeypatch.setenv("PATH", str(programs))
    root = rendered_dir()
    kitty = f"include {os.path.join(root, 'kitty.conf')}"
    foot = f"include={os.path.join(root, 'foot.ini')}"
    main(["--apply", "--no-hooks"])
    first = capsys.readouterr().err
    main(["--apply", "--no-hooks"])
    second = capsys.readouterr().err
    main(["--apply", "--no-hooks", "--dry-run"])
    dry_run = capsys.readouterr().out
    assert kitty in first
    assert foot not in first
    assert kitty not in second
    assert kitty in dry_run
    assert foot in dry_run


def test_init_marks_only_changed_copies(capsys):
    """--init installs exact copies with a new file's bits and marks changed ones."""
    packaged = packaged_templates()
    names = set(packaged)
    _write_user_template("kitty.conf", "mine\n")
    Path(default_template_dir(), "foot.ini").write_bytes(
        packaged["foot.ini"].read_bytes()
    )
    plain = Path(config_dir(), "plain")
    # Unlike the packaged files' bits, so bits copied from them would show.
    umask = os.umask(0o077)
    try:
        main(["--init"])
        plain.write_text("")
    finally:
        os.umask(umask)
    config = Path(default_config_path())
    assert config.read_bytes() == starter_config().read_bytes()
    assert stat.S_IMODE(config.stat().st_mode) == stat.S_IMODE(plain.stat().st_mode)
    for name in names - {"kitty.conf"}:
        installed = Path(default_template_dir(), name)
        assert installed.read_bytes() == packaged[name].read_bytes()
    marks = {}
    for line in capsys.readouterr().out.splitlines():
        mark, _, name = line.strip().partition(" ")
        if name in names:
            marks[name] = mark
    assert set(marks) == names
    assert [name for name in names if marks[name] == marks["kitty.conf"]] == [
        "kitty.conf"
    ]
    kitty = Path(default_template_dir(), "kitty.conf").read_text(encoding="utf-8")
    assert kitty == "mine\n"


def test_first_apply_creates_starter_config(saved_scheme, hook_recorder, capsys):
    path = Path(default_config_path())
    starter = load_starter_config().hooks
    main(["--apply", "--dry-run"])
    out = capsys.readouterr().out
    assert not path.exists()
    assert all(command in out for command in starter.values())
    main(["--apply"])
    assert f"  Created {path}" in capsys.readouterr().err
    assert path.read_bytes() == starter_config().read_bytes()
    assert [name for name, _ in hook_recorder] == list(starter)
    edited = b'[hooks]\nmine = "echo mine"\n'
    path.write_bytes(edited)
    main(["--apply"])
    assert "Created" not in capsys.readouterr().err
    assert path.read_bytes() == edited
    assert hook_recorder[len(starter) :] == [("mine", "echo mine")]


@pytest.mark.parametrize(
    ("flags", "applied", "hooks_ran"),
    [
        (["--apply"], True, True),
        (["--apply", "--no-hooks"], True, False),
        (["--dry-run"], False, False),
    ],
    ids=["apply", "no hooks", "dry run"],
)
def test_entry_with_bundled_input(
    saved_scheme, tmp_path, capsys, hook_recorder, flags, applied, hooks_ran
):
    output = tmp_path / "dunstrc"
    output.write_text("old\n", encoding="utf-8")
    # json.dumps writes a valid TOML basic string.
    _write_config(
        "[[templates]]\n"
        'name = "dunst"\n'
        'input = "dunst.conf"\n'
        f"output = {json.dumps(str(output))}\n"
        'hook = "echo entry"\n'
        "[hooks]\n"
        'after = "echo {wallpaper}"\n'
    )
    main(flags)
    out, err = capsys.readouterr()
    rendered = output.read_text(encoding="utf-8")
    assert (saved_scheme.background in rendered) is applied
    assert (f"  Applied dunst -> {output}" in err) is applied
    assert (out == "") is applied
    assert (f"  [dry-run] dunst -> {output}" in out) is not applied
    assert (f"  Kept the previous {output} as " in err) is applied
    # Each hook runs once, filled from the saved scheme; a dry run lists them
    # instead. Their order is pinned in test_hooks.py.
    expected = [
        ("dunst", "echo entry"),
        ("after", f"echo {shlex.quote(saved_scheme.wallpaper)}"),
    ]
    assert sorted(hook_recorder) == (sorted(expected) if hooks_ran else [])
    assert all(command in out for _, command in expected) is not applied


def test_parser_loads_no_heavy_package():
    """--help, --version and --init start without numpy, Pillow or scikit-*."""
    code = (
        "import sys; from colorice.cli import build_parser; build_parser(); "
        "print(sorted({'numpy', 'PIL', 'sklearn', 'skimage'} & set(sys.modules)))"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert result.stdout == "[]\n"
