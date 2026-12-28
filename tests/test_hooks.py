"""Hooks: placeholders, which hooks run and in what order, and the executor."""

import dataclasses
import shlex
from pathlib import Path

import pytest

from colorice import hooks
from colorice.config import ColoriceConfig, TemplateMapping
from colorice.scheme import ColorScheme
from colorice.templates.applicator import apply_all_templates


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("swww img {wallpaper}", "swww img '/walls/my wall'\"'\"'s.jpg'"),
        ("echo ${wallpaper}", "echo ${wallpaper}"),
        ("echo {{color0}} }}", "echo {{color0}} }}"),
        ("echo {unknown}", "echo {unknown}"),
        ("echo {background} {color1.strip}", "echo '#191724' ff4971"),
        ("echo prefer-{mode}", "echo prefer-dark"),
    ],
    ids=[
        "quoted value",
        "shell variable",
        "doubled braces",
        "unknown",
        "modifier",
        "mode",
    ],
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


def _next_runs_after(command: str, scheme: ColorScheme, tmp_path: Path) -> bool:
    """Run command as hook "first" with quiet on, then hook "next"; whether next ran."""
    marker = tmp_path / "next-ran"
    table = {"first": command, "next": f"touch {shlex.quote(str(marker))}"}
    hooks.run(scheme, [], table, dry_run=False, quiet=True)
    return marker.exists()


@pytest.mark.parametrize(
    ("command", "timeout", "shown"),
    [
        ("echo oops >&2; exit 3", 10, "exit status 3: oops"),
        # The line ends straight after the status: no colon.
        ("exit 4", 10, "exit status 4\n"),
        ("yes x | head -n 3000 >&2; echo last >&2; exit 5", 10, "last"),
        ("sleep 5", 1, "timed out"),
    ],
    ids=["non-zero exit", "no stderr text", "long stderr", "timeout"],
)
def test_failed_hook_warns_and_next_still_runs(
    real_hooks, sample_scheme, tmp_path, monkeypatch, capsys, command, timeout, shown
):
    monkeypatch.setattr(hooks, "TIMEOUT", timeout)
    assert _next_runs_after(command, sample_scheme, tmp_path)
    err = capsys.readouterr().err
    assert "first" in err
    assert shown in err
    # Only the end of a long stderr is shown.
    assert len(err) < hooks.STDERR_TAIL + 100


def test_background_program_does_not_hold_the_hook(
    real_hooks, sample_scheme, tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(hooks, "TIMEOUT", 1)
    assert _next_runs_after("sleep 3 &", sample_scheme, tmp_path)
    assert capsys.readouterr().err == ""
