#!/usr/bin/env bash
# install-copy.sh -- install the harness by COPY, for a machine without symbolic links.
#
#   install-copy.sh [<engine path>]    default: the engine this script belongs to
#
# Same result as install.sh for Claude Code -- the agents, commands, workflows, skills and the persona
# are in $CLAUDE_HOME -- but as real files instead of links, and without the `current` indirection whose
# atomic rename Windows refuses. Written for Git Bash on a machine where Developer Mode is off.
#
# What it costs, say it out loud: editing the engine no longer reaches Claude by itself (re-run this
# script after a `git pull`), and there is no version switch to roll back to. Run install.sh instead
# wherever symbolic links work.
#
# Re-runnable. What it copied is recorded in $CLAUDE_HOME/sdlc/.copy-manifest: on the next run, an entry
# the engine no longer carries is removed, and a file this script never installed is never touched.
# User state ($CLAUDE_HOME/sdlc/{profile,projects.json}, settings.json) is never read nor overwritten.
# Compatible with bash 3.2.
set -euo pipefail

SELF="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENG="${1:-$(cd "$SELF/.." && pwd)}"
CLA="${CLAUDE_HOME:-$HOME/.claude}"
MANIFEST="$CLA/sdlc/.copy-manifest"
BASHRC_MARKER="# harry-sdlc-local (sdlc CLI)"

die() { echo "install-copy.sh: $*" >&2; exit 1; }

case "$ENG" in /*) ;; *) ENG="$(cd "$ENG" && pwd)" ;; esac
[ -f "$ENG/VERSION" ] && [ -f "$ENG/bin/sdlc" ] && [ -d "$ENG/claude" ] \
  || die "'$ENG' n'est pas une copie du moteur (VERSION, bin/sdlc, claude/ attendus)"

mkdir -p "$CLA/agents" "$CLA/commands" "$CLA/workflows" "$CLA/skills" "$CLA/sdlc"

# ---- 1. copy every entry of the engine, and record it -------------------------------------------------
new_manifest="$CLA/sdlc/.copy-manifest.$$"
: > "$new_manifest"
copied=0
skipped=0

# owned <kind/name>: 0 when the last run of this script installed that entry.
owned() { [ -f "$MANIFEST" ] && grep -qxF "$1" "$MANIFEST"; }

copy_entry() {  # copy_entry <kind> <source path>
  local kind=$1 src=$2 name dst
  name="$(basename "$src")"
  dst="$CLA/$kind/$name"
  # An entry of the same name that this script never installed belongs to the user (their own
  # `commands/brain/`, `skills/recette/`...): left as it is, never removed, never recorded. A link is the
  # exception, from an install.sh run: removing it removes the link, never what it points to.
  if [ -e "$dst" ] && [ ! -L "$dst" ] && ! owned "$kind/$name"; then
    echo "install-copy.sh: ignoré, pas installé par ce script : $dst" >&2
    skipped=$((skipped + 1))
    return 0
  fi
  rm -rf "$dst"
  cp -R "$src" "$dst"
  echo "$kind/$name" >> "$new_manifest"
  copied=$((copied + 1))
}

for f in "$ENG"/claude/agents/*.md;    do [ -e "$f" ] && copy_entry agents "$f"; done
for f in "$ENG"/claude/commands/*.md;  do [ -e "$f" ] && copy_entry commands "$f"; done
for d in "$ENG"/claude/commands/*/;    do [ -e "$d" ] && copy_entry commands "${d%/}"; done
for f in "$ENG"/claude/workflows/*.js; do [ -e "$f" ] && copy_entry workflows "$f"; done
for d in "$ENG"/claude/skills/*/;      do [ -e "$d" ] && copy_entry skills "${d%/}"; done
[ -e "$ENG/claude/sdlc/harry.md" ] && copy_entry sdlc "$ENG/claude/sdlc/harry.md"

# ---- 2. drop what this script installed and the engine no longer carries -------------------------------
if [ -f "$MANIFEST" ]; then
  while IFS= read -r entry; do
    [ -n "$entry" ] || continue
    if ! grep -qxF "$entry" "$new_manifest"; then
      rm -rf "${CLA:?}/$entry"
      echo "retiré $CLA/$entry"
    fi
  done < "$MANIFEST"
fi
mv "$new_manifest" "$MANIFEST"

# ---- 3. the sdlc command: a wrapper, never a copy of bin/sdlc ------------------------------------------
# bin/sdlc finds the engine from its own real path: copied elsewhere, it would look for it next to itself.
in_path() { case ":${PATH:-}:" in *":$1:"*) return 0 ;; esac; return 1; }
bin_dir=""
for d in /usr/local/bin "$HOME/.local/bin"; do
  if in_path "$d" && [ -d "$d" ] && [ -w "$d" ]; then bin_dir=$d; break; fi
done
if [ -z "$bin_dir" ]; then
  bin_dir="$HOME/.local/bin"
  mkdir -p "$bin_dir"
  if ! in_path "$bin_dir"; then
    rc="$HOME/.bashrc"
    if ! grep -qF "$BASHRC_MARKER" "$rc" 2>/dev/null; then
      printf '\n%s\nexport PATH="$HOME/.local/bin:$PATH"\n' "$BASHRC_MARKER" >> "$rc"
      echo "ligne de PATH ajoutée à $rc (rouvre un terminal)"
    fi
  fi
fi
# `tracker` too: the /bugs-* commands call it, and a copy install had no way to reach it.
for cmd in sdlc tracker; do
  printf '#!/usr/bin/env bash\nexec "%s/bin/%s" "$@"\n' "$ENG" "$cmd" > "$bin_dir/$cmd"
  chmod +x "$bin_dir/$cmd"
  echo "commande $bin_dir/$cmd -> $ENG/bin/$cmd"
done

# ---- 4. per-user state, created only when missing -------------------------------------------------------
[ -e "$CLA/sdlc/projects.json" ] || printf '{\n  "projects": {}\n}\n' > "$CLA/sdlc/projects.json"

[ "$skipped" -eq 0 ] || echo "$skipped entrée(s) laissée(s) en place : elles ne viennent pas de ce script"
echo "$copied entrées copiées dans $CLA (mode copie : relance ce script après chaque \`git pull\`)"
PYTHONDONTWRITEBYTECODE=1 "$ENG/bin/sdlc" --version
