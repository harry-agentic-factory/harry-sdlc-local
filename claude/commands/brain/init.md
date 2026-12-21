Écrit la **V0 du Brain**, guidée par les questions de référence validées : $ARGUMENTS

Charge le skill `tech-brain` et suis sa **procédure init**. Troisième étape du démarrage, après
`/brain:discovery` (carte, registre des sources) et `/brain:questions` (questions validées avec l'équipe).
Sans `_questions.md` validé, propose d'abord `/brain:questions`.

## Étapes
1. Repars du Brain de `/brain:discovery` (squelette, `_sources.md`, rapport de découverte) et de
   `_questions.md`. Travaille sur une branche `brain/init` (jamais `main`).
2. **Priorité aux questions V0** : pour chaque question de référence, trouve les notes du gabarit qui doivent
   y répondre et commence par elles.
3. **Code** : remplis `per-repo/`, `technical/` et `operations/` à partir du code lu au commit noté par la
   découverte. Chaque fait cite `<dépôt>/<chemin>` ; le commit lu figure une fois par dépôt, sur sa ligne de `## Sources`.
4. **Documents et tickets** : remplis `functional/` (vue d'ensemble, glossaire, règles métier, découpage) et
   `technical/traceability.md`. Le backlog dit l'intention, le code dit le réel : un écart devient une
   question ouverte. Passe chaque source traitée en statut `traitee` dans `_sources.md`.
5. Chaque note : un résumé de dix lignes au plus, une section par question du gabarit, `Sources`,
   `Questions ouvertes`. Ce que tu n'as pas trouvé reste « À compléter » ou devient une question ouverte.
6. `sdlc brain score --repo <brain> --code <dossiers du code> --format text` et `sdlc brain lint --repo <brain>`.
7. Rends à la personne : le score par catégorie, les questions de référence couvertes et celles qui ne le
   sont pas, les contradictions trouvées. Propose `/brain:gaps`. Ne merge rien.
