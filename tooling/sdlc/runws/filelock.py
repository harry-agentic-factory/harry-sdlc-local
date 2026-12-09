"""An exclusive, blocking lock on an open file, on POSIX and on Windows.

`fcntl` does not exist in a Windows Python. Importing it at module level made every `sdlc` command
fail there with `{"error": "No module named 'fcntl'"}` -- the CLI builds its sub-parsers by importing
`sdlc.runws`, which reaches this storage layer, so even `sdlc --version` died.

The platform is detected by what it provides, not by its name: `sys.platform` reports `win32` for a
Python built for Windows but `cygwin` for a Cygwin one, which runs on Windows and does have `fcntl`.
Asking for the module answers the only question that matters. `BACKEND` names the branch taken.

Both branches block until the lock is held and are released by `unlock`. On Windows the lock is taken
on one byte, which `LockFile` allows past the end of the file; `msvcrt.locking` gives up after ten
seconds, so the wait is a loop, to match the unbounded wait of `flock`.
"""
from __future__ import annotations

from typing import IO

try:
    import fcntl
    BACKEND = "fcntl"
except ImportError:                                 # Windows
    import msvcrt
    BACKEND = "msvcrt"


def lock(f: IO[bytes]) -> None:
    """Takes the exclusive lock on `f`, waiting as long as another holder keeps it."""
    if BACKEND == "fcntl":
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        return
    f.seek(0)
    while True:
        try:
            msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
            return
        except OSError:                             # ten seconds elapsed, the holder is still there
            continue


def unlock(f: IO[bytes]) -> None:
    """Releases the lock taken by `lock`."""
    if BACKEND == "fcntl":
        fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        return
    f.seek(0)
    msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
