"""Quality score of a published version of the platform Brain, WITHOUT a model.

The LLM judge (``domain/brain_grade.py``) compares two builds on demand (CLI); this score is cheap,
deterministic and computed for EVERY published version, so the history shows whether a version made the
Brain better or worse. Pure, no IO: the texts and the existence check come from the caller.

One note of the template scores the mean of what applies to it, each in 0..1:

- **sections**: the title, the category header and the three sections every note carries (Résumé,
  Sources, Questions ouvertes);
- **questions**: its template questions answered in the note (the deterministic grading of the onboarding
  analysis: a section whose heading matches the question, not a placeholder; answered 1, partial ½),
  a required question counting double;
- **citations**: the cited files that exist — a file the build listed as not found (« Fichiers cités
  introuvables… ») does not, nor one the caller's ``exists`` refuses; a note that cites nothing has no
  citation part.

A required note of the template that is absent scores 0. The Brain scores the mean over the expected
notes, a required note counting double (the weights of the LLM grade); ``by_category`` the same per
category. The expected notes are the REQUIRED project notes of the template, the optional ones the Brain
has (an absent optional note is not missing), and the ``per-repo/`` notes of the version (its repos).

Re-scoring a version (:func:`release_quality`): a note whose text the write holds is scored again; the
caller may hand the score of a note whose document did not change (same version in the version before,
``kept``); any other note is scored from its text.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Any, Final, Optional

from .brain_lang import note_lang, question_text, section_names
from .citations import MISSING_CITATIONS_LABELS, find_citations
from .template import (
    PER_REPO_DIR,
    PROJECT_NOTES,
    NoteSpec,
    Question,
    per_repo_note,
)
from .grading import front_matter, grade_question, sections

METHOD: Final = "deterministic-v1"
#: The fixed sections a note carries, each under any language's name (as the platform reads them).
_SECTIONS: Final = (
    section_names("summary"),
    section_names("sources"),
    section_names("open_questions"),
)
_STATE_VALUE: Final = {"answered": 1.0, "partial": 0.5}
_BACKTICK = re.compile(r"`([^`]+)`")

#: ``exists(path)``: True / False when the caller checked the file, None when it could not tell.
Exists = Callable[[str], Optional[bool]]


@dataclass(frozen=True)
class NoteQuality:
    """The parts of one note's score (``citations`` None: the note cites nothing)."""

    path: str
    sections: float
    questions: float
    citations: float | None

    @property
    def score(self) -> float:
        parts = [self.sections, self.questions]
        if self.citations is not None:
            parts.append(self.citations)
        return sum(parts) / len(parts)


def spec_of(path: str) -> NoteSpec | None:
    """The template note of ``path``: a project note, or the note of a repo (``per-repo/<repo>.md``)."""
    found = next((n for n in PROJECT_NOTES if n.path == path), None)
    if found is not None:
        return found
    if path.startswith(f"{PER_REPO_DIR}/") and path.endswith(".md") and path.count("/") == 1:
        return replace(per_repo_note(path[len(PER_REPO_DIR) + 1 : -3]), path=path)
    return None


def expected_specs(paths: Iterable[str]) -> tuple[NoteSpec, ...]:
    """The notes a Brain whose notes are ``paths`` is scored on: the required project notes and the
    optional ones it has, then its repo notes."""
    present = set(paths)
    projet = tuple(n for n in PROJECT_NOTES if n.required or n.path in present)
    repos = sorted(p for p in present if p.startswith(f"{PER_REPO_DIR}/"))
    return projet + tuple(s for p in repos if (s := spec_of(p)) is not None)


def missing_citations(text: str) -> set[str]:
    """The files the build listed as not found in the repos (its open question)."""
    out: set[str] = set()
    for line in text.splitlines():
        if any(label in line for label in MISSING_CITATIONS_LABELS):
            out.update(_BACKTICK.findall(line))
    return out


def _grade(text: str, question: Question) -> str:
    """The state of ``question`` in ``text``, read with the wording of the note's own language: an English
    note answers « Which entities and tables exist? », not its French text."""
    wording = question_text(question, note_lang(text))
    return grade_question(text, replace(question, text=wording))[0]


def note_quality(spec: NoteSpec, text: str, exists: Exists | None = None) -> NoteQuality:
    """The score parts of one note present in the Brain."""
    heads = {s.heading for s in sections(text) if s.heading}
    has_title = any(s.level == 1 for s in sections(text) if s.heading)
    checks = [has_title, bool(front_matter(text).get("category"))] + [
        any(name in heads for name in names) for names in _SECTIONS
    ]
    weights = [2 if q.required else 1 for q in spec.questions]
    values = [_STATE_VALUE.get(_grade(text, q), 0.0) for q in spec.questions]
    questions = (
        sum(w * v for w, v in zip(weights, values, strict=True)) / sum(weights) if weights else 1.0
    )
    cited = find_citations(text)
    absent = missing_citations(text)
    citations: float | None = None
    if cited:
        found = [p for p in cited if p not in absent and (exists is None or exists(p) is not False)]
        citations = len(found) / len(cited)
    return NoteQuality(spec.path, sum(checks) / len(checks), questions, citations)


def _weighted(scores: Mapping[str, float], specs: Iterable[NoteSpec]) -> float:
    pairs = [(2 if s.required else 1, scores.get(s.path, 0.0)) for s in specs]
    total = sum(w for w, _ in pairs)
    return round(sum(w * v for w, v in pairs) / total, 3) if total else 0.0


def aggregate(by_note: Mapping[str, float], specs: Collection[NoteSpec]) -> dict[str, Any]:
    """The stored shape: ``{"score", "by_category", "by_note", "notes", "method"}``."""
    scores = {s.path: round(by_note.get(s.path, 0.0), 3) for s in specs}
    categories: dict[str, list[NoteSpec]] = {}
    for s in specs:
        categories.setdefault(s.category, []).append(s)
    return {
        "score": _weighted(scores, specs),
        "by_category": {c: _weighted(scores, members) for c, members in sorted(categories.items())},
        "by_note": scores,
        "notes": {
            "expected": len(specs),
            "present": sum(1 for s in specs if s.path in by_note),
        },
        "method": METHOD,
    }


def brain_quality(texts: Mapping[str, str], exists: Exists | None = None) -> dict[str, Any]:
    """The score of a Brain whose notes (Brain path → text) are all in hand."""
    specs = expected_specs(texts)
    by_note = {
        s.path: note_quality(s, texts[s.path], exists).score for s in specs if s.path in texts
    }
    return aggregate(by_note, specs)


def release_quality(
    notes: Collection[str],
    texts: Mapping[str, str],
    kept: Mapping[str, float],
    exists: Exists | None = None,
) -> dict[str, Any]:
    """The score of a version whose notes are ``notes`` (Brain paths): a note of ``texts`` is scored from
    its text, another takes its score in ``kept`` (the caller checked its document did not change) — the
    caller gives the text of a note that has neither. A required note absent from ``notes`` scores 0."""
    specs = expected_specs(notes)
    present = set(notes)
    by_note: dict[str, float] = {}
    for s in specs:
        if s.path not in present:
            continue
        if s.path in texts:
            by_note[s.path] = note_quality(s, texts[s.path], exists).score
        elif s.path in kept:
            by_note[s.path] = float(kept[s.path])
    return aggregate(by_note, specs)


def unscored(
    notes: Collection[str], texts: Mapping[str, str], kept: Mapping[str, float]
) -> list[str]:
    """The template notes of ``notes`` whose score :func:`release_quality` cannot give without their
    text: neither written now nor kept from the version before."""
    return sorted(p for p in notes if p not in texts and p not in kept and spec_of(p) is not None)


__all__ = [
    "METHOD",
    "Exists",
    "NoteQuality",
    "aggregate",
    "brain_quality",
    "expected_specs",
    "missing_citations",
    "note_quality",
    "release_quality",
    "spec_of",
    "unscored",
]
