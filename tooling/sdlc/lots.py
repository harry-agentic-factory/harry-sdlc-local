"""The lot: a name and a list of stories, declared at the epic level.

Layout: ``<root>/<EPIC>/lots.json``, next to ``prd.md``. **No file means no lot**, which is exactly the
behaviour that predates lots — so nothing has to be migrated.

A lot carries no status. What advances is its member stories; what the lot carries is a **signature per
gate it has passed**. The first signature closes the membership list: a signature given on a set that can
still change has no referent. Another perimeter means another lot.
"""
from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass, field
from pathlib import Path


class LotRefused(ValueError):
    """The verb cannot be applied; nothing was written. `code` is stable, the message is for humans."""

    def __init__(self, message: str, code: str, diagnostic: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.diagnostic = diagnostic


@dataclass
class Signature:
    """One gate, passed once, on a known set.

    `members` maps a story to ``{document: blob | None}`` -- one blob per document the gate validates, and
    ``None`` for one that did not exist. Not a joined string: an absent document has to stay nameable, or
    the gap measurement cannot tell a drift from a document that appeared later.
    """

    gate: str
    date: str
    signed_by: str
    members: dict[str, dict[str, str | None]] = field(default_factory=dict)


@dataclass
class Lot:
    id: str
    stories: list[str] = field(default_factory=list)
    signatures: list[Signature] = field(default_factory=list)

    @property
    def frozen(self) -> bool:
        """A lot is frozen as soon as it carries a signature — there is no flag to keep in sync."""
        return bool(self.signatures)

    def signed_for(self, gate: str) -> Signature | None:
        return next((s for s in self.signatures if s.gate == gate), None)


def _known_fields(cls, data: dict) -> dict:
    """Keep what the dataclass declares, drop the rest. Writing derives from the same source, so a field
    added to the dataclass round-trips with no change to the write path (the trap `Workspace._save` falls
    into: a literal whitelist that silently drifts from what `load` reads)."""
    known = {f.name for f in dataclasses.fields(cls)}
    return {k: v for k, v in data.items() if k in known}


class LotStore:
    """`<root>/<epic>/lots.json`. Reading never creates the file."""

    def __init__(self, root: str | Path, epic: str) -> None:
        self.root = Path(root)
        self.epic = epic

    @property
    def path(self) -> Path:
        return self.root / self.epic / "lots.json"

    def load(self) -> list[Lot]:
        if not self.path.exists():
            return []
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        out: list[Lot] = []
        for item in raw.get("lots", []):
            kw = _known_fields(Lot, item)
            kw["signatures"] = [Signature(**_known_fields(Signature, s)) for s in kw.get("signatures", [])]
            out.append(Lot(**kw))
        return out

    def save(self, lots: list[Lot]) -> Path:
        payload = {"lots": [dataclasses.asdict(lot) for lot in lots]}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return self.path

    def get(self, lot_id: str) -> Lot:
        lots = self.load()
        lot = next((l for l in lots if l.id == lot_id), None)
        if lot is None:
            raise LotRefused(f"lot '{lot_id}' not declared in {self.epic}", "unknown_lot",
                             f"declared here: {', '.join(l.id for l in lots) or 'none'}")
        return lot

    def create(self, lot_id: str, stories: list[str], tickets: list) -> Lot:
        """Declare a lot, or replace the membership of one that is not signed yet."""
        if not stories:
            raise LotRefused(f"lot '{lot_id}': no story given", "empty_lot")
        seen: set[str] = set()
        for sid in stories:
            if sid in seen:
                raise LotRefused(f"lot '{lot_id}': '{sid}' listed twice", "duplicate_story")
            seen.add(sid)

        by_id = {t.id: t for t in tickets}
        for sid in stories:
            t = by_id.get(sid)
            if t is None:
                raise LotRefused(f"lot '{lot_id}': unknown story '{sid}'", "unknown_story")
            if t.epic != self.epic:
                raise LotRefused(f"lot '{lot_id}': '{sid}' belongs to {t.epic}, not {self.epic}",
                                 "foreign_story")
            if t.supersededBy:
                raise LotRefused(f"lot '{lot_id}': '{sid}' is superseded by {t.supersededBy}",
                                 "superseded_story")

        lots = self.load()
        existing = next((l for l in lots if l.id == lot_id), None)
        if existing is not None and existing.frozen:
            raise LotRefused(f"lot '{lot_id}' is signed and no longer changes — declare the next lot",
                             "lot_frozen", _signed_summary(existing))
        held = {sid: l.id for l in lots if l.id != lot_id for sid in l.stories if not l.frozen}
        for sid in stories:
            if sid in held:
                raise LotRefused(f"lot '{lot_id}': '{sid}' is already in {held[sid]}, which is open",
                                 "duplicate_story")

        lot = Lot(id=lot_id, stories=list(stories))
        lots = [l for l in lots if l.id != lot_id] + [lot]
        self.save(sorted(lots, key=lambda l: l.id))
        return lot

    def sign(self, lot_id: str, gate: str, signed_by: str,
             members: dict[str, dict[str, str | None]], date: str) -> Lot:
        """Append one signature. Earlier signatures are never rewritten."""
        lots = self.load()
        lot = next((l for l in lots if l.id == lot_id), None)
        if lot is None:
            raise LotRefused(f"lot '{lot_id}' not declared in {self.epic}", "unknown_lot")
        if lot.signed_for(gate) is not None:
            raise LotRefused(f"lot '{lot_id}' already passed the {gate} gate", "lot_frozen",
                             _signed_summary(lot))
        lot.signatures.append(Signature(gate=gate, date=date, signed_by=signed_by, members=dict(members)))
        self.save(lots)
        return lot


def _signed_summary(lot: Lot) -> str:
    return "; ".join(f"{s.gate} on {s.date} by {s.signed_by} ({len(s.members)} member(s))"
                     for s in lot.signatures)
