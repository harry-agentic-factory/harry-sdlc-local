"""The review that executes: every criterion of the reviewed spec is played, and a `vert` becomes a finding.

Fixture: epic SAMPLE-EXEC, stories SAMPLE-EXEC-1..2, and a review of the technical gate whose
`## Must-validate joués` table each test builds row by row. Nothing here names a real person or a real
project -- the engine repository is public, and the control that proves it lives in `test_lot_gap.py`,
which reads this file.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from sdlc import gates
from test_gates import run, snapshot, verdict_text  # noqa: F401 -- shared fixtures and `run`

REPO = Path(__file__).resolve().parents[2]

EPIC = "SAMPLE-EXEC"
STORIES = ("SAMPLE-EXEC-1", "SAMPLE-EXEC-2")
FINDINGS = (("B2", "bloquant"), ("M4", "majeur"), ("m2", "mineur"))
SECTION = "## Must-validate joués"

# The three files of the engine that carry the normative example (AC12).
NORMATIVE = ("claude/agents/harry-archi.md", "claude/commands/validate-spec-func.md",
             "claude/commands/validate-spec-tech.md")

# The word a refusal must carry, per state (J9): without a fixed vocabulary the assertion is invented.
RULE_WORD = {"rouge": "preuve", "vert": "constat", "vert attendu": "justification", "non jouable": "raison"}

REFUSED = "criterion_proves_nothing"


# --- fixture ------------------------------------------------------------------------------------------------

def make_epic(ws: Path, run, status="spec_tech") -> Path:
    run("create-epic", EPIC, "Demo", ws=ws)
    for sid in STORIES:
        run("create-ticket", EPIC, sid, "story", ws=ws)
        for st in {"spec_func": ["spec_func"], "spec_tech": ["spec_tech"],
                   "spec_validated": ["spec_tech", "spec_validated"]}[status]:
            rc, _, err = run("set-status", sid, st, ws=ws)
            assert rc == 0, err
    return ws


def findings_table(findings) -> str:
    head = ("| # | Gravité | Constat | Preuve | Recommandation | Consensus |\n"
            "|---|---|---|---|---|---|\n")
    return head + "".join(f"| {fid} | {sev} | un constat | code.py:1 | corriger | 0.9 |\n"
                          for fid, sev in findings)


def played_table(rows) -> str:
    head = "| Critère | Comment il a été joué | État | Preuve |\n|---|---|---|---|\n"
    return head + "".join(r.strip() + "\n" if isinstance(r, str) else "| " + " | ".join(r) + " |\n"
                          for r in rows)


def review_text(rows, *, gate="spec_tech", target=STORIES[0], version="1", findings=FINDINGS,
                targeted=()) -> str:
    parts = [f"---\nkind: review\ngate: {gate}\ntarget: {target}\nversion: {version}\n"
             f"reviewer: harry-archi\ndate: 2026-12-22\n---\n# {target} — revue\n"]
    if targeted:
        parts.append(f"\n## Revue ciblée v{version} — 2026-12-22\n\n{findings_table(targeted)}")
    parts.append("\n## Synthèse\n\nRecommandation : validated.\n")
    if rows is not None:
        parts.append(f"\n{SECTION}\n\n{played_table(rows)}")
    parts.append(f"\n## Constats\n\n{findings_table(findings)}")
    parts.append("\n## Sources\n\n- le code, à son état courant\n")
    return "".join(parts)


def prepare(ws: Path, rows, *, gate="spec_tech", story=STORIES[0], version="1", findings=FINDINGS,
            targeted=()) -> list[str]:
    """Write the review and its signed verdict; return the argv of the gate."""
    g = gates.GATES[gate]
    rrel = f"{EPIC}/stories/{story}/{g.review_file}"
    vrel = f"{EPIC}/stories/{story}/review-{gate}-verdict.md"
    (ws / rrel).write_text(review_text(rows, gate=gate, target=story, version=version, findings=findings,
                                       targeted=targeted))
    (ws / vrel).write_text(verdict_text(gate=gate, target=story, review=rrel, outcome="validated",
                                        decisions={fid: ("applied", "") for fid, _ in (*targeted, *findings)},
                                        review_version=version))
    return [g.command, story, "--verdict", vrel]


def play(ws: Path, run, rows, **kw):
    """Run the gate and, on a refusal, prove it wrote nothing -- the control sits before any write (J7)."""
    argv = prepare(ws, rows, **kw)
    before = snapshot(ws)
    rc, out, err = run(*argv, ws=ws)
    if rc != 0:
        assert snapshot(ws) == before, "a refused gate writes nothing"
    return rc, out, err


def status_of(run, sid, ws) -> str:
    return run("get", sid, ws=ws)[1]["status"]


def refusal(err) -> dict:
    assert err.strip(), "a refusal was expected, and the gate said nothing"
    return json.loads(err)


# --- AC1, AC3, AC4, AC5, AC6, AC10: one row, one verdict ------------------------------------------------------

CASES = [
    # AC1 -- a `vert` with nothing behind it
    (("AC7", "`pytest -k x`", "vert", "—"), REFUSED, "AC7"),
    # AC2 -- the same line, carried by a finding of the review
    (("AC7", "`pytest -k x`", "vert", "**M4** — `200` déjà rendu avant la story"), None, ""),
    # AC3 -- the link is nominal, not a count: as many findings as verts, and still refused
    (("AC7", "`pytest -k x`", "vert", "**M9**"), REFUSED, "M9"),
    # AC4 -- severity comes from the letter of the id, never from the text of the findings table
    (("AC7", "`pytest -k x`", "vert", "**m2** — annoncé majeur dans la table"), REFUSED, "m2"),
    (("AC7", "`pytest -k x`", "vert", "**B2** — le seul critère du comportement"), None, ""),
    (("AC7", "`pytest -k x`", "vert", "**H1** — ajout humain du verdict"), REFUSED, "H1"),
    # AC5 -- `non jouable` states its reason
    (("AC9", "—", "non jouable", ""), REFUSED, "AC9"),
    (("AC9", "—", "non jouable", "la route n'existe pas ; jouable plus tard"), None, ""),
    # AC6 -- `rouge` states its proof
    (("AC3", "`pytest -k y`", "rouge", ""), REFUSED, "AC3"),
    (("AC3", "`pytest -k y`", "rouge", "1 échec, verbe inconnu"), None, ""),
    # AC10 -- `vert attendu` states a command and a figure, read case- and space-insensitively
    (("AC9", "`pytest`", "vert attendu", "non-régression : 1126 verts sur 1128, garde `bad_state`"), None, ""),
    (("AC9", "`pytest`", "vert attendu", ""), REFUSED, "AC9"),
    (("AC9", "`pytest`", "vert attendu", "non-régression, cf. `pytest -k test_12`"), REFUSED, "AC9"),
    (("AC9", "`pytest`", "Vert Attendu", "1126 verts sur 1128, avec `pytest`"), None, ""),
    (("AC9", "`pytest`", "vert  attendu", "1126 verts sur 1128, avec `pytest`"), None, ""),
    # any other label is refused rather than guessed
    (("AC9", "`pytest`", "orange", "à peu près"), REFUSED, "AC9"),
]


@pytest.mark.parametrize("row, code, named", CASES,
                         ids=[f"{i}-{r[2].replace(' ', '_')}" for i, (r, _, _) in enumerate(CASES)])
def test_a_row_is_accepted_or_refused_on_its_code(tmp_path, run, row, code, named):
    ws = make_epic(tmp_path, run)
    rc, _, err = play(ws, run, [row])
    if code is None:
        assert rc == 0, err
        assert status_of(run, STORIES[0], ws) == "spec_validated"
        return
    e = refusal(err)
    assert rc == 1 and e["code"] == code, e
    assert named in e["error"], e["error"]
    assert status_of(run, STORIES[0], ws) == "spec_tech", "a refused gate advances nothing"


def test_ac2_a_carried_vert_records_the_gate(tmp_path, run):
    ws = make_epic(tmp_path, run)
    rc, out, err = play(ws, run, [("AC7", "`pytest -k x`", "vert", "**M4** — déjà vert avant la story")])
    assert rc == 0, err
    assert out["advanced"] == [STORIES[0]]
    journal = (ws / EPIC / "stories" / STORIES[0] / "journal.md").read_text()
    assert len(journal.split("\n## ")) == 2, "one new journal entry"
    assert "spec_tech -> spec_validated" in journal


def test_ac4_the_message_asks_for_a_severity_of_M_or_B(tmp_path, run):
    ws = make_epic(tmp_path, run)
    rc, _, err = play(ws, run, [("AC7", "`pytest -k x`", "vert", "**m2**")])
    message = refusal(err)["error"]
    assert rc == 1 and "m2" in message and "M" in message and "B" in message, message


@pytest.mark.parametrize("row", [("AC9", "—", "non jouable", "la route n'existe pas"),
                                 ("AC9", "`pytest`", "vert attendu", "1126 verts sur 1128, `bad_state`")])
def test_ac5_and_ac10_fabricate_no_finding(tmp_path, run, row):
    """Legitimate states, not defects: the verdict decides exactly the set it decided without the line."""
    red = ("AC3", "`pytest`", "rouge", "1 échec")
    ws = make_epic(tmp_path, run)
    prepare(ws, [red])
    reference = gates.review_findings(
        (ws / EPIC / "stories" / STORIES[0] / "review-spec-tech.md").read_text())
    rc, _, err = play(ws, run, [red, row])
    assert rc == 0, err
    text = (ws / EPIC / "stories" / STORIES[0] / "review-spec-tech.md").read_text()
    assert gates.review_findings(text) == reference, "the extra line fabricates no finding"


# --- J9: the one test that asserts the message ----------------------------------------------------------------

def test_a_refusal_names_the_criterion_and_the_rule_it_broke(tmp_path, run):
    """Exempt, and alone, from the "assert the code, not the message" rule: without it J9 has no check."""
    ws = make_epic(tmp_path, run)
    for state, word in RULE_WORD.items():
        rc, _, err = play(ws, run, [("AC4", "`pytest`", state, "")])
        e = refusal(err)
        assert rc == 1 and e["code"] == REFUSED, (state, e)
        assert "AC4" in e["error"] and word in e["error"], (state, e["error"])


# --- AC7: a review without the section stays valid ------------------------------------------------------------

def test_ac7_a_review_without_the_section_passes(tmp_path, run):
    ws = make_epic(tmp_path, run)
    rc, _, err = play(ws, run, None)
    assert rc == 0, err
    assert status_of(run, STORIES[0], ws) == "spec_validated"


def test_ac7_the_gate_tests_and_their_fixtures_are_untouched():
    """Backwards compatibility is an assertion on the diff, not a feeling."""
    diff = subprocess.run(["git", "-C", str(REPO), "diff", "--name-only", "origin/main...HEAD"],
                          capture_output=True, text=True, check=True).stdout.splitlines()
    assert diff, "denominator: an empty diff would make this control say nothing"
    for kept in ("tooling/tests/test_gates.py", "tooling/tests/test_gate_roles.py",
                 "tooling/tests/fixtures/gate_roles/review-feature.md"):
        assert kept not in diff, f"{kept} must not change: {diff}"


# --- AC8: the feature gate reviews no criterion ---------------------------------------------------------------

def test_ac8_the_same_table_passes_the_feature_gate_and_is_refused_by_a_spec_gate(tmp_path, run):
    rows = [("AC7", "`pytest -k x`", "vert", "—")]
    ws = make_epic(tmp_path, run, status="spec_validated")
    rc, _, err = run("lot", "create", EPIC, "LOT-1", "--stories", ",".join(STORIES), ws=ws)
    assert rc == 0, err
    g = gates.GATES["feature"]
    (ws / EPIC / g.review_file).write_text(review_text(rows, gate="feature", target=EPIC))
    argv = [g.command, EPIC]
    for role in g.roles:
        vrel = f"{EPIC}/review-feature-verdict-{role}.md"
        (ws / vrel).write_text(verdict_text(gate="feature", target=EPIC, review=f"{EPIC}/{g.review_file}",
                                            outcome="validated", role=role,
                                            decisions={fid: ("applied", "") for fid, _ in FINDINGS}))
        argv += ["--verdict", vrel]
    rc, out, err = run(*argv, "--lot", "LOT-1", ws=ws)
    assert rc == 0, err
    assert sorted(out["advanced"]) == sorted(STORIES)
    for sid in STORIES:
        assert status_of(run, sid, ws) == "feature_validated"

    ws2 = make_epic(tmp_path / "w2", run)
    rc, _, err = play(ws2, run, rows)
    assert rc == 1 and refusal(err)["code"] == REFUSED, err


# --- AC9: the criterion that was already green ----------------------------------------------------------------

def test_ac9_the_already_green_criterion_costs_a_finding(tmp_path, run):
    """Same review, same findings; only the `## Must-validate joués` line differs."""
    how = "`GET /v1/me` avec le jeton de recette"
    ws = make_epic(tmp_path, run)
    rc, _, err = play(ws, run, [("AC8", how, "vert", "**M4** — `200` rendu avant la story")])
    assert rc == 0, err
    ws2 = make_epic(tmp_path / "w2", run)
    rc, _, err = play(ws2, run, [("AC8", how, "vert", "`200` rendu avant la story")])
    assert rc == 1 and refusal(err)["code"] == REFUSED, err


# --- AC10: the contradiction the fourth state resolves ---------------------------------------------------------

NON_REGRESSION = [("AC11", "la suite de gates existante", "vert attendu",
                   "`pytest tooling/tests` : 1126 verts sur 1128, le même résultat qu'à la base"),
                  ("AC12", "le grep d'hygiène", "vert attendu", "`grep -c` rend 0 aujourd'hui, le témoin 1")]


def test_ac10_two_real_non_regression_criteria_pass_as_vert_attendu(tmp_path, run):
    ws = make_epic(tmp_path, run)
    rc, _, err = play(ws, run, NON_REGRESSION)
    assert rc == 0, err


def test_ac10_the_same_two_declared_vert_would_cost_two_findings(tmp_path, run):
    ws = make_epic(tmp_path, run)
    rc, _, err = play(ws, run, [(cid, how, "vert", proof) for cid, how, _, proof in NON_REGRESSION])
    assert rc == 1 and refusal(err)["code"] == REFUSED, err


def test_ac10_a_criterion_that_is_red_before_cannot_hide_as_vert_attendu(tmp_path, run):
    """The inverse control: without it, `vert attendu` becomes the box for what was never played."""
    ws = make_epic(tmp_path, run)
    rc, _, err = play(ws, run, [("AC6", "—", "vert attendu", "non-régression")])
    assert rc == 1 and refusal(err)["code"] == REFUSED, err


# --- AC11: the instructions live where the agents read them -----------------------------------------------------

@pytest.mark.parametrize("rel", NORMATIVE)
def test_ac11_the_section_and_its_four_states_are_written_for_the_agents(rel):
    text = (REPO / rel).read_text()
    assert text.count("Must-validate joués") >= 1, rel
    for state in RULE_WORD:
        assert state in text, (rel, state)


def test_ac11_the_section_takes_its_place_in_the_fixed_order():
    text = (REPO / "claude" / "agents" / "harry-archi.md").read_text()
    headings = ("## Synthèse", SECTION, "## Constats")
    assert all(h in text for h in headings), headings
    order = [text.index(h) for h in headings]
    assert order == sorted(order), order


# --- AC12: the normative example passes the control it illustrates ----------------------------------------------

_EXAMPLE_ROW = re.compile(r"^\s*(\|\s*AC\d+\s*\|.*\|)\s*$", re.M)


@pytest.mark.parametrize("rel", NORMATIVE)
def test_ac12_the_normative_example_passes_its_own_control(tmp_path, run, rel):
    rows = _EXAMPLE_ROW.findall((REPO / rel).read_text())
    assert len(rows) == 4, f"{rel}: 4 rows expected, got {len(rows)}"
    parsed = gates.played_criteria(review_text(rows))
    assert len(parsed) == 4 and [c.state for c in parsed].count("vert") == 1, parsed
    ws = make_epic(tmp_path, run)
    rc, _, err = play(ws, run, rows)
    assert rc == 0, f"{rel}: {err}"


# --- AC13: a targeted review replays its criteria, it does not inherit them --------------------------------------

V1 = (("M4", "majeur"), ("m2", "mineur"))
V2 = (("M9", "majeur"),)


def test_ac13_a_table_copied_from_the_previous_round_is_refused(tmp_path, run):
    ws = make_epic(tmp_path, run)
    rc, _, err = play(ws, run, [("AC7", "`pytest -k x`", "vert", "**M4** — constat de la ronde précédente")],
                      version="2", findings=V1, targeted=V2)
    e = refusal(err)
    assert rc == 1 and e["code"] == REFUSED, e
    assert "AC7" in e["error"], e["error"]


def test_ac13_a_replayed_table_passes(tmp_path, run):
    ws = make_epic(tmp_path, run)
    rc, _, err = play(ws, run, [("AC7", "`pytest -k x`", "vert", "**M9** — rejoué contre le code courant")],
                      version="2", findings=V1, targeted=V2)
    assert rc == 0, err


def test_ac13_the_two_rounds_share_no_finding_id():
    assert {fid for fid, _ in V1} & {fid for fid, _ in V2} == set(), "ids are never reused"
