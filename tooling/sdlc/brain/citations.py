"""Files cited by a Brain note, and the check that they exist — pure, no IO.

A Brain note must back its claims with the files they come from. A model — even a tool-using agent — can cite a
file that is not there. The build checks every cited path against the repos (``exists``, given by the caller)
and lists what it cannot find in an open question of the note instead of letting it pass as a checked fact. The grader (``domain/brain_grade.py``) counts the same citations.

A citation is a backticked token that looks like a repo path (``src/app.py``, ``billing-api/pom.xml``,
``Dockerfile``), optionally with a line suffix (``:12``, ``#L12``, ``#L12-L20``). URLs, commands and identifiers
are not citations.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection

from .template import OPEN_QUESTIONS_SECTION

_BACKTICK = re.compile(r"`([^`\s]{2,200})`")
#: The open question that lists the cited files the build could not find (read back by the quality score).
MISSING_CITATIONS_LABEL = "Fichiers cités introuvables dans les dépôts lus"
#: The same open question in every language the Brain is written in (as the platform writes it).
MISSING_CITATIONS_LABELS = (MISSING_CITATIONS_LABEL, "Cited files not found in the repos read")
_LINE_SUFFIX = re.compile(r"(?::\d+(?:-\d+)?|#L\d+(?:-L?\d+)?)$")
_EXT = re.compile(r"\.[A-Za-z0-9]{1,8}$")
#: Files that are paths without a slash nor an extension.
_BARE_FILES = frozenset(
    {"Dockerfile", "Makefile", "Jenkinsfile", "Procfile", "Gemfile", "Pipfile", "Containerfile"}
)
#: The extensions of a cited FILE. A dotted token with another ending is an identifier, a property key or a
#: package (`com.acme`, `billing.api.url`, `spring.cloud.config.uri`), not a file — measured on a real
#: build where such tokens were wrongly marked « à confirmer ».
_FILE_EXTS = frozenset(
    {
        "md",
        "mdx",
        "txt",
        "rst",
        "adoc",
        "py",
        "pyi",
        "java",
        "kt",
        "kts",
        "groovy",
        "scala",
        "gradle",
        "ts",
        "tsx",
        "js",
        "jsx",
        "mjs",
        "cjs",
        "vue",
        "svelte",
        "html",
        "htm",
        "css",
        "scss",
        "sass",
        "less",
        "json",
        "jsonc",
        "yml",
        "yaml",
        "toml",
        "ini",
        "cfg",
        "conf",
        "properties",
        "env",
        "xml",
        "xsd",
        "sql",
        "graphql",
        "gql",
        "proto",
        "sh",
        "bash",
        "zsh",
        "ps1",
        "bat",
        "cmd",
        "go",
        "mod",
        "sum",
        "rs",
        "cs",
        "csproj",
        "sln",
        "fs",
        "vb",
        "rb",
        "php",
        "swift",
        "m",
        "mm",
        "c",
        "h",
        "cc",
        "cpp",
        "hpp",
        "dart",
        "ex",
        "exs",
        "erl",
        "lua",
        "r",
        "jl",
        "tf",
        "tfvars",
        "hcl",
        "lock",
        "dockerfile",
        "j2",
        "jinja",
        "tpl",
        "mustache",
        "hbs",
        "ejs",
        "pug",
        "csv",
        "tsv",
        "ipynb",
        "example",
        "sample",
        "template",
        "dist",
        "jar",
        "war",
        "pem",
        "crt",
        "svg",
    }
)


def _as_path(token: str) -> str | None:
    tok = _LINE_SUFFIX.sub("", token.strip())
    if not tok or "://" in tok or tok.startswith(("-", "$", "@", "<")) or tok.endswith("/"):
        return None
    if any(c in tok for c in "()[]{}<>=,;:'\"|*?") or tok.startswith(("/", "~")) or ".." in tok:
        return None
    base = tok.rsplit("/", 1)[-1]
    if re.fullmatch(r"\.[A-Za-z0-9]{1,8}", base):  # an extension alone (`.md`), not a file
        return None
    if base in _BARE_FILES:
        return tok
    ext = _EXT.search(base)
    if not ext or ext.group(0)[1:].lower() not in _FILE_EXTS:
        return None
    if "/" not in tok and re.fullmatch(r"\d+(\.\d+)+", tok):  # a version (3.2.1), not a file
        return None
    return tok


def find_citations(content: str) -> tuple[str, ...]:
    """The repo paths cited in ``content``, in order of first appearance, without duplicates."""
    vus: dict[str, None] = {}
    for m in _BACKTICK.finditer(content):
        path = _as_path(m.group(1))
        if path is not None:
            vus.setdefault(path, None)
    return tuple(vus)


def verify_citations(content: str, exists: Callable[[str], bool]) -> tuple[str, tuple[str, ...]]:
    """``(content, missing)``: the cited paths ``exists`` refuses are listed in ONE open question; the text
    itself is left as written. ``content`` is returned unchanged when every citation exists.

    Not marked inline: measured on a real build (2026-12-06), a « (à confirmer) » next to
    every mention of a file that legitimately lives elsewhere (`status.json` of a data repo) made the notes
    noisy for a reader and for the agents that consume them, for no more honesty than the open question."""
    missing = tuple(p for p in find_citations(content) if not _safe_exists(exists, p))
    if not missing:
        return content, ()
    texte = content
    question = (
        f"- {MISSING_CITATIONS_LABEL} : " + ", ".join(f"`{p}`" for p in missing) + " — à confirmer."
    )
    titre = f"## {OPEN_QUESTIONS_SECTION}"
    if titre in texte:
        avant, _, apres = texte.partition(titre)
        texte = (
            f"{avant}{titre}\n\n{question}\n{apres.lstrip(chr(10))}"
            if apres.strip()
            else f"{avant}{titre}\n\n{question}\n"
        )
    else:
        texte = texte.rstrip() + f"\n\n{titre}\n\n{question}\n"
    return texte, missing


def _safe_exists(exists: Callable[[str], bool], path: str) -> bool:
    try:
        return bool(exists(path))
    except Exception:  # an unreadable repo cannot confirm a file: it stays to confirm
        return False


def file_matches(cited: str, files: Collection[str]) -> bool:
    """Whether a cited path names one of ``files`` (repo-relative paths of ONE repo): the exact path, the
    end of a path on a folder boundary (`api/CompanyResource.java` for `src/main/java/…/api/CompanyResource.java`)
    or, for a bare name, a file of that name anywhere. An agent writes the full path once, then the short form."""
    c = cited.strip().removeprefix("./").strip("/")
    if not c:
        return False
    if c in files:
        return True
    suffixe = "/" + c
    return any(f.endswith(suffixe) for f in files)
