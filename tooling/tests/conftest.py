"""Shared test setup.

Keep every test away from the real home directory. The tests isolate ``~/.claude/sdlc/projects.json`` and the
engine home with ``monkeypatch.setenv("HOME", ...)``. That is enough on Linux and macOS, where ``Path.home()``
reads ``HOME``; on Windows it reads ``USERPROFILE`` instead, so a test run wrote into the user's real registry.
On Windows, ``Path.home()`` is made to follow ``HOME`` too, and ``HOME`` defaults to a throwaway directory.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path_factory, monkeypatch):
    if os.name != "nt":
        yield
        return
    throwaway = tmp_path_factory.mktemp("home")
    drive, tail = os.path.splitdrive(str(throwaway))
    for name, value in (("HOME", str(throwaway)), ("USERPROFILE", str(throwaway)),
                        ("HOMEDRIVE", drive), ("HOMEPATH", tail or str(throwaway))):
        monkeypatch.setenv(name, value)     # USERPROFILE et HOMEDRIVE/HOMEPATH : ce que lit un ENFANT
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: cls(os.environ["HOME"])))
    yield
