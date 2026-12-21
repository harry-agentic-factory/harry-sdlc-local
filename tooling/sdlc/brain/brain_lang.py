"""The language of the Brain's notes. PURE, no IO.

Ported from the platform (``domain/brain_lang.py``, AISDLC-BRAINVER-9), the template part only: a Brain is
WRITTEN in its project's language, and every reader accepts the names of every language. French is the source:
a French project gets, byte for byte, the Brain it always got.

What changes with the language: each note's title and purpose, each question's text (looked up by the note's
path and by the question's stable ``id``), and the fixed sections of a note (« Résumé », « Sources »,
« Questions ouvertes »). What never changes (codes, not language): the note paths and folders, the category
codes of the front matter, the question ids.

Not ported: ``localize_note`` and its phrase tables, which translate what the platform's build writes itself.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import replace
from typing import Final, Literal

from .. import lang as _lang
from .template import PER_REPO_DIR, NoteSpec, Question

LANGS: Final[tuple[str, ...]] = _lang.LANGS
DEFAULT_LANG: Final = _lang.DEFAULT_LANG


def brain_lang(value: object) -> str:
    """A project's language as the Brain writes it: ``en-GB``, ``EN`` → ``en``; anything unknown → French."""
    return _lang.normalize_lang(str(value or ""))


# --- The fixed sections of a note -----------------------------------------------------------------

SectionKey = Literal["summary", "sources", "open_questions"]

_SECTIONS: Final[Mapping[SectionKey, Mapping[str, str]]] = {
    "summary": {"fr": "Résumé", "en": "Summary"},
    "sources": {"fr": "Sources", "en": "Sources"},
    "open_questions": {"fr": "Questions ouvertes", "en": "Open questions"},
}


def section_name(key: SectionKey, lang: object = DEFAULT_LANG) -> str:
    """The heading of a fixed section in ``lang``."""
    return _SECTIONS[key][brain_lang(lang)]


def section_names(key: SectionKey) -> tuple[str, ...]:
    """Every language's heading of a fixed section, French first (what a reader accepts)."""
    return tuple(dict.fromkeys(_SECTIONS[key][code] for code in LANGS))


_OWN_KEYS: Final[tuple[SectionKey, ...]] = ("summary", "open_questions")
#: The fixed headings only a note of that language carries (« Sources » is the same in several).
_OWN_HEADINGS: Final[Mapping[str, frozenset[str]]] = {
    code: frozenset(_SECTIONS[k][code] for k in _OWN_KEYS if _SECTIONS[k][code] != _SECTIONS[k][DEFAULT_LANG])
    for code in LANGS
    if code != DEFAULT_LANG
}


def note_lang(content: str) -> str:
    """The language a note is written in, read from its fixed sections (« Summary », « Open questions »… in that
    language); French otherwise."""
    for line in content.splitlines():
        if line.startswith("## "):
            heading = line[3:].strip()
            for code, own in _OWN_HEADINGS.items():
                if heading in own:
                    return code
    return DEFAULT_LANG


# --- The note template in English (by path, by question id) ---------------------------------------

_NOTES_EN: Final[Mapping[str, tuple[str, str]]] = {
    "README.md": (
        "Brain map",
        "The way in: what the project is and the Brain's table of contents.",
    ),
    "CLAUDE.md": ("How to use the Brain", "What the Brain is, its structure, where to put what."),
    "functional/overview.md": (
        "Overview",
        "What the product does, for whom, and what it does not do.",
    ),
    "functional/glossary.md": ("Glossary", "The business and technical vocabulary, defined."),
    "functional/actors-and-roles.md": (
        "Actors and roles",
        "Who uses the product and who is allowed to do what.",
    ),
    "functional/business-rules.md": (
        "Business rules",
        "The business invariants the code enforces (validations, lifecycles), with their file.",
    ),
    "functional/breakdown.md": (
        "Functional breakdown",
        "The product's epics, features and stories.",
    ),
    "technical/architecture.md": ("Architecture", "The components, who calls whom, the stack."),
    "technical/repos.md": ("Repo map", "The project's repos and their role."),
    "technical/data-model.md": (
        "Data model",
        "The entities, the tables, the migrations, who owns which data.",
    ),
    "technical/integrations.md": (
        "Integrations",
        "The external systems: APIs, queues, identity provider, mail.",
    ),
    "technical/conventions.md": (
        "Conventions",
        "The cross-cutting rules: error format, test levels, validation.",
    ),
    "technical/config-management.md": (
        "Configuration management",
        "Where the configuration comes from and how it changes per environment.",
    ),
    "technical/local-dev-environment.md": (
        "Local development environment",
        "How to run the project on a workstation.",
    ),
    "technical/traceability.md": ("Traceability", "Requirements, epics and stories, linked."),
    "operations/environments.md": (
        "Environments",
        "The environments, their addresses, what runs where (never a secret).",
    ),
    "operations/ci-cd.md": ("CI/CD", "The build and deployment pipelines."),
    "operations/deployment.md": (
        "Deployment",
        "How the project is deployed (Kubernetes, compose, Helm).",
    ),
    "operations/observability.md": ("Observability", "Logs, dashboards, alerts."),
    "operations/runbook.md": ("Runbook", "Known incidents and how to resolve them."),
    "operations/testing.md": (
        "Testing and acceptance",
        "How the project is tested and accepted: the test suites, the test data, where and how acceptance "
        "happens, what is not covered.",
    ),
}

#: The purpose of a ``per-repo/`` note (its title is the repo's name, in every language).
_PER_REPO_PURPOSE_EN: Final = (
    "What the repo {repo} does in the project, how to build it, what it exposes and consumes."
)

_QUESTIONS_EN: Final[Mapping[str, str]] = {
    "readme.what": "What does the project do, in two sentences?",
    "readme.toc": "Where is each note of the Brain (table of contents)?",
    "claude.structure": "What is the structure of the Brain?",
    "claude.where": "Where does a new piece of information go?",
    "overview.purpose": "What problem does the product solve, and for whom?",
    "overview.capabilities": "What are its main capabilities?",
    "overview.scope": "What is outside the product?",
    "glossary.terms": "What are the business terms (entities, statuses) and their definition?",
    "glossary.tech": "Which technical terms specific to the project should be known?",
    "actors.who": "Which actors use the product?",
    "actors.rights": "Which roles and permissions exist, and where are they defined?",
    "rules.invariants": "Which business rules does the code enforce, and in which file?",
    "rules.lifecycle": "Which lifecycles (statuses, transitions) exist?",
    "breakdown.tree": "Which epics and features make up the product?",
    "archi.components": "What are the components (services, front end, workers)?",
    "archi.calls": "Who calls whom, and by what means (HTTP, queue, shared database)?",
    "archi.stack": "What is the technical stack?",
    "repos.roles": "Which repos make up the project, and what is the role of each?",
    "data.entities": "Which entities and tables exist?",
    "data.owner": "Which repo owns which data?",
    "data.migrations": "How does the schema evolve (migrations)?",
    "integrations.list": "Which external systems does the project exchange with, and how?",
    "conventions.code": "Which code and API conventions are followed?",
    "conventions.tests": "Which test levels exist, and how are they run?",
    "config.sources": "Where does the configuration come from (files, variables, vault)?",
    "localdev.run": "How is the project run locally?",
    "trace.matrix": "Which requirements are covered by which stories?",
    "envs.list": "Which environments exist (dev, staging, prod…)?",
    "envs.where": "Where does each component run, and at which address?",
    "cicd.pipelines": "Which pipelines build, test and deploy, and on which trigger?",
    "deploy.how": "How is the project deployed, and how is it rolled back?",
    "observ.where": "Where are the logs, the metrics and the alerts?",
    "runbook.incidents": "Which incidents are known, and how are they resolved?",
    "testing.suites": "Which test suites exist (unit, integration, contract), and how are they run?",
    "testing.e2e": "Are there end-to-end tests, with which tool, and against which environment?",
    "testing.data": "Where does the test data come from (fixtures, datasets, acceptance accounts)?",
    "testing.acceptance": "On which environment does acceptance happen, and who signs it off?",
    "testing.gaps": "What do the tests not cover, and how is it checked by hand?",
    "repo.role": "What is the role of this repo in the project?",
    "repo.stack": "What is its stack (languages, frameworks)?",
    "repo.build": "How is it built and how are its tests run?",
    "repo.api_exposed": "Which APIs does it expose?",
    "repo.api_consumed": "Which APIs or repos does it consume?",
    "repo.data": "Which data does it own?",
    "repo.config": "Which configuration keys does it need?",
    "repo.pitfalls": "Which pitfalls should be known?",
}


#: The template per language other than the source (French is the source: a French Brain is unchanged).
_NOTES: Final[Mapping[str, Mapping[str, tuple[str, str]]]] = {"en": _NOTES_EN}
_PER_REPO_PURPOSE: Final[Mapping[str, str]] = {"en": _PER_REPO_PURPOSE_EN}
_QUESTIONS: Final[Mapping[str, Mapping[str, str]]] = {"en": _QUESTIONS_EN}


def question_text(question: Question, lang: object) -> str:
    """The question's text in ``lang`` (the French text when no translation exists)."""
    return _QUESTIONS.get(brain_lang(lang), {}).get(question.id, question.text)


def localized(note: NoteSpec, lang: object) -> NoteSpec:
    """``note`` with its title, purpose and questions in ``lang``. French: ``note`` itself."""
    code = brain_lang(lang)
    if code == DEFAULT_LANG:
        return note
    questions = tuple(replace(q, text=question_text(q, code)) for q in note.questions)
    if note.path.startswith(f"{PER_REPO_DIR}/"):
        return replace(
            note, purpose=_PER_REPO_PURPOSE[code].format(repo=note.title), questions=questions
        )
    title, purpose = _NOTES[code].get(note.path, (note.title, note.purpose))
    return replace(note, title=title, purpose=purpose, questions=questions)


def localized_all(notes: Iterable[NoteSpec], lang: object) -> tuple[NoteSpec, ...]:
    return tuple(localized(n, lang) for n in notes)
