Intègre une **source** au Brain : un document, une page wiki, un ticket, un compte rendu d'entretien : $ARGUMENTS

Charge le skill `tech-brain`. Différence avec `/brain:note` : ici la matière vient d'une **source extérieure
identifiable** (on peut la citer et la relire), et ses faits vont dans les notes, sur une branche relue par
une personne. `/brain:note` dépose ce qu'une **session** a appris, en proposition dans `00_inbox/`.

## Étapes
1. **Identifier la source** : lien ou fichier, type (doc, ticket, entretien, wiki, CR), date, auteur ou
   responsable, confidentialité. Si elle n'est pas lisible ici, demande le fichier ou un export ; n'invente rien.
2. **L'inscrire** dans `_sources.md` : id `AAAA-MM-JJ_<type>_<sujet>`, type, titre, lien, date, statut `a-traiter`.
   Une source déjà inscrite garde son id.
3. **La lire et distiller** : seulement les faits durables et utiles au Brain, en une ou deux phrases chacun.
   Le document reste à sa place : ne recopie pas de paragraphe.
4. **Pour chaque fait** : trouve la note cible du gabarit.
   - Nouveau : ajoute-le dans la section de la question qu'il éclaire, avec `[src: <id>]`.
   - Déjà présent : ajoute l'id à ses sources (deux sources indépendantes le renforcent).
   - Contradictoire : n'écrase rien ; écris les deux versions dans `Questions ouvertes`, avec leurs sources.
   - Réponse à une question de référence ou à une question ouverte : note-le pour le rapport.
5. Passe la source en statut `traitee` dans `_sources.md`. Tout sur une branche `brain/ingest-<id>`, jamais `main`.
6. `sdlc brain lint --repo <brain>` puis rends à la personne : faits ajoutés, notes modifiées,
   contradictions à trancher, questions qui ont trouvé leur réponse. Une personne relit et merge.

## Selon le type de source
**Document SharePoint, Word, PowerPoint, Excel**
- Récupérer le fichier : bibliothèque synchronisée avec OneDrive, ou téléchargement. Préférer le format natif
  (.docx, .pptx, .xlsx) au PDF : titres, listes et tableaux restent lisibles et citables. PDF seulement pour une
  page SharePoint (imprimer en PDF) ou un scan.
- Convertir en markdown sur le poste, hors du Brain, sans LLM : `sdlc brain convert <fichier> --out <cache>`
  (le moteur installe ses lecteurs au premier usage). Un PDF : texte hors tableaux, puis chaque
  tableau en markdown. Un docx ou pptx dont les tableaux sortent mal : `--via-pdf` (LibreOffice puis pdfplumber).
- Registre : le lien SharePoint (jamais la copie), la version ou la date de modification. Citer le paragraphe :
  `[src: <id>, §4.2]`. Une nouvelle version du document : même id, nouvelle date, faits revus.

**Tickets Azure DevOps ou Jira**
- Cibler une requête par périmètre (épics, features, US, bugs du périmètre ; ouverts ou clos récemment) et
  l'inscrire au registre avec la date : l'export est un instantané qu'on peut rejouer.
- Exporter : ADO, résultat de requête en CSV ou `az boards query --wiql "<requête>" -o json` ; Jira, filtre JQL
  en CSV ou API REST. Ou le connecteur MCP de l'outil s'il est autorisé.
- Garder : titre, type, état, description, critères d'acceptation, parent, liens vers PR et commits,
  commentaires qui portent une décision. Laisser : pièces jointes, noms et e-mails, historique d'état.
- Ranger : épics et features → `functional/breakdown.md` ; critères d'acceptation → `functional/business-rules.md` ;
  liens US ↔ PR ↔ commit → `technical/traceability.md` ; bugs récurrents → `operations/testing.md` ou
  `operations/runbook.md`. Chaque fait cite l'id du ticket (`[src: <id export>, #4512]`).
- Le backlog dit l'intention, le code ce qui tourne : un écart devient une question ouverte. L'état courant
  des tickets reste dans l'outil, pas dans le Brain.

**Compte rendu d'entretien** : id `AAAA-MM-JJ_entretien_<sujet>`, la personne interrogée (rôle), les réponses
aux questions ouvertes qu'il éclaire ; une réponse orale reste « à confirmer » si elle contredit le code.

Jamais dans le Brain : secrets, identifiants, données personnelles, données de production, texte copié,
exports bruts.
