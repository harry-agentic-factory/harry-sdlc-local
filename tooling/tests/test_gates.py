"""Spec and feature gates (SAMPLE-GATES-2): the CLI records a gate only on a verdict signed by a human.

Fixture F: epic E with stories E-1, E-2, review E/review-spec-func.md (findings B1, M1, m1, S1) and its verdict.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from sdlc import cli, gates
from sdlc.post_mortem import PostMortemStore

REPO = Path(__file__).resolve().parents[2]

REVIEW = """---
kind: review
gate: {gate}
target: {target}
version: 1
reviewer: harry-archi
date: 2026-09-27
---
# {target} — revue

## Synthèse

Recommandation : validate_with_reserves.

## Constats

| # | Gravité | Constat | Preuve | Recommandation | Consensus |
|---|---|---|---|---|---|
| B1 | bloquant | AC3 not testable | spec-func.md §AC3 | rewrite AC3 | 0.9 |
| M1 | majeur | no error message | cli.py:42 | add one | 0.7 |
| m1 | mineur | typo | spec-func.md §1 | fix | 0.95 |
| S1 | suggestion | rename | spec-tech.md §2 | rename | 0.4 |
"""

DECISIONS = {"B1": ("applied", ""), "M1": ("reserve", "acceptable for V1"),
             "m1": ("bypassed", "out of scope"), "S1": ("rejected", "naming is fine")}


def verdict_text(gate="spec_func", target="E", status="signed", outcome="validated_with_reserves",
                 signed_by="Camille", review="E/review-spec-func.md", role=None, decisions=None,
                 review_version="1", extra_rows="") -> str:
    fm = [f"kind: verdict", f"gate: {gate}", f"target: {target}", f"review: {review}",
          f"review_version: {review_version}", f"status: {status}", f"outcome: {outcome}",
          f"signed_by: {signed_by}", "signed_at: 2026-09-27T21:05Z"]
    if role:
        fm.append(f"role: {role}")
    rows = "\n".join(f"| {i} | {d} | {why} | |" for i, (d, why) in (decisions or DECISIONS).items())
    return ("---\n" + "\n".join(fm) + "\n---\n# verdict\n\n## Décisions\n\n| # | Décision | Motif | Suite |\n"
            "|---|---|---|---|\n" + rows + extra_rows + "\n")


def sdlc_run(ws: Path, *argv: str, monkeypatch, capsys) -> tuple[int, dict, str]:
    monkeypatch.setenv("SDLC_WORKSPACE", str(ws))
    rc = cli.main(list(argv))
    cap = capsys.readouterr()
    out = json.loads(cap.out) if cap.out.strip() else {}
    return rc, out, cap.err


@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    def _run(*argv, ws: Path | None = None):
        return sdlc_run(ws or tmp_path, *argv, monkeypatch=monkeypatch, capsys=capsys)
    return _run


def make_f(ws: Path, run, status="spec_func", gate="spec_func", review_target="E") -> Path:
    run("create-epic", "E", "Demo", ws=ws)
    for sid in ("E-1", "E-2"):
        run("create-ticket", "E", sid, "story", ws=ws)
        path = {"spec_func": ["spec_func"], "spec_tech": ["spec_tech"],
                "spec_validated": ["spec_tech", "spec_validated"]}[status]
        for st in path:
            rc, _, err = run("set-status", sid, st, ws=ws)
            assert rc == 0, err
    name = gates.GATES[gate].review_file
    (ws / "E" / name).write_text(REVIEW.format(gate=gate, target=review_target))
    return ws


def snapshot(ws: Path) -> dict[str, bytes]:
    return {str(p.relative_to(ws)): p.read_bytes() for p in sorted(ws.rglob("*")) if p.is_file()}


def status_of(run, sid, ws) -> str:
    return run("get", sid, ws=ws)[1]["status"]


# --- parsing units ---------------------------------------------------------------------------------------------

def test_front_matter_parsing():
    assert gates.front_matter("---\na: 1\nb: 'x y'\n---\nbody") == {"a": "1", "b": "x y"}
    assert gates.front_matter("no front matter") == {}
    assert gates.front_matter("---\na: 1\n") == {}          # unterminated
    # inline comments of the /process-review template are not part of the value
    assert gates.front_matter("---\nstatus: signed    # -> signed\nrole: po # feature only\noutcome:   # a | b\n"
                              "signed_by: \"A # B\" # quoted\nref: x#1\n---\n") == {
        "status": "signed", "role": "po", "outcome": "", "signed_by": "A # B", "ref": "x#1"}


def test_review_findings_and_verdict_decisions():
    assert gates.review_findings(REVIEW.format(gate="spec_func", target="E")) == \
        {"B1": "B", "M1": "M", "m1": "m", "S1": "S"}
    text = verdict_text(extra_rows="\n| H1 | Réserve | added by the PO | |")
    d = gates.verdict_decisions(text)
    assert d["M1"] == ("reserve", "acceptable for V1") and d["H1"] == ("reserve", "added by the PO")
    # rows outside `## Décisions` are ignored (e.g. a human additions table)
    assert gates.verdict_decisions("## Ajouts\n| H2 | majeur | x |\n") == {}


def test_blob_ref_equals_git_hash_object(tmp_path):
    p = tmp_path / "f.md"
    p.write_text("héllo\n")
    git = subprocess.run(["git", "hash-object", str(p)], capture_output=True, text=True, check=True).stdout
    assert gates.blob_ref(p) == git.strip()[:12]


def test_every_engine_agent_is_an_agent_identity():
    agents = [p.stem for p in (REPO / "claude" / "agents").glob("*.md")]
    assert agents
    for name in agents + ["harry", "Harry-Archi", "claude", "Claude-Code", ""]:
        assert gates.is_agent_identity(name), name
    assert not gates.is_agent_identity("Camille Martin")


# --- AC1: names and aliases ------------------------------------------------------------------------------------

def test_ac1_alias_and_canonical_are_the_same(tmp_path, run):
    outs = []
    for cmd in ("validate-func", "validate-spec-func"):
        ws = make_f(tmp_path / cmd, run)
        (ws / "E" / "review-spec-func-verdict.md").write_text(verdict_text())
        rc, out, err = run(cmd, "E", "--verdict", "E/review-spec-func-verdict.md", ws=ws)
        assert rc == 0, err
        outs.append(out)
    assert outs[0] == outs[1]
    assert outs[0]["gate"] == "spec_func" and outs[0]["advanced"] == ["E-1", "E-2"]


def test_ac1_help_lists_canonical_names_and_aliases():
    help_text = subprocess.run([shutil.which("python3") or "python3", "-m", "sdlc.cli", "-h"],
                               cwd=REPO / "tooling", capture_output=True, text=True).stdout
    for name in ("validate-spec-func (validate-func)", "validate-spec-tech (validate-spec, validate-tech)",
                 "validate-feature (validate-epic)"):
        assert name in help_text, name


def test_ac1_ambiguous_prefix_is_refused(tmp_path, run):
    make_f(tmp_path, run)
    rc, _, err = run("validate-f", "E")
    assert rc == 1 and "validate-feature" in err and "validate-func" in err


# --- AC2: refusals, nothing written ----------------------------------------------------------------------------

@pytest.mark.parametrize("case,code,needle", [
    ("no_verdict", "verdict_missing", "--verdict"),
    ("draft", "not_signed", "draft"),
    ("agent", "agent_signer", "human"),
    ("missing_file", "verdict_not_found", "not found"),
    ("undecided", "undecided", "M1"),
    ("discuss", "undecided", "B1"),
    ("wrong_gate", "wrong_gate", "gate"),
    ("wrong_target", "wrong_target", "target"),
    ("no_reason", "missing_reason", "S1"),
    ("stale_review_version", "stale_verdict", "version"),
    ("no_review_version", "stale_verdict", "version"),
    ("unknown_finding", "unknown_finding", "B9"),
    ("not_allowed", "signer_not_allowed", "gates.signers"),
    # A review that states its findings as sections yields none to the parser, and every decision then
    # looks unknown — blaming the verdict for the review's shape. Measured on a 47-finding review.
    ("sections_only", "review_without_findings", "Constats"),
])
def test_ac2_refused_without_any_write(tmp_path, run, case, code, needle):
    ws = make_f(tmp_path, run)
    vpath = ws / "E" / "review-spec-func-verdict.md"
    decisions = dict(DECISIONS)
    kwargs = {}
    if case == "draft":
        kwargs["status"] = "draft"
    elif case == "agent":
        kwargs["signed_by"] = "harry-archi"
    elif case == "undecided":
        decisions.pop("M1")
    elif case == "discuss":
        decisions["B1"] = ("discuss", "")
    elif case == "wrong_gate":
        kwargs["gate"] = "spec_tech"
    elif case == "wrong_target":
        kwargs["target"] = "E-1"
    elif case == "no_reason":
        decisions["S1"] = ("rejected", "")
    elif case == "stale_review_version":
        kwargs["review_version"] = "0"
    elif case == "no_review_version":
        kwargs["review_version"] = ""
    elif case == "unknown_finding":
        decisions["B9"] = ("applied", "")
    elif case == "not_allowed":
        cfg = ws / "sdlc.config.json"
        cfg.write_text(json.dumps({"gates": {"signers": ["Someone Else"]}}))
    elif case == "sections_only":
        review = ws / "E" / "review-spec-func.md"
        head = review.read_text().split("## Constats", 1)[0]
        review.write_text(head + "## Constats\n\n### B1 — énoncé en section, pas en tableau\n\nPreuve : x.\n")
    if case != "missing_file":
        vpath.write_text(verdict_text(decisions=decisions, **kwargs))
    before = snapshot(ws)
    argv = ["validate-spec-func", "E"] + ([] if case == "no_verdict" else ["--verdict", str(vpath.relative_to(ws))])
    rc, out, err = run(*argv)
    assert rc == 1 and out == {}
    error = json.loads(err)
    assert error["code"] == code and needle in error["error"], err
    assert snapshot(ws) == before
    assert status_of(run, "E-1", ws) == "spec_func"
    assert not (ws / "E" / "stories" / "E-1" / "journal.md").exists()


def test_allowed_signer_passes(tmp_path, run):
    ws = make_f(tmp_path, run)
    (ws / "sdlc.config.json").write_text(json.dumps({"gates": {"signers": ["camille", "Tech Lead"]}}))
    (ws / "E" / "review-spec-func-verdict.md").write_text(verdict_text())
    rc, out, err = run("validate-spec-func", "E", "--verdict", "E/review-spec-func-verdict.md")
    assert rc == 0 and out["advanced"] == ["E-1", "E-2"], err


def test_two_verdicts_on_a_spec_gate_refused(tmp_path, run):
    ws = make_f(tmp_path, run)
    (ws / "E" / "review-spec-func-verdict.md").write_text(verdict_text())
    rc, _, err = run("validate-spec-func", "E", "--verdict", "E/review-spec-func-verdict.md",
                     "--verdict", "E/review-spec-func-verdict.md")
    assert rc == 1 and json.loads(err)["code"] == "duplicate_role"


def test_ac2_argparse_does_not_hide_the_message(tmp_path, run):
    make_f(tmp_path, run)
    rc, _, err = run("validate-func", "E")          # old name, no verdict
    assert rc == 1 and "signed by a human" in json.loads(err)["error"]


# --- AC3 / AC4: transition, journal, links, debt ---------------------------------------------------------------

def test_ac3_ac4_signed_verdict_records_everything(tmp_path, run):
    ws = make_f(tmp_path, run)
    vrel = "E/review-spec-func-verdict.md"
    (ws / vrel).write_text(verdict_text())
    rc, out, err = run("validate-spec-func", "E", "--verdict", vrel)
    assert rc == 0, err
    assert out["advanced"] == ["E-1", "E-2"] and out["outcome"] == "validated_with_reserves"
    assert out["validated"] == out["advanced"]          # pre-0.8.0 output key kept
    assert out["signedBy"] == ["Camille"] and len(out["debt"]) == 2
    for sid in ("E-1", "E-2"):
        t = run("get", sid)[1]
        assert t["status"] == "spec_func_validated"
        assert t["artifacts"]["review_spec_func"] == "E/review-spec-func.md"
        assert t["artifacts"]["review_spec_func_verdict"] == vrel
        assert run("status", sid)[1]["tickets"][0]["gates"] == {
            "review_spec_func": "E/review-spec-func.md", "review_spec_func_verdict": vrel}
        journal = (ws / "E" / "stories" / sid / "journal.md").read_text()
        entry = journal.split("\n## ")[1]
        assert "spec_func -> spec_func_validated" in entry and "validated_with_reserves" in entry
        assert "Camille" in entry.splitlines()[0]
        assert f"review-spec-func.md@{gates.blob_ref(ws / 'E/review-spec-func.md')}" in entry
        assert f"review-spec-func-verdict.md@{gates.blob_ref(ws / vrel)} (signed" in entry
    items = PostMortemStore(ws).list(kind="debt")
    assert [(i.text.split("]")[0] + "]", i.severity, i.agent, i.epic, i.status) for i in items] == [
        ("[spec_func E M1]", "medium", "human", "E", "open"),
        ("[spec_func E m1]", "low", "human", "E", "open"),
    ]


def test_ac4_debt_is_idempotent(tmp_path, run):
    ws = make_f(tmp_path, run)
    vrel = "E/review-spec-func-verdict.md"
    (ws / vrel).write_text(verdict_text())
    assert run("validate-spec-func", "E", "--verdict", vrel)[0] == 0
    # same workspace: put the stories back in spec_func by a raw edit of status.json, then replay
    for sid in ("E-1", "E-2"):
        p = ws / "E" / "stories" / sid / "status.json"
        data = json.loads(p.read_text())
        data["status"] = "spec_func"
        p.write_text(json.dumps(data))
    rc, out, err = run("validate-spec-func", "E", "--verdict", vrel)
    assert rc == 0, err
    items = PostMortemStore(ws).list(kind="debt")
    assert len(items) == 2 and out["debt"] == [i.id for i in items]


# --- AC5: returned ---------------------------------------------------------------------------------------------

def test_ac5_returned_records_without_transition(tmp_path, run):
    ws = make_f(tmp_path, run)
    vrel = "E/review-spec-func-verdict.md"
    (ws / vrel).write_text(verdict_text(outcome="returned"))
    rc, out, err = run("validate-spec-func", "E", "--verdict", vrel)
    assert rc == 0, err
    assert out["advanced"] == [] and out["outcome"] == "returned" and out["recorded"] == ["E-1", "E-2"]
    assert status_of(run, "E-1", ws) == "spec_func"
    assert "returned" in (ws / "E" / "stories" / "E-1" / "journal.md").read_text()
    assert run("get", "E-1")[1]["artifacts"]["review_spec_func_verdict"] == vrel
    assert out["debt"] == [] and PostMortemStore(ws).list(kind="debt") == []


# --- AC6: technical gate on a story ----------------------------------------------------------------------------

@pytest.mark.parametrize("cmd", ["validate-spec-tech", "validate-spec", "validate-tech"])
def test_ac6_story_target(tmp_path, run, cmd):
    ws = make_f(tmp_path, run, status="spec_tech", gate="spec_tech", review_target="E-1")
    sd = ws / "E" / "stories" / "E-1"
    (ws / "E" / "review-spec-tech.md").rename(sd / "review-spec-tech.md")
    rrel = "E/stories/E-1/review-spec-tech.md"
    vrel = "E/stories/E-1/review-spec-tech-verdict.md"
    (ws / vrel).write_text(verdict_text(gate="spec_tech", target="E-1", review=rrel, outcome="validated"))
    rc, out, err = run(cmd, "E-1", "--verdict", vrel)
    assert rc == 0, err
    assert out["advanced"] == ["E-1"]
    assert status_of(run, "E-1", ws) == "spec_validated" and status_of(run, "E-2", ws) == "spec_tech"
    debt = PostMortemStore(ws).list(kind="debt")
    assert {i.story for i in debt} == {"E-1"}


def test_ac6_verdict_for_the_epic_refused_on_a_story(tmp_path, run):
    ws = make_f(tmp_path, run, status="spec_tech", gate="spec_tech")
    vrel = "E/review-spec-tech-verdict.md"
    (ws / vrel).write_text(verdict_text(gate="spec_tech", target="E", review="E/review-spec-tech.md"))
    rc, _, err = run("validate-spec-tech", "E-1", "--verdict", vrel)
    assert rc == 1 and "target" in json.loads(err)["error"]


def test_story_not_in_source_state_is_refused(tmp_path, run):
    ws = make_f(tmp_path, run)
    vrel = "E/stories/E-1/review-spec-tech-verdict.md"
    (ws / vrel).write_text(verdict_text(gate="spec_tech", target="E-1"))
    rc, _, err = run("validate-spec-tech", "E-1", "--verdict", vrel)
    assert rc == 1 and "spec_func" in json.loads(err)["error"]


# --- AC7: feature gate -----------------------------------------------------------------------------------------

def _feature(ws, role, outcome="validated"):
    vrel = f"E/review-feature-verdict-{role}.md"
    (ws / vrel).write_text(verdict_text(gate="feature", target="E", review="E/review-feature.md", role=role,
                                        outcome=outcome, signed_by="Camille" if role == "po" else "Tech Lead"))
    return vrel


def test_ac7_two_roles_then_transition(tmp_path, run):
    ws = make_f(tmp_path, run, status="spec_validated", gate="feature")
    rc, out, err = run("validate-feature", "E", "--verdict", _feature(ws, "po"))
    assert rc == 0, err
    assert out["advanced"] == [] and out["waiting"] == ["techlead"] and out["debt"] == []
    assert run("get", "E-1")[1]["artifacts"]["review_feature_verdict_po"] == "E/review-feature-verdict-po.md"
    assert status_of(run, "E-1", ws) == "spec_validated"
    rc, out, err = run("validate-epic", "E", "--verdict", _feature(ws, "techlead"))
    assert rc == 0, err
    assert out["advanced"] == ["E-1", "E-2"] and out["waiting"] == []
    assert set(out["verdicts"]) == {"po", "techlead"}
    tags = sorted(i.text.split("]")[0] + "]" for i in PostMortemStore(ws).list(kind="debt"))
    assert tags == ["[feature E po M1]", "[feature E po m1]", "[feature E techlead M1]", "[feature E techlead m1]"]
    journal = (ws / "E" / "stories" / "E-1" / "journal.md").read_text().split("\n## ")[1]
    assert "verdict po:" in journal and "verdict techlead:" in journal
    assert status_of(run, "E-2", ws) == "feature_validated"
    assert run("set-status", "E-1", "implemented")[0] == 0


def test_ac7_both_roles_at_once_and_duplicate_role(tmp_path, run):
    ws = make_f(tmp_path, run, status="spec_validated", gate="feature")
    po = _feature(ws, "po")
    rc, _, err = run("validate-feature", "E", "--verdict", po, "--verdict", po)
    assert rc == 1 and "same role" in json.loads(err)["error"]
    rc, out, err = run("validate-feature", "E", "--verdict", po, "--verdict", _feature(ws, "techlead"))
    assert rc == 0 and out["advanced"] == ["E-1", "E-2"], err


def test_ac7_returned_role_blocks_the_transition(tmp_path, run):
    ws = make_f(tmp_path, run, status="spec_validated", gate="feature")
    rc, out, _ = run("validate-feature", "E", "--verdict", _feature(ws, "po"),
                     "--verdict", _feature(ws, "techlead", outcome="returned"))
    assert rc == 0 and out["advanced"] == [] and out["outcome"] == "returned"


def test_ac7_earlier_verdict_turned_draft_counts_as_missing(tmp_path, run):
    ws = make_f(tmp_path, run, status="spec_validated", gate="feature")
    po = _feature(ws, "po")
    assert run("validate-feature", "E", "--verdict", po)[0] == 0
    (ws / po).write_text((ws / po).read_text().replace("status: signed", "status: draft"))
    rc, out, _ = run("validate-feature", "E", "--verdict", _feature(ws, "techlead"))
    assert rc == 0 and out["waiting"] == ["po"] and out["advanced"] == []


def test_ac7_lagging_story_refused_and_superseded_ignored(tmp_path, run):
    ws = make_f(tmp_path, run, status="spec_validated", gate="feature")
    run("create-ticket", "E", "E-3", "late")
    run("set-status", "E-3", "spec_tech")
    rc, _, err = run("validate-feature", "E", "--verdict", _feature(ws, "po"))
    assert rc == 1 and "E-3 (spec_tech)" in json.loads(err)["error"]
    p = ws / "E" / "stories" / "E-3" / "status.json"
    data = json.loads(p.read_text())
    data["supersededBy"] = "E-2"
    p.write_text(json.dumps(data))
    rc, out, err = run("validate-feature", "E", "--verdict", _feature(ws, "po"))
    assert rc == 0 and out["recorded"] == ["E-1", "E-2"], err


def test_ac7_feature_gate_targets_an_epic(tmp_path, run):
    ws = make_f(tmp_path, run, status="spec_validated", gate="feature")
    rc, _, err = run("validate-feature", "E-1", "--verdict", _feature(ws, "po"))
    assert rc == 1 and "epic" in json.loads(err)["error"]


def test_ac7_role_is_required(tmp_path, run):
    ws = make_f(tmp_path, run, status="spec_validated", gate="feature")
    vrel = "E/review-feature-verdict.md"
    (ws / vrel).write_text(verdict_text(gate="feature", target="E", review="E/review-feature.md"))
    rc, _, err = run("validate-feature", "E", "--verdict", vrel)
    assert rc == 1 and "role" in json.loads(err)["error"]


# --- proportion: the process level (row of decisions.md) -------------------------------------------------------

def _level(ws: Path, level: str, header: str = "| # | Décision | Choix | Source |",
           decision: str = "Niveau de process") -> None:
    (ws / "E" / "decisions.md").write_text(
        f"# E — décisions\n\n{header}\n|---|---|---|---|\n| D1 | Nouvelle page autonome | oui | PO |\n"
        f"| D2 | {decision} | {level} | Harry, confirmé par le PO |\n")


def make_light(tmp_path, run) -> Path:
    ws = make_f(tmp_path, run, status="spec_tech", gate="feature")
    _level(ws, "allégé")
    return ws


H = "| # | Décision | Choix | Source |\n|---|---|---|---|\n"


@pytest.mark.parametrize("text,expected", [
    ("", "standard"),
    (H + "| D1 | Niveau de process | allégé | PO |", "allégé"),
    (H + "| D1 | **Niveau de process** | `Renforcé` | PO |", "renforcé"),
    (H + "| D1 | niveau de process | allege | PO |", "allégé"),
    (H + "| D1 | Niveau de process | renforce | PO |", "renforcé"),
    (H + "| D1 | Niveau de process | Standard | PO |", "standard"),
    ("| # | Source | Choix | Décision |\n|---|---|---|---|\n| D1 | PO | allégé | Niveau de process |", "allégé"),
    # the level only moves up on its own: the last row wins
    (H + "| D1 | Niveau de process | allégé | Harry |\n| D4 | Niveau de process | standard | auth touchée |",
     "standard"),
    (H + "| D1 | Niveau de process | minuscule | PO |", "standard"),
    (H + "| D1 | Niveau de la page | allégé | PO |", "standard"),
    # a decision log written before the rename keeps its meaning
    (H + "| D1 | Taille de la feature | triviale | PO |", "allégé"),
    (H + "| D1 | **Taille de la feature** | `Risquée` | PO |", "renforcé"),
    (H + "| D1 | Taille de la feature | standard | PO |", "standard"),
    (H + "| D1 | Taille de la feature | triviale | Harry |\n| D2 | Niveau de process | renforcé | diff |", "renforcé"),
])
def test_process_level_is_read_from_the_decision_log(text, expected):
    assert gates.parse_process_level(text) == expected
    assert gates.parse_feature_size(text) == expected   # former name, same function


def test_process_level_defaults_to_standard_without_a_decision_log(tmp_path):
    assert gates.process_level(tmp_path, "E") == "standard"
    assert gates.feature_size(tmp_path, "E") == "standard"


def test_levels_are_ordered_and_former_constants_still_resolve():
    assert gates.LEVELS == ("allégé", "standard", "renforcé")
    assert [gates.level_rank(lv) for lv in gates.LEVELS] == [0, 1, 2]
    assert gates.level_rank("inconnu") == 1
    assert gates.TRIVIAL == gates.LIGHT == "allégé" and gates.SIZES == gates.LEVELS
    assert gates.DEFAULT_SIZE == gates.DEFAULT_LEVEL == "standard"


def test_raise_process_level_appends_a_row_that_wins(tmp_path):
    (tmp_path / "E").mkdir()
    _level(tmp_path, "allégé")
    row = gates.raise_process_level(tmp_path, "E", "standard", "relevé | diff")
    assert row == "| D3 | Niveau de process | standard | relevé / diff |"
    text = (tmp_path / "E" / "decisions.md").read_text()
    assert text.splitlines()[-1] == row and gates.process_level(tmp_path, "E") == "standard"
    with pytest.raises(ValueError):
        gates.raise_process_level(tmp_path, "E", "risquée", "x")


def test_raise_process_level_creates_the_log_and_follows_a_reordered_header(tmp_path):
    gates.raise_process_level(tmp_path, "N", "renforcé", "diff")
    assert gates.process_level(tmp_path, "N") == "renforcé"
    assert (tmp_path / "N" / "decisions.md").read_text().startswith("# N — décisions\n\n| # | Décision |")
    (tmp_path / "R").mkdir()
    (tmp_path / "R" / "decisions.md").write_text(
        "# R\n\n| # | Source | Choix | Décision |\n|---|---|---|---|\n| D7 | PO | allégé | Niveau de process |\n"
        "\nUne note sous le tableau.\n")
    row = gates.raise_process_level(tmp_path, "R", "standard", "diff")
    text = (tmp_path / "R" / "decisions.md").read_text()
    assert row == "| D8 | diff | standard | Niveau de process |"
    assert text.index(row) < text.index("Une note") and gates.process_level(tmp_path, "R") == "standard"


def test_with_process_level_is_the_pure_form_of_the_raise(tmp_path):
    text, row = gates.with_process_level("", "P", "standard", "diff")
    assert row == "| D1 | Niveau de process | standard | diff |"
    assert gates.parse_process_level(text) == "standard" and text.startswith("# P — décisions\n")
    again, row2 = gates.with_process_level(text, "P", "renforcé", "auth")
    assert row2.startswith("| D2 |") and gates.parse_process_level(again) == "renforcé"
    with pytest.raises(ValueError):
        gates.with_process_level("", "P", "triviale", "x")
    gates.raise_process_level(tmp_path, "P", "standard", "diff")
    assert (tmp_path / "P" / "decisions.md").read_text() == text  # the file holds the same text


def test_light_feature_one_creator_verdict_from_spec_tech(tmp_path, run):
    ws = make_light(tmp_path, run)
    rc, out, err = run("validate-feature", "E", "--verdict", _feature(ws, "createur"))
    assert rc == 0, err
    assert out["advanced"] == ["E-1", "E-2"] and out["waiting"] == []
    assert set(out["verdicts"]) == {"createur"}
    assert status_of(run, "E-1", ws) == "feature_validated"
    tags = sorted(i.text.split("]")[0] + "]" for i in PostMortemStore(ws).list(kind="debt"))
    assert tags == ["[feature E createur M1]", "[feature E createur m1]"]


def test_former_triviale_row_still_takes_the_light_path(tmp_path, run):
    ws = make_f(tmp_path, run, status="spec_tech", gate="feature")
    _level(ws, "triviale", decision="Taille de la feature")
    rc, out, err = run("validate-feature", "E", "--verdict", _feature(ws, "createur"))
    assert rc == 0, err
    assert set(out["verdicts"]) == {"createur"}


def test_light_feature_refuses_the_po_and_techlead_verdicts(tmp_path, run):
    ws = make_light(tmp_path, run)
    rc, _, err = run("validate-feature", "E", "--verdict", _feature(ws, "po"))
    assert rc == 1
    msg = json.loads(err)["error"]
    assert "createur" in msg and "allégé" in msg


def test_standard_feature_refuses_a_creator_verdict_and_stories_in_spec_tech(tmp_path, run):
    ws = make_f(tmp_path, run, status="spec_validated", gate="feature")
    rc, _, err = run("validate-feature", "E", "--verdict", _feature(ws, "createur"))
    assert rc == 1 and "po, techlead" in json.loads(err)["error"]
    ws2 = make_f(tmp_path / "w2", run, status="spec_tech", gate="feature")
    rc, _, err = run("validate-feature", "E", "--verdict", _feature(ws2, "po"), ws=ws2)
    assert rc == 1 and "spec_validated" in json.loads(err)["error"]


@pytest.mark.parametrize("level", ["renforcé", "standard"])
def test_non_light_levels_keep_the_two_roles(tmp_path, run, level):
    ws = make_f(tmp_path, run, status="spec_validated", gate="feature")
    _level(ws, level)
    rc, _, err = run("validate-feature", "E", "--verdict", _feature(ws, "createur"))
    assert rc == 1 and "po, techlead" in json.loads(err)["error"]


def test_raising_the_level_brings_back_the_two_roles(tmp_path, run):
    ws = make_light(tmp_path, run)
    _level(ws, "standard")
    rc, _, err = run("validate-feature", "E", "--verdict", _feature(ws, "createur"))
    # back on the standard path: the story gates are due again, before any role is even considered
    assert rc == 1 and "spec_validated first" in json.loads(err)["error"]


def test_status_names_the_light_path_and_the_level(tmp_path, run):
    make_light(tmp_path, run)
    rc, out, _ = run("status", "E")
    assert rc == 0
    assert all("process allégé" in t["awaiting"] and "créateur" in t["awaiting"] for t in out["tickets"])
    assert out["process_level"] == "allégé"


def test_status_level_defaults_to_standard(tmp_path, run):
    make_f(tmp_path, run)
    rc, out, _ = run("status", "E")
    assert rc == 0 and out["process_level"] == "standard"


def test_ignored_is_a_final_decision_without_debt_nor_reason(tmp_path, run):
    ws = make_f(tmp_path, run)
    vrel = "E/review-spec-func-verdict.md"
    decisions = {"B1": ("applied", ""), "M1": ("Ignorer — disproportionné", ""),
                 "m1": ("ignorer", ""), "S1": ("ignored", "")}
    (ws / vrel).write_text(verdict_text(decisions=decisions, outcome="validated"))
    rc, out, err = run("validate-spec-func", "E", "--verdict", vrel)
    assert rc == 0, err
    assert out["advanced"] == ["E-1", "E-2"] and out["debt"] == []
    parsed = gates.verdict_decisions((ws / vrel).read_text())
    assert {d for d, _ in parsed.values()} == {"applied", "ignored"}


# --- AC10: status hints ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("status,command", [("spec_func", "validate-spec-func"),
                                            ("spec_tech", "validate-spec-tech"),
                                            ("spec_validated", "validate-feature")])
def test_ac10_status_awaiting_names_the_gate(tmp_path, run, status, command):
    make_f(tmp_path, run, status=status)
    rc, out, _ = run("status", "E-1")
    assert rc == 0 and command in out["tickets"][0]["awaiting"]


def test_review_findings_command_feeds_the_verdict_from_what_the_gate_reads(tmp_path, run):
    """The verdict and the gate are two readers of one document; retyping the ids lets them diverge.
    Measured once: a review stating 47 findings as sections showed the gate none, and the verdict that
    decided them all came back as "unknown findings"."""
    ws = make_f(tmp_path, run)
    rc, out, err = run("review-findings", "E/review-spec-func.md")
    assert rc == 0, err
    assert out["count"] == len(out["findings"]) > 0
    assert {f["id"] for f in out["findings"]} == set(gates.review_findings(
        (ws / "E" / "review-spec-func.md").read_text()))
    assert out["version"] == "1"
    assert {f["severity"] for f in out["findings"]} <= {"bloquant", "majeur", "mineur", "suggestion"}

    # A review whose findings are sections yields none: the command says zero rather than inventing ids.
    review = ws / "E" / "review-spec-func.md"
    review.write_text(review.read_text().split("## Constats", 1)[0]
                      + "## Constats\n\n### B1 — en section\n\npreuve.\n")
    rc, out, err = run("review-findings", "E/review-spec-func.md")
    assert rc == 0 and out["count"] == 0, err

    rc, out, err = run("review-findings", "E/absente.md")
    assert rc == 1 and json.loads(err)["code"] == "review_not_found"


def test_check_reports_on_content_before_a_signature_exists(tmp_path, run):
    """The gate's checks are ordered and the signature comes first, so a draft was refused at
    `not_signed` and never reached what was missing: one had to sign to learn it. `--check` answers
    that question at the moment it is asked, and writes nothing."""
    ws = make_f(tmp_path, run)
    vpath = ws / "E" / "review-spec-func-verdict.md"
    rel = str(vpath.relative_to(ws))

    # A draft whose content is complete: refused for its signature, accepted by --check.
    vpath.write_text(verdict_text(status="draft"))
    rc, _, err = run("validate-spec-func", "E", "--verdict", rel)
    assert rc == 1 and json.loads(err)["code"] == "not_signed"

    before = snapshot(ws)
    rc, out, err = run("validate-spec-func", "E", "--verdict", rel, "--check")
    assert rc == 0, err
    assert out["check"] == "ok" and out["verdicts"][0]["decisions"] == len(DECISIONS)
    # The status stays draft: a check never signs, and never pretends the verdict is signed.
    assert "status: draft" in vpath.read_text()
    assert snapshot(ws) == before, "un check n'écrit rien"
    assert status_of(run, "E-1", ws) == "spec_func", "un check ne fait avancer personne"

    # A draft missing a decision is caught by --check, which is the whole point.
    decisions = {k: v for k, v in DECISIONS.items() if k != "M1"}
    vpath.write_text(verdict_text(status="draft", decisions=decisions))
    rc, _, err = run("validate-spec-func", "E", "--verdict", rel, "--check")
    assert rc == 1 and json.loads(err)["code"] == "undecided" and "M1" in err
