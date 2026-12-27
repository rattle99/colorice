"""Safe text file output.

Every write to a regular file goes to a temporary file beside the target,
which is then renamed over it, so a reader sees the old content or the new,
never part of either. A FIFO, a device and any path under /dev/ or /proc/ are
written into, as open() would, and a read-only file is refused, as open() would.

A target outside colorice's own config, data and cache folders belongs to the
user. The first write to such a path leaves a record in the backups folder:
a copy of the file when it existed, an empty marker when colorice created it.
The record is never replaced, so the copy keeps the file as it was before
colorice first touched it.
"""

import contextlib
import errno
import hashlib
import os
import secrets
import stat
from dataclasses import dataclass

from colorice.paths import cache_dir, config_dir, data_dir

# Names here stand for devices and open files, such as /dev/stdout and
# /proc/self/fd/1, so a file there is written into, never renamed over.
_OPEN_FILE_FOLDERS = ("/dev/", "/proc/")


@dataclass(frozen=True)
class WriteResult:
    """Whether the write created the file, and the backup it made, if any."""

    created: bool
    backup: str | None


def write_text(path: str, text: str) -> WriteResult:
    """Replace the file at path, or the file a link there points to, with UTF-8 text."""
    # Stat the path as given: it follows links, and /proc/self/fd links resolve
    # to names that do not exist.
    info = _stat(path)
    if info is not None and not _is_replaceable(info, path):
        # A FIFO or a device such as /dev/stdout must be written into, as
        # open() would, not replaced by a rename.
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return WriteResult(created=False, backup=None)
    target = os.path.realpath(path)
    if info is not None and not os.access(path, os.W_OK):
        # A rename would replace a file its owner made read-only; open() refuses.
        raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), path)
    # Encoded first, so text that cannot be encoded fails before any record exists.
    data = text.encode("utf-8")
    created = info is None
    mode = None if info is None else stat.S_IMODE(info.st_mode)
    record = _missing_record(target)
    if record is not None:
        # Made before the write, so the old content is kept before it is replaced.
        _write_atomically(record, b"" if created else _read_bytes(target), mode)
    try:
        _write_atomically(target, data, mode)
    except OSError:
        # Nothing was renamed, so the record would describe a write that never
        # happened. Other exceptions may land after the rename and keep it.
        if record is not None:
            os.remove(record)
        raise
    return WriteResult(created=created, backup=None if created else record)


def _stat(path: str) -> os.stat_result | None:
    """The stat of path, following links, or None when nothing is there."""
    try:
        return os.stat(path)
    except FileNotFoundError:
        return None


def _is_replaceable(info: os.stat_result, path: str) -> bool:
    """True for a regular file that a rename can replace."""
    # A redirected /dev/stdout stats as the regular file open behind it. Its
    # name is judged as given, not resolved: Linux resolves it through
    # /proc/self/fd to the redirected file itself, which a rename would replace.
    return stat.S_ISREG(info.st_mode) and not os.path.abspath(path).startswith(
        _OPEN_FILE_FOLDERS
    )


def _missing_record(target: str) -> str | None:
    """The record a target still needs: None if it is colorice's own or has one."""
    if _is_own(target):
        return None
    digest = hashlib.sha256(os.fsencode(target)).hexdigest()[:12]
    name = f"{os.path.basename(target)}.{digest}"
    record = os.path.join(data_dir(), "backups", name)
    return None if os.path.lexists(record) else record


def _is_own(target: str) -> bool:
    """True when target lies inside colorice's config, data or cache folder."""
    folders = (os.path.realpath(d) for d in (config_dir(), data_dir(), cache_dir()))
    return any(os.path.commonpath([target, folder]) == folder for folder in folders)


def _read_bytes(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read()


def _write_atomically(dest: str, data: bytes, mode: int | None) -> None:
    """Write data beside dest and rename it over dest.

    mode None leaves a new file's permission bits to the umask.
    """
    folder = os.path.dirname(dest)
    os.makedirs(folder, exist_ok=True)
    temp = os.path.join(folder, f".{os.path.basename(dest)}.{secrets.token_hex(4)}.tmp")
    # Not tempfile.mkstemp: its files are 0600. Asking for 0666 lets the umask
    # decide, exactly as it does for a file made by open().
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
    try:
        with open(fd, "wb") as f:
            # Before the data, so the content is never readable more widely than dest.
            if mode is not None:
                os.chmod(temp, mode)
            f.write(data)
        os.replace(temp, dest)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(temp)
        raise
