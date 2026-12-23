"""The languages of the deliverables (AISDLC-I18N-11).

A deliverable is written in the language of its project (`fr` by default) and keeps it: nothing is re-rendered when
the project language changes. Every reader of the engine accepts the names of EVERY language, so a document stays
readable whatever language it was written in. French names are never removed: signed and committed documents
must stay readable forever.

Codes are not language: front matter values (`gate`, `outcome`, `status`, `role`), finding ids (`B1`, `M2`…) and
the size codes (`triviale`, `standard`, `risquée`) are written the same way in every language.

The platform keeps its own copy of the section names (`doc_format.py`); a sync test there reads this module.
"""
from __future__ import annotations

LANGS = ("fr", "en")
DEFAULT_LANG = "fr"


def normalize_lang(value: str | None) -> str:
    """`fr`, `en`, `en-GB`, `EN` … -> a known language; anything else -> the default (never an exception)."""
    base = (value or "").strip().lower().replace("_", "-").split("-", 1)[0]
    return base if base in LANGS else DEFAULT_LANG


# Fixed sections of the deliverables, in order, per language (persona rule « Format des livrables » and the
# templates of /scope, /refine, /spec-func, /spec-tech). Same order and same count in every language: index i
# of one language names the same section as index i of another.
SECTIONS: dict[str, dict[str, tuple[str, ...]]] = {
    "fr": {
        "prd.md": ("Contexte", "Besoin", "Périmètre", "Hors périmètre", "Critères de succès", "Sources"),
        "refine.md": ("Stories", "Ordre suggéré", "Protocole de branches", "Sources"),
        "spec-func.md": ("Comportement", "Critères d'acceptation", "Tests obligatoires au build", "Sources"),
        "spec-tech.md": ("Invariants", "Plan par repo", "Tests", "Sources"),
    },
    "en": {
        "prd.md": ("Context", "Need", "Scope", "Out of scope", "Success criteria", "Sources"),
        "refine.md": ("Stories", "Suggested order", "Branch protocol", "Sources"),
        "spec-func.md": ("Behaviour", "Acceptance criteria", "Tests required at build", "Sources"),
        "spec-tech.md": ("Invariants", "Plan per repo", "Tests", "Sources"),
    },
}

# The section a spec carries only when its story has a maquette.
MAQUETTE_SECTION: dict[str, str] = {"fr": "Fidélité à la maquette", "en": "Mockup fidelity"}
# Inside it: the sub-section of the declared deviations, and the line that names the maquette file.
MAQUETTE_DEVIATIONS: dict[str, str] = {"fr": "Écarts déclarés", "en": "Declared deviations"}
MAQUETTE_PATH_LABEL: dict[str, str] = {"fr": "Maquette", "en": "Mockup"}

# Sections a deliverable carries ONLY under a condition, with the index they take among the required ones.
CONDITIONAL_SECTIONS: dict[str, dict[str, tuple[tuple[str, int], ...]]] = {
    lang: {"spec-func.md": ((MAQUETTE_SECTION[lang], 1),), "spec-tech.md": ((MAQUETTE_SECTION[lang], 1),)}
    for lang in LANGS
}

# The other fixed formats (written by agents, read by people and in part by the engine), per language. Listed
# here so the persona table and the readers have one source.
OTHER_FORMATS: dict[str, dict[str, tuple[str, ...]]] = {
    "fr": {
        "review": ("Synthèse", "Constats", "Sources"),
        "verdict": ("Décisions", "Ajouts humains", "Discussions", "Signatures précédentes"),
        "decisions.md": ("Décisions",),
        "implement.md": ("Recap", "Commits", "Fichiers par repo", "Build et tests", "Décisions d'implémentation"),
        "review.md": ("Recap", "Invariants", "Pièges prod-only", "Notes"),
        "deploy.md": ("Recap", "Détail", "Retour arrière"),
        "acceptance.md": ("Recap", "Environnement et méthode", "Verdict par AC", "Repro"),
        "demo.md": ("Recap", "Déroulé", "Critères montrés"),
    },
    "en": {
        "review": ("Summary", "Findings", "Sources"),
        "verdict": ("Decisions", "Human additions", "Discussions", "Previous signatures"),
        "decisions.md": ("Decisions",),
        "implement.md": ("Recap", "Commits", "Files per repo", "Build and tests", "Implementation decisions"),
        "review.md": ("Recap", "Invariants", "Prod-only pitfalls", "Notes"),
        "deploy.md": ("Recap", "Detail", "Rollback"),
        "acceptance.md": ("Recap", "Environment and method", "Verdict per AC", "Repro"),
        "demo.md": ("Recap", "Walkthrough", "Criteria shown"),
    },
}

# The heading of a targeted re-review (`## Revue ciblée v2 — 2026-12-09`), the one heading that keeps a suffix.
TARGETED_REVIEW: dict[str, str] = {"fr": "Revue ciblée", "en": "Targeted review"}
# The section where a review of a spec states what playing each acceptance criterion returned. Its four
# states (`rouge`, `vert`, `vert attendu`, `non jouable`) are a contract and are never translated.
PLAYED_CRITERIA: dict[str, str] = {"fr": "Must-validate joués", "en": "Must-validate played"}
# The row of the decision log that records the process level of a feature (`| D1 | Niveau de process | allégé | … |`).
# Its values (`allégé`, `standard`, `renforcé`) are a contract and are never translated.
LEVEL_DECISION: dict[str, str] = {"fr": "Niveau de process", "en": "Process level"}
# The former name of that row (`| D3 | Taille de la feature | triviale | … |`), still read.
SIZE_DECISION: dict[str, str] = {"fr": "Taille de la feature", "en": "Feature size"}
# The `Source` cell of a level raised by `sdlc check-level`, and the English names of what raised it (by reason; the
# French names are `level_check.LABELS` / `SENSITIVE_TOKENS`, a label set in the project's config is kept as written).
LEVEL_RAISED_SOURCE: dict[str, str] = {
    "fr": "relevé par le contrôle du diff ({story}) : {reasons}",
    "en": "raised by the diff check ({story}): {reasons}",
}
LEVEL_TRIGGERS_EN: dict[str, str] = {
    "auth": "authentication or permissions",
    "money": "money",
    "personal_data": "personal data",
    "migration": "database migration",
    "repos": "several repositories",
    "dependencies": "dependencies",
    "infra": "CI or infrastructure",
    "size": "beyond a small change",
    "project": "sensitive path of the project",
}
# Columns of the decision log.
DECISION_LOG_COLUMNS: dict[str, tuple[str, ...]] = {
    "fr": ("#", "Décision", "Choix", "Source"),
    "en": ("#", "Decision", "Choice", "Source"),
}


# The journal entry of a forced catch-up (`set-status --force-reason`): its author, then its text.
FORCED_CATCH_UP_ACTOR: dict[str, str] = {"fr": "harry (rattrapage)", "en": "harry (catch-up)"}
FORCED_CATCH_UP: dict[str, str] = {
    "fr": ("Statut rattrape de `{old}` a `{new}` sans passer par les etapes intermediaires.\n\n"
           "Motif : {reason}\n\n"
           "Ce rattrapage enregistre un fait deja survenu ; il ne vaut ni revue ni recette ni accept. Les etapes"
           " sautees restent a jouer si elles portent une preuve (une revue manquante reste manquante)."),
    "en": ("Status caught up from `{old}` to `{new}` without going through the steps in between.\n\n"
           "Reason: {reason}\n\n"
           "This catch-up records something that already happened; it is not a review, an acceptance test nor an"
           " accept. The skipped steps still have to be done when they carry evidence (a missing review stays"
           " missing)."),
}


def all_names(table: dict[str, str]) -> tuple[str, ...]:
    """Every language's name of one thing, the default language first."""
    return tuple(dict.fromkeys(table[lang] for lang in LANGS))


def deliverable_sections(name: str, lang: str = DEFAULT_LANG) -> tuple[str, ...]:
    return SECTIONS[normalize_lang(lang)][name]


def section_names(name: str, index: int) -> tuple[str, ...]:
    """The names, in every language, of the `index`-th required section of a deliverable."""
    return tuple(dict.fromkeys(SECTIONS[lang][name][index] for lang in LANGS))
