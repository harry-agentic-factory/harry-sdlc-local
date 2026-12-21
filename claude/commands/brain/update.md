Tient le Brain **à jour avec le code** après une feature, et traite les propositions de `00_inbox/` : $ARGUMENTS

Charge le skill `tech-brain` (procédure maintenir). Argument : la feature (branche, PR ou commit de merge)
ou, à défaut, « depuis la dernière mise à jour ». Dans Harry SDLC, `/post-mortem` propose déjà la mise à
jour du Brain en fin d'épic ; `/brain:update` fait la même chose feature par feature, ou hors du cycle SDLC.

## 1. Les notes touchées par la feature
1. Pour chaque dépôt touché : le commit lu par le Brain (dans les `Sources` de sa note `per-repo/`) et le
   commit de la feature ; `git diff --stat` entre les deux.
2. Relie chaque fichier changé à sa note : la note du dépôt toujours ; routes et contrats →
   `technical/integrations.md` ; entités et migrations → `technical/data-model.md` ; configuration →
   `technical/config-management.md` ; pipelines → `operations/ci-cd.md` ; déploiement →
   `operations/deployment.md` ; tests → `operations/testing.md` ; règles métier → `functional/business-rules.md`.
3. Relis le code changé et mets à jour les faits de ces notes, cités `<dépôt>/<chemin>`, et le nouveau commit du dépôt sur sa ligne de `## Sources`. Un fait
   que le code contredit n'est pas effacé en silence : la valeur remplacée reste visible
   (`(précédemment X, jusqu'au AAAA-MM-JJ)`), et un doute va en `Questions ouvertes`.

## 2. Les propositions de `00_inbox/`
1. Pour chaque proposition : intégrer (dans la note cible, avec sa source) ou refuser, avec une raison.
   Ne décide pas à la place de la personne quand la proposition contredit une note : pose la question.
2. Déplace chaque proposition traitée dans `00_inbox/_traitees/` avec sa décision en tête : rien n'est supprimé.

## 3. Rendre
1. Tout sur une branche `brain/update-AAAA-MM-JJ`, jamais `main`. `sdlc brain lint` puis `sdlc brain score`.
2. Rends à la personne : notes modifiées et pourquoi, propositions intégrées ou refusées, questions à
   trancher, score avant et après. Une personne relit et merge.
