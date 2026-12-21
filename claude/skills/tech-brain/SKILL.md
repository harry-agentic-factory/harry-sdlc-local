---
name: tech-brain
description: Construire puis tenir à jour le Brain d'un projet logiciel (dépôt git de notes, gabarit v2) à partir du code, de la documentation et du backlog, avec des questions de référence pour trouver les trous, une évaluation du fond et une proposition de note en fin de session. Les commandes `sdlc brain init|score|lint|judge|grade` font le déterministe ; ce skill guide la lecture, l'écriture et le jugement. À utiliser pour démarrer un Brain (`/brain:discovery`, `/brain:questions`, `/brain:init`), mesurer ses trous (`/brain:gaps`), évaluer son fond (`/brain:eval`), intégrer une source (`/brain:ingest`), le tenir à jour après une feature (`/brain:update`) proposer une note (`/brain:note`) ou l'interroger (`/brain:ask`).
---

# Brain d'un projet logiciel

Le Brain est un dépôt git de notes markdown que les agents et l'équipe lisent avant de coder. Il dit
**ce qui est vrai aujourd'hui** sur le produit, l'architecture, les dépôts et l'exploitation, et **d'où
on le sait**. Le code reste la vérité de détail ; le Brain donne la carte, les règles et les pourquoi.

## Partage des rôles
| Qui | Fait quoi |
|---|---|
| `sdlc brain init` | écrit le squelette du gabarit v2 (notes, sections, `_questions.md`, `_sources.md`, `00_inbox/`), dans la langue du projet (`--lang fr\|en`) |
| `sdlc brain score` | note le Brain d'un commit sans modèle (`deterministic-v1`) et liste les trous |
| `sdlc brain lint` | vérifie les catégories et les liens d'un commit |
| `sdlc brain judge`, `grade` | donnent la grille du juge, puis calculent pertinence, justesse et fidélité à partir de ses verdicts |
| Claude (ce skill) | lit les sources, écrit les notes, pose les questions, propose des notes, juge le fond (`/brain:eval`) |
| L'humain | relit, tranche les contradictions, merge |

## Règles d'écriture (toutes les notes)
1. **Résumé** de dix lignes au plus en tête : un agent ne reçoit que le début d'une note.
2. Une section par question du gabarit, titre = la question.
3. **Sources** : chaque affirmation cite `<dépôt>/<chemin>` (la forme que `sdlc brain score` et la plateforme vérifient ; le commit lu figure une fois par dépôt dans `## Sources`) ou un id de `_sources.md` (`[src: id]`).
4. **Questions ouvertes** à la fin : ce que seul un humain sait, avec qui peut répondre.
5. Zéro invention : un fait non trouvé devient une question ouverte, jamais une supposition.
6. Distiller, jamais copier : le document reste à sa place, le Brain en garde les faits.
7. Jamais de secret, d'identifiant, de chaîne de connexion ni de donnée personnelle.
8. Une contradiction n'écrase rien : les deux versions vont en `Questions ouvertes`, une personne tranche.

## Démarrer : trois étapes
1. **`/brain:discovery`, seul** : `sdlc brain init` pose le squelette ; Claude explore le code, les
   documents et les exports de tickets, remplit `_sources.md` et écrit un rapport de découverte (carte des
   dépôts, inventaire, zones d'ombre, pistes de questions). Aucune note n'est écrite.
2. **`/brain:questions`, avec l'équipe** : Claude propose 15 à 25 questions de référence tirées de la
   découverte ; l'équipe les valide, les reformule, les enrichit par lots, et donne ou valide les réponses
   attendues.
3. **`/brain:init`, seul** : Claude écrit la V0, en commençant par les notes qui répondent aux questions V0 ;
   chaque fait cite `<dépôt>/<chemin>` ou un id de `_sources.md`. Puis `sdlc brain score` et `lint`.

Ensuite `/brain:gaps` regroupe les trous par responsable ; les réponses entrent par `/brain:ingest`. Tout est
proposé sur des branches ; une personne relit et merge.

## Trois notes, trois questions
| Note | Question | Calcul |
|---|---|---|
| Forme (`sdlc brain score`) | Le Brain est-il rangé et complet ? | sans modèle : notes, sections, questions avec du contenu, fichiers cités existants |
| Pertinence (`/brain:eval` 1) | Chaque note répond-elle à ses questions avec des faits du projet ? | Claude juge, `grade` calcule (barème de la plateforme) |
| Justesse (`/brain:eval` 2) | Le Brain dit-il vrai sur les questions de référence ? | réponses comparées à la réponse attendue écrite par une personne |
| Fidélité (`/brain:eval` 3) | Les citations disent-elles ce que la note affirme ? | échantillon d'affirmations vérifiées dans le fichier cité |

Seule la justesse compare à une vérité validée par un humain : sans réponses attendues dans `_questions.md`,
on mesure la couverture, pas la vérité.

## Source ou note : deux entrées différentes
| Entrée | D'où vient la matière | Où elle va |
|---|---|---|
| `/brain:ingest` | une source extérieure citable : document, page wiki, ticket, compte rendu d'entretien | inscrite à `_sources.md`, ses faits dans les notes avec `[src: id]`, sur une branche relue |
| `/brain:note` | ce qu'une session de travail a appris (story, investigation, incident) | une proposition dans `00_inbox/`, qu'une personne intègre ou refuse |

## Procédure maintenir
- **Nouvelle source** (document, CR d'entretien, ticket) : `/brain:ingest`.
- **Fin de session utile** : `/brain:note` dépose une proposition dans `00_inbox/` (jamais dans une note).
- **Fin de feature** : `/brain:update` relit les notes touchées par le diff (dépôts, routes, données, config)
  et propose leur mise à jour sur une branche, avec le commit lu ; il traite aussi les propositions de `00_inbox/`.
- **Chaque mois** : `sdlc brain score`, `sdlc brain lint --strict`, `/brain:eval`, revue des questions
  ouvertes, vider `00_inbox/` (intégrer ou refuser, chaque proposition a une décision).

## Lire les documents sans dépenser de tokens
`sdlc brain convert <dossiers> --out <cache>` (script `scripts/convert_sources.py`) convertit une fois, sans modèle, les docx, pptx, xlsx, pdf,
csv et html en markdown (tableaux gardés ; PDF : texte hors tableaux puis tableaux ; scans signalés pour OCR), avec
un cache par empreinte et un `inventory.md` (titres, pages, tableaux, tokens estimés). Claude lit l'inventaire,
puis seulement les documents utiles. Préférer le fichier natif au PDF : le PDF perd les titres et souvent les
tableaux. Rien à installer à la main : au premier usage, le moteur crée son environnement privé
(`$HARRY_SDLC_HOME/tools`) et y installe les lecteurs de `scripts/requirements.txt` ; `sdlc brain convert --setup`
le fait d'avance, `--check` dit ce que le poste sait lire. Sans réseau, docx, pptx et xlsx passent par les
lecteurs intégrés ; les tableaux PDF demandent `pdfplumber`. LibreOffice reste à installer pour les anciens formats.

## Lire le Brain
- **Les agents** : le `CLAUDE.md` de chaque dépôt pointe vers le Brain ; l'agent lit le `README.md` (la carte),
  puis le résumé des notes utiles, puis suit les sources jusqu'au code.
- **Une personne** : `/brain:ask <question>` répond à partir du Brain seul, sourcé, et dit « pas dans le Brain »
  quand c'est le cas ; une réponse trouvée ailleurs devient une proposition (`/brain:note`), une question qui
  revient devient une question de référence (`/brain:questions`).

## Ce qui ne va pas dans le Brain
Le détail que le code dit mieux (signatures, valeurs de config), les comptes rendus bruts, les données
de production, les secrets.
