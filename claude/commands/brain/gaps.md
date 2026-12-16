Mesure les **trous du Brain** et prépare les questions pour ceux qui savent : $ARGUMENTS

Charge le skill `tech-brain`. Argument : le dossier du Brain (sinon `brain` du manifeste, `sdlc config`).

## Étapes
1. `sdlc brain score --repo <brain> --code <dossier du code> --format json` : score, notes absentes,
   questions du gabarit sans réponse.
2. Lis `_questions.md` : pour chaque question de référence, cherche la réponse dans le Brain seul.
   Statut : juste et sourcée, sans source, partielle, absente.
3. Rassemble les `Questions ouvertes` de toutes les notes.
4. Regroupe le tout **par responsable** (colonne « Qui sait répondre » de `_questions.md`, sinon le
   propriétaire du dépôt ou du sujet). Pour chaque question : la note qui attend la réponse, pourquoi elle compte.
5. Rends la liste à la personne, prête à envoyer ou à traiter en atelier. N'écris aucune réponse inventée.
