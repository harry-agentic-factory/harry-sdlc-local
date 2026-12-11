"""Process-level check on the real diff: the level chosen at framing, checked against what the code touched.

The level (`allégé | standard | renforcé`, see `gates.process_level`) is a guess made before any code exists. Once
the story is implemented the guess can be checked against facts. This module does it with fixed rules, no model:

- a path that touches authentication or permissions, money or personal data sets a floor of `renforcé`;
- several repositories, a dependency manifest, CI or infrastructure files, a database migration, or a change above
  the size of a small one sets a floor of `standard`.

A migration file only says the schema changes, not whether existing data is rewritten: the check cannot tell an added
column from a data take-over, so it takes the feature out of `allégé` and leaves `renforcé` to the framing, which
knows. A `renforcé` floor here would re-raise a feature a human set back to `standard` at every check.

When the floor is above the recorded level, the level is RAISED (a new row of `<EPIC>/decisions.md`, the last row
wins) and, for a feature in `allégé` whose story gates were skipped, the story goes back to `spec_tech` so that the
gates come back before merge. Every check is appended to `<EPIC>/process-level-checks.jsonl`, raised or not, so how
often the framing guess was wrong can be measured.

The rules only ever raise. They read paths, not code: a false positive costs process, never safety. A project adds
its own paths (or changes the thresholds) under `process_level` in `sdlc.config.json`.
"""
from __future__ import annotations

import fnmatch
import json
import re
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from . import gates, lang
from .status import PIPELINE, InvalidTransition, Status, validate_transition

CHECKS_FILE = "process-level-checks.jsonl"
CONFIG_KEY = "process_level"

# A « small change »: the same numbers as the persona's rule for `allégé`. Counted on code only (tests, docs and
# lock files excluded), so that a well-tested small change stays small.
MAX_FILES = 8
MAX_LINES = 300

# Whole path tokens (segments split on separators and camelCase, extension dropped), lower case.
SENSITIVE_TOKENS: dict[str, tuple[str, frozenset[str]]] = {
    "auth": ("authentification ou droits", frozenset({
        "auth", "authn", "authz", "authentication", "authorization", "authorisation", "oauth", "oidc", "saml",
        "sso", "login", "logout", "password", "passwords", "permission", "permissions", "rbac", "acl", "acls",
        "security", "keycloak", "jwt", "credential", "credentials", "secret", "secrets", "crypto", "csrf"})),
    "money": ("argent", frozenset({
        "payment", "payments", "billing", "invoice", "invoices", "stripe", "refund", "refunds", "checkout",
        "wallet"})),
    "personal_data": ("données personnelles", frozenset({
        "gdpr", "rgpd", "pii", "consent", "consents", "anonymize", "anonymise", "anonymization",
        "anonymisation", "personal"})),
}
MIGRATION_DIRS = frozenset({"migration", "migrations", "alembic", "liquibase", "flyway"})
# A loose `.sql` (a query, a report) is not a migration; a Flyway (`V3__add.sql`) or numbered (`0042_add.sql`) one is.
_MIGRATION_SQL = re.compile(r"^(v\d+(\.\d+)*__|\d+[_-]).*\.sql$")
LABELS = {
    "migration": "migration de base de données",
    "repos": "plusieurs dépôts",
    "dependencies": "dépendances",
    "infra": "CI ou infrastructure",
    "size": "au-delà d'un petit changement",
    "project": "chemin sensible du projet",
}
DEPENDENCY_FILES = frozenset({
    "package.json", "pyproject.toml", "requirements.txt", "setup.py", "setup.cfg", "pom.xml", "build.gradle",
    "build.gradle.kts", "go.mod", "cargo.toml", "gemfile", "composer.json"})
LOCK_FILES = frozenset({
    "package-lock.json", "pnpm-lock.yaml", "yarn.lock", "uv.lock", "poetry.lock", "pipfile.lock", "go.sum",
    "cargo.lock", "gemfile.lock", "composer.lock"})
INFRA_FILES = frozenset({"dockerfile", "jenkinsfile", ".gitlab-ci.yml"})
INFRA_DIRS = frozenset({"helm", "k8s", "kubernetes", "terraform", "charts", "deploy", "infra", ".github"})
TEST_DIRS = frozenset({"test", "tests", "__tests__", "spec", "specs", "e2e", "fixtures", "testdata"})
_TEST_FILE = re.compile(r"(^test_.*\.py$|.*_test\.(py|go)$|.*\.(test|spec)\.[jt]sx?$|.*Tests?\.(java|kt)$"
                        r"|.*Spec\.(groovy|kt)$)")
_DOC_SUFFIXES = (".md", ".mdx", ".rst", ".adoc")
_TOKEN = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+")


class LevelCheckError(ValueError):
    """The check could not run (bad repository or reference); nothing was written."""

    def __init__(self, message: str, code: str) -> None:
        super().__init__(message)
        self.code = code
        self.process_level: str | None = None  # set by `check_story`: the level of the feature, for the caller


@dataclass(frozen=True)
class DiffFile:
    repo: str
    path: str
    added: int = 0
    deleted: int = 0


@dataclass
class Trigger:
    level: str
    reason: str
    label: str
    paths: list[str] = field(default_factory=list)


def _raised_source(root: str | Path, epic: str, story: str, triggers: list[Trigger], floor: str) -> str:
    """The `Source` cell of a raised level, in the language of the epic's decision log (French: as it always was)."""
    path = Path(root) / epic / gates.DECISIONS_FILE
    language = gates.decision_log_language(path.read_text(encoding="utf-8") if path.is_file() else "")
    names = [tr.label for tr in triggers if tr.level == floor]
    if language == "en":
        french = {**LABELS, **{k: v[0] for k, v in SENSITIVE_TOKENS.items()}}
        names = [lang.LEVEL_TRIGGERS_EN.get(tr.reason, tr.label) if tr.label == french.get(tr.reason) else tr.label
                 for tr in triggers if tr.level == floor]
    return lang.LEVEL_RAISED_SOURCE[language].format(story=story, reasons=", ".join(names))


@dataclass
class Rules:
    max_files: int = MAX_FILES
    max_lines: int = MAX_LINES
    reinforced_paths: tuple[str, ...] = ()
    standard_paths: tuple[str, ...] = ()
    ignore_paths: tuple[str, ...] = ()

    @classmethod
    def from_config(cls, cfg: dict | None) -> "Rules":
        """`sdlc.config.json` → `process_level`: `max_files`, `max_lines`, and globs under `renforcé`, `standard`
        (paths that set that floor, on top of the generic ones) and `ignore` (paths left out of every rule)."""
        block = (cfg or {}).get(CONFIG_KEY) or {}
        if not isinstance(block, dict):
            raise LevelCheckError(f"sdlc.config.json: '{CONFIG_KEY}' must be an object", "bad_config")

        def globs(*keys: str) -> tuple[str, ...]:
            for k in keys:
                v = block.get(k)
                if v is None:
                    continue
                if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
                    raise LevelCheckError(f"sdlc.config.json: '{CONFIG_KEY}.{k}' must be a list of globs",
                                          "bad_config")
                return tuple(v)
            return ()

        def number(key: str, default: int) -> int:
            v = block.get(key, default)
            if not isinstance(v, int) or isinstance(v, bool) or v < 0:
                raise LevelCheckError(f"sdlc.config.json: '{CONFIG_KEY}.{key}' must be a positive integer",
                                      "bad_config")
            return v

        return cls(max_files=number("max_files", MAX_FILES), max_lines=number("max_lines", MAX_LINES),
                   reinforced_paths=globs("renforcé", "renforce"), standard_paths=globs("standard"),
                   ignore_paths=globs("ignore"))


# --- classification of one path ---------------------------------------------------------------------------------

def path_tokens(path: str) -> set[str]:
    """Lower-case tokens of every segment: `src/auth/UserPermissions.java` → {src, auth, user, permissions}."""
    parts = PurePosixPath(path).parts
    out: set[str] = set()
    for i, seg in enumerate(parts):
        if i == len(parts) - 1 and "." in seg.lstrip("."):
            seg = seg.rsplit(".", 1)[0]
        for chunk in re.split(r"[^A-Za-z0-9]+", seg):
            out.update(t.lower() for t in _TOKEN.findall(chunk))
    return out


def is_test(path: str) -> bool:
    p = PurePosixPath(path)
    return bool(TEST_DIRS & {s.lower() for s in p.parts[:-1]}) or bool(_TEST_FILE.match(p.name))


def is_doc(path: str) -> bool:
    p = PurePosixPath(path)
    return p.name.lower().endswith(_DOC_SUFFIXES) or "docs" in {s.lower() for s in p.parts[:-1]}


def is_lock(path: str) -> bool:
    return PurePosixPath(path).name.lower() in LOCK_FILES


def is_code(path: str) -> bool:
    """Counted by the size rule and read by the sensitive rules: not a test, a document or a lock file."""
    return not (is_test(path) or is_doc(path) or is_lock(path))


def _matches(path: str, patterns: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatchcase(path, g) or fnmatch.fnmatchcase(path.lower(), g.lower()) for g in patterns)


def _is_migration(path: str) -> bool:
    p = PurePosixPath(path)
    return bool(MIGRATION_DIRS & {s.lower() for s in p.parts[:-1]}) or bool(_MIGRATION_SQL.match(p.name.lower()))


def _is_infra(path: str) -> bool:
    p = PurePosixPath(path)
    name = p.name.lower()
    return (name in INFRA_FILES or name.startswith(("docker-compose", "compose.", "azure-pipelines"))
            or name.endswith(".tf") or bool(INFRA_DIRS & {s.lower() for s in p.parts[:-1]}))


# --- the check itself (pure) ------------------------------------------------------------------------------------

def assess(files: list[DiffFile], rules: Rules | None = None) -> tuple[str, list[Trigger], dict]:
    """The floor the diff sets (`allégé` when no rule fires), the rules that fired, and the counted facts."""
    rules = rules or Rules()
    kept = [f for f in files if not _matches(f.path, rules.ignore_paths)]
    code = [f for f in kept if is_code(f.path)]
    hits: dict[str, Trigger] = {}

    def hit(level: str, reason: str, path: str, label: str | None = None) -> None:
        t = hits.setdefault(reason, Trigger(level, reason, label or LABELS[reason]))
        if path and path not in t.paths:
            t.paths.append(path)

    for f in code:
        where = f"{f.repo}:{f.path}"
        tokens = path_tokens(f.path)
        for reason, (label, words) in SENSITIVE_TOKENS.items():
            if tokens & words:
                hit(gates.REINFORCED, reason, where, label)
        if _is_migration(f.path):
            hit(gates.STANDARD, "migration", where)
        if _matches(f.path, rules.reinforced_paths):
            hit(gates.REINFORCED, "project", where)
        elif _matches(f.path, rules.standard_paths):
            hit(gates.STANDARD, "project_standard", where, "chemin du projet")
        name = PurePosixPath(f.path).name.lower()
        if name in DEPENDENCY_FILES or (name.startswith("requirements") and name.endswith(".txt")):
            hit(gates.STANDARD, "dependencies", where)
        if _is_infra(f.path):
            hit(gates.STANDARD, "infra", where)
    repos = sorted({f.repo for f in kept})
    if len(repos) > 1:
        hit(gates.STANDARD, "repos", "")
        hits["repos"].paths = repos
    counted_lines = sum(f.added + f.deleted for f in code)
    if len(code) > rules.max_files or counted_lines > rules.max_lines:
        hit(gates.STANDARD, "size", "")
        hits["size"].paths = [f"{len(code)} fichiers de code (max {rules.max_files}), "
                              f"{counted_lines} lignes (max {rules.max_lines})"]
    triggers = sorted(hits.values(), key=lambda t: (-gates.level_rank(t.level), t.reason))
    floor = max((t.level for t in triggers), key=gates.level_rank, default=gates.LIGHT)
    facts = {"repos": repos, "files": len(kept), "lines": sum(f.added + f.deleted for f in kept),
             "code_files": len(code), "code_lines": counted_lines}
    return floor, triggers, facts


# --- reading the diff -------------------------------------------------------------------------------------------

def _git(repo: Path, *args: str) -> str:
    try:
        p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=120,
                           encoding="utf-8", errors="replace")
    except (OSError, subprocess.TimeoutExpired) as e:
        raise LevelCheckError(f"git failed in {repo}: {e}", "git_failed") from e
    if p.returncode != 0:
        raise LevelCheckError(f"git {' '.join(args[:2])} failed in {repo}: {p.stderr.strip()[:300]}",
                              "git_failed")
    return p.stdout


def _ref(value: str, what: str) -> str:
    if not value or value.startswith("-") or any(c.isspace() for c in value):
        raise LevelCheckError(f"invalid {what} reference: '{value}'", "bad_ref")
    return value


_REMOTE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def _fetch(path: Path, remote: str, branches: list[str]) -> list[str]:
    """Fetch `branches` of `remote` into `refs/remotes/<remote>/`; returns the refs to read (`<remote>/<branch>`).

    The code a run publishes is pushed to the remote, never to the local branches of the declared repository: a check
    made after a run reads what was published, not a local branch left behind."""
    if not _REMOTE_NAME.match(remote):
        raise LevelCheckError(f"invalid remote name: '{remote}'", "bad_ref")
    names = []
    for b in branches:
        b = b[len(remote) + 1:] if b.startswith(f"{remote}/") else b
        if b.startswith("refs/"):
            b = b[len("refs/heads/"):] if b.startswith("refs/heads/") else ""
        try:
            _git(path, "check-ref-format", "--branch", _ref(b, "branch"))
        except LevelCheckError:
            raise LevelCheckError(f"with --remote, '{b}' must be a branch of {remote}", "bad_ref") from None
        names.append(b)
    specs = [f"+refs/heads/{b}:refs/remotes/{remote}/{b}" for b in dict.fromkeys(names)]
    try:
        _git(path, "fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--", remote, *specs)
    except LevelCheckError as e:
        raise LevelCheckError(f"fetch from {remote} failed in {path}: {e}", "fetch_failed") from None
    return [f"{remote}/{b}" for b in names]


def diff_files(repo: str | Path, base: str, head: str = "HEAD", name: str | None = None,
               remote: str | None = None) -> tuple[list[DiffFile], dict]:
    """Files changed by `head` since its merge base with `base` (`git diff base...head`), renames as delete + add.

    With `remote`, `base` and `head` are branches of that remote, fetched first and read as `<remote>/<branch>`."""
    path = Path(repo)
    if not path.is_dir():
        raise LevelCheckError(f"repository not found: {repo}", "repo_not_found")
    base, head = _ref(base, "base"), _ref(head, "head")
    if remote is not None:
        base, head = _fetch(path, remote, [base, head])
    label = name or path.resolve().name
    head_sha = _git(path, "rev-parse", "--verify", f"{head}^{{commit}}").strip()
    base_sha = _git(path, "rev-parse", "--verify", f"{base}^{{commit}}").strip()
    out = _git(path, "diff", "--numstat", "-z", "--no-renames", "--no-color", f"{base_sha}...{head_sha}")
    files: list[DiffFile] = []
    for record in out.split("\0"):
        if not record.strip():
            continue
        added, deleted, rel = record.split("\t", 2)
        files.append(DiffFile(label, rel, int(added) if added.isdigit() else 0,
                              int(deleted) if deleted.isdigit() else 0))
    return files, {"name": label, "path": str(path.resolve()), "base": base, "base_sha": base_sha, "head": head,
                   "head_sha": head_sha}


# --- recording --------------------------------------------------------------------------------------------------

def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_checks(root: str | Path, epic: str) -> list[dict]:
    """Every check recorded for `epic`, oldest first. An unreadable line is skipped, never fatal."""
    path = Path(root) / epic / CHECKS_FILE
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict):
            out.append(rec)
    return out


def last_check(root: str | Path, epic: str, story: str) -> dict | None:
    found = [r for r in read_checks(root, epic) if r.get("story") == story]
    return found[-1] if found else None


def _route_back(sdlc, story: str, summary: str, now: str) -> str | None:
    """Back to `spec_tech` when the story is past its implementation and the transition is allowed."""
    t = sdlc.ws.load(story)
    try:
        if PIPELINE.index(Status(t.status)) < PIPELINE.index(Status.IMPLEMENTED):
            return None
        validate_transition(t.status, Status.SPEC_TECH.value)
    except (ValueError, InvalidTransition):  # not routable from here: the raise is recorded anyway
        return None
    sdlc.ws.journal_add(story, f"## {now} — NIVEAU RELEVÉ  {t.status} → spec_tech  (par: contrôle du diff)\n"
                               f"{summary}\nLes gates de story sautées en process allégé reviennent : "
                               f"/validate-spec-tech, puis /validate-feature (PO + tech lead).")
    frm = t.status
    t.status = Status.SPEC_TECH.value
    sdlc.ws.save(t)
    sdlc.board.set_status(story, t.status)
    return f"{frm} → spec_tech"


def check_story(sdlc, story: str, repos: list[tuple[str | None, str]], base: str, head: str = "HEAD",
                cfg: dict | None = None, now: str | None = None, remote: str | None = None) -> dict:
    """Check the diff of `story` against its epic's level; raise the level (and route back) when it is too low.

    `repos`: (name or None, path) pairs; every repository is diffed against the same `base` and `head`.
    `remote`: read `base` and `head` from that remote, fetched first (the code a run published).
    Every check run is appended to `<EPIC>/process-level-checks.jsonl`, raised or not."""
    if not repos:
        raise LevelCheckError("check-level: at least one --repo is required", "no_repo")
    t = sdlc.ws.load(story)
    root = sdlc.ws.root
    before = gates.process_level(root, t.epic)
    files: list[DiffFile] = []
    read: list[dict] = []
    try:
        rules = Rules.from_config(cfg)
        for name, path in repos:
            found, info = diff_files(path, base, head, name, remote=remote)
            files += found
            read.append(info)
    except LevelCheckError as e:  # the caller learns the level too: in `allégé` a failed check blocks the review
        e.process_level = before
        raise
    floor, triggers, facts = assess(files, rules)
    raised = gates.level_rank(floor) > gates.level_rank(before)
    after = floor if raised else before
    stamp = now or _now()
    reasons = ", ".join(tr.label for tr in triggers if tr.level == floor)
    row = routed = None
    affected: list[str] = []
    if raised:
        row = gates.raise_process_level(root, t.epic, floor, _raised_source(root, t.epic, story, triggers, floor))
        summary = f"Process {before} → {floor} : le diff touche {reasons}."
        if before == gates.LIGHT:
            routed = _route_back(sdlc, story, summary, stamp)
            # other stories of the feature that also skipped their gates: named, never moved behind their back
            affected = sorted(o.id for o in sdlc.list_backlog(None)
                              if o.epic == t.epic and o.id != story and not o.supersededBy
                              and o.status in (Status.FEATURE_VALIDATED.value, Status.IMPLEMENTED.value))
        else:
            sdlc.ws.journal_add(story, f"## {stamp} — NIVEAU RELEVÉ  (par: contrôle du diff)\n{summary}")
    record = {"at": stamp, "story": story, "level_before": before, "floor": floor, "level": after,
              "raised": raised, "routed": routed, **facts, "refs": read,
              "triggers": [asdict(tr) for tr in triggers]}
    path = Path(root) / t.epic / CHECKS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    out = {**record, "epic": t.epic, "record": str(path)}
    if row:
        out["decision"] = row
    if affected:
        out["also_skipped_gates"] = affected
    return out


# --- the guard on `implemented → reviewed` ----------------------------------------------------------------------

class LevelCheckRequired(ValueError):
    code = "level_check_required"


def _moved_since(rec: dict) -> list[str]:
    """The repositories whose checked head now points elsewhere (new commits since the check).

    A repository that cannot be read any more (a run workspace already removed) is not counted: what cannot be read
    is not claimed to have moved."""
    moved = []
    for ref in rec.get("refs") or []:
        path, head, sha = ref.get("path"), ref.get("head"), ref.get("head_sha")
        if not (path and head and sha):
            continue
        try:
            now = _git(Path(path), "rev-parse", "--verify", f"{_ref(head, 'head')}^{{commit}}").strip()
        except LevelCheckError:
            continue
        if now != sha:
            moved.append(f"{ref.get('name') or path} ({sha[:7]} → {now[:7]})")
    return moved


def require_check_before_review(root: str | Path, epic: str, story: str) -> None:
    """A story of a feature in `allégé` reaches `reviewed` only after a check of its CURRENT diff that did not raise
    the level (a raise moves the story back to `spec_tech`, and the feature out of `allégé`). A check made before
    later commits (a fix after a failed acceptance test) does not count: the new code was never checked."""
    if gates.process_level(root, epic) != gates.LIGHT:
        return
    rec = last_check(root, epic, story)
    hint = f"`sdlc check-level {story} --repo <dépôt> --base <branche de base>`"
    if rec is None:
        raise LevelCheckRequired(
            f"{story} : feature en process allégé, le diff doit être contrôlé avant la revue — {hint}")
    moved = _moved_since(rec)
    if moved:
        raise LevelCheckRequired(
            f"{story} : feature en process allégé, le code a changé depuis le dernier contrôle "
            f"({', '.join(moved)}) — relance {hint}")
