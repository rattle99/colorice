"""Atomic writes, kept permissions, and the one-time backup of foreign files."""

import os
import stat
from pathlib import Path

import pytest

from colorice.output import write_text
from colorice.paths import cache_dir, config_dir, data_dir


def _backups() -> list[str]:
    folder = os.path.join(data_dir(), "backups")
    return os.listdir(folder) if os.path.isdir(folder) else []


def _bits(path: Path | str) -> int:
    return stat.S_IMODE(os.stat(path).st_mode)


def test_foreign_file_is_backed_up_once(tmp_path):
    target = tmp_path / "dunstrc"
    target.write_text("mine\n")
    first = write_text(str(target), "one\n")
    second = write_text(str(target), "two\n")
    assert not first.created
    assert second.backup is None
    assert _backups() == [os.path.basename(first.backup)]
    assert Path(first.backup).read_text() == "mine\n"
    assert target.read_text() == "two\n"


def test_new_foreign_file_is_never_backed_up(tmp_path):
    target = tmp_path / "new" / "theme.conf"
    first = write_text(str(target), "one\n")
    second = write_text(str(target), "two\n")
    assert (first.created, first.backup) == (True, None)
    assert (second.created, second.backup) == (False, None)
    assert target.read_text() == "two\n"


@pytest.mark.parametrize("folder", [config_dir, data_dir, cache_dir])
def test_own_file_gets_no_record(folder):
    target = os.path.join(folder(), "colors.json")
    write_text(target, "one\n")
    write_text(target, "two\n")
    assert Path(target).read_text() == "two\n"
    assert _backups() == []


@pytest.mark.parametrize("dangling", [False, True], ids=["existing", "dangling"])
def test_symlink_stays_a_link(tmp_path, dangling):
    real = tmp_path / "real" / "kitty.conf"
    if not dangling:
        real.parent.mkdir()
        real.write_text("old\n")
    link = tmp_path / "link.conf"
    link.symlink_to(real)
    write_text(str(link), "new\n")
    assert link.is_symlink()
    assert real.read_text() == "new\n"


@pytest.mark.parametrize("bits", [None, 0o600, 0o755], ids=["new", "0600", "0755"])
def test_permission_bits(tmp_path, bits):
    target = tmp_path / "target"
    if bits is not None:
        target.write_text("old\n")
        target.chmod(bits)
    result = write_text(str(target), "new\n")
    if bits is None:
        plain = tmp_path / "plain"
        plain.write_text("")
        assert _bits(target) == _bits(plain)
    else:
        assert _bits(target) == _bits(result.backup) == bits


def test_fifo_is_written_into():
    os.makedirs(data_dir())
    fifo = os.path.join(data_dir(), "pipe")
    os.mkfifo(fifo)
    # Non-blocking, so a regression that skips the FIFO fails instead of hanging.
    reader = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)
    try:
        write_text(fifo, "new\n")
        assert os.read(reader, 64) == b"new\n"
    finally:
        os.close(reader)
    assert stat.S_ISFIFO(os.stat(fifo).st_mode)


def test_dev_fd_path_is_written_into(tmp_path):
    # /dev/fd/N stats as the regular file open behind it, and on Linux it
    # resolves to that file's own name.
    target = tmp_path / "out.json"
    fd = os.open(target, os.O_WRONLY | os.O_CREAT)
    try:
        write_text(f"/dev/fd/{fd}", "new\n")
    finally:
        os.close(fd)
    assert target.read_text() == "new\n"
    # A rename would have backed the foreign file up first.
    assert _backups() == []


@pytest.mark.skipif(os.geteuid() == 0, reason="root can write to a read-only file")
def test_read_only_file_is_refused(tmp_path):
    target = tmp_path / "locked.conf"
    target.write_text("mine\n")
    target.chmod(0o444)
    with pytest.raises(PermissionError):
        write_text(str(target), "new\n")
    assert target.read_text() == "mine\n"
    assert _backups() == []


@pytest.mark.parametrize(
    ("own", "existing"),
    [(True, True), (False, True), (False, False)],
    ids=["own", "foreign", "new-foreign"],
)
def test_failed_write_leaves_target_alone(monkeypatch, tmp_path, own, existing):
    folder = data_dir() if own else str(tmp_path / "foreign")
    target = os.path.join(folder, "colors.json")
    if existing:
        os.makedirs(folder)
        Path(target).write_text("old\n")
    real_replace = os.replace

    def fail_on_target(src: str, dst: str) -> None:
        if dst == os.path.realpath(target):
            raise OSError("disk full")
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", fail_on_target)
    with pytest.raises(OSError, match="disk full"):
        write_text(target, "new\n")
    expected = {"colors.json": "old\n"} if existing else {}
    assert {n: Path(folder, n).read_text() for n in os.listdir(folder)} == expected
    assert _backups() == []
