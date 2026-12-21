"""Workspace `sample-proj-sdlc-local/` : les .md sont la source de vérité, `status.json` l'état.

Layout :
    <root>/<EPIC>/prd.md, refine.md, _index.md, stories/<STORY>/{spec-*.md, status.json, ...}
"""
from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass, field
from pathlib import Path

from . import lang

STORY_MD = ("spec-func.md", "spec-tech.md", "implement.md", "review.md",
            "deploy.md", "acceptance.md", "demo.md")

# Fixed sections of the deliverables, in order (persona rule « Format des livrables » and the
# templates of /scope, /refine, /spec-func, /spec-tech). The scaffolds below use exactly these.
# French, the default language; every language is in `lang.SECTIONS` (AISDLC-I18N-11).
DELIVERABLE_SECTIONS: dict[str, tuple[str, ...]] = lang.SECTIONS["fr"]

# Sections a deliverable carries ONLY under a condition, with the index they take among the required ones.
# `_scaffold` must never use them: a story without a maquette would get an empty section.
CONDITIONAL_SECTIONS: dict[str, tuple[tuple[str, int], ...]] = lang.CONDITIONAL_SECTIONS["fr"]


def _scaffold(title: str, name: str, language: str = lang.DEFAULT_LANG) -> str:
    """One `#` title, then the fixed `##` sections of the deliverable, empty, in the project's language."""
    body = "".join(f"## {s}\n\n" for s in lang.deliverable_sections(name, language))
    return f"# {title}\n\n{body}".rstrip("\n") + "\n"


# The board of an epic: written once, read by nobody but people.
_JOURNAL_HEADER = {
    "fr": "# {story} — journal (le plus récent en premier)",
    "en": "# {story} — journal (newest first)",
}

_INDEX_HEADER = {
    "fr": "| Story | Statut | MR | Déploiement |\n|---|---|---|---|\n",
    "en": "| Story | Status | MR | Deployment |\n|---|---|---|---|\n",
}


@dataclass
class Ticket:
    id: str
    epic: str
    title: str
    status: str = "draft"
    deps: list[str] = field(default_factory=list)
    repos: list[str] = field(default_factory=list)
    branch: str | None = None
    mr: str | None = None
    artifacts: dict[str, str] = field(default_factory=dict)
    recette: dict | None = None
    # Supersede bookkeeping (a story absorbed by another) — kept so `list`/`status` round-trip it.
    supersededBy: str | None = None
    supersededReason: str | None = None
    # Where the story CAME FROM, when a tracker fed it: {kind, id, url, ingestedAt}. This is what makes
    # "is there already a story for this card?" answerable. `load` drops unknown keys (it filters on the
    # dataclass fields), so a value written by hand into status.json would vanish on the next save —
    # the field has to live here.
    source: dict | None = None

    @property
    def next_step(self) -> str | None:
        from .status import PIPELINE, Status
        try:
            i = PIPELINE.index(Status(self.status))
        except ValueError:
            return None
        return PIPELINE[i + 1].value if i + 1 < len(PIPELINE) else None


class Workspace:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    # --- paths ---
    def epic_dir(self, epic: str) -> Path:
        return self.root / epic

    def story_dir(self, epic: str, story: str) -> Path:
        return self.epic_dir(epic) / "stories" / story

    def _status_path(self, epic: str, story: str) -> Path:
        return self.story_dir(epic, story) / "status.json"

    # --- scaffolding ---
    def create_epic(self, epic: str, title: str, language: str = lang.DEFAULT_LANG) -> Path:
        """The epic's folder and its scaffolds, written in `language` (the project's). An existing file is never
        rewritten, so an epic keeps the language it was created in."""
        d = self.epic_dir(epic)
        (d / "stories").mkdir(parents=True, exist_ok=True)
        _write_if_absent(d / "prd.md", _scaffold(f"{epic} — {title}", "prd.md", language))
        _write_if_absent(d / "refine.md", _scaffold(f"{epic} — refine", "refine.md", language))
        _write_if_absent(d / "_index.md", f"# {epic} — board\n\n{_INDEX_HEADER[lang.normalize_lang(language)]}")
        return d

    def epic_language(self, epic: str) -> str:
        """The language the epic was created in, read back from what `create_epic` wrote: the header of
        `_index.md`, else the sections of `prd.md`. French when neither says (an epic of an older engine)."""
        d = self.epic_dir(epic)
        index = d / "_index.md"
        if index.is_file():
            rows = {line.strip() for line in index.read_text(encoding="utf-8").splitlines()}
            for code, header in _INDEX_HEADER.items():
                if header.splitlines()[0] in rows:
                    return code
        prd = d / "prd.md"
        if prd.is_file():
            heads = {line[3:].strip() for line in prd.read_text(encoding="utf-8").splitlines()
                     if line.startswith("## ")}
            for code in lang.LANGS:
                own = set(lang.SECTIONS[code]["prd.md"]) - {
                    s for other in lang.LANGS if other != code for s in lang.SECTIONS[other]["prd.md"]}
                if heads & own:
                    return code
        return lang.DEFAULT_LANG

    def story_language(self, story: str) -> str:
        """The language of the story's epic (see `epic_language`)."""
        return self.epic_language(self.load(story).epic)

    def create_story(self, ticket: Ticket) -> Path:
        d = self.story_dir(ticket.epic, ticket.id)
        d.mkdir(parents=True, exist_ok=True)
        # Story stubs stay a single title line: `sdlc status` counts an artifact as produced as soon as it
        # has more than one non-empty line (status_report._artifacts). The sections come with the first write.
        for name in STORY_MD:
            _write_if_absent(d / name, f"# {ticket.id} — {name.removesuffix('.md')}\n")
        self._save(ticket)
        return d

    # --- state ---
    def _save(self, t: Ticket) -> None:
        payload = {
            "id": t.id, "epic": t.epic, "title": t.title, "status": t.status,
            "deps": t.deps, "repos": t.repos, "branch": t.branch, "mr": t.mr,
            "artifacts": t.artifacts,
        }
        if t.recette is not None:
            payload["recette"] = t.recette
        if t.supersededBy is not None:
            payload["supersededBy"] = t.supersededBy
        if t.supersededReason is not None:
            payload["supersededReason"] = t.supersededReason
        if t.source is not None:
            payload["source"] = t.source
        self._status_path(t.epic, t.id).write_text(json.dumps(payload, indent=2, ensure_ascii=False))

    def load(self, story: str) -> Ticket:
        p = self._find_status(story)
        if p is None:
            raise KeyError(f"ticket introuvable: {story}")
        data = json.loads(p.read_text())
        known = {f.name for f in dataclasses.fields(Ticket)}
        return Ticket(**{k: v for k, v in data.items() if k in known})

    def save(self, t: Ticket) -> None:
        self._save(t)

    def _find_status(self, story: str) -> Path | None:
        for p in self.root.glob(f"*/stories/{story}/status.json"):
            return p
        return None

    # --- journal des décisions (rejets routés, etc.) — le plus RÉCENT en premier ---
    def journal_add(self, story: str, entry: str) -> Path:
        """Ajoute une entrée en **tête** du journal (newest-first), sous l'en-tête. N'écrase rien
        d'autre (les entrées plus anciennes restent, décalées vers le bas)."""
        sp = self._find_status(story)
        if sp is None:
            raise KeyError(f"ticket introuvable: {story}")
        p = sp.parent / "journal.md"
        # A new journal is titled in the epic's language; an existing one keeps its title (a document keeps
        # the language it was written in).
        header = _JOURNAL_HEADER[self.epic_language(sp.parent.parent.parent.name)].format(story=story)
        older = ""
        if p.exists():
            text = p.read_text(encoding="utf-8")
            first, _, rest = text.partition("\n")   # la ligne d'en-tête
            if first.startswith("# "):
                header, older = first, rest.strip()
            else:
                older = text.strip()
        parts = [header, "", entry.strip()] + (["", older] if older else [])
        p.write_text("\n".join(parts).rstrip() + "\n", encoding="utf-8")
        return p

    def journal_path(self, story: str) -> Path | None:
        sp = self._find_status(story)
        return (sp.parent / "journal.md") if sp else None

    def all_tickets(self) -> list[Ticket]:
        # Tolerate unknown keys in status.json (e.g. supersededBy/supersededReason written by a
        # human/agent to record a supersede) — same filtering as load(), so a single extra field
        # never crashes `list`/`status` for the whole board.
        known = {f.name for f in dataclasses.fields(Ticket)}
        out: list[Ticket] = []
        for p in sorted(self.root.glob("*/stories/*/status.json")):
            data = json.loads(p.read_text())
            out.append(Ticket(**{k: v for k, v in data.items() if k in known}))
        return out


def _write_if_absent(path: Path, content: str) -> None:
    if not path.exists():
        path.write_text(content)
