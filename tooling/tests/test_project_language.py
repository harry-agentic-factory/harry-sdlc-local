"""What the engine writes for a project is written in the project's language: the epic's language, read back from
what `create-epic --lang` wrote, decides the forced catch-up's journal entry and the journal's title; `sdlc lang`
gives it to the tools that write for the project (the tracker comment)."""
from __future__ import annotations

import json

import pytest

from sdlc import cli
from sdlc.service import Sdlc
from sdlc.workspace import Workspace


@pytest.fixture
def ws(tmp_path):
    return Workspace(tmp_path / "data")


def _story(ws, epic, lang="fr"):
    s = Sdlc(ws)
    s.create_epic(epic, "t", lang)
    s.create_ticket(epic, f"{epic}-1", "story")
    return s, f"{epic}-1"


@pytest.mark.parametrize("lang", ["fr", "en"])
def test_an_epic_says_the_language_it_was_created_in(ws, lang):
    Sdlc(ws).create_epic("E", "t", lang)
    assert ws.epic_language("E") == lang


def test_without_its_index_the_prd_says_it(ws):
    Sdlc(ws).create_epic("E", "t", "en")
    (ws.epic_dir("E") / "_index.md").unlink()
    assert ws.epic_language("E") == "en"


def test_an_epic_that_says_nothing_is_french(ws):
    ws.epic_dir("OLD").mkdir(parents=True)
    assert ws.epic_language("OLD") == "fr"


def test_a_forced_catch_up_in_an_english_epic_is_journaled_in_english(ws):
    s, story = _story(ws, "EN", "en")
    s.set_status(story, "implemented", "built by hand")
    text = ws.journal_path(story).read_text(encoding="utf-8")
    assert text.startswith(f"# {story} — journal (newest first)\n")
    assert "-- harry (catch-up)" in text and "Reason: built by hand" in text
    assert "rattrap" not in text and "Motif" not in text


def test_a_forced_catch_up_in_a_french_epic_is_unchanged(ws):
    s, story = _story(ws, "FR")
    s.set_status(story, "implemented", "fait à la main")
    text = ws.journal_path(story).read_text(encoding="utf-8")
    assert text.startswith(f"# {story} — journal (le plus récent en premier)\n")
    assert "-- harry (rattrapage)" in text
    assert ("Statut rattrape de `draft` a `implemented` sans passer par les etapes intermediaires.\n\n"
            "Motif : fait à la main\n\n"
            "Ce rattrapage enregistre un fait deja survenu ; il ne vaut ni revue ni recette ni accept. Les etapes"
            " sautees restent a jouer si elles portent une preuve (une revue manquante reste manquante).") in text


def test_an_existing_journal_keeps_its_title_and_its_entries(ws):
    s, story = _story(ws, "EN", "en")
    s.journal(story, "first")
    p = ws.journal_path(story)
    p.write_text(p.read_text(encoding="utf-8").replace("(newest first)", "(kept as written)"), encoding="utf-8")
    s.journal(story, "second")
    text = p.read_text(encoding="utf-8")
    assert text.splitlines()[0] == f"# {story} — journal (kept as written)"
    assert text.index("second") < text.index("first")


def test_a_journal_without_a_title_loses_nothing(ws):
    s, story = _story(ws, "FR")
    s.journal(story, "first")
    p = ws.journal_path(story)
    p.write_text("an entry written by hand\n", encoding="utf-8")
    s.journal(story, "second")
    text = p.read_text(encoding="utf-8")
    assert "an entry written by hand" in text and "second" in text


def _cli(monkeypatch, capsys, root, *argv):
    monkeypatch.setenv("SDLC_WORKSPACE", str(root))
    code = cli.main(list(argv))
    out, err = capsys.readouterr()
    return code, (json.loads(out) if out.strip() else None), err


def test_sdlc_lang_answers_for_an_epic_and_for_a_story(ws, monkeypatch, capsys):
    _story(ws, "EN", "en")
    _story(ws, "FR")
    assert _cli(monkeypatch, capsys, ws.root, "lang", "EN")[1] == {"ref": "EN", "epic": "EN", "lang": "en"}
    assert _cli(monkeypatch, capsys, ws.root, "lang", "EN-1")[1] == {"ref": "EN-1", "epic": "EN", "lang": "en"}
    assert _cli(monkeypatch, capsys, ws.root, "lang", "FR-1")[1]["lang"] == "fr"
    code, _, err = _cli(monkeypatch, capsys, ws.root, "lang", "NOPE")
    assert code != 0 and "NOPE" in err
