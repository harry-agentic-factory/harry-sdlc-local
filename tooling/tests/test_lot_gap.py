"""The gap measurement: what the lot said, against what it became.

A reading and nothing else — `lot gap` writes nothing, which is why `gap()` below snapshots the workspace
around every call. Fixture: epic E, stories E-1..E-4. Nothing here names a real person or a real project;
the engine repository is public.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from test_gates import snapshot  # noqa: F401 — shared fixture
from test_lots import make_epic, prepare, sign, store  # noqa: F401 — `run` comes through test_gates
from test_gates import run  # noqa: F401


DOCS = ("spec-func.md", "spec-tech.md")


def without_docs(ws: Path, stories=("E-1", "E-2"), names=DOCS) -> None:
    """`create-ticket` scaffolds a one-line placeholder for every document, so "absent" has to be made."""
    for sid in stories:
        for name in names:
            (ws / "E" / "stories" / sid / name).unlink(missing_ok=True)


def with_docs(ws: Path, stories=("E-1", "E-2"), names=DOCS) -> None:
    """The gate signs the blob of the documents it validates, so they have to exist to be compared."""
    for sid in stories:
        for name in names:
            p = ws / "E" / "stories" / sid / name
            p.write_text(f"# {sid} — {name}\n\nbody\n")


def gap(ws: Path, run, lot="LOT-1", epic="E"):
    """Run the measurement and prove it wrote nothing. AC10 holds for every case, not one of them."""
    before = snapshot(ws)
    rc, out, err = run("lot", "gap", epic, lot, ws=ws)
    assert snapshot(ws) == before, "the gap measurement must leave the workspace byte-identical"
    return rc, out, err


def signed_lot(ws: Path, run, stories="E-1,E-2", gate="spec_func"):
    make_epic(ws, run)
    with_docs(ws)
    rc, _, err = run("lot", "create", "E", "LOT-1", "--stories", stories, ws=ws)
    assert rc == 0, err
    rc, _, err = sign(ws, run, "LOT-1", gate=gate)
    assert rc == 0, err


# --- AC1 : zero, on a denominator that is not zero -----------------------------------------------------

def test_no_drift_renders_a_denominator_that_is_not_zero(tmp_path, run):
    signed_lot(tmp_path, run)
    rc, out, err = gap(tmp_path, run)
    assert rc == 0, err
    assert len(out["gates"]) == 1
    g = out["gates"][0]
    assert g["gate"] == "spec_func"
    assert g["members_declared"] == 2 and g["members_measured"] == 2
    assert g["spec_drift"] == []


# --- AC2 : a spec changed after the signature ----------------------------------------------------------

def test_a_spec_changed_after_the_signature_is_named(tmp_path, run):
    signed_lot(tmp_path, run)
    p = tmp_path / "E" / "stories" / "E-1" / "spec-func.md"
    p.write_text(p.read_text() + "one more line\n")
    rc, out, err = gap(tmp_path, run)
    assert rc == 0, err
    drift = out["gates"][0]["spec_drift"]
    assert [d["story"] for d in drift] == ["E-1"]
    assert [d["document"] for d in drift] == ["spec-func.md"]
    assert drift[0]["signed"] != drift[0]["current"]
    assert len(drift[0]["signed"]) == 12 and len(drift[0]["current"]) == 12


# --- AC3 : a member that did not reach the gate's destination -------------------------------------------

def test_a_member_sent_back_is_named_with_its_floor(tmp_path, run):
    """Sent back after the TECHNICAL gate: `spec_func_validated` has no backward transition, only
    `spec_validated` and `feature_validated` route a return (`status.py`)."""
    signed_lot(tmp_path, run)
    for sid in ("E-1", "E-2"):
        rc, _, err = run("set-status", sid, "spec_tech", ws=tmp_path)
        assert rc == 0, err
    rc, _, err = sign(tmp_path, run, "LOT-1", gate="spec_tech")
    assert rc == 0, err
    rc, _, err = run("reject", "E-2", "--to", "spec_tech", "--note", "test", ws=tmp_path)
    assert rc == 0, err
    rc, out, err = gap(tmp_path, run)
    assert rc == 0, err
    tech = [g for g in out["gates"] if g["gate"] == "spec_tech"][0]
    assert tech["journey_drift"] == [
        {"story": "E-2", "status": "spec_tech", "expected_at_least": "spec_validated"}]


def test_a_member_beyond_the_destination_is_not_a_drift(tmp_path, run):
    """The threshold is a FLOOR: a member signed at the functional gate is `implemented` days later."""
    signed_lot(tmp_path, run)
    for st in ("spec_tech", "spec_validated", "feature_validated", "implemented"):
        rc, _, err = run("set-status", "E-1", st, ws=tmp_path)
        assert rc == 0, err
    rc, out, err = gap(tmp_path, run)
    assert rc == 0, err
    assert out["gates"][0]["journey_drift"] == []


# --- AC4 : what no lot holds ----------------------------------------------------------------------------

def test_the_stories_outside_every_lot_are_listed(tmp_path, run):
    signed_lot(tmp_path, run)
    rc, out, err = gap(tmp_path, run)
    assert rc == 0, err
    assert out["epic_stories"] == 4
    assert sorted(out["unlotted"]) == ["E-3", "E-4"]


# --- AC5 : superseded since the signature ----------------------------------------------------------------

def test_a_member_superseded_since_the_signature_is_named(tmp_path, run):
    signed_lot(tmp_path, run)
    p = tmp_path / "E" / "stories" / "E-2" / "status.json"
    d = json.loads(p.read_text())
    d["supersededBy"] = "E-3"
    p.write_text(json.dumps(d, indent=2))
    rc, out, err = gap(tmp_path, run)
    assert rc == 0, err
    assert out["gates"][0]["superseded"] == [{"story": "E-2", "by": "E-3"}]


# --- AC6 : what cannot be measured is NAMED ---------------------------------------------------------------

def test_what_cannot_be_measured_is_named_and_leaves_the_denominator(tmp_path, run):
    signed_lot(tmp_path, run)
    (tmp_path / "E" / "stories" / "E-2" / "spec-func.md").unlink()
    rc, out, err = gap(tmp_path, run)
    assert rc == 0, err
    g = out["gates"][0]
    assert g["members_measured"] == 1, "a member it could not read must leave the denominator"
    assert g["unmeasurable"] == [{"story": "E-2", "document": "spec-func.md", "reason": "doc_gone"}]
    assert "E-2" not in [d["story"] for d in g["spec_drift"]]


def test_a_document_added_since_the_signature_is_not_a_drift(tmp_path, run):
    """`doc_added` is the case the old one-string format could not tell from a real drift."""
    make_epic(tmp_path, run, status="spec_validated", gate="feature")
    with_docs(tmp_path, names=("spec-func.md",))
    without_docs(tmp_path, names=("spec-tech.md",))     # `create-ticket` scaffolds every document
    rc, _, err = run("lot", "create", "E", "LOT-1", "--stories", "E-1,E-2", ws=tmp_path)
    assert rc == 0, err
    rc, _, err = sign(tmp_path, run, "LOT-1", gate="feature")
    assert rc == 0, err
    with_docs(tmp_path, names=("spec-tech.md",))        # it appears afterwards
    rc, out, err = gap(tmp_path, run)
    assert rc == 0, err
    g = out["gates"][0]
    reasons = {(u["story"], u["document"], u["reason"]) for u in g["unmeasurable"]}
    assert reasons == {("E-1", "spec-tech.md", "doc_added"), ("E-2", "spec-tech.md", "doc_added")}
    assert g["spec_drift"] == [], "an added document is not a spec drift"


def test_a_story_gone_from_the_backlog_is_named(tmp_path, run):
    signed_lot(tmp_path, run)
    (tmp_path / "E" / "stories" / "E-2" / "status.json").unlink()
    rc, out, err = gap(tmp_path, run)
    assert rc == 0, err
    g = out["gates"][0]
    assert {"story": "E-2", "document": None, "reason": "story_gone"} in g["unmeasurable"]
    assert g["members_measured"] == 1


# --- AC7 : one blob per document, an absent one recorded --------------------------------------------------

def test_the_signature_holds_one_blob_per_document_and_records_an_absent_one(tmp_path, run):
    make_epic(tmp_path, run, status="spec_validated", gate="feature")
    with_docs(tmp_path, names=("spec-func.md",))
    without_docs(tmp_path, names=("spec-tech.md",))     # `create-ticket` scaffolds every document
    rc, _, err = run("lot", "create", "E", "LOT-1", "--stories", "E-1,E-2", ws=tmp_path)
    assert rc == 0, err
    rc, _, err = sign(tmp_path, run, "LOT-1", gate="feature")
    assert rc == 0, err
    members = store(tmp_path).get("LOT-1").signatures[0].members
    assert set(members["E-1"]) == {"spec-func.md", "spec-tech.md"}, \
        "every document the gate validates is a KEY, present or not (I3)"
    assert isinstance(members["E-1"], dict), "members maps a story to a dict, never to a joined string"
    assert members["E-1"]["spec-tech.md"] is None
    assert len(members["E-1"]["spec-func.md"]) == 12


# --- AC8 : one reading per signed gate, never aggregated ---------------------------------------------------

def test_the_gap_is_rendered_per_gate_in_signature_order(tmp_path, run):
    signed_lot(tmp_path, run)
    for sid in ("E-1", "E-2"):
        rc, _, err = run("set-status", sid, "spec_tech", ws=tmp_path)
        assert rc == 0, err
    rc, _, err = sign(tmp_path, run, "LOT-1", gate="spec_tech")
    assert rc == 0, err
    rc, out, err = gap(tmp_path, run)
    assert rc == 0, err
    assert [g["gate"] for g in out["gates"]] == ["spec_func", "spec_tech"]
    for g in out["gates"]:
        for key in ("members_declared", "members_measured", "spec_drift", "journey_drift"):
            assert key in g, f"every reading carries its own {key}"


# --- AC9 : an unsigned lot refuses, it does not render an empty reading --------------------------------------

def test_an_unsigned_lot_is_refused_by_name(tmp_path, run):
    make_epic(tmp_path, run)
    with_docs(tmp_path)
    rc, _, err = run("lot", "create", "E", "LOT-1", "--stories", "E-1,E-2", ws=tmp_path)
    assert rc == 0, err
    rc, _, err = gap(tmp_path, run)
    assert rc == 1
    assert json.loads(err)["code"] == "lot_not_signed"


def test_an_unknown_lot_is_refused_by_name(tmp_path, run):
    make_epic(tmp_path, run)
    rc, _, err = gap(tmp_path, run, lot="LOT-ABSENT")
    assert rc == 1
    assert json.loads(err)["code"] == "unknown_lot"


# --- AC11 : nothing nominative in what this story adds ---------------------------------------------------------

def test_nothing_nominative_in_what_this_story_adds(tmp_path):
    """The engine repository is public.

    Scope, declared: the files these stories add, plus every line this branch ADDS to any other file.
    The lines that carry the detection pattern are skipped, and its witness; their count is asserted, so
    the exclusion cannot silently grow. Whole modules of the package stay out of scope: five of their
    lines name a ticket id, which predates these stories and is tracked as its own item.
    """
    import re
    repo = Path(__file__).resolve().parents[2]
    pattern = re.compile(r"\b(anis|bessa|sinda|kefi|radhouane|bousnina|harington|nearteam|talenteo)\b"  # detector
                         r"|\b(AISDLC|HIA|MCP)-[0-9A-Za-z]", re.I)                                      # detector
    files = [repo / "tooling" / "sdlc" / "lot_gap.py", Path(__file__),
             repo / "tooling" / "tests" / "test_review_executes.py",
             repo / "claude" / "agents" / "harry-archi.md",
             repo / "claude" / "commands" / "validate-spec-func.md",
             repo / "claude" / "commands" / "validate-spec-tech.md"]
    assert all(f.is_file() for f in files), "the control must have read something"
    lines = [(f.name, i, line) for f in files
             for i, line in enumerate(f.read_text().splitlines(), 1)]
    skipped = [(n, i) for n, i, line in lines if line.rstrip().endswith("# detector")]
    assert len(skipped) == 3, f"only the pattern and its witness are skipped, got {skipped}"
    hits = [(n, i) for n, i, line in lines
            if not line.rstrip().endswith("# detector") and pattern.search(line)]
    assert hits == [], f"the engine repository is public: {hits}"
    assert len(lines) > 200, f"denominator: {len(lines)} lines read across {len(files)} files"
    _refuse_nominative_lines_added_by_the_branch(repo, pattern)
    assert pattern.search("Anis Bessa AISDLC-LOT-1a"), "the pattern must be able to match at all"  # detector


def _refuse_nominative_lines_added_by_the_branch(repo: Path, pattern) -> None:
    """The lines the branch ADDS, so a pre-existing line of an untouched module is not blamed on it.

    Skipped, loudly, when the clone holds no base to compare with: a shallow checkout fetches the head
    alone, and an empty diff would read as "nothing added" and report green."""
    from conftest import NO_BASE, branch_diff
    diff = branch_diff(repo, "--unified=0")
    if diff is None:
        pytest.skip(NO_BASE)
    added = [l[1:] for l in diff
             if l.startswith("+") and not l.startswith("+++") and not l.rstrip().endswith("# detector")]
    assert [l for l in added if pattern.search(l)] == [], "what the branch adds is public too"
    assert len(added) > 300, f"denominator: {len(added)} lines added by the branch"
