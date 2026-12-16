# Idées de harnais — cadrées, non implémentées

> Ce fichier porte des idées **décidées utiles mais explicitement non codées**, avec ce qui les motive et ce
> qui reste à trancher. Une idée sans sa motivation mesurée redevient une opinion quelques semaines plus tard.
> Convention : une idée reste ici tant qu'elle n'est pas devenue une story ; elle part alors avec un pointeur.

---

## IDEA-1 — L'amélioration continue du harnais ne doit pas dépendre de la chance

**Origine** : l'humain, 2026-10-24 — *« je voudrais un mécanisme pour que chaque session qui a de la valeur
ajoutée dans le brain, le CLAUDE.md du projet, le prompt de l'agent ou le skill le fasse, et qu'on puisse
traiter ces propositions »*. Explicitement : **on ne code pas maintenant.**

### Le problème, mesuré le jour même

Cette session a produit **six** améliorations de harnais :

| cible | ce qui a été ajouté |
|---|---|
| skill `recette` | deux oracles exhaustifs (liste paginée ; double écriture) |
| agent `reviewer` | trois points de contrôle (compensation, donnée jetée derrière un log, compteur et contenu de sources différentes) |
| skill `loop-engineering` | deux invariants (`deployed` sans recette = dette invisible ; le board peut mentir) |
| CLI `sdlc` | `set-status --force-reason` |
| CLI `tracker` | `tracker create` |
| les 8 agents + CLI | le standard de contexte des items `pm` |

**Aucune n'a été déclenchée par un mécanisme.** Toutes sont nées de ce que quelqu'un y pense sur le moment.
Le défaut n'est donc pas l'absence de capitalisation — elle a eu lieu — c'est qu'elle **dépend de la chance**.
Une session pressée, ou dont la dernière heure part en incident, n'en produira aucune, et rien ne le signalera.

Symétriquement : il existe déjà `pm add --kind brain` et `pm to-brain`, donc le **constat** a un canal. Ce qui
manque est le canal de la **proposition de modification du harnais lui-même** — un diff proposé, pas une note.

### Ce qui reste à trancher — et ce sont ces questions qui font l'idée, pas le code

1. **Déclencheur** : à la clôture (`/post-mortem`), ou en continu comme `pm add` ? Le continu capte l'instant
   où on comprend ; la clôture oblige à relire la session. Probablement les deux, avec un **rappel** à la
   clôture listant ce qui a été proposé en route.
2. **Granularité** : une note (« le skill X devrait dire Y ») ou un **diff applicable** ? Un diff coûte plus
   cher à produire et se périme, mais une note se re-discute entièrement. Piste : la note est obligatoire,
   le diff optionnel.
3. **Où ça atterrit** : le harnais est un **repo distinct** du dépôt data. Une proposition issue d'une session
   projet doit traverser cette frontière. Un fichier dans le dépôt data, relevé périodiquement ? Une PR
   directement sur le harnais ? Attention — le harnais actif est un **worktree**
   (`~/.local/share/harry-sdlc/current`), éditer ailleurs est inerte.
4. **Qui tranche** : `harry-archi` dans son périmètre, l'humain au-delà ? Une modification de skill change le
   comportement de **toutes** les sessions futures : c'est plus engageant qu'une story.
5. **Le garde-fou qui manque le plus** : comment éviter qu'une amélioration proposée depuis **un seul
   incident** devienne une règle générale. C'est exactement l'erreur commise dix fois ce jour-là —
   généraliser depuis une mesure étroite. Une proposition devrait porter **combien de fois** le cas a été
   rencontré, et une règle tirée d'une occurrence unique devrait être marquée comme telle.

### Ce que ça ne doit pas devenir

Un canal qui produit des règles plus vite qu'on ne les relit. Les skills sont déjà longs ; une règle de plus
y est **gratuite à écrire et coûteuse à lire**. Donc le mécanisme doit aussi pouvoir **retirer** : une
proposition de suppression vaut une proposition d'ajout.

---

## IDEA-2 — Un récap d'avancement disponible à tout moment, pas seulement à la fin

**Origine** : l'humain, 2026-10-24 — *« je viens souvent sur les sessions longues te demander où en es-tu et je te
pose des questions sur tes avancements ; j'ai besoin d'avoir un récap à tout moment sur l'avancement d'une
session longue et les points de blocage »*. Explicitement : **on ne code pas maintenant.**

### Le problème, mesuré le jour même

Dans cette seule session, il a posé la question sous cinq formes : *« tu en es où ? »*, *« c'est quoi ton
programme de la nuit ? »*, *« tu étais bloqué depuis tout à l'heure ? »*, *« on a livré toutes les stories
fonctionnelles ? »*, *« la 9 c'est quoi déjà ? »*.

Et deux fois, ma réponse a été **fausse**, pas imprécise :

- *« tu étais bloqué ? »* — **oui**, 47 minutes, parce que j'avais lancé une enquête en **avant-plan**. Rien
  ne le signalait, ni à lui ni à moi.
- *« on a livré toutes les stories ? »* — j'ai répondu depuis le board, qui affichait `implemented` sur du code
  **déjà en production**. J'ai relayé un retard **fictif** comme un fait.

Donc le besoin n'est pas cosmétique : **l'état d'une session longue n'est pas interrogeable de façon fiable**,
y compris par moi.

### Ce qui existe déjà et ne suffit pas

`sdlc status <EPIC>` donne l'état des **stories**, pas celui de la **session** : ni les agents en vol, ni ce
qui attend une gate humaine, ni ce qui est bloqué et par quoi. Et il peut mentir, puisque rien ne le notifie
quand un fait survient (c'est l'invariant ajouté à `loop-engineering` le même jour).

### Ce qui devrait y figurer — par ordre de ce qui a réellement manqué

1. **Ce qui tourne**, et depuis quand. Un agent lancé il y a 47 min doit être visible **en tant que tel**.
2. **Ce qui est bloqué, et par quoi** — distinguer trois choses que je confonds dans mes réponses : une
   **gate humaine** (attendu, sain), une **attente technique** (un build, un CD), et un **vrai blocage**
   (quelque chose a échoué et rien n'avance).
3. **Ce qui attend une décision de lui**, nommément. C'était dispersé dans des paragraphes toute la journée.
4. **Ce qui a été livré et prouvé**, avec le chiffre — pas « déployé » mais « déployé et recetté, 18/18 ».
5. **Ce que j'ai dit de faux et corrigé.** Dix fois ce jour-là. Sans trace, il ne peut pas savoir lesquelles
   de mes affirmations antérieures tiennent encore.

### Ce qui reste à trancher

1. **Dérivé ou tenu à jour ?** Un fichier que j'écris se périme comme tout document (vécu trois fois le même
   jour). Dérivé de l'état réel — agents en vol, statuts SDLC, derniers builds — il est juste mais plus
   coûteux. Un hybride : dérivé pour les faits, tenu pour les intentions.
2. **Qui le lit ?** S'il est pour lui, il doit tenir en dix lignes. S'il sert aussi à **me** réhydrater après
   compaction, il doit être exhaustif. Ce ne sont pas le même document.
3. **Et le piège central** : un récap que j'écris moi-même hérite de mes erreurs. Les deux réponses fausses
   ci-dessus auraient été **écrites telles quelles** dans un récap tenu à la main. Donc la partie qui compte
   — « suis-je bloqué ? » — doit être **mesurée**, pas déclarée.

### Extension du 2026-10-25 — ce n'est pas un récap de session, c'est un FIL ROUGE universel

**Origine**, l'humain, le lendemain : *« idéalement sur chaque session il faut qu'on ait une sorte de fil qui
permet de suivre et de savoir à quel moment on en est. Et ça on l'intégrera dans le harnais, y compris pour
des agents de coding long terme ou n'importe quel agent. N'importe quelle session ou n'importe quel agent, il
faut qu'il ait une sorte de fil rouge qu'on peut voir pour voir là où on est. »*

Deux changements par rapport à ce qui précède :

1. **La portée** : plus seulement « les sessions longues de livraison », mais **toute session et tout agent**
   — y compris une session de **cadrage** (celle du 2026-10-25 n'a produit presque aucun code et a créé
   **trois** chantiers), et y compris un agent de coding au long cours, aujourd'hui observable seulement par
   son artefact final.
2. **Le but** n'est pas de répondre à « tu en es où ? » mais de **rendre la question inutile**.

### Le prototype, validé par l'usage le 2026-10-25 — et c'est la spec la moins chère

La session a tenu un journal (`<projet>-sdlc-local/CR-<date>.md`) que l'humain **lisait en parallèle** de la
conversation. Ce qui a **effectivement** servi, dans cet ordre :

| section | contenu | pourquoi elle a servi |
|---|---|---|
| **§0 « Où on en est »** | ce que je fais **maintenant** + la liste numérotée de ce qui attend **sa** décision | la seule section qu'il relisait ; l'historique ne l'intéresse qu'après |
| **« tout ce qui reste à lancer »** | une ligne par chantier avec la colonne **« le scope vit où »** : ✅ un document · ⚠️ seulement un item `pm` · 🚫 bloqué par une décision non technique | elle a rendu visible que **2 chantiers sur 12** avaient un scope écrit |
| **les items en clair** | un fichier `.md` **par item** cité, généré depuis le journal des items, l'id devenant un lien | un id nu l'obligeait à ouvrir du JSON ; il l'a signalé **deux fois** |
| **« mes erreurs du jour »** | ce que j'ai affirmé puis corrigé, avec la mesure qui a tranché | sans ça il ne peut pas savoir lesquelles de mes affirmations antérieures tiennent encore |

### Les cinq défauts que le mécanisme doit empêcher — tous mesurés le même jour

1. **Une décision annoncée et jamais écrite.** `D-24` a été tranchée, annoncée, puis sautée : le registre
   passait de `D-23` à `D-25`. Rattrapée **par hasard**. ⇒ une décision s'inscrit **au moment où elle est
   rendue**, et une numérotation à trou doit **crier**.
2. **Deux numérotations qui collident.** « La 9 » désignait la story `PROJ-PERF-9` dans la conversation et
   le *sujet 9* dans le document. ⇒ un identifiant n'est jamais un nombre nu.
3. **Des ids sans glose.** `PM-968`, `D-51`, `SEC-06` cités bruts sont illisibles hors session. ⇒ tout code
   porte sa glose, et dans un document un **lien de fichier**.
4. **Un générateur qui casse ses propres liens.** Le script d'annexe a relinké les ids **à l'intérieur des
   URL** déjà posées : **29** liens morts. ⇒ tout générateur de fil rouge doit être **idempotent**, et le
   prouver en tournant deux fois.
5. **Confondre « scopé » et « décidé ».** Dix chantiers « décidés » n'avaient aucun document. ⇒ l'état d'un
   chantier porte **où vit son scope**, pas seulement son avancement.

### Ce qui reste à trancher, spécifique à la généralisation

1. **Où vit le fil d'un AGENT ?** Une session a un dépôt data ; un sous-agent n'en a pas, et son seul canal
   de retour est son rapport final — que l'appelant lit **à la fin**. Piste : un fichier par agent sous le
   répertoire de session, agrégé par l'orchestrateur.
2. **Comment agréger N fils** sans produire un mur ? Dix agents en vol donnent dix fils. La vue utile est
   probablement « un agent = une ligne : son étape courante et son âge », le détail à la demande.
3. **Survie à la compaction.** Le fil est précisément ce qui doit survivre au résumé du contexte : il vit
   **sur le disque**, jamais dans la conversation — ce que le prototype fait déjà.
4. **Qui écrit ?** Écrit par l'agent, le fil hérite de ses erreurs. Écrit par le harnais, il ignore ce que
   l'agent *croit* faire. Piste : le harnais écrit les **faits** (agent lancé, build fini, âge), l'agent écrit
   l'**intention** et les **décisions en attente** — distingués visuellement, parce que leur fiabilité diffère.
5. **Le coût d'écriture.** Tenir ce fil a coûté une dizaine d'écritures sur la session : acceptable à la main,
   mais une règle « mets à jour le fil » sans outillage sera **la première abandonnée** sous pression. ⇒ la
   version outillée doit rendre la mise à jour quasi gratuite — une commande, pas une rédaction.

### Ce que ça ne doit pas devenir

Un rapport d'activité. Le fil répond à **une** question — « où on en est, et qu'est-ce qui m'attend » — et
tout ce qui n'y répond pas appartient au journal, pas au fil.

### Comment NE PAS avoir à s'en souvenir — le mécanisme, 2026-10-25

> « il faut que tu te souviennes qu'à chaque étape importante il faut que tu mettes à jour ce truc. Il faut
> trouver une solution. » — l'humain

Le problème n'est pas la discipline, c'est qu'**une règle dont l'application repose sur le souvenir est la
première abandonnée sous pression**. Trois mécanismes, par robustesse croissante :

#### M1 — un hook (disponible aujourd'hui, ne demande aucun développement)

Un hook `Stop` ou `PostToolUse` qui **injecte un rappel** quand une étape décisive est passée sans que le fil
ait bougé. Détection possible sans heuristique floue : le fil n'a pas été réécrit alors qu'il y a eu, depuis,
un `git commit` dans un repo de code, un `set-status`, un `pm add`, ou la complétion d'un agent.

- **pour** : opérationnel immédiatement, l'infrastructure de hooks existe déjà dans ce poste.
- **contre** : un rappel reste contournable — il **informe**, il ne **contraint** pas.
- ⚠ **le hook appartient à l'humain** : ne jamais le modifier sans son accord explicite (déjà repris là-dessus le
  2026-10-24).

#### M2 — rendre la mise à jour quasi gratuite

`sdlc thread add "<une ligne>"` qui **append** au fil courant, au lieu d'exiger une réécriture du document.
Tenir le fil a coûté une dizaine de réécritures sur la session du 2026-10-25 : acceptable à la main, mais
c'est précisément ce coût qui fait abandonner.

- **pour** : supprime la **raison** de ne pas le faire, plutôt que d'ajouter une obligation.
- **contre** : ne garantit toujours rien.

#### M3 — le coupler à la state-machine *(recommandé)*

**On ne peut pas faire avancer la SDLC sans que le fil bouge** : `set-status`, `journal`, `pm add` et
`post-mortem status` écrivent **aussi** une ligne dans le fil de la session en cours. Pas un rappel — un
**effet de bord obligatoire**.

- **pour** : supprime entièrement le besoin de s'en souvenir. C'est le même principe que l'index unique
  `(account_id, is_current)` mesuré le même jour : **la garantie vient du mécanisme, pas de la vigilance
  du code**. Et le fil devient dérivé des faits, donc il ne peut pas mentir sur ce qui a eu lieu.
- **contre** : ne capte que ce qui **passe par la CLI**. Une mesure, une décision de l'humain, une correction de ma
  part n'y passent pas — donc M3 couvre les **faits** et laisse les **intentions** à M1/M2. C'est exactement
  la séparation déjà notée plus haut : le harnais écrit les faits, l'agent écrit l'intention.

#### Le découpage que je retiens

**M3 pour les faits + M2 pour les intentions + M1 comme filet.** Les trois sont additifs, et aucun ne suffit
seul : M3 ne sait pas ce que je crois faire, M2 ne contraint rien, M1 informe sans obliger.

**Palier 1, livrable seul et utile seul** : M2 (`sdlc thread add`) **plus** l'écriture automatique du fil par
`set-status` (le sous-ensemble de M3 qui couvre le changement d'état, qui est l'étape décisive la plus
fréquente).

### Extension du 2026-11-11 — preuves fraîches d'un run autonome, et l'étage qui manque

**Origine** : la note [`problematique-journaux-reprise.md`](problematique-journaux-reprise.md), écrite après une
nuit de run autonome sur un épic de 12 stories. Elle proposait un **épic de harnais distinct** (« journaux,
traçabilité transverse et reprise ») : c'est un **doublon d'IDEA-2**, et elle est reversée ici. Ce qu'elle
apporte de neuf, ce sont des **mesures** — et un étage que ce qui précède n'avait pas nommé.

#### Ce qui est mesuré (moteur `main` 6151587)

1. **Le fil est déjà lu par la machine, et le format libre le casse.** `_last_decision` prend la **première**
   entrée du journal de story (*newest-first*) et la tronque à `_RECAP_MAX = 500` caractères —
   `tooling/sdlc/status_report.py:56-65`, constante ligne 23. Une entrée écrite par un agent faisant
   couramment 2 000 caractères de prose, le champ `lastDecision` de `sdlc status` est un paragraphe **coupé
   en plein mot**. La reprise automatique lit donc **déjà** un fil, et elle lit du texte inexploitable.
2. **L'étage du milieu n'a aucun domicile.** `sdlc journal` exige un **identifiant de story** en argument
   obligatoire (`tooling/sdlc/cli.py:206-211`) : il n'existe ni journal d'épic, ni journal de la session qui
   orchestre les stories. C'est précisément l'étage du fil décrit plus haut — côté CLI, il n'existe pas.
3. **Le format libre prolifère à l'étage épic.** Hors artefacts connus, le dépôt data porte **de 4 à 14
   `.md` libres par épic**, sans cycle de vie, sans index, et qu'**aucun outil ne lit** ; sur l'épic mesuré,
   6 fichiers dont un de **56 Ko**. C'est le symptôme d'un étage manquant : sous pression, le raisonnement
   tombe dans un fichier inventé.
4. **Le seul lieu qui contient la chronologie complète est inexploitable** : le transcript de la session
   mesurée pèse **68 Mo**. Aucune reprise ne peut le charger, aucun humain ne peut le lire. ⇒ le **plafond de
   budget** du fil n'est pas un confort, c'est la condition pour qu'il serve à reprendre.
5. **Le retard fictif, deuxième occurrence.** Deux stories tournaient **en production** en affichant encore un
   statut amont, et ce retard **inexistant** a été rapporté à l'humain comme un fait. Même cause que les deux
   réponses fausses du 2026-10-24 : un état **écrit** se périme. ⇒ renforce « dérivé, pas tenu » pour tout ce
   qui est un **état**.

#### Ce que ces mesures corrigent dans ce qui précède

- La note affirmait qu'il n'existe **qu'un** vocabulaire fermé dans le harnais (les `kinds` du post-mortem,
  `tooling/sdlc/post_mortem.py:19`). **Faux** : `claude/agents/thread-keeper.md` en définit un second — les
  natures de fait `decision · measure · delivery · error-corrected · awaiting-human · scoped · in-flight`.
  Mais il est tenu **par consigne d'agent**, pas par l'outil — ce qui ne retire rien à l'argument : ce qui
  tient, c'est ce que l'outil **refuse**.
- L'adresse de l'étage session existe déjà **sur le papier** (`sessions/CURRENT.md`, thread-keeper). Ce qui
  manque est la **commande qui y écrit** (M2) et l'**étage épic**, qui n'est nommé nulle part.

#### Les deux consommateurs n'écrivent pas pareil — distinction à garder au cadrage

| | Ce qu'il produit | Ce qu'il lui faut |
|---|---|---|
| **Atelier** (session vivante avec un humain, par feature) | du **raisonnement** : volumineux, chronologique, exploratoire | un endroit **prévu** où le déposer, sinon il invente des fichiers ; et de quoi se réhydrater à l'ouverture |
| **Run auto** (chaîne d'agents sans humain) | des **événements** : datés, typés, déjà émis par le CLI | un format que la machine relit ; et l'**obligation d'émettre** avant de rendre la main |

Un atelier qui se ferme sans rien émettre **perd son raisonnement**. C'est le cas par défaut aujourd'hui.

#### Ce que ça ajoute à « ce qui reste à trancher »

6. **Combien d'étages ont un domicile** : story (existe), **épic (manque)**, session (adressée, non outillée),
   projet (le Brain existe — faut-il y router, sachant que la frontière harnais/Brain est encore ouverte,
   note 10 du Brain plateforme) ?
7. **Le degré de contrainte sur une entrée** : vocabulaire fermé de natures, première ligne **autoportante**
   obligatoire (c'est elle que `lastDecision` doit pouvoir montrer en entier), longueur plafonnée — et le CLI
   **refuse-t-il** ou avertit-il ? Tenu **où** : hook du dépôt data qui rejette un fichier hors ensemble
   fermé, validation à l'écriture dans le CLI, les deux ?
8. **Quels documents sont dérivés plutôt qu'écrits.** Un état, une carte de validité de recettes, un tableau
   d'avancement sont des **vues** : écrits à la main ils mentent (mesure n° 5). Lesquels le CLI génère-t-il ?
9. **La forme de la reprise** : une commande unique, **bornée en budget**, qui rend état dérivé + N derniers
   enregistrements + dettes ouvertes + verdicts signés + prochain actionnable du DAG. Sans plafond, on
   retombe sur les 68 Mo.
10. **L'obligation d'émettre à la fermeture** d'un atelier ou d'un run : qui la vérifie, et que se passe-t-il
    si elle n'est pas tenue ?
11. **La migration de l'existant** en format libre, et sous quelle politique d'archivage (la règle
    d'historisation `_toDelete/` s'applique déjà ; reste à dire ce qui est repris et ce qui est gelé).

#### Critères de succès proposés pour le cadrage

- Une session qui n'était pas là reprend un épic **sans lire aucun transcript**, depuis **une** commande, et
  le prouve : elle reconstitue l'état, les décisions et le prochain actionnable.
- Le champ de reprise exposé par `sdlc status` est **lisible en entier**, jamais tronqué en plein mot.
- Un fichier libre créé à l'étage épic est **rejeté**, et le rejet **nomme l'étage correct**.
- Aucun document d'**état** n'est écrit à la main dans le dépôt data.
- Un défaut transverse découvert pendant un run se consigne **sans qu'un humain ait à le rappeler** — le
  rappel à la main a eu lieu le 2026-11-11, faute d'étage où le défaut puisse tomber.

#### Hors-scope suggéré

La refonte du format des specs et des revues ; le contenu du Brain ; la gestion de la dette (`pm` existe et
fonctionne) ; l'archivage lui-même (règle d'historisation déjà en vigueur).

### Le modèle retenu, 2026-11-22 — « story ou agent ? » est une fausse question

**Origine** : l'humain, 2026-11-22 — *« mon problème c'est vraiment le suivi des sessions. Souvent je viens sur les
sessions, je leur demande on en est où, c'est quoi les prochaines actions. […] Et sur le même sujet, sur un
agent autonome, l'agent d'implem ou un agent de recette. Est-ce qu'on se positionne au niveau story ou au
niveau d'un agent ? »*

La question n'a pas de réponse parce qu'elle mélange **deux axes** dont la durée de vie et le mode de
production diffèrent :

| | Axe 1 — le **dossier du travail** | Axe 2 — la **vie de l'exécution** |
|---|---|---|
| Objet | une story, un épic | une session, un agent en vol |
| Nature | **durable**, versionné (dépôt data) | **volatile**, jeté à la fin |
| Qui écrit | celui qui fait avancer — session **ou** agent, via `--by` | le harnais, **mesuré** |
| Pourquoi il ne mente pas | événements horodatés, en append | périme tout seul : sans *beat* depuis 15 min ⇒ « sans signe de vie » |
| Aujourd'hui | `sdlc journal <STORY>` ✅ · épic ❌ | `sdlc-view activity start/beat/stop` → `_live.json` ✅ (branche `feat/sdlc-view`, `local/sdlc_view/activity.py:34` pour le seuil) |

« Où on en est ? » est la **jointure bornée des deux**, pas un étage de plus : c'est une **vue**.

#### Les quatre domiciles

| Étage | Ce qui y tombe | Exemple d'entrée |
|---|---|---|
| **Story** (existe) | ce qui fait avancer *cette* story | « recette KO : 3 cas sur 18, bundle repro `…/repro-02` » |
| **Épic** (❌ manque) | ce qui traverse les stories : ordre des mesures, fausses pistes, arbitrages, **défaut transverse**, gate déléguée | « défaut transverse : le hook de secrets rejette aussi les renommages — touche -4, -7, -9 » |
| **Session / agent** (existe, hors git) | ce qui **tourne**, et depuis quand | `{what: "recette live MR-45", agent: "recetteur", story: "-7", stale: false}` |
| **Projet** (le Brain) | ce qui survit à l'épic | promotion explicite, jamais automatique |

#### La règle : un agent ne possède aucun journal

Il est une **ligne de l'axe 2** pendant qu'il tourne, et il écrit dans le journal **de la story** quand il a
fini (`sdlc journal <STORY> --entry "…" --by recetteur`). Trois raisons, toutes mesurées :

1. son rapport final n'est lu **qu'à la fin** — c'est précisément pour ça que l'axe 2 existe ;
2. dix agents en vol donneraient dix journaux que **rien** ne lirait (c'est déjà le défaut mesuré des `.md`
   libres au niveau épic) ;
3. il produit **déjà** un artefact durable avec son `## Recap` (`acceptance.md`, `implement.md`), que
   `sdlc status` sait lire (`tooling/sdlc/status_report.py:35-51`).

Corollaire : un agent qui meurt n'a personne pour nettoyer sa ligne — et c'est **voulu**. Un suivi qui dépend
du bon vouloir d'un agent mort ne suit rien.

#### Ce qui manque donc, exactement — et rien de plus

1. **`sdlc journal` à l'étage épic** (l'argument story est aujourd'hui obligatoire). C'est le trou qui fait
   inventer des fichiers, et qui a obligé un humain à demander « tu l'inscris où ? » le 2026-11-11.
2. **La vue, bornée** : état dérivé + ce qui tourne + ce qui attend une décision **nommément** + ce qui est
   bloqué et par quoi + prochain actionnable du DAG + N derniers événements par étage. Sans plafond, on
   retombe sur les 68 Mo.
3. **`activity` câblé dans le lancement des agents**, pas dans leur prompt — sinon c'est une consigne, donc
   ça dérive (c'est le constat qui fonde tout IDEA-2).

#### L'arbitrage en attente de l'humain

Les **natures d'enregistrement** : `thread-keeper` en définit sept (`decision · measure · delivery ·
error-corrected · awaiting-human · scoped · in-flight`), le post-mortem cinq (`debt · learning · incident ·
security · brain`). **Une seule liste fermée, ou deux ?** Proposition : **une** liste unique, portée par le
CLI qui **refuse** le reste — c'est la seule forme qui tient dans le temps. Tant que ce n'est pas tranché, le
périmètre du `/scope` reste ouvert sur ce point.
