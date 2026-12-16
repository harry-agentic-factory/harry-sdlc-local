"""`sdlc brain init` and `sdlc brain score`: the v2 skeleton and the deterministic score (deterministic-v1)."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from sdlc.brain.gitio import BrainError
from sdlc.brain.init import init
from sdlc.brain.lint import lint
from sdlc.brain.quality import brain_quality
from sdlc.brain.score import score
from sdlc.brain.template import PROJECT_NOTES


def _commit(root: Path) -> None:
    env = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", *env, "-C", str(root), "add", "-A"], check=True)
    subprocess.run(["git", *env, "-C", str(root), "commit", "-qm", "brain"], check=True)


def test_init_refuses_a_non_empty_folder(tmp_path):
    (tmp_path / "x.md").write_text("x", encoding="utf-8")
    with pytest.raises(BrainError) as err:
        init(tmp_path)
    assert err.value.code == "out_not_empty"


def test_init_writes_every_expected_note_and_lints_clean(tmp_path):
    out = tmp_path / "brain"
    res = init(out, ["export-api", "Export API"])
    for spec in PROJECT_NOTES:
        assert (out / spec.path).is_file()
    assert (out / "per-repo/export-api.md").is_file() and (out / "per-repo/export-api-2.md").is_file()
    assert "00_inbox/" in (out / "brain-map.yaml").read_text(encoding="utf-8")
    _commit(out)
    assert lint(out)["errors"] == []
    assert res["notes"] == len(PROJECT_NOTES) + 2 + 2  # + per-repo notes + _questions + _sources


def test_skeleton_has_every_section_but_answers_nothing(tmp_path):
    out = tmp_path / "brain"
    init(out, ["api"])
    _commit(out)
    res = score(out)
    assert res["method"] == "deterministic-v1"
    assert res["notes"]["present"] == res["notes"]["expected"]
    # structure is there (sections 1.0), no question answered (0.0) -> about half
    assert 0.4 < res["score"] < 0.6
    gap_paths = {g["path"] for g in res["gaps"]}
    assert "functional/overview.md" in gap_paths and "per-repo/api.md" in gap_paths


def test_an_answered_note_scores_higher_and_leaves_the_gaps():
    question = "Quel problème le produit résout-il, et pour qui ?"
    filled = ("---\ncategory: produit\n---\n# Vue d'ensemble\n\n## Résumé\nExport des commandes vers les "
              "partenaires.\n\n## " + question + "\nLes partenaires reçoivent chaque nuit leurs commandes en CSV.\n\n"
              "## Quelles sont ses grandes capacités ?\nExport planifié, relance manuelle, historique des envois.\n\n"
              "## Sources\n- `export-api/README.md`\n\n## Questions ouvertes\n- Aucune.\n")
    empty = brain_quality({})["score"]
    with_note = brain_quality({"functional/overview.md": filled})
    assert with_note["score"] > empty
    assert with_note["by_note"]["functional/overview.md"] > 0.8


def test_score_reads_the_commit_not_the_working_copy(tmp_path):
    out = tmp_path / "brain"
    init(out)
    _commit(out)
    before = score(out)["score"]
    (out / "README.md").write_text("changed, not committed", encoding="utf-8")
    assert score(out)["score"] == before


def test_missing_required_note_is_a_gap(tmp_path):
    out = tmp_path / "brain"
    out.mkdir()
    (out / "README.md").write_text("---\ncategory: usage\n---\n# Carte\n", encoding="utf-8")
    _commit(out)
    gaps = {g["path"]: g for g in score(out)["gaps"]}
    assert gaps["functional/overview.md"]["missing"] == "note"


# --- judge / grade: relevance, correctness, fidelity (the judge is the Claude session) -------------

import json as _json

from sdlc.brain.evaluate import grade as _grade
from sdlc.brain.evaluate import judge as _judge

_OVERVIEW = ("---\ncategory: produit\n---\n# Vue d'ensemble\n\n## Résumé\nExport des commandes.\n\n"
             "## Quel problème le produit résout-il, et pour qui ?\nLes partenaires reçoivent leurs commandes "
             "en CSV, voir `README.md`.\n\n## Sources\n- `README.md`\n\n## Questions ouvertes\n- Aucune.\n")


def _brain_with_overview(tmp_path):
    out = tmp_path / "brain"
    init(out, ["api"])
    (out / "functional/overview.md").write_text(_OVERVIEW, encoding="utf-8")
    _commit(out)
    return out


def test_judge_gives_one_prompt_per_present_note(tmp_path):
    out = _brain_with_overview(tmp_path)
    res = _judge(out)
    paths = {n["path"]: n for n in res["notes"]}
    assert "functional/overview.md" in paths and paths["functional/overview.md"]["prompt"]
    assert "answered" in res["system"]


def test_answered_needs_an_existing_evidence_file(tmp_path):
    # with --code, an evidence file found neither in the brain nor in the code backs nothing
    out = _brain_with_overview(tmp_path)
    verdict = {"functional/overview.md": {"questions": [
        {"id": "overview.purpose", "state": "answered", "evidence": ["README.md"]},
        {"id": "overview.capabilities", "state": "answered", "evidence": ["nowhere.md"]}]}}
    j = tmp_path / "j.json"
    j.write_text(_json.dumps(verdict), encoding="utf-8")
    (tmp_path / "code").mkdir()
    note = _grade(out, judgments=j, code=[tmp_path / "code"])["relevance"]["by_note"]["functional/overview.md"]
    assert note["graded_by"] == "llm" and note["answered"] == 1 and note["partial"] == 1


def test_without_verdict_rules_are_capped_at_partial(tmp_path):
    out = _brain_with_overview(tmp_path)
    note = _grade(out)["relevance"]["by_note"]["functional/overview.md"]
    assert note["graded_by"] == "rules" and note["answered"] == 0


def test_correctness_and_fidelity(tmp_path):
    out = _brain_with_overview(tmp_path)
    a = tmp_path / "a.json"
    a.write_text(_json.dumps([{"id": "Q1", "status": "juste-sourcee"}, {"id": "Q2", "status": "fausse",
                                                                       "cause": "note périmée"}]), encoding="utf-8")
    c = tmp_path / "c.json"
    c.write_text(_json.dumps([{"note": "functional/overview.md", "file": "README.md", "claim": "CSV",
                               "supported": True},
                              {"note": "functional/overview.md", "file": "README.md", "claim": "nuit",
                               "supported": False}]), encoding="utf-8")
    res = _grade(out, answers=a, citations=c)
    assert res["correctness"]["score"] == 0.5 and res["correctness"]["failed"][0]["id"] == "Q2"
    assert res["fidelity"]["score"] == 0.5 and res["fidelity"]["unsupported"][0]["claim"] == "nuit"


def test_unknown_answer_status_is_refused(tmp_path):
    out = _brain_with_overview(tmp_path)
    a = tmp_path / "a.json"
    a.write_text(_json.dumps([{"id": "Q1", "status": "ok"}]), encoding="utf-8")
    with pytest.raises(BrainError) as err:
        _grade(out, answers=a)
    assert err.value.code == "verdicts_invalid"


# --- convert: the engine installs its own document readers (here: never, --no-setup) ------------

def test_convert_without_setup_uses_builtin_readers(tmp_path, monkeypatch):
    import zipfile
    from sdlc.brain.convert import SCRIPT, convert
    assert SCRIPT.exists()
    src = tmp_path / "in"
    src.mkdir()
    (src / "notes.md").write_text("# Titre\n\ntexte", encoding="utf-8")
    (src / "rows.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    monkeypatch.setenv("HARRY_SDLC_TOOLS", str(tmp_path / "tools"))
    res = convert([str(src), "--out", str(tmp_path / "cache")], no_setup=True)
    assert res["exit"] == 0 and res["setup"] == "skipped"
    inventory = (tmp_path / "cache" / "inventory.md").read_text(encoding="utf-8")
    assert "in/notes.md" in inventory and "in/rows.csv" in inventory
    assert not (tmp_path / "tools").exists()
