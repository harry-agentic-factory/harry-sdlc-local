"""`judge` and `grade`: the meaning of the brain, with the Claude session as the judge.

Three measures, each in 0..1, computed here from verdicts that the judge (Claude, `/brain:eval`) writes in
JSON; this module never calls a model:

- **relevance** (`--judgments`): per note of the template, each question answered / partial / missing with
  the files that back the answer; same scoring as the platform (`grade.py`): a required question weighs 2,
  an answer without an existing evidence file is partial, the note's score is multiplied by the share of
  its cited files that exist. A present note without a verdict is graded by the deterministic rules,
  capped at partial (rules cannot judge meaning);
- **correctness** (`--answers`): the reference questions of `_questions.md`, answered from the brain only
  and compared with the expected answer a person wrote; score = correct and sourced / total;
- **fidelity** (`--citations`): a sample of claims whose cited file was opened at the commit; score =
  claims the file supports / claims checked.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from . import gitio
from .gitio import BrainError
from .grade import (JUDGE_SYSTEM, QuestionGrade, aggregate, judge_prompt, make_note_grade,
                    parse_judge_json)
from .brain_lang import note_lang, question_text
from .grading import deterministic_grades
from .notes import collect, read_blobs
from .quality import expected_specs
from .ref import resolve_in
from .score import _exists

ANSWER_STATES = ("juste-sourcee", "juste-sans-source", "partielle", "fausse", "absente")


def _texts(repo, ref, excludes, map_path):
    brain = gitio.open_brain(repo)
    commit = resolve_in(brain, ref if ref is not None else "HEAD").commit
    ns = collect(brain, commit, excludes=excludes, map_path=map_path)
    return commit, {p: b.decode("utf-8", errors="replace") for p, b in read_blobs(brain, ns.notes).items()}


def judge(repo: str | Path, ref: str | None = None, *, excludes: Iterable[str] = (),
          map_path: str | Path | None = None) -> dict:
    """What the judge must grade: the rubric and, per expected note, its prompt (or `absent`)."""
    commit, texts = _texts(repo, ref, excludes, map_path)
    notes = []
    for spec in expected_specs(texts):
        text = texts.get(spec.path)
        code = note_lang(text) if text is not None else "fr"
        notes.append({"path": spec.path, "required": spec.required, "absent": text is None,
                      "questions": [{"id": q.id, "text": question_text(q, code), "required": q.required}
                                    for q in spec.questions],
                      "prompt": None if text is None else judge_prompt(spec, text)})
    return {"commit": commit, "system": JUDGE_SYSTEM,
            "format": {"<note path>": {"questions": [{"id": "<id>", "state": "answered|partial|missing",
                                                      "evidence": ["<path>"]}]}},
            "notes": notes}


def _load(path: str | Path | None, what: str):
    if path is None:
        return None
    try:
        return json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise BrainError("verdicts_invalid", f"{what}: {err}") from None


def _rules(spec, text) -> tuple[QuestionGrade, ...]:
    out = []
    for qid, (state, _quote) in deterministic_grades(text, spec).items():
        capped = "partial" if state in ("answered", "partial") else "missing"
        out.append(QuestionGrade(qid, capped))
    return tuple(out)


def relevance(texts: dict[str, str], judgments: dict, exists) -> dict:
    specs = expected_specs(texts)
    grades = []
    for spec in specs:
        text = texts.get(spec.path)
        if text is None:
            continue
        verdict = judgments.get(spec.path)
        parsed = parse_judge_json(json.dumps(verdict), spec) if verdict is not None else None
        by = "llm" if parsed is not None else "rules"
        grades.append(make_note_grade(spec, parsed if parsed is not None else _rules(spec, text),
                                      content=text, exists=exists, graded_by=by))
    brain = aggregate(grades, specs)
    return {"score": brain.score, "by_category": dict(brain.by_category),
            "by_note": {g.path: {"score": g.score, "present": g.present, "graded_by": g.graded_by,
                                 "answered": g.count("answered"), "partial": g.count("partial"),
                                 "missing": g.count("missing"), "missing_files": list(g.missing_files)}
                        for g in brain.notes}}


def correctness(answers: list) -> dict:
    if not isinstance(answers, list) or not answers:
        raise BrainError("verdicts_invalid", "answers: a non-empty list of {id, status} is expected")
    counts = {s: 0 for s in ANSWER_STATES}
    failed = []
    for a in answers:
        status = a.get("status") if isinstance(a, dict) else None
        if status not in counts:
            raise BrainError("verdicts_invalid", f"answers: unknown status {status!r} (expected {', '.join(ANSWER_STATES)})")
        counts[status] += 1
        if status != "juste-sourcee":
            failed.append({"id": a.get("id"), "status": status, "cause": a.get("cause", "")})
    return {"score": round(counts["juste-sourcee"] / len(answers), 3), "total": len(answers),
            "counts": counts, "failed": failed}


def fidelity(citations: list) -> dict:
    if not isinstance(citations, list) or not citations:
        raise BrainError("verdicts_invalid", "citations: a non-empty list of {note, file, claim, supported} is expected")
    bad = [c for c in citations if not (isinstance(c, dict) and c.get("supported") is True)]
    return {"score": round(1 - len(bad) / len(citations), 3), "checked": len(citations),
            "unsupported": [{k: c.get(k) for k in ("note", "file", "claim")} for c in bad if isinstance(c, dict)]}


def grade(repo: str | Path, ref: str | None = None, *, judgments: str | Path | None = None,
          answers: str | Path | None = None, citations: str | Path | None = None,
          code: Iterable[str | Path] = (), excludes: Iterable[str] = (),
          map_path: str | Path | None = None) -> dict:
    commit, texts = _texts(repo, ref, excludes, map_path)
    roots = [Path(c).expanduser().resolve() for c in code]
    out: dict = {"commit": commit}
    j = _load(judgments, "judgments")
    if j is not None and not isinstance(j, dict):
        raise BrainError("verdicts_invalid", "judgments: an object {note path: verdict} is expected")
    out["relevance"] = relevance(texts, j or {}, _exists(set(texts), roots) if roots else None)
    a = _load(answers, "answers")
    if a is not None:
        out["correctness"] = correctness(a)
    c = _load(citations, "citations")
    if c is not None:
        out["fidelity"] = fidelity(c)
    return out


def format_text(result: dict) -> str:
    r = result["relevance"]
    lines = [f"relevance   {r['score']} ({result['commit'][:12]})"]
    lines += [f"  {cat:<8} {v}" for cat, v in sorted(r["by_category"].items())]
    if "correctness" in result:
        c = result["correctness"]
        lines.append(f"correctness {c['score']} ({c['counts']['juste-sourcee']}/{c['total']} correct and sourced)")
        lines += [f"  {f['id']}: {f['status']} {f['cause']}".rstrip() for f in c["failed"]]
    if "fidelity" in result:
        f = result["fidelity"]
        lines.append(f"fidelity    {f['score']} ({f['checked']} claims checked)")
        lines += [f"  {u['note']}: {u['claim']} -> {u['file']} not supported" for u in f["unsupported"]]
    return "\n".join(lines)
