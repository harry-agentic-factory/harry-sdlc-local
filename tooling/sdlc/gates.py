"""Spec and feature gates: the agent recommends, a human decides (PRD SAMPLE-GATES D7-D14).

A gate is recorded by `sdlc validate-spec-func | validate-spec-tech | validate-feature <target> --verdict <path>`.
The command never validates anything by itself: it checks that the verdict written by `/process-review` exists
and was **signed by a human**, then records the decision (journal, links, debt items) and moves the stories.

Documents (paths relative to the data repository):
- review (agent, advisory): `review-spec-func.md`, `review-spec-tech.md`, `review-feature.md` — numbered findings
  `B<n>` blocking, `M<n>` major, `m<n>` minor, `S<n>` suggestion; ids are never reused across versions.
- verdict (human): `review-<gate>-verdict.md` (feature: one per role, `review-feature-verdict-<role>.md`) whose
  front matter carries `gate`, `target`, `review`, `review_version`, `status: draft|signed`, `outcome`, `signed_by`,
  `signed_at` (+ `role` for the feature gate) and whose `## Décisions` table references the findings by id.

Proportion: the process level of a feature (`allégé | standard | renforcé`) is a row of `<EPIC>/decisions.md`
whose `Décision` cell is exactly `Niveau de process` (the former `Taille de la feature` still reads). A feature in
`allégé` skips the two story gates and its feature gate rests on ONE verdict, role `createur`, signed by the person
who created the feature (see `process_level`).

Every check runs before the first write: a refused gate leaves the workspace untouched.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import lang
from .post_mortem import PostMortemStore
from .status import PIPELINE, Status


class GateRefused(ValueError):
    """The gate cannot be recorded; nothing was written. `code` is stable, the message is for humans."""

    def __init__(self, message: str, code: str, diagnostic: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.diagnostic = diagnostic


@dataclass(frozen=True)
class Gate:
    name: str
    command: str
    source: str
    dest: str
    review_file: str
    review_kind: str
    verdict_kind: str
    roles: tuple[str, ...] = ()
    # Whether the review of this gate rereads the acceptance criteria of a spec, one by one. A property of its
    # own: `roles` says who signs, which is a different question and would turn this control off in silence the
    # day a spec gate gains a second signer.
    reviews_criteria: bool = True

    def verdict_kind_for(self, role: str | None) -> str:
        return f"{self.verdict_kind}_{role}" if role else self.verdict_kind


GATES: dict[str, Gate] = {
    "spec_func": Gate("spec_func", "validate-spec-func", Status.SPEC_FUNC.value, Status.SPEC_FUNC_VALIDATED.value,
                      "review-spec-func.md", "review_spec_func", "review_spec_func_verdict"),
    "spec_tech": Gate("spec_tech", "validate-spec-tech", Status.SPEC_TECH.value, Status.SPEC_VALIDATED.value,
                      "review-spec-tech.md", "review_spec_tech", "review_spec_tech_verdict"),
    "feature": Gate("feature", "validate-feature", Status.SPEC_VALIDATED.value, Status.FEATURE_VALIDATED.value,
                    "review-feature.md", "review_feature", "review_feature_verdict", roles=("po", "techlead"),
                    reviews_criteria=False),
}

OUTCOMES = ("validated", "validated_with_reserves", "returned", "bypassed")
ADVANCING = frozenset({"validated", "validated_with_reserves", "bypassed"})
# The worse of two advancing outcomes wins when the two feature verdicts are combined.
_OUTCOME_RANK = {"validated": 0, "validated_with_reserves": 1, "bypassed": 2, "returned": 3}
# `ignored`: the finding is real but not worth it for this need (« Ignorer — disproportionné ») -- final, no
# debt, no reason required: the decision IS the reason.
FINAL_DECISIONS = frozenset({"applied", "other", "reserve", "rejected", "bypassed", "ignored"})
DEBT_DECISIONS = frozenset({"reserve", "bypassed"})
NEEDS_REASON = frozenset({"rejected", "bypassed"})
_DECISION_ALIASES = {
    "appliquer": "applied", "appliqué": "applied", "applique": "applied", "apply": "applied",
    "autre": "other", "autre correction": "other",
    "réserve": "reserve", "reserve": "reserve", "reserved": "reserve",
    "rejeter": "rejected", "rejeté": "rejected", "rejete": "rejected", "reject": "rejected",
    "passer outre": "bypassed", "bypass": "bypassed",
    "discuter": "discuss", "discussion": "discuss",
    "ignorer": "ignored", "ignoré": "ignored", "ignore": "ignored", "disproportionné": "ignored",
    "disproportionne": "ignored", "ignorer — disproportionné": "ignored", "ignorer - disproportionné": "ignored",
    # English (AISDLC-I18N-11): the words of the English verdict template; the codes themselves pass through.
    "other fix": "other", "rejected": "rejected",
    "ignored": "ignored", "disproportionate": "ignored", "ignore — disproportionate": "ignored",
    "ignore - disproportionate": "ignored",
}
_SEVERITY_BY_LETTER = {"B": "high", "M": "medium", "m": "low", "S": "low", "H": "medium"}
ENGINE_AGENTS = frozenset({"harry-archi", "reviewer", "deployer", "recetteur", "fixer", "demo", "e2e-author",
                           "nonreg-runner", "investigator"})
_AGENT_IDENTITIES = ENGINE_AGENTS | {"harry", "claude", "agent", "ai", "bot", "auto", "system", "orchestrator"}

_FINDING_ROW = re.compile(r"^\|\s*([BMmS]\d+)\s*\|", re.M)
_DECISION_ROW = re.compile(r"^\|\s*([BMmS]\d+|H\d+)\s*\|([^|\n]*)\|([^|\n]*)\|?")
_INLINE_COMMENT = re.compile(r"\s+#")
_DECISIONS_HEADING = re.compile(r"^##\s+D[ée]cisions?\b", re.I)


# --- parsing -------------------------------------------------------------------------------------------------

def front_matter(text: str) -> dict[str, str]:
    """`key: value` lines of a leading `---` block (no full YAML: the engine has no dependency)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    out: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return out
        if ":" not in line or line.lstrip().startswith("#"):
            continue
        key, value = line.split(":", 1)
        value = value.strip()
        if value[:1] in ("\"", "'") and value.find(value[0], 1) > 0:
            value = value[1:value.find(value[0], 1)]  # quoted: anything after the closing quote is ignored
        else:
            # YAML inline comment (`status: signed  # ...`, as in the /process-review template)
            value = _INLINE_COMMENT.split(value, 1)[0].strip() if not value.startswith("#") else ""
        out[key.strip()] = value
    return {}  # unterminated block: not a front matter


def review_findings(text: str) -> dict[str, str]:
    """Finding ids of a review (every version) -> severity letter."""
    return {m.group(1): m.group(1)[0] for m in _FINDING_ROW.finditer(text)}


# --- finding roles (SAMPLE-GATES-14, PRD D27) ----------------------------------------------------------------
# At the feature gate the agent review assigns each finding to a role in a `Rôle` column; each role verdict
# decides only the findings assigned to it. A review without that column (or a finding without a readable
# role) keeps the historical rule: both roles decide it.

GATE_ROLES = ("po", "techlead")
ROLE_HEADERS = frozenset({"rôle", "role", "rôles", "roles", "owner", "owners", "pour", "porteur"})
_ROLE_TOKENS = {
    "po": ("po",), "product owner": ("po",), "productowner": ("po",),
    "techlead": ("techlead",), "tech lead": ("techlead",), "tech-lead": ("techlead",),
    "tech_lead": ("techlead",), "tl": ("techlead",),
    "both": GATE_ROLES, "les deux": GATE_ROLES, "deux": GATE_ROLES, "tous": GATE_ROLES, "all": GATE_ROLES,
}
_ROLE_SPLIT = re.compile(r"\s*(?:\+|,|/|&|;|\bet\b|\band\b)\s*", re.I)
_HEADER_ROW = re.compile(r"^\|\s*#\s*\|")
# `## Revue ciblée v2 — …` / `## Targeted review v2 — …` (every language, lang.TARGETED_REVIEW)
_TARGETED = re.compile(r"^##\s+(?:revue\s+cibl[ée]e|targeted\s+review)\b", re.I)


def _row_cells(line: str) -> list[str]:
    raw = line.strip()
    raw = raw[1:] if raw.startswith("|") else raw
    raw = raw[:-1] if raw.endswith("|") else raw
    return [c.strip() for c in raw.split("|")]


def _header_name(cell: str) -> str:
    return cell.strip().strip("`*_ ").strip().lower()


def parse_roles(cell: str) -> tuple[str, ...]:
    """`[po]`, `techlead`, `tech lead`, `TL`, `po+techlead`, `les deux`, `both` … -> roles; unreadable/empty ->
    both roles (never a finding nobody decides)."""
    raw = cell.strip().strip("`*_[]() ").strip().lower()
    if raw in _ROLE_TOKENS:
        return _ROLE_TOKENS[raw]
    roles: set[str] = set()
    for token in _ROLE_SPLIT.split(raw):
        token = token.strip("`*_[]() ").strip()
        if not token:
            continue
        if token not in _ROLE_TOKENS:
            return GATE_ROLES
        roles.update(_ROLE_TOKENS[token])
    return tuple(r for r in GATE_ROLES if r in roles) or GATE_ROLES


def review_roles(text: str) -> dict[str, tuple[str, ...]]:
    """Finding id -> roles that decide it, read from the `Rôle` column BY HEADER NAME.

    Precedence (same as the platform's `parse_review`): the rows of a `## Revue ciblée` section first, then the
    document order; the first occurrence of an id wins. A finding in a table without a role column -> both."""
    targeted: list[tuple[str, tuple[str, ...]]] = []
    others: list[tuple[str, tuple[str, ...]]] = []
    role_col: int | None = None
    in_targeted = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            in_targeted = bool(_TARGETED.match(stripped))
            continue
        if _HEADER_ROW.match(stripped):
            names = [_header_name(c) for c in _row_cells(stripped)]
            role_col = next((i for i, n in enumerate(names) if n in ROLE_HEADERS), None)
            continue
        m = _FINDING_ROW.match(stripped)
        if not m:
            continue
        cells = _row_cells(stripped)
        roles = parse_roles(cells[role_col]) if role_col is not None and role_col < len(cells) else GATE_ROLES
        (targeted if in_targeted else others).append((m.group(1), roles))
    out: dict[str, tuple[str, ...]] = {}
    for fid, roles in [*targeted, *others]:
        out.setdefault(fid, roles)
    return out


def findings_for_role(text: str, role: str | None) -> dict[str, str]:
    """The review findings a verdict of `role` must decide (all of them without a role, or for the creator of a
    feature in `allégé`, who alone decides everything)."""
    findings = review_findings(text)
    if not role or role == CREATOR_ROLE:
        return findings
    roles = review_roles(text)
    return {f: s for f, s in findings.items() if role in roles.get(f, GATE_ROLES)}


# --- the criteria a review played ------------------------------------------------------------------------------
# A review of a spec states, criterion by criterion, what playing it against the CURRENT code returned. A
# criterion already `vert` proves nothing and owes a finding -- by rule, rather than when a reader happens to
# have the intuition of the trap. The four labels are a contract and are never translated, as the process
# levels are.

# `## Must-validate joués` / `## Must-validate played` (every language, lang.PLAYED_CRITERIA)
_PLAYED_HEADING = re.compile(r"^##\s+Must-validate\s+(?:jou[ée]s?|played)\b", re.I)
_PLAYED_HEADERS = frozenset({"critère", "critere", "criterion", "ac", "#"})
_SEPARATOR_CELL = re.compile(r"^:?-{2,}:?$")
_INNER_SPACES = re.compile(r"\s+")
_CODE_SPAN = re.compile(r"`[^`]+`")
_FIGURE = re.compile(r"\d")
_CARRYING_FINDING = re.compile(r"\b([BMmSH]\d+)\b")
CRITERION_REFUSED = "criterion_proves_nothing"


@dataclass(frozen=True)
class PlayedCriterion:
    """One row of `## Must-validate joués`: the criterion, how it was played, its state, what carries it."""

    id: str
    how: str
    state: str
    proof: str


def played_criteria(text: str) -> list[PlayedCriterion]:
    """The rows of the review's `## Must-validate joués` table; empty when it carries no such section.

    The state is normalised (lowercase, accents kept, inner spaces collapsed) and matched by EQUALITY further
    down: `vert attendu` CONTAINS `vert`, and a substring match would turn every expected green into a green
    that owes a finding."""
    rows: list[PlayedCriterion] = []
    inside = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            inside = bool(_PLAYED_HEADING.match(stripped))
            continue
        if not inside or not stripped.startswith("|"):
            continue
        cells = _row_cells(stripped)
        if all(_SEPARATOR_CELL.match(c) for c in cells if c):
            continue
        if _header_name(cells[0]) in _PLAYED_HEADERS:
            continue
        cells += [""] * (4 - len(cells))
        rows.append(PlayedCriterion(id=cells[0].strip("`*_ ").strip(), how=cells[1],
                                    state=_INNER_SPACES.sub(" ", cells[2]).strip().lower(), proof=cells[3]))
    return rows


def current_findings(text: str) -> dict[str, str]:
    """The findings of the review's CURRENT round: those of its newest `## Revue ciblée` section when it has
    one, every finding otherwise.

    Ids are never reused, so a `vert` carried by an id of an earlier round is a table copied from that round
    instead of replayed against the corrected code."""
    out: dict[str, str] = {}
    seen = inside = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            if not _TARGETED.match(stripped):
                inside = False
            elif seen:
                break
            else:
                seen = inside = True
            continue
        m = _FINDING_ROW.match(stripped) if inside else None
        if m:
            out[m.group(1)] = m.group(1)[0]
    return out if seen else review_findings(text)


def _red_fault(c: PlayedCriterion, findings: dict[str, str]) -> str | None:
    return None if c.proof else "est `rouge` sans `preuve` de ce qu'il a rendu"


def _expected_green_fault(c: PlayedCriterion, findings: dict[str, str]) -> str | None:
    if _CODE_SPAN.search(c.proof) and _FIGURE.search(_CODE_SPAN.sub(" ", c.proof)):
        return None
    return ("est `vert attendu` sans `justification` portant une commande (entre `…`) et un chiffre hors "
            "d'elle")


def _unplayable_fault(c: PlayedCriterion, findings: dict[str, str]) -> str | None:
    return None if c.proof else "est `non jouable` sans `raison`, ni ce qui le rendra jouable"


def _green_fault(c: PlayedCriterion, findings: dict[str, str]) -> str | None:
    carrying = _CARRYING_FINDING.findall(c.proof)
    if not carrying:
        return "est `vert` sans `constat` : sa colonne `Preuve` porte l'id du constat qui le relève"
    fid = carrying[0]
    if fid[0] == "H":  # the guard should `_FINDING_ROW` ever widen: it cannot yield an `H` id today
        return (f"est `vert` porté par `{fid}`, un ajout humain du verdict : il faut un `constat` de la revue, "
                f"de gravité `M` ou `B`")
    if fid not in findings:
        return f"est `vert` mais cette version de la revue ne pose aucun `constat` `{fid}`"
    if severity_of(fid) not in ("high", "medium"):
        return (f"est `vert` porté par `{fid}`, de gravité mineure : il faut un `constat` de gravité `M` ou "
                f"`B` — un critère qui ne prouve rien laisse passer une régression entière")
    return None


_PLAYED_RULES = {"rouge": _red_fault, "vert": _green_fault, "vert attendu": _expected_green_fault,
                 "non jouable": _unplayable_fault}


def _refuse_criteria_that_prove_nothing(rel: str, rtext: str, findings: dict[str, str], g: Gate) -> None:
    """Refuse a review of a spec whose played criteria prove nothing. Reads only: nothing is written yet."""
    if not g.reviews_criteria:
        return
    for c in played_criteria(rtext):
        rule = _PLAYED_RULES.get(c.state)
        fault = rule(c, findings) if rule else (
            f"porte l'état « {c.state} », inconnu : attendu `rouge`, `vert`, `vert attendu` ou `non jouable`")
        if fault:
            raise GateRefused(f"{rel}: `## Must-validate joués` — {c.id} {fault}", CRITERION_REFUSED)


# --- process level (proportion) --------------------------------------------------------------------------------
# « Simple things for simple tasks »: the level is proposed at framing and recorded as ONE row of the epic's
# decision log, `| D<n> | Niveau de process | allégé | <source> |`. It names how much process the work needs, not
# how big or how dangerous it is. The level only ever moves UP on its own; a missing or unreadable row means
# `standard`, i.e. today's path -- never a silent shortcut.

DECISIONS_FILE = "decisions.md"
LEVEL_DECISION = "niveau de process"
# The row's name in every language (`Niveau de process`, `Process level`), and its former name (`Taille de la
# feature`, `Feature size`) so that a decision log written before the rename keeps its meaning. Compared lowercased.
_LEVEL_DECISIONS = frozenset(
    n.lower() for n in (*lang.all_names(lang.LEVEL_DECISION), *lang.all_names(lang.SIZE_DECISION))
)
LIGHT = "allégé"
STANDARD = "standard"
REINFORCED = "renforcé"
LEVELS = (LIGHT, STANDARD, REINFORCED)  # in increasing order of process
DEFAULT_LEVEL = STANDARD
_LEVEL_ALIASES = {
    "allégé": LIGHT, "allege": LIGHT, "allégée": LIGHT, "allegee": LIGHT, "léger": LIGHT, "leger": LIGHT,
    "light": LIGHT,
    "standard": STANDARD,
    "renforcé": REINFORCED, "renforce": REINFORCED, "renforcée": REINFORCED, "renforcee": REINFORCED,
    "strict": REINFORCED,
    # the former names (`triviale | standard | risquée`)
    "triviale": LIGHT, "trivial": LIGHT, "trivial(e)": LIGHT,
    "risquée": REINFORCED, "risquee": REINFORCED, "risqué": REINFORCED, "risque": REINFORCED, "risky": REINFORCED,
}
# The one verdict of a feature in `allégé`: signed by the person who created the feature, who decides every finding.
CREATOR_ROLE = "createur"
_LEVEL_HEADERS = {"décision": "decision", "decision": "decision", "choix": "choice", "choice": "choice",
                  "valeur": "choice", "value": "choice"}


def normalize_level(raw: str) -> str | None:
    """The canonical level for a written value (`Allégé`, `renforce`, the former `triviale`…), None if unknown."""
    return _LEVEL_ALIASES.get(_clean(raw).lower())


def level_rank(level: str) -> int:
    """Position of a level in `LEVELS` (0 = allégé); an unknown value ranks as `standard`."""
    return LEVELS.index(level) if level in LEVELS else LEVELS.index(DEFAULT_LEVEL)


def parse_process_level(text: str) -> str:
    """The level recorded in a decision log, `standard` when absent or unreadable. Columns are read by header name
    (`Décision`, `Choix`) when a `| # | … |` header names them, else by position (`| # | Décision | Choix | …`).
    The last matching row wins: a level that was raised is written below the first one, or replaces it."""
    decision_col, choice_col = 1, 2
    level = DEFAULT_LEVEL
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = _row_cells(stripped)
        if _HEADER_ROW.match(stripped):
            names = [_LEVEL_HEADERS.get(_header_name(c), "") for c in cells]
            if "decision" in names and "choice" in names:
                decision_col, choice_col = names.index("decision"), names.index("choice")
            continue
        if max(decision_col, choice_col) >= len(cells):
            continue
        if _clean(cells[decision_col]).lower() not in _LEVEL_DECISIONS:
            continue
        level = normalize_level(cells[choice_col]) or DEFAULT_LEVEL
    return level


def process_level(root: str | Path, epic: str) -> str:
    """The process level of `epic`, read from `<root>/<epic>/decisions.md`."""
    path = Path(root) / epic / DECISIONS_FILE
    if not path.is_file():
        return DEFAULT_LEVEL
    return parse_process_level(path.read_text(encoding="utf-8"))


def decision_log_language(text: str) -> str:
    """The language of a decision log, from the header of its (last) table: `en` under `Decision` / `Choice`, French
    otherwise, and for an empty log (a new epic's default)."""
    headers = [line.strip() for line in text.splitlines() if _HEADER_ROW.match(line.strip())]
    names = {_header_name(c) for c in _row_cells(headers[-1])} if headers else set()
    return "en" if {"decision", "choice"} & names else lang.DEFAULT_LANG


def with_process_level(text: str, epic: str, level: str, source: str) -> tuple[str, str]:
    """`text` (a decision log, possibly empty) with `| D<n> | Niveau de process | <level> | <source> |` added, and
    that row. Pure: the one place the row is written, for the CLI and for any caller that stores the log elsewhere.

    The row's name follows the log's language: `Process level` under an English table (`Decision`, `Choice`), the
    French name otherwise and in a new log. The level itself is never translated."""
    if level not in LEVELS:
        raise ValueError(f"unknown process level '{level}', expected one of {', '.join(LEVELS)}")
    ids = [int(m.group(1)) for m in re.finditer(r"^\|\s*D(\d+)\s*\|", text, re.M)]
    lines = text.splitlines()
    headers = [i for i, line in enumerate(lines) if _HEADER_ROW.match(line.strip())]
    raw = [_header_name(c) for c in _row_cells(lines[headers[-1]].strip())] if headers else []
    values = {"#": f"D{max(ids, default=0) + 1}", "decision": lang.LEVEL_DECISION[decision_log_language(text)],
              "choice": level,
              "source": source.replace("|", "/").replace("\n", " ").strip()}
    row = f"| {values['#']} | {values['decision']} | {level} | {values['source']} |"
    if headers:  # insert right after the last row of the (last) decision table, whatever follows it
        names = [_LEVEL_HEADERS.get(n, n) for n in raw]
        if "decision" in names and "choice" in names:  # same column order as the table's own header
            row = "| " + " | ".join(values.get(n, "") for n in names) + " |"
        end = headers[-1] + 1
        while end < len(lines) and lines[end].strip().startswith("|"):
            end += 1
        lines.insert(end, row)
        return "\n".join(lines) + "\n", row
    head = text.rstrip("\n") + "\n\n" if text.strip() else f"# {epic} — décisions\n\n"
    return head + "| # | Décision | Choix | Source |\n|---|---|---|---|\n" + row + "\n", row


def raise_process_level(root: str | Path, epic: str, level: str, source: str) -> str:
    """Append `| D<n> | Niveau de process | <level> | <source> |` to the epic's decision log (created when absent)
    and return the row. Callers raise only: the level never goes down on its own."""
    path = Path(root) / epic / DECISIONS_FILE
    text, row = with_process_level(path.read_text(encoding="utf-8") if path.is_file() else "", epic, level, source)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return row


def gate_roles(g: "Gate", root: str | Path, target: str) -> tuple[str, ...]:
    """The roles whose verdicts carry the gate: the feature gate of a feature in `allégé` rests on the creator."""
    if g.name == "feature" and g.roles and process_level(root, target) == LIGHT:
        return (CREATOR_ROLE,)
    return g.roles


# Former names (`triviale | standard | risquée`), kept so that a caller written against them keeps working.
SIZES = LEVELS
TRIVIAL = LIGHT
DEFAULT_SIZE = DEFAULT_LEVEL
parse_feature_size = parse_process_level
feature_size = process_level


def _decisions_section(text: str) -> str:
    out, grab = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            grab = bool(_DECISIONS_HEADING.match(line))
            continue
        if grab:
            out.append(line)
    return "\n".join(out)


def _clean(cell: str) -> str:
    return cell.strip().strip("`*_ ").strip()


def normalize_decision(raw: str) -> str:
    d = _clean(raw).lower()
    return _DECISION_ALIASES.get(d, d)


_DECISION_HEADERS = {"décision": "decision", "decision": "decision", "motif": "reason", "raison": "reason",
                     "reason": "reason", "justification": "reason"}


def verdict_decisions(text: str) -> dict[str, tuple[str, str]]:
    """Rows of the `## Décisions` table: id -> (normalized decision, reason).

    Columns are read BY HEADER NAME when the table has a `| # | … |` header naming them (`Décision`, `Motif`);
    otherwise by position (`| # | Décision | Motif | …`), the canonical layout."""
    out: dict[str, tuple[str, str]] = {}
    decision_col, reason_col = 1, 2
    for line in _decisions_section(text).splitlines():
        stripped = line.strip()
        if _HEADER_ROW.match(stripped):
            names = [_DECISION_HEADERS.get(_header_name(c), "") for c in _row_cells(stripped)]
            if "decision" in names:
                decision_col = names.index("decision")
                reason_col = names.index("reason") if "reason" in names else -1
            continue
        m = _DECISION_ROW.match(stripped)
        if not m:
            continue
        cells = _row_cells(stripped)
        decision = cells[decision_col] if decision_col < len(cells) else ""
        reason = cells[reason_col] if 0 <= reason_col < len(cells) else ""
        out[m.group(1)] = (normalize_decision(decision), _clean(reason))
    return out


def blob_ref(path: Path) -> str:
    """First 12 hex chars of `git hash-object <path>`, computed without git."""
    data = path.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()[:12]


def is_agent_identity(name: str | None) -> bool:
    """Guard against an accidental self-signature, not against impersonation (the prompts forbid signing)."""
    n = (name or "").strip().lower()
    return not n or n in _AGENT_IDENTITIES or n.startswith("claude-")


def severity_of(finding_id: str) -> str:
    return _SEVERITY_BY_LETTER.get(finding_id[:1], "medium")


# --- verdict check -------------------------------------------------------------------------------------------

@dataclass
class Verdict:
    path: str
    ref: str
    review: str
    review_ref: str
    review_version: str
    outcome: str
    signed_by: str
    signed_at: str
    role: str | None
    decisions: dict[str, tuple[str, str]] = field(default_factory=dict)


def _rel(root: Path, p: str | Path) -> tuple[str, Path]:
    path = Path(p)
    absolute = path if path.is_absolute() else root / path
    try:
        return absolute.resolve().relative_to(root.resolve()).as_posix(), absolute
    except ValueError:
        return str(absolute), absolute


def check_verdict(root: str | Path, path: str, gate: str, target: str, review: str | None = None,
                  signers: list[str] | None = None, *, signature: bool = True) -> Verdict:
    """Return the verdict when it can carry the gate, raise `GateRefused` naming the cause otherwise.

    `signers`: optional allow-list (`gates.signers` of the project manifest); when set, `signed_by` must be in it.
    `signature=False`: check the CONTENT only -- what is decided, against which review -- and let an unsigned
    verdict through. For a dry check before signing; it can never record a gate, `run_gate` keeping it read-only.
    """
    root = Path(root)
    g = GATES[gate]
    rel, vpath = _rel(root, path)
    if not vpath.is_file():
        raise GateRefused(f"verdict not found: {rel}", "verdict_not_found")
    text = vpath.read_text(encoding="utf-8")
    fm = front_matter(text)
    if fm.get("kind", "verdict") != "verdict":
        raise GateRefused(f"{rel}: kind is '{fm.get('kind')}', expected 'verdict'", "wrong_gate")
    if fm.get("gate") != gate:
        raise GateRefused(f"{rel}: gate is '{fm.get('gate', '')}', expected '{gate}' ({g.command})", "wrong_gate")
    if fm.get("target") != target:
        raise GateRefused(f"{rel}: target is '{fm.get('target', '')}', expected '{target}'", "wrong_target")
    status = fm.get("status", "")
    if signature and status != "signed":
        raise GateRefused(f"{rel}: verdict not signed (status: {status or 'missing'}) — a draft cannot carry the "
                          f"gate; the human signs it in /process-review", "not_signed")
    outcome = fm.get("outcome", "")
    if outcome not in OUTCOMES:
        raise GateRefused(f"{rel}: outcome '{outcome}' invalid, expected one of {', '.join(OUTCOMES)}",
                          "bad_outcome")
    signed_by = fm.get("signed_by", "").strip()
    if signature and is_agent_identity(signed_by):
        raise GateRefused(f"{rel}: the verdict must be signed by a human (signed_by: '{signed_by}'); "
                          f"an agent never signs a gate", "agent_signer")
    if signature and signers and signed_by.lower() not in {s.strip().lower() for s in signers}:
        raise GateRefused(f"{rel}: '{signed_by}' is not in the signers allowed by the project (gates.signers)",
                          "signer_not_allowed")
    if signature and not fm.get("signed_at", "").strip():
        raise GateRefused(f"{rel}: signed_at missing", "not_signed")
    role = fm.get("role") or None
    roles = gate_roles(g, root, target)
    if roles and role not in roles:
        size = f" (process {process_level(root, target)})" if g.name == "feature" else ""
        raise GateRefused(f"{rel}: role '{role or ''}' invalid for the {gate} gate{size}, expected one of "
                          f"{', '.join(roles)}", "bad_role")
    declared = fm.get("review", "").strip()
    if review and declared and _rel(root, review)[0] != _rel(root, declared)[0]:
        raise GateRefused(f"{rel}: review mismatch — --review {review} but the verdict references {declared}",
                          "review_missing")
    chosen = review or declared
    if not chosen:
        raise GateRefused(f"{rel}: no review referenced (front matter 'review' or --review)", "review_missing")
    rrel, rpath = _rel(root, chosen)
    if not rpath.is_file():
        raise GateRefused(f"review not found: {rrel}", "review_missing")
    rtext = rpath.read_text(encoding="utf-8")
    rfm = front_matter(rtext)
    if rfm.get("gate") and rfm["gate"] != gate:
        raise GateRefused(f"{rrel}: review gate is '{rfm['gate']}', expected '{gate}'", "wrong_gate")
    version, signed_on = rfm.get("version", "").strip(), fm.get("review_version", "").strip()
    if not version or not signed_on or version != signed_on:
        raise GateRefused(f"{rel}: signed on review version '{signed_on or '?'}' but {rrel} is at version "
                          f"'{version or '?'}' — both are required and must match (process the targeted "
                          f"re-review first)", "stale_verdict")
    all_findings = review_findings(rtext)
    _refuse_criteria_that_prove_nothing(rrel, rtext, current_findings(rtext), g)
    # A review that states its findings as sections rather than the mandated `## Constats` table yields
    # nothing here, and every decision then looks "unknown" -- which blames the verdict for the review's
    # shape. Measured once: a 47-finding review listed all 47 as unknown ids. Say what is actually wrong.
    # A review that genuinely found nothing stays legitimate: its verdict decides nothing, or only
    # its own human additions (H…), and neither case trips this.
    if not all_findings and any(not i.startswith("H") for i in verdict_decisions(text)):
        raise GateRefused(
            f"{rel}: no finding found — a review states its findings in the `## Constats` (`## Findings`) table "
            f"(`| B1 | bloquant | … |`), not as sections; see the review format in the reviewer's definition",
            "review_without_findings")
    # feature gate: a role verdict decides only the findings assigned to its role (D27); a decision it records on
    # another role's finding is informative only (neither required, nor checked, nor turned into debt)
    findings = findings_for_role(rtext, role) if roles else all_findings
    decisions = {i: d for i, d in verdict_decisions(text).items()
                 if i.startswith("H") or i in findings or i not in all_findings}
    who = f" (role {role})" if role else ""
    missing = [f for f in findings if f not in decisions]
    if missing:
        raise GateRefused(f"{rel}: findings without a decision{who}: {', '.join(missing)}", "undecided")
    unknown = [i for i in decisions if not i.startswith("H") and i not in findings]
    if unknown:
        raise GateRefused(f"{rel}: decisions on unknown findings: {', '.join(unknown)}", "unknown_finding")
    pending = [i for i, (d, _) in decisions.items() if d not in FINAL_DECISIONS]
    if pending:
        raise GateRefused(f"{rel}: undecided findings{who} (discuss or unknown decision): {', '.join(pending)}",
                          "undecided")
    unexplained = [i for i, (d, why) in decisions.items() if d in NEEDS_REASON and not why]
    if unexplained:
        raise GateRefused(f"{rel}: rejected/bypassed without a reason: {', '.join(unexplained)}", "missing_reason")
    return Verdict(path=rel, ref=blob_ref(vpath), review=rrel, review_ref=blob_ref(rpath), review_version=version,
                   outcome=outcome, signed_by=signed_by, signed_at=fm["signed_at"].strip(), role=role,
                   decisions=decisions)


# --- gate run ------------------------------------------------------------------------------------------------

def _index(status: str) -> int:
    try:
        return PIPELINE.index(Status(status))
    except ValueError:
        return -1


def _targets(sdlc, g: Gate, target: str, lot: str | None = None) -> list:
    tickets = sdlc.list_backlog(None)
    by_id = {t.id: t for t in tickets}
    if lot is not None:
        if target in by_id:
            raise GateRefused(f"{g.command}: --lot targets an epic, '{target}' is a story", "lot_needs_epic")
        return _lot_targets(sdlc, g, target, lot, tickets)
    if g.name == "feature":
        if target in by_id:
            raise GateRefused(f"{g.command}: the feature gate targets an epic, '{target}' is a story",
                              "not_an_epic")
        members = [t for t in tickets if t.epic == target and not t.supersededBy]
        if not members:
            raise GateRefused(f"{g.command}: unknown epic '{target}'", "not_an_epic")
        # A feature in `allégé` skips the two story gates: its stories come to the feature gate from `spec_tech`.
        sources = ((Status.SPEC_TECH.value, g.source)
                   if process_level(sdlc.ws.root, target) == LIGHT else (g.source,))
        floor = _index(sources[0])
        lagging = [f"{t.id} ({t.status})" for t in members if _index(t.status) < floor]
        if lagging:
            raise GateRefused(f"{g.command}: every story of {target} must be {' or '.join(sources)} first — "
                              f"not yet: {', '.join(lagging)}", "bad_state")
        found = [t for t in members if t.status in sources]
        if not found:
            raise GateRefused(f"{g.command}: no story of {target} in {' or '.join(sources)}", "bad_state")
        return found
    if target in by_id:
        t = by_id[target]
        if t.status != g.source:
            raise GateRefused(f"{g.command}: {target} is {t.status}, expected {g.source}", "bad_state")
        return [t]
    found = [t for t in tickets if t.epic == target and t.status == g.source]
    if not found:
        raise GateRefused(f"{g.command}: '{target}' is neither a story nor an epic with stories in {g.source}",
                          "bad_state")
    return found


def _lot_targets(sdlc, g: Gate, epic: str, lot_id: str, tickets: list) -> list:
    """A lot is eligible for a gate when every member is **at** the gate's source status, and every
    dependency of a member is either in the lot or has **already passed that gate**.

    The equality on members is strict on purpose: a member beyond the gate's destination would hit a
    forbidden transition at write time, which is not a `GateRefused` — the run would die mid-write.
    The threshold on dependencies is read off the gate, so adding a gate never touches this rule.
    """
    from .lots import LotRefused, LotStore

    by_id = {t.id: t for t in tickets}
    try:
        lot = LotStore(sdlc.ws.root, epic).get(lot_id)
    except LotRefused as e:  # a gate command answers with a gate refusal, whatever the store says
        raise GateRefused(f"{g.command}: {e}", e.code, e.diagnostic) from e

    if not lot.stories:
        raise GateRefused(f"{g.command}: lot '{lot_id}' has no member", "empty_lot")

    signed = lot.signed_for(g.name)
    if signed is not None:
        raise GateRefused(f"{g.command}: lot '{lot_id}' already passed this gate — declare the next lot",
                          "lot_frozen", f"signed on {signed.date} by {signed.signed_by}")

    unknown = [sid for sid in lot.stories if sid not in by_id]
    if unknown:
        raise GateRefused(f"{g.command}: lot '{lot_id}' names {len(unknown)} story/stories that are not in "
                          f"the backlog", "unknown_story", f"declared={len(lot.stories)} "
                          f"found={len(lot.stories) - len(unknown)} missing={', '.join(unknown)}")

    members = [by_id[sid] for sid in lot.stories]
    inside = {t.id for t in members}

    off_floor = [f"{t.id} ({t.status})" for t in members if t.status != g.source]
    outside = []
    for t in members:
        for dep in t.deps:
            if dep in inside:
                continue
            d = by_id.get(dep)
            if d is None or _index(d.status) < _index(g.dest):
                outside.append(f"{t.id} -> {dep} ({d.status if d is not None else 'not in the backlog'})")

    # Both defects are computed before raising, so one call tells the whole truth about the lot.
    if off_floor or outside:
        diagnostic = "; ".join(filter(None, [
            f"not {g.source}: {', '.join(off_floor)}" if off_floor else "",
            f"dependency below {g.dest}: {', '.join(outside)}" if outside else "",
        ]))
        if off_floor:
            raise GateRefused(f"{g.command}: every member of '{lot_id}' must be {g.source}",
                              "bad_state", diagnostic)
        raise GateRefused(f"{g.command}: '{lot_id}' depends on stories outside it that have not passed "
                          f"this gate", "dep_outside_lot", diagnostic)
    return members


def _gate_blobs(g: Gate, root: Path, targets: list) -> dict[str, dict[str, str | None]]:
    """What each member looked like when the gate was signed: one blob PER DOCUMENT this gate validates.

    Every document the gate validates is a **key**, present or not; an absent one is recorded as ``None``
    rather than dropped. Joining the blobs into one string and skipping what is missing -- what this did
    before -- makes a document that appeared later indistinguishable from a real drift, and leaves the
    reader no way to tell which. A reading that drops an element without naming it is not a reading.
    """
    from . import maquette

    docs = _MAQUETTE_DOCS.get(g.name, maquette.DOCS)
    out: dict[str, dict[str, str | None]] = {}
    for t in targets:
        d = root / t.epic / "stories" / t.id
        out[t.id] = {name: (blob_ref(d / name) if (d / name).is_file() else None) for name in docs}
    return out


def _now(now: str | None) -> str:
    return now or datetime.now(timezone.utc).isoformat(timespec="seconds")


def canonical_verdict(g: Gate, epic: str, role: str | None) -> str:
    """`<EPIC>/review-<gate>-verdict[-<role>].md` — where an epic-level verdict lives."""
    stem = g.review_file.removesuffix(".md")
    return f"{epic}/{stem}-verdict{f'-{role}' if role else ''}.md"


def debt_tag(gate: str, target: str, finding: str, role: str | None) -> str:
    return f"[{gate} {target} {role} {finding}]" if role else f"[{gate} {target} {finding}]"


# The spec documents each gate controls. A gate absent from this map falls back to both documents rather than
# raising: a new gate must not break at gate time.
_MAQUETTE_DOCS = {"spec_func": ("spec-func.md",), "spec_tech": ("spec-tech.md",),
                  "feature": ("spec-func.md", "spec-tech.md")}


def _refuse_unfaithful_specs(root: Path, g: Gate, targets: list) -> None:
    """A spec of a mocked-up screen without a conform « Fidélité à la maquette » section stops the gate, before
    anything is written. A story without a maquette is not read at all."""
    from . import maquette

    docs = _MAQUETTE_DOCS.get(g.name, maquette.DOCS)
    gaps = [gap for t in targets for gap in maquette.check(t, root, docs)]
    if gaps:
        raise GateRefused(f"{g.command}: a maquette is declared but its spec does not carry a conform "
                          f"« {maquette.SECTION} » section — {'; '.join(str(gap) for gap in gaps)}",
                          "maquette_section_missing")


def check_gate(sdlc, gate: str, target: str, verdicts: list[str] | None, review: str | None = None,
               signers: list[str] | None = None, lot: str | None = None) -> dict:
    """What the gate would say about a verdict's CONTENT, without requiring a signature and without
    writing anything. Answers « have I forgotten a finding? » at the moment one wants to ask it."""
    g = GATES[gate]
    root = Path(sdlc.ws.root)
    if not verdicts:
        raise GateRefused(f"{g.command}: --verdict <path> is required", "verdict_missing")
    targets = _targets(sdlc, g, target, lot)
    out = []
    for v in verdicts:
        checked = check_verdict(root, v, gate, target, review, signers, signature=False)
        # The name, not a boolean: a draft may already carry one, and "signed: true" would then lie.
        out.append({"verdict": v, "role": checked.role, "outcome": checked.outcome,
                    "decisions": len(checked.decisions), "signed_by": checked.signed_by})
    res = {"gate": gate, "command": g.command, "target": target, "check": "ok",
           "note": "contenu conforme ; la signature reste a poser, et c'est elle qui engage",
           "verdicts": out}
    if lot is not None:  # --check --lot: the perimeter the signature would carry, written nowhere
        res["lot"] = {"id": lot, "members": [{"id": t.id, "status": t.status} for t in targets]}
    return res


def run_gate(sdlc, gate: str, target: str, verdicts: list[str] | None, review: str | None = None,
             signers: list[str] | None = None, now: str | None = None, lot: str | None = None) -> dict:
    """Check everything, then record the gate. A `GateRefused` leaves the workspace untouched."""
    g = GATES[gate]
    root = Path(sdlc.ws.root)
    if not verdicts:
        raise GateRefused(f"{g.command}: --verdict <path> is required — the gate rests on a verdict signed by a "
                          f"human (review by harry-archi, then /process-review)", "verdict_missing")
    if not g.roles and len(verdicts) > 1:
        raise GateRefused(f"{g.command}: one verdict per spec gate", "duplicate_role")
    targets = _targets(sdlc, g, target, lot)
    _refuse_unfaithful_specs(root, g, targets)
    checked = [check_verdict(root, v, gate, target, review, signers) for v in verdicts]

    # --- decide (still read-only) ---
    by_role: dict[str | None, Verdict] = {}
    for v in checked:
        if v.role in by_role:
            raise GateRefused(f"{g.command}: two verdicts for the same role '{v.role}'", "duplicate_role")
        by_role[v.role] = v
    roles = gate_roles(g, root, target)
    earlier: dict[str, Verdict] = {}
    for role in roles:
        if role in by_role:
            continue
        candidates = [canonical_verdict(g, target, role), targets[0].artifacts.get(g.verdict_kind_for(role))]
        for candidate in dict.fromkeys(c for c in candidates if c):
            try:
                earlier[role] = check_verdict(root, candidate, gate, target, None, signers)
                break
            except GateRefused:
                continue  # a verdict that no longer holds (e.g. back to draft) counts as missing
    present = {**by_role, **earlier}
    waiting = [r for r in roles if r not in present]
    outcome = max((v.outcome for v in present.values()), key=_OUTCOME_RANK.__getitem__)
    advance = not waiting and outcome in ADVANCING

    # --- write: debt (only when the gate advances), then links + journal + transition per story ---
    debt: list[str] = []
    if advance:
        store = PostMortemStore(root)
        story = target if len(targets) == 1 and targets[0].id == target else None
        for v in present.values():
            for fid, (decision, why) in v.decisions.items():
                if decision not in DEBT_DECISIONS:
                    continue
                tag = debt_tag(gate, target, fid, v.role)
                known = next((i for i in store.list(kind="debt") if i.text.startswith(tag)), None)
                if known is None:
                    known = store.add(agent="human", kind="debt", severity=severity_of(fid), epic=targets[0].epic,
                                      story=story, text=f"{tag} {decision}: {why or 'no reason given'} "
                                                        f"(verdict {v.path}, signed by {v.signed_by})")
                if known.id not in debt:
                    debt.append(known.id)

    signers_txt = ", ".join(v.signed_by + (f" ({v.role})" if v.role else "") for v in present.values())
    if advance:
        head = f"GATE {gate}  {g.source} -> {g.dest}  ({outcome}, signé par: {signers_txt})"
    elif waiting:
        head = (f"GATE {gate}  verdict {', '.join(r for r in by_role if r)} enregistré ({outcome}, signé par: "
                f"{signers_txt}) — attend: {', '.join(waiting)}")
    else:
        head = f"GATE {gate}  {outcome} (signé par: {signers_txt}) — pas de transition, retour en correction"
    lines = [f"## {_now(now)} — {head}"]
    for review_path, review_ref, review_version in dict.fromkeys(
            (v.review, v.review_ref, v.review_version) for v in present.values()):
        lines.append(f"review: {review_path}@{review_ref} (v{review_version})")
    for v in present.values():
        role = f" {v.role}" if v.role else ""
        lines.append(f"verdict{role}: {v.path}@{v.ref} (signed {v.signed_at}, {v.signed_by}, {v.outcome})")
    if debt:
        lines.append(f"debt: {', '.join(debt)}")
    entry = "\n".join(lines)

    advanced: list[str] = []
    for t in targets:
        sdlc.link_artifact(t.id, g.review_kind, checked[0].review)
        for v in checked:
            sdlc.link_artifact(t.id, g.verdict_kind_for(v.role), v.path)
        sdlc.ws.journal_add(t.id, entry)
        if advance:
            advanced.append(sdlc.set_status(t.id, g.dest).id)
    # The signature is the LAST write, and only when the gate advances: a `returned` verdict must not
    # freeze the lot. It closes the membership list, so what was signed stays nameable afterwards.
    signature = None
    if lot is not None and advance:
        from .lots import LotStore
        # Same epic as the read in `_lot_targets`: `target`, already guarded by `lot_needs_epic`.
        LotStore(root, target).sign(lot, g.name, signers_txt,
                                             _gate_blobs(g, root, targets), _now(now))
        signature = {"lot": lot, "gate": g.name, "members": [t.id for t in targets]}
    return {
        "gate": gate, "command": g.command, "target": target, "outcome": outcome, "lot": signature,
        "signedBy": [v.signed_by for v in present.values()],
        "advanced": advanced,
        "validated": advanced,  # output key of the pre-0.8.0 validate-func/validate-spec, kept for scripts
        "recorded": [t.id for t in targets], "waiting": waiting,
        "review": checked[0].review,
        "verdicts": {(v.role or gate): f"{v.path}@{v.ref}" for v in present.values()},
        "debt": debt,
    }
