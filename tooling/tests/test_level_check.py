"""Process-level check on the real diff (`sdlc check-level`): fixed rules on the paths a story touched.

Pure rules first (classification of a path, the floor a diff sets, the project's own rules), then the diff read
from a real git repository, then the CLI end to end on a data repository: the level raised in `decisions.md`, the
story of a feature in `allégé` routed back to `spec_tech`, every check recorded, and the guard that keeps a story of
a feature in `allégé` from reaching `reviewed` unchecked.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from sdlc import cli, gates
from sdlc import level_check as lc
from sdlc.level_check import DiffFile, Rules, assess


def F(path: str, added: int = 3, deleted: int = 1, repo: str = "app") -> DiffFile:
    return DiffFile(repo, path, added, deleted)


def reasons(files, rules=None) -> tuple[str, set[str]]:
    floor, triggers, _ = assess(files, rules)
    return floor, {t.reason for t in triggers}


# --- path classification ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("path,tokens", [
    ("src/auth/UserPermissions.java", {"src", "auth", "user", "permissions"}),
    ("web/src/LoginForm.tsx", {"web", "src", "login", "form"}),
    ("api/oauth2_client.py", {"api", "oauth", "2", "client"}),
    ("pkg/HTTPServer.go", {"pkg", "http", "server"}),
    (".github/workflows/ci.yml", {"github", "workflows", "ci"}),
])
def test_path_tokens_split_segments_and_camel_case(path, tokens):
    assert lc.path_tokens(path) == tokens


@pytest.mark.parametrize("path,test,doc,lock", [
    ("tests/test_login.py", True, False, False),
    ("src/login_test.go", True, False, False),
    ("web/src/Login.test.tsx", True, False, False),
    ("web/src/Login.spec.ts", True, False, False),
    ("src/test/java/AuthServiceTest.java", True, False, False),
    ("src/__tests__/auth.js", True, False, False),
    ("docs/security.md", False, True, False),
    ("SECURITY.md", False, True, False),
    ("docs/diagram.png", False, True, False),
    ("notes.txt", False, False, False),
    ("CMakeLists.txt", False, False, False),
    ("package-lock.json", False, False, True),
    ("services/api/uv.lock", False, False, True),
    ("src/auth/service.py", False, False, False),
])
def test_tests_docs_and_lock_files_are_told_apart(path, test, doc, lock):
    assert (lc.is_test(path), lc.is_doc(path), lc.is_lock(path)) == (test, doc, lock)
    assert lc.is_code(path) == (not (test or doc or lock))


# --- the floor a diff sets (pure) -------------------------------------------------------------------------------

def test_a_small_isolated_change_stays_light():
    floor, triggers, facts = assess([F("web/src/pages/Hello.tsx", 40, 0), F("web/src/pages/Hello.test.tsx", 30, 0)])
    assert floor == "allégé" and triggers == []
    assert facts == {"repos": ["app"], "files": 2, "lines": 70, "code_files": 1, "code_lines": 40}


def test_an_empty_diff_stays_light():
    assert assess([]) == ("allégé", [], {"repos": [], "files": 0, "lines": 0, "code_files": 0, "code_lines": 0})


@pytest.mark.parametrize("path,reason", [
    ("src/main/java/com/acme/security/JwtFilter.java", "auth"),
    ("api/routes/permissions.py", "auth"),
    ("web/src/LoginPage.tsx", "auth"),
    ("platform/keycloak/realm.json", "auth"),
    ("billing/invoice_service.py", "money"),
    ("web/src/checkout/Cart.tsx", "money"),
    ("users/gdpr_export.py", "personal_data"),
    ("src/PersonalDataForm.tsx", "personal_data"),
])
def test_sensitive_paths_set_a_reinforced_floor(path, reason):
    floor, found = reasons([F(path)])
    assert floor == "renforcé" and reason in found


@pytest.mark.parametrize("path", [
    "db/migrations/0042_add_column.py",
    "alembic/versions/abc_add.py",
    "src/main/resources/db/liquibase/changes.xml",
    "db/V3__add_due_date.sql",
    "sql/0042_add_column.sql",
])
def test_a_migration_sets_a_standard_floor_never_reinforced(path):
    """The path says the schema changes, not whether existing data is rewritten: out of `allégé`, and `renforcé`
    stays the framing's call (a `renforcé` floor would re-raise a feature a human set back to `standard`)."""
    assert reasons([F(path)]) == ("standard", {"migration"})


@pytest.mark.parametrize("path", [
    "tests/auth/test_login.py",            # a test of the auth code: the code it tests is what counts
    "docs/security.md",                    # a document about security
    "web/src/ui/tokens.css",               # design tokens, not auth tokens
    "web/src/components/RoleBadge.tsx",    # "role" alone is not a trigger
    "CHANGELOG.md",                        # not a migration changelog
    "web/src/pages/Author.tsx",            # "author" is not "auth": whole tokens only
    "src/session_timer_display.ts",
    "reports/monthly_totals.sql",          # a query, not a migration
])
def test_false_positive_guards(path):
    assert reasons([F(path)]) == ("allégé", set())


@pytest.mark.parametrize("path,reason", [
    ("package.json", "dependencies"),
    ("services/api/pyproject.toml", "dependencies"),
    ("requirements-dev.txt", "dependencies"),
    ("pom.xml", "dependencies"),
    ("Dockerfile", "infra"),
    ("docker-compose.override.yml", "infra"),
    (".github/workflows/ci.yml", "infra"),
    ("azure-pipelines-ci.yml", "infra"),
    ("infra/main.tf", "infra"),
    ("helm/values.yaml", "infra"),
])
def test_dependencies_and_infrastructure_set_a_standard_floor(path, reason):
    assert reasons([F(path)]) == ("standard", {reason})


def test_a_lock_file_alone_is_not_a_dependency_change():
    assert reasons([F("package-lock.json", 900, 300)]) == ("allégé", set())


def test_several_repositories_set_a_standard_floor():
    floor, triggers, facts = assess([F("a.ts", repo="web"), F("b.py", repo="api")])
    assert floor == "standard" and [(t.reason, t.paths) for t in triggers] == [("repos", ["api", "web"])]
    assert facts["repos"] == ["api", "web"]


def test_size_threshold_counts_code_only():
    nine = [F(f"src/m{i}.py", 5, 0) for i in range(9)]
    assert reasons(nine) == ("standard", {"size"})
    eight = [F(f"src/m{i}.py", 5, 0) for i in range(8)]
    assert reasons(eight) == ("allégé", set())
    assert reasons([F("src/big.py", 301, 0)]) == ("standard", {"size"})
    assert reasons([F("src/big.py", 200, 100)]) == ("allégé", set())
    # tests, docs and lock files do not make a change big
    padded = [F("src/x.py", 50, 0), F("tests/test_x.py", 2000, 0), F("docs/x.md", 500, 0), F("uv.lock", 900, 0)]
    floor, triggers, facts = assess(padded)
    assert floor == "allégé" and facts["code_lines"] == 50 and facts["lines"] == 3450


def test_the_highest_floor_wins_and_triggers_are_ordered():
    floor, triggers, _ = assess([F("package.json"), F("src/auth/login.py"), F("db/migrations/1.sql")])
    assert floor == "renforcé"
    assert [t.level for t in triggers] == ["renforcé", "standard", "standard"]
    assert [t.reason for t in triggers] == ["auth", "dependencies", "migration"]
    auth = next(t for t in triggers if t.reason == "auth")
    assert auth.label == "authentification ou droits" and auth.paths == ["app:src/auth/login.py"]


# --- the project's own rules ------------------------------------------------------------------------------------

def test_project_rules_add_paths_change_thresholds_and_ignore():
    rules = Rules.from_config({"process_level": {
        "max_files": 2, "max_lines": 50, "renforcé": ["src/core/ledger/*"], "standard": ["src/shared/*"],
        "ignore": ["generated/*"]}})
    assert reasons([F("src/core/ledger/entry.py")], rules) == ("renforcé", {"project"})
    assert reasons([F("src/shared/util.py")], rules) == ("standard", {"project_standard"})
    assert reasons([F("src/a.py"), F("src/b.py"), F("src/c.py")], rules) == ("standard", {"size"})
    assert reasons([F("src/a.py", 51, 0)], rules) == ("standard", {"size"})
    # an ignored path is left out of every rule, sensitive tokens included
    assert reasons([F("generated/auth_client.py", 5000, 0)], rules) == ("allégé", set())


def test_project_rules_accept_the_unaccented_key_and_default_without_a_block():
    assert Rules.from_config({"process_level": {"renforce": ["x/*"]}}).reinforced_paths == ("x/*",)
    assert Rules.from_config({}) == Rules() == Rules.from_config(None)


@pytest.mark.parametrize("block", [
    "oui", {"max_files": -1}, {"max_lines": "300"}, {"max_files": True}, {"renforcé": "src/*"},
    {"standard": [1, 2]},
])
def test_bad_project_rules_are_refused(block):
    with pytest.raises(lc.LevelCheckError) as e:
        Rules.from_config({"process_level": block})
    assert e.value.code == "bad_config"


# --- reading a real diff ----------------------------------------------------------------------------------------

def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                          check=True, capture_output=True, text=True).stdout


def make_repo(path: Path) -> Path:
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", "main")
    (path / "README.md").write_text("demo\n")
    (path / "src").mkdir()
    (path / "src" / "old_name.py").write_text("x = 1\n" * 10)
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", "base")
    git(path, "checkout", "-q", "-b", "feat/E-1")
    return path


def commit(repo: Path, files: dict[str, str | bytes], message: str = "change") -> None:
    for rel, content in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content) if isinstance(content, bytes) else p.write_text(content)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)


def test_diff_files_reads_the_branch_since_its_merge_base(tmp_path):
    repo = make_repo(tmp_path / "app")
    commit(repo, {"web/Hello.tsx": "a\nb\nc\n", "img/logo.png": b"\x89PNG\x00\x01\x02", "dir with space/é.ts": "x\n"})
    git(repo, "mv", "src/old_name.py", "src/new_name.py")
    git(repo, "-c", "user.name=t", "commit", "-q", "-m", "rename")
    # a commit on main after the branch point is NOT part of the story's diff
    git(repo, "checkout", "-q", "main")
    commit(repo, {"src/auth/login.py": "secret\n"}, "main moves on")
    git(repo, "checkout", "-q", "feat/E-1")
    files, info = lc.diff_files(repo, "main", "HEAD", "app")
    got = {f.path: (f.added, f.deleted) for f in files}
    assert got == {"web/Hello.tsx": (3, 0), "img/logo.png": (0, 0), "dir with space/é.ts": (1, 0),
                   "src/old_name.py": (0, 10), "src/new_name.py": (10, 0)}
    assert info["name"] == "app" and len(info["head_sha"]) == 40 and info["base"] == "main"
    assert assess(files)[0] == "allégé"


@pytest.mark.parametrize("base,head,code", [
    ("-p", "HEAD", "bad_ref"), ("main", "--output=/tmp/x", "bad_ref"), ("ma in", "HEAD", "bad_ref"),
    ("", "HEAD", "bad_ref"), ("nope", "HEAD", "git_failed"), ("main", "nope", "git_failed"),
])
def test_diff_files_refuses_bad_references(tmp_path, base, head, code):
    repo = make_repo(tmp_path / "app")
    with pytest.raises(lc.LevelCheckError) as e:
        lc.diff_files(repo, base, head)
    assert e.value.code == code


def _published(tmp_path: Path) -> tuple[Path, Path]:
    """A remote with the story branch, and a local clone whose `feat/E-1` stays behind what was pushed since."""
    remote = make_repo(tmp_path / "remote")
    commit(remote, {"web/a.tsx": "x\n"})
    local = tmp_path / "local"
    git(tmp_path, "clone", "-q", "--branch", "feat/E-1", str(remote), str(local))
    commit(remote, {"api/auth/session.py": "TTL = 60\n"}, "pushed by a run")
    return remote, local


@pytest.mark.parametrize("base", ["main", "origin/main"])
def test_with_a_remote_the_published_branch_is_read_not_the_local_one(tmp_path, base):
    remote, local = _published(tmp_path)
    files, info = lc.diff_files(local, base, "feat/E-1", "app", remote="origin")
    assert {f.path for f in files} == {"web/a.tsx", "api/auth/session.py"}
    assert (info["base"], info["head"]) == ("origin/main", "origin/feat/E-1")
    assert info["head_sha"] == git(remote, "rev-parse", "feat/E-1").strip()
    assert git(local, "rev-parse", "feat/E-1").strip() != info["head_sha"]     # the local branch is left alone
    assert {f.path for f in lc.diff_files(local, "origin/main", "feat/E-1")[0]} == {"web/a.tsx"}


@pytest.mark.parametrize("remote,head,code", [
    ("-x", "feat/E-1", "bad_ref"), ("origin", "HEAD~1", "bad_ref"), ("origin", "refs/tags/v1", "bad_ref"),
    ("origin", "feat/absent", "fetch_failed"), ("upstream", "feat/E-1", "fetch_failed"),
])
def test_with_a_remote_only_branches_of_a_known_remote_are_read(tmp_path, remote, head, code):
    _, local = _published(tmp_path)
    with pytest.raises(lc.LevelCheckError) as e:
        lc.diff_files(local, "main", head, remote=remote)
    assert e.value.code == code


def test_diff_files_refuses_a_missing_repository(tmp_path):
    with pytest.raises(lc.LevelCheckError) as e:
        lc.diff_files(tmp_path / "absent", "main")
    assert e.value.code == "repo_not_found"


# --- the CLI end to end on a data repository --------------------------------------------------------------------

def sdlc(ws: Path, monkeypatch, capsys, *argv: str) -> tuple[int, dict, dict]:
    monkeypatch.setenv("SDLC_WORKSPACE", str(ws))
    rc = cli.main(list(argv))
    cap = capsys.readouterr()
    out = json.loads(cap.out) if cap.out.strip() else {}
    err = json.loads(cap.err) if cap.err.strip() else {}
    return rc, out, err


@pytest.fixture
def env(tmp_path, monkeypatch, capsys):
    ws = tmp_path / "data"
    ws.mkdir()
    repo = make_repo(tmp_path / "app")

    def run(*argv):
        return sdlc(ws, monkeypatch, capsys, *argv)

    def setup(level: str | None, stories=("E-1",), at="implemented"):
        assert run("create-epic", "E", "Demo")[0] == 0
        if level:
            (ws / "E" / "decisions.md").write_text(
                f"# E — décisions\n\n| # | Décision | Choix | Source |\n|---|---|---|---|\n"
                f"| D1 | Niveau de process | {level} | proposé par Harry, à confirmer |\n")
        path = {"implemented": ["spec_tech", "feature_validated", "implemented"],
                "feature_validated": ["spec_tech", "feature_validated"]}
        for sid in stories:
            assert run("create-ticket", "E", sid, "story")[0] == 0
            for st in path[at if sid == stories[0] else "feature_validated"]:
                rc, _, err = run("set-status", sid, st)
                assert rc == 0, err

    def check(story="E-1", *extra):
        return run("check-level", story, "--repo", f"app={repo}", "--base", "main", *extra)

    return type("Env", (), {"ws": ws, "repo": repo, "run": staticmethod(run), "setup": staticmethod(setup),
                            "check": staticmethod(check)})


def status(env, sid="E-1") -> str:
    return env.run("get", sid)[1]["status"]


def records(env) -> list[dict]:
    return [json.loads(line) for line in (env.ws / "E" / lc.CHECKS_FILE).read_text().splitlines()]


def test_light_feature_with_a_small_change_is_confirmed_and_may_be_reviewed(env):
    env.setup("allégé")
    commit(env.repo, {"web/src/pages/Hello.tsx": "export const Hello = () => 'bonjour'\n"})
    # without the check, the guard refuses the review
    rc, _, err = env.run("set-status", "E-1", "reviewed")
    assert rc == 1 and err["code"] == "level_check_required" and "check-level E-1" in err["error"]
    assert env.run("status", "E")[1]["tickets"][0]["awaiting"].startswith("process allégé : contrôle du diff")
    rc, out, err = env.check()
    assert rc == 0, err
    assert (out["level_before"], out["floor"], out["level"], out["raised"], out["routed"]) == \
        ("allégé", "allégé", "allégé", False, None)
    assert "decision" not in out and out["code_files"] == 1
    assert gates.process_level(env.ws, "E") == "allégé"
    assert len(records(env)) == 1 and records(env)[0]["refs"][0]["head_sha"] == git(env.repo, "rev-parse", "HEAD").strip()
    assert env.run("status", "E")[1]["tickets"][0]["awaiting"] != lc_awaiting_check()
    rc, _, err = env.run("set-status", "E-1", "reviewed")
    assert rc == 0, err


def lc_awaiting_check() -> str:
    from sdlc import status_report
    return status_report._AWAITING_LIGHT_CHECK


def test_light_feature_touching_auth_is_raised_and_routed_back(env):
    env.setup("allégé", stories=("E-1", "E-2"))
    commit(env.repo, {"src/auth/permissions.py": "ALLOWED = {'admin'}\n", "web/src/Hello.tsx": "x\n"})
    rc, out, err = env.check()
    assert rc == 0, err
    assert (out["level_before"], out["floor"], out["level"], out["raised"]) == ("allégé", "renforcé", "renforcé", True)
    assert out["routed"] == "implemented → spec_tech"
    assert out["decision"] == ("| D2 | Niveau de process | renforcé | relevé par le contrôle du diff (E-1) : "
                               "authentification ou droits |")
    assert out["also_skipped_gates"] == ["E-2"]
    assert [t["reason"] for t in out["triggers"]] == ["auth"]
    assert gates.process_level(env.ws, "E") == "renforcé"
    assert status(env) == "spec_tech" and status(env, "E-2") == "feature_validated"
    journal = (env.ws / "E" / "stories" / "E-1" / "journal.md").read_text()
    assert "NIVEAU RELEVÉ  implemented → spec_tech" in journal and "/validate-spec-tech" in journal
    rec = records(env)[0]
    assert rec["raised"] is True and rec["story"] == "E-1" and rec["triggers"][0]["paths"] == ["app:src/auth/permissions.py"]
    # the feature is out of `allégé`: the creator alone no longer carries the feature gate
    assert gates.gate_roles(gates.GATES["feature"], env.ws, "E") == ("po", "techlead")
    # and the story cannot be reviewed from where it is now
    rc, _, err = env.run("set-status", "E-1", "reviewed")
    assert rc == 1 and "interdit" in err["error"]


def test_light_feature_growing_past_a_small_change_goes_to_standard(env):
    env.setup("allégé")
    commit(env.repo, {f"src/mod{i}.py": "x = 1\n" for i in range(9)})
    rc, out, _ = env.check()
    assert rc == 0 and (out["floor"], out["raised"], out["routed"]) == ("standard", True, "implemented → spec_tech")
    assert "au-delà d'un petit changement" in out["decision"]


def test_an_english_decision_log_gets_its_raised_level_in_english(env):
    env.setup(None)
    (env.ws / "E" / "decisions.md").write_text(
        "# E — decisions\n\n| # | Decision | Choice | Source |\n|---|---|---|---|\n"
        "| D1 | Process level | allégé | proposed by Harry |\n")
    commit(env.repo, {"src/auth/permissions.py": "ALLOWED = {'admin'}\n"})
    rc, out, err = env.check()
    assert rc == 0, err
    assert out["decision"] == "| D2 | Process level | renforcé | raised by the diff check (E-1): authentication or permissions |"
    assert gates.process_level(env.ws, "E") == "renforcé"


def test_standard_feature_touching_auth_is_raised_without_being_routed(env):
    env.setup("standard")
    commit(env.repo, {"src/security/jwt.py": "x\n"})
    rc, out, _ = env.check()
    assert rc == 0 and (out["level_before"], out["level"], out["raised"], out["routed"]) == \
        ("standard", "renforcé", True, None)
    assert "also_skipped_gates" not in out
    assert status(env) == "implemented"
    assert "NIVEAU RELEVÉ  (par: contrôle du diff)" in (env.ws / "E" / "stories" / "E-1" / "journal.md").read_text()
    rc, _, err = env.run("set-status", "E-1", "reviewed")
    assert rc == 0, err


def test_the_level_never_goes_down(env):
    env.setup("renforcé")
    commit(env.repo, {"web/Hello.tsx": "x\n"})
    rc, out, _ = env.check()
    assert rc == 0 and (out["floor"], out["level"], out["raised"]) == ("allégé", "renforcé", False)
    assert gates.process_level(env.ws, "E") == "renforcé"
    assert (env.ws / "E" / "decisions.md").read_text().count("Niveau de process") == 1


def test_without_a_decision_log_the_level_is_standard_and_no_check_is_required(env):
    env.setup(None)
    rc, _, err = env.run("set-status", "E-1", "reviewed")
    assert rc == 0, err


def test_every_check_is_recorded_and_the_last_one_counts(env):
    env.setup("allégé")
    commit(env.repo, {"web/a.tsx": "x\n"})
    assert env.check()[0] == 0
    commit(env.repo, {"web/b.tsx": "y\n"})
    assert env.check()[0] == 0
    recs = records(env)
    assert len(recs) == 2 and recs[0]["refs"][0]["head_sha"] != recs[1]["refs"][0]["head_sha"]
    assert lc.last_check(env.ws, "E", "E-1") == recs[1]
    assert lc.last_check(env.ws, "E", "E-9") is None
    # an unreadable line never breaks the reading
    with (env.ws / "E" / lc.CHECKS_FILE).open("a") as fh:
        fh.write("not json\n[1, 2]\n")
    assert len(lc.read_checks(env.ws, "E")) == 2


def test_check_before_implementation_raises_but_does_not_route(env):
    env.setup("allégé", at="feature_validated")
    commit(env.repo, {"db/migrations/0001.sql": "alter table t add c int;\n"})
    rc, out, _ = env.check()
    assert rc == 0 and out["raised"] is True and out["routed"] is None
    assert status(env) == "feature_validated" and gates.process_level(env.ws, "E") == "standard"


def test_several_repositories_are_diffed_together(env, tmp_path):
    env.setup("allégé")
    other = make_repo(tmp_path / "api")
    commit(env.repo, {"web/a.tsx": "x\n"})
    commit(other, {"api/b.py": "y\n"})
    rc, out, err = env.run("check-level", "E-1", "--repo", f"web={env.repo}", "--repo", str(other), "--base", "main")
    assert rc == 0, err
    assert out["refs"][0]["name"] == "web" and out["refs"][1]["name"] == "api" and out["repos"] == ["api", "web"]
    assert out["floor"] == "standard" and [t["reason"] for t in out["triggers"]] == ["repos"]


def test_the_project_manifest_rules_apply(env):
    env.setup("allégé")
    (env.ws / "sdlc.config.json").write_text(json.dumps({"process_level": {"renforcé": ["src/core/ledger/*"]}}))
    commit(env.repo, {"src/core/ledger/entry.py": "x\n"})
    rc, out, _ = env.check()
    assert rc == 0 and out["floor"] == "renforcé" and out["triggers"][0]["reason"] == "project"


@pytest.mark.parametrize("argv,code", [
    (["--repo", "/nowhere", "--base", "main"], "repo_not_found"),
    (["--base=-x"], "bad_ref"),
    (["--base", "missing-branch"], "git_failed"),
])
def test_a_check_that_cannot_run_writes_nothing(env, argv, code):
    env.setup("allégé")
    before = sorted(p.relative_to(env.ws) for p in env.ws.rglob("*"))
    full = ["check-level", "E-1"] + (argv if "--repo" in argv else ["--repo", f"app={env.repo}"] + argv)
    rc, _, err = env.run(*full)
    assert rc == 1 and err["code"] == code
    assert err["process_level"] == "allégé"   # the caller knows a failed check blocks this feature's review
    assert sorted(p.relative_to(env.ws) for p in env.ws.rglob("*")) == before
    assert status(env) == "implemented"


def test_an_unknown_story_is_refused(env):
    env.setup("allégé")
    rc, _, err = env.check("E-404")
    assert rc == 1 and "E-404" in err["error"]


def test_check_level_requires_a_repo_and_a_base(env):
    env.setup("allégé")
    with pytest.raises(SystemExit):
        cli.run(["check-level", "E-1", "--base", "main"])
    with pytest.raises(SystemExit):
        cli.run(["check-level", "E-1", "--repo", str(env.repo)])


def test_after_a_raise_the_feature_is_on_the_standard_path(env):
    """After the raise the feature gate needs both roles again (enforced by `validate-feature`, see test_gates) and
    the guard no longer asks for a fresh check: the feature is out of `allégé`. Raw `set-status` keeps the state
    machine's tolerance (the hard path is the CLI gates), which this test pins rather than hides."""
    env.setup("allégé")
    commit(env.repo, {"src/payments/stripe_client.py": "x\n"})
    assert env.check()[1]["routed"] == "implemented → spec_tech"
    rc, _, err = env.run("set-status", "E-1", "feature_validated")   # tolerated by the state machine
    assert rc == 0, err
    rc, _, err = env.run("set-status", "E-1", "implemented")
    assert rc == 0, err
    rc, _, err = env.run("set-status", "E-1", "reviewed")
    assert rc == 0, err
    assert gates.gate_roles(gates.GATES["feature"], env.ws, "E") == ("po", "techlead")


def test_run_finish_honours_the_guard_through_the_service(env):
    """`sdlc run finish --status reviewed` moves the story through `Sdlc.set_status`: the same guard applies."""
    from sdlc.service import Sdlc
    from sdlc.workspace import Workspace
    env.setup("allégé")
    with pytest.raises(lc.LevelCheckRequired):
        Sdlc(Workspace(env.ws)).set_status("E-1", "reviewed")
    assert status(env) == "implemented"


@pytest.mark.parametrize("target", ["deployed", "recette_ok"])
def test_a_forced_catch_up_past_the_review_still_needs_the_check(env, target):
    """`--force-reason` records a fact; it does not waive the diff check the review step carries. Without this,
    `implemented -> deployed --force-reason x` was the way around `check-level` in a light feature."""
    env.setup("allégé")
    commit(env.repo, {"web/a.tsx": "x\n"})
    rc, _, err = env.run("set-status", "E-1", target, "--force-reason", "deployed by infra")
    assert rc == 1 and err["code"] == "level_check_required"
    assert status(env) == "implemented"
    assert env.check()[0] == 0
    rc, _, err = env.run("set-status", "E-1", target, "--force-reason", "deployed by infra")
    assert rc == 0, err
    assert status(env) == target


def test_a_forced_catch_up_in_a_standard_feature_needs_no_check(env):
    """The guard only exists in `allégé`: the catch-up the flag was made for keeps working everywhere else."""
    env.setup(None)
    rc, _, err = env.run("set-status", "E-1", "deployed", "--force-reason", "deployed by infra")
    assert rc == 0, err


# --- a check counts for the code it read, not for later commits ----------------------------------------------------

def test_new_commits_after_the_check_need_a_new_check(env):
    """A fix after a failed acceptance test is new code: the check made before it no longer counts."""
    env.setup("allégé")
    commit(env.repo, {"web/a.tsx": "x\n"})
    assert env.check()[0] == 0
    assert records(env)[0]["refs"][0]["path"] == str(env.repo.resolve())
    commit(env.repo, {"web/a.tsx": "y\n"}, "fix")
    rc, _, err = env.run("set-status", "E-1", "reviewed")
    assert rc == 1 and err["code"] == "level_check_required"
    assert "le code a changé depuis le dernier contrôle" in err["error"] and "app (" in err["error"]
    assert env.check()[0] == 0
    rc, _, err = env.run("set-status", "E-1", "reviewed")
    assert rc == 0, err


def test_a_fix_touching_auth_is_caught_by_the_new_check(env):
    env.setup("allégé")
    commit(env.repo, {"web/a.tsx": "x\n"})
    assert env.check()[1]["raised"] is False
    commit(env.repo, {"api/auth/session.py": "x\n"}, "fix")
    rc, out, _ = env.check()
    assert rc == 0 and out["raised"] is True and out["routed"] == "implemented → spec_tech"


def test_a_repository_that_cannot_be_read_any_more_does_not_block(env, tmp_path):
    """A run workspace removed after its check: what cannot be read is not claimed to have moved."""
    import shutil
    env.setup("allégé")
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", str(env.repo), str(clone))
    commit(clone, {"web/a.tsx": "x\n"})
    assert env.run("check-level", "E-1", "--repo", f"app={clone}", "--base", "origin/main")[0] == 0
    shutil.rmtree(clone)
    rc, _, err = env.run("set-status", "E-1", "reviewed")
    assert rc == 0, err


def test_a_check_recorded_before_paths_were_kept_still_counts(env):
    """Records written by the first version of the check carry no repository path: they keep counting."""
    env.setup("allégé")
    commit(env.repo, {"web/a.tsx": "x\n"})
    assert env.check()[0] == 0
    log = env.ws / "E" / lc.CHECKS_FILE
    rec = json.loads(log.read_text())
    del rec["refs"][0]["path"]
    log.write_text(json.dumps(rec) + "\n")
    commit(env.repo, {"web/a.tsx": "y\n"}, "later")
    assert env.run("set-status", "E-1", "reviewed")[0] == 0


def test_a_check_on_the_remote_sees_a_pushed_fix_and_the_guard_follows_it(env, tmp_path):
    """Run workspace flow: the code is pushed, never written to the local branch; `--remote` reads it."""
    env.setup("allégé")
    remote = tmp_path / "remote.git"
    git(tmp_path, "clone", "-q", "--bare", str(env.repo), str(remote))
    git(env.repo, "remote", "add", "origin", str(remote))
    pusher = tmp_path / "pusher"
    git(tmp_path, "clone", "-q", "--branch", "feat/E-1", str(remote), str(pusher))
    commit(pusher, {"web/a.tsx": "x\n"})
    git(pusher, "push", "-q", "origin", "feat/E-1")
    argv = ("check-level", "E-1", "--repo", f"app={env.repo}", "--base", "main", "--head", "feat/E-1",
            "--remote", "origin")
    rc, out, err = env.run(*argv)
    assert rc == 0 and out["raised"] is False and out["code_files"] == 1, err
    assert out["refs"][0]["head"] == "origin/feat/E-1"
    assert out["refs"][0]["head_sha"] == git(remote, "rev-parse", "feat/E-1").strip()
    assert env.run("set-status", "E-1", "reviewed")[0] == 0


def test_a_failed_check_on_a_standard_feature_says_so(env):
    env.setup("standard")
    rc, _, err = env.run("check-level", "E-1", "--repo", f"app={env.repo}", "--base", "missing-branch")
    assert rc == 1 and err["code"] == "git_failed" and err["process_level"] == "standard"
