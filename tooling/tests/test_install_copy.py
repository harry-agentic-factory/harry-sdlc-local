"""scripts/install-copy.sh in a throwaway HOME: what it copies, and what it must never touch."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import enginefx as fx

COPY_SH = fx.SCRIPTS / "install-copy.sh"


def run_copy(home: Path) -> subprocess.CompletedProcess[str]:
    # The script writes its wrappers in the first of /usr/local/bin, ~/.local/bin that is on PATH and
    # writable: a CI runner has a writable /usr/local/bin. Keep it off PATH and put the throwaway
    # ~/.local/bin first, so the wrappers land in the throwaway HOME and never on the machine.
    local_bin = home / ".local" / "bin"
    local_bin.mkdir(parents=True, exist_ok=True)
    path = os.pathsep.join([str(local_bin), *(d for d in os.environ["PATH"].split(os.pathsep)
                                               if d.rstrip("/") != "/usr/local/bin")])
    env = {"HOME": str(home), "CLAUDE_HOME": str(home / ".claude"), "PATH": path,
           "PYTHONDONTWRITEBYTECODE": "1"}
    proc = subprocess.run(["bash", str(COPY_SH), str(fx.ENGINE_ROOT)], env=env, capture_output=True, text=True,
                          cwd=home)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return proc


def test_a_folder_of_the_user_with_an_engine_name_is_never_touched(tmp_path):
    """The engine ships `commands/brain/`: a user's own folder of that name was removed (`rm -rf`) and replaced."""
    home = tmp_path / "home"
    own = home / ".claude" / "commands" / "brain"
    own.mkdir(parents=True)
    (own / "my-own.md").write_text("mine\n")
    proc = run_copy(home)
    assert sorted(p.name for p in own.iterdir()) == ["my-own.md"]
    assert f"ignoré, pas installé par ce script : {own}" in proc.stderr
    manifest = (home / ".claude" / "sdlc" / ".copy-manifest").read_text().splitlines()
    assert "commands/brain" not in manifest and "commands/implement.md" in manifest
    # a second run keeps it too, and never lists it as something to retire
    proc = run_copy(home)
    assert (own / "my-own.md").read_text() == "mine\n" and "retiré" not in proc.stdout


def test_what_it_installed_is_refreshed_and_both_commands_exist(tmp_path):
    home = tmp_path / "home"
    run_copy(home)
    brain = home / ".claude" / "commands" / "brain"
    (brain / "stale.md").write_text("left over\n")
    run_copy(home)                                    # its own entry: replaced by the engine's copy
    assert not (brain / "stale.md").exists() and (brain / "init.md").is_file()
    for cmd in ("sdlc", "tracker"):
        wrapper = home / ".local" / "bin" / cmd
        assert f'{fx.ENGINE_ROOT}/bin/{cmd}' in wrapper.read_text()
