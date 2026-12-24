"""A bad template or a failing hook never stops the run."""

import pytest

from colorice.config import ColoriceConfig, TemplateMapping
from colorice.templates.applicator import apply_all_templates
from colorice.templates.manifest import BUNDLED_TEMPLATES


@pytest.mark.parametrize(
    ("template", "output"),
    [
        ("missing.conf", "out.conf"),
        ("undecodable.conf", "out.conf"),
        ("colors.sh", "blocker/out.conf"),
    ],
    ids=["missing", "not utf-8", "unwritable output"],
)
def test_bad_entry_warns_and_run_continues(
    sample_scheme, tmp_path, capsys, template, output
):
    (tmp_path / "undecodable.conf").write_bytes(b"\xff\n")
    (tmp_path / "blocker").write_text("")
    good = str(tmp_path / "good.sh")
    config = ColoriceConfig(
        template_dir=str(tmp_path),
        templates=[
            TemplateMapping(name="bad", input=template, output=str(tmp_path / output)),
            TemplateMapping(name="good", input="colors.sh", output=good),
        ],
    )
    written = apply_all_templates(sample_scheme, config, quiet=True)
    assert len(written) == len(BUNDLED_TEMPLATES) + 1
    assert written[-1] == good
    assert len(capsys.readouterr().err.splitlines()) == 1


def test_hook_failure_no_crash(sample_scheme, tmp_path):
    """Hook that fails should warn but not abort."""
    output = str(tmp_path / "out.sh")
    config = ColoriceConfig(
        template_dir=str(tmp_path),
        templates=[
            TemplateMapping(
                name="test", input="colors.sh", output=output, hook="false"
            ),
        ],
    )
    written = apply_all_templates(sample_scheme, config, quiet=True)
    assert output in written  # template still applied despite hook failure
