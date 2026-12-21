**Découverte** du projet, seul, avant d'écrire le Brain : $ARGUMENTS

Charge le skill `tech-brain`. Première des trois étapes du démarrage : `/brain:discovery` (Claude explore
seul), `/brain:questions` (l'équipe valide les questions), `/brain:init` (Claude écrit la V0). Ici, Claude lit
et cartographie ; **il n'écrit aucune note** du Brain.

Arguments attendus (demande ceux qui manquent) : le dossier du Brain à créer, les dépôts de code, les liens
ou exports des sources hors code (documents SharePoint convertis, exports de tickets), le périmètre.

## Étapes
0. **Convertir les documents, sans LLM** : `sdlc brain convert <dossiers ou fichiers> --out <cache hors du Brain>`.
   Au premier appel, le moteur installe lui-même ses lecteurs (markitdown, pdfplumber) dans son environnement
   privé ; sans réseau, il convertit avec ses lecteurs intégrés et le dit (`sdlc brain convert --check`) (docx, pptx, xlsx, pdf, csv, html ; anciens .doc .ppt .xls
   par LibreOffice). Les tableaux restent des tableaux markdown, jamais en double. Lis d'abord
   `<cache>/inventory.md` (titres, pages, tableaux, tokens estimés, alertes : scan à passer en OCR) ; n'ouvre un
   document converti que pour ce que la découverte doit savoir. Relancer ne reconvertit que ce qui a changé.
1. **Squelette** : `sdlc brain init --out <brain> --repos <r1,r2,...> --lang <langue du projet>` (`fr` ou `en` :
   titres, questions et sections du squelette), `git init`, branche `brain/discovery`.
2. **Code**, dépôt par dépôt, sans tout lire : README, manifestes de build, points d'entrée, noms des clés de
   configuration (jamais leurs valeurs), pipelines, schémas et migrations, dossiers de tests. Note la stack,
   le rôle supposé, les dépendances entre dépôts (packages publiés et consommés, appels d'API).
3. **Documents**, à partir de l'inventaire : titres, sujets, dates, auteur ou équipe, ce qui paraît faire
   autorité ou être périmé. Ouvre un document entier seulement s'il éclaire une zone d'ombre.
4. **Tickets** (exports) : épics actifs, volume par zone, vocabulaire métier, bugs qui reviennent.
5. **Registre** : chaque source lue entre dans `_sources.md` (id, type, lien, date, statut `a-traiter`).
6. **Rapport** `_reports/AAAA-MM-JJ_discovery.md` :
   - la carte des dépôts (rôle, stack, commit lu) et leurs dépendances ;
   - l'inventaire des documents et des tickets ;
   - les premiers constats, chacun sourcé, et les **zones d'ombre** (ce que rien n'explique, ce qui se
     contredit, ce qui semble critique) ;
   - le vocabulaire métier rencontré ;
   - des **pistes de questions**, matière de `/brain:questions`.
7. Rends à la personne la carte, les zones d'ombre et les pistes de questions ; propose `/brain:questions`.
   Ne merge rien.
