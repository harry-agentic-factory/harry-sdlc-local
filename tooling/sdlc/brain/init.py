"""`init`: write the skeleton of a v2 brain in a new folder.

Every note of the template (`template.expected_notes`) with its `category`, its title, the three sections
every note carries and one section per template question, filled with placeholders that the score reads as
unanswered. Plus the files of the method: `_questions.md` (reference questions), `_sources.md` (sources
registry), `brain-map.yaml`, `00_inbox/` (drafts waiting for a human). The output folder must be empty or
absent; nothing else is touched, no git command is run (the person commits the skeleton).
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable

from .gitio import BrainError
from .template import (OPEN_QUESTIONS_SECTION, SOURCES_SECTION, SUMMARY_SECTION, NoteSpec,
                       brain_map_yaml, expected_notes)

TODO = "À compléter"
INBOX = "00_inbox"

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


def note_skeleton(spec: NoteSpec) -> str:
    lines = ["---", f"category: {spec.category}", "---", f"# {spec.title}", "",
             f"## {SUMMARY_SECTION}", f"{TODO} : {spec.purpose}", ""]
    for q in spec.questions:
        lines += [f"## {q.text}", f"{TODO}." + ("" if q.required else " (facultatif)"), ""]
    lines += [f"## {SOURCES_SECTION}", f"{TODO} : un fichier (`<dépôt>/<chemin>`) ou une source du registre par affirmation ; le commit lu, une fois par dépôt.", "",
              f"## {OPEN_QUESTIONS_SECTION}", f"- {TODO}.", ""]
    return "\n".join(lines)


def _check_out(out: Path) -> None:
    if out.exists():
        if not out.is_dir():
            raise BrainError("out_not_empty", f"output path exists and is not a folder: {out}")
        with os.scandir(out) as it:
            if next(it, None) is not None:
                raise BrainError("out_not_empty", f"output folder is not empty: {out}")


def init(out: str | Path, repos: Iterable[str] = ()) -> dict:
    """Write the skeleton under `out` (created; must be empty). Returns {out, notes, files}."""
    root = Path(out).expanduser()
    _check_out(root)
    files: dict[str, str] = {}
    for spec in expected_notes([r.strip() for r in repos if r.strip()]):
        files[spec.path] = CLAUDE_MD if spec.path == "CLAUDE.md" else note_skeleton(spec)
    files["_questions.md"] = QUESTIONS_MD.replace("{TODO}", TODO)
    files["_sources.md"] = SOURCES_MD
    files["brain-map.yaml"] = brain_map_yaml().replace("exclude:\n", f"exclude:\n  - {INBOX}/\n  - _reports/\n", 1)
    files[f"{INBOX}/README.md"] = INBOX_README
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    notes = sorted(p for p in files if p.endswith(".md") and not p.startswith(f"{INBOX}/"))
    return {"out": str(root), "notes": len(notes), "files": sorted(files)}
