---
name: deploy-gitlab-ci
description: "Déploie un module de code via un pipeline GitLab CI (build, image, déploiement Helm), piloté par les paramètres du manifest SDLC (`sdlc config` → `deploy.<repo>`). Couvre le déclenchement, la surcharge de variables au lancement, l'attente non interactive du job, la vérification que l'image qui TOURNE est bien celle qu'on a construite, et le rollback. Générique et project-agnostic : toutes les valeurs projet viennent du manifest, rien n'est en dur. À utiliser dès qu'un agent (deployer) doit déployer une story dont le bloc `deploy` du repo déclare `skill: deploy-gitlab-ci`."
---

# Déployer via GitLab CI (paramétré par le manifest)

Tu **ne devines pas** l'infra : tu lis les paramètres dans le manifest, puis tu appliques la
procédure. C'est le **savoir-faire** ; les **valeurs** (projet GitLab, jobs, image, espace de noms,
fichier de valeurs Helm, contexte du cluster) viennent du manifest du projet.

```bash
sdlc config | python3 -c "import json,sys; print(json.dumps(json.load(sys.stdin)['deploy']['<repo>'], indent=2))"
```

## 1. Ce qu'un pipeline GitLab peut, et ne peut pas

Un pipeline GitLab n'est pas un job Jenkins qu'on rejoue en changeant un paramètre. **Il est
reconstruit à chaque fois à partir du `.gitlab-ci.yml` de la révision visée**, et les `rules` de
chaque job décident si ce job **existe** dans le pipeline. Trois conséquences qui se paient cher si
on les ignore :

- **Un job absent n'est pas un job en échec.** Si `docker-image` porte
  `rules: - if: $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH`, alors sur une branche ce job n'est pas
  créé. Un `deploy` qui le déclare en `needs:` **disparaît avec lui**. Le pipeline est vert, et rien
  n'a été ni construit ni déployé. **Un pipeline vert ne prouve donc jamais un déploiement.**
- **`when: manual` ne bloque pas le pipeline.** Le pipeline se termine avec le statut `success`
  pendant que le job manuel attend. Conclure « déployé » sur le statut du pipeline est un faux vert.
- **Les variables du `.gitlab-ci.yml` se surchargent au lancement.** Une variable posée dans le bloc
  `variables:` du projet — par exemple la référence du dépôt gitops d'où le job lit le fichier de
  valeurs Helm — est **surchargeable** par une variable de pipeline au déclenchement. C'est ce qui
  permet de servir une branche du dépôt gitops **sans la merger**.

Avant de déployer, établis donc **ce que le pipeline contient réellement**, au lieu de le déduire du
fichier :

```bash
glab ci list --per-page 1                 # le dernier pipeline de la branche courante
glab api "projects/<id>/pipelines/<n>/jobs" | python3 -c "import json,sys; print([(j['name'], j['status']) for j in json.load(sys.stdin)])"
```

Si le job de déploiement **n'apparaît pas**, dis-le comme tel : « le job n'est pas dans le pipeline
de cette branche », jamais « le déploiement a échoué ». Ce ne sont pas les mêmes correctifs.

## 2. Les deux cibles, et la troisième qui n'en est pas une

| Phase | Quand | Cible |
|---|---|---|
| **Deploy** | pré-merge, sur la branche | l'environnement de **dev**, si et seulement si le pipeline sait déployer une branche |
| **Promote** | post-merge, sur la branche par défaut | l'environnement d'**intégration** |
| — | — | **jamais la production** : elle a sa propre chaîne et sa propre recette, hors de ce loop |

Si le pipeline du projet **ne sait pas** déployer une branche (cas fréquent : les jobs d'image et de
déploiement sont réservés à la branche par défaut), ne bricole pas. Deux chemins, et c'est une
**décision humaine**, pas la tienne :

- **merger d'abord**, puis déployer la branche par défaut — la mesure *après* porte alors sur du code
  déjà intégré, et le retour arrière devient un correctif en avant ;
- **ouvrir une règle de branche** dans le template partagé — plus propre, mais le template est
  partagé et épinglé par tag : il faut un nouveau tag **et** un passage chez chaque consommateur,
  dont les versions peuvent diverger.

Nomme le coût des deux, recommande, et laisse signer.

## 3. La procédure

1. **Lis le manifest** : projet GitLab, nom du job de déploiement, déclenchement manuel ou non,
   registre, étiquette d'image attendue, espace de noms, nom du déploiement, contexte du cluster.
2. **Relève l'état d'avant** : l'étiquette de l'image qui tourne. C'est elle, et elle seule, qui
   servira de référence au rollback.
   ```bash
   kubectl --context <ctx> -n <ns> get deploy <nom> -o jsonpath='{.spec.template.spec.containers[0].image}'
   ```
3. **Déclenche**, en surchargeant ce qui doit l'être :
   ```bash
   glab ci run --branch <branche> --variable CLE=valeur
   ```
4. **Attends sans bloquer.** Jamais d'attente interactive, jamais de `sleep` en boucle shell
   (mesuré : la temporisation est ignorée et la boucle fait tous ses tours instantanément). Temporise
   en Python, borne le nombre de tours, et conclus sur un **marqueur**, pas sur un code retour.
5. **Joue le job manuel** s'il y en a un :
   ```bash
   glab ci trigger <nom-du-job>      # ou: glab api --method POST "projects/<id>/jobs/<job_id>/play"
   ```
6. **Vérifie ce qui TOURNE**, pas ce qui s'est construit :
   ```bash
   kubectl --context <ctx> -n <ns> get deploy <nom> -o jsonpath='{.spec.template.spec.containers[0].image}'
   kubectl --context <ctx> -n <ns> get pods -l <sélecteur> -o wide
   ```
   L'étiquette lue doit être **celle que le pipeline vient de pousser**. Si elle est restée
   l'ancienne, le déploiement n'a pas eu lieu, quelle que soit la couleur du pipeline.
7. **Smokes adversariaux** : santé du service, **flux critique** (connexion/authentification), et un
   appel qui doit **échouer** — un contrôle uniquement positif ne détecte pas un service qui répond
   à tout.

## 4. Rollback

Le rollback d'un déploiement Helm ne passe pas par le pipeline : il passe par Helm.

```bash
helm -n <ns> history <release>
helm -n <ns> rollback <release> <révision>
```

Puis **revérifie l'étiquette qui tourne**. Un rollback non vérifié n'est pas un rollback.

Un environnement laissé cassé est une faute : si le déploiement échoue, le rollback est **immédiat**,
avant tout diagnostic.

## 5. Les pièges mesurés, à ne pas réintroduire

- **Image d'architecture croisée.** Un exécutant sur poste ARM produit une image ARM que des nœuds
  x86 refusent : le build est vert, la poussée réussit, et le conteneur meurt sur `exec format
  error`. Le `--platform` du build n'est pas redondant.
- **Un pipeline de merge request ne voit pas les variables protégées**, même si la branche source est
  protégée. Sur un projet dont les dépendances vivent sur un dépôt privé, cela ne peut produire
  qu'un **faux rouge**.
- **Une ancre YAML rangée dans `variables:` n'est pas un `!reference`.** Les `$VAR` des valeurs de
  variables sont interpolées **avant** l'exécution : une ancre portant `${JETON:-}` est substituée à
  vide et sa propre garde se déclenche alors que le jeton est là.
- **Un template épinglé par tag fige aussi ses correctifs.** Après avoir modifié un template, déplace
  le tag **et contrôle le contenu servi par le tag**, pas le fichier local.
- **L'étiquette d'image doit nommer sa source.** `<version>-<date>-<sha court>` se remonte jusqu'au
  commit ; `<version>-<numéro de build>` ne dit ni quand ni à partir de quoi.

## 6. Ce que tu écris

`deploy.md` de la story : la cible, la révision déployée, l'**étiquette d'avant et celle d'après**,
le lien du pipeline, le résultat des smokes, et — si le déploiement n'a pas eu lieu — **laquelle des
trois causes** du § 1 s'applique.
