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


BRANCH_BASES = ("origin/main", "main")


def base_ref(repo: Path) -> str | None:
    """The branch's base, or None: a shallow checkout fetches the head alone and has none."""
    import subprocess
    for ref in BRANCH_BASES:
        if subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"],
                          capture_output=True, text=True).returncode == 0:
            return ref
    return None


def branch_diff(repo: Path, *args: str) -> list[str] | None:
    """`git diff <base>...HEAD`, or None when the clone holds no base to compare with.

    A reading that cannot run says so; it never returns an empty diff, which a caller would read as
    "nothing changed" and report green."""
    import subprocess
    ref = base_ref(repo)
    if ref is None:
        return None
    return subprocess.run(["git", "-C", str(repo), "diff", *args, f"{ref}...HEAD"],
                          capture_output=True, text=True, check=True).stdout.splitlines()


NO_BASE = "no base ref in this clone (shallow checkout): the diff control has nothing to compare with"
