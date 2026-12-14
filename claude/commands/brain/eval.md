Évalue le **fond du Brain** : pertinence des notes, justesse des réponses, fidélité des citations : $ARGUMENTS

Charge le skill `tech-brain`. Argument : le dossier du Brain (sinon `brain` du manifeste, `sdlc config`), et
les dossiers du code (`--code`). Tu es le juge ; `sdlc brain grade` calcule les scores, toujours avec le même barème.
Écris les verdicts dans un dossier de travail hors du Brain (ex. `/tmp/brain-eval-AAAA-MM-JJ/`).

## 1. Pertinence (chaque note répond-elle à ses questions ?)
1. `sdlc brain judge --repo <brain>` : la grille (`system`) et, pour chaque note attendue, ses questions et
   son prompt.
2. Pour chaque note présente, applique la grille **à la lettre** : `answered` seulement si la note donne une
   réponse concrète et propre au projet, appuyée par un fichier cité ; `partial` si c'est générique,
   incomplet ou « à confirmer » ; `missing` sinon. `evidence` = les chemins cités DANS la note qui appuient
   la réponse ; n'invente aucun chemin.
3. Écris `judgments.json` : `{"<chemin de la note>": {"questions": [{"id", "state", "evidence"}]}}`.

## 2. Justesse (le Brain dit-il vrai sur ce qui compte ?)
1. Lis `_questions.md`. Une question sans **réponse attendue** ne peut pas être jugée : liste-la à part,
   pour que la personne qui sait l'écrive.
2. Pour chaque autre question, réponds **à partir du Brain seul** (sans lire le code), avec tes sources.
3. Compare à la réponse attendue : `juste-sourcee`, `juste-sans-source`, `partielle`, `fausse`, `absente`,
   et la cause d'un échec (source manquante, fait non distillé, note périmée, structure).
4. Écris `answers.json` : `[{"id", "status", "cause"}]`.

## 3. Fidélité (les citations disent-elles ce que la note affirme ?)
1. Prends un échantillon : 2 affirmations sourcées par note obligatoire, 10 au moins en tout.
2. Ouvre le fichier cité **au commit lu** et décide s'il appuie l'affirmation.
3. Écris `citations.json` : `[{"note", "file", "claim", "supported"}]`.

## 4. Scores et rapport
1. `sdlc brain grade --repo <brain> --code <dossiers> --judgments judgments.json --answers answers.json --citations citations.json --format text`
2. Écris `_reports/AAAA-MM-JJ_eval.md` dans le Brain, sur une branche `brain/eval-AAAA-MM-JJ` (jamais `main`) :
   les trois scores, les notes les plus faibles, les questions en échec avec leur cause, les citations non
   appuyées, les questions sans réponse attendue.
3. Rends à la personne les trois scores et les **prochaines actions** : les sources à ingérer, les notes à
   corriger et les personnes à interroger. Ne corrige aucune note toi-même.
