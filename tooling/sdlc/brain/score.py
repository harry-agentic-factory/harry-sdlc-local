"""`score`: the deterministic quality score of the brain at one commit (method `deterministic-v1`).

The same rules as the platform (one library, one score): each note of the v2 template scores the mean of
its sections (title, category, Résumé, Sources, Questions ouvertes), its template questions answered and
its cited files that exist; a required note that is absent scores 0; the brain scores the weighted mean.
No model, no network: the notes are read at the commit, never from the working copy.

Cited files are checked against the notes of the commit and, if given, the code folders (`--code`,
repeatable). A citation that can be checked nowhere does not count against the note.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from . import gitio
from .notes import collect, read_blobs
from .quality import METHOD, brain_quality
from .ref import resolve_in


def _exists(note_paths: set[str], code: list[Path]):
    def exists(rel: str) -> bool | None:
        rel = rel.strip().lstrip("./")
        if rel in note_paths:
            return True
        if not code:
            return None
        return any((root / rel).is_file() for root in code)
    return exists


def score(repo: str | Path, ref: str | None = None, *, code: Iterable[str | Path] = (),
          excludes: Iterable[str] = (), map_path: str | Path | None = None) -> dict:
    """Score the brain at `ref` (None = `HEAD`).

    Returns {commit, method, score, by_category, notes: {expected, present}, by_note, gaps}.
    `gaps` lists, per expected note, what is missing: the note itself, its sections, its
    required questions not answered.
    """
    brain = gitio.open_brain(repo)
    commit = resolve_in(brain, ref if ref is not None else "HEAD").commit
    ns = collect(brain, commit, excludes=excludes, map_path=map_path)
    texts = {p: b.decode("utf-8", errors="replace") for p, b in read_blobs(brain, ns.notes).items()}
    roots = [Path(c).expanduser().resolve() for c in code]
    result = brain_quality(texts, _exists(set(texts), roots))
    return {"commit": commit, "method": METHOD, "score": result["score"],
            "by_category": result["by_category"], "notes": result["notes"],
            "by_note": result["by_note"], "gaps": _gaps(texts, result["by_note"])}


def _gaps(texts: dict[str, str], by_note: dict[str, float]) -> list[dict]:
    from .grading import grade_question
    from .quality import spec_of
    out = []
    for path in by_note:
        spec = spec_of(path)
        if spec is None:
            continue
        text = texts.get(path)
        if text is None:
            out.append({"path": path, "required": spec.required, "missing": "note"})
            continue
        unanswered = [q.text for q in spec.required_questions
                      if grade_question(text, q)[0] not in ("answered", "partial")]
        if unanswered:
            out.append({"path": path, "required": spec.required, "missing": "questions",
                        "questions": unanswered})
    return out


def format_text(result: dict) -> str:
    lines = [f"score {result['score']} ({result['method']}, {result['commit'][:12]})",
             f"notes {result['notes']['present']}/{result['notes']['expected']} expected notes present"]
    lines += [f"  {cat:<8} {val}" for cat, val in sorted(result["by_category"].items())]
    for gap in result["gaps"]:
        mark = "required" if gap["required"] else "optional"
        if gap["missing"] == "note":
            lines.append(f"missing  {gap['path']} ({mark})")
        else:
            for q in gap["questions"]:
                lines.append(f"question {gap['path']}: {q}")
    return "\n".join(lines)
