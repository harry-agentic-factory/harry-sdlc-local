# Spring Boot 3 → 4 (Spring 7, Java 25, Jackson 3, Hibernate 7)

Everything here was measured while migrating four services of one platform, one compile error at a
time. Each entry gives the **symptom as it appears**, because almost none of them name their cause.

---

## 0. The three things that cost the most, before any code

### The parent you inherit may not exist anywhere but your own `~/.m2`

A module declared `parent 3.0.0-SNAPSHOT`; that snapshot's own parent had been re-pointed, locally, to
an SDK version **never published**. The service had built fine the day before and could not be built at
all the day after — nothing in git had changed.

```bash
# Does the parent exist where everyone can get it?
curl -s https://repo1.maven.org/maven2/<group path>/maven-metadata.xml | grep -o '<version>[^<]*'
ls ~/.m2/repository/<group path>/<version>/   # maven-metadata-LOCAL.xml = installed by hand
```

A `maven-metadata-local.xml` next to a parent pom is the tell: **that artefact was installed from
somebody's working copy.** Pin a released version before touching anything else, or every error you
chase afterwards may be an artefact of the day.

### A group id can change with a major release

`com.easyms:*` became `io.github.easyms:*`. The old coordinate, with no `<version>` because the parent
used to manage it, fails as:

```
'dependencies.dependency.version' for com.easyms:easyms-secured-rest-starter:jar is missing
```

That message points at a missing version. The cause is a **renamed group**.

### `java_home` can hand you the wrong JDK, silently

```bash
/usr/libexec/java_home -v 25   # -> /…/ms-21.0.10/Contents/Home     (!!)
```

On a machine where the JDK is installed outside the Apple layout (Homebrew, SDKMAN), `java_home` falls
back to the closest match **without a word**. A build "on 25" then runs on 21, and the enforcer rule you
are trying to satisfy keeps failing for no visible reason. Always echo `$JAVA_HOME/bin/java -version`,
never trust the lookup.

---

## 1. Auto-configurations moved out of `spring-boot-autoconfigure`

Boot 4 splits them into one module per technology. The dependency that provides the *library* no longer
provides its *auto-configuration*.

| You have | You also need |
|---|---|
| `org.liquibase:liquibase-core` | `org.springframework.boot:spring-boot-liquibase` |
| the same pattern for other technologies | `spring-boot-<technology>` |

**Symptom, and why it misleads**: nothing fails at startup. The schema is simply never created, and the
first query answers `Table "x" not found (this database is empty)`. It reads as a broken test fixture,
not as a missing module.

Packages moved too. Measured renames:

| Boot 3 | Boot 4 |
|---|---|
| `org.springframework.boot.autoconfigure.domain.EntityScan` | `org.springframework.boot.persistence.autoconfigure.EntityScan` |
| `org.springframework.boot.autoconfigure.liquibase.*` | `org.springframework.boot.liquibase.autoconfigure.*` |
| `org.springframework.boot.autoconfigure.{mongo,data.mongo}.*` | module no longer on the classpath at all |

For the last one, check before rewriting: an `exclude = {MongoAutoConfiguration.class, …}` on
`@SpringBootApplication` is often protecting against a library the project **does not even depend on**.
`mvn dependency:list | grep -ci mongo` answered `0`. Delete the exclusion rather than port it.

---

## 2. `spring.mvc.pathmatch.matching-strategy` has one legal value left

`PATH_PATTERN_PARSER`. Anything else — `ant_path_matcher` above all, which was the standard workaround
for Springfox — fails **property binding**, so the context dies before a single test runs:

```
Failed to bind properties under 'spring.mvc.pathmatch.matching-strategy'
No enum constant …WebMvcProperties.MatchingStrategy.ANT_PATH_MATCHER
```

Look in test resources too. The key usually outlived the Springfox that justified it.

---

## 3. Jackson 2 → Jackson 3

Boot 4 ships Jackson 3, under a **new root package**.

| Boot 3 | Boot 4 |
|---|---|
| `com.fasterxml.jackson.databind.*` | `tools.jackson.databind.*` |
| `com.fasterxml.jackson.core.*` | `tools.jackson.core.*` |
| `com.fasterxml.jackson.annotation.*` | **unchanged** — the annotations keep their package |

A blanket rename on `com.fasterxml.jackson` therefore breaks the annotations. Rename `databind` and
`core` only.

API changes met in practice:

- `ObjectMapper.findAndRegisterModules()` — **gone**. Jackson 3 registers the classpath modules itself,
  so `new ObjectMapper()` is the whole replacement.
- `JsonNode.findValuesAsText(String)` → **`findValuesAsString(String)`**.
- `JsonNode.asText()` is deprecated (warnings, not errors).
- **Jackson 3 throws unchecked.** A `catch (IOException | … e)` around a mapper call stops compiling with
  *"exception IOException is never thrown in body of corresponding try statement"*. Remove the branch;
  do not widen it to `Exception`, which would swallow what the other branch catches.

### The one place to stay on Jackson 2, deliberately

The **feign codec** (`feign-jackson`) is built on Jackson 2 and its Jackson 3 port is still alpha. Keep a
private Jackson 2 mapper for the wire, and only there:

```java
/** The feign codec is Jackson 2; everything the application serialises itself uses the Jackson 3 mapper. */
private static final com.fasterxml.jackson.databind.ObjectMapper FEIGN_WIRE_MAPPER =
        new com.fasterxml.jackson.databind.ObjectMapper().findAndRegisterModules();
```

Note that `findAndRegisterModules()` **still exists and is still needed here** — it is the Jackson 2
mapper. A global search-and-replace that deletes the call will quietly drop `JavaTimeModule` from the
wire. (Measured: the removal compiled, and only a date on an inter-service call would have shown it.)

Also seen: `new RetryableException(…, null, request())` becomes ambiguous once feign offers both a
`Long` and a `Date` overload — cast the literal, `(Long) null`.

---

## 4. Spring Test: `@MockBean` is gone

| Boot 3 | Boot 4 |
|---|---|
| `org.springframework.boot.test.mock.mockito.MockBean` | `org.springframework.test.context.bean.override.mockito.MockitoBean` |
| `…mockito.SpyBean` | `…bean.override.mockito.MockitoSpyBean` |

Mechanical: rename the import **and** the annotation, in that order, then assert zero occurrences of the
old package remain.

---

## 5. Spring 7: `MappedInterceptor.matches` takes the request

```java
// Boot 3
mapped.matches("/api/v1/accounts", new AntPathMatcher());

// Boot 4 — the parsed path is read from a request attribute, so it must be cached first
MockHttpServletRequest request = new MockHttpServletRequest("GET", path);
ServletRequestPathUtils.parseAndCache(request);
mapped.matches(request);
```

Without `parseAndCache` the call throws instead of answering `false` — a test that *looks* like it
found a routing bug.

---

## 6. Hibernate 7: `@MapsId` names the property, not the column

```java
@MapsId("client_id")   // Boot 3 tolerated it
@MapsId("clientId")    // Boot 4 / Hibernate 7 requires the field of the @Embeddable id
```

Symptom:

```
Identifier field 'client_id' named in '@MapsId' does not exist in entity '…'
component: …Id property not found
```

---

## 7. H2 2.x removed the identifier-case settings — and ignores them silently

`DATABASE_TO_UPPER` and `DATABASE_TO_LOWER` no longer exist. H2 does **not** reject them in the URL; it
ignores them. So an in-memory schema that used to keep lower-case identifiers suddenly stores them in
upper case, and Hibernate's quoted lower-case name no longer matches:

```
Table "user" not found (candidates are: "USER")
```

The replacement that works:

```
jdbc:h2:mem:…;CASE_INSENSITIVE_IDENTIFIERS=TRUE
```

Beware the shape of the error: it names a table you can see in the DDL, so it reads like a Liquibase
problem. It is a **URL** problem.

---

## 8. Stale transitive libraries break the context with a Spring class name

A published domain library still carrying the pre-Boot-4 line registers an `EnvironmentPostProcessor`
through `spring.factories`. Under Boot 4 that interface moved, so the context dies on:

```
Caused by: java.lang.ClassNotFoundException: org.springframework.boot.env.EnvironmentPostProcessor
Caused by: java.lang.IllegalArgumentException: Unable to instantiate factory class [<old>EnvProcessor]
```

The message names **Spring**; the culprit is the **old library**. Until it is rebuilt, exclude its
stale line and let the current one come from the SDK:

```xml
<exclusions>
    <exclusion><groupId>com.easyms</groupId><artifactId>*</artifactId></exclusion>
    <exclusion><groupId>com.hia</groupId><artifactId>commun-hia</artifactId></exclusion>
</exclusions>
```

---

## 9. A published library can leave its own constants null, and the symptom is a 500

A domain library pinned one minor version behind compiled fine, wired fine, started fine — and every
write answered **500**:

```
java.lang.NullPointerException: Cannot invoke "…ErrorMessage.getErrorKey()"
  because "com.hia.common.message.HiaMessage.client_perimeter_not_valid" is null
```

Those `public static ErrorMessage` fields are populated at runtime by the SDK's message mechanism. The
mechanism changed with the major version; the older library is filled by nobody, and **null is not an
error anybody reports** — it surfaces as an NPE in the first guard that needs a message.

Bump the domain libraries to the release built against the new line, and compare with a sibling service
that already works: `dependency:build-classpath` tells you which jar actually provides the class, which
is the only way to see that two services differ by one minor version.

## 10. Cucumber: the root of the classpath is no longer selectable

```java
@SelectClasspathResource("/")   // and "" too
```

The JUnit Platform strips the leading slash, then refuses a blank name:

```
PreconditionViolationException: classpath resource name must not be blank after removing leading slash
```

It fails at **discovery**, so the suite errors as a whole and no scenario runs — a red that looks like a
broken step definition. Move the `.feature` files into a named directory and select that.

## 11. Replacing an injected `ObjectMapper` silently drops the starter's configuration

§3 tells you to keep a private Jackson 2 mapper for the feign codec. Doing it naively costs a
production incident:

```java
// Looks equivalent. Is not.
private static final ObjectMapper FEIGN_WIRE_MAPPER = new ObjectMapper().findAndRegisterModules();
```

The mapper you were injecting came **configured by the starter** — typically with
`FAIL_ON_UNKNOWN_PROPERTIES` disabled. A bare `new ObjectMapper()` reinstates Jackson's strict
defaults, and the first inter-service field added by anybody breaks every call:

```
UnrecognizedPropertyException: Unrecognized field "conventionsPoolSize" … not marked as ignorable
```

on a contract nobody changed. Copy the **settings** with the pattern, not just the pattern:

```java
new ObjectMapper()
        .findAndRegisterModules()
        .disable(DeserializationFeature.FAIL_ON_UNKNOWN_PROPERTIES)
        .enable(DeserializationFeature.ACCEPT_SINGLE_VALUE_AS_ARRAY)
        .disable(DeserializationFeature.ADJUST_DATES_TO_CONTEXT_TIME_ZONE);
```

**No test caught it**: the suite mocks the client that uses this mapper. Only the deployed stack showed
it — see the next section, and the companion rule below it.

## 12. The trap that makes the whole migration look finished — read this one twice

A module carried a workaround unbinding the failsafe execution whose id is `default`, because two
executions were inherited and the integration tests ran twice.

In the new SDK the surviving execution **is** the one with id `default`. Keeping the workaround removes
the only execution, and:

```
[INFO] Tests run: 90, Failures: 0, Errors: 0, Skipped: 0     <- unit tests only
[INFO] BUILD SUCCESS                                          <- with ZERO integration tests
```

Twenty IT classes were silently not run. **The oracle is never the build status — it is the count.**
Before believing a green migration:

```bash
mvn -o clean verify | grep -E "Tests run:.*Failures"   # how many classes, how many tests?
ls -1 src/test/java/**/*IT.java | wc -l                # how many were supposed to run?
```

If the second number is non-zero and the first does not reflect it, the suite did not run.

---

## 13. The migration may already exist on the trunk — twice

A migration branch lives for weeks. While it does, somebody else can migrate the same module on the
trunk, and nothing tells either of you.

Measured: a branch was ready to merge with its gate green when the trunk turned out to carry a
**second, more advanced** migration of the same module — a later Boot minor, a new CI, a fix for an
auto-configuration that had silently stopped running. Merging the branch would have **reverted** all of
it, and the merge conflicts looked like ordinary text conflicts, not like that.

Before merging any long-lived migration branch:

```bash
git fetch origin
git log --oneline HEAD..origin/main          # what landed on the trunk meanwhile
git diff --stat HEAD origin/main             # what your branch would actually change
```

If the trunk has migrated too, **close your branch and port the difference on top of the trunk**. The
difference is usually small and it is the only part worth arguing about. A branch that reverts work is
worse than no branch.

And the corollary, which is the rule everything else in this file serves:

> **The gate must run on the MERGED trunk, not on the branch that produced it.** A branch gate proves a
> tree nobody will deploy. Re-run it after the merge; the same goes for whatever bench or e2e corpus
> stands behind it — rebuild its images from the trunk.

---

## 14. A seed changelog added during a migration can collide where production never looks

A migration is a good moment to put seed data under version control — the settings a fresh database
needs and that production holds only because somebody typed them once. The changeset carries a
precondition so it marks itself ran on databases that already have the rows.

That precondition is exactly what hides the collision. Production skips the changeset, so nothing
surfaces there; a test-context changelog that already claims the same identifier block is only ever
applied to throwaway databases, and if the integration tests are not running (§12) nobody ever sees
the primary-key violation. Here, both conditions held at once:

```
Migration failed for changeset 024_seed_platform_default_settings::024-01
  Reason: Unique index or primary key violation: PUBLIC.PK_SETTING ... id 9101
```

Every `@SpringBootTest` in the module failed to load its context, from one line in one changelog.

- Check a new data changeset's identifiers against **every** changelog, test contexts included.
- When they clash, move the **test fixture**, never the changeset production already recorded — its
  checksum is stored, and editing it fails the next startup with `ValidationFailedException`.

---

## Order that worked

1. Pin a **published** parent; fix the group id. Nothing else can be trusted before this.
2. Compile main sources — expect a handful of files (3 out of ~200 here).
3. Compile test sources — `@MockBean` is usually the bulk, and it is mechanical.
4. Run the suite and read the **first** `Caused by:`, not the last: context-load failures cascade into
   hundreds of identical errors from one root.
5. Check the integration tests actually ran (§12).
6. Check the trunk has not migrated without you (§13), then re-run the gate **on the merge**.

## And the rule the whole exercise keeps writing

**A green gate is not a running service.** Twice in one migration the suite passed and the container
did not:

| What the suite said | What the stack did |
|---|---|
| 59 tests green | the jar died at startup — `ClassNotFoundException` from a stale transitive library (§8) |
| 90 + 141 tests green | every inter-service write answered 500 — a mapper that lost its configuration (§11) |

Both are invisible to a suite that mocks its collaborators and never boots a real context. So the last
step of a major migration is never `mvn verify`: it is **start the thing and drive one real call
through it**. Budget for it; it is where the remaining defects live.

Measured cost on a mid-sized service: **11 distinct causes, 3 main files, 36 test files, 90 unit tests and
141 integration tests green**. On the two smaller services: **the pom only** — plus, for the one carrying a Cucumber suite, its
selector (§10).
