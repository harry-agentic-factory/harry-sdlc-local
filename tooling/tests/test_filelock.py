"""The file lock on a platform without `fcntl` (Windows), replayed here by hiding the module.

Origin: on a Windows machine every `sdlc` command answered `{"error": "No module named 'fcntl'"}`,
`sdlc --version` included, because the CLI builds its sub-parsers by importing `sdlc.runws`.
"""
from __future__ import annotations

import importlib
import os
import sys
import types

import pytest

from sdlc.runws import filelock


@pytest.fixture
def windows(monkeypatch):
    """Reimports `filelock` as a Windows Python sees it: no `fcntl`, a recording `msvcrt`."""
    calls: list[tuple[str, int]] = []
    fake = types.ModuleType("msvcrt")
    fake.LK_LOCK, fake.LK_UNLCK = 1, 0
    fake.locking = lambda fd, mode, nbytes: calls.append(("locking", mode))
    monkeypatch.setitem(sys.modules, "fcntl", None)     # `import fcntl` now raises ImportError
    monkeypatch.setitem(sys.modules, "msvcrt", fake)
    monkeypatch.delitem(sys.modules, "sdlc.runws.filelock", raising=False)
    mod = importlib.import_module("sdlc.runws.filelock")
    yield mod, calls, fake
    monkeypatch.delitem(sys.modules, "sdlc.runws.filelock", raising=False)
    importlib.import_module("sdlc.runws.filelock")


def test_the_backend_is_the_one_the_platform_provides():
    assert filelock.BACKEND == ("msvcrt" if os.name == "nt" else "fcntl")


def test_lock_is_exclusive_and_released(tmp_path):
    path = tmp_path / ".lock"
    with open(path, "a+b") as f:
        filelock.lock(f)
        filelock.unlock(f)
    assert path.exists()


def test_windows_falls_back_to_msvcrt(windows):
    mod, calls, fake = windows
    assert mod.BACKEND == "msvcrt"
    with open(__file__, "rb") as f:
        mod.lock(f)
        mod.unlock(f)
    assert calls == [("locking", fake.LK_LOCK), ("locking", fake.LK_UNLCK)]


def test_windows_waits_while_the_holder_keeps_the_lock(windows):
    """`msvcrt.locking` gives up after ten seconds; the wait must be a loop, like `flock`."""
    mod, calls, fake = windows
    attempts = {"n": 0}

    def flaky(fd, mode, nbytes):
        attempts["n"] += 1
        if mode == fake.LK_LOCK and attempts["n"] < 3:
            raise OSError(36, "Resource deadlock avoided")
        calls.append(("locking", mode))

    fake.locking = flaky
    with open(__file__, "rb") as f:
        mod.lock(f)
    assert attempts["n"] == 3
    assert calls == [("locking", fake.LK_LOCK)]


def test_datarepo_imports_without_fcntl(monkeypatch):
    """The regression itself: the storage layer must import on a platform without `fcntl`."""
    fake = types.ModuleType("msvcrt")
    fake.LK_LOCK, fake.LK_UNLCK = 1, 0
    fake.locking = lambda fd, mode, nbytes: None
    monkeypatch.setitem(sys.modules, "fcntl", None)
    monkeypatch.setitem(sys.modules, "msvcrt", fake)
    for name in [m for m in list(sys.modules) if m.startswith("sdlc.runws")]:
        monkeypatch.delitem(sys.modules, name, raising=False)
    try:
        mod = importlib.import_module("sdlc.runws.datarepo")
        assert mod.filelock.BACKEND == "msvcrt"
    finally:
        for name in [m for m in list(sys.modules) if m.startswith("sdlc.runws")]:
            sys.modules.pop(name, None)
        importlib.import_module("sdlc.runws.datarepo")
