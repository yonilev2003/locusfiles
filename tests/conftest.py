"""Test-wide settings.

The legacy local-embedder tests fake `sentence_transformers` in sys.modules; they pin the PyTorch route so a
machine that also has fastembed installed does not send them down the ONNX route and a real download."""

import sys
import types
from collections.abc import Iterator

import pytest


class _HomeAwareMonkeyPatch(pytest.MonkeyPatch):
    """`monkeypatch.setenv("HOME", folder)` is how the suite fakes a home, and on Windows it does nothing: `~` and
    `Path.home()` come from USERPROFILE there (Python ignores HOME since 3.8), so a test that meant a throwaway home got
    the runner's real one and its `~/Downloads` rule, its `~/.locus` kill switch and its index of the full home. On
    Windows a fake HOME now sets USERPROFILE to the same folder; on every other platform nothing changes."""

    def setenv(self, name: str, value: str, prepend: str | None = None) -> None:
        super().setenv(name, value, prepend)
        if name == "HOME" and sys.platform == "win32":
            super().setenv("USERPROFILE", value)


@pytest.fixture
def monkeypatch() -> Iterator[pytest.MonkeyPatch]:
    patch = _HomeAwareMonkeyPatch()
    yield patch
    patch.undo()


@pytest.fixture(autouse=True)
def _pin_local_backend_to_torch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOCUS_LOCAL_BACKEND", "torch")


@pytest.fixture(autouse=True)
def _allow_the_test_embedder(monkeypatch: pytest.MonkeyPatch) -> None:
    """LOCUS_EMBEDDER=hash is refused at runtime unless this is set (config.require_real_embedder); the tests use it."""
    monkeypatch.setenv("LOCUS_ALLOW_TEST_EMBEDDER", "1")


@pytest.fixture(autouse=True)
def _never_touch_the_real_data_dir(monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory):
    """Every test starts with LOCUS_DATA_DIR in its own temp folder (a test that needs another one sets it itself). The
    start-up migration, the kill-switch flag, the audit log and the policy file all live in the data folder; none of
    them may ever read or write the real `~/.locus` of whoever runs the suite."""
    from locus.config import get_settings

    monkeypatch.setenv("LOCUS_DATA_DIR", str(tmp_path_factory.mktemp("locus-data")))
    monkeypatch.delenv("LOCUS_DISABLED", raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(autouse=True, scope="module")
def _stop_the_chroma_systems_a_test_module_opened():
    """Every Chroma system keeps about 13 native threads until it is stopped, and nothing in the suite stopped them.
    macOS allows 4,096 threads in one process; with several hundred stores opened over a run the suite reached it, and
    the next `PersistentClient(...)` waited for ever. Stopping what a module opened, when the module is done, keeps
    the count where it was. The shared demo index (session scope) stays up."""
    try:
        from chromadb.api.shared_system_client import SharedSystemClient as shared
    except ImportError:
        yield
        return
    before = set(shared._identifier_to_system)
    yield
    for ident in set(shared._identifier_to_system) - before:
        if "demo-index" in str(ident):
            continue
        try:
            shared._identifier_to_system.pop(ident).stop()
        except Exception:  # noqa: BLE001 - a store a test left half open is not this fixture's problem
            pass
        shared._identifier_to_refcount.pop(ident, None)


@pytest.fixture(autouse=True)
def _account_tool_is_off_again_after_each_test():
    """`mcp_server.main()` registers `locus_account_status` when a key is set; a test that did so must not change the
    tool list another test sees (the default server has five tools)."""
    yield
    server = sys.modules.get("locus.mcp_server")
    if server is not None and getattr(server, "_account_tool_registered", False):
        server.apply_tool_set(types.SimpleNamespace(managed_api_key=None))


@pytest.fixture(scope="session")
def demo_index(tmp_path_factory):
    """The demo vault indexed once with HashEmbedder (tests/demo_index.py); read-only for the tests that share it."""
    from .demo_index import build_demo_index

    return build_demo_index(tmp_path_factory.mktemp("demo-index"))
