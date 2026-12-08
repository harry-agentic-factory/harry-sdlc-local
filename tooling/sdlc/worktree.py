"""Cycle de vie des **git worktrees** par ticket (isolation du code pour les agents autonomes).

Règle (cf. worktree-paths) : chemin **déterministe** `<parent>/_wt/<repo>/<branche-slug>`,
**create-or-reuse** (git interdit un 2ᵉ checkout d'une même branche → on réutilise), et
**remove au merge** sur la branche de référence (`refBranch` du manifest).

Un worktree = **1 branche = 1 ticket**, réutilisé par tous les agents du ticket ; supprimé une seule
fois, quand la branche est mergée sur `refBranch`. `remove` ne détruit **pas** les commits (ils vivent
dans le `.git` commun) → aucune perte, pas d'archivage.
"""
from __future__ import annotations

import subprocess
from pathlib import Path


def slug(branch: str) -> str:
    """`feat/SAMPLE-1-x` → `feat-SAMPLE-1-x` (nom de dossier sûr)."""
    return branch.replace("/", "-")


def worktree_path(repo: str | Path, branch: str) -> Path:
    """`<parent>/_wt/<repo>/<branche-slug>` — sibling du repo, hors du repo (pas de .gitignore)."""
    r = Path(repo).resolve()
    return r.parent / "_wt" / r.name / slug(branch)


def _git(repo: str | Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args],
                          capture_output=True, text=True)


def _git_ok(repo: str | Path, *args: str) -> bool:
    return _git(repo, *args).returncode == 0


def branch_exists(repo: str | Path, branch: str) -> bool:
    return _git_ok(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")


def list_worktrees(repo: str | Path) -> list[dict]:
    """Parse `git worktree list --porcelain` → [{path, branch}]."""
    out = _git(repo, "worktree", "list", "--porcelain").stdout
    entries: list[dict] = []
    cur: dict = {}
    for line in out.splitlines():
        if line.startswith("worktree "):
            if cur:
                entries.append(cur)
            cur = {"path": line[len("worktree "):]}
        elif line.startswith("branch "):
            cur["branch"] = line[len("branch "):].removeprefix("refs/heads/")
        elif line == "" and cur:
            entries.append(cur); cur = {}
    if cur:
        entries.append(cur)
    return entries


def find_worktree_for_branch(repo: str | Path, branch: str) -> str | None:
    for e in list_worktrees(repo):
        if e.get("branch") == branch:
            return e["path"]
    return None


def ensure_worktree(repo: str | Path, branch: str, base: str | None = None) -> dict:
    """Create-or-reuse le worktree du ticket. **Idempotent** — un 2ᵉ appel réutilise, ne recrée pas.
    Retourne {path, reused, created_branch}.

    - branche déjà checkoutée dans un worktree → **réutilise** ce chemin (git interdirait un 2ᵉ).
    - chemin déterministe déjà présent (worktree résiduel / registre élagué) → `prune` + re-scan :
      si rattachable à `branch` → réutilise ; sinon **erreur explicite** (pas d'écrasement silencieux).
    - branche existe mais pas sortie → `worktree add <path> <branch>`.
    - branche absente → `worktree add -b <branch> <path> <base>` (base requise, défaut HEAD).
    """
    repo = Path(repo).resolve()
    existing = find_worktree_for_branch(repo, branch)
    if existing:
        return {"path": existing, "reused": True, "created_branch": False}

    path = worktree_path(repo, branch)
    if path.exists():
        # chemin occupé mais pas (encore) listé pour cette branche : élague les métadonnées mortes
        # (worktree supprimé à la main, registre périmé) puis retente de le rattacher.
        _git(repo, "worktree", "prune")
        existing = find_worktree_for_branch(repo, branch)
        if existing:
            return {"path": existing, "reused": True, "created_branch": False}
        raise RuntimeError(
            f"chemin worktree déjà présent mais non rattaché à '{branch}' ({path}); "
            f"nettoie-le (git worktree remove/prune ou supprime le dossier) avant de relancer")

    path.parent.mkdir(parents=True, exist_ok=True)
    created_branch = False
    if branch_exists(repo, branch):
        cp = _git(repo, "worktree", "add", str(path), branch)
    else:
        cp = _git(repo, "worktree", "add", "-b", branch, str(path), base or "HEAD")
        created_branch = True
    if cp.returncode != 0:
        raise RuntimeError(f"git worktree add a échoué ({repo}, {branch}): {cp.stderr.strip()}")
    return {"path": str(path), "reused": False, "created_branch": created_branch}


def detached_path(repo: str | Path, name: str) -> Path:
    """`<parent>/_wt/<repo>/<name>` — the worktree of a read only pin, named after the story."""
    r = Path(repo).resolve()
    return r.parent / "_wt" / r.name / name


def head_commit(repo: str | Path) -> str | None:
    p = _git(repo, "rev-parse", "--verify", "--quiet", "HEAD")
    return p.stdout.strip() or None if p.returncode == 0 else None


def has_uncommitted_changes(repo: str | Path) -> bool:
    """`git status --porcelain` is not empty (tracked changes or untracked files; ignored excluded)."""
    p = _git(repo, "status", "--porcelain")
    return p.returncode == 0 and bool(p.stdout.strip())


def ensure_detached_worktree(repo: str | Path, name: str, commit: str) -> dict:
    """Create-or-reuse a worktree of `repo` DETACHED on `commit`, at the `name` path.

    Reused as is when it already sits on `commit`, moved onto it otherwise: a story never gets two
    worktrees, and never a version other than the one it was pinned to. Returns
    {path, reused, moved}. The shared clone is never written: only `worktree add` and `checkout`
    inside the worktree are run.
    """
    repo = Path(repo).resolve()
    path = detached_path(repo, name)
    if path.is_dir():
        if head_commit(path) == commit:
            return {"path": str(path), "reused": True, "moved": False}
        cp = _git(path, "checkout", "--quiet", "--detach", commit)
        if cp.returncode != 0:
            raise RuntimeError(f"git checkout --detach a échoué ({path}, {commit}): {cp.stderr.strip()}")
        return {"path": str(path), "reused": True, "moved": True}
    _git(repo, "worktree", "prune")
    path.parent.mkdir(parents=True, exist_ok=True)
    cp = _git(repo, "worktree", "add", "--detach", str(path), commit)
    if cp.returncode != 0:
        raise RuntimeError(f"git worktree add --detach a échoué ({repo}, {commit}): {cp.stderr.strip()}")
    return {"path": str(path), "reused": False, "moved": False}


def remove_detached_worktree(repo: str | Path, name: str) -> dict:
    """Remove the detached worktree of `name` (no branch and no commit is deleted)."""
    repo = Path(repo).resolve()
    path = detached_path(repo, name)
    removed = False
    if path.exists():
        cp = _git(repo, "worktree", "remove", "--force", str(path))
        if cp.returncode != 0:
            raise RuntimeError(f"git worktree remove a échoué: {cp.stderr.strip()}")
        removed = True
    _git(repo, "worktree", "prune")
    return {"path": str(path), "removed": removed}


def fetch_base(repo: str | Path, ref: str) -> str:
    """Fetches `ref` from origin and returns the revision a new branch must start from.

    Returns `origin/<ref>` when it resolves after the fetch, `<ref>` when only a local branch of that
    name exists, and `HEAD` as a last resort (repo with no origin, offline, unknown ref).

    A story must ALWAYS start from the project's reference branch. Defaulting to `HEAD` silently
    based a story on whatever branch the repo happened to be checked out on — a real incident: a
    worktree created while the repo sat on a feature branch produced a story built on a base that
    did not even contain `main`, and nothing said so.
    """
    _git(repo, "fetch", "--quiet", "origin", ref)
    remote = f"origin/{ref}"
    if _git_ok(repo, "rev-parse", "--verify", "--quiet", remote):
        return remote
    if _git_ok(repo, "rev-parse", "--verify", "--quiet", ref):
        return ref
    return "HEAD"


def is_based_on(repo: str | Path, branch: str, base: str) -> bool:
    """True when `base` is an ancestor of `branch` — i.e. the branch really starts from it."""
    return _git_ok(repo, "merge-base", "--is-ancestor", base, branch)


def is_merged(repo: str | Path, branch: str, ref: str) -> bool:
    """`branch` est-elle intégrée dans `ref` ? (ses commits sont ancêtres de `ref`)."""
    return _git_ok(repo, "merge-base", "--is-ancestor", branch, ref)


def remove_worktree(repo: str | Path, branch: str, *, delete_branch: bool = False,
                    ref: str | None = None, force: bool = False) -> dict:
    """Retire le worktree de `branch`. Si `delete_branch`, supprime aussi la branche via
    `git branch -d` (refuse si non mergée = garde-fou) ; si `ref` donné, vérifie l'intégration d'abord.
    """
    repo = Path(repo).resolve()
    path = find_worktree_for_branch(repo, branch) or str(worktree_path(repo, branch))
    result = {"removed": False, "branch_deleted": False, "path": path}

    if ref is not None and delete_branch and not is_merged(repo, branch, ref):
        result["note"] = f"branche non mergée dans {ref} → rien supprimé"
        return result

    if Path(path).exists():
        args = ["worktree", "remove", path] + (["--force"] if force else [])
        cp = _git(repo, *args)
        if cp.returncode != 0:
            raise RuntimeError(f"git worktree remove a échoué: {cp.stderr.strip()}")
        result["removed"] = True
    _git(repo, "worktree", "prune")

    if delete_branch:
        cp = _git(repo, "branch", "-d", branch)   # -d minuscule = refuse si non mergée
        result["branch_deleted"] = cp.returncode == 0
        if cp.returncode != 0:
            result["note"] = cp.stderr.strip()
    return result


def cleanup_if_merged(repo: str | Path, branch: str, ref: str) -> dict:
    """Retire worktree + branche **seulement si** `branch` est mergée dans `ref` (sinon no-op)."""
    if not is_merged(repo, branch, ref):
        return {"removed": False, "branch_deleted": False,
                "note": f"non mergée dans {ref} → conservée"}
    return remove_worktree(repo, branch, delete_branch=True, ref=ref)
