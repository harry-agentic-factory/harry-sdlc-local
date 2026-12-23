"""Helpers scripts recette. Stdlib only. Le **token n'est JAMAIS affiché** ni passé en argv (header via
fichier `@` en `chmod 600`). Sorties = JSON compact filtré (contexte maigre)."""
from __future__ import annotations

import json
import re
import sys


def build_url(base: str, path: str) -> str:
    return base.rstrip("/") + "/" + path.lstrip("/")


def check_path(path: str) -> str:
    """Refuse a path that Git Bash (MSYS) rewrote on its way to us.

    Git Bash turns an argument such as `/health` into `C:/Program Files/Git/health` before a Windows program sees
    it, so the request goes to a wrong URL and answers nothing JSON. An API path never starts with a drive letter:
    say what to do instead of calling a wrong URL. A path without the leading slash (`health`) is not rewritten."""
    if re.match(r"^[A-Za-z]:[\\/]", path):
        die(f"chemin réécrit par Git Bash : {path!r}. Passe-le sans `/` initial (--path health) "
            "ou préfixe la commande de MSYS_NO_PATHCONV=1")
    return path


def filter_obj(obj, fields: str | None):
    """Réduit un dict (ou chaque dict d'une liste) aux `fields` (CSV) → sortie < ~2 Ko."""
    if not fields:
        return obj
    keys = [f.strip() for f in fields.split(",") if f.strip()]
    pick = lambda d: {k: d.get(k) for k in keys} if isinstance(d, dict) else d
    return [pick(x) for x in obj] if isinstance(obj, list) else pick(obj)


def emit(o: dict) -> None:
    if hasattr(sys.stdout, "reconfigure"):    # Windows: the console code page would garble accents
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(o, ensure_ascii=False))


def die(msg: str) -> None:
    emit({"ok": False, "error": msg})
    sys.exit(1)
