"""`init`: write the skeleton of a v2 brain in a new folder.

Every note of the template (`template.expected_notes`) with its `category`, its title, the three sections
every note carries and one section per template question, filled with placeholders that the score reads as
unanswered. Plus the files of the method: `_questions.md` (reference questions), `_sources.md` (sources
registry), `brain-map.yaml`, `00_inbox/` (drafts waiting for a human). The output folder must be empty or
absent; nothing else is touched, no git command is run (the person commits the skeleton).

`lang` is the project's language (`fr` by default): titles, purposes, questions, fixed sections, placeholders
and the method files are written in it (`brain_lang`, the platform's tables). The paths, the folders and the
category codes are the same in every language.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable

from .brain_lang import brain_lang, localized, section_name
from .gitio import BrainError
from .template import NoteSpec, brain_map_yaml, expected_notes

TODO = "À compléter"
INBOX = "00_inbox"

#: What `init` writes itself, per language: the placeholder, the optional mark, the Sources placeholder.
_TODO = {"fr": TODO, "en": "To be completed"}
_OPTIONAL = {"fr": " (facultatif)", "en": " (optional)"}
_SOURCES_TODO = {
    "fr": "un fichier (`<dépôt>/<chemin>`) ou une source du registre par affirmation ; le commit lu, une fois par dépôt.",
    "en": "one file (`<repo>/<path>`) or one source of the registry per claim; the commit read, once per repo.",
}

CLAUDE_MD = """---
category: usage
---
# Mode d'emploi du Brain

## Résumé
Ce dépôt est le Brain du projet : la connaissance durable et sourcée que les agents et l'équipe lisent
avant de coder. Une note par sujet, un résumé de dix lignes au plus en tête, chaque affirmation sourcée.

## Quelle est la structure du Brain ?
- `README.md` : la carte du Brain, à lire en premier.
- `functional/` : le produit (vue d'ensemble, glossaire, acteurs, règles métier, découpage).
- `technical/` : l'architecture, les données, les intégrations, les conventions, les dépôts, la configuration.
- `operations/` : les environnements, le déploiement, la CI/CD, l'observabilité, les tests, l'exploitation.
- `per-repo/` : une note par dépôt de code.
- `_questions.md` : les questions auxquelles le Brain doit savoir répondre ; `_sources.md` : le registre des sources.
- `00_inbox/` : les propositions de notes en attente de relecture (exclues du Brain).
- `_reports/` : les rapports d'évaluation (`/brain:eval`), exclus du Brain.

## Où ranger une nouvelle information ?
Une source (document, ticket, compte rendu) entre par `/brain:ingest` ; ce qu'une session a appris, par une
proposition dans `00_inbox/` (`/brain:note`), que `/brain:update` intègre ou refuse avec la personne. Une information qui contredit une note n'écrase rien : elle va en `Questions ouvertes`
avec ses deux sources, et une personne tranche.

## Sources
- Gabarit v2 du Brain (`sdlc brain init`).

## Questions ouvertes
- Qui relit les propositions de `00_inbox/`, et à quel rythme ?
"""

QUESTIONS_MD = """---
category: usage
---
# Questions de référence

Les questions auxquelles le Brain doit savoir répondre, propres au projet. Elles décident de ce qu'on
documente en premier et servent de test : une question sans réponse sourcée est un trou du Brain.
`/brain:questions` les propose après une première lecture et les fait valider par lots. La réponse attendue,
écrite ou validée par la personne qui sait, permet de juger la justesse (`/brain:eval`).

| # | Question | Pourquoi | Réponse attendue | Validée par | Qui sait | Note qui répond | Priorité | Statut |
|---|---|---|---|---|---|---|---|---|
| Q1 | {TODO} | | {TODO} (écrite ou validée par la personne qui sait) | | | | V0 | proposée |
"""

SOURCES_MD = """---
category: usage
---
# Registre des sources

Chaque affirmation d'une note cite une source de ce registre (`[src: id]`) ou un fichier de code
(`<dépôt>/<chemin>`, le commit lu une fois par dépôt dans `## Sources`). Les sources restent à leur place : le Brain en distille les faits.

| id | Type | Titre | Lien | Date | Statut |
|---|---|---|---|---|---|
| | code / doc / ticket / entretien | | | | a-traiter |
"""

INBOX_README = """# Boîte de dépôt

Propositions de notes en attente de relecture (`/brain:note`). Ce dossier est exclu du Brain : une
proposition n'est lue par les agents qu'une fois intégrée à une note par une personne.
"""

CLAUDE_MD_EN = """---
category: usage
---
# How to use the Brain

## Summary
This repo is the project's Brain: the lasting, sourced knowledge that agents and the team read before
coding. One note per subject, a summary of at most ten lines at the top, every claim sourced.

## What is the structure of the Brain?
- `README.md`: the map of the Brain, to read first.
- `functional/`: the product (overview, glossary, actors, business rules, breakdown).
- `technical/`: the architecture, the data, the integrations, the conventions, the repos, the configuration.
- `operations/`: the environments, the deployment, the CI/CD, the observability, the tests, the operations.
- `per-repo/`: one note per code repo.
- `_questions.md`: the questions the Brain must be able to answer; `_sources.md`: the sources registry.
- `00_inbox/`: the note proposals waiting for review (excluded from the Brain).
- `_reports/`: the evaluation reports (`/brain:eval`), excluded from the Brain.

## Where does a new piece of information go?
A source (document, ticket, meeting notes) comes in through `/brain:ingest`; what a session learned, through a
proposal in `00_inbox/` (`/brain:note`), which `/brain:update` merges or refuses with the person. A piece of
information that contradicts a note overwrites nothing: it goes to `Open questions` with its two sources, and
a person decides.

## Sources
- Brain template v2 (`sdlc brain init`).

## Open questions
- Who reviews the proposals in `00_inbox/`, and how often?
"""

QUESTIONS_MD_EN = """---
category: usage
---
# Reference questions

The questions the Brain must be able to answer, specific to the project. They decide what gets documented
first and they are the test: a question without a sourced answer is a gap in the Brain. `/brain:questions`
proposes them after a first read and has them validated in batches. The expected answer, written or validated
by the person who knows, is what correctness is judged against (`/brain:eval`).

| # | Question | Why | Expected answer | Validated by | Who knows | Note that answers | Priority | Status |
|---|---|---|---|---|---|---|---|---|
| Q1 | {TODO} | | {TODO} (written or validated by the person who knows) | | | | V0 | proposed |
"""

SOURCES_MD_EN = """---
category: usage
---
# Sources registry

Every claim of a note cites a source of this registry (`[src: id]`) or a code file (`<repo>/<path>`, the
commit read noted once per repo in `## Sources`). The sources stay where they are: the Brain distils their facts.

| id | Type | Title | Link | Date | Status |
|---|---|---|---|---|---|
| | code / doc / ticket / interview | | | | to-process |
"""

INBOX_README_EN = """# Inbox

Note proposals waiting for review (`/brain:note`). This folder is excluded from the Brain: agents only read a
proposal once a person has merged it into a note.
"""

_FILES = {
    "fr": (CLAUDE_MD, QUESTIONS_MD, SOURCES_MD, INBOX_README),
    "en": (CLAUDE_MD_EN, QUESTIONS_MD_EN, SOURCES_MD_EN, INBOX_README_EN),
}


def note_skeleton(spec: NoteSpec, lang: str = "fr") -> str:
    """One note, empty, in ``lang`` (``spec`` already localized by the caller, or French)."""
    code = brain_lang(lang)
    todo, sep = _TODO[code], (" : " if code == "fr" else ": ")
    lines = ["---", f"category: {spec.category}", "---", f"# {spec.title}", "",
             f"## {section_name('summary', code)}", f"{todo}{sep}{spec.purpose}", ""]
    for q in spec.questions:
        lines += [f"## {q.text}", f"{todo}." + ("" if q.required else _OPTIONAL[code]), ""]
    lines += [f"## {section_name('sources', code)}", f"{todo}{sep}{_SOURCES_TODO[code]}", "",
              f"## {section_name('open_questions', code)}", f"- {todo}.", ""]
    return "\n".join(lines)


def _check_out(out: Path) -> None:
    if out.exists():
        if not out.is_dir():
            raise BrainError("out_not_empty", f"output path exists and is not a folder: {out}")
        with os.scandir(out) as it:
            if next(it, None) is not None:
                raise BrainError("out_not_empty", f"output folder is not empty: {out}")


def init(out: str | Path, repos: Iterable[str] = (), lang: str = "fr") -> dict:
    """Write the skeleton under `out` (created; must be empty), in the project's language `lang`.
    Returns {out, lang, notes, files}."""
    root = Path(out).expanduser()
    _check_out(root)
    code = brain_lang(lang)
    claude_md, questions_md, sources_md, inbox_readme = _FILES[code]
    files: dict[str, str] = {}
    for spec in expected_notes([r.strip() for r in repos if r.strip()]):
        files[spec.path] = claude_md if spec.path == "CLAUDE.md" else note_skeleton(localized(spec, code), code)
    files["_questions.md"] = questions_md.replace("{TODO}", _TODO[code])
    files["_sources.md"] = sources_md
    files["brain-map.yaml"] = brain_map_yaml(code).replace("exclude:\n", f"exclude:\n  - {INBOX}/\n  - _reports/\n", 1)
    files[f"{INBOX}/README.md"] = inbox_readme
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    notes = sorted(p for p in files if p.endswith(".md") and not p.startswith(f"{INBOX}/"))
    return {"out": str(root), "lang": code, "notes": len(notes), "files": sorted(files)}
