"""State-machine des statuts d'une story SDLC.

Pipeline linéaire + arêtes de fix-loop (retour à IMPLEMENTED) + skip spec-func.
Toute transition invalide lève `InvalidTransition` — c'est le garde-fou testable
qui empêche un agent d'avancer un ticket dans le désordre.
"""
from __future__ import annotations

from enum import Enum


class Status(str, Enum):
    DRAFT = "draft"            # créé par /refine
    SPEC_FUNC = "spec_func"    # /spec-func (skippable)
    SPEC_FUNC_VALIDATED = "spec_func_validated"  # gate FONCTIONNELLE : PRD + spec-func validés (épic ou story)
    SPEC_TECH = "spec_tech"    # /spec-tech
    SPEC_VALIDATED = "spec_validated"  # gate: specs validées par harry-archi (+ escalade humaine) AVANT implem
    # Feature gate: the whole epic reviewed and signed by the PO and the tech lead, before the factory handoff.
    FEATURE_VALIDATED = "feature_validated"
    IMPLEMENTED = "implemented"  # /implement
    REVIEWED = "reviewed"      # agent reviewer (MR approuvée)
    DEPLOYED = "deployed"      # agent deployer
    RECETTE_OK = "recette_ok"  # recette validée
    ACCEPTED = "accepted"      # démo acceptée par l'humain
    DONE = "done"


PIPELINE: list[Status] = [
    Status.DRAFT, Status.SPEC_FUNC, Status.SPEC_FUNC_VALIDATED, Status.SPEC_TECH,
    Status.SPEC_VALIDATED, Status.FEATURE_VALIDATED, Status.IMPLEMENTED,
    Status.REVIEWED, Status.DEPLOYED, Status.RECETTE_OK, Status.ACCEPTED, Status.DONE,
]


def _build_allowed() -> dict[Status, set[Status]]:
    allowed: dict[Status, set[Status]] = {}
    for i, s in enumerate(PIPELINE[:-1]):
        allowed[s] = {PIPELINE[i + 1]}
    allowed[Status.DONE] = set()
    # spec-func skippable (process allégé) : DRAFT peut aller direct en SPEC_TECH
    allowed[Status.DRAFT].add(Status.SPEC_TECH)
    # gate FONCTIONNELLE skippable : SPEC_FUNC -> SPEC_TECH direct. Elle vaut surtout au niveau ÉPIC
    # (valider le PRD + tous les spec-func d'un coup, AVANT d'écrire le technique par-dessus) ; sur une
    # story isolée elle est souvent du cérémonial. Comme la gate technique, la version « dure » est portée
    # par l'ORCHESTRATION (`validate-func`), la state-machine tolère le saut.
    allowed[Status.SPEC_FUNC].add(Status.SPEC_TECH)
    # gate spec_validated SKIPPABLE (backward-compat + process allégé) : SPEC_TECH -> IMPLEMENTED direct.
    # La gate "dure" (review harry-archi + escalade) est portée par l'ORCHESTRATION (`validate-spec` passe par
    # SPEC_VALIDATED) ; la state-machine tolère le skip pour ne pas casser les flux existants.
    allowed[Status.SPEC_TECH].add(Status.IMPLEMENTED)
    # Feature gate skippable as well (backward compatibility): SPEC_VALIDATED -> IMPLEMENTED stays allowed.
    # The hard version is `validate-feature` (two human-signed verdicts, PO and tech lead).
    allowed[Status.SPEC_VALIDATED].add(Status.IMPLEMENTED)
    # Routed return after a gate: a validated spec or feature can go back to the design or the functional spec
    # (`sdlc reject --to spec_tech|spec_func`), e.g. after a `returned` verdict of the feature gate.
    for s in (Status.SPEC_VALIDATED, Status.FEATURE_VALIDATED):
        allowed[s].update({Status.SPEC_TECH, Status.SPEC_FUNC})
    # Feature en process ALLÉGÉ (niveau noté dans `decisions.md`) : les deux gates de story sont sautées, la gate feature
    # (un verdict, signé par le créateur de la feature) prend les stories directement en SPEC_TECH.
    allowed[Status.SPEC_TECH].add(Status.FEATURE_VALIDATED)
    # Niveau de process relevé par le contrôle du diff (`sdlc check-level`) : une story d'une feature en process
    # allégé dont le code touche plus qu'annoncé repart en conception, pour que ses gates sautées reviennent.
    allowed[Status.IMPLEMENTED].add(Status.SPEC_TECH)
    # rejet routé : une review/recette KO peut repartir vers le dev (implemented), la conception
    # (spec_tech, ré-analyse) ou le fonctionnel (spec_func) — c'est la gate humaine qui choisit.
    for s in (Status.REVIEWED, Status.DEPLOYED, Status.RECETTE_OK):
        allowed[s].update({Status.IMPLEMENTED, Status.SPEC_TECH, Status.SPEC_FUNC})
    return allowed


ALLOWED: dict[Status, set[Status]] = _build_allowed()

DONE_STATES: frozenset[Status] = frozenset({Status.ACCEPTED, Status.DONE})


class InvalidTransition(Exception):
    pass


def validate_transition(old: str | Status, new: str | Status) -> Status:
    old_s, new_s = Status(old), Status(new)
    if new_s not in ALLOWED.get(old_s, set()):
        raise InvalidTransition(f"{old_s.value} -> {new_s.value} interdit")
    return new_s
