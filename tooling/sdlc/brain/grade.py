"""The MEANING of a Brain, measured per note and per question of the template — pure, no IO.

A note is not right because it exists, nor because it has the expected sections: it is right when it ANSWERS the
questions of its ``NoteSpec`` (``domain/brain_template.py``) with project-specific facts backed by the files they
come from. The grade of each question comes from an LLM judge (``application/brain_grade.py``) or, when no judge is
usable, from the deterministic rules; this module holds what does not depend on who graded:

- the scoring: answered = 1, partial = 0.5, missing = 0; a required question weighs 2, an optional one 1; an
  « answered » without an existing evidence file counts as partial (an unbacked answer is not a fact); the note's
  score is then multiplied by the share of its cited files that DO exist (``domain/brain_citations.py``);
- the Brain score: the mean of the expected notes' scores, a required note weighing 2, an optional one 1; an
  expected note absent from the Brain counts as 0;
- the judge's answer, parsed tolerantly (``parse_judge_json``);
- a short French Markdown table for a build log and the measurement report (``grade_markdown``).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final, Literal, cast

from .citations import find_citations
from .template import NoteSpec

QuestionState = Literal["answered", "partial", "missing"]
QUESTION_STATES: Final[tuple[QuestionState, ...]] = ("answered", "partial", "missing")
GradedBy = Literal["llm", "rules"]

_VALUE: Final[dict[QuestionState, float]] = {"answered": 1.0, "partial": 0.5, "missing": 0.0}
_REQUIRED_WEIGHT: Final = 2.0
_OPTIONAL_WEIGHT: Final = 1.0
#: Bounds of what a judge's answer may carry (a model can loop).
_MAX_EVIDENCE: Final = 10
_MAX_EVIDENCE_CHARS: Final = 200


@dataclass(frozen=True)
class QuestionGrade:
    id: str
    state: QuestionState
    #: The files that back the answer (repo paths), as the judge cited them.
    evidence: tuple[str, ...] = ()


@dataclass(frozen=True)
class NoteGrade:
    path: str
    questions: tuple[QuestionGrade, ...]
    cited: tuple[str, ...] = ()
    missing_files: tuple[str, ...] = ()
    graded_by: GradedBy = "rules"
    score: float = 0.0
    #: False: the note was expected but is not in the Brain (score 0, every question missing).
    present: bool = True

    def count(self, state: QuestionState) -> int:
        return sum(1 for q in self.questions if q.state == state)


@dataclass(frozen=True)
class BrainGrade:
    notes: tuple[NoteGrade, ...]
    score: float
    by_category: Mapping[str, float] = field(default_factory=dict)


def _weight(required: bool) -> float:
    return _REQUIRED_WEIGHT if required else _OPTIONAL_WEIGHT


def _backed(evidence: Iterable[str], missing_files: Iterable[str]) -> bool:
    absents = set(missing_files)
    return any(e.strip() and e not in absents for e in evidence)


def normalise_questions(
    spec: NoteSpec, grades: Iterable[QuestionGrade], missing_files: Sequence[str] = ()
) -> tuple[QuestionGrade, ...]:
    """The grades in the template's order, one per question of ``spec``: a question without a grade is
    missing, a grade of an unknown id is dropped, and an « answered » without an existing evidence file
    becomes partial."""
    par_id: dict[str, QuestionGrade] = {}
    for g in grades:
        par_id.setdefault(g.id, g)
    out: list[QuestionGrade] = []
    for q in spec.questions:
        trouve = par_id.get(q.id)
        if trouve is None:
            out.append(QuestionGrade(q.id, "missing"))
        elif trouve.state == "answered" and not _backed(trouve.evidence, missing_files):
            out.append(QuestionGrade(q.id, "partial", trouve.evidence))
        else:
            out.append(trouve)
    return tuple(out)


def score_note(
    spec: NoteSpec,
    questions: Sequence[QuestionGrade],
    cited: Sequence[str] = (),
    missing_files: Sequence[str] = (),
) -> float:
    """The score of one note in [0, 1] (see the module docstring)."""
    etats = {g.id: g for g in normalise_questions(spec, questions, missing_files)}
    poids = sum(_weight(q.required) for q in spec.questions)
    if poids == 0:
        return 0.0
    brut = sum(_weight(q.required) * _VALUE[etats[q.id].state] for q in spec.questions) / poids
    if cited:
        absents = len(set(missing_files) & set(cited))
        brut *= 1.0 - absents / len(set(cited))
    return round(brut, 3)


def make_note_grade(
    spec: NoteSpec,
    grades: Iterable[QuestionGrade],
    *,
    content: str,
    exists: Callable[[str], bool] | None,
    graded_by: GradedBy,
) -> NoteGrade:
    """The grade of a note present in the Brain: its citations (``find_citations``), the cited files
    ``exists`` refuses (``None``: the repos are unknown, nothing is counted missing), the normalised
    question grades and the score."""
    cited = find_citations(content)
    missing = tuple(p for p in cited if exists is not None and not _safe_exists(exists, p))
    grades = tuple(grades)
    # An evidence file the judge names but the repos do not have backs nothing either (it is not
    # counted in ``missing_files``: that list is about what the NOTE cites).
    sans_preuve = set(missing)
    if exists is not None:
        sans_preuve |= {
            e for g in grades for e in g.evidence if e not in cited and not _safe_exists(exists, e)
        }
    questions = normalise_questions(spec, grades, tuple(sans_preuve))
    return NoteGrade(
        path=spec.path,
        questions=questions,
        cited=cited,
        missing_files=missing,
        graded_by=graded_by,
        score=score_note(spec, questions, cited, missing),
    )


def _safe_exists(exists: Callable[[str], bool], path: str) -> bool:
    try:
        return bool(exists(path))
    except Exception:  # an unreadable repo cannot confirm a file
        return False


def absent_note(spec: NoteSpec) -> NoteGrade:
    return NoteGrade(
        path=spec.path,
        questions=tuple(QuestionGrade(q.id, "missing") for q in spec.questions),
        score=0.0,
        present=False,
    )


def _moyenne(paires: Sequence[tuple[float, float]]) -> float:
    poids = sum(p for _, p in paires)
    return round(sum(s * p for s, p in paires) / poids, 3) if poids else 0.0


def aggregate(note_grades: Iterable[NoteGrade], notes: Sequence[NoteSpec]) -> BrainGrade:
    """The Brain's grade over the EXPECTED notes (``notes``, template order): an expected note without a
    grade counts as 0; a grade of a note the template does not expect is ignored."""
    par_chemin: dict[str, NoteGrade] = {}
    for g in note_grades:
        par_chemin.setdefault(g.path, g)
    retenues = tuple(par_chemin.get(spec.path) or absent_note(spec) for spec in notes)
    paires = [(g.score, _weight(spec.required)) for g, spec in zip(retenues, notes, strict=True)]
    categories: dict[str, list[tuple[float, float]]] = {}
    for (score, poids), spec in zip(paires, notes, strict=True):
        categories.setdefault(spec.category, []).append((score, poids))
    return BrainGrade(
        notes=retenues,
        score=_moyenne(paires),
        by_category={cat: _moyenne(p) for cat, p in categories.items()},
    )


# --- Report ---------------------------------------------------------------------------------------


def _pct(score: float) -> str:
    return f"{round(score * 100)} %"


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def grade_markdown(grade: BrainGrade, *, max_missing_files: int = 5) -> str:
    """A short French Markdown report: one row per note, then the total and the score per category."""
    lignes = [
        "| Note | Score | Répondues | Partielles | Manquantes | Fichiers introuvables | Juge |",
        "|---|---:|---:|---:|---:|---|---|",
    ]
    for n in grade.notes:
        manquants = ", ".join(f"`{_cell(p)}`" for p in n.missing_files[:max_missing_files])
        if len(n.missing_files) > max_missing_files:
            manquants += f" (+{len(n.missing_files) - max_missing_files})"
        juge = "absente" if not n.present else ("LLM" if n.graded_by == "llm" else "règles")
        lignes.append(
            f"| `{_cell(n.path)}` | {_pct(n.score)} | {n.count('answered')} | {n.count('partial')} "
            f"| {n.count('missing')} | {manquants or '—'} | {juge} |"
        )
    lignes += ["", f"**Total : {_pct(grade.score)}**", ""]
    if grade.by_category:
        lignes += ["| Catégorie | Score |", "|---|---:|"]
        lignes += [f"| {cat} | {_pct(s)} |" for cat, s in grade.by_category.items()]
    return "\n".join(lignes) + "\n"


def grade_json(grade: BrainGrade) -> dict[str, Any]:
    """The grade as plain JSON (measurement report)."""
    return {
        "score": grade.score,
        "by_category": dict(grade.by_category),
        "notes": [
            {
                "path": n.path,
                "present": n.present,
                "score": n.score,
                "graded_by": n.graded_by,
                "cited": list(n.cited),
                "missing_files": list(n.missing_files),
                "questions": [
                    {"id": q.id, "state": q.state, "evidence": list(q.evidence)}
                    for q in n.questions
                ],
            }
            for n in grade.notes
        ],
    }


# --- The judge's answer ---------------------------------------------------------------------------


def _strip_fences(text: str) -> str:
    t = text.strip()
    debut = t.find("```")
    if debut == -1:
        return t
    reste = t[debut + 3 :]
    reste = reste.split("\n", 1)[1] if "\n" in reste else ""  # drops the ``json`` info string
    fin = reste.rfind("```")
    return (reste[:fin] if fin != -1 else reste).strip()


def _load(text: str) -> object:
    t = _strip_fences(text)
    try:
        return json.loads(t)
    except ValueError:
        pass
    debut, fin = t.find("{"), t.rfind("}")
    if debut == -1 or fin <= debut:
        raise ValueError("aucun objet JSON dans la réponse")
    return json.loads(t[debut : fin + 1])


def _evidence(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    out: list[str] = []
    for item in value:
        if isinstance(item, str):
            path = item.strip().strip("`").strip()
            if path and len(path) <= _MAX_EVIDENCE_CHARS and path not in out:
                out.append(path)
        if len(out) >= _MAX_EVIDENCE:
            break
    return tuple(out)


def _parse_judge(text: str, note: NoteSpec) -> tuple[tuple[QuestionGrade, ...] | None, str]:
    try:
        data = _load(text or "")
    except ValueError as exc:
        return None, f"JSON invalide ({exc})"
    if not isinstance(data, dict) or not isinstance(data.get("questions"), list):
        return None, 'objet attendu : {"questions": [...]}'
    connus = {q.id for q in note.questions}
    trouvees: dict[str, QuestionGrade] = {}
    for item in data["questions"]:
        if not isinstance(item, dict):
            continue
        qid, etat = item.get("id"), item.get("state")
        if not isinstance(qid, str) or qid not in connus or qid in trouvees:
            continue
        etat = etat.strip().lower() if isinstance(etat, str) else etat
        if etat not in QUESTION_STATES:
            continue
        trouvees[qid] = QuestionGrade(
            qid, cast(QuestionState, etat), _evidence(item.get("evidence"))
        )
    if not trouvees:
        return None, "aucune question reconnue (ids attendus : " + ", ".join(sorted(connus)) + ")"
    return tuple(trouvees.get(q.id) or QuestionGrade(q.id, "missing") for q in note.questions), ""


def parse_judge_json(text: str, note: NoteSpec) -> tuple[QuestionGrade, ...] | None:
    """The judge's grades of ``note``, one per question in the template's order, or ``None`` when the
    answer is unusable (not JSON, wrong shape, no known question). Tolerant to a Markdown fence and a
    preamble; unknown ids and invalid states are ignored; a question the judge did not grade is missing."""
    return _parse_judge(text, note)[0]


def judge_json_problem(text: str, note: NoteSpec) -> str:
    """Why ``parse_judge_json`` refuses ``text`` (French, sent back to the judge for its retry); "" if usable."""
    return _parse_judge(text, note)[1]


# --- The judge's rubric (same prompt as the platform; here the judge is the Claude session) ---------

#: A note longer than this is cut before it goes to the judge (a Brain note is short by design).
_NOTE_MAX_CHARS: Final = 16_000
_MAX_JUDGE_TOKENS: Final = 2_048

JUDGE_SYSTEM: Final = (
    "Tu es un évaluateur exigeant de la documentation d'un projet logiciel (le « Brain »). "
    "On te donne UNE note et la liste des questions auxquelles elle doit répondre. Pour chaque question, "
    "décide :\n"
    "- « answered » UNIQUEMENT si la note donne une réponse concrète et propre à CE projet (noms réels de "
    "services, de fichiers, de commandes, de tables, de règles), appuyée par au moins un fichier cité ;\n"
    "- « partial » si la note en parle de façon générique, incomplète, ou marquée « à confirmer » ;\n"
    "- « missing » si la note ne contient qu'un texte de remplissage (« À compléter »), rien sur le sujet, "
    "ou seulement une question ouverte.\n"
    "« evidence » = les chemins de fichiers, cités DANS la note, qui appuient la réponse (liste vide sinon). "
    "N'invente aucun chemin. Réponds UNIQUEMENT par un objet JSON, sans texte autour, de la forme : "
    '{"questions": [{"id": "<id>", "state": "answered|partial|missing", "evidence": ["<chemin>"]}]}'
)

JUDGE_SCHEMA: Final[dict[str, Any]] = {
    "type": "object",
    "properties": {
        "questions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "state": {"type": "string", "enum": ["answered", "partial", "missing"]},
                    "evidence": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["id", "state", "evidence"],
            },
        }
    },
    "required": ["questions"],
}


def judge_prompt(note: NoteSpec, content: str) -> str:
    questions = "\n".join(
        f"- {q.id} ({'obligatoire' if q.required else 'facultative'}) : {q.text}"
        for q in note.questions
    )
    texte = content if len(content) <= _NOTE_MAX_CHARS else content[:_NOTE_MAX_CHARS] + "\n[…coupé]"
    return (
        f"=== NOTE : {note.path} — {note.title} ===\nRôle de la note : {note.purpose}\n\n"
        f"=== QUESTIONS ===\n{questions}\n\n=== CONTENU DE LA NOTE ===\n{texte}\n"
    )
