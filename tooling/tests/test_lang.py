"""The languages of the deliverables (AISDLC-I18N-11): written in the project's language, read in every language.

Three things are held here:
- French output is byte-identical to what the engine wrote before languages existed (the literal scaffolds below
  are copies of that output, never computed from the module they check);
- an English project gets English scaffolds, and every reader of the engine reads an English document as it reads
  a French one;
- the persona's format table names the same sections as `lang.py`, in both languages.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from sdlc import cli, gates, lang, maquette
from sdlc.workspace import CONDITIONAL_SECTIONS, DELIVERABLE_SECTIONS, Workspace

ROOT = Path(__file__).resolve().parents[2]

# --- French: byte-identical --------------------------------------------------------------------------------------

PRD_FR = """# E-1 — Titre

## Contexte

## Besoin

## Périmètre

## Hors périmètre

## Critères de succès

## Sources
"""
REFINE_FR = """# E-1 — refine

## Stories

## Ordre suggéré

## Protocole de branches

## Sources
"""
INDEX_FR = "# E-1 — board\n\n| Story | Statut | MR | Déploiement |\n|---|---|---|---|\n"


def test_a_french_epic_is_scaffolded_exactly_as_before(tmp_path):
    for d in (Workspace(tmp_path / "default").create_epic("E-1", "Titre"),
              Workspace(tmp_path / "fr").create_epic("E-1", "Titre", "fr")):
        assert (d / "prd.md").read_text(encoding="utf-8") == PRD_FR
        assert (d / "refine.md").read_text(encoding="utf-8") == REFINE_FR
        assert (d / "_index.md").read_text(encoding="utf-8") == INDEX_FR


def test_the_french_tables_are_the_ones_the_engine_always_exported():
    assert DELIVERABLE_SECTIONS is lang.SECTIONS["fr"]
    assert DELIVERABLE_SECTIONS["spec-func.md"] == (
        "Comportement", "Critères d'acceptation", "Tests obligatoires au build", "Sources")
    assert CONDITIONAL_SECTIONS["spec-tech.md"] == (("Fidélité à la maquette", 1),)
    assert maquette.SECTION == "Fidélité à la maquette"


# --- English: written in the project's language ------------------------------------------------------------------

def test_an_english_epic_gets_english_scaffolds(tmp_path):
    d = Workspace(tmp_path).create_epic("E-1", "Title", "en")
    for name in ("prd.md", "refine.md"):
        text = (d / name).read_text(encoding="utf-8")
        assert len(re.findall(r"(?m)^# ", text)) == 1, name
        assert re.findall(r"(?m)^## (.+)$", text) == list(lang.SECTIONS["en"][name]), name
    assert (d / "prd.md").read_text(encoding="utf-8").startswith("# E-1 — Title\n\n## Context\n\n## Need\n")
    assert "| Story | Status | MR | Deployment |" in (d / "_index.md").read_text(encoding="utf-8")


def test_an_epic_keeps_the_language_it_was_created_in(tmp_path):
    """Nothing is re-rendered: a second `create-epic` in another language rewrites no existing file."""
    ws = Workspace(tmp_path)
    ws.create_epic("E-1", "Titre", "fr")
    ws.create_epic("E-1", "Title", "en")
    assert (tmp_path / "E-1" / "prd.md").read_text(encoding="utf-8") == PRD_FR


def test_the_command_line_takes_the_project_language(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("SDLC_WORKSPACE", str(tmp_path))
    assert cli.main(["create-epic", "E-1", "Title", "--lang", "en"]) == 0
    assert json.loads(capsys.readouterr().out) == {"epic": "E-1", "created": True}
    assert "## Success criteria" in (tmp_path / "E-1" / "prd.md").read_text(encoding="utf-8")
    assert cli.main(["create-epic", "E-2", "Titre"]) == 0  # no flag: French, as before
    assert (tmp_path / "E-2" / "prd.md").read_text(encoding="utf-8") == PRD_FR.replace("E-1", "E-2")


@pytest.mark.parametrize("value, expected", [
    ("en", "en"), ("EN", "en"), ("en-GB", "en"), ("en_US", "en"), ("fr", "fr"), ("fr-FR", "fr"),
    ("de", "fr"), ("", "fr"), (None, "fr"),
])
def test_an_unknown_language_falls_back_to_french(value, expected):
    assert lang.normalize_lang(value) == expected


def test_every_language_names_the_same_sections_in_the_same_order():
    for table in (lang.SECTIONS, lang.OTHER_FORMATS):
        for name, sections in table["fr"].items():
            for other in lang.LANGS:
                assert len(table[other][name]) == len(sections), (other, name)
    for other in lang.LANGS:  # the conditional section takes the same index in every language
        assert {n: [i for _, i in v] for n, v in lang.CONDITIONAL_SECTIONS[other].items()} == {
            n: [i for _, i in v] for n, v in lang.CONDITIONAL_SECTIONS["fr"].items()}


# --- the readers: an English document reads as a French one -------------------------------------------------------

def test_the_process_level_is_read_from_an_english_decision_log():
    fr = "| # | Décision | Choix | Source |\n|---|---|---|---|\n| D1 | Niveau de process | allégé | PO |\n"
    en = "| # | Decision | Choice | Source |\n|---|---|---|---|\n| D1 | Process level | allégé | PO |\n"
    en_word = "| # | Decision | Choice | Source |\n|---|---|---|---|\n| D1 | Process level | light | PO |\n"
    assert gates.parse_process_level(fr) == gates.parse_process_level(en) == gates.parse_process_level(en_word) \
        == "allégé"
    # the former English row (`Feature size`) keeps its meaning, as the former French one does
    old = "| # | Decision | Choice | Source |\n|---|---|---|---|\n| D1 | Feature size | trivial | PO |\n"
    assert gates.parse_process_level(old) == "allégé"
    en_risky = "| # | Decision | Value | Source |\n|---|---|---|---|\n| D4 | Feature size | risky | TL |\n"
    assert gates.parse_process_level(en_risky) == "renforcé"


def test_a_raised_level_is_written_in_the_language_of_the_decision_log():
    en = "# E\n\n| # | Decision | Choice | Source |\n|---|---|---|---|\n| D1 | Process level | allégé | PO |\n"
    text, row = gates.with_process_level(en, "E", "renforcé", "diff")
    assert row == "| D2 | Process level | renforcé | diff |"  # the level itself is never translated
    assert gates.parse_process_level(text) == "renforcé"
    fr = "# E\n\n| # | Décision | Choix | Source |\n|---|---|---|---|\n| D1 | Niveau de process | allégé | PO |\n"
    assert gates.with_process_level(fr, "E", "renforcé", "diff")[1] == "| D2 | Niveau de process | renforcé | diff |"
    assert gates.with_process_level("", "E", "standard", "diff")[1] == "| D1 | Niveau de process | standard | diff |"
    assert (gates.decision_log_language(en), gates.decision_log_language(fr), gates.decision_log_language("")) == \
        ("en", "fr", "fr")


def test_an_english_targeted_review_takes_precedence_as_a_french_one():
    """The roles of a re-reviewed finding come from the targeted section first, whatever its language."""
    def review(heading: str) -> str:
        return (f"## {heading} v2 — 2026-12-09\n\n| # | Severity | Finding | Role |\n|---|---|---|---|\n"
                "| M1 | major | x | po |\n\n## Findings\n\n| # | Severity | Finding | Role |\n|---|---|---|---|\n"
                "| M1 | major | x | techlead |\n")
    assert gates.review_roles(review("Revue ciblée")) == {"M1": ("po",)}
    assert gates.review_roles(review("Targeted review")) == {"M1": ("po",)}


def test_an_english_verdict_reads_its_decisions():
    verdict = ("---\nkind: verdict\n---\n## Decisions\n\n| # | Decision | Reason |\n|---|---|---|\n"
               "| B1 | applied | |\n| M1 | Ignore — disproportionate | |\n| m1 | Reject | out of scope |\n"
               "| S1 | Other fix | |\n\n## Human additions\n\n## Discussions\n")
    assert gates.verdict_decisions(verdict) == {
        "B1": ("applied", ""), "M1": ("ignored", ""), "m1": ("rejected", "out of scope"), "S1": ("other", ""),
    }


SPEC_EN = """# US-1

## Behaviour

text.

## Mockup fidelity

Mockup: E-1/maquettes/screen.html

| Element | Expected (mockup) | Socle token / component | Check |
|---|---|---|---|
| Icons | one per step | socle icons | `.x svg` → `icon` = `file, list` |
| Line | dashed | to create | `.x::before` → `border-left-style` = `dashed` |

### Declared deviations

none.

## Acceptance criteria
"""


def test_an_english_mockup_section_reads_as_a_french_one():
    section = maquette.read_section(SPEC_EN)
    assert section is not None
    assert section.path_line == "E-1/maquettes/screen.html"
    assert section.deviations == "none."
    assert [(i.element, i.invalid) for i in section.items] == [("Icons", False), ("Line", False)]
    assert section.items[0].control is not None and section.items[0].control.prop == "icon"


def test_a_spec_without_the_section_in_any_language_reads_as_none():
    assert maquette.read_section("# S\n\n## Behaviour\n\nnothing.\n") is None
    assert maquette.read_section("# S\n\n## Mockup fidelity notes\n\nnot the section.\n") is None


# --- the persona's format table ---------------------------------------------------------------------------------

def _persona_table() -> dict[str, tuple[list[str], list[str]]]:
    """Document file -> (French sections, English sections), read from the « Types et gabarits » table."""
    text = (ROOT / "claude" / "sdlc" / "harry.md").read_text(encoding="utf-8")
    table = text.split("**Types et gabarits**", 1)[1].split("\n\n", 1)[0]
    out: dict[str, tuple[list[str], list[str]]] = {}
    rows = [line for line in table.splitlines() if line.startswith("|")]
    for line in rows[2:]:  # after the header and its separator
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        files = re.findall(r"`([a-z<>*-]+(?:\.md)?)`", cells[0])
        def names(cell: str) -> list[str]:
            cell = re.sub(r"^par passe : ", "", cell)
            cell = re.sub(r"\s*\(.*\)$", "", cell, flags=re.S)  # the decision log's note
            return [re.sub(r"^\[(.+?) v<n> — <date>.*\]$", r"\1", n.strip()) for n in cell.split(" · ")]
        out[files[0]] = (names(cells[2]), names(cells[3]))
    return out


def test_the_persona_table_names_the_sections_of_lang_py_in_both_languages():
    table = _persona_table()
    by_file = {"review-spec-func.md": "review", "review-<gate>-verdict*.md": "verdict"}
    for file, (fr, en) in table.items():
        key = by_file.get(file, file)
        if key in lang.SECTIONS["fr"]:
            assert fr == list(lang.SECTIONS["fr"][key]) and en == list(lang.SECTIONS["en"][key]), file
            continue
        expected_fr, expected_en = list(lang.OTHER_FORMATS["fr"][key]), list(lang.OTHER_FORMATS["en"][key])
        if key == "review":  # the targeted re-review heading comes first, when there is one
            expected_fr = [lang.TARGETED_REVIEW["fr"], *expected_fr]
            expected_en = [lang.TARGETED_REVIEW["en"], *expected_en]
        assert fr == expected_fr and en == expected_en, file
    assert set(table) >= {"prd.md", "refine.md", "spec-func.md", "spec-tech.md", "decisions.md", "implement.md",
                          "review.md", "deploy.md", "acceptance.md", "demo.md"}


def test_the_persona_names_the_english_columns_the_readers_accept():
    """Every English name the persona tells an agent to write is one a reader of the engine accepts."""
    text = (ROOT / "claude" / "sdlc" / "harry.md").read_text(encoding="utf-8")
    rule = text.split("**Langue des livrables**", 1)[1].split("**Types et gabarits**", 1)[0]
    assert f"`## {lang.MAQUETTE_SECTION['en']}`" in rule
    assert f"`### {lang.MAQUETTE_DEVIATIONS['en']}`" in rule
    assert f"`{lang.MAQUETTE_PATH_LABEL['en']}: <chemin>`" in rule
    assert "`| # | Decision | Choice | Source |`" in rule and f"`{lang.LEVEL_DECISION['en']}`" in rule
    assert "create-epic <EPIC> \"<titre>\" --lang en" in rule
    assert gates.parse_process_level(
        "| # | Decision | Choice | Source |\n|---|---|---|---|\n| D1 | Process level | allégé | PO |\n") == "allégé"
