"""`claude/scripts/python3.sh`: which interpreter the engine runs with, and which it refuses.

Origin: on a Windows machine `python3` does not exist (python.org ships `python.exe` and `py`), and on
a Mac `python3` is often the 3.9 of the system. The first failed at once; the second answered
`--version`, answered the state commands, then raised TypeError the first time an agent wrote a
document. A candidate is now accepted only when it runs and reaches the floor.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "claude" / "scripts" / "python3.sh"
PYPROJECT = ROOT / "tooling" / "pyproject.toml"
BASH = shutil.which("bash") or "/bin/bash"   # the probed PATH may not hold bash itself


def resolve(env: dict | None = None, path: str | None = None) -> subprocess.CompletedProcess:
    """Sources the script and calls `sdlc_python`, in a controlled environment."""
    environment = {"PATH": path if path is not None else "/usr/bin:/bin"}
    environment.update(env or {})
    # encoding explicite : `text=True` decode dans l'encodage de la machine, cp1252 sous Windows,
    # et les messages du resolveur sont accentues.
    return subprocess.run([BASH, "-c", f'. "{SCRIPT}"; sdlc_python'], capture_output=True,
                          encoding="utf-8", errors="replace", env=environment)


def fake_python(directory: Path, name: str, version: str) -> Path:
    """An interpreter that reports `version` to both probes of the resolver and runs nothing else."""
    major, minor = (int(x) for x in version.split(".")[:2])
    script = directory / name
    script.write_text(
        "#!/bin/sh\n"
        'case "$2" in\n'
        f'  *"print("*) echo "{version}" ;;\n'
        f'  *) [ {major} -gt 3 ] || {{ [ {major} -eq 3 ] && [ {minor} -ge "$(echo "$2" | '
        "sed -n 's/.*>= (3, \\([0-9]*\\)).*/\\1/p')\" ]; } ;;\n"
        "esac\n"
    )
    script.chmod(0o755)
    return script


def test_floor_matches_requires_python():
    """A single source: the script's floor and `requires-python` must not drift apart."""
    declared = re.search(r'requires-python\s*=\s*">=(\d+\.\d+)"', PYPROJECT.read_text()).group(1)
    in_script = re.search(r'^SDLC_PYTHON_MIN="(\d+\.\d+)"', SCRIPT.read_text(), re.M).group(1)
    assert in_script == declared


def test_accepts_the_interpreter_running_the_tests():
    r = resolve({"SDLC_PYTHON": sys.executable})
    assert r.returncode == 0 and r.stdout.strip() == sys.executable


def test_refuses_an_explicit_interpreter_below_the_floor(tmp_path):
    old = fake_python(tmp_path, "python", "3.9.6")
    r = resolve({"SDLC_PYTHON": str(old)})
    assert r.returncode == 1
    assert "3.9.6" in r.stderr and "3.11" in r.stderr


def test_refuses_an_explicit_interpreter_that_does_not_run(tmp_path):
    r = resolve({"SDLC_PYTHON": str(tmp_path / "nowhere")})
    assert r.returncode == 1 and "n'est pas un interpréteur Python utilisable" in r.stderr


def test_skips_a_candidate_below_the_floor_and_takes_the_next(tmp_path):
    """python3 too old, python recent: the fall-through must find the recent one."""
    fake_python(tmp_path, "python3", "3.9.6")
    fake_python(tmp_path, "python", "3.12.1")
    r = resolve(path=f"{tmp_path}:/usr/bin:/bin")
    assert r.returncode == 0 and r.stdout.strip() == "python"


def test_names_what_was_found_when_every_candidate_is_too_old(tmp_path):
    fake_python(tmp_path, "python3", "3.9.6")
    r = resolve(path=f"{tmp_path}")
    assert r.returncode == 1
    assert "python3 (3.9.6)" in r.stderr and "SDLC_PYTHON" in r.stderr


def test_says_so_when_there_is_no_interpreter_at_all(tmp_path):
    r = resolve(path=str(tmp_path))
    assert r.returncode == 1 and "aucun interpréteur Python dans le PATH" in r.stderr


@pytest.mark.parametrize("name", ["bin/sdlc", "install.sh"])
def test_both_entry_points_source_the_resolver(name):
    assert "claude/scripts/python3.sh" in (ROOT / name).read_text()
