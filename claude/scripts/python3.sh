# Resolves the Python 3 interpreter and echoes how to invoke it.
#
# `python3` is not a universal name: a Windows install from python.org provides `python.exe` and the
# `py` launcher, but no `python3.exe` (the Microsoft Store build does). Hardcoding `python3` made the
# `sdlc` command unusable in Git Bash on such a machine, with `env: python3: No such file or directory`.
#
# Order: $SDLC_PYTHON when set, then python3, then python when it is a 3.x, then the Windows launcher.
# An explicit $SDLC_PYTHON that does not answer is an error, never a silent fallback.
# Returns 1 when none answers, after saying on stderr which one was at fault: the caller only exits.
# Compatible with bash 3.2 and with sh.
sdlc_python() {
  _sdlc_is_py3() { $1 -c 'import sys; sys.exit(0 if sys.version_info[0] == 3 else 1)' >/dev/null 2>&1; }

  if [ -n "${SDLC_PYTHON:-}" ]; then
    if _sdlc_is_py3 "$SDLC_PYTHON"; then
      echo "$SDLC_PYTHON"
      return 0
    fi
    echo "sdlc: SDLC_PYTHON=\"$SDLC_PYTHON\" n'est pas un interpréteur Python 3 utilisable" >&2
    return 1
  fi
  if command -v python3 >/dev/null 2>&1; then
    echo python3
    return 0
  fi
  if command -v python >/dev/null 2>&1 && _sdlc_is_py3 python; then
    echo python
    return 0
  fi
  if command -v py >/dev/null 2>&1 && py -3 -c '' >/dev/null 2>&1; then
    echo "py -3"
    return 0
  fi
  echo "sdlc: aucun interpréteur Python 3 dans le PATH (cherché : python3, python, py -3)" >&2
  echo "sdlc: installe Python 3, ou désigne-le avec SDLC_PYTHON=/chemin/vers/python" >&2
  return 1
}
