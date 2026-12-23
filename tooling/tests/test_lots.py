"""The lot: a named set of stories, a gate that targets it, and a signature that freezes it.

Fixture: epic E, stories E-1..E-4, the review of the gate under test. Nothing here names a real person or
a real project — the engine repository is public.
"""
from __future__ import annotations

import dataclasses
import json

import pytest
from pathlib import Path

from sdlc import gates, lots
from test_gates import REVIEW, run, snapshot, verdict_text  # noqa: F401 — shared fixtures and `run`


# --- fixture ------------------------------------------------------------------------------------------------

def make_epic(ws: Path, run, stories=("E-1", "E-2", "E-3", "E-4"), status="spec_func",
              gate="spec_func", deps=None) -> Path:
    run("create-epic", "E", "Demo", ws=ws)
    for sid in stories:
        argv = ["create-ticket", "E", sid, "story"]
        if deps and deps.get(sid):
            argv += ["--deps", ",".join(deps[sid])]
        run(*argv, ws=ws)
        for st in {"spec_func": ["spec_func"], "spec_tech": ["spec_tech"],
                   "spec_validated": ["spec_tech", "spec_validated"], "draft": []}[status]:
            rc, _, err = run("set-status", sid, st, ws=ws)
            assert rc == 0, err
    (ws / "E" / gates.GATES[gate].review_file).write_text(REVIEW.format(gate=gate, target="E"))
    return ws


def prepare(ws: Path, gate="spec_func", outcome="validated", status="signed") -> list[str]:
    """Write the review of `gate` and its signed verdict(s). The feature gate needs one per role."""
    g = gates.GATES[gate]
    review = ws / "E" / g.review_file
    if not review.exists():
        review.write_text(REVIEW.format(gate=gate, target="E"))
    roles = g.roles or (None,)
    out = []
    for role in roles:
        vp = ws / "E" / f"review-{gate}-verdict{'-' + role if role else ''}.md"
        vp.write_text(verdict_text(gate=gate, target="E", outcome=outcome, status=status, role=role,
                                   review=f"E/{g.review_file}"))
        out.append(str(vp))
    return out


def sign(ws: Path, run, lot: str, gate="spec_func", outcome="validated"):
    """Prepare the signed verdict(s) for `gate`, then record the gate on `lot`."""
    g = gates.GATES[gate]
    argv = [g.command, "E"]
    for vp in prepare(ws, gate, outcome):
        argv += ["--verdict", vp]
    return run(*argv, "--lot", lot, ws=ws)


def store(ws: Path) -> lots.LotStore:
    return lots.LotStore(ws, "E")


# --- the store ----------------------------------------------------------------------------------------------

def test_create_and_show_roundtrip(tmp_path, run):
    make_epic(tmp_path, run)
    rc, out, err = run("lot", "create", "E", "LOT-1", "--stories", "E-2,E-1")
    assert rc == 0, err
    assert out["stories"] == ["E-2", "E-1"], "the declared order is kept, it is not the DAG order"
    rc, out, err = run("lot", "show", "E", "LOT-1")
    assert rc == 0 and [m["id"] for m in out["stories"]] == ["E-2", "E-1"]
    assert out["frozen"] is False and out["signatures"] == []


def test_absent_file_is_not_an_error_and_is_not_created(tmp_path, run):
    make_epic(tmp_path, run)
    assert store(tmp_path).load() == []
    assert not (tmp_path / "E" / "lots.json").exists(), "reading must never create the file"


def test_added_field_survives_roundtrip(tmp_path, run):
    """POSITIVE CONTROL of E6: writing derives from the declared fields, so a field added to the dataclass
    round-trips WITHOUT touching the write path. A literal whitelist would drop it silently."""
    make_epic(tmp_path, run)
    run("lot", "create", "E", "LOT-1", "--stories", "E-1")

    Extended = dataclasses.make_dataclass("Extended", [("note", str, dataclasses.field(default=""))],
                                          bases=(lots.Lot,))
    st = store(tmp_path)
    st.save([Extended(id="LOT-1", stories=["E-1"], note="carried")])
    raw = json.loads(st.path.read_text())
    assert raw["lots"][0]["note"] == "carried", "the new field must reach the file"

    # and the reader keeps what IT declares — an unknown key never crashes the load
    assert [l.id for l in st.load()] == ["LOT-1"]


def test_invalid_member_refused(tmp_path, run):
    make_epic(tmp_path, run)
    run("create-epic", "F", "Other")
    run("create-ticket", "F", "F-1", "story")
    run("create-ticket", "E", "E-9", "story")
    t = json.loads((tmp_path / "E" / "stories" / "E-9" / "status.json").read_text())
    t["supersededBy"] = "E-1"
    (tmp_path / "E" / "stories" / "E-9" / "status.json").write_text(json.dumps(t))

    for stories, code, named in [("", "empty_lot", None),
                                 ("E-1,E-1", "duplicate_story", "E-1"),
                                 ("E-1,NOPE", "unknown_story", "NOPE"),
                                 ("E-1,F-1", "foreign_story", "F-1"),
                                 ("E-1,E-9", "superseded_story", "E-9")]:
        rc, _, err = run("lot", "create", "E", "LOT-X", "--stories", stories)
        assert rc == 1, f"{stories!r} should be refused"
        assert json.loads(err)["code"] == code, err
        if named:
            assert named in json.loads(err)["error"], "the message must name the culprit"
        assert not (tmp_path / "E" / "lots.json").exists(), "a refusal writes nothing"


def test_show_names_its_ghosts(tmp_path, run):
    """POSITIVE CONTROL of C5: a member that left the backlog is NAMED, not silently dropped."""
    make_epic(tmp_path, run)
    run("lot", "create", "E", "LOT-1", "--stories", "E-1,E-2")
    (tmp_path / "E" / "stories" / "E-2" / "status.json").unlink()
    rc, out, err = run("lot", "show", "E", "LOT-1")
    assert rc == 0, err
    assert out["declared"] == 2 and out["found"] == 1 and out["missing"] == ["E-2"]


# --- the gate on a lot --------------------------------------------------------------------------------------

def test_gate_advances_only_members(tmp_path, run):
    make_epic(tmp_path, run)
    run("lot", "create", "E", "LOT-1", "--stories", "E-1,E-2")
    rc, out, err = sign(tmp_path, run, "LOT-1")
    assert rc == 0, err
    assert sorted(out["advanced"]) == ["E-1", "E-2"]
    for sid, expected in [("E-1", "spec_func_validated"), ("E-2", "spec_func_validated"),
                          ("E-3", "spec_func"), ("E-4", "spec_func")]:
        assert run("get", sid)[1]["status"] == expected, sid


def test_member_not_at_source_lists_all(tmp_path, run):
    make_epic(tmp_path, run)
    run("set-status", "E-1", "spec_tech")
    run("set-status", "E-2", "spec_tech")
    run("lot", "create", "E", "LOT-1", "--stories", "E-1,E-2,E-3")
    rc, _, err = sign(tmp_path, run, "LOT-1")
    assert rc == 1
    e = json.loads(err)
    assert e["code"] == "bad_state"
    assert "E-1" in e["diagnostic"] and "E-2" in e["diagnostic"], "both culprits, one call"


def test_dep_outside_lot_threshold_follows_the_gate(tmp_path, run):
    """The one rule, measured on the three gates: what a dependency outside the lot must have reached is
    the gate's OWN destination — not a fixed status."""
    for gate, member_status, below, at in [
            ("spec_func", "spec_func", "spec_func", "spec_func_validated"),
            ("spec_tech", "spec_tech", "spec_func_validated", "spec_validated"),
            ("feature", "spec_validated", "spec_validated", "feature_validated")]:
        ws = tmp_path / gate
        ws.mkdir()
        make_epic(ws, run, stories=("E-1", "E-2"), status=member_status, gate=gate,
                  deps={"E-1": ["E-2"]})
        run("lot", "create", "E", "LOT-1", "--stories", "E-1", ws=ws)

        # E-2 is outside the lot and has NOT passed this gate yet
        rc, _, err = sign(ws, run, "LOT-1", gate=gate)
        assert rc == 1, f"{gate}: should refuse while E-2 is {below}"
        e = json.loads(err)
        assert e["code"] == "dep_outside_lot" and "E-1 -> E-2" in e["diagnostic"], e

        # once it HAS, the same call goes through — the refusal disappears for the right reason
        while run("get", "E-2", ws=ws)[1]["status"] != at:
            nxt = run("get", "E-2", ws=ws)[1]["next"]
            assert nxt, "E-2 cannot reach the threshold"
            run("set-status", "E-2", nxt, ws=ws)
        rc, out, err = sign(ws, run, "LOT-1", gate=gate)
        assert rc == 0, f"{gate}: {err}"
        assert out["advanced"] == ["E-1"]


def test_first_signature_freezes(tmp_path, run):
    make_epic(tmp_path, run)
    run("lot", "create", "E", "LOT-1", "--stories", "E-1,E-2")
    rc, _, err = sign(tmp_path, run, "LOT-1")
    assert rc == 0, err

    lot = store(tmp_path).get("LOT-1")
    assert lot.frozen and len(lot.signatures) == 1
    sig = lot.signatures[0]
    assert sig.gate == "spec_func" and sig.signed_by and sig.date
    assert set(sig.members) == {"E-1", "E-2"}
    # One blob PER DOCUMENT the gate validates; an absent document is recorded as `None`, not dropped.
    assert all(set(docs) == {"spec-func.md"} for docs in sig.members.values()), \
        "the spec_func gate validates exactly one document, and it is a key"
    assert all(ref is None or len(ref) == 12 for docs in sig.members.values() for ref in docs.values())

    rc, _, err = run("lot", "create", "E", "LOT-1", "--stories", "E-1")
    assert rc == 1 and json.loads(err)["code"] == "lot_frozen"


def test_replay_refused_and_next_gate_appends(tmp_path, run):
    make_epic(tmp_path, run)
    run("lot", "create", "E", "LOT-1", "--stories", "E-1,E-2")
    assert sign(tmp_path, run, "LOT-1")[0] == 0
    first = json.dumps(dataclasses.asdict(store(tmp_path).get("LOT-1").signatures[0]), sort_keys=True)

    rc, _, err = sign(tmp_path, run, "LOT-1")
    assert rc == 1 and json.loads(err)["code"] == "lot_frozen", "a signed gate is not replayed"

    for sid in ("E-1", "E-2"):
        run("set-status", sid, "spec_tech")
    assert sign(tmp_path, run, "LOT-1", gate="spec_tech")[0] == 0
    sigs = store(tmp_path).get("LOT-1").signatures
    assert [s.gate for s in sigs] == ["spec_func", "spec_tech"]
    assert json.dumps(dataclasses.asdict(sigs[0]), sort_keys=True) == first, "the first is untouched"


def test_returned_verdict_does_not_sign(tmp_path, run):
    make_epic(tmp_path, run)
    run("lot", "create", "E", "LOT-1", "--stories", "E-1,E-2")
    rc, out, err = sign(tmp_path, run, "LOT-1", outcome="returned")
    assert rc == 0, err
    assert out["advanced"] == [] and out["lot"] is None
    assert store(tmp_path).get("LOT-1").frozen is False, "a returned gate must not freeze the lot"


def _case_dep_outside_lot(ws, run):
    make_epic(ws, run, deps={"E-1": ["E-3"]})
    run("lot", "create", "E", "LOT-1", "--stories", "E-1,E-2")
    return "LOT-1", "E"


def _case_unknown_lot(ws, run):
    make_epic(ws, run)
    return "LOT-ABSENT", "E"


def _case_empty_lot(ws, run):
    make_epic(ws, run)
    run("lot", "create", "E", "LOT-1", "--stories", "E-1")
    store(ws).path.write_text(json.dumps({"lots": [{"id": "LOT-1", "stories": [], "signatures": []}]}))
    return "LOT-1", "E"


def _case_unknown_story(ws, run):
    make_epic(ws, run)
    run("lot", "create", "E", "LOT-1", "--stories", "E-1,E-2")
    (ws / "E" / "stories" / "E-2" / "status.json").unlink()
    return "LOT-1", "E"


def _case_bad_state(ws, run):
    make_epic(ws, run)
    run("lot", "create", "E", "LOT-1", "--stories", "E-1,E-2")
    rc, _, err = run("set-status", "E-2", "spec_tech", ws=ws)
    assert rc == 0, err
    return "LOT-1", "E"


def _case_lot_needs_epic(ws, run):
    make_epic(ws, run)
    run("lot", "create", "E", "LOT-1", "--stories", "E-1")
    return "LOT-1", "E-1"


@pytest.mark.parametrize("build,code", [
    (_case_dep_outside_lot, "dep_outside_lot"),
    (_case_unknown_lot, "unknown_lot"),
    (_case_empty_lot, "empty_lot"),
    (_case_unknown_story, "unknown_story"),
    (_case_bad_state, "bad_state"),
    (_case_lot_needs_epic, "lot_needs_epic"),
])
def test_refusal_writes_nothing(tmp_path, run, build, code):
    """Every refusal of the lot path, not just one: the property holds by construction (all of them are
    raised in `_targets`, before any write), and a test that exercises one code does not show it."""
    lot, target = build(tmp_path, run)
    verdicts = prepare(tmp_path)                       # written by the test, not by the gate
    before = snapshot(tmp_path)
    rc, _, err = run("validate-spec-func", target, "--verdict", verdicts[0], "--lot", lot)
    assert rc == 1 and json.loads(err)["code"] == code
    assert snapshot(tmp_path) == before, "a refused gate leaves the workspace byte-identical"


def test_replay_refusal_writes_nothing(tmp_path, run):
    """`lot_frozen` needs a signature first, so its snapshot is taken after that write."""
    make_epic(tmp_path, run)
    run("lot", "create", "E", "LOT-1", "--stories", "E-1,E-2")
    rc, _, err = sign(tmp_path, run, "LOT-1")
    assert rc == 0, err
    verdicts = prepare(tmp_path)
    before = snapshot(tmp_path)
    rc, _, err = run("validate-spec-func", "E", "--verdict", verdicts[0], "--lot", "LOT-1")
    assert rc == 1 and json.loads(err)["code"] == "lot_frozen"
    assert snapshot(tmp_path) == before, "a refused replay leaves the workspace byte-identical"


def test_lot_on_a_story_is_refused(tmp_path, run):
    make_epic(tmp_path, run)
    run("lot", "create", "E", "LOT-1", "--stories", "E-1")
    vp = tmp_path / "E" / "review-spec_func-verdict.md"
    vp.write_text(verdict_text(target="E"))
    rc, _, err = run("validate-spec-func", "E-1", "--verdict", str(vp), "--lot", "LOT-1")
    assert rc == 1 and json.loads(err)["code"] == "lot_needs_epic"


def test_unknown_and_empty_lot(tmp_path, run):
    make_epic(tmp_path, run)
    rc, _, err = sign(tmp_path, run, "NOPE")
    assert rc == 1 and json.loads(err)["code"] == "unknown_lot"


def test_check_lot_shows_the_perimeter_and_writes_nothing(tmp_path, run):
    make_epic(tmp_path, run)
    run("lot", "create", "E", "LOT-1", "--stories", "E-1,E-2")
    vp = tmp_path / "E" / "review-spec_func-verdict.md"
    vp.write_text(verdict_text(target="E", status="draft"))
    before = snapshot(tmp_path)
    rc, out, err = run("validate-spec-func", "E", "--verdict", str(vp), "--lot", "LOT-1", "--check")
    assert rc == 0, err
    assert [m["id"] for m in out["lot"]["members"]] == ["E-1", "E-2"]
    assert snapshot(tmp_path) == before
