---
name: process-ticket
description: >
  Traite un ticket de bout en bout (GitHub Issues/Projects, Linear, Jira…) : situe le ticket
  parmi les tickets liés, le spécifie avec alspec, le découpe en sous-tickets si besoin, le
  planifie avec alplan, l'implémente et fait relire le diff. Utiliser quand l'utilisateur
  demande de traiter ou d'implémenter un ticket ou une issue (ex : "traite le ticket #123",
  "traite l'issue owner/repo#42", "implémente le ticket ABC-123").
---

## Variables

**Requise — demander à l'utilisateur si manquante :**
- `TICKET_ID` ou `TICKET_URL` — identifiant ou URL du ticket (ex: `#123`,
  `owner/repo#123`, `ABC-123`)

## Prérequis : être dans le répertoire du projet de code

**Obligatoire, à vérifier avant toute autre action.** Pour un ticket qui porte sur un projet
de code, Claude doit travailler depuis le répertoire de ce projet (racine du dépôt git
concerné). Les commandes alignfirst (`/alspec`, `/alplan`, `npx -y alignfirst …`) lisent et
écrivent `.plans/` dans le répertoire courant et ne fonctionnent pas ailleurs ; les commandes
`git` et `gh` en dépendent aussi.

Si le répertoire de travail n'est pas celui du projet (`git rev-parse --show-toplevel`
échoue ou désigne un autre dépôt que celui du ticket), faire `cd` vers la racine du dépôt du
projet avant toute commande alignfirst, `git` ou `gh`, puis le vérifier à nouveau avec
`git rev-parse --show-toplevel`. Si le chemin du dépôt est introuvable ou ambigu, le
demander à l'utilisateur.

## Gestionnaire de tickets

Le skill s'applique à tout gestionnaire de tickets (GitHub, Linear, Jira…) : utiliser sa CLI
ou son MCP. Exemple de référence : GitHub avec `gh`. Points d'attention :
- parent et sous-issues ne passent pas par `gh issue` mais par l'API
  (`gh api repos/{owner}/{repo}/issues/<n>/sub_issues`), qui attend l'`id` de l'issue,
  pas son numéro ;
- `gh issue edit --body-file` remplace tout le corps : relire la description avant de la
  réécrire, pour ne pas perdre le contenu de l'utilisateur.

## Règle permanente : le ticket reflète la compréhension de l'agent

Du moment où la spécification est écrite jusqu'au résumé final, la section
`## Spécification` du ticket doit toujours refléter la compréhension actuelle de
l'agent. Dès qu'une décision de l'utilisateur, une découverte dans le code ou une
contrainte d'un ticket lié change le périmètre, une règle ou un contrat, mettre à jour
**dans le même tour** le fichier spec (`.plans/<TICKET_ID>/…-spec.md`) **et** la section
du ticket. Signaler la mise à jour à l'utilisateur en une ligne.

Le plan d'implémentation (étapes, fichiers à toucher, ordre d'exécution) ne va **jamais**
dans le ticket.

## Règle permanente : ponytail dès le départ

Avant l'étape 5, activer le mode ponytail (skill `ponytail:ponytail`, niveau `full`) s'il
n'est pas déjà actif. Il s'applique à chaque phase, pas seulement au code :
- **spécification** : pour chaque exigence, se demander si elle doit exister (YAGNI) ;
  proposer à l'utilisateur de retirer ce qui est spéculatif plutôt que de le spécifier ;
- **plan** : réutiliser les fonctions existantes avant d'en créer, stdlib et dépendances
  déjà installées avant du code maison, pas d'abstraction à un seul appelant, pas de
  configuration pour une valeur qui ne change pas ; le plan le plus court qui couvre la
  spécification ;
- **exécution** : le diff le plus court qui respecte le plan et le guide de style du dépôt.

Ponytail ne retire jamais une exigence validée de la spécification (tests attendus,
règles, contrats) sans accord explicite de l'utilisateur.

## Étapes

1. **Documentation** : avant toute investigation, lire la documentation du dépôt : `AGENTS.md` ou `CLAUDE.md`, puis les
   documents qu'ils désignent (architecture, style de code, outillage). Si le dépôt fournit
   un `docmap`, le lancer depuis la racine pour les trouver.

2. **Récupérer le ticket** — avec le gestionnaire de tickets, lire
   titre, description, labels, projet, parent, relations (bloquant, bloqué, lié) et
   commentaires.

3. **Cartographier les tickets liés** — jamais traiter un ticket en vase clos. Lire
   (description + commentaires) :
   - le **parent**, et son propre parent si la chaîne continue ;
   - les **enfants** (sous-tickets du ticket courant) ;
   - les **siblings** (sous-tickets du parent), surtout ceux déjà
     terminés (ce qui existe déjà, à ne pas refaire) et ceux à venir (ce qui n'est **pas**
     à faire ici) ;
   - les tickets **bloquants / bloqués / related** remontés à l'étape 2.

   En tirer explicitement :
   - ce que le parent attend **globalement** de la brique construite ici (format de sortie,
     nommage, contraintes méthodologiques, exigences réglementaires ou client) ;
   - les **limites** du ticket courant : ce qui appartient à un sibling/enfant/ticket
     futur et ne doit donc pas être fait maintenant.

4. **Vérifier la cohérence avec la big picture** — confronter la demande du ticket courant
   à ce qu'exigent le parent et les tickets liés.
   - Si tout est cohérent : continuer, et **mentionner à l'utilisateur** les contraintes
     héritées du parent.
   - Si le ticket **contredit** un ticket lié, duplique le périmètre d'un autre ticket,
     s'appuie sur un livrable qu'aucun ticket ne produit, ou laisse une ambiguïté qui
     changerait l'implémentation → l'exposer à l'utilisateur (tickets concernés, options)
     et le traiter dans la discussion de l'étape 5. Ne pas passer à l'étape 6 tant que ce
     n'est pas tranché.

5. **Spécifier avec alspec** — exécuter le protocole `alspec` (skill `/alspec`, sinon
   `npx -y alignfirst guide spec`) sur `TICKET_ID`, en suivant ses phases : investigation,
   discussion, puis écriture du fichier spec après accord de l'utilisateur.
   - Charger le guide alspec avant la phase d'investigation et avant toute question à
     l'utilisateur. Si `/alspec` n'est pas dans la liste des skills, lancer tout de suite
     `npx -y alignfirst guide spec`.
   - Cette étape s'applique aussi quand le ticket a déjà une section `## Spécification`
     (par exemple un sous-ticket créé à l'étape 7) : cette section est le point de départ
     de la discussion. Elle ne remplace pas le protocole.
   - La discussion se fait en texte libre, selon le format du guide. Ne pas utiliser
     `AskUserQuestion` pendant cette étape.
   - Point de départ du périmètre : la section **"Prompt Claude"** du ticket si elle existe
     (ou variante évidente : "Prompt pour Claude", "Claude prompt"…), sinon la description
     du ticket. Le reste du ticket et les tickets liés servent de contexte.
   - Tout élargissement ou réduction du périmètre par rapport à ce point de départ doit
     être validé explicitement par l'utilisateur pendant la discussion.

6. **Reporter la spécification dans le ticket** — mettre à jour la description du ticket
   avec le gestionnaire de tickets (GitHub : `gh issue edit <n> --body-file`) :
   - écrire une section `## Spécification` : problème, règles et décisions retenues (avec
     leur raison quand elle n'est pas évidente), changements de contrat (schéma, API,
     format de fichier, signatures publiques), périmètre / hors périmètre (avec les tickets
     qui portent le hors-périmètre), tests attendus, étapes manuelles laissées à
     l'utilisateur ;
   - si la section existe déjà, la **remplacer**, jamais en ajouter une seconde ;
   - ne pas supprimer le contenu écrit par l'utilisateur (contexte, "Prompt Claude",
     checklists). Si une partie de ce contenu est contredite par la spécification
     (ex. une action marquée à faire qui a été écartée), la corriger en le signalant à
     l'utilisateur ;
   - pas de plan d'implémentation, pas de numéros de ligne.

   **Diagramme des changements** — publier un artifact HTML (outil `Artifact`, après
   chargement des skills `artifact-design` et `artifact-diagramming`) qui montre les
   changements de la spécification :
   - une vue globale : packages, scripts, fichiers de config ou de doc et contrats touchés
     (nouveau, modifié, supprimé), et ce qui circule entre eux (fichiers S3, paramètres,
     appels) ;
   - une vue par sous-ticket quand un découpage est prévu (étape 7), avec l'ordre et les
     dépendances entre sous-tickets ;
   - le hors-périmètre, avec le ticket qui le porte.

   Style de la page :
   - une seule vue globale en SVG, avec des groupes par package ou par destination (S3,
     SSM, doc) et des nœuds compacts colorés par statut (nouveau, modifié, inchangé) ;
   - chaque nœud porte un badge avec les parties qui le touchent (sous-tickets, ou blocs
     cohérents de la spécification quand il n'y a pas de découpage) ;
   - des boutons de filtre « Tout » / une partie, et une carte cliquable par partie : un
     clic grise les nœuds des autres parties dans la vue globale ;
   - sous la vue, une carte par partie (changements avec une étiquette
     nouveau / modifié, taille estimée ou dépendances) et une carte « Hors périmètre ».
   Ne pas dessiner tous les fichiers S3 un par un : un nœud par dossier ou par famille de
   sorties suffit.

   Pas de plan d'implémentation. Republier l'artifact (même fichier, même URL) à chaque
   changement de la spécification ou du découpage, et donner le lien à l'utilisateur.

   Puis **demander à l'utilisateur de valider la spécification telle qu'écrite dans le
   ticket**. Ne pas passer à l'étape suivante sans cette validation. Chaque correction
   demandée est reportée dans le fichier spec, dans le ticket et dans le diagramme.

7. **Évaluer la taille et découper en sous-tickets** — estimer, à partir de la
   spécification validée, le volume de code Python à écrire (ajout + modification, hors
   tests et hors fichiers générés/lock).
   - Si le ticket est un ticket d'analyse type **sandbox** (label `sandbox`, dossier
     `sandbox/`, ou nature exploratoire/data science) → ne pas découper.
   - Sinon, si l'estimation dépasse **300 lignes de Python**, ou si la spécification se
     décompose naturellement en plusieurs livrables cohérents (ce qu'`alplan` traiterait
     par un main plan et plusieurs plans spécialisés : lib vs lambda vs entraînement,
     modules distincts…) → **ne pas planifier le ticket courant**. Un sous-ticket remplace
     un plan spécialisé ; le ticket courant joue le rôle du main plan.
     1. Proposer à l'utilisateur le découpage : un sous-ticket par livrable cohérent de
        moins de 300 lignes, l'ordre d'exécution et les dépendances entre eux. Attendre sa
        validation.
     2. Créer chaque sous-ticket, rattaché au ticket courant comme parent, dans le même
        dépôt (ou équipe), projet et labels, avec les relations bloquant/bloqué selon
        l'ordre retenu.
        Le sous-ticket hérite de tous les labels du parent : d'autres outils (suivi,
        reporting) peuvent s'appuyer dessus. Si le parent n'a pas un label de suivi que le
        projet exige, prendre celui du premier ancêtre qui l'a. Même règle pour tout
        sous-ticket créé à une autre étape. Chaque sous-ticket a,
        dans sa description, une section `## Spécification` propre à son périmètre :
        les règles et contrats qui le concernent, ce qu'il consomme des autres sous-tickets
        et ce qu'il leur livre, son hors-périmètre.
     3. Dans le ticket courant, réduire la section `## Spécification` à la vue d'ensemble
        (problème, règles communes, contrats partagés) et y ajouter la liste des
        sous-tickets avec leur rôle et leur ordre.
     4. S'arrêter là : chaque sous-ticket est ensuite traité séparément par ce skill, en
        reprenant à l'étape 5 (alspec, sur la base de sa section `## Spécification`).

8. **Vérifier la branche** — vérifier que la branche git actuelle correspond au ticket
   (nom contenant l'identifiant du ticket, ex: `123` ou `abc-123`).
   - Si oui : rester dessus.
   - Si non : créer une nouvelle branche au format `feature/{ticket-id}-{nom-descriptif}`
     (ex: `feature/123-revoir-out-of-time-evaluation`), en minuscules.
     - Base branch par défaut : `main`. Si la doc du dépôt prévoit une autre branche de
       base pour certains tickets (ex. une branche d'intégration dédiée aux modèles ML),
       l'utiliser à la place. Si le code à modifier n'existe que sur une branche de
       feature non mergée, ou si le rattachement n'est pas clair, **demander à
       l'utilisateur** plutôt que de deviner.
     - **Toujours créer la nouvelle branche à partir de la branche locale, jamais
       directement depuis la ref remote (`origin/<base>`)** — créer depuis
       `origin/<base>` fait hériter automatiquement le tracking de cette ref remote
       (`branch.autoSetupMerge`), donc un `git push` sans argument pousserait ensuite
       directement sur `<base>` partagée au lieu de créer une branche du même nom.
       Séquence correcte :
       ```
       git fetch origin <base>
       git checkout <base>
       git pull --ff-only
       git checkout -b feature/{ticket-id}-{nom-descriptif}
       ```
       Au premier push, toujours nommer explicitement la branche distante :
       `git push -u origin feature/{ticket-id}-{nom-descriptif}` (jamais `git push` seul
       tant que le tracking n'est pas vérifié).

9. **Choisir le mode de commit** — avant de coder, demander à l'utilisateur (`AskUserQuestion`)
   entre deux modes :
   - **Mode commits** (par défaut, recommandé) : committer au fil de l'exécution, un commit
     par étape cohérente du plan, sans demander de validation du message. Pas de
     micro-commits. La revue se fait à la fin, sur la page HTML de revue commit par commit
     (étape 14).
   - **Mode tunnel** : tout implémenter d'une traite, en un seul commit

10. **Planifier avec alplan** — exécuter le protocole `alplan` (skill `/alplan`, sinon
    `npx -y alignfirst guide plan`) sur le fichier spec validé. Le plan reste dans
    `.plans/<TICKET_ID>/` et n'est pas reporté dans le ticket. Si la planification révèle
    un problème de spécification, s'arrêter, en discuter avec l'utilisateur, puis mettre à
    jour le fichier spec et le ticket avant de reprendre.

11. **Exécuter le plan** — appliquer les étapes du plan, en respectant le guide de style du dépôt,
    jusqu'au handover (`…-plan.summary.md`). Ne pas tester soi-même les changements (règle
    globale : c'est à l'utilisateur de tester). Chaque nouveau fichier créé dans le repo
    (code, test, config) est ajouté à l'index avec `git add <fichier>` dès sa création,
    quel que soit le mode de commit. Ne pas ajouter les fichiers ignorés (`.plans/`,
    `_local/`…) ni les fichiers non suivis qui préexistaient. Toute découverte qui change la
    spécification (contrat, règle, périmètre) déclenche la mise à jour du fichier spec et
    du ticket (règle permanente ci-dessus).

12. **Review ponytail** — filet de sécurité : le mode ponytail actif dès le départ
    n'empêche pas toujours le code de grossir au fil du plan. Une fois le plan exécuté, lancer le skill
    `ponytail:ponytail-review` sur le diff du ticket (`git diff HEAD` restreint aux
    fichiers touchés, nouveaux fichiers compris). Appliquer ensuite les constats, sans élargir le périmètre de la spécification :
    - un constat qui supprimerait une exigence de la spécification (test attendu, règle,
      contrat) n'est pas appliqué sans accord explicite de l'utilisateur, et s'il l'est, mettre à jour le
      fichier spec et le ticket (règle permanente) ;
    - les nouveaux fichiers créés pendant cette étape sont ajoutés avec `git add`, et ceux
      déjà indexés puis modifiés sont réindexés ;
    - mettre à jour le handover (`…-plan.summary.md`) avec les changements appliqués.
    Si le constat est `Lean already. Ship.`, le signaler et passer à la suite.

    **Anticiper la revue de PR** — ensuite, charger le skill `review-pr` et appliquer ses
    étapes 2 à 8 (règles de code, périmètre et spec, diff entier, code voisin, doc qui suit,
    reproduction des constats) au diff du ticket, sans PR : le diff est `git diff <branche
    de départ>...HEAD` plus le working tree. Ne pas poster, ne pas lancer l'étape alspec du
    skill. 

13. **Commentaires GitHub** — si le traitement du ticket implique de poster des commentaires
    sur une PR/issue GitHub, **toujours demander la permission** avant chaque commentaire
    posté (ne jamais poster automatiquement).

14. **Artifact de revue des commits** — uniquement en mode commits, une fois
    tous les commits faits (revue ponytail comprise). Publier un artifact HTML avec le skill
    `review-commits-artifact` (outil `Artifact`, après chargement du skill `artifact-design`) qui permet de relire chaque
    commit du ticket (`git log <base>..HEAD`), dans l'ordre :
    - le hash court et le message du commit ;
    - en quelques lignes, ce que le commit change et pourquoi, relié à la section
      `## Spécification` du ticket ;
    - les fichiers touchés et le diff du commit (`git show <sha>`), lisible (coloration
      ajout/suppression, un bloc repliable par fichier ; `uv.lock` et `requirements.txt`
      repliés par défaut).
    Donner le lien de l'artifact à l'utilisateur.

15. **Tester les changements** — écrire une section `Tester les changements` : les
    prérequis (accès, DB, variables d'environnement…), les lignes de commande
    exactes à exécuter pour vérifier les changements (copiables telles quelles), et le
    comportement attendu pour chacune (logs, fichiers produits, valeurs, erreurs qui ne
    doivent plus apparaître). Ne pas exécuter ces commandes (règle globale). Cette section :
    - est présentée à l'utilisateur dans le résumé final ;
    - est ajoutée au ticket, sous-section `### Tester les changements` de la section
      `## Spécification` (la remplacer si elle existe) ;
    - figure dans le corps de la PR quand une PR est créée ou mise à jour.

16. **Résumé final** — récapituler ce qui a été implémenté (en le reliant à la section
    `## Spécification` du ticket), ce qui a été volontairement laissé à un ticket lié (et
    lequel), l'état des commits (committé / en attente de commit selon le mode choisi), le
    chemin du handover, le lien de l'artifact de revue des commits s'il existe, et rappeler
    qu'aucun test n'a été exécuté par l'agent. Vérifier une
    dernière fois que la section `## Spécification` du ticket correspond à ce qui a été
    livré.
