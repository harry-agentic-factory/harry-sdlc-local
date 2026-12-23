"""The gap between what a lot said and what it became.

A reading, and nothing else: this module never writes. That is what makes it replayable as often as one
likes, including while the factory is still working on the lot. It is not a gate, not a verdict, not an
opinion -- a reading.

Everything is derived from the signatures the gates left on the lot; nothing is guessed. Four gaps:

* **spec** -- the blob frozen at the signature against the blob of today. An equality, not a heuristic.
* **journey** -- the member's status against the destination of the gate that was signed. The threshold is
  a FLOOR: a member further along is not a drift, which is why the key is named `expected_at_least`.
* **perimeter** -- the stories of the epic that no lot holds, which is what the next refining has to place.
* **validity** -- members superseded since the signature.

Every reading renders its denominators and names what it could not measure. A reading that renders "no
gap" without having shown a denominator that is not zero is a defect, not a success.
"""
from __future__ import annotations

from pathlib import Path

from . import maquette
from .gates import GATES, _MAQUETTE_DOCS, _index, blob_ref
from .lots import LotRefused, LotStore

# Why a member could not be measured. The three are distinguishable only because the signature holds one
# blob per document: with the blobs joined into one string, `doc_added` looked exactly like a spec drift.
STORY_GONE = "story_gone"   # the story is no longer in the backlog
DOC_GONE = "doc_gone"       # the signature holds a blob, the file is gone
DOC_ADDED = "doc_added"     # the signature holds `None`, the file exists today


def _documents_of(gate: str) -> tuple[str, ...]:
    return _MAQUETTE_DOCS.get(gate, maquette.DOCS)


def _measure_member(story_dir: Path, story: str, signed_docs: dict) -> tuple[list, list]:
    """Return (drifts, problems) for one member. A member with any problem leaves the denominator."""
    drifts, problems = [], []
    for name, signed in signed_docs.items():
        path = story_dir / name
        if signed is None:
            if path.is_file():
                problems.append({"story": story, "document": name, "reason": DOC_ADDED})
            continue
        if not path.is_file():
            problems.append({"story": story, "document": name, "reason": DOC_GONE})
            continue
        current = blob_ref(path)
        if current != signed:
            drifts.append({"story": story, "document": name, "signed": signed, "current": current})
    return drifts, problems


def measure(root: str | Path, epic: str, lot_id: str, tickets: list) -> dict:
    """The reading. Raises `LotRefused` rather than rendering an empty one; writes nothing."""
    root = Path(root)
    store = LotStore(root, epic)
    lot = store.get(lot_id)                      # raises `unknown_lot`, which a caller surfaces as is
    if not lot.signatures:
        raise LotRefused(f"lot '{lot_id}' carries no signature: a gap has no referent to measure against",
                         "lot_not_signed",
                         "pass a gate on it first -- `lot show` says which ones it has")

    by_id = {t.id: t for t in tickets}
    epic_tickets = [t for t in tickets if t.epic == epic]
    held = {sid for other in store.load() for sid in other.stories}

    gates_out = []
    for sig in lot.signatures:                   # signature order, never aggregated
        dest = GATES[sig.gate].dest              # the threshold is read off the gate, never written down
        spec_drift, journey_drift, superseded, unmeasurable = [], [], [], []
        measured = 0
        for story, signed_docs in sig.members.items():
            ticket = by_id.get(story)
            if ticket is None:
                unmeasurable.append({"story": story, "document": None, "reason": STORY_GONE})
                continue
            drifts, problems = _measure_member(root / epic / "stories" / story, story, signed_docs)
            spec_drift.extend(drifts)
            unmeasurable.extend(problems)
            if not problems:
                measured += 1
            if _index(ticket.status) < _index(dest):
                journey_drift.append({"story": story, "status": ticket.status,
                                      "expected_at_least": dest})
            if ticket.supersededBy:
                superseded.append({"story": story, "by": ticket.supersededBy})
        gates_out.append({
            "gate": sig.gate, "date": sig.date, "signed_by": sig.signed_by,
            "members_declared": len(sig.members), "members_measured": measured,
            "documents": list(_documents_of(sig.gate)),
            "spec_drift": spec_drift, "journey_drift": journey_drift,
            "superseded": superseded, "unmeasurable": unmeasurable,
        })

    return {
        "epic": epic, "lot": lot.id,
        "epic_stories": len(epic_tickets),
        # What the next refining has to place. A superseded story is dead, not waiting: listing it here
        # would send the refining after stories that no longer exist.
        "unlotted": sorted(t.id for t in epic_tickets if t.id not in held and not t.supersededBy),
        "gates": gates_out,
    }
