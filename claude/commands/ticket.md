Réhydrate le contexte d'un ticket SDLC : $ARGUMENTS

Appelle `sdlc --project SAMPLE get $ARGUMENTS` et présente : statut, prochaine étape, repos,
branche, MR, et la **carte des artefacts**
(`prd`, `spec-func`, `spec-tech`, `review`, `deploy`, `acceptance`, `demo`). Ouvre les documents
pertinents et nomme-les par leur titre. Si l'argument est un épic, utilise `next <EPIC>` pour montrer le prochain actionnable.

But : donner en **un appel** tout ce qu'il faut pour reprendre le travail, sans re-fournir le contexte.
