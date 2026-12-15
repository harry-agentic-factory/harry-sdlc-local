---
name: spring-boot-4-migration
description: >-
  Migrer une application ou un SDK Spring Boot 3.x vers Spring Boot 4.0 (Spring Framework 7,
  Spring Security 7, Jackson 3, starters modulaires, JSpecify) et, dans le même chantier, vers le
  JDK LTS le plus récent. Couvre la mesure du filet de tests AVANT de toucher au code, la recette
  OpenRewrite `UpgradeSpringBoot_4_0` et ce qu'elle ne fait pas, les ruptures qui échouent au
  RUNTIME et non à la compilation, et le cas particulier d'un SDK/starter maison (dont EasyMS).
  À charger dès qu'un build casse après un bump de parent Boot, qu'on planifie une montée 3.x→4,
  qu'on voit `javax`/`Jackson2ObjectMapperBuilderCustomizer`/`AntPathRequestMatcher`/`@MockBean`
  dans un diff, ou qu'une application qui CONSOMME un starter migré ne compile plus.
---

# Migration Spring Boot 3.x → 4.0 (+ JDK le plus récent)

Tags : **🔴 MUST** / **🟡 SHOULD** / **🔵 DECISION**.

## 0. Avant tout — mesurer le filet, pas le supposer

🔴 **MUST** : la première commande du chantier n'est pas un bump, c'est un **build de référence**, et le
verdict n'est pas « BUILD SUCCESS » mais **le nombre de tests réellement joués** :

```bash
mvn -B clean install > baseline.log 2>&1 ; echo "EXIT=$?" >> baseline.log
grep -E '^EXIT=|BUILD (SUCCESS|FAILURE)' baseline.log
grep -cE 'Tests run:.*in '  baseline.log      # <-- LE chiffre qui compte
```

Un `BUILD SUCCESS` avec 9 tests sur 17 modules **n'est pas un filet** : c'est une compilation. Mesuré sur
`easyms-sdk` (2026-12-15) : 15 modules verts, **9 tests joués, 0 dans les 11 starters**. Migrer là-dessus,
c'est migrer à l'aveugle — aucune régression ne peut se manifester.

🔴 **MUST** : si le filet est vide, **on l'écrit d'abord**, sur la version de départ, et on le fait passer
au vert AVANT le moindre changement de version. C'est le seul moment où un test rouge accuse le code
existant et non la migration.

### Que tester, puisqu'on ne peut pas tout tester

🔴 **MUST — asserter des COMPORTEMENTS, jamais des noms d'API.** Un test qui nomme
`Jackson2ObjectMapperBuilderCustomizer` sera cassé *par la migration elle-même* et ne prouvera rien. Un
test qui assère « une date se sérialise en `2026-01-02T03:04:05` et pas en nombre » traverse le passage à
Jackson 3 sans y toucher.

🟡 **SHOULD** — viser en priorité ce que Boot 4 déplace :
| Zone | Test qui survit à la migration |
|---|---|
| Valeurs par défaut des starters | la clé atterrit dans l'`Environment`, et **n'écrase pas** la conf de l'appli |
| Jackson | dates ISO, propriété inconnue ignorée, valeur seule lue comme tableau |
| Auto-configuration | le bean existe ; `@ConditionalOnMissingBean` laisse la main à l'appli |
| Sécurité | **codes HTTP** par route (403 sans jeton, 200 avec le bon rôle, routes techniques ouvertes) |
| Chaîne complète | un **vrai jeton signé localement** traverse décodeur → converter → `@PreAuthorize` |

Un filet écrit comme ça trouve des défauts **avant** la migration. Mesuré sur `easyms-sdk` : 23 tests
ajoutés, **2 rouges d'emblée** sur une NPE réelle (gardes `null` placées après les déréférencements dans
`JwtAuthConverter`) → 500 au lieu de 401/403 pour tout jeton sans claim `resource_access`.

## 1. Préalables de version

🔴 **MUST** : passer par le **dernier 3.5.x** d'abord. Le guide officiel l'exige ; les dépréciations de
3.x sont **supprimées** en 4.0, donc un saut direct 3.1 → 4.0 transforme des avertissements en erreurs de
compilation sans diagnostic utile.

🔵 **DECISION — Java.** Le guide dit : *« Spring Boot 4.0 requires Java 17 or later. Using the latest LTS
release of Java is encouraged »*. Donc **Java 17 suffit**, Java 25 est encouragé, et seul
**GraalVM native-image exige la v25**. La recette OpenRewrite fixe `UpgradeJavaVersion` à **17** : le
passage au JDK le plus récent est une **étape séparée**, à décider et à jouer à part.

🟡 Piège mesuré (macOS/Homebrew) : `brew install openjdk@25` installe un JDK **keg-only** →
`/usr/libexec/java_home -v 25` **ne le trouve pas**. Exporter le chemin en dur :
```bash
export JAVA_HOME=/opt/homebrew/opt/openjdk@25/libexec/openjdk.jdk/Contents/Home
```

### Connaître la vraie dernière version

🔴 **MUST** : lire le `maven-metadata.xml` du dépôt, **jamais** l'API de recherche ni sa mémoire.
```bash
curl -s https://repo1.maven.org/maven2/org/springframework/boot/spring-boot-starter-parent/maven-metadata.xml \
  | grep -E '<release>|<latest>'
```
Mesuré le 2026-12-15 : `search.maven.org` annonçait **3.5.3** comme dernière version pendant que le dépôt
servait **4.2.0** — deux versions majeures de retard. Partir de l'index de recherche, c'est planifier une
migration vers une cible qui n'existe plus.

État relevé ce jour-là : Boot **4.2.0** (dernière), **4.0.10** (dernière 4.0.x), **3.5.16** (dernière 3.5.x) ;
Spring Cloud **2026.0.0** ; springdoc **3.3.0** ; `rewrite-maven-plugin` **6.46.1**, `rewrite-spring` **6.37.1**.
🔴 Les coordonnées OpenRewrite épinglées dans un vieux pom (celles de la migration 2→3) sont **périmées** :
invoquer le plugin en ligne de commande avec une version explicite plutôt que d'hériter du pom.

## 2. La recette OpenRewrite

```bash
mvn -U org.openrewrite.maven:rewrite-maven-plugin:run \
  -Drewrite.recipeArtifactCoordinates=org.openrewrite.recipe:rewrite-spring:RELEASE \
  -Drewrite.activeRecipes=org.openrewrite.java.spring.boot4.UpgradeSpringBoot_4_0
```

Elle enchaîne une trentaine de sous-recettes : Boot 3.5 → JUnit 6 → Spring Cloud 2025.1 →
Framework 7 → Security 7 → Batch 6 → propriétés 4.0 → `@MockBean`→`@MockitoBean` → starters modulaires →
bump du parent. Source faisant foi : `rewrite-spring/src/main/resources/META-INF/rewrite/spring-boot-40.yml`.

🔴 **MUST — purger l'outillage OpenRewrite du pom AVANT de lancer quoi que ce soit.** Un projet déjà
migré 2→3 garde presque toujours un bloc `rewrite-maven-plugin` épinglé à l'ancienne génération
(plugin 4.x, `rewrite-spring` 4.x, `rewrite-migrate-java` 1.x) avec ses `activeRecipes` d'alors. Passer
`-Drewrite.recipeArtifactCoordinates` en ligne de commande **ajoute** un jar récent **à côté** des anciens,
il ne les remplace pas : le classpath mélange deux générations du cœur `rewrite` et l'exécution casse par

```
NoClassDefFoundError: org/openrewrite/HasSourcePath
NoSuchMethodError: org.openrewrite.java.migrate.javax.AddJaxbRuntime.doNext(...)
Recipe validation error ... recipe 'org.openrewrite.java.spring.boot2.ReplaceExtendWithAndContextConfiguration' does not exist
```

Ces messages désignent une recette, **pas** le code du projet : ne pas chercher dans les sources.
Correction : mettre à jour le bloc du pom (plugin + `rewrite-spring` + `rewrite-migrate-java`) et y
remplacer les `activeRecipes` périmées par la cible courante. Mesuré sur `easyms-sdk` (2026-12-15).

🔴 **MUST** : la jouer **sur une branche dédiée**, et **relire le diff** — elle fait aussi du ménage non
demandé. 🔵 **DECISION** : l'en-tête du YAML porte la **Moderne Source Available License**, pas Apache —
à trancher avant usage en contexte client.

🔴 **MUST — ce qu'elle ne fait pas** : les déplacements de classes internes à Boot (`EndpointRequest` passe
de `org.springframework.boot.actuate.autoconfigure.security.servlet` à
`org.springframework.boot.security.autoconfigure.actuate.web.servlet`), les API supprimées de Security 7
(`AntPathRequestMatcher` → `PathPatternRequestMatcher`), et tout ce qui échoue **au démarrage** et non à la
compilation. Spring ne mentionne OpenRewrite nulle part dans son guide officiel : la recette est un
accélérateur, pas une autorité.

## 3. Ruptures qui ne se voient pas à la compilation

🔴 Les plus coûteuses, parce que le build est vert :
- **Jackson 3** : groupe et packages `com.fasterxml.jackson` → `tools.jackson` (sauf `jackson-annotations`).
  `Jackson2ObjectMapperBuilderCustomizer` → `JsonMapperBuilderCustomizer` ; un bean `ObjectMapper` ne
  remplace plus le mapper auto-configuré (il faut un `JsonMapper`/`XmlMapper`).
- **Propriétés renommées** : ajouter temporairement `spring-boot-properties-migrator` (scope `runtime`),
  lire ses avertissements, corriger, **puis le retirer**.
- **Tests** : `@MockBean`/`@SpyBean` supprimés (`@MockitoBean`/`@MockitoSpyBean`) ; `@SpringBootTest` ne
  fournit plus `MockMvc` ni `TestRestTemplate` sans `@AutoConfigureMockMvc` / `@AutoConfigureTestRestTemplate`.
- **Starters** : `-web` → `-webmvc`, `-aop` → `-aspectj`, `-oauth2-*` → `-security-oauth2-*`,
  et un starter de test par technologie (`spring-boot-starter-security-test` pour `@WithMockUser`).
- **Supprimés** : Undertow, Pulsar réactif, scripts de lancement exécutables, Spring Session Hazelcast/MongoDB.

## 4. Cas particulier — un SDK ou un starter maison

🔴 Un SDK n'est pas une application : il **publie un contrat** et casse ses consommateurs en silence.
- **`EnvironmentPostProcessor`** : l'interface passe de `org.springframework.boot.env` à
  `org.springframework.boot`. Un starter qui charge ses défauts par ce biais (`META-INF/spring.factories`)
  touche **tous** ses consommateurs. Mesuré sur `easyms-sdk` : **7 processeurs** sur ce mécanisme.
- 🔴 **MUST** : après migration, recompiler **une application consommatrice** contre le SDK migré. Un SDK
  vert tout seul ne prouve rien.
- 🟡 **SHOULD** : versionner le SDK en majeur et documenter la table des renommages pour les consommateurs.

## 4 bis. Pièges de build qui faussent le verdict

🔴 **Exécution en double des tests d'intégration.** `spring-boot-starter-parent` déclare déjà une exécution
failsafe d'id `default`. Un pom projet qui ajoute la sienne sous un autre id (`integration-tests`…) en crée
une **seconde** : chaque IT tourne deux fois, le temps double et le décompte de tests ment. Correction :
reprendre l'id `default` pour fusionner avec celle du parent. Mesuré sur `easyms-sdk`, défaut préexistant.

🔴 **Nommage des tests d'intégration.** Vérifier la **vraie** exclusion surefire du projet
(`**/IT*.java` ≠ `**/*IT.java`) avant de nommer une classe : un mauvais nom la fait jouer par surefire **et**
par failsafe, ou par aucun des deux.

## 5. Ordre d'attaque

1. Filet de tests mesuré et vert sur la version de départ (§0) — **commit à part**.
2. Montée au dernier **3.5.x**, filet rejoué.
3. Recette OpenRewrite vers **4.0**, diff relu, filet rejoué.
4. Démarrage réel de l'application (le contexte Spring est le vrai juge, pas `javac`).
5. **Séparément** : montée du JDK, filet rejoué.
6. Recompilation d'un **consommateur** si c'est un SDK.

🔴 Un commit par étape. Une étape qui ne redevient pas verte ne passe pas à la suivante.
