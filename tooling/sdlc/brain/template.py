"""The expected Brain, version 2 — pure data, no IO.

ONE declaration shared by the two sides that must agree on what a good Brain is:

- the **build** (docs-factory v2) writes exactly these notes, in this shape;
- the **analysis** of a client Brain compares what it finds to these notes and grades each question.

Rad's definition (decision D8): a Brain is right when **its content and its structure do what we expect from a
Brain**. The question lists below are how we check it: a note is not "present" because a file with that name
exists, it is right when it answers its questions.

Writing rules of every note (they matter because an agent only receives the first ~1 800 characters of a note,
``domain/copilot/reference_docs.py``): a summary of at most ``SUMMARY_MAX_LINES`` lines first, the sources of the
claims (path and commit), and the open questions only a human can answer, last.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from typing import Final, Literal

TEMPLATE_VERSION: Final = 2

#: Sections every generated note carries, in this order (titles as written in the notes, in French).
SUMMARY_SECTION: Final = "Résumé"
SOURCES_SECTION: Final = "Sources"
OPEN_QUESTIONS_SECTION: Final = "Questions ouvertes"
SUMMARY_MAX_LINES: Final = 10

#: The categories of the `sdlc.brain` engine.
Category = Literal[
    "produit", "usage", "archi", "repo", "config", "cicd", "recette", "exploit", "observ"
]

#: The generated-document kinds used for agent injection (``docs_factory.DOC_KINDS``). No new kind (decision S12):
#: every v2 note is attached to an existing one.
Kind = Literal[
    "spec", "functional", "technical", "traceability", "glossary", "brain", "repo", "map"
]


@dataclass(frozen=True)
class Question:
    """One thing a note must say. ``id`` is stable (used by the analysis report and the tests)."""

    id: str
    text: str
    required: bool = True


@dataclass(frozen=True)
class NoteSpec:
    """One expected note of the Brain. ``path`` is relative to the Brain root."""

    path: str
    title: str
    category: Category
    kind: Kind
    #: A required note must exist and answer its required questions for the Brain to be right.
    required: bool
    purpose: str
    questions: tuple[Question, ...]

    @property
    def required_questions(self) -> tuple[Question, ...]:
        return tuple(q for q in self.questions if q.required)


def _q(id_: str, text: str, required: bool = True) -> Question:
    return Question(id=id_, text=text, required=required)


#: The project-level notes, in reading order. ``per-repo/<repo>.md`` notes come from ``per_repo_note``.
PROJECT_NOTES: Final[tuple[NoteSpec, ...]] = (
    NoteSpec(
        "README.md",
        "Carte du Brain",
        "usage",
        "brain",
        True,
        "La porte d'entrée : ce qu'est le projet et la table des matières du Brain.",
        (
            _q("readme.what", "Que fait le projet, en deux phrases ?"),
            _q("readme.toc", "Où trouver chaque note du Brain (table des matières) ?"),
        ),
    ),
    NoteSpec(
        "CLAUDE.md",
        "Mode d'emploi du Brain",
        "usage",
        "brain",
        False,
        "Ce qu'est le Brain, sa structure, où ranger quoi.",
        (
            _q("claude.structure", "Quelle est la structure du Brain ?"),
            _q("claude.where", "Où ranger une nouvelle information ?", required=False),
        ),
    ),
    NoteSpec(
        "functional/overview.md",
        "Vue d'ensemble",
        "produit",
        "spec",
        True,
        "Ce que fait le produit, pour qui, et ce qu'il ne fait pas.",
        (
            _q("overview.purpose", "Quel problème le produit résout-il, et pour qui ?"),
            _q("overview.capabilities", "Quelles sont ses grandes capacités ?"),
            _q("overview.scope", "Qu'est-ce qui est hors du produit ?", required=False),
        ),
    ),
    NoteSpec(
        "functional/glossary.md",
        "Glossaire",
        "produit",
        "glossary",
        True,
        "Le vocabulaire métier et technique, défini.",
        (
            _q(
                "glossary.terms",
                "Quels sont les termes métier (entités, statuts) et leur définition ?",
            ),
            _q(
                "glossary.tech",
                "Quels termes techniques propres au projet faut-il connaître ?",
                required=False,
            ),
        ),
    ),
    NoteSpec(
        "functional/actors-and-roles.md",
        "Acteurs et rôles",
        "produit",
        "functional",
        False,
        "Qui utilise le produit et qui a le droit de faire quoi.",
        (
            _q("actors.who", "Quels acteurs utilisent le produit ?"),
            _q("actors.rights", "Quels rôles et permissions existent, et où sont-ils définis ?"),
        ),
    ),
    NoteSpec(
        "functional/business-rules.md",
        "Règles métier",
        "produit",
        "functional",
        False,
        "Les invariants métier que le code impose (validations, cycles de vie), avec leur fichier.",
        (
            _q(
                "rules.invariants",
                "Quelles règles métier le code impose-t-il, et dans quel fichier ?",
            ),
            _q(
                "rules.lifecycle",
                "Quels cycles de vie (statuts, transitions) existent ?",
                required=False,
            ),
        ),
    ),
    NoteSpec(
        "functional/breakdown.md",
        "Découpage fonctionnel",
        "produit",
        "functional",
        False,
        "Épics, features et stories du produit.",
        (_q("breakdown.tree", "Quels épics et features composent le produit ?"),),
    ),
    NoteSpec(
        "technical/architecture.md",
        "Architecture",
        "archi",
        "technical",
        True,
        "Les composants, qui appelle qui, la stack.",
        (
            _q("archi.components", "Quels sont les composants (services, front, workers) ?"),
            _q("archi.calls", "Qui appelle qui, et par quel moyen (HTTP, file, base partagée) ?"),
            _q("archi.stack", "Quelle est la stack technique ?"),
        ),
    ),
    NoteSpec(
        "technical/repos.md",
        "Carte des dépôts",
        "repo",
        "map",
        True,
        "Les dépôts du projet et leur rôle.",
        (_q("repos.roles", "Quels dépôts composent le projet, et quel est le rôle de chacun ?"),),
    ),
    NoteSpec(
        "technical/data-model.md",
        "Modèle de données",
        "archi",
        "technical",
        False,
        "Les entités, les tables, les migrations, qui possède quelle donnée.",
        (
            _q("data.entities", "Quelles entités et tables existent ?"),
            _q("data.owner", "Quel dépôt possède quelle donnée ?"),
            _q("data.migrations", "Comment le schéma évolue-t-il (migrations) ?", required=False),
        ),
    ),
    NoteSpec(
        "technical/integrations.md",
        "Intégrations",
        "archi",
        "technical",
        False,
        "Les systèmes externes : API, files, fournisseur d'identité, mail.",
        (
            _q(
                "integrations.list",
                "Avec quels systèmes externes le projet échange-t-il, et comment ?",
            ),
        ),
    ),
    NoteSpec(
        "technical/conventions.md",
        "Conventions",
        "archi",
        "technical",
        False,
        "Les règles transverses : format d'erreur, niveaux de test, validation.",
        (
            _q("conventions.code", "Quelles conventions de code et d'API sont suivies ?"),
            _q(
                "conventions.tests",
                "Quels niveaux de test existent, et comment les lancer ?",
                required=False,
            ),
        ),
    ),
    NoteSpec(
        "technical/config-management.md",
        "Gestion de la configuration",
        "config",
        "technical",
        False,
        "D'où vient la configuration et comment elle change par environnement.",
        (_q("config.sources", "D'où vient la configuration (fichiers, variables, coffre) ?"),),
    ),
    NoteSpec(
        "technical/local-dev-environment.md",
        "Environnement de développement local",
        "config",
        "technical",
        False,
        "Comment lancer le projet sur un poste.",
        (_q("localdev.run", "Comment lancer le projet en local ?"),),
    ),
    NoteSpec(
        "technical/traceability.md",
        "Traçabilité",
        "archi",
        "traceability",
        False,
        "Exigences, épics et stories reliés.",
        (_q("trace.matrix", "Quelles exigences sont couvertes par quelles stories ?"),),
    ),
    NoteSpec(
        "operations/environments.md",
        "Environnements",
        "exploit",
        "technical",
        True,
        "Les environnements, leurs adresses, ce qui tourne où (jamais de secret).",
        (
            _q("envs.list", "Quels environnements existent (dev, recette, prod…) ?"),
            _q("envs.where", "Où tourne chaque composant, et à quelle adresse ?"),
        ),
    ),
    NoteSpec(
        "operations/ci-cd.md",
        "CI/CD",
        "cicd",
        "technical",
        False,
        "Les pipelines de build et de déploiement.",
        (
            _q(
                "cicd.pipelines",
                "Quels pipelines construisent, testent et déploient, et sur quel déclencheur ?",
            ),
        ),
    ),
    NoteSpec(
        "operations/deployment.md",
        "Déploiement",
        "exploit",
        "technical",
        False,
        "Comment le projet est déployé (Kubernetes, compose, Helm).",
        (_q("deploy.how", "Comment le projet est-il déployé, et comment revenir en arrière ?"),),
    ),
    NoteSpec(
        "operations/observability.md",
        "Observabilité",
        "observ",
        "technical",
        False,
        "Logs, tableaux de bord, alertes.",
        (_q("observ.where", "Où lire les logs, les métriques et les alertes ?"),),
    ),
    NoteSpec(
        "operations/runbook.md",
        "Runbook",
        "exploit",
        "technical",
        False,
        "Incidents connus et leur résolution.",
        (
            _q(
                "runbook.incidents",
                "Quels incidents sont connus, et comment les résoudre ?",
                required=False,
            ),
        ),
    ),
    NoteSpec(
        "operations/testing.md",
        "Recette et tests",
        "recette",
        "technical",
        # Facultative : un Brain client écrit avant elle garde son verdict d'onboarding.
        False,
        "Comment le projet est testé et recetté : les suites de tests, les données de test, où et "
        "comment se fait la recette, ce qui n'est pas couvert.",
        (
            _q(
                "testing.suites",
                "Quelles suites de tests existent (unitaires, intégration, contrat), et comment les lancer ?",
            ),
            _q(
                "testing.e2e",
                "Y a-t-il des tests de bout en bout, avec quel outil, et contre quel environnement ?",
            ),
            _q(
                "testing.data",
                "D'où viennent les données de test (fixtures, jeux de données, comptes de recette) ?",
                required=False,
            ),
            _q(
                "testing.acceptance",
                "Sur quel environnement se fait la recette, et qui la valide ?",
            ),
            _q(
                "testing.gaps",
                "Qu'est-ce que les tests ne couvrent pas, et comment le vérifie-t-on à la main ?",
                required=False,
            ),
        ),
    ),
)

PER_REPO_DIR: Final = "per-repo"

#: The questions of a ``per-repo/<repo>.md`` note.
PER_REPO_QUESTIONS: Final[tuple[Question, ...]] = (
    _q("repo.role", "Quel est le rôle de ce dépôt dans le projet ?"),
    _q("repo.stack", "Quelle est sa stack (langages, frameworks) ?"),
    _q("repo.build", "Comment le construire et lancer ses tests ?"),
    _q("repo.api_exposed", "Quelles API expose-t-il ?", required=False),
    _q("repo.api_consumed", "Quelles API ou quels dépôts consomme-t-il ?", required=False),
    _q("repo.data", "Quelles données possède-t-il ?", required=False),
    _q("repo.config", "Quelles clés de configuration lui faut-il ?", required=False),
    _q("repo.pitfalls", "Quels pièges connaître ?", required=False),
)


def repo_file_name(repo: str) -> str:
    """File name of a repo note — never a ``/`` nor a space in a generated path (same rule as docs_factory)."""
    sane = "".join(c if (c.isalnum() or c in "-_.") else "-" for c in repo.strip().lower())
    return f"{sane.strip('-') or 'depot'}.md"


def per_repo_note(repo: str) -> NoteSpec:
    """The expected note of one repo of the project (required: one per retained repo)."""
    return NoteSpec(
        path=f"{PER_REPO_DIR}/{repo_file_name(repo)}",
        title=repo,
        category="repo",
        kind="repo",
        required=True,
        purpose=f"Ce que le dépôt {repo} fait dans le projet, comment le construire, ce qu'il expose et consomme.",
        questions=PER_REPO_QUESTIONS,
    )


def repo_file_names(repos: Iterable[str]) -> dict[str, str]:
    """``{repo: file name}`` with collisions resolved by a STABLE suffix (``api.md``, ``api-2.md``)
    in declaration order: two repos whose names sanitise alike (``API`` / ``api``) both get a
    note, never one silently dropped. An exact duplicate name keeps one note."""
    out: dict[str, str] = {}
    pris: set[str] = set()
    for repo in repos:
        if not repo.strip() or repo in out:
            continue
        base = repo_file_name(repo).removesuffix(".md")
        nom, n = f"{base}.md", 2
        while nom in pris:
            nom, n = f"{base}-{n}.md", n + 1
        pris.add(nom)
        out[repo] = nom
    return out


def expected_notes(repos: Iterable[str]) -> tuple[NoteSpec, ...]:
    """Every note the Brain of a project with these repos must have: project notes, then one per repo."""
    per_repo = [
        replace(per_repo_note(repo), path=f"{PER_REPO_DIR}/{fichier}")
        for repo, fichier in repo_file_names(repos).items()
    ]
    return PROJECT_NOTES + tuple(per_repo)


def note_by_path(notes: Sequence[NoteSpec], path: str) -> NoteSpec | None:
    return next((n for n in notes if n.path == path), None)


def brain_map_rules() -> tuple[tuple[str, Category], ...]:
    """The category rules of a v2 Brain (``brain-map.yaml``): every expected note gets its category, the
    folders the `sdlc.brain` defaults do not know (``functional/``, ``operations/``) included."""
    rules: list[tuple[str, Category]] = [
        ("functional/**", "produit"),
        (f"{PER_REPO_DIR}/**", "repo"),
    ]
    for note in PROJECT_NOTES:
        if note.path.startswith(("technical/", "operations/")):
            rules.append((note.path, note.category))
    return tuple(rules)


#: The two comment lines of ``brain-map.yaml``, per language (a project file follows the project).
_BRAIN_MAP_HEADER: Final[dict[str, tuple[str, str]]] = {
    "fr": (
        "# Catégories du Brain (sdlc.brain) — gabarit v2.",
        "# Modifiable à la main : la régénération ne réécrit pas une note modifiée par un humain.",
    ),
    "en": (
        "# Brain categories (sdlc.brain) — template v2.",
        "# Editable by hand: regenerating never rewrites a note a person has edited.",
    ),
}


def brain_map_yaml(lang: str = "fr") -> str:
    """`brain-map.yaml` of a v2 Brain. ``brain/`` (Atelier documents, curated MDs) and the build log are excluded.
    ``lang``: the project's language (its two comment lines); anything but ``en`` is French, byte for byte."""
    lines = [*_BRAIN_MAP_HEADER["en" if lang == "en" else "fr"], "rules:"]
    lines += [f"  - {pattern}: {category}" for pattern, category in brain_map_rules()]
    lines += ["exclude:", "  - brain/", "  - _factory.log.md", ""]
    return "\n".join(lines)


#: The note that speaks FIRST for its kind when a reader keeps only a few documents (agent
#: digests, the cockpit's functional/technical panels). Many v2 notes share a kind (S12).
PRIMARY_NOTE_BY_KIND: Final[dict[str, str]] = {
    "spec": "functional/overview.md",
    "functional": "functional/breakdown.md",
    "glossary": "functional/glossary.md",
    "technical": "technical/architecture.md",
    "traceability": "technical/traceability.md",
    "map": "technical/repos.md",
    "brain": "README.md",
}

_NOTE_ORDER: Final[dict[str, int]] = {n.path: i for i, n in enumerate(PROJECT_NOTES)}


def note_priority(path: str) -> int:
    """Reading priority of a generated document (lower first): the primary note of its kind,
    then the template order, then anything else. ``path`` may carry the ``docs-factory/<slug>/``
    prefix."""
    primaires = set(PRIMARY_NOTE_BY_KIND.values())
    for rel, index in _NOTE_ORDER.items():
        if path == rel or path.endswith("/" + rel):
            return 0 if rel in primaires else 1 + index
    if f"/{PER_REPO_DIR}/" in path or path.startswith(f"{PER_REPO_DIR}/"):
        return 1 + len(PROJECT_NOTES)
    return 1000


def strip_userinfo(url: str) -> str:
    """A repo URL without its ``user:secret@`` part — never rendered in a note nor a prompt."""
    scheme, sep, rest = url.partition("://")
    if not sep:
        return url
    host, slash, path = rest.partition("/")
    return f"{scheme}://{host.rsplit('@', 1)[-1]}{slash}{path}"
