Propose, puis fait valider et enrichir, les **questions de référence** du Brain : $ARGUMENTS

Charge le skill `tech-brain`. Deuxième des trois étapes du démarrage, **après `/brain:discovery`** (Claude a
exploré le code, les documents et les tickets) et avant `/brain:init`. Relancer ensuite à chaque lot et après
chaque `/brain:eval` pour enrichir la liste. Les questions de référence sont celles que
l'équipe a besoin que le Brain sache : elles décident de ce qu'on documente en premier et servent de test.

## 1. Proposer, à partir de ce que tu as lu
Lis le rapport de découverte (`_reports/*_discovery.md`), `_sources.md`, `_questions.md` s'il existe et, plus
tard, les notes, leurs `Questions ouvertes` et le dernier `sdlc brain score`. Propose 15 à 25 questions candidates, rangées par catégorie (produit, architecture, repos,
config, CI/CD, recette, exploitation, observabilité), en partant de :
- ce que le code montre de critique : flux de bout en bout, intégrations, données partagées, dépendances
  entre dépôts, déploiement ;
- les zones d'ombre et les pistes de questions de la découverte ;
- les questions d'un nouveau développeur dans son premier mois, et celles d'une demande de changement typique ;
- les questions de départ de l'équipe, s'il y en a.

Pour chaque question : **pourquoi** (ce que tu as vu qui la motive, avec sa source), **qui sait** probablement,
et **ce que le Brain en dit aujourd'hui** (réponse, partielle ou rien). Une question doit être précise et
propre au projet : « quel dépôt publie Gdp.Shared et comment est-il versionné ? », pas « comment marche le code ? ».

## 2. Faire valider, par petits lots
Présente les questions **une catégorie à la fois, cinq au plus** (en cartes à choix — `AskUserQuestion` quand
l'outil existe —, sinon en liste numérotée). Pour chacune, la personne choisit : garder, reformuler,
écarter ; puis elle confirme qui sait et la priorité (V0 ou plus tard). Demande à chaque lot :
« quelle question manque ? ». Ne garde jamais une question que la personne n'a pas validée.

## 3. Les réponses attendues
Pour chaque question gardée, dans cet ordre :
- la personne connaît la réponse : elle la dicte, tu l'écris telle quelle ;
- le Brain a une réponse : tu la proposes **comme brouillon**, la personne la valide ou la corrige ;
  sans validation, elle n'est pas une réponse attendue ;
- sinon : « à écrire par <qui sait> ».
Note qui a validé et quand : sans réponse attendue validée par un humain, `/brain:eval` ne peut pas juger la
justesse.

## 4. Écrire et rendre
1. Écris `_questions.md` sur une branche `brain/questions-AAAA-MM-JJ` (jamais `main`) : id stable (Q1, Q2…,
   jamais renuméroté), question, pourquoi, réponse attendue, validée par, qui sait, note qui répond,
   priorité, statut. Une question écartée reste, statut `écartée`, avec sa raison.
2. Rends à la personne : questions gardées, réponses attendues validées, et la liste **par personne** des
   réponses attendues à obtenir (à envoyer ou à traiter en atelier, puis `/brain:ingest` du compte rendu).
