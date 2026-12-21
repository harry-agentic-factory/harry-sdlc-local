"""`convert`: turn source documents into markdown, with readers the engine installs for itself.

The engine stays standard library only. The document readers (`markitdown`, `pdfplumber`, listed in
`claude/skills/tech-brain/scripts/requirements.txt`) live in a private virtual environment of the engine,
`$HARRY_SDLC_HOME/tools` (or `$HARRY_SDLC_TOOLS`), created on first use: no pip step for the person, nothing
installed in their own Python. When it cannot be created (offline, blocked index), the conversion still runs
with the interpreter of the engine and the script's built-in readers (docx, pptx, xlsx), and says so.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import time
from pathlib import Path

from .gitio import BrainError

ENGINE = Path(__file__).resolve().parents[3]
SCRIPTS = ENGINE / "claude" / "skills" / "tech-brain" / "scripts"
SCRIPT = SCRIPTS / "convert_sources.py"
REQUIREMENTS = SCRIPTS / "requirements.txt"


def tools_dir() -> Path:
    if os.environ.get("HARRY_SDLC_TOOLS"):
        return Path(os.environ["HARRY_SDLC_TOOLS"]).expanduser()
    home = os.environ.get("HARRY_SDLC_HOME") or str(Path.home() / ".local" / "share" / "harry-sdlc")
    return Path(home).expanduser() / "tools"


def tools_python(root: Path) -> Path | None:
    for candidate in (root / "bin" / "python", root / "Scripts" / "python.exe"):
        if candidate.exists():
            return candidate
    return None


def _stamp() -> str:
    return hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest()[:16]


#: After a failed setup, how long a conversion runs on the built-in readers without trying again. Offline, every
#: `convert` otherwise paid a venv creation and a pip timeout before converting anything.
RETRY_AFTER = 24 * 3600


def setup(timeout: int = 900, *, force: bool = False) -> dict:
    """Create or refresh the readers' environment. Returns {status, python, detail}; never raises on pip.
    A failure is remembered for RETRY_AFTER; `force` (`sdlc brain convert --setup`) tries again at once."""
    if not SCRIPT.exists() or not REQUIREMENTS.exists():
        raise BrainError("convert_unavailable", f"converter not found in the engine: {SCRIPT}")
    root = tools_dir()
    stamp = root / ".requirements"
    failed_mark = root.parent / f".{root.name}-setup-failed"
    py = tools_python(root)
    if py is not None and stamp.exists() and stamp.read_text(encoding="utf-8").strip() == _stamp():
        return {"status": "ready", "python": str(py), "detail": ""}
    if not force and failed_mark.exists():
        lines = failed_mark.read_text(encoding="utf-8").splitlines()
        if lines and lines[0] == _stamp() and time.time() - failed_mark.stat().st_mtime < RETRY_AFTER:
            return {"status": "failed", "python": None,
                    "detail": f"last setup failed, not retried before 24 h (`sdlc brain convert --setup` retries now): "
                              f"{' '.join(lines[1:])[:300]}"}
    res = _install(root, py, timeout)
    if res["status"] == "failed":
        failed_mark.parent.mkdir(parents=True, exist_ok=True)
        failed_mark.write_text(f"{_stamp()}\n{res['detail']}\n", encoding="utf-8")
    else:
        failed_mark.unlink(missing_ok=True)
        stamp.write_text(_stamp() + "\n", encoding="utf-8")
    return res


def _install(root: Path, py: Path | None, timeout: int) -> dict:
    try:
        if py is None:
            subprocess.run([sys.executable, "-m", "venv", str(root)], check=True, capture_output=True,
                           text=True, timeout=300)
            py = tools_python(root)
        if py is None:
            return {"status": "failed", "python": None, "detail": f"no interpreter in {root}"}
        subprocess.run([str(py), "-m", "pip", "install", "--disable-pip-version-check", "-q", "-r",
                        str(REQUIREMENTS)], check=True, capture_output=True, text=True, timeout=timeout)
    except subprocess.CalledProcessError as err:
        tail = (err.stderr or err.stdout or "").strip().splitlines()[-3:]
        return {"status": "failed", "python": None, "detail": " | ".join(tail)[:500]}
    except (OSError, subprocess.TimeoutExpired) as err:
        return {"status": "failed", "python": None, "detail": str(err)[:500]}
    return {"status": "installed", "python": str(py), "detail": ""}


def convert(args: list[str], *, no_setup: bool = False) -> dict:
    """Run the converter with the readers' environment (set up if needed), else the engine's interpreter."""
    if not SCRIPT.exists():
        raise BrainError("convert_unavailable", f"converter not found in the engine: {SCRIPT}")
    env = {"status": "skipped", "python": None, "detail": "--no-setup"} if no_setup else setup()
    py = env["python"] or sys.executable
    readers = "engine tools" if env["python"] else "built-in only (" + env["status"] + ")"
    run_env = dict(os.environ, PYTHONUTF8="1")
    # The script's report goes to stderr for the person, and its last line into the result: stdout carries
    # the JSON of `sdlc` alone, so that a caller can parse it.
    proc = subprocess.run([str(py), str(SCRIPT), *args], env=run_env, stdout=subprocess.PIPE, text=True,
                          encoding="utf-8", errors="replace")
    sys.stderr.write(proc.stdout)
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    return {"readers": readers, "python": str(py), "setup": env["status"], "detail": env["detail"],
            "summary": lines[-1] if lines else "", "exit": proc.returncode}
