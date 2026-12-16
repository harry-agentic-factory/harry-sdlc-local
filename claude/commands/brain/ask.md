Répond à une question **à partir du Brain**, avec ses sources : $ARGUMENTS

Charge le skill `tech-brain`. Lecture seule : cette commande ne modifie aucune note. Les agents lisent le Brain
de la même façon, sans commande : le `CLAUDE.md` du dépôt pointe vers le Brain.

## Étapes
1. Lis le `README.md` du Brain (la carte), puis le **résumé** des notes utiles ; n'ouvre le corps d'une note
   que si son résumé ne suffit pas. Cherche aussi dans `_questions.md` : la question y est peut-être, avec sa
   réponse attendue validée.
2. Réponds en quelques phrases, chaque affirmation suivie de sa note et de sa source
   (`technical/integrations.md` → `export-api@4f2a1c9:src/...`). Dis la date ou le commit des faits cités.
3. Sépare clairement :
   - ce que le Brain dit, sourcé ;
   - ce qu'il dit « à confirmer » ou en `Questions ouvertes` ;
   - ce qu'il ne dit pas : « pas dans le Brain ». Ne comble pas le trou de mémoire.
4. Si la réponse manque et que la personne le veut, cherche dans le code au commit ou dans une source du
   registre, réponds en le disant (« trouvé dans le code, pas dans le Brain »), puis propose `/brain:note`
   pour que le Brain l'apprenne.
5. Si la question revient ou compte pour l'équipe, propose de l'ajouter à `_questions.md` (`/brain:questions`).
