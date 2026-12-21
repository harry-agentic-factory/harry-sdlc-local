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


# ---- cited files: the platform's rule (`make_exists`), one brain one score ---------------------------------
def _code_tree(tmp_path: Path) -> Path:
    parent = tmp_path / "src"
    for rel in ("api/src/app.py", "api/.github/workflows/ci.yml", "api/.gitlab-ci.yml",
                "api/node_modules/dep/index.js", "ui/src/main.tsx"):
        f = parent / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("x\n", encoding="utf-8")
    return parent


@pytest.mark.parametrize("cited", [
    "api/src/app.py",               # <repo>/<path>
    "src/app.py",                   # path inside a repo
    "./src/app.py",
    "app.py",                       # bare name, anywhere
    ".github/workflows/ci.yml",     # lstrip("./") used to turn this into github/...
    "api/.gitlab-ci.yml",
])
def test_a_cited_file_is_found_in_every_form_the_platform_accepts(tmp_path, cited):
    from sdlc.brain.score import _exists
    parent = _code_tree(tmp_path)
    for roots in ([parent / "api", parent / "ui"], [parent]):   # one folder per repo, or their parent
        assert _exists(set(), roots)(cited) is True, (cited, roots)


@pytest.mark.parametrize("cited", ["src/nowhere.py", "github/workflows/ci.yml", "dep/index.js"])
def test_a_missing_file_stays_missing(tmp_path, cited):
    from sdlc.brain.score import _exists
    parent = _code_tree(tmp_path)
    assert _exists(set(), [parent / "api", parent / "ui"])(cited) is False


def test_without_code_folders_a_citation_is_not_judged(tmp_path):
    from sdlc.brain.score import _exists
    assert _exists({"functional/overview.md"}, [])("api/src/app.py") is None
    assert _exists({"functional/overview.md"}, [])("./functional/overview.md") is True


def test_the_skeleton_teaches_a_citation_form_the_scorer_reads(tmp_path):
    """`dépôt@commit:chemin` was taught by the skeleton and the skill, and never seen by the citation parser."""
    from sdlc.brain.citations import find_citations
    out = tmp_path / "brain"
    init(out, ["api"])
    text = (out / "per-repo/api.md").read_text(encoding="utf-8")
    assert "dépôt@commit" not in text and "`<dépôt>/<chemin>`" in text
    assert find_citations("## Sources\n- `api/src/app.py`\n") == ("api/src/app.py",)


# ---- convert: reruns, inputs, CLI, offline -------------------------------------------------------------------
import importlib.util as _ilu
import json as _js


def _script():
    from sdlc.brain.convert import SCRIPT
    spec = _ilu.spec_from_file_location("convert_sources", SCRIPT)
    mod = _ilu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run_script(capsys, *argv: str) -> tuple[int, str, str]:
    code = _script().main(list(argv))
    out, err = capsys.readouterr()
    return code, out, err


def test_a_failed_file_is_converted_again_on_the_next_run(tmp_path, capsys):
    """Its bytes need not change: the cause (LibreOffice missing, a reader not installed) may be gone."""
    src, cache = tmp_path / "docs", tmp_path / "cache"
    src.mkdir()
    (src / "a.txt").write_text("hello", encoding="utf-8")
    assert _run_script(capsys, str(src), "--out", str(cache))[0] == 0
    inv = cache / "inventory.json"
    data = _js.loads(inv.read_text(encoding="utf-8"))
    data["docs/a.txt"] = {"sha256": data["docs/a.txt"]["sha256"], "error": "soffice missing", "converted": "x"}
    inv.write_text(_js.dumps(data), encoding="utf-8")
    code, out, _ = _run_script(capsys, str(src), "--out", str(cache))
    assert code == 0 and "converted 1, unchanged 0, failed 0" in out
    assert "ÉCHEC" not in (cache / "inventory.md").read_text(encoding="utf-8")


def test_a_cache_inside_the_source_folder_is_never_converted(tmp_path, capsys):
    src = tmp_path / "docs"
    src.mkdir()
    (src / "n.md").write_text("# N", encoding="utf-8")
    for _ in range(3):
        assert _run_script(capsys, str(src), "--out", str(src / "_md"))[0] == 0
    produced = sorted(p.relative_to(src / "_md").as_posix() for p in (src / "_md").rglob("*.md"))
    assert produced == ["docs/n.md.md", "inventory.md"]


def test_a_missing_input_is_a_named_failure(tmp_path, capsys):
    code, out, err = _run_script(capsys, str(tmp_path / "typo"), "--out", str(tmp_path / "cache"))
    assert code == 1 and "not found:" in err and "failed 1" in out


def test_two_input_folders_with_one_name_keep_their_files_apart(tmp_path, capsys):
    for side in ("a", "b"):
        (tmp_path / side / "docs").mkdir(parents=True)
        (tmp_path / side / "docs" / "x.md").write_text(f"# {side}", encoding="utf-8")
    cache = tmp_path / "cache"
    assert _run_script(capsys, str(tmp_path / "a/docs"), str(tmp_path / "b/docs"), "--out", str(cache))[0] == 0
    assert "# a" in (cache / "docs/x.md.md").read_text(encoding="utf-8")
    assert "# b" in (cache / "docs-2/x.md.md").read_text(encoding="utf-8")


def test_xlsx_sheets_are_named_by_their_relationship_not_their_position(tmp_path):
    import zipfile
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" ' \
         'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    sheet = lambda v: f'<worksheet {ns}><sheetData><row><c t="inlineStr"><is><t>{v}</t></is></c></row></sheetData></worksheet>'
    path = tmp_path / "book.xlsx"
    with zipfile.ZipFile(path, "w") as z:   # tab order A, B; but A's part is sheet2.xml (B was created first)
        z.writestr("xl/workbook.xml", f'<workbook {ns}><sheets><sheet name="A" sheetId="2" r:id="rId2"/>'
                                      f'<sheet name="B" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/>'
                   '<Relationship Id="rId2" Target="worksheets/sheet2.xml"/></Relationships>')
        z.writestr("xl/worksheets/sheet1.xml", sheet("in B"))
        z.writestr("xl/worksheets/sheet2.xml", sheet("in A"))
    text = _script().xlsx_builtin(path)
    assert text.index("## A") < text.index("in A") < text.index("## B") < text.index("in B")


def test_cli_check_and_options_after_the_inputs(tmp_path, monkeypatch, capsys):
    """`sdlc brain convert --check` was refused by argparse (exit 2), and `--no-setup` after the inputs went to
    the script, which refused it. stdout is the JSON of `sdlc` alone."""
    from sdlc import cli
    from sdlc.brain import convert as conv
    monkeypatch.setenv("HARRY_SDLC_TOOLS", str(tmp_path / "tools"))
    monkeypatch.setattr(conv, "setup", lambda **kw: (_ for _ in ()).throw(AssertionError("no setup expected")))
    code = cli.main(["brain", "convert", "--no-setup", "--check"])
    out, _ = capsys.readouterr()
    assert code in (0, 1) and "python" in _js.loads(out)["summary"] + _js.dumps(_js.loads(out))
    src = tmp_path / "docs"
    src.mkdir()
    (src / "n.md").write_text("# N", encoding="utf-8")
    code = cli.main(["brain", "convert", str(src), "--out", str(tmp_path / "c"), "--no-setup"])
    out, err = capsys.readouterr()
    res = _js.loads(out)
    assert code == 0 and res["setup"] == "skipped" and res["summary"].startswith("converted 1")
    assert "converted 1" in err


def test_a_failed_setup_is_not_retried_on_every_run(tmp_path, monkeypatch):
    from sdlc.brain import convert as conv
    monkeypatch.setenv("HARRY_SDLC_TOOLS", str(tmp_path / "tools"))
    calls = []
    monkeypatch.setattr(conv, "_install", lambda root, py, timeout: calls.append(1) or
                        {"status": "failed", "python": None, "detail": "no network"})
    assert conv.setup()["status"] == "failed" and len(calls) == 1
    again = conv.setup()
    assert again["status"] == "failed" and "--setup" in again["detail"] and len(calls) == 1
    conv.setup(force=True)
    assert len(calls) == 2


# --- the project's language: the skeleton is written in it, the score reads every language ---------------
from sdlc.brain.brain_lang import localized as _localized
from sdlc.brain.template import expected_notes as _expected_notes


def test_a_french_skeleton_is_unchanged_by_the_language_option(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    init(a, ["api"])
    init(b, ["api"], lang="fr")
    files = sorted(p.relative_to(a) for p in a.rglob("*") if p.is_file())
    assert files == sorted(p.relative_to(b) for p in b.rglob("*") if p.is_file())
    assert all((a / f).read_bytes() == (b / f).read_bytes() for f in files)
    assert "## Résumé" in (a / "functional/overview.md").read_text(encoding="utf-8")


def test_an_english_skeleton_keeps_no_french(tmp_path):
    out = tmp_path / "brain"
    res = init(out, ["api"], lang="en")
    assert res["lang"] == "en"
    french = ("Résumé", "Questions ouvertes", "À compléter", "facultatif", "dépôt", "Quel", "Quelle", "Comment")
    for p in out.rglob("*.md"):
        text = p.read_text(encoding="utf-8")
        assert not [w for w in french if w in text], (p, [w for w in french if w in text])
    overview = (out / "functional/overview.md").read_text(encoding="utf-8")
    assert "# Overview" in overview and "## What problem does the product solve, and for whom?" in overview
    assert "## Summary" in overview and "## Open questions" in overview
    assert (out / "brain-map.yaml").read_text(encoding="utf-8").startswith("# Brain categories")
    _commit(out)
    assert lint(out)["errors"] == []


def test_an_english_skeleton_scores_like_a_french_one(tmp_path):
    fr, en = tmp_path / "fr", tmp_path / "en"
    init(fr, ["api"])
    init(en, ["api"], lang="en")
    _commit(fr)
    _commit(en)
    a, b = score(fr), score(en)
    assert a["score"] == b["score"] and a["notes"] == b["notes"]
    assert {g["path"] for g in a["gaps"]} == {g["path"] for g in b["gaps"]}
    overview = next(g for g in b["gaps"] if g["path"] == "functional/overview.md")
    assert overview["questions"][0] == "What problem does the product solve, and for whom?"


def _answered(spec, summary, sources, open_q):
    body = [f"---\ncategory: {spec.category}\n---\n# {spec.title}\n", f"## {summary}\nThe nightly export of the "
            "orders to the partners, as CSV files.\n"]
    body += [f"## {q.text}\nThe partners receive their orders every night as one CSV file per partner.\n"
             for q in spec.questions]
    body += [f"## {sources}\n- `export-api/README.md`\n", f"## {open_q}\n- None.\n"]
    return "\n".join(body)


def test_an_answered_english_note_scores_as_answered():
    """The platform builds English Brains: the engine's score must read them as the platform does."""
    spec = next(s for s in PROJECT_NOTES if s.path == "functional/overview.md")
    en = brain_quality({spec.path: _answered(_localized(spec, "en"), "Summary", "Sources", "Open questions")})
    fr = brain_quality({spec.path: _answered(spec, "Résumé", "Sources", "Questions ouvertes")})
    assert en["by_note"][spec.path] == fr["by_note"][spec.path] > 0.8


def test_an_english_placeholder_is_not_an_answer():
    spec = next(s for s in PROJECT_NOTES if s.path == "functional/overview.md")
    from sdlc.brain.quality import note_quality
    text = _answered(_localized(spec, "en"), "Summary", "Sources", "Open questions").replace(
        "The partners receive their orders every night as one CSV file per partner.", "To be completed.")
    assert note_quality(spec, text).questions == 0.0


def test_every_note_and_question_of_the_template_has_its_english_text():
    for spec in _expected_notes(["api"]):
        en = _localized(spec, "en")
        assert en.purpose != spec.purpose, spec.path
        assert all(a.text != b.text for a, b in zip(en.questions, spec.questions)), spec.path
