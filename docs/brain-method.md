# Brain method — build and maintain the Brain of a software project

The Brain is a git repository of markdown notes that agents and people read before they code. This page
shows **who does what** for each command, so that nothing is a black box. The deterministic part is the
`sdlc brain` CLI (`docs/brain.md`); the reading and writing is done by Claude following the skill
`tech-brain`; the decisions are always a person's.

| Piece | Kind | Writes in the Brain? | Model? |
|---|---|---|---|
| `sdlc brain init` | CLI | a new, empty folder only | no |
| `sdlc brain score` | CLI | never (reads a commit) | no |
| `sdlc brain lint` | CLI | never (reads a commit) | no |
| `sdlc brain judge`, `grade` | CLI | never (reads a commit and verdict files) | no |
| `/brain:discovery` | Claude command | skeleton, `_sources.md`, a discovery report; no note | yes |
| `/brain:init` | Claude command | the V0 notes, on a `brain/init` branch | yes |
| `/brain:questions` | Claude command | `_questions.md`, on a branch | yes |
| `/brain:gaps` | Claude command | never | yes |
| `/brain:eval` | Claude command | one report in `_reports/`, on a branch | yes (the judge) |
| `/brain:ingest` | Claude command | `_sources.md` and the notes the source informs, on a branch | yes |
| `/brain:note` | Claude command | one file in `00_inbox/`, on a branch | yes |
| `/brain:ask` | Claude command | never (reads the brain, answers with sources) | yes |
| `/brain:update` | Claude command | the notes a feature touched, the processed inbox, on a branch | yes |
| skill `tech-brain` | method loaded by the commands | — | — |

## Template v2

21 project notes plus one `per-repo/<repo>.md` per code repository, in three folders: `functional/`
(product), `technical/` (architecture, data, integrations, repos, config), `operations/` (environments,
deployment, CI/CD, observability, testing, runbook). Every note: a summary of at most 10 lines first, one
section per template question, `Sources`, `Questions ouvertes` last. Same template and same score as the
Harry SDLC platform: the platform imports this library.

A Brain is written in its project's language (`--lang fr|en`, French by default): titles, questions and fixed
sections (`Summary`, `Open questions` in English) follow it; paths, folders and categories never change. The
score reads a note in any language, as the platform does: an English Brain built by the platform scores the
same as its French twin.

## `sdlc brain init`

```mermaid
sequenceDiagram
    actor P as Person
    participant CLI as sdlc brain init
    participant FS as New folder
    P->>CLI: init --out brain --repos api,worker --lang en
    CLI->>FS: empty or absent?
    alt not empty
        CLI-->>P: error out_not_empty (exit 2), nothing written
    else empty
        CLI->>FS: 21 notes + per-repo notes (category, sections, placeholders), in the project's language
        CLI->>FS: _questions.md, _sources.md, brain-map.yaml, 00_inbox/
        CLI-->>P: list of files (JSON)
    end
    P->>FS: git init, first commit on a branch
```

## `sdlc brain score`

```mermaid
sequenceDiagram
    actor P as Person or agent
    participant CLI as sdlc brain score
    participant Git as Brain repo (commit)
    participant Code as Code folders (--code)
    P->>CLI: score --repo brain --ref HEAD --code ../api
    CLI->>Git: resolve ref, list and read the notes of the commit
    Note over CLI,Git: never the working copy
    loop each expected note
        CLI->>CLI: sections present? questions answered? (headings, not placeholders)
        CLI->>Code: cited files exist?
    end
    CLI-->>P: score, by category, gaps (missing notes, unanswered required questions)
```

## Starting: discovery, questions, init

Three steps: `/brain:discovery` (Claude explores alone, writes no note), `/brain:questions` (the team
validates the reference questions drawn from the discovery), `/brain:init` (Claude writes the V0, the notes
that answer the V0 questions first).

## `/brain:discovery` — explore alone

```mermaid
sequenceDiagram
    actor P as Person
    participant C as Claude + skill tech-brain
    participant CLI as sdlc brain
    participant R as Code repos
    participant D as Docs and ticket exports
    participant B as Brain (branch brain/discovery)
    P->>C: /brain:discovery (repos, links and exports, scope)
    C->>CLI: init --out brain --repos ...
    CLI->>B: skeleton
    C->>R: README, build, entry points, config keys, CI, schemas, tests
    C->>D: titles, dates, authority; epics, volume, vocabulary
    C->>B: _sources.md (status a-traiter)
    C->>B: _reports/YYYY-MM-DD_discovery.md: map, inventory, grey areas, question leads
    C-->>P: map, grey areas, question leads; next /brain:questions
```

## `/brain:init` — the V0 of a Brain

```mermaid
sequenceDiagram
    actor P as Person (tech lead)
    participant C as Claude + skill tech-brain
    participant CLI as sdlc brain
    participant R as Code repos
    participant D as Docs and backlog
    participant B as Brain (branch brain/init)
    P->>C: /brain:init (after discovery and questions)
    C->>B: read the discovery report, _sources.md, validated _questions.md
    loop each repo
        C->>R: README, build, entry points, config, CI, data, tests
        C->>B: per-repo, technical, operations notes, each fact cited repo/path (the commit once per repo, in Sources)
    end
    C->>D: specs, runbooks, epics, user stories, bugs
    C->>B: functional notes; backlog vs code gaps become open questions
    C->>CLI: score --code ..., lint
    CLI-->>C: score and gaps
    C-->>P: score by category, gaps grouped by owner, contradictions
    P->>B: review, merge (a person decides)
```

## `/brain:questions` — propose, validate, enrich the reference questions

```mermaid
sequenceDiagram
    actor P as Person or team
    participant C as Claude + skill tech-brain
    participant B as Brain
    P->>C: /brain:questions (after /brain:discovery)
    C->>B: read the discovery report, sources, existing questions
    C->>C: 15 to 25 candidate questions, each with why, who knows, what the brain says today
    loop one category at a time, five questions at most
        C->>P: keep, reword or drop? who knows? priority? what is missing?
        P-->>C: decisions and new questions
    end
    loop each kept question
        C->>P: expected answer: dictated, or brain draft to validate, or to be written by the owner
    end
    C->>B: _questions.md on branch brain/questions (stable ids, validated by, status)
    C-->>P: kept questions, validated answers, answers to get per person
```

## `/brain:gaps` — find the holes, ask those who know

```mermaid
sequenceDiagram
    actor P as Person
    participant C as Claude + skill tech-brain
    participant CLI as sdlc brain score
    participant B as Brain
    actor O as Owners (PO, lead, ops)
    P->>C: /brain:gaps
    C->>CLI: score --format json
    CLI-->>C: missing notes, unanswered template questions
    C->>B: answer each reference question from the Brain only
    C->>B: collect every Questions ouvertes section
    C-->>P: questions grouped by owner, with the note waiting for each answer
    P->>O: workshop or message
    O-->>P: answers
    P->>C: answers with their source (dated interview)
    C->>B: proposal on a branch, person merges
```

## Three scores: form, relevance, correctness

| Score | Question | Who judges | Computed by |
|---|---|---|---|
| Form (`score`) | Is the brain complete and well organised? | nobody: rules | `sdlc brain score` |
| Relevance | Does each note answer its questions with facts of this project, backed by files? | Claude (`/brain:eval`), with the platform rubric | `sdlc brain grade --judgments` |
| Correctness | Does the brain tell the truth on the reference questions? | Claude, against the expected answer a person wrote | `sdlc brain grade --answers` |
| Fidelity | Do the cited files say what the note claims? | Claude, on a sample | `sdlc brain grade --citations` |

Form is a control of structure and coverage only: a section filled with wrong text counts as answered.
Only correctness compares with a truth a person validated.

## `/brain:eval` — judge the content

```mermaid
sequenceDiagram
    actor P as Person
    participant C as Claude (the judge)
    participant CLI as sdlc brain
    participant B as Brain
    participant K as Code (at the commit)
    P->>C: /brain:eval
    C->>CLI: judge --repo brain
    CLI-->>C: rubric, one prompt per note
    loop each note
        C->>B: read the note
        C->>C: each question: answered, partial or missing, with evidence
    end
    C->>B: answer each reference question from the brain only
    C->>C: compare with the expected answer (_questions.md)
    loop sample of claims
        C->>K: open the cited file, does it support the claim?
    end
    C->>CLI: grade --judgments --answers --citations --code
    CLI-->>C: relevance, correctness, fidelity
    C->>B: _reports/YYYY-MM-DD_eval.md on branch brain/eval
    C-->>P: three scores, next sources, notes to fix, people to ask
```

## `/brain:ingest` — add a source

A source is an outside document you can cite and read again (a spec, a wiki page, a ticket, an interview
report). A note (`/brain:note`) is what a working session learned. A source is registered and its facts go
into the notes; a note goes to `00_inbox/` until a person integrates it.

```mermaid
sequenceDiagram
    actor P as Person
    participant C as Claude + skill tech-brain
    participant S as Source (doc, ticket, interview)
    participant B as Brain (branch brain/ingest-id)
    P->>C: /brain:ingest (link or file)
    C->>B: register in _sources.md (id, type, date, status a-traiter)
    C->>S: read, keep only durable facts
    loop each fact
        C->>B: new: add to the target note with [src: id]
        C->>B: known: add the id to its sources
        C->>B: contradicting: both versions in Questions ouvertes
    end
    C->>B: source status traitee, lint
    C-->>P: facts added, notes changed, contradictions, questions answered
    P->>B: review, merge
```

## `/brain:note` — end of a useful session

```mermaid
sequenceDiagram
    actor P as Person
    participant C as Claude + skill tech-brain
    participant B as Brain
    P->>C: /brain:note
    C->>C: what did this session learn that will still be true in a month?
    C->>B: already in the note of that subject?
    alt nothing new
        C-->>P: nothing durable to propose
    else new or contradicting fact
        C->>B: one file 00_inbox/YYYY-MM-DD_subject.md on branch brain/note-subject
        C-->>P: path, target note, what to decide
        P->>B: integrate into the note, or refuse (every proposal gets a decision)
    end
```

## Maintain: `/brain:update` after a feature, every month

```mermaid
sequenceDiagram
    actor P as Person
    participant C as Claude + skill tech-brain
    participant B as Brain
    participant CLI as sdlc brain
    Note over P,B: after each feature: /brain:update
    C->>B: notes touched by the diff (repos, routes, data, config)
    C->>B: update proposal on a branch, with the commit read
    P->>B: review, merge
    Note over P,CLI: every month
    P->>CLI: score, lint --strict
    P->>C: /brain:eval
    P->>B: review open questions
```

## Reading the brain

Agents read it without a command: the `CLAUDE.md` of each repo points to the brain; the agent reads its
`README.md` (the map), then the summary of the useful notes, then follows the sources to the code. A person
asks `/brain:ask <question>`: the answer comes from the brain only, each claim with its note and source, and
« not in the brain » when it is not. An answer found elsewhere becomes a `/brain:note`; a question that comes
back becomes a reference question.

## Converting documents without tokens

`sdlc brain convert <folders> --out <cache>` (script `claude/skills/tech-brain/scripts/convert_sources.py`) turns docx, pptx, xlsx, pdf, csv and
html into markdown once, with no model: headings and tables kept; for a PDF, the text outside the tables then
each table as a markdown table, never twice; scans flagged for OCR; legacy
.doc/.ppt/.xls through LibreOffice. A sha256 cache converts only what changed, and `inventory.md` lists titles,
pages, tables and estimated tokens, so Claude reads the inventory first and opens a document only when needed.
Nothing to install by hand: on first use the engine creates its private environment (`$HARRY_SDLC_HOME/tools`)
and installs the readers of `requirements.txt` there (`sdlc brain convert --setup` does it ahead, e.g. right
after install); LibreOffice stays a separate install for legacy formats (found on the PATH or in its default
Windows folder). `convert_sources.py --check` reports what is missing. Without them,
built-in readers handle docx, pptx and xlsx; PDF tables need `pdfplumber`. The engine itself needs none.
