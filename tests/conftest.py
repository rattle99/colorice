"""Shared test fixtures and options."""

from pathlib import Path

import pytest

from colorice import hooks
from colorice.scheme import ColorScheme

# Kept before any test replaces it.
_EXECUTE = hooks.execute


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--update-golden",
        action="store_true",
        help="rewrite tests/golden/palettes.json from the current code before comparing",
    )


@pytest.fixture(autouse=True)
def isolated_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Point the home and XDG folders into tmp_path, so no test touches the real ones."""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(home / ".local" / "share"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(home / ".cache"))


@pytest.fixture(autouse=True)
def refuse_hooks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail any test that would execute a hook: the starter config signals real programs."""

    def refuse(name: str, command: str) -> None:
        pytest.fail(f"hook {name} would have run: {command}")

    monkeypatch.setattr(hooks, "execute", refuse)


@pytest.fixture
def hook_recorder(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    """Record each hook as (name, command) instead of executing it."""
    calls: list[tuple[str, str]] = []
    monkeypatch.setattr(
        hooks, "execute", lambda name, command: calls.append((name, command))
    )
    return calls


@pytest.fixture
def real_hooks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Execute hooks for real: only for tests of the executor, with their own commands."""
    monkeypatch.setattr(hooks, "execute", _EXECUTE)


@pytest.fixture(scope="session")
def image_paths(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """The path of every generated image, by image name."""
    # Imported here: the helpers load numpy, Pillow and scikit-learn, which a
    # run of one light test file should not pay for.
    from golden_helpers import write_images

    return write_images(tmp_path_factory.mktemp("images"))


@pytest.fixture(scope="session")
def extractions(image_paths: dict[str, Path]) -> dict:
    """The Extraction of every generated image, by image name."""
    from golden_helpers import extract_image

    return {name: extract_image(path) for name, path in image_paths.items()}


@pytest.fixture(scope="session")
def golden(request: pytest.FixtureRequest) -> dict[str, dict]:
    """The stored snapshot, rewritten first when --update-golden is given."""
    from golden_helpers import SNAPSHOT, read_snapshot, write_snapshot

    if request.config.getoption("--update-golden"):
        write_snapshot(request.getfixturevalue("extractions"))
    if not SNAPSHOT.exists():
        pytest.fail(
            f"{SNAPSHOT} is missing; run pytest with --update-golden", pytrace=False
        )
    return read_snapshot()


@pytest.fixture
def image(image_paths: dict[str, Path]) -> Path:
    """A generated gradient image."""
    return image_paths["gradient"]


@pytest.fixture
def sample_scheme() -> ColorScheme:
    """A scheme with 16 plausible hex colors."""
    return ColorScheme(
        wallpaper="/tmp/test.jpg",
        mood="vibrant",
        colors=[
            "#191724",
            "#ff4971",
            "#2ecc71",
            "#f1c40f",
            "#3498db",
            "#9b59b6",
            "#1abc9c",
            "#ecf0f1",
            "#34495e",
            "#e74c3c",
            "#27ae60",
            "#f39c12",
            "#2980b9",
            "#8e44ad",
            "#16a085",
            "#ffffff",
        ],
    )
