# Finaliser : supprimer le modèle transitoire

> À lire **après** que la bascule a tourné en production et qu'on décide de ne plus pouvoir revenir en
> arrière. Pas avant.

Une migration de métadonnées écrite pour être **réversible** laisse forcément des choses derrière elle.
C'est volontaire : tant que le retour arrière est le filet, le vieux modèle doit pouvoir être reconstruit.
Une fois le filet retiré, ces restes ne protègent plus rien — ils ne font que mentir sur la forme réelle
du schéma, et le prochain qui le lira croira que la migration est inachevée.

Ce passage est **à sens unique**. C'est tout son objet.

## 1. Inventorier ce qui est transitoire, par la mesure

Ne pas se fier au souvenir de ce qu'on a gardé. Comparer le schéma **migré** au schéma **de référence**
de la version cible, livré dans le jar :

```bash
unzip -p "$(find ~/.m2 -name 'spring-batch-core-<version>.jar' | head -1)" \
  'org/springframework/batch/core/schema-postgresql.sql'
```

puis, sur une copie de la base migrée :

```sql
SELECT table_name || ': ' || string_agg(column_name, ', ' ORDER BY ordinal_position)
FROM information_schema.columns
WHERE table_schema = 'public' AND table_name LIKE 'batch\_%'
GROUP BY table_name ORDER BY table_name;
```

Ce que la différence donne est la liste **exacte** du transitoire. Exemple mesuré sur un service réel
(4.3 → 6.1.1, décembre 2026) : **une seule colonne**,
`batch_job_execution.job_configuration_location`. Les six colonnes du vieux modèle de paramètres
(`type_cd`, `key_name`, `string_val`, `date_val`, `long_val`, `double_val`) étaient déjà supprimées par
la migration elle-même — le transitoire était bien plus petit que ce que la mémoire en disait.

## 2. Prouver que personne ne la lit — avec un contrôle positif

Une absence annoncée sans contrôle positif n'est pas une mesure : le motif peut simplement ne rien
trouver.

```bash
JAR=$(find ~/.m2 -name 'spring-batch-core-<version>.jar' | head -1)
unzip -p "$JAR" '*.class' | strings | grep -c "JOB_CONFIGURATION_LOCATION"   # attendu 0
unzip -p "$JAR" '*.class' | strings | grep -c "PARAMETER_TYPE"               # contrôle positif, > 0
rg -n "job_configuration_location" --glob '!target' .                        # hors changelogs
```

Si le contrôle positif ne sort rien, c'est la méthode qui est cassée, pas la colonne qui est inutilisée.

## 3. Les conditions, qui ne sont pas des formalités

Le passage de finalisation ne s'écrit que lorsque **les quatre** sont vraies :

1. La bascule tourne en production depuis assez longtemps pour qu'un retour arrière ne soit plus
   envisagé. « Assez longtemps » est une décision, pas une durée : la consigner.
2. La sauvegarde d'avant bascule existe encore et sa restauration a été **essayée**, pas supposée.
   C'est elle qui remplace le rollback une fois le pont coupé.
3. Aucun lecteur, prouvé comme en §2.
4. Le changelog de migration n'est **plus** rejoué d'un bout à l'autre nulle part — attention aux
   tranches de test H2 qui recréent le schéma à chaque build : elles passent par le vieux modèle puis
   par la migration, donc la colonne y existe le temps d'un build. Le passage de finalisation doit donc
   être **idempotent** et **tolérant à son absence**, pas conditionné à sa présence.

## 4. La forme du changelog

Deux exigences qui se contredisent en apparence et se règlent par une précondition :

- il doit **ne rien faire** là où le transitoire n'a jamais existé (base créée directement à la version
  cible, tranches H2) ;
- il doit être **sans retour** là où il agit, et le dire.

```xml
<changeSet id="0NN-01-drop-job-configuration-location" author="...">
    <preConditions onFail="MARK_RAN">
        <columnExists tableName="batch_job_execution" columnName="job_configuration_location"/>
    </preConditions>
    <dropColumn tableName="batch_job_execution" columnName="job_configuration_location"/>
    <!-- Deliberately irreversible: re-creating the column would give it back EMPTY, which is worse
         than not having it -- a rollback that runs and restores nothing looks like it worked. The way
         back is the pre-cutover backup, and that is the whole point of this changeset. -->
    <rollback>
        <sql>SELECT 1</sql>
    </rollback>
</changeSet>
```

⚠️ **Le piège `MARK_RAN` + rollback**, mesuré en production : Liquibase génère le retour arrière d'un
changeset `MARK_RAN` **comme s'il avait agi**. Un `<dropColumn>` marqué non joué se voit donc proposer
un rollback qui recrée une colonne, et un `<addColumn>` marqué non joué un rollback qui en supprime une
qu'il n'a pas créée — ce qui fait mourir le rollback **un pas plus loin**, sur un changeset innocent.
Dès qu'un changeset porte une précondition `MARK_RAN`, lui écrire un `<rollback>` **explicite**.

## 5. Vérifier, sur une copie de la vraie base

Le même protocole que la bascule : copie pseudonymisée de la production, passage appliqué, puis

- le schéma est **identique** au schéma de référence de la version cible, colonne pour colonne ;
- aucune table n'a perdu de ligne ;
- l'application démarre et **relit l'historique** — c'est le test qui compte, parce que lire un
  paramètre appelle `Class.forName(parameter_type)` et qu'une métadonnée abîmée n'explose qu'à la
  lecture, pas à la migration.
