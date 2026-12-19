---
name: anonymised-database-copy
description: Producing a usable, pseudonymised copy of a real (dev or production) database, to rehearse a migration, reproduce a bug on real data, or fill a local stack with something other than fixtures. Load this whenever someone is about to dump a real database, whenever a rehearsal or a bench needs production-shaped data, whenever a bug only happens on real rows, and whenever an anonymisation is being written — it is the step people improvise, and the improvised version leaks. Covers reading credentials without ever exposing them, enumerating the columns that carry personal data instead of listing them, a deterministic and injective pseudonym, and the leak check that must gate the output file.
---

# Une copie anonymisée d'une vraie base

## Pourquoi ce skill existe

Une copie de production est l'outil le plus tranchant d'une migration : elle répond en dix minutes à des
questions que la lecture du code ne tranche pas. Et c'est aussi la manière la plus courante de sortir des
données personnelles d'un périmètre maîtrisé.

Les deux risques ne s'arbitrent pas l'un contre l'autre. Ils se traitent séparément : on fait la copie,
**et** on la rend inoffensive avant qu'elle n'existe comme fichier déplaçable.

## Les quatre règles qui tiennent tout

### 1. Les identifiants ne traversent jamais le contexte

Ils sont lus depuis leur source (un Secret Kubernetes, un coffre) **dans un processus** et passés au client
par l'**environnement du processus fils**. Jamais affichés, jamais dans un argument de shell, jamais dans un
fichier intermédiaire.

```python
env = dict(os.environ); env["PGPASSWORD"] = secret
subprocess.run([PSQL, "-h", host, "-U", user, "-d", db, "-tAc", sql], env=env, capture_output=True)
```

Et au retour : **nettoyer les messages d'erreur**. `psql` recite la chaîne de connexion dans ses erreurs,
donc une erreur affichée telle quelle expose l'hôte et l'utilisateur.

### 2. Les colonnes se ÉNUMÈRENT, elles ne se listent pas

C'est la règle qui change tout, et celle qu'on enfreint par confiance. Écrire à la main
« `account.email`, `user.mail` » paraît suffisant et ne l'est jamais.

Mesuré sur une vraie base de production : **21 colonnes** portaient des adresses, dont **15 ne s'appellent
pas « email »** — les fichiers CSV d'import stockés en base, un paramètre de job batch, un modèle de mail,
deux charges JSON, un identifiant de session, et **un compte dont le nom de famille était une adresse**.

Donc : parcourir `information_schema`, et traiter **toute colonne textuelle de toute table**.

```sql
SELECT c.table_name, c.column_name FROM information_schema.columns c
JOIN information_schema.tables t
  ON t.table_schema = c.table_schema AND t.table_name = c.table_name AND t.table_type = 'BASE TABLE'
WHERE c.table_schema = 'public'
  AND c.data_type IN ('character varying','text','character','json','jsonb')
```

Deux exclusions, et elles ont des raisons, pas des préférences :
- **le journal du migrateur** (`databasechangelog`) : le réécrire change les sommes de contrôle, et la
  copie cesse d'être une répétition de ce changelog ;
- **les colonnes de clé primaire** : les réécrire orpheline les clés étrangères.

### 3. Le pseudonyme est déterministe ET injectif

**Déterministe** : la même valeur donne le même pseudonyme, dans toutes les tables. Sinon `account.email`
et `account.login`, qui portent la même adresse pour un même utilisateur, divergent — et toutes les
jointures, tous les index uniques et tous les recoupements de la répétition testent des données que la
production n'a jamais eues.

**Injectif** : deux valeurs distinctes restent distinctes. Le piège mesuré : hacher la valeur **en
minuscules** a fusionné 2 adresses distinctes et 1 login distinct, ce qu'un index unique aurait refusé.
Hacher les **octets exacts** garde l'injectivité **et** l'égalité inter-colonnes, puisque des octets
identiques donnent le même haché.

```sql
'u' || substr(md5(valeur), 1, 12) || '@anon.invalid'
```

`.invalid` est le TLD réservé par la RFC 2606 : on ne peut pas écrire par accident à une telle adresse.
Et vérifier la **longueur** : le pseudonyme doit tenir dans la plus étroite des colonnes concernées.

### 4. Le contrôle de fuite CONDITIONNE le fichier

Pas « on produit puis on vérifie ». **On ne produit pas si ça fuit.** Un fichier existant est un fichier
qu'on peut déplacer, joindre à un ticket, copier sur une clé.

Le contrôle est universel lui aussi — on rebalaye **toutes** les colonnes, pas celles qu'on a traitées :

```sql
-- pour chaque colonne textuelle : ce qui ressemble à une adresse SANS être le domaine de pseudonyme
WHERE CAST(col AS TEXT) ~ '<motif adresse>' AND CAST(col AS TEXT) !~ '@anon\.invalid'
```

Et **un verdict absent n'est pas un zéro** : si le bloc n'a rien rendu, c'est un échec, pas un succès.
C'est la confusion qui transforme une erreur de script en feu vert.

## Vérifier qu'on n'a pas abîmé la copie

Une anonymisation qui casse les données rend la répétition inutile. Trois contrôles, avant/après :

| Contrôle | Ce qu'il attrape |
|---|---|
| nombre de valeurs **distinctes** par colonne porteuse | un pseudonyme qui fusionne |
| nombre de lignes où deux colonnes étaient **égales** (`login = email`) | un pseudonyme non déterministe |
| nombre de lignes par table | une mise à jour qui supprime |

## Ce qu'on n'anonymise pas, et le dire

Adresses ≠ données personnelles. Prénoms, noms et téléphones restent, sauf travail supplémentaire.
Donc l'énoncer **là où ça se lit** — en-tête du script, README, message de commit — et en tirer les
conséquences : **la copie ne quitte pas le poste, et n'est jamais commitée.**

Un `.gitignore` ne suffit pas : produire la copie **hors du dépôt** (un scratchpad) et la passer par
chemin. Ce qui n'est pas dans l'arbre ne peut pas être commité par mégarde.

## Deux pièges d'outillage, mesurés

- **`pg_dump` plus récent que le serveur** émet des `SET` que le serveur refuse (`transaction_timeout`
  n'existe qu'à partir de PostgreSQL 17 ; un serveur 15 le rejette et la restauration meurt à la ligne 13).
  Retirer la ligne **par son nom**, afficher le nombre de lignes retirées, et ne jamais filtrer en aveugle.
- **Répéter sur la bonne majeure.** Mesurer la version du serveur réel et lancer la base jetable sur la
  même. Une migration prouvée sur une majeure postérieure est prouvée sur **cette** majeure.

## Forme d'implémentation

Quatre pièces, et la séparation compte : la **carte des environnements** (contextes, namespaces, noms
de secrets) est **propre au projet** et vit dans son dépôt, jamais ici.

| Pièce | Rôle |
|---|---|
| module de connexion | résout les identifiants et les passe par l'environnement du fils ; **spécifique au projet** |
| script de dump | `pg_dump` en lecture seule vers un emplacement hors dépôt |
| SQL d'anonymisation | énumère `information_schema`, applique le pseudonyme |
| script d'enchaînement | dump → base jetable → anonymisation → contrôle de fuite → re-dump, **sortie conditionnée** |
