"""`sdlc brain <sub>`: thin CLI wrapper over the `sdlc.brain` library.

Exit codes: 0 success (including `lint` with warnings only); 1 `lint` found errors (or warnings
with `--strict`); 2 `BrainError` (usage, refusal, unknown ref, missing/non git brain, git
failure) and native argparse errors.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from .evaluate import format_text as grade_text
from .evaluate import grade, judge
from .convert import convert as convert_docs
from .convert import setup as setup_readers
from .diff import diff_manifests, diff_refs, load_manifest
from .history import history
from .init import init
from .lint import format_text, lint
from .normalize import normalize, render_markdown
from .score import format_text as score_text
from .score import score
from .snapshot import snapshot


@dataclass
class CommandResult:
    payload: object
    exit_code: int = 0
    text: str | None = None


def _common(p: argparse.ArgumentParser, *, repo_help: str = "brain folder (a git work tree or a sub-folder of one)"):
    p.add_argument("--repo", required=True, help=repo_help)


def _exclude(p: argparse.ArgumentParser) -> None:
    p.add_argument("--exclude", action="append", default=[], metavar="GLOB",
                   help="extra exclusion (repeatable; a trailing '/' means a folder); added to the defaults")


def _map(p: argparse.ArgumentParser) -> None:
    p.add_argument("--map", default=None, metavar="YAML",
                   help="mapping file on disk (default: brain-map.yaml read at the commit, if any)")


def add_parser(sub) -> argparse.ArgumentParser:
    b = sub.add_parser("brain", help="brain (git knowledge repo): init, convert, normalize, lint, score, judge, grade, snapshot, diff, history",
                       description="Read a brain at a git commit; propose category headers on a new branch.")
    bs = b.add_subparsers(dest="braincmd", required=True, metavar="<brain-cmd>")

    a = bs.add_parser("normalize", help="add deduced `category` headers on a NEW branch (never main, no push)")
    _common(a); _map(a); _exclude(a)
    a.add_argument("--base", default=None, help="base ref (default: main, then master)")
    a.add_argument("--branch", default=None, help="new branch (default: brain/normalize-<YYYYMMDD-HHMM>)")
    a.add_argument("--dry-run", action="store_true", help="report only, write nothing")
    a.add_argument("--report", default=None, metavar="FILE.md", help="also write the report as Markdown")

    a = bs.add_parser("lint", help="check the notes of a commit (exit 1 on errors)")
    _common(a); _map(a); _exclude(a)
    a.add_argument("--ref", default=None, help="ref to lint (default: HEAD)")
    a.add_argument("--strict", action="store_true", help="broken links become errors")
    a.add_argument("--format", choices=["json", "text"], default="json", help="output format")

    a = bs.add_parser("score", help="deterministic quality score of the notes of a commit (template v2, no model)")
    _common(a); _exclude(a); _map(a)
    a.add_argument("--ref", default=None, help="ref to score (default: HEAD)")
    a.add_argument("--code", action="append", default=[], metavar="DIR",
                   help="code folder to check cited files against (repeatable)")
    a.add_argument("--format", choices=["json", "text"], default="json", help="output format")

    a = bs.add_parser("convert", help="documents to markdown without a model; installs its readers on first use")
    a.set_defaults(_convert_parser=a)
    a.add_argument("--setup", action="store_true", help="only install or refresh the document readers")
    a.add_argument("--no-setup", action="store_true", help="never install: built-in readers only")
    a.add_argument("--check", action="store_true", help="what this machine can read, and what is missing")
    a.add_argument("args", nargs=argparse.REMAINDER,
                   help="passed to convert_sources.py: <files or folders> --out <cache> [--force] [--via-pdf] | --check")

    a = bs.add_parser("judge", help="what the judge (Claude, /brain:eval) must grade: rubric and one prompt per note")
    _common(a); _exclude(a); _map(a)
    a.add_argument("--ref", default=None, help="ref (default: HEAD)")

    a = bs.add_parser("grade", help="relevance, correctness and fidelity scores from the judge's verdicts (no model)")
    _common(a); _exclude(a); _map(a)
    a.add_argument("--ref", default=None, help="ref (default: HEAD)")
    a.add_argument("--judgments", default=None, metavar="JSON", help="{note path: {questions: [{id, state, evidence}]}}")
    a.add_argument("--answers", default=None, metavar="JSON", help="[{id, status, cause}] for the reference questions")
    a.add_argument("--citations", default=None, metavar="JSON", help="[{note, file, claim, supported}] sample of checked claims")
    a.add_argument("--code", action="append", default=[], metavar="DIR", help="code folder to check files against (repeatable)")
    a.add_argument("--format", choices=["json", "text"], default="json", help="output format")

    a = bs.add_parser("init", help="write the skeleton of a v2 brain in a new folder (must be empty)")
    a.add_argument("--out", required=True, help="output folder (created; must be empty)")
    a.add_argument("--repos", default="", help="comma separated code repos: one per-repo note each")
    a.add_argument("--lang", default="fr", choices=("fr", "en"),
                   help="the project's language: titles, questions and sections of the skeleton (default: fr)")

    a = bs.add_parser("snapshot", help="write the exact notes of a commit + manifest.json + links.json")
    _common(a); _map(a); _exclude(a)
    a.add_argument("--ref", required=True, help="branch, tag or sha")
    a.add_argument("--out", required=True, help="output folder (created; must be empty)")

    a = bs.add_parser("diff", help="file by file diff: --repo R <refA> <refB> | --manifests <a.json> <b.json>")
    g = a.add_mutually_exclusive_group(required=True)
    g.add_argument("--repo", help="brain folder (git mode)")
    g.add_argument("--manifests", nargs=2, metavar=("A_JSON", "B_JSON"), help="compare two manifest.json (no git)")
    a.add_argument("refs", nargs="*", metavar="REF", help="two refs in git mode")
    a.set_defaults(_diff_parser=a)

    a = bs.add_parser("history", help="git log --follow of one note, newest first")
    _common(a)
    a.add_argument("file", help="note path relative to the brain")
    a.add_argument("--ref", default=None, help="ref (default: HEAD)")
    return b


def dispatch(args: argparse.Namespace) -> CommandResult:
    cmd = args.braincmd
    if cmd == "lint":
        res = lint(args.repo, args.ref, excludes=args.exclude, map_path=args.map, strict=args.strict)
        code = res.pop("exit")
        return CommandResult(res, code, format_text(res) if args.format == "text" else None)
    if cmd == "score":
        res = score(args.repo, args.ref, code=args.code, excludes=args.exclude, map_path=args.map)
        return CommandResult(res, 0, score_text(res) if args.format == "text" else None)
    if cmd == "convert":
        if args.setup:
            res = setup_readers(force=True)
            return CommandResult(res, 0 if res["status"] in ("ready", "installed") else 1)
        # Everything after the first input lands in `args` (REMAINDER): the options of `sdlc brain convert`
        # itself are taken back from there, so that `convert docs --out c --no-setup` means what it says.
        rest = [a for a in args.args if a not in ("--", "--no-setup", "--check")]
        no_setup = args.no_setup or "--no-setup" in args.args
        if args.check or "--check" in args.args:
            rest = ["--check"]
        if not rest:
            args._convert_parser.error("give <files or folders> --out <cache>, or --check")
        res = convert_docs(rest, no_setup=no_setup)
        return CommandResult(res, res.pop("exit"))
    if cmd == "judge":
        return CommandResult(judge(args.repo, args.ref, excludes=args.exclude, map_path=args.map))
    if cmd == "grade":
        res = grade(args.repo, args.ref, judgments=args.judgments, answers=args.answers, citations=args.citations,
                    code=args.code, excludes=args.exclude, map_path=args.map)
        return CommandResult(res, 0, grade_text(res) if args.format == "text" else None)
    if cmd == "init":
        return CommandResult(init(args.out, args.repos.split(","), args.lang))
    if cmd == "snapshot":
        return CommandResult(snapshot(args.repo, args.ref, args.out, excludes=args.exclude, map_path=args.map))
    if cmd == "normalize":
        rep = normalize(args.repo, base=args.base, branch=args.branch, map_path=args.map,
                        excludes=args.exclude, dry_run=args.dry_run)
        if args.report:
            Path(args.report).expanduser().write_text(render_markdown(rep), encoding="utf-8")
        return CommandResult(rep)
    if cmd == "diff":
        parser = args._diff_parser
        if args.manifests:
            if args.refs:
                parser.error("--manifests takes no REF")
            a, b = (load_manifest(p) for p in args.manifests)
            return CommandResult(diff_manifests(a, b))
        if len(args.refs) != 2:
            parser.error("git mode needs exactly two refs: --repo R <refA> <refB>")
        return CommandResult(diff_refs(args.repo, args.refs[0], args.refs[1]))
    if cmd == "history":
        return CommandResult(history(args.repo, args.file, args.ref))
    raise SystemExit(2)
