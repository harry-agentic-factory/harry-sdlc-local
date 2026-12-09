# Resolves the Python interpreter to run the engine with, and echoes how to invoke it.
#
# Two things are not given on every machine. The NAME: a Windows install from python.org provides
# `python.exe` and the `py` launcher, but no `python3.exe` (the Microsoft Store build does), so
# hardcoding `python3` made the `sdlc` command die on `env: python3: No such file or directory`.
# The VERSION: the engine evaluates annotations at runtime (`isinstance(x, dict | list)`), so an
# interpreter below the floor answers `--version`, answers the state commands, then raises TypeError
# the first time an agent writes a document -- a failure that does not look like a bad install.
#
# So a candidate is accepted only when it runs and reaches SDLC_PYTHON_MIN. Order: $SDLC_PYTHON when
# set, then python3, then python, then the Windows launcher; a candidate that is too old is skipped,
# not fatal, because the next one may be newer. An explicit $SDLC_PYTHON is the exception: too old or
# unusable, it is an error, never a silent fallback.
#
# Returns 1 when none qualifies, after saying on stderr what was found and what is needed: the caller
# only exits. SDLC_PYTHON_MIN mirrors `requires-python` of tooling/pyproject.toml, and a test fails if
# the two drift apart. Compatible with bash 3.2 and with sh.
SDLC_PYTHON_MIN="3.11"

sdlc_python() {
  _sdlc_min_major="${SDLC_PYTHON_MIN%%.*}"
  _sdlc_min_minor="${SDLC_PYTHON_MIN#*.}"
  _sdlc_rejected=""

  # 0 when $1 runs and reaches the floor; the version it reported lands in $_sdlc_found.
  _sdlc_ok() {
    _sdlc_found="$($1 -c 'import sys; print("%d.%d.%d" % sys.version_info[:3])' 2>/dev/null)" || return 1
    [ -n "$_sdlc_found" ] || return 1
    $1 -c "import sys; sys.exit(0 if sys.version_info[:2] >= ($_sdlc_min_major, $_sdlc_min_minor) else 1)" \
      >/dev/null 2>&1
  }

  if [ -n "${SDLC_PYTHON:-}" ]; then
    if _sdlc_ok "$SDLC_PYTHON"; then
      echo "$SDLC_PYTHON"
      return 0
    fi
    if [ -n "$_sdlc_found" ]; then
      echo "sdlc: SDLC_PYTHON=\"$SDLC_PYTHON\" est en $_sdlc_found, il faut $SDLC_PYTHON_MIN ou plus" >&2
    else
      echo "sdlc: SDLC_PYTHON=\"$SDLC_PYTHON\" n'est pas un interpréteur Python utilisable" >&2
    fi
    return 1
  fi

  for _sdlc_cand in python3 python "py -3"; do
    case "$_sdlc_cand" in
      "py -3") command -v py >/dev/null 2>&1 || continue ;;
      *)       command -v "$_sdlc_cand" >/dev/null 2>&1 || continue ;;
    esac
    if _sdlc_ok "$_sdlc_cand"; then
      echo "$_sdlc_cand"
      return 0
    fi
    [ -n "$_sdlc_found" ] && _sdlc_rejected="$_sdlc_rejected $_sdlc_cand ($_sdlc_found)"
  done

  if [ -n "$_sdlc_rejected" ]; then
    echo "sdlc: Python $SDLC_PYTHON_MIN ou plus est requis ; trouvé :$_sdlc_rejected" >&2
    echo "sdlc: installe une version plus récente, ou désigne-la avec SDLC_PYTHON=/chemin/vers/python" >&2
  else
    echo "sdlc: aucun interpréteur Python dans le PATH (cherché : python3, python, py -3)" >&2
    echo "sdlc: installe Python $SDLC_PYTHON_MIN ou plus, ou désigne-le avec SDLC_PYTHON=/chemin/vers/python" >&2
  fi
  return 1
}
