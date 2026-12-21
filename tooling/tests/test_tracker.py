"""Tracker bridge: card lifecycle, pull merge, push plan, CLI — offline (fake board, fake sdlc)."""
import json

import pytest

from tracker import cli
from tracker.store import Tracker, card_ref

LISTS = {"Backlog": "L0", "TODO": "L1", "IN PROGRESS": "L2", "TOVALIDATE": "L3", "VALIDATED": "L4"}
BLOCK = {"_note": "comment", "type": "trello", "board": "B", "credentials": "/nowhere.json",
         "lists": LISTS, "intake": {"TODO": "bug", "Backlog": "evol"}}


def remote(cid, short, lst="L1", activity="2026-09-23T10:00:00.000Z", labels=("bug",), name=None):
    return {"id": cid, "shortLink": short, "shortUrl": f"https://trello.com/c/{short}", "name": name or short,
            "idList": lst, "labels": [{"name": n} for n in labels], "dateLastActivity": activity}


@pytest.fixture
def t(tmp_path):
    root = tmp_path / "_tracker"
    root.mkdir()
    (root / "config.json").write_text(json.dumps(Tracker.build_config(BLOCK)))
    return Tracker.load(root)


def test_card_ref_accepts_url_shortlink_and_id():
    assert card_ref("https://trello.com/c/hMBRBCtY/1-le-telephone") == "hMBRBCtY"
    assert card_ref(" hMBRBCtY ") == "hMBRBCtY"
    assert card_ref("6ab3aa5ad7b15058e91f70af") == "6ab3aa5ad7b15058e91f70af"


def test_build_config_drops_comments_and_adds_defaults():
    cfg = Tracker.build_config(BLOCK)
    assert "_note" not in cfg
    assert cfg["statusToList"]["recette_ok"] == "IN PROGRESS"   # reporter re-tests main, not a branch
    assert cfg["statusToList"]["accepted"] == "IN PROGRESS"     # promote in flight
    assert cfg["statusToList"]["done"] == "TOVALIDATE"
    assert cfg["statusToList"]["feature_validated"] == "IN PROGRESS"
    assert cfg["listOrder"][0] == "Backlog"


def test_pull_registers_new_cards_and_only_intake_ones_are_to_instruct(t):
    r = t.merge_pull([remote("c1", "AAA"), remote("c2", "BBB", lst="L2")], at="2026-09-24T08:00:00+00:00")
    assert r["new"] == ["c1", "c2"]
    assert r["toInstruct"] == ["c1"]            # IN PROGRESS is not an intake list
    assert t.cards["c1"]["list"] == "TODO" and t.cards["c1"]["state"] == "new"


def test_pull_flags_a_card_edited_after_instruction_and_never_forgets_a_card(t):
    t.merge_pull([remote("c1", "AAA")])
    t.instructed("AAA", "cards/AAA/fiche.md", at="2026-09-24T09:00:00+00:00")
    r = t.merge_pull([remote("c1", "AAA", activity="2026-09-24T10:00:00.000Z")])
    assert r["changed"] == ["c1"] and r["toReview"] == ["c1"]
    r = t.merge_pull([])
    assert r["gone"] == ["c1"] and t.cards["c1"]["gone"] is True
    assert t.merge_pull([])["gone"] == []       # reported once


def test_priority_is_the_rank_in_the_list(t):
    cards = [dict(remote("c1", "AAA"), pos=300), dict(remote("c2", "BBB"), pos=100),
             dict(remote("c3", "CCC", lst="L0"), pos=50)]
    t.merge_pull(cards)
    assert [t.cards[c]["rank"] for c in ("c1", "c2", "c3")] == [2, 1, 1]
    assert [c["shortLink"] for c in t.select(state="new") if c["list"] == "TODO"] == ["BBB", "AAA"]


def test_nature_comes_from_the_label_then_the_intake_list(t):
    t.merge_pull([remote("c1", "AAA", lst="L0", labels=("bug", "bloquant")),
                  remote("c2", "BBB", lst="L0", labels=()), remote("c3", "CCC", lst="L2", labels=())])
    assert [t.nature(t.cards[c]) for c in ("c1", "c2", "c3")] == ["bug", "evol", None]
    assert [c["shortLink"] for c in t.select(nature="bug")] == ["AAA"]


def test_decisions_need_a_reason_except_fix(t):
    t.merge_pull([remote("c1", "AAA")])
    with pytest.raises(ValueError):
        t.decide("AAA", "rejected")
    with pytest.raises(ValueError):
        t.decide("AAA", "maybe", "x")
    assert t.decide("AAA", "fix")["state"] == "reviewed"


def test_only_a_card_to_fix_becomes_a_story(t):
    t.merge_pull([remote("c1", "AAA"), remote("c2", "BBB")])
    t.decide("BBB", "deferred", "after the release")
    with pytest.raises(ValueError):
        t.link("BBB", "DEMO-BUG-1")
    t.decide("AAA", "other", "fix the read model instead")
    c = t.link("AAA", "DEMO-BUG-1", epic="DEMO-BUG")
    t.link("AAA", "DEMO-BUG-2")
    assert c["state"] == "planned" and t.cards["c1"]["stories"] == ["DEMO-BUG-1", "DEMO-BUG-2"]
    assert [c["card"] for c in t.select(story="DEMO-BUG-2")] == ["c1"]


def planned(t, cid="c1", short="AAA", lst="L1", stories=("S1",)):
    t.merge_pull([remote(cid, short, lst=lst)])
    t.decide(short, "fix")
    for s in stories:
        t.link(short, s)


def test_plan_moves_forward_following_the_least_advanced_story(t):
    planned(t, stories=("S1", "S2"))
    plan = t.plan({"S1": "recette_ok", "S2": "implemented"}.get)
    assert [(m["from"], m["to"], m["status"]) for m in plan["moves"]] == [("TODO", "IN PROGRESS", "implemented")]


def test_plan_never_moves_back_and_reports_why(t):
    planned(t, lst="L4")                                   # reporter put it in VALIDATED
    assert t.plan({"S1": "done"}.get)["signals"][0]["kind"] == "reporter-accepted"
    assert t.plan({"S1": "deployed"}.get)["signals"][0]["kind"] == "card-ahead-of-story"
    assert t.plan({"S1": "deployed"}.get)["moves"] == []


def test_plan_does_not_fight_a_human_who_sent_the_card_back(t):
    planned(t)
    t.mark_pushed("c1", "TOVALIDATE")
    t.merge_pull([remote("c1", "AAA", lst="L1")])          # reporter moved it back to TODO
    plan = t.plan({"S1": "done"}.get)
    assert plan["moves"] == [] and plan["signals"][0]["kind"] == "sent-back-by-human"


def test_a_story_waiting_for_promote_stays_in_progress(t):
    planned(t)
    for status in ("recette_ok", "accepted"):
        assert [m["to"] for m in t.plan({"S1": status}.get)["moves"]] == ["IN PROGRESS"]
    assert [m["to"] for m in t.plan({"S1": "done"}.get)["moves"]] == ["TOVALIDATE"]


def test_forget_push_lets_a_deliberate_move_back_be_pushed_again(t):
    planned(t)
    t.mark_pushed("c1", "TOVALIDATE")
    t.merge_pull([remote("c1", "AAA", lst="L1")])          # we moved it back on purpose
    t.forget_push("c1")
    assert [m["to"] for m in t.plan({"S1": "done"}.get)["moves"]] == ["TOVALIDATE"]


def test_plan_reports_an_unknown_story(t):
    planned(t)
    assert t.plan(lambda s: None)["signals"][0]["kind"] == "unknown-story"


def test_links_survive_a_save_load_round_trip(t):
    planned(t)
    t.save()
    again = Tracker.load(t.root)
    assert again.cards["c1"]["stories"] == ["S1"] and again.links["lastPull"]


# ---- CLI --------------------------------------------------------------------------------------------------
class FakeBoard:
    def __init__(self, cards):
        self.cards, self.moved, self.comments = cards, [], []

    def board_cards(self):
        return self.cards

    def move(self, cid, lid):
        self.moved.append((cid, lid))

    def comment(self, cid, text):
        self.comments.append((cid, text))


@pytest.fixture
def langs():
    """What `sdlc lang` answers per story. Empty: refused, as by an engine older than the command."""
    return {}


@pytest.fixture
def env(tmp_path, monkeypatch, langs):
    statuses = {"S1": "deployed"}

    def fake_sdlc(prefix, *args):
        if args[0] == "config":
            return {"workspace": str(tmp_path), "tracker": BLOCK}
        if args[0] == "get":
            if args[1] not in statuses:
                raise RuntimeError("unknown")
            return {"status": statuses[args[1]]}
        if args[0] == "lang":
            if args[1] not in langs:
                raise RuntimeError("invalid choice: 'lang'")
            return {"ref": args[1], "lang": langs[args[1]]}
        raise AssertionError(args)

    board = FakeBoard([remote("c1", "AAA"), remote("c2", "BBB", lst="L0", labels=())])
    monkeypatch.setattr(cli, "_sdlc", fake_sdlc)
    monkeypatch.setattr(cli, "source_for", lambda cfg: board)
    return tmp_path, board, statuses


def run(capsys, *argv):
    code = cli.main(["--project", "DEMO", *argv])
    out, err = capsys.readouterr()
    return code, (json.loads(out) if out.strip().startswith(("{", "[")) else out), err


def test_cli_full_cycle(env, capsys):
    root, board, statuses = env
    (root / ".gitignore").write_text("*.db")
    code, out, _ = run(capsys, "init")
    assert code == 0 and out["config"] == "written" and out["gitignore"] == "added"
    assert (root / ".gitignore").read_text().splitlines()[0] == "*.db"
    assert "_tracker/" in (root / ".gitignore").read_text().splitlines()
    assert run(capsys, "init", "--force")[1]["gitignore"] == "already ignored"
    assert "_note" not in json.loads((root / "_tracker" / "config.json").read_text())
    assert run(capsys, "init")[1]["config"] == "exists"

    _, out, _ = run(capsys, "pull")
    assert sorted((c["shortLink"], c["nature"]) for c in out["toInstruct"]) == [("AAA", "bug"), ("BBB", "evol")]
    _, out, _ = run(capsys, "pull", "--nature", "bug")
    assert [c["shortLink"] for c in out["toInstruct"]] == ["AAA"]

    run(capsys, "instructed", "AAA", "--fiche", "cards/AAA/fiche.md")
    code, _, err = run(capsys, "decide", "AAA", "deferred")
    assert code == 2 and "reason" in json.loads(err)["error"]
    run(capsys, "decide", "AAA", "fix", "--review", "reviews/2026-09-29/review-bugs.md")
    run(capsys, "link", "https://trello.com/c/AAA/1-x", "S1", "--epic", "E")

    _, out, _ = run(capsys, "push")
    assert out["applied"] is False and out["moves"][0]["to"] == "IN PROGRESS" and board.moved == []
    _, out, _ = run(capsys, "push", "--apply", "--comment")
    assert board.moved == [("c1", "L2")] and board.comments[0][1] == "Suivi SDLC : S1 (deployed) → IN PROGRESS"
    assert run(capsys, "push")[1]["moves"] == []            # idempotent

    _, out, _ = run(capsys, "show", "--state", "planned")
    assert [c["shortLink"] for c in out] == ["AAA"] and out[0]["lastPushedList"] == "IN PROGRESS"


def test_cli_card_download_saves_uploads_and_records_their_path(env, capsys, tmp_path):
    root, board, _ = env
    atts = [{"id": "a1", "name": "écran 1.png", "url": "u1", "isUpload": True, "bytes": 3, "mimeType": "image/png"},
            {"id": "a2", "name": "link", "url": "https://x", "isUpload": False}]
    board.card = lambda ref: {"id": "c1", "shortLink": "AAA", "attachments": [dict(a) for a in atts]}

    def download(att, dest):
        if not att["isUpload"]:
            return None
        dest.mkdir(parents=True, exist_ok=True)
        p = dest / f"{att['id']}-x.png"
        p.write_bytes(b"png")
        return p
    board.download = download
    run(capsys, "init")
    run(capsys, "pull")
    _, out, _ = run(capsys, "card", "AAA", "--download")
    saved = out["attachments"][0]["path"]
    assert saved.startswith(str(root / "_tracker" / "cards" / "AAA" / "attachments")) and out["attachments"][1]["path"] is None
    assert run(capsys, "show", "AAA")[1]["attachments"][0]["path"] == saved


def test_cli_unknown_card_is_a_clean_error(env, capsys):
    run(capsys, "init")
    code, _, err = run(capsys, "show", "ZZZ")
    assert code == 2 and "unknown" in json.loads(err)["error"]


# ---- review fixes -----------------------------------------------------------------------------------------
def test_a_push_that_fails_halfway_keeps_what_it_already_moved(env, capsys):
    """Card 1 moved on the board, card 2 failed: card 1 must be recorded as pushed, or a human moving it back
    later is no longer read as `sent-back-by-human`."""
    root, board, statuses = env
    from tracker.trello import TrelloError
    statuses["S2"] = "deployed"
    board.cards = [remote("c1", "AAA"), remote("c3", "CCC")]
    run(capsys, "init")
    run(capsys, "pull")
    for short, story in (("AAA", "S1"), ("CCC", "S2")):
        run(capsys, "decide", short, "fix")
        run(capsys, "link", short, story)
    real_move = board.move

    def move(cid, lid):
        if cid == "c3":
            raise TrelloError("Trello PUT /cards/c3 -> HTTP 500")
        real_move(cid, lid)
    board.move = move
    code, _, err = run(capsys, "push", "--apply")
    assert code == 2 and "HTTP 500" in json.loads(err)["error"]
    assert board.moved == [("c1", "L2")]
    shown = {c["shortLink"]: c for c in run(capsys, "show", "--state", "planned")[1]}
    assert shown["AAA"]["lastPushedList"] == "IN PROGRESS"
    assert shown["CCC"].get("lastPushedList") is None


@pytest.mark.parametrize("api,ref", [
    ("api.trello.com/1", "AAA"),              # no scheme: urllib's error message is the whole URL
    ("https://api.trello.com/1", "abc def"),  # a space in a card ref typed by a human
])
def test_a_malformed_url_never_prints_the_credentials(tmp_path, monkeypatch, api, ref):
    from tracker.trello import TrelloError, TrelloSource
    creds = tmp_path / "trello.json"
    creds.write_text(json.dumps({"apikey": "KEY-1234567890", "token": "TOKEN-0987654321"}))
    src = TrelloSource({"api": api, "board": "B", "credentials": str(creds)})
    seen = []

    def urlopen(req, timeout):
        seen.append(req.full_url)
        raise ValueError(f"unknown url type: {req.full_url!r}")   # what urllib raises on a malformed URL
    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    with pytest.raises(TrelloError) as e:
        src.card(ref)
    assert "KEY-1234567890" not in str(e.value) and "TOKEN-0987654321" not in str(e.value)
    assert "invalid URL" in str(e.value)
    if seen:   # a URL with no scheme is refused while the request is built, before any network call
        assert " " not in seen[0].split("?")[0]   # the ref is quoted inside its path segment


def test_sdlc_is_run_from_this_engine_not_from_path(monkeypatch):
    """`subprocess.run(["sdlc", ...])` cannot start the bash launcher on Windows, and may find another engine."""
    import subprocess
    import sys
    calls = []

    class Done:
        returncode, stdout, stderr = 0, '{"workspace": "/w"}', ""
    monkeypatch.delenv("SDLC_BIN", raising=False)
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: calls.append((cmd, kw)) or Done())
    assert cli._sdlc("DEMO", "config") == {"workspace": "/w"}
    cmd, kw = calls[0]
    assert cmd == [sys.executable, "-m", "sdlc.cli", "--project", "DEMO", "config"]
    assert kw["env"]["PYTHONUTF8"] == "1" and kw["encoding"] == "utf-8"
    monkeypatch.setenv("SDLC_BIN", "/opt/sdlc")
    cli._sdlc(None, "config")
    assert calls[1][0] == ["/opt/sdlc", "config"]


def test_card_accepts_a_card_url(env, capsys):
    root, board, _ = env
    asked = []
    board.card = lambda ref: asked.append(ref) or {"id": "c1", "shortLink": "AAA", "attachments": []}
    run(capsys, "init")
    run(capsys, "card", "https://trello.com/c/AAA/12-login-broken")
    assert asked == ["AAA"]


def _planned_card(capsys):
    run(capsys, "init")
    run(capsys, "pull")
    run(capsys, "instructed", "AAA", "--fiche", "cards/AAA/fiche.md")
    run(capsys, "decide", "AAA", "fix", "--review", "reviews/r.md")
    run(capsys, "link", "AAA", "S1", "--epic", "E")


@pytest.mark.parametrize("lang, comment", [
    ("en", "SDLC tracking: S1 (deployed) → IN PROGRESS"),
    ("fr", "Suivi SDLC : S1 (deployed) → IN PROGRESS"),
])
def test_the_card_comment_is_in_the_language_of_the_story_epic(env, langs, capsys, lang, comment):
    _, board, _ = env
    langs["S1"] = lang
    _planned_card(capsys)
    code, _, err = run(capsys, "push", "--apply", "--comment")
    assert code == 0, err
    assert board.comments == [("c1", comment)]


def test_an_engine_without_sdlc_lang_still_gets_its_comment_in_french(env, capsys):
    _, board, _ = env
    _planned_card(capsys)
    code, _, err = run(capsys, "push", "--apply", "--comment")
    assert code == 0, err
    assert board.comments == [("c1", "Suivi SDLC : S1 (deployed) → IN PROGRESS")]
