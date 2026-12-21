"""Façade `Sdlc` : ce que le MCP `sdlc_*` exposera plus tard aux agents.

Orchestre workspace (.md, vérité) + state-machine (garde-fou) + board (miroir).
Toute la logique ici est déterministe → 100 % testable sans LLM.
"""
from __future__ import annotations

from . import lang
from .board import Board, NullBoard
from .graph import next_actionable
from .status import DONE_STATES, crosses_review, validate_transition
from .workspace import Ticket, Workspace


class Sdlc:
    def __init__(self, workspace: Workspace, board: Board | None = None) -> None:
        self.ws = workspace
        self.board = board or NullBoard()

    # --- création (/scope, /refine) ---
    def create_epic(self, epic: str, title: str, language: str = "fr") -> None:
        self.ws.create_epic(epic, title, language)
        self.board.upsert_epic(epic, title)

    def create_ticket(self, epic: str, story: str, title: str,
                      deps: list[str] | None = None, repos: list[str] | None = None) -> Ticket:
        t = Ticket(id=story, epic=epic, title=title, deps=deps or [], repos=repos or [])
        self.ws.create_story(t)
        self.board.upsert_story(story, epic, title)
        self.board.set_status(story, t.status)
        return t

    # --- lecture (sdlc_get_ticket / list_backlog / next) ---
    def language(self, ref: str) -> dict:
        """The language of an epic, or of the epic of a story: what a tool writing for the project (a tracker
        comment, a journal entry) writes in."""
        if self.ws._find_status(ref) is not None:
            epic = self.ws.load(ref).epic
        elif self.ws.epic_dir(ref).is_dir():
            epic = ref
        else:
            raise KeyError(f"ni story ni épic : {ref}")
        return {"ref": ref, "epic": epic, "lang": self.ws.epic_language(epic)}

    def get_ticket(self, story: str) -> dict:
        t = self.ws.load(story)
        return {
            "id": t.id, "epic": t.epic, "title": t.title, "status": t.status,
            "next": t.next_step, "deps": t.deps, "repos": t.repos,
            "branch": t.branch, "mr": t.mr, "artifacts": t.artifacts,
            # La provenance fait partie de la réhydratation : un agent qui reprend une story doit
            # pouvoir remonter au signalement d'origine sans relire le fichier à la main.
            "source": t.source,
        }

    def list_backlog(self, status: str | None = None) -> list[Ticket]:
        tickets = self.ws.all_tickets()
        return [t for t in tickets if status is None or t.status == status]

    def next(self, epic: str) -> list[str]:
        tickets = [t for t in self.ws.all_tickets() if t.epic == epic]
        deps = {t.id: t.deps for t in tickets}
        statuses = {t.id: t.status for t in tickets}
        return next_actionable(deps, statuses, {s.value for s in DONE_STATES})

    # --- écriture d'état (sdlc_set_status / link_artifact) ---
    def set_status(self, story: str, new: str, force_reason: str | None = None) -> Ticket:
        """Change le statut d'une story.

        `force_reason` rattrape un fait DEJA survenu que rien n'avait enregistre (typiquement un
        deploiement effectue pour une raison d'infra, qui n'a pas notifie la state-machine). Le
        rattrapage est toujours JOURNALISE : un saut d'etape qui ne laisse pas de trace est
        exactement ce qui a produit, le 2026-10-24, un board affirmant `implemented` sur du code
        en production. Les statuts a signature humaine restent inatteignables (cf. `status.py`).
        """
        t = self.ws.load(story)
        old = t.status
        validate_transition(old, new, force_reason)   # garde-fou state-machine
        if crosses_review(old, new):
            # process allégé : pas de revue avant le contrôle du diff (`sdlc check-level`). Un rattrapage
            # qui saute la revue (`implemented -> deployed --force-reason`) passe la même arête : le
            # contrôle reste dû, sinon le motif d'un rattrapage suffirait à l'éviter.
            from .level_check import require_check_before_review
            require_check_before_review(self.ws.root, t.epic, story)
        t.status = new
        self.ws.save(t)
        self.board.set_status(story, new)     # miroir
        if force_reason is not None:
            # Written in the language of the story's epic, like every other document of the project.
            code = self.ws.epic_language(t.epic)
            self.journal(
                story,
                lang.FORCED_CATCH_UP[code].format(old=old, new=new, reason=force_reason.strip()),
                actor=lang.FORCED_CATCH_UP_ACTOR[code],
            )
        return t

    def link_artifact(self, story: str, kind: str, path: str) -> Ticket:
        t = self.ws.load(story)
        t.artifacts[kind] = path
        self.ws.save(t)
        return t

    # --- provenance : quel signalement a produit cette story ---

    def set_source(self, story: str, kind: str, ref: str, url: str | None = None,
                   at: str | None = None) -> Ticket:
        """Attache au ticket le signalement dont il est issu (carte de tracker, ticket externe…)."""
        t = self.ws.load(story)
        t.source = {"kind": kind, "id": ref, "url": url, "ingestedAt": at}
        self.ws.save(t)
        return t

    def find_by_source(self, ref: str) -> list[Ticket]:
        """Stories issues du signalement `ref` (id OU url contenant cet id).

        C'est CE lookup qui répond à « une story existe-t-elle déjà pour cette carte ? ». Sans lui, on
        ré-instruit un signalement déjà traité, et on crée un doublon à chaque passage.
        """
        out = []
        for t in self.ws.all_tickets():
            src = t.source or {}
            if src.get("id") == ref or (src.get("url") or "").find(ref) >= 0:
                out.append(t)
        return out

    # --- rejet routé (gate humaine : review/recette KO → spec_func|spec_tech|implemented) ---
    def journal(self, story: str, entry: str, actor: str = "harry") -> dict:
        """Consigne un EVENEMENT DE RUN dans le journal de la story (newest-first, append-only).

        Sert a ce que la conversation ne soit pas le seul endroit ou vit un fait : un arret de workflow
        (`stopped_at`/`reason`), une reprise, une decision d'orchestration. Sans ca, le signal qui
        declenche la boucle externe -- recette manuelle, `pm add`, correction, relance -- meurt avec la
        session, ce que l'invariant de tracabilite du loop interdit.

        N'ecrase JAMAIS `acceptance.md` (preuve de recette) ni les entrees plus anciennes.
        """
        from datetime import datetime, timezone
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.ws.journal_add(story, f"## {stamp} -- {actor}\n\n{entry.strip()}")
        return {"story": story, "journal": str(self.ws.journal_path(story)), "at": stamp}

    def reject(self, story: str, to: str, note: str, actor: str = "humain",
               now: str | None = None) -> dict:
        """Consigne une décision de rejet dans le journal (append-only) PUIS route le ticket.
        `to` doit être une transition autorisée depuis le statut courant (garde-fou state-machine).
        N'écrase JAMAIS `acceptance.md` (preuve de recette) — la décision vit dans `journal.md`.
        """
        t = self.ws.load(story)
        validate_transition(t.status, to)              # garde-fou : rejet routé autorisé ?
        ts = now or _now_iso()
        frm = t.status
        self.ws.journal_add(
            story, f"## {ts} — REJECT  {frm} → {to}  (par: {actor})\n{note.strip()}")
        t.status = to
        self.ws.save(t)
        self.board.set_status(story, to)               # miroir
        return {"story": story, "from": frm, "to": to, "actor": actor, "note": note,
                "journal": str(self.ws.journal_path(story))}


def _now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
