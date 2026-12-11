# Prise en main de `harry-sdlc-local` — mode opératoire

> Pour qui : un développeur qui n'a jamais lancé la SDLC locale. On part d'une machine nue, on installe
> le moteur, on crée un projet, on cadre une feature, on la code, on la déploie sur un docker local et on
> la recette. Tout se tape au clavier ; chaque bloc est copiable tel quel.
>
> **Durée** : 1 h 30 à 2 h en atelier. **Ce qui a été mesuré** : le parcours complet a été rejoué de bout
> en bout sur un projet jouet (26 échanges, 32 min de travail machine) le 8 décembre 2026, sur le moteur
> `0.10.0-dev+c982464` (`main`). Les écarts constatés sont listés au § 10 — **lis-le avant l'atelier**.

---

## 0. Ce que tu vas construire

Une petite application de tâches (React + FastAPI, docker compose) à laquelle on ajoute une **date
d'échéance** : saisie à la création, affichage dans la liste, tri par échéance. La feature traverse toute
la chaîne : cadrage → spec → gates signées → code → revue → déploiement docker → recette → promotion.

Trois dépôts entrent en jeu, et il faut les distinguer dès le début :

| Dépôt | Rôle | Qui l'écrit |
|---|---|---|
| **le moteur** `harry-sdlc-local` | les commandes, les agents, la CLI `sdlc`. Sans état. | personne, pendant l'atelier |
| **le dépôt de code** (ici `taskflow`) | l'application | toi + les agents |
| **le dépôt data** `<projet>-sdlc-local` | les tickets : `.md` + `status.json`. **La vérité du SDLC vit ici.** | les commandes `/scope`, `/spec-*`… |

---

## 1. Prérequis

### 1.1 macOS / Linux

```bash
git --version          # >= 2.30
python3 --version      # >= 3.11   <- obligatoire : la CLI est un module Python
docker info            # le démon doit répondre
node --version         # >= 18 (Playwright pour la recette UI, facultatif au début)
claude --version       # Claude Code installé et connecté
```

### 1.2 Windows — **à faire avant l'atelier, pas pendant**

Le moteur n'a jamais été testé sous Windows : aucun de ses scripts ni de sa documentation ne mentionne
Windows, WSL ou Git Bash. Trois points durs, mesurés par lecture de `install.sh` et de `bin/sdlc` :

1. **Il faut un Python 3, peu importe son nom.** Le cœur du moteur est un programme Python (zéro
   dépendance tierce, pas de venv, pas de `pip install`). `bin/sdlc` et `install.sh` cherchent, dans
   l'ordre, `python3`, puis `python` s'il est en 3.x, puis le lanceur Windows `py -3` ; sans aucun des
   trois, ils refusent avec un message explicite au lieu d'un `env: python3: No such file or directory`.
   Un poste où seul `python` répond — le cas d'une installation python.org, qui ne pose pas
   `python3.exe` — fonctionne donc sans rien ajouter. Vérification :
   ```bash
   python --version   # ou python3 --version, selon ce qui répond
   ```
   Pour imposer un interpréteur précis (plusieurs versions installées, un venv, un chemin exotique),
   pose `SDLC_PYTHON` ; elle gagne sur la détection, et un chemin qui ne répond pas est refusé au lieu
   d'être contourné :
   ```bash
   echo 'export SDLC_PYTHON="/c/Program Files/Python312/python.exe"' >> ~/.bashrc
   ```
   *Version requise* : **3.11 ou plus**, et ce n'est pas négociable — le code évalue des annotations à
   l'exécution (`isinstance(x, dict | list)`), une syntaxe qui n'existe qu'à partir de 3.10. Le moteur
   **refuse** un interpréteur plus ancien, en nommant ce qu'il a trouvé :
   ```
   sdlc: Python 3.11 ou plus est requis ; trouvé : python3 (3.9.6)
   sdlc: installe une version plus récente, ou désigne-la avec SDLC_PYTHON=/chemin/vers/python
   ```
   Un candidat trop ancien est **sauté** au profit du suivant : un poste dont `python3` est en 3.9 et
   `python` en 3.12 fonctionne sans rien faire. Vérifier la version, pas seulement la présence :
   ```bash
   python3 -c 'import sys; print(sys.version)'   # ou python -c ... selon ce qui répond
   ```
2. **Les liens symboliques.** L'installation ne copie rien : elle pose des **liens** de `~/.claude/...`
   vers le moteur. Sous Git Bash, `ln -s` **copie** le fichier au lieu de lier, sauf si les deux
   conditions suivantes sont réunies :
   - le **mode développeur** de Windows est activé (Paramètres → Confidentialité et sécurité → Pour les
     développeurs → Mode développeur) ;
   - la variable `MSYS` demande les liens natifs :
     ```bash
     echo 'export MSYS=winsymlinks:nativestrict' >> ~/.bashrc
     ```
   Le mode développeur s'ouvre par **Win + R** puis `ms-settings:developers` (Windows 11 : Paramètres →
   Système → Pour les développeurs ; Windows 10 : Mise à jour et sécurité → Pour les développeurs). Un
   Git Bash lancé **en administrateur** donne le même privilège, à refaire à chaque fois.

   Le test qui tranche, après avoir rouvert le terminal :
   ```bash
   ln -s /tmp ~/test-lien && ls -ld ~/test-lien   # lrwxrwxrwx ... -> /tmp  => bon
   rm ~/test-lien
   ```
   S'il affiche `-rw-` au lieu de `lrwxrwxrwx`, le privilège manque encore et `install.sh` échouera sur
   `PermissionError: [WinError 5]` au moment de basculer `current`.

   **Si le mode développeur est interdit par la politique de l'entreprise**, n'insiste pas : installe par
   copie.
   ```bash
   scripts/install-copy.sh
   ```
   Même contenu dans `~/.claude`, en fichiers réels, sans `current` ni lien. Deux contreparties à dire aux
   stagiaires : **relancer le script après chaque `git pull`** du moteur, et pas de retour arrière de
   version. Un seul lien subsiste ailleurs dans le moteur — `sdlc workspace` symlinke les skills
   *spécifiques projet* dans la bulle de l'agent — et il ne s'exécute que si le dépôt data en déclare :
   un projet neuf n'en a aucun.
3. **La ligne de PATH va dans `.zshrc`.** Quand aucun dossier du PATH n'est inscriptible, `install.sh`
   ajoute `~/.local/bin` au PATH **de zsh**. Sous Git Bash, cette ligne ne sert à rien : il faut l'ajouter
   soi-même à `~/.bashrc` (voir le point 1).

> **Plan B si les liens symboliques résistent** : travailler dans WSL2 (Ubuntu), où tout le parcours
> ci-dessous s'applique sans modification. C'est aussi la cible la plus proche de la future distribution
> par marketplace de plugins Claude, qui supprimera complètement cette question des liens.

---

## 2. Installer le moteur

### 2.1 Première installation (version publiée)

```bash
cd ~/dev          # ou n'importe quel dossier de travail
git clone --depth 1 --branch v0.10.0 https://github.com/harry-agentic-factory/harry-sdlc-local
./harry-sdlc-local/install.sh v0.10.0
```

Sortie attendue (fin) :

```
installed v0.10.0 -> ~/.local/share/harry-sdlc/v0.10.0
current -> v0.10.0
linked ~/.claude/commands/scope.md
... (une ligne par commande, agent, workflow, skill)
linked ~/.claude/sdlc/harry.md
0.10.0 (release)
```

Le clone jetable du début ne sert qu'à l'amorçage : tu peux le supprimer, le moteur actif est désormais
`~/.local/share/harry-sdlc/v0.10.0`.

### 2.2 Travailler sur `main` (ce qu'il faut pour l'atelier)

⚠️ **Le tag `v0.10.0` ne contient pas les derniers apports de `main`** (notamment le *niveau de
process* — `allégé` / `standard` / `renforcé` — qui proportionne la profondeur des specs). Deux options :

```bash
# option A (recommandée pour l'atelier) : un clone de main, monté en mode dev
git clone https://github.com/harry-agentic-factory/harry-sdlc-local ~/dev/harry-sdlc-local
cd ~/dev/harry-sdlc-local && make install        # = ./install.sh --dev "$PWD"

# option B : attendre qu'un tag v0.10.1 soit publié, puis
~/.local/share/harry-sdlc/current/install.sh v0.10.1
```

En mode dev, `sdlc --version` répond `0.10.0-dev+<sha> (dev: <chemin>)`. Éditer un fichier du clone change
**immédiatement** ce que Claude utilise : c'est voulu, c'est le mode de travail du mainteneur.

### 2.3 Vérifier l'installation

```bash
sdlc --version
readlink ~/.claude/commands/scope.md         # -> .../harry-sdlc/current/claude/commands/scope.md
readlink ~/.local/share/harry-sdlc/current   # -> v0.10.0  (ou le chemin du clone en mode dev)
ls ~/.claude/agents ~/.claude/commands ~/.claude/skills ~/.claude/workflows
cat ~/.claude/sdlc/projects.json             # le registre, vide au départ
```

**Ce que l'installation ne touche jamais** : `~/.claude/sdlc/profile`, `projects.json` (créé seulement
s'il manque), `settings.json`, et tout fichier ou lien qui n'est pas le sien (elle écrit `skipped (not
managed)` et passe).

### 2.4 Changer de version, revenir en arrière

```bash
~/.local/share/harry-sdlc/current/install.sh v0.9.0    # retour arrière : bascule seule, aucun clone
~/.local/share/harry-sdlc/current/install.sh v0.10.0   # et retour
```

Mesuré : le retour arrière déplace `current`, puis **retire les liens orphelins** (les skills qui
n'existaient pas dans l'ancienne version, par exemple `deploy-docker`). Une branche est refusée :
`install.sh main` sort en usage sans rien écrire.

> **Piège mesuré** : `install.sh` pose la commande `sdlc` dans **un dossier de ton PATH**
> (`/usr/local/bin`, `/opt/homebrew/bin`, puis `~/.local/bin`), même quand on lui donne un
> `CLAUDE_HOME` de bac à sable. Si tu testes une seconde installation en parallèle, elle **repointe ta
> commande `sdlc` globale**. Vérifie après coup : `readlink $(which sdlc)`.

---

## 3. Le dépôt de code

Pour l'atelier, pars d'une application jouet — par exemple une copie du dépôt de formation, renommée pour
que personne ne travaille sur l'original :

```bash
mkdir -p ~/dev/atelier && cd ~/dev/atelier
git clone --depth 1 https://github.com/harry-agentic-factory/harry-claude-training-sample taskflow
cd taskflow
rm -rf .git .github .claude && git init -q && git add -A
git commit -qm "chore: socle taskflow (todo React + FastAPI)" && git branch -M main
```

Vérifie que la pile démarre **avant** de parler de SDLC — sinon tu débogueras docker au milieu d'une gate :

```bash
docker compose up -d --build
curl -s localhost:8000/health        # {"status":"ok"}
open http://localhost:8080           # la liste des tâches
docker compose down
```

> **Conflit de ports.** `8080` est occupé sur beaucoup de postes (Keycloak, Jenkins…). Le compose lit
> `BACKEND_PORT`, `FRONTEND_PORT` et `VITE_API_URL` : donne-leur des valeurs libres plutôt que d'éteindre
> autre chose.
> ```bash
> BACKEND_PORT=8201 FRONTEND_PORT=8281 VITE_API_URL=http://localhost:8201 docker compose up -d --build
> ```

---

## 4. Créer et configurer le projet SDLC

### 4.1 Créer le dépôt data

Un projet = un **préfixe** + un **dépôt data** + une entrée dans le registre. Depuis n'importe où :

```bash
cd ~/dev/atelier
sdlc init-project TASKFLOW --path ~/dev/atelier/taskflow-sdlc-local --repos taskflow
```

```json
{ "prefix": "TASKFLOW", "workspace": ".../taskflow-sdlc-local",
  "repos": ["taskflow"], "schemaVersion": "0.2.0", "registered": true }
```

Contrôles :

```bash
sdlc projects                      # TASKFLOW apparaît
sdlc --project TASKFLOW list       # {"tickets": []} : data prête, vide
```

### 4.2 Remplir le manifest

`init-project` scaffolde un `sdlc.config.json` **minimal** : il faut le compléter à la main, c'est la
carte que lisent tous les agents. Édite `~/dev/atelier/taskflow-sdlc-local/sdlc.config.json` :

```json
{
  "prefix": "TASKFLOW",
  "workspace": ".",
  "reposRoot": "/Users/<toi>/dev/atelier",
  "repos": { "taskflow": null },
  "roles": { "taskflow": "code" },
  "brain": null,
  "refBranch": "main",
  "deploy": {
    "taskflow": {
      "environments": {
        "dev": {
          "skill": "deploy-docker",
          "compose": "taskflow/docker-compose.yml",
          "service": "backend",
          "up": "docker compose -f /Users/<toi>/dev/atelier/taskflow/docker-compose.yml up -d --build",
          "health": "http://localhost:8000/health"
        }
      }
    }
  },
  "recette": {
    "taskflow": {
      "tool": "api",
      "health": "/health",
      "environments": {
        "dev": { "baseUrl": "http://localhost:8000", "uiUrl": "http://localhost:8080" }
      }
    }
  },
  "credentials": { "source": "host" },
  "board": { "type": "null" },
  "escalation": { "review": "auto", "deploy": "human-confirm",
                  "recette": "auto-then-human", "nonreg": "human-on-fail" },
  "schemaVersion": "0.2.0"
}
```

Ce que chaque bloc commande :

| Clé | Ce qu'elle décide |
|---|---|
| `reposRoot` | la base à partir de laquelle `repos` se résout — et ce qui permet d'omettre `--project` quand on est **dans** le dépôt de code |
| `deploy.<repo>.environments.dev` | l'agent `deployer` charge le skill `deploy-docker` et déploie **le seul service concerné** sur le compose local |
| `recette.<repo>` | l'agent `recetteur` sait où taper (`baseUrl`) et avec quel outil (`api` = curl, `ui` = Playwright) |
| `escalation` | ce qui s'enchaîne tout seul et ce qui s'arrête pour toi |
| `credentials.source: host` | les agents utilisent tes identifiants ambiants (`.netrc`, `~/.kube/config`) **sans jamais les lire ni les afficher** |

Contrôles :

```bash
sdlc --project TASKFLOW config                            # la vue RÉSOLUE (chemins absolus)
sdlc --project TASKFLOW config --raw                      # le fichier brut
sdlc --project TASKFLOW deploy-target taskflow --env dev   # la cible concrète du deployer
```

### 4.3 Versionner la data

```bash
cd ~/dev/atelier/taskflow-sdlc-local
git add -A && git commit -qm "chore(sdlc): manifest du projet TASKFLOW"
```

La data est git-trackée : un mauvais pas se `git revert`. C'est la seule mémoire du SDLC.

---

## 5. La session Claude : cadrer et spécifier

Ouvre Claude Code **dans le dépôt de code** (`~/dev/atelier/taskflow`). Toutes les commandes ci-dessous se
tapent dans la conversation, pas dans le shell.

### 5.1 Charger la persona

```
/harry techlead
```

Profils : `PO`, `BA`, `techlead`, `dev`. Le profil vit dans la conversation, pas dans un fichier ; les
commandes le basculent d'elles-mêmes (`/implement` passe en `dev`).

### 5.2 Cadrer

```
/scope Ajouter une date d'échéance aux tâches : saisie optionnelle à la création,
affichage dans la liste, et tri par échéance la plus proche d'abord.
```

Ce qui est produit, dans le dépôt data :

```
TASKFLOW-1/prd.md          le besoin, le périmètre, ce qui est exclu
TASKFLOW-1/decisions.md    le journal des décisions, une ligne par arbitrage
```

**La ligne à regarder en premier** est le *niveau de process* — c'est lui qui décide de la profondeur
du reste :

```markdown
| # | Décision | Choix | Source |
|---|---|---|---|
| D1 | Niveau de process | standard | proposé par Harry, à confirmer |
```

| Niveau | Ce que ça change |
|---|---|
| `allégé` | spec courte en une passe, **gates fonctionnelle et technique sautées**, une seule revue, **une seule signature** (celle du créateur), diff contrôlé avant la revue |
| `standard` | le pipeline complet, proportionné |
| `renforcé` | pipeline complet sans raccourci, tests de sécurité |

Il monte de lui-même : `renforcé` dès qu'on touche à l'authentification, aux droits, aux données
personnelles, à l'argent ou à une migration de données existantes ; au moins `standard` pour plusieurs dépôts,
une dépendance, la CI, un changement de schéma ou plus qu'un petit changement (8 fichiers de code, 300 lignes).
Après l'implémentation, et à nouveau après chaque correction, `sdlc check-level` le vérifie sur le diff réel et le
relève si besoin. **Pour une démonstration courte,
demande `allégé` ; pour montrer la chaîne complète, garde `standard`.**

### 5.3 Découper

```
/refine TASKFLOW-1
```

Produit `TASKFLOW-1/refine.md` (stories, dépendances, dépôts touchés, protocole de branches) et **crée les
tickets** dans la state-machine. Contrôle immédiat :

```bash
sdlc --project TASKFLOW list
```

Si la liste est encore vide, **arrête-toi** : rien de ce qui suit ne fonctionnera (voir § 10, défaut n° 1).

> Nomme les stories avec le préfixe du projet (`TASKFLOW-1-1`) plutôt que `US-1` : la CLI accepte
> n'importe quel identifiant, et des `US-1` dans deux épics différents deviennent vite ambigus.

### 5.4 Spécifier et passer les gates

```
/spec-func TASKFLOW-1-1          → spec-func.md : critères Given/When/Then + un test exact par critère
/validate-spec-func TASKFLOW-1   → GATE 1 : revue d'agent, puis TON verdict
/spec-tech TASKFLOW-1-1          → spec-tech.md : plan + invariants
/validate-spec-tech TASKFLOW-1   → GATE 2
/validate-feature TASKFLOW-1     → GATE 3 : l'épic entier, deux rôles (PO + tech lead)
```

Chaque gate se joue en deux temps, et c'est le cœur de la méthode :

1. un agent **recommande** — il écrit `review-<gate>.md` avec ses constats (bloquants / majeurs / mineurs) ;
2. tu **décides** — `/process-review` te les présente un par un ; pour chacun : `appliquer`,
   `ignorer — disproportionné`, ou une autre suite ;
3. tu **signes** — le verdict est écrit en clair, et la CLI refuse la transition sans lui :

```yaml
---
kind: verdict
gate: spec_func
target: TASKFLOW-1
status: signed
outcome: validated
signed_by: Prénom Nom
signed_at: 2026-12-08T17:46:16Z
---
```

```bash
sdlc --project TASKFLOW status TASKFLOW-1     # état + artefacts produits
sdlc --project TASKFLOW review-findings TASKFLOW-1 --gate spec_func   # les constats, tels que la gate les lit
```

Pour rejeter plutôt que valider :

```bash
sdlc --project TASKFLOW reject TASKFLOW-1-1 --to spec_func --note "le tri n'est pas spécifié sous filtre"
```

---

## 6. Implémenter

```
/implement TASKFLOW-1-1
```

Ce qui se passe : Harry passe en profil `dev`, crée un **worktree isolé** pour le ticket, suit le plan du
`spec-tech.md` sans le re-designer, écrit le code **et les tests**, et boucle jusqu'au vert.

```bash
sdlc --project TASKFLOW worktree TASKFLOW-1-1       # create-or-reuse, chemin déterministe
ls ~/dev/atelier/_wt/taskflow/                      # <- le worktree du ticket
```

Le chemin est toujours `<parent du dépôt>/_wt/<dépôt>/<branche>`. Ajoute `_wt/` une fois à ton espace de
travail VS Code : toutes les stories en vol y apparaissent côte à côte.

**Règle à dire aux stagiaires** : pendant qu'une story est en vol, on n'édite **que** le worktree. Le
working tree principal et le worktree divergeraient, et les agents lisent le worktree.

---

## 7. Le tronçon autonome (`run-ticket`)

Dans la session, en une phrase :

```
lance run-ticket sur TASKFLOW-1-1
```

Cela démarre le Workflow `run-ticket.js`, qui enchaîne des agents à contextes isolés :

```
Prepare  →  Review  →  Deploy (dev)  →  Recette
                           ↑               │ KO (2 fois max)
                           └── fixer ──────┘
```

- **Prepare** monte la bulle de l'agent (`sdlc workspace`) : worktrees, `settings.json` scopé, skills projet ;
- **Review** compare le diff aux **invariants** du spec-tech et écrit `review.md` ;
- **Deploy** charge `deploy-docker`, construit et démarre **le seul service concerné** ;
- **Recette** rejoue les critères d'acceptation contre l'environnement déployé et écrit `acceptance.md`
  avec des **assertions chiffrées**.

Le workflow s'arrête sur la gate humaine. **Le vert d'un agent n'est pas une conclusion** : c'est ta
recette manuelle qui fait foi. Rejoue toi-même deux ou trois cas :

```bash
curl -s -X POST localhost:8000/todos -H 'Content-Type: application/json' \
     -d '{"title":"rapport","due_date":"2026-12-10"}'
# {"id":1,"title":"rapport","done":false,"due_date":"2026-12-10"}
curl -s localhost:8000/todos        # l'ordre doit suivre l'échéance, sans échéance en dernier
```

Puis, dans la session : `accepté` → la story passe à `accepted`.

> **Variante sans workflow** : `/run-story TASKFLOW-1-1` déroule la même chaîne depuis l'état courant et
> s'arrête aux gates. C'est ce que veut dire « vas-y en mode auto ».

---

## 8. Déployer en local et promouvoir

Le déploiement est fait par l'agent, mais tu dois savoir ce qu'il fait, parce que c'est ce que tu
reproduiras à la main en cas de pépin :

```bash
cd ~/dev/atelier/_wt/taskflow/<branche>
BACKEND_PORT=8201 FRONTEND_PORT=8281 VITE_API_URL=http://localhost:8201 \
  docker compose -p taskflow-story -f docker-compose.yml up -d --build
curl -s localhost:8201/health        # {"status":"ok"}
curl -s -o /dev/null -w '%{http_code}\n' localhost:8281/   # 200
```

Le `-p` (nom de projet compose) et les ports dédiés **isolent la story** : deux stories en vol ne se
marchent pas dessus, et la pile de référence sur `:8000` n'est pas touchée.

Quand toutes les stories de l'épic sont `accepted` :

```
/promote TASKFLOW-1
```

→ verdict signé → `/doc-feature` dans chaque dépôt touché → merge des trunks sur `main` → redéploiement
depuis `main` → non-régression complète → stories `done`.

Nettoyage :

```bash
sdlc --project TASKFLOW worktree-clean TASKFLOW-1-1   # remove SI la branche est mergée sur refBranch
docker compose -p taskflow-story down -v
```

---

## 9. Aide-mémoire

### Les commandes de session

| Commande | Ce qu'elle fait |
|---|---|
| `/harry [profil]` | charge la persona (`PO`, `BA`, `techlead`, `dev`) |
| `/scope <idée>` | cadrage → `prd.md` + `decisions.md` + l'épic |
| `/refine <EPIC>` | découpage → `refine.md` + les stories |
| `/full-spec <besoin>` | **raccourci solo** : PRD + refine + specs en une passe |
| `/spec-func <STORY>` · `/spec-tech <STORY>` | les deux specs |
| `/validate-spec-func` · `/validate-spec-tech` · `/validate-feature` | les trois gates |
| `/process-review <cible>` | traite la revue d'une gate, constat par constat |
| `/implement <STORY>` | code dans le worktree isolé |
| `/run-story <STORY>` | déroule tout depuis l'état courant, s'arrête aux gates |
| `/promote <EPIC>` | fin d'épic : doc → `main` → redéploiement → non-régression |
| `/sdlc <args>` | lance la CLI depuis la session et rend la sortie lisible |
| `/ticket` · `/investigate` · `/post-mortem` · `/new-project` | ticket isolé, enquête, clôture, nouveau projet |

### La CLI `sdlc` (lit et écrit l'**état**, ne fait pas le travail)

```bash
sdlc projects                                   # les projets enregistrés
sdlc register OLD /chemin/vers/<projet>-sdlc-local   # enregistrer une data existante
sdlc --project P list [--status spec_func]      # le backlog
sdlc --project P get <STORY>                    # réhydrate un ticket
sdlc --project P status <EPIC|STORY>            # état + artefacts + recaps d'agents
sdlc --project P next <EPIC>                    # prochain actionnable (DAG)
sdlc --project P config [--raw]                 # le manifest résolu
sdlc --project P deploy-target <repo> --env dev # la cible concrète du deployer
sdlc --project P worktree <STORY>               # créer/assurer le worktree
sdlc --project P workspace <STORY> --branch b   # la bulle scopée d'un agent
sdlc --project P reject <STORY> --to spec_tech --note "…"
sdlc --project P journal <STORY> --note "…"     # consigner un événement de run
sdlc --project P migrate                        # migrer la data après une montée de version
sdlc <commande> -h                              # le détail d'une commande
```

`--project` est **optionnel** quand tu es dans un dépôt du projet (déduit du CWD via `reposRoot`). La
frappe est tolérante : `sdlc TASKFLOW-1` suffit pour `status`.

### La state-machine

```
draft → spec_func → spec_func_validated → spec_tech → spec_validated → feature_validated
      → implemented → reviewed → deployed → recette_ok → accepted → done
```

Un saut interdit est **refusé** : le statut n'est pas un champ libre. C'est la démonstration à faire en
atelier, elle prend dix secondes :

```bash
sdlc --project TASKFLOW create-epic TASKFLOW-TOUR "Découverte"
sdlc --project TASKFLOW create-ticket TASKFLOW-TOUR TASKFLOW-TOUR-1 "socle"
sdlc --project TASKFLOW set-status TASKFLOW-TOUR-1 spec_func   # OK
sdlc --project TASKFLOW set-status TASKFLOW-TOUR-1 done        # REFUSÉ
rm -rf ~/dev/atelier/taskflow-sdlc-local/TASKFLOW-TOUR
```

---

## 10. Écarts mesurés le 8 décembre 2026 — à connaître avant l'atelier

Rejeu complet sur `main` (`0.10.0-dev+c982464`), projet jouet, 26 échanges.

| # | Ce qui se passe | Impact | Contournement en atelier |
|---|---|---|---|
| **1** | **Douze fichiers du moteur** (6 commandes, 5 agents, la persona) disaient de lancer `python3 -m sdlc.cli …`. Cette invocation échoue depuis n'importe quel dépôt de code (`No module named 'sdlc'`) : elle suppose un `cwd` dans `harry-sdlc-local/tooling`. | **Bloquant.** Au premier rejeu, la session a conclu « l'outil d'état n'est pas installable ici » et a écrit tous les `.md` **sans jamais créer les tickets** : `sdlc list` restait vide, donc aucune gate, aucun `run-ticket`. | **Corrigé par la PR #74** (`fix/sdlc-cli-invocation`, CI verte). Si elle n'est pas encore mergée au moment de l'atelier, installe le moteur depuis cette branche. Contrôle : `grep -rn "python3 -m sdlc.cli" claude/` ne doit rien rendre. |
| **2** | `deploy-target … --env dev` renvoie `"label": "prod"` et `autoDeploy: false`. | L'agent `deployer` s'arrête et demande une autorisation explicite en disant qu'il vise une cible « étiquetée prod ». | Inoffensif : tu autorises. À corriger côté moteur. |
| **3** | `status.json` garde `"branch": null` alors que le worktree et la branche existent (`feat/…`). L'artefact `review.md` n'est pas enregistré dans `artifacts`. | Cosmétique, mais `sdlc get` ne dit pas où est le code. | Rien. |
| **4** | Le découpage nomme les stories `US-1`, `US-2` — sans préfixe projet. La CLI accepte. | Ambigu dès qu'il y a deux épics. | Demande explicitement des identifiants préfixés au `/refine`. |
| **5** | `install.sh` repointe la commande `sdlc` **du PATH** même quand on lui donne un `CLAUDE_HOME` isolé. | Une seconde installation « de test » casse la première. | Une seule installation par poste. Contrôle : `readlink $(which sdlc)`. |
| **6** | Le tag publié `v0.10.0` ne contient pas le *niveau de process* (mergé sur `main` le 8 décembre au soir sous le nom de « taille de feature », renommé ensuite). | Les stagiaires installés sur le tag n'auront pas le process allégé. | Publier `v0.10.1`, ou installer en `--dev` depuis un clone de `main` (§ 2.2). |
| **7** | Aucune mention de Windows, WSL ou Git Bash dans le dépôt. | Non testé. | § 1.2, à valider sur **un** poste avant la séance. |

### Ce qui a fonctionné, mesuré

- installation sur tag, bascule de version, retour arrière, refus d'une branche, nettoyage des liens orphelins ;
- `init-project` + manifest + `config` + `deploy-target` ;
- `/scope`, `/refine`, `/spec-func`, `/spec-tech` et **les trois gates** avec verdicts signés ;
- `/implement` dans un worktree isolé : 3 fichiers de code + 100 lignes de tests ;
- `run-ticket` : revue → déploiement docker → recette, avec `review.md`, `deploy.md`, `acceptance.md`,
  `nonreg.md`, `demo.md` produits ;
- le déploiement local **isolé par story** (projet compose dédié, ports dédiés) sans toucher aux autres
  piles de la machine ;
- l'API déployée répond : `POST /todos {"title":"…","due_date":"2026-12-10"}` → `201` avec `due_date`, et
  la liste est triée ;
- les deux stories arrivent à `accepted`, l'épic est promu sur `main`.

### Ordre de grandeur

| | |
|---|---|
| Échanges humain ↔ Harry | 26 |
| Temps de travail machine | 32 min (hors réflexion humaine) |
| Durée réelle de bout en bout | ~1 h 10 |
| Étapes les plus longues | déploiement de la pile complète (8,5 min), recette (2,7 min), gate technique (1,9 min) |

---

## 11. Pour la séance : le déroulé minimal

Si le temps manque, ce découpage tient en 1 h et montre l'essentiel :

1. **(10 min)** installer, `readlink` sur `~/.claude/commands/scope.md` → « le harness est versionné, pas copié » ;
2. **(5 min)** `init-project` + manifest → « un moteur, N projets » ;
3. **(10 min)** `/scope` puis ouvrir `prd.md` et `decisions.md` → « la vérité vit dans la data » ;
4. **(5 min)** la démonstration de la state-machine du § 9 → « le statut n'est pas un champ libre » ;
5. **(15 min)** `/refine` + `/spec-func` + `/validate-spec-func` → montrer la revue, `/process-review`,
   le verdict signé → « l'agent recommande, l'humain signe » ;
6. **(15 min)** `/implement` + `lance run-ticket sur <STORY>` → le worktree, les agents, `acceptance.md` ;
7. **(5 min)** `curl` à la main contre le docker déployé → « le vert d'un agent n'est pas une conclusion ».
