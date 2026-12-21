"""Deterministic grading of Brain notes against the template — pure rules, no IO.

A question is graded by a matching section that is not a placeholder; the verdict rules are the
platform's.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence, Set
from dataclasses import dataclass
from typing import Any, Final, Literal, Optional

from .template import PER_REPO_DIR, NoteSpec, Question, expected_notes

QuestionState = Literal["answered", "partial", "missing", "placeholder"]
QUESTION_STATES: Final[tuple[QuestionState, ...]] = ("answered", "partial", "missing", "placeholder")
BrainVerdict = Literal["convient", "ajustements", "manques", "vide"]

#: Texts that mark an unanswered section (same list as the platform: one score, one rule).
PLACEHOLDERS: Final = (
    "à compléter",
    "a completer",
    "à confirmer",
    "a confirmer",
    "todo",
    "tbd",
    "lorem ipsum",
    "à remplir",
    "a remplir",
    # an English Brain (the platform's `brain.placeholder` vocabulary)
    "to be completed",
    "to be confirmed",
    "to fill in",
)

_HEADING: Final = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_WORD: Final = re.compile(r"[a-z0-9]{4,}")
#: Words of a question that say nothing about its subject.
_STOP: Final = frozenset(
    {
        "quel",
        "quels",
        "quelle",
        "quelles",
        "dans",
        "pour",
        "avec",
        "comment",
        "existent",
        "existe",
        "sont",
        "faut",
        "chaque",
        "elle",
        "elles",
        "ils",
        "projet",
        "depot",
        "lancer",
        "connaitre",
    }
)
_MIN_SUBSTANCE: Final = 40


def _fold(text: str) -> str:
    raw = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in raw if not unicodedata.combining(c))


def _words(text: str) -> set[str]:
    return {w for w in _WORD.findall(_fold(text)) if w not in _STOP}


def front_matter(text: str) -> dict[str, str]:
    """The ``key: value`` lines of a leading ``---`` block (no YAML library in the domain); a
    leading byte order mark is skipped."""
    lines = text.removeprefix("\ufeff").splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    found: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return found
        key, sep, value = line.partition(":")
        if sep and key.strip():
            found[key.strip()] = value.strip().strip("'\"")
    return {}


def _body(text: str) -> str:
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        for i, line in enumerate(lines[1:], start=1):
            if line.strip() == "---":
                return "\n".join(lines[i + 1 :])
    return text


@dataclass(frozen=True)
class Section:
    heading: str
    text: str
    level: int = 2


def sections(text: str) -> list[Section]:
    out: list[Section] = []
    heading, level = "", 0
    buf: list[str] = []
    for line in _body(text).splitlines():
        match = _HEADING.match(line)
        if match:
            out.append(Section(heading, "\n".join(buf).strip(), level))
            heading, level, buf = match.group(2), len(match.group(1)), []
        else:
            buf.append(line)
    out.append(Section(heading, "\n".join(buf).strip(), level))
    return [s for s in out if s.heading or s.text]


def is_placeholder(text: str) -> bool:
    folded = _fold(text).strip()
    if not folded:
        return True
    stripped = re.sub(r"[\s>*_`\-.:…]+", " ", folded).strip()
    return any(stripped.startswith(_fold(p)) for p in PLACEHOLDERS) or len(stripped) < 8


def _quote(text: str, limit: int = 160) -> str:
    line = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    return line if len(line) <= limit else f"{line[: limit - 1]}…"


def grade_question(text: str, question: Question) -> tuple[QuestionState, str | None]:
    """Deterministic grade of one question in a note: a section whose heading shares a word of the
    question answers it unless it is a placeholder; without one, a note with substance is ``partial``."""
    # A Brain is written in any supported language, whatever the project's: a heading answers the question in
    # any of them (as the platform grades it — an English Brain graded on French words only matched nothing
    # and came out « partial »).
    from .brain_lang import LANGS, question_text
    wanted = _words(question.text).union(*(_words(question_text(question, code)) for code in LANGS))
    best: Section | None = None
    score = 0
    for section in sections(text):
        # The title (``#``) names the note, not one of its answers.
        if not section.heading or section.level <= 1:
            continue
        shared = len(wanted & _words(section.heading))
        if shared > score:
            best, score = section, shared
    if best is not None:
        if is_placeholder(best.text):
            return "placeholder", _quote(best.text) or None
        return "answered", _quote(best.text)
    substance = _body(text).strip()
    if len(substance) >= _MIN_SUBSTANCE and not is_placeholder(substance):
        return "partial", None
    if substance:
        return "placeholder", _quote(substance) or None
    return "missing", None


def find_note(files: Mapping[str, str], spec: NoteSpec) -> str | None:
    """Where the note of ``spec`` is in the client Brain: its exact path (case-insensitive), else a
    file of the same name in a folder of the same name (a different structure: ``docs/technical/
    architecture.md`` for ``technical/architecture.md``). A project note is never taken from a
    ``per-repo/`` folder, nor a note of one folder from another one (final review m11: the MR appended
    to the wrong note)."""
    if spec.path in files:
        return spec.path
    lowered = {p.lower(): p for p in files}
    if spec.path.lower() in lowered:
        return lowered[spec.path.lower()]
    parent, _, name = spec.path.lower().rpartition("/")
    folder = parent.rsplit("/", 1)[-1]

    def fits(path: str) -> bool:
        dirs, _, base = path.lower().rpartition("/")
        if base != name:
            return False
        segments = dirs.split("/") if dirs else []
        if folder != PER_REPO_DIR and PER_REPO_DIR in segments:
            return False
        return not folder or (bool(segments) and segments[-1] == folder)

    same = sorted(p for p in files if fits(p))
    return same[0] if same else None


Grades = Mapping[str, tuple[QuestionState, Optional[str]]]


@dataclass(frozen=True)
class NoteReport:
    spec: NoteSpec
    found_at: str | None
    category: str | None
    grades: Grades
    #: The note cites code paths that are not in the current tree of the project's repos: it is to be
    #: updated, so the verdict is at best ``ajustements`` (PRD: « convient » means nothing stale).
    stale: bool = False

    @property
    def present(self) -> bool:
        return self.found_at is not None

    @property
    def misplaced(self) -> bool:
        return self.found_at is not None and self.found_at != self.spec.path

    @property
    def uncategorised(self) -> bool:
        return self.found_at is not None and self.category != self.spec.category

    def state(self, question: Question) -> QuestionState:
        return self.grades.get(question.id, ("missing", None))[0]


def deterministic_grades(text: str, spec: NoteSpec) -> dict[str, tuple[QuestionState, str | None]]:
    return {q.id: grade_question(text, q) for q in spec.questions}


def structure(files: Mapping[str, str], repos: Iterable[str]) -> list[tuple[NoteSpec, str | None]]:
    """Step ``structure``: every expected note and where it was found (``None`` = absent)."""
    return [(spec, find_note(files, spec)) for spec in expected_notes(repos)]


def note_report(
    spec: NoteSpec,
    found_at: str | None,
    text: str,
    grades: Grades,
    existing: Set[str] | None = None,
) -> NoteReport:
    """``existing``: the cited code paths found in the current tree (``None``: the tree is unknown, no
    note is stale)."""
    if found_at is None:
        return NoteReport(spec, None, None, {})
    category = front_matter(text).get("category")
    return NoteReport(spec, found_at, category or None, grades, is_stale(text, existing))


# --- Stale notes: code paths cited that are gone ------------------------------------------------

_BACKTICKED: Final = re.compile(r"`([^`\s]+)`")
_LISTED: Final = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(\S+?)[\s:,;]*$", re.MULTILINE)
_PATH: Final = re.compile(r"^(?:\./)?[\w.@-]+(?:/[\w.@-]+)*/[\w@-][\w.@-]*\.[A-Za-z0-9]{1,8}$")


def cited_paths(text: str) -> set[str]:
    """The code paths a note cites: backticked or listed, with a ``/`` and a file extension (an URL is
    not a path)."""
    found: set[str] = set()
    for raw in [*_BACKTICKED.findall(text), *_LISTED.findall(text)]:
        candidate = raw.strip().strip("`").rstrip(".,;:)")
        candidate = candidate.split("#", 1)[0].split(":", 1)[0] if "://" not in candidate else ""
        if candidate and _PATH.match(candidate):
            found.add(candidate.removeprefix("./"))
    return found


def is_stale(text: str, existing: Set[str] | None) -> bool:
    """A note is stale when it cites code paths that no longer exist in the current tree."""
    if existing is None:
        return False
    return any(path not in existing for path in cited_paths(text))


def verdict(reports: Sequence[NoteReport], markdown_count: int) -> BrainVerdict:
    """D8: ``vide`` = no note at all; ``convient`` = every required note there and every required
    question answered, at the expected place with its category, and no note stale; ``ajustements`` = the
    same content but another structure (paths or categories: a brain-map and headers fix it) or a note
    to update (stale: it cites code that is gone, listed by ``analysis_notes``); ``manques``
    otherwise."""
    if markdown_count == 0:
        return "vide"
    required = [r for r in reports if r.spec.required]
    content_ok = all(
        r.present and all(r.state(q) == "answered" for q in r.spec.required_questions)
        for r in required
    )
    if not content_ok:
        return "manques"
    if any(r.misplaced or r.uncategorised or r.stale for r in reports if r.present):
        return "ajustements"
    return "convient"


def analysis_notes(reports: Sequence[NoteReport]) -> list[dict[str, Any]]:
    return [
        {
            "path": r.spec.path,
            "title": r.spec.title,
            "required": r.spec.required,
            "present": r.present,
            "category": r.category,
            "stale": r.stale,
            "questions": [
                {
                    "id": q.id,
                    "text": q.text,
                    "required": q.required,
                    "state": r.grades.get(q.id, ("missing", None))[0],
                    "quote": r.grades.get(q.id, ("missing", None))[1],
                }
                for q in r.spec.questions
            ],
        }
        for r in reports
    ]


def analysis_summary(reports: Sequence[NoteReport]) -> dict[str, int]:
    questions = [(r, q) for r in reports for q in r.spec.questions]
    return {
        "notes_expected": len(reports),
        "notes_present": sum(1 for r in reports if r.present),
        "questions_answered": sum(1 for r, q in questions if r.state(q) == "answered"),
        "questions_total": len(questions),
    }


def idle_analysis() -> dict[str, Any]:
    return {
        "status": "idle",
        "steps": [{"key": k, "status": "pending"} for k in ANALYSIS_STEPS],
        "verdict": None,
        "notes": [],
        "summary": {
            "notes_expected": 0,
            "notes_present": 0,
            "questions_answered": 0,
            "questions_total": 0,
        },
        "error": None,
    }


def markdown_files(files: Mapping[str, str]) -> dict[str, str]:
    return {p: t for p, t in files.items() if p.lower().endswith(".md")}
