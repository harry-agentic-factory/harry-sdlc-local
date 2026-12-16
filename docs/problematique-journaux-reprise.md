# Problématique — journaux, traçabilité transverse et reprise automatique

> **Nature** : **annexe de mesures** d'[IDEA-2](ideas.md#idea-2--un-récap-davancement-disponible-à-tout-moment-pas-seulement-à-la-fin).
> Il décrit un symptôme et des faits mesurés ; il **ne tranche pas** la solution.
> **Mesures faites le 2026-11-11** sur un épic réel de 12 stories mené en loop autonome.
>
> ⚠️ **Ce n'est pas un épic à cadrer.** Écrit comme entrée d'un `/scope`, ce document s'est avéré être un
> **doublon d'IDEA-2** (le fil rouge universel), déjà cadrée avec son prototype validé, ses cinq défauts et
> son découpage M1/M2/M3. Ses mesures ont été reversées dans l'extension du 2026-11-11 d'IDEA-2 ; il reste
> ici comme **preuve sourcée**, pas comme énoncé indépendant. Le cadrage se fait sur IDEA-2.

## Le symptôme

Au bout d'une nuit de run autonome, la question « où est écrit le raisonnement de la session ? » n'a pas
de réponse. Les faits de chaque story sont dans son journal. Les décisions sont dans le registre. Mais
tout ce qui est **transverse** — l'ordre des mesures, les fausses pistes, les arbitrages, les défauts qui
touchent plusieurs stories — n'a aucun domicile prévu, et finit soit dans des fichiers `.md` inventés
sous pression, soit nulle part.

Conséquence observée : il a fallu qu'un humain rappelle à la main de consigner un défaut transverse
(« tu l'inscris où, pour ne pas l'oublier ? »), précisément parce que ce défaut n'avait pas d'étage où
tomber.

## Les faits mesurés

**1. Le journal de story est déjà une surface lue par la machine, et le format libre la casse.**
Le rapport d'état extrait la **première** entrée du journal (il est en *newest-first*) et la tronque à une
longueur fixe pour alimenter le champ `lastDecision`. Or une entrée écrite par un agent fait couramment
2 000 caractères de prose. Résultat : le champ exposé par `sdlc status` est un paragraphe coupé en plein
mot. **La reprise automatique lit donc déjà le journal, et elle lit du texte tronqué inexploitable.**

**2. Il n'existe qu'un seul vocabulaire fermé dans le harnais** — les `kinds` du post-mortem
(`debt`, `learning`, `incident`, `security`, `brain`). Rien ne contraint la création d'un `.md` au niveau
épic. Sur l'épic mesuré : **6 fichiers libres** au niveau épic, hors artefacts connus, dont un de **56 Ko**,
créés au fil des besoins, sans cycle de vie, sans index, et sans qu'aucun outil ne les lise.

**3. L'étage du milieu manque.** La sous-commande `journal` exige un **identifiant de story** en argument
obligatoire. Il n'y a donc **aucun journal au niveau épic**, et aucun au niveau de la session qui
orchestre les stories.

**4. Le seul lieu qui contient réellement la chronologie est inexploitable.** Le transcript de la session
mesurée pèse **68 Mo**. Il contient tout, et pour cette raison même il ne sert à rien : aucune reprise ne
peut le charger, aucun humain ne peut le lire.

**5. Un état écrit à la main se périme et mène à un rapport faux.** Déjà constaté dans un épic antérieur :
deux stories tournaient en production en affichant encore un statut amont, et ce retard **fictif** a été
rapporté à l'humain comme un fait.

## Pourquoi c'est un sujet de harnais, et pas de projet

Chaque projet peut inventer sa convention de fichiers. Trois projets, trois conventions, et la reprise
automatique devient impossible à écrire. Surtout : une convention de format tenue **par consigne** est
respectée quelques stories puis dérive — c'est observable sur les entrées de journal existantes, qui
partent toutes du même gabarit et finissent en styles différents. Ce qui tient, c'est ce que l'outil
**refuse**.

## Les deux consommateurs, qui n'écrivent pas pareil

La solution doit servir deux usages dont la nature diffère, et c'est la source du désordre :

| | Ce qu'il produit | Ce qu'il lui faut |
|---|---|---|
| **Atelier** (session vivante avec un humain, par feature) | du **raisonnement** : volumineux, chronologique, exploratoire | un endroit **prévu** où le déposer, sinon il invente des fichiers ; et de quoi se réhydrater à l'ouverture |
| **Run auto** (chaîne d'agents sans humain) | des **événements** : datés, typés, déjà émis par le CLI | un format que la machine relit ; et l'obligation d'émettre avant de rendre la main |

Un atelier qui se ferme sans rien émettre perd son raisonnement. C'est le cas par défaut aujourd'hui.

## Ce que l'épic doit trancher

1. **Combien d'étages de journal**, et lesquels ont un domicile : story (existe), épic (manque),
   session/transverse (manque), projet (le Brain existe déjà — faut-il y router ?).
2. **Quel degré de contrainte sur une entrée** : un vocabulaire fermé de natures d'enregistrement ? une
   première ligne autoportante obligatoire ? une longueur plafonnée ? Et le CLI **refuse-t-il**, ou
   avertit-il ?
3. **Quels documents doivent être dérivés plutôt qu'écrits.** Un état, une carte de validité de recettes,
   un tableau d'avancement sont des **vues** : écrits à la main ils mentent (fait n° 5). Lesquels le CLI
   doit-il générer ?
4. **Comment la contrainte est tenue** : un hook du dépôt data qui rejette un fichier hors ensemble
   fermé ? une validation à l'écriture dans le CLI ? les deux ?
5. **La forme de la reprise** : une commande unique, **bornée en budget**, qui rend état dérivé +
   N derniers enregistrements + dettes ouvertes + verdicts signés + prochain actionnable du DAG. Le
   plafond est le cœur du sujet : sans lui, on retombe sur les 68 Mo.
6. **L'obligation d'émettre à la fermeture** d'un atelier ou d'un run : qui la vérifie, et que se
   passe-t-il si elle n'est pas tenue ?
7. **La migration de l'existant** : que devient le contenu déjà écrit en format libre, et sous quelle
   politique d'archivage ?

## Critères de succès proposés (à valider en `/scope`)

- Une session qui n'était pas là peut reprendre un épic **sans lire aucun transcript**, depuis une seule
  commande, et le prouver : reconstituer l'état, les décisions et le prochain actionnable.
- Le champ de reprise exposé par le rapport d'état est **lisible en entier**, jamais tronqué en plein mot.
- Un fichier libre créé au niveau épic est **rejeté** par l'outillage, et le rejet nomme l'étage correct.
- Aucun document d'état n'est écrit à la main dans le dépôt data.
- Un défaut transverse découvert pendant un run se consigne **sans intervention humaine** pour le rappeler.

## Hors-scope suggéré

La refonte du format des specs et des revues ; le contenu du Brain ; la gestion de la dette (`pm` existe
et fonctionne) ; l'archivage lui-même (règle d'historisation déjà en vigueur).

## Ce qui existe déjà et ne doit pas être réinventé

- Le journal de story, son format *newest-first*, et son écriture par le CLI (jamais à la main).
- Les items de dette (`pm`), avec leur tri et leur promotion en ticket ou vers le Brain.
- Le registre de décisions au niveau épic.
- Les verdicts de gate signés, avec leur empreinte et leur consignation au journal.
- Les `kinds` fermés du post-mortem, qui sont le seul précédent de vocabulaire contraint du harnais.
