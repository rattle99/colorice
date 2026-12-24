"""Hooks: placeholders, which hooks run and in what order, and the executor."""

import dataclasses
import shlex

import pytest

from colorice import hooks
from colorice.config import ColoriceConfig, TemplateMapping
from colorice.templates.applicator import apply_all_templates


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("swww img {wallpaper}", "swww img '/walls/my wall'\"'\"'s.jpg'"),
        ("echo ${wallpaper}", "echo ${wallpaper}"),
        ("echo {{color0}} }}", "echo {{color0}} }}"),
        ("echo {unknown}", "echo {unknown}"),
        ("echo {background} {color1.strip}", "echo '#191724' ff4971"),
    ],
    ids=["quoted value", "shell variable", "doubled braces", "unknown", "modifier"],
)
def test_substitute(sample_scheme, command, expected):
    scheme = dataclasses.replace(sample_scheme, wallpaper="/walls/my wall's.jpg")
    assert hooks.substitute(command, scheme) == expected


def test_written_entries_then_table_in_order(sample_scheme, tmp_path, hook_recorder):
    (tmp_path / "blocker").write_text("")

    def entry(name: str, output: str, hook: str) -> TemplateMapping:
        return TemplateMapping(name, "colors.sh", str(tmp_path / output), hook)

    config = ColoriceConfig(
        template_dir=str(tmp_path),
        templates=[
            entry("one", "one.sh", "first"),
            entry("unwritten", "blocker/out.sh", "never"),
            entry("silent", "silent.sh", ""),
            entry("two", "two.sh", "second"),
        ],
        hooks={"zeta": "third", "off": "", "alpha": "fourth {font}"},
        variables={"font": "Monospace 10"},
    )
    apply_all_templates(sample_scheme, config, quiet=True)
    # The [variables] value with a space arrives as one shell word.
    assert hook_recorder == [
        ("one", "first"),
        ("two", "second"),
        ("zeta", "third"),
        ("alpha", "fourth 'Monospace 10'"),
    ]


def test_unfillable_hook_is_skipped(sample_scheme, hook_recorder, capsys):
    colors = ["nothex", *sample_scheme.colors[1:]]
    scheme = dataclasses.replace(sample_scheme, colors=colors)
    hooks.run(scheme, [], {"reload": "true"}, dry_run=False, quiet=False)
    assert hook_recorder == []
    assert "reload" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("command", "timeout", "shown"),
    [("echo oops >&2; exit 3", 10, "oops"), ("sleep 5", 1, "timed out")],
    ids=["non-zero exit", "timeout"],
)
def test_failed_hook_warns_and_next_still_runs(
    real_hooks, sample_scheme, tmp_path, monkeypatch, capsys, command, timeout, shown
):
    monkeypatch.setattr(hooks, "TIMEOUT", timeout)
    marker = tmp_path / "next-ran"
    table = {"first": command, "next": f"touch {shlex.quote(str(marker))}"}
    hooks.run(sample_scheme, [], table, dry_run=False, quiet=False)
    err = capsys.readouterr().err
    assert "first" in err
    assert shown in err
    assert marker.exists()
