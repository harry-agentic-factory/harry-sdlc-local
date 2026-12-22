# Changelog

All notable changes to this engine are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the engine uses
[Semantic Versioning](https://semver.org/). The `VERSION` file is the single source of the version; a
release section header is exactly `## [X.Y.Z] - YYYY-MM-DD` (its body is the text of the GitHub Release).

## [Unreleased]

## [0.10.4] - 2026-12-21

Kit Brain (`sdlc brain init|convert|score|judge|grade`, skill `tech-brain`, commandes `/brain:*`), flux bugs piloté par un tracker (commande `tracker`, livrée dans le paquet, commandes `/bugs-*`), rattrapage d'un fait déjà survenu (`set-status --force-reason`), et les correctifs de leur revue ; ce que ces fonctions écrivent suit la langue du projet.

### Added

- **Le lot** : un nom et une liste de stories, déclarés au niveau de l'épic, que les gates savent viser.
  `sdlc lot create <EPIC> <LOT-ID> --stories a,b,c` et `sdlc lot show <EPIC> <LOT-ID>` ; `--lot <LOT-ID>`
  sur `validate-spec-func`, `validate-spec-tech` et `validate-feature`, `--check` compris.
  Recevabilité, en une phrase : **tous les membres au statut d'entrée de la gate** (égalité stricte), et
  **chaque dépendance d'un membre dans le lot ou déjà passée par cette gate** — le seuil est lu sur la
  gate, jamais écrit en dur. La première signature **fige** le lot : la liste des membres ne change plus
  et repasser la même gate est refusé (`lot_frozen`). Un lot ne porte **pas de statut** : l'avancement se
  lit sur les stories, le lot porte une signature datée par gate franchie, avec une empreinte par membre.
  Codes de refus : `unknown_lot`, `empty_lot`, `lot_frozen`, `dep_outside_lot`, `unknown_story`,
  `foreign_story`, `superseded_story`, `duplicate_story`, `lot_needs_epic`. `GateRefused` porte désormais
  un `diagnostic` optionnel : un refus nomme **tous** les fautifs en un appel, pas le premier trouvé.

- **La mesure d'écart d'un lot** : `sdlc lot gap <EPIC> <LOT-ID>` compare ce que les signatures ont figé à
  ce que le workspace dit aujourd'hui, et rend le relevé en JSON. **Elle n'écrit rien**, donc elle se
  rejoue autant qu'on veut, y compris pendant que le lot est en cours. Quatre écarts, tous dérivés des
  signatures : **spec** (égalité d'empreintes), **parcours** (le statut du membre contre la destination de
  la gate signée — un seuil **plancher** : un membre plus avancé n'est pas une dérive), **périmètre** (les
  stories de l'épic qu'aucun lot ne porte) et **validité** (les membres `supersededBy` depuis la signature).
  Chaque relevé porte ses dénominateurs (`members_declared` / `members_measured`) et **nomme** ce qu'il n'a
  pas pu mesurer, avec sa raison : `story_gone`, `doc_gone`, `doc_added`. L'écart est rendu **par gate
  signée**, jamais agrégé. Un lot sans signature est **refusé** (`lot_not_signed`), il ne rend pas un relevé
  vide : un écart sans référentiel n'est pas « zéro écart ».

- **La revue d'une spec joue ses critères** : une revue de gate `spec_func` ou `spec_tech` gagne une section
  `## Must-validate joués`, entre `## Synthèse` et `## Constats`, où chaque critère d'acceptation relu porte
  l'état qu'il rend contre le code **courant**. Quatre états : `rouge` (il mord, sa preuve est exigée), `vert`
  (il ne prouve rien : un **constat** de gravité `M` ou `B` est exigé, nommément, pas par comptage),
  `vert attendu` (non-régression : une commande et un chiffre hors d'elle), `non jouable` (sa raison). Un seul
  code de refus, `criterion_proves_nothing`, levé **avant toute écriture**. Un `vert` d'une **revue ciblée**
  doit être porté par un constat **de cette version** : une table recopiée d'une ronde antérieure est refusée.
  La section est **optionnelle** — une revue qui n'en porte pas reste valide, et la gate `feature` n'en lit
  aucune (`Gate.reviews_criteria`).

### Changed

- **Rupture de format de la signature d'un lot** : `members` passe de `story -> "<blob>,<blob>"` à
  `story -> {"<document>": "<blob>|null"}` — une empreinte **par document** que la gate valide, et `null`
  pour un document qui n'existait pas, au lieu d'être silencieusement sauté. Sans cela, un document apparu
  après la signature était indistinguable d'une vraie dérive de spec. Aucune migration : aucun `lots.json`
  n'existe hors des tests.
  Aucune migration : `lots.json` absent ⇒ aucun lot ⇒ comportement inchangé.
- **Kit Brain** : construire et tenir à jour le Brain d'un projet logiciel. `sdlc brain init --out <dir> [--repos a,b]`
  écrit le squelette du gabarit v2 (21 notes, une note par dépôt, `_questions.md`, `_sources.md`, `00_inbox/`) ;
  `sdlc brain score [--code DIR]*` donne le score de qualité sans modèle (`deterministic-v1`) d'un commit et ses trous.
  Gabarit et score sont ceux de la plateforme Harry SDLC (`sdlc/brain/template.py`, `quality.py`, `grading.py`,
  `citations.py`), portés tels quels : la plateforme importera cette bibliothèque.
- **Évaluer le fond** : `sdlc brain judge` donne la grille du juge et un prompt par note ; `sdlc brain grade`
  calcule la pertinence (barème du juge LLM de la plateforme, `sdlc/brain/grade.py` porté tel quel), la
  justesse (questions de référence comparées à la réponse attendue) et la fidélité (citations vérifiées) à
  partir des verdicts. Le juge est la session Claude (`/brain:eval`) : aucun appel de modèle dans le moteur.
- Skill `tech-brain` (la méthode) et commandes de démarrage `/brain:discovery` (explorer seul), `/brain:questions` (proposer, faire valider et enrichir les questions de référence), `/brain:init` (écrire la V0), puis `/brain:gaps`, `/brain:eval`, `/brain:ingest` (une source), `/brain:note` (une session), `/brain:update` (après une feature, et l'inbox), et `/brain:ask` pour interroger le Brain.
- `sdlc brain convert` : conversion des documents en markdown sans modèle (script `convert_sources.py` du skill
  `tech-brain`), tableaux gardés, cache par empreinte, inventaire avec tokens estimés. Le moteur installe lui-même
  ses lecteurs (markitdown, pdfplumber) dans un environnement privé au premier usage ; le cœur reste sans dépendance.
- `docs/brain-method.md` : qui fait quoi, un diagramme de séquence par commande.

- Bug flow driven by an issue tracker, kept out of the SDLC core (the SDLC knows nothing about the tracker):
  - `tracker` CLI (`bin/tracker`, `tooling/tracker/`), installed next to `sdlc`. Persistence in
    `<workspace>/_tracker/`, local working storage git-ignored by `tracker init` (the signed review verdict is
    copied into its epic folder): `config.json` (built once from the manifest `tracker` block by `tracker init`) and
    `links.json` (one entry per card, never deleted: `new → instructed → reviewed → planned`, human decision,
    linked stories). Commands: `init`, `dir`, `pull [--nature bug]` (records each card priority as its rank in the list), `card [--download]` (saves uploaded attachments under `_tracker/cards/<card>/attachments/` so the investigators read the screenshots), `show`, `instructed`, `decide`,
    `link`, `push [--apply] [--comment]`. `push` only moves a card forward, following its least advanced story;
    a card sent back by a human, accepted by the reporter or ahead of its story is a signal, never a move.
    Trello adapter; credentials read in-process, never printed.
  - `bugs-sync` workflow: symptom extraction (the card's own analysis is stripped), one `investigator` per card
    in waves of 5, then one consolidation pass (cross-card evidence, proof hierarchy, questions capped) that writes
    `_tracker/reviews/<date>/review-bugs.md`.
  - Slash commands `/bugs-sync`, `/bugs-review` (same conventions as `/process-review`: prioritised queue,
    verdict written at each decision, resumable, human signature; then the day's epic with one story per module
    and one commit per bug), `/bugs-run`, `/bugs-push`, `/bugs-status`, `/bugs-close` (the SDLC data written by the flow lives on a daily branch `bugs/<date>` of the data repo, closed by a merge request).

### Changed

- `/investigate` reads a card through `tracker card` instead of calling the tracker API with the manifest
  credentials, and records a card-only investigation with `tracker instructed`.

### Fixed
- **Langue du projet** dans ce que les nouvelles fonctions écrivent (elles écrivaient tout en français) :
  - le journal d'un rattrapage (`set-status --force-reason`) et le titre d'un nouveau journal s'écrivent dans la
    langue de l'épic, relue dans ce que `create-epic --lang` a écrit (`_index.md`, sinon `prd.md`) ; un journal
    existant garde son titre, un épic français est inchangé à l'octet près ;
  - `sdlc lang <EPIC|STORY>` donne cette langue aux outils qui écrivent pour le projet ;
  - le commentaire que `tracker push --comment` pose sur la carte suit la langue de l'épic de ses stories
    (français si le moteur ne sait pas la dire) ;
  - `sdlc brain init --lang en` écrit le squelette en anglais (titres, questions, sections, fichiers de la
    méthode), avec les textes anglais de la plateforme (`sdlc/brain/brain_lang.py`) ;
  - `sdlc brain score`, ses trous et la grille du juge lisent une note dans toutes les langues, comme la
    plateforme : un Brain anglais n'est plus noté sur les mots de la question française.
- Le paquet `harry-sdlc` (wheel, sdist) embarque aussi le paquet `tracker` et la commande `tracker` : une
  installation par pip ne donnait que `sdlc`, et les commandes `/bugs-*` n'avaient rien à appeler.
- `set-status --force-reason` : un rattrapage qui passe l'arête `implemented → reviewed` exige le contrôle du diff
  (`sdlc check-level`) d'une feature en process allégé, comme le chemin normal ; le refus ne nomme
  `--force-reason` que là où il passerait.
- `tracker` : une URL malformée (`api` sans schéma, espace dans une référence de carte) ne fait plus afficher la
  clé et le jeton ; `bin/tracker` résout Python comme `bin/sdlc` et appelle `sdlc` du même moteur (Windows) ;
  `push --apply` enregistre chaque carte dès que le board l'a ; `tracker card <URL>`
  fonctionne ; `install.sh` ne reprend un lien `tracker` que s'il pointe vers une copie du moteur ; `/bugs-push`
  décrit `reporter-accepted` comme le code (stories `done`).
- `install-copy.sh` ne supprime plus une entrée qu'il n'a pas installée (un `~/.claude/commands/brain/` de
  l'utilisateur était effacé) et installe aussi la commande `tracker`.
- `sdlc brain score` / `grade` : fichiers cités vérifiés avec la règle de la plateforme (`<dépôt>/<chemin>`,
  chemin dans un dépôt, fin de chemin ; `.github/...` n'est plus « absent ») ; le squelette et le skill
  enseignent une forme de citation que le parseur lit (`<dépôt>/<chemin>`, plus `dépôt@commit:chemin`).
- `sdlc brain convert` : `--check` fonctionne, `--no-setup` après les entrées aussi ; stdout ne porte que le JSON ;
  un fichier en échec est reconverti au passage suivant ; un cache placé dans un dossier source n'est plus
  converti ; une entrée introuvable est une erreur ; deux dossiers de même nom ne s'écrasent plus ; feuilles xlsx
  nommées par leur relation ; hors ligne, une installation des lecteurs ratée n'est retentée qu'après 24 h
  (`--setup` la relance).

## [0.10.3] - 2026-12-16

Une gate déjà consignée reste fermée : `/process-review` ne repasse plus en brouillon le verdict signé qui l'a fait passer.

### Fixed
- `/process-review` : le verdict signé d'une gate **déjà consignée** n'est plus repassé en brouillon quand une revue
  plus récente apparaît. La gate est fermée : ce que la revue a trouvé est dit à l'humain et traité à la gate
  suivante (ou en dette). Avant, le verdict réécrit en brouillon contredisait la gate consignée, et Harry
  redemandait une signature que plus rien ne permettait de poser.

## [0.10.2] - 2026-12-11

Les livrables dans la langue du projet : un projet anglais reçoit des gabarits, des sections et des lignes de
contrat en anglais, et le moteur relit les deux langues. Un projet français ne voit aucun changement.

### Added
- **Langue des livrables** (AISDLC-I18N-11) : un livrable s'écrit dans la langue du projet, la conversation dans
  celle de la personne, celle de son dernier message (règle « Langue des livrables » de la persona).
  `sdlc create-epic <EPIC> "<titre>" --lang en` écrit les gabarits en anglais ; sans `--lang`, rien ne change
  (français, à l'octet). Un épic garde la langue de sa création : aucun fichier existant n'est réécrit.
- Les noms des sections, par langue, ont une source : `sdlc/lang.py` (livrables, section de maquette, revues,
  verdicts, journaux d'étape, journal des décisions). La persona les donne en deux colonnes, un test les tient
  alignés avec le module.
- **Les lecteurs du moteur lisent les deux langues** : la revue ciblée (`## Targeted review v<n> — …`), le niveau de
  process (`| D<n> | Process level | allégé | … |`, et l'ancienne `Feature size`, colonnes `Decision` / `Choice` ou
  `Value`), les décisions d'un verdict écrites en anglais (`Other fix`, `Ignore — disproportionate`…), la section de
  maquette (`## Mockup fidelity`, `Mockup: <chemin>`, `### Declared deviations`, propriété `icon`). Les noms français
  ne sont jamais retirés : un document signé reste lisible.
- `sdlc check-level` écrit la ligne relevée dans la langue du journal des décisions : `Process level` sous un tableau
  anglais, `Niveau de process` sinon. Le niveau lui-même (`allégé`, `standard`, `renforcé`) ne se traduit jamais.

## [0.10.1] - 2026-12-11

Proportionner au besoin : des choses simples pour des besoins simples. Mesuré une fois, une page d'une quarantaine
de lignes avait produit environ 100 Ko de specs et de revues, trois revues, deux revues ciblées et quatre
signatures, pour un code écrit en une minute.

### Added

- **Niveau de process** (`allégé | standard | renforcé`) : combien de process le travail demande, pas sa taille ni
  sa dangerosité. Proposé au cadrage, consigné en une ligne du journal des décisions `<EPIC>/decisions.md`
  (`| D<n> | Niveau de process | <niveau> | <source> |`, un contrat lu par la CLI et par la plateforme ; absente =
  `standard`). La persona dit comment le choisir, dans l'ordre : `renforcé` pour l'authentification ou les droits,
  les données personnelles, l'argent ou une migration de données ; `standard` pour plusieurs dépôts, une
  dépendance, la CI ou l'infrastructure, plus d'une story ou plus qu'un **petit changement** (un dépôt, au plus 8
  fichiers de code et 300 lignes, tests, documentation et verrous non comptés) ; `allégé` sinon. Il ne descend
  jamais en silence et monte de lui-même.
- Process **allégé** : spec courte en une passe (au plus 3 invariants), maquette **guide** non déclarée (pas de
  tableau de fidélité), gates fonctionnelle et technique sautées, revue de la feature en mode léger, **un seul
  verdict** de rôle `createur` signé par la personne qui a créé la feature. `sdlc validate-feature` l'applique
  (stories prises en `spec_tech`, transition `spec_tech → feature_validated`) et `sdlc status` le dit (champ
  `process_level` pour un épic ou une story).
- **`sdlc check-level <STORY> --repo [<nom>=]<chemin> --base <ref> [--head <ref>] [--remote <remote>]`** :
  contrôle le niveau sur le **diff réel**, avec des règles fixes sur les chemins touchés, sans modèle. Un fichier de
  migration le monte en `standard`, jamais en `renforcé` : le contrôle lit des chemins et ne sait pas si des données
  existantes sont touchées ; une migration de données se décide au cadrage. Avec `--remote`, il lit la base et la
  tête sur ce remote, récupérées d'abord : le code qu'un run a publié, jamais une branche locale restée en arrière.
  Quand il ne peut pas tourner, son erreur dit le niveau qu'il n'a pas pu contrôler (`process_level`). Quand le code touche plus qu'annoncé,
  il **relève** le niveau (nouvelle ligne de `decisions.md`, la dernière gagne) ; en process allégé, il renvoie la
  story en `spec_tech` (nouvelle transition `implemented → spec_tech`, journalisée) pour que ses gates sautées
  reviennent, et nomme les autres stories de la feature qui les ont sautées aussi. Il ne fait jamais descendre le
  niveau. Chaque contrôle, relevé ou non, est consigné dans `<EPIC>/process-level-checks.jsonl` : de quoi mesurer
  si le choix du cadrage était juste. Un projet ajoute ses chemins sensibles, ses chemins ignorés et ses seuils sous
  `process_level` dans `sdlc.config.json`.
- Bibliothèque : `gates.with_process_level(texte, épic, niveau, source)` rend le journal de décisions avec la
  nouvelle ligne, sans fichier, pour un appelant qui range `decisions.md` ailleurs que sur disque.
- En process allégé, `implemented → reviewed` est **refusé** (`level_check_required`) tant que le diff **actuel**
  de la story n'a pas été contrôlé : des commits après le contrôle (une correction) en demandent un nouveau ; un
  dépôt devenu illisible depuis (un workspace de run nettoyé) ne bloque pas. `sdlc run finish --status reviewed`
  passe par le même garde-fou. Le workflow `run-ticket` lance le contrôle avant la revue et après chaque
  correction (étape `level:`, en mode run workspace sur `origin`) ; il s'arrête quand la story est renvoyée en
  conception (`detail: process_level_raised`) ou quand le contrôle ne peut pas tourner sur une feature en process
  allégé (`process_level_check_failed`). Après une correction, c'est lui qui passe la story en `reviewed`, une fois
  le code publié contrôlé (étape `set-status:`) : le correcteur ne la transitionne plus.
- Décision de verdict **`ignored`** (« Ignorer — disproportionné ») : finale, sans dette ni motif ; le choix
  recommandé par défaut pour les mineurs et les suggestions en process allégé.
- `scripts/install-copy.sh` : installation **par copie**, pour une machine sans liens symboliques (Git
  Bash sous Windows, mode développeur désactivé, où `install.sh` échoue en `WinError 5` sur le renommage
  de `current`). Même contenu dans `$CLAUDE_HOME`, en fichiers réels, et la commande `sdlc` posée comme
  wrapper. Rejouable via `$CLAUDE_HOME/sdlc/.copy-manifest` : une entrée disparue du moteur est retirée,
  un fichier non installé par le script n'est jamais touché, l'état perso n'est ni lu ni écrit.

### Changed

- `harry-archi` (revue de gate) : la première question est la **proportion** ; la sur-spécification est un
  constat, une recommandation peut retirer, « valider, aucun constat » est une issue normale, et une revue ciblée
  n'ouvre plus de constat sur la précision ajoutée par la ronde précédente sauf défaut réel.
- `/spec-tech` : les invariants sont proportionnés (« sois exhaustif » retiré) ; `/scope` demande d'abord le dépôt
  quand aucun code n'est visible ; `/refine` dit qu'un run d'usine pose toujours son tronc, même pour une story.
- La règle « La maquette est une exigence » s'applique aux process standard et renforcé (et aux maquettes validées
  comme contrat).
- Le premier nom de la proportion sur `main`, « Taille de la feature » `triviale | standard | risquée`, jamais
  publié dans une version, devient « Niveau de process » `allégé | standard | renforcé` : « risquée » se lisait
  comme un jugement sur la feature, et le critère réel est la sensibilité du travail, pas sa taille. Une ligne
  déjà écrite avec les anciens noms se lit encore ; `gates.parse_feature_size`, `gates.feature_size`,
  `gates.TRIVIAL` et `gates.SIZES` restent comme alias de `parse_process_level`, `process_level`, `LIGHT` et
  `LEVELS`.

### Fixed

- La résolution de l'interpréteur applique le plancher de `requires-python` au lieu de se contenter
  d'une majeure 3. Un `python3` en 3.9 passait sans un mot, puis le moteur cassait en `TypeError` au
  premier document écrit par un agent (`isinstance(x, dict | list)` s'évalue à l'exécution, 3.10+).
  Un candidat trop ancien est sauté au profit du suivant ; un `SDLC_PYTHON` trop ancien est refusé, en
  nommant la version trouvée. `scripts/wheel-smoke.sh` et `scripts/ci-local.sh` passent par la même
  résolution (`$PYTHON` reste prioritaire pour le premier). Un test échoue si le plancher du script et
  `requires-python` divergent.
- `sdlc run finish` sous Windows rejetait **tout** run (`in_modified:…` sur chaque fichier de `in/`) : les chemins
  relevés par le contrôle portaient des `\` alors que le manifeste porte des `/`. Ils sont normalisés en `/`, comme
  les chemins d'artefact qu'enregistrent les gates.
- `bin/sdlc` pose `PYTHONUTF8=1` : sous Windows, les fichiers s'écrivaient dans la page de code (cp1252) et les
  accents d'un ticket devenaient illisibles en UTF-8.
- Les tests n'écrivent plus dans le vrai `~/.claude` sous Windows, où `Path.home()` lit `USERPROFILE` et non `HOME` :
  dans le processus de pytest (`conftest.py`) comme dans les **sous-processus**, où `bin/sdlc init-project`
  écrivait le registre réel parce que les environnements construits par les tests ne posaient que `HOME`.
- `.gitattributes` garde les scripts shell en LF : avec `core.autocrlf=true`, bash échoue dès la première ligne.
- Le verrou de fichier du dépôt data passe par `sdlc.runws.filelock`, qui choisit `fcntl` ou `msvcrt`
  selon ce que la plateforme fournit. `datarepo.py` importait `fcntl` au niveau module ; comme la CLI
  construit ses sous-parsers en important `sdlc.runws`, **toute** commande `sdlc` mourait sous Windows
  en `{"error": "No module named 'fcntl'"}`, `sdlc --version` comprise.
- `sdlc workspace` copie un skill projet dans la bulle quand la plateforme refuse le lien symbolique,
  au lieu de lever. La bulle est régénérable : seule la propagation à chaud d'un skill édité est perdue.
- `bin/sdlc` et `install.sh` résolvent l'interpréteur : **`SDLC_PYTHON`** quand elle est posée, sinon
  `python3`, puis `python`, puis `py -3`. Le nom `python3` était en dur alors qu'une
  installation python.org sous Windows ne pose que `python.exe` et le lanceur `py` : dans Git Bash, la
  commande `sdlc` mourait sur `env: python3: No such file or directory`. Un `SDLC_PYTHON` qui ne répond
  pas est une erreur, jamais un repli silencieux ; sans aucun candidat, le refus est explicite (code 127).
- Les commandes et les agents appellent la CLI par la commande `sdlc` du PATH, et non plus par
  `python3 -m sdlc.cli`, qui n'est résolvable que depuis `tooling/`. Depuis un dépôt de code, l'appel
  échouait en `No module named 'sdlc'` : la session concluait que l'outil d'état était indisponible,
  écrivait les specs et ne créait aucun ticket, laissant `sdlc list` vide et toutes les gates hors d'atteinte.

## [0.10.0] - 2026-11-07

Le manifeste d'un run devient la fiche d'identité complète de ce qu'il a reçu : le Brain par son dépôt, sa branche
et son commit ; les documents un à un ; les dépôts — **cible comprise** — par leur branche et leur commit de départ.

Origine : la question « sur quel commit de mon propre code cet agent a-t-il travaillé ? » n'avait **aucune réponse
dans ce qui est publié**. Le commit de départ de la cible n'allait que dans `code.json`, un fichier jamais publié.

**Un mineur, pas un correctif** : v2 casse un contrat publié — des entrées quittent `files`, les voisins changent
de place, et `MANIFEST_SCHEMA_VERSION` passe à 2. En 0.x, le mineur est le cran des ruptures.

### Added

- `MANIFEST_SCHEMA_VERSION = 2`, **distinct** de `SCHEMA_VERSION`, qui reste à `1` pour `run.json`. La constante
  partagée aurait fait basculer tous les `run.json`, runs légers compris, sans le dire.
- `read_manifest(data) -> Manifest` : la **seule** porte de lecture. Elle accepte v1 et v2, normalise vers une
  forme interne unique (`BrainRef`, `RepoRef`), tolère les clés additives inconnues — c'est la **règle** qui est
  décidée, pas un champ — et refuse tout le reste par son nom (`manifest_unsupported`), jamais à moitié.
- `warnings` dans le manifeste, calculés **une seule fois** et partagés avec le retour de `run init` : les deux
  listes étaient construites séparément et rien ne les gardait égales.
- `scope_empty` : un périmètre vide est légitime, mais il est désormais **écrit**.
- `base_defaulted` : dit qu'une base vient du défaut de l'hôte et non d'un choix.

### Changed

- `in/manifest.json` : clés `schema_version, run_uid, scope, brain, files, repos, dirty, warnings`.
  `files` ne porte plus que des **documents** ; `repos` porte les dépôts montés, **cible comprise**, avec
  `{repo, branch, commit, role}` ; `brain` est `null` ou `{repo, branch, commit}` — jamais un commit sans sa
  branche. La liste des notes du Brain **disparaît** : `brain.commit` les fige déjà.
- `brain.repo` vient du **pin** (la source déclarée), jamais de la provenance de la résolution.
- `controls`, `code.check_code`, `docs` et la garde « déjà cloné » de `run clone` passent tous par
  `read_manifest`. Laissée telle quelle, cette garde (`any("commit" in e for e in files)`) serait devenue
  toujours fausse en v2 et `run clone` aurait pu cloner par-dessus un run qui a déjà son code.
- `code.prepare_code` rend les dépôts montés plutôt que des entrées de manifeste ; le commit de la cible est **le
  même objet** que celui écrit dans `code.json` — un calcul, pas deux.

### Removed

- `layout.neighbour_key` : plus aucun appelant.

### Compatibility

Un workspace **v1** reste lisible, contrôlable et publiable : un run ouvert au moment de la montée de version
n'est pas cassé. `run clone` sur un manifeste v1 le laisse en v1 plutôt que de prétendre à une v2 dont il n'a pas
le `brain.repo`.

## [0.9.0] - 2026-11-02

Fidélité aux maquettes validées : quand une story d'écran a une maquette, le moteur la connaît, la nomme et la
contrôle — dans le format des specs, aux gates, dans la recette et dans la revue de maquette.

Origine : un panneau livré sans ses icônes, sans son trait de liaison et en italique, alors que la maquette
validée les montrait, avec 99 contrôles d'alignement au pixel tous verts.

### Added

- `tooling/sdlc/maquette.py` : la déclaration d'une maquette, la lecture de la section « Fidélité à la maquette »,
  la forme fermée de la colonne `Contrôle` et **la** règle de comparaison, en un seul endroit.
- Section **conditionnelle** `## Fidélité à la maquette` dans `spec-func.md` et `spec-tech.md`
  (`CONDITIONAL_SECTIONS`), obligatoire dès qu'une maquette est déclarée, absente sinon.
- Les trois gates **refusent** (`maquette_section_missing`) la spec d'un écran à maquette sans section conforme,
  avant toute écriture, en nommant la story, le document et la cause parmi cinq.
- `sdlc fidelity <STORY|EPIC>` : l'état de la fidélité, en lecture seule, sans code de retour non nul.
- `sdlc maquette extract | verdict | socle` : lire la table, rendre un verdict de comparaison, et dire ce qu'une
  maquette dessine hors du design system. `verdict` et `socle` sont les **seules** sous-commandes à porter un code
  de retour métier.
- Bloc `socle.<repo>` du manifest (`tokens`, `components`) : le design system est **résolu par projet**, aucun nom
  de jeton ni chemin n'est en dur dans le moteur.
- Règle de persona **« La maquette est une exigence »**, écrite une fois et pointée par neuf prompts : la maquette
  se lit, c'est une exigence, un conflit se **déclare** au lieu d'être tranché en silence, et un écart à une
  maquette validée par un humain **remonte à l'humain** même quand les gates sont déléguées.
- Étape « 2 bis. Comparaison à la maquette » du skill `recette-ui`, **avant** les mesures d'alignement, et
  obligatoire dès que la spec porte la section. Le `recetteur` la porte dans ses **trois** énoncés de condition de
  sortie.
- Mode **revue de maquette** de l'agent architecte, avec son verdict (`kind: maquette-verdict`,
  `validated | validated_with_fixes | returned`), et le guide `docs/maquettes.md`.
- `docs/engine-distribution.md` : comment une version du moteur atteint les sessions — et le piège des deux
  consommations avec un dossier sans version au milieu.

### Changed

- Le contrat « modèles de commande ↔ sections » vérifie désormais la **position** des sections conditionnelles, et
  couvre `full-spec.md`, qui duplique les formats **en prose** et n'était couvert par rien.
- `full-spec.md` : une story à maquette ne peut pas sauter la spec-func.
- Le `reviewer` contrôle la table de la maquette au même titre que les invariants, et `review.md` porte une
  section « Fidélité à la maquette » quand la story en a une.

### Mesuré pendant le développement, et qui a changé la conception

- **Déduire la maquette du numéro de la story a été implémenté, mesuré, puis supprimé** : sur 126 stories réelles,
  17 détections dont **14 fausses**, le suffixe numérique d'une maquette étant un numéro de **version**. Un
  correctif existait (3 détections, 3 justes) et a été écarté : il ne marche que par corrélation avec une habitude
  de nommage, une mauvaise détection échoue **fermé et trompeur** là où une non-détection échoue ouvert, et une
  convention de nommage est de la connaissance projet. Seule une **déclaration** crée l'obligation ; un projet qui
  veut une convention la déclarera dans son manifest.
- Le filet de remplacement ne nomme **aucun** fichier : il dit qu'une maquette est *possible*. Par story il se
  déclenchait sur 86 des 126 — il est donc **agrégé par épic**, un signal illisible n'étant pas un filet.
- Une liste de valeurs se compare en **suite ordonnée**, jamais en ensemble : l'attendu du cas de référence répète
  le même dessin à deux étapes, et un ensemble aurait écrasé le doublon.
- La colonne `Contrôle` n'accepte que des propriétés **longhand** : la valeur calculée d'une raccourcie porte ce
  qu'on ne mesure pas.
- Un signalement de sélecteur compte **une fois par règle** : par déclaration, il en sortait 44 pour 6 règles.

### Point de retour arrière

Le refus de gate est le seul point qui porte un risque de régression sur les épics existants. Le retirer laisse la
commande d'état et les sous-commandes d'analyse intactes.

## [0.8.4] - 2026-10-05

### Added

- Brain: 9th category `recette` (reader profile `technique`) for the e2e corpus, test sequences and acceptance
  rules. Default deduction rules `e2e/**` and `**/recette*.md`, evaluated after `cicd` and before `exploit`.

### Changed

- Brain: `CATEGORIES` is now the display order and starts with `usage`:
  `usage, produit, archi, repo, config, cicd, recette, exploit, observ`.

## [0.8.3] - 2026-10-04

### Added

- `/promote <EPIC>`: closes an epic after the human go (signed verdict, `/doc-feature` on every touched repo, merge
  of the epic trunks into `main`, rebuild and deploy from `main`, full e2e non-regression, stories `done`). The
  `/bugs-push` step runs only when that command is installed. It points to the living-document rule like the other
  writers.

### Changed

- Fixed deliverable formats: every document written by the commands and agents has exactly one `#` title and
  fixed `##` sections, with exact names, in order, without suffix; anything else is a `###` inside the matching
  section. Persona rule « Format des livrables » (`claude/sdlc/harry.md`) with the table of types and the headings
  Harry tended to write instead (from past engagements), and one template per writer:
  - `/scope` `prd.md`: Contexte, Besoin, Périmètre, Hors périmètre, Critères de succès, Sources;
  - `/refine` `refine.md`: Stories (the `| Story | Titre | Deps | Repos |` table, then one
    `### <STORY> — <titre> · deps: … · repos: …` per story), Ordre suggéré, Protocole de branches, Sources;
  - `/spec-func` `spec-func.md`: Comportement, Critères d'acceptation (Given/When/Then, one « 🔬 Must-validate » per
    criterion), Tests obligatoires au build, Sources;
  - `/spec-tech` `spec-tech.md`: Invariants (the `| id | Énoncé | Contrôle sur diff | Portée |` table), Plan par repo
    (one `###` per repo), Tests, Sources; `/full-spec` uses the same four templates;
  - gate reviews (`harry-archi`): Revue ciblée v<n> — <date> (from version 2), Synthèse, Constats, Sources; verdicts
    (`/process-review`): Décisions, Ajouts humains, Discussions, Signatures précédentes. Front matter, finding table,
    `Rôle` column, `## Revue ciblée` and the `## Décisions` table are unchanged (read by `tooling/sdlc/gates.py`);
  - step journals, one block per pass added at the top under the title, `## Recap` first (read by `sdlc status`):
    `implement.md` (Recap, Commits, Fichiers par repo, Build et tests, Décisions d'implémentation), `review.md`
    (Recap, Invariants, Pièges prod-only, Notes), `deploy.md` (Recap, Détail, Retour arrière), `acceptance.md`
    (Recap, Environnement et méthode, Verdict par AC, Repro), `demo.md` (Recap, Déroulé, Critères montrés). The
    `agent-resilience` journal convention drops the dated `## <ISO 8601> — …` heading (the timestamp is in the Recap).
  - An existing document is renamed to these sections at its next rewrite, without losing content.
- `sdlc create-epic` scaffolds `prd.md` and `refine.md` with these sections (`workspace.DELIVERABLE_SECTIONS`);
  story stubs stay a single title line (`sdlc status` counts a longer file as produced).

## [0.8.2] - 2026-10-01

### Changed

- `/process-review` speaks French to the human: the queue is announced in a sentence, evidences by their subject
  (id in parentheses), decision cards labelled « Appliquer la recommandation », « Autre correction », « Accepter avec
  réserve », « Rejeter le constat », « Passer outre », « En discuter », and the signature outcome asked in words; the
  verdict still stores the same values (SAMPLE-GATES-22 review).
- Persona: profiles are kept without being announced (platform: the connected person's profile, PO by default);
  the register follows the person, not the profile a command adopts; paths only on request for technical profiles;
  the rule section is written without arrows; signature wording works both on the platform and locally.
- `Sortie` sections point to the rule in a short form; `/implement` announces its skills in a sentence; `/ticket`
  names documents by their title.

## [0.8.1] - 2026-10-01

### Changed

- Persona rule « Écrire pour un humain » (`claude/sdlc/harry.md`, SAMPLE-GATES-22): every message to the human is
  written in sentences — no arrows as a writing device, no front-matter fields or internal values, no file paths, no
  command names; documents named by their title, finding counts in words, end-of-turn recap of at most 5 lines, never
  about the tooling, register by profile (PO/BA product language; techlead/dev/solo may add technical detail, still in
  sentences), « tu » by default. Includes a before/after reference example. File formats are unchanged.
- The `Sortie` sections of `/scope`, `/refine`, `/spec-func`, `/spec-tech`, `/validate-spec-func`,
  `/validate-spec-tech`, `/validate-feature` and `/process-review` follow that rule (paths and the `sdlc validate-…`
  command only for the techlead/dev/solo profiles, on request); profile switches are no longer announced.

## [0.8.0] - 2026-10-01

### Added

- Gate model « the agent recommends, the human decides » (SAMPLE-GATES-2): slash commands
  `/validate-spec-func`, `/validate-spec-tech`, `/validate-feature` and `/process-review`. A gate is an agent review
  (`review-spec-func.md`, `review-spec-tech.md`, `review-feature.md`: numbered `B`/`M`/`m`/`S` findings with
  evidence, recommendation and consensus; a targeted re-review is a new version) and a human verdict
  (`review-<gate>-verdict.md`, `draft` until the human signs it, outcome `validated | validated_with_reserves |
  returned | bypassed`), processed point by point and resumable by `/process-review`.
- `harry-archi` review document mode.
- `sdlc validate-feature <EPIC>` and the `feature_validated` status between `spec_validated` and `implemented`
  (skippable, like the other gates): one verdict per role (`po`, `techlead`), the stories move only when both are
  signed.
- `sdlc validate-spec-func|validate-spec-tech|validate-feature --verdict <path>`: the verdict is checked (signed,
  human signer, every finding decided, matching gate, target and review version), then the gate writes a journal
  entry with `git hash-object` refs of the review and the verdict, links them (`review_spec_func`,
  `review_spec_func_verdict`, …) and turns `reserve`/`bypassed` decisions into idempotent `pm` debt items, only when
  the stories move. Optional `gates.signers` allow-list in `sdlc.config.json`. Refusals carry a stable `code`.
- `sdlc status`: `awaiting` hints for the spec gates and a `gates` field with the linked gate documents.
- Routed returns `spec_validated | feature_validated → spec_tech | spec_func` (`sdlc reject`).

### Changed

- **BREAKING** — `validate-func` and `validate-spec` are renamed `validate-spec-func` and `validate-spec-tech`;
  the old names (plus `validate-tech`, `validate-epic`) stay as aliases but, like the new names, **refuse** the
  transition without `--verdict` pointing to a verdict signed by a human (`--review` alone is no longer enough). The
  output `gate` is now `spec_func | spec_tech | feature` (the `validated` key is kept, equal to `advanced`).
- `/spec-func`, `/spec-tech`, `/full-spec`, `/run-story`, the persona, the `loop-engineering` skill and doc and the
  README describe the new gates; `/run-story` runs unattended from `feature_validated` and stops at each gate
  signature.
- Feature gate, role verdicts (SAMPLE-GATES-14): when `review-feature.md` has a `Rôle` column, each role verdict
  (`po`, `techlead`) decides only the findings of its own role (`po+techlead` findings are decided by both); without
  the column the previous rule applies (every verdict decides every finding).

### Fixed

- Verdict front matter: inline comments (`key: value  # note`) are ignored when the verdict is read.

## [0.7.1] - 2026-09-26

### Added

- Persona rule « Écrire un document vivant » (`claude/sdlc/harry.md`): optimistic locking for sessions and
  sub-agents writing a living document of the data repository (`git hash-object` on read, re-check before
  writing, Edit/Write only, `conflict` block on divergence); the 15 commands and agents that write such a
  document point to it (SAMPLE-WORKSPACE-13).

### Changed

- Local rendering of a round into `<STORY>/<type>.md` is a compare-and-swap: re-read just before the atomic
  rename, redone on the latest bytes if the file changed underneath (at most 3 times), then `put_conflict`
  with the run left replayable (SAMPLE-WORKSPACE-13).
- `run-ticket` (off mode): the prompts that write a living document remind the rule, and a result with
  `conflict` stops the workflow with `doc_conflict` and the observed `status_now`, without transition. Run
  workspace mode is unchanged (SAMPLE-WORKSPACE-13).

## [0.7.0] - 2026-09-26

### Added

- Run workspace of an autonomous agent: `sdlc run init/finish/clean/list`, `sdlc doc read/list/add` and the
  `sdlc.runws` library API (SAMPLE-WORKSPACE-1).
- Code runs: `sdlc clone`, `run-ticket.js` in run workspace mode and the per-project `runWorkspace` flag
  (opt-in, absent means unchanged behaviour) (SAMPLE-WORKSPACE-2).
- Brain tooling: `sdlc brain normalize|lint|snapshot|diff|history`, the `brainRef` manifest key and the
  `sdlc.brain` library API (SAMPLE-WORKSPACE-10).
- Packaging and release: the `harry-sdlc` Python package (no dependency, `py.typed`), `sdlc --version`
  (`X.Y.Z (release)` or `X.Y.Z-dev+<sha>[.dirty] (dev: <path>)`), installation on a git tag under
  `HARRY_SDLC_HOME` with an atomic `current` link, the `ci` and `release` GitHub workflows and the release
  scripts (`scripts/`) (SAMPLE-WORKSPACE-3).

### Changed

- `install.sh` requires an argument: a release tag `vX.Y.Z` or `--dev <path>`; every link it manages goes
  through `HARRY_SDLC_HOME/current`. `make install` is the dev mode on the current copy.

### Fixed

- `engine_version()` reports the exact version once packaged (it silently returned `0.1.0` outside a
  working copy).
- `run-ticket` deploys through the project manifest (PR #53).
- Brain links: nothing is extracted inside fenced code blocks (```` ``` ```` / `~~~`) any more; inline code
  is still scanned (SAMPLE-WORKSPACE-10).
