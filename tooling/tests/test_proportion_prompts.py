"""Proportion: the prompts that size a feature write the row the CLI parses, and the reviewer asks about proportion
first. What this pins down is the CONTRACT between the prose and `gates.parse_feature_size`, so the two cannot drift.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from sdlc import gates

REPO = Path(__file__).resolve().parents[2]
PERSONA = REPO / "claude" / "sdlc" / "harry.md"
COMMANDS = REPO / "claude" / "commands"
HARRY_ARCHI = REPO / "claude" / "agents" / "harry-archi.md"


def _section(text: str, title: str) -> str:
    m = re.search(rf"^## {re.escape(title)}.*?(?=^## )", text, re.M | re.S)
    assert m, title
    return m.group(0)


def test_the_persona_example_row_parses_to_the_size_it_shows():
    body = _section(PERSONA.read_text(encoding="utf-8"), "Proportionner au besoin")
    table = "\n".join(line for line in body.splitlines() if line.startswith("|"))
    assert gates.parse_feature_size(table) == "triviale"
    for size in gates.SIZES:
        assert f"`{size}`" in body, size
    assert "`Taille de la feature`" in body and "`<EPIC>/decisions.md`" in body


@pytest.mark.parametrize("command", ["scope", "full-spec", "refine"])
def test_framing_commands_size_the_feature(command):
    text = (COMMANDS / f"{command}.md").read_text(encoding="utf-8")
    assert "Proportionner au besoin" in text and "decisions.md" in text


def test_the_review_mode_asks_about_proportion_first():
    sec = _section(HARRY_ARCHI.read_text(encoding="utf-8"), "Mode document de revue")
    first = sec.index("proportionnée au besoin")
    assert first < sec.index("- **Fichier**"), "proportion comes before the format rules"
    for key in ("sur-spécification est un constat", "aucun constat", "mode léger", "n'ouvre pas de nouveau constat"):
        assert key in sec, key


def test_process_review_offers_the_disproportionate_choice_with_its_verdict_value():
    text = (COMMANDS / "process-review.md").read_text(encoding="utf-8")
    assert "« Ignorer — disproportionné »" in text and "| `ignored` |" in text
    assert gates.normalize_decision("Ignorer — disproportionné") == "ignored"
    assert "ignored" in gates.FINAL_DECISIONS and "ignored" not in gates.DEBT_DECISIONS
    assert "createur" in text


@pytest.mark.parametrize("command", ["validate-spec-func", "validate-spec-tech", "validate-feature"])
def test_gate_commands_state_the_trivial_path(command):
    text = (COMMANDS / f"{command}.md").read_text(encoding="utf-8")
    assert "Feature triviale" in text


def test_spec_tech_no_longer_asks_for_exhaustive_invariants():
    text = (COMMANDS / "spec-tech.md").read_text(encoding="utf-8")
    assert "Sois exhaustif" not in text and "au plus 3" in text


def test_no_prompt_says_a_single_story_needs_no_trunk():
    hits = [str(p.relative_to(REPO)) for p in (REPO / "claude").rglob("*.md")
            if re.search(r"une seule story,? donc pas de branche", p.read_text(encoding="utf-8"))
            and "N'écris donc jamais" not in p.read_text(encoding="utf-8")]
    assert hits == []
