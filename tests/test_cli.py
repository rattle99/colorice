"""The command line run in process."""

import dataclasses
import io
import json
import os
import random
import shlex
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from colorice.cli import main
from colorice.config import load_starter_config, starter_config
from colorice.display import preview_palette
from colorice.extraction import Extraction
from colorice.oklab import oklab_from_lch
from colorice.paths import (
    cache_dir,
    config_dir,
    config_home,
    data_dir,
    default_config_path,
    default_output_path,
    default_template_dir,
)
from colorice.scheme import ColorScheme
from colorice.templates.manifest import BUNDLED_TEMPLATES, packaged_templates


@pytest.fixture
def saved_scheme(sample_scheme):
    """The sample scheme, saved where --apply without an image reads it."""
    sample_scheme.write(default_output_path())
    return sample_scheme


def _contents(folder: str | Path) -> list[str]:
    return sorted(os.listdir(folder)) if os.path.isdir(folder) else []


def _write_user_template(name: str, text: str) -> None:
    path = Path(default_template_dir(), name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _write_config(text: str) -> None:
    path = Path(default_config_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _palette_report(err: str) -> list[str]:
    """The lines of a run's stderr that say how good the palette is."""
    return [
        line for line in err.splitlines() if line.startswith(("  Note", "  Warning"))
    ]


def _app_folder(name: str) -> Path:
    """Make an app's folder under the config home, as installing the app would."""
    folder = Path(config_home(), name)
    folder.mkdir(parents=True)
    return folder


def _exit_code(argv: list[str]) -> int | str | None:
    """The code main exits with for argv; 0 when it returns."""
    try:
        main(argv)
    except SystemExit as e:
        return e.code
    return 0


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
    assert not os.path.exists(os.path.join(data_dir(), "colors.sh"))


def test_segment_is_accepted_and_does_nothing(image, capsys):
    main([str(image), "-q", "-o", "-"])
    plain = capsys.readouterr().out
    main([str(image), "-q", "-o", "-", "--segment"])
    assert capsys.readouterr().out == plain


def test_help_leaves_out_the_old_options(capsys):
    assert _exit_code(["--help"]) == 0
    help_text = capsys.readouterr().out
    assert "--segment" not in help_text
    assert "--colors" not in help_text
    assert "--light" not in help_text
    assert "--semantic" not in help_text
    assert "--mode" in help_text
    assert "--strength" in help_text


def test_light_means_mode_light(image, capsys):
    main([str(image), "-q", "-o", "-", "--light"])
    light = capsys.readouterr().out
    main([str(image), "-q", "-o", "-", "--mode", "light"])
    assert capsys.readouterr().out == light
    assert json.loads(light)["mode"] == "light"


def test_strength_wins_over_semantic_which_means_1(image, capsys):
    def colors(*flags: str) -> list[str]:
        main([str(image), "-q", "-o", "-", *flags])
        return [*json.loads(capsys.readouterr().out)["colors"].values()]

    plain, full = colors(), colors("--strength", "1")
    assert colors("--strength", "0.5")[1:7] not in (plain[1:7], full[1:7])
    assert colors("--semantic") == full
    assert colors("--semantic", "--strength", "0") == plain


def test_auto_saves_and_reports_the_picked_mode(image, capsys):
    main([str(image), "--no-preview", "-o", "-", "--mode", "auto"])
    out, err = capsys.readouterr()
    assert json.loads(out)["mode"] == "dark"
    assert "dark" in err


@pytest.mark.parametrize(
    ("flags", "notes"),
    [([], 1), (["--strength", "1"], 0), (["-q"], 0)],
    ids=["strength 0", "strength 1", "quiet"],
)
def test_gray_wallpaper_gets_one_note(image_paths, capsys, flags, notes):
    main([str(image_paths["gray"]), "--no-preview", "-o", "-", *flags])
    err = capsys.readouterr().err
    note = (
        "  Note: this wallpaper has no color, so the palette is gray. "
        "Use --strength to add color.\n"
    )
    assert err.count(note) == notes
    assert "very similar" not in err


@pytest.mark.parametrize(
    ("hues", "has_note"),
    [((265,), True), ((265, 25), True), ((265, 25, 145), False)],
    ids=["five gray slots", "four gray slots", "three gray slots"],
)
def test_mostly_gray_palette_gets_one_note(image, monkeypatch, capsys, hues, has_note):
    """Each hue is one of eight colors with equal shares; the others are grays."""
    grays = [np.array([x, 0.0, 0.0]) for x in np.linspace(0.1, 0.9, 8 - len(hues))]
    colors = grays + [oklab_from_lch(0.6, 0.12, hue) for hue in hues]
    extraction = Extraction(colors, [1 / 8] * 8, mean_lightness=0.5)
    monkeypatch.setattr(
        "colorice.pipeline.extract_colors", lambda *_, **__: (extraction, False)
    )
    main([str(image), "--no-preview", "-o", "-"])
    err = capsys.readouterr().err
    note = (
        "  Note: this wallpaper has little color, so most of the palette is gray. "
        "Use --strength to add color.\n"
    )
    assert err.count(note) == int(has_note)
    assert ("very similar" in err) is not has_note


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
        (None, [], '[overrides]\nbackground = "black"\n'),
        (None, ["--config", "missing.toml"], None),
    ],
    ids=[
        "missing image",
        "empty folder",
        "unknown mood",
        "unknown defaults key",
        "bad override",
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
    [line] = capsys.readouterr().err.splitlines()
    assert line.startswith("Error:")
    assert not output.exists()
    # Moods and config are checked before extraction, so nothing was cached either.
    assert not os.path.exists(cache_dir())


@pytest.mark.parametrize(
    ("output", "cache_home", "fails"),
    [("file/colors.json", None, True), ("colors.json", "file", False)],
    ids=["-o under a file", "cache home is a file"],
)
def test_unwritable_path(
    image, tmp_path, monkeypatch, capsys, output, cache_home, fails
):
    """An -o path that cannot be written is an error; a cache that cannot is ignored."""
    (tmp_path / "file").write_text("")
    if cache_home is not None:
        monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / cache_home))
    assert _exit_code([str(image), "-q", "-o", str(tmp_path / output)]) == int(fails)
    assert capsys.readouterr().err.startswith("Error:") is fails
    assert (tmp_path / output).is_file() is not fails


def test_ctrl_c_exits_with_130(image, monkeypatch):
    def interrupt(schemes):
        raise KeyboardInterrupt

    monkeypatch.setattr("colorice.display.interactive_select", interrupt)
    assert _exit_code([str(image)]) == 130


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
    [
        ["--scheme", "liked.json"],
        ["--colors", "2"],
        ["--colors", "17"],
        ["--mode", "dim"],
        ["--strength", "1.5"],
        ["--strength", "-0.1"],
        ["--strength", "x"],
    ],
    ids=[
        "image and scheme file",
        "2 colors",
        "17 colors",
        "unknown mode",
        "strength over 1",
        "strength under 0",
        "strength not a number",
    ],
)
def test_usage_error_exits_with_2(image, flags):
    with pytest.raises(SystemExit) as exit_info:
        main([str(image), *flags])
    assert exit_info.value.code == 2


@pytest.mark.parametrize(
    ("flags", "data_contents"),
    [
        ([], ["colors.json"]),
        (
            ["--apply", "--no-hooks"],
            ["colors.Xresources", "colors.json", "colors.sh"],
        ),
        (["--dry-run"], []),
    ],
    ids=["alone", "apply", "dry run"],
)
def test_scheme_file_is_saved_then_applied(
    sample_scheme, tmp_path, capsys, flags, data_contents
):
    liked = tmp_path / "liked.json"
    liked.write_text(json.dumps(sample_scheme.to_json()), encoding="utf-8")
    main(["--scheme", str(liked), *flags])
    assert not capsys.readouterr().err.startswith("\n")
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
    out, err = capsys.readouterr()
    assert json.loads(out) == sample_scheme.to_json()
    assert "Scheme written" not in err
    assert os.listdir(tmp_path) == ["liked.json"]


def test_tilde_in_output_is_the_home_folder(image, tmp_path, monkeypatch, capsys):
    # A run that left ~ alone would make a folder named ~ here, not in the repository.
    monkeypatch.chdir(tmp_path)
    main([str(image), "-q", "--output=~/x.json"])
    saved = Path.home() / "x.json"
    assert saved.is_file()
    main(["--dry-run", "--output=~/x.json"])
    assert str(saved) in capsys.readouterr().err


@pytest.mark.parametrize(
    ("flags", "mood", "mode", "strength"),
    [
        ([], "cool", "light", "0.5"),
        (["-m", "warm,vibrant"], "warm", "light", "0.5"),
        (["--mode", "dark", "--light"], "cool", "dark", "0.5"),
        (["--strength", "0"], "cool", "light", "0"),
    ],
    ids=[
        "config",
        "moods flag",
        "mode flag, which wins over --light",
        "strength flag",
    ],
)
def test_defaults_unless_flag_given(image, capsys, flags, mood, mode, strength):
    """A run with [defaults] gives the scheme of a run with every setting as a flag."""
    run = [str(image), "-q", "-o", "-"]
    main([*run, "-m", mood, "--mode", mode, "--strength", strength])
    expected = capsys.readouterr().out
    _write_config(
        '[defaults]\nmoods = ["cool", "muted"]\nmode = "light"\nstrength = 0.5\n'
    )
    main([*run, *flags])
    assert capsys.readouterr().out == expected


def test_overrides_pin_an_image_run_and_leave_a_scheme_file(
    image, sample_scheme, tmp_path, capsys
):
    config = tmp_path / "pins.toml"
    config.write_text(
        '[overrides]\nbackground = "#000000"\ncursor = "#ffcc00"\n', encoding="utf-8"
    )
    liked = tmp_path / "liked.json"
    sample_scheme.write(str(liked))
    flags = ["--config", str(config), "-q", "-o", "-"]
    main([str(image), *flags])
    data = json.loads(capsys.readouterr().out)
    assert data["colors"]["color0"] == "#000000"
    assert data["special"]["cursor"] == "#ffcc00"
    main(["--scheme", str(liked), *flags])
    assert json.loads(capsys.readouterr().out) == sample_scheme.to_json()


@pytest.mark.parametrize(
    ("name", "pins", "named"),
    [
        ("gray", 'background = "#2e3440"', ["no color, so"]),
        ("gray", 'color1 = "#550000"', ["no color, so", "color1 (red) is pinned"]),
        (
            "blocks",
            'background = "#666666"\ncolor1 = "#ff0000"',
            ["the pinned background #666666", "color1 (red) is pinned"],
        ),
        ("blocks", 'foreground = "#ffffff"', []),
    ],
    ids=[
        "gray wallpaper",
        "gray wallpaper, unreadable slot",
        "middle background, unreadable slot",
        "no room for color15",
    ],
)
def test_report_on_pinned_colors(image_paths, capsys, name, pins, named):
    """The lines that help, in this order, and none about similar colors."""
    _write_config(f"[overrides]\n{pins}\n")
    main([str(image_paths[name]), "--no-preview", "-o", "-", "--mode", "auto"])
    err = capsys.readouterr().err
    report = _palette_report(err)
    assert len(report) == len(named)
    assert all(text in line for text, line in zip(named, report, strict=True))
    # A pinned background decides the mode, not the image.
    assert ("Picked" in err) is ("background" not in pins)


@pytest.mark.parametrize(
    ("pins", "min_contrast", "no_room"),
    [
        ('background = "#cb4b16"', "4.5", True),
        ('background = "#cb4b16"\nforeground = "#ffffff"', "7.0", True),
        ('background = "#666666"', "4.5", False),
        ('background = "#666666"\nforeground = "#ffffff"', "7.0", False),
    ],
    ids=["no room", "no room, pinned text", "room", "room, pinned text"],
)
def test_pinned_background_with_no_room(
    image_paths, capsys, pins, min_contrast, no_room
):
    """The text is no sign of it: at 4.5 it has its target, and it can be pinned."""
    _write_config(f"[overrides]\n{pins}\n")
    flags = ["--no-preview", "-o", "-", "--min-contrast", min_contrast]
    main([str(image_paths["blocks"]), *flags])
    report = _palette_report(capsys.readouterr().err)
    assert ("the pinned background" in report[0]) is no_room
    assert any("very similar" in line for line in report) is not no_room
    assert not any("no color," in line for line in report)


@pytest.mark.parametrize(
    ("flags", "config_contents", "data_contents"),
    [
        (["-q"], [], []),
        (
            ["--no-preview", "--apply", "--no-hooks"],
            ["config.toml"],
            ["colors.Xresources", "colors.sh"],
        ),
    ],
    ids=["quiet", "apply"],
)
def test_json_is_all_of_stdout(image, capsys, flags, config_contents, data_contents):
    main([str(image), "-o", "-", *flags])
    json.loads(capsys.readouterr().out)
    assert _contents(config_dir()) == config_contents
    assert _contents(data_dir()) == data_contents


@pytest.mark.parametrize(
    ("terminals", "asked"),
    [(["stdin", "stderr"], True), (["stdin"], False)],
    ids=["terminal", "stderr not a terminal"],
)
def test_selection_asks_on_stderr(image, monkeypatch, capsys, terminals, asked):
    """stdout holds only the JSON; colorice asks only where the question shows."""
    for name in terminals:
        monkeypatch.setattr(getattr(sys, name), "isatty", lambda: True)
    answers = ["two", "2"]
    # No parameter, so a prompt given to input() fails the test.
    monkeypatch.setattr("builtins.input", lambda: answers.pop(0))
    moods = ["vibrant", "warm"]
    main([str(image), "-m", ",".join(moods), "-o", "-"])
    out, err = capsys.readouterr()
    data = json.loads(out)
    chosen = ColorScheme(data["wallpaper"], data["mood"], [*data["colors"].values()])
    position = 2 if asked else 1
    assert chosen.mood == moods[position - 1]
    assert answers == ([] if asked else ["two", "2"])
    assert (preview_palette(chosen, position, len(moods)) in err) is asked
    assert err.count("  Select palette (1-2): ") == (2 if asked else 0)
    assert ("  Please enter a number between 1 and 2\n" in err) is asked


def test_apply_writes_into_existing_app_folders(saved_scheme, capsys):
    kitty = _app_folder("kitty")
    nvim = _app_folder("nvim")
    _write_user_template("kitty.conf", "mine {background}\n")
    main(["--apply", "--no-hooks"])
    out, err = capsys.readouterr()
    assert out == ""
    assert "  Rendered 4 templates\n" in err
    rendered = (kitty / "colorice.conf").read_text(encoding="utf-8")
    assert rendered == f"mine {saved_scheme.background}\n"
    assert _contents(nvim / "colors") == ["colorice.lua"]
    sh = Path(data_dir(), "colors.sh").read_text(encoding="utf-8")
    assert saved_scheme.background in sh
    assert _contents(data_dir()) == [
        "backups",
        "colors.Xresources",
        "colors.json",
        "colors.sh",
    ]
    # An app without a folder gets nothing, and no folder is made for it.
    assert _contents(config_home()) == ["colorice", "kitty", "nvim"]
    assert _contents(Path.home()) == [".config", ".local"]


_VIM_FILES = ["autoload/airline/themes/colorice.vim", "colors/colorice.vim"]


@pytest.mark.parametrize(
    ("folders", "target", "files"),
    [
        ([".vim"], ".vim", _VIM_FILES),
        ([".config/vim"], ".config/vim", _VIM_FILES),
        ([".vim", ".config/vim"], ".vim", _VIM_FILES),
        ([".config/dunst"], ".config/dunst", ["dunstrc.d/99-colorice.conf"]),
    ],
    ids=["vim in home", "vim in config home", "vim in both", "dunst"],
)
def test_files_go_into_the_first_existing_folder(saved_scheme, folders, target, files):
    home = Path.home()
    for folder in folders:
        (home / folder).mkdir(parents=True)
    main(["--apply", "--no-hooks"])
    written = sorted(
        path.relative_to(home).as_posix()
        for folder in folders
        for path in (home / folder).rglob("*")
        if path.is_file()
    )
    assert written == [f"{target}/{name}" for name in files]


def test_entry_takes_the_place_of_its_bundled_row(saved_scheme, tmp_path, capsys):
    """The entry is written and the row is not; [variables] reach rows and entries."""
    kitty = _app_folder("kitty")
    _write_user_template("kitty.conf", "font {font}\n")
    _write_user_template("colors.sh", "font {font}\n")
    output = tmp_path / "kitty.conf"
    _write_config(
        '[variables]\nfont = "Monospace 10"\n'
        '[[templates]]\nname = "my-kitty"\ninput = "kitty.conf"\n'
        f"output = {json.dumps(str(output))}\n"
    )
    main(["--apply", "--no-hooks", "--dry-run"])
    out = capsys.readouterr().out.splitlines()
    [row] = [line for line in out if line.startswith("  [dry-run] kitty.conf ")]
    assert "my-kitty" in row
    main(["--apply", "--no-hooks"])
    for path in (output, Path(data_dir(), "colors.sh")):
        assert path.read_text(encoding="utf-8") == "font Monospace 10\n"
    assert _contents(kitty) == []


def test_dry_run_lists_every_row_and_writes_nothing(image, capsys):
    kitty = _app_folder("kitty")
    _write_user_template("kitty.conf", "mine\n")
    main([str(image), "--no-preview", "--dry-run", "--no-hooks"])
    out = capsys.readouterr().out.splitlines()
    rows = {line.split()[1]: line for line in out if line.startswith("  [dry-run] ")}
    assert list(rows) == [row.template for row in BUNDLED_TEMPLATES]
    assert "kitty/colorice.conf" in rows["kitty.conf"]
    assert rows["kitty.conf"].endswith(" (your copy)")
    assert out[out.index(rows["kitty.conf"]) + 1] == "    include colorice.conf"
    assert "~/.config/foot" in rows["foot.ini"]
    assert "colorice.ini" not in rows["foot.ini"]
    assert _contents(kitty) == []
    assert _contents(data_dir()) == []


def test_first_apply_prints_lines_for_created_files(saved_scheme, capsys):
    _app_folder("kitty")
    main(["--apply", "--no-hooks"])
    first = capsys.readouterr().err
    main(["--apply", "--no-hooks"])
    second = capsys.readouterr().err
    assert first.count("include colorice.conf") == 1
    # The data folder's files belong to no app, so they get no line here.
    assert "xrdb" not in first
    assert "include colorice.conf" not in second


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


def test_init_force_without_answer_changes_nothing(monkeypatch, capsys):
    main(["--init"])
    _write_config("mine\n")
    # End of file at once, as from an empty pipe: input() raises EOFError.
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    main(["--init", "--force"])
    assert Path(default_config_path()).read_text(encoding="utf-8") == "mine\n"
    assert "Aborted." in capsys.readouterr().out.splitlines()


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
