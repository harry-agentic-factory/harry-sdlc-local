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

🔴 **La montée de JDK casse d'abord les PLUGINS, pas le code.** Les plugins Maven lisent le bytecode avec
leur propre ASM : un plugin figé à une vieille version ne sait pas lire des classes Java 25 et échoue sans
message de compilation. Mesuré : `maven-plugin-plugin:3.9.0` sur un plugin Maven maison. Une recette
`UpgradePluginsForJava25` existe côté OpenRewrite ; à défaut, monter à la main les plugins épinglés
(`maven-plugin-plugin`, `jacoco`, `surefire`, `enforcer`…). 🟡 Le code applicatif, lui, passe souvent sans
rien changer — c'est l'outillage qui résiste.

🔴 **Et tous les plugins ne suivent pas.** `Unsupported class file major version 69` (= Java 25) persistait
sur `maven-plugin-plugin` même en **3.15.1**, la dernière stable ; seule une bêta 4.0 le gère. La bonne
réponse n'est pas de passer en bêta : un module qui **produit un plugin Maven** n'a aucune raison de viser
le dernier JDK — il doit rester conservateur pour ses consommateurs. Garder ce module en 17
(`<java.version>17</java.version>` dans son propre pom) et laisser le reste du réacteur en 25. 🟡 Une
montée de JDK n'a pas à être uniforme : elle se décide **module par module**, selon ce que chacun publie.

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

### Ce que la recette a RÉELLEMENT cassé (mesuré, easyms-sdk, 2026-12-15)

🟡 **Elle restructure les YAML multi-documents — ce n'est PAS une perte.** Une `application.yml` qui
portait plusieurs documents séparés par `---` est éclatée en **un fichier par profil**
(`application-h2.yml`, `application-sample.yml`…), et un `bootstrap.yml` est fusionné dans une
`application.yml`. Sémantiquement équivalent, mais le diff est trompeur.

🔴 **Piège d'analyse mesuré, et c'est le vrai enseignement** : `git diff` et `git diff --stat` montrent
les **suppressions** et **cachent les fichiers nouveaux non suivis**. Sur cette seule base, on conclut à
une destruction de configuration — j'ai fait cette erreur, « restauré » les documents supprimés, et créé
un doublon (le profil déclaré à la fois dans `application.yml` et dans `application-h2.yml`), que la
recette suivante a silencieusement défait. 🔴 **Après toute recette, lire `git status --porcelain`, pas
`git diff`** : la ligne `??` est la moitié manquante de l'histoire. Faire `git add -A` AVANT de juger le
diff, puis juger sur `git diff --cached`.

🔴 **Elle produit du code qui ne compile pas.** Elle a élargi des helpers privés de `HttpStatus` à
`HttpStatusCode` tout en conservant l'appel `status.getReasonPhrase()`, qui n'existe que sur `HttpStatus` :
`cannot find symbol: method getReasonPhrase()`. Le seul appelant convertissait déjà
(`HttpStatus.valueOf(status.value())`) : la correction est de **rétablir la signature**, pas de suivre la
recette.

🔴 **Elle perd des attributs d'annotation.** `@MockBean(classes = {Foo.class})` posée au niveau **classe**
devient `@MockitoBean` **sans rien** → `IllegalState: The @MockitoBean 'types' attribute must not be empty
when declared on a class`. L'équivalent correct est `@MockitoBean(types = {Foo.class})`. L'erreur survient
à l'exécution des tests, pas à la compilation.

🔴 **Elle RE-casse ce qu'on vient de corriger.** L'élargissement fautif `HttpStatus` → `HttpStatusCode`
corrigé au palier 3.5 a été **réappliqué à l'identique** par la recette du palier 4.0. Une correction
apportée à la sortie d'une recette n'est pas acquise : la relancer la défait. 🔴 Corollaire : garder la
liste des corrections manuelles et la **repasser après chaque exécution**, ou le `git diff` dira deux fois
la même chose sans qu'on s'en aperçoive.

🔴 **Elle écrit des valeurs invalides.** `spring.rabbitmq.publisher-confirms: true` est devenu
`publisher-confirm-type: true` — or cette propriété attend un **enum** (`none|simple|correlated`), pas un
booléen. Un renommage de clé n'est pas une conversion de valeur, et rien ne l'avait signalé : ni le build,
ni la recette.

🔴 **Elle colle `@Configuration` sur tout ce qui porte une méthode `@Bean`.** Deux effets, tous deux
silencieux à la compilation :
- une classe **volontairement inerte** (un helper de test destiné à être `@Import`é explicitement) devient
  détectable par le `@ComponentScan` : ses beans se enregistrent désormais dans **tous** les contextes de test
  qui scannent son package ;
- une classe déjà `@Component` passe en configuration **proxyfiée** (mode « full » au lieu de « lite »).

Mesuré : `@Configuration` ajoutée à un helper de test et à un `Converter`, les deux exposant un bean
`jwtDecoder` → `BeanDefinitionOverrideException: Invalid bean definition with name 'jwtDecoder'`, et **tous**
les tests du module qui tombent sur `Failed to load ApplicationContext`. 🔴 Relire chaque `+@Configuration`
du diff et se demander si la classe était inerte **exprès**.

🔴 **Elle fige des versions qu'un BOM gérait.** Pour toute dépendance dont le `<version>` était résolu
par un BOM importé dans un module enfant, la recette écrit une entrée **en dur** dans le
`dependencyManagement` du pom **racine**, avec la version qui était résolue **avant** la montée. Cette
entrée héritée l'emporte sur le BOM du module : le BOM est court-circuité et la version reste celle de
l'ancien socle. Mesuré : trois artefacts `com.azure.spring` figés en `5.3.0`, d'où un
`AzureCompatibilityNotMetException: Spring Cloud Azure / Spring Boot version compatibility check` au
démarrage, alors que le module importait un BOM `spring-cloud-azure-dependencies` fait pour ça.
Correction : **supprimer** ces entrées du pom racine et monter le BOM. 🔴 Après la recette, chercher
systématiquement les `<version>` **ajoutés** dans le `dependencyManagement` racine
(`git diff pom.xml | grep -A2 '^+.*artifactId'`) : chacun est un BOM désactivé en silence.

🔴 **Un BOM importé dans un sous-module ne couvre QUE sa branche.** Corollaire mesuré : après avoir monté
le BOM Azure dans `easyms-azure/pom.xml`, le starter résolvait bien **7.5.0** pendant que l'application
d'exemple, située dans une autre branche du réacteur, résolvait encore **5.25.0** — d'où un
`ClassNotFoundException: org.springframework.boot.web.client.RestTemplateBuilder` **au démarrage seulement**,
levé par une classe tierce compilée contre l'ancienne arborescence. 🔴 Pendant une montée de version,
**remonter les BOM structurants au pom racine** : un module sur deux à la bonne version est pire qu'aucun.
Oracle : `mvn -pl <module> dependency:list | grep <artefact>` dans **chaque** module concerné, pas un seul.

🔴 **Conséquence méthodologique** : relire le diff **fichier par fichier** et ne jamais commiter la sortie
de la recette telle quelle. Le `BUILD SUCCESS` de la recette dit qu'elle s'est exécutée, pas que le projet
est juste.

## 3. Ruptures qui ne se voient pas à la compilation

🔴 Les plus coûteuses, parce que le build est vert :
- **Jackson 3** : groupe et packages `com.fasterxml.jackson` → `tools.jackson` (sauf `jackson-annotations`).
  `Jackson2ObjectMapperBuilderCustomizer` → `JsonMapperBuilderCustomizer` ; un bean `ObjectMapper` ne
  remplace plus le mapper auto-configuré (il faut un `JsonMapper`/`XmlMapper`).
- 🔴 **Jackson 3 ne se migre PAS partout — là où un tiers impose Jackson 2, il faut rester en Jackson 2.**
  La recette réécrit `com.fasterxml.jackson` → `tools.jackson` **sans regarder d'où vient le type**. Mesuré
  sur des classes qui étendent `logstash-logback-encoder` (toujours Jackson 2) : la signature héritée
  attend `com.fasterxml.jackson.core.JsonGenerator`, la classe fille en déclare une `tools.jackson.core` →
  `method does not override or implement a method from a supertype` + `incompatible types`. Ces erreurs
  désignent le **tiers**, pas le code. Correction : **rétablir Jackson 2** sur ces fichiers précisément.
  C'est la raison pour laquelle Boot 4 continue de gérer Jackson 2 — les deux cohabitent, et un projet
  réel aura les deux.

- **Jackson 3, en détail mesuré** — le renommage de classe annoncé par le guide ne suffit pas :
  | Boot 3 | Boot 4 |
  |---|---|
  | `o.s.b.autoconfigure.jackson.Jackson2ObjectMapperBuilderCustomizer` | `o.s.b.jackson.autoconfigure.JsonMapperBuilderCustomizer` (module `spring-boot-jackson`) |
  | lambda sur `Jackson2ObjectMapperBuilder` | lambda sur `tools.jackson.databind.json.JsonMapper.Builder` |
  | `featuresToDisable(..)` / `featuresToEnable(..)` / `timeZone(..)` | `disable(..)` / `enable(..)` / `defaultTimeZone(..)` |
  | `SerializationFeature.WRITE_DATES_AS_TIMESTAMPS` | `tools.jackson.databind.cfg.DateTimeFeature.WRITE_DATES_AS_TIMESTAMPS` |
  | `DeserializationFeature.ADJUST_DATES_TO_CONTEXT_TIME_ZONE` | `DateTimeFeature.ADJUST_DATES_TO_CONTEXT_TIME_ZONE` |
  | `@Bean JavaTimeModule` | **à supprimer** : `java.time` est intégré à `jackson-databind` 3 |

  🔴 La recette a bien trouvé `DateTimeFeature`, mais a conservé le customizer Boot 3 **et inventé** un
  `tools.jackson.databind.ext.javatime.JavaTimeModule` qui n'existe pas. 🟡 Méthode qui tranche en trente
  secondes, plutôt que de deviner : `javap -cp <jar résolu dans ~/.m2> <classe>` donne la signature réelle.

- 🔴 **Valeurs de propriété devenues illégales.** Pas seulement des clés renommées : des **valeurs**
  disparaissent. Mesuré : `spring.mvc.pathmatch.matching-strategy: ant-path-matcher` →
  `No enum constant ...WebMvcProperties.MatchingStrategy.ant-path-matcher` au démarrage, Boot 4 ne
  conservant que `path-pattern-parser`. Le `spring-boot-properties-migrator` signale les **clés**, pas les
  valeurs : seul un démarrage réel les trouve.

- **Tiers hors du champ de la recette.** Elle ne connaît que les artefacts inscrits dans ses règles.
  Mesuré, trois bibliothèques à monter à la main, chacune cassant au **démarrage** et non à la compilation :
  Spring Cloud Azure (`RestTemplateBuilder` déplacé), Spring Boot Admin de codecentric
  (`org.springframework.boot.autoconfigure.web.ServerProperties` introuvable), et `logstash-logback-encoder`
  (resté Jackson 2). 🔴 Lister les dépendances tierces qui s'accrochent aux internes de Boot **avant** de
  commencer : ce sont elles qui fixent le calendrier.

- **Propriétés renommées** : ajouter temporairement `spring-boot-properties-migrator` (scope `runtime`),
  lire ses avertissements, corriger, **puis le retirer**.
- **Tests** : `@MockBean`/`@SpyBean` supprimés (`@MockitoBean`/`@MockitoSpyBean`) ; `@SpringBootTest` ne
  fournit plus `MockMvc` ni `TestRestTemplate` sans `@AutoConfigureMockMvc` / `@AutoConfigureTestRestTemplate`.
- **Starters de test modulaires — le piège le plus mécanique.** La recette **réécrit l'import**
  (`o.s.b.test.autoconfigure.web.servlet.AutoConfigureMockMvc` → `o.s.b.webmvc.test.autoconfigure.AutoConfigureMockMvc`)
  mais **n'ajoute pas la dépendance** qui fournit le nouveau paquet. Résultat :
  `package org.springframework.boot.webmvc.test.autoconfigure does not exist`, sur un import qu'on vient de
  recevoir « corrigé ». Ajouter `spring-boot-starter-webmvc-test` (et le `-test` de chaque technologie
  utilisée : `spring-boot-starter-security-test` pour `@WithMockUser`…). ⚠ Si la classe de base de test vit
  dans `src/main` d'un module de socle, la portée doit l'être aussi (`provided`/`compile`, pas `test`).

- **Starters** : `-web` → `-webmvc`, `-aop` → `-aspectj`, `-oauth2-*` → `-security-oauth2-*`,
  et un starter de test par technologie (`spring-boot-starter-security-test` pour `@WithMockUser`).
- **Spring Framework 7 retire `setConnectTimeout(int)`** de `HttpComponentsClientHttpRequestFactory` :
  le délai de connexion se pose désormais sur le **gestionnaire de connexions** du client HTTP
  (`PoolingHttpClientConnectionManagerBuilder` + `ConnectionConfig.setConnectTimeout(Timeout)`).
  La recette ne fait pas la transformation : elle laisse un commentaire `TODO` dans le code — utile, mais
  c'est au développeur de le traiter, et de **supprimer le commentaire** ensuite.

- 🔴 **La modularisation casse les `exclude` d'auto-configuration.** En Boot 3, `spring-boot-autoconfigure`
  portait **toutes** les auto-configurations : on pouvait écrire
  `@SpringBootApplication(exclude = MongoAutoConfiguration.class)` sans avoir Mongo au classpath. En Boot 4,
  chaque technologie a son artefact (`spring-boot-mongodb`, `spring-boot-data-mongodb`…) : la classe
  d'exclusion **n'existe plus** si on n'utilise pas la technologie, et le code ne compile pas. La recette
  renomme correctement le paquet, ce qui rend l'erreur déroutante — le bon geste est de **supprimer
  l'exclusion**, devenue sans objet.

- **Gestion de dépendances retirée** : Boot 4 cesse de gérer des artefacts qu'il gérait (Spring Retry,
  REST Assured, Spring Authorization Server — et, mesuré ici, `org.codehaus.janino:janino`, utilisé par les
  configurations Logback conditionnelles). Le build s'arrête **avant toute compilation**, sur
  `'dependencies.dependency.version' for <artefact> is missing` : une dépendance sans `<version>` qui en
  avait une par héritage. Épingler explicitement.

- 🔴 **« La dernière version » n'est pas une cible atteignable : l'écosystème a un PLAFOND.** Mesuré le
  2026-12-15 : la dernière Spring Boot est **4.2.0**, mais Spring Cloud **2026.0.0** (son dernier train)
  refuse de démarrer avec et le dit lui-même —
  *« Spring Boot [4.2.0] is not compatible with this Spring Cloud release train, action = Change Spring Boot
  version to one of the following versions [4.0.x, 4.1.x] »*. Tout projet qui dépend de Spring Cloud
  (Config, OpenFeign, Stream…) **plafonne donc à 4.1.x**. 🔴 Annoncer ce plafond au commanditaire **avant**
  de commencer : « dernière version » et « dernière version utilisable » diffèrent souvent d'une mineure.
  🟡 Bonne nouvelle : ce vérificateur est **explicite et nomme la plage** — c'est l'un des rares messages de
  cette migration qui dit quoi faire.

- **Choisir la version cible d'après l'écosystème, pas d'après le guide.** Le guide mène à « la dernière
  maintenance de 4.0 ». Mesuré : **aucune ligne Spring Cloud Azure ne cible Boot 4.0** — la 6.x est alignée
  sur Boot 3.5.x, la 7.x sur Boot **4.1+**. Un module Azure interdit donc de s'arrêter en 4.0.x. 🔴 Avant de
  figer la cible, vérifier pour **chaque** dépendance tierce structurante quelle Boot elle déclare
  (`curl <son pom> | grep spring-boot`), et choisir la version qui les satisfait toutes.

- **Supprimés** : Undertow, Pulsar réactif, scripts de lancement exécutables, Spring Session Hazelcast/MongoDB.

### Ruptures rencontrées au palier 3.5 (avant même d'atteindre Boot 4)

🔴 **Chaînes de filtres inatteignables = échec au DÉMARRAGE.** Spring Security 6.5 lève
`UnreachableFilterChainException` quand une `SecurityFilterChain` qui matche **toutes** les requêtes est
évaluée avant une autre. En 6.1 c'était un avertissement ; le contexte démarrait. Symptôme : le build
compile, puis **tous** les tests d'un module tombent sur `Failed to load ApplicationContext`.
Correction : ordonner explicitement — l'attrape-tout en `@Order(Ordered.LOWEST_PRECEDENCE)`, les chaînes
à `securityMatchers` avant. 🔴 Deux `@Bean SecurityFilterChain` sans `@Order` dans le même contexte sont
une **bombe à retardement** : leur ordre relatif n'est pas spécifié.

🔴 **WebJars : `core` remplacé par `lite`.** Spring Boot 3.4 a basculé sur `webjars-locator-lite` et ne
gère plus `webjars-locator-core`. Un code qui instancie `new WebJarsResourceResolver()` **compile toujours**
(la classe existe, dépréciée) et explose au démarrage par `NoClassDefFoundError: org/webjars/WebJarAssetLocator`,
au milieu d'un `resourceHandlerMapping` d'auto-configuration — un message qui n'oriente pas vers le code du
projet. Remplacer par `LiteWebJarsResourceResolver`. Mesuré dans un `WebMvcConfigurer` du SDK, invisible à
la recette comme au compilateur.

🔴 **`spring-security-rsa` n'est plus là.** `org.springframework.security.rsa.crypto.KeyStoreKeyFactory`
arrivait en transitif via Spring Cloud ; au train 2025.0.x il disparaît. L'artefact existe encore (1.1.5,
figé depuis février 2025) mais le traîner jusqu'à Security 7 est un pari : préférer l'API `KeyStore` du JDK,
qui fait la même chose en huit lignes.

🔴 **`http.apply(...).and()` → `http.with(..., withDefaults())`** : la recette le fait correctement. C'est
une des rares transformations sur lesquelles on peut la suivre les yeux fermés.

### Spring Security 7 — ce qui disparaît vraiment

| Supprimé | Remplacement |
|---|---|
| `o.s.security.web.util.matcher.AntPathRequestMatcher` | `o.s.security.web.servlet.util.matcher.PathPatternRequestMatcher.pathPattern(..)` (⚠ **paquet `servlet.util.matcher`**, pas `util.matcher`) |
| tout le paquet `o.s.security.web.access.channel` (`ChannelProcessingFilter`) | plus de canal ; comme **repère de position** d'un filtre ajouté en tête, `o.s.security.web.session.DisableEncodeUrlFilter` |

🟡 `ChannelProcessingFilter.class` servait souvent d'ancre à `addFilterBefore(...)` pour placer un filtre
CORS en premier : l'ancre disparaît avec le paquet, et l'erreur parle d'un **paquet inexistant**, pas d'un
filtre. 🔴 `AntPathRequestMatcher` et `PathPattern` ne traitent pas tous les motifs de la même façon :
c'est le moment où un test qui assère des **codes HTTP par route** paye, là où un test sur le type du
matcher n'aurait rien dit.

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

0. **Choisir la cible** d'après l'écosystème : pour chaque dépendance tierce structurante, lire quelle Boot
   son pom déclare. C'est elle qui décide, pas le guide (§3).
1. **Filet de tests** mesuré et vert sur la version de départ (§0) — **commit à part**.
2. Montée au dernier **3.5.x**, filet rejoué, diff relu **fichier par fichier**, commit.
3. Recette **4.0**, même traitement. ⚠ Elle **réapplique** les transformations fautives déjà corrigées :
   tenir la liste des corrections manuelles et la repasser.
4. Montée à la **version cible** (celle du point 0), trains alignés (Spring Cloud, BOM tiers).
5. **Démarrage réel** de l'application : le contexte Spring est le vrai juge, pas `javac`. La moitié des
   ruptures de ce chantier n'étaient visibles qu'au démarrage.
6. **Séparément** : montée du JDK, filet rejoué.
7. Recompilation d'un **consommateur** si c'est un SDK.

🔴 Un commit par étape. Une étape qui ne redevient pas verte ne passe pas à la suivante.
🔴 Le verdict d'une étape n'est jamais `BUILD SUCCESS` seul : c'est **le nombre de tests joués**, comparé
à celui de l'étape précédente. Un module qui échoue tôt fait chuter ce nombre sans qu'aucun test ne rougisse.
