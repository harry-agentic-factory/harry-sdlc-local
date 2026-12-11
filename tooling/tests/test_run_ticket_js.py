"""`claude/workflows/run-ticket.js` through the stub harness (`js/run_ticket_harness.mjs`, no LLM).

Off mode (no `runWorkspace`): the journal of agent calls is byte-identical to the goldens captured from
the base of the story (AC16), plus the process-level check (`level:`) added before the review. Run workspace mode: Prepare/Finish around each role, prompts without any
data path (AC13, AC19), stops, and a real end-to-end run on the throwaway DEMO project (AC14, --exec).
Skipped when `node` is absent, unless SDLC_REQUIRE_NODE=1 (then it fails).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).parent
JS = HERE / "js"
REPO = HERE.parent.parent
SCRIPT = REPO / "claude" / "workflows" / "run-ticket.js"
NODE = shutil.which("node")
if NODE is None:
    if os.environ.get("SDLC_REQUIRE_NODE") == "1":
        raise RuntimeError("node is required (SDLC_REQUIRE_NODE=1) but was not found")
    pytest.skip("node is not installed", allow_module_level=True)

ARGS = {"ticket": "DEMO-E-1", "epic": "DEMO-E", "prefix": "DEMO", "repoName": "app-repo",
        "sdlcRoot": "/data/demo", "repo": "/repos/app-repo", "review": "auto", "runWorkspace": True}
ROLE_LABELS = ("review:", "deploy:", "redeploy:", "recette:", "recette-main:", "fix:", "promote:")


def harness(tmp_path: Path, scenario: dict, *, exec_mode: bool = False, env: dict | None = None) -> dict:
    sc = tmp_path / f"scenario-{len(list(tmp_path.glob('scenario-*')))}.json"
    sc.write_text(json.dumps(scenario))
    argv = [NODE, str(JS / "run_ticket_harness.mjs"), "--script", str(SCRIPT), "--scenario", str(sc)]
    p = subprocess.run(argv + (["--exec"] if exec_mode else []), capture_output=True, text=True, env=env)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def labels(out: dict) -> list[str]:
    return [c["label"].rsplit(":DEMO-E-1", 1)[0] for c in out["calls"]]


def role_calls(out: dict) -> list[dict]:
    return [c for c in out["calls"] if c["label"].startswith(ROLE_LABELS)]


def step(out: dict, label: str, n: int = 0) -> dict:
    return [c for c in out["calls"] if c["label"] == f"{label}:DEMO-E-1"][n]


def assert_clean_role_prompts(out: dict) -> None:
    for c in role_calls(out):
        p = c["prompt"]
        assert "/data/demo" not in p and "/stories/" not in p and "set-status" not in p, c["label"]
        assert "--run " in p and "CODE=" in p, c["label"]


# --- AC16: off mode byte-identical to the base ---

@pytest.mark.parametrize("name", ["happy", "review_human", "fix_loop", "promote", "fix_from"])
def test_ac16_off_mode_matches_golden(name):
    argv = [NODE, str(JS / "run_ticket_harness.mjs"), "--script", str(SCRIPT), "--scenario",
            str(JS / "scenarios" / f"off_{name}.json")]
    p = subprocess.run(argv, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert p.stdout == (JS / "golden" / f"off_{name}.json").read_text()
    assert "runWorkspace" not in json.loads((JS / "scenarios" / f"off_{name}.json").read_text())["args"]


def test_off_mode_runworkspace_must_be_strict_true(tmp_path):
    sc = json.loads((JS / "scenarios" / "off_happy.json").read_text())
    sc["args"]["runWorkspace"] = "true"          # not the boolean: off mode
    out = harness(tmp_path, sc)
    assert out == json.loads((JS / "golden" / "off_happy.json").read_text())


# --- AC13: RW sequence, prompts without data paths ---

def fix_loop_rw() -> dict:
    return {"args": dict(ARGS), "responses": {
        "review:": [{"conform": True}], "deploy:": [{"ok": True, "version": "v1"}],
        "recette:": [{"pass": False, "repro": "run:forged-uid"}, {"pass": True}],
        "fix:": [{"fixed": True}], "redeploy:": [{"ok": True, "version": "v2"}],
        "set-status:": [{"status": "reviewed"}]}}


def test_ac13_rw_sequence_and_prompts(tmp_path):
    out = harness(tmp_path, fix_loop_rw())
    assert labels(out) == [
        "level", "prepare:reviewer", "review", "finish:reviewer", "prepare:deployer", "deploy", "finish:deployer",
        "prepare:recetteur", "recette", "finish:recetteur", "prepare:fixer", "fix", "finish:fixer", "level",
        "set-status", "prepare:deployer", "redeploy", "finish:deployer", "prepare:recetteur", "recette",
        "finish:recetteur"]
    assert out["result"]["reason"] == "await_validation"
    assert_clean_role_prompts(out)
    calls = out["calls"]
    for i, c in enumerate(calls):
        if c["label"].startswith(ROLE_LABELS):
            assert calls[i - 1]["label"].startswith("prepare:") and calls[i + 1]["label"].startswith("finish:")
            assert calls[i - 1]["phase"] == c["phase"] == calls[i + 1]["phase"]
            assert calls[i - 1]["agentType"] == calls[i + 1]["agentType"] == "general-purpose"
    assert "--status reviewed" in step(out, "finish:reviewer")["prompt"]
    assert "--status deployed" in step(out, "finish:deployer")["prompt"]
    assert "--status" not in step(out, "finish:recetteur", 0)["prompt"]
    assert "--status recette_ok" in step(out, "finish:recetteur", 1)["prompt"]
    # the fixer's Finish only publishes: reviewed comes after the check of the published code
    assert "--status" not in step(out, "finish:fixer")["prompt"]
    assert step(out, "level", 1)["phase"] == step(out, "set-status")["phase"] == "Recette"
    assert "--remote origin`" in step(out, "level", 1)["prompt"]
    assert "`sdlc --project DEMO set-status DEMO-E-1 reviewed`" in step(out, "set-status")["prompt"]
    assert "--status deployed" in step(out, "finish:deployer", 1)["prompt"]
    prep = step(out, "prepare:reviewer")["prompt"]
    assert "`sdlc --project DEMO run init DEMO-E-1 --agent reviewer --branch feat/DEMO-E-1 --base main`" in prep
    assert [c["phase"] for c in calls if c["label"].startswith("prepare:")] == \
        ["Review", "Deploy", "Recette", "Recette", "Recette", "Recette"]
    assert "Prepare" not in [c["phase"] for c in calls]
    assert "git -C /runs/1/rw/code/app-repo diff main...HEAD" in step(out, "review")["prompt"]


def test_rw_fixer_repro_from_prepare_not_verdict(tmp_path):
    out = harness(tmp_path, fix_loop_rw())
    p = step(out, "prepare:fixer")["prompt"]
    assert "--status implemented --repro 20260101-000000-000003`" in p      # run of the tester's Prepare
    assert "forged-uid" not in p and "--repro-dir" not in p


def test_rw_prepare_failed_stops(tmp_path):
    sc = fix_loop_rw()
    sc["responses"]["prepare:deployer:"] = [{"error": "run_workspace_disabled:--branch"}]
    out = harness(tmp_path, sc)
    assert labels(out) == ["level", "prepare:reviewer", "review", "finish:reviewer", "prepare:deployer"]
    assert out["result"] == {"stopped_at": "deploy", "reason": "needs_human", "detail": "prepare_failed",
                             "prepare": {"error": "run_workspace_disabled:--branch"}}


def test_rw_finish_rejected_stops(tmp_path):
    sc = fix_loop_rw()
    sc["responses"]["finish:reviewer:"] = [{"state": "rejected", "reasons": ["in_modified:repos/web-repo"]}]
    out = harness(tmp_path, sc)
    assert labels(out) == ["level", "prepare:reviewer", "review", "finish:reviewer"]
    assert out["result"]["detail"] == "finish_rejected" and out["result"]["stopped_at"] == "review"
    assert out["result"]["reasons"] == ["in_modified:repos/web-repo"]
    sc["responses"]["finish:reviewer:"] = [{"run_uid": "x", "already": "published"}]
    assert harness(tmp_path, sc)["result"]["reason"] == "await_validation"


# --- process level checked on the diff before the review ---

RAISED_ROUTED = {"level_before": "allégé", "floor": "renforcé", "level": "renforcé", "raised": True,
                 "routed": "implemented → spec_tech", "triggers": [{"level": "renforcé", "reason": "auth"}]}


@pytest.mark.parametrize("rw", [True, False])
def test_level_raised_and_routed_stops_before_the_review(tmp_path, rw):
    sc = fix_loop_rw() if rw else json.loads((JS / "scenarios" / "off_happy.json").read_text())
    sc["responses"]["level:"] = [RAISED_ROUTED]
    out = harness(tmp_path, sc)
    assert labels(out) == (["level"] if rw else ["prepare", "level"])
    assert out["result"] == {"stopped_at": "review", "reason": "needs_human", "detail": "process_level_raised",
                             "level": RAISED_ROUTED}


@pytest.mark.parametrize("reply", [
    {"level_before": "standard", "floor": "renforcé", "level": "renforcé", "raised": True, "routed": None},
    {"level_before": "allégé", "floor": "allégé", "level": "allégé", "raised": False, "routed": None},
    {"error": "repository not found: /repos/app-repo"},
    {"error": "repository not found: /repos/app-repo", "process_level": "standard"},
    None,
])
def test_level_not_routed_lets_the_review_run(tmp_path, reply):
    sc = fix_loop_rw()
    sc["responses"]["level:"] = [reply]
    out = harness(tmp_path, sc)
    assert labels(out)[:4] == ["level", "prepare:reviewer", "review", "finish:reviewer"]
    assert out["result"]["reason"] == "await_validation"


def test_level_prompt_reads_the_story_branch_in_the_right_repository(tmp_path):
    rw = step(harness(tmp_path, fix_loop_rw()), "level")
    assert rw["agentType"] == "general-purpose" and rw["phase"] == "Review"
    assert ("`sdlc --project DEMO check-level DEMO-E-1 --repo app-repo=/repos/app-repo --base main "
            "--head feat/DEMO-E-1 --remote origin`") in rw["prompt"]
    assert "/data/demo" not in rw["prompt"]
    off = step(harness(tmp_path, json.loads((JS / "scenarios" / "off_happy.json").read_text())), "level")
    assert "--repo app-repo=/wt/app-repo --base main --head feat/DEMO-E-1`" in off["prompt"]


def test_the_level_is_checked_after_every_fix_never_on_promote(tmp_path):
    out = harness(tmp_path, json.loads((JS / "scenarios" / "off_fix_from.json").read_text()))
    assert labels(out)[:5] == ["prepare", "fix", "level", "set-status", "redeploy"]
    assert step(out, "level")["phase"] == "Recette"
    out = harness(tmp_path, json.loads((JS / "scenarios" / "off_fix_loop.json").read_text()))
    assert labels(out).count("level") == 2 and labels(out).index("set-status") == labels(out).index("fix") + 2
    assert "level" not in labels(harness(tmp_path, json.loads((JS / "scenarios" / "off_promote.json").read_text())))


def test_the_off_mode_fixer_no_longer_moves_the_story_to_reviewed(tmp_path):
    out = harness(tmp_path, json.loads((JS / "scenarios" / "off_fix_loop.json").read_text()))
    p = step(out, "fix")["prompt"]
    assert "set-status DEMO-E-1 implemented" in p and "set-status DEMO-E-1 reviewed" not in p


@pytest.mark.parametrize("rw", [True, False])
def test_a_fix_that_raises_the_level_stops_before_the_redeploy(tmp_path, rw):
    sc = fix_loop_rw() if rw else json.loads((JS / "scenarios" / "off_fix_loop.json").read_text())
    ok = {"level_before": "allégé", "floor": "allégé", "level": "allégé", "raised": False, "routed": None}
    sc["responses"]["level:"] = [ok, RAISED_ROUTED]
    out = harness(tmp_path, sc)
    assert labels(out)[-1] == "level" and "set-status" not in labels(out)
    assert labels(out).count("redeploy") == 0
    assert out["result"] == {"stopped_at": "recette", "reason": "needs_human", "detail": "process_level_raised",
                             "level": RAISED_ROUTED}


@pytest.mark.parametrize("rw", [True, False])
def test_a_check_that_cannot_run_in_process_allege_stops(tmp_path, rw):
    sc = fix_loop_rw() if rw else json.loads((JS / "scenarios" / "off_happy.json").read_text())
    failed = {"error": "repository not found: /repos/app-repo", "process_level": "allégé"}
    sc["responses"]["level:"] = [failed]
    out = harness(tmp_path, sc)
    assert labels(out) == (["level"] if rw else ["prepare", "level"])
    assert out["result"] == {"stopped_at": "review", "reason": "needs_human",
                             "detail": "process_level_check_failed", "level": failed}


@pytest.mark.parametrize("rw", [True, False])
def test_a_refused_transition_after_a_fix_stops(tmp_path, rw):
    sc = fix_loop_rw() if rw else json.loads((JS / "scenarios" / "off_fix_loop.json").read_text())
    refused = {"error": "level_check_required"}
    sc["responses"]["set-status:"] = [refused]
    out = harness(tmp_path, sc)
    assert labels(out)[-1] == "set-status" and "redeploy" not in labels(out)
    assert out["result"] == {"stopped_at": "recette", "reason": "needs_human", "detail": "transition_refused",
                             "status": refused}


def test_rw_fix_not_fixed_stops(tmp_path):
    sc = fix_loop_rw()
    sc["responses"]["fix:"] = [{"fixed": False}]
    out = harness(tmp_path, sc)
    assert labels(out)[-3:] == ["prepare:fixer", "fix", "finish:fixer"]
    assert "--status" not in step(out, "finish:fixer")["prompt"]
    assert out["result"] == {"stopped_at": "recette", "reason": "needs_human", "detail": "fix_failed",
                             "fix": {"fixed": False}}


def test_rw_redeploy_failed_stops(tmp_path):
    sc = fix_loop_rw()
    sc["responses"]["redeploy:"] = [{"ok": False, "note": "down"}]
    out = harness(tmp_path, sc)
    assert labels(out)[-3:] == ["prepare:deployer", "redeploy", "finish:deployer"]
    assert "--status" not in step(out, "finish:deployer", 1)["prompt"]
    assert out["result"]["detail"] == "redeploy_failed"


def test_rw_review_non_conform_and_human_gate(tmp_path):
    sc = fix_loop_rw()
    sc["responses"]["review:"] = [{"conform": False, "violations": ["x"]}]
    out = harness(tmp_path, sc)
    assert labels(out) == ["level", "prepare:reviewer", "review", "finish:reviewer"]
    assert "--status" not in step(out, "finish:reviewer")["prompt"] and out["result"]["reason"] == "needs_human"
    sc = fix_loop_rw()
    sc["args"]["review"] = "human"
    out = harness(tmp_path, sc)
    assert labels(out) == ["level", "prepare:reviewer", "review", "finish:reviewer"]
    assert out["result"]["reason"] == "await_review"


# --- AC19: fixFrom and promote in RW ---

def test_ac19_fix_from_and_promote_rw(tmp_path):
    sc = fix_loop_rw()
    sc["args"]["fixFrom"] = "/scratch/repro-manual"
    out = harness(tmp_path, sc)
    assert labels(out)[:3] == ["prepare:fixer", "fix", "finish:fixer"]
    p = step(out, "prepare:fixer")["prompt"]
    assert "--status implemented --repro-dir /scratch/repro-manual`" in p and "--repro " not in p
    assert_clean_role_prompts(out)
    sc = {"args": dict(ARGS, promote=True), "responses": {
        "promote:": [{"ok": True, "version": "v3"}], "recette-main:": [{"pass": True}]}}
    out = harness(tmp_path, sc)
    assert labels(out) == ["prepare:promote", "promote", "finish:promote", "prepare:recette-main", "recette-main",
                           "finish:recette-main"]
    assert {c["phase"] for c in out["calls"]} == {"Promote"}
    assert "--status" not in step(out, "finish:promote")["prompt"]
    assert "--status" not in step(out, "finish:recette-main")["prompt"]
    assert "--agent deployer --phase promote --branch" in step(out, "prepare:promote")["prompt"]
    assert "--agent recetteur --phase recette-main --branch" in step(out, "prepare:recette-main")["prompt"]
    assert_clean_role_prompts(out)
    assert "remote get-url origin" in step(out, "promote")["prompt"]
    assert out["result"]["reason"] == "done"


# --- AC14: end to end on the throwaway DEMO project (--exec) ---

def test_ac14_end_to_end_exec(tmp_path, monkeypatch):
    from test_run_clone import make_code_demo
    cd = make_code_demo(tmp_path, monkeypatch)
    env = dict(os.environ)
    env["SDLC_CMD"] = f"{sys.executable} -m sdlc.cli"
    env["PYTHONPATH"] = str(REPO / "tooling") + os.pathsep + env.get("PYTHONPATH", "")
    sc = {"args": dict(ARGS, sdlcRoot=str(cd.data)), "responses": {
        "review:": [{"$reply": {"conform": True}, "$doc": "review"}],
        "deploy:": [{"$reply": {"ok": True, "version": "v1"}, "$doc": "deploy"}],
        "recette:": [{"$reply": {"pass": False, "repro": "run:{RUN_UID}"}, "$doc": "acceptance",
                      "$files": {"rw/out/sources/repro/steps.md": "# steps\n1. open the page\n"}},
                     {"$reply": {"pass": True}, "$doc": "acceptance"}],
        "fix:": [{"$reply": {"fixed": True, "commit": "stub"}, "$doc": "implement", "$commit": "fix: stub fixer"}],
        "redeploy:": [{"$reply": {"ok": True, "version": "v2"}, "$doc": "deploy"}]}}
    out = harness(tmp_path, sc, exec_mode=True, env=env)
    assert out["result"]["reason"] == "await_validation", json.dumps(out["calls"][-1], indent=1)
    fins = [c for c in out["calls"] if c["label"].startswith("finish:")]
    assert len(fins) == 6
    assert cd.status() == "recette_ok"
    story = cd.data / "DEMO-E" / "stories" / "DEMO-E-1"
    for doc, rounds in (("acceptance", 2), ("deploy", 2), ("review", 1), ("implement", 1)):
        text = (story / f"{doc}.md").read_text()
        assert len(re.findall(r"^<!-- round", text, re.M)) == rounds, doc
    log = subprocess.run(["git", "-C", str(cd.remote()), "log", "-1", "--format=%s", "feat/DEMO-E-1"],
                         capture_output=True, text=True).stdout.strip()
    assert log == "fix: stub fixer"
    lst = subprocess.run([sys.executable, "-m", "sdlc.cli", "--project", "DEMO", "run", "list", "DEMO-E-1"],
                         capture_output=True, text=True, env=env)
    rows = json.loads(lst.stdout)
    assert len(rows) == 6 and [r for r in rows if r["root"] is not None] == []
    fixer = [c for c in out["calls"] if c["label"] == "prepare:fixer:DEMO-E-1"][0]["prompt"]
    uid = re.search(r"--repro (\S+)`", fixer).group(1)
    assert (cd.data / "runs" / uid / "out" / "sources" / "repro" / "steps.md").is_file()
    for c in role_calls(out):
        assert str(cd.data) not in c["prompt"] and "/stories/" not in c["prompt"]


def _light_demo(tmp_path, monkeypatch, files: dict[str, str]):
    """DEMO in process allégé, the story's code committed on its branch in the project repository."""
    from test_run_clone import make_code_demo
    cd = make_code_demo(tmp_path, monkeypatch)
    (cd.data / "DEMO-E" / "decisions.md").write_text(
        "# DEMO-E — décisions\n\n| # | Décision | Choix | Source |\n|---|---|---|---|\n"
        "| D1 | Niveau de process | allégé | proposé par Harry, à confirmer |\n")
    repo = tmp_path / "app-repo"
    git = lambda *a: subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *a],
                                    check=True, capture_output=True)
    git("checkout", "-q", "-b", "feat/DEMO-E-1")
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    git("add", "-A")
    git("commit", "-q", "-m", "story code")
    git("push", "-q", "origin", "feat/DEMO-E-1")
    git("checkout", "-q", "main")
    env = dict(os.environ)
    env["SDLC_CMD"] = f"{sys.executable} -m sdlc.cli"
    env["PYTHONPATH"] = str(REPO / "tooling") + os.pathsep + env.get("PYTHONPATH", "")
    sc = {"args": dict(ARGS, sdlcRoot=str(cd.data), repo=str(repo)), "responses": {
        "review:": [{"$reply": {"conform": True}, "$doc": "review"}],
        "deploy:": [{"$reply": {"ok": True, "version": "v1"}, "$doc": "deploy"}],
        "recette:": [{"$reply": {"pass": True}, "$doc": "acceptance"}]}}
    return cd, sc, env


def test_exec_light_feature_small_change_is_checked_then_reviewed(tmp_path, monkeypatch):
    """Real run: `check-level` confirms `allégé`, then the real `run finish --status reviewed` passes the guard."""
    cd, sc, env = _light_demo(tmp_path, monkeypatch, {"web/Hello.tsx": "export const Hello = () => 'bonjour'\n"})
    out = harness(tmp_path, sc, exec_mode=True, env=env)
    assert out["result"]["reason"] == "await_validation", json.dumps(out["calls"][-1], indent=1)
    assert labels(out)[0] == "level" and cd.status() == "recette_ok"
    recs = [json.loads(line) for line in (cd.data / "DEMO-E" / "process-level-checks.jsonl").read_text().splitlines()]
    assert len(recs) == 1 and recs[0]["raised"] is False and recs[0]["level"] == "allégé"
    assert recs[0]["code_files"] == 1 and recs[0]["refs"][0]["head"] == "origin/feat/DEMO-E-1"


def test_exec_light_feature_touching_auth_goes_back_to_spec_tech(tmp_path, monkeypatch):
    """Real run: the diff touches permissions -> level raised to `renforcé`, story back in spec_tech, no review."""
    cd, sc, env = _light_demo(tmp_path, monkeypatch, {"api/auth/permissions.py": "ADMIN_ONLY = True\n"})
    out = harness(tmp_path, sc, exec_mode=True, env=env)
    assert labels(out) == ["level"]
    res = out["result"]
    assert (res["stopped_at"], res["reason"], res["detail"]) == ("review", "needs_human", "process_level_raised")
    assert (res["level"]["level_before"], res["level"]["level"]) == ("allégé", "renforcé")
    assert cd.status() == "spec_tech"
    decisions = (cd.data / "DEMO-E" / "decisions.md").read_text()
    assert "| D2 | Niveau de process | renforcé | relevé par le contrôle du diff (DEMO-E-1) :" in decisions


def _fix_round(sc: dict, files: dict[str, str] | None = None) -> None:
    """One failed acceptance test, then a fix (committed in the run, with `files` under its code), then green."""
    sc["responses"]["recette:"] = [
        {"$reply": {"pass": False, "repro": "run:{RUN_UID}"}, "$doc": "acceptance",
         "$files": {"rw/out/sources/repro/steps.md": "# steps\n1. open the page\n"}},
        {"$reply": {"pass": True}, "$doc": "acceptance"}]
    fix = {"$reply": {"fixed": True, "commit": "stub"}, "$doc": "implement", "$commit": "fix: stub fixer"}
    if files:
        fix["$files"] = {f"rw/code/app-repo/{rel}": text for rel, text in files.items()}
    sc["responses"]["fix:"] = [fix]
    sc["responses"]["redeploy:"] = [{"$reply": {"ok": True, "version": "v2"}, "$doc": "deploy"}]


def _git_out(repo: Path, *a: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, check=True).stdout.strip()


def test_exec_light_feature_fix_is_checked_on_the_published_code(tmp_path, monkeypatch):
    """Real run: the fix is pushed to the remote only; the check after it reads that code, then reviewed passes."""
    cd, sc, env = _light_demo(tmp_path, monkeypatch, {"web/Hello.tsx": "export const Hello = () => 'bonjour'\n"})
    local = _git_out(tmp_path / "app-repo", "rev-parse", "refs/heads/feat/DEMO-E-1")
    _fix_round(sc)
    out = harness(tmp_path, sc, exec_mode=True, env=env)
    assert out["result"]["reason"] == "await_validation", json.dumps(out["calls"][-3:], indent=1)
    assert labels(out).count("level") == 2 and "set-status" in labels(out) and cd.status() == "recette_ok"
    recs = [json.loads(line) for line in (cd.data / "DEMO-E" / "process-level-checks.jsonl").read_text().splitlines()]
    published = _git_out(cd.remote(), "rev-parse", "refs/heads/feat/DEMO-E-1")
    assert recs[0]["refs"][0]["head_sha"] == local != published       # the local branch never moved
    assert recs[1]["refs"][0]["head_sha"] == published and recs[1]["code_files"] == 2
    assert _git_out(tmp_path / "app-repo", "rev-parse", "refs/heads/feat/DEMO-E-1") == local


def test_exec_light_feature_fix_touching_auth_goes_back_to_spec_tech(tmp_path, monkeypatch):
    """Real run: a fix that adds a login module raises the level; the story is not moved to reviewed."""
    cd, sc, env = _light_demo(tmp_path, monkeypatch, {"web/Hello.tsx": "x\n"})
    _fix_round(sc, {"api/auth/session.py": "TTL = 60\n"})
    out = harness(tmp_path, sc, exec_mode=True, env=env)
    res = out["result"]
    assert (res["stopped_at"], res["detail"]) == ("recette", "process_level_raised"), json.dumps(res, indent=1)
    assert (res["level"]["level_before"], res["level"]["level"]) == ("allégé", "renforcé")
    assert labels(out)[-1] == "level" and "set-status" not in labels(out)
    assert cd.status() == "spec_tech"


def test_exec_light_feature_without_the_check_cannot_be_reviewed(tmp_path, monkeypatch):
    """The guard is in the engine, not in the workflow: a run that skips the check is refused at `run finish`."""
    cd, sc, env = _light_demo(tmp_path, monkeypatch, {"web/Hello.tsx": "x\n"})
    sc["responses"]["level:"] = [{"error": "check skipped"}]
    out = harness(tmp_path, sc, exec_mode=True, env=env)
    assert out["result"]["stopped_at"] == "review" and out["result"]["detail"] == "finish_rejected"
    assert out["result"]["reasons"] == ["status_invalid:implemented->reviewed:level_check_required"]
    assert cd.status() == "implemented"


# --- agents and skills: section "Workspace de run" ---

AGENTS = ["reviewer", "recetteur", "deployer", "fixer", "demo", "e2e-author", "nonreg-runner"]
SKILLS = ["deploy-jenkins", "recette", "recette-ui"]


def _section(text: str) -> str | None:
    m = re.search(r"^## Workspace de run\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1) if m else None


@pytest.mark.parametrize("path", [f"claude/agents/{a}.md" for a in AGENTS] +
                         [f"claude/skills/{s}/SKILL.md" for s in SKILLS])
def test_agents_have_run_workspace_section(path):
    sec = _section((REPO / path).read_text())
    assert sec is not None, path
    assert "sdlc doc add" in sec and "stories/" not in sec and "rw/scratch/" in sec
    assert "IN" in sec and "OUT" in sec and "CODE" in sec
    if path.endswith("nonreg-runner.md"):
        assert "sdlc doc add nonreg" in sec
    if path.endswith("deployer.md") or "deploy-jenkins" in path:
        assert "CODE" in sec and "bind-mount" in sec


def test_run_story_passes_run_workspace_only_when_configured():
    text = (REPO / "claude" / "commands" / "run-story.md").read_text()
    assert "runWorkspace: true" in text and ".runWorkspace == true" in text
